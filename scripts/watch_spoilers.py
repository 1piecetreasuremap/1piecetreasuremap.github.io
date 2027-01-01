#!/usr/bin/env python3
"""Treasure Map's spoiler scanner: newly revealed cards from sets that are not out yet.

  baseline  remember every card revealed so far, post nothing
  check     find new reveals and queue them for Instagram + Threads (preview unless --yes)
  sample    draw sample pictures into a folder, post nothing

Sources (free, matched by card number, never by name):
  One Piece: the official product pages of products not released yet. Each revealed card is shown
             there as <number>.webp with alt "Card image of <number> <name>".
             Plus OPlay's spoiler page (oplaytcg.com/en/spoilers): every revealed card with name, rarity and
             date. Its picture is used only when OPlay marks it "official"; placeholder pictures never post,
             those cards wait (not remembered) until a real picture shows up on either site.
  Yu-Gi-Oh! (first): Konami's official Japanese product pages (yugioh-card.com/japan/products/<code>/), the clean
             official card pictures everyone else posts (owner, 2026-12-17: "why are people able to get clean pictures").
             Picture file images/<set><nnn><style>.jpg = printing <SET>-JP<nnn>; "-of" = Overframe. English name from
             Yugipedia's page for that printing number (bot user agent; Claude tabs never browse Yugipedia). No name yet:
             the card waits (not remembered) and is checked again next run. Catches reprints and new versions too.
  Yu-Gi-Oh!: YGOPRODeck's free card database, cards whose TCG or OCG release date is still ahead
             (TCG only once an English set is listed). Named by card, never by a printing number.

Always on (LIVE, owner 2026-12-11): new reveals post by themselves. One carousel per set per run (10 cards at most), and at most
MAX_POSTS_PER_DAY spoiler posts a day, so a big reveal drip-feeds instead of flooding the feed.
"""
import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import bot

STATE = os.path.join(bot.DATA, "spoilers.json")
OP_SITE = "https://en.onepiece-cardgame.com"
OP_IMG = re.compile(r'<img[^>]*>')
OP_SRC = re.compile(r'src="([^"]*/((?:OP|ST|EB|PRB|P)\d{2}-\d{3})(_p\d+)?\.webp)"')
OP_ALT = re.compile(r'alt="([^"]*)"')
TCGCSV = "https://tcgcsv.com/tcgplayer/68"
OPLAY = "https://oplaytcg.com/en/spoilers"  # the owner's simulator site (owner, 2026-12-11); robots.txt allows "*" here, not /api/
OPLAY_UA = {"User-Agent": "TreasureMapSpoilerScanner/1.0 (fan community bot, reads /en/spoilers about every 20 minutes)"}
YGO_API = "https://db.ygoprodeck.com/api/v7/cardinfo.php?misc=yes&startdate=%s&enddate=2099-12-31&dateregion=%s"
KONAMI = "https://www.yugioh-card.com/japan/products/"
KONAMI_IMG = re.compile(r'src="images/(\d*[a-z]+\d*?)(\d{3})([a-z]*(?:-[a-z]+)*)\.jpg(\?[^"]*)?"')  # 27pp001.jpg, mvb1003-of.jpg?v=1217 (2026-12-18)
# The ?v=... part is KEPT in the picture link: without it Konami's server sends the old placeholder (a card back).
# That is how Mahad MVB1-JP003 posted as a card back on 2026-12-18. looks_like_back() is the second guard.
BACKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "weekly", "assets", "backs")
BACK_FILES = {"ygo": ("ygo.jpg", "ygo-konami-placeholder.jpg"), "op": ("op-leader.jpg", "op-main.jpg", "op-don.jpg")}
BACK_LIMIT = 35  # tested 2026-12-18: card backs score under 9, real card fronts 86 and up
KONAMI_SKIP_DAYS = -1  # post every reveal until its release day passes (owner, 2026-12-18: "i want everything to be posted")
YUGIPEDIA = "https://yugipedia.com/api.php?action=query&redirects=1&format=json&titles="
BOT_UA = {"User-Agent": "TreasureMapSpoilerScanner/1.0 (fan community bot, looks up card names about every 20 minutes)"}
YGO_IMG = re.compile(r"https://images\.ygoprodeck\.com/images/cards/\d+\.jpg\Z")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"}
HOLD = False  # owner, 2026-12-11: "u do the posting ... automatic like other functionalities" (True = spoiler posts wait)
LIVE = True  # owner, 2026-12-11: "i want the scan to be alway on" (posts go out by themselves)
MAX_SLIDES = 10          # Instagram's carousel limit
MAX_POSTS_PER_RUN = 2
# New cards of one set go out together, then the set tracker right behind them (owner, 2026-12-22: Raise Moon went card,
# tracker, card, and the right tracker 4 hours later). The bot looks every 10 min: a look with nothing new = post.
MORE_MINUTES = 8         # a set whose newest card is younger than this waits for the next look
TEXT_MINUTES = 20        # a ready card waits this long for a card of its set whose English text is being made (owner, 2026-12-24; 90 -> 20 on 2026-12-27: "do 20 minutes")
MOST_MINUTES = 30        # never longer than this after the set's first waiting card
LIST_MINUTES = 60        # the tracker waits this long for the set list to show every card just posted
MAX_POSTS_PER_DAY = 6    # leaves room under Instagram's daily limit for Market Watch, reels and pulls
MAX_NEW_AT_ONCE = 150    # more than this at once probably means a source changed: wait for a look
OP_CREDIT = ""
YGO_CREDIT = ""
OP_TAGS = "#onepiecetcg #onepiececardgame #optcg #tcg"
YGO_TAGS = "#yugioh #yugiohtcg #yugiohocg #ygo #tcg"


def ny_today():
    now = _now()
    return (now - timedelta(hours=5)).date()  # New York (close enough for a date)


