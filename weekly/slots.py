"""When the early extra reel goes out (New York). One place for the builder (weekly/run.py) and the watchdog.
Test (owner, 2026-12-23: "you can move it to 7 p.m."): two weeks at 7 PM instead of 7 AM, then back to 7 AM by itself
unless the owner keeps it (then change LAST)."""
import datetime as dt

FIRST, LAST = "2026-12-25", "2027-01-07"


def at(date, hm):
    """date "YYYY-MM-DD" + the slot's normal time -> the time it really goes out."""
    return "19:00" if hm == "07:00" and FIRST <= date <= LAST else hm


def build_from(when):
    """When the reel for this slot is made (owner, 2026-12-24: "Monday morning, you will build Monday's reels, and then Tuesday you
    will build Tuesday ... I don't want to have a lot to fix when something goes wrong"): from 6 AM New York on its own day, so a
    failed try can run again before it posts. A morning slot (7 AM) can't be made that same morning: from 6 PM the evening before."""
    if when.hour >= 12:
        return when.replace(hour=6, minute=0)
    return (when - dt.timedelta(days=1)).replace(hour=18, minute=0)


def words(date, text):
    """Same for a sentence that says 7 AM."""
    return text.replace("7 AM", "7 PM") if FIRST <= date <= LAST else text
