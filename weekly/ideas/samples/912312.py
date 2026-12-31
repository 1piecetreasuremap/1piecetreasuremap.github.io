"""Sample of approved idea 912312 (2026-12-31): "Starter vs starter duel". SD1 Dragon's Roar against SD3 Blaze of Destruction:
opens on the last attack with both life points on screen, then rewinds to how the duel got there.

    python3 ideas/samples/912312.py <out.mp4>      (run from weekly/ by weekly/idea_sample.py on GitHub)

An example duel, one copy of each card, every card is in its box (YGOPRODeck set lists, checked 2026-12-31). TCG card texts, 8000 LP:
 T1 Dragon: Normal Summon Masked Dragon, set Call of the Haunted.
 T2 Fire:   Blazing Inpachi (1850) attacks Masked Dragon (1400): Dragon 7550. Masked Dragon -> Armed Dragon LV3 from the Deck.
 T3 Dragon: Standby LV3 -> LV5 (2400). Normal Summon Luster Dragon. LV5 beats Inpachi (550), Luster attacks directly (1900): Fire 5550.
 T4 Fire:   Snatch Steal takes LV5. Normal Summon Solar Flare Dragon. LV5 beats Luster (500), Solar Flare attacks directly (1500),
            its End Phase effect (500): Dragon 5050.
 T5 Dragon: Standby: Snatch Steal gives 1000: Dragon 6050. Mystical Space Typhoon on Snatch Steal, LV5 comes back. Call of the Haunted:
            Luster. LV5 beats Solar Flare (900), Luster attacks directly (1900): Fire 2750.
 T6 Fire:   Tribute to the Doomed destroys LV5. Gaia Soul (2000) beats Luster (100): Dragon 5950. End Phase: Gaia Soul destroys itself.
 T7 Dragon: Black Dragon's Chick -> Red-Eyes from hand -> Tribute it for Red-Eyes Darkness Dragon. Dragons in the GY: Masked, LV3, LV5,
            Luster, Chick, Red-Eyes = 6 x 300: 2400 + 1800 = 4200. Direct attack: Fire 0."""
import importlib.util
import json
import os
import shutil
import sys

WEEKLY = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IDEAS = os.path.join(WEEKLY, "ideas")
sys.path.insert(0, WEEKLY)
_spec = importlib.util.spec_from_file_location("series_common", os.path.join(IDEAS, "series", "common.py"))
series = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(series)

STEM = "idea-912312-starter-duel"
RED, BLUE, PURPLE = "#ff3b3b", "#2a8cff", "#a05bff"
WHO = ["Dragon's Roar", "Blaze of Destruction"]
NAMES = {"masked": "Masked Dragon", "lv3": "Armed Dragon LV3", "lv5": "Armed Dragon LV5", "luster": "Luster Dragon", "mst": "Mystical Space Typhoon",
         "chick": "Black Dragon's Chick", "redeyes": "Red-Eyes Black Dragon", "dark": "Red-Eyes Darkness Dragon", "inpachi": "Blazing Inpachi",
         "snatch": "Snatch Steal", "solar": "Solar Flare Dragon", "tribute": "Tribute to the Doomed", "gaia": "Gaia Soul the Combustible Collective"}


