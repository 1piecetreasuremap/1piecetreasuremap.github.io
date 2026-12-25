// One quiz template for both games: dark night sky + engraved gold dial (like the approved schedule picture), only the accent colour changes.
import React from 'react';
import {AbsoluteFill, Img, staticFile, useCurrentFrame, interpolate, spring, continueRender, delayRender, Easing} from 'remotion';
const h = delayRender('fonts');
Promise.all([['Anton', 'Anton-Regular.ttf'], ['Kreon', 'Kreon.ttf']].map(([n, f]) => new FontFace(n, `url(${staticFile('fonts/' + f)})`, n === 'Kreon' ? {weight: '300 700'} : {}).load().then((x) => (document as any).fonts.add(x)))).then(() => continueRender(h));
const GOLD = '#e3bd6a', CREAM = '#f8efda', INK = '#04060f';
const cl = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const F = (s: number) => Math.round(s * 30);
const src = (id: number) => staticFile(`cards/${id}.jpg`);

const Sky: React.FC<{accent: string; pulse: number}> = ({accent, pulse}) => {
  const f = useCurrentFrame();
  const stars = Array.from({length: 90}, (_, i) => ({x: (i * 397.3) % 1080, y: (i * 811.7) % 1920, r: 0.8 + (i % 4) * 0.55, p: i * 1.7}));
  const R = [500, 470, 372, 250];
  return <AbsoluteFill style={{background: `radial-gradient(circle at 50% 46%, #101a3d 0%, #080d22 45%, ${INK} 85%)`}}>
    <AbsoluteFill style={{background: `radial-gradient(circle at 50% 46%, ${accent}, transparent 58%)`, opacity: 0.13 + 0.2 * pulse}} />
    <svg width={1080} height={1920} style={{position: 'absolute'}}>
      {stars.map((s, i) => <circle key={i} cx={s.x} cy={(s.y + f * 0.25) % 1920} r={s.r} fill={CREAM} opacity={0.2 + 0.3 * (0.5 + 0.5 * Math.sin(f / 14 + s.p))} />)}
      <g transform="translate(540 890)" stroke={GOLD} fill="none" opacity={0.48 + 0.3 * pulse}>
        {R.map((r, i) => <circle key={r} r={r * 1.25} strokeWidth={i % 2 ? 1.5 : 3} />)}
        <g transform={`rotate(${f * 0.12})`}>{Array.from({length: 72}, (_, i) => <line key={i} x1={590} x2={i % 6 ? 612 : 560} transform={`rotate(${i * 5})`} strokeWidth={i % 6 ? 2 : 4} />)}</g>
        <g transform={`rotate(${-f * 0.18})`}>{Array.from({length: 8}, (_, i) => <path key={i} d={i % 2 ? 'M 0 -465 L 22 -312 L 0 -300 L -22 -312 Z' : 'M 0 -580 L 34 -312 L 0 -290 L -34 -312 Z'} transform={`rotate(${i * 45})`} strokeWidth={2.5} />)}</g>
      </g>
    </svg>
  </AbsoluteFill>;
};

const Card: React.FC<{id: number; ar: number; x: number; y: number; w: number; o?: number; rot?: number; ry?: number; glow?: string}> = ({id, ar, x, y, w, o = 1, rot = 0, ry = 0, glow}) =>
  <div style={{position: 'absolute', left: x, top: y, width: w, height: w * ar, opacity: o, perspective: 1600}}>
    <div style={{width: '100%', height: '100%', transform: `rotate(${rot}deg) rotateY(${ry}deg)`, borderRadius: w * 0.035, overflow: 'hidden', boxShadow: glow ? `0 0 0 5px ${GOLD}, 0 0 70px ${glow}, 0 30px 60px #000c` : '0 18px 40px #000b'}}>
      <Img src={src(id)} style={{width: '100%', height: '100%', display: 'block'}} />
    </div>
  </div>;

const T: React.FC<{y: number; size: number; color?: string; font?: string; children: any; x?: number; w?: number; align?: any; s?: number; o?: number; ls?: number}> =
  ({y, size, color = CREAM, font = 'Anton', children, x = 90, w = 800, align = 'center', s = 1, o = 1, ls = 1}) =>
    <div style={{position: 'absolute', left: x, top: y, width: w, textAlign: align, fontFamily: font, fontWeight: font === 'Kreon' ? 700 : 400, fontSize: size, lineHeight: 1.12, letterSpacing: ls, color, opacity: o, transform: `scale(${s})`, whiteSpace: 'nowrap', textShadow: '0 4px 18px #000'}}>{children}</div>;

const fit = (n: string, size: number, w = 800) => Math.min(size, Math.floor(w / (n.length * 0.47)));
const money = (v: number) => (v >= 100 ? `$${Math.round(v)}` : `$${v.toFixed(2)}`);

