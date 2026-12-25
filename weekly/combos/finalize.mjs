// Final encode shared by every reel: one master that meets Instagram Reels, TikTok, YouTube Shorts,
// Facebook Reels and Threads upload specs.
//   H.264 High, yuv420p, BT.709 SDR, VBR ~12 Mbps (max 20), AAC-LC 48 kHz stereo 192 kbps,
//   +faststart, loudness -14 LUFS integrated / -1 dBTP.
// Loudness: gain to -14 LUFS, then a soft lookahead peak limiter (plain JS, because Remotion's bundled
// ffmpeg has no limiter filter), repeated until the measured level is on target.
// Uses Remotion's bundled ffmpeg, so it works anywhere the render works (macOS, ubuntu).
//
//   node finalize.mjs <in.mp4> <out.mp4> [audio.wav]   or   import {finalize} from './finalize.mjs'
// With audio.wav, the picture comes from in.mp4 and the sound from audio.wav (e.g. a mix without the music bed).
import {spawnSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SR = 48000;
const TARGET_I = -14, MAX_TP = -1;
const run = (args, encoding = 'utf8') => {
  const r = spawnSync('npx', ['remotion', 'ffmpeg', '-hide_banner', ...args], {cwd: HERE, encoding, maxBuffer: 512 << 20});
  if (r.status !== 0) throw new Error(`ffmpeg failed: ${String(r.stderr || '').slice(-800)}`);
  return r;
};
// the bundled ffmpeg is a slim build: WAV with 16/24-bit PCM is the only raw audio it has
const AAC = ['-c:a', 'aac', '-profile:a', 'aac_low', '-b:a', '192k', '-ar', String(SR), '-ac', '2'];
const PRE = 0.5; // decode 6 dB down so nothing clips before the limiter sees it
const readWav = (buf) => {
  let o = 12;
  while (buf.toString('ascii', o, o + 4) !== 'data') o += 8 + buf.readUInt32LE(o + 4);
  const d = buf.subarray(o + 8), n = Math.floor(d.length / 3), x = new Float32Array(n);
  for (let i = 0; i < n; i++) x[i] = d.readIntLE(3 * i, 3) / 8388608;
  return x;
};
const writeWav = (file, y) => {
  const b = Buffer.alloc(44 + y.length * 3);
  b.write('RIFF', 0); b.writeUInt32LE(36 + y.length * 3, 4); b.write('WAVEfmt ', 8);
  b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(2, 22); b.writeUInt32LE(SR, 24);
  b.writeUInt32LE(SR * 6, 28); b.writeUInt16LE(6, 32); b.writeUInt16LE(24, 34);
  b.write('data', 36); b.writeUInt32LE(y.length * 3, 40);
  for (let i = 0; i < y.length; i++) b.writeIntLE(Math.max(-8388608, Math.min(8388607, Math.round(y[i] * 8388607))), 44 + 3 * i, 3);
  fs.writeFileSync(file, b);
};

// integrated loudness + true peak
export const measure = (file) => {
  const s = run(['-i', file, '-vn', '-af', 'loudnorm=I=-14:TP=-1:LRA=11:print_format=json', '-f', 'null', '-']).stderr;
  return JSON.parse(s.slice(s.lastIndexOf('{'), s.lastIndexOf('}') + 1));
};

const TAPS = 8;
const PHASES = [0.25, 0.5, 0.75].map((f) => Array.from({length: 2 * TAPS}, (_, k) => {
  const d = k - (TAPS - 1) - f; // distance from the in-between point
  const sinc = Math.sin(Math.PI * d) / (Math.PI * d);
  return sinc * (0.5 + 0.5 * Math.cos(Math.PI * d / (TAPS + 1)));
}));

// soft limiter: 10 ms lookahead/attack, ~120 ms release, sample ceiling in dBFS
const limit = (x, gainDb, ceilDb) => {
  const n = x.length / 2, g0 = Math.pow(10, gainDb / 20), ceil = Math.pow(10, ceilDb / 20), H = Math.round(0.01 * SR);
  // true-peak detection: each sample plus 3 points between it and the next (4x oversampled, windowed sinc)
  const need = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    let p = Math.max(Math.abs(x[2 * i]), Math.abs(x[2 * i + 1]));
    if (i >= TAPS && i < n - TAPS) {
      for (let ph = 0; ph < 3; ph++) {
        const h = PHASES[ph];
        for (let c = 0; c < 2; c++) {
          let v = 0;
          for (let k = 0; k < h.length; k++) v += h[k] * x[2 * (i - TAPS + 1 + k) + c];
          if (Math.abs(v) > p) p = Math.abs(v);
        }
      }
    }
    p *= g0;
    need[i] = p > ceil ? ceil / p : 1;
  }
  // sliding minimum over [i-H, i+H] (monotonic deque), then a box average of the same width
  const mn = new Float32Array(n), dq = new Int32Array(n + 1);
  let h = 0, t = 0;
  for (let j = 0; j < n + H; j++) {
    if (j < n) { while (t > h && need[dq[t - 1]] >= need[j]) t--; dq[t++] = j; }
    const i = j - H;
    if (i >= 0) { while (dq[h] < i - H) h++; mn[i] = need[dq[h]]; }
  }
  const sm = new Float32Array(n);
  let acc = 0;
  for (let i = 0; i < n + H; i++) {
    if (i < n) acc += mn[i];
    if (i - 2 * H - 1 >= 0) acc -= mn[i - 2 * H - 1];
    const c = i - H;
    if (c >= 0) sm[c] = acc / (Math.min(n - 1, c + H) - Math.max(0, c - H) + 1);
  }
  const rel = 1 - Math.exp(-1 / (0.12 * SR));
  const y = new Float32Array(x.length);
  let g = 1;
  for (let i = 0; i < n; i++) {
    g = Math.min(sm[i], g + (1 - g) * rel);
    y[2 * i] = x[2 * i] * g0 * g; y[2 * i + 1] = x[2 * i + 1] * g0 * g;
  }
  return y;
};

