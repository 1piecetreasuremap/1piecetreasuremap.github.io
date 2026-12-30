"""The Investigator's own job (stage 5, owner 2026-12-30: "I allow you to build right now").
Before this it lived inside the post bot, so a broken post bot silenced it too ("a smoke alarm plugged into the oven").
Now its own GitHub workflow (investigator.yml) runs it: the ONE Cloudflare clock starts it every 10 minutes (:x5),
and its own slow hourly spare keeps it awake if that clock ever stops. The post bot only runs it as a fallback
when this job hasn't run for 25 minutes (removed after the new job has worked a day)."""
import json
import os
from datetime import datetime, timezone

import watchdog

STAMP = os.path.join(watchdog.DATA, "investigator.json")


def ran_lately(minutes=25):
    """True when this own job ran in the last `minutes` (the post bot then skips its fallback copy)."""
    try:
        with open(STAMP, encoding="utf-8") as h:
            last = datetime.fromisoformat(json.load(h)["last_run"])
        return (datetime.now(timezone.utc) - last).total_seconds() < minutes * 60
    except (FileNotFoundError, ValueError, KeyError):
        return False


def main():
    try:
        watchdog.run()
    finally:  # the stamp is written even if a check fails, so the bot's fallback doesn't double up
        watchdog.reminders()
        with open(STAMP, "w", encoding="utf-8") as h:
            json.dump({"last_run": datetime.now(timezone.utc).isoformat(timespec="seconds")}, h)


if __name__ == "__main__":
    main()
