"""Builds the sound for the deck-list reel into public/run/: sound effects made
from scratch (royalty-free by construction), plus faint room tone and the cash-counter sounds for price counts.
No music bed (user rule 2026-12-04): music is picked in the apps when posting.

    python3 make_audio.py [seconds]
"""
import math, os, sys
import numpy as np
import soundfile as sf

ROOT = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(ROOT, "public", "run")
os.makedirs(RUN, exist_ok=True)
SR = 44100
LENGTH = float(sys.argv[1]) if len(sys.argv) > 1 else 34.0
rng = np.random.default_rng(7)


# ---------- sound effects ----------
def write(name, sig):
    sig = sig / (np.max(np.abs(sig)) + 1e-9) * 0.9
    fo = int(0.01 * SR); sig[-fo:] *= np.linspace(1, 0, fo)
    sf.write(os.path.join(RUN, name), sig.astype(np.float32), SR)

x = np.arange(int(SR * 0.09)) / SR  # pop: chips and labels
write("pop.wav", np.sin(2 * np.pi * (500 + 900 * x / x[-1]) * x) * np.exp(-x * 40))
x = np.arange(int(SR * 0.45)) / SR  # whoosh: scene changes
z = rng.standard_normal(len(x)); lp = np.zeros_like(z); acc = 0.0
for i in range(len(z)):
    c = 0.02 + 0.25 * math.sin(math.pi * i / len(z)); acc += c * (z[i] - acc); lp[i] = acc
write("whoosh.wav", lp * np.sin(np.pi * (x / x[-1]) ** 0.7) ** 2)
x = np.arange(int(SR * 0.9)) / SR  # hit: slams
boom = np.sin(2 * np.pi * np.cumsum(45 + 140 * np.exp(-x * 16)) / SR) * np.exp(-x * 5)
shimmer = sum(np.sin(2 * np.pi * f * x) for f in (1760, 2217, 2637, 3520)) * np.exp(-x * 4) * 0.12
write("hit.wav", boom + shimmer + rng.standard_normal(len(x)) * np.exp(-x * 50) * 0.4)
x = np.arange(int(SR * 0.35)) / SR  # stamp: a dry thud
write("stamp.wav", np.sin(2 * np.pi * np.cumsum(70 + 160 * np.exp(-x * 40)) / SR) * np.exp(-x * 14)
      + rng.standard_normal(len(x)) * np.exp(-x * 80) * 0.6)
x = np.arange(int(SR * 0.5)) / SR  # buzz: "locked"
write("buzz.wav", np.sign(np.sin(2 * np.pi * 110 * x)) * 0.5 * np.minimum(1, x / 0.01) * np.exp(-x * 3)
      + np.sin(2 * np.pi * 116 * x) * 0.4 * np.exp(-x * 3))
x = np.arange(int(SR * 0.6)) / SR  # ding: "ok"
write("ding.wav", (np.sin(2 * np.pi * 1318.5 * x) + 0.5 * np.sin(2 * np.pi * 1975.5 * x)) * np.exp(-x * 6))
# cash counter (price counts): a bill counter riffling notes (paper flicks that speed up over a soft motor hum),
# then a cash-register ka-ching when the number lands. Lasts the on-screen count (28 frames), plus the ring-out.
COUNT_SEC = 28 / 30
def cash(tier):
    p = {"small": dict(rate0=14, rate1=24, ring=0.45, bell=1760, gain=0.6, bells=1),
         "mid": dict(rate0=16, rate1=30, ring=0.8, bell=2093, gain=0.8, bells=1),
         "big": dict(rate0=18, rate1=38, ring=1.3, bell=2637, gain=1.0, bells=2)}[tier]
    out = np.zeros(int(SR * (COUNT_SEC + p["ring"] + 0.15)))
    def add(at, sig):
        s = int(at * SR); e = min(len(out), s + len(sig)); out[s:e] += sig[: e - s]
    x = np.arange(int(SR * COUNT_SEC)) / SR  # motor: low hum that spins up, fades at the end
    hum = (np.sin(2 * np.pi * 96 * x) + 0.5 * np.sin(2 * np.pi * 192 * x) + 0.25 * np.sin(2 * np.pi * 288 * x))
    add(0, hum * np.minimum(1, x / 0.08) * np.minimum(1, (COUNT_SEC - x) / 0.06) * 0.05)
    t = 0.0
    while t < COUNT_SEC - 0.02:  # paper flicks: crisp band-limited noise snaps
        prog = t / COUNT_SEC
        L = int(SR * 0.028); y = np.arange(L) / SR
        z = rng.standard_normal(L); z = z - np.convolve(z, np.ones(5) / 5, mode="same")
        snap = z * np.exp(-y * 160) * (0.55 + 0.45 * prog) * (0.8 + 0.4 * rng.random())
        snap += np.sin(2 * np.pi * 1300 * y) * np.exp(-y * 300) * 0.25
        add(t, snap * 0.5)
        t += 1 / (p["rate0"] + (p["rate1"] - p["rate0"]) * prog) * (0.85 + 0.3 * rng.random())
    def bell(at, base, ring):
        y = np.arange(int(SR * ring)) / SR
        s = sum(a * np.sin(2 * np.pi * base * r * y) for r, a in [(1, 1), (2.76, 0.45), (5.4, 0.25), (8.93, 0.12)])
        add(at, s * np.exp(-y * (4.5 / ring)) * 0.4)
    y = np.arange(int(SR * 0.12)) / SR  # drawer clunk under the bell
    add(COUNT_SEC, np.sin(2 * np.pi * np.cumsum(90 + 120 * np.exp(-y * 40)) / SR) * np.exp(-y * 30) * 0.5
        + rng.standard_normal(len(y)) * np.exp(-y * 90) * 0.25)
    bell(COUNT_SEC + 0.01, p["bell"], p["ring"])
    if p["bells"] > 1:
        bell(COUNT_SEC + 0.1, p["bell"] * 1.19, p["ring"] - 0.1)
    out = out / (np.max(np.abs(out)) + 1e-9) * 0.9 * p["gain"]
    fo = int(0.02 * SR); out[-fo:] *= np.linspace(1, 0, fo)
    sf.write(os.path.join(RUN, f"cash-{tier}.wav"), out.astype(np.float32), SR)
for tier in ("small", "mid", "big"):
    cash(tier)
# room tone: faint soft noise (about -62 dB) under the whole reel, so pauses sound like a quiet room
z = rng.standard_normal(int(SR * (LENGTH + 1)))
for _ in range(3):
    z = np.convolve(z, np.ones(6) / 6, mode="same")
z = z / (np.sqrt(np.mean(z ** 2)) + 1e-9) * 10 ** (-62 / 20)
sf.write(os.path.join(RUN, "room.wav"), z.astype(np.float32), SR)
print("sfx + room written to", RUN)
