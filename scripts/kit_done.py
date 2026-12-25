"""Done button = clean up THAT post (owner, 2026-12-21: "I want it to be built, but I want you to be strict with it.
With the build that it doesn't remove any important data").

1. The owner taps ✅ Done on a #post-kit message. The Cloudflare helper (card-watch-worker) deletes the message at once and
   sends the exact picture file names and reel video names that message carried, sealed, through the Card Watch route
   (custom_id "kitdone"); card_watch.event() calls `record`, which adds them to data/kit_done.json.
2. `process` (every bot run, from kit_cleanup.run) removes a PICTURE only when the same rules as "clean up" allow it:
   exact file name of a queue post that is live on Instagram AND Threads, its TikTok draft sent and older than 3 days
   (TikTok can still need it), and no unfinished post uses the same file. Anything else waits and is tried next run.
3. VIDEOS and Mac copies: the Watchman on the Mac (~/Treasure Map/kit_done_mac.py) removes a video from the "reels"
   release only when every reel using it is finished everywhere (Instagram, Threads, kit, YouTube unless it never goes
   there) or it is a Market Watch reel YouTube already has; then trashes Video Editor files with exactly that name,
   never a protected one. A name nothing knows about is never removed. After 30 days a tap is dropped (nothing deleted).
"""
import json
import os
import re
import sys
import time

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
REL = "data/kit_done.json"
FILE = os.path.join(SITE, REL)
SAFE = re.compile(r"^[A-Za-z0-9._-]{1,120}$")  # plain file names only, never a path
KEEP_DAYS, GIVE_UP_DAYS = 3, 30


def _stamp(days_ago=0):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - days_ago * 86400))


def _dump(d):
    return json.dumps(d, indent=1, ensure_ascii=False) + "\n"


def _fresh(d):
    d = dict(d or {})
    d.setdefault("waiting", [])
    d.setdefault("mac", [])
    return d


def _push(change, note):
    """Saves on top of GitHub's newest copy (same way as the rest of the bot), then keeps the local file identical
    so the bot's end-of-run save sees no difference."""
    import saveflag
    result = {}

    def wrap(data):
        before = _fresh(data)
        same = _dump(before)
        new = change(json.loads(same))
        result["d"] = new
        return None if _dump(new) == same else new  # nothing changed: no commit
    ok = saveflag.push_json(REL, wrap, note, _dump)
    if not os.environ.get("GITHUB_ACTIONS"):  # local test: just the file
        try:
            with open(FILE, encoding="utf-8") as h:
                result["d"] = change(_fresh(json.load(h)))
        except (OSError, ValueError):
            result["d"] = change(_fresh({}))
    if result.get("d") is not None:
        with open(FILE, "w", encoding="utf-8") as h:
            h.write(_dump(result["d"]))
    return ok


def record(files, videos):
    """Saves one Done tap. Only plain file names are kept; a text-only message records nothing."""
    files = [f for f in files or [] if isinstance(f, str) and SAFE.match(f)][:40]
    videos = [v for v in videos or [] if isinstance(v, str) and SAFE.match(v) and v.endswith(".mp4")][:10]
    if not files and not videos:
        print("Done tap: text only, nothing to clean.")
        return
    tap = {"id": "%s-%04d" % (time.strftime("%Y%m%d%H%M%S", time.gmtime()), os.getpid() % 10000),
           "at": _stamp(), "files": files, "videos": videos}

    def change(d):
        d["waiting"].append(tap)
        return d
    _push(change, "Done tap saved")
    print("Done tap saved: %d picture(s), %d video(s)." % (len(files), len(videos)))


def _picture_rules():
    """{file name: "remove" | "wait"} for every picture a queue post uses."""
    import social
    old = time.strftime("%Y%m%d-%H%M%S", time.gmtime(time.time() - KEEP_DAYS * 86400))
    verdict = {}
    for i in social._load():
        tt_flag = i.get("tt", False if i.get("made", "") >= social.TT_START else True)
        ok = (i.get("ig") and i.get("th") and (tt_flag is not False or not social.TT_DRAFTS)  # drafts off: nothing to wait for
              and not (tt_flag is True and i.get("made", "") >= old))  # draft sent: keep 3 days (owner opens it later)
        for rel in (i.get("images") or [i.get("image", "")]) + i.get("images_other", []):
            name = os.path.basename(rel or "")
            if name:
                verdict[name] = "wait" if verdict.get(name) == "wait" or not ok else "remove"
    return verdict


