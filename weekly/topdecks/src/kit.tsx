// "Hype" kit for data reels (Market Watch, Meta Results, product posts).
// Card art as a blurred, saturated background, speed lines, halftone dots,
// chunky black-outlined type, green for risers and red for drops.
import React from 'react';
import {AbsoluteFill, Easing, Img, continueRender, delayRender, interpolate, staticFile, useCurrentFrame} from 'remotion';

// bundled fonts (SIL Open Font License) so Linux renders match macOS
if (typeof document !== 'undefined') {
  for (const [family, file, weight] of [['Anton', 'Anton-Regular.ttf', '400'], ['Kreon', 'Kreon.ttf', '300 700']]) {
    const handle = delayRender(`load ${family}`);
    const face = new FontFace(family, `url(${staticFile(`fonts/${file}`)})`, {weight});
    face.load()
      .then(() => { document.fonts.add(face); continueRender(handle); })
      .catch((e) => { console.warn('font failed', e); continueRender(handle); });
  }
}

export const FPS = 30;
export const W = 1080, H = 1920;
// SAFE BOX for one master that works on IG Reels, TikTok, YT Shorts, FB Reels and Threads:
// top 290, bottom 480, right 190, left 90 kept clear -> x 90..890, y 290..1440. All key text lives inside it.
export const SAFE = {x: 90, y: 290, w: 800, h: 1150, cx: 490};
export const COL_X = SAFE.x, COL_W = SAFE.w;

export const UP = '#19d36b', DOWN = '#ff3b3b', HYPE = '#ffd23f', SLATE = '#5b6270', INK = '#05080e';
export const FONT = "Anton, Impact, 'Arial Black', 'DejaVu Sans', sans-serif";
export const BODY = "Kreon, Georgia, 'DejaVu Serif', serif";

export const ease = (f: number, a: number, b: number, from: number, to: number, e = Easing.out(Easing.cubic)) =>
  interpolate(f, [a, b], [from, to], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: e});

// black-outlined poster type with a hard colored drop shadow
export const megaText = (c: string): React.CSSProperties => ({
  fontFamily: FONT, color: '#fff', textTransform: 'uppercase', letterSpacing: 1,
  WebkitTextStroke: '4px #000', paintOrder: 'stroke fill',
  textShadow: `7px 7px 0 ${c}, 0 18px 40px rgba(0,0,0,.6)`,
});

// ---- impacts: shake + flash + punch zoom ----
export const impactAt = (f: number, impacts: [number, number][]) => {
  let x = 0, y = 0, flash = 0, zoom = 0;
  for (const [at, s] of impacts) {
    const d = f - at;
    if (d < 0 || d > 12) continue;
    const k = Math.pow(1 - d / 12, 2) * s;
    x += Math.sin(d * 2.7 + at) * 20 * k;
    y += Math.cos(d * 3.3 + at) * 14 * k;
    flash = Math.max(flash, d < 5 ? (1 - d / 5) * 0.45 * s : 0);
    zoom += 0.03 * k;
  }
  return {x, y, flash, zoom};
};

// ---- background: blurred card art + color lean + speed lines + halftone ----
export const HypeBg: React.FC<{img: string | null; color: string; spin?: number}> = ({img, color, spin = 0}) => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{background: INK, overflow: 'hidden'}}>
      {img && (
        <Img src={staticFile(img)} style={{
          position: 'absolute', left: -120, top: -120, width: W + 240, height: H + 240, objectFit: 'cover', objectPosition: 'center 30%',
          filter: 'blur(30px) saturate(2) brightness(.78) contrast(1.1)', transform: `scale(${1.15 + f * 0.0006})`,
        }} />
      )}
      <AbsoluteFill style={{background: `radial-gradient(circle at 50% 42%, ${color}55 0%, ${color}22 35%, transparent 70%)`, mixBlendMode: 'screen'}} />
      <AbsoluteFill style={{background: `linear-gradient(180deg, rgba(5,8,14,.25) 0%, rgba(5,8,14,.05) 35%, rgba(5,8,14,.55) 70%, rgba(5,8,14,.92) 100%)`}} />
      <div style={{
        position: 'absolute', left: W / 2 - 1500, top: H * 0.42 - 1500, width: 3000, height: 3000, borderRadius: '50%',
        background: 'repeating-conic-gradient(rgba(255,255,255,.16) 0 .7deg, transparent .7deg 4.5deg)',
        WebkitMaskImage: 'radial-gradient(circle, transparent 0 18%, #000 36%, transparent 62%)',
        transform: `rotate(${spin + f * 0.12}deg)`,
      }} />
      <AbsoluteFill style={{
        opacity: .22, background: 'radial-gradient(circle, #fff 1.4px, transparent 1.8px) 0 0/15px 15px',
        WebkitMaskImage: 'linear-gradient(115deg, #000 0%, transparent 38%, transparent 64%, #000 100%)',
      }} />
    </AbsoluteFill>
  );
};

