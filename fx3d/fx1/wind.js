// 風系 3D 特效模組（three.js r170）
// 匯出：createOrb、createBolt、createExplosion、createNova、createPillar、createVortex、createMeteor
// 共通：每個工廠回傳 { obj, update(t, dt, state) → false＝播完, dispose() }；t＝出生後經過秒數
// 材質：transparent、depthWrite:false、premultiplied（rgb＝發光、a＝遮擋），亮背景靠遮擋讀得出來
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { PALS, glsl3 } from '../fxpalette.js'; const EL1 = PALS.fx1;   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js 的 PALS.fx1（快速版特效選這個風格時也讀同一張），數值跟原本寫死的一樣

// ---------------------------------------------------------------- 共用 GLSL
const NZ = /* glsl */`
float h1(float n){ return fract(sin(n*127.1+.31)*43758.5453); }
float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
  return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
float rid(float n){ return 1.-abs(n*2.-1.); }
mat2 r2(float a){ float c=cos(a),s=sin(a); return mat2(c,-s,s,c); }
vec3 rotAx(vec3 v,vec3 k,float a){ float c=cos(a),s=sin(a); return v*c+cross(k,v)*s+k*dot(k,v)*(1.-c); }
vec3 knee(vec3 c){ float m=max(c.r,max(c.g,c.b)); return m>.6 ? c*(.6+(m-.6)*.3)/m : c; }   // V0.1.28：只壓最亮的白（森林 L>80）
const vec3 WCOL=${glsl3(EL1.EL[3].main)};   // fx1：銀綠（照概念圖，不再是淡藍）
const vec3 WDEEP=${glsl3(EL1.EL[3].dk)}; // 亮背景上的遮擋色調
// 效能：uOc＝第二層（較細的）氣流紋的權重（1＝全品質，跟原本完全一樣；0＝整層不算，用它的平均值 c 代替 → 亮度一致、只是紋路較粗）
uniform float uOc;
float qmix(float c,float x){ return uOc>=1.?x:mix(c,x,uOc); }
`;
// ── 效能：品質係數。主程式每格把目前的品質寫在 globalThis.__fxq（1＝全品質，慢的時候往下降到約 0.4；沒設定＝1）──
//   每個像素要算的雜訊層數改成 uniform（uOc）控制：品質降低只改數值、不換著色器（不會重編）；所有材質共用同一個 OC，每格由 update 寫入
const fxq = () => { const q = globalThis.__fxq; return typeof q === 'number' && q > 0 ? Math.min(1, q) : 1; };
const OC = { value: 1 };
const ocNow = () => Math.min(1, Math.max(0, (fxq() - .45) / .35));   // 品質 0.8 以上兩層都算；0.45 以下只算第一層（中間漸變，不會突然跳一下）
// 前後半切：uHalf=+1 只畫比物件中心近的、-1 只畫遠的、0 全畫（沒有深度時靠 renderOrder 疊出前後）
const HALF_F = `uniform float uHalf; varying float vZ; varying float vZc;`;
const HALF_T = `if(uHalf*(vZ-vZc)<0.) discard;`;
const SURF_V = /* glsl */`
varying vec3 vP; varying vec3 vN; varying vec3 vV; varying float vZ; varying float vZc;
void main(){ vP=position; vec4 mv=modelViewMatrix*vec4(position,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*normal); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }`;

const PREMUL = { blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
  blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
function mat(vs, fs, uniforms, o = {}) {
  uniforms.uOc = OC;   // 效能：品質用的 uniform（所有材質共用同一個）
  const m = new THREE.ShaderMaterial(Object.assign({ vertexShader: vs, fragmentShader: fs, uniforms, transparent: true, depthWrite: false }, PREMUL, o));
  m.userData.fs0 = fs; return m;   // 記下原本的著色器：被主程式改過（enemyTone）的不回收
}
function mesh(geo, material, ro, parent) { const m = new THREE.Mesh(geo, material); m.renderOrder = ro; m.frustumCulled = false; if (parent) parent.add(m); return m; }
// 同一個網格做前後兩份（後半先畫、前半後畫）
function halves(parent, geo, mk, roBack, roFront) { return [mesh(geo, mk(-1), roBack, parent), mesh(geo, mk(1), roFront, parent)]; }
const U = (v) => ({ value: v });
function rng(seed) { let a = seed | 0; return () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const sstep = (a, b, x) => { const t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t); };

// ---------------------------------------------------------------- 氣流絲（參數化 3D 曲線，頂點著色器展開成朝鏡頭的細帶）
// curveGLSL 要定義：vec3 curve(float s, float id, float sd, out float w, out float a)  s∈[0,1]
// V0.1.28 classic：氣流絲改成「真的細管」：每個點一圈 TN 個頂點（圓形截面），側面、上面看都是立體的管子，不再是朝鏡頭的扁帶；
//   截面亮度用法線跟視線夾角算（＝圓管投影的離中心距離），正面看跟舊版一樣
let CUR_MOB = false;   // V0.1.28：目前正在建立的特效是不是手機版（手機：細管 3 邊、路徑段數減半、小立體用最簡形狀、數量減半）
const TN = 4;
function ribbonGeo(n, seg, seed = 1) {
  const TN = CUR_MOB ? 3 : 4; if (CUR_MOB) seg = Math.max(4, Math.ceil(seg / 2));
  const R = rng(seed), nv = n * (seg + 1) * TN;
  const pos = new Float32Array(nv * 3), ac = new Float32Array(nv * 4), idx = [];
  let k = 0;
  for (let c = 0; c < n; c++) {
    const sd = R() * 0.999 + 0.0005;
    for (let i = 0; i <= seg; i++) for (let q = 0; q < TN; q++) { ac.set([c, sd, i / seg, q / TN * 6.2832], k * 4); k++; }
    const b = c * (seg + 1) * TN;
    for (let i = 0; i < seg; i++) for (let q = 0; q < TN; q++) { const a0 = b + i * TN + q, a1 = b + i * TN + (q + 1) % TN; idx.push(a0, a0 + TN, a1, a1, a0 + TN, a1 + TN); }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('aC', new THREE.BufferAttribute(ac, 4)); g.setIndex(idx);
  return g;
}
const RIB_V = (curve) => /* glsl */`${NZ}
uniform float uT; uniform float uNear; uniform float uVH; attribute vec4 aC; varying vec4 vR; varying float vZ; varying float vZc; varying vec3 vNv; varying vec3 vVd;
${curve}
void main(){ float w,a,w2,a2; float s=aC.z;
  vec3 p=curve(s,aC.x,aC.y,w,a); vec3 p1=curve(max(s-.015,0.),aC.x,aC.y,w2,a2); vec3 p2=curve(min(s+.015,1.),aC.x,aC.y,w2,a2);
  vec4 v=modelViewMatrix*vec4(p,1.); vec3 tv=mat3(modelViewMatrix)*(p2-p1); float tl=length(tv); tv=tl>1e-7?tv/tl:vec3(0.,1.,0.); vec3 vd=isOrthographic?vec3(0.,0.,1.):normalize(-v.xyz);
  vec3 sd=cross(tv,vd); float l=length(sd); sd=l>1e-5?sd/l:normalize(cross(tv,vec3(.3,.8,.5))); vec3 s2=cross(sd,tv);
  float sc=length(modelViewMatrix[0].xyz); float px=2.*max(-v.z,.05)/(projectionMatrix[1][1]*uVH); float hw=max(w*sc,px*.9);
  vec3 nn=cos(aC.w)*sd+sin(aC.w)*s2;
  v.xyz+=nn*hw; vZ=v.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z; gl_Position=projectionMatrix*v;
  float nf=uNear>0.?smoothstep(uNear*.45,uNear,length(v.xyz)):1.; vR=vec4(s,0.,aC.y,a*nf); vNv=nn; vVd=vd; }`;
const RIB_F = /* glsl */`${NZ} ${HALF_F}
uniform float uT; uniform vec3 uCol; uniform float uBright; uniform float uOcc; uniform float uLen; uniform float uFlow; uniform float uBand; varying vec4 vR; varying vec3 vNv; varying vec3 vVd;
void main(){ ${HALF_T}
  if(vR.w<=0.) discard;   // 效能：這一段氣流絲是全透明的（輸出本來就是 0）→ 不算雜訊
  float nd=abs(dot(normalize(vNv),normalize(vVd))); float x=sqrt(max(1.-nd*nd,0.)); float core=pow(max(1.-x,0.),2.2); float hot=pow(max(1.-x,0.),7.);
  // fx1：uBand＝半透明扭曲氣流帶（像透鏡：邊緣亮、中間略暗透明，不是發光管）
  if(uBand>0.){ core=mix(core,pow(x,5.)*.75+core*.08,uBand); hot*=1.-uBand; }
  float br=.25+.75*smoothstep(.22,.72,vn(vec3(vR.x*uLen-uT*uFlow,vR.z*31.7,1.7)));
  float a=clamp(vR.w,0.,1.)*br;
  vec3 c=(uCol*core+vec3(1.)*hot*.9)*uBright*a; float o=(core*.6+(1.-x)*.25)*uOcc*a;
  float rim=smoothstep(.55,.9,x)*a*.35;   // V0.1.28：管子外緣淡淡的深色底（亮背景讀得出氣流；暗背景看不出差別）
  gl_FragColor=vec4(knee(c+WDEEP*.5*rim),min(o+rim,.95)); }`;
function ribbons(parent, { n, seg = 20, seed = 1, curve, uniforms = {}, col = [0.72, 0.87, 0.84], bright = 1, occ = 0.5, len = 6, flow = 3, split = false, ro = 2, roFront = 6, band = 0 }) {
  const g = ribbonGeo(n, seg, seed);
  const base = Object.assign({ uT: U(0), uCol: U(new THREE.Color(...col)), uBright: U(bright), uOcc: U(occ), uLen: U(len), uFlow: U(flow), uNear: U(0), uVH: VH, uBand: U(band) }, uniforms);
  const mk = (h) => mat(RIB_V(curve), RIB_F, Object.assign({}, base, { uHalf: U(h) }));
  const meshes = split ? halves(parent, g, mk, ro, roFront) : [mesh(g, mk(0), ro, parent)];
  return { u: base, meshes, geo: g };
}

// ---------------------------------------------------------------- 碎屑（實體小石塊，instanced；rockGLSL 定義 void rockP(float id, vec4 r, out vec3 pos, out float sz, out float a)）
const ICO = new THREE.IcosahedronGeometry(1, 0);
function rocks(parent, { n, seed = 7, glsl, uniforms = {}, ro = 5, split = false, roFront = 9 }) {
  const g = new THREE.InstancedBufferGeometry();
  g.setAttribute('position', ICO.getAttribute('position').clone()); g.setAttribute('normal', ICO.getAttribute('normal').clone());   // 效能：複製一份（不跟別組共用緩衝；這組被釋放時不會連別組的一起刪）
  const R = rng(seed), ar = new Float32Array(n * 4), id = new Float32Array(n);
  for (let i = 0; i < n; i++) { ar.set([R(), R(), R(), R()], i * 4); id[i] = i; }
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(ar, 4)); g.setAttribute('aId', new THREE.InstancedBufferAttribute(id, 1));
  g.instanceCount = CUR_MOB ? Math.ceil(n / 2) : n;
  const base = Object.assign({ uT: U(0) }, uniforms);
  const vs = /* glsl */`${NZ}
uniform float uT; attribute vec4 aR; attribute float aId; varying vec3 vN; varying float vA; varying float vZ; varying float vZc; varying float vTone;
${glsl}
void main(){ vec3 pos; float sz,a; rockP(aId,aR,pos,sz,a);
  vec3 ax=normalize(aR.xyz-.5+.001); float ang=uT*(2.+6.*aR.w)+aId*1.7;
  vec3 sh=vec3(1.,.55+.5*aR.y,.7+.4*aR.z);
  vec3 lp=rotAx(position*sh,ax,ang)*sz+pos; vec3 ln=rotAx(normal/sh,ax,ang);
  vec4 mv=modelViewMatrix*vec4(lp,1.); vN=normalize(normalMatrix*ln); vA=a; vTone=aR.y;
  vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z; gl_Position=projectionMatrix*mv; }`;
  const fs = /* glsl */`${HALF_F} varying vec3 vN; varying float vA; varying float vTone;
void main(){ ${HALF_T} if(vA<.01) discard; vec3 n=normalize(vN); float l=clamp(dot(n,normalize(vec3(-.35,.8,.5))),0.,1.);
  vec3 c=mix(vec3(.22,.2,.18),vec3(.34,.31,.27),vTone)*(.35+.85*l)+vec3(.62,.75,.72)*pow(1.-abs(n.z),3.)*.3;
  gl_FragColor=vec4(c*vA,vA); }`;
  const mk = (h) => mat(vs, fs, Object.assign({}, base, { uHalf: U(h) }), { depthWrite: true });
  const meshes = split ? halves(parent, g, mk, ro, roFront) : [mesh(g, mk(0), ro, parent)];
  return { u: base, meshes, geo: g };
}

// ---------------------------------------------------------------- 塵煙／光暈（朝鏡頭的小方片，instanced；glsl 定義 void puffP(float id, vec4 r, out vec3 pos, out float sz, out float a)）
const QUAD = new THREE.IcosahedronGeometry(0.5, 1), QUADM = new THREE.OctahedronGeometry(0.5, 0);   // 手機：8 面   /* 立體：每團塵煙是一顆球，不是平面方片 */
// fx1：葉片／草屑用平的四邊形（2 個三角形；全模組共用一份，不釋放）
const FLAT = new THREE.PlaneGeometry(1, 1);
// fx1 新增參數：align＝方片沿著畫面上的移動方向轉、vel＝沿移動方向拉長（動態模糊的速度感）、flip＝葉片翻面、flat＝用平的四邊形
function puffs(parent, { n, seed = 3, glsl, uniforms = {}, ro = 4, mode = 0, col = [0.62, 0.58, 0.52], em = 0.5, occ = 0.55, split = false, roFront = 8, align = 0, vel = 0, flip = 0, flat = false }) {
  const g = new THREE.InstancedBufferGeometry();
  const QG = flat ? FLAT : CUR_MOB ? QUADM : QUAD; g.index = QG.index ? QG.index.clone() : null; g.setAttribute('position', QG.getAttribute('position').clone());   // 效能：複製一份（理由同碎屑）
  const R = rng(seed), ar = new Float32Array(n * 4), id = new Float32Array(n);
  for (let i = 0; i < n; i++) { ar.set([R(), R(), R(), R()], i * 4); id[i] = i; }
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(ar, 4)); g.setAttribute('aId', new THREE.InstancedBufferAttribute(id, 1));
  g.instanceCount = CUR_MOB ? Math.ceil(n / 2) : n;
  const base = Object.assign({ uT: U(0), uCol: U(new THREE.Color(...col)), uEm: U(em), uOcc: U(occ), uNear: U(0), uAlign: U(align), uVel: U(vel), uFlip: U(flip) }, uniforms);
  // 位置函式裡的 uT 換成可改的 gT：主程式算「現在」跟「0.035 秒前」兩個位置 → 得到畫面上的移動方向（只有 uAlign>0 才多算一次）
  const vs = /* glsl */`${NZ}
uniform float uT; uniform float uNear; uniform float uAlign; uniform float uVel; uniform float uFlip; attribute vec4 aR; attribute float aId; varying vec2 vUv; varying float vA; varying float vSd; varying float vZ; varying float vZc; varying float vFl;
float gT;
#define uT gT
${glsl}
#undef uT
void main(){ gT=uT; vec3 pos; float sz,a; puffP(aId,aR,pos,sz,a);
  vec4 mv=modelViewMatrix*vec4(pos,1.); float sc=length(modelViewMatrix[0].xyz);
  float ang=aR.w*6.283+uT*(aR.z-.5)*.8; vec2 pp=position.xy; vFl=1.;
  if(uAlign>0.){ vec3 p0; float s0,a0; gT=uT-.035; puffP(aId,aR,p0,s0,a0); gT=uT;
    vec3 dv=mat3(modelViewMatrix)*(pos-p0); float sp=length(dv.xy);
    if(sp>1e-6){ ang=mix(ang,atan(dv.x,dv.y),uAlign); pp.y*=1.+min(uVel*sp/max(sz*sc,1e-4),10.); } }
  if(uFlip>0.){ float f=cos(uT*(5.+8.*aR.z)+aR.x*30.); pp.x*=mix(1.,max(abs(f),.12),uFlip); pp*=1.+.8*uFlip; vFl=f; }
  mv.xy+=r2(ang)*pp*sz*sc; vUv=position.xy*2.; vA=a*(uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)):1.); vSd=aR.x;
  vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z; vec4 m3=mv; m3.z+=position.z*sz*sc; gl_Position=projectionMatrix*m3; }`;
  const fs = mode === 5 ? /* glsl */`${HALF_F}
uniform vec3 uCol; uniform float uEm; uniform float uOcc; varying vec2 vUv; varying float vA; varying float vSd; varying float vFl;
void main(){ ${HALF_T} if(vA<.004) discard;   // 葉片：尖橢圓＋中肋＋正反面兩種色調＋迎光的銀綠邊
  float x=vUv.x, y=vUv.y; float hw=.44*pow(max(1.-y*y,0.),.7)*(1.+.2*y);
  float m=smoothstep(hw,hw-.1,abs(x)); m=max(m,smoothstep(.07,.02,abs(x))*step(y,-.8)*step(-1.,y));
  if(m<.02) discard;
  vec3 b=mix(vec3(.5,.4,.23),vec3(.4,.45,.23),smoothstep(.3,.7,vSd)); b=mix(b,vec3(.68,.55,.3),step(.82,vSd));
  b*=vFl>0.?1.:.62; b*=1.-.4*smoothstep(.05,0.,abs(x))*step(-.8,y); b*=.8+.35*(y*.5+.5);
  float ed=smoothstep(hw-.16,hw-.05,abs(x))*.45;
  vec3 c=(b*uCol+vec3(.72,.87,.84)*ed*.35)*uEm; gl_FragColor=vec4(c*m*vA,m*vA*uOcc); }`
  : mode === 6 ? /* glsl */`${HALF_F}
uniform vec3 uCol; uniform float uEm; uniform float uOcc; varying vec2 vUv; varying float vA; varying float vSd;
void main(){ ${HALF_T} if(vA<.004) discard;   // 草屑／細枝：細長尖片
  float w=.16*(1.-abs(vUv.y))+.03; float m=smoothstep(w,w*.35,abs(vUv.x))*smoothstep(1.,.7,abs(vUv.y));
  if(m<.02) discard;
  vec3 b=mix(vec3(.6,.55,.36),vec3(.36,.39,.2),vSd)*(.75+.4*(vUv.y*.5+.5));
  gl_FragColor=vec4(b*uCol*uEm*m*vA,m*vA*uOcc); }`
  : mode === 4 ? /* glsl */`${HALF_F}
uniform vec3 uCol; uniform float uEm; uniform float uOcc; varying vec2 vUv; varying float vA; varying float vSd;
void main(){ ${HALF_T} if(vA<.004) discard; float d=length(vUv); float m=exp(-d*d*3.5)*smoothstep(1.,.55,d);
  gl_FragColor=vec4(uCol*m*vA*uEm,m*vA*uOcc); }`
  : mode === 3 ? /* glsl */`${HALF_F}
uniform vec3 uCol; uniform float uEm; uniform float uOcc; varying vec2 vUv; varying float vA; varying float vSd;
void main(){ ${HALF_T} if(vA<.004) discard; vec2 q=vUv*vec2(1.,2.6); float d=length(q); float m=smoothstep(1.,.75,d);
  float vein=1.-.35*smoothstep(.12,0.,abs(vUv.x));
  vec3 c=mix(uCol,uCol*vec3(1.05,1.,.8),vSd)*(.75+.35*vUv.y)*vein; gl_FragColor=vec4(c*m*vA*uEm,m*vA*uOcc); }`
  : mode === 2 ? /* glsl */`${NZ} ${HALF_F}
uniform vec3 uCol; uniform float uEm; uniform float uOcc; varying vec2 vUv; varying float vA; varying float vSd;
void main(){ ${HALF_T} if(vA<.004) discard; float d=length(vUv); float m=smoothstep(1.,.35,d);
  gl_FragColor=vec4(knee(uCol*(.8+.4*vSd)*m*vA*uEm),m*vA*uOcc); }`
  : mode === 0 ? /* glsl */`${NZ} ${HALF_F}
uniform float uT; uniform vec3 uCol; uniform float uEm; uniform float uOcc; varying vec2 vUv; varying float vA; varying float vSd;
void main(){ ${HALF_T} if(vA<.004) discard; float d=length(vUv);
  float n=vn(vec3(vUv*2.3+vSd*13.,uT*.35+vSd*5.)); float n2=.5; if(uOc>0.) n2=qmix(.5,vn(vec3(vUv*5.5+vSd*7.,uT*.5)));   // 效能：品質降低時細的那層雜訊淡成平均值
  float m=smoothstep(1.,0.,d+(n-.5)*.45+(n2-.5)*.2); m*=m*(.75+.25*n2);
  vec3 c=uCol*(.85+.2*vUv.y+.1*n2); gl_FragColor=vec4(c*m*vA*uEm,m*vA*uOcc); }`
    : /* glsl */`${HALF_F}
uniform vec3 uCol; uniform float uEm; uniform float uOcc; varying vec2 vUv; varying float vA; varying float vSd;
void main(){ ${HALF_T} if(vA<.004) discard; float d=length(vUv); float m=exp(-d*d*5.)+.35*exp(-d*d*28.); m*=smoothstep(1.,.6,d);
  gl_FragColor=vec4((uCol+vec3(.3)*exp(-d*d*30.))*m*vA*uEm,m*vA*uOcc); }`;
  const mk = (h) => mat(vs, fs, Object.assign({}, base, { uHalf: U(h) }));
  const meshes = split ? halves(parent, g, mk, ro, roFront) : [mesh(g, mk(0), ro, parent)];
  return { u: base, meshes, geo: g };
}

