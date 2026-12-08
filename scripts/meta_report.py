"""Posts a daily One Piece meta report from Limitless tournament results.

Data: https://play.limitlesstcg.com (free, no key). Only leaders and numbers are posted,
never player names. Runs from the hourly bot job and posts once a day after 14:00 UTC.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import bot

CHANNEL = "1575369289509109870"  # op-other-sources
STATE = os.path.join(bot.DATA, "meta.json")
CARDS = os.path.join(bot.DATA, "..", "deck", "cards.json")
API = "https://play.limitlesstcg.com/api"
POST_HOUR_UTC = 14
MIN_EVENT, MIN_TOTAL, MAX_EVENTS = 1, 1, 30  # user, 2026-12-07: "take any result and post it no matter how small"
COLORS = {"Red": 0xC8322B, "Green": 0x2F8A4B, "Blue": 0x2B76C2, "Purple": 0x7C419F, "Black": 0x262626, "Yellow": 0xF0CF3B}


def get(path):
    request = urllib.request.Request(API + path, headers={"User-Agent": "TreasureMapMeta/1.0 (+https://1piecetreasuremap.github.io/)"})
    with urllib.request.urlopen(request, timeout=30) as response:
        time.sleep(1.5)
        return json.loads(response.read())


def when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def load():
    try:
        with open(STATE, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return {"last_post_day": "", "since": "", "seen": []}


def cards():
    with open(CARDS, encoding="utf-8") as handle:
        rows = json.load(handle)[1:]
    return {r[0]: {"colors": r[3], "pid": r[12]} for r in rows}


def safe(text):
    return re.sub(r"[\\*_`~|<>@#\[\]]", "", str(text))[:60]


def collect(state, now):
    since = when(state["since"]) if state["since"] else now - timedelta(days=1)
    since = max(since, now - timedelta(days=3))
    done_before = now - timedelta(hours=6)  # leave events that may still be running for tomorrow
    events = [t for t in get("/tournaments?game=OP&limit=100")
              if since <= when(t["date"]) < done_before and (t.get("players") or 0) >= MIN_EVENT and t["id"] not in state["seen"]]
    events.sort(key=lambda t: -t["players"])
    events = events[:MAX_EVENTS]
    stats = defaultdict(lambda: {"players": 0, "w": 0, "l": 0, "t": 0, "top": 0, "name": ""})
    winners = []
    for t in events:
        try:
            standings = get("/tournaments/%s/standings" % t["id"])
        except (urllib.error.URLError, OSError, ValueError):
            continue
        t["read"] = True
        for p in standings:
            deck = p.get("deck") or {}
            if not deck.get("id") or not re.fullmatch(r"[A-Z]+\d*-\d{3}", deck["id"]):
                continue
            s = stats[deck["id"]]
            s["name"] = safe(deck.get("name") or deck["id"])
            s["players"] += 1
            r = p.get("record") or {}
            s["w"] += r.get("wins", 0); s["l"] += r.get("losses", 0); s["t"] += r.get("ties", 0)
            if t["players"] >= 16 and (p.get("placing") or 99) <= 8:
                s["top"] += 1
            if (p.get("placing") or 99) <= 3:
                winners.append((t, p["placing"], deck["id"], s["name"]))
    return [t for t in events if t.get("read")], stats, winners, done_before


def messages(events, stats, winners, info):
    total = sum(s["players"] for s in stats.values())
    top = sorted(stats.items(), key=lambda x: (-x[1]["players"], -x[1]["top"]))[:10]
    lead = top[0][0] if top else None
    twice = {n for n in [s["name"] for _, s in top] if [s["name"] for _, s in top].count(n) > 1}
    label = lambda i, s: "%s (%s)" % (s["name"], i) if s["name"] in twice else s["name"]
    pic = lambda i: "https://tcgplayer-cdn.tcgplayer.com/product/%s_200w.jpg" % info[i]["pid"] if info.get(i, {}).get("pid") else None
    medal = {1: "🥇", 2: "🥈", 3: "🥉"}
    big = sorted(events, key=lambda t: -t["players"])[:3]  # any size counts now
    podium = {t["id"]: sorted([w for w in winners if w[0]["id"] == t["id"]], key=lambda w: w[1])[:3] for t in big}
    page = lambda t: "https://play.limitlesstcg.com/tournament/%s/standings" % t["id"]
    head = {"title": "🏆 Yesterday's Meta", "color": 0xF2BB45,
            "description": "%d %s · %d players%s\n\n" % (len(events), "tournament" if len(events) == 1 else "tournaments", sum(t["players"] for t in events),
                                                   " · %d with a known leader" % total if total else " · no leaders reported yet")
            + "".join("🏆 **[%s](%s)** (%d players)\n%s\n\n" % (safe(t["name"]), page(t), t["players"],
                      "\n".join("%s %s" % (medal[w[1]], w[3]) for w in podium[t["id"]]) or "No decks reported") for t in big)
            + "🔗 Decklists: [Limitless](https://play.limitlesstcg.com/tournaments?game=OP) · [OnePieceTopDecks](https://onepiecetopdecks.com/)",
            "footer": {"text": "Results from online events on Limitless. Card images from TCGplayer, © Eiichiro Oda/Shueisha, Toei Animation, Bandai."}}
    if lead and pic(lead):
        head["thumbnail"] = {"url": pic(lead)}
    rows = []
    for rank, (i, s) in enumerate(top, 1):
        games = s["w"] + s["l"] + s["t"]
        e = {"title": "%d. %s" % (rank, label(i, s)), "url": "https://1piecetreasuremap.github.io/deck/#" + i,
             "description": "Played %d%% · Win rate %s · Top 8s %d" % (round(100 * s["players"] / total), "%d%%" % round(100 * s["w"] / games) if games else "?", s["top"]),
             "color": COLORS.get((info.get(i, {}).get("colors") or ["?"])[0], 0x2E1B0D)}
        if pic(i):
            e["thumbnail"] = {"url": pic(i)}
        rows.append(e)
    cards3 = []
    if big:
        t = big[0]
        for w in podium[t["id"]]:
            e = {"title": "%s %d. %s" % (medal[w[1]], w[1], w[3]), "url": "%s#place-%d-%s" % (page(t), w[1], w[2]),
                 "description": "%s place · %s" % ({1: "1st", 2: "2nd", 3: "3rd"}[w[1]], safe(t["name"])),
                 "color": COLORS.get((info.get(w[2], {}).get("colors") or ["?"])[0], 0x2E1B0D)}
            if pic(w[2]):
                e["thumbnail"] = {"url": pic(w[2])}
            cards3.append(e)
    return [{"embeds": [head], "allowed_mentions": {"parse": []}}] + (
           [{"content": "🏆 **Top 3**", "embeds": cards3, "allowed_mentions": {"parse": []}}] if cards3 else []), total


def maybe_post(now=None, yes=True):
    now = now or datetime.now(timezone.utc)
    state = load()
    if not yes:
        state["last_post_day"] = ""
    if now.hour < POST_HOUR_UTC or state["last_post_day"] == now.date().isoformat():
        return
    events, stats, winners, cutoff = collect(state, now)
    out, total = messages(events, stats, winners, cards())
    if not events:
        print("Meta report: no finished tournaments since the last report.")
        if yes:
            state["last_post_day"] = now.date().isoformat()
            with open(STATE, "w", encoding="utf-8") as handle:
                json.dump(state, handle, indent=1)
        return
    if not yes:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return
    for m in out:
        bot.call("POST", "/channels/%s/messages" % CHANNEL, m)
    state.update(last_post_day=now.date().isoformat(), since=cutoff.isoformat(),
                 seen=(state["seen"] + [t["id"] for t in events])[-500:])
    with open(STATE, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=1)
    print("Meta report posted: %d tournaments, %d players." % (len(events), total))


if __name__ == "__main__":
    maybe_post(datetime.now(timezone.utc).replace(hour=15), yes="--yes" in sys.argv)
