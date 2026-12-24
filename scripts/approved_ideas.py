"""Approved ideas (owner, 2026-12-22: "when I approve this, it goes and it works automatically ... while my Mac is off").

data/approved_ideas.json {"open": [...], "closed": [...]}. One idea: id, title, why, at, stage:
  new    -> the owner pressed Approve in Mission Control; the cloud task "Treasure Map: approved ideas" builds it
  sample -> a sample is ready ("sample" = file in data/idea_samples/, "plan" = one line with day + time); post() shows it in
            #post-kit with "Use it" / "Not this one"
  yes    -> the owner tapped Use it; the cloud task puts it on the schedule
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


def tap(custom_id):
    """The owner tapped Use it / Not this one under a sample."""
    yes, iid = custom_id.startswith("ideaok"), custom_id.split(":")[1]

    def change(d):
        x = next((o for o in d["open"] if o["id"] == iid and o.get("stage") == "sample"), None)
        if not x:
            return False
        if yes:
            x["stage"], x["at"] = "yes", _stamp()
        else:
            _close(d, x, "dropped")
        return True
    _save(change, "Idea sample: owner answered")
    print("Idea answer saved.")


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
    kit = bot.TALK  # answers and samples = talk, not post-kit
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
            print("Idea sample shown in #social-agent.")
