// Weekly idea reels on GitHub (2026-12-15) (Kokoro voice), one command: sound, voice, picture, then ONE master (voice + sound effects, no music).
//   node render.mjs episodes/<episode>.json "<out>.mp4"
// The episode's "comp" picks the composition (Beats or ReadItAgain).
// Env: VOICE (af_heart | af_bella | am_puck | am_michael; make.py picks it from voice_log.md), PYTHON (numpy + soundfile),
//      VOICE_PYTHON (Kokoro Python), SKIP_VOICE=1 to reuse public/run voice, DEBUG_SAFE=1 to draw the safe box.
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
// GitHub: the same Remotion packages as the Market Watch reel (reel/node_modules); linked here if missing
if (!fs.existsSync(path.join(ROOT, 'node_modules')) && fs.existsSync(path.join(ROOT, '..', '..', 'reel', 'node_modules')))
  fs.symlinkSync(path.join('..', '..', 'reel', 'node_modules'), path.join(ROOT, 'node_modules'));
execFileSync(PY, [path.join(ROOT, 'make_audio.py'), '60'], {cwd: ROOT, stdio: 'inherit'});
const ep = JSON.parse(fs.readFileSync(episode, 'utf8'));
const TEXT_ONLY = process.env.TEXT_ONLY === '1';  // voice is optional: names not heard right -> text-only reel
if (!TEXT_ONLY && process.env.SKIP_VOICE !== '1') {
  if (!process.env.VOICE) throw new Error('set VOICE (make.py picks it from voice_log.md)');
  execFileSync(VPY, [path.join(ROOT, 'make_voice.py'), episode, process.env.VOICE], {cwd: ROOT, stdio: 'inherit'});
}
const work = path.join(ROOT, 'out');
fs.mkdirSync(path.dirname(out), {recursive: true});
const voice = TEXT_ONLY ? [] : JSON.parse(fs.readFileSync(path.join(ROOT, 'public', 'run', 'voice.json'), 'utf8'));
if (TEXT_ONLY) fs.writeFileSync(path.join(ROOT, 'public', 'run', 'voice.json'), '[]');
const props = {...ep, room: 'run/room.wav', voice, debugSafe: process.env.DEBUG_SAFE === '1'};
const propsFile = path.join(work, 'props.json');
fs.writeFileSync(propsFile, JSON.stringify(props));
// 3D cards + upscaled pictures (owner, 2026-12-17); sound is not touched. If it fails the cards stay flat.
if (process.env.NO_3D !== '1') {
  try { execFileSync(PY, [path.join(ROOT, '../card3d.py'), 'prep', propsFile, path.join(ROOT, 'public')], {stdio: 'inherit', timeout: 50 * 60 * 1000}); }
  catch (e) { console.error('3D cards skipped:', e.message); }
}
const raw = path.join(work, 'raw.mp4');
execFileSync('npx', ['remotion', 'render', 'src/index.ts', ep.comp || 'Beats', raw, `--props=${propsFile}`, '--crf=14', '--audio-bitrate=320k', '--log=error'],
  {cwd: ROOT, stdio: 'inherit'});
const r = finalize(raw, out);
console.log(`${path.basename(out)}: ${r.lufs} LUFS, true peak ${r.truePeak} dBTP`);
