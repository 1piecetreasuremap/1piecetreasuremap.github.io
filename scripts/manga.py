"""The Manga look for the daily Yu-Gi-Oh! Market Watch pictures (owner picked it 2026-12-24): black and white comic pages,
dark pages, dark pages, only the card in colour, green burst = up, red = down. pages() gives the HTML pages; render.py photographs them. Pillow only.
If anything here fails, social.queue_market falls back to the old look and the watchdog says so ("ygo-manga")."""
import base64
import html
import io
import math
import os
import random
import re
import urllib.request

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

FONTS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "fonts"))
RED, GREEN, N = "#e4002b", "#12b04a", 1200  # green = the price went up, red = down (owner, 2026-12-24)
tone = lambda r: GREEN if r["percent"] > 0 else RED
INK, PAPER = "#0b0b0e", "#ece6d8"  # dark pages, soft light tone (owner, 2026-12-24: "The darker the colors, the better")
RAR = {"UTR": "Ultimate Rare", "UR": "Ultra Rare", "SR": "Super Rare", "CR": "Collector's Rare", "QCR": "Quarter Century Secret Rare",
       "PSR": "Prismatic Secret Rare"}
esc = lambda t: html.escape(str(t), quote=True)
money = lambda v: "$" + format(v, ",.2f")
pct = lambda r: "%+d%%" % round(r["percent"])


def parts(r):
    """("The End of Anubis", "Ultimate Rare · 1st Edition · DR2-EN224")"""
    name, _, ed = r["name"].partition(" · ")
    rar = [RAR.get(x, x) for x in re.findall(r"\(([^)]*)\)", name)]
    name = re.sub(r"\s*\([^)]*$", "", re.sub(r"\s*\([^)]*\)", "", name)).strip() or name  # a bracket cut off in the price list goes too
    return name, " · ".join(x for x in rar + [ed, r.get("number", "")] if x)


def size(text, font, start, width, low=16):
    """The biggest font size (up to start) at which the text fits the width."""
    f = ImageFont.truetype(os.path.join(FONTS, font), 200)
    return max(low, min(start, int(width / max(1, f.getlength(text)) * 200)))


