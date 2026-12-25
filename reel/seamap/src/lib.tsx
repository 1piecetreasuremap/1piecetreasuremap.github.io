import React,{useEffect,useState} from 'react';
import {Audio,Easing,Sequence,continueRender,delayRender,interpolate,staticFile} from 'remotion';
import * as THREE from 'three';
import data from './data.json';
import vo from './vo.json';
import {loadFont as f1} from '@remotion/google-fonts/PirataOne';
import {loadFont as f2} from '@remotion/google-fonts/PassionOne';
import {loadFont as f3} from '@remotion/google-fonts/IMFellEnglishSC';
const o={subsets:['latin']} as any;
export const PIRATA=f1('normal',o),PASSION=f2('normal',{...o,weights:['400','700']}),FELL=f3('normal',o);
export const FPS=30;
export type C=(typeof data.cards)[number];
export const D=data,VO=vo as unknown as Record<string,{file:string;dur:number;show:string;v:string;card?:number}[]>;
export const ups=data.cards.filter(c=>c.dir==='up'),downs=data.cards.filter(c=>c.dir==='down');
export const money=(v:number)=>'$'+v.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
export const pr=(c:C)=>Math.abs(Math.round(c.pct));
export const pct=(c:C)=>(c.pct>0?'+':'−')+pr(c)+'%';
export const sub=(c:C)=>[c.number,c.rar,c.ed].filter(Boolean).join(' · ');
export const E=(f:number,a:number,b:number,x:number,y:number,e:(n:number)=>number=Easing.inOut(Easing.cubic))=>interpolate(f,[a,b],[x,y],{extrapolateLeft:'clamp',extrapolateRight:'clamp',easing:e});
export const fr=(s:number)=>Math.ceil(s*FPS);
export const rnd=(n:number)=>{const x=Math.sin(n*127.1+311.7)*43758.5453;return x-Math.floor(x)};
export const Snd:React.FC<{at:number;s:string;v?:number}>=({at,s,v=.5})=><Sequence from={Math.max(0,Math.round(at))}><Audio src={staticFile(s.includes('/')?s:`sfx/${s}.wav`)} volume={v}/></Sequence>;
// all pictures + fonts are ready before any frame is drawn
export const useImgs=(names:string[])=>{
  const [m,setM]=useState<Record<string,HTMLImageElement>|null>(null);
  const [h]=useState(()=>delayRender('pictures'));
  useEffect(()=>{(async()=>{
    await Promise.all([PIRATA,PASSION,FELL].map(x=>x.waitUntilDone()));
    await Promise.all(['40px "Pirata One"','700 40px "Passion One"','40px "IM Fell English SC"'].map(x=>document.fonts.load(x)));
    const r:Record<string,HTMLImageElement>={};
    await Promise.all(names.map(async n=>{const i=new Image();i.src=staticFile(n);await i.decode();r[n]=i}));
    setM(r);continueRender(h)})()},[]);
  return m;
};
export const tex=(src:HTMLImageElement|HTMLCanvasElement,rep?:[number,number])=>{
  const t=new THREE.Texture(src);t.colorSpace=THREE.SRGBColorSpace;t.anisotropy=16;t.generateMipmaps=true;t.minFilter=THREE.LinearMipmapLinearFilter;
  if(rep){t.wrapS=t.wrapT=THREE.RepeatWrapping;t.repeat.set(...rep)}t.needsUpdate=true;return t};
export const canvas=(w:number,h:number,d:(c:CanvasRenderingContext2D)=>void)=>{const c=document.createElement('canvas');c.width=w;c.height=h;d(c.getContext('2d')!);return c};
export const glowTex=()=>tex(canvas(256,256,c=>{const g=c.createRadialGradient(128,128,0,128,128,128);g.addColorStop(0,'rgba(255,255,255,1)');g.addColorStop(.35,'rgba(255,255,255,.35)');g.addColorStop(1,'rgba(255,255,255,0)');c.fillStyle=g;c.fillRect(0,0,256,256)}));
