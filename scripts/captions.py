"""One place for every caption, hashtag line and YouTube title (owner, 2026-12-24: captions were "boring, and repetitive, and
not interesting at all", "hashtags for all of the platforms need to be worked on").

- Market Watch always opens with "<game> Market Watch · <date>", then one line that is written differently every day.
- Hashtags: Instagram 5 (its limit since Dec 2025), TikTok 5, X 2, Threads 1, YouTube title 2-3 with #shorts. Our game first, then what
  this post is, then what the winning creators use right now (data/scout_feed.json, fresh every 4 hours).
- data/captions.json: the cloud Claude scout searches what works every morning and rewrites that day's texts there
  ({"items": {"<at>|<label>" or "<photo id>": {"ig","th","x","tt","yp","yt"}}, "lines": {kind: {"ygo"|"op": [...]}}, "day"}).
- No line is ever used twice: phrases.py + the cloud's new lines, every used one is in data/caption_log.json.
  The bot only reads that file, checks every text (ok()), and keeps our own text when one fails.
"""
import json
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
FRESH = os.path.join(DATA, "captions.json")
NAME = {"ygo": "Yu-Gi-Oh!", "op": "One Piece"}
CORE = {"ygo": ["yugioh", "yugiohtcg"], "op": ["onepiecetcg", "optcg"]}
MORE = {"ygo": ["yugiohcards", "yugiohcommunity"], "op": ["onepiececardgame", "onepiece"]}
YT = {"ygo": ["yugioh", "shorts"], "op": ["onepiecetcg", "shorts"]}
LIMIT = {"ig": 1900, "th": 500, "x": 280, "tt": 1900, "yp": 1900, "yt": 100}  # under 2,000 so each text fits one Discord message
# Hashtag limits, checked 2026-12-24: Instagram 5 and TikTok 5 (both since 2025), Threads 1 topic (Meta's own page), YouTube ignores ALL of
# them above 60 and shows 3; X has no hard limit, 2 reads best.
TAGS = {"ig": 5, "th": 1, "x": 2, "tt": 5, "yp": 3, "rd": 0}
# never in a public text: chat lines, handles, links, calls to action, how we work
BAD = re.compile(r"https?://|www\.|@\w|link in bio|follow (me|us|for)|comment below|let (me|us) know|\bsubscribe\b|OCG is the Japanese|before the English|"
                 r"nothing skipped|as (you )?asked|\bcaption\b|tcgcsv|treasure map|cheap finds", re.I)


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as h:
            return json.load(h)
    except (OSError, ValueError):
        return default


def game_of(text):
    return "ygo" if re.search(r"yu-gi-oh|yugioh", text or "", re.I) else "op"


def kind_tag(text, game, label=""):
    """The hashtag that says what this post is."""
    s = (label + " " + text).lower()
    ygo = game == "ygo"
    for words, tag in ((r"market watch", "yugiohmarketwatch" if ygo else "tcgprices"), (r"ruling|read it again", "yugiohrulings" if ygo else "optcgrulings"),
                       (r"deck list|top \d+ decks", "yugiohdeck" if ygo else "optcgdecklist"), (r"pack opening|card flip", "packopening"),
                       (r"^quiz:", "cardquiz"), (r"mail day", "mailday"), (r"weekend events", "optcgevents"), (r"revealed|set tracker|new .* product", "yugiohocg" if ygo else "onepiececards"),
                       (r"after launch|holos under", "tcgprices")):
        if re.search(words, s):
            return tag
    return "yugiohcollection" if ygo else "onepiececards"