def ink(url):
    """The card's artwork as manga ink with dots: (data link, focus x, focus y), focus = the busiest spot, for the close-up."""
    raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    w, h = im.size
    if .64 < w / h < .74:  # a card: only its artwork
        im = im.crop((int(.1235 * w), int(.1865 * h), int(.8765 * w), int(.7 * h)))
    else:  # a sealed product: its middle
        s = min(w, h)
        im = im.crop(((w - s) // 2, (h - s) // 2, (w + s) // 2, (h + s) // 2))
    g = ImageOps.autocontrast(im.convert("L").resize((N, N), Image.LANCZOS), cutoff=3)
    s = g.filter(ImageFilter.GaussianBlur(1.6))
    tile = Image.new("L", (9, 9))  # one dot; tiled over the picture
    tile.putdata([int((math.cos((x + y) / 9 * 2 * math.pi) * math.cos((x - y) / 9 * 2 * math.pi) + 1) * 127) for y in range(9) for x in range(9)])
    dots = Image.new("L", (N, N))
    row = Image.new("L", (N, 9))
    for x in range(0, N, 9):
        row.paste(tile, (x, 0))
    for y in range(0, N, 9):
        dots.paste(row, (0, y))
    tone = s.point(lambda v: max(0, min(255, int((v / 255 - .17) / .53 * 255))))
    out = ImageChops.subtract(tone, dots).point(lambda v: 255 if v > 0 else 0)
    out = ImageChops.lighter(out, s.point(lambda v: 255 if v > 190 else 0))
    out = ImageChops.darker(out, s.point(lambda v: 0 if v < 43 else 255)).filter(ImageFilter.GaussianBlur(.6))
    edge = ImageChops.subtract(g.filter(ImageFilter.GaussianBlur(4)), g.filter(ImageFilter.GaussianBlur(1)))
    out = ImageChops.multiply(out, edge.point(lambda v: 255 - max(0, min(255, v * 9 - 64))))
    out = out.point(lambda v: 11 + v * 128 // 255)
    small = ImageChops.difference(g.filter(ImageFilter.GaussianBlur(4)), g.filter(ImageFilter.GaussianBlur(14))).resize((40, 40), Image.BOX)
    px = list(small.getdata())
    best = max(((sum(px[y * 40 + x] for y in range(b, b + 10) for x in range(a, a + 20)) * (1 - .012 * abs(a - 10)) * (1 - .012 * abs(b - 8)), a, b)
                for a in range(4, 17, 2) for b in range(3, 13)))  # faces sit in the upper middle: never a close-up of legs
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(), (best[1] + 10) / 40, (best[2] + 5) / 40


CSS = """@font-face{font-family:Bangers;src:url("file://%(f)s/Bangers-Regular.ttf")}@font-face{font-family:Sfx;src:url("file://%(f)s/ReggaeOne-sfx.ttf")}
@font-face{font-family:Anton;src:url("file://%(f)s/Anton-Regular.ttf")}@font-face{font-family:Kreon;src:url("file://%(f)s/Kreon.ttf");font-weight:300 700}
*{margin:0;box-sizing:border-box}html,body{width:1080px;height:1350px;overflow:hidden}body{position:relative;background:%(bg)s}
.a{position:absolute;white-space:nowrap}img{display:block}""" % {"f": FONTS, "bg": INK}
doc = lambda body: "<!doctype html><html><head><meta charset='utf-8'><style>" + CSS + "</style></head><body>" + body + "</body></html>"
svg = lambda s: "<svg class='a' style='inset:0' width='1080' height='1350'>%s</svg>" % s


def rays(cx, cy, r0, n, seed):
    r, o = random.Random(seed), ""
    for i in range(n):
        a = (i + r.random() * .8) / n * 2 * math.pi
        w, q = (.25 + r.random() * .75) * math.pi / n * .95, r0 * (1 + r.random() * .45)
        o += "M%d %dL%d %dL%d %dZ" % (cx + q * math.cos(a), cy + q * 1.25 * math.sin(a), cx + 1500 * math.cos(a - w), cy + 1500 * math.sin(a - w),
                                      cx + 1500 * math.cos(a + w), cy + 1500 * math.sin(a + w))
    return "<path d='%s'/>" % o


def burst(cx, cy, rx, ry, n, seed, fill, line):
    r, q = random.Random(seed), []
    for i in range(n * 2):
        a, k = i / (n * 2) * 2 * math.pi, (1 + r.random() * .22) if i % 2 == 0 else .76
        q.append("%d,%d" % (cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
    return "<polygon points='%s' fill='%s' stroke='%s' stroke-width='8' stroke-linejoin='round'/>" % (" ".join(q), fill, line)


def panel(pts, art, wide, x, y, line=PAPER):
    """One comic panel: the ink picture, wide px across, with its spot (x, y; 0-1) in the middle of the panel."""
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    w, h = max(p[0] for p in pts) - x0, max(p[1] for p in pts) - y0
    wide = max(wide, w, h)
    left, top = min(0, max(w - wide, w / 2 - x * wide)), min(0, max(h - wide, h / 2 - y * wide))
    clip = ",".join("%dpx %dpx" % (a - x0, b - y0) for a, b in pts)
    return ("<div class='a' style=\"left:%dpx;top:%dpx;width:%dpx;height:%dpx;clip-path:polygon(%s);background:#0b0b0e url('%s') %dpx %dpx/%dpx %dpx no-repeat\"></div>"
            % (x0, y0, w, h, clip, art, left, top, wide, wide)
            + svg("<polygon points='%s' fill='none' stroke='%s' stroke-width='5'/>" % (" ".join("%d,%d" % p for p in pts), line)))


def text(t, x, y, w, px, font, color, extra="", center=True):
    file = {"Bangers": "Bangers-Regular.ttf", "Anton": "Anton-Regular.ttf", "Kreon": "Kreon.ttf"}[font]
    return "<div class='a' style=\"left:%dpx;top:%dpx;width:%dpx;font:%dpx/1.1 %s;color:%s;%s%s\">%s</div>" % (
        x, y, w, size(t, file, px, w), font, color, "text-align:center;" if center else "", extra, esc(t))


def title(t, x, y, w, px, color):
    """The card name: one line, or two when one line would be too small to read."""
    if size(t, "Bangers-Regular.ttf", px, w) >= px * .62 or " " not in t:
        return text(t, x, y, w, px, "Bangers", color, center=False)
    ws = t.split()
    k = min(range(1, len(ws)), key=lambda k: abs(len(" ".join(ws[:k])) - len(" ".join(ws[k:]))))
    a, b = " ".join(ws[:k]), " ".join(ws[k:])
    p = min(int(px * .54), size(a, "Bangers-Regular.ttf", px, w), size(b, "Bangers-Regular.ttf", px, w))
    return text(a, x, y, w, p, "Bangers", color, center=False) + text(b, x, y + int(p * 1.02), w, p, "Bangers", color, center=False)


def card(img, x, y, w):
    h = int(w * 1.4577)
    return ("<div class='a' style='left:%dpx;top:%dpx;width:%dpx;height:%dpx;border-radius:14px;overflow:hidden;background:#141418;box-shadow:0 0 0 6px #000,0 0 0 11px #ece6d8,0 0 0 18px #000,0 0 60px 26px #000'>"
            "<img style='width:100%%;height:100%%;object-fit:contain' src='%s'></div>" % (x, y, w, h, esc(img)))


def slide(i, r, then_day, now_day, img, art):
    up = r["percent"] > 0
    bg, fg = INK, PAPER
    src, fx, fy = art
    if up:
        back = "<g fill='#4a4a54'>" + rays(735, 690, 470, 150, i + 3) + "</g>"
    else:
        back = "".join("<rect x='%d' y='200' width='%d' height='%d' fill='#3c3c46'/>" % (22 + k * 9, random.Random(k).choice([2, 3, 5]), random.Random(k * 7).randint(180, 760))
                       for k in range(116))
    name, sub = parts(r)
    big = pct(r)
    return doc(
        panel([(22, 22), (612, 22), (560, 228), (22, 262)], src, 590, .5, max(.28, min(.42, fy + .03)))
        + panel([(630, 22), (1058, 22), (1058, 196), (579, 227)], src, 900, fx, fy)
        + "<div class='a' style='inset:0;clip-path:polygon(22px 280px,1058px 214px,1058px 1328px,22px 1328px);background:%s'>%s</div>" % (bg, svg(back))
        + "<div class='a' style=\"left:46px;top:308px;width:330px;height:520px;font:150px/1 Sfx;writing-mode:vertical-rl;color:%s;-webkit-text-stroke:16px %s;paint-order:stroke fill;transform:rotate(%ddeg)\">%s</div>"
        % (fg, bg, -5 if up else 4, "ドン!!" if up else "ガーン")
        + svg("<path d='M236 800L300 730L262 806Z' fill='#1d1d23' stroke='#ece6d8' stroke-width='5'/><ellipse cx='214' cy='852' rx='166' ry='80' fill='#1d1d23' stroke='#ece6d8' stroke-width='5'/>"
              + burst(222, 1072, 176, 126, 17, i + 5, "#0a8a38" if up else "#1d1d23", fg if up else RED))
        + text(money(r["before"]), 64, 802, 300, 62, "Bangers", PAPER) + text(then_day.upper(), 64, 868, 300, 28, "Bangers", "#a9a498")
        + text(money(r["now"]), 104, 1000 + (96 - size(money(r["now"]), "Bangers-Regular.ttf", 96, 236)) // 2, 236, 96, "Bangers", "#fff" if up else "#ff4d64") + text(now_day.upper(), 78, 1098, 288, 34, "Bangers", "#fff" if up else "#ff4d64")
        + "<div class='a' style='left:26px;right:26px;top:1168px;height:156px;background:#000;border-top:5px solid #ece6d8'></div>"
        + text(big, 46, 1168, 360, 156, "Bangers", tone(r), "height:156px;line-height:156px;-webkit-text-stroke:10px %s;paint-order:stroke fill;" % fg, center=False)
        + title(name.upper(), 434, 1182, 600, 60, fg)
        + text(sub.upper(), 436, 1252, 598, 25, "Anton", fg, "letter-spacing:.3px;", center=False)
        + text("TCGplayer market price, this exact printing. A guide, not advice.", 436, 1290, 598, 21, "Kreon", fg, center=False)
        + svg("<polygon points='22,280 1058,214 1058,1328 22,1328' fill='none' stroke='#ece6d8' stroke-width='5'/>")
        + card(img, 458, 300, 566))


def inked(pts, art, cx, cy, wide):
    """One slanted slice of the cover: the ink picture with its face near (cx, cy), a little brighter than on the other pages."""
    src, fx, fy = art
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    w, h = max(p[0] for p in pts) - x0, max(p[1] for p in pts) - y0
    wide = max(wide, w, h)
    left = min(0, max(w - wide, cx - x0 - fx * wide))
    top = min(0, max(h - wide, cy - y0 - (fy if fy > .3 else fy - .04) * wide))
    clip = ",".join("%dpx %dpx" % (x - x0, y - y0) for x, y in pts)
    return ("<div class='a' style=\"left:%dpx;top:%dpx;width:%dpx;height:%dpx;clip-path:polygon(%s);filter:brightness(1.3);background:#0b0b0e url('%s') %dpx %dpx/%dpx %dpx no-repeat\"></div>"
            % (x0, y0, w, h, clip, src, left, top, wide, wide)
            + svg("<polygon points='%s' fill='none' stroke='%s' stroke-width='6'/>" % (" ".join("%d,%d" % p for p in pts), PAPER)))


def cover(rows, now_day, art):
    """The first picture (owner picked it 2026-12-24, "Black, go live"): all the day's cards as black-and-white manga slices, mixed up,
    no names, no numbers, so people swipe to find out; MARKET WATCH and the date always in the middle. No card shown: it never repeats a slide."""
    mix = list(rows)
    random.Random(now_day).shuffle(mix)
    half = (len(mix) + 1) // 2
    body, lean = svg("<g fill='#4a4a54'>" + rays(540, 668, 330, 150, 5) + "</g>"), 68
    for k, row in enumerate((mix[:half], mix[half:] or mix[:half])):
        step = (1052 - lean + 12) / len(row)
        edge = lambda x: (486 if k == 0 else 852) - (x - 540) * .055  # the slanted side next to the title
        for i, r in enumerate(row):
            a, w = 14 + lean + i * step, step - 12
            up, low = (int(a), int(a + w)), (int(a + w - lean), int(a - lean))
            if k == 0:
                pts = [(up[0], 14), (up[1], 14), (low[0], int(edge(low[0]))), (low[1], int(edge(low[1])))]
            else:
                pts = [(up[0], int(edge(up[0]))), (up[1], int(edge(up[1]))), (low[0], 1312), (low[1], 1312)]
            body += inked(pts, art[id(r)], int(a + w / 2 - lean * .4), pts[0][1] + 200 if k else 205, 560)
    body += (svg(burst(540, 664, 520, 172, 19, 8, "#08080b", PAPER))
             + "<div class='a' style='left:0;top:0;width:1080px;height:1350px;transform:rotate(-3.2deg);transform-origin:540px 668px'>"
             + text("YU-GI-OH!", 240, 556, 600, 58, "Bangers", "#e0b43a") + text("MARKET WATCH", 215, 606, 650, 122, "Bangers", PAPER)
             + text(now_day.upper(), 240, 728, 600, 66, "Bangers", "#e0b43a") + "</div>")
    return doc(body + text("TCGplayer market price. A guide, not advice.", 40, 1319, 1000, 21, "Kreon", "#cfc9bb"))


def pages(up, down, then_day, now_day, img_for):
    rows = up + down
    art = {id(r): ink(img_for(r)) for r in rows}
    return [cover(rows, now_day, art)] + [slide(i + 1, r, then_day, now_day, img_for(r), art[id(r)]) for i, r in enumerate(rows)]
