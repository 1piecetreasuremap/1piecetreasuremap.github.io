"""Sample of approved idea 912311 (2026-12-31): "Gold card ASMR". 16 quiet seconds, no voice: the gold Gol.D.Roger catching the
light, a rewind to the pack it comes from, then the card again.

    python3 ideas/samples/912311.py <out.mp4>      (run from weekly/ by weekly/idea_sample.py on GitHub)

Facts checked 2026-12-31 on Bandai's official card list: picture OP09-118_p2 (manga art on gold), SEC, "Obtained: -EMPERORS IN THE
NEW WORLD- [OP-09]". Card and pack pictures: TCGplayer. The card's picture must match Bandai's own picture of the gold version (_p2)
and be clearly further from every other version, else the script stops. All sounds are made here (no music, no voice)."""
import importlib.util
import json
import os
import re
import shutil
import sys

WEEKLY = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IDEAS = os.path.join(WEEKLY, "ideas")
sys.path.insert(0, WEEKLY)
_spec = importlib.util.spec_from_file_location("series_common", os.path.join(IDEAS, "series", "common.py"))
series = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(series)

STEM, NUMBER, GOLD = "idea-912311-gold-card", "OP09-118", "_p2"
SET_NAME = "Emperors in the New World"
PUB, dl = series.PUB, series.dl
SECONDS, PACK_AT, BACK_AT = 16.0, 165 / 30, 315 / 30   # the same moments as src/Asmr.tsx


def tcg(path):
    import time
    import urllib.request
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request("https://tcgcsv.com/tcgplayer/68" + path, headers=series.UA), timeout=60) as r:
                return json.loads(r.read())["results"]
        except Exception:
            if i == 2:
                raise
            time.sleep(4)


def pictures():
    import card_check
    from PIL import Image
    d = os.path.join(PUB, "cards", "op")
    os.makedirs(d, exist_ok=True)
    refs = {s: card_check.fingerprint(Image.open(dl(f"https://en.onepiece-cardgame.com/images/cardlist/card/{NUMBER}{s}.png",
                                                   os.path.join(d, f"{NUMBER}{s or '_p0'}-bandai.png")))) for s in ("", "_p1", "_p2", "_p3")}
    group = next(g for g in tcg("/groups") if SET_NAME.lower() in g["name"].lower() and "pre-release" not in g["name"].lower())
    products = tcg(f"/{group['groupId']}/products")
    best = []
    for p in products:
        if not any(e["name"] == "Number" and e["value"].strip() == NUMBER for e in p.get("extendedData", [])):
            continue
        f = dl(f"https://tcgplayer-cdn.tcgplayer.com/product/{p['productId']}_in_1000x1000.jpg", os.path.join(d, f"{NUMBER}-{p['productId']}.jpg"))
        mine = card_check.fingerprint(Image.open(f))
        far = {s: card_check.distance(mine, r) for s, r in refs.items()}
        print(p["productId"], p["name"], far)
        if far[GOLD] <= card_check.LIMIT and far[GOLD] == min(far.values()):
            best.append((far[GOLD], f, p["name"]))
    if not best:
        sys.exit("no picture that is surely the gold card")
    card = min(best)[1]
    packs = [p for p in products if re.search(r"booster pack\b", p["name"], re.I) and not re.search(r"case|box|sleeved|bundle|set of|blister", p["name"], re.I)]
    if not packs:
        sys.exit("no picture of the pack")
    print("pack:", packs[0]["name"])
    pd = os.path.join(PUB, "packs")
    os.makedirs(pd, exist_ok=True)
    pack = dl(f"https://tcgplayer-cdn.tcgplayer.com/product/{packs[0]['productId']}_in_1000x1000.jpg", os.path.join(pd, f"pack-{packs[0]['productId']}.jpg"))
    im = Image.open(card)
    return "cards/op/" + os.path.basename(card), round(im.width / im.height, 3), "packs/" + os.path.basename(pack)


