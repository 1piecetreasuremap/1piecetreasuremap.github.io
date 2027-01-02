"""Saturday Quiz reel, one game per run, on GitHub with the Mac off (owner, 2026-12-25: "I want everything to be happening when my Mac is off").
  python3 quiz.py --slot 2027-01-02 --game ygo|op [--used out/used.json]   -> out/quiz.mp4, out/info.json (texts, voice, what was used)
  python3 quiz.py --plan 12        12 weeks of quizzes with today's prices, texts only (test, makes no video)
  python3 quiz.py --names          says every name in the bank with its voice and listens to it (test)
Look + sound = the samples the owner approved on 2026-12-24 (src/Quiz.tsx, voices am_puck = Yu-Gi-Oh!, af_heart = One Piece): never change without asking.
Prices are the current ones when the quiz is made, early that morning (owner, 2027-01-02: "Just use the current"); older than yesterday = no reel, tried again later.
Cards: bank.py. A quiz never comes back: the used ones are in weekly/state.json ideas.quiz_used."""
import argparse, datetime as dt, json, os, random, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); WEEKLY = os.path.dirname(HERE)
sys.path[:0] = [HERE, WEEKLY]
import bank  # noqa: E402
from common import get, master_problems, name_heard, script_recall, text_problems, transcribe_windows, w, whisper  # noqa: E402

G = {"ygo": dict(cat=2, voice="am_puck", accent="#a78bfa", screen="YU-GI-OH!", name="Yu-Gi-Oh!", thing="card", tags="#yugioh #yugiohtcg #yugiohcards #tcg #cardquiz"),
     "op": dict(cat=68, voice="af_heart", accent="#ff5a4f", screen="ONE PIECE", name="One Piece", thing="card", tags="#onepiecetcg #optcg #onepiececardgame #onepiece #cardquiz")}
FIRST = "2026-12-26"  # the approved pair, with its own cards and lines
SAY = {"Kuriboh": "Koo-ree-bo", "Doflamingo": "Doe-flamingo", "Mr. 1": "Mister One", "X Drake": "Ex Drake", "Usopp": "Oo-sop", "Raizo": "Rye-zoh", "Raigeki": "Rye-gecky", "Jinzo": "Jin-zoh"}
ALIAS = {"Sanji": ["sanjay", "sunji", "sanjee"], "Zoro": ["zorro", "zoro"], "Hancock": ["hancock"],
         "Black Maria": ["blackmaria"], "Denjiro": ["10-0", "10 0", "den jiro", "denjero", "ten zero"], "Raizo": ["ryzo", "rizo", "raizo"], "Roronoa Zoro": ["rorno azaro", "roronoa zorro", "rorona zoro"],
         "Kuriboh": ["curry bow", "curry bo", "curry ball", "kuribo", "curibo", "couribo"], "Man-Eater Bug": ["maniter bug", "man eater bug"], "Mystical Elf": ["mystical alpha", "mystical elf"],
         "Toon Mermaid": ["tune more made", "tune mermaid"], "Toon World": ["tuneworld", "tune world"]}


def stamp():
    """When TCGplayer's prices were last renewed, New York date."""
    s = get("https://tcgcsv.com/last-updated.txt", raw=True).decode().strip()
    from common import NY
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z").astimezone(NY).date().isoformat()


def weeks_left(used, game):
    """How many Saturdays the round 3 cards still cover (the watchdog warns under 4)."""
    seen = {u.get("r3") for u in used}
    return sum(r[0] not in seen for r in bank.R3[game])


_T = {}


def table(game, group):
    """Every card of a set: {id: name, number, subtypes, price}."""
    if group not in _T:
        base = "https://tcgcsv.com/tcgplayer/%d/%d/" % (G[game]["cat"], group)
        price = {}
        for r in get(base + "prices")["results"]:
            if game == "op" or r["subTypeName"] == "Unlimited":
                price[r["productId"]] = r["marketPrice"]
        _T[group] = {p["productId"]: dict(name=p["name"], price=price.get(p["productId"]), **{e["name"]: e["value"] for e in p["extendedData"]})
                     for p in get(base + "products")["results"]}
    return _T[group]


def dollars(v):
    return "one dollar" if round(v) == 1 else w(round(v)) + " dollars"


