"""The post kit's six folders (owner, 2027-01-01: "PostKit would have folders, and each folder would have some type of posts ...
going to be there permanently, except for the material inside. I can just click done and they'll be deleted").

Folder = a private channel under "POST KIT". Post = one line in it with an Open button; the button opens a private thread that holds that
post's pictures or video link and its texts. Every kit goes through `envelope`, which picks the folder (`folder_for`).
`sweep` (every bot run, from kit_cleanup.run) keeps the lines right: "3 apps left", and takes the line and its thread away when the
owner has tapped Done on everything inside. Nothing else ever removes a post that still has something to do.
"""
import re
import time

import bot

FOLDERS = bot.FOLDERS
LONG = re.compile(r"\(long\)|\blong (video|version)|\byearly\b|\bweekly\b", re.I)
ANIME = re.compile(r"^(duel\b|(yu-gi-oh!? )?season (0|zero)\b)", re.I)
PICTURES = {"market": "market", "market-ygo": "market", "spoiler": "new", "tracker": "new", "product": "new", "photo": "photos"}
OPEN = re.compile(r"/channels/%s/(\d+)$" % bot.GUILD_ID)
SIGN = "# ⬇️ "
YOUNG = 20 * 60  # a kit may still be on its way in: never taken away in its first 20 minutes


def picture_kind(item_id):
    """20270101-201612-market-ygo -> market-ygo"""
    return re.sub(r"^[\d-]+", "", str(item_id or ""))


def folder_for(label="", kind=""):
    """Which folder a post goes in. Short combos = Reels, long combos = Long Videos (owner, 2027-01-01)."""
    if kind:
        return PICTURES.get(kind, "photos")
    if ANIME.search(label):
        return "anime"
    if LONG.search(label) and not re.search(r"\bshorts?\b", label, re.I):  # a short cut from a long or weekly video is a short
        return "long"
    return "market" if "market watch" in label.lower() else "reels"


def _day(stamp):
    """"20270101-201612" (UTC) -> "Jan 1" in New York; today when there is no stamp."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    try:
        at = datetime.strptime(str(stamp)[:15], "%Y%m%d-%H%M%S").replace(tzinfo=ZoneInfo("UTC"))
    except ValueError:
        at = datetime.now(ZoneInfo("UTC"))
    return at.astimezone(ZoneInfo("America/New_York")).strftime("%b %-d")


def picture_name(kind, caption, stamp=""):
    """(icon, short name) for the line of a picture post."""
    game = "Yu-Gi-Oh!" if re.search(r"yu-?gi-?oh", caption, re.I) else "One Piece"
    lines = [l.strip(" •") for l in caption.split("\n") if l.strip()] or ["Post"]
    if kind in ("market", "market-ygo"):
        return "🖼️", "%s Market Watch PICTURES - %s" % ("Yu-Gi-Oh!" if kind == "market-ygo" else "One Piece", _day(stamp))
    if kind == "tracker":
        hit = re.search(r"🗺️ (.+?) set tracker", caption)
        return "🗺️", "%s set tracker: %s - %s" % (game, hit.group(1) if hit else "new cards", _day(stamp))
    if kind == "product":
        return "🔔", "%s product: %s" % (game, lines[1] if len(lines) > 1 else lines[0])
    if kind == "spoiler":
        hit = re.search(r"^[•\s]*(.+?) \([A-Z0-9]+-[A-Z]*\d+\)", caption, re.M)
        return "🆕", "%s new card: %s - %s" % (game, hit.group(1) if hit else lines[0], _day(stamp))
    return "📸", lines[0]


def reel_name(label):
    """The line of a video: its label; a daily Market Watch reel gets its day."""
    return "%s VIDEO - %s" % (re.sub(r" reel$", "", label), _day("")) if label.endswith("Market Watch reel") else label


def _messages(channel):
    return sorted(bot.call("GET", "/channels/%s/messages?limit=100" % channel) or [], key=lambda m: int(m["id"]))


def _age(snowflake):
    return time.time() - ((int(snowflake) >> 22) / 1000 + 1420070400)


def _thread(line):
    """The thread a line opens, or None for a loose message."""
    for row in line.get("components") or []:
        for b in row.get("components") or []:
            hit = OPEN.search(b.get("url") or "")
            if hit:
                return hit.group(1)
    return None


def _has_done(m):
    return any(b.get("custom_id") == "kitdone" for row in m.get("components") or [] for b in row.get("components") or [])


def find(folder, file):
    """The thread that already holds this picture or video, or None."""
    for line in reversed(_messages(FOLDERS[folder])):
        thread = _thread(line)
        if not thread:
            continue
        try:
            first = bot.call("GET", "/channels/%s/messages?limit=10&after=0" % thread) or []
        except bot.BotError as error:
            if "404" in str(error):
                continue
            raise
        for m in first:
            if "/" + file in str(m.get("content", "")) or any(a.get("filename") == file for a in m.get("attachments") or []):
                return thread
    return None


def envelope(folder, icon, name, file):
    """(channel to send the kit to, texts already in it). A kit that was cut off half way is finished in the same place, never doubled.
    When Discord refuses a thread the kit goes loose into the folder, so nothing is lost, and the owner's Claude is told."""
    home = FOLDERS[folder]
    there = find(folder, file)
    if there:
        return there, {m.get("content", "") for m in _messages(there)}
    name = re.sub(r"\s+", " ", name.replace(" · ", " - ")).strip()
    name = name if len(name) <= 80 else name[:77].rstrip() + "..."
    thread = None
    try:
        thread = bot.call("POST", "/channels/%s/threads" % home, {"name": ("%s %s" % (icon, name))[:100], "type": 12, "invitable": False,
                                                                  "auto_archive_duration": 10080})["id"]
        bot.call("POST", "/channels/%s/messages" % home, {
            "content": "%s **%s**" % (icon, name.replace("*", "")), "allowed_mentions": {"parse": []},
            "components": [{"type": 1, "components": [{"type": 2, "style": 5, "label": "Open",
                                                       "url": "https://discord.com/channels/%s/%s" % (bot.GUILD_ID, thread)}]}]})
    except bot.BotError as error:
        print("Post kit: no thread (%s), sent loose into the folder." % error)
        if thread:
            try:
                bot.call("DELETE", "/channels/%s" % thread)
            except bot.BotError:
                pass
        try:
            bot.call("POST", "/channels/%s/messages" % bot.TALK, {"allowed_mentions": {"parse": []}, "content":
                "⚠️ **Post kit** · \"%s\" could not get its own line (%s), its texts are loose in the folder. Tell the Social Agent." % (name, error)})
        except bot.BotError:
            pass
        return home, set()
    try:  # shows the post in the owner's own list too; the line works without it
        bot.call("PUT", "/channels/%s/thread-members/%s" % (thread, bot.call("GET", "/guilds/%s" % bot.GUILD_ID)["owner_id"]))
    except bot.BotError as error:
        print("Post kit: owner not added to the thread (%s)" % error)
    return thread, set()


