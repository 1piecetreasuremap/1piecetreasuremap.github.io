"""Draws the social pictures as HTML pages and photographs them with a headless browser.

Free tools only: Playwright with Chromium. If they are missing, render() returns False and
social.py falls back to its simpler pictures.
"""
import html
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.abspath(os.path.join(HERE, "..", "assets", "fonts"))
UP, DOWN = "#2fb36a", "#e0453c"

CSS = """
@font-face { font-family: Rye; src: url("file://%(f)s/Rye-Regular.ttf"); }
@font-face { font-family: Kreon; src: url("file://%(f)s/Kreon.ttf"); font-weight: 300 700; }
* { box-sizing: border-box; margin: 0; }
html, body { width: 1080px; height: 1350px; overflow: hidden; }
body { font-family: Kreon, serif; color: #2e1b0d; position: relative;
  background: radial-gradient(120%% 80%% at 50%% 38%%, #135468 0%%, #0a3343 45%%, #04141c 100%%); }
.grain { position: absolute; inset: 0; opacity: .35; mix-blend-mode: overlay;
  background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='300' height='300'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='3'/></filter><rect width='300' height='300' filter='url(%%23n)'/></svg>"); }
.waves { position: absolute; inset: 0; opacity: .18;
  background: repeating-linear-gradient(176deg, transparent 0 58px, rgba(220,241,234,.5) 58px 60px, transparent 60px 120px); }
.rays { position: absolute; left: 50%%; top: 47%%; width: 1500px; height: 1500px; margin: -750px 0 0 -750px; border-radius: 50%%;
  background: repeating-conic-gradient(var(--glow) 0 6deg, transparent 6deg 15deg); opacity: .16;
  -webkit-mask: radial-gradient(circle, #000 0, #000 22%%, transparent 62%%); }
.frame { position: absolute; inset: 18px; border-radius: 18px; padding: 4px;
  background: linear-gradient(135deg, #fbe7a0, #c8902e 30%%, #fff1bf 50%%, #b07a22 72%%, #f4d27a);
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0); -webkit-mask-composite: xor; mask-composite: exclude; }
.frame2 { position: absolute; inset: 34px; border-radius: 12px; border: 1.5px solid rgba(244,210,122,.55); }
.gold { background: linear-gradient(180deg, #fff3c4 0%%, #f6cf62 38%%, #c58a22 62%%, #f9dc84 100%%);
  -webkit-background-clip: text; color: transparent; filter: drop-shadow(0 4px 0 #3a1f08) drop-shadow(0 10px 18px rgba(0,0,0,.55)); }
.head { position: absolute; top: 62px; left: 0; right: 0; text-align: center; }
.head h1 { font: 400 92px/1 Rye; letter-spacing: 3px; }
.head p { margin-top: 14px; font: 600 30px Kreon; color: #f2d9a2; letter-spacing: 4px; text-transform: uppercase; }
.foot { position: absolute; bottom: 52px; left: 90px; right: 90px; text-align: center; font: 400 21px/1.35 Kreon; color: rgba(220,241,234,.72); }
.tag { width: 230px; border-radius: 14px; background: linear-gradient(#fbecc5, #e6c27c); border: 4px solid #2e1b0d;
  box-shadow: 0 10px 0 rgba(0,0,0,.35), 0 18px 30px rgba(0,0,0,.45); text-align: center; overflow: hidden; }
.tag b { display: block; font: 400 30px Rye; color: #fff; padding: 9px 0 7px; letter-spacing: 2px; }
.tag .v { font: 400 46px/1.1 Rye; padding: 12px 6px 2px; white-space: nowrap; }
.tag small { display: block; font: 600 22px Kreon; color: #7a4e20; padding-bottom: 10px; }
.ribbon { position: relative; display: inline-block; font: 400 104px/1 Rye; color: #fff; padding: 14px 70px 18px;
  background: var(--glow); border: 5px solid #2e1b0d; border-radius: 10px; transform: rotate(-2deg);
  box-shadow: 0 10px 0 #2e1b0d, 0 22px 40px rgba(0,0,0,.5); text-shadow: 0 4px 0 rgba(0,0,0,.35); }
.coin { position: absolute; width: 112px; height: 112px; border-radius: 50%%; display: grid; place-items: center;
  font: 400 50px Rye; color: #3a1f08; border: 5px solid #3a1f08;
  background: radial-gradient(circle at 35%% 30%%, #fff6cf, #f2c04f 45%%, #b07a22); box-shadow: 0 8px 18px rgba(0,0,0,.55); }
"""


def page(body, glow="#f2bb45"):
    return ("<!doctype html><html><head><meta charset='utf-8'><style>" + CSS % {"f": FONTS} + "</style></head>"
            "<body style='--glow:%s'><div class='rays'></div><div class='waves'></div><div class='grain'></div>"
            "<div class='frame'></div><div class='frame2'></div>%s</body></html>" % (glow, body))


def esc(text):
    return html.escape(str(text), quote=True)


def money(v):
    return "${:,.2f}".format(v)


def _vsize(text):
    return 46 if len(text) <= 7 else 38 if len(text) <= 9 else 31


def card_html(r, rank, then_day, now_day, img):
    glow = UP if r["percent"] > 0 else DOWN
    pct = "%+d%%" % round(r["percent"])
    name = esc(r["name"]) + (" <span style='opacity:.65'>· %s</span>" % esc(r["number"]) if r["number"] else "")
    pic = ("<img src='%s' style='height:640px;border-radius:22px;display:block;filter:saturate(1.15) contrast(1.06);"
           "box-shadow:0 0 0 8px #f2bb45,0 0 0 12px #2e1b0d,0 0 90px 10px %s,0 30px 60px rgba(0,0,0,.6)'>" % (esc(img), glow)
           if img else "<div style='width:460px;height:640px;border-radius:22px;background:#f2d9a2'></div>")
    body = """
<div class='head'><h1 class='gold'>MARKET WATCH</h1><p>One Piece TCG · %s → %s</p></div>
<div style='position:absolute;top:262px;left:0;right:0;display:flex;justify-content:center'>
  <div style='position:relative;transform:rotate(-2.5deg)'>%s<div class='coin' style='left:-42px;top:-36px'>%d</div></div>
</div>
<div style='position:absolute;top:925px;left:0;right:0;text-align:center'>
  <div style='display:inline-block;max-width:900px;padding:10px 34px;border-radius:12px;background:linear-gradient(#fbecc5,#e6c27c);
   border:4px solid #2e1b0d;font:700 36px Kreon;white-space:nowrap;overflow:hidden;text-overflow:ellipsis'>%s</div>
</div>
<div style='position:absolute;top:1010px;left:70px;right:70px;display:flex;align-items:center;justify-content:space-between'>
  <div class='tag'><b style='background:#6b5236'>THEN</b><div class='v' style='font-size:%dpx'>%s</div><small>%s</small></div>
  <div class='ribbon'>%s</div>
  <div class='tag'><b style='background:%s'>NOW</b><div class='v' style='font-size:%dpx'>%s</div><small>%s</small></div>
</div>
<div class='foot'>Card image © Eiichiro Oda/Shueisha, Toei Animation, Bandai. Prices: TCGplayer market via TCGCSV, a guide, not buying advice. Fan-made, not affiliated.</div>
""" % (esc(then_day), esc(now_day), pic, rank, name, _vsize(money(r["before"])), money(r["before"]), esc(then_day), pct, glow, _vsize(money(r["now"])), money(r["now"]), esc(now_day))
    return page(body, glow)