export const Flash: React.FC<{opacity: number; color?: string}> = ({opacity, color = '#fff'}) => (
  <AbsoluteFill style={{background: `radial-gradient(circle at 50% 50%, #fff, ${color}aa 40%, transparent 75%)`, opacity}} />
);

// ---- top row: "OP TCG MARKET" chip + right-hand kicker ----
export const TopRow: React.FC<{left: string; right: string; color: string; show?: number}> = ({left, right, color, show = 1}) => (
  <div style={{position: 'absolute', top: SAFE.y + 6, left: SAFE.x, width: SAFE.w, display: 'flex', justifyContent: 'space-between', alignItems: 'center', opacity: show}}>
    <div style={{fontFamily: FONT, fontSize: 34, letterSpacing: 1, color: '#fff', background: '#0b0f17', border: '3px solid #fff',
      padding: '6px 20px 3px', borderRadius: 9, textTransform: 'uppercase'}}>{left}</div>
    <div style={{fontFamily: FONT, fontSize: 40, letterSpacing: 2, color, textTransform: 'uppercase', textShadow: '0 3px 0 #000, 0 0 18px rgba(0,0,0,.7)'}}>{right}</div>
  </div>
);

// ---- the card: white + black frame, tilt, glow, sweeping holo shine ----
// Flat 2D card: no 3D perspective and no filtered wrapper (both made Chrome drop parts of the card on random frames).
// ry fakes the Y tilt with a horizontal squash; tone (0..1) greys the art on the image itself.
// ---- 3D cards (owner, 2026-12-17: "add the 3D cards to literally every reel") ----
// weekly/card3d.py renders each card in Blender (transparent PNG frames) and lists them in props.card3d;
// the reel's main component sets C3D.m from it. A card with no clip stays the flat HoloCard (a slot is never missed).
export const C3D: {m: Record<string, any>} = {m: {}};
const c3frame = (base: string, i: number) => staticFile(`${base}${String(i + 1).padStart(4, '0')}.png`);
const Card3D: React.FC<{c: any; h: number; color: string; rz: number; glow: number; tone: number; move?: 'flip' | 'spin'; f: number}> = (
  {c, h, color, rz, glow, tone, move, f},
) => {
  const n = c.sway_n;
  let src: string;
  if (move && c[move] && f < c[move + '_n']) src = c3frame(c[move], Math.max(0, f));
  else {
    const t = (move && c[move] ? f - c[move + '_n'] : f + c.ph);
    src = c3frame(c.sway, ((t % n) + n) % n);
  }
  const k = h / c.px, W = h * c.ar;
  const grey = tone > 0.001 ? `grayscale(${tone * 0.8}) brightness(${1 - tone * 0.4}) ` : 'saturate(1.15) contrast(1.06) ';
  return (
    <div style={{position: 'relative', width: W, height: h, transform: `rotate(${rz}deg)`}}>
      <Img src={src} style={{position: 'absolute', left: (W - c.w * k) / 2, top: (h - c.h * k) / 2, width: c.w * k, height: c.h * k, maxWidth: 'none',
        filter: `${grey}drop-shadow(0 ${h * 0.04}px ${h * 0.05}px rgba(0,0,0,.7)) drop-shadow(0 0 ${glow * 0.45}px ${color})`}} />
    </div>
  );
};

