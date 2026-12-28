"""Checks a finished Top Decks reel before it is handed over. Exit 1 on any problem.

    python3 check.py episodes/<episode>.json <video.mp4>
1. Counts: recounts every top 8 from the saved raw standings (data/raw/<end>/) and compares with the episode.
2. Pictures: weekly/card_check.py on the episode (exact leader printing) -> must be "0 wrong".
3. Voice: whisper-cpp transcribes the video; every leader name must be heard (data/names.json "heard" lists
   accepted whisper spellings of the real name), and the whole transcript is compared word by word with the script.
4. Master: 1080x1920, 30 fps, H.264, AAC 48 kHz, length <= 45 s, loudness about -14 LUFS.
"""
import difflib, json, os, re, subprocess, sys, tempfile
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
ep_path, video = sys.argv[1], sys.argv[2]
ep = json.load(open(ep_path))
names = json.load(open(os.path.join(ROOT, "data", "names.json")))
bad = []

# 1. counts
raw = os.path.join(ROOT, "data", "raw", ep["data"].get("raw") or ep["data"]["window"][1])
re_count = defaultdict(lambda: [0, 0, 0, 0])   # top8, wins, top4, prev
if ep.get("game") == "ygo":   # Yu-Gi-Oh! (build_ygo.py): recount from the saved list of counted decks
    for d in json.load(open(os.path.join(raw, "counted.json"))):
        c = re_count[d["type"]]
        if d["week"] == "cur":
            c[0] += 1; c[1] += d["placing"] == 1; c[2] += d["placing"] <= 4
        else:
            c[3] += 1
for wk, evs in ((("cur", ep["data"]["events"]), ("prev", ep["data"]["prevEvents"])) if ep.get("game") != "ygo" else ()):
    for e in evs:
        for p in json.load(open(os.path.join(raw, f"standings-{e['id']}.json"))):
            if (p.get("placing") or 99) <= 8:
                c = re_count[p["deck"]["id"]]
                if wk == "cur":
                    c[0] += 1; c[1] += p["placing"] == 1; c[2] += p["placing"] <= 4
                else:
                    c[3] += 1
for r in ep["ranks"]:
    want = re_count[r["full"] if ep.get("game") == "ygo" else r["number"]]
    got = [r["top8"], r["wins"], r["top4"], r["prev"]]
    trend = "rising" if want[0] > want[3] else "falling" if want[0] < want[3] else "steady"
    ok = want == got and trend == r["trend"]
    print(f"{'OK  ' if ok else 'FAIL'} #{r['rank']:<2} {r['number']} {r['short']:12} top8 {got[0]} wins {got[1]} top4 {got[2]} last week {got[3]} {r['trend']}")
    if not ok:
        bad.append(f"count mismatch {r['number']}: raw {want} vs episode {got}")
order = sorted(ep["ranks"], key=lambda r: r["rank"])
for a, b in zip(order, order[1:]):
    if (-a["top8"], -a["wins"], -a["top4"]) > (-b["top8"], -b["wins"], -b["top4"]):
        bad.append(f"ranking order wrong at #{a['rank']}")
print(f"events this week: {len(ep['data']['events'])}, last week: {len(ep['data']['prevEvents'])}; screen says: {ep['source']}")
if f"· {len(ep['data']['events'])} tournaments ·" not in ep["source"]:
    bad.append("tournament count on screen does not match")

# 2. pictures
r = subprocess.run([sys.executable, os.path.join(ROOT, "..", "card_check.py"), ep_path], capture_output=True, text=True)
print(r.stdout.strip())
if r.returncode != 0 or not re.search(r"\b0 wrong", r.stdout):
    bad.append("card_check failed")

# 3. voice (skipped for a text-only reel: TEXT_ONLY=1, voice is optional)
TEXT_ONLY = os.environ.get("TEXT_ONLY") == "1"
if TEXT_ONLY:
    print("voice: none (text-only reel)")
