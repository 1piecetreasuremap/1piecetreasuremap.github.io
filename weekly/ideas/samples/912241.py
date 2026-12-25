"""Sample of approved idea 912241 (2026-12-25): "Yugi vs Kaiba, the first duel". Opens on Yugi's five Exodia pieces, then
rewinds to the three Blue-Eyes that pushed him there.

    python3 ideas/samples/912241.py <out.mp4>      (run from weekly/ by weekly/idea_sample.py on GitHub)

Facts checked 2026-12-25:
  Duel: Yu-Gi-Oh! Duel Monsters episode 1, "The Heart of the Cards", from search extracts of the episode's recaps (Yugipedia,
  yugioh-world.com); the pages themselves could not be opened from the cloud. Used only: Swords of Revealing Light stalls,
  the third Blue-Eyes can still attack, it destroys Dark Magician, Yugi falls to 400, Exodia takes Kaiba to 0. The recaps
  disagree about the opening turns, so those are left out.
  ATK and Exodia's win condition: English card texts (YGOPRODeck).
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
SFX, ygo, save = series.SFX, series.ygo, series.save

STEM = "idea-912241-yugi-vs-kaiba"
BLUE, GOLD, GREEN, RED, PURPLE = "#2a8cff", "#ffd23f", "#19d36b", "#ff3b3b", "#a05bff"
EXODIA = ["exodia", "exodea", "ex odia", "exodius", "egzodia"]
KAIBA = ["kaiba", "kyba", "kiba", "caiba", "khyba"]
YUGI = ["yugi", "yugie", "yu gi", "hugie", "yoogi", "ugi"]
EPISODE = "Yu-Gi-Oh! Duel Monsters, Episode 1"


def episode():
    head = ygo("Exodia the Forbidden One")
    ra, la = ygo("Right Arm of the Forbidden One"), ygo("Left Arm of the Forbidden One")
    rl, ll = ygo("Right Leg of the Forbidden One"), ygo("Left Leg of the Forbidden One")
    blue, magician, swords = ygo("Blue-Eyes White Dragon"), ygo("Dark Magician"), ygo("Swords of Revealing Light")
    return {
        "comp": "Beats", "chip": "YUGI VS KAIBA", "tag": "THE FIRST DUEL",
        "source": "Source: " + EPISODE + " (recap: Yugipedia)", "credit": "Card text and ATK: English (TCG) cards",
        "scenes": [
            {"id": "hook", "type": "hook", "bg": head["art"], "color": GOLD, "small": "YUGI'S HAND",
             "big": ["ALL 5 PIECES", "OF EXODIA"], "cards": [rl, ra, head, la, ll], "spread": True, "min": 100},
            {"id": "rewind", "type": "event", "bg": blue["art"], "color": BLUE, "kicker": "REWIND", "title": "KAIBA'S DRAGONS",
             "chips": [{"t": "3000 ATK each", "c": "#fff"}], "cards": [blue, blue, blue],
             "prizeTitle": "KAIBA PLAYED", "prizes": [{"t": "3 Blue-Eyes White Dragon", "c": BLUE, "fg": "#fff"}],
             "note": EPISODE + ", \"The Heart of the Cards\"", "min": 130},
            {"id": "swords", "type": "event", "bg": swords["art"], "color": GREEN, "kicker": "YUGI STALLS", "title": "SWORDS HOLD THEM",
             "chips": [{"t": "3 turns", "c": "#fff"}], "cards": [swords],
             "prizeTitle": "KAIBA'S DRAGONS", "prizes": [{"t": "Can't attack", "c": GREEN}],
             "note": "Swords of Revealing Light in " + EPISODE, "min": 130},
            {"id": "third", "type": "event", "bg": magician["art"], "color": PURPLE, "kicker": "DRAGON NUMBER 3", "title": "IT STILL ATTACKS",
             "chips": [{"t": "3000 ATK", "c": BLUE, "fg": "#fff"}, {"t": "2500 ATK", "c": PURPLE, "fg": "#fff"}], "cards": [blue, magician],
             "prizeTitle": "DARK MAGICIAN IS DESTROYED", "prizes": [{"t": "Yugi: 400 life points", "c": RED, "fg": "#fff"}],
             "note": "Anime play. By today's TCG card text, Swords stops new monsters too.", "min": 150},
            {"id": "draw", "type": "event", "bg": head["art"], "color": GOLD, "kicker": "THE LAST DRAW", "title": "EXODIA IS COMPLETE",
             "chips": [{"t": "5 of 5 in hand", "c": "#fff"}], "cards": [head],
             "prizeTitle": "TCG CARD TEXT", "prizes": [{"t": "All 5 in hand = you win", "c": GOLD}],
             "note": "Exodia the Forbidden One, English card text", "min": 140},
            {"id": "recap", "type": "recap", "bg": head["art"], "color": GOLD, "title": "THE FIRST DUEL", "rows": [
                {"img": swords["img"], "big": "Swords buy time", "small": "Kaiba's dragons are stuck", "color": GREEN},
                {"img": blue["img"], "big": "3rd Blue-Eyes hits", "small": "Dark Magician falls, Yugi at 400", "color": BLUE},
                {"img": head["img"], "big": "Exodia wins it", "small": "Kaiba drops to 0", "color": GOLD}],
             "note": EPISODE + ", \"The Heart of the Cards\"", "min": 130},
        ],
        "voice": [
            {"scene": "hook", "say": "Yugi is holding all five pieces of Exodia.", "cue": "big", "need": [YUGI, EXODIA]},
            {"scene": "rewind", "say": "Rewind. Kaiba has three Blue Eyes White Dragons in his deck.",
             "show": "Rewind. Kaiba has three Blue-Eyes White Dragons in his deck.", "need": KAIBA},
            {"scene": "rewind", "say": "In this duel, he plays every single one.", "cue": "prizes"},
            {"scene": "swords", "say": "Yugi stalls with Swords of Revealing Light.", "need": YUGI},
            {"scene": "swords", "say": "The dragons on the field can't attack.", "cue": "prizes"},
            {"scene": "third", "say": "But in the anime, the third dragon can still attack."},
            {"scene": "third", "say": "Dark Magician falls, and Yugi has four hundred life points left.", "cue": "prizes", "need": YUGI},
            {"scene": "draw", "say": "One draw left, and it's the last piece of Exodia.", "need": EXODIA},
            {"scene": "draw", "say": "All five in hand wins the duel.", "cue": "prizes"},
            {"scene": "recap", "say": "Three Blue Eyes on the field, and Kaiba still lost to one draw.",
             "show": "Three Blue-Eyes on the field, and Kaiba still lost to one draw.", "need": KAIBA},
        ],
        "sfx": SFX,
        "export": {"series": "Duel", "date": "2026-12-25", "title": "Yugi vs Kaiba: The First Duel", "stem": STEM},
    }


TXT = """YouTube title: Yugi vs Kaiba: The First Duel, Won by the Last Exodia Piece

Three Blue-Eyes White Dragons on one side. One draw on the other.

⚔️ Swords of Revealing Light holds Kaiba's dragons back.
🐉 The third Blue-Eyes attacks anyway, Dark Magician falls and Yugi is down to 400.
👑 Then the last piece of Exodia arrives, and the duel is over.

By today's TCG card text, Swords of Revealing Light would have stopped that third dragon too.

From Yu-Gi-Oh! Duel Monsters, Episode 1, "The Heart of the Cards".

#yugioh #exodia #blueeyeswhitedragon #yugimuto #setokaiba
"""


def main(out):
    import run                       # weekly/run.py: the same voice -> other speeds -> text-only steps as every weekly reel
    from pathlib import Path
    ep = save(episode(), TXT)
    mp4 = os.path.join(IDEAS, "out", STEM + ".mp4")
    ok, voiced, _ = run.render_and_check(IDEAS, ep, mp4, "am_puck", ["check.py", ep, mp4])
    if not ok:
        sys.exit("the reel did not pass the checks")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mp4, out)
    print(json.dumps({"ok": True, "voiced": voiced}))


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
