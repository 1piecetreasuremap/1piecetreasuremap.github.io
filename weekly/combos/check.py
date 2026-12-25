"""Checks a combo script (scripts/<friday>-<game>.json) against the real card texts before a video is made from it.
  python3 weekly/combos/check.py weekly/combos/scripts/2027-01-01-ygo.json     -> "OK" or the list of what is wrong (exit 1)
wrong = the video is not made. doubt = the video is made but waits for the owner's thumbs up. No Claude in here: plain rules only.
It can't prove that a combo is good, but it catches: a card that does not exist, a quote that is not on the card, a card that comes from nowhere,
two monsters in one zone, a Synchro / Xyz / Link / Fusion that does not add up, forbidden cards, DON!! that don't add up, texts that break a rule, a deck shown lately."""
import datetime as dt, html, json, os, re, sys, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); WEEKLY = os.path.dirname(HERE)
sys.path[:0] = [HERE, WEEKLY]
from common import BANNED, get  # noqa: E402

UAH = {"User-Agent": "Mozilla/5.0"}
YZ = {"hand", "ex", "ex2", "gy", "ban", "extra", "mat", "field", "p1", "p2"} | {k + str(i) for k in "ms" for i in range(1, 6)} | {"mat:%s" % z for z in ("m1", "m2", "m3", "m4", "m5", "ex", "ex2")}
OZ = {"hand", "L", "rev", "trash", "deck"} | {"c%d" % i for i in range(1, 6)}
YH = {"summon", "synchro", "link", "xyz", "fusion", "ritual", "search", "place", "pend", "banish", None, ""}
OH = {"summon", "search", "place", None, ""}
FX = {"glow", "zone", "warn", "chain", "boom", "draw", "don", "reset"}
WEEKS_APART = 8      # the same deck never comes back sooner
norm = lambda s: re.sub(r"[^a-z0-9:]", "", s.lower()).strip(":")
flat = lambda s: re.sub(r"[^a-z0-9]+", " ", html.unescape(s).lower().replace("★", " ")).strip()


def ygo_cards(names):
    """Real cards by exact name: text, level, type and picture number (YGOPRODeck, the same source as the pictures)."""
    out, names = {}, list(dict.fromkeys(names))
    for k in range(0, len(names), 20):
        try:
            data = get("https://db.ygoprodeck.com/api/v7/cardinfo.php?misc=yes&name=" + urllib.parse.quote("|".join(names[k:k + 20])), headers=UAH, tries=2)["data"]
        except Exception:      # one unknown name refuses the whole list: ask one by one
            data = []
            for n in names[k:k + 20]:
                try:
                    data += get("https://db.ygoprodeck.com/api/v7/cardinfo.php?misc=yes&name=" + urllib.parse.quote(n), headers=UAH, tries=1)["data"]
                except Exception:
                    pass
        for c in data:
            out[c["name"]] = dict(text=c["desc"], level=c.get("level") or 0, link=c.get("linkval") or 0, type=c["type"], img=c["card_images"][0]["id"],
                                  ban=(c.get("banlist_info") or {}).get("ban_tcg", ""), tcg=any("tcg_date" in m for m in c.get("misc_info", [])))
    return out


def op_cards(ids):
    """Real cards by number from Bandai's own English card list: name, cost, power, text."""
    out = {}
    for i in dict.fromkeys(ids):
        try:
            h = get("https://en.onepiece-cardgame.com/cardlist/?freewords=" + urllib.parse.quote(i), raw=True, headers=UAH).decode("utf-8", "ignore")
        except Exception:
            continue
        m = re.search(r'<dl class="modalCol" id="%s">(.*?)</dl>' % re.escape(i), h, re.S)
        if not m:
            continue
        b = m.group(1)
        g = lambda c: re.sub(r"<[^>]+>", " ", (re.search(r'<div class="%s"><h3>.*?</h3>(.*?)</div>' % c, b, re.S) or [0, ""])[1])
        kind = re.findall(r"<span>(.*?)</span>", b)[2]
        num = lambda s: int(re.sub(r"\D", "", s) or 0)
        out[i] = dict(name=html.unescape(re.search(r'class="cardName">(.*?)</div>', b)[1]).strip(), kind=kind, cost=num(g("cost")), power=num(g("power")), type=html.unescape(g("feature")).strip(),
                      text=html.unescape(" ".join((g("text"), g("trigger")))).strip(), ban="")
    try:
        ban = json.load(open(os.path.join(WEEKLY, "..", "deck", "cards.json"), encoding="utf-8"))[0]["rules"]["ban"]
        for i in ban:
            if i in out:
                out[i]["ban"] = "Forbidden"
    except Exception:
        pass
    return out


