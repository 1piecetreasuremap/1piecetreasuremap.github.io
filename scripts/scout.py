"""Scout: what is working in the niche right now (owner, 2026-12-21: "this is really important").

Runs inside the bot on GitHub every 4 hours (free, no Mac, no Claude credit) and keeps one feed that every tab,
sub-agent and the bot itself can read: data/scout_feed.json.

- YouTube: the most-viewed One Piece TCG / Yu-Gi-Oh! Shorts of the last 14 days (official YouTube key, one search per
  run, about 600 of the 10,000 free daily units), with views, likes, comments, views a day, "beats the channel"
  score (views / subscribers), hidden tags, title and the hashtags in the description.
- TikTok / Instagram: single public links put in data/scout_inbox.json (by the cloud Claude scout, or the owner's
  reels from the Mac; the bot never writes that file). Read with yt-dlp, no login ever. A link that can't be read stays "failed" with the reason.
- Summary per game: hashtags, tags and title words the winners share (only ones used by 3+ different creators).

Inspiration only: nothing here is copied or re-uploaded. Never logs in anywhere.
"""
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
FEED = os.path.join(DATA, "scout_feed.json")
INBOX = os.path.join(DATA, "scout_inbox.json")
OWNER_LINKS = os.path.join(os.path.dirname(INBOX), "owner_links.json")
EVERY_H = 4
KEEP_DAYS = 30
# one query per run, in turn (each comes round about every 2.5 days)
QUERIES = [("op", "one piece tcg"), ("ygo", "yugioh"), ("op", "optcg deck"), ("ygo", "yugioh deck"),
           ("op", "one piece card game pull"), ("ygo", "yugioh pack opening"), ("op", "one piece tcg ruling"),
           ("ygo", "yugioh ruling"), ("op", "one piece card prices"), ("ygo", "yugioh card prices")]
GENERIC = {"fyp", "foryou", "foryoupage", "viral", "shorts", "short", "youtubeshorts", "reels", "reel", "explore",
           "trending", "tiktok", "fy", "xyzbca", "instagram", "subscribe", "like", "follow", "ytshorts", "viralvideo",
           "fypシ", "explorepage", "tcg", "anime", "manga"}



EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")


def _clean_desc(text):
    """Other creators' emails are never stored (2026-12-21: one in a description blocked publishing)."""
    return EMAIL.sub("[email]", text)

def _now():
    return datetime.now(timezone.utc)


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as h:
            return json.load(h)
    except (FileNotFoundError, ValueError):
        return default


def _write(path, data):
    text = _clean_desc(json.dumps(data, ensure_ascii=False, indent=1))  # old saved items cleaned too
    with open(path + ".tmp", "w", encoding="utf-8") as h:
        h.write(text)
    os.replace(path + ".tmp", path)


def _game(text, default):
    t = text.lower()
    if "yu-gi-oh" in t or "yugioh" in t or "ygo" in t:
        return "ygo"
    if "one piece" in t or "optcg" in t or "onepiece" in t:
        return "op"
    return default


def hashtags(text):
    return [h.lower() for h in re.findall(r"#(\w+)", text or "", re.U) if h.lower() not in GENERIC and len(h) > 2]


OTHER = re.compile(r"pok[eé]mon|\bmtg\b|magic the gathering|lorcana|digimon|dragon ?ball|flesh and blood|star wars unlimited|weiss", re.I)
ADS = re.compile(r"link in (my )?bio|use code|discount|giveaway|\bshop\b|merch|slippers|hoodie|t-?shirt", re.I)
KEY = {"op": re.compile(r"one ?piece|optcg|\bop-?\d\d|\bst-?\d\d|\beb-?\d\d", re.I),
       "ygo": re.compile(r"yu-?gi-?oh|\bygo\b|\bmaster duel\b", re.I)}


def on_topic(v):
    """Owner, 2026-12-21: filter out off-topic videos (other card games, ads/merch). The title must name our game;
    a title about another game or an ad/merch line is out."""
    title = v.get("title", "")
    if ADS.search(title + " " + v.get("description", "")[:200]):
        return False
    if OTHER.search(title) and not KEY[v.get("game", "op")].search(title.split("#")[0]):
        return False
    return bool(KEY[v.get("game", "op")].search(" ".join([title, v.get("description", ""), " ".join(v.get("tags", []))])))


