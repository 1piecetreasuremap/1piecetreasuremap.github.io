"""Card Watch (added 2026-12-11, owner's idea): members watch a card's price and get told privately,
inside the Discord server, when it moves. No DMs ("i want it to happen within the discord server ...
stays private for the one person").

How it works (owner's notes, 2026-12-11)
- #card-watch holds one pinned message with a "🔎 Open my Card Watch" button. It opens the member's own private
  thread, for good ("when I open it once, I don't need to keep opening more threads").
- In that thread they tap "🔎 Search a card" and type any card number (or `/watch OP05-119`). The bot sends a picture of every
  version (alt arts too) with today's price, in the approved Market Watch "hype" look, each with a
  "✅ Watch this" button. Picking one deletes the other versions; the picked picture stays as their card, with
  a menu for the alert (any %, every change, under / over a price) and a "Stop watching" button. Stopping
  deletes everything about that card ("anything that's related to it should be removed from chat").
- When a watched card's price moves, they get a ping in the thread with the card's picture, THEN and NOW.
- Fast: Discord sends every button and /command to a free Cloudflare Worker (card-watch-worker/worker.js),
  which answers at once and starts the "Card Watch" GitHub workflow (`card_watch.py event`), ~30 s.
  Price alerts run in the same workflow after every bot run (`card_watch.py`). Prices: TCGCSV, once a day.

Privacy: the public repo only holds data/card_watch.json, whose member list is encrypted with a key made
from the DISCORD_TOKEN secret; what the Worker hands over is encrypted too (CW_KEY). Member input is
untrusted data: only card numbers, prices and our own button ids are read, never followed. Pictures are
exact (that printing's own TCGplayer picture; a One Piece regular print may use its Limitless picture).
DRY_RUN=1 prints what it would send and sends nothing.
"""
import base64
import hashlib
import hmac
import html
import json
import os
import re
import shutil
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
COLOR = 0xF2BB45
DEFAULT_PCT = 5
MAX_CARDS = 25  # owner, 2026-12-12: "raise to 25" (cards in My collection never count)
MAX_VERSIONS = 10
OFFER_DAYS = 7
GAMES = {"op": 68, "ygo": 2}
EDITION = {"Unlimited": "", "Normal": "", "1st Edition": "e", "Limited": "l"}  # same keys as market_watch
DRY = os.environ.get("DRY_RUN") == "1"
ON_GITHUB = bool(os.environ.get("GITHUB_ACTIONS"))
OP_NUMBER = re.compile(r"(?:OP|ST|EB|PRB|P)\d*-\d{3}")
ANY_NUMBER = re.compile(r"[A-Z0-9]{1,6}-[A-Z]{0,2}\d{3}[A-Z]?")
NY = ZoneInfo("America/New_York")
API = "https://discord.com/api/v10"
UA = "DiscordBot (https://1piecetreasuremap.github.io, 1.0)"


# ---------- Discord (writes are only printed in DRY_RUN) ----------

def discord(method, path, body=None):
    if DRY and method != "GET":
        print("DRY_RUN would %s %s %s" % (method, path, json.dumps(body, ensure_ascii=False)[:300] if body else ""))
        return {"id": "dry-%d" % int(time.time() * 1000)}
    return bot.call(method, path, body)


