"""✅ cleanup for #post-kit (owner, 2026-12-11: "set up the ✅ emoji cleanup").

The owner reacts ✅ on a #post-kit message = done with it. Each bot run (on GitHub, Mac off):
- deletes ONLY that message, nothing around it (owner, 2026-12-21: "i thought it only delete the one i marked" ... "Yes, switch it";
  before this, one ✅ took the whole kit plus any bot message sent within 10 minutes, so unmarked messages were lost);
- removes that message's own pictures from the site (posts/) when that post is live on Instagram AND Threads
  and its TikTok draft is not pending. Anything not posted yet keeps its pictures.
Videos (GitHub release) and Mac copies are removed by cleanup_posted.py on the Mac ("done with post kit").
Only a ✅ from a person counts, never from a bot."""
import os
import urllib.parse

import bot
import social

DONE = "✅"
SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def _ticked(channel, m):
    if not any(r.get("emoji", {}).get("name") == DONE for r in m.get("reactions", [])):
        return False
    who = bot.call("GET", "/channels/%s/messages/%s/reactions/%s" % (channel, m["id"], urllib.parse.quote(DONE)))
    return any(not u.get("bot") for u in who or [])


def run():
    import kit_folders
    try:  # 👍 on a reel that is on hold = post it (hold.py)
        import reel_post
        reel_post.hold_check()
    except Exception as error:  # never stops the bot; tried again next run
        print("Hold check will be tried again: %s" % type(error).__name__)
    found = kit_folders.everything()  # every post in the six folders, and anything loose
    q = social._load()
    # A post whose TikTok draft is still pending keeps its pictures (TikTok pulls them from the site): 2026-12-18,
    # a ✅ removed 20261218-031143-product's picture before its draft went out.
    # 2026-12-21 (watchman): also kept while a draft that ran out of tries is not sent yet, so a retry can still pull them
    # (the Climax tracker's pictures went at 23:02 UTC, a minute before its tries were reset).
    def _tt_unsent(i):
        return social.TT_DRAFTS and i.get("tt", False if i.get("made", "") >= social.TT_START else True) is False
    live = [i for i in q if i.get("ig") and i.get("th") and not social._tt_pending(i) and not _tt_unsent(i)]
    gone_msgs, gone_files = 0, 0
    for channel, m in [x for _, _, inside in found for x in inside or []]:
        if not _ticked(channel, m):
            continue
        for a in m.get("attachments", []):
            name = a.get("filename", "")
            for i in live:
                for rel in (i.get("images") or [i.get("image", "")]) + i.get("images_other", []):
                    path = os.path.join(SITE, rel)
                    if rel and os.path.basename(rel) == name and os.path.exists(path):
                        os.remove(path)  # the bot's Save step commits the removal
                        gone_files += 1
        try:
            bot.call("DELETE", "/channels/%s/messages/%s" % (channel, m["id"]))
            gone_msgs += 1
        except bot.BotError as error:
            print("✅ cleanup: could not delete a message: %s" % error)
    if gone_msgs:
        print("✅ cleanup: %d message(s) and %d picture(s) removed." % (gone_msgs, gone_files))
    try:  # "3 apps left" on each line; a post with everything done leaves its folder (owner, 2027-01-01)
        kit_folders.sweep(found if not gone_msgs else None)
    except Exception as error:  # never stops the bot; tried again next run
        print("Post kit lines will be tried again: %s" % type(error).__name__)
    # Done button taps: remove that post's own files once it is live everywhere (strict rules in kit_done.py)
    try:
        import kit_done
        kit_done.process()
        kit_done.post_answers()
    except Exception as error:  # never stops the bot; tried again next run
        print("Done taps will be tried again: %s" % type(error).__name__)
    try:  # approved ideas (Mission Control): samples and answers from the cloud task go to #post-kit
        import approved_ideas
        approved_ideas.post()
    except Exception as error:  # never stops the bot; tried again next run
        print("Approved ideas will be tried again: %s" % type(error).__name__)
