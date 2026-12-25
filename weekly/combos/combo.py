"""Meta Decks - Combos, both games, made on GitHub with the Mac off (owner, 2026-12-25: "Yes, use it").
The week's script (scripts/<friday>-<game>.json) is written and checked on Friday morning by the cloud helper (README.md). This file turns it into the video:
  python3 combo.py --script F --ver long|short --out out/video.mp4 [--role all|lead|help] [--run ID]
Look, voice (am_michael) and sound = the first two videos the owner approved on 2026-12-24: never change without asking.
A long one is too much for one GitHub machine, so two work together: "help" sharpens the cards and draws the second half,
"lead" makes the voice, draws the first half, joins, checks. They swap files through the release "combo-work" (emptied after)."""
import argparse, datetime as dt, difflib, json, os, re, shutil, subprocess, sys, tempfile, time, zipfile
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); WEEKLY = os.path.dirname(HERE)
sys.path[:0] = [HERE, WEEKLY]
import check as rules  # noqa: E402
from common import get, name_heard, norm as plain_norm, whisper  # noqa: E402

VOICE, FPS, SR = "am_michael", 30, 48000
OUT, PUB = HERE + "/out", HERE + "/public"
GOLD, BLUE, PINK, PURPLE, ORANGE, GREEN, RED, TEAL = "#ffd23f", "#4aa8ff", "#ff7ab8", "#b07bff", "#ffb02e", "#7dffb0", "#ff5b5b", "#46e0c0"
KNOWN = {"pay": GOLD, "why": BLUE, "opp": RED, "stop": TEAL, "tips": TEAL, "ldr": TEAL, "d1": GREEN, "d2": GREEN, "d3": BLUE, "d4": BLUE, "d5": PINK, "d6": PINK, "d7": ORANGE, "d8": ORANGE, "d9": PURPLE, "d10": GOLD}
SHORTC = {"a": GOLD, "b": {"ygo": PINK, "op": BLUE}, "c": RED}
# how the voice says words every script uses; a script adds its own card names in "names"
SAY = {"DON!!": "Don", "TCG": "T C G", "OCG": "O C G", "YCS": "Y C S", "Xyz": "Ik-seez", "Yu-Gi-Oh!": "[Yu-Gi-Oh](/jˈuɡi ˈO/)", "Yu-Gi-Oh": "[Yu-Gi-Oh](/jˈuɡi ˈO/)", "Luffy": "[Luffy](/lˈufi/)", "S:P": "S P", "D.": "Dee", "Link-1": "Link One",
       "Link-2": "Link Two", "Link-3": "Link Three", "Link-4": "Link Four", "Link-5": "Link Five", "K.O.": "K O", "K.O.'d": "K O'd", "GY": "Graveyard"}
log = lambda *a: print(*a, flush=True)


def prop(d, ver):
    """Colours and backgrounds of the sections, in the approved order."""
    col, cyc, k = {}, [PINK, BLUE, PURPLE, ORANGE, GREEN], 0
    for s in d[ver]["sections"]:
        if ver == "short" and s in SHORTC:
            col[s] = SHORTC[s] if isinstance(SHORTC[s], str) else SHORTC[s][d["game"]]
        elif s in KNOWN:
            col[s] = KNOWN[s]
        else:
            col[s] = cyc[k % 5]; k += 1
    return col


# ---------------------------------------------------------------- cards
def fetch(d, real, folder):
    """The exact picture of every card (by card number, never by name)."""
    os.makedirs(folder, exist_ok=True)
    from PIL import Image
    def one(k):
        c = real[k]
        u = "https://images.ygoprodeck.com/images/cards/%d.jpg" % c["img"] if d["game"] == "ygo" else "https://en.onepiece-cardgame.com/images/cardlist/card/%s.png" % d["cards"][k]["id"]
        raw = folder + "/" + k + ".raw"
        open(raw, "wb").write(get(u, raw=True, headers={"User-Agent": "Mozilla/5.0"}))
        with Image.open(raw) as im:
            if im.width < 550 or not 1.3 < im.height / im.width < 1.55:
                raise SystemExit("the picture of %s is wrong (%dx%d)" % (d["cards"][k]["name"], *im.size))
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA"); bg = Image.new("RGBA", im.size, (5, 8, 14, 255)); bg.alpha_composite(im); im = bg
            im.convert("RGB").save(folder + "/" + k + ".jpg", quality=95, subsampling=0)
        os.remove(raw)
        return k
    with ThreadPoolExecutor(5) as ex:
        return list(ex.map(one, [k for k, c in d["cards"].items() if "copy_of" not in c]))


