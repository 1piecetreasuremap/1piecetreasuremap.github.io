// Deck List reel, NEW LOOK (owner, 2026-12-18: "use the new and improve pictures quality and make cards size bigger";
// from the SAMPLE (lessons) SD4 reel). Beats: hook (a real standout fact + stamp + source/date, in ~2 s) -> fact (optional
// second standout, e.g. a 2nd banned card) -> result (deck / event) -> engine (each key card big, one per line)
// -> cost = THE TWIST in the middle (cash counter, flag chip, total) -> full list -> relatable end (MVP card, no CTA).
// Voice optional: with lines, each scene stretches to fit, and its key moments land on the words (cues).
// Big cards (hook, fact, engine, end) are as large as the safe box allows (x 90-890, y 290-1440); text stays inside.
import React from 'react';
import {AbsoluteFill, Audio, CalculateMetadataFunction, Composition, Easing, Img, Sequence, spring, staticFile, useCurrentFrame} from 'remotion';
import {BODY, DOWN, FONT, FPS, Flash, HYPE, HoloCard, HypeBg, Legal, SAFE, SafeBox, TopRow, UP, ease, impactAt, megaText, C3D} from './kit';

export type CardRef = {img: string; art: string; name: string};
type Counted = {card: CardRef; n: number};
export type VoiceLine = {file: string; scene: string; dur: number; cue?: string | null; at?: 'start' | 'end'; lead?: number};
export type Fact = {small: string; big?: string | null; bigSize?: number; lines?: number; stamp: string; stampSize?: number; proof: string; card: CardRef; tone?: 'ban' | 'gold'};
export type Props = {
  chip: string; credit: string; deckName: string;
  hook: Fact;
  fact?: Fact | null;
  result: {stamp: string; event: string; players: number; when: string};
  engine: {title: string; label: string; cards: Counted[]};
  list: {main: Counted[]; extra: Counted[]; mainCount: number; extraCount: number; header?: string};
  cost: {title: string; rows: (Counted & {each: number})[]; total: number; note: string; flag?: {i: number; text: string} | null};
  end: {name: string; line: string; card: CardRef; kicker: string; lines?: number};
  room?: string | null; voice?: VoiceLine[];
  sfx: {whoosh: string; hit: string; pop: string; stamp: string; ding: string; cash?: {small: string; mid: string; big: string}};
  aspect?: number; // card width/height: Yu-Gi-Oh 0.686, One Piece 0.716
  debugSafe?: boolean;
};
let AR = 0.686;

// ---------- timeline (30 fps) ----------
const BASE = {hook: 105, fact: 70, result: 90, engine: 150, cost: 270, list: 120, end: 120};
const MIN_VOICED = {hook: 75, fact: 70, result: 70, engine: 105, cost: 210, list: 90, end: 90};
type SceneKey = keyof typeof BASE;
const ORDER: SceneKey[] = ['hook', 'fact', 'result', 'engine', 'cost', 'list', 'end'];
const WHIP = 6, COUNT = 28;
const DEFAULT_CUE: Record<string, number> = {
  hookSlam: 4, hookStamp: 40, factStamp: 10, costHead: 6, resStamp: 10, engine0: 14, engine1: 34, engine2: 54,
  listMain: 6, listExtra: 100, cost0: 14, cost1: 60, cost2: 100, costTotal: 150, endSlam: 8,
};
const VO_IN = 8, GAP = 9, TAIL = 20, END_HOLD = 40;

