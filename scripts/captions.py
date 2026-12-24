"""One place for every caption, hashtag line and YouTube title (owner, 2026-12-24: captions were "boring, and repetitive, and
not interesting at all", "hashtags for all of the platforms need to be worked on").

- Market Watch always opens with "<game> Market Watch · <date>", then one line that is written differently every day.
- Hashtags: Instagram 5 (its limit since Dec 2025), TikTok 5, X 2, Threads 1, YouTube title 2-3 with #shorts. Our game first, then what
  this post is, then what the winning creators use right now (data/scout_feed.json, fresh every 4 hours).
- data/captions.json: the cloud Claude scout searches what works every morning and rewrites that day's texts there
  ({"items": {"<at>|<label>" or "<photo id>": {"ig","th","x","tt","yt"}}, "market": {"ygo"|"op": {"up","down"}}, "day"}).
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
LIMIT = {"ig": 1900, "th": 500, "x": 280, "tt": 1900, "yt": 100}  # under 2,000 so each text fits one Discord message
TAGS = {"ig": 5, "th": 1, "x": 2, "tt": 5}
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
                       (r"mail day", "mailday"), (r"weekend events", "optcgevents"), (r"revealed|set tracker|new .* product", "yugiohocg" if ygo else "onepiececards"),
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
    line = core + [kind_tag(text, game, label)] + [t for t in own if t not in known][:2] + trend + MORE[game]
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


# ---------- Market Watch ----------
UP = ("Bulk box yesterday, ${now} today. {name} says hi.@cheap",
      "One night, ${gain} more. That's {name} for you.",
      "You could grab {name} for ${before} yesterday. Today it's ${now}.",
      "Quiet market, then {name} happened: ${before} to ${now}.",
      "The binder page with {name} on it just got better. ${now}, up from ${before}.",
      "Today's headline is {name}, from ${before} all the way to ${now}.",
      "Of every card we track, nothing moved like {name}. ${now}, up from ${before}.",
      "Yesterday ${before}. Today ${now}. Good day to own {name}.",
      "Four up, four down, and {name} steals the show at ${now}.@even")
DOWN = ("Ouch. ${loss} gone from {name} in a single day.",
        "Rough one for {name}: ${before} yesterday, ${now} now.",
        "The waiting game paid off. {name} slid from ${before} to ${now}.",
        "Gravity found {name}. ${before} down to ${now}.",
        "Today's biggest slide belongs to {name}, now ${now}.",
        "Not a fun day to be holding {name}: ${before} to ${now}.",
        "Four up, four down, and {name} took the worst of it: ${now}.@even")
YT_UP = ("This ${b0} {game} Card Is ${n0} Now 😳", "{game} Cards That Blew Up Overnight 📈", "The {game} Card Everyone Forgot Hit ${n0}",
         "From ${b0} to ${n0} in ONE Day | {game} Prices", "{game} Market Watch: Today's Wildest Jump 🔥", "This {game} Card Woke Up Today 👀")
YT_DOWN = ("This ${b0} {game} Card Is Only ${n0} Now 😬", "{game} Cards Falling FAST Today 📉", "${l0} GONE Overnight | {game} Prices",
           "This {game} Card Just Got Way Cheaper 👀", "{game} Market Watch: Today's Worst Drop 💀")
MOVE = r"^[🟢🔴] (.+?)(?: \((.+?)\))?: \$([\d,.]+) → \$([\d,.]+) \(([+-][\d,]+)%\)$"


def _day_number(day=""):
    return datetime.now(ZoneInfo("America/New_York")).toordinal()


def _num(s):
    return float(str(s).replace(",", ""))


def _nice(v):
    return "{:,.0f}".format(v) if v >= 10 else ("%.2f" % v)


def moves(text):
    return re.findall(MOVE, text, re.M)


def _top(rows):
    return max(rows, key=lambda r: abs(_num(r[4])))


def opener(rows, game, shift=0):
    """The one line under the date. Never the same wording twice in a week; the cloud's line of the day wins when it is fresh and clean."""
    import social
    top = _top(rows)
    before, now, up = _num(top[2]), _num(top[3]), _num(top[4]) > 0
    ups = sum(_num(r[4]) > 0 for r in rows)
    fill = {"name": social._short_name(top[0]), "before": top[2], "now": top[3], "gain": "%.2f" % (now - before), "loss": "%.2f" % (before - now)}
    fresh = _read(FRESH, {})
    line = ((fresh.get("market") or {}).get(game) or {}).get("up" if up else "down")
    if shift == 0 and line and fresh.get("day") == datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d") and "{name}" in line:
        try:
            made = line.format(**fill)
            if len(made) <= 160 and not BAD.search(made) and "?" not in made and "#" not in made and "\n" not in made:
                return made
        except (KeyError, ValueError, IndexError):
            pass
    pool = [l for l in (UP if up else DOWN) if (not l.endswith("@cheap") or before < 2) and (not l.endswith("@even") or (ups == 4 and len(rows) == 8))]
    pick = pool[(_day_number() + shift * 4 + (3 if game == "op" else 0)) % len(pool)]
    return pick.split("@")[0].format(**fill)


