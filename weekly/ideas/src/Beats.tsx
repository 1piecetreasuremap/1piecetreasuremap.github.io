// "Beats" reel: a list of scenes from the episode JSON, each one a building block in the Hype look.
// Used by the weekly idea series (4 Rules, Weekend Events, Holos Under $5, Starter Cards After Launch).
// Scene types: hook, card (big card + optional price tag or THEN/NOW + % banner), rule (wrong -> right play),
// event (event card: dates, where, decks, prizes), recap (rows). Scenes stretch to fit their voice lines and
// each line's cue puts a reveal on its words. Flat 2D cards only, no CSS-filter parents, no 3D, no whole-scene blur.
import React from 'react';
import {AbsoluteFill, Audio, CalculateMetadataFunction, Easing, Img, Sequence, spring, staticFile, useCurrentFrame} from 'remotion';
import {BODY, DOWN, FONT, FPS, Flash, HYPE, HoloCard, HypeBg, Legal, SAFE, SafeBox, TopRow, UP, ease, impactAt, megaText, C3D} from './kit';

type Card = {img: string; name: string; aspect?: number};
type ChipT = {t: string; c?: string; fg?: string};
type Money = {v: number; date: string};
type Base = {id: string; bg: string; color: string; min?: number};
export type Scene = Base & (
  | {type: 'hook'; small: string; big: string[]; sub?: string; cards: Card[]}
  | {type: 'card'; kicker?: string; card: Card; label: string; chips?: ChipT[];
     price?: Money & {tier: 'small' | 'mid' | 'big'; label?: string};
     thenNow?: {then: Money; now: Money; pct: number; tier: 'small' | 'mid' | 'big'}; note?: string}
  | {type: 'rule'; n: string; title: string; cards: Card[]; wrong: string; right: string; source: string}
  | {type: 'event'; kicker: string; title: string; chips: ChipT[]; cards: Card[]; big?: string[]; prizeTitle: string; prizes: ChipT[]; note?: string}
  | {type: 'duel'; turn: string; title: string; players: [string, string]; lp: [number, number]; lpTo: [number, number]; side: 0 | 1;
     cards: Card[]; chips: ChipT[]; stat?: string; note?: string}
  | {type: 'recap'; title: string; rows: {img?: string; big: string; small?: string; color?: string}[]; note?: string}
);
type VoiceLine = {file: string; scene: string; dur: number; cue?: string | null; at?: 'start' | 'end'};
export type Props = {
  chip: string; tag?: string; source: string; credit: string; scenes: Scene[];
  room?: string | null; voice?: VoiceLine[];
  sfx: {whoosh: string; hit: string; pop: string; stamp: string; ding: string; buzz: string; cash: {small: string; mid: string; big: string}};
  cashVol?: number; debugSafe?: boolean;
};

const WHIP = 6, VO_IN = 10, GAP = 9; // VO_IN: the whoosh (at START-10, 0.45 s) is over before the first word
const MIN: Record<string, number> = {hook: 80, card: 80, rule: 130, event: 140, recap: 120, duel: 110};
const COUNT = 28; // frames a price counts up (matches the cash-counter sound)

const tl = (p: Props) => {
  const LENS: Record<string, number> = {}, START: Record<string, number> = {}, cue: Record<string, number> = {};
  const vo: {file: string; from: number}[] = [];
  let at = 0;
  p.scenes.forEach((s, i) => {
    let t = i === 0 ? 4 : VO_IN;
    for (const l of (p.voice || []).filter((v) => v.scene === s.id)) {
      const len = Math.ceil(l.dur * FPS);
      vo.push({file: l.file, from: at + t});
      if (l.cue) cue[`${s.id}.${l.cue}`] = l.at === 'end' ? t + len - 2 : t;
      t += len + GAP;
    }
    const last = i === p.scenes.length - 1;
    LENS[s.id] = Math.max(s.min || MIN[s.type], t - GAP + (last ? 40 : 12));
    START[s.id] = at;
    at += LENS[s.id];
  });
  return {LENS, START, TOTAL: at, vo, cue};
};
const C = (p: Props, s: Scene, k: string, d: number) => tl(p).cue[`${s.id}.${k}`] ?? d;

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
const money = (v: number) => '$' + v.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});

