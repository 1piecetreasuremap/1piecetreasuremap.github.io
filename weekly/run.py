"""Weekly reel build on GitHub (workflow "weekly-build", added 2026-12-14). The owner's Mac can be off.

Owner, 2026-12-14: "i want them to be auto build and i mean everything without my interference please because there is
too much to be able to track and i am very limited" + "i want it to happen without my mac being awake".

DAY BY DAY since 2026-12-24 (owner: "Monday morning, you will build Monday's reels, and then Tuesday you will build Tuesday"):
each reel is made on its own day (slots.build_from), never a week at once. WEEK=<monday> by hand still builds that whole week.

Builds the Deck List reels + the Top 10 Decks reel for their slots (New York time), checks them, uploads the
mp4 to the release "reels" and adds them to data/scheduled_reels.json exactly like ~/Treasure Map/queue_reel.py does
(same fields; the bot posts them). Only what is missing is built (safe to run many times).

    python3 weekly/run.py due                 -> "yes" when a build should start now (a reel of today is still missing,
                                                 no attempt in the last 90 min; FORCE=1 = always)
    python3 weekly/run.py plan [--week D]     -> the missing slots as JSON (for the workflow matrix)
    python3 weekly/run.py build '<job json>'  -> build, check, upload, queue one slot
    python3 weekly/run.py report              -> saves data/weekly_build.json (the watchdog reads it)
DRY_RUN=1: builds and checks everything, uploads nothing, queues nothing, saves nothing (the videos stay in weekly/out/).

Slots: weekly/slots.py WEEK (owner, 2026-12-24): Mon Top 10 Decks, Wed Rulings, Thu Holos / After Launch, Sun starter decks,
both games each time. Top 10 Yu-Gi-Oh! = topdecks/build_ygo.py (YGOPRODeck, last 2 weeks).
Rulings (one name since 2026-12-24, both games every week) come from the researched bank weekly/ideas/bank/<game>/ (rulings sub-agent fills it);
report() counts the weeks left so the watchdog warns 4 weeks before it runs out.
Rules kept: a reel that fails the card picture check is never queued (the slot stays empty and the watchdog says so);
a voiced reel whose names are not heard right is retried with other spellings/speeds, then made text-only (voice is
optional). Voices rotate F/M (owner 2026-12-13), logged in weekly/voice_log.md (the source copy; the Mac copy
accounts/treasure-map/voice_log.md is kept in step by accounts/treasure-map/voice_log_sync.py).
"""
import contextlib
import datetime as dt, time
import glob
import json
import os
import random
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lean  # noqa: E402
import slots as slot_times  # noqa: E402
from common import (NY, REPO, VOICES, api, gender, get, last_gender, now_ny, push_files, read_main,  # noqa: E402
                    text_problems)

SITE = os.path.dirname(HERE)
DRY = os.environ.get("DRY_RUN") == "1"
PY = os.environ.get("PY") or sys.executable
GAME = {"ygo-starter": "ygo", "ygo-meta": "ygo", "op-starter": "op", "op-meta": "op"}
IDEAS = {  # kind -> (series name = label start, series script, asset stem)
    "rulings": ("Rulings", "rulings.py", "rulings"),
    "weekend": ("Weekend Events", "weekend.py", "weekend"), "holos": ("Holos Under $5", "holos.py", "holos-under-5"),
    "after-launch": ("After Launch", "after_launch.py", "after-launch"),
    "joey-aces": ("Anime Aces", "joey_aces.py", "joey-aces")}  # runs once (slots.ONE_OFF, 2027-01-05)
IDEA_VOICE = {}  # idea reels the free bot switched on with the owner's Use it (data/idea_slots.json, stage 6, 2026-12-30)
for _x in slot_times.idea_slots():
    IDEAS["idea-" + _x["id"]] = (str(_x.get("name") or "Idea"), "idea_%s.py" % _x["id"], "idea-" + _x["id"])
    if _x.get("voice"):
        IDEA_VOICE["idea-" + _x["id"]] = _x["voice"]
GAME_NAME = {"op": "One Piece", "ygo": "Yu-Gi-Oh!"}
COMBO_VOICE = "am_michael"   # both games, as the owner approved it, 2026-12-24
COMBO_WAIT = 6               # New York hour: until then a script waits for its second check, after it the video is made but held
JOEY_VOICE = "am_michael"    # as in the sample the owner approved, 2026-12-25
QUIZ_VOICE = {"ygo": "am_puck", "op": "af_heart"}  # as the owner approved it, 2026-12-24


def prices_current():
    """True while TCGplayer's newest prices are from today or yesterday (New York; they renew about 3 PM): reels with prices use the
    current ones, like the Market pictures (owner, 2027-01-02: "Just use the current"). Older = the price site is stuck: no reel."""
    try:
        s = get("https://tcgcsv.com/last-updated.txt", raw=True).decode().strip()
        return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z").astimezone(NY).date() >= now_ny().date() - dt.timedelta(days=1)
    except Exception as e:
        print("price stamp not readable:", type(e).__name__, file=sys.stderr)
        return False


STATE_REL, QUEUE_REL, LOG_REL, STATUS_REL = "weekly/state.json", "data/scheduled_reels.json", "weekly/voice_log.md", "data/weekly_build.json"


def load(rel, default):
    try:
        text = read_main(rel)          # newest copy on GitHub (other tabs and workflows write these too)
    except Exception:
        text = None
    if text is None:
        p = os.path.join(SITE, rel)
        text = open(p, encoding="utf-8").read() if os.path.exists(p) else None
    if text is None:
        return default
    return json.loads(text) if rel.endswith(".json") else text


