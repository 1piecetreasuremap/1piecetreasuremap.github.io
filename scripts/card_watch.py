"""Card Watch (added 2026-12-11, owner's idea): members watch a card's price and get told privately,
inside the Discord server, when it moves. No DMs ("i want it to happen within the discord server ...
stays private for the one person").

How it works (owner's test notes, 2026-12-11)
- #card-watch holds one pinned message. A member taps 🔎 once and gets their own private thread, for good
  ("when I open it once, I don't need to keep opening more threads").
- In that thread they type any card number (OP05-119, RA01-EN001), anytime. The bot sends a picture of
  every version of that card (alt arts too) with today's price, in the approved Market Watch "hype" look,
  each with a ✅ under it. Tapping ✅ under a version puts it on their watchlist.
- When a watched card's price moves, they get a ping in the thread with the card's picture, THEN and NOW.
  Default: moves of 5% or more. They can reply `10%`, `every change`, `under 40` or `over 100` (for the
  last card added), `list`, `stop OP05-119`.
- Runs inside the bot every ~20 minutes. Prices come from TCGCSV, which updates once a day (~3:05 PM NY).

Privacy: the public repo only holds data/card_watch.json, whose member list is encrypted with a key made
from the DISCORD_TOKEN secret. Member text is untrusted data: only card numbers and a few plain words are
read from it, never followed. Pictures are exact (that printing's own TCGplayer picture; a One Piece
regular print may use its Limitless picture); a version with no exact picture gets no picture.
DRY_RUN=1 prints what it would send and sends nothing.
"""
import base64
import hashlib
import hmac
import html
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zlib
from datetime import datetime
from zoneinfo import ZoneInfo

import bot

STATE = os.path.join(bot.DATA, "card_watch.json")
INDEX = os.path.join(bot.DATA, "card_index.json")
EMOJI, OK = "🔎", "✅"
COLOR = 0xF2BB45
DEFAULT_PCT = 5
MAX_CARDS = 10
MAX_VERSIONS = 10
OFFER_DAYS = 7
MAX_THREADS_PER_RUN = 25
GAMES = {"op": 68, "ygo": 2}
EDITION = {"Unlimited": "", "Normal": "", "1st Edition": "e", "Limited": "l"}  # same keys as market_watch
DRY = os.environ.get("DRY_RUN") == "1"
OP_NUMBER = re.compile(r"(?:OP|ST|EB|PRB|P)\d*-\d{3}")
NY = ZoneInfo("America/New_York")
API = "https://discord.com/api/v10"


# ---------- Discord (writes are only printed in DRY_RUN) ----------

def discord(method, path, body=None):
    if DRY and method != "GET":
        print("DRY_RUN would %s %s %s" % (method, path, json.dumps(body, ensure_ascii=False)[:300] if body else ""))
        return {"id": "dry-%d" % int(time.time() * 1000)}
    return bot.call(method, path, body)


def say(thread, user, text):
    """Post in a member's private thread, with a ping for that member only."""
    return discord("POST", "/channels/%s/messages" % thread, {
        "content": "<@%s> %s" % (user, text), "allowed_mentions": {"users": [user]}})


def send_pictures(thread, user, paths, text, ping=True):
    """Pictures (up to 10) plus text in the thread; pings only that member."""
    if DRY:
        print("DRY_RUN would post %d picture(s): %s" % (len(paths), text.replace("\n", " | ")))
        return {"id": "dry-%d" % int(time.time() * 1000)}
    token = os.environ.get("DISCORD_TOKEN", "").strip()
    edge = uuid.uuid4().hex
    names = [os.path.basename(p) for p in paths]
    payload = {"content": ("<@%s> " % user if ping else "") + text, "allowed_mentions": {"users": [user] if ping else []},
               "attachments": [{"id": i, "filename": n} for i, n in enumerate(names)]}
    body = ("--%s\r\nContent-Disposition: form-data; name=\"payload_json\"\r\nContent-Type: application/json\r\n\r\n%s\r\n"
            % (edge, json.dumps(payload))).encode()
    for i, (path, name) in enumerate(zip(paths, names)):
        with open(path, "rb") as h:
            body += ("--%s\r\nContent-Disposition: form-data; name=\"files[%d]\"; filename=\"%s\"\r\nContent-Type: image/jpeg\r\n\r\n"
                     % (edge, i, name)).encode() + h.read() + b"\r\n"
    body += ("--%s--\r\n" % edge).encode()
    request = urllib.request.Request("%s/channels/%s/messages" % (API, thread), data=body, method="POST", headers={
        "Authorization": "Bot " + token, "Content-Type": "multipart/form-data; boundary=" + edge,
        "User-Agent": "DiscordBot (https://1piecetreasuremap.github.io, 1.0)"})
    for _ in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as error:
            if error.code == 429:
                time.sleep(min(float(json.loads(error.read() or b"{}").get("retry_after", 2)), 30))
                continue
            raise bot.BotError("Discord error %s" % error.code)
        except urllib.error.URLError:
            raise bot.BotError("Could not reach Discord.")
    raise bot.BotError("Discord is rate limiting the bot.")


