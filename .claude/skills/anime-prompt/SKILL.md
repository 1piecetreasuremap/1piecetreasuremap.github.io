---
name: anime-prompt
description: The owner's anime prompt writer. Turns a short idea into one full, ready-to-paste anime scene prompt (job list + scene, second by second). Writes text only, never generates or spends credits. Use for /anime-prompt, "write me an anime prompt", "anime fight prompt", "turn this idea into a prompt". To actually make the clip, use anime-studio.
---

# Anime prompt writer

Text only. Never call a generating tool from here. Making the clip = `anime-studio`, after the owner's OK on idea + cost.

## Steps
1. Read `~/Desktop/Projects/Social Media/guides/video-prompts.md` (lessons, tool limits). If the `anime-scene-prompter` skill is available, load it for idea, hook and pacing; this file wins where they differ.
2. Take the idea. Missing parts: invent them, do not interview the owner. Only a truly empty request gets one question: "Who fights, and where?"
3. Say to yourself: one trick, one rule, one sound that runs the whole scene, one object from the start that pays off at the end.
4. Write the prompt with the blocks below, run the check, save it as a file, send it with a 2-3 line plain summary and the translation of spoken lines.

## Defaults (change only if asked)
9:16 vertical, 30 s, 8-10 shots, two original adult characters, spoken line in Japanese.
**As detailed as possible** (owner, 2026-12-23: "I want it as detailed as possible so we can have the best results"): every block full, scene part 9,000-12,000 characters. Model example of the right depth: `~/Desktop/Projects/Social Media/guides/Anime prompt - The Face-Down Card.md` (depth only, never its story).
Put the extra detail into looks, way of moving, creatures or props, place with sizes, light changes, materials, sound per moment. Do not add more actions per shot: 2 s = one event, 4 s = up to four linked by "then".
Before a clip is made, check the model's text limit; if it is too long, trim adjectives first, never a block.
Sound effects only, music left out (owner's rule), unless the account allows it.

## Part 1: job list
1. One start picture from FIRST FRAME + STYLE. Show it.
2. Say the credits and wait for a yes. Then ONE 480p draft with that picture and the full prompt word for word; show it and stop. More drafts only if asked.
3. Only when the owner is happy with it: say the credits, wait for a yes, upscale that same take to 1080p (never generate it again). Owner, 2026-12-23: "generation to be at 480 without upscaling ... just to preserve credit".
4. Check at 2 pictures per second; repaint only broken frames, same timing and sound; show before and after.
5. Save, report total credits and time.

## Part 2: the scene, blocks in this order
- SCENE CONTEXT: length, style, place, exact number of characters, tone.
- CHARACTERS: one line each: age (adult), build, hair, clothes, one mark. One power, one color each; opposite colors and shapes.
- LOCATION MAP: fixed objects that will be used or broken, near to far. `RULE:` line.
- FIRST FRAME: its message in one phrase; the hit already happening; camera height, lens degrees, tilt; who is on which third; blurred foreground object; brightest spot; one contrast.
- OPTICS: fights 90-107 degrees, wide 84, eyes and close details 47.
- CAMERA LIFE: a living operator (shake, jolt on each hit, whip, crash zoom); still only in the silence and impact frame.
- SHOTS: `0:00-0:03` style times with no gaps; camera first, then who does what, then what breaks.
  Rhythm: hit > eyes > exchange > new place > quick burst > power charging > 2 s silence with one tiny detail > biggest hit with the only impact frame > quiet ending, short dry line.
- PHYSICS: how the weather and materials react to each power.
- LIGHTING: one locked light + each power lights the scene in its own color.
- AUDIO: the running sound, effects, the exact seconds of silence, one huge boom.
- STYLE: line, shading, backgrounds, animated on twos, smears and impact frames; what it must look like (a frame from a real anime episode).
- QUALITY: stable faces, hair and clothes; five fingers; every hit readable.
- POSITIVE CONSTRAINTS: off-center frames, fixed screen sides, signs as shapes and pictograms, language of lines, hard cuts.

## Check before sending
- Original: no copied characters, no show, studio or artist names, and nothing reused from the sample prompts (scene, names, lines).
- Every shot 2 s or longer unless it is the burst; times join up and end at the full length.
- Each prop is followed to the end. No two lines fight each other.
- Vertical: fighters fit one above the other or on a diagonal; key action inside the middle.
- Say what to see, avoid "no/without" in the scene part.
- Vary the order, place and ending each time; keep a one-line log of each idea at the end of `guides/video-prompts.md` so none repeats.