def days_to_build(week=None):
    """The dates to look at (slots.build_from says which of them are due now), or the whole week asked for by hand."""
    if week:
        return [dt.date.fromisoformat(week) + dt.timedelta(days=n) for n in range(7)]
    today = now_ny().date()
    return [today + dt.timedelta(days=n) for n in range(11 if slot_times.REELS_MADE == "week" else 2)]


filled = slot_times.filled


def catalogs():
    """Release order of the starters: Yu-Gi-Oh! Structure Decks (TCGplayer list by release date), One Piece ST-xx."""
    groups = get("https://tcgcsv.com/tcgplayer/2/groups")["results"]
    ygo = [g["abbreviation"].upper() for g in sorted([g for g in groups if g["name"].startswith("Structure Deck:") and g.get("abbreviation")],
                                                     key=lambda g: (g["publishedOn"], g["abbreviation"]))]
    groups = get("https://tcgcsv.com/tcgplayer/68/groups")["results"]
    now = dt.datetime.utcnow().isoformat()
    op = sorted({g["abbreviation"] for g in groups if re.fullmatch(r"ST-\d\d", g.get("abbreviation") or "") and g["publishedOn"] <= now},
                key=lambda c: int(c[3:]))
    return {"ygo": ygo, "op": op}


_HAS = {}


def op_has_list(code, state):
    if code not in _HAS:
        _HAS[code] = _op_has_list(code, state)
    return _HAS[code]


def _op_has_list(code, state):
    """One Piece starter counts come from Limitless (decklist code on the set page) or hand-checked state op_counts.
    Bandai publishes no counts online (only on the in-box sheet: checked 2026-12-15), so a starter with neither is
    skipped instead of leaving its slot empty (owner: slot never empty)."""
    if code in state.get("op_counts", {}):
        return True
    try:
        idx = get("https://onepiece.limitlesstcg.com/cards", raw=True, headers={"User-Agent": "Mozilla/5.0"}).decode("utf-8", "ignore")
        slug = re.search(rf'href="(/cards/{code.replace("-", "").lower()}-[^"]+)"', idx)
        if not slug:
            return False
        h = get("https://onepiece.limitlesstcg.com" + slug.group(1), raw=True, headers={"User-Agent": "Mozilla/5.0"}).decode("utf-8", "ignore")
        return "imggen?c=" in h
    except Exception:
        return True      # site down: let the build try (it reports the reason)


def combo_script(day, kind, game):
    """The script of the Friday this video belongs to (weekly/combos/README.md), or None while there is none / it waits for its second check."""
    friday = day - dt.timedelta(days=2 if kind == "combo-short" else 0)
    f = os.path.join(HERE, "combos", "scripts", f"{friday.isoformat()}-{game}.json")
    if DRY and not os.path.exists(f):      # a test uses the newest script there is
        f = max(glob.glob(os.path.join(HERE, "combos", "scripts", f"20*-{game}.json")), default="")
    if not os.path.exists(f):
        print(f"{day} {kind} {game}: no script yet", file=sys.stderr)
        return None
    if not DRY and not (json.load(open(f, encoding="utf-8")).get("judge") or {}).get("ok") and now_ny() < dt.datetime(day.year, day.month, day.day, COMBO_WAIT, tzinfo=NY):
        print(f"{day} {kind} {game}: the script waits for its second check", file=sys.stderr)
        return None
    return os.path.relpath(f, HERE)


def with_helpers(jobs):
    """A long combo video needs two machines (weekly/combos/combo.py): the second one sharpens the cards and draws the second half."""
    return [x for j in jobs for x in ([j, dict(j, id=j["id"] + "-help", kind="combo-help")] if j["kind"] == "combo-long" else [j])]


def plan(week=None):
    days = days_to_build(week)
    monday = days[0] - dt.timedelta(days=days[0].weekday())
    queue = load(QUEUE_REL, [])
    state = load(STATE_REL, {})
    log = load(LOG_REL, "")
    jobs, cats = [], None
    taken = {"ygo": [], "op": []}
    for day, at, kind, game in [(d,) + s for d in days for s in slot_times.slots_on(d)]:
        if filled(queue, at, kind) or dt.datetime.fromisoformat(at).replace(tzinfo=NY) < now_ny() + dt.timedelta(minutes=45 if kind in slot_times.DAY_PRICES else 120):
            continue
        if kind in slot_times.DAY_PRICES and not (DRY and os.environ.get("ONLY")) and (day != now_ny().date() or not prices_current()):
            continue  # on its own day, with the current prices
        if not week and now_ny() < slot_times.build_from(dt.datetime.fromisoformat(at).replace(tzinfo=NY), kind):
            continue  # not its day yet
        job = {"id": f"{day.isoformat()}-{kind}" + ("" if kind in GAME else "-" + game), "at": at, "date": day.isoformat(),
               "kind": kind, "game": game}
        if kind.startswith("combo"):
            job["script"] = combo_script(day, kind, game)
            if not job["script"]:
                continue
        if kind == "top10":
            # the ranking counts the 7 days up to Monday: build it from Sunday (NY) on, so the weekend's events count
            if now_ny().date() < day - dt.timedelta(days=1) and os.environ.get("ONLY", "").find("top10") < 0:
                print(f"{at} Top 10 waits for Sunday (fresh weekend results)", file=sys.stderr)
                continue
        if kind.endswith("starter"):
            cats = cats or catalogs()
            g = GAME[kind]
            done = set(state.get("starters", {}).get(g, {}).get("done", []))
            nxt = None
            for c in cats[g]:
                if c in done or c in taken[g]:
                    continue
                if g == "op" and not op_has_list(c, state):
                    # owner, 2026-12-24: NEVER skip one ("you're just skipping sets but by your own"): build() says which list is missing,
                    # the watchdog tells, and the counts go into state.json op_counts
                    print(f"{c}: no checkable decklist yet (Limitless none, op_counts none)", file=sys.stderr)
                nxt = c
                break
            if not nxt:
                print(f"no next {g} starter in the catalog", file=sys.stderr)
                continue
            taken[g].append(nxt)
            job["code"] = nxt
        jobs.append(job)
    # voices: female one time, male the next (owner 2026-12-13), random within the gender, in posting order
    g = last_gender(log)
    rng = random.Random(days[0].isoformat())
    for job in jobs:
        if job["kind"] == "quiz":
            job["voice"] = QUIZ_VOICE[job["game"]]
            continue
        if job["kind"] == "joey-aces":
            job["voice"] = JOEY_VOICE
            continue
        if job["kind"] in IDEA_VOICE:  # the voice of the sample the owner approved
            job["voice"] = IDEA_VOICE[job["kind"]]
            continue
        if job["kind"].startswith("combo"):
            job["voice"] = COMBO_VOICE
            continue
        g = "M" if g == "F" else "F"
        job["voice"] = rng.choice(VOICES[g])
    return monday, jobs