# ---------- encrypted member data ----------

def _keys():
    token = os.environ.get("DISCORD_TOKEN", "").strip().encode()
    if not token:
        raise bot.BotError("The DISCORD_TOKEN secret is missing.")
    base = hmac.new(token, b"card-watch v1", hashlib.sha256).digest()
    return hmac.new(base, b"enc", hashlib.sha256).digest(), hmac.new(base, b"mac", hashlib.sha256).digest()


def _stream(key, nonce, size):
    out, n = b"", 0
    while len(out) < size:
        out += hmac.new(key, nonce + n.to_bytes(8, "big"), hashlib.sha256).digest()
        n += 1
    return out[:size]


def seal(obj):
    enc, mac = _keys()
    nonce = os.urandom(16)
    plain = zlib.compress(json.dumps(obj, separators=(",", ":")).encode())
    box = bytes(a ^ b for a, b in zip(plain, _stream(enc, nonce, len(plain))))
    return base64.b64encode(nonce + hmac.new(mac, nonce + box, hashlib.sha256).digest() + box).decode()


def unseal(text):
    if not text:
        return {}
    enc, mac = _keys()
    raw = base64.b64decode(text)
    nonce, tag, box = raw[:16], raw[16:48], raw[48:]
    if not hmac.compare_digest(tag, hmac.new(mac, nonce + box, hashlib.sha256).digest()):
        raise ValueError("the key changed")
    return json.loads(zlib.decompress(bytes(a ^ b for a, b in zip(box, _stream(enc, nonce, len(box))))))


def load():
    try:
        with open(STATE, encoding="utf-8") as h:
            state = json.load(h)
    except (FileNotFoundError, ValueError):
        state = {}
    try:
        state["people"] = unseal(state.pop("box", ""))
    except ValueError:
        print("Card Watch: the member list could not be opened (Discord token changed?), starting fresh.")
        state["people"] = {}
    return state


def save(state):
    people = state["people"]
    out = {k: v for k, v in state.items() if k != "people"}
    out["watching"] = sum(len(p.get("cards", [])) for p in people.values())  # a count only, for the watchdog
    out["box"] = seal(people)
    if DRY:
        print("DRY_RUN would save %d member(s), %d card(s)." % (len(people), out["watching"]))
        return
    with open(STATE + ".tmp", "w", encoding="utf-8") as h:
        json.dump(out, h, indent=1)
    os.replace(STATE + ".tmp", STATE)


# ---------- prices (TCGCSV) ----------

_cache = {}


def tcg(path, raw=False):
    if path not in _cache:
        request = urllib.request.Request("https://tcgcsv.com" + path, headers={"User-Agent": "TreasureMapCardWatch/1.0"})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=60) as r:
                    data = r.read().decode()
                _cache[path] = data if raw else json.loads(data)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(3 * (attempt + 1))
    return _cache[path]


def price_key(game, row):
    sub = row["subTypeName"]
    if game == "op":
        return "%d%s" % (row["productId"], "" if sub == "Normal" else "f")
    return "%d%s" % (row["productId"], EDITION.get(sub, "x" + sub[:1].lower()))


def group_prices(game, gid):
    """{price key: market price} for one set, plus the edition name for each key."""
    out, kind = {}, {}
    for row in tcg("/tcgplayer/%d/%d/prices" % (GAMES[game], gid))["results"]:
        k = price_key(game, row)
        out[k] = row["marketPrice"]
        kind[k] = row["subTypeName"]
    return out, kind


def number_of(product):
    return next((str(e["value"]).upper() for e in product.get("extendedData", []) if e["name"] == "Number"), "")


