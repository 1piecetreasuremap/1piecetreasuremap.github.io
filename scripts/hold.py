"""A reel that came out wrong never posts by itself (owner, 2026-12-22: "If something wrong, it shouldn't be posted.
I should have been notified, and then you will take the okay if something is wrong with it").

The reel waits; one message in #social-agent shows the video and says what is wrong. A person's 👍 on it = post it anyway.
Used by reel_post.py (Market Watch), scheduled_reels.py (weekly reels with "hold": "<what is wrong>") and social.py (picture posts, 2026-12-23)."""
import urllib.parse

OK = "👍"


def _path(channel, msg, mine=False):
    return "/channels/%s/messages/%s/reactions/%s" % (channel, msg, urllib.parse.quote(OK) + ("/@me" if mine else ""))


def ask(label, url, why):
    """Tells the owner and returns the message id (their 👍 is read from it)."""
    import bot
    import social
    channel = social._kit_id()
    m = bot.call("POST", "/channels/%s/messages" % channel, {"allowed_mentions": {"parse": []}, "content":
        "⏸️ **%s is on hold, NOT posted**\nWhat's wrong: %s\nSee it: %s\nTap %s below = post it as it is. No tap = it stays unposted."
        % (label, why[:300], url, OK)})
    try:
        bot.call("PUT", _path(m.get("channel_id", channel), m["id"], mine=True))  # so the owner only has to tap it
    except Exception as error:
        print("Hold: could not add the 👍: %s" % type(error).__name__)
    return m["id"]


def okayed(msg):
    """True only when a person (never a bot) put 👍 on that message."""
    import bot
    import social
    for channel in (bot.TALK, social._kit_id()):  # it was sent to one of the two
        try:
            return any(not u.get("bot") for u in bot.call("GET", _path(channel, msg)) or [])
        except Exception as error:
            print("Hold: no 👍 read in one channel (%s)." % type(error).__name__)
    return False
