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
FACEBOOK = False  # the owner shares Instagram posts to Facebook by hand (decided 2026-12-03)
W, H = 1080, 1350
DEEP, WATER, SAND, SAND2, INK, GOLD = (7, 33, 43), (13, 70, 86), (242, 217, 162), (220, 183, 113), (46, 27, 13), (242, 187, 69)
UP, DOWN = (45, 138, 75), (179, 32, 28)
TAGS = "#onepiecetcg #onepiececardgame #optcg #tcg"
NOTE = "Source: TCGplayer Market Price for the exact printing shown. Prices change daily, so this is a guide, not buying advice."
CREDIT = ""  # no © / fan-made line anywhere (owner, 2026-12-21)
DRY = os.environ.get("DRY_RUN") == "1"


def no_credit(text):
    """Every caption, every platform: drops any \u00a9 / "Fan-made, not affiliated" line (owner, 2026-12-21: "remove it from all
    posts everywhere"). One place, so old queued items and any new source are covered too."""
    if not text:
        return text
    lines = [l for l in text.split("\n") if not re.search(r"\u00a9|Fan-made, not affiliated", l)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
IMAGE_HOSTS = ("tcgplayer-cdn.tcgplayer.com", "en.onepiece-cardgame.com")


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


def _picture(url, box):
    """Downloads a card or product picture and fits it into box (width, height). None if it fails."""
    from io import BytesIO
    from PIL import Image
    if not url or urllib.parse.urlparse(url).hostname not in IMAGE_HOSTS:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; treasure-map)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            img = Image.open(BytesIO(r.read(5_000_000))).convert("RGBA")
    except Exception:
        return None
    img.thumbnail(box)
    return img


def _paste(canvas, pic, x, y):
    canvas.paste(pic, (int(x), int(y)), pic)


def card_url(pid, size="400w"):
    return "https://tcgplayer-cdn.tcgplayer.com/product/%d_%s.jpg" % (pid, size) if pid else None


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
    y = 285
    for label, rows, color in (("GOING UP", up, UP), ("GOING DOWN", down, DOWN)):
        if not rows:
            continue
        d.text((90, y + 22), label, font=_font("Rye-Regular.ttf", 42), fill=GOLD, anchor="lm")
        y += 58
        n = len(rows)
        tile, gap = 172, 14
        x0 = (W - (n * tile + (n - 1) * gap)) / 2
        for i, r in enumerate(rows):
            x = x0 + i * (tile + gap)
            d.rounded_rectangle([x, y, x + tile, y + 338], radius=10, fill=SAND, outline=INK, width=3)
            d.rectangle([x + 3, y + 3, x + tile - 3, y + 11], fill=color)
            pic = _picture(r.get("image") or card_url(r.get("pid")), (tile - 20, 214))
            if pic:
                _paste(img, pic, x + (tile - pic.width) / 2, y + 18 + (214 - pic.height) / 2)
            else:
                f, t = _fit(d, r["name"], "Kreon.ttf", 24, tile - 20, 16)
                d.text((x + tile / 2, y + 125), t, font=f, fill=INK, anchor="mm")
            d.text((x + tile / 2, y + 260), "%+d%%" % round(r["percent"]), font=_font("Rye-Regular.ttf", 40), fill=color, anchor="mm")
            pf, pt = _fit(d, "$%s → $%s".replace("→", "to") % (_money(r["before"]), _money(r["now"])), "Kreon.ttf", 22, tile - 14, 14)
            d.text((x + tile / 2, y + 298), pt, font=pf, fill=(95, 60, 25), anchor="mm")
            d.text((x + tile / 2, y + 323), r["number"] or "Sealed", font=_font("Kreon.ttf", 20), fill=(95, 60, 25), anchor="mm")
        y += 338 + 26
    if y < 1000:
        _compass(d, W / 2, (y + 1150) / 2, min(110, (1150 - y) / 2 - 20))
    _footer(d, NOTE)
    img.save(path, "JPEG", quality=90)


def _plaque(d, x, y, w, label, price, day, color):
    d.rounded_rectangle([x, y, x + w, y + 150], radius=10, fill=SAND, outline=INK, width=4)
    d.rectangle([x + 4, y + 4, x + w - 4, y + 50], fill=color)
    d.text((x + w / 2, y + 28), label, font=_font("Rye-Regular.ttf", 32), fill=(255, 255, 255), anchor="mm")
    f, t = _fit(d, "$" + _money(price), "Rye-Regular.ttf", 46, w - 24, 24)
    d.text((x + w / 2, y + 92), t, font=f, fill=INK, anchor="mm")
    d.text((x + w / 2, y + 132), day, font=_font("Kreon.ttf", 24), fill=(95, 60, 25), anchor="mm")


def card_slide(r, rank, then_day, now_day, path):
    color = UP if r["percent"] > 0 else DOWN
    img, d = _canvas("MARKET WATCH", "One Piece TCG · %s to %s" % (then_day, now_day))
    pic = _picture(r.get("image") or card_url(r.get("pid"), "in_1000x1000"), (540, 670)) or _picture(card_url(r.get("pid")), (540, 670))
    cx, top = W / 2, 285
    if pic:
        d.rounded_rectangle([cx - pic.width / 2 - 12, top - 12, cx + pic.width / 2 + 12, top + pic.height + 12], radius=16, fill=GOLD)
        _paste(img, pic, cx - pic.width / 2, top)
        bottom = top + pic.height
    else:
        d.rounded_rectangle([cx - 280, top, cx + 280, top + 700], radius=16, fill=SAND, outline=INK, width=4)
        bottom = top + 700
    d.ellipse([cx - pic.width / 2 - 40 if pic else cx - 320, top - 40, (cx - pic.width / 2 + 40) if pic else cx - 240, top + 40], fill=INK, outline=GOLD, width=4)
    d.text(((cx - pic.width / 2) if pic else cx - 280, top), str(rank), font=_font("Rye-Regular.ttf", 40), fill=GOLD, anchor="mm")
    _plaque(d, 52, top + 420, 190, "THEN", r["before"], then_day, (90, 70, 50))
    _plaque(d, W - 242, top + 420, 190, "NOW", r["now"], now_day, color)
    name = r["name"] + ("  ·  " + r["number"] if r["number"] else "")
    f, t = _fit(d, name, "Kreon.ttf", 40, W - 200, 24)
    d.rounded_rectangle([110, bottom + 22, W - 110, bottom + 86], radius=10, fill=SAND, outline=INK, width=3)
    d.text((W / 2, bottom + 54), t, font=f, fill=INK, anchor="mm")
    d.text((W / 2, bottom + 148), "%+d%%" % round(r["percent"]), font=_font("Rye-Regular.ttf", 92), fill=color, anchor="mm", stroke_width=7, stroke_fill=SAND)
    _footer(d, CREDIT)
    img.save(path, "JPEG", quality=90)


def product_picture(product, path):
    img, d = _canvas("NEW ON THE OFFICIAL SITE", "One Piece Card Game")
    d.rounded_rectangle([90, 290, W - 90, 1150], radius=12, fill=SAND, outline=INK, width=4)
    pic = _picture(product.get("img"), (760, 560))
    y = 340
    if pic:
        _paste(img, pic, (W - pic.width) / 2, 320 + (560 - pic.height) / 2)
        y = 905
    if product.get("premium"):
        tag = "PREMIUM BANDAI"
        tf = _font("Kreon.ttf", 30)
        tw = d.textlength(tag, font=tf)
        d.rounded_rectangle([W / 2 - tw / 2 - 20, y - 26, W / 2 + tw / 2 + 20, y + 26], radius=26, fill=DOWN)
        d.text((W / 2, y), tag, font=tf, fill=(255, 255, 255), anchor="mm")
        y += 70
    size = 60 if not pic else 44
    while size > 34:
        f = _font("Rye-Regular.ttf", size)
        lines = _wrap(d, product["title"], f, W - 260)
        if len(lines) * size * 1.25 <= (420 if not pic else 190):
            break
        size -= 4
    for line in lines[:6 if not pic else 3]:
        d.text((W / 2, y + size * .6), line, font=f, fill=INK, anchor="mm")
        y += size * 1.25
    if product.get("date"):
        d.text((W / 2, min(1100, y + 50)), "Release: " + product["date"], font=_font("Kreon.ttf", 40), fill=(95, 60, 25), anchor="mm")
    if not pic:
        _compass(d, W / 2, 1230, 50)
    img.save(path, "JPEG", quality=90)