const Chip: React.FC<{text: string; color?: string; s?: number; size?: number; tilt?: number; fg?: string}> = ({text, color = HYPE, s = 1, size = 44, tilt = -3, fg = '#000'}) => (
  <div style={{display: 'inline-block', fontFamily: FONT, fontSize: size, letterSpacing: 2, color: fg, background: color, textTransform: 'uppercase',
    padding: '10px 22px 4px', border: '5px solid #000', borderRadius: 12, boxShadow: '6px 6px 0 #000', WebkitTextStroke: fg === '#fff' ? '2px #000' : undefined,
    paintOrder: 'stroke fill', transform: `scale(${s}) rotate(${tilt}deg)`, opacity: s > 0.01 ? 1 : 0, whiteSpace: 'nowrap'}}>{text}</div>
);
const fitSize = (text: string, width: number, max: number, k = 0.5) => Math.min(max, Math.floor(width / (Math.max(4, text.length) * k)));

// ---------- hook ----------
const Hook: React.FC<{p: Props; s: Extract<Scene, {type: 'hook'}>; f: number}> = ({p, s, f}) => {
  const big = C(p, s, 'big', 6);
  const {x, y, flash} = impactAt(f, [[big + 4, 1]]);
  const n = s.cards.length;
  const h = n === 1 ? 620 : n <= 3 ? 520 : 440, span = n <= 3 ? 16 : 17, R = 900;
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      {s.cards.map((c, i) => {
        const a = n === 1 ? 0 : -span + (2 * span * i) / (n - 1);
        const q = pop(f, 10 + i * 3, 13);
        const rad = (a * Math.PI) / 180, cx = SAFE.cx + R * Math.sin(rad), cy = 1215 + R * (1 - Math.cos(rad)) * 0.6;
        const w = h * (c.aspect || 0.7);
        return (
          <div key={i} style={{position: 'absolute', left: cx - w / 2, top: cy - h / 2 + (1 - q) * 600, opacity: q > 0.02 ? 1 : 0,
            transform: `rotate(${a + Math.sin((f + i * 9) / 24) * 1.2}deg)`, zIndex: i === Math.floor(n / 2) ? 20 : i}}>
            <HoloCard img={c.img} name={c.name} h={h} color={s.color} ry={0} rz={0} glow={60} />
          </div>
        );
      })}
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 392, textAlign: 'center', zIndex: 50}}>
        <Chip text={s.small} color={HYPE} size={48} tilt={-2} s={1} />
        {s.big.map((l, i) => (
          <div key={i} style={{fontSize: fitSize(l, SAFE.w, i === s.big.length - 1 ? 150 : 120, 0.47), lineHeight: 1, marginTop: 8,
            ...megaText(i === s.big.length - 1 ? DOWN : '#2a8cff'), ...slam(f, big + i * 4, 1.6)}}>{l}</div>
        ))}
        {s.sub && <div style={{marginTop: 14, fontFamily: BODY, fontWeight: 700, fontSize: 34, color: '#fff', textShadow: '0 2px 8px #000, 0 0 3px #000',
          opacity: ease(f, big + 12, big + 20, 0, 1)}}>{s.sub}</div>}
      </div>
      <Flash opacity={flash * 0.7} color={HYPE} />
    </AbsoluteFill>
  );
};

// ---------- price tag (counts up with the cash counter) ----------
const PriceTag: React.FC<{f: number; at: number; v: number; label: string; date: string; color: string; size?: number}> = ({f, at, v, label, date, color, size = 108}) => {
  const prog = ease(f, at, at + COUNT, 0, 1, Easing.in(Easing.quad));
  const land = f >= at + COUNT ? ease(f, at + COUNT, at + COUNT + 8, 1.3, 1, Easing.out(Easing.back(2))) : 1;
  const inS = pop(f, at - 4, 13);
  return (
    <div style={{display: 'inline-block', transform: `scale(${inS}) rotate(-4deg)`, opacity: inS > 0.02 ? 1 : 0, background: '#0b0f17', border: `6px solid ${color}`,
      borderRadius: 22, padding: '12px 28px 10px', boxShadow: `8px 8px 0 #000, 0 0 50px ${color}88`, textAlign: 'center'}}>
      <div style={{fontFamily: FONT, fontSize: 34, letterSpacing: 3, color, lineHeight: 1}}>{label}</div>
      <div style={{fontFamily: FONT, fontSize: size, lineHeight: 1.02, color: f >= at + COUNT ? color : '#fff', WebkitTextStroke: '5px #000', paintOrder: 'stroke fill',
        transform: `scale(${land})`}}>{money(f < at ? 0 : v * prog)}</div>
      <div style={{fontFamily: BODY, fontWeight: 700, fontSize: 24, color: 'rgba(255,255,255,.85)', lineHeight: 1.1}}>{date}</div>
    </div>
  );
};

