// Style 1: one unbroken walk through a tomb. Every card stands in front of a Millennium Stone wall, falls back like a domino,
// smashes the wall and we go through the hole into the next room.
import React,{useMemo} from 'react';
import {AbsoluteFill,Audio,Easing,staticFile,useCurrentFrame} from 'remotion';
import {ThreeCanvas} from '@remotion/three';
import {useThree} from '@react-three/fiber';
import * as THREE from 'three';
import {C,CINZEL,D,E,Snd,VO,canvas,fr,glowTex,money,pct,rnd,sub,tex,useImgs} from './lib';
const V=VO.tomb,GAP=29,cards=D.cards as (C&{enter?:string;reveal?:number})[],NU=cards.filter(c=>c.dir==='up').length,LAST=cards.length-1;   // any day: 1 to 4 risers, then 1 to 4 drops
const TAIL=(k:number)=>k===0||k===NU?0:k>NU?6:3;     // the new price stays readable before the card goes
const starts:number[]=[];{let t=6;V.forEach((l,k)=>{starts.push(t);t+=fr(l.dur)+GAP+TAIL(k)})}
export const TOMB_LEN=starts[V.length-1]+fr(V[V.length-1].dur)+42;
const li=(i:number)=>i<NU?i:i+1;                       // card -> voice line
const Z=cards.map((_,i)=>-(i*15+(i>=NU?14:0)));         // a longer hall before the drops
const hold=6.55;
const arrive=(i:number)=>i===0?-99:starts[li(i)]+7;
const voEnd=(i:number)=>starts[li(i)]+fr(V[li(i)].dur);
const leave=(i:number)=>i===LAST?1e9:voEnd(i)+3+TAIL(li(i));               // camera starts; the card is already tipping
const HIT=5,WT=.3,WD=1.3,RW=4.1,RH=5.6;                   // hit frame after leave, wall thickness, wall distance behind the card, room size
const camZ=(f:number)=>{
  for(let i=0;i<=LAST;i++){
    if(f<leave(i)){const a=Math.max(arrive(i),0);return Z[i]+hold+.32-E(f,a,Math.min(leave(i),TOMB_LEN),0,.6,Easing.out(Easing.quad))}
    if(f<arrive(i+1)){const a=Z[i]+hold-.28,b=Z[i+1]+hold+.32;return E(f,leave(i),arrive(i+1),a,b,Easing.inOut(Easing.quad))}
  }return 0};
const GLYPH=(c:CanvasRenderingContext2D,x:number,y:number,s:number,k:number)=>{ // own simple carvings
  c.save();c.translate(x,y);c.scale(s,s);c.beginPath();
  if(k===0){c.ellipse(0,0,10,5,0,0,7);c.moveTo(3,0);c.arc(0,0,3,0,7);c.moveTo(-4,5);c.lineTo(-7,13)}
  if(k===1){c.moveTo(0,-2);c.ellipse(0,-7,4,6,0,1.6,7.8);c.moveTo(-8,0);c.lineTo(8,0);c.moveTo(0,-1);c.lineTo(0,13)}
  if(k===2){for(let j=-1;j<2;j++){c.moveTo(-10,j*5);for(let q=0;q<5;q++)c.lineTo(-10+(q+1)*4,j*5+(q%2?0:3))}}
  if(k===3){c.moveTo(-9,10);c.lineTo(0,-10);c.lineTo(9,10);c.closePath();c.moveTo(-4,10);c.lineTo(0,1);c.lineTo(4,10)}
  if(k===4){c.arc(0,-2,6,0,7);c.moveTo(-10,8);c.quadraticCurveTo(0,2,10,8)}
  if(k===5){c.moveTo(-8,10);c.lineTo(-8,-3);c.quadraticCurveTo(-4,-12,4,-7);c.lineTo(10,-5);c.lineTo(3,-2);c.quadraticCurveTo(5,8,-3,10);c.closePath()}
  c.stroke();c.restore()};
