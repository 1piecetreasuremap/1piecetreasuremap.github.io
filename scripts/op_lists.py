"""One Piece: Bandai's official card lists (Japanese + English), added 2026-12-21.

Owner, 2026-12-21: "any kind of spoilers, new releases, I would like them to be in this format, whether they were English or
Japanese or any other language ... the card on the left ... the text on the right ... And then the tracking sheet".
Owner, 2026-12-21 ("Tracker + top cards"): when a whole new set shows up on a list, post its set tracker + card sheets for the
top cards only (SEC, SR, SP, Leaders, alt arts); the other cards of that set are remembered and never posted one by one.

  - Lists: https://www.onepiece-cardgame.com/cardlist/ (Japanese, ahead of English) and https://en.onepiece-cardgame.com/cardlist/
    (no robots.txt; read with the bot's own honest user agent). The page with no series shows the newest set + the menu of all sets.
  - English text for every One Piece card sheet comes from here (by card number). Japanese-only cards wait for Claude's
    translation (owner, 2026-12-21: "Yes, use Claude"): the bot writes data/translate_todo.json, the cloud Claude timer
    "Treasure Map: card translations" writes data/translations.json, the next bot run uses it.
"""
import html
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone

import bot

LISTS = {"jp": "https://www.onepiece-cardgame.com/cardlist/", "en": "https://en.onepiece-cardgame.com/cardlist/"}
FILE = os.path.join(bot.DATA, "op_lists.json")
TODO = os.path.join(bot.DATA, "translate_todo.json")
DONE = os.path.join(bot.DATA, "translations.json")
UA = {"User-Agent": "TreasureMapSpoilerScanner/1.0 (fan community bot, reads the official card list about every 20 minutes)"}
TOP = {"SEC", "SR", "SP", "SPカード", "SP CARD", "L", "TR"}  # + every alt art (_p): the cards posted one by one from a whole new set
NEW_SETS_PER_RUN = 2
TRACKER_GAP_HOURS = 4
COLORS = {"赤": "Red", "緑": "Green", "青": "Blue", "紫": "Purple", "黒": "Black", "黄": "Yellow"}
KINDS = {"CHARACTER": "Character", "LEADER": "Leader", "EVENT": "Event", "STAGE": "Stage", "DON": "DON!!"}
LABELS = {"コスト": "Cost", "ライフ": "Life", "Cost": "Cost", "Life": "Life"}
OPT = re.compile(r'<option value="(\d+)"[^>]*>([^<]*)')
FIELD = re.compile(r'<div class="(cost|power|counter|color|feature|text|trigger)"><h3>(.*?)</h3>(.*?)</div>', re.S)


def fetch(url):
    request = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(request, timeout=40) as r:
        return r.read().decode("utf-8", "replace"), r.geturl()


def _plain(text):
    text = re.sub(r"<br\s*/?>", "\n", text)
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def _title(text):
    return re.sub(r"\s+", " ", _plain(html.unescape(text))).strip()


def parse(page, lang):
    """Every card on one card list page."""
    site = LISTS[lang].rsplit("/cardlist/", 1)[0]
    cards = []
    for chunk in page.split('<dl class="modalCol" id="')[1:]:
        key = chunk.split('"', 1)[0]
        info = re.findall(r"<span>([^<]*)</span>", chunk.split('class="infoCol">', 1)[-1].split("</div>", 1)[0])
        name = re.search(r'<div class="cardName">(.*?)</div>', chunk, re.S)
        img = re.search(r'data-src="(?:\.\./)?(/?images/cardlist/card/[^"]+)"', chunk)
        if len(info) < 3 or not name or not img:
            continue
        fields = {k: (_plain(label), _plain(value)) for k, label, value in FIELD.findall(chunk)}
        got = re.search(r'<div class="getInfo"><h3>.*?</h3>(.*?)<div', chunk, re.S)
        cards.append({"key": key, "number": key.split("_")[0], "parallel": "_" in key, "rarity": info[1].strip(),
                      "kind": info[2].strip(), "name": _plain(name.group(1)), "lang": lang,
                      "img": site + "/" + img.group(1).lstrip("/"), "fields": fields,
                      "set": _title(got.group(1)) if got else ""})
    return cards


def set_code(title):
    m = re.search(r"[【\[]([A-Z]+-?\d+)[】\]]", title)
    return m.group(1) if m else ""


def load():
    try:
        with open(FILE, encoding="utf-8") as h:
            return json.load(h)
    except (FileNotFoundError, ValueError):
        return {}


def save(data):
    with open(FILE + ".tmp", "w", encoding="utf-8") as h:
        json.dump(data, h, ensure_ascii=False, indent=1)
    os.replace(FILE + ".tmp", FILE)


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as h:
            return json.load(h)
    except (FileNotFoundError, ValueError):
        return default


