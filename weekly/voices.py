"""The reel voices the owner OK'd by ear, one place for every weekly reel series.
Kokoro only: af_heart, af_bella, am_puck, am_michael (2026-12-13). Free, runs locally / on GitHub.
"""
import re
import numpy as np

KOKORO = ("af_heart", "af_bella", "am_puck", "am_michael")
OK = KOKORO
SR = 24000
_m = {}

# "Yu-Gi-Oh!" mid-sentence came out "U-G-O" (2026-12-22, 12 lines tested): this sound code is right 47 of 48 times.
GAME = "Yoo-ghee-oh"
GAME_KOKORO = "[Yu-Gi-Oh](/jˈuɡi ˈO/)"


def takes(voice, speeds):
    """One take per speed; a line that is not heard right gets a second round (with the other spelling of the game name)."""
    return list(speeds) + [round(s + 0.005, 3) for s in speeds]


def speak(text, voice, speed):
    """Raw speech, float32 at 24 kHz."""
    assert voice in KOKORO, "only the voices the owner OK'd"
    if voice not in _m:
        from kokoro import KPipeline
        _m[voice] = KPipeline(lang_code=voice[0], repo_id="hexgrad/Kokoro-82M")
    if round(speed * 1000) % 10 != 5:
        text = text.replace(GAME, GAME_KOKORO)
    return np.concatenate([r.audio.cpu().numpy() for r in _m[voice](text, voice=voice, speed=speed) if r.audio is not None])


def numbers_ok(voice, said, heard):
    """2 = the game name is heard right (or not in the line), 1 = not: another take is tried first, but the reel is never left silent for it."""
    return 2 if GAME not in said or re.search(r"\byu.?gi.?oh?\b", heard.lower()) else 1
