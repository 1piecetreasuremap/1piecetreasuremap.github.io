"""Easton and Zoey (Phonon 31M, free, local) for render.mjs, same job format as tts_kokoro.py.
stdin: JSON list of {"text", "file"}; args: <voice>. Writes 16-bit mono WAVs.
Whisper (free, local) listens to every take: only a take where every number (dates, percents, prices) and the game name come
out right is used, the closest one to the script first. A line with no good take = exit 1, and render.mjs uses a Kokoro voice."""
import difflib, json, os, re, sys
import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "weekly"))
import voices  # noqa: E402
from vo_chain import finish  # noqa: E402

voice, sr = sys.argv[1], voices.SR
assert voice in voices.PHONON
WORDS = re.compile(r"\b(" + "|".join(re.escape(w) for w in voices.SAY) + r")\b", re.I)
# days in words (every other take in digits: "twenty-ninth" is heard "20th"): Zoey's "December 22" sounded like "26th" (2026-12-22)
DAYS = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth "
        "seventeenth eighteenth nineteenth twentieth").split()
DAYS += ["twenty-" + d for d in DAYS[:9]] + ["thirtieth", "thirty-first"]
MONTH = re.compile(r"\b(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2})\b")
TAKES = 9
ONES = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}
ONES["first"] = "1"


def flat(s):
    s = re.sub(r"(?<=\d),(?=\d)", "", s.lower().replace("yoo-ghee-oh", "yu-gi-oh"))
    return re.sub(r"\b[a-z]+\b", lambda m: ONES.get(m.group(0), m.group(0)), s)


def numbers(s):
    return [int(n) for n in re.findall(r"\d+", flat(s))]


def listen(a):
    x = np.interp(np.arange(0, len(a), sr / 16000), np.arange(len(a)), a).astype(np.float32)
    x = np.concatenate([x, np.zeros(16000, dtype=np.float32)])   # whisper wants at least a second
    return " ".join(s.text.strip() for s in ear.transcribe(x, language="en"))


from pywhispercpp.model import Model  # noqa: E402
ear = Model(os.environ.get("WHISPER_MODEL", "base"), print_progress=False, print_realtime=False, redirect_whispercpp_logs_to=None)
for n, job in enumerate(json.load(sys.stdin)):
    text = WORDS.sub(lambda m: voices.SAY[m.group(1).lower()], job["text"])
    in_words = MONTH.sub(lambda m: m.group(1) + " " + DAYS[int(m.group(2)) - 1], text)
    best = None
    for k in range(TAKES):
        a = finish(voices.speak(text if k % 2 else in_words, voice, 1 + k / 100), sr)
        h = listen(a)
        if numbers(h) != numbers(job["text"]) or ("Yoo-ghee-oh" in job["text"] and not re.search(r"yu.?gi.?oh?\b", h.lower())):
            continue
        score = difflib.SequenceMatcher(None, re.sub(r"[^a-z]+", " ", flat(job["text"])), re.sub(r"[^a-z]+", " ", flat(h))).ratio()
        if best is None or score > best[0]:
            best = (score, a, h, k)
        if score > 0.9:
            break
    if best is None:
        sys.exit(f"line {n}: no take with every number and name right: {job['text']}")
    print(f"{n} take {best[3]} match {best[0]:.2f} | {best[2]}", flush=True)
    sf.write(job["file"], best[1], sr, subtype="PCM_16")