def build_index():
    """One Piece reprints keep their number in other sets, so a number can live in many sets. This maps each
    number to its sets (rebuilt only when a new set appears), so a lookup reads 1-5 sets, not 90."""
    groups = sorted(g["groupId"] for g in tcg("/tcgplayer/68/groups")["results"])
    try:
        with open(INDEX, encoding="utf-8") as h:
            old = json.load(h)
    except (FileNotFoundError, ValueError):
        old = {}
    if old.get("groups") == groups:
        return old
    numbers = {}
    for gid in groups:
        time.sleep(0.1)
        for p in tcg("/tcgplayer/68/%d/products" % gid)["results"]:
            n = number_of(p)
            if OP_NUMBER.fullmatch(n) and gid not in numbers.setdefault(n, []):
                numbers[n].append(gid)
    if len(numbers) < 1000:
        print("Card Watch: the One Piece index looked too small, kept the old one.")
        return old
    index = {"groups": groups, "op": numbers}
    if not DRY:
        with open(INDEX + ".tmp", "w", encoding="utf-8") as h:
            json.dump(index, h, separators=(",", ":"))
        os.replace(INDEX + ".tmp", INDEX)
    print("Card Watch: indexed %d One Piece numbers." % len(numbers))
    return index


def groups_for(game, number):
    groups = tcg("/tcgplayer/%d/groups" % GAMES[game])["results"]
    if game == "ygo":
        prefix = number.split("-")[0]
        return [g for g in groups if (g.get("abbreviation") or "").upper() == prefix]
    try:
        with open(INDEX, encoding="utf-8") as h:
            index = json.load(h)
    except (FileNotFoundError, ValueError):
        index = {}
    if index.get("groups") == sorted(g["groupId"] for g in groups):
        wanted = set(index["op"].get(number, []))
        return [g for g in groups if g["groupId"] in wanted]
    return groups  # no up-to-date index yet: check every set (slower)


def money(value):
    return "no price yet" if value is None else "$" + format(value, ",.2f")


def clean(text, size):
    return re.sub(r"[*_`~|<>@]", "", text)[:size]


def versions(number):
    """Every printing of a card number, with today's price (cheapest first)."""
    game = "op" if OP_NUMBER.fullmatch(number) else "ygo"
    found = []
    for g in groups_for(game, number):
        products = [p for p in tcg("/tcgplayer/%d/%d/products" % (GAMES[game], g["groupId"]))["results"]
                    if number_of(p) == number]
        if not products:
            continue
        prices, kind = group_prices(game, g["groupId"])
        for p in products:
            extra = {e["name"]: str(e["value"]) for e in p["extendedData"]}
            name = html.unescape(p["name"])
            tags = [t for t in re.findall(r"\(([^)]*)\)", name) if not re.fullmatch(r"\d+|[A-Z]+\d*-\d{3}", t)]
            for k, v in prices.items():
                if not re.fullmatch(r"%d\D*" % p["productId"], k):
                    continue
                if game == "ygo":
                    style = [extra.get("Rarity", "")] + ([kind[k]] if kind[k] not in ("Normal", "Unlimited") else [])
                else:
                    style = tags or ["Regular"]
                found.append({"key": k, "game": game, "gid": g["groupId"], "pid": p["productId"], "number": number,
                              "set": clean(g.get("abbreviation") or "", 20),
                              "name": clean(re.sub(r"\s*\(.*$", "", name).strip(), 60),
                              "label": clean(" · ".join(b for b in [g.get("abbreviation") or ""] + style if b), 80),
                              "style": clean(" · ".join(b for b in style if b), 60), "price": v})
    found.sort(key=lambda f: (f["price"] is None, f["price"] or 0))
    return found


# ---------- pictures (the approved Market Watch "hype" look) ----------

def picture_url(card):
    """The exact picture of this printing, or None. TCGplayer's own product picture first; a One Piece
    regular print may use Limitless (same art). Never a different version's picture."""
    import social
    url = social.card_url(card.get("pid"), "in_1000x1000")
    if url and social._loads(url):
        return url
    if card["game"] == "op" and card.get("style") == "Regular":
        url = "https://limitlesstcg.nyc3.cdn.digitaloceanspaces.com/one-piece/%s/%s_EN.webp" % (card["number"].split("-")[0], card["number"])
        if social._loads(url):
            return url
    return None


def _fit(text, size, room):
    return size if len(text) <= room else max(int(size * 0.45), int(size * room / len(text)))


