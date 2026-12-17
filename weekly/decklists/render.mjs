// Deck List reel, one command: sound, picture, then ONE master (voice + sound effects, no music bed).
//
//   node render.mjs episodes/<episode>.json "<out>.mp4"
//
// Writes <out>.mp4. No music (user rule 2026-12-04): music is chosen in each app when posting.
// (Weekly GitHub build, 2026-12-14: Kokoro voice from the owner's 4 OK'd voices instead of Chatterbox.)
// Env: PYTHON (a Python with numpy + soundfile), VOICE_PYTHON (a Python with kokoro, default python3),
//      VOICE (af_heart | af_bella | am_puck | am_michael), TEXT_ONLY=1 for no voice (voice is optional),
//      SKIP_AUDIO=1 / SKIP_VOICE=1 to reuse public/run,
//      CHROME_MODE=chrome-for-testing on a Mac with the screen locked.
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {finalize} from './finalize.mjs';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const episode = path.resolve(process.argv[2] || path.join(ROOT, 'episodes', 'episode.json'));
const out = path.resolve(process.argv[3] || path.join(ROOT, 'out', 'reel.mp4'));
const PY = process.env.PYTHON || 'python3';
const chrome = process.env.CHROME_MODE ? [`--chrome-mode=${process.env.CHROME_MODE}`, '--bundle-cache=false'] : [];
const remotion = (args) => execFileSync('npx', ['remotion', 'render', 'src/index.ts', 'DeckList', ...args, '--log=error', ...chrome],
  {cwd: ROOT, stdio: 'inherit'});

const VPY = process.env.VOICE_PYTHON || 'python3';
if (process.env.SKIP_AUDIO !== '1') execFileSync(PY, [path.join(ROOT, 'make_audio.py'), '75'], {cwd: ROOT, stdio: 'inherit'});
const epJson = JSON.parse(fs.readFileSync(episode, 'utf8'));
if (process.env.TEXT_ONLY === '1') epJson.voice = [];
if (epJson.voice?.length && process.env.SKIP_VOICE !== '1') {
  if (!process.env.VOICE) throw new Error('set VOICE (run.py picks it from weekly/voice_log.md)');
  // exit code 3 = a name was not heard right: the caller renders text-only instead
  execFileSync(VPY, [path.join(ROOT, 'make_voice.py'), episode, process.env.VOICE], {cwd: ROOT, stdio: 'inherit'});
}

const work = path.join(ROOT, 'out');
fs.mkdirSync(work, {recursive: true});
fs.mkdirSync(path.dirname(out), {recursive: true});
const voiceFile = path.join(ROOT, 'public', 'run', 'voice.json');
const props = {...epJson, room: 'run/room.wav', voice: epJson.voice?.length ? JSON.parse(fs.readFileSync(voiceFile, 'utf8')) : []};
const propsFile = path.join(work, 'props.json');
fs.writeFileSync(propsFile, JSON.stringify(props));
// 3D cards + upscaled pictures (owner, 2026-12-17); sound is not touched. If it fails the cards stay flat.
if (process.env.NO_3D !== '1') {
  try { execFileSync(PY, [path.join(ROOT, '../card3d.py'), 'prep', propsFile, path.join(ROOT, 'public')], {stdio: 'inherit', timeout: 50 * 60 * 1000}); }
  catch (e) { console.error('3D cards skipped:', e.message); }
}

const raw = path.join(work, 'raw.mp4');
remotion([raw, `--props=${propsFile}`, '--crf=14', '--audio-bitrate=320k']);
const r = finalize(raw, out);
console.log(`${path.basename(out)}: ${r.lufs} LUFS, true peak ${r.truePeak} dBTP`);
