"""The reel checker (owner, 2026-12-22: "Build it"): looks at the finished video itself, before it posts and again on the live
copy after. Free, runs on GitHub, no Claude. Only CLEAR faults count, never taste:
  broken video, no sound, black or frozen screen, wrong price, wrong or missing card picture.

  faults(path)                       any reel: opens, size, length, sound, black, frozen
  faults(path, moves=part["input"])  Market Watch: also every price and every card picture
  picture_faults(item, site)         any picture post (2026-12-23): its pictures and every name, number and price in its caption
Returns (list of {"kind", "what", "pid"}, notes). notes = things that could not be checked: never a fault by themselves."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
BACKS = os.path.join(HERE, "..", "weekly", "assets", "backs")
W, H, FPS = 270, 480, 2          # frames are looked at small, twice a second: enough for all checks, a few seconds of work
BLACK_MAX, FROZEN_MAX = 2.0, 8.0  # seconds
QUIET_DB = -45.0
PICTURE_MIN = 0.72               # how alike the card in the video and its own picture must be (1 = same). 15 real reels: right 0.78-0.99, wrong up to 0.67
TOMB_BOX = (68, 65, 200, 290)     # the same for the Yu-Gi-Oh! Tomb look (reel/tomb, 2026-12-24)
SEA_BOX = (49, 69, 197, 275)      # the same for the One Piece Sea Map look (reel/seamap, 2026-12-24)
BOX = (62, 115, 188, 292)        # where the big card stands in a Market Watch slide (render.mjs template), at 270x480


def ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
    except ImportError:  # GitHub's bot machine has none: a ready-made one from pip (~30 MB)
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "imageio-ffmpeg==0.6.0"], check=True, timeout=120)
        import importlib
        importlib.invalidate_caches()
        import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def look(path):
    """(info, frames): size, length, sound level + the small frames."""
    from PIL import Image
    exe = ffmpeg()
    r = subprocess.run([exe, "-hide_banner", "-nostats", "-i", path, "-map", "0:a?", "-af", "volumedetect", "-vn", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace", timeout=120)
    text = r.stderr
    size = re.search(r"Video: .*?, (\d{3,5})x(\d{3,5})", text)
    length = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    loud = re.search(r"mean_volume: (-?[\d.]+|-inf) dB", text)
    info = {"size": tuple(map(int, size.groups())) if size else None,
            "seconds": int(length[1]) * 3600 + int(length[2]) * 60 + float(length[3]) if length else 0,
            "sound": bool(re.search(r"Stream .*Audio:", text)), "db": float(loud[1]) if loud else None}
    raw = subprocess.run([exe, "-v", "error", "-i", path, "-an", "-vf", "fps=%d,scale=%d:%d" % (FPS, W, H), "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                         capture_output=True, timeout=240).stdout
    n = W * H * 3
    return info, [Image.frombytes("RGB", (W, H), raw[i:i + n]) for i in range(0, len(raw) - n + 1, n)]


def _longest(flags):
    best = run = 0
    for f in flags:
        run = run + 1 if f else 0
        best = max(best, run)
    return best / FPS


def _basic(info, frames, own_footage, wide=False):
    from PIL import ImageChops, ImageStat
    out = []
    bad = lambda what: out.append({"kind": "video", "what": what})
    if not info["size"] or not frames:
        bad("the video does not open")
        return out
    if len(frames) / FPS < info["seconds"] - 2:
        bad("the video breaks off after %d of %d seconds" % (len(frames) / FPS, info["seconds"]))
    if info["seconds"] < 3:
        bad("the video is only %.0f seconds long" % info["seconds"])
    if own_footage:  # the owner's own filming: dark, still or quiet can be on purpose
        return out
    shape = 16 / 9 if wide else 9 / 16  # long YouTube videos are wide on purpose (Meta Decks - Combos, 2026-12-24)
    if abs(info["size"][0] / info["size"][1] - shape) > 0.02:
        bad("the video is not %s (%dx%d)" % (("wide 16:9" if wide else "upright 9:16",) + tuple(info["size"])))
    if not info["sound"] or info["db"] is None or info["db"] < QUIET_DB:
        bad("no sound")
    grey = [f.convert("L").resize((54, 96)) for f in frames]
    dark = _longest([ImageStat.Stat(g).mean[0] < 8 and ImageStat.Stat(g).stddev[0] < 6 for g in grey])
    if dark > BLACK_MAX:
        bad("black screen for %.0f seconds" % dark)
    still = _longest([ImageStat.Stat(ImageChops.difference(a, b)).mean[0] < 0.05 for a, b in zip(grey, grey[1:])])
    if still > FROZEN_MAX:
        bad("frozen picture for %.0f seconds" % still)
    return out


def _table(game):
    """Today's saved TCGplayer prices (what the moves were worked out from): {product: {prices}}."""
    with open(os.path.join(DATA, "ygo_market.json" if game == "ygo" else "market.json"), encoding="utf-8") as h:
        state = json.load(h)
    out = {}
    for key, price in state.get("prices", {}).items():
        out.setdefault(int(re.match(r"\d+", key).group()), set()).add(round(price, 2))
    return out