def needed(d, vers):
    """Only the cards this video shows."""
    out = set()
    for v in vers:
        V = d[v]; out |= set(V["end"])
        for l in V["lines"]:
            if l.get("spot"): out.add(l["spot"])
            if ":" in l["view"]: out |= set(re.split(r"[|,]", l["view"].split(":")[1]))
            for m in l.get("moves", []):
                if m[1] not in rules.FX: out.add(m[1])
                elif m[1] == "reset" and len(m) > 2: out |= set(m[2])
        if any(l["view"] == "results" for l in V["lines"]): out |= set(d["results"]["cards"])
    if "long" in vers: out |= set(d["thumb"]["cards"])
    if d["game"] == "op": out.add("LDR")
    out = {c for c in out if not rules.back(c)}
    return out | {d["cards"][c]["copy_of"] for c in out if d["cards"][c].get("copy_of")}


def sharpen(d, real, folder):
    """Fetch + AI-sharpen (2x). Returns the cards that only got the quick sharpening."""
    import card3d
    ks = fetch(d, real, folder)
    card3d.upscale_files(folder, [k + ".jpg" for k in ks], timeout=26 * 60)
    n = card3d.QUICK["n"]
    return n


def looks(d, folder):
    """From the sharp cards: the small ones for the table, the blurred backgrounds, the card backs."""
    from PIL import Image, ImageEnhance, ImageFilter
    for s in ("cards/s", "bg"):
        shutil.rmtree(PUB + "/" + s, ignore_errors=True); os.makedirs(PUB + "/" + s)
    y = d["game"] == "ygo"
    for k, c in d["cards"].items():
        src = "%s/%s.jpg" % (folder, c.get("copy_of", k))
        if not os.path.exists(src):
            continue
        im = Image.open(src).convert("RGB")
        im.save(f"{PUB}/cards/{k}.jpg", quality=95, subsampling=0)
        im.resize((round(600 * im.width / im.height), 600), Image.LANCZOS).save(f"{PUB}/cards/s/{k}.jpg", quality=93, subsampling=0)
        w, h = im.size
        x0, y0, side, b, sat, r = (.12, .18, .76, .5, 1.5, 16) if y else (0, .06, 1, 1, 1.1, 14)   # measured on the approved videos
        q = im.crop((round(x0 * w), round(y0 * h), round((x0 + side) * w), round(y0 * h + side * w))).resize((480, 480), Image.LANCZOS).filter(ImageFilter.GaussianBlur(r))
        ImageEnhance.Brightness(ImageEnhance.Color(q).enhance(sat)).enhance(b).save(f"{PUB}/bg/{k}.jpg", quality=92)
    b = Image.open(PUB + "/base/%s-back.jpg" % d["game"]).convert("RGB")
    b.save(PUB + "/cards/back.jpg", quality=95)
    b.resize((round(600 * b.width / b.height), 600), Image.LANCZOS).save(PUB + "/cards/s/back.jpg", quality=93)
    if not y:
        Image.open(PUB + "/base/op-don.jpg").convert("RGB").resize((213, 300), Image.LANCZOS).save(PUB + "/cards/s/donc.jpg", quality=93)


# ---------------------------------------------------------------- voice
strip = lambda s: re.sub(r"[^a-z0-9]", "", re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s).lower())


def comp(a):
    """The approved voice sound: soft compressor + limiter."""
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view as win
    a = np.asarray(a, float); a /= np.abs(a).max() + 1e-9; w = 240; rms = np.sqrt(np.convolve(a * a, np.ones(w) / w, "same") + 1e-12); ca, cr = np.exp(-1 / 120), np.exp(-1 / 1920); e = 0; env = np.empty_like(rms)
    for i, v in enumerate(rms):
        e = ca * e + (1 - ca) * v if v > e else cr * e + (1 - cr) * v; env[i] = e
    a = a * 10 ** (-np.maximum(0, 20 * np.log10(env) + 20) * (2 / 3) / 20); a /= np.abs(a).max() + 1e-9
    h = 36; need = np.minimum(1, 10 ** (-5 / 20) / (np.abs(a) + 1e-9)); mn = win(np.pad(need, h, mode="edge"), 73).min(axis=1); g = np.convolve(np.pad(mn, h, mode="edge"), np.ones(73) / 73, "valid"); y = a * g
    return (y / (np.abs(y).max() + 1e-9) * 10 ** (-1 / 20)).astype(np.float32)


