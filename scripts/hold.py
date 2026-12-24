"""A reel that came out wrong never posts by itself (owner, 2026-12-22: "If something wrong, it shouldn't be posted.
I should have been notified, and then you will take the okay if something is wrong with it").

The reel waits; one message in #social-agent shows the video and says what is wrong. A person's 👍 on it = post it anyway.
Used by reel_post.py (Market Watch), scheduled_reels.py (weekly reels with "hold": "<what is wrong>") and social.py (picture posts, 2026-12-23)."""
import urllib.parse

OK = "👍"
CLOSED = "Reading your answer"  # worker.js puts this on the message when the owner taps Done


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


def _find(msg):
    """(channel, message), or (None, None) when it is really gone from both places. No answer from Discord = an error, never "gone"."""
    import bot
    import social
    for channel in (bot.TALK, social._kit_id()):  # it was sent to one of the two
        try:
            return channel, bot.call("GET", "/channels/%s/messages/%s" % (channel, msg))
        except bot.BotError as error:
            if "404" not in str(error):
                raise
    return None, None


def okayed(msg):
    """True only when a person (never a bot) put 👍 on that message. None = the owner tapped Done without a 👍: it stays unposted.
    Done leaves an on-hold message up (worker.js, CLOSED) until this has read it: on 2026-12-24 Done removed the message, and the
    owner's 👍 with it, before the bot had looked, so the post never went out."""
    import bot
    channel, m = _find(msg)
    if not m:
        print("Hold: the message is gone, no 👍 to read.")
        return False
    path = "/channels/%s/messages/%s" % (channel, msg)
    if any(not u.get("bot") for u in bot.call("GET", _path(channel, msg)) or []):
        try:  # say it was seen; a normal message from here on, so Done removes it at once
            bot.call("PATCH", path, {"content": "👍 **Got it, posting it now.**", "embeds": [], "components": bot.DONE_BUTTON})
        except Exception as error:
            print("Hold: 👍 seen, message not changed (%s)." % type(error).__name__)
        return True
    if CLOSED in str(m.get("content", "")):
        bot.call("DELETE", path)
        return None
    return False


def lost(msg):
    """For the watchdog: the message is gone although nobody's answer was read."""
    try:
        return _find(msg)[1] is None
    except Exception:
        return False
