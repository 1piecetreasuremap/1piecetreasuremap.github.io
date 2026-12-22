"""Sample of approved idea 9 (2026-12-22): "One leader, explained simply". One One Piece Leader card per reel: what it
does in plain words, then the detail that is easy to miss. This one: Buggy OP09-042.

    python3 ideas/samples/9.py <out.mp4>      (run from weekly/ by weekly/idea_sample.py on GitHub)

Facts checked 2026-12-22:
  Card texts OP09-042, ST25-003, OP09-048: Bandai's official card list (en.onepiece-cardgame.com/cardlist).
  Comprehensive Rules v1.2.1 (Bandai, Aug 28, 2026): 6-5-2 (main phase actions, as many times as you wish),
  10-2-13-1 ([Once Per Turn] is the keyword that limits an effect to one use a turn).
Look, 3D cards, voice, sound and checks = the weekly idea reels (Beats, render.mjs, check.py)."""
import importlib.util
import json
import os
import shutil
import sys

WEEKLY = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IDEAS = os.path.join(WEEKLY, "ideas")
sys.path.insert(0, WEEKLY)
_spec = importlib.util.spec_from_file_location("series_common", os.path.join(IDEAS, "series", "common.py"))
series = importlib.util.module_from_spec(_spec)   # own name: weekly/common.py (used by run.py) is called "common" too
_spec.loader.exec_module(series)
SFX, op, save = series.SFX, series.op, series.save

STEM = "idea-9-leader-buggy"
RULES = "Bandai Comprehensive Rules v1.2.1"
BLUE, GOLD, GREEN, RED = "#2a8cff", "#ffd23f", "#19d36b", "#ff3b3b"
MIHAWK = ["mihawk", "mehawk", "me hawk", "mi hawk", "my hawk", "mihok"]