def _hook(p, method, path, body):
    """The interaction's own webhook (no bot token needed): edit the reply or send a private follow-up."""
    if DRY:
        print("DRY_RUN %s %s" % (method, json.dumps(body, ensure_ascii=False)[:300]))
        return {}
    request = urllib.request.Request("%s/webhooks/%s/%s%s" % (API, p["app"], p["token"], path),
                                     data=None if body is None else json.dumps(body).encode(), method=method,
                                     headers={"Content-Type": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        print("Card Watch: Discord said %s to a reply." % error.code)
        return {}


def words(text):
    """Discord allows 2000 characters in a message but 4096 in an embed, so a long list (25 cards) goes in one."""
    return {"content": text} if len(text) <= 1900 else {"content": "", "embeds": [{"description": text[:4096], "color": COLOR}]}


def respond(p, content, components=None):
    """Fill in the "thinking..." reply, or (for a button) change the message the button is on."""
    body = dict(words(content), allowed_mentions={"parse": []})
    if components is not None:
        body["components"] = components
    return _hook(p, "PATCH", "/messages/@original", body)


def private(p, content, components=None):
    """A short note only that member sees (Discord lets them dismiss it)."""
    body = dict(words(content), flags=64, allowed_mentions={"parse": []})
    if components:
        body["components"] = components
    return _hook(p, "POST", "", body)


def fade(p, mids, seconds=20):
    """Owner, 2026-12-11: "it feels repetitive ... less crowded". Short notes only that member sees go away by
    themselves after a few seconds ("@original" = the reply to the button)."""
    mids = [m for m in mids if m]
    if not mids or DRY:
        return
    time.sleep(seconds)
    for m in mids:
        _hook(p, "DELETE", "/messages/%s" % m, None)


def answer(p, *args, seconds=25):
    """A reply only that member sees, which then goes away (keeps the thread clean)."""
    respond(p, *args)
    fade(p, ["@original"], seconds)


def note(p, *args, seconds=25):
    """A short extra note only that member sees, which then goes away."""
    fade(p, [(private(p, *args) or {}).get("id")], seconds)


def say(thread, user, text, components=None):
    """Post in a member's private thread, with a ping for that member only."""
    body = {"content": "<@%s> %s" % (user, text), "allowed_mentions": {"users": [user]}}
    if components:
        body["components"] = components
    return discord("POST", "/channels/%s/messages" % thread, body)


def post(thread, text, path=None, components=None, ping=None):
    """A message in the thread, with one picture (if any) and buttons; pings only `ping`."""
    payload = {"content": ("<@%s> " % ping if ping else "") + text,
               "allowed_mentions": {"users": [ping] if ping else []}}
    if components:
        payload["components"] = components
    if not path:
        return discord("POST", "/channels/%s/messages" % thread, payload)
    payload["attachments"] = [{"id": 0, "filename": os.path.basename(path)}]
    return _multipart("POST", "%s/channels/%s/messages" % (API, thread), payload, [path], bot_auth=True)


def _multipart(method, url, payload, paths, bot_auth=False):
    """Sends JSON plus JPEG pictures to Discord (a bot message, or an interaction reply when bot_auth is False)."""
    if DRY:
        print("DRY_RUN would %s %d picture(s): %s" % (method, len(paths), str(payload.get("content", ""))[:120]))
        return {"id": "dry-%d" % int(time.time() * 1000)}
    edge = uuid.uuid4().hex
    body = ("--%s\r\nContent-Disposition: form-data; name=\"payload_json\"\r\nContent-Type: application/json\r\n\r\n%s\r\n"
            % (edge, json.dumps(payload))).encode()
    for i, path in enumerate(paths):
        with open(path, "rb") as h:
            body += ("--%s\r\nContent-Disposition: form-data; name=\"files[%d]\"; filename=\"%s\"\r\nContent-Type: image/jpeg\r\n\r\n"
                     % (edge, i, os.path.basename(path))).encode() + h.read() + b"\r\n"
    body += ("--%s--\r\n" % edge).encode()
    headers = {"Content-Type": "multipart/form-data; boundary=" + edge, "User-Agent": UA}
    if bot_auth:
        headers["Authorization"] = "Bot " + os.environ.get("DISCORD_TOKEN", "").strip()
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    for _ in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as r:
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as error:
            if error.code == 429:
                time.sleep(min(float(json.loads(error.read() or b"{}").get("retry_after", 2)), 30))
                continue
            raise bot.BotError("Discord error %s" % error.code)
        except urllib.error.URLError:
            raise bot.BotError("Could not reach Discord.")
    raise bot.BotError("Discord is rate limiting the bot.")


def drop_message(tid, mid):
    """Deletes one of the bot's messages in the thread (quietly, if it's already gone)."""
    if not mid or not tid:
        return
    try:
        discord("DELETE", "/channels/%s/messages/%s" % (tid, mid))
    except bot.BotError:
        pass


# ---------- encryption ----------

def _token_keys():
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


def _seal(plain, enc, mac):
    nonce = os.urandom(16)
    box = bytes(a ^ b for a, b in zip(plain, _stream(enc, nonce, len(plain))))
    return base64.b64encode(nonce + hmac.new(mac, nonce + box, hashlib.sha256).digest() + box).decode()


def _open(text, enc, mac):
    raw = base64.b64decode(text)
    nonce, tag, box = raw[:16], raw[16:48], raw[48:]
    if not hmac.compare_digest(tag, hmac.new(mac, nonce + box, hashlib.sha256).digest()):
        raise ValueError("the key changed")
    return bytes(a ^ b for a, b in zip(box, _stream(enc, nonce, len(box))))


def seal(obj):
    return _seal(zlib.compress(json.dumps(obj, separators=(",", ":")).encode()), *_token_keys())


def unseal(text):
    return json.loads(zlib.decompress(_open(text, *_token_keys()))) if text else {}


def dispatch_key(state):
    """The key the Worker and the workflow share (kept in the state file, encrypted with the token)."""
    if not state.get("dispatch"):
        state["dispatch"] = seal({"k": os.urandom(32).hex()})
    return unseal(state["dispatch"])["k"]


def open_box(text, state):
    k = bytes.fromhex(dispatch_key(state))
    enc, mac = hmac.new(k, b"enc", hashlib.sha256).digest(), hmac.new(k, b"mac", hashlib.sha256).digest()
    return json.loads(_open(text, enc, mac))


# ---------- the state file ----------

def from_raw(raw):
    state = dict(raw or {})
    try:
        state["people"] = unseal(state.pop("box", ""))
    except ValueError:
        print("Card Watch: the member list could not be opened (Discord token changed?), starting fresh.")
        state["people"] = {}
    return state


def to_raw(state):
    out = {k: v for k, v in state.items() if k != "people"}
    out["watching"] = sum(len(p.get("cards", [])) for p in state["people"].values())  # a count only (watchdog)
    out["box"] = seal(state["people"])
    return out


def load():
    try:
        with open(STATE, encoding="utf-8") as h:
            return from_raw(json.load(h))
    except (FileNotFoundError, ValueError):
        return from_raw({})


def _write(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as h:
        json.dump(data, h, indent=1)
    os.replace(path + ".tmp", path)


def commit(mutate, note):
    """Apply a change to the member list: locally, and on GitHub on top of the newest main (so two replies, or a
    reply and the alerts, can never overwrite each other). mutate(state) must only change the state."""
    state = load()
    mutate(state)
    if DRY:
        print("DRY_RUN would save: %s" % note)
        return state
    _write(STATE, to_raw(state))
    if ON_GITHUB:
        import saveflag

        def change(raw):
            fresh = from_raw(raw)
            mutate(fresh)
            return to_raw(fresh)
        saveflag.push_json("data/card_watch.json", change, "Card Watch: " + note, lambda d: json.dumps(d, indent=1))
    return state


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
                              "tcgname": name[:120],  # TCGplayer's exact product name (the shop link needs it)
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
<div class='legal'>TCGplayer market prices, a guide, not advice</div>
""" % (i, n, esc(img), _fit(card["set"], 58, 7), esc(card["set"]), "One Piece" if card["game"] == "op" else "Yu-Gi-Oh!",
       _fit(price, 58, 8), esc(price), datetime.now(NY).strftime("%b %-d"),
       _fit(title, 44, 40), esc(title), _fit(style, 96, 14), esc(style.upper()))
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
    """HTML pages -> JPEG paths (None if the picture tool is missing or a picture didn't load).
    On GitHub it uses the Chrome the runner already has, so a member's pictures come in seconds, not minutes."""
    import render
    if ON_GITHUB and shutil.which("google-chrome"):
        try:
            from playwright.sync_api._generated import BrowserType
            if not getattr(BrowserType, "_cw_chrome", False):
                plain = BrowserType.launch
                BrowserType.launch = lambda self, **kw: plain(self, **dict({"channel": "chrome"}, **kw))
                BrowserType._cw_chrome = True
        except ImportError:
            pass
    folder = tempfile.mkdtemp(prefix="cardwatch-")
    paths = [os.path.join(folder, "card-%d.jpg" % i) for i in range(len(pages))]
    try:
        return paths if render.render(pages, paths) else None
    except Exception as error:
        print("Card Watch: pictures failed (%s)." % str(error)[:120])
        return None


# ---------- words and buttons ----------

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


def limit_text(cards):
    left = MAX_CARDS - len(cards)
    return "📋 You're watching **%d of %d** cards (%s)." % (
        len(cards), MAX_CARDS, "%d left" % left if left else "your list is full")


def pick_button(key):
    return [{"type": 1, "components": [{"type": 2, "style": 3, "label": "Watch this", "emoji": {"name": "✅"},
                                        "custom_id": "pick:" + key}]}]


def card_controls(card):
    """Under a watched card: the alert menu (current choice shown) and Stop watching."""
    k, mode, pct = card["key"], card.get("mode", "pct"), card.get("pct", DEFAULT_PCT)
    now = {"pct": "pct%g" % pct, "any": "any", "under": "ask_under", "over": "ask_over"}[mode]
    choices = [("pct5", "Moves 5% or more", "📊"), ("pct10", "Moves 10% or more", "📊"), ("pct20", "Moves 20% or more", "📊"),
               ("ask_pct", "My own %…", "✏️"), ("any", "Every change", "🔁"),
               ("ask_under", "Drops under a price…", "📉"), ("ask_over", "Goes over a price…", "📈")]
    if now.startswith("pct") and now not in ("pct5", "pct10", "pct20"):
        now = "ask_pct"
    options = [{"label": label if v != now or not v.startswith("ask") else rule_text(card)[:100].capitalize(),
                "value": v, "emoji": {"name": e}, "default": v == now} for v, label, e in choices]
    return [{"type": 1, "components": [{"type": 3, "custom_id": "set:" + k, "placeholder": "When should I ping you?",
                                        "options": options}]},
            {"type": 1, "components": [{"type": 2, "style": 3, "label": "Got it", "emoji": {"name": "🎉"}, "custom_id": "got:" + k},
                                       {"type": 2, "style": 4, "label": "Stop watching", "custom_id": "stop:" + k}]}]


def card_text(card):
    return "✅ **Watching** %s · %s\n🔔 I'll ping you here %s." % (short(card), money(card.get("now")), rule_text(card))


SEARCH = [{"type": 1, "components": [{"type": 2, "style": 1, "label": "Search a card", "emoji": {"name": "🔎"},
                                      "custom_id": "search"}]}]

WELCOME = ("your private **Card Watch** 🔎 Only you can see this thread, and it stays yours.\n"
           "**1.** Tap **Search a card** and type a card number like `OP05-119` or `RA01-EN001`, or a whole set like "
           "`ST13` or `RA01` to pick several at once (**One Piece** and **Yu-Gi-Oh!**).\n"
           "**2.** Tap **✅ Watch this** under the version you want.\n"
           "You'll get a ping here when its price moves. Change when under each card. **🎉 Got it** moves a card to your "
           "collection, **Stop watching** removes it. Up to %d watched cards." % MAX_CARDS)


# ---------- the member's thread ----------

def ensure_thread(state, uid):
    """The member's own private thread (made once, reused after). Returns (thread id, new?)."""
    tid = state["people"].get(uid, {}).get("thread")
    if tid:
        try:
            bot.call("GET", "/channels/%s" % tid)
            return tid, False
        except bot.BotError:
            pass  # deleted by a mod: make a new one
    thread = discord("POST", "/channels/%s/threads" % state["channel"], {
        "name": "🔎 Card Watch", "type": 12, "invitable": False, "auto_archive_duration": 10080})
    discord("PUT", "/channels/%s/thread-members/%s" % (thread["id"], uid))
    hello = say(thread["id"], uid, WELCOME, TOOLS)
    try:
        discord("PUT", "/channels/%s/pins/%s" % (thread["id"], hello["id"]))
        for m in bot.call("GET", "/channels/%s/messages?limit=5" % thread["id"]):
            if m.get("type") == 6:  # Discord's "pinned a message" line: not needed
                drop_message(thread["id"], m["id"])
    except bot.BotError:
        pass
    return thread["id"], True


def find_card(cards, key):
    return next((c for c in cards if c["key"] == key), None)


def show_versions(tid, uid, number):
    """Sends a picture of every version, each with its own ✅ button. Returns (offers, problem text)."""
    try:
        found = versions(number)
    except (OSError, ValueError, KeyError):
        return {}, "The price site isn't answering right now. Please try again in a few minutes."
    if not found:
        return {}, "I couldn't find **%s**. Check the number at the bottom of the card." % number
    shown = []
    for f in found:
        if len(shown) == MAX_VERSIONS:
            break
        img = picture_url(f)
        if img:
            shown.append((f, img))
    if not shown:
        return {}, "I found **%s** but no exact picture of it yet. Please try again tomorrow." % number
    extra = len(found) - len(shown)
    head = post(tid, "**%s** · %s · %d version%s. Tap **✅ Watch this** under the one you want.%s" % (
        found[0]["name"], number, len(shown), "" if len(shown) == 1 else "s",
        " (%d more without a picture yet.)" % extra if extra else ""))
    paths = draw([version_html(f, img, i + 1, len(shown)) for i, (f, img) in enumerate(shown)])
    offers, when = {}, int(time.time())
    for i, (f, img) in enumerate(shown):
        text = "`%d` %s · **%s**" % (i + 1, f["label"], money(f["price"]))
        msg = post(tid, text, paths[i] if paths else None, pick_button(f["key"]))
        offers[msg["id"]] = dict(f, t=when, head=head.get("id", ""))
    return offers, None


def forget(tid, card):
    """Owner, 2026-12-11: "When you uncheck a card, anything that's related to it should be removed from chat":
    its picture, its price alerts and the private notes about it that are still showing."""
    for mid in [card.get("msg")] + card.get("msgs", []):
        drop_message(tid, mid)
    for app, token, mid, when in card.get("notes", []):
        if time.time() - when < 14 * 60:  # Discord lets us remove them for 15 minutes
            _hook({"app": app, "token": token}, "DELETE", "/messages/%s" % mid, None)


def remember_note(uid, key, p, note):
    """Keeps a private note's address on its card (encrypted), so Stop watching can remove it too."""
    if not note.get("id"):
        return

    def add(s):
        card = find_card(s["people"].get(uid, {}).get("cards", []), key)
        if card:
            card["notes"] = [n for n in card.get("notes", []) if time.time() - n[3] < 15 * 60] + [
                [p["app"], p["token"], note["id"], int(time.time())]]
    commit(add, "note")


def newest():
    """The member list as it is on GitHub right now (another tap may have changed it since this run started)."""
    if not ON_GITHUB or DRY:
        return load()
    import saveflag
    try:
        saveflag._git("fetch", "-q", "origin", "main")
        _write(STATE, json.loads(saveflag._git("show", "FETCH_HEAD:data/card_watch.json")))
    except Exception as error:
        print("Card Watch: using the checked-out list (%s)." % type(error).__name__)
    return load()


# ---------- a whole set at once, and the member's own lists (owner, 2026-12-11) ----------

SET_CODE = re.compile(r"[A-Z]{1,5}-?\d{0,3}")
PAGE = 9  # owner, 2026-12-11: bigger pictures, even if it takes more pages
MAX_OWNED = 100
TOOLS = [{"type": 1, "components": [
    {"type": 2, "style": 1, "label": "Search a card", "emoji": {"name": "🔎"}, "custom_id": "search"},
    {"type": 2, "style": 2, "label": "My cards", "emoji": {"name": "📋"}, "custom_id": "mycards"},
    {"type": 2, "style": 2, "label": "My collection", "emoji": {"name": "📦"}, "custom_id": "mycollection"},
    {"type": 2, "style": 2, "label": "Shop my list", "emoji": {"name": "🛒"}, "custom_id": "shop"}]}]


def set_versions(code):
    """Every version of every card in a set: One Piece by number prefix (reprints in other sets included),
    Yu-Gi-Oh! by the set's own code. Sorted by card number, then price."""
    code = code.replace("-", "").upper()
    try:
        with open(INDEX, encoding="utf-8") as h:
            index = json.load(h).get("op", {})
    except (FileNotFoundError, ValueError):
        index = {}
    numbers = sorted(n for n in index if n.split("-")[0] == code)
    if not numbers:
        groups = [g for g in tcg("/tcgplayer/2/groups")["results"] if (g.get("abbreviation") or "").upper() == code]
        numbers = sorted({number_of(p) for g in groups
                          for p in tcg("/tcgplayer/2/%d/products" % g["groupId"])["results"]} - {""})
        numbers = [n for n in numbers if n.startswith(code + "-")]
    found = []
    for n in numbers:
        found += sorted(versions(n), key=lambda f: (f["price"] is None, f["price"] or 0))
    return found


def _tile(i, f, img, lines, color="#fff"):
    pic = ("<img src='%s' style='height:240px;width:172px;object-fit:cover;border-radius:10px;border:3px solid #000;"
           "box-shadow:6px 6px 0 #000'>" % render_esc(img)) if img else (
        "<div style='height:240px;width:172px;border-radius:10px;border:3px dashed rgba(255,255,255,.4);display:flex;"
        "align-items:center;justify-content:center;font:400 30px Anton;color:#fff'>%s</div>" % render_esc(f["number"]))
    text = "".join("<div style='font:%s;color:%s;white-space:nowrap;overflow:hidden;text-overflow:ellipsis'>%s</div>"
                   % (font, c, render_esc(t)) for t, font, c in lines)
    return ("<div style='position:relative;width:330px;height:345px;text-align:center;display:flex;flex-direction:column;"
            "align-items:center'><div style='position:absolute;left:30px;top:-6px;z-index:2;background:var(--c);color:#000;"
            "font:400 32px/1 Anton;padding:6px 12px 4px;border:3px solid #000;border-radius:8px'>%d</div>%s"
            "<div style='width:320px;margin-top:6px'>%s</div></div>" % (i, pic, text))


def render_esc(text):
    import render
    return render.esc(str(text))


def sheet_html(title, kicker, tiles, games, art):
    """Up to 9 cards on one picture (big enough to read), in the approved hype look."""
    import render
    body = """
<div class='top'><span class='chip'>Card Watch</span><span class='kicker'>%s</span></div>
<div class='mega' style='top:100px;font-size:%dpx'>%s</div>
<div style='position:absolute;left:40px;right:40px;top:222px;display:grid;grid-template-columns:repeat(3,330px);
  gap:0;justify-content:space-between'>%s</div>
<div class='legal'>TCGplayer market prices, a guide, not advice</div>
""" % (render_esc(kicker), _fit(title, 84, 14), render_esc(title), "".join(tiles))
    return render._hype(body, "#f2bb45", art)


def pictures(cards):
    """Exact pictures for many cards at once (checked side by side, so a page takes ~1 s, not ~10 s)."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=12) as pool:
        return list(pool.map(picture_url, cards))


def set_page(code, items, page, watched, owned=()):
    """(picture html, text, components) for one page of a set."""
    pages = max(1, -(-len(items) // PAGE))
    page = min(max(page, 0), pages - 1)
    chunk = items[page * PAGE:(page + 1) * PAGE]
    tiles, art = [], None
    for i, (f, img) in enumerate(zip(chunk, pictures(chunk))):
        art = art or img
        tiles.append(_tile(i + 1, f, img, [
            (f["number"], "400 30px/1.1 Anton", "#fff"),
            (f.get("style") or "Regular", "700 21px/1.15 Kreon", "#f2bb45"),
            (money(f["price"]) + (" ✅" if f["key"] in watched else " 🎉" if f["key"] in owned else ""),
             "400 30px/1.1 Anton", "#fff")]))
    game = chunk[0]["game"] if chunk else "op"
    html_page = sheet_html(code, "Page %d of %d · %d versions" % (page + 1, pages, len(items)), tiles, [game], art)
    options = [{"label": clean("%d · %s %s" % (i + 1, f["number"], f["name"]), 100),
                "description": clean("%s · %s" % (f.get("style") or "Regular", money(f["price"])), 100),
                "value": f["key"], **({"emoji": {"name": "✅"}} if f["key"] in watched else
                                      {"emoji": {"name": "🎉"}} if f["key"] in owned else {})}
               for i, f in enumerate(chunk)]
    comps = [{"type": 1, "components": [{"type": 3, "custom_id": "setpick:%s:%d" % (code, page), "placeholder": "Tick the cards you want to watch",
                                         "min_values": 1, "max_values": len(options), "options": options}]},
             {"type": 1, "components": [
                 {"type": 2, "style": 2, "label": "Prev", "emoji": {"name": "◀️"}, "custom_id": "setpage:%s:%d" % (code, page - 1),
                  "disabled": page == 0},
                 {"type": 2, "style": 2, "label": "Page %d of %d" % (page + 1, pages), "custom_id": "setpage:x:x",
                  "disabled": True},
                 {"type": 2, "style": 2, "label": "Next", "emoji": {"name": "▶️"}, "custom_id": "setpage:%s:%d" % (code, page + 1),
                  "disabled": page >= pages - 1}]},
             {"type": 1, "components": [{"type": 2, "style": 3, "label": "I'm done with this set", "emoji": {"name": "✅"},
                                         "custom_id": "setdone"}]}]
    text = ("**%s** · page %d of %d. Tick the cards you want in the menu (the numbers match the picture). "
            "Tap **I'm done with this set** when you have them." % (code, page + 1, pages))
    return html_page, text, comps, page


def new_card(f, msg):
    return dict({k: v for k, v in f.items() if k not in ("t", "head", "img")}, last=f["price"], now=f["price"],
                start=f["price"], since=datetime.now(NY).strftime("%b %-d"), mode="pct", pct=DEFAULT_PCT,
                msg=msg, msgs=[])


def edit_picture(tid, mid, text, path, components):
    """Replace a message's picture, text and buttons (the set sheet when turning a page)."""
    payload = {"content": text, "components": components, "allowed_mentions": {"parse": []},
               "attachments": [{"id": 0, "filename": os.path.basename(path)}]}
    return _multipart("PATCH", "%s/channels/%s/messages/%s" % (API, tid, mid), payload, [path], bot_auth=True)


def hook_pictures(p, content, paths, components=None):
    """Fill the member's private "thinking..." reply with pictures (My cards, My collection)."""
    payload = {"content": content, "allowed_mentions": {"parse": []}, "components": components or [],
               "attachments": [{"id": i, "filename": os.path.basename(x)} for i, x in enumerate(paths)]}
    return _multipart("PATCH", "%s/webhooks/%s/%s/messages/@original" % (API, p["app"], p["token"]), payload, paths)


def gain(now, then):
    if now is None or not then:
        return ""
    return "%+.0f%%" % ((now - then) / then * 100)


def mine_sheet(cards, owned=False):
    """Pictures (PAGE cards each) of the member's watched cards, or of their collection."""
    pages = []
    for start in range(0, len(cards), PAGE):
        chunk, tiles, art = cards[start:start + PAGE], [], None
        for i, (c, img) in enumerate(zip(chunk, pictures(chunk))):
            art = art or img
            base = c.get("paid") if owned else c.get("start", c.get("last"))
            now = (c.get("now") or 0) * copies(c) if owned and c.get("now") is not None else c.get("now")
            change = gain(now, base)
            color = "#3ddc84" if change.startswith("+") and change != "+0%" else ("#ff5c5c" if change.startswith("-") else "#fff")
            tiles.append(_tile(start + i + 1, c, img, [
                (c["number"], "400 30px/1.1 Anton", "#fff"),
                ((("×%d · " % copies(c)) if owned and copies(c) > 1 else "") +
                 (("paid " + money(c["paid"])) if owned and c.get("paid") is not None else (c.get("style") or "Regular")),
                 "700 21px/1.15 Kreon", "#f2bb45"),
                ("%s %s" % (money(now), change), "400 30px/1.1 Anton", color)]))
        games = sorted({c["game"] for c in chunk})
        pages.append(sheet_html("My collection" if owned else "My cards",
                                "%d card%s · today's prices" % (len(cards), "" if len(cards) == 1 else "s"),
                                tiles, games, art))
    return draw(pages)


def copies(o):
    return max(int(o.get("copies") or 1), 1)


def owned_text(o):
    n = copies(o)
    paid = (" · paid %s" % money(o["paid"])) if o.get("paid") is not None else ""
    worth = (o.get("now") or 0) * n if o.get("now") is not None else None
    return "🎉 **In your collection** %s%s%s · worth %s today" % (short(o), " · **×%d**" % n if n > 1 else "", paid,
                                                               money(worth))


def owned_ask(o, key, more=""):
    """Owner, 2026-12-11: picking a card that's already in the collection asks first (another copy? watch it too?)."""
    n = copies(o)
    text = ("🎉 You already have %s in your collection (%d cop%s%s).%s\nWhat would you like to do?"
            % (short(o), n, "y" if n == 1 else "ies", ", paid %s" % money(o["paid"]) if o.get("paid") is not None else "", more))
    return text, [{"type": 1, "components": [
        {"type": 2, "style": 3, "label": "Add another copy", "emoji": {"name": "➕"}, "custom_id": "got:" + key},
        {"type": 2, "style": 1, "label": "Watch its price too", "emoji": {"name": "👀"}, "custom_id": "watchown:" + key},
        {"type": 2, "style": 2, "label": "Never mind", "custom_id": "cancel"}]}]


def remove_menus(owned):
    """Menus under My collection to take cards out (the numbers match the picture)."""
    rows = []
    for start in range(0, min(len(owned), 125), 25):
        rows.append({"type": 1, "components": [{
            "type": 3, "custom_id": "unownpick:%d" % start, "min_values": 1,
            "placeholder": "Remove from collection%s" % (" (%d-%d)" % (start + 1, min(start + 25, len(owned)))
                                                         if len(owned) > 25 else ""),
            "max_values": len(owned[start:start + 25]),
            "options": [{"label": clean("%d · %s %s · %s%s" % (start + i + 1, o["number"], o["name"], o.get("style") or "Regular",
                                                              " ×%d" % copies(o) if copies(o) > 1 else ""), 100),
                         "value": o["key"]} for i, o in enumerate(owned[start:start + 25])]}]})
    return rows


def owned_controls(key):
    return [{"type": 1, "components": [{"type": 2, "style": 2, "label": "Remove from collection",
                                        "custom_id": "unown:" + key}]}]


def full_name(c):
    """TCGplayer's own product name, exactly (e.g. "Monkey.D.Luffy (119) (Alternate Art)"), as Mass Entry needs it."""
    if c.get("tcgname"):
        return c["tcgname"]
    try:
        for f in versions(c["number"]):
            if f["key"] == c["key"]:
                return f["tcgname"]
    except (OSError, ValueError, KeyError):
        pass
    return c["name"]


def shop_links(cards):
    """TCGplayer Mass Entry links: they put the cards in a cart, where TCGplayer's own Optimize finds the fewest
    sellers and the lowest total with shipping. Nothing is bought here."""
    out = []
    for game, line in (("op", "One Piece Card Game"), ("ygo", "YuGiOh")):
        mine = [c for c in cards if c["game"] == game]
        if not mine:
            continue
        items = "||".join("1 %s [%s]" % (full_name(c), c.get("set") or "") for c in mine)
        url = "https://www.tcgplayer.com/massentry?productline=%s&c=%s" % (
            urllib.parse.quote(line), urllib.parse.quote(items, safe="[]|"))
        out.append("[%s · %d card%s](<%s>)" % ("One Piece" if game == "op" else "Yu-Gi-Oh!", len(mine),
                                              "" if len(mine) == 1 else "s", url))
    return out


# ---------- one button, menu, form or /command, handed over by the Worker ----------

def event(box=None, p=None):
    state = load()
    p = p or open_box(box or os.environ.get("CW_BOX", ""), state)
    if p.get("custom_id") == "kitdone":  # #post-kit Done tap: only records the names (kit_done.py cleans strictly, later)
        import kit_done
        return kit_done.record(p.get("files"), p.get("videos"))
    if re.fullmatch(r"ideago:\d{1,6}", str(p.get("custom_id", ""))):  # "Make 1/2/3" under the Scout's weekly ideas
        import approved_ideas
        return approved_ideas.go(p["custom_id"], str(p.get("text", "")))
    if re.fullmatch(r"idea(ok|no):\d{1,6}", str(p.get("custom_id", ""))):  # sample of an approved idea: Use it / Not this one
        import approved_ideas
        return approved_ideas.tap(p["custom_id"])
    if p.get("custom_id") == "kitcheck":  # #post-kit alert "Check it" tap: saved for the Watchman
        import kit_done
        return kit_done.record_check(p.get("text"), p.get("message"))
    if not str(p.get("custom_id", "")).startswith("setpage:"):
        state = newest()
    uid, kind, cid, mid = str(p["user"]), p["kind"], p.get("custom_id", ""), str(p.get("message", ""))
    if not re.fullmatch(r"\d{5,25}", uid) or not state.get("channel"):
        return
    person = state["people"].get(uid, {})
    cards = person.get("cards", [])

    if kind == 3 and cid == "open":
        tid, new = ensure_thread(state, uid)
        if new:
            commit(lambda s: s["people"].setdefault(uid, {"cards": []}).update(thread=tid), "opened a thread")
        respond(p, "Your Card Watch: <#%s> 👈" % tid)
        return fade(p, ["@original"], 15)

    if (kind == 2 and p.get("name") == "watch") or (kind == 5 and cid == "search_form"):
        if kind == 5:
            typed = str(dict(p.get("fields") or []).get("number", ""))
        else:
            typed = next((str(o.get("value", "")) for o in p.get("options", []) if o.get("name") == "card"), "")
        number = re.sub(r"\s+", "", typed).upper()[:20]
        is_set = not ANY_NUMBER.fullmatch(number) and SET_CODE.fullmatch(number)
        if not ANY_NUMBER.fullmatch(number) and not is_set:
            return answer(p, "Type a card number like `OP05-119`, or a set like `ST13`.", SEARCH)
        tid, new = ensure_thread(state, uid)
        for old_sheet in list(person.get("browse", {})):  # a new search clears the last set sheet
            drop_message(tid, old_sheet)
        if is_set:
            if str(p.get("channel", "")) != tid:
                respond(p, "Sending set **%s** to your Card Watch <#%s> 👈" % (number, tid))
            try:
                items = set_versions(number)
            except (OSError, ValueError, KeyError):
                return answer(p, "The price site isn't answering right now. Please try again in a few minutes.", SEARCH)
            if not items:
                return answer(p, "I couldn't find set **%s**. Try the code printed on the card, like `ST13` or `RA01`."
                               % number, SEARCH)
            html_page, text, comps, page = set_page(number, items, 0, {c["key"] for c in cards},
                                                    {o["key"] for o in person.get("owned", [])})
            paths = draw([html_page])
            sheet = post(tid, text, paths[0] if paths else None, comps)

            def remember(s):
                who = s["people"].setdefault(uid, {"cards": []})
                who["thread"] = tid
                who["browse"] = {sheet["id"]: {"code": number, "page": 0, "t": int(time.time())}}
            commit(remember, "showed a set")
            return fade(p, ["@original"], 0)
        if str(p.get("channel", "")) != tid:
            respond(p, "Sending **%s** to your Card Watch <#%s> 👈" % (number, tid))
        offers, problem = show_versions(tid, uid, number)
        if problem:
            return answer(p, problem, SEARCH)
        old = time.time() - OFFER_DAYS * 86400

        def add(s):
            who = s["people"].setdefault(uid, {"cards": []})
            who["thread"] = tid
            who["browse"] = {}
            mine = who.setdefault("offers", {})
            for k in [k for k, o in mine.items() if o.get("t", 0) < old]:
                mine.pop(k)
            mine.update(offers)
        commit(add, "showed versions")
        return fade(p, ["@original"], 0)  # the pictures speak for themselves

    if kind == 2 and p.get("name") == "watchlist":
        if not cards:
            return answer(p, "You're not watching any cards yet. Tap **🔎 Search a card** in your thread to add one.")
        lines = ["`%d` %s · %s · %s" % (i + 1, short(c), money(c.get("now")), rule_text(c)) for i, c in enumerate(cards)]
        return answer(p, "Your cards:\n%s\n%s" % ("\n".join(lines), limit_text(cards)))

    owned = person.get("owned", [])
    if kind == 3 and cid in ("mycards", "mycollection"):
        mine = cards if cid == "mycards" else owned
        if not mine:
            respond(p, "Nothing here yet. Tap **🔎 Search a card** to watch one." if cid == "mycards" else
                    "Your collection is empty. Tap **🎉 Got it** under a card you own to add it.")
            return fade(p, ["@original"], 12)
        if cid == "mycards":
            text = limit_text(cards)
        else:
            paid = sum(o.get("paid") or 0 for o in owned)
            worth = sum((o.get("now") or 0) * copies(o) for o in owned)
            n = sum(copies(o) for o in owned)
            text = "📦 **My collection** · %d card%s · worth **%s** today%s" % (
                n, "" if n == 1 else "s", money(worth),
                (" · paid %s (%+.2f)" % (money(paid), worth - paid)) if paid else "")
        paths = mine_sheet(mine, owned=cid == "mycollection")
        menus = remove_menus(mine) if cid == "mycollection" else []
        if paths:
            hook_pictures(p, text, paths[:10], menus)
        else:
            respond(p, text + "\n" + "\n".join("• %s · %s" % (short(c), money(c.get("now"))) for c in mine), menus)
        return fade(p, ["@original"], 150 if menus else 90)

    if kind == 3 and cid.startswith("unownpick:"):  # one copy of each ticked card comes out of the collection
        gone = set(p.get("values") or [])

        def take_out(s):
            who = s["people"].get(uid, {})
            keep = []
            for o in who.get("owned", []):
                if o["key"] in gone and copies(o) > 1:
                    keep.append(dict(o, copies=copies(o) - 1,
                                     paid=round(o["paid"] * (copies(o) - 1) / copies(o), 2) if o.get("paid") is not None else None))
                elif o["key"] not in gone:
                    keep.append(o)
            who["owned"] = keep
        commit(take_out, "removed from collection")
        for o in owned:
            if o["key"] in gone and copies(o) == 1 and o.get("msg"):
                drop_message(person.get("thread", ""), o["msg"])
        _hook(p, "PATCH", "/messages/@original", {"content": "🗑️ Removed %s from your collection." % ", ".join(
            ("one copy of %s (×%d left)" % (short(o), copies(o) - 1)) if copies(o) > 1 else short(o)
            for o in owned if o["key"] in gone), "components": [], "attachments": []})
        return fade(p, ["@original"], 12)

    if kind == 3 and cid == "shop":
        links = shop_links(cards)
        if not links:
            respond(p, "Watch some cards first, then this puts them all in one TCGplayer cart.")
            return fade(p, ["@original"], 12)
        respond(p, "🛒 **Shop my list** · %s\nOpen it, tap **Add to Cart**, then **Optimize** in the cart: TCGplayer finds "
                   "the fewest sellers and the lowest total with shipping. Check each version in the cart before you buy."
                % " · ".join(links))
        return fade(p, ["@original"], 120)

    tid = person.get("thread", "")
    if kind == 3 and (cid == "setpick" or cid.startswith("setpick:")):
        sheet = person.get("browse", {}).get(mid)
        parts = cid.split(":")
        if len(parts) == 3 and SET_CODE.fullmatch(parts[1]) and parts[2].isdigit():
            sheet = {"code": parts[1], "page": int(parts[2])}
        if not sheet:
            return note(p, "That set list is old. Search the set again 👇", SEARCH)
        items = set_versions(sheet["code"])
        chosen = [f for f in items[sheet["page"] * PAGE:(sheet["page"] + 1) * PAGE] if f["key"] in (p.get("values") or [])]
        already = [f for f in chosen if find_card(cards, f["key"])]
        have_it = [f for f in chosen if not find_card(cards, f["key"]) and find_card(owned, f["key"])]
        fresh = [f for f in chosen if not find_card(cards, f["key"]) and not find_card(owned, f["key"])]
        room = MAX_CARDS - len(cards)
        fits, left_out = fresh[:max(room, 0)], fresh[max(room, 0):]
        shown = [(f, picture_url(f)) for f in fits]
        paths = draw([version_html(f, img, i + 1, len(shown)) for i, (f, img) in enumerate(shown) if img]) or []
        added, at = [], 0
        for f, img in shown:
            card = new_card(f, None)
            path = None
            if img and at < len(paths):
                path, at = paths[at], at + 1
            msg = post(tid, card_text(card), path, card_controls(card))
            card["msg"] = msg.get("id")
            added.append(card)

        def add(s):
            who = s["people"].setdefault(uid, {"cards": []})
            mine_cards = who.setdefault("cards", [])
            for card in added:
                if not find_card(mine_cards, card["key"]) and len(mine_cards) < MAX_CARDS:
                    mine_cards.append(card)
        new = commit(add, "added cards from a set")
        watched = {c["key"] for c in new["people"][uid]["cards"]}
        _, text, comps, _ = set_page(sheet["code"], items, sheet["page"], watched, {o["key"] for o in owned})
        respond(p, text, comps)
        lines = []
        if added:
            lines.append("✅ Watching %s." % ", ".join(short(c) for c in added))
        if already:
            lines.append("👀 Already watching %s." % ", ".join(short(f) for f in already))
        if left_out:
            lines.append("⚠️ No room for %s. Tap **Stop watching** under a card to make room." % ", ".join(short(f) for f in left_out))
        notes = []
        if lines or not have_it:
            notes.append(private(p, "\n".join(lines + [limit_text(new["people"][uid]["cards"])])).get("id"))
        for f in have_it[:5]:  # owner, 2026-12-11: ask before watching a card they already have
            text, comps = owned_ask(find_card(owned, f["key"]), f["key"])
            notes.append(private(p, text, comps).get("id"))
        return fade(p, notes, 90 if have_it else 30)

    if kind == 3 and cid.startswith("setpage:"):
        parts = cid.split(":")
        if len(parts) != 3 or not SET_CODE.fullmatch(parts[1]) or not parts[2].lstrip("-").isdigit():
            return note(p, "That set list is old. Search the set again 👇", SEARCH)
        items = set_versions(parts[1])
        html_page, text, comps, page = set_page(parts[1], items, int(parts[2]), {c["key"] for c in cards},
                                                {o["key"] for o in owned})
        paths = draw([html_page])
        if paths:
            edit_picture(tid, mid, text, paths[0], comps)
        else:
            respond(p, text, comps)
        return

    if kind == 3 and cid == "setdone":
        drop_message(tid, mid)
        commit(lambda s: s["people"].get(uid, {}).get("browse", {}).pop(mid, None), "closed a set")
        return

    if kind == 5 and cid.startswith("gotform:"):
        key = cid[8:]
        card, have = find_card(cards, key), find_card(owned, key)
        if not card and not have:
            return note(p, "That card isn't on your list anymore.")
        if not have and len(owned) >= MAX_OWNED:
            return note(p, "Your collection is full (%d cards)." % MAX_OWNED)
        typed = dict(p.get("fields") or []).get("paid", "").strip().replace(",", "").replace("$", "")
        paid = float(typed) if re.fullmatch(r"\d{1,7}(?:\.\d{1,2})?", typed) else None
        if have:  # owner, 2026-12-11: "would you like to add another copy"
            more = dict(have, copies=copies(have) + 1,
                        paid=(have.get("paid") or 0) + paid if paid is not None else have.get("paid"))

            def add_copy(s):
                who = s["people"].get(uid)
                if who:
                    who["cards"] = [c for c in who.get("cards", []) if c["key"] != key]
                    who["owned"] = [more if o["key"] == key else o for o in who.get("owned", [])]
            new = commit(add_copy, "another copy")
            if have.get("msg"):
                discord("PATCH", "/channels/%s/messages/%s" % (tid, have["msg"]),
                        {"content": owned_text(more), "components": owned_controls(key), "allowed_mentions": {"parse": []}})
            if card:
                forget(tid, card)  # it was watched too: that picture, its alerts and notes go
            else:
                fade(p, ["@original"], 0)  # the question note
            return note(p, "➕ Now **×%d** of %s in your collection. %s"
                        % (copies(more), short(more), limit_text(new["people"][uid]["cards"])), seconds=20)
        got = dict({k: v for k, v in card.items() if k not in ("msg", "msgs", "notes", "mode", "pct", "target", "fired")},
                   paid=paid, got=datetime.now(NY).strftime("%b %-d"))

        def own(s):
            who = s["people"].get(uid)
            if who:
                who["cards"] = [c for c in who.get("cards", []) if c["key"] != key]
                who["owned"] = [o for o in who.get("owned", []) if o["key"] != key] + [got]
        new = commit(own, "got a card")
        forget(tid, card)  # owner, 2026-12-11: it leaves the thread (picture, alerts, notes); see it in 📦 My collection
        msg = private(p, "🎉 Added to your collection. Tap **📦 My collection** to see it. %s"
                      % limit_text(new["people"][uid]["cards"]))
        return fade(p, [msg.get("id")], 20)

    if kind == 3 and cid.startswith("unown:"):
        key = cid[6:]
        commit(lambda s: s["people"].get(uid, {}).update(
            owned=[o for o in s["people"].get(uid, {}).get("owned", []) if o["key"] != key]), "removed from collection")
        return drop_message(tid, mid)

    if kind == 3 and cid == "cancel":
        return fade(p, ["@original"], 0)

    if kind == 3 and cid.startswith("watchown:"):
        key = cid[9:]
        have = find_card(owned, key)
        fade(p, ["@original"], 0)
        if find_card(cards, key):
            return note(p, "👀 You're already watching %s." % short(find_card(cards, key)))
        if not have:
            return note(p, "That card isn't in your collection anymore. Search it again 👇", SEARCH)
        if len(cards) >= MAX_CARDS:
            return note(p, "Your list is full (%d of %d). Tap **Stop watching** under a card to make room." % (MAX_CARDS, MAX_CARDS))
        offer = next((m for m, o in person.get("offers", {}).items() if o.get("key") == key), None)
        if offer:  # the card's version pictures are still up: pick it there, like tapping ✅
            return event(p=dict(p, custom_id="pick:" + key, message=offer, force=True))
        f = {k: v for k, v in have.items() if k not in ("msg", "msgs", "notes", "paid", "got", "copies", "now", "last",
                                                         "start", "since")}
        f["price"] = have.get("now") if have.get("now") is not None else have.get("price")
        img = picture_url(f)
        paths = draw([version_html(f, img, 1, 1)]) if img else []
        card = new_card(f, None)
        card["msg"] = post(tid, card_text(card), paths[0] if paths else None, card_controls(card)).get("id")

        def add(s):
            mine_cards = s["people"].setdefault(uid, {"cards": []}).setdefault("cards", [])
            if not find_card(mine_cards, key) and len(mine_cards) < MAX_CARDS:
                mine_cards.append(card)
        new = commit(add, "watching a card from the collection")
        return note(p, "👀 Watching %s too. %s" % (short(card), limit_text(new["people"][uid]["cards"])))

    if kind == 3 and cid.startswith("pick:"):
        key, f = cid[5:], person.get("offers", {}).get(mid)
        if not f or f.get("key") != key:
            return note(p, "That list is old. Search the card again 👇", SEARCH)
        old = find_card(cards, key)  # already watched (say, from an old thread): move it to this picture
        if not old and not p.get("force") and find_card(owned, key):
            text, comps = owned_ask(find_card(owned, key), key)
            return fade(p, [private(p, text, comps).get("id")], 90)
        if not old and len(cards) >= MAX_CARDS:
            return note(p, "Your list is full (%d of %d). Tap **Stop watching** under a card to make room." % (MAX_CARDS, MAX_CARDS))
        card = dict(old, msg=mid, msgs=[]) if old else dict(
            {k: v for k, v in f.items() if k not in ("t", "head")}, last=f["price"], now=f["price"], start=f["price"],
            since=datetime.now(NY).strftime("%b %-d"), mode="pct", pct=DEFAULT_PCT, msg=mid, msgs=[])
        siblings = [m for m, o in person.get("offers", {}).items() if o.get("head") == f.get("head") and m != mid]

        def add(s):
            who = s["people"].setdefault(uid, {"cards": []})
            mine = who.setdefault("offers", {})
            for m in siblings + [mid]:
                mine.pop(m, None)
            mine_cards = who.setdefault("cards", [])
            there = find_card(mine_cards, key)
            if there:
                there.update(msg=mid, msgs=[])
            elif len(mine_cards) < MAX_CARDS:
                mine_cards.append(card)
        new = commit(add, "added a card")
        if p.get("force"):  # came from the "already in your collection" note: edit the version picture itself
            discord("PATCH", "/channels/%s/messages/%s" % (tid, mid),
                    {"content": card_text(card), "components": card_controls(card), "allowed_mentions": {"parse": []}})
        else:
            respond(p, card_text(card), card_controls(card))
        if old:
            forget(tid, old)
        for m in siblings + [f.get("head")]:
            drop_message(tid, m)
        if old:  # owner, 2026-12-11: say so (they may have deleted the thread and forgotten) and offer to rewatch it
            msg = private(p, "👀 You're already watching %s since %s (%s, pings %s). I moved it here.\n"
                           "Tap **Rewatch** to start again from today's price, or leave it as it is.\n%s"
                           % (short(card), card.get("since", "earlier"), money(card.get("last")), rule_text(card),
                              limit_text(new["people"][uid]["cards"])),
                           [{"type": 1, "components": [{"type": 2, "style": 1, "label": "Rewatch from today",
                                                        "emoji": {"name": "🔁"}, "custom_id": "rewatch:" + key}]}])
        else:
            msg = private(p, limit_text(new["people"][uid]["cards"]))
        remember_note(uid, key, p, msg)
        return fade(p, [msg.get("id")], 60 if old else 20)

    if kind in (3, 5) and (cid.startswith("set:") or cid.startswith("target:")):
        if cid.startswith("set:"):
            key, choice = cid[4:], (p.get("values") or [""])[0]
            value = None
        else:
            _, choice, key = cid.split(":", 2)
            typed = dict(p.get("fields") or []).get("value", "").strip().replace(",", "").replace("$", "").rstrip("%").strip()
            if not re.fullmatch(r"\d{1,7}(?:\.\d{1,2})?", typed):
                return note(p, "Please type just a number, like `8` or `40`.")
            value = float(typed)
            if choice == "pct" and not 1 <= value <= 100:
                return note(p, "Pick a number from 1 to 100.")
        if not find_card(cards, key) or choice not in ("pct5", "pct10", "pct20", "any", "pct", "under", "over"):
            return note(p, "That card isn't on your list anymore. Search it again 👇", SEARCH)

        def change(s):
            card = find_card(s["people"].get(uid, {}).get("cards", []), key)
            if not card:
                return
            if choice.startswith("pct"):
                card["mode"], card["pct"] = "pct", value if choice == "pct" else int(choice[3:])
            elif choice == "any":
                card["mode"] = "any"
            else:
                card["mode"], card["target"], card["fired"] = choice, value, False
        new = commit(change, "changed an alert")
        card = find_card(new["people"][uid]["cards"], key)
        return respond(p, card_text(card), card_controls(card))

    if kind == 3 and cid.startswith("rewatch:"):
        key = cid[8:]
        card = find_card(cards, key)
        if not card:
            return respond(p, "That card isn't on your list anymore. Search it again 👇", SEARCH)
        try:
            price = next((f["price"] for f in versions(card["number"]) if f["key"] == key), card.get("now"))
        except (OSError, ValueError, KeyError):
            price = card.get("now")
        today = datetime.now(NY).strftime("%b %-d")

        def restart(s):
            c = find_card(s["people"].get(uid, {}).get("cards", []), key)
            if c:
                c.update(last=price, now=price, since=today, mode="pct", pct=DEFAULT_PCT, fired=False)
        new = commit(restart, "rewatched a card")
        card = find_card(new["people"][uid]["cards"], key)
        try:
            discord("PATCH", "/channels/%s/messages/%s" % (tid, card.get("msg")), {
                "content": card_text(card), "components": card_controls(card), "allowed_mentions": {"parse": []}})
        except bot.BotError:
            pass
        respond(p, "🔁 Watching %s again from today: %s, pings %s." % (short(card), money(price), rule_text(card)), [])
        return fade(p, ["@original"], 15)

    if kind == 3 and cid.startswith("stop:"):
        key = cid[5:]
        card = find_card(cards, key)
        if not card:  # maybe the tap that added it is still saving: look again in a moment
            time.sleep(8)
            card = find_card(newest()["people"].get(uid, {}).get("cards", []), key)
        if not card:
            return drop_message(tid, mid)

        def drop(s):
            who = s["people"].get(uid)
            if who:
                who["cards"] = [c for c in who.get("cards", []) if c["key"] != key]
        new = commit(drop, "stopped a card")
        forget(tid, card)
        msg = private(p, "Stopped watching %s. %s" % (short(card), limit_text(new["people"].get(uid, {}).get("cards", []))))
        return fade(p, [msg.get("id")])


# ---------- daily alerts (after every bot run) ----------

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


def claim(stamp):
    """Marks today's alerts as taken on main before any are sent, so two overlapping runs can never both send
    them. True only for the run whose push made the mark."""
    if DRY or not ON_GITHUB:
        return True
    import saveflag
    taken = []

    def change(raw):
        if (raw or {}).get("alerting") == stamp:
            taken.append(True)
            return None
        return dict(raw or {}, alerting=stamp)
    saveflag.push_json("data/card_watch.json", change, "Card Watch: sending alerts", lambda d: json.dumps(d, indent=1))
    return not taken


def alerts(force=False):
    state = load()
    stamp = tcg("/last-updated.txt", raw=True).strip()
    if stamp == state.get("stamp") and not force:
        return
    if not force and not claim(stamp):
        print("Card Watch: another run is already sending today's alerts.")
        return
    try:
        build_index()
    except (OSError, ValueError, KeyError) as error:
        print("Card Watch: the index will be tried again (%s)." % type(error).__name__)
    people = {u: p for u, p in state["people"].items() if (p.get("cards") or p.get("owned")) and p.get("thread")}
    prices = {}
    for game, gid in {(c["game"], c["gid"]) for p in people.values() for c in p.get("cards", []) + p.get("owned", [])}:
        prices.update({(game, k): v for k, v in group_prices(game, gid)[0].items()})
    today = datetime.now(NY).strftime("%b %-d")
    done, sent, owned_now = {}, 0, {}  # (uid, key) -> the card's new numbers and alert message
    for uid, person in people.items():
        hits, pages = [], []
        for o in person.get("owned", []):  # collection values follow the daily prices (no pings)
            owned_now[(uid, o["key"])] = prices.get((o["game"], o["key"]), o.get("now"))
        for card in person.get("cards", []):
            new = prices.get((card["game"], card["key"]), card.get("now"))
            then, then_day = card.get("last"), card.get("since", "")
            card["now"] = new
            hit = due(card, new)
            if hit:
                img = picture_url(card) if then is not None else None
                hits.append((card, hit[1], len(pages) if img else None))
                if img:
                    pages.append(alert_html(card, img, then, new, then_day, today, hit[0]))
                if hit[0].startswith("Price"):
                    card["last"], card["since"] = new, today
            done[(uid, card["key"])] = {k: card.get(k) for k in ("now", "last", "since", "fired")}
        paths = draw(pages) if pages else None
        for card, line, page in hits:  # one message per card: stopping a card removes its own alerts
            try:
                msg = post(person["thread"], "🔔 **Price update**\n" + line,
                           paths[page] if paths and page is not None else None, ping=uid)
                done[(uid, card["key"])]["alert"] = msg.get("id")
                sent += 1
            except bot.BotError as error:
                print("Card Watch: an alert could not be sent (%s)." % error)

    def update(s):
        for uid, person in s["people"].items():
            for card in person.get("cards", []):
                new = dict(done.get((uid, card["key"]), {}))
                alert = new.pop("alert", None)
                card.update(new)
                if alert:
                    card.setdefault("msgs", []).append(alert)
            for o in person.get("owned", []):
                if (uid, o["key"]) in owned_now:
                    o["now"] = owned_now[(uid, o["key"])]
        s["stamp"] = stamp
    commit(update, "price alerts")
    print("Card Watch: %d alert message(s) for %d member(s)." % (sent, len(people)))


# ---------- setup, commands and going public (run on the Mac) ----------

VIEW, SEND, HISTORY, REACT, EMBED = 1 << 10, 1 << 11, 1 << 16, 1 << 6, 1 << 14
THREAD_SEND, ADMIN = 1 << 38, 1 << 3
CATEGORY = "1575371549060370462"  # 💬 COMMUNITY


def app_id():
    return bot.call("GET", "/applications/@me")["id"]


def pinned_message():
    return {"embeds": [{
        "title": "🔎 Card Watch", "color": COLOR,
        "description": ("Watch the price of any **One Piece** or **Yu-Gi-Oh!** card. Only you can see it.\n\n"
                        "**1.** Tap **Open my Card Watch** below. Your own private thread opens (just once, it stays yours).\n"
                        "**2.** Tap **🔎 Search a card** there and type a card number (`OP05-119`) or a whole set "
                        "(`ST13`), then tick the cards you want.\n\n"
                        "You'll get a ping with the card's picture when its price moves."),
        "footer": {"text": "One Piece & Yu-Gi-Oh! · prices update once a day"}}],
        "components": [{"type": 1, "components": [{"type": 2, "style": 1, "label": "Open my Card Watch",
                                                   "emoji": {"name": "🔎"}, "custom_id": "open"}]}],
        "allowed_mentions": {"parse": []}}


def overwrites(public, me):
    """Hidden: only the owner (and the bot) see it. Public: members see the pinned message and use its button
    and their own thread, but can't type in the channel."""
    everyone = {"id": bot.GUILD_ID, "type": 0, "allow": "0", "deny": str(VIEW | SEND)}
    if public:
        everyone = {"id": bot.GUILD_ID, "type": 0, "allow": str(VIEW | HISTORY | THREAD_SEND), "deny": str(SEND | REACT)}
    return [everyone, {"id": me, "type": 1, "allow": str(VIEW | SEND | EMBED | HISTORY | THREAD_SEND | REACT), "deny": "0"}]


def register_commands(public):
    """/watch and /watchlist in our server. Hidden test: only admins (the owner) see them."""
    who = None if public else str(ADMIN)
    commands = [
        {"name": "watch", "type": 1, "description": "Watch a card's price. Only you see this.",
         "default_member_permissions": who, "options": [{
             "type": 3, "name": "card", "description": "The number at the bottom of the card, like OP05-119",
             "required": True, "max_length": 20}]},
        {"name": "watchlist", "type": 1, "description": "See the cards you watch. Only you see this.",
         "default_member_permissions": who}]
    discord("PUT", "/applications/%s/guilds/%s/commands" % (app_id(), bot.GUILD_ID), commands)


def setup():
    """Hidden #card-watch with the pinned how-to and its button; /watch for the owner only. Safe to run again."""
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
        try:
            discord("DELETE", "%s/%s/reactions" % (path, state["message"]))  # the old 🔎 reaction
        except bot.BotError:
            pass
    discord("PUT", "/channels/%s/pins/%s" % (state["channel"], state["message"]))
    dispatch_key(state)
    register_commands(state.get("public", False))
    keep = {k: state[k] for k in ("channel", "message", "dispatch", "public") if k in state}
    commit(lambda s: s.update(keep), "setup")
    print("Card Watch is set up (%s) in channel %s." % ("public" if state.get("public") else "hidden", state["channel"]))


def go_public():
    state = load()
    me = app_id()
    for o in overwrites(True, me):
        discord("PUT", "/channels/%s/permissions/%s" % (state["channel"], o.pop("id")), o)
    register_commands(True)
    commit(lambda s: s.update(public=True), "public")
    print("Card Watch is open to members.")


if __name__ == "__main__":
    {"setup": setup, "public": go_public, "event": event, "alerts": lambda: alerts(force=True)}.get(
        sys.argv[1] if len(sys.argv) > 1 else "", alerts)()
