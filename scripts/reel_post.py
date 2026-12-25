"""The daily Market Watch reels: they turn the day's price moves into a reel and post it to
Instagram and Threads, then send the post kit to #post-kit.
  One Piece: 6 PM New York (moved from 8 PM by the owner's schedule, 2026-12-04).
  Yu-Gi-Oh!: 1 PM New York (added 2026-12-04, from the noon Yu-Gi-Oh! carousel).

The owner approved this on 2026-12-04: it posts without asking, then tells them in #post-kit
so they can share it to Facebook, X, YouTube and TikTok themselves.

Run by .github/workflows/reel.yml:
  python3 scripts/reel_post.py due           # prints "yes" and writes reel/today.json when a reel is due
  node reel/render.mjs reel/today.json reel/out/reel.mp4
  python3 scripts/reel_post.py post reel/out/reel.mp4
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import social

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "..")
STATE = os.path.join(SITE, "data", "reel.json")
TODAY_INPUT = os.path.join(SITE, "reel", "today.json")
TODAY_GAME = os.path.join(SITE, "reel", "game.txt")  # which game today.json is for
NY = ZoneInfo("America/New_York")
POST_HOUR = {"op": 0, "ygo": 1}  # no clock wait. Order since 2026-12-24 (owner: "the reel can be ready by three 50 for One Piece, and then after
# that work on Yu-Gi-Oh's reel"): One Piece starts when the prices land, the Tomb (~40 min) only when that one is finished
OP_FIRST = 75  # minutes: a One Piece reel that keeps failing never blocks the Yu-Gi-Oh! one longer than this
GAME = {"op": ("One Piece", "OP TCG MARKET", ""), "ygo": ("Yu-Gi-Oh!", "YGO TCG MARKET", "Yu-Gi-Oh! ")}
RELEASE_TAG = "reels"
# Music = ONLY the user's saved Instagram sounds, matched to the game, never the user's own (user, 2026-12-06,
# third time: "You will choose any of the one piece saved sounds on instagram from OP posts and you will use any of
# the Yugioh audio for yugioh posts."). Each sound below was checked on 2026-12-06 by opening its Instagram page:
# all usable saved sounds come from Yu-Gi-Oh! posts. The saved One Piece sounds are licensed songs that the API
# cannot attach, so One Piece reels get NO added sound until a One Piece "Original audio" is saved (never Yu-Gi-Oh!).
SAVED = {"ygo": ["1481675799207843",    # 熱き決闘者たち (flcdesu), Yu-Gi-Oh! duel music
                 "35770127332635880",   # KIMERU - Overlap (zubatcg), Yu-Gi-Oh! opening
                 "27040248002245754",   # dailyanime_song: a Yu-Gi-Oh! manga post
                 "26965815049678656",   # darkelfshop: a Yu-Gi-Oh! card shop post
                 "25439525272387964",   # alteredaberrations: Dark Magician Girl cosplay
                 "797895432413524",     # scarabguild: Yu-Gi-Oh! Overlap edit
                 "441082525600163"],    # venom_romulus_creations: Yu-Gi-Oh! decks
         "op": []}
OWNER_SOUNDS = {"2472672589767353", "712302188213713", "1057203885838984", "925542146333444", "720116063796656",
                "2640752229389179", "28572116719124644"}  # the user's own sounds: never


def pick_sound(game, salt=""):
    """A different saved sound each day (and per reel), ONLY from this game's own sounds. None = no added sound."""
    pool = [a for a in SAVED.get(game, []) if a not in OWNER_SOUNDS]
    if not pool:
        return None
    n = datetime.now(NY).toordinal() * 7 + sum(map(ord, salt))
    return {"audio_id": pool[n % len(pool)], "audio_volume": 20, "video_volume": 100}


def _not_owners(sound, token, ig):
    """Last check before posting: the sound must belong to another account, never the user's own."""
    try:
        me = social._graph("GET", "/" + ig, fields="username", access_token=token).get("username", "")
        who = social._graph("GET", "/" + sound["audio_id"], user_id=ig, access_token=token).get("ig_username", "")
        return bool(who) and who.lower() != me.lower()
    except Exception:
        return False


