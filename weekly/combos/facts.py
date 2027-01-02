"""Tournament results and full winning deck lists of the last 14 days, both games, for the Friday helper (it can't open the tournament sites itself).
  python3 weekly/combos/facts.py           -> writes weekly/combos/facts.json here
weekly/run.py due calls refresh() early on Friday morning and saves it on GitHub. No player names are ever saved."""
import datetime as dt, json, os, re, sys, time
from collections import Counter, defaultdict
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
from common import get, now_ny  # noqa: E402
REL, UA, DAYS, MIN = "weekly/combos/facts.json", {"User-Agent": "TreasureMapWeekly/1.0 (fan project)"}, 14, 16
PLACE = {"Winner": 1, "Runner-Up": 2, "Top 4": 4, "Top 8": 8, "Top 16": 16, "Top 32": 32}


def age(s):
    m = re.match(r"(\d+|an?|one)\s+(hour|day|week|month|year)s?\s+ago", (s or "").strip(), re.I)
    if not m:
        return 999
    n = 1 if m[1].lower() in ("a", "an", "one") else int(m[1])
    return {"hour": 0, "day": n, "week": 7 * n, "month": 30 * n, "year": 365 * n}[m[2].lower()]


def rank(rows):
    """rows: dicts with deck, place, players, event, list. -> best decks first, each with its best three lists."""
    by = defaultdict(list)
    for r in rows:
        by[r["deck"]].append(r)
    out = []
    for deck, R in by.items():
        R.sort(key=lambda r: (r["place"], -r["players"]))
        out.append({"deck": deck, "top8": sum(r["place"] <= 8 for r in R), "wins": sum(r["place"] == 1 for r in R), "results": [{k: r[k] for k in ("event", "place", "players", "when")} for r in R[:8]],
                    "lists": [{k: r[k] for k in ("event", "place", "list")} for r in R[:3]]})
    return sorted(out, key=lambda x: (-x["top8"], -x["wins"], x["deck"]))[:10]


def deck_page(name):
    """The cards of one deck from its page -> {"main": [ids], "extra": .., "side": ..}; {} when the page can't be read."""
    time.sleep(1)
    try:
        page = get("https://ygoprodeck.com/deck/" + name, raw=True, headers=UA).decode("utf-8", "replace")
        out = {k: [str(i) for i in json.loads(m[1])] for k in ("main", "extra", "side") for m in [re.search(r"var %sdeckjs = '(\[[^']*\])'" % k, page)] if m}
        return out if out.get("main") else {}
    except Exception as e:
        print("deck page not read:", type(e).__name__, file=sys.stderr)
        return {}


def ygo():
    decks = {}
    for page in range(12):
        batch = get("https://ygoprodeck.com/api/decks/getDecks.php?format=Tournament%20Meta%20Decks&offset=" + str(20 * page), headers=UA)
        decks.update({d["pretty_url"]: d for d in batch or []})
        if not batch or sum(age(d.get("submit_date")) > DAYS for d in batch) >= len(batch) - 2:
            break
        time.sleep(1)
    arch = sorted({a["archetype_name"] for a in get("https://db.ygoprodeck.com/api/v7/archetypes.php", headers=UA)}, key=len, reverse=True)

    def kind(name):
        hit = [(m.start(), -len(a), a) for a in arch for m in [re.search(r"(?<![a-z])" + re.escape(a.lower()) + r"s?(?![a-z])", name.lower())] if m]
        return min(hit)[2] if hit else name.strip()
    use = [d for d in decks.values() if d.get("tournamentPlacement") in PLACE and age(d.get("submit_date")) <= DAYS and int(d.get("tournamentPlayerCount") or 0) >= MIN]  # this list is TCG only (OCG has its own)
    rows = [dict(deck=kind(d["deck_name"]), name=d["deck_name"], place=PLACE[d["tournamentPlacement"]], players=int(d["tournamentPlayerCount"]), event=d["tournamentName"].strip(), when="put online " + d["submit_date"],
                 list=d["pretty_url"]) for d in use]
    top = rank(rows)
    for t in top:  # the site took the cards out of its list answer (Jan 1, 2027: every result came back empty); they are on each deck's own page
        t["lists"] = [dict(x, list=cards) for x in t["lists"] for cards in [deck_page(x["list"])] if cards]
    ids = sorted({i for t in top for x in t["lists"] for part in x["list"].values() for i in part})
    names = {}
    for k in range(0, len(ids), 60):
        for c in get("https://db.ygoprodeck.com/api/v7/cardinfo.php?id=" + ",".join(ids[k:k + 60]), headers=UA)["data"]:
            names.update({str(i["id"]): c["name"] for i in c["card_images"]}); names[str(c["id"])] = c["name"]
        time.sleep(.5)
    for t in top:
        for x in t["lists"]:
            x["list"] = {p: ["%dx %s" % (n, c) for c, n in Counter(names.get(i, "card " + i) for i in v).items()] for p, v in x["list"].items()}
    return {"events": sorted({r["event"] for r in rows}), "decks": top}


