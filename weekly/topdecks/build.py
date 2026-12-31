"""(Ported from ReelStudio top-decks for the GitHub weekly build, 2026-12-14.)
Top Decks weekly reel (One Piece): counts every top-8 finish per leader in the last 7 days of Limitless TCG
tournaments, compares with the 7 days before (rising / falling / steady), ranks the leaders, downloads the exact
leader pictures, picks a hook from data/hooks.json (least recently used, logged), and writes:
  episodes/<end>-op-top10.json   (props for the render + voice lines)
  out/<end>-op-top10.txt         (YouTube title, Instagram caption, X text, TikTok text)
  data/raw/<end>/                (the tournament list + standings used, so every count can be checked)

    python3 build.py [--end YYYY-MM-DD] [--n 10] [--dry]
Rules: no player names ever (only leaders and counts). 1.5 s between API calls. Ranking: top 8s, then wins,
then top 4s, then best single finish. An event counts when it has 16+ players and its top 8 leaders are
reported. Fewer than 10 leaders -> Top 5. --dry = print the ranking only (no pictures, no hook logged).
"""
import argparse, datetime as dt, json, os, random, re, sys, time, urllib.request
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
CARDS_DIR = os.path.join(ROOT, "public", "cards", "op")
API = "https://play.limitlesstcg.com/api"
UA = {"User-Agent": "TreasureMapMeta/1.0 (fan project)"}
CARD_DB = os.path.join(ROOT, "..", "..", "deck", "cards.json")   # the deck builder's card list (same repo)
MIN_PLAYERS = 16
GAME = "One Piece"
COLOR_HEX = {"Red": "#ff3b3b", "Green": "#19d36b", "Blue": "#2a8cff", "Purple": "#a04dff", "Black": "#9aa3b5", "Yellow": "#ffd23f"}

ap = argparse.ArgumentParser()
ap.add_argument("--end", default=dt.date.today().isoformat())
ap.add_argument("--n", type=int, default=10)
ap.add_argument("--dry", action="store_true")
args = ap.parse_args()
END = dt.date.fromisoformat(args.end)
START = END - dt.timedelta(days=7)            # this week: START..END (shown as "Dec 7-14")
PSTART, PEND = START - dt.timedelta(days=7), START - dt.timedelta(days=1)   # last week: 7 days before
RAW = os.path.join(DATA, "raw", END.isoformat())
os.makedirs(RAW, exist_ok=True)


def get(path, cache=None):
    if cache and os.path.exists(cache):
        return json.load(open(cache))
    with urllib.request.urlopen(urllib.request.Request(API + path, headers=UA), timeout=40) as r:
        out = json.loads(r.read())
    time.sleep(1.5)
    if cache:
        json.dump(out, open(cache, "w"))
    return out


# ---------- 1. tournaments in both weeks ----------
events, page = [], 1
while page <= 6:
    batch = get(f"/tournaments?game=OP&limit=100&page={page}", os.path.join(RAW, f"tournaments-{page}.json"))
    events += batch
    if not batch or batch[-1]["date"][:10] < PSTART.isoformat():
        break
    page += 1
now = dt.datetime.now(dt.timezone.utc)
def day(t): return dt.date.fromisoformat(t["date"][:10])
def finished(t): return dt.datetime.fromisoformat(t["date"].replace("Z", "+00:00")) < now - dt.timedelta(hours=6)
pool = {t["id"]: t for t in events if PSTART <= day(t) <= END and finished(t)
        and (t.get("format") in (None, "", "STANDARD")) and (t.get("players") or 0) >= MIN_PLAYERS}

