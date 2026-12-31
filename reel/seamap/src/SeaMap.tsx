// Sea map: an old chart that came alive. The ship sails from island to island, one card on each. Risers come UP out of the sea, drops go down in a storm.
import React,{useMemo} from 'react';
import {AbsoluteFill,Audio,Easing,staticFile,useCurrentFrame} from 'remotion';
import {ThreeCanvas} from '@remotion/three';
import {useThree} from '@react-three/fiber';
import * as THREE from 'three';
import {C,D,E,FELL,PASSION,PIRATA,Snd,VO,canvas,fr,glowTex,money,pct,rnd,sub,tex,useImgs} from './lib';
const V=VO.map,GAP=33,cards=D.cards as (C&{enter?:string})[],N=cards.length,U=cards.filter(c=>c.dir==='up').length;
// which place a card stands at: risers 0 palms, 1 volcano, 2 lighthouse, 3 fort; drops 4 rocks, 5 broken ship, 6 wreck; the last drop always 7, the whirlpool
const K=cards.map((_,i)=>i<U?i:i===N-1?7:4+i-U),LAST=N-1;
const TAIL=(k:number)=>k===0||k===U?0:10;              // the new price stays readable before we sail on
const starts:number[]=[];{let t=5;V.forEach((l,k)=>{starts.push(t);t+=fr(l.dur)+GAP+TAIL(k)})}
export const MAP_LEN=starts[N]+fr(V[N].dur)+45;
const li=(i:number)=>i<U?i:i+1;
const voEnd=(i:number)=>starts[li(i)]+fr(V[li(i)].dur);
const leave=(i:number)=>i===LAST?1e9:voEnd(i)-1+TAIL(li(i));
const arrive=(i:number)=>i===0?-60:starts[li(i)]+6;
const nowAt=(i:number)=>starts[li(i)]+fr((V[li(i)] as {price?:number}).price??V[li(i)].dur*.42)-4;         // the new price lights up as it is said
// how the hanging card comes in (weekly/reel_plan.py moves: new every day): stand, spin on its ropes, swing, drop from the beam, unroll like a sail
const enter=(i:number,f:number)=>{const k=cards[i].enter,a=i===0?0:arrive(i)-8,q=(n:number,x:number,e:(t:number)=>number=Easing.out(Easing.cubic))=>E(f,a,a+n,x,0,e),r={y:0,ry:0,rz:0,sy:1};
  if(k==='spin')r.ry=q(30,Math.PI*2);else if(k==='swing'){const d=Math.max(0,f-a);r.rz=.42*Math.exp(-d/13)*Math.cos(d*.24)}
  else if(k==='drop'&&i>0)r.y=q(20,5.5,Easing.bounce);else if(k==='unroll')r.sy=1-q(18,i===0?.55:.96);return r};
const STORM=(f:number)=>E(f,leave(U-1)+6,starts[U]+26,0,1);
type V3=[number,number,number];
const X=[0,5,-4,4,-2,5,-4,1],P=cards.map((_,i)=>new THREE.Vector3(X[i<U?i:4+i-U],0,-i*15-(i>=U?9:0)));
const YAW=P.map((p,i)=>i===0?0:Math.atan2(-(p.x-P[i-1].x),-(p.z-P[i-1].z))*.75);          // which way we look at stop i
const dir=(i:number)=>new THREE.Vector3(-Math.sin(YAW[i]),0,-Math.cos(YAW[i])),right=(i:number)=>new THREE.Vector3(Math.cos(YAW[i]),0,-Math.sin(YAW[i]));
const DIST=6.6,CY=3.35,LY=2.15,PITCH=Math.atan2(CY-LY,DIST);
const at=(i:number,fwd:number,rt:number,y:number)=>P[i].clone().addScaledVector(dir(i),fwd).addScaledVector(right(i),rt).setY(y);
const side=(i:number)=>i<LAST?(P[i+1].x>P[i].x?1:-1):1;
const camC=P.map((_,i)=>i===LAST?null:new THREE.CatmullRomCurve3([at(i,-DIST+.5,0,CY),at(i,-2.9,side(i)*2.7,K[i]===3?6.8:5.4),at(i,3.2,side(i)*4.4,K[i]===3?10:7.6),at(i+1,-DIST-3.4,0,4.9),at(i+1,-DIST,0,CY)],false,'centripetal'));
const shipSide=(i:number)=>i===0?-1:-side(i-1);
const shipC=P.map((_,i)=>i===LAST?null:new THREE.CatmullRomCurve3([at(i,-1.7,shipSide(i)*.62,0),at(i,-.9,side(i)*2.6,0),at(i,3.5,side(i)*4.2,0),at(i+1,-5.5,-side(i)*.2,0),at(i+1,-1.7,shipSide(i+1)*.62,0)],false,'centripetal'));
const Q=Easing.inOut(Easing.cubic);
const seg=(f:number)=>{for(let i=0;i<N;i++){if(f<leave(i))return{i,k:0};if(f<arrive(i+1))return{i,k:(f-leave(i))/(arrive(i+1)-leave(i))}}return{i:LAST,k:0}};
const amp=(f:number)=>.1+.2*STORM(f);
const wave=(x:number,z:number,t:number,a:number)=>a*(Math.sin(x*.55+t*1.3)*.5+Math.sin(z*.7-t*1.1+x*.2)*.5+Math.sin((x+z)*1.3+t*2)*.22);
const BOLTS=[starts[U]+48,...cards.flatMap((_,i)=>i<U?[]:i===LAST?[arrive(i)+52]:[arrive(i)+[20,34,30][(i-U)%3],leave(i)+[16,18,14][(i-U)%3]])];
const flash=(f:number)=>BOLTS.reduce((m,b)=>{const d=f-b;return d<0||d>14?m:Math.max(m,(d<3?1:d<5?.25:Math.pow(1-(d-5)/9,2)*.8))},0);
const NOISE=`float h2(vec2 q){return fract(sin(dot(q,vec2(127.1,311.7)))*43758.5453);}
float vn(vec2 q){vec2 i=floor(q),f=fract(q);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 q){return vn(q)*.5+vn(q*2.1)*.27+vn(q*4.3)*.14+vn(q*8.7)*.09;}`;
const SKYC=`vec3 hor(float s,float fl){return mix(vec3(.10,.20,.27),vec3(.24,.095,.125),s)+fl*vec3(.30,.27,.42);}`;
const SEA_V=`uniform float t,a;uniform vec3 whirl;varying vec3 w;
void main(){vec4 q=modelMatrix*vec4(position,1.);float x=q.x,z=q.z;
 q.y=a*(sin(x*.55+t*1.3)*.5+sin(z*.7-t*1.1+x*.2)*.5+sin((x+z)*1.3+t*2.)*.22);
 float r=length(q.xz-whirl.xy);q.y-=whirl.z*3.4*exp(-r*r/7.);w=q.xyz;gl_Position=projectionMatrix*viewMatrix*q;}`;
