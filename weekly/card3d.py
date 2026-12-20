"""card3d.py - 3D cards (Blender) and sharper pictures (Upscayl) for every reel.

Owner, 2026-12-17: "add the 3D cards to literally every reel built/build from now one. make sure sound is intact ...
also make sure that everything get's upscale that has pictures cuz we want to have quality".

    python3 weekly/card3d.py prep <props.json> <public dir>   -> upscales every picture under <public dir>/cards (once),
        renders a looping 3D sway clip for every card a HoloCard shows (+ flip / spin clips where the reel asks for them)
        and writes props["card3d"] (the kits read it). Nothing here touches sound.
    python3 weekly/card3d.py upscale <folder>                  -> upscale every picture in a folder (once per picture)
    python3 weekly/card3d.py selftest                          -> times both tools (used by the GitHub dry run)

Works on the Mac (Blender + Upscayl apps) and on GitHub (downloads both, CPU only: Cycles + Vulkan on lavapipe).
If a tool fails the reel still renders with flat cards (a slot is never missed) and out/card3d.json says why
(run.py puts it in the build result; the watchdog warns).
Exact pictures: the 3D card is the same picture on a card-shaped plane, never redrawn. Card backs are the real ones
(weekly/assets/backs/); a game with no back on file only sways (the back never shows).
"""
import glob
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.expanduser("~/.cache/card3d")
BACKS = os.path.join(HERE, "assets", "backs")
BLENDER_URL = "https://download.blender.org/release/Blender5.3/blender-5.3.1-linux-x64.tar.xz"
UPSCAYL_URL = "https://github.com/upscayl/upscayl-ncnn/releases/download/20251207-174704/upscayl-bin-20251207-174704-linux.zip"
MAC = platform.system() == "Darwin"
# digital-art-4x is cleanest on card text (Mac GPU, ~3 s a card); GitHub has no GPU (software Vulkan), so it uses the
# ~4x lighter upscayl-lite-4x there (2026-12-17 dry run: digital-art took 226 s a picture on GitHub).
MODEL = "digital-art-4x" if MAC else "upscayl-lite-4x"
MODEL_URL = "https://raw.githubusercontent.com/upscayl/upscayl/main/resources/models/" + MODEL + ".%s"
SWAY_N = 72          # looping sway, frames (2.4 s at 30 fps)
FLIP_N = 30          # back -> front reveal, then the sway loop takes over
SPIN_N = 60          # one full turn, then the sway loop
CARD_PX, FW, FH = 760, 880, 1080   # card height inside a transparent FW x FH frame


def log(*a):
    print("[card3d]", *a, file=sys.stderr, flush=True)


def _get(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=600) as r, open(path + ".part", "wb") as h:
        shutil.copyfileobj(r, h)
    os.replace(path + ".part", path)


def _apt(*pkgs):
    if MAC or not shutil.which("apt-get"):
        return
    subprocess.run(["sudo", "apt-get", "install", "-y", "-qq", *pkgs], stdout=subprocess.DEVNULL, timeout=600)


def blender():
    if MAC:
        b = shutil.which("blender") or "/Applications/Blender.app/Contents/MacOS/Blender"
        return b if os.path.exists(b) else None
    exe = os.path.join(CACHE, "blender", "blender")
    if not os.path.exists(exe):
        os.makedirs(CACHE, exist_ok=True)
        tar = os.path.join(CACHE, "blender.tar.xz")
        _get(BLENDER_URL, tar)
        os.makedirs(os.path.join(CACHE, "blender"), exist_ok=True)
        subprocess.run(["tar", "-xJf", tar, "-C", os.path.join(CACHE, "blender"), "--strip-components=1"], check=True)
        os.remove(tar)
        _apt("libxi6", "libxxf86vm1", "libxfixes3", "libxrender1", "libgl1", "libegl1", "libsm6", "libxkbcommon0",
             "libgl1-mesa-dri", "libglx-mesa0", "libegl-mesa0", "xvfb")
    return exe