def episode():
    buggy, duo, mihawk = op("OP09-042"), op("ST25-003"), op("OP09-048")
    return {
        "comp": "Beats", "chip": "ONE PIECE LEADERS", "tag": "EXPLAINED SIMPLY",
        "source": "Source: Bandai card list + Comprehensive Rules v1.2.1", "credit": "Card text: Bandai official card list",
        "scenes": [
            {"id": "hook", "type": "hook", "bg": buggy["art"], "color": BLUE, "small": "ONE LEADER, EXPLAINED SIMPLY",
             "big": ["BUGGY WORKS", "TWICE A TURN"], "cards": [buggy], "min": 100},
            {"id": "what", "type": "event", "bg": buggy["art"], "color": BLUE, "kicker": "WHAT IT DOES", "title": "PAY 5, PLAY 1",
             "chips": [{"t": "Rest 5 DON!!", "c": GOLD}, {"t": "Trash 1 card", "c": RED, "fg": "#fff"}], "cards": [buggy],
             "prizeTitle": "THEN PLAY FROM YOUR HAND", "prizes": [{"t": "1 Cross Guild Character"}],
             "note": "Buggy OP09-042 · Bandai official card text", "min": 140},
            {"id": "why", "type": "event", "bg": duo["art"], "color": GOLD, "kicker": "WHY IT IS GOOD", "title": "ANY COST WORKS",
             "chips": [{"t": "Printed cost: 8", "c": "#fff"}], "cards": [duo],
             "prizeTitle": "WITH BUGGY YOU PAY", "prizes": [{"t": "5 DON!! + 1 card"}],
             "note": "Crocodile & Mihawk ST25-003 · Bandai official card text", "min": 130},
            {"id": "trick", "type": "rule", "bg": buggy["art"], "color": BLUE, "n": "EASY TO MISS", "title": "NO ONCE PER TURN",
             "cards": [buggy], "wrong": "Thinking Buggy works only one time each turn",
             "right": "The card never says [Once Per Turn]. Pay again, use it again.",
             "source": RULES + " · 6-5-2 · 10-2-13-1", "min": 170},
            {"id": "ten", "type": "event", "bg": mihawk["art"], "color": GREEN, "kicker": "WITH 10 DON!!", "title": "2 IN ONE TURN",
             "chips": [{"t": "Cost 8", "c": "#fff"}, {"t": "Cost 6", "c": "#fff"}], "cards": [duo, mihawk],
             "prizeTitle": "YOU PAY", "prizes": [{"t": "10 DON!!", "c": GOLD}, {"t": "2 cards trashed", "c": RED, "fg": "#fff"}],
             "note": "ST25-003 + OP09-048 · Bandai official card text", "min": 140},
            {"id": "recap", "type": "recap", "bg": buggy["art"], "color": BLUE, "title": "BUGGY IN 3 LINES", "rows": [
                {"img": buggy["img"], "big": "Rest 5, trash 1", "small": "that is the whole price", "color": GOLD},
                {"img": duo["img"], "big": "Play a Cross Guild", "small": "any cost, from your hand", "color": GREEN},
                {"img": mihawk["img"], "big": "10 DON!! = twice", "small": "no [Once Per Turn] on the card", "color": BLUE}],
             "note": "Bandai card text OP09-042 · " + RULES, "min": 130},
        ],
        "voice": [
            {"scene": "hook", "say": "This Buggy Leader works twice in one turn.", "cue": "big", "need": ["buggy", "buggie"]},
            {"scene": "what", "say": "Rest five Don and trash one card.", "show": "Rest five DON and trash one card."},
            {"scene": "what", "say": "Then you play one Cross Guild Character from your hand.", "cue": "prizes"},
            {"scene": "why", "say": "It can be any cost. This one costs eight."},
            {"scene": "why", "say": "Buggy plays it for five Don and one card.", "show": "Buggy plays it for five DON and one card.", "cue": "prizes",
             "need": ["buggy", "buggie"]},
            {"scene": "trick", "say": "Here is the part that is easy to miss.", "cue": "wrong"},
            {"scene": "trick", "say": "The card never says once per turn, so you can use it again.", "cue": "right"},
            {"scene": "ten", "say": "With ten Don, play Crocodile and Mihawk, then another Mihawk.",
             "show": "With ten DON, play Crocodile and Mihawk, then another Mihawk.", "need": [["crocodile"], MIHAWK]},
            {"scene": "ten", "say": "Two big Characters in one turn.",
             "show": "Two big Characters in one turn.", "cue": "prizes"},
            {"scene": "recap", "say": "So save ten Don and two extra cards for a double turn.",
             "show": "So save ten DON and two extra cards for a double turn."},
        ],
        "sfx": SFX,
        "export": {"series": "One Leader", "date": "2026-12-22", "title": "Buggy OP09-042 Explained", "stem": STEM},
    }


TXT = """YouTube title: Buggy Leader Explained Simply: Use It Twice in One Turn | One Piece TCG

Buggy (OP09-042) in plain words, plus the part that is easy to miss.

🔵 Rest 5 DON!! and trash 1 card from your hand.
🔵 Play 1 {Cross Guild} type Character from your hand, whatever its cost.
🔵 The card has no [Once Per Turn], so with 10 DON!! and 2 cards to trash it works twice in the same turn.

Example: Crocodile & Mihawk (ST25-003, cost 8) and Dracule Mihawk (OP09-048, cost 6) in one turn.

Sources: Bandai official card list, Comprehensive Rules v1.2.1 (6-5-2, 10-2-13-1).

#onepiecetcg #onepiececardgame #optcg #tcg #buggy
"""


def main(out):
    import run                       # weekly/run.py: the same voice -> other speeds -> text-only steps as every weekly reel
    from pathlib import Path
    ep = save(episode(), TXT)
    mp4 = os.path.join(IDEAS, "out", STEM + ".mp4")
    ok, voiced, _ = run.render_and_check(IDEAS, ep, mp4, "af_bella", ["check.py", ep, mp4])
    if not ok:
        sys.exit("the reel did not pass the checks")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mp4, out)
    print(json.dumps({"ok": True, "voiced": voiced}))


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
