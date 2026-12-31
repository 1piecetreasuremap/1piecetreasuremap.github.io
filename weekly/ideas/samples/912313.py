"""Sample of approved idea 912313 (2026-12-31): "Price jump first". One Yu-Gi-Oh! card per reel: the new price next to the old one
first, then a rewind to the day it moved, then what our own numbers show about it: did the other printings of the card move too.

    python3 ideas/samples/912313.py <out.mp4>      (run from weekly/ by weekly/idea_sample.py on GitHub)

Prices: TCGplayer market prices via TCGCSV, today's read live, the days before from our own daily price file (git history of
data/ygo_market.json). It never says WHY people bought: it only shows what the numbers show. Same guards as the Market Watch:
no thin listings, nothing over 4x. The new price must have been there the day before too, so a one-day blip never gets a reel.
Pictures: the artwork must match TCGplayer's scan of that exact printing (samples/912242.py picture), else the next card is taken."""
import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse

WEEKLY = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IDEAS = os.path.join(WEEKLY, "ideas")
SITE = os.path.dirname(WEEKLY)
sys.path.insert(0, WEEKLY)
_spec = importlib.util.spec_from_file_location("joey_sample", os.path.join(IDEAS, "samples", "912242.py"))
joey = importlib.util.module_from_spec(_spec)   # its price words, TCGCSV reader and exact-picture check
_spec.loader.exec_module(joey)
series, tcg, read, plain, w = joey.series, joey.tcg, joey.read, joey.plain, joey.w

STEM, NAME = "idea-912313-price-jump", "Price Jump"
REPO = "https://github.com/1piecetreasuremap/1piecetreasuremap.github.io.git"
GOLD, RED, BLUE, GREEN = "#ffd23f", "#ff3b3b", "#2a8cff", "#19d36b"
EDITION = {"Unlimited": "", "Normal": "", "1st Edition": "e", "Limited": "l"}   # as scripts/market_watch.py
LOW, HIGH, RISE, MAX_RATIO, THIN = 8.0, 150.0, 1.25, 4.0, 5.0
RARITIES = "Common|Rare|Super Rare|Ultra Rare|Secret Rare|Ultimate Rare|Ghost Rare|Starlight Rare|Gold Rare|Collector's Rare|Platinum Secret Rare|Prismatic Secret Rare|Quarter Century Secret Rare|Parallel Rare|Starfoil Rare|Mosaic Rare|Shatterfoil Rare".split("|")


def history(days=9):
    """{date: {key: price}} of the last days, from our own daily price file."""
    d = tempfile.mkdtemp()
    git = lambda *a: subprocess.run(["git", "-C", d, *a], check=True, capture_output=True, text=True, timeout=300).stdout
    git("init", "-q")
    git("remote", "add", "origin", REPO)
    git("config", "remote.origin.promisor", "true")
    git("config", "remote.origin.partialclonefilter", "blob:none")
    git("fetch", "-q", "--filter=blob:none", f"--shallow-since={days} days ago", "origin", "main")
    out = {}
    for sha in git("log", "--format=%H", "FETCH_HEAD", "--", "data/ygo_market.json").split():
        try:
            f = json.loads(git("show", sha + ":data/ygo_market.json"))
        except (subprocess.CalledProcessError, ValueError):
            continue
        out.setdefault(f["updated"][:10], f["prices"])   # newest save of a day wins
    shutil.rmtree(d, ignore_errors=True)
    return out


def live():
    """Today's prices, read like the Market Watch does: (date, {key: price}, {product: group})."""
    import urllib.request
    stamp = urllib.request.urlopen(urllib.request.Request("https://tcgcsv.com/last-updated.txt", headers=series.UA), timeout=60).read().decode().strip()
    prices, group = {}, {}
    for g in tcg("/groups"):
        for p in read(f"https://tcgcsv.com/tcgplayer/2/{g['groupId']}/prices")["results"]:
            m = p.get("marketPrice") or 0
            if m >= 1 and not (p.get("midPrice") and p["midPrice"] > THIN * m):
                prices["%d%s" % (p["productId"], EDITION.get(p["subTypeName"], "x" + p["subTypeName"][:1].lower()))] = m
            group[p["productId"]] = g["groupId"]
        time.sleep(0.05)
    for key in [k for k in prices if k.isdigit() and k + "e" in prices]:
        del prices[key]
    return stamp[:10], prices, group