const stone=(w:number,h:number,bw:number,bh:number,seed:number,gl:boolean)=>canvas(w,h,c=>{
  c.fillStyle='#a8814f';c.fillRect(0,0,w,h);let n=seed;
  for(let y=0,r=0;y<h;y+=bh,r++)for(let x=(r%2?-bw/2:0);x<w;x+=bw){
    const v=rnd(n++)*40-20;c.fillStyle=`rgb(${168+v},${129+v},${79+v*.8})`;c.fillRect(x+3,y+3,bw-6,bh-6);
    c.fillStyle='rgba(255,225,165,.22)';c.fillRect(x+3,y+3,bw-6,5);c.fillStyle='rgba(30,15,0,.4)';c.fillRect(x+3,y+bh-9,bw-6,6);
    c.fillStyle='rgba(35,18,4,.85)';c.fillRect(x-3,y,6,bh);c.fillRect(x,y-3,bw,6);
    if(gl&&rnd(n++)>.35){c.lineWidth=2.2;for(const[dx,s]of[[2,'rgba(255,225,170,.35)'],[0,'rgba(45,22,5,.8)']] as any){c.strokeStyle=s;GLYPH(c,x+bw/2+dx,y+bh/2+dx,bh/38,Math.floor(rnd(n+7)*6))}}
  }
  for(let i=0;i<w*h/40;i++){c.fillStyle=rnd(i+seed)>.5?'rgba(0,0,0,.09)':'rgba(255,235,190,.08)';c.fillRect(rnd(i*3+seed)*w,rnd(i*7+seed)*h,3,3)}
});
// one plane, two faces: the engraved stone and the real card. p 0 = stone, 1 = card (exact picture, untouched); glow = fire inside the lines; crack = the stone breaks
const VS='varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}';
const FS=`uniform sampler2D card,stone,lines,crk;uniform float p,glow,crack,lit,mode;uniform vec3 hot,tint;varying vec2 vUv;
float h(vec2 q){return fract(sin(dot(q,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 q){vec2 i=floor(q),f=fract(q);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
void main(){vec4 c=texture2D(card,vUv);vec3 col=c.rgb;
 if(p<.999){float L=texture2D(lines,vUv).r;vec3 st=texture2D(stone,vUv).rgb*tint;st*=1.-.92*crack*texture2D(crk,vUv).r;st+=hot*L*glow*1.5+hot*.04*glow;
  float z=n(vUv*vec2(9.,13.))*.22+n(vUv*vec2(30.,43.))*.08,r=length((vUv-vec2(.5,.56))*vec2(.69,1.));
  float d=mode<.5?r*1.15+z:mode<1.5?vUv.y*.95+z:mode<2.5?(vUv.x+1.-vUv.y)*.47+z:mode<3.5?max(0.,.78-r*1.15)+z:h(floor(vUv*vec2(5.,7.)))*.85+.05+z*.5;float e=p*1.35-d;
  float k=p<=.001?0.:smoothstep(-.012,.012,e);col=mix(st,c.rgb,k);if(p>.001)col+=hot*2.2*exp(-abs(e)*34.);}
 gl_FragColor=vec4(col*lit,1.);
 #include <colorspace_fragment>
}`;
const crackTex=()=>tex(canvas(512,744,c=>{c.fillStyle='#000';c.fillRect(0,0,512,744);c.strokeStyle='#fff';c.lineCap='round';
  for(let i=0;i<13;i++){let x=250+rnd(i)*30,y=360+rnd(i+3)*40,a=i/13*6.28+rnd(i+20)*.4;for(let k=0;k<16;k++){c.lineWidth=Math.max(1.5,8-k*.5);c.beginPath();c.moveTo(x,y);a+=(rnd(i*31+k)-.5)*1.1;x+=Math.cos(a)*32;y+=Math.sin(a)*38;c.lineTo(x,y);c.stroke();if(rnd(i*17+k)>.72){c.lineWidth=2.5;c.beginPath();c.moveTo(x,y);c.lineTo(x+Math.cos(a+1)*60,y+Math.sin(a+1)*60);c.stroke()}}}}));