const tl = (p: Props) => {
  const LENS = {...BASE} as Record<SceneKey, number>;
  const CUE = {...DEFAULT_CUE};
  const local: {file: string; scene: SceneKey; at: number}[] = [];
  if (p.voice?.length) {
    for (const k of ORDER) {
      let t = VO_IN;
      for (const l of p.voice.filter((v) => v.scene === k)) {
        let start = t + (l.lead || 0);
        const len = Math.ceil(l.dur * FPS);
        // the main-deck grid needs time on screen before the extra deck swaps in
        if (l.cue === 'listExtra') start = Math.max(start, CUE.listMain + 96);
        local.push({file: l.file, scene: k, at: start});
        if (l.cue) CUE[l.cue] = l.at === 'end' ? start + len - 6 : start;
        if (l.cue === 'hookStamp') CUE[l.cue] = Math.min(CUE[l.cue], start + 54); // the hook's stamp always lands by ~2 s
        t = start + len + GAP;
      }
      LENS[k] = Math.max(MIN_VOICED[k], t - GAP + (k === 'end' ? END_HOLD : TAIL));
      if (k === 'list' && p.list.extra.length) LENS[k] = Math.max(LENS[k], CUE.listExtra + 80);
      if (k === 'cost') LENS[k] = Math.max(LENS[k], CUE.costTotal + COUNT + 40);
    }
  }
  if (!p.fact) LENS.fact = 0;
  const START = ORDER.reduce((a, k, i) => ({...a, [k]: i ? a[ORDER[i - 1]] + LENS[ORDER[i - 1]] : 0}), {} as Record<SceneKey, number>);
  const TOTAL = START.end + LENS.end;
  return {LENS, START, TOTAL, CUE, vo: local.map((v) => ({file: v.file, from: START[v.scene] + v.at}))};
};

const whip = (f: number, len: number, first: boolean, last: boolean): React.CSSProperties => {
  let x = 0;
  if (!first && f < 0) x = ease(f, -WHIP, 0, 1080, 0, Easing.out(Easing.quad));
  if (!last && f >= len - WHIP) x = ease(f, len - WHIP, len, 0, -1080, Easing.in(Easing.quad));
  return {transform: `translateX(${x}px)`};
};
const pop = (f: number, at: number, damping = 12) => (f < at ? 0 : spring({frame: f - at, fps: FPS, config: {damping, stiffness: 200}}));
const slam = (f: number, at: number): React.CSSProperties => ({
  transform: `scale(${ease(f, at, at + 7, 1.7, 1, Easing.out(Easing.back(1.6)))})`, opacity: f >= at ? ease(f, at, at + 4, 0, 1) : 0,
});
const money = (v: number, dec = 2) => '$' + v.toLocaleString('en-US', {minimumFractionDigits: dec, maximumFractionDigits: dec});
const short = (name: string) => name.replace(/^Mulcharmy /, '').replace(/ the .*$/, '').replace(/ Power Patron$/, '');