def pid(key):
    return int(re.match(r"\d+", key).group())


def jumps(hist, now):
    """[(ratio, key, first day, last day)], biggest first: up at least 25 % in about a week, and the new price held overnight."""
    days = sorted(hist)
    today = days[-1]
    want = (dt.date.fromisoformat(today) - dt.timedelta(days=7)).isoformat()
    first = max([d for d in days if d <= want] or days[:1])
    if (dt.date.fromisoformat(today) - dt.date.fromisoformat(first)).days < 5 or len(days) < 5:
        sys.exit("not enough days of prices")
    out = []
    for k, v in now.items():
        a, y = hist[first].get(k), hist[days[-2]].get(k)
        if a and y and a >= 3 and LOW <= v <= HIGH and RISE <= v / a <= MAX_RATIO and abs(v / y - 1) <= 0.10 and re.fullmatch(r"\d+[el]?", k):
            out.append((v / a, k, first, today))
    return sorted(out, reverse=True)


def product(p, g):
    x = next((x for x in tcg(f"/{g}/products") if x["productId"] == p), None)
    if not x:
        return None
    ed = {e["name"]: e["value"] for e in x.get("extendedData", [])}
    if not ed.get("Number") or ed.get("Rarity") not in RARITIES or re.search(r"oversized|misprint|error", x["name"], re.I):
        return None
    return {"name": re.sub(r"\s*\(.*", "", x["name"]).strip(), "number": ed["Number"], "rarity": ed["Rarity"], "pid": p}


def used():
    """Cards that already had this reel (labels in the reel queue)."""
    try:
        with open(os.path.join(SITE, "data", "scheduled_reels.json"), encoding="utf-8") as h:
            return [plain(i.get("label", "")) for i in json.load(h) if i.get("label", "").startswith(NAME + ":")]
    except (OSError, ValueError):
        return []


def others(card, c, hist, now, group, first):
    """The other printings of the same card, with today's price and the price of the first day."""
    codes = {s["set_code"].split("-")[0].upper() for s in card.get("card_sets", [])}
    sets = {plain(s["set_name"]) for s in card.get("card_sets", [])}
    out = []
    for g in tcg("/groups"):
        if (g.get("abbreviation") or "").upper() not in codes and plain(g["name"]) not in sets:
            continue
        for x in tcg(f"/{g['groupId']}/products"):
            p = product(x["productId"], g["groupId"])
            if not p or plain(p["name"]) != plain(card["name"]):
                continue
            for s in ("", "e", "l"):
                k = f"{p['pid']}{s}"
                if k != c["key"] and k in now and hist[first].get(k):
                    out.append(dict(p, key=k, price=now[k], before=hist[first][k]))
    return sorted(out, key=lambda o: o["price"])


def pick(hist, now, group):
    done = used()
    for ratio, key, first, today in jumps(hist, now)[:40]:
        c = product(pid(key), group.get(pid(key)))
        if not c or any(d.endswith(plain(c["name"])) for d in done):
            continue
        try:
            card = read("https://db.ygoprodeck.com/api/v7/cardinfo.php?" + urllib.parse.urlencode({"name": c["name"]}))["data"][0]
        except Exception:
            print("no exact card:", c["name"])
            continue
        c.update(key=key, price=now[key], before=hist[first][key], first=first, today=today, name=card["name"],
                 edition={"e": "1st Edition", "l": "Limited"}.get(key[-1], ""))
        pic = joey.picture(card, c)
        rest = others(card, c, hist, now, group, first)
        print(f"{c['name']} {c['number']} {c['before']} -> {c['price']}, {len(rest)} other printings, picture {'ok' if pic else 'NOT sure'}")
        if not pic or len(rest) < 2:
            continue
        cheap = next(((o, p2) for o in rest[:4] if o["price"] < c["price"] for p2 in [joey.picture(card, o)] if p2), None)
        return c, pic, rest, cheap
    sys.exit("no price jump we can show for sure today")


