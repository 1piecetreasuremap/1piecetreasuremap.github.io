"""Checks reels by itself, Mac off, no Claude (owner, 2026-12-22: "Build it": check before posting; a bad one that still got
out is taken down, rebuilt and posted again without asking, for clear faults only). Runs in every bot run (every ~10 min).

  before()  queued reels (weekly builds, anything from the Mac) are looked at days ahead; a fault = on hold (hold.py)
  after()   each reel that went live is downloaded from Instagram and checked again. Clear fault = take_down():
            deleted on Threads, hidden (private) on YouTube, deleted on Instagram if the key may, else a link for the owner
  again()   once the bad one is off Instagram: Market Watch is rebuilt, a good file is posted again, a bad file goes to the
            cloud check (data/check_requests.json)
Never taken down: the owner's own footage, and reels the owner OK'd with 👍. Never more than MAX_A_DAY a day (then: only a message).
Before posting, Market Watch is checked in reel_post.post(). State: data/reel_watch.json. DRY_RUN=1 = changes nothing online."""
import json
import os
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import reel_check
import social

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
MAX_A_DAY = 2
SURE = 0.65          # a card picture under this is surely another card; between this and PICTURE_MIN = doubtful, never a takedown
TIME_LEFT = 330      # seconds into a bot run after which no video is looked at any more (the run may last 10 min)


def _read(name, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as h:
            return json.load(h)
    except (OSError, ValueError):
        return default


def _change(name, change, note):
    """The same change on this run's copy and on GitHub right away, so nothing is ever done twice."""
    def write(d):
        return json.dumps(d, indent=1, ensure_ascii=False)
    if os.environ.get("DRY_RUN"):
        print("DRY RUN: would save %s (%s)" % (name, note))
        return
    default = [] if name == "scheduled_reels.json" else {}
    mine = change(_read(name, default))
    if mine is not None:
        with open(os.path.join(DATA, name), "w", encoding="utf-8") as h:
            h.write(write(mine))
    import saveflag
    saveflag.push_json("data/" + name, lambda d: change(d if d is not None else default), note, write)


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _age(stamp):
    return (datetime.now(timezone.utc) - datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)).total_seconds() / 60


def _late():
    import bot
    return time.time() - getattr(bot, "T0", time.time()) > TIME_LEFT


def _say(text):
    if os.environ.get("DRY_RUN"):
        print("DRY RUN: would say:", text)
        return
    import bot
    bot.call("POST", "/channels/%s/messages" % social._kit_id(), {"content": text[:1900], "allowed_mentions": {"parse": []}})


def _note(key, **what):
    def change(d):
        d = dict(d or {})
        d.setdefault("reels", {}).setdefault(key, {}).update(what)
        d["reels"] = dict(list(d["reels"].items())[-60:])
        return d
    _change("reel_watch.json", change, "Reel check: %s" % key)


def _file(url):
    f = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r, f:
        while True:
            b = r.read(1 << 20)
            if not b:
                return f.name
            f.write(b)


def _check(url, **how):
    f = _file(url)
    try:
        return reel_check.faults(f, **how)
    finally:
        os.remove(f)


# ---------- before ----------

def check_item(item):
    """A queued reel, once: puts "checked" or "hold" on it. A check that can't run never blocks a post (after() looks again)."""
    import scheduled_reels
    try:
        found, _ = _check(item["ig_url"], own_footage=scheduled_reels.real_footage(item), wide=bool(item.get("yt_desc")))
    except Exception as error:
        print("Reel check: could not look at %s yet (%s)" % (item["label"], type(error).__name__))
        return False
    item["checked"] = True
    if found and not item.get("hold"):
        item["hold"] = reel_check.words(found)[:300]
    print("Reel check: %s: %s" % (item["label"], item.get("hold") or "good"))
    return True


def before():
    for item in _read("scheduled_reels.json", []):
        if item.get("checked") or item.get("hold") or any(item.get("done", {}).values()) or item.get("tries", 0) >= 3:
            continue
        if check_item(item):
            def change(items):
                for x in items or []:
                    if x.get("at") == item["at"] and x.get("label") == item["label"] and x.get("url") == item["url"]:
                        x["checked"] = True
                        if item.get("hold"):
                            x["hold"] = item["hold"]
                        return items
                return None
            _change("scheduled_reels.json", change, "Reel checked: " + item["label"])
        return True   # one a run
    return False


