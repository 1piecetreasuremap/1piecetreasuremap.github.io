"""Checks a finished idea reel before it is handed over. Exit 1 on any problem.

    python3 check.py episodes/<episode>.json <video.mp4>
1. Pictures: weekly/card_check.py on the episode (exact printing / exact card) -> must say "0 wrong".
2. Voice (pronunciation rule, 2026-12-10): whisper-cpp transcribes the FINAL video; every name in a line's "need"
   list (first = the real name, the rest = accepted whisper spellings of the same sound) must be heard. If a name is
   missing from the full transcript, that line alone is cut from the video and transcribed again. The whole
   transcript is compared word by word with the script ("show" text) and every difference is printed.
3. Texts: no questions or calls to action in the voice lines, on-screen text or the .txt caption; caption <= 2200,
   YouTube title <= 100 (aim 60).
4. Master: 1080x1920, 30 fps, H.264, AAC 48 kHz, 30-45 s, about -14 LUFS, true peak <= -1 dBTP.
Also writes out/<stem>-sheet.jpg (contact sheet, 1 frame every 2 s) to look at before handing over.
"""
import difflib, json, math, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
ep_path, video = sys.argv[1], sys.argv[2]
ep = json.load(open(ep_path, encoding="utf-8"))
vj = json.load(open(os.path.join(ROOT, "public", "run", "voice.json"), encoding="utf-8"))
MODEL = os.environ.get("WHISPER_MODEL", os.path.expanduser("~/.local/share/whisper.cpp/models/ggml-base.bin"))
bad = []

# 1. pictures
r = subprocess.run([sys.executable, os.path.join(ROOT, "..", "card_check.py"), ep_path], capture_output=True, text=True)
print(r.stdout.strip())
if r.returncode != 0 or not re.search(r"\b0 wrong", r.stdout):
    bad.append("card_check failed")
    os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)
    open(os.path.join(ROOT, "out", "card_check_failed"), "w").write(r.stdout[-2000:])
TEXT_ONLY = os.environ.get("TEXT_ONLY") == "1" or "--text-only" in sys.argv

# 2. voice
def whisper(start=None, end=None):
    with tempfile.TemporaryDirectory() as d:
        wav = os.path.join(d, "a.wav")
        cut = ["-ss", f"{max(0, start):.2f}", "-to", f"{end:.2f}"] if start is not None else []
        subprocess.run(["ffmpeg", "-v", "error", "-y", *cut, "-i", video, "-ar", "16000", "-ac", "1", wav], check=True)
        out = subprocess.run([os.environ.get("WHISPER_BIN", "whisper-cli"), "-m", MODEL, "-l", "en", "-np", "-nt", "-f", wav], capture_output=True, text=True).stdout
    return " ".join(out.split())
NUMW = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                         "seventeen eighteen nineteen".split())}
NUMW.update({w: str(10 * i) for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if i >= 2})
def norm(s):
    """Lower case words for comparing script and whisper: '$4.54' -> '454', 'OP06' -> 'op 6', 'five dollars' -> '5'."""
    s = s.lower().replace("-", " ").replace("$", " ")
    s = re.sub(r"(?<=\d)[.,](?=\d)", "", s)
    s = re.sub(r"(?<=\d)(?=[a-z])|(?<=[a-z])(?=\d)", " ", s)
    s = re.sub(r"[^a-z0-9' ]", " ", s)
    w = [NUMW.get(x, x) for x in s.split() if x not in ("dollar", "dollars")]
    w = [x.lstrip("0") or "0" if x.isdigit() else x for x in w]
    return " " + " ".join(w) + " "

def spans():
    """Where each voice line sits in the final video (same timing rules as the compositions)."""
    out = []
    if ep.get("comp") == "ReadItAgain":
        MINV = {"hook": 75, "setup": 90, "hand": 90, "read": 150, "official": 90, "result": 90, "price": 130, "recap": 105}
        order = [k for k in ["hook", "setup", "hand", "read", "official", "result", "price", "recap"] if k != "price" or ep.get("price")]
        at = 0
        for k in order:
            t = 8
            for l in [v for v in vj if v["scene"] == k]:
                s0 = t + (l.get("lead") or 0); n = math.ceil(l["dur"] * 30)
                out.append(((at + s0) / 30, (at + s0 + n) / 30)); t = s0 + n + 9
            at += max(MINV[k], t - 9 + (45 if k == "recap" else 20))
    else:
        MINB = {"hook": 80, "card": 80, "rule": 130, "event": 140, "recap": 120, "duel": 110}
        at = 0
        for i, s in enumerate(ep["scenes"]):
            t = 4 if i == 0 else 10
            for l in [v for v in vj if v["scene"] == s["id"]]:
                n = math.ceil(l["dur"] * 30); out.append(((at + t) / 30, (at + t + n) / 30)); t += n + 9
            at += max(s.get("min") or MINB[s["type"]], t - 9 + (40 if i == len(ep["scenes"]) - 1 else 12))
    return out

