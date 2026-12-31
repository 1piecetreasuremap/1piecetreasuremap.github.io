"""Bug tracker away from the Mac (owner, 2026-12-22: "would it work while the Mac is off?" ... "Yes, build it").
The list itself is private, on our Cloudflare helper (team-boss), never in this public repo. No Claude needed for any of this.

- The watchdog calls had_before() when it raises an alert, so the alert says "we had this before" and what fixed it.
- The cloud task "Check it" uses the commands (it has no key: `start` proves it is ours by saving a fingerprint in this repo):
    python3 scripts/bug_list.py start                      once per session, first
    python3 scripts/bug_list.py find <words>               had it before? cause + fix
    python3 scripts/bug_list.py save <id> "<title>" "<cause>" "<fix>" "<alarm>"   new bug, or an old one fixed better
      alarm = start of the id of the check in scripts/watchdog.py that catches it; no such check = the bug stays open
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

URL = "https://team-boss.cloudfare-9bb.workers.dev/api"
HERE = os.path.dirname(os.path.abspath(__file__))
CLAIM = os.path.join(HERE, "..", "data", "bug_claim.json")
WORD = os.path.join(os.path.expanduser("~"), ".bug_list_word")  # outside the repo on purpose
MARK = "\n🪲 "


def _call(key, wait=10, **body):
    r = urllib.request.Request(URL, data=json.dumps(dict(body, account="treasure-map")).encode(), headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "treasure-map-bug-list"})
    with urllib.request.urlopen(r, timeout=wait) as h:
        out = json.load(h)
    if not out.get("ok"):
        raise RuntimeError(out.get("error", "refused"))
    return out


def had_before(ids):
    """One extra line for an alert, or "". Never raises: the alert goes out whatever happens here."""
    try:
        token, now = os.environ["DISCORD_TOKEN"].strip(), str(int(time.time()))
        # the bot signs the time with a key both sides already have; the key itself is never sent
        sign = hmac.new(token.encode(), ("bugs:" + now).encode(), hashlib.sha256).hexdigest()
        hits = _call("bot.%s.%s" % (now, sign), op="bugs-match", ids=list(ids)[:20])["hits"]
        out = []
        for h in hits[:2]:
            b = h["bugs"]
            out.append("Had this before (%s): %s. Last fix: %s" % (b[0]["last"], b[0]["title"], b[0]["fix"]) if len(b) == 1
                       else "Maybe one of these again: " + " / ".join(x["title"] for x in b[:4]))
        return MARK + MARK.join(x[:350] for x in out) if out else ""
    except Exception as error:
        print("Bug list: not asked (%s)." % type(error).__name__)
        return ""


def _git(*a):
    return subprocess.run(["git", "-C", os.path.join(HERE, "..")] + list(a), capture_output=True, text=True, timeout=90)


def start():
    return claim("bug list claim", "data/bug_claim.json", lambda word: "ready, %d bugs in the list" % len(_call(word, op="bugs")["bugs"]))


def claim(note, file, hello):
    """Prove we are ours: a fingerprint of a random word, saved in this repo (scripts/study_book.py uses it too)."""
    word = secrets.token_hex(32)
    with open(os.open(WORD, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as h:
        h.write(word)
    who = ["-c", "user.name=Treasure Map bot", "-c", "user.email=bot@users.noreply.github.com"]
    for n in range(4):
        _git("fetch", "-q", "origin", "main")
        _git("checkout", "-q", "-B", "main", "origin/main")
        with open(CLAIM, "w") as h:
            json.dump({"claim": hashlib.sha256(word.encode()).hexdigest()}, h)
        _git("add", file)
        _git(*who, "commit", "-q", "-m", note)
        if _git("push", "-q", "origin", "HEAD:main").returncode == 0:
            break
        time.sleep(3)
    else:
        raise SystemExit("could not save the claim on GitHub")
    for n in range(6):
        try:
            print(hello(word))
            return
        except (urllib.error.URLError, RuntimeError):
            time.sleep(10)
    raise SystemExit("the private helper did not let us in")


def main(a):
    if a[:1] == ["start"]:
        return start()
    if not a or a[0] not in ("find", "save") or not os.path.exists(WORD):
        raise SystemExit(__doc__)
    word = open(WORD).read().strip()
    bugs = _call(word, op="bugs")["bugs"]
    if a[0] == "find":
        words = re.findall(r"\w{3,}", " ".join(a[1:]).lower())
        score = lambda b: sum(w in json.dumps(b, ensure_ascii=False).lower() for w in words)
        for b in [b for b in sorted(bugs, key=score, reverse=True) if score(b)][:4]:
            print("%s | %s | %s | seen %s | CAUSE: %s | FIX: %s | ALARM: %s" % (b["state"], b["id"], b["title"], ", ".join(b["seen"]), b["cause"], b["fix"], b["alarm"]))
        if not any(score(b) for b in bugs):
            print("not seen before")
    elif len(a) == 6:
        old = next((b for b in bugs if b["id"] == a[1]), {"seen": []})
        real = len(a[5]) > 3 and '"' + a[5] in open(os.path.join(HERE, "watchdog.py"), encoding="utf-8").read()
        day = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 5 * 3600))
        bug = {"id": a[1], "title": a[2], "cause": a[3], "fix": a[4], "alarm": a[5] if real else "none", "state": "fixed" if real else "open",
               "seen": old["seen"] + ([day] if day not in old["seen"] else [])}
        _call(word, op="bug-save", bug=bug)
        print("saved, " + ("fixed" if real else "STAYS OPEN: no check with that name in scripts/watchdog.py"))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
