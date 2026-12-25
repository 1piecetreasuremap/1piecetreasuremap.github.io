"""Sample of approved idea 912242 (2026-12-25): "Joey's anime aces under $5". Opens on the cheapest foil Flame Swordsman when
one is under $5 (none was on 2026-12-25), else on Red-Eyes Black Dragon; then Time Wizard and more of Joey's cards, each with how he got it or used it in the anime.

    python3 ideas/samples/912242.py <out.mp4>      (run from weekly/ by weekly/idea_sample.py on GitHub)

Prices: TCGplayer market price via TCGCSV, read when the script runs (date on screen); cheapest foil printing of each card.
Anime facts checked 2026-12-25 from search extracts of Yugipedia (Joey Wheeler; Joey Wheeler and Rex Raptor's Duelist Kingdom
  Duel; Joey Wheeler and Bandit Keith's Duel;
  Yu-Gi-Oh! - Episode 064) and Screen Rant (Jinzo); the pages could not be opened from the cloud.
Pictures: a card with several artworks gets the one that matches TCGplayer's scan of that exact printing (card_check
  fingerprint); no clear match = the next cheapest printing is used, never a guess.
Look, 3D cards, voice, sound and checks = the weekly idea reels (Beats, render.mjs, check.py)."""
import importlib.util
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request

WEEKLY = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IDEAS = os.path.join(WEEKLY, "ideas")
sys.path.insert(0, WEEKLY)
_spec = importlib.util.spec_from_file_location("series_common", os.path.join(IDEAS, "series", "common.py"))
series = importlib.util.module_from_spec(_spec)   # own name: weekly/common.py (used by run.py) is called "common" too
_spec.loader.exec_module(series)
SFX, UA, PUB, save = series.SFX, series.UA, series.PUB, series.save

STEM = "idea-912242-joey-aces"
TOP, LEAST = 5.0, 0.20
GOLD, RED, BLUE, PURPLE, GREEN = "#ffd23f", "#ff3b3b", "#2a8cff", "#a05bff", "#19d36b"
FOIL = {"Super Rare", "Ultra Rare", "Secret Rare", "Gold Rare", "Gold Secret Rare", "Premium Gold Rare", "Platinum Rare",
        "Platinum Secret Rare", "Prismatic Secret Rare", "Quarter Century Secret Rare", "Collector's Rare", "Ultimate Rare",
        "Starfoil Rare", "Starfoil", "Shatterfoil Rare", "Mosaic Rare"}
# name, short label, color, voice line, shown line, accepted spellings, note (source on screen), recap line
ACES = [
    ("Flame Swordsman", "Flame Swordsman", RED, "Joey used it against Bandit Keith in Duelist Kingdom.", None, None,
     "Anime: Duelist Kingdom, Joey vs Bandit Keith (Yugipedia)", "Used against Bandit Keith"),
    ("Red-Eyes Black Dragon", "Red-Eyes", PURPLE, "Red Eyes Black Dragon was Rex Raptor's card, until Joey won it.",
     "Red-Eyes Black Dragon was Rex Raptor's card, until Joey won it.", ["red eyes black dragon", "red eyes", "red eye"],
     "Anime: Duelist Kingdom, Joey vs Rex Raptor (Yugipedia)", "Won from Rex Raptor"),
    ("Time Wizard", "Time Wizard", BLUE, "Time Wizard was a gift from Yugi.", None, ["time wizard", "time wizards"],
     "Anime: Yugi gives it to Joey before Duelist Kingdom (Yugipedia)", "A gift from Yugi"),
    ("Jinzo", "Jinzo", GREEN, "Jinzo came from Espa Roba, after a win in Battle City.", None,
     ["jinzo", "jinso", "ginzo", "gin zo", "jin zo", "genzo", "jenzo"],
     "Anime: Battle City, Joey vs Espa Roba (Screen Rant)", "Won from Espa Roba"),
    ("Gearfried the Iron Knight", "Gearfried", GOLD, "Joey played Gearfried the Iron Knight against Weevil in Battle City.", None,
     ["gearfried", "gear freed", "gearfreed", "gear fried", "geerfried", "iron knight"],
     "Anime: episode 64, Joey vs Weevil (Yugipedia)", "Played against Weevil"),
]
WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}