// keepMat＝這組被重用過：材質不呼叫 dispose（重用過的材質身上掛著好幾種場景狀態的 program，一釋放會全部被刪、下次重編），只釋放幾何，材質直接放掉讓 GC 收
function disposeAll(obj, keepMat = false) { obj.traverse((o) => { if (o.material && !keepMat) o.material.dispose(); if (o.geometry && o.geometry !== ICO && o.geometry !== QUAD && o.geometry !== QUADM && o.geometry !== FLAT && o.geometry !== GND_GEO) o.geometry.dispose(); }); }
// fx1：常用的兩種碎屑（葉片翻飛、草屑沿移動方向拉長）
const leafs = (parent, o) => puffs(parent, Object.assign({ mode: 5, flat: true, align: 0.85, flip: 1, col: [1, 1, 1], em: 1.1, occ: 0.92, ro: 7 }, o));
const straws = (parent, o) => puffs(parent, Object.assign({ mode: 6, flat: true, align: 1, vel: 0.9, col: [1, 1, 1], em: 1.05, occ: 0.85, ro: 7 }, o));
// 畫面高度（像素）：細管最細寬度用；遊戲的 fx3dVH() 會呼叫 setViewportHeight（V0.1.28 補上這個匯出）
const VH = { value: 720 };
export function setViewportHeight(h) { VH.value = h; }
// 近鏡頭淡出（V0.1.28，從 V0.1.27 移植）：模組自己用「物件世界縮放」換算，離鏡頭 < 0.6 個區域單位的部分淡掉；有 opts.nearFade 取較大值
const NEAR_K = 0.6, _ws = new THREE.Vector3();
function autoNear(obj, opts) {
  obj.updateWorldMatrix(true, false); obj.getWorldScale(_ws);
  const n = Math.max(opts.nearFade || 0, NEAR_K * _ws.x); if (obj.userData._near === n) return; obj.userData._near = n;
  obj.traverse(o => { const ms = Array.isArray(o.material) ? o.material : o.material ? [o.material] : []; for (const m of ms) if (m.uniforms && m.uniforms.uNear) m.uniforms.uNear.value = n; });
}
function setT(list, t) { for (const x of list) x.u.uT.value = t; }
const _q = new THREE.Quaternion(), _v = new THREE.Vector3();
// 世界方向 → obj 的區域方向
function toLocal(obj, dirW, out) { obj.updateWorldMatrix(true, false); obj.getWorldQuaternion(_q).invert(); return out.copy(dirW).applyQuaternion(_q).normalize(); }
const _X = new THREE.Vector3(1, 0, 0), _Y = new THREE.Vector3(0, 1, 0), _Zp = new THREE.Vector3(0, 0, 1);

// ── 效能：整組特效的物件池 ──
//   風系的形狀、材質只跟「哪一招、是不是手機版」有關（沒有用到種子），所以整組（幾何＋材質＋網格）播完不丟掉，收進池子；
//   下次同一招直接拿出來，把每個物件的位置／旋轉／縮放／顯示／renderOrder 和每個 uniform 還原成剛建好時的值再用
//   → 施放那一格不用重新組著色器字串、建材質、建幾何、上傳頂點。每招最多留 FXPOOL_MAX 組，超過的照舊釋放。
//   每次施放回傳的 obj 是新的空群組（池子裡的那組掛在它下面）：主程式對 obj 做的事（位置、縮放、之後重複 remove／dispose）不會動到已經被下一次施放拿去用的那組
//   被主程式改過著色器的（怪物招式的 enemyTone 會改 fragmentShader）不回收，照舊釋放
const FXPOOL = new Map(), FXPOOL_MAX = 8;
function fxSnap(inner) {   // 記下剛建好時的狀態（VH、OC 是全模組共用的，不記）
  const objs = [], us = [], seen = new Set();
  inner.traverse((o) => {
    objs.push({ o, p: o.position.clone(), q: o.quaternion.clone(), s: o.scale.clone(), v: o.visible, r: o.renderOrder });
    const m = o.material; if (!m || !m.uniforms) return;
    for (const k in m.uniforms) { const h = m.uniforms[k]; if (!h || typeof h !== 'object' || h === VH || h === OC || seen.has(h)) continue; seen.add(h); const v = h.value;
      us.push({ h, v: Array.isArray(v) ? v.map((x) => x.clone()) : v && v.clone ? v.clone() : v, a: Array.isArray(v) }); }
  });
  return { objs, us };
}
function fxRestore(sn) {
  for (const e of sn.objs) { const o = e.o; o.position.copy(e.p); o.quaternion.copy(e.q); o.scale.copy(e.s); o.visible = e.v; o.renderOrder = e.r; }   // renderOrder：主程式的 fx3dOrder 會整組加一個基數，要還原
  for (const e of sn.us) { if (e.a) { for (let i = 0; i < e.v.length; i++) e.h.value[i].copy(e.v[i]); } else if (e.v && e.v.copy) e.h.value.copy(e.v); else e.h.value = e.v; }
}
function fxFree(it) {
  it.inner.removeFromParent();
  let ok = true; it.inner.traverse((o) => { const m = o.material; if (m && (m.userData.enT || m.fragmentShader !== m.userData.fs0)) ok = false; });
  let a = FXPOOL.get(it.key); if (!a) FXPOOL.set(it.key, a = []);
  if (ok && a.length < FXPOOL_MAX) a.push(it); else disposeAll(it.inner, !!it.reused);   // 池子滿了／被改過著色器：照舊釋放（重用過的那組只釋放幾何）
}
// build(mob) 回傳 { inner, init(obj, opts, h), update(t, dt, state), end()? }：init 把跟這次施放有關的東西（縮放、方向、時間長度…）設好
function fxMake(kind, opts, build) {
  const mob = !!opts.mobile, key = kind + (mob ? 'M' : 'D'), a = FXPOOL.get(key);
  let it = a && a.length ? a.pop() : null;
  if (it) { fxRestore(it.snap); it.reused = true; } else { CUR_MOB = mob; it = build(mob); it.key = key; it.snap = fxSnap(it.inner); }
  const obj = new THREE.Group(); obj.add(it.inner);
  let dead = false;
  const h = {
    obj,
    update(t, dt, state) { if (dead) return false; OC.value = ocNow(); return it.update(t, dt, state); },
    dispose() { if (dead) return; dead = true; if (it.end) it.end(); fxFree(it); },   // 主程式可能呼叫兩次：第二次不做事
  };
  it.init(obj, opts, h);
  return h;
}