def _score(v):
    """Views / followers: 3+ means it beat the channel's usual reach. Small channels count from 1,000 followers."""
    return round(v.get("views", 0) / max(v.get("followers") or 0, 1000), 2)


def _youtube(feed, now):
    import youtube
    token = youtube._token()
    if not token:
        return "no YouTube key"
    i = feed.get("query_turn", 0) % len(QUERIES)
    game, query = QUERIES[i]
    after = (now - timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = youtube._api(token, "GET", "search", part="snippet", q=query, type="video", videoDuration="short",
                         order="viewCount", publishedAfter=after, maxResults=25).get("items", [])
    ids = [x["id"]["videoId"] for x in found if x.get("id", {}).get("videoId")]
    if not ids:
        feed["query_turn"] = i + 1
        return "no results for " + query
    vids = youtube._api(token, "GET", "videos", part="snippet,statistics", id=",".join(ids)).get("items", [])
    chans = {c["id"]: int(c["statistics"].get("subscriberCount", 0) or 0) for c in youtube._api(
        token, "GET", "channels", part="statistics", id=",".join({v["snippet"]["channelId"] for v in vids})).get("items", [])}
    items = feed.setdefault("items", {})
    for v in vids:
        sn, st = v["snippet"], v.get("statistics", {})
        key = "yt:" + v["id"]
        items[key] = {
            "platform": "youtube", "url": "https://youtube.com/shorts/" + v["id"], "game": _game(sn["title"] + " " + sn.get("description", ""), game),
            "query": query, "title": sn["title"], "creator": sn["channelTitle"], "creator_id": sn["channelId"],
            "posted": sn["publishedAt"], "views": int(st.get("viewCount", 0) or 0), "likes": int(st.get("likeCount", 0) or 0),
            "comments": int(st.get("commentCount", 0) or 0), "followers": chans.get(sn["channelId"], 0),
            "tags": [t.lower() for t in sn.get("tags", [])][:30], "hashtags": hashtags(sn.get("description", "") + " " + sn["title"]),
            "description": _clean_desc(sn.get("description") or "")[:400], "seen": now.isoformat(timespec="minutes")}
    feed["query_turn"] = i + 1
    return "%s: %d videos" % (query, len(vids))


def _ytdlp():
    try:
        subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], check=True, capture_output=True, timeout=20)
    except Exception:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "yt-dlp[default,curl-cffi]"],
                       capture_output=True, timeout=120)


def _first_words(d):
    """The first words said in the video (its hook), when the site offers captions. Short on purpose: a study note, not a copy."""
    try:
        subs = d.get("subtitles") or d.get("automatic_captions") or {}
        lang = next((k for k in subs if k.lower().startswith("en")), None)
        sub = next((s for s in subs.get(lang, []) if s.get("ext") == "vtt"), None)
        if not sub:
            return ""
        raw = sub.get("data") or urllib.request.urlopen(sub["url"], timeout=15).read().decode("utf-8", "replace")
        lines = [re.sub(r"<[^>]+>", "", l).strip() for l in raw.splitlines() if l.strip() and "-->" not in l and not re.match(r"WEBVTT|Kind:|Language:|\d+$", l)]
        return " ".join(dict.fromkeys(lines))[:200]
    except Exception:
        return ""