// ---------- one card ----------
const CardScene: React.FC<{p: Props; s: Extract<Scene, {type: 'card'}>; f: number}> = ({p, s, f}) => {
  const nameAt = C(p, s, 'name', 8), priceAt = C(p, s, 'price', 30), pctAt = C(p, s, 'pct', priceAt + 40);
  const tn = s.thenNow;
  const up = tn ? tn.pct >= 0 : true;
  const tone = tn ? (up ? UP : DOWN) : s.color;
  const {x, y, flash} = impactAt(f, [[3, 0.7], ...(s.price ? [[priceAt + COUNT, 0.5] as [number, number]] : []), ...(tn ? [[pctAt, 0.9] as [number, number]] : [])]);
  const h = tn ? 540 : 800, cardTop = tn ? 430 : 430;
  const cardIn = pop(f, 0, 14);
  const labelSize = fitSize(s.label, SAFE.w, 62, 0.47);
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <div style={{position: 'absolute', left: 0, width: 980, top: cardTop, display: 'flex', justifyContent: 'center',
        transform: `translateX(${(1 - cardIn) * 700}px) translateY(${Math.sin(f / 20) * 6}px)`}}>
        <HoloCard img={s.card.img} name={s.card.name} h={h} color={tone} ry={-8 + Math.sin(f / 22) * 3} rz={s.id.length % 2 ? 3 : -3} glow={150} move="flip" />
      </div>
      {s.kicker && <div style={{position: 'absolute', left: SAFE.x - 6, top: 400, zIndex: 10, transform: 'rotate(-7deg)', transformOrigin: '0 50%'}}>
        <div style={{fontSize: 130, lineHeight: 1, ...megaText('#000'), color: HYPE, ...slam(f, 2, 2.2)}}>{s.kicker}</div>
      </div>}
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: cardTop + h + 20, textAlign: 'center', fontFamily: FONT, fontSize: labelSize,
        lineHeight: 1, color: '#fff', textTransform: 'uppercase', WebkitTextStroke: '5px #000', paintOrder: 'stroke fill',
        textShadow: `5px 5px 0 ${s.color}, 0 10px 30px rgba(0,0,0,.7)`, whiteSpace: 'nowrap', ...slam(f, nameAt, 1.3)}}>{s.label}</div>
      {s.chips && <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: cardTop + h + 30 + labelSize, display: 'flex', justifyContent: 'center', gap: 16}}>
        {s.chips.map((c, i) => <Chip key={i} text={c.t} color={c.c || HYPE} fg={c.fg || '#000'} size={38} s={pop(f, nameAt + 8 + i * 5)} tilt={i % 2 ? 3 : -3} />)}
      </div>}
      {s.price && <div style={{position: 'absolute', right: 1080 - (SAFE.x + SAFE.w) - 10, top: cardTop + h - 330, zIndex: 20}}>
        <PriceTag f={f} at={priceAt} v={s.price.v} label={s.price.label || 'PRICE'} date={s.price.date} color={HYPE} />
      </div>}
      {tn && <>
        <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: cardTop + h + labelSize + (s.chips ? 104 : 40), display: 'flex', justifyContent: 'space-between'}}>
          <div style={{transform: `scale(${pop(f, C(p, s, 'then', nameAt + 6))})`}}>
            <div style={{background: '#0b0f17', border: '5px solid #fff', borderRadius: 18, padding: '8px 24px 6px', boxShadow: '7px 7px 0 #000', textAlign: 'center', minWidth: 300}}>
              <div style={{fontFamily: FONT, fontSize: 34, letterSpacing: 3, color: 'rgba(255,255,255,.8)'}}>THEN</div>
              <div style={{fontFamily: FONT, fontSize: 84, lineHeight: 1, color: '#fff', WebkitTextStroke: '4px #000', paintOrder: 'stroke fill'}}>{money(tn.then.v)}</div>
              <div style={{fontFamily: BODY, fontWeight: 700, fontSize: 24, color: 'rgba(255,255,255,.85)'}}>{tn.then.date}</div>
            </div>
          </div>
          <div style={{fontFamily: FONT, fontSize: 90, color: '#fff', alignSelf: 'center', WebkitTextStroke: '4px #000', paintOrder: 'stroke fill', opacity: ease(f, priceAt - 6, priceAt, 0, 1)}}>→</div>
          <div style={{transform: `scale(${pop(f, priceAt - 4)})`}}>
            <div style={{background: '#0b0f17', border: `5px solid ${tone}`, borderRadius: 18, padding: '8px 24px 6px', boxShadow: `7px 7px 0 #000, 0 0 40px ${tone}88`, textAlign: 'center', minWidth: 300}}>
              <div style={{fontFamily: FONT, fontSize: 34, letterSpacing: 3, color: tone}}>NOW</div>
              <div style={{fontFamily: FONT, fontSize: 84, lineHeight: 1, color: f >= priceAt + COUNT ? tone : '#fff', WebkitTextStroke: '4px #000', paintOrder: 'stroke fill'}}>
                {money(f < priceAt ? tn.then.v : tn.then.v + (tn.now.v - tn.then.v) * ease(f, priceAt, priceAt + COUNT, 0, 1, Easing.in(Easing.quad)))}</div>
              <div style={{fontFamily: BODY, fontWeight: 700, fontSize: 24, color: 'rgba(255,255,255,.85)'}}>{tn.now.date}</div>
            </div>
          </div>
        </div>
        <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: cardTop + h + labelSize + (s.chips ? 104 : 40) + 172, display: 'flex', justifyContent: 'center', zIndex: 30}}>
          <div style={{fontFamily: FONT, fontSize: 96, lineHeight: 1, color: '#fff', background: tone, padding: '8px 40px 0', border: '6px solid #000', borderRadius: 20,
            boxShadow: `9px 9px 0 #000, 0 0 70px ${tone}`, WebkitTextStroke: '4px #000', paintOrder: 'stroke fill', ...slam(f, pctAt, 2)}}>
            {(tn.pct >= 0 ? '+' : '') + tn.pct.toFixed(0)}%
          </div>
        </div>
      </>}
      {s.note && <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1400, textAlign: 'center', fontFamily: BODY, fontWeight: 700, fontSize: 26,
        color: 'rgba(255,255,255,.9)', textShadow: '0 2px 8px #000, 0 0 3px #000', opacity: ease(f, nameAt + 10, nameAt + 18, 0, 1)}}>{s.note}</div>}
      <Flash opacity={flash * 0.5} color={tone} />
    </AbsoluteFill>
  );
};

