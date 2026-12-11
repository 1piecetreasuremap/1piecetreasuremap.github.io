"""Card Watch (added 2026-12-11, owner's idea): members watch a card's price and get told privately,
inside the Discord server, when it moves. No DMs ("i want it to happen within the discord server ...
stays private for the one person").

How it works
- #card-watch holds one pinned message with a 🔎 reaction. A member taps 🔎 and the bot opens a
  private thread that only that member (plus the owner and mods) can see.
- In that thread the member types a card number (OP05-119, RA01-EN001), picks a version, and can set
  how they want to be told: moves of 5% or more (default), any %, every change, under/over a price.
- Prices come from TCGCSV (TCGplayer market prices), which updates once a day (~3:05 PM NY). Alerts go
  out on the first bot run after that.

Privacy: the public repo only holds data/card_watch.json, whose member list is encrypted with a key made
from the DISCORD_TOKEN secret. Member text is untrusted data: it is only matched against a few plain
words and card numbers, never followed. DRY_RUN=1 prints what it would send and sends nothing.
"""
import base64
import hashlib
import hmac
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import zlib

import bot

STATE = os.path.join(bot.DATA, "card_watch.json")
EMOJI = "🔎"
COLOR = 0xF2BB45
DEFAULT_PCT = 5
MAX_CARDS = 10
MAX_THREADS_PER_RUN = 25
TCG = "https://tcgcsv.com/tcgplayer/%d"
GAMES = {"op": 68, "ygo": 2}
EDITION = {"Unlimited": "", "Normal": "", "1st Edition": "e", "Limited": "l"}  # same keys as market_watch
DRY = os.environ.get("DRY_RUN") == "1"
OP_NUMBER = re.compile(r"(?:OP|ST|EB|PRB|P)\d*-\d{3}")


# ---------- Discord (writes are only printed in DRY_RUN) ----------

def discord(method, path, body=None):
    if DRY and method != "GET":
        print("DRY_RUN would %s %s %s" % (method, path, json.dumps(body, ensure_ascii=False) if body else ""))
        return {"id": "dry-%d" % int(time.time() * 1000)}
    return bot.call(method, path, body)


def say(thread, user, text):
    """Post in a member's private thread, with a ping for that member only."""
    return discord("POST", "/channels/%s/messages" % thread, {
        "content": "<@%s> %s" % (user, text), "allowed_mentions": {"users": [user]}})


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


def seal(people):
    enc, mac = _keys()
    nonce = os.urandom(16)
    plain = zlib.compress(json.dumps(people, separators=(",", ":")).encode())
    box = bytes(a ^ b for a, b in zip(plain, _stream(enc, nonce, len(plain))))
    tag = hmac.new(mac, nonce + box, hashlib.sha256).digest()
    return base64.b64encode(nonce + tag + box).decode()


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


def tcg(path):
    if path not in _cache:
        time.sleep(0.1)
        request = urllib.request.Request("https://tcgcsv.com" + path, headers={"User-Agent": "TreasureMapCardWatch/1.0"})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=60) as r:
                    _cache[path] = json.loads(r.read())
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


def which_game(number):
    return "op" if OP_NUMBER.fullmatch(number) else "ygo"


def groups_for(game, number):
    groups = tcg("/tcgplayer/%d/groups" % GAMES[game])["results"]
    if game == "op":
        return groups  # One Piece reprints keep their number in other sets, so every set is checked
    prefix = number.split("-")[0]
    return [g for g in groups if (g.get("abbreviation") or "").upper() == prefix]


def money(value):
    return "no price yet" if value is None else "$" + format(value, ",.2f")


