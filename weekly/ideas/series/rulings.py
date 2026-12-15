"""Read It Again + 4 Rules on GitHub (2026-12-15): renders the next unused episode from the researched rulings bank.

    python3 series/rulings.py --slot 2026-12-29 --game op|ygo --series read-it-again|four-rules [--used out/used.json]

Bank: weekly/ideas/bank/<game>/<series>-NN.json, written by the rulings sub-agent (owner, 2026-12-15: "Each one needs
someone to research a new ruling and write the script"). Every bank file holds:
  id, series, game, topic, sources [{name, url, section}], checked (date), title (export title),
  episode (Beats props: chip, tag, source, credit, scenes, voice; cards as "@ygo:<exact name>" / "@op:<number>"),
  txt ("YouTube title: ..." + blank line + caption).
Picks the lowest-numbered file not in --used (weekly/state.json ideas.rulings_used). The bank's size is reported by
weekly/run.py report (data/weekly_build.json "rulings_bank") and the watchdog warns 4 weeks before it runs out.
"""
import argparse, glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, SFX, save, resolve

ap = argparse.ArgumentParser()
ap.add_argument("--slot", required=True)
ap.add_argument("--game", choices=["op", "ygo"], required=True)
ap.add_argument("--series", choices=["read-it-again", "four-rules"], required=True)
ap.add_argument("--used")
ap.add_argument("--hook", type=int, default=0)   # not used: every bank episode has its own hook
a = ap.parse_args()
used = set(json.load(open(a.used)) if a.used and os.path.exists(a.used) else [])
files = sorted(glob.glob(os.path.join(ROOT, "bank", a.game, a.series + "-*.json")))
left = [f for f in files if json.load(open(f, encoding="utf-8"))["id"] not in used]
if not left:
    sys.exit(f"rulings bank empty for {a.game} {a.series}: run the rulings sub-agent")
b = json.load(open(left[0], encoding="utf-8"))
ep = resolve(b["episode"])


def flat(x, key=None):
    """'bg' and 'img' fields want a picture path, not a card: use the card's art / picture."""
    if isinstance(x, dict):
        if key in ("bg", "img") and "img" in x and "name" in x:
            return x["art"] if key == "bg" else x["img"]
        return {k: flat(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [flat(v) for v in x]
    return x


ep = flat(ep)
ep.setdefault("comp", "Beats")
ep["sfx"] = SFX
series = {"read-it-again": "Read It Again", "four-rules": "4 Rules"}[a.series]
stem = f"{a.slot}-{a.series}-{a.game}"
ep["export"] = {"series": series, "date": a.slot, "title": b["title"], "stem": stem}
ep["data"] = {"bank_id": b["id"], "sources": b["sources"], "checked": b["checked"]}
save(ep, b["txt"])
json.dump({"stem": stem, "bank_id": b["id"], "title": b["title"]}, open(os.path.join(ROOT, "out", "info.json"), "w"), ensure_ascii=False)
print(f"bank episode {b['id']}: {b['topic']} ({len(left) - 1} left for {a.game} {a.series})")
