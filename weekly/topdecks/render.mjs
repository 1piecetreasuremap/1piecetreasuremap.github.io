// Top Decks reel (Kokoro voice), one command: sound, voice, picture, then ONE master (voice + sound effects, no music).
//   node render.mjs episodes/<episode>.json "<out>.mp4"
// Env: VOICE (required: af_heart | af_bella | am_puck | am_michael, Kokoro), PYTHON (numpy + soundfile),
//      VOICE_PYTHON (a Python with kokoro, default python3),
//      SKIP_VOICE=1 to reuse public/run voice, DEBUG_SAFE=1 to draw the safe box.
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {finalize} from './finalize.mjs';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const episode = path.resolve(process.argv[2]);
const out = path.resolve(process.argv[3] || path.join(ROOT, 'out', 'reel.mp4'));
const PY = process.env.PYTHON || 'python3';
const VPY = process.env.VOICE_PYTHON || 'python3';
execFileSync(PY, [path.join(ROOT, 'make_audio.py'), '60'], {cwd: ROOT, stdio: 'inherit'});
const ep = JSON.parse(fs.readFileSync(episode, 'utf8'));
const TEXT_ONLY = process.env.TEXT_ONLY === '1';  // voice is optional: a reel whose names fail the check goes out text-only
if (!TEXT_ONLY && process.env.SKIP_VOICE !== '1') {
  if (!process.env.VOICE) throw new Error('set VOICE (make_week.py picks it from voice_log.md)');
  execFileSync(VPY, [path.join(ROOT, 'make_voice.py'), episode, process.env.VOICE], {cwd: ROOT, stdio: 'inherit'});
}
const work = path.join(ROOT, 'out');
fs.mkdirSync(path.dirname(out), {recursive: true});
const voice = TEXT_ONLY ? [] : JSON.parse(fs.readFileSync(path.join(ROOT, 'public', 'run', 'voice.json'), 'utf8'));
const props = {...ep, room: 'run/room.wav', voice, debugSafe: process.env.DEBUG_SAFE === '1'};
const propsFile = path.join(work, 'props.json');
fs.writeFileSync(propsFile, JSON.stringify(props));
// 3D cards + upscaled pictures (owner, 2026-12-17); sound is not touched. If it fails the cards stay flat.
if (process.env.NO_3D !== '1') {
  try { execFileSync(PY, [path.join(ROOT, '../card3d.py'), 'prep', propsFile, path.join(ROOT, 'public')], {stdio: 'inherit', timeout: 50 * 60 * 1000}); }
  catch (e) { console.error('3D cards skipped:', e.message); }
}
const raw = path.join(work, 'raw.mp4');
execFileSync('npx', ['remotion', 'render', 'src/index.ts', 'TopDecks', raw, `--props=${propsFile}`, '--crf=14', '--audio-bitrate=320k', '--log=error'],
  {cwd: ROOT, stdio: 'inherit'});
const r = finalize(raw, out);
console.log(`${path.basename(out)}: ${r.lufs} LUFS, true peak ${r.truePeak} dBTP`);