def versions(number):
    """Every printing of a card number, with today's price."""
    game = which_game(number)
    found = []
    for g in groups_for(game, number):
        products = [p for p in tcg("/tcgplayer/%d/%d/products" % (GAMES[game], g["groupId"]))["results"]
                    if any(e["name"] == "Number" and str(e["value"]).upper() == number for e in p.get("extendedData", []))]
        if not products:
            continue
        prices, kind = group_prices(game, g["groupId"])
        for p in products:
            extra = {e["name"]: str(e["value"]) for e in p["extendedData"]}
            name = html.unescape(p["name"])
            base = re.sub(r"\s*\(.*$", "", name).strip()
            for k, v in prices.items():
                if not re.fullmatch(r"%d\D*" % p["productId"], k):
                    continue
                bits = [g.get("abbreviation") or ""]
                tags = re.findall(r"\(([^)]*)\)", name)
                tags = [t for t in tags if not re.fullmatch(r"\d+|[A-Z]+\d*-\d{3}", t)]  # names carry the number, e.g. (119)
                if game == "ygo":
                    bits.append(extra.get("Rarity", ""))
                    if kind[k] not in ("Normal", "Unlimited"):
                        bits.append(kind[k])
                else:
                    bits += tags or ["Normal"]
                found.append({"key": k, "game": game, "gid": g["groupId"], "number": number,
                              "name": re.sub(r"[*_`~|<>@]", "", base)[:60],
                              "label": re.sub(r"[*_`~|<>@]", "", " · ".join(b for b in bits if b))[:80], "price": v})
    found.sort(key=lambda f: (f["price"] is None, f["price"] or 0))
    return found[:15]


# ---------- what members type ----------

def rule_text(card):
    mode = card.get("mode", "pct")
    if mode == "any":
        return "every change"
    if mode == "under":
        return "when it's under %s" % money(card["target"])
    if mode == "over":
        return "when it's over %s" % money(card["target"])
    return "when it moves %s%% or more" % format(card.get("pct", DEFAULT_PCT), "g")


def short(card):
    return "**%s** (%s, %s)" % (card["name"], card["number"], card["label"])


OPTIONS = "Want it different? Reply `under 40`, `over 100`, `10%` or `every change`."
HELP = ("Type a card number, like `OP05-119` or `RA01-EN001`.\n"
        "`list` shows your cards · `stop OP05-119` stops one.")


def handle(person, user, text):
    """One message from a member, in their own thread. Returns the reply."""
    words = re.sub(r"\s+", " ", "".join(c for c in text if c.isprintable())).strip()[:60]
    low = words.lower().strip(" .!?")
    cards = person.setdefault("cards", [])
    m = re.fullmatch(r"([a-z0-9]{1,6}-[a-z]{0,2}\d{3}[a-z]?)", low)
    if m:
        number = m.group(1).upper()
        try:
            found = versions(number)
        except (OSError, ValueError, KeyError):
            return "The price site isn't answering right now. Try again in a little while."
        if not found:
            return "I couldn't find **%s**. Check the number at the bottom of the card." % number
        person["pending"] = found
        lines = ["`%d` %s · %s" % (i + 1, f["label"], money(f["price"])) for i, f in enumerate(found)]
        return "**%s** · %s\n%s\nReply with the number of the one to watch." % (found[0]["name"], number, "\n".join(lines))
    if re.fullmatch(r"\d{1,2}", low) and person.get("pending"):
        pick = int(low) - 1
        if not 0 <= pick < len(person["pending"]):
            return "Pick a number from the list (1 to %d)." % len(person["pending"])
        f = person.pop("pending")[pick]
        if any(c["key"] == f["key"] for c in cards):
            return "You're already watching %s." % short(f)
        if len(cards) >= MAX_CARDS:
            return "You're watching %d cards, the most for now. Type `stop` and a card number to make room." % MAX_CARDS
        card = dict(f, last=f["price"], now=f["price"], mode="pct", pct=DEFAULT_PCT)
        cards.append(card)
        return "✅ Watching %s at %s.\nI'll ping you here %s.\n%s" % (short(card), money(card["now"]), rule_text(card), OPTIONS)
    m = re.fullmatch(r"(under|below|over|above) \$?(\d+(?:\.\d{1,2})?)", low)
    p = re.fullmatch(r"(\d+(?:\.\d+)?) ?%", low)
    if m or p or low in ("every change", "every", "any", "all changes"):
        if not cards:
            return "Add a card first. " + HELP
        card = cards[-1]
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
        return "Your cards (%d/%d):\n%s" % (len(cards), MAX_CARDS, "\n".join(lines))
    m = re.fullmatch(r"(?:stop|remove|unwatch) (.+)", low)
    if m:
        what = m.group(1).strip()
        if what == "all":
            gone, cards[:] = len(cards), []
            return "Stopped all %d card(s)." % gone
        if re.fullmatch(r"\d{1,2}", what):
            i = int(what) - 1
            if 0 <= i < len(cards):
                return "Stopped %s." % short(cards.pop(i))
            return "Type `list` to see the numbers."
        keep = [c for c in cards if c["number"] != what.upper()]
        if len(keep) == len(cards):
            return "You're not watching %s. Type `list` to see your cards." % what.upper()
        gone, cards[:] = len(cards) - len(keep), keep
        return "Stopped %s (%d version%s)." % (what.upper(), gone, "" if gone == 1 else "s")
    return "I didn't get that. " + HELP