def sound():
    """Quiet close-up sounds only: soft air, light passing over foil, fingers on a pack, the wrapper opening, a card sliding."""
    import numpy as np
    import soundfile as sf
    sr = 44100
    rng = np.random.default_rng(11)
    out = np.zeros((int(sr * SECONDS), 2))

    def band(n, lo, hi):
        z = np.fft.rfft(rng.standard_normal(n))
        fr = np.fft.rfftfreq(n, 1 / sr)
        z *= np.exp(-np.maximum(0, lo - fr) / (lo * .25)) * np.exp(-np.maximum(0, fr - hi) / (hi * .25))
        y = np.fft.irfft(z, n)
        return y / np.max(np.abs(y))

    def put(at, sig, vol, pan=0.5):
        s = int(at * sr)
        sig = sig[:max(0, len(out) - s)]
        out[s:s + len(sig), 0] += sig * vol * (1 - pan) * 2
        out[s:s + len(sig), 1] += sig * vol * pan * 2

    put(0, band(len(out), 120, 700), 0.05)
    for start in [t for t in np.arange(0.35, SECONDS - 1.6, 2.5) if not PACK_AT - .4 < t < BACK_AT]:   # light over foil: tiny ticks in a soft sweep
        n = int(1.5 * sr)
        put(start, band(n, 5000, 11000) * np.sin(np.pi * np.linspace(0, 1, n)) ** 2, 0.10)
        for t in np.sort(rng.uniform(0.1, 1.4, 26)):
            k = int(0.012 * sr)
            put(start + t, band(k, 4000, 12000) * np.exp(-np.linspace(0, 7, k)), rng.uniform(.05, .16), rng.uniform(.2, .8))
    n = int(0.45 * sr)
    put(PACK_AT - 0.35, band(n, 700, 4000) * np.linspace(0, 1, n) ** 2 * np.linspace(1, 0, n) ** .3, 0.35)      # rewind
    for t in np.sort(np.concatenate([rng.uniform(PACK_AT + .3, BACK_AT - 1.3, 80), rng.uniform(BACK_AT - 1.2, BACK_AT - .2, 130)])):   # wrapper
        k = int(rng.uniform(.006, .035) * sr)
        put(t, band(k, 1500, 9000) * np.exp(-np.linspace(0, 6, k)), rng.uniform(.10, .42), rng.uniform(.25, .75))
    n = int(1.0 * sr)
    put(BACK_AT - 1.15, band(n, 2200, 9000) * np.linspace(0, 1, n) ** 1.5 * np.minimum(1, np.linspace(12, 0, n)), 0.32)   # the tear
    n = int(0.55 * sr)
    put(BACK_AT - .05, band(n, 900, 5000) * np.sin(np.pi * np.linspace(0, 1, n)) ** 1.5, 0.35)                     # card slides out
    n = int(.03 * sr)
    put(BACK_AT + 1.0, band(n, 300, 3500) * np.exp(-np.linspace(0, 7, n)), 0.5)                                  # snap as it lands
    e = int(.4 * sr)
    out[-e:] *= np.linspace(1, 0, e)[:, None]
    os.makedirs(os.path.join(PUB, "asmr"), exist_ok=True)
    sf.write(os.path.join(PUB, "asmr", "gold.wav"), (out / np.max(np.abs(out)) * .7).astype("float32"), sr)
    return "asmr/gold.wav"


def episode(today):
    img, aspect, pack = pictures()
    return {"comp": "Asmr", "silent": True, "chip": "ONE PIECE TCG", "tag": "OP-09", "source": "Card list: Bandai · Pictures: TCGplayer",
            "hook": {"card": {"img": img, "name": "Gol.D.Roger", "aspect": aspect}}, "bg": img, "card3d_px": 900,
            "pack": {"pic": pack, "name": SET_NAME.upper(), "code": "Booster pack · OP-09"},
            "name": "GOL.D.ROGER", "sub": "OP09-118 · Secret Rare · gold manga art", "end": "From OP-09, Emperors in the New World",
            "sound": sound(), "scenes": [], "voice": [], "sfx": {},
            "export": {"series": "Gold Card ASMR", "date": today.isoformat(), "title": "Gol.D.Roger in Gold", "stem": STEM}}, TEXT


TEXT = """YouTube title: Gold Gol.D.Roger ASMR | One Piece Card Game OP-09

The King of the Pirates, all in gold ✨

Gol.D.Roger (OP09-118), Secret Rare with manga panels behind him, from Emperors in the New World (OP-09). Sixteen quiet seconds of light on gold.

#onepiecetcg #onepiececardgame #goldroger #asmr #optcg
"""


def main(out):
    import run
    from pathlib import Path
    os.environ.setdefault("CARD3D_BUDGET", "1500")
    ep = series.save(*episode(run.now_ny().date()))
    mp4 = os.path.join(IDEAS, "out", STEM + ".mp4")
    ok, _, _ = run.render_and_check(IDEAS, ep, mp4, "am_michael", ["check.py", ep, mp4])
    if not ok:
        sys.exit("the reel did not pass the checks")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mp4, out)
    print(json.dumps({"ok": True, "voiced": False}))


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
