"""Done button = clean up THAT post (owner, 2026-12-21: "I want it to be built, but I want you to be strict with it.
With the build that it doesn't remove any important data").

1. The owner taps ✅ Done on a #post-kit message. The Cloudflare helper (card-watch-worker) deletes the message at once and
   sends GitHub the exact picture file names and reel video names that message carried (repository_dispatch "kit-done").
2. `record` (workflow kit-done.yml) adds them to data/kit_done.json.
3. `process` (every bot run, from kit_cleanup.run) removes each file ONLY when the same rules as "clean up" allow it:
   - a picture: exact file name of a queue post that is live on Instagram AND Threads, TikTok draft sent and older than
     3 days (TikTok can still need it), never a picture another unfinished post uses;
   - a video: exact name in the "reels" release, used only by reels finished everywhere (Instagram, Threads, kit and
     YouTube unless it never goes there), or a Market Watch reel YouTube already has.
   Anything not allowed yet just waits and is tried again next run. A name nothing knows about is never removed.
4. When everything of a tap is handled, its names go to "mac": the Watchman (Mac) trashes only Video Editor files with
   exactly that name, never a protected one (~/Treasure Map/kit_done_mac.py).
"""
import json
import os
import re
import sys
import time
import urllib.request

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.path.join(SITE, "data")
FILE = os.path.join(DATA, "kit_done.json")
SAFE = re.compile(r"^[A-Za-z0-9._-]{1,120}$")  # plain file names only, never a path
KEEP_DAYS = 3


def _read(name, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as h:
            return json.load(h)
    except (OSError, ValueError):
        return default


def _load():
    d = _read("kit_done.json", {})
    d.setdefault("waiting", [])
    d.setdefault("mac", [])
    return d


def _save(d):
    with open(FILE, "w", encoding="utf-8") as h:
        json.dump(d, h, indent=1, ensure_ascii=False)
        h.write("\n")


def record(payload):
    """Saves one Done tap. Only plain, known-looking file names are kept."""
    files = [f for f in payload.get("files") or [] if isinstance(f, str) and SAFE.match(f)]
    videos = [v for v in payload.get("videos") or [] if isinstance(v, str) and SAFE.match(v) and v.endswith(".mp4")]
    if not files and not videos:
        print("Done tap: text only, nothing to clean.")
        return
    d = _load()
    d["waiting"].append({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "files": files, "videos": videos})
    _save(d)
    print("Done tap saved: %d picture(s), %d video(s)." % (len(files), len(videos)))


def _gh(method, url):
    req = urllib.request.Request("https://api.github.com/repos/%s/%s" % (os.environ["GITHUB_REPOSITORY"], url), method=method,
                                 headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                                          "Accept": "application/vnd.github+json", "User-Agent": "treasure-map"})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read()
        return json.loads(text) if text else {}


def _picture_rules():
    """{file name: "remove" | "wait"} for every picture a queue post uses."""
    import social
    old = time.strftime("%Y%m%d-%H%M%S", time.gmtime(time.time() - KEEP_DAYS * 86400))
    verdict = {}
    for i in social._load():
        tt_flag = i.get("tt", False if i.get("made", "") >= social.TT_START else True)
        ok = (i.get("ig") and i.get("th") and tt_flag is not False
              and not (tt_flag is True and i.get("made", "") >= old))  # draft sent: keep 3 days (owner opens it later)
        for rel in i.get("images") or [i.get("image", "")]:
            name = os.path.basename(rel or "")
            if name:
                verdict[name] = "wait" if verdict.get(name) == "wait" or not ok else "remove"
    return verdict


def _video_rules():
    """(names that may go, names that must stay) for the reels release."""
    name = lambda u: (u or "").rsplit("/", 1)[-1]
    yt = set((_read("youtube.json", {}).get("uploaded") or {}))
    free, keep = set(), set()
    for i in _read("scheduled_reels.json", []):
        d = i.get("done", {})
        no_yt = i.get("no_youtube") or i.get("label", "").startswith("Duel")
        ok = all(d.get(k) for k in ("ig", "th", "kit")) and (no_yt or name(i.get("url")) in yt)
        for u in [i.get("url"), i.get("ig_url")] + list(i.get("th_urls") or []):
            if u:
                (free if ok else keep).add(name(u))
    mw = _read("reel.json", {})
    for part in (mw, mw.get("ygo") or {}):
        y = part.get("youtube") or {}
        if y.get("url"):
            (free if name(y["url"]) in yt else keep).add(name(y["url"]))
    return free - keep, keep


def process():
    d = _load()
    if not d["waiting"]:
        return
    pics = _picture_rules()
    free_v, _ = _video_rules()
    assets = None
    still, gone_p, gone_v = [], 0, 0
    for tap in d["waiting"]:
        left_f, left_v = [], []
        for f in tap.get("files", []):
            path = os.path.join(SITE, "posts", f)
            if not os.path.exists(path):
                continue  # already gone (done)
            if pics.get(f) == "remove":
                os.remove(path)  # the bot's Save step commits it
                gone_p += 1
            else:
                left_f.append(f)  # not live everywhere yet, or unknown: never removed
        for v in tap.get("videos", []):
            if assets is None:
                try:
                    assets = {a["name"]: a for a in _gh("GET", "releases/tags/reels").get("assets", [])}
                except Exception as error:
                    print("Done tap: release not read (%s), tried again next run." % type(error).__name__)
                    assets = False
            if assets is False:
                left_v.append(v)
                continue
            if v not in assets:
                continue  # already gone
            if v in free_v:
                _gh("DELETE", "releases/assets/%d" % assets[v]["id"])
                gone_v += 1
            else:
                left_v.append(v)
        if (left_f or left_v) and tap["at"] < time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 30 * 86400)):
            print("Done tap from %s: never allowed in 30 days, left for a normal clean up: %s" % (tap["at"], left_f + left_v))
        elif left_f or left_v:
            still.append(dict(tap, files=left_f, videos=left_v))
        else:
            d["mac"].append({"at": tap["at"], "names": tap.get("files", []) + tap.get("videos", [])})
    d["waiting"] = still
    _save(d)
    if gone_p or gone_v:
        print("Done taps: %d picture(s) and %d video(s) removed (posted everywhere)." % (gone_p, gone_v))


if __name__ == "__main__":
    if sys.argv[1:2] == ["record"]:
        record(json.loads(os.environ.get("PAYLOAD") or "{}"))
    elif sys.argv[1:2] == ["process"]:
        process()
