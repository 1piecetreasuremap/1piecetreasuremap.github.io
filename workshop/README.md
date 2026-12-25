# Workshop (Gear Captain's team)

The Workshop looks after our tools. It works for every account, free, with the Mac off.

| Who | Does | Where it runs | When |
|---|---|---|---|
| Gear Captain (boss) | Posts the weekly report in Discord #gear-captain, passes your thumbs-up to the Social Agent | Cloudflare (team-boss) | Mondays from 9 AM New York |
| Updater | Checks the tools our GitHub videos use for newer versions. Reports only: nothing changes without the owner's yes | Cloudflare (team-boss) | Same run |
| Seeker | Finds Claude skills on GitHub that are rising fast, up to 3, each with its link | Cloudflare (team-boss) | Same run |

- `record.json`: one entry per week (what Updater and Seeker found). Written by Gear Captain; never edit by hand.
- Alarm: the Investigator (scripts/watchdog.py) rings if a weekly report is more than 8 days old, or Gear Captain keeps hitting a problem.
- Code: the Social Agent's engine/team-boss-worker/worker.js (search "Gear Captain").
