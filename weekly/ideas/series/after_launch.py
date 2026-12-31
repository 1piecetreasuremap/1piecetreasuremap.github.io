"""Starter Cards After Launch (Yu-Gi-Oh! + One Piece; Yu-Gi-Oh! uses any new TCG set since only one Structure Deck came out after Feb 2024; GitHub weekly build, 2026-12-15): how a starter's NEW cards moved
from launch week to today.

    python3 series/after_launch.py --slot 2026-12-27 --game ygo|op [--done out/done.json] [--hook 0] [--group N] [--n 4]

Deck choice (no --group): Yu-Gi-Oh! Structure Decks / One Piece Starter Decks (ST-xx) released from Feb 8, 2024
(the free price history starts then) and at least 60 days ago, never one done before (--done: weekly/state.json);
the newest such deck first.
Free data only:
  - which cards are new: Yu-Gi-Oh! = YGOPRODeck (first TCG set is this deck); One Piece = numbers of the starter (STxx-...);
  - launch-week prices: TCGCSV daily archives (tcgcsv.com/archive/tcgplayer/prices-YYYY-MM-DD.ppmd.7z), TCGplayer market
    price (YGO 1st Edition, OP Normal), averaged over the 7 days from the release date;
  - today's price: TCGCSV live prices.
Picks: the 3 printings that lost the most dollars, then the best % riser (launch price at least $0.50).
Writes episodes/<slot>-after-launch-<game>.json, out/<slot>-after-launch-<game>.txt, out/info.json.
"""
import argparse, datetime as dt, glob, json, os, re, shutil, statistics, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, ygo, op, save, SFX, CREDIT_YGO, CREDIT_OP, UA

ap = argparse.ArgumentParser()
ap.add_argument("--slot", required=True)
ap.add_argument("--game", choices=["op", "ygo"], default="ygo")
ap.add_argument("--done")
ap.add_argument("--hook", type=int, default=0)
ap.add_argument("--group", type=int)
ap.add_argument("--n", type=int, default=4)
a = ap.parse_args()
G = a.game
CAT = {"op": 68, "ygo": 2}[G]
today = dt.date.today()
done = set(json.load(open(a.done)) if a.done and os.path.exists(a.done) else [])
TMP = os.path.join(ROOT, "out", "raw", "after-launch"); os.makedirs(TMP, exist_ok=True)


def fetch(url, path, binary=False):
    if not os.path.exists(path):
        for i in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
                    open(path, "wb").write(r.read())
                break
            except urllib.error.HTTPError as e:
                if i == 3 or e.code not in (429, 500, 502, 503):
                    raise
                time.sleep(30 * (i + 1))      # TCGCSV rate limit: wait, don't give up (2026-12-15)
            except Exception:
                if i == 3:
                    raise
                time.sleep(5)
        time.sleep(0.3)
    return path if binary else json.load(open(path))


groups = fetch(f"https://tcgcsv.com/tcgplayer/{CAT}/groups", os.path.join(TMP, f"groups-{G}-{today}.json"))["results"]
FIRST = dt.date(2024, 2, 8)
if G == "ygo":
    sets = fetch("https://db.ygoprodeck.com/api/v7/cardsets.php", os.path.join(TMP, f"cardsets-{today}.json"))
    tcg_date = {s["set_name"]: s.get("tcg_date") for s in sets}
    # only one Structure Deck since Feb 2024 (Blue-Eyes White Destiny): every new TCG set counts (boosters, decks)
    pool = [g for g in groups if tcg_date.get(g["name"]) and not re.search(
        r"Promo|Prize|Tournament Pack|OTS|Tin\b|Mega-Pack|Reprint|Winner's Pack|Thank You|Limited Pack|Rarity Collection|Bonanza|Stampede|Speed Duel|Championship|Kaiba Set|2-Player", g["name"])]
    launch_of = lambda g: dt.date.fromisoformat(tcg_date[g["name"]])
else:
    pool = [g for g in groups if re.fullmatch(r"ST-\d\d", g.get("abbreviation") or "")]
    launch_of = lambda g: dt.date.fromisoformat(g["publishedOn"][:10])
if a.group:
    order = [next(g for g in pool if g["groupId"] == a.group)]
else:
    order = sorted([g for g in pool if FIRST <= launch_of(g) <= today - dt.timedelta(days=60) and g["groupId"] not in done], key=launch_of, reverse=True)
    if not order:
        sys.exit("no set left that launched after Feb 8, 2024 and was not done yet")


SUB = "1st Edition" if G == "ygo" else "Normal"


