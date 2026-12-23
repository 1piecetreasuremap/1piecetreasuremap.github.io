// Top Decks weekly reel: hook + fan of leaders -> countdown #N..#1 (one leader per scene: rank slam, big card,
// name + number, top-8 count, wins, rising/falling/steady) -> recap board.
// Scenes stretch to fit their voice lines. Flat 2D cards only, no CSS-filter parents, no 3D, no whole-scene blur.
import React from 'react';
import {AbsoluteFill, Audio, CalculateMetadataFunction, Composition, Easing, Img, Sequence, spring, staticFile, useCurrentFrame} from 'remotion';
import {BODY, DOWN, FONT, FPS, Flash, HYPE, HoloCard, HypeBg, Legal, SAFE, SafeBox, TopRow, UP, ease, impactAt, megaText, C3D} from './kit';

type Trend = 'rising' | 'falling' | 'steady';
type Rank = {rank: number; number: string; full: string; short: string; top8: number; wins: number; top4: number; prev: number;
  trend: Trend; img: string; aspect: number; color: string; colors: string[]};
type VoiceLine = {file: string; scene: string; dur: number; cue?: string | null};
export type Props = {
  game?: string; n: number; chip: string; source: string; credit: string; basis: string; prevLabel: string;
  hook: {id: string; screen: string}; title: {big: string; sub: string; chip: string};
  ranks: Rank[]; // countdown order (#N first)
  room?: string | null; voice?: VoiceLine[];
  sfx: {whoosh: string; hit: string; pop: string; stamp: string; ding: string};
  debugSafe?: boolean;
};

const WHIP = 6, VO_IN = 6, GAP = 8;
const TREND: Record<Trend, {label: string; color: string}> = {
  rising: {label: '▲ RISING', color: UP}, falling: {label: '▼ FALLING', color: DOWN}, steady: {label: '● STEADY', color: '#2a8cff'},
};
const MEDAL: Record<number, string> = {1: HYPE, 2: '#dfe7f2', 3: '#f09a4a'};

const keys = (p: Props) => ['intro', ...p.ranks.map((r) => `r${r.rank}`), 'recap'];
const tl = (p: Props) => {
  const K = keys(p);
  const LENS: Record<string, number> = {}, START: Record<string, number> = {};
  const vo: {file: string; from: number}[] = [];
  const cue: Record<string, number> = {};
  let at = 0;
  for (const k of K) {
    let t = k === 'intro' ? 4 : VO_IN;
    for (const l of (p.voice || []).filter((v) => v.scene === k)) {
      vo.push({file: l.file, from: at + t});
      if (l.cue) cue[`${k}.${l.cue}`] = t;
      t += Math.ceil(l.dur * FPS) + GAP;
    }
    const top3 = /^r[123]$/.test(k);
    const min = k === 'intro' ? 90 : k === 'recap' ? 120 : top3 ? 84 : 66;
    const tail = k === 'recap' ? 36 : top3 ? 12 : 6;
    LENS[k] = Math.max(min, t - GAP + tail);
    START[k] = at;
    at += LENS[k];
  }
  return {K, LENS, START, TOTAL: at, vo, cue};
};

const whip = (f: number, len: number, first: boolean, last: boolean): React.CSSProperties => {
  let x = 0;
  if (!first && f < 0) x = ease(f, -WHIP, 0, 1080, 0, Easing.out(Easing.quad));
  if (!last && f >= len - WHIP) x = ease(f, len - WHIP, len, 0, -1080, Easing.in(Easing.quad));
  return {transform: `translateX(${x}px)`};
};
const pop = (f: number, at: number, damping = 12) => (f < at ? 0 : spring({frame: f - at, fps: FPS, config: {damping, stiffness: 200}}));
const slam = (f: number, at: number, from = 1.7): React.CSSProperties => ({
  transform: `scale(${ease(f, at, at + 7, from, 1, Easing.out(Easing.back(1.6)))})`, opacity: f >= at ? ease(f, at, at + 4, 0, 1) : 0,
});
const Chip: React.FC<{text: string; color: string; s?: number; size?: number; tilt?: number; fg?: string}> = ({text, color, s = 1, size = 46, tilt = -3, fg = '#fff'}) => (
  <div style={{display: 'inline-block', fontFamily: FONT, fontSize: size, letterSpacing: 2, color: fg, background: color, textTransform: 'uppercase',
    padding: '10px 22px 4px', border: '5px solid #000', borderRadius: 12, boxShadow: '6px 6px 0 #000', WebkitTextStroke: fg === '#fff' ? '2px #000' : undefined,
    paintOrder: 'stroke fill', transform: `scale(${s}) rotate(${tilt}deg)`, opacity: s > 0.01 ? 1 : 0, whiteSpace: 'nowrap'}}>{text}</div>
);
const t8 = (n: number) => `${n} TOP 8${n === 1 ? '' : 's'}`;