def _prices(moves, game, notes, table=None):
    out = []
    if table is None:
        try:
            table = _table(game)
        except (OSError, ValueError) as error:
            notes.append("price list not readable (%s)" % type(error).__name__)
            table = {}
    for m in (moves.get("up") or []) + (moves.get("down") or []):
        b, n, p = m.get("before") or 0, m.get("now") or 0, m.get("percent") or 0
        why = None
        if b <= 0 or n <= 0:
            why = "price missing"
        elif max(n / b, b / n) > 4:
            why = "price jump too big to be real ($%.2f to $%.2f)" % (b, n)
        elif abs(100 * (n - b) / b - p) > 1:
            why = "percent does not fit the prices"
        elif table.get(m.get("pid")) and round(n, 2) not in table[m["pid"]]:
            why = "$%.2f is not today's TCGplayer price" % n
        if why:
            out.append({"kind": "price", "what": "%s: %s" % (m.get("name", "?")[:50], why), "pid": m.get("pid")})
    return out


def _art(im, box=None):
    """The art part of a card (above the price tags) as numbers that do not care about brightness."""
    if box:
        im = im.crop(box)
    w, h = im.size
    im = im.convert("RGB").crop((int(w * .1), int(h * .09), int(w * .9), int(h * .50))).resize((14, 10))
    raw = im.tobytes()
    out = []
    for ch in range(3):
        v = raw[ch::3]
        mean = sum(v) / len(v)
        out += [x - mean for x in v]
    size = sum(x * x for x in out) ** .5 or 1
    return [x / size for x in out]


def alike(a, b):
    return sum(x * y for x, y in zip(a, b))


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r:
        return r.read()


def _is_back(im, game):
    """Compared in colour (the spoiler scan's grey test is stricter and calls some dark alternate arts a back)."""
    from PIL import Image
    pic = _art(Image.open(im))
    backs = [f for f in sorted(os.listdir(BACKS)) if f.startswith(game) and f.endswith((".jpg", ".png"))]
    return any(alike(pic, _art(Image.open(os.path.join(BACKS, f)))) > 0.85 for f in backs)


def score_cards(moves, frames, notes, get=_get, boxes=None):
    """{product: (best likeness with its own picture, picture)}; products that are not card-shaped are left out."""
    from PIL import Image
    seen = [_art(f, (b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy)) for f in frames for b in boxes or (BOX,) for dx, dy in ((0, 0), (0, -6), (0, 6))]
    out = {}
    for m in (moves.get("up") or []) + (moves.get("down") or []):
        urls = ([m["image"]] if m.get("image") else []) + ["https://tcgplayer-cdn.tcgplayer.com/product/%s_in_1000x1000.jpg" % m.get("pid")]
        raw = None
        for url in urls:
            try:
                raw = get(url)
                pic = Image.open(io.BytesIO(raw)).convert("RGB")
                break
            except Exception:
                raw = None
        if raw is None:
            notes.append("picture of %s could not be loaded to compare" % m.get("name", "?")[:40])
            continue
        if not 0.62 < pic.width / pic.height < 0.80:
            continue  # sealed product: other shape on the slide
        if pic.width < 330:  # shown small on the slide, so it can't be compared (a right card scored 0.44, Dec 16)
            notes.append("picture of %s is too small to compare" % m.get("name", "?")[:40])
            continue
        ref = _art(pic)
        out[m.get("pid")] = (max((alike(ref, s) for s in seen), default=0), raw, m)
    return out


def _pictures(moves, frames, game, notes):
    out = []
    for pid, (score, raw, m) in score_cards(moves, frames, notes, boxes=(BOX, TOMB_BOX if game == "ygo" else SEA_BOX)).items():
        name = m.get("name", "?")[:50]
        if _is_back(io.BytesIO(raw), game):
            out.append({"kind": "picture", "what": "%s: shows a card back" % name, "pid": pid})
        elif score < PICTURE_MIN:
            out.append({"kind": "picture", "what": "%s: its card picture is not in the video (%.2f)" % (name, score), "pid": pid, "score": score})
    return out


def faults(path, moves=None, game="op", own_footage=False, table=None, wide=False):
    notes = []
    info, frames = look(path)
    out = _basic(info, frames, own_footage, wide)
    if moves:
        out += _prices(moves, game, notes, table)
        if frames:
            out += _pictures(moves, frames, game, notes)
    return out, notes