def cover_html(up, down, then_day, now_day, img_for):
    def row(label, rows, color):
        if not rows:
            return ""
        cards = "".join("""<div style='width:205px;text-align:center'>
  <div style='height:286px;display:flex;align-items:center;justify-content:center'>%s</div>
  <div style='margin-top:14px;display:inline-block;font:400 40px Rye;color:#fff;background:%s;border:3px solid #2e1b0d;border-radius:10px;padding:4px 14px'>%+d%%</div>
  <div style='margin-top:8px;font:600 21px Kreon;color:#f2d9a2;white-space:nowrap;overflow:hidden;text-overflow:ellipsis'>%s</div></div>"""
                        % ((("<img src='%s' style='max-height:286px;max-width:205px;border-radius:12px;box-shadow:0 0 0 4px #f2bb45,0 0 40px %s,0 14px 26px rgba(0,0,0,.6)'>"
                             % (esc(img_for(r)), color)) if img_for(r) else ""), color, round(r["percent"]), esc(r["name"])) for r in rows)
        return ("<div style='margin-top:26px'><div style='font:400 44px Rye;color:#f2bb45;margin-left:96px;letter-spacing:2px;text-shadow:0 3px 0 #2e1b0d'>%s</div>"
                "<div style='display:flex;justify-content:center;gap:24px;margin-top:16px'>%s</div></div>" % (label, cards))
    body = """
<div class='head'><h1 class='gold' style='font-size:84px'>MARKET WATCH</h1><p>Daily · %s → %s</p></div>
<div style='position:absolute;top:240px;left:0;right:0'>%s%s</div>
<div class='foot'>Swipe for every card →<br>Card images © Eiichiro Oda/Shueisha, Toei Animation, Bandai. Fan-made, not affiliated.</div>
""" % (esc(then_day), esc(now_day), row("BIGGEST RISERS", up, UP), row("BIGGEST DROPS", down, DOWN))
    return page(body)


def product_html(product):
    pic = ("<img src='%s' style='height:600px;max-width:820px;object-fit:contain;filter:drop-shadow(0 0 60px rgba(242,187,69,.55)) drop-shadow(0 30px 40px rgba(0,0,0,.6))'>"
           % esc(product["img"])) if product.get("img") else ""
    chips = "".join("<span style='font:700 28px Kreon;padding:8px 22px;border-radius:30px;border:3px solid #2e1b0d;background:%s;color:%s'>%s</span>" % c
                    for c in ([("#e0453c", "#fff", "PREMIUM BANDAI")] if product.get("premium") else [])
                    + ([("linear-gradient(#fbecc5,#e6c27c)", "#2e1b0d", "Release: " + esc(product["date"]))] if product.get("date") else []))
    body = """
<div class='head'><h1 class='gold' style='font-size:96px'>NEW PRODUCT</h1><p>On the official One Piece Card Game site</p></div>
<div style='position:absolute;top:250px;left:0;right:0;height:620px;display:flex;align-items:center;justify-content:center'>%s</div>
<div style='position:absolute;top:900px;left:80px;right:80px;text-align:center'>
  <div style='font:400 50px/1.15 Rye;color:#fbecc5;text-shadow:0 4px 0 #2e1b0d,0 10px 24px rgba(0,0,0,.6)'>%s</div>
  <div style='margin-top:26px;display:flex;gap:16px;justify-content:center'>%s</div>
</div>
<div class='foot'>Details on the official One Piece Card Game site. Product image © Bandai. Fan-made, not affiliated.</div>
""" % (pic, esc(product["title"]), chips)
    return page(body)


def _browser():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
        return True
    except ImportError:
        pass
    try:  # free tools, installed only when a picture is needed
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "playwright==1.48.0"], check=True, timeout=300)
        subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True, timeout=600)
        return True
    except Exception:
        return False


def _sharpen(pages, budget=150):  # the bot run has 10 minutes in all
    """Every picture on the slides, upscaled 2x with Upscayl (weekly/card3d.py) before the photo is taken (owner,
    2026-12-17: "make sure that everything get's upscale that has pictures"). Stays within a time budget and keeps the
    original picture for anything that fails, so a post is never late or empty because of it."""
    import re
    import time
    import urllib.request
    t0 = time.time()
    urls = []
    for doc in pages:
        for u in re.findall(r"""(?:src=['"]|url\(['"]?)((?:https?|file)://[^'")\s]+?\.(?:jpe?g|png|webp)(?:\?[^'")\s]*)?)""", doc, re.I):
            if u not in urls:
                urls.append(u)
    if not urls:
        return pages
    try:
        sys.path.insert(0, os.path.join(HERE, "..", "weekly"))
        import card3d
        d = os.path.join(tempfile.gettempdir(), "slide-pics")
        os.makedirs(d, exist_ok=True)
        local = {}
        for i, u in enumerate(urls):
            if time.time() - t0 > budget / 3:
                break
            ext = os.path.splitext(u.split("?")[0])[1].lower() or ".jpg"
            f = os.path.join(d, "%02d-%s%s" % (i, abs(hash(u)) % 10 ** 8, ext))
            try:
                if u.startswith("file://"):
                    import shutil
                    shutil.copy(u[7:], f)
                else:
                    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
                    open(f, "wb").write(urllib.request.urlopen(req, timeout=30).read())
                local[u] = f
            except Exception:
                continue
        done, failed = card3d.upscale_files(d, [os.path.basename(f) for f in local.values()], timeout=max(30, budget - (time.time() - t0)))
        quick, ok_quick = 0, set()
        for r in failed:  # the AI ran out of time: a quick sharp 2x instead, so every picture is enlarged (2026-12-17)
            try:
                from PIL import Image, ImageFilter
                f = os.path.join(d, r)
                with Image.open(f) as im:
                    big = im.convert("RGB").resize((im.width * 2, im.height * 2), Image.LANCZOS)
                big.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2)).save(f, quality=95) if f.lower().endswith((".jpg", ".jpeg")) else \
                    big.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2)).save(f)
                quick += 1
                ok_quick.add(r)
            except Exception:
                pass
        print("Slides: %d picture(s) upscaled by AI, %d by the quick 2x%s" % (done, quick, ", %d kept as they were" % (len(failed) - quick) if len(failed) > quick else ""))
        failed = [r for r in failed if r not in ok_quick]
        bad = {os.path.join(d, r) for r in failed}
        swap = {u: "file://" + f for u, f in local.items() if f not in bad}
        out = []
        for doc in pages:
            for u, f in swap.items():
                doc = doc.replace(u, f)
            out.append(doc)
        return out
    except Exception as e:
        print("Slides: pictures not upscaled (%s), using the originals" % e)
        return pages