def _latest():
    """On GitHub: move to the newest main and its data/reel.json before deciding or posting, so a run that
    waited behind another one never posts a part that run already posted (the Dec 10 double YGO reel)."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    try:
        git = lambda *a: subprocess.run(["git", "-C", SITE] + list(a), check=True, timeout=120, capture_output=True)
        git("fetch", "-q", "--depth=1", "origin", "main")
        # --hard (not --soft): the index must be the newest main, or the "Reel posted" commit would put back the older
        # copies of every file the bot changed meanwhile (queue, prices). The reel files (reel/out, today.json) are untracked and stay.
        git("reset", "-q", "--hard", "FETCH_HEAD")
        for f in ("data/reel.json", "data/threads.json"):
            try:
                git("checkout", "FETCH_HEAD", "--", f)
            except subprocess.CalledProcessError:
                pass
    except Exception as error:
        print("Reel: could not refresh from main: %s" % error)


def _load():
    try:
        with open(STATE, encoding="utf-8") as h:
            return json.load(h)
    except (FileNotFoundError, ValueError):
        return {}


def _save(state):
    with open(STATE, "w", encoding="utf-8") as h:
        json.dump(state, h, indent=1, ensure_ascii=False)


def _part(state, game):
    """One Piece keeps the top level of data/reel.json (as before); Yu-Gi-Oh! lives under "ygo"."""
    return state if game == "op" else state.setdefault(game, {})


def remember(up, down, then_day, now_day, game="op"):
    """Called when a daily Market Watch carousel is queued: keeps its moves for that game's reel."""
    state = _load()
    name, market, _ = GAME[game]
    today = datetime.now(NY).strftime("%Y-%m-%d")
    if game == "op" and _part(state, game).get("made") == today and (_part(state, game).get("input") or {}).get("now") == now_day:
        return  # already saved when the prices landed; the video may be in the making (changing it would throw it away)
    _part(state, game).pop("pulled", None)  # yesterday's takedown is closed
    _part(state, game).update(made=today, made_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                              input={"then": then_day, "now": now_day, "game": name, "market": market, "up": up[:4], "down": down[:4]})
    _save(state)


CAROUSEL_WAIT = 35  # minutes: the longest a reel ever waits for its own carousel


def _carousel_first(game):
    """True while this game's carousel was queued under 35 min ago and is not on Instagram yet (owner, 2026-12-11:
    carousel and its reel stay a pair, with a little time between them). Making the video then takes ~10 min, which
    is the gap. A late or failed carousel never blocks the reel: after 35 min, or on any doubt, the reel goes."""
    try:
        with open(os.path.join(SITE, "data", "social_queue.json"), encoding="utf-8") as h:
            queue = json.load(h)
        for item in queue:
            if not item["id"].endswith("-market" if game == "op" else "-market-" + game) or item.get("ig"):
                continue
            queued = datetime.strptime(item["id"][:15], "%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc)
            if 0 <= (datetime.now(timezone.utc) - queued).total_seconds() / 60 < CAROUSEL_WAIT:
                return True
    except Exception as error:
        print("Reel: could not check the carousel (%s), so the reel goes." % type(error).__name__, file=sys.stderr)
    return False


def _held(part, today):
    return (part.get("held") or {}).get("day") == today


def hold_check():
    """Each bot run: a 👍 from the owner on the "on hold" message lets that reel post (the reel run right after does it)."""
    import hold
    state, today, new = _load(), datetime.now(NY).strftime("%Y-%m-%d"), False
    for game in POST_HOUR:
        part = _part(state, game)
        if _held(part, today) and part.get("posted") != today and part["held"].get("msg") and not part["held"].get("ok"):
            if hold.okayed(part["held"]["msg"]):
                part["held"]["ok"] = new = True
    if new:
        _save(state)


def _order(state, today):
    """One Piece first, unless it is still not out OP_FIRST minutes after its moves were saved: then Yu-Gi-Oh! goes first."""
    games = sorted(POST_HOUR, key=POST_HOUR.get)
    try:
        waited = (datetime.now(timezone.utc) - datetime.fromisoformat(state["made_at"])).total_seconds() / 60
        if state.get("made") == today and state.get("posted") != today and waited > OP_FIRST:
            games.reverse()
    except (KeyError, ValueError):
        pass
    return games


def due(force=False):
    """Writes reel/today.json and reel/game.txt for the first reel that is due (one per run)."""
    _latest()
    state, now = _load(), datetime.now(NY)
    today = now.strftime("%Y-%m-%d")
    for game in _order(state, today):
        part = _part(state, game)
        if not part.get("input") or part.get("made") != today or part.get("posted") == today:
            continue
        if _held(part, today) and part["held"].get("tries", 0) >= 2 and not part["held"].get("ok"):
            continue  # on hold: waits for the owner's 👍 (hold_check), never rebuilt forever
        if now.hour < POST_HOUR[game] and not force:
            continue
        if game != "op" and not force and _carousel_first(game):  # One Piece: made at once, not after its photos (owner, 2026-12-24)
            continue  # checked again after the next bot run (every ~20 min)
        os.makedirs(os.path.dirname(TODAY_INPUT), exist_ok=True)
        with open(TODAY_INPUT, "w", encoding="utf-8") as h:
            json.dump(part["input"], h, ensure_ascii=False)
        with open(TODAY_GAME, "w") as h:
            h.write(game)
        return True
    return False


# ---------- hosting the video (a GitHub release, deleted after the owner confirms) ----------

def _gh(method, url, body=None, raw=None, ctype="application/json"):
    token, data = os.environ["GH_TOKEN"], raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(url if url.startswith("http") else "https://api.github.com" + url, data=data, method=method,
                                 headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                                          "Content-Type": ctype, "User-Agent": "treasure-map"})
    with urllib.request.urlopen(req, timeout=300) as r:
        text = r.read()
        return json.loads(text) if text else {}