const SEA_F=`uniform float t,storm,fl;uniform sampler2D ink,rose;uniform vec4 isl[8];uniform vec3 whirl,ship;uniform vec4 roses[7];varying vec3 w;${NOISE}${SKYC}
void main(){vec3 n=normalize(cross(dFdx(w),dFdy(w)));if(n.y<0.)n=-n;vec2 p=w.xz;float dist=length(cameraPosition-w);
 float g=fbm(p*.35),gr=fbm(p*7.);
 vec3 deep=mix(vec3(.018,.088,.118),vec3(.075,.024,.046),storm),mid=mix(vec3(.040,.205,.235),vec3(.215,.062,.092),storm);
 vec3 col=mix(deep,mid,g*.9+n.x*.9+n.z*.5)*(.8+.4*gr);
 vec3 gold=mix(vec3(.93,.72,.36),vec3(1.,.36,.22),storm);
 vec2 wp=p;float wr=length(p-whirl.xy);
 if(whirl.z>.01){float an=atan(p.y-whirl.y,p.x-whirl.x);float sp=sin(an*3.+wr*2.6+t*5.);float m=whirl.z*smoothstep(6.,1.,wr);col+=gold*.55*m*smoothstep(.72,1.,sp);col*=1.-.75*whirl.z*exp(-wr*wr/1.6);}
 float iv=texture2D(ink,p/4.2+vec2(sin(t*.35)*.03,t*.012)).r;float near=9.;float d0;
 for(int i=0;i<8;i++){if(isl[i].w<.02)continue;vec2 v=p-isl[i].xy;d0=length(v)-isl[i].z*(.86+.3*vn(normalize(v)*1.7+isl[i].xy));near=min(near,d0/max(isl[i].w,.05));}
 float coast=smoothstep(3.2,.2,near);
 float ring=smoothstep(.80,.93,sin(near*7.5-t*2.)*.5+.5)*coast*smoothstep(-.6,.1,near);
 col+=gold*iv*.34*(1.-coast)*smoothstep(30.,8.,dist);col+=gold*ring*.6;
 col=mix(col,vec3(.93,.95,.90),smoothstep(.34,.0,abs(near-.06)+.22*fbm(p*3.+t*.5))*.75);
 vec2 gd=abs(fract(p/7.5)-.5);float ln=smoothstep(.006,.0015,min(.5-gd.x,.5-gd.y));col+=gold*ln*.28*smoothstep(34.,10.,dist);
 for(int i=0;i<7;i++){vec2 u=(p-roses[i].xy)/roses[i].z*.5+.5;if(u.x>0.&&u.x<1.&&u.y>0.&&u.y<1.)col+=gold*texture2D(rose,vec2(u.x,1.-u.y)).r*.62;}
 vec2 sv=p-ship.xy;float c=cos(ship.z),s=sin(ship.z);vec2 sl=vec2(sv.x*c-sv.y*s,sv.x*s+sv.y*c);
 float wake=smoothstep(.16+sl.y*.13,.0,abs(abs(sl.x)-.16-sl.y*.2))*smoothstep(3.,.0,sl.y)*step(-.4,sl.y);float fo=smoothstep(.42,.62,fbm(p*5.-vec2(0.,t)));col+=vec3(.75,.85,.85)*(wake*fo*.7+.35*fo*smoothstep(.3,.0,abs(sl.x))*smoothstep(2.6,.0,sl.y)*step(-.3,sl.y));
 vec3 vd=normalize(cameraPosition-w),hv=normalize(vd+normalize(vec3(.35,.5,-1.)));col+=mix(vec3(.75,.85,.8),vec3(.8,.35,.3),storm)*pow(max(dot(n,hv),0.),70.)*.5;
 col+=fl*vec3(.20,.17,.28)*(.4+n.x+gr*.5);
 float fg=1.-exp(-pow(dist/27.,2.2));gl_FragColor=vec4(mix(col,hor(storm,fl),clamp(fg,0.,1.)),1.);
}`;
const SKY_V=`varying vec3 d;void main(){d=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`;
const SKY_F=`uniform float t,storm,fl;varying vec3 d;${NOISE}${SKYC}
void main(){vec3 v=normalize(d);float y=max(v.y,0.);vec3 top=mix(vec3(.012,.026,.062),vec3(.020,.008,.022),storm);vec3 col=mix(hor(storm,fl),top,pow(smoothstep(0.,.62,y),.7));
 vec2 q=vec2(atan(v.x,-v.z),v.y);
 vec2 s=q*46.,id=floor(s);float r=h2(id);vec2 c=fract(s)-.5;float st=step(.90,r)*smoothstep(.16,.0,length(c-(vec2(h2(id+3.),h2(id+7.))-.5)*.6))*(.55+.45*sin(t*3.+r*90.));col+=vec3(1.,.9,.7)*st*(1.-storm)*smoothstep(.06,.25,y)*.9;
 vec2 mv=q-vec2(.33,.34);float m=length(mv);col+=(1.-storm*.92)*(vec3(1.,.93,.74)*smoothstep(.088,.083,m)*(.86+.2*vn(mv*38.))+vec3(.55,.52,.36)*exp(-m*7.)*.5);
 float cl=fbm(vec2(q.x*2.6+t*(.02+.06*storm),q.y*7.));float cm=smoothstep(.46-.16*storm,.78,cl);
 col=mix(col,mix(vec3(.085,.135,.175),vec3(.20,.085,.115),storm)+fl*vec3(.62,.55,.80)*cl,cm*(.5+.42*storm)*smoothstep(-.02,.12,y));
 gl_FragColor=vec4(col,1.);}`;
// island land: parchment hills with ink height lines, like the drawing on a chart
const LAND_V=`varying vec3 w,o;varying float hh;void main(){hh=position.y;o=position;vec4 q=modelMatrix*vec4(position,1.);w=q.xyz;gl_Position=projectionMatrix*viewMatrix*q;}`;
const LAND_F=`uniform float storm,fl;uniform vec3 tint,hot;uniform float lava;varying vec3 w,o;varying float hh;${NOISE}${SKYC}
void main(){vec3 n=normalize(cross(dFdx(w),dFdy(w)));if(dot(n,cameraPosition-w)<0.)n=-n;float dist=length(cameraPosition-w);
 float g=fbm(o.xz*2.2+o.y);vec3 col=tint*(.62+.55*g);
 float k=hh*3.1+g*.35;float ln=1.-smoothstep(.0,.10,abs(fract(k)-.5)/max(fwidth(k),.02)*.05);col*=1.-.55*ln;
 float hat=smoothstep(.55,.9,sin((o.x*1.2+o.y*2.4+o.z*.7)*17.)*.5+.5)*smoothstep(.75,.35,n.y);col*=1.-.38*hat;
 float moon=max(dot(n,normalize(vec3(.45,.6,-.55))),0.),warm=max(dot(n,normalize(vec3(-.25,.45,.9))),0.);
 vec3 L=mix(vec3(.30,.40,.52),vec3(.62,.40,.50),storm)*(.55+moon*1.1)+mix(vec3(1.,.72,.42),vec3(.95,.40,.28),storm)*warm*.85+fl*vec3(.8,.75,1.)*moon;
 col*=L;col=mix(col,col*vec3(.35,.42,.45),smoothstep(.35,.0,w.y));col+=hot*lava*smoothstep(.75,1.,hh/4.1)*(.7+.6*g);
 float cr=smoothstep(.055,.0,abs(vn(o.xz*2.4+vec2(o.y*.5))-.5))*smoothstep(1.4,3.4,hh);col+=hot*lava*cr*1.6;
 float fg=1.-exp(-pow(dist/30.,2.2));gl_FragColor=vec4(mix(col,hor(storm,fl),clamp(fg,0.,1.)),1.);
}`;
const nz=(x:number,y:number)=>{const i=Math.floor(x),j=Math.floor(y),u=x-i,v=y-j,s=(a:number)=>a*a*(3-2*a),r=(a:number,b:number)=>rnd(a*57.3+b*131.7);const p=r(i,j)+(r(i+1,j)-r(i,j))*s(u),q=r(i,j+1)+(r(i+1,j+1)-r(i,j+1))*s(u);return p+(q-p)*s(v)};
const g2=(x:number,z:number,cx:number,cz:number,r:number)=>Math.exp(-((x-cx)**2+(z-cz)**2)/(r*r));
// local island space: card stands at 0,0,0 facing +z; the land lies behind and beside it
const HILL:((x:number,z:number)=>number)[]=[
  (x,z)=>1.5*g2(x,z,-2.6,-3.2,1.5)+2.5*g2(x,z,2.5,-4.2,1.6)+.5,
  (x,z)=>{const r=Math.hypot(x-1.5,z+5.4);return Math.max(.4,4.9*Math.exp(-r/2.1))-(r<.75?(.75-r)*2.4:0)+.9*g2(x,z,-2.7,-2.6,1.2)},
  (x,z)=>2.2*g2(x,z,-2.35,-3.4,1.25)+1.2*g2(x,z,2.6,-3,1.5)+.45,
  (x,z)=>1.1*g2(x,z,0,-4,3.4)+.55,
  (x,z)=>5.2*g2(x,z,2.3,-3.6,.85)+4.0*g2(x,z,-2.5,-3.2,.8)+6*g2(x,z,-1,-6.2,1.2)+2.1*g2(x,z,-2.0,-1.2,.45)+.1,
  (x,z)=>4.6*g2(x,z,-2.5,-3.4,.7)+3.2*g2(x,z,-3.4,-2,.6)+2.6*g2(x,z,2.6,-1.6,.5)+5.4*g2(x,z,3.4,-5.4,.9)+.05,
  (x,z)=>.8*g2(x,z,-2,-2.6,1.6)+1.5*g2(x,z,3,-5,1.4)+.1,()=>-3];