def hashtags(text, game, label="", most=5, where=""):
    """Our game, what the post is, its own special tags (#structuredeck, #st15), then what wins in the niche now."""
    own = [t.lower() for t in re.findall(r"#(\w+)", text)]
    known = {"tcg", "ygo", "yugiohocg", "cardprices"} | set(CORE[game] + MORE[game])
    try:
        import scout
        trend = scout.extra_tags(game, [], 6)
    except Exception:
        trend = []
    if "yugiohocg" in own:  # Japanese cards
        own.insert(0, "yugiohocg")
        core = [CORE[game][0]] + (["yugiohocg"] if "yugiohtcg" not in own else [CORE[game][1]])
    else:
        core = CORE[game]
    if where == "x":  # only two: our game and the most special one
        core = core[:1] + [t for t in own if t not in known][:1]
    rest = [t for t in dict.fromkeys(trend + MORE[game]) if t not in core]
    n = (datetime.now(ZoneInfo("America/New_York")).toordinal() + len(text)) % max(1, len(rest))  # not the same last two every day
    line = core + [kind_tag(text, game, label)] + [t for t in own if t not in known][:2] + rest[n:] + rest[:n]
    return ["#" + t for t in list(dict.fromkeys(line))[:most]]


def body_of(text):
    """The words without the hashtag lines."""
    return "\n".join(l for l in (text or "").split("\n") if not l.lstrip().startswith("#")).strip()


def tagged(text, game, where, label="", source=""):
    return body_of(text) + "\n\n" + " ".join(hashtags(source or text, game, label, TAGS[where], where))


def size(text, where):
    import social
    return social._x_size(text) if where == "x" else len(text)


def ok(text, where):
    """A text that may go out: right length, right number of hashtags, no chat lines, links or handles, no cut-off."""
    if not isinstance(text, str) or len(text.strip()) < (10 if where == "yt" else 20):
        return False
    n = len(re.findall(r"#\w", text))
    if size(text, where) > LIMIT[where] or BAD.search(text) or "…" in text.split("\n")[0]:
        return False
    if where == "yt":
        return 1 <= n <= 3 and "\n" not in text and "SURGES" not in text and "CRASHES" not in text
    if n > TAGS[where] or n == 0:
        return False
    return not (where == "x" and "?" in body_of(text))  # X texts never ask a question (owner, 2026-12-21)


# ---------- never the same line twice ----------
LOG = os.path.join(DATA, "caption_log.json")
_new = []  # lines used in this run, not saved yet


def _norm(line):
    return re.sub(r"[^a-z0-9{}]+", " ", line.lower()).strip()


def _used():
    return _read(LOG, {}).get("used", []) + _new


def remember():
    """Saves the lines used in this run on GitHub at once, so no other run (or tomorrow's) uses them again."""
    if not _new or os.environ.get("DRY_RUN") == "1":
        return
    import saveflag
    mine = list(_new)
    out = {}

    def change(data):
        data = data if isinstance(data, dict) else {}
        have = data.get("used", [])
        out["d"] = {"used": (have + [m for m in mine if m not in have])[-6000:]}
        return out["d"]
    dump = lambda d: json.dumps(d, indent=0, ensure_ascii=False)
    saveflag.push_json("data/caption_log.json", change, "Caption lines used", dump)
    if not out:
        change(_read(LOG, {}))
    with open(LOG, "w", encoding="utf-8") as h:  # the same text as on GitHub, so the end-of-run save sees no clash
        h.write(dump(out["d"]))
    _new.clear()


