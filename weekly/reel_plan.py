"""The day's plan reaches the reel machine (owner, 2026-12-31: "Yes, connect it now, keep the templates the same").

The Daily Planner (4 AM) writes data/daily_plan.json. Its "reels" part holds the day's spoken lines with blanks; the machine fills the blanks with
the real cards and prices, so the planner never writes a number. No plan, a plan of another day or a line that breaks a rule = the machine's own
wording is used (never a missing reel) and the watchdog says so ("reel-plan-...").

    python3 weekly/reel_plan.py check      -> the planner runs this before saving: prints every problem, exit 1 while there is one
    python3 weekly/reel_plan.py remember   -> then this: keeps the opening lines in data/reel_lines_used.json, so none ever comes back

"reels": {
  "market-ygo" / "market-op": {"up": [4 lines], "turn": "one line", "down": [4 lines]}      not needed since 2027-01-02 (daily reels stopped)
      line 1 of "up" = the opening + the biggest riser; the last line of "down" = the biggest drop, the payoff. Any day can have fewer cards:
      then lines are left out from the middle, so every line must work alone.
      blanks: {card} {now} (both exactly once in every line except "turn"), {before} {diff} {move}   ({move} = "up forty percent", "doubled", "down a third" ...)
      |0.3| = a pause in seconds, <0.95> = slower / <1.06> = faster from here on
  "holos-ygo" / "holos-op", "after-launch-ygo" / "after-launch-op", "top10-ygo" / "top10-op"     on their day: {"say": .., "big": [2 short screen lines], "outro": ..}
      ("top10-..." = {"say": .., "screen": ..}); optional for holos: "cards": [5 lines with {card} and {rarity}]
}
How the cards come in and turn over (moves) is not planned: it changes every day by itself, inside the looks the owner approved."""
import datetime as dt
import difflib
import json
import os
import random
import re
import sys

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PLAN, USED = os.path.join(SITE, "data", "daily_plan.json"), os.path.join(SITE, "data", "reel_lines_used.json")
MARK = re.compile(r"\|[\d.]+\||<[\d.]+>")
# the planner works before the prices exist: anything that claims a number or a size could be false
CLAIM = re.compile(r"\d(?![\d.]*[|>])|\b(doubl|tripl|half|halv|quarter|percent|dollar|cents?\b|bucks?\b|hundred|thousand|record|all[- ]time|cheapest|priciest|"
                   r"behind it|close behind|right behind|second|runner|most\b|worst|costl|never been|first time|keeps?\b|still\b|again\b|always|week\b|month\b)", re.I)
BIGGEST = re.compile(r"\b(biggest|largest|top|number one|winner|loser)\b", re.I)     # true (by percent) only for the first riser and the last drop
CTA = re.compile(r"\b(comment|follow|subscribe|save this|link in bio|share|tag a|let me know|click|buy|invest|sell now)\b", re.I)
NAMES = re.compile(r"yu-?\s?gi|yugioh", re.I)          # the voice says it wrong when it is written plainly; the screen already shows the game
FLAT = re.compile(r"which (one|card) is it", re.I)     # owner, 2026-12-31: "makes it too weak"
KEYS = {"card", "now", "before", "diff", "move"}
MARKET = ("market-ygo", "market-op")
WORDS_MAX = {"line": 17, "opening": 24, "turn": 10, "all": 50}
TALK_MAX = {"market-ygo": (42, 1.6), "market-op": (58, 2.8)}   # words (a blank counts as one), seconds of pauses: a longer reel is drawn longer, and the Yu-Gi-Oh! job already takes up to 50 of its 60 minutes (2026-12-31)


def ny_today():
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo("America/New_York")).date()


def _json(path, default):
    try:
        with open(path, encoding="utf-8") as h:
            return json.load(h)
    except (OSError, ValueError):
        return default


def bare(t):
    return re.sub(r"\s+", " ", MARK.sub(" ", t)).strip()


def _words(t):
    return len(re.sub(r"\{\w+\}", " ", bare(t)).split())


