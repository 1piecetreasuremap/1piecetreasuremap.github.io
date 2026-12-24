"""One-time reels the owner asks to post at a set time (New York). Run by the bot every 20 minutes.
data/scheduled_reels.json: [{"at": "2026-12-04 22:30", "label", "ig_url", "url", "title", "caption", "done": {}}]
The videos are already on the "reels" GitHub release (uploaded when scheduled). Instagram gets the
clean video with the saved IG sound; Threads gets the main video; then the post kit goes to #post-kit."""
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import social

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "..", "data", "scheduled_reels.json")
NY = ZoneInfo("America/New_York")


def real_footage(item):
    """The owner's own filmed video (pack openings, or "real_footage": true): posts without the AI label."""
    return bool(item.get("real_footage")) or item.get("label", "").startswith("Pack Opening")


def run():
    try:
        with open(STATE, encoding="utf-8") as h:
            items = json.load(h)
    except (FileNotFoundError, ValueError):
        return
    now = datetime.now(NY).strftime("%Y-%m-%d %H:%M")
    for item in items:
        item["caption"] = social.no_credit(item.get("caption", ""))
        if item.get("hold") and not item.get("hold_ok"):  # came out wrong (weekly/run.py): only the owner's 👍 lets it post
            if any(item.get("done", {}).values()):
                pass  # already going out: finish it
            else:
                _ask(item)
                with open(STATE, "w", encoding="utf-8") as h:
                    json.dump(items, h, indent=1, ensure_ascii=False)
                if not item.get("hold_ok"):
                    continue
        done = item.setdefault("done", {})
        if item["at"] > now or (done.get("ig") and done.get("th") and done.get("kit")) or item.get("tries", 0) >= 3:
            continue
        if any((item.get("pulled") or {}).get(k) for k in ("open", "dead")):
            continue  # taken down (reel_watch.py)
        if not item.get("checked") and not item.get("hold") and not any(done.values()):  # normally done days ahead
            try:
                import reel_watch
                reel_watch.check_item(item)
            except Exception as error:
                print("Reel check: %s" % type(error).__name__)
            if item.get("hold"):
                _ask(item)
                with open(STATE, "w", encoding="utf-8") as h:
                    json.dump(items, h, indent=1, ensure_ascii=False)
                continue
        import reel_post
        import saveflag
        errors = []
        if not any(done.values()):
            try:  # trending niche hashtags from the scout feed, once, before the first platform (owner, 2026-12-21)
                import scout
                scout.enrich(item)
            except Exception as error:
                print("Scout hashtags skipped: %s" % type(error).__name__)
        if item.get("ig_by_hand") and not done.get("ig"):  # the owner posts this one on Instagram with their own sound (2026-12-23)
            done["ig"] = True
            try:
                saveflag.mark_reel(item["at"], item["label"], "ig", item)
            except Exception as error:
                print("Instagram by hand: flag not saved yet (%s)" % type(error).__name__)
        if not done.get("ig"):
            try:
                media, token = reel_post.instagram(item["ig_url"], item["caption"], None if item.get("no_sound") else reel_post.pick_sound(item.get("game", "ygo" if "#yugioh" in item["caption"] else "op"), item["label"]), ai=not real_footage(item), retry=item.get("tries", 0) > 0)
                done["ig"] = True
                saveflag.mark_reel(item["at"], item["label"], "ig", item)  # saved at once: never posted twice
                social.share_nudge(media, token)
            except Exception as error:
                errors.append("Instagram: %s" % error)
        if not done.get("th"):
            try:
                reel_post.threads(item.get("th_urls") or item["url"], item["caption"], retry=item.get("tries", 0) > 0)  # th_urls: long video cut in parts
                done["th"] = True
                saveflag.mark_reel(item["at"], item["label"], "th", item)
            except Exception as error:
                errors.append("Threads: %s" % error)
        if not done.get("kit") and done.get("ig"):  # the kit says "it's live": only after Instagram has it
            try:
                reel_post_kit(item)
                done["kit"] = True
                saveflag.mark_reel(item["at"], item["label"], "kit", item)
            except Exception as error:
                errors.append("Post kit: %s" % error)
        if errors:
            item["tries"] = item.get("tries", 0) + 1
            print("Scheduled reel %s: %s" % (item["label"], "; ".join(errors)))
        else:
            print("Scheduled reel posted: %s" % item["label"])
        with open(STATE, "w", encoding="utf-8") as h:
            json.dump(items, h, indent=1, ensure_ascii=False)


