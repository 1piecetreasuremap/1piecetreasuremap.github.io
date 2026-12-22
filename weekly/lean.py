"""New reels use what our own study found (owner, 2026-12-22: "whenever a new build starts ... use what you have from this study").

data/score_keeper.json (Score Keeper, every night) says which openings keep people watching. Until an opening has 3 reels behind it,
START below is used: the study of 2026-12-22 + the owner's rule "payoff first" = the openings that name the thing at once come first.
Only the choice between wordings the owner already has; never the same opening twice in a row, never a new look or schedule."""
import json
import os

START = {"top10-hook": ["riser", "fallen_out", "fallen", "most"], "after-launch-hook": ["1", "2"], "holos-hook": ["1", "0"], "weekend-hook": ["2", "0"]}


def _file():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "score_keeper.json"), encoding="utf-8") as h:
            return json.load(h)
    except Exception:
        return {}


def best(beat, options, recent=()):
    """The best option for this beat, or None = no opinion (the caller keeps its old way). recent = what was used last."""
    f = _file()
    good, bad = (f.get("prefer") or {}).get(beat, []), (f.get("avoid") or {}).get(beat, [])
    order = good + [x for x in START.get(beat, []) if x not in good and x not in bad]
    last = {str(x) for x in recent}
    return next((o for want in order for o in options if str(o) == want and want not in last), None)
