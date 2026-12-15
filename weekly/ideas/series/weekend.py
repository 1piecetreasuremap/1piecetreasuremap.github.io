"""Weekend Events (One Piece + Yu-Gi-Oh!; fully automatic on GitHub, 2026-12-15): official events this weekend, the
deck to beat, and the next big event. Replaces the hand-filled facts file of weekend_events.py (kept for reference).

    python3 series/weekend.py --slot <friday> --game op|ygo [--hook 0]

Event facts are read on build day from the official pages only (nothing guessed):
  One Piece: Bandai's event list https://en.onepiece-cardgame.com/events/ (name, "Event Period", link);
  Yu-Gi-Oh!: Konami's "Upcoming Events" table https://www.yugioh-card.com/en/events/ (name, location, dates).
"This weekend" = an event whose exact dates touch Saturday or Sunday; month-long store events (Treasure Cup, store
tournaments, release events) count when their period covers the weekend. "Next big one" = the first dated event after.
Deck to beat: #1 of the newest count (One Piece: Limitless TCG online events, last 7 days, topdecks/build.py --dry;
Yu-Gi-Oh!: YGOPRODeck Tournament Meta Decks, last 2 weeks, topdecks/build_ygo.py --dry).
Writes episodes/<slot>-weekend-<game>.json, out/<slot>-weekend-<game>.txt, out/info.json.
"""
import argparse, collections, datetime as dt, html, json, os, re, subprocess, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, op, ygo, save, SFX, CREDIT_OP, CREDIT_YGO, UA

