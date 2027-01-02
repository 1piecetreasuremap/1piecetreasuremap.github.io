"""End-of-run save that can't be lost (added 2026-12-15).

Why: the workflow's last step saves with `git pull --rebase`. When another job changed the same lines of a data
file meanwhile, the rebase stopped on a conflict and the whole run's save was lost. On Dec 15 that lost the
"queued" mark of the Yamato pull, so the next runs queued and posted it again (3 times on Instagram and Threads).

This runs at the end of the bot, before that step. It merges every changed data file with main's newest copy,
JSON-aware (both sides' changes kept; a posted/queued flag that is True on either side stays True), pushes the
result to main, and writes it back to the working files, so the workflow's own save then has nothing to fight.
Off GitHub (on the Mac) it does nothing."""
import json
import os
import subprocess
import tempfile
import time

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
WATCH = ("stores.json", "data/", "posts/", "deck/cards.json")
WHO = {"GIT_AUTHOR_NAME": "Treasure Map", "GIT_AUTHOR_EMAIL": "1piecetreasuremap@users.noreply.github.com",
       "GIT_COMMITTER_NAME": "Treasure Map", "GIT_COMMITTER_EMAIL": "1piecetreasuremap@users.noreply.github.com"}
GONE = object()


def _git(*args, data=None, env=None):
    return subprocess.run(["git", "-C", SITE] + list(args), input=data, capture_output=True, check=True, timeout=120,
                          env=dict(os.environ, **(env or {}))).stdout


def _show(rev, rel):
    try:
        return _git("show", "%s:%s" % (rev, rel))
    except subprocess.CalledProcessError:
        return None


def _key(x):
    if isinstance(x, dict):
        if "id" in x:
            return ("id", json.dumps(x["id"]))
        if "at" in x and "label" in x:
            return ("al", x["at"], x["label"])
    return None


def _scalar(o, t):
    if isinstance(o, bool) and isinstance(t, bool):
        return o or t
    if isinstance(o, (int, float)) and isinstance(t, (int, float)) and not isinstance(o, bool):
        return max(o, t)
    if isinstance(o, str) and isinstance(t, str) and o[:2] == t[:2] == "20":
        return max(o, t)  # dates and times: the newer one
    return o


def merge3(b, o, t):
    """b = the run's starting copy, o = this run's copy, t = main's newest copy."""
    if o == t:
        return o
    if o == b:
        return t
    if t == b:
        return o
    if isinstance(o, dict) and isinstance(t, dict):
        b = b if isinstance(b, dict) else {}
        out = {}
        for k in list(t) + [k for k in o if k not in t]:
            v = merge3(b.get(k, GONE), o.get(k, GONE), t.get(k, GONE))
            if v is not GONE:
                out[k] = v
        return out
    if isinstance(o, list) and isinstance(t, list):
        b = b if isinstance(b, list) else []
        if all(_key(x) for x in o + t + b):
            bm, om, tm = ({_key(x): x for x in L} for L in (b, o, t))
            out = []
            for k in [_key(x) for x in t] + [_key(x) for x in o if _key(x) not in tm]:
                v = merge3(bm.get(k, GONE), om.get(k, GONE), tm.get(k, GONE))
                if v is not GONE:
                    out.append(v)
            return out
        out = [x for x in t if not (x in b and x not in o)]
        return out + [x for x in o if x not in out and x not in b]
    if o is GONE or t is GONE:
        return t if o is GONE else o
    return _scalar(o, t)


def _changed(start):
    tracked = _git("diff", "--name-only", start, "--", *WATCH).decode().split()
    new = _git("ls-files", "--others", "--exclude-standard", "--", *WATCH).decode().split()
    return sorted(set(tracked + new))


def save(note="Update map data (safe save)"):
    if not os.environ.get("GITHUB_ACTIONS"):
        return True
    try:
        start = _git("rev-parse", "HEAD").decode().strip()
        files = _changed(start)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        print("Safe save: skipped (%s)." % error)
        return False
    if not files:
        return True
    for attempt in range(6):
        try:
            _git("fetch", "-q", "origin", "main")
            main = _git("rev-parse", "FETCH_HEAD").decode().strip()
            merged = {}
            for rel in files:
                path = os.path.join(SITE, rel)
                if not os.path.exists(path):
                    continue
                with open(path, "rb") as h:
                    ours = h.read()
                theirs, base = _show(main, rel), _show(start, rel)
                out = ours
                if rel == "deck/cards.json" and theirs is not None and theirs != base:  # one whole fresh list, never two mixed (2027-01-02)
                    merged[rel] = theirs
                    continue
                if rel.endswith(".json") and theirs is not None and theirs != base and theirs != ours:
                    try:
                        o = json.loads(ours)
                        m = merge3(json.loads(base) if base else GONE, o, json.loads(theirs))
                        indent = 1 if ours.startswith(b"[\n ") or ours.startswith(b"{\n ") else None
                        out = json.dumps(m, indent=indent, ensure_ascii=False).encode()
                    except ValueError:
                        pass
                merged[rel] = out
            with tempfile.TemporaryDirectory() as tmp:
                index = {"GIT_INDEX_FILE": os.path.join(tmp, "index")}
                _git("read-tree", main, env=index)
                for rel, data in merged.items():
                    blob = _git("hash-object", "-w", "--stdin", data=data).decode().strip()
                    _git("update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, rel), env=index)
                tree = _git("write-tree", env=index).decode().strip()
            if tree == _git("rev-parse", main + "^{tree}").decode().strip():
                print("Safe save: main already has everything.")
            else:
                commit = _git("commit-tree", tree, "-p", main, "-m", note, env=WHO).decode().strip()
                _git("push", "-q", "origin", commit + ":refs/heads/main")
                print("Safe save: %d files saved to GitHub." % len(merged))
            for rel, data in merged.items():  # the workflow's own save then matches main
                with open(os.path.join(SITE, rel), "wb") as h:
                    h.write(data)
            return True
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            time.sleep(5 + 5 * attempt)
    print("WARNING: safe save failed 6 times; the workflow's save step will try.")
    return False


if __name__ == "__main__":
    save()
