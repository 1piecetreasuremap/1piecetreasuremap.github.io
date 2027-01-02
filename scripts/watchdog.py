"""Watchdog (added 2026-12-05 after the Yu-Gi-Oh! noon post was missed). Runs inside the bot on GitHub
every ~20 minutes. If a daily post is late, it says so ONCE in #post-kit, so nothing fails silently.
Nothing here needs the Mac."""
import json
import os
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import slot_times

NY = ZoneInfo("America/New_York")
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
STATE = os.path.join(DATA, "watchdog.json")
CONFIRM = 8  # alerts are instant otherwise (owner, 2026-12-27: "no need to wait"); this one second look only stops false alarms.
# minutes between the first and the second look at a problem
PIC_CHECK_FROM = "20261223-185845"  # picture posts made after this must have been checked (UTC)

# A warning turns into a ✅ when its problem is really over (owner, 2027-01-01: "I was only notified that something went wrong, and I wasn't
# notified about the fix"). Only problems whose absence PROVES it: "went out in the old look" never un-happens, it just leaves the list
# at midnight, so those stay warnings. Never add a key here without checking why its problem can leave the list.
OVER_TODAY = ("prices", "ygo-carousel", "ygo-reel", "op-carousel", "op-reel", "card-watch", "daily-message", "captions-day-", "trend-day-",
              "planner-day-", "combo-facts-", "slot-", "rulings-bank-", "quiz-bank-")  # about today only: a ✅ the same day or never
OVER = ("kit-done-button", "cloudflare-timer", "card-sheet", "no-set", "translate", "op-tracker", "set-tracker", "scan-", "scout-late",
        "scout-youtube", "scout-cloud", "helper-late", "helper-job-", "starter-", "job-missing-", "score-late", "score-part",
        "kit-done-stuck", "kit-done-mac", "check-it-waiting", "team-boss", "gear-captain", "cloud-watchman", "owner-links", "op-list-",
        "kit-timed-", "kit-picture-", "run-")  # not "kit-folders": unseen can also mean Discord did not answer
NOT_OVER = ("team-boss-stuck", "gear-captain-error", "cloud-watchman-notes")  # these also leave the list when team-boss itself is down
BACK = {}  # failed GitHub runs whose same job worked later: {"run-<id>": text}, filled by _failed_runs()
JOB_NAMES = {"Weekly reel build": "Daily reel builder", "Treasure Map bot": "Poster"}


# What the owner reads (owner, 2027-01-01: "I don't understand ... I'm feeling overwhelmed" ... "Yes, make them short"): one short plain line.
# The long text with every detail stays in data/watchdog.json, and "Check it" passes it on to Claude (kit_done.record_check).
# Start of the key: (the problem, what is true once it is over). %s = the name in quotes in the long text. Every key in OVER / OVER_TODAY needs its
# pair here, and the second line may only say what the problem's absence proves.
PLAIN = {
    "prices": ("today's card prices are late", "today's card prices are in"),
    "ygo-carousel": ("the Yu-Gi-Oh! price pictures are late", "the Yu-Gi-Oh! price pictures are made"),
    "op-carousel": ("the One Piece price pictures are late", "the One Piece price pictures are made"),
    "ygo-reel": ("the Yu-Gi-Oh! price video is late", "the Yu-Gi-Oh! price video is out"),
    "op-reel": ("the One Piece price video is late", "the One Piece price video is out"),
    "card-watch": ("the Card Watch price alerts are late", "the Card Watch price alerts went out"),
    "daily-message": ("the 8:30 PM daily message is late", "the daily message was sent"),
    "captions-day-": ("today's new captions are late, posts use older ones", "today's new captions are written"),
    "trend-day-": ("today's trend report is late", "today's trend report is in"),
    "planner-day-": ("today's plan is late", "today's plan is written"),
    "combo-facts-": ("the tournament results for Friday's combo videos are missing", "the tournament results are in"),
    "slot-": ("today's reel is not made yet", "today's reel is made"),
    "rulings-bank-": ("the ruling videos are running out of episodes", "the ruling videos have enough episodes again"),
    "quiz-bank-": ("the Saturday quiz is running out of cards", "the Saturday quiz has enough cards again"),
    "kit-done-button": ("the Done buttons are not working", "the Done buttons work again"),
    "kit-done-stuck": ("the clean up after a Done tap is stuck", "the clean up after Done works again"),
    "kit-done-mac": ("the Mac has not cleaned up finished posts for 3 days", "the Mac cleaned up the finished posts"),
    "kit-timed-": ("the reel \"%s\" is not in your post kit yet", "the reel \"%s\" is in your post kit"),
    "kit-picture-": ("a picture post is not in your post kit yet", "the picture post is in your post kit"),
    "cloudflare-timer": ("the clock that starts the posts stopped", "the clock that starts the posts works again"),
    "card-sheet": ("new cards are waiting for their English text", "the new cards have their English text"),
    "no-set": ("a new card is waiting, its set was not found", "no new card is waiting for its set anymore"),
    "translate": ("new cards are waiting for a translation", "the new cards are translated"),
    "op-tracker": ("the One Piece set picture is late", "the One Piece set picture is not waiting anymore"),
    "set-tracker": ("the new set picture is late", "the new set picture is not waiting anymore"),
    "scan-": ("the search for new cards is not working", "the search for new cards works again"),
    "scout-late": ("the search for trends is late", "the search for trends works again"),
    "scout-youtube": ("the search for trends can't read YouTube", "the search for trends reads YouTube again"),
    "scout-cloud": ("there are no new ideas for 2 days", "new ideas are coming in again"),
    "helper-late": ("the Poster Helper is late, your posts are fine", "the Poster Helper works again"),
    "helper-job-": ("a side job failed twice, your posts are fine", "the side job works again"),
    "starter-": ("the Investigator can't restart missed jobs", "the Investigator can restart missed jobs again"),
    "job-missing-": ("one of the bot's jobs is missing", "the bot's missing job is back"),
    "score-late": ("our numbers were not collected for a day", "our numbers are collected again"),
    "score-part": ("one app's numbers can't be read", "every app's numbers can be read again"),
    "score-bosses": ("the results are not reaching the teams", "the results reach the teams again"),
    "check-it-waiting": ("a Check it tap is still waiting for its answer", "the Check it tap is answered"),
    "team-boss": ("the Research boss on Discord is not working", "the Research boss on Discord works again"),
    "gear-captain": ("the Tools report is late", "the Tools report is not late anymore"),
    "cloud-watchman": ("the Watchman has not checked a problem yet", "the Watchman checked"),
    "owner-links": ("the links you saved are not studied yet", "the links you saved are studied"),
    "op-list-": ("a One Piece starter deck has no card list", "the One Piece starter deck has its card list"),
}
RUN = re.compile(r"the (.+?) (?:failed on GitHub|tripped) at ")


def plain(key, text, over=False):
    """One short line for the owner. No pair for this key = the long text without brackets, links and instructions."""
    if key.startswith("run-"):
        m = RUN.match(text)
        name = m.group(1) if m else "a job"
        name = {"Market Watch reels": "price video job"}.get(name, name)
        return "the %s works again" % name if over else "the %s stopped with an error" % name
    hit = max((k for k in PLAIN if key == k or (key.startswith(k) and (k.endswith("-") or k in ("scan-",)))), key=len, default="")
    if hit:
        line, name = PLAIN[hit][1 if over else 0], re.search(r'"(.+)"', text)
        return line.replace('"%s" ', "").replace("%s", name.group(1)[:70] if name else "") if not name else line.replace("%s", name.group(1)[:70])
    line = re.sub(r"\s*\([^()]*\)", "", re.sub(r"https?://\S+", "", text))
    line = re.split(r"(?:: tell the Social Agent|, e\.g\.|\. (?=[A-Z]))(?=(?:[^\"]*\"[^\"]*\")*[^\"]*$)", line)[0].strip(" .:;,")
    return line if len(line) <= 140 else line[:137].rsplit(" ", 1)[0] + "..."