const flameTex=()=>tex(canvas(128,256,c=>{const g=c.createRadialGradient(64,190,4,64,170,150);g.addColorStop(0,'#fffbe0');g.addColorStop(.25,'#ffe071');g.addColorStop(.55,'#ff9420');g.addColorStop(1,'#e0380a');c.filter='blur(3px)';c.fillStyle=g;c.beginPath();c.moveTo(64,8);c.bezierCurveTo(78,80,118,120,110,185);c.bezierCurveTo(104,240,24,240,18,185);c.bezierCurveTo(12,130,54,90,64,8);c.fill()}));
// when a card is stone and when it is alive (frames)
type L={wake?:number;price?:number};
const wakeAt=(i:number)=>Math.max(Math.max(arrive(i),0)+4,starts[li(i)]+fr((V[li(i)] as L).wake??0)-6),WAKE=17;     // the card comes alive as its name is said
const priceAt=(i:number)=>starts[li(i)]+fr((V[li(i)] as L).price??V[li(i)].dur*.45)-4;                             // the new price lights up as it is said
// how each card gets to its spot (weekly/reel_plan.py moves: new every day): stand, rise from the floor, slide out of a side wall, drop from above, spin
const enter=(i:number,f:number)=>{const k=cards[i].enter;if(i===0||!k||k==='stand')return{x:0,y:0,r:0};const a=leave(i-1)+9,b=arrive(i)-1;
  if(k==='rise')return{x:0,y:E(f,a,b,-4.5,0,Easing.out(Easing.cubic)),r:0};
  if(k==='spin')return{x:0,y:0,r:E(f,a,b+5,Math.PI*1.5,0,Easing.out(Easing.cubic))};
  if(k==='drop')return{x:0,y:E(f,a,b-3,6,0,Easing.bounce),r:0};
  return{x:E(f,a,b,k==='left'?-3.4:3.4,0,Easing.out(Easing.cubic)),y:0,r:0}};
const ST=(c:C)=>c.img.replace('cards/','stone/'),LN=(c:C)=>ST(c).replace('.jpg','-l.png');
const HOT=(up:boolean)=>up?'#ffd45a':'#ff5a3c';
const txt=(c:CanvasRenderingContext2D,s:string,x:number,y:number,size:number,max:number)=>{c.font=`900 ${size}px ${CINZEL.fontFamily}`;const w=c.measureText(s).width;if(w>max)c.font=`900 ${size*max/w}px ${CINZEL.fontFamily}`;c.fillText(s,x,y)};
const slab=(k:C,part:'base'|'now')=>canvas(1600,620,c=>{
  c.textAlign='center';c.textBaseline='middle';const up=k.dir==='up';
  if(part==='base'){
    c.fillStyle='#1b0f05';c.fillRect(0,0,1600,620);c.strokeStyle='#c99a45';c.lineWidth=10;c.strokeRect(14,14,1572,592);c.lineWidth=3;c.strokeRect(34,34,1532,552);
    c.fillStyle='#fff3d6';txt(c,k.name.toUpperCase(),800,105,96,1460);
    c.fillStyle='#d8b377';txt(c,sub(k).toUpperCase(),800,192,46,1400);
    c.fillStyle='#d9c39a';txt(c,money(k.before),330,390,150,520);c.fillStyle='#b99a66';txt(c,D.then.toUpperCase(),330,510,52,400);
  }else{
    c.shadowColor=up?'#ff9d00':'#ff2a00';c.shadowBlur=34;c.fillStyle=HOT(up);
    c.beginPath();c.moveTo(610,350);c.lineTo(690,350);c.lineTo(690,320);c.lineTo(745,390);c.lineTo(690,460);c.lineTo(690,430);c.lineTo(610,430);c.fill();
    c.fillStyle='#fff6dc';txt(c,money(k.now),1150,372,220,720);c.fillStyle=HOT(up);txt(c,`${pct(k)}  ·  ${D.now.toUpperCase()}`,1150,520,82,760);
  }});
