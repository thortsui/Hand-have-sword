// fx3d/orb5/core.js — 五系「手上元素球＋飛行球」新版（2026-12-22 使用者看圖選定：「球都大一點，尤其風球跟土球」；設定的招式特效風格「新版」才用）
// 規則：每一系只用自己的顏色；硬邊、少量大形狀；不要煙團、不要看得出是一顆球。動畫都在著色器裡算，每顆 2～4 個 draw call。
// 介面同 classic：createOrb(el, { mobile, seed, scale, bolt }) → { obj, update(t, dt, { flying, dir, heat }), dispose() }；bolt＝一開始就是飛行狀態（子彈）
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { EL, glsl3 } from '../fxpalette.js';
// 遊戲裡的放大倍率（火、冰、雷、風、土）：手上的球、飛行球
export const ORB_K = [1.6, 1.55, 1.6, 1.8, 1.7], BOLT_K = [1.6, 1.5, 1.4, 1.65, 1.6];
const TAU = Math.PI * 2, V3 = THREE.Vector3, GEO = {}, geo = (k, f) => GEO[k] || (GEO[k] = f());
function rng(a) { return () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
function inst(base, n) { const g = new THREE.InstancedBufferGeometry(); g.index = base.index; for (const k in base.attributes) g.setAttribute(k, base.attributes[k]); g.setAttribute('aId', new THREE.InstancedBufferAttribute(Float32Array.from({ length: n }, (_, i) => i), 1)); g.instanceCount = n; return g; }
const flat = p => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.computeVertexNormals(); return g; };
// 六角冰晶：+Y 長軸、上尖長下尖短、切面分明
const crystal = () => geo('cry', () => { const N = 6, R = rng(4), ring = (y, r) => Array.from({ length: N }, (_, i) => { const a = i / N * TAU; return [Math.cos(a) * r * (i % 2 ? 1 : .8), y + (R() - .5) * .07, Math.sin(a) * r]; }), A = ring(-.12, .72), B = ring(.62, 1), T = [.05, 1, -.03], D = [0, -.42, 0], p = [];
  for (let i = 0; i < N; i++) { const j = (i + 1) % N; p.push(...A[i], ...B[i], ...B[j], ...A[i], ...B[j], ...A[j], ...B[i], ...T, ...B[j], ...A[i], ...A[j], ...D); } return flat(p); });
