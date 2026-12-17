// Copied from projects/rulings (2026-12-14) for the weekly idea reels; Kokoro voice, no music.
// Rulings reel, "Read It Again": one board puzzle, the card's own words, the official answer.
// Voice (optional) + text + music. Every scene comes from the props JSON, so each episode is a new JSON file.
// With a voice, each scene stretches to fit its lines, and the key moments (stamp, glow, lock) land on the words.
import React from 'react';
import {AbsoluteFill, Audio, CalculateMetadataFunction, Easing, Img, Sequence, spring, staticFile, useCurrentFrame} from 'remotion';
import {DOWN, FONT, BODY, FPS, HYPE, SAFE, UP, Flash, HoloCard, HypeBg, Legal, SafeBox, TopRow, ease, impactAt, megaText, C3D} from './kit';

export type VoiceLine = {file: string; scene: string; dur: number; cue?: string | null; at?: 'start' | 'end'; lead?: number};
export type CardRef = {img: string; art: string; name: string};
export type Props = {
  tag?: string;          // top-right kicker, e.g. "OCG RULING"
  chip: string;          // top-left chip, e.g. "YU-GI-OH RULINGS"
  credit: string;        // small credit line on every scene
  hook: {small: string; big: string[]; card: CardRef};
  setup: {title: string; card: CardRef; attacker: CardRef; stamp: string};
  hand: {title: string; cards: CardRef[]; belief: string; beliefBig: string};
  read: {card: CardRef; line: string; keys: string[]; lineY: number; after: string};
  official: {stamp: string; answer: string[]; source: string};
  result: {title: string; cards: {card: CardRef; ok: boolean; label: string}[]};
  recap: {lines: string[]; card: CardRef};
  // optional price check: one row per language/market, one column per card; numbers count up with a cash-counter sound
  price?: {title: string; note: string; cards: CardRef[];
    rows: {code: string; label: string; source: string; cur: string; dec: number; values: number[]; usd?: number[]; tier: 'small' | 'mid' | 'big'}[]};
  music: string | null;
  room?: string | null;  // faint room tone, so pauses between lines are never digital silence
  voice?: VoiceLine[];
  sfx: {whoosh: string; hit: string; pop: string; stamp: string; buzz: string; ding: string; cash?: {small: string; mid: string; big: string}};
  debugSafe?: boolean;
};

// ---------- timeline (frames at 30 fps) ----------
const BASE = {hook: 105, setup: 135, hand: 120, read: 240, official: 135, result: 135, price: 150, recap: 150};
const MIN_VOICED = {hook: 75, setup: 90, hand: 90, read: 150, official: 90, result: 90, price: 130, recap: 105};
type SceneKey = keyof typeof BASE;
const ORDER: SceneKey[] = ['hook', 'setup', 'hand', 'read', 'official', 'result', 'price', 'recap'];
const scenesOf = (p: Props) => ORDER.filter((k) => k !== 'price' || !!p.price);
const WHIP = 6;

// scene-local cue frames (also used to place sound effects); voice lines move them onto the words
const DEFAULT_CUE = {
  hookSlam: 10,
  setupHit: 40, setupStamp: 56,
  handBelief: 40,
  readLine: 26, readKeys: 80, readAfter: 150,
  offStamp: 8, offAnswer: 30,
  resOk: 22, resLock: 55,
  priceEn: 24, priceJp: 60, priceEu: 96,
  recap: [8, 26, 48],
};
type Cues = typeof DEFAULT_CUE;
const VO_IN = 8, GAP = 9, TAIL = 20, END_HOLD = 45;