// ---------- small parts ----------
const Head: React.FC<{text: string; f: number; at?: number; size?: number; color?: string; top?: number}> = (
  {text, f, at = 4, size = 92, color = HYPE, top = SAFE.y + 92},
) => (
  <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top, textAlign: 'center', fontSize: size, lineHeight: 1, textWrap: 'balance' as any, ...megaText(color), ...slam(f, at)}}>{text}</div>
);
const Chip: React.FC<{text: string; color: string; s?: number; size?: number; tilt?: number; fg?: string}> = ({text, color, s = 1, size = 44, tilt = -3, fg = '#fff'}) => (
  <div style={{display: 'inline-block', fontFamily: FONT, fontSize: size, letterSpacing: 2, color: fg, background: color, textTransform: 'uppercase',
    padding: '10px 24px 4px', border: '5px solid #000', borderRadius: 12, boxShadow: '7px 7px 0 #000', WebkitTextStroke: fg === '#fff' ? '2px #000' : undefined,
    paintOrder: 'stroke fill', transform: `scale(${s}) rotate(${tilt}deg)`, opacity: s > 0.01 ? 1 : 0, whiteSpace: 'nowrap'}}>{text}</div>
);
const Badge: React.FC<{n: number; size: number}> = ({n, size}) => (
  <div style={{display: 'inline-block', fontFamily: FONT, fontSize: size, lineHeight: 1, color: HYPE, background: '#000', border: `${Math.max(3, size / 14)}px solid ${HYPE}`,
    borderRadius: size * 0.28, padding: `${size * 0.12}px ${size * 0.22}px ${size * 0.02}px`}}>{n}x</div>
);
// flat thumbnail (no filters, no 3D)
const Thumb: React.FC<{c: Counted; w: number; s: number}> = ({c, w, s}) => (
  <div style={{position: 'relative', width: w, height: w / AR, transform: `scale(${s})`, opacity: s > 0.02 ? 1 : 0}}>
    <Img src={staticFile(c.card.img)} style={{display: 'block', width: w, height: w / AR, borderRadius: w * 0.04, boxShadow: '0 0 0 3px #000, 0 8px 18px rgba(0,0,0,.6)'}} />
    {c.n > 1 && <div style={{position: 'absolute', right: -6, bottom: -6}}><Badge n={c.n} size={Math.round(w * 0.26)} /></div>}
  </div>
);
const Stamp: React.FC<{text: string; f: number; at: number; color?: string; size?: number}> = ({text, f, at, color = HYPE, size = 120}) => (
  <div style={{fontFamily: FONT, fontSize: size, lineHeight: 1, letterSpacing: 4, color, padding: '14px 30px 4px', border: `10px solid ${color}`, borderRadius: 18,
    background: 'rgba(5,8,14,.55)', boxShadow: `0 0 50px ${color}88, inset 0 0 30px ${color}55`, whiteSpace: 'nowrap',
    transform: `scale(${ease(f, at, at + 6, 2.4, 1, Easing.out(Easing.quad))}) rotate(-8deg)`, opacity: f >= at ? 1 : 0}}>{text}</div>
);

// ---------- scenes ----------
// Bottom edge for big cards: 25 px above the safe box, so a tilted / swaying card never leaves it.
const CARD_BOTTOM = 1415;
const Proof: React.FC<{text: string; s: number; color?: string}> = ({text, s, color = DOWN}) => (
  <div style={{display: 'inline-block', fontFamily: BODY, fontWeight: 700, fontSize: 30, color: '#fff', background: 'rgba(5,8,14,.86)', border: `3px solid ${color}`,
    borderRadius: 10, padding: '8px 18px', transform: `scale(${s})`, opacity: s > 0.02 ? 1 : 0, whiteSpace: 'nowrap', textShadow: '0 2px 4px #000'}}>{text}</div>
);
// One standout fact: headline at the top, the card as big as the box allows, a stamp across it, the source + date under it.
const FactCard: React.FC<{f: number; fact: Fact; slamAt: number; stampAt: number; move?: 'flip'}> = ({f, fact, slamAt, stampAt, move}) => {
  const ban = fact.tone !== 'gold';
  const col = ban ? DOWN : HYPE;
  const {x, y, flash} = impactAt(f, [[slamAt + 4, 0.7], [stampAt + 4, 1]]);
  const cardIn = ease(f, 0, 12, 300, 0, Easing.out(Easing.back(1.2)));
  const red = ban && f >= stampAt ? ease(f, stampAt, stampAt + 8, 0, 1) : 0;
  const bigSize = fact.bigSize ?? 124, lines = fact.big ? (fact.lines ?? 1) : 0;
  const textBottom = SAFE.y + 92 + 58 + (lines ? 8 + bigSize * lines : 0);
  const top = textBottom + 24;
  const h = Math.min(930, CARD_BOTTOM - top);
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <div style={{position: 'absolute', left: 0, width: 980, top: top + cardIn, display: 'flex', justifyContent: 'center'}}>
        <HoloCard img={fact.card.img} name={fact.card.name} h={h} color={red > 0.5 ? DOWN : ban ? '#7fd0ff' : HYPE} ry={-8 + Math.sin(f / 18) * 3} rz={-3} tone={red * 0.6} move={move} />
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: SAFE.y + 92, textAlign: 'center'}}>
        <div style={{fontSize: 58, lineHeight: 1, ...megaText('#2a8cff'), ...slam(f, 1)}}>{fact.small}</div>
        {fact.big && <div style={{fontSize: bigSize, lineHeight: 1, marginTop: 8, textWrap: 'balance' as any, ...megaText(col), ...slam(f, slamAt)}}>{fact.big}</div>}
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: top + h * 0.36, display: 'flex', justifyContent: 'center'}}>
        <Stamp text={fact.stamp} f={f} at={stampAt} color={col} size={fact.stampSize ?? 124} />
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1378, textAlign: 'center'}}><Proof text={fact.proof} s={pop(f, stampAt + 8)} color={col} /></div>
      <Flash opacity={flash} color={col} />
    </AbsoluteFill>
  );
};
const Hook: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const {CUE} = tl(p);
  return <FactCard f={f} fact={p.hook} slamAt={CUE.hookSlam} stampAt={CUE.hookStamp} move="flip" />;
};
const FactScene: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const {CUE} = tl(p);
  return p.fact ? <FactCard f={f} fact={p.fact} slamAt={2} stampAt={CUE.factStamp} /> : null;
};