def real_cards(d):
    """{short key: real card} for every card of the script (a copy points at its original)."""
    C, base = d["cards"], {}
    if d["game"] == "ygo":
        t = ygo_cards([c["name"] for c in C.values() if "copy_of" not in c])
        base = {k: t[c["name"]] for k, c in C.items() if "copy_of" not in c and c["name"] in t}
    else:
        t = op_cards([c["id"] for c in C.values() if "copy_of" not in c])
        base = {k: t[c["id"]] for k, c in C.items() if "copy_of" not in c and c["id"] in t}
    return dict(base, **{k: base[c["copy_of"]] for k, c in C.items() if c.get("copy_of") in base})


back = lambda c: bool(re.match(r"[BD]\d", c))


def play(d, ver, real, wrong, doubt):
    """Plays the moves of one video like the picture does and looks for things that can't be."""
    y, V, where, turn_n, Z, H = d["game"] == "ygo", d[ver], {}, 0, YZ if d["game"] == "ygo" else OZ, YH if d["game"] == "ygo" else OH
    normal = 0
    for n, l in enumerate(V["lines"]):
        at, words, left, came = "%s line %d (%s)" % (ver, n + 1, l["text"][:44]), [norm(x) for x in l["text"].split()], [], []
        for k in ("s", "text", "view"):
            if not l.get(k):
                wrong.append(at + ": no " + k)
        if l["s"] not in V["sections"]:
            wrong.append(at + ": section not in sections")
        used = [l["spot"]] if l.get("spot") else []
        if l["view"].split(":")[0] in ("fan", "recap"):
            used += re.split(r"[|,]", l["view"].split(":")[1])
        elif l["view"] not in ("duel", "board", "solo", "results"):
            wrong.append(at + ": unknown view")
        if l["view"] == "solo" and not l.get("spot"):
            wrong.append(at + ": solo needs a card")
        for m in l.get("moves", []):
            t, a = m[0], m[1]
            if isinstance(t, str) and not any(w.startswith(norm(t)) for w in words):
                wrong.append(at + ": the word %r is not in the line" % t)
            if a in FX:
                if a in ("glow", "chain") and m[-1]:
                    used.append(m[-1])
                if a == "reset":
                    where = {} if y else dict({c: "hand" for c in m[2]}, LDR="L"); used += [] if y else [c for c in m[2] if not back(c)]
                if a == "don" and m[3] > m[2]:
                    wrong.append(at + ": more DON!! used than you have")
                if a == "zone" and m[2] not in Z:
                    wrong.append(at + ": unknown zone " + str(m[2]))
                continue
            z, how = m[2], m[3] if len(m) > 3 else None
            if z not in Z or how not in H:
                wrong.append(at + ": unknown move %s" % m); continue
            if not back(a):
                used.append(a)
            c, was = real.get(a), where.get(a)
            if not y and how == "summon" and was not in (None, "hand"):
                doubt.append(at + ": %s is played from %s" % (a, was))
            if y and c and ver == "long":
                extra = any(k in c["type"] for k in ("Synchro", "XYZ", "Link", "Fusion"))
                if extra and not l.get("rule") and z in ("ex", "ex2", "m1", "m2", "m3", "m4", "m5") and was in (None, "extra") and how not in ("synchro", "xyz", "link", "fusion"):
                    doubt.append(at + ": %s comes from the Extra Deck in an unusual way" % a)
                if how in ("synchro", "xyz", "link", "fusion"):
                    came.append((a, how))
            if y and was in ("m1", "m2", "m3", "m4", "m5", "ex", "ex2", "hand") and z in ("gy", "ban", "extra") or z.startswith("mat"):
                left.append((a, was))
            where[a] = "mat" if z.startswith("mat") else z
        for a, how in came:      # materials used in the same line must add up
            R = [real[x] for x, _ in left if x in real]
            c = real[a]
            if how == "synchro" and (sum(x["level"] for x in R) != c["level"] or not any("Tuner" in x["type"] for x in R)) and not l.get("rule"):
                doubt.append(at + ": Synchro levels of %s don't add up to %d with a Tuner" % ([x for x, _ in left], c["level"]))
            if how == "xyz" and (len(R) < 2 or any(x["level"] != c["level"] for x in R)) and not l.get("rule"):
                doubt.append(at + ": the materials of %s are not Level %d" % (a, c["level"]))
            if how == "link" and not (len(R) <= c["link"] <= sum(max(1, x["link"]) for x in R)) and not l.get("rule"):
                doubt.append(at + ": Link-%d %s can't be made with %s" % (c["link"], a, [x for x, _ in left]))
            if how == "fusion" and len(R) < 2 and not l.get("rule"):
                doubt.append(at + ": %s has fewer than 2 Fusion Materials" % a)
        normal += y and bool(re.search(r"\bNormal Summon", l["text"])) and ver == "long" and l["s"] not in ("opp",)
        seat = {}
        for c, z in where.items():
            if re.fullmatch(r"[msc]\d|ex2?|L|field|p\d", z):
                z = {"p1": "s1", "p2": "s5"}.get(z, z)
                if z in seat:
                    wrong.append(at + ": %s and %s are in the same zone (%s)" % (seat[z], c, z))
                seat[z] = c
        for c in used:
            if not back(c) and c not in d["cards"]:
                wrong.append(at + ": card key %s is not in cards" % c)
        for p in l.get("proof", []):
            c = real.get(p["card"])
            if c and flat(p["quote"]) not in flat(c["text"]):
                wrong.append(at + ": this is not written on %s: \"%s\"" % (d["cards"][p["card"]].get("name", p["card"]), p["quote"][:90]))
        real_moves = [m for m in l.get("moves", []) if m[1] not in FX]
        if d.get("made_by") != "hand" and ver == "long" and l["view"] == "duel" and real_moves and not l.get("proof") and not l.get("rule"):
            wrong.append(at + ": cards move but no proof (card + exact quote) and no rule is given")
    if normal > 1:
        doubt.append("%s: %d lines say Normal Summon (one a turn)" % (ver, normal))