def line_for(kind, game, fill, where=""):
    """A line nobody has seen from us: the cloud's new ones first, then our own that were never used, then the one used longest
    ago. The finished sentence is never one that already went out, and it never starts like the last few did."""
    import phrases
    own = {"market": phrases.MARKET, "title": phrases.TITLES, "reveal": phrases.REVEAL, "tracker": phrases.TRACKER, "product": phrases.PRODUCT}[kind]
    fresh = ((_read(FRESH, {}).get("lines") or {}).get(kind) or {})
    fresh = fresh.get(game, []) if isinstance(fresh, dict) else fresh
    used = _used()
    last = {u: n for n, u in enumerate(used)}
    bare = lambda t: re.sub(r"\d+", "", t)  # "48 of 80" after "47 of 80" is the same line to a reader
    near = {bare(u) for u in used}
    starts = {" ".join(u.split()[:2]) for u in used[-24:]}
    turn = (datetime.now(ZoneInfo("America/New_York")).toordinal() * 7 + len(used)) % len(own)
    options = []
    for rank, line in enumerate([l for l in fresh if isinstance(l, str)] + own[turn:] + own[:turn]):
        try:
            made = line.strip().format(**fill)
        except (KeyError, ValueError, IndexError):
            continue  # needs something this post doesn't have
        if (len(made) > (75 if kind == "title" else 170) or BAD.search(made) or "?" in made or "#" in made or "\n" in made or "{" in made
                or re.search(r"\b(surges|crashes)\b", made, re.I) or _norm(made) in last):
            continue
        options.append((bare(_norm(made)) in near, last.get(_norm(line), -1), " ".join(_norm(made).split()[:2]) in starts, rank, line, made))
    if not options:
        return None
    line, made = min(options)[-2:]
    _new.extend(x for x in dict.fromkeys((_norm(line), _norm(made))))
    return made


def limit_tags(text, where):
    """Last check before a text leaves: never more hashtags than the platform allows (extra ones are cut)."""
    n = [0]

    def keep(m):
        n[0] += 1
        return m.group(0) if n[0] <= TAGS[where] else ""
    return re.sub(r"[ \t]+\n", "\n", re.sub(r"#\w+ ?", keep, text)).rstrip()


# ---------- Market Watch ----------
MOVE = r"^[🟢🔴] (.+?)(?: \((.+?)\))?: \$([\d,.]+) → \$([\d,.]+) \(([+-][\d,]+)%\)$"
ICONS = "📈 📊 💹 🔥 ⚡ 🃏 💰 🧾 🛎️ 📰 🎴 👀".split()


def _today():
    return datetime.now(ZoneInfo("America/New_York")).toordinal()


def _num(s):
    return float(str(s).replace(",", ""))


def _nice(v):
    return "$" + ("{:,.0f}".format(v) if v >= 10 else "%.2f" % v)


def moves(text):
    return re.findall(MOVE, text, re.M)


def _fill(rows, game):
    import social
    ups, downs = [r for r in rows if _num(r[4]) > 0], [r for r in rows if _num(r[4]) < 0]
    f = {"game": NAME[game]}
    if ups:
        t = max(ups, key=lambda r: _num(r[4]))
        f.update(up=social._short_name(t[0]), ub="$" + t[2], un="$" + t[3], gain="$%.2f" % (_num(t[3]) - _num(t[2])))
    if downs:
        t = min(downs, key=lambda r: _num(r[4]))
        f.update(down=social._short_name(t[0]), db="$" + t[2], dn="$" + t[3], loss="$%.2f" % (_num(t[2]) - _num(t[3])))
    if rows:
        t = max(rows, key=lambda r: _num(r[3]))
        f.update(rich=social._short_name(t[0]), rn="$" + t[3])
    return f


