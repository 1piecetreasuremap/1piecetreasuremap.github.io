"""Top Decks weekly reel, Yu-Gi-Oh! (week B; added 2026-12-15 for the GitHub weekly build).
Counts every top-8 finish (Winner, Runner-Up, Top 4, Top 8) per deck type in YGOPRODeck's Tournament Meta Decks
(TCG events with 16+ players) posted in the last 2 weeks (the YGO Top 10 runs every 2 weeks: since the last one),
compares with the 2 weeks before, ranks the deck types, takes each type's most used cover card as its picture
(YGOPRODeck id, checked by card_check.py) and writes the same files as build.py:
  episodes/<end>-ygo-top10.json · out/<end>-ygo-top10.txt · data/raw/<end>-ygo/decks.json (every deck counted)

    python3 build_ygo.py [--end YYYY-MM-DD] [--n 10] [--dry]
Deck type = the first known archetype in the deck's name (YGOPRODeck archetype list), else the name's first word.
No player names ever. YGOPRODeck gives submit dates as "3 days ago" / "1 week ago": "this window" = under 2 weeks,
"last window" = "2 weeks ago" / "3 weeks ago". Ranking: top 8s, then wins, then top 4s.
"""
import argparse, datetime as dt, json, os, random, re, sys, time, urllib.parse, urllib.request
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
CARDS_DIR = os.path.join(ROOT, "public", "cards", "ygo")
UA = {"User-Agent": "TreasureMapWeekly/1.0 (fan project)"}
MIN_PLAYERS = 16
GAME, GAME_SAY = "Yu-Gi-Oh!", "Yoo-ghee-oh"          # pronunciation.md (2026-12-14): Yoo-ghee-oh! is heard right
PALETTE = ["#ff3b3b", "#2a8cff", "#ffd23f", "#a04dff", "#19d36b", "#ff8a3d", "#9aa3b5", "#ff5fa2", "#3dd6d0", "#c9a14a"]
PLACE = {"Winner": 1, "Runner-Up": 2, "Top 4": 4, "Top 8": 8}

ap = argparse.ArgumentParser()
ap.add_argument("--end", default=dt.date.today().isoformat())
ap.add_argument("--n", type=int, default=10)
ap.add_argument("--dry", action="store_true")
args = ap.parse_args()
END = dt.date.fromisoformat(args.end)
START = END - dt.timedelta(days=14)
PSTART, PEND = START - dt.timedelta(days=14), START - dt.timedelta(days=1)
RAW = os.path.join(DATA, "raw", END.isoformat() + "-ygo")
os.makedirs(RAW, exist_ok=True)


def get(url, raw=False):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                b = r.read()
            time.sleep(1.0)
            return b if raw else json.loads(b)
        except Exception:
            if i == 2:
                raise
            time.sleep(5)


def age(s):
    """'3 days ago' -> 3, '1 week ago' -> 10 (7-13), '2 weeks ago' -> 17 ... (YGOPRODeck only gives these)."""
    m = re.match(r"(\d+|an?|one)\s+(hour|day|week|month|year)s?\s+ago", (s or "").strip(), re.I)
    if not m:
        return 999
    n = 1 if m.group(1).lower() in ("a", "an", "one") else int(m.group(1))
    return {"hour": 0, "day": n, "week": 7 * n + 3, "month": 30 * n, "year": 365 * n}[m.group(2).lower()]


# ---------- 1. decks of both windows ----------
decks, seen = [], set()
for page in range(30):
    batch = get("https://ygoprodeck.com/api/decks/getDecks.php?format=Tournament%20Meta%20Decks&offset=" + str(20 * page))
    if not batch:
        break
    for d in batch:
        d["deckNum"] = d.get("deckNum") or d.get("pretty_url")  # the site stopped sending deckNum (seen 2026-12-31): the page address is just as unique
        if d["deckNum"] not in seen:
            seen.add(d["deckNum"]); decks.append(d)
    if sum(1 for d in batch if age(d.get("submit_date")) > 27) >= len(batch) - 2:
        break
KEEP = ("deck_name", "main_deck", "extra_deck", "cover_card", "pretty_url", "format", "submit_date", "tournamentName",
        "tournamentPlayerCount", "tournamentPlacement")   # no usernames / player names saved (privacy, 2026-12-15)
json.dump([{k: x.get(k) for k in KEEP} for x in decks], open(os.path.join(RAW, "decks.json"), "w"), ensure_ascii=False)
ARCH = sorted({a["archetype_name"] for a in get("https://db.ygoprodeck.com/api/v7/archetypes.php")}, key=len, reverse=True)


