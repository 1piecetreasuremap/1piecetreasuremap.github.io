"""The Bounty Wall look for the daily One Piece Market Watch pictures (owner picked it 2026-12-24): a dark wall of old
bounty posters (our own design and invented pirates, assets/bounty), the day's card on the front poster, price = bounty,
green = up, red = down. pages() gives the HTML pages; render.py photographs them. If anything here fails,
social.queue_market falls back to the old look and the watchdog says so ("op-bounty")."""
import base64
import os
import re

from manga import FONTS, esc, money, pct, size

ART = os.path.abspath(os.path.join(FONTS, "..", "bounty"))
INK, GREEN, RED = "#22120a", "#0f7a3b", "#b3152b"
FILES = {"Rye": "Rye-Regular.ttf", "Anton": "Anton-Regular.ttf", "Kreon": "Kreon.ttf"}
PRINTING = re.compile(r"art|parallel|manga|gold|silver|foil|\bsp\b|\btr\b|promo|reprint|pre-?release|tournament|winner|champion|box|pack|"
                      r"collection|edition|vol|stamp|anniversary|event|judge|wanted|textured|jolly|full|super|store|regional|participa", re.I)
CSS = "".join("@font-face{font-family:%s;src:url('file://%s/%s')}" % (k, FONTS, v) for k, v in FILES.items()) + (
    "*{margin:0;box-sizing:border-box}html,body{width:1080px;height:1350px;overflow:hidden}body{position:relative;background:#120a06}.a{position:absolute;white-space:nowrap}")


def data(name):  # inside the page, so the picture upscaler spends its time on the cards only
    with open(os.path.join(ART, name), "rb") as f:
        return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()


def parts(r):
    """("Mr.3 (Galdino)", "Full Art · ST38-011"): what tells the printing goes on the small line, a nickname stays in the name."""
    name, number = r["name"], (r.get("number") or "").strip()
    if number:
        name = re.sub(r"\s+-\s+%s\b" % re.escape(number), "", name)
    name, _, edition = name.partition(" · ")
    small = [edition] if edition else []
    for whole, tag in re.findall(r"(\(([^()]*)(?:\)|$))", name):
        tag = re.split(r"\s+-", tag.strip())[0]
        if re.fullmatch(r"[\d/ -]*", tag):  # only the card number again
            name = name.replace(whole, " ")
        elif PRINTING.search(tag) or not whole.endswith(")"):
            name = name.replace(whole, " ")
            small.append(tag if len(tag) <= 30 else tag[:30].rsplit(" ", 1)[0].rstrip(" -") + "…")
    name = re.sub(r"(?<=[^\s(])\(", " (", re.sub(r"\s+", " ", name)).strip(" -")
    return name or r["name"], " · ".join(small + ([number] if number else []))


def text(t, x, y, w, px, font, color, extra=""):
    return "<div class='a' style=\"left:%dpx;top:%dpx;width:%dpx;font:%dpx/1.12 %s;color:%s;%s\">%s</div>" % (
        x, y, w, size(t, FILES[font], px, w, 14), font, color, extra, esc(t))


