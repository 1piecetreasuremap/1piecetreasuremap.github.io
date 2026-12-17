import React from 'react';
import {AbsoluteFill, Audio, CalculateMetadataFunction, Composition, Easing, Img, Sequence, spring, staticFile, useCurrentFrame} from 'remotion';
import {
  DOWN, FONT, FPS, HYPE, SAFE, SLATE, UP, Captions, Flash, HoloCard, HypeBg, Legal, SafeBox, TopRow, ease, impactAt, megaText, C3D,
} from './kit';

export type Card = {
  dir: 'up' | 'down'; rank: number; name: string; number: string;
  before: number; now: number; percent: number; img: string | null; imgW?: number; imgH?: number; cash?: string;
};
export type Line = {file: string; text: string; show?: string; dur: number; lead?: number}; // lead: extra breath frames before the line
export type Props = {
  then: string; now: string; market: string; credit: string;
  ups: Card[]; downs: Card[]; lines: Line[]; // lines[0] = cover, then one per card (ups, then downs)
  whoosh: string | null; hit: string | null;
  room?: string | null; // faint room tone under everything, so pauses are never digital silence
  debugSafe?: boolean;
};

// ---------- timing ----------
const WHIP = 6;        // frames of whip pan between scenes
const VO_IN = 5;       // voice starts this many frames into a scene
const MIN_LEN = 92;    // shortest scene, so the full reveal fits
const END_HOLD = 30;
const voIn = (l: Line) => VO_IN + (l.lead || 0);
const sceneLens = (p: Props) => p.lines.map((l) => Math.max(MIN_LEN, voIn(l) + Math.ceil(l.dur * FPS) + 10));
const sceneStarts = (lens: number[]) => lens.reduce<number[]>((a, _, i) => [...a, i ? a[i - 1] + lens[i - 1] : 0], []);
const pctAt = (len: number) => Math.min(len - 30, 62) + 2; // when the % banner hits

const money = (v: number) => '$' + v.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const pct = (p: number) => `${p > 0 ? '+' : '−'}${Math.abs(Math.round(p)).toLocaleString('en-US')}%`;
const colorOf = (c: Card) => (c.dir === 'up' ? UP : DOWN);
const headline = (p: number) => (p >= 25 ? 'PRICE SURGE' : p > 0 ? 'ON THE RISE' : p <= -25 ? 'PRICE CRASH' : 'COOLING OFF');

// whip pan: scene slides in from the right and out to the left with blur
const whip = (f: number, len: number, first: boolean, last: boolean): React.CSSProperties => {
  let x = 0;
  if (!first && f < 0) x = ease(f, -WHIP, 0, 1080, 0, Easing.out(Easing.quad));
  if (!last && f >= len - WHIP) x = ease(f, len - WHIP, len, 0, -1080, Easing.in(Easing.quad));
  return {transform: `translateX(${x}px)`, filter: Math.abs(x) > 1 ? `blur(${Math.min(26, Math.abs(x) / 25)}px)` : undefined};
};

// ---------- one card ----------
// every readable element sits inside SAFE (x 90..890, y 290..1440); card art may bleed
const CARD_H = 700, CARD_TOP = 462, TAG_TOP = 868, TAG_W = 300, NAME_TOP = 1090, PCT_TOP = 1160, CAP_TOP = 1316;

const Tag: React.FC<{label: string; value: string; date: string; color: string; left: number; f: number; at: number; tilt: number}> = (
  {label, value, date, color, left, f, at, tilt},
) => {
  const s = spring({frame: f - at, fps: FPS, config: {damping: 11, stiffness: 190}});
  const size = Math.min(70, Math.floor((TAG_W - 40) / (value.length * 0.5)));
  return (
    <div style={{position: 'absolute', left, top: TAG_TOP, width: TAG_W, textAlign: 'center',
      transform: `scale(${s}) rotate(${tilt}deg)`, opacity: f >= at ? 1 : 0}}>
      <div style={{display: 'inline-block', fontFamily: FONT, fontSize: 34, letterSpacing: 2, color: '#fff', background: color,
        padding: '5px 20px 1px', border: '4px solid #000', borderBottom: 'none', borderRadius: '10px 10px 0 0',
        WebkitTextStroke: '2px #000', paintOrder: 'stroke fill'}}>{label}</div>
      <div style={{fontFamily: FONT, fontSize: size, lineHeight: 1, color: '#000', background: '#fff', border: '5px solid #000', borderRadius: 14,
        padding: '12px 8px 8px', boxShadow: '7px 7px 0 #000', whiteSpace: 'nowrap'}}>{value}</div>
      <div style={{marginTop: 8, fontFamily: 'Kreon, Georgia, serif', fontWeight: 700, fontSize: 26, letterSpacing: 3, color: '#fff',
        textTransform: 'uppercase', textShadow: '0 2px 0 #000, 0 2px 8px #000'}}>{date}</div>
    </div>
  );
};

