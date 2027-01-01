"""Discord helper for the scheduled jobs. The token comes from the DISCORD_TOKEN secret."""
import json
import os
import re
import time
import urllib.error
import urllib.request

GUILD_ID = "1574850799199068343"  # the only server allowed
API = "https://discord.com/api/v10"
T0 = time.time()  # when this run started (reel_watch.py keeps inside the run's 10 minutes)
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
# Every bot message in #post-kit gets a "Done" button: one tap deletes only that message, at once
# (the Cloudflare helper card-watch-worker/worker.js does it). Owner, 2026-12-21: "Add the button".
# The post kit = six folders (owner, 2027-01-01), each a private channel; which post goes where: kit_folders.py. They replaced #post-kit.
FOLDERS = {"market": "1588666729700261922", "new": "1588666731440767108", "reels": "1588666733135401011", "anime": "1588666734234042440", "long": "1588666735106724050", "photos": "1588666736516014093"}
KIT = FOLDERS["reels"]  # where a stray kit message lands; alerts sent here go on to #social-agent and the boss channels (_room)
# One place to talk (owner, 2026-12-22: "I could have just made one channel and talked to you from it"): alerts, answers, samples and
# reminders go to #social-agent in the owner's private server; #post-kit only holds what they copy or share.
TALK = "1584829185933971536"
# Each boss reports in its own channel (owner, 2027-01-01: "These reports have to directly come from them"); #social-agent = critical things only.
RESEARCH, PREP, PUBLISH = "1588084661257511043", "1588435100532736131", "1588435101899817102"
ROOMS = (TALK, RESEARCH, PREP, PUBLISH)
_TALK = re.compile(r"⚠️ \*\*|🔍 \*\*Checked|⏰ Reminder:|🔎 TikTok drafts|⏸️ \*\*|🧹 \*\*|🔭 \*\*Scout|💡 \*\*")  # never a caption: those have no **


def _room(body):
    """The Scout's ideas = #research, idea samples and answers = #prep, everything else that is talk = #social-agent."""
    text = str(body.get("content", ""))
    return RESEARCH if text.startswith("🔭 **Scout") else PREP if text.startswith("💡 **") else TALK


def _is_talk(path, body):
    text = str((body or {}).get("content", "")) if isinstance(body, dict) else ""
    return path == "/channels/%s/messages" % KIT and bool(_TALK.match(text) or "Tell the Social Agent" in text)


DONE_BUTTON = [{"type": 1, "components": [{"type": 2, "style": 2, "label": "Done", "emoji": {"name": "✅"},
                                            "custom_id": "kitdone"}]}]


# Alerts ("Tell the Social Agent") also get "Check it": one tap asks Claude to look into it; the Watchman picks it up on its
# next run (within 2 h), fixes it and replies in #post-kit (owner, 2026-12-21: "put another button that sends back to you a
# signal to check what's going on").
ALERT_BUTTONS = [{"type": 1, "components": DONE_BUTTON[0]["components"] + [
    {"type": 2, "style": 1, "label": "Check it", "emoji": {"name": "🔍"}, "custom_id": "kitcheck"}]}]


def _with_done(path, body):
    if path in ["/channels/%s/messages" % c for c in tuple(FOLDERS.values()) + ROOMS] and isinstance(body, dict) and "components" not in body:
        alert = "Tell the Social Agent" in str(body.get("content", ""))
        body = dict(body, components=ALERT_BUTTONS if alert else DONE_BUTTON)
    return body


class BotError(Exception):
    pass


# Every text in #post-kit has a button under it that opens its app (owner, 2026-12-31: "include a link to each app ... I press it,
# first of all I copy, and then I press, and then I go there and I just paste it ... make this as a base role for everything").
# The button also says which app the text is for. These addresses open the phone app itself when it is installed.
APPS = {"ig": ("Instagram", "https://www.instagram.com/"), "th": ("Threads", "https://www.threads.com/"),
        "x": ("X", "https://x.com/compose/post"), "tt": ("TikTok", "https://www.tiktok.com/"),
        "rd": ("Reddit", "https://www.reddit.com/submit"), "yp": ("YouTube", "https://www.youtube.com/"),
        "yt": ("YouTube", "https://www.youtube.com/")}


# An app with several texts gets ONE big sign before them and ONE open button, under the title, the first text to copy (owner, 2027-01-01,
# picked sample 1: "It's really clear" ... "just one open YouTube button on one of them"). The other texts only have Done.
# Every app has the same big sign, the one-text apps too (owner, 2027-01-01: "All other platforms should have the same thing ... the same size,
# the same format").
SIGNS = {"ig": ("INSTAGRAM", "Caption"), "th": ("THREADS", "Caption"), "x": ("X", "Caption"), "tt": ("TIKTOK", "Caption"),
         "rd": ("REDDIT", "Title → Text"), "yt": ("YOUTUBE", "Title → Description → Tags"), "yp": ("YOUTUBE", "Post")}


def sign(where):
    """Only the sign, no line under it (owner, 2027-01-01: "I don't need this extra explanation. I just need the sign. That's it")."""
    return "# ⬇️ %s" % SIGNS[where][0]


def _first(where, part):
    """True for the first text of an app: the sign goes above it and the open button under it."""
    return part == "title" or "→" not in SIGNS[where][1]