LOCAL_ONLY = re.compile(r"https://(?:www|en)\.onepiece-cardgame\.com/images/[^'\"\s)]+")


def _local_pictures(pages):
    """Bandai's card list pictures refuse to show inside another page (cross-origin-resource-policy: same-site,
    2026-12-21): download them once and draw from the local copy. The source link itself stays in the post data."""
    import hashlib
    import urllib.request
    urls = sorted({u for doc in pages for u in LOCAL_ONLY.findall(doc)})
    if not urls:
        return pages, []
    folder = os.path.join(FONTS, "pics")
    os.makedirs(folder, exist_ok=True)
    swap, made = {}, []
    for u in urls:
        f = os.path.join(folder, hashlib.md5(u.encode()).hexdigest() + os.path.splitext(u.split("?")[0])[1])
        req = urllib.request.Request(u, headers={"User-Agent": "TreasureMapSpoilerScanner/1.0 (fan community bot)"})
        with urllib.request.urlopen(req, timeout=40) as r, open(f, "wb") as h:
            h.write(r.read())
        swap[u], made = "file://" + f, made + [f]
    out = []
    for doc in pages:
        for u, f in swap.items():
            doc = doc.replace(html.escape(u, quote=True), f).replace(u, f)
        out.append(doc)
    return out, made


def render(pages, paths, size=(1080, 1350)):
    """Photographs each HTML page into the matching JPEG path. False if the browser is missing."""
    if not _browser():
        return False
    pages, local = _local_pictures(list(pages))
    try:
        return _render(pages, paths, size)
    finally:
        for f in local:
            try:
                os.remove(f)
            except OSError:
                pass


def _render(pages, paths, size):
    pages = _sharpen(list(pages))
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        tab = browser.new_page(viewport={"width": size[0], "height": size[1]})
        for doc, path in zip(pages, paths):
            with tempfile.NamedTemporaryFile("w", suffix=".html", dir=FONTS, delete=False, encoding="utf-8") as h:
                h.write(doc)
            try:
                tab.goto("file://" + h.name, wait_until="networkidle", timeout=60000)
                tab.evaluate("document.fonts.ready")
                broken = tab.evaluate("""async () => {
                    const urls = [...document.images].map(i => i.currentSrc || i.src);
                    for (const el of document.querySelectorAll('*')) {
                        const m = getComputedStyle(el).backgroundImage.match(/url\\(["']?(.*?)["']?\\)/);
                        if (m && !m[1].startsWith('data:')) urls.push(m[1]);
                    }
                    const bad = [];
                    for (const u of urls) {
                        const ok = await new Promise(res => { const im = new Image(); im.onload = () => res(im.naturalWidth > 50); im.onerror = () => res(false); im.src = u; });
                        if (!ok) bad.push(u);
                    }
                    return bad;
                }""")
                if broken:  # never post a slide with an empty card (rule, 2026-12-06)
                    raise RuntimeError("a picture did not load: %s" % broken[0][:120])
                tab.screenshot(path=path, type="jpeg", quality=92)
            finally:
                os.remove(h.name)
        browser.close()
    return True


# ---------- other looks, picked with STYLE ----------

PAPER = (".paper { background: var(--paper, #e9d3a4) url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='400' height='400'>"
         "<filter id='p'><feTurbulence type='fractalNoise' baseFrequency='.035' numOctaves='5'/><feColorMatrix values='0 0 0 0 .45  0 0 0 0 .3  0 0 0 0 .12  0 0 0 .55 0'/></filter>"
         "<rect width='400' height='400' filter='url(%23p)'/></svg>\"); }")


def _bare(body, extra=""):
    return ("<!doctype html><html><head><meta charset='utf-8'><style>" + CSS % {"f": FONTS} + extra + "</style></head><body>%s</body></html>" % body)


def wanted_html(r, rank, then_day, now_day, img):
    up = r["percent"] > 0
    pic = "<img src='%s' style='height:600px;display:block;border:6px solid #3b2410;filter:sepia(.18) contrast(1.05)'>" % esc(img) if img else ""
    body = """
<div class='paper' style='position:absolute;inset:0'></div>
<div style='position:absolute;inset:0;box-shadow:inset 0 0 180px rgba(70,35,5,.75)'></div>
<div style='position:absolute;inset:40px;border:5px solid #3b2410;outline:2px solid #3b2410;outline-offset:-14px'></div>
<div style='position:absolute;top:62px;left:0;right:0;text-align:center;color:#3b2410'>
  <div style='font:400 150px/1 Rye;letter-spacing:10px'>WANTED</div>
  <div style='font:700 30px Kreon;letter-spacing:12px;margin-top:6px'>ON THE MARKET · #%d</div>
</div>
<div style='position:absolute;top:300px;left:0;right:0;display:flex;justify-content:center'>%s</div>
<div style='position:absolute;top:925px;left:0;right:0;text-align:center;color:#3b2410'>
  <div style='font:400 58px/1.05 Rye'>%s</div>
  <div style='font:700 26px Kreon;letter-spacing:6px;margin-top:6px;opacity:.8'>%s</div>
</div>
<div style='position:absolute;top:1060px;left:90px;right:90px;display:flex;justify-content:space-between;align-items:flex-end;color:#3b2410'>
  <div style='text-align:left'><div style='font:700 24px Kreon;letter-spacing:5px'>BOUNTY %s</div><div style='font:400 50px Rye;text-decoration:line-through;text-decoration-thickness:4px;opacity:.6'>%s</div></div>
  <div style='font:400 70px Rye;color:%s;transform:rotate(-8deg);border:6px solid;padding:0 18px;border-radius:8px'>%+d%%</div>
  <div style='text-align:right'><div style='font:700 24px Kreon;letter-spacing:5px'>BOUNTY %s</div><div style='font:400 64px Rye'>%s</div></div>
</div>
<div style='position:absolute;bottom:58px;left:90px;right:90px;text-align:center;font:600 19px Kreon;color:#5a3a18'>Card image © Eiichiro Oda/Shueisha, Toei Animation, Bandai · TCGplayer market prices via TCGCSV, a guide, not advice · Fan-made, not affiliated</div>
""" % (rank, pic, esc(r["name"]), esc(r["number"]), esc(then_day).upper(), money(r["before"]),
       "#1f7a44" if up else "#a3221c", round(r["percent"]), esc(now_day).upper(), money(r["now"]))
    return _bare(body, PAPER)


