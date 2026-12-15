"""Weekly reel build on GitHub (workflow "weekly-build", added 2026-12-14). The owner's Mac can be off.

Owner, 2026-12-14: "i want them to be auto build and i mean everything without my interference please because there is
too much to be able to track and i am very limited" + "i want it to happen without my mac being awake".

Builds next week's Deck List reels + the Top 10 Decks reel for their slots (New York time), checks them, uploads the
mp4 to the release "reels" and adds them to data/scheduled_reels.json exactly like ~/Treasure Map/queue_reel.py does
(same fields; the bot posts them). Only what is missing is built (safe to run many times).

    python3 weekly/run.py due                 -> "yes" when a build should start now (Fri-Sun, next week has empty slots,
                                                 no attempt in the last 3 h; FORCE=1 = always)
    python3 weekly/run.py plan [--week D]     -> the missing slots as JSON (for the workflow matrix)
    python3 weekly/run.py build '<job json>'  -> build, check, upload, queue one slot
    python3 weekly/run.py report              -> saves data/weekly_build.json (the watchdog reads it)
DRY_RUN=1: builds and checks everything, uploads nothing, queues nothing, saves nothing (the videos stay in weekly/out/).

Slots (owner's schedule, rules.md): Mon 7 AM YGO starter · Mon 2 PM Top 10 Decks (One Piece on week A = Mondays
Dec 21 2026, Jan 4 2027, every 2 weeks) · Tue 2 PM YGO meta · Wed 7 AM OP starter · Thu 2 PM OP meta ·
Fri 7 AM YGO starter · Sat 7 AM OP starter.
TODO: Yu-Gi-Oh! Top 10 Decks (week B) needs the YGO branch of topdecks/build.py (YGOPRODeck Tournament Meta Decks);
until then week B's Monday 2 PM slot is not built here.
Rules kept: a reel that fails the card picture check is never queued (the slot stays empty and the watchdog says so);
a voiced reel whose names are not heard right is retried with other spellings/speeds, then made text-only (voice is
optional). Voices rotate F/M (owner 2026-12-13), logged in weekly/voice_log.md (the source copy; the Mac copy
accounts/treasure-map/voice_log.md is kept in step by accounts/treasure-map/voice_log_sync.py).
"""
import datetime as dt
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
from common import (NY, REPO, VOICES, api, gender, get, last_gender, now_ny, push_files, read_main,  # noqa: E402
                    text_problems)

SITE = os.path.dirname(HERE)
DRY = os.environ.get("DRY_RUN") == "1"
PY = os.environ.get("PY") or sys.executable
WEEK_A = dt.date(2026, 12, 21)        # Top 10 Decks: One Piece on week A, Yu-Gi-Oh! on week B (games swap weekly)
SLOTS = [  # (weekday, time, kind)
    (0, "07:00", "ygo-starter"), (0, "14:00", "top10"), (1, "14:00", "ygo-meta"), (2, "07:00", "op-starter"),
    (3, "14:00", "op-meta"), (4, "07:00", "ygo-starter"), (5, "07:00", "op-starter")]
GAME = {"ygo-starter": "ygo", "ygo-meta": "ygo", "op-starter": "op", "op-meta": "op", "top10": "op"}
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


def next_monday(today):
    """Fri-Sun: next week. Monday: this week (catch-up for anything still empty)."""
    return today if today.weekday() == 0 else today + dt.timedelta(days=(7 - today.weekday()) % 7 or 7)


def filled(queue, at, kind):
    for i in queue:
        if i.get("at") != at:
            continue
        lab = i.get("label", "").lower()
        if (kind == "top10" and lab.startswith("top 10 decks")) or (kind != "top10" and lab.startswith("deck list")):
            return True
    return False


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