def due():
    if os.environ.get("FORCE") == "1":
        return True
    now = now_ny()
    status = load(STATUS_REL, {})
    last = status.get("last_start")
    if last and (now - dt.datetime.fromisoformat(last)).total_seconds() < 90 * 60:
        return False
    try:
        _, jobs = plan()
    except Exception as e:      # a data source being down must not hide the build: try it
        print("plan failed:", e, file=sys.stderr)
        return True
    return bool(jobs)


def sh(cmd, cwd, env=None, check=False):
    print("$", " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=cwd, env=dict(os.environ, **(env or {})), check=check).returncode


def render_and_check(folder, episode, mp4, voice, check_cmd):
    """Voiced first; names not heard -> other speeds; still not -> text-only (owner: voice is optional, never skip).
    Returns (ok, voiced, card_check_failed)."""
    node_env = {"PYTHON": PY, "VOICE": voice}
    tries = [({}, True), ({"SPEEDS": "0.95,1.0,0.9"}, True), ({"TEXT_ONLY": "1"}, False)]
    # a second OK'd voice before going silent (owner, 2026-12-22: "moving forward the reels are gonna have a voice")
    tries.insert(-1, ({"VOICE": next(v for v in VOICES[gender(voice)] if v != voice)}, True))
    t0 = time.time()
    for extra, voiced in tries:
        if voiced and "VOICE" in extra and time.time() - t0 > 48 * 60:   # the job stops at 70 min: a silent reel (held) beats no reel
            continue
        if sh(["node", "render.mjs", episode, mp4], folder, dict(node_env, **extra)) != 0:
            print("render failed" + (" (a name was not heard right, or too long with this voice)" if voiced else ""), flush=True)
            continue
        cc = check_cmd + ([] if voiced else ["--text-only"])
        rc = sh([PY] + cc, folder, {} if voiced else {"TEXT_ONLY": "1"})
        if rc == 0:
            return True, voiced, False
        if os.path.exists(os.path.join(folder, "out", "card_check_failed")):
            return False, voiced, True
    return False, False, False


def upload(mp4, asset, ctype="video/mp4"):
    rel = api("GET", f"/repos/{REPO}/releases/tags/reels")
    for a in rel["assets"]:
        if a["name"] == asset:
            api("DELETE", a["url"])
    up = api("POST", f"https://uploads.github.com/repos/{REPO}/releases/{rel['id']}/assets?name={asset}",
             raw_body=open(mp4, "rb").read(), ctype=ctype, timeout=900)
    if up.get("size") != os.path.getsize(mp4):
        raise RuntimeError("upload size does not match")
    return up["browser_download_url"]


def listener_ok():
    """Does whisper-cli start on this computer? A crash (e.g. -4 = built for another CPU) or a missing program = no."""
    import wave
    wav = os.path.join(HERE, "out", "listen_test.wav")
    os.makedirs(os.path.dirname(wav), exist_ok=True)
    with wave.open(wav, "wb") as h:
        h.setnchannels(1); h.setsampwidth(2); h.setframerate(16000); h.writeframes(b"\0\0" * 32000)
    model = os.environ.get("WHISPER_MODEL", os.path.expanduser("~/.local/share/whisper.cpp/models/ggml-base.bin"))
    try:
        rc = subprocess.run([os.environ.get("WHISPER_BIN", "whisper-cli"), "-m", model, "-l", "en", "-np", "-nt", "-f", wav],
                            capture_output=True, timeout=300).returncode
    except (OSError, subprocess.TimeoutExpired) as e:
        rc = type(e).__name__
    print(f"listening tool (whisper): {'works' if rc == 0 else f'BROKEN ({rc})'}", flush=True)
    return rc == 0


def fix_listener():
    """GitHub keeps one ready-made whisper-cli, built for the CPU of the machine that made it; on another CPU it crashes, hears
    nothing, and every reel of that job came out silent (found 2026-12-22, test 50997400776). So test it first; broken = build one
    here that runs on any CPU (GGML_NATIVE=OFF, ~2 min). Still broken = the job fails and is built again by the next run."""
    if listener_ok() or not os.environ.get("GITHUB_ACTIONS"):
        return
    src, home = "/tmp/wcpp_any", os.path.expanduser("~/whisper_any")
    os.makedirs(home, exist_ok=True)
    for cmd in (["git", "clone", "-q", "--depth", "1", "--branch", "v1.9.6", "https://github.com/ggml-org/whisper.cpp", src],
                ["cmake", "-S", src, "-B", src + "/build", "-DBUILD_SHARED_LIBS=OFF", "-DWHISPER_BUILD_TESTS=OFF", "-DCMAKE_BUILD_TYPE=Release", "-DGGML_NATIVE=OFF"],
                ["cmake", "--build", src + "/build", "-j", "4", "--target", "whisper-cli"]):
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, timeout=900)
    shutil.copy2(src + "/build/bin/whisper-cli", home)
    os.environ["WHISPER_BIN"] = os.path.join(home, "whisper-cli")
    os.environ["PATH"] = home + os.pathsep + os.environ["PATH"]   # Top 10 Decks calls it by name
    if not listener_ok():
        raise RuntimeError("the listening tool (whisper) does not work on this machine")