// the wall is cut into pieces around the point where the card hits (Voronoi cells); pieces fly back, spin, drop on the floor
type Pc={g:THREE.BufferGeometry;x:number;y:number;d:number;r:number[];stay:boolean};
const clip=(p:number[][],mx:number,my:number,nx:number,ny:number)=>{const o:number[][]=[];for(let i=0;i<p.length;i++){const a=p[i],b=p[(i+1)%p.length],da=(a[0]-mx)*nx+(a[1]-my)*ny,db=(b[0]-mx)*nx+(b[1]-my)*ny;if(da<=0)o.push(a);if(da*db<0){const t=da/(da-db);o.push([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t])}}return o};
const IY=3.75;
const pieces=(seed:number):Pc[]=>{const S:number[][]=[];
  for(let k=0;k<110;k++){const a=rnd(k*3+seed)*6.283,q=Math.pow(rnd(k*7+seed+1),.75)*3.6;const x=Math.cos(a)*q*.75,y=IY+Math.sin(a)*q*1.15;if(Math.abs(x)<RW/2-.03&&y>.03&&y<RH-.03)S.push([x,y])}
  for(let k=0;k<26;k++)S.push([(rnd(k+seed*2)-.5)*(RW-.1),rnd(k*5+seed)*(RH-.1)+.05]);
  return S.flatMap(([x,y],i)=>{let p=[[-RW/2,0],[RW/2,0],[RW/2,RH],[-RW/2,RH]];S.forEach(([u,v],j)=>{if(j!==i&&p.length)p=clip(p,(x+u)/2,(y+v)/2,u-x,v-y)});if(p.length<3)return[];
    const cx=p.reduce((s,q)=>s+q[0],0)/p.length,cy=p.reduce((s,q)=>s+q[1],0)/p.length;
    const g=new THREE.ExtrudeGeometry(new THREE.Shape(p.map(q=>new THREE.Vector2(q[0]-cx,q[1]-cy))),{depth:WT,bevelEnabled:false});
    const P=g.attributes.position,U=g.attributes.uv;for(let k=0;k<P.count;k++)U.setXY(k,(P.getX(k)+cx+RW/2)/RW,(P.getY(k)+cy)/RH);
    const edge=Math.max(...p.map(q=>Math.max(Math.abs(q[0])/(RW/2),q[1]/RH>.999?1:0)))>.995;
    return [{g,x:cx,y:cy,d:Math.hypot(cx,cy-IY),r:[0,1,2,3,4].map(k=>rnd(i*11+k*5+seed)-.5),stay:edge&&(Math.abs(cx)>1.55||cy>RH-.45)}]})};
const Wall:React.FC<{z:number;f:number;hit:number;pc:Pc[];mt:THREE.Material[]}>=({z,f,hit,pc,mt})=>{
  if(f<hit)return <mesh position={[0,RH/2,z-WT/2]} material={mt[2]}><boxGeometry args={[RW,RH,WT]}/></mesh>;
  return <>{pc.map((p,i)=>{const t=Math.max(0,(f-hit-p.d*1.1)/30),[a,b,c,d,e]=p.r;
    if(p.stay){const j=t>0?Math.max(0,1-t*3)*.03:0;return <mesh key={i} geometry={p.g} material={mt} position={[p.x+a*j,p.y+b*j,z-WT-Math.min(t,.2)*.3*(c+.5)]} rotation={[a*Math.min(t,.15)*.5,b*Math.min(t,.15)*.5,0]}/>}
    const near=Math.max(0,1-p.d/3.4),ang=Math.atan2(p.y-IY,p.x),sp=2.2+near*3.2;
    const fl=.12+.1*(a+.5),vy=Math.sin(ang)*sp*.8+1.2+d*2,y0=p.y,G_=17;let y=y0+vy*t-G_*t*t/2,tt=t;
    if(y<fl){tt=(vy+Math.sqrt(vy*vy+2*G_*Math.max(0,y0-fl)))/G_;y=fl}
    const u=Math.min(t,tt),k=y===fl&&t>tt?1:0;
    const x=Math.max(-RW/2+.15,Math.min(RW/2-.15,p.x+(Math.cos(ang)*sp*1.15+e*1.5)*u));
    return <mesh key={i} geometry={p.g} material={mt} position={[x,y,z-WT-(5+near*12+c*5)*u]} rotation={k?[-Math.PI/2,0,c*6]:[-(2+a*9)*u,b*10*u,c*8*u]}/>})}</>};