// ---------- one rule: the mistake, then the right play ----------
const RuleScene: React.FC<{p: Props; s: Extract<Scene, {type: 'rule'}>; f: number}> = ({p, s, f}) => {
  const wrongAt = C(p, s, 'wrong', 20), rightAt = C(p, s, 'right', 70);
  const {x, y, flash} = impactAt(f, [[wrongAt + 3, 0.8], [rightAt + 3, 0.6]]);
  const n = s.cards.length, H = n === 1 ? 540 : 490, gap = 30;
  const asp = s.cards.map((c) => c.aspect || 0.686);
  const totalW = asp.reduce((a, b) => a + b * H, 0) + gap * (n - 1);
  let left = SAFE.cx - totalW / 2;
  const right = f >= rightAt;
  const titleSize = fitSize(s.title, SAFE.w, 92, 0.46);
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 386, textAlign: 'center'}}>
        <Chip text={s.n} color={DOWN} fg="#fff" size={50} s={pop(f, 1)} />
        <div style={{marginTop: 12, fontSize: titleSize, lineHeight: 1, ...megaText('#2a8cff'), ...slam(f, 4)}}>{s.title}</div>
      </div>
      {s.cards.map((c, i) => {
        const w = asp[i] * H, l = left; left += w + gap;
        const q = pop(f, 8 + i * 6, 13);
        return (
          <div key={i} style={{position: 'absolute', left: l, top: 610, transform: `translateY(${(1 - q) * 600}px) rotate(${(i - (n - 1) / 2) * 6}deg)`}}>
            <HoloCard img={c.img} name={c.name} h={H} color={right ? UP : f >= wrongAt ? DOWN : s.color} ry={0} rz={0} glow={90} tone={!right && f >= wrongAt ? 0.35 : 0} />
          </div>
        );
      })}
      {f >= wrongAt && !right && <div style={{position: 'absolute', left: SAFE.cx - 210, top: 760, zIndex: 20, transform: `scale(${ease(f, wrongAt, wrongAt + 6, 2.4, 1)}) rotate(-12deg)`}}>
        <div style={{fontFamily: FONT, fontSize: 130, lineHeight: 1, letterSpacing: 4, color: DOWN, padding: '14px 30px 4px', border: `10px solid ${DOWN}`, borderRadius: 18,
          background: 'rgba(5,8,14,.6)', boxShadow: `0 0 50px ${DOWN}88`}}>✗ WRONG</div>
      </div>}
      <div style={{position: 'absolute', left: SAFE.x - 10, width: SAFE.w + 20, top: 1140, zIndex: 25}}>
        {[{on: f >= wrongAt && !right, t: s.wrong, c: DOWN, k: '✗ MOST PLAYERS', at: wrongAt}, {on: right, t: s.right, c: UP, k: '✓ THE RULE', at: rightAt}].filter((b) => b.on).map((b, i) => (
          <div key={i} style={{background: '#0b0f17', border: `6px solid ${b.c}`, borderRadius: 20, padding: '14px 26px 16px', boxShadow: `8px 8px 0 #000, 0 0 40px ${b.c}66`,
            transform: `scale(${pop(f, b.at, 13)})`, transformOrigin: '50% 0'}}>
            <div style={{fontFamily: FONT, fontSize: 36, letterSpacing: 3, color: b.c, lineHeight: 1.1}}>{b.k}</div>
            <div style={{fontFamily: BODY, fontWeight: 700, fontSize: 40, lineHeight: 1.16, color: '#fff'}}>{b.t}</div>
          </div>
        ))}
      </div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1412, textAlign: 'center', fontFamily: BODY, fontWeight: 700, fontSize: 24,
        color: 'rgba(255,255,255,.92)', textShadow: '0 2px 8px #000, 0 0 3px #000', opacity: ease(f, rightAt, rightAt + 8, 0, 1)}}>{s.source}</div>
      <Flash opacity={flash * 0.5} color={right ? UP : DOWN} />
    </AbsoluteFill>
  );
};