const Result: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const {CUE} = tl(p);
  const {x, y, flash} = impactAt(f, [[CUE.resStamp + 4, 1]]);
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 430, display: 'flex', justifyContent: 'center'}}>
        <Stamp text={p.result.stamp} f={f} at={CUE.resStamp} size={130} />
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 700, textAlign: 'center', fontSize: 104, lineHeight: 1.02, textWrap: 'balance' as any,
        ...megaText('#2a8cff'), ...slam(f, CUE.resStamp + 10)}}>{p.result.event}</div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1010, display: 'flex', justifyContent: 'center', gap: 26}}>
        {p.result.players > 0 && <Chip text={`${p.result.players} PLAYERS`} color={UP} s={pop(f, CUE.resStamp + 18)} />}
        {p.result.when && <Chip text={p.result.when} color="#2a8cff" s={pop(f, CUE.resStamp + 24)} tilt={3} />}
      </div>
      <div style={{position: 'absolute', left: 0, width: 980, top: 1110, display: 'flex', justifyContent: 'center', transform: `translateY(${(1 - pop(f, CUE.resStamp + 30, 14)) * 500}px)`}}>
        <HoloCard img={p.engine.cards[0].card.img} name={p.engine.cards[0].card.name} h={300} color={HYPE} ry={0} rz={-5} glow={90} />
      </div>
      <Flash opacity={flash} color={HYPE} />
    </AbsoluteFill>
  );
};