def version_html(card, img, i, n):
    import render
    esc = render.esc
    price = money(card["price"]).upper()
    style = card["style"] or "Regular"
    title = "%s %s" % (card["name"], card["number"])
    body = """
<div class='top'><span class='chip'>Card Watch</span><span class='kicker'>Version %d of %d</span></div>
<div class='mega' style='top:120px;font-size:120px'>Price Check</div>
<div class='cardwrap' style='top:290px;margin-left:-245px;--h:680px;--ry:-10deg;--rz:2deg'><div class='card'><img src='%s'></div></div>
<div class='price' style='left:40px;top:640px'><div class='l' style='background:#5b6270'>SET</div><div class='v' style='font-size:%dpx'>%s</div><div class='d'>%s</div></div>
<div class='price' style='right:40px;top:640px'><div class='l' style='background:var(--c);color:#000'>TODAY</div><div class='v' style='font-size:%dpx'>%s</div><div class='d'>%s</div></div>
<div class='name' style='top:1000px;font-size:%dpx;white-space:nowrap'>%s</div>
<div class='pct' style='top:1070px'><span style='font-size:%dpx;color:#000'>%s</span></div>
<div class='legal'>Card image © %s · TCGplayer market prices via TCGCSV, a guide, not advice · Fan-made, not affiliated</div>
""" % (i, n, esc(img), _fit(card["set"], 58, 7), esc(card["set"]), "One Piece" if card["game"] == "op" else "Yu-Gi-Oh!",
       _fit(price, 58, 8), esc(price), datetime.now(NY).strftime("%b %-d"),
       _fit(title, 44, 40), esc(title), _fit(style, 96, 14), esc(style.upper()), render.GAME_ART[card["game"]])
    return render._hype(body, "#f2bb45", img)


def alert_html(card, img, then, now, then_day, now_day, word):
    import render
    pct = (now - then) / then * 100 if then else 0
    r = {"name": card["name"], "number": card["number"] + " · " + (card.get("style") or "Regular"),
         "before": then, "now": now, "percent": pct if pct else 0.0001}
    page = render.hype_card_html(r, 0, then_day, now_day, img, card["game"])
    page = re.sub(r"<span class='kicker'>#0 (RISER|DROP)</span>", "<span class='kicker'>%s</span>" % word, page)
    return page.replace(render.GAME_CHIP[card["game"]], "Card Watch")


def draw(pages):
    """HTML pages -> JPEG paths (None if the picture tool is missing or a picture didn't load)."""
    import render
    folder = tempfile.mkdtemp(prefix="cardwatch-")
    paths = [os.path.join(folder, "card-%d.jpg" % i) for i in range(len(pages))]
    try:
        return paths if render.render(pages, paths) else None
    except Exception as error:
        print("Card Watch: pictures failed (%s)." % str(error)[:120])
        return None


# ---------- what members type in their thread ----------

def rule_text(card):
    mode = card.get("mode", "pct")
    if mode == "any":
        return "every time it changes"
    if mode == "under":
        return "when it's under %s" % money(card["target"])
    if mode == "over":
        return "when it's over %s" % money(card["target"])
    return "when it moves %s%% or more" % format(card.get("pct", DEFAULT_PCT), "g")


def short(card):
    return "**%s** (%s, %s)" % (card["name"], card["number"], card.get("style") or card["label"])


HELP = "Type any card number here, like `OP05-119` or `RA01-EN001`. `list` shows your cards."
OPTIONS = "Want it different? Reply with any % you like (for example `8%`), `every change`, `under 40` or `over 100`."


def offer(person, uid, tid, number, ask=None):
    """Sends a picture of every version, each with a ✅ to tap. Returns the text reply (or None if done)."""
    try:
        found = versions(number)
    except (OSError, ValueError, KeyError):
        return "The price site isn't answering right now. Try again in a little while."
    if not found:
        return "I couldn't find **%s**. Check the number at the bottom of the card." % number
    shown = []
    for f in found:
        if len(shown) == MAX_VERSIONS:
            break
        img = picture_url(f)
        if img:
            shown.append((f, img))
    if not shown:
        return "I found **%s** but no exact picture of it yet. Try again tomorrow." % number
    extra = len(found) - len(shown)
    head = say(tid, uid, "**%s** · %s · %d version%s. Tap %s under the one you want to watch.%s" % (
        found[0]["name"], number, len(shown), "" if len(shown) == 1 else "s", OK,
        " (%d more without a picture yet.)" % extra if extra else ""))
    pages = [version_html(f, img, i + 1, len(shown)) for i, (f, img) in enumerate(shown)]
    paths = draw(pages)
    offers = person.setdefault("offers", {})
    for i, (f, img) in enumerate(shown):
        text = "`%d` %s · **%s**" % (i + 1, f["label"], money(f["price"]))
        msg = send_pictures(tid, uid, [paths[i]], text, ping=False) if paths else discord(
            "POST", "/channels/%s/messages" % tid, {"content": text, "allowed_mentions": {"parse": []}})
        discord("PUT", "/channels/%s/messages/%s/reactions/%s/@me" % (tid, msg["id"], urllib.parse.quote(OK)))
        offers[msg["id"]] = dict(f, t=int(time.time()), head=head.get("id", ""), ask=ask)
    return None


