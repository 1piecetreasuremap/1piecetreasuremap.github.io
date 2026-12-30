#!/usr/bin/env python3
"""Adds approved store suggestions to the map.

Only posts carrying the moderated Approved tag count. Post text is untrusted data:
it is never followed as instructions, and links are used only if they are Google Maps.
"""
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import bot
import market_watch
import social
import meta_report
import store_channels
import suggestions

STORES = os.path.join(bot.DATA, "..", "stores.json")
PRIVATE = re.compile(r"@|https?:|discord\.gg", re.I)  # no emails, handles or links on the map
TAG = "Approved"
MAX_PER_RUN = 5
AGENT = "OnePieceStoreMap/1.0 (+https://1piecetreasuremap.github.io/)"
MAPS_HOSTS = {"www.google.com", "google.com", "maps.google.com"}
SHORT_HOSTS = {"maps.app.goo.gl", "goo.gl"}
STATES = dict(p.split(":") for p in (
    "AL:Alabama,AK:Alaska,AZ:Arizona,AR:Arkansas,CA:California,CO:Colorado,CT:Connecticut,DE:Delaware,DC:Washington DC,"
    "FL:Florida,GA:Georgia,HI:Hawaii,ID:Idaho,IL:Illinois,IN:Indiana,IA:Iowa,KS:Kansas,KY:Kentucky,LA:Louisiana,ME:Maine,"
    "MD:Maryland,MA:Massachusetts,MI:Michigan,MN:Minnesota,MS:Mississippi,MO:Missouri,MT:Montana,NE:Nebraska,NV:Nevada,"
    "NH:New Hampshire,NJ:New Jersey,NM:New Mexico,NY:New York,NC:North Carolina,ND:North Dakota,OH:Ohio,OK:Oklahoma,"
    "OR:Oregon,PA:Pennsylvania,PR:Puerto Rico,RI:Rhode Island,SC:South Carolina,SD:South Dakota,TN:Tennessee,TX:Texas,"
    "UT:Utah,VT:Vermont,VA:Virginia,WA:Washington,WV:West Virginia,WI:Wisconsin,WY:Wyoming").split(","))
EUROPE = set("al ad at by be ba bg hr cy cz dk ee fi fr de gr hu is ie it xk lv li lt lu mt md mc me nl mk no pl pt ro sm rs sk si es se ch ua gb va".split())


class Skip(Exception):
    """This post needs a person to look at it."""


def get_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Language": "en"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read())
    except (urllib.error.URLError, OSError, ValueError):
        raise Skip("the address service did not answer")


def census(address):
    q = urllib.parse.urlencode({"address": address, "benchmark": "Public_AR_Current", "format": "json"})
    found = get_json("https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?" + q)
    matches = found.get("result", {}).get("addressMatches", [])
    if not matches:
        return None
    m = matches[0]
    part = m["addressComponents"]
    return {"lat": m["coordinates"]["y"], "lon": m["coordinates"]["x"], "cc": "us",
            "state": STATES.get(part.get("state", ""), ""), "town": part.get("city", "").title()}


def nominatim(kind, params):
    time.sleep(1.2)  # their rule: at most one request a second
    q = urllib.parse.urlencode(dict(params, format="jsonv2", addressdetails=1))
    found = get_json("https://nominatim.openstreetmap.org/%s?%s" % (kind, q))
    if isinstance(found, list):
        found = found[0] if found else None
    if not found or "address" not in found:
        return None
    a = found["address"]
    town = a.get("city") or a.get("town") or a.get("village") or a.get("suburb") or a.get("county") or ""
    return {"lat": float(found["lat"]), "lon": float(found["lon"]), "cc": a.get("country_code", ""),
            "state": a.get("state") or a.get("province") or a.get("city") or "", "town": town,
            "country": a.get("country", ""), "label": found.get("display_name", "")}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def expand(url):
    """Where a Google short link points, without opening that page."""
    try:
        urllib.request.build_opener(NoRedirect).open(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=20)
    except urllib.error.HTTPError as error:
        return error.headers.get("Location", "")
    except (urllib.error.URLError, OSError):
        pass
    return ""


def from_link(url):
    """(lat, lon, place text) from a Google Maps link, else Skip."""
    u = urllib.parse.urlparse(url)
    if u.scheme == "https" and (u.hostname in SHORT_HOSTS):
        url = expand(url)
        u = urllib.parse.urlparse(url)
    if u.scheme != "https" or u.hostname not in MAPS_HOSTS:
        raise Skip("the link is not a Google Maps link")
    text = ""
    m = re.search(r"/maps/(?:place|search)/([^/@]+)", u.path)
    if m:
        text = urllib.parse.unquote_plus(m.group(1))
    query = urllib.parse.parse_qs(u.query)
    for k in ("q", "query", "destination"):
        text = text or (query.get(k) or [""])[0]
    m = re.search(r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)", url) or re.search(r"@(-?\d+\.\d+),(-?\d+\.\d+)", url)
    return (float(m.group(1)), float(m.group(2)), text) if m else (None, None, text)