const Cam:React.FC<{f:number}>=({f})=>{const {camera}=useThree();
  let sh=0;cards.forEach((_,i)=>{const d=f-leave(i)-HIT;if(d>=0&&d<16)sh+=(1-d/16)*.085});
  const d4=f-starts[NU];if(d4>0&&d4<40)sh+=.05*Math.sin(Math.PI*d4/40);
  const walk=Math.abs(camZ(f+1)-camZ(f))*.12;
  camera.position.set(Math.sin(f*.5)*walk*.4+Math.sin(f*2.9)*sh,2.05+Math.abs(Math.sin(f*.42))*walk*.5+Math.cos(f*3.7)*sh,camZ(f));
  camera.rotation.set(0,0,Math.sin(f*.03)*.006+Math.sin(f*.4)*walk*.05);camera.updateMatrixWorld();return null};
const Flame:React.FC<{x:number;y:number;z:number;f:number;k:number;red:boolean;g:THREE.Texture;fl:THREE.Texture}>=({x,y,z,f,k,red,g,fl})=><group position={[x,y,z]}>
  {[0,1,2].map(j=>{const w=1+.16*Math.sin(f*(.9+j*.23)+k*2+j*2),hh=1+.2*Math.sin(f*(.7+j*.31)+k+j);return <sprite key={j} center={new THREE.Vector2(.5,.1)} position={[Math.sin(f*.5+j*2+k)*.02,-.08,j*.01]} scale={[[.34,.24,.13][j]*w,[.72,.5,.27][j]*hh,1]}><spriteMaterial map={fl} color={red?['#ff3a1a','#ff7a48','#ffe0c0'][j]:['#ff9a48','#ffd08a','#ffffff'][j]} transparent opacity={[.85,.9,1][j]} fog={false} toneMapped={false} depthWrite={false}/></sprite>})}
  <sprite scale={[2.2,2.2,1]}><spriteMaterial map={g} color={red?'#ff2a10':'#ff8a20'} blending={THREE.AdditiveBlending} transparent opacity={.07+.02*Math.sin(f*.9+k)} depthWrite={false}/></sprite>
  <mesh position={[0,-.13,0]}><cylinderGeometry args={[.2,.1,.2,14]}/><meshStandardMaterial color="#8a5c22" metalness={.65} roughness={.45}/></mesh>
  <mesh position={[0,-.23-(y-.23)/2,0]}><cylinderGeometry args={[.035,.07,y-.23,8]}/><meshStandardMaterial color="#5a3a16" metalness={.6} roughness={.5}/></mesh></group>;