def pick(game, used, slot):
    """The three rounds: {r1, a1, r2, a2, r3 ...}. Every fact is checked against TCGplayer's own card data."""
    rng, seen3 = random.Random(slot + game), {u.get("r3") for u in used}
    r3 = next((r for r in bank.R3[game] if r[0] not in seen3), None)
    if not r3:
        raise SystemExit("the quiz bank is empty: add zooms to weekly/quiz/bank.py")
    n3 = bank.NAMES[r3[0]]
    old1, old2 = {tuple(sorted(u.get("r1", []))) for u in used}, {tuple(sorted(u.get("r2", []))) for u in used}
    late = {bank.NAMES.get(i) for u in used[-2:] for i in u.get("r1", []) + u.get("r2", [])}  # cards of the last two weeks come later
    q = dict(r3=r3)
    best = None
    for _ in range(4000):  # round 1: the odd one out
        if game == "ygo":
            home, other = rng.sample(list(bank.SETS), 2)
            three, odd = rng.sample(list(bank.YGO[home]), 3), rng.choice(list(bank.YGO[other]))
            c = None
        else:
            c = rng.choice(bank.CREWS)
            three, odd = rng.sample(c["cards"], 3), rng.choice(c["odd"])
        names = [bank.NAMES[i] for i in three + [odd]]
        if tuple(sorted(three + [odd])) in old1 or n3 in names or len(set(names)) < 4:
            continue
        score = sum(n in late for n in names) + 2 * any(u.get("crew") == (c or {}).get("sub") for u in used[-1:] if c)
        if best is None or score < best[0]:
            best = (score, three, odd, (home, other) if game == "ygo" else c)
        if score == 0:
            break
    if not best:
        raise SystemExit("no new round 1 left")
    _, three, odd, src = best
    four = three + [odd]
    rng.shuffle(four)
    q.update(r1=four, a1=odd)
    if game == "ygo":
        home, other = src
        h, o = table(game, home), table(game, other)
        assert all(i in h for i in three) and odd in o and not any(bank.NAMES[odd].lower() == re.sub(r"\s*\(.*?\)", "", p["name"]).lower() for p in h.values())
        q.update(q1=["ONE CARD IS FROM", "ANOTHER SET"], t1="FROM " + bank.SETS[other][0], o1=bank.SETS[home][0], home=bank.SETS[home][1], other=bank.SETS[other][1])
        pool = [i for s in bank.YGO.values() for i in s]
        where = {i: s for s, v in bank.YGO.items() for i in v}
        note = "25th Anniversary prints"
    else:
        t = table(game, bank.RD)
        assert all(src["sub"] in t[i].get("Subtypes", "") for i in three) and src["sub"] not in t[odd].get("Subtypes", "") and bank.ODD_SUB[odd] in t[odd].get("Subtypes", "")
        q.update(q1=src["q"], t1=bank.ODD_LINE[odd], o1=src["o1"], ask=src["say"], who=src["who"], crew=src["sub"])
        pool, where, note = bank.OP_ALT, {}, "Romance Dawn alternate arts"
    # round 2: which one costs the most, a clear winner with today's prices
    busy, best = {n3} | {bank.NAMES[i] for i in four}, None
    pr = lambda i: table(game, where.get(i, bank.RD))[i]["price"] or 0
    for _ in range(6000):
        ids = rng.sample(pool, 4)
        names = [bank.NAMES[i] for i in ids]
        ps = sorted((pr(i) for i in ids), reverse=True)
        if len(set(names)) < 4 or n3 in names or tuple(sorted(ids)) in old2 or ps[3] < (2 if game == "ygo" else 5) or ps[0] < 1.3 * ps[1] or round(ps[0]) == round(ps[1]):
            continue
        score = sum(n in busy for n in names) * 3 + sum(n in late for n in names)
        if best is None or score < best[0]:
            best = (score, ids)
        if score == 0:
            break
    if not best:
        raise SystemExit("no new round 2 with a clear winner")
    q.update(r2=best[1], a2=max(best[1], key=pr), note2=note, where={str(i): where.get(i, bank.RD) for i in best[1]})
    return q