# ---------- queue ----------

def _load():
    try:
        with open(QUEUE, encoding="utf-8") as h:
            q = json.load(h)
    except FileNotFoundError:
        return []
    return _merge_doubles(q)


def _merge_doubles(q):
    """One entry per post id. Two entries with the same id (the Dec 15 Yamato pull went out 3 times: a lost
    end-of-run save let it be queued again) are merged, keeping every part already posted, so nothing re-posts."""
    out, seen = [], {}
    for item in q:
        first = seen.get(item.get("id"))
        if first is None:
            seen[item.get("id")] = item
            out.append(item)
            continue
        for k, v in item.items():
            if v is True or k not in first:
                first[k] = v
    return out


def _save(q):
    with open(QUEUE, "w", encoding="utf-8") as h:
        json.dump(q[-60:], h, indent=1)


OLD_LINES = re.compile(r"OCG is the Japanese release\. It often comes out before the English TCG\.|Japanese sets come out before the English ones\.")


def _plain(text):
    """A queued post's own words: without hashtags and the explaining lines taken out on 2026-12-24, so the same post is
    still recognised after its caption was rewritten or its hashtags changed."""
    import once
    if isinstance(text, dict):
        text = text.get("as_made") or text.get("caption")
    return re.sub(r"\s+", " ", once.core(OLD_LINES.sub(" ", (text or "")))).strip()


def _add(kind, caption, draw, count=1):
    try:
        import PIL  # noqa: F401
    except ImportError:
        print("Social: the picture tool is missing, so nothing was queued.")
        return None
    # Never queue the same post twice (2026-12-20: a 2nd bot run queued the Pride and Soul card sheet and the Climax
    # tracker again, word for word, minutes after they went live). Same kind + same caption = already queued or posted.
    caption = no_credit(caption)
    if kind != "photo":
        import reel_check
        caption = reel_check.english(caption)  # a Japanese name never holds a post (owner, 2026-12-24)
    if any(i["id"].split("-", 2)[-1].rstrip("abcdefghij") == kind and _plain(i) == _plain(caption[:2000]) for i in _load()):
        print("Social: same %s post is already queued or posted, so nothing was queued." % kind)
        return []  # [] = already there (callers treat it as done); None = could not be made
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    taken = {i["id"] for i in _load()}
    base, n = stamp, 1
    while stamp + "-" + kind in taken:  # two posts in the same second
        n += 1
        stamp = "%s%s" % (base, chr(96 + n))
    os.makedirs(os.path.join(SITE, "posts"), exist_ok=True)
    rels = ["posts/%s-%s%s.jpg" % (stamp, kind, "" if count == 1 else "-%d" % (i + 1)) for i in range(count)]
    draw([os.path.join(SITE, r) for r in rels] if count > 1 else os.path.join(SITE, rels[0]))
    q = _load()
    item = {"id": stamp + "-" + kind, "images": rels, "caption": caption[:2000], "made": stamp, "ig": False, "fb": False, "th": False, "kit": False, "tries": 0}
    check(item)
    q.append(item)
    _save(q)
    print("Social: queued %s." % ", ".join(rels))
    return [os.path.join(SITE, r) for r in rels]


def _loads(url):
    """True only if this address really gives a picture (not an error page or an empty file)."""
    import urllib.request
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200 and r.headers.get("Content-Type", "").startswith("image/") and len(r.read()) > 5000
    except Exception:
        return False


def _big_enough(url, min_h=450):
    """TCGplayer sometimes only has a tiny picture (a 200x223 booster box looked awful on 2026-12-17: owner "wtf is even
    this"). Under min_h pixels tall the item is skipped (the next mover takes its place) unless a sharp backup exists."""
    import io
    try:
        from PIL import Image
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as h:
            return Image.open(io.BytesIO(h.read())).height >= min_h
    except Exception:
        return True  # cannot tell: keep the old behaviour


def ygo_hd(r, tcg_url):
    """The official HD picture (YGOPRODeck, 813x1185) of this exact card and artwork, or None.
    TCGplayer's Yu-Gi-Oh! pictures are often old small scans (200-500 px wide), which looked blurry and pale.
    Same card name, and the artwork must match TCGplayer's picture of the printing: a card with one artwork is
    safe; with several, the closest must clearly win, else None (TCGplayer's picture stays; exact pictures rule)."""
    import io, re, sys, urllib.parse
    from PIL import Image
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "weekly"))
    try:
        from card_check import fingerprint, distance, _get
        name = re.sub(r"\s*\([^)]*\)\s*$", "", r.get("name", "").replace(" · 1st Edition", "")).strip()
        info = json.loads(_get("https://db.ygoprodeck.com/api/v7/cardinfo.php?name=" + urllib.parse.quote(name)))["data"][0]
        arts = [ci["image_url"] for ci in info["card_images"]]
        if len(arts) == 1:
            return arts[0] if _loads(arts[0]) else None
        mine = fingerprint(Image.open(io.BytesIO(_get(tcg_url))))
        scored = sorted((distance(mine, fingerprint(Image.open(io.BytesIO(_get(u))))), u) for u in arts)
        if scored[0][0] <= 60 and scored[1][0] - scored[0][0] >= 15 and _loads(scored[0][1]):
            return scored[0][1]
    except Exception as error:
        print("Social: no HD picture for %s (%s)" % (r.get("name"), type(error).__name__))
    return None


