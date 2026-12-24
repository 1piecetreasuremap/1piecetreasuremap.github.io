# Rulings bank

The weekly GitHub build (`weekly/run.py`, `weekly/ideas/series/rulings.py`) renders the next unused episode here for
Tue 7 AM (7 PM from Dec 25, 2026 to Jan 7, 2027) and Sat 2 PM. One game on Tuesday, the other on Saturday, swapped every week, so each game uses one a week.
Used ids: `weekly/state.json` → `ideas.rulings_used`. Weeks left = the fewest unused files of either game.

## Files
`<game>/ruling-NN.json`, game = `op` (One Piece) or `ygo` (Yu-Gi-Oh!),
NN = next free number. Copy the shape of an existing file exactly:
- `id` (`op-ruling-07`, `ygo-ruling-05`...; never an id used before), `series` (always `rulings`), `game`, `topic` (one line, with the rule section), `sources` [{name, url, section}],
  `checked` (date), `title` (short export title), `txt` ("YouTube title: ..." line, blank line, caption).
- `episode`: Beats props. Scenes: hook (`small` = `OFFICIAL RULING`), card, rule ×2 (more if the topic needs it), recap.
  Cards are written `"@op:OP01-067"` (exact card number) or `"@ygo:<exact English card name>"`; they are resolved to the exact picture.
  `voice`: lines with `scene`, `say` (spoken), optional `show` (on-screen/real spelling), `cue`, `at`, and `need` (accepted spellings of a
  card name that must be heard). Last line = a full sentence (short fragments fail the speech check).

## What our own results say (read before writing anything new)
Read `findings` in `data/score_keeper.json` (the Score Keeper renews it every night) and use it for hooks and opening lines.
For rulings: the first voice line and the hook scene give the surprising result at once, the why comes after. Between two rulings that are
equally clear, take the one with the more famous card. Facts, sources and rules below always win.

## Rules
- Official sources only, each rule checked against the source text, section number in `topic`, `sources` and on screen:
  One Piece = Bandai Comprehensive Rules / rule manual / official card Q&A; Yu-Gi-Oh! = Konami TCG rulebook / Konami FAQ /
  Konami card database Q&A. Say TCG or OCG. If anything is unclear, pick another ruling.
- Never repeat a topic: not one already in this folder (read every `topic`) nor in "Used before" below.
- One name for all of them: Rulings (owner, 2026-12-24). Never a series name on screen or in captions ("Read It Again", "4 Rules").
- NEVER a beginner rule every regular player knows (owner, 2026-12-24): hand limit, Set Traps or Quick-Plays waiting a turn, first-turn rules, Tribute counts, what a keyword does.
  Test: would a player who goes to locals every week get it wrong or argue about it? No = pick another. Best kind: two well-known, played cards
  meeting, with an answer that surprises (Ash Blossom on Pot of Prosperity: still no draws). Look first in the Konami card database Q&A and Bandai's official card Q&A.
- Vary hooks and wording; never open two episodes the same way.
- Voice spellings: Yu-Gi-Oh! is said "Yoo-ghee-oh" (say line), DON!! is "Don", K.O. is "K O", Raigeki "Rai-geki",
  Portgas D. Ace "Port-gas Dee. Ace". More in `weekly/names.json` "say".
- Captions: hook first, no questions or calls to action, no usernames or links, hashtags only, no © / fan-made line (owner, 2026-12-21).

## Used before (outside this folder)
- YGO: negated Fuwalos still counts (Konami Q&A 7813)
- YGO: Ash Blossom on Pot of Prosperity, no draws when negated (OCG Q&A 23378)
- YGO: tokens not Xyz Material; Links never in Defense; Damage Step card limits; costs never refunded (TCG Rulebook v10)

## Too basic, taken out 2026-12-24 (never write these again)
- YGO: hand limit; Set Traps / Quick-Plays wait a turn; Spell Speed 1; Flip Summon the turn it was Set; first turn no draw or battle; Tribute counts; ATK vs DEF damage;
  equal ATK; piercing; Tokens removed when destroyed; losing at an empty Deck; Pendulums go to the Extra Deck; searches need a target.
- OP: Banish or Trigger basics; first-turn rules; one Blocker per battle; DON!! only on your turn; Rush; mulligan; deck size and colors; the 4-copy limit (Pacifista);
  Counter steps; Once Per Turn; one Stage; attacker wins ties.