// ---------- intro: hook card at frame 1, TOP 10 slam, fan of every leader ----------
const Intro: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const {x, y, flash} = impactAt(f, [[8, 1]]);
  const n = p.ranks.length, span = n > 5 ? 28 : 22, R = 760, h = n > 5 ? 420 : 470;
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      {p.ranks.map((r, i) => {
        const a = n === 1 ? 0 : -span + (2 * span * i) / (n - 1);
        const s = pop(f, 14 + i * 2.5, 13);
        const rad = (a * Math.PI) / 180, cx = SAFE.cx + R * Math.sin(rad), cy = 1905 - R * Math.cos(rad);
        const w = h * r.aspect;
        return (
          <div key={i} style={{position: 'absolute', left: cx - w / 2, top: cy - h / 2 + (1 - s) * 500, opacity: s > 0.02 ? 1 : 0,
            transform: `rotate(${a + Math.sin((f + i * 9) / 24) * 1.2}deg)`, zIndex: i}}>
            <HoloCard img={r.img} name={r.short} h={h} color={r.color} ry={0} rz={0} glow={50} />
          </div>
        );
      })}
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 398, textAlign: 'center', zIndex: 50}}>
        <Chip text={p.hook.screen} color={HYPE} fg="#000" size={52} s={f < 1 ? 1 : 1} tilt={-2} />
        <div style={{fontSize: 230, lineHeight: 0.95, marginTop: 14, ...megaText('#2a8cff'), ...slam(f, 4, 1.5)}}>{p.title.big}</div>
        <div style={{fontSize: 82, lineHeight: 1, marginTop: 2, ...megaText(DOWN), ...slam(f, 9)}}>{p.title.sub}</div>
        <div style={{marginTop: 18, display: 'flex', justifyContent: 'center', gap: 16}}>
          <Chip text={p.title.chip} color={UP} size={40} s={pop(f, 14)} tilt={3} />
        </div>
        <div style={{marginTop: 14, fontFamily: BODY, fontWeight: 700, fontSize: 30, color: '#fff', textShadow: '0 2px 8px #000, 0 0 3px #000',
          opacity: ease(f, 16, 24, 0, 1)}}>{p.basis}</div>
      </div>
      <Flash opacity={flash * 0.7} color={HYPE} />
    </AbsoluteFill>
  );
};