def picture_for(r, game="op"):
    """A working picture for one card: TCGplayer first, then a free backup source, else None.
    Added 2026-12-06 after a Yu-Gi-Oh! post went out with an empty card (TCGplayer had no picture)."""
    import re, urllib.parse
    first = card_url(r.get("pid"), "in_1000x1000")
    if game == "ygo" and r.get("number"):  # official HD picture first (owner, 2026-12-17: pictures "really bad quality")
        hd = ygo_hd(r, first)
        if hd:
            return hd
    if r.get("pid") and _loads(first) and _big_enough(first):
        return first
    if game == "ygo":  # YGOPRODeck, by card name
        name = r.get("name", "").replace(" · 1st Edition", "").strip()
        for n in dict.fromkeys([name, re.sub(r"\s*\([^)]*\)\s*$", "", name).strip()]):
            try:
                data = json.loads(urllib.request.urlopen(urllib.request.Request(
                    "https://db.ygoprodeck.com/api/v7/cardinfo.php?name=" + urllib.parse.quote(n),
                    headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())
                url = data["data"][0]["card_images"][0]["image_url"]
                if _loads(url):
                    return url
            except Exception:
                pass
    else:  # by card number: Limitless (the official Bandai pictures do not load in the renderer, which
        # stopped the One Piece carousel on 2026-12-08)
        num = (r.get("number") or "").strip()
        if re.fullmatch(r"[A-Z]+\d*-\d+", num):
            url = "https://limitlesstcg.nyc3.cdn.digitaloceanspaces.com/one-piece/%s/%s_EN.webp" % (num.split("-")[0], num)
            if _loads(url):
                return url
    return None


def _card_back(url, game="ygo"):
    try:
        import io
        import reel_check
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as h:
            return reel_check._is_back(io.BytesIO(h.read()), game)
    except Exception as error:
        print("Social: could not check a picture for a card back (%s)." % type(error).__name__)
        return False


def with_images(rows, n=4, game="op"):
    """The first n rows that have a working picture (saved as "image"). Cards with no picture anywhere are skipped."""
    out = []
    for r in rows:
        if len(out) == n:
            break
        url = picture_for(r, game)
        if url and _card_back(url, game):  # never a card back or "no picture" stand-in (2026-12-24)
            print("Social: skipped %s (its picture is a card back)." % r.get("name"))
        elif url:
            out.append(dict(r, image=url))
        else:
            print("Social: skipped %s (no card picture anywhere)." % r.get("name"))
    return out


def clean_name(name, number=""):
    """Card names from the price list can be long or cut off; keep them readable in captions."""
    name = re.sub(r"\s+-\s+%s\b" % re.escape(number), "", name) if number else name
    if name.count("(") > name.count(")"):  # cut off mid-bracket in the source: close it
        name = name.rstrip(" -") + ")"
    if len(name) > 48:
        name = re.sub(r"\s*\(([^)]{0,200})\)", lambda m: " (%s…)" % m.group(1)[:24].rstrip() if len(m.group(1)) > 26 else m.group(0), name)
    return name.strip()


HOOKS_UP = ("{name} JUMPED {pct}% today, now ${now} 📈", "Biggest move today: {name} up {pct}% to ${now} 📈",
            "{name} went from ${before} to ${now} in one day 📈", "Up {pct}% overnight: {name}, now ${now} 📈")
HOOKS_DOWN = ("{name} CRASHED {pct}% today, now ${now} 📉", "Biggest drop today: {name} down {pct}% to ${now} 📉",
              "{name} fell from ${before} to ${now} in one day 📉", "Down {pct}% overnight: {name}, now ${now} 📉")


def market_hook(rows, day=""):
    """The biggest move as a hook line; the wording rotates by day so it never reads auto-generated
    (owner, 2026-12-13: "have variety of script"). rows: MOVE matches."""
    top = max(rows, key=lambda r: abs(int(r[4])))
    up = int(top[4]) > 0
    pool = HOOKS_UP if up else HOOKS_DOWN
    pick = pool[sum(map(ord, day or datetime.now(timezone.utc).strftime("%Y-%m-%d"))) % len(pool)]
    return pick.format(name=_short_name(top[0]), pct=top[4].lstrip("+-"), now=top[3], before=top[2])


LOOK = {}  # which look each game's last Market Watch got: "manga" / "bounty", or "old" when that failed (the watchdog reads it)


def queue_market(up, down, then_day, now_day, game="op"):
    """The daily carousel: a cover, then one slide per card (at most 8). game "ygo" is the noon Yu-Gi-Oh! one."""
    up, down = up[:4], down[:4]
    rows = up + down
    line = lambda r: "%s %s%s: $%s → $%s (%+d%%)" % ("🟢" if r["percent"] > 0 else "🔴", clean_name(r["name"], r["number"]),
                                                   " (%s)" % r["number"] if r["number"] else "", _money(r["before"]), _money(r["now"]), round(r["percent"]))
    ygo = game == "ygo"
    import captions
    # the plain facts are what _add() compares, so a second run never queues the same day twice; the real captions go in after
    plain = "%s Market Watch · %s\n\n%s\n\n%s" % (captions.NAME[game], now_day, "\n".join(line(r) for r in rows), YGO_TAGS if ygo else TAGS)
    def draw(paths):
        import render
        big = lambda r: r.get("image") or card_url(r.get("pid"), "in_1000x1000")
        # Yu-Gi-Oh! = the Manga look, One Piece = the Bounty Wall look (owner, 2026-12-24); the old look only if it
        # fails, so the post is never missed.
        new = "manga" if ygo else "bounty"
        try:
            if render.render(__import__(new).pages(up, down, then_day, now_day, big), paths):
                LOOK[game] = new
                return
            print("%s look: no browser." % new)
        except Exception as error:
            print("%s look failed, the old look goes out: %s: %s" % (new, type(error).__name__, error))
        LOOK[game] = "old"
        pages = [render.hype_cover_html(up, down, then_day, now_day, big, game)] + [render.hype_card_html(r, i + 1, then_day, now_day, big(r), game) for i, r in enumerate(rows)]
        if not render.render(pages, paths):  # simpler pictures if the browser is missing
            if ygo:  # the simple pictures are One Piece only
                raise RuntimeError("no browser for the Yu-Gi-Oh! pictures")
            market_picture(up, down, "%s to %s" % (then_day, now_day), paths[0])
            for i, r in enumerate(rows):
                card_slide(r, i + 1, then_day, now_day, paths[i + 1])
    made = _add("market-ygo" if ygo else "market", plain, draw, count=1 + len(rows))
    q = _load()
    if made and q and q[-1]["id"].endswith("market-ygo" if ygo else "market"):
        texts = captions.market([line(r) for r in rows], now_day, game)
        q[-1].update(as_made=q[-1]["caption"], caption=texts["ig"], th_text=texts["th"], x_text=texts["x"], tt_text=texts["tt"], yp_text=texts["yp"])
        _save(q)
        try:
            captions.remember()
        except Exception as error:
            print("Caption lines not saved yet: %s" % type(error).__name__)
    return made


YGO_TAGS = "#yugioh #yugiohtcg #yugiohocg #ygo #tcg"
YGO_CREDIT = ""
RUN = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")  # one bot run
MAX_SLIDES = 10  # Instagram's limit for one carousel


def queue_product(product):
    """Products found in the same run with the same heading share one post, one picture each."""
    if product.get("game") == "ygo":
        where = "🇺🇸 Yu-Gi-Oh! TCG" if product.get("region") == "TCG" else "🇯🇵 Yu-Gi-Oh! OCG (Japan)"
        head = "🔔 New %s product:" % where
        line = "%s%s" % (product["title"], "\n📅 Release: " + product["date"] if product.get("date") else "")
        foot = YGO_TAGS
    else:
        head = ("📅 Out today:" if product.get("soon") == "today" else "📅 Out this week:") if product.get("soon") \
            else "🔔 New One Piece product:"
        line = "%s%s%s" % (product["title"], "\n📅 Release: " + product["date"] if product.get("date") else "",
                           "\n🏷️ Premium Bandai" if product.get("premium") else "")
        foot = TAGS

    def draw(path):
        import render
        if not render.render([render.hype_product_html(product)], [path]):
            product_picture(product, path)

    q = _load()
    for item in reversed(q):  # join a post from this run that has not gone out yet
        if (item.get("run") == RUN and item.get("head") == head and not item["ig"] and not item["fb"] and not item.get("th")
                and not item["tries"] and len(item["images"]) < MAX_SLIDES):
            break
    else:
        item = None
    if item is None:
        _add("product", head + "\n" + line + "\n\n" + foot, draw)
        q = _load()
        q[-1].update({"run": RUN, "head": head, "lines": [line], "foot": foot})
        _save(q)
        return
    try:
        import PIL  # noqa: F401
    except ImportError:
        return
    rel = "posts/%s-product-%d.jpg" % (item["made"], len(item["images"]) + 1)
    draw(os.path.join(SITE, rel))
    item["images"].append(rel)
    item["lines"].append(line)
    item["caption"] = (item["head"].replace(" product:", " products:") + "\n" + "\n\n".join(item["lines"]) + "\n\n" + item["foot"])[:2000]
    _save(q)
    print("Social: added %s to the same post." % rel)


# ---------- publishing ----------

def _graph(method, path, base=GRAPH, **params):
    data = urllib.parse.urlencode(params).encode()
    url = base + path + ("" if method == "POST" else "?" + data.decode())
    try:
        req = urllib.request.Request(url, data=data if method == "POST" else None, method=method, headers={"User-Agent": "treasure-map"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read())["error"].get("message", "")
        except Exception:
            msg = ""
        raise RuntimeError("Meta error %s %s" % (e.code, re.sub(r"(EAA|TH)\w{20,}", "[key]", msg)[:160]))


def _live(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20) as r:
            return r.status == 200 and r.headers.get("Content-Type", "").startswith("image/jpeg")
    except OSError:
        return False


def _wait(box, token):
    for _ in range(12):
        if _graph("GET", "/" + box, fields="status_code", access_token=token).get("status_code") == "FINISHED":
            return
        time.sleep(5)


THREADS = "https://graph.threads.net/v1.0"
THREADS_STATE = os.path.join(SITE, "data", "threads.json")


def _fit_text(caption, limit, tags=1, size=len):
    """Shortens a caption to fit a limit: keeps the first lines and the last part (the credit
    line), drops lines from the middle, and keeps only the first few hashtags."""
    lines = caption.split("\n")
    tag = " ".join([w for l in lines if l.startswith("#") for w in l.split()][:tags])
    text = "\n".join(l for l in lines if not l.startswith("#")).strip()

    def build(t):
        return (t + "\n\n" + tag).strip()
    if size(build(text)) <= limit:
        return build(text)
    parts = text.split("\n\n")
    tail = parts[-1] if len(parts) > 1 else ""
    middle = "\n\n".join(parts[:-1] if tail else parts).split("\n")
    while middle:
        middle.pop()
        t = ("\n".join(middle).rstrip() + "\n…\n\n" + tail).strip()
        if size(build(t)) <= limit:
            return build(t)
    return build(tail)[:limit]


def _threads_text(caption):
    """Threads allows 500 characters and one topic tag."""
    return _fit_text(caption, 500, 1)


def _x_size(text):
    """X counts most letters as 1 and emoji and other symbols as 2."""
    return sum(1 if o <= 0x10FF or 0x2000 <= o <= 0x200D or 0x2010 <= o <= 0x201F or 0x2032 <= o <= 0x2037 else 2
               for o in map(ord, text))


KIT_NAME = "post-kit"
_kit_channel = []


def _kit_id():
    """The private post-kit channel. Only the owner (and the bot) can see it."""
    if _kit_channel:
        return _kit_channel[0]
    import bot
    for c in bot.channels():
        if c["type"] == 0 and c["name"] == KIT_NAME:
            _kit_channel.append(c["id"])
            return c["id"]
    me = bot.call("GET", "/%s/@me" % "users")["id"]  # the bot itself
    made = bot.call("POST", "/guilds/%s/channels" % bot.GUILD_ID, {
        "name": KIT_NAME, "type": 0,
        "topic": "Only you can see this. Pictures and text ready to post on X and YouTube.",
        "permission_overwrites": [{"id": bot.GUILD_ID, "type": 0, "deny": str(1024)},
                                  {"id": me, "type": 1, "allow": str(1024 | 2048 | 32768 | 65536)}]})
    print("Post kit: made the private #%s channel." % KIT_NAME)
    _kit_channel.append(made["id"])
    return made["id"]


TT_IN_KIT = True  # owner 2026-12-20: "turn it on but send me to discord as well": drafts AND the TikTok text in every kit
# TikTok drafts paused (owner, 2026-12-18: "stop sending drafts so they do not backlog"; TikTok refused new ones:
# spam_risk_too_many_pending_share). While False: no drafts are sent and every picture kit carries the TikTok text.
TT_DRAFTS = False  # off 2026-12-24 (owner: "stop sending TikTok drafts as well. I will be posting TikTok pictures by myself"); the kit has the text


def send_kit(item):
    """The pictures, then one message per platform with its own caption, so a long press copies just that text. The owner posts
    every picture (2026-12-24)."""
    import bot
    import captions
    import slot_times
    channel, hand = _kit_id(), slot_times.PICTURES == "owner"
    files = lambda rels: [os.path.join(SITE, r) for r in rels]
    mine, other = item.get("images") or [item.get("image", "")], item.get("images_other")
    cap = item["caption"]
    group = ""
    texts = [("Instagram", cap, "ig"), ("Threads", item.get("th_text") or _threads_text(cap), "th")] if hand else []
    # order (owner, 2026-12-30): Instagram, Threads, X, TikTok, Reddit, YouTube; each text its own message (one long press = one text)
    texts += [("X", item.get("x_text") or x_text(cap), "x"), ("TikTok", item.get("tt_text") or tiktok_text(cap), "tt")]
    try:  # a Reddit glitch never blocks the rest of the kit
        group, r_title, r_text = reddit_text(cap)
        texts += [("Reddit title (%s)" % group, r_title, "rd"), ("Reddit text", r_text, "rd")]
    except Exception as error:
        print("Post kit: no Reddit text (%s)" % type(error).__name__)
    texts += [("YouTube", item.get("yp_text") or youtube_post_text(cap), "yp")]
    note = "📦 **Post kit** · ready for you to post · save the pictures · then copy each text below: %s%s" % (
        "  ".join("%d) %s" % (n + 1, t[0]) for n, t in enumerate(texts)),
        " (also in your TikTok drafts)" if TT_DRAFTS and item.get("made", "") >= TT_START else "")
    sets = [(mine, note + ("\nThese first ones are cut for Instagram, the full ones follow" if hand and other else ""))] if hand or not other else []
    if other:
        sets.append((other, "The full pictures, for the other platforms" if hand else note))
    for rels, words in sets:
        paths = files(rels)
        for i in range(0, len(paths), 10):
            bot.send_files(channel, paths[i:i + 10], "" if i else words)
    for name, text, where in texts:  # the button under each text opens its app (owner, 2026-12-31)
        part = ("title" if "title" in name else "text") if where == "rd" else "post" if where == "yp" else ""
        bot.kit_text(channel, captions.limit_tags(text, where)[:1990], where, part, group)


def share_nudge(media_id, token):
    """Tells the owner in #post-kit that an Instagram post is live, so they can share it to
    Facebook themselves (the bot no longer posts there). Never blocks the posting."""
    try:
        import bot
        link = _graph("GET", "/" + media_id, fields="permalink", access_token=token).get("permalink", "")
        bot.call("POST", "/channels/%s/messages" % _kit_id(), {
            "content": "📣 **Now on Instagram** · go share it to Facebook: %s" % link, "allowed_mentions": {"parse": []}})
    except Exception as error:
        print("Post kit: no share reminder: %s" % error)


def youtube_title(caption):
    """A YouTube headline in the style that gets views in this niche (from a YouTube search on
    2026-12-04): one card or product, a big number, a punchy word in caps, under 100 characters."""
    lines = caption.split("\n")
    rows = re.findall(r"^[🟢🔴] (.+?)(?: \((.+?)\))?: \$([\d,.]+) → \$([\d,.]+) \(([+-]\d+)%\)$", caption, re.M)
    if rows:
        name, number, before, now, pct = max(rows, key=lambda r: abs(int(r[4])))
        up = int(pct) > 0
        title = "%s Just %s %s%% to $%s %s" % (name, "JUMPED" if up else "CRASHED", pct, now, "📈" if up else "📉")
        tail = " | Yu-Gi-Oh! TCG" if "Yu-Gi-Oh" in lines[0] else " | One Piece TCG"
    else:
        head = lines[0]
        name = lines[1].strip() if len(lines) > 1 else head
        more = " & More" if "products:" in head else ""
        if "Out today" in head:
            title, tail = "%s%s Is OUT TODAY!" % (name, more), " | One Piece Card Game"
        elif "Out this week" in head:
            title, tail = "%s%s Drops THIS WEEK!" % (name, more), " | One Piece Card Game"
        elif "OCG" in head:
            title, tail = "NEW in Japan: %s%s" % (name, more), " | Yu-Gi-Oh! OCG"
        elif "Yu-Gi-Oh" in head:
            title, tail = "NEW: %s%s" % (name, more), " | Yu-Gi-Oh! TCG"
        elif "One Piece" in head:
            title, tail = "NEW: %s%s Just Revealed" % (name, more), " | One Piece Card Game"
        else:
            title, tail = re.sub(r"^\W+", "", head), ""
    return (title + tail) if len(title + tail) <= 100 else title[:100]


YT_DESKTOP = 60  # YouTube search cuts titles near 60 characters (yt-package skill rules)


def yt_fit(title):
    """yt-package rules: subject first, at most 60 characters, no emoji eating the space."""
    t = re.sub(r"\s*[📈📉🔥]\s*", " ", title).strip()
    t = re.sub(r"\s+", " ", t)
    for cut in (" Market Watch", " · 1st Edition", " Just"):
        if len(t) > YT_DESKTOP:
            t = t.replace(cut, "", 1)
    if len(t) > YT_DESKTOP and " | " in t:
        head, tail = t.rsplit(" | ", 1)
        tail = tail.split(",")[0].strip() if len(head) + len(tail) + 3 > YT_DESKTOP else tail  # keep the subject whole
        if len(head) + len(tail) + 3 > YT_DESKTOP:  # still too long: keep just the game name
            tail = next((g for g in ("Yu-Gi-Oh!", "Yu-Gi-Oh", "One Piece TCG", "One Piece") if g in tail), tail)
        room = YT_DESKTOP - len(tail) - 3
        t = (head if len(head) <= room else head[:room - 1].rstrip() + "…") + " | " + tail
    return t if len(t) <= YT_DESKTOP else t[:YT_DESKTOP - 1].rstrip() + "…"


def youtube_text(title, caption):
    """The YouTube kit message (yt-seo skill rules): the title, two search-facing lines up top
    (they show above "...more"), the caption, then up to 15 plain tags for YouTube's tag box."""
    ygo = "yugioh" in caption.lower() or "yu-gi-oh" in caption.lower()
    game = "Yu-Gi-Oh!" if ygo else "One Piece"
    rows = re.findall(r"^[🟢🔴] (.+?)(?: \((.+?)\))?: \$([\d,.]+) → \$([\d,.]+) \(([+-]\d+)%\)$", caption, re.M)
    names = [re.sub(r"\s*\(.*?\)|\s*·.*$", "", r[0]).strip() for r in rows]
    lead = ""
    if rows:
        top = sorted(rows, key=lambda r: -abs(int(r[4])))[:2]
        moves = ", ".join("%s %s%%" % (re.sub(r"\s*\(.*?\)|\s*·.*$", "", r[0]).strip(), r[4]) for r in top)
        lead = ("Today's biggest %s card price changes: %s.\n"
                "%s TCG market prices from TCGplayer, updated daily.\n\n" % (game, moves, game))
    base = (["yugioh", "yu-gi-oh", "yugioh tcg", "ygo", "yugioh cards"] if ygo
            else ["one piece tcg", "one piece card game", "optcg", "one piece cards"])
    if rows:
        base += ["yugioh card prices", "yugioh market watch"] if ygo else ["one piece card prices", "optcg market watch"]
    tags = []
    for tag in base + [n.lower() for n in names]:
        if tag and tag not in tags and len(tags) < 15:
            tags.append(tag)
    title = yt_fit(title)
    tail = "\n\nTags: " + ", ".join(tags)
    return title + "\n\n" + lead + _fit_text(caption, 1890 - len(title) - len(lead) - len(tail), 5) + tail


MOVE = r"^[🟢🔴] (.+?)(?: \((.+?)\))?: \$([\d,.]+) → \$([\d,.]+) \(([+-]\d+)%\)$"


def _short_name(name):
    return re.sub(r"\s*\(.*?\)|\s*·.*$|\s+-\s+\S+-\S+.*$", "", name).strip()


def _tags(caption, n):
    return " ".join([w for l in caption.split("\n") if l.startswith("#") for w in l.split()][:n])


def x_text(caption, title="", video=False):
    """The X text (user, 2026-12-09: "improve the x descriptions for posts and video"). Written for X,
    not a cut-down Instagram caption: a hook line first, the key numbers, a question that invites
    no questions or calls to action (the user's rule), 2 hashtags, always under 280 (X counts emoji as 2)."""
    lines = [l for l in caption.split("\n")]
    game = "Yu-Gi-Oh!" if "yu-gi-oh" in caption.lower() or "yugioh" in caption.lower() else "One Piece TCG"
    tags = _tags(caption, 2)
    rows = re.findall(MOVE, caption, re.M)
    if rows:  # Market Watch: the biggest move as the hook, then the top risers and fallers
        top = max(rows, key=lambda r: abs(int(r[4])))
        hook = lines[0] if not caption.startswith("📈") and lines[0].strip() else market_hook(rows)
        ups = sorted([r for r in rows if int(r[4]) > 0 and r is not top], key=lambda r: -int(r[4]))
        downs = sorted([r for r in rows if int(r[4]) < 0 and r is not top], key=lambda r: int(r[4]))
        body = ["🟢 %s %s%%" % (_short_name(r[0]), r[4]) for r in ups] + ["🔴 %s %s%%" % (_short_name(r[0]), r[4]) for r in downs]
        for n in range(len(body), -1, -1):  # no questions or calls to action (the user's rule)
            text = "%s\n\nMore %s moves today:\n%s\n\nSource: TCGplayer\n%s" % (hook, game, "\n".join(body[:n]), tags) if n else "%s\n\nSource: TCGplayer\n%s" % (hook, tags)
            if _x_size(text) <= 280:
                return text
        return _fit_text(caption, 280, 2, _x_size)
    clean = [l for l in lines if l.strip() and not l.startswith("#") and not re.search(r"©|not affiliated|Prices:|Counts:|via TCGCSV|Prices change daily", l)]
    hook = re.sub(r"\s*\|.*$", "", title).strip() if title else (clean[0] if clean else "")
    rest = [l for l in clean if l != hook]
    end = "🎥 Full list in the video." if video else ""
    for n in range(len(rest), -1, -1):
        parts = [hook] + (["\n".join(rest[:n])] if n else []) + [end, tags]
        text = "\n\n".join(p for p in parts if p)
        if _x_size(text) <= 280:
            return text
    return _fit_text(caption, 280, 2, _x_size)


REDDIT_GROUP = {"ygo": "r/yugioh", "op": "r/OnePieceTCG"}
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]")


def reddit_text(caption, title="", video=False):
    """Reddit (owner, 2026-12-30: "add Reddit to the gang"): a plain title written for the group, then a plain text.
    No hashtags, no emoji, no questions or calls to action. Returns (group, title, text)."""
    low = caption.lower()
    ygo = "yu-gi-oh" in low or "yugioh" in low
    game, group = ("Yu-Gi-Oh!", REDDIT_GROUP["ygo"]) if ygo else ("One Piece TCG", REDDIT_GROUP["op"])
    plain = lambda t: re.sub(r"[ \t]{2,}", " ", _EMOJI.sub("", t)).strip()
    rows = re.findall(MOVE, caption, re.M)
    day = re.search(r"·\s*([A-Z][a-z]{2} \d{1,2})", caption.split("\n")[0])
    if rows:
        top = max(rows, key=lambda r: abs(int(r[4])))
        full = top[0] + (" (%s)" % top[1] if top[1] else "")
        code = re.findall(r"\(([^()]*)\)", full)
        name = _short_name(full) + (" (%s)" % code[-1] if code and re.search(r"\d", code[-1]) and "…" not in code[-1] else "")
        head = "%s %s %s%% overnight, $%s to $%s. Today's biggest %s price moves" % (
            name, "went up" if int(top[4]) > 0 else "dropped", top[4].lstrip("+-"), top[2], top[3], game)
        line = lambda r: "- %s%s: $%s → $%s (%s%%)" % (plain(r[0]), " (%s)" % r[1] if r[1] else "", r[2], r[3], r[4])
        ups = [line(r) for r in rows if int(r[4]) > 0]
        downs = [line(r) for r in rows if int(r[4]) < 0]
        body = ["Daily TCGplayer market price check%s." % (", " + day.group(1) if day else "")]
        body += ["Up:\n" + "\n".join(ups)] if ups else []
        body += ["Down:\n" + "\n".join(downs)] if downs else []
        body += ["Prices are TCGplayer market prices and change daily."]
        if video:
            body.insert(1, "Full list in the video.")
        return group, head[:300], "\n\n".join(body)
    clean = [plain(l) for l in caption.split("\n") if l.strip() and not l.lstrip().startswith("#")]
    clean = [l for l in clean if l and not l.endswith("?")]
    head = plain(re.sub(r"\s*\|.*$", "", title)) if title else (clean[0] if clean else game)
    rest = [l for l in clean if l != head]
    return group, head[:300], "\n".join(rest).strip() or head


def youtube_post_text(caption):
    """For a YouTube community (picture) post: no title or tag box there, so a hook line, the post,
    and 3 hashtags (no questions or calls to action) (YouTube shows them above the post)."""
    rows = re.findall(MOVE, caption, re.M)
    game = "Yu-Gi-Oh!" if "yu-gi-oh" in caption.lower() or "yugioh" in caption.lower() else "One Piece TCG"
    body = "\n".join(l for l in caption.split("\n") if not l.startswith("#")).strip()
    hook = ""  # newer captions already open with the hook
    text = "\n\n".join(p for p in (hook, body, _tags(caption, 3)) if p)
    return text if len(text) <= 1900 else _fit_text(caption, 1900, 3)


def tiktok_text(caption):
    """TikTok: the full caption with up to 5 hashtags (TikTok allows long captions)."""
    return _fit_text(caption, 1900, 5)


def _threads_wait(box, token):
    for _ in range(12):
        if _graph("GET", "/" + box, base=THREADS, fields="status", access_token=token).get("status") == "FINISHED":
            return
        time.sleep(5)


def _threads_post(urls, caption, user, token):
    text = _threads_text(caption)
    if len(urls) == 1:
        box = _graph("POST", "/%s/threads" % user, base=THREADS, media_type="IMAGE", image_url=urls[0], text=text, access_token=token)["id"]
    else:
        kids = [_graph("POST", "/%s/threads" % user, base=THREADS, media_type="IMAGE", image_url=u, is_carousel_item="true", access_token=token)["id"] for u in urls]
        for k in kids:
            _threads_wait(k, token)
        box = _graph("POST", "/%s/threads" % user, base=THREADS, media_type="CAROUSEL", children=",".join(kids), text=text, access_token=token)["id"]
    _threads_wait(box, token)
    import once
    once.publish("th", user, token, box)


def refresh_threads():
    """The Threads key lasts 60 days. Once a week the bot swaps it for a fresh one and saves
    it back as the THREADS_TOKEN secret, using the SECRET_KEEPER key. Nothing is printed."""
    token, keeper, repo = (os.environ.get(k, "").strip() for k in ("THREADS_TOKEN", "SECRET_KEEPER", "GITHUB_REPOSITORY"))
    if not (token and keeper and repo):
        return token
    try:
        with open(THREADS_STATE, encoding="utf-8") as h:
            state = json.load(h)
    except (FileNotFoundError, ValueError):
        state = {}
    today = datetime.now(timezone.utc)
    last = state.get("refreshed")
    if last and (today - datetime.strptime(last, "%Y-%m-%d").replace(tzinfo=timezone.utc)).days < 7:
        return token
    try:
        new = _graph("GET", "/refresh_access_token", base="https://graph.threads.net", grant_type="th_refresh_token", access_token=token)["access_token"]
        import subprocess
        subprocess.run(["gh", "secret", "set", "THREADS_TOKEN", "--repo", repo], input=new, text=True, check=True,
                       capture_output=True, env=dict(os.environ, GH_TOKEN=keeper))
    except Exception as error:
        print("Threads: could not renew the key yet: %s" % type(error).__name__)
        return token
    state["refreshed"] = today.strftime("%Y-%m-%d")
    with open(THREADS_STATE, "w", encoding="utf-8") as h:
        json.dump(state, h)
    print("Threads: key renewed for another 60 days.")
    return new


TIKTOK = "https://open.tiktokapis.com"
TT_START = "20261220-065"  # 2026-12-20: restarted from here so the posts made while paused do not flood TikTok (was "20261214-06")  # TikTok photo drafts for EVERY picture post (all kinds: Market Watch, spoilers, products, pulls) from here on (owner, 2026-12-14: "generalize that to everything"; was -07, which missed the 1:32 AM spoiler post)


def _tt_pending(item):
    """True while this picture post still has to go to the TikTok drafts. Older posts never do."""
    if not TT_DRAFTS:
        return False
    flag = item.get("tt", False if item.get("made", "") >= TT_START else True)
    return flag is False and item.get("tt_tries", 0) < 5


def _tt_call(path, body=None, token=None, form=None):
    data = urllib.parse.urlencode(form).encode() if form else json.dumps(body or {}).encode()
    head = {"Content-Type": "application/x-www-form-urlencoded" if form else "application/json; charset=UTF-8"}
    if token:
        head["Authorization"] = "Bearer " + token
    q = urllib.request.Request(TIKTOK + path, data=data, headers=head, method="POST")
    try:
        with urllib.request.urlopen(q, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read() or b"{}")


def tiktok_token():
    """A fresh 24-hour TikTok key from the TIKTOK_REFRESH_TOKEN secret. If TikTok hands back a new
    refresh key, it is saved back as the secret with SECRET_KEEPER. Nothing is printed."""
    key, secret, refresh = (os.environ.get(k, "").strip() for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"))
    if not (key and secret and refresh):
        return ""
    r = _tt_call("/v2/oauth/token/", form={"client_key": key, "client_secret": secret,
                                           "grant_type": "refresh_token", "refresh_token": refresh})
    if "access_token" not in r:
        print("TikTok: could not get a key (%s). Tell the Social Agent." % r.get("error"))
        return ""
    new = r.get("refresh_token", refresh)
    keeper, repo = os.environ.get("SECRET_KEEPER", "").strip(), os.environ.get("GITHUB_REPOSITORY", "").strip()
    if new != refresh and keeper and repo:
        try:
            import subprocess
            subprocess.run(["gh", "secret", "set", "TIKTOK_REFRESH_TOKEN", "--repo", repo], input=new, text=True,
                           check=True, capture_output=True, env=dict(os.environ, GH_TOKEN=keeper))
            print("TikTok: refresh key renewed.")
        except Exception as error:
            print("TikTok: could not save the new refresh key: %s" % type(error).__name__)
    tiktok_whoami(r["access_token"])
    tiktok_diag(r["access_token"])
    return r["access_token"]


def tiktok_whoami(token):
    """Once: tells the owner in the private #post-kit which TikTok account the drafts go to (owner, 2026-12-17:
    drafts reported sent but "Not there"). Never printed in the public log."""
    flag = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "tiktok_whoami.json")
    if os.path.exists(flag) or not os.environ.get("DISCORD_TOKEN", "").strip():
        return
    try:
        q = urllib.request.Request("https://open.tiktokapis.com/v2/user/info/?fields=display_name,avatar_url",
                                   headers={"Authorization": "Bearer " + token})
        with urllib.request.urlopen(q, timeout=30) as r:
            name = json.loads(r.read())["data"]["user"].get("display_name", "?")
        import bot
        bot.call("POST", "/channels/%s/messages" % _kit_id(), {"content": "🔎 TikTok drafts are going to the TikTok account named: **%s**. If that is not the cards account, tell the Social Agent." % name[:60], "allowed_mentions": {"parse": []}})
        with open(flag, "w") as h:
            json.dump({"sent": time.strftime("%Y-%m-%d")}, h)
        print("TikTok: account name sent to the post kit.")
    except Exception as error:
        print("TikTok: account check not sent: %s" % type(error).__name__)


TT_DIAG_IDS = [  # today's drafts (Dec 17): YGO 20:31 arrived, the rest did not
    ("YGO Market Watch 20:31", "v2.7720373972444940302"), ("OP Market Watch 21:09", "v2.7720383526197315598"),
    ("OP fix 21:31", "v2.7720388981841922062"), ("OP fix2 21:51", "v2.7720394128768731149"),
    ("Spoiler 21:51", "v2.7720394248923662349"), ("OP fix3 22:04", "v2.7720397377017907213"),
    ("OP resend 22:41", "v2.7720407064727586830")]


def tiktok_diag(token):
    """Once: TikTok's own final status for today's drafts + the account's posting info, to the private #post-kit
    (owner, 2026-12-17: "can we check anything else to make sure nothing is broken?")."""
    flag = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "tiktok_diag.json")
    if os.path.exists(flag) or not os.environ.get("DISCORD_TOKEN", "").strip():
        return
    lines = ["🔎 TikTok check (what TikTok itself says):"]
    for label, pid in TT_DIAG_IDS:
        st = _tt_call("/v2/post/publish/status/fetch/", {"publish_id": "p_inbox_url~" + pid}, token=token)
        d, e = st.get("data", {}), st.get("error", {})
        lines.append("• %s: %s%s%s" % (label, d.get("status", "?"), (" · reason " + str(d.get("fail_reason"))) if d.get("fail_reason") else "",
                                        (" · error " + str(e.get("code"))) if e.get("code") not in (None, "ok") else ""))
    ci = _tt_call("/v2/post/publish/creator_info/query/", {}, token=token)
    d, e = ci.get("data", {}), ci.get("error", {})
    lines.append("• Account posting info: privacy options %s, max video %s s, error %s" % (
        ",".join(d.get("privacy_level_options") or []) or "?", d.get("max_video_post_duration_sec", "?"), e.get("code")))
    try:
        import bot
        bot.call("POST", "/channels/%s/messages" % _kit_id(), {"content": "\n".join(lines)[:1900], "allowed_mentions": {"parse": []}})
        with open(flag, "w") as h:
            json.dump({"sent": time.strftime("%Y-%m-%d"), "lines": lines}, h, indent=1)
        print("TikTok: check sent to the post kit.")
    except Exception as error:
        print("TikTok: check not sent: %s" % type(error).__name__)


def _u16(text):
    """Length the way TikTok counts it (UTF-16 units)."""
    return len(text.encode("utf-16-le")) // 2


def tiktok_parts(caption):
    """TikTok photo post: the hook as the bold title (max 90), the rest as the caption, nothing said twice."""
    lines = caption.strip().split("\n")
    rows = re.findall(MOVE, caption, re.M)
    first = lines[0].strip()
    if rows and first.startswith("📈") and "Market Watch ·" not in first:  # older Market Watch caption without a hook line
        title, rest = market_hook(rows), caption
    else:
        title, rest = first, "\n".join(lines[1:]).strip()
    if _u16(title) > 90:  # TikTok counts UTF-16 units (an emoji is 2-3), not Python letters: Dec 21 a 🗺️ title was 91 and got invalid_params
        while _u16(title + "…") > 90:
            title = title[:-1]
        if " " in title[40:]:  # end on a whole word
            title = title[:title.rfind(" ")]
        title = title.rstrip(" ,:;-") + "…"
    return title, tiktok_text(rest)


def _tt_fit(item):
    """TikTok photo drafts take at most 1080x1920 (Dec 22: 1125x2000 pictures got picture_size_check_failed 5 times).
    Bigger pictures get a same-shape, smaller copy next to them (the original is never touched); returns site paths."""
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    out = []
    for rel in item.get("images_other") or item.get("images") or [item["image"]]:
        try:
            from PIL import Image
            with Image.open(os.path.join(root, rel)) as im:
                w, h = im.size
                if w <= 1080 and h <= 1920:
                    out.append(rel)
                    continue
                fit = rel[:-4] + "-tt.jpg"
                if not os.path.exists(os.path.join(root, fit)):
                    s = min(1080 / w, 1920 / h)
                    im.convert("RGB").resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS).save(os.path.join(root, fit), "JPEG", quality=92)
                out.append(fit)
        except Exception:  # no local file or no Pillow: send the original as before
            out.append(rel)
    return out