def ticker_html(r, rank, then_day, now_day, img):
    up = r["percent"] > 0
    c = "#22d17b" if up else "#ff5a4f"
    pic = "<img src='%s' style='height:720px;border-radius:26px;display:block;filter:saturate(1.15) contrast(1.06);box-shadow:0 40px 80px rgba(0,0,0,.6),0 0 0 1px rgba(255,255,255,.08)'>" % esc(img) if img else ""
    pts = [0, 12, 7, 18, 14, 24, 21, 30] if up else [30, 22, 26, 15, 19, 9, 12, 0]
    path = " ".join("%d,%d" % (i * 60, 120 - v * 3.6) for i, v in enumerate(pts))
    body = """
<div style='position:absolute;inset:0;background:radial-gradient(90%% 60%% at 50%% 30%%,%s33,transparent 60%%),linear-gradient(#0e1116,#07080b)'></div>
<div style='position:absolute;top:70px;left:80px;right:80px;display:flex;justify-content:space-between;align-items:center;color:#9aa3ad;font:600 26px Kreon;letter-spacing:4px'>
  <span>MARKET WATCH</span><span>#%d · %s → %s</span></div>
<div style='position:absolute;top:150px;left:0;right:0;display:flex;justify-content:center'>%s</div>
<div style='position:absolute;top:905px;left:80px;right:80px;color:#fff'>
  <div style='font:700 46px Kreon;white-space:nowrap;overflow:hidden;text-overflow:ellipsis'>%s <span style='color:#9aa3ad;font-weight:400'>%s</span></div>
  <div style='display:flex;align-items:flex-end;justify-content:space-between;margin-top:18px'>
    <div><div style='font:400 130px/1 Kreon;font-weight:700;color:%s'>%+d%%</div>
      <div style='font:600 34px Kreon;color:#cfd6dd;margin-top:14px'>%s <span style='color:#6b747e'>→</span> <b style='color:#fff'>%s</b></div></div>
    <svg width='440' height='130' viewBox='0 0 420 130'><polyline points='%s' fill='none' stroke='%s' stroke-width='7' stroke-linecap='round' stroke-linejoin='round'/></svg>
  </div>
</div>
<div style='position:absolute;bottom:52px;left:80px;right:80px;font:400 19px Kreon;color:#6b747e'>Card image © Eiichiro Oda/Shueisha, Toei Animation, Bandai. TCGplayer market prices via TCGCSV, a guide, not advice. Fan-made, not affiliated.</div>
""" % (c, rank, esc(then_day), esc(now_day), pic, esc(r["name"]), esc(r["number"]), c, round(r["percent"]), money(r["before"]), money(r["now"]), path, c)
    return _bare(body)


def gazette_html(r, rank, then_day, now_day, img):
    up = r["percent"] > 0
    head = ("PRICE SURGE!" if up else "PRICE PLUNGE!") if abs(r["percent"]) >= 25 else ("ON THE RISE" if up else "SLIPPING")
    pic = "<img src='%s' style='height:700px;display:block;filter:saturate(1.15) contrast(1.06);border:3px solid #1d1a16;transform:rotate(%sdeg);box-shadow:8px 10px 0 rgba(0,0,0,.25)'>" % (esc(img), "2" if up else "-2") if img else ""
    body = """
<div class='paper' style='position:absolute;inset:0;--paper:#efe6cf'></div>
<div style='position:absolute;inset:0;box-shadow:inset 0 0 140px rgba(80,60,20,.45)'></div>
<div style='position:absolute;top:56px;left:70px;right:70px;color:#1d1a16;text-align:center'>
  <div style='display:flex;justify-content:space-between;font:700 22px Kreon;letter-spacing:3px;border-bottom:2px solid;padding-bottom:8px'><span>WEEK OF %s</span><span>NO. %d</span><span>ONE PIECE TCG</span></div>
  <div style='font:400 84px/1.05 Rye;margin-top:16px;white-space:nowrap'>The Market Gazette</div>
  <div style='border-top:6px double #1d1a16;border-bottom:2px solid #1d1a16;margin-top:12px;padding:14px 0 12px;font:700 76px/1 Kreon;letter-spacing:2px;color:%s'>%s</div>
</div>
<div style='position:absolute;top:390px;left:70px;right:70px;display:flex;gap:40px;color:#1d1a16'>
  <div style='flex:none'>%s</div>
  <div style='flex:1;font:400 30px/1.4 Kreon;column-rule:1px solid #1d1a16'>
    <div style='font:700 44px/1.1 Kreon'>%s</div><div style='font:700 24px Kreon;letter-spacing:4px;margin:6px 0 22px;opacity:.7'>%s</div>
    <div style='font:400 140px/1 Rye;color:%s'>%+d%%</div>
    <p style='margin-top:24px'>Worth <b>%s</b> on %s, now trading near <b>%s</b> as of %s.</p>
    <p style='margin-top:18px;font-size:22px;opacity:.75'>TCGplayer market prices via TCGCSV. Prices move daily; this is a guide, not advice.</p>
  </div>
</div>
<div style='position:absolute;bottom:56px;left:70px;right:70px;border-top:2px solid #1d1a16;padding-top:10px;text-align:center;font:600 19px Kreon;color:#3b352c'>Card image © Eiichiro Oda/Shueisha, Toei Animation, Bandai · Fan-made, not affiliated</div>
""" % (esc(now_day).upper(), rank, "#1f7a44" if up else "#a3221c", head, pic, esc(r["name"]), esc(r["number"]),
       "#1f7a44" if up else "#a3221c", round(r["percent"]), money(r["before"]), esc(then_day), money(r["now"]), esc(now_day))
    return _bare(body, PAPER)