def market(lines, day, game, shift=0):
    """Every platform's own Market Watch text: always "<game> Market Watch · <date>" first (owner's rule), then a new line and a
    different shape on each platform. lines: the finished 🟢/🔴 lines. shift 1 = the reel, so it differs from the pictures."""
    import phrases
    import social
    rows, src = moves("\n".join(lines)), "Market Watch " + NAME[game]
    fill, turn = _fill(rows, game), _today() * 5 + shift * 2 + (1 if game == "op" else 0)
    up, down = [r for r in rows if _num(r[4]) > 0], [r for r in rows if _num(r[4]) < 0]
    dot = lambda r: "🟢" if _num(r[4]) > 0 else "🔴"
    n_ = lambda r: social._short_name(r[0])
    shapes = (lambda r: "%s %s %s%%" % (dot(r), n_(r), r[4]), lambda r: "%s %s: $%s → $%s" % (dot(r), n_(r), r[2], r[3]),
              lambda r: "%s $%s · %s" % (dot(r), r[3], n_(r)), lambda r: "%s %s%% %s, now $%s" % (dot(r), r[4], n_(r), r[3]))
    out = {}
    for n, where in enumerate(("ig", "th", "x", "tt") if shift else ("ig", "th", "x", "tt", "yp")):  # a reel has no YouTube picture text
        head = "%s %s Market Watch · %s" % (ICONS[(turn + n) % len(ICONS)], NAME[game], day)
        first = line_for("market", game, fill, where) or ""
        a, b = phrases.HEADINGS[(turn + n * 2) % len(phrases.HEADINGS)].split("|")
        note = phrases.NOTES[(turn + n) % len(phrases.NOTES)] if where != "x" else "Prices: TCGplayer"
        full = [l for l in lines if l.startswith("🟢")], [l for l in lines if l.startswith("🔴")]
        shape = shapes[(turn + n) % len(shapes)]
        swap = (turn + n) % 2 and down  # some days the fallers come first
        for keep in range(4, -1, -1):
            blocks = []
            for title, long, short in ((b, full[1], down), (a, full[0], up)) if swap else ((a, full[0], up), (b, full[1], down)):
                part = long if where in ("ig", "yp") else [shape(r) for r in short[:keep]]
                if part:
                    blocks.append((title + ":\n" if where != "x" else "") + "\n".join(part))
            order = [head, first] + blocks + [note]
            text = tagged("\n\n".join(p for p in order if p), game, where, src, src)
            if size(text, where) <= LIMIT[where]:
                break
        out[where] = text
    return out


def market_title(rows, game, shift=0):
    """YouTube: what happened, not which card (owner, 2026-12-24: "nobody's watching" the "<card> SURGES +x%" ones), with hashtags."""
    f = _fill(rows, game)
    for k in ("ub", "un", "db", "dn"):
        if k in f:
            f[k] = _nice(_num(f[k].lstrip("$")))
    return yt(line_for("title", game, f) or "%s Prices Today" % NAME[game], game)


# ---------- everything else ----------
def yt(title, game, label=""):
    """A YouTube title with its hashtags at the end: our game + #shorts, plus one from the niche when there is room."""
    own = re.findall(r"#\w+", title)
    head = re.sub(r"\s*#\w+", "", title).strip()
    if NAME[game].lower().rstrip("!") not in head.lower() and len(head) <= 60:
        head += " | " + (NAME[game] if game == "ygo" else "One Piece TCG")
    tags = list(dict.fromkeys([t.lower() for t in own] + ["#" + t for t in YT[game]]))[:3]
    while len(head + " " + " ".join(tags)) > 100 and len(tags) > 2:
        tags.pop(0)
    room = 99 - len(" ".join(tags))
    if len(head) > room:
        head = head[:room].rsplit(" ", 1)[0].rstrip(" |:,-")
    return head + " " + " ".join(tags)


def _name(text):
    """PRIDE AND SOUL -> Pride and Soul."""
    if not text.isupper():
        return text
    return re.sub(r"(?<=\w )(And|Of|The|In|To|A|An|For)\b", lambda m: m.group(0).lower(), text.title())