// ================================================================ 1. 元素物件：壓縮風球
// 分析式多層氣流殼（光線與球殼求交，前後各一次）＋軸向傾斜的半透明風環＋往外甩的氣流絲＋繞球的小碎屑＋飛行螺旋尾流
const ORB_V = /* glsl */`
varying vec3 vP; varying vec3 vCam; varying vec3 vFwd;
void main(){ vP=position; mat4 im=inverse(modelMatrix); vCam=(im*vec4(cameraPosition,1.)).xyz;
  vec3 fw=-vec3(viewMatrix[0][2],viewMatrix[1][2],viewMatrix[2][2]); vFwd=(im*vec4(fw,0.)).xyz;
  gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
const ORB_F = (shells) => /* glsl */`${NZ}
uniform float uT; uniform float uHeat; uniform float uGlow; uniform float uFade; uniform mat3 uM[3]; uniform vec3 uRad;
varying vec3 vP; varying vec3 vCam; varying vec3 vFwd;
vec2 sph(vec3 ro,vec3 rd,float R){ float b=dot(ro,rd); float c=dot(ro,ro)-R*R; float h=b*b-c; if(h<0.) return vec2(-1.); h=sqrt(h); return vec2(-b-h,-b+h); }
// 一層殼上的螺旋氣流紋：在殼自己的自轉座標裡，沿緯線拉長、略為斜切成螺旋，兩個八度＋斷續
vec2 streak(vec3 b,float sd,float k){
  vec3 g=vec3(b.x*.75,(b.y+.3*b.x+.1*b.z)*k,b.z*.75)+sd;
  float r=rid(vn(g)); float e=pow(r,18.); float o=pow(r,4.);
  // 效能：品質降低時第二層（細紋）淡成它的平均值（uOc＝1 跟原本完全一樣；0 時整層不算）
  //   代替值＝這一層的平均值（亮度一致）
  float e1=.0948,o1=.3051;
  if(uOc>0.){ g=g*vec3(1.6,2.2,1.6)+vec3(3.1,1.7,5.3); r=rid(vn(g)); e+=.55*qmix(e1,pow(r,20.)); o+=.35*qmix(o1,pow(r,5.)); } else { e+=.55*e1; o+=.35*o1; }
  float br=smoothstep(.2,.7,vn(b*vec3(1.4,2.6,1.4)+sd+20.+vec3(0.,0.,uT*.25)));
  return vec2(e,o)*(.08+.92*br); }
void layer(inout vec4 acc,vec3 p,vec3 rd,float R,mat3 M,float sd,float k,float wt){
  vec3 n=p/R; vec3 b=M*n; vec2 s=streak(b,sd,k);
  float lim=min(1./max(abs(dot(n,rd)),.2),3.2)*.42;          // 視線斜穿殼面越亮（像體積）
  float pole=.06+.94*smoothstep(.2,.8,length(b.xz));        // 軸心不要出現靶心
  vec3 col=mix(WCOL,vec3(1.),clamp(s.x*.9,0.,1.));
  vec3 c=col*s.x*lim*wt*pole*1.8+vec3(.6,.78,.76)*.045*lim*wt;
  float a=clamp((s.y*.33+.07)*lim*wt*pole,0.,.85);
  acc.rgb+=(1.-acc.a)*c; acc.a+=(1.-acc.a)*a; }
void main(){
  vec3 rd=isOrthographic?normalize(vFwd):normalize(vP-vCam); vec3 ro=isOrthographic?vP-rd*4.:vCam;
  vec4 acc=vec4(0.);
  vec2 hA=sph(ro,rd,uRad.x), hB=sph(ro,rd,uRad.y), hC=sph(ro,rd,uRad.z);
  float tc=max(dot(-ro,rd),0.); float d=length(ro+rd*tc);
  if(hA.x>0.) layer(acc,ro+rd*hA.x,rd,uRad.x,uM[0],0.,10.,1.);
  ${shells > 2 ? 'if(hB.x>0.) layer(acc,ro+rd*hB.x,rd,uRad.y,uM[1],7.3,12.,.9);' : ''}
  if(hC.x>0.) layer(acc,ro+rd*hC.x,rd,uRad.z,uM[2],13.1,14.,.85);
  // 中心亮核（脈動）
  float pul=1.+.12*sin(uT*7.)+.08*sin(uT*11.3);
  float core=(exp(-d*d/.003)*.9+exp(-d*d/.018)*.35+exp(-d*d/.07)*.1)*pul*uGlow*(1.+.6*uHeat);
  acc.rgb+=(1.-acc.a*.55)*${glsl3(EL1.EL[3].sub)}*core*.7; acc.a+=(1.-acc.a)*min(core*.25,.4);
  if(hC.y>0.) layer(acc,ro+rd*hC.y,rd,uRad.z,uM[2],13.1,14.,.5);
  ${shells > 2 ? 'if(hB.y>0.) layer(acc,ro+rd*hB.y,rd,uRad.y,uM[1],7.3,12.,.5);' : ''}
  if(hA.y>0.) layer(acc,ro+rd*hA.y,rd,uRad.x,uM[0],0.,10.,.5);
  // 外圍薄薄的淡藍光暈
  float hl=exp(-max(d-uRad.x,0.)*16.)*smoothstep(uRad.x*.8,uRad.x,d)*smoothstep(.6,.48,d)*.2;
  acc.rgb+=(1.-acc.a)*WCOL*hl; acc.a+=(1.-acc.a)*hl*.25;
  gl_FragColor=acc*uFade; }`;
const RING_F = /* glsl */`${NZ} ${HALF_F}
uniform float uT; uniform float uW; uniform vec2 uR; uniform float uA; uniform float uSd;
varying vec3 vP; varying vec3 vN; varying vec3 vV;
void main(){ ${HALF_T}
  float r=length(vP.xy); float a=atan(vP.y,vP.x)-uT*uW; float u=(r-uR.x)/(uR.y-uR.x);
  vec3 g=vec3(cos(a)*1.1,sin(a)*1.1,u*7.+uSd); float rr=rid(vn(g)); float e=pow(rr,14.); float o=pow(rr,4.);
  float e1=.1164,o1=.3561;
  if(uOc>0.){ g=g*vec3(1.7,1.7,2.3)+5.2; rr=rid(vn(g)); e+=.6*qmix(e1,pow(rr,16.)); o+=.35*qmix(o1,pow(rr,4.)); } else { e+=.6*e1; o+=.35*o1; }   // 效能：第二層細紋跟著品質淡出
  float br=smoothstep(.2,.75,vn(vec3(cos(a)*1.4,sin(a)*1.4,u*2.+uSd+9.)));
  float env=smoothstep(0.,.25,u)*smoothstep(1.,.55,u)*(1.2-.5*u);
  float sweep=.45+.55*pow(.5+.5*sin(a*2.+1.3),2.);
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.25),3.)*.5;
  float k=env*sweep*(.1+.9*br)*edge*uA;
  vec3 c=mix(WCOL,vec3(1.),clamp(e,0.,1.))*e*k*1.6+WCOL*.05*k;
  gl_FragColor=vec4(knee(c),clamp((o*.3+.05)*k,0.,.7)); }`;

export function createOrb(opts = {}) { return fxMake('orb', opts, buildOrb); }
function buildOrb(mob) {
  const inner = new THREE.Group(); let obj = inner, opts = {};   // obj＝這次施放的外層群組（init 時換掉）
  const body = new THREE.Group(); inner.add(body);           // 呼吸縮放
  const shells = mob ? 2 : 3;
  const uM = [new THREE.Matrix3(), new THREE.Matrix3(), new THREE.Matrix3()];
  const ou = { uT: U(0), uHeat: U(0), uGlow: U(1), uFade: U(1), uM: U(uM), uRad: U(new THREE.Vector3(0.27, 0.22, 0.17)) };   // 球殼縮小（使用者：不要明顯的球體）
  const sphereGeo = new THREE.SphereGeometry(0.62, mob ? 16 : 20, mob ? 12 : 14);
  const orbMat = mat(ORB_V, ORB_F(shells), ou, { side: THREE.BackSide });
  mesh(sphereGeo, orbMat, 5, body);
  // 風環：兩片傾斜的環，前半在球前面畫、後半在球後面畫
  const tilt = new THREE.Group(); tilt.rotation.set(1.18, 0.25, 0.32); body.add(tilt);
  const ringGeo = new THREE.TorusGeometry(0.65, 0.15, mob ? 6 : 8, mob ? 40 : 56); ringGeo.scale(1, 1, 0.6);   // V0.1.28：平面風環 → 有厚度的立體環（torus）
  const rings = [];
  for (const [w, sd, rx, a] of [[9, 0, 0, 1], [12.5, 4.7, 0.16, 0.7]]) {
    const ru = { uT: U(0), uW: U(w), uR: U(new THREE.Vector2(0.5, 0.8)), uA: U(a), uSd: U(sd) };
    const g = new THREE.Group(); g.rotation.x = rx; g.rotation.y = -rx * 0.6; tilt.add(g);
    halves(g, ringGeo, (h) => mat(SURF_V, RING_F, Object.assign({}, ru, { uHalf: U(h) })), 2, 8);
    rings.push(ru);
  }
  // 往外甩的細氣流絲（跟著風環平面，略有上下散開）
  const fil = ribbons(tilt, { n: mob ? 18 : 32, seg: mob ? 12 : 14, seed: 11, split: true, ro: 3, roFront: 9, bright: 1.2, occ: 0.45, len: 5, flow: 4,
    uniforms: { uSpin: U(5) },
    curve: /* glsl */`uniform float uSpin;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float sp=.45+.35*h1(sd*3.1); float ph=fract(uT*sp+sd*7.);           // 每條絲自己的生命週期
  float th=sd*6.283+uT*uSpin*(.8+.4*h1(sd*5.))+s*(1.6+ph*1.2);
  float r=.2+s*(.35+.55*ph)*(.6+.8*h1(sd*9.));
  float y=(h1(sd*13.)-.5)*1.1*(.25+s)+sin(s*5.+sd*20.+uT*3.)*.07;
  w=(.006+.008*h1(sd*17.))*(1.-.6*s); a=sin(3.1416*s)*sin(3.1416*ph)*1.2;
  return vec3(cos(th)*r,sin(th)*r,y); }` });
  // fx1：繞球的半透明扭曲氣流帶（寬、邊緣亮中間透明，像空氣被壓縮的折射）
  const band = ribbons(tilt, { n: mob ? 3 : 6, seg: mob ? 12 : 16, seed: 12, split: true, ro: 3, roFront: 9, bright: 0.9, occ: 0.22, len: 3, flow: 3, band: 1,
    curve: /* glsl */`vec3 curve(float s,float id,float sd,out float w,out float a){
  float th=sd*6.283+uT*(4.+2.*h1(sd*5.))+s*(2.2+1.2*h1(sd*3.)); float r=.36+.22*h1(sd*9.)+.08*s;
  float y=(h1(sd*13.)-.5)*.5+sin(s*4.+sd*11.)*.05;
  w=(.04+.035*h1(sd*7.))*sin(3.1416*s); a=sin(3.1416*s)*.9; return vec3(cos(th)*r,sin(th)*r,y); }` });
  // 繞球的小碎屑
  const rk = rocks(tilt, { n: mob ? 5 : 9, seed: 5, split: true, ro: 1, roFront: 10,
    glsl: /* glsl */`void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*(3.+2.*r.y); float rad=.55+.32*r.z; pos=vec3(cos(th)*rad,sin(th)*rad,(r.w-.5)*.35);
  sz=.008+.014*r.y*r.y; a=1.; }` });
  // 飛行尾流（往 -dir 的螺旋氣流）
  const trail = ribbons(inner, { n: mob ? 5 : 9, seg: mob ? 14 : 18, seed: 21, split: true, ro: 2, roFront: 9, bright: 1.4, occ: 0.6, len: 8, flow: 10,
    uniforms: { uBack: U(new THREE.Vector3(-1, 0, 0)), uFly: U(0) },
    curve: /* glsl */`uniform vec3 uBack; uniform float uFly;