export const HoloCard: React.FC<{img: string | null; name: string; h: number; color: string; ry: number; rz: number; glow?: number; tone?: number; move?: 'flip' | 'spin'}> = (
  {img, name, h, color, ry, rz, glow = 140, tone = 0, move},
) => {
  const f = useCurrentFrame();
  const c3 = img ? C3D.m[img] : null;
  if (c3 && c3.sway) return <Card3D c={c3} h={h} color={color} rz={rz} glow={glow} tone={tone} move={move} f={f} />;
  const shine = ((f * 2.2) % 260) - 80; // percent
  const squash = Math.cos((ry * Math.PI) / 180);
  const art = tone > 0.001 ? `grayscale(${tone * 0.8}) brightness(${1 - tone * 0.4})` : 'saturate(1.15) contrast(1.06)'; // vivid, not bleached (owner, 2026-12-17)
  if (img && h >= 400) {  // no Blender clip (GitHub ran out of time): a quick 3D sway in the browser, so a big card is never flat (2026-12-17)
    const ph = Array.from(img).reduce((s, ch) => s + ch.charCodeAt(0), 0) % 90;
    const a = ((f + ph) / 90) * 2 * Math.PI;
    const g = 50 - Math.sin(a) * 60;
    return (
      <div style={{perspective: h * 2.2}}>
        <div style={{
          position: 'relative', transform: `rotate(${rz}deg) rotateY(${ry + 13 * Math.sin(a)}deg) rotateX(${4 * Math.sin(a + 1.3)}deg)`,
          borderRadius: h * 0.036, overflow: 'hidden', background: '#111',
          boxShadow: `0 0 0 ${Math.max(3, h * 0.0065)}px #fff, 0 0 0 ${Math.max(6, h * 0.0105)}px #000, 0 ${h * 0.05}px ${h * 0.09}px rgba(0,0,0,.75), 0 0 ${glow}px ${color}`,
        }}>
          <Img src={staticFile(img)} style={{display: 'block', height: h, filter: art}} />
          <div style={{position: 'absolute', inset: 0, mixBlendMode: 'screen',
            background: `linear-gradient(105deg, transparent ${g - 16}%, rgba(255,255,255,.14) ${g}%, transparent ${g + 16}%)`}} />
        </div>
      </div>
    );
  }
  return (
    <div style={{
      position: 'relative', transform: `rotate(${rz}deg) scaleX(${squash})`, borderRadius: h * 0.036, overflow: 'hidden',
      boxShadow: `0 0 0 ${Math.max(3, h * 0.0065)}px #fff, 0 0 0 ${Math.max(6, h * 0.0105)}px #000, 0 ${h * 0.05}px ${h * 0.09}px rgba(0,0,0,.75), 0 0 ${glow}px ${color}`,
      background: '#111',
    }}>
      {img
        ? <Img src={staticFile(img)} style={{display: 'block', height: h, filter: art}} />
        : <div style={{height: h, width: h * 0.716, display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center',
          padding: 30, fontFamily: FONT, fontSize: h * 0.08, color: '#fff', background: `linear-gradient(160deg, #1b2230, ${INK})`, filter: art}}>{name}</div>}
    </div>
  );
};

// ---- small credit line on every scene ----
export const Legal: React.FC<{text: string}> = ({text}) => (
  <div style={{position: 'absolute', bottom: 125, left: 60, right: 60, textAlign: 'center', fontFamily: BODY, fontSize: 19, lineHeight: 1.3,
    color: 'rgba(255,255,255,.62)', textShadow: '0 1px 4px #000'}}>{text}</div>
);

// ---- word-by-word captions for one voice line ----
export const Captions: React.FC<{text: string; dur: number; from: number; top: number}> = ({text, dur, from, top}) => {
  const f = useCurrentFrame() - from;
  if (f < 0 || f > dur * FPS + 8) return null;
  const words = text.split(' ');
  const total = words.reduce((a, w) => a + w.length + 1, 0);
  const local = f / (dur * FPS);
  let acc = 0;
  return (
    <div style={{position: 'absolute', left: COL_X, width: COL_W, top, textAlign: 'center', fontFamily: FONT, fontSize: 44, lineHeight: 1.12, letterSpacing: 1}}>
      {words.map((w, k) => {
        const a = acc / total; acc += w.length + 1;
        const b = acc / total;
        const on = local >= a && local < b;
        return (
          <span key={k} style={{display: 'inline-block', margin: '0 13px', color: on ? HYPE : local >= b ? '#fff' : 'rgba(255,255,255,.45)',
            transform: `scale(${on ? 1.07 : 1})`, WebkitTextStroke: '2px #000', paintOrder: 'stroke fill', textShadow: '0 4px 0 #000'}}>
            {w.toUpperCase()}
          </span>
        );
      })}
    </div>
  );
};

// ---- debug: draws the safe box (render with DEBUG_SAFE=1) ----
export const SafeBox: React.FC = () => (
  <AbsoluteFill style={{pointerEvents: 'none'}}>
    <div style={{position: 'absolute', left: SAFE.x, top: SAFE.y, width: SAFE.w, height: SAFE.h, outline: '4px dashed #ff00ff',
      boxShadow: '0 0 0 2000px rgba(255,0,255,0.18)'}} />
  </AbsoluteFill>
);