def pct_words(n):
    return w(n) if n < 100 else " ".join(x for x in (w(n // 100) + " hundred", w(n % 100) if n % 100 else "") if x)


def say(p):
    d = int(p)
    if d < 100:
        return joey.say_price(p)
    c = round((p - d) * 100)
    return pct_words(d) + " dollars" + (f" and {w(c)} cents" if c else "")


def nice(d):
    d = dt.date.fromisoformat(d)
    return f"{d:%b} {d.day}"


def episode(c, pic, rest, cheap, hist):
    today, day = dt.date.fromisoformat(c["today"]), nice(c["today"])
    pct = round((c["price"] / c["before"] - 1) * 100)
    line = [(d, hist[d].get(c["key"])) for d in sorted(hist) if c["first"] <= d <= c["today"]]
    line = [(d, p) for d, p in line if p]
    steps = [(line[i][1] - line[i - 1][1], i) for i in range(1, len(line))]
    big, at = max(steps)
    share = big / (c["price"] - c["before"])
    keep = sorted({0, at - 1, at, len(line) - 1})
    rows = [{"big": f"{nice(line[i][0])} · ${line[i][1]:.2f}", "small": "the day it moved" if i == at else "today" if i == len(line) - 1 else "a week ago" if i == 0 else "the day before",
             "color": GREEN if i == at else GOLD if i == len(line) - 1 else "#ffffff"} for i in keep]
    move = dt.date.fromisoformat(line[at][0])
    up = [o for o in rest if o["price"] >= o["before"] * 1.10]
    n = len(rest)
    if not up:
        why, why_say = "ONLY THIS PRINTING", f"The other {pct_words(n)} printings we track did not rise with it. So it is this printing that moved, not the whole card."
    elif len(up) * 2 >= n:
        why, why_say = "THE WHOLE CARD MOVED", f"{pct_words(len(up)).capitalize()} of the other {pct_words(n)} printings went up too. So the card itself is moving, not one printing."
    else:
        why, why_say = "MOSTLY THIS PRINTING", f"{pct_words(len(up)).capitalize()} of the other {pct_words(n)} printings went up too. The rest did not."
    name, spoken = c["name"], re.sub(r"[-/:]", " ", c["name"])
    chips = [{"t": c["rarity"], "c": GOLD}, {"t": c["number"], "c": "#fff"}] + ([{"t": c["edition"], "c": "#fff"}] if c["edition"] else [])
    foot = f"TCGplayer market prices via TCGCSV · {day}, {today.year} · a guide, not advice"
    extra = 0 if cheap else 45
    scenes = [
        {"id": "jump", "type": "card", "bg": pic["art"], "color": GREEN, "card": pic, "label": name, "chips": chips,
         "thenNow": {"then": {"v": c["before"], "date": nice(c["first"])}, "now": {"v": c["price"], "date": day}, "pct": pct, "tier": "mid"}, "min": 180 + extra},
        {"id": "back", "type": "recap", "bg": pic["art"], "color": GREEN, "title": "REWIND", "rows": rows, "note": foot, "min": 190 + extra},
        {"id": "why", "type": "recap", "bg": pic["art"], "color": BLUE, "title": why, "rows": [
            {"img": pic["img"], "big": f"This printing +{pct}%", "small": f"{c['number']} · {c['rarity']}", "color": GREEN},
            {"big": f"{len(up)} of {n} others up", "small": "up 10% or more in the same week", "color": GOLD},
            {"big": f"{n - len(up)} of {n} not up", "small": "flat, down, or under 10%", "color": "#ffffff"}], "note": foot, "min": 210 + extra}]
    voice = [
        {"scene": "jump", "say": f"{say(c['before']).capitalize()} to {say(c['price'])}, in one week.", "show": f"${c['before']:.2f} to ${c['price']:.2f}, in one week."},
        {"scene": "jump", "say": f"{spoken}, up {pct_words(pct)} percent.", "show": f"{name}, up {pct}%.", "need": [spoken.lower()]},
        {"scene": "back", "say": f"Rewind. The jump came on {move:%A}" + (", all in one day." if share >= 0.9 else ", the biggest step of the week.")},
        {"scene": "why", "say": why_say}]
    if cheap:
        o, p2 = cheap
        scenes.append({"id": "cheap", "type": "card", "bg": p2["art"], "color": BLUE, "card": p2, "label": "SAME CARD", "chips": [{"t": o["rarity"], "c": GOLD}, {"t": o["number"], "c": "#fff"}],
                       "price": {"v": o["price"], "date": day.upper(), "tier": "small", "label": "MARKET"}, "min": 150})
        voice += [{"scene": "cheap", "say": "Another printing of the same card is at", "show": "Another printing of the same card is at"},
                  {"scene": "cheap", "say": say(o["price"]).capitalize() + ".", "show": f"${o['price']:.2f}.", "cue": "price"}]
    scenes.append({"id": "end", "type": "recap", "bg": pic["art"], "color": GOLD, "title": "ONE WEEK", "rows": [
        {"img": pic["img"], "big": f"${c['before']:.2f} → ${c['price']:.2f}", "small": f"{name} · {c['number']}", "color": GREEN},
        {"big": f"Moved on {move:%b} {move.day}", "small": why.capitalize(), "color": GOLD}]
        + ([{"img": cheap[1]["img"], "big": f"Another printing: ${cheap[0]['price']:.2f}", "small": f"{cheap[0]['number']} · {cheap[0]['rarity']}", "color": BLUE}] if cheap else []), "note": foot, "min": 170 + extra})
    voice.append({"scene": "end", "say": "One card, one week, and the price held overnight."})
    ep = {"comp": "Beats", "chip": "YU-GI-OH! · PRICE JUMP", "tag": f"PRICES {day}".upper(), "source": f"TCGplayer market prices via TCGCSV · {day}, {today.year}",
          "cashVol": 0.3, "credit": foot, "scenes": scenes, "voice": voice, "sfx": series.SFX,
          "export": {"series": NAME, "date": today.isoformat(), "title": name, "stem": STEM}, "data": {"picked": c, "others": rest, "prices_date": c["today"]}}
    title = f"{name}: ${c['before']:.2f} to ${c['price']:.2f} in One Week"
    cheap_line = f"\nAnother printing ({cheap[0]['number']}, {cheap[0]['rarity']}) is at ${cheap[0]['price']:.2f}." if cheap else ""
    txt = f"""YouTube title: {title if len(title) <= 95 else name[:60] + ': Price Jump of the Week'}

{name} went from ${c['before']:.2f} to ${c['price']:.2f} in one week 📈

{c['number']} · {c['rarity']}{' · ' + c['edition'] if c['edition'] else ''}: +{pct}%, with the big step on {move:%b} {move.day}.
{len(up)} of the other {n} printings we track went up 10% or more in the same week.{cheap_line}

TCGplayer market prices via TCGCSV, {nice(c['first'])} to {day}, {today.year}. Prices change daily, so this is a guide, not buying advice.

#yugioh #yugiohtcg #yugiohcards #tcgprices
"""
    return ep, txt


def make():
    hist = history()
    date, now, group = live()
    if len(now) < 5000:
        sys.exit("the price list looked too short")
    hist[date] = now
    c, pic, rest, cheap = pick(hist, now, group)
    return c, episode(c, pic, rest, cheap, hist)


def main(out):
    import run
    from pathlib import Path
    ep = series.save(*make()[1])
    mp4 = os.path.join(IDEAS, "out", STEM + ".mp4")
    ok, voiced, _ = run.render_and_check(IDEAS, ep, mp4, "am_michael", ["check.py", ep, mp4])
    if not ok:
        sys.exit("the reel did not pass the checks")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mp4, out)
    print(json.dumps({"ok": True, "voiced": voiced}))


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
