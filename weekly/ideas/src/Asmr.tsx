// "Asmr" reel (idea 912311, 2026-12-31): about 15 quiet seconds, no voice. The card catching the light, then a rewind to the pack
// it comes from, then the card again. The light only moves over the card, the printing itself is never changed.
import React from 'react';
import {AbsoluteFill, Audio, CalculateMetadataFunction, Easing, Img, Sequence, staticFile, useCurrentFrame} from 'remotion';
import {BODY, C3D, FONT, FPS, HYPE, HoloCard, SAFE, SafeBox, TopRow, ease, megaText} from './kit';

type Card = {img: string; name: string; aspect?: number};
export type AsmrProps = {
  chip: string; tag?: string; source: string; hook: {card: Card}; bg: string; pack: {pic: string; name: string; code: string};
  name: string; sub: string; end: string; sound: string; debugSafe?: boolean; card3d?: any;
};
export const PACK_AT = 165, BACK_AT = 315, END = 480; // samples/912311.py makes the sound to these frames

const Glint: React.FC<{f: number; every: number; mask?: string}> = ({f, every, mask}) => {
  const g = -30 + ((f % every) / every) * 160;
  return <div style={{position: 'absolute', inset: 0, mixBlendMode: 'screen',
    background: `linear-gradient(108deg, transparent ${g - 14}%, rgba(255,225,140,.30) ${g - 5}%, rgba(255,250,225,.62) ${g}%, rgba(255,215,110,.30) ${g + 5}%, transparent ${g + 14}%)`,
    ...(mask ? {WebkitMaskImage: `url(${mask})`, WebkitMaskSize: '100% 100%'} : {})}} />;
};

const BigCard: React.FC<{card: Card; h: number; f: number; flip?: boolean}> = ({card, h, f, flip}) => {
  const c = C3D.m[card.img], w = h * (card.aspect || 0.716);
  if (!c || !c.sway) {
    return <div style={{position: 'relative', width: w, height: h}}>
      <HoloCard img={card.img} name={card.name} h={h} color={HYPE} ry={0} rz={0} glow={90} />
      <div style={{position: 'absolute', inset: 0, overflow: 'hidden', borderRadius: h * 0.036}}><Glint f={f} every={75} /></div>
    </div>;
  }
  const inFlip = flip && c.flip && f < c.flip_n;
  const i = inFlip ? Math.max(0, f) : (f - (flip && c.flip ? c.flip_n : 0)) % c.sway_n;
  const src = staticFile(`${inFlip ? c.flip : c.sway}${String(i + 1).padStart(4, '0')}.png`), k = h / c.px;
  return (
    <div style={{position: 'relative', width: h * c.ar, height: h}}>
      <div style={{position: 'absolute', left: (h * c.ar - c.w * k) / 2, top: (h - c.h * k) / 2, width: c.w * k, height: c.h * k}}>
        <Img src={src} style={{width: '100%', height: '100%', filter: `drop-shadow(0 40px 50px rgba(0,0,0,.75)) drop-shadow(0 0 45px ${HYPE}66)`}} />
        {!inFlip && <Glint f={f} every={75} mask={src} />}
      </div>
    </div>
  );
};

const Line: React.FC<{t: string; top: number; size: number; o: number; body?: boolean}> = ({t, top, size, o, body}) => (
  <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top, textAlign: 'center', opacity: o, fontSize: Math.min(size, SAFE.w / (t.length * 0.47)), lineHeight: 1.05,
    ...(body ? {fontFamily: BODY, fontWeight: 700, color: '#fff', textShadow: '0 2px 8px #000, 0 0 3px #000'} : megaText('#a87400'))}}>{t}</div>
);