ap = argparse.ArgumentParser()
ap.add_argument("--slot", required=True)
ap.add_argument("--game", choices=["op", "ygo"], default="op")
ap.add_argument("--hook", type=int, default=0)
a = ap.parse_args()
G = a.game
slot = dt.date.fromisoformat(a.slot)
sat, sun = slot + dt.timedelta(days=(5 - slot.weekday()) % 7), slot + dt.timedelta(days=(6 - slot.weekday()) % 7)
today = dt.date.today()
TD = os.path.join(os.path.dirname(ROOT), "topdecks")
MONTHS = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
W = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
w = lambda n: W[n] if n < len(W) else str(n)
ORD = {1: "first", 2: "second", 3: "third", 5: "fifth", 8: "eighth", 9: "ninth", 12: "twelfth", 20: "twentieth", 30: "thirtieth"}
def ordw(n):
    if n in ORD: return ORD[n]
    if n < 20: return w(n) + "th"
    t = {2: "twenty", 3: "thirty"}[n // 10]
    return t + "-" + (ORD.get(n % 10) or w(n % 10) + "th")


def page(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        return r.read().decode("utf-8", "ignore")


def clean(t):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", t)).replace("​", "").split())


def parse_period(p):
    """Bandai 'Event Period' text -> (start, end, exact). Unknown formats -> None."""
    t = p.lower().replace("–", "-").replace("—", "-")
    m = re.match(r"([a-z]+) (\d{1,2})\s*-\s*(?:([a-z]+) )?(\d{1,2}),? (\d{4})", t)
    if m and m.group(1) in MONTHS:
        y = int(m.group(5)); m1 = MONTHS[m.group(1)]; m2 = MONTHS.get(m.group(3) or m.group(1), m1)
        s = dt.date(y if m2 >= m1 else y - 1, m1, int(m.group(2)))
        return s, dt.date(y, m2, int(m.group(4))), True
    m = re.match(r"([a-z]+) (\d{1,2}),? (\d{4})$", t.strip())
    if m and m.group(1) in MONTHS:
        d = dt.date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2)))
        return d, d, True
    m = re.match(r"([a-z]+) (\d{4})\s*-\s*([a-z]+) (\d{4})", t)
    if m and m.group(1) in MONTHS and m.group(3) in MONTHS:
        e = dt.date(int(m.group(4)), MONTHS[m.group(3)], 28)
        return dt.date(int(m.group(2)), MONTHS[m.group(1)], 1), e + dt.timedelta(days=4 - e.day % 4 if False else 3), False
    m = re.match(r"([a-z]+) (\d{4}) onwards", t)
    if m and m.group(1) in MONTHS:
        s = dt.date(int(m.group(2)), MONTHS[m.group(1)], 1)
        nxt = (s.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        return s, nxt - dt.timedelta(days=1), False      # "December 2026 onwards" = that month's event
    return None


events = []          # {name, start, end, exact, where, url, kind}
if G == "op":
    URL = "https://en.onepiece-cardgame.com/events/"
    s = page(URL)
    for href, body in re.findall(r'<a href="([^"]+)" class="linkCard"[^>]*>(.*?)</a>', s, re.S):
        name = clean((re.search(r"<h4>(.*?)</h4>", body, re.S) or [None, ""])[1])
        per = clean((re.search(r'linkCardDate">(.*?)</p>', body, re.S) or [None, ""])[1]).replace("Event Period:", "").strip()
        kinds = re.findall(r'class="type">(.*?)<', body)
        p = parse_period(per)
        if not name or not p or "Side Event" in name:
            continue
        store = bool(re.search(r"Treasure Cup|Store|Release Event|Pirates Party", name, re.I)) or "store-tournament" in href
        p = (p[0], p[1], p[2] and (p[1] - p[0]).days <= 7)   # a 3-month store season is not a weekend event
        if not p[2] and not store:
            continue                         # season-long series (Regionals season, Championship): not "this weekend"
        events.append({"name": re.sub(r"\s+", " ", name), "start": p[0], "end": p[1], "exact": p[2], "where": "Local stores" if store else "",
                       "url": href if href.startswith("http") else "https://en.onepiece-cardgame.com" + href, "period": per})
else:
    URL = "https://www.yugioh-card.com/en/events/"
    s = page(URL)
    i = s.find("Upcoming Events")
    for href, body in re.findall(r'<a href="([^"]+)">(.*?)</a>', s[i:s.find("Organized Play Links", i) if s.find("Organized Play Links", i) > 0 else None], re.S):
        cells = [clean(c) for c in re.findall(r"<p[^>]*>(.*?)</p>", body, re.S)]
        if len(cells) < 3:
            continue
        m = re.findall(r"(\d{2})/(\d{2})/(\d{4})", cells[2])
        if not m:
            continue
        ds = [dt.date(int(y), int(mo), int(d)) for mo, d, y in m]
        if "Charity" in cells[0] or "Remote Duel" in cells[0]:
            continue                         # not a place to play this weekend
        events.append({"name": cells[0], "start": ds[0], "end": ds[-1], "exact": (ds[-1] - ds[0]).days <= 7, "where": cells[1],
                       "url": "https://www.yugioh-card.com" + href if href.startswith("/") else href, "period": cells[2]})
if not events:
    sys.exit(f"no events read from {URL}: page changed? nothing built")
this = [e for e in events if e["start"] <= sun and e["end"] >= sat]
this.sort(key=lambda e: (not e["exact"], e["start"]))
this = this[:3]
nxt = sorted([e for e in events if e["exact"] and e["start"] > sun], key=lambda e: e["start"])
nb = nxt[0] if nxt else None
print("events read:", len(events), "| this weekend:", [e["name"] for e in this], "| next:", nb and nb["name"])

# deck to beat: newest results up to the build day (the reel is built up to a week ahead)
end = min(today, slot)
if G == "op":
    subprocess.run([sys.executable, "build.py", "--end", end.isoformat(), "--dry"], cwd=TD, check=True)
    counts = json.load(open(os.path.join(TD, "data", "raw", end.isoformat(), "counts.json")))
    names = json.load(open(os.path.join(TD, "data", "names.json")))
    top = counts["ranking"][0]
    short = names["short"].get(top["name"], top["name"])
    say_short = names["say"].get(short, short)
    heard = [short.lower()] + [x.lower() for x in names.get("heard", {}).get(short, [])]
    card = op(top["leader"])
    label, span_days, src = f"{short} · {top['leader']}", 7, "Limitless TCG online events"
else:
    subprocess.run([sys.executable, "build_ygo.py", "--end", end.isoformat(), "--dry"], cwd=TD, check=True)
    raw = os.path.join(TD, "data", "raw", end.isoformat() + "-ygo")
    counts = json.load(open(os.path.join(raw, "counts.json")))
    top = counts["ranking"][0]
    short = say_short = top["name"]
    WN = json.load(open(os.path.join(os.path.dirname(ROOT), "names.json"), encoding="utf-8"))   # weekly/names.json (2026-12-15)
    say_short = WN["say"].get(short, short)
    heard = [short.lower()] + [x.lower() for x in WN["heard"].get(short, [])]
    covers = collections.Counter(d.get("cover") for d in json.load(open(os.path.join(raw, "counted.json"))) if d["type"] == short and d["week"] == "cur" and d.get("cover"))
    if covers:
        with urllib.request.urlopen(urllib.request.Request("https://db.ygoprodeck.com/api/v7/cardinfo.php?id=" + str(covers.most_common(1)[0][0]), headers=UA), timeout=60) as r:
            card = ygo(json.loads(r.read())["data"][0]["name"])
    else:
        with urllib.request.urlopen(urllib.request.Request("https://db.ygoprodeck.com/api/v7/cardinfo.php?archetype=" + urllib.parse.quote(short), headers=UA), timeout=60) as r:
            card = ygo(json.loads(r.read())["data"][0]["name"])
    label, span_days, src = short, 14, "YGOPRODeck Tournament Meta Decks"
n_ev = len(counts["this_week"])
start = end - dt.timedelta(days=span_days)
span = f"{start:%b} {start.day}-{end.day}" if start.month == end.month else f"{start:%b} {start.day} - {end:%b} {end.day}"
t8 = lambda n: f"{n} TOP 8" + ("s" if n != 1 else "")
most = len(counts["ranking"]) < 2 or top["top8"] > counts["ranking"][1]["top8"]

GAME_CAP, GAME_SAY, GAME_CHIP = {"op": ("One Piece TCG", "One Piece", "ONE PIECE"), "ygo": ("Yu-Gi-Oh!", "Yoo-ghee-oh", "YU-GI-OH!")}[G]
def disp_name(n):
    """Spoken form of an event name (also the 'show' text whisper is compared with)."""
    n = re.sub(r"\b\d{2}-\d{2}\b", "", n)                                   # season tags like 26-27
    n = re.sub(r"\bVol\.\s*", "Volume ", n)
    n = re.sub(r"\b[A-Z]{4,}\b", lambda m: m.group(0).capitalize(), n)        # BANDAI CARD GAMES -> Bandai Card Games
    return " ".join(n.replace("&", "and").split())
def say_name(n):
    return re.sub(r"Yu-Gi-Oh!?", "Yoo-ghee-oh", disp_name(n)).replace("TCG", "T C G")
def when(e):
    s, f = e["start"], e["end"]
    if not e["exact"]:
        return f"through {f:%b} {f.day}"
    return (f"{s:%b} {s.day}" if s == f else f"{s:%b} {s.day}-{f.day}" if s.month == f.month else f"{s:%b} {s.day} - {f:%b} {f.day}")
def when_say(e):
    s, f = e["start"], e["end"]
    if not e["exact"]:
        return f"through {f:%B} {ordw(f.day)}"
    return f"{s:%B} {ordw(s.day)}" + ("" if s == f else f" to {ordw(f.day)}" if s.month == f.month else f" to {f:%B} {ordw(f.day)}")

hooks = json.load(open(os.path.join(ROOT, "data", "weekend_hooks.json"), encoding="utf-8"))
hk = hooks[a.hook % len(hooks)]
wk = f"{sat:%b} {sat.day}-{sun.day}" if sat.month == sun.month else f"{sat:%b} {sat.day} - {sun:%b} {sun.day}"
ctx = {"game": GAME_CAP, "game_say": GAME_SAY, "deck": short, "deck_say": say_short}
scenes, voice = [], []
scenes.append({"id": "hook", "type": "hook", "bg": card["art"], "color": "#ff3b3b", "small": f"{GAME_CHIP} · {wk}".upper(), "big": hk["big"],
               "sub": hk["sub"], "cards": [card], "min": 150})
voice.append({"scene": "hook", "say": hk["say"].format(**ctx), "show": hk["say"].format(**dict(ctx, game_say=GAME_CAP.replace(" TCG", ""))), "cue": "big"})
rows = [{"big": e["name"], "small": when(e) + (f" · {e['where']}" if e["where"] else ""), "color": "#ffd23f"} for e in this]
if not rows:
    rows = [{"big": "No big official events", "small": f"Weekend of {wk} · check your local store", "color": "#9aa3b5"}]
scenes.append({"id": "events", "type": "recap", "bg": card["art"], "color": "#ffd23f", "title": "THIS WEEKEND", "rows": rows,
               "note": ("Bandai" if G == "op" else "Konami") + f" official event pages, checked {today:%b} {today.day}, {today.year}", "min": 330})
if this:
    big = [e for e in this if e["exact"]]
    if big:
        e = big[0]
        voice.append({"scene": "events", "say": f"This weekend: {say_name(e['name'])}" + (f", in {e['where']}" if e["where"] and e["where"] != "Local stores" else "") + ".",
                      "show": f"This weekend: {disp_name(e['name'])}" + (f", in {e['where']}" if e["where"] and e["where"] != "Local stores" else "") + "."})
    store = [e for e in this if not e["exact"]]
    if store:
        e = store[0]
        voice.append({"scene": "events", "say": f"{'Also running' if big else 'At local stores'}: {say_name(e['name'])}, {when_say(e)}.",
                      "show": f"{'Also running' if big else 'At local stores'}: {disp_name(e['name'])}, {when_say(e)}."})
else:
    voice.append({"scene": "events", "say": "No big official events this weekend. Store events still run as usual.",
                  "show": "No big official events this weekend. Store events still run as usual."})
scenes.append({"id": "beat", "type": "card", "kicker": "TO BEAT", "bg": card["art"], "color": "#ff3b3b", "card": card, "label": label,
               "chips": [{"t": t8(top["top8"]), "c": "#ffd23f"}, {"t": f"{n_ev} EVENTS", "c": "#fff"}],
               "note": f"Most top 8s · {src} · {span}, {end.year}", "min": 240})
voice.append({"scene": "beat", "say": f"The deck to beat is {say_short}.", "show": f"The deck to beat is {short}.", "cue": "name", "need": heard})
voice.append({"scene": "beat", "say": f"{w(top['top8']).capitalize()} top eights in {w(n_ev)} events" + (", the most of any deck." if most else "."),
              "show": f"{w(top['top8']).capitalize()} top eights in {w(n_ev)} events" + (", the most of any deck." if most else ".")})
recap_rows = [{"img": card["img"], "big": f"Deck to beat: {short}", "small": f"{t8(top['top8']).lower()}, {span}", "color": "#ff3b3b"}]
if nb:
    recap_rows.append({"big": f"Next big one: {nb['name']}", "small": when(nb) + (f" · {nb['where']}" if nb["where"] else ""), "color": "#2a8cff"})
    voice.append({"scene": "recap", "say": f"Next big stop: {say_name(nb['name'])}, {when_say(nb)}.", "show": f"Next big stop: {disp_name(nb['name'])}, {when_say(nb)}."})
else:
    voice.append({"scene": "recap", "say": hk["outro"].format(**ctx), "show": hk["outro"].format(**dict(ctx, game_say=GAME_CAP.replace(" TCG", "")))})
scenes.append({"id": "recap", "type": "recap", "bg": card["art"], "color": "#2a8cff", "title": "THE WEEKEND", "rows": recap_rows,
               "note": ("Bandai" if G == "op" else "Konami") + f" official event pages · {src}", "min": 210})
ep = {"comp": "Beats", "chip": f"{GAME_CHIP} · WEEKEND EVENTS", "tag": wk.upper(),
      "source": ("Bandai" if G == "op" else "Konami") + f" official event pages · checked {today:%b} {today.day}, {today.year}",
      "credit": (CREDIT_OP if G == "op" else CREDIT_YGO) + f" · Events: {'Bandai' if G == 'op' else 'Konami'} official event pages · Results: {src} · Fan-made, not affiliated",
      "scenes": scenes, "voice": voice, "sfx": SFX,
      "export": {"series": "Weekend Events", "date": a.slot, "title": f"{GAME_CAP.replace(' TCG', '')} {wk}", "stem": f"{a.slot}-weekend-{G}"},
      "data": {"events_url": URL, "this": [{**e, "start": str(e["start"]), "end": str(e["end"])} for e in this],
               "next": nb and {**nb, "start": str(nb["start"]), "end": str(nb["end"])}}}
lines = "\n".join(f"📍 {e['name']} ({when(e)}{', ' + e['where'] if e['where'] else ''})" for e in this) or f"📍 No big official events on {wk}; store events run as usual."
cr, tags = (("© Eiichiro Oda/Shueisha, Toei Animation, Bandai. Fan-made, not affiliated.", "#onepiecetcg #onepiececardgame #optcg #tcg #onepiecetournament") if G == "op" else
            ("© Studio Dice/SHUEISHA, TV TOKYO, KONAMI. Fan-made, not affiliated.", "#yugioh #yugiohtcg #yugiohocg #ygo #tcg #ycs"))
txt = f"""YouTube title: {hk['title'].format(**ctx)}: {wk}

{hk['caption'].format(**ctx)}

{lines}
⚔️ Deck to beat: {short}, {t8(top['top8']).lower()} in {n_ev} events ({src}, {span}).
""" + (f"🗓️ Next big event: {nb['name']}, {when(nb)}{', ' + nb['where'] if nb['where'] else ''}.\n" if nb else "") + f"""
Event info from {'Bandai' if G == 'op' else 'Konami'}'s official event pages (checked {today:%b} {today.day}). Results: {src}.
{cr}

{tags}"""
save(ep, txt)
json.dump({"stem": f"{a.slot}-weekend-{G}", "title": ep["export"]["title"]}, open(os.path.join(ROOT, "out", "info.json"), "w"), ensure_ascii=False)
