"""The reel voices the owner OK'd by ear, one place for every weekly reel series.
Kokoro: af_heart, af_bella, am_puck, am_michael (2026-12-13). Phonon 31M: Easton, Zoey (2026-12-22: "Use both").
Both are free and run locally / on GitHub. Phonon has no phoneme markup, so [Luffy](/lˈufi/) is respelled from SAY below
(a marked word that is not in SAY is said as written; whisper still has to hear every needed name).
"""
import re, time
import numpy as np

KOKORO = ("af_heart", "af_bella", "am_puck", "am_michael")
PHONON = ("Easton", "Zoey")
OK = KOKORO + PHONON
SR = 24000
SAY = {"luffy": "Loofy", "enel": "Ennel", "imu": "Eemoo", "xebec": "Zebbeck", "levia": "Leh-vee-uh", "holo": "ho-lo", "holos": "ho-lows",
       "yu-gi-oh": "Yoo-ghee-oh", "daedalus": "Dedalus",
       "angelechy": "Angeleekee", "trirealm": "Try-realm"}   # owner, 2026-12-22: an-jeh-LEE-kee, try-realm rift
# plain words Easton and Zoey say wrong ("Scabagot"), heard right 8 of 8 like this (2026-12-22)
FIX = {"scapegoat": "Scape-goat", "rai-geki": "Rai-gecki", "raigeki": "Rai-gecki"}
_m = {}


def plain(text):
    return re.sub(r"\[([^\]]+)\]\(/[^)]*/\)", lambda m: SAY.get(m.group(1).lower(), m.group(1)), text)


# "Yu-Gi-Oh!" mid-sentence came out "U-G-O" (2026-12-22, 12 lines x 6 voices tested): this sound code is right 47 of 48 times in Kokoro;
# Easton and Zoey try three spellings in turn, and numbers_ok() refuses a take without the name.
GAME = "Yoo-ghee-oh"
GAME_KOKORO = "[Yu-Gi-Oh](/jˈuɡi ˈO/)"
GAME_PHONON = (GAME, "Yugi-oh", '"Yoo-ghee-oh"')


def takes(voice, speeds):
    """Kokoro: one take per speed. Phonon has no speed and is very fast: three different takes per speed."""
    if voice in KOKORO:   # a line that is not heard right gets a second round (with the other spelling of the game name)
        return list(speeds) + [round(s + 0.005, 3) for s in speeds]
    return [round(s + k / 1000, 3) for k in range(3) for s in speeds]


def speak(text, voice, speed):
    """Raw speech, float32 at 24 kHz."""
    if voice in KOKORO:
        if voice not in _m:
            from kokoro import KPipeline
            _m[voice] = KPipeline(lang_code=voice[0], repo_id="hexgrad/Kokoro-82M")
        if round(speed * 1000) % 10 != 5:
            text = text.replace(GAME, GAME_KOKORO)
        return np.concatenate([r.audio.cpu().numpy() for r in _m[voice](text, voice=voice, speed=speed) if r.audio is not None])
    assert voice in PHONON, "only the voices the owner OK'd"
    if "phonon" not in _m:
        import ptts
        for wait in (3, 8, 20, 0):   # the model files are checked online at every start: a hiccup gets another try
            try:
                _m["phonon"] = ptts.TTS("hf://gradium/phonon-31m-en", lang="en", quant="q8")
                break
            except Exception:
                if not wait:
                    raise
                time.sleep(wait)
        assert _m["phonon"].sample_rate == SR
    seed, text = int(round(speed * 1000)), plain(text).replace(GAME + "!", "\0")   # at the start of a line: a full stop, not "!"
    text = re.sub(r"\b(" + "|".join(FIX) + r")\b", lambda m: FIX[m.group(1).lower()], text, flags=re.I)
    text = text.replace(GAME, GAME_PHONON[seed % 3]).replace("\0", GAME + ".")
    return np.asarray(_m["phonon"].synth(text, voice=voice, seed=seed), dtype=np.float32).ravel()


_ONE = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                   "seventeen eighteen nineteen".split())}
_TEN = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_ORD = {"first": "one", "second": "two", "third": "three", "fifth": "five", "eighth": "eight", "ninth": "nine", "twelfth": "twelve",
        "twentieth": "twenty", "thirtieth": "thirty", **{w + "th": w for w in _ONE if w not in ("one", "two", "three", "five", "eight", "nine", "twelve")}}
_ORD.update({w + "s": w for w in _ONE if w != "one"})          # "top eights" = "top 8s"
_SOUND = {"for": "four", "to": "two", "too": "two", "free": "three", "won": "one", "ate": "eight"}   # whisper's spelling of the same sound


def digits(s, by_sound=False):
    """Every number in a text, words or digits, as one run of digits: "twenty-six hundred" = "2,600" = 2600, "four fifty-four" = "$4.54"."""
    s = re.sub(r"(?<=\d),(?=\d{3})", "", plain(s).lower())
    # "three oh seven" = "$3.07" = "307": the oh was dropped, so good takes were refused (2026-12-22). Only between two numbers: never the Oh in Yu-Gi-Oh
    s = re.sub(r"(?<=\d\.)0(?=[1-9]\b)", "0 ", s)
    s = re.sub(r"\b(%s|\d+)([\s-]+)oh?(?=[\s-]+(?:%s|[1-9])\b)" % ("|".join([*_ONE, *_TEN]), "|".join(w for w in _ONE if 0 < _ONE[w] < 10)), r"\1\2zero", s)
    out, cur, last, base = [], None, "", 0
    for t in re.findall(r"\d+|[a-z]+", s):
        t = _ORD.get(t, t)
        t = _SOUND.get(t, t) if by_sound else t
        if t in _ONE and last == "ten" and 0 < _ONE[t] < 10:
            cur, last = cur + _ONE[t], "one"
        elif t == "thousand" and cur is not None:
            base, cur, last = cur * 1000, 0, "big"
        elif t == "hundred":
            cur, last = (cur or 1) * 100, "big"
        elif last == "big" and (t in _ONE or t in _TEN):
            cur, last = cur + _ONE.get(t, _TEN.get(t, 0)), "ten" if t in _TEN else "one"
        elif t == "and" and last == "big":
            continue
        else:
            if cur is not None:
                out.append(base + cur)
            base = 0
            cur, last = (int(t), "one") if t.isdigit() else (_ONE[t], "one") if t in _ONE else (_TEN[t], "ten") if t in _TEN else \
                (None, "")
    return "".join(map(str, out + ([base + cur] if cur is not None else [])))


def numbers_ok(voice, said, heard):
    """The new voices only: every number and the game name must be heard as written, or the take is refused (owner, 2026-12-22: "make sure that it is
    working perfectly"). No good take = the whole reel is made again with an old voice, never two voices in one reel.
    2 = right, 1 = right by sound ("for" written for "four"), 0 = wrong."""
    game = GAME not in said or re.search(r"\byu.?gi.?oh?\b", heard.lower())
    if voice in KOKORO:
        return 2 if game else 1   # another take is tried first, but the reel is never left silent for it
    if not game:
        return 0
    if digits(said) == digits(heard):
        return 2
    return 1 if digits(said, True) == digits(heard, True) else 0