def first(game):
    """Dec 26, 2026: exactly the pair the owner approved. Only the prices (and the price line) are that day's."""
    if game == "ygo":
        return dict(r1=[486054, 486240, 486055, 486144], a1=486240, r2=[486118, 486304, 486197, 486196], r3=(486310, bank.MRD, "claw", .25, .545, 5.6),
                    q1=["ONE CARD IS FROM", "ANOTHER SET"], t1="FROM METAL RAIDERS", o1="LEGEND OF BLUE EYES WHITE DRAGON", note2="25th Anniversary prints",
                    zoom=[[.25, .545, 5.6], [.36, .46, 2.7], [.50, .40, 1.75]], where={"486118": bank.LOB, "486304": bank.MRD, "486197": bank.LOB, "486196": bank.LOB},
                    say=dict(hook="This claw belongs to a famous card. Hold that thought, two rounds come first.", q1="Round one. Three of these came out in the same set. One didn't.",
                             a1="Summoned Skull. He showed up in Metal Raiders. The other three are Legend of Blue Eyes.",
                             q2="Round two. Four classics, all twenty-fifth anniversary prints. Pick the most expensive.",
                             q3="Round three! Back to that claw. Name the card.", a3="It's Kuriboh! Three for three means you really know your cards."))
    bank.NAMES.update({454602: "Donquixote Doflamingo"})
    return dict(r1=[454608, 454588, 454664, 454602], a1=454664, r2=[454623, 454669, 454552, 454513], r3=(454529, bank.RD, "eyebrow", .638, .243, 7),
                q1=["ONE OF THEM IS", "NOT A WARLORD"], t1="ONE OF THE FOUR EMPERORS", o1="THE SEVEN WARLORDS OF THE SEA", note2="Romance Dawn alternate arts", who="the Warlords",
                zoom=[[.638, .243, 7.0], [.62, .25, 3.4], [.50, .27, 1.75]], where={str(i): bank.RD for i in (454623, 454669, 454552, 454513)},
                say=dict(hook="You can name this pirate from one eyebrow. But first, two rounds to warm up.", q1="Round one. Three of these pirates are Warlords. One isn't.",
                         a1="Shanks. He's one of the Four Emperors. Hancock, Crocodile and Doflamingo are the Warlords.",
                         q2="Round two. Four alternate arts, all from Romance Dawn. Pick the most expensive.",
                         q3="Round three. Back to that eyebrow. Name the pirate.", a3="Sanji. Three for three means you really know your cards."))


def lines(game, q, n, price):
    """What the voice says. n = how many quizzes of this game came before: the wording turns with it (never the same opening twice in a row)."""
    N, hint, t = bank.NAMES, q["r3"][2], G[game]["thing"]
    of = lambda L, k=0: L[(n + k) % len(L)]
    one = "This row of teeth" if hint == "row of teeth" else "This " + hint
    odd = N[q["a1"]]
    rest = sorted((price[i] for i in q["r2"] if i != q["a2"]), reverse=True)
    top, win = price[q["a2"]], N[q["a2"]]
    tail = ("The other three together don't even reach half of that." if top > 2 * sum(rest) else "That beats the other three put together." if top > 1.03 * sum(rest)
            else "The next one sits at %s." % dollars(rest[0]))
    s = dict(q.get("say") or {})
    if not s:
        s["hook"] = of(["%s belongs to a card you've seen a hundred times. It comes back in round three." % one, "Remember this %s. Its card shows up after two quick rounds." % hint,
                        "One %s, one famous name. First, two rounds to get you warm." % hint, "%s gives the whole card away, if you grew up with it. Two rounds first." % one,
                        "Most people walk right past this %s. Keep it in mind, round three needs it." % hint])
        if game == "ygo":
            s["q1"] = of(["Round one. Three of these came out in the same set. One didn't.", "Round one. Same set, same set, same set, and one stranger.",
                          "Round one. One of these four arrived in a different set."], 1)
            s["a1"] = of(["%s. That one is from %s. The other three are %s.", "It's %s, from %s. The rest all came in %s.", "%s! That's %s. Everything else here is %s."]) % (odd, q["other"], q["home"])
            s["q2"] = of(["Round two. Four classics, all twenty-fifth anniversary prints. Pick the most expensive.", "Round two. Same print run, four very different prices. Find the highest.",
                          "Round two is about money. One of these four costs more than the rest."], 2)
        else:
            s["q1"] = "Round one. " + q["ask"]
            s["a1"] = of(["%s. Never one of %s.", "It's %s. The other three are %s.", "%s! Everyone else here is with %s."]) % (odd, q["who"])
            s["q2"] = of(["Round two. Four alternate arts, all from Romance Dawn. Pick the most expensive.", "Round two. Four Romance Dawn alternate arts, one big price. Find it.",
                          "Round two is about money. One of these alternate arts leaves the others behind."], 2)
        s["q3"] = of(["Round three. Back to that %s. Name the %s.", "Last round. The %s is back. Name the %s.", "Round three. Here's that %s again. Name the %s."], 1) % (hint, t)
        s["a3"] = of(["It's %s! Three for three means you really know your cards.", "%s! Anyone who got all three has been at this for a while.", "%s. A perfect score is harder than it looks.",
                      "That's %s! Two out of three is still a good day."]) % N[q["r3"][0]]
    s["a2"] = "%s, at %s%s. %s" % (win, "around " if top >= 100 else "", dollars(top), tail)
    return [(k, s[k]) for k in ("hook", "q1", "a1", "q2", "a2", "q3", "a3")]


