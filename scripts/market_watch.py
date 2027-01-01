"""Posts the day's biggest One Piece price moves, once a day after TCGCSV updates.

Prices: TCGplayer market prices via https://tcgcsv.com. Every printing counts, so alt arts
and sealed products show up too. Information only, not buying advice.
"""
import html
import json
import os
import re
import time
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
import urllib.request

import bot
import social

CHANNEL_FILE = os.path.join(bot.DATA, "market.json")
BASE = "https://tcgcsv.com/tcgplayer/68"
MIN_PRICE, MIN_CHANGE, MIN_PERCENT, SHOW = 2.0, 0.5, 10, 5
# A price that moves more than 4x up or down in one day is a TCGplayer data glitch, not a real move
# (Dec 17: manga Ace OP02-013 "$54.56 -> $1,336.67, +2350%" went out). Skip it, both games.
MAX_RATIO = 4.0
# A printing with very few listings has a market price that one odd sale can move (Dec 16: Trial of Hell LOB-012
# Unlimited "$9.00 -> $95.37, +960%" while most copies sell for ~$12; listings ran up to $3,500). When the middle
# listing price is more than 5x the market price, the market is too thin to trust: leave that printing out (2026-12-20).
THIN_RATIO = 5.0


def trusted(p):
    return (p["marketPrice"] or 0) >= 1 and not (p.get("midPrice") and p["midPrice"] > THIN_RATIO * p["marketPrice"])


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
            if trusted(p):
                key = "%d%s" % (p["productId"], "" if p["subTypeName"] == "Normal" else "f")
                prices[key] = p["marketPrice"]
        time.sleep(0.15)
        for p in json.loads(get("%s/%d/products" % (BASE, group["groupId"])))["results"]:
            number = next((x["value"] for x in p["extendedData"] if x["name"] == "Number"), "")
            names[p["productId"]] = (re.sub(r"[\\*_`~|<>@#\[\]]", "", html.unescape(p["name"]))[:80], number)
    return prices, names


def movers(old, new, n=SHOW, least=MIN_PERCENT):
    out = []
    for key, now in new.items():
        before = old.get(key)
        if not before or max(before, now) < MIN_PRICE:
            continue
        if now / before > MAX_RATIO or before / now > MAX_RATIO:
            print("Market Watch: skipped price glitch %s $%.2f -> $%.2f" % (key, before, now))
            continue
        change = now - before
        percent = 100 * change / before
        if abs(change) >= MIN_CHANGE and abs(percent) >= least:
            out.append((percent, change, before, now, key))
    up = sorted([m for m in out if m[0] > 0], reverse=True)[:n]
    down = sorted([m for m in out if m[0] < 0])[:n]
    return up, down


OP_WAIT = 25  # minutes after the prices land (~3:05 PM) before the One Piece price list is read, so one bot run never reads both lists

# ---------- when the pictures go out (owner, 2027-01-01: "One in the morning, one at night, and then the week after we flip") ----------
# One picture post per game per day. The moves are worked out when the prices land and wait ("pool") for the game's own time.
# Morning prices count as that day's prices (owner, 2027-01-01), so a morning post carries that day's date.
# The daily Market Watch reels stopped the same day (weekly videos replace them): nothing here hands moves to reel_post any more.
NY = ZoneInfo("America/New_York")
TEST_START = date(2027, 1, 2)  # a Saturday: Yu-Gi-Oh! starts in the morning, the games swap every 7 days until the owner picks a winner
OPENS = {"morning": 730, "evening": 1930}  # made from then, in the post kit before 8 AM / 8 PM
POOL, FILL_PERCENT = 20, 5  # moves kept per side; under 10% only fills up a swap day, when the biggest moves were already used