vec3 curve(float s,float id,float sd,out float w,out float a){
  vec3 ax=normalize(uBack); vec3 u=normalize(cross(ax,abs(ax.y)<.9?vec3(0.,1.,0.):vec3(1.,0.,0.))); vec3 v=cross(ax,u);
  float L=2.4*(.6+.4*h1(sd*3.)); float ph=sd*6.283+s*(5.+3.*h1(sd*7.))-uT*13.;
  float rad=(.3+.28*s)*(.6+.4*h1(sd*9.));
  vec3 p=ax*(s*L+.15)+(u*cos(ph)+v*sin(ph))*rad;
  w=(.016*(1.-s*.75)+.003); a=uFly*smoothstep(0.,.06,s)*pow(1.-s,1.1)*1.6; return p; }` });
  // ---- 環境特效：被捲進來繞球轉的細沙與碎葉片、一條條被吸進球裡的細氣流絲、下方被吹起的淡塵圈
  const EU = { uEnv: U(1) };
  const sand = puffs(inner, { n: mob ? 30 : 70, seed: 13, ro: 1, mode: 2, col: SAND, em: 0.95, occ: 0.7, split: true, roFront: 10, uniforms: EU, align: 1, vel: 1.2,
    glsl: /* glsl */`uniform float uEnv;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.18+.12*r.w)+r.x); float rad=mix(1.15,.5,ph); float th=r.y*6.283+uT*(1.2+.9/rad);
  float y=(r.z-.5)*.55*rad+sin(th*2.+r.x*9.)*.05; pos=vec3(cos(th)*rad,y,sin(th)*rad);
  sz=.007+.01*r.w; a=uEnv*smoothstep(0.,.25,ph)*smoothstep(1.,.85,ph); }` });
  const leaves = leafs(inner, { n: mob ? 8 : 16, seed: 17, ro: 1, split: true, roFront: 10, uniforms: EU,
    glsl: /* glsl */`uniform float uEnv;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.1+.06*r.w)+r.x); float rad=mix(1.05,.55,ph); float th=r.y*6.283+uT*(1.+.7/rad);
  pos=vec3(cos(th)*rad,(r.z-.5)*.6*rad,sin(th)*rad); sz=.045+.035*r.w; a=uEnv*smoothstep(0.,.2,ph)*smoothstep(1.,.8,ph); }` });
  const suck = ribbons(inner, { n: mob ? 6 : 12, seg: mob ? 12 : 16, seed: 15, split: true, ro: 2, roFront: 9, bright: 0.85, occ: 0.35, len: 6, flow: -7, uniforms: EU,
    curve: /* glsl */`uniform float uEnv;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float ph=fract(uT*(.3+.2*h1(sd*3.))+sd*5.); float r0=mix(1.1,.7,ph); float r=mix(r0,.44,s*s);
  vec3 k=normalize(vec3(h1(sd*9.)-.5,1.2,h1(sd*13.)-.5)+vec3(0.,0.,0.)); k=normalize(mix(k,normalize(vec3(h1(sd*15.),h1(sd*19.),h1(sd*23.))-.5),.75));
  vec3 d0=normalize(cross(k,vec3(.31,.83,.47))); float th=sd*6.283+uT*.9+s*(.7+.5*h1(sd*7.));
  w=(.004+.003*h1(sd*11.))*(.4+.6*(1.-s)); a=uEnv*smoothstep(0.,.3,s)*smoothstep(1.,.8,s)*sin(3.1416*ph)*.8;
  return rotAx(d0,k,th)*r; }` });
  const ground = puffs(inner, { n: mob ? 16 : 30, seed: 19, ro: 0, mode: 4, col: SAND, em: 0.35, occ: 0.16, uniforms: EU,
    glsl: /* glsl */`uniform float uEnv;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*(1.5+.8*r.y); float rad=.36+.2*r.z; pos=vec3(cos(th)*rad,-.56+.05*r.w,sin(th)*rad);
  sz=.14+.1*r.w; a=uEnv*.3; }` });
  const all = [fil, band, rk, trail, sand, leaves, suck, ground, ...rings.map((u) => ({ u }))];
  const axes = [new THREE.Euler(0.35, 0, 0.2), new THREE.Euler(-0.5, 0.8, 0.4), new THREE.Euler(0.9, -0.4, -0.3)];
  const spins = [2.6, -3.4, 4.6];
  const m4 = new THREE.Matrix4(), m4b = new THREE.Matrix4(), dl = new THREE.Vector3();
  let fly = 0;
  const envM = [...sand.meshes, ...leaves.meshes, ...suck.meshes, ...ground.meshes];
  return {
    inner,
    init(o, op) { obj = o; opts = op; obj.scale.setScalar(op.scale ?? 1); fly = 0; },
    update(t, dt, state = {}) {
      const heat = state.heat ?? 0;
      ou.uT.value = t; ou.uHeat.value = heat; setT(all, t);
      for (let i = 0; i < 3; i++) {   // 每層殼：固定傾斜軸＋自轉
        m4.makeRotationFromEuler(axes[i]); m4b.makeRotationY(t * spins[i] * (1 + 0.5 * heat)); m4.multiply(m4b);
        uM[i].setFromMatrix4(m4).transpose();
      }
      tilt.rotation.z = 0.32 + t * 0.4;
      body.scale.setScalar(1 + 0.025 * Math.sin(t * 2.3) + 0.015 * Math.sin(t * 5.1));
      fly += ((state.flying ? 1 : 0) - fly) * Math.min(1, dt * 8);
      trail.u.uFly.value = fly; EU.uEnv.value = (opts.env ?? 1) * (1 - fly);   // 飛行時環境特效淡出（拖尾接手）
      // 效能：看不到的層不畫（拿在手上時尾流全透明、飛行到底時環境特效全透明 → 省 draw call 與頂點運算；畫面一樣）
      const trOn = fly > 5e-4; trail.meshes[0].visible = trOn; trail.meshes[1].visible = trOn;
      const enOn = EU.uEnv.value > 5e-4; for (let i = 0; i < envM.length; i++) envM[i].visible = enOn;
      if (state.dir) trail.u.uBack.value.copy(toLocal(obj, state.dir, dl)).negate();
      return true;
    },
  };
}

// ---------------------------------------------------------------- 新月刃（3D 楔形：刃緣在 z=0，往內兩片張開；u 沿弧、v 從刃緣 0 到內緣 1）
function crescentGeo(R, A, W, depth, nu = 40, nv = 6, taper = 0.75) {
  const pos = [], uv = [], idx = [];
  for (const sh of [-1, 1]) {
    const b = pos.length / 3;
    for (let j = 0; j <= nv; j++) for (let i = 0; i <= nu; i++) {
      const u = i / nu, v = j / nv, th = (u - 0.5) * 2 * A, w = W * Math.pow(Math.sin(Math.PI * u), taper), rr = R - v * w;
      pos.push(Math.cos(th) * rr - R, Math.sin(th) * rr, sh * v * w * depth); uv.push(u, v);
    }
    for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) { const a = b + j * (nu + 1) + i, c = a + nu + 1; idx.push(a, c, a + 1, a + 1, c, c + 1); }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals(); return g;
}
const CRES_V = /* glsl */`varying vec2 vUv; varying vec3 vN; varying vec3 vV; varying float vZ; varying float vZc;
void main(){ vUv=uv; vec4 mv=modelViewMatrix*vec4(position,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*normal); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }`;
const CRES_F = /* glsl */`${NZ} ${HALF_F}
uniform float uT; uniform float uA; uniform float uFlow; uniform float uSd; uniform float uRev; uniform float uHot;
varying vec2 vUv; varying vec3 vN; varying vec3 vV;
void main(){ ${HALF_T}
  float u=vUv.x, v=vUv.y;
  float vis=smoothstep(uRev,uRev-.08,u);                         // 由一端往另一端劃出來
  float head=exp(-pow((u-uRev+.04)*14.,2.))*step(.001,uRev)*step(uRev,1.02);
  float rim=exp(-v*10.)*1.1+exp(-v*3.)*.3;
  float tip=smoothstep(0.,.14,u)*smoothstep(1.,.86,u); float inner=smoothstep(1.,.45,v);
  float k=tip*vis*uA; if(k<=0.) discard;   // 效能：這一點全透明（兩端、還沒劃到的部分）→ 不算雜訊（結果一樣）
  vec3 g=vec3(u*3.-uT*uFlow,v*9.+uSd,uSd); float rr=rid(vn(g)); float e=pow(rr,10.); float o=pow(rr,3.);
  float e1=.1506,o1=.4267;
  if(uOc>0.){ g=vec3(u*6.5-uT*uFlow*1.6,v*17.+uSd,uSd+4.); rr=rid(vn(g)); e+=.6*qmix(e1,pow(rr,12.)); o+=.3*qmix(o1,pow(rr,3.)); } else { e+=.6*e1; o+=.3*o1; }   // 效能：第二層細紋跟著品質淡出
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.3),2.5)*.55;
  vec3 c=(vec3(.92,1.,.97)*rim*(1.05+uHot)+mix(WCOL,vec3(1.),.5)*e*inner*.9*edge+WCOL*.08*inner+vec3(1.)*head*1.5)*k;
  float al=(rim*.55+o*inner*.3+.1*inner)*k;
  gl_FragColor=vec4(knee(c),clamp(al,0.,.9)); }`;
function crescent(parent, geo, { a = 1, flow = 3, sd = 0, rev = 2, hot = 0, ro = 4 } = {}) {
  const u = { uT: U(0), uA: U(a), uFlow: U(flow), uSd: U(sd), uRev: U(rev), uHot: U(hot), uHalf: U(0) };
  const m = mesh(geo, mat(CRES_V, CRES_F, u, { side: THREE.DoubleSide }), ro, parent); return { u, m };
}

// ================================================================ 2. 射擊：新月風刃
export function createBolt(opts = {}) { return fxMake('bolt', opts, buildBolt); }
function buildBolt(mob) {
  const inner = new THREE.Group(); let obj = inner;
  const rig = new THREE.Group(); inner.add(rig);                  // +x＝飛行方向
  const roll = new THREE.Group(); rig.add(roll);                // 繞飛行軸旋轉
  const geo = crescentGeo(0.5, 1.05, 0.2, 1.4, mob ? 24 : 32, mob ? 3 : 4, 1.3);   // V0.1.28：刃加厚（楔形厚度 0.3 → 1.4），側面看是有厚度的彎刃
  const blades = [crescent(roll, geo, { a: 1, flow: 4, sd: 0, ro: 6 })];
  for (const [x, s, a, sd] of [[-0.17, 0.88, 0.4, 0.8], [-0.36, 0.74, 0.2, -0.7]]) {   // 後面兩片殘影
    const g = new THREE.Group(); g.position.x = x; g.scale.setScalar(s); g.rotation.x = sd * 0.15; roll.add(g); g.userData.sd = sd;
    blades.push(crescent(g, geo, { a, flow: 4, sd: sd + 4, ro: 5 }));
  }
  // 從刃上往後拖的氣流絲（有些扭成螺旋、有些是筆直的速度線）
  const tr = ribbons(roll, { n: mob ? 12 : 26, seg: mob ? 16 : 24, seed: 31, ro: 3, bright: 1.1, occ: 0.5, len: 7, flow: 9,
    curve: /* glsl */`vec3 curve(float s,float id,float sd,out float w,out float a){
  float u=.1+.8*h1(sd*3.7); u=mix(u,step(.5,u),.35); float th=(u-.5)*2.1; vec3 p0=vec3(cos(th)*.47-.5,sin(th)*.47,0.);
  float st=step(.8,h1(sd*5.3));                                     // 少數筆直速度線
  float L=(1.+.9*h1(sd*7.))*(1.+st*.6);
  float wav=sin(s*(3.+2.5*h1(sd*9.))-uT*8.+sd*20.)*s*(1.-st);
  vec3 p=p0+vec3(-s*L,-p0.y*s*.7+wav*.16,cos(s*3.5-uT*8.+sd*13.)*s*.14*(1.-st));
  w=(.008*(1.-s*.7)+.0015)*(1.-st*.5); a=smoothstep(0.,.05,s)*pow(1.-s,1.3)*(1.-st*.4)*1.3; return p; }` });
  // fx1：被捲起往後甩的葉片與草屑
  const deb = leafs(rig, { n: mob ? 5 : 10, seed: 37, ro: 4,
    glsl: /* glsl */`void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.9+.5*r.w)+r.x); pos=vec3(-.25-ph*1.9,(r.y-.5)*.8*(.4+ph),(r.z-.5)*.7*(.4+ph)); sz=.04+.03*r.w; a=sin(ph*3.14)*1.2; }` });
  const sh = straws(rig, { n: mob ? 8 : 16, seed: 38, ro: 4,
    glsl: /* glsl */`void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(1.4+.6*r.w)+r.x); pos=vec3(-.2-ph*2.2,(r.y-.5)*.6*(.3+ph),(r.z-.5)*.5*(.3+ph)); sz=.025+.02*r.w; a=sin(ph*3.14); }` });
  const rk = rocks(rig, { n: mob ? 4 : 8, seed: 33, ro: 2,
    glsl: /* glsl */`void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*1.3+r.x); pos=vec3(-.3-ph*1.6,(r.y-.5)*.7,(r.z-.5)*.5); sz=.006+.01*r.w; a=sin(ph*3.14); }` });
  const all = [tr, deb, sh, rk, ...blades];
  const dir = new THREE.Vector3(1, 0, 0), ux = new THREE.Vector3(1, 0, 0);
  return {
    inner,
    init(o, opts) { obj = o; obj.scale.setScalar(opts.scale ?? 1); dir.set(1, 0, 0); if (opts.dir) toLocal(obj, opts.dir, dir); rig.quaternion.setFromUnitVectors(ux, dir); },
    update(t, dt, state = {}) {
      setT(all, t);
      if (state.dir) { toLocal(obj, state.dir, dir); rig.quaternion.setFromUnitVectors(ux, dir); }
      roll.rotation.x = t * 5;
      const k = sstep(0, 0.06, t); blades[0].u.uA.value = k; blades[1].u.uA.value = 0.45 * k; blades[2].u.uA.value = 0.22 * k;
      return true;
    },
  };
}

// 用 dir 把群組的 +z 轉到指定方向（平面類特效：X 斬、漩渦盤）
function faceTo(g, n) { if (n) g.quaternion.setFromUnitVectors(_Zp, _v.copy(n).normalize()); }
const SAND = [0.78, 0.75, 0.67];   // fx1：灰褐塵土（概念圖的塵是灰的，不是亮米色）

// ================================================================ 3. 命中爆炸（約 0.5 秒）：X 斬＋沿著斬痕捲的螺旋氣流＋往外甩的氣流＋細沙
export function createExplosion(opts = {}) { return fxMake('boom', opts, buildExplosion); }
function buildExplosion(mob) {
  const inner = new THREE.Group(); let obj = inner, opts = {}, D = 0.5;
  const pl = new THREE.Group(); inner.add(pl);
  // V0.1.28：拿掉兩片交叉的巨型新月斬痕（使用者不喜歡的「X 鐮刀」）與沿 X 四臂的彈簧氣流；
  //   改成一團往下壓、往外旋開的立體螺旋氣流（細管），舊版的淡藍柔光顏色不變
  const sl = [];
  const coil = ribbons(inner, { n: mob ? 7 : 12, seg: mob ? 26 : 40, seed: 41, ro: 5, bright: 1.15, occ: 0.55, len: 9, flow: 6,
    uniforms: { uP: U(0) },
    curve: /* glsl */`uniform float uP;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float E=1.-pow(1.-uP,2.4); float th=sd*6.283+s*(8.+3.*h1(sd*5.))-uT*12.;
  float r=mix(.05,.42,s)*(.55+.55*E)*(.8+.4*h1(sd*7.)); float y=mix(.42,-.3,s)-.15*E+.08;
  w=.011*(1.-s*.4)+.003; a=smoothstep(0.,.1,s)*smoothstep(1.,.7,s)*smoothstep(0.,.06,uP)*(1.-smoothstep(.45,1.,uP))*1.3; return vec3(cos(th)*r,y,sin(th)*r); }` });
  const out = ribbons(inner, { n: mob ? 12 : 24, seg: mob ? 14 : 20, seed: 43, ro: 4, bright: 1, occ: 0.45, len: 6, flow: 5,
    uniforms: { uP: U(0) },
    curve: /* glsl */`uniform float uP;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float z=h1(sd*3.)*2.-1.; float ph0=h1(sd*5.)*6.283; vec3 d=vec3(sqrt(1.-z*z)*cos(ph0),sqrt(1.-z*z)*sin(ph0),z);
  vec3 t1=normalize(cross(d,vec3(.3,.8,.5))); float E=(1.-pow(1.-uP,2.5))*1.3;
  float r=E*(.3+.7*s); float th=(1.-s)*1.1*(.6+.8*h1(sd*7.));
  vec3 p=(d*cos(th)+t1*sin(th))*r;
  w=(.007*(1.-s)+.0015); a=smoothstep(0.,.3,s)*smoothstep(1.,.75,s)*(1.-smoothstep(.35,1.,uP)); return p; }` });
  const dust = puffs(inner, { n: mob ? 10 : 18, seed: 45, ro: 3, col: SAND, em: 0.45, occ: 0.4, uniforms: { uP: U(0) },
    glsl: /* glsl */`uniform float uP;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float z=r.y*2.-1.; float ph=r.x*6.283; vec3 d=vec3(sqrt(1.-z*z)*cos(ph),sqrt(1.-z*z)*sin(ph),z*.6);
  float E=1.-pow(1.-uP,2.); pos=d*(.15+.8*E*(.4+.6*r.z))+vec3(0.,-.15*uP*uP,0.);
  sz=(.22+.25*r.w)*(.5+.9*E); a=smoothstep(0.,.1,uP)*(1.-smoothstep(.4,1.,uP))*.8; }` });
  const grains = straws(inner, { n: mob ? 30 : 70, seed: 48, ro: 6, uniforms: { uP: U(0) },
    glsl: /* glsl */`uniform float uP;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float z=r.y*2.-1.; float ph=r.x*6.283; vec3 d=vec3(sqrt(1.-z*z)*cos(ph),sqrt(1.-z*z)*sin(ph),z*.7);
  float E=1.-pow(1.-uP,1.8); pos=d*(.1+1.2*E*(.3+.7*r.z))+vec3(0.,-.4*uP*uP,0.); sz=.03+.03*r.w; a=smoothstep(0.,.06,uP)*(1.-smoothstep(.6,1.,uP)); }` });
  const lv = leafs(inner, { n: mob ? 6 : 14, seed: 49, ro: 6, uniforms: { uP: U(0) },
    glsl: /* glsl */`uniform float uP;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float z=r.y*1.6-.6; float ph=r.x*6.283; vec3 d=vec3(sqrt(1.-z*z)*cos(ph),z,sqrt(1.-z*z)*sin(ph));
  float E=1.-pow(1.-uP,2.2); pos=d*(.12+1.*E*(.4+.6*r.z))+vec3(0.,-.25*uP*uP,0.); sz=.05+.04*r.w; a=smoothstep(0.,.05,uP)*(1.-smoothstep(.7,1.,uP)); }` });
  const flash = puffs(inner, { n: 1, seed: 46, ro: 8, mode: 1, col: [0.86, 0.95, 0.92], em: 1.6, occ: 0.15, uniforms: { uP: U(0) },
    glsl: /* glsl */`uniform float uP;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){ pos=vec3(0.); sz=.4+.8*uP; a=exp(-uP*16.); }` });   // 白閃 ≤ 0.1 秒
  const rk = rocks(inner, { n: mob ? 8 : 16, seed: 47, ro: 6, uniforms: { uP: U(0) },
    glsl: /* glsl */`uniform float uP;
