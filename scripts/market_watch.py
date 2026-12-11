"""Posts the day's biggest One Piece price moves, once a day after TCGCSV updates.

Prices: TCGplayer market prices via https://tcgcsv.com. Every printing counts, so alt arts
and sealed products show up too. Information only, not buying advice.
"""
import html
import json
import os
import re
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import urllib.request

import bot
import social

CHANNEL_FILE = os.path.join(bot.DATA, "market.json")
BASE = "https://tcgcsv.com/tcgplayer/68"
MIN_PRICE, MIN_CHANGE, MIN_PERCENT, SHOW = 2.0, 0.5, 10, 5


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "TreasureMapMarketWatch/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def load():
    try:
        with open(CHANNEL_FILE, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return {"channel": "", "updated": "", "prices": {}}


def save(state):
    with open(CHANNEL_FILE, "w", encoding="utf-8") as handle:
        json.dump(state, handle, separators=(",", ":"))


def today_prices():
    prices, names = {}, {}
    for group in json.loads(get(BASE + "/groups"))["results"]:
        time.sleep(0.15)
        for p in json.loads(get("%s/%d/prices" % (BASE, group["groupId"])))["results"]:
            if (p["marketPrice"] or 0) >= 1:
                key = "%d%s" % (p["productId"], "" if p["subTypeName"] == "Normal" else "f")
                prices[key] = p["marketPrice"]
        time.sleep(0.15)
        for p in json.loads(get("%s/%d/products" % (BASE, group["groupId"])))["results"]:
            number = next((x["value"] for x in p["extendedData"] if x["name"] == "Number"), "")
            names[p["productId"]] = (re.sub(r"[\\*_`~|<>@#\[\]]", "", html.unescape(p["name"]))[:80], number)
    return prices, names


def movers(old, new, n=SHOW):
    out = []
    for key, now in new.items():
        before = old.get(key)
        if not before or max(before, now) < MIN_PRICE:
            continue
        change = now - before
        percent = 100 * change / before
        if abs(change) >= MIN_CHANGE and abs(percent) >= MIN_PERCENT:
            out.append((percent, change, before, now, key))
    up = sorted([m for m in out if m[0] > 0], reverse=True)[:n]
    down = sorted([m for m in out if m[0] < 0])[:n]
    return up, down


def card(m, names):
    percent, change, before, now, key = m
    pid = int(key.rstrip("f"))
    name, number = names.get(pid, ("Unknown product", ""))
    e = {"title": "%s %s%s" % ("🟢" if change > 0 else "🔴", name, " · Foil" if key.endswith("f") and "Foil" not in name else ""),
         "url": "https://www.tcgplayer.com/product/%d" % pid,
         "description": "%s**$%.2f** → **$%.2f** (%+.0f%%)" % (("%s · " % number) if number else "", before, now, percent),
         "color": 0x2D8A4B if change > 0 else 0xB3201C,
         "thumbnail": {"url": "https://tcgplayer-cdn.tcgplayer.com/product/%d_200w.jpg" % pid}}
    return e


def op_waits(stamp):
    """Owner, 2026-12-11: each game's carousel and reel go out as a pair, Yu-Gi-Oh! first
    (prices ~3:05 PM NY -> YGO carousel ~3:15, YGO reel ~3:30, OP carousel ~4:00, OP reel ~4:15).
    One Piece waits until the Yu-Gi-Oh! reel is out (or there is no Yu-Gi-Oh! post today),
    never earlier than 45 min and never later than 85 min after the prices land."""
    try:
        landed = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        return False
    minutes = (datetime.now(timezone.utc) - landed).total_seconds() / 60
    if minutes >= 85:
        return False
    if minutes < 45:
        return True
    today = datetime.now(NY).strftime("%Y-%m-%d")
    read = lambda path: json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    if read(os.path.join(bot.DATA, "reel.json")).get("ygo", {}).get("posted") == today:
        return False
    ygo = read(YGO_FILE)
    if ygo.get("updated") == stamp and not ygo.get("pending") and ygo.get("day") != today:
        return False  # no Yu-Gi-Oh! moves today, so nothing to wait for
    return True


def maybe_post():
    state = load()
    stamp = get("https://tcgcsv.com/last-updated.txt").strip()
    if not state["channel"] or stamp == state["updated"]:
        return
    if op_waits(stamp):
        print("Market watch: One Piece waits for the Yu-Gi-Oh! carousel + reel to go first.")
        return
    prices, names = today_prices()
    if len(prices) < 500:
        print("Market watch: the price list looked too short, so it waits.")
        return
    up, down = movers(state["prices"], prices) if state["prices"] else ([], [])
    if up or down:
        # #market-watch gets the same carousel pictures as Instagram (user, 2026-12-06: "Yes, One Piece only").
        # No post-kit wording here: sharing instructions stay in #post-kit only.
        pictures = to_socials(up, down, names, state["updated"][:10], stamp[:10])
        nice = lambda d: datetime.strptime(d, "%Y-%m-%d").strftime("%b %-d")
        sent = False
        if pictures:
            try:
                bot.send_files(state["channel"], pictures,
                               "📈 **One Piece Market Watch** · %s\nThe biggest price moves since %s. TCGplayer market prices via TCGCSV: a guide, not buying advice."
                               % (nice(stamp[:10]), nice(state["updated"][:10])))
                sent = True
            except Exception as error:
                print("Market watch: pictures not sent (%s), sending the text version." % error)
        if not sent:  # the old text cards, only if the pictures could not be made or sent
            head = {"title": "📈 Market Watch", "color": 0xF2BB45,
                    "description": "Biggest One Piece price moves since the last update. Cards and sealed products over $2.\nTap a card to see it on TCGplayer.",
                    "footer": {"text": "TCGplayer market prices via TCGCSV. Prices change daily, so this is a guide, not buying advice. Images © Eiichiro Oda/Shueisha, Toei Animation, Bandai."}}
            bot.call("POST", "/channels/%s/messages" % state["channel"], {"embeds": [head], "allowed_mentions": {"parse": []}})
            for title, rows in (("Going up", up), ("Going down", down)):
                if rows:
                    bot.call("POST", "/channels/%s/messages" % state["channel"],
                             {"content": "**%s**" % title, "embeds": [card(m, names) for m in rows], "allowed_mentions": {"parse": []}})
        print("Market watch posted: %d up, %d down." % (len(up), len(down)))
    else:
        print("Market watch: no big moves today." if state["prices"] else "Market watch: saved the first prices to compare tomorrow.")
    weekly(state, prices, names, stamp)
    state.update(updated=stamp, prices=prices)
    save(state)


def weekly(state, prices, names, stamp):
    """Keeps one price list a day for 8 days, for later comparisons."""
    history = state.setdefault("history", {})
    history[stamp[:10]] = prices
    for old in sorted(history)[:-8]:
        del history[old]


def to_socials(up, down, names, then, day):
    """The same moves as the Discord post, as a carousel for Instagram, Facebook and Threads."""
    row = lambda m: dict(zip(("name", "number"), names.get(int(m[4].rstrip("f")), ("Unknown product", ""))),
                         percent=m[0], before=m[2], now=m[3], pid=int(m[4].rstrip("f")))
    nice = lambda d: datetime.strptime(d, "%Y-%m-%d").strftime("%b %-d")
    ups, downs = social.with_images([row(m) for m in up]), social.with_images([row(m) for m in down])
    pictures = None
    try:
        pictures = social.queue_market(ups, downs, nice(then), nice(day))
    except Exception as error:  # Discord then gets the text version
        print("Social: could not queue: %s: %s" % (type(error).__name__, error))
        try:  # never fail silently (the One Piece carousel was missed on 2026-12-08)
            bot.call("POST", "/channels/%s/messages" % social._kit_id(), {
                "content": "⚠️ The One Piece Market Watch carousel could not be made today (%s). Tell the Social Agent in Claude." % str(error)[:300],
                "allowed_mentions": {"parse": []}})
        except Exception:
            pass
    try:  # tonight's 8 PM reel uses the same moves
        import reel_post
        reel_post.remember(ups, downs, nice(then), nice(day))
    except Exception as error:
        print("Reel: could not save tonight's moves: %s" % type(error).__name__)
    return pictures


# ---------- Yu-Gi-Oh! (approved 2026-12-04: a daily carousel "just like one piece", at noon New York time) ----------
# Socials only (Instagram, Threads, #post-kit): the Discord server is about One Piece.

YGO_FILE = os.path.join(bot.DATA, "ygo_market.json")
YGO_BASE = "https://tcgcsv.com/tcgplayer/2"
YGO_HOUR = 0  # owner 2026-12-11: the Yu-Gi-Oh! carousel goes out as soon as the prices land (~3:15 PM NY)
NY = ZoneInfo("America/New_York")
EDITION = {"Unlimited": "", "Normal": "", "1st Edition": "e", "Limited": "l"}  # one price per printing


def ygo_prices():
    prices, group_of = {}, {}
    for group in json.loads(get(YGO_BASE + "/groups"))["results"]:
        time.sleep(0.05)
        for p in json.loads(get("%s/%d/prices" % (YGO_BASE, group["groupId"])))["results"]:
            if (p["marketPrice"] or 0) >= 1:
                prices["%d%s" % (p["productId"], EDITION.get(p["subTypeName"], "x" + p["subTypeName"][:1].lower()))] = p["marketPrice"]
                group_of[p["productId"]] = group["groupId"]
    return prices, group_of


def ygo_maybe_post(force=False):
    """TCGCSV updates once a day (about 3-4 PM New York). When new prices land, the moves are worked
    out and kept as "pending"; they post at the next noon slot (or at once, if today's slot passed
    with nothing to post). Fixed 2026-12-05: it used to wait for new prices AT noon, so it never posted."""
    try:
        with open(YGO_FILE, encoding="utf-8") as handle:
            state = json.load(handle)
    except FileNotFoundError:
        state = {}
    now = datetime.now(NY)
    today = now.strftime("%Y-%m-%d")
    changed = False
    stamp = get("https://tcgcsv.com/last-updated.txt").strip()
    if stamp != state.get("updated"):
        prices, group_of = ygo_prices()
        if len(prices) < 5000:
            print("Yu-Gi-Oh market watch: the price list looked too short, so it waits.")
            return
        up, down = movers(state["prices"], prices, 10) if state.get("prices") else ([], [])
        if up or down:
            pid = lambda key: int(re.match(r"\d+", key).group())
            names = {}
            for gid in sorted({group_of[pid(m[4])] for m in up + down}):
                time.sleep(0.1)
                for p in json.loads(get("%s/%d/products" % (YGO_BASE, gid)))["results"]:
                    number = next((x["value"] for x in p["extendedData"] if x["name"] == "Number"), "")
                    names[p["productId"]] = (re.sub(r"[\\*_`~|<>@#\[\]]", "", html.unescape(p["name"]))[:70], number)

            def row(m):
                name, number = names.get(pid(m[4]), ("Unknown product", ""))
                if m[4].endswith("e"):
                    name += " · 1st Edition"
                return dict(name=name, number=number, percent=m[0], before=m[2], now=m[3], pid=pid(m[4]))
            nice = lambda d: datetime.strptime(d, "%Y-%m-%d").strftime("%b %-d")
            state["pending"] = {"for": today if state.get("day") != today else "next",
                                "up": social.with_images([row(m) for m in up], game="ygo"), "down": social.with_images([row(m) for m in down], game="ygo"),
                                "then": nice(state["updated"][:10]), "now": nice(stamp[:10])}
            print("Yu-Gi-Oh market watch: new moves saved for the next noon post.")
        else:
            print("Yu-Gi-Oh market watch: no big moves." if state.get("prices") else "Yu-Gi-Oh market watch: saved the first prices.")
        state.update(updated=stamp, prices=prices)
        changed = True
    pending = state.get("pending")
    if pending and pending["for"] == "next" and state.get("day") != today:
        pending["for"] = today
    if pending and pending["for"] <= today and state.get("day") != today and (now.hour >= YGO_HOUR or force):
        social.queue_market(pending["up"], pending["down"], pending["then"], pending["now"], game="ygo")
        try:  # the 1 PM Yu-Gi-Oh! reel uses the same moves
            import reel_post
            reel_post.remember(pending["up"], pending["down"], pending["then"], pending["now"], game="ygo")
        except Exception as error:
            print("Reel: could not save the Yu-Gi-Oh! moves: %s" % type(error).__name__)
        print("Yu-Gi-Oh market watch queued: %d up, %d down." % (len(pending["up"]), len(pending["down"])))
        state["day"] = today
        state.pop("pending")
        changed = True
    if changed:
        with open(YGO_FILE, "w", encoding="utf-8") as handle:
            json.dump(state, handle, separators=(",", ":"))