def episode(today):
    c = {k: series.ygo(n) for k, n in NAMES.items()}

    def turn(i, t, title, side, lp, to, cards, chips, color, mn, **more):
        return dict({"id": i, "type": "duel", "bg": c[cards[-1]]["art"], "color": color, "turn": t, "title": title, "players": WHO, "side": side,
                     "lp": lp, "lpTo": to, "cards": [c[k] for k in cards], "chips": [{"t": x} for x in chips], "min": mn}, **more)
    note = "Example duel · every card is in its box · TCG card texts"
    scenes = [
        turn("hook", "THE LAST ATTACK", "ONE ATTACK LEFT", 0, [5950, 2750], [5950, 2750], ["dark"], ["Open field", "Starter vs starter"], PURPLE, 110, stat="4200 ATK", note=note),
        turn("t2", "REWIND · TURN 2", "FIRE STRIKES FIRST", 1, [8000, 8000], [7550, 8000], ["inpachi", "masked", "lv3"], ["1850 vs 1400", "LV3 joins from the Deck"], RED, 110),
        turn("t3", "TURN 3", "ARMED DRAGON LEVELS UP", 0, [7550, 8000], [7550, 5550], ["lv5", "luster"], ["LV5: 550", "Luster direct: 1900"], BLUE, 110),
        turn("t4", "TURN 4", "STOLEN DRAGON", 1, [7550, 5550], [5050, 5550], ["snatch", "lv5", "solar"], ["LV5: 500", "Direct: 1500", "Burn: 500"], RED, 110),
        turn("t5", "TURN 5", "THE DRAGON COMES HOME", 0, [6050, 5550], [6050, 2750], ["mst", "lv5", "luster"], ["LV5: 900", "Direct: 1900"], BLUE, 110,
             note="+1000 LP first from Snatch Steal · Call of the Haunted brings Luster back"),
        turn("t6", "TURN 6", "THE FIELD IS CLEARED", 1, [6050, 2750], [5950, 2750], ["tribute", "gaia"], ["Gaia Soul: 100"], RED, 110,
             note="Gaia Soul destroys itself in the End Phase"),
        turn("t7", "TURN 7", "2400 + 6 × 300 = 4200", 0, [5950, 2750], [5950, 2750], ["chick", "redeyes", "dark"], ["6 Dragons in the Graveyard"], PURPLE, 130,
             note="+300 ATK for each Dragon in your Graveyard · TCG card text"),
        turn("end", "THE LAST ATTACK", "DRAGON'S ROAR WINS", 0, [5950, 2750], [5950, 0], ["dark"], ["Direct attack"], PURPLE, 130, stat="4200 ATK", note=note)]
    masked = [["masked dragon", "mask dragon", "masked dragons"]]
    voice = [
        {"scene": "hook", "say": "Forty-two hundred attack, twenty-seven fifty life points, one attack left.",
         "show": "4200 attack, 2750 life points, one attack left."},
        {"scene": "t2", "say": "Blazing Inpahchee burns Masked Dragon, and out comes Armed Dragon, level three.", "cue": "hit",
         "show": "Blazing Inpachi burns Masked Dragon, and out comes Armed Dragon, level 3.", "need": masked},
        {"scene": "t3", "say": "It levels up. Two attacks, and the fire deck drops to fifty-five fifty.", "cue": "hit",
         "show": "It levels up. Two attacks, and the fire deck drops to 5550."},
        {"scene": "t4", "say": "Snatch Steal takes Armed Dragon. Twenty-five hundred damage back.", "cue": "hit",
         "show": "Snatch Steal takes Armed Dragon. 2500 damage back."},
        {"scene": "t5", "say": "Typhoon breaks Snatch Steal, and two dragons hit for twenty-eight hundred.", "cue": "hit",
         "show": "Typhoon breaks Snatch Steal, and two dragons hit for 2800."},
        {"scene": "t6", "say": "Tribute to the Doomed and Gaia Soul clear the field.", "cue": "hit"},
        {"scene": "t7", "say": "Red Eyes becomes Red Eyes Darkness Dragon. Six dragons in the graveyard make it forty-two hundred.",
         "show": "Red-Eyes becomes Red-Eyes Darkness Dragon. Six dragons in the graveyard make it 4200.",
         "need": ["red eyes darkness dragon", "red eye darkness dragon", "red eyes darkness"]},
        {"scene": "end", "say": "Direct attack. Dragon's Roar wins.", "cue": "hit"}]
    for v in voice:   # the damage lands when the line is done, never on top of a word
        if v.get("cue") == "hit":
            v["at"] = "end"
    ep = {"comp": "Beats", "chip": "YU-GI-OH! · STARTER DUEL", "tag": "SD1 VS SD3", "source": "Card texts: YGOPRODeck (TCG) · 8000 life points",
          "credit": "", "scenes": scenes, "voice": voice, "sfx": series.SFX,
          "export": {"series": "Starter vs Starter", "date": today.isoformat(), "title": "Dragon's Roar vs Blaze of Destruction", "stem": STEM}}
    return ep, TEXT


TEXT = """YouTube title: Dragon's Roar vs Blaze of Destruction: Starter Deck Duel

4200 ATK against 2750 life points, and it all started with one Masked Dragon 🐉🔥

An example duel between two Structure Decks straight out of the box: SD1 Dragon's Roar and SD3 Blaze of Destruction. Armed Dragon gets stolen, comes home, and Red-Eyes Darkness Dragon finishes it with six Dragons in the Graveyard (+300 ATK each).

Every card played is in its own deck. TCG card texts.

#yugioh #yugiohtcg #redeyes #structuredeck #oldschoolyugioh
"""


def main(out):
    import run
    from pathlib import Path
    os.environ.setdefault("CARD3D_BUDGET", "1000")   # 13 cards: the rest sway in the browser
    ep = series.save(*episode(run.now_ny().date()))
    mp4 = os.path.join(IDEAS, "out", STEM + ".mp4")
    ok, voiced, _ = run.render_and_check(IDEAS, ep, mp4, "am_michael", ["check.py", ep, mp4])
    if not ok:
        sys.exit("the reel did not pass the checks")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mp4, out)
    print(json.dumps({"ok": True, "voiced": voiced}))


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
