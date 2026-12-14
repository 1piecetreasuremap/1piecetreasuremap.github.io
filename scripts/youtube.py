"""YouTube uploads (added 2026-12-07). Owner: "anything i do post for instagram it goes for youtube" and
"use the skills for the title and the description... keep checking them before every post within my niche".
Runs inside the bot on GitHub every 20 minutes. Every reel that went out on Instagram (the daily Market Watch
reels and the timed reels in data/scheduled_reels.json) is uploaded to the channel as a Short.
Before each upload it searches YouTube for the most-viewed Shorts of the last 30 days on the same topic and
picks the title that best follows the yt-package/yt-seo rules AND uses the words the top videos use.
Playlists follow the owner's own layout. Needs the YT_CLIENT_ID, YT_CLIENT_SECRET and YT_REFRESH_TOKEN secrets;
without them it does nothing. Nothing here needs the Mac."""
import html
import json
import os
import re
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import social

NY = ZoneInfo("America/New_York")
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
STATE = os.path.join(DATA, "youtube.json")
START = "2026-12-08"  # the owner uploaded everything before this by hand
API = "https://www.googleapis.com/youtube/v3/"
STOP = {"the", "a", "an", "of", "for", "to", "in", "on", "and", "or", "is", "are", "with", "your", "you", "my", "i",
        "this", "that", "it", "how", "what", "why", "shorts", "short", "new", "vs", "them", "now", "just", "day",
        "don't", "after", "before", "about", "all", "from", "but", "not", "can", "was", "has", "have", "get"}
VAGUE = {"amazing", "incredible", "insane", "crazy", "huge", "massive", "ultimate", "best", "powerful", "secret",
         "revolutionary", "mindblowing", "epic", "perfect", "complete", "everything"}


