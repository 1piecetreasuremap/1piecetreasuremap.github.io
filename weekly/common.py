"""Shared helpers for the weekly build (GitHub workflow "weekly-build", added 2026-12-14).

Owner, 2026-12-14: "i want them to be auto build and i mean everything without my interference" and
"i want it to happen without my mac being awake". Everything here runs on ubuntu (GitHub Actions) and on a Mac.
"""
import datetime as dt
import difflib
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(HERE)
NY = ZoneInfo("America/New_York")
REPO = "1piecetreasuremap/1piecetreasuremap.github.io"
WHO = {"GIT_AUTHOR_NAME": "Treasure Map", "GIT_AUTHOR_EMAIL": "1piecetreasuremap@users.noreply.github.com",
       "GIT_COMMITTER_NAME": "Treasure Map", "GIT_COMMITTER_EMAIL": "1piecetreasuremap@users.noreply.github.com"}
VOICES = {"F": ["af_heart", "af_bella", "Zoey"], "M": ["am_puck", "am_michael", "Easton"]}  # OK'd by the owner; made in voices.py
UA = {"User-Agent": "TreasureMapWeekly/1.0 (fan project)"}
# Owner rules: no engagement questions, no calls to action (videos, captions, kit texts).
BANNED = r"\?|\bcomment|\bfollow\b|\bsubscribe|\bsave this|link in bio|\bshare\b|\btag a\b|let me know|\bdrop a\b|\bclick\b"


def get(url, raw=False, tries=3, headers=None):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers or UA), timeout=60) as r:
                b = r.read()
            return b if raw else json.loads(b)
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(3 + 4 * i)


WORDS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}