def message(wrong=(), fixed=()):
    """The whole Discord message: one line per thing, the same line never twice. wrong / fixed = [(key, long text)]."""
    bad = list(dict.fromkeys(plain(k, t) for k, t in wrong))
    good = list(dict.fromkeys(plain(k, t, True) for k, t in fixed))
    return "\n".join(["⚠️ **Problem:** %s." % t for t in bad] + ["✅ **Fixed:** %s." % t for t in good])[:1900]


def _read(name):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as h:
            return json.load(h)
    except (FileNotFoundError, ValueError):
        return {}


def problems(now):
    today, hm = now.strftime("%Y-%m-%d"), now.hour * 100 + now.minute
    found = []
    ygo, reel, market = _read("ygo_market.json"), _read("reel.json"), _read("market.json")
    # Since 2026-12-24 (new schedule): YGO photos ~+15 min, OP photos ~+30, OP reel ~+45, then the Tomb reel ~+115. Before that:
    # Owner 2026-12-11: YGO carousel ~+30 min after prices, YGO reel ~+40, OP carousel ~+70, OP reel ~+80
    # (a reel waits up to 35 min for its own carousel, so the reel alarms allow for that). 2026-12-24: the Tomb look takes
    # ~41 min to make and the One Piece reel waits in the same line, so both reel alarms wait 30-35 min longer.
    stamp = str(ygo.get("updated", ""))
    try:
        after = (now - datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z")).total_seconds() / 60 if stamp else -1
    except ValueError:
        after = -1
    # Today's prices only (New York date). Before 2026-12-11 this was "within 12 hours", so just after midnight
    # yesterday's 3 PM prices counted as today's and the watchdog cried wolf about the One Piece carousel.
    landed_today = after >= 0 and datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z").astimezone(NY).strftime("%Y-%m-%d") == today
    if hm >= 1730 and not landed_today:
        found.append(("prices", "today's prices haven't come out yet, so tomorrow morning's Market Watch pictures can't be made"))
    # Market Watch pictures: both games in the post kit by 8 AM, the owner picks when to post (owner, 2027-01-01)
    try:
        import market_watch
        for game, name, state in (("ygo", "Yu-Gi-Oh!", ygo), ("op", "One Piece", market)):
            if now.date() >= market_watch.TEST_START and hm >= 800 and state.get("day") != today:
                found.append((game + "-carousel", "the %s Market Watch pictures (8 AM) haven't been made today" % name))
            made = [i["id"] for i in _read("social_queue.json") or [] if i["id"].split("-", 2)[-1].rstrip("abcdefghij") == ("market-ygo" if game == "ygo" else "market")
                    and datetime.strptime(i["id"][:15], "%Y%m%d-%H%M%S").replace(tzinfo=ZoneInfo("UTC")).astimezone(NY).strftime("%Y-%m-%d") == today]
            if len(made) > 1:
                found.append(("market-double-%s-%s" % (game, today), "two %s Market Watch picture posts were made today: post only one" % name))
    except Exception as error:
        print("Watchdog: Market Watch times not checked (%s)." % type(error).__name__)
    if ygo.get("day") == today and ygo.get("look") == "old":  # Manga look since 2026-12-24
        found.append(("ygo-manga", "the Yu-Gi-Oh! Market Watch pictures went out in the old look, the Manga look failed"))
    if market.get("day") == today and market.get("look") == "old":  # Bounty Wall since 2026-12-24
        found.append(("op-bounty", "the One Piece Market Watch pictures went out in the old look, the Bounty Wall look failed"))
    y = reel.get("ygo", {})
    if landed_today and after >= 150 and y.get("made") == today and y.get("posted") != today:
        found.append(("ygo-reel", "the Yu-Gi-Oh! Market Watch reel hasn't posted today"))
    for name, part in (("One Piece", reel), ("Yu-Gi-Oh!", y)):  # the plan reaches the reel machine since 2027-01-01 (weekly/reel_plan.py)
        if today >= "2027-01-01" and (part.get("card3d") or {}).get("day") == today and part["card3d"].get("lines", "own") == "own":
            found.append(("reel-plan-%s-%s" % ("op" if name == "One Piece" else "ygo", today),
                          "today's %s Market Watch reel was made without the Daily Planner's lines (spare wording used)" % name))
    if (y.get("card3d") or {}).get("day") == today and y["card3d"].get("look") == "old":  # Tomb look since 2026-12-24
        found.append(("ygo-tomb", "the Yu-Gi-Oh! Market Watch reel went out in the old look, the Tomb look failed"))
    if (reel.get("card3d") or {}).get("day") == today and reel["card3d"].get("look") == "old":  # Sea Map look since 2026-12-24
        found.append(("op-seamap", "the One Piece Market Watch reel went out in the old look, the Sea Map look failed"))
    if landed_today and after >= 100 and reel.get("made") == today and reel.get("posted") != today:
        found.append(("op-reel", "the One Piece Market Watch reel hasn't posted today"))
    try:  # the Cloudflare helper behind Card Watch AND the #post-kit Done button must answer (owner, 2026-12-21: "Add the button")
        import urllib.request
        with urllib.request.urlopen(urllib.request.Request("https://card-watch.cloudfare-9bb.workers.dev",
                                                           headers={"User-Agent": "watchdog"}), timeout=20) as r:
            helper_ok = r.read().decode().startswith("Card Watch")
    except Exception as e:  # a cloud check-up session's own network refusing the host is not the helper being down (2026-12-25)
        helper_ok = None if "agent proxy" in str(e) else False
    if helper_ok is None:
        helper_ok = True  # can't see it from here; the GitHub/Mac runs still check it
    if not helper_ok:
        found.append(("kit-done-button", "the Cloudflare helper isn't answering: #post-kit Done buttons and Card Watch taps won't work"))
    try:  # the post kit's six folders (owner, 2027-01-01): all there, all private
        import kit_folders
        found += [("kit-folders", t) for t in kit_folders.problems()[:1]]
    except Exception as error:  # Discord not answering is not a missing folder
        print("Watchdog: post kit folders not checked (%s)." % type(error).__name__)
    # the owner's daily message (Cloudflare timer, 8:30 PM NY; 2026-12-23): still not sent at 9:15 PM = say so
    if hm >= 2115 and today >= "2026-12-24":
        try:
            import urllib.request
            with urllib.request.urlopen(urllib.request.Request("https://treasure-map-timer.cloudfare-9bb.workers.dev/daily",
                                                               headers={"User-Agent": "watchdog"}), timeout=20) as r:
                daily_sent = json.load(r).get("sent")
        except Exception as e:  # same: a blocked check-up network can't see the timer, so don't call it unsent
            daily_sent = today if "agent proxy" in str(e) else None
        if daily_sent != today:
            found.append(("daily-message", "the daily message (8:30 PM) wasn't sent"))
    try:  # the Cloudflare on-time timer (bot-timer/) starts the bot at :00/:10/:20...; the Investigator (own hourly timer) is its only spare since 2026-12-31
        import urllib.request
        head = {"User-Agent": "watchdog", "Accept": "application/vnd.github+json"}
        if os.environ.get("GH_TOKEN"):
            head["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
        runs = json.load(urllib.request.urlopen(urllib.request.Request(
            "https://api.github.com/repos/1piecetreasuremap/1piecetreasuremap.github.io/actions/workflows/bot.yml/runs"
            "?event=workflow_dispatch&per_page=20", headers=head), timeout=20))["workflow_runs"]
        since = (datetime.utcnow() - timedelta(minutes=25)).strftime("%Y-%m-%dT%H:%M")
        # Which runs are the timer's: Cloudflare's :x0 tick fires at about :x0:59, so its run shows as :x0:5x or :x1:00-:x1:02.
        # An older outside trigger starts the bot at :x1:04-:x1:05 (11/31/51) and must not count (it would hide a dead timer).
        # Before 2026-12-22 the check went by minute only and missed the :11/:31/:51 timer runs = false alarms (owner: "frequently").
        def _timer_run(r):
            m, s = int(r["created_at"][14:16]), int(r["created_at"][17:19])
            return m % 10 == 0 or (m % 10 == 1 and s <= 2)
        if not any(r["created_at"][:16] >= since and _timer_run(r) for r in runs):
            found.append(("cloudflare-timer", "the Cloudflare on-time timer hasn't started the bot in 25 minutes (the Investigator starts the missed jobs itself about once an hour until it's back)"))
    except Exception:
        pass  # GitHub didn't answer: check again next run
    cw = _read("card_watch.json")  # Card Watch alerts: should follow the prices within ~1 hour
    if landed_today and after >= 60 and cw.get("watching") and cw.get("stamp") != stamp:
        found.append(("card-watch", "Card Watch price alerts haven't gone out after today's prices"))
    try:
        from social import TT_START, TT_DRAFTS
    except Exception:
        TT_START = "99999999"
        TT_DRAFTS = False
    for item in _read("social_queue.json") if isinstance(_read("social_queue.json"), list) else []:
        if item.get("tries", 0) >= 2 and not item.get("ig"):
            found.append(("queue-" + item["id"], "a post (%s) failed twice on Instagram" % item["id"]))
        # TikTok photo draft (owner, 2026-12-14: "make sure everything is working for the future"): every picture post
        # that is live on Instagram must have its TikTok draft sent within an hour, or the watchdog says so.
        made = str(item.get("joined") or item.get("made", ""))  # joined = when a timed photo post entered the queue
        try:
            age = (now - datetime.strptime(made[:13], "%Y%m%d-%H%M").replace(tzinfo=ZoneInfo("UTC"))).total_seconds() / 60
        except ValueError:
            age = -1
        if (TT_DRAFTS and os.environ.get("TIKTOK_REFRESH_TOKEN", "").strip() and (str(item.get("made", "")) >= TT_START or "tt" in item) and item.get("ig")
                and item.get("tt", False) is False and age >= 60):
            found.append(("tiktok-" + item["id"], "the TikTok draft for %s hasn't gone out" % item["id"]))
        # the checker looks at every picture post first (owner, 2026-12-23)
        if made >= PIC_CHECK_FROM and item.get("ig") and not item.get("checked"):
            found.append(("pic-check-" + item["id"], "the picture post %s went out without its check" % item["id"]))
        if made >= "20261225" and item.get("kit") is False and not item.get("hold") and 20 <= age < 4320:
            found.append(("kit-picture-" + item["id"], "a picture post (%s) hasn't reached the post kit" % item["id"]))  # the owner posts from there
        if item.get("hold") and not item.get("hold_msg") and not item.get("ig") and age >= 20:
            found.append(("pic-hold-" + item["id"], "a picture post is on hold but the message to you didn't go out (%s)" % item["id"]))
        if item.get("hold_msg") and not item.get("hold_ok") and not item.get("hold_no") and not item.get("ig"):
            import hold
            if hold.lost(item["hold_msg"]):  # 2026-12-24: the owner's 👍 went away with the message
                found.append(("pic-hold-lost-" + item["id"], "a picture post is on hold and its message is gone, so a 👍 can't be read (%s)" % item["id"]))
        if item.get("ig") and item.get("stories") and not item.get("st") and age >= 90:  # Instagram stories (2026-12-21)
            found.append(("story-" + item["id"], "the Instagram stories for %s haven't all gone up" % item["id"]))
    for item in _read("scheduled_reels.json") if isinstance(_read("scheduled_reels.json"), list) else []:
        if item.get("tries", 0) >= 2:
            found.append(("timed-" + item["at"], "the timed reel \"%s\" failed twice" % item["label"]))
    reels = _read("scheduled_reels.json") if isinstance(_read("scheduled_reels.json"), list) else []
    # Owner, 2026-12-14: "from now on, anything we do will be under watchdog watch" -> Threads, YouTube, scanners,
    # late timed reels.
    found += _more(now, today, hm, reels, TT_START)
    found += _weekly_build(now, reels)
    found += _combo_scripts(now, reels)
    found += _failed_runs(now)
    for day in (now,) if now.strftime("%H:%M") >= slot_times.BUILT_BY else ():  # made on their own day from 4:40 AM, in the kit before 8 (2027-01-02)
        for at, kind, game in slot_times.slots_on(day.date()):  # the week plan lives in weekly/slots.py (2026-12-24)
            left = (datetime.strptime(at, "%Y-%m-%d %H:%M").replace(tzinfo=now.tzinfo) - now).total_seconds() / 3600
            if left > -12 and not slot_times.filled(reels, at, kind):
                found.append(("slot-%s-%s" % (at.replace(" ", "-"), game), "today's reel is not made yet: %s, %s (%s)%s" % (
                    slot_times.STARTS[kind].title(), {"op": "One Piece", "ygo": "Yu-Gi-Oh!"}[game], at, _build_why())))
    return found


def _combo_scripts(now, reels, folder=None):
    """Meta Decks - Combos (2026-12-25): on Friday the Script Writer writes both scripts (1 AM) and checks them again (1:30, spare 5 AM),
    all on the one clock (owner, 2027-01-02). Missing at 1:50 or unchecked at 5:20 = said at once, so there is time to make them."""
    found, folder = [], folder or os.path.join(DATA, "..", "weekly", "combos", "scripts")
    if now.weekday() == 4 and 45 <= now.hour * 60 + now.minute < 12 * 60:  # the real tournament results the Script Writer needs (Jan 1, 2027: empty, nobody knew)
        try:
            with open(os.path.join(folder, "..", "facts.json"), encoding="utf-8") as h:
                facts = json.load(h)
            for game in ("ygo", "op"):
                if facts.get("made", "")[:10] != now.strftime("%Y-%m-%d") or not (facts.get(game) or {}).get("decks"):
                    found.append(("combo-facts-" + game, "the %s tournament results for the Script Writer came back empty" % {"op": "One Piece", "ygo": "Yu-Gi-Oh!"}[game]))
        except (FileNotFoundError, ValueError):
            pass  # not in the Mac's copy
    if now.hour * 60 + now.minute < 1 * 60 + 50:
        return found
    for at, kind, game in slot_times.slots_on(now.date()):
        if kind != "combo-long" or at <= now.strftime("%Y-%m-%d %H:%M") or slot_times.filled(reels, at, kind):
            continue
        name = {"op": "One Piece", "ygo": "Yu-Gi-Oh!"}[game]
        try:
            with open(os.path.join(folder, "%s-%s.json" % (at[:10], game)), encoding="utf-8") as h:
                ok = (json.load(h).get("judge") or {}).get("ok")
        except (FileNotFoundError, ValueError):
            found.append(("combo-script-%s-%s" % (at[:10], game), "today's %s Meta Decks video (%s) has no script: the Friday cloud helper did not write it. "
                          "Tell the Social Agent \"write today's combo\"" % (name, at)))
            continue
        if not ok and now.hour * 60 + now.minute >= 5 * 60 + 20:
            found.append(("combo-check-%s-%s" % (at[:10], game), "today's %s Meta Decks video (%s) did not pass its second check, so it will wait for your OK" % (name, at)))
    return found


def _weekly_build(now, reels):
    """GitHub workflow "weekly-build" (weekly/run.py, 2026-12-14; owner: "anything we do will be under watchdog watch").
    Empty slots are checked in _more() on the day itself (reels are made day by day since 2026-12-24). Here, every day: the
    researched rulings bank must hold at least 4 more weeks (data/weekly_build.json "rulings_bank", written by the build)."""
    found = []
    bank = _read("weekly_build.json").get("rulings_bank") or {}
    if bank and bank.get("weeks_left", 99) < 4:
        found.append(("rulings-bank-" + now.strftime("%Y-%m-%d"), "the rulings bank has only %s week(s) left (%s): "
                      "the Rulings Researcher (one clock, 3 AM) did not refill it: tell the Social Agent \"fill the rulings bank\"" % (bank.get("weeks_left"), bank.get("detail", ""))))
    bank = _read("weekly_build.json").get("quiz_bank") or {}  # Saturday Quiz cards (2026-12-25)
    if bank and bank.get("weeks_left", 99) < 4:
        found.append(("quiz-bank-" + now.strftime("%Y-%m-%d"), "the Saturday quiz has cards for only %s more week(s) (%s): tell the Social Agent \"fill the quiz bank\""
                      % (bank.get("weeks_left"), bank.get("detail", ""))))
    # Starter Decks go strictly in order, never skipped (owner, 2026-12-25): a coming One Piece starter with no card list = ask the owner
    for code in _read("weekly_build.json").get("op_lists_needed", []) or []:
        found.append(("op-list-" + code, "Starter Decks: I can't find the card list (how many of each card) for One Piece %s. "
                      "Please send it here and the Social Agent will use it. Nothing is skipped: the decks wait in order until it comes" % code))
    # 3D cards + upscaled pictures in every reel (owner, 2026-12-17): any built reel or today's Market Watch reel without them
    for r in _read("weekly_build.json").get("results", []) or []:
        c3 = r.get("card3d")
        if r.get("ok") and isinstance(c3, dict) and not c3.get("ok"):
            found.append(("card3d-" + str(r.get("id")), "the reel \"%s\" was built without all its 3D cards / sharper pictures (%s)"
                          % (r.get("label") or r.get("id"), c3.get("why", "")[:200])))
        if r.get("ok") and isinstance(c3, dict) and c3.get("bleached"):   # the clean picture was used, but the 3D light is off (2026-12-23)
            found.append(("card3d-light-" + str(r.get("id")), "%d card(s) came out washed out in 3D in the reel \"%s\" (the clean picture was used instead)"
                          % (c3["bleached"], r.get("label") or r.get("id"))))
        # every weekly reel is made with a voice; silent = the voice check failed 3 times (2026-12-22: a test build hid one)
        if r.get("ok") and "voice" in r and not r["voice"]:
            found.append(("silent-" + str(r.get("id")), "the reel \"%s\" was built WITHOUT a voice: tell the Social Agent to rebuild it before it posts"
                          % (r.get("label") or r.get("id"))))
    reel = _read("reel.json")
    watch = _read("reel_watch.json")   # the reel checker (reel_watch.py, 2026-12-22): alive, and every live reel checked
    if isinstance(watch, dict) and watch.get("ran"):
        mins = lambda t: (now - datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=ZoneInfo("UTC"))).total_seconds() / 60
        if mins(watch["ran"]) > 90:
            found.append(("reel-check-dead", "the reel checker hasn't run for %d min" % mins(watch["ran"])))
        for key, r in watch.get("reels", {}).items():
            if not r.get("done") and r.get("first") and 60 < mins(r["first"]) < 1440:
                found.append(("reel-check-" + key, "a live reel could not be checked for over an hour (%s, %s)" % (key, r.get("why", ""))))
    for name, part in (("One Piece", reel), ("Yu-Gi-Oh!", reel.get("ygo", {}) if isinstance(reel, dict) else {})):
        c3 = part.get("card3d") if isinstance(part, dict) else None
        if isinstance(c3, dict) and str(c3.get("check", "ok")) != "ok" and c3.get("day") == now.strftime("%Y-%m-%d"):
            found.append(("reel-check-mw-%s-%s" % (name, c3["day"]), "today's %s Market Watch reel posted without its check (%s)" % (name, c3["check"])))
        c3 = part.get("card3d") if isinstance(part, dict) else None
        if isinstance(c3, dict) and not c3.get("ok") and not c3.get("approved") and c3.get("day") == now.strftime("%Y-%m-%d"):
            found.append(("card3d-mw-%s-%s" % (name, c3["day"]), "today's %s Market Watch reel went out without all its 3D cards / sharper pictures (%s)"
                          % (name, c3.get("why", "")[:200])))
        if isinstance(c3, dict) and c3.get("bleached") and c3.get("day") == now.strftime("%Y-%m-%d"):
            found.append(("card3d-light-mw-%s-%s" % (name, c3["day"]), "%d card(s) came out washed out in 3D in today's %s Market Watch reel "
                          "(the clean picture was used instead)" % (c3["bleached"], name)))
        # 2026-12-22: the 3D tools took 6 min to get ready (normally seconds) and ate the 3D time
        if isinstance(c3, dict) and (c3.get("setup") or 0) > 240 and c3.get("day") == now.strftime("%Y-%m-%d"):
            found.append(("setup3d-mw-%s-%s" % (name, c3["day"]), "getting the 3D tools ready took %d min for today's %s Market Watch reel "
                          "(normally seconds)" % (c3["setup"] // 60, name)))
        # price glitch guard (Dec 17: Ace "+2350%" went out): no move over 4x in today's Market Watch
        inp = part.get("input") if isinstance(part, dict) else None
        if isinstance(inp, dict) and part.get("made") == now.strftime("%Y-%m-%d"):
            for m in (inp.get("up") or []) + (inp.get("down") or []):
                b, n = m.get("before") or 0, m.get("now") or 0
                if b > 0 and n > 0 and (n / b > 4 or b / n > 4):
                    found.append(("glitch-mw-%s-%s" % (name, part["made"]), "today's %s Market Watch has a fake-looking price move: %s $%.2f -> $%.2f"
                                  % (name, m.get("name", "?")[:60], b, n)))
    return found


def _build_why():
    st = _read("weekly_build.json")
    why = "; ".join(sorted({r.get("why", "") for r in st.get("results", []) or [] if not r.get("ok") and r.get("why")}))[:300]
    return ", last build run: %s%s" % (st.get("last_run", "never"), "; " + why if why else "")


def _ago(stamp, now):
    """Minutes since an ISO time (UTC or with offset); a huge number when missing or unreadable."""
    try:
        t = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))  # the Mac's older Python can't read Z
        return (now - (t if t.tzinfo else t.replace(tzinfo=ZoneInfo("UTC")))).total_seconds() / 60
    except ValueError:
        return 10 ** 6


def _github(path):
    import urllib.request
    head = {"User-Agent": "watchdog", "Accept": "application/vnd.github+json"}
    if os.environ.get("GH_TOKEN"):
        head["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    url = "https://api.github.com/repos/1piecetreasuremap/1piecetreasuremap.github.io/actions/" + path
    with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=20) as r:
        return json.load(r)


def _failed_runs(now, get=_github):
    """GitHub runs that failed in the last 6 hours (moved here from the Mac's 2-hour check, 2027-01-01). Fixed = the SAME job worked in a
    newer run; a newer run that had nothing to do is no proof. Website updates are left to the Mac check."""
    BACK.clear()
    found, since = [], (now - timedelta(hours=6)).astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        bad = [r for r in get("runs?status=failure&per_page=30")["workflow_runs"] if r["created_at"] >= since and not r["name"].startswith("pages build")]
        for run in bad[:5]:
            left = {j["name"] for j in get("runs/%s/jobs?per_page=100" % run["id"])["jobs"] if j["conclusion"] == "failure"}
            newer = get("workflows/%s/runs?status=completed&per_page=50&created=%%3E%s" % (run["workflow_id"], run["created_at"]))["workflow_runs"] if left else []
            for later in sorted(newer, key=lambda r: r["created_at"]):
                if later["conclusion"] in ("success", "failure") and left:
                    left -= {j["name"] for j in get("runs/%s/jobs?per_page=100" % later["id"])["jobs"] if j["conclusion"] == "success"}
                if not left:
                    at = datetime.fromisoformat(later["created_at"].replace("Z", "+00:00")).astimezone(NY).strftime("%-I:%M %p")
                    BACK["run-%s" % run["id"]] = at
                    break
            at = datetime.fromisoformat(run["created_at"].replace("Z", "+00:00")).astimezone(NY).strftime("%-I:%M %p")
            name = JOB_NAMES.get(run["name"], run["name"])
            key = "run-%s" % run["id"]
            if key in BACK:
                BACK[key] = "the %s tripped at %s and worked again at %s" % (name, at, BACK[key])
            else:
                found.append((key, "the %s failed on GitHub at %s and hasn't worked since (%s)" % (name, at, run["html_url"])))
    except Exception as error:  # GitHub didn't answer: nothing is called broken or fixed, the next run looks again
        print("Watchdog: could not read the GitHub runs (%s)" % type(error).__name__)
    return found


def missing_jobs(folder=os.path.dirname(os.path.abspath(__file__))):
    """Every module.job() the Poster and the Poster Helper call, where that file no longer has that job."""
    import ast
    gone = set()
    for caller in ("add_stores.py", "poster_helper.py"):
        with open(os.path.join(folder, caller), encoding="utf-8") as h:
            tree = ast.parse(h.read())
        mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names if not a.asname}
        for n in ast.walk(tree):
            f = getattr(n, "func", None)
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in mods:
                path = os.path.join(folder, f.value.id + ".py")
                if not os.path.exists(path):
                    continue  # Python's own modules
                with open(path, encoding="utf-8") as h:
                    top = ast.parse(h.read()).body
                names = {getattr(x, "name", "") for x in top}
                names |= {t.id for x in top if isinstance(x, ast.Assign) for t in x.targets if isinstance(t, ast.Name)}
                names |= {(a.asname or a.name) for x in top if isinstance(x, (ast.Import, ast.ImportFrom)) for a in x.names}
                if f.attr not in names:
                    gone.add(f.value.id + "-" + f.attr)
    return sorted(gone)


def _yearly(today, hm, state=None):
    """Yearly market videos (owner, 2026-12-31): the one clock starts them Dec 28, 9 AM; both are in the post kit by Dec 31, noon."""
    year, day = int(today[:4]), today[5:]
    state = state if state is not None else (_read("yearly.json") or {})
    if "12-28" <= day <= "12-31" and (day > "12-28" or hm >= 910) and state.get("started") != year and state.get("ready") != year:
        return [("yearly-start-%d" % year, "the one clock didn't start the yearly market videos (Dec 28, 9 AM)")]
    if day == "12-31" and hm >= 1200 and state.get("ready") != year:
        return [("yearly-ready-%d" % year, "the yearly market videos (both games) aren't in the post kit yet, and today is December 31")]
    return []


def _more(now, today, hm, reels, tt_start):
    found = []
    threads_on = bool(os.environ.get("THREADS_ID", "").strip())
    found += _yearly(today, hm)
    # 1. Threads: every picture post and reel that is live on Instagram must be on Threads too
    if threads_on:
        for item in _read("social_queue.json") if isinstance(_read("social_queue.json"), list) else []:
            made = str(item.get("made", ""))
            try:
                age = (now - datetime.strptime(made[:13], "%Y%m%d-%H%M").replace(tzinfo=ZoneInfo("UTC"))).total_seconds() / 60
            except ValueError:
                continue
            if made >= tt_start and item.get("ig") and item.get("th") is False and age >= 60:
                found.append(("threads-" + item["id"], "the post %s is on Instagram but not on Threads" % item["id"]))
        reel = _read("reel.json")
        for name, part in (("One Piece", reel), ("Yu-Gi-Oh!", reel.get("ygo", {}))):
            d = part.get("done", {}) if isinstance(part, dict) else {}
            if d.get("ig") and d.get("th") != d["ig"] and (d["ig"] < today or hm >= 1900):
                found.append(("threads-reel-%s-%s" % (name, d["ig"]), "the %s Market Watch reel (%s) isn't on Threads" % (name, d["ig"])))
        for item in reels:
            d = item.get("done", {})
            try:
                late = (now - datetime.strptime(slot_times.kit_due(item), "%Y-%m-%d %H:%M").replace(tzinfo=NY)).total_seconds() / 60
            except (KeyError, ValueError):
                continue
            if late >= 30 and not d.get("kit") and late < 3 * 1440 and not item.get("hold") and not (item.get("pulled") or {}):
                found.append(("kit-timed-" + item["at"], "the reel \"%s\" hasn't reached the post kit" % item.get("label", "")))  # the owner posts it from there
            if d.get("ig") and not d.get("th") and late >= 60:
                found.append(("threads-timed-" + item["at"], "the timed reel \"%s\" isn't on Threads" % item.get("label", "")))
    # 2. YouTube: every reel live on Instagram (not duels) must be uploaded within a few hours
    if all(os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")):
        try:
            import youtube
            waiting = youtube.pending()
        except Exception as error:
            waiting = []
            found.append(("youtube-check", "the YouTube check couldn't run (%s)" % type(error).__name__))
        for item in waiting:
            if _read("youtube.json").get("quota_day") == youtube._quota_day():
                continue  # YouTube's daily limit is used up: they go after midnight Pacific by themselves
            if "at" in item:
                try:
                    late = (now - datetime.strptime(max(slot_times.kit_due(item), item.get("yt_after", "")), "%Y-%m-%d %H:%M").replace(tzinfo=NY)).total_seconds() / 60
                except ValueError:
                    continue
                overdue = late >= 180
            else:
                overdue = item.get("day", today) < today or hm >= 2000
            if overdue:
                found.append(("youtube-" + item["key"], "the reel \"%s\" is on Instagram but not on YouTube yet" % item.get("label", item["key"])))
        for vid, name in (_read("youtube.json").get("lists") or {}).items():  # emptied within 1-2 runs
            if any(l.get("video") == vid and l.get("privacy") == "unlisted" for l in _read("youtube.json").get("log", [])):
                continue  # joins its playlist once the owner makes it public (2026-12-24)
            up = [l.get("at", "") for l in _read("youtube.json").get("log", []) if l.get("video") == vid]
            if up and _ago(datetime.strptime(up[-1], "%Y-%m-%d %H:%M").replace(tzinfo=NY).isoformat(), now) >= 180:
                found.append(("youtube-list-" + vid, "a YouTube video is still not in its playlist (%s)" % name))
    # the Caption Writer's daily captions (one clock: 10:30 AM until Dec 30, 7 AM from Dec 31, stage 6); without it the older texts are used
    if today >= "2026-12-25" and hm >= (745 if today >= "2026-12-31" else 1215) and _read("captions.json").get("day") != today:
        found.append(("captions-day-" + today, "today's fresh captions weren't written (Caption Writer, 7 AM), posts use the older texts"))
    # night research (stage 6, from Dec 31): Trend Researcher 2 AM, Daily Planner 4 AM; each rings the moment it is past its finish time
    if today >= "2026-12-31":
        try:
            with open(os.path.join(DATA, "..", "weekly", "ideas", "scout.md"), encoding="utf-8") as h:
                fresh = ("Updated: " + today) in h.read()
        except OSError:
            fresh = False
        if hm >= 245 and not fresh:
            found.append(("trend-day-" + today, "the Trend Researcher (one clock, 2 AM) hasn't written today's report"))
        if hm >= 445 and _read("daily_plan.json").get("day") != today:
            found.append(("planner-day-" + today, "the Daily Planner (one clock, 4 AM) hasn't written today's plan"))
    # 2b. Old-video renames (owner, 2026-12-17): flag it if renames are left but none went through for 2 days
    plan, yt = _read("youtube_renames.json"), _read("youtube.json")
    done = yt.get("renamed", {})
    left = [j for j in plan.get("jobs", []) if j["id"] not in done]
    if left and not plan.get("paused"):
        dates = [v for v in done.values() if v[:2] == "20"] + [plan.get("started", today)]
        if (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(max(dates), "%Y-%m-%d")).days >= 2:
            found.append(("youtube-renames", "old YouTube video renames stalled: %d left, none since %s" % (len(left), max(dates))))
    # 3. Scanners: official One Piece site, Yu-Gi-Oh! site and card reveals each must work at least every 3 hours
    spoil = _read("spoilers.json")
    if not spoil:
        found.append(("scan-file", "the spoiler scanner's saved list is missing or damaged"))
    else:
        if _ago(spoil.get("checked"), now) >= 60:
            found.append(("scan-all", "the news and spoiler scanners haven't run for an hour"))
        ok = spoil.get("ok", {})
        for key, what in (("products", "official One Piece site scanner"), ("yugioh", "Yu-Gi-Oh! site scanner"),
                          ("spoilers", "new card reveal scanner"), ("konami", "Konami official reveal scanner"),
                          ("sets", "set list reveal scanner (Yugipedia)"),
                          ("ygorg", "YGOrganization reveal scanner (the fastest source)")):
            if ok and key in ok and _ago(ok.get(key), now) >= 60:
                found.append(("scan-" + key, "the %s hasn't worked for an hour" % what))
        # 3a. Card sheets (2026-12-21): a Yu-Gi-Oh! reveal waits for its English text; 12+ hours = alert
        stuck = [c for c in spoil.get("pending", []) if not c.get("sheet") and _ago(c.get("since"), now) >= 20]
        if stuck:
            found.append(("card-sheet", "%d new card(s) waited 20+ minutes for English text (card sheet), e.g. %s"
                          % (len(stuck), stuck[0].get("name") or stuck[0].get("number", "?"))))
        # 3a1. Set name (owner, 2026-12-27): a reveal whose set isn't found never posts; alert at once
        lost = [c for c in spoil.get("pending", []) if c.get("game") == "ygo" and c.get("sheet")
                and ((c.get("set") or "") in ("", "Yu-Gi-Oh! OCG (Japan)", "Yu-Gi-Oh! TCG") or c.get("set") == (c.get("number") or c.get("code") or "").split("-")[0])]
        if lost:
            found.append(("no-set", "%d new card(s) are waiting because their set wasn't found, e.g. %s" % (len(lost), lost[0].get("name", "?"))))
    # 3a2. One Piece (2026-12-21): Bandai list tracker waiting 6+ h; Japanese text waiting 3+ h for the cloud Claude translation
    op = _read("op_lists.json")
    if op and op.get("waiting_since") and _ago(op["waiting_since"], now) >= 360:
        found.append(("op-tracker", "the One Piece set tracker for a new set has waited 6+ hours"))
    todo = _read("translate_todo.json")
    if isinstance(todo, list) and todo and min(_ago(t.get("since"), now) for t in todo) >= 20:
        found.append(("translate", "%d card(s) waited 20+ minutes for Claude's translation (the Card Translator)" % len(todo)))
    # 3b. Set tracker (2026-12-20): new reveals must get their updated tracker post within 6 hours
    try:
        with open(os.path.join(DATA, "set_tracker.json"), encoding="utf-8") as h:
            sets = json.load(h)
        since = sets.get("waiting_since")
        for name, f in sets.get("follow", {}).items():  # owner, 2026-12-22: the tracker comes right behind its cards
            if _ago(f.get("at"), now) >= 75:
                found.append(("tracker-follow-%s-%s" % (name, f["at"][:10]), "the %s set tracker didn't follow its new cards within 75 minutes" % name))
        if since and _ago(since, now) >= 360:
            found.append(("set-tracker", "the set tracker post for new reveals has waited 6+ hours"))
    except (FileNotFoundError, ValueError):
        pass
    # 3c. Niche scout (owner, 2026-12-21: "this is really important"): the feed must refresh every 4 h and YouTube must read
    scout = _read("scout_feed.json")
    if not scout:
        found.append(("scout-file", "the niche scout feed (data/scout_feed.json) is missing"))
    elif _ago(scout.get("checked"), now) >= 600:
        found.append(("scout-late", "the niche scout hasn't run for 10+ hours"))
    elif _ago(scout.get("ok", {}).get("youtube"), now) >= 24 * 60:
        found.append(("scout-youtube", "the niche scout couldn't read YouTube for a day"))
    # 3c0. Poster Helper (stage 8, 2026-12-31): the side jobs' own GitHub job, every 10 min; late = the Poster does them as a spare
    helper = _read("poster_helper.json") or {}
    if _ago(helper.get("last_run"), now) >= 30:
        found.append(("helper-late", "the Poster Helper hasn't finished a run in 30+ minutes (posts are not affected)"))
    for name, times in (helper.get("failed") or {}).items():
        if times >= 2:
            found.append(("helper-job-" + name, "a Poster Helper job (%s) failed twice in a row (posts are not affected)" % name))
    for wf, times in ((_read("investigator.json") or {}).get("start_failed") or {}).items():  # the one spare for the clock must work
        if times >= 2:
            found.append(("starter-" + wf.split(".")[0], "the Investigator can't check or start a missed job (%s)" % wf))
    # 3c00. A job the bots call must still exist (2026-12-31: a new picture look took bounty.py's name and the welcome posters stopped for a week)
    found += [("job-missing-" + j, "a bot job is gone from its file (%s), so it silently stopped" % j) for j in missing_jobs()]
    # 3c1. Results Analyst (owner, 2026-12-22): every night from 9 PM; new reels are made with what it finds
    keeper = _read("score_keeper.json") or {}
    if _ago(keeper.get("checked"), now) >= 27 * 60:
        found.append(("score-late", "the Results Analyst hasn't collected our results for a day"))
    else:
        old = [n for n in ("Instagram", "Threads", "YouTube", "Facebook") if _ago(keeper.get("ok", {}).get(n), now) >= 51 * 60]
        if old:
            found.append(("score-part", "the Results Analyst couldn't read %s two nights in a row" % ", ".join(old)))
        if not keeper.get("trial") and keeper.get("bosses", "9") < (now.astimezone(NY) - timedelta(hours=72)).strftime("%Y-%m-%d"):
            found.append(("score-bosses", "the Results Analyst's findings haven't reached the bosses for 2 nights"))
    # 3c1b. The Results Analyst's weekly study (one clock, Sundays 9:30 PM; owner, 2027-01-02, was every night): its lessons file must carry
    # last Sunday's date by 10:15 PM that Sunday
    if today >= "2027-01-03":
        last = now.astimezone(NY) - timedelta(hours=22, minutes=15)
        want = (last - timedelta(days=(last.weekday() + 1) % 7)).strftime("%Y-%m-%d")
        if (_read("lessons.json") or {}).get("day", "") < want:
            found.append(("analyst-day-" + want, "the Results Analyst (one clock, Sundays 9:30 PM) hasn't written that week's lessons"))
    if keeper.get("night", "") >= "2026-12-31" and keeper.get("study", "") < keeper["night"]:
        found.append(("analyst-numbers", "last night's numbers didn't reach the Results Analyst's lesson book"))
    # 3c2. Done taps (owner, 2026-12-21: "be strict with it"): a tapped post's files wait until it is live everywhere;
    # alert when one waits a week (TikTok draft or YouTube stuck?) or the Mac step hasn't run for 3 days.
    taps = _read("kit_done.json") or {}
    if any(_ago(t.get("at"), now) >= 30 for t in taps.get("waiting", [])):  # since 2026-12-26 Done deletes at once
        found.append(("kit-done-stuck", "a Done tap's files are still on GitHub after 30 minutes (kit_done.py)"))
    if any(_ago(m.get("at"), now) >= 3 * 24 * 60 for m in taps.get("mac", [])):
        found.append(("kit-done-mac", "the Mac hasn't cleaned Done-tap copies for 3 days (Watchman: kit_done_mac.py)"))
    # 3c3. "Check it" taps on alerts (owner, 2026-12-21): the Watchman (Mac, every 2 h) must answer them; 4 h open = it isn't
    checks = _read("check_requests.json") or {}
    if any(_ago(r.get("at"), now) >= 4 * 60 for r in checks.get("open", [])):
        found.append(("check-it-waiting", "a 🔍 Check it request has waited 4+ hours (is the Mac on? Watchman: check_requests.py)"))
    # 3c4. Approved ideas (owner, 2026-12-22): the cloud task must pick each one up; a sample waiting for the owner is not late
    for x in (_read("approved_ideas.json") or {}).get("open", []):
        age = _ago(x.get("at"), now)
        if x.get("cloud_note"):
            if age >= 24 * 60:
                found.append(("idea-mac-" + x["id"], "the approved idea \"%s\" needs the Mac and has waited a day" % x["title"]))
        elif (x.get("stage") in ("new", "yes") and age >= 5 * 60) or (x.get("stage") == "sample" and not x.get("shown") and age >= 6 * 60):
            found.append(("idea-stuck-" + x["id"], "the approved idea \"%s\" hasn't moved for hours" % x["title"]))
    # 3c5. Team boss on Discord (owner, 2026-12-22): this visit also wakes it if its own clock stopped
    try:
        import urllib.request
        with urllib.request.urlopen(urllib.request.Request("https://team-boss.cloudfare-9bb.workers.dev",
                                                           headers={"User-Agent": "watchdog"}), timeout=20) as r:
            boss = json.load(r)
    except Exception:
        boss = {}
    if boss.get("name") != "team-boss" or not 0 <= boss.get("minutes_since_ok", -1) <= 45:
        found.append(("team-boss", "the Research boss on Discord isn't working (Cloudflare team-boss)"))
    elif boss.get("stuck"):
        found.append(("team-boss-stuck", "a job you started with the Research boss hasn't been finished for hours"))
    # 3c5b. Tools Boss, the Workshop's weekly tools report in #tools (owner, 2026-12-25: step 2 "Go ahead")
    if boss.get("name") == "team-boss":
        if not 0 <= boss.get("gear_days", -1) <= 8:
            found.append(("gear-captain", "the Tools Boss's weekly report in #tools is late (Cloudflare team-boss)"))
        elif boss.get("gear_error"):
            found.append(("gear-captain-error", "the Tools Boss hit a problem: %s" % str(boss["gear_error"])[:120]))
    # 3c5d. The owner's answer to the 8:30 PM daily question, typed in #publish, must be saved (owner, 2026-12-25: "Yes, build it")
    if boss.get("name") == "team-boss" and boss.get("daily_answer_missed"):
        found.append(("daily-answer", "your answer to the daily question in #publish wasn't saved (Cloudflare team-boss)"))
    # 3c5c. The cloud Watchman (Mac off). Since 2026-12-30 (stage 5) it has no timer: the Investigator wakes it only when it
    # finds a problem (data/wake_watchman.json, a push wakes the cloud task). Woken but no check within an hour = say so.
    wm_last, wake = str(_read("watchman.json").get("last_run", "")), str(_read("wake_watchman.json").get("wake", ""))
    try:
        woke = datetime.fromisoformat(wake).astimezone(NY) if wake else None
        checked = datetime.fromisoformat(wm_last).astimezone(NY) if wm_last else None
    except ValueError:
        woke, checked = None, None
    if woke and (now - woke).total_seconds() >= 60 * 60 and (checked is None or checked < woke):
        found.append(("cloud-watchman", "the Investigator woke the Watchman for a problem over an hour ago and it hasn't checked yet"))
    if boss.get("name") == "team-boss" and boss.get("research_error"):
        found.append(("research-channel", "#research can't read the owner's taps: %s" % str(boss["research_error"])[:120]))
    if boss.get("name") == "team-boss" and boss.get("watchman_error"):
        found.append(("cloud-watchman-notes", "the Publish boss can't pass the Watchman's notes to Discord: %s" % str(boss["watchman_error"])[:120]))
    # 3c6. Same post live twice (2026-12-22: the Raise Moon card went out at 9:09 and 9:12 AM and nobody was told).
    # Reads the live accounts, not the bot's own notes, so a repeat shows even when the notes were lost. Reels too.
    for where, name, user, key in (("ig", "Instagram", "META_IG_ID", "META_PAGE_TOKEN"), ("th", "Threads", "THREADS_ID", "THREADS_TOKEN")):
        user, key = os.environ.get(user, "").strip(), os.environ.get(key, "").strip()
        if user and key:
            try:
                import once
                found += [("double-" + i, "the same post is on %s twice (\"%s\")" % (name, words)) for i, words in once.doubles(where, user, key)]
            except Exception as error:  # a missed look is not an alert: the next run looks again
                print("Watchdog: could not check %s for doubles (%s)" % (name, type(error).__name__))
    # 3d. Cloud scout (Claude, daily 6 AM): weekly/ideas/scout.md must carry a fresh "Updated: YYYY-MM-DD" line
    try:
        import re as _re
        with open(os.path.join(DATA, "..", "weekly", "ideas", "scout.md"), encoding="utf-8") as h:
            m = _re.search(r"Updated: (\d{4}-\d\d-\d\d)", h.read())
        if not m or (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(m.group(1), "%Y-%m-%d")).days >= 2:
            found.append(("scout-cloud", "the Trend Researcher (one clock, 2 AM) hasn't written new ideas for 2+ days"))
    except FileNotFoundError:
        if today >= "2026-12-23":
            found.append(("scout-cloud", "the cloud scout's ideas file (weekly/ideas/scout.md) is missing"))
    # 3e. Links the owner drops in Mission Control (2026-12-22): the daily cloud scout must have studied each within 2 mornings
    try:
        links = _read("owner_links.json")
        path = os.path.join(DATA, "..", "weekly", "ideas", "links.json")
        studied = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
        late = [x for x in (links.get("links", []) if isinstance(links, dict) else []) if x["url"] not in studied
                and (now.astimezone(ZoneInfo("UTC")).replace(tzinfo=None) - datetime.strptime(x["added"], "%Y-%m-%dT%H:%M:%SZ")).total_seconds() > 49 * 3600]
        if late:
            found.append(("owner-links", "%d link(s) you saved in Mission Control haven't been studied for 2 days" % len(late)))
    except Exception as error:
        found.append(("owner-links", "the saved links couldn't be checked (%s)" % type(error).__name__))
    # 4. Timed reels: anything past its time by 30+ minutes and still not on Instagram
    for item in reels:
        try:
            late = (now - datetime.strptime(slot_times.kit_due(item), "%Y-%m-%d %H:%M").replace(tzinfo=NY)).total_seconds() / 60
        except (KeyError, ValueError):
            continue
        if 30 <= late <= 3 * 24 * 60 and not item.get("done", {}).get("ig"):
            found.append(("late-" + item["at"], "the timed reel \"%s\" (%s) is late and not on Instagram yet" % (item.get("label", ""), item["at"])))
    return found


def _woken_by_spare(now):
    """The Investigator's own hourly timer started it after 25+ quiet minutes: the clock really stopped, no second look (it would be an hour away)."""
    return os.environ.get("GITHUB_EVENT_NAME") == "schedule" and _ago((_read("investigator.json") or {}).get("last_run"), now) >= 25


def _is_over(key, there, day, today):
    """True when a told problem is really over. there = the keys still on the list."""
    if key.startswith("run-"):
        return key in BACK
    if key in there or key in NOT_OVER:
        return False
    if key.startswith("kit-timed-"):  # also leaves the list when the reel is held or taken down
        return any("kit-timed-" + i.get("at", "") == key and i.get("done", {}).get("kit") for i in _read("scheduled_reels.json") or [])
    if key.startswith("kit-picture-"):
        return any("kit-picture-" + i.get("id", "") == key and i.get("kit") for i in _read("social_queue.json") or [])
    return key.startswith(OVER) or (day == today and key.startswith(OVER_TODAY))


def _close(alerts, there, today, now, call):
    """Edits told warnings whose problem is over. Returns (alerts still open, keys that are over). Two looks in a row, like a warning."""
    keep, over = [], set()
    for a in alerts:
        if _ago(a.get("at"), now) > 3 * 24 * 60:
            continue
        gone = {k: a.get("gone", {}).get(k) or now.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")
                for k in a["open"] if _is_over(k, there, a["day"], today)}
        done = [k for k in gone if k.startswith("run-") or _ago(gone[k], now) >= CONFIRM]
        new = dict(a, gone={k: t for k, t in gone.items() if k not in done})
        if done:
            new["open"] = {k: t for k, t in a["open"].items() if k not in done}
            new["fixed"] = [f for f in a.get("fixed", []) if isinstance(f, list)] + [[k, a["open"][k]] for k in done]
            body = {"content": message(new["open"].items(), new["fixed"]), "allowed_mentions": {"parse": []}, "flags": 4}
            if not new["open"]:
                import bot
                body["components"] = bot.DONE_BUTTON
            try:
                call("PATCH", "/channels/%s/messages/%s" % (a["channel"], a["id"]), body)
            except Exception as error:
                if "404" not in str(error):  # Discord didn't answer: tried again next run
                    print("Watchdog: the warning was not changed yet (%s)" % type(error).__name__)
                    keep.append(a)
                    continue
                new["open"] = {}  # the owner already tapped Done on it
            over |= set(done)
        if new["open"]:
            keep.append(new)
    return keep, over


def run():
    now = datetime.now(NY)
    today = now.strftime("%Y-%m-%d")
    state = _read("watchdog.json")
    found = problems(now)
    import bot
    alerts, over = _close(state.get("alerts", []), {k for k, _ in found}, today, now, bot.call)
    said = set(state.get(today, [])) - over  # breaks again later today = told again
    runs = state.get("runs", [])  # failed runs already told, also over midnight
    for key, text in BACK.items():  # tripped and already working again: one calm line, never a warning
        if key not in runs and key not in over:
            bot.call("POST", "/channels/%s/messages" % bot.TALK, {"content": message(fixed=[(key, text)]),
                                                                  "allowed_mentions": {"parse": []}})
            runs = runs + [key]
    # Owner, 2026-12-25: "make sure that when they're sent, they are the real deal". A problem is only sent when a second
    # look, CONFIRM minutes or more later, still finds it. Gone by then (a site hiccup, a slow run) = never sent.
    seen, was = [(k, text) for k, text in found if k not in said and k not in runs], state.get("wait", {})
    wait = {k: was.get(k) or now.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ") for k, _ in seen}
    new = [(k, text) for k, text in seen if (k in was and _ago(was[k], now) >= CONFIRM) or (k == "cloudflare-timer" and _woken_by_spare(now))]

    def save(said, wait):
        fresh = {**({today: sorted(said)} if said else {}), "wait": wait, **({"alerts": alerts} if alerts else {}), **({"runs": runs[-40:]} if runs else {})}
        if fresh != state:
            with open(STATE, "w", encoding="utf-8") as h:
                json.dump(fresh, h, ensure_ascii=False)
    if not new:
        if wait != was and wait:
            print("Watchdog: %d problem(s) waiting for a second look." % len(wait))
        save(said, wait)
        return []
    save(said, wait)  # a ✅ already sent is never lost if the next message fails
    import social  # "we had this before" is not in the message anymore: the Check it task looks it up itself (bug_list.py find)
    sent_msg = bot.call("POST", "/channels/%s/messages" % social._kit_id(), {
        "content": message(new), "components": bot.ALERT_BUTTONS, "allowed_mentions": {"parse": []}}) or {}
    sent = {k for k, _ in new}
    if sent_msg.get("id"):
        alerts = alerts + [{"id": sent_msg["id"], "channel": sent_msg.get("channel_id", bot.TALK), "day": today,
                            "at": now.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ"), "open": {k: t[:300] for k, t in new}}]
    runs = runs + [k for k in sent if k.startswith("run-")]
    save(said | sent, {k: t for k, t in wait.items() if k not in sent})  # keeps only today
    print("Watchdog: reported %d problem(s)." % len(new))
    return new


def reminders():
    """One-time reminders the owner asked for, sent to #post-kit at a New York time.
    data/reminders.json: [{"at": "YYYY-MM-DD HH:MM", "text": "...", "sent": false}]"""
    items = _read("reminders.json")
    if not isinstance(items, list):
        return
    now = datetime.now(NY).strftime("%Y-%m-%d %H:%M")
    due = [r for r in items if not r.get("sent") and r["at"] <= now]
    if not due:
        return
    import bot
    import social
    for r in due:
        bot.call("POST", "/channels/%s/messages" % social._kit_id(), {"content": "⏰ Reminder: " + r["text"], "allowed_mentions": {"parse": []}})
        r["sent"] = True
    with open(os.path.join(DATA, "reminders.json"), "w", encoding="utf-8") as h:
        json.dump(items, h, indent=1, ensure_ascii=False)
