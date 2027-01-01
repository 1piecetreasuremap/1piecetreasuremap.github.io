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
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import social
import title_check

NY = ZoneInfo("America/New_York")
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
STATE = os.path.join(DATA, "youtube.json")
START = "2026-12-08"  # the owner uploaded everything before this by hand
API = "https://www.googleapis.com/youtube/v3/"
STOP = {"the", "a", "an", "of", "for", "to", "in", "on", "and", "or", "is", "are", "with", "your", "you", "my", "i",
        "this", "that", "it", "how", "what", "why", "shorts", "short", "new", "vs", "them", "now", "just", "day",
        "don't", "after", "before", "about", "all", "from", "but", "not", "can", "was", "has", "have", "get"}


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
    """The yt-package kit's own title checker (title_check.py, copied from the kit unchanged) plus the niche
    check: +6 for each word the top Shorts in the niche keep using, +3 for each word of the owner's own
    recent title style. A cut-off title (ending in ...) loses 30: it reads as broken."""
    t = title.strip()
    if len(t) > 100:
        return 0
    s = title_check.check(t)["score"]
    if t.endswith("\u2026"):
        s -= 30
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
    """The title written for this reel wins (owner, 2026-12-24: no more "<card> SURGES", hashtags back in the titles).
    Title choices: the reel's own title, the same with the game name added (people search the game),
    and for Market Watch the owner's wording (SURGES) next to the older one."""
    cap = item["caption"]
    ygo = "yu-gi-oh" in cap.lower() or "yugioh" in cap.lower()
    if item.get("yt_title"):
        return {item["yt_title"]}
    if "Market Watch" in item.get("label", ""):
        import captions
        rows = captions.moves(cap)
        if rows:
            if "#" in (item.get("title") or ""):
                return {item["title"]}  # made with the reel (captions.market_title), never one used before
            return {captions.market_title(rows, "ygo" if ygo else "op")}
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
    if is_ruling(item):
        return game + " ruling"
    if "Pack" in label or "Opening" in label:
        return game + " pack opening"
    if "Mail" in label:
        return game + " mail day"
    return game


def is_ruling(item):
    """Every ruling video, whatever its series is called (Dec 22: "Read It Again: Ashed Prosperity" missed the Rulings playlist)."""
    return bool(re.search(r"ruling|read it again", item.get("label", "") + " " + (item.get("title") or ""), re.I)
                or re.search(r"#\w*rulings?\b", item["caption"] + " " + (item.get("as_made") or ""), re.I))


def playlist_for(item):
    """The owner's own layout: Market Watch → '<game> Market Moves', rulings → 'Rulings',
    Yu-Gi-Oh! quiz + Yu-Gi-Oh! starter decks → 'Yu-Gi-Oh!',
    other One Piece videos → 'One Piece', other Yu-Gi-Oh! videos → no playlist."""
    cap, label = item["caption"].lower(), item.get("label", "")
    ygo = "yu-gi-oh" in cap or "yugioh" in cap
    if "Market Watch" in label:
        return "Yu-Gi-Oh! Market Moves" if ygo else "One Piece Market Moves"
    if is_ruling(item):
        return "Rulings"
    if label.startswith("Quiz: Yu-Gi-Oh!"):  # owner, 2026-12-26: the Yu-Gi-Oh! quiz goes to playlist "Yu-Gi-Oh!"
        return "Yu-Gi-Oh!"
    if label.endswith("(Yu-Gi-Oh! starter)"):  # owner, 2026-12-27: Yu-Gi-Oh! starter decks go to playlist "Yu-Gi-Oh!" too
        return "Yu-Gi-Oh!"
    return None if ygo else "One Piece"


def pending():
    """Reels already live on Instagram that are not on YouTube yet."""
    done, out = _read("youtube.json", {}).get("uploaded", {}), []
    reel = _read("reel.json", {})
    for part in (reel, reel.get("ygo", {})):
        y = part.get("youtube")
        if any((part.get("pulled") or {}).get(k) for k in ("open", "dead")):  # taken down (reel_watch.py)
            continue
        if BY_HAND_ALL and y and part.get("done", {}).get("kit") != y["day"]:
            continue  # its post in the kit comes first, YouTube's texts join it (2027-01-01: they came 27 min early and got a line of their own)
        if y and y["day"] >= START and part.get("done", {}).get("ig") == y["day"]:
            out.append(dict(y, key=y["url"].rsplit("/", 1)[-1]))
    for item in _read("scheduled_reels.json", []):
        # duels never go to YouTube (owner, 2026-12-14, after Part 1 was blocked for the anime's audio: "never do it again")
        if any((item.get("pulled") or {}).get(k) for k in ("open", "dead")):  # taken down (reel_watch.py)
            continue
        if item.get("no_youtube") or item.get("label", "").startswith("Duel"):
            continue
        if item.get("yt_after") and datetime.now(NY).strftime("%Y-%m-%d %H:%M") < item["yt_after"]:
            continue  # waits for a day with room in YouTube's daily limit (100 uploads a day since June 2026)
        if BY_HAND_ALL and not item.get("done", {}).get("kit"):
            continue  # the same: first its post in the kit, then YouTube
        if item["at"][:10] >= START and item.get("done", {}).get("ig"):
            out.append(dict(item, key=item["url"].rsplit("/", 1)[-1]))
    return [i for i in out if i["key"] not in done]