# ---------- "Hype" look: each slide is built from its own card's art ----------

HYPE = """
@font-face { font-family: Anton; src: url("file://%(f)s/Anton-Regular.ttf"); }
.bg { position:absolute; inset:-80px; background-size:cover; background-position:center 30%%;
  filter: blur(30px) saturate(2) brightness(.78) contrast(1.1); transform: scale(1.15); }
.tint { position:absolute; inset:0; background: linear-gradient(180deg, rgba(5,8,14,.15) 0%%, rgba(5,8,14,.05) 40%%, rgba(5,8,14,.85) 78%%, #05080e 100%%); }
.speed { position:absolute; left:50%%; top:44%%; width:2200px; height:2200px; margin:-1100px; border-radius:50%%;
  background: repeating-conic-gradient(rgba(255,255,255,.16) 0 .7deg, transparent .7deg 4.5deg);
  -webkit-mask: radial-gradient(circle, transparent 0 24%%, #000 46%%, transparent 70%%); }
.dots { position:absolute; inset:0; opacity:.22; background: radial-gradient(circle, #fff 1.3px, transparent 1.6px) 0 0/14px 14px;
  -webkit-mask: linear-gradient(115deg, #000 0%%, transparent 38%%, transparent 64%%, #000 100%%); }
.top { position:absolute; top:44px; left:52px; right:52px; display:flex; justify-content:space-between; align-items:center; }
.chip { font: 400 30px Anton; letter-spacing:1px; color:#fff; background:#0b0f17; border:3px solid #fff; padding:6px 18px 4px; border-radius:8px; text-transform:uppercase; }
.kicker { font: 400 34px Anton; letter-spacing:2px; color: var(--c); text-transform:uppercase; text-shadow: 0 3px 0 #000; }
.mega { position:absolute; left:0; right:0; text-align:center; font: 400 132px/0.88 Anton; text-transform:uppercase; color:#fff; letter-spacing:1px;
  -webkit-text-stroke: 3px #000; paint-order: stroke fill; text-shadow: 6px 6px 0 var(--c), 0 18px 40px rgba(0,0,0,.6); }
.cardwrap { position:absolute; left:50%%; perspective: 1400px; }
.card { position:relative; transform: rotateY(var(--ry, -10deg)) rotateZ(var(--rz, 2deg)); border-radius: 26px; overflow:hidden;
  box-shadow: 0 0 0 6px #fff, 0 0 0 10px #000, 0 50px 90px rgba(0,0,0,.75), 0 0 140px var(--c); }
.card img { display:block; height: var(--h); filter: saturate(1.15) contrast(1.06); }
.price { position:absolute; text-align:center; width:250px; }
.price .l { display:inline-block; font:400 34px Anton; letter-spacing:2px; color:#fff; padding:4px 18px 2px; border:3px solid #000; border-radius:8px 8px 0 0; }
.price .v { font:400 58px/1 Anton; color:#000; background:#fff; border:4px solid #000; border-radius:12px; padding:12px 10px 8px; box-shadow: 6px 6px 0 #000; white-space:nowrap; }
.price .d { margin-top:12px; font:700 22px Kreon; color:#fff; letter-spacing:2px; text-transform:uppercase; text-shadow:0 2px 6px #000; }
.pct { position:absolute; left:0; right:0; text-align:center; }
.pct span { display:inline-block; font:400 150px/0.9 Anton; color:#fff; background: var(--c); padding: 18px 46px 6px; border:6px solid #000;
  transform: skewX(-8deg) rotate(-3deg); box-shadow: 10px 10px 0 #000, 0 0 80px var(--c); }
.name { position:absolute; left:60px; right:60px; text-align:center; font:400 44px/1.1 Anton; color:#fff; letter-spacing:1px; text-transform:uppercase; text-shadow:0 3px 0 #000, 0 0 20px rgba(0,0,0,.8); }
.legal { position:absolute; bottom:22px; left:60px; right:60px; text-align:center; font:400 17px/1.3 Kreon; color:rgba(255,255,255,.6); }
.swipe { font:400 30px Anton; letter-spacing:2px; color:#fff; text-transform:uppercase; }
"""


def _hype(body, color, art):
    return ("<!doctype html><html><head><meta charset='utf-8'><style>" + CSS % {"f": FONTS} + HYPE % {"f": FONTS}
            + "</style></head><body style='--c:%s;background:#05080e'>" % color
            + ("<div class='bg' style=\"background-image:url('%s')\"></div>" % esc(art) if art else "")
            + "<div class='speed'></div><div class='tint'></div><div class='dots'></div>%s</body></html>" % body)


GAME_CHIP = {"op": "OP TCG Market", "ygo": "YGO TCG Market"}
GAME_ART = {"op": "Eiichiro Oda/Shueisha, Toei Animation, Bandai", "ygo": "Studio Dice/SHUEISHA, TV TOKYO, KONAMI"}


def hype_card_html(r, rank, then_day, now_day, img, game="op"):
    up = r["percent"] > 0
    c = "#19d36b" if up else "#ff3b3b"
    big = abs(r["percent"]) >= 25
    word = ("PRICE SURGE" if up else "PRICE CRASH") if big else ("ON THE RISE" if up else "COOLING OFF")
    body = """
<div class='top'><span class='chip'>__CHIP__</span><span class='kicker'>#%d %s</span></div>
<div class='mega' style='top:120px'>%s</div>
<div class='cardwrap' style='top:290px;margin-left:-245px;--h:680px;--ry:%s;--rz:%s'><div class='card'>%s</div></div>
<div class='price' style='left:40px;top:640px'><div class='l' style='background:#5b6270'>THEN</div><div class='v'>%s</div><div class='d'>%s</div></div>
<div class='price' style='right:40px;top:640px'><div class='l' style='background:%s'>NOW</div><div class='v'>%s</div><div class='d'>%s</div></div>
<div class='name' style='top:1000px'>%s <span style='opacity:.6'>%s</span></div>
<div class='pct' style='top:1066px'><span>%+d%%</span></div>
<div style='position:absolute;bottom:70px;left:0;right:0;text-align:center;font:400 30px/1 Anton;letter-spacing:1px;color:#fff;text-shadow:0 2px 8px #000'>SOURCE: TCGPLAYER MARKET PRICE · THIS EXACT PRINTING</div>
<div class='legal'>Card image © __ART__ · Prices via TCGCSV, a guide, not advice · Fan-made, not affiliated</div>
""" % (rank, "RISER" if up else "DROP", word, "-12deg" if up else "12deg", "2deg" if up else "-2deg",
       ("<img src='%s'%s>" % (esc(img), "" if r.get("number") else  # sealed products are wide: keep them card-width,
         " style='width:490px;height:auto;max-height:680px;object-fit:contain;background:#fff'")) if img else "",  # never over the prices (2026-12-17)
       money(r["before"]), esc(then_day), c, money(r["now"]), esc(now_day),
       esc(r["name"]), esc(r["number"]), round(r["percent"]))
    n = len(r["name"]) + len(r["number"]) + 1  # long names shrink to one line so the % banner never covers them
    size = 44 if n <= 50 else max(22, int(44 * 50 / n))
    body = body.replace("<div class='name' style='top:1000px'>", "<div class='name' style='top:%dpx;font-size:%dpx;white-space:nowrap'>" % (1000 + 44 - size, size))
    body = body.replace("<div class='v'>$", "<div class='v' style='font-size:%dpx'>$" % 58, 2)
    for v in (money(r["before"]), money(r["now"])):
        if len(v) > 8:
            body = body.replace("style='font-size:58px'>%s<" % v, "style='font-size:%dpx'>%s<" % (44 if len(v) <= 10 else 36, v))
    return _hype(body.replace("__CHIP__", GAME_CHIP[game]).replace("__ART__", GAME_ART[game]), c, img)