LEADER = re.compile(r"[A-Z]+\d*-\d{3}")
counted = {"cur": [], "prev": []}
stats = defaultdict(lambda: {"top8": 0, "wins": 0, "top4": 0, "best": 99, "prev": 0, "prev_wins": 0, "name": ""})
for t in sorted(pool.values(), key=lambda t: t["date"]):
    st = get(f"/tournaments/{t['id']}/standings", os.path.join(RAW, f"standings-{t['id']}.json"))
    top = [p for p in st if (p.get("placing") or 99) <= 8]
    ids = [(p.get("deck") or {}).get("id") or "" for p in top]
    if len(top) < 8 or not all(LEADER.fullmatch(i) for i in ids):
        print(f"  skip {t['date'][:10]} {t['players']}p (top 8 leaders not reported)")
        continue
    week = "cur" if day(t) >= START else "prev"
    counted[week].append({"id": t["id"], "date": t["date"][:10], "players": t["players"], "name": t["name"]})
    for p in top:
        d, s = p["deck"], stats[p["deck"]["id"]]
        s["name"] = s["name"] or d.get("name") or d["id"]
        if week == "cur":
            s["top8"] += 1
            s["wins"] += p["placing"] == 1
            s["top4"] += p["placing"] <= 4
            s["best"] = min(s["best"], p["placing"])
        else:
            s["prev"] += 1
            s["prev_wins"] += p["placing"] == 1

cur = {k: v for k, v in stats.items() if v["top8"]}
ranked = sorted(cur.items(), key=lambda kv: (-kv[1]["top8"], -kv[1]["wins"], -kv[1]["top4"], kv[1]["best"], kv[0]))
prev_ranked = sorted([kv for kv in stats.items() if kv[1]["prev"]], key=lambda kv: (-kv[1]["prev"], -kv[1]["prev_wins"], kv[0]))
N = args.n if len(ranked) >= args.n else 5
if len(ranked) < N:
    sys.exit(f"only {len(ranked)} leaders with a top 8 this week: too few for a Top {N}")
top = ranked[:N]
for i, (k, s) in enumerate(top):
    s["rank"] = i + 1
    s["trend"] = "rising" if s["top8"] > s["prev"] else "falling" if s["top8"] < s["prev"] else "steady"
E, SPOTS = len(counted["cur"]), 8 * len(counted["cur"])
print(f"This week {START}..{END}: {E} events, {SPOTS} top-8 spots, {len(ranked)} leaders | last week {PSTART}..{PEND}: {len(counted['prev'])} events")
for k, s in top:
    print(f"  #{s['rank']:<2} {k:9} {s['name']:22} top8 {s['top8']}  wins {s['wins']}  top4 {s['top4']}  best {s['best']}  prev {s['prev']}  {s['trend']}")
if len(ranked) > N:
    print("  next:", [(k, s["top8"], s["best"]) for k, s in ranked[N:]])
json.dump({"this_week": counted["cur"], "last_week": counted["prev"], "min_players": MIN_PLAYERS,
           "ranking": [{"leader": k, **{x: s[x] for x in ("name", "rank", "top8", "wins", "top4", "best", "prev", "trend")}} for k, s in top],
           "others": [{"leader": k, "top8": s["top8"], "best": s["best"]} for k, s in ranked[N:]]},
          open(os.path.join(RAW, "counts.json"), "w"), indent=1, ensure_ascii=False)
if args.dry:
    sys.exit(0)

# ---------- 2. names ----------
db = {r[0]: r for r in json.load(open(CARD_DB))[1:]}
NAMES = json.load(open(os.path.join(DATA, "names.json")))
def short_of(k, name): return NAMES["short"].get(name, name)
shorts = defaultdict(list)
for k, s in top:
    shorts[short_of(k, s["name"])].append(k)
WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}
def w(n):
    n = int(n)
    return WORDS[n] if n < 20 else TENS[n // 10] + ("" if n % 10 == 0 else "-" + WORDS[n % 10]) if n < 100 else str(n)
def set_code(k): return k.split("-")[0]                      # OP11
def set_say(k):                                              # "O P eleven"
    m = re.match(r"([A-Z]+)(\d+)", set_code(k))
    return " ".join(m.group(1)) + " " + w(m.group(2))
def say_name(s):
    for a, b in NAMES["say"].items():
        s = re.sub(rf"\b{re.escape(a)}\b", b, s)
    return s
def say_short(sh, colors):
    out = say_name(sh)
    return out

rows = []
for k, s in top:
    r = db.get(k)
    if not r:
        sys.exit(f"{k} is not in cards.json: add it before building")
    full = re.sub(r"\.(?=[A-Z])", ". ", r[1]).replace(".D. ", " D. ").replace(". D. ", " D. ")
    full = re.sub(r"\s+", " ", full).replace(" D.", " D.").strip()
    sh = short_of(k, r[1])
    dup = len(shorts[sh]) > 1
    rows.append({**{x: s[x] for x in ("rank", "top8", "wins", "top4", "best", "prev", "trend")},
                 "number": k, "full": full, "short": (set_code(k) + " " + sh) if dup else sh,
                 "say": (set_say(k) + " " + say_name(sh)) if dup else say_short(sh, r[3] or []),
                 "colors": r[3] or [], "pid": r[12], "dup": dup})

# ---------- 3. exact leader pictures (base printing; checked against Bandai's official picture) ----------
sys.path.insert(0, os.path.join(ROOT, ".."))   # weekly/card_check.py
import card_check  # fingerprint + distance (read only)
from PIL import Image
os.makedirs(CARDS_DIR, exist_ok=True)
def dl(url, path):
    if not os.path.exists(path):
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
            open(path, "wb").write(r.read())
    return path
for row in rows:
    n = row["number"]
    ref = dl(f"https://en.onepiece-cardgame.com/images/cardlist/card/{n}.png", os.path.join(CARDS_DIR, f"{n}-bandai.png"))
    pick = None
    if row["pid"]:
        try:
            p = dl(f"https://tcgplayer-cdn.tcgplayer.com/product/{row['pid']}_in_1000x1000.jpg", os.path.join(CARDS_DIR, f"{n}-{row['pid']}.jpg"))
            d = card_check.distance(card_check.fingerprint(Image.open(p)), card_check.fingerprint(Image.open(ref)))
            if os.path.getsize(p) > 40000 and d <= card_check.LIMIT:
                pick = p
            else:
                print(f"  {n}: TCGplayer scan rejected (distance {d}), using Bandai's picture")
        except Exception as e:
            print(f"  {n}: TCGplayer scan failed ({e}), using Bandai's picture")
    pick = pick or ref
    row["img"] = "cards/op/" + os.path.basename(pick)
    im = Image.open(pick)
    row["aspect"] = round(im.width / im.height, 3)

# ---------- 4. hook (least recently used that fits this week's data) ----------
bank = json.load(open(os.path.join(DATA, "hooks.json")))
log_path = os.path.join(DATA, "hook_log.json")
log = json.load(open(log_path)) if os.path.exists(log_path) else []
by_rank = {r["rank"]: r for r in rows}
r1, r2 = by_rank[1], by_rank[2]
prev1 = prev_ranked[0][0] if prev_ranked else None
fallen = next((r for r in rows if r["number"] == prev1), None) if prev1 and prev1 != r1["number"] else None
risers = sorted([r for r in rows if r["top8"] - r["prev"] >= 2], key=lambda r: (r["prev"] - r["top8"], r["rank"]))
ctx = {"game": GAME, "n": N, "n_w": w(N), "events": E, "events_w": w(E), "top_count": r1["top8"], "top_count_w": w(r1["top8"]),
       "top_name": r1["short"]}
ok = {"always": True, "clear_top": r1["top8"] > r2["top8"],
      "fallen": bool(fallen), "fallen_out": bool(prev1 and prev1 != r1["number"] and not fallen), "big_riser": bool(risers)}
if fallen:
    ctx.update(fallen_rank=fallen["rank"], fallen_rank_w=w(fallen["rank"]))
if risers:
    rz = risers[0]
    ctx.update(riser_say=rz["say"], riser_screen=rz["short"].upper(), riser_screen_c=rz["short"], riser_prev=rz["prev"],
               riser_prev_w=w(rz["prev"]), riser_now=rz["top8"], riser_now_w=w(rz["top8"]))
last_used = {e["id"]: e["week"] for e in log if not (e.get("week") == END.isoformat() and e.get("game") == "op")}
valid = [h for h in bank["hooks"] if ok.get(h["if"])]
# both games post on the same Monday (2026-12-24): each has its own hooks, so the two reels never open the same way
valid = [h for h in valid if bank["hooks"].index(h) % 2 == 0] or valid
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import lean  # what our own study says (2026-12-22); no opinion = least recently used, as before
_pick = lean.best("top10-hook", [h["id"] for h in valid], sorted(last_used, key=last_used.get)[-2:])
valid = [h for h in valid if h["id"] == _pick] or valid
hook = sorted(valid, key=lambda h: (last_used.get(h["id"], ""), bank["hooks"].index(h)))[0]
import reel_plan  # the Daily Planner's opening for today (2026-12-31); none = the hook above
_p = reel_plan.reel("top10-op", END.isoformat())
if _p:
    hook = dict(hook, id="plan", say=_p["say"], screen=_p["screen"].upper())
rng = random.Random(f"{END}-op")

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
        tail = rng.choice(["the most this week", tail or "the most this week"])
    line = op.format(N=w(r["rank"]).capitalize(), n=w(r["rank"]), name=r["say"]) + " " + stats_say(r) + (", " + tail if tail else "") + "."
    base = re.sub(r"^[A-Z]+\d+ ", "", r["short"])
    need = [base] + NAMES.get("heard", {}).get(base, [])
    voice.append({"scene": f"r{r['rank']}", "say": line, "cue": "name", "need": need})
r3 = by_rank[3]
recap = rng.choice(["{a} on top, {b} right behind.", "{a} leads the week, {b} close behind.", "That's the week. {a} on top."])
voice.append({"scene": "recap", "say": recap.format(a=r1["say"], b=r2["say"], c=r3["say"]), "cue": "recap"})
for v in voice:   # "show" = the same line with real spellings (whisper compares against it)
    show = v["say"]
    for r in rows:
        show = show.replace(r["say"], r["short"])
    v["show"] = show

# ---------- 6. episode ----------
mon = lambda d: f"{d:%b} {d.day}"
span = f"{mon(START)}-{END.day}, {END.year}" if START.month == END.month else f"{mon(START)} - {mon(END)}, {END.year}"
pspan = f"{mon(PSTART)}-{PEND.day}" if PSTART.month == PEND.month else f"{mon(PSTART)} - {mon(PEND)}"
ep = {
    "game": "op", "n": N, "aspect": 0.716,
    "chip": f"ONE PIECE · TOP {N} DECKS",
    "source": f"Limitless TCG · {E} tournaments · {span}",
    "credit": "Results: Limitless TCG online events",
    "hook": {"id": hook["id"], "screen": hook["screen"].format(**ctx)},
    "title": {"big": f"TOP {N}", "sub": "ONE PIECE DECKS", "chip": "THIS WEEK"},
    "basis": f"RANKED BY TOP 8 FINISHES · {SPOTS} SPOTS",
    "prevLabel": f"LAST WEEK ({pspan.upper()})",
    "ranks": [{**{k: r[k] for k in ("rank", "number", "full", "short", "top8", "wins", "top4", "prev", "trend", "img", "aspect")},
               "color": COLOR_HEX.get((r["colors"] or ["Black"])[0], "#ffd23f"),
               "colors": [COLOR_HEX.get(c, "#888") for c in r["colors"]]} for r in sorted(rows, key=lambda r: -r["rank"])],
    "sfx": {"whoosh": "run/whoosh.wav", "hit": "run/hit.wav", "pop": "run/pop.wav", "stamp": "run/stamp.wav", "ding": "run/ding.wav"},
    "voiceNames": [],
    "voice": voice,
    "data": {"window": [START.isoformat(), END.isoformat()], "prevWindow": [PSTART.isoformat(), PEND.isoformat()],
             "events": counted["cur"], "prevEvents": counted["prev"], "spots": SPOTS, "minPlayers": MIN_PLAYERS},
}
os.makedirs(os.path.join(ROOT, "episodes"), exist_ok=True)
ep_path = os.path.join(ROOT, "episodes", f"{END.isoformat()}-op-top{N}.json")
json.dump(ep, open(ep_path, "w"), indent=1, ensure_ascii=False)

# ---------- 7. post texts ----------
arrow = {"rising": "▲", "falling": "▼", "steady": "→"}
def t8(n): return f"{n} top 8" + ("s" if n != 1 else "")
cap_hook = hook["caption"].format(**ctx)
lines = []
for r in sorted(rows, key=lambda r: r["rank"]):
    extra = f", {r['wins']} win" + ("s" if r["wins"] > 1 else "") if r["wins"] else ""
    lines.append(f"{r['rank']}. {r['short']} ({r['number']}): {t8(r['top8'])}{extra}" + ("" if r["trend"] == "steady" else " " + arrow[r["trend"]]))
credit = ""
# Order (2026-12-14): hook, ranking, source. The bot builds X/Threads/TikTok from this caption, so the ranks must come first.
ig = (f"{cap_hook}\n\n" + "\n".join(lines)
      + f"\n\nRanked by top 8 finishes in {E} Limitless TCG online tournaments, {span} ({SPOTS} top 8 spots). "
        f"Ties go to wins, then top 4s. ▲ rising / ▼ falling vs {pspan}.\n{credit}\n\n#onepiecetcg #onepiececardgame #optcg #tcg #onepiecemeta")
title = f"Top {N} One Piece TCG Decks This Week: {r1['short']} Takes #1"
if len(title) > 60:
    title = f"Top {N} One Piece TCG Decks This Week"
def xsize(t):   # X weighting: characters above U+10FF (arrows, emoji) count 2
    return sum(2 if ord(c) > 4351 else 1 for c in t)
def x_text():
    head = f"{cap_hook}\n\nTop 8s, {E} Limitless events, {span.rsplit(',', 1)[0]}:\n"
    tail = "\n#onepiecetcg #optcg"
    body = []
    for r in sorted(rows, key=lambda r: r["rank"]):
        cand = body + [f"{r['rank']}. {r['short']} {r['top8']}{'' if r['trend'] == 'steady' else arrow[r['trend']]}"]
        if xsize(head + "\n".join(cand) + tail) > 280:
            break
        body = cand
    return head + "\n".join(body) + tail
x = x_text()
tiktok = (f"{cap_hook}\n\nTop {N} One Piece TCG decks this week ({span}), by top 8 finishes:\n"
          + "\n".join(f"{r['rank']}. {r['short']} ({r['number']}) {t8(r['top8'])}" for r in sorted(rows, key=lambda r: r["rank"]))
          + f"\n\nData: {E} Limitless TCG online tournaments. {credit}\n#onepiecetcg #optcg #onepiececardgame #tcg #onepiecemeta")
# Only title + caption: queue_reel.py posts everything after the title line as the caption (X/TikTok are made by the bot).
txt = f"YouTube title: {title}\n\n{ig}\n"
# owner rules: no calls to action; lengths (questions are fine since 2026-12-31)
BANNED = r"\bcomment|\bfollow\b|\bsubscribe|\bsave this|link in bio|\bshare\b|\btag a\b|let me know|\bdrop a\b"
xlen = xsize(x)
problems = [p for p, bad in [("X over 280", xlen > 280), ("IG over 2200", len(ig) > 2200), ("TikTok over 2200", len(tiktok) > 2200),
                             ("YouTube title over 100", len(title) > 100),
                             ("question or call to action", re.search(BANNED, txt + " ".join(v["say"] for v in voice), re.I))] if bad]
os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)
txt_path = os.path.join(ROOT, "out", f"{END.isoformat()}-op-top{N}.txt")
open(txt_path, "w").write(txt)
log = [e for e in log if e.get("week") != END.isoformat() or e.get("game") != "op"] + [{"week": END.isoformat(), "game": "op", "id": hook["id"], "say": voice[0]["say"]}]
json.dump(log, open(log_path, "w"), indent=1, ensure_ascii=False)
print("hook:", hook["id"], "|", voice[0]["say"])
for v in voice[1:]:
    print("  ", v["scene"], "|", v["say"])
print(f"texts: X {xlen}/280 · IG {len(ig)}/2200 · TikTok {len(tiktok)}/2200 · YT title {len(title)}")
print("wrote", ep_path, "and", txt_path)
if problems:
    sys.exit("TEXT PROBLEMS: " + ", ".join(problems))