def rows_for(grp):
    global launch, GID, RAW, deck, code, now
    launch = launch_of(grp)
    GID = grp["groupId"]
    RAW = os.path.join(TMP, f"{G}-{GID}"); os.makedirs(RAW, exist_ok=True)
    deck = grp["name"].replace("Structure Deck: ", "") if G == "ygo" else re.sub(r"^(ST-\d+:\s*)?Starter Deck\s*\d*:?\s*", "", grp["name"]).strip() or grp["name"]
    code = grp.get("abbreviation") or ""
    print(f"{grp['name']} ({code}, group {GID}): launch {launch}")

    prods = fetch(f"https://tcgcsv.com/tcgplayer/{CAT}/{GID}/products", os.path.join(RAW, "products.json"))["results"]
    now = {(r["productId"], r["subTypeName"]): r["marketPrice"] for r in
           fetch(f"https://tcgcsv.com/tcgplayer/{CAT}/{GID}/prices", os.path.join(RAW, f"prices-{today}.json"))["results"] if r["marketPrice"]}


    def unpack(arc, d):
        """Only this deck's prices out of the day's archive (7z if installed, else py7zr)."""
        out = os.path.join(RAW, "x")
        want = f"{d}/{CAT}/{GID}/prices"
        if shutil.which("7z"):
            subprocess.run(["7z", "x", "-y", f"-o{out}", arc, f"*/{CAT}/{GID}/*"], check=True, capture_output=True)
        else:
            import py7zr
            with py7zr.SevenZipFile(arc, "r") as z:
                names = [n for n in z.getnames() if n.endswith(f"/{CAT}/{GID}/prices")]
                if names:
                    z.extract(path=out, targets=names)
        src = glob.glob(os.path.join(out, "*", str(CAT), str(GID), "prices"))
        return src[0] if src else None


    hist = {}
    for k in range(7):
        d = (launch + dt.timedelta(days=k)).isoformat()
        f = os.path.join(RAW, f"launch-{d}.json")
        if not os.path.exists(f):
            try:
                arc = os.path.join(TMP, f"{d}.7z")   # shared by sets launched the same day; removed at the end (2026-12-15)
                if not os.path.exists(arc):
                    arc = fetch(f"https://tcgcsv.com/archive/tcgplayer/prices-{d}.ppmd.7z", arc, binary=True)
            except Exception as e:
                print("  no archive for", d, e); continue
            src = unpack(arc, d)
            if not src:
                print("  no prices on", d); continue
            shutil.move(src, f)
            shutil.rmtree(os.path.join(RAW, "x"), ignore_errors=True)
        for r in json.load(open(f))["results"]:
            if r["marketPrice"]:
                hist.setdefault((r["productId"], r["subTypeName"]), []).append(r["marketPrice"])

    if G == "ygo":
        cards = fetch("https://db.ygoprodeck.com/api/v7/cardinfo.php?" + urllib.parse.urlencode({"cardset": grp["name"]}), os.path.join(RAW, "ygoprodeck.json"))["data"]
        new = set()
        for c in cards:
            first = min((tcg_date.get(s["set_name"]) or "9999", s["set_name"]) for s in c.get("card_sets", []))
            if first[1] == grp["name"]:
                new.add(c["name"])
    rows = []
    for p in prods:
        ed = {e["name"]: e["value"] for e in p.get("extendedData", [])}
        num = ed.get("Number") or ""
        if G == "ygo":
            base = re.sub(r"\s*\((?:[A-Z0-9]{2,5}-[A-Z]{2}\d{3}|[^()]*Rare)\)$", "", p["name"]).strip()
            if base not in new or "Misprint" in p["name"]:
                continue
        else:
            base = re.sub(r"\s*\(\d{3}\)$", "", p["name"]).strip()
            if not re.match(r"ST\d\d-\d{3}$", num) or not num.startswith(code.replace("-", "")) or re.search(r"\((?!\d{3}\))[^)]*\)", p["name"]):
                continue
        key = (p["productId"], SUB)
        if key not in now or len(hist.get(key, [])) < 4:
            continue
        then = statistics.mean(hist[key])
        rows.append({"name": base, "number": num, "rarity": ed.get("Rarity") or "", "pid": p["productId"], "then": round(then, 2),
                     "now": now[key], "pct": round(100 * (now[key] - then) / then), "days": len(hist[key])})
    return rows


for grp in order[:10]:                 # at most 10 sets per run (same-day archives are fetched once; TCGCSV is free: keep it small)
    rows = rows_for(grp)
    if len(rows) >= a.n:
        break
    print(f"  {grp['name']}: only {len(rows)} new cards with prices, next set")
