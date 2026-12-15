"""Checks a finished Deck List reel before it is queued (weekly GitHub build, 2026-12-14). Exit 1 on any problem.

    python3 check.py episodes/episode.json out/reel.mp4 [--text-only]
1. Counts: the list adds up (One Piece: 1 leader + 50 + 10 DON!!, max 4 each; Yu-Gi-Oh!: main/extra counts).
2. Pictures: weekly/card_check.py (exact card, base printing) -> must be "0 wrong". Owner rule: a reel that fails
   this is never queued.
3. Voice: whisper transcribes the finished video; every card/deck name the voice says must be heard
   (pronunciation check, owner 2026-12-10). Skipped for a text-only reel.
4. Master: 1080x1920, H.264, 30 fps, AAC 48 kHz, faststart, about -14 LUFS, 15-45 s.
5. Texts + safe box: out/info.json from build.py (lengths, no questions/calls to action, key text inside the safe box).
"""
import difflib, json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, ".."))
from common import master_problems, name_heard, norm, transcribe_video  # noqa: E402

ep_path, video = sys.argv[1], sys.argv[2]
text_only = "--text-only" in sys.argv
ep = json.load(open(ep_path, encoding="utf-8"))
info = json.load(open(os.path.join(ROOT, "out", "info.json"), encoding="utf-8"))
bad = []

# 1. counts
L = ep["list"]
main_n = sum(c["n"] for c in L["main"])
if ep.get("aspect") == 0.716:      # One Piece: main list holds the 50 + the 10 DON!!, the leader is in the engine
    don = [c for c in L["main"] if c["card"]["name"] == "DON!!"]
    if not don or don[0]["n"] != 10 or main_n - 10 != 50:
        bad.append(f"One Piece list is {main_n - 10} + DON {don[0]['n'] if don else 0}, need 50 + 10")
    if any(c["n"] > 4 for c in L["main"] if c["card"]["name"] != "DON!!"):
        bad.append("a card over 4 copies")
else:
    if main_n != L["mainCount"] or sum(c["n"] for c in L["extra"]) != L["extraCount"]:
        bad.append(f"Yu-Gi-Oh! list adds up to {main_n}/{sum(c['n'] for c in L['extra'])}, screen says {L['mainCount']}/{L['extraCount']}")
print(f"counts: main {main_n}, extra {sum(c['n'] for c in L['extra'])}, total value ${ep['cost']['total']}")

# 2. pictures
r = subprocess.run([sys.executable, os.path.join(ROOT, "..", "card_check.py"), ep_path], capture_output=True, text=True)
print(r.stdout.strip()[-3000:])
if r.returncode != 0 or not re.search(r"\b0 wrong", r.stdout):
    bad.append("card_check failed")
    open(os.path.join(ROOT, "out", "card_check_failed"), "w").write(r.stdout[-2000:])

# 3. voice
if text_only:
    print("voice: none (text-only reel)")
else:
    heard = transcribe_video(video)
    print("\nHEARD:", heard)
    for v in ep["voice"]:
        for n, al in v.get("need", []):
            if not name_heard(n, heard, al):
                bad.append(f"name not heard right: {n}")
    script = " ".join(v["show"] for v in ep["voice"])
    sm = difflib.SequenceMatcher(None, norm(script).split(), norm(heard).split())
    print(f"script vs heard: {sm.ratio():.2f} word match")
    if sm.ratio() < 0.6:
        bad.append(f"voice does not match the script ({sm.ratio():.2f})")

# 4. master
spec, mp = master_problems(video)
print("master:", spec)
bad += mp

# 5. texts + safe box
bad += info.get("text", []) + info.get("safe", [])
print("\n" + ("ALL CHECKS PASSED" if not bad else "PROBLEMS:\n  " + "\n  ".join(dict.fromkeys(bad))))
sys.exit(1 if bad else 0)