void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float z=r.y*2.-1.; float ph=r.x*6.283; vec3 d=vec3(sqrt(1.-z*z)*cos(ph),sqrt(1.-z*z)*sin(ph),z);
  float tt=uP*.5; pos=d*tt*(2.+2.5*r.z)+vec3(0.,-2.5*tt*tt,0.); sz=.008+.016*r.w*r.w; a=1.-smoothstep(.75,1.,uP); }` });
  const all = [coil, out, dust, grains, lv, flash, rk, ...sl], pu = [coil, out, dust, grains, lv, flash, rk];
  return {
    inner,
    init(o, op) { obj = o; opts = op; D = op.duration ?? 0.5; obj.scale.setScalar(op.scale ?? 1); faceTo(pl, op.normal || (op.dir ? _v.copy(op.dir).negate() : null)); },
    update(t) {
      const p = clamp01(t / D); autoNear(obj, opts);
      setT(all, t); for (let i = 0; i < pu.length; i++) pu[i].u.uP.value = p;
      flash.meshes[0].visible = p < 0.47;   // 效能：白閃 a＝exp(-16p)，p≥0.47 時已經小於 1/255 的一半 → 不畫
      return t < D;
    },
  };
}

// ---------------------------------------------------------------- 颶風環（環面網格，頂點著色器依半徑展開；氣流紋繞環旋轉、繞管子翻捲）
const TORUS_V = /* glsl */`
uniform float uT; uniform float uR; uniform float ur; uniform float uH; uniform float uLift;
varying vec3 vN; varying vec3 vV; varying float vPhi; varying float vPsi; varying float vZ; varying float vZc;
void main(){ float ph=uv.x*6.2832; float ps=uv.y*6.2832+3.1416;
  float wob=1.+.07*sin(ph*3.+uT*4.)+.05*sin(ph*7.-uT*6.);
  float rx=ur*wob, ry=ur*uH*wob; vec3 c=vec3(cos(ph),0.,sin(ph));
  vec3 p=c*(uR+rx*cos(ps))+vec3(0.,ry*sin(ps)+ry*uLift,0.);
  vec3 n=normalize(c*cos(ps)/rx+vec3(0.,sin(ps)/ry,0.));
  vec4 mv=modelViewMatrix*vec4(p,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*n); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); vPhi=ph; vPsi=ps; gl_Position=projectionMatrix*mv; }`;
const TORUS_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uW; uniform float uRoll; uniform float uSd; uniform float uDust;
varying vec3 vN; varying vec3 vV; varying float vPhi; varying float vPsi;
void main(){
  if(uA<=0.) discard;   // 效能：整圈全透明時不算雜訊（結果一樣）
  float a=vPhi-uT*uW; float ps=vPsi+uT*uRoll;
  vec3 g=vec3(cos(a)*1.1,sin(a)*1.1,sin(ps)*3.6+cos(ps)*1.3)+uSd; float rr=rid(vn(g)); float e=pow(rr,15.); float o=pow(rr,4.);
  float e1=.1101,o1=.3561;
  if(uOc>0.){ g=vec3(cos(a)*2.3,sin(a)*2.3,sin(ps)*7.5+cos(ps)*2.6)+uSd+7.; rr=rid(vn(g)); e+=.6*qmix(e1,pow(rr,17.)); o+=.35*qmix(o1,pow(rr,4.)); } else { e+=.6*e1; o+=.35*o1; }   // 效能：第二層細紋跟著品質淡出
  float br=smoothstep(.2,.7,vn(vec3(cos(a)*1.1,sin(a)*1.1,sin(ps)*.8+uSd+20.)));
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.22),3.)*.4;
  float bot=smoothstep(.2,-.9,sin(vPsi));                         // 環的下緣帶一點沙色
  float k=uA*(.1+.9*br)*edge;
  vec3 col=mix(mix(WCOL,vec3(1.),clamp(e,0.,1.)),vec3(.92,.86,.74),bot*uDust*.6);
  vec3 c=col*e*k*.75+mix(WCOL,vec3(.9,.85,.74),bot*uDust)*.04*k;
  gl_FragColor=vec4(knee(c),clamp((o*.18+.04+bot*uDust*.1)*k,0.,.6)); }`;
function hurricane(parent, { mob, ro = 3, roF = 9, sd = 0, w = 3, roll = 4, dust = 1, nRib = 34, surf = true }) {
  const u = { uT: U(0), uR: U(1), ur: U(0.3), uH: U(1.3), uLift: U(0.85), uA: U(1), uW: U(w), uRoll: U(roll), uSd: U(sd), uDust: U(dust) };
  if (surf) {
    const geo = new THREE.TorusGeometry(1, 1, mob ? 6 : 8, mob ? 28 : 40);
    mesh(geo, mat(TORUS_V, TORUS_F, u, { side: THREE.BackSide }), ro, parent);
    mesh(geo, mat(TORUS_V, TORUS_F, u, { side: THREE.FrontSide }), roF, parent);
  }
  // 環面上一條條繞環、慢慢翻捲的清楚氣流線（主要的「風」感）
  const rb = ribbons(parent, { n: mob ? Math.ceil(nRib * 0.45) : nRib, seg: mob ? 12 : 16, seed: 91 + sd, split: false, ro: ro + 1, roFront: roF + 1, bright: 1.25, occ: 0.5, len: 5, flow: 6,
    uniforms: { uR: u.uR, ur: u.ur, uH: u.uH, uLift: u.uLift, uA: u.uA, uW: u.uW, uRoll: u.uRoll },
    curve: /* glsl */`uniform float uR; uniform float ur; uniform float uH; uniform float uLift; uniform float uA; uniform float uW; uniform float uRoll;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float ph=sd*6.283+uT*uW*(.8+.4*h1(sd*3.))+s*(1.2+1.3*h1(sd*5.));
  float ps=h1(sd*7.)*6.283+s*(.6+.8*h1(sd*11.))+uT*uRoll*.25;
  float k=1.+.18*(h1(sd*13.)-.3); float rx=ur*k, ry=ur*uH*k; vec3 c=vec3(cos(ph),0.,sin(ph));
  w=(.006+.012*h1(sd*17.))*(.5+uR*.35)*(1.-abs(s-.5)); a=sin(3.1416*s)*uA*(.6+.6*h1(sd*19.))*1.3;
  return c*(uR+rx*cos(ps))+vec3(0.,ry*sin(ps)+ry*uLift,0.); }` });
  return { u };
}
function upTo(g, n) { if (n) g.quaternion.setFromUnitVectors(_Y, _v.copy(n).normalize()); }