const RAD=[3.9,4.3,3.9,4.2,3.5,3.6,3.4,0];
const TINT=['#d9b878','#c98f62','#cfc08e','#cdb488','#b9a6ac','#aea6b8','#b8a294','#000'];
const land=(i:number)=>{const g=new THREE.PlaneGeometry(12,12,96,96);g.rotateX(-Math.PI/2);const p=g.attributes.position;
  for(let k=0;k<p.count;k++){const x=p.getX(k),z=p.getZ(k)-2.3;const r=Math.hypot(x,z+2.3),e=RAD[i]*(.86+.3*nz(x*.45+i*9+5,z*.45+5));
    const m=THREE.MathUtils.smoothstep(e-r,-.5,1.1),front=THREE.MathUtils.smoothstep(-z,-1.1,1.1);
    const raw=HILL[i](x,z)*(.35+.65*front)+(nz(x*2+i,z*2)-.5)*.55*(i>3?1.8:1),cap=.22+Math.max(0,-z-.55)*1.6+Math.max(0,Math.abs(x)-1.45)*2;p.setXYZ(k,x,Math.min(raw,cap)*m-1.3*(1-m)-.05,z)}
  g.computeVertexNormals();return g};
const inkTex=()=>{const t=tex(canvas(1024,1024,c=>{c.fillStyle='#000';c.fillRect(0,0,1024,1024);c.strokeStyle='#fff';c.lineCap='round';
  for(let k=0;k<30;k++){const x=((k%5)+.15+rnd(k)*.5)*204,y=(Math.floor(k/5)+.2+rnd(k+40)*.5)*170,s=.7+rnd(k+80)*.5;for(let j=0;j<2;j++){c.lineWidth=5-j;c.beginPath();for(let q=0;q<2+j%2;q++)c.arc(x+q*44*s+j*20,y+j*20*s,22*s,Math.PI*1.08,Math.PI*1.92);c.stroke()}}}),[1,1]);t.wrapS=t.wrapT=THREE.RepeatWrapping;return t};
const roseTex=()=>tex(canvas(1024,1024,c=>{c.fillStyle='#000';c.fillRect(0,0,1024,1024);c.translate(512,512);c.strokeStyle='#fff';c.fillStyle='#fff';
  for(const[r,w]of[[470,5],[450,2],[330,3],[190,3]]){c.lineWidth=w;c.beginPath();c.arc(0,0,r,0,7);c.stroke()}
  for(let k=0;k<72;k++){c.save();c.rotate(k*Math.PI/36);c.lineWidth=k%6?2:6;c.beginPath();c.moveTo(0,-450);c.lineTo(0,k%6?-430:-405);c.stroke();c.restore()}
  for(let k=0;k<16;k++){const big=k%4===0,md=k%2===0,l=big?440:md?320:220,b=big?62:md?44:26;c.save();c.rotate(k*Math.PI/8);c.lineWidth=3;c.beginPath();c.moveTo(0,-l);c.lineTo(b,-b*1.1);c.lineTo(0,0);c.closePath();c.fill();c.beginPath();c.moveTo(0,-l);c.lineTo(-b,-b*1.1);c.lineTo(0,0);c.closePath();c.stroke();c.restore()}}));
const fit=(c:CanvasRenderingContext2D,s:string,x:number,y:number,size:number,max:number,fam:string,w='400')=>{c.font=`${w} ${size}px ${fam}`;const m=c.measureText(s).width;if(m>max)c.font=`${w} ${size*max/m}px ${fam}`;c.fillText(s,x,y)};
const SW=1600,SH=640,UP='#0d6b34',DN='#b01217';
const scroll=(k:C,part:'base'|'now')=>canvas(SW,SH,c=>{c.textAlign='center';c.textBaseline='middle';const up=k.dir==='up',ink='#2c1607';
  if(part==='base'){
    c.save();c.beginPath();c.moveTo(26,16);for(let x=26;x<=SW-26;x+=26)c.lineTo(x,14+rnd(x)*9);for(let y=14;y<=SH-14;y+=22)c.lineTo(SW-22-rnd(y+3)*12,y);for(let x=SW-26;x>=26;x-=26)c.lineTo(x,SH-14-rnd(x+9)*9);for(let y=SH-14;y>=14;y-=22)c.lineTo(22+rnd(y+7)*12,y);c.closePath();c.clip();
    const g=c.createRadialGradient(SW/2,SH/2,160,SW/2,SH/2,900);g.addColorStop(0,'#f6e3b4');g.addColorStop(.6,'#ecd09a');g.addColorStop(1,'#a87843');c.fillStyle=g;c.fillRect(0,0,SW,SH);
    for(let q=0;q<9000;q++){c.fillStyle=rnd(q)>.5?'rgba(110,65,20,.07)':'rgba(255,248,215,.10)';c.fillRect(rnd(q*3)*SW,rnd(q*7)*SH,2+rnd(q)*10,2)}c.restore();
    c.strokeStyle='rgba(70,35,10,.55)';c.lineWidth=4;c.strokeRect(58,46,SW-116,SH-92);
    c.fillStyle=ink;fit(c,k.name,SW/2,124,136,1380,PIRATA.fontFamily);
    c.fillStyle='#6d441c';fit(c,sub(k),SW/2,222,72,1340,PASSION.fontFamily);
    c.fillStyle='#6a4522';fit(c,money(k.before),330,378,158,480,PASSION.fontFamily);fit(c,D.then,330,502,72,400,PASSION.fontFamily);c.fillStyle='#7a5530';fit(c,'TCGplayer market prices · a guide, not advice',SW/2,570,44,1300,FELL.fontFamily);
  }else{
    c.fillStyle=up?UP:DN;c.beginPath();c.translate(0,-18);c.moveTo(590,366);c.lineTo(672,366);c.lineTo(672,330);c.lineTo(738,394);c.lineTo(672,458);c.lineTo(672,422);c.lineTo(590,422);c.fill();c.translate(0,18);
    fit(c,money(k.now),1130,358,250,760,PASSION.fontFamily,'700');
    const t=`${pct(k)}`;c.font=`700 96px ${PASSION.fontFamily}`;const w=c.measureText(t).width+64;c.beginPath();c.roundRect(1130-w-14,448,w,96,18);c.fill();c.fillStyle='#fff6df';c.fillText(t,1130-w/2-14,499);
    c.fillStyle='#6d441c';c.font=`400 72px ${PASSION.fontFamily}`;c.textAlign='left';c.fillText(D.now,1160,500);
  }});
