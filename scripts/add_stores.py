#!/usr/bin/env python3
"""The Poster's run: every post that is due goes out from here. Side jobs are in poster_helper.py (stage 8);
the store map, which gave this file its name, is store_map.py since Jan 2, 2027."""
import os
import sys

import bot
import market_watch
import social
import meta_report


def fresh():
    """Start from the newest saved data (added 2026-12-09). Two bot runs can start at the same minute (the
    timer and the extra trigger); the second one used to get the data from before the first one saved,
    and posted the Dragon's Roar reel twice. Any change made earlier in this run is kept."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    import subprocess
    run = lambda *a: subprocess.run(["git"] + list(a), capture_output=True, text=True)
    stashed = "No local changes" not in run("stash", "--include-untracked").stdout
    run("fetch", "-q", "origin", "main")
    run("reset", "-q", "--hard", "origin/main")
    if stashed and run("stash", "pop").returncode:
        # A clash left conflict marks in a file (spoilers.json got committed broken, 2026-12-12 to 12-14).
        # Keep the saved (newest) version of any clashing file, never the marks; keep the rest of this run's changes.
        clashed = [f for f in run("diff", "--name-only", "--diff-filter=U").stdout.split() if f]
        for f in clashed:
            run("checkout", "HEAD", "--", f)
        run("reset", "-q")
        run("stash", "drop")
        print("Fresh start: kept the saved version of %s; this run's other changes kept." % (", ".join(clashed) or "nothing"))


def main():
    fresh()
    try:  # backup for the daily price job, which GitHub sometimes skips
        import update_prices
        update_prices.main()
    except (Exception, SystemExit) as error:  # never stop the map
        print("Prices will be tried again: %s" % error)
    try:
        meta_report.maybe_post()
    except Exception as error:  # the report must never stop the map
        print("Meta report will be tried again: %s" % type(error).__name__)
    try:
        market_watch.maybe_post()
    except Exception as error:  # never stop the map
        print("Market watch will be tried again: %s" % type(error).__name__)
    try:  # the Investigator has its own job since 2026-12-30 (stage 5); this copy is only a fallback until that job has worked a day
        import investigator
        if investigator.ran_lately():
            print("Investigator: its own job ran lately, nothing to do here.")
        else:
            investigator.main()
    except Exception as error:  # never stop the map
        print("Watchdog will be tried again: %s" % type(error).__name__)
    try:
        import scheduled_reels
        scheduled_reels.run()
        scheduled_reels.run_photos()
    except Exception as error:  # never stop the map
        print("Scheduled reels will be tried again: %s" % type(error).__name__)
    try:  # before YouTube, so a bad reel never gets there
        import reel_watch
        reel_watch.run()
    except Exception as error:  # never stop the map
        print("Reel check will be tried again: %s: %s" % (type(error).__name__, error))
    try:
        import youtube
        youtube.run()
    except Exception as error:  # never stop the map
        print("YouTube will be tried again: %s" % type(error).__name__)
    try:
        market_watch.ygo_maybe_post()
    except Exception as error:  # never stop the map
        print("Yu-Gi-Oh market watch will be tried again: %s" % type(error).__name__)
    try:
        import crew_bounty
        crew_bounty.run()
    except Exception as error:  # never stop the map
        print("Bounty will be tried again: %s" % error)
    try:
        import kit_cleanup
        kit_cleanup.run()
    except Exception as error:  # never stop the map
        print("✅ cleanup will be tried again: %s" % type(error).__name__)
    try:
        social.publish()
    except Exception as error:  # never stop the map
        print("Social will be tried again: %s" % type(error).__name__)
    try:  # "coming soon" products + new card reveals every run, not only at :11 (owner, 2026-12-11:
        # "Scan for coming soon and post them as soon as possible"). Last, so it never delays a post.
        import watch_spoilers
        if watch_spoilers.minutes_since_check() >= 15:
            import watch_products
            watch_products.main(["check", "--yes"])
    except (Exception, SystemExit) as error:  # never stop the map
        print("Product/spoiler scan will be tried again: %s" % type(error).__name__)
    try:  # side jobs that moved to the Poster Helper (stage 8, 2026-12-31): only a spare here, if that job stops
        import poster_helper
        poster_helper.fallback()
    except Exception as error:  # never stop the map
        print("Poster Helper spare will be tried again: %s" % type(error).__name__)


if __name__ == "__main__":
    try:
        main()
    except bot.BotError as error:
        sys.exit("Problem: %s" % error)
    finally:  # the run's save can't be lost to a push conflict (Dec 15 triple pull post)
        try:
            import safe_save
            safe_save.save()
        except Exception as error:
            print("Safe save: %s" % error)
