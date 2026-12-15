"""Shared helpers for the idea-reel episode builders (pictures, credits, sound list)."""
import json, os, time, urllib.parse, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUB = os.path.join(ROOT, "public")
UA = {"User-Agent": "TreasureMapWeekly/1.0 (fan project)"}   # TCGCSV refuses browser-like agents (401, 2026-12-15)
IMG_UA = {"User-Agent": "Mozilla/5.0"}
SFX = {"whoosh": "run/whoosh.wav", "hit": "run/hit.wav", "pop": "run/pop.wav", "stamp": "run/stamp.wav", "ding": "run/ding.wav",
       "buzz": "run/buzz.wav", "cash": {"small": "run/cash-small.wav", "mid": "run/cash-mid.wav", "big": "run/cash-big.wav"}}
CREDIT_YGO = "Card images © Studio Dice/SHUEISHA, TV TOKYO, KONAMI"
CREDIT_OP = "Card images © Eiichiro Oda/Shueisha, Toei Animation, Bandai"

def dl(url, path):
    if not os.path.exists(path):
        with urllib.request.urlopen(urllib.request.Request(url, headers=IMG_UA), timeout=60) as r:
            open(path, "wb").write(r.read())
        time.sleep(0.3)
    return path

def ygo(name):
    """Exact YGOPRODeck card by exact name -> {img, art, name, aspect} (file = YGOPRODeck id, checked by card_check.py)."""
    q = urllib.parse.urlencode({"name": name})
    with urllib.request.urlopen(urllib.request.Request("https://db.ygoprodeck.com/api/v7/cardinfo.php?" + q, headers=UA), timeout=60) as r:
        c = json.loads(r.read())["data"][0]
    d = os.path.join(PUB, "cards", "ygo"); os.makedirs(d, exist_ok=True)
    dl(f"https://images.ygoprodeck.com/images/cards/{c['id']}.jpg", os.path.join(d, f"{c['id']}.jpg"))
    dl(f"https://images.ygoprodeck.com/images/cards_cropped/{c['id']}.jpg", os.path.join(d, f"{c['id']}-art.jpg"))
    return {"img": f"cards/ygo/{c['id']}.jpg", "art": f"cards/ygo/{c['id']}-art.jpg", "name": c["name"], "aspect": 0.686}

def save(ep, txt):
    os.makedirs(os.path.join(ROOT, "episodes"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)
    p = os.path.join(ROOT, "episodes", ep["export"]["stem"] + ".json")
    json.dump(ep, open(p, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    open(os.path.join(ROOT, "out", ep["export"]["stem"] + ".txt"), "w", encoding="utf-8").write(txt.strip() + "\n")
    print("wrote", p)
    return p

CARD_DB = os.path.join(os.path.dirname(os.path.dirname(ROOT)), "deck", "cards.json")   # the site's card list (read only)

def op_row(number):
    for r in json.load(open(CARD_DB, encoding="utf-8"))[1:]:
        if r[0] == number:
            return r
    raise SystemExit(f"{number} not in cards.json")

def op(number, pid=None, name=None):
    """Exact One Piece card picture -> {img, art, name, aspect}. TCGplayer scan of product <pid> if it matches Bandai's
    official picture of <number> (card_check fingerprint), else Bandai's own picture. File name starts with the number,
    so weekly/card_check.py checks it against Bandai's official base picture."""
    import sys
    sys.path.insert(0, os.path.dirname(ROOT))   # weekly/card_check.py
    import card_check   # read only: fingerprint + distance
    from PIL import Image
    r = op_row(number)
    pid = pid or r[12]
    d = os.path.join(PUB, "cards", "op"); os.makedirs(d, exist_ok=True)
    ref = dl(f"https://en.onepiece-cardgame.com/images/cardlist/card/{number}.png", os.path.join(d, f"{number}-bandai.png"))
    pick = ref
    if pid:
        try:
            p = dl(f"https://tcgplayer-cdn.tcgplayer.com/product/{pid}_in_1000x1000.jpg", os.path.join(d, f"{number}-{pid}.jpg"))
            dist = card_check.distance(card_check.fingerprint(Image.open(p)), card_check.fingerprint(Image.open(ref)))
            if os.path.getsize(p) > 40000 and dist <= card_check.LIMIT:
                pick = p
            else:
                print(f"  {number}: TCGplayer scan {pid} rejected (distance {dist}), using Bandai's picture")
        except Exception as e:
            print(f"  {number}: TCGplayer scan failed ({e}), using Bandai's picture")
    im = Image.open(pick)
    rel = "cards/op/" + os.path.basename(pick)
    return {"img": rel, "art": rel, "name": name or r[1], "aspect": round(im.width / im.height, 3)}


def resolve(x):
    """Bank episodes name their cards as "@ygo:<exact name>" or "@op:<number>" (pictures are fetched at build time)."""
    if isinstance(x, str) and x.startswith("@ygo:"):
        return ygo(x[5:])
    if isinstance(x, str) and x.startswith("@op:"):
        return op(x[4:])
    if isinstance(x, list):
        return [resolve(v) for v in x]
    if isinstance(x, dict):
        return {k: resolve(v) for k, v in x.items()}
    return x