for f in glob.glob(os.path.join(TMP, "*.7z")):
    os.remove(f)
for r in sorted(rows, key=lambda r: r["now"] - r["then"]):
    print(f"  {r['number']} {r['rarity'][:26]:26} {r['name'][:32]:32} ${r['then']:8.2f} -> ${r['now']:8.2f}  {r['pct']:+d}%")
if len(rows) < a.n:
    sys.exit(f"no set with enough priced new cards; last: only {len(rows)} new cards with launch-week and today prices: nothing built")
drops = sorted(rows, key=lambda r: r["now"] - r["then"])[: a.n - 1]
risers = sorted([r for r in rows if r["then"] >= 0.5 and r not in drops and r["pct"] > 0], key=lambda r: -r["pct"])
pick = drops + risers[:1]
if len(pick) < a.n:   # no riser: the 4 biggest drops
    pick = sorted(rows, key=lambda r: r["now"] - r["then"])[: a.n]

WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}
def w(n):
    n = int(n)
    if n < 20: return WORDS[n]
    if n < 100: return TENS[n // 10] + ("" if n % 10 == 0 else "-" + WORDS[n % 10])
    return ("a hundred" if n < 200 else w(n // 100) + " hundred") + ("" if n % 100 == 0 else " " + w(n % 100))
def money_say(v):
    return f"{w(round(v * 100))} cents" if v < 1 else f"{w(round(v))} dollars"
def money_show(v):
    return f"{round(v * 100)} cents" if v < 1 else f"${round(v)}"
RAR = {"Quarter Century Secret Rare": "quarter century secret rare", "Secret Rare": "secret rare", "Ultra Rare": "ultra rare", "Super Rare": "super rare",
       "SR": "super rare", "SEC": "secret rare", "L": "leader", "R": "rare", "C": "common", "UC": "uncommon"}
CHIP = {"Quarter Century Secret Rare": "QUARTER CENTURY SECRET RARE", "L": "LEADER", "SR": "SUPER RARE", "SEC": "SECRET RARE", "R": "RARE", "C": "COMMON", "UC": "UNCOMMON"}
OPN = json.load(open(os.path.join(ROOT, "data", "op_names.json"), encoding="utf-8"))
def short(n): return OPN["short"].get(n, n) if G == "op" else n
def say(n): return OPN["say"].get(short(n), short(n)) if G == "op" else n
def heard(n):
    if G == "op":
        return [short(n).lower()] + [h.lower() for h in OPN["heard"].get(short(n), [])]
    return [n.lower()]
d_now = f"{today:%b} {today.day}, {today.year}".upper()
end = launch + dt.timedelta(days=6)
d_then = (f"LAUNCH WEEK {launch:%b} {launch.day}-{end.day}, {launch.year}" if launch.month == end.month else
          f"LAUNCH WEEK {launch:%b} {launch.day} - {end:%b} {end.day}, {launch.year}").upper()
pics = {r["number"]: (ygo(r["name"]) if G == "ygo" else op(r["number"], r["pid"])) for r in pick}
art = lambda r: pics[r["number"]]["art"]
scenes, voice = [], []
big_drop = all(r["now"] < r["then"] / 2 for r in drops)
hooks = json.load(open(os.path.join(ROOT, "data", "after_launch_hooks.json"), encoding="utf-8"))
hk = hooks[a.hook % len(hooks)]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import reel_plan  # the Daily Planner's opening for today (2026-12-31); none = the hook above
_p = reel_plan.reel("after-launch-" + G, a.slot)
if _p:
    hk = dict(hk, say=_p["say"], big=_p["big"], outro=_p["outro"], big_half=_p["big"], say_half=_p["say"])
WAYS = reel_plan.ways(a.slot, G, 5)  # how each card comes in, new every time
deck_show = deck if G == "ygo" else f"{code} {deck}"
ctx = {"deck": deck, "min_then": w(int(min(r["then"] for r in drops) // 10 * 10)) if min(r["then"] for r in drops) >= 10 else "ten"}
if big_drop and min(r["then"] for r in drops) < 10:
    big_drop = False   # "cost over ten dollars" would not be true
GAME_CHIP = "YU-GI-OH" if G == "ygo" else "ONE PIECE"
scenes.append({"id": "hook", "type": "hook", "bg": art(pick[0]), "color": "#ff3b3b", "small": f"{deck_show} · LAUNCH → NOW".upper(),
               "big": hk["big_half"] if big_drop else hk["big"], "sub": hk["sub"].format(**ctx), "cards": [pics[r["number"]] for r in pick[:3]]})
voice.append({"scene": "hook", "say": (hk["say_half"] if big_drop else hk["say"]).format(**ctx), "cue": "big"})
for i, r in enumerate(pick):
    sid = f"c{i + 1}"
    up = r["pct"] >= 0
    tier = "big" if r["then"] >= 50 else "mid" if r["then"] >= 5 else "small"
    scenes.append({"id": sid, "type": "card", "enter": WAYS[i % 5], "bg": art(r), "color": "#19d36b" if up else "#ff3b3b", "card": pics[r["number"]],
                   "label": f"{short(r['name'])} · {r['number']}",
                   "chips": [{"t": CHIP.get(r["rarity"], r["rarity"].upper()), "c": "#ffd23f"}, {"t": "1ST EDITION" if G == "ygo" else code, "c": "#fff"}],
                   "thenNow": {"then": {"v": r["then"], "date": d_then}, "now": {"v": r["now"], "date": d_now}, "pct": r["pct"], "tier": tier}})
    rar = RAR.get(r["rarity"], r["rarity"].lower())
    if up and i == len(pick) - 1:
        first, show1 = f"{say(r['name'])} went the other way.", f"{short(r['name'])} went the other way."
    else:
        first, show1 = f"{say(r['name'])}, the {rar}.", f"{short(r['name'])}, the {rar}."
    voice.append({"scene": sid, "say": first, "show": show1, "cue": "name", "need": heard(r["name"])})
    voice.append({"scene": sid, "say": f"{money_say(r['then']).capitalize()} at launch. {money_say(r['now']).capitalize()} now.",
                  "show": f"{money_show(r['then'])} at launch. {money_show(r['now'])} now.", "cue": "price"})
scenes.append({"id": "recap", "type": "recap", "bg": art(pick[0]), "color": "#2a8cff", "title": "LAUNCH WEEK → NOW",
               "rows": [{"img": pics[r["number"]]["img"], "big": f"{r['pct']:+d}% · {short(r['name'])}", "small": f"{r['rarity']} · ${r['then']:.2f} → ${r['now']:.2f}",
                         "color": "#19d36b" if r["pct"] >= 0 else "#ff3b3b"} for r in pick],
               "note": f"TCGplayer market prices ({SUB}) via TCGCSV · launch week avg vs {d_now.title()}"})
voice.append({"scene": "recap", "say": hk["outro"].format(**ctx)})
stem = f"{a.slot}-after-launch-{G}"
ep = {"comp": "Beats", "chip": f"{GAME_CHIP} · AFTER LAUNCH", "tag": re.sub(r"-.*", "", pick[0]["number"]), "cashVol": 0.45,
      "source": f"TCGplayer market ({SUB}) via TCGCSV · launch week vs {d_now.title()}",
      "credit": "TCGplayer market prices via TCGCSV (daily archive + live), a guide, not advice",
      "scenes": scenes, "voice": voice, "sfx": SFX,
      "export": {"series": "After Launch", "date": a.slot, "title": ("Yu-Gi-Oh! " if G == "ygo" else "One Piece ") + deck, "stem": stem},
      "data": {"group": GID, "set": grp["name"], "launch": launch.isoformat(), "rows": rows, "picked": pick}}
lines = "\n".join(f"{'🟢' if r['pct'] >= 0 else '🔴'} {r['name']} ({r['number']}, {r['rarity']}{', 1st Ed.' if G == 'ygo' else ''}): ${r['then']:.2f} → ${r['now']:.2f} ({r['pct']:+d}%)" for r in pick)
cr, tags = (("", "#yugioh #yugiohtcg #yugiohocg #ygo #tcg") if G == "ygo" else
            ("", "#onepiecetcg #onepiececardgame #optcg #tcg #onepiecestarterdeck"))
title = hk["title"].format(**ctx)
if G == "op":
    title = title.replace(deck, f"One Piece {code}") if len(title.replace(deck, f"One Piece {code} {deck}")) > 70 else title.replace(deck, f"One Piece {code} {deck}")
txt = f"""YouTube title: {title}

{(hk.get('caption_half') if big_drop else hk['caption']).format(deck=deck_show)}

{lines}

Launch price = average TCGplayer market price ({SUB}) over launch week ({d_then.title().replace('Launch Week ', '')}); now = {d_now.title()}. Prices via TCGCSV. They change daily, so this is a guide, not buying advice.
{cr}

{tags}"""
save(ep, txt)
json.dump({"stem": stem, "done": GID, "deck": grp["name"], "title": ep["export"]["title"]}, open(os.path.join(ROOT, "out", "info.json"), "w"), ensure_ascii=False)