# ---------- after ----------

def down(p):
    """Taken down: waiting for Instagram (open), or down for good (dead)."""
    x = p.get("pulled") or {}
    return bool(x.get("open") or x.get("dead"))


def live_reels():
    """Every reel that went to Instagram in the last day and a half."""
    import reel_post
    import scheduled_reels
    out, today = [], datetime.now(reel_post.NY).strftime("%Y-%m-%d")
    state = _read("reel.json", {})
    for game in reel_post.GAME:
        p = reel_post._part(state, game)
        y = p.get("youtube") or {}
        if down(p) or p.get("ig_by_hand"):  # posted by the owner on Instagram (2026-12-24): never touched by the checker
            continue
        if p.get("done", {}).get("ig") == today and y.get("day") == today and p.get("made") == today:
            n = (p.get("pulled") or {}).get("n", 0) if (p.get("pulled") or {}).get("day") == today else 0
            out.append({"key": "mw-%s-%s-%d" % (game, today, n), "kind": "mw", "game": game, "label": reel_post.GAME[game][0] + " Market Watch reel", "caption": y["caption"],
                        "url": y["url"], "moves": p["input"], "ok": bool((p.get("card3d") or {}).get("approved")), "own": False, "n": n})
    first = (datetime.now(reel_post.NY) - timedelta(hours=36)).strftime("%Y-%m-%d %H:%M")
    for i in _read("scheduled_reels.json", []):
        if i.get("done", {}).get("ig") and i["at"] >= first and not down(i) and not i.get("ig_by_hand"):
            n = (i.get("pulled") or {}).get("n", 0)
            out.append({"key": "%s-%s-%d" % (i["at"], i["label"], n), "kind": "timed", "game": i.get("game", "op"), "label": i["label"], "caption": i["caption"], "url": i["ig_url"],
                        "moves": None, "ok": bool(i.get("hold_ok")), "own": scheduled_reels.real_footage(i) or i["label"].startswith("Duel"), "n": n, "at": i["at"]})
    return out


def _ig_media():
    token, ig = os.environ["META_PAGE_TOKEN"].strip(), os.environ["META_IG_ID"].strip()
    return social._graph("GET", "/%s/media" % ig, fields="id,caption,timestamp,media_type,media_url,permalink", limit=40, access_token=token)["data"]


def after():
    import once
    seen = _read("reel_watch.json", {}).get("reels", {})
    todo = [r for r in live_reels() if not seen.get(r["key"], {}).get("done")]
    if not todo:
        return False
    r = todo[0]
    old = seen.get(r["key"], {})
    tries = old.get("tries", 0) + 1
    first = old.get("first") or _now()
    if tries > 12:   # two hours of trying: the watchdog has told by now
        _note(r["key"], done=True, ok=None, why="could not be checked")
        return True
    try:
        media = _ig_media()
        hit = once.find(media, "caption", r["caption"], True)
        post = next((p for p in media if p["id"] == hit), None) if hit else None
        if not post:
            # not in the account: the owner removed it, or Instagram is still slow
            _note(r["key"], first=first, tries=tries, **({"done": True, "ok": None, "why": "not on Instagram any more"} if tries >= 4 else {}))
            return True
        if not post.get("media_url"):
            raise RuntimeError("Instagram gives no video link yet")
        found, notes = _check(post["media_url"], moves=r["moves"], game=r["game"], own_footage=r["own"])
    except Exception as error:
        print("Reel check: %s not checked yet: %s" % (r["label"], str(error)[:120]))
        _note(r["key"], first=first, tries=tries, why=type(error).__name__)
        return True
    sure = [f for f in found if f.get("score", 0) < SURE]
    if found and not old.get("fault"):   # seen once: looked at again next run (fresh download) before anything is removed
        print("Reel check: %s LIVE looks wrong: %s. Checked again next run." % (r["label"], reel_check.words(found)))
        _note(r["key"], first=first, tries=tries, fault=reel_check.words(found)[:300])
        return True
    if not found:
        print("Reel check: %s is live and good.%s" % (r["label"], " Not compared: " + "; ".join(notes) if notes else ""))
        _note(r["key"], first=first, tries=tries, done=True, ok=True, fault="", why="; ".join(notes)[:200])
        return True
    pulls = [p for p in _read("reel_watch.json", {}).get("pulls", []) if p["at"][:10] == _now()[:10]]
    why = ("your own video" if r["own"] else "you OK'd it" if r["ok"] else "I'm not sure enough" if not sure
           else "I already took down %d today" % len(pulls) if len(pulls) >= MAX_A_DAY else "")
    if why:
        _note(r["key"], first=first, tries=tries, done=True, ok=False, why=reel_check.words(found)[:300])
        if not r["ok"]:
            _say("⚠️ **%s** may have a problem: %s\nI left it up (%s). See it: %s\nTell the Social Agent in Claude if it should go."
                 % (r["label"], reel_check.words(found)[:400], why, post["permalink"]))
        return True
    take_down(r, post, sure)
    _note(r["key"], first=first, tries=tries, done=True, ok=False, why=reel_check.words(sure)[:300])
    return True