// ---------- one event ----------
const EventScene: React.FC<{p: Props; s: Extract<Scene, {type: 'event'}>; f: number}> = ({p, s, f}) => {
  const prizeAt = C(p, s, 'prizes', 60);
  const {x, y, flash} = impactAt(f, [[4, 0.8], [prizeAt + 3, 0.4]]);
  const n = s.cards.length, H = n === 0 ? 0 : n > 2 ? 380 : 470, gap = 26;
  const asp = s.cards.map((c) => c.aspect || 0.716);
  const totalW = asp.reduce((a, b) => a + b * H, 0) + gap * (n - 1);
  let left = SAFE.cx - totalW / 2;
  const titleSize = fitSize(s.title, SAFE.w, 86, 0.46);
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 384, textAlign: 'center'}}>
        <Chip text={s.kicker} color={HYPE} size={42} s={pop(f, 1)} />
        <div style={{marginTop: 10, fontSize: titleSize, lineHeight: 1.02, ...megaText(s.color), ...slam(f, 4)}}>{s.title}</div>
        <div style={{marginTop: 14, display: 'flex', justifyContent: 'center', gap: 14, flexWrap: 'wrap'}}>
          {s.chips.map((c, i) => <Chip key={i} text={c.t} color={c.c || '#fff'} fg={c.fg || '#000'} size={32} s={pop(f, 10 + i * 5)} tilt={i % 2 ? 2 : -2} />)}
        </div>
      </div>
      {s.cards.map((c, i) => {
        const w = asp[i] * H, l = left; left += w + gap;
        const q = pop(f, 12 + i * 5, 13);
        return (
          <div key={i} style={{position: 'absolute', left: l, top: 690, transform: `translateY(${(1 - q) * 600}px) rotate(${(i - (n - 1) / 2) * 5}deg)`}}>
            <HoloCard img={c.img} name={c.name} h={H} color={s.color} ry={0} rz={0} glow={80} />
          </div>
        );
      })}
      {!n && s.big && <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 690, textAlign: 'center'}}>
        {s.big.map((l, i) => <div key={i} style={{fontSize: fitSize(l, SAFE.w, 170, 0.47), lineHeight: 1, marginTop: 6, ...megaText(i ? DOWN : '#2a8cff'), ...slam(f, 14 + i * 5, 1.8)}}>{l}</div>)}
      </div>}
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: n ? 690 + H + 34 : s.big ? 1060 : 760, textAlign: 'center'}}>
        <div style={{fontFamily: FONT, fontSize: 40, letterSpacing: 3, color: HYPE, textShadow: '0 3px 0 #000', opacity: ease(f, prizeAt - 4, prizeAt + 2, 0, 1)}}>{s.prizeTitle}</div>
        <div style={{marginTop: 8, display: 'flex', justifyContent: 'center', gap: 12, flexWrap: 'wrap'}}>
          {s.prizes.map((c, i) => <div key={i} style={{marginTop: n ? 0 : 22}}><Chip text={c.t} color={c.c || UP} fg={c.fg || '#000'} size={n ? 34 : 40} s={pop(f, prizeAt + i * 5)} tilt={i % 2 ? 2 : -2} /></div>)}
        </div>
      </div>
      {s.note && <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1404, textAlign: 'center', fontFamily: BODY, fontWeight: 700, fontSize: 25,
        color: 'rgba(255,255,255,.92)', textShadow: '0 2px 8px #000, 0 0 3px #000', opacity: ease(f, 14, 22, 0, 1)}}>{s.note}</div>}
      <Flash opacity={flash * 0.5} color={s.color} />
    </AbsoluteFill>
  );
};

