---
name: ig-watch
description: >-
  Watch an Instagram reel, YouTube Short or local video by turning it into a
  frame contact sheet, a hook strip of the first 3 seconds, a cut-pace count
  and a Whisper transcript, then read and look at those. Use when the user
  shares a reel link or video and says "look at this", "watch this",
  "learn my style", "what do you think of this reel", or before /ig-reel when
  the user wants scripts in the style of their existing videos.
---

# ig-watch

Claude cannot play a video. This skill turns one into things Claude can read
and look at.

## Run it

```bash
~/.claude/skills/ig-watch/watch.sh "<reel url or file path>"
```

It prints the output folder (`~/.social-agent-work/reel-analyses/<id>/`, or `$IG_WATCH_DIR/<id>`; the note and video are also copied to `~/Desktop/Projects/Social Media/Accounts/Manjome Sanda/References/` as `Reel notes.md` + `Reels/<id>.mp4`), which holds:

- `summary.md`: caption, views/likes/comments, length, resolution, cut count
  and cut times, audio loudness, full transcript
- `sheet.jpg`: 12 evenly spaced frames, letterbox bars cropped
- `hook.jpg`: the first 3 seconds, one frame every 0.5s
- `transcript.txt` / `transcript.srt`
- `video.mp4` (re-runs reuse it instead of downloading again)

Read `summary.md`, then look at `hook.jpg` and `sheet.jpg` with the Read tool.

Options: `WHISPER_LANG=ja` (or `en`) forces a language when auto-detect picks
wrong. `WHISPER_MODEL=/path/to/ggml-*.bin` swaps the model.

## Rules

- **Public posts only, a handful at a time.** It uses yt-dlp without logging
  in. Never pass the user's cookies or password, never loop it over a whole
  account. Reading a few reels is fine; bulk downloading is scraping and breaks
  Instagram's terms.
- **The user's own reels, or ones they point at.** Downloaded files stay in
  `~/.social-agent-work/reel-analyses/` (videos also in `Video Editor/References/Reels/`). Do not re-upload anyone's video.
- **Whisper is a guess.** Music-only reels come back as noise or `[Music]`.
  Long clips can repeat one line at the end. Japanese anime audio transcribes
  in Japanese, with names often misheard. Say so instead of quoting it as fact.

## Learning a style

After 3 to 5 reels, write what is consistent across them into
`~/.claude/instagram/voice.md` (create it from the ig-agent template shape if
missing): format (talking head, voiceover, clip with text, card in hand),
length, cut pace, on-screen text style, music vs voice, how the caption
opens, and which of them performed best. Show the user before saving.