def plan(week=None):
    today = now_ny().date()
    monday = dt.date.fromisoformat(week) if week else next_monday(today)
    queue = load(QUEUE_REL, [])
    state = load(STATE_REL, {})
    log = load(LOG_REL, "")
    jobs, cats = [], None
    taken = {"ygo": [], "op": []}
    for wd, hm, kind in SLOTS:
        day = monday + dt.timedelta(days=wd)
        at = f"{day.isoformat()} {hm}"
        if filled(queue, at, kind) or dt.datetime.fromisoformat(at).replace(tzinfo=NY) < now_ny() + dt.timedelta(hours=2):
            continue
        job = {"id": f"{day.isoformat()}-{kind}", "at": at, "date": day.isoformat(), "kind": kind, "game": GAME[kind]}
        if kind == "top10":
            # the ranking counts the 7 days up to Monday: build it from Sunday (NY) on, so the weekend's events count
            if now_ny().date() < day - dt.timedelta(days=1) and os.environ.get("ONLY", "").find("top10") < 0:
                print(f"{at} Top 10 waits for Sunday (fresh weekend results)", file=sys.stderr)
                continue
            if (monday - WEEK_A).days % 14:
                print(f"TODO: {at} is a Yu-Gi-Oh! Top 10 week: YGO branch of topdecks/build.py not built yet, slot skipped", file=sys.stderr)
                continue
        if kind.endswith("starter"):
            cats = cats or catalogs()
            g = GAME[kind]
            done = set(state.get("starters", {}).get(g, {}).get("done", []))
            nxt = next((c for c in cats[g] if c not in done and c not in taken[g]), None)
            if not nxt:
                print(f"no next {g} starter in the catalog", file=sys.stderr)
                continue
            taken[g].append(nxt)
            job["code"] = nxt
        jobs.append(job)
    # voices: female one time, male the next (owner 2026-12-13), random within the gender, in posting order
    g = last_gender(log)
    rng = random.Random(monday.isoformat())
    for job in jobs:
        g = "M" if g == "F" else "F"
        job["voice"] = rng.choice(VOICES[g])
    return monday, jobs


def due():
    if os.environ.get("FORCE") == "1":
        return True
    now = now_ny()
    if now.weekday() not in (4, 5, 6, 0):
        return False
    status = load(STATUS_REL, {})
    last = status.get("last_start")
    if last and (now - dt.datetime.fromisoformat(last)).total_seconds() < 3 * 3600:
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
    for extra, voiced in tries:
        if sh(["node", "render.mjs", episode, mp4], folder, dict(node_env, **extra)) != 0:
            print("render failed" + (" (a name was not heard right)" if voiced else ""), flush=True)
            continue
        cc = check_cmd + ([] if voiced else ["--text-only"])
        rc = sh([PY] + cc, folder, {} if voiced else {"TEXT_ONLY": "1"})
        if rc == 0:
            return True, voiced, False
        if os.path.exists(os.path.join(folder, "out", "card_check_failed")):
            return False, voiced, True
    return False, False, False


def upload(mp4, asset):
    rel = api("GET", f"/repos/{REPO}/releases/tags/reels")
    for a in rel["assets"]:
        if a["name"] == asset:
            api("DELETE", a["url"])
    up = api("POST", f"https://uploads.github.com/repos/{REPO}/releases/{rel['id']}/assets?name={asset}",
             raw_body=open(mp4, "rb").read(), ctype="video/mp4", timeout=900)
    if up.get("size") != os.path.getsize(mp4):
        raise RuntimeError("upload size does not match")
    return up["browser_download_url"]