def texts(game, q, n, price):
    """Every platform's own text, written for viewers: no question, no call to action, no answer given away."""
    g, hint, N = G[game], q["r3"][2], bank.NAMES
    of = lambda L, k=0: L[(n + k) % len(L)]
    H, names, name = hint.capitalize(), ", ".join(N[i] for i in q["r2"]), g["name"]
    top = "$%d" % round(price[q["a2"]])
    line3 = "the face behind the eyebrow" if hint == "eyebrow" else "the card behind the " + hint
    line1 = "the card from another set" if game == "ygo" else "the one who was never one of " + q["who"]
    if hint in ("claw", "eyebrow") and q.get("say"):  # the approved captions; the price is that day's
        ig = ("One claw is all you get. Three rounds of classic Yu-Gi-Oh! with a price round in the middle." if game == "ygo"
              else "One eyebrow. That's the whole clue. Three rounds of One Piece cards, from the Warlords to a %s alternate art." % top)
        line1 = "the card from another set" if game == "ygo" else "the pirate who was never a Warlord"
        th = "You know the card. The claw is just being difficult. Three rounds of classic Yu-Gi-Oh!, easiest one first." if game == "ygo" else "If that eyebrow already gave it away, the first two rounds should be easy."
        x = names + ". Four classics, and only one of them wins the price round." if game == "ygo" else names + ": four Romance Dawn alternate arts, and one price that leaves the rest behind."
        tt = "Three rounds against the clock and one very familiar claw at the end." if game == "ygo" else "Some pirates only need one eyebrow. Three rounds of One Piece cards, all against the clock."
        yt = "Name This %s Card From One %s" % (name, H)
    else:
        era = "classic Yu-Gi-Oh!" if game == "ygo" else "Romance Dawn"
        ig = of(["That %s has been on tables since day one. Three rounds of %s, and it closes the show." % (hint, era), "%s first, name last. In between: a set of four and a %s surprise." % (H, top),
                 "Somewhere in your binder, this %s is looking back at you. Three rounds of %s." % (hint, era), "Five seconds, one %s, no second look. %s cards against the clock." % (hint, name),
                 "A %s is a lot to go on, or nothing at all. Three rounds of %s with a price round in the middle." % (hint, era), "The %s is the easy part. Round two is where the money hides." % hint,
                 "Three rounds, twelve seconds of thinking time, one stubborn %s." % hint])
        th = of(["Day one players get this %s in half a second. Everyone else gets round one." % hint, "The price round is meaner than it looks, and the %s is no help." % hint,
                 "Two warm-up rounds, then the %s comes back." % hint, "This %s lives rent free in the head of every %s fan." % (hint, name), "Perfect scores on this one are rare. Blame the %s." % hint,
                 "Round one is a gift. The %s is not." % hint])
        x = of(["%s. One of them runs away with the price round.", "%s, side by side. One price tag here is not like the others.", "Four cards, one clear winner on price: %s.",
                "%s. All in the same round, nowhere near the same price."], 1) % names
        tt = of(["The %s at the start is the last answer. Three rounds against the clock." % hint, "A %s, four price tags and a very short timer." % hint, "Round three separates the collectors from the tourists. All it shows is a %s." % hint,
                 "POV: you recognise a %s before the timer even starts." % hint, "Three rounds of %s and the %s waits for you at the end." % (era, hint)], 2)
        yt = of(["Name This %s Card From One %s", "Only Real %s Fans Know This %s", "3 Rounds of %s Cards, 1 Impossible %s", "This %s Card in One %s: 5 Seconds"]) % (name, H.title())
    a_tag = g["tags"].split()
    out = dict(ig="%s\n\nRound 1: %s\nRound 2: the most expensive %s of four\nRound 3: %s\n\n%s" % (ig, line1, "classic" if game == "ygo" else "Romance Dawn alternate art", line3, g["tags"]),
               th="%s %s" % (th, a_tag[0]), x="%s %s" % (x, "#YuGiOh #TCG" if game == "ygo" else "#OnePieceTCG #OPTCG"), tt="%s\n\n%s" % (tt, g["tags"]), title=yt, yt="%s %s #shorts" % (yt, a_tag[0]))
    fix = lambda s: re.sub(r"\b([Aa]) (?=(eye|ear|arrow|emblem|earring)\b)", r"\1n ", s)
    fix2 = lambda s: re.sub(r"\ba (?=\$(8|11|18|8\d|8\d\d)\b)", "an ", s).replace("!.", "!")
    return {k: fix2(fix(v)) for k, v in out.items()}