// Engine: every key card gets the screen to itself, big, when the voice names it; the ones already named wait as
// small cards in the side margins (left, then right). The screen changes with every line.
const Engine: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const {CUE} = tl(p);
  const cs = p.engine.cards.slice(0, 3), n = cs.length;
  const cues = [CUE.engine0, CUE.engine1, CUE.engine2].slice(0, n);
  let cur = 0;
  cues.forEach((c, i) => { if (f >= c - 2) cur = i; });
  const top = p.engine.label ? 590 : 515, h = 1255 - top, miniW = 128;
  const side = [SAFE.x + 4, SAFE.x + SAFE.w - miniW - 4];
  const c = cs[cur];
  const s = pop(f, cues[cur] - 2, 11);
  return (
    <AbsoluteFill>
      <div style={{position: 'absolute', inset: 0, zIndex: 3}}><Head text={p.engine.title} f={f} /></div>
      {p.engine.label && <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 492, textAlign: 'center', zIndex: 3}}>
        <Chip text={p.engine.label} color="#7a4dff" s={pop(f, 8)} size={40} />
      </div>}
      {cs.map((m, i) => i < cur && i < 2 && (
        <div key={`m${i}`} style={{position: 'absolute', left: side[i], top: top + 60, zIndex: 1}}>
          <Thumb c={m} w={miniW} s={pop(f, cues[i + 1] + 2, 12)} />
        </div>
      ))}
      <div style={{position: 'absolute', left: 0, width: 980, top, display: 'flex', justifyContent: 'center', opacity: s > 0.02 ? 1 : 0,
        transform: `translateY(${(1 - s) * 360}px) scale(${0.7 + 0.3 * s})`, zIndex: 2}}>
        <div style={{position: 'relative'}}>
          <HoloCard key={c.card.img} img={c.card.img} name={c.card.name} h={h} color="#7fd0ff" ry={-6 + Math.sin(f / 20) * 3} rz={cur % 2 ? 3 : -3} glow={90} />
          <div style={{position: 'absolute', right: -18, top: -24, transform: `scale(${pop(f, cues[cur] + 6, 9)})`}}><Badge n={c.n} size={78} /></div>
        </div>
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1275, textAlign: 'center', fontFamily: FONT, fontSize: 46, lineHeight: 1.05, color: '#fff',
        textTransform: 'uppercase', WebkitTextStroke: '3px #000', paintOrder: 'stroke fill', textShadow: '0 4px 0 #000', textWrap: 'balance' as any,
        ...slam(f, cues[cur])}}>{c.card.name}</div>
    </AbsoluteFill>
  );
};

// grid columns: the fewest (= biggest cards) that still fit the safe box
const gridCols = (n: number, top: number) => {
  for (let cols = 4; cols <= 9; cols++) {
    const w = (SAFE.w - 12 * (cols - 1)) / cols, h = w / AR;
    if (Math.ceil(n / cols) * (h + 12) - 12 <= 1430 - top) return cols;
  }
  return 9;
};
const Grid: React.FC<{items: Counted[]; cols: number; f: number; at: number; top: number}> = ({items, cols, f, at, top}) => {
  const gap = 12, w = (SAFE.w - gap * (cols - 1)) / cols, h = w / AR;
  return (
    <>
      {items.map((c, i) => (
        <div key={i} style={{position: 'absolute', top: top + Math.floor(i / cols) * (h + gap),
          // an unfinished last row is centered
          left: SAFE.x + (i % cols) * (w + gap) + (Math.floor(i / cols) === Math.floor((items.length - 1) / cols) ? (cols - 1 - ((items.length - 1) % cols)) * (w + gap) / 2 : 0)}}>
          <Thumb c={c} w={w} s={pop(f, at + i * 1.5, 13)} />
        </div>
      ))}
    </>
  );
};

const List: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const {CUE} = tl(p);
  const swap = p.list.extra.length === 0 ? 0 : ease(f, CUE.listExtra - 6, CUE.listExtra, 0, 1, Easing.in(Easing.quad));
  const showExtra = p.list.extra.length > 0 && f >= CUE.listExtra;
  const L = p.list;
  return (
    <AbsoluteFill>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: SAFE.y + 92, textAlign: 'center', fontSize: 78, lineHeight: 1,
        ...megaText(showExtra ? '#7a4dff' : HYPE), ...slam(f, showExtra ? CUE.listExtra : CUE.listMain)}}>
        {showExtra ? `EXTRA DECK · ${L.extraCount}` : (L.header || `MAIN DECK · ${L.mainCount}`)}
      </div>
      {!showExtra && <div style={{position: 'absolute', inset: 0, transform: `translateX(${-swap * 1080}px)`}}>
        <Grid items={L.main} cols={gridCols(L.main.length, 478)} f={f} at={CUE.listMain + 4} top={478} />
      </div>}
      {showExtra && <Grid items={L.extra} cols={gridCols(L.extra.length, 500)} f={f} at={CUE.listExtra + 2} top={500} />}
    </AbsoluteFill>
  );
};