def speak(text, sp):
    import numpy as np, voices
    if VOICE not in voices._m:
        voices.speak("ok", VOICE, 1.0)
    A, T, off = [], [], 0.0
    for r in voices._m[VOICE](text, voice=VOICE, speed=sp):
        a = r.audio.cpu().numpy()
        for t in (r.tokens or []):
            if t.start_ts is not None and strip(t.text):
                T.append((strip(t.text), off + t.start_ts, off + (t.end_ts or t.start_ts)))
        A.append(a); off += len(a) / 24000
    return np.concatenate(A), T


def hear(a):
    import soundfile as sf
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        sf.write(f.name, a, 24000, format="WAV"); return whisper(f.name)


def seg(w, S):
    """One written word -> how the voice says it (keeps the , or . behind it; 's too)."""
    if w in S: return S[w]
    core = w.rstrip(".,:"); tail = w[len(core):].replace(":", ",")
    if core in S: return S[core] + tail
    if core.endswith("'s") and core[:-2] in S:
        v = S[core[:-2]]
        return re.sub(r"\[([^\]]+)\]\(/(.*?)/\)$", r"[\1's](/\2z/)", v) + tail if v.startswith("[") else v + "'s" + tail
    m = re.fullmatch(r"(OP|EB|ST|SD|PRB)-?(\d+)", core)
    if m:
        from common import w as words
        return " ".join(m[1]) + " " + words(int(m[2])) + tail
    if core.isdigit() and len(core) < 6:
        from common import w as words
        return words(int(core)) + tail
    return w