def app_buttons(where, part="", group=""):
    """Done + "Open <app>". group = the subreddit (r/yugioh), so Reddit opens in the right place."""
    if not _first(where, part):
        return DONE_BUTTON
    name, url = APPS[where]
    if where == "rd" and group:
        url = "https://www.reddit.com/%s/submit" % group
    links = [{"type": 2, "style": 5, "label": "Open %s" % name, "url": url}]
    return [{"type": 1, "components": DONE_BUTTON[0]["components"] + links}]


def kit_text(channel, text, where, part="", group="", have=()):
    """One text to copy, with its app button under it. A button problem never keeps the text from the owner.
    have = the texts already in that post's thread: a kit that was cut off is finished, never doubled."""
    if text.strip() in have:
        return None
    path, body = "/channels/%s/messages" % channel, {"content": text, "allowed_mentions": {"parse": []}, "flags": 4}
    if where != "yt" and _first(where, part):  # the YouTube video's sign is the top of its own first message (youtube.py)
        try:
            call("POST", path, {"content": sign(where), "allowed_mentions": {"parse": []}})
        except BotError as error:
            print("Post kit: sent without its sign (%s)" % error)
    try:
        return call("POST", path, dict(body, components=app_buttons(where, part, group)))
    except BotError as error:
        if "400" not in str(error):
            raise
        print("Post kit: sent without its app button (%s)" % error)
        return call("POST", path, body)


def call(method, path, body=None):
    token = os.environ.get("DISCORD_TOKEN", "").strip()
    if not token:
        raise BotError("The DISCORD_TOKEN secret is missing.")
    if method == "POST":
        body = _with_done(path, body)
        if _is_talk(path, body):
            # short alerts (owner, 2027-01-01: "make them short"): the Check it button is enough, no "Tell the Social Agent" line
            body = dict(body, content=re.sub(r"\.? *Tell the Social Agent(?: in Claude)?\.?$", ".", str(body.get("content", ""))))
            try:
                return call(method, "/channels/%s/messages" % _room(body), body)
            except BotError as error:  # an alert is never lost: the post kit gets it instead
                print("Its own channel was not reached (%s), sent to the post kit." % error)
    data = None if body is None else json.dumps(body).encode()
    for attempt in range(3):
        request = urllib.request.Request(API + path, data=data, method=method, headers={
            "Authorization": "Bot " + token, "Content-Type": "application/json",
            "User-Agent": "DiscordBot (https://1piecetreasuremap.github.io, 1.0)"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read() or b"null")
        except urllib.error.HTTPError as error:
            if error.code == 429:
                try:
                    wait = float(json.loads(error.read()).get("retry_after", 1))
                except (ValueError, TypeError, AttributeError):
                    wait = 1.0
                if wait > 60:
                    raise BotError("Discord asked the bot to wait.")
                time.sleep(wait)
                continue
            if method == "GET" and error.code in (500, 502, 503, 504) and attempt < 2:
                time.sleep(5 * (attempt + 1))  # short Discord outage (Dec 22, 2026); reads only, so nothing posts twice
                continue
            raise BotError("Discord error %s" % error.code)
        except urllib.error.URLError:
            raise BotError("Could not reach Discord.")
    raise BotError("Discord is rate limiting the bot.")


def channels():
    return call("GET", "/guilds/%s/channels" % GUILD_ID)


def find(items, channel_id):
    for item in items:
        if item["id"] == channel_id:
            return item
    raise BotError("That channel is not in the server.")


def send_file(channel_id, path, content=""):
    """Post one picture (with optional text) to a channel."""
    return send_files(channel_id, [path], content)


def send_files(channel_id, paths, content="", components=None):
    """Post up to 10 pictures (with optional text) in one message."""
    import uuid
    token = os.environ.get("DISCORD_TOKEN", "").strip()
    if not token:
        raise BotError("The DISCORD_TOKEN secret is missing.")
    edge = uuid.uuid4().hex
    names = [os.path.basename(p) for p in paths]
    payload = json.dumps(_with_done("/channels/%s/messages" % channel_id, {
        "content": content, "allowed_mentions": {"parse": []}, **({"components": components} if components else {}),
        "attachments": [{"id": i, "filename": n} for i, n in enumerate(names)]}))
    body = ("--%s\r\nContent-Disposition: form-data; name=\"payload_json\"\r\nContent-Type: application/json\r\n\r\n%s\r\n"
            % (edge, payload)).encode()
    for i, (path, name) in enumerate(zip(paths, names)):
        with open(path, "rb") as handle:
            picture = handle.read()
        body += ("--%s\r\nContent-Disposition: form-data; name=\"files[%d]\"; filename=\"%s\"\r\nContent-Type: image/jpeg\r\n\r\n"
                 % (edge, i, name)).encode() + picture + b"\r\n"
    body += ("--%s--\r\n" % edge).encode()
    request = urllib.request.Request(API + "/channels/%s/messages" % channel_id, data=body, method="POST", headers={
        "Authorization": "Bot " + token, "Content-Type": "multipart/form-data; boundary=" + edge,
        "User-Agent": "DiscordBot (https://1piecetreasuremap.github.io, 1.0)"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise BotError("Discord error %s" % error.code)
    except urllib.error.URLError:
        raise BotError("Could not reach Discord.")