def add_card(person, f, msg=None):
    """(added?, reply). msg = the version picture the member ticked; it stays as their card in the thread."""
    cards = person.setdefault("cards", [])
    if any(c["key"] == f["key"] for c in cards):
        return False, "You're already watching %s." % short(f)
    if len(cards) >= MAX_CARDS:
        return False, ("You're watching %d cards, the most for now. Untick ✅ on a card you watch (or type `stop` "
                       "and its number) to make room." % MAX_CARDS)
    card = dict({k: v for k, v in f.items() if k not in ("t", "head", "ask")}, last=f["price"], now=f["price"],
                since=datetime.now(NY).strftime("%b %-d"), mode="pct", pct=DEFAULT_PCT, msg=msg)
    cards.append(card)
    return True, ("✅ Watching %s at %s.\nI'll ping you here %s.\n%s\n%s"
                  % (short(card), money(card["now"]), rule_text(card), OPTIONS, limit_text(cards)))


def limit_text(cards):
    left = MAX_CARDS - len(cards)
    return "📋 You're watching **%d of %d** cards (%s). Untick ✅ on a card's picture to stop watching it." % (
        len(cards), MAX_CARDS, "%d left" % left if left else "your list is full")


def forget(tid, card):
    """Owner, 2026-12-11: "When you uncheck a card, anything that's related to it should be removed from chat":
    its picture, the member's search, the confirmation, option changes and price alerts."""
    for mid in [card.get("msg")] + card.get("msgs", []):
        drop_message(tid, mid)


TOUCH = {}  # the card a member's last option message changed (so both messages go when it's unticked)


def drop_message(tid, mid):
    """Deletes one of the bot's messages in the thread (quietly, if it's already gone)."""
    if not mid:
        return
    try:
        discord("DELETE", "/channels/%s/messages/%s" % (tid, mid))
    except bot.BotError:
        pass


def handle(person, uid, tid, text, mid=None):
    """One message from a member, in their own thread. Returns the text reply (None if already answered)."""
    words = re.sub(r"\s+", " ", "".join(c for c in text if c.isprintable())).strip()[:60]
    low = words.lower().strip(" .!?")
    cards = person.setdefault("cards", [])
    m = re.fullmatch(r"([a-z0-9]{1,6}-[a-z]{0,2}\d{3}[a-z]?)", low.replace(" ", ""))
    if m:
        return offer(person, uid, tid, m.group(1).upper(), mid)
    m = re.fullmatch(r"(under|below|over|above) \$?(\d+(?:\.\d{1,2})?)", low)
    p = re.fullmatch(r"(\d+(?:\.\d+)?) ?%", low)
    if m or p or low in ("every change", "every", "any", "all changes"):
        if not cards:
            return "Add a card first. " + HELP
        card = cards[-1]
        TOUCH["card"] = card
        if m:
            card["mode"] = "under" if m.group(1) in ("under", "below") else "over"
            card["target"] = float(m.group(2))
            card["fired"] = False
        elif p:
            pct = float(p.group(1))
            if not 1 <= pct <= 100:
                return "Pick a number from 1% to 100%."
            card["mode"], card["pct"] = "pct", pct
        else:
            card["mode"] = "any"
        return "Done. %s: I'll ping you %s." % (short(card), rule_text(card))
    if low in ("list", "my list", "cards", "my cards"):
        if not cards:
            return "You're not watching any cards yet. " + HELP
        lines = ["`%d` %s · %s · %s" % (i + 1, short(c), money(c.get("now")), rule_text(c)) for i, c in enumerate(cards)]
        return "Your cards:\n%s\n%s" % ("\n".join(lines), limit_text(cards))
    m = re.fullmatch(r"(?:stop|remove|unwatch) (.+)", low)
    if m:
        what = m.group(1).strip()
        if what == "all":
            for c in cards:
                forget(tid, c)
            gone, cards[:] = len(cards), []
            return "Stopped all %d card(s)." % gone
        if re.fullmatch(r"\d{1,2}", what):
            i = int(what) - 1
            if 0 <= i < len(cards):
                c = cards.pop(i)
                forget(tid, c)
                return "Stopped %s." % short(c)
            return "Type `list` to see the numbers."
        keep = [c for c in cards if c["number"] != what.upper()]
        if len(keep) == len(cards):
            return "You're not watching %s. Type `list` to see your cards." % what.upper()
        for c in cards:
            if c not in keep:
                forget(tid, c)
        gone, cards[:] = len(cards) - len(keep), keep
        return "Stopped %s (%d version%s)." % (what.upper(), gone, "" if gone == 1 else "s")
    return "I didn't get that. " + HELP


