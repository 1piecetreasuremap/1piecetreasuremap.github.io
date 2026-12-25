"""Sample of approved idea 912243 (2026-12-25): "The ban price drop". Opens on the print of the three banned-pair cards that fell the
most, then rewinds to the Bonney ban, then shows the other two cards.

    python3 ideas/samples/912243.py <out.mp4>      (run from weekly/ by weekly/idea_sample.py on GitHub)

Ban (checked 2026-12-25 on Bandai's own page, en.onepiece-cardgame.com/news/restriction.html): announced November 17, 2026, effective
  November 27, 2026: EB05-001 Jewelry Bonney can't be in one deck with OP13-001 Monkey.D.Luffy or OP01-002 Trafalgar Law
  (alt arts included). She is not banned by herself.
Prices: TCGplayer market price via TCGCSV. Before = the daily archive of November 16 (the day before the announcement), now = the
  day the script runs. Only these three card numbers are compared. Bonney was already falling before the ban: the price two
  weeks earlier is read too and said in the caption when it was higher, so the reel says "since the ban", never "because of".
Pictures: TCGplayer's scan of that exact print, only when it matches one of Bandai's official pictures of the number.
Look, 3D cards, voice, sound and checks = the weekly idea reels (Beats, render.mjs, check.py)."""
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

WEEKLY = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IDEAS = os.path.join(WEEKLY, "ideas")
sys.path.insert(0, WEEKLY)
_spec = importlib.util.spec_from_file_location("series_common", os.path.join(IDEAS, "series", "common.py"))
series = importlib.util.module_from_spec(_spec)   # own name: weekly/common.py (used by run.py) is called "common" too
_spec.loader.exec_module(series)
SFX, UA, PUB, save = series.SFX, series.UA, series.PUB, series.save

STEM = "idea-912243-ban-price-drop"
BEFORE, EARLIER = "2026-11-16", "2026-11-02"
BEFORE_S, EARLIER_S = "Nov 16, 2026", "Nov 2, 2026"
LEAST, THIN, GLITCH = 1.0, 5.0, 10.0   # under $1 = noise; mid price 5x the market = thin; 10x apart = a price glitch
GOLD, RED, BLUE, PURPLE, GREEN = "#ffd23f", "#ff3b3b", "#2a8cff", "#a05bff", "#19d36b"
BANDAI = "Bandai, Banned/Restricted Card notice, Nov 17, 2026"
BONNEY = ["bonney", "bonny", "bonnie", "boney", "bony", "bonni", "bonny's", "bonnie's", "bonney's"]
LUFFY = ["luffy", "loofy", "loofie", "luffie", "lufy", "luffi"]
LAW = ["law", "laws", "la"]
CARDS = {"EB05-001": ("Bonney", "Bonney", BONNEY), "OP13-001": ("Luffy", "[Luffy](/lˈufi/)", LUFFY), "OP01-002": ("Law", "Law", LAW)}
WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}


