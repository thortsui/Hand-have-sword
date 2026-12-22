// fx3d/blast5/core.js — 五系命中爆炸新版（2026-12-22，樣品，還沒接進遊戲）
// 原則：硬邊、少量大形狀、白芯很小、暗邊撐亮背景；不用灰霧團、不用電漿球殼、不用 X 斬痕。
// 動畫全部在頂點著色器用 uT 算，CPU 每格只寫幾個 uniform；幾何全模組共用。每個爆炸 3～5 個 draw call。
// 介面同 classic：create(el, opts) → { obj, update(t, dt) → false＝播完, dispose() }
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { EL, glsl3 } from '../fxpalette.js';

const TAU = Math.PI * 2, LIFE = 0.8, RMAX = 1.25;
const V3 = THREE.Vector3;
function rng(a) { return () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }

// ───────── 共用幾何（只建一次） ─────────
const GEO = {};
const geo = (k, f) => GEO[k] || (GEO[k] = f());
function inst(base, n) { const g = new THREE.InstancedBufferGeometry(); g.index = base.index; for (const k in base.attributes) g.setAttribute(k, base.attributes[k]); const id = new Float32Array(n); for (let i = 0; i < n; i++) id[i] = i; g.setAttribute('aId', new THREE.InstancedBufferAttribute(id, 1)); g.instanceCount = n; return g; }
function flat(pos) { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.computeVertexNormals(); return g; }
// 尖刺：+Y 方向、根部窄、三成處最寬、歪斜的尖端；不共用頂點 → 切面分明
const spikeBase = () => geo('spike', () => { const R = rng(5), N = 6, ring = (y, r, j) => Array.from({ length: N }, (_, i) => { const a = (i + (R() - .5) * .5) / N * TAU, q = r * (1 + (R() - .5) * j); return [Math.cos(a) * q, y + (R() - .5) * .08, Math.sin(a) * q]; });
  const A = ring(0, .45, .3), B = ring(.3, 1, .4), C = ring(.66, .56, .4), T = [.16, 1, -.1], p = [];
  for (let i = 0; i < N; i++) { const j = (i + 1) % N; p.push(...A[i], ...B[j], ...A[j], ...A[i], ...B[i], ...B[j], ...B[i], ...C[j], ...B[j], ...B[i], ...C[i], ...C[j], ...C[i], ...T, ...C[j]); } return flat(p); });