// is the picture full range (yuvj420p / pc)? Squeezing a picture that is already limited range makes it pale (2026-12-24)
const fullRange = (f) => /Video:.*(yuvj|\(pc)/.test(spawnSync('npx', ['remotion', 'ffmpeg', '-hide_banner', '-i', f], {cwd: HERE, encoding: 'utf8'}).stderr);

export const finalize = (input, output, audio = input) => {
  const x = readWav(run(['-i', audio, '-vn', '-af', `volume=${PRE}`, '-ar', String(SR), '-ac', '2', '-c:a', 'pcm_s24le', '-f', 'wav', '-'], 'buffer').stdout);
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'finalize-')), tmp = path.join(dir, 'a.wav'), aac = path.join(dir, 'a.mp4');
  let gain = TARGET_I - Number(measure(audio).input_i) - 20 * Math.log10(PRE), ceil = MAX_TP - 0.6;
  let prev = null;
  for (let k = 0; k < 8; k++) {
    writeWav(tmp, limit(x, gain, ceil));
    // measure what actually ships: AAC adds its own overshoot on top of the limited peaks
    run(['-y', '-i', tmp, ...AAC, aac]);
    const m = measure(aac);
    const dI = TARGET_I - Number(m.input_i), over = Number(m.input_tp) - (MAX_TP - 0.2);
    if (process.env.FINALIZE_DEBUG) console.error({k, gain: gain.toFixed(2), ceil: ceil.toFixed(2), I: m.input_i, TP: m.input_tp});
    if (Math.abs(dI) <= 0.2 && over <= 0) break;
    // limiting eats part of every gain step, so step by the measured slope (secant), clamped to stay sane
    const slope = prev && gain !== prev.gain ? Math.min(1, Math.max(0.25, (Number(m.input_i) - prev.I) / (gain - prev.gain))) : 1;
    prev = {gain, I: Number(m.input_i)};
    gain += dI / slope;
    if (over > 0) ceil -= over;
  }
  run(['-y', '-i', input, '-i', aac, '-map', '0:v:0', '-map', '1:a:0',
    // Remotion writes full-range BT.601; convert to limited-range BT.709 so colors stay true on every platform
    '-vf', `scale=in_color_matrix=bt601:out_color_matrix=bt709:in_range=${fullRange(input) ? 'pc' : 'tv'}:out_range=tv,format=yuv420p`,
    '-c:v', 'libx264', '-profile:v', 'high', '-level:v', '4.2', '-preset', 'slow', '-pix_fmt', 'yuv420p',
    '-x264-params', 'colorprim=bt709:transfer=bt709:colormatrix=bt709:range=tv', // tags in the stream itself
    '-b:v', '12M', '-maxrate', '20M', '-bufsize', '24M',
    '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv',
    '-c:a', 'copy',
    '-movflags', '+faststart', '-shortest', output]);
  fs.rmSync(dir, {recursive: true, force: true});
  const after = measure(output);
  const res = {lufs: Number(after.input_i), truePeak: Number(after.input_tp)};
  if (res.truePeak > MAX_TP || Math.abs(res.lufs - TARGET_I) > 0.5) console.warn('finalize: loudness off target', res);
  return res;
};

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const [, , i, o, a] = process.argv;
  if (!i || !o) { console.error('usage: node finalize.mjs <in.mp4> <out.mp4> [audio.wav]'); process.exit(1); }
  console.log(finalize(path.resolve(i), path.resolve(o), a ? path.resolve(a) : undefined));
}