def tiktok_draft(urls, caption, token):
    """Sends the pictures to the TikTok inbox as a photo draft WITH title + caption; the owner taps Post
    (owner, 2026-12-14: "only post the cariusels and i will post the video")."""
    title, desc = tiktok_parts(caption)
    r = _tt_call("/v2/post/publish/content/init/", {
        "post_info": {"title": title, "description": desc},
        "source_info": {"source": "PULL_FROM_URL", "photo_cover_index": 0, "photo_images": urls[:35]},
        "post_mode": "MEDIA_UPLOAD", "media_type": "PHOTO"}, token=token)
    if r.get("error", {}).get("code") != "ok":
        raise RuntimeError("TikTok said %s" % r.get("error", {}).get("code"))
    pid = r["data"]["publish_id"]
    for _ in range(12):
        time.sleep(5)
        try:
            st = _tt_call("/v2/post/publish/status/fetch/", {"publish_id": pid}, token=token).get("data", {})
        except (OSError, ValueError):  # TikTok has the draft already: a lost answer must not send it again
            st = {}
        if st.get("status") == "FAILED":
            raise RuntimeError("TikTok draft failed: %s" % st.get("fail_reason"))
        if st.get("status") in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"):
            print("TikTok: %s (publish_id %s)." % (st["status"], pid))
            try:  # which TikTok account got it (Dec 17: owner saw no drafts arrive)
                q = urllib.request.Request(TIKTOK + "/v2/user/info/?fields=display_name,username", headers={"Authorization": "Bearer " + token})
                with urllib.request.urlopen(q, timeout=30) as r:
                    u = json.loads(r.read()).get("data", {}).get("user", {})
                n = u.get("username") or ""  # masked: logs can be public, never print a full username
                print("TikTok: sent to account @%s%s (%d letters)." % (n[:2], "*" * max(0, len(n) - 2), len(n)))
            except Exception as error:
                print("TikTok: could not read the account name (%s)." % type(error).__name__)
            return
    # still processing: counted as sent so it is never sent twice; tiktok_confirm() asks again on the next runs
    print("TikTok: still %s after 60 s (publish_id %s)." % (st.get("status"), pid))
    return pid