if not TEXT_ONLY:
    heard = whisper()
    H = norm(heard)
    print("\nHEARD:", heard)
    SP = spans()
    for i, l in enumerate(ep["voice"]):
        need = l.get("need") or []
        if not need:
            continue
        alone = None
        for g in (need if isinstance(need[0], list) else [need]):
            ok = any(norm(n) in H for n in g)
            how = "full transcript"
            if not ok:
                alone = alone or whisper(SP[i][0] - 0.15, SP[i][1] + 0.15)
                ok = any(norm(n) in norm(alone) for n in g)
                how = f"line alone: {alone!r}"
            if not ok:   # fuzzy word match (common.name_heard), as in topdecks/check.py (2026-12-15)
                sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
                from common import name_heard
                ok = any(name_heard(n, alone or heard) for n in g)
                how += " (fuzzy)" if ok else ""
            print(f"{'OK  ' if ok else 'FAIL'} name: {g[0]:28} ({how})")
            if not ok:
                bad.append(f"name not heard right: {g[0]}")
    script = " ".join(v.get("show", v["say"]) for v in ep["voice"])
    a, b = norm(script).split(), H.split()
    sm = difflib.SequenceMatcher(None, a, b)
    print(f"\nscript vs heard: {sm.ratio():.2f} word match ({len(a)} script words)")
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != "equal":
            print(f"  {op:8} script: {' '.join(a[i1:i2])!r:44} heard: {' '.join(b[j1:j2])!r}")
    print("voice:", ", ".join(sorted({v.get("voice", "?") for v in vj})))
    # whisper base sometimes drops a whole stretch of a long file: also listen line by line (cut from the final video)
    print("\nline by line (final video):")
    weak = []
    for i, l in enumerate(ep["voice"]):
        want = norm(l.get("show", l["say"])).split()
        got = norm(whisper(SP[i][0] - 0.12, SP[i][1] + 0.12)).split()
        r = difflib.SequenceMatcher(None, want, got).ratio()
        # whisper splits/merges words ("banish trashed" -> "ban is trash"): also compare the letters with spaces removed
        r = max(r, difflib.SequenceMatcher(None, "".join(want), "".join(got)).ratio())
        print(f"  {r:.2f}  {' '.join(want)!r:70} heard {' '.join(got)!r}")
        if r < 0.6:
            weak.append(i)
    if weak:
        bad.append(f"lines not heard right (word match < 0.6): {weak}")
else:
    print("voice: none (text-only reel)")

# 3. texts
BANNED = r"\?|\bcomment|\bfollow\b|\bsubscribe|\bsave this|link in bio|\bshare\b|\btag a\b|let me know|\bdrop a\b|\bclick\b"
screen = json.dumps({k: v for k, v in ep.items() if k not in ("voice", "export", "data", "sfx")}, ensure_ascii=False)
voice_txt = "" if TEXT_ONLY else " ".join(v["say"] + " " + v.get("show", "") for v in ep["voice"])
txt_path = os.path.join(ROOT, "out", ep["export"]["stem"] + ".txt")
txt = open(txt_path, encoding="utf-8").read()
title = txt.split("\n", 1)[0].replace("YouTube title: ", "")
caption = txt.split("\n", 2)[2].strip() if txt.count("\n") >= 2 else ""
for where, t in (("voice", voice_txt), ("screen", screen), ("caption", txt)):
    m = re.search(BANNED, t, re.I)
    if m:
        bad.append(f"question or call to action in {where}: {m.group(0)!r}")
if not txt.startswith("YouTube title: "):
    bad.append(".txt must start with 'YouTube title: '")
if len(caption) > 2200: bad.append("caption over 2200")
if len(title) > 100: bad.append("YouTube title over 100")
print(f"\ntexts: YouTube title {len(title)} chars ({title!r}) · caption {len(caption)}/2200")

# 4. master
probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", video], capture_output=True, text=True).stdout)
v = next(s for s in probe["streams"] if s["codec_type"] == "video")
au = next(s for s in probe["streams"] if s["codec_type"] == "audio")
dur = float(probe["format"]["duration"])
lufs = subprocess.run(["ffmpeg", "-i", video, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", lufs)[-1])
TP = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", lufs)[-1])
spec = (f"{v['width']}x{v['height']} {v['codec_name']} {eval(v['r_frame_rate']):.0f} fps {int(probe['format']['bit_rate'])/1e6:.1f} Mbps · "
        f"{au['codec_name']} {au['sample_rate']} Hz {int(au.get('bit_rate', 0))//1000}k · {dur:.1f} s · {I} LUFS · TP {TP} dBTP")
print("master:", spec)
for cond, msg in [((v["width"], v["height"]) == (1080, 1920), "not 1080x1920"), (v["codec_name"] == "h264", "not H.264"),
                  (round(eval(v["r_frame_rate"])) == 30, "not 30 fps"), (au["sample_rate"] == "48000", "audio not 48 kHz"),
                  ((15 if TEXT_ONLY else 29.5) <= dur <= 45.05, f"length {dur:.1f} s is outside 30-45 s"), (abs(I + 14) <= 1, "loudness not about -14 LUFS"),
                  (TP <= -0.9, "true peak above -1 dBTP")]:
    if not cond:
        bad.append(msg)

sheet = os.path.join(ROOT, "out", ep["export"]["stem"] + "-sheet.jpg")
n = max(1, math.ceil(dur / 2))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vf", f"fps=0.5,scale=270:480,tile=6x{math.ceil(n / 6)}", "-frames:v", "1", sheet])
print("contact sheet:", sheet)
print("\n" + ("ALL CHECKS PASSED" if not bad else "PROBLEMS:\n  " + "\n  ".join(bad)))
sys.exit(1 if bad else 0)