// ---------- one turn of a duel: both life points on top, the cards of the turn, the damage (idea 912312, 2026-12-31) ----------
const DuelScene: React.FC<{p: Props; s: Extract<Scene, {type: 'duel'}>; f: number}> = ({p, s, f}) => {
  const hitAt = C(p, s, 'hit', 55);
  const hurt = s.lpTo[0] < s.lp[0] || s.lpTo[1] < s.lp[1];
  const {x, y, flash} = impactAt(f, [[3, 0.5], ...(hurt ? [[hitAt, 1] as [number, number]] : [])]);
  const n = s.cards.length, H = n === 1 ? 600 : n === 2 ? 510 : 370, gap = 24;
  const asp = s.cards.map((c) => c.aspect || 0.686);
  const totalW = asp.reduce((a, b) => a + b * H, 0) + gap * (n - 1);
  let left = SAFE.cx - totalW / 2;
  const top = 640 + (600 - H) / 2;
  return (
    <AbsoluteFill style={{transform: `translate(${x}px, ${y}px)`}}>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 402, display: 'flex', gap: 16}}>
        {[0, 1].map((i) => {
          const v = Math.round(ease(f, hitAt, hitAt + 22, s.lp[i], s.lpTo[i])), low = v < 3000, c = v === 0 ? DOWN : low ? DOWN : i === s.side ? HYPE : '#fff';
          return (
            <div key={i} style={{flex: 1, background: '#0b0f17', border: `5px solid ${i === s.side ? HYPE : 'rgba(255,255,255,.5)'}`, borderRadius: 16, padding: '8px 16px 12px', boxShadow: '6px 6px 0 #000'}}>
              <div style={{fontFamily: FONT, fontSize: fitSize(s.players[i], 350, 30, 0.47), color: '#fff', textTransform: 'uppercase', whiteSpace: 'nowrap'}}>{s.players[i]}</div>
              <div style={{fontFamily: FONT, fontSize: 76, lineHeight: 1, color: c}}>{v}<span style={{fontSize: 34, marginLeft: 8, color: '#fff'}}>LP</span></div>
              <div style={{height: 12, borderRadius: 6, background: 'rgba(255,255,255,.18)', marginTop: 4}}>
                <div style={{height: 12, borderRadius: 6, width: `${Math.min(100, v / 80)}%`, background: low ? DOWN : UP}} />
              </div>
            </div>
          );
        })}
      </div>
      <div style={{position: 'absolute', left: SAFE.x, top: 574, zIndex: 30}}><Chip text={s.turn} size={36} s={pop(f, 1)} /></div>
      {s.cards.map((c, i) => {
        const w = asp[i] * H, l = left; left += w + gap;
        const q = n === 1 ? 1 : pop(f, 4 + i * 8, 13);   // a single card is there from the first frame
        return (
          <div key={i} style={{position: 'absolute', left: l, top, opacity: q > 0.02 ? 1 : 0, transform: `translateY(${(1 - q) * 500}px) rotate(${(i - (n - 1) / 2) * 4}deg)`}}>
            <HoloCard img={c.img} name={c.name} h={H} color={s.color} ry={0} rz={0} glow={80} />
          </div>
        );
      })}
      {s.stat && <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1090, textAlign: 'center', zIndex: 40, fontSize: 130, lineHeight: 1, ...megaText(DOWN), ...slam(f, 0, 1.4), opacity: 1}}>{s.stat}</div>}
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: s.stat ? 1246 : 1238, textAlign: 'center', fontSize: fitSize(s.title, SAFE.w, 70, 0.47), lineHeight: 1, ...megaText(s.color), ...slam(f, 4)}}>{s.title}</div>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1326, display: 'flex', justifyContent: 'center', gap: 14}}>
        {s.chips.map((c, i) => <Chip key={i} text={c.t} color={c.c || '#fff'} fg={c.fg || '#000'} size={30} s={pop(f, 14 + i * 8)} tilt={i % 2 ? 2 : -2} />)}
      </div>
      {s.note && <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1406, textAlign: 'center', fontFamily: BODY, fontWeight: 700, fontSize: 25,
        color: 'rgba(255,255,255,.92)', textShadow: '0 2px 8px #000, 0 0 3px #000'}}>{s.note}</div>}
      <Flash opacity={flash * 0.5} color={hurt && f >= hitAt ? DOWN : s.color} />
    </AbsoluteFill>
  );
};

