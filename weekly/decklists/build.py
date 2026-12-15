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
from common import ORD, get, money_say, text_problems, w  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("kind", choices=["op-starter", "ygo-starter", "op-meta", "ygo-meta"])
ap.add_argument("--code")
ap.add_argument("--date", required=True, help="posting day (New York), YYYY-MM-DD")
ap.add_argument("--seed", default="")
ap.add_argument("--avoid", default="", help="deck names used lately (meta), comma separated")
ap.add_argument("--recent", help="json {beat: [recently used variant ids]} so wording rotates week to week")
ap.add_argument("--counts", help="json file with hand-checked counts for a starter Limitless has no list for")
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


def pick(beat, options):
    """Rotates wording: never the variant used the last 2 times for this beat, else random (seeded per slot)."""
    ids = list(range(len(options)))
    recent = RECENT.get(beat, [])[-2:]
    fresh = [i for i in ids if i not in recent] or ids
    i = rng.choice(fresh)
    used_variants[beat] = i
    return options[i]


def cap(s):
    return s[:1].upper() + s[1:]


def say_name(s):
    """Spoken spelling: weekly/names.json "say" respellings (pronunciation.md), punctuation the voice trips on removed."""
    for a, b in NAMES["say"].items():
        s = re.sub(rf"(?<![\w-]){re.escape(a)}(?![\w-])", b, s)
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
                                                 "group": g["name"], "price": min(pr[p["productId"]])})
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
                    "n": counts[n], "each": price, "type": o["type"], "number": n}
    if bad:
        raise SystemExit(f"no picture for {bad}")
    don = os.path.join(CARDS, "DON-549342.jpg")   # the PLAIN DON!! card, never a promo/manga/alt DON (owner 2026-12-08)
    if not os.path.exists(don):
        open(don, "wb").write(get("https://tcgplayer-cdn.tcgplayer.com/product/549342_in_1000x1000.jpg", raw=True, headers=BROWSER))
    don_card = {"card": {"img": "cards/op/DON-549342.jpg", "art": "cards/op/DON-549342.jpg", "name": "DON!!"}, "n": 10}
    return cards, don_card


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