def tiktok_confirm(q, token):
    """Drafts TikTok had not finished when we stopped waiting (item["tt_wait"]): ask until it says delivered or refused.
    Refused = the draft goes out again below, instead of counting as sent forever (owner, 2026-12-22: "I just want to make
    sure that they have been sent"). Returns True when something changed."""
    changed = False
    for item in q:
        pid = item.get("tt_wait")
        if not pid:
            continue
        try:
            st = _tt_call("/v2/post/publish/status/fetch/", {"publish_id": pid}, token=token).get("data", {})
        except (OSError, ValueError):
            continue  # no answer: asked again next run
        if st.get("status") in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"):
            print("TikTok: delivered after all (%s)." % item["id"])
        elif st.get("status") == "FAILED":
            print("TikTok: refused later (%s): %s" % (item["id"], st.get("fail_reason")))
            item["tt"], item["tt_tries"] = False, item.get("tt_tries", 0) + 1
        else:
            continue
        del item["tt_wait"]
        changed = True
    return changed


def _started(item):
    return any(item.get(k) is True for k in ("ig", "fb", "th", "kit", "tt"))


def check(item):
    """The checker (reel_check.py) looks at a picture post once, before anything goes out (owner, 2026-12-23). A clear mistake
    puts "hold" on it. A check that can't run never blocks a post: "checked" stays off and the watchdog says so."""
    if item.get("checked") or item.get("hold") or _started(item):
        return
    try:
        import reel_check
        if reel_check._kind(item) != "photo":
            item["caption"] = reel_check.english(item.get("caption", ""))
        found, notes = reel_check.picture_faults(item, SITE)
    except Exception as error:
        print("Picture check: %s could not be checked (%s)." % (item["id"], type(error).__name__))
        return
    item["checked"] = True
    if found:
        item["hold"] = reel_check.words(found)[:300]
    print("Picture check: %s: %s %s" % (item["id"], item.get("hold") or "good", notes or ""))


