"""Voices the episode's lines with Kokoro (free, local; the owner's 4 OK'd voices: af_heart, af_bella, am_puck,
am_michael) into public/run/, and writes public/run/voice.json with each line's length for the render.

    python3 make_voice.py episodes/<episode>.json <voice>
Kokoro is deterministic, so each "take" is a slightly different speed. Whisper listens to every take; the take
that matches the script best is kept, and a line with "need" (the leader name) must have the name heard.
Hard names use Kokoro phoneme markup in the "say" text, e.g. [Luffy](/lˈufi/) (data/names.json).
Env: SPEEDS (default 1.08,1.03,1.13), WHISPER_MODEL.
"""
import difflib, json, os, re, subprocess, sys, tempfile
import numpy as np
import soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # weekly/voices.py
import voices  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(ROOT, "public", "run")
os.makedirs(RUN, exist_ok=True)
ep = json.load(open(sys.argv[1], encoding="utf-8"))
VOICE = sys.argv[2]
assert VOICE in voices.OK, "only the voices the owner OK'd (weekly/voices.py)"
SPEEDS = [float(s) for s in os.environ.get("SPEEDS", "1.08,1.03,1.13").split(",")]
WHISPER = os.environ.get("WHISPER_MODEL", os.path.expanduser("~/.local/share/whisper.cpp/models/ggml-base.bin"))
SR = 24000

NUMS = set("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen "
           "twenty thirty forty fifty sixty seventy eighty ninety hundred thousand and".split())
sys.path.insert(0, os.path.dirname(ROOT))   # weekly/common.py: close whisper spellings count (2026-12-15)
from common import name_heard


def norm(s):  # lower case, digits split from letters ("10nl" -> "10 nl")
    s = re.sub(r"(?<=\d)(?=[a-z])|(?<=[a-z])(?=\d)", " ", s.lower().replace("-", " "))
    return " " + re.sub(r"[^a-z0-9' ]", " ", s) + " "
def words(s):  # numbers left out: Whisper writes "13" for "thirteen"
    return [w for w in norm(s).split() if w not in NUMS and not w.isdigit()]

def heard(a):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.wav")
        sf.write(p, a, SR)
        r = subprocess.run(["whisper-cli", "-m", WHISPER, "-l", "en", "-np", "-nt", "-f", p], capture_output=True, text=True)
        return " ".join(r.stdout.split())

def vo_compress(a, peak_db=-1.0):
    """Same voice chain as the Market Watch reel: 3:1 compressor on a 10 ms RMS envelope, then a soft peak stage."""
    from numpy.lib.stride_tricks import sliding_window_view as win
    a = np.asarray(a, dtype=np.float64); a = a / (np.max(np.abs(a)) + 1e-9)
    w = max(1, int(0.01 * SR))
    rms = np.sqrt(np.convolve(a * a, np.ones(w) / w, mode="same") + 1e-12)
    ca, cr = np.exp(-1 / (0.005 * SR)), np.exp(-1 / (0.08 * SR))
    env = np.empty_like(rms); e = 0.0
    for i, v in enumerate(rms):
        e = ca * e + (1 - ca) * v if v > e else cr * e + (1 - cr) * v
        env[i] = e
    a = a * 10 ** (-np.maximum(0.0, 20 * np.log10(env) + 20) * (1 - 1 / 3) / 20)
    a /= np.max(np.abs(a)) + 1e-9
    h = max(1, int(0.0015 * SR)); ceil = 10 ** (-5 / 20)
    need = np.minimum(1.0, ceil / (np.abs(a) + 1e-9))
    mn = win(np.pad(need, h, mode="edge"), 2 * h + 1).min(axis=1)
    g = np.convolve(np.pad(mn, h, mode="edge"), np.ones(2 * h + 1) / (2 * h + 1), mode="valid")
    return (a * g / (np.max(np.abs(a * g)) + 1e-9) * 10 ** (peak_db / 20)).astype(np.float32)

def make(text, speed):
    a = voices.speak(text, VOICE, speed)
    nz = np.where(np.abs(a) > 0.01)[0]
    if len(nz):
        a = a[max(0, nz[0] - int(0.03 * SR)): nz[-1] + int(0.1 * SR)]
    y = vo_compress(a)
    fi, fo = int(0.012 * SR), int(0.04 * SR)
    y[:fi] *= np.linspace(0, 1, fi); y[-fo:] *= np.linspace(1, 0, fo)
    return y

out, missing = [], []
for i, l in enumerate(ep["voice"]):
    target = l.get("show", l["say"])
    need = l.get("need", [])
    best = None
    for sp in voices.takes(VOICE, SPEEDS):
        a = make(l["say"], sp)
        h = heard(a)
        score = difflib.SequenceMatcher(None, words(target), words(h)).ratio()
        if need:
            score += 1 if any(norm(n).strip() and f" {norm(n).strip()} " in norm(h) for n in need) or any(name_heard(n, h) for n in need) else 0
        score -= (3, 0.2, 0)[voices.numbers_ok(VOICE, l["say"], h)]   # new voices: a wrong number = never use this take
        if best is None or score > best[0] + 1e-6:
            best = (score, a, h, sp)
        if score >= (1.7 if need else 0.95):
            break
    score, a, h, sp = best
    f = f"run/vo-{i}.wav"
    sf.write(os.path.join(ROOT, "public", f), a, SR, subtype="PCM_16")
    dur = round(len(a) / SR, 3)
    out.append({"file": f, "scene": l["scene"], "dur": dur, "cue": l.get("cue"), "text": target, "voice": VOICE, "speed": sp})
    print(f"{i:2d} {l['scene']:6s} {dur:5.2f}s x{sp} match {score:.2f} | heard: {h}", flush=True)
    if score < 0:
        missing.append(f"number in line {i}"); print("   !! number not heard right", flush=True)
    elif need and score < 1:
        missing.append(need[0]); print(f"   !! name not heard: {need}", flush=True)

json.dump(out, open(os.path.join(RUN, "voice.json"), "w"), indent=1)
print(f"voice {VOICE} written: {sum(o['dur'] for o in out):.1f} s of speech")
# Too long is known here, before the long render (2026-12-22): Easton and Zoey talk slower, 46-51 s in the Yu-Gi-Oh! Top 10.
# Same timing as src/Root.tsx tl(); the reel stays 30-45 s (owner), so run.py goes straight to the next voice.
import math
total = 0
for k in ["intro"] + [f"r{r['rank']}" for r in ep["ranks"]] + ["recap"]:
    t, top3 = 4 if k == "intro" else 6, k in ("r1", "r2", "r3")
    for o in (o for o in out if o["scene"] == k):
        t += math.ceil(o["dur"] * 30) + 8
    total += max(90 if k == "intro" else 120 if k == "recap" else 84 if top3 else 66, t - 8 + (36 if k == "recap" else 12 if top3 else 6))
print(f"reel length with this voice: {total / 30:.1f} s", flush=True)
if total / 30 > 45:
    sys.exit("too long with this voice")
if missing:
    sys.exit("names not heard: " + ", ".join(missing))