# ---------- takedown ----------

def _delete(where, pid, token):
    base = {} if where == "ig" else {"base": social.THREADS}
    try:
        social._graph("DELETE", "/" + pid, access_token=token, **base)
        return True
    except (RuntimeError, OSError, ValueError) as error:
        print("Takedown: %s said no: %s" % (where, str(error)[:120]))
        return False


def _hide_youtube(url):
    """Private = nobody sees it, and it can be undone. Its key is freed so the good one uploads again."""
    import youtube
    key = url.rsplit("/", 1)[-1]
    vid = _read("youtube.json", {}).get("uploaded", {}).get(key)
    if not vid or vid == "failed":
        return "not there yet"
    try:
        token = youtube._token()
        youtube._api(token, "PUT", "videos", {"id": vid, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}, part="status")
    except Exception as error:
        print("Takedown: YouTube said no: %s" % type(error).__name__)
        return "FAILED: https://youtu.be/%s" % vid

    def change(d):
        d = dict(d or {})
        d.get("uploaded", {}).pop(key, None)
        d["hidden"] = (d.get("hidden", []) + [{"key": key, "video": vid, "at": _now()}])[-20:]
        return d
    _change("youtube.json", change, "YouTube: hidden " + vid)
    return "hidden"


def _set(r, change_part):
    """Changes this reel's own entry in reel.json (Market Watch) or scheduled_reels.json."""
    if r["kind"] == "mw":
        import reel_post

        def change(d):
            d = d or {}
            change_part(reel_post._part(d, r["game"]))
            return d
        _change("reel.json", change, "Reel check: " + r["label"])
    else:
        def change(items):
            for x in items or []:
                if x.get("at") == r["at"] and x.get("label") == r["label"]:
                    change_part(x)
            return items
        _change("scheduled_reels.json", change, "Reel check: " + r["label"])


