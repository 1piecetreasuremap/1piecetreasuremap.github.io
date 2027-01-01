"""The post kit (owner, 2027-01-01): six folders, each a private channel under "POST KIT". Inside each folder one PERMANENT thread per game
("we just need two channels ... permanent ones ... anything inside of them that I clicked on should be gone ... they stay, and then you
keep refill them"). Anime = one thread per episode or duel with all its parts inside, gone when the last part is done.
One post in a thread = a title ("# 🎬 VIDEO"), its pictures or video link, then a sign + text(s) per app. Done removes a text; the last one
of an app takes the sign, the last one of a post takes the title. The Done button does that at once (card-watch-worker/worker.js tidyKit);
`sweep` (every bot run, from kit_cleanup.run) is the safety net and keeps the permanent threads awake.
Every kit goes through `place`; the folder comes from `folder_for`, the thread from `room_for`, the title from `reel_title` / `picture_title`.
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
YOUNG = 3 * 60  # a post may still be on its way in: nothing is tidied in its first 3 minutes
ICONS = {"Yu-Gi-Oh!": "🃏", "One Piece": "🏴‍☠️"}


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


def room_for(folder, label="", text="", game=""):
    """The thread's name: the game, or the episode / duel for anime."""
    if folder == "anime":
        hit = re.search(r"season (?:0|zero) episode (\d+)", label, re.I)
        if hit:
            return "Season 0 Episode %s" % hit.group(1)
        return re.sub(r"\s*(\([^)]*\)|-?\s*part \d+)", "", re.sub(r"^duel:?\s*", "", label, flags=re.I), flags=re.I).strip() or "Duel"
    if game in ("ygo", "op"):
        return "Yu-Gi-Oh!" if game == "ygo" else "One Piece"
    for words in (label, text):
        ygo, op = re.search(r"yu-?gi-?oh|#ygo", words, re.I), re.search(r"one ?piece|optcg", words, re.I)
        if ygo or op:
            return "Yu-Gi-Oh!" if ygo and (not op or ygo.start() < op.start()) else "One Piece"
    return "One Piece"


def _short(text, most=70):
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= most else text[:most - 3].rstrip() + "..."


def picture_title(kind, caption):
    lines = [l.strip(" •") for l in caption.split("\n") if l.strip()] or ["Post"]
    if kind in ("market", "market-ygo"):
        return "🖼️ PICTURES"
    if kind == "tracker":
        hit = re.search(r"🗺️ (.+?) set tracker", caption)
        return "🗺️ Set tracker: %s" % (hit.group(1) if hit else "new cards")
    if kind == "product":
        return "🔔 " + _short(lines[1] if len(lines) > 1 else lines[0])
    if kind == "spoiler":
        hit = re.search(r"^[•\s]*(.+?) \([A-Z0-9]+-[A-Z]*\d+\)", caption, re.M)
        return "🆕 " + _short(hit.group(1) if hit else lines[0])
    return "📸 " + _short(lines[0])


def reel_title(label):
    """No dates, no game names: the channel already says them (owner, 2027-01-01)."""
    part = re.search(r"\bpart (\d+)", label, re.I)
    if ANIME.search(label):
        return "🎬 PART %s" % part.group(1) if part else "🎬 VIDEO"
    if "market watch" in label.lower():
        short = re.search(r"\bshort\b\s*(\d*)", label, re.I)
        every = re.search(r"\b(yearly|weekly)\b", label, re.I)
        return "🎬 " + (("SHORT " + short.group(1)).strip() if short else every.group(1).upper() + " VIDEO" if every else "VIDEO")
    plain = re.sub(r"\s*\((yu-gi-oh!|one piece|long|short|[a-z]{3} \d+)[^)]*\)|\s*\b\d{4}-\d\d-\d\d\b", "", label, flags=re.I)
    plain = re.sub(r"(?<=:)\s*(yu-gi-oh!|one piece)(?=\s|$)", "", plain, flags=re.I).strip(" :-")
    return "🎬 " + _short(plain or label)


def _messages(channel):
    """Every message, oldest first (a permanent thread can hold more than Discord's 100 a page)."""
    out, before = [], ""
    while True:
        page = bot.call("GET", "/channels/%s/messages?limit=100%s" % (channel, before)) or []
        out += page
        if len(page) < 100:
            return sorted(out, key=lambda m: int(m["id"]))
        before = "&before=" + page[-1]["id"]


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


def _title(m):
    text = str(m.get("content", ""))
    return text.startswith("# ") and not text.startswith(SIGN)


def sections(messages):
    """The posts in a thread, each a list of messages starting with its title. Discord's own notes are left out."""
    out = []
    for m in messages:
        if m.get("type", 0) != 0:
            continue
        if _title(m) or not out:
            out.append([])
        out[-1].append(m)
    return out


def _holds(section, file):
    return any("/" + file in str(m.get("content", "")) or any(a.get("filename") == file for a in m.get("attachments") or []) for m in section)


def dead(messages):
    """What a tap on Done leaves behind: signs without texts, titles of finished posts."""
    out = []
    for section in sections(messages):
        if not any(_has_done(m) for m in section):
            out += section
            continue
        sign, here = None, False
        for m in section + [{"content": SIGN}]:
            if str(m.get("content", "")).startswith(SIGN):
                if sign and not here:
                    out.append(sign)
                sign, here = m, False
            here = here or _has_done(m)
    return out


def posts_left(messages):
    return sum(any(_has_done(m) for m in section) for section in sections(messages))


def line_text(content, left):
    return content.split(" · ")[0] + (" · %d to post" % left if left else " · nothing to post")