def w(n):
    if n >= 100:
        return WORDS[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + w(n % 100))
    return WORDS[n] if n < 20 else TENS[n // 10] + ("" if n % 10 == 0 else "-" + WORDS[n % 10])


def read(url, raw=False):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
                data = r.read()
            time.sleep(0.25)
            return data if raw else json.loads(data)
        except Exception:
            if i == 2:
                raise
            time.sleep(4)


def good(rows):
    """(product, printing) -> market price, without thin prices."""
    return {(r["productId"], r.get("subTypeName") or "Normal"): r["marketPrice"] for r in rows
            if r.get("marketPrice") and not (r.get("midPrice") and r["midPrice"] > THIN * r["marketPrice"])}


def archive(day, groups):
    """TCGCSV's price list of one past day, only for these sets."""
    with tempfile.TemporaryDirectory() as tmp:
        arc, out = os.path.join(tmp, "day.7z"), os.path.join(tmp, "x")
        with open(arc, "wb") as h:
            h.write(read(f"https://tcgcsv.com/archive/tcgplayer/prices-{day}.ppmd.7z", raw=True))
        if shutil.which("7z"):
            subprocess.run(["7z", "x", "-y", f"-o{out}", arc] + [f"*/68/{g}/*" for g in groups], check=True, capture_output=True)
        else:
            import py7zr
            with py7zr.SevenZipFile(arc, "r") as z:
                z.extract(path=out, targets=[n for n in z.getnames() if any(n.endswith(f"/68/{g}/prices") for g in groups)])
        rows = []
        for f in glob.glob(os.path.join(out, "*", "68", "*", "prices")):
            with open(f, encoding="utf-8") as h:
                rows += json.load(h)["results"]
        return good(rows)


def prints():
    """Every print of the three cards with a sure price on both days, biggest fall first."""
    with open(os.path.join(WEEKLY, "..", "data", "card_index.json"), encoding="utf-8") as h:
        index = json.load(h)["op"]
    groups = sorted({g for n in CARDS for g in index[n]})
    before, earlier, rows = archive(BEFORE, groups), archive(EARLIER, groups), []
    for g in groups:
        now = good(read(f"https://tcgcsv.com/tcgplayer/68/{g}/prices")["results"])
        for p in read(f"https://tcgcsv.com/tcgplayer/68/{g}/products")["results"]:
            number = next((e["value"] for e in p.get("extendedData", []) if e["name"] == "Number"), "")
            if number not in CARDS:
                continue
            for key, price in now.items():
                then = before.get(key)
                if key[0] != p["productId"] or not then or then < LEAST:
                    continue
                if max(then / price, price / then) > GLITCH:
                    print(f"  skipped, looks like a price glitch: {p['name']} {then} -> {price}")
                    continue
                extra = [x for x in re.findall(r"\(([^)]*)\)", p["name"]) if not re.fullmatch(r"\d+", x) and x != number]
                rows.append({"number": number, "pid": p["productId"], "sub": key[1], "print": " ".join(extra) or "Regular print",
                             "then": round(then, 2), "now": round(price, 2), "pct": round(100 * (price - then) / then),
                             "earlier": earlier.get(key)})
    rows.sort(key=lambda r: r["pct"])
    for r in rows:
        print(f"  {r['number']} {r['print']} {r['sub']}: {r['earlier']} -> {r['then']} -> {r['now']} ({r['pct']:+d}%)")
    return rows


def picture(r):
    """TCGplayer's scan of exactly this print, or None when it is not one of Bandai's official pictures of the number."""
    import card_check
    from PIL import Image
    d = os.path.join(PUB, "cards", "op")
    os.makedirs(d, exist_ok=True)
    try:
        path = series.dl(f"https://tcgplayer-cdn.tcgplayer.com/product/{r['pid']}_in_1000x1000.jpg", os.path.join(d, f"{r['number']}-{r['pid']}.jpg"))
        scan = Image.open(path)
        mine = card_check.fingerprint(scan)
        far = []
        for suffix in ("", "_p1", "_p2", "_p3"):
            try:
                ref = series.dl(f"https://en.onepiece-cardgame.com/images/cardlist/card/{r['number']}{suffix}.png", os.path.join(d, f"{r['number']}{suffix}-bandai.png"))
            except Exception:
                break
            far.append(card_check.distance(mine, card_check.fingerprint(Image.open(ref))))
    except Exception as e:
        print(f"  {r['number']} {r['pid']}: no scan ({type(e).__name__})")
        return None
    print(f"  {r['number']} {r['print']}: distance to Bandai's pictures {far}")
    if not far or min(far) > card_check.LIMIT or os.path.getsize(path) < 40000:
        return None
    rel = "cards/op/" + os.path.basename(path)
    return {"img": rel, "art": rel, "name": series.op_row(r["number"])[1], "aspect": round(scan.width / scan.height, 3)}


def picks():
    """The biggest fall first, then the biggest fall of each of the other two cards."""
    out, top = [], True
    rows = prints()
    for r in rows:
        if any(r["number"] == o["number"] for o, _ in out):
            continue
        pic = picture(r)
        if pic:
            if not out:
                top = r is rows[0]   # a print without a sure picture fell more: then the reel doesn't say "the most"
            out.append((r, pic))
    if not out or out[0][0]["pct"] > -15:
        sys.exit("no print of the three cards fell 15% or more since the ban: the idea has no story, do not build it")
    if len(out) < 3:
        sys.exit(f"only {[o['number'] for o, _ in out]} have a sure price and picture, all three cards are needed")
    return out, top


def move(r):
    """What the price did, said and shown, always as it is."""
    n = abs(r["pct"])
    if n < 3:
        return "barely moved.", "barely moved."
    word = "is down" if r["pct"] < 0 else "is up"
    return f"{word} {w(n)} percent.", f"{word} {n}%."


def episode(got, top, today):
    day = f"{today:%b} {today.day}, {today.year}"
    lead, pic = got[0]
    name, spoken, need = CARDS[lead["number"]]
    n = abs(lead["pct"])
    colors = [RED, BLUE, PURPLE]

    def scene(i, r, p):
        return {"id": f"c{i}", "type": "card", "bg": p["art"], "color": colors[i - 1], "card": p, "label": f"{CARDS[r['number']][0]} · {r['number']}",
                "chips": [{"t": r["print"], "c": GOLD}], "note": f"TCGplayer market price, {r['sub'].lower()} print, via TCGCSV",
                "thenNow": {"then": {"v": r["then"], "date": BEFORE_S}, "now": {"v": r["now"], "date": day}, "pct": r["pct"], "tier": "small"}, "min": 165}
    bon = next(p for r, p in got if r["number"] == "EB05-001")
    luf = next(p for r, p in got if r["number"] == "OP13-001")
    law = next(p for r, p in got if r["number"] == "OP01-002")
    scenes = [
        {"id": "hook", "type": "hook", "bg": pic["art"], "color": RED, "small": "SINCE THE BONNEY BAN", "big": [name.upper(), f"-{n}%"],
         "sub": f"{lead['number']} · {lead['print']} · {BEFORE_S[:6]} to {day}", "cards": [pic], "min": 85},
        scene(1, lead, pic),
        {"id": "ban", "type": "event", "bg": bon["art"], "color": GOLD, "kicker": "REWIND", "title": "THE BONNEY BAN",
         "chips": [{"t": "Announced Nov 17", "c": "#fff"}, {"t": "Live since Nov 27", "c": "#fff"}], "cards": [luf, bon, law],
         "prizeTitle": "BANNED PAIRS", "prizes": [{"t": "Bonney + Luffy", "c": RED, "fg": "#fff"}, {"t": "Bonney + Law", "c": RED, "fg": "#fff"}],
         "note": "Source: " + BANDAI, "min": 150},
        {"id": "legal", "type": "event", "bg": bon["art"], "color": GREEN, "kicker": "NOT BANNED ALONE", "title": "BONNEY IS STILL LEGAL",
         "chips": [{"t": "EB05-001", "c": "#fff"}], "cards": [bon],
         "prizeTitle": "ONLY THESE LEADERS ARE OUT", "prizes": [{"t": "OP13-001 Luffy", "c": GOLD}, {"t": "OP01-002 Law", "c": GOLD}],
         "note": "Source: " + BANDAI, "min": 130},
        scene(2, *got[1]), scene(3, *got[2]),
        {"id": "recap", "type": "recap", "bg": pic["art"], "color": GOLD, "title": "SINCE THE BONNEY BAN",
         "rows": [{"img": p["img"], "big": f"{CARDS[r['number']][0]} · {r['pct']:+d}%", "small": f"{r['print']}: ${r['then']:.2f} to ${r['now']:.2f}",
                   "color": c} for (r, p), c in zip(got, colors)],
         "note": f"TCGplayer market prices via TCGCSV · {BEFORE_S[:6]} to {day} · a guide, not advice", "min": 130}]
    voice = [{"scene": "hook", "say": f"This {spoken} lost {w(n)} percent since the Bonney ban.",
              "show": f"This {name} lost {n}% since the Bonney ban.", "cue": "big", "need": [need, BONNEY] if name != "Bonney" else BONNEY},
             {"scene": "c1", "say": "Here is the price from the day before the news.", "cue": "then"},
             {"scene": "c1", "say": "And here it is now." if not top else "And now, the biggest drop of the three cards in the ban.", "cue": "price"},
             {"scene": "ban", "say": "Rewind. On November seventeenth, Bandai banned two pairs.", "show": "Rewind. On November 17th, Bandai banned two pairs."},
             {"scene": "ban", "say": "Bonney can't be in one deck with this [Luffy](/lˈufi/), or this Law.",
              "show": "Bonney can't be in one deck with this Luffy, or this Law.", "cue": "prizes", "need": [BONNEY, LUFFY, LAW]},
             {"scene": "legal", "say": "She's still legal with every other leader her color allows.", "cue": "prizes"}]
    for i, (r, _) in enumerate(got[1:], 2):
        said, shown = move(r)
        nm, sp, nd = CARDS[r["number"]]
        voice.append({"scene": f"c{i}", "say": f"{sp} {said}", "show": f"{nm} {shown}", "cue": "price", "need": nd})
    voice.append({"scene": "recap", "say": "One rule change, three cards, and none of them left the game."})
    ep = {"comp": "Beats", "chip": "ONE PIECE · THE BONNEY BAN", "tag": f"PRICES {today:%b} {today.day}".upper(),
          "source": f"TCGplayer market prices via TCGCSV · {day}", "cashVol": 0.3,
          "credit": f"TCGplayer market prices via TCGCSV ({day}), a guide, not advice", "scenes": scenes, "voice": voice, "sfx": SFX,
          "export": {"series": "Ban", "date": today.isoformat(), "title": "Prices Since the Bonney Ban", "stem": STEM},
          "data": {"picked": [r for r, _ in got], "prices_date": today.isoformat()}}
    lines = "\n".join(f"{'📉' if r['pct'] < 0 else '📈'} {CARDS[r['number']][0]} ({r['number']}, {r['print']}): ${r['then']:.2f} to ${r['now']:.2f} ({r['pct']:+d}%)" for r, _ in got)
    slide = [f"{CARDS[r['number']][0]} was already falling before the news: ${r['earlier']:.2f} on {EARLIER_S}." for r, _ in got
             if r["earlier"] and r["earlier"] > r["then"] * 1.1]
    txt = f"""YouTube title: {name} Fell {n}% Since the Bonney Ban (One Piece TCG)

On November 17, Bandai banned two pairs: Jewelry Bonney (EB05-001) can't be in one deck with the OP13 Luffy leader or the OP01 Law leader anymore. The rule has been live since November 27.

{lines}
{chr(10) + chr(10).join(slide) + chr(10) if slide else ""}
Bonney isn't banned by herself, so she stays legal with other leaders.

Prices compare {BEFORE_S} (the day before the news) with {day}: TCGplayer market prices via TCGCSV. A guide, not buying advice. Ban source: Bandai's Banned/Restricted Card notice.

#onepiecetcg #onepiececardgame #optcg #jewelrybonney
"""
    return ep, txt


def main(out):
    import run                       # weekly/run.py: the same voice -> other speeds -> text-only steps as every weekly reel
    from pathlib import Path
    ep = save(*episode(*picks(), run.now_ny().date()))
    mp4 = os.path.join(IDEAS, "out", STEM + ".mp4")
    ok, voiced, _ = run.render_and_check(IDEAS, ep, mp4, "af_heart", ["check.py", ep, mp4])
    if not ok:
        sys.exit("the reel did not pass the checks")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mp4, out)
    print(json.dumps({"ok": True, "voiced": voiced}))


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
