"""Done button = clean up THAT post (owner, 2026-12-21: "I want it to be built, but I want you to be strict with it.
With the build that it doesn't remove any important data").

1. The owner taps ✅ Done on a #post-kit message. The Cloudflare helper (card-watch-worker) deletes the message at once and
   sends the exact picture file names and reel video names that message carried, sealed, through the Card Watch route
   (custom_id "kitdone"); card_watch.event() calls `record`, which adds them to data/kit_done.json.
2. `process` (every bot run, from kit_cleanup.run; owner, 2026-12-26: "when I click done, I want everything to disappear
   from GitHub"): Done = the owner posted it, so the tap's pictures (site posts/) AND videos (the "reels" release) are
   deleted from GitHub on the next run, no waiting for Instagram / Threads / TikTok / YouTube. The one thing kept: a file a
   post NOT yet sent to the post kit still needs (a future post using the same file); it is never retried by this tap.
3. Mac copies: the tap's names go to "mac"; the Mac (kit_done_mac.py, launchd job com.socialagent.kitdone, runs when the
   Mac wakes and every 5 min) trashes the files with exactly those names. Since 2026-12-26 queue_reel.py / queue_photos.py
   give the Mac copy the SAME name as the GitHub file, so exact names always match. A tap older than 30 days is dropped.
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


def _base(u):
    return os.path.basename((u or "").split("?")[0])


def _still_needed():
    """Every file name a post that has NOT gone to the post kit yet still uses (never deleted by a Done tap)."""
    keep = set()

    def load(rel):
        try:
            with open(os.path.join(SITE, rel), encoding="utf-8") as h:
                return json.load(h)
        except (OSError, ValueError):
            return []
    for i in load("data/social_queue.json"):
        if not i.get("kit"):
            keep |= {_base(r) for r in (i.get("images") or [i.get("image", "")]) + list(i.get("images_other") or []) if r}
    for i in load("data/scheduled_posts.json"):
        if not i.get("queued"):
            keep |= {_base(r) for r in list(i.get("images") or []) + list(i.get("images_other") or []) if r}
    for i in load("data/scheduled_reels.json"):
        if not (i.get("done") or {}).get("kit"):
            keep |= {_base(u) for u in [i.get("url"), i.get("ig_url")] + list(i.get("th_urls") or []) if u}
    return keep


def _token():
    """The run's own GitHub key: GH_TOKEN if set, else the one actions/checkout left in git's settings."""
    if os.environ.get("GH_TOKEN"):
        return os.environ["GH_TOKEN"]
    import base64
    import subprocess
    out = subprocess.run(["git", "-C", SITE, "config", "--get-regexp", r"http\..*\.extraheader"],
                         capture_output=True, text=True).stdout
    m = re.search(r"basic (\S+)", out, re.I)
    return base64.b64decode(m.group(1)).decode().split(":", 1)[1] if m else ""


def _delete_videos(names):
    """Removes these files from the "reels" release. Returns the names that are gone (or were never there)."""
    import urllib.error
    import urllib.request
    token, repo = _token(), os.environ.get("GITHUB_REPOSITORY", "1piecetreasuremap/1piecetreasuremap.github.io")
    if not token or not names:
        return set()

    def gh(method, url):
        req = urllib.request.Request("https://api.github.com" + url, method=method, headers={
            "Authorization": "Bearer " + token, "Accept": "application/vnd.github+json", "User-Agent": "treasure-map"})
        with urllib.request.urlopen(req, timeout=60) as r:
            text = r.read()
            return json.loads(text) if text else {}
    try:
        assets = {a["name"]: a["id"] for a in gh("GET", "/repos/%s/releases/tags/reels" % repo).get("assets", [])}
    except urllib.error.HTTPError as error:
        print("Done taps: reels release not read (%s), videos tried next run." % error.code)
        return set()
    gone = set()
    for n in names:
        if n not in assets:
            gone.add(n)
            continue
        try:
            gh("DELETE", "/repos/%s/releases/assets/%d" % (repo, assets[n]))
            gone.add(n)
        except urllib.error.HTTPError as error:
            print("Done taps: video %s not deleted yet (%s)." % (n, error.code))
    return gone


def process():
    try:
        with open(FILE, encoding="utf-8") as h:
            local = _fresh(json.load(h))
    except (OSError, ValueError):
        return
    if not local["waiting"]:
        return
    keep = _still_needed()
    removed, finished, kept = set(), {}, set()
    want_videos = {v for t in local["waiting"] for v in t.get("videos", []) if v not in keep}
    gone_videos = _delete_videos(want_videos)
    for tap in local["waiting"]:
        files = [f for f in tap.get("files", []) if f not in keep]
        videos = [v for v in tap.get("videos", []) if v not in keep]
        kept |= set(tap.get("files", []) + tap.get("videos", [])) - set(files + videos)
        if any(v not in gone_videos for v in videos):
            continue  # GitHub said no for a video: the whole tap is tried again next run
        for f in files:
            path = os.path.join(SITE, "posts", f)
            if os.path.exists(path):
                os.remove(path)  # the bot's Save step commits it
                removed.add(f)
        finished[tap["id"]] = tap.get("done", []) + files + tap.get("videos_done", []) + videos
    give_up = _stamp(GIVE_UP_DAYS)

    def change(d):
        still = []
        for tap in d["waiting"]:
            if tap["id"] in finished:
                d["mac"].append({"at": tap["at"], "names": finished[tap["id"]]})
            elif tap["at"] < give_up:
                print("Done tap from %s dropped after %d days (nothing deleted)." % (tap["at"], GIVE_UP_DAYS))
            else:
                still.append(tap)
        d["waiting"] = still
        return d
    _push(change, "Done taps: GitHub files deleted")
    print("Done taps: %d picture(s) and %d video(s) deleted from GitHub%s." % (
        len(removed), len(gone_videos), ", %d kept for a post not sent yet" % len(kept) if kept else ""))


CHECKS = "data/check_requests.json"


def record_check(text, message=""):
    """A "Check it" tap on an alert: saved for the Watchman (Mac, every 2 h), which looks into it, fixes it and replies."""
    import saveflag
    text = str(text or "").split("\n🪲")[0][:900]  # the old-bug line stays private: this file is public
    try:  # the owner's message is one short line; Claude gets every detail of it (watchdog.plain)
        with open(os.path.join(SITE, "data", "watchdog.json"), encoding="utf-8") as h:
            full = [t for a in json.load(h).get("alerts", []) if message and str(a.get("id")) == str(message) for t in a["open"].values()]
        if full:
            text = (text + "\nDetails: " + "; ".join(full))[:1500]
    except (OSError, ValueError, KeyError, AttributeError):
        pass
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