def build_quiz(job):
    """Saturday Quiz (weekly/quiz/quiz.py): its own look, voices and texts for every platform."""
    folder, g = os.path.join(HERE, "quiz"), job["game"]
    os.makedirs(os.path.join(folder, "out"), exist_ok=True)
    uf = os.path.join(folder, "out", "used.json")
    json.dump(load(STATE_REL, {}).get("ideas", {}).get("quiz_used", {}).get(g, []), open(uf, "w"))
    d = dt.date.fromisoformat(job["date"])
    label, asset = f"Quiz: {GAME_NAME[g]} ({d:%b} {d.day})", f"quiz-{g}-{job['date']}.mp4"
    if sh([PY, "quiz.py", "--slot", job["date"], "--game", g, "--used", uf], folder) != 0:
        return {"ok": False, "why": f"Quiz {g} build failed (prices, cards, pictures or video)", "label": label}
    info = json.load(open(os.path.join(folder, "out", "info.json"), encoding="utf-8"))
    t = info["texts"]
    keep = os.path.join(HERE, "out", asset)
    os.makedirs(os.path.dirname(keep), exist_ok=True)
    shutil.copy2(os.path.join(folder, "out", "quiz.mp4"), keep)
    open(keep[:-4] + ".txt", "w", encoding="utf-8").write("\n\n---\n\n".join(f"{k}:\n{v}" for k, v in t.items()) + "\n")
    result = {"ok": True, "label": label, "at": job["at"], "asset": asset, "voice": info["voice"], "title": t["title"], "made": {}, "kind": "quiz", "game": g,
              "variants": {}, "idea_state": {"quiz": info["quiz"]}, "card3d": {"ok": True, "why": "flat cards, sharpened"}, "prices": info["prices"]}
    if DRY:
        print(f"DRY RUN: would upload {asset} and queue '{label}' at {job['at']}, hold: {info['hold']}")
        return result
    if filled(load(QUEUE_REL, []), job["at"], "quiz"):
        return {"ok": True, "label": label, "why": "slot was filled meanwhile, nothing queued"}
    url = upload(keep, asset)
    result["item"] = {"at": job["at"], "label": label, "game": g, "ig_url": url, "url": url, "title": t["title"], "caption": t["ig"], "done": {}, "ig_by_hand": True,
                      "th_text": t["th"], "x_text": t["x"], "tt_text": t["tt"], "yt_title": t["yt"]}
    if info["hold"]:  # something is not right: waits for the owner's 👍
        result["item"]["hold"] = "; ".join(info["hold"])[:300]
    print(f"BUILT + UPLOADED: {label} for {job['at']} (New York) | {asset} | prices {info['prices']}")
    return result


def build_combo(job):
    """Meta Decks - Combos (weekly/combos/): the long video (two machines) and the short, from the script the cloud helper wrote on Friday."""
    folder, g, ver = os.path.join(HERE, "combos"), job["game"], "short" if job["kind"] == "combo-short" else "long"
    script = os.path.join(HERE, job["script"])
    deck = json.load(open(script, encoding="utf-8"))["deck"]
    label = f"Meta Decks - Combos: {deck} ({ver})"
    asset = f"combo-{re.sub(r'[^a-z0-9]+', '-', deck.lower()).strip('-')}-{ver}-{job['date']}.mp4"
    keep = os.path.join(HERE, "out", asset)
    os.makedirs(os.path.dirname(keep), exist_ok=True)
    online = bool(os.environ.get("GITHUB_ACTIONS"))
    role = "help" if job["kind"] == "combo-help" else "lead" if ver == "long" and online else "all"
    run = os.environ.get("GITHUB_RUN_ID", "mac") + "-" + os.environ.get("GITHUB_RUN_ATTEMPT", "1")
    if sh([PY, "combo.py", "--script", script, "--ver", ver, "--role", role, "--run", run, "--out", keep], folder) != 0:
        return {"ok": False, "why": f"Combos {g} {ver} ({role}) failed (script, cards, voice or video)", "label": label, "voice": COMBO_VOICE}
    if role == "help":
        return {"ok": True, "label": label + " helper", "voice": COMBO_VOICE}
    info = json.load(open(os.path.join(folder, "out", "info.json"), encoding="utf-8"))
    t = info["texts"]
    open(keep[:-4] + ".txt", "w", encoding="utf-8").write("\n\n---\n\n".join(f"{k}:\n{v}" for k, v in t.items() if k != "chapters") + f"\n\n---\n\nhold: {info['hold']}\n")
    result = {"ok": True, "label": label, "at": job["at"], "asset": asset, "voice": info["voice"], "title": t["title"], "made": {}, "kind": job["kind"], "game": g, "variants": {},
              "card3d": {"ok": True, "why": "flat cards, sharpened"},
              "idea_state": {"combo": {"deck": deck, "date": job["date"], "lines": info["first_lines"]}} if ver == "long" else {}}
    if DRY:
        print(f"DRY RUN: would upload {asset} and queue '{label}' at {job['at']}, hold: {info['hold']}")
        return result
    if filled(load(QUEUE_REL, []), job["at"], job["kind"]):
        return {"ok": True, "label": label, "voice": info["voice"], "why": "slot was filled meanwhile, nothing queued"}
    url = upload(keep, asset)
    result["item"] = {"at": job["at"], "label": label, "game": g, "ig_url": url, "url": url, "title": t["title"], "caption": t["ig"], "done": {},
                      "th_text": t["th"], "x_text": t["x"], "tt_text": t["tt"]}
    if ver == "long":
        result["item"].update(yt_title=t["yt_title"], yt_desc=t["yt_desc"], yt_tags=t["yt_tags"],
                              thumb=upload(os.path.join(folder, "out", "thumb.jpg"), asset[:-4] + "-thumb.jpg", "image/jpeg"))
    if info["hold"]:  # something is not sure: waits for the owner's 👍
        result["item"]["hold"] = "; ".join(info["hold"])[:300]
    print(f"BUILT + UPLOADED: {label} for {job['at']} (New York) | {asset}")
    return result


