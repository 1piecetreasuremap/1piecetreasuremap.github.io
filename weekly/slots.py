"""When the early extra reel goes out (New York). One place for the builder (weekly/run.py) and the watchdog.
Test (owner, 2026-12-23: "you can move it to 7 p.m."): two weeks at 7 PM instead of 7 AM, then back to 7 AM by itself
unless the owner keeps it (then change LAST)."""
import datetime as dt
import json
import os
import re

# SWITCHES. The owner is testing what works and may change these back any time (2026-12-24: "in the future I might change my mind
# ... switch it back on"; "maybe in the future we're going to go back and make it built for a week"). Change the word, publish, done.
REELS_MADE = "day"             # "day" = each reel on its own day | "week" = all of next week from Friday 8 AM
REELS = "owner"                # "owner" = EVERY reel (Market Watch too) only goes to the post kit, the owner posts it on Instagram, Threads, X and
                               # TikTok; YouTube stays automatic (2026-12-24: "no reel is posted automatically") | "bot" = as before
PICTURES = "owner"             # the same for every PICTURE post and its stories (2026-12-24: "not to let you post any picture by yourself ... send
                               # it to the post kit with its caption"). TikTok still gets a draft, which only the owner can post
MARKET_WATCH_IG = "owner"      # "owner" = the owner posts it on Instagram, the bot does Threads + YouTube + the kit | "bot" = the bot posts it everywhere

FIRST, LAST = "2026-12-25", "2027-01-07"

# EVERY REEL IN THE POST KIT IN THE MORNING (owner, 2027-01-02: "the material for each and every one of them should be dropped in on PostKit in
# the morning, and I'm gonna just post them throughout the day" ... "I would like everything to go into effect starting now").
# The times in WEEK stay as each reel's name tag and as the last moment it may still be made; the kit itself comes at KIT_FROM.
BUILD_FROM = "04:40"           # after the Daily Planner (4 AM), so the Caption Writer (7 AM) finds the reels ready
BUILT_BY = "07:00"             # not made by then = the Investigator says so
KIT_FROM = "07:30"             # the bot runs every 10 minutes: everything is there before 8 AM


# THE WEEK (owner, 2026-12-24: "Build it, go live"; New York, Monday = 0). The builder (weekly/run.py) and the watchdog both read
# this list, so they can never differ. Monday = Meta Decks, Wednesday = Rulings, Thursday = Cheap Finds, Sunday = Starter Decks,
# Yu-Gi-Oh! first, One Piece 30 min later. "cheap" = Holos Under $5 for one game, After Launch for the other, swapped every week.
WEEK_FROM = "2026-12-27"       # the first day of the new week plan (Sun Dec 27 starters too: owner, 2026-12-25, ST-06 next from the store counts)
WEEK = [(0, "18:00", "top10", "ygo"), (0, "18:30", "top10", "op"),
        (2, "18:00", "rulings", "ygo"), (2, "18:30", "rulings", "op"),
        (3, "18:00", "cheap", "ygo"), (3, "18:30", "cheap", "op"),
        (5, "19:00", "quiz", "ygo"), (5, "19:30", "quiz", "op"),  # Saturday Quiz (owner, 2026-12-25), with the current prices
        (6, "14:00", "ygo-starter", "ygo"), (6, "14:30", "op-starter", "op"),
        (4, "18:00", "combo-long", "ygo"), (4, "18:30", "combo-long", "op"),     # Meta Decks - Combos: the long video on Friday,
        (6, "18:00", "combo-short", "ygo"), (6, "18:30", "combo-short", "op")]   # the short of the same deck on Sunday (2026-12-25)
QUIZ_FROM = "2026-12-26"       # the quiz started one day before the rest of the week plan
COMBO_FROM = "2026-12-28"      # the first two combo videos (Dec 25 + 27) were made by hand; from here the builder makes them
ONE_OFF = {"2027-01-05": [("18:00", "joey-aces", "ygo")]}  # reels that run once: ideas the owner tapped Use it on (912242, 2026-12-25)
DAY_PRICES = ("quiz", "joey-aces")  # show prices: made on their own day with the current ones (owner, 2027-01-02: "Just use the current")
WEEK_A = dt.date(2026, 12, 21)  # week A: One Piece gets Holos, Yu-Gi-Oh! gets After Launch; week B the other way round
STARTS = {"top10": "top 10 decks", "rulings": "rulings", "holos": "holos under $5", "after-launch": "after launch",
          "ygo-starter": "deck list", "op-starter": "deck list", "quiz": "quiz",
          "combo-long": "meta decks - combos", "combo-short": "meta decks - combos",
          "joey-aces": "anime aces"}  # how the label of the queued reel starts


