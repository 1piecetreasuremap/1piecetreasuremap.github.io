"""Posts the day's biggest One Piece price moves, once a day after TCGCSV updates.

Prices: TCGplayer market prices via https://tcgcsv.com. Every printing counts, so alt arts
and sealed products show up too. Information only, not buying advice.
"""
import html
import json
import os
import re
import time
from datetime import datetime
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


def movers(old, new):
    out = []
    for key, now in new.items():
        before = old.get(key)
        if not before or max(before, now) < MIN_PRICE:
            continue
        change = now - before
        percent = 100 * change / before
        if abs(change) >= MIN_CHANGE and abs(percent) >= MIN_PERCENT:
            out.append((percent, change, before, now, key))
    up = sorted([m for m in out if m[0] > 0], reverse=True)[:SHOW]
    down = sorted([m for m in out if m[0] < 0])[:SHOW]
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


def maybe_post():
    state = load()
    stamp = get("https://tcgcsv.com/last-updated.txt").strip()
    if not state["channel"] or stamp == state["updated"]:
        return
    prices, names = today_prices()
    if len(prices) < 500:
        print("Market watch: the price list looked too short, so it waits.")
        return
    up, down = movers(state["prices"], prices) if state["prices"] else ([], [])
    if up or down:
        head = {"title": "📈 Market Watch", "color": 0xF2BB45,
                "description": "Biggest One Piece price moves since the last update. Cards and sealed products over $2.\nTap a card to see it on TCGplayer.",
                "footer": {"text": "TCGplayer market prices via TCGCSV. Prices change daily, so this is a guide, not buying advice. Images © Eiichiro Oda/Shueisha, Toei Animation, Bandai."}}
        bot.call("POST", "/channels/%s/messages" % state["channel"], {"embeds": [head], "allowed_mentions": {"parse": []}})
        for title, rows in (("Going up", up), ("Going down", down)):
            if rows:
                bot.call("POST", "/channels/%s/messages" % state["channel"],
                         {"content": "**%s**" % title, "embeds": [card(m, names) for m in rows], "allowed_mentions": {"parse": []}})
        print("Market watch posted: %d up, %d down." % (len(up), len(down)))
        to_socials(up, down, names, state["updated"][:10], stamp[:10])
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
    try:
        social.queue_market([row(m) for m in up], [row(m) for m in down], nice(then), nice(day))
    except Exception as error:  # Discord already has the post
        print("Social: could not queue: %s" % type(error).__name__)
    try:  # tonight's 8 PM reel uses the same moves
        import reel_post
        reel_post.remember([row(m) for m in up], [row(m) for m in down], nice(then), nice(day))
    except Exception as error:
        print("Reel: could not save tonight's moves: %s" % type(error).__name__)