def hype_cover_html(up, down, then_day, now_day, img_for, game="op"):
    hero = (up or down)[0]
    def fan(rows, color, top):
        n = len(rows)
        out = ""
        for i, r in enumerate(rows):
            x = 540 + (i - (n - 1) / 2) * 232
            rot = (i - (n - 1) / 2) * 5
            out += """<div style='position:absolute;left:%dpx;top:%dpx;width:200px;margin-left:-100px;transform:rotate(%sdeg);text-align:center'>
  <img src='%s' style='width:200px;border-radius:12px;display:block;box-shadow:0 0 0 4px #fff,0 0 0 7px #000,0 24px 40px rgba(0,0,0,.7),0 0 50px %s'>
  <div style='margin-top:-26px;position:relative;display:inline-block;font:400 44px/1 Anton;color:#fff;background:%s;border:4px solid #000;padding:6px 14px 2px;box-shadow:5px 5px 0 #000'>%+d%%</div></div>""" % (
                x, top + abs(i - (n - 1) / 2) * 14, rot, esc(img_for(r) or ""), color, color, round(r["percent"]))
        return out
    body = """
<div class='top'><span class='chip'>__CHIP__</span><span class='kicker' style='color:#ffd23f'>%s → %s</span></div>
<div class='mega' style='top:118px;font-size:150px;--c:#ffd23f'>DAILY<br>MARKET WATCH</div>
<div style='position:absolute;top:418px;left:64px' class='kicker'><span style='color:#19d36b'>▲ BIGGEST RISERS</span></div>
%s
<div style='position:absolute;top:842px;left:64px' class='kicker'><span style='color:#ff3b3b'>▼ BIGGEST DROPS</span></div>
%s
<div style='position:absolute;bottom:66px;right:60px' class='swipe'>Swipe for every card ➜</div>
<div style='position:absolute;bottom:72px;left:60px;font:400 30px/1 Anton;letter-spacing:1px;color:#fff;text-shadow:0 2px 8px #000'>SOURCE: TCGPLAYER MARKET PRICE</div>
<div class='legal'>Card images © __ART__ · Prices via TCGCSV · Fan-made, not affiliated</div>
""" % (esc(then_day), esc(now_day), fan(up, "#19d36b", 470), fan(down, "#ff3b3b", 890))
    return _hype(body.replace("__CHIP__", GAME_CHIP[game]).replace("__ART__", GAME_ART[game]), "#ffd23f", img_for(hero))


def _cutout(url):
    """Product photos: make a plain white box around them see-through, then trim the empty
    edges so the product fills the space in the post."""
    try:
        import base64, io, urllib.request
        from PIL import Image, ImageDraw
        raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
        im = Image.open(io.BytesIO(raw)).convert("RGBA")
        w, h = im.size
        corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
        if all(im.getpixel(c)[3] > 200 and min(im.getpixel(c)[:3]) > 235 for c in corners):
            for c in corners:
                if im.getpixel(c)[3]:
                    ImageDraw.floodfill(im, c, (255, 255, 255, 0), thresh=40)
        elif not all(im.getpixel(c)[3] < 30 for c in corners):
            return url  # a full photo, nothing to trim
        box = im.getchannel("A").point(lambda a: 255 if a > 30 else 0).getbbox()
        if box:
            im = im.crop(box)
        out = io.BytesIO()
        im.save(out, "PNG")
        return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()
    except Exception:
        return url


def hype_spoiler_html(card):
    """A newly revealed card from a set that is not out yet (watch_spoilers.py)."""
    ygo = card.get("game") == "ygo"
    color = "#b388ff" if ygo else "#ffd23f"
    chip = "<span class='chip' style='background:%s;color:#000;border-color:#000'>%s</span>"
    chips = ""
    if ygo:
        chips += chip % ("#ff3b3b", "TCG" if card.get("region") == "TCG" else "OCG · Japan")
    if card.get("rarity"):
        chips += chip % (color, esc(card["rarity"]))
    if card.get("art") or card.get("parallel"):
        chips += chip % ("#fff", esc(card.get("art") or "Parallel art"))
    if card.get("date"):
        chips += chip % ("#fff", "Release · " + esc(card["date"]))
    name = esc(card["name"]) + (" <span style='opacity:.6'>%s</span>" % esc(card["number"]) if card.get("number") and card["number"] != card["name"] else "")
    n = len(card["name"]) + len(card.get("number") or "") + 1
    size = 50 if n <= 40 else max(26, int(50 * 40 / n))
    legal = ("Card image © Studio Dice/SHUEISHA, TV TOKYO, KONAMI · Fan-made, not affiliated" if ygo
             else "Card image © Eiichiro Oda/Shueisha, Toei Animation, Bandai · Fan-made, not affiliated")
    body = """
<div class='top'><span class='chip'>%s</span><span class='kicker' style='color:%s'>Just revealed</span></div>
<div class='mega' style='top:120px;--c:%s'>NEW CARD</div>
<div class='cardwrap' style='top:270px;margin-left:-235px;--h:660px;--ry:-10deg;--rz:2deg'><div class='card'><img src='%s'></div></div>
<div class='name' style='top:965px;font-size:%dpx;white-space:nowrap'>%s</div>
<div style='position:absolute;top:1040px;left:40px;right:40px;text-align:center;font:400 34px Anton;letter-spacing:1px;color:%s;text-transform:uppercase;text-shadow:0 3px 0 #000'>%s</div>
<div style='position:absolute;top:1110px;left:0;right:0;display:flex;gap:14px;justify-content:center;flex-wrap:wrap'>%s</div>
<div class='legal'>%s</div>
""" % ("Yu-Gi-Oh! News" if ygo else "OP TCG News", color, color, esc(card["img"]), size, name, color,
       esc(card.get("set") or ""), chips, legal)
    return _hype(body, color, card["img"])