const shipAt=(f:number)=>{const{i,k}=seg(f),sk=E(k,0,.9,0,1,Easing.inOut(Easing.quad)),sp=new THREE.Vector3(),tg=new THREE.Vector3();
  const head=(j:number)=>right(j).multiplyScalar(-shipSide(j)).addScaledVector(dir(j),.35).normalize();
  if(k===0){sp.copy(at(i,-1.7,shipSide(i)*.62,0));tg.copy(head(i))}else{shipC[i]!.getPoint(sk,sp);shipC[i]!.getTangent(sk,tg);tg.normalize().lerp(head(i),E(k,0,.18,1,0)).lerp(head(i+1),E(k,.78,1,0,1)).normalize()}return{sp,tg}};
const Cam:React.FC<{f:number}>=({f})=>{const {camera}=useThree();const c=camera as THREE.PerspectiveCamera;const{i,k}=seg(f),q=Q(k),st=STORM(f);
  const pos=new THREE.Vector3(),a=new THREE.Vector3();
  if(k===0){const h=i===0?0:arrive(i),e=E(f,Math.max(0,h),Math.min(leave(i),MAP_LEN),0,1,x=>x);pos.copy(at(i,-DIST+e*.5,0,CY));a.copy(at(i,0,0,LY+.02*e));if(i===0)pos.copy(at(0,-DIST+E(f,0,leave(0),0,.5,x=>x),0,CY))}
  else{camC[i]!.getPoint(q,pos);const A=at(i,0,0,LY),B=at(i+1,0,0,LY),m=at(i,8,side(i)*2.5,.2);const u=E(k,.12,.92,0,1,Easing.inOut(Easing.quad));a.copy(A).multiplyScalar((1-u)**2).addScaledVector(m,2*u*(1-u)).addScaledVector(B,u*u);a.lerp(shipAt(f).sp.setY(.8),.62*Math.pow(Math.sin(Math.PI*Math.min(1,k*1.12)),1.5)*(k<.89?1:0))}
  let sh=0;for(let j=0;j<N;j++){const d=f-(arrive(j)-11);if(j>0&&j<U&&d>=0&&d<16)sh+=(1-d/16)*.05}sh+=flash(f)*.035;
  const sway=.03+.05*st;
  c.position.copy(pos).add(new THREE.Vector3(Math.sin(f*2.9)*sh,Math.cos(f*3.7)*sh+Math.sin(f*.06)*sway,0));
  c.lookAt(a);c.rotateZ(Math.sin(f*.045)*(.006+.014*st)+Math.sin(q*Math.PI)*-side(i)*(k>0?.13:0));
  c.fov=50+Math.sin(Math.PI*q)*(k>0?13:0);c.setViewOffset(1080,1920,50,20,1080,1920);c.updateProjectionMatrix();c.updateMatrixWorld();return null};
const mat=(color:string,p:any={})=><meshStandardMaterial color={color} roughness={.85} flatShading {...p}/>;
const Palm:React.FC<{p:V3;h:number;s:number;f:number}>=({p,h,s,f})=>{const b=Math.sin(f*.05+s*3)*.03;return <group position={p} rotation={[0,s*2.1,0]}>
  {[0,1,2,3,4].map(j=><mesh key={j} position={[(j+.5)*(j+.5)*.012*h,(j+.5)*h/5,0]} rotation={[0,0,-.12*(j+.5)]}><cylinderGeometry args={[.062-j*.006,.085-j*.006,h/5+.04,7]}/>{mat('#8a5f34')}</mesh>)}
  <group position={[25*.012*h,h,0]} rotation={[b,0,b]}>{Array.from({length:8},(_,j)=><group key={j} rotation={[0,j*.785,0]}>{[0,1,2].map(q=><mesh key={q} position={[.24+q*.3,.09-q*q*.11,0]} rotation={[0,0,-.1-q*.42]} scale={[1,.12,1]}><sphereGeometry args={[[.22,.22,.18][q],6,4]}/>{mat(q===1?'#4f8f4a':'#3f7a3f')}</mesh>)}</group>)}
  {[0,1,2].map(j=><mesh key={'c'+j} position={[Math.cos(j*2.1)*.09,-.06,Math.sin(j*2.1)*.09]}><sphereGeometry args={[.07,7,6]}/>{mat('#6b4020')}</mesh>)}</group></group>};
const Tower:React.FC<{p:V3;r:number;h:number;f:number;flag?:string}>=({p,r,h,f,flag})=><group position={p}><mesh position={[0,h/2,0]}><cylinderGeometry args={[r,r*1.15,h,12]}/>{mat('#b59a72')}</mesh><mesh position={[0,h+.1,0]}><cylinderGeometry args={[r*1.22,r*1.05,.3,12]}/>{mat('#a4875f')}</mesh>
  {Array.from({length:6},(_,j)=><mesh key={j} position={[Math.cos(j*1.047)*r*1.08,h+.34,Math.sin(j*1.047)*r*1.08]}><boxGeometry args={[.17,.2,.17]}/>{mat('#b59a72')}</mesh>)}
  <mesh position={[0,h*.62,r*1.03]}><boxGeometry args={[.14,.3,.06]}/><meshBasicMaterial color="#ffcf6a"/></mesh>
  {flag&&<><mesh position={[0,h+.9,0]}><cylinderGeometry args={[.025,.03,1.5,6]}/>{mat('#5b3a1c')}</mesh>{[0,1,2,3].map(j=><mesh key={'f'+j} position={[.12+j*.17,h+1.42+Math.sin(f*.25-j*.9)*.035*(j+1),Math.sin(f*.25-j)*.05]} rotation={[0,Math.sin(f*.25-j)*.4,Math.cos(f*.25-j)*.12]}><boxGeometry args={[.18,.4-j*.07,.02]}/>{mat(flag)}</mesh>)}</>}</group>;