// ---------- recap rows ----------
const Recap: React.FC<{p: Props; s: Extract<Scene, {type: 'recap'}>; f: number}> = ({s, f}) => {
  const n = s.rows.length, rowH = Math.min(200, Math.floor(900 / n)), th = rowH - 26;
  return (
    <AbsoluteFill>
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 388, textAlign: 'center', fontSize: fitSize(s.title, SAFE.w, 84, 0.46), lineHeight: 1, ...megaText('#2a8cff'), ...slam(f, 2)}}>
        {s.title}
      </div>
      {s.rows.map((r, i) => {
        const q = pop(f, 8 + i * 4, 14);
        return (
          <div key={i} style={{position: 'absolute', left: SAFE.x, top: 500 + i * rowH, width: SAFE.w, height: rowH - 12, display: 'flex', alignItems: 'center', gap: 18,
            opacity: q > 0.02 ? 1 : 0, transform: `translateX(${(1 - q) * -300}px)`, background: 'rgba(5,8,14,.66)', border: `3px solid ${r.color || 'rgba(255,255,255,.25)'}`,
            borderRadius: 16, padding: '0 14px'}}>
            {r.img && <Img src={staticFile(r.img)} style={{height: th, borderRadius: 8, boxShadow: '0 0 0 3px #000, 0 6px 14px rgba(0,0,0,.6)'}} />}
            <div style={{display: 'flex', flexDirection: 'column', gap: 6, minWidth: 0}}>
              <div style={{fontFamily: FONT, fontSize: Math.min(52, rowH * 0.3, fitSize(r.big, SAFE.w - (r.img ? th * 0.69 + 60 : 40), 52, 0.47)), lineHeight: 1.02, whiteSpace: 'nowrap', color: r.color || '#fff', textTransform: 'uppercase', WebkitTextStroke: '2px #000',
                paintOrder: 'stroke fill', textShadow: '0 4px 0 #000'}}>{r.big}</div>
              {r.small && <div style={{fontFamily: BODY, fontWeight: 700, fontSize: Math.min(32, rowH * 0.19), lineHeight: 1.15, color: '#fff'}}>{r.small}</div>}
            </div>
          </div>
        );
      })}
      {s.note && <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: 1404, textAlign: 'center', fontFamily: BODY, fontWeight: 700, fontSize: 25,
        color: 'rgba(255,255,255,.92)', textShadow: '0 2px 8px #000, 0 0 3px #000', opacity: ease(f, 20, 28, 0, 1)}}>{s.note}</div>}
    </AbsoluteFill>
  );
};