const CardScene: React.FC<{p: Props; card: Card; line: Line; len: number; last: boolean}> = ({p, card, line, len, last}) => {
  const f = useCurrentFrame() - WHIP;
  const c = colorOf(card);
  const up = card.dir === 'up';
  const HEAD = 9, LAND = 19, THEN_AT = 25, NOW_AT = 32, PCT = pctAt(len), COUNT_END = PCT - 2;
  const imp = impactAt(f, [[HEAD, 0.5], [LAND, 0.8], [PCT, 1.25]]);

  const head = ease(f, 2, HEAD, 0, 1, Easing.out(Easing.back(1.4)));
  const land = spring({frame: f - 8, fps: FPS, config: {damping: 12, stiffness: 120, mass: 0.9}});
  const shown = ease(f, NOW_AT + 2, COUNT_END, card.before, card.now, Easing.in(Easing.quad)); // speeds up with the cash counter
  const hit = spring({frame: f - PCT, fps: FPS, config: {damping: 9, stiffness: 170}});
  const float = f > LAND ? Math.sin((f - LAND) / 18) * 6 : 0;

  const name = card.name.toUpperCase();
  const nameLen = name.length + (card.number ? card.number.length + 2 : 0);
  const nameSize = Math.min(46, Math.floor(SAFE.w / (nameLen * 0.46)));
  const pctText = pct(card.percent);
  const pctSize = Math.min(104, Math.floor(1100 / pctText.length));
  // small source images are shown at most 1.5x their real size, centered in the card slot
  const cardH = card.imgH && card.imgH * 1.5 < CARD_H ? Math.round(card.imgH * 1.5) : CARD_H;
  const cardTop = CARD_TOP + (CARD_H - cardH) / 2;

  return (
    <AbsoluteFill style={whip(f, len, false, last)}>
      <HypeBg img={card.img} color={c} spin={card.rank * 17} />
      <AbsoluteFill style={{transform: `translate(${imp.x}px, ${imp.y}px) scale(${1 + imp.zoom})`}}>
        <TopRow left={p.market} right={`#${card.rank} ${up ? 'RISER' : 'DROP'}`} color={c} />
        <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: SAFE.y + 72, textAlign: 'center', fontSize: 104, lineHeight: 0.9,
          ...megaText(c), opacity: f >= 2 ? 1 : 0, transform: `scale(${1.6 - 0.6 * head})`}}>{headline(card.percent)}</div>

        <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: cardTop, display: 'flex', justifyContent: 'center',
          transform: `translateY(${(1 - land) * -900 + float}px) rotate(${(1 - land) * (up ? -14 : 14)}deg) scale(${1 + (1 - land) * 0.25})`,
          opacity: f >= 8 ? 1 : 0}}>
          {cardH < CARD_H && <div style={{position: 'absolute', left: '50%', top: '50%', width: cardH * 1.15, height: cardH * 1.25,
            transform: 'translate(-50%, -50%)', borderRadius: 40, background: `radial-gradient(ellipse, ${c}66 0%, ${c}22 45%, transparent 72%)`,
            filter: 'blur(18px)'}} />}
          <HoloCard img={card.img} name={card.name} h={cardH} color={c} ry={up ? -12 : 12} rz={up ? 2 : -2} glow={cardH < CARD_H ? 90 : 140} move="flip" />
        </div>

        <Tag label="THEN" value={money(card.before)} date={p.then} color={SLATE} left={SAFE.x + 8} f={f} at={THEN_AT} tilt={-4} />
        <Tag label="NOW" value={money(f >= NOW_AT ? shown : card.before)} date={p.now} color={c} left={SAFE.x + SAFE.w - 8 - TAG_W} f={f} at={NOW_AT} tilt={4} />

        <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: NAME_TOP, textAlign: 'center', whiteSpace: 'nowrap',
          fontFamily: FONT, fontSize: nameSize, lineHeight: 1.1, color: '#fff', letterSpacing: 1,
          textShadow: '0 3px 0 #000, 0 0 20px rgba(0,0,0,.8)', opacity: ease(f, LAND, LAND + 8, 0, 1)}}>
          {name}{card.number && <span style={{color: c, marginLeft: nameSize * 0.4}}>{card.number}</span>}
        </div>

        {/* % banner: sits below the name line and only grows downward, so the name is never covered */}
        <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: PCT_TOP, textAlign: 'center', opacity: f >= PCT ? 1 : 0}}>
          <span style={{display: 'inline-block', fontFamily: FONT, fontSize: pctSize, lineHeight: 0.9, color: '#fff', background: c,
            padding: '14px 40px 2px', border: '6px solid #000', WebkitTextStroke: '3px #000', paintOrder: 'stroke fill',
            transformOrigin: '50% 0%', transform: `translateY(${(1 - hit) * 20}px) skewX(-8deg) rotate(-3deg) scale(${1.15 - 0.15 * hit})`,
            boxShadow: `9px 9px 0 #000, 0 12px ${40 + 20 * Math.sin(f / 6)}px ${c}`}}>{pctText}</span>
        </div>
      </AbsoluteFill>
      <Captions text={line.show || line.text} dur={line.dur} from={voIn(line) + WHIP} top={CAP_TOP} />
      <Legal text={p.credit} />
      <Flash opacity={imp.flash} color={c} />
    </AbsoluteFill>
  );
};

