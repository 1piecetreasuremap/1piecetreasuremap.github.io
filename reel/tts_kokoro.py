"""Kokoro TTS (free, local, Apache-2.0) for render.mjs.
stdin: JSON list of {"text", "file"}; args: <model dir> <voice> <speed>. Writes 16-bit mono WAVs."""
import json, os, sys
import soundfile as sf
from kokoro_onnx import Kokoro
from vo_chain import finish

model_dir, voice, speed = sys.argv[1], sys.argv[2], float(sys.argv[3])
k = Kokoro(os.path.join(model_dir, "kokoro-v1.0.onnx"), os.path.join(model_dir, "voices-v1.0.bin"))
for job in json.load(sys.stdin):
    a, sr = k.create(job["text"], voice=voice, speed=speed, lang="en-us")
    sf.write(job["file"], finish(a, sr), sr, subtype="PCM_16")