def heard_ok(name, says, alias, h):
    return name_heard(name, h, [re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", says)] + list(alias)) or any(strip(a) in strip(h) for a in alias if len(a) > 3)


def pick_names(d):
    """Hard names: the script gives one or more ways to say each word; the first one the listener understands is used everywhere."""
    S = dict(SAY, **d.get("say", {}))
    for n in d["names"]:
        ways, best = n.get("say") or [n["word"]], None
        for way in ways:
            if len(ways) == 1:
                best = way; break
            a, _ = speak("This card is %s." % way, 1.0); h = hear(a)
            if heard_ok(n["word"], way, n.get("heard", []), h):
                best = way; break
            log("  said", way, "heard", h)
        S[n["word"]] = best or ways[0]
    return S


def times(show, T, S):
    out, k = [], 0
    for w in show:
        need, st, got = strip(seg(w, S)), None, ""
        while k < len(T) and len(got) < len(need):
            if st is None: st = T[k][1]
            got += T[k][0]; en = T[k][2]; k += 1
        out.append([w, round(st if st is not None else (out[-1][2] if out else 0), 3), round(en if st is not None else (out[-1][2] if out else 0), 3)])
    return out


def voice(d, ver):
    """Every line spoken, heard back by Whisper, best of three takes. Returns (lines with word times, names not heard)."""
    import numpy as np, soundfile as sf
    S, speed, missed, out = pick_names(d), 1.0 if ver == "long" else 1.08, {}, []
    os.makedirs(PUB + "/run", exist_ok=True)
    for i, l in enumerate(d[ver]["lines"]):
        show = l["text"].split(); say = " ".join(seg(w, S) for w in show); best = None
        for a_, b_ in d.get("swap", []):
            say = say.replace(a_, b_)
        want = [n for n in d["names"] if re.search(r"\b%s\b" % re.escape(n["word"]), l["text"])]
        for sp in (speed, speed - .03, speed + .03):
            a, T = speak(say, sp); nz = np.where(np.abs(a) > .01)[0]; s0 = max(0, nz[0] - 720); a = a[s0:nz[-1] + 2880]; h = hear(a)
            miss = [n["word"] for n in want if not heard_ok(n["word"], S[n["word"]], n.get("heard", []), h)]
            sc = difflib.SequenceMatcher(None, plain_norm(l["text"]).split(), plain_norm(h).split()).ratio() - len(miss)
            if best is None or sc > best[0]: best = (sc, a, T, h, miss, s0 / 24000)
            if not miss and sc > .8: break
        sc, a, T, h, miss, s0 = best
        y = comp(a); y[:288] *= np.linspace(0, 1, 288); y[-960:] *= np.linspace(1, 0, 960)
        sf.write(f"{PUB}/run/{ver}-{i:02d}.wav", y, 24000, subtype="PCM_16")
        for m in miss: missed[m] = missed.get(m, 0) + 1
        out.append(dict(file=f"run/{ver}-{i:02d}.wav", dur=round(len(y) / 24000, 3), words=[[w, max(0, round(b - s0, 3)), max(0, round(e - s0, 3))] for w, b, e in times(show, T, S)]))
        log("%02d %.2f %s %s\n        > %s" % (i, sc, "!! " + str(miss) if miss else "", l["text"], h))
    total = {n["word"]: sum(bool(re.search(r"\b%s\b" % re.escape(n["word"]), l["text"])) for l in d[ver]["lines"]) for n in d["names"]}
    return out, [m for m, n in missed.items() if n * 2 > total[m]]   # heard right at least every second time = the sound is right


# ---------------------------------------------------------------- timeline (approved timing and sounds)
def timeline(d, ver, V):
    import numpy as np, soundfile as sf
    LG, y = ver == "long", d["game"] == "ygo"
    G = dict(x0=52, dx=168, rows=[222, 404, 586], h=168, hy=784, hx=640, hdx=112, hw=1080) if LG else dict(x0=147, dx=114, rows=[961, 1108, 1255], h=138, hy=800, hx=690, hdx=78, hw=380)
    cell = lambda c, r: (G["x0"] + G["dx"] * c + (G["dx"] / 2 if LG else 0), G["rows"][r])
    if y:
        Z = {"ex": cell(2, 0), "ex2": cell(4, 0), "ban": cell(6, 0), "gy": cell(6, 1), "deck": cell(6, 2), "extra": cell(0, 2), "mat": cell(2, 1), "field": cell(0, 1)}
        for i in range(5): Z[f"m{i+1}"] = cell(i + 1, 1); Z[f"s{i+1}"] = cell(i + 1, 2)
        Z["p1"], Z["p2"] = Z["s1"], Z["s5"]
    else:
        Z = {"L": cell(3, 1), "rev": cell(5, 1), "life": cell(0, 1), "deck": cell(6, 0), "trash": cell(6, 1), "don": cell(0, 2)}
        for i in range(5): Z[f"c{i+1}"] = cell(i + 1, 0)
    big = ("synchro", "link", "xyz", "fusion")
    SND = {"summon": ("hit", .30), "ritual": ("hit", .55), "synchro": ("hit", .55), "link": ("hit", .55), "fusion": ("hit", .55), "xyz": ("hit", .6), "search": ("pop", .35), "place": ("stamp", .35), "pend": ("stamp", .4), "banish": ("whoosh", .4)}
    lines, cards, fx, sfx, hand, where = [], {}, [], [], [], {}
    st = dict(order=0, backs=0); t, prev = (.35 if LG else .1), None

    def key(c, f, z, how, pos=None):
        st["order"] += 1; x, yy = pos or Z[z]; cards.setdefault(c, []).append(dict(f=f, x=x, y=yy, z=z, how=how or "", o=st["order"]))

    def rehand(f, new=None, how=None):
        n = len(hand); step = min(G["hdx"], G["hw"] / max(1, n))
        for i, c in enumerate(hand): key(c, f, "hand", how if c == new else "slide", (G["hx"] + (i - (n - 1) / 2) * step, G["hy"]))

    def move(c, z, how, f):
        was = where.get(c); pos = None
        if z.startswith("mat:"): pos, z = Z[z[4:]], "mat"
        if was == "hand": hand.remove(c)
        where[c] = z
        if z == "hand": hand.append(c); rehand(f, c, how)
        else:
            key(c, f, z, how, pos)
            if was == "hand": rehand(f)
    for i, (l, v) in enumerate(zip(d[ver]["lines"], V)):
        if prev and l["s"] != prev: t += .75 if LG else .12; sfx.append((t - .45, "whoosh", .35))
        if LG and l["text"].startswith("Step" if y else "Turn"): t += .25
        prev = l["s"]; f0 = round(t * FPS); W = v["words"]

        def at(k):
            if isinstance(k, (int, float)): return round((t + k * v["dur"]) * FPS)
            return next(round((t + a) * FPS) for w, a, b in W if rules.norm(w).startswith(rules.norm(k)))
        for m in l.get("moves", []):
            f, a = at(m[0]), m[1]
            if a == "reset":
                for c in list(where): key(c, f, "off", "slide", (-400, G["rows"][1]))
                where.clear(); hand.clear()
                if y:
                    if LG:
                        for b in range(4): move(f"B{b}", "hand", "search", f)
                else:
                    move("LDR", "L", "summon", f)
                    for c in m[2]: move(c, "hand", "search", f)
            elif a == "glow": fx.append(dict(f=f, k="glow", c=m[2]))
            elif a == "zone": fx.append(dict(f=f, k="zone", x=Z[m[2]][0], y=Z[m[2]][1]))
            elif a == "warn": fx.append(dict(f=f, k="warn")); sfx.append((f / FPS, "buzz", .16))
            elif a == "don": fx.append(dict(f=f, k="don", n=m[2], r=m[3])); sfx.append((f / FPS, "stamp" if m[3] else "pop", .3))
            elif a == "chain":
                fx.append(dict(f=f, k="chain", n=m[2], c=m[3]))
                if m[2]: sfx.append((f / FPS, "ding", .25))
            elif a == "boom": fx.append(dict(f=f, k="boom")); sfx.append((f / FPS, "hit", .9))
            elif a == "draw":
                for q in range(m[2]): move(f"D{st['backs']}", "hand", "search", f + q * 6); sfx.append(((f + q * 6) / FPS, "pop", .35)); st["backs"] += 1
                if y and m[2] == 2 and "discard" in l["text"]: move(f"D{st['backs']-1}", "gy", None, f + 40); cards[f"D{st['backs']-1}"][-1]["o"] = 0   # the unknown discard lies under the pile
            else:
                how = m[3] if len(m) > 3 else None
                move(a, m[2], how, f)
                if rules.back(a) and m[2] in ("gy", "trash"): cards[a][-1]["o"] = 0
                if how: sfx.append((f / FPS + (.12 if how in big + ("summon",) else 0),) + SND[how])
        end = t + v["dur"]
        L = dict(s=l["s"], f=f0, e=round(end * FPS), text=l["text"], words=[[w, round((t + a) * FPS, 1), round((t + b) * FPS, 1)] for w, a, b in W], spot=l.get("spot") or None, label=l.get("label", ""), view=l["view"], file=v["file"], t=t)
        for k in ("warn", "heads", "hl"):
            if l.get(k) is not None: L[k] = l[k]
        lines.append(L); t = end + (.30 if LG else .16)
    total = round((t + (1.6 if LG else 1.0)) * FPS)
    for a, b in zip(lines, lines[1:]): a["n"] = b["f"] - 2
    lines[-1]["n"] = total
    bg = dict(d[ver].get("bg") or {}); bg.setdefault("main", d[ver]["end"][0] if d[ver]["end"][0] != "LDR" else d[ver]["end"][1])
    p = dict(e=ver, game=d["game"], W=1920 if LG else 1080, H=1080 if LG else 1920, total=total, lines=lines, cards=cards, fx=fx, G=G, Z={k: list(v) for k, v in Z.items()}, sections=d[ver]["sections"],
             end=d[ver]["end"], col=prop(d, ver), bg=bg, results=d["results"], recap=d[ver].get("recap") or {}, life=d.get("life", 5))
    json.dump(p, open(f"{OUT}/{ver}.json", "w"), ensure_ascii=False)

    def load(q):
        a, s = sf.read(q); a = a if a.ndim == 1 else a.mean(1); n = int(len(a) * SR / s); return np.interp(np.arange(n) / SR, np.arange(len(a)) / s, a)
    mix = np.zeros(int((total / FPS + .1) * SR))

    def add(at, a, g):
        s = max(0, int(at * SR)); a = a[:len(mix) - s]; mix[s:s + len(a)] += a * g
    for l in lines: add(l["t"], load(f"{PUB}/{l['file']}"), .8)
    subprocess.run([sys.executable, HERE + "/sounds.py"], check=True, stdout=subprocess.DEVNULL)
    s_ = {n: load(f"{PUB}/run/{n}.wav") for n in ("hit", "pop", "whoosh", "stamp", "buzz", "ding")}; last = {}
    for at_, n, g in sorted(sfx):
        if at_ - last.get(n, -9) < .09: continue
        last[n] = at_; add(at_, s_[n], g * .45)
    room = load(PUB + "/run/room.wav"); add(0, np.tile(room, int(np.ceil(len(mix) / len(room)))), 1)
    mix /= max(1, np.abs(mix).max() / .95); sf.write(f"{OUT}/{ver}.wav", np.stack([mix, mix], 1), SR, subtype="PCM_24")
    log(ver, total, "frames", round(total / FPS, 1), "s")
    return p


# ---------------------------------------------------------------- two machines, one video
class Work:
    """Small shelf on GitHub (release "combo-work") where the two machines leave files for each other."""
    def __init__(self, tag):
        from common import REPO, api
        self.api, self.repo, self.tag = api, REPO, tag

    def rel(self):
        import urllib.error
        for n in range(4):
            try:
                return self.api("GET", f"/repos/{self.repo}/releases/tags/combo-work")
            except urllib.error.HTTPError as e:
                if e.code != 404: raise
            try:
                return self.api("POST", f"/repos/{self.repo}/releases", {"tag_name": "combo-work", "name": "Work files", "body": "Work files of the weekly build, emptied by itself.", "prerelease": True})
            except urllib.error.HTTPError:      # the other machine made it a moment ago
                time.sleep(3 + n)
        raise RuntimeError("no work shelf")

    def files(self):
        return {a["name"][len(self.tag) + 1:]: a for a in self.api("GET", f"/repos/{self.repo}/releases/{self.rel()['id']}/assets?per_page=100") if a["name"].startswith(self.tag + "-") and a["state"] == "uploaded"}

    def put(self, path, name):
        if name in self.files():
            self.api("DELETE", self.files()[name]["url"])
        self.api("POST", f"https://uploads.github.com/repos/{self.repo}/releases/{self.rel()['id']}/assets?name={self.tag}-{name}", raw_body=open(path, "rb").read(), ctype="application/octet-stream", timeout=900)
        log("left for the other machine:", name)

    def take(self, name, path, minutes):
        end = time.time() + minutes * 60
        while time.time() < end:
            f = self.files()
            if name in f:
                open(path, "wb").write(get(f[name]["browser_download_url"], raw=True)); log("got", name); return path
            if "failed" in f:
                raise SystemExit("the other machine stopped")
            time.sleep(15)
        raise SystemExit("waited %d minutes for %s" % (minutes, name))

    def clean(self):
        """Our own files, and whatever an older failed run left behind."""
        old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for a in self.api("GET", f"/repos/{self.repo}/releases/{self.rel()['id']}/assets?per_page=100"):
            if a["name"].startswith(self.tag + "-") or a["created_at"] < old:
                self.api("DELETE", a["url"])


def pack(z, items):
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as h:
        for p, n in items: h.write(p, n)


def part(ver, out, a, b):
    t = time.time(); subprocess.run(["node", "render.mjs", "part", f"out/{ver}.json", out, str(a), str(b)], cwd=HERE, check=True); log("drew frames %d-%d in %.0f s" % (a, b, time.time() - t))


# ---------------------------------------------------------------- thumbnail + checks
def thumb(d, path):
    """The approved thumbnail: big yellow word, white words, three cards, blurred art behind."""
    from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont
    W, H = 1280, 720; L, C, R = d["thumb"]["cards"]; shade = "#7a28c8" if d["game"] == "ygo" else "#0a56c8"
    im = lambda k: Image.open(f"{PUB}/cards/{k}.jpg").convert("RGB")
    c = im(C); bw = 1400; b = c.resize((bw, round(bw * c.height / c.width))); y0 = int(b.height * .22)
    base = ImageEnhance.Brightness(b.crop((60, y0, 60 + W, y0 + H)).filter(ImageFilter.GaussianBlur(26))).enhance(.42).convert("RGBA")

    def put(k, h, cx, cy, rot):
        a = im(k); w = round(h * a.width / a.height); a = a.resize((w, h), Image.LANCZOS).convert("RGBA")
        m = Image.new("L", (w * 2, h * 2), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), radius=h * .06, fill=255); a.putalpha(m.resize((w, h), Image.LANCZOS))
        a = a.rotate(rot, Image.BICUBIC, expand=True); x, y = round(cx - a.width / 2), round(cy - a.height / 2)
        for col, blur, op in (((0, 0, 0), 22, .85),) + ((((255, 210, 63), 14, .38),) if rot == 0 else ()):
            g = Image.new("L", (W, H), 0); g.paste(a.getchannel("A"), (x, y + (10 if col == (0, 0, 0) else 0))); g = g.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * op))
            base.paste(Image.new("RGBA", (W, H), col + (255,)), (0, 0), g)
        base.alpha_composite(a, (max(0, x), max(0, y))) if x + a.width <= W else base.paste(a.crop((0, 0, W - x, a.height)), (x, y), a.crop((0, 0, W - x, a.height)))
    y = d["game"] == "ygo"
    put(L, 470 if y else 410, 815 if y else 800, 355 if y else 408, -7); put(R, 470 if y else 410, 1160 if y else 1165, 352 if y else 412, 7); put(C, 560, 951 if y else 975, 410 if y else 380, 0)
    dr = ImageDraw.Draw(base); f = lambda s: ImageFont.truetype(PUB + "/fonts/Anton-Regular.ttf", s)
    rows = [(d["thumb"]["big"], "#ffd23f", 196)] + [(s, "#ffffff", 168 if len(d["thumb"]["small"]) == 1 else 152) for s in d["thumb"]["small"]]
    fit = [(s, c_, next(z for z in range(z0, 40, -4) if dr.textlength(s, font=f(z)) <= 565)) for s, c_, z0 in rows]
    hs = [int(z * .86) for _, _, z in fit]; yy = (H - sum(hs) - 16 * (len(hs) - 1)) // 2 + 60
    for (s, c_, z), h in zip(fit, hs):
        x = 56; dr.text((x + 9, yy + h + 9), s, font=f(z), fill=shade, stroke_width=11, stroke_fill=shade, anchor="ls"); dr.text((x, yy + h), s, font=f(z), fill=c_, stroke_width=11, stroke_fill="#000", anchor="ls"); yy += h + 16
    base.convert("RGB").save(path, quality=92)