# ---------- the channel, the 🔎 button and the threads ----------

def pinned_message():
    return {"embeds": [{
        "title": "🔎 Card Watch", "color": COLOR,
        "description": ("Watch the price of any **One Piece** or **Yu-Gi-Oh!** card. Only you can see it.\n\n"
                        "**1.** Tap 🔎 below. Your own private thread opens (just once, it stays yours).\n"
                        "**2.** Type a card number there anytime, like `OP05-119`, and tap ✅ under the version you want.\n\n"
                        "You'll get a ping with the card's picture when its price moves."),
        "footer": {"text": "One Piece & Yu-Gi-Oh! · prices update once a day"}}],
        "allowed_mentions": {"parse": []}}


WELCOME = ("this is your private **Card Watch** thread 🔎 Only you can see it, and it stays yours: come back anytime.\n\n"
           "**How to search a card**\n"
           "1. Type the number from the bottom of any **One Piece** or **Yu-Gi-Oh!** card, like `ST13-012`, `OP05-119` or `RA01-EN001`\n"
           "2. You'll get a picture of every version with today's price.\n"
           "3. Tap ✅ under the version you want to watch.\n\n"
           "Then you'll get a ping here when its price moves 5% or more. To change that, reply with any % you like "
           "(for example `8%`), `every change`, `under 40` or `over 100`.\n\nYou can watch up to 10 cards. To stop one, untick ✅ on its picture. `list` shows your cards.\n"
           "Answers take up to 20 minutes.")


def open_thread(state, uid):
    """The member's own private thread (made once, reused after)."""
    person = state["people"].setdefault(uid, {"cards": []})
    if person.get("thread"):
        try:
            say(person["thread"], uid, "your Card Watch is right here 👇 " + HELP)
            return person
        except bot.BotError:
            person.pop("thread")  # deleted by a mod: make a new one
    thread = discord("POST", "/channels/%s/threads" % state["channel"], {
        "name": "🔎 Card Watch", "type": 12, "invitable": False, "auto_archive_duration": 10080})
    person["thread"] = thread["id"]
    discord("PUT", "/channels/%s/thread-members/%s" % (thread["id"], uid))
    sent = say(thread["id"], uid, WELCOME).get("id", "")
    person["seen"] = sent if sent.isdigit() else "0"
    return person


def taps(state):
    """Members who tapped 🔎 since the last run."""
    base = "/channels/%s/messages/%s/reactions/%s" % (state["channel"], state["message"], urllib.parse.quote(EMOJI))
    users, after = [], "0"
    for _ in range(10):
        batch = bot.call("GET", base + "?limit=100&after=%s" % after)
        users += [u for u in batch if not u.get("bot")]
        if len(batch) < 100:
            break
        after = batch[-1]["id"]
    for u in users:
        try:
            discord("DELETE", base + "/" + u["id"])  # so they can tap again later
        except bot.BotError:
            if state["people"].get(u["id"], {}).get("thread"):
                continue
        try:
            open_thread(state, u["id"])
        except bot.BotError as error:
            print("Card Watch: could not open a thread (%s)." % error)
            return


def ticked(m):
    return any(r["emoji"].get("name") == OK and r.get("count", 0) >= 2 for r in m.get("reactions", []))


