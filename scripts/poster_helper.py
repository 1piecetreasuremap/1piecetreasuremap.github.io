"""Poster Helper (stage 8, owner 2026-12-31: "Start building").
The Poster (bot.yml) only gets posts out; the side jobs move here one at a time, so a stuck side job never holds up a post.
Its own GitHub workflow (poster_helper.yml): the ONE Cloudflare clock starts it every 10 minutes (:x8), the Investigator
starts it if that clock misses it. The Poster runs these jobs itself only when this one hasn't run for
45 minutes. The Investigator rings when it is late or when a job here fails twice in a row.
Moving a job here: add it to JOBS and take it out of add_stores.py, in the same save."""
import json
import os
import signal
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
STAMP = os.path.join(DATA, "poster_helper.json")


def trends():
    """Trend numbers (scripts/scout.py): looks again every 4 h by itself; Thursdays the top 3 ideas go to Discord once."""
    import scout
    scout.run()
    scout.weekly_note(datetime.now(ZoneInfo("America/New_York")))


def results():
    """Nightly results (scripts/score_keeper.py, moved here 2027-01-01): how our own posts did, once a night from 9 PM New York."""
    import score_keeper
    score_keeper.run()


def stores():
    """Store map + store channels (scripts/store_map.py, moved here 2027-01-02)."""
    import store_map
    store_map.run()


def prices():
    """Card prices + deck rules (scripts/update_prices.py, moved here 2027-01-02): new prices are in within 10 minutes of landing
    (about 3 PM New York); the daily 4:17 PM job finds them done. Takes 2-3 minutes once a day, else one quick look."""
    import update_prices
    update_prices.main()


# name: (job, most seconds it may take); together they must fit in the workflow's 16 minutes
JOBS = {"stores": (stores, 100), "results": (results, 240), "trends": (trends, 240), "prices": (prices, 300)}


class TooLong(BaseException):  # not an Exception, so a job's own "try again later" can't swallow it
    pass


def _ring(*_):
    raise TooLong("took too long")


def _stamp():
    try:
        with open(STAMP, encoding="utf-8") as h:
            return json.load(h)
    except (FileNotFoundError, ValueError):
        return {}


def ran_lately(minutes=45):
    try:
        last = datetime.fromisoformat(_stamp()["last_run"])
        return (datetime.now(timezone.utc) - last).total_seconds() < minutes * 60
    except (KeyError, ValueError):
        return False


def run_jobs():
    """Runs every job, each on its own: one that breaks or gets stuck never stops the next. Returns {name: problem or ''}."""
    out = {}
    for name, (job, limit) in JOBS.items():
        old = signal.signal(signal.SIGALRM, _ring)
        signal.alarm(limit)
        try:
            job()
            out[name] = ""
        except (Exception, SystemExit, TooLong) as error:
            out[name] = type(error).__name__
            print("Poster Helper: %s will be tried again: %s" % (name, type(error).__name__))
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)
    return out


def fallback():
    """Called by the Poster, last: does nothing while the Poster Helper is alive. Leaves no stamp, so the alarm still rings."""
    if ran_lately():
        print("Poster Helper: ran lately, nothing to do here.")
    else:
        run_jobs()


def main():
    failed = _stamp().get("failed", {})
    result = run_jobs()
    with open(STAMP, "w", encoding="utf-8") as h:
        json.dump({"last_run": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "failed": {n: failed.get(n, 0) + 1 for n, why in result.items() if why}}, h)


if __name__ == "__main__":
    try:
        main()
    finally:
        try:
            import safe_save
            safe_save.save("Poster Helper")
        except Exception as error:
            print("Safe save: %s" % type(error).__name__)
    sys.exit(0)