def process():
    try:
        with open(FILE, encoding="utf-8") as h:
            local = _fresh(json.load(h))
    except (OSError, ValueError):
        return
    if not local["waiting"]:
        return
    pics = _picture_rules()
    removed = set()
    for tap in local["waiting"]:
        for f in tap.get("files", []):
            path = os.path.join(SITE, "posts", f)
            if os.path.exists(path) and pics.get(f) == "remove":
                os.remove(path)  # the bot's Save step commits it
                removed.add(f)
    give_up = _stamp(GIVE_UP_DAYS)

    def change(d):
        still = []
        for tap in d["waiting"]:
            files = [f for f in tap.get("files", []) if f not in removed and os.path.exists(os.path.join(SITE, "posts", f))]
            if not files and not tap.get("videos"):
                d["mac"].append({"at": tap["at"], "names": tap.get("done", []) + tap.get("files", []) + tap.get("videos_done", [])})
            elif tap["at"] < give_up:
                print("Done tap from %s dropped after %d days (nothing deleted): %s" % (tap["at"], GIVE_UP_DAYS, files + tap.get("videos", [])))
            else:
                still.append(dict(tap, files=files, done=tap.get("done", []) + [f for f in tap.get("files", []) if f not in files]))
        d["waiting"] = still
        return d
    _push(change, "Done taps: pictures cleaned")
    if removed:
        print("Done taps: %d picture(s) removed (posted everywhere)." % len(removed))


CHECKS = "data/check_requests.json"


def record_check(text, message=""):
    """A "Check it" tap on an alert: saved for the Watchman (Mac, every 2 h), which looks into it, fixes it and replies."""
    import saveflag
    text = str(text or "").split("\n🪲")[0][:900]  # the old-bug line stays private: this file is public
    req = {"id": time.strftime("%Y%m%d%H%M%S", time.gmtime()), "at": _stamp(), "text": text, "message": str(message or "")[:30]}

    def change(d):
        d = dict(d or {})
        d.setdefault("open", [])
        if any(r.get("text") == text for r in d["open"]):
            return None  # already asked
        d["open"].append(req)
        return d
    saveflag.push_json(CHECKS, change, "Check it: request saved", _dump)
    print("Check request saved.")


def post_answers():
    """The cloud check (Claude task woken by each Check it tap) writes "answer" into a request; each bot run posts it in
    #post-kit as "🔍 Checked: ..." (with Done) and removes the request. Requests without an answer stay for the next
    run or the Watchman (Mac jobs)."""
    import saveflag
    try:
        with open(os.path.join(SITE, CHECKS), encoding="utf-8") as h:
            d = json.load(h)
    except (OSError, ValueError):
        return
    done = [r for r in d.get("open", []) if str(r.get("answer", "")).strip()]
    if not done:
        return
    import bot
    import social
    sent = set()
    for r in done:
        try:
            bot.call("POST", "/channels/%s/messages" % social._kit_id(),
                     {"content": ("🔍 **Checked:** " + str(r["answer"]).strip())[:1900], "allowed_mentions": {"parse": []}})
            sent.add(r["id"])
        except Exception as error:  # tried again next run
            print("Check answer not sent yet: %s" % type(error).__name__)
    if not sent:
        return

    def change(data):
        data = dict(data or {})
        left = [r for r in data.get("open", []) if r.get("id") not in sent]
        if len(left) == len(data.get("open", [])):
            return None
        data["open"] = left
        return data
    saveflag.push_json(CHECKS, change, "Check it: %d answer(s) posted" % len(sent), _dump)
    d["open"] = [r for r in d.get("open", []) if r.get("id") not in sent]
    with open(os.path.join(SITE, CHECKS), "w", encoding="utf-8") as h:
        h.write(_dump(d))
    print("Check it: %d answer(s) posted in #post-kit." % len(sent))


if __name__ == "__main__" and sys.argv[1:2] == ["process"]:
    process()
