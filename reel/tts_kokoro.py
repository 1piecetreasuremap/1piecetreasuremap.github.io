"""Kokoro TTS (free, local, Apache-2.0) for render.mjs.
stdin: JSON list of {"text", "file"}; args: <model dir> <voice> <speed>. Writes 16-bit mono WAVs."""
import json, os, sys
import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

def vo_compress(a, sr, peak_db=-1.0):
    """Voice chain, like a mixer would put on a VO track: a 3:1 level compressor evens out syllables,
    then a lookahead peak stage shaves Kokoro's plosive spikes. The voice sits forward and the
    final -14 LUFS / -1 dBTP pass barely has to limit it."""
    from numpy.lib.stride_tricks import sliding_window_view as win
    a = np.asarray(a, dtype=np.float64)
    a = a / (np.max(np.abs(a)) + 1e-9)
    # 1) level compressor on a 10 ms RMS envelope: threshold -20 dB, 3:1, ~5 ms attack / 80 ms release
    w = max(1, int(0.01 * sr))
    rms = np.sqrt(np.convolve(a * a, np.ones(w) / w, mode="same") + 1e-12)
    ca, cr = np.exp(-1 / (0.005 * sr)), np.exp(-1 / (0.08 * sr))
    env = np.empty_like(rms); e = 0.0
    for i, v in enumerate(rms):
        e = ca * e + (1 - ca) * v if v > e else cr * e + (1 - cr) * v
        env[i] = e
    a = a * 10 ** (-np.maximum(0.0, 20 * np.log10(env) + 20) * (1 - 1 / 3) / 20)
    a /= np.max(np.abs(a)) + 1e-9
    # 2) peak stage: 1.5 ms lookahead, ceiling 5 dB under the peak, smoothed so it never clicks
    h = max(1, int(0.0015 * sr)); ceil = 10 ** (-5 / 20)
    need = np.minimum(1.0, ceil / (np.abs(a) + 1e-9))
    mn = win(np.pad(need, h, mode="edge"), 2 * h + 1).min(axis=1)
    g = np.convolve(np.pad(mn, h, mode="edge"), np.ones(2 * h + 1) / (2 * h + 1), mode="valid")
    a = a * g
    return (a / (np.max(np.abs(a)) + 1e-9) * 10 ** (peak_db / 20)).astype(np.float32)


model_dir, voice, speed = sys.argv[1], sys.argv[2], float(sys.argv[3])
k = Kokoro(os.path.join(model_dir, "kokoro-v1.0.onnx"), os.path.join(model_dir, "voices-v1.0.bin"))
for job in json.load(sys.stdin):
    a, sr = k.create(job["text"], voice=voice, speed=speed, lang="en-us")
    nz = np.where(np.abs(a) > 0.01)[0]  # trim silence so captions line up with the words
    if len(nz):
        a = a[max(0, nz[0] - int(0.03 * sr)): nz[-1] + int(0.1 * sr)]
    y = vo_compress(a, sr)
    fi, fo = int(0.012 * sr), int(0.04 * sr)  # soft edges, so no clip starts or stops with a click
    y[:fi] *= np.linspace(0, 1, fi); y[-fo:] *= np.linspace(1, 0, fo)
    sf.write(job["file"], y, sr, subtype="PCM_16")