def text_bad(t):
    bad = text_problems(t["title"], t["ig"])
    for k, m, tags in (("th", 500, 1), ("x", 280, 2), ("tt", 2200, 5), ("ig", 2200, 5), ("yt", 100, 3)):
        if len(t[k]) > m or t[k].count("#") > tags or "?" in t[k]:
            bad.append(k + " text")
    return bad


def spoken(t):
    for a, b in SAY.items():
        t = t.replace(a, b)
    return t


def say_line(voice, text, names, speeds=(1.06, 1.03, 1.1, 1.0, .97)):
    """One line, heard back by whisper; every name in it must be understood. Returns (sound 24 kHz, names not heard)."""
    import numpy as np, soundfile as sf, voices
    best = None
    for sp in speeds:
        a = voices.speak(spoken(text), voice, sp)
        nz = np.where(np.abs(a) > .01)[0]
        a = a[max(0, nz[0] - 480):nz[-1] + 2400].copy()
        with tempfile.NamedTemporaryFile(suffix=".wav") as f:
            sf.write(f.name, np.concatenate([a, np.zeros(12000, a.dtype)]), 24000, format="WAV")
            heard = whisper(f.name)
        miss = [n for n in names if not name_heard(n, heard, [spoken(n)] + [x for k, v in ALIAS.items() if k in n for x in v])]
        if best is None or len(miss) < len(best[1]):
            best = (a, miss, heard)
        if not miss:
            break
    a, miss, heard = best
    a[:120] *= np.linspace(0, 1, 120); a[-1200:] *= np.linspace(1, 0, 1200)
    return a / np.abs(a).max() * .85, miss, heard


