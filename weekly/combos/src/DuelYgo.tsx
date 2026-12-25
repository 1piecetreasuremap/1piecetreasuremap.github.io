// APPROVED LOOK (owner, 2026-12-24), Yu-Gi-Oh!. Same picture as the first video; only the words, cards and colours of each section come from the week's script now. Never change the look without asking.
import React from 'react';
import {AbsoluteFill, Easing, Img, staticFile, useCurrentFrame} from 'remotion';
import {BODY, FONT, HYPE, ease} from './kit';
const AR = 813 / 1185, GOLD = '#ffd23f', RED = '#ff3b3b';
const COL: Record<string, string> = {summon: '#ffd23f', synchro: '#7dffb0', link: '#4aa8ff', xyz: '#ffb02e', fusion: '#b07bff', ritual: '#4aa8ff', place: '#ff5fc4', pend: '#46e0c0', banish: '#b07bff', search: '#ffffff'};
const NOEND = /^(D|Mr|Ms|Dr|No|St|vs)\.$/i; const EXTRA = ['synchro', 'link', 'xyz', 'fusion'];
const isBack = (c: string) => /^[BD]\d/.test(c);
const src = (c: string, big = false) => staticFile(isBack(c) ? 'cards/s/back.jpg' : `cards/${big ? '' : 's/'}${c}.jpg`);
const VIVID = 'saturate(1.12) contrast(1.04)';
const outline = (px: number): React.CSSProperties => ({WebkitTextStroke: `${px}px #000`, paintOrder: 'stroke fill'});

// big card: slow 3D sway, enters by turning over from its real back; full-size picture so the text stays readable
const Big: React.FC<{c: string; h: number; f: number; at: number; color: string; flip?: boolean; amp?: number}> = ({c, h, f, at, color, flip = true, amp = 7}) => {
  const d = f - at, turn = flip ? ease(d, 0, 13, 180, 0, Easing.out(Easing.cubic)) : 0;
  const a = (f / 110) * Math.PI * 2, ry = amp * Math.sin(a) + turn, back = Math.cos((ry * Math.PI) / 180) < 0;
  return (
    <div style={{perspective: h * 2.4, width: h * AR, height: h}}>
      <div style={{width: h * AR, height: h, transform: `rotateY(${back ? ry - 180 : ry}deg) rotateX(${2 * Math.sin(a + 1.2)}deg) scale(${flip ? ease(d, 0, 13, 0.86, 1) : 1})`,
        borderRadius: h * 0.022, overflow: 'hidden', boxShadow: `0 ${h * 0.04}px ${h * 0.08}px rgba(0,0,0,.8), 0 0 ${h * 0.09}px ${color}88`}}>
        <Img src={back ? staticFile('cards/back.jpg') : src(c, true)} style={{display: 'block', width: '100%', height: '100%', filter: VIVID}} />
      </div>
    </div>
  );
};

const Bg: React.FC<{c: string; color: string; W: number; H: number; f: number}> = ({c, color, W, H, f}) => (
  <AbsoluteFill style={{background: '#05080e', overflow: 'hidden'}}>
    <Img src={staticFile(`bg/${c}.jpg`)} style={{position: 'absolute', left: -80, top: -80, width: W + 160, height: H + 160, objectFit: 'cover', opacity: 1, transform: `scale(${1.08 + 0.03 * Math.sin(f / 90)})`}} />
    <AbsoluteFill style={{background: `radial-gradient(circle at 50% 45%, ${color}33 0%, transparent 62%), linear-gradient(180deg, rgba(5,8,14,.35), rgba(5,8,14,.12) 40%, rgba(5,8,14,.72))`}} />
    <AbsoluteFill style={{opacity: .12, background: 'radial-gradient(circle, #fff 1.3px, transparent 1.7px) 0 0/16px 16px', WebkitMaskImage: 'linear-gradient(115deg,#000,transparent 35%,transparent 65%,#000)'}} />
  </AbsoluteFill>
);