def part_of_day(game, day):
    """"morning" or "evening" for this game on this New York date."""
    first = ((day - TEST_START).days // 7) % 2 == 0
    return "morning" if (game == "ygo") == first else "evening"


def stamp_day(stamp):
    return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z").astimezone(NY).date()


def make_pool(old, new, then, stamp, row):
    """All the moves of one price update, biggest first. row(m) = the card's name, number and prices."""
    up, down = movers(old, new, POOL, FILL_PERCENT)
    return {"then": str(stamp_day(then)), "stamp": stamp, "up": [row(m) for m in up], "down": [row(m) for m in down]}


def turn(state, game, now=None):
    """(ups, downs, then, now day) when this game's post is due, else None. Never the cards of a post made from the same prices."""
    now = now or datetime.now(NY)
    today, pool = now.date(), state.get("pool")
    if today < TEST_START or not pool or state.get("day") == str(today):
        return None
    part, landed = part_of_day(game, today), stamp_day(pool["stamp"])
    if now.hour * 100 + now.minute < OPENS[part]:
        return None
    if (today - landed).days > (1 if part == "morning" else 0):
        print("Market watch %s: no new prices yet for this post." % game)
        return None
    used = state.get("posted") or {}
    used = set(used.get("pids", [])) if used.get("stamp") == pool["stamp"] else set()
    least = FILL_PERCENT if used else MIN_PERCENT
    ups, downs = ([r for r in pool[side] if r["pid"] not in used and abs(r["percent"]) >= least] for side in ("up", "down"))
    nice = lambda d: d.strftime("%b %-d")
    return ups, downs, nice(date.fromisoformat(pool["then"]) + (today - landed)), nice(today)


def went(state, rows, now=None):
    """This game's post of today is made: never a second one, and its cards are not used again from the same prices."""
    stamp, old = state["pool"]["stamp"], state.get("posted") or {}
    before = old.get("pids", []) if old.get("stamp") == stamp else []
    state["posted"] = {"stamp": stamp, "pids": before + [r["pid"] for r in rows]}
    state["day"] = str((now or datetime.now(NY)).date())


def op_waits(stamp):
    try:
        landed = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        return False
    return (datetime.now(timezone.utc) - landed).total_seconds() / 60 < OP_WAIT


def maybe_post():
    state = load()
    if not state["channel"]:
        return
    stamp = get("https://tcgcsv.com/last-updated.txt").strip()
    if stamp != state["updated"] and not op_waits(stamp):
        prices, names = today_prices()
        if len(prices) < 500:
            print("Market watch: the price list looked too short, so it waits.")
        else:
            def row(m):
                pid = int(m[4].rstrip("f"))
                name, number = names.get(pid, ("Unknown product", ""))
                return dict(name=name, number=number, percent=m[0], before=m[2], now=m[3], pid=pid)
            if state["prices"]:
                state["pool"] = make_pool(state["prices"], prices, state["updated"], stamp, row)
                print("Market watch: new moves saved for the next One Piece post.")
            weekly(state, prices, names, stamp)
            state.update(updated=stamp, prices=prices)
            save(state)
    due = turn(state, "op")
    if not due:
        return
    ups, downs, then, day = due
    ups, downs = social.with_images(ups), social.with_images(downs)
    if ups or downs:
        pictures = queue("op", ups, downs, then, day)
        if pictures is None:
            return  # could not be made: tried again in the next run
        if pictures:
            # #market-watch gets the same carousel pictures as Instagram (user, 2026-12-06: "Yes, One Piece only").
            # No post-kit wording here: sharing instructions stay in #post-kit only.
            try:
                bot.send_files(state["channel"], pictures,
                               "📈 **One Piece Market Watch** · %s\nThe biggest price moves since %s. TCGplayer market prices: a guide, not buying advice."
                               % (day, then))
            except Exception as error:
                print("Market watch: pictures not sent to #market-watch (%s)." % type(error).__name__)
        print("Market watch posted: %d up, %d down." % (len(ups), len(downs)))
    else:
        print("Market watch: no big moves today.")
    went(state, ups + downs)
    state["look"] = social.LOOK.get("op", "")  # "old" = the Bounty Wall look failed, the watchdog tells
    save(state)


def weekly(state, prices, names, stamp):
    """Keeps one price list a day for 8 days, for later comparisons."""
    history = state.setdefault("history", {})
    history[stamp[:10]] = prices
    for old in sorted(history)[:-8]:
        del history[old]


def queue(game, ups, downs, then, day):
    """The carousel into the picture queue. [] = already there, None = it could not be made (said out loud by the watchdog at 8)."""
    try:
        return social.queue_market(ups, downs, then, day, game=game)
    except Exception as error:
        print("Market watch %s: the pictures could not be made: %s: %s" % (game, type(error).__name__, error))
        return None


# ---------- Yu-Gi-Oh! (approved 2026-12-04: a daily carousel "just like one piece") ----------
# Socials only (Instagram, Threads, #post-kit): the Discord server is about One Piece.

YGO_FILE = os.path.join(bot.DATA, "ygo_market.json")
YGO_BASE = "https://tcgcsv.com/tcgplayer/2"
EDITION = {"Unlimited": "", "Normal": "", "1st Edition": "e", "Limited": "l"}  # one price per printing


def ygo_prices():
    prices, group_of = {}, {}
    for group in json.loads(get(YGO_BASE + "/groups"))["results"]:
        time.sleep(0.05)
        for p in json.loads(get("%s/%d/prices" % (YGO_BASE, group["groupId"])))["results"]:
            if trusted(p):
                prices["%d%s" % (p["productId"], EDITION.get(p["subTypeName"], "x" + p["subTypeName"][:1].lower()))] = p["marketPrice"]
                group_of[p["productId"]] = group["groupId"]
    # TCGplayer's picture of an old card with two editions shows the 1st Edition copy, so only the 1st Edition price
    # is used there: an Unlimited price under a 1st Edition picture is the wrong picture (owner 2026-12-20:
    # "make sure to choose the right picture ... we can't afford mistakes").
    for key in [k for k in prices if k.isdigit() and k + "e" in prices]:
        del prices[key]
    return prices, group_of


def ygo_maybe_post():
    """New prices (about 3 PM New York) are turned into moves at once; they post at this game's time (see turn())."""
    try:
        with open(YGO_FILE, encoding="utf-8") as handle:
            state = json.load(handle)
    except FileNotFoundError:
        state = {}

    def keep():
        with open(YGO_FILE, "w", encoding="utf-8") as handle:
            json.dump(state, handle, separators=(",", ":"))
    stamp = get("https://tcgcsv.com/last-updated.txt").strip()
    if stamp != state.get("updated"):
        prices, group_of = ygo_prices()
        if len(prices) < 5000:
            print("Yu-Gi-Oh market watch: the price list looked too short, so it waits.")
        else:
            if state.get("prices"):
                state["pool"] = ygo_pool(state["prices"], prices, group_of, state["updated"], stamp)
                print("Yu-Gi-Oh market watch: new moves saved for the next post.")
            state.update(updated=stamp, prices=prices)
            state.pop("pending", None)  # the waiting list of before 2027-01-02
            keep()
    due = turn(state, "ygo")
    if not due:
        return
    ups, downs, then, day = due
    ups, downs = social.with_images(ups, game="ygo"), social.with_images(downs, game="ygo")
    if ups or downs:
        if queue("ygo", ups, downs, then, day) is None:
            return  # could not be made: tried again in the next run
        print("Yu-Gi-Oh market watch queued: %d up, %d down." % (len(ups), len(downs)))
    else:
        print("Yu-Gi-Oh market watch: no big moves today.")
    went(state, ups + downs)
    state["look"] = social.LOOK.get("ygo", "")  # "old" = the Manga look failed, the watchdog tells (2026-12-24)
    keep()


def ygo_pool(old, prices, group_of, then, stamp):
    pid = lambda key: int(re.match(r"\d+", key).group())
    up, down = movers(old, prices, POOL, FILL_PERCENT)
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
        elif m[4].endswith("l"):
            name += " · Limited"
        elif re.fullmatch(r"\d+", m[4]) and m[4] + "e" in prices:  # say which printing (Dec 16 Trial of Hell: no label read as 1st Edition)
            name += " · Unlimited"
        return dict(name=name, number=number, percent=m[0], before=m[2], now=m[3], pid=pid(m[4]))
    return make_pool(old, prices, then, stamp, row)