def _links(feed, now, most=3):
    """Single TikTok / Instagram / YouTube links from the inbox (no login, no cookies, ever). Only the cloud scout and
    the Mac write data/scout_inbox.json; the bot keeps each link's status in the feed ("links"), so the two never clash."""
    inbox = _read(INBOX, [])
    seen = feed.setdefault("links", {})
    # links the owner drops in Mission Control (2026-12-22) go first; only Cloudflare writes data/owner_links.json
    mine = [{"url": x["url"], "mine": True} for x in _read(OWNER_LINKS, {}).get("links", []) if x.get("url")]
    todo = [x for x in mine + inbox if isinstance(x, dict) and x.get("url") and not seen.get(x["url"], {}).get("done")
            and seen.get(x["url"], {}).get("tries", 0) < 3][:most]
    if not todo:
        return "inbox empty"
    _ytdlp()
    items, said = feed.setdefault("items", {}), []
    for x in todo:
        st = seen.setdefault(x["url"], {})
        st["tries"] = st.get("tries", 0) + 1
        try:
            r = subprocess.run([sys.executable, "-m", "yt_dlp", "-J", "--no-warnings", "--skip-download", x["url"]],
                               capture_output=True, text=True, timeout=40)
            d, err = (json.loads(r.stdout) if r.returncode == 0 else None), (r.stderr or "").strip()
        except Exception as e:
            d, err = None, type(e).__name__
        if not d:
            st["why"] = err.splitlines()[-1][:160] if err else "could not read"
            if st["tries"] >= 3:
                st["done"] = "failed"
            said.append("failed")
            continue
        plat = "tiktok" if "tiktok" in x["url"] else "instagram" if "instagram" in x["url"] else "youtube"
        text = d.get("description") or d.get("title") or ""
        posted = d.get("timestamp")
        if x.get("mine"):  # own shelf: never cleared by age, no creator name (public file)
            feed.setdefault("mine", {})[x["url"]] = {
                "title": _clean_desc(d.get("title") or "")[:150], "description": _clean_desc(text)[:400], "views": d.get("view_count") or 0,
                "likes": d.get("like_count") or 0, "comments": d.get("comment_count") or 0, "followers": d.get("channel_follower_count") or 0,
                "seconds": d.get("duration"), "hashtags": hashtags(text), "first_words": _first_words(d)}
            st["done"] = now.isoformat(timespec="minutes")
            said.append("ok")
            continue
        items["%s:%s" % (plat, d.get("id"))] = {
            "platform": plat, "url": x["url"], "game": _game(text, x.get("game", "op")), "title": (d.get("title") or "")[:150],
            "creator": d.get("uploader") or d.get("channel") or "", "posted": datetime.fromtimestamp(posted, timezone.utc).isoformat() if posted else "",
            "views": d.get("view_count") or 0, "likes": d.get("like_count") or 0, "comments": d.get("comment_count") or 0,
            "followers": d.get("channel_follower_count") or 0, "seconds": d.get("duration"), "tags": [t.lower() for t in d.get("tags") or []][:30],
            "hashtags": hashtags(text), "description": _clean_desc(text)[:400], "note": x.get("note", ""), "seen": now.isoformat(timespec="minutes")}
        st["done"] = now.isoformat(timespec="minutes")
        said.append("ok")
    return "links: " + ", ".join(said)


def _summary(feed, now):
    cut = now - timedelta(days=KEEP_DAYS)
    items = feed.get("items", {})
    for k in [k for k, v in items.items() if v.get("posted") and datetime.fromisoformat(v["posted"].replace("Z", "+00:00")) < cut]:
        del items[k]
    if len(items) > 500:
        for k in sorted(items, key=lambda k: items[k].get("views", 0))[:len(items) - 500]:
            del items[k]
    out = {}
    for game in ("op", "ygo"):
        rows = []
        for k, v in items.items():
            if v.get("game") != game or not on_topic(v):
                continue
            try:
                days = max((now - datetime.fromisoformat(v["posted"].replace("Z", "+00:00"))).total_seconds() / 86400, 0.5)
            except (KeyError, ValueError):
                days = 7
            v["per_day"] = int(v.get("views", 0) / days)
            v["beats"] = _score(v)
            rows.append((k, v))
        win = [r for r in rows if r[1].get("views", 0) >= 5000]
        win.sort(key=lambda r: (r[1]["beats"] >= 3, r[1]["per_day"]), reverse=True)
        top = win[:25]
        by = defaultdict(set)   # a tag counts only when 3+ DIFFERENT creators use it
        for _, v in top:
            for t in set(v.get("hashtags", [])):
                by["#" + t].add(v.get("creator"))
            for t in set(v.get("tags", [])):
                by["tag:" + t].add(v.get("creator"))
        tags = sorted(((t, len(c)) for t, c in by.items() if len(c) >= 3), key=lambda x: -x[1])
        stop = {"the", "a", "an", "of", "for", "to", "in", "on", "and", "or", "is", "this", "my", "i", "you", "your", "it", "with", "shorts", "one", "piece", "tcg", "onepiece", "onepiecetcg", "optcg",
                "yugioh", "yu-gi-oh", "ygo", "card", "cards", "game", "link", "bio", "new"}
        words = Counter(w for _, v in top for w in set(re.findall(r"[a-z0-9$%'-]+", v.get("title", "").lower())) if w not in stop and len(w) > 2)
        out[game] = {
            "winners": [{"key": k, **{f: v.get(f) for f in ("platform", "url", "title", "creator", "views", "per_day", "beats", "posted")}} for k, v in top[:12]],
            "hashtags": [t[1:] for t, n in tags if t.startswith("#")][:15],
            "tags": [t[4:] for t, n in tags if t.startswith("tag:")][:20],
            "title_words": [w for w, n in words.most_common(15) if n >= 3]}
    feed["summary"] = out