const Label: React.FC<{t: string; f: number; at: number; color: string; size: number; w: number; warn?: boolean; align?: any}> = ({t, f, at, color, size, w, warn, align = 'center'}) => {
  if (!t) return null;
  const s = Math.min(size, (w - 50) / (Math.max(...split(t, size, w).map((x) => x.length)) * 0.5));
  return (
    <div style={{width: w, display: 'flex', flexDirection: 'column', alignItems: align === 'left' ? 'flex-start' : 'center', gap: 8, transform: `scale(${ease(f, at + 5, at + 13, .7, 1, Easing.out(Easing.back(1.8)))})`, transformOrigin: align === 'left' ? 'left center' : 'center', opacity: ease(f, at + 5, at + 9, 0, 1)}}>
      {split(t, size, w).map((x, i) => (
        <div key={i} style={{fontFamily: FONT, fontSize: s, lineHeight: 1.1, letterSpacing: 1, whiteSpace: 'nowrap', color: warn ? '#fff' : '#000', background: warn ? RED : color, border: '4px solid #000', borderRadius: 10, padding: '8px 18px 4px', boxShadow: '5px 5px 0 #000'}}>{x}</div>
      ))}
    </div>
  );
};
const split = (t: string, size: number, w: number) => {   // fewest lines, evenly filled (no lonely last word)
  const max = Math.max(8, Math.floor((w - 50) / (size * 0.5)));
  const wrap = (m: number) => { const out: string[] = []; let cur = ''; for (const x of t.split(' ')) { if (cur && (cur + ' ' + x).length > m) { out.push(cur); cur = x; } else cur = cur ? cur + ' ' + x : x; } return [...out, cur]; };
  const n = wrap(max).length; let m = max; while (m > 6 && wrap(m - 1).length === n && Math.max(...wrap(m - 1).map((x) => x.length)) <= max) m--;
  return wrap(m);
};

const Captions: React.FC<{l: any; f: number; max: number; size: number; style: React.CSSProperties}> = ({l, f, max, size, style}) => {
  // sentence by sentence, each split into even parts that prefer to end on a comma (never one lonely word)
  const groups: any[][] = [], len = (x: any[]) => x.reduce((q, w) => q + w[0].length + 1, 0); let sen: any[] = [];
  const cut = (x: any[]) => {
    const n = Math.ceil(len(x) / max); if (n < 2) { groups.push(x); return; }
    const want = len(x) / n; let best = 1, bs = 1e9;
    for (let k = 1; k < x.length; k++) { const c = Math.abs(len(x.slice(0, k)) - want) - (/[,.]$/.test(x[k - 1][0]) ? 11 : 0) + (/^(a|an|the|to|of|in|on|and|your|his|her|S:P)$/i.test(x[k - 1][0]) ? 7 : 0) + (len(x.slice(0, k)) > max ? 99 : 0); if (c < bs) { bs = c; best = k; } }
    groups.push(x.slice(0, best)); cut(x.slice(best));
  };
  for (const w of l.words) { sen.push(w); if (/\.$/.test(w[0]) && !NOEND.test(w[0])) { cut(sen); sen = []; } } if (sen.length) cut(sen);
  let gi = 0; groups.forEach((g, i) => { if (f >= g[0][1] - 2) gi = i; });
  const g = groups[gi];
  return (
    <div style={{position: 'absolute', textAlign: 'center', fontFamily: FONT, fontSize: size, lineHeight: 1.18, letterSpacing: 1, textWrap: 'balance' as any, ...style}}>
      {g.map((w, i) => {
        const nx = g[i + 1] ? g[i + 1][1] : 1e9, on = f >= w[1] - 1 && f < nx - 1 && f < l.e + 4, done = f >= nx - 1;
        return <span key={i} style={{display: 'inline-block', margin: `0 ${size * .14}px`, color: on ? HYPE : done || f >= w[1] ? '#fff' : 'rgba(255,255,255,.62)', ...outline(size * .12), textShadow: '0 4px 0 #000'}}>{w[0].toUpperCase()}</span>;
      })}
    </div>
  );
};