const hullG=(()=>{const s=new THREE.Shape();s.moveTo(-1.15,.72);s.lineTo(-1.02,.1);s.quadraticCurveTo(-.8,-.22,-.3,-.24);s.lineTo(.55,-.22);s.quadraticCurveTo(1.05,-.1,1.32,.62);s.lineTo(.8,.42);s.lineTo(-.45,.36);s.lineTo(-.5,.72);s.closePath();
  const g=new THREE.ExtrudeGeometry(s,{depth:.5,bevelEnabled:true,bevelSize:.09,bevelThickness:.14,bevelSegments:3,steps:1});g.translate(0,0,-.25);const p=g.attributes.position;for(let k=0;k<p.count;k++){const x=p.getX(k),y=p.getY(k);p.setZ(k,p.getZ(k)*(1-Math.pow(Math.max(0,(x+.1)/1.5),2)*.9)*(.62+.42*THREE.MathUtils.clamp(y+.25,0,1)))}g.computeVertexNormals();return g})();
const sailG=(w:number,h:number)=>{const g=new THREE.PlaneGeometry(w,h,10,10),p=g.attributes.position;for(let k=0;k<p.count;k++){const u=p.getX(k)/w*2,v=p.getY(k)/h*2;p.setZ(k,(1-u*u)*(1-v*v*.55)*w*.26);p.setX(k,p.getX(k)*(1-.1*v))}g.computeVertexNormals();return g};
const S1=sailG(1.05,.8),S2=sailG(.78,.5),S3=sailG(.75,.62);
const Ship:React.FC<{f:number;sail:THREE.Texture;g:THREE.Texture;wreck?:boolean}>=({f,sail,g,wreck})=><group rotation={[0,Math.PI/2,0]}>
  <mesh geometry={hullG}>{mat('#7a4722')}</mesh><mesh position={[0,.18,0]} scale={[1.01,.13,1.05]} geometry={hullG}>{mat('#d9a441',{metalness:.3})}</mesh>
  <mesh position={[-.8,.78,0]}><boxGeometry args={[.6,.08,.62]}/>{mat('#9a6230')}</mesh>
  <mesh position={[1.5,.78,0]} rotation={[0,0,-1.15]}><cylinderGeometry args={[.02,.035,.7,6]}/>{mat('#5b3a1c')}</mesh>
  {([[.02,1.95,1],[.72,1.5,.8],[-.68,1.5,.78]] as const).map(([x,h,q],j)=><group key={j} position={[x,.3,0]} rotation={wreck?[0,0,j===1?-.7:.12]:[0,0,0]}><mesh position={[0,h/2,0]}><cylinderGeometry args={[.028,.045,h,7]}/>{mat('#5b3a1c')}</mesh>
    {!wreck&&<group rotation={[0,Math.PI/2,0]}><mesh geometry={j?S3:S1} position={[0,h*(j?.62:.42),.03]}><meshStandardMaterial map={sail} side={2} roughness={.9} emissive="#6a4a20" emissiveIntensity={.35}/></mesh>{j===0&&<mesh geometry={S2} position={[0,h*.8,.03]}><meshStandardMaterial map={sail} side={2} roughness={.9} emissive="#6a4a20" emissiveIntensity={.35}/></mesh>}
      {(j?[.85,.38]:[.98,.64,.2]).map((y,q2)=><mesh key={q2} position={[0,h*y,.02]} rotation={[0,0,Math.PI/2]}><cylinderGeometry args={[.018,.018,j?.8:1.08,5]}/>{mat('#5b3a1c')}</mesh>)}</group>}
    {wreck&&j!==1&&<mesh geometry={S3} position={[.02,h*.6,.1]} rotation={[0,Math.PI/2,.4]}><meshStandardMaterial map={sail} side={2} color="#8a7a70" roughness={1}/></mesh>}
    {!wreck&&j===0&&[0,1,2].map(y=><mesh key={'p'+y} position={[-.1-y*.13,h+.04+Math.sin(f*.3-y)*.02*(y+1),0]}><boxGeometry args={[.14,.16-y*.045,.012]}/>{mat('#c0252b',{emissive:'#5a0a0a'})}</mesh>)}</group>)}
  {!wreck&&<><mesh position={[-1.2,.98,0]}><sphereGeometry args={[.06,8,6]}/><meshBasicMaterial color="#ffe2a0"/></mesh><sprite position={[-1.2,.98,0]} scale={[1.3,1.3,1]}><spriteMaterial map={g} color="#ffa63c" transparent opacity={.75+.1*Math.sin(f*.7)} blending={THREE.AdditiveBlending} depthWrite={false}/></sprite></>}</group>;