def mix(say, sounds):
    """The approved timing and sound: lines, ticks, chime, own sound effects, no music. Returns (moments, stereo wav data)."""
    import base64, numpy as np
    SR = 48000
    rs = lambda a, sr: np.interp(np.arange(int(len(a) * SR / sr)) / SR, np.arange(len(a)) / sr, a)
    fx = {k: rs(np.frombuffer(base64.b64decode(v["pcm16"]), "<i2") / 32767, v["sr"]) for k, v in json.load(open(HERE + "/sfx.json")).items()}
    V = {k: rs(sounds[k], 24000) for k, _ in say}
    x = np.arange(int(.07 * SR)) / SR
    tick = np.sin(2 * np.pi * 1900 * x) * np.exp(-x * 90) + .5 * np.sin(2 * np.pi * 950 * x) * np.exp(-x * 60)
    x = np.arange(int(1.3 * SR)) / SR
    chime = sum(a * np.sin(2 * np.pi * f * x) * np.exp(-x * d) for f, a, d in ((784, 1, 4), (1175, .7, 4.5), (1568, .5, 5), (2349, .25, 7)))
    T, ev = {}, [(0, fx["boom"], .22)]
    t = .05

    def talk(k, gap):
        nonlocal t
        T[k] = round(t, 3); ev.append((t, V[k], 1.0)); t += len(V[k]) / SR + gap
    talk("hook", .1)
    for r, n in ((1, 4), (2, 4), (3, 5)):
        T[f"s{r}"] = round(t, 3); ev.append((t, fx["whip"], .22)); t += .25; talk(f"q{r}", .05)
        if r < 3:
            ev.extend((T[f"s{r}"] + .3 + j * .12, fx["pop"], .14) for j in range(4))
        T[f"c{r}"] = round(t, 3); T[f"n{r}"] = n
        ev.extend((t + j, tick, .22 + .05 * j) for j in range(n))
        t += n; T[f"r{r}"] = round(t, 3); ev.extend([(t, fx["boom"], .3), (t, chime, .12)]); t += .18; talk(f"a{r}", .45 if r < 3 else .5)
    T["end"] = round(t, 3)
    m = np.zeros(int(t * SR) + 1)
    for at, a, v in ev:
        a = a / (np.abs(a).max() + 1e-9) * v if v < 1 else a
        i = int(at * SR); a = a[:len(m) - i]; m[i:i + len(a)] += a
    m += np.random.default_rng(1).normal(0, 10 ** (-66 / 20), len(m)); m /= max(1, np.abs(m).max() / .95)
    return T, np.stack([m, m], 1)