def _buttons(m):
    """A message's buttons, ready to send again."""
    return [{"type": 1, "components": [{k: b[k] for k in ("type", "style", "label", "url", "custom_id", "emoji") if k in b} for b in row["components"]]}
            for row in m.get("components") or []]


def room(folder, name):
    """(thread, its line) for a game or an episode; made the first time it is needed."""
    home = FOLDERS[folder]
    for line in _messages(home):
        if _thread(line) and "**%s**" % name in str(line.get("content", "")):
            return _thread(line), line
    icon = ICONS.get(name, "🎬")
    thread = bot.call("POST", "/channels/%s/threads" % home, {"name": ("%s %s" % (icon, name))[:100], "type": 12, "invitable": False,
                                                              "auto_archive_duration": 10080})["id"]
    try:
        line = bot.call("POST", "/channels/%s/messages" % home, {
            "content": "%s **%s** · nothing to post" % (icon, name), "allowed_mentions": {"parse": []},
            "components": [{"type": 1, "components": [{"type": 2, "style": 5, "label": "Open",
                                                       "url": "https://discord.com/channels/%s/%s" % (bot.GUILD_ID, thread)}]}]})
    except bot.BotError:
        bot.call("DELETE", "/channels/%s" % thread)
        raise
    try:  # shows the thread in the owner's own list too; the line works without it
        bot.call("PUT", "/channels/%s/thread-members/%s" % (thread, bot.call("GET", "/guilds/%s" % bot.GUILD_ID)["owner_id"]))
    except bot.BotError as error:
        print("Post kit: owner not added to the thread (%s)" % error)
    return thread, line


def place(folder, name, title, file):
    """(channel to send the post to, what is already there: texts and file names). Puts the title first when the post is new.
    A post that was cut off is finished, never doubled; when something newer came after it, it moves down whole so its texts stay together.
    Discord refuses = the post goes loose into the folder and the owner's Claude is told: nothing is lost."""
    try:
        thread, line = room(folder, name)
        messages = _messages(thread)
    except bot.BotError as error:
        print("Post kit: no thread (%s), sent loose into the folder." % error)
        try:
            bot.call("POST", "/channels/%s/messages" % bot.TALK, {"allowed_mentions": {"parse": []}, "content":
                "⚠️ **Post kit** · the %s channel could not be opened (%s), a post is loose in its folder. Tell the Social Agent." % (name, error)})
        except bot.BotError:
            pass
        return FOLDERS[folder], set()
    found = sections(messages)
    mine = next((s for s in reversed(found) if _holds(s, file)), None)
    if mine:
        if mine is not found[-1] and not any(m.get("attachments") for m in mine):
            for m in mine:
                bot.call("POST", "/channels/%s/messages" % thread, {"content": m["content"], "flags": 4, "allowed_mentions": {"parse": []}, "components": _buttons(m)})
            for m in mine:
                bot.call("DELETE", "/channels/%s/messages/%s" % (thread, m["id"]))
        return thread, {m.get("content", "") for m in mine} | {a.get("filename") for m in mine for a in m.get("attachments") or []}
    bot.call("POST", "/channels/%s/messages" % thread, {"content": "# " + title, "allowed_mentions": {"parse": []}, "components": []})
    try:
        bot.call("PATCH", "/channels/%s/messages/%s" % (FOLDERS[folder], line["id"]),
                 {"content": line_text(line["content"], posts_left(messages) + 1), "allowed_mentions": {"parse": []}})
    except bot.BotError as error:
        print("Post kit: the count is put right on the next run (%s)" % error)
    return thread, set()


def video(channel, url, have):
    """The download link, with the Done that removes the video everywhere (GitHub + the Mac)."""
    if not any(url in str(t) for t in have):
        bot.call("POST", "/channels/%s/messages" % channel, {"content": "⬇️ Download the video: %s" % url, "flags": 4, "allowed_mentions": {"parse": []},
                                                             "components": bot.DONE_BUTTON})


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


def sweep(found=None):
    """Leftovers of done posts taken away, counts right, permanent threads awake, finished episodes gone."""
    found = everything() if found is None else found
    awake = {t["id"] for t in (bot.call("GET", "/guilds/%s/threads/active" % bot.GUILD_ID) or {}).get("threads", [])}
    for home, line, inside in found:
        if line is None:
            continue
        thread = _thread(line)
        try:
            if inside is None:
                bot.call("DELETE", "/channels/%s/messages/%s" % (home, line["id"]))
                continue
            messages = [m for _, m in inside]
            left = posts_left(messages)
            if home == FOLDERS["anime"] and not left and all(_age(m["id"]) > YOUNG for m in messages) and _age(thread) > YOUNG:
                bot.call("DELETE", "/channels/%s" % thread)
                bot.call("DELETE", "/channels/%s/messages/%s" % (home, line["id"]))
                continue
            if thread not in awake:  # Discord puts a quiet thread to sleep after 7 days: it would leave the owner's list
                bot.call("PATCH", "/channels/%s" % thread, {"archived": False})
            if messages and _age(messages[-1]["id"]) > YOUNG:
                for m in dead(messages):
                    bot.call("DELETE", "/channels/%s/messages/%s" % (thread, m["id"]))
            text = line_text(line["content"], left)
            if text != line["content"]:
                bot.call("PATCH", "/channels/%s/messages/%s" % (home, line["id"]), {"content": text, "allowed_mentions": {"parse": []}})
        except bot.BotError as error:
            print("Post kit: a channel will be tried again (%s)" % error)


def empty(found):
    """Only when the owner said everything in the post kit is posted: every post out, the permanent threads stay."""
    for home, line, inside in found:
        for channel, m in inside or []:
            if m.get("type", 0) == 0:
                bot.call("DELETE", "/channels/%s/messages/%s" % (channel, m["id"]))
    sweep()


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
