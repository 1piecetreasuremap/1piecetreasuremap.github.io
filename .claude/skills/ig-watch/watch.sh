#!/usr/bin/env bash
# ig-watch: turn a reel into things Claude can look at and read.
# Usage: watch.sh <instagram-or-youtube-url | local-video-file> [out-dir]
# Output: <out>/sheet.jpg (12 frames), hook.jpg (first 3s), transcript.txt/.srt,
#         summary.md (caption, stats, cut pace, audio level, transcript)
set -euo pipefail

SRC="${1:?usage: watch.sh <url-or-file> [out-dir]}"
MODEL="${WHISPER_MODEL:-$HOME/.local/share/whisper.cpp/models/ggml-base.bin}"
ROOT="${IG_WATCH_DIR:-$HOME/.social-agent-work/reel-analyses}"   # hidden work folder (owner rule 2026-12-20)
REFS="$HOME/Desktop/Projects/Social Media/Accounts/Manjome Sanda/References"

if [[ -f "$SRC" ]]; then
  ID="$(basename "${SRC%.*}")"
  OUT="${2:-$ROOT/$ID}"; mkdir -p "$OUT"
  cp "$SRC" "$OUT/video.mp4"
else
  ID="$(printf '%s' "$SRC" | sed -E 's#.*/(reel|reels|p|shorts)/([^/?]+).*#\2#; s#.*[?&]v=([^&]+).*#\1#')"
  OUT="${2:-$ROOT/$ID}"; mkdir -p "$OUT"
  if [[ ! -s "$OUT/video.mp4" ]]; then
    yt-dlp --no-warnings --no-playlist -q -f "best[ext=mp4]/best" \
      --write-info-json -o "$OUT/video.%(ext)s" "$SRC"
    [[ -f "$OUT/video.mp4" ]] || ffmpeg -loglevel error -y -i "$OUT"/video.* "$OUT/video.mp4"
  fi
fi
V="$OUT/video.mp4"

DUR="$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$V")"
RES="$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=s=x:p=0 "$V")"
HAS_AUDIO="$(ffprobe -v error -select_streams a -show_entries stream=index -of csv=p=0 "$V" | head -1)"

# crop letterbox bars (landscape clips inside a vertical frame)
CROP="$(ffmpeg -hide_banner -i "$V" -vf "fps=1,cropdetect=24:2:0" -t 60 -f null - 2>&1 | grep -oE 'crop=[0-9:]+' | sort | uniq -c | sort -rn | head -1 | awk '{print $2}')"
CROP="${CROP:-null}"
TILE_W=360; [[ "$CROP" != null ]] && (( $(echo "$CROP" | cut -d= -f2 | cut -d: -f1) > $(echo "$CROP" | cut -d: -f2) )) && TILE_W=480

# 12 evenly spaced frames, 4x3 grid
FPS="$(python3 -c "print(12/max(float('$DUR'),1))")"
ffmpeg -loglevel error -y -i "$V" -vf "$CROP,fps=$FPS,scale=$TILE_W:-2,tile=4x3:padding=4" -frames:v 1 "$OUT/sheet.jpg"

# the hook: 6 frames across the first 3 seconds
ffmpeg -loglevel error -y -t 3 -i "$V" -vf "$CROP,fps=2,scale=300:-2,tile=6x1:padding=4" -frames:v 1 "$OUT/hook.jpg"

# cut pace: scene changes above threshold
CUTS="$(ffmpeg -hide_banner -i "$V" -vf "select='gt(scene,0.3)',showinfo" -f null - 2>&1 | grep -c 'pts_time' || true)"
CUT_LIST="$(ffmpeg -hide_banner -i "$V" -vf "select='gt(scene,0.3)',showinfo" -f null - 2>&1 | grep -oE 'pts_time:[0-9.]+' | cut -d: -f2 | awk '{printf "%.1fs ", $1}' | head -c 600 || true)"

TRANSCRIPT="(no audio track)"; LOUD="n/a"
if [[ -n "$HAS_AUDIO" ]]; then
  ffmpeg -loglevel error -y -i "$V" -ar 16000 -ac 1 "$OUT/audio.wav"
  LOUD="$(ffmpeg -hide_banner -i "$OUT/audio.wav" -af volumedetect -f null - 2>&1 | grep -oE 'mean_volume: [-0-9.]+ dB' || true)"
  whisper-cli -m "$MODEL" -l "${WHISPER_LANG:-auto}" -mc 0 -f "$OUT/audio.wav" -otxt -osrt -of "$OUT/transcript" >/dev/null 2>&1 || true
  TRANSCRIPT="$(cat "$OUT/transcript.txt" 2>/dev/null || echo '(transcription failed)')"
  rm -f "$OUT/audio.wav"
fi

CAPTION="(local file, no caption)"; META=""
INFO="$(ls "$OUT"/video.info.json 2>/dev/null || true)"
if [[ -n "$INFO" ]]; then
  CAPTION="$(python3 -I -c "import json,sys;d=json.load(open(sys.argv[1]));print(d.get('description') or '')" "$INFO")"
  META="$(python3 -I -c "
import json,sys;d=json.load(open(sys.argv[1]))
f=lambda k:d.get(k)
print(f\"uploader: {f('uploader') or f('channel')} | date: {f('upload_date')} | views: {f('view_count')} | likes: {f('like_count')} | comments: {f('comment_count')}\")" "$INFO")"
fi

cat > "$OUT/summary.md" <<EOF
# $ID

source: $SRC
$META
length: ${DUR%.*}s · resolution: $RES · cuts: $CUTS ($(python3 -c "print(round($CUTS/max(float('$DUR'),1),2))") per second)
audio: ${LOUD}
cut times: $CUT_LIST

## Caption
$CAPTION

## Transcript (whisper; music-only reels come back as noise or [Music])
$TRANSCRIPT

## Images
- sheet.jpg: 12 frames, left to right then down, one every $(python3 -c "print(round(float('$DUR')/12,1))")s
- hook.jpg: the first 3 seconds, every 0.5s
EOF

# Owner's References get only the useful part: the note + the video (no frames/json)
if [[ -z "${IG_WATCH_DIR:-}" && -d "$REFS" ]]; then
  mkdir -p "$REFS/Reels"; cp -n "$OUT/video.mp4" "$REFS/Reels/$ID.mp4" 2>/dev/null || true
  NOTES="$REFS/Reel notes.md"; [[ -f "$NOTES" ]] || printf '# Reel notes\n' > "$NOTES"
  grep -q "^# $ID\$" "$NOTES" || { printf '\n---\n\n' >> "$NOTES"; cat "$OUT/summary.md" >> "$NOTES"; }
fi
echo "$OUT"
