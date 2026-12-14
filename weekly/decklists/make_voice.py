"""Voices a Deck List episode with Kokoro (free, local; only the owner's 4 OK'd voices: af_heart, af_bella, am_puck,
am_michael) into public/run/, and writes public/run/voice.json (each line's length) for the render.
(Weekly GitHub build, 2026-12-14; replaces the Chatterbox voice of the Mac version: owner 2026-12-13/14 rotates the
4 Kokoro voices on every voiced reel.)

    python3 make_voice.py episodes/<episode>.json <voice>
Each line gets a few takes (Kokoro is deterministic, so a take = another speed). Whisper listens to every take and
keeps the best match. A line with "need" (card or deck names) must have those names heard; if not, its "alts"
(other spellings of the same line, e.g. respellings from weekly/names.json) are tried. If a name is still not heard,
the script exits 3: the caller then renders the reel text-only (voice is optional), never with a wrong name.
Env: SPEEDS (default 1.05,1.0,1.1), WHISPER_MODEL, WHISPER_BIN.
"""
import difflib, json, os, sys, tempfile
import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from common import name_heard, norm, whisper  # noqa: E402
from kokoro import KPipeline  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(ROOT, "public", "run")
os.makedirs(RUN, exist_ok=True)
ep = json.load(open(sys.argv[1], encoding="utf-8"))
VOICE = sys.argv[2]
assert VOICE in ("af_heart", "af_bella", "am_puck", "am_michael"), "only the owner's 4 OK'd voices"
SPEEDS = [float(s) for s in os.environ.get("SPEEDS", "1.05,1.0,1.1").split(",")]
SR = 24000
pipe = KPipeline(lang_code=VOICE[0], repo_id="hexgrad/Kokoro-82M")
NUMS = set("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen "
           "twenty thirty forty fifty sixty seventy eighty ninety hundred thousand and".split())


def words(s):  # numbers left out: whisper writes "13" for "thirteen"
    return [x for x in norm(s).split() if x not in NUMS and not x.isdigit()]


def heard(a):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.wav")
        sf.write(p, a, SR)
        return whisper(p)


def vo_compress(a, peak_db=-1.0):
    """Same voice chain as the Market Watch / Top Decks reels: 3:1 compressor, then a soft peak stage."""
    from numpy.lib.stride_tricks import sliding_window_view as win
    a = np.asarray(a, dtype=np.float64); a = a / (np.max(np.abs(a)) + 1e-9)
    wn = max(1, int(0.01 * SR))
    rms = np.sqrt(np.convolve(a * a, np.ones(wn) / wn, mode="same") + 1e-12)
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
    a = np.concatenate([r.audio.cpu().numpy() for r in pipe(text, voice=VOICE, speed=speed) if r.audio is not None])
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
    need = l.get("need", [])          # [[name, [accepted whisper spellings]], ...]
    best = None
    for say in [l["say"]] + l.get("alts", []):
        for sp in SPEEDS:
            a = make(say, sp)
            h = heard(a)
            score = difflib.SequenceMatcher(None, words(target), words(h)).ratio()
            names_ok = all(name_heard(n, h, al) for n, al in need)
            key = (names_ok, score)
            if best is None or key > best[0]:
                best = (key, a, h, sp, say)
            if names_ok and score >= 0.9:
                break
        if best[0][0] and best[0][1] >= 0.75:
            break
    (names_ok, score), a, h, sp, say = best
    f = f"run/vo-{i}.wav"
    sf.write(os.path.join(ROOT, "public", f), a, SR, subtype="PCM_16")
    dur = round(len(a) / SR, 3)
    out.append({"file": f, "scene": l["scene"], "dur": dur, "cue": l.get("cue"), "at": l.get("at", "start"), "lead": l.get("lead", 0),
                "text": target, "say": say, "voice": VOICE, "speed": sp})
    print(f"{i:2d} {l['scene']:7s} {dur:5.2f}s x{sp} match {score:.2f} names {'ok' if names_ok else 'NOT HEARD'} | heard: {h}", flush=True)
    if not names_ok:
        missing += [n for n, al in need if not name_heard(n, h, al)]

json.dump(out, open(os.path.join(RUN, "voice.json"), "w"), indent=1, ensure_ascii=False)
print(f"voice {VOICE} written: {sum(o['dur'] for o in out):.1f} s of speech")
if missing:
    print("names not heard: " + ", ".join(missing))
    sys.exit(3)