def w(n):
    """Number in words (what the voice says)."""
    n = int(n)
    if n < 20:
        return WORDS[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else "-" + WORDS[n % 10])
    if n < 1000:
        rest = n % 100
        return WORDS[n // 100] + " hundred" + ("" if not rest else " and " + w(rest))
    if n < 10000:
        rest = n % 1000
        return w(n // 1000) + " thousand" + ("" if not rest else (" and " if rest < 100 else " ") + w(rest))
    return str(n)


def money_say(v):
    if v < 1:
        return f"{w(max(1, round(v * 100)))} cents"
    if v < 2:
        return "under two bucks"
    return f"about {w(round(v))} bucks"


ORD = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth", 9: "ninth",
       10: "tenth", 11: "eleventh", 12: "twelfth", 13: "thirteenth", 14: "fourteenth", 15: "fifteenth", 16: "sixteenth",
       17: "seventeenth", 18: "eighteenth", 19: "nineteenth", 20: "twentieth"}


def norm(s):
    s = re.sub(r"(?<=\d)(?=[a-z])|(?<=[a-z])(?=\d)", " ", s.lower().replace("-", " "))
    return " ".join(re.sub(r"[^a-z0-9' ]", " ", s).split())


STOP = {"the", "and", "of", "a", "an", "to", "in", "on", "at", "for", "with", "from", "de", "la"}


def name_heard(name, heard, aliases=()):
    """True when whisper's text holds the name. Whisper spells rare names its own way ("Gunco" for Gunko, "gear free"
    for Gearfried), so each real word of the name (3+ letters) may match a heard word, or two heard words run together,
    at 70% letter similarity; most of the name's words must match (2 of 2, 2 of 3, 3 of 4), or an accepted alias is heard."""
    H = norm(heard)
    if any(a and f" {norm(a)} " in f" {H} " for a in aliases):
        return True
    words = [x for x in norm(name).split() if len(x) >= 3 and x not in STOP and not x.isdigit()]
    if not words:
        return True
    hw = H.split()
    grams = set(hw) | {a + b for a, b in zip(hw, hw[1:])} | {a + b + c for a, b, c in zip(hw, hw[1:], hw[2:])}
    ok = sum(1 for x in words if x in grams or any(difflib.SequenceMatcher(None, x, y).ratio() >= 0.7 for y in grams))
    need = max(1, -(-len(words) * 6 // 10))
    return ok >= need


def whisper(path_wav):
    model = os.environ.get("WHISPER_MODEL", os.path.expanduser("~/.local/share/whisper.cpp/models/ggml-base.bin"))
    r = subprocess.run([os.environ.get("WHISPER_BIN", "whisper-cli"), "-m", model, "-l", "en", "-mc", "0", "-np", "-nt", "-f", path_wav],
                       capture_output=True, text=True)
    return " ".join(r.stdout.split())


def transcribe_video(video, start=None, end=None):
    with tempfile.TemporaryDirectory() as d:
        wav = os.path.join(d, "a.wav")
        cut = (["-ss", f"{start:.2f}", "-to", f"{end:.2f}"] if start is not None else [])
        subprocess.run(["ffmpeg", "-v", "error", "-y"] + cut + ["-i", video, "-ar", "16000", "-ac", "1", wav], check=True)
        return whisper(wav)


def transcribe_windows(video, win=8.0, step=5.0):
    """Whisper on the whole mix sometimes drops lines after a sound effect (2026-12-14: heard 3 of 12 lines).
    So the finished video is heard in overlapping 8 s windows; every name fits whole inside at least one window."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                               capture_output=True, text=True).stdout.strip() or 0)
    parts, t = [], 0.0
    while t < dur:
        parts.append(transcribe_video(video, t, min(dur, t + win)))
        t += step
    return " ".join(parts)


def script_recall(script, heard):
    """Share of the script's words heard in order (windows overlap, so plain similarity would punish the repeats)."""
    # numbers are left out on both sides: the voice says "nine hundred", whisper writes "900" (2026-12-18, a price-heavy
    # Deck List scored 0.59 with every word heard right)
    NUMW = {"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
            "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty", "fifty", "sixty",
            "seventy", "eighty", "ninety", "hundred", "thousand", "and"}
    keep = lambda t: [x for x in norm(t).split() if x not in NUMW and not x.isdigit()]
    a, b = keep(script), keep(heard)
    if not a:
        return 1.0
    return sum(m.size for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()) / len(a)


def master_problems(video, max_len=45.05):
    """Master spec (CLAUDE.md): 1080x1920, H.264, 30 fps, AAC 48 kHz, faststart, about -14 LUFS, length limit."""
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", video],
                                      capture_output=True, text=True).stdout)
    v = next(s for s in probe["streams"] if s["codec_type"] == "video")
    au = next((s for s in probe["streams"] if s["codec_type"] == "audio"), None)
    dur = float(probe["format"]["duration"])
    lufs = subprocess.run(["ffmpeg", "-i", video, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", lufs)[-1])
    fps = eval(v["r_frame_rate"])
    with open(video, "rb") as h:
        head = h.read(1 << 16)
    spec = (f"{v['width']}x{v['height']} {v['codec_name']} {fps:.0f} fps {int(probe['format']['bit_rate']) / 1e6:.1f} Mbps · "
            f"{au and au['codec_name']} {au and au['sample_rate']} Hz · {dur:.1f} s · {I} LUFS")
    bad = [msg for cond, msg in [
        ((v["width"], v["height"]) == (1080, 1920), "not 1080x1920"), (v["codec_name"] == "h264", "not H.264"),
        (round(fps) == 30, "not 30 fps"), (au is not None and au["codec_name"] == "aac", "audio not AAC"),
        (au is not None and au["sample_rate"] == "48000", "audio not 48 kHz"), (dur <= max_len, f"longer than {max_len:.0f} s"),
        (dur >= 15, "shorter than 15 s"), (abs(I + 14) <= 1, "loudness not about -14 LUFS"),
        (head.find(b"moov") != -1 and (head.find(b"mdat") == -1 or head.find(b"moov") < head.find(b"mdat")), "not faststart")]
        if not cond]
    return spec, bad


def text_problems(title, caption, voice_lines=()):
    """Owner text rules: lengths (YouTube title 100, Instagram 2200) and no questions or calls to action."""
    bad = []
    if not title or len(title) > 100:
        bad.append("YouTube title missing or over 100")
    if len(caption) > 2200:
        bad.append("caption over 2200")
    if re.search(BANNED, title + "\n" + caption + "\n" + " ".join(voice_lines), re.I):
        bad.append("question or call to action in the texts or voice")
    return bad


# ---------- voice log (repo copy weekly/voice_log.md is the source; owner 2026-12-13: rotate F/M, log every reel) ----------
LOG = os.path.join(HERE, "voice_log.md")


def last_gender(text=None):
    text = text if text is not None else open(LOG, encoding="utf-8").read()
    rows = [l for l in text.splitlines() if re.match(r"\|\s*\d{4}-\d{2}-\d{2}", l)]
    m = re.search(r"\((F|M)\)", rows[-1]) if rows else None
    return m.group(1) if m else "M"


def gender(voice):
    return "F" if voice in VOICES["F"] or voice.startswith("af_") else "M"


# ---------- saving to GitHub right away, on top of the newest main (same idea as scripts/saveflag.py) ----------
def _git(*args, data=None, env=None):
    r = subprocess.run(["git", "-C", SITE] + list(args), input=data, capture_output=True, check=True, timeout=120,
                       env=dict(os.environ, **(env or {})))
    return r.stdout


def push_files(changes, note):
    """changes: {path in repo: change(old_text_or_None) -> new_text or None (no change)}. Read-modify-write on the
    newest main, retried on a clash, so other workflows' and tabs' entries are never overwritten.
    On GitHub uses git; on a Mac uses the API with the Keychain key."""
    if os.environ.get("GITHUB_ACTIONS"):
        for attempt in range(8):
            try:
                _git("fetch", "-q", "origin", "main")
                base = _git("rev-parse", "FETCH_HEAD").decode().strip()
                news = {}
                for rel, change in changes.items():
                    try:
                        old = _git("show", "FETCH_HEAD:" + rel).decode("utf-8")
                    except subprocess.CalledProcessError:
                        old = None
                    new = change(old)
                    if new is not None and new != old:
                        news[rel] = new
                if not news:
                    return True
                with tempfile.TemporaryDirectory() as tmp:
                    index = {"GIT_INDEX_FILE": os.path.join(tmp, "index")}
                    _git("read-tree", base, env=index)
                    for rel, text in news.items():
                        blob = _git("hash-object", "-w", "--stdin", data=text.encode("utf-8")).decode().strip()
                        _git("update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, rel), env=index)
                    tree = _git("write-tree", env=index).decode().strip()
                commit = _git("commit-tree", tree, "-p", base, "-m", note, env=WHO).decode().strip()
                _git("push", "-q", "origin", commit + ":refs/heads/main")
                print("Saved to GitHub:", note, "(" + ", ".join(news) + ")")
                return True
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                time.sleep(4 + 4 * attempt)
        raise RuntimeError("could not save to GitHub: " + note)
    return _push_api(changes, note)


def _token():
    t = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if t:
        return t
    r = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", "one-piece-map-github", "-w"], capture_output=True, text=True)
    return r.stdout.strip()


def api(method, url, data=None, ctype=None, raw_body=None, timeout=120):
    url = url if url.startswith("http") else "https://api.github.com" + url
    h = {"Authorization": "Bearer " + _token(), "Accept": "application/vnd.github+json", "User-Agent": "tm-weekly/1.0"}
    body = raw_body if raw_body is not None else (None if data is None else json.dumps(data).encode())
    if ctype or data is not None:
        h["Content-Type"] = ctype or "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h, method=method), timeout=timeout) as r:
        out = r.read()
    return json.loads(out) if out else {}


def _push_api(changes, note):
    import base64
    import urllib.error
    R = "/repos/" + REPO
    for attempt in range(6):
        head = api("GET", R + "/git/ref/heads/main")["object"]["sha"]
        tree = api("GET", R + "/git/commits/" + head)["tree"]["sha"]
        entries = []
        for rel, change in changes.items():
            try:
                old = base64.b64decode(api("GET", R + "/contents/" + rel + "?ref=" + head)["content"]).decode("utf-8")
            except urllib.error.HTTPError:
                old = None
            new = change(old)
            if new is not None and new != old:
                sha = api("POST", R + "/git/blobs", {"content": base64.b64encode(new.encode()).decode(), "encoding": "base64"})["sha"]
                entries.append({"path": rel, "mode": "100644", "type": "blob", "sha": sha})
        if not entries:
            return True
        new_tree = api("POST", R + "/git/trees", {"base_tree": tree, "tree": entries})["sha"]
        who = {"name": "Treasure Map", "email": "1piecetreasuremap@users.noreply.github.com"}
        commit = api("POST", R + "/git/commits", {"message": note, "tree": new_tree, "parents": [head], "author": who, "committer": who})["sha"]
        try:
            api("PATCH", R + "/git/refs/heads/main", {"sha": commit})  # fast-forward only: a clash retries
            print("Saved to GitHub:", note)
            return True
        except urllib.error.HTTPError:
            time.sleep(3 + 3 * attempt)
    raise RuntimeError("could not save to GitHub: " + note)


def read_main(rel):
    """Newest copy of a repo file (GitHub: origin/main; Mac: the API)."""
    if os.environ.get("GITHUB_ACTIONS"):
        _git("fetch", "-q", "origin", "main")
        try:
            return _git("show", "FETCH_HEAD:" + rel).decode("utf-8")
        except subprocess.CalledProcessError:
            return None
    import base64
    import urllib.error
    try:
        return base64.b64decode(api("GET", "/repos/%s/contents/%s?ref=main" % (REPO, rel))["content"]).decode("utf-8")
    except urllib.error.HTTPError:
        return None


def now_ny():
    return dt.datetime.now(NY)