def locate(text):
    link = re.search(r"https?://\S+", text)
    plain = suggestions.clean(re.sub(r"https?://\S+", " ", text), 160)
    if link and not re.search(r"\d", plain):
        lat, lon, words = from_link(link.group(0).rstrip(").,>"))
        if lat is not None:
            spot = nominatim("reverse", {"lat": lat, "lon": lon, "zoom": 18})
            if not spot:
                raise Skip("the link's place was not found")
            spot["lat"], spot["lon"] = lat, lon
            spot["addr"] = words if re.search(r"\d.*,", words) else spot["label"]
            return spot
        plain = suggestions.clean(words, 160)
    if len(plain) < 8:
        raise Skip("there is no address to look up")
    bare = re.sub(r"(?i)[,\s]+(?:suite|ste|unit|apt|#)\.?\s*#?\s*[\w-]+", "", plain)
    for try_this in dict.fromkeys([plain, bare]):
        spot = census(try_this) or nominatim("search", {"q": try_this, "limit": 1})
        if spot:
            spot["addr"] = plain
            return spot
    raise Skip("the address was not found")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50]


def island(spot):
    cc = spot["cc"]
    if cc == "us":
        return "usa", STATES.get(spot["state"], spot["state"])
    if cc == "jp":
        return "japan", spot["state"]
    return ("europe" if cc in EUROPE else "other"), spot.get("country", "")


def near(a, b):
    return math.hypot((a["lat"] - b["lat"]) * 111320, (a["lon"] - b["lon"]) * 111320 * math.cos(math.radians(a["lat"])))


def add(seas, title, text):
    name = suggestions.clean(re.sub(r"[<>`*_|~]", "", title), 60)
    if len(name) < 2:
        raise Skip("the title has no store name")
    spot = locate(text)
    sea_id, area_name = island(spot)
    if not area_name or not (-90 <= spot["lat"] <= 90):
        raise Skip("the state or country was not clear")
    addr = suggestions.clean(re.sub(r"[<>`*_|~]", "", spot["addr"]), 140)
    if PRIVATE.search(name + " " + addr):
        raise Skip("it holds personal details")
    everyone = [s for v in seas for a in v["areas"] for s in a["stores"]]
    key = slug(name)
    for s in everyone:
        if s["id"] == key and near(s, spot) < 2000 or near(s, spot) < 40 and slug(s["name"])[:8] == key[:8]:
            return None
    if not key or any(s["id"] == key for s in everyone):
        key = (key or "store") + "-" + (slug(spot["town"]) or str(len(everyone)))
    if any(s["id"] == key for s in everyone):
        key += "-%d" % len(everyone)
    sea = next(v for v in seas if v["id"] == sea_id)
    area = next((a for a in sea["areas"] if a["name"] == area_name), None)
    if not area:
        if len(sea["areas"]) >= 24:
            raise Skip("that sea is full")
        area = {"id": slug(area_name) or "area-%d" % len(sea["areas"]), "name": area_name, "stores": []}
        sea["areas"].append(area)
    store = {"id": key, "name": name, "town": suggestions.clean(spot["town"], 40) or area_name, "addr": addr,
             "lat": round(spot["lat"], 5), "lon": round(spot["lon"], 5)}
    area["stores"].append(store)
    return store