def prepare(game, slot, used, prices_day):
    """Rounds, prices, lines and texts for one Saturday. No picture, no sound yet."""
    n = len(used)
    q = first(game) if slot == FIRST else pick(game, used, slot)
    group = {i: g for g, s in bank.YGO.items() for i in s} if game == "ygo" else {}
    ids = q["r1"] + q["r2"] + [q["r3"][0]]
    group[q["r3"][0]] = q["r3"][1]
    cards = {i: table(game, group.get(i, bank.RD))[i] for i in ids}
    price = {i: cards[i]["price"] for i in q["r2"]}
    order = sorted(price.values(), reverse=True)
    if None in order or order[0] < 1.1 * order[1]:
        raise SystemExit("round 2 has no clear winner today: %s" % price)
    q["a2"] = max(price, key=price.get)
    for i in ids:  # the name we show is the card's own
        real = re.sub(r"\s*\(.*?\)", "", cards[i]["name"]).replace('"', "")
        a, b = (re.sub(r"[^a-z0-9]", "", s.lower()) for s in (bank.NAMES[i], real))
        assert b.startswith(a) or a == b, (i, bank.NAMES[i], real)
    return q, ids, cards, price, lines(game, q, n, price), texts(game, q, n, price)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot"); ap.add_argument("--game", choices=list(G)); ap.add_argument("--used"); ap.add_argument("--plan", type=int); ap.add_argument("--names", action="store_true")
    a = ap.parse_args()
    if a.plan:
        for game in [a.game] if a.game else list(G):
            used = []
            for k in range(a.plan):
                slot = (dt.date.fromisoformat(FIRST) + dt.timedelta(days=7 * k)).isoformat()
                q, ids, cards, price, say, t = prepare(game, slot, used, stamp())
                bad = text_bad(t)
                print("\n==", slot, game, "| r1", [bank.NAMES[i] for i in q["r1"]], "odd:", bank.NAMES[q["a1"]], "| r2", {bank.NAMES[i]: price[i] for i in q["r2"]}, "| r3", bank.NAMES[q["r3"][0]], "BAD " + str(bad) if bad else "")
                print("  ", " / ".join(s for _, s in say)); print("  ", {k: v.split("\n")[0] for k, v in t.items()})
                used.append(dict(r1=q["r1"], r2=q["r2"], r3=q["r3"][0], crew=q.get("crew")))
        return
    if a.names:
        for game in [a.game] if a.game else list(G):
            ids = {i for s in bank.YGO.values() for i in s} | {r[0] for r in bank.R3["ygo"]} if game == "ygo" else set(bank.OP_NAMES)
            for n in sorted({bank.NAMES[i] for i in ids}):
                _, miss, heard = say_line(G[game]["voice"], "It's %s! Three for three." % n, [n])
                print("MISS" if miss else "ok", game, n, "|", heard, flush=True)
        return
    out, game = HERE + "/out", a.game
    os.makedirs(out, exist_ok=True); os.makedirs(HERE + "/public/cards", exist_ok=True)
    used = json.load(open(a.used)) if a.used else []
    day = stamp()
    if day < (dt.date.fromisoformat(a.slot) - dt.timedelta(days=1)).isoformat() and os.environ.get("DRY_RUN") != "1":
        raise SystemExit("the prices are too old (last ones: %s)" % day)
    q, ids, cards, price, say, t = prepare(game, a.slot, used, day)
    bad = text_bad(t)
    if bad:
        raise SystemExit("texts: " + ", ".join(bad))
    # exact pictures by TCGplayer product number, sharpened
    from PIL import Image
    import card3d
    rels = []
    for i in ids:
        f = f"{HERE}/public/cards/{i}.jpg"
        open(f, "wb").write(get(f"https://tcgplayer-cdn.tcgplayer.com/product/{i}_in_1000x1000.jpg", raw=True, headers={"User-Agent": "Mozilla/5.0"}))
        with Image.open(f) as im:
            assert im.width >= 500 and 1.3 < im.height / im.width < 1.5, "picture of %s is wrong" % bank.NAMES[i]
        rels.append(f"cards/{i}.jpg")
    card3d.upscale_files(HERE + "/public", rels, timeout=20 * 60)
    small = [i for i in ids if Image.open(f"{HERE}/public/cards/{i}.jpg").height < 1500]
    voice, sounds, wrong = G[game]["voice"], {}, []
    for k, text in say:
        want = sorted({n for n in (bank.NAMES[i] for i in ids) if n in text})
        sounds[k], miss, heard = say_line(voice, text, want)
        wrong += miss
        print(k, "MISSED " + str(miss) if miss else "ok", "|", heard, flush=True)
    import soundfile as sf
    T, m = mix(say, sounds)
    sf.write(out + "/mix.wav", m, 48000, subtype="PCM_24")
    i3, _, hint, cx, cy, k3 = q["r3"]
    C = {}
    for i in ids:
        with Image.open(f"{HERE}/public/cards/{i}.jpg") as im:
            C[i] = dict(name=bank.NAMES[i], price=cards[i]["price"], ar=round(im.height / im.width, 4))
    d = dt.date.fromisoformat(day)
    ep = dict(r1=q["r1"], a1=q["a1"], r2=q["r2"], a2=q["a2"], r3=i3, q1=q["q1"], q2=["WHICH ONE COSTS", "THE MOST"], q3=["NAME", "THIS CARD"], t1=q["t1"], o1=q["o1"], note2=q["note2"],
              zoom=q.get("zoom") or [[cx, cy, k3], [round(cx * .56 + .22, 3), round(cy * .56 + .18, 3), 2.7], [.5, .4, 1.75]], accent=G[game]["accent"], game=G[game]["screen"],
              cards=C, T=T, total=int(T["end"] * 30), day=f"{d:%b} {d.day}, {d.year}")
    json.dump(ep, open(out + "/episode.json", "w"), indent=1)
    subprocess.run(["node", "render.mjs", "out/episode.json", "out/mix.wav", "out/quiz.mp4"], cwd=HERE, check=True)
    spec, bad = master_problems(out + "/quiz.mp4", 60)
    recall = script_recall(" ".join(spoken(s) for _, s in say), transcribe_windows(out + "/quiz.mp4"))
    print(spec, "| words heard in the finished video: %.2f" % recall, "| prices", day, price)
    if bad:
        raise SystemExit("video: " + ", ".join(bad))
    hold = (["name not heard right: " + ", ".join(wrong)] if wrong else []) + (["voice not clear"] if recall < .55 else []) + (["cards not sharpened"] if small else [])
    json.dump(dict(title=t["title"], texts=t, voice=voice, hold=hold, prices=day, quiz=dict(at=a.slot, r1=q["r1"], r2=q["r2"], r3=i3, crew=q.get("crew"))), open(out + "/info.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