// ---------------------------------------------------------------- 地面痕跡（2026-12-10 追加）：被風吹開的塵土圈＋被壓倒的草／落葉放射紋（uSw>0 變螺旋掃痕）
//   貼地平面（離地 0.015、polygonOffset），一個 draw call；全模組共用同一份幾何與同一支著色器（只差 uniform）→ 整個模組只多 1 個 program
//   rgb＝亮的（塵、草葉反光）、a＝遮擋（掃出來的暗溝、被吹乾淨露出的濕土）；手機 uMob＝1：少一層細紋、不算落葉（同一支著色器）
const GND_GEO = new THREE.PlaneGeometry(2, 2).rotateX(-Math.PI / 2);
const GND_V = /* glsl */`varying vec2 vP; void main(){ vP=position.xz; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
const GND_F = /* glsl */`${NZ}
uniform float uA; uniform float uF; uniform float uSw; uniform float uSd; uniform float uMob; varying vec2 vP;
void main(){
  float r=length(vP); if(r>1.||uA<=0.) discard;
  float an=atan(vP.y,vP.x); vec2 cs=vec2(cos(an),sin(an));
  float n0=vn(vec3(cs*1.7,uSd)), n1=vn(vec3(vP*5.,uSd+3.));
  float F=max(uF,.02)*(.8+.2*n0);                                  // 吹開的前緣（不規則）
  float ins=smoothstep(F+.05,F-.08,r), q=r/F;
  float ph=an+uSw*log(max(r,.06));                                   // uSw＝0 放射、>0 螺旋
  vec2 pc=vec2(cos(ph),sin(ph));
  float s=rid(vn(vec3(pc*13.,r*1.4+uSd+n1*.5)));
  float line=pow(s,10.), groove=pow(s,3.);
  if(uMob<.5){ float s2=rid(vn(vec3(pc*31.,r*2.6+uSd+11.))); line+=.6*pow(s2,14.); groove=max(groove,.6*pow(s2,4.)); }
  float rad=smoothstep(.12,.5,q)*ins*(.55+.45*n1);                   // 中心掃得最乾淨，紋路從外圈開始、深淺不一
  float berm=exp(-pow((q-.92)/(.12+.07*n0),2.))*(.5+.5*n1)*smoothstep(1.,.86,r);   // 前緣堆起的塵土圈
  float clean=smoothstep(.8,.1,q)*ins;                               // 被吹乾淨的內圈：露出較暗的土
  float leaf=0.;
  if(uMob<.5){ float lv=vn(vec3(vP*24.,uSd+7.)); leaf=smoothstep(.83,.88,lv)*smoothstep(.45,.85,q)*smoothstep(1.15,.95,q); }
  float aD=berm*.55, aG=groove*rad*.26, aL=line*rad*.45, aC=clean*.16, aF=leaf*.38;
  vec3 c=vec3(.6,.56,.48)*aD*.8+vec3(.6,.64,.54)*aL*.5+vec3(.2,.15,.07)*aF;
  float a=min(aD+aG+aL*.25+aC+aF,.8);
  gl_FragColor=vec4(c*uA,a*uA); }`;
function ground(parent, { sw = 0, sd = 0, mob = false, ro = 0 } = {}) {
  const u = { uA: U(0), uF: U(0.1), uSw: U(sw), uSd: U(sd), uMob: U(mob ? 1 : 0) };
  const m = mesh(GND_GEO, mat(GND_V, GND_F, u, { polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }), ro, parent);
  m.position.y = 0.015; m.visible = false;
  return { u, m, set(R, a, f) { m.scale.set(R, 1, R); u.uA.value = a; u.uF.value = f; m.visible = a > 0.003; } };
}

// ================================================================ 4. 大範圍爆發（約 1 秒）：往外擴的颶風衝擊環＋捲起的細沙與碎屑
export function createNova(opts = {}) { return fxMake('nova', opts, buildNova); }
function buildNova(mob) {
  const inner = new THREE.Group(); let obj = inner, opts = {}, D = 1;
  const g = new THREE.Group(); inner.add(g);
  const ring = hurricane(g, { mob, ro: 3, roF: 9, sd: 0, w: 2.6, roll: 5 });
  const ring2 = hurricane(g, { mob, ro: 2, roF: 8, sd: 9, w: 3.6, roll: 7, dust: 0, nRib: 14, surf: false });
  const PU = { uP: U(0), uRR: U(0.3) };
  const sw = ribbons(g, { n: mob ? 14 : 30, seg: mob ? 12 : 18, seed: 51, ro: 4, bright: 1.05, occ: 0.5, len: 6, flow: 6, uniforms: PU,
    curve: /* glsl */`uniform float uP; uniform float uRR;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float th=sd*6.283+uT*(2.2+1.2*h1(sd*3.))+s*(.9+.8*h1(sd*5.));
  float r=uRR*(.92+.26*h1(sd*7.))+(s-.5)*.08; float y=.05+uRR*.55*(.15+1.1*h1(sd*9.))+sin(s*6.+sd*9.)*.04;
  w=.006*(1.-abs(s-.5))+.0015; a=sin(3.1416*s)*(1.-smoothstep(.55,1.,uP))*smoothstep(0.,.08,uP)*1.3; return vec3(cos(th)*r,y,sin(th)*r); }` });
  const dust = puffs(g, { n: mob ? 20 : 46, seed: 53, ro: 5, col: SAND, em: 0.5, occ: 0.4, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*1.4; float rad=uRR*(.85+.32*r.z); pos=vec3(cos(th)*rad,.06+.3*r.y*r.y*(.4+uP),sin(th)*rad);
  sz=(.3+.35*r.w)*(.6+.8*uP); a=smoothstep(0.,.12,uP)*(1.-smoothstep(.5,1.,uP))*.75; }` });
  const grains = puffs(g, { n: mob ? 36 : 80, seed: 54, ro: 6, mode: 2, col: SAND, em: 0.95, occ: 0.75, uniforms: PU, align: 1, vel: 1.2,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*(2.+2.*r.y); float rad=uRR*(.8+.5*r.z); pos=vec3(cos(th)*rad,(.05+1.2*r.y*r.y)*(.3+uP)*.9,sin(th)*rad);
  sz=.018+.022*r.w; a=smoothstep(0.,.08,uP)*(1.-smoothstep(.65,1.,uP)); }` });
  const lv = leafs(g, { n: mob ? 8 : 18, seed: 57, ro: 6, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*(2.4+1.2*r.y); float rad=uRR*(.8+.45*r.z); pos=vec3(cos(th)*rad,.08+.5*r.y*(.3+uP)+.1*sin(uT*4.+r.w*9.),sin(th)*rad);
  sz=.05+.04*r.w; a=smoothstep(0.,.08,uP)*(1.-smoothstep(.7,1.,uP)); }` });
  const sh = straws(g, { n: mob ? 12 : 26, seed: 58, ro: 6, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*(2.8+1.4*r.y); float rad=uRR*(.85+.35*r.z); pos=vec3(cos(th)*rad,.05+.35*r.y*(.3+uP),sin(th)*rad);
  sz=.035+.025*r.w; a=smoothstep(0.,.08,uP)*(1.-smoothstep(.65,1.,uP)); }` });
  const rk = rocks(g, { n: mob ? 7 : 13, seed: 55, ro: 7, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*1.8; float tt=uP; float rad=uRR*(.85+.35*r.z);
  pos=vec3(cos(th)*rad,max(0.,(1.5+1.5*r.y)*tt-3.*tt*tt)+.05,sin(th)*rad); sz=.018+.03*r.w*r.w; a=1.-smoothstep(.8,1.,uP); }` });
  const flash = puffs(g, { n: 1, seed: 56, ro: 10, mode: 1, col: [0.86, 0.95, 0.92], em: 1.5, occ: 0.12, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){ pos=vec3(0.,.3,0.); sz=.8+2.*uP; a=exp(-uP*8.); }` });
  const gd = ground(g, { sd: 2.3, mob });   // 地面：吹開的塵土圈＋放射壓痕
  const all = [ring, ring2, sw, dust, grains, lv, sh, rk, flash];
  return {
    inner,
    init(o, op) { obj = o; opts = op; D = op.duration ?? 1; obj.scale.setScalar(op.scale ?? 1); upTo(g, op.normal); },
    update(t) {
      const p = clamp01(t / D), e = 1 - Math.pow(1 - p, 3); autoNear(obj, opts);
      setT(all, t); PU.uP.value = p;
      const R = 0.25 + 2.2 * e; PU.uRR.value = R;
      const fade = sstep(0, 0.06, p) * (1 - sstep(0.5, 1, p));
      ring.u.uR.value = R; ring.u.ur.value = 0.14 + 0.24 * e; ring.u.uA.value = fade; ring.u.uH.value = 1.9;
      ring2.u.uR.value = R * 0.8; ring2.u.ur.value = 0.08 + 0.14 * e; ring2.u.uA.value = fade * 0.7; ring2.u.uH.value = 1.5;
      gd.set(2.5, sstep(0, 0.08, p) * (1 - sstep(0.72, 1, p)), R / 2.5);
      return t < D;
    },
  };
}

// ================================================================ 5. 元素柱（2 秒，高約 3）：龍捲柱
const FUN = /* glsl */`
uniform float uHt; uniform float uRw;
float funR(float h){ return uRw*(.14+.82*pow(h,1.3)); }
vec2 funO(float h){ return vec2(sin(h*3.1-uT*2.1),cos(h*2.6-uT*1.7))*.16*h; }`;
const FUN_V = /* glsl */`${NZ}
uniform float uT; uniform float uK; ${FUN}
varying vec3 vN; varying vec3 vV; varying float vH; varying float vPh; varying float vZ; varying float vZc;
void main(){ float h=position.y+.5; float ph=atan(position.z,position.x);
  float r=funR(h)*uK*(1.+.07*sin(ph*3.+h*9.-uT*6.)); vec2 o=funO(h);
  vec3 p=vec3(cos(ph)*r+o.x,h*uHt,sin(ph)*r+o.y);
  vec3 n=normalize(vec3(cos(ph),-.35,sin(ph)));
  vec4 mv=modelViewMatrix*vec4(p,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*n); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); vH=h; vPh=ph; gl_Position=projectionMatrix*mv; }`;
const FUN_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uW; uniform float uSd; uniform float uDust; uniform float uHt;
varying vec3 vN; varying vec3 vV; varying float vH; varying float vPh;
void main(){ float h=vH;
  float env=smoothstep(0.,.07,h)*smoothstep(1.,.78,h); if(uA*env<=0.) discard;   // 效能：全透明的地方（柱頂、柱底邊緣）不算雜訊（結果一樣）
  float a=vPh-uT*uW*(1.25-.45*h)+h*2.2;
  vec3 g=vec3(cos(a)*4.5,sin(a)*4.5,h*uHt*.55-uT*1.2+uSd); float rr=rid(vn(g)); float e=pow(rr,18.); float o=pow(rr,4.);
  float e1=.085,o1=o*.4;   // 亮紋用平均值、遮擋用第一層自己的一部分（亮背景上的對比不變）
  if(uOc>0.){ g=vec3(cos(a)*9.,sin(a)*9.,h*uHt*1.1-uT*2.+uSd+5.); rr=rid(vn(g)); e+=.5*qmix(e1,pow(rr,20.)); o+=.3*qmix(o1,pow(rr,4.)); } else { e+=.5*e1; o+=.3*o1; }   // 效能：第二層細紋跟著品質淡出
  float br=smoothstep(.2,.72,vn(vec3(cos(a)*.9,sin(a)*.9,h*uHt*1.4-uT+uSd+20.)));
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.2),3.)*.4;
  float sand=uDust*smoothstep(.45,0.,h);
  float k=uA*env*(.1+.9*br)*edge;
  vec3 col=mix(mix(WCOL,vec3(1.),clamp(e,0.,1.)),vec3(.93,.87,.75),sand*.7);
  vec3 c=col*min(e*k*1.7,.9)+mix(WCOL,vec3(.9,.85,.74),sand)*.035*k;   // V0.1.28：白紋亮度封頂
  gl_FragColor=vec4(knee(c),clamp((o*.3+.035+sand*.1)*k,0.,.8)); }`;