def host(path, name):
    repo = os.environ["GITHUB_REPOSITORY"]
    try:
        rel = _gh("GET", "/repos/%s/releases/tags/%s" % (repo, RELEASE_TAG))
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        rel = _gh("POST", "/repos/%s/releases" % repo, {"tag_name": RELEASE_TAG, "target_commitish": "main", "name": "Reels",
                                                        "body": "Reel videos waiting to be posted. Each is deleted once it is posted everywhere."})
    for a in rel.get("assets", []):
        if a["name"] == name:
            _gh("DELETE", "/repos/%s/releases/assets/%d" % (repo, a["id"]))
    with open(path, "rb") as h:
        asset = _gh("POST", "https://uploads.github.com/repos/%s/releases/%d/assets?name=%s" % (repo, rel["id"], name),
                    raw=h.read(), ctype="video/mp4")
    url = asset["browser_download_url"]
    for _ in range(12):  # wait until the file can be fetched by Instagram and Threads
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
                if r.status == 200:
                    break
        except OSError:
            pass
        time.sleep(5)
    return url


# ---------- posting ----------

def _ig_wait(box, token):
    for _ in range(60):  # videos take a few minutes
        status = social._graph("GET", "/" + box, fields="status_code", access_token=token).get("status_code")
        if status == "FINISHED":
            return
        if status == "ERROR":
            raise RuntimeError("Instagram could not process the video")
        time.sleep(10)
    raise RuntimeError("Instagram took too long to process the video")


TRIAL = {"graduation_strategy": "SS_PERFORMANCE"}