def run(force=False):
    now = _now()
    feed = _read(FEED, {})
    try:
        last = datetime.fromisoformat(feed.get("checked", "2000-01-01T00:00+00:00"))
    except ValueError:
        last = datetime(2000, 1, 1, tzinfo=timezone.utc)
    if not force and now - last < timedelta(hours=EVERY_H):
        return
    feed["note"] = ("Scout feed (scripts/scout.py, every 4 h on GitHub). Inspiration only, never copy. summary.<game> = what "
                    "the niche's winners share right now; items = every video seen (30 days). beats = views / followers.")
    ok = feed.setdefault("ok", {})
    for name, job in (("youtube", _youtube), ("links", _links)):
        try:
            print("Scout", name + ":", job(feed, now))
            ok[name] = now.isoformat(timespec="minutes")
        except Exception as e:   # a source being down must never stop the bot
            print("Scout %s will be tried again: %s" % (name, type(e).__name__))
    _summary(feed, now)
    feed["checked"] = now.isoformat(timespec="minutes")
    if os.environ.get("DRY_RUN") == "1":
        print(json.dumps(feed.get("summary", {}), ensure_ascii=False, indent=1)[:3000])
        return
    _write(FEED, feed)


def extra_tags(game, have, most=2):
    """Up to `most` trending niche hashtags (no #) not already in `have`, for the bot's captions and YouTube tags."""
    s = _read(FEED, {}).get("summary", {}).get(game, {})
    have = {h.lower().lstrip("#") for h in have}
    return [t for t in s.get("hashtags", []) if t not in have and re.fullmatch(r"[a-z0-9_]{3,30}", t)][:most]


def enrich(item):
    """Adds up to 2 trending niche hashtags (from the scout feed) to a queued post's caption, once, before its first
    platform post, so Instagram, Threads, YouTube and the kit texts all get the same caption (owner, 2026-12-21:
    the scout must shape tags and hashtags). Only hashtags 3+ different winning creators use; never generic ones."""
    if item.get("trend_tags") is not None or not item.get("caption"):
        return item
    cap = item["caption"]
    game = "ygo" if re.search(r"#yugioh|yu-gi-oh", cap, re.I) else "op"
    add = extra_tags(game, re.findall(r"#(\w+)", cap))
    item["trend_tags"] = add
    if add:
        lines = cap.rstrip().split("\n")
        tail = " ".join("#" + t for t in add)
        if lines[-1].lstrip().startswith("#"):
            lines[-1] = lines[-1].rstrip() + " " + tail
        else:
            lines.append(tail)
        new = "\n".join(lines)
        if len(new) <= 2200:
            item["caption"] = new
    return item


IDEAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "weekly", "ideas", "scout.md")


def weekly_note(now_ny):
    """Thursdays from 9 AM New York: the cloud scout's "## Top 3 ideas" go to #post-kit once (owner decides)."""
    if now_ny.weekday() != 3 or now_ny.hour < 9:
        return
    feed = _read(FEED, {})
    week = now_ny.strftime("%Y-%m-%d")
    if feed.get("noted") == week:
        return
    try:
        text = open(IDEAS, encoding="utf-8").read()
    except FileNotFoundError:
        return
    part = text.split("## Top 3 ideas", 1)
    if len(part) < 2:
        return
    ideas = part[1].split("\n## ", 1)[0].strip()
    import approved_ideas
    import bot
    import social
    # no YouTube links on Discord (owner, 2026-12-24); they stay in scout.md
    ideas = re.sub(r"[ \t]*(?:Proof:[ \t]*)?<?https?://(?:[\w-]+\.)*(?:youtube\.com|youtu\.be)/[^\s)>]*>?", "", ideas)
    text = ("🔭 **Scout: top 3 ideas this week** (tap Make and you get a sample first; nothing posts until you say Use it)\n" + ideas)[:1900]
    bot.call("POST", "/channels/%s/messages" % social._kit_id(), {
        "content": text, "components": approved_ideas.scout_buttons(text, now_ny),
        "allowed_mentions": {"parse": []}})
    feed["noted"] = week
    _write(FEED, feed)

if __name__ == "__main__":
    run(force="--force" in sys.argv)