def build(job):
    state = load(STATE_REL, {})
    kind, voice = job["kind"], job["voice"]
    out_dir = os.path.join(HERE, "out")
    os.makedirs(out_dir, exist_ok=True)
    if kind == "top10":
        folder = os.path.join(HERE, "topdecks")
        if sh([PY, "build.py", "--end", job["date"]], folder) != 0:
            return {"ok": False, "why": "Top 10 build failed (data or texts)"}
        ep = max(glob.glob(os.path.join(folder, "episodes", f"{job['date']}-op-top*.json")), key=os.path.getmtime)
        stem = os.path.splitext(os.path.basename(ep))[0]
        mp4 = os.path.join(folder, "out", stem + ".mp4")
        ok, voiced, cc_bad = render_and_check(folder, ep, mp4, voice, ["check.py", ep, mp4])
        txt = open(os.path.join(folder, "out", stem + ".txt"), encoding="utf-8").read().strip().split("\n")
        label, asset = f"Top 10 Decks: One Piece {job['date']}", f"top10-op-{job['date']}.mp4"
        series, extra_state = "Top 10 Decks - One Piece", {"hook_log": json.load(open(os.path.join(folder, "data", "hook_log.json")))}
        info = {}
    else:
        folder = os.path.join(HERE, "decklists")
        for f in glob.glob(os.path.join(folder, "out", "*")):
            os.remove(f) if os.path.isfile(f) else None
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
            if kind == "op-starter" and job.get("code") and job["code"] not in state.get("op_counts", {}):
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
    title = txt[0].replace("YouTube title:", "").strip() if txt[0].startswith("YouTube title:") else ""
    caption = "\n".join(txt[1:] if title else txt).strip()
    tp = text_problems(title, caption)
    if tp:
        return {"ok": False, "why": "; ".join(tp), "label": label}
    keep = os.path.join(out_dir, asset)
    shutil.copy2(mp4, keep)
    open(keep[:-4] + ".txt", "w", encoding="utf-8").write("\n".join(txt) + "\n")
    used_voice = voice if voiced else None
    result = {"ok": True, "label": label, "at": job["at"], "asset": asset, "voice": used_voice, "title": title,
              "kind": kind, "game": job["game"], "code": job.get("code"), "deck": info.get("deck"), "variants": info.get("variants") or {},
              "log_row": (f"| {job['date']} | {series} | {used_voice} ({gender(used_voice)}) |" if used_voice else None),
              "hook_log": [e for e in extra_state.get("hook_log", []) if e.get("week") == job["date"]]}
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
            s.setdefault("built", []).append({"at": r["item"]["at"], "label": r["label"], "asset": r["asset"], "voice": r["voice"] or "text-only"})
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
        return json.dumps([e for e in log if not (e.get("week") in weeks and e.get("game") == "op")] + mine, indent=1, ensure_ascii=False)

    push_files({QUEUE_REL: q_change, STATE_REL: s_change, LOG_REL: l_change, "weekly/topdecks/data/hook_log.json": h_change},
               "Weekly build: queued " + ", ".join(r["label"] for r in good))
    live = json.loads(read_main(QUEUE_REL) or "[]")
    ok = [r["label"] for r in good if any(i.get("label") == r["label"] and i.get("at") == r["item"]["at"] for i in live)]
    for r in good:
        print(("CONFIRMED on GitHub: " if r["label"] in ok else "MISSING after save: ") + r["label"] + " at " + r["item"]["at"])
    if len(ok) != len(good):
        raise SystemExit("some reels are not in the queue after saving")
    return ok


def report(monday=None, results=None):
    """data/weekly_build.json for the watchdog: when the build last ran and what is still empty next week."""
    monday_d, missing = plan(monday)
    status = {"last_run": now_ny().isoformat(timespec="minutes"), "week": monday_d.isoformat(),
              "missing": [f"{j['at']} {j['kind']}" + (f" {j['code']}" if j.get("code") else "") for j in missing],
              "results": results or []}
    if not missing:
        status["last_ok"] = status["last_run"]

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
        print("yes" if due() else "no")
    elif cmd == "plan":
        monday, jobs = plan(week)
        only = os.environ.get("ONLY", "").strip()
        if only:
            jobs = [j for j in jobs if any(o.strip() in j["id"] for o in only.split(","))]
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
        report(week, [{k: r.get(k) for k in ("id", "ok", "label", "why", "voice")} for r in res])