const tl = (p: Props) => {
  const LENS = {...BASE} as Record<SceneKey, number>;
  const CUE: Cues = {...DEFAULT_CUE, recap: [...DEFAULT_CUE.recap]};
  const local: {file: string; scene: SceneKey; at: number}[] = [];
  if (p.voice?.length) {
    for (const k of scenesOf(p)) {
      let t = VO_IN;
      for (const l of p.voice.filter((v) => v.scene === k)) {
        const start = t + (l.lead || 0), len = Math.ceil(l.dur * FPS);
        local.push({file: l.file, scene: k, at: start});
        if (l.cue) {
          const at = l.at === 'end' ? start + len - 6 : start;
          const m = /^recap(\d)$/.exec(l.cue);
          if (m) CUE.recap[+m[1]] = at; else (CUE as any)[l.cue] = at;
        }
        t = start + len + GAP;
      }
      LENS[k] = Math.max(MIN_VOICED[k], t - GAP + (k === 'recap' ? END_HOLD : TAIL));
    }
  }
  const SC = scenesOf(p);
  const START = SC.reduce((a, k, i) => ({...a, [k]: i ? a[SC[i - 1]] + LENS[SC[i - 1]] : 0}), {} as Record<SceneKey, number>);
  const TOTAL = START.recap + LENS.recap;
  return {LENS, START, TOTAL, CUE, vo: local.map((v) => ({file: v.file, from: START[v.scene] + v.at}))};
};

const whip = (f: number, len: number, first: boolean, last: boolean): React.CSSProperties => {
  let x = 0;
  if (!first && f < 0) x = ease(f, -WHIP, 0, 1080, 0, Easing.out(Easing.quad));
  if (!last && f >= len - WHIP) x = ease(f, len - WHIP, len, 0, -1080, Easing.in(Easing.quad));
  return {transform: `translateX(${x}px)`};
};

const pop = (f: number, at: number, damping = 11) => (f < at ? 0 : spring({frame: f - at, fps: FPS, config: {damping, stiffness: 190}}));
const slam = (f: number, at: number): React.CSSProperties => {
  const s = ease(f, at, at + 7, 1.7, 1, Easing.out(Easing.back(1.6)));
  return {transform: `scale(${s})`, opacity: f >= at ? ease(f, at, at + 4, 0, 1) : 0};
};

// ---------- small parts ----------
const Head: React.FC<{text: string; f: number; at?: number; size?: number; color?: string; top?: number}> = (
  {text, f, at = 4, size = 96, color = HYPE, top = SAFE.y + 92},
) => (
  <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top, textAlign: 'center', fontSize: size, lineHeight: 1, textWrap: 'balance' as any, ...megaText(color), ...slam(f, at)}}>
    {text}
  </div>
);

const Chip: React.FC<{text: string; color: string; s: number; tilt?: number; size?: number; style?: React.CSSProperties}> = (
  {text, color, s, tilt = -3, size = 46, style},
) => (
  <div style={{display: 'inline-block', fontFamily: FONT, fontSize: size, letterSpacing: 2, color: '#fff', background: color, textTransform: 'uppercase',
    padding: '10px 26px 4px', border: '5px solid #000', borderRadius: 12, boxShadow: '7px 7px 0 #000', WebkitTextStroke: '2px #000',
    paintOrder: 'stroke fill', transform: `scale(${s}) rotate(${tilt}deg)`, opacity: s > 0.01 ? 1 : 0, whiteSpace: 'nowrap', ...style}}>{text}</div>
);

const Stamp: React.FC<{text: string; f: number; at: number; color?: string; size?: number}> = ({text, f, at, color = DOWN, size = 120}) => {
  const s = ease(f, at, at + 6, 2.4, 1, Easing.out(Easing.quad));
  return (
    <div style={{fontFamily: FONT, fontSize: size, lineHeight: 1, letterSpacing: 4, color, padding: '14px 30px 4px', border: `10px solid ${color}`,
      borderRadius: 18, background: 'rgba(5,8,14,.55)', textShadow: '0 0 24px rgba(0,0,0,.8)', boxShadow: `0 0 50px ${color}88, inset 0 0 30px ${color}55`,
      transform: `scale(${s}) rotate(-12deg)`, opacity: f >= at ? 1 : 0, whiteSpace: 'nowrap'}}>{text}</div>
  );
};

const Scene: React.FC<{k: SceneKey; len: number; art: string; color: string; spin?: number; children: (f: number) => React.ReactNode; credit: string}> = (
  {k, len, art, color, spin = 0, children, credit},
) => {
  const first = k === ORDER[0], last = k === ORDER[ORDER.length - 1];
  const f = useCurrentFrame() - (first ? 0 : WHIP);
  return (
    <AbsoluteFill style={whip(f, len, first, last)}>
      <HypeBg img={art} color={color} spin={spin} />
      {children(f)}
      <Legal text={credit} />
    </AbsoluteFill>
  );
};