export function createPillar(opts = {}) { return fxMake('pillar', opts, buildPillar); }
function buildPillar(mob) {
  const inner = new THREE.Group(); let obj = inner, opts = {}, D = 2, H = 3;
  const FU = { uT: U(0), uHt: U(0.01), uRw: U(1) };
  const geo = new THREE.CylinderGeometry(1, 1, 1, mob ? 20 : 28, mob ? 8 : 11, true);
  const layers = [];
  for (const [k, w, sd, dust, a, ro] of [[1, 3.2, 0, 1, 1, 2], [0.62, 4.6, 6.1, 0.4, 0.8, 1]]) {
    const u = Object.assign({ uK: U(k), uA: U(a), uW: U(w), uSd: U(sd), uDust: U(dust) }, FU); u.a0 = a;
    mesh(geo, mat(FUN_V, FUN_F, u, { side: THREE.BackSide }), ro, inner);
    mesh(geo, mat(FUN_V, FUN_F, u, { side: THREE.FrontSide }), ro + 7, inner);
    layers.push(u);
  }
  const PU = Object.assign({ uP: U(0), uA: U(1) }, FU);
  const hel = ribbons(inner, { n: mob ? 10 : 22, seg: mob ? 16 : 24, seed: 61, split: false, ro: 4, roFront: 10, bright: 1.1, occ: 0.5, len: 7, flow: 5, uniforms: PU,
    curve: /* glsl */`uniform float uP; uniform float uA; ${FUN}
vec3 curve(float s,float id,float sd,out float w,out float a){
  float h0=h1(sd*3.)*.45; float h=h0+s*(.45+.15*h1(sd*5.)); float th=sd*6.283+h*5.-uT*(5.5+2.*h1(sd*7.));
  float r=funR(h)*(1.1+.2*h1(sd*9.)); vec2 o=funO(h);
  w=.007*(1.-abs(s-.5))+.002; a=sin(3.1416*s)*uA*1.2; return vec3(cos(th)*r+o.x,h*uHt,sin(th)*r+o.y); }` });
  const dust = puffs(inner, { n: mob ? 16 : 34, seed: 63, ro: 5, col: SAND, em: 0.5, occ: 0.32, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*(1.6+r.y); float rad=.3+.8*r.z; pos=vec3(cos(th)*rad,.1+.3*r.y*r.y,sin(th)*rad);
  sz=.42+.4*r.w; a=uA*smoothstep(0.,.15,uP)*.45; }` });
  const grains = puffs(inner, { n: mob ? 40 : 100, seed: 64, ro: 6, mode: 2, col: SAND, em: 0.95, occ: 0.75, uniforms: PU, align: 1, vel: 1.,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${FUN}
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float h=fract(r.x+uT*(.25+.2*r.w)); float th=r.y*6.283+uT*(4.+2.*r.z)+h*6.; float rad=funR(h)*(1.05+.35*r.z)+.05; vec2 o=funO(h);
  pos=vec3(cos(th)*rad+o.x,h*uHt,sin(th)*rad+o.y); sz=.016+.02*r.w; a=uA*smoothstep(0.,.1,h)*smoothstep(1.,.75,h); }` });
  // fx1：被龍捲甩出去的葉片（貼著柱子往上旋、越高越往外）
  const lv = leafs(inner, { n: mob ? 10 : 24, seed: 66, ro: 6, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${FUN}
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float h=fract(r.x+uT*(.2+.18*r.w)); float th=r.y*6.283+uT*(3.2+1.5*r.z)+h*5.; float rad=funR(h)*(1.1+.5*r.z)+.1+h*h*.6*r.w; vec2 o=funO(h);
  pos=vec3(cos(th)*rad+o.x,h*uHt,sin(th)*rad+o.y); sz=.05+.035*r.w; a=uA*smoothstep(0.,.08,h)*smoothstep(1.,.8,h); }` });
  // fx1：繞柱的寬扭曲氣流帶
  const band = ribbons(inner, { n: mob ? 3 : 5, seg: mob ? 16 : 24, seed: 67, ro: 4, bright: 0.9, occ: 0.2, len: 4, flow: 5, band: 1, uniforms: PU,
    curve: /* glsl */`uniform float uP; uniform float uA; ${FUN}
vec3 curve(float s,float id,float sd,out float w,out float a){
  float h=h1(sd*3.)*.5+s*.4; float th=sd*6.283+h*4.-uT*(4.5+1.5*h1(sd*7.)); float r=funR(h)*1.02; vec2 o=funO(h);
  w=(.05+.04*h1(sd*5.))*sin(3.1416*s)*(.6+h); a=sin(3.1416*s)*uA*.9; return vec3(cos(th)*r+o.x,h*uHt,sin(th)*r+o.y); }` });
  const rk = rocks(inner, { n: mob ? 6 : 12, seed: 65, ro: 7, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${FUN}
void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float h=fract(r.x+uT*(.18+.15*r.w)); float th=r.y*6.283+uT*(3.+2.*r.z)+h*6.; float rad=funR(h)*(1.1+.3*r.z)+.08; vec2 o=funO(h);
  pos=vec3(cos(th)*rad+o.x,h*uHt,sin(th)*rad+o.y); sz=(.02+.035*r.w*r.w); a=uA*smoothstep(0.,.08,h)*smoothstep(1.,.85,h); }` });
  const gd = ground(inner, { sw: 1.4, sd: 4.1, mob });   // 地面：龍捲柱底下的螺旋掃痕＋塵土圈
  const all = [hel, band, lv, dust, grains, rk, ...layers.map((u) => ({ u }))];
  return {
    inner,
    init(o, op) { obj = o; opts = op; D = op.duration ?? 2; H = op.height ?? 3; obj.scale.setScalar(op.scale ?? 1); },
    update(t) {
      const p = clamp01(t / D); setT(all, t); PU.uP.value = p; autoNear(obj, opts);
      FU.uHt.value = H * Math.max(0.02, sstep(0, 0.35 / D, p) * (0.85 + 0.15 * sstep(0, 1, p)));
      const out = 1 - sstep(0.8, 1, p); FU.uRw.value = 1 + 0.35 * sstep(0.75, 1, p);
      for (const u of layers) u.uA.value = u.a0 * out * sstep(0, 0.05, p);
      PU.uA.value = out;
      gd.set(1.35 * FU.uRw.value, sstep(0, 0.12, p) * (1 - sstep(0.75, 1, p)), 0.3 + 0.7 * sstep(0, 0.4, p));
      return t < D;
    },
  };
}

// ================================================================ 6. 漩渦（2.8 秒）：真空漩渦，周圍空氣與碎屑一圈圈往中心吸、越來越亮，最後塌縮爆開
const DISK_V = /* glsl */`uniform float uT; uniform float uDep; uniform float uNear; varying vec2 vQ; varying float vZ; varying float vZc; varying float vNf;
void main(){ vec3 p=position; float r=length(p.xy); p.z=-uDep*exp(-r*1.8); vQ=position.xy;
  vec4 mv=modelViewMatrix*vec4(p,1.); vZ=mv.z; vNf=uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)):1.; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z; gl_Position=projectionMatrix*mv; }`;
const DISK_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uI; uniform float uSd; uniform float uRmax; varying vec2 vQ; varying float vNf;
float strands(float r,float an,float K,float A,float B,float sd,out float wide){
  float ph=an+K*log(max(r,.04))+uT*(1.3+1.5/(r+.3))+.3*vn(vec3(vQ*1.6+sd,uT*.3));
  float rr=rid(vn(vec3(cos(ph)*A,sin(ph)*A,r*B+sd))); wide=pow(rr,3.5); return pow(rr,10.); }
void main(){ float r=length(vQ)/uRmax*1.7; float an=atan(vQ.y,vQ.x);
  float K=2.1, w, E=0., Oc=0.;
  float env=smoothstep(1.7,1.,r)*smoothstep(.1,.42,r);
  float hole=smoothstep(.45,.05,r);                                      // 中心真空：暗
  if(env<=0.){ gl_FragColor=vec4(vec3(0.),clamp(hole*.55*uA*vNf,0.,.8)); return; }   // 效能：盤面最外緣、正中心沒有氣流絲（只有中心的暗）→ 不算雜訊（結果一樣）
  E+=strands(r,an,K,5.,1.,uSd,w); Oc+=w*.55;
  E+=.9*strands(r,an,K*1.04,9.,1.6,uSd+7.,w); Oc+=w*.4;
  // 效能：品質降低時最細的第三組氣流絲淡成它的平均值（uOc＝1 跟原本完全一樣；0 時整組不算）
  //   代替值＝這一組的平均值
  float E3=.1763,O3=.3883;
  if(uOc>0.){ float s3=strands(r,an,K*.96,16.,2.3,uSd+13.,w); E+=.7*qmix(E3,s3); Oc+=qmix(O3,w)*.25; } else { E+=.7*E3; Oc+=O3*.25; }
  float arm=.5+.5*cos(2.*(an+K*log(max(r,.04))+uT*1.6)); arm=mix(.4,1.,arm);
  float k=uA*env*arm*(.8+uI*.9)*vNf;
  float ek=min(E*k,1.05);   // V0.1.28：白絲亮度封頂（舊版森林 L>80 約 39%），顏色、柔光不變
  vec3 c=mix(WCOL,vec3(1.),clamp(E*.45,0.,1.))*ek*.9+WCOL*.05*k+WDEEP*Oc*.12*k;
  float o=clamp(Oc*.36*k+.06*k+hole*.55*uA*vNf,0.,.8);
  gl_FragColor=vec4(knee(c),o); }`;
export function createVortex(opts = {}) { return fxMake('vortex', opts, buildVortex); }
function buildVortex(mob) {
  const inner = new THREE.Group(); let obj = inner, opts = {}, D = 2.8, TC = D - 0.5;   // TC：塌縮時間
  const pl = new THREE.Group(); inner.add(pl);
  const sw = new THREE.Group(); pl.add(sw);                          // 會塌縮的部分
  const dGeo = new THREE.RingGeometry(0.04, 1.75, mob ? 40 : 56, mob ? 5 : 6);
  const disks = [];
  for (const [z, sd, a, dep, ro] of [[0, 0, 1, 0.9, 3], [0.15, 5.3, 0.6, 0.6, 4]]) {
    const u = { uT: U(0), uA: U(a), uI: U(0), uSd: U(sd), uRmax: U(1.75), uDep: U(dep), uNear: U(0) }; u.a0 = a;
    const m = mesh(dGeo, mat(DISK_V, DISK_F, u, { side: THREE.DoubleSide }), ro, sw); m.position.z = z; disks.push(u);
  }
  const PU = { uP: U(0), uA: U(1) };
  const SPIRAL = /* glsl */`vec3 spi(float r,float th,float zz){ return vec3(cos(th)*r,sin(th)*r,-.9*exp(-r*1.8)+zz*r*.3); }`;
  const inflow = ribbons(sw, { n: mob ? 16 : 34, seg: mob ? 16 : 22, seed: 71, ro: 5, bright: 1.15, occ: 0.5, len: 8, flow: -6, uniforms: PU,
    curve: /* glsl */`uniform float uP; uniform float uA; ${SPIRAL}