// ---------- cover: all movers fanned out ----------
const Fan: React.FC<{cards: Card[]; top: number; f: number; at: number}> = ({cards, top, f, at}) => {
  const n = cards.length, w = 166, h = Math.round(w / 0.716), step = n > 1 ? Math.min(185, 560 / (n - 1)) : 0;
  return (
    <>
      {cards.map((card, i) => {
        const k = i - (n - 1) / 2;
        const s = spring({frame: f - at - i * 3, fps: FPS, config: {damping: 13, stiffness: 150}});
        const c = colorOf(card);
        return (
          <div key={i} style={{position: 'absolute', left: SAFE.cx + k * step - w / 2, top: top + Math.abs(k) * 10, width: w,
            transform: `translateY(${(1 - s) * 700}px) rotate(${k * 5}deg)`, opacity: f >= at + i * 3 ? 1 : 0}}>
            <div style={{height: h, borderRadius: 12, overflow: 'hidden', background: '#111',
              boxShadow: `0 0 0 4px #fff, 0 0 0 8px #000, 0 24px 40px rgba(0,0,0,.6), 0 0 50px ${c}`}}>
              {card.img && <Img src={staticFile(card.img)} style={{width: '100%', height: '100%', objectFit: 'cover'}} />}
            </div>
            <div style={{textAlign: 'center', marginTop: -26}}>
              <span style={{display: 'inline-block', fontFamily: FONT, fontSize: 36, color: '#fff', background: c, padding: '6px 14px 0',
                border: '4px solid #000', boxShadow: '5px 5px 0 #000', WebkitTextStroke: '2px #000', paintOrder: 'stroke fill'}}>{pct(card.percent)}</span>
            </div>
          </div>
        );
      })}
    </>
  );
};

const Label: React.FC<{text: string; color: string; top: number; show: number}> = ({text, color, top, show}) => (
  <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top, textAlign: 'center', fontFamily: FONT, fontSize: 42, letterSpacing: 2,
    color, WebkitTextStroke: '2px #000', paintOrder: 'stroke fill', textShadow: '0 4px 0 #000, 0 0 24px rgba(0,0,0,.8)',
    opacity: show, transform: `scale(${0.6 + 0.4 * show})`}}>{text}</div>
);

