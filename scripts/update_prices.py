"""Refreshes deck/cards.json from TCGCSV (https://tcgcsv.com): card facts and the cheapest price.
Also refreshes the deck rules from the official site (added 2026-12-06, so the builder never goes stale):
the banned / restricted / banned-pair list, "any number of this card" cards, Leader deck-building limits,
and each card's Block number (Standard rotation: from April 2026 Block 1 is out, from April 2027 Block 2...).

No card text or pictures are stored. The old file (and the old rules) are kept if anything looks wrong.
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


OFFICIAL = "https://en.onepiece-cardgame.com"
BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/120 Safari/537.36"}


def official(path):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(OFFICIAL + path, headers=BROWSER), timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except OSError:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


def restrictions():
    """The official banned / restricted / banned-pair list as it stands now."""
    page = official("/news/restriction.html")
    effective = re.search(r"Banned/Restricted Cards effective from ([A-Z][a-z]+ \d{1,2}, \d{4})", page)
    start = page.index("Cards with Active Restrictions")
    end = page.find("js-setGallery", start)
    part = page[start:end if end > 0 else None]
    out = {"ban": [], "restricted": [], "pairs": [], "effective": effective.group(1) if effective else ""}
    for head, body in re.findall(r"<h4>(.*?)</h4>(.*?)(?=<h4>|$)", part, re.S):
        nums = lambda t: list(dict.fromkeys(re.findall(r"freewords=([A-Z]+\d*-\d{3})", t)))
        if re.search(r"pair", head, re.I):
            for ul in re.findall(r"<ul>(.*?)</ul>", body, re.S):
                n = nums(ul)
                out["pairs"] += [[n[0], b] for b in n[1:]]
        elif re.search(r"restricted", head, re.I):
            out["restricted"] = nums(body)
        elif re.search(r"banned", head, re.I):
            out["ban"] = nums(body)
    if not out["ban"] and not out["pairs"]:
        raise ValueError("the official list looked empty")
    return out


def official_cards():
    """Block number, kind and effect text for every official English card number."""
    series = list(dict.fromkeys(re.findall(r'<option value="(\d{6})"', official("/cardlist/"))))
    cards = {}
    for v in series:
        page = official("/cardlist/?series=" + v)
        time.sleep(0.3)
        for no, body in re.findall(r'<dl class="modalCol" id="([A-Z]+\d*-\d{3})(?:_p\d+)?">(.*?)</dl>', page, re.S):
            kind = re.search(r"<span>[^<]*</span> \| <span>[^<]*</span> \| <span>([^<]*)</span>", body)
            text = re.search(r'<div class="text"><h3>Effect</h3>(.*?)</div>', body, re.S)
            block = re.search(r"Block<br[^>]*> icon</h3>\s*([^<\s]*)", body)
            b = (block.group(1) if block else "").strip()
            rank = 99 if b.upper() == "X" else int(b) if b.isdigit() else None
            c = cards.setdefault(no, {"kind": kind.group(1) if kind else "", "block": None,
                                      "text": html.unescape(re.sub(r"<[^>]+>", " ", text.group(1))).strip() if text else ""})
            if rank is not None and (c["block"] is None or rank > c["block"]):
                c["block"] = rank  # a reprint with a newer block keeps the card number legal
    if len(cards) < 2500:
        raise ValueError("only %d official cards found" % len(cards))
    return cards


def deck_rules(old):
    """Everything the builder needs to check a deck. On any problem the old rules are kept."""
    try:
        rules = restrictions()
        cards = official_cards()
        rules["any"] = sorted(n for n, c in cards.items() if re.search(r"any number of this card", c["text"], re.I))
        lead = {}
        for n, c in cards.items():
            if c["kind"] != "LEADER" or "rules of this game" not in c["text"]:
                continue
            cost = re.search(r"cannot include (Events|Characters|Stages|cards) with a cost of (\d+) or more", c["text"])
            only = re.search(r"can only include \{([^}]+)\} type cards", c["text"])
            if cost:
                lead[n] = {"kind": {"Events": "E", "Characters": "C", "Stages": "S"}.get(cost.group(1)), "cost": int(cost.group(2))}
            elif only:
                lead[n] = {"type": only.group(1)}
        rules["lead"] = lead
        now = datetime.now()
        rules["minBlock"] = (now.year if now.month >= 4 else now.year - 1) - 2024  # April 2026: Block 2 and newer
        rules["blocks"] = {n: c["block"] for n, c in cards.items()}
        print("Deck rules: %d banned, %d pairs, %d restricted, Standard = Block %d+." % (
            len(rules["ban"]), len(rules["pairs"]), len(rules["restricted"]), rules["minBlock"]))
        return rules
    except Exception as error:
        print("Deck rules: kept the old ones (%s)." % error)
        return old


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
    rules = deck_rules(old[0].get("rules"))
    blocks = (rules or {}).pop("blocks", None) or {c[0]: (c[13] if len(c) > 13 else None) for c in old[1:]}
    cards = [c + [blocks.get(c[0])] for c in cards]  # 14th field: Block number (99 = X), None = not on the official list yet
    head = {"updated": updated}
    if rules:
        head["rules"] = rules
    with open(OUT + ".tmp", "w", encoding="utf-8") as h:
        h.write("[" + json.dumps(head) + ",\n"
                + ",\n".join(json.dumps(c, ensure_ascii=False, separators=(",", ":")) for c in cards) + "]")
    os.replace(OUT + ".tmp", OUT)
    print("Updated %d cards to %s." % (len(cards), updated))


if __name__ == "__main__":
    main()
