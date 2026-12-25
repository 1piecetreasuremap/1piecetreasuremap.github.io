// node render.mjs out/episode.json out/mix.wav "<out>.mp4" : picture from Remotion, sound from mix.wav, one master (weekly/ideas/finalize.mjs)
import {execFileSync} from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path'; import {fileURLToPath} from 'node:url';
const ROOT = path.dirname(fileURLToPath(import.meta.url)), [, , ep, wav, out] = process.argv, nm = path.join(ROOT, 'node_modules');
// GitHub: the same Remotion packages as the Market Watch reel; finalize.mjs lives next door and needs them too
for (const d of [ROOT, path.join(ROOT, '..', 'ideas')]) if (!fs.existsSync(path.join(d, 'node_modules'))) fs.symlinkSync(path.join('..', '..', 'reel', 'node_modules'), path.join(d, 'node_modules'));
const {finalize} = await import('../ideas/finalize.mjs');
const raw = path.join(ROOT, 'out', 'raw.mp4');
execFileSync('npx', ['remotion', 'render', 'src/index.ts', 'Quiz', raw, `--props=${path.resolve(ep)}`, '--muted', '--crf=13', '--timeout=90000', '--log=error'], {cwd: ROOT, stdio: 'inherit'});
const r = finalize(raw, path.resolve(out), path.resolve(wav));
console.log(`${path.basename(out)}: ${r.lufs} LUFS, true peak ${r.truePeak} dBTP`);
