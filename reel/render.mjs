#!/usr/bin/env node
// Market Watch reel ("Hype" look): input JSON -> 1080x1920 MP4 + caption .txt, with a free local AI voice (Piper).
//
//   node render.mjs <input.json> [out.mp4]
//
// Input: {"then":"Dec 2","now":"Dec 3","up":[{name,number,before,now,percent,pid}],"down":[...]}
// Optional input keys: "game" (default "One Piece"), "market" (top-left chip), "credit".
// Env: TTS (kokoro | piper, default kokoro; Kokoro falls back to Piper on any error),
//      VOICE (default: today's turn in ROTATION, all 4 voices), KOKORO_SPEED (default 1.08), PIPER_VOICE (default en_US-ryan-high),
//      MAX_PER_SIDE (default 4), PYTHON (default python3),
//      CHROME_MODE (optional, e.g. chrome-for-testing when rendering on a Mac with the screen locked).
// Needs: node 18+, python3 with `pip install -r requirements.txt`. ffmpeg/Chrome come with Remotion.
import fs from 'node:fs';
import path from 'node:path';
import {execFileSync, spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {Readable} from 'node:stream';
import {pipeline} from 'node:stream/promises';
import {finalize} from './finalize.mjs';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const [, , inputPath, outArg] = process.argv;
if (!inputPath) { console.error('usage: node render.mjs <input.json> [out.mp4]'); process.exit(1); }
const input = JSON.parse(fs.readFileSync(inputPath, 'utf8'));
const out = path.resolve(outArg || path.join(ROOT, 'out', `market-watch-${new Date().toISOString().slice(0, 10)}.mp4`));
const PY = process.env.PYTHON || 'python3';
const VOICE = process.env.PIPER_VOICE || 'en_US-ryan-high';
const TTS = (process.env.TTS || 'kokoro').toLowerCase();
const KOKORO_SPEED = Number(process.env.KOKORO_SPEED || 1.08);
const MAX = Number(process.env.MAX_PER_SIDE || 4);
const RUN = path.join(ROOT, 'public', 'run');
const VOICES = path.join(ROOT, 'voices');
// get the 3D tools ready while the voice is made (2026-12-22: a slow setup left no time for the 3D cards)
if (process.env.NO_3D !== '1' && process.platform === 'linux')
  spawn(PY, [path.join(ROOT, '../weekly/card3d.py'), 'tools'], {stdio: 'inherit'}).on('error', () => {}).unref();

// ---------- dates ----------
const fmt = (d) => d.toLocaleDateString('en-US', {month: 'short', day: 'numeric', timeZone: 'UTC'});
const today = new Date();
const now = input.now || fmt(today);
const then = input.then || fmt(new Date(today.getTime() - 864e5));
const game = input.game || 'One Piece';
// ---------- whose turn is it? (owner, 2026-12-22: "rotate all voices to all reels") ----------
// Female, male, female, male... per game, day by day; the two games are 3 steps apart, so each game gets all 4 voices
// in 4 days and the two reels of one day never share a voice. Same OK'd voices as weekly/voices.py.
const ROTATION = ['af_heart', 'am_puck', 'af_bella', 'am_michael'];
const nyDay = Math.floor(Date.parse(new Date().toLocaleDateString('en-CA', {timeZone: 'America/New_York'}) + 'T00:00:00Z') / 864e5);
const turn = process.env.VOICE || ROTATION[(nyDay + (game === 'One Piece' ? 3 : 0)) % 4];
let usedVoice = turn;
const ART = game === 'One Piece' ? 'Eiichiro Oda/Shueisha, Toei Animation, Bandai' : 'Studio Dice/SHUEISHA, TV TOKYO, KONAMI';

// ---------- clean names ----------
// "Edward.Newgate (001) (Alternate Art) · Foil" -> display "Edward.Newgate", spoken "Edward Newgate"
// spelling hints for names the voices get wrong (whole words, case-sensitive)
// Luffy: said "Loo-fee" like fans say it (owner, 2026-12-17; plain "Luffy" came out "Luh-fee", whisper heard "Lafay")
const SAY = {Vinsmoke: 'Vin smoke', Luffy: 'Loofy'};
const parse = (raw) => {
  const name = raw.replace(/·\s*foil/i, '').replace(/\s*\([^)]*\)/g, '').replace(/\s*\(.*$/, '').replace(/\s+-\s+[A-Z]+\d*-\d+\s*$/, '').trim();  // also drops a cut-off "(..." and a trailing " - P-145"
  const spoken = Object.entries(SAY).reduce((t, [k, v]) => t.replace(new RegExp(`\\b${k}\\b`, 'g'), v), name).replace(/\bVol\.\s*/gi, 'Volume ').replace(/\./g, ' ').replace(/!!/g, '').replace(/&/g, ' and ').replace(/·/g, ',').replace(/\s+/g, ' ').trim();
  return {name, spoken};
};
const sayMoney = (v) => {
  if (v >= 10) return `${Math.round(v).toLocaleString('en-US')} dollars`;
  const d = Math.floor(v), c = Math.round((v - d) * 100);
  return c >= 10 ? `${d} dollars ${c}` : c ? `${d} dollars and ${c} cents` : `${d} dollars`;
};
const sayPct = (p) => `${Math.abs(Math.round(p)).toLocaleString('en-US')} percent`;

// risers biggest first, then drops biggest first; ranked per side
const pick = (arr, dir) => [...(arr || [])]
  .sort((a, b) => (dir === 'up' ? b.percent - a.percent : a.percent - b.percent))
  .slice(0, MAX)
  .map((c, i) => ({dir, rank: i + 1, raw: c, ...parse(c.name)}));
const ups = pick(input.up, 'up');
const downs = pick(input.down, 'down');
if (!ups.length && !downs.length) { console.error('input has no movers'); process.exit(1); }
const all = [...ups, ...downs];
// the reel opens on the biggest price move, up or down, instead of a title (owner, 2026-12-22: "Yes, biggest move"); then the rest in order
const opener = [...all].sort((a, b) => Math.abs(b.raw.percent) - Math.abs(a.raw.percent))[0];
const seq = [opener, ...all.filter((c) => c !== opener)];

// ---------- script: one short line per card, the biggest move first. No questions, no calls to action. ----------
const lines = seq.map((c) => `${c.spoken}, ${c.dir === 'up' ? 'up' : 'down'} ${sayPct(c.raw.percent)}, now ${sayMoney(c.raw.now)}.`);

// ---------- workspace ----------
fs.rmSync(RUN, {recursive: true, force: true});
fs.mkdirSync(RUN, {recursive: true});
fs.mkdirSync(path.dirname(out), {recursive: true});

const download = async (url, dest) => {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${r.status} for ${url}`);
  await pipeline(Readable.fromWeb(r.body), fs.createWriteStream(dest + '.part'));
  fs.renameSync(dest + '.part', dest);
};
const getVoices = async () => {
  const KOKORO = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/';
  fs.mkdirSync(VOICES, {recursive: true});
  for (const f of ['kokoro-v1.0.onnx', 'voices-v1.0.bin']) {
    if (!fs.existsSync(path.join(VOICES, f))) { console.log(`downloading ${f}...`); await download(KOKORO + f, path.join(VOICES, f)); }
  }
};
// ---------- Yu-Gi-Oh! = the Tomb look (owner, 2026-12-24: "just use this template from now on for the reels for the Yu-Gi-Oh!") ----------
// tomb/make.py makes the whole video. Anything goes wrong there = the old look below still goes out and the watchdog tells ("ygo-tomb").
const card3dFile = path.join(ROOT, '../weekly/out/card3d.json');
let tomb = false;
if (game === 'Yu-Gi-Oh!' && process.env.TOMB !== '0') {
  try {
    await getVoices();
    const raw = path.join(RUN, 'tomb-raw.mp4');
    execFileSync(PY, [path.join(ROOT, 'tomb/make.py'), path.resolve(inputPath), raw], {stdio: 'inherit', timeout: 52 * 60 * 1000  /* job limit 60 min since 2026-12-24 (owner: "Yes, raise it"); leaves room to finish and post */, env: {...process.env, VOICES: VOICES + '/'}});
    const loud = finalize(raw, out);
    console.log(`Tomb look: loudness ${loud.lufs} LUFS, true peak ${loud.truePeak} dBTP`);
    fs.mkdirSync(path.dirname(card3dFile), {recursive: true});
    fs.writeFileSync(card3dFile, JSON.stringify({ok: true, why: '', look: 'tomb', lines: fs.readFileSync(path.join(ROOT, 'tomb/lines_from.txt'), 'utf8')}));
    usedVoice = 'am_michael'; tomb = true;
  } catch (e) { console.error('TOMB LOOK FAILED, old look instead:', e.message.split('\n')[0]); }
}
// ---------- One Piece = the Sea Map look (owner, 2026-12-24: "I like the [Sea Map] more" ... "Go ahead") ----------
// seamap/make.py makes the whole video, same rules as the Tomb; the alarm is "op-seamap". SEA_MAP = false = the old look again.
const SEA_MAP = true;  // owner, 2026-12-24: "Looks good, go"
let seamap = false;
if (game === 'One Piece' && (process.env.SEAMAP || (SEA_MAP ? '1' : '0')) === '1') {
  try {
    await getVoices();
    const raw = path.join(RUN, 'seamap-raw.mp4');
    execFileSync(PY, [path.join(ROOT, 'seamap/make.py'), path.resolve(inputPath), raw], {stdio: 'inherit', timeout: 52 * 60 * 1000  /* job limit 60 min since 2026-12-24 (owner: "Yes, raise it"); leaves room to finish and post */, env: {...process.env, VOICES: VOICES + '/'}});
    const loud = finalize(raw, out);
    console.log(`Sea Map look: loudness ${loud.lufs} LUFS, true peak ${loud.truePeak} dBTP`);
    fs.mkdirSync(path.dirname(card3dFile), {recursive: true});
    fs.writeFileSync(card3dFile, JSON.stringify({ok: true, why: '', look: 'seamap', lines: fs.readFileSync(path.join(ROOT, 'seamap/lines_from.txt'), 'utf8')}));
    usedVoice = 'am_puck'; seamap = true;
  } catch (e) { console.error('SEA MAP LOOK FAILED, old look instead:', e.message.split('\n')[0]); }
}
if (!tomb && !seamap) {
// ---------- voice: Kokoro (free, local, most natural), Piper as the fallback ----------
const jobs = lines.map((text, i) => ({text, file: path.join(RUN, `vo-${i}.wav`)}));
const speakKokoro = async (voice) => {
  await getVoices();
  execFileSync(PY, [path.join(ROOT, 'tts_kokoro.py'), VOICES, voice, String(KOKORO_SPEED)],
    {input: JSON.stringify(jobs), stdio: ['pipe', 'inherit', 'inherit']});
};
const speakPiper = () => {
  const model = path.join(VOICES, `${VOICE}.onnx`);
  if (!fs.existsSync(model)) {
    fs.mkdirSync(VOICES, {recursive: true});
    console.log(`downloading voice ${VOICE}...`);
    execFileSync(PY, ['-m', 'piper.download_voices', VOICE, '--download-dir', VOICES], {stdio: 'inherit'});
  }
  lines.forEach((text, i) => execFileSync(PY, ['-m', 'piper', '-m', model, '-f', path.join(RUN, `vo-${i}.wav`), '--length-scale', '0.92'], {input: text}));
};
if (TTS === 'kokoro') {
  try { await speakKokoro(usedVoice); } catch (e) { console.warn(`Kokoro failed (${e.message.split('\n')[0]}), using Piper`); usedVoice = 'piper'; speakPiper(); }
} else { usedVoice = 'piper'; speakPiper(); }
console.log(`voice: ${usedVoice}`);
if (process.env.VOICE_ONLY === '1') process.exit(0);  // test of the voice step, no video
const wavDuration = (file) => {
  const b = fs.readFileSync(file);
  const byteRate = b.readUInt32LE(28);
  let o = 12;
  while (o < b.length - 8) {
    const id = b.toString('ascii', o, o + 4), size = b.readUInt32LE(o + 4);
    if (id === 'data') return size / byteRate;
    o += 8 + size;
  }
  throw new Error(`no data chunk in ${file}`);
};
// human pauses: each line gets its own breath before it (0-0.27 s on top of the base gap), never one fixed gap
const BREATH = [0, 4, 7, 2, 6, 3, 8, 1, 5];
// captions show the real names: respellings in SAY are only for the voice ("Loofy" is said, "Luffy" is shown)
const unsay = (t) => Object.entries(SAY).reduce((x, [k, v]) => x.replace(new RegExp(`\\b${v}\\b`, 'g'), k), t);
const vo = lines.map((text, i) => ({file: `run/vo-${i}.wav`, text, show: unsay(text), dur: wavDuration(path.join(RUN, `vo-${i}.wav`)), lead: BREATH[i % BREATH.length]}));

// ---------- sound effects, made here so there is nothing to download or license ----------
const writeWav = (file, samples, rate = 44100) => {
  const b = Buffer.alloc(44 + samples.length * 2);
  b.write('RIFF', 0); b.writeUInt32LE(36 + samples.length * 2, 4); b.write('WAVE', 8);
  b.write('fmt ', 12); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(rate, 24); b.writeUInt32LE(rate * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34);
  b.write('data', 36); b.writeUInt32LE(samples.length * 2, 40);
  samples.forEach((v, i) => b.writeInt16LE(Math.round(Math.max(-1, Math.min(1, v)) * 32767), 44 + i * 2));
  fs.writeFileSync(file, b);
};
let seed = 7;
const noise = () => { seed = (seed * 16807) % 2147483647; return seed / 1073741823.5 - 1; };
{ // whoosh: filtered noise swelling in and out
  const n = Math.round(44100 * 0.42), s = [];
  let lp = 0;
  for (let i = 0; i < n; i++) {
    const t = i / n, env = Math.sin(Math.PI * Math.pow(t, 0.7)) ** 2;
    lp += (0.02 + 0.25 * Math.sin(Math.PI * t)) * (noise() - lp);
    s.push(lp * env * 2.2);
  }
  writeWav(path.join(RUN, 'whoosh.wav'), s);
}
{ // hit: low boom with a click on top
  const n = Math.round(44100 * 0.55), s = [];
  let ph = 0;
  for (let i = 0; i < n; i++) {
    const t = i / 44100;
    ph += (2 * Math.PI * (45 + 120 * Math.exp(-t * 18))) / 44100;
    s.push(Math.sin(ph) * Math.exp(-t * 6) * 0.9 + noise() * Math.exp(-t * 60) * 0.5);
  }
  writeWav(path.join(RUN, 'hit.wav'), s);
}

// ---------- cash counter for the NOW price: ticks that speed up, then a landing scaled to the price ----------
// small (< $5): low, soft ticks + dull "meh"; mid: ka-ching; big ($20+ or the #1 riser): brighter, longer, double ka-ching.
// Drops are pitched lower and darker. Count length matches the on-screen count (28 frames at 30 fps).
const COUNT_SEC = 28 / 30;
const TIERS = {
  small: {f: 1300, gain: 0.45, iv0: 0.07, iv1: 0.045, land: 0.3},
  mid: {f: 2500, gain: 0.7, iv0: 0.06, iv1: 0.03, land: 0.8},
  big: {f: 3400, gain: 0.9, iv0: 0.055, iv1: 0.022, land: 1.4},
};

// room tone: faint, soft noise (about -62 dB) under the whole reel, so the gaps between lines
// sound like a quiet room instead of digital silence
{
  const n = 44100 * 90, s = new Float32Array(n);
  let a = 0, b = 0;
  for (let i = 0; i < n; i++) {
    const w = Math.random() * 2 - 1;
    a = 0.985 * a + 0.015 * w; // soft low rumble
    b = 0.6 * b + 0.4 * w;     // a little air
    s[i] = a * 2.2 + b * 0.12;
  }
  let rms = 0; for (let i = 0; i < n; i++) rms += s[i] * s[i];
  const g = Math.pow(10, -62 / 20) / Math.sqrt(rms / n);
  for (let i = 0; i < n; i++) s[i] *= g;
  writeWav(path.join(RUN, 'room.wav'), s);
}
const SRATE = 44100;
const cashCounter = (tier, dark) => {
  const p = TIERS[tier], pitch = dark ? 0.72 : 1, dur = COUNT_SEC;
  const out = new Float64Array(Math.round(SRATE * (dur + p.land + 0.1)));
  const add = (at, len, fn) => { const s = Math.round(at * SRATE); for (let i = 0; i < len * SRATE && s + i < out.length; i++) out[s + i] += fn(i / SRATE); };
  const tick = (at, f, g) => { let prev = 0; add(at, 0.018, (x) => { const n = noise(), hp = n - prev; prev = n;
    return g * (hp * Math.exp(-x * 420) * 0.4 + Math.sin(2 * Math.PI * f * x) * Math.exp(-x * 260) * 0.5 + Math.sin(2 * Math.PI * 170 * x) * Math.exp(-x * 140) * 0.35); }); };
  const ching = (at, base, len, decay, g) => add(at, len, (x) => {
    const vib = 1 + 0.002 * Math.sin(2 * Math.PI * 6 * x);
    const s = [[1, 1], [1.26, 0.7], [1.5, 0.55], [2, 0.45], [2.52, 0.3], [3.01, 0.2]].reduce((a, [r, amp]) => a + amp * Math.sin(2 * Math.PI * base * r * x * vib), 0);
    return g * (s * Math.exp(-x * decay) * 0.35 + noise() * Math.exp(-x * 300) * 0.8);
  });
  for (let t = 0; t < dur - 0.012;) {
    const prog = t / dur;
    tick(t, p.f * pitch * (1 + 0.18 * prog), p.gain * (0.55 + 0.45 * prog));
    t += p.iv0 + (p.iv1 - p.iv0) * prog; // speeds up
  }
  if (tier === 'small') { let ph = 0; add(dur, p.land, (x) => { ph += 2 * Math.PI * (300 - 80 * x / p.land) * pitch / SRATE; return Math.sin(ph) * Math.exp(-x * 14) * 0.5; }); }
  else if (tier === 'mid') ching(dur, 2093 * pitch, p.land, dark ? 8 : 5.5, 0.7);
  else { ching(dur, 2637 * pitch, p.land, dark ? 4 : 2.6, 0.85); ching(dur + 0.09, 3136 * pitch, p.land - 0.09, dark ? 4.5 : 3, 0.6); }
  const peak = out.reduce((m, v) => Math.max(m, Math.abs(v)), 0) || 1;
  return Array.from(out, (v) => (v / peak) * p.gain);
};
const tierOf = (c) => (c.raw.now >= 20 || (c.dir === 'up' && c.rank === 1) ? 'big' : c.raw.now >= 5 ? 'mid' : 'small');
all.forEach((c, i) => writeWav(path.join(RUN, `cash-${i}.wav`), cashCounter(tierOf(c), c.dir === 'down'), SRATE));

// ---------- card images (TCGplayer CDN); a missing image falls back to a name plate ----------
// Reads width/height from JPEG, PNG or WebP bytes (no extra packages needed).
const imageSize = (b) => {
  if (b[0] === 0x89 && b.toString('ascii', 1, 4) === 'PNG') return {w: b.readUInt32BE(16), h: b.readUInt32BE(20)};
  if (b.toString('ascii', 0, 4) === 'RIFF' && b.toString('ascii', 8, 12) === 'WEBP') {
    const kind = b.toString('ascii', 12, 16);
    if (kind === 'VP8X') return {w: 1 + b.readUIntLE(24, 3), h: 1 + b.readUIntLE(27, 3)};
    if (kind === 'VP8L') { const v = b.readUInt32LE(21); return {w: (v & 0x3fff) + 1, h: ((v >> 14) & 0x3fff) + 1}; }
    return {w: b.readUInt16LE(26) & 0x3fff, h: b.readUInt16LE(28) & 0x3fff};
  }
  let o = 2; // JPEG: walk markers to the first start-of-frame
  while (o < b.length - 9) {
    if (b[o] !== 0xff) { o++; continue; }
    const m = b[o + 1];
    if (m >= 0xc0 && m <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(m)) return {w: b.readUInt16BE(o + 7), h: b.readUInt16BE(o + 5)};
    o += 2 + b.readUInt16BE(o + 2);
  }
  return null;
};
// Try every free source and keep the widest image. An input mover may also give "image": "<url>"
// (e.g. the official product picture for sealed products); it is tried first.
// Images under ~600px are still used, but the template shows them at most 1.5x their real size.
const toCard = async (c) => {
  const pid = c.raw.pid;
  const urls = [c.raw.image, ...(pid ? [`_in_1000x1000.jpg`, `_1000w.jpg`, `_in_800x800.jpg`].map((s) => `https://tcgplayer-cdn.tcgplayer.com/product/${pid}${s}`) : [])].filter(Boolean);
  let best = null;
  for (const url of urls) {
    try {
      const r = await fetch(url);
      if (!r.ok) continue;
      const buf = Buffer.from(await r.arrayBuffer());
      const size = imageSize(buf);
      if (size && (!best || size.w > best.w)) best = {...size, buf, ext: buf[0] === 0x89 ? 'png' : buf.toString('ascii', 8, 12) === 'WEBP' ? 'webp' : 'jpg'};
      if (best && best.w >= 600) break;
    } catch { /* try the next source */ }
  }
  let img = null;
  if (best) {
    img = `run/${pid || c.rank + c.dir}.${best.ext}`;
    fs.writeFileSync(path.join(ROOT, 'public', img), best.buf);
    if (best.w < 600) console.warn(`small image for ${c.name}: ${best.w}x${best.h}, shown at most 1.5x`);
  } else throw new Error(`no image for ${c.name}: the reel is not made, so it never posts with an empty card`);
  return {dir: c.dir, rank: c.rank, name: c.name, number: c.raw.number || '', before: c.raw.before, now: c.raw.now, percent: c.raw.percent,
    img, imgW: best?.w, imgH: best?.h, cash: `run/cash-${all.indexOf(c)}.wav`};
};

// ---------- render ----------
const props = {
  then, now, open: all.indexOf(opener),
  market: input.market || (game === 'One Piece' ? 'OP TCG MARKET' : `${game} MARKET`.toUpperCase()),
  credit: input.credit || 'TCGplayer market prices · a guide, not advice'  /* no © / fan-made line (owner, 2026-12-21) */,
  ups: await Promise.all(ups.map(toCard)),
  downs: await Promise.all(downs.map(toCard)),
  lines: vo, whoosh: 'run/whoosh.wav', hit: 'run/hit.wav', room: 'run/room.wav',
  debugSafe: process.env.DEBUG_SAFE === '1',
};
const propsFile = path.join(RUN, 'props.json');
fs.writeFileSync(propsFile, JSON.stringify(props, null, 2));
// 3D cards + upscaled pictures (owner, 2026-12-17); sound is not touched. If it fails the cards stay flat.
if (process.env.NO_3D !== '1') {
  try { execFileSync(PY, [path.join(ROOT, '../weekly/card3d.py'), 'prep', propsFile, path.join(ROOT, 'public')], {stdio: 'inherit', timeout: 20 * 60 * 1000, env: {...process.env, CARD3D_BUDGET: process.env.CARD3D_BUDGET || '600'}}); }
  catch (e) { console.error('3D cards skipped:', e.message); }
}
const rawOut = path.join(RUN, 'raw.mp4');
execFileSync('npx', ['remotion', 'render', 'src/index.ts', 'MarketWatch', rawOut, `--props=${propsFile}`, '--log=error', '--audio-bitrate=320k', '--crf=14',
  ...(process.env.CHROME_MODE ? [`--chrome-mode=${process.env.CHROME_MODE}`, '--bundle-cache=false'] : [])],
  {cwd: ROOT, stdio: 'inherit'});
// final pass: platform-ready encode + loudness (-14 LUFS, -1 dBTP), see finalize.mjs
const loud = finalize(rawOut, out);
console.log(`loudness ${loud.lufs} LUFS, true peak ${loud.truePeak} dBTP`);

if (game === 'Yu-Gi-Oh!' || SEA_MAP) try { fs.writeFileSync(card3dFile, JSON.stringify({...JSON.parse(fs.readFileSync(card3dFile, 'utf8')), look: 'old'})); } catch { /* no 3D status: reel_post.py says so */ }
}  // end of the old look

