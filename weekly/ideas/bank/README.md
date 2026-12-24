# Rulings bank (Read It Again + 4 Rules)

The weekly GitHub build (`weekly/run.py`, `weekly/ideas/series/rulings.py`) renders the next unused episode here for
Tue 7 AM (7 PM from Dec 25, 2026 to Jan 7, 2027) Read It Again and Sat 2 PM 4 Rules. Games swap every week, so each folder+series is used once every 2 weeks.
Used ids: `weekly/state.json` → `ideas.rulings_used`. Weeks left = 2 × (fewest unused files of any game+series).

## Files
`<game>/<series>-NN.json`, game = `op` (One Piece) or `ygo` (Yu-Gi-Oh!), series = `read-it-again` or `four-rules`,
NN = next free number. Copy the shape of an existing file exactly:
- `id` (`op-ria-04`, `ygo-4r-05`...), `series`, `game`, `topic` (one line, with the rule section), `sources` [{name, url, section}],
  `checked` (date), `title` (short export title), `txt` ("YouTube title: ..." line, blank line, caption).
- `episode`: Beats props. Scenes: hook, (read-it-again: card), rule ×2 (read-it-again) or ×4 (4 Rules), recap.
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
- Read It Again = one surprising ruling on one card interaction. 4 Rules = four rules players often get wrong.
- Vary hooks and wording; never open two episodes the same way.
- Voice spellings: Yu-Gi-Oh! is said "Yoo-ghee-oh" (say line), DON!! is "Don", K.O. is "K O", Raigeki "Rai-geki",
  Portgas D. Ace "Port-gas Dee. Ace". More in `weekly/names.json` "say".
- Captions: hook first, no questions or calls to action, no usernames or links, hashtags only, no © / fan-made line (owner, 2026-12-21).

## Used before (outside this folder)
- YGO: negated Fuwalos still counts (Konami Q&A 7813)
- YGO: Ash Blossom on Pot of Prosperity, no draws when negated (OCG Q&A 23378)
- YGO: tokens not Xyz Material; Links never in Defense; Damage Step card limits; costs never refunded (TCG Rulebook v10)