const shardBase = () => geo('shard', () => { const R = rng(9), g = new THREE.IcosahedronGeometry(1, 0), a = g.attributes.position, m = new Map(), p = []; for (let i = 0; i < a.count; i++) { const k = [a.getX(i), a.getY(i), a.getZ(i)].map(v => v.toFixed(3)).join(); if (!m.has(k)) m.set(k, .65 + R() * .6); const s = m.get(k); p.push(a.getX(i) * s, a.getY(i) * s * .72, a.getZ(i) * s * 1.15); } return flat(p); });
const stripBase = n => geo('strip' + n, () => { const p = [], ix = []; for (let i = 0; i <= n; i++) p.push(i / n, -1, 0, i / n, 1, 0); for (let i = 0; i < n; i++) { const a = i * 2; ix.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setIndex(ix); return g; });
const instG = (k, base, n) => geo(k + n, () => inst(base(), n));

// ───────── GLSL ─────────
const NZ = /* glsl */`
float h1(float n){ return fract(sin(n*91.345+uSeed*7.31)*4758.5453); }
vec3 sdir(float n){ float z=h1(n)*2.-1., a=h1(n+.37)*6.2832, r=sqrt(1.-z*z); return vec3(cos(a)*r,z,sin(a)*r); }
vec3 fib(float i,float n){ float z=1.-(2.*i+1.)/n, a=i*2.39996+uSeed, r=sqrt(max(0.,1.-z*z)); return vec3(cos(a)*r,z,sin(a)*r); }
float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
  return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
float eo(float x){ x=clamp(x,0.,1.); return 1.-(1.-x)*(1.-x)*(1.-x); }
vec3 rot(vec3 v,vec3 k,float a){ float c=cos(a),s=sin(a); return v*c+cross(k,v)*s+k*dot(k,v)*(1.-c); }
mat3 basis(vec3 y){ vec3 x=normalize(cross(abs(y.y)<.9?vec3(0,1,0):vec3(1,0,0),y)); return mat3(x,y,cross(x,y)); }`;
const HEAD = `precision highp float; uniform float uT,uK,uSeed; uniform vec3 uUp;\n${NZ}`;
const COL = el => `const vec3 MAIN=${glsl3(EL[el].main)}, SUB=${glsl3(EL[el].sub)}, HI=${glsl3(EL[el].hi)}, DK=${glsl3(EL[el].dk)};\n`;

// 實體塊（岩石／冰）：固定主光＋天光，切面法線直接來自幾何
const SOLID_F = el => `${HEAD}${COL(el)} varying vec3 vN,vP,vV; varying float vR,vA,vH,vL;
void main(){ if(vA<=.01) discard; vec3 n=normalize(vN); float key=max(0.,dot(n,normalize(vec3(-.45,.75,.5)))), sky=.5+.5*n.y; float fr=pow(1.-abs(dot(n,normalize(vV))),2.5);
${el === 1 ? `  float inn=vn(vP*2.6+vR*9.), ref=pow(max(0.,dot(reflect(-normalize(vV),n),normalize(vec3(-.3,.7,.6)))),14.); vec3 c=mix(vec3(.03,.2,.5),MAIN,smoothstep(.05,.75,key*.7+vL*.55)); c=mix(c,SUB,smoothstep(.45,1.,vL)*.7); c+=vec3(.12,.42,.62)*smoothstep(.45,.75,inn)*(.35+.5*(1.-key)); c=mix(c,HI,clamp(fr*.75+smoothstep(.8,1.,key)*.45,0.,1.)); c+=HI*ref*.45; c=mix(c,HI*1.12,vH);
  c+=HI*.13*(1.-smoothstep(.02,.09,abs(inn-.5)));`
    : `  float g=vn(vP*7.+vR*13.)*.5+vn(vP*19.)*.25; vec3 b=mix(SUB,MAIN,vR)*(.75+g*.7); vec3 c=b*(vec3(1.25,1.12,.95)*key*1.25+vec3(.34,.38,.46)*sky+.1); c+=vec3(.9,.8,.62)*fr*.16;
  float w=abs(vn(vP*3.2+vR*7.)-.5)+.35*abs(vn(vP*8.)-.5)*.5; float ck=1.-smoothstep(.02,.06,w); c=mix(c,vec3(.06,.05,.045),(1.-smoothstep(.05,.1,w))*.75); c+=ck*vH*HI*.55; c+=HI*vH*vH*(1.-vL)*(1.-vL)*.35;`}
  gl_FragColor=vec4(c,1.); }`;
const SPIKE_V = (n, el) => `${HEAD} attribute float aId; varying vec3 vN,vP,vV; varying float vR,vA,vH,vL;
void main(){ float r=h1(aId+3.), r2=h1(aId+11.), big=step(aId,${(n * .4).toFixed(1)}); vec3 d=normalize(fib(aId,${n}.)+sdir(aId+50.)*.3+uUp*.22);
  float L=mix(.42,.7,r)+big*.42, W=(mix(.05,.085,r2)+big*.05)*${el === 4 ? '1.75' : '1.'}; L*=${el === 4 ? '.88' : '1.'}; float g=uT/.11; g=g<1.?1.12*eo(g):1.+.12*exp(-(g-1.)*5.);
  float tb=.26+.16*r, u=max(0.,uT-tb), k=1.-smoothstep(.0,.3,u); k*=k; mat3 B=basis(d); vec3 P0=position; ${el === 4 ? 'P0.xz*=1.+.9*smoothstep(.5,1.,P0.y)*step(P0.y,.9); P0.y=min(P0.y,.8+.1*r);' : ''}
  vec3 q=P0*vec3(W,L*g,W); q.xz*=mix(.4,1.,min(1.,uT/.09)); vec3 ax=normalize(cross(d,sdir(aId+9.)));
  vec3 c0=vec3(0.,L*.45,0.); q=(q-c0)*k; vec3 w=rot(B*q,ax,u*(4.+5.*r2)); vec3 p=w+B*c0*g+d*(.03+u*(1.1+r))-uUp*2.6*u*u;
  vN=normalize(normalMatrix*rot(B*normalize(normal/vec3(W,L,W)),ax,u*(4.+5.*r2))); vP=position*vec3(.6,1.6,.6)+aId; vR=r2; vA=k; vL=position.y; vH=${el === 1 ? '.85*exp(-uT*16.)' : 'exp(-uT*3.2)'};
  vec4 mv=modelViewMatrix*vec4(p*uK,1.); vV=-mv.xyz; gl_Position=k<.02?vec4(2.,2.,2.,1.):projectionMatrix*mv; }`;
const SHARD_V = (el) => `${HEAD} attribute float aId; varying vec3 vN,vP,vV; varying float vR,vA,vH,vL;
void main(){ float r=h1(aId+3.), r2=h1(aId+21.); vec3 d=normalize(sdir(aId)+uUp*.35), ax=sdir(aId+70.); float sp=1.6+3.4*r, dr=2.6;
  float D=sp/dr*(1.-exp(-dr*uT)); float s=(.022+.075*r2*r2)*(1.-smoothstep(.5,.78,uT-.1*r)); float a=uT*(7.+12.*r);
  vec3 q=rot(position*s,ax,a); vec3 p=d*(.1+D)-uUp*2.4*uT*uT+q; vN=normalize(normalMatrix*rot(normal,ax,a)); vP=position*.5+aId; vR=r; vA=1.; vL=.5; vH=${el === 1 ? '.5*exp(-uT*9.)' : 'exp(-uT*4.)*step(.45,r)'};
  vec4 mv=modelViewMatrix*vec4(p*uK,1.); vV=-mv.xyz; gl_Position=s<.001?vec4(2.,2.,2.,1.):projectionMatrix*mv; }`;

// 帶子：curve(s,id) 決定路徑，寬度在畫面空間展開（永遠面向鏡頭，端點收尖）
const RIB_V = curve => `${HEAD} attribute float aId; varying vec2 vU; varying float vA,vR;\n${curve}
void main(){ float s=position.x,w=0.,a=0.; vec3 p=curve(s,aId,w,a); float w2=0.,a2=0.; vec3 p2=curve(s+.012,aId,w2,a2);
  vec4 A=modelViewMatrix*vec4(p*uK,1.),B=modelViewMatrix*vec4(p2*uK,1.); float sc=length(modelViewMatrix[0].xyz)*uK;
  vec2 t=B.xy*A.z/min(B.z,-.001)-A.xy; t=length(t)<1e-6?vec2(1.,0.):normalize(t); A.xy+=vec2(-t.y,t.x)*position.y*w*sc; vU=vec2(s,position.y); vA=a; vR=h1(aId+5.); gl_Position=a<=.003?vec4(2.,2.,2.,1.):projectionMatrix*A; }`;
// 線：小白芯 → 主色 → 暗邊
const LINE_F = (el, bright = 1, dark = .55) => `${HEAD}${COL(el)} varying vec2 vU; varying float vA,vR;
void main(){ float d=abs(vU.y),f=fwidth(d)+.001; float core=1.-smoothstep(.15-f,.15+f,d), body=1.-smoothstep(.42-f,.42+f,d), rim=1.-smoothstep(.7,1.,d);
  vec3 e=${el === 4 ? 'vec3(.5,.37,.2)*body+vec3(.24,.2,.12)*core' : 'MAIN*body*1.15+HI*core*.85'}+DK*rim*(1.-body)*.9; gl_FragColor=vec4(e*vA*${bright.toFixed(2)},clamp(max(body*.9,rim*${dark.toFixed(2)})*vA,0.,1.)); }`;

const STREAK = (spd, grav, w, len) => `vec3 curve(float s,float id,out float w,out float a){ float r=h1(id+3.),r2=h1(id+17.); vec3 d=normalize(sdir(id)+uUp*.15); float sp=${spd[0]}+${spd[1]}*r, dr=4.2, t=max(0.,uT-(1.-s)*${len}*(.5+r2));
  float life=.25+.45*r2; w=${w}*(.4+.9*r2)*sin(3.1416*pow(clamp(s,0.,1.),1.6)); a=(1.-smoothstep(life*.6,life,uT))*step(.0,uT); return d*(.08+sp/dr*(1.-exp(-dr*t)))-uUp*${grav}*t*t; }`;
// 閃電：每 1/18 秒換一次形狀；前 NM 條是主幹，其餘從主幹中段分岔
const BOLT = NM => `vec3 jag(float s,float id,float amp,vec3 d){ float fr=floor(uT*18.)*3.7, x=s*9., i=floor(x), f=fract(x); vec3 a=sdir(id*13.1+i+fr), b=sdir(id*13.1+i+1.+fr); if(i<.5) a=vec3(0.); vec3 o=mix(a,b,f); return (o-d*dot(o,d))*amp; }
vec3 trunk(float s,float id){ vec3 d=normalize(fib(id,${NM}.)+sdir(id+40.)*.45); float L=(.85+.45*h1(id+2.))*eo(uT/.12); return d*(s*L+.03)+jag(s,id,.085*(.4+s),d); }
vec3 curve(float s,float id,out float w,out float a){ float fl=.55+.45*step(.3,h1(id+floor(uT*24.)*1.7)); float end=.42+.3*h1(id+8.); a=fl*(1.-smoothstep(end*.75,end,uT));
  if(id<${NM}.){ w=.115*(1.-s*.85)*(1.-.5*smoothstep(.15,.6,uT)); return trunk(s,id); }
  float pr=mod(id,${NM}.), s0=.3+.45*h1(id+6.); s0=floor(s0*9.)/9.; vec3 p0=trunk(s0,pr), d=normalize(normalize(p0+1e-4)+sdir(id+31.)*.95); w=.046*(1.-s*.9); a*=smoothstep(.04,.1,uT); return p0+d*s*(.3+.36*h1(id+4.))*eo((uT-.04)/.12)+jag(s,id,.05,d)*min(1.,s*6.); }`;
// 風：從中心旋出的寬氣流帶（每條自己的傾斜軸 → 立體，不會疊成平面圓盤）
const GUST = `vec3 curve(float s,float id,out float w,out float a){ float r=h1(id+3.),r2=h1(id+13.),r3=h1(id+29.); vec3 ax=normalize(uUp+sdir(id+60.)*.42); mat3 B=basis(ax); float e=eo(uT/.42); float sg=mod(id,18.)/18.*6.2832+r*.5; float th=sg+s*(1.5+1.3*r)+uT*(13.-9.*e)+e*1.6; float R=(.12+1.05*e*(.35+.65*r2))*(.5+.5*s);
  w=(.015+.05*r*r*r)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),2.2))),.8)*(.6+.7*e); a=smoothstep(0.,.04,uT)*(1.-smoothstep(.3+.2*r,.58+.18*r,uT)); return B*vec3(cos(th)*R,(r3-.5)*1.5*e*(1.-.45*r2)+.22*s*e*(r-.3),sin(th)*R); }`;
const GUST_F = `${HEAD}${COL(3)} varying vec2 vU; varying float vA,vR;
void main(){ float y=vU.y,s=vU.x,f=fwidth(y)+.002; float er=vn(vec3(s*7.-uT*12.,y*3.5+vR*17.,vR*31.))*.8+s*.35; float cut=smoothstep(.0,.06,er-(1.-vA)*1.2-.12*(1.-s));
  float lead=smoothstep(.5-f,.5+f,y)*(1.-smoothstep(.95-f,.95,y)); float x=y*1.6+vR*5.+.25*vn(vec3(s*3.,vR*9.,0.)); float ln=1.-smoothstep(.07,.10+f*1.6,abs(fract(x)-.5)); float inb=smoothstep(-.98,-.7,y)*(1.-smoothstep(.95-f,.95,y));
  float hot=smoothstep(.55,.95,s); vec3 e=mix(MAIN,HI,.35+.65*hot)*lead+SUB*ln*inb*.6*(1.-lead)+MAIN*.16*inb; float al=max(lead*.95,inb*(.26+.45*ln)); gl_FragColor=vec4(e*cut,al*cut); }`;
// 火舌：根部寬、往外往上捲、尖端撕裂
const TONGUE = n => `vec3 curve(float s,float id,out float w,out float a){ float r=h1(id+3.),r2=h1(id+13.); vec3 d=normalize(fib(id,${n}.)+sdir(id+20.)*.4+uUp*.3); float e=eo(uT/.26); float L=(.5+.55*r)*e; vec3 sd=normalize(cross(d,sdir(id+8.))); float wv=sin(s*5.-uT*17.+r2*6.)*.10*s;
  w=(.13+.1*r2)*pow(max(0.,1.-s),.6)*(.35+.65*smoothstep(0.,.2,s))*(1.-.5*smoothstep(.2,.7,uT)); a=1.-smoothstep(.2+.2*r,.52+.2*r,uT); return d*(.12+.18*e+s*L)+sd*wv+uUp*(s*s*.28*e+uT*uT*.7); }`;
const TONGUE_F = `${HEAD}${COL(0)} varying vec2 vU; varying float vA,vR;
void main(){ float s=vU.x,y=abs(vU.y); float n=vn(vec3(s*4.5-uT*9.,vU.y*1.6,vR*40.))*.65+vn(vec3(s*11.-uT*17.,vU.y*4.,vR*40.))*.35; float h=(1.-y*y)*(1.12-s*.75)+(n-.5)*1.05-(1.-vA)*1.25; float f=fwidth(h)+.01; float a=smoothstep(.12-f,.12+f,h); if(a<.01) discard;
  float th=1.-abs(n*2.-1.); vec3 c=mix(DK*1.1,MAIN,smoothstep(.12,.34,h)); c=mix(c,SUB,smoothstep(.4,.72,h)); c=mix(c,HI,smoothstep(.85,1.15,h)); c+=SUB*pow(th,9.)*.4*smoothstep(.2,.5,h); gl_FragColor=vec4(c*a,a*.96); }`;
const BALL_V = `${HEAD} varying vec3 vP,vN,vV; void main(){ vec3 d=normalize(position); float e=eo(uT/.24); float n=vn(d*2.6+vec3(0.,-uT*3.,uSeed)); float n2=vn(d*6.+uSeed-uT*2.); float R=.08+.46*e; vec3 p=d*R*(.72+.5*n+.18*n2)+uUp*(uT*uT*.55); vP=d; vN=normalMatrix*d; vec4 mv=modelViewMatrix*vec4(p*uK,1.); vV=-mv.xyz; gl_Position=projectionMatrix*mv; }`;
const BALL_F = `${HEAD}${COL(0)} varying vec3 vP,vN,vV; void main(){ vec3 q=vP*3.1+vec3(uSeed,-uT*4.,0.); vec3 w=vec3(vn(q+3.),vn(q+9.),vn(q+17.))-.5; float n=vn(q+w*2.4), r1=1.-abs(vn(q*2.1+w*3.)*2.-1.), r2=1.-abs(vn(q*4.6+w*4.+5.)*2.-1.); float fil=pow(r1,5.)*.75+pow(r2,8.)*.5; float age=smoothstep(.05,.5,uT); float er=n*.7+r1*.3-age*.98; float f=fwidth(er)+.008; float a=smoothstep(.02-f,.02+f,er); if(a<.01) discard;
  float fr=abs(dot(normalize(vN),normalize(vV))); float heat=(1.-age)*1.15*fr+fil*.62+.12-(1.-fr)*.25; heat+=(1.-smoothstep(.02,.1,er))*.4*age; vec3 c=mix(vec3(.07,.015,.008),DK*1.3,smoothstep(.0,.22,heat)); c=mix(c,MAIN,smoothstep(.2,.5,heat)); c=mix(c,SUB,smoothstep(.52,.88,heat)); c=mix(c,HI,smoothstep(.95,1.3,heat)); gl_FragColor=vec4(c*a,a); }`;
// 閃光：四芒＋小白芯，0.1 秒內結束
const FLASH_V = `${HEAD} varying vec2 vU; void main(){ vU=(position.xy-vec2(.5,0.))*vec2(2.,1.); vec4 mv=modelViewMatrix*vec4(0.,0.,0.,1.); float sc=length(modelViewMatrix[0].xyz)*uK; mv.xy+=vU*sc*(.55+uT*4.); mv.z+=.25*sc; gl_Position=uT>.13?vec4(2.,2.,2.,1.):projectionMatrix*mv; }`;
const FLASH_F = el => `${HEAD}${COL(el)} varying vec2 vU; void main(){ float a=uSeed; vec2 p=mat2(cos(a),-sin(a),sin(a),cos(a))*vU; float d=length(p), k=1.-smoothstep(.02,.13,uT); float st=max(0.,1.-abs(p.x)*18.*(.3+d))*max(0.,1.-abs(p.y)*1.1)+max(0.,1.-abs(p.y)*18.*(.3+d))*max(0.,1.-abs(p.x)*1.1); float c=1.-smoothstep(.1,.24,d); float g=pow(max(0.,1.-d),3.); vec3 e=(HI*(c+st*.8)+MAIN*g*.55)*k; gl_FragColor=vec4(e,clamp(c*k,0.,1.)); }`;

// 雷的體積光：中心亮、邊緣帶放射狀細紋，隨電弧一起閃，不是球殼
const GLOW_V = `${HEAD} varying vec2 vU; void main(){ vU=(position.xy-vec2(.5,0.))*vec2(2.,1.); vec4 mv=modelViewMatrix*vec4(0.,0.,0.,1.); mv.xy+=vU*length(modelViewMatrix[0].xyz)*uK*(.55+.6*eo(uT/.2)); gl_Position=uT>.62?vec4(2.,2.,2.,1.):projectionMatrix*mv; }`;
const GLOW_F = el => `${HEAD}${COL(el)} varying vec2 vU; void main(){ float d=length(vU), a=atan(vU.y,vU.x), fr=floor(uT*18.); float ray=pow(1.-abs(vn(vec3(cos(a)*5.,sin(a)*5.,fr*3.7+d*1.5))*2.-1.),3.); float k=(1.-smoothstep(.2,.6,uT))*(.75+.25*h1(fr)); float g=pow(max(0.,1.-d),2.2)*(.55+.9*ray)*k; gl_FragColor=vec4(MAIN*g*.95+HI*pow(max(0.,1.-d*2.4),3.)*k*.8,g*.35); }`;

function mat(vs, fs, solid) { return new THREE.ShaderMaterial({ vertexShader: vs, fragmentShader: fs, transparent: true, depthWrite: !!solid, depthTest: true, side: solid ? THREE.FrontSide : THREE.DoubleSide, blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor }); }
const _c = new V3(), _p = new V3(), _s = new V3(), _q = new THREE.Quaternion();

export function create(el, opts = {}) {
  const mob = !!opts.mobile, S = (opts.scale ?? 1) * (el === 1 ? 1.4 : 1),   /* 遊戲的 FX3D_K.boomEl 把冰縮成 0.7 倍（舊版冰會佔滿畫面）→ 新版補回來，五系一樣大 */ ro = opts.renderOrder ?? 20, pick = (a, b) => mob ? b : a;
  const obj = new THREE.Group(); obj.scale.setScalar(S);
  const U = { uT: { value: 0 }, uK: { value: 1 }, uSeed: { value: ((opts.seed ?? 7) % 97) * .173 }, uUp: { value: new V3(0, 1, 0) } }, ms = [];
  const fit = (r, sc, cam) => { obj.matrixWorld.decompose(_p, _q, _s); const d = _p.distanceTo(cam.getWorldPosition(_c)); let k = Math.min(1, .5 * d / Math.max(RMAX * _s.x, 1e-6)); if (cam.isPerspectiveCamera && cam.aspect < 1) k *= .55 + .45 * cam.aspect; U.uK.value = cam.isPerspectiveCamera ? k : 1; };   // 外緣不超過離鏡頭距離的一半
  const add = (g, vs, fs, o, solid) => { const m = new THREE.Mesh(g, mat(vs, fs, solid)); Object.assign(m.material.uniforms, U); m.frustumCulled = false; m.renderOrder = ro + o; m.onBeforeRender = fit; obj.add(m); ms.push(m); return m; };
  const strip = (n, seg) => instG('rib' + seg + '_', () => stripBase(seg), n);
  if (el === 0) {
    add(geo('ball' + mob, () => new THREE.IcosahedronGeometry(1, pick(16, 8))), BALL_V, BALL_F, 1, true);
    const n = pick(20, 11); add(strip(n, 12), RIB_V(TONGUE(n)), TONGUE_F, 2);
    add(strip(pick(46, 20), 4), RIB_V(STREAK(['3.0', '4.6'], '1.1', '.017', '.055')), LINE_F(0, 1.1, .3), 4);
  } else if (el === 1 || el === 4) {
    const n = el === 4 ? pick(15, 10) : pick(22, 13); add(instG('spike', spikeBase, n), SPIKE_V(n, el), SOLID_F(el), 1, true);
    add(instG('shard', shardBase, pick(54, 24)), SHARD_V(el), SOLID_F(el), 2, true);
    add(strip(pick(34, 14), 4), RIB_V(STREAK(['3.2', '3.8'], '1.4', el === 1 ? '.014' : '.016', '.06')), LINE_F(el, el === 1 ? 1 : 1.25, .4), 4);
  } else if (el === 2) {
    const nm = pick(14, 8), n = nm * pick(5, 3); add(stripBase(1), GLOW_V, GLOW_F(2), 0); add(strip(n, 27), RIB_V(BOLT(nm)), LINE_F(2, 1.15, .85), 2);
    add(strip(pick(44, 18), 4), RIB_V(STREAK(['3.4', '4.6'], '1.6', '.014', '.04')), LINE_F(2, 1.1, .4), 3);
  } else {
    add(strip(pick(72, 36), 26), RIB_V(GUST), GUST_F, 2);
    add(strip(pick(60, 24), 4), RIB_V(STREAK(['2.8', '3.6'], '.2', '.012', '.09')), LINE_F(3, 1, .45), 3);
  }
  add(stripBase(1), FLASH_V, FLASH_F(el), 6).material.depthTest = false;
  return { obj,
    update(t, dt) { U.uT.value = t; obj.getWorldQuaternion(_q).invert(); U.uUp.value.set(0, 1, 0).applyQuaternion(_q); return t < (opts.dur ?? LIFE); },
    dispose() { for (const m of ms) m.material.dispose(); obj.removeFromParent(); } };   // 幾何是全模組共用的，不釋放
}