# IDEA REELS SWITCHED ON BY THE FREE BOT (stage 6, 2026-12-30): the owner's Use it tap under a sample adds the idea's ready slot to
# data/idea_slots.json (scripts/approved_ideas.py), no Claude run. One item: {"id", "name", "game", "time": "HH:MM", "date": "YYYY-MM-DD"
# (once) or "weekday": 0-6 + "from": "YYYY-MM-DD" + "every": 1 or 2 (weeks), optional "until", "day_prices", "voice"}. Kind = "idea-<id>",
# its builder = weekly/ideas/series/idea_<id>.py (written by the Idea Builder together with the sample).
IDEA_SLOTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "idea_slots.json")


def idea_slots():
    try:
        with open(IDEA_SLOTS, encoding="utf-8") as h:
            items = json.load(h).get("slots", [])
    except (OSError, ValueError, AttributeError):
        return []
    ok = []
    for x in items:
        if (isinstance(x, dict) and re.fullmatch(r"\d{1,6}", str(x.get("id", ""))) and x.get("game") in ("op", "ygo")
                and re.fullmatch(r"\d\d:\d\d", str(x.get("time", ""))) and (x.get("date") or x.get("weekday") in range(7))):
            ok.append(x)
    return ok


for _x in idea_slots():
    STARTS["idea-" + _x["id"]] = str(_x.get("name") or "idea").lower()
    if _x.get("day_prices"):
        DAY_PRICES = DAY_PRICES + ("idea-" + _x["id"],)


def _idea_on(day):
    out = []
    for x in idea_slots():
        d = day.isoformat()
        if x.get("date"):
            hit = x["date"] == d
        else:
            start = x.get("from") or "2000-01-01"
            weeks = (day - dt.date.fromisoformat(start)).days // 7 if d >= start else -1
            hit = (day.weekday() == x["weekday"] and weeks >= 0 and weeks % max(1, int(x.get("every") or 1)) == 0
                   and d <= (x.get("until") or "9999-12-31"))
        if hit:
            out.append(("%s %s" % (d, x["time"]), "idea-" + x["id"], x["game"]))
    return out


def slots_on(day):
    """The reels of one date: [("YYYY-MM-DD HH:MM", kind, game)]."""
    once = [("%s %s" % (day.isoformat(), hm), kind, game) for hm, kind, game in ONE_OFF.get(day.isoformat(), [])] + _idea_on(day)
    if day.isoformat() < min(WEEK_FROM, QUIZ_FROM):
        return once
    week_a = ((day - dt.timedelta(days=day.weekday())) - WEEK_A).days % 14 == 0
    out = []
    for wd, hm, kind, game in WEEK:
        if wd == day.weekday() and day.isoformat() >= (QUIZ_FROM if kind == "quiz" else COMBO_FROM if kind.startswith("combo") else WEEK_FROM):
            if kind == "cheap":
                kind = "holos" if (game == "op") == week_a else "after-launch"
            out.append(("%s %s" % (day.isoformat(), hm), kind, game))
    return out + once


def filled(queue, at, kind):
    return any(i.get("at") == at and i.get("label", "").lower().startswith(STARTS[kind]) for i in queue)


def kit_open(now):
    """now "YYYY-MM-DD HH:MM" -> reels with a time up to this go to the post kit now: from KIT_FROM on all of today's, before it only what
    is due within 20 minutes."""
    if now[11:] >= KIT_FROM:
        return now[:10] + " 23:59"
    return (dt.datetime.strptime(now, "%Y-%m-%d %H:%M") + dt.timedelta(minutes=20)).strftime("%Y-%m-%d %H:%M")


def kit_due(item):
    """When this reel should be in the kit, for the alarms: KIT_FROM of its day, or when it was made if that was later. Queued by hand
    (no made_at) or still waiting for the owner's OK: its own time, as before."""
    if REELS != "owner" or not item.get("made_at") or (item.get("hold") and not item.get("hold_ok")):
        return item["at"]
    return max(item["at"][:10] + " " + KIT_FROM, item["made_at"])


def at(date, hm):
    """date "YYYY-MM-DD" + the slot's normal time -> the time it really goes out."""
    return "19:00" if hm == "07:00" and FIRST <= date <= LAST else hm


def build_from(when, kind=""):
    """When the reel for this slot is made (owner, 2026-12-24: "Monday morning, you will build Monday's reels, and then Tuesday you
    will build Tuesday ... I don't want to have a lot to fix when something goes wrong"): from BUILD_FROM New York on its own day, so a
    failed try can run again the same morning. A slot before 8 AM can't be made that same morning: from 6 PM the evening before."""
    if REELS_MADE == "week" and kind not in DAY_PRICES:
        return (when - dt.timedelta(days=when.weekday() + 3)).replace(hour=8, minute=0)
    if when.hour >= 8:
        return when.replace(hour=int(BUILD_FROM[:2]), minute=int(BUILD_FROM[3:]))
    return (when - dt.timedelta(days=1)).replace(hour=18, minute=0)


def words(date, text):
    """Same for a sentence that says 7 AM."""
    return text.replace("7 AM", "7 PM") if FIRST <= date <= LAST else text