def describe(title, caption):
    """yt-seo rules via social.youtube_text: two search-facing lines first, then the caption, then tags."""
    text = social.youtube_text(title, social.no_credit(caption))
    body, _, tags = text.partition("\n\nTags: ")
    tags = [t for t in tags.split(", ") if t]
    try:  # tags the niche's winning Shorts share right now (scout feed, owner 2026-12-21), after our own
        import scout
        game = "ygo" if ("yu-gi-oh" in caption.lower() or "yugioh" in caption.lower()) else "op"
        for t in scout._read(scout.FEED, {}).get("summary", {}).get(game, {}).get("tags", []):
            if len(tags) >= 15:
                break
            if t not in tags and len(t) <= 30:
                tags.append(t)
    except Exception:
        pass
    return body.split("\n\n", 1)[1] if "\n\n" in body else body, tags[:15]


PRIVACY = "unlisted"  # owner, 2026-12-24: "make it unlisted and I will make it public myself" ("public" = visible at once)


def _thumb(token, vid, url):
    """A long video's own thumbnail (owner, 2026-12-24: "a great thumbnail for the long version")."""
    with urllib.request.urlopen(url, timeout=60) as r:
        pic = r.read()
    req = urllib.request.Request("https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId=" + vid, data=pic, method="POST",
                                 headers={"Authorization": "Bearer " + token, "Content-Type": "image/jpeg"})
    with urllib.request.urlopen(req, timeout=60) as r:
        r.read()


def _quota_day():
    """YouTube's daily limit starts again at midnight Pacific time."""
    return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")


def upload(token, item, state):
    topic = _topic(item)
    if item.get("yt_desc"):  # a long video: its own title, description with chapters, tags and thumbnail (owner, 2026-12-24)
        return _upload(token, item, state, item["yt_title"], item["yt_desc"], item.get("yt_tags", [])[:30], topic, [], [])
    top, common = niche(token, topic)
    try:  # + title words the niche's winners share now (scout feed, owner 2026-12-21 "let's give it a try")
        import scout
        g = "ygo" if topic.startswith("yugioh") else "op"
        common = list(dict.fromkeys(list(common) + scout._read(scout.FEED, {}).get("summary", {}).get(g, {}).get("title_words", [])))
    except Exception:
        pass
    own = own_style(token)
    title = max(sorted(options(item)), key=lambda t: score(t, common, own))
    if "#" not in title:
        import captions
        title = captions.yt(title, "ygo" if topic.startswith("yugioh") else "op", item.get("label", ""))
    description, tags = describe(title, item["caption"])
    return _upload(token, item, state, title, description, tags, topic, common, own)


# days the owner uploads to YouTube by hand (owner, 2026-12-25: "upload all videos and reels myself today on YouTube ... send me captions also titles, hashtags, tags")
BY_HAND = {"2026-12-25"}
# every day from Dec 26: the owner uploads ALL YouTube videos by hand (owner, 2026-12-26: "Yes" to doing YouTube by hand from now on)
BY_HAND_ALL = True