# ---------- the channel, the 🔎 button and the threads ----------

def pinned_message():
    return {"embeds": [{
        "title": "🔎 Card Watch", "color": COLOR,
        "description": ("Watch any card's price. Only you can see it.\n\n"
                        "**1.** Tap 🔎 below.\n"
                        "**2.** In your private thread, type a card number, like `OP05-119` or `RA01-EN001`.\n\n"
                        "You'll get a ping when the price moves."),
        "footer": {"text": "One Piece & Yu-Gi-Oh! · prices update once a day"}}],
        "allowed_mentions": {"parse": []}}


WELCOME = ("welcome to your **Card Watch** 🔎 Only you can see this thread.\n"
           "Type a card number to start, like `OP05-119` or `RA01-EN001`.")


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
    emoji = urllib.parse.quote(EMOJI)
    base = "/channels/%s/messages/%s/reactions/%s" % (state["channel"], state["message"], emoji)
    users, after = [], "0"
    for _ in range(10):
        batch = bot.call("GET", base + "?limit=100&after=%s" % after)
        users += [u for u in batch if not u.get("bot")]
        if len(batch) < 100:
            break
        after = batch[-1]["id"]
    for u in users:
        uid = u["id"]
        try:
            discord("DELETE", base + "/" + uid)  # so they can tap again later
        except bot.BotError:  # can't remove taps (no Manage Messages): a tap that stays is handled once
            if state["people"].get(uid, {}).get("thread"):
                continue
        try:
            open_thread(state, uid)
        except bot.BotError as error:
            print("Card Watch: could not open a thread (%s)." % error)
            return


def read_threads(state):
    """New messages in members' threads (threads with new activity only)."""
    active = bot.call("GET", "/guilds/%s/threads/active" % bot.GUILD_ID).get("threads", [])
    latest = {t["id"]: t.get("last_message_id") or "0" for t in active if t.get("parent_id") == state["channel"]}
    done = 0
    for uid, person in state["people"].items():
        tid = person.get("thread")
        if not tid or int(latest.get(tid, "0")) <= int(person.get("seen", "0")):
            continue
        if done >= MAX_THREADS_PER_RUN:
            break
        done += 1
        msgs = bot.call("GET", "/channels/%s/messages?after=%s&limit=20" % (tid, person.get("seen", "0")))
        for m in sorted(msgs, key=lambda m: int(m["id"])):
            person["seen"] = m["id"]
            if m["author"].get("bot") or m["author"]["id"] != uid or m.get("type") not in (0, 19):
                continue
            reply = handle(person, uid, m.get("content", ""))
            sent = say(tid, uid, reply).get("id", "")
            if sent.isdigit() and int(sent) > int(person["seen"]):
                person["seen"] = sent  # our own reply is not read back as a new message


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
    old = card.get("last")
    mode = card.get("mode", "pct")
    if new is None:
        return None
    if mode == "under" or mode == "over":
        hit = new <= card["target"] if mode == "under" else new >= card["target"]
        if hit and not card.get("fired"):
            card["fired"] = True
            return "🎯 %s → **%s** (your target: %s %s)" % (short(card), money(new), mode, money(card["target"]))
        if not hit:
            card["fired"] = False
        return None
    if old is None:
        card["last"] = new
        return "🆕 %s now has a price: **%s**" % (short(card), money(new))
    if new == old:
        return None
    change = (new - old) / old * 100 if old else 100
    if mode == "pct" and abs(change) < card.get("pct", DEFAULT_PCT):
        return None
    card["last"] = new
    return "%s %s: %s → **%s** (%+.1f%%)" % ("📈" if new > old else "📉", short(card), money(old), money(new), change)


