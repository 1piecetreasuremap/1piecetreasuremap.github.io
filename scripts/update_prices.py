"""Refreshes deck/cards.json from TCGCSV (https://tcgcsv.com): card facts and the cheapest price.

No card text or pictures are stored. The old file is kept if anything looks wrong.
"""
import html
import json
import os
import re
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime

BASE = "https://tcgcsv.com/tcgplayer/68"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "deck", "cards.json")
AGENT = {"User-Agent": "TreasureMapDeckBuilder/1.0"}


def get(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r:
                return r.read().decode("utf-8")
        except OSError:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


def results(path):
    time.sleep(0.2)
    return json.loads(get(BASE + path))["results"]


def vote(values):
    values = [v for v in values if v not in (None, "")]
    return Counter(values).most_common(1)[0][0] if values else None


def number(value):
    m = re.match(r"\d+", value or "")
    return int(m.group()) if m else None


def build():
    by = defaultdict(list)
    for group in results("/groups"):
        price = defaultdict(list)
        for p in results("/%d/prices" % group["groupId"]):
            if p["marketPrice"]:
                price[p["productId"]].append(p["marketPrice"])
        for p in results("/%d/products" % group["groupId"]):
            e = {x["name"]: str(x["value"]) for x in p["extendedData"]}
            if not re.fullmatch(r"[A-Z]+\d*-\d{3}", e.get("Number", "")) or not e.get("CardType"):
                continue
            if re.search(r"oversize|jumbo|\bcase\b", p["name"], re.I):
                continue
            by[e["Number"]].append((p, e, min(price[p["productId"]], default=None)))
    cards = []
    for no, prints in by.items():
        field = lambda k: vote([e.get(k) for _, e, _ in prints])
        name = vote([re.sub(r"\s+-\s+[A-Z]+\d*-\d{3}.*$", "", re.sub(r"\s*[\(\[].*$", "", html.unescape(p["name"]))).strip()
                     for p, _, _ in prints])
        priced = sorted([(c, p["productId"]) for p, _, c in prints if c])
        pid = priced[0][1] if priced else prints[0][0]["productId"]
        cards.append([no, name, field("CardType")[0], (field("Color") or "").split(";") if field("Color") else [],
                      number(field("Cost")), number(field("Power")), number(field("Counterplus")), number(field("Life")),
                      field("Rarity") or "", (field("Subtypes") or "").replace(";", " / "), field("Attribute") or "",
                      priced[0][0] if priced else None, pid])
    return sorted(cards, key=lambda c: c[0])


def main():
    stamp = datetime.fromisoformat(get("https://tcgcsv.com/last-updated.txt").strip().replace("+0000", "+00:00"))
    updated = "%s %d, %d" % (stamp.strftime("%B"), stamp.day, stamp.year)
    with open(OUT, encoding="utf-8") as h:
        old = json.load(h)
    if old[0]["updated"] == updated and "--force" not in sys.argv:
        print("Prices are already from %s." % updated)
        return
    cards = build()
    unpriced = sum(c[11] is None for c in cards)
    if len(cards) < (len(old) - 1) * 0.97 or unpriced > len(cards) * 0.1:
        sys.exit("The new list looks wrong (%d cards, %d without a price), so the old one was kept." % (len(cards), unpriced))
    with open(OUT + ".tmp", "w", encoding="utf-8") as h:
        h.write("[" + json.dumps({"updated": updated}) + ",\n"
                + ",\n".join(json.dumps(c, ensure_ascii=False, separators=(",", ":")) for c in cards) + "]")
    os.replace(OUT + ".tmp", OUT)
    print("Updated %d cards to %s." % (len(cards), updated))


if __name__ == "__main__":
    main()