def _send_texts(item, state, title, description, tags):
    """A by-hand day: the title, description and tags go to the post kit to copy, nothing is uploaded."""
    import bot
    label = item.get("label", title)
    label = "One Piece " + label if label.startswith("Market Watch") else label
    steps = bot.sign("yt") + "\nUpload it yourself, then copy the title, description and tags below (tags are under **Show more**). Not made for kids."
    name = playlist_for(item)
    if name:
        steps += "\nPlaylist: **%s**" % name
    if item.get("thumb"):
        steps += "\nThumbnail: " + item["thumb"]
    if not tags:  # never a kit without tags (owner, 2026-12-31: "YouTube tags are not there ... do not ever make that mistake again")
        tags = describe(title, item.get("caption") or description)[1]
    parts, rest = [(title, "title")], description[:4900].strip()
    while rest:  # a Discord message holds 2000 characters
        cut = len(rest) if len(rest) <= 1900 else max(rest.rfind("\n", 0, 1900), 0) or 1900
        parts.append((rest[:cut].strip(), "description"))
        rest = rest[cut:].strip()
    if tags:
        parts.append((", ".join(tags), "tags"))
    import kit_folders  # right under the same video's other texts
    folder = kit_folders.folder_for(label)
    channel, have = kit_folders.place(folder, kit_folders.room_for(folder, label, item.get("caption", ""), item.get("game", "")),
                                      kit_folders.reel_title(label), item["url"].rsplit("/", 1)[-1])
    kit_folders.video(channel, item["url"], have)
    if not any(t.startswith(bot.sign("yt")) for t in have if t):
        bot.call("POST", "/channels/%s/messages" % channel, {"content": steps, "allowed_mentions": {"parse": []}, "components": []})
    for text, part in parts:  # one Open YouTube button, under the title (owner, 2027-01-01)
        bot.kit_text(channel, text, "yt", part, have=have)
    state.setdefault("uploaded", {})[item["key"]] = "by hand"
    return "by hand", title, name, PRIVACY