def held(item):
    """True while a post with a mistake waits. The owner is told once; their 👍 on that message lets it go out as it is."""
    if not item.get("hold") or item.get("hold_ok") or _started(item):
        return False
    if DRY:
        print("DRY_RUN would hold %s and tell the owner: %s" % (item["id"], item["hold"]))
        return True
    import hold
    import saveflag
    try:
        if item.get("hold_msg"):
            if item.get("hold_no"):  # Done without a 👍: it stays unposted
                return True
            said = hold.okayed(item["hold_msg"])
            item["hold_ok"], item["hold_no"] = bool(said), said is None
            return not said
        item["hold_msg"] = hold.ask("A picture post (%s)" % item["id"], BASE_URL + (item.get("images") or [item.get("image", "")])[0], item["hold"])
    except Exception as error:
        print("Hold: could not tell the owner (%s), tried again next run." % type(error).__name__)
        return True

    def change(q):
        q = q if isinstance(q, list) else []
        for x in q:
            if x.get("id") == item["id"]:
                if x.get("hold_msg"):
                    return None
                x.update({k: item[k] for k in ("checked", "hold", "hold_msg") if k in item})
                return q
        q.append(dict(item))
        return q
    saveflag.push_json("data/social_queue.json", change, "On hold: " + item["id"], lambda q: json.dumps(q[-60:], indent=1))  # told only once
    return True


