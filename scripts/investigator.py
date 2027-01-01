"""The Investigator's own job (stage 5, owner 2026-12-30: "I allow you to build right now").
Before this it lived inside the post bot, so a broken post bot silenced it too ("a smoke alarm plugged into the oven").
Now its own GitHub workflow (investigator.yml) runs it: the ONE Cloudflare clock starts it every 10 minutes (:x5),
and its own slow hourly spare keeps it awake if that clock ever stops. The post bot only runs it as a fallback
when this job hasn't run for 25 minutes.
Since 2026-12-31 (tidy plan, owner's go) it is also the ONE spare for the clock: start_missed() starts the Poster, the
Poster Helper or a due reel when the clock missed them, so those jobs need no spare timers of their own."""
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone

import watchdog

STAMP = os.path.join(watchdog.DATA, "investigator.json")
WAKE = os.path.join(watchdog.DATA, "wake_watchman.json")  # its push wakes the cloud Watchman (step 2: no timer of its own)


def ran_lately(minutes=25):
    """True when this own job ran in the last `minutes` (the post bot then skips its fallback copy)."""
    try:
        with open(STAMP, encoding="utf-8") as h:
            last = datetime.fromisoformat(json.load(h)["last_run"])
        return (datetime.now(timezone.utc) - last).total_seconds() < minutes * 60
    except (FileNotFoundError, ValueError, KeyError):
        return False


def _stamp(**new):
    try:
        with open(STAMP, encoding="utf-8") as h:
            old = json.load(h)
    except (FileNotFoundError, ValueError):
        old = {}
    if new:
        with open(STAMP, "w", encoding="utf-8") as h:
            json.dump({**old, **new}, h)
    return old


LATE = 25  # minutes without a new run = the clock (every 10 min) missed it at least twice
EVERY_10 = ("bot.yml", "poster_helper.yml")
# These follow every Poster run by themselves, but GitHub doesn't let them follow one that the Investigator started (tested 2026-12-31)
FOLLOW = {"card-watch.yml": {}, "weekly-build.yml": {"dry_run": "false", "follow": "true"}}


def _github(path, body=None):
    req = urllib.request.Request("https://api.github.com/repos/%s/actions/workflows/%s" % (os.environ["GITHUB_REPOSITORY"], path),
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept": "application/vnd.github+json",
                                          "Content-Type": "application/json", "User-Agent": "investigator"})
    with urllib.request.urlopen(req, timeout=30) as r:
        text = r.read()
        return json.loads(text) if text else {}


def _state(workflow):
    """(is a run waiting or working now, minutes since the newest run was started)"""
    runs = _github(workflow + "/runs?per_page=10")["workflow_runs"]
    ages = [(datetime.now(timezone.utc) - datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))).total_seconds() / 60 for r in runs]
    return any(r["status"] != "completed" for r in runs), min(ages, default=10 ** 6)


def _reel_due():
    """reel_post.py's own answer. Without GITHUB_ACTIONS it doesn't reset this checkout; the reel job asks again itself before it posts."""
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}
    here = os.path.dirname(os.path.abspath(__file__))
    out = subprocess.run([sys.executable, os.path.join(here, "reel_post.py"), "due"], env=env, capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise RuntimeError("the reel check failed")
    return out.stdout.strip().endswith("yes")


def start_missed(late=LATE):
    """Starts what the clock missed. No double posts: one copy of a job runs at a time and every post records itself."""
    started, failed = [], []
    for workflow in EVERY_10 + ("reel.yml",):
        try:
            if workflow == "reel.yml" and not _reel_due():
                continue
            busy, age = _state(workflow)
            if busy or (workflow in EVERY_10 and age < late):
                continue
            _github(workflow + "/dispatches", {"ref": "main"})
            started.append(workflow)
        except Exception as error:
            failed.append(workflow)
            print("Investigator: couldn't check or start %s: %s" % (workflow, type(error).__name__))
    for workflow, inputs in FOLLOW.items() if "bot.yml" in started else ():
        try:
            _github(workflow + "/dispatches", {"ref": "main", "inputs": inputs})
            started.append(workflow)
        except Exception as error:
            failed.append(workflow)
            print("Investigator: couldn't start %s: %s" % (workflow, type(error).__name__))
    print("Investigator: started %s." % (", ".join(started) or "nothing, no job was missed"))
    was = _stamp().get("start_failed", {})
    _stamp(start_failed={w: was.get(w, 0) + 1 for w in failed})
    return started


def main():
    try:
        new = [p for p in watchdog.run() or [] if not p[0].startswith("run-")]  # a failed run is only told, it never wakes Claude (credit)
        if new:  # stage 5 step 2: the Watchman sleeps on a good day and is woken only when something is broken
            with open(WAKE, "w", encoding="utf-8") as h:
                json.dump({"wake": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                           "problems": [k for k, _ in new]}, h)
            print("Investigator: woke the Watchman for %d problem(s)." % len(new))
    finally:  # the stamp is written even if a check fails, so the bot's fallback doesn't double up
        watchdog.reminders()
        _stamp(last_run=datetime.now(timezone.utc).isoformat(timespec="seconds"))


if __name__ == "__main__":
    try:
        main()
    finally:  # after the look, so a job started here never hides a stopped clock from it
        start_missed(int(os.environ.get("LATE_AFTER") or LATE))