def _upload(token, item, state, title, description, tags, topic, common, own):
    if BY_HAND_ALL or (item.get("day") or item.get("at", ""))[:10] in BY_HAND:
        return _send_texts(item, state, title, description, tags)
    with urllib.request.urlopen(item.get("ig_url") or item["url"], timeout=120) as r:
        video = r.read()
    meta = {"snippet": {"title": title, "description": description[:4900], "tags": tags, "categoryId": "20"},
            "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False}}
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
    if item.get("thumb"):
        try:
            _thumb(token, vid, item["thumb"])
        except Exception as error:
            import bot
            bot.call("POST", "/channels/%s/messages" % social._kit_id(), {
                "content": "⚠️ YouTube: the thumbnail for \"%s\" did not go up (%s). Tell the Social Agent in Claude." % (title, type(error).__name__),
                "allowed_mentions": {"parse": []}})
    name = playlist_for(item)
    if name:  # put there by fix_lists() on the next runs, which also checks it is really in it
        state.setdefault("lists", {})[vid] = name
    state.setdefault("uploaded", {})[item["key"]] = vid
    state["log"] = (state.get("log", []) + [{"at": datetime.now(NY).strftime("%Y-%m-%d %H:%M"), "video": vid, "title": title,
                    "playlist": name, "privacy": privacy, "searched": topic, "niche_words": common, "own_words": own}])[-40:]
    return vid, title, name, privacy


def fix_lists(state, token=None):
    """Puts videos in their playlist and checks they are really there (owner, 2026-12-24: "I don't see it under ruling").
    state["lists"] = {video: playlist name}, plus data/youtube_lists.json for older videos. Never adds one twice."""
    done = state.setdefault("listed", {})
    todo = {**_read("youtube_lists.json", {}), **state.get("lists", {})}
    todo = {v: n for v, n in todo.items() if done.get(v) != n}
    token = token or (_token() if todo else None)
    if not todo or not token:
        return
    # an unlisted video shows to everyone inside a public playlist, so it waits until the owner makes it public (2026-12-24)
    hidden = [l for l in state.get("log", []) if l.get("video") in todo and l.get("privacy") == "unlisted"][-50:]
    if hidden:
        now = {v["id"]: v["status"]["privacyStatus"] for v in _api(token, "GET", "videos", part="status", id=",".join(l["video"] for l in hidden)).get("items", [])}
        for l in hidden:
            if now.get(l["video"]) == "public":
                l["privacy"] = "public"
            else:
                todo.pop(l["video"], None)
        if not todo:
            return
    lists = {p["snippet"]["title"]: p["id"] for p in _api(token, "GET", "playlists", part="snippet", mine="true", maxResults=50).get("items", [])}
    for vid, name in list(todo.items())[:5]:
        if name not in lists:
            print("YouTube: there is no playlist called %s" % name)
            continue
        if os.environ.get("DRY_RUN"):
            print("YouTube playlist (dry run): %s -> %s" % (vid, name))
            continue
        there = lambda: bool(_api(token, "GET", "playlistItems", part="id", playlistId=lists[name], videoId=vid).get("items"))
        if not there():
            _api(token, "POST", "playlistItems", {"snippet": {"playlistId": lists[name], "resourceId": {"kind": "youtube#video", "videoId": vid}}}, part="snippet")
        done[vid] = name
        state.get("lists", {}).pop(vid, None)
        print("YouTube: %s is in %s" % (vid, name))


RENAME_DAILY = 40  # each rename costs 51 of YouTube's 10,000 daily units; uploads have their own limit (100 a day, developers.google.com, read 2026-12-25)


def rename_old(state):
    """Old-video renames (owner, 2026-12-17: "the hashtag and typo cleanup, plus the repeated titles if their
    descriptions tell them apart"). The list is data/youtube_renames.json, built on the Mac and checked with the
    kit's title checker. Runs only when no upload is waiting, 3 per run, 40 a day, stops for the day on a 403.
    A video whose title was changed by hand since the list was made is left alone."""
    plan = _read("youtube_renames.json", {})
    done = state.setdefault("renamed", {})
    jobs = [j for j in plan.get("jobs", []) if j["id"] not in done]
    today = datetime.now(NY).strftime("%Y-%m-%d")
    count = state.get("rename_day", {}).get(today, 0)
    if plan.get("paused") or not jobs or state.get("rename_stop") == today or count >= RENAME_DAILY:
        return
    token = _token()
    if not token:
        return
    for job in jobs[:3]:
        if count >= RENAME_DAILY:
            break
        try:
            found = _api(token, "GET", "videos", part="snippet", id=job["id"]).get("items", [])
            if not found:
                done[job["id"]] = "gone"
                continue
            old = found[0]["snippet"]
            if html.unescape(old["title"]) != job["old"]:
                done[job["id"]] = "skipped: title changed by hand"
                continue
            snip = {k: old[k] for k in ("title", "description", "categoryId", "tags", "defaultLanguage",
                                        "defaultAudioLanguage") if k in old}
            snip["title"] = job["new"]
            add = job.get("desc_add", "")
            if add and add not in snip.get("description", ""):
                snip["description"] = (snip.get("description", "").rstrip() + "\n\n" + add).strip()
            if os.environ.get("DRY_RUN"):
                print("YouTube rename (dry run): %s -> %s" % (job["old"], job["new"]))
                continue
            _api(token, "PUT", "videos", {"id": job["id"], "snippet": snip}, part="snippet")
            done[job["id"]] = today
            count += 1
            print("YouTube renamed %s" % job["id"])
        except Exception as error:
            print("YouTube rename stopped for today: %s" % type(error).__name__)
            state["rename_stop"] = today
            break
    state["rename_day"] = {today: count}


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
    try:
        fix_lists(state)
    except Exception as error:  # tried again next run; the watchdog tells after 3 hours
        print("YouTube playlists: %s" % type(error).__name__)
    items = pending()
    if not items:
        rename_old(state)
        with open(STATE, "w", encoding="utf-8") as h:
            json.dump(state, h, indent=1, ensure_ascii=False)
        return
    if state.get("quota_day") == _quota_day():  # YouTube's daily limit is used up: try again after midnight Pacific
        print("YouTube: daily limit reached, uploads wait until tomorrow")
        return
    token = _token()
    if not token:
        return
    import bot
    item = items[0]  # one per run keeps the bot inside its 10 minutes
    try:
        vid, title, name, privacy = upload(token, item, state)
        # no message and no link after a normal upload (owner, 2026-12-24: "I don't want to receive any link to YouTube")
        if privacy not in ("public", PRIVACY):
            bot.call("POST", "/channels/%s/messages" % social._kit_id(), {
                "content": "⚠️ YouTube made \"%s\" **%s** instead of %s. Tell the Social Agent in Claude." % (title, privacy, PRIVACY),
                "allowed_mentions": {"parse": []}})
        print("YouTube: uploaded %s" % item["key"])
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")
        if error.code == 403 and "quota" in body.lower():  # not the video's fault: never counted as a failed try
            state["quota_day"] = _quota_day()
            print("YouTube: daily limit reached")
        else:
            _failed(bot, state, item, error)
    except Exception as error:
        _failed(bot, state, item, error)
    with open(STATE, "w", encoding="utf-8") as h:
        json.dump(state, h, indent=1, ensure_ascii=False)


def _failed(bot, state, item, error):
    tries = state.setdefault("tries", {})
    tries[item["key"]] = tries.get(item["key"], 0) + 1
    if tries[item["key"]] >= 3:
        state.setdefault("uploaded", {})[item["key"]] = "failed"
        bot.call("POST", "/channels/%s/messages" % social._kit_id(), {
            "content": "⚠️ YouTube: \"%s\" failed 3 times (%s). Tell the Social Agent in Claude." % (item.get("label", item["key"]), type(error).__name__),
            "allowed_mentions": {"parse": []}})
    print("YouTube: %s" % type(error).__name__)