const Field: React.FC<{p: any; f: number; color: string; dim?: number}> = ({p, f, color}) => {
  const {G, Z, cards, fx} = p, h = G.h, w = h * AR, long = p.e === 'long';
  const cnt = (z: string) => Object.values(cards as Record<string, any[]>).filter((k) => { const a = k.filter((q) => q.f <= f); return a.length && a[a.length - 1].z === z; }).length;
  const zone = (k: string, label = '') => {
    const [x, y] = Z[k], c = k === 'm3';
    return <div key={k} style={{position: 'absolute', left: x - w / 2 - 6, top: y - h / 2 - 3, width: w + 12, height: h + 6, borderRadius: 8, border: `${c ? 3 : 2}px solid ${c ? GOLD : 'rgba(255,255,255,.30)'}`, background: c ? 'rgba(255,210,63,.13)' : 'rgba(5,8,14,.5)', boxShadow: c ? `0 0 18px ${GOLD}66` : 'none',
      display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center', fontFamily: FONT, fontSize: long ? 20 : 17, color: c ? GOLD : 'rgba(255,255,255,.5)'}}>{label}</div>;
  };
  const items = Object.entries(cards as Record<string, any[]>).map(([c, ks]) => {
    const past = ks.filter((k) => k.f <= f); if (!past.length) return null;
    const k = past[past.length - 1], b = past[past.length - 2], d = f - k.f, slide = k.how === 'slide';
    const from = b && b.z !== 'off' ? b : {x: EXTRA.includes(k.how) ? Z.extra[0] : Z.deck[0], y: EXTRA.includes(k.how) ? Z.extra[1] : Z.deck[1], z: 'deck'};
    const D = slide ? 9 : 13, t = ease(d, 0, D, 0, 1, Easing.inOut(Easing.cubic)), lift = slide || !k.how ? 0 : Math.sin(Math.PI * Math.min(1, d / (D + 3)));
    const x = from.x + (k.x - from.x) * t, y = from.y + (k.y - from.y) * t - lift * h * .35;
    if (k.z === 'off' && t > .98) return null;
    const turn = from.z === 'deck' && !isBack(c) ? ease(d, 2, D, 180, 0) : 0, back = turn > 90;
    const land = COL[k.how] && !['search', 'banish'].includes(k.how) ? d - D + 2 : -1;
    const gl = fx.filter((g: any) => g.k === 'glow' && g.c === c && f >= g.f && f < g.f + 34).pop(), gq = gl ? Math.sin(Math.PI * (f - gl.f) / 34) : 0;
    const pile = ['gy', 'ban', 'extra', 'mat'].includes(k.z), oy = k.z === 'mat' ? 10 : 0;
    const ch = fx.filter((g: any) => g.k === 'chain' && f >= g.f).slice(-2), last = ch[ch.length - 1];
    const link = last && last.n ? fx.filter((g: any) => g.k === 'chain' && g.n && f >= g.f && g.c === c).pop() : null;
    return (
      <div key={c} style={{position: 'absolute', left: x - w / 2 + (k.z === 'mat' ? 10 : 0), top: y - h / 2 + oy, width: w, height: h, zIndex: d < D + 3 && !slide ? 900 + k.o : k.z === 'mat' ? 1 : 10 + k.o,
        transform: `scale(${(1 + lift * .45 + gq * .16)}) scaleX(${Math.max(.04, Math.abs(Math.cos(turn * Math.PI / 180)))})`}}>
        <Img src={back ? staticFile('cards/s/back.jpg') : src(c)} style={{width: w, height: h, borderRadius: h * .025, display: 'block', filter: k.z === 'gy' || k.z === 'ban' ? 'saturate(.7) brightness(.72)' : VIVID,
          boxShadow: gq > .02 ? `0 0 0 ${3 + 2 * gq}px ${GOLD}, 0 0 ${34 * gq}px ${GOLD}` : `0 0 0 ${pile ? 1 : 2}px #000, 0 6px 14px rgba(0,0,0,.7)`}} />
        {land >= 0 && land < 16 && <div style={{position: 'absolute', left: w / 2 - h, top: -h / 2, width: h * 2, height: h * 2, borderRadius: '50%', border: `${10 - land * .6}px solid ${COL[k.how]}`, transform: `scale(${.35 + land * .05})`, opacity: 1 - land / 16, boxShadow: `0 0 30px ${COL[k.how]}`}} />}
        {link && <div style={{position: 'absolute', left: w / 2 - 42, top: h / 2 - 42, width: 84, height: 84, borderRadius: '50%', background: '#0b0f17', border: `6px solid ${GOLD}`, color: GOLD, fontFamily: FONT, fontSize: 50, lineHeight: '76px', textAlign: 'center', boxShadow: `0 0 26px ${GOLD}`, transform: `scale(${ease(f, link.f, link.f + 8, 1.9, 1, Easing.out(Easing.back(2)))})`}}>{link.n}</div>}
      </div>
    );
  });
  const lab = (k: string, t: string) => <div key={'l' + k} style={{position: 'absolute', left: Z[k][0] - 90, width: 180, top: Z[k][1] + h / 2 - 25, zIndex: 890, textAlign: 'center', fontFamily: FONT, fontSize: long ? 21 : 18, color: '#fff', ...outline(5)}}>{t}</div>;
  return (
    <>
      <div style={{position: 'absolute', left: G.x0 - (long ? 6 : 52), top: G.rows[0] - h / 2 - 16, width: G.dx * 7 + (long ? 12 : -10), height: G.rows[2] - G.rows[0] + h + 32, borderRadius: 20, border: `2px solid ${color}77`, background: 'linear-gradient(180deg, rgba(8,12,24,.72), rgba(8,12,24,.5))', boxShadow: `0 0 50px ${color}33, inset 0 0 60px ${color}1c`}} />
      {[...(Object.values(cards as Record<string, any[]>).some((k) => k.some((q) => q.z === 'field')) ? ['field'] : []), 'ex', 'ex2', 'm1', 'm2', 'm3', 'm4', 'm5', 's1', 's2', 's3', 's4', 's5', 'gy', 'ban'].map((k) => zone(k, k === 'm3' ? 'CENTER' : k.startsWith('ex') ? 'EXTRA' : k === 'field' ? 'FIELD' : ''))}
      {['deck', 'extra'].map((k) => <Img key={k} src={staticFile('cards/s/back.jpg')} style={{position: 'absolute', left: Z[k][0] - w / 2, top: Z[k][1] - h / 2, width: w, height: h, borderRadius: 4, boxShadow: '3px 3px 0 #2b1a10, 6px 6px 0 #1a0f08, 0 8px 18px #000'}} />)}
      {items}
      {lab('deck', 'DECK')}{lab('extra', 'EXTRA DECK')}{cnt('gy') > 0 && lab('gy', `GRAVEYARD ${cnt('gy')}`)}{cnt('ban') > 0 && lab('ban', `BANISHED ${cnt('ban')}`)}
      {!cnt('gy') && lab('gy', 'GRAVEYARD')}{!cnt('ban') && lab('ban', 'BANISHED')}
      {fx.filter((g: any) => g.k === 'zone' && f >= g.f && f < g.f + 50).map((g: any, i: number) => <div key={i} style={{position: 'absolute', left: g.x - w / 2 - 8, top: g.y - h / 2 - 6, width: w + 16, height: h + 12, borderRadius: 10, zIndex: 880, border: `6px solid ${GOLD}`, boxShadow: `0 0 30px ${GOLD}, inset 0 0 24px ${GOLD}88`, opacity: Math.abs(Math.cos((f - g.f) / 8)) * .7 + .3}} />)}
    </>
  );
};

export const Duel: React.FC<any> = (p) => {
  const f = useCurrentFrame(), {W, H, lines} = p, long = p.e === 'long';
  let i = 0; lines.forEach((l: any, k: number) => { if (f >= l.f - 3) i = k; });
  const l = lines[i], color = p.col[l.s];
  // when did this spotlight / view / section begin (so nothing restarts when two lines share it)
  let a = i; while (a > 0 && lines[a - 1].spot === l.spot && lines[a - 1].view === l.view) a--;
  let v = i; while (v > 0 && lines[v - 1].view === l.view) v--;
  let s = i; while (s > 0 && lines[s - 1].s === l.s) s--;
  let lb = i; while (lb > a && lines[lb - 1].label === l.label) lb--;
  const at = i === 0 && a === 0 ? -20 : Math.max(0, lines[a].f - 3), vat = v === 0 ? -20 : lines[v].f - 3, sat = s === 0 ? -20 : lines[s].f - 3, lat = lb === 0 ? -20 : lines[lb].f - 3;
  const warn = p.fx.some((g: any) => g.k === 'warn' && g.f >= l.f && g.f <= l.n) || l.warn;
  const boom = p.fx.filter((g: any) => g.k === 'boom' && f >= g.f && f < g.f + 16).pop(), shake = boom ? (1 - (f - boom.f) / 16) * 16 : 0;
  const bg = l.spot || p.bg[l.s] || p.bg.main;
  const [step, title] = p.sections[l.s];
  const vin = ease(f, vat, vat + 9, 0, 1);
  const names = (x: string) => x.split(',');
  let body: React.ReactNode = null;
  const ends: string[] = p.end;
  if (l.view === 'duel') {
    body = <>
      <Field p={p} f={f} color={color} />
      {l.spot && (long
        ? <><div style={{position: 'absolute', left: 1326, top: 108}}><Big c={l.spot} h={720} f={f} at={at} color={color} /></div>
          <div style={{position: 'absolute', left: 1270, top: 842}}><Label t={l.label} f={f} at={lat} color={color} size={42} w={606} warn={warn} /></div></>
        : <><div style={{position: 'absolute', left: 90, top: 362}}><Big c={l.spot} h={515} f={f} at={at} color={color} /></div>
          <div style={{position: 'absolute', left: 470, top: 400}}><Label t={l.label} f={f} at={lat} color={color} size={62} w={420} warn={warn} align="left" /></div></>)}
    </>;
  } else if (l.view === 'board') {
    const spot = l.spot, big = !spot, hh = long ? (big ? 385 : 372) : 372, cw = hh * AR, gx = long ? (big ? 60 : 26) : 16, gy = long ? 22 : 20;
    const nc = ends.length > 4 ? 3 : 2, gw = cw * nc + gx * (nc - 1), x0 = long ? (big ? (W - gw) / 2 : 270) : 490 - Math.min(gw, 1040) / 2, y0 = long ? 96 : 440;
    body = <>
      {ends.map((c, k) => {
        const q = i === 0 ? ease(f, k * 3 - 6, k * 3 + 5, .35, 1, Easing.out(Easing.back(1.4))) : vin, on = spot === c;
        return <div key={c} style={{position: 'absolute', left: x0 + (k % nc) * (cw + gx), top: y0 + Math.floor(k / nc) * (hh + gy), transform: `scale(${q * (on ? 1.03 : 1)}) translateY(${Math.sin((f + k * 14) / 26) * 4}px)`, zIndex: on ? 5 : 1}}>
          <div style={{borderRadius: 8, boxShadow: on ? `0 0 0 6px ${GOLD}, 0 0 50px ${GOLD}` : `0 14px 30px rgba(0,0,0,.8), 0 0 40px ${color}55`, overflow: 'hidden', width: cw, height: hh}}>
            <Img src={src(c, true)} style={{width: cw, height: hh, display: 'block', filter: spot && !on ? 'brightness(.42) saturate(.8)' : VIVID}} /></div></div>;
      })}
      {spot && long && <><div style={{position: 'absolute', left: 1326, top: 96}}><Big c={spot} h={740} f={f} at={at} color={color} /></div>
        <div style={{position: 'absolute', left: 1270, top: 852}}><Label t={l.label} f={f} at={lat} color={color} size={42} w={606} /></div></>}
    </>;
  } else if (l.view === 'solo') {
    const h = long ? 790 : 815;
    body = <><div style={{position: 'absolute', left: long ? 470 : 490 - h * AR / 2, top: long ? 90 : 366}}><Big c={l.spot} h={h} f={f} at={at} color={color} /></div>
      <div style={{position: 'absolute', left: long ? 1060 : 90, top: long ? 400 : 1212, zIndex: 9}}><Label t={l.label} f={f} at={lat} color={color} size={long ? 76 : 58} w={long ? 700 : 800} warn={warn} align={long ? 'left' : 'center'} /></div></>;
  } else if (l.view === 'results') {
    const R = p.results.rows, big2 = p.results.title as string[];
    const L2 = (r: any) => { for (const x of lines) if (x.view === 'results') { const w = x.words.find((q: any) => q[0].startsWith(r[0])); if (w) return w[1]; } return vat + 12; };
    body = <>
      <div style={{position: 'absolute', left: 130, top: 130}}><Big c={p.results.cards[0]} h={720} f={f} at={vat} color={color} /></div>
      <div style={{position: 'absolute', left: 520, top: 130, zIndex: 2}}><Big c={p.results.cards[1]} h={720} f={f + 40} at={vat + 5} color={color} flip={false} /></div>
      <div style={{position: 'absolute', left: 1090, top: 170, fontFamily: FONT, fontSize: Math.min(104, 1330 / Math.max(...big2.map((x) => x.length))), lineHeight: 1.05, color: '#fff', ...outline(12), textShadow: `6px 6px 0 ${color}`}}>{big2.map((x) => <div key={x}>{x}</div>)}</div>
      {R.map((r: any, k: number) => { const t0 = L2(r); return (
        <div key={k} style={{position: 'absolute', left: 1090, top: 440 + k * 215, width: 700, background: 'rgba(5,8,14,.86)', border: `4px solid ${k ? '#fff' : GOLD}`, borderRadius: 16, padding: '18px 28px 12px', transform: `translateX(${ease(f, t0 - 4, t0 + 8, 900, 0)}px)`}}>
          <div style={{fontFamily: FONT, fontSize: 40, color: '#fff'}}>{r[1]}</div><div style={{display: 'flex', alignItems: 'baseline', gap: 24}}><span style={{fontFamily: FONT, fontSize: 84, lineHeight: 1.1, color: GOLD}}>{r[2]}</span><span style={{fontFamily: FONT, fontSize: 34, color: 'rgba(255,255,255,.8)'}}>{r[3]}</span></div></div>); })}
    </>;
  } else if (l.view.startsWith('fan:') || l.view.startsWith('recap:')) {
    const g = l.view.split(':')[1].split('|').map(names), rec = l.view.startsWith('recap'), n = g.flat().length;
    const hh = n > 5 ? 400 : n === 5 ? 500 : rec ? 560 : n === 4 ? 600 : 690, cw = hh * AR, gap = n > 3 ? 18 : 60, mid = g.length > 1 ? 70 : 0, tw = n * cw + (n - 1) * gap + mid; let k = -1;
    const RC = p.recap || {}, T = rec ? g.flat().map((c: string) => RC[c][0]) : [];
    const keyw = rec ? g.flat().map((c: string) => RC[c][1]) : [];
    const hl = g.length > 1 && l.hl !== undefined ? l.hl : -1;
    body = <>{g.map((cs: string[], gi: number) => cs.map((c, ci) => { k++; const x = (W - tw) / 2 + k * (cw + gap) + gi * mid, t0 = rec ? l.words.find((w: any) => w[0].startsWith(keyw[k]))[1] - 3 : vat + k * 4;
      const off = hl >= 0 && hl !== gi;
      return <div key={c} style={{position: 'absolute', left: x, top: (rec ? 190 : n > 5 ? 270 : n === 5 ? 190 : 140), opacity: rec ? 1 : ease(f, t0, t0 + 5, 0, 1), transform: `translateY(${rec ? ease(f, t0, t0 + 9, 26, 0, Easing.out(Easing.back(2))) : ease(f, t0, t0 + 11, 120, 0, Easing.out(Easing.back(1.3)))}px)`, filter: off || (rec && f < t0) ? 'brightness(.32) saturate(.7)' : undefined}}>
        <Big c={c} h={hh} f={f + k * 13} at={t0} color={gi ? '#b07bff' : color} flip={false} amp={6} />
        {rec && <div style={{textAlign: 'center', fontFamily: FONT, fontSize: 40, color: GOLD, marginTop: 20, ...outline(7)}}>{k + 1}. {T[k]}</div>}
        {!rec && g.length > 1 && l.heads && ci === 1 && <div style={{position: 'absolute', left: -200, width: cw + 400, top: -92, textAlign: 'center', fontFamily: FONT, fontSize: 60, color: gi ? '#c9a4ff' : '#7cc0ff', ...outline(9)}}>{(l.heads || [])[gi]}</div>}
      </div>; }))}</>;
  }
  return (
    <AbsoluteFill style={{background: '#05080e'}}>
      <Bg c={bg} color={color} W={W} H={H} f={f} />
      <AbsoluteFill style={{transform: `translate(${Math.sin(f * 2.7) * shake}px,${Math.cos(f * 3.1) * shake}px)`, opacity: Math.max(.25, vin)}}>{body}</AbsoluteFill>
      {/* section title */}
      <div style={{position: 'absolute', left: long ? 60 : 90, top: long ? 28 : 296, display: 'flex', gap: 14, alignItems: 'center', zIndex: 20, transform: `translateX(${ease(f, sat, sat + 10, -500, 0)}px)`}}>
        {step && <div style={{fontFamily: FONT, fontSize: 36, color: '#000', background: color, border: '3px solid #000', borderRadius: 9, padding: '6px 16px 2px'}}>{step.includes('-') ? 'STEPS' : 'STEP'} {step}</div>}
        <div style={{fontFamily: FONT, fontSize: long ? 38 : 42, letterSpacing: 1, color: '#fff', background: '#0b0f17', border: '3px solid #fff', padding: '6px 18px 2px', borderRadius: 9}}>{title}</div>
      </div>
      {long ? <Captions l={l} f={f} max={52} size={54} style={{left: 60, width: l.view === 'duel' || (l.view === 'board' && l.spot) ? 1180 : 1800, top: 906}} />
        : <Captions l={l} f={f} max={44} size={46} style={{left: 90, width: 800, top: 1334}} />}
      {boom && <AbsoluteFill style={{background: '#fff', opacity: (1 - (f - boom.f) / 16) * .85, zIndex: 50}} />}
    </AbsoluteFill>
  );
};
