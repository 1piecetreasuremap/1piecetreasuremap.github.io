"""Deck List reel builder for the weekly GitHub build (ported 2026-12-14 from ReelStudio deck-lists build_op.py,
build_structure.py and build_meta.py, which needed hand-written configs and voice lines). Everything is automatic:
data, card pictures, counts, hook, voice lines (varied every week), on-screen text, caption and title.

    python3 build.py op-starter  --code ST-05 --date 2026-12-23 [--seed X] [--recent recent.json]
    python3 build.py ygo-starter --code SD5   --date 2026-12-21
    python3 build.py op-meta  --date 2026-12-24 [--avoid "Blue Buggy,P Enel"]
    python3 build.py ygo-meta --date 2026-12-22 [--avoid "Ars Magna Elfnote"]
Writes episodes/episode.json, out/post.txt ("YouTube title:" line + caption) and out/info.json (label, slug, ...).

Sources (the same ones the Mac reels used):
  One Piece starter counts: Limitless TCG set page decklist (owner OK'd Limitless counts, 2026-12-08); a starter Limitless
    has no list for can get counts from weekly/state.json "op_counts" (checked by hand from two sources).
  One Piece meta list: OnePieceTopDecks English deck list (Regional / Treasure Cup / Championship results).
  Yu-Gi-Oh! structure deck counts: Yugipedia "Set Card Lists:<name> (TCG-EN)"; cover card: Yugipedia set page.
  Yu-Gi-Oh! meta list: YGOPRODeck "Tournament Meta Decks" (TCG).
  Card data + pictures: TCGplayer via TCGCSV (One Piece; Bandai's official picture if TCGplayer has none), YGOPRODeck (Yu-Gi-Oh!).
  Prices: TCGplayer market (TCGCSV / YGOPRODeck), dated on screen.
Owner rules kept: no leading with price (2026-12-13), no fixed script (2026-12-13), no questions or calls to action,
no player names, the card's own base printing only, 10 DON!! on every One Piece deck, key text inside the safe box.
"""
import argparse, collections, datetime as dt, hashlib, html, json, os, random, re, sys, urllib.parse

ROOT = os.path.dirname(os.path.abspath(__file__))
WEEKLY = os.path.dirname(ROOT)
sys.path.insert(0, WEEKLY)
import lean  # noqa: E402
from common import ORD, get, money_say, text_problems, w  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("kind", choices=["op-starter", "ygo-starter", "op-meta", "ygo-meta"])
ap.add_argument("--code")
ap.add_argument("--date", required=True, help="posting day (New York), YYYY-MM-DD")
ap.add_argument("--seed", default="")
ap.add_argument("--avoid", default="", help="deck names used lately (meta), comma separated")
ap.add_argument("--recent", help="json {beat: [recently used variant ids]} so wording rotates week to week")
ap.add_argument("--counts", help="json file with hand-checked counts for a starter Limitless has no list for")
ap.add_argument("--deck", default="", help="meta: rebuild this exact deck (name), e.g. a queued reel in a new look")
ap.add_argument("--event", default="", help="meta: with --deck, a word of the event / country to pick the same result")
args = ap.parse_args()
POST = dt.date.fromisoformat(args.date)
TODAY = dt.date.today()
rng = random.Random(f"{args.kind}-{args.date}-{args.seed}")
RECENT = json.load(open(args.recent)) if args.recent and os.path.exists(args.recent) else {}
NAMES = json.load(open(os.path.join(WEEKLY, "names.json"), encoding="utf-8"))
OP = args.kind.startswith("op")
CARDS = os.path.join(ROOT, "public", "cards", "op" if OP else "")
os.makedirs(CARDS, exist_ok=True)
os.makedirs(os.path.join(ROOT, "episodes"), exist_ok=True)
os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)
UA = {"User-Agent": "deck-list-reel/1.0 (fan project)"}
BROWSER = {"User-Agent": "Mozilla/5.0"}   # card picture CDNs (same as the Mac version)
HONEST = {"User-Agent": "TreasureMapWeekly/1.0 (fan project)"}
used_variants = {}


def _scout_words():
    """Title words the niche's winning Shorts share right now (data/scout_feed.json, made by scripts/scout.py).
    Owner, 2026-12-21: "let's give it a try" = the build leans toward the wording that is winning. Empty = old behaviour."""
    try:
        feed = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "scout_feed.json"), encoding="utf-8"))
        return {w for g in (feed.get("summary") or {}).values() for w in g.get("title_words", [])}
    except Exception:
        return set()


SCOUT = _scout_words()


def pick(beat, options):
    """Rotates wording: never the variant used the last 2 times for this beat. Among the fresh ones, the one sharing the
    most words with what wins in the niche now (scout); a tie (or no scout data) = random (seeded per slot)."""
    ids = list(range(len(options)))
    recent = RECENT.get(beat, [])[-2:]
    fresh = [i for i in ids if i not in recent] or ids
    if SCOUT:
        hit = lambda i: len(set(re.findall(r"[a-z0-9$%'-]+", str(options[i]).lower())) & SCOUT)
        best = max(hit(i) for i in fresh)
        if best:
            fresh = [i for i in fresh if hit(i) == best]
    i = lean.best(beat, ids, RECENT.get(beat, [])[-1:])  # measured on our own reels (2026-12-22); None = as before
    i = rng.choice(fresh) if i is None else i
    used_variants[beat] = i
    return options[i]


def cap(s):
    return s[:1].upper() + s[1:]


def say_name(s):
    """Spoken spelling: weekly/names.json "say" respellings (pronunciation.md), punctuation the voice trips on removed."""
    for a, b in NAMES["say"].items():
        s = re.sub(rf"(?<![\w-]){re.escape(a)}(?![\w-])", b, s)
    s = re.sub(r"\bLV(\d+)\b", r"Level \1", s)   # Mystic Swordsman LV2 -> "Level 2", how players say it (2026-12-18)
    s = s.replace(" - ", ", ").replace("&", "and").replace('"', "")
    s = re.sub(r"\b[A-Z]{4,}\b", lambda m: m.group(0).capitalize(), s)   # "ONE PIECE FILM" -> words, not letters
    s = re.sub(r"(?<=\w)\.(?=\w)", " ", s)      # Monkey.D.Luffy -> Monkey D Luffy, Mr.3 -> Mr 3
    s = re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", " ", s)
    return s


def plain_spoken(s):
    s = s.replace(" - ", ", ").replace("&", "and").replace('"', "")
    s = re.sub(r"(?<=\w)\.(?=\w)", " ", s)
    return re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", " ", s)


def heard_alias(name):
    return NAMES.get("heard", {}).get(name, [])


def year_say(y):
    y = int(y)
    return ("two thousand " + w(y % 100)) if y < 2010 else ("twenty " + w(y % 100))


# ---------- safe box: measure key text with the real font (Anton), shrink the wording if it would leave the box ----------
from PIL import ImageFont  # noqa: E402
FONT = os.path.join(ROOT, "public", "fonts", "Anton-Regular.ttf")
SAFE_W = 800


def width(text, size, spacing=1):
    return ImageFont.truetype(FONT, size).getlength(text.upper()) + len(text) * spacing


def fits(text, size, extra=0, spacing=1, limit=SAFE_W):
    return width(text, size, spacing) + extra <= limit


def first_fit(options, size, extra=0, spacing=1, limit=SAFE_W):
    for o in options:
        if o and fits(o, size, extra, spacing, limit):
            return o
    words = options[-1].split()
    while len(words) > 1 and not fits(" ".join(words), size, extra, spacing, limit):
        words.pop()
    return " ".join(words)


CHIP = lambda size: 2 * 24 + 10 + 20   # chip padding + border + room for the tilt
SAFE_PROBLEMS = []


def wrap_ok(text, size, max_lines):
    """Wrapped headline (textWrap balance inside 800 px): count lines greedily."""
    lines, cur = 1, ""
    for word in text.upper().split():
        t = (cur + " " + word).strip()
        if width(t, size) > SAFE_W - 10 and cur:
            lines, cur = lines + 1, word
        else:
            cur = t
        if width(word, size) > SAFE_W - 10:
            return False
    return lines <= max_lines


# ---------- One Piece: TCGCSV printings, base-printing pictures ----------
def op_cards(counts):
    prefixes = {n.split("-")[0] for n in counts}
    groups = get("https://tcgcsv.com/tcgplayer/68/groups", headers=UA)["results"]

    def wanted(g):
        a = (g.get("abbreviation") or "") + " " + g["name"]
        return any(p in a.replace("-", "") or p in a for p in prefixes) or "Promo" in g["name"]
    printings = collections.defaultdict(list)
    for g in groups:
        if not wanted(g):
            continue
        prods = get(f"https://tcgcsv.com/tcgplayer/68/{g['groupId']}/products", headers=UA)["results"]
        pr = collections.defaultdict(list)
        for x in get(f"https://tcgcsv.com/tcgplayer/68/{g['groupId']}/prices", headers=UA)["results"]:
            if x.get("marketPrice"):
                pr[x["productId"]].append(x["marketPrice"])
        for p in prods:
            ext = {e["name"]: e["value"] for e in p.get("extendedData", [])}
            if pr.get(p["productId"]) and ext.get("Number") in counts:
                printings[ext["Number"]].append({"pid": p["productId"], "name": p["name"], "type": ext.get("CardType", ""),
                                                 "group": g["name"], "price": min(pr[p["productId"]]),
                                                 "text": bool((ext.get("Description") or "").strip())})
    missing = [n for n in counts if n not in printings]
    if missing:
        raise SystemExit(f"no TCGplayer printing for {missing}")
    cards, bad = {}, []
    for n in counts:
        price = min(x["price"] for x in printings[n])

        def base_rank(x):
            code = re.sub(r"^([A-Z]+)(\d+)$", r"\1-?\2", n.split("-")[0])
            own = bool(re.match(rf"^{code}\b", x["group"])) and not re.search(
                r"Pre-Release|Release Event|Promo|Tournament|Premium|Judge|Championship", x["group"])
            alt = bool(re.search(r"\((?!\d+\))[^)]*\)|\[", x["name"]))
            return (not own, alt, x["price"])
        o = sorted(printings[n], key=base_rank)[0]
        path = os.path.join(CARDS, f"{n}-{o['pid']}.jpg")
        try:
            if not os.path.exists(path):
                open(path, "wb").write(get(f"https://tcgplayer-cdn.tcgplayer.com/product/{o['pid']}_in_1000x1000.jpg", raw=True, headers=BROWSER))
            ok = os.path.getsize(path) > 40000          # "Image coming soon" placeholders are tiny
        except Exception:
            ok = False
        if not ok:   # no TCGplayer scan: Bandai's official picture of the same number (exact card, owner rule)
            try:
                open(path, "wb").write(get(f"https://en.onepiece-cardgame.com/images/cardlist/card/{n}.png", raw=True, headers=BROWSER))
            except Exception:
                bad.append(n)
                continue
        name = re.sub(r"\s*(\([^)]*\)|\[[^\]]*\])", "", o["name"]).split(" - ")[0].strip()
        cards[n] = {"card": {"img": f"cards/op/{n}-{o['pid']}.jpg", "art": f"cards/op/{n}-{o['pid']}.jpg", "name": name},
                    "n": counts[n], "each": price, "type": o["type"], "number": n,
                    "text": any(x["text"] for x in printings[n])}   # False = a card with no effect printed on it (Bins)
    if bad:
        raise SystemExit(f"no picture for {bad}")
    don = os.path.join(CARDS, "DON-549342.jpg")   # the PLAIN DON!! card, never a promo/manga/alt DON (owner 2026-12-08)
    if not os.path.exists(don):
        open(don, "wb").write(get("https://tcgplayer-cdn.tcgplayer.com/product/549342_in_1000x1000.jpg", raw=True, headers=BROWSER))
    don_card = {"card": {"img": "cards/op/DON-549342.jpg", "art": "cards/op/DON-549342.jpg", "name": "DON!!"}, "n": 10}
    return cards, don_card


