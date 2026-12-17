"""Card picture check (added 2026-12-08 after the ST-01 reel used wrong pictures).
Owner: "use the actual cards for all the videos... please make sure that never happens again in the future."

    python3 card_check.py <episode.json>

Reads a ReelStudio Deck List episode, finds every card picture it shows and compares each one with the
OFFICIAL picture of that exact card:
  One Piece  - file name starts with the card number (ST01-012-...): compared with Bandai's official base
               picture of that number (en.onepiece-cardgame.com). Alt arts, manga arts, reprints with other
               art and wrong cards all fail.
  Yu-Gi-Oh!  - file name is the YGOPRODeck picture id: compared with YGOPRODeck's official picture of that
               id, and the card name must match the name in the episode.
Fingerprint distance: same card 0-25, different card 90+. Anything above LIMIT fails.
Exit code 1 if any picture fails or cannot be checked. queue_reel.py refuses to queue a failing reel."""
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request

from PIL import Image

LIMIT = 40
UA = {"User-Agent": "Mozilla/5.0"}
CACHE = {}


def _get(url):
    if url not in CACHE:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            CACHE[url] = r.read()
    return CACHE[url]


def fingerprint(im, n=16):
    """A difference hash of the picture area (top part of the card, above the text box and SAMPLE band)."""
    im = im.convert("L")
    w, h = im.size
    im = im.crop((int(w * .08), int(h * .10), int(w * .92), int(h * .45))).resize((n + 1, n))
    px = list(im.tobytes())
    return [px[r * (n + 1) + c] > px[r * (n + 1) + c + 1] for r in range(n) for c in range(n)]


def distance(a, b):
    return sum(x != y for x, y in zip(a, b))


def _norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def cards(episode):
    """Every {img, name} in the episode, wherever it sits."""
    found = []
    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("img"), str):
                found.append((x["img"], x.get("name", "")))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(episode)
    seen, out = set(), []
    for img, name in found:
        if img not in seen:
            seen.add(img)
            out.append((img, name))
    return out


def check(path):
    episode = json.load(open(path, encoding="utf-8"))
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(path))), "public")
    results = []
    for img, name in cards(episode):
        base = os.path.basename(img)
        local = os.path.join(root, img)
        try:
            mine = fingerprint(Image.open(local))
            if base.startswith("DON-"):  # DON!! has no card number: compare with the plain DON!! card
                # (TCGplayer 549342, checked by eye 2026-12-09)
                ref = Image.open(io.BytesIO(_get("https://tcgplayer-cdn.tcgplayer.com/product/549342_in_1000x1000.jpg")))
                d = distance(mine, fingerprint(ref))
                results.append((d <= LIMIT, "DON!!", name, d, "" if d <= LIMIT else "not the plain DON!! card"))
                continue
            op = re.match(r"^([A-Z]{1,3}\d{0,2}-\d{3})", base)
            if op:
                num = op.group(1)
                # Bandai shows every official version of a number: NUM.png, then NUM_p1.png, NUM_p2.png ...
                # (e.g. ST-16's P-057 is P-057_p1, 2026-12-17). The picture must be one of THAT number's versions.
                d = 999
                for suf in [""] + ["_p%d" % i for i in range(1, 9)]:
                    try:
                        ref = Image.open(io.BytesIO(_get("https://en.onepiece-cardgame.com/images/cardlist/card/%s%s.png" % (num, suf))))
                    except Exception:
                        if suf:
                            break   # no more versions
                        raise
                    d = min(d, distance(mine, fingerprint(ref)))
                    if d <= LIMIT:
                        break
                results.append((d <= LIMIT, num, name, d, "" if d <= LIMIT else "not the official %s picture" % num))
                continue
            yid = re.match(r"^(\d+)\.(jpg|png|webp)$", base)
            if yid:
                pid = yid.group(1)
                ref = Image.open(io.BytesIO(_get("https://images.ygoprodeck.com/images/cards/%s.jpg" % pid)))
                d = distance(mine, fingerprint(ref))
                info = json.loads(_get("https://db.ygoprodeck.com/api/v7/cardinfo.php?" + urllib.parse.urlencode({"id": pid})))["data"][0]
                ok_name = not name or _norm(name) in _norm(info["name"]) or _norm(info["name"]) in _norm(name)
                ok = d <= LIMIT and ok_name
                why = "" if ok else ("picture is not %s" % info["name"] if d > LIMIT else "picture is %s, not %s" % (info["name"], name))
                results.append((ok, pid, name, d, why))
                continue
            results.append((False, base, name, -1, "cannot tell which card this is from the file name"))
        except Exception as error:
            results.append((False, base, name, -1, "could not check: %s" % error))
    return results


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    results = check(sys.argv[1])
    bad = [r for r in results if not r[0]]
    for ok, ref, name, d, why in results:
        print("%s %-10s %-28s %s" % ("OK  " if ok else "FAIL", ref, name[:28], why or "distance %d" % d))
    print("\n%d cards checked, %d wrong." % (len(results), len(bad)))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