def publish():
    import saveflag
    token, page, ig = (os.environ.get(k, "").strip() for k in ("META_PAGE_TOKEN", "META_PAGE_ID", "META_IG_ID"))
    th_user = os.environ.get("THREADS_ID", "").strip()
    th_token = refresh_threads() if th_user else ""
    meta = bool(token and page and ig)
    kit = bool(os.environ.get("DISCORD_TOKEN", "").strip())
    tt_on = bool(os.environ.get("TIKTOK_REFRESH_TOKEN", "").strip())
    tt_token = None  # fetched only when a draft is due
    if tt_on and not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "tiktok_diag.json")):
        tt_token = tiktok_token() or None  # once: the account check for the post kit
    q, changed = _load(), False
    try:
        import watch_spoilers
        hold = watch_spoilers.HOLD
    except Exception:
        hold = True
    import stories
    try:  # Instagram stories: their pictures go online with the post's own (owner, 2026-12-21)
        changed = stories.prepare(q) or changed
    except Exception as error:  # stories never block the real posts
        print("Stories: skipped (%s)." % type(error).__name__)
    if tt_on and not DRY and any(i.get("tt_wait") for i in q):
        tt_token = tt_token or tiktok_token() or None
        changed = bool(tt_token and tiktok_confirm(q, tt_token)) or changed
    import slot_times
    hand = slot_times.PICTURES == "owner"
    for item in q:
        item["caption"] = no_credit(item.get("caption", ""))
        if hold and "-spoiler" in item.get("id", ""):
            continue  # spoiler posts wait for the owner's OK (owner, 2026-12-11: "before u post")
        social_done = not meta or (item["ig"] and (item["fb"] or not FACEBOOK) and (item.get("th", True) or not th_token)) or item["tries"] >= 5
        tt_wait = tt_on and _tt_pending(item)
        if social_done and (item.get("kit", True) or not kit) and not tt_wait:
            continue
        urls = [BASE_URL + r for r in item.get("images") or [item["image"]]]
        # card carousels: Instagram gets the 4:5 slides, Threads/TikTok/Discord the original uncropped photos (owner, 2026-12-21)
        others = [BASE_URL + r for r in item.get("images_other") or []] or urls
        if not all(_live(u) for u in urls + [u for u in others if u not in urls]):
            continue  # the site has not published every picture yet
        if not item.get("checked"):
            check(item)  # photos from the timed list; the bot's own posts were checked when they were made
            changed = True
        if item.get("hold") and not item.get("hold_ok"):
            changed = True
            if held(item):
                continue
        if not item.get("ig") and not item.get("th") and item.get("kit") is not True:
            try:  # today's rewritten texts + fresh hashtags for every platform, once, before the first one (owner, 2026-12-24)
                import captions
                captions.prepare(item)
            except Exception as error:
                print("Fresh captions skipped: %s" % type(error).__name__)
        if kit and item.get("kit") is False:
            try:
                send_kit(item)
                item["kit"] = True
                saveflag.mark_queue(item["id"], "kit", item)  # saved at once: never sent twice
                changed = True
                print("Post kit: sent (%s)." % item["id"])
            except (Exception) as error:  # the kit never blocks the real posts
                print("Post kit: will try again later: %s" % error)
        if hand and not social_done:  # the owner posts it: in the kit = handed over, nothing goes on Instagram or Threads by itself
            if item.get("kit") is True:
                item["ig_by_hand"] = item["ig"] = item["th"] = True
                saveflag.mark_queue(item["id"], "ig", item)
                saveflag.mark_queue(item["id"], "th", item)
                changed = True
        elif not social_done:
            changed = _post_meta(item, urls, meta, token, page, ig, kit, th_token, th_user, saveflag, others) or changed
        if tt_wait and (item["ig"] or not meta or item["tries"] >= 5):
            try:
                if tt_token is None:
                    tt_token = tiktok_token()
                if not tt_token:
                    raise RuntimeError("no TikTok key")
                tt_urls = [BASE_URL + r for r in _tt_fit(item)]
                if DRY:
                    print("DRY_RUN would send a TikTok photo draft (%s): %d pictures, title %r" % (item["id"], len(tt_urls), tiktok_parts(item["caption"])[0]))
                elif not all(_live(u) for u in tt_urls):
                    print("TikTok: waiting for the resized pictures to go online (%s)." % item["id"])  # not counted as a try
                else:
                    waiting = tiktok_draft(tt_urls, item.get("tt_text") or item["caption"], tt_token)
                    item["tt"] = True
                    if waiting:
                        item["tt_wait"] = waiting
                    saveflag.mark_queue(item["id"], "tt", item)  # saved at once: never sent twice
                    print("TikTok: photo draft sent (%s)." % item["id"])
            except (RuntimeError, OSError, KeyError, ValueError) as error:
                item["tt_tries"] = item.get("tt_tries", 0) + 1
                print("TikTok: will try again later: %s" % error)
                if item["tt_tries"] >= 5 and kit:  # gave up: the owner still gets the TikTok text in the kit
                    try:
                        import bot
                        channel = _kit_id()
                        bot.call("POST", "/channels/%s/messages" % channel, {"content": "⚠️ TikTok draft failed (%s), its TikTok text is in the post kit. Tell the Social Agent." % item["id"], "allowed_mentions": {"parse": []}})
                        bot.call("POST", "/channels/%s/messages" % channel, {"content": tiktok_text(item.get("tt_text") or item["caption"]), "allowed_mentions": {"parse": []}})
                    except Exception as kit_error:
                        print("Post kit: TikTok text not sent: %s" % type(kit_error).__name__)
            changed = True
    try:
        changed = stories.post(q, token, ig) or changed
    except Exception as error:
        print("Stories: skipped (%s)." % type(error).__name__)
        changed = True
    if changed:
        _save(q)