const Props:React.FC<{i:number;n:number;f:number;t:any}>=({i,n,f,t})=>{
  if(i===0)return <>{([[-2.5,.5,-2.6,2.9,1],[-3.1,.9,-3.6,3.9,2.2],[2.9,.8,-2.7,2.6,3.4],[2.5,2.1,-4.4,3.2,.2],[-1.5,.6,-4.6,4.6,1.7],[3.7,.6,-3.4,2.6,2.8]] as const).map((q,k)=><Palm key={k} p={[q[0],q[1],q[2]]} h={q[3]} s={q[4]} f={f}/>)}</>;
  if(i===1)return <><pointLight position={[1.5,5.4,-5.2]} intensity={38+8*Math.sin(f*.6)} color="#ff6a1c" distance={11}/><sprite position={[1.5,4.9,-5.2]} scale={[6,6,1]}><spriteMaterial map={t.g} color="#ff5a14" transparent opacity={.75+.1*Math.sin(f*.5)} blending={THREE.AdditiveBlending} depthWrite={false}/></sprite>
    {Array.from({length:46},(_,k)=>{const u=((f*.018*(1+rnd(k)*.7)+rnd(k+9))%1),a=rnd(k*3)*6.28,s=.7+rnd(k*7)*1.7;return <sprite key={k} position={[1.5+Math.cos(a)*s*u*1.5,4.2+s*3.1*u-4.2*u*u,-5.4+Math.sin(a)*s*u]} scale={[.17,.17,1]}><spriteMaterial map={t.g} color={k%3?'#ff8a2a':'#ffe08a'} transparent opacity={1-u*.8} blending={THREE.AdditiveBlending} depthWrite={false}/></sprite>})}
    {Array.from({length:9},(_,k)=>{const u=((f*.007+k/9)%1);return <sprite key={'s'+k} position={[1.5-u*1.8+Math.sin(k*4)*.3,4.8+u*3.8,-5.8]} scale={[1.6+u*3.4,1.6+u*3.4,1]}><spriteMaterial map={t.g} color="#5a4038" transparent opacity={.45*(1-u)*Math.min(1,u*6)} depthWrite={false}/></sprite>})}<Palm p={[-2.7,.8,-2.6]} h={2.4} s={1.2} f={f}/><Palm p={[-3.2,.9,-3.6]} h={3.4} s={2.6} f={f}/></>;
  if(i===2){const a=f*.075;return <group position={[-2.05,2.15,-3.4]}><mesh position={[0,1.15,0]}><cylinderGeometry args={[.32,.5,2.3,16]}/>{mat('#e9dfc4')}</mesh>{[.45,1.25,2].map((y,k)=><mesh key={k} position={[0,y,0]}><cylinderGeometry args={[.475-y*.078,.505-y*.078,.34,16]}/>{mat('#b8322c')}</mesh>)}
    <mesh position={[0,2.36,0]}><cylinderGeometry args={[.46,.4,.1,16]}/>{mat('#4a3524')}</mesh><mesh position={[0,2.62,0]}><cylinderGeometry args={[.2,.2,.42,12]}/><meshBasicMaterial color="#fff2c0"/></mesh><mesh position={[0,2.98,0]}><coneGeometry args={[.36,.36,12]}/>{mat('#b8322c')}</mesh>
    <sprite position={[0,2.62,.3]} scale={[3.4,3.4,1]}><spriteMaterial map={t.g} color="#ffdf8a" transparent opacity={.85} blending={THREE.AdditiveBlending} depthWrite={false}/></sprite>
    {[0,Math.PI].map(o=><group key={o} position={[0,2.62,0]} rotation={[0,a+o,0]}><mesh position={[4.5,0,0]} rotation={[0,0,Math.PI/2]}><coneGeometry args={[1.15,9,20,1,true]}/><shaderMaterial transparent depthWrite={false} side={2} blending={THREE.AdditiveBlending} vertexShader="varying vec2 u;void main(){u=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}" fragmentShader="varying vec2 u;void main(){gl_FragColor=vec4(vec3(1.,.86,.5)*pow(u.y,2.2)*.34,1.);}"/></mesh></group>)}
    <pointLight position={[0,2.6,1.2]} intensity={14} color="#ffd98a" distance={8}/><Palm p={[4.9,-1.4,.2]} h={2.6} s={2} f={f}/><Palm p={[5.1,-1.2,-1]} h={3.8} s={.6} f={f}/></group>}
  if(i===3){const sh=[arrive(n)+10,arrive(n)+34,arrive(n)+62,arrive(n)+88];return <><Tower p={[-2.35,.7,-3]} r={.55} h={2.9} f={f} flag="#2f7d4a"/><Tower p={[2.35,.7,-3]} r={.55} h={2.9} f={f} flag="#2f7d4a"/><Tower p={[-1.1,1,-5]} r={.75} h={4.4} f={f} flag="#d9a441"/><Tower p={[1.4,1,-5.2]} r={.6} h={3.8} f={f}/>
    <mesh position={[0,1.5,-3]}><boxGeometry args={[4.4,1.9,.4]}/>{mat('#a88c62')}</mesh>{Array.from({length:9},(_,k)=><mesh key={k} position={[-2+k*.5,2.55,-3]}><boxGeometry args={[.27,.26,.42]}/>{mat('#b59a72')}</mesh>)}
    {[-3,3].map((x,s)=><group key={x} position={[x*.72,1.05,-1.5]}><mesh rotation={[Math.PI/2-.25,0,s?-.35:.35]}><cylinderGeometry args={[.13,.17,.75,10]}/>{mat('#2b2b30',{metalness:.6,roughness:.4})}</mesh><mesh position={[0,-.2,0]}><boxGeometry args={[.4,.2,.5]}/>{mat('#6b4020')}</mesh>
      {sh.map((b,k)=>{const d=f-b-s*7;if(d<0||d>22)return null;return <sprite key={k} position={[(s?1:-1)*(.25+d*.03),.3+d*.03,.6+d*.02]} scale={[.8+d*.09,.8+d*.09,1]}><spriteMaterial map={t.g} color={d<4?'#ffd070':'#b9aa98'} transparent opacity={(1-d/22)*.8} depthWrite={false}/></sprite>})}</group>)}</>}
  if(i===5)return <group position={[2.1,.45,-2.6]} rotation={[.25,-.9,.42]} scale={1.25}><Ship f={f} sail={t.sail} g={t.g} wreck/></group>;
  if(i===6){const s=E(f,arrive(n)-10,leave(n)+20,0,1,x=>x);return <group position={[0,1.5-s*1.0,-3.5]} rotation={[.12+Math.sin(f*.05)*.04,Math.PI/2-.2,0]}><group rotation={[.5+s*.25,0,.12]} scale={2.5}><Ship f={f} sail={t.sail} g={t.g} wreck/></group></group>}
  return null};
const Stop:React.FC<{i:number;f:number;t:any}>=({i,f,t})=>{const c=cards[i],up=c.dir==='up',st=STORM(f);
  const from=i>0?arrive(i)-19:-99,rise=i===0?1:i<U?E(f,from,arrive(i)-1,0,1,Easing.out(Easing.back(1.15))):1;
  const lv=leave(i),sink=i>=U&&i<LAST?E(f,lv-6,lv+20,0,1,Easing.in(Easing.quad)):0;
  const w=wave(P[i].x,P[i].z,f/30,amp(f));
  const y=-(1-rise)*7-sink*5.5,sw=Math.sin(f*.055+i)*(.018+.02*st);
  const en=enter(i,f),on=E(f,nowAt(i),nowAt(i)+5,0,1),pop=1+.16*E(f,nowAt(i)+2,nowAt(i)+12,1,0)*on,fl=E(f,nowAt(i),nowAt(i)+16,1,0);
  const bob=i===LAST?w*.8+Math.sin(f*.07)*.04:0,swirl=i===LAST?Math.sin(f*.06)*.05:0;
  return <group position={[P[i].x,0,P[i].z]} rotation={[0,YAW[i],0]}>
    {K[i]<7&&<group position={[0,y,0]} rotation={[sink*-.25,0,sink*.3*(i%2?1:-1)]}><mesh geometry={t.land[i]}><primitive object={t.mLand[i]} attach="material"/></mesh><Props i={K[i]} n={i} f={f} t={t}/></group>}
    <group position={[0,y+bob,0]} rotation={[-PITCH+sink*-.35,swirl,sink*.4*(i%2?-1:1)+(i===LAST?Math.sin(f*.05)*.02:0)]}>
      {[-1.17,1.17].map(x=><mesh key={x} position={[x,1.85,-.12]}><cylinderGeometry args={[.06,.075,5.6,8]}/>{mat('#6d4422')}</mesh>)}
      <mesh position={[0,4.55,-.12]} rotation={[0,0,Math.PI/2]}><cylinderGeometry args={[.065,.065,2.75,8]}/>{mat('#7d5028')}</mesh>
      {[-1.17,1.17].map(x=><mesh key={'l'+x} position={[x*1.0,4.72,-.12]}><sphereGeometry args={[.11,10,8]}/>{mat('#d9a441',{metalness:.5,roughness:.4})}</mesh>)}
      <group position={[0,4.5+en.y,0]} rotation={[0,sw*2.2+en.ry,sw+en.rz]} scale={[1,en.sy,1]}>
        {[-.7,.7].map(x=><mesh key={x} position={[x,-.03,-.05]}><cylinderGeometry args={[.018,.018,.2,5]}/>{mat('#c9a870')}</mesh>)}
        <mesh position={[0,-1.55,-.05]}><boxGeometry args={[2.1,2.9,.07]}/>{mat('#d9a441',{metalness:.55,roughness:.4,emissive:'#4a2c05'})}</mesh>
        <mesh position={[0,-1.55,0]}><planeGeometry args={[2,2.793]}/><meshBasicMaterial map={t.cards[i]} toneMapped={false} fog={false}/></mesh></group>
      <group position={[0,.98,.08]} rotation={[0,0,sw*-.4]}>
        <mesh position={[0,0,0]}><planeGeometry args={[2.5,1]}/><meshBasicMaterial map={t.base[i]} transparent toneMapped={false}/></mesh>
        <mesh position={[0,0,.015]} scale={[pop,pop,1]}><planeGeometry args={[2.5,1]}/><meshBasicMaterial map={t.now[i]} transparent opacity={on} toneMapped={false} depthWrite={false}/></mesh>
        {[-.5,.5].map(q=><mesh key={q} position={[0,q,.0]} rotation={[0,0,Math.PI/2]}><cylinderGeometry args={[.05,.05,2.62,8]}/>{mat('#7d5028')}</mesh>)}
        {f>=nowAt(i)&&fl>0&&<sprite position={[.5,0,.25]} scale={[3.4*fl+.6,1.7*fl+.4,1]}><spriteMaterial map={t.g} color={up?'#ffe08a':'#ff4a30'} transparent opacity={fl*.75} blending={THREE.AdditiveBlending} depthWrite={false}/></sprite>}
      </group></group></group>};
