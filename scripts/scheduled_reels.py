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


def run():
    try:
        with open(STATE, encoding="utf-8") as h:
            items = json.load(h)
    except (FileNotFoundError, ValueError):
        return
    now = datetime.now(NY).strftime("%Y-%m-%d %H:%M")
    for item in items:
        done = item.setdefault("done", {})
        if item["at"] > now or (done.get("ig") and done.get("th") and done.get("kit")) or item.get("tries", 0) >= 3:
            continue
        import reel_post
        errors = []
        if not done.get("ig"):
            try:
                media, token = reel_post.instagram(item["ig_url"], item["caption"], reel_post.IG_SOUNDS[item.get("game", "ygo" if "#yugioh" in item["caption"] else "op")])
                done["ig"] = True
                social.share_nudge(media, token)
            except Exception as error:
                errors.append("Instagram: %s" % error)
        if not done.get("th"):
            try:
                reel_post.threads(item["url"], item["caption"])
                done["th"] = True
            except Exception as error:
                errors.append("Threads: %s" % error)
        if not done.get("kit"):
            try:
                reel_post_kit(item)
                done["kit"] = True
            except Exception as error:
                errors.append("Post kit: %s" % error)
        if errors:
            item["tries"] = item.get("tries", 0) + 1
            print("Scheduled reel %s: %s" % (item["label"], "; ".join(errors)))
        else:
            print("Scheduled reel posted: %s" % item["label"])
        with open(STATE, "w", encoding="utf-8") as h:
            json.dump(items, h, indent=1, ensure_ascii=False)


def reel_post_kit(item):
    import bot
    channel = social._kit_id()
    say = lambda t: bot.call("POST", "/channels/%s/messages" % channel, {"content": t, "allowed_mentions": {"parse": []}})
    caption, title = item["caption"], item.get("title") or social.youtube_title(item["caption"])
    say("🎬 **%s** · it's live on Instagram and Threads · download the video: %s\nThen copy each text below: 1) X  2) YouTube  3) TikTok" % (item["label"], item["url"]))
    say(social._fit_text(caption, 280, 2, social._x_size))
    say(title + "\n\n" + social._fit_text(caption, 1890 - len(title), 5))
    say(social.tiktok_text(caption))
