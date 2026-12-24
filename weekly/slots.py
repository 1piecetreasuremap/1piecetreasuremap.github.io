"""When the early extra reel goes out (New York). One place for the builder (weekly/run.py) and the watchdog.
Test (owner, 2026-12-23: "you can move it to 7 p.m."): two weeks at 7 PM instead of 7 AM, then back to 7 AM by itself
unless the owner keeps it (then change LAST)."""
FIRST, LAST = "2026-12-25", "2027-01-07"


def at(date, hm):
    """date "YYYY-MM-DD" + the slot's normal time -> the time it really goes out."""
    return "19:00" if hm == "07:00" and FIRST <= date <= LAST else hm


def words(date, text):
    """Same for a sentence that says 7 AM."""
    return text.replace("7 AM", "7 PM") if FIRST <= date <= LAST else text