def take_down(r, post, found):
    why = reel_check.words(found)[:400]
    if os.environ.get("DRY_RUN"):
        print("DRY RUN: would take down %s (%s): %s" % (r["label"], post["permalink"], why))
        return
    import once
    pulled = {"day": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "n": r["n"] + 1, "why": why, "ig": post["id"], "open": True}
    if r["kind"] == "mw":
        import reel_post
        pulled["day"] = datetime.now(reel_post.NY).strftime("%Y-%m-%d")
    _set(r, lambda p: p.update(pulled=dict(pulled)))   # saved first: whatever fails below, it is never taken for a good reel

    def add(d):
        d = dict(d or {})
        d["pulls"] = (d.get("pulls", []) + [{"at": _now(), "label": r["label"], "why": why, "ig": post["permalink"]}])[-30:]
        return d
    _change("reel_watch.json", add, "Taken down: " + r["label"])
    gone = _delete("ig", post["id"], os.environ["META_PAGE_TOKEN"].strip())
    th = "not there"
    try:
        user, token = os.environ.get("THREADS_ID", "").strip(), social.refresh_threads()
        tid = once.live("th", user, token, social._threads_text(r["caption"]), video=True, retry=True)
        if tid:
            th = "deleted" if _delete("th", tid, token) else "FAILED"
    except Exception as error:
        print("Takedown: Threads: %s" % type(error).__name__)
        th = "FAILED"
    yt = _hide_youtube(r["url"])
    bad = {f["pid"] for f in found if f.get("pid")}
    if r["kind"] == "mw" and bad:
        _set(r, lambda p: drop(p, bad))   # the wrong card or price is left out of the rebuild
    _say("🧹 **Took down a bad reel: %s**\nWhat was wrong: %s\nInstagram: %s · Threads: %s · YouTube: %s\n%s" % (
        r["label"], why, "deleted" if gone else "**needs you**", th, yt,
        "The fixed one goes up by itself." if gone and r["n"] == 0 else
        "Instagram doesn't let the bot delete. Open it, tap ... then Manage post, then Delete: %s%s" % (
            post["permalink"], "\nThe fixed one goes up by itself right after." if r["n"] == 0 else "") if not gone else
        "It went wrong twice, so it is not posted again."))


def drop(part, bad):
    """Leaves wrong movers out, if at least 4 good ones stay."""
    inp = part.get("input") or {}
    keep = {k: [m for m in inp.get(k, []) if m.get("pid") not in bad] for k in ("up", "down")}
    if len(keep["up"]) + len(keep["down"]) >= 4:
        inp.update(keep)


def again():
    """The bad one is off Instagram: post a good one (once per reel)."""
    import reel_post
    state, today = _read("reel.json", {}), datetime.now(reel_post.NY).strftime("%Y-%m-%d")
    waiting = [dict(kind="mw", game=g, label=reel_post.GAME[g][0] + " Market Watch reel", pulled=reel_post._part(state, g)["pulled"])
               for g in reel_post.GAME if (reel_post._part(state, g).get("pulled") or {}).get("open")]
    waiting += [dict(kind="timed", label=i["label"], at=i["at"], url=i["ig_url"], game=i.get("game", "op"), pulled=i["pulled"])
                for i in _read("scheduled_reels.json", []) if (i.get("pulled") or {}).get("open")]
    if not waiting:
        return
    up = {p["id"] for p in _ig_media()}   # the account itself must answer, else nothing happens
    for r in waiting:
        if r["pulled"]["ig"] in up:
            continue
        close = lambda p: p["pulled"].update(open=False)
        bury = lambda p: p["pulled"].update(open=False, dead=True)
        if r["pulled"]["n"] >= 2 or (r["kind"] == "mw" and r["pulled"]["day"] != today):
            _set(r, bury)
        elif r["kind"] == "mw":
            def reset(p):
                close(p)
                for k in ("posted", "done", "held", "youtube"):
                    p.pop(k, None)
            _set(r, reset)
            print("Reel check: %s is rebuilt by the next reel run." % r["label"])
        else:
            try:
                found, _ = _check(r["url"])
            except Exception:
                continue   # next run
            if found:
                _set(r, bury)
                import kit_done
                kit_done.record_check("The reel \"%s\" (%s) was taken down: %s. The video file itself is bad: find the cause, rebuild it, queue it again."
                                      % (r["label"], r["at"], r["pulled"]["why"]))
            else:
                def repost(p):
                    close(p)
                    p["done"], p["tries"] = {}, 0
                _set(r, repost)


def run():
    if _late():
        print("Reel check: no time left in this run, next one.")
        return
    try:
        again()
    except Exception as error:  # Instagram does not answer: nothing is touched, next run
        print("Reel check: could not see if the bad reel is gone (%s)" % type(error).__name__)
    if not after() and not _late():
        before()
    if not os.environ.get("DRY_RUN"):   # the watchdog sees that the checker is alive
        d = _read("reel_watch.json", {})
        d["ran"] = _now()
        with open(os.path.join(DATA, "reel_watch.json"), "w", encoding="utf-8") as h:
            json.dump(d, h, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    run()
