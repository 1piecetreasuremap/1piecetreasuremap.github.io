"""Results Analyst, every night (owner, 2026-12-22: "keep collecting ... and use it to build the new stuff"). No Claude, no Mac.

Once a night from 9 PM New York the bot reads how OUR OWN posts did (Instagram, Threads, YouTube, Facebook videos), then
1. one short report goes to #social-agent, 2. the findings go to the 5 team bosses (private helper), 3. data/score_keeper.json
gets the openings that keep people watching; weekly/lean.py uses it for every NEW reel. Reels already queued never change.
This repo and its logs are public: no view numbers in the file or in print(). Read-only: never posts, replies, hides or deletes.
"""
import hashlib
import hmac
import json
import os
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FILE = os.path.join(SITE, "data", "score_keeper.json")
HOUR, DAYS, LEAST = 21, 45, 3  # LEAST = reels needed before anything counts as learned
G, T, Y = "https://graph.facebook.com/v21.0/", "https://graph.threads.net/v1.0/", "https://www.googleapis.com/youtube/v3/"
TESTS = [("Market Watch opens on the biggest price move", "Market Watch", "2026-12-23")]  # (what changed, kind starts with, first day)


def _env(name):
    return os.environ.get(name, "").strip()


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as h:
            return json.load(h)
    except (FileNotFoundError, ValueError):
        return default


def _get(url, headers=None, **q):
    with urllib.request.urlopen(urllib.request.Request(url + "?" + urllib.parse.urlencode(q), headers=headers or {}), timeout=30) as r:
        return json.load(r)


def _when(s):
    return datetime.fromisoformat(re.sub(r"\+0000$|Z$", "+00:00", s))


def _pages(url, since, field, **q):
    out, after = [], None
    for _ in range(40):
        d = _get(url, **q, **({"after": after} if after else {}))
        rows = d.get("data", [])
        out += rows
        after = d.get("paging", {}).get("cursors", {}).get("after")
        if not rows or not after or _when(rows[-1][field]) < since:
            break
    return [x for x in out if _when(x[field]) >= since]


def _metrics(d):
    return {x["name"]: x["values"][0]["value"] for x in d.get("data", []) if x.get("values")}


def kind(text):
    s = (text or "").lower()
    ygo = "yu-gi" in s or "yugioh" in s
    game = "Yu-Gi-Oh!" if ygo else "One Piece"
    if "market watch" in s or "surges" in s or "crashes" in s:
        return "Market Watch " + game
    if "set tracker" in s:
        return "Set tracker"
    if "revealed!" in s or ("📦" in s and "📅" in s):
        return "Card reveal " + game
    if "new pull" in s:
        return "Pull"
    if "deck list" in s:
        return "Deck List " + game
    if "chazz" in s or "duel part" in s:
        return "Duel"
    if "mail day" in s or "opening" in s or "card flip" in s or "stack" in s:
        return "Pack opening"
    if re.search(r"top (8|5|10)\b", s):
        return "Top Decks"
    return "Other"


def _instagram(since):
    key, user = _env("META_PAGE_TOKEN"), _env("META_IG_ID")
    rows = _pages(G + user + "/media", since, "timestamp", limit=25, access_token=key,
                  fields="id,media_product_type,timestamp,caption,insights.metric(views,reach,saved,shares)")
    out = []
    for m in rows:
        v = _metrics(m.get("insights", {}))
        if v:
            out.append({"on": "Instagram", "id": m["id"], "reel": m.get("media_product_type") == "REELS", "at": _when(m["timestamp"]),
                        "text": m.get("caption") or "", "views": v.get("views", 0), "reach": v.get("reach", 0),
                        "saved": v.get("saved", 0), "shares": v.get("shares", 0)})

    def skip(p):
        try:
            p["skip"] = _metrics(_get(G + p["id"] + "/insights", metric="reels_skip_rate", access_token=key)).get("reels_skip_rate")
        except Exception:
            p["skip"] = None
    reels = [p for p in out if p["reel"]]
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(skip, reels))
    if len(reels) >= 5 and not any(p["skip"] for p in reels):
        raise RuntimeError("no skip rates")
    return out