// ---------- scenes ----------
const Hook: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const CUE = tl(p).CUE;
  const {x, y, flash, zoom} = impactAt(f, [[CUE.hookSlam + 6, 1]]);
  const cardIn = ease(f, 0, 14, 260, 0, Easing.out(Easing.back(1.2)));
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px) scale(${1 + zoom})`}}>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: SAFE.y + 92, textAlign: 'center'}}>
        <div style={{fontFamily: FONT, fontSize: 54, letterSpacing: 3, color: HYPE, textShadow: '0 4px 0 #000', ...slam(f, 2)}}>{p.hook.small}</div>
        {p.hook.big.map((l, i) => (
          <div key={i} style={{fontSize: i === p.hook.big.length - 1 ? 132 : 94, lineHeight: 1.02, marginTop: 6, ...megaText(i === p.hook.big.length - 1 ? DOWN : '#2a8cff'), ...slam(f, CUE.hookSlam + i * 4)}}>{l}</div>
        ))}
      </div>
      <div style={{position: 'absolute', left: 0, width: 1080 - 190 + 100, top: 820, display: 'flex', justifyContent: 'center', transform: `translateY(${cardIn}px)`}}>
        <HoloCard img={p.hook.card.img} name={p.hook.card.name} h={640} color="#7fd0ff" ry={-14 + Math.sin(f / 18) * 3} rz={-4} move="flip" />
      </div>
      <Flash opacity={flash} />
    </AbsoluteFill>
  );
};

const Setup: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const CUE = tl(p).CUE;
  const {x, y, flash, zoom} = impactAt(f, [[CUE.setupHit, 1.2], [CUE.setupStamp, 0.6]]);
  const fly = ease(f, CUE.setupHit - 10, CUE.setupHit, 0, 1, Easing.in(Easing.quad));
  const grey = ease(f, CUE.setupStamp, CUE.setupStamp + 10, 0, 1);
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px) scale(${1 + zoom})`}}>
      <Head text={p.setup.title} f={f} />
      <div style={{position: 'absolute', left: 120, top: 500}}>
        <HoloCard img={p.setup.card.img} name={p.setup.card.name} h={740} color="#7fd0ff" ry={-8} rz={-3} tone={grey} />
      </div>
      <div style={{position: 'absolute', left: 560, top: 930, opacity: f >= CUE.setupHit - 10 ? 1 : 0,
        transform: `translate(${(1 - fly) * 600}px, ${(1 - fly) * -900}px) rotate(${14 - (1 - fly) * 40}deg) scale(${1 + (1 - fly) * 0.6})`}}>
        <HoloCard img={p.setup.attacker.img} name={p.setup.attacker.name} h={440} color={DOWN} ry={0} rz={0} glow={90} />
      </div>
      <div style={{position: 'absolute', left: 130, top: 760}}>
        <Stamp text={p.setup.stamp} f={f} at={CUE.setupStamp} />
      </div>
      <Flash opacity={flash} color={DOWN} />
    </AbsoluteFill>
  );
};

const Hand: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const CUE = tl(p).CUE;
  const n = p.hand.cards.length, H = 600, w = H * 0.686, gap = 36, left0 = SAFE.cx - (n * w + (n - 1) * gap) / 2;
  return (
    <AbsoluteFill>
      <Head text={p.hand.title} f={f} />
      {p.hand.cards.map((c, i) => {
        const s = pop(f, 6 + i * 8, 13);
        return (
          <div key={i} style={{position: 'absolute', left: left0 + i * (w + gap), top: 500, transform: `translateY(${(1 - s) * 500}px) rotate(${(i - (n - 1) / 2) * 7}deg)`}}>
            <HoloCard img={c.img} name={c.name} h={H} color="#7fd0ff" ry={0} rz={0} glow={90} />
          </div>
        );
      })}
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1150, textAlign: 'center'}}>
        <Chip text={p.hand.belief} color="#2a3442" s={pop(f, CUE.handBelief)} size={40} />
        <div style={{marginTop: 18, fontSize: 120, lineHeight: 1, ...megaText(HYPE), ...slam(f, CUE.handBelief + 10)}}>{p.hand.beliefBig}</div>
      </div>
    </AbsoluteFill>
  );
};

