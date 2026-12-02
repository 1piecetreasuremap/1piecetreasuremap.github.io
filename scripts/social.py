"""Makes the Instagram and Facebook versions of Treasure Map's posts, and publishes them.

Pictures are drawn here with text only, never official card art. Each post waits in
data/social_queue.json until its picture is live on the site, then goes to the
Instagram account and Facebook Page named by the META_* secrets. Without those secrets
nothing is published.
"""
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "..")
QUEUE = os.path.join(SITE, "data", "social_queue.json")
FONTS = os.path.join(SITE, "assets", "fonts")
BASE_URL = "https://1piecetreasuremap.github.io/"
GRAPH = "https://graph.facebook.com/v21.0"
W, H = 1080, 1350
DEEP, WATER, SAND, SAND2, INK, GOLD = (7, 33, 43), (13, 70, 86), (242, 217, 162), (220, 183, 113), (46, 27, 13), (242, 187, 69)
UP, DOWN = (45, 138, 75), (179, 32, 28)
TAGS = "#onepiecetcg #onepiececardgame #optcg #tcg"
NOTE = "Prices are TCGplayer market prices via TCGCSV. They change daily, so this is a guide, not buying advice."


# ---------- pictures ----------

def _font(name, size):
    from PIL import ImageFont
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def _fit(draw, text, font_name, size, width, low=20):
    while size > low:
        f = _font(font_name, size)
        if draw.textlength(text, font=f) <= width:
            return f, text
        size -= 2
    f = _font(font_name, low)
    while text and draw.textlength(text + "…", font=f) > width:
        text = text[:-1]
    return f, text + "…"


def _wrap(draw, text, font, width):
    lines, line = [], ""
    for word in text.split():
        test = (line + " " + word).strip()
        if draw.textlength(test, font=font) <= width:
            line = test
        else:
            lines.append(line)
            line = word
    return lines + [line] if line else lines


def _canvas(title, kicker):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (W, H), DEEP)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(DEEP[i] + (WATER[i] - DEEP[i]) * (1 - abs(t - .45) * 1.6)) for i in range(3)))
    for k in range(9):
        y0 = 260 + k * 120
        d.line([(x, y0 + 10 * math.sin(x / 55 + k)) for x in range(0, W, 8)], fill=(28, 96, 108), width=2)
    d.rectangle([22, 22, W - 23, H - 23], outline=GOLD, width=4)
    d.rectangle([36, 36, W - 37, H - 37], outline=GOLD, width=1)
    d.rounded_rectangle([70, 70, W - 70, 250], radius=10, fill=SAND, outline=INK, width=4)
    f, t = _fit(d, title, "Rye-Regular.ttf", 78, W - 200)
    d.text((W / 2, 150), t, font=f, fill=INK, anchor="mm")
    d.text((W / 2, 215), kicker, font=_font("Kreon.ttf", 34), fill=(110, 70, 30), anchor="mm")
    return img, d


def _footer(d, text):
    f = _font("Kreon.ttf", 26)
    for i, line in enumerate(_wrap(d, text, f, W - 180)[:3]):
        d.text((W / 2, H - 140 + i * 34), line, font=f, fill=(220, 241, 234), anchor="mm")


def _money(v):
    return "{:,.2f}".format(v)


def _compass(d, cx, cy, r):
    for rot, k in ((45, .6), (0, 1)):
        for i in range(4):
            a = math.radians(rot + i * 90 - 90)
            tip = (cx + r * k * math.cos(a), cy + r * k * math.sin(a))
            for side, col in ((-1, GOLD), (1, (122, 36, 22))):
                b = a + side * math.pi / 2
                d.polygon([(cx, cy), tip, (cx + r * .16 * math.cos(b), cy + r * .16 * math.sin(b))], fill=col)
    d.ellipse([cx - r * .1, cy - r * .1, cx + r * .1, cy + r * .1], fill=SAND, outline=INK, width=2)
    d.ellipse([cx - r * .82, cy - r * .82, cx + r * .82, cy + r * .82], outline=GOLD, width=3)


def market_picture(up, down, day, path):
    img, d = _canvas("MARKET WATCH", "One Piece TCG price moves · " + day)
    y = 290
    for label, rows, color in (("GOING UP", up, UP), ("GOING DOWN", down, DOWN)):
        if not rows:
            continue
        d.text((90, y), label, font=_font("Rye-Regular.ttf", 40), fill=GOLD, anchor="lm")
        y += 44
        for r in rows:
            d.rounded_rectangle([80, y, W - 80, y + 82], radius=8, fill=SAND, outline=INK, width=3)
            d.rectangle([80, y, 96, y + 82], fill=color)
            pct = "%+d%%" % round(r["percent"])
            pf = _font("Rye-Regular.ttf", 38)
            pw = d.textlength(pct, font=pf)
            d.text((W - 105, y + 41), pct, font=pf, fill=color, anchor="rm")
            room = W - 105 - pw - 140
            nf, name = _fit(d, r["name"], "Kreon.ttf", 32, room, 22)
            d.text((118, y + 26), name, font=nf, fill=INK, anchor="lm")
            d.text((118, y + 60), ("%s  ·  " % r["number"] if r["number"] else "") + "$%s  to  $%s" % (_money(r["before"]), _money(r["now"])),
                   font=_font("Kreon.ttf", 26), fill=(95, 60, 25), anchor="lm")
            y += 94
        y += 18
    if y < 1000:
        _compass(d, W / 2, (y + 1150) / 2, min(110, (1150 - y) / 2 - 20))
    _footer(d, NOTE)
    img.save(path, "JPEG", quality=90)