// ---------- caption next to the video (same name, .txt) for the posting step ----------
const money = (v) => `$${v.toFixed(2)}`;
const pctTxt = (p) => `${p > 0 ? '+' : '-'}${Math.abs(Math.round(p)).toLocaleString('en-US')}%`;
const row = (c) => `${c.dir === 'up' ? '🟢' : '🔴'} ${c.name}${c.raw.number ? ` (${c.raw.number})` : ''}: ${money(c.raw.before)} → ${money(c.raw.now)} (${pctTxt(c.raw.percent)})`;
// YouTube title (first line, read by the posting step): one card, a big number, a word or two in caps,
// under 100 characters, never a question
const ytTitle = (() => {
  const c = [...all].sort((x, y) => Math.abs(y.raw.percent) - Math.abs(x.raw.percent))[0];
  const big = Math.abs(c.raw.percent) >= 25;
  const verb = c.dir === 'up' ? (big ? 'SURGES' : 'RISES') : (big ? 'CRASHES' : 'DROPS');
  const price = c.raw.now >= 10 ? `$${Math.round(c.raw.now).toLocaleString('en-US')}` : money(c.raw.now);
  const tail = ` ${verb} ${pctTxt(c.raw.percent)} to ${price} | ${game} TCG Market Watch`;
  const fit = 99 - tail.length;
  const name = c.name.length > fit ? c.name.slice(0, fit - 1).trimEnd() + '…' : c.name;
  return `${name}${tail}`.slice(0, 99);
})();
const caption = [
  `YouTube title: ${ytTitle}`,
  '',
  `📈 ${game === 'One Piece' ? '' : game + ' '}Market Watch · ${now}`,
  '',
  `The biggest ${game} TCG price moves since ${then}:`,
  '',
  ...all.map(row),
  '',
  'Prices are TCGplayer market prices via TCGCSV. They change daily, so this is a guide, not buying advice.',
  '',
  game === 'One Piece' ? '#onepiecetcg #onepiececardgame #optcg #tcg #cardprices' : '#yugioh #yugiohtcg #tcg #cardprices #yugiohcards',
].join('\n');
fs.writeFileSync(out.replace(/\.mp4$/, '.txt'), caption + '\n');
fs.writeFileSync(out.replace(/\.mp4$/, '.voice'), usedVoice + '\n');  // reel_post.py logs it
console.log(out);