const Scene:React.FC<{f:number;m:Record<string,HTMLImageElement>}>=({f,m})=>{
  const t=useMemo(()=>{const wall=stone(1024,1024,256,128,3,true),fl=stone(1024,1024,256,256,99,false),mw=tex(m['stone/wall.jpg']),pit=new THREE.MeshStandardMaterial({color:'#7a5227',roughness:1}),face=new THREE.MeshStandardMaterial({map:mw,roughness:.88,emissiveMap:mw,emissive:new THREE.Color('#ffb070'),emissiveIntensity:.3});
    const mats=[face,pit,face],pcs=Z.map((_,i)=>i<LAST?pieces(i*13+5):[]);
    const cr=crackTex(),cd=cards.map(c=>tex(m[c.img]));return{u:cards.map((c,i)=>({card:{value:cd[i]},stone:{value:tex(m[ST(c)])},lines:{value:tex(m[LN(c)])},crk:{value:cr},p:{value:0},glow:{value:0},crack:{value:0},mode:{value:c.reveal??0},lit:{value:1},hot:{value:new THREE.Color(i>=NU?'#ff3a10':'#2fc4ff')},tint:{value:new THREE.Color(i>=NU?'#e88468':'#ffd9ae')}})),fl:flameTex(),wall:tex(wall,[30,1.6]),floor:tex(fl,[1,36]),mats,pcs,g:glowTex(),aura:tex(canvas(700,880,c=>{const x=170,y=180,w=360,h=520;for(let b=0;b<4;b++){c.shadowColor='#fff';c.shadowBlur=[150,90,45,16][b];c.fillStyle='#fff';c.beginPath();c.roundRect(x,y,w,h,20);c.fill()}
      for(let k=0;k<70;k++){const e=rnd(k),q=rnd(k+99),px=q<.25?x:q<.5?x+w:x+e*w,py=q<.5?y+e*h:y,l=60+rnd(k+7)*90,g=c.createLinearGradient(0,py,0,py-l);g.addColorStop(0,'rgba(255,255,255,.35)');g.addColorStop(1,'rgba(255,255,255,0)');c.shadowBlur=10;c.fillStyle=g;c.beginPath();c.moveTo(px-14,py);c.quadraticCurveTo(px-6,py-l*.5,px+(rnd(k+3)-.5)*30,py-l);c.quadraticCurveTo(px+8,py-l*.5,px+14,py);c.fill()}})),base:cards.map(c=>tex(slab(c,'base'))),now:cards.map(c=>tex(slab(c,'now')))}},[]);
  const cz=camZ(f),L=170;
  const near=Z.map((z,i)=>({z,i})).filter(o=>o.z<cz+1&&o.z>cz-34);
  return <>
    <Cam f={f}/><fog attach="fog" args={['#120803',7,30]}/><color attach="background" args={['#0a0402']}/>
    <ambientLight intensity={.3} color="#ffcf95"/>
    <pointLight position={[0,2.6,cz-1]} intensity={4.5} color="#ffbe78" distance={12}/>
    {(()=>{const i=Math.max(0,cards.findIndex((_,j)=>f<leave(j)+34)),d=f-leave(i)-HIT,k=d<0||d>26?0:Math.pow(1-d/26,1.2);return <><pointLight position={[0,2.6,Z[i]-WD+1.1]} intensity={34*k} color={i>=NU?'#ff7a4a':'#ffd9a0'} distance={14}/><pointLight position={[0,3.4,Z[i]-WD-3.5]} intensity={26*k} color={i>=NU?'#ff6a3c':'#ffc27a'} distance={12}/></>})()}
    {near.slice(0,3).map(({z,i})=>[-1,1].map(s=><pointLight key={`${i}${s}`} position={[s*1.2,3.3,z+1.1]} intensity={(i>=NU?8.5:7.5)*(1+.13*Math.sin(f*.7+i*3+s)+.08*Math.sin(f*1.9+s))} color={i>=NU?'#ff4a24':'#ff9c3c'} distance={10}/>))}
    {[-1,1].map(s=><mesh key={s} position={[s*RW/2,RH/2,10-L/2]} rotation={[0,-s*Math.PI/2,0]}><planeGeometry args={[L,RH]}/><meshStandardMaterial map={t.wall} roughness={.95}/></mesh>)}
    <mesh rotation={[-Math.PI/2,0,0]} position={[0,0,10-L/2]}><planeGeometry args={[RW,L]}/><meshStandardMaterial map={t.floor} roughness={.9}/></mesh>
    <mesh rotation={[Math.PI/2,0,0]} position={[0,RH,10-L/2]}><planeGeometry args={[RW,L]}/><meshStandardMaterial map={t.floor} color="#8a6a48" roughness={1}/></mesh>
    {near.map(({z,i})=>{const c=cards[i],up=c.dir==='up',lv=leave(i),q=f-lv;
      const hit=lv+HIT,A=Math.asin(WD/4.25),tip=i===LAST||q<-9?0:f<hit?A*Math.pow((q+9)/(HIT+9),2.4):Math.min(Math.PI/2-.03,A+(Math.PI/2-A)*Math.pow((f-hit)/10,1.5));
      const at=priceAt(i),on=E(f,at,at+7,0,1),fl=E(f,at,at+16,1,0),en=enter(i,f);
      const w=wakeAt(i),pet=i>=NU&&i<LAST?E(f,lv-20,lv-9,0,1,n=>n):0,p=E(f,w,w+WAKE,0,1,Easing.inOut(Easing.quad))*(1-pet),gl=Math.max(i===0?E(f,w+6,w+WAKE,1,0):E(f,w-20,w,0,1)*E(f,w+6,w+WAKE,1,0),pet>0?.8*(1-pet):0),crack=i>=NU?E(f,lv-11,lv-3,0,1):0;
      const sway=i===LAST?1:E(f,lv-22,lv-9,1,0),lit=i>=NU?E(f,starts[NU+1]-14,starts[NU+1]-2,0,1):1;if(lit<=0)return null;
      const au=gl*(1+.15*Math.sin(f*.8)),hot=up?'#39c8ff':'#ff3a18';
      return <React.Fragment key={i}><Wall z={z-WD} f={f} hit={i===LAST?1e9:hit} pc={t.pcs[i]} mt={t.mats}/><group position={[en.x,en.y,z]} rotation={[-tip,en.r,0]}>
        <mesh position={[0,2.12,-.12]}><boxGeometry args={[2.06,4.24,.2]}/><meshStandardMaterial map={t.wall} color="#b98a55" roughness={.9}/></mesh>
        <mesh position={[0,.24,-.05]}><boxGeometry args={[2.5,.48,.34]}/><meshStandardMaterial color="#c39058" emissive="#3a2008" emissiveIntensity={.8} roughness={.85}/></mesh>
        {au>.02&&<mesh position={[0,2.79,-.24]}><planeGeometry args={[3.5,4.4]}/><meshBasicMaterial map={t.aura} color={hot} transparent opacity={Math.min(1,au*.95)} blending={THREE.AdditiveBlending} depthWrite={false} fog={false} toneMapped={false}/></mesh>}
        <mesh position={[0,2.79,.03]}><boxGeometry args={[1.98,2.8,.08]}/><meshStandardMaterial color="#c8952f" metalness={.75} roughness={.35} emissive="#5a3500" emissiveIntensity={.5}/></mesh>
        <group position={[0,2.79,.31]} rotation={[Math.sin(f*.05+i)*.035*sway,Math.sin(f*.065+i*2)*.13*sway,0]}>
          <mesh position={[0,0,-.012]}><boxGeometry args={[1.8,2.62,.02]}/><meshBasicMaterial color="#111"/></mesh>
          <mesh><planeGeometry args={[1.784,2.6]}/><shaderMaterial key={'s'+i} vertexShader={VS} fragmentShader={FS} uniforms={t.u[i]} uniforms-p-value={p} uniforms-glow-value={gl*(1+.12*Math.sin(f*1.1))} uniforms-crack-value={crack} uniforms-lit-value={lit}/></mesh></group>
        <mesh position={[0,.955,.1]}><planeGeometry args={[2.44,.945]}/><meshBasicMaterial map={t.base[i]} toneMapped={false} fog={false}/></mesh>
        <mesh position={[0,.955,.115]}><planeGeometry args={[2.44,.945]}/><meshBasicMaterial map={t.now[i]} transparent opacity={on} toneMapped={false} fog={false} depthWrite={false}/></mesh>
        {fl>0&&fl<1&&<sprite position={[.5,.98,.3]} scale={[3*fl+1,1.6*fl+.4,1]}><spriteMaterial map={t.g} color={up?'#ffb52e':'#ff3a18'} blending={THREE.AdditiveBlending} transparent opacity={fl*.8} depthWrite={false}/></sprite>}
      </group></React.Fragment>})}
    {near.map(({z,i})=>[-1,1].map(s=><Flame key={`${i}${s}`} x={s*1.62} y={.8} z={z-.55} f={f} k={i*2+s} red={i>=NU} g={t.g} fl={t.fl}/>))}
    {Array.from({length:90},(_,k)=>{const z=cz-1.5-rnd(k)*9,y=(rnd(k+50)*5+f*.006*(1+rnd(k)))%5;return <sprite key={k} position={[(k%2?1:-1)*(1.05+rnd(k+9)*.5)+Math.sin(f*.02+k)*.05,y,z]} scale={[.025,.025,1]}><spriteMaterial map={t.g} color="#ffcf8a" transparent opacity={.5} blending={THREE.AdditiveBlending} depthWrite={false}/></sprite>})}
    {cards.map((c,i)=>{const d=f-leave(i)-HIT;if(i===LAST||d<0||d>30)return null;return Array.from({length:26},(_,k)=>{const a=rnd(k+i)*6.28,q=.4+rnd(k*3+i)*1.3+d*.045;return <sprite key={`${i}-${k}`} position={[Math.cos(a)*q*1.1,Math.max(.3,IY-.6+Math.sin(a)*q*1.3-d*.03),Z[i]-WD-.2+(rnd(k*5)-.5)*1.2-d*.06*rnd(k*9)]} scale={[1+d*.07,.9+d*.06,1]}><spriteMaterial map={t.g} color={i>=NU?'#8a4a30':'#a07c4e'} transparent opacity={.5*Math.pow(1-d/30,1.4)*E(d,0,2,.3,1)} depthWrite={false}/></sprite>})})}
  </>};