def picks(person, uid, tid):
    """✅ under the pictures (the bot's own ✅ counts 1, the member's makes 2). Owner, 2026-12-11: ticking a version
    deletes the other versions; unticking a watched card stops it and deletes its picture."""
    offers = person.setdefault("offers", {})
    cards = person.setdefault("cards", [])
    if not offers and not any(c.get("msg") for c in cards):
        return
    old = time.time() - OFFER_DAYS * 86400
    for mid in [m for m, f in offers.items() if f.get("t", 0) < old]:
        offers.pop(mid)
    recent = {m["id"]: m for m in bot.call("GET", "/channels/%s/messages?limit=100" % tid)}
    for card in [c for c in cards if c.get("msg")]:
        m = recent.get(card["msg"])
        if m is None:
            try:
                m = bot.call("GET", "/channels/%s/messages/%s" % (tid, card["msg"]))
            except bot.BotError:
                m = {}  # the picture is gone: treat it as unticked
        if not ticked(m):
            cards.remove(card)
            forget(tid, card)  # no reply: the thread stays neat
    for mid in list(offers):
        f = offers.get(mid)
        if not f or not ticked(recent.get(mid, {})):
            continue
        offers.pop(mid)
        added, reply = add_card(person, f, mid)
        if added:
            for other in [k for k, o in offers.items() if o.get("head") == f.get("head")]:
                offers.pop(other)
                drop_message(tid, other)
            drop_message(tid, f.get("head"))
        else:
            offers[mid] = f  # stays on offer: they can tick it again once there's room
            try:
                discord("DELETE", "/channels/%s/messages/%s/reactions/%s/%s" % (tid, mid, urllib.parse.quote(OK), uid))
            except bot.BotError:
                pass
        sent = say(tid, uid, reply)
        if added:
            cards[-1]["msgs"] = [x for x in (f.get("ask"), sent.get("id")) if x]


def read_threads(state):
    """New messages and ✅ taps in members' threads."""
    active = bot.call("GET", "/guilds/%s/threads/active" % bot.GUILD_ID).get("threads", [])
    latest = {t["id"]: t.get("last_message_id") or "0" for t in active if t.get("parent_id") == state["channel"]}
    done = 0
    for uid, person in state["people"].items():
        tid = person.get("thread")
        if not tid or done >= MAX_THREADS_PER_RUN:
            continue
        busy = False
        if int(latest.get(tid, "0")) > int(person.get("seen", "0")):
            busy = True
            msgs = bot.call("GET", "/channels/%s/messages?after=%s&limit=20" % (tid, person.get("seen", "0")))
            for m in sorted(msgs, key=lambda m: int(m["id"])):
                person["seen"] = max(person["seen"], m["id"], key=int)
                if m["author"].get("bot") or m["author"]["id"] != uid or m.get("type") not in (0, 19):
                    continue
                TOUCH.clear()
                reply = handle(person, uid, tid, m.get("content", ""), m["id"])
                if reply:
                    sent = say(tid, uid, reply)
                    if TOUCH.get("card"):
                        TOUCH["card"].setdefault("msgs", []).extend(x for x in (m["id"], sent.get("id")) if x)
        if person.get("offers") or any(c.get("msg") for c in person.get("cards", [])):
            busy = True
            picks(person, uid, tid)
        done += busy


def run():
    state = load()
    if not state.get("channel") or not state.get("message"):
        return  # not set up yet (setup() makes the channel)
    try:
        taps(state)
        read_threads(state)
    finally:
        save(state)


# ---------- daily alerts ----------

def due(card, new):
    """(kicker word, text line) when this member should hear about it, else None. Updates the card."""
    old = card.get("last")
    mode = card.get("mode", "pct")
    if new is None:
        return None
    if mode in ("under", "over"):
        hit = new <= card["target"] if mode == "under" else new >= card["target"]
        if hit and not card.get("fired"):
            card["fired"] = True
            return "Target hit", "🎯 %s is **%s** (your target: %s %s)" % (short(card), money(new), mode, money(card["target"]))
        if not hit:
            card["fired"] = False
        return None
    if old is None:
        card["last"] = new
        return "New price", "🆕 %s now has a price: **%s**" % (short(card), money(new))
    if new == old:
        return None
    change = (new - old) / old * 100 if old else 100
    if mode == "pct" and abs(change) < card.get("pct", DEFAULT_PCT):
        return None
    return ("Price up" if new > old else "Price down",
            "%s %s: %s → **%s** (%+.1f%%)" % ("📈" if new > old else "📉", short(card), money(old), money(new), change))