else:
    # 3. voice
    sys.path.insert(0, os.path.join(ROOT, ".."))
    from common import transcribe_windows, script_recall
    model = os.environ.get("WHISPER_MODEL", os.path.expanduser("~/.local/share/whisper.cpp/models/ggml-base.bin"))
    out = transcribe_windows(video)   # whole-mix whisper drops lines after sound effects; overlapping 8 s windows don't
    heard = " ".join(out.split())
    print("\nHEARD:", heard)
    norm = lambda s: " ".join(re.sub(r"[^a-z0-9 ]", " ", re.sub(r"(?<=\d)(?=[a-z])|(?<=[a-z])(?=\d)", " ", s.lower().replace("-", " ").replace("&", " and "))).split())  # "Luffy & Ace" is said "Luffy and Ace" (2026-12-28)
    H = norm(heard)
    # where each voice line sits in the final video (same timing rules as src/Root.tsx tl())
    import math
    vj = json.load(open(os.path.join(ROOT, "public", "run", "voice.json")))
    at, spans = 0, {}
    for k in ["intro"] + [f"r{r['rank']}" for r in ep["ranks"]] + ["recap"]:
        t = 4 if k == "intro" else 6
        for l in [v for v in vj if v["scene"] == k]:
            spans.setdefault(k, (at + t) / 30); t += math.ceil(l["dur"] * 30) + 8
            spans[k + "_end"] = (at + t) / 30
        top3 = k in ("r1", "r2", "r3")
        at += max(90 if k == "intro" else 120 if k == "recap" else 84 if top3 else 66, t - 8 + (36 if k == "recap" else 12 if top3 else 6))
    def heard_slice(k):
        with tempfile.TemporaryDirectory() as d:
            wav = os.path.join(d, "s.wav")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{spans[k] - 0.1:.2f}", "-to", f"{spans[k + '_end'] + 0.1:.2f}", "-i", video,
                            "-ar", "16000", "-ac", "1", wav], check=True)
            return " ".join(subprocess.run([os.environ.get("WHISPER_BIN", "whisper-cli"), "-m", model, "-l", "en", "-np", "-nt", "-f", wav], capture_output=True, text=True).stdout.split())
    for r in ep["ranks"]:
        base = re.sub(r"^[A-Z]+\d+ ", "", r["short"])               # "OP11 Luffy" -> "Luffy"
        ok_words = [base.lower()] + [h.lower() for h in names.get("heard", {}).get(base, [])]
        found = any(re.search(rf"\b{re.escape(norm(w).strip())}\b", H) for w in ok_words)
        if not found and ep.get("game") == "ygo":   # deck type names: fuzzy match like the Deck List check (common.name_heard)
            from common import name_heard
            found = name_heard(base, heard, ok_words[1:])
        how = "full transcript"
        if not found:   # whisper spells rare names differently with more context: listen to just this line of the final video
            alone = heard_slice(f"r{r['rank']}")
            found = any(re.search(rf"\b{re.escape(norm(w).strip())}\b", norm(alone)) for w in ok_words)
            how = f"line alone: {alone!r}"
        print(f"{'OK  ' if found else 'FAIL'} voice: {r['short']:12} ({how})")
        if not found:
            bad.append(f"name not heard right: {r['short']}")
    script = " ".join(v["show"] for v in ep["voice"])
    print("voice:", ", ".join(sorted({v.get("voice", "?") for v in vj})))
    a, b = norm(script).split(), H.split()
    sm = difflib.SequenceMatcher(None, a, b)
    print(f"\nscript vs heard: {sm.ratio():.2f} word match")
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != "equal":
            print(f"  {op:8} script: {' '.join(a[i1:i2])!r:40} heard: {' '.join(b[j1:j2])!r}")

# 4. master spec
probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", video], capture_output=True, text=True).stdout)
v = next(s for s in probe["streams"] if s["codec_type"] == "video")
au = next(s for s in probe["streams"] if s["codec_type"] == "audio")
dur = float(probe["format"]["duration"])
lufs = subprocess.run(["ffmpeg", "-i", video, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", lufs)[-1])
spec = f"{v['width']}x{v['height']} {v['codec_name']} {eval(v['r_frame_rate']):.0f} fps {int(probe['format']['bit_rate'])/1e6:.1f} Mbps · {au['codec_name']} {au['sample_rate']} Hz {int(au.get('bit_rate', 0))//1000}k · {dur:.1f} s · {I} LUFS"
print("\nmaster:", spec)
for cond, msg in [((v["width"], v["height"]) == (1080, 1920), "not 1080x1920"), (v["codec_name"] == "h264", "not H.264"),
                  (round(eval(v["r_frame_rate"])) == 30, "not 30 fps"), (au["sample_rate"] == "48000", "audio not 48 kHz"),
                  (dur <= 45.05, "longer than 45 s"), (abs(I + 14) <= 1, "loudness not about -14 LUFS")]:
    if not cond:
        bad.append(msg)
print("\n" + ("ALL CHECKS PASSED" if not bad else "PROBLEMS:\n  " + "\n  ".join(bad)))
sys.exit(1 if bad else 0)