def scan():
    """Reads both lists. Returns the spoiler cards of sets that are NEW on a list (top cards to post + the rest quiet).
    The first run only remembers what is there (posts nothing)."""
    data = load()
    first = not data.get("series")
    data.setdefault("series", {})
    data.setdefault("cards", {})
    found = []
    for lang, url in LISTS.items():
        page, _ = fetch(url)
        menu = {v: _title(t) for v, t in OPT.findall(page)}
        if len(menu) < 20:
            raise bot.BotError("Bandai's %s card list looks different" % lang)
        known = data["series"].setdefault(lang, {})
        pages = [(None, page)]
        if first:
            known.update(menu)
        else:
            for sid in [s for s in menu if s not in known][:NEW_SETS_PER_RUN]:
                time.sleep(1.5)
                pages.append((sid, fetch(url + "?series=" + sid)[0]))
        store = data["cards"].setdefault(lang, {})
        for sid, text in pages:
            cards = parse(text, lang)
            for c in cards:
                store[c["key"]] = {k: c[k] for k in ("name", "rarity", "kind", "img", "fields", "set")}
            if sid is None:
                continue
            known[sid] = menu[sid]
            title = menu[sid]
            code = set_code(title) or title
            numbers = sorted({c["number"] for c in cards if not c["parallel"]})
            own = [n for n in numbers if n.startswith(code.replace("-", "") + "-")]  # the set's own cards, not reprints
            numbers = own or numbers
            data.setdefault("sets", {})[code] = {"title": _bare(title), "lang": lang, "numbers": numbers}
            data.setdefault("waiting", [])
            if code not in data["waiting"]:
                data["waiting"].append(code)
                data.setdefault("waiting_since", datetime.now(timezone.utc).isoformat(timespec="seconds"))
            for c in cards:
                found.append({"game": "op", "key": "op|" + c["key"], "number": c["number"], "name": c["name"],
                              "rarity": c["rarity"], "parallel": c["parallel"], "art": "Alt art" if c["parallel"] else "",
                              "img": c["img"], "set": code, "date": "", "region": lang.upper(),
                              "quiet": not (c["rarity"] in TOP or c["parallel"] or c["kind"] == "LEADER")})
            print("Bandai %s list: new set %s (%d cards)." % (lang, title, len(cards)))
    if first:
        print("Bandai lists: first run, %d sets remembered, nothing posted." % sum(len(v) for v in data["series"].values()))
    save(data)
    return found


def _bare(title):
    """Set name without the product kind and the [code]: 'BOOSTER PACK -EMPERORS IN THE NEW WORLD- [OP-09]' -> 'EMPERORS IN THE NEW WORLD'."""
    t = re.sub(r"\s*[【\[][^】\]]*[】\]]\s*$", "", title).strip()
    t = re.sub(r"^(BOOSTER PACK|EXTRA BOOSTER|PREMIUM BOOSTER|STARTER DECK|ULTRA DECK|ブースターパック|エクストラブースター|プレミアムブースター|スタートデッキ)\s*", "", t, flags=re.I)
    return t.strip(" -") or title


def set_name(code, data=None, done=None):
    """English name of a set by its code, or '' while it waits for a translation."""
    data = data or load()
    for title in data.get("series", {}).get("en", {}).values():
        if set_code(title) == code:
            return "%s [%s]" % (_bare(title).title(), code)
    t = (done if done is not None else _read(DONE, {})).get("set:" + code, {}).get("name")
    return "%s [%s]" % (t, code) if t else ""


def _sheet_en(c):
    f = c["fields"]
    kind = KINDS.get(c["kind"], c["kind"].title())
    cost = f.get("cost")
    line = " · ".join(x for x in (kind, ("%s %s" % (LABELS.get(cost[0], cost[0]), cost[1])) if cost and cost[1] not in ("", "-") else "",
                                    f.get("color", ("", ""))[1], f.get("feature", ("", ""))[1]) if x)
    stats = "  ·  ".join(x for x in (("Power %s" % f["power"][1]) if f.get("power") and f["power"][1] not in ("", "-") else "",
                                     ("Counter %s" % f["counter"][1]) if f.get("counter") and f["counter"][1] not in ("", "-") else "") if x)
    text = f.get("text", ("", ""))[1]
    trig = f.get("trigger", ("", ""))[1]
    if trig:
        text = (text + "\n\n" if text and text != "-" else "") + "Trigger: " + trig
    return {"line": line, "stats": stats, "text": text if text != "-" else ""}


def _sheet_jp(c, tr):
    f = c["fields"]
    en = dict(c, fields={k: (v[0], v[1]) for k, v in f.items()})
    color = f.get("color", ("", ""))[1]
    en["fields"]["color"] = ("", "/".join(COLORS.get(x, x) for x in color.split("/")) if color else "")
    en["fields"]["feature"] = ("", tr.get("feature", ""))
    en["fields"]["text"] = ("", tr.get("text", ""))
    en["fields"]["trigger"] = ("", tr.get("trigger", "") if f.get("trigger") else "")
    return _sheet_en(en)