def deck_type(name):
    best = None
    low = name.lower()
    for a in ARCH:
        m = re.search(r"(?<![a-z])" + re.escape(a.lower()) + r"s?(?![a-z])", low)
        if m and (best is None or m.start() < best[0] or (m.start() == best[0] and len(a) > len(best[1]))):
            best = (m.start(), a)
    return best[1] if best else name.split()[0]


stats = defaultdict(lambda: {"top8": 0, "wins": 0, "top4": 0, "best": 99, "prev": 0, "prev_wins": 0, "covers": Counter()})
counted = {"cur": set(), "prev": set()}
used = []
for d in decks:
    p = PLACE.get(d.get("tournamentPlacement"))
    a = age(d.get("submit_date"))
    if not p or int(d.get("tournamentPlayerCount") or 0) < MIN_PLAYERS or "(TCG)" not in (d.get("deck_description") or "(TCG)"):
        continue
    week = "cur" if a < 14 else "prev" if a < 28 else None
    if not week:
        continue
    t = deck_type(d["deck_name"])
    s = stats[t]
    counted[week].add(d["tournamentName"].strip())
    if week == "cur":
        s["top8"] += 1; s["wins"] += p == 1; s["top4"] += p <= 4; s["best"] = min(s["best"], p)
        if d.get("cover_card"):
            s["covers"][str(d["cover_card"])] += 1
    else:
        s["prev"] += 1; s["prev_wins"] += p == 1
    used.append({"deckNum": d["deckNum"], "type": t, "week": week, "placing": p, "event": d["tournamentName"].strip(),
                 "players": int(d.get("tournamentPlayerCount") or 0), "deck_name": d["deck_name"], "cover": d.get("cover_card")})
json.dump(used, open(os.path.join(RAW, "counted.json"), "w"), indent=0, ensure_ascii=False)
cur = {k: v for k, v in stats.items() if v["top8"]}
ranked = sorted(cur.items(), key=lambda kv: (-kv[1]["top8"], -kv[1]["wins"], -kv[1]["top4"], kv[1]["best"], kv[0]))
prev_ranked = sorted([kv for kv in stats.items() if kv[1]["prev"]], key=lambda kv: (-kv[1]["prev"], -kv[1]["prev_wins"], kv[0]))
N = args.n if len(ranked) >= args.n else 5
if len(ranked) < N:
    sys.exit(f"only {len(ranked)} deck types with a top 8 in the last 2 weeks: too few for a Top {N}")
top = ranked[:N]
for i, (k, s) in enumerate(top):
    s["rank"] = i + 1
    s["trend"] = "rising" if s["top8"] > s["prev"] else "falling" if s["top8"] < s["prev"] else "steady"
E, SPOTS = len(counted["cur"]), sum(s["top8"] for s in cur.values())
print(f"Last 2 weeks: {E} events, {SPOTS} top-8 finishes, {len(ranked)} deck types | 2 weeks before: {len(counted['prev'])} events")
for k, s in top:
    print(f"  #{s['rank']:<2} {k:22} top8 {s['top8']}  wins {s['wins']}  top4 {s['top4']}  prev {s['prev']}  {s['trend']}")
json.dump({"this_week": sorted(counted["cur"]), "last_week": sorted(counted["prev"]), "min_players": MIN_PLAYERS,
           "ranking": [{"leader": k, "name": k, **{x: s[x] for x in ("rank", "top8", "wins", "top4", "best", "prev", "trend")}} for k, s in top]},
          open(os.path.join(RAW, "counts.json"), "w"), indent=1, ensure_ascii=False)
if args.dry:
    sys.exit(0)

