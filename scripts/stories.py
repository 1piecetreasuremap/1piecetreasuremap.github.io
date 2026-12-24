"""Instagram stories (owner, 2026-12-21: "it's not the same post that is being clicked on and shared ... I let them go to the
stories" ... "It's just Instagram and TikTok"). Every picture post: right after it is live on Instagram, each of its pictures
goes up as its own story, in the same order. Instagram passes stories on to Facebook by the owner's own setting: the bot never
posts to Facebook. TikTok has no way to post stories from a bot: by hand. Called by social.publish(), never on its own.

A queue item gets "stories" (its story pictures) while it is still waiting for Instagram, so posts that were already live
before this was switched on never get stories. "st1", "st2"... = that story is up; "st" = all of them; "st_tries" max 5."""
import os

import slot_times
import social

ON = slot_times.PICTURES != "owner"  # the owner posts pictures and stories (2026-12-24)
# was: True  # owner, 2026-12-21, after the sample: "yeah, I think that makes sense ... just go ahead and do that"
ALSO = ("20261222-042222-spoiler",)  # already live when this was switched on; the owner asked for its stories
SIZE = (1080, 1920)
KEEP_FREE = 25  # Instagram allows 100 posts a day, stories included: the last 25 are kept for the real posts


def frame(source, target):
    """The whole picture on a 9:16 story: nothing cropped; the space above and below continues the picture's own edge color."""
    from PIL import Image
    im = Image.open(source).convert("RGB")
    scale = min(SIZE[0] / im.width, SIZE[1] / im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    x, y = (SIZE[0] - im.width) // 2, (SIZE[1] - im.height) // 2
    page = Image.new("RGB", SIZE, im.crop((0, 0, 4, im.height)).resize((1, 1), Image.BOX).getpixel((0, 0)))
    for strip, at in (((0, 0, im.width, 4), 0), ((0, im.height - 4, im.width, im.height), y + im.height)):
        if y:  # the colors along the edge flow on, softly (a flat block looked bad on Market Watch)
            soft = im.crop(strip).resize((9, 1), Image.BOX).resize((SIZE[0], SIZE[1] - y - im.height if at else y), Image.BICUBIC)
            fade = Image.linear_gradient("L").resize(soft.size)  # and get darker towards the end of the screen
            fade = (fade if not at else fade.transpose(Image.FLIP_TOP_BOTTOM)).point(lambda v: 70 + v * 185 // 255)
            page.paste(Image.composite(soft, Image.new("RGB", soft.size), fade), (0, at))
    page.paste(im, (x, y))
    page.save(target, "JPEG", quality=93, subsampling=0)


def prepare(q):
    """Makes the story pictures of posts still waiting for Instagram; they go online together with the post's pictures."""
    made = False
    for item in q if ON else []:
        if (item.get("ig") and item["id"] not in ALSO) or item.get("stories") or item.get("tries", 0) >= 5:
            continue
        # card carousels: the original uncropped photos, like Threads and TikTok
        pictures = item.get("images_other") or item.get("images") or [item.get("image", "")]
        rels = ["posts/%s-story-%d.jpg" % (item["id"], n) for n in range(1, len(pictures) + 1)]
        try:
            for src, rel in zip(pictures, rels):
                frame(os.path.join(social.SITE, src), os.path.join(social.SITE, rel))
        except (OSError, ValueError) as error:  # never blocks the post itself
            print("Stories: pictures not made for %s (%s)." % (item["id"], type(error).__name__))
            continue
        item["stories"] = rels
        made = True
    return made


def pending(item):
    return bool(ON and item.get("ig") and item.get("stories") and not item.get("st") and item.get("st_tries", 0) < 5)


def post(q, token, ig):
    """Puts up the stories that are due. Each one is saved at once, so none is ever posted twice."""
    import once
    import saveflag
    changed = False
    for item in q:
        if not pending(item) or not (token and ig):
            continue
        urls = [social.BASE_URL + r for r in item["stories"]]
        if not all(social._live(u) for u in urls):
            continue  # not online yet: next run
        if social.DRY:
            print("DRY_RUN would post %d stories (%s)" % (len(urls), item["id"]))
            continue
        changed = True
        try:
            used = social._graph("GET", "/%s/content_publishing_limit" % ig, fields="quota_usage,config", access_token=token)["data"][0]
            left = used["config"]["quota_total"] - used["quota_usage"]
            for n, url in enumerate(urls, 1):
                if item.get("st%d" % n):
                    continue
                if left <= KEEP_FREE:
                    print("Stories: %s waits, Instagram's daily limit is close." % item["id"])
                    return changed
                box = social._graph("POST", "/%s/media" % ig, media_type="STORIES", image_url=url, access_token=token)["id"]
                social._wait(box, token)
                once.publish("ig", ig, token, box)
                left -= 1
                item["st%d" % n] = True
                saveflag.mark_queue(item["id"], "st%d" % n, item)
            item["st"] = True
            saveflag.mark_queue(item["id"], "st", item)
            print("Stories: %d up (%s)." % (len(urls), item["id"]))
            for rel in item["stories"]:  # Instagram has its own copy now
                path = os.path.join(social.SITE, rel)
                if os.path.exists(path):
                    os.remove(path)
        except (RuntimeError, OSError, KeyError, IndexError) as error:
            item["st_tries"] = item.get("st_tries", 0) + 1
            print("Stories: will try again later: %s" % error)
    return changed