def attach(cards):
    """English text (+ English name) for every One Piece card sheet, by card number: the English list first, then the
    Japanese list + Claude's translation. Cards with no text yet go on the translation list and wait."""
    data, done = load(), _read(DONE, {})
    todo = {t["number"]: t for t in _read(TODO, [])}
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for c in cards:
        if c.get("game") != "op" or c.get("sheet"):
            continue
        key = c["key"].split("|", 1)[1]
        base = c["number"]
        en = data.get("cards", {}).get("en", {})
        jp = data.get("cards", {}).get("jp", {})
        e = en.get(key) or en.get(base)
        if c.get("set") and re.fullmatch(r"[A-Z]+-?\d+", c["set"]):  # a set code from the lists: its English name
            name = set_name(c["set"], data, done)
            if not name:
                if "set:" + c["set"] not in todo:
                    jp_title = next((t for t in data.get("series", {}).get("jp", {}).values() if set_code(t) == c["set"]), "")
                    todo["set:" + c["set"]] = {"number": "set:" + c["set"], "name": _bare(jp_title), "kind": "SET NAME",
                                               "feature": "", "text": "", "trigger": "", "since": stamp}
                continue  # waits for the set's English name
            c["set"] = name
        if e and e["fields"].get("text"):
            c["sheet"] = _sheet_en(e)
            c["text_from"] = "en"
            c["name"] = c["name"] if c.get("name") and c["name"] != base and c.get("region") != "JP" else e["name"]
            continue
        j = jp.get(key) or jp.get(base)
        if not j:
            continue  # on no list yet: waits, the watchdog alerts after 12 hours
        if done.get(base):
            c["sheet"] = _sheet_jp(j, done[base])
            c["text_from"] = "translated"
            if c.get("region") == "JP" or not c.get("name") or c["name"] == base:
                c["name"] = done[base].get("name") or c["name"]
            if c.get("region") != "EN":
                c["region"] = "JP"
        elif base not in todo:
            f = j["fields"]
            todo[base] = {"number": base, "name": j["name"], "kind": j["kind"], "feature": f.get("feature", ("", ""))[1],
                          "text": f.get("text", ("", ""))[1], "trigger": f.get("trigger", ("", ""))[1], "since": stamp}
    left = [t for n, t in todo.items() if not done.get(n)]
    if left != _read(TODO, []):
        with open(TODO, "w", encoding="utf-8") as h:
            json.dump(left, h, ensure_ascii=False, indent=1)


def tracker_due():
    data, out = load(), []
    now = datetime.now(timezone.utc)
    for code in data.get("waiting", []):
        s = data.get("sets", {}).get(code)
        if not s:
            continue
        t = data.setdefault("trackers", {}).get(code)
        if t and (now - datetime.fromisoformat(t["posted"])).total_seconds() < TRACKER_GAP_HOURS * 3600:
            continue
        name = set_name(code, data)
        if not name:
            continue  # waits for the English set name (Claude's translation)
        store = data["cards"].get(s["lang"], {})
        cards = {n: {"img": store[n]["img"], "name": store[n]["name"]} for n in s["numbers"] if n in store}
        fresh = [n for n in cards if n not in t.get("known", [])] if t else []  # a whole set at once: no NEW! tags
        out.append({"game": "op", "code": code, "page": name, "lang": s["lang"], "date": "",
                    "numbers": s["numbers"], "cards": cards, "fresh": fresh})
    return out


def tracker_caption(t):
    total, shown = len(t["numbers"]), len(t["cards"])
    where = "the Japanese card list" if t["lang"] == "jp" else "the official card list"
    return ("🗺️ %s set tracker: %d of %d cards revealed, every card is now on %s.\n\n"
            "Japanese sets come out before the English ones.\n\n"
            "© Eiichiro Oda/Shueisha, Toei Animation, Bandai. Fan-made, not affiliated.\n\n#onepiecetcg #onepiececardgame #optcg #tcg"
            % (t["page"], shown, total, where))


def post_trackers(room):
    """One set tracker post per new set on a list (at most `room` this run)."""
    import render
    import social
    import watch_spoilers
    for t in tracker_due()[:max(0, room)]:
        pages = render.tracker_pages(t)
        try:
            paths = social._add("tracker", tracker_caption(t), lambda p: watch_spoilers._photo(pages, p), count=len(pages))
        except Exception as error:
            print("Tracker: %s could not be made (%s), will try again." % (t["page"], error))
            continue
        if paths is None:
            continue
        data = load()
        data.setdefault("trackers", {})[t["code"]] = {"known": sorted(t["cards"]), "posted": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        data["waiting"] = [c for c in data.get("waiting", []) if c != t["code"]]
        if not data["waiting"]:
            data.pop("waiting_since", None)
        save(data)
        print("Tracker: queued One Piece %s (%d cards)." % (t["page"], len(t["cards"])))
        room -= 1
    return room