const SceneView: React.FC<{p: Props; s: Scene; len: number; first: boolean; last: boolean; spin: number}> = ({p, s, len, first, last, spin}) => {
  const f = useCurrentFrame() - (first ? 0 : WHIP);
  return (
    <AbsoluteFill style={whip(f, len, first, last)}>
      <HypeBg img={s.bg} color={s.color} spin={spin} />
      {s.type === 'hook' && <Hook p={p} s={s} f={f} />}
      {s.type === 'card' && <CardScene p={p} s={s} f={f} />}
      {s.type === 'rule' && <RuleScene p={p} s={s} f={f} />}
      {s.type === 'event' && <EventScene p={p} s={s} f={f} />}
      {s.type === 'duel' && <DuelScene p={p} s={s} f={f} />}
      {s.type === 'recap' && <Recap p={p} s={s} f={f} />}
      <Legal text={p.credit} />
    </AbsoluteFill>
  );
};

const sfxCues = (p: Props): [string, number, number][] => {
  const {START} = tl(p);
  const x = p.sfx, out: [string, number, number][] = [];
  const cv = p.cashVol ?? 0.5;
  p.scenes.forEach((s, i) => {
    const o = START[s.id];
    if (i) out.push([x.whoosh, START[s.id] - 10, 0.4]);
    if (s.type === 'hook') out.push([x.hit, o + 2, 0.5]);
    if (s.type === 'card') {
      out.push([x.hit, o - 3, 0.25]);   // soft, and before the first word (a loud hit masked "Maiden")
      if (s.price) out.push([x.cash[s.price.tier], o + C(p, s, 'price', 30), cv]);
      if (s.thenNow) { out.push([x.cash[s.thenNow.tier], o + C(p, s, 'price', 30), cv]); out.push([x.stamp, o + C(p, s, 'pct', C(p, s, 'price', 30) + 40), 0.7]); }
    }
    // sounds sit in the gaps between lines so they never cover a word: the WRONG stamp lands after the mistake is said
    if (s.type === 'rule') { out.push([x.pop, o + 2, 0.5]); out.push([x.buzz, o + C(p, s, 'wrong', 20), 0.4]); out.push([x.ding, o + C(p, s, 'right', 70) - 7, 0.4]); }
    if (s.type === 'event') { out.push([x.hit, o + 4, 0.5]); out.push([x.pop, o + C(p, s, 'prizes', 60), 0.5]); }
    if (s.type === 'duel') { out.push([x.pop, o + 4, 0.35]); if (s.lpTo[0] < s.lp[0] || s.lpTo[1] < s.lp[1]) out.push([x.stamp, o + C(p, s, 'hit', 55), 0.6]); }
    if (s.type === 'recap') out.push([x.ding, o + 3, 0.4]);
  });
  return out;
};

export const Beats: React.FC<Props> = (p) => {
  C3D.m = (p as any).card3d || {}; // 3D cards from weekly/card3d.py
  const {LENS, START, TOTAL, vo} = tl(p);
  return (
    <AbsoluteFill style={{background: '#05080e'}}>
      {p.scenes.map((s, i) => (
        <Sequence key={s.id} from={i ? START[s.id] - WHIP : 0} durationInFrames={LENS[s.id] + (i ? WHIP : 0)}>
          <SceneView p={p} s={s} len={LENS[s.id]} first={i === 0} last={i === p.scenes.length - 1} spin={i * 23} />
        </Sequence>
      ))}
      <Sequence from={0} durationInFrames={TOTAL}>
        <TopRow left={p.chip} right={p.tag || ''} color={HYPE} />
        <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: SAFE.y + 62, textAlign: 'left', fontFamily: BODY, fontWeight: 700, fontSize: 26,
          color: '#fff', textShadow: '0 2px 6px #000, 0 0 3px #000'}}>{p.source}</div>
      </Sequence>
      {p.room && <Audio src={staticFile(p.room)} />}
      {vo.map((v, i) => <Sequence key={`v${i}`} from={v.from}><Audio src={staticFile(v.file)} volume={1} /></Sequence>)}
      {sfxCues(p).map(([src, at, vol], i) => <Sequence key={`s${i}`} from={Math.max(0, at)}><Audio src={staticFile(src)} volume={vol} /></Sequence>)}
      {p.debugSafe && <SafeBox />}
    </AbsoluteFill>
  );
};
export const calcBeats: CalculateMetadataFunction<Props> = async ({props}) => ({durationInFrames: tl(props).TOTAL});
export const beatsTimeline = tl;