const KeyLine: React.FC<{line: string; keys: string[]; lit: number}> = ({line, keys, lit}) => {
  const re = new RegExp(`(${keys.map((k) => k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi');
  return (
    <>
      {line.split(re).map((part, i) => keys.some((k) => k.toLowerCase() === part.toLowerCase())
        ? <span key={i} style={{display: 'inline-block', fontFamily: FONT, fontWeight: 400, letterSpacing: 2, padding: '0 10px', margin: '0 16px', borderRadius: 8,
          color: lit > 0.5 ? '#000' : '#3a2a17', background: `rgba(255,210,63,${lit})`, boxShadow: `0 0 ${36 * lit}px rgba(255,210,63,${lit})`,
          transform: `scale(${1 + 0.18 * lit}) rotate(${-2 * lit}deg)`}}>{part.toUpperCase()}</span>
        : <span key={i}>{part.split(/(\d+)/).map((q, j) => (/^\d+$/.test(q) ? <span key={j} style={{fontFamily: FONT, fontWeight: 400, fontSize: '1.05em'}}>{q}</span> : q))}</span>)}
    </>
  );
};

const Read: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const CUE = tl(p).CUE;
  const CARD_H = 410, CARD_TOP = 505, cw = CARD_H * 0.686;
  const bar = ease(f, 14, 26, 0, 1);
  const box = pop(f, CUE.readLine, 14);
  const lit = ease(f, CUE.readKeys, CUE.readKeys + 8, 0, 1);
  const {x, y, flash} = impactAt(f, [[CUE.readKeys, 0.7], [CUE.readAfter, 0.8]]);
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <div style={{position: 'absolute', left: SAFE.cx - cw / 2, top: CARD_TOP, transform: `scale(${pop(f, 6, 14)})`}}>
        <Img src={staticFile(p.read.card.img)} style={{display: 'block', height: CARD_H, borderRadius: 10, boxShadow: '0 0 0 4px #fff, 0 0 0 8px #000, 0 30px 60px rgba(0,0,0,.7)'}} />
        <div style={{position: 'absolute', left: cw * 0.05, top: CARD_H * p.read.lineY - 10, height: 20, width: cw * 0.9 * bar, borderRadius: 5,
          border: '4px solid #ffd23f', boxShadow: '0 0 22px #ffd23f, inset 0 0 10px rgba(255,210,63,.6)', opacity: bar > 0.02 ? 1 : 0}} />
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: SAFE.y + 92, textAlign: 'center'}}>
        <Chip text="READ IT AGAIN" color={DOWN} s={pop(f, 2)} size={58} />
      </div>
      <div style={{position: 'absolute', left: SAFE.x - 10, width: SAFE.w + 20, top: 950, transformOrigin: '50% 0', transform: `scale(${box})`, opacity: box > 0.01 ? 1 : 0}}>
        <div style={{background: '#efe3cf', border: '6px solid #000', borderRadius: 18, boxShadow: '9px 9px 0 #000, 0 0 60px rgba(255,210,63,.35)',
          padding: '26px 30px 22px', fontFamily: BODY, fontWeight: 700, fontSize: 49, lineHeight: 1.28, fontVariantNumeric: 'lining-nums', color: '#22170c', textAlign: 'center'}}>
          <KeyLine line={p.read.line} keys={p.read.keys} lit={lit} />
        </div>
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1300, textAlign: 'center', fontSize: 70, lineHeight: 1.02, textWrap: 'balance' as any, ...megaText(DOWN), ...slam(f, CUE.readAfter)}}>
        {p.read.after}
      </div>
      <Flash opacity={flash * 0.6} color={HYPE} />
    </AbsoluteFill>
  );
};

const Official: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const CUE = tl(p).CUE;
  const {x, y, flash} = impactAt(f, [[CUE.offStamp + 4, 1]]);
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 420, display: 'flex', justifyContent: 'center'}}>
        <Stamp text={p.official.stamp} f={f} at={CUE.offStamp} color={HYPE} size={74} />
      </div>
      <div style={{position: 'absolute', left: SAFE.cx - 160, top: 1010, transform: `translateY(${(1 - pop(f, CUE.offAnswer + 20, 14)) * 700}px)`}}>
        <HoloCard img={p.read.card.img} name={p.read.card.name} h={440} color={DOWN} ry={0} rz={-5} glow={70} tone={1} />
        <div style={{position: 'absolute', left: -20, top: 150, transform: 'scale(.55)', transformOrigin: '0 0'}}>
          <Stamp text={p.setup.stamp} f={99} at={0} />
        </div>
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 640, textAlign: 'center'}}>
        {p.official.answer.map((l, i) => (
          <div key={i} style={{fontSize: i === p.official.answer.length - 1 ? 128 : 82, lineHeight: 1.06, marginTop: 8,
            ...megaText(i === p.official.answer.length - 1 ? DOWN : '#2a8cff'), ...slam(f, CUE.offAnswer + i * 10)}}>{l}</div>
        ))}
        <div style={{marginTop: 22, fontFamily: BODY, fontWeight: 700, fontSize: 30, letterSpacing: 1, color: '#fff', textShadow: '0 2px 6px #000',
          opacity: ease(f, CUE.offAnswer + 30, CUE.offAnswer + 40, 0, 1)}}>{p.official.source}</div>
      </div>
      <Flash opacity={flash} color={HYPE} />
    </AbsoluteFill>
  );
};

const Result: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const CUE = tl(p).CUE;
  const n = p.result.cards.length, H = 600, w = H * 0.686, gap = 40, left0 = SAFE.cx - (n * w + (n - 1) * gap) / 2;
  const {x, y} = impactAt(f, [[CUE.resLock, 0.8]]);
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <Head text={p.result.title} f={f} />
      {p.result.cards.map((c, i) => {
        const at = c.ok ? CUE.resOk : CUE.resLock;
        const g = c.ok ? 0 : ease(f, at, at + 8, 0, 1);
        return (
          <div key={i} style={{position: 'absolute', left: left0 + i * (w + gap), top: 500, width: w}}>
            <HoloCard img={c.card.img} name={c.card.name} h={H} color={f >= at ? (c.ok ? UP : DOWN) : '#7fd0ff'} ry={0} rz={c.ok ? -3 : 3} glow={f >= at ? 120 : 60} tone={g} />
            <div style={{position: 'absolute', left: 0, width: w, top: H * 0.33, display: 'flex', justifyContent: 'center'}}>
              <div style={{fontFamily: FONT, fontSize: 190, lineHeight: 1, color: c.ok ? UP : DOWN, WebkitTextStroke: '8px #000', paintOrder: 'stroke fill',
                textShadow: '0 10px 30px rgba(0,0,0,.7)', transform: `scale(${pop(f, at, 9)})`}}>{c.ok ? '✓' : '✗'}</div>
            </div>
            <div style={{position: 'absolute', left: 0, width: w, top: H + 40, display: 'flex', justifyContent: 'center'}}>
              <Chip text={c.label} color={c.ok ? UP : DOWN} s={pop(f, at + 4)} size={50} tilt={c.ok ? -3 : 3} />
            </div>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

// price check: cards across the top, one row per market; each row's numbers count up on its cue (with the cash counter)
const COUNT = 28;
const fmt = (v: number, cur: string, dec: number) => cur + v.toLocaleString('en-US', {minimumFractionDigits: dec, maximumFractionDigits: dec});
const Price: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const CUE = tl(p).CUE;
  const pr = p.price!;
  const n = pr.cards.length, LABEL = 170, colW = (SAFE.w - LABEL) / n, cardH = Math.min(300, (colW - 18) / 0.686);
  const cues = [CUE.priceEn, CUE.priceJp, CUE.priceEu];
  const {x, y} = impactAt(f, cues.map((c) => [c + COUNT, 0.35] as [number, number]));
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <Head text={pr.title} f={f} />
      {pr.cards.map((c, i) => (
        <div key={i} style={{position: 'absolute', left: SAFE.x + LABEL + i * colW, width: colW, top: 520, display: 'flex', justifyContent: 'center',
          transform: `translateY(${(1 - pop(f, 6 + i * 4, 13)) * 500}px)`}}>
          <HoloCard img={c.img} name={c.name} h={cardH} color="#7fd0ff" ry={0} rz={i % 2 ? 2 : -2} glow={50} />
        </div>
      ))}
      {pr.rows.map((r, j) => {
        const at = cues[j] ?? cues[cues.length - 1] + 36 * (j - 2);
        const top = 880 + j * 168, inS = pop(f, at - 6, 14);
        const prog = ease(f, at, at + COUNT, 0, 1, Easing.in(Easing.quad));
        const landed = f >= at + COUNT;
        return (
          <div key={j} style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top, height: 150, opacity: Math.min(1, inS * 1.5),
            transform: `translateX(${(1 - inS) * -300}px)`, borderTop: '3px solid rgba(255,255,255,.18)'}}>
            <div style={{position: 'absolute', left: 0, top: 22, width: LABEL}}>
              <Chip text={r.code} color={j === 0 ? '#2a8cff' : j === 1 ? DOWN : '#7a4dff'} s={1} size={44} tilt={-3} />
              <div style={{marginTop: 12, fontFamily: BODY, fontWeight: 700, fontSize: 24, color: '#fff', textShadow: '0 2px 6px #000', lineHeight: 1.15}}>{r.label}<br />
                <span style={{opacity: 0.75, fontSize: 20}}>{r.source}</span></div>
            </div>
            {r.values.map((v, i) => {
              const land = landed ? ease(f, at + COUNT, at + COUNT + 8, 1.25, 1, Easing.out(Easing.back(2))) : 1;
              return (
                <div key={i} style={{position: 'absolute', left: LABEL + i * colW, width: colW, top: 18, textAlign: 'center'}}>
                  <div style={{fontFamily: FONT, fontSize: 66, lineHeight: 1, color: landed ? HYPE : '#fff', WebkitTextStroke: '5px #000', paintOrder: 'stroke fill',
                    textShadow: '0 6px 18px rgba(0,0,0,.7)', transform: `scale(${land})`}}>{fmt(f < at ? 0 : v * prog, r.cur, r.dec)}</div>
                  {r.usd && <div style={{marginTop: 8, fontFamily: FONT, fontSize: 30, letterSpacing: 1, color: '#fff', WebkitTextStroke: '3px #000', paintOrder: 'stroke fill',
                    opacity: ease(f, at + COUNT, at + COUNT + 8, 0, 0.9)}}>≈ {fmt(r.usd[i], '$', 2)}</div>}
                </div>
              );
            })}
          </div>
        );
      })}
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1400, textAlign: 'center', fontFamily: BODY, fontWeight: 700, fontSize: 24,
        color: 'rgba(255,255,255,.8)', textShadow: '0 2px 6px #000', opacity: ease(f, 10, 20, 0, 1)}}>{pr.note}</div>
    </AbsoluteFill>
  );
};

const Recap: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const CUE = tl(p).CUE;
  const {x, y, flash} = impactAt(f, CUE.recap.map((a) => [a + 4, 0.7] as [number, number]));
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <div style={{position: 'absolute', left: 0, width: 980, top: 790, display: 'flex', justifyContent: 'center', opacity: 0.9, transform: `scale(${ease(f, 0, 20, 0.85, 1)})`}}>
        <HoloCard img={p.recap.card.img} name={p.recap.card.name} h={680} color="#7fd0ff" ry={-12 + Math.sin(f / 20) * 4} rz={5} move="spin" />
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: SAFE.y + 96, textAlign: 'center'}}>
        {p.recap.lines.map((l, i) => (
          <div key={i} style={{display: 'flex', justifyContent: 'center', marginTop: i ? 14 : 0, ...slam(f, CUE.recap[i] ?? 60)}}>
            {i === 0
              ? <Chip text={l} color={DOWN} s={1} size={58} />
              : <div style={{fontSize: i === p.recap.lines.length - 1 ? 150 : 84, lineHeight: 1, ...megaText(i === p.recap.lines.length - 1 ? DOWN : HYPE)}}>{l}</div>}
          </div>
        ))}
      </div>
      <Flash opacity={flash * 0.7} />
    </AbsoluteFill>
  );
};

// ---------- the reel ----------
const SCENES: Record<SceneKey, {art: (p: Props) => string; color: string; spin: number; C: React.FC<{p: Props; f: number}>}> = {
  hook: {art: (p) => p.hook.card.art, color: '#2a8cff', spin: 0, C: Hook},
  setup: {art: (p) => p.setup.attacker.art, color: DOWN, spin: 20, C: Setup},
  hand: {art: (p) => p.hand.cards[1]?.art ?? p.hand.cards[0].art, color: '#2a8cff', spin: 40, C: Hand},
  read: {art: (p) => p.read.card.art, color: HYPE, spin: 60, C: Read},
  official: {art: (p) => p.read.card.art, color: HYPE, spin: 80, C: Official},
  result: {art: (p) => p.result.cards[p.result.cards.length - 1].card.art, color: DOWN, spin: 100, C: Result},
  price: {art: (p) => p.price?.cards[0]?.art ?? p.recap.card.art, color: UP, spin: 110, C: Price},
  recap: {art: (p) => p.recap.card.art, color: '#2a8cff', spin: 120, C: Recap},
};

const sfxCues = (p: Props): [string, number, number][] => {
  const {START, CUE} = tl(p);
  const s = p.sfx, c: [string, number, number][] = [];
  scenesOf(p).forEach((k, i) => { if (i) c.push([s.whoosh, START[k] - 4, 0.5]); });
  if (p.price && s.cash) {
    const cues = [CUE.priceEn, CUE.priceJp, CUE.priceEu];
    p.price.rows.forEach((r, j) => c.push([s.cash![r.tier], START.price + (cues[j] ?? cues[2] + 36 * (j - 2)), 0.55]));
  }
  c.push([s.hit, START.hook + CUE.hookSlam + 4, 0.8]);
  c.push([s.hit, START.setup + CUE.setupHit, 0.9], [s.stamp, START.setup + CUE.setupStamp, 1]);
  c.push([s.pop, START.hand + CUE.handBelief, 0.6], [s.hit, START.hand + CUE.handBelief + 10, 0.5]);
  c.push([s.pop, START.read + 2, 0.6], [s.pop, START.read + CUE.readLine, 0.5], [s.hit, START.read + CUE.readKeys, 0.8], [s.hit, START.read + CUE.readAfter, 0.6]);
  c.push([s.stamp, START.official + CUE.offStamp + 3, 1], [s.hit, START.official + CUE.offAnswer + 10, 0.6]);
  c.push([s.ding, START.result + CUE.resOk, 0.6], [s.buzz, START.result + CUE.resLock, 0.6]);
  CUE.recap.forEach((a, i) => c.push([i ? s.hit : s.pop, START.recap + a + 2, i ? 0.6 : 0.6]));
  return c;
};

export const ReadItAgain: React.FC<Props> = (p) => {
  C3D.m = (p as any).card3d || {}; // 3D cards from weekly/card3d.py
  const {LENS, START, TOTAL, vo} = tl(p);
  return (
  <AbsoluteFill style={{background: '#05080e'}}>
    {scenesOf(p).map((k, i) => {
      const sc = SCENES[k];
      const from = i ? START[k] - WHIP : 0;
      const dur = LENS[k] + (i ? WHIP : 0);
      return (
        <Sequence key={k} from={from} durationInFrames={dur}>
          <Scene k={k} len={LENS[k]} art={sc.art(p)} color={sc.color} spin={sc.spin} credit={p.credit}>{(f) => <sc.C p={p} f={f} />}</Scene>
        </Sequence>
      );
    })}
    <Sequence from={0} durationInFrames={TOTAL}>
      <TopRow left={p.chip} right={p.tag || ''} color={HYPE} />
    </Sequence>
    {p.music && <Audio src={staticFile(p.music)} volume={(f) => (vo.length ? 0.3 : 0.55) * Math.min(1, Math.max(0, (TOTAL - f) / 36))} />}
    {p.room && <Audio src={staticFile(p.room)} />}
    {vo.map((v, i) => (
      <Sequence key={`v${i}`} from={v.from}><Audio src={staticFile(v.file)} volume={1} /></Sequence>
    ))}
    {sfxCues(p).map(([src, at, vol], i) => (
      <Sequence key={`s${i}`} from={Math.max(0, at)}><Audio src={staticFile(src)} volume={vol} /></Sequence>
    ))}
    {p.debugSafe && <SafeBox />}
  </AbsoluteFill>
  );
};

export const calcReadItAgain: CalculateMetadataFunction<Props> = async ({props}) => ({durationInFrames: tl(props).TOTAL});
export const totalFrames = (p: Props) => tl(p).TOTAL;
