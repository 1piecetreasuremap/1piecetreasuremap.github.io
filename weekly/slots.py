"""When the early extra reel goes out (New York). One place for the builder (weekly/run.py) and the watchdog.
Test (owner, 2026-12-23: "you can move it to 7 p.m."): two weeks at 7 PM instead of 7 AM, then back to 7 AM by itself
unless the owner keeps it (then change LAST)."""
import datetime as dt

# SWITCHES. The owner is testing what works and may change these back any time (2026-12-24: "in the future I might change my mind
# ... switch it back on"; "maybe in the future we're going to go back and make it built for a week"). Change the word, publish, done.
REELS_MADE = "day"             # "day" = each reel on its own day | "week" = all of next week from Friday 8 AM
REELS = "owner"                # "owner" = EVERY reel (Market Watch too) only goes to the post kit, the owner posts it on Instagram, Threads, X and
                               # TikTok; YouTube stays automatic (2026-12-24: "no reel is posted automatically") | "bot" = as before
PICTURES = "owner"             # the same for every PICTURE post and its stories (2026-12-24: "not to let you post any picture by yourself ... send
                               # it to the post kit with its caption"). TikTok still gets a draft, which only the owner can post
MARKET_WATCH_IG = "owner"      # "owner" = the owner posts it on Instagram, the bot does Threads + YouTube + the kit | "bot" = the bot posts it everywhere

FIRST, LAST = "2026-12-25", "2027-01-07"


def at(date, hm):
    """date "YYYY-MM-DD" + the slot's normal time -> the time it really goes out."""
    return "19:00" if hm == "07:00" and FIRST <= date <= LAST else hm


def build_from(when):
    """When the reel for this slot is made (owner, 2026-12-24: "Monday morning, you will build Monday's reels, and then Tuesday you
    will build Tuesday ... I don't want to have a lot to fix when something goes wrong"): from 6 AM New York on its own day, so a
    failed try can run again before it posts. A morning slot (7 AM) can't be made that same morning: from 6 PM the evening before."""
    if REELS_MADE == "week":
        return (when - dt.timedelta(days=when.weekday() + 3)).replace(hour=8, minute=0)
    if when.hour >= 12:
        return when.replace(hour=6, minute=0)
    return (when - dt.timedelta(days=1)).replace(hour=18, minute=0)


def words(date, text):
    """Same for a sentence that says 7 AM."""
    return text.replace("7 AM", "7 PM") if FIRST <= date <= LAST else text
