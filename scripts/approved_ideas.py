"""Approved ideas (owner, 2026-12-22: "when I approve this, it goes and it works automatically ... while my Mac is off").

data/approved_ideas.json {"open": [...], "closed": [...]}. One idea: id, title, why, at, stage:
  new    -> the owner pressed Approve in Mission Control; the cloud task "Treasure Map: approved ideas" builds it
  sample -> a sample is ready ("sample" = file in data/idea_samples/, "plan" = one line with day + time); post() shows it in
            #post-kit with "Use it" / "Not this one"
  yes    -> the owner tapped Use it. With "ready" (left by the cloud task with the sample) the FREE bot puts it on the schedule at once
            (reel -> data/idea_slots.json, picture -> data/scheduled_posts.json) and answers; without it, or if anything is off,
            the cloud task does it as before (stage 6, 2026-12-30)
"ready": {"type": "reel", "name", "game", "time", "date" | "weekday"+"every", "day_prices", "voice"} + weekly/ideas/series/idea_<id>.py,
         or {"type": "post", "at": "YYYY-MM-DD HH:MM", "images": ["posts/..."], "caption"}.
"answer" (any stage) = finished: post() tells the owner and closes it. "cloud_note" = needs the Mac (Watchman, every 2 h).
Before making any sample or series: read "findings" in data/score_keeper.json (what works on our own posts, renewed every night) and use it for the opening.
"build": wanted -> started (Cloudflare timer) -> the sample from weekly/idea_sample.py, or "failed: why" (back to the cloud task)."""
import json
import os
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
REL = "data/approved_ideas.json"


def _stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _dump(d):
    return json.dumps(d, indent=1, ensure_ascii=False) + "\n"


def _load():
    try:
        with open(os.path.join(SITE, REL), encoding="utf-8") as h:
            return json.load(h)
    except (OSError, ValueError):
        return {"open": [], "closed": []}


def _save(change, note):
    """On top of GitHub's newest copy; the local file is kept identical so the end-of-run save sees no difference."""
    import saveflag
    box = {}

    def wrap(d):
        d = d or {"open": [], "closed": []}
        d.setdefault("open", [])
        d.setdefault("closed", [])
        changed = change(d)
        box["d"] = d
        return d if changed else None
    if os.environ.get("GITHUB_ACTIONS"):
        ok = saveflag.push_json(REL, wrap, note, _dump)
    else:
        ok = True
        wrap(_load())
    if box.get("d") is not None:
        with open(os.path.join(SITE, REL), "w", encoding="utf-8") as h:
            h.write(_dump(box["d"]))
    return ok