today_note = f"{TODAY:%b} {TODAY.day}, {TODAY.year}"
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
    ep = ep_base("ONE PIECE DECK LIST", "Card images © Eiichiro Oda/Shueisha, Toei Animation · © Bandai · Counts: Limitless TCG · Prices: TCGplayer · Fan-made, not affiliated",
                 name, 0.716)
    ep["title"] = f"{short_code} {name} Deck List"
    after = first_fit([f"{short_code} · {name}", name, short_code], 58, CHIP(58), 2)
    ep["hook"] = pick("op-starter-screen", [
        {"small": "STARTER DECK", "big": short_code, "after": first_fit([name, short_code], 58, CHIP(58), 2)},
        {"small": "EVERY CARD IN", "big": short_code, "after": first_fit([name, short_code], 58, CHIP(58), 2)},
        {"small": f"LEADER {leader_name}".upper() if fits(f"LEADER {leader_name}", 60) else "STARTER DECK", "big": short_code, "after": after}])
    ep["hook"] = dict(ep["hook"], card=cards[L]["card"])
    ep["result"] = {"stamp": first_fit(["STARTER DECK", "STARTER"], 130, 80, 4), "event": name.upper(), "players": 0,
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
    ep["end"] = {"name": end_name.upper(),
                 "line": first_fit(["ONE PIECE · STARTER DECK", "STARTER DECK"], 36, CHIP(36), 2)}
    ep["source"] = {"counts": counts, "counts_from": "Limitless TCG" if not args.counts else "weekly/state.json op_counts", "code": code}

    Ls, Lp = say_name(leader_name), leader_name
    k = [cards[x] for x in keys]
    nw = w(num)
    v = []
    h = pick("op-starter-hook", [
        (f"Starter deck {nw}.", f"{name}!"),
        (f"Everything inside starter deck {nw}.", f"{name}."),
        (f"{Ls} leads this one.", f"Starter deck {nw}, {name}."),
        (f"Here's the full list for starter deck {nw}.", f"{name}" + (f", from {month_say}." if month_say else ".")),
        (f"Card by card, starter deck {nw}.", f"{name}!")])
    h_show = [x.replace(Ls, Lp) for x in h]
    v.append(line("hook", h[0], h_show[0], "hookSlam", [Lp] if Ls in h[0] else ()))
    v.append(line("hook", say_name(h[1]), h_show[1], "hookWon"))
    r = pick("op-starter-result", [("Fifty-one cards, plus ten DON.", None), (f"{Ls} up front, fifty cards behind.", Lp),
                                   ((f"Released {month_say}. Fifty-one cards, ten DON." if month_say else "Fifty-one cards and ten DON."), None)])
    v.append(line("result", r[0], r[0].replace(Ls, Lp), "resStamp", [r[1]] if r[1] else ()))
    lead = pick("op-starter-engine", ["Leader {L},", "{L} leads,", "The leader, {L},"])
    if "leads" in h[0]:
        lead = "Leader {L},"
    v.append(line("engine", lead.format(L=Ls), lead.format(L=Lp), "engine0", [Lp]))
    for i, c in enumerate(k):
        sp, sh = count_phrase(c["n"], c["card"]["name"], say_name(c["card"]["name"]))
        pre = "and " if i == len(k) - 1 else ""
        end = "." if i == len(k) - 1 else ","
        v.append(line("engine", pre + sp + end, pre + sh + end, f"engine{i + 1}", [c["card"]["name"]]))
    li = pick("op-list", ["Here's all fifty cards, and the ten DON.", "All fifty cards, plus ten DON.", "The full fifty, and ten DON."])
    v.append(line("list", li, li, "listMain"))
    intro = pick("cost-intro", ["Now, the singles.", "Now the price tag.", "Here's what it costs.", ""])
    if intro:
        v.append(line("cost", intro))
    lc = pick("op-starter-cost0", ["The leader, {m}.", "{L}, {m}."])
    v.append(line("cost", lc.format(L=Ls, m=money_say(cards[L]["each"])), lc.format(L=Lp, m=money_say(cards[L]["each"])), "cost0",
                  [Lp] if "{L}" in lc else ()))
    for i, c in enumerate(k):
        sp, sh = count_phrase(c["n"], c["card"]["name"], say_name(c["card"]["name"]))
        m = money_say(c["n"] * c["each"])
        v.append(line("cost", f"{sp}, {m}.", f"{sh}, {m}.", f"cost{i + 1}", [c["card"]["name"]]))
    tot = pick("starter-total", ["Every card inside, {m}!", "The whole deck, {m}!", "All fifty-one cards, {m}!"])
    v.append(line("cost", tot.format(m=money_say(total)), None, "costTotal"))
    en = pick("op-starter-end", [f"{name}. Starter deck {nw}.", f"{name}. That's the whole box.", f"Starter deck {nw}, {name}."])
    v.append(line("end", say_name(en), en, "endSlam"))
    ep["voice"] = v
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
               + f"Leader + key cards: {leader_name} (leader) · " + " · ".join(f"{c['card']['name']} x{c['n']}" for c in k) + "\n"
               + f"Every card inside, as singles: about ${round(total)}" + (f". Sealed: about ${round(sealed)}." if sealed else ".") + "\n\n"
               + f"Counts: Limitless TCG. Prices: TCGplayer, cheapest printing, {today_note}.\n"
               + "© Eiichiro Oda/Shueisha, Toei Animation, Bandai. Fan-made, not affiliated.\n"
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
    others = sorted([r for r in main if r["card"]["name"] not in (key1, key2)], key=lambda r: -r["n"] * r["each"])
    ep = ep_base("YU-GI-OH STRUCTURE DECK", "Card images © Studio Dice/SHUEISHA, TV TOKYO, KONAMI · Counts: Yugipedia · Prices: TCGplayer · Fan-made, not affiliated",
                 short, 0.686)
    ep["title"] = f"{set_name} Deck List"
    ep["hook"] = dict(pick("ygo-starter-screen", [
        {"small": "STRUCTURE DECK", "big": code.upper(), "after": first_fit([short, code.upper()], 58, CHIP(58), 2)},
        {"small": "EVERY CARD IN", "big": code.upper(), "after": first_fit([short, code.upper()], 58, CHIP(58), 2)},
        {"small": f"FROM {year}", "big": code.upper(), "after": first_fit([short, code.upper()], 58, CHIP(58), 2)}]), card=ref(key1))
    ep["result"] = {"stamp": first_fit(["STRUCTURE DECK", "STRUCTURE"], 130, 80, 4), "event": short.upper(), "players": 0,
                    "when": first_fit([f"{size} CARDS · {year}", f"{size} CARDS"], 44, CHIP(44), 2)}
    ep["engine"] = {"title": "THE KEY CARDS", "label": "", "cards": [{"card": r["card"], "n": r["n"]} for r in keys]}
    ep["list"] = {"main": [{"card": r["card"], "n": r["n"]} for r in main], "extra": [], "mainCount": size, "extraCount": 0}
    ep["cost"] = {"title": "WHAT IT'S WORTH", "rows": [{k: r[k] for k in ("card", "n", "each")} for r in keys + others[:1]], "total": total,
                  "note": f"Singles, market price · TCGplayer · {today_note}"}
    ep["end"] = {"name": short.upper(), "line": first_fit([f"{code.upper()} · YU-GI-OH STRUCTURE DECK", f"{code.upper()} · STRUCTURE DECK"], 36, CHIP(36), 2)}
    ep["source"] = {"code": code, "counts": "Yugipedia " + page, "tcgcsv_group": g["groupId"], "sealed_market": sealed,
                    "rows": [{"code": r["code"], "name": r["name"], "n": r["n"]} for r in rows]}
    nw = w(num) if num < 100 else str(num)
    ys = year_say(year)
    K1s, K1 = say_name(key1), key1
    v = []
    h = pick("ygo-starter-hook", [
        (f"Structure deck {nw}, from {ys}.", f"{short}!"),
        (f"Everything inside structure deck {nw}.", f"{short}."),
        (f"Back to {ys}. Structure deck {nw}.", f"{short}!"),
        (f"{K1s} leads this one.", f"Structure deck {nw}, {short}."),
        (f"Card by card, structure deck {nw}.", f"{short}.")])
    v.append(line("hook", h[0], h[0].replace(K1s, K1), "hookSlam", [K1] if K1s in h[0] else ()))
    v.append(line("hook", say_name(h[1]), h[1], "hookWon"))
    ordinal = ORD.get(num, "")
    r = pick("ygo-starter-result", [f"{w(size).capitalize()} cards, straight out of the box.",
                                    (f"The {ordinal} structure deck ever. {w(size).capitalize()} cards." if ordinal else f"{w(size).capitalize()} cards in the box."),
                                    f"{w(size).capitalize()} cards, released {ys}."])
    v.append(line("result", r, r, "resStamp"))
    for i, c in enumerate(keys):
        sp, sh = count_phrase(c["n"], c["card"]["name"], say_name(c["card"]["name"]))
        if i == 0:
            t = pick("ygo-starter-engine", ["{x} at the top,", "{x} first,", "Up front, {x},"])
            v.append(line("engine", t.format(x=sp), t.format(x=sh), "engine0", [c["card"]["name"]]))
        else:
            t = pick("ygo-starter-engine2", ["and {x} right behind it.", "then {x}.", "and {x}."])
            v.append(line("engine", t.format(x=sp), t.format(x=sh), "engine1", [c["card"]["name"]]))
    li = pick("ygo-list", [f"Here's all {w(size)} cards.", f"All {w(size)} cards in the deck.", f"The full {w(size)}."])
    v.append(line("list", li, li, "listMain"))
    intro = pick("cost-intro", ["Now, the singles.", "Now the price tag.", "Here's what it's worth.", ""])
    if intro:
        v.append(line("cost", intro))
    cr = ep["cost"]["rows"]
    for i, c in enumerate(cr):
        sp, sh = count_phrase(c["n"], c["card"]["name"], say_name(c["card"]["name"]))
        m = money_say(c["n"] * c["each"])
        tail = ", the priciest card" if i == 2 and c is cr[2] and c["n"] * c["each"] >= max(x["n"] * x["each"] for x in cr) else ""
        v.append(line("cost", f"{sp}{tail}, {m}.", f"{sh}{tail}, {m}.", f"cost{i}", [c["card"]["name"]]))
    tot = pick("starter-total", ["Every card inside, {m}!", "The whole deck, {m}!", "All {n} cards, {m}!"])
    v.append(line("cost", tot.format(m=money_say(total), n=w(size)), None, "costTotal"))
    en = pick("ygo-starter-end", [f"{short}. Structure deck {nw}.", f"{short}. That's the whole box.", f"Structure deck {nw}, {short}."])
    v.append(line("end", say_name(en), en, "endSlam"))
    ep["voice"] = v
    title = pick("ygo-starter-title", [f"{short} {code.upper()} Deck List: All {size} Cards", f"{code.upper()} {short} Structure Deck List",
                                       f"{short} ({code.upper()}) Structure Deck: Every Card"])
    caption = (pick("ygo-starter-caption", [
        f"Yu-Gi-Oh! Structure Deck: {short} ({code.upper()}) deck list: all {size} cards, from {year}.",
        f"Every card in {short} ({code.upper()}), the {ordinal or 'classic'} Yu-Gi-Oh! structure deck: the full {size}.",
        f"The full {short} ({code.upper()}) list, card by card, led by {key1}."]) + "\n\n"
        + "Key cards: " + " · ".join(f"{c['card']['name']} x{c['n']}" for c in keys) + "\n"
        + f"Every card inside, as singles: about ${round(total)}" + (f". Sealed: about ${round(sealed)}." if sealed else ".") + "\n\n"
        + f"Card counts: Yugipedia. Prices: TCGplayer market, {today_note}.\n"
        + "© Studio Dice/SHUEISHA, TV TOKYO, KONAMI. Fan-made, not affiliated.\n"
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
    ep = ep_base("YU-GI-OH TCG META DECK", "Card images © Studio Dice/SHUEISHA, TV TOKYO, KONAMI · Deck: YGOPRODeck Tournament Meta Decks (TCG) · Prices: TCGplayer · Fan-made, not affiliated",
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
        if not pm or (TODAY - d).days > 10 or dname.lower() in avoid:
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
    ep = ep_base("ONE PIECE META DECK", "Card images © Eiichiro Oda/Shueisha, Toei Animation · © Bandai · Deck: OnePieceTopDecks · Prices: TCGplayer · Fan-made, not affiliated",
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
    v = []
    pl_w = w(players) if players else ""
    hooks = [(f"This {Ds} list {verb} {ev_say}.", "Here's the exact list."),
             (f"{Ds} just {verb} {ev_say}.", "Card for card, here it is."),
             (f"The {Ds} list that {verb} {ev_say}.", "Every card in it.")]
    if players:
        hooks.append((f"{cap(pl_w)} players, and {Ds} {verb2}.", "Here's the list."))
    h = pick("meta-hook", hooks)
    v.append(line("hook", h[0], h[0].replace(Ds, D), "hookSlam", [D]))
    v.append(line("hook", h[1], h[1], "hookWon"))
    res = [f"{cap(pf)}, out of {pl_w} players." if players else f"{cap(pf)}, {ev_say}.", f"{cap(pf)} at {ev_say}."]
    r = pick("meta-result", res)
    v.append(line("result", r, r, "resStamp"))
    for i, c in enumerate(engine):
        nm = c["card"]["name"]
        if OP and i == 0:
            t = pick("op-meta-engine", ["Leader {x},", "{x} leads,", "The leader, {x},"])
            v.append(line("engine", t.format(x=say_name(nm)), t.format(x=nm), "engine0", [nm]))
            continue
        sp, sh = count_phrase(c["n"], nm, say_name(nm))
        pre = "and " if i == len(engine) - 1 else ""
        end = "." if i == len(engine) - 1 else ","
        v.append(line("engine", pre + sp + end, pre + sh + end, f"engine{i}", [nm]))
    if OP:
        li = pick("op-list", ["Here's all fifty cards, and the ten DON.", "All fifty cards, plus ten DON.", "The full fifty, and ten DON."])
        v.append(line("list", li, li, "listMain"))
    else:
        li = pick("ygo-list", [f"Here's all {w(len(main_ids))} cards.", f"All {w(len(main_ids))} cards in the main deck.", f"The full {w(len(main_ids))}."])
        v.append(line("list", li, li, "listMain"))
        if extra_ids:
            ex = pick("ygo-extra", [f"And {w(len(extra_ids))} in the extra deck.", f"Plus {w(len(extra_ids))} in the extra deck."])
            v.append(line("list", ex, ex, "listExtra"))
    intro = pick("meta-cost-intro", ["Now, where the money goes.", "Now the price tag.", "Here's what it costs.", ""])
    if intro:
        v.append(line("cost", intro))
    for i, c in enumerate(ep["cost"]["rows"]):
        sp, sh = count_phrase(c["n"], c["card"]["name"], say_name(c["card"]["name"]))
        m = money_say(c["n"] * c["each"])
        v.append(line("cost", f"{sp}, {m}.", f"{sh}, {m}.", f"cost{i}", [c["card"]["name"]]))
    tot = pick("meta-total", ["The whole deck, {m}!", "All of it, {m}!", "Every card, {m}!"])
    v.append(line("cost", tot.format(m=money_say(total)), None, "costTotal"))
    en = pick("meta-end", [f"{Ds}. {cap(pf)} at {ev_say}.", f"{Ds}, {pf}.", f"That's {Ds}. {cap(pf)}."])
    v.append(line("end", en, en.replace(Ds, D), "endSlam", [D]))
    ep["voice"] = v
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
        caption = (first + "\n\n" + f"Leader + key cards: {eng}\nWhere the money goes: {money}\nWhole deck: about ${round(total)} with the cheapest copies.\n\n"
                   + f"Deck: OnePieceTopDecks. Prices: TCGplayer, cheapest printing, {today_note}.\n"
                   + "© Eiichiro Oda/Shueisha, Toei Animation, Bandai. Fan-made, not affiliated.\n#onepiecetcg #onepiececardgame #optcg #tcg #optcgdecklist")
        place_tag = {1: "1st", 2: "2nd", 4: "Top 4", 8: "Top 8"}[place]
        info["label"] = f"Deck List: {D} {event} {place_tag} (One Piece meta)"
    else:
        caption = (first + "\n\n" + f"Engine: {eng}\nWhere the money goes: {money}\nWhole deck: about ${round(total)} with the cheapest copies.\n\n"
                   + f"Deck: YGOPRODeck Tournament Meta Decks (TCG). Prices: TCGplayer, cheapest printing, {today_note}.\n"
                   + "© Studio Dice/SHUEISHA, TV TOKYO, KONAMI. Fan-made, not affiliated.\n#yugioh #yugiohtcg #yugiohocg #ygo #tcg")
        place_tag = {1: "1st", 2: "2nd", 4: "Top 4"}[place]
        info["label"] = f"Deck List: {D} {event} {place_tag} (Yu-Gi-Oh! meta)"
    info["slug"] = ("op-meta-" if OP else "ygo-meta-") + re.sub(r"[^a-z0-9]+", "-", D.lower()).strip("-")

# ---------- safe box + text checks ----------
for k, size, extra, sp in [("hook.after", 58, CHIP(58), 2), ("result.when", 44, CHIP(44), 2), ("end.line", 36, CHIP(36), 2), ("engine.label", 40, CHIP(40), 2)]:
    a, b = k.split(".")
    t = ep[a].get(b) or ""
    if t and not fits(t, size, extra, sp):
        SAFE_PROBLEMS.append(f"{k} '{t}' is wider than the safe box")
for k, size, lines in [("hook.big", 170, 1), ("hook.small", 60, 1), ("end.name", 118, 2), ("result.event", 104, 3)]:
    a, b = k.split(".")
    if not wrap_ok(ep[a][b], size, lines):
        SAFE_PROBLEMS.append(f"{k} '{ep[a][b]}' does not fit the safe box")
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