def hype_product_html(product):
    img = product.get("img")
    if img:
        img = _cutout(img)
    chips = ""
    if product.get("premium"):
        chips += "<span class='chip' style='background:#ff3b3b'>Premium Bandai</span> "
    if product.get("date"):
        chips += "<span class='chip'>Release · %s</span>" % esc(product["date"])
    ygo = product.get("game") == "ygo"
    color = "#b388ff" if ygo else "#ffd23f"
    if ygo:
        chips = ("<span class='chip' style='background:#ff3b3b'>%s</span> " % ("TCG" if product.get("region") == "TCG" else "OCG · Japan")) + chips
    news = "Yu-Gi-Oh! News" if ygo else "OP TCG News"
    soon = product.get("soon")  # "today" or "week": a release reminder, not a new announcement
    kicker = "Release reminder" if soon else "Just announced"
    headline = "OUT TODAY" if soon == "today" else ("OUT THIS WEEK" if soon else "NEW DROP")
    legal = ("Details on the official Yu-Gi-Oh! site · Product image © Studio Dice/SHUEISHA, TV TOKYO, KONAMI · Fan-made, not affiliated"
             if ygo else "Details on the official One Piece Card Game site · Product image © Bandai · Fan-made, not affiliated")
    body = """
<div class='top'><span class='chip'>%s</span><span class='kicker' style='color:%s'>%s</span></div>
<div class='mega' style='top:120px;--c:%s'>%s</div>
<div style='position:absolute;top:255px;left:0;right:0;height:680px;display:flex;justify-content:center;align-items:center'>
  <img src='%s' style='width:1000px;height:680px;object-fit:contain;filter:drop-shadow(0 0 0 #fff) drop-shadow(0 30px 50px rgba(0,0,0,.7)) drop-shadow(0 0 90px %s);transform:rotate(-4deg)'>
</div>
<div class='name' style='top:945px;font-size:60px'>%s</div>
<div style='position:absolute;top:1090px;left:0;right:0;display:flex;gap:16px;justify-content:center'>%s</div>
<div class='legal'>%s</div>
""" % (news, color, kicker, color, headline, esc(img or ""), "rgba(179,136,255,.6)" if ygo else "rgba(255,210,63,.6)", esc(product["title"]), chips, legal)
    return _hype(body, color, img)


# ---------- Card sheet + set tracker (owner, 2026-12-20; approved sample: Exports/Spoiler Cards) ----------

SHEET = """
@font-face { font-family: Anton; src: url("file://%(f)s/Anton-Regular.ttf"); }
body { background: linear-gradient(180deg, #1a2242 0%%, #0c1020 100%%) !important; color: #f5f5f5; }
.glow { position:absolute; left:10px; top:330px; width:560px; height:780px; border-radius:50%%;
  background: radial-gradient(closest-side, rgba(60,140,220,.5), transparent); filter: blur(20px); }
.kick { position:absolute; left:0; right:0; text-align:center; font:400 34px Kreon; color:#e8c46c; letter-spacing:1px; }
.setname { position:absolute; left:30px; right:30px; text-align:center; font-family:Rye; white-space:nowrap; text-transform:uppercase; }
.pill { position:absolute; left:50%%; transform:translateX(-50%%); background:#f5f5f5; color:#141828; border-radius:27px;
  padding:4px 30px 6px; font:400 34px Kreon; white-space:nowrap; }
.legal2 { position:absolute; bottom:40px; left:40px; right:40px; text-align:center; font:400 22px Kreon; color:#828aa0; }
"""


def _sheet_doc(body):
    return ("<!doctype html><html><head><meta charset='utf-8'><style>" + CSS % {"f": FONTS} + SHEET % {"f": FONTS}
            + "</style></head><body>%s%s</body></html>" % (body, FIT_SETNAME))


# a set name never runs off the picture (2026-12-21: "IMMORTAL PHOENIX" was cut off at both edges)
FIT_SETNAME = """<script>document.fonts.ready.then(() => { for (const el of document.querySelectorAll('.setname')) {
  let size = parseFloat(getComputedStyle(el).fontSize), top = parseFloat(getComputedStyle(el).top);
  const r = document.createRange(); r.selectNodeContents(el);
  while (r.getBoundingClientRect().width > el.clientWidth - 40 && size > 20) { size -= 2; top += 1; el.style.fontSize = size + 'px'; el.style.top = top + 'px'; }
} });</script>"""


def _set_size(name, room=1000, top=92):
    return min(top, int(room / (0.62 * max(len(name), 1))))