def _post_meta(item, urls, meta, token, page, ig, kit, th_token, th_user, saveflag, others=None):
    """Instagram, Facebook and Threads for one queue item (unchanged; moved out of publish() 2026-12-14)."""
    import once
    if True:
        try:
            if not item["ig"] and once.live("ig", ig, token, item["caption"], retry=item["tries"] > 0):
                item["ig"] = True
                saveflag.mark_queue(item["id"], "ig", item)
            if not item["ig"]:
                if len(urls) == 1:
                    box = _graph("POST", "/%s/media" % ig, image_url=urls[0], caption=item["caption"], access_token=token)["id"]
                else:
                    kids = [_graph("POST", "/%s/media" % ig, image_url=u, is_carousel_item="true", access_token=token)["id"] for u in urls]
                    for k in kids:
                        _wait(k, token)
                    box = _graph("POST", "/%s/media" % ig, media_type="CAROUSEL", children=",".join(kids), caption=item["caption"], access_token=token)["id"]
                _wait(box, token)
                pub = once.publish("ig", ig, token, box)
                item["ig"] = True
                saveflag.mark_queue(item["id"], "ig", item)  # saved at once: never posted twice
                print("Social: posted to Instagram (%s)." % item["id"])
                if kit and not FACEBOOK:
                    share_nudge(pub.get("id"), token)
            if FACEBOOK and not item["fb"]:
                if len(urls) == 1:
                    _graph("POST", "/%s/photos" % page, url=urls[0], message=item["caption"], access_token=token)
                else:
                    ids = [_graph("POST", "/%s/photos" % page, url=u, published="false", access_token=token)["id"] for u in urls]
                    extra = {"attached_media[%d]" % i: json.dumps({"media_fbid": x}) for i, x in enumerate(ids)}
                    _graph("POST", "/%s/feed" % page, message=item["caption"], access_token=token, **extra)
                item["fb"] = True
                saveflag.mark_queue(item["id"], "fb", item)
                print("Social: posted to Facebook (%s)." % item["id"])
            if th_token and item.get("th") is False:
                if not once.live("th", th_user, th_token, _threads_text(item.get("th_text") or item["caption"]), retry=item["tries"] > 0):
                    _threads_post(others or urls, item.get("th_text") or item["caption"], th_user, th_token)
                item["th"] = True
                saveflag.mark_queue(item["id"], "th", item)
                print("Social: posted to Threads (%s)." % item["id"])
        except (RuntimeError, OSError, KeyError) as error:
            item["tries"] += 1
            print("Social: will try again later: %s" % error)
        return True