export const Asmr: React.FC<AsmrProps> = (p) => {
  C3D.m = p.card3d || {};
  const f = useCurrentFrame();
  const H = 860;
  const packIn = ease(f, PACK_AT, PACK_AT + 22, 0, 1), packOut = ease(f, BACK_AT - 6, BACK_AT + 14, 0, 1, Easing.in(Easing.quad));
  const first = 1 - ease(f, PACK_AT - 18, PACK_AT, 0, 1), back = f >= BACK_AT;
  return (
    <AbsoluteFill style={{background: '#07060a', overflow: 'hidden'}}>
      <Img src={staticFile(p.bg)} style={{position: 'absolute', left: -120, top: -120, width: 1320, height: 2160, objectFit: 'cover', filter: 'blur(46px) saturate(1.3) brightness(.34)', transform: `scale(${1.1 + f * 0.0003})`}} />
      <AbsoluteFill style={{background: 'radial-gradient(circle at 45% 45%, rgba(255,210,63,.16), transparent 60%)'}} />
      {f < PACK_AT && <div style={{position: 'absolute', left: 0, width: SAFE.cx * 2, top: 416, display: 'flex', justifyContent: 'center', opacity: first,
        transform: `scale(${1.03 - 0.03 * ease(f, 0, 90, 0, 1)}) translateX(${(1 - first) * -260}px)`}}>
        <BigCard card={p.hook.card} h={H} f={f + 24} />
      </div>}
      {f >= PACK_AT && !back && <div style={{position: 'absolute', left: 0, width: SAFE.cx * 2, top: 420, display: 'flex', justifyContent: 'center', opacity: packIn * (1 - packOut),
        transform: `translateX(${(1 - packIn) * 260}px) rotate(${Math.sin(f / 16) * 1.6}deg) scale(${1 + packOut * 0.12})`}}>
        <Img src={staticFile(p.pack.pic)} style={{height: 850, maxWidth: SAFE.w, objectFit: 'contain', borderRadius: 14, boxShadow: '0 40px 80px rgba(0,0,0,.7)'}} />
      </div>}
      {back && <div style={{position: 'absolute', left: 0, width: SAFE.cx * 2, top: 416, display: 'flex', justifyContent: 'center',
        transform: `translateY(${(1 - ease(f, BACK_AT, BACK_AT + 26, 0, 1)) * 420}px)`, opacity: ease(f, BACK_AT, BACK_AT + 10, 0, 1)}}>
        <BigCard card={p.hook.card} h={H} f={f - BACK_AT} flip />
      </div>}
      <Line t={p.name} top={1304} size={78} o={ease(f, 0, 6, 0.6, 1) * first} />
      <Line t={p.sub} top={1392} size={34} o={ease(f, 12, 24, 0, 1) * first} body />
      {!back && <Line t={p.pack.name} top={1304} size={62} o={packIn * (1 - packOut)} />}
      {!back && <Line t={p.pack.code} top={1392} size={34} o={packIn * (1 - packOut)} body />}
      <Line t={p.name} top={1304} size={78} o={ease(f, BACK_AT + 22, BACK_AT + 36, 0, 1)} />
      <Line t={p.end} top={1392} size={34} o={ease(f, BACK_AT + 34, BACK_AT + 48, 0, 1)} body />
      {f >= PACK_AT - 14 && f < PACK_AT + 20 && <div style={{position: 'absolute', left: 0, width: SAFE.cx * 2, top: 800, textAlign: 'center', fontFamily: FONT, fontSize: 130, color: '#fff', textShadow: '0 6px 0 #000',
        opacity: ease(f, PACK_AT - 14, PACK_AT - 8, 0, 1) * (1 - ease(f, PACK_AT + 8, PACK_AT + 20, 0, 1))}}>◀◀</div>}
      <TopRow left={p.chip} right={p.tag || ''} color={HYPE} />
      <div style={{position: 'absolute', left: SAFE.x, width: SAFE.w, top: SAFE.y + 62, fontFamily: BODY, fontWeight: 700, fontSize: 24, color: 'rgba(255,255,255,.85)', textShadow: '0 2px 6px #000'}}>{p.source}</div>
      <Sequence from={0} durationInFrames={END}><Audio src={staticFile(p.sound)} /></Sequence>
      {p.debugSafe && <SafeBox />}
    </AbsoluteFill>
  );
};
export const calcAsmr: CalculateMetadataFunction<AsmrProps> = async () => ({durationInFrames: Math.max(END, 15 * FPS)});