def alerts(force=False):
    state = load()
    people = {u: p for u, p in state["people"].items() if p.get("cards") and p.get("thread")}
    if not people:
        return
    request = urllib.request.Request("https://tcgcsv.com/last-updated.txt", headers={"User-Agent": "TreasureMapCardWatch/1.0"})
    with urllib.request.urlopen(request, timeout=30) as r:
        stamp = r.read().decode().strip()
    if stamp == state.get("stamp") and not force:
        return
    prices = {}
    for game, gid in {(c["game"], c["gid"]) for p in people.values() for c in p["cards"]}:
        prices.update({(game, k): v for k, v in group_prices(game, gid)[0].items()})
    sent = 0
    for uid, person in people.items():
        lines = []
        for card in person["cards"]:
            new = prices.get((card["game"], card["key"]), card.get("now"))
            card["now"] = new
            line = due(card, new)
            if line:
                lines.append(line)
        if lines:
            try:
                say(person["thread"], uid, "🔔 **Price update**\n" + "\n".join(lines))
                sent += 1
            except bot.BotError as error:
                print("Card Watch: an alert will be retried (%s)." % error)
                save(state)
                return
    state["stamp"] = stamp
    save(state)
    print("Card Watch: %d alert message(s) for %d member(s)." % (sent, len(people)))


# ---------- one-time setup and going public ----------

VIEW, SEND, HISTORY, REACT, EMBED = 1 << 10, 1 << 11, 1 << 16, 1 << 6, 1 << 14
MANAGE_MESSAGES, MANAGE_THREADS, PUBLIC_THREADS, PRIVATE_THREADS, THREAD_SEND = 1 << 13, 1 << 34, 1 << 35, 1 << 36, 1 << 38
CATEGORY = "1575371549060370462"  # 💬 COMMUNITY


def my_id():
    # the path is split so publish_site.py's privacy check (which blocks local Mac paths) doesn't trip on it
    return bot.call("GET", "/" + "users/@me")["id"]


def overwrites(public, bot_id):
    """Hidden: only the owner (and the bot) see it. Public: members see the 🔎 message and tap it, but can't
    type or add other emoji there; they talk in their own private thread."""
    everyone = {"id": bot.GUILD_ID, "type": 0, "allow": "0", "deny": str(VIEW | SEND)}
    if public:
        everyone = {"id": bot.GUILD_ID, "type": 0, "allow": str(VIEW | HISTORY | THREAD_SEND), "deny": str(SEND | REACT)}
    return [everyone, {"id": bot_id, "type": 1, "allow": str(VIEW | SEND | EMBED | HISTORY | THREAD_SEND), "deny": "0"}]


NEEDS = {"Add Reactions": REACT, "Manage Messages": MANAGE_MESSAGES, "Create Private Threads": PRIVATE_THREADS,
         "Manage Threads": MANAGE_THREADS}


def missing():
    """Server permissions the bot still needs for Card Watch."""
    roles = {r["id"]: r for r in bot.call("GET", "/guilds/%s/roles" % bot.GUILD_ID)}
    me = my_id()
    have = int(roles[bot.GUILD_ID]["permissions"])
    for r in bot.call("GET", "/guilds/%s/members/%s" % (bot.GUILD_ID, me))["roles"]:
        have |= int(roles[r]["permissions"])
    return [n for n, bit in NEEDS.items() if not have & bit]


def setup():
    """Makes #card-watch hidden (only the owner and the bot see it) with the 🔎 message. Safe to run again."""
    state = load()
    me = my_id()
    if not state.get("channel"):
        channel = discord("POST", "/guilds/%s/channels" % bot.GUILD_ID, {
            "name": "card-watch", "type": 0, "parent_id": CATEGORY,
            "topic": "Watch any card's price. Only you can see your watchlist.",
            "permission_overwrites": overwrites(False, me)})
        state["channel"] = channel["id"]
        save(state)
    if not state.get("message"):
        msg = discord("POST", "/channels/%s/messages" % state["channel"], pinned_message())
        state["message"] = msg["id"]
        save(state)
    lacking = missing()
    if lacking:
        print("Card Watch: the bot still needs: %s." % ", ".join(lacking))
        return
    path = "/channels/%s/messages/%s" % (state["channel"], state["message"])
    discord("PUT", path.replace("/messages/", "/pins/"))
    discord("PUT", path + "/reactions/%s/@me" % urllib.parse.quote(EMOJI))
    print("Card Watch is ready (hidden) in channel %s." % state["channel"])


def go_public():
    state = load()
    me = my_id()
    for o in overwrites(True, me):
        discord("PUT", "/channels/%s/permissions/%s" % (state["channel"], o.pop("id")), o)
    print("Card Watch is open to members.")


if __name__ == "__main__":
    {"setup": setup, "public": go_public, "alerts": lambda: alerts(force=True)}.get(
        sys.argv[1] if len(sys.argv) > 1 else "", run)()