// THE TWIST: the priciest cards count up with the cash counter; the twist row (flag) lands last with its chip.
const Cost: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const {CUE} = tl(p);
  const cues = [CUE.cost0, CUE.cost1, CUE.cost2];
  const C = p.cost;
  const tot = f < CUE.costTotal ? 0 : C.total * ease(f, CUE.costTotal, CUE.costTotal + COUNT, 0, 1, Easing.in(Easing.quad));
  const landed = f >= CUE.costTotal + COUNT;
  const fl = C.flag ?? null;
  const {x, y, flash} = impactAt(f, [[cues[Math.min(2, C.rows.length - 1)] + COUNT, 1], [CUE.costTotal + COUNT, 0.7]]);
  const RH = 205, RW = RH * AR;
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <Head text={C.title} f={f} at={CUE.costHead} color={DOWN} />
      {C.rows.map((r, i) => {
        const at = cues[i], s = pop(f, at - 6, 14), line = r.n * r.each;
        const v = f < at ? 0 : line * ease(f, at, at + COUNT, 0, 1, Easing.in(Easing.quad));
        const done = f >= at + COUNT;
        const flagged = fl && fl.i === i;
        return (
          <div key={i} style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 505 + i * 212, height: RH, opacity: Math.min(1, s * 1.5),
            transform: `translateX(${(1 - s) * -320}px)`}}>
            <Img src={staticFile(r.card.img)} style={{position: 'absolute', left: 0, top: 0, height: RH, width: RW, borderRadius: 9,
              boxShadow: flagged && done ? `0 0 0 4px ${DOWN}, 0 0 30px ${DOWN}` : '0 0 0 3px #000, 0 8px 18px rgba(0,0,0,.6)', filter: 'saturate(1.15) contrast(1.06)'}} />
            <div style={{position: 'absolute', left: RW + 22, top: 22, width: 360}}>
              <Badge n={r.n} size={44} />
              <div style={{marginTop: 10, fontFamily: FONT, fontSize: 36, lineHeight: 1.05, color: '#fff', textTransform: 'uppercase', WebkitTextStroke: '3px #000',
                paintOrder: 'stroke fill', textShadow: '0 3px 0 #000'}}>{short(r.card.name)}</div>
              <div style={{marginTop: 6, fontFamily: BODY, fontWeight: 700, fontSize: 24, color: 'rgba(255,255,255,.85)', textShadow: '0 2px 6px #000'}}>{money(r.each)} each</div>
            </div>
            {flagged && <div style={{position: 'absolute', right: 0, top: -28}}><Chip text={fl!.text} color={DOWN} size={30} s={pop(f, at + COUNT + 2)} tilt={4} /></div>}
            <div style={{position: 'absolute', right: 0, top: 50, fontFamily: FONT, fontSize: 86, lineHeight: 1, color: done ? (flagged ? DOWN : HYPE) : '#fff',
              WebkitTextStroke: '6px #000', paintOrder: 'stroke fill', textShadow: '0 6px 18px rgba(0,0,0,.7)',
              transform: `scale(${done ? ease(f, at + COUNT, at + COUNT + 8, 1.25, 1, Easing.out(Easing.back(2))) : 1})`, transformOrigin: '100% 50%'}}>{money(v)}</div>
          </div>
        );
      })}
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1150, textAlign: 'center', opacity: f >= CUE.costTotal - 4 ? 1 : 0,
        transform: `scale(${pop(f, CUE.costTotal - 4, 12)})`}}>
        <div style={{display: 'inline-block', fontFamily: FONT, fontSize: 40, letterSpacing: 3, color: '#000', background: HYPE, border: '5px solid #000',
          borderBottom: 'none', borderRadius: '12px 12px 0 0', padding: '6px 22px 2px'}}>WHOLE DECK</div>
        <div style={{fontFamily: FONT, fontSize: 140, lineHeight: 1, color: '#000', background: '#fff', border: '7px solid #000', borderRadius: 16,
          padding: '12px 40px 4px', boxShadow: landed ? `10px 10px 0 #000, 0 0 70px ${HYPE}` : '10px 10px 0 #000', display: 'inline-block'}}>{money(tot)}</div>
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1400, textAlign: 'center', fontFamily: BODY, fontWeight: 700, fontSize: 24,
        color: 'rgba(255,255,255,.8)', textShadow: '0 2px 6px #000', opacity: ease(f, 10, 20, 0, 1)}}>{C.note}</div>
      <Flash opacity={flash * 0.8} color={HYPE} />
    </AbsoluteFill>
  );
};