# ---------- picture posts (owner, 2026-12-23: one checker for reels and pictures) ----------
FOREIGN = re.compile("[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uff66-\uff9f\u25b3]")  # Japanese, Chinese, Korean letters + the fan-name triangle
JUNK = re.compile(r"\ufffd|\b(?:undefined|NaN|null)\b|\(None\)|\{\w*\}")
MOVE = re.compile(r"\$([\d,]+\.\d\d) → \$([\d,]+\.\d\d) \(([+-]\d+)%\)")


NOT_ENGLISH = "[\u3000-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef\u25b3]"


def english(text):
    """The same text without Japanese, Chinese or Korean letters, line by line. A line with nothing else in it stays as it is.
    Owner, 2026-12-24: a card with a Japanese name is fixed and posted by itself, never put on hold and never asked about."""
    out = []
    for line in (text or "").split("\n"):
        if FOREIGN.search(line):
            new = re.sub(NOT_ENGLISH + "+", " ", re.sub(r"[(\[][^()\[\]A-Za-z0-9]*[)\]]", " ", line))
            new = re.sub(r"([(\[])\s+", r"\1", re.sub(r"\s+([)\],.:])", r"\1", re.sub(r"\s{2,}", " ", new))).strip()
            line = new if re.search(r"[A-Za-z]{2}", new) else line
        out.append(line)
    return "\n".join(out)


def _kind(item):
    return re.sub(r"[^a-z-]", "", item.get("id", "").split("-", 2)[-1])


def _open_brackets(line):
    return any(line.count(a) != line.count(b) for a, b in ("()", "[]"))


def caption_faults(caption, kind, pictures):
    """Clear mistakes in a caption. kind "photo" = the owner's own photos, wording approved by hand: only broken text counts."""
    out = []
    bad = lambda what: out.append({"kind": "caption", "what": what})
    lines = [l.strip() for l in (caption or "").split("\n") if l.strip()]
    if not lines:
        bad("the caption is empty")
        return out
    for l in lines:
        if JUNK.search(l):
            bad("broken text: %s" % l[:80])
        elif _open_brackets(l):
            bad("a name is cut off: %s" % l[:80])
    if kind == "photo":
        return out
    items = [l for l in lines if l[0] in "•🟢🔴"]
    for l in sorted({l for l in items if items.count(l) > 1}):
        bad("listed twice: %s" % l[:80])
    if kind == "spoiler" and items and len(items) != pictures:
        bad("%d cards in the caption but %d pictures" % (len(items), pictures))
    m = re.search(r"(\d+) of (\d+) cards revealed, (\d+) still hidden", caption)
    if m and int(m[1]) + int(m[3]) != int(m[2]):
        bad("the card count does not add up: %s" % m[0])
    for l in items if kind.startswith("market") else []:
        p = MOVE.search(l)
        if not p:
            bad("a price is missing: %s" % l[:80])
            continue
        b, n, shown = float(p[1].replace(",", "")), float(p[2].replace(",", "")), int(p[3])
        if b <= 0 or n <= 0:
            bad("a price is missing: %s" % l[:80])
        elif max(n / b, b / n) > 4:
            bad("price jump too big to be real: %s" % l[:80])
        elif abs(100 * (n - b) / b - shown) > 1.5 or (l[0] == "🟢") != (n > b):
            bad("the percent does not fit the prices: %s" % l[:80])
    return out


def picture_faults(item, site):
    """(faults, notes) for one waiting post of data/social_queue.json. Whether the art itself is the right card is NOT compared here."""
    from PIL import Image, ImageStat
    kind, notes, seen = _kind(item), [], {}
    rels = item.get("images") or [item.get("image", "")]
    out = caption_faults(item.get("caption"), kind, len(rels))
    bad = lambda what: out.append({"kind": "picture", "what": what})
    for rel in rels + [r for r in item.get("images_other") or [] if r not in rels]:
        name, path = os.path.basename(rel), os.path.join(site, rel)
        if not os.path.exists(path):
            notes.append("%s is not here to look at" % name)  # publish() already waits until it is online
            continue
        try:
            with open(path, "rb") as h:
                raw = h.read()
            im = Image.open(io.BytesIO(raw)).convert("RGB")
        except Exception:
            bad("%s does not open" % name)
            continue
        if min(im.size) < 600:
            bad("%s is too small (%dx%d)" % ((name,) + im.size))
        grey = im.convert("L").resize((60, 75))
        if ImageStat.Stat(grey).stddev[0] < 4:
            bad("%s is empty (one flat color)" % name)
        if raw in seen:
            bad("%s and %s are the same picture" % (seen[raw], name))
        seen[raw] = name
    return out, notes


def words(found):
    return "; ".join(f["what"] for f in found)


if __name__ == "__main__":
    print(faults(sys.argv[1]))