def _read(name, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as h:
            return json.load(h)
    except (FileNotFoundError, ValueError):
        return default


def _token():
    keys = [os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")]
    if not all(keys):
        return None
    body = urllib.parse.urlencode({"client_id": keys[0], "client_secret": keys[1], "refresh_token": keys[2],
                                   "grant_type": "refresh_token"}).encode()
    return json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", body, timeout=30))["access_token"]


def _api(token, method, path, body=None, **query):
    req = urllib.request.Request(API + path + "?" + urllib.parse.urlencode(query), method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def _words(t):
    return re.findall(r"[a-z0-9$%+.'-]+", t.lower())


def score(title, common=(), own=()):
    """The yt-package title rules (60-character desktop cut, a number/name/date, two caps words at most,
    no vague adjectives, subject in the first three words) plus the niche check: +6 for each word the
    top Shorts in the niche keep using, +3 for each word of the owner's own recent title style."""
    t, s = title.strip(), 100
    if len(t) > 100:
        return 0
    if t.endswith("…"):
        s -= 30  # a cut-off title reads as broken
    if len(t) > 60:
        s -= 14
    if len([w for w in t.split() if len(w) > 2 and w.isupper()]) > 2:
        s -= 14
    if any(w in VAGUE for w in _words(t)):
        s -= 14
    s += 4 if re.search(r"\d", t) else -14
    if not [w for w in _words(t)[:3] if w not in STOP]:
        s -= 14
    s += 6 * len(set(_words(t)) & set(common)) + 3 * len(set(_words(t)) & set(own))
    return s


def _common(titles, least=3):
    count = Counter(w for t in titles for w in set(_words(t)) if w not in STOP and len(w) > 2 and not w.startswith("#"))
    return [w for w, n in count.most_common(12) if n >= least]


def own_style(token):
    """Words the owner keeps using in their own last 15 titles (their way of titling)."""
    up = _api(token, "GET", "channels", part="contentDetails", mine="true")["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    items = _api(token, "GET", "playlistItems", part="snippet", playlistId=up, maxResults=15).get("items", [])
    return _common([html.unescape(i["snippet"]["title"]) for i in items])


def options(item):
    """Title choices: the reel's own title, the same with the game name added (people search the game),
    and for Market Watch the owner's wording (SURGES) next to the older one."""
    cap = item["caption"]
    ygo = "yu-gi-oh" in cap.lower() or "yugioh" in cap.lower()
    base = [t for t in (item.get("title"),) if t]
    if re.search(r"^[🟢🔴] ", cap, re.M) or not base:
        made = social.youtube_title(cap)
        base += [made, made.replace(" Just JUMPED ", " SURGES ")]
    out = set()
    for t in base:
        t = social.yt_fit(t)
        out.add(t)
        game = " | Yu-Gi-Oh!" if ygo else " | One Piece TCG"
        if "|" not in t and len(t + game) <= 60 and ("yu-gi-oh" if ygo else "one piece") not in t.lower():
            out.add(t + game)
    return out


def niche(token, query):
    """The most-viewed Shorts of the last 30 days for this topic, and the words they share."""
    after = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = _api(token, "GET", "search", part="snippet", q=query, type="video", videoDuration="short",
                 order="viewCount", publishedAfter=after, maxResults=15).get("items", [])
    titles = [html.unescape(i["snippet"]["title"]) for i in found]
    return titles, _common(titles)


def _topic(item):
    cap, label = item["caption"], item.get("label", "")
    game = "yugioh" if ("yu-gi-oh" in cap.lower() or "yugioh" in cap.lower()) else "one piece tcg"
    if "Market Watch" in label:
        return game + " card prices"
    if "Deck List" in label:
        return game + " deck list"
    if "Ruling" in label:
        return game + " ruling"
    if "Pack" in label or "Opening" in label:
        return game + " pack opening"
    if "Mail" in label:
        return game + " mail day"
    return game


def playlist_for(item):
    """The owner's own layout: Market Watch → '<game> Market Moves', rulings → 'Rulings',
    other One Piece videos → 'One Piece', other Yu-Gi-Oh! videos → no playlist."""
    cap, label = item["caption"].lower(), item.get("label", "")
    ygo = "yu-gi-oh" in cap or "yugioh" in cap
    if "Market Watch" in label:
        return "Yu-Gi-Oh! Market Moves" if ygo else "One Piece Market Moves"
    if "Ruling" in label:
        return "Rulings"
    return None if ygo else "One Piece"


def pending():
    """Reels already live on Instagram that are not on YouTube yet."""
    done, out = _read("youtube.json", {}).get("uploaded", {}), []
    reel = _read("reel.json", {})
    for part in (reel, reel.get("ygo", {})):
        y = part.get("youtube")
        if y and y["day"] >= START and part.get("done", {}).get("ig") == y["day"]:
            out.append(dict(y, key=y["url"].rsplit("/", 1)[-1]))
    for item in _read("scheduled_reels.json", []):
        # duels never go to YouTube (owner, 2026-12-14, after Part 1 was blocked for the anime's audio: "never do it again")
        if item.get("no_youtube") or item.get("label", "").startswith("Duel"):
            continue
        if item["at"][:10] >= START and item.get("done", {}).get("ig"):
            out.append(dict(item, key=item["url"].rsplit("/", 1)[-1]))
    return [i for i in out if i["key"] not in done]


def describe(title, caption):
    """yt-seo rules via social.youtube_text: two search-facing lines first, then the caption, then tags."""
    text = social.youtube_text(title, caption)
    body, _, tags = text.partition("\n\nTags: ")
    return body.split("\n\n", 1)[1] if "\n\n" in body else body, [t for t in tags.split(", ") if t][:15]


def upload(token, item, state):
    topic = _topic(item)
    top, common = niche(token, topic)
    own = own_style(token)
    title = max(sorted(options(item)), key=lambda t: score(t, common, own))
    description, tags = describe(title, item["caption"])
    with urllib.request.urlopen(item.get("ig_url") or item["url"], timeout=120) as r:
        video = r.read()
    meta = {"snippet": {"title": title, "description": description[:4900], "tags": tags, "categoryId": "20"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
    start = urllib.request.Request("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                                   data=json.dumps(meta).encode(), method="POST",
                                   headers={"Authorization": "Bearer " + token, "Content-Type": "application/json",
                                            "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(len(video))})
    with urllib.request.urlopen(start, timeout=60) as r:
        where = r.headers["Location"]
    put = urllib.request.Request(where, data=video, method="PUT", headers={"Content-Type": "video/mp4"})
    with urllib.request.urlopen(put, timeout=300) as r:
        made = json.load(r)
    vid, privacy = made["id"], made.get("status", {}).get("privacyStatus")
    name = playlist_for(item)
    if name:
        lists = _api(token, "GET", "playlists", part="snippet", mine="true", maxResults=50).get("items", [])
        pid = next((p["id"] for p in lists if p["snippet"]["title"] == name), None)
        if pid:
            _api(token, "POST", "playlistItems", {"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": vid}}}, part="snippet")
    state.setdefault("uploaded", {})[item["key"]] = vid
    state["log"] = (state.get("log", []) + [{"at": datetime.now(NY).strftime("%Y-%m-%d %H:%M"), "video": vid, "title": title,
                    "playlist": name, "privacy": privacy, "searched": topic, "niche_words": common, "own_words": own}])[-40:]
    return vid, title, name, privacy


def run():
    state = _read("youtube.json", {})
    today = datetime.now(NY).strftime("%Y-%m-%d")
    if state.get("checked") != today:  # once a day: are the YouTube keys still working? (shown by Social Agent/smoke)
        try:
            token = _token()
            ok = bool(token) and bool(_api(token, "GET", "channels", part="id", mine="true").get("items"))
            state["connected"] = "yes" if ok else ("no keys" if token is None else "no channel")
        except Exception as error:
            state["connected"] = "error: %s" % type(error).__name__
        state["checked"] = today
        with open(STATE, "w", encoding="utf-8") as h:
            json.dump(state, h, indent=1, ensure_ascii=False)
    items = pending()
    if not items:
        return
    token = _token()
    if not token:
        return
    import bot
    item = items[0]  # one per run keeps the bot inside its 10 minutes
    try:
        vid, title, name, privacy = upload(token, item, state)
        note = "" if privacy == "public" else (" · ⚠️ YouTube made it **%s** (the app is waiting for YouTube's API review): "
                                               "please switch it to Public in YouTube Studio" % privacy)
        bot.call("POST", "/channels/%s/messages" % social._kit_id(), {
            "content": "▶️ **On YouTube** · %s%s\nhttps://youtu.be/%s%s" % (title, " · playlist: " + name if name else "", vid, note),
            "allowed_mentions": {"parse": []}})
        print("YouTube: uploaded %s" % item["key"])
    except Exception as error:
        tries = state.setdefault("tries", {})
        tries[item["key"]] = tries.get(item["key"], 0) + 1
        if tries[item["key"]] >= 3:
            state.setdefault("uploaded", {})[item["key"]] = "failed"
            bot.call("POST", "/channels/%s/messages" % social._kit_id(), {
                "content": "⚠️ YouTube: \"%s\" failed 3 times (%s). Tell the Social Agent in Claude." % (item.get("label", item["key"]), type(error).__name__),
                "allowed_mentions": {"parse": []}})
        print("YouTube: %s" % type(error).__name__)
    with open(STATE, "w", encoding="utf-8") as h:
        json.dump(state, h, indent=1, ensure_ascii=False)
