"""Draws the social pictures as HTML pages and photographs them with a headless browser.

Free tools only: Playwright with Chromium. If they are missing, render() returns False and
social.py falls back to its simpler pictures.
"""
import html
import os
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
    pic = ("<img src='%s' style='height:640px;border-radius:22px;display:block;"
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
<div class='head'><h1 class='gold' style='font-size:84px'>MARKET WATCH</h1><p>Weekly · %s → %s</p></div>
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


def render(pages, paths):
    """Photographs each HTML page into the matching JPEG path. False if the browser is missing."""
    if not _browser():
        return False
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        tab = browser.new_page(viewport={"width": 1080, "height": 1350})
        for doc, path in zip(pages, paths):
            with tempfile.NamedTemporaryFile("w", suffix=".html", dir=FONTS, delete=False, encoding="utf-8") as h:
                h.write(doc)
            try:
                tab.goto("file://" + h.name, wait_until="networkidle", timeout=60000)
                tab.evaluate("document.fonts.ready")
                tab.screenshot(path=path, type="jpeg", quality=92)
            finally:
                os.remove(h.name)
        browser.close()
    return True