STAPLES_ANY = re.compile(r"Ash Blossom|Maxx \"C\"|Mulcharmy|Effect Veiler|Ghost Belle|Ghost Ogre|Droll & Lock|Nibiru|Infinite Impermanence|"
                         r"Called by the Grave|Crossout Designator|Triple Tactics|Forbidden Droplet|Dimension Shifter|Lightning Storm|"
                         r"Pot of|Harpie's Feather|Evenly Matched|Dominus|Book of|Cosmic Cyclone|Droplet", re.I)


def op_rules():
    """One Piece official ban list (Bandai), kept in deck/cards.json by the site."""
    try:
        return json.load(open(os.path.join(WEEKLY, "..", "deck", "cards.json"), encoding="utf-8"))[0].get("rules", {})
    except Exception:
        return {}


def sl(t, name=None, **kw):
    """(say, show, need) for a voice line that names one card ({x}) or none."""
    if name is None:
        return (t.format(**kw), t.format(**kw), ())
    return (t.format(x=say_name(name), **kw), t.format(x=name, **kw), [name])


def op_db():
    return {r[0]: r for r in json.load(open(os.path.join(WEEKLY, "..", "deck", "cards.json"), encoding="utf-8"))[1:]}


COLOR_WORD = {"Red": "RED", "Green": "GREEN", "Blue": "BLUE", "Purple": "PURPLE", "Black": "BLACK", "Yellow": "YELLOW"}


def limitless_page(code):
    """Limitless set page for a starter (ST-05 -> /cards/st05-...). Returns (title, counts or None, release text)."""
    num = code.replace("-", "").upper()
    idx = get("https://onepiece.limitlesstcg.com/cards", raw=True, headers=BROWSER).decode("utf-8", "ignore")
    slug = re.search(rf'href="(/cards/{num.lower()}-[^"]+)"', idx)
    if not slug:
        raise SystemExit(f"{code} not on Limitless yet")
    h = get("https://onepiece.limitlesstcg.com" + slug.group(1), raw=True, headers=BROWSER).decode("utf-8", "ignore")
    title = html.unescape(re.search(r"<title>(.*?) \(", h).group(1)).strip()
    code_m = re.search(r"imggen\?c=([0-9A-Z]+)", h)
    counts = None
    if code_m:   # Limitless deck code: "2" + per card: count, prefix length, number length, prefix, number, variant
        b, i, counts = code_m.group(1)[1:], 0, {}
        while i < len(b):
            n, pl, nl = int(b[i]), int(b[i + 1]), int(b[i + 2]); i += 3
            pre = b[i:i + pl]; i += pl
            no = b[i:i + nl]; i += nl + 1
            counts[f"{pre}-{no}"] = counts.get(f"{pre}-{no}", 0) + n
    t = re.sub(r"<[^>]+>", " ", h)
    rel = re.search(r"(\d{1,2})(?:st|nd|rd|th) (\w+) (\d{4}) •", t)
    return title, counts, rel


def ep_base(chip, credit, deck_name, aspect):
    return {"title": "", "chip": chip, "credit": credit, "deckName": deck_name, "aspect": aspect,
            "sfx": {"whoosh": "run/whoosh.wav", "hit": "run/hit.wav", "pop": "run/pop.wav", "stamp": "run/stamp.wav", "ding": "run/ding.wav",
                    "buzz": "run/buzz.wav", "cash": {"small": "run/cash-small.wav", "mid": "run/cash-mid.wav", "big": "run/cash-big.wav"}},
            "voiceNames": [], "voice": []}