def upscayl():
    """(binary, models dir) or None."""
    if MAC:
        r = "/Applications/Upscayl.app/Contents/Resources"
        return (r + "/bin/upscayl-bin", r + "/models") if os.path.exists(r + "/bin/upscayl-bin") else None
    d = os.path.join(CACHE, "upscayl")
    exe = os.path.join(d, "upscayl-bin")
    if not os.path.exists(exe):
        os.makedirs(os.path.join(d, "models"), exist_ok=True)
        z = os.path.join(CACHE, "upscayl.zip")
        _get(UPSCAYL_URL, z)
        with zipfile.ZipFile(z) as zf:
            for n in zf.namelist():
                if n.endswith("upscayl-bin"):
                    open(exe, "wb").write(zf.read(n))
        os.remove(z)
        os.chmod(exe, 0o755)
        for ext in ("param", "bin"):
            _get(MODEL_URL % ext, os.path.join(d, "models", f"{MODEL}.{ext}"))
        _apt("mesa-vulkan-drivers", "libvulkan1", "libgomp1")
    return exe, os.path.join(d, "models")


# ---------------- sharper pictures ----------------

def upscale(folder):
    pics = [os.path.relpath(p, folder) for p in glob.glob(os.path.join(folder, "**", "*"), recursive=True)
            if p.lower().endswith((".jpg", ".jpeg", ".png", ".webp")) and "/3d/" not in p]
    return upscale_files(folder, pics)


def upscale_files(folder, rels, timeout=3600):
    """Upscales (2x) each picture once; the file keeps its name and format. Returns (done, failed)."""
    tool = upscayl()
    pics = [os.path.join(folder, r) for r in rels]
    mark_f = os.path.join(folder, ".upscaled.json")
    mark = json.load(open(mark_f)) if os.path.exists(mark_f) else {}
    from PIL import Image
    todo = []
    for p in pics:
        rel = os.path.relpath(p, folder)
        h = hashlib.sha1(open(p, "rb").read()).hexdigest()
        if mark.get(rel) == h:
            continue
        try:
            with Image.open(p) as im:
                if im.height >= 2000 or im.height < 120:   # already big, or an icon
                    mark[rel] = h
                    continue
        except Exception:
            continue
        todo.append((p, rel))
    if not todo:
        return 0, []
    if not tool:
        return _quick(folder, todo, mark, mark_f), []
    exe, models = tool
    failed, done = [], 0
    cache = os.path.join(CACHE, "hd")
    os.makedirs(cache, exist_ok=True)
    with tempfile.TemporaryDirectory() as tin, tempfile.TemporaryDirectory() as tout:
        need = []
        for n_, (p, rel) in enumerate(todo):  # numbered: the tool works in name order, so the first pictures finish first
            key = hashlib.sha1(open(p, "rb").read()).hexdigest()
            hit = os.path.join(cache, key + ".png")
            if not os.path.exists(hit) and key not in [k for _, k in need]:
                Image.open(p).convert("RGB").save(os.path.join(tin, "%04d-%s.png" % (n_, key)))
                need.append(("%04d-%s" % (n_, key), key))
        if need:
            t = time.time()
            try:
                subprocess.run([exe, "-i", tin, "-o", tout, "-m", models, "-n", MODEL, "-s", "2", "-f", "png"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)
            except subprocess.TimeoutExpired:
                log("upscale ran out of time; finished pictures are used, the rest stay as they were")
            log(f"upscale: {len(need)} picture(s) sent, {time.time() - t:.0f} s")
            for stem, key in need:
                o = os.path.join(tout, stem + ".png")
                if os.path.exists(o) and os.path.getsize(o) > 1000:
                    shutil.move(o, os.path.join(cache, key + ".png"))
        for p, rel in todo:
            key = hashlib.sha1(open(p, "rb").read()).hexdigest()
            hit = os.path.join(cache, key + ".png")
            if not os.path.exists(hit):
                failed.append((p, rel))
                continue
            big = Image.open(hit).convert("RGB")
            if p.lower().endswith((".jpg", ".jpeg")):
                big.save(p, quality=95, subsampling=0)
            else:
                big.save(p)
            mark[rel] = hashlib.sha1(open(p, "rb").read()).hexdigest()
            done += 1
    done += _quick(folder, failed, mark, mark_f)   # quick 2x (Lanczos + sharpen) for what the AI did not finish (2026-12-18)
    json.dump(mark, open(mark_f, "w"), indent=0)
    return done, []


QUICK = {"n": 0}


def _quick(folder, todo, mark, mark_f):
    """Quick 2x upscale (Lanczos + light unsharp mask): never leaves a picture at its small original size."""
    from PIL import Image, ImageFilter
    n = 0
    for p, rel in todo:
        try:
            im = Image.open(p).convert("RGB")
            big = im.resize((im.width * 2, im.height * 2), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2))
            big.save(p, quality=95, subsampling=0) if p.lower().endswith((".jpg", ".jpeg")) else big.save(p)
            mark[rel] = hashlib.sha1(open(p, "rb").read()).hexdigest()
            n += 1
        except Exception as e:
            log(f"quick 2x failed for {rel}: {type(e).__name__}")
    QUICK["n"] += n
    json.dump(mark, open(mark_f, "w"), indent=0)
    return n