vec3 curve(float s,float id,float sd,out float w,out float a){
  float ph=fract(uT*(.35+.2*h1(sd*3.))+sd);                        // 一圈圈被吸進去
  float r0=1.9-1.5*ph; float r=r0*(1.-s*.55); float th=sd*6.283+uT*1.5+log(1./max(r,.1))*2.6+s*.3;
  w=(.007*r0+.0015)*(1.-s*.3); a=sin(3.1416*s)*sin(3.1416*ph)*uA*1.3; return spi(r,th,h1(sd*7.)*2.-1.); }` });
  const grains = puffs(sw, { n: mob ? 40 : 90, seed: 73, ro: 6, mode: 2, col: SAND, em: 0.95, occ: 0.75, uniforms: PU, align: 1, vel: 1.,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${SPIRAL}
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.25+.2*r.w)+r.x); float rad=1.9*pow(1.-ph,.8)+.06; float th=r.y*6.283+uT*1.2+log(1./rad)*2.6;
  pos=spi(rad,th,r.z*2.-1.); sz=(.012+.018*r.w)*(.5+.5*rad); a=uA*smoothstep(0.,.15,ph)*smoothstep(1.,.85,ph); }` });
  const lv = leafs(sw, { n: mob ? 10 : 24, seed: 76, ro: 6, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${SPIRAL}
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.22+.16*r.w)+r.x); float rad=2.*pow(1.-ph,.8)+.08; float th=r.y*6.283+uT*1.1+log(1./rad)*2.6;
  pos=spi(rad,th,r.z*2.-1.)+vec3(0.,0.,.12*r.w); sz=(.05+.04*r.w)*min(1.,rad*1.2); a=uA*smoothstep(0.,.12,ph)*smoothstep(1.,.85,ph); }` });
  const sh = straws(sw, { n: mob ? 12 : 26, seed: 78, ro: 6, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${SPIRAL}
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.3+.2*r.w)+r.x); float rad=1.9*pow(1.-ph,.8)+.08; float th=r.y*6.283+uT*1.3+log(1./rad)*2.6;
  pos=spi(rad,th,r.z*2.-1.); sz=(.035+.025*r.w)*min(1.,rad*1.3); a=uA*smoothstep(0.,.12,ph)*smoothstep(1.,.85,ph); }` });
  const rk = rocks(sw, { n: mob ? 8 : 18, seed: 75, ro: 7, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${SPIRAL}
void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.2+.15*r.w)+r.x); float rad=1.95*pow(1.-ph,.7)+.05; float th=r.y*6.283+uT*1.+log(1./rad)*2.6;
  pos=spi(rad,th,r.z*2.-1.); sz=(.015+.03*r.w*r.w)*min(1.,rad*1.5); a=uA*smoothstep(0.,.1,ph)*smoothstep(1.,.9,ph); }` });
  const core = puffs(pl, { n: 1, seed: 77, ro: 9, mode: 1, col: [0.84, 0.94, 0.92], em: 1.4, occ: 0.15, uniforms: { uS: U(0.2), uG: U(0) },
    glsl: /* glsl */`uniform float uS; uniform float uG;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){ pos=vec3(0.,0.,-.6); sz=uS; a=uG; }` });
  const gd = ground(inner, { sw: 1.8, sd: 6.7, mob }); let gR = 1.8;   // 地面：被吸進去的螺旋掃痕（不跟著盤面轉，永遠平躺在地上）
  const all = [inflow, grains, lv, sh, rk, core, ...disks.map((u) => ({ u }))];
  let boom = null;
  return {
    inner,
    init(o, op) { obj = o; opts = op; D = op.duration ?? 2.8; TC = D - 0.5; boom = null; obj.scale.setScalar(op.scale ?? 1); faceTo(pl, op.normal || (op.dir ? _v.copy(op.dir).negate() : null));
      // 盤面平躺（法線朝上）：痕跡就在盤面底下；盤面直立（遊戲裡面向鏡頭、森林會把底部抬到地面）：痕跡放在盤面最下緣（不低於原本的包圍盒，抬高量不變）
      const n = op.normal || op.dir, flat = !n || Math.abs(n.y) > 0.7 * n.length(); gR = flat ? 1.8 : 1.4; gd.m.position.y = flat ? 0.015 : -1.735; },
    end() { if (boom) { boom.dispose(); pl.remove(boom.obj); boom = null; } },
    update(t, dt) {
      setT(all, t); const p = clamp01(t / TC); PU.uP.value = p; autoNear(obj, opts);
      gd.set(gR, sstep(0, 0.5, t) * (1 - sstep(D * 0.75, D, t)), 0.25 + 0.75 * sstep(0, 1.6, t));
      const intro = sstep(0, 0.35, t);
      const col = sstep(TC - 0.18, TC, t);                                      // 塌縮
      sw.scale.setScalar(1 - 0.97 * col); sw.rotation.z = -col * 2.5;
      for (const u of disks) { u.uA.value = u.a0 * intro; u.uI.value = p * p; }
      PU.uA.value = intro;
      core.u.uS.value = 0.1 + 0.45 * p * p + 1.4 * col * (1 - sstep(TC, TC + 0.08, t));
      core.u.uG.value = (0.25 + 0.75 * p * p) * intro * (t < TC + 0.05 ? 1 : 0);
      core.meshes[0].visible = core.u.uG.value > 0;   // 效能：中心亮核全透明時不畫（畫面一樣）
      if (t >= TC && !boom) { boom = createExplosion({ mobile: mob, scale: 1.5, duration: D - TC }); pl.add(boom.obj); }
      if (boom) boom.update(t - TC, dt);
      sw.visible = t < TC + 0.02;
      return t < D;
    },
  };
}

// ================================================================ 7. 天降：下擊暴流（從斜上方砸下的壓縮氣流柱＋長拖尾，落地往四周炸開）
const COL_V = /* glsl */`uniform float uT; uniform float uL; uniform float uRw;
varying vec3 vN; varying vec3 vV; varying float vH; varying float vPh; varying float vZ; varying float vZc;
void main(){ float h=position.y+.5; float ph=atan(position.z,position.x);
  float r=uRw*(.75-.4*h)*(1.+.05*sin(ph*4.+h*12.+uT*10.));
  vec3 p=vec3(cos(ph)*r,h*uL,sin(ph)*r);
  vec4 mv=modelViewMatrix*vec4(p,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*vec3(cos(ph),0.,sin(ph))); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); vH=h; vPh=ph; gl_Position=projectionMatrix*mv; }`;
const COL_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uL; varying vec3 vN; varying vec3 vV; varying float vH; varying float vPh;
void main(){ float h=vH; float a=vPh+h*1.2-uT*2.;
  float env=smoothstep(0.,.05,h)*pow(1.-h,1.3); if(uA*env<=0.) discard;   // 效能：全透明的地方不算雜訊（結果一樣）
  vec3 g=vec3(cos(a)*7.,sin(a)*7.,h*uL*.22+uT*5.); float rr=rid(vn(g)); float e=pow(rr,14.); float o=pow(rr,3.);
  float e1=.12,o1=o*.1;   // 亮紋用平均值、遮擋用第一層自己的一部分（亮背景上的對比不變）
  if(uOc>0.){ g=vec3(cos(a)*13.,sin(a)*13.,h*uL*.4+uT*8.+4.); rr=rid(vn(g)); e+=.6*qmix(e1,pow(rr,16.)); o+=.3*qmix(o1,pow(rr,3.)); } else { e+=.6*e1; o+=.3*o1; }   // 效能：第二層細紋跟著品質淡出
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.2),3.5)*.45;
  float k=uA*env*edge;
  vec3 c=mix(WCOL,vec3(1.),clamp(e*.6,0.,1.))*min(e*k*1.5,.35)+WCOL*.05*k;   // V0.1.28：白紋封頂（下擊暴流 0.15 秒 L>80）
  gl_FragColor=vec4(knee(c),clamp((o*.3+.07)*k,0.,.8)); }`;
export function createMeteor(opts = {}) { return fxMake('meteor', opts, buildMeteor); }
function buildMeteor(mob) {
  const inner = new THREE.Group(); let obj = inner, opts = {}, fx = null;
  const from = new THREE.Vector3(), to = new THREE.Vector3(), dir = new THREE.Vector3();
  let TF = 0.55; const TL = 0.75;          // 落下時間、落地後炸開時間
  // 氣流柱：+y＝往後（往天上）
  const colG = new THREE.Group(); inner.add(colG);
  const CU = { uT: U(0), uL: U(6), uRw: U(1), uA: U(1) };
  const cGeo = new THREE.CylinderGeometry(1, 1, 1, mob ? 18 : 24, mob ? 6 : 8, true);
  mesh(cGeo, mat(COL_V, COL_F, CU, { side: THREE.BackSide }), 2, colG);
  mesh(cGeo, mat(COL_V, COL_F, CU, { side: THREE.FrontSide }), 6, colG);
  const LU = { uL: CU.uL, uA: CU.uA, uRw: CU.uRw };
  const lines = ribbons(colG, { n: mob ? 16 : 32, seg: mob ? 12 : 14, seed: 81, ro: 4, bright: 0.6, occ: 0.5, len: 5, flow: -12, uniforms: LU,
    curve: /* glsl */`uniform float uL; uniform float uA; uniform float uRw;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float h=s*(.55+.45*h1(sd*3.)); float th=sd*6.283+h*2.5-uT*3.; float r=uRw*(.75-.4*h)*(.7+.6*h1(sd*5.));
  w=.012*(1.-h)+.0025; a=smoothstep(0.,.04,s)*pow(1.-s,1.2)*uA*1.3; return vec3(cos(th)*r,h*uL,sin(th)*r); }` });
  // fx1：氣流柱前端一顆被壓縮的風球（一組細氣流絲繞各自的軸高速旋轉，一個 draw call）
  const head = ribbons(colG, { n: mob ? 12 : 26, seg: mob ? 12 : 16, seed: 89, ro: 5, bright: 1.15, occ: 0.5, len: 5, flow: 8, uniforms: LU,
    curve: /* glsl */`uniform float uL; uniform float uA; uniform float uRw;
vec3 curve(float s,float id,float sd,out float w,out float a){
  vec3 k=normalize(vec3(h1(sd*3.)-.5,h1(sd*5.)-.5,h1(sd*7.)-.5)+vec3(0.,.35,0.)); vec3 d0=normalize(cross(k,vec3(.3,.8,.5)));
  float th=sd*6.283+uT*(9.+5.*h1(sd*9.))+s*(2.+1.4*h1(sd*13.)); float r=uRw*.5*(.75+.35*h1(sd*11.));
  w=(.008+.006*h1(sd*17.))*sin(3.1416*s)+.0015; a=sin(3.1416*s)*uA*1.25; return rotAx(d0,k,th)*r+vec3(0.,.1,0.); }` });
  // 效能：以前這裡會建一顆手機版風球當「彈頭」，但從來沒有掛進場景（畫面上本來就沒有它），每次施放卻白建十幾個材質、每格白更新 → 拿掉（畫面一樣）
  // 落地：貼地往外擴的扁平颶風環＋往四周噴的氣流＋細沙＋碎屑
  const land = new THREE.Group(); land.visible = false; inner.add(land);
  const ring = hurricane(land, { mob, ro: 3, roF: 9, sd: 3, w: 3, roll: 6, nRib: 24 }); ring.u.uH.value = 1.4; ring.u.uLift.value = 0.9;
  const PU = { uP: U(0), uRR: U(0.3) };
  const spray = ribbons(land, { n: mob ? 18 : 36, seg: mob ? 12 : 16, seed: 83, ro: 5, bright: 1.15, occ: 0.5, len: 6, flow: 8, uniforms: PU,
    curve: /* glsl */`uniform float uP; uniform float uRR;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float th=sd*6.283; vec3 d=vec3(cos(th),0.,sin(th)); float L=uRR*(.7+.6*h1(sd*3.));
  float x=.15+s*L*(.6+.4*s); float y=sin(min(s*1.2,1.)*3.1416*.5)*(.2+1.*h1(sd*5.))*(1.-.35*s)*uRR*.6+.03;
  vec3 t=vec3(-d.z,0.,d.x)*sin(s*3.+sd*9.)*.12*s;
  w=.014*(1.-s*.7)+.0025; a=smoothstep(0.,.05,s)*pow(1.-s,1.2)*(1.-smoothstep(.5,1.,uP))*1.3; return d*x+t+vec3(0.,y,0.); }` });
  const dust = puffs(land, { n: mob ? 16 : 32, seed: 85, ro: 6, col: SAND, em: 0.5, occ: 0.42, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283; float rad=uRR*(.3+.8*r.z); pos=vec3(cos(th)*rad,.08+.35*r.y*uP,sin(th)*rad);
  sz=(.3+.4*r.w)*(.5+uP); a=smoothstep(0.,.1,uP)*(1.-smoothstep(.45,1.,uP))*.75; }` });
  const grains = puffs(land, { n: mob ? 30 : 70, seed: 86, ro: 7, mode: 2, col: SAND, em: 0.95, occ: 0.75, uniforms: PU, align: 1, vel: 1.,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283; float tt=uP*.75; float rad=tt*(2.+3.*r.z); pos=vec3(cos(th)*rad,max(0.,(1.+2.5*r.y)*tt-4.*tt*tt)+.02,sin(th)*rad);
  sz=.016+.02*r.w; a=(1.-smoothstep(.6,1.,uP)); }` });
  // fx1：落地炸起的葉片與草屑（往外往上噴、再落下）
  const lv = leafs(land, { n: mob ? 10 : 22, seed: 88, ro: 7, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283; float tt=uP*.75; float rad=tt*(1.6+2.6*r.z); pos=vec3(cos(th)*rad,max(0.,(1.6+2.6*r.y)*tt-2.6*tt*tt)+.03,sin(th)*rad);
  sz=.05+.04*r.w; a=1.-smoothstep(.7,1.,uP); }` });
  const sh = straws(land, { n: mob ? 14 : 30, seed: 84, ro: 7, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283; float tt=uP*.75; float rad=tt*(2.2+3.*r.z); pos=vec3(cos(th)*rad,max(0.,(1.2+3.*r.y)*tt-4.*tt*tt)+.02,sin(th)*rad);
  sz=.035+.03*r.w; a=1.-smoothstep(.6,1.,uP); }` });
  const rk = rocks(land, { n: mob ? 8 : 14, seed: 87, ro: 8, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283; float tt=uP*.75; float rad=tt*(1.5+2.5*r.z); pos=vec3(cos(th)*rad,max(0.,(1.5+3.*r.y)*tt-5.*tt*tt)+.03,sin(th)*rad);
  sz=.02+.035*r.w*r.w; a=1.-smoothstep(.8,1.,uP); }` });
  const gd = ground(land, { sd: 8.9, mob });   // 地面：落地吹開的塵土圈＋放射壓痕
  const all = [lines, head, ring, spray, dust, grains, lv, sh, rk];
  const pos = new THREE.Vector3();
  const init = (o, op, h) => {
    obj = o; opts = op; fx = h; obj.scale.setScalar(op.scale ?? 1);
    from.copy(op.from || pos.set(-1.3, 5.5, 0)); to.copy(op.to || pos.set(0, 0, 0)); TF = op.fallTime ?? 0.55;
    dir.copy(to).sub(from).normalize(); colG.quaternion.setFromUnitVectors(_Y, pos.copy(dir).negate()); land.position.copy(to);
    h.landed = false; h.impactPos = to.clone();
  };
  const update = (t, dt) => {
    setT(all, t); CU.uT.value = t; autoNear(obj, opts);
    const f = clamp01(t / TF), e = f * f * (1.6 - 0.6 * f);      // 越落越快
    pos.copy(from).lerp(to, Math.min(1, e));
    colG.position.copy(pos);
    // 落地後：氣流柱縮進地面
    const tl = t - TF;
    if (tl >= 0 && !fx.landed) { fx.landed = true; land.visible = true; if (opts.onLand) opts.onLand(to.clone()); }
    CU.uL.value = 6 * (tl > 0 ? Math.max(0, 1 - tl / 0.22) : sstep(0, 0.12, t)) + 0.001;
    CU.uA.value = tl > 0 ? 1 - sstep(0, 0.22, tl) : 1;
    colG.visible = CU.uA.value > 0;   // 效能：氣流柱縮進地面、全透明之後不畫（畫面一樣）
    if (fx.landed) {
      const p = clamp01(tl / TL), ee = 1 - Math.pow(1 - p, 3); PU.uP.value = p; PU.uRR.value = 0.3 + 2.3 * ee;
      ring.u.uR.value = 0.3 + 2.1 * ee; ring.u.ur.value = 0.12 + 0.2 * ee; ring.u.uA.value = sstep(0, 0.05, p) * (1 - sstep(0.45, 1, p));
      gd.set(2.7, sstep(0, 0.06, p) * (1 - sstep(0.72, 1, p)), (0.3 + 2.3 * ee) / 2.7);
    }
    return t < TF + TL;
  };
  return { inner, init, update };
}

// 測試用：其他項目之後補上
export const WIND_SHARED = { NZ, mat, mesh, halves, ribbons, rocks, puffs, U, rng, sstep, clamp01, ORB_V, ORB_F, RING_F, SURF_V, HALF_F, HALF_T };