const splashes=cards.map((_,i)=>i).filter(i=>i>0&&i<U).map(i=>({f:arrive(i)-16,i,n:80,r:3.4,s:1.2,z:-1.4})).concat(cards.map((_,i)=>i).filter(i=>i>=U&&i<LAST).map(i=>({f:leave(i)+3,i,n:80,r:2.4,s:1.25,z:-.6})));
const SP_V=`uniform float t;varying vec2 u;varying vec3 n;void main(){u=uv;vec3 p=position;p.x+=sin(p.y*.55+t*2.2)*.45;n=normalize(normalMatrix*normal);gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);}`;
const SP_F=`uniform float t,fl;varying vec2 u;varying vec3 n;${NOISE}
void main(){float a=u.x*6.2832,s=fbm(vec2(u.x*14.+u.y*7.-t*2.6,u.y*3.5)),b=smoothstep(.35,.95,sin(a*4.+u.y*17.-t*7.)*.5+.5);float e=abs(n.z);vec3 c=mix(vec3(.20,.085,.12),vec3(.62,.27,.27),s*.55+b*.38)+fl*.35;gl_FragColor=vec4(c,(.34+.5*s+.25*b)*smoothstep(0.,.22,e)*smoothstep(1.,.72,u.y));}`;
const Scene:React.FC<{f:number;m:Record<string,HTMLImageElement>}>=({f,m})=>{
  const t=useMemo(()=>{const g=glowTex(),storm={value:0},fl={value:0},T={value:0};
    const sail=tex(canvas(512,400,c=>{c.fillStyle='#f0e2bd';c.fillRect(0,0,512,400);c.fillStyle='#b8322c';for(let k=0;k<3;k++)c.fillRect(40+k*176,0,80,400);c.fillStyle='rgba(90,60,25,.25)';for(let k=0;k<5;k++)c.fillRect(0,k*90,512,3);for(let k=0;k<1500;k++){c.fillStyle='rgba(90,60,20,.06)';c.fillRect(rnd(k)*512,rnd(k*3)*400,8,2)}}));
    const rs=Array.from({length:7},(_,i)=>{if(i>=LAST)return new THREE.Vector4(0,999,1,0);const q=at(i,9,-side(i)*2.4,0);return new THREE.Vector4(q.x,q.z,i===U-1?4.2:2.9,0)});
    const u={g,sail,sea:{t:T,a:{value:.1},storm,fl,ink:{value:inkTex()},rose:{value:roseTex()},whirl:{value:new THREE.Vector3(at(LAST,4.2,0,0).x,at(LAST,4.2,0,0).z,0)},ship:{value:new THREE.Vector3()},isl:{value:Array.from({length:8},(_,i)=>{if(i>=N)return new THREE.Vector4(0,999,1,0);const q=at(i,2.3,0,0);return new THREE.Vector4(q.x,q.z,RAD[K[i]]-.35,0)})},roses:{value:rs}},
      sky:{t:T,storm,fl},land:K.map(k=>k<7?land(k):null),lu:P.map((_,i)=>({storm,fl,tint:{value:new THREE.Color(TINT[K[i]])},hot:{value:new THREE.Color('#ff4a10')},lava:{value:K[i]===1?1:0}})),
      cards:cards.map(c=>tex(m[c.img])),base:cards.map(c=>tex(scroll(c,'base'))),now:cards.map(c=>tex(scroll(c,'now')))};
    const M=(v:string,f:string,un:any,o:any={})=>new THREE.ShaderMaterial({vertexShader:v,fragmentShader:f,uniforms:un,...o});
    return{...u,mSky:M(SKY_V,SKY_F,u.sky,{side:THREE.BackSide,depthWrite:false}),mSea:M(SEA_V,SEA_F,u.sea),mLand:u.lu.map(q=>M(LAND_V,LAND_F,q,{side:THREE.DoubleSide})),mSpout:M(SP_V,SP_F,u.sea,{side:THREE.DoubleSide,transparent:true,depthWrite:false})}},[]);
  const{i,k}=seg(f),st=STORM(f),fv=flash(f),A=amp(f),T=f/30;
  t.sea.t.value=T;t.sea.a.value=A;t.sea.storm.value=st;t.sea.fl.value=fv;t.sea.whirl.value.z=E(f,leave(LAST-1)+4,arrive(LAST)+6,0,1);
  for(let j=0;j<LAST;j++)t.sea.isl.value[j].w=j===0?1:j<U?E(f,arrive(j)-20,arrive(j)-4,0,1):1-E(f,leave(j)+2,leave(j)+24,0,1);
  const{sp,tg}=shipAt(f);
  const yaw=Math.atan2(tg.x,tg.z)+Math.PI;t.sea.ship.value.set(sp.x,sp.z,-yaw);
  const sy=wave(sp.x,sp.z,T,A),px=(wave(sp.x+tg.x*.5,sp.z+tg.z*.5,T,A)-wave(sp.x-tg.x*.5,sp.z-tg.z*.5,T,A));
  const cp=k===0?at(i,-DIST,0,CY):camC[i]!.getPoint(Q(k));const look=dir(i);
  const near=[i,i+1,i+2,...(k>0&&k<.5?[]:[])].filter(j=>j<N&&(j<=i+1||(j===i+2&&(j>=U||k>.6))));
  const seaC=cp.clone().addScaledVector(look,24);
  const pk=E(f,leave(U-1)+10,starts[U]+30,0,1);
  return <><Cam f={f}/>
    <ambientLight intensity={.75-.2*st} color={st>.5?'#c89aa8':'#a9c4d8'}/><directionalLight position={[6,9,-7]} intensity={1.5-1*st+fv*3} color={st>.5?'#d8c0ff':'#cfe2ef'}/><directionalLight position={[-3,5,9]} intensity={1.35} color={st>.5?'#ff9a78':'#ffd09a'}/>
    <mesh position={[cp.x,0,cp.z]} renderOrder={-5}><sphereGeometry args={[80,32,24]}/><primitive object={t.mSky} attach="material"/></mesh>
    <mesh position={[seaC.x,0,seaC.z]} rotation={[-Math.PI/2,0,0]} frustumCulled={false}><planeGeometry args={[84,84,230,230]}/><primitive object={t.mSea} attach="material"/></mesh>
    {near.map(j=><Stop key={j} i={j} f={f} t={t}/>)}
    <group position={[sp.x,sy*.7+.03,sp.z]} rotation={[0,yaw,0]}><group rotation={[px*.55+(k>0?-.06:0),0,Math.sin(f*.09)*(.04+.06*st)+(k>0?Math.sin(Math.PI*k)*.16*side(i):0)]} scale={.385}><Ship f={f} sail={t.sail} g={t.g}/></group></group>
    {t.sea.whirl.value.z>.02&&<mesh position={[at(LAST,7,0,0).x,5.6,at(LAST,7,0,0).z]} rotation={[0,-f*.02,Math.sin(f*.04)*.05]} scale={[t.sea.whirl.value.z,1,t.sea.whirl.value.z]}><cylinderGeometry args={[5.2,1.5,13,48,20,true]}/><primitive object={t.mSpout} attach="material"/></mesh>}
    {/* a sea serpent crosses our way when the storm starts */}
    {pk>0&&pk<1&&(()=>{const b=at(U-1,11.5,0,0),r=right(U-1);return Array.from({length:6},(_,q)=>{const u=pk*11-4.5-q*1.55,h=Math.sin(f*.16-q*1.1)*.35,o=b.clone().addScaledVector(r,u),s=1-q*.1;return <group key={q} position={[o.x,h-.45,o.z]} rotation={[0,YAW[U-1],0]} scale={s}>{q===0?<group position={[.1,1.1,0]}><mesh rotation={[0,0,-.35]}><cylinderGeometry args={[.3,.42,2.6,12]}/>{mat('#2f7f78')}</mesh><mesh position={[.75,1.35,0]} scale={[1.5,.8,.85]}><sphereGeometry args={[.5,14,10]}/>{mat('#2f7f78')}</mesh><mesh position={[1.35,1.2,0]} scale={[1.3,.55,.75]}><sphereGeometry args={[.4,12,8]}/>{mat('#3f9a8f')}</mesh>{[-.3,.3].map(z=><mesh key={z} position={[.95,1.62,z]}><sphereGeometry args={[.1,8,8]}/><meshBasicMaterial color="#ffe25a"/></mesh>)}{[0,1,2,3].map(z=><mesh key={'f'+z} position={[-.25-z*.02,1.5-z*.6,0]} rotation={[0,0,1.2]}><coneGeometry args={[.16,.6,5]}/>{mat('#d9a441')}</mesh>)}</group>:<><mesh><torusGeometry args={[.82,.36-q*.02,10,22,Math.PI]}/>{mat('#2f7f78')}</mesh>{[-.6,0,.6].map(z=><mesh key={z} position={[Math.sin(z)*1.16,Math.cos(z)*1.16+.12,0]} rotation={[0,0,-z]}><coneGeometry args={[.14,.45,5]}/>{mat('#d9a441')}</mesh>)}</>}</group>})})()}
    {splashes.map((s,q)=>{const d=(f-s.f)/30;if(d<0||d>1.5)return null;const o=P[s.i];return Array.from({length:s.n*2},(_,j)=>{const a=j/s.n*3.1416,r=s.r*(.75+rnd(j)*.4)+d*(1+rnd(j*3)*1.5),y=(3+rnd(j*7)*5.5)*s.s*d-6.5*d*d;if(y<-.2)return null;const c=at(s.i,-s.z,0,0);return <sprite key={`${q}-${j}`} position={[c.x+Math.cos(a)*r,y,c.z+Math.sin(a)*r]} scale={[.07+rnd(j*5)*.16,.12+rnd(j*9)*.42,1]}><spriteMaterial map={t.g} color="#dff1ee" transparent opacity={.95*(1-d/1.5)} depthWrite={false}/></sprite>})})}
    {st>.05&&<Rain f={f} cp={cp} o={st}/>}
    {st>.2&&BOLTS.map((b,q)=>{const d=f-b;if(d<0||d>7||d===3)return null;const r=right(i),o=cp.clone().addScaledVector(look,26).addScaledVector(r,(q%2?1:-1)*(3.5+rnd(q)*3));let x=0;return <group key={q} position={[o.x,0,o.z]} rotation={[0,YAW[i],0]}>{Array.from({length:13},(_,j)=>{const nx=x+(rnd(q*31+j)-.5)*1.7,y0=17-j*1.35,dx=nx-x,l=Math.hypot(dx,1.35),mid=x+dx/2;x=nx;return <mesh key={j} position={[mid,y0-.67,0]} rotation={[0,0,Math.atan2(dx,1.35)]}><boxGeometry args={[.13*(1-j*.04),l,.05]}/><meshBasicMaterial color="#f3ecff" transparent opacity={1-d/9}/></mesh>})}</group>})}
  </>};