def _close(d, x, result):
    d["open"] = [o for o in d["open"] if o["id"] != x["id"]]
    d["closed"] = (d["closed"] + [{"id": x["id"], "title": x["title"], "result": result, "at": _stamp(),
                                   "ts": datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d %H:%M")}])[-40:]


def _ready_problem(iid, r):
    """Why the free bot can't switch this idea on by itself ("" = it can). Anything odd = the Idea Builder does it, as before."""
    import datetime as dt
    sys_path = os.path.join(SITE, "weekly")
    if sys_path not in __import__("sys").path:
        __import__("sys").path.append(sys_path)
    import slots
    if not isinstance(r, dict):
        return "nothing ready"
    if r.get("type") == "reel":
        if r.get("game") not in ("op", "ygo") or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(r.get("time", ""))):
            return "bad game or time"
        if not os.path.exists(os.path.join(SITE, "weekly", "ideas", "series", "idea_%s.py" % iid)):
            return "no builder"
        if r.get("voice"):
            from_common = open(os.path.join(SITE, "weekly", "common.py"), encoding="utf-8").read()
            if '"%s"' % r["voice"] not in from_common:
                return "unknown voice"
        today = datetime.now(ZoneInfo("America/New_York")).date()
        if r.get("date"):
            try:
                days = [dt.date.fromisoformat(r["date"])]
            except ValueError:
                return "bad date"
        elif r.get("weekday") in range(7) and int(r.get("every") or 1) in (1, 2):
            days = [today + dt.timedelta(days=n) for n in range(1, 57) if (today + dt.timedelta(days=n)).weekday() == r["weekday"]]
        else:
            return "bad day"
        if min(days) <= today:
            return "day already passed"
        for day in days:  # never on top of a reel that already has that time
            if any(at == "%s %s" % (day.isoformat(), r["time"]) for at, _, _ in slots.slots_on(day)):
                return "time taken"
        return ""
    if r.get("type") == "post":
        imgs = r.get("images") or []
        if not imgs or not all(re.fullmatch(r"posts/[\w.-]+\.(jpg|png)", str(i)) and os.path.exists(os.path.join(SITE, i)) for i in imgs):
            return "pictures missing"
        if not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", str(r.get("at", ""))) or not str(r.get("caption", "")).strip():
            return "bad time or caption"
        if r["at"] <= datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d %H:%M"):
            return "time already passed"
        try:
            with open(os.path.join(SITE, "data", "scheduled_posts.json"), encoding="utf-8") as h:
                if any(p.get("at") == r["at"] for p in json.load(h)):
                    return "time taken"
        except (OSError, ValueError):
            return "schedule not readable"
        return ""
    return "unknown type"


def _switch_on(iid, x):
    """Use it, done by the free bot (stage 6, 2026-12-30: "Use it" by the free bot, no Claude run). The Idea Builder left everything
    ready with the sample ("ready"); this puts it on the schedule exactly as the plan line said. True = done."""
    import saveflag
    r = x.get("ready")
    why = _ready_problem(iid, r)
    if why:
        print("Idea %s: the Idea Builder schedules it (%s)." % (iid, why))
        return False
    if r["type"] == "reel":
        item = {k: r[k] for k in ("game", "time", "date", "weekday", "from", "every", "until", "day_prices", "voice") if k in r}
        item.update(id=iid, name=str(r.get("name") or x["title"])[:40])
        if "weekday" in item and "from" not in item:
            item["from"] = datetime.now(ZoneInfo("America/New_York")).date().isoformat()

        def add(d):
            d = d if isinstance(d, dict) else {"slots": []}
            d.setdefault("slots", [])
            if any(s.get("id") == iid for s in d["slots"]):
                return None
            d["slots"].append(item)
            return d
        rel, dump = "data/idea_slots.json", lambda d: json.dumps(d, indent=1, ensure_ascii=False) + "\n"
    else:
        item = {"at": r["at"], "id": "idea-%s-photo" % iid, "images": r["images"], "caption": r["caption"], "queued": False}
        if r.get("images_other"):
            item["images_other"] = r["images_other"]

        def add(d):
            d = d if isinstance(d, list) else []
            if any(p.get("id") == item["id"] for p in d):
                return None
            return d + [item]
        rel, dump = "data/scheduled_posts.json", lambda d: json.dumps(d, indent=1, ensure_ascii=False)
    if os.environ.get("GITHUB_ACTIONS"):
        if not saveflag.push_json(rel, add, "Idea %s on the schedule (Use it)" % iid, dump):
            return False
    else:
        path = os.path.join(SITE, rel)
        try:
            cur = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            cur = None
        new = add(cur)
        if new is not None:
            with open(path, "w", encoding="utf-8") as h:
                h.write(dump(new))
    return True


def tap(custom_id):
    """The owner tapped Use it / Not this one under a sample."""
    yes, iid = custom_id.startswith("ideaok"), custom_id.split(":")[1]
    x = next((o for o in _load().get("open", []) if o["id"] == iid and o.get("stage") == "sample"), None)
    done = bool(yes and x and _switch_on(iid, x))

    def change(d):
        x = next((o for o in d["open"] if o["id"] == iid and o.get("stage") == "sample"), None)
        if not x:
            return False
        if yes:
            x["stage"], x["at"] = "yes", _stamp()
            if done:  # the bot tells the owner and closes it (post()); the Idea Builder skips items with an answer
                x["answer"] = "On the schedule: " + (x.get("plan") or "as planned.")
        else:
            _close(d, x, "dropped")
        return True
    _save(change, "Idea sample: owner answered")
    print("Idea answer saved%s." % (", on the schedule" if done else ""))


LINE = re.compile(r"^(\d)\. \*\*(.+?):?\*\*:?\s*(.+)$", re.M)  # one idea in the Scout's message: 1. **Title:** what it is


def scout_buttons(text, day):
    """"Make 1/2/3" + Done under the Scout's weekly message. The number = 9 + month + day + the idea's place (ideas.md stays under 1000)."""
    import bot
    make = [{"type": 2, "style": 1, "label": "Make %s" % n, "custom_id": "ideago:9%s%s" % (day.strftime("%m%d"), n)} for n, _, _ in LINE.findall(text)[:4]]
    return [{"type": 1, "components": make + bot.DONE_BUTTON[0]["components"]}]


def go(custom_id, text):
    """The owner tapped "Make 1/2/3" (2026-12-24: "adopt them, approve, start working on videos that look like them or get inspired by
    them"): the same as Approve in Mission Control, so a sample comes first and nothing posts before Use it."""
    iid = custom_id.split(":")[1]
    found = next(((t, w) for n, t, w in LINE.findall(text) if n == iid[-1]), None)
    if not found:
        print("Scout idea %s: not found in the message." % iid)
        return
    why = re.sub(r"\*\*", "", found[1]).strip() + " (From the Scout. The proof video is inspiration only: take the idea, never copy it.)"

    def change(d):
        if any(x["id"] == iid for x in d["open"] + d["closed"]):
            return False
        d["open"].append({"id": iid, "title": found[0].strip()[:90], "why": why[:900], "at": _stamp(), "stage": "new"})
        return True
    _save(change, "Idea approved")
    print("Scout idea saved: a sample gets made.")


def post():
    """Every bot run: shows new samples and finished answers in #post-kit, each one once."""
    todo = [x for x in _load().get("open", []) if x.get("answer") or (x.get("stage") == "sample" and x.get("sample") and not x.get("shown"))]
    if not todo:
        return
    import bot
    import social
    kit = bot.PREP  # answers and samples come from the Prep Boss (owner, 2027-01-01)
    for x in todo:
        iid = x["id"]
        if x.get("answer"):
            def change(d, iid=iid):
                o = next((o for o in d["open"] if o["id"] == iid), None)
                if o:
                    _close(d, o, "done")
                return bool(o)
            if _save(change, "Idea finished"):  # saved first: never told twice
                bot.call("POST", "/channels/%s/messages" % kit, {"content": ("\U0001f4a1 **%s:** %s" % (x["title"], x["answer"]))[:1900],
                                                                 "allowed_mentions": {"parse": []}})
            continue
        path = os.path.normpath(os.path.join(SITE, "data", "idea_samples", os.path.basename(x["sample"])))
        if not re.search(r"\.(jpg|png|mp4)$", path) or not os.path.exists(path):
            print("Idea %s: sample file is missing" % iid)
            continue

        def seen(d, iid=iid):
            o = next((o for o in d["open"] if o["id"] == iid), None)
            if o:
                o["shown"] = _stamp()
            return bool(o)
        text = "\U0001f4a1 **Sample: %s**\n%s\nNothing goes out until you tap Use it." % (x["title"], x.get("plan", ""))
        buttons = [{"type": 1, "components": [{"type": 2, "style": 3, "label": "Use it", "custom_id": "ideaok:" + iid},
                                              {"type": 2, "style": 2, "label": "Not this one", "custom_id": "ideano:" + iid}]}]
        if _save(seen, "Idea sample shown"):
            bot.send_files(kit, [path], text[:1900], buttons)
            print("Idea sample shown in #prep.")