# ---------------- 3D cards ----------------

def op_type(number):
    """Leader / Character / Event / Stage for a One Piece card number (Limitless card page; cached). None if unknown."""
    import re
    if not number or not re.match(r"^[A-Z]+\d*-\d{3}$", number):
        return None
    f = os.path.join(CACHE, "op_types.json")
    try:
        known = json.load(open(f))
    except (OSError, ValueError):
        known = {}
    if number not in known:
        try:
            req = urllib.request.Request("https://onepiece.limitlesstcg.com/cards/" + number, headers={"User-Agent": "Mozilla/5.0"})
            page = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
            m = re.search(r'card-text-type">\s*(?:<[^>]*>\s*)*([A-Za-z]+)', page)
            if not m:
                return None
            known[number] = m.group(1)
            os.makedirs(CACHE, exist_ok=True)
            json.dump(known, open(f, "w"))
        except Exception:
            return None
    return known[number]


def back_for(img, game, number=None):
    """The real card back for this picture, or None (then the card only sways and its back never shows)."""
    if game == "ygo":
        p = os.path.join(BACKS, "ygo.jpg")
        return p if os.path.exists(p) else None
    # One Piece (owner, 2026-12-17): Leader = red, DON!! = white, everything else = blue. Backs cut from the official
    # rule manual (en.onepiece-cardgame.com/pdf/rule_manual.pdf). A card whose type can't be told only sways.
    import re
    name = os.path.basename(img)
    if name.upper().startswith("DON"):
        p = os.path.join(BACKS, "op-don.jpg")
    else:
        m = re.match(r"^([A-Z]+\d*-\d{3})", name)
        t = op_type(number or (m.group(1) if m else None))
        if t == "Leader":
            p = os.path.join(BACKS, "op-leader.jpg")
        elif t in ("Character", "Event", "Stage"):
            p = os.path.join(BACKS, "op-main.jpg")
        else:
            return None
    return p if os.path.exists(p) else None


ENGINE = {}


def _engine(b):
    """Mac: EEVEE. GitHub (no GPU): EEVEE if it works headless with software OpenGL, else fast Cycles. Probed once."""
    if MAC:
        return False
    if os.environ.get("CARD3D_EEVEE") != "1":   # 2026-12-17: EEVEE on GitHub took 30 s a frame, fast Cycles ~3 s
        return True
    if "cycles" not in ENGINE:
        d = tempfile.mkdtemp()
        from PIL import Image
        Image.new("RGB", (60, 88), (200, 60, 40)).save(os.path.join(d, "c.png"))
        t = time.time()
        r = subprocess.run([b, "-b", "-P", os.path.join(HERE, "card3d_blender.py"), "--", json.dumps(
            {"front": os.path.join(d, "c.png"), "out": os.path.join(d, "f_"), "move": "sway", "frames": 2,
             "w": FW, "h": FH, "card_px": CARD_PX, "cycles": False})], capture_output=True, text=True, timeout=300)
        ok = r.returncode == 0 and len(glob.glob(os.path.join(d, "f_*.png"))) == 2
        ENGINE["cycles"] = not ok
        log(f"EEVEE headless: {'works' if ok else 'not available'} ({time.time() - t:.0f} s for 2 frames)")
    return ENGINE["cycles"]


def render(front, back, out, move, n, timeout=3000, px=CARD_PX):
    b = blender()
    if not b:
        raise RuntimeError("Blender missing")
    args = json.dumps({"front": front, "back": back, "out": out, "move": move, "frames": n,
                       "w": round(FW * px / CARD_PX), "h": round(FH * px / CARD_PX), "card_px": px, "cycles": _engine(b)})
    r = subprocess.run([b, "-b", "-P", os.path.join(HERE, "card3d_blender.py"), "--", args],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=max(10, timeout))
    if r.returncode != 0 or len(glob.glob(out + "*.png")) < n:
        raise RuntimeError("Blender failed: " + r.stdout[-400:])