def instagram(url, caption, sound=None, ai=True, retry=False):
    # ai=False for the owner's real footage (pack openings): no "AI content" label (owner, 2026-12-20: "Yes, turn it off").
    # Reels the bot builds itself (AI voice: Market Watch, Deck Lists, Top 10) keep the label.
    token, ig = os.environ["META_PAGE_TOKEN"].strip(), os.environ["META_IG_ID"].strip()
    import once
    up = once.live("ig", ig, token, caption, video=True, retry=retry)
    if up:
        return up, token
    # Every reel is a trial reel (the user's rule, 2026-12-06): shown to non-followers first.
    # SS_PERFORMANCE = Instagram shares it with followers on its own if it does well (no tapping needed).
    base = dict(media_type="REELS", video_url=url, caption=caption, share_to_feed="true", is_ai_generated="true" if ai else "false",
                trial_params=json.dumps(TRIAL), access_token=token)
    if sound and not _not_owners(sound, token, ig):
        print("Reel: that sound is the user's own (or unknown), so no added sound.")
        sound = None
    box = None
    if sound:
        try:
            box = social._graph("POST", "/%s/media" % ig, audio_configuration=json.dumps(sound), **base)["id"]
        except RuntimeError as error:  # post without the extra sound rather than not at all
            print("Reel: Instagram sound not accepted (%s), posting without it." % error)
    if not box:
        box = social._graph("POST", "/%s/media" % ig, **base)["id"]
    _ig_wait(box, token)
    pub = once.publish("ig", ig, token, box)
    print("Reel: posted to Instagram.")
    return pub.get("id"), token


def _threads_ready(box, token):
    for _ in range(60):
        status = social._graph("GET", "/" + box, base=social.THREADS, fields="status", access_token=token).get("status")
        if status == "FINISHED":
            return
        if status == "ERROR":
            raise RuntimeError("Threads could not process the video")
        time.sleep(10)
    raise RuntimeError("Threads took too long to process the video")


def threads(url, caption, retry=False):
    """url = one video link, or a list of links (a video over Threads' 5-min limit, cut into parts):
    a list posts as ONE Threads carousel, swipe for the next part (2026-12-20, Duel Part 2)."""
    user = os.environ.get("THREADS_ID", "").strip()
    token = social.refresh_threads() if user else ""
    if not token:
        return
    text = social._threads_text(caption)
    import once
    if once.live("th", user, token, text, video=not (isinstance(url, list) and len(url) > 1), retry=retry):
        return
    if isinstance(url, list) and len(url) > 1:
        kids = []
        for u in url:
            kid = social._graph("POST", "/%s/threads" % user, base=social.THREADS, media_type="VIDEO", video_url=u,
                                is_carousel_item="true", access_token=token)["id"]
            _threads_ready(kid, token)
            kids.append(kid)
        box = social._graph("POST", "/%s/threads" % user, base=social.THREADS, media_type="CAROUSEL",
                            children=",".join(kids), text=text, access_token=token)["id"]
    else:
        box = social._graph("POST", "/%s/threads" % user, base=social.THREADS, media_type="VIDEO",
                            video_url=url[0] if isinstance(url, list) else url, text=text, access_token=token)["id"]
    _threads_ready(box, token)
    once.publish("th", user, token, box)
    print("Reel: posted to Threads.")


def by_hand():
    """True while the owner posts the Market Watch reels on Instagram (2026-12-24: "I am also going to be posting the Market Watch
    reels by myself, just like I'm doing with the pack opening"). The switch: weekly/slots.py MARKET_WATCH_IG."""
    import slot_times
    return slot_times.MARKET_WATCH_IG == "owner" or slot_times.REELS == "owner"


def threads_by_hand():
    """True while the owner posts every reel on Threads too (2026-12-24: "no reel is posted automatically")."""
    import slot_times
    return slot_times.REELS == "owner"


def kit(url, title, caption, label="", hand=False, th_hand=False, texts=None):
    import bot
    channel = social._kit_id()
    say = lambda text: bot.call("POST", "/channels/%s/messages" % channel, {"content": text, "allowed_mentions": {"parse": []}})
    import scheduled_reels
    texts = texts or {"ig": caption, "th": social._threads_text(caption), "x": social.x_text(caption, title, video=True), "tt": social.tiktok_text(caption)}
    scheduled_reels.send_texts(say, "🎬 **%sMarket Watch reel**" % (label or "One Piece "), url, texts, hand, th_hand)