const CoverScene: React.FC<{p: Props; line: Line; len: number; last: boolean}> = ({p, line, len, last}) => {
  const f = useCurrentFrame();
  const hero = [...p.ups, ...p.downs].sort((a, b) => Math.abs(b.percent) - Math.abs(a.percent))[0];
  const both = p.ups.length > 0 && p.downs.length > 0;
  const upTop = both ? 630 : 800, downTop = both ? 978 : 800;
  const DOWN_AT = 16 + p.ups.length * 3;
  const imp = impactAt(f, [[8, 0.7], [16, 0.4], [DOWN_AT, 0.4]]);
  const head = ease(f, 1, 8, 0, 1, Easing.out(Easing.back(1.4)));
  return (
    <AbsoluteFill style={whip(f, len, true, last)}>
      <HypeBg img={hero?.img ?? null} color={HYPE} />
      <AbsoluteFill style={{transform: `translate(${imp.x}px, ${imp.y}px) scale(${1 + imp.zoom})`}}>
        <TopRow left={p.market} right={`${p.then} → ${p.now}`} color={HYPE} show={ease(f, 0, 6, 0, 1)} />
        <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: SAFE.y + 66, textAlign: 'center', fontSize: 104, lineHeight: 0.92,
          ...megaText(HYPE), transform: `scale(${1.6 - 0.6 * head})`, opacity: f >= 1 ? 1 : 0}}>DAILY<br />MARKET WATCH</div>
        {p.ups.length > 0 && <Label text="▲ BIGGEST RISERS" color={UP} top={upTop - 58} show={ease(f, 12, 18, 0, 1)} />}
        <Fan cards={p.ups} top={upTop} f={f} at={16} />
        {p.downs.length > 0 && <Label text="▼ BIGGEST DROPS" color={DOWN} top={downTop - 58} show={ease(f, DOWN_AT - 4, DOWN_AT + 2, 0, 1)} />}
        <Fan cards={p.downs} top={downTop} f={f} at={DOWN_AT} />
      </AbsoluteFill>
      <Captions text={line.show || line.text} dur={line.dur} from={voIn(line)} top={CAP_TOP} />
      <Legal text={p.credit} />
      <Flash opacity={imp.flash} color={HYPE} />
    </AbsoluteFill>
  );
};

// ---------- whole reel ----------
export const MarketWatch: React.FC<Props> = (p) => {
  C3D.m = (p as any).card3d || {}; // 3D cards from weekly/card3d.py
  const lens = sceneLens(p);
  const starts = sceneStarts(lens);
  const cards = [...p.ups, ...p.downs];
  const n = lens.length;
  return (
    <AbsoluteFill style={{background: '#05080e'}}>
      {lens.map((len, i) => {
        const first = i === 0, last = i === n - 1;
        const from = first ? 0 : starts[i] - WHIP;
        const dur = len + (first ? 0 : WHIP) + (last ? END_HOLD : 0);
        return (
          <Sequence key={i} from={from} durationInFrames={dur}>
            {first
              ? <CoverScene p={p} line={p.lines[0]} len={len} last={last} />
              : <CardScene p={p} card={cards[i - 1]} line={p.lines[i]} len={len} last={last} />}
          </Sequence>
        );
      })}
      {p.lines.map((l, i) => (
        <Sequence key={`vo${i}`} from={starts[i] + voIn(l)}><Audio src={staticFile(l.file)} /></Sequence>
      ))}
      {p.whoosh && starts.slice(1).map((s, i) => (
        <Sequence key={`w${i}`} from={Math.max(0, s - WHIP - 3)}><Audio src={staticFile(p.whoosh!)} volume={0.35} /></Sequence>
      ))}
      {/* cash counter under the NOW price count (frames NOW_AT+2 .. COUNT_END of each card scene) */}
      {cards.map((c, i) => c.cash && (
        <Sequence key={`c${i}`} from={starts[i + 1] + 34}><Audio src={staticFile(c.cash)} volume={0.24} /></Sequence>
      ))}
      {p.hit && starts.slice(1).map((s, i) => (
        <Sequence key={`h${i}`} from={s + pctAt(lens[i + 1])}><Audio src={staticFile(p.hit!)} volume={0.5} /></Sequence>
      ))}
      {p.room && <Audio src={staticFile(p.room)} />}
      {p.debugSafe && <SafeBox />}
    </AbsoluteFill>
  );
};

const calc: CalculateMetadataFunction<Props> = ({props}) => {
  const lens = sceneLens(props);
  return {durationInFrames: Math.max(30, lens.reduce((a, b) => a + b, 0) + END_HOLD)};
};
const EMPTY: Props = {then: '', now: '', market: 'OP TCG MARKET', credit: '', ups: [], downs: [], lines: [], whoosh: null, hit: null};

export const Root: React.FC = () => (
  <Composition id="MarketWatch" component={MarketWatch} fps={FPS} width={1080} height={1920}
    durationInFrames={60} defaultProps={EMPTY} calculateMetadata={calc} />
);