def card_sheet_html(card):
    """A non-English card: the official picture left, English name, type, stats and translated text right."""
    sh = card["sheet"]
    text = esc(sh["text"]).replace("\n", "<br>")
    n = len(sh["text"])
    size = 27 if n < 380 else 24 if n < 520 else 21 if n < 700 else 18
    nm = card["name"]
    nsize = 42 if len(nm) <= 26 else 36 if len(nm) <= 40 else 30 if len(nm) <= 56 else 26
    op = card.get("game") == "op"
    ocg = card.get("region", "OCG") in ("OCG", "JP")  # Japanese card, English text translated
    region = ("ONE PIECE (JAPAN)" if ocg else "ONE PIECE") if op else ("OCG (JAPAN)" if ocg else card["region"])
    pill = ("<div class='pill' style='top:262px'>%s: %s</div>" % ("Japan release" if ocg else "Release", esc(card["date"]))) if card.get("date") else ""
    body = """
<div class='glow'></div>
<div class='kick' style='top:84px'>NEW CARD &nbsp;·&nbsp; %s</div>
<div class='setname' style='top:%dpx;font-size:%dpx'>%s</div>
%s
<div style='position:absolute;top:352px;left:60px;right:60px;height:2px;background:#5a6482'></div>
<div style='position:absolute;left:46px;top:388px;width:478px;border:4px solid #f5f5f5;line-height:0'><img src='%s' style='width:470px;display:block'></div>
<div style='position:absolute;left:548px;top:384px;width:484px;height:698px;background:#0a0c16;border:3px solid #c8cddc;border-radius:22px;padding:26px 28px'>
  <div style='font:400 %dpx/1.2 Anton;text-align:center;color:#f5f5f5'>%s</div>
  <div style='height:2px;background:#e8c46c;margin:16px 0 14px'></div>
  <div style='font:400 26px/1.35 Kreon;color:#e8c46c'>%s</div>
  <div style='font:400 26px/1.35 Kreon;color:#e8c46c;margin-bottom:12px'>%s</div>
  <div style='font:400 %dpx/1.32 Kreon;color:#bec6d7'>%s</div>
</div>
<div style='position:absolute;left:50px;top:1112px;font:400 26px Kreon;color:#bec6d7'>%s</div>
<div style='position:absolute;right:50px;top:1112px;font:400 26px Kreon;color:#bec6d7'>%s</div>
<div class='legal2'>%s</div>
""" % (region, 136 + (92 - _set_size(card.get("set", ""))) // 2, _set_size(card.get("set", "")), esc(card.get("set", "")),
       pill, esc(card["img"]), nsize, esc(nm), esc(sh["line"]),
       esc(sh.get("stats", "")), size, text,
       " &nbsp;·&nbsp; ".join(x for x in (esc(card.get("number", "")), "official Japanese card" if ocg else "") if x),
       "Official English text" if card.get("text_from") == "en" or not ocg else "English text translated from Japanese",
       "© Eiichiro Oda/Shueisha, Toei Animation, Bandai. Fan-made, not affiliated." if op else "© Studio Dice/SHUEISHA, TV TOKYO, KONAMI. Fan-made, not affiliated.")
    return _sheet_doc(body)


def tracker_pages(t):
    """Set tracker carousel: an overview grid, then 20 big cards a slide (owner: "bigger and Very clear")."""
    numbers, cards, fresh = t["numbers"], t["cards"], set(t["fresh"])
    total, shown = len(numbers), len(cards)
    new_tag = "<div style='position:absolute;top:%dpx;right:%dpx;background:#ff3b3b;color:#fff;font:400 %dpx/1 Anton;padding:5px 9px 3px;border-radius:7px'>NEW!</div>"

    op = t.get("game") == "op"
    ratio = 838 / 600 if op else 674 / 462

    def tile(n, w, big):
        h = round(w * ratio)
        if n in cards:
            inner = "<img src='%s' style='width:%dpx;height:%dpx;display:block;border:%dpx solid #fff'>" % (esc(cards[n]["img"]), w, h, 2 if big else 1)
            if n in fresh:
                inner += new_tag % ((-10, -6, 24) if big else (-7, -4, 15))
        else:
            num = n[-3:]
            inner = ("<div style='width:%dpx;height:%dpx;border-radius:10px;background:#1c2032;border:3px solid #464e69;display:flex;"
                     "flex-direction:column;align-items:center;justify-content:center;color:#7882a0;font:400 %dpx/1 Anton'>%s%s</div>"
                     % (w, h, 52 if big else 24, num, "<div style='font:400 20px Kreon;color:#5f6987;margin-top:10px'>not revealed</div>" if big else ""))
        return "<div style='position:relative'>%s</div>" % inner

    def head(sub):
        s = _set_size(t["page"], 1000, 78 if sub is None else 56)
        return ("<div class='kick' style='top:%dpx;font-size:30px'>%s</div><div class='setname' style='top:%dpx;font-size:%dpx'>%s</div>"
                % ((34, "SET TRACKER &nbsp;·&nbsp; " + ("ONE PIECE" + (" (JAPAN)" if t.get("lang") == "jp" else "") if op else "OCG (JAPAN)"), 70, s, esc(t["page"])) if sub is None else (104, sub, 26, s, esc(t["page"]))))
    legal = "<div class='legal2' style='bottom:26px;font-size:19px'>Source: official %s &nbsp;·&nbsp; %s</div>" % (
        ("Bandai card list", "© Eiichiro Oda/Shueisha, Toei Animation, Bandai. Fan-made, not affiliated.") if op else ("Konami reveals", "© Studio Dice/SHUEISHA, TV TOKYO, KONAMI. Fan-made, not affiliated."))
    cols = 10
    rows = -(-total // cols)
    w = min(76, int((1080 - 104) / cols) - 8, int((1350 - 314 - 80) / max(rows, 1) / ratio) - 8)
    grid = "".join(tile(n, w, False) for n in numbers)
    over = (head(None)
            + ("<div class='pill' style='top:168px;font-size:30px'>%s: %s</div>" % ("Release" if t.get("lang") == "en" else "Japan release", esc(t["date"])) if t.get("date") else "")
            + ("<div style='position:absolute;top:236px;left:0;right:0;text-align:center;font:400 40px/1 Anton;letter-spacing:1px'>"
               "<span style='color:#19d36b'>%d REVEALED</span> <span style='color:#aab4c8;font:400 30px Kreon'>&nbsp;of %d&nbsp;</span> "
               "<span style='color:#ff5a5a'>%d STILL HIDDEN</span></div>" % (shown, total, total - shown))
            + "<div style='position:absolute;top:314px;left:0;right:0;display:grid;grid-template-columns:repeat(%d,%dpx);gap:8px;justify-content:center'>%s</div>" % (cols, w, grid)
            + "<div style='position:absolute;bottom:50px;left:60px;font:400 22px Kreon;color:#aab4c8'><span style='background:#ff3b3b;color:#fff;font:400 15px Anton;padding:3px 6px;border-radius:5px'>NEW!</span> &nbsp;revealed since the last tracker &nbsp;·&nbsp; swipe for every card, big</div>"
            + legal)
    pages = [_sheet_doc(over)]
    for i in range(0, total, 20):
        part = numbers[i:i + 20]
        if not any(n in cards for n in part):  # no slide of only empty tiles
            continue
        sub = "SET TRACKER · CARDS %s–%s · %d of %d revealed" % (part[0][-3:], part[-1][-3:], shown, total)
        body = (head(sub) + "<div style='position:absolute;top:156px;left:0;right:0;display:grid;grid-template-columns:repeat(5,184px);gap:14px;justify-content:center'>%s</div>"
                % "".join(tile(n, 184, True) for n in part) + legal)
        pages.append(_sheet_doc(body))
    return pages[:10]  # Instagram's carousel limit