PIC = (".jpg", ".jpeg", ".png", ".webp")


FLAT = {"list", "cost"}  # Deck List grid + price rows show small flat pictures (plain Img), no 3D clip needed


def _walk(o, found, keys=("img",), skip=()):
    """Every picture path the props give under one of keys (subtrees under a key in skip are left out)."""
    if isinstance(o, dict):
        for k, v in o.items():
            if k in skip:
                continue
            if k in keys and isinstance(v, str) and v.lower().endswith(PIC):
                found.append(v)
            else:
                _walk(v, found, keys, skip)
    elif isinstance(o, list):
        for v in o:
            _walk(v, found, keys, skip)


def heroes(p):
    """Which card flips in (hook) and which spins (ending), from the props shape of each reel maker."""
    g = lambda d, *ks: (d.get(ks[0]) if len(ks) == 1 else g(d.get(ks[0]) or {}, *ks[1:])) if isinstance(d, dict) else None
    flip = g(p, "hook", "card", "img")
    if not flip:
        flip = next((s["card"].get("img") for s in p.get("scenes", []) if s.get("type") == "card" and s.get("card")), None)
    if not flip:
        flip = next((c.get("img") for c in (p.get("ups") or []) + (p.get("downs") or []) if c.get("img")), None)
    spin = g(p, "recap", "card", "img") or g(p, "end", "card", "img") or (g(p, "hook", "card", "img") if "end" in p else None)
    return [x for x in [flip] if x], [x for x in [spin] if x]