const Zoom: React.FC<{id: number; ar: number; cx: number; cy: number; k: number; x: number; y: number; s: number; accent: string}> = ({id, ar, cx, cy, k, x, y, s, accent}) => {
  const w = s * k, H = w * ar;
  return <div style={{position: 'absolute', left: x, top: y, width: s, height: s, overflow: 'hidden', borderRadius: 28, boxShadow: `0 0 0 6px ${GOLD}, 0 0 0 14px ${INK}, 0 0 0 17px ${GOLD}88, 0 0 90px ${accent}99`}}>
    <Img src={src(id)} style={{position: 'absolute', width: w, height: H, left: Math.min(0, Math.max(s - w, s / 2 - cx * w)), top: Math.min(0, Math.max(s - H, s / 2 - cy * H))}} />
  </div>;
};

const Dial: React.FC<{t: number; n: number; accent: string}> = ({t, n, accent}) => { // t = seconds into the count
  const left = Math.max(1, n - Math.floor(Math.max(0, t))), fr = t % 1, C = 2 * Math.PI * 58;
  return <div style={{position: 'absolute', left: 752, top: 286, width: 140, height: 140}}>
    <svg width={140} height={140} style={{position: 'absolute', transform: 'rotate(-90deg)'}}>
      <circle cx={70} cy={70} r={58} fill={INK} stroke={GOLD + '44'} strokeWidth={9} />
      <circle cx={70} cy={70} r={58} fill="none" stroke={accent} strokeWidth={9} strokeDasharray={C} strokeDashoffset={C * Math.min(1, Math.max(0, t / n))} />
    </svg>
    <div style={{position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', fontFamily: 'Anton', fontSize: 76, color: CREAM, transform: `scale(${t < 0 ? 1 : interpolate(fr, [0, 0.25], [1.35, 1], cl)})`}}>{left}</div>
  </div>;
};
const Head: React.FC<{r: number; lines: string[]; f: number; accent: string}> = ({r, lines, f, accent}) => {
  const a = spring({frame: f, fps: 30, config: {damping: 14}});
  return <div style={{position: 'absolute', inset: 0, transform: `translateX(${(1 - a) * -700}px)`}}>
    <T y={284} size={34} color={accent} align="left" ls={6}>{`ROUND ${r} OF 3`}</T>
    <T y={326} size={fit(lines[0], 64, 640)} align="left">{lines[0]}</T><T y={396} size={fit(lines[1], 64, 640)} color={GOLD} align="left">{lines[1]}</T>
  </div>;
};
const Rays: React.FC<{f: number; y: number}> = ({f, y}) => <svg width={1080} height={1920} style={{position: 'absolute', opacity: interpolate(f, [0, 4, 26], [0, 0.85, 0], cl)}}>
  <g transform={`translate(490 ${y}) scale(${interpolate(f, [0, 26], [0.5, 1.5], {...cl, easing: Easing.out(Easing.cubic)})})`}>{Array.from({length: 28}, (_, i) => <path key={i} d="M 0 -330 L 5 -560 L 0 -640 L -5 -560 Z" fill={GOLD} transform={`rotate(${i * 12.86 + 4})`} />)}</g></svg>;

export const Quiz: React.FC<any> = (p) => {
  const f = useCurrentFrame(), {T: t, cards, accent, zoom} = p;
  const ar = (i: number) => cards[i].ar;
  const near = (s: number) => interpolate(f - F(s), [0, 3, 30], [0, 1, 0], cl);
  const pulse = Math.max(near(t.r1), near(t.r2), near(t.r3), near(0));

  const four = (r: 1 | 2) => {
    const ids: number[] = p['r' + r], ans: number = p['a' + r], S = F(t['s' + r]), C = F(t['c' + r]), V = F(t['r' + r]), g = f - S;
    const next = F(t['s' + (r + 1)]), out = interpolate(f, [next - 5, next], [1, 0], cl);
    const m = spring({frame: f - V, fps: 30, config: {damping: 16, stiffness: 110}});
    const W = 360, GX = 25, x0 = (980 - 2 * W - GX) / 2, y0 = 520, WW = Math.min(470, 650 / ar(ans)); let k = 0;
    const others = ids.filter((i) => i !== ans);
    return <AbsoluteFill style={{opacity: out}}>
      {f < V && <><Head r={r} lines={p['q' + r]} f={g} accent={accent} />{f >= C - 6 && <Dial t={(f - C) / 30} n={t['n' + r]} accent={accent} />}</>}
      {f >= V && <Rays f={f - V} y={650} />}
      {ids.map((id, i) => {
        const a = spring({frame: g - 9 - i * 4, fps: 30, config: {damping: 13, stiffness: 120}}), win = id === ans;
        const gh = W * ar(id), bx = x0 + (i % 2) * (W + GX), by = y0 + Math.floor(i / 2) * (gh + 22);
        const j = win ? 0 : k++; const ww = win ? WW : 200, tx = win ? 490 - WW / 2 : 160 + j * 230, ty = win ? 276 : 1156;
        const idle = Math.sin((f + i * 23) / 26) * 1.0 * (1 - m);
        return <div key={id} style={{position: 'absolute', inset: 0, zIndex: win ? 5 : 1}}>
          <Card id={id} ar={ar(id)} x={bx + (tx - bx) * m} y={by + (ty - by) * m + (1 - a) * 1500} w={W + (ww - W) * m} rot={(1 - a) * (i % 2 ? 24 : -24) + idle} ry={(1 - a) * 160} glow={win && f >= V ? accent : undefined} />
        </div>;
      })}
      {f >= V && (() => { const b = 276 + WW * ar(ans), o = interpolate(f - V, [6, 14], [0, 1], cl), s = interpolate(f - V, [6, 12, 16], [1.5, 0.96, 1], cl); return <div style={{position: 'absolute', inset: 0, zIndex: 6}}>
        <T y={b + 14} size={fit(cards[ans].name, r === 2 ? 50 : 62)} s={s} o={o}>{cards[ans].name.toUpperCase()}</T>
        <T y={b + (r === 2 ? 64 : 84)} size={r === 2 ? 92 : fit(p.t1, 38)} color={GOLD} s={s} o={o}>{r === 2 ? money(cards[ans].price) : p.t1}</T>
        {r === 1 ? <T y={1108} size={fit(p.o1, 29)} color={CREAM} o={o} ls={2}>{p.o1}</T> : others.map((id, j) => <T key={id} x={160 + j * 230 - 15} w={230} y={1100} size={40} color={CREAM} o={o}>{money(cards[id].price)}</T>)}
      </div>; })()}
      {r === 2 && <T y={f < V ? 478 : 1156 + 200 * ar(others[0]) + 10} size={26} font="Kreon" color={CREAM + 'cc'}>{`${p.note2} · TCGplayer Market Price, ${p.day}`}</T>}
    </AbsoluteFill>;
  };

  const three = () => {
    const S = F(t.s3), C = F(t.c3), V = F(t.r3), id = p.r3, q = (f - C) / 30, n = t.n3;
    if (f >= V) { const g = f - V, m = spring({frame: g, fps: 30, config: {damping: 14, stiffness: 100}}), w = 640, y = 278, o = interpolate(g, [7, 14], [0, 1], cl);
      return <AbsoluteFill><Rays f={g} y={740} />
        <Card id={id} ar={ar(id)} x={490 - w / 2} y={y} w={w} rot={Math.sin(g / 30) * 1.2} ry={(1 - m) * 90} glow={accent} />
        <T y={y + w * ar(id) + 24} size={fit(cards[id].name, 110)} color={GOLD} o={o} s={interpolate(g, [7, 13, 17], [1.5, 0.96, 1], cl)}>{cards[id].name.toUpperCase()}</T></AbsoluteFill>; }
    const E = {...cl, easing: Easing.inOut(Easing.cubic)}, st = [0, n * 0.36, n * 0.46, n * 0.70, n * 0.80], pick = (j: number) => interpolate(q, st, [zoom[0][j], zoom[0][j], zoom[1][j], zoom[1][j], zoom[2][j]], E);
    const a = spring({frame: f - S, fps: 30, config: {damping: 15}});
    return <AbsoluteFill><Head r={3} lines={p.q3} f={f - S} accent={accent} />{f >= C - 6 && <Dial t={q} n={n} accent={accent} />}
      <div style={{position: 'absolute', inset: 0, transform: `scale(${0.6 + 0.4 * a})`, opacity: a}}><Zoom id={id} ar={ar(id)} cx={pick(0)} cy={pick(1)} k={pick(2) * (1 + 0.0006 * (f - S))} x={90} y={560} s={800} accent={accent} /></div></AbsoluteFill>;
  };
  const hook = () => { const e = F(t.s1), z = zoom[0], ln = f < F(1.75); // opens on the zoom itself, no title card
    return <AbsoluteFill style={{opacity: interpolate(f, [e - 4, e], [1, 0], cl)}}>
      <T y={290} size={104} s={interpolate(f, [0, 5], [1.12, 1], cl)}>{ln ? 'NAME THIS CARD' : '3 ROUNDS'}</T>
      <T y={418} size={56} color={GOLD}>{ln ? p.game : 'THIS ONE COMES LAST'}</T>
      <Zoom id={p.r3} ar={ar(p.r3)} cx={z[0]} cy={z[1]} k={z[2] * interpolate(f, [0, e], [1.25, 1], cl)} x={90} y={560} s={800} accent={accent} /></AbsoluteFill>; };
  return <AbsoluteFill style={{background: INK}}><Sky accent={accent} pulse={pulse} />
    {f < F(t.s1) ? hook() : f < F(t.s2) ? four(1) : f < F(t.s3) ? four(2) : three()}</AbsoluteFill>;
};