def _text(where, t, keys, need=()):
    if not isinstance(t, str) or not t.strip():
        return ["%s: empty" % where]
    out, marks = [], re.findall(r"\{(\w*)\}", t)
    if set(marks) - set(keys) or re.search(r"[{}]", re.sub(r"\{\w+\}", "", t)):
        out.append("%s: unknown blank" % where)
    out += ["%s: needs {%s} exactly once" % (where, k) for k in need if marks.count(k) != 1]
    if re.search(r"[|<>]", MARK.sub("", t)):
        out.append("%s: broken pause or speed mark" % where)
    out += ["%s: pause over 0.6 s" % where for x in re.findall(r"\|([\d.]+)\|", t) if float(x) > .6]
    out += ["%s: speed must be 0.88 to 1.12" % where for x in re.findall(r"<([\d.]+)>", t) if not .88 <= float(x) <= 1.12]
    for rx, why in ((CLAIM, "claims a number or a size (%r), use a blank"), (CTA, "call to action or advice (%r)"), (FLAT, "flat question (%r)"),
                    (NAMES, "leave the game's name out (%r)")):
        m = rx.search(MARK.sub(" ", t))
        if m:
            out.append(("%s: " + why) % (where, m.group(0)))
    return out


def market_problems(key, r):
    if not isinstance(r, dict) or not all(isinstance(r.get(k), list) and len(r[k]) == 4 for k in ("up", "down")):
        return [key + ': needs 4 "up" lines, 1 "turn", 4 "down" lines']
    out, every = [], []
    for side in ("up", "down"):
        for i, t in enumerate(r[side]):
            w = "%s %s %d" % (key, side, i + 1)
            bad = _text(w, t, KEYS, ("card", "now"))
            out += bad
            if isinstance(t, str) and BIGGEST.search(t) and (side, i) not in (("up", 0), ("down", 3)):
                out.append(w + ": only the first riser and the last drop are the biggest")
            if not isinstance(t, str):
                return out
            if _words(t) > WORDS_MAX["opening" if (side, i) == ("up", 0) else "line"]:
                out.append(w + ": too long")
            every.append(t)
    out += _text(key + " turn", r.get("turn"), ())
    if out:
        return out
    if _words(r["turn"]) > WORDS_MAX["turn"]:
        out.append(key + " turn: too long")
    every.append(r["turn"])
    words, rest = TALK_MAX.get(key, (WORDS_MAX["all"], 2.8))
    if sum(map(_words, every)) > words:
        out.append("%s: %d words in all, at most %d" % (key, sum(map(_words, every)), words))
    if sum(float(x) for t in every for x in re.findall(r"\|([\d.]+)\|", t)) > rest + .001:
        out.append("%s: more than %.1f seconds of pauses in all" % (key, rest))
    for i, a in enumerate(every):                       # owner, 2026-12-31: never the same line twice inside a video
        for b in every[i + 1:]:
            if alike(a, b) > .8:
                out.append("%s: two lines are nearly the same (%s)" % (key, bare(a)))
    return out


def alike(a, b):
    f = lambda t: re.sub(r"[^a-z ]", "", re.sub(r"\{\w+\}", " ", bare(t)).lower()).split()
    return difflib.SequenceMatcher(None, f(a), f(b)).ratio()


def hook_problems(key, r):
    kind, game = key.rsplit("-", 1)
    if not isinstance(r, dict):
        return [key + ": not readable"]
    keys = {"holos": (), "after-launch": ("deck",), "top10": ("n_w", "events_w")}[kind]
    out = _text(key + " say", r.get("say"), keys)
    if not out and _words(r["say"]) > 20:
        out.append(key + " say: too long")
    if MARK.search(str(r)):
        out.append(key + ": no pause or speed marks here")
    if kind == "top10":
        return out + _text(key + " screen", r.get("screen"), ()) + ([key + " screen: over 28 letters"] if len(str(r.get("screen"))) > 28 else [])
    big = r.get("big")
    if not (isinstance(big, list) and len(big) == 2 and all(isinstance(b, str) and 0 < len(b) <= 12 for b in big)):
        out.append(key + " big: needs 2 screen lines of at most 12 letters")
    else:
        out += _text(key + " big", " ".join(big), ())
    out += _text(key + " outro", r.get("outro"), keys)
    if "cards" in r:
        if kind != "holos" or not isinstance(r["cards"], list) or len(r["cards"]) != 5:
            out.append(key + " cards: needs 5 lines (Holos only)")
        else:
            for i, t in enumerate(r["cards"]):
                out += _text("%s cards %d" % (key, i + 1), t, ("card", "rarity"), ("card", "rarity"))
                if isinstance(t, str) and _words(t) > 7:
                    out.append("%s cards %d: too long" % (key, i + 1))
    return out


def problems(key, r):
    if key in MARKET:
        return market_problems(key, r)
    if re.fullmatch(r"(holos|after-launch|top10)-(ygo|op)", key):
        return hook_problems(key, r)
    return [key + ": unknown reel"]


def opening(key, r):
    return r["up"][0] if key in MARKET else r["say"]