# ---------- 2. names + pictures (cover card most used by that deck type; exact YGOPRODeck picture) ----------
NAMES = json.load(open(os.path.join(DATA, "names.json")))
YSAY = NAMES.get("ygo_say", {})
WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}
def w(n):
    n = int(n)
    return WORDS[n] if n < 20 else TENS[n // 10] + ("" if n % 10 == 0 else "-" + WORDS[n % 10]) if n < 100 else str(n)
os.makedirs(CARDS_DIR, exist_ok=True)
ids = [s["covers"].most_common(1)[0][0] for k, s in top if s["covers"]]
info = {str(c["id"]): c for c in get("https://db.ygoprodeck.com/api/v7/cardinfo.php?id=" + ",".join(ids))["data"]} if ids else {}
rows = []
for i, (k, s) in enumerate(top):
    cid = s["covers"].most_common(1)[0][0] if s["covers"] else None
    if cid not in info:
        found = get("https://db.ygoprodeck.com/api/v7/cardinfo.php?" + urllib.parse.urlencode({"archetype": k}))["data"]
        cid = str(found[0]["id"]); info[cid] = found[0]
    p = os.path.join(CARDS_DIR, f"{cid}.jpg")
    if not os.path.exists(p):
        open(p, "wb").write(get(f"https://images.ygoprodeck.com/images/cards/{cid}.jpg", raw=True))
    rows.append({**{x: s[x] for x in ("rank", "top8", "wins", "top4", "best", "prev", "trend")},
                 "number": info[cid]["name"], "full": k, "short": k, "say": YSAY.get(k, k), "colors": [], "pid": None, "dup": False,
                 "img": f"cards/ygo/{cid}.jpg", "aspect": 0.686, "color": PALETTE[i % len(PALETTE)]})

# ---------- 4. hook (least recently used that fits this week's data) ----------
bank = json.load(open(os.path.join(DATA, "hooks.json")))
log_path = os.path.join(DATA, "hook_log.json")
log = json.load(open(log_path)) if os.path.exists(log_path) else []
by_rank = {r["rank"]: r for r in rows}
r1, r2 = by_rank[1], by_rank[2]
prev1 = prev_ranked[0][0] if prev_ranked else None
fallen = next((r for r in rows if r["number"] == prev1), None) if prev1 and prev1 != r1["number"] else None
risers = sorted([r for r in rows if r["top8"] - r["prev"] >= 2], key=lambda r: (r["prev"] - r["top8"], r["rank"]))
ctx = {"game": GAME_SAY, "n": N, "n_w": w(N), "events": E, "events_w": w(E), "top_count": r1["top8"], "top_count_w": w(r1["top8"]),
       "top_name": r1["short"]}
ok = {"always": True, "clear_top": r1["top8"] > r2["top8"],
      "fallen": bool(fallen), "fallen_out": bool(prev1 and prev1 != r1["number"] and not fallen), "big_riser": bool(risers)}
if fallen:
    ctx.update(fallen_rank=fallen["rank"], fallen_rank_w=w(fallen["rank"]))
if risers:
    rz = risers[0]
    ctx.update(riser_say=rz["say"], riser_screen=rz["short"].upper(), riser_screen_c=rz["short"], riser_prev=rz["prev"],
               riser_prev_w=w(rz["prev"]), riser_now=rz["top8"], riser_now_w=w(rz["top8"]))
last_used = {e["id"]: e["week"] for e in log if not (e.get("week") == END.isoformat() and e.get("game") == "ygo")}
valid = [h for h in bank["hooks"] if ok.get(h["if"])]
# both games post on the same Monday (2026-12-24): each has its own hooks, so the two reels never open the same way
valid = [h for h in valid if bank["hooks"].index(h) % 2 == 1] or valid
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import lean  # what our own study says (2026-12-22); no opinion = least recently used, as before
_pick = lean.best("top10-hook", [h["id"] for h in valid], sorted(last_used, key=last_used.get)[-2:])
valid = [h for h in valid if h["id"] == _pick] or valid
hook = dict(sorted(valid, key=lambda h: (last_used.get(h["id"], ""), bank["hooks"].index(h)))[0])
for _k in ("say", "screen", "caption"):   # the YGO window is 2 weeks, not "this week"
    hook[_k] = re.sub(r"(?i)this week's", "the latest", hook[_k]).replace("this week", "lately").replace("THIS WEEK", "LATELY")
    # compared with the 2 weeks before, never "last week" (owner: "Fix both", 2026-12-22)
    hook[_k] = hook[_k].replace("last week's", "the old").replace("Last week's", "The old").replace("LAST WEEK'S", "THE OLD").replace("in one week", "in two weeks")
    assert not re.search(r"(?i)last week|one week|this week", hook[_k]), "the YGO reel covers 2 weeks: " + hook[_k]
import reel_plan  # the Daily Planner's opening for today (2026-12-31); none = the hook above
_p = reel_plan.reel("top10-ygo", END.isoformat())
if _p:
    hook = dict(hook, id="plan", say=_p["say"], screen=_p["screen"].upper())
rng = random.Random(f"{END}-ygo")

# ---------- 5. voice lines (varied wording every week) ----------
def stats_say(r):
    s = f"{w(r['top8']).capitalize()} top {'eight' if r['top8'] == 1 else 'eights'}"
    if r["wins"] == 1:
        s += " and a win"
    elif r["wins"] > 1:
        s += f" and {w(r['wins'])} wins"
    return s
def trend_say(r):   # steady is often left to the screen tag, to keep the reel short
    p = w(r["prev"])
    return rng.choice({"rising": [f"up from {p}"], "falling": [f"down from {p}"], "steady": ["", "steady", "holding steady"]}[r["trend"]])
OPEN_LOW = ["{N}, {name}.", "At {n}, {name}."]
voice = [{"scene": "intro", "say": hook["say"].format(**ctx), "cue": "hook"}]
last_open = None
for r in sorted(rows, key=lambda r: -r["rank"]):
    if r["rank"] == 1:
        op = rng.choice(["And number one, {name}.", "And at number one, {name}."])
    elif r["rank"] <= 3:
        op = "Number {n}, {name}."
    else:
        op = rng.choice([o for o in OPEN_LOW if o != last_open] or OPEN_LOW); last_open = op
    if r["short"] in NAMES.get("lead_in", []):   # hard names land better after "it's"
        op = {"And number one, {name}.": "And number one, it's {name}.", "And at number one, {name}.": "And at number one, it's {name}.",
              "Number {n}, {name}.": "Number {n}, it's {name}.", "{N}, {name}.": "At {n}, it's {name}.", "At {n}, {name}.": "At {n}, it's {name}."}[op]
    tail = trend_say(r)
    if r["rank"] == 1 and ok["clear_top"] and r["trend"] != "falling":
        tail = rng.choice(["the most of any deck", tail or "the most of any deck"])
    stats = stats_say(r)
    if r["rank"] > 3:   # ranks 4-10: top 8s only, wins + trend stay on screen (voiced reel was 51 s > 45 s, 2026-12-15)
        stats, tail = stats.split(" and ")[0], ""
    line = op.format(N=w(r["rank"]).capitalize(), n=w(r["rank"]), name=r["say"]) + " " + stats + (", " + tail if tail else "") + "."
    base = r["short"]
    need = [base] + NAMES.get("heard", {}).get(base, [])
    voice.append({"scene": f"r{r['rank']}", "say": line, "cue": "name", "need": need})
r3 = by_rank[3]
recap = rng.choice(["{a} on top, {b} right behind.", "{a} leads the pack, {b} close behind.", "That's the meta. {a} on top."])
voice.append({"scene": "recap", "say": recap.format(a=r1["say"], b=r2["say"], c=r3["say"]), "cue": "recap"})
for v in voice:   # "show" = the same line with real spellings (whisper compares against it)
    show = v["say"]
    for r in rows:
        show = show.replace(r["say"], r["short"])
    v["show"] = show

# ---------- 6. episode ----------
mon = lambda d: f"{d:%b} {d.day}"
cap_game = lambda t: t.replace(GAME_SAY, GAME)
span = f"{mon(START)}-{END.day}, {END.year}" if START.month == END.month else f"{mon(START)} - {mon(END)}, {END.year}"
pspan = f"{mon(PSTART)}-{PEND.day}" if PSTART.month == PEND.month else f"{mon(PSTART)} - {mon(PEND)}"
ep = {
    "game": "ygo", "n": N, "aspect": 0.686,
    "chip": f"YU-GI-OH! · TOP {N} DECKS",
    "source": f"YGOPRODeck · {E} tournaments · {span}",
    "credit": "Results: YGOPRODeck Tournament Meta Decks (TCG)",
    "hook": {"id": hook["id"], "screen": cap_game(hook["screen"].format(**ctx))},
    "title": {"big": f"TOP {N}", "sub": "YU-GI-OH! DECKS", "chip": "LAST 2 WEEKS"},
    "basis": f"RANKED BY TOP 8 FINISHES · {SPOTS} SPOTS",
    "prevLabel": f"2 WEEKS BEFORE ({pspan.upper()})",
    "ranks": [{**{k: r[k] for k in ("rank", "number", "full", "short", "top8", "wins", "top4", "prev", "trend", "img", "aspect")},
               "color": r["color"], "colors": [r["color"]]} for r in sorted(rows, key=lambda r: -r["rank"])],
    "sfx": {"whoosh": "run/whoosh.wav", "hit": "run/hit.wav", "pop": "run/pop.wav", "stamp": "run/stamp.wav", "ding": "run/ding.wav"},
    "voiceNames": [],
    "voice": voice,
    "data": {"window": [START.isoformat(), END.isoformat()], "prevWindow": [PSTART.isoformat(), PEND.isoformat()],
             "events": sorted(counted["cur"]), "prevEvents": sorted(counted["prev"]), "spots": SPOTS, "minPlayers": MIN_PLAYERS, "raw": END.isoformat() + "-ygo"},
}
os.makedirs(os.path.join(ROOT, "episodes"), exist_ok=True)
ep_path = os.path.join(ROOT, "episodes", f"{END.isoformat()}-ygo-top{N}.json")
json.dump(ep, open(ep_path, "w"), indent=1, ensure_ascii=False)

# ---------- 7. post texts ----------
arrow = {"rising": "▲", "falling": "▼", "steady": "→"}
def t8(n): return f"{n} top 8" + ("s" if n != 1 else "")
cap_hook = cap_game(hook["caption"].format(**dict(ctx, game=GAME)))
lines = []
for r in sorted(rows, key=lambda r: r["rank"]):
    extra = f", {r['wins']} win" + ("s" if r["wins"] > 1 else "") if r["wins"] else ""
    lines.append(f"{r['rank']}. {r['short']}: {t8(r['top8'])}{extra}" + ("" if r["trend"] == "steady" else " " + arrow[r["trend"]]))
credit = ""
# Order (2026-12-14): hook, ranking, source. The bot builds X/Threads/TikTok from this caption, so the ranks must come first.
ig = (f"{cap_hook}\n\n" + "\n".join(lines)
      + f"\n\nRanked by top 8 finishes in {E} TCG tournaments (16+ players) on YGOPRODeck's Tournament Meta Decks, {span}. "
        f"Ties go to wins, then top 4s. ▲ rising / ▼ falling vs {pspan}.\n{credit}\n\n#yugioh #yugiohtcg #yugiohocg #ygo #tcg #yugiohmeta")
title = f"Top {N} Yu-Gi-Oh! Decks Right Now: {r1['short']} Takes #1"
if len(title) > 60:
    title = f"Top {N} Yu-Gi-Oh! Decks Right Now"
def xsize(t):   # X weighting: characters above U+10FF (arrows, emoji) count 2
    return sum(2 if ord(c) > 4351 else 1 for c in t)
def x_text():
    head = f"{cap_hook}\n\nTop 8s, {E} events, {span.rsplit(',', 1)[0]}:\n"
    tail = "\n#yugioh #ygo"
    body = []
    for r in sorted(rows, key=lambda r: r["rank"]):
        cand = body + [f"{r['rank']}. {r['short']} {r['top8']}{'' if r['trend'] == 'steady' else arrow[r['trend']]}"]
        if xsize(head + "\n".join(cand) + tail) > 280:
            break
        body = cand
    return head + "\n".join(body) + tail
x = x_text()
tiktok = (f"{cap_hook}\n\nTop {N} Yu-Gi-Oh! decks, {span}, by top 8 finishes:\n"
          + "\n".join(f"{r['rank']}. {r['short']} {t8(r['top8'])}" for r in sorted(rows, key=lambda r: r["rank"]))
          + f"\n\nData: {E} tournaments, YGOPRODeck. {credit}\n#yugioh #ygo #yugiohtcg #tcg")
# Only title + caption: queue_reel.py posts everything after the title line as the caption (X/TikTok are made by the bot).
txt = f"YouTube title: {title}\n\n{ig}\n"
# owner rules: no calls to action; lengths (questions are fine since 2026-12-31)
BANNED = r"\bcomment|\bfollow\b|\bsubscribe|\bsave this|link in bio|\bshare\b|\btag a\b|let me know|\bdrop a\b"
xlen = xsize(x)
problems = [p for p, bad in [("X over 280", xlen > 280), ("IG over 2200", len(ig) > 2200), ("TikTok over 2200", len(tiktok) > 2200),
                             ("YouTube title over 100", len(title) > 100),
                             ("question or call to action", re.search(BANNED, txt + " ".join(v["say"] for v in voice), re.I))] if bad]
os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)
txt_path = os.path.join(ROOT, "out", f"{END.isoformat()}-ygo-top{N}.txt")
open(txt_path, "w").write(txt)
log = [e for e in log if e.get("week") != END.isoformat() or e.get("game") != "ygo"] + [{"week": END.isoformat(), "game": "ygo", "id": hook["id"], "say": voice[0]["say"]}]
json.dump(log, open(log_path, "w"), indent=1, ensure_ascii=False)
print("hook:", hook["id"], "|", voice[0]["say"])
for v in voice[1:]:
    print("  ", v["scene"], "|", v["say"])
print(f"texts: X {xlen}/280 · IG {len(ig)}/2200 · TikTok {len(tiktok)}/2200 · YT title {len(title)}")
print("wrote", ep_path, "and", txt_path)
if problems:
    sys.exit("TEXT PROBLEMS: " + ", ".join(problems))