def texts(d, wrong, doubt, old):
    T = d["texts"]
    for ver in ("long", "short"):
        t = T.get(ver) or {}
        need = ("title", "ig", "th", "x", "tt") + (("yt_title", "yt_desc", "yt_tags", "chapters") if ver == "long" else ())
        for k in need:
            if not t.get(k):
                wrong.append("texts %s: no %s" % (ver, k))
        x_len = sum(2 if ord(ch) > 0x2000 else 1 for ch in t.get("x", ""))
        for k, m, tags, n in (("ig", 2200, 5, 0), ("th", 500, 1, 0), ("x", 280, 2, x_len), ("tt", 2200, 5, 0), ("title", 100, 0, 0), ("yt_title", 100, 3, 0), ("yt_desc", 4600, 5, 0)):
            s = t.get(k) or ""
            if (n or len(s)) > m or len(re.findall(r"#\w", s)) > tags:
                wrong.append("texts %s: %s is too long or has too many hashtags" % (ver, k))
            if re.search(BANNED, s, re.I) or re.search(r"meta decks|https?://|@\w|\bsource", s, re.I):
                wrong.append("texts %s: %s has a question, a call to action, a link, a source or our own series name" % (ver, k))
            if s and k not in ("yt_desc",) and s.split("\n")[0].strip().lower() in old:
                wrong.append("texts %s: the first line of %s was used before" % (ver, k))
        first = [t.get(k, "").split("\n")[0].strip().lower() for k in ("ig", "th", "x", "tt")]
        if len(set(first)) < 4:
            wrong.append("texts %s: two platforms start with the same line" % ver)
    L = T.get("long") or {}
    if "{chapters}" not in (L.get("yt_desc") or ""):
        wrong.append("texts long: yt_desc needs {chapters}")
    for s in d["long"]["sections"]:
        if s not in (L.get("chapters") or {}):
            wrong.append("texts long: no chapter name for section " + s)