def op():
    api, since = "https://play.limitlesstcg.com/api/tournaments", (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=DAYS)).isoformat()
    ended, evs = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)).isoformat(), []
    for page in range(1, 5):
        batch = get(f"{api}?game=OP&limit=100&page={page}", headers=UA)
        evs += batch
        if not batch or batch[-1]["date"] < since:
            break
        time.sleep(1)
    rows, seen = [], []
    evs = sorted((t for t in evs if since <= t["date"] <= ended and (t.get("players") or 0) >= MIN and t.get("format") in (None, "", "STANDARD")), key=lambda t: -t["players"])[:45]
    for t in evs:
        st = [p for p in get(f"{api}/{t['id']}/standings", headers=UA) if (p.get("placing") or 99) <= 8 and (p.get("deck") or {}).get("id")]
        time.sleep(1)
        if st:
            seen.append("%s (%s, %d players)" % (t["name"], t["date"][:10], t["players"]))
        for p in st:
            dl = p.get("decklist") or {}
            cards = [f"{c['count']}x {c['name']} {c['set']}-{c['number']}" for part, v in dl.items() if isinstance(v, list) for c in v]
            rows.append(dict(deck=f"{p['deck'].get('name')} {p['deck']['id']}", place=p["placing"], players=t["players"], event=t["name"], when=t["date"][:10], list=cards))
    for r in rows:      # an event without lists still counts, but the lists shown should be real ones
        r["has"] = bool(r["list"])
    top = rank(rows)
    for t in top:
        best = sorted((r for r in rows if r["deck"] == t["deck"] and r["has"]), key=lambda r: (r["place"], -r["players"]))[:3]
        t["lists"] = [{k: r[k] for k in ("event", "place", "list")} for r in best]
    return {"events": seen, "decks": top}


def make():
    out = {"made": now_ny().isoformat(timespec="minutes"), "days": DAYS}
    for g, f in (("ygo", ygo), ("op", op)):
        try:
            out[g] = f()
        except Exception as e:
            out[g] = {"error": type(e).__name__, "events": [], "decks": []}
    return out


def refresh():
    """Friday from midnight New York, once: fresh results for the Script Writer (1 AM). A game that came back empty is tried again every 20 min."""
    from common import push_files, read_main
    now = now_ny()
    if now.weekday() != 4 or now.hour >= 12:
        return
    old = json.loads(read_main(REL) or "{}")
    if (old.get("made") or "")[:10] == now.date().isoformat():
        full = all((old.get(g) or {}).get("decks") for g in ("ygo", "op"))
        if full or (now - dt.datetime.fromisoformat(old["made"])).total_seconds() < 20 * 60:
            return
    text = json.dumps(make(), indent=1, ensure_ascii=False)
    push_files({REL: lambda old: text}, "Combo facts " + now.date().isoformat())
    print("combo facts saved", file=sys.stderr)


if __name__ == "__main__":
    d = make()
    json.dump(d, open(os.path.join(HERE, "facts.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    for g in ("ygo", "op"):
        print(g, d[g].get("error", ""), len(d[g]["events"]), "events"); [print("  ", t["deck"], "top8", t["top8"], "wins", t["wins"], "lists", len(t["lists"])) for t in d[g]["decks"]]