def _threads(since):
    key, out = _env("THREADS_TOKEN"), []
    since = max(since, datetime.now(timezone.utc) - timedelta(days=14))

    def one(m):
        try:
            v = _metrics(_get(T + m["id"] + "/insights", metric="views", access_token=key))
            out.append({"on": "Threads", "reel": False, "at": _when(m["timestamp"]), "text": m.get("text") or "", "views": v.get("views", 0)})
        except Exception:
            pass
    rows = _pages(T + "me/threads", since, "timestamp", limit=50, access_token=key, fields="id,timestamp,text")
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, rows))
    if rows and not out:
        raise RuntimeError("no views")
    return out


def _youtube(since):
    body = urllib.parse.urlencode({"client_id": _env("YT_CLIENT_ID"), "client_secret": _env("YT_CLIENT_SECRET"),
                                   "refresh_token": _env("YT_REFRESH_TOKEN"), "grant_type": "refresh_token"}).encode()
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", data=body, timeout=30) as r:
        head = {"Authorization": "Bearer " + json.load(r)["access_token"]}
    up = _get(Y + "channels", head, part="contentDetails", mine="true")["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, page = [], ""
    for _ in range(4):
        d = _get(Y + "playlistItems", head, part="contentDetails", maxResults=50, playlistId=up, pageToken=page)
        ids += [x["contentDetails"]["videoId"] for x in d.get("items", [])]
        page = d.get("nextPageToken", "")
        if not page:
            break
    out = []
    for i in range(0, len(ids), 50):
        for x in _get(Y + "videos", head, part="snippet,statistics,status", id=",".join(ids[i:i + 50])).get("items", []):
            if x["status"]["privacyStatus"] == "public" and _when(x["snippet"]["publishedAt"]) >= since:
                out.append({"on": "YouTube", "reel": True, "at": _when(x["snippet"]["publishedAt"]), "text": x["snippet"]["title"],
                            "views": int(x["statistics"].get("viewCount", 0))})
    return out


def _facebook(since):
    rows = _pages(G + _env("META_PAGE_ID") + "/videos", since, "created_time", limit=50, access_token=_env("META_PAGE_TOKEN"),
                  fields="id,created_time,views,description")
    return [{"on": "Facebook", "reel": True, "at": _when(x["created_time"]), "text": x.get("description") or "", "views": x.get("views") or 0} for x in rows]


def collect(now):
    posts, ok = [], {}
    jobs = (("Instagram", _instagram), ("Threads", _threads), ("YouTube", _youtube), ("Facebook", _facebook))
    with ThreadPoolExecutor(4) as pool:  # side by side: four different services
        asked = [(name, pool.submit(job, now - timedelta(days=DAYS))) for name, job in jobs]
    for name, answer in asked:
        try:
            posts += answer.result()
            ok[name] = now.isoformat(timespec="minutes")
        except Exception as error:  # one platform down never stops the others
            print("Results Analyst: %s not read tonight (%s)" % (name, type(error).__name__))
    built = _read(os.path.join(SITE, "weekly", "state.json"), {}).get("built", [])
    for p in posts:
        line = p["text"].strip().split("\n")[0]
        b = next((b for b in built if b.get("first") and b["first"] == line and
                  abs((p["at"] - datetime.strptime(b["at"], "%Y-%m-%d %H:%M").replace(tzinfo=NY)).total_seconds()) < 36 * 3600), None)
        p["kind"] = kind(p["text"])
        if b:
            p["made"] = dict(b.get("made") or {}, voice=b.get("voice"))
            if p["kind"] == "Other":
                p["kind"] = b["label"].split(":")[0]
    return posts, ok


def study(posts, now):
    """Only posts that had a full day; every reel is compared with the usual of its own kind, never with another kind."""
    old = [p for p in posts if now - p["at"] >= timedelta(hours=24)]
    ig = [p for p in old if p["on"] == "Instagram" and p["reel"] and p.get("skip") and p["reach"] > 50]
    by = defaultdict(list)
    for p in ig:
        by[p["kind"]].append(p)
    usual = {k: statistics.median(p["skip"] for p in v) for k, v in by.items()}
    choice = defaultdict(lambda: defaultdict(list))
    for p in ig:
        for beat, picked in (p.get("made") or {}).items():
            if picked not in (None, "text-only"):
                choice[beat][str(picked)].append(p["skip"] - usual[p["kind"]])
    learned = {b: sorted((round(statistics.median(v), 1), len(v), x) for x, v in o.items() if len(v) >= LEAST) for b, o in choice.items()}
    tests = []
    for what, start, day in TESTS:
        rows = [p for p in ig if p["kind"].startswith(start)]
        new = [p["skip"] for p in rows if p["at"].astimezone(NY).strftime("%Y-%m-%d") >= day]
        was = [p["skip"] for p in rows if p["at"].astimezone(NY).strftime("%Y-%m-%d") < day]
        if len(new) >= LEAST and len(was) >= LEAST:
            tests.append((what, statistics.median(new), statistics.median(was), len(new)))
    kinds = sorted((usual[k], k, len(v), statistics.median(p["views"] for p in v)) for k, v in by.items() if len(v) >= LEAST and k != "Other")
    return {"old": old, "kinds": kinds, "learned": {b: v for b, v in learned.items() if v}, "tests": tests}


TIMES_FROM = "2027-01-02"  # Market Watch pictures: one game in the morning, one in the evening, swapped every week (owner, 2027-01-01)


def times(s):
    """[(where, game, morning views, posts, evening views, posts)]: by the hour the owner really posted it. Private report only."""
    by = defaultdict(lambda: {True: [], False: []})
    for p in s["old"]:
        at = p["at"].astimezone(NY)
        if not p["reel"] and p["on"] in ("Instagram", "Threads") and p["kind"].startswith("Market Watch ") and at.strftime("%Y-%m-%d") >= TIMES_FROM and (at.hour < 12 or at.hour >= 18):
            by[p["on"], p["kind"][13:]][at.hour < 12].append(p["views"])
    return [(on, game, int(statistics.median(v[True])), len(v[True]), int(statistics.median(v[False])), len(v[False]))
            for (on, game), v in sorted(by.items()) if min(len(v[True]), len(v[False])) >= LEAST]


def times_words(s):
    return ["Market Watch pictures on %s, %s: morning %s views (%d posts), evening %s (%d)." % (on, game, format(a, ","), n, format(b, ","), m)
            for on, game, a, n, b, m in times(s)]


def findings(s):
    """Plain words for every job that makes something by itself (rulings, scout, approved ideas). Public file: no numbers."""
    out = ["The first 3 seconds decide: reels people don't skip right away are the ones that travel. Open on the surprising answer, the strongest fact or the big moment, never on a warm-up or a title.",
           "Famous cards lift a post more than unknown ones, when both fit equally well.",
           "This is information about wording and openings, never a reason to change facts, looks, posting times or how often we post."]
    if len(s["kinds"]) > 1:
        out.append("Our reels, watched longest first: " + ", ".join(k[1] for k in s["kinds"]) + ".")
    out += ["%s: '%s' keeps people watching best." % (b, rows[0][2]) for b, rows in s["learned"].items() if b != "voice" and rows[0][0] < 0]
    return out


def _name(p):
    line = re.sub(r"\s+", " ", p["text"].strip().split("\n")[0])
    return '"%s"' % (line if len(line) <= 60 else line[:60].rsplit(" ", 1)[0] + "...")


def report(s, now, ok):
    """1-3 short lines for the owner."""
    usual = defaultdict(list)
    for p in s["old"]:
        usual[p["on"], p["reel"], p["kind"]].append(p["views"])
    day = [p for p in s["old"] if now - p["at"] < timedelta(hours=48)]
    rate = lambda p: p["views"] / max(1, statistics.median(usual[p["on"], p["reel"], p["kind"]]))
    fair = [p for p in day if len(usual[p["on"], p["reel"], p["kind"]]) >= LEAST and p["kind"] != "Other"]
    out = []
    if fair:
        for word, p in (("Best", max(fair, key=lambda p: (rate(p), p["views"]))), ("Weakest", min(fair, key=lambda p: (rate(p), p["views"])))):
            out.append("%s from yesterday: %s on %s, %s views (usual: %s)." % (word, _name(p), p["on"], format(p["views"], ","),
                       format(int(statistics.median(usual[p["on"], p["reel"], p["kind"]])), ",")))
            if len(fair) == 1:
                break
    if s["tests"]:
        what, new, was, n = s["tests"][0]
        out.append("Test so far, %s: %d%% skip it now, %d%% before (%d reels)." % (what, round(new), round(was), n))
    elif s["kinds"]:
        out.append("People stay longest on: %s. They skip fastest: %s." % (s["kinds"][0][1], s["kinds"][-1][1]))
    out += [x for x in times_words(s) if "Instagram" in x]
    if len(ok) < 4:
        out.append("Could not read tonight: %s." % ", ".join(n for n in ("Instagram", "Threads", "YouTube", "Facebook") if n not in ok))
    return "📊 **Results Analyst**\n" + "\n".join(out or ["Nothing with a full day of views yet."])


def boss_note(s, now):
    say = lambda x: "%s %d%% skip, %d views (%d reels)" % (x[1], round(x[0]), x[3], x[2])
    out = ["Our own results, %s. Information, never an order. Use it for NEW work only, queued posts stay." % now.astimezone(NY).strftime("%b %-d")]
    if s["kinds"]:
        out.append("Instagram reels, typical, last %d days: " % DAYS + "; ".join(say(k) for k in s["kinds"]) + ".")
    for what, new, was, n in s["tests"]:
        out.append("Test, %s: %d%% skip now, %d%% before (%d reels)." % (what, round(new), round(was), n))
    out += times_words(s)
    for beat, rows in s["learned"].items():
        d, n, x = rows[0]
        if d < 0:
            out.append("%s: %s does best, %.0f points fewer skips than usual (%d reels)." % (beat, x, -d, n))
    return " ".join(out)[:1100]


def numbers(posts, s, now):
    """Every post of the last DAYS days for the Results Analyst's nightly study (private helper, never this repo or print())."""
    rows = [{k: v for k, v in {"on": p["on"], "kind": p["kind"], "reel": p["reel"], "at": p["at"].astimezone(NY).strftime("%Y-%m-%d %H:%M"),
             "title": re.sub(r"\s+", " ", p["text"].strip().split("\n")[0])[:110], "views": p["views"], "reach": p.get("reach"), "skip": round(p["skip"], 1) if p.get("skip") else None,
             "saved": p.get("saved"), "shares": p.get("shares"), "made": p.get("made")}.items() if v is not None} for p in sorted(posts, key=lambda p: p["at"], reverse=True)]
    by = defaultdict(list)
    for p in s["old"]:
        by["%s %s%s" % (p["on"], p["kind"], "" if p["reel"] else " (picture/text)")].append(p)
    typical = {k: {"posts": len(v), "views": int(statistics.median(p["views"] for p in v)),
                   **({"skip": round(statistics.median(x), 1)} if (x := [p["skip"] for p in v if p.get("skip")]) else {})} for k, v in by.items() if len(v) >= LEAST}
    return {"posts": rows, "typical": typical, "tests": [list(t) for t in s["tests"]]}


def tell_analyst(tonight, body, ok):
    import bug_list
    return _signed(bug_list, 40, op="study-numbers", night=tonight, ok=ok, **body)


def tell_bosses(text):
    import bug_list
    _signed(bug_list, 10, op="score-note", text=text)


def _signed(bug_list, wait, **body):  # same signed way in: the Discord key itself is never sent
    token, now = _env("DISCORD_TOKEN"), str(int(time.time()))
    sign = hmac.new(token.encode(), ("bugs:" + now).encode(), hashlib.sha256).hexdigest()
    return bug_list._call("bot.%s.%s" % (now, sign), wait, **body)


def night(now_ny):
    """The night a run belongs to: 9 PM until 9 PM the next day, so a late run still counts."""
    return (now_ny - timedelta(hours=HOUR)).strftime("%Y-%m-%d")


def run():
    now = datetime.now(timezone.utc)
    state, tonight = _read(FILE, {}), night(now.astimezone(NY))
    if state.get("night", "") >= tonight and not state.get("trial"):
        return
    import bot
    if time.time() - bot.T0 > 300:  # the run has 10 minutes: posts come first, the next run does this
        print("Results Analyst: waits for the next run.")
        return
    posts, ok = collect(now)
    if not posts:
        raise RuntimeError("no platform could be read")
    s = study(posts, now)
    new = {"note": "Made by scripts/score_keeper.py every night. Which openings keep people watching, best first; weekly/lean.py uses it for new reels.",
           "findings": findings(s),
           "night": state.get("night") if state.get("trial") else tonight, "checked": now.isoformat(timespec="minutes"), "ok": dict(state.get("ok", {}), **ok),
           "prefer": {b: [x for d, n, x in v if d < 0] for b, v in s["learned"].items() if b != "voice"},
           "avoid": {b: [x for d, n, x in v if d > 0] for b, v in s["learned"].items() if b != "voice"}}
    if state.get("trial"):  # a trial reads everything and tells nobody
        return _save(dict(new, **{k: state[k] for k in ("bosses", "study") if k in state}))  # or the alarms think last night failed
    try:
        tell_bosses(boss_note(s, now))
        new["bosses"] = tonight
    except Exception as error:
        new["bosses"] = state.get("bosses", "")
        print("Results Analyst: the bosses were not told (%s)" % type(error).__name__)
    try:  # the Results Analyst (cloud, 9:30 PM) studies these and writes the one report in #research (owner, 2026-12-31)
        tell_analyst(tonight, numbers(posts, s, now), ok)
        new["study"] = tonight
    except Exception as error:
        new["study"] = state.get("study", "")
        print("Results Analyst: the numbers did not reach the lesson book (%s)" % type(error).__name__)
    _save(new)  # saved before the message: a lost save can never send the report twice
    if new["study"] == tonight:
        return print("Results Analyst: numbers handed over.")
    bot.call("POST", "/channels/%s/messages" % bot.RESEARCH, {"content": report(s, now, ok)[:1900], "allowed_mentions": {"parse": []}})
    print("Results Analyst: report sent.")


def _save(new):
    import saveflag
    dump = lambda d: json.dumps(d, indent=1, ensure_ascii=False)
    saveflag.push_json("data/score_keeper.json", lambda old: new, "Results Analyst: night saved", dump)
    with open(FILE, "w", encoding="utf-8") as h:
        h.write(dump(new))


if __name__ == "__main__" and "--show" in sys.argv:  # on the Mac only, with the keys in the environment
    if os.environ.get("GITHUB_ACTIONS"):
        sys.exit("never on GitHub: the logs are public")
    _now = datetime.now(timezone.utc)
    _posts, _ok = collect(_now)
    _s = study(_posts, _now)
    print(report(_s, _now, _ok), "\n\nBOSSES:", boss_note(_s, _now), "\n\nLEARNED:", json.dumps(_s["learned"]), "\nREAD:", list(_ok), len(_posts))
