"""✅ cleanup for #post-kit (owner, 2026-12-11: "set up the ✅ emoji cleanup").

The owner reacts ✅ on a #post-kit message = done with it. Each bot run (on GitHub, Mac off):
- deletes that message; if it belongs to a kit (📦 pictures or 🎬 reel + its X / YouTube / TikTok texts),
  the whole kit goes;
- removes the kit's pictures from the site (posts/) when that post is live on Instagram AND Threads.
  Anything not posted yet keeps its pictures.
Videos (GitHub release) and Mac copies are removed by cleanup_posted.py on the Mac ("done with post kit").
Only a ✅ from a person counts, never from a bot."""
import os
import time
import urllib.parse

import bot
import social

DONE = "✅"
HEADS = ("📦", "🎬")                 # start of a kit
ALONE = ("⚠️", "⏰", "📣", "▶️", "🏆")  # notices that stand alone
SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def _when(m):
    return time.mktime(time.strptime(m["timestamp"][:19], "%Y-%m-%dT%H:%M:%S"))


def _groups(msgs):
    """msgs oldest first -> list of message groups (a kit = its head + the texts sent right after it)."""
    out, cur = [], None
    for m in msgs:
        text, mine = m.get("content", ""), m["author"].get("bot")
        if mine and text.startswith(HEADS):
            cur = [m]
            out.append(cur)
        elif mine and cur and not text.startswith(ALONE) and _when(m) - _when(cur[0]) < 600:
            cur.append(m)
        else:
            cur = None
            out.append([m])
    return out


def _ticked(channel, m):
    if not any(r.get("emoji", {}).get("name") == DONE for r in m.get("reactions", [])):
        return False
    who = bot.call("GET", "/channels/%s/messages/%s/reactions/%s" % (channel, m["id"], urllib.parse.quote(DONE)))
    return any(not u.get("bot") for u in who or [])


def run():
    channel = social._kit_id()
    msgs = sorted(bot.call("GET", "/channels/%s/messages?limit=100" % channel) or [], key=lambda m: int(m["id"]))
    q = social._load()
    # A post whose TikTok draft is still pending keeps its pictures (TikTok pulls them from the site): 2026-12-18,
    # a ✅ removed 20261218-031143-product's picture before its draft went out.
    live = [i for i in q if i.get("ig") and i.get("th") and not social._tt_pending(i)]
    gone_msgs, gone_files = 0, 0
    for group in _groups(msgs):
        if not any(_ticked(channel, m) for m in group):
            continue
        for m in group:
            for a in m.get("attachments", []):
                name = a.get("filename", "")
                for i in live:
                    for rel in i.get("images") or [i.get("image", "")]:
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
