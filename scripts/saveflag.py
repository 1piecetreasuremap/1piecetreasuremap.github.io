"""Saves a "posted" flag to GitHub RIGHT AWAY, on top of the newest main (added 2026-12-11).

Why: the bot used to save its state once, at the end of the run. When that save hit a push conflict (another
workflow wrote the same files meanwhile), it was lost without a sound, and the next run posted the same thing
again (the Dec 10 double reel). Now every part that posts (Instagram, Threads, Facebook, kit) is written to main
the moment it is done, so a post can never be forgotten, whatever happens to the end-of-run save.

It builds the commit with git plumbing (a private index), so the run's own working files are never touched.
Off GitHub (on the Mac) it does nothing: the caller has already changed the local file."""
import json
import os
import subprocess
import tempfile
import time

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
WHO = {"GIT_AUTHOR_NAME": "Treasure Map", "GIT_AUTHOR_EMAIL": "1piecetreasuremap@users.noreply.github.com",
       "GIT_COMMITTER_NAME": "Treasure Map", "GIT_COMMITTER_EMAIL": "1piecetreasuremap@users.noreply.github.com"}


def _git(*args, data=None, env=None):
    r = subprocess.run(["git", "-C", SITE] + list(args), input=data, capture_output=True, check=True, timeout=120,
                       env=dict(os.environ, **(env or {})))
    return r.stdout


def push_json(rel, change, note, dump):
    """rel: file inside the site, e.g. "data/social_queue.json". change(data) gets main's newest copy (None if
    missing) and returns the new data, or None when main already has it. dump(data) -> text, same format the
    bot writes, so the end-of-run save sees the identical change and merges cleanly."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return True
    for attempt in range(6):
        try:
            _git("fetch", "-q", "origin", "main")
            base = _git("rev-parse", "FETCH_HEAD").decode().strip()
            try:
                data = json.loads(_git("show", "FETCH_HEAD:" + rel))
            except (subprocess.CalledProcessError, ValueError):
                data = None
            new = change(data)
            if new is None:
                return True  # already on main
            blob = _git("hash-object", "-w", "--stdin", data=dump(new).encode()).decode().strip()
            with tempfile.TemporaryDirectory() as tmp:
                index = {"GIT_INDEX_FILE": os.path.join(tmp, "index")}
                _git("read-tree", base, env=index)
                _git("update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, rel), env=index)
                tree = _git("write-tree", env=index).decode().strip()
            commit = _git("commit-tree", tree, "-p", base, "-m", note, env=WHO).decode().strip()
            _git("push", "-q", "origin", commit + ":refs/heads/main")
            print("Saved to GitHub: %s" % note)
            return True
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            time.sleep(5 + 5 * attempt)
    print("WARNING: could not save to GitHub right away (%s); the end-of-run save will try." % note)
    return False


def mark_queue(item_id, key, item):
    """data/social_queue.json: sets item[key] = True for this id on main (adds the whole item if main lacks it)."""
    def change(q):
        q = q if isinstance(q, list) else []
        for x in q:
            if x.get("id") == item_id:
                if x.get(key) is True:
                    return None
                x[key] = True
                if item.get("trend_tags") is not None:  # scout hashtags: every platform keeps the same caption
                    x["caption"], x["trend_tags"] = item["caption"], item["trend_tags"]
                return q
        q.append(dict(item))
        return q
    return push_json("data/social_queue.json", change, "Posted: %s %s" % (item_id, key),
                     lambda q: json.dumps(q[-60:], indent=1))


def mark_reel(at, label, key, item):
    """data/scheduled_reels.json: sets done[key] = True for the reel with this time and label on main."""
    def change(items):
        items = items if isinstance(items, list) else []
        for x in items:
            if x.get("at") == at and x.get("label") == label:
                if x.setdefault("done", {}).get(key):
                    return None
                x["done"][key] = True
                if item.get("trend_tags") is not None:  # scout hashtags: every platform keeps the same caption
                    x["caption"], x["trend_tags"] = item["caption"], item["trend_tags"]
                return items
        items.append(dict(item))
        return items
    return push_json("data/scheduled_reels.json", change, "Posted: %s %s" % (label, key),
                     lambda items: json.dumps(items, indent=1, ensure_ascii=False))