def linecheck(video, ver):
    """Every line cut out of the finished video, heard on its own, compared with the script."""
    import soundfile as sf
    L = json.load(open(f"{OUT}/{ver}.json"))["lines"]
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vn", "-ar", "16000", "-ac", "1", t + "/a.wav"], check=True); a, _ = sf.read(t + "/a.wav")

        def one(i):
            l = L[i]; q = f"{t}/{i}.wav"; sf.write(q, a[int((l["f"] / 30 - .12) * 16000) if l["f"] > 4 else 0:int((l["e"] / 30 + .15) * 16000)], 16000); h = whisper(q)
            glue = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())       # letters only: "elf note" = "elfnote"
            return difflib.SequenceMatcher(None, glue(l["text"]), glue(h), autojunk=False).ratio(), l["text"], h
        with ThreadPoolExecutor(2) as ex: r = list(ex.map(one, range(len(L))))
    avg = sum(x[0] for x in r) / len(r); log("finished video, line by line: %d lines, average %.2f" % (len(r), avg))
    for s, x, h in r:
        if s < .7: log("  %.2f %s\n       > %s" % (s, x, h))
    return avg, [x for s, x, _ in r if s < .4]


def master(video, ver):
    from common import master_problems
    spec, bad = master_problems(video, 90.5 if ver == "short" else 780)
    return spec, [b for b in bad if not (ver == "long" and b == "not 1080x1920" and spec.startswith("1920x1080"))]


