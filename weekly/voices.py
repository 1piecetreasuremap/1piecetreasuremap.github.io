"""The reel voices the owner OK'd by ear, one place for every weekly reel series.
Kokoro: af_heart, af_bella, am_puck, am_michael (2026-12-13). Phonon 31M: Easton, Zoey (2026-12-22: "Use both").
Both are free and run locally / on GitHub. Phonon has no phoneme markup, so [Luffy](/lˈufi/) is respelled from SAY below
(a marked word that is not in SAY is said as written; whisper still has to hear every needed name).
"""
import re
import numpy as np

KOKORO = ("af_heart", "af_bella", "am_puck", "am_michael")
PHONON = ("Easton", "Zoey")
OK = KOKORO + PHONON
SR = 24000
SAY = {"luffy": "Loofy", "enel": "Ennel", "imu": "Eemoo", "xebec": "Zebbeck", "levia": "Leh-vee-uh", "holo": "ho-lo", "holos": "ho-lows",
       "yu-gi-oh": "Yoo-ghee-oh", "daedalus": "Dedalus"}
_m = {}


def plain(text):
    return re.sub(r"\[([^\]]+)\]\(/[^)]*/\)", lambda m: SAY.get(m.group(1).lower(), m.group(1)), text).replace("Yoo-ghee-oh!", "Yoo-ghee-oh.")  # with "!" Easton says U-G-O (2026-12-22)


def takes(voice, speeds):
    """Kokoro: one take per speed. Phonon has no speed and is very fast: three different takes per speed."""
    return list(speeds) if voice in KOKORO else [round(s + k / 1000, 3) for k in range(3) for s in speeds]


def speak(text, voice, speed):
    """Raw speech, float32 at 24 kHz."""
    if voice in KOKORO:
        if voice not in _m:
            from kokoro import KPipeline
            _m[voice] = KPipeline(lang_code=voice[0], repo_id="hexgrad/Kokoro-82M")
        return np.concatenate([r.audio.cpu().numpy() for r in _m[voice](text, voice=voice, speed=speed) if r.audio is not None])
    assert voice in PHONON, "only the voices the owner OK'd"
    if "phonon" not in _m:
        import ptts
        _m["phonon"] = ptts.TTS("hf://gradium/phonon-31m-en", lang="en", quant="q8")
        assert _m["phonon"].sample_rate == SR
    return np.asarray(_m["phonon"].synth(plain(text), voice=voice, seed=int(round(speed * 1000))), dtype=np.float32).ravel()