def title(t, x, y, w, px, h):
    """The card name in a space h tall: one line, or two when one line would be too small to read."""
    fit = lambda s, p: size(s, FILES["Rye"], p, w, 14)
    p = fit(t, px)
    if p >= px * .55 or " " not in t:
        return text(t, x, y + (h - int(p * 1.12)) // 2, w, px, "Rye", INK, "text-align:center;")
    ws = t.split()
    k = min(range(1, len(ws)), key=lambda k: abs(len(" ".join(ws[:k])) - len(" ".join(ws[k:]))))
    a, b = " ".join(ws[:k]), " ".join(ws[k:])
    p = min(fit(a, 46), fit(b, 46))
    top = y + (h - int(p * 2.1)) // 2
    return text(a, x, top, w, p, "Rye", INK, "text-align:center;") + text(b, x, top + int(p * 1.05), w, p, "Rye", INK, "text-align:center;")


def poster(r, wall, paper, img, then_day, now_day):
    up = r["percent"] > 0
    color = GREEN if up else RED
    name, small = parts(r)
    line = lambda y: "<div class='a' style='left:222px;top:%dpx;width:636px;height:5px;background:%s'></div>" % (y, INK)
    head = "BOUNTY UP" if up else "BOUNTY DOWN"
    body = (
        "<div class='a' style=\"inset:0;background:url('%s') center/cover\"></div><div class='a' style='inset:0;transform:rotate(%ddeg)'>" % (wall, -2 if up else 2)
        + "<div class='a' style=\"left:176px;top:36px;width:728px;height:1278px;background:url('%s') center/112%% 108%%;box-shadow:0 0 0 3px #0007,0 24px 70px 20px #000\"></div>" % paper
        + text(head, 210, 54, 660, 136, "Rye", color, "text-align:center;")
        + "<div class='a' style='left:292px;top:196px;width:496px;height:692px;border-radius:22px;overflow:hidden;background:#fff;box-shadow:0 0 0 14px #140c08'>"
          "<img style='display:block;width:100%%;height:100%%;object-fit:contain' src='%s'></div>" % esc(img)
        + title(name, 216, 904, 648, 82, 98) + line(1006)
        + text(money(r["now"]), 220, 1014, 370, 124, "Rye", INK)
        + text("WAS %s · %s" % (money(r["before"]), then_day.upper()), 224, 1170, 380, 38, "Anton", INK)
        + "<div class='a' style='left:602px;top:1034px;width:262px;height:140px;background:%s;border:6px double #fff;border-radius:18px;transform:rotate(-6deg);box-shadow:0 6px 14px #0007'></div>" % color
        + text(pct(r), 614, 1044, 238, 112, "Anton", "#fff", "text-align:center;height:120px;line-height:120px;transform:rotate(-6deg);")
        + text(" · ".join(x for x in (small, now_day) if x), 224, 1222, 632, 32, "Anton", color)
        + text("TCGplayer market price, this exact printing. A guide, not advice.", 224, 1266, 632, 24, "Kreon", INK) + "</div>")
    return "<!doctype html><html><head><meta charset='utf-8'><style>" + CSS + "</style></head><body>" + body + "</body></html>"


def cover(rows, wall, paper, img_for, now_day):
    """The first picture: every card of the day pinned on the wall, so it never looks like the slide after it
    (owner, 2026-12-24: "for one piece, there is a duplicate picture")."""
    slip = lambda x, y, w, h, turn: ("<div class='a' style=\"left:%dpx;top:%dpx;width:%dpx;height:%dpx;transform:rotate(%.1fdeg);background:url('%s') center/115%% 115%%;"
                                     "box-shadow:0 0 0 2px #0007,0 14px 34px 6px #000c\">" % (x, y, w, h, turn, paper))
    body = ("<div class='a' style=\"inset:0;background:url('%s') center/cover\"></div>" % wall
            + slip(50, 30, 980, 206, -1) + text("MARKET WATCH", 40, 8, 900, 124, "Rye", INK, "text-align:center;")
            + text("ONE PIECE CARD PRICES · %s" % now_day.upper(), 40, 146, 900, 40, "Anton", INK, "text-align:center;") + "</div>")
    groups = [g for g in ([r for r in rows if r["percent"] > 0], [r for r in rows if r["percent"] <= 0]) if g]
    for k, group in enumerate(groups):
        n = len(group)
        w = min(250, (1040 - 14 * (n - 1)) // n)
        cw = w - 24
        ch = int(cw * 1.396)
        h = ch + 112
        x0 = (1080 - n * w - 14 * (n - 1)) // 2
        y = (262 if k == 0 else 802) if len(groups) == 2 else 480
        for i, r in enumerate(group):
            color = GREEN if r["percent"] > 0 else RED
            body += (slip(x0 + i * (w + 14), y + (i % 2) * 14, w, h, (-1.6, 1.4, -1.0, 1.8)[i % 4])
                     + "<img class='a' style='left:12px;top:12px;width:%dpx;height:%dpx;object-fit:contain;border-radius:10px;background:#fff' src='%s'>" % (cw, ch, esc(img_for(r)))
                     + "<div class='a' style='left:12px;top:%dpx;width:%dpx;height:80px;border-radius:10px;background:%s'></div>" % (ch + 22, cw, color)
                     + text(pct(r), 20, ch + 24, cw - 16, 66, "Anton", "#fff", "text-align:center;") + "</div>")
    body += text("TCGplayer market price. A guide, not advice.", 40, 1310, 1000, 24, "Kreon", "#e8d9b8", "text-align:center;text-shadow:0 0 6px #000,0 0 6px #000;")
    return "<!doctype html><html><head><meta charset='utf-8'><style>" + CSS + "</style></head><body>" + body + "</body></html>"


def pages(up, down, then_day, now_day, img_for):
    rows = up + down
    walls, paper = [data("wall%d.jpg" % k) for k in range(1, 5)], data("paper.jpg")
    return [cover(rows, walls[0], paper, img_for, now_day)] + [
        poster(r, walls[(i + 1) % 4], paper, img_for(r), then_day, now_day) for i, r in enumerate(rows)]