def build(job):
    if job["kind"] == "combo-help":
        return build_combo(job)
    fix_listener()
    if job["kind"].startswith("combo"):
        return build_combo(job)
    if job["kind"] == "quiz":
        return build_quiz(job)
    if job["kind"] == "selftest-3d":  # dry-run check of the 3D cards + upscaler on GitHub (2026-12-17); queues nothing
        import card3d
        return {"ok": True, "selftest": card3d.selftest()}
    if job["kind"] == "idea-sample":  # sample of an idea the owner approved (2026-12-22); queues nothing
        import idea_sample
        return idea_sample.build(job["id"][5:])
    state = load(STATE_REL, {})
    kind, voice, made = job["kind"], job["voice"], {}  # made = the opening used, so the Score Keeper can learn from it
    c3f = os.path.join(HERE, "out", "card3d.json")  # written by card3d.py prep during the render (3D cards + upscale)
    if os.path.exists(c3f):
        os.remove(c3f)
    out_dir = os.path.join(HERE, "out")
    os.makedirs(out_dir, exist_ok=True)
    if kind == "top10":
        folder = os.path.join(HERE, "topdecks")
        g = job["game"]
        if sh([PY, "build.py" if g == "op" else "build_ygo.py", "--end", job["date"]], folder) != 0:
            return {"ok": False, "why": f"Top 10 {g} build failed (data or texts)"}
        ep = max(glob.glob(os.path.join(folder, "episodes", f"{job['date']}-{g}-top*.json")), key=os.path.getmtime)
        stem = os.path.splitext(os.path.basename(ep))[0]
        mp4 = os.path.join(folder, "out", stem + ".mp4")
        ok, voiced, cc_bad = render_and_check(folder, ep, mp4, voice, ["check.py", ep, mp4])
        txt = open(os.path.join(folder, "out", stem + ".txt"), encoding="utf-8").read().strip().split("\n")
        label, asset = f"Top 10 Decks: {GAME_NAME[g]} {job['date']}", f"top10-{g}-{job['date']}.mp4"
        series, extra_state = f"Top 10 Decks - {GAME_NAME[g]}", {"hook_log": json.load(open(os.path.join(folder, "data", "hook_log.json")))}
        info = {}
    elif kind in IDEAS:
        name, script, asset_stem = IDEAS[kind]
        folder = os.path.join(HERE, "ideas")
        for f in glob.glob(os.path.join(folder, "out", "*")):
            os.remove(f) if os.path.isfile(f) else None
        os.makedirs(os.path.join(folder, "out"), exist_ok=True)
        ist = state.get("ideas", {})
        n_done = len([b for b in state.get("built", []) if b.get("label", "").startswith(name + ":")])
        hook = n_done
        hooks_file = os.path.join(folder, "data", kind.replace("-", "_") + "_hooks.json")
        if os.path.exists(hooks_file):  # rulings carry their own hook
            count = len(json.load(open(hooks_file, encoding="utf-8")))
            before = ist.get("hooks_used", {}).get(kind, [])[-1:] or ([(n_done - 1) % count] if n_done else [])
            seen = lean.best(kind + "-hook", list(range(count)), before)  # what our own study says; None = in turn, as before
            hook = n_done % count if seen is None else seen
            made[kind + "-hook"] = hook
        cmd = [PY, os.path.join("series", script), "--slot", job["date"], "--game", job["game"], "--hook", str(hook)]
        if kind == "holos":
            uf = os.path.join(folder, "out", "used.json")
            json.dump(ist.get("holos_used", {}).get(job["game"], []), open(uf, "w"))
            cmd += ["--used", uf]
        if kind == "after-launch":
            uf = os.path.join(folder, "out", "done.json")
            json.dump(ist.get("after_launch_done", {}).get(job["game"], []), open(uf, "w"))
            cmd += ["--done", uf]
        if kind == "rulings":
            uf = os.path.join(folder, "out", "used.json")
            json.dump(ist.get("rulings_used", []), open(uf, "w"))
            cmd += ["--used", uf]
        if sh(cmd, folder) != 0:
            return {"ok": False, "why": f"{name} {job['game']} episode build failed (data, bank or texts)"}
        info = json.load(open(os.path.join(folder, "out", "info.json"), encoding="utf-8"))
        stem = info["stem"]
        ep = os.path.join(folder, "episodes", stem + ".json")
        mp4 = os.path.join(folder, "out", stem + ".mp4")
        ok, voiced, cc_bad = render_and_check(folder, ep, mp4, voice, ["check.py", ep, mp4])
        txt = open(os.path.join(folder, "out", stem + ".txt"), encoding="utf-8").read().strip().split("\n")
        rest = re.sub(r"^(One Piece|Yu-Gi-Oh!)\s*", "", info.get("title", "")).strip()
        label = f"{name}: {GAME_NAME[job['game']]} {rest or job['date']}"
        asset = f"{asset_stem}-{job['game']}-{job['date']}.mp4"
        series, extra_state = f"{name} - {info.get('title') or GAME_NAME[job['game']]}", {}
        info["idea_state"] = {k: info[k] for k in ("used", "done", "bank_id") if k in info}
    else:
        folder = os.path.join(HERE, "decklists")
        for f in glob.glob(os.path.join(folder, "out", "*")):
            os.remove(f) if os.path.isfile(f) else None
        os.makedirs(os.path.join(folder, "out"), exist_ok=True)
        recent = os.path.join(folder, "out", "recent.json")
        json.dump(state.get("wording", {}), open(recent, "w"))
        cmd = [PY, "build.py", kind, "--date", job["date"], "--seed", job["id"], "--recent", recent]
        if job.get("code"):
            cmd += ["--code", job["code"]]
            counts = state.get("op_counts", {}).get(job["code"])
            if counts:
                cf = os.path.join(folder, "out", "counts.json")
                json.dump(counts, open(cf, "w"))
                cmd += ["--counts", cf]
        if kind.endswith("meta"):
            cmd += ["--avoid", ",".join(state.get("meta_used", {}).get(GAME[kind], [])[-4:])]
        if sh(cmd, folder) != 0:
            if kind == "op-starter" and job.get("code") and not op_has_list(job["code"], state):
                return {"ok": False, "why": f"{job['code']}: Limitless has no decklist; add checked counts to weekly/state.json op_counts"}
            return {"ok": False, "why": f"{kind} build failed (data, counts or texts){' for ' + job['code'] if job.get('code') else ''}"}
        info = json.load(open(os.path.join(folder, "out", "info.json"), encoding="utf-8"))
        ep = os.path.join(folder, "episodes", "episode.json")
        mp4 = os.path.join(folder, "out", "reel.mp4")
        ok, voiced, cc_bad = render_and_check(folder, ep, mp4, voice, ["check.py", ep, mp4])
        txt = open(os.path.join(folder, "out", "post.txt"), encoding="utf-8").read().strip().split("\n")
        label, asset = info["label"], info["asset"]
        series, extra_state = label.replace("Deck List: ", "Deck List - ").rsplit(" (", 1)[0], {}
    if not ok:
        return {"ok": False, "why": ("card picture check failed: NOT queued (owner rule)" if cc_bad else "checks failed"), "label": label}
    made.update({b: v for b, v in (info.get("variants") or {}).items() if re.search(r"fact|hook|screen", b)})
    made.update({"top10-hook": e["id"] for e in extra_state.get("hook_log", []) if e.get("week") == job["date"] and e.get("game") == job["game"]})
    title = txt[0].replace("YouTube title:", "").strip() if txt[0].startswith("YouTube title:") else ""
    caption = "\n".join(txt[1:] if title else txt).strip()
    tp = text_problems(title, caption)
    if tp:
        return {"ok": False, "why": "; ".join(tp), "label": label}
    keep = os.path.join(out_dir, asset)
    shutil.copy2(mp4, keep)
    open(keep[:-4] + ".txt", "w", encoding="utf-8").write("\n".join(txt) + "\n")
    used_voice = None
    if voiced:  # the voice really used (a new voice can fall back, see render_and_check)
        used_voice = json.load(open(os.path.join(folder, "public", "run", "voice.json"), encoding="utf-8"))[0]["voice"]
    result = {"ok": True, "label": label, "at": job["at"], "asset": asset, "voice": used_voice, "title": title, "made": made,
              "kind": kind, "game": job["game"], "code": job.get("code"), "deck": info.get("deck"), "variants": info.get("variants") or {},
              "log_row": (f"| {job['date']} | {series} | {used_voice} ({gender(used_voice)}) |" if used_voice else None),
              "hook_log": [e for e in extra_state.get("hook_log", []) if e.get("week") == job["date"]],
              "idea_state": info.get("idea_state") or {},
              "card3d": json.load(open(c3f)) if os.path.exists(c3f) else {"ok": False, "why": "3D step did not run"}}
    if DRY:
        print(f"DRY RUN: would upload {asset} and queue '{label}' at {job['at']} ({'voice ' + voice if voiced else 'text-only'})")
        print("title:", title)
        print(caption)
        return result
    # never queue twice: someone may have filled the slot meanwhile
    if filled(load(QUEUE_REL, []), job["at"], kind):
        return {"ok": True, "label": label, "why": "slot was filled meanwhile, nothing queued"}
    url = upload(mp4, asset)
    result["item"] = {"at": job["at"], "label": label, "game": job["game"], "ig_url": url, "url": url, "title": title,
                      "caption": caption, "done": {}}
    wrong = ([] if result["card3d"].get("ok") else ["3D cards missing (%s)" % (result["card3d"].get("why") or "no reason given")]) + ([] if used_voice else ["no voice"])
    if wrong:   # owner, 2026-12-22: "If something wrong, it shouldn't be posted": waits for their 👍 (scripts/hold.py)
        result["item"]["hold"] = "; ".join(wrong)[:300]
    print(f"BUILT + UPLOADED: {label} for {job['at']} (New York) | {asset} | {'voice ' + voice if voiced else 'text-only'}")
    return result