def chapters(d):
    p = json.load(open(OUT + "/long.json")); out, seen = [], set()
    for l in p["lines"]:
        if l["s"] not in seen:
            seen.add(l["s"]); s = 0 if not out else int(l["f"] / 30); out.append("%d:%02d %s" % (s // 60, s % 60, d["texts"]["long"]["chapters"][l["s"]]))
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--script", required=True); ap.add_argument("--ver", choices=["long", "short"], required=True); ap.add_argument("--out", default="out/video.mp4")
    ap.add_argument("--role", choices=["all", "lead", "help"], default="all"); ap.add_argument("--run", default="mac"); ap.add_argument("--cards", help="folder with cards already sharpened (Mac tests)"); ap.add_argument("--stop", help="voice = stop after the voice and timeline")
    a = ap.parse_args(); T0 = time.time(); lap = lambda s: log("[%4.1f min] %s" % ((time.time() - T0) / 60, s))
    d = json.load(open(a.script, encoding="utf-8")); g, ver = d["game"], a.ver
    os.makedirs(OUT, exist_ok=True); os.makedirs(PUB + "/cards", exist_ok=True); folder = a.cards or OUT + "/hd"
    used, old = rules.memory(g); used = [u for u in used if u["date"] != d["date"]] if ver == "short" or os.environ.get("DRY_RUN") == "1" else used
    wrong, doubt, real = rules.check(d, None, used, old if ver == "long" else ())
    log("script check:", wrong or "ok", "| doubts:", doubt or "none")
    if wrong: raise SystemExit("the script is not right: " + "; ".join(wrong)[:600])
    keep = needed(d, [ver]); small = dict(d, cards={k: c for k, c in d["cards"].items() if k in keep}); sreal = {k: v for k, v in real.items() if k in keep}
    W = Work("%s-%s-%s" % (a.run, g, ver)) if a.role != "all" else None
    if a.role == "help":
        try:
            quick = sharpen(small, sreal, folder); lap("cards sharpened, %d only quickly" % quick)
            json.dump({"quick": quick}, open(folder + "/info.json", "w"))
            pack(OUT + "/cards.zip", [(f"{folder}/{n}", n) for n in os.listdir(folder) if n.endswith((".jpg", "info.json"))]); W.put(OUT + "/cards.zip", "cards.zip")
            looks(small, folder); W.take("line.json", f"{OUT}/{ver}.json", 30); total = json.load(open(f"{OUT}/{ver}.json"))["total"]
            part(ver, OUT + "/b.mp4", total // 2, total - 1); W.put(OUT + "/b.mp4", "b.mp4"); lap("second half done")
        except BaseException:
            open(OUT + "/failed", "w").write("x"); W.put(OUT + "/failed", "failed"); raise
        return
    try:
        lead(a, d, ver, small, sreal, folder, W, doubt, lap)
    except BaseException:
        if W:
            open(OUT + "/failed", "w").write("x"); W.put(OUT + "/failed", "failed")
        raise


def lead(a, d, ver, small, sreal, folder, W, doubt, lap):
    V, missed = voice(d, ver); lap("voice done"); p = timeline(d, ver, V)
    if a.stop == "voice": return
    quick = 0
    if a.role == "lead":
        W.put(f"{OUT}/{ver}.json", "line.json"); os.makedirs(folder, exist_ok=True)
        zipfile.ZipFile(W.take("cards.zip", OUT + "/cards.zip", 40)).extractall(folder); quick = json.load(open(folder + "/info.json"))["quick"]
    elif not a.cards:
        quick = sharpen(small, sreal, folder)
    lap("cards ready"); looks(small, folder)
    if a.role == "lead":
        part(ver, OUT + "/a.mp4", 0, p["total"] // 2 - 1); W.take("b.mp4", OUT + "/b2.mp4", 25)
        open(OUT + "/list.txt", "w").write(f"file '{OUT}/a.mp4'\nfile '{OUT}/b2.mp4'\n"); src = OUT + "/list.txt"
    else:
        part(ver, OUT + "/a.mp4", 0, p["total"] - 1); src = OUT + "/a.mp4"
    lap("picture done"); subprocess.run(["node", "render.mjs", "join", src, f"out/{ver}.wav", os.path.abspath(a.out)], cwd=HERE, check=True); lap("video done")
    spec, bad = master(a.out, ver); avg, low = linecheck(a.out, ver); log(spec)
    if bad: raise SystemExit("video: " + ", ".join(bad))
    if abs(float(spec.split(" · ")[2][:-2]) - p["total"] / 30) > .5: raise SystemExit("the video is not as long as it should be")
    hold = list(doubt) + (["names not heard right: " + ", ".join(missed)] if missed else []) + (["the voice is not clear"] if avg < .75 or low else []) + (["%d cards only quickly sharpened" % quick] if quick else [])
    t = d["texts"][ver]; info = dict(deck=d["deck"], voice=VOICE, first_lines=[x[k].split("\n")[0].strip() for x in d["texts"].values() for k in ("ig", "th", "x", "tt")], hold=hold, texts=t, seconds=round(p["total"] / 30, 1))
    if ver == "long":
        thumb(d, OUT + "/thumb.jpg"); t["yt_desc"] = t["yt_desc"].replace("{chapters}", chapters(d))
    json.dump(info, open(OUT + "/info.json", "w"), indent=1, ensure_ascii=False)
    if W: W.clean()
    lap("all done" + (", ON HOLD: " + "; ".join(hold) if hold else ""))


if __name__ == "__main__":
    main()
