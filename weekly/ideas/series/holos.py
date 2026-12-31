"""Holos Under $5 (One Piece + Yu-Gi-Oh!; GitHub weekly build, 2026-12-15): 5 good-looking holo cards that cost under $5 today.

    python3 series/holos.py --slot 2026-12-27 --game op|ygo [--used out/used.json] [--hook 0] [--dry]

Prices: TCGplayer market price via TCGCSV (tcgcsv.com, free), read on the day the script runs (date on screen).
One Piece: base-print SR / SEC only (no Parallel / Alternate Art / SP / Manga); picture checked against Bandai's.
Yu-Gi-Oh!: Ultra / Secret / Quarter Century Secret / Collector's / Prismatic rares from the last 3 years of sets;
only cards with ONE artwork (so the YGOPRODeck picture is exactly the card); popularity = YGOPRODeck views; price =
the cheapest printing's market price (1st Edition or Unlimited, named in the caption).
Picks: well-known cards first, 5 different names, never a card from an earlier episode (--used: weekly/state.json).
Writes episodes/<slot>-holos-<game>.json, out/<slot>-holos-<game>.txt and out/info.json (cards used, hook index).
"""
import argparse, datetime as dt, json, os, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, op, ygo, save, SFX, CREDIT_OP, CREDIT_YGO, UA, op_row

ap = argparse.ArgumentParser()
ap.add_argument("--slot", required=True)
ap.add_argument("--game", choices=["op", "ygo"], default="op")
ap.add_argument("--used")
ap.add_argument("--hook", type=int, default=0)
ap.add_argument("--max", type=float, default=5.0)
ap.add_argument("--min", type=float, default=0.75)
ap.add_argument("--dry", action="store_true")
a = ap.parse_args()
G = a.game
today = dt.date.today()
RAW = os.path.join(ROOT, "out", "raw", "holos", today.isoformat() + "-" + G); os.makedirs(RAW, exist_ok=True)
used = set(json.load(open(a.used)) if a.used and os.path.exists(a.used) else [])
CAT = {"op": 68, "ygo": 2}[G]


def get(path):
    f = os.path.join(RAW, path.strip("/").replace("/", "_") + ".json")
    if not os.path.exists(f):
        for i in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(f"https://tcgcsv.com/tcgplayer/{CAT}" + path, headers=UA), timeout=60) as r:
                    open(f, "wb").write(r.read())
                break
            except Exception:
                if i == 2:
                    raise
                time.sleep(4)
        time.sleep(0.25)
    return json.load(open(f))["results"]


WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}
def w(n): return WORDS[n] if n < 20 else TENS[n // 10] + ("" if n % 10 == 0 else "-" + WORDS[n % 10])
def say_price(p):
    d, c = int(p), round((p - int(p)) * 100)
    if c == 100: d, c = d + 1, 0
    if d == 0: return f"{w(c)} cents"
    return f"{w(d)} dollars" if c == 0 else f"{w(d)} {('oh ' + w(c)) if c < 10 else w(c)}"

cands = []
if G == "op":
    FAMOUS = ["Monkey.D.Luffy", "Roronoa Zoro", "Nami", "Shanks", "Portgas.D.Ace", "Trafalgar Law", "Boa Hancock", "Yamato", "Kaido",
              "Charlotte Linlin", "Edward.Newgate", "Nico Robin", "Sanji", "Usopp", "Tony Tony.Chopper", "Franky", "Brook", "Jinbe", "Sabo",
              "Dracule Mihawk", "Crocodile", "Donquixote Doflamingo", "Charlotte Katakuri", "Eustass\"Captain\"Kid", "Uta", "Nefeltari Vivi",
              "Perona", "Enel", "Rob Lucci", "Smoker", "Monkey.D.Garp", "Gol.D.Roger", "Buggy", "Marshall.D.Teach", "Sakazuki", "Borsalino",
              "Kuzan", "Silvers Rayleigh", "Kouzuki Oden", "Shirahoshi", "Reiju", "Carrot", "Koby", "Bartholomew Kuma", "Kalgara"]
    groups = [g for g in get("/groups") if re.match(r"^(OP|EB|ST|PRB)", g.get("abbreviation") or "") and " RE" not in (g.get("abbreviation") or "")]
    for g in groups:
        prods = {p["productId"]: p for p in get(f"/{g['groupId']}/products")}
        prices = {}
        for pr in get(f"/{g['groupId']}/prices"):
            if pr.get("marketPrice"):
                prices.setdefault(pr["productId"], pr["marketPrice"])
        for pid, p in prods.items():
            ed = {e["name"]: e["value"] for e in p.get("extendedData", [])}
            if ed.get("Rarity") not in ("SR", "SEC") or re.search(r"\((?!\d{3}\))[^)]*\)", p["name"]):
                continue
            price = prices.get(pid)
            if not price or not (a.min <= price < a.max):
                continue
            base = re.sub(r"\s*\(\d{3}\)$", "", p["name"]).strip()
            cands.append({"number": ed.get("Number"), "name": base, "rarity": ed["Rarity"], "price": price, "pid": pid, "sub": "",
                          "set": g["abbreviation"], "set_name": g["name"], "published": g["publishedOn"][:10]})
    fam = {n: i for i, n in enumerate(FAMOUS)}
    cands = [c for c in cands if c["number"] and c["number"] not in used]
    cands.sort(key=lambda c: (c["name"] not in fam, fam.get(c["name"], 99), c["rarity"] != "SEC", -int(c["published"].replace("-", ""))))
else:
    HOLO = {"Ultra Rare", "Secret Rare", "Quarter Century Secret Rare", "Collector's Rare", "Prismatic Secret Rare", "Platinum Secret Rare"}
    since = (today - dt.timedelta(days=3 * 365)).isoformat()
    groups = [g for g in get("/groups") if since <= g["publishedOn"][:10] <= today.isoformat() and not re.search(
        r"Promo|Prize|Tournament|Sneak|Special Edition|Tin\b|Mattel|Video Game|Lost Art|Championship|Duelist League", g["name"])]
    for g in groups:
        prods = {p["productId"]: p for p in get(f"/{g['groupId']}/products")}
        best = {}
        for pr in get(f"/{g['groupId']}/prices"):
            if pr.get("marketPrice") and (pr["productId"] not in best or pr["marketPrice"] < best[pr["productId"]][0]):
                best[pr["productId"]] = (pr["marketPrice"], pr.get("subTypeName") or "")
        for pid, p in prods.items():
            ed = {e["name"]: e["value"] for e in p.get("extendedData", [])}
            if ed.get("Rarity") not in HOLO or pid not in best:
                continue
            price, sub = best[pid]
            if not (a.min <= price < a.max):
                continue
            name = re.sub(r"\s*\((?:[^()]*Rare|[A-Z0-9]{2,5}-[A-Z]{2}\d{3})\)$", "", p["name"]).strip()
            cands.append({"number": ed.get("Number"), "name": name, "rarity": ed["Rarity"], "price": price, "pid": pid, "sub": sub,
                          "set": (ed.get("Number") or "").split("-")[0], "set_name": g["name"], "published": g["publishedOn"][:10]})
    cands = [c for c in cands if c["number"] and c["name"] not in used]
    # popularity + one-artwork check: YGOPRODeck (exact names, 20 per call)
    info = {}
    names = sorted({c["name"] for c in cands})
    for i in range(0, len(names), 20):
        q = urllib.parse.urlencode({"name": "|".join(names[i:i + 20]), "misc": "yes"})
        try:
            with urllib.request.urlopen(urllib.request.Request("https://db.ygoprodeck.com/api/v7/cardinfo.php?" + q, headers=UA), timeout=60) as r:
                for c in json.loads(r.read())["data"]:
                    info[c["name"]] = c
        except Exception:
            pass   # a batch with one unknown name fails as a whole: those cards are skipped
        time.sleep(0.12)

    def views(c):
        m = (info[c["name"]].get("misc_info") or [{}])[0]
        return int(m.get("views") or 0)
    cands = [c for c in cands if c["name"] in info and len(info[c["name"]].get("card_images", [])) == 1]
    cands.sort(key=lambda c: (-views(c), c["price"]))
print(f"{len(cands)} candidates between ${a.min} and ${a.max} (TCGCSV {today}):")
for c in cands[:30]:
    print(f"  {c['number']:12} {c['rarity'][:12]:12} ${c['price']:5.2f} {c['sub'][:12]:12} {c['name'][:34]:34} {c['set_name'][:30]}")
if a.dry:
    sys.exit(0)
pick, seen = [], set()
for c in cands:
    if c["name"] not in seen:
        pick.append(c); seen.add(c["name"])
    if len(pick) == 5:
        break
if len(pick) < 5:
    sys.exit("fewer than 5 holos under the price: nothing built")
pick.sort(key=lambda c: -c["price"])          # countdown: dearest first, cheapest last

NAMES = json.load(open(os.path.join(ROOT, "data", "op_names.json"), encoding="utf-8"))
def short(n): return NAMES["short"].get(n, n) if G == "op" else n
def say(n): return NAMES["say"].get(short(n), short(n)) if G == "op" else n
def heard(n):
    if G == "op":
        return [short(n).lower()] + [h.lower() for h in NAMES["heard"].get(short(n), [])]
    return [n.lower()]
def set_say(code):
    m = re.match(r"([A-Z]+)-?(\d+)", code)
    return " ".join(m.group(1)) + " " + w(int(m.group(2)))
RW = {"SEC": "secret rare", "SR": "super rare", "Ultra Rare": "ultra rare", "Secret Rare": "secret rare",
      "Quarter Century Secret Rare": "quarter century secret rare", "Collector's Rare": "collector's rare",
      "Prismatic Secret Rare": "prismatic secret rare", "Platinum Secret Rare": "platinum secret rare"}
CHIP = {"Quarter Century Secret Rare": "QC SECRET RARE"}
COLORS = {"Red": "#ff3b3b", "Green": "#19d36b", "Blue": "#2a8cff", "Purple": "#a04dff", "Black": "#9aa3b5", "Yellow": "#ffd23f"}
date_s = f"{today:%b} {today.day}, {today.year}"
GAME_CAP, GAME_SAY, GAME_CHIP = {"op": ("One Piece TCG", "One Piece", "ONE PIECE"), "ygo": ("Yu-Gi-Oh!", "Yoo-ghee-oh", "YU-GI-OH!")}[G]
scenes, voice = [], []
cards = [op(c["number"], c["pid"]) if G == "op" else ygo(c["name"]) for c in pick]
hooks = json.load(open(os.path.join(ROOT, "data", "holos_hooks.json"), encoding="utf-8"))
hk = hooks[a.hook % len(hooks)]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import reel_plan  # the Daily Planner's opening for today (2026-12-31); none = the hook above
_p = reel_plan.reel("holos-" + G, a.slot)
if _p:
    hk = dict(hk, say=_p["say"], big=_p["big"], outro=_p["outro"])
WAYS = reel_plan.ways(a.slot, G, 5)  # how each card comes in, new every time
fmt = lambda t: t.format(date=date_s.upper(), game=GAME_CAP, game_say=GAME_SAY)
show_fmt = lambda t: t.format(date=date_s.upper(), game=GAME_CAP, game_say=GAME_CAP.replace(" TCG", ""))
scenes.append({"id": "hook", "type": "hook", "bg": cards[-1]["img"], "color": "#ffd23f", "small": fmt(hk["small"]),
               "big": hk["big"], "sub": hk.get("sub"), "cards": cards[:5]})
PHON = {r"\bholos\b": "[holos](/hˈOlOz/)", r"\bholo\b": "[holo](/hˈOlO/)"}   # pronunciation.md: holo = HOH-loh, not "hollow"
def phon(t):
    for k, v in PHON.items():
        t = re.sub(k, v, t)
    return t
voice.append({"scene": "hook", "say": phon(fmt(hk["say"])), "show": show_fmt(hk["say"]), "cue": "big"})
for i, (c, card) in enumerate(zip(pick, cards)):
    sid = f"c{i + 1}"
    col = COLORS.get((op_row(c["number"])[3] or ["Yellow"])[0], "#ffd23f") if G == "op" else ["#ffd23f", "#2a8cff", "#a04dff", "#ff3b3b", "#19d36b"][i]
    scenes.append({"id": sid, "type": "card", "enter": WAYS[i % 5], "bg": card["img"], "color": col, "card": card,
                   "label": f"{short(c['name'])} · {c['number']}",
                   "chips": [{"t": (c["rarity"] + " · FULL HOLO") if G == "op" else CHIP.get(c["rarity"], c["rarity"].upper()), "c": "#ffd23f"},
                             {"t": c["set"], "c": "#fff"}],
                   "price": {"v": round(c["price"], 2), "date": date_s.upper(), "tier": "small", "label": "MARKET"}, "min": 138})
    if G == "op":
        line = (f"{say(c['name'])}, the {set_say(c['set'])} {RW[c['rarity']]}.", f"{short(c['name'])}, the {c['set']} {RW[c['rarity']]}.")
    else:
        line = (f"{c['name']}, the {RW[c['rarity']]}.", f"{c['name']}, the {RW[c['rarity']]}.")
    if _p and _p.get("cards"):
        line = tuple(_p["cards"][i].format(card=n, rarity=RW[c["rarity"]]) for n in ((say(c["name"]), short(c["name"])) if G == "op" else (c["name"], c["name"])))
    voice.append({"scene": sid, "say": line[0], "show": line[1], "cue": "name", "need": heard(c["name"])})
    voice.append({"scene": sid, "say": f"{say_price(c['price']).capitalize()}.", "show": f"${c['price']:.2f}.", "cue": "price"})
scenes.append({"id": "recap", "type": "recap", "bg": cards[0]["img"], "color": "#ffd23f", "title": "5 HOLOS UNDER $5",
               "rows": [{"img": cd["img"], "big": f"{short(c['name'])} · ${c['price']:.2f}", "small": f"{c['number']} · {c['rarity']}", "color": "#ffd23f"}
                        for c, cd in zip(pick, cards)],
               "note": f"TCGplayer market prices via TCGCSV · {date_s} · a guide, not advice"})
voice.append({"scene": "recap", "say": phon(fmt(hk["outro"])), "show": show_fmt(hk["outro"])})
stem = f"{a.slot}-holos-{G}"
credit = CREDIT_OP if G == "op" else CREDIT_YGO
ep = {"comp": "Beats", "chip": f"{GAME_CHIP} · HOLOS UNDER $5", "tag": "PRICES " + f"{today:%b} {today.day}".upper(),
      "source": f"TCGplayer market prices via TCGCSV · {date_s}", "cashVol": 0.3,
      "credit": f"TCGplayer market prices via TCGCSV ({date_s}), a guide, not advice",
      "scenes": scenes, "voice": voice, "sfx": SFX,
      "export": {"series": "Holos Under $5", "date": a.slot, "title": f"{GAME_CAP.replace(' TCG', '')} " + ", ".join(short(c["name"]) for c in pick[:3]), "stem": stem},
      "data": {"picked": pick, "prices_date": today.isoformat()}}
if G == "op":
    lines = "\n".join(f"✨ {c['name']} ({c['number']}, {c['rarity']}, {c['set']}): ${c['price']:.2f}" for c in pick)
    note = "Base-print foils only."
    tags = "#onepiecetcg #onepiececardgame #optcg #tcg #onepiececards"
    cr = ""
else:
    lines = "\n".join(f"✨ {c['name']} ({c['number']}, {c['rarity']}, {c['sub'] or 'any'}): ${c['price']:.2f}" for c in pick)
    note = "Cheapest printing of each card (edition in brackets)."
    tags = "#yugioh #yugiohtcg #yugiohocg #ygo #tcg"
    cr = ""
txt = f"""YouTube title: {fmt(hk['title'])}

{fmt(hk['caption'])}

{lines}

{note} Prices are TCGplayer market prices via TCGCSV on {date_s}; they change daily, so this is a guide, not buying advice.
{cr}

{tags}"""
save(ep, txt)
json.dump({"stem": stem, "used": [c["number"] if G == "op" else c["name"] for c in pick], "title": ep["export"]["title"]},
          open(os.path.join(ROOT, "out", "info.json"), "w"), ensure_ascii=False)
print("picked:", [(c["number"], c["name"], c["price"]) for c in pick])