def queue(results):
    """ONE read-modify-write for all of a run's reels (queue + state + voice log + hook log), retried on a clash, then
    re-read from GitHub to confirm every item is there (2026-12-14: two fast queue_reel.py runs once dropped an item)."""
    good = [r for r in results if r.get("ok") and r.get("item")]
    if not good:
        print("nothing to queue")
        return []
    if DRY:
        for r in good:
            print("DRY RUN: would queue", r["label"], r["item"]["at"])
        return [r["label"] for r in good]

    for r in good:
        r["item"]["made_at"] = now_ny().strftime("%Y-%m-%d %H:%M")  # the alarms count from here (slots.kit_due)

    def q_change(old):
        items = json.loads(old) if old else []
        add = [r["item"] for r in good if not any(i.get("label") == r["label"] for i in items) and not filled(items, r["item"]["at"], r["kind"])]
        return json.dumps(items + add, indent=1, ensure_ascii=False) if add else None

    def s_change(old):
        s = json.loads(old) if old else {}
        for r in good:
            g = r["game"]
            if r.get("code"):
                d = s.setdefault("starters", {}).setdefault(g, {}).setdefault("done", [])
                if r["code"] not in d:
                    d.append(r["code"])
            if r["kind"].endswith("meta") and r.get("deck"):
                s.setdefault("meta_used", {}).setdefault(g, []).append(r["deck"])
                s["meta_used"][g] = s["meta_used"][g][-8:]
            for beat, i in r["variants"].items():
                s.setdefault("wording", {}).setdefault(beat, []).append(i)
                s["wording"][beat] = s["wording"][beat][-4:]
            ist = r.get("idea_state") or {}
            ideas = s.setdefault("ideas", {})
            if r["kind"] in ("holos", "joey-aces") and ist.get("used"):
                lst = ideas.setdefault("holos_used", {}).setdefault(g, [])
                lst += [u for u in ist["used"] if u not in lst]
            if r["kind"] == "after-launch" and ist.get("done"):
                lst = ideas.setdefault("after_launch_done", {}).setdefault(g, [])
                if ist["done"] not in lst:
                    lst.append(ist["done"])
            if r["kind"] == "rulings" and ist.get("bank_id"):
                lst = ideas.setdefault("rulings_used", [])
                if ist["bank_id"] not in lst:
                    lst.append(ist["bank_id"])
            if r["kind"] == "quiz" and ist.get("quiz"):
                lst = ideas.setdefault("quiz_used", {}).setdefault(g, [])
                if not any(u.get("at") == ist["quiz"]["at"] for u in lst):
                    lst.append(ist["quiz"])
            if r["kind"] == "combo-long" and ist.get("combo"):
                lst = ideas.setdefault("combo_used", {}).setdefault(g, [])
                if not any(u.get("date") == ist["combo"]["date"] for u in lst):
                    lst.append(ist["combo"])
                ideas["combo_used"][g] = lst[-30:]
            s.setdefault("built", []).append({"at": r["item"]["at"], "label": r["label"], "asset": r["asset"], "voice": r["voice"] or "text-only",
                                              "made": r.get("made") or {}, "first": r["item"]["caption"].split("\n")[0].strip()})
            for b, v in (r.get("made") or {}).items():
                if b == r["kind"] + "-hook":
                    ideas["hooks_used"] = dict(ideas.get("hooks_used", {}), **{r["kind"]: (ideas.get("hooks_used", {}).get(r["kind"], []) + [v])[-6:]})
        s["built"] = s.get("built", [])[-60:]
        return json.dumps(s, indent=1, ensure_ascii=False) + "\n"

    def l_change(old):
        old = old or ""
        rows = [r["log_row"] for r in sorted(good, key=lambda r: r["item"]["at"]) if r.get("log_row") and r["log_row"] not in old]
        return (old.rstrip("\n") + "\n" + "\n".join(rows) + "\n") if rows else None

    def h_change(old):
        log = json.loads(old) if old else []
        mine = [e for r in good for e in r.get("hook_log") or []]
        if not mine:
            return None
        weeks = {e["week"] for e in mine}
        keys = {(e["week"], e.get("game")) for e in mine}
        return json.dumps([e for e in log if (e.get("week"), e.get("game")) not in keys] + mine, indent=1, ensure_ascii=False)

    push_files({QUEUE_REL: q_change, STATE_REL: s_change, LOG_REL: l_change, "weekly/topdecks/data/hook_log.json": h_change},
               "Weekly build: queued " + ", ".join(r["label"] for r in good))
    live = json.loads(read_main(QUEUE_REL) or "[]")
    ok = [r["label"] for r in good if any(i.get("label") == r["label"] and i.get("at") == r["item"]["at"] for i in live)]
    for r in good:
        print(("CONFIRMED on GitHub: " if r["label"] in ok else "MISSING after save: ") + r["label"] + " at " + r["item"]["at"])
    if len(ok) != len(good):
        raise SystemExit("some reels are not in the queue after saving")
    return ok