const End: React.FC<{p: Props; f: number}> = ({p, f}) => {
  const {CUE} = tl(p);
  const {x, y, flash} = impactAt(f, [[CUE.endSlam + 4, 0.8]]);
  const mvp = [...p.list.main, ...p.list.extra].find((c) => c.card.img === p.end.card.img)?.n ?? 1;
  const lines = p.end.lines ?? 2;
  const top = SAFE.y + 92 + 104 * lines + 22 + 70 + 26;
  const h = CARD_BOTTOM - top;
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <div style={{position: 'absolute', left: 0, width: 980, top, display: 'flex', justifyContent: 'center', transform: `scale(${ease(f, 0, 20, 0.85, 1)})`, transformOrigin: '50% 100%'}}>
        <div style={{position: 'relative'}}>
          <HoloCard img={p.end.card.img} name={p.end.card.name} h={h} color={HYPE} ry={-10 + Math.sin(f / 20) * 4} rz={3} move="spin" />
          {mvp > 1 && <div style={{position: 'absolute', right: -24, bottom: 40, transform: `scale(${pop(f, CUE.endSlam + 14, 9)})`}}><Badge n={mvp} size={80} /></div>}
        </div>
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: SAFE.y + 92, textAlign: 'center'}}>
        <div style={{fontSize: 104, lineHeight: 1, textWrap: 'balance' as any, ...megaText(HYPE), ...slam(f, CUE.endSlam)}}>{p.end.name}</div>
        <div style={{marginTop: 22, display: 'flex', justifyContent: 'center', gap: 20, flexWrap: 'nowrap'}}>
          <Chip text={p.end.line} color={UP} s={pop(f, CUE.endSlam + 6)} size={34} />
          <Chip text={p.end.kicker} color="#000" fg={HYPE} s={pop(f, CUE.endSlam + 22)} size={34} tilt={3} />
        </div>
      </div>
      <Flash opacity={flash * 0.6} />
    </AbsoluteFill>
  );
};

// ---------- the reel ----------
const SCENES: Record<SceneKey, {art: (p: Props) => string; color: string; spin: number; C: React.FC<{p: Props; f: number}>}> = {
  hook: {art: (p) => p.hook.card.art, color: DOWN, spin: 0, C: Hook},
  fact: {art: (p) => (p.fact ?? p.hook).card.art, color: DOWN, spin: 10, C: FactScene},
  result: {art: (p) => p.engine.cards[0].card.art, color: '#2a8cff', spin: 20, C: Result},
  engine: {art: (p) => p.engine.cards[0].card.art, color: '#7a4dff', spin: 40, C: Engine},
  list: {art: (p) => p.engine.cards[1]?.card.art ?? p.hook.card.art, color: '#2a8cff', spin: 60, C: List},
  cost: {art: (p) => p.cost.rows[p.cost.flag?.i ?? p.cost.rows.length - 1].card.art, color: UP, spin: 80, C: Cost},
  end: {art: (p) => p.end.card.art, color: HYPE, spin: 100, C: End},
};