def alerts(force=False):
    state = load()
    stamp = tcg("/last-updated.txt", raw=True).strip()
    if stamp == state.get("stamp") and not force:
        return
    try:
        build_index()
    except (OSError, ValueError, KeyError) as error:
        print("Card Watch: the index will be tried again (%s)." % type(error).__name__)
    people = {u: p for u, p in state["people"].items() if p.get("cards") and p.get("thread")}
    prices = {}
    for game, gid in {(c["game"], c["gid"]) for p in people.values() for c in p["cards"]}:
        prices.update({(game, k): v for k, v in group_prices(game, gid)[0].items()})
    today = datetime.now(NY).strftime("%b %-d")
    sent = 0
    for uid, person in people.items():
        hits, pages = [], []
        for card in person["cards"]:
            new = prices.get((card["game"], card["key"]), card.get("now"))
            then, then_day = card.get("last"), card.get("since", "")
            card["now"] = new
            hit = due(card, new)
            if not hit:
                continue
            img = picture_url(card) if then is not None else None
            hits.append((card, hit[1], len(pages) if img else None))
            if img:
                pages.append(alert_html(card, img, then, new, then_day, today, hit[0]))
            if hit[0].startswith("Price"):
                card["last"], card["since"] = new, today
        if not hits:
            continue
        paths = draw(pages) if pages else None
        try:
            for card, line, page in hits:  # one message per card: unticking a card removes its own alerts
                text = "🔔 **Price update**\n" + line
                if paths and page is not None:
                    msg = send_pictures(person["thread"], uid, [paths[page]], text)
                else:
                    msg = say(person["thread"], uid, text)
                card.setdefault("msgs", []).append(msg.get("id"))
                sent += 1
        except bot.BotError as error:
            print("Card Watch: an alert will be retried (%s)." % error)
            save(state)
            return
    state["stamp"] = stamp
    save(state)
    print("Card Watch: %d alert message(s) for %d member(s)." % (sent, len(people)))


# ---------- one-time setup and going public (run on the Mac) ----------

VIEW, SEND, HISTORY, REACT, EMBED = 1 << 10, 1 << 11, 1 << 16, 1 << 6, 1 << 14
THREAD_SEND = 1 << 38
CATEGORY = "1575371549060370462"  # 💬 COMMUNITY


def app_id():
    return bot.call("GET", "/applications/@me")["id"]


def overwrites(public, me):
    """Hidden: only the owner (and the bot) see it. Public: members see the 🔎 message and tap it, but can't
    type there; they talk in their own private thread."""
    everyone = {"id": bot.GUILD_ID, "type": 0, "allow": "0", "deny": str(VIEW | SEND)}
    if public:
        everyone = {"id": bot.GUILD_ID, "type": 0, "allow": str(VIEW | HISTORY | THREAD_SEND), "deny": str(SEND)}
    return [everyone, {"id": me, "type": 1, "allow": str(VIEW | SEND | EMBED | HISTORY | THREAD_SEND | REACT), "deny": "0"}]


def setup():
    """Hidden #card-watch with the pinned how-to and the 🔎 button. Safe to run again."""
    state = load()
    me = app_id()
    if not state.get("channel"):
        state["channel"] = discord("POST", "/guilds/%s/channels" % bot.GUILD_ID, {
            "name": "card-watch", "type": 0, "parent_id": CATEGORY,
            "topic": "Watch any card's price. Only you can see your watchlist.",
            "permission_overwrites": overwrites(False, me)})["id"]
    path = "/channels/%s/messages" % state["channel"]
    if not state.get("message"):
        state["message"] = discord("POST", path, pinned_message())["id"]
    else:
        discord("PATCH", "%s/%s" % (path, state["message"]), pinned_message())
    discord("PUT", "/channels/%s/pins/%s" % (state["channel"], state["message"]))
    discord("PUT", "%s/%s/reactions/%s/@me" % (path, state["message"], urllib.parse.quote(EMOJI)))
    save(state)
    print("Card Watch is set up (hidden) in channel %s." % state["channel"])


def go_public():
    state = load()
    me = app_id()
    for o in overwrites(True, me):
        discord("PUT", "/channels/%s/permissions/%s" % (state["channel"], o.pop("id")), o)
    print("Card Watch is open to members.")


if __name__ == "__main__":
    {"setup": setup, "public": go_public, "alerts": lambda: alerts(force=True)}.get(
        sys.argv[1] if len(sys.argv) > 1 else "", run)()