const stone = d => geo('sto' + d, () => { const R = rng(9), g = new THREE.IcosahedronGeometry(1, d), a = g.attributes.position, m = new Map(), p = [], C = Array.from({ length: 12 }, () => [new V3(R() - .5, R() - .5, R() - .5).normalize(), .46 + R() * .24]), v = new V3(); for (let i = 0; i < a.count; i++) { v.fromBufferAttribute(a, i); for (const [n, h] of C) { const q = v.dot(n) - h; if (q > 0) v.addScaledVector(n, -q); } p.push(v.x, v.y, v.z); } return flat(p); });
const strip = n => geo('str' + n, () => { const p = [], ix = []; for (let i = 0; i <= n; i++) p.push(i / n, -1, 0, i / n, 1, 0); for (let i = 0; i < n; i++) { const a = i * 2; ix.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setIndex(ix); return g; });
const quad = () => geo('quad', () => new THREE.PlaneGeometry(2, 2)), ball = () => geo('ball', () => new THREE.IcosahedronGeometry(1, 2));
const instG = (k, base, n) => geo(k + '*' + n, () => inst(base, n));

const NZ = /* glsl */`
float h1(float n){ return fract(sin(n*91.345+uSeed*7.31)*4758.5453); }
vec3 sdir(float n){ float z=h1(n)*2.-1., a=h1(n+.37)*6.2832, r=sqrt(1.-z*z); return vec3(cos(a)*r,z,sin(a)*r); }
vec3 fib(float i,float n){ float z=1.-(2.*i+1.)/n, a=i*2.39996+uSeed, r=sqrt(max(0.,1.-z*z)); return vec3(cos(a)*r,z,sin(a)*r); }
float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f); return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
vec3 rot(vec3 v,vec3 k,float a){ float c=cos(a),s=sin(a); return v*c+cross(k,v)*s+k*dot(k,v)*(1.-c); }
mat3 basis(vec3 y){ vec3 x=normalize(cross(abs(y.y)<.9?vec3(0,1,0):vec3(1,0,0),y)); return mat3(x,y,cross(x,y)); }`;
// uD：氣流方向（拿著＝往上，飛行＝往後），uF：飛行 0～1，uH：熱度
const HEAD = `precision highp float; uniform float uT,uF,uH,uSeed; uniform vec3 uD,uUp;\n${NZ}`;
const COL = el => `const vec3 MAIN=${glsl3(EL[el].main)}, SUB=${glsl3(EL[el].sub)}, HI=${glsl3(EL[el].hi)}, DK=${glsl3(EL[el].dk)};\n`;
const RIB_V = curve => `${HEAD} attribute float aId; varying vec2 vU; varying float vA,vR;\n${curve}
void main(){ float s=position.x,w=0.,a=0.,w2=0.,a2=0.; vec3 p=curve(s,w,a), q=curve(s+.012,w2,a2); vec4 A=modelViewMatrix*vec4(p,1.),B=modelViewMatrix*vec4(q,1.); float sc=length(modelViewMatrix[0].xyz);
  vec2 t=projectionMatrix[2][3]==0.?B.xy-A.xy:B.xy*A.z/min(B.z,-.001)-A.xy; t=length(t)<1e-6?vec2(1.,0.):normalize(t); A.xy+=vec2(-t.y,t.x)*position.y*w*sc; vU=vec2(s,position.y); vA=a; vR=h1(aId+5.); gl_Position=a<=.003?vec4(2.,2.,2.,1.):projectionMatrix*A; }`;
const LINE_F = (el, br = 1, dark = .55, white = .85) => `${HEAD}${COL(el)} varying vec2 vU; varying float vA,vR;
void main(){ float d=abs(vU.y),f=fwidth(d)+.001, core=1.-smoothstep(.16-f,.16+f,d), body=1.-smoothstep(.45-f,.45+f,d), rim=1.-smoothstep(.7,1.,d); vec3 e=MAIN*body*1.15+HI*core*${white.toFixed(2)}+DK*rim*(1.-body)*.9; gl_FragColor=vec4(e*vA*${br.toFixed(2)},clamp(max(body*.9,rim*${dark.toFixed(2)})*vA,0.,1.)); }`;

// ───── 火：體積火焰（沒有球；底部白熱、往外金黃 → 橘 → 暗紅，一絲一絲往上竄；飛行時拉成火尾）
const FIRE_V = `${HEAD} varying vec3 vP; void main(){ vec3 c=uD*mix(.42,.72,uF); vP=position*mix(1.06,1.3,uF)+c; gl_Position=projectionMatrix*modelViewMatrix*vec4(vP,1.); }`;
const FIRE_F = N => `${HEAD}${COL(0)} uniform vec3 uCam; varying vec3 vP;
float den(vec3 p,out float hot){ mat3 B=basis(uD); vec3 q=p*B; float L=mix(1.30,2.0,uF), y=q.y+.27, u=clamp(y/L,0.,1.), t=uT*mix(2.1,4.4,uF); hot=0.; if(y<-.12||y>L||dot(q.xz,q.xz)>.42) return 0.;
  vec2 wv=vec2(vn(vec3(q.x*2.3,q.y*2.3-t*1.2,uSeed)),vn(vec3(q.z*2.3+7.,q.y*2.3-t*1.2,uSeed+3.)))-.5; q.xz+=wv*(.12+.75*u)*(1.-.5*uF);
  float tg=vn(vec3(q.x*6.6,q.y*1.1-t*.9,q.z*6.6+uSeed)), an=vn(vec3(q.x*9.,q.y*2.6-t*1.9,q.z*9.)), fi=abs(vn(vec3(q.x*17.,q.y*3.2-t*2.6,q.z*17.))-.5)*2.;
  float W=mix(.40,.27,uF)*sqrt(clamp(u*6.,0.,1.))*(1.-.55*u)+.01, r=length(q.xz)/W; float top=mix(.26,1.25,smoothstep(.28,.72,tg));
  float d=(1.-r*r)*.75+.25-smoothstep(top*.45,top,u)*1.15+(an-.5)*(.55+.9*u)-(1.-fi)*.42*(.25+u); d-=smoothstep(.05,-.10,y)*1.6;
  hot=clamp(d*1.25+.30-u*.80-(1.-fi)*.24,0.,1.); return smoothstep(.0,.30,d)*(1.-smoothstep(.85,1.,u)); }
void main(){ vec3 rd=normalize(vP-uCam), c=uD*mix(.42,.72,uF); float R=mix(1.0,1.22,uF); vec3 oc=(uCam-c)*basis(uD), rq=rd*basis(uD), es=vec3(1./.66,1./R,1./.66); oc*=es; rq*=es; float A=dot(rq,rq), b=dot(oc,rq)/A, h=b*b-(dot(oc,oc)-1.)/A; if(h<=0.) discard; h=sqrt(h); float t0=max(0.,-b-h), st=(-b+h-t0)/${N}.; 
  float j=fract(52.9829189*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715)))); float x=t0+st*(.2+.6*j); vec3 C=vec3(0.); float T=1.;
  for(int i=0;i<${N};i++){ float hot; float d=den(uCam+rd*x,hot); if(d>.004){ float a=1.-exp(-d*st*(4.+11.*hot)); vec3 e=mix(DK*1.4,MAIN*1.35,smoothstep(.02,.24,hot)); e=mix(e,SUB*1.25,smoothstep(.28,.54,hot)); e=mix(e,HI*1.3,smoothstep(.60,.92,hot)); C+=T*a*e*(1.+.25*uH); T*=1.-a; if(T<.03) break; } x+=st; }
  float al=1.-T; if(al<.01) discard; gl_FragColor=vec4(C,al*.86); }`;
const EMBER = `vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+17.), lf=.7+.6*r2, k=floor(uT/lf+r), ph=fract(uT/lf+r)-(1.-s)*.07; ph=max(0.,ph); vec3 d=sdir(aId+k*13.7); d-=uD*dot(d,uD)*.8; float y=ph*mix(1.5,2.7,uF)*(.6+.6*r);
  w=.011*(.5+r2)*sin(3.1416*pow(s,1.5))*(1.-ph); a=smoothstep(0.,.1,ph)*(1.-smoothstep(.6,.95,ph)); return d*(.2+.35*ph*(1.-.6*uF)+.06*sin(uT*5.+aId*3.+ph*8.))+uD*(y-.12); }`;

// ───── 冰：一叢六角冰晶（中央一根最大），外圈小冰片繞行，幾條細寒氣；飛行時大冰晶朝前、其他往後掃
const ICE_V = n => `${HEAD} attribute float aId; varying vec3 vN,vV,vL; varying float vR,vS;
void main(){ float r=h1(aId+3.), r2=h1(aId+11.), big=step(aId,.5), sml=step(${(n * .55).toFixed(1)},aId); vec3 fw=normalize(mix(uUp,-uD,uF)+1e-4);
  vec3 d; float L,W; vec3 o=vec3(0.); 
  if(big>.5){ d=fw; L=mix(.70,.98,uF); W=.145; o=-fw*.10; }
  else if(sml<.5){ mat3 B=basis(fw); float an=aId*2.39996+uSeed; float el=mix(.15,.95,r); vec3 s=vec3(cos(an),0.,sin(an)); d=normalize(B*(s*cos(el)+vec3(0.,sin(el)*1.0,0.))); d=normalize(mix(d,normalize(d-fw*1.5),uF)); L=mix(.28,.50,r2); W=mix(.055,.10,r2); o=-fw*(.06+.05*r); }
  else { mat3 B=basis(normalize(uUp+vec3(.35,0.,.2))); float an=aId*2.39996+uT*(.7+.5*r)*(1.-.5*uF), R=.55+.22*r2; vec3 h=B*vec3(cos(an)*R,(r-.5)*.22,sin(an)*R); float ph=fract(uT*(1.1+r)+r2); vec3 f=sdir(aId+4.)*(.10+.22*ph)-fw*(.15+1.6*ph); o=mix(h,f,uF); d=normalize(sdir(aId+20.)+sin(uT*1.7+aId)*.3); L=mix(.05,.12,r*r)*(1.-uF*ph); W=L*.38; }
  float sp=(1.-sml)*uT*.45; mat3 B=basis(d); vec3 q=position*vec3(W,L,W), nn=normalize(normal/vec3(W,L,W)); vec3 p=rot(B*q+o,fw,sp), N=rot(B*nn,fw,sp);
  vN=normalize(normalMatrix*N); vL=position; vR=r; vS=sml; vec4 mv=modelViewMatrix*vec4(p,1.); vV=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):-mv.xyz; gl_Position=projectionMatrix*mv; }`;
const ICE_F = `${HEAD}${COL(1)} varying vec3 vN,vV,vL; varying float vR,vS;
void main(){ vec3 n=normalize(vN), v=normalize(vV); float nv=abs(dot(n,v)), fr=pow(1.-nv,2.2), key=pow(max(0.,dot(reflect(-normalize(vec3(-.4,.8,.5)),n),v)),18.), lam=.5+.5*dot(n,normalize(vec3(-.4,.8,.45)));
  float y=clamp(vL.y*.75+.3,0.,1.); vec3 c=mix(vec3(.05,.22,.46),MAIN,smoothstep(.0,.55,y)*.55+.45*lam); c=mix(c,HI,smoothstep(.55,1.05,y)*.75); float vein=1.-smoothstep(.0,.10,abs(vn(vec3(vL.x*3.+vR*9.,vL.y*2.2,vL.z*3.))-.5)); c+=SUB*vein*.22*(1.-fr);
  c+=HI*(fr*.65+key*1.1)+MAIN*.16*(1.+.3*sin(uT*2.3)); float al=clamp(.50+.42*fr+key*.6+.25*vein+.2*vS,0.,1.); gl_FragColor=vec4(c*al,al); }`;
const CHILL = `vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+13.), ph=fract(uT*(.22+.12*r)+r2); vec3 fw=normalize(mix(uUp,-uD,uF)+1e-4); mat3 B=basis(uUp); float th=aId*2.39996+s*(2.2+r)-uT*.9, R=.16+.34*s+.10*ph; vec3 h=B*vec3(cos(th)*R,-.14-.26*s*s-.12*ph,sin(th)*R);
  mat3 F=basis(uD); float tf=aId*2.39996+s*5.-uT*6.; vec3 f=F*vec3(cos(tf)*(.10+.16*s),s*(1.35+.7*r),sin(tf)*(.10+.16*s)); w=mix(.055+.05*r2,.03+.03*r2,uF)*sin(3.1416*pow(s,.8)); a=mix(sin(3.1416*ph),.8,uF)*(1.-s*.6); return mix(h,f,uF); }`;

const CHILL_F = `${HEAD} varying vec2 vU; varying float vA,vR; void main(){ float d=1.-vU.y*vU.y, n=vn(vec3(vU.x*5.-uT*.9,vU.y*1.4+vR*9.,uT*.3+vR*5.)), l=vn(vec3(vU.x*3.-uT*.6,vU.y*6.+vR*20.,vR*7.)); float a=d*d*smoothstep(.22,.8,n*.65+l*.45)*vA*.62; gl_FragColor=vec4(vec3(.80,.90,.97)*a,a); }`;

// ───── 雷：從中心竄出的電弧（主幹＋分岔），每 1/18 秒換形狀；飛行時往後拖成閃電束
const BOLT = NM => `vec3 jag(float s,float id,float amp,vec3 d,float fr){ float x=s*7., i=floor(x), f=fract(x); vec3 a=sdir(id*13.1+i+fr), b=sdir(id*13.1+i+1.+fr); if(i<.5) a=vec3(0.); vec3 o=mix(a,b,f); return (o-d*dot(o,d))*amp; }
vec3 trunk(float s,float id,float fr){ vec3 d=normalize(fib(id,${NM}.)+sdir(id+fr)*.55); vec3 b=normalize(uD*1.5+d*.75); d=normalize(mix(d,b,uF)); float L=(.40+.42*h1(id+2.+fr))*mix(1.,2.1,uF); return d*(s*L+.03)+jag(s,id,.085*(.4+s),d,fr); }
vec3 curve(float s,out float w,out float a){ float id=aId, fr=floor(uT*18.+h1(mod(id,${NM}.)+9.))*3.7; a=.55+.45*step(.3,h1(id+floor(uT*24.)*1.7)); if(id<${NM}.){ w=.060*(1.-s*.82)*(.7+.6*h1(id+fr)); return trunk(s,id,fr); }
  float pr=mod(id,${NM}.), s0=.25+.5*h1(id+6.+fr); s0=floor(s0*7.)/7.; vec3 p0=trunk(s0,pr,fr), d=normalize(normalize(p0+1e-4)+sdir(id+31.+fr)*.95); w=.027*(1.-s*.9); return p0+d*s*(.16+.24*h1(id+4.))+jag(s,id,.030,d,fr)*min(1.,s*6.); }`;
const CORE_V = `${HEAD} varying vec2 vU; void main(){ vU=position.xy; vec4 mv=modelViewMatrix*vec4(0.,0.,0.,1.); mv.xy+=vU*length(modelViewMatrix[0].xyz)*.46; gl_Position=projectionMatrix*mv; }`;
const CORE_F = el => `${HEAD}${COL(el)} varying vec2 vU; void main(){ float d=length(vU), a=atan(vU.y,vU.x), k=floor(uT*18.); float ray=.55+.45*vn(vec3(cos(a)*3.5,sin(a)*3.5,k*1.7)); float g=pow(max(0.,1.-d),2.6)*ray, c=1.-smoothstep(.13,.20,d*(1.+.35*(ray-.7))); vec3 e=MAIN*g*.95+HI*c; gl_FragColor=vec4(e,clamp(c+g*.35,0.,1.)); }`;

// ───── 風：一個旋轉的渦（寬風刃＋很多細氣流繞同一個軸）；飛行時變成往後收的螺旋
const GUST = n => `vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+13.),r3=h1(aId+29.), bl=step(aId,3.5); vec3 ax=normalize(uUp+vec3(.42,0.,.18)+sdir(aId+60.)*mix(.30,.0,bl)); mat3 B=basis(normalize(mix(ax,uD,uF)));
  float ph=fract(uT*(.45+.4*r)+r2), sp=uT*mix(5.5,11.,uF); float lat=mix((r3-.5)*1.9,(aId-1.5)*.36,bl), Rh=mix(.12+.42*sqrt(r2),.34+.07*aId,bl)*(1.+.45*lat); float th=aId*mix(2.39996,1.5708,bl)+s*mix(1.6+1.6*r,2.5,bl)-sp*mix(.8+.5*r,1.,bl);
  vec3 h=vec3(cos(th)*Rh*(.75+.35*s),lat*.40+(s-.5)*.16,sin(th)*Rh*(.75+.35*s)); float y=mix(-.22+s*(1.0+.9*r),-.25+s*.95,bl), Rf=(.02+.21*smoothstep(-.30,.25,y))*(1.-.65*smoothstep(.2,1.6,y))*mix(.25+.95*r2,1.2,bl); float tf=aId*mix(2.39996,1.5708,bl)+s*mix(1.6+1.6*r,3.,bl)-sp; vec3 f=vec3(cos(tf)*Rf,y,sin(tf)*Rf);
  w=mix(.007+.016*r*r,.080,bl)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),mix(1.3,2.,bl)))),.8)*mix(1.,.8,uF); a=mix(mix(sin(3.1416*ph),1.,uF*.7),1.,bl); return B*mix(h,f,uF); }`;
const GUST_F = `${HEAD}${COL(3)} varying vec2 vU; varying float vA,vR;
void main(){ float y=vU.y,s=vU.x,f=fwidth(y)+.002; float lead=smoothstep(.42-f,.42+f,y)*(1.-smoothstep(.95-f,.95,y)), x=y*1.7+vR*5.+.25*vn(vec3(s*3.-uT*2.,vR*9.,0.)), ln=1.-smoothstep(.07,.10+f*1.6,abs(fract(x)-.5)), inb=smoothstep(-.98,-.7,y)*(1.-smoothstep(.95-f,.95,y)); float hot=smoothstep(.5,.95,s);
  vec3 e=mix(MAIN,HI,.3+.7*hot)*lead+SUB*ln*inb*.6*(1.-lead)+MAIN*.20*inb+DK*.15*inb; float al=max(lead*.95,inb*(.34+.45*ln)); gl_FragColor=vec4(e,al)*vA; }`;

// ───── 土：幾塊大岩石拼成的碎裂石塊（縫隙會一張一合），外圈碎石繞行；飛行時碎石往後甩、帶沙色細線
const ROCK_V = n => `${HEAD} attribute float aId; varying vec3 vN,vP,vV; varying float vR,vG;
void main(){ float r=h1(aId+3.), r2=h1(aId+11.), sm=step(${n}.5,aId+1.); vec3 fw=normalize(mix(uUp,-uD,uF)+1e-4), ax=normalize(uUp+vec3(.2,.0,.1)); vec3 o; float S; vec3 k=sdir(aId+7.); float an=0.; float br=.5+.5*sin(uT*1.9);
  if(sm<.5){ vec3 d=fib(aId,${n}.); o=d*(.29+.035*br+.02*sin(uT*2.7+aId*2.))*(aId<.5?.0:1.); S=aId<.5?.40:mix(.17,.30,r); an=r*6.; if(aId>.5){ S*=1.-.35*uF; o=mix(o,o*.85-fw*.16,uF); } }
  else { float id=aId-${n}., q=id*2.39996+uT*(1.2+.8*r), R=.52+.26*r2; vec3 h=basis(ax)*vec3(cos(q)*R,(r-.5)*.5,sin(q)*R); float ph=fract(uT*(1.0+.8*r)+r2); vec3 f=sdir(aId+4.)*(.16+.26*ph)-fw*(.05+1.5*ph); o=mix(h,f,uF); S=mix(.022,.070,r2*r2)*(1.-uF*ph*.8); an=uT*(2.+4.*r); }
  vec3 sq=vec3(1.,.82+.3*r,1.1); vec3 p=rot(position*sq*S,k,an)+o, N=rot(normalize(normal/sq),k,an); if(sm<.5){ float w=uT*mix(.35,3.2,uF); vec3 wa=normalize(mix(ax,cross(fw,vec3(.3,.8,.2)),uF)); p=rot(p,wa,w); N=rot(N,wa,w); vG=(1.-smoothstep(.10,.34,length(p)))*.6; } else vG=0.;
  vN=normalize(normalMatrix*N); vP=position*1.6+aId*3.; vR=r; vec4 mv=modelViewMatrix*vec4(p,1.); vV=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):-mv.xyz; gl_Position=projectionMatrix*mv; }`;
const ROCK_F = `${HEAD}${COL(4)} varying vec3 vN,vP,vV; varying float vR,vG;
void main(){ vec3 n=normalize(vN), v=normalize(vV); float key=max(0.,dot(n,normalize(vec3(-.45,.75,.5)))), sky=.5+.5*n.y, fr=pow(1.-abs(dot(n,v)),3.); float g=vn(vP*4.)*.5+vn(vP*11.)*.3+vn(vP*27.)*.2; float st=smoothstep(.45,.6,vn(vec3(vP.x*1.2,vP.y*5.,vP.z*1.2)));
  vec3 b=mix(SUB*vec3(.98,1.08,1.2),MAIN*vec3(1.,.96,.88),smoothstep(.05,.6,vR+.35*(st-.5)))*(.62+g*.75); vec3 c=b*(vec3(1.22,1.10,.92)*key*1.35+vec3(.36,.37,.40)*sky+.08); float w=abs(vn(vP*1.7)-.5)+.3*abs(vn(vP*5.)-.5); c*=mix(.30,1.,smoothstep(.015,.055,w)); c+=vec3(.86,.68,.40)*(fr*.20+vG*(.55+.25*sin(uT*1.9))); gl_FragColor=vec4(c,1.); }`;
const GRIT = `vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+17.), q=aId*2.39996+s*(1.1+r)+uT*(1.6+r); mat3 B=basis(normalize(uUp+vec3(.2,0.,.1)+sdir(aId)*.12)), F=basis(uD); float R=.50+.24*r2; vec3 h=B*vec3(cos(q)*R,(r-.5)*.34,sin(q)*R), f=F*vec3(cos(aId*2.4)*(.20+.10*s*r),.02+s*(1.0+.9*r),sin(aId*2.4)*(.20+.10*s*r)); w=(.006+.012*r2)*sin(3.1416*pow(s,.7))*(1.-.35*uF); a=mix(.75,.6+.4*sin(uT*9.+aId*4.),uF); return mix(h,f,uF); }`;
const GRIT_F = `${HEAD} varying vec2 vU; varying float vA,vR; void main(){ float d=abs(vU.y),f=fwidth(d)+.001, b=1.-smoothstep(.8-f,.8+f,d); vec3 c=mix(vec3(.42,.32,.19),vec3(.78,.65,.43),vR); gl_FragColor=vec4(c,1.)*b*vA*.85; }`;

const MATS = {};   // 著色器程式依字串快取，每顆球各自一份 uniform
function mk(g, vs, fs, U, o = {}) { const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms: U, vertexShader: vs, fragmentShader: fs, transparent: true, depthWrite: !!o.solid, depthTest: true, side: o.side ?? THREE.DoubleSide, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor })); m.frustumCulled = false; m.renderOrder = o.ro || 0; m.userData.k5 = 1; return m; }   // k5：形狀在顯示卡裡算，幾何的外框不能拿來當大小（index.html cfBox 看這個）
export function createOrb(el, opts = {}) {
  const M = !!opts.mobile, obj = new THREE.Group(), v = new V3(), qi = new THREE.Quaternion(), wq = new THREE.Quaternion(); obj.scale.setScalar(opts.scale ?? 1);
  const U = { uT: { value: 0 }, uF: { value: opts.bolt ? 1 : 0 }, uH: { value: .5 }, uSeed: { value: ((opts.seed ?? 1) * .6180339) % 1 * 9 }, uD: { value: new V3(0, 1, 0) }, uUp: { value: new V3(0, 1, 0) }, uCam: { value: new V3() } };
  const rib = (k, n, seg, curve, fs, ro) => obj.add(mk(instG('rib' + seg, strip(seg), n), RIB_V(curve), fs, U, { ro }));
  if (el === 0) { const f = mk(ball(), FIRE_V, FIRE_F(M ? 16 : 22), U, { side: THREE.BackSide, ro: 2 }); f.onBeforeRender = (r, s, cam) => { if (cam.isOrthographicCamera) { const e = cam.matrixWorld.elements; U.uCam.value.setFromMatrixPosition(f.matrixWorld).addScaledVector(v.set(e[8], e[9], e[10]).normalize(), 30 * f.matrixWorld.getMaxScaleOnAxis()); } else U.uCam.value.setFromMatrixPosition(cam.matrixWorld);   /* 鏡頭模式是正交鏡頭（視線全部平行）：當成從正前方很遠的地方看 */ f.worldToLocal(U.uCam.value); f.material.uniformsNeedUpdate = true; }; obj.add(f); rib('e', M ? 12 : 30, 6, EMBER, LINE_F(0, 1.1, .3), 3); }
  else if (el === 1) { const n = M ? 16 : 30; obj.add(mk(instG('cry', crystal(), n), ICE_V(n), ICE_F, U, { ro: 2 })); rib('c', M ? 6 : 12, 24, CHILL, CHILL_F, 1); }
  else if (el === 2) { const a = M ? 9 : 14; obj.add(mk(quad(), CORE_V, CORE_F(2), U, { ro: 4 })); rib('b', a + (M ? 14 : 28), 18, BOLT(a), LINE_F(2, 1.15, .75), 3); }
  else if (el === 3) rib('g', M ? 30 : 72, 28, GUST(4), GUST_F, 2);
  else { const n = M ? 8 : 11; obj.add(mk(instG('sto', stone(M ? 1 : 2), n + (M ? 12 : 26)), ROCK_V(n), ROCK_F, U, { solid: true, ro: 2 })); rib('s', M ? 8 : 18, 14, GRIT, GRIT_F, 3); }
  for (const m of obj.children) m.userData.cfR = .85;   // 真正看得到的半徑（鏡頭模式判斷有沒有超出畫面用）
  let fly = opts.bolt ? 1 : 0, age = 0; const up = new V3(0, 1, 0), D = new V3();
  return { obj, update(t, dt = 1 / 60, st = {}) {
    age += dt; fly += ((st.flying ? 1 : 0) - fly) * Math.min(1, dt * 9); obj.getWorldQuaternion(wq); qi.copy(wq).invert(); U.uUp.value.copy(up).applyQuaternion(qi);
    if (st.dir) D.copy(st.dir).applyQuaternion(qi).negate().normalize(); else D.copy(U.uUp.value); U.uD.value.copy(U.uUp.value).multiplyScalar(1 - fly).addScaledVector(D, fly); if (U.uD.value.lengthSq() < 1e-4) U.uD.value.copy(D); U.uD.value.normalize();
    U.uT.value = age + 20; U.uF.value = fly * fly * (3 - 2 * fly); U.uH.value = st.heat ?? .5; return true; },
    dispose() { obj.traverse(o => { if (o.material) o.material.dispose(); }); } };
}
// 給範圍招式（fx3d/area5）共用的幾何與著色器
export const KIT = { crystal, stone, strip, quad, instG, HEAD, COL, RIB_V, LINE_F, EMBER, ICE_F, CHILL_F, GUST_F, ROCK_F, GRIT_F, mk };