export const Tomb:React.FC=()=>{const f=useCurrentFrame();const m=useImgs(['stone/wall.jpg',...cards.flatMap(c=>[c.img,ST(c),LN(c)])]);if(!m)return null;
  const nt=Math.min(1,...cards.map((_,i)=>i===LAST?1:Math.max(E(f,leave(i)-6,leave(i)-1,1,0),E(f,arrive(i+1)-8,arrive(i+1),0,1))));
  const a=starts[NU]-6,b=starts[NU+1]-10,o=Math.min(E(f,a,a+8,0,1),E(f,b-6,b,1,0));
  return <AbsoluteFill style={{background:'#000'}}>
    <ThreeCanvas width={1080} height={1920} camera={{fov:50,near:.05,far:60}} gl={{antialias:true}}><Scene f={f} m={m}/></ThreeCanvas>
    <AbsoluteFill style={{background:'radial-gradient(ellipse at 50% 45%,transparent 58%,rgba(0,0,0,.6) 100%)'}}/>
    {o>0&&<div style={{position:'absolute',left:90,width:800,top:690,textAlign:'center',fontFamily:CINZEL.fontFamily,fontWeight:900,fontSize:96,lineHeight:1.1,color:'#ffe2b0',opacity:o,textShadow:'0 0 40px #ff3a10,0 6px 14px #000',transform:`scale(${1+(f-a)*.0015})`}}>NOT EVERYTHING SURVIVES</div>}
    <div style={{position:'absolute',bottom:300,left:90,width:800,textAlign:'center',fontFamily:CINZEL.fontFamily,fontWeight:700,fontSize:24,opacity:nt,color:'rgba(255,230,190,.75)',textShadow:'0 2px 5px #000'}}>TCGplayer market prices · a guide, not advice</div>
    {V.map((l,i)=><Snd key={i} at={starts[i]} s={l.file} v={1}/>)}
    <Audio src={staticFile('sfx/wind.wav')} volume={.35}/>
    {cards.map((c,i)=><React.Fragment key={i}>
      {i<LAST&&<>{i>=NU&&<Snd at={leave(i)-19} s="petrify" v={.25}/>}<Snd at={leave(i)-7} s="stone" v={.16}/><Snd at={leave(i)+HIT} s="smash" v={.6}/></>}
      <Snd at={wakeAt(i)-6} s="awaken" v={.2}/><Snd at={priceAt(i)} s={i<NU?'ignite':'fire'} v={i<NU?.22:.4}/></React.Fragment>)}
    <Snd at={starts[NU]-6} s="boom" v={.6}/>
  </AbsoluteFill>};