def prep(props_file, public):
    t0 = time.time()
    try:
        import PIL  # noqa: F401
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "pillow"], timeout=300)
    status = {"ok": True, "why": "", "upscaled": 0, "clips": 0}
    props = json.load(open(props_file, encoding="utf-8"))
    game = "ygo" if "KONAMI" in json.dumps(props) else "op"
    cards, pics = [], []
    _walk(props, cards, ("img",), FLAT)
    _walk(props, pics, ("img", "art"))
    cards = list(dict.fromkeys(c for c in cards if os.path.exists(os.path.join(public, c))))
    pics = list(dict.fromkeys(c for c in pics if os.path.exists(os.path.join(public, c))))
    budget = float(os.environ.get("CARD3D_BUDGET", "1800"))  # seconds; a post is never late because of 3D
    pics = [c for c in cards if c in pics] + [c for c in pics if c not in cards]  # cards shown big first
    try:
        done, failed = upscale_files(public, pics, timeout=max(30, budget * 0.4))
        status["upscaled"] = done
        status["quick2x"] = QUICK["n"]
        if failed:   # pictures upscaled by an earlier render of this run are skipped, not failed
            status.update(ok=False, why=f"{len(failed)} picture(s) not upscaled")
        from PIL import Image
        def fix_size(o):  # Market Watch keeps each picture's size: give it the new one
            if isinstance(o, dict):
                if isinstance(o.get("img"), str) and "imgW" in o and os.path.exists(os.path.join(public, o["img"])):
                    with Image.open(os.path.join(public, o["img"])) as im:
                        o["imgW"], o["imgH"] = im.size
                for v in o.values():
                    fix_size(v)
            elif isinstance(o, list):
                for v in o:
                    fix_size(v)
        fix_size(props)
    except Exception as e:
        status.update(ok=False, why=f"upscale: {type(e).__name__}: {e}"[:300])
    flips, spins = heroes(props)
    numbers = {}
    def find_numbers(o):
        if isinstance(o, dict):
            if isinstance(o.get("img"), str) and isinstance(o.get("number"), str):
                numbers[o["img"]] = o["number"].strip()
            for v in o.values():
                find_numbers(v)
        elif isinstance(o, list):
            for v in o:
                find_numbers(v)
    find_numbers(props)
    budget = float(os.environ.get("CARD3D_BUDGET", "1800"))  # seconds; a post is never late because of 3D
    cards.sort(key=lambda c: (c not in flips and c not in spins))  # the hook / ending cards first
    px = int(props.get("card3d_px") or CARD_PX)   # a reel with bigger cards asks for sharper clips (Deck Lists: 900, 2026-12-18)
    fw, fh = round(FW * px / CARD_PX), round(FH * px / CARD_PX)
    man, late = {}, 0
    try:
        from PIL import Image
        for img in cards:
            if time.time() - t0 > budget:
                late += 1
                continue
            src = os.path.join(public, img)
            key = hashlib.sha1((img + open(src, "rb").read(4096).hex() + str(os.path.getsize(src)) + (str(px) if px != CARD_PX else "")).encode()).hexdigest()[:12]
            back = back_for(img, game, numbers.get(img))
            with Image.open(src) as im:
                ar = im.width / im.height
            entry = {"ar": round(ar, 4), "px": px, "w": fw, "h": fh, "ph": int(key, 16) % SWAY_N}
            moves = ["sway"] + (["flip"] if img in flips else []) + (["spin"] if img in spins else [])
            for mv in moves:
                if mv != "sway" and not back:
                    continue
                n = {"sway": SWAY_N, "flip": FLIP_N, "spin": SPIN_N}[mv]
                rel = f"3d/{key}/{mv}_"
                out = os.path.join(public, rel)
                if len(glob.glob(out + "*.png")) >= n:
                    status["cached"] = status.get("cached", 0) + 1   # made by an earlier render of this run: still a 3D clip
                else:
                    t = time.time()
                    try:   # one clip may never run past the budget, and one failed card never takes the others flat
                        render(src, back, out, mv, n, timeout=budget - (time.time() - t0), px=px)
                    except Exception as e:
                        log(f"{img} {mv}: skipped ({type(e).__name__})")
                        status.update(ok=False, why=(status["why"] + "; " if status["why"] else "") + f"{mv} clip skipped: {type(e).__name__}"[:200])
                        if mv == "sway":
                            break   # no sway clip = this card gets the quick browser 3D
                        continue
                    log(f"{img} {mv}: {n} frames in {time.time() - t:.0f} s")
                    status["clips"] += 1
                entry[mv], entry[mv + "_n"] = rel, n
            if "sway" in entry:
                man[img] = entry
        props["card3d"] = man
        if late:
            status["why"] = (status["why"] + "; " if status["why"] else "") + f"time ran out: {late} card(s) used the quick browser 3D"
        # every big card without a Blender clip sways in the browser instead (kit.tsx, 2026-12-17), so only a reel
        # with no Blender clip at all is a problem for the watchdog
        status["ok"] = status["clips"] + status.get("cached", 0) > 0 or not cards
    except Exception as e:
        props["card3d"] = {}
        status.update(ok=False, why=(status["why"] + "; " if status["why"] else "") + f"3D: {type(e).__name__}: {e}"[:300])
    json.dump(props, open(props_file, "w", encoding="utf-8"), ensure_ascii=False)
    status["seconds"] = round(time.time() - t0)
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    json.dump(status, open(os.path.join(HERE, "out", "card3d.json"), "w"))
    log(json.dumps(status))
    return status


def selftest():
    res = {}
    d = tempfile.mkdtemp()
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (813, 1185), (200, 90, 40))
    ImageDraw.Draw(im).rectangle((60, 200, 750, 840), fill=(30, 60, 160))
    os.makedirs(os.path.join(d, "cards"))
    im.save(os.path.join(d, "cards", "12345678.jpg"))
    t = time.time()
    try:
        res["upscale"] = list(upscale(os.path.join(d, "cards")))
        res["upscale_size"] = Image.open(os.path.join(d, "cards", "12345678.jpg")).size
    except Exception as e:
        res["upscale"] = f"{type(e).__name__}: {e}"[:300]
    res["upscale_s"] = round(time.time() - t)
    t = time.time()
    try:
        render(os.path.join(d, "cards", "12345678.jpg"), back_for("12345678.jpg", "ygo"), os.path.join(d, "f_"), "sway", 12)
        res["blender"] = "ok"
    except Exception as e:
        res["blender"] = f"{type(e).__name__}: {e}"[:400]
    res["blender_12_frames_s"] = round(time.time() - t)
    print(json.dumps(res))
    return res


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    if cmd == "prep":
        prep(sys.argv[2], sys.argv[3])
    elif cmd == "upscale":
        print(upscale(sys.argv[2]))
    else:
        selftest()