def rulings_bank():
    """Weeks the researched rulings bank still covers (each game uses one a week).
    The watchdog warns when under 4 (task 2026-12-15)."""
    used = set(load(STATE_REL, {}).get("ideas", {}).get("rulings_used", []))
    left = {}
    for g in ("op", "ygo"):
        left[g] = sum(json.load(open(f, encoding="utf-8"))["id"] not in used
                      for f in glob.glob(os.path.join(HERE, "ideas", "bank", g, "ruling-*.json")))
    weeks = min(left.values())
    return {"weeks_left": weeks, "detail": ", ".join(f"{k}: {v}" for k, v in left.items())}


def quiz_bank():
    """Saturdays the quiz cards still cover (weekly/quiz/bank.py); the watchdog warns when under 4."""
    sys.path.insert(0, os.path.join(HERE, "quiz"))
    import bank
    used = load(STATE_REL, {}).get("ideas", {}).get("quiz_used", {})
    left = {g: len({r[0] for r in bank.R3[g]} - {u.get("r3") for u in used.get(g, [])}) for g in ("ygo", "op")}
    return {"weeks_left": min(left.values()), "detail": ", ".join(f"{k}: {v}" for k, v in left.items())}


def report(monday=None, results=None):
    """data/weekly_build.json for the watchdog: when the build last ran and which reel that should be made by now is still missing."""
    monday_d, missing = plan(monday)
    status = {"last_run": now_ny().isoformat(timespec="minutes"), "week": monday_d.isoformat(),
              "missing": [f"{j['at']} {j['kind']}" + (f" {j['code']}" if j.get("code") else "") for j in missing],
              "results": results or []}
    if not missing:
        status["last_ok"] = status["last_run"]
    status["rulings_bank"] = rulings_bank()
    status["quiz_bank"] = quiz_bank()
    # owner, 2026-12-25: "Do not skip ... if there is a list that you cannot find, notify me through Discord. I will find it for you":
    # the next One Piece starters in order that have no card counts (Limitless or state.json op_counts), told by the watchdog days ahead
    try:
        state, cats = load(STATE_REL, {}), catalogs()
        done = set(state.get("starters", {}).get("op", {}).get("done", []))
        status["op_lists_needed"] = [c for c in [c for c in cats["op"] if c not in done][:3] if not op_has_list(c, state)]
    except Exception as error:
        print(f"op lists check skipped ({type(error).__name__})", file=sys.stderr)

    def change(old):
        s = json.loads(old) if old else {}
        s.update(status)
        return json.dumps(s, indent=1, ensure_ascii=False)
    if not DRY:
        push_files({STATUS_REL: change}, "Weekly build: status")
    print(json.dumps(status, indent=1))