def _commit(change, note):
    """Saves one change to data/reel.json on GitHub RIGHT AWAY (on top of the newest main), so a part that was
    posted is never forgotten. Before, the state was saved once at the end and a push conflict (the bot also
    writes reel.json) silently lost it, and the next run posted the same reel again (Dec 10, IG + Threads)."""
    if not os.environ.get("GITHUB_ACTIONS"):
        state = _load()
        change(state)
        _save(state)
        return
    git = lambda *a: subprocess.run(["git", "-C", SITE, "-c", "user.name=Treasure Map",
                                     "-c", "user.email=1piecetreasuremap@users.noreply.github.com"] + list(a),
                                    check=True, timeout=120, capture_output=True)
    for attempt in range(6):
        _latest()
        state = _load()
        change(state)
        _save(state)
        try:
            if subprocess.run(["git", "-C", SITE, "diff", "--quiet", "--", "data/reel.json"]).returncode == 0:
                return  # already saved by someone else
            git("commit", "-q", "-m", "Reel: " + note, "--", "data/reel.json")
            git("push", "-q", "origin", "HEAD:main")
            return
        except subprocess.CalledProcessError:
            time.sleep(5 + 5 * attempt)
    raise RuntimeError("could not save to GitHub that the reel was posted (%s)" % note)


