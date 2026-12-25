// node render.mjs part <props.json> <out.mp4> <first> <last>   one piece of the picture (no sound)
// node render.mjs join <list.txt|raw.mp4> <mix.wav> <out.mp4>  pieces + sound -> one master (finalize.mjs keeps the card colours right)
import {execFileSync} from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path'; import {fileURLToPath} from 'node:url';
const ROOT = path.dirname(fileURLToPath(import.meta.url)), [, , cmd, a, b, c, d] = process.argv, nm = path.join(ROOT, 'node_modules');
if (!fs.existsSync(nm)) fs.symlinkSync(path.join('..', '..', 'reel', 'node_modules'), nm);   // GitHub: the same Remotion packages as the Market Watch reel
if (cmd === 'part') {
  execFileSync('npx', ['remotion', 'render', 'src/index.ts', 'Duel', path.resolve(b), `--props=${path.resolve(a)}`, `--frames=${c}-${d}`, '--muted', '--crf=13', '--concurrency=100%', '--timeout=90000', '--log=error'], {cwd: ROOT, stdio: 'inherit'});
} else {
  const {finalize} = await import('./finalize.mjs');
  let raw = path.resolve(a);
  if (raw.endsWith('.txt')) { raw = path.join(ROOT, 'out', 'raw.mp4'); execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', path.resolve(a), '-c', 'copy', raw], {stdio: 'inherit'}); }
  const r = finalize(raw, path.resolve(c), path.resolve(b));
  console.log(`${path.basename(c)}: ${r.lufs} LUFS, true peak ${r.truePeak} dBTP`);
}