const Scene: React.FC<{k: SceneKey; len: number; p: Props}> = ({k, len, p}) => {
  const first = k === ORDER[0], last = k === ORDER[ORDER.length - 1];
  const f = useCurrentFrame() - (first ? 0 : WHIP);
  const sc = SCENES[k];
  return (
    <AbsoluteFill style={whip(f, len, first, last)}>
      <HypeBg img={sc.art(p)} color={sc.color} spin={sc.spin} />
      <sc.C p={p} f={f} />
      <Legal text={p.credit} />
    </AbsoluteFill>
  );
};

const sfxCues = (p: Props): [string, number, number][] => {
  const {START, CUE} = tl(p);
  const s = p.sfx, c: [string, number, number][] = [];
  ORDER.forEach((k, i) => { if (i && (k !== 'fact' || p.fact)) c.push([s.whoosh, START[k] - 4, 0.5]); });
  c.push([s.hit, START.hook + CUE.hookSlam + 2, 0.5], [s.stamp, START.hook + CUE.hookStamp + 3, 1], ...(p.fact ? [[s.stamp, START.fact + CUE.factStamp + 3, 0.9] as [string, number, number]] : []));
  c.push([s.hit, START.cost + CUE.costHead + 2, 0.4]);
  c.push([s.stamp, START.result + CUE.resStamp + 3, 1], [s.pop, START.result + CUE.resStamp + 18, 0.5]);
  [CUE.engine0, CUE.engine1, CUE.engine2].slice(0, p.engine.cards.length).forEach((a) => c.push([s.pop, START.engine + a, 0.6]));
  c.push([s.whoosh, START.list + CUE.listMain, 0.35]);
  if (p.list.extra.length) c.push([s.whoosh, START.list + CUE.listExtra - 4, 0.45]);
  if (s.cash) {
    [CUE.cost0, CUE.cost1, CUE.cost2].slice(0, p.cost.rows.length).forEach((a, i) => {
      const v = p.cost.rows[i].n * p.cost.rows[i].each;
      c.push([v >= 20 ? s.cash!.mid : s.cash!.small, START.cost + a, v < 5 ? 0.28 : 0.5]); // lower and softer under ~$5
    });
    c.push([s.cash.big, START.cost + CUE.costTotal, 0.6]);
  }
  c.push([s.hit, START.cost + CUE.cost2 + COUNT, 0.6], [s.hit, START.cost + CUE.costTotal + COUNT, 0.5], [s.hit, START.end + CUE.endSlam + 4, 0.6]);
  return c;
};

export const Reel: React.FC<Props> = (p) => {
  C3D.m = (p as any).card3d || {}; // 3D cards from weekly/card3d.py
  AR = p.aspect ?? 0.686;
  const {LENS, START, TOTAL, vo} = tl(p);
  return (
    <AbsoluteFill style={{background: '#05080e'}}>
      {ORDER.map((k, i) => LENS[k] > 0 && (
        <Sequence key={k} from={i ? START[k] - WHIP : 0} durationInFrames={LENS[k] + (i ? WHIP : 0)}>
          <Scene k={k} len={LENS[k]} p={p} />
        </Sequence>
      ))}
      <Sequence from={0} durationInFrames={TOTAL}><TopRow left={p.chip} right="" color={HYPE} /></Sequence>
      {p.room && <Audio src={staticFile(p.room)} />}
      {vo.map((v, i) => <Sequence key={`v${i}`} from={v.from}><Audio src={staticFile(v.file)} volume={1} /></Sequence>)}
      {sfxCues(p).map(([src, at, vol], i) => <Sequence key={`s${i}`} from={Math.max(0, at)}><Audio src={staticFile(src)} volume={vol} /></Sequence>)}
      {p.debugSafe && <SafeBox />}
    </AbsoluteFill>
  );
};

const calc: CalculateMetadataFunction<Props> = async ({props}) => ({durationInFrames: tl(props).TOTAL});
export const Root: React.FC = () => (
  <Composition id="DeckList" component={Reel} fps={FPS} width={1080} height={1920} durationInFrames={900} defaultProps={{} as Props} calculateMetadata={calc} />
);