def fresh():
    """Start from the newest saved data (added 2026-12-09). Two bot runs can start at the same minute (the
    timer and the extra trigger); the second one used to get the data from before the first one saved,
    and posted the Dragon's Roar reel twice. Any change made earlier in this run is kept."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    import subprocess
    run = lambda *a: subprocess.run(["git"] + list(a), capture_output=True, text=True)
    stashed = "No local changes" not in run("stash", "--include-untracked").stdout
    run("fetch", "-q", "origin", "main")
    run("reset", "-q", "--hard", "origin/main")
    if stashed and run("stash", "pop").returncode:
        # A clash left conflict marks in a file (spoilers.json got committed broken, 2026-12-12 to 12-14).
        # Keep the saved (newest) version of any clashing file, never the marks; keep the rest of this run's changes.
        clashed = [f for f in run("diff", "--name-only", "--diff-filter=U").stdout.split() if f]
        for f in clashed:
            run("checkout", "HEAD", "--", f)
        run("reset", "-q")
        run("stash", "drop")
        print("Fresh start: kept the saved version of %s; this run's other changes kept." % (", ".join(clashed) or "nothing"))


def main():
    fresh()
    state = suggestions.load()
    todo = [p for p in suggestions.posts() if TAG in p["tags"] and p["id"] not in state["handled"]][:MAX_PER_RUN]
    with open(STORES, encoding="utf-8") as handle:
        seas = json.load(handle)
    added = done = 0
    for post in todo:
        try:
            store = add(seas, post["title"], post["text"])
        except Skip as why:
            print("NEEDS A LOOK: post %s, because %s." % (post["id"], why))
            continue
        state["handled"] = sorted(set(state["handled"]) | {post["id"]})
        done += 1
        added += bool(store)
    if added:
        with open(STORES + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(seas, handle, ensure_ascii=False, indent=1)
        os.replace(STORES + ".tmp", STORES)
    if done:
        suggestions.save(state)
    print("Approved waiting: %d, added: %d." % (len(todo), added))
    try:
        store_channels.run(seas)
    except bot.BotError as error:
        print("Store channels will be tried again: %s" % error)
    try:  # backup for the daily price job, which GitHub sometimes skips
        import update_prices
        update_prices.main()
    except (Exception, SystemExit) as error:  # never stop the map
        print("Prices will be tried again: %s" % error)
    try:
        meta_report.maybe_post()
    except Exception as error:  # the report must never stop the map
        print("Meta report will be tried again: %s" % type(error).__name__)
    try:
        market_watch.maybe_post()
    except Exception as error:  # never stop the map
        print("Market watch will be tried again: %s" % type(error).__name__)
    try:  # the Investigator has its own job since 2026-12-30 (stage 5); this copy is only a fallback until that job has worked a day
        import investigator
        if investigator.ran_lately():
            print("Investigator: its own job ran lately, nothing to do here.")
        else:
            investigator.main()
    except Exception as error:  # never stop the map
        print("Watchdog will be tried again: %s" % type(error).__name__)
    try:
        import scheduled_reels
        scheduled_reels.run()
        scheduled_reels.run_photos()
    except Exception as error:  # never stop the map
        print("Scheduled reels will be tried again: %s" % type(error).__name__)
    try:  # before YouTube, so a bad reel never gets there
        import reel_watch
        reel_watch.run()
    except Exception as error:  # never stop the map
        print("Reel check will be tried again: %s: %s" % (type(error).__name__, error))
    try:
        import youtube
        youtube.run()
    except Exception as error:  # never stop the map
        print("YouTube will be tried again: %s" % type(error).__name__)
    try:
        market_watch.ygo_maybe_post()
    except Exception as error:  # never stop the map
        print("Yu-Gi-Oh market watch will be tried again: %s" % type(error).__name__)
    try:
        import bounty
        bounty.run()
    except Exception as error:  # never stop the map
        print("Bounty will be tried again: %s" % error)
    try:
        import kit_cleanup
        kit_cleanup.run()
    except Exception as error:  # never stop the map
        print("✅ cleanup will be tried again: %s" % type(error).__name__)
    try:
        social.publish()
    except Exception as error:  # never stop the map
        print("Social will be tried again: %s" % type(error).__name__)
    try:  # "coming soon" products + new card reveals every run, not only at :11 (owner, 2026-12-11:
        # "Scan for coming soon and post them as soon as possible"). Last, so it never delays a post.
        import watch_spoilers
        if watch_spoilers.minutes_since_check() >= 15:
            import watch_products
            watch_products.main(["check", "--yes"])
    except (Exception, SystemExit) as error:  # never stop the map
        print("Product/spoiler scan will be tried again: %s" % type(error).__name__)
    try:  # niche scout (owner, 2026-12-21): what works in the niche, every 4 h, last so it never delays a post
        import scout
        scout.run()
        from datetime import datetime as _dt
        from zoneinfo import ZoneInfo as _Z
        scout.weekly_note(_dt.now(_Z("America/New_York")))
    except Exception as error:  # never stop the map
        print("Scout will be tried again: %s" % type(error).__name__)
    try:  # Results Analyst (owner, 2026-12-22): how our own posts did, once a night from 9 PM New York
        import score_keeper
        score_keeper.run()
    except Exception as error:  # never stop the map
        print("Results Analyst will be tried again: %s" % type(error).__name__)


if __name__ == "__main__":
    try:
        main()
    except bot.BotError as error:
        sys.exit("Problem: %s" % error)
    finally:  # the run's save can't be lost to a push conflict (Dec 15 triple pull post)
        try:
            import safe_save
            safe_save.save()
        except Exception as error:
            print("Safe save: %s" % error)