def fetch(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as error:
        raise bot.BotError("Could not read %s: %s" % (url.split("/")[2], error))


def clean(text, limit=90):
    """Page text is untrusted: plain characters only, no markdown, mentions or links."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"[`*_~|<>@#\\]|https?://\S*", "", text)
    return re.sub(r"\s+", " ", text).strip()[:limit]


# ---------- sources ----------

def op_cards():
    """Cards shown on the official pages of One Piece products that are not out yet."""
    import watch_products
    today, cards = ny_today(), []
    products = watch_products.collect()
    for product in products:
        try:
            day = datetime.strptime(product["date"], "%B %d, %Y").date()
        except ValueError:
            continue
        if day < today:
            continue
        time.sleep(1.5)
        page = fetch(product["link"])
        for tag in OP_IMG.findall(page):
            src = OP_SRC.search(tag)
            if not src:
                continue
            src, number, par = src.groups()
            alt = clean(html.unescape((OP_ALT.search(tag) or [None, ""])[1]))
            if alt.startswith("Card image of "):
                name, art = clean(re.sub(r"^Card image of\s*" + re.escape(number) + r"\s*", "", alt)), ""
            else:  # leaders are shown as "Normal Version" / "Alt-Art Version" with no name
                name, art = "", alt if "version" in alt.lower() else ""
            cards.append({"game": "op", "key": "op|" + number + (par or ""), "number": number, "name": name,
                          "parallel": bool(par), "art": art, "img": OP_SITE + src if src.startswith("/") else src,
                          "set": clean(product["title"]), "date": product["date"]})
    try:
        oplay_merge(cards, products, today)
    except Exception as error:  # OPlay is extra: the official pages still work without it
        print("Spoilers: OPlay not read (%s)." % error)
    base = {c["number"]: c for c in cards if not c["parallel"] and c["name"]}
    for c in cards:  # alt arts share their normal version's name
        if c["parallel"] and not c["name"] and c["number"] in base:
            c["name"], c["rarity"] = base[c["number"]]["name"], c.get("rarity") or base[c["number"]].get("rarity", "")
    unnamed = [c for c in cards if not c["name"]]
    if unnamed:
        names = tcgplayer_names()
        for c in unnamed:
            c["name"] = names.get(c["number"]) or c["number"]
    return cards


def oplay_items(page):
    """The card list inside OPlay's spoiler page (the data the page itself shows)."""
    text = page.replace('\\"', '"').replace("\\\\", "\\")
    start = text.find('"initialCards":{"items":[')
    if start < 0:
        raise bot.BotError("OPlay's spoiler page looks different")
    i = start + len('"initialCards":{"items":')
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "[":
            depth += 1
        elif text[j] == "]":
            depth -= 1
            if not depth:
                return json.loads(text[i:j + 1])
    raise bot.BotError("OPlay's spoiler page looks different")


def oplay_merge(cards, products, today):
    """Names, rarities and extra revealed cards from OPlay, matched by card number."""
    request = urllib.request.Request(OPLAY, headers=OPLAY_UA)
    with urllib.request.urlopen(request, timeout=30) as r:
        items = oplay_items(r.read().decode("utf-8", "replace"))
    by_key = {c["key"]: c for c in cards}
    titles = {}
    for p in products:
        m = re.search(r"\[([A-Z]+)-?(\d+)\]", p["title"])
        if m:
            titles[m.group(1) + m.group(2)] = (clean(p["title"]), p["date"])
    waiting = 0
    for x in items:
        code = str(x.get("code", ""))
        if not re.fullmatch(r"(?:OP|ST|EB|PRB|P)\d{2}-\d{3}(?:_p\d+)?", code):
            continue
        name, rarity = clean(str(x.get("name") or "")), clean(str(x.get("rarity") or ""), 6)
        try:
            day = datetime.strptime(str(x.get("releaseDate") or ""), "%Y-%m-%d").date()
        except ValueError:
            day = None
        if day and day < today:
            continue
        known = by_key.get("op|" + code)
        if known:  # the official page has the picture; OPlay adds the name and rarity
            known["name"] = known["name"] or name
            known["rarity"] = known.get("rarity") or rarity
            continue
        img = str(x.get("image") or "")
        if x.get("imageStatus") != "official" or not re.match(r"https://cards\.oplaytcg\.com/[\w/.-]+\.webp(\?v=\d+)?\Z", img):
            waiting += 1  # placeholder picture: not posted, not remembered, checked again next run
            continue
        setcode = str(x.get("setCode") or code[:4])
        title, date = titles.get(setcode, (setcode, day.strftime("%B %-d, %Y") if day else ""))
        number, par = code.split("_")[0], "_" in code
        card = {"game": "op", "key": "op|" + code, "number": number, "name": name, "rarity": rarity,
                "parallel": par, "art": "", "img": img,
                "set": title, "date": date or (day.strftime("%B %-d, %Y") if day else "")}
        cards.append(card)
        by_key[card["key"]] = card
    if waiting:
        print("Spoilers: %d OPlay card(s) still have a placeholder picture, waiting." % waiting)


def tcgplayer_names():
    """Card number -> name from TCGplayer's listings of sets not out yet (free, via TCGCSV)."""
    names = {}
    try:
        groups = json.loads(fetch(TCGCSV + "/groups"))["results"]
        ahead = [g for g in groups if g.get("publishedOn", "")[:10] >= ny_today().isoformat()]
        for g in ahead[:12]:
            for p in json.loads(fetch("%s/%d/products" % (TCGCSV, g["groupId"])))["results"]:
                ed = {e["name"]: e["value"] for e in p.get("extendedData", [])}
                if ed.get("Number") and not re.search(r"\(|Parallel|Alternate", p["name"]):
                    names.setdefault(ed["Number"], clean(p["name"]))
    except Exception as error:  # names are a nice-to-have: the card number is always shown
        print("Spoilers: TCGplayer names not read (%s)." % type(error).__name__)
    return names
    return cards


def konami_date(text):
    """2026年12月19日(土) -> December 19, 2026 (a day); 2027年3月下旬 -> Late March 2027 (no day)."""
    m = re.match(r"(\d{4})年(\d{1,2})月(\d{1,2})日", text)
    if m:
        d = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date()
        return d, d.strftime("%B %-d, %Y")
    m = re.match(r"(\d{4})年(\d{1,2})月(上旬|中旬|下旬)?", text)
    if m:
        part = {"上旬": "Early ", "中旬": "Mid ", "下旬": "Late "}.get(m.group(3) or "", "")
        return None, part + datetime(int(m.group(1)), int(m.group(2)), 1).strftime("%B %Y")
    return None, ""


def yugipedia_names(numbers):
    """Printing number (PASO-JP027) -> English card name, from Yugipedia's redirect for that number."""
    names = {}
    numbers = sorted(numbers)
    for i in range(0, len(numbers), 40):
        part = numbers[i:i + 40]
        request = urllib.request.Request(YUGIPEDIA + urllib.parse.quote("|".join(part)), headers=BOT_UA)
        with urllib.request.urlopen(request, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        for x in (data.get("query") or {}).get("redirects") or []:
            name = clean(str(x.get("to", "")))
            if x.get("from") in part and name and not re.search(r"\(|-JP\d|^List of|Set Card", name):
                names[x["from"]] = name
        time.sleep(1)
    return names


_KONAMI_SETS = {}  # "RC05" -> (product title, release date), filled by konami_cards()
PLACEHOLDER_SETS = {"", "Yu-Gi-Oh! OCG (Japan)", "Yu-Gi-Oh! TCG"}
CODE = re.compile(r"\b([A-Z0-9]{2,6}-JP\d{3});\s*([^;\n]+)")


def no_set(card):
    """The card has no real set name (a stand-in or a bare printing code)."""
    s = card.get("set") or ""
    return card.get("game") == "ygo" and (s in PLACEHOLDER_SETS or s == (card.get("number") or card.get("code") or "").split("-")[0])


def find_sets(cards):
    """Owner, 2026-12-27: "if there is a card or there is a release that it doesn't mention the set, I want the card's code
    ... checked, and then you will search for the card code and you will figure out which set it belongs to". The printing
    code comes from the card itself, the set lists (by name), or the card's Yugipedia page (asked once a day); the set's
    name and date come from our set lists, Konami's product pages, or that page. The code also stops repeats (2026-12-27:
    3 Pride and Soul cards posted Dec 23-24 came again from YGOPRODeck, which gives no printing number)."""
    data = load_sets()
    by_prefix, by_name = {}, {}
    for page, s in data.get("sets", {}).items():
        for n, nm in s.get("numbers", {}).items():
            by_prefix.setdefault(n.split("-")[0], (page, s.get("date", "")))
            if nm:
                by_name.setdefault(_squash(nm), n)
    for k, v in _KONAMI_SETS.items():
        by_prefix.setdefault(k, v)
    cache = data.setdefault("codes", {})  # card name -> {"code", "set"} from its Yugipedia page, or {"asked": day}
    today = ny_today().isoformat()
    for c in cards:
        if c.get("game") == "ygo" and not c.get("code"):
            code = (c.get("number") if "-JP" in (c.get("number") or "") else "") or by_name.get(_squash(c["name"])) or cache.get(c["name"], {}).get("code")
            if code:
                c["code"] = code
    ask = sorted({c["name"] for c in cards if no_set(c) and not c.get("code") and not c.get("no_name") and cache.get(c["name"], {}).get("asked") != today})
    if ask:
        got = wiki_pages(ask)
        for name in ask:
            rows = CODE.findall(wiki_block(got.get(name, ""), "jp_sets")) if got.get(name) else []
            rows = [r for r in rows if r[0].split("-")[0] in by_prefix] or rows[-1:]  # an upcoming set first, else the newest printing
            cache[name] = {"code": rows[0][0], "set": clean(rows[0][1], 60)} if rows else {"asked": today}
        save_sets(data)
    for c in cards:
        if not no_set(c):
            continue
        code = c.get("code") or cache.get(c["name"], {}).get("code")
        if not code:
            continue
        c["code"] = code
        page, date = by_prefix.get(code.split("-")[0], (cache.get(c["name"], {}).get("set", ""), ""))
        if page:
            c["set"], c["date"] = page, c.get("date") or date


def konami_cards():
    """Cards shown on Konami's official Japanese product pages of products not out yet (first, clean pictures)."""
    today, cards = ny_today(), []
    page = fetch(KONAMI)
    products = []
    for m in re.finditer(r"p\[\d+\]=\{(.*?)\};", page):
        d = dict((k, v) for k, v in re.findall(r'"([\w-]+)":"([^"]*)"', m.group(1)))
        if d.get("detail") != "page" or not re.fullmatch(r"[a-z0-9]+", d.get("url", "")):
            continue
        day, date = konami_date(d.get("release-date", ""))
        if day and day <= today + timedelta(days=KONAMI_SKIP_DAYS):
            continue
        if not day and not date:
            continue
        products.append((d["url"], clean(d.get("title", ""), 60), date))
        _KONAMI_SETS[d["url"].upper()] = (clean(d.get("title", ""), 60), date)
    if not products and "p[0]=" not in page:
        raise bot.BotError("Konami's product list looks different")
    for code, title, date in products:
        time.sleep(1.5)
        html_page = fetch(KONAMI + code + "/")
        seen_here = set()
        for prefix, nnn, style, query in KONAMI_IMG.findall(html_page):
            if prefix != code.lstrip("0123456789") and prefix != code:
                continue  # pictures of other products on the page
            number = "%s-JP%s" % (code.upper(), nnn)
            key = "konami|%s%s" % (number, style)
            if key in seen_here:
                continue
            seen_here.add(key)
            cards.append({"game": "ygo", "key": key, "number": number, "name": "", "rarity": "",
                          "art": "Overframe" if style.endswith("-of") else "",
                          "img": "%s%s/images/%s%s%s.jpg%s" % (KONAMI, code, prefix, nnn, style, html.unescape(query)),
                          "region": "OCG", "set": title, "date": date})
    if cards:
        names = yugipedia_names({c["number"] for c in cards})
        for c in cards:
            c["name"] = names.get(c["number"], "")
            if not c["name"]:  # owner, 2026-12-27: no waiting for a fan site's English name, Claude translates the card picture
                c["name"], c["no_name"] = c["number"], True
        waiting = sum(1 for c in cards if c.get("no_name"))
        if waiting:
            print("Spoilers: %d Konami card(s) have no English name yet, sent to the translator." % waiting)
    return cards


def ygo_cards():
    """Cards in YGOPRODeck whose TCG or OCG release is still ahead."""
    start = (ny_today() + timedelta(days=1)).isoformat()
    cards = {}
    for region in ("tcg", "ocg"):
        try:
            data = json.loads(fetch(YGO_API % (start, region)))
        except ValueError:
            raise bot.BotError("YGOPRODeck answered with something that is not a card list.")
        rows = data.get("data", []) if isinstance(data, dict) else []
        for c in rows:
            img = (c.get("card_images") or [{}])[0].get("image_url", "")
            if not YGO_IMG.match(img or ""):
                continue
            misc = (c.get("misc_info") or [{}])[0]
            sets = [s for s in c.get("card_sets") or [] if s.get("set_code")]
            tcg = region == "tcg"
            if tcg and not sets:  # a TCG date but no English set yet: the picture is the Japanese card
                continue
            date = misc.get("tcg_date" if tcg else "ocg_date") or ""
            try:
                date = datetime.strptime(date, "%Y-%m-%d").strftime("%B %-d, %Y")
            except ValueError:
                pass
            key = "ygo|%s" % c["id"]
            if key in cards:
                continue
            first = sets[0] if (tcg and sets) else {}
            sheet = _ygopro_sheet(c)
            cards[key] = {"sheet": sheet} if sheet else {}
            cards[key].update({"game": "ygo", "key": key, "name": clean(c.get("name", "")), "img": img,
                          # the picture is the database's render of the card, not that set's printing,
                          # so no printing number or rarity is claimed (exact-pictures rule)
                          "number": "", "rarity": "",
                          "region": "TCG" if tcg else "OCG",
                          "set": clean(first.get("set_name", ""), 60) if first else ("Yu-Gi-Oh! TCG" if tcg else "Yu-Gi-Oh! OCG (Japan)"),
                          "date": date})
    return [c for c in cards.values() if c["name"]]


def _ygopro_sheet(c):
    """Card sheet text from YGOPRODeck (owner, 2026-12-21: every new card gets the card sheet)."""
    kind, race = c.get("type", ""), c.get("race", "")
    text = (c.get("desc") or "").strip()
    if c.get("pend_desc"):
        text = "Pendulum Effect: %s\n\n%s" % (c["pend_desc"].strip(), (c.get("monster_desc") or text).strip())
    if not text:
        return None
    if kind.endswith(("Spell Card", "Trap Card")):
        return {"line": "%s %s" % (race or "Normal", kind), "stats": "", "text": text}
    star = ("Link-%s" % c["linkval"]) if c.get("linkval") else ("Rank %s" % c["level"]) if "XYZ" in kind and c.get("level") \
        else ("Level %s" % c["level"]) if c.get("level") else ""
    kinds = kind.replace(" Monster", "").replace("Normal", "").strip()
    types = "/".join(x for x in [race] + [k for k in kinds.split() if k] if x)
    line = " · ".join(x for x in (star, c.get("attribute", "").title(), types) if x)
    stats = ("ATK %s" % c["atk"] + ("  /  DEF %s" % c["def"] if c.get("def") is not None and not c.get("linkval") else "")) if c.get("atk") is not None else ""
    return {"line": line, "stats": stats, "text": text}


# ---------- Yugipedia set lists (added 2026-12-20) ----------
# The fullest list of what is revealed for an upcoming Japanese set, with the set's own official card picture (exact
# printing) and the English text. Added after the scanner missed ~14 Pride and Soul reveals and Ka Diabound
# (Rarity Collection: Climax Scene Edition, no Konami page yet): "again there was new release and spoiler but u posted nothing".
# Read by the bot only; never ask Yugipedia for thumbnails (iiurlwidth answered 403), full files are fine.

WIKI = YUGIPEDIA.split("?")[0]
SETS = os.path.join(bot.DATA, "set_tracker.json")
TRACKER_GAP_HOURS = 4  # Yugipedia lists fill in card by card: one tracker per set at most every 4 hours
SET_ROW = re.compile(r"^([A-Z0-9]+-JP\d{3}); ([^;\n]*);([^\n]*)$", re.M)
JAPANESE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")


def wiki(**params):
    params.setdefault("format", "json")
    request = urllib.request.Request(WIKI + "?" + urllib.parse.urlencode(params), headers=BOT_UA)
    with urllib.request.urlopen(request, timeout=30) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def wiki_pages(titles):
    """{asked title: page source}, 40 pages a call, redirects followed."""
    out, titles = {}, list(titles)
    for i in range(0, len(titles), 40):
        q = wiki(action="query", prop="revisions", rvprop="content", rvslots="main", redirects=1,
                 titles="|".join(titles[i:i + 40])).get("query", {})
        back = {}
        for kind in ("normalized", "redirects"):
            for r in q.get(kind, []):
                back[r["to"]] = back.get(r["from"], r["from"])
        for p in q.get("pages", {}).values():
            text = ((p.get("revisions") or [{}])[0].get("slots", {}).get("main", {}) or {}).get("*")
            if text is not None:
                out[back.get(p["title"], p["title"])] = text
        time.sleep(1)
    return out


def wiki_field(text, name):
    m = re.search(r"^\|\s*%s\s*=[ \t]*(.*)$" % re.escape(name), text, re.M)
    return m.group(1).strip() if m else ""


def wiki_block(text, name):
    """A field that may run over several lines (| image = \n1; A.png\n2; B.png)."""
    m = re.search(r"^\|\s*%s\s*=(.*?)(?=^\||^\}\}|\Z)" % re.escape(name), text, re.M | re.S)
    return m.group(1).strip() if m else ""


def wiki_plain(text):
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text.replace("'''", "").replace("''", "")).strip()


def load_sets():
    try:
        with open(SETS, encoding="utf-8") as h:
            return json.load(h)
    except (FileNotFoundError, ValueError):
        return {}


def save_sets(data):
    with open(SETS + ".tmp", "w", encoding="utf-8") as h:
        json.dump(data, h, indent=1, ensure_ascii=False)
    os.replace(SETS + ".tmp", SETS)


def _squash(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _sheet(text):
    """Type line, stats and English text for the card sheet, from the card's Yugipedia page."""
    get = lambda f: wiki_field(text, f)
    kind = get("card_type")
    if kind in ("Spell", "Trap"):
        line, stats = "%s %s Card" % (get("property") or "Normal", kind), ""
    else:
        star = ("Level %s" % get("level")) if get("level") else ("Rank %s" % get("rank")) if get("rank") else \
               ("Link-%s" % len([a for a in get("link_arrows").split(",") if a.strip()])) if get("link_arrows") else ""
        line = " · ".join(x for x in (star, get("attribute"), get("types")) if x)
        stats = "ATK %s" % get("atk") + ("  /  DEF %s" % get("def") if get("def") else "") if get("atk") else ""
    lore = wiki_plain(wiki_block(text, "text") or wiki_block(text, "lore"))
    pend = wiki_plain(get("pendulum_effect"))
    if pend:
        lore = "Pendulum Effect: %s\n\n%s" % (pend, lore)
    return {"line": wiki_plain(line), "stats": stats, "text": lore}


def _wiki_pics(names, prefix):
    """({card name: (picture file, text)}, {"File:...": picture link}) from Yugipedia, for this set's own printing."""
    files = {}
    for name, src in wiki_pages(names).items():
        pics = [re.sub(r"^\d+;\s*", "", p).strip() for p in wiki_block(src, "image").split("\n") if p.strip()]
        pic = next((p for p in pics if "-%s-JP" % prefix in p and "-EA" not in p), "")
        files[name] = (pic, _sheet(src))  # text kept even with no picture yet (2026-12-21)
    titles = ["File:" + p for p, _ in files.values() if p]
    urls = {}
    for i in range(0, len(titles), 40):
        q = wiki(action="query", prop="imageinfo", iiprop="url", titles="|".join(titles[i:i + 40])).get("query", {})
        norm = {r["to"]: r["from"] for r in q.get("normalized", [])}
        for p in q.get("pages", {}).values():
            url = (p.get("imageinfo") or [{}])[0].get("url")
            if url:
                urls[norm.get(p["title"], p["title"])] = url
        time.sleep(1)
    return files, urls


def _gone(url):
    """True only when the site says this picture no longer exists (a slow or busy site is not "gone")."""
    try:
        urllib.request.urlopen(urllib.request.Request(url, headers=BOT_UA), timeout=20).close()
    except urllib.error.HTTPError as error:
        return error.code in (404, 410)
    except OSError:
        pass
    return False


def renew_pictures(t):
    """Yugipedia renames pictures when a card gets its official name, and the saved link dies (2026-12-23: 9 dead links
    held the Pride and Soul tracker for hours). Looks those cards up again; True when a link was renewed. A card with no
    new picture keeps its old link, so the tracker waits instead of going out without it."""
    dead = {c["name"]: n for n, c in t["cards"].items() if _gone(c["img"])}
    if not dead:
        return False
    files, urls = _wiki_pics(sorted(dead), t["prefix"])
    data, done = load_sets(), 0
    for name, n in dead.items():
        url = urls.get("File:" + files.get(name, ("",))[0]) or _KONAMI_PICS.get(n)
        if url and url != t["cards"][n]["img"]:
            t["cards"][n]["img"] = data["cards"]["%s|%s" % (t["prefix"], name)]["img"] = url
            done += 1
    save_sets(data)
    print("Tracker: %d of %d dead picture links renewed (%s)." % (done, len(dead), t["page"]))
    return done > 0


def setlist_cards():
    """Every card revealed so far in Konami's Japanese products that are not out yet, from Yugipedia's set lists."""
    today, data = ny_today(), load_sets()
    data.setdefault("pages", {})
    data.setdefault("cards", {})
    data["sets"] = {}
    cards = []
    for m in re.finditer(r"p\[\d+\]=\{(.*?)\};", fetch(KONAMI)):
        d = dict(re.findall(r'"([\w-]+)":"([^"]*)"', m.group(1)))
        title = clean(d.get("title", ""), 80)
        day, date = konami_date(d.get("release-date", ""))
        if not title or JAPANESE.search(title) or not date:
            continue
        if day and day < today:
            continue
        if not day:  # "Late March 2027": skip months already over
            try:
                month = datetime.strptime(" ".join(date.split()[-2:]), "%B %Y").date()
            except ValueError:
                continue
            if (month.year, month.month) < (today.year, today.month):
                continue
        known = data["pages"].get(title)
        if not known or (not known.get("page") and known.get("day") != today.isoformat()):
            hits = wiki(action="query", list="search", srsearch=title, srlimit=5).get("query", {}).get("search", [])
            page = next((h["title"] for h in hits if _squash(h["title"]) == _squash(title)), "")
            data["pages"][title] = known = {"page": page, "day": today.isoformat()}
        page = known.get("page")
        if not page:
            continue
        text = wiki_pages(["Set Card Lists:%s (OCG-JP)" % page]).get("Set Card Lists:%s (OCG-JP)" % page, "")
        rows = {}
        for number, name, rest in SET_ROW.findall(text):
            if number not in rows or (name.strip() and not rows[number]):
                rows[number] = name.strip()
        if not rows:
            continue
        data["sets"][page] = {"date": date, "numbers": rows}
        prefix = next(iter(rows)).split("-")[0]
        need = sorted({n for n in rows.values() if n and not data["cards"].get("%s|%s" % (prefix, n), {}).get("img")})
        if need:
            files, urls = _wiki_pics(need, prefix)
            for name, (pic, sheet) in files.items():
                if sheet["text"]:
                    data["cards"]["%s|%s" % (prefix, name)] = dict(sheet, img=urls.get("File:" + pic, "") if pic else "")
        for number, name in rows.items():
            info = data["cards"].get("%s|%s" % (prefix, name)) if name else None
            if info and not info.get("img") and _KONAMI_PICS.get(number):
                # Konami's official picture of this exact printing, until Yugipedia has one (2026-12-21: the
                # tracker missed the Climax Scene reveals that were only on Konami's page)
                info["img"] = _KONAMI_PICS[number]
            if info and info.get("img"):
                cards.append({"game": "ygo", "key": "set|" + number, "number": number, "name": name, "rarity": "",
                              "img": info["img"], "region": "OCG", "set": page, "date": date, "tracker": page,
                              "sheet": {k: info[k] for k in ("line", "stats", "text")}})
    save_sets(data)
    return cards


def remember_own(cards):
    """Keeps the name, text and picture of every card we posted, so its set tracker never waits for the public set list to
    fill in its name (2026-12-31: Hifumi Norito was posted, its tracker sat waiting because the list still had an empty line)."""
    data = load_sets()
    own = data.setdefault("own", {})
    before = json.dumps(own)
    for c in cards:
        n = c.get("number") or ""
        if c.get("game") != "ygo" or "-JP" not in n or n in own or c.get("art") or not c.get("sheet") or not c.get("img") or looks_like_back(c):
            continue
        c = in_english(c)
        own[n] = dict({k: c["sheet"].get(k, "") for k in ("line", "stats", "text")}, name=c["name"], day=ny_today().isoformat(),
                      **({"file": c["file"]} if c.get("file") else {"img": c["img"]}))
    old = (ny_today() - timedelta(days=180)).isoformat()
    for n in [n for n, c in own.items() if c["day"] < old]:
        own.pop(n)
    if json.dumps(own) != before:
        save_sets(data)


def fill_own(data):
    """Puts our own posted cards where a set list has no name or no picture yet. The list's own name always wins."""
    for s in data.get("sets", {}).values():
        rows = s["numbers"]
        for n, c in data.get("own", {}).items():
            if n not in rows:
                continue
            if not rows[n]:
                if c["name"].lower() in {v.lower() for m, v in rows.items() if v and m != n}:
                    continue  # another printing of a card already on the list
                rows[n] = c["name"]
            info = data.setdefault("cards", {}).setdefault("%s|%s" % (n.split("-")[0], rows[n]), {k: c[k] for k in ("line", "stats", "text")})
            if not info.get("img"):
                img = "file://" + os.path.abspath(os.path.join(CUTS, c["file"])) if c.get("file") else c["img"]
                if not c.get("file") or os.path.exists(os.path.join(CUTS, c["file"])):
                    info["img"] = img


def _now():
    return datetime.now(timezone.utc)


def _age(stamp):
    """Minutes since a saved time (a very long time when there is none)."""
    try:
        return (_now() - datetime.fromisoformat(stamp or "")).total_seconds() / 60
    except ValueError:
        return 10 ** 6


def _set_of(card):
    """One key per set, whatever the source calls it: the printing number's first part."""
    return (card["game"], card["number"].split("-")[0] if "-" in (card.get("number") or "") else card.get("set", ""))


def in_english(card):
    """The card with an English name only: Claude's translated name first, else the name without its Japanese part, else its number
    (owner, 2026-12-24: "You could have just translated the way it is and just posted it without any delay")."""
    import op_lists
    import reel_check
    name = card["name"]
    if reel_check.FOREIGN.search(name) or card.get("no_name"):
        key = ("ygo:" if card.get("game") == "ygo" else "") + card.get("number", "")
        name = reel_check.english(op_lists._read(op_lists.DONE, {}).get(key, {}).get("name") or name)
        if reel_check.FOREIGN.search(name):
            name = reel_check.english(card["name"])
        if reel_check.FOREIGN.search(name):
            name = card.get("number") or name
    sheet = {k: v.replace("\u25b3", "") if isinstance(v, str) else v for k, v in (card.get("sheet") or {}).items()}
    return dict(card, name=name, **({"sheet": sheet} if sheet else {}))


def text_coming(pending, ready):
    """Sets with a ready card AND a card found with it whose English text is still being made: they go out as one post
    (2026-12-24: two cards found at 8:10 AM went out an hour apart). Never longer than TEXT_MINUTES."""
    young = {_set_of(c) for c in pending if not c.get("sheet") and not c.get("quiet") and _age(c.get("since")) < TEXT_MINUTES}
    old = {_set_of(c) for c in ready if _age(c.get("since")) >= TEXT_MINUTES}
    return young - old


def holding(ready):
    """Sets that wait for the next look, because more of their cards may be on the way."""
    ages = {}
    for c in ready:
        ages.setdefault(_set_of(c), []).append(_age(c.get("since")))
    return {k for k, a in ages.items() if min(a) < MORE_MINUTES and max(a) < MOST_MINUTES}


def tracker_due(new_keys, hold=()):
    """Sets whose list of revealed cards changed since their last tracker (and that last one is 4+ hours old)."""
    data, out = load_sets(), []
    now = _now()
    for page, s in data.get("sets", {}).items():
        prefix = next(iter(s["numbers"])).split("-")[0]
        if prefix in hold:
            continue  # cards first, then the tracker
        shown = sorted(n for n, name in s["numbers"].items() if name and data.get("cards", {}).get("%s|%s" % (prefix, name), {}).get("img"))
        follow = data.get("follow", {}).get(prefix)  # its cards were just posted: the tracker comes right behind them
        if follow and _age(follow["at"]) < LIST_MINUTES and not set(follow["numbers"]) & set(s["numbers"]) <= set(shown):
            continue  # the set list is a moment behind: never a tracker without a card just posted
        t = data.setdefault("trackers", {}).get(page)
        if t is None:
            fresh = [n for n in shown if "set|" + n in new_keys]
            if not fresh:
                continue
        else:
            if set(shown) <= set(t.get("known", [])):
                continue
            last = datetime.fromisoformat(t.get("posted", "2000-01-01T00:00:00+00:00"))
            if not follow and (now - last).total_seconds() < TRACKER_GAP_HOURS * 3600:
                continue
            fresh = [n for n in shown if n not in t.get("known", [])]
        cards = {n: dict(data["cards"]["%s|%s" % (prefix, s["numbers"][n])], name=s["numbers"][n]) for n in shown}
        out.append({"page": page, "date": s["date"], "numbers": sorted(s["numbers"]), "cards": cards, "fresh": fresh, "prefix": prefix, "follow": bool(follow)})
    return sorted(out, key=lambda t: not t["follow"])


def tracker_caption(t):
    total, shown = len(t["numbers"]), len(t["cards"])
    names = [t["cards"][n]["name"] for n in t["fresh"]]
    new = ""
    if names:
        new = "New cards:\n" + "\n".join("• %s (%s)" % (t["cards"][n]["name"], n) for n in t["fresh"][:8]) \
              + ("\n+ %d more" % (len(names) - 8) if len(names) > 8 else "") + "\n\n"
    return ("🗺️ %s set tracker: %d of %d cards revealed, %d still hidden.\n\n%s📅 Japan release: %s\n\n"
            "%s\n\n%s" % (
                t["page"], shown, total, total - shown, new, t["date"], YGO_CREDIT, YGO_TAGS))


def post_trackers(new_keys, room=1, hold=(), posted=()):
    """room: picture posts this run may still make (a bot run has 10 minutes in all); at most one tracker a run.
    hold: sets with cards still waiting to post. posted: the numbers of the cards posted this run."""
    import render
    import social
    data = load_sets()
    fill_own(data)
    follow = {k: v for k, v in data.get("follow", {}).items() if _age(v["at"]) < 24 * 60}
    listed = {next(iter(s["numbers"])).split("-")[0] for s in data.get("sets", {}).values()}
    for n in (n for n in posted if n.split("-")[0] in listed):  # a set without a tracker has nothing to follow
        f = follow.setdefault(n.split("-")[0], {"at": "", "numbers": []})
        f["at"], f["numbers"] = _now().isoformat(timespec="seconds"), sorted(set(f["numbers"]) | {n})
    for page, s in data.get("sets", {}).items():  # nothing to follow up when the tracker already shows them
        k = next(iter(s["numbers"])).split("-")[0]
        if k in follow and set(follow[k]["numbers"]) <= set(data.get("trackers", {}).get(page, {}).get("known", [])):
            follow.pop(k)
    data["follow"] = follow  # new reveals wait here until their set's first tracker is out (a run may have no room)
    data["waiting_new"] = sorted(set(data.get("waiting_new", [])) | {k for k in new_keys if k.startswith("set|")})
    # 2026-12-28: a second printing (e.g. serialized RC05-JP002 Ka Diabound) has no name on the set list, so the tracker could
    # never show it and the wait never ended. Drop such a key when its translated name is already a card on that set's list.
    try:
        import op_lists
        names = op_lists._read(op_lists.DONE, {})
    except Exception:
        names = {}
    by_prefix = {next(iter(s["numbers"])).split("-")[0]: s["numbers"] for s in data.get("sets", {}).values() if s.get("numbers")}
    keep = []
    for k in data["waiting_new"]:
        n = k[4:]
        listed = by_prefix.get(n.split("-")[0], {})
        alias = (names.get("ygo:" + n, {}).get("name") or "").strip().lower()
        if n in listed and not listed[n] and alias and alias in {v.lower() for m, v in listed.items() if v and m != n}:
            print("Tracker: %s is another printing of %s, already on the tracker." % (n, alias))
            continue
        keep.append(k)
    data["waiting_new"] = keep
    if not keep:
        data.pop("waiting_since", None)
    if data["waiting_new"] and not data.get("waiting_since"):  # the watchdog alerts if a tracker waits 6+ hours
        data["waiting_since"] = _now().isoformat(timespec="seconds")
    save_sets(data)
    new_keys = set(data["waiting_new"])
    for t in tracker_due(new_keys, hold)[:max(0, min(1, room))]:
        try:
            pages = render.tracker_pages(t)
            try:
                paths = social._add("tracker", tracker_caption(t), lambda p: _photo(pages, p), count=len(pages))
            except RuntimeError as error:
                if "did not load" not in str(error) or not renew_pictures(t):
                    raise
                pages = render.tracker_pages(t)
                paths = social._add("tracker", tracker_caption(t), lambda p: _photo(pages, p), count=len(pages))
        except Exception as error:
            print("Tracker: %s could not be made (%s), will try again." % (t["page"], error))
            continue
        if paths is None:
            continue
        data = load_sets()
        data.setdefault("trackers", {})[t["page"]] = {"known": sorted(t["cards"]), "posted": _now().isoformat(timespec="seconds")}
        data["waiting_new"] = [k for k in data.get("waiting_new", []) if k[4:] not in t["cards"]]
        data.get("follow", {}).pop(t["prefix"], None)
        if not data["waiting_new"]:
            data.pop("waiting_since", None)
        save_sets(data)
        if not paths:  # same tracker already queued or live: remembered above, no 2nd Discord post
            continue
        state = load()
        state.setdefault("discord_todo", []).append({"game": "ygo", "text": ("🗺️ **%s set tracker** · %d of %d revealed" % (t["page"], len(t["cards"]), len(t["numbers"])))[:1900],
                                                     "images": [os.path.relpath(p, os.path.join(bot.DATA, "..")) for p in paths]})
        save(state)
        print("Tracker: queued %s (%d of %d revealed, %d new)." % (t["page"], len(t["cards"]), len(t["numbers"]), len(t["fresh"])))


_KONAMI_PICS = {}  # printing number -> Konami's official picture, filled by scan()

# ---------- YGOrganization (added 2026-12-21, speed job) ----------
# Fan pages posted OCG reveals ~10 hours before us (owner: "Why are we late?"). YGOrganization posts every reveal (card picture +
# printing number) within minutes; it is the first place the English-speaking fans see them. We take the card picture, number
# and name only: the English text on our card sheet is our own (Claude translates it from the Japanese card), never theirs.
# robots.txt allows normal readers on articles (it blocks /api/ only). The Cloudflare timer peeks at the feed every minute.
YGORG_FEED = "https://ygorganization.com/feed/"
YGORG_NUM = re.compile(r"\b([A-Z0-9]{2,6}-(?:JP|EN|SC|KR|AE)\d{3})\b")
YGORG_READER = 3  # raise it when _ygorg_article changes: every article still in the feed is read again


def ygorg_cards():
    """New Yu-Gi-Oh! cards from YGOrganization's articles of the last 3 days (not Rush Duel). First run: only remembered."""
    data = load_sets()
    cache = data.setdefault("ygorg", {})  # article link -> its cards (an article is read once)
    first = not data.get("ygorg_base")
    if data.get("ygorg_reader") != YGORG_READER:
        cache.clear()
        data["ygorg_reader"] = YGORG_READER
    feed = fetch(YGORG_FEED)
    cutoff = _now() - timedelta(days=3)
    cards = []
    sets = {}  # printing prefix -> (set name, Japan release date) from the set lists
    for page, info in data.get("sets", {}).items():
        if info.get("numbers"):
            sets[next(iter(info["numbers"])).split("-")[0]] = (page, info.get("date", ""))
    for item in re.findall(r"<item>(.*?)</item>", feed, re.S):
        title = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", (re.search(r"<title>(.*?)</title>", item, re.S) or [None, ""])[1]))
        cats = " ".join(re.findall(r"<category>(.*?)</category>", item))
        link = (re.search(r"<link>(.*?)</link>", item) or [None, ""])[1].strip()
        try:
            from email.utils import parsedate_to_datetime
            when = parsedate_to_datetime((re.search(r"<pubDate>(.*?)</pubDate>", item) or [None, ""])[1].strip())
        except (ValueError, TypeError):
            continue
        if when < cutoff or not link or "New Cards" not in cats or re.search(r"RUSH|RD/", title + " " + cats, re.I):
            continue
        # an article with no card read yet is looked at again for its first day (pictures and numbers get added later)
        if link not in cache or (not cache[link] and when > _now() - timedelta(days=1)):
            time.sleep(1)
            cache[link] = _ygorg_article(fetch(link))
        code = (re.search(r"\[([A-Z0-9-]+)\]\s*$", title) or [None, ""])[1]
        for c in cache[link]:
            # No Chinese printings (owner, 2026-12-21: "I would avoid this kind of posts" / "Drop it and clean up"): their
            # pictures come from the Chinese Weibo account with a "最新情报 禁止转载" (no reposting) stamp.
            if re.search(r"-(SC|TC)\d", c["number"]):
                continue
            if c.get("file"):  # cut from a picture with several cards ("|cut": seen apart from the time it was skipped)
                c = dict(c, img="file://" + os.path.abspath(os.path.join(CUTS, c["file"])))
            cards.append(dict(c, key="ygorg|" + c["number"] + ("|cut" if c.get("file") else ""), game="ygo", rarity="", region="TCG" if "-EN" in c["number"] else "OCG",
                              set=(sets.get(c["number"].split("-")[0]) if "-JP" in c["number"] else None or (c["number"].split("-")[0] or code, ""))[0]
                              if "-JP" in c["number"] and c["number"].split("-")[0] in sets else (_pack_name(c["number"]) or c["number"].split("-")[0] or code),
                              date=sets[c["number"].split("-")[0]][1] if "-JP" in c["number"] and c["number"].split("-")[0] in sets else "",
                              quiet=first))
    for link in [l for l in cache if l not in feed]:  # forget articles that left the feed
        cache.pop(link)
    keep = {c["file"] for v in cache.values() for c in v if c.get("file")} | {c["file"] for c in load().get("pending", []) if c.get("file")} \
        | {c["file"] for c in data.get("own", {}).values() if c.get("file")}
    for name in os.listdir(CUTS) if os.path.isdir(CUTS) else []:
        if name not in keep:
            os.remove(os.path.join(CUTS, name))
    data["ygorg_base"] = True
    save_sets(data)
    return cards


def _ygorg_article(page):
    """[{number, name, img}] for each card shown in one article: the picture, then a line "<number> <name>" under it.
    The name is bold in some articles and plain in others (2026-12-21: plain ones were missed, so 4 Pride and Soul cards were not read)."""
    body = page.split("post-content", 1)[-1]
    out = []
    for block in body.split("cursor-zoom-in")[1:]:
        tag = re.search(r'<img [^>]*src="(https://cdn\.ygorganization\.com/[^"]+)"[^>]*>', block)
        if not tag:
            continue
        lines = [clean(re.sub(r"<[^>]+>", "", l), 300) for l in re.split(r"<br\s*/?>|</p>|</div>", block[tag.end():])]
        heads = list({YGORG_NUM.match(l).group(1): l for l in lines if YGORG_NUM.match(l)}.values())
        if not heads:
            continue
        if len(heads) > 1:  # one picture, several cards: cut apart (owner, 2026-12-21: "can't you just cut them and post them?")
            group = [dict(zip(("number", "name", "reprint"), _ygorg_head(l))) for l in heads]
            if all(c["name"] for c in group) and not any(re.search(r"-(SC|TC)\d", c["number"]) for c in group):
                out += _cut_cards(group, _ygorg_full(html.unescape(tag.group(1))))
            continue
        size = [re.search(r'\b%s="(\d+)"' % side, tag.group(0)) for side in ("width", "height")]
        if all(size) and not 1.3 <= int(size[1].group(1)) / max(1, int(size[0].group(1))) <= 1.6:
            continue  # not the shape of one card (a screenshot): exact pictures only
        number, name, reprint = _ygorg_head(heads[0])
        if name:
            out.append({"number": number, "name": name, "img": _ygorg_full(html.unescape(tag.group(1))), "reprint": reprint})
    return out


def _ygorg_head(line):
    """(number, English name, is it a reprint) from the line under a picture."""
    number = YGORG_NUM.match(line).group(1)
    rest, n = re.subn(r"\s*[\[(]\s*reprint\s*[\])]", "", line[len(number):], flags=re.I)
    return number, _ygorg_name(rest), bool(n)


CUTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "cut_pics")


def _card_boxes(im, count):
    """The boxes of `count` whole cards standing side by side on a plain background, left to right, or [] when it isn't
    clearly that. The soft shadow around a card is left out."""
    im = im.convert("RGB")
    w, h = im.size
    px = im.load()
    ground = [px[2, y] for y in range(h)]  # the background, row by row (it can fade from top to bottom)

    def off(x, y):
        return sum(abs(a - b) for a, b in zip(px[x, y], ground[y]))

    def runs(marks, least):
        out, start = [], None
        for i, on in enumerate(list(marks) + [False]):
            if on and start is None:
                start = i
            elif not on and start is not None:
                if i - start >= least:
                    out.append((start, i))
                start = None
        return out

    def trim(values):  # steps from the outside in to the card's real edge, past the shadow
        peak, edge = 0, None
        for i, v in enumerate(values):
            if v > 250 and edge is None:
                edge = i
            if edge is not None and v < peak * .6:
                return i  # shadow outside, then the card's thin light edge
            peak = max(peak, v)
        return edge
    ys = range(h // 5, h * 4 // 5, 3)
    boxes = []
    for a, b in runs([sum(off(x, y) > 40 for y in ys) > .1 * len(ys) for x in range(w)], w * .08):
        xs = range(a + (b - a) // 5, b - (b - a) // 5, 3)
        tall = runs([sum(off(x, y) > 40 for x in xs) > .1 * len(xs) for y in range(h)], h * .3)
        if len(tall) != 1:
            return []
        top, bottom = tall[0]
        mid = lambda v: sorted(v)[len(v) // 2]
        col, row = (lambda x: mid([off(x, y) for y in ys])), (lambda y: mid([off(x, y) for x in xs]))
        n = max(4, round((b - a) * .035))
        cut = [trim(v) for v in ([col(a + i) for i in range(n)], [row(top + i) for i in range(n)],
                                 [col(b - 1 - i) for i in range(n)], [row(bottom - 1 - i) for i in range(n)])]
        if None in cut:
            return []
        box = (a + cut[0], top + cut[1], b - cut[2], bottom - cut[3])
        if not 1.40 <= (box[3] - box[1]) / (box[2] - box[0]) <= 1.52:
            return []
        boxes.append(box)
    return boxes if len(boxes) == count else []


def _cut_cards(group, url):
    """Cuts one picture with several cards into one picture per card (data/cut_pics/). The article lists the cards in the
    picture's order; every card that YGOPRODeck knows is also compared with its artwork. Any doubt = no card is used."""
    import io
    from PIL import Image
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "weekly"))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            im = Image.open(io.BytesIO(r.read())).convert("RGB")
        boxes = _card_boxes(im, len(group))
        if not boxes:
            print("Spoilers: %s could not be cut apart safely, waiting for single pictures." % ", ".join(c["number"] for c in group))
            return []
        parts = [im.crop(b) for b in boxes]
        from card_check import fingerprint, distance
        for i, c in enumerate(group):
            try:
                info = json.loads(fetch("https://db.ygoprodeck.com/api/v7/cardinfo.php?misc=yes&name=" + urllib.parse.quote(c["name"])))["data"][0]
            except (bot.BotError, KeyError, IndexError, ValueError):
                continue  # a brand new card: nothing to compare with
            if info.get("misc_info", [{}])[0].get("tcg_date", "9999") <= ny_today().isoformat():
                c["text_from"], c["sheet"] = "en", _ygopro_sheet(info)  # already out in English: the official text
            arts = []
            for ci in info["card_images"]:
                with urllib.request.urlopen(urllib.request.Request(ci["image_url"], headers=UA), timeout=30) as r:
                    arts.append(fingerprint(Image.open(io.BytesIO(r.read()))))
            score = [min(distance(fingerprint(p), a) for a in arts) for p in parts]
            if score.index(min(score)) != i:
                print("Spoilers: the cut picture of %s doesn't match its artwork, waiting for single pictures." % c["number"])
                return []
        os.makedirs(CUTS, exist_ok=True)
        for c, p in zip(group, parts):
            c["file"] = c["number"] + ".jpg"
            p.save(os.path.join(CUTS, c["file"]), quality=97, subsampling=0)
        print("Spoilers: cut one picture into %s." % ", ".join(c["number"] for c in group))
        return group
    except Exception as error:
        print("Spoilers: %s not cut (%s), waiting." % (url.rsplit("/", 1)[-1], type(error).__name__))
        return []


def _pack_name(number):
    """26TP-JP401 -> "Tournament Pack 2026 Vol.4" (these small packs have no set list)."""
    m = re.match(r"(\d\d)(TP|WP)-JP(\d)\d\d$", number)
    return "%s Pack 20%s Vol.%s" % ("Tournament" if m.group(2) == "TP" else "Winner's", m.group(1), m.group(3)) if m else ""


def _ygorg_name(line):
    """The English name: "Amazoness no Hokori (Amazoness Pride)" or "Konton Ougi - Chaos Ultima / Chaos Ultima".
    A last [name] in square brackets is the official English one (2026-12-23: a caption went out with the whole Japanese line, cut off)."""
    line = line.strip(" -:")
    eng = re.search(r"\[([^\[\]]+)\]$", line) or re.search(r"\(([^()]+)\)$", line)
    name = (eng.group(1) if eng else line.rsplit(" / ", 1)[-1]).strip()
    # "光帰なる王選 Zenet Swt Sth": the Japanese name in front goes (2026-12-24: that card was held for it)
    words = name.split()
    while len(words) > 1 and re.search("[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]", words[0]):
        words.pop(0)
    return " ".join(words)[:90]


def _ygorg_full(url):
    """The full picture, not a resized copy ("/cdn-cgi/image/.../x-204x300.png" -> "/x.png")."""
    url = re.sub(r"/cdn-cgi/image/[^/]+/", "/", url)
    big = re.sub(r"-\d+x\d+(\.\w+)$", r"\1", url)
    if big != url:
        try:
            with urllib.request.urlopen(urllib.request.Request(big, headers=UA), timeout=30) as r:
                if r.headers.get("Content-Type", "").startswith("image/"):
                    return big
        except (urllib.error.URLError, OSError):
            pass
    return url


def add_texts(cards):
    """English name, type and effect for the card sheet of every Yu-Gi-Oh! card from any source (owner, 2026-12-21:
    "that should be a default thing. I didn't need to specify each and every source"). From the set lists first, else
    the card's own Yugipedia page (bot only), asked at most once a day per card while it has no text."""
    if not cards:
        return
    data = load_sets()
    known = {}
    for key, info in data.get("cards", {}).items():
        if info.get("text"):
            known[key.split("|", 1)[1].lower()] = info
    texts = data.setdefault("texts", {})
    today = ny_today().isoformat()
    ask = sorted({c["name"] for c in cards if not c.get("no_name") and c["name"].lower() not in known
                  and not texts.get(c["name"], {}).get("text") and texts.get(c["name"], {}).get("asked") != today})
    for i in range(0, len(ask), 40):
        got = wiki_pages(ask[i:i + 40])
        for name in ask[i:i + 40]:
            sheet = _sheet(got[name]) if got.get(name) else {"text": ""}
            texts[name] = sheet if sheet["text"] else {"asked": today}
        time.sleep(1)
    save_sets(data)
    import op_lists
    done = op_lists._read(op_lists.DONE, {})
    todo = op_lists._read(op_lists.TODO, [])
    have = {t.get("number") for t in todo}
    stamp = _now().isoformat(timespec="seconds")
    for c in cards:
        info = {} if c.get("no_name") else (known.get(c["name"].lower()) or texts.get(c["name"], {}))
        if not info.get("text"):
            info = done.get("ygo:" + c.get("number", ""), {})  # Claude's own translation from the card picture
            if info.get("text"):
                c["text_from"] = "translated"
        if info.get("text"):
            c["sheet"] = {k: info.get(k, "") for k in ("line", "stats", "text")}
        elif c.get("number") and c.get("img") and not c.get("quiet") and "ygo:" + c["number"] not in have:
            todo.append({"number": "ygo:" + c["number"], "game": "ygo", "kind": "YGO CARD", "name": c["name"], "image": c["img"], "since": stamp})
            have.add("ygo:" + c["number"])
    _todo_pictures(todo)
    if todo != op_lists._read(op_lists.TODO, []):
        with open(op_lists.TODO, "w", encoding="utf-8") as h:
            json.dump(todo, h, ensure_ascii=False, indent=1)


PICS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "translate_pics")


def _todo_pictures(todo):
    """The cloud translator can't download pictures from outside sites (its network policy denied
    cdn.ygorganization.com, 2026-12-21; owner: "Go ahead"). So the bot saves each Yu-Gi-Oh! todo picture in the repo
    (data/translate_pics/, committed with data/) and the item's "file" points to it. Pictures of finished items go."""
    os.makedirs(PICS, exist_ok=True)
    keep = set()
    for t in todo:
        if t.get("kind") != "YGO CARD" or not t.get("image"):
            continue
        name = re.sub(r"[^A-Za-z0-9_-]+", "_", t["number"]) + ".jpg"
        keep.add(name)
        path = os.path.join(PICS, name)
        if not os.path.exists(path):
            try:
                with urllib.request.urlopen(urllib.request.Request(t["image"], headers=BOT_UA), timeout=30) as r:
                    data = r.read()
                if len(data) > 5000:
                    with open(path, "wb") as h:
                        h.write(data)
            except Exception as error:
                print("Translate picture not saved yet (%s): %s" % (t["number"], type(error).__name__))
        if os.path.exists(path):
            t["file"] = "data/translate_pics/" + name
    for name in os.listdir(PICS):
        if name not in keep:
            os.remove(os.path.join(PICS, name))


def _photo(pages, paths):
    import render
    paths = paths if isinstance(paths, list) else [paths]
    if not render.render(pages, paths):
        raise RuntimeError("the picture tool is missing")


def scan():
    """Every card revealed so far, by source. A source that fails is left out, never guessed."""
    found, problems = [], []
    _KONAMI_PICS.clear()
    import op_lists  # Bandai's official card lists, Japanese + English (2026-12-21)
    for name, source in (("One Piece", op_cards), ("Bandai lists", op_lists.scan), ("YGOrganization", ygorg_cards), ("Konami", konami_cards), ("Yu-Gi-Oh!", ygo_cards),
                         ("Sets", setlist_cards)):
        try:
            got = source()
        except Exception as error:  # one game never blocks the other
            problems.append("%s: %s" % (name, error))
            continue
        found += got
        if name == "YGOrganization":
            for c in got:
                _KONAMI_PICS.setdefault(c["number"], c["img"])
        if name == "Konami":
            for c in sorted(got, key=lambda c: bool(c.get("art")), reverse=True):  # the normal version wins (over YGOrganization too)
                _KONAMI_PICS[c["number"]] = c["img"]
    try:
        add_texts([c for c in found if c["game"] == "ygo" and not c.get("sheet")])
    except Exception as error:
        problems.append("Texts: %s" % error)
    try:  # owner, 2026-12-27: no stand-in set name; the printing code also stops repeats
        find_sets([c for c in found if c["game"] == "ygo"])
    except Exception as error:
        problems.append("Set codes: %s" % error)
    try:  # every run, even with no new cards: waiting Yu-Gi-Oh! todo items get their repo picture copy
        import op_lists
        todo = op_lists._read(op_lists.TODO, [])
        before = json.dumps(todo)
        _todo_pictures(todo)
        if json.dumps(todo) != before:
            with open(op_lists.TODO, "w", encoding="utf-8") as h:
                json.dump(todo, h, ensure_ascii=False, indent=1)
    except Exception as error:
        problems.append("Translate pictures: %s" % error)
    try:  # One Piece card sheets: English list text, else Japanese text + Claude's translation
        op_lists.attach([c for c in found if c["game"] == "op"])
    except Exception as error:
        problems.append("OP texts: %s" % error)
    official = {c["name"].lower() for c in found if c["key"].startswith("konami|")}
    for c in found:  # the same card in YGOPRODeck: Konami's official picture wins
        if c["key"].startswith("ygo|") and c["name"].lower() in official:
            c["dupe"] = True
    listed = {c["name"].lower() for c in found if c["key"].startswith("set|")}
    for c in found:  # the set list has the exact printing's picture and the English text: it wins over both
        if (c["key"].startswith("ygo|") or (c["key"].startswith("konami|") and not c.get("art"))) and c["name"].lower() in listed:
            c["dupe"] = True
    return found, problems


# ---------- state ----------

def load():
    try:
        with open(STATE, encoding="utf-8") as h:
            return json.load(h)
    except FileNotFoundError:
        return {}
    except ValueError:
        raise bot.BotError("The spoiler scanner's saved list is damaged.")


def save(state):
    with open(STATE + ".tmp", "w", encoding="utf-8") as h:
        json.dump(state, h, indent=1, ensure_ascii=False)
    os.replace(STATE + ".tmp", STATE)


def mark_checked(ok=()):
    """ok: the scanners that worked this run (products, yugioh, spoilers); the watchdog alerts when one goes quiet."""
    state = load()
    stamp = _now().isoformat(timespec="seconds")
    state["checked"] = stamp
    for name in ok:
        state.setdefault("ok", {})[name] = stamp
    save(state)


def minutes_since_check():
    try:
        last = datetime.fromisoformat(load().get("checked", ""))
    except (ValueError, bot.BotError):
        return 10 ** 6
    return (_now() - last).total_seconds() / 60


# ---------- posts ----------

def caption(cards):
    first, ygo = cards[0], cards[0]["game"] == "ygo"
    game = ("Yu-Gi-Oh! %s" % first["region"]) if ygo else "One Piece"
    many = len(cards) > 1
    head = "👀 New %s card%s revealed!" % (game, "s" if many else "")
    lines = ["📦 " + first["set"]] if first.get("set") else []
    if first.get("date"):
        lines.append("📅 Release: " + first["date"])

    def one(c):
        extra = [x for x in (c.get("rarity"), c.get("art") or ("Parallel art" if c.get("parallel") else ""), "Reprint" if c.get("reprint") else "") if x]
        num = " (%s)" % c["number"] if c.get("number") and c["number"] != c["name"] else ""
        return "%s%s%s" % (c["name"], num, " · " + ", ".join(extra) if extra else "")
    body = ("\n".join("• " + one(c) for c in cards)) if many else one(first)
    credit, tags = (YGO_CREDIT, YGO_TAGS) if ygo else (OP_CREDIT, OP_TAGS)
    return "%s\n%s\n\n%s\n\n%s\n\n%s" % (head, body, "\n".join(lines), credit, tags)


def group(cards):
    """One post per set (and region) per run, rarest first inside a set, 10 cards at most."""
    order = {"L": 0, "SEC": 1, "SP": 2, "SR": 3, "R": 4, "UC": 5, "C": 6}
    sets = {}
    for c in cards:
        sets.setdefault((c["game"], c.get("region", ""), c.get("set", ""), c.get("date", "")), []).append(c)
    groups = []
    for key in sets:
        part = sorted(sets[key], key=lambda c: (order.get(c.get("rarity", ""), 3), c.get("number", ""), c.get("parallel", False)))
        groups.append(part[:MAX_SLIDES])
    return groups


def _back_sig(source):
    from PIL import Image
    im = Image.open(source).convert("L")
    w, h = im.size
    im = im.crop((int(w * .06), int(h * .05), int(w * .94), int(h * .95))).resize((16, 16))
    return list(im.tobytes())


_BACK_SIGS = {}


def looks_like_back(card):
    """True when the card's picture is a card back (a placeholder) or can't be read: that card never posts and is
    checked again next run (owner, 2026-12-18: "avoid this kind of error for future posts")."""
    import io
    try:
        req = urllib.request.Request(card["img"], headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            sig = _back_sig(io.BytesIO(r.read()))
    except Exception as error:
        print("Spoilers: picture of %s could not be read (%s), waiting." % (card.get("number") or card["name"], error))
        return True
    game = "op" if card.get("game") == "op" else "ygo"
    if game not in _BACK_SIGS:
        _BACK_SIGS[game] = [_back_sig(os.path.join(BACKS, f)) for f in BACK_FILES[game] if os.path.exists(os.path.join(BACKS, f))]
    if not _BACK_SIGS[game]:
        raise RuntimeError("card back pictures missing in weekly/assets/backs")
    score = min(sum(abs(a - b) for a, b in zip(sig, ref)) / len(sig) for ref in _BACK_SIGS[game])
    if score < BACK_LIMIT:
        print("Spoilers: picture of %s %s is a card back (score %.0f), waiting." % (card.get("number", ""), card["name"], score))
        return True
    return False


def draw(cards, paths):
    """Photographs one slide per card. Raises if any card picture does not load: nothing is queued then."""
    import render
    # non-English cards with their English text: the card sheet (owner, 2026-12-20: "i want the text effect translated")
    # every Yu-Gi-Oh! reveal, any source: the card sheet, never another look (owner, 2026-12-21)
    if any(not c.get("sheet") for c in cards):  # both games (owner, 2026-12-21: one template for every spoiler)
        raise RuntimeError("a card has no English text for its card sheet yet")
    pages = [render.card_sheet_html(c) if c.get("sheet") else render.hype_spoiler_html(c) for c in cards]
    paths = paths if isinstance(paths, list) else [paths]
    if not render.render(pages, paths):
        raise RuntimeError("the picture tool is missing")


YGO_CHANNEL = "1577815594995023932"  # ygo-product-line (same channels as new products)


def discord_text(cards):
    first = cards[0]
    game = ("Yu-Gi-Oh! %s" % first["region"]) if first["game"] == "ygo" else "One Piece"
    head = "👀 **New %s card%s revealed** · %s%s" % (game, "s" if len(cards) > 1 else "", first.get("set", ""),
                                                   " (release %s)" % first["date"] if first.get("date") else "")
    body = "\n".join("• " + c["name"] + (" (%s)" % c["number"] if c.get("number") and c["number"] != c["name"] else "")
                     + (" · " + (c.get("art") or "Parallel art") if c.get("art") or c.get("parallel") else "") for c in cards)
    return (head + "\n" + body)[:1900]


def queue(cards):
    """Instagram + Threads + post kit through the social queue (like every picture post), and Discord."""
    import social
    paths = social._add("spoiler", caption(cards), lambda paths: draw(cards, paths), count=len(cards))
    if paths is None:
        raise RuntimeError("nothing was queued")
    if not paths:  # the same post is already queued or live (2026-12-20 duplicate fix): done, no 2nd Discord post
        return
    state = load()  # Discord goes out from send_discord(), retried each run until it works
    state.setdefault("discord_todo", []).append({"game": cards[0]["game"], "text": discord_text(cards),
                                                 "images": [os.path.relpath(p, os.path.join(bot.DATA, "..")) for p in paths]})
    save(state)


def send_discord():
    """Spoiler pictures to the game's Discord product channel, once each."""
    state = load()
    todo = state.get("discord_todo", [])
    if not todo or not os.environ.get("DISCORD_TOKEN", "").strip():
        return
    site = os.path.join(bot.DATA, "..")
    import social
    waits = {r for i in social._load() if i.get("hold") and not i.get("hold_ok") for r in i.get("images") or []}
    for job in list(todo):
        if waits & set(job["images"]):
            continue  # the post has a mistake and is on hold (2026-12-23): not on Discord either
        try:
            if job["game"] == "ygo":
                channel = YGO_CHANNEL
            else:
                with open(os.path.join(bot.DATA, "products.json"), encoding="utf-8") as h:
                    channel = json.load(h)["channel"]
            bot.send_files(channel, [os.path.join(site, r) for r in job["images"]], job["text"])
        except Exception as error:  # tried again next run
            print("Spoilers: Discord will be tried again (%s)." % error)
            continue
        state = load()
        state["discord_todo"] = [j for j in state.get("discord_todo", []) if j != job]
        save(state)  # saved at once: never sent twice
        print("Spoilers: sent to Discord (%d picture(s))." % len(job["images"]))


def posted_today(state):
    today = ny_today().isoformat()
    return sum(1 for d in state.get("posted", []) if d == today)


# ---------- commands ----------

def baseline():
    found, problems = scan()
    if problems:
        raise bot.BotError("Not saved, a source failed: " + "; ".join(problems))
    state = load()
    state["seen"] = sorted({c["key"] for c in found})
    # cards already revealed for sets still ahead: One Piece and English TCG wait to post at "go";
    # the Japanese OCG backlog (dozens) is only remembered
    state["pending"] = [c for c in found if c["game"] == "op" or c.get("region") == "TCG"]
    state.setdefault("posted", [])
    state.setdefault("live", False)
    save(state)
    print("Remembered %d revealed cards, %d waiting for the go. Nothing was posted." % (len(state["seen"]), len(state["pending"])))


def check(yes):
    state = load()
    if "seen" not in state:
        raise bot.BotError("Run baseline first.")
    found, problems = scan()
    for p in problems:
        print("Spoilers: %s" % p, file=sys.stderr)
    seen = set(state["seen"])
    old_names = {c["name"].lower() for c in found if c["key"].startswith("ygo|") and c["key"] in seen}
    for c in found:  # a card already handled through YGOPRODeck is not posted again from Konami's page
        if c["key"].startswith("konami|") and not c.get("art") and c["name"].lower() in old_names:
            seen.add(c["key"])
    seen_names = {c["name"].lower() for c in found if c["key"] in seen and not c.get("art")}
    for c in found:  # nor from a set list, when it was already posted from any source
        if c["key"].startswith("set|") and c["name"].lower() in seen_names:
            seen.add(c["key"])
    found = [c for c in found if not c.get("dupe") or c["key"] in seen]
    # a card already posted is never posted again, from any source or version (owner, 2026-12-21: Ka Diabound's
    # Overframe repeated: "You didn't need to repost it again with the new, released cards")
    if "names" not in state:
        state["names"] = sorted({c["name"].lower() for c in found if c["key"] in seen and c["game"] == "ygo"})
    names = set(state["names"])
    waiting = {c["name"].lower() for c in state.get("pending", []) if c["game"] == "ygo"}  # found already, waiting for its text
    # the same printing under another English name (a fan name first, the official one later) is the same card too
    numbers = set(state.get("numbers", [])) | {c.get("number") or c.get("code") for c in state.get("pending", []) if c["game"] == "ygo" and (c.get("number") or c.get("code"))}
    new, again = [], []
    for c in sorted((c for c in found if c["key"] not in seen), key=lambda c: (bool(c.get("art")), c["key"])):
        if c.get("quiet"):  # the rest of a whole new set: in its tracker, never posted one by one (owner: "Tracker + top cards")
            again.append(c)
            continue
        if c["game"] == "ygo" and (c["name"].lower() in names | waiting or (c.get("number") or c.get("code")) in numbers or any(c["name"].lower() == n["name"].lower() or ((c.get("number") or c.get("code")) and (c.get("number") or c.get("code")) == (n.get("number") or n.get("code"))) for n in new if n["game"] == "ygo")):
            again.append(c)
        else:
            new.append(c)
    seen |= {c["key"] for c in again}
    for c in again:
        if not c.get("quiet"):
            print("Spoilers: %s %s already posted, not posted again." % (c.get("number", ""), c["name"]))
    if len(new) > MAX_NEW_AT_ONCE:
        print("Spoilers: %d new cards at once, probably a source changed. Nothing saved." % len(new))
        return
    for c in new:
        print("Spoilers: new %s card %s %s (%s)" % (c["game"], c.get("number", ""), c["name"], c.get("set", "")))
    if not yes:
        print("PREVIEW, nothing saved or posted. %d new." % len(new))
        for g in group(new):
            print("----\n" + caption(g))
        return
    fresh = {c["key"]: c for c in found}
    stamp = _now().isoformat(timespec="seconds")
    pending = {c["key"]: dict(fresh.get(c["key"], c), since=c.get("since") or stamp) for c in state.get("pending", [])}  # newest names, pictures, text
    pending.update({c["key"]: dict(c, since=stamp) for c in new})
    try:  # a waiting card whose article already left the feed still gets its text
        add_texts([c for c in pending.values() if c["game"] == "ygo" and not c.get("sheet") and c["key"] not in fresh])
    except Exception as error:
        print("Spoilers: texts for waiting cards: %s" % error, file=sys.stderr)
    state["seen"] = sorted(seen | {c["key"] for c in new})
    today = ny_today()

    def still_ahead(c):  # a card whose release day passed is no longer a spoiler
        try:
            return datetime.strptime(c.get("date", ""), "%B %d, %Y").date() >= today
        except ValueError:
            return True
    state["pending"] = [c for c in pending.values() if still_ahead(c)]
    state["names"] = sorted(names)
    state["posted"] = [d for d in state.get("posted", []) if d >= (today - timedelta(days=3)).isoformat()]
    if not any(p.startswith("Konami") for p in problems):
        state.setdefault("ok", {})["konami"] = _now().isoformat(timespec="seconds")
    if not any(p.startswith("YGOrganization") for p in problems):
        state.setdefault("ok", {})["ygorg"] = _now().isoformat(timespec="seconds")
    if not any(p.startswith("Sets") for p in problems):
        state.setdefault("ok", {})["sets"] = _now().isoformat(timespec="seconds")
    save(state)
    if not (LIVE or state.get("live")):
        print("Spoilers: not live yet (waiting for the owner's go). %d waiting." % len(state["pending"]))
        return
    made = 0
    # Yu-Gi-Oh! cards wait for their English text (card sheet only); card backs / unreadable pictures wait
    ready = [c for c in state["pending"] if c.get("sheet") and not looks_like_back(c)]  # both games: card sheet only
    for c in [c for c in ready if no_set(c)]:  # owner, 2026-12-27: never a stand-in set name
        print("Spoilers: %s waits, its set isn't found yet." % c["name"])
    ready = [c for c in ready if not no_set(c)]
    short = {c["set"] for c in state["pending"] if c.get("file") and c not in ready}  # cards cut from one picture post together
    ready = [c for c in ready if not (c.get("file") and c["set"] in short)]
    wait = holding(ready) | (text_coming(state["pending"], ready) & {_set_of(c) for c in ready})
    for game, name in sorted(wait):
        print("Spoilers: %s waits one more look, so its cards go out together." % name)
    ready = [c for c in ready if _set_of(c) not in wait]
    tracked = {next(iter(s["numbers"])).split("-")[0] for s in load_sets().get("sets", {}).values()}
    out, sent = [], []  # numbers and cards posted this run
    for cards in group(ready):
        if out and any(n.split("-")[0] in tracked for n in out):
            break  # that set's tracker comes next; other sets have their turn next run
        if made >= MAX_POSTS_PER_RUN or posted_today(state) >= MAX_POSTS_PER_DAY:
            break
        names_now = set(load().get("names", []))  # last look before posting: a card whose English name came later (translator) may be a card already posted
        dupes = [c for c in cards if c["game"] == "ygo" and in_english(c)["name"].lower() in names_now]
        if dupes:
            state = load()
            gone = {c["key"] for c in dupes}
            state["pending"] = [c for c in state["pending"] if c["key"] not in gone]
            state["numbers"] = sorted(set(state.get("numbers", [])) | {c["number"] for c in dupes if c.get("number")})
            save(state)
            for c in dupes:
                print("Spoilers: %s %s already posted, not posted again." % (c.get("number", ""), in_english(c)["name"]))
            cards = [c for c in cards if c["key"] not in gone]
            if not cards:
                continue
        try:
            queue([in_english(c) for c in cards])
        except Exception as error:  # a broken picture: the cards wait, nothing half-posted
            print("Spoilers: could not make the post (%s), will try again." % error)
            continue
        done = {c["key"] for c in cards}
        state = load()
        state["pending"] = [c for c in state["pending"] if c["key"] not in done]
        state["names"] = sorted(set(state.get("names", [])) | {n.lower() for c in cards if c["game"] == "ygo" for n in (c["name"], in_english(c)["name"])})
        state["numbers"] = sorted(set(state.get("numbers", [])) | {c.get("number") or c.get("code") for c in cards if c["game"] == "ygo" and (c.get("number") or c.get("code"))})
        state.setdefault("posted", []).append(today.isoformat())
        save(state)  # saved after each post so a failure never repeats one
        made += 1
        out += [c["number"] for c in cards if c["game"] == "ygo" and "-" in (c.get("number") or "")]
        sent += cards
        print("Spoilers: queued %d card(s) from %s." % (len(cards), cards[0].get("set", "")))
    print("Spoilers: %d post(s) queued, %d card(s) still waiting." % (made, len(state["pending"])))
    try:
        posted_numbers = set(state.get("numbers", []))
        remember_own(sent + [c for c in found if c.get("number") in posted_numbers])
    except Exception as error:
        print("Tracker: posted cards not remembered (%s)." % error)
    try:  # the set tracker: one updated picture post per set whenever its revealed cards change (owner, 2026-12-20)
        # reveals from any source count for the tracker (2026-12-21: Konami-only reveals got no tracker)
        reveal = {"set|" + c["number"] for c in new if c["game"] == "ygo" and c.get("number") and not _pack_name(c["number"])}
        post_trackers(reveal | set(load_sets().get("waiting_new", [])), MAX_POSTS_PER_RUN - made,
                      hold={_set_of(c)[1] for c in state["pending"] if c["game"] == "ygo" and _age(c.get("since")) < 180}, posted=out)
    except Exception as error:
        print("Tracker: skipped this run (%s)." % error)
    try:  # One Piece set tracker for a whole new set on Bandai's lists (owner, 2026-12-21: "Tracker + top cards")
        import op_lists
        op_lists.post_trackers(1)
    except Exception as error:
        print("One Piece tracker: skipped this run (%s)." % error)
    send_discord()


def sample(folder):
    found, problems = scan()
    for p in problems:
        print("Spoilers: %s" % p, file=sys.stderr)
    os.makedirs(folder, exist_ok=True)
    picks = [c for c in found if c["game"] == "op"][:1] + [c for c in found if c["game"] == "ygo" and c["region"] == "TCG"][:1] \
        + [c for c in found if c["game"] == "ygo" and c["region"] == "OCG"][:1]
    for i, c in enumerate(picks, 1):
        path = os.path.join(folder, "spoiler-sample-%d.jpg" % i)
        draw([c], [path])
        with open(path[:-4] + ".txt", "w", encoding="utf-8") as h:
            h.write(caption([c]) + "\n")
        print("Sample: %s" % path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["baseline", "check", "sample"])
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--folder", default="spoiler-samples")
    args = parser.parse_args(argv)
    try:
        if args.command == "baseline":
            baseline()
        elif args.command == "sample":
            sample(args.folder)
        else:
            check(args.yes)
        return 0
    except bot.BotError as error:
        print("Problem: %s" % error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