// ---------- one leader ----------
const RankScene: React.FC<{p: Props; r: Rank; f: number}> = ({p, r, f}) => {
  const top3 = r.rank <= 3, one = r.rank === 1;
  const rc = MEDAL[r.rank] || r.color;
  const tr = TREND[r.trend];
  const STAT = 26;
  const {x, y, flash} = impactAt(f, [[4, top3 ? 1 : 0.6], [STAT + 4, 0.35]]);
  const h = top3 ? 765 : 740, cardTop = top3 ? 435 : 455;
  const cardIn = pop(f, 0, 14);
  const label = r.full === r.short && !/^[A-Z]+\d*-\d{3}$/.test(r.number) ? r.full : `${r.full} · ${r.number}`;  // YGO: deck type only
  const nameSize = Math.min(64, Math.floor(800 / (label.length * 0.48)));
  const chips = [{t: t8(r.top8), c: HYPE, fg: '#000'}, ...(r.wins ? [{t: `${r.wins} WIN${r.wins > 1 ? 'S' : ''}`, c: '#fff', fg: '#000'}] : []),
    {t: tr.label, c: tr.color, fg: '#fff'}];
  const chipSize = chips.length > 2 ? 42 : 46;
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <div style={{position: 'absolute', left: 0, width: 980, top: cardTop, display: 'flex', justifyContent: 'center',
        transform: `translateX(${(1 - cardIn) * 700}px) translateY(${Math.sin(f / 20) * 6}px)`}}>
        <HoloCard img={r.img} name={r.short} h={h} color={r.trend === 'falling' ? DOWN : r.trend === 'rising' ? UP : r.color}
          ry={-8 + Math.sin(f / 22) * 3} rz={r.rank % 2 ? 3 : -3} glow={top3 ? 170 : 120} tone={r.trend === 'falling' ? 0.18 : 0} />
      </div>
      <div style={{position: 'absolute', left: SAFE.x - 6, top: 385, zIndex: 10, transform: 'rotate(-7deg)', transformOrigin: '0 50%'}}>
        <div style={{fontSize: top3 ? 270 : 230, lineHeight: 1, ...megaText(one ? DOWN : '#000'), color: rc, ...slam(f, 2, 2.2)}}>#{r.rank}</div>
      </div>
      {one && <div style={{position: 'absolute', right: 1080 - (SAFE.x + SAFE.w) + 24, top: 430, zIndex: 10, ...slam(f, 10)}}>
        <Chip text="TOP DECK" color={DOWN} size={48} tilt={6} />
      </div>}
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: cardTop + h + 22, textAlign: 'center', fontFamily: FONT, fontSize: nameSize,
        lineHeight: 1, color: '#fff', textTransform: 'uppercase', WebkitTextStroke: '5px #000', paintOrder: 'stroke fill',
        textShadow: `5px 5px 0 ${r.color}, 0 10px 30px rgba(0,0,0,.7)`, whiteSpace: 'nowrap', ...slam(f, 10, 1.3)}}>{label}</div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: cardTop + h + 40 + nameSize, display: 'flex', justifyContent: 'center', gap: 18}}>
        {chips.map((c, i) => <Chip key={i} text={c.t} color={c.c} fg={c.fg} size={chipSize} s={pop(f, STAT + i * 6)} tilt={i % 2 ? 3 : -3} />)}
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1440 - 44, textAlign: 'center', fontFamily: BODY, fontWeight: 700, fontSize: 30,
        color: 'rgba(255,255,255,.92)', textShadow: '0 2px 8px #000, 0 0 3px #000', opacity: ease(f, STAT + 14, STAT + 22, 0, 1)}}>
        {p.prevLabel}: {r.prev} top 8{r.prev === 1 ? '' : 's'}
      </div>
      <Flash opacity={flash * (one ? 0.9 : 0.5)} color={rc} />
    </AbsoluteFill>
  );
};