def post(mp4):
    try:
        with open(TODAY_GAME) as h:
            game = h.read().strip() or "op"
    except FileNotFoundError:
        game = "op"
    with open(mp4[:-4] + ".txt", encoding="utf-8") as h:
        text = h.read().strip()
    title, caption = ("", text)
    if text.startswith("YouTube title:"):
        first, _, rest = text.partition("\n")
        title, caption = first.split(":", 1)[1].strip(), rest.strip()
    caption, texts = social.no_credit(caption), None
    try:  # our own words for every platform: "<game> Market Watch · <date>" first, and a title people click (owner, 2026-12-24)
        import captions
        lines = [l for l in caption.split("\n") if l[:1] in ("🟢", "🔴")]
        day = re.search(r"Market Watch · (.+)", caption)
        if captions.moves("\n".join(lines)) and day:
            texts = captions.market(lines, day[1].strip(), game, shift=1)
            caption, title = texts["ig"], captions.market_title(captions.moves(caption), game)
            captions.remember()
    except Exception as error:
        print("Reel: new caption skipped: %s" % type(error).__name__)
    _latest()  # another run may have posted while this one was rendering
    today = datetime.now(NY).strftime("%Y-%m-%d")
    part = _part(_load(), game)
    if part.get("posted") == today:
        print("Reel: already posted today, nothing to do.")
        return True
    # never post a reel built from moves that were changed while it rendered (Dec 17: the Ace price glitch was
    # removed from reel.json during the render and the old video still went out). Next run rebuilds it.
    try:
        with open(TODAY_INPUT, encoding="utf-8") as h:
            built = json.load(h)
        if part.get("input") and built != part["input"]:
            print("Reel: the moves changed while this reel was made, so it is NOT posted; the next run rebuilds it.")
            return False
    except (OSError, ValueError):
        pass
    name = "market-watch-%s%s.mp4" % ("" if game == "op" else game + "-", today)
    held = part["held"] if _held(part, today) else {}
    approved = bool(held.get("ok"))
    url = held["url"] if approved else host(mp4, name)  # approved = exactly the video the owner watched
    youtube = {"day": today, "url": url, "title": title or social.youtube_title(caption), "caption": caption,
               "label": "%sMarket Watch reel" % GAME[game][2]}  # youtube.py uploads it from the bot

    try:  # 3D cards + upscale status from weekly/card3d.py (watchdog reads it, 2026-12-17)
        with open(os.path.join(SITE, "weekly", "out", "card3d.json")) as h:
            c3 = json.load(h)
    except (OSError, ValueError):
        c3 = {"ok": False, "why": "3D step did not run"}
    c3["day"] = today
    try:  # which voice this reel used, so results can be compared (owner 2026-12-13; all 6 rotate since 2026-12-22)
        with open(mp4[:-4] + ".voice") as h:
            voice = h.read().strip()
    except OSError:
        voice = ""
    if approved:
        c3, voice = dict(held.get("card3d") or c3, approved=True), held.get("voice", voice)

    # Something came out wrong = not posted (owner, 2026-12-22: "If something wrong, it shouldn't be posted").
    # First time: rebuilt by itself on the next run. Wrong again: the owner gets the video and decides (hold.py).
    wrong = []
    if not c3.get("ok"):
        wrong.append("3D cards missing (%s)" % (c3.get("why") or "no reason given"))
    if not voice:
        wrong.append("no voice")
    bad = set()
    if not approved:
        try:  # the checker looks at the finished video itself: sound, black/frozen, prices, card pictures (2026-12-22)
            import reel_check
            found, notes = reel_check.faults(mp4, part["input"], game)
            wrong += [f["what"] for f in found]
            bad = {f["pid"] for f in found if f.get("pid")}
            c3["check"] = "ok"
            print("Reel check: %s %s" % (reel_check.words(found) or "good", notes or ""))
        except Exception as error:  # can't check = posts as always; the live copy is checked after (reel_watch.py)
            c3["check"] = "could not run: %s" % type(error).__name__
            print("Reel check: could not run: %s: %s" % (type(error).__name__, error))
    if wrong and not approved and not any(part.get("done", {}).get(k) == today for k in ("ig", "th")):
        import hold
        tries, msg = held.get("tries", 0) + 1, held.get("msg")
        if tries >= 2 and not msg:
            try:
                msg = hold.ask("%s Market Watch reel" % GAME[game][0], url, "; ".join(wrong))
            except Exception as error:  # tries stays at 1: rebuilt and told again next run, never silently stuck
                print("Reel: could not tell the owner (%s)." % type(error).__name__)
                tries = 1

        def keep(state):
            if bad and tries == 1:  # a wrong card or price is left out of the rebuild
                import reel_watch
                reel_watch.drop(_part(state, game), bad)
            _part(state, game)["held"] = {"day": today, "tries": tries, "why": "; ".join(wrong), "url": url, "msg": msg,
                                          "card3d": c3, "voice": voice}
        _commit(keep, "%s on hold" % game)
        print("Reel: NOT posted, on hold (try %d): %s" % (tries, "; ".join(wrong)))
        return True

    hand, th_hand = by_hand(), threads_by_hand()

    def mark(key):
        def change(state):
            p = _part(state, game)
            p["card3d"] = c3
            if voice:
                p["voices"] = dict(sorted({**p.get("voices", {}), today: voice}.items())[-90:])
            p.setdefault("done", {})[key] = today
            if key == "ig":
                p["ig_by_hand"] = hand  # not live by the bot: reel_watch.py must not look for it
            p["youtube"] = youtube
            state.setdefault("assets", [])
            if name not in state["assets"]:
                state["assets"].append(name)
            if all(p["done"].get(k) == today for k in ("ig", "th", "kit")):
                p["posted"] = today
        _commit(change, "%s %s posted" % (game, key))

    def done(key):
        _latest()
        return _part(_load(), game).get("done", {}).get(key) == today

    errors = []
    if hand and not done("ig"):
        mark("ig")  # the owner posts it: Threads, YouTube and the kit go on as always
        print("Reel: Instagram is the owner's (by hand).")
    if not done("ig"):
        try:
            media, token = instagram(url, caption, pick_sound(game, name))
        except Exception as error:
            errors.append("Instagram: %s" % error)
        else:
            mark("ig")  # saved before anything else can fail
            try:
                social.share_nudge(media, token)
            except Exception as error:
                print("Reel: share nudge: %s" % error)
    if th_hand and not done("th"):
        mark("th")
        print("Reel: Threads is the owner's (by hand).")
    if not done("th"):
        try:
            threads(url, texts["th"] if texts else caption)
        except Exception as error:
            errors.append("Threads: %s" % error)
        else:
            mark("th")
    if not done("kit"):
        try:
            kit(url, title or social.youtube_title(caption), caption, GAME[game][2], hand=bool(_part(_load(), game).get("ig_by_hand")),
                th_hand=th_hand, texts=texts)
        except Exception as error:
            errors.append("Post kit: %s" % error)
        else:
            mark("kit")
    for e in errors:
        print("Reel: %s" % e)
    return not errors

if __name__ == "__main__":
    if sys.argv[1:2] == ["due"]:
        print("yes" if due("--force" in sys.argv) else "no")
    elif sys.argv[1:2] == ["post"]:
        sys.exit(0 if post(sys.argv[2]) else 1)