def product_picture(product, path):
    img, d = _canvas("NEW ON THE OFFICIAL SITE", "One Piece Card Game")
    d.rounded_rectangle([90, 340, W - 90, 980], radius=12, fill=SAND, outline=INK, width=4)
    y = 400
    if product.get("premium"):
        tag = "PREMIUM BANDAI"
        tf = _font("Kreon.ttf", 30)
        tw = d.textlength(tag, font=tf)
        d.rounded_rectangle([W / 2 - tw / 2 - 20, y - 26, W / 2 + tw / 2 + 20, y + 26], radius=26, fill=DOWN)
        d.text((W / 2, y), tag, font=tf, fill=(255, 255, 255), anchor="mm")
        y += 70
    size = 60
    while size > 34:
        f = _font("Rye-Regular.ttf", size)
        lines = _wrap(d, product["title"], f, W - 260)
        if len(lines) * size * 1.25 <= 420:
            break
        size -= 4
    for line in lines[:6]:
        d.text((W / 2, y + size * .6), line, font=f, fill=INK, anchor="mm")
        y += size * 1.25
    if product.get("date"):
        d.text((W / 2, 920), "Release: " + product["date"], font=_font("Kreon.ttf", 40), fill=(95, 60, 25), anchor="mm")
    _compass(d, W / 2, 1100, 90)
    _footer(d, "Details on the official One Piece Card Game site.")
    img.save(path, "JPEG", quality=90)


# ---------- queue ----------

def _load():
    try:
        with open(QUEUE, encoding="utf-8") as h:
            return json.load(h)
    except FileNotFoundError:
        return []


def _save(q):
    with open(QUEUE, "w", encoding="utf-8") as h:
        json.dump(q[-60:], h, indent=1)


def _add(kind, caption, draw):
    try:
        import PIL  # noqa: F401
    except ImportError:
        print("Social: the picture tool is missing, so nothing was queued.")
        return
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    rel = "posts/%s-%s.jpg" % (stamp, kind)
    os.makedirs(os.path.join(SITE, "posts"), exist_ok=True)
    draw(os.path.join(SITE, rel))
    q = _load()
    q.append({"id": stamp + "-" + kind, "image": rel, "caption": caption[:2000], "made": stamp, "ig": False, "fb": False, "tries": 0})
    _save(q)
    print("Social: queued %s." % rel)


def queue_market(up, down):
    day = datetime.now(timezone.utc).strftime("%b %-d")
    line = lambda r: "%s %s%s: $%s → $%s (%+d%%)" % ("🟢" if r["percent"] > 0 else "🔴", r["name"],
                                                     " (%s)" % r["number"] if r["number"] else "", _money(r["before"]), _money(r["now"]), round(r["percent"]))
    caption = ("📈 Market Watch · %s\n\n" % day + "\n".join(line(r) for r in up + down)
               + "\n\nBuying or waiting? Tell us below 👇\n\n" + NOTE + "\n\n" + TAGS + " #cardprices")
    _add("market", caption, lambda p: market_picture(up, down, day, p))


def queue_product(product):
    caption = ("🔔 New on the official One Piece Card Game site:\n%s%s%s\n\nAre you picking this up? 👇\n\n%s"
               % (product["title"], "\n📅 Release: " + product["date"] if product.get("date") else "",
                  "\n🏷️ Premium Bandai" if product.get("premium") else "", TAGS))
    _add("product", caption, lambda p: product_picture(product, p))


# ---------- publishing ----------

def _graph(method, path, **params):
    data = urllib.parse.urlencode(params).encode()
    url = GRAPH + path + ("" if method == "POST" else "?" + data.decode())
    try:
        req = urllib.request.Request(url, data=data if method == "POST" else None, method=method, headers={"User-Agent": "treasure-map"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read())["error"].get("message", "")
        except Exception:
            msg = ""
        raise RuntimeError("Meta error %s %s" % (e.code, re.sub(r"EAA\w+", "[key]", msg)[:160]))


def _live(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20) as r:
            return r.status == 200 and r.headers.get("Content-Type", "").startswith("image/jpeg")
    except OSError:
        return False


def publish():
    token, page, ig = (os.environ.get(k, "").strip() for k in ("META_PAGE_TOKEN", "META_PAGE_ID", "META_IG_ID"))
    if not (token and page and ig):
        return
    q, changed = _load(), False
    for item in q:
        if (item["ig"] and item["fb"]) or item["tries"] >= 5:
            continue
        url = BASE_URL + item["image"]
        if not _live(url):
            continue  # the site has not published the picture yet
        try:
            if not item["ig"]:
                box = _graph("POST", "/%s/media" % ig, image_url=url, caption=item["caption"], access_token=token)["id"]
                for _ in range(12):
                    if _graph("GET", "/" + box, fields="status_code", access_token=token).get("status_code") == "FINISHED":
                        break
                    time.sleep(5)
                _graph("POST", "/%s/media_publish" % ig, creation_id=box, access_token=token)
                item["ig"] = True
                print("Social: posted to Instagram (%s)." % item["id"])
            if not item["fb"]:
                _graph("POST", "/%s/photos" % page, url=url, message=item["caption"], access_token=token)
                item["fb"] = True
                print("Social: posted to Facebook (%s)." % item["id"])
        except (RuntimeError, OSError, KeyError) as error:
            item["tries"] += 1
            print("Social: will try again later: %s" % error)
        changed = True
    if changed:
        _save(q)