def _auto(item, game, label):
    """Reveals, set trackers and new products: the bot's facts, with a different opening line for every platform."""
    raw = body_of(item["caption"])
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    lines, kind = raw.split("\n"), item["id"].split("-", 2)[-1]
    get = lambda p: (re.search(p, raw) or [None, ""])[1].strip()
    fill = {"game": "Yu-Gi-Oh!" if game == "ygo" else "One Piece"}
    if kind == "spoiler":
        body = "\n".join(lines[1:]).strip()
        first = next((l for l in lines[1:] if l.strip()), "").lstrip("• ")
        fill.update(name=re.sub(r"\s*\([A-Z0-9]+-[A-Z0-9]+\).*$| · .*$", "", first).strip())
        if get(r"📦 (.+)"):
            fill["set"] = _name(get(r"📦 (.+)"))
        if get(r"📅 (?:Release: )?(.+)"):
            fill["date"] = get(r"📅 (?:Release: )?(.+)")
        what = "reveal"
    elif kind == "tracker":
        m = re.search(r"^\S+ (.+?) set tracker: (\d+) of (\d+)", raw)
        if not m:
            return None
        body, what = raw, "tracker"
        fill.update(set=m[1], shown=m[2], total=m[3])
        if int(m[3]) > int(m[2]):
            fill["left"] = str(int(m[3]) - int(m[2]))
    else:
        body, what = "\n".join(lines[1:]).strip(), "product"
        fill["name"] = _name(next((l for l in lines[1:] if l.strip()), "").strip())
    out = {}
    for where in ("ig", "th", "x", "tt", "yp"):
        first = line_for(what, game, fill, where)
        if not first:
            return None
        part = body.split("\n")
        while True:
            t = tagged(first + "\n\n" + "\n".join(part).strip(), game, where, label or lines[0], item["caption"])
            if size(t, where) <= LIMIT[where] or not part:
                break
            part.pop()
        out[where] = t
    return out


KEY = {"ig": "caption", "th": "th_text", "x": "x_text", "tt": "tt_text", "yp": "yp_text"}


def prepare(item, reel=False):
    """Right before a post goes to the kit: its own text for every platform (today's rewritten ones first), right hashtags, no line
    used before. trend_tags marks it as done (saveflag keeps them together)."""
    if item.get("trend_tags") is not None or not item.get("caption"):
        return item
    import social
    item.setdefault("as_made", item["caption"])  # social._add() compares with this: a rewritten post is never queued twice
    label = item.get("label", "")
    game = item.get("game") or game_of(item["caption"])
    raw = item["caption"]
    fresh = _read(FRESH, {}).get("items", {}).get(("%s|%s" % (item.get("at"), label)) if reel else item.get("id"), {})
    fresh = fresh if isinstance(fresh, dict) else {}
    head = raw.split("\n")[0]
    made = None
    if "Market Watch ·" not in head and not reel and re.search(r"-(spoiler|tracker|product)$", item.get("id", "")):
        made = _auto(item, game, label)
    seen = set(_used())
    for where, key in KEY.items():
        if reel and where == "yp":
            continue
        text = fresh.get(where)
        if not (ok(text, where) and _norm(text.split("\n")[0]) not in seen):
            text = (made or {}).get(where) or (raw if where == "ig" else item.get(key))
            if not text:
                text = social.x_text(raw, "", video=reel) if where == "x" else raw
        full = tagged(text, game, where, label, raw)
        if size(full, where) > LIMIT[where]:
            full = social._fit_text(full, LIMIT[where], TAGS[where], social._x_size if where == "x" else len)
        item[key] = limit_tags(full, where)
        if "Market Watch ·" not in head:
            first = _norm(item[key].split("\n")[0])
            if first not in seen:
                _new.append(first)
                seen.add(first)
    if reel:
        item["yt_title"] = fresh["yt"] if ok(fresh.get("yt"), "yt") else item.get("yt_title") or yt(item.get("title") or social.youtube_title(raw), game, label)
    item["trend_tags"] = re.findall(r"#(\w+)", item["caption"])
    try:
        remember()
    except Exception as error:  # the lines are saved again with the next post
        print("Caption lines not saved yet: %s" % type(error).__name__)
    return item


KEEP = ("caption", "as_made", "trend_tags", "th_text", "x_text", "tt_text", "yp_text", "yt_title", "ig_by_hand", "th_by_hand")  # saved together (saveflag.py)