def line(scene, say, show=None, cue=None, need=()):
    """A voice line. need = names that must be heard; alts = the same line with plain spellings (retried if not heard)."""
    show = show or say
    up = lambda t: re.sub(r"([.!] )([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)   # "boss. about" -> "boss. About"
    say, show = up(say), up(show)
    out = {"scene": scene, "say": cap(say), "show": cap(show), "at": "start"}
    if cue:
        out["cue"] = cue
    if need:
        out["need"] = [[n, heard_alias(n)] for n in need]
        alt = cap(plain_spoken(show))
        if alt != out["say"]:
            out["alts"] = [alt]
    return out


def count_phrase(n, name, spoken):
    if n == 1:
        return spoken, name
    return f"{w(n)} copies of {spoken}", f"{w(n)} copies of {name}"


# ---------- NEW LOOK (owner, 2026-12-18: "use the new and improve pictures quality and make cards size bigger") ----------
# From the SAMPLE (lessons) SD4 reel: a real standout fact (never the price) with a stamp + source/date in the first ~2 s,
# the screen changes with every line, THE TWIST (prices) in the middle, a relatable ending, no call to action.
# Hook facts and every beat's wording rotate (never the same as the last 2 reels of the same kind; no fixed script).
BODY_FONT = os.path.join(ROOT, "public", "fonts", "Kreon.ttf")
BAN_STAMP = {"Forbidden": "FORBIDDEN", "Banned": "FORBIDDEN", "Limited": "LIMITED", "Semi-Limited": "SEMI-LIMITED"}   # YGOPRODeck ban_tcg values
BAN_RANK = {"Forbidden": 0, "Banned": 0, "Limited": 1, "Semi-Limited": 2}


def body_fits(text, size=30):
    f = ImageFont.truetype(BODY_FONT, size)
    try:
        f.set_variation_by_axes([700])
    except Exception:
        pass
    return f.getlength(text) * 1.06 + 2 * 18 + 6 <= SAFE_W


def first_body(options):
    for o in options:
        if o and body_fits(o):
            return o
    return options[-1]


def big_say(n):
    """3000 -> "three thousand", 2900 -> "twenty-nine hundred" (how players say ATK / power)."""
    n = int(n)
    if n % 1000 == 0:
        return w(n // 1000) + " thousand"
    if n % 100 == 0 and n < 10000:
        return w(n // 100) + " hundred"
    return w(n)


def pick_named(beat, names):
    """Hook facts, strongest first (names in preference order): the first one not used the last 2 times for this beat,
    so a ban stamp leads when there is one, but never 3 reels of the same kind in a row."""
    recent = RECENT.get(beat, [])[-2:]
    fresh = [n for n in names if n not in recent] or names
    n = lean.best(beat, names, RECENT.get(beat, [])[-1:]) or fresh[0]  # measured on our own reels (2026-12-22)
    used_variants[beat] = n
    return n


def fact_screen(small, big, stamp, proof, card, tone="ban"):
    """Hook / fact screen, measured against the safe box. None if it can't fit (the fact is then not used)."""
    if not wrap_ok(small, 58, 1):
        return None
    out = {"small": small.upper(), "big": None, "stamp": stamp.upper(), "proof": proof, "card": card, "tone": tone}
    if big:
        big = big.upper()
        if wrap_ok(big, 124, 1):
            out.update(big=big, bigSize=124, lines=1)
        elif wrap_ok(big, 96, 2):
            out.update(big=big, bigSize=96, lines=2)
        else:
            return None
    size = next((s for s in (124, 104, 88, 72) if fits(stamp, s, 2 * 30 + 20 + 40, 4)), None)
    if not size or not body_fits(proof):
        return None
    out["stampSize"] = size
    return out


def estimate(voice, extra):
    """Seconds the voiced reel will run (same timeline as src/Root.tsx; ~3 words/s; the SD4 sample: estimate 45.1 s, real 44.2 s)."""
    MIN = {"hook": 75, "fact": 70, "result": 70, "engine": 105, "cost": 210, "list": 90, "end": 90}
    total = 0
    for k in MIN:
        ls = [x for x in voice if x["scene"] == k]
        if k == "fact" and not ls:
            continue
        t = 8 + sum((0.1 + len(x["say"].split()) / 3.0) * 30 + 9 for x in ls) - (9 if ls else 0)
        t += 40 if k == "end" else 20
        if k == "list" and extra:
            t = max(t, 6 + 96 + 80)
        total += max(MIN[k], t)
    return total / 30


def twist(rows, boss_word, total, n_cards):
    """THE TWIST (middle of the reel). rows[0] is the boss / leader. Returns (rows in screen order, flag, voice lines,
    caption sentence). Either a card beats the boss, or one card is a big share of the whole deck."""
    val = lambda r: r["n"] * r["each"]
    boss = rows[0]
    top = max(rows, key=val)
    order = [r for r in rows if r is not top] + [top]
    pct = round(100 * val(top) / total) if total else 0
    say = lambda r: count_phrase(r["n"], r["card"]["name"], say_name(r["card"]["name"]))
    lines = [line("cost", pick("twist-head", ["Now here's the twist.", "Now, the surprise.", "Here's the part nobody expects.",
                                              "Now the plot twist."]), cue="costHead")]
    for i, r in enumerate(order[:-1]):
        sp, sh = say(r)
        m = money_say(val(r))
        if r is boss:
            t = pick("twist-boss", ["The {b}, {m}.", "{x}, {m}.", "First, the {b}. {m}."])
            lines.append(line("cost", t.format(b=boss_word, m=m, x=sp), t.format(b=boss_word, m=m, x=sh), f"cost{i}",
                              [r["card"]["name"]] if "{x}" in t else ()))
        else:
            lines.append(line("cost", f"{sp}, {m}.", f"{sh}, {m}.", f"cost{i}", [r["card"]["name"]]))
    sp, sh = say(top)
    top_cap = top["card"]["name"]
    if top is boss and any(r is not boss and r["card"]["name"] == boss["card"]["name"] for r in rows):   # "the leader alone" (ST-04: a key card shares the leader's name, Kaido)
        sp = sh = f"the {boss_word}"
        top_cap = f"The {boss_word} ({top['card']['name']})"
    m = money_say(val(top))
    k = len(order) - 1
    if top is not boss and val(top) > val(boss) * 1.15 and val(top) >= 1:
        flag = f"BEATS THE {boss_word.upper()}"
        them = "them both" if len(order) == 3 else "it"
        clear = all(val(top) >= val(r) * 1.15 for r in rows if r is not top)   # "beats them both" / "priciest" only when it really does
        t = pick("twist-beats", ["But {x} beats {them}. {m}!", "And {x} costs more than the {b}. {m}!", "But the priciest one is {x}. {m}!"]
                 if clear else ["And {x} costs more than the {b}. {m}!"])
        nm = top["card"]["name"]   # the name alone ("four copies of X costs" reads wrong; the count is on screen)
        pre = "the character card " if nm == boss["card"]["name"] else ""   # ST-15: a character shares the leader's name
        lines.append(line("cost", t.format(x=pre + say_name(nm), them=them, m=m, b=boss_word), t.format(x=pre + nm, them=them, m=m, b=boss_word), f"cost{k}", [nm]))
        cap_s = f"The twist: {top['card']['name']} (${val(top):.2f}) is worth more than the {boss_word} ({boss['card']['name']}, ${val(boss):.2f})."
    elif pct >= 15:
        flag = f"{pct}% OF THE DECK"
        t = pick("twist-share", ["{x} alone, {m}. That's {p} percent of the whole deck!", "{x}, {m}. {P} percent of the deck, in one line!"])
        f = dict(m=m, p=w(pct) , P=cap(w(pct)))
        lines.append(line("cost", t.format(x=sp, **f), t.format(x=sh, **f), f"cost{k}", [] if top is boss else [top["card"]["name"]]))
        cap_s = f"The twist: {top_cap} alone is {pct}% of the whole deck's price."
    else:
        flag = "PRICIEST CARD"
        lines.append(line("cost", f"And the priciest one, {sp}. {m}!", f"And the priciest one, {sh}. {m}!", f"cost{k}", [] if top is boss else [top["card"]["name"]]))
        cap_s = f"Priciest card: {top_cap} (${val(top):.2f})."
    tot = pick("twist-total", ["All {n} cards together, {m}.", "The whole deck, {m}.", "Every card in it, {m}."])
    lines.append(line("cost", tot.format(n=n_cards, m=money_say(total)), None, "costTotal"))
    if not fits(flag, 30, CHIP(30), 2, 560):
        flag = "THE TWIST"
    return order, {"i": k, "text": flag}, lines, cap_s


def end_screen(name_options, line_text, kicker, card):
    name, lines = name_options[-1], 2
    for t in name_options:   # the first option that fits 1 or 2 lines (the deck name beats a shorter code)
        if t and wrap_ok(t.upper(), 104, 2):
            name, lines = t, (1 if wrap_ok(t.upper(), 104, 1) else 2)
            break
    if width(line_text, 34) + CHIP(34) + width(kicker, 34) + CHIP(34) + 20 > SAFE_W:
        line_text = first_fit([line_text], 34, CHIP(34) + width(kicker, 34) + CHIP(34) + 20, 2)
    return {"name": name.upper(), "line": line_text.upper(), "kicker": kicker.upper(), "card": card, "lines": lines}


def assemble(facts, fact_beat, result_line, engine_lines, cost_lines, list_lines, end_line, extra=False):
    """Puts the reel together: hook fact (+ optional 2nd fact), result, engine, twist, list, end; then trims optional
    lines until the voiced reel fits 30-45 s (estimate <= 41 s)."""
    F = next(f for f in facts if f["id"] == pick_named(fact_beat, [f["id"] for f in facts]))
    ep["hook"] = F["screen"]
    l1, l2 = F["lines"]
    a = line("hook", l1[0], l1[1], "hookStamp", l1[2])
    a["at"] = "end"
    v = [a]
    if l2:
        h2 = line("hook", l2[0], l2[1], None, l2[2])
        h2["opt"] = "hook2"
        v.append(h2)
    ep["fact"] = None
    if F.get("second"):
        ep["fact"] = F["second"]["screen"]
        v.append(line("fact", *F["second"]["line"][:2], "factStamp", F["second"]["line"][2]))   # stamp lands with the name
    if result_line:
        words = lambda t: set(re.findall(r"[a-z0-9]+", t.lower())) - {"this", "is", "the", "a", "and", "deck", "starter", "structure"}
        if l2 and words(v[1]["say"]) <= words(result_line["say"]):   # never name the deck twice in a row (SD6, ST-15)
            v.pop(1)
        v.append(result_line)
    v += engine_lines + cost_lines + list_lines + [end_line]
    for drop in ("costHead", "result", "fact", "listExtraLine", "hook2", "engineShort", "costShort"):
        if estimate(v, extra) <= 39:   # the estimate runs up to ~4 s short on long names (Fiendsmith: 40.5 -> 44.5 s)
            break
        if drop == "fact":
            v = [x for x in v if x["scene"] != "fact"]
            ep["fact"] = None
        elif drop == "costHead":
            v = [x for x in v if x.get("cue") != "costHead"]
        elif drop == "result":
            v = [x for x in v if x["scene"] != "result"]
        elif drop == "listExtraLine":
            v = [x for x in v if x.get("cue") != "listExtra"]
        elif drop == "hook2":
            v = [x for x in v if x.get("opt") != "hook2"]
        else:   # engine / cost rows: names only (the count badges are on screen)
            for x in v:
                if x["scene"] == ("engine" if drop == "engineShort" else "cost"):
                    for k_ in ("say", "show"):
                        x[k_] = cap(re.sub(r"^(and )?(\w+) copies of ", r"\1", x[k_], flags=re.I))
    info["estimate_s"] = round(estimate(v, extra), 1)
    ep["voice"] = v
    return F


today_note = f"{TODAY:%b} {TODAY.day}, {TODAY.year}"
DATE_UP = today_note.upper()

info = {"kind": args.kind, "date": args.date}

# =====================================================================================================================
if args.kind == "op-starter":
    code = args.code                                   # ST-05
    num = int(re.sub(r"\D", "", code))
    title_name, counts, rel = limitless_page(code)
    if counts is None and args.counts:
        counts = json.load(open(args.counts))
    if not counts:
        raise SystemExit(f"NO_COUNTS {code}: Limitless has no decklist for {code}; add hand-checked counts to weekly/state.json op_counts")
    if sum(counts.values()) != 51 or max(counts.values()) > 4:
        raise SystemExit(f"{code}: counts add up to {sum(counts.values())} (need 1 leader + 50, max 4 each)")
    cards, don = op_cards(counts)
    leaders = [n for n, c in cards.items() if c["type"] == "Leader"]
    if len(leaders) != 1 or counts[leaders[0]] != 1:
        raise SystemExit(f"{code}: leaders {leaders}")
    L = leaders[0]
    db = op_db()
    rar = lambda n: (db.get(n) or [None] * 9)[8] or ""
    cost = lambda n: (db.get(n) or [None] * 5)[4] or 0
    others = [n for n in cards if n != L]
    keys = sorted(others, key=lambda n: (rar(n) not in ("SR", "SEC"), cards[n]["type"] != "Character", -cost(n), -cards[n]["n"], n))[:2]
    colors = (db.get(L) or [None, None, None, ["Black"]])[3] or ["Black"]
    leader_name = cards[L]["card"]["name"]
    month = rel.group(2)[:3].upper() + " " + rel.group(3) if rel else ""
    month_say = (rel.group(2) + " " + year_say(rel.group(3))) if rel else ""
    name = title_name
    short_code = f"ST-{num:02d}"
    ORDER = {"Character": 0, "Event": 1, "Stage": 2}
    main = sorted([cards[n] for n in others], key=lambda c: (ORDER.get(c["type"], 3), -c["n"], c["card"]["name"]))
    total = round(sum(c["n"] * c["each"] for c in cards.values()), 2)
    from_store = bool(args.counts) and limitless_page(code)[1] is None   # counts from state.json op_counts, never called Limitless (2026-12-25)
    ep = ep_base("ONE PIECE DECK LIST", "Prices: TCGplayer" if from_store else "Counts: Limitless TCG · Prices: TCGplayer",
                 name, 0.716)
    ep["title"] = f"{short_code} {name} Deck List"
    after = first_fit([f"{short_code} · {name}", name, short_code], 58, CHIP(58), 2)
    rules = op_rules()
    pw = lambda n: (db.get(n) or [None] * 6)[5] or 0
    nw = w(num)
    Ls, Lp = say_name(leader_name), leader_name
    facts = []
    bans = [n for n in cards if n in (rules.get("ban") or [])]
    if bans:
        c1 = cards[bans[0]]["card"]
        eff = (rules.get("effective") or "").upper()
        scr = fact_screen("THIS STARTER CAME WITH", c1["name"], "BANNED",
                          first_body([f"OFFICIAL BAN LIST · BANDAI · {eff}", f"BAN LIST · BANDAI · {DATE_UP}"]), c1)
        if scr:
            facts.append({"id": "ban", "screen": scr, "cap": f"It came with {c1['name']}, banned today (Bandai ban list).",
                          "lines": [sl(pick("op-ban-hook", ["Starter deck {n} came with {x}.", "{x} came in this starter deck."]), c1["name"], n=nw),
                                    sl(pick("op-ban-hook2", ["Today, it's banned.", "You can't even play it today."]))]})
    chars = sorted([n for n in cards if n != L and cards[n]["type"] == "Character"], key=lambda n: (-pw(n), -cards[n]["n"], n))
    if chars and pw(chars[0]) >= 7000:
        c = cards[chars[0]]
        scr = fact_screen(first_fit([f"THE BIGGEST HITTER IN {short_code}", "THE BIGGEST HITTER"], 58), f"{pw(chars[0])} POWER",
                          f"{c['n']} COPIES" if c["n"] > 1 else short_code, first_body([f"CARD DATA · TCGPLAYER · {DATE_UP}"]), c["card"], "gold")
        if scr:
            facts.append({"id": "power", "screen": scr, "cap": f"Biggest hitter: {c['card']['name']}, {pw(chars[0])} power.",
                          "lines": [sl(pick("op-power-hook", ["{x} hits for {p} power.", "{p} power. That's {x}."]), c["card"]["name"], p=big_say(pw(chars[0]))),
                                    sl(pick("op-power-hook2", ["Straight out of a starter deck.", "And it comes in a starter."]))]})
    srs = sorted([n for n in cards if n != L and rar(n) in ("SR", "SEC")], key=lambda n: (rar(n) != "SEC", -pw(n), n))
    if srs:
        c = cards[srs[0]]
        word = "SECRET RARE" if rar(srs[0]) == "SEC" else "SUPER RARE"
        scr = fact_screen(first_fit([f"THE {word} IN {short_code}", f"THE {word}"], 58), c["card"]["name"], word,
                          first_body([f"CARD DATA · TCGPLAYER · {DATE_UP}"]), c["card"], "gold")
        if scr:
            facts.append({"id": "rare", "screen": scr, "cap": f"The {word.lower()} in the box: {c['card']['name']}.",
                          "lines": [sl(pick("op-rare-hook", ["Every copy of starter deck {n} has a {r} inside.", "This starter comes with a {r}."]), n=nw, r=word.lower()),
                                    sl("{x}.", c["card"]["name"])]})
    life = (db.get(L) or [None] * 8)[7]
    scr = fact_screen("THIS STARTER IS LED BY", leader_name, f"{life} LIFE" if life else "LEADER",
                      first_body([f"CARD DATA · TCGPLAYER · {DATE_UP}"]), cards[L]["card"], "gold")
    if scr or not facts:
        scr = scr or fact_screen("STARTER DECK", short_code, "LEADER", first_body([f"{short_code} · {DATE_UP}"]), cards[L]["card"], "gold")
        facts.append({"id": "leader", "screen": scr, "cap": f"Leader: {leader_name}" + (f", {life} life." if life else "."),
                      "lines": [sl("{x} leads this deck" + (f" with {w(life)} life." if life else "."), leader_name),
                                sl(pick("op-leader-hook2", ["Starter deck {n}, {d}.", "This is {d}."]), n=nw, d=say_name(name))]})
    ep["result"] = {"stamp": short_code, "event": name.upper(), "players": 0,
                    "when": first_fit([f"51 CARDS + 10 DON!! · {month}", "51 CARDS + 10 DON!!"], 44, CHIP(44), 2)}
    label = first_fit([f"{COLOR_WORD.get(colors[0], '')} · {name}".strip(" ·"), name, COLOR_WORD.get(colors[0], "")], 40, CHIP(40), 2)
    ep["engine"] = {"title": "LEADER + KEY CARDS", "label": label,
                    "cards": [{"card": cards[L]["card"], "n": 1}] + [{"card": cards[k]["card"], "n": cards[k]["n"]} for k in keys]}
    ep["list"] = {"main": [{"card": c["card"], "n": c["n"]} for c in main] + [don], "extra": [], "mainCount": 50, "extraCount": 0,
                  "header": "DECK · 50 + 10 DON!!"}
    strip = lambda c: {k: c[k] for k in ("card", "n", "each")}
    ep["cost"] = {"title": "WHAT IT COSTS", "rows": [strip(cards[L])] + [strip(cards[k]) for k in keys], "total": total,
                  "note": f"Cheapest printing, market price · TCGplayer · {today_note}"}
    end_name = next((t for t in (short_code + " " + name, name, re.sub(r"\.(?=\S)", " ", name).replace("  ", " "), leader_name)
                     if wrap_ok(t, 118, 2)), re.sub(r"\.(?=\S)", " ", leader_name))   # "RED EDWARD.NEWGATE" is one word: too wide (2026-12-15)
    # the big ending card must have an effect to read (owner, 2026-12-23, Bins: "it even appears without the text effect")
    mvp_n = next((n for n in sorted([n for n in chars if n not in keys and cards[n]["text"]], key=lambda n: (-cards[n]["n"], -pw(n), n))), keys[-1])
    end_t, kicker = pick("op-starter-end2", [
        ("Be honest. {x} won more games than the leader did.", "THE REAL MVP"),
        ("Everyone who sleeved this up remembers {x}.", "KITCHEN TABLE HERO"),
        ("And if you played it back then, {x} carried every game.", "THE REAL MVP")])
    ep["end"] = end_screen([short_code + " " + name, name, re.sub(r"\.(?=\S)", " ", name), leader_name],
                           first_fit(["ONE PIECE · STARTER DECK", "STARTER DECK"], 34, CHIP(34), 2), kicker, cards[mvp_n]["card"])
    ep["source"] = {"counts": counts, "counts_from": "Limitless TCG" if not args.counts else "weekly/state.json op_counts", "code": code}

    k = [cards[x] for x in keys]
    v = []
    r = pick("op-starter-result2", [f"This is starter deck {nw}, {name}.", f"Starter deck {nw}. {name}.",
                                    (f"Starter deck {nw}, from {month_say}." if month_say else f"Starter deck {nw}, {name}.")])
    result_line = line("result", say_name(r), r, "resStamp")
    lead = pick("op-starter-engine", ["Leader {L},", "{L} leads,", "The leader, {L},"])
    v.append(line("engine", lead.format(L=Ls), lead.format(L=Lp), "engine0", [Lp]))
    for i, c in enumerate(k):
        sp, sh = count_phrase(c["n"], c["card"]["name"], say_name(c["card"]["name"]))
        pre = "and " if i == len(k) - 1 else ""
        end = "." if i == len(k) - 1 else ","
        v.append(line("engine", pre + sp + end, pre + sh + end, f"engine{i + 1}", [c["card"]["name"]]))
    strip = lambda c: {k_: c[k_] for k_ in ("card", "n", "each")}
    order, flag, cost_lines, twist_cap = twist([strip(cards[L])] + [strip(c) for c in k], "leader", total, "fifty-one")
    ep["cost"] = {"title": pick("twist-title", ["THE TWIST", "PLOT TWIST", "WAIT FOR IT"]), "rows": order, "total": total, "flag": flag,
                  "note": f"Cheapest printing, market price · TCGplayer · {today_note}"}
    li = pick("op-list", ["Here's all fifty cards, and the ten DON.", "All fifty cards, plus ten DON.", "The full fifty, and ten DON."])
    et = sl(end_t, cards[mvp_n]["card"]["name"])
    F = assemble(facts, "op-starter-fact", result_line, v, cost_lines, [line("list", li, li, "listMain")],
                 line("end", et[0], et[1], "endSlam", et[2]))
    nth = ORD.get(num, f"#{num}")
    sealed = None
    tg = next((g for g in get("https://tcgcsv.com/tcgplayer/68/groups", headers=UA)["results"] if (g.get("abbreviation") or "") == short_code), None)
    if tg:
        pr = {x["productId"]: x.get("marketPrice") for x in get(f"https://tcgcsv.com/tcgplayer/68/{tg['groupId']}/prices", headers=UA)["results"]}
        for p in get(f"https://tcgcsv.com/tcgplayer/68/{tg['groupId']}/products", headers=UA)["results"]:
            if p["name"].startswith("Starter Deck") and "Display" not in p["name"] and "Case" not in p["name"] and pr.get(p["productId"]):
                sealed = pr[p["productId"]]
    title = pick("op-starter-title", [f"{short_code} {name} Deck List: All 51 Cards + 10 DON!!", f"{short_code} {name} Starter Deck: Full Deck List",
                                       f"{name} ({short_code}) Deck List: Every Card Inside"])
    if len(title) > 60:
        title = f"{short_code} {name} Deck List"
    first = pick("op-starter-caption", [
        f"{short_code} {name} deck list, the {nth} One Piece Card Game starter deck: all 50 cards + 10 DON!!.",
        f"Every card in {short_code} {name}, leader {leader_name}: the full 50 + 10 DON!!.",
        f"The full {short_code} {name} list, card by card, with leader {leader_name}."])
    caption = (first + "\n\n"
               + F["cap"] + "\n"
               + f"Leader + key cards: {leader_name} (leader) · " + " · ".join(f"{c['card']['name']} x{c['n']}" for c in k) + "\n"
               + twist_cap + "\n"
               + f"Every card inside, as singles: about ${round(total)}" + (f". Sealed: about ${round(sealed)}." if sealed else ".") + "\n\n"
               + ("" if from_store else "Counts: Limitless TCG. ") + f"Prices: TCGplayer, cheapest printing, {today_note}.\n"
               + f"#onepiecetcg #onepiececardgame #optcg #tcg #optcgdecklist #{short_code.replace('-', '').lower()}")
    info.update(label=f"Deck List: {short_code} {name} (One Piece starter)", slug=f"op-{short_code.lower()}-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}",
                game="op", code=code, deck=name)

# =====================================================================================================================
elif args.kind == "ygo-starter":
    code = args.code                                   # SD5
    groups = get("https://tcgcsv.com/tcgplayer/2/groups", headers=UA)["results"]
    cat = sorted([g for g in groups if g["name"].startswith("Structure Deck:") and g.get("abbreviation")],
                 key=lambda g: (g["publishedOn"], g["abbreviation"]))
    g = next((x for x in cat if x["abbreviation"].upper() == code.upper()), None)
    if not g:
        raise SystemExit(f"{code} not found on TCGplayer")
    num = cat.index(g) + 1
    set_name = g["name"]
    short = set_name.split(": ", 1)[-1]
    year = g["publishedOn"][:4]
    page = f"Set Card Lists:{set_name} (TCG-EN)"
    yp = "https://yugipedia.com/api.php?action=parse&format=json&prop=wikitext&page="
    wt = get(yp + urllib.parse.quote(page), headers=UA)["parse"]["wikitext"]["*"]
    rows = []
    for ln in wt.splitlines():
        m = re.match(rf"\s*({re.escape(code)}-EN\d+);\s*([^;/]+?)\s*(?://[^;]*)?(?:;\s*([^;]*))?(?:;\s*([^;]*))?(?:;\s*(\d+))?[;\s]*$", ln)
        if m:
            rows.append({"code": m.group(1), "name": m.group(2).strip(), "n": int(m.group(5) or 1)})
    size = sum(r["n"] for r in rows)
    if not rows or size < 40 or size > 60:
        raise SystemExit(f"{code}: counts add up to {size}")
    cover = re.search(r"\|\s*cover_card\s*=\s*\[\[([^\]|]+)", get(yp + urllib.parse.quote(set_name), headers=UA)["parse"]["wikitext"]["*"])
    names = sorted({r["name"] for r in rows})
    info_by = {}
    for i in range(0, len(names), 20):
        for c in get("https://db.ygoprodeck.com/api/v7/cardinfo.php?name=" + urllib.parse.quote("|".join(names[i:i + 20])), headers=UA)["data"]:
            info_by[c["name"]] = c
    low = {k.lower(): k for k in info_by}
    for r in rows:
        r["name"] = low.get(r["name"].lower(), r["name"])
    names = sorted({r["name"] for r in rows})
    miss = [n for n in names if n not in info_by]
    if miss:
        raise SystemExit(f"no YGOPRODeck match for {miss}")
    for n in names:
        cid = info_by[n]["id"]
        for kind, suffix in (("cards", ""), ("cards_cropped", "-art")):
            p = os.path.join(CARDS, f"{cid}{suffix}.jpg")
            if not os.path.exists(p):
                open(p, "wb").write(get(f"https://images.ygoprodeck.com/images/{kind}/{cid}.jpg", raw=True, headers=UA))
    prods = get(f"https://tcgcsv.com/tcgplayer/2/{g['groupId']}/products", headers=UA)["results"]
    by_pid = collections.defaultdict(list)
    for x in get(f"https://tcgcsv.com/tcgplayer/2/{g['groupId']}/prices", headers=UA)["results"]:
        if x.get("marketPrice"):
            by_pid[x["productId"]].append(x["marketPrice"])
    num_price, sealed = {}, None
    for p in prods:
        ext = {e["name"]: e["value"] for e in p.get("extendedData", [])}
        if ext.get("Number", "").upper().startswith(code.upper() + "-") and by_pid.get(p["productId"]):
            num_price[ext["Number"].upper()] = min(by_pid[p["productId"]])
        elif not ext.get("Number") and short in p["name"] and by_pid.get(p["productId"]) and "Display" not in p["name"] and "Case" not in p["name"]:
            sealed = max(sealed or 0, max(by_pid[p["productId"]]))
    nop = [r["code"] for r in rows if r["code"].upper() not in num_price]
    if nop:
        raise SystemExit(f"no TCGplayer price for {nop}")
    ref = lambda n: {"img": f"cards/{info_by[n]['id']}.jpg", "art": f"cards/{info_by[n]['id']}-art.jpg", "name": n}
    TYPE = lambda t: 0 if "Monster" in t else 1 if "Spell" in t else 2
    merged = collections.OrderedDict()
    for r in rows:
        m = merged.setdefault(r["name"], {"card": ref(r["name"]), "n": 0, "each": num_price[r["code"].upper()], "type": info_by[r["name"]]["type"]})
        m["n"] += r["n"]
    main = sorted(merged.values(), key=lambda r: (TYPE(r["type"]), -r["n"], r["card"]["name"]))
    total = round(sum(r["n"] * r["each"] for r in main), 2)
    key1 = cover.group(1).strip() if cover and cover.group(1).strip() in merged else None
    monsters = [n for n in merged if "Monster" in merged[n]["type"] and n != key1]
    by_atk = sorted(monsters, key=lambda n: (-(info_by[n].get("atk") or 0), n))
    key1 = key1 or by_atk[0]
    key2 = next(n for n in by_atk if n != key1)
    keys = [merged[key1], merged[key2]]
    spells = sorted([n for n in merged if "Monster" not in merged[n]["type"] and merged[n]["n"] >= 2], key=lambda n: (-merged[n]["n"], -merged[n]["each"], n))
    engine3 = [merged[spells[0]]] if spells else []
    others = sorted([r for r in main if r["card"]["name"] not in (key1, key2)], key=lambda r: -r["n"] * r["each"])
    ep = ep_base("YU-GI-OH STRUCTURE DECK", "Counts: Yugipedia · Prices: TCGplayer",
                 short, 0.686)
    ep["title"] = f"{set_name} Deck List"
    nw = w(num) if num < 100 else str(num)
    ys = year_say(year)
    age = TODAY.year - int(year)
    ban_of = lambda n: (info_by[n].get("banlist_info") or {}).get("ban_tcg")
    facts = []
    bans = sorted([n for n in merged if ban_of(n) in BAN_RANK], key=lambda n: (BAN_RANK[ban_of(n)], -merged[n]["each"], n))
    ban_proof = first_body([f"TCG BAN LIST · YGOPRODECK · {DATE_UP}", f"TCG BAN LIST · {DATE_UP}"])
    NOW = {"Forbidden": ["You can't even play it today.", "Today, it's forbidden."], "Banned": ["You can't even play it today.", "Today, it's forbidden."], "Limited": ["Today, you're allowed one copy.", "Today, it's limited to one."],
           "Semi-Limited": ["Today, you're allowed two.", "Today, it's semi-limited."]}
    if bans:
        n1 = bans[0]
        scr = fact_screen(first_fit([f"THIS {year} STARTER CAME WITH", "THIS STARTER CAME WITH"], 58), n1, BAN_STAMP[ban_of(n1)], ban_proof, ref(n1))
        if scr:
            f = {"id": "ban", "screen": scr, "cap": f"It came with {n1}, {BAN_STAMP[ban_of(n1)].title()} in the TCG today.",
                 "lines": [sl(pick("ygo-ban-hook", ["This starter came with {x}.", "Structure deck {n} came with {x}.", "{x} came in this starter deck."]), n1, n=nw),
                           sl(pick("ygo-ban-hook2-" + ban_of(n1), NOW[ban_of(n1)]))]}
            if len(bans) > 1:
                n2 = bans[1]
                s2 = fact_screen("AND IN THE SAME BOX", None, BAN_STAMP[ban_of(n2)], ban_proof, ref(n2))
                if s2:
                    word = {"Forbidden": "banned", "Banned": "banned", "Limited": "limited", "Semi-Limited": "semi-limited"}[ban_of(n2)]
                    f["second"] = {"screen": s2, "line": sl("{x}. Also " + word + ".", n2)}
                    f["cap"] += f" {n2} too ({BAN_STAMP[ban_of(n2)].title()})."
            facts.append(f)
    mons = sorted([n for n in merged if "Monster" in merged[n]["type"]], key=lambda n: (-(info_by[n].get("atk") or 0), n != key1, n))  # tie: the cover boss
    if mons and (info_by[mons[0]].get("atk") or 0) >= 2400:
        b = mons[0]
        atk = info_by[b]["atk"]
        scr = fact_screen(first_fit([f"THE {year} STARTER BOSS", "THE STARTER BOSS"], 58), f"{atk} ATK", code.upper(),
                          first_body([f"CARD DATA · YGOPRODECK · {DATE_UP}"]), ref(b), "gold")
        if scr:
            facts.append({"id": "atk", "screen": scr, "cap": f"The boss: {b}, {atk} ATK.",
                          "lines": [sl(pick("ygo-atk-hook", ["{x}. {a} attack.", "A {a} attack boss, {x}."]), b, a=big_say(atk)),
                                    sl(pick("ygo-atk-hook2", ["Straight out of a starter deck.", "And it came in a starter."]))]})
    if age >= 5:
        scr = fact_screen(f"OPENED IN {year}", f"{age} YEARS AGO", code.upper(),
                          first_body([f"{code.upper()} · TCG RELEASE {year} · TCGPLAYER"]), ref(key1), "gold")
        if scr:
            facts.append({"id": "age", "screen": scr, "cap": f"Released {year}, {age} years ago.",
                          "lines": [sl(pick("ygo-age-hook", ["{a} years ago, this was the deck to buy.", "This box is {a} years old."]), a=w(age)),
                                    sl("Structure deck {n}, {d}.", n=nw, d=say_name(short))]})
    if not facts:
        facts.append({"id": "deck", "screen": fact_screen("STRUCTURE DECK", code.upper(), f"{size} CARDS", first_body([f"{code.upper()} · {DATE_UP}"]), ref(key1), "gold"),
                      "cap": "", "lines": [sl("Structure deck {n}, card by card.", n=nw), sl("{d}.", d=say_name(short))]})
    ep["result"] = {"stamp": code.upper(), "event": short.upper(), "players": 0,
                    "when": first_fit([f"{size} CARDS · {year}", f"{size} CARDS"], 44, CHIP(44), 2)}
    ep["engine"] = {"title": pick("ygo-starter-etitle", ["THE GAME PLAN", "THE KEY CARDS"]), "label": "", "cards": [{"card": r["card"], "n": r["n"]} for r in keys + engine3]}
    ep["list"] = {"main": [{"card": r["card"], "n": r["n"]} for r in main], "extra": [], "mainCount": size, "extraCount": 0}
    mvp = next((n for n in sorted([n for n in merged if "Monster" in merged[n]["type"] and n not in (key1, key2)],
                                  key=lambda n: (-merged[n]["n"], -(info_by[n].get("atk") or 0), n))), key2)
    end_t, kicker = pick("ygo-starter-end2", [
        ("And if you played it back then, {x} did all the heavy lifting.", "THE REAL MVP"),
        ("Everyone who opened this box remembers {x}.", "BOX CLASSIC"),
        ("Be honest. {x} won you more duels than the boss ever did.", "THE REAL MVP")])
    ep["end"] = end_screen([short, code.upper()], first_fit([f"{code.upper()} · {year}", code.upper()], 34, CHIP(34), 2), kicker, ref(mvp))
    ep["source"] = {"code": code, "counts": "Yugipedia " + page, "tcgcsv_group": g["groupId"], "sealed_market": sealed,
                    "rows": [{"code": r["code"], "name": r["name"], "n": r["n"]} for r in rows]}
    v = []
    ordinal = ORD.get(num, "")
    r = pick("ygo-starter-result2", [f"This is structure deck {nw}, {short}.", f"Structure deck {nw}. {short}.",
                                     (f"The {ordinal} structure deck ever. {short}." if ordinal else f"Structure deck {nw}, {short}.")])
    result_line = line("result", say_name(r), r, "resStamp")
    for i, c in enumerate(keys + engine3):
        sp, sh = count_phrase(c["n"], c["card"]["name"], say_name(c["card"]["name"]))
        if i == 0:
            t = pick("ygo-starter-engine", ["The boss, {x}.", "{x} at the top.", "Up front, {x}."])
        elif i == 1:
            t = pick("ygo-starter-engine2", ["Then {x}.", "Right behind it, {x}.", "Next, {x}."])
        else:
            t = pick("ygo-starter-engine3", ["And {x} hold it together.", "Plus {x}."]) if c["n"] > 1 else "And {x}."
        v.append(line("engine", t.format(x=sp), t.format(x=sh), f"engine{i}", [c["card"]["name"]]))
    strip = lambda r: {k_: r[k_] for k_ in ("card", "n", "each")}
    order, flag, cost_lines, twist_cap = twist([strip(r) for r in keys + others[:1]], "boss", total, w(size))
    ep["cost"] = {"title": pick("twist-title", ["THE TWIST", "PLOT TWIST", "WAIT FOR IT"]), "rows": order, "total": total, "flag": flag,
                  "note": f"Singles, market price · TCGplayer · {today_note}"}
    li = pick("ygo-list", ["Here's every single one.", "Here's the full list.", "And here's the whole box, card by card."])
    et = sl(end_t, mvp)
    F = assemble(facts, "ygo-starter-fact", result_line, v, cost_lines, [line("list", li, li, "listMain")],
                 line("end", et[0], et[1], "endSlam", et[2]))
    title = pick("ygo-starter-title", [f"{short} {code.upper()} Deck List: All {size} Cards", f"{code.upper()} {short} Structure Deck List",
                                       f"{short} ({code.upper()}) Structure Deck: Every Card"])
    caption = (pick("ygo-starter-caption", [
        f"Yu-Gi-Oh! Structure Deck: {short} ({code.upper()}) deck list: all {size} cards, from {year}.",
        f"Every card in {short} ({code.upper()}), the {ordinal or 'classic'} Yu-Gi-Oh! structure deck: the full {size}.",
        f"The full {short} ({code.upper()}) list, card by card, led by {key1}."]) + "\n\n"
        + (F["cap"] + "\n" if F["cap"] else "")
        + "Key cards: " + " · ".join(f"{c['card']['name']} x{c['n']}" for c in keys + engine3) + "\n"
        + twist_cap + "\n"
        + f"Every card inside, as singles: about ${round(total)}" + (f". Sealed: about ${round(sealed)}." if sealed else ".") + "\n\n"
        + f"Card counts: Yugipedia. Prices: TCGplayer market, {today_note}.\n"
        + f"#yugioh #yugiohtcg #yugiohocg #ygo #tcg #structuredeck")
    info.update(label=f"Deck List: {code.upper()} {short} (Yu-Gi-Oh! starter)", slug=f"{code.lower()}-{re.sub(r'[^a-z0-9]+', '-', short.lower()).strip('-')}",
                game="ygo", code=code.upper(), deck=short)

# =====================================================================================================================
elif args.kind == "ygo-meta":
    avoid = {a.strip().lower() for a in args.avoid.split(",") if a.strip()}
    decks = get("https://ygoprodeck.com/api/decks/getDecks.php?format=Tournament%20Meta%20Decks&limit=60", headers=UA)

    def age_days(s):
        m = re.match(r"(\d+) (minute|hour|day|week|month)s? ago", s or "")
        if not m:
            return 99
        return int(m.group(1)) * {"minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30}[m.group(2)]
    PLACE = {"Winner": 1, "Runner-Up": 2, "Top 4": 4}
    cand = [d for d in decks if d.get("tournamentPlacement") in PLACE and age_days(d.get("submit_date")) <= 10
            and d["deck_name"].lower() not in avoid]
    if args.deck:   # rebuild of a queued reel: the same deck + event (the API gives 20 decks a page: look further back)
        for off in range(20, 220, 20):
            decks += get(f"https://ygoprodeck.com/api/decks/getDecks.php?format=Tournament%20Meta%20Decks&limit=20&offset={off}", headers=UA) or []
        cand = [d for d in decks if d.get("tournamentPlacement") in PLACE and d["deck_name"].strip().lower() == args.deck.lower()
                and args.event.lower() in (d.get("tournamentName") or "").lower()]
    if not cand:
        raise SystemExit("no fresh Yu-Gi-Oh! meta deck (Winner / Runner-Up / Top 4, last 10 days) that wasn't used lately")
    cand.sort(key=lambda d: (PLACE[d["tournamentPlacement"]], -int(d.get("tournamentPlayerCount") or 0), age_days(d.get("submit_date"))))
    deck = cand[0]
    ids = lambda v: json.loads(v) if isinstance(v, str) else v
    main_ids, extra_ids = ids(deck["main_deck"]), ids(deck["extra_deck"])
    uniq = sorted(set(main_ids + extra_ids), key=int)
    inf = {str(c["id"]): c for c in get("https://db.ygoprodeck.com/api/v7/cardinfo.php?id=" + ",".join(uniq), headers=UA)["data"]}
    for cid in uniq:
        for kind, suffix in (("cards", ""), ("cards_cropped", "-art")):
            p = os.path.join(CARDS, f"{cid}{suffix}.jpg")
            if not os.path.exists(p):
                open(p, "wb").write(get(f"https://images.ygoprodeck.com/images/{kind}/{cid}.jpg", raw=True, headers=UA))
    price = lambda cid: round(float(inf[cid]["card_prices"][0].get("tcgplayer_price") or 0), 2)
    ref = lambda cid: {"img": f"cards/{cid}.jpg", "art": f"cards/{cid}-art.jpg", "name": inf[cid]["name"]}
    TYPE = lambda t: 0 if "Monster" in t else 1 if "Spell" in t else 2

    def rows(lst):
        c = collections.Counter(lst)
        return [{"card": ref(k), "n": c[k], "each": price(k), "id": k} for k in sorted(c, key=lambda k: (TYPE(inf[k]["type"]), -c[k], inf[k]["name"]))]
    main_rows, extra_rows = rows(main_ids), rows(extra_ids)
    total = round(sum(r["n"] * r["each"] for r in main_rows + extra_rows), 2)
    STAPLES = re.compile(r"Ash Blossom|Maxx \"C\"|Mulcharmy|Effect Veiler|Ghost Belle|Ghost Ogre|Droll & Lock|Nibiru|Infinite Impermanence|"
                         r"Called by the Grave|Crossout Designator|Triple Tactics|Forbidden Droplet|Dimension Shifter|Bystial|Lightning Storm|"
                         r"Pot of|Harpie's Feather|Evenly Matched|Dominus|Book of|Cosmic Cyclone|Super Polymerization|Droplet", re.I)
    deck_words = {x for x in re.findall(r"[a-z]{4,}", deck["deck_name"].lower())}
    def score(r):
        nm = r["card"]["name"].lower()
        return (-(sum(x in nm for x in deck_words)), TYPE(inf[r["id"]]["type"]), -r["n"], nm)
    engine = sorted([r for r in main_rows if not STAPLES.search(r["card"]["name"])], key=score)[:3]
    cover = str(deck.get("cover_card") or "")
    hook_card = ref(cover) if cover in inf else engine[0]["card"]
    money_rows = sorted(main_rows + extra_rows, key=lambda r: -r["n"] * r["each"])[:3]
    place = PLACE[deck["tournamentPlacement"]]
    place_full = {1: "1ST PLACE", 2: "2ND PLACE", 4: "TOP 4"}[place]
    players = int(deck.get("tournamentPlayerCount") or 0)
    event = deck["tournamentName"].strip()
    when_d = TODAY - dt.timedelta(days=age_days(deck.get("submit_date")))
    dname = deck["deck_name"].strip()
    ep = ep_base("YU-GI-OH TCG META DECK", "Deck: YGOPRODeck Tournament Meta Decks (TCG) · Prices: TCGplayer",
                 dname, 0.686)
    ep["title"] = f"{dname} Deck List"
    big = {1: "1ST", 2: "2ND", 4: "TOP 4"}[place]
    ep["hook"] = dict(pick("meta-screen", [{"small": "THIS DECK", "big": big}, {"small": dname.upper() if fits(dname, 60) else "THIS DECK", "big": big},
                                           {"small": "FRESH RESULT", "big": big}]),
                      after=first_fit([event, re.sub(r"\s*(WCQ\s*)?Regional.*", " Regional", event), "TCG EVENT"], 58, CHIP(58), 2), card=hook_card)
    ep["result"] = {"stamp": place_full, "event": event.upper() if wrap_ok(event, 104, 3) else re.sub(r"\s*WCQ", "", event).upper(),
                    "players": players, "when": first_fit([f"{when_d:%b} {when_d.day}, {when_d.year} · TCG".upper(), "TCG"], 44, CHIP(44), 2)}
    ep["engine"] = {"title": "THE ENGINE", "label": first_fit([dname, ""], 40, CHIP(40), 2), "cards": [{"card": r["card"], "n": r["n"]} for r in engine]}
    ep["list"] = {"main": [{"card": r["card"], "n": r["n"]} for r in main_rows], "extra": [{"card": r["card"], "n": r["n"]} for r in extra_rows],
                  "mainCount": len(main_ids), "extraCount": len(extra_ids)}
    ep["cost"] = {"title": "WHAT IT COSTS", "rows": [{k: r[k] for k in ("card", "n", "each")} for r in money_rows], "total": total,
                  "note": f"Cheapest copies · TCGplayer · {today_note}"}
    ep["end"] = {"name": dname.upper() if wrap_ok(dname, 118, 2) else engine[0]["card"]["name"].upper(),
                 "line": first_fit([f"{place_full} · {event}", place_full], 36, CHIP(36), 2)}
    ep["source"] = {"deckNum": deck["deckNum"], "url": f"https://ygoprodeck.com/deck/{deck['pretty_url']}", "event": event, "players": players}
    info.update(game="ygo", deck=dname, event=event, place=place,
                ev_say="the " + say_name(re.sub(r"\bWCQ\b", "W C Q", event)), ev_txt="the " + event)

# =====================================================================================================================
elif args.kind == "op-meta":
    avoid = {a.strip().lower() for a in args.avoid.split(",") if a.strip()}
    idx = get("https://onepiecetopdecks.com/deck-list/", raw=True, headers=HONEST).decode("utf-8", "ignore")
    pages = set(re.findall(r'href="(https://onepiecetopdecks\.com/deck-list/english-[^"]+)"', idx))
    setno = lambda u: max([int(x) for x in re.findall(r"op-?(\d{1,2})", u.lower())] or [0])
    url = max(pages, key=lambda u: (setno(u), "eb" in u.lower()))
    h = get(url, raw=True, headers=HONEST).decode("utf-8", "ignore")
    cand = []
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", h, flags=re.S):
        c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x))).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", r, flags=re.S)]
        if len(c) < 11 or not re.match(r"\d+n[A-Z]", c[0]):
            continue
        dl, color, dname, date, country, placing, tourn, host = c[0], c[2], c[4], c[5], c[6], c[8], c[9], c[10]
        try:
            d = dt.datetime.strptime(date, "%m/%d/%Y").date()
        except ValueError:
            continue
        pm = re.match(r"(1st|2nd|T4|T8|Top ?4|Top ?8)", placing, re.I)
        if args.deck:   # rebuild of a queued reel: the same deck + event
            if not pm or dname.lower() != args.deck.lower() or args.event.lower() not in f"{tourn} {country}".lower():
                continue
        elif not pm or (TODAY - d).days > 10 or dname.lower() in avoid:
            continue
        p = pm.group(1).lower().replace(" ", "")
        place = {"1st": 1, "2nd": 2, "t4": 4, "top4": 4, "t8": 8, "top8": 8}[p]
        kind = 0 if re.search(r"champ|\bcs\b", tourn, re.I) else 1 if re.search(r"regional", tourn, re.I) else 2 if re.search(r"\btc\b|treasure", tourn, re.I) else 3
        if kind == 3:
            continue
        pl = re.search(r"\((\d+)\)", host)
        cand.append({"list": dl, "color": color, "deck": dname, "date": d, "country": country, "place": place, "kind": kind,
                     "tourn": {0: "Championship", 1: "Regional", 2: "Treasure Cup"}[kind], "players": int(pl.group(1)) if pl else 0})
    if not cand:
        raise SystemExit("no fresh One Piece meta list (Regional / Treasure Cup / Championship, last 10 days) that wasn't used lately")
    cand.sort(key=lambda x: (x["place"], x["kind"], -x["players"], -x["date"].toordinal()))
    for pick_deck in cand[:8]:
        counts = collections.Counter()
        for t in filter(None, pick_deck["list"].split("a")):
            m = re.fullmatch(r"(\d+)n([A-Z0-9]+-\d+)", t)
            if m:
                counts[m.group(2)] += int(m.group(1))
        if sum(counts.values()) != 51 or max(counts.values()) > 4:
            continue
        try:
            cards, don = op_cards(dict(counts))
        except SystemExit as e:
            print("  skip", pick_deck["deck"], e)
            continue
        leaders = [n for n, c in cards.items() if c["type"] == "Leader"]
        if len(leaders) == 1:
            break
    else:
        raise SystemExit("no usable One Piece meta list this week")
    d = pick_deck
    L = leaders[0]
    db = op_db()
    others = [n for n in cards if n != L]
    four = [n for n in others if cards[n]["n"] == 4]
    keys = sorted(four or others, key=lambda n: (-cards[n]["each"], n))[:2]
    leader_name = cards[L]["card"]["name"]
    ORDER = {"Character": 0, "Event": 1, "Stage": 2}
    main = sorted([cards[n] for n in others], key=lambda c: (ORDER.get(c["type"], 3), -c["n"], c["card"]["name"]))
    total = round(sum(c["n"] * c["each"] for c in cards.values()), 2)
    colors = (db.get(L) or [None, None, None, ["Black"]])[3] or ["Black"]
    ltype = ((db.get(L) or [None] * 10)[9] or "").split(" / ")[0]
    dname = d["deck"]
    place_full = {1: "1ST PLACE", 2: "2ND PLACE", 4: "TOP 4", 8: "TOP 8"}[d["place"]]
    event = f"{d['tourn']} {d['country']}".strip()
    ep = ep_base("ONE PIECE META DECK", "Deck: OnePieceTopDecks · Prices: TCGplayer",
                 dname, 0.716)
    ep["title"] = f"{dname} Deck List"
    big = {1: "1ST", 2: "2ND", 4: "TOP 4", 8: "TOP 8"}[d["place"]]
    ep["hook"] = dict(pick("meta-screen", [{"small": "THIS DECK", "big": big}, {"small": dname.upper() if fits(dname, 60) else "THIS DECK", "big": big},
                                           {"small": "FRESH RESULT", "big": big}]),
                      after=first_fit([f"{d['tourn']} · {d['country']}", d["tourn"]], 58, CHIP(58), 2), card=cards[L]["card"])
    ep["result"] = {"stamp": place_full, "event": event.upper(), "players": d["players"],
                    "when": first_fit([f"{d['date']:%b} {d['date'].day}, {d['date'].year}".upper()], 44, CHIP(44), 2)}
    ep["engine"] = {"title": "LEADER + KEY CARDS", "label": first_fit([f"{COLOR_WORD.get(colors[0], '')} · {ltype}".strip(" ·").upper(), COLOR_WORD.get(colors[0], "")], 40, CHIP(40), 2),
                    "cards": [{"card": cards[L]["card"], "n": 1}] + [{"card": cards[k]["card"], "n": cards[k]["n"]} for k in keys]}
    ep["list"] = {"main": [{"card": c["card"], "n": c["n"]} for c in main] + [don], "extra": [], "mainCount": 50, "extraCount": 0,
                  "header": "DECK · 50 + 10 DON!!"}
    money_rows = sorted(cards.values(), key=lambda c: -c["n"] * c["each"])[:3]
    ep["cost"] = {"title": "WHAT IT COSTS", "rows": [{k: c[k] for k in ("card", "n", "each")} for c in money_rows], "total": total,
                  "note": f"Cheapest printing, market price · TCGplayer · {today_note}"}
    ep["end"] = {"name": dname.upper() if wrap_ok(dname, 118, 2) else leader_name.upper(), "line": first_fit([f"{place_full} · {event}", place_full], 36, CHIP(36), 2)}
    ep["source"] = {"url": url, "counts": dict(counts), "event": event, "date": d["date"].isoformat(), "players": d["players"]}
    engine = [cards[L]] + [cards[k] for k in keys]
    info.update(game="op", deck=dname, event=event, place=d["place"], leader=leader_name,
                ev_say=f"a {d['tourn']} in {d['country']}", ev_txt=f"a {d['tourn']} in {d['country']}")
    when_d = d["date"]
    players = d["players"]

# ---------- meta voice + texts (both games) ----------
if args.kind.endswith("meta"):
    place = info["place"]
    verb = {1: "won", 2: "took second at", 4: "made top four at", 8: "made top eight at"}[place]
    verb2 = {1: "took the win", 2: "took second", 4: "made top four", 8: "made top eight"}[place]
    pf = {1: "first place", 2: "second place", 4: "top four", 8: "top eight"}[place]
    ev_say, ev_txt = info["ev_say"], info["ev_txt"]
    D, Ds = dname, say_name(dname)
    pl_w = w(players) if players else ""
    when_up = f"{when_d:%b} {when_d.day}, {when_d.year}".upper()
    src_up = "ONEPIECETOPDECKS" if OP else "YGOPRODECK"
    facts = []
    # hook fact 1: the result itself (players + placing)
    hk = hook_card if not OP else cards[L]["card"]
    small = {1: "THIS LIST BEAT", 2: "2ND PLACE OUT OF", 4: "TOP 4 OUT OF", 8: "TOP 8 OUT OF"}[place] if players else "FRESH RESULT"
    scr = fact_screen(small, f"{players} PLAYERS" if players else {1: "1ST", 2: "2ND", 4: "TOP 4", 8: "TOP 8"}[place], place_full,
                      first_body([f"{event} · {when_up}".upper(), f"{src_up} · {when_up}"]), hk, "gold")
    hooks = [(f"This {Ds} list {verb} {ev_say}.", "Here's the exact list."), (f"{Ds} just {verb} {ev_say}.", "Card for card, here it is.")]
    if players:
        hooks.append((f"{cap(pl_w)} players, and {Ds} {verb2}.", "Here's the list."))
    h = pick("meta-hook", hooks)
    if scr:
        facts.append({"id": "result", "screen": scr, "cap": "", "lines": [(h[0], h[0].replace(Ds, D), [D]), (h[1], h[1], ())]})
    if OP:
        pool = [c for n, c in cards.items() if n != L]
        boss, boss_word = cards[L], "leader"
        val = lambda c: c["n"] * c["each"]
    else:
        pool = [r for r in main_rows + extra_rows]
        boss, boss_word = engine[0], "boss"
        val = lambda r: r["n"] * r["each"]
        ban_of = lambda r: (inf[r["id"]].get("banlist_info") or {}).get("ban_tcg")
        lim = sorted([r for r in pool if ban_of(r) in ("Limited", "Semi-Limited")], key=lambda r: -r["each"])
        if lim:
            r = lim[0]
            scr = fact_screen("THIS LIST STILL RUNS", r["card"]["name"], BAN_STAMP[ban_of(r)],
                              first_body([f"TCG BAN LIST · YGOPRODECK · {DATE_UP}", f"TCG BAN LIST · {DATE_UP}"]), r["card"])
            word = {"Limited": "limited", "Semi-Limited": "semi-limited"}[ban_of(r)]
            if scr:
                facts.append({"id": "limited", "screen": scr, "cap": f"It still runs {r['card']['name']} ({word} in the TCG).",
                              "lines": [sl(pick("meta-lim-hook", ["{x} is " + word + ".", "{x}. Still " + word + " today."]), r["card"]["name"]),
                                        sl(f"And the list that {verb} {{ev}} still made room for it.", ev=ev_say)]})
    eng_names = {c["card"]["name"] for c in engine}
    many = sorted([c for c in pool if c["n"] == (4 if OP else 3) and c["card"]["name"] in eng_names], key=lambda c: -c["each"])
    if many:
        c = many[0]
        scr = fact_screen(f"{w(c['n']).upper()} COPIES OF", c["card"]["name"], place_full, first_body([f"DECK: {src_up} · {when_up}"]), c["card"], "gold")
        if scr:
            facts.append({"id": "copies", "screen": scr, "cap": f"{c['n']} copies of {c['card']['name']}.",
                          "lines": [sl(pick("meta-copies-hook", ["{n} copies of {x}.", "This list maxes out {x}."]), c["card"]["name"], n=cap(w(c["n"]))),
                                    sl(f"That's how {{d}} {verb2}.", d=Ds)]})
    tech = sorted([c for c in pool if c["n"] == 1 and c["card"]["name"] not in eng_names and not STAPLES_ANY.search(c["card"]["name"])
                   and c["card"]["name"] != "DON!!"], key=lambda c: -c["each"])
    if tech:
        c = tech[0]
        scr = fact_screen("THE ONE-OF TECH", c["card"]["name"], "1 COPY", first_body([f"DECK: {src_up} · {when_up}"]), c["card"], "gold")
        if scr:
            facts.append({"id": "tech", "screen": scr, "cap": f"The one-of tech: {c['card']['name']}.",
                          "lines": [sl(pick("meta-tech-hook", ["Just one copy of {x}.", "One {x}. That's the tech."]), c["card"]["name"]),
                                    sl(f"In the {{d}} list that {verb} {{ev}}.", d=Ds, ev=ev_say)]})
    res = [f"{cap(pf)}, out of {pl_w} players." if players else f"{cap(pf)}, {ev_say}.", f"{cap(pf)} at {ev_say}."]
    r = pick("meta-result", res)
    result_line = line("result", r, r, "resStamp")
    v = []
    for i, c in enumerate(engine):
        nm = c["card"]["name"]
        if OP and i == 0:
            t = pick("op-meta-engine", ["Leader {x}.", "{x} leads.", "The leader, {x}."])
            v.append(line("engine", t.format(x=say_name(nm)), t.format(x=nm), "engine0", [nm]))
            continue
        sp, sh = count_phrase(c["n"], nm, say_name(nm))
        pre = "and " if i == len(engine) - 1 else ""
        end = "." if i == len(engine) - 1 else ","
        v.append(line("engine", pre + sp + end, pre + sh + end, f"engine{i}", [nm]))
    lst = []
    if OP:
        li = pick("op-list", ["Here's all fifty cards, and the ten DON.", "All fifty cards, plus ten DON.", "The full fifty, and ten DON."])
        lst.append(line("list", li, li, "listMain"))
    else:
        li = pick("ygo-list", [f"Here's all {w(len(main_ids))} cards.", f"All {w(len(main_ids))} cards in the main deck.", f"The full {w(len(main_ids))}."])
        lst.append(line("list", li, li, "listMain"))
        if extra_ids:
            ex = pick("ygo-extra", [f"And {w(len(extra_ids))} in the extra deck.", f"Plus {w(len(extra_ids))} in the extra deck."])
            lst.append(line("list", ex, ex, "listExtra"))
    strip = lambda c: {k_: c[k_] for k_ in ("card", "n", "each")}
    rest = sorted([c for c in pool if c["card"]["name"] != boss["card"]["name"]], key=lambda c: -val(c))[:2]
    order, flag, cost_lines, twist_cap = twist([strip(boss)] + [strip(c) for c in rest], boss_word, total, "the")
    for x in cost_lines:   # "All the cards together" reads fine; the count is on screen
        x["say"] = x["say"].replace("All the cards together", "Every card together")
        x["show"] = x["show"].replace("All the cards together", "Every card together")
    ep["cost"] = {"title": pick("twist-title", ["THE TWIST", "PLOT TWIST", "WAIT FOR IT"]), "rows": order, "total": total, "flag": flag,
                  "note": ep["cost"]["note"]}
    mv = sorted([c for c in engine[1 if OP else 0:] if c["card"]["img"] != hk["img"]] or engine,
                key=lambda c: (not c.get("text", True), -c["n"]))[0]   # a card with an effect to read first (owner, 2026-12-23)
    end_t, kicker = pick("meta-end2", [
        ("And everyone who sat across from it remembers {x}.", "THE REAL MVP"),
        ("If you played against it, you already know {x}.", "TABLE TERROR"),
        ("{n} copies of {x}. Everyone at the table saw it coming.", "THE REAL MVP")])
    et = sl(end_t, mv["card"]["name"], n=cap(w(mv["n"])))
    ep["end"] = end_screen([D, mv["card"]["name"]] if not OP else [D, leader_name], first_fit([f"{place_full} · {event}", place_full], 34,
                           CHIP(34) + width(kicker, 34) + CHIP(34) + 20, 2), kicker, mv["card"])
    F = assemble(facts, ("op" if OP else "ygo") + "-meta-fact", result_line, v, cost_lines, lst,
                 line("end", et[0], et[1], "endSlam", et[2]), extra=bool(not OP and extra_ids))
    game = "One Piece" if OP else "Yu-Gi-Oh!"
    title = pick("meta-title", [f"{D} Deck List: {pf.title()} at {event}", f"{D} {pf.title()} Deck List ({event})", f"{D}: The {pf.title()} List from {event}"])
    if len(title) > 60:
        title = f"{D} Deck List: {pf.title()}"[:100]
    when_txt = f"{when_d:%b} {when_d.day}, {when_d.year}"
    pl_txt = f"{players:,} players, " if players else ""
    first = pick("meta-caption", [f"{D} deck list that {verb} {ev_txt} ({pl_txt}{when_txt}). The full list, card by card.",
                                  f"{pf.capitalize()} at {event} ({pl_txt}{when_txt}): this is the exact {D} list.",
                                  f"Fresh {game} result: {D} {verb2} at {ev_txt} ({pl_txt}{when_txt})."])
    eng = " · ".join(f"{c['card']['name']} x{c['n']}" for c in engine)
    money = " · ".join(f"{c['card']['name']} x{c['n']} (${c['n'] * c['each']:.2f})" for c in ep["cost"]["rows"])
    if OP:
        caption = (first + "\n\n" + (F["cap"] + "\n" if F["cap"] else "") + twist_cap + "\n" + f"Leader + key cards: {eng}\nWhere the money goes: {money}\nWhole deck: about ${round(total)} with the cheapest copies.\n\n"
                   + f"Deck: OnePieceTopDecks. Prices: TCGplayer, cheapest printing, {today_note}.\n"
                   + "#onepiecetcg #onepiececardgame #optcg #tcg #optcgdecklist")
        place_tag = {1: "1st", 2: "2nd", 4: "Top 4", 8: "Top 8"}[place]
        info["label"] = f"Deck List: {D} {event} {place_tag} (One Piece meta)"
    else:
        caption = (first + "\n\n" + (F["cap"] + "\n" if F["cap"] else "") + twist_cap + "\n" + f"Engine: {eng}\nWhere the money goes: {money}\nWhole deck: about ${round(total)} with the cheapest copies.\n\n"
                   + f"Deck: YGOPRODeck Tournament Meta Decks (TCG). Prices: TCGplayer, cheapest printing, {today_note}.\n"
                   + "#yugioh #yugiohtcg #yugiohocg #ygo #tcg")
        place_tag = {1: "1st", 2: "2nd", 4: "Top 4"}[place]
        info["label"] = f"Deck List: {D} {event} {place_tag} (Yu-Gi-Oh! meta)"
    info["slug"] = ("op-meta-" if OP else "ygo-meta-") + re.sub(r"[^a-z0-9]+", "-", D.lower()).strip("-")

# ---------- safe box + text checks ----------
for k, size, extra, sp in [("result.when", 44, CHIP(44), 2), ("engine.label", 40, CHIP(40), 2)]:
    a, b = k.split(".")
    t = ep[a].get(b) or ""
    if t and not fits(t, size, extra, sp):
        SAFE_PROBLEMS.append(f"{k} '{t}' is wider than the safe box")
for k, size, lines in [("end.name", 104, ep["end"].get("lines", 2)), ("result.event", 104, 3)]:
    a, b = k.split(".")
    if not wrap_ok(ep[a][b], size, lines):
        SAFE_PROBLEMS.append(f"{k} '{ep[a][b]}' does not fit the safe box")
for sc in ("hook", "fact"):   # new look: headline, stamp and source line measured again (fact_screen chose sizes that fit)
    F_ = ep.get(sc)
    if not F_:
        continue
    if not wrap_ok(F_["small"], 58, 1) or (F_.get("big") and not wrap_ok(F_["big"], F_["bigSize"], F_["lines"])):
        SAFE_PROBLEMS.append(f"{sc} headline does not fit the safe box")
    if not fits(F_["stamp"], F_["stampSize"], 2 * 30 + 20 + 40, 4) or not body_fits(F_["proof"]):
        SAFE_PROBLEMS.append(f"{sc} stamp or source line wider than the safe box")
if width(ep["end"]["line"], 34) + width(ep["end"]["kicker"], 34) + 2 * CHIP(34) + 20 > SAFE_W:
    SAFE_PROBLEMS.append("end chips wider than the safe box")
if any(len(c["card"]["name"]) > 0 and not wrap_ok(c["card"]["name"], 46, 2) for c in ep["engine"]["cards"]):
    SAFE_PROBLEMS.append("an engine card name does not fit two lines")
ep["card3d_px"] = 900   # big cards are up to ~930 px tall now: Blender renders them at 900 px so they stay sharp
if not fits(ep["result"]["stamp"], 130, 80, 4):
    SAFE_PROBLEMS.append(f"stamp '{ep['result']['stamp']}' is wider than the safe box")
if not fits(ep["chip"], 44, CHIP(44), 2):
    SAFE_PROBLEMS.append("top chip too wide")
txt_problems = text_problems(title, caption, [x["say"] for x in ep["voice"]])
info.update(title=title, total=total, safe=SAFE_PROBLEMS, text=txt_problems, variants=used_variants,
            asset=f"deck-list-{info['slug']}-{args.date}.mp4", episode="episodes/episode.json")
json.dump(ep, open(os.path.join(ROOT, "episodes", "episode.json"), "w"), indent=1, ensure_ascii=False)
open(os.path.join(ROOT, "out", "post.txt"), "w").write(f"YouTube title: {title}\n\n{caption}\n")
json.dump(info, open(os.path.join(ROOT, "out", "info.json"), "w"), indent=1, ensure_ascii=False, default=str)
print(json.dumps({k: info[k] for k in ("label", "title", "slug", "total", "safe", "text")}, ensure_ascii=False, default=str))
for x in ep["voice"]:
    print(f"  {x['scene']:7s} {x.get('cue') or '':10s} {x['say']}")
if SAFE_PROBLEMS or txt_problems:
    sys.exit("CHECK FAILED: " + "; ".join(SAFE_PROBLEMS + txt_problems))