def mark_start():
    def change(old):
        s = json.loads(old) if old else {}
        s["last_start"] = now_ny().isoformat(timespec="minutes")
        return json.dumps(s, indent=1, ensure_ascii=False)
    if not DRY:
        push_files({STATUS_REL: change}, "Weekly build: started")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    week = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--week=")), None) or os.environ.get("WEEK") or None
    if cmd == "due":
        # GitHub reads this command's printed answer, so it may print ONLY yes or no; every other line goes to the log
        # (Jan 1, 2027: "Saved to GitHub: Combo facts" got mixed in and the Friday 4 AM run failed).
        with contextlib.redirect_stdout(sys.stderr):
            try:      # Friday just after midnight: tournament results + winning lists for the Script Writer at 1 AM (was 4 and 5 AM until 2027-01-02)
                sys.path.insert(0, os.path.join(HERE, "combos"))
                import facts
                if not DRY:
                    facts.refresh()
            except Exception as e:
                print("combo facts not saved:", type(e).__name__, file=sys.stderr)
            answer = "yes" if due() else "no"
        print(answer)
    elif cmd == "plan":
        only = os.environ.get("ONLY", "").strip()
        if re.fullmatch(r"idea-\d{1,6}", only):
            monday, jobs = now_ny().date(), [{"id": only, "kind": "idea-sample", "at": "", "date": "", "game": "", "voice": ""}]
        else:
            monday, jobs = plan(week)
            jobs = with_helpers(jobs)
        if only:
            jobs = [j for j in jobs if any(o.strip() in j["id"] for o in only.split(","))]
        if only == "selftest-3d":
            jobs = [{"id": "selftest-3d", "kind": "selftest-3d", "at": "", "date": "", "game": "", "voice": ""}]
        print(f"week of {monday}: {len(jobs)} slot(s) to build", file=sys.stderr)
        for j in jobs:
            print("  ", j, file=sys.stderr)
        if jobs:
            mark_start()
        out = json.dumps(jobs)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as h:
                h.write(f"jobs={out}\nany={'yes' if jobs else 'no'}\n")
        print(out)
    elif cmd == "build":
        job = json.loads(sys.argv[2])
        try:
            res = build(job)
        except Exception as e:
            res = {"ok": False, "why": f"{type(e).__name__}: {e}"}
        res["id"] = job["id"]
        print("RESULT:", json.dumps(res, ensure_ascii=False))
        os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
        json.dump(res, open(os.path.join(HERE, "out", "result-%s.json" % job["id"]), "w"), ensure_ascii=False)
        sys.exit(0 if res.get("ok") else 1)
    elif cmd in ("queue", "report"):
        res = []
        for f in sys.argv[2:]:
            try:
                res.append(json.load(open(f)))
            except Exception:
                pass
        if cmd == "queue":
            queue(res)
        report(week, [{k: r.get(k) for k in ("id", "ok", "label", "why", "voice", "card3d")} for r in res])