def everything():
    """[(folder channel, line or None, [(channel, message), ...])]: loose messages have line None."""
    out = []
    for home in FOLDERS.values():
        for line in _messages(home):
            thread = _thread(line)
            if not thread:
                out.append((home, None, [(home, line)]))
                continue
            try:
                out.append((home, line, [(thread, m) for m in _messages(thread)]))
            except bot.BotError as error:
                if "404" not in str(error):
                    raise
                out.append((home, line, None))  # its thread is gone
    return out


def apps_left(messages):
    """How many apps still have a text with a Done button."""
    left, here, started = 0, False, False
    for m in messages:
        if str(m.get("content", "")).startswith(SIGN):
            left += started and here
            started, here = True, False
        here = here or _has_done(m)
    return left + (started and here)


def done_signs(messages):
    """Signs of apps whose texts are all done. The Done button (card-watch-worker) removes them at once; this is the safety net."""
    out, sign, here = [], None, False
    for m in messages + [{"content": SIGN}]:
        if str(m.get("content", "")).startswith(SIGN):
            if sign and not here:
                out.append(sign)
            sign, here = m, False
        here = here or _has_done(m)
    return out


def line_text(content, left):
    """The line with what is left to do at its end."""
    base = content.split(" · ")[0]
    return base + (" · %d app%s left" % (left, "" if left == 1 else "s") if left else " · texts done, tap Done on the top message inside")


def sweep(found=None):
    """Lines kept right, finished posts taken away."""
    found = everything() if found is None else found
    awake = {t["id"] for t in (bot.call("GET", "/guilds/%s/threads/active" % bot.GUILD_ID) or {}).get("threads", [])}
    gone = 0
    for home, line, inside in found:
        if line is None:
            continue
        thread = _thread(line)
        try:
            if inside is not None:
                messages = [m for _, m in inside]
                if any(_has_done(m) for m in messages):
                    for m in done_signs(messages) if _age(thread) > YOUNG else []:
                        bot.call("DELETE", "/channels/%s/messages/%s" % (thread, m["id"]))
                    if thread not in awake:  # Discord puts a quiet thread to sleep after 7 days: Done would stop working
                        bot.call("PATCH", "/channels/%s" % thread, {"archived": False})
                    text = line_text(line["content"], apps_left(messages))
                    if text != line["content"] and _age(thread) > 120:
                        bot.call("PATCH", "/channels/%s/messages/%s" % (home, line["id"]), {"content": text, "allowed_mentions": {"parse": []}})
                    continue
                if _age(thread) < YOUNG:
                    continue
                bot.call("DELETE", "/channels/%s" % thread)
            bot.call("DELETE", "/channels/%s/messages/%s" % (home, line["id"]))
            gone += 1
        except bot.BotError as error:
            print("Post kit: a line will be tried again (%s)" % error)
    if gone:
        print("Post kit: %d finished post(s) taken away." % gone)


def problems():
    """For the Investigator: a folder that is missing or that other people can see."""
    have = {c["id"]: c for c in bot.channels()}
    bad = []
    for name, cid in FOLDERS.items():
        c = have.get(cid)
        if not c:
            bad.append("the post kit folder \"%s\" is missing" % name)
        elif not any(o["id"] == bot.GUILD_ID and int(o["deny"]) & 1024 for o in c.get("permission_overwrites") or []):
            bad.append("the post kit folder \"%s\" is not private any more" % name)
    return bad