// ---------- recap board ----------
const Recap: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const rows = [...p.ranks].sort((a, b) => a.rank - b.rank);
  const two = rows.length > 5, colW = two ? 392 : SAFE.w, rowH = two ? 186 : 200, th = two ? 168 : 182;
  return (
    <AbsoluteFill>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 392, textAlign: 'center', fontSize: 80, lineHeight: 1, ...megaText('#2a8cff'), ...slam(f, 2)}}>
        {p.game === 'ygo' ? `TOP ${rows.length} RIGHT NOW` : `THIS WEEK'S TOP ${rows.length}`}
      </div>
      {rows.map((r, i) => {
        const col = two ? Math.floor(i / 5) : 0, row = two ? i % 5 : i;
        const s = pop(f, 8 + i * 3, 14), tr = TREND[r.trend];
        const big = two ? 1 : 1.2;
        return (
          <div key={i} style={{position: 'absolute', left: SAFE.x + col * (colW + 16), top: 500 + row * rowH, width: colW, height: rowH - 12,
            display: 'flex', alignItems: 'center', gap: 14, opacity: s > 0.02 ? 1 : 0, transform: `translateX(${(1 - s) * (col ? 300 : -300)}px)`,
            background: 'rgba(5,8,14,.62)', border: `3px solid ${r.rank === 1 ? HYPE : 'rgba(255,255,255,.25)'}`, borderRadius: 16, padding: '0 12px'}}>
            <Img src={staticFile(r.img)} style={{height: th, borderRadius: 8, boxShadow: '0 0 0 3px #000, 0 6px 14px rgba(0,0,0,.6)'}} />
            <div style={{display: 'flex', flexDirection: 'column', gap: 4, minWidth: 0}}>
              <div style={{fontFamily: FONT, fontSize: 52 * big, lineHeight: 1, color: MEDAL[r.rank] || '#fff', WebkitTextStroke: '3px #000', paintOrder: 'stroke fill',
                textShadow: '0 4px 0 #000'}}>#{r.rank}</div>
              <div style={{fontFamily: FONT, fontSize: (r.short.length > 10 ? 32 : 38) * big, lineHeight: 1.02, color: '#fff', textTransform: 'uppercase',
                WebkitTextStroke: '2px #000', paintOrder: 'stroke fill', whiteSpace: 'nowrap'}}>{r.short}</div>
              <div style={{fontFamily: FONT, fontSize: 28 * big, lineHeight: 1, color: tr.color, WebkitTextStroke: '2px #000', paintOrder: 'stroke fill', whiteSpace: 'nowrap'}}>
                {t8(r.top8)} {tr.label.split(' ')[0]}
              </div>
            </div>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

const Scene: React.FC<{p: Props; k: string; len: number; first: boolean; last: boolean}> = ({p, k, len, first, last}) => {
  const f = useCurrentFrame() - (first ? 0 : WHIP);
  const r = p.ranks.find((x) => `r${x.rank}` === k);
  const sorted = [...p.ranks].sort((a, b) => a.rank - b.rank);
  const bg = k === 'intro' ? sorted[Math.min(4, sorted.length - 1)] : k === 'recap' ? sorted[0] : r!;
  const color = k === 'intro' ? '#2a8cff' : k === 'recap' ? HYPE : r!.color;
  return (
    <AbsoluteFill style={whip(f, len, first, last)}>
      <HypeBg img={bg.img} color={color} spin={(r?.rank || 0) * 17} />
      {k === 'intro' && <Intro p={p} f={f} />}
      {r && <RankScene p={p} r={r} f={f} />}
      {k === 'recap' && <Recap p={p} f={f} />}
      <Legal text={p.credit} />
    </AbsoluteFill>
  );
};

const sfxCues = (p: Props): [string, number, number][] => {
  const {K, START} = tl(p);
  const s = p.sfx, c: [string, number, number][] = [[s.hit, 10, 0.7]];
  K.forEach((k, i) => {
    if (!i) return;
    c.push([s.whoosh, START[k] - 4, 0.45]);
    const r = p.ranks.find((x) => `r${x.rank}` === k);
    if (r) {
      c.push([r.rank === 1 ? s.stamp : s.hit, START[k] + WHIP + 4, r.rank <= 3 ? 0.75 : 0.45]);
      c.push([s.pop, START[k] + WHIP + 26, 0.4]);
    }
    if (k === 'recap') c.push([s.ding, START[k] + WHIP + 4, 0.35]);
  });
  return c;
};

export const Reel: React.FC<Props> = (p) => {
  C3D.m = (p as any).card3d || {}; // 3D cards from weekly/card3d.py
  const {K, LENS, START, TOTAL, vo} = tl(p);
  return (
    <AbsoluteFill style={{background: '#05080e'}}>
      {K.map((k, i) => (
        <Sequence key={k} from={i ? START[k] - WHIP : 0} durationInFrames={LENS[k] + (i ? WHIP : 0)}>
          <Scene p={p} k={k} len={LENS[k]} first={i === 0} last={i === K.length - 1} />
        </Sequence>
      ))}
      <Sequence from={0} durationInFrames={TOTAL}>
        <TopRow left={p.chip} right="" color={HYPE} />
        <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: SAFE.y + 75, textAlign: 'left', fontFamily: BODY, fontWeight: 700, fontSize: 26, lineHeight: 1, whiteSpace: 'nowrap',
          color: '#fff', textShadow: '0 2px 6px #000, 0 0 3px #000'}}>{p.source}</div>
      </Sequence>
      {p.room && <Audio src={staticFile(p.room)} />}
      {vo.map((v, i) => <Sequence key={`v${i}`} from={v.from}><Audio src={staticFile(v.file)} volume={1} /></Sequence>)}
      {sfxCues(p).map(([src, at, vol], i) => <Sequence key={`s${i}`} from={Math.max(0, at)}><Audio src={staticFile(src)} volume={vol} /></Sequence>)}
      {p.debugSafe && <SafeBox />}
    </AbsoluteFill>
  );
};

const calc: CalculateMetadataFunction<Props> = async ({props}) => ({durationInFrames: tl(props).TOTAL});
export const Root: React.FC = () => (
  <Composition id="TopDecks" component={Reel} fps={FPS} width={1080} height={1920} durationInFrames={900} defaultProps={{} as Props} calculateMetadata={calc} />
);
