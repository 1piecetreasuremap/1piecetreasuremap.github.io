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
MAX_POSTS_PER_DAY = 6    # leaves room under Instagram's daily limit for Market Watch, reels and pulls
MAX_NEW_AT_ONCE = 150    # more than this at once probably means a source changed: wait for a look
OP_CREDIT = "Card image © Eiichiro Oda/Shueisha, Toei Animation, Bandai. Fan-made, not affiliated."
YGO_CREDIT = "Card image © Studio Dice/SHUEISHA, TV TOKYO, KONAMI. Fan-made, not affiliated."
OP_TAGS = "#onepiecetcg #onepiececardgame #optcg #tcg"
YGO_TAGS = "#yugioh #yugiohtcg #yugiohocg #ygo #tcg"


def ny_today():
    now = datetime.now(timezone.utc)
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
        waiting = sum(1 for c in cards if not c["name"])
        if waiting:
            print("Spoilers: %d Konami card(s) have no English name yet, waiting." % waiting)
    return [c for c in cards if c["name"]]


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
            cards[key] = {"game": "ygo", "key": key, "name": clean(c.get("name", "")), "img": img,
                          # the picture is the database's render of the card, not that set's printing,
                          # so no printing number or rarity is claimed (exact-pictures rule)
                          "number": "", "rarity": "",
                          "region": "TCG" if tcg else "OCG",
                          "set": clean(first.get("set_name", ""), 60) if first else ("Yu-Gi-Oh! TCG" if tcg else "Yu-Gi-Oh! OCG (Japan)"),
                          "date": date}
    return [c for c in cards.values() if c["name"]]


def scan():
    """Every card revealed so far, by source. A source that fails is left out, never guessed."""
    found, problems = [], []
    for name, source in (("One Piece", op_cards), ("Konami", konami_cards), ("Yu-Gi-Oh!", ygo_cards)):
        try:
            found += source()
        except Exception as error:  # one game never blocks the other
            problems.append("%s: %s" % (name, error))
    official = {c["name"].lower() for c in found if c["key"].startswith("konami|")}
    for c in found:  # the same card in YGOPRODeck: Konami's official picture wins
        if c["key"].startswith("ygo|") and c["name"].lower() in official:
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
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    state["checked"] = stamp
    for name in ok:
        state.setdefault("ok", {})[name] = stamp
    save(state)


def minutes_since_check():
    try:
        last = datetime.fromisoformat(load().get("checked", ""))
    except (ValueError, bot.BotError):
        return 10 ** 6
    return (datetime.now(timezone.utc) - last).total_seconds() / 60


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
        extra = [x for x in (c.get("rarity"), c.get("art") or ("Parallel art" if c.get("parallel") else "")) if x]
        num = " (%s)" % c["number"] if c.get("number") and c["number"] != c["name"] else ""
        return "%s%s%s" % (c["name"], num, " · " + ", ".join(extra) if extra else "")
    body = ("\n".join("• " + one(c) for c in cards)) if many else one(first)
    note = "OCG is the Japanese release. It often comes out before the English TCG.\n\n" if ygo and first["region"] == "OCG" else ""
    credit, tags = (YGO_CREDIT, YGO_TAGS) if ygo else (OP_CREDIT, OP_TAGS)
    return "%s\n%s\n\n%s\n\n%s%s\n\n%s" % (head, body, "\n".join(lines), note, credit, tags)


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
    pages = [render.hype_spoiler_html(c) for c in cards]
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
    for job in list(todo):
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
    found = [c for c in found if not c.get("dupe") or c["key"] in seen]
    new = [c for c in found if c["key"] not in seen]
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
    pending = {c["key"]: fresh.get(c["key"], c) for c in state.get("pending", [])}  # newest names and pictures
    pending.update({c["key"]: c for c in new})
    state["seen"] = sorted(seen | {c["key"] for c in new})
    today = ny_today()

    def still_ahead(c):  # a card whose release day passed is no longer a spoiler
        try:
            return datetime.strptime(c.get("date", ""), "%B %d, %Y").date() >= today
        except ValueError:
            return True
    state["pending"] = [c for c in pending.values() if still_ahead(c)]
    state["posted"] = [d for d in state.get("posted", []) if d >= (today - timedelta(days=3)).isoformat()]
    if not any(p.startswith("Konami") for p in problems):
        state.setdefault("ok", {})["konami"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    save(state)
    if not (LIVE or state.get("live")):
        print("Spoilers: not live yet (waiting for the owner's go). %d waiting." % len(state["pending"]))
        return
    made = 0
    ready = [c for c in state["pending"] if not looks_like_back(c)]  # card backs / unreadable pictures wait
    for cards in group(ready):
        if made >= MAX_POSTS_PER_RUN or posted_today(state) >= MAX_POSTS_PER_DAY:
            break
        try:
            queue(cards)
        except Exception as error:  # a broken picture: the cards wait, nothing half-posted
            print("Spoilers: could not make the post (%s), will try again." % error)
            continue
        done = {c["key"] for c in cards}
        state = load()
        state["pending"] = [c for c in state["pending"] if c["key"] not in done]
        state.setdefault("posted", []).append(today.isoformat())
        save(state)  # saved after each post so a failure never repeats one
        made += 1
        print("Spoilers: queued %d card(s) from %s." % (len(cards), cards[0].get("set", "")))
    print("Spoilers: %d post(s) queued, %d card(s) still waiting." % (made, len(state["pending"])))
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