def check(d, friday=None, used=(), old=(), real=None):
    """Returns (wrong, doubt, real cards)."""
    wrong, doubt = [], []
    for k in ("game", "deck", "date", "cards", "long", "short", "results", "thumb", "texts", "names"):
        if not d.get(k):
            return ["no " + k], [], {}
    real = real or real_cards(d)
    for k, c in d["cards"].items():
        if k not in real:
            wrong.append("card %s (%s) was not found by its exact name or number" % (k, c.get("name") or c.get("copy_of")))
            continue
        if d["game"] == "op" and "copy_of" not in c and flat(c["name"]) != flat(real[k]["name"]):
            wrong.append("%s is %s, not %s" % (c["id"], real[k]["name"], c["name"]))
        if "orbidden" in real[k]["ban"] or real[k]["ban"] == "Banned":
            wrong.append("%s is forbidden" % c.get("name", k))
        if d["game"] == "ygo" and not real[k]["tcg"]:
            wrong.append("%s is not out in the TCG" % c.get("name", k))
    for ver, lo, hi in (("long", 450, 1150), ("short", 70, 200)):
        play(d, ver, real, wrong, doubt)
        n = sum(len(l["text"].split()) for l in d[ver]["lines"])
        if not lo <= n <= hi:
            wrong.append("%s: %d words, should be %d to %d" % (ver, n, lo, hi))
        said = "\n".join(l["text"] + "\n" + l.get("label", "") for l in d[ver]["lines"])
        if re.search(BANNED, said, re.I) or re.search(r"meta decks|https?://", said, re.I):
            wrong.append("%s: a question, a call to action or our own series name in the voice or labels: %s" % (ver, re.search(BANNED + "|meta decks", said, re.I)))
        for c in d[ver]["end"]:
            if c not in d["cards"]:
                wrong.append("%s end board: %s is not in cards" % (ver, c))
        if not 3 <= len(d[ver]["end"]) <= 6:
            wrong.append("%s end board: 3 to 6 cards" % ver)
    for c in d["results"]["cards"] + d["thumb"]["cards"]:
        if c not in d["cards"]:
            wrong.append("results / thumb: %s is not in cards" % c)
    if len(d["thumb"]["big"]) > 9 or max(map(len, d["thumb"]["small"])) > 10 or len(d["thumb"]["small"]) > 2:
        wrong.append("thumb: big at most 9 letters, small at most 2 lines of 10 letters")
    day = dt.date.fromisoformat(friday or d["date"])
    for u in used:
        if u["deck"].lower() == d["deck"].lower() and 0 < (day - dt.date.fromisoformat(u["date"])).days < 7 * WEEKS_APART:
            wrong.append("%s was shown on %s: pick another deck" % (d["deck"], u["date"]))
    texts(d, wrong, doubt, {o.lower() for o in old})
    if not (d.get("judge") or {}).get("ok"):
        doubt.append("the second check of the steps has not said yes" + (": " + d["judge"]["notes"] if (d.get("judge") or {}).get("notes") else ""))
    return wrong, doubt, real


def memory(game):
    """Decks and first lines used before (weekly/state.json, written by weekly/run.py when a video is queued)."""
    try:
        s = json.load(open(os.path.join(WEEKLY, "state.json"), encoding="utf-8")).get("ideas", {}).get("combo_used", {})
    except Exception:
        s = {}
    first = [dict(deck="Ars Magna Elfnote", date="2026-12-25")] if game == "ygo" else [dict(deck="Rocks.D.Xebec", date="2026-12-25")]
    return first + s.get(game, []), [x for g in s.values() for u in g for x in u.get("lines", [])]


if __name__ == "__main__":
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    used, old = memory(d["game"])
    wrong, doubt, _ = check(d, None, used, old)
    for w in wrong:
        print("WRONG:", w)
    for x in doubt:
        print("doubt:", x)
    print("NOT OK" if wrong else "OK" + (" with doubts (the owner would have to look)" if doubt else ""))
    sys.exit(1 if wrong else 0)