def _ask(item):
    """A reel on hold: tells the owner once, as soon as it is queued (days ahead), then waits for their 👍."""
    import hold
    import saveflag
    try:
        if item.get("hold_msg"):
            if not item.get("hold_no"):
                said = hold.okayed(item["hold_msg"])
                item["hold_ok"], item["hold_no"] = bool(said), said is None
            return
        item["hold_msg"] = hold.ask("%s (due %s)" % (item["label"], item["at"]), item["url"], item["hold"])
    except Exception as error:
        print("Hold: could not tell the owner (%s), tried again next run." % type(error).__name__)
        return

    def change(items):
        for x in items or []:
            if x.get("at") == item["at"] and x.get("label") == item["label"] and not x.get("hold_msg"):
                x["hold_msg"] = item["hold_msg"]
                return items
        return None
    saveflag.push_json("data/scheduled_reels.json", change, "On hold: " + item["label"],
                       lambda items: json.dumps(items, indent=1, ensure_ascii=False))  # saved at once: told only once


def reel_post_kit(item):
    import bot
    channel = social._kit_id()
    say = lambda t: bot.call("POST", "/channels/%s/messages" % channel, {"content": t, "allowed_mentions": {"parse": []}})
    caption, title = item["caption"], item.get("title") or social.youtube_title(item["caption"])
    hand = item.get("ig_by_hand")  # the owner posts it on Instagram: its caption comes in the kit too (2026-12-23)
    say("🎬 **%s** · it's live on %s · download the video: %s\nThen copy each text below: %s (YouTube is automatic)" % (
        item["label"], "Threads" if hand else "Instagram and Threads", item["url"],
        "1) Instagram  2) X  3) TikTok" if hand else "1) X  2) TikTok"))
    if hand:
        say(caption)
    say(item.get("x_text") or social.x_text(caption, title, video=True))
    say(social.tiktok_text(caption))


# ---------- one-off picture posts (e.g. the Pulls tab), added 2026-12-05 ----------
PHOTOS = os.path.join(HERE, "..", "data", "scheduled_posts.json")


def run_photos():
    """data/scheduled_posts.json: [{"at": "YYYY-MM-DD HH:MM", "id", "images": ["posts/....jpg"], "caption", "queued": false}]
    At its time, an item joins the normal post queue: Instagram + Threads, then the #post-kit kit."""
    try:
        with open(PHOTOS, encoding="utf-8") as h:
            items = json.load(h)
    except (FileNotFoundError, ValueError):
        return
    now = datetime.now(NY).strftime("%Y-%m-%d %H:%M")
    due = [i for i in items if not i.get("queued") and i["at"] <= now]
    if not due:
        return
    import saveflag
    q = social._load()
    have = {x.get("id") for x in q}
    for i in due:
        i["queued"] = True
        if i["id"] in have:   # already in the post queue (a lost save, Dec 15): never queue it twice
            print("Scheduled post already queued: %s" % i["id"])
            continue
        q.append({"id": i["id"], "images": i["images"], **({"images_other": i["images_other"]} if i.get("images_other") else {}), "caption": i["caption"][:2000], "made": i["id"],
                  "ig": False, "fb": False, "th": False, "kit": False, "tries": 0,
                  # every photo post goes to every platform, TikTok drafts too, however early it was made
                  # (owner 2026-12-20: "always do any photo post to all platfotforms"; pulls made Dec 14 were skipped)
                  "tt": False, "joined": datetime.now(ZoneInfo("UTC")).strftime("%Y%m%d-%H%M%S")})
        have.add(i["id"])
        print("Scheduled post queued: %s" % i["id"])
    social._save(q)
    with open(PHOTOS, "w", encoding="utf-8") as h:
        json.dump(items, h, indent=1, ensure_ascii=False)
    # saved to GitHub at once, like the "posted" flags: a failed end-of-run save can't bring the post back (Dec 15)
    ids = {i["id"] for i in due}

    def mark(data):
        data = data if isinstance(data, list) else []
        hit = [x for x in data if x.get("id") in ids and not x.get("queued")]
        for x in hit:
            x["queued"] = True
        return data if hit else None
    saveflag.push_json("data/scheduled_posts.json", mark, "Queued: " + ", ".join(sorted(ids)),
                       lambda d: json.dumps(d, indent=1, ensure_ascii=False))