def repeated(key, r, day, reels):
    """The opening was already used on another day, or the other reel of today opens the same way."""
    old = [x["line"] for x in _json(USED, []) if x.get("day") != day] + [opening(k, v) for k, v in reels.items() if k != key and not problems(k, v)]
    return next((bare(x) for x in old if alike(x, opening(key, r)) > .72), None)


def reel(key, day=None):
    """Today's lines for this reel, or None = the machine's own wording. Says why in the log."""
    if os.environ.get("REEL_PLAN") == "0":
        return None
    plan, day = _json(PLAN, {}), day or ny_today().isoformat()
    r = (plan.get("reels") or {}).get(key) if plan.get("day") == day else None
    if not r:
        print("reel plan: nothing for %s on %s, own wording" % (key, day), file=sys.stderr)
        return None
    bad = problems(key, r)
    if bad:
        print("reel plan not used: " + "; ".join(bad), file=sys.stderr)
        return None
    return r


def move(pct, w):
    """The price move in words, worked out from the real numbers. w = number -> words."""
    p = abs(round(pct))
    if pct >= 0:
        return ("more than tripled" if p > 200 else "tripled" if p == 200 else "more than doubled" if p > 105 else "doubled" if p >= 98 else
                "almost doubled" if p >= 85 else "up %s percent" % w(p))
    return "cut in half" if 49 <= p <= 51 else "down %s percent" % w(p)


def fill(line, card, now, before, diff, mv):
    """{w} and {p} tell say.py where the name and the new price are spoken: the card turns over and the price lights up right there."""
    vals = {"card": "{w}" + card, "now": "{p}" + now, "before": before, "diff": diff, "move": mv}
    return re.sub(r"\{(\w+)\}", lambda m: vals[m[1]], line)


def market_lines(r, nu, nd):
    """The lines for this many risers and drops: the opening and the payoff always stay, the middle gets shorter."""
    return r["up"][:nu], r["turn"], (r["down"][:nd - 1] if nd > 1 else []) + [r["down"][3]]


def _turn(n, k, options, salt):
    """k values for day n; the same place never gets the same value two days in a row, neighbours in one reel differ."""
    opts = sorted(options)
    random.Random(salt).shuffle(opts)
    return [opts[(n * 2 + i) % len(opts)] for i in range(k)]


def ways(slot, game, k):
    """Weekly card reels: how each card comes in. The same place never gets the same way two weeks in a row."""
    return _turn(dt.date.fromisoformat(slot).toordinal() // 7, k, ("right", "left", "rise", "drop", "corner"), "weekly" + game)


def moves(cards, day, game, enters, reveals=(0,)):
    """Order, way in and reveal for one day's cards. The biggest riser stays first and the biggest drop comes last; the rest is mixed anew every day."""
    n, rng = day.toordinal(), random.Random("%s-%s" % (day, game))
    up, dn = [sorted((c for c in cards if c["dir"] == d), key=lambda c: -abs(c["pct"])) for d in ("up", "down")]
    mid_u, mid_d = up[1:], dn[1:]
    rng.shuffle(mid_u); rng.shuffle(mid_d)
    out = up[:1] + mid_u + mid_d + dn[:1]
    for c, e, v in zip(out, _turn(n, len(out), enters, game + "in"), _turn(n, len(out), reveals, game + "out")):
        c.update(enter=e, reveal=v)
    return out


if __name__ == "__main__":
    plan, day = _json(PLAN, {}), ny_today().isoformat()
    reels = plan.get("reels") if isinstance(plan.get("reels"), dict) else {}
    if sys.argv[1:] == ["check"]:
        bad = [] if plan.get("day") == day else ["the plan is not for today (%s)" % day]
        # the daily Market Watch reels stopped on 2027-01-02 (owner), so their lines are not needed any more
        for k, r in reels.items():
            p = problems(k, r)
            again = None if p else repeated(k, r, day, reels)
            bad += p + (["%s: this opening is too close to one already used: %s" % (k, again)] if again else [])
        print("\n".join(bad) or "reel lines OK")
        sys.exit(1 if bad else 0)
    if sys.argv[1:] == ["remember"]:
        keep = [x for x in _json(USED, []) if x.get("day") != day] + [{"day": day, "reel": k, "line": opening(k, r)} for k, r in reels.items() if not problems(k, r)]
        with open(USED, "w", encoding="utf-8") as h:
            json.dump(keep[-400:], h, indent=1, ensure_ascii=False)
        print("%d openings kept" % len(keep))
        sys.exit(0)
    sys.exit(__doc__)