const Rain:React.FC<{f:number;cp:THREE.Vector3;o:number}>=({f,cp,o})=>{const g=useMemo(()=>new THREE.BufferGeometry(),[]);const n=420,a=new Float32Array(n*6);
  for(let k=0;k<n;k++){const x=cp.x+(rnd(k)-.5)*22,z=cp.z+3-rnd(k*3)*24,y=9-((rnd(k*7)*10+f*.62*(1+rnd(k)*.3))%10);a.set([x,y,z,x-.09,y+.5,z],k*6)}
  g.setAttribute('position',new THREE.BufferAttribute(a,3));return <lineSegments geometry={g} frustumCulled={false}><lineBasicMaterial color="#d9c4cc" transparent opacity={.26*o} depthWrite={false}/></lineSegments>};
export const SeaMap:React.FC=()=>{const f=useCurrentFrame();const m=useImgs(cards.map(c=>c.img));if(!m)return null;
  const a=starts[U]-4,b=starts[U]+44,o=Math.min(E(f,a,a+7,0,1),E(f,b-6,b,1,0));
  return <AbsoluteFill style={{background:'#04090d'}}>
    <ThreeCanvas width={1080} height={1920} camera={{fov:50,near:.1,far:120}} gl={{antialias:true}}><Scene f={f} m={m}/></ThreeCanvas>
    <AbsoluteFill style={{background:'radial-gradient(ellipse at 48% 46%,transparent 55%,rgba(0,0,0,.6) 100%)'}}/>
    {o>0&&<div style={{position:'absolute',left:90,width:800,top:430,textAlign:'center',fontFamily:PIRATA.fontFamily,fontSize:190,lineHeight:.95,color:'#ffe9c4',opacity:o,textShadow:'0 0 46px #ff2a10,0 8px 16px #000',transform:`scale(${1.12-.12*E(f,a,a+9,0,1)}) rotate(-3deg)`}}>Storm ahead</div>}
    {V.map((l,i)=><Snd key={i} at={starts[i]} s={l.file} v={1}/>)}
    <Audio src={staticFile('sfx/sea.wav')} volume={x=>.34*(1-.6*STORM(x))}/><Audio src={staticFile('sfx/storm.wav')} volume={x=>.3*STORM(x)}/>
    <Snd at={0} s="shipbell" v={.22}/>
    {cards.map((_,i)=><React.Fragment key={i}>
      {i<LAST&&<><Snd at={leave(i)} s="whoosh" v={i===U-1?.12:.3}/><Snd at={leave(i)+6} s="creak" v={i===U-1?.05:.14}/></>}
      {i>0&&i<U&&<Snd at={arrive(i)-17} s="splash" v={.42}/>}{i>=U&&i<LAST&&<Snd at={leave(i)+2} s="splash" v={.42}/>}
      {<Snd at={nowAt(i)} s={i<U?'shine':'boom'} v={i<U?.2:.3}/>}</React.Fragment>)}
    {BOLTS.map((x,i)=><Snd key={'t'+i} at={x+3} s="thunder" v={i===0?.45:i%2?.14:.3}/>)}
    <Snd at={arrive(LAST)-22} s="swirl" v={.35}/>
  </AbsoluteFill>};