def market(lines, day, game, shift=0):
    """Every platform's Market Watch text. lines: the finished 🟢/🔴 lines. shift 1 = the reel, so it differs from the pictures."""
    import social
    rows = moves("\n".join(lines))
    head, first = "📈 %s Market Watch · %s" % (NAME[game], day), opener(rows, game, shift) if rows else "Today's biggest price moves."
    note = "TCGplayer market prices. A guide, not buying advice."
    src = "Market Watch " + NAME[game]
    short = ["%s %s %s%%" % ("🟢" if _num(r[4]) > 0 else "🔴", social._short_name(r[0]), r[4]) for r in rows]
    priced = ["%s %s: $%s → $%s" % ("🟢" if _num(r[4]) > 0 else "🔴", social._short_name(r[0]), r[2], r[3]) for r in rows]

    def fit(where, items, end=""):
        for n in range(len(items), -1, -1):
            # keep risers and fallers in balance when they don't all fit
            keep = [i for i in items if i in (sorted(items, key=lambda i: items.index(i) % 4)[:n])]
            t = tagged("\n\n".join(p for p in (head, first, "\n".join(keep), end) if p), game, where, src, src)
            if size(t, where) <= LIMIT[where]:
                return t
        return tagged(head, game, where, src, src)
    return {"ig": tagged("%s\n\n%s\n\n%s\n\n%s" % (head, first, "\n".join(lines), note), game, "ig", src, src),
            "th": fit("th", priced, note), "x": fit("x", short, "Prices: TCGplayer"),
            "tt": fit("tt", short, note)}


def market_titles(rows, game):
    """Today's three title choices (the next ones in the rotation); youtube.py picks the one closest to what wins that day."""
    return [market_title(rows, game, n) for n in range(3)]


def market_title(rows, game, shift=0):
    """YouTube: what happened, not which card (owner, 2026-12-24: "nobody's watching" the "<card> SURGES +x%" ones), with hashtags."""
    top = _top(rows)
    before, now, up = _num(top[2]), _num(top[3]), _num(top[4]) > 0
    pool = YT_UP if up else YT_DOWN
    t = pool[(_day_number() * 3 + shift + _day_number() // len(pool) + (2 if game == "op" else 0)) % len(pool)].format(
        game=NAME[game], b0=_nice(before), n0=_nice(now), l0=_nice(abs(before - now)))
    return yt(t, game)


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


# ---------- everything else ----------
def prepare(item, reel=False):
    """Right before a post goes out: today's rewritten texts when there are any, then fresh hashtags, on every platform's own text.
    Sets item["caption"] (Instagram), th_text, x_text, tt_text, yt_title once; trend_tags marks it as done (saveflag keeps them together)."""
    if item.get("trend_tags") is not None or not item.get("caption"):
        return item
    item.setdefault("as_made", item["caption"])  # social._add() compares with this: a rewritten post is never queued twice
    label = item.get("label", "")
    game = item.get("game") or game_of(item["caption"])
    fresh = _read(FRESH, {}).get("items", {}).get(("%s|%s" % (item.get("at"), label)) if reel else item.get("id"), {})
    fresh = fresh if isinstance(fresh, dict) else {}
    market_post = "Market Watch ·" in item["caption"].split("\n")[0]
    if not market_post:
        import social
        if ok(fresh.get("ig"), "ig"):
            item["caption"] = fresh["ig"]
        cap = item["caption"]
        base = {"th": cap, "tt": cap, "x": None}
        for where, key in (("th", "th_text"), ("x", "x_text"), ("tt", "tt_text")):
            if ok(fresh.get(where), where):
                item[key] = fresh[where]
            elif not item.get(key):
                if where == "x":
                    text = social.x_text(cap, "", video=reel)
                    text = tagged(text, game, "x", label, cap)
                    item[key] = text if size(text, "x") <= 280 else social.x_text(cap, "", video=reel)
                else:
                    text = tagged(base[where], game, where, label, cap)
                    item[key] = text if len(text) <= LIMIT[where] else social._fit_text(text, LIMIT[where], TAGS[where])
            else:
                text = tagged(item[key], game, where, label, cap)
                item[key] = text if size(text, where) <= LIMIT[where] else item[key]
        if reel:
            item["yt_title"] = fresh["yt"] if ok(fresh.get("yt"), "yt") else item.get("yt_title") or yt(item.get("title") or social.youtube_title(cap), game, label)
        item["caption"] = tagged(cap, game, "ig", label)
    item["trend_tags"] = re.findall(r"#(\w+)", item["caption"])
    return item


KEEP = ("caption", "as_made", "trend_tags", "th_text", "x_text", "tt_text", "yt_title", "ig_by_hand", "th_by_hand")  # saved together (saveflag.py)