def w(n):
    return WORDS[n] if n < 20 else TENS[n // 10] + ("" if n % 10 == 0 else "-" + WORDS[n % 10])


def say_price(p):
    d, c = divmod(round(p * 100), 100)
    if not d:
        return f"{w(c)} cents"
    if not c:
        return "one dollar" if d == 1 else f"{w(d)} dollars"
    return f"{w(d)} {('oh ' + w(c)) if c < 10 else w(c)}"


def read(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return json.loads(r.read())
        except Exception:
            if i == 2:
                raise
            time.sleep(4)


_SEEN = {}


def tcg(path):
    if path not in _SEEN:
        _SEEN[path] = read("https://tcgcsv.com/tcgplayer/2" + path)["results"]
        time.sleep(0.25)
    return _SEEN[path]


def plain(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def printings(card):
    """Every foil printing of the card with a market price under $5, cheapest first (only the sets YGOPRODeck lists for it)."""
    codes = {s["set_code"].split("-")[0].upper() for s in card.get("card_sets", [])}
    sets = {plain(s["set_name"]) for s in card.get("card_sets", [])}
    out = []
    for g in tcg("/groups"):
        if (g.get("abbreviation") or "").upper() not in codes and plain(g["name"]) not in sets:
            continue
        prices = {}
        for pr in tcg(f"/{g['groupId']}/prices"):
            if pr.get("marketPrice"):
                prices.setdefault(pr["productId"], []).append((pr["marketPrice"], pr.get("subTypeName") or ""))
        for p in tcg(f"/{g['groupId']}/products"):
            if plain(re.sub(r"\s*\(.*", "", p["name"])) != plain(card["name"]) or re.search(r"oversized|misprint|error", p["name"], re.I):
                continue
            ed = {e["name"]: e["value"] for e in p.get("extendedData", [])}
            if ed.get("Rarity") not in FOIL or not ed.get("Number") or p["productId"] not in prices:
                continue
            price, sub = min(prices[p["productId"]])
            if LEAST <= price < TOP:
                out.append({"name": card["name"], "number": ed["Number"], "rarity": ed["Rarity"], "price": round(price, 2),
                            "sub": sub, "pid": p["productId"], "set_name": g["name"]})
    return sorted(out, key=lambda c: c["price"])


def picture(card, c):
    """YGOPRODeck's picture of exactly this printing's artwork, or None when that is not certain."""
    import card_check
    from PIL import Image
    d = os.path.join(PUB, "cards", "ygo")
    os.makedirs(d, exist_ok=True)
    ids = [i["id"] for i in card["card_images"]]
    if len(ids) > 1:
        try:
            scan = series.dl(f"https://tcgplayer-cdn.tcgplayer.com/product/{c['pid']}_in_1000x1000.jpg", os.path.join(d, f"scan-{c['pid']}.jpg"))
            mine = card_check.fingerprint(Image.open(scan))
        except Exception as e:
            print(f"  {c['number']}: no scan ({type(e).__name__})")
            return None
        far = sorted((card_check.distance(mine, card_check.fingerprint(Image.open(
            series.dl(f"https://images.ygoprodeck.com/images/cards/{i}.jpg", os.path.join(d, f"{i}.jpg"))))), i) for i in ids)
        print(f"  {c['number']} {c['rarity']} ${c['price']}: {far[:3]}")
        if far[0][0] > card_check.LIMIT or far[1][0] - far[0][0] < 6:
            return None
        ids = [far[0][1]]
    i = ids[0]
    series.dl(f"https://images.ygoprodeck.com/images/cards/{i}.jpg", os.path.join(d, f"{i}.jpg"))
    series.dl(f"https://images.ygoprodeck.com/images/cards_cropped/{i}.jpg", os.path.join(d, f"{i}-art.jpg"))
    return {"img": f"cards/ygo/{i}.jpg", "art": f"cards/ygo/{i}-art.jpg", "name": card["name"], "aspect": 0.686}


def picks():
    out = []
    for ace in ACES:
        card = read("https://db.ygoprodeck.com/api/v7/cardinfo.php?" + urllib.parse.urlencode({"name": ace[0]}))["data"][0]
        found = printings(card)
        print(f"{ace[0]}: {len(found)} foil printings under $5")
        for c in found:
            pic = picture(card, c)
            if pic:
                out.append((ace, c, pic))
                break
    names = [a[0] for a, _, _ in out]
    print("picked:", [(c["number"], c["rarity"], c["price"]) for _, c, _ in out])
    missing = [a[0] for a in ACES[1:3] if a[0] not in names]   # no foil Flame Swordsman under $5 = the reel opens on Red-Eyes
    if missing or len(out) < 4:
        sys.exit(f"not enough sure foil printings under $5 (found {names}, must have {missing})")
    return out


def episode(got, today):
    day = f"{today:%b} {today.day}, {today.year}"
    lead, first, pic = got[0]
    flame = lead[0] == "Flame Swordsman"
    name = lead[0]
    spoken = name.replace("-", " ")
    scenes = [{"id": "hook", "type": "hook", "bg": pic["art"], "color": lead[2], "small": "JOEY'S ACE", "big": [lead[1].upper(), f"${first['price']:.2f}"],
               "sub": f"{first['rarity']} foil · {first['number']} · {day}", "cards": [pic], "min": 85}]
    said = say_price(first["price"])
    voice = [{"scene": "hook", "say": f"A shiny {spoken}, Joey's ace, for {said}.",
              "show": f"A shiny {name}, Joey's ace, for ${first['price']:.2f}.", "cue": "big",
              "need": ["flame swordsman", "flame swordsmen", "flames swordsman", "flame swords man"] if flame else lead[5]}]
    for i, (ace, c, p) in enumerate(got):
        sid = f"c{i + 1}"
        scenes.append({"id": sid, "type": "card", "bg": p["art"], "color": ace[2], "card": p, "label": ace[0],
                       "chips": [{"t": c["rarity"], "c": GOLD}, {"t": c["number"], "c": "#fff"}], "note": ace[6],
                       "price": {"v": c["price"], "date": day.upper(), "tier": "small", "label": "MARKET"}, "min": 125})
        line = {"scene": sid, "say": ace[3], "cue": "name"}
        if ace[4]:
            line["show"] = ace[4]
        if ace[5]:
            line["need"] = ace[5]
        voice.append(line)
        if i:
            voice.append({"scene": sid, "say": say_price(c["price"]).capitalize() + ".", "show": f"${c['price']:.2f}.", "cue": "price"})
    scenes.append({"id": "recap", "type": "recap", "bg": got[1][2]["art"], "color": GOLD, "title": "JOEY'S ACES UNDER $5",
                   "rows": [{"img": p["img"], "big": f"{a[1]} · ${c['price']:.2f}", "small": a[7], "color": a[2]} for a, c, p in got],
                   "note": f"TCGplayer market prices via TCGCSV · {day} · a guide, not advice", "min": 130})
    voice.append({"scene": "recap", "say": f"{w(len(got)).capitalize()} pieces of Joey's story, each one in foil for under five dollars."})
    ep = {"comp": "Beats", "chip": "YU-GI-OH! · JOEY'S ACES", "tag": f"PRICES {today:%b} {today.day}".upper(),
          "source": f"TCGplayer market prices via TCGCSV · {day}", "cashVol": 0.3,
          "credit": f"TCGplayer market prices via TCGCSV ({day}), a guide, not advice",
          "scenes": scenes, "voice": voice, "sfx": SFX,
          "export": {"series": "Holos Under $5", "date": today.isoformat(), "title": "Joey's Anime Aces Under $5", "stem": STEM},
          "data": {"picked": [c for _, c, _ in got], "prices_date": today.isoformat()}}
    lines = "\n".join(f"✨ {c['name']} ({c['number']}, {c['rarity']}, {c['sub'] or 'any'}): ${c['price']:.2f}. {a[7]}." for a, c, _ in got)
    txt = f"""YouTube title: Joey's Anime Aces in Foil, All Under $5 (Yu-Gi-Oh!)

{", ".join(a[1] for a, _, _ in got[:3])}: the cards that made Joey Wheeler, in foil for under $5 each.

{lines}

Prices are for the exact printing listed (edition in brackets). TCGplayer market prices via TCGCSV on {day}; they change daily, so this is a guide, not buying advice.

#yugioh #joeywheeler #redeyesblackdragon{" #flameswordsman" if flame else ""} #yugiohtcg
"""
    return ep, txt


def main(out):
    import run                       # weekly/run.py: the same voice -> other speeds -> text-only steps as every weekly reel
    from pathlib import Path
    ep = save(*episode(picks(), run.now_ny().date()))
    mp4 = os.path.join(IDEAS, "out", STEM + ".mp4")
    ok, voiced, _ = run.render_and_check(IDEAS, ep, mp4, "am_michael", ["check.py", ep, mp4])
    if not ok:
        sys.exit("the reel did not pass the checks")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mp4, out)
    print(json.dumps({"ok": True, "voiced": voiced}))


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
