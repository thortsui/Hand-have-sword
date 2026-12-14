// 風系 3D 特效模組（three.js r170）— 2 號「暗黑符文版」：彎月硬邊風刃、黑色碎片、細亮光絲、符文線圈（發光克制、輪廓俐落）
// 匯出：createOrb、createBolt、createExplosion、createNova、createPillar、createVortex、createMeteor
// 共通：每個工廠回傳 { obj, update(t, dt, state) → false＝播完, dispose() }；t＝出生後經過秒數
// 材質：transparent、depthWrite:false、premultiplied（rgb＝發光、a＝遮擋），亮背景靠遮擋讀得出來
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { PALS, glsl3 } from '../fxpalette.js'; const EL2 = PALS.fx2;   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js 的 PALS.fx2（快速版特效選這個風格時也讀同一張），數值跟原本寫死的一樣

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
const vec3 WCOL=${glsl3(EL2.EL[3].main)};  // 2 號：冷薄荷白的細光絲
const vec3 WDEEP=${glsl3(EL2.EL[3].dk)}; // 2 號：墨黑（亮背景上的輪廓）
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
uniform float uT; uniform vec3 uCol; uniform float uBright; uniform float uOcc; uniform float uLen; uniform float uFlow; varying vec4 vR; varying vec3 vNv; varying vec3 vVd;
void main(){ ${HALF_T}
  if(vR.w<=0.) discard;   // 效能：這一段氣流絲是全透明的（輸出本來就是 0）→ 不算雜訊
  float nd=abs(dot(normalize(vNv),normalize(vVd))); float x=sqrt(max(1.-nd*nd,0.)); float core=pow(max(1.-x,0.),3.); float hot=pow(max(1.-x,0.),9.);
  float br=.45+.55*smoothstep(.3,.62,vn(vec3(vR.x*uLen-uT*uFlow,vR.z*31.7,1.7)));   // 2 號：光絲連續、只有輕微明暗（不斷成一團團）
  float a=clamp(vR.w,0.,1.)*br;
  vec3 c=(uCol*core+vec3(1.)*hot*.8)*uBright*a; float o=(core*.5+(1.-x)*.2)*uOcc*a;
  float rim=smoothstep(.5,.9,x)*a*.45;   // 2 號：外緣墨黑細邊（亮背景上光絲有輪廓）
  gl_FragColor=vec4(knee(c),min(o+rim,.95)); }`;
function ribbons(parent, { n, seg = 20, seed = 1, curve, uniforms = {}, col = [0.70, 0.93, 0.84], bright = 1, occ = 0.5, len = 6, flow = 3, split = false, ro = 2, roFront = 6 }) {
  const g = ribbonGeo(n, seg, seed);
  const base = Object.assign({ uT: U(0), uCol: U(new THREE.Color(...col)), uBright: U(bright), uOcc: U(occ), uLen: U(len), uFlow: U(flow), uNear: U(0), uVH: VH }, uniforms);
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
  vec3 c=mix(vec3(.22,.2,.18),vec3(.34,.31,.27),vTone)*(.35+.85*l)+vec3(.55,.68,.8)*pow(1.-abs(n.z),3.)*.3;
  gl_FragColor=vec4(c*vA,vA); }`;
  const mk = (h) => mat(vs, fs, Object.assign({}, base, { uHalf: U(h) }), { depthWrite: true });
  const meshes = split ? halves(parent, g, mk, ro, roFront) : [mesh(g, mk(0), ro, parent)];
  return { u: base, meshes, geo: g };
}

// ---------------------------------------------------------------- 塵煙／光暈（朝鏡頭的小方片，instanced；glsl 定義 void puffP(float id, vec4 r, out vec3 pos, out float sz, out float a)）
const QUAD = new THREE.IcosahedronGeometry(0.5, 1), QUADM = new THREE.OctahedronGeometry(0.5, 0);   // 手機：8 面   /* 立體：每團塵煙是一顆球，不是平面方片 */
function puffs(parent, { n, seed = 3, glsl, uniforms = {}, ro = 4, mode = 0, col = [0.62, 0.58, 0.52], em = 0.5, occ = 0.55, split = false, roFront = 8 }) {
  const g = new THREE.InstancedBufferGeometry();
  const QG = CUR_MOB ? QUADM : QUAD; g.index = QG.index ? QG.index.clone() : null; g.setAttribute('position', QG.getAttribute('position').clone());   // 效能：複製一份（理由同碎屑）
  const R = rng(seed), ar = new Float32Array(n * 4), id = new Float32Array(n);
  for (let i = 0; i < n; i++) { ar.set([R(), R(), R(), R()], i * 4); id[i] = i; }
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(ar, 4)); g.setAttribute('aId', new THREE.InstancedBufferAttribute(id, 1));
  g.instanceCount = CUR_MOB ? Math.ceil(n / 2) : n;
  const base = Object.assign({ uT: U(0), uCol: U(new THREE.Color(...col)), uEm: U(em), uOcc: U(occ), uNear: U(0) }, uniforms);
  const vs = /* glsl */`${NZ}
uniform float uT; uniform float uNear; attribute vec4 aR; attribute float aId; varying vec2 vUv; varying float vA; varying float vSd; varying float vZ; varying float vZc;
${glsl}
void main(){ vec3 pos; float sz,a; puffP(aId,aR,pos,sz,a);
  vec4 mv=modelViewMatrix*vec4(pos,1.); float sc=length(modelViewMatrix[0].xyz);
  mv.xy+=r2(aR.w*6.283+uT*(aR.z-.5)*.8)*position.xy*sz*sc; vUv=position.xy*2.; vA=a*(uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)):1.); vSd=aR.x;
  vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z; vec4 m3=mv; m3.z+=position.z*sz*sc; gl_Position=projectionMatrix*m3; }`;
  const fs = mode === 4 ? /* glsl */`${HALF_F}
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
function disposeAll(obj, keepMat = false) { obj.traverse((o) => { if (o.material && !keepMat) o.material.dispose(); if (o.geometry && o.geometry !== ICO && o.geometry !== QUAD && o.geometry !== QUADM && o.geometry !== GND_GEO) o.geometry.dispose(); }); }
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

// ================================================================ 2 號共用零件
// ---- 舊版風球殼／風環著色器：fx2 不再用，但留著給 WIND_SHARED 匯出（名稱不能少）
const ORB_V = /* glsl */`
varying vec3 vP; varying vec3 vCam; varying vec3 vFwd;
void main(){ vP=position; mat4 im=inverse(modelMatrix); vCam=(im*vec4(cameraPosition,1.)).xyz;
  vec3 fw=-vec3(viewMatrix[0][2],viewMatrix[1][2],viewMatrix[2][2]); vFwd=(im*vec4(fw,0.)).xyz;
  gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
const ORB_F = (shells) => /* glsl */`${NZ}
uniform float uT; uniform float uHeat; uniform float uGlow; uniform float uFade; uniform mat3 uM[3]; uniform vec3 uRad;
varying vec3 vP; varying vec3 vCam; varying vec3 vFwd;
vec2 sph(vec3 ro,vec3 rd,float R){ float b=dot(ro,rd); float c=dot(ro,ro)-R*R; float h=b*b-c; if(h<0.) return vec2(-1.); h=sqrt(h); return vec2(-b-h,-b+h); }
vec2 streak(vec3 b,float sd,float k){
  vec3 g=vec3(b.x*.75,(b.y+.3*b.x+.1*b.z)*k,b.z*.75)+sd;
  float r=rid(vn(g)); float e=pow(r,18.); float o=pow(r,4.);
  float e1=.0948,o1=.3051;
  if(uOc>0.){ g=g*vec3(1.6,2.2,1.6)+vec3(3.1,1.7,5.3); r=rid(vn(g)); e+=.55*qmix(e1,pow(r,20.)); o+=.35*qmix(o1,pow(r,5.)); } else { e+=.55*e1; o+=.35*o1; }
  float br=smoothstep(.2,.7,vn(b*vec3(1.4,2.6,1.4)+sd+20.+vec3(0.,0.,uT*.25)));
  return vec2(e,o)*(.08+.92*br); }
void layer(inout vec4 acc,vec3 p,vec3 rd,float R,mat3 M,float sd,float k,float wt){
  vec3 n=p/R; vec3 b=M*n; vec2 s=streak(b,sd,k);
  float lim=min(1./max(abs(dot(n,rd)),.2),3.2)*.42;
  float pole=.06+.94*smoothstep(.2,.8,length(b.xz));
  vec3 col=mix(WCOL,vec3(1.),clamp(s.x*.9,0.,1.));
  vec3 c=col*s.x*lim*wt*pole*1.5+vec3(.55,.72,.95)*.045*lim*wt;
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
  float pul=1.+.12*sin(uT*7.)+.08*sin(uT*11.3);
  float core=(exp(-d*d/.003)*.9+exp(-d*d/.018)*.35+exp(-d*d/.07)*.1)*pul*uGlow*(1.+.6*uHeat);
  acc.rgb+=(1.-acc.a*.55)*${glsl3(EL2.EL[3].sub)}*core; acc.a+=(1.-acc.a)*min(core*.25,.4);
  if(hC.y>0.) layer(acc,ro+rd*hC.y,rd,uRad.z,uM[2],13.1,14.,.5);
  ${shells > 2 ? 'if(hB.y>0.) layer(acc,ro+rd*hB.y,rd,uRad.y,uM[1],7.3,12.,.5);' : ''}
  if(hA.y>0.) layer(acc,ro+rd*hA.y,rd,uRad.x,uM[0],0.,10.,.5);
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
  if(uOc>0.){ g=g*vec3(1.7,1.7,2.3)+5.2; rr=rid(vn(g)); e+=.6*qmix(e1,pow(rr,16.)); o+=.35*qmix(o1,pow(rr,4.)); } else { e+=.6*e1; o+=.35*o1; }
  float br=smoothstep(.2,.75,vn(vec3(cos(a)*1.4,sin(a)*1.4,u*2.+uSd+9.)));
  float env=smoothstep(0.,.25,u)*smoothstep(1.,.55,u)*(1.2-.5*u);
  float sweep=.45+.55*pow(.5+.5*sin(a*2.+1.3),2.);
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.25),3.)*.5;
  float k=env*sweep*(.1+.9*br)*edge*uA;
  vec3 c=mix(WCOL,vec3(1.),clamp(e,0.,1.))*e*k*1.6+WCOL*.05*k;
  gl_FragColor=vec4(knee(c),clamp((o*.3+.05)*k,0.,.7)); }`;

// ---------------------------------------------------------------- 黑色碎片（實體彎月碎刃，instanced）
//   形狀：一片兩面有稜線的彎月薄刃（平面著色＝一面一面的硬邊反光），長軸順著速度方向、速度快會拉長；外緣（刃口）一條細亮線
//   glsl 定義 void shardP(float id, vec4 r, float o, out vec3 pos, out float sz, out float a)：o＝時間偏移（算速度用），
//   函式裡用 t=uT+o、p=clamp(uP+o*uPr,0,1)。淡出靠「縮小」不靠半透明 → 輪廓永遠俐落
function shardGeo(N) {
  const pos = [], uv = [];
  const pt = (u, e, s) => { const x = u * 2 - 1, yo = 0.3 * (1 - x * x) - 0.14, w = 0.3 * Math.pow(Math.sin(Math.PI * u), 0.85);
    return [x, yo - e * w, e > 0 && e < 1 ? s * w * 0.24 : 0]; };
  const tri = (a, b, c, ua, ub, uc) => {
    const ab = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], ac = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    const cx = ab[1] * ac[2] - ab[2] * ac[1], cy = ab[2] * ac[0] - ab[0] * ac[2], cz = ab[0] * ac[1] - ab[1] * ac[0];
    if (cx * cx + cy * cy + cz * cz < 1e-12) return;   // 尖端退化的三角形不要（法線會變 NaN）
    pos.push(...a, ...b, ...c); uv.push(...ua, ...ub, ...uc);
  };
  for (let i = 0; i < N; i++) {
    const u0 = i / N, u1 = (i + 1) / N;
    for (const s of [1, -1]) {
      const O0 = pt(u0, 0, s), O1 = pt(u1, 0, s), R0 = pt(u0, 0.35, s), R1 = pt(u1, 0.35, s), I0 = pt(u0, 1, s), I1 = pt(u1, 1, s);
      const o0 = [u0, 0], o1 = [u1, 0], r0 = [u0, 0.35], r1 = [u1, 0.35], i0 = [u0, 1], i1 = [u1, 1];
      tri(O0, R0, O1, o0, r0, o1); tri(O1, R0, R1, o1, r0, r1); tri(R0, I0, R1, r0, i0, r1); tri(R1, I0, I1, r1, i0, i1);
    }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.computeVertexNormals(); return g;
}
const SHARD_BASE = { D: null, M: null };
const SH_F = /* glsl */`
uniform vec3 uEdge; uniform float uGlow; varying vec3 vN; varying vec3 vV; varying vec2 vE; varying float vA; varying float vTone;
void main(){ if(vA<.01) discard;
  vec3 n=normalize(vN); if(!gl_FrontFacing) n=-n;
  vec3 L=normalize(vec3(-.35,.8,.5)); float l=max(dot(n,L),0.); float sp=pow(max(dot(reflect(-L,n),vV),0.),20.);
  float fr=pow(1.-abs(dot(n,vV)),3.);
  vec3 c=mix(vec3(.028,.033,.036),vec3(.11,.125,.13),vTone)*(.5+.9*l)+vec3(.5,.6,.58)*sp*.45+uEdge*fr*.12;
  float ed=exp(-vE.y*18.)*smoothstep(0.,.2,vE.x)*smoothstep(1.,.8,vE.x);
  c+=uEdge*ed*uGlow;
  float al=clamp(vA*3.,0.,1.);
  gl_FragColor=vec4(c*al,al); }`;
function shards(parent, { n, seed = 9, glsl, uniforms = {}, ro = 5, str = 0.25, glow = 0.9, edge = [0.70, 0.93, 0.84] }) {
  const k = CUR_MOB ? 'M' : 'D'; if (!SHARD_BASE[k]) SHARD_BASE[k] = shardGeo(CUR_MOB ? 3 : 5);
  const B = SHARD_BASE[k], g = new THREE.InstancedBufferGeometry();
  for (const a of ['position', 'normal', 'uv']) g.setAttribute(a, B.getAttribute(a).clone());
  const R = rng(seed), ar = new Float32Array(n * 4), id = new Float32Array(n);
  for (let i = 0; i < n; i++) { ar.set([R(), R(), R(), R()], i * 4); id[i] = i; }
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(ar, 4)); g.setAttribute('aId', new THREE.InstancedBufferAttribute(id, 1));
  g.instanceCount = CUR_MOB ? Math.ceil(n / 2) : n;
  const base = Object.assign({ uT: U(0), uP: U(0), uPr: U(1), uStr: U(str), uNear: U(0), uGlow: U(glow), uEdge: U(new THREE.Color(...edge)) }, uniforms);
  const vs = /* glsl */`${NZ}
uniform float uT; uniform float uP; uniform float uPr; uniform float uStr; uniform float uNear; attribute vec4 aR; attribute float aId;
varying vec3 vN; varying vec3 vV; varying vec2 vE; varying float vA; varying float vTone;
${glsl}
void main(){ vec3 p0,p1; float sz,a,s0,a0; shardP(aId,aR,0.,p1,sz,a); shardP(aId,aR,-.03,p0,s0,a0);
  vec3 vel=(p1-p0)/.03; float sp=length(vel);
  vec3 fx=sp>.05?vel/sp:normalize(aR.xyz-.5+.001);
  vec3 up=abs(fx.y)<.95?vec3(0.,1.,0.):vec3(1.,0.,0.); vec3 fy=normalize(cross(up,fx)); vec3 fz=cross(fx,fy);
  float rl=aR.w*6.283+uT*(1.+3.*aR.y)*(aR.z>.5?1.:-1.);
  vec3 ry=fy*cos(rl)+fz*sin(rl); vec3 rz=cross(fx,ry);
  float st=1.+min(sp*uStr,2.2); float sc=sz*smoothstep(0.,.35,a);
  vec3 lp=position*vec3(st,1.,1.)*sc; vec3 wp=p1+fx*lp.x+ry*lp.y+rz*lp.z;
  vec3 ln=fx*(normal.x/st)+ry*normal.y+rz*normal.z;
  vec4 mv=modelViewMatrix*vec4(wp,1.);
  vN=normalize(normalMatrix*ln); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); vE=uv; vTone=aR.y;
  vA=a*(uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)):1.); gl_Position=projectionMatrix*mv; }`;
  const m = mesh(g, mat(vs, SH_F, base, { depthWrite: true, side: THREE.DoubleSide }), ro, parent);
  return { u: base, meshes: [m], geo: g };
}

// ---------------------------------------------------------------- 符文線圈（平面環／星盤；每圈的內外半徑、格數、種子放在頂點屬性 → 一個網格可以放好幾圈）
//   n>0：兩條細邊線＋一格一格的符文字（3×3 筆畫隨機組合）＋刻度；n=0：素環（中線＋斷續刻度）；n<0：中心星盤（八輻＋雙三角＋同心圓）
//   亮線細而克制、後面墊一層淡淡的墨色（亮背景讀得出來）
function runeGeo(rings, seg, plane = 'xy') {
  const pos = [], q = [], b = [], idx = [];
  for (const R of rings) {
    const base = pos.length / 3, sg = R.seg || seg;
    for (let i = 0; i <= sg; i++) {
      const th = i / sg * Math.PI * 2, c = Math.cos(th), s = Math.sin(th);
      for (const r of [R.ri, R.ro]) { const x = c * r, y = s * r, z = R.z || 0; if (plane === 'xz') pos.push(x, z, -y); else pos.push(x, y, z); q.push(x, y); b.push(R.ri, R.ro, R.n, R.sd ?? 0); }
    }
    for (let i = 0; i < sg; i++) { const a = base + i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('aQ', new THREE.Float32BufferAttribute(q, 2)); g.setAttribute('aB', new THREE.Float32BufferAttribute(b, 4));
  g.setIndex(idx); return g;
}
const RUNE_V = /* glsl */`uniform float uNear; attribute vec2 aQ; attribute vec4 aB; varying vec2 vQ; varying vec4 vB; varying float vNf;
void main(){ vQ=aQ; vB=aB; vec4 mv=modelViewMatrix*vec4(position,1.); vNf=uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)):1.; gl_Position=projectionMatrix*mv; }`;
const RUNE_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uRev; uniform float uRot; uniform float uBr; uniform vec3 uCol;
varying vec2 vQ; varying vec4 vB; varying float vNf;
float sgd(vec2 p,vec2 a,vec2 b){ vec2 pa=p-a,ba=b-a; float h=clamp(dot(pa,ba)/dot(ba,ba),0.,1.); return length(pa-ba*h); }
float lnw(float d,float w,float aa){ return (1.-smoothstep(w-aa,w+aa,d))*min(1.,w*1.6/aa); }   // 線比像素細（遠處、斜看）時亮度跟著降，不會糊成一片
float glyph(vec2 p,float ci,float sd){
  float d=1e3; float k0=h1(ci*1.31+sd*17.), k1=h1(ci*2.17+sd*29.+3.), k2=h1(ci*3.07+sd*41.+7.), k3=h1(ci*4.11+sd*53.+11.);
  if(k0<.7) d=min(d,sgd(p,vec2(.5,.05),vec2(.5,.95))); else d=min(d,sgd(p,vec2(.25,.05),vec2(.25,.95)));
  if(k1<.33) d=min(d,sgd(p,vec2(.2,.72),vec2(.8,.72))); else if(k1<.66) d=min(d,sgd(p,vec2(.5,.95),vec2(.85,.6))); else d=min(d,sgd(p,vec2(.2,.3),vec2(.75,.3)));
  if(k2<.35) d=min(d,sgd(p,vec2(.15,.95),vec2(.85,.4))); else if(k2<.65) d=min(d,sgd(p,vec2(.5,.45),vec2(.85,.08)));
  if(k3<.3) d=min(d,abs(length(p-vec2(.5,.5))-.2)); else if(k3<.55) d=min(d,sgd(p,vec2(.8,.95),vec2(.8,.45))); else if(k3<.75) d=min(d,sgd(p,vec2(.2,.05),vec2(.5,.35)));
  return d; }
void main(){
  float r=length(vQ); float an=atan(vQ.y,vQ.x)/6.2832+.5;
  float rv=uRev>=1.?1.:smoothstep(uRev,uRev-.04,an);
  float k=uA*rv*vNf; if(k<=0.) discard;
  float bw=max(vB.y-vB.x,1e-4); float u=(r-vB.x)/bw; float au=fwidth(u)+1e-5;
  float L=0., Hh=0.; float sd=vB.w;
  if(vB.z<-.5){
    vec2 p=r2(uRot*6.2832)*vQ/vB.y; float pr=length(p); float ap=fwidth(pr)+1e-5; float aa=atan(p.y,p.x)/6.2832+.5;
    float f=fract(aa*8.); float dd=min(f,1.-f)/8.*6.2832*pr; float spk=lnw(dd,.011,ap)*step(.2,pr)*step(pr,.96);
    float cc=min(min(abs(pr-.3),abs(pr-.64)),abs(pr-.95));
    float t1=-1e3; for(int i=0;i<3;i++){ float a=-1.5708+float(i)*2.0944; t1=max(t1,dot(p,vec2(cos(a),sin(a)))); }
    float tri=abs(t1-.32)*step(pr,.66)+step(.66,pr);
    float d=min(cc,tri); L=max(lnw(d,.011,ap),spk*.8)*.8; Hh=lnw(d,.03,ap);
  } else {
    float ang=an+uRot;
    if(vB.z>.5){ float dl=min(abs(u-.06),abs(u-.94)); float w=max(.045,au*.6);
      L=lnw(dl,w,au); Hh=lnw(dl,w*4.,au);
      float N=vB.z; float cx=fract(ang)*N; float ci=floor(cx); float fx=fract(cx);
      float cw=6.2832*r/N, gh=bw*.56; vec2 g=vec2((fx-.5)*cw/gh+.5,(u-.22)/.56); float ag=fwidth(g.y)+1e-5;
      if(g.x>-.2&&g.x<1.2){ float dg=glyph(g,ci,sd); float pul=.8+.2*sin(uT*3.+ci*1.7+sd*9.);
        L=max(L,lnw(dg,.09,ag)*pul); Hh=max(Hh,lnw(dg,.22,ag)); }
      float tk=min(fx,1.-fx)*cw/gh; float tv=step(.06,u)*step(u,.15)+step(.85,u)*step(u,.94);
      L=max(L,lnw(tk,.05,ag)*tv);
    } else {
      float dc=abs(u-.5); L=lnw(dc,max(.09,au*.6),au)*(.75+.25*step(.5,fract(ang*6.+sd)));   // 素環：一條細線（亮度分段）
      float f=fract(ang*36.); float dd=min(f,1.-f)*6.2832*r/36./bw; L=max(L,lnw(dd,.12,au)*step(.05,u)*step(u,.95)*step(.8,h1(floor(ang*36.)+sd*7.)));   // 稀疏的小刻痕
      Hh=lnw(dc,.45,au); }
  }
  float pul=.88+.12*sin(uT*5.+sd*10.);
  vec3 c=uCol*L*uBr*pul+uCol*Hh*.04;
  float al=clamp(L*.75+Hh*.3,0.,.95);
  gl_FragColor=vec4(knee(c)*k,al*k); }`;
const runeU = (o = {}) => Object.assign({ uT: U(0), uA: U(1), uRev: U(2), uRot: U(0), uBr: U(1.1), uCol: U(new THREE.Color(0.72, 0.95, 0.86)), uNear: U(0) }, o);
const runeMat = (u) => mat(RUNE_V, RUNE_F, u, { side: THREE.DoubleSide });

// ---------------------------------------------------------------- 彎月風刃（3D 楔形：刃緣在 z=0，往內兩片張開；u 沿弧、v 從刃緣 0 到內緣 1；jag＝內緣鋸齒）
function crescentGeo(R, A, W, depth, nu = 40, nv = 6, taper = 0.75, jag = 0, teeth = 7) {
  const pos = [], uv = [], idx = [];
  for (const sh of [-1, 1]) {
    const b = pos.length / 3;
    for (let j = 0; j <= nv; j++) for (let i = 0; i <= nu; i++) {
      const u = i / nu, v = j / nv, th = (u - 0.5) * 2 * A;
      const saw = jag ? (Math.abs(((u * teeth) % 1) - 0.5) * 2 - 0.5) * 2 : 0;   // 三角波 -1..1
      const w = W * Math.pow(Math.sin(Math.PI * u), taper) * (1 + jag * saw * v * v), rr = R - v * w;
      pos.push(Math.cos(th) * rr - R, Math.sin(th) * rr, sh * v * w * depth); uv.push(u, v);
    }
    for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) { const a = b + j * (nu + 1) + i, c = a + nu + 1; idx.push(a, c, a + 1, a + 1, c, c + 1); }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals(); return g;
}
// 把一片刃排成一圈（刃緣朝外、落在半徑 R 的圓上），合成一個幾何 → 一個 draw call
function ringBlades(geo, n, R, phase = 0, tilt = 0) {   // tilt：每片刃繞自己的切線翻起（0＝平躺在圓盤面上）
  const P = geo.getAttribute('position'), Nn = geo.getAttribute('normal'), UV = geo.getAttribute('uv'), I = geo.index.array, nv = P.count;
  const pos = new Float32Array(nv * 3 * n), nor = new Float32Array(nv * 3 * n), uv = new Float32Array(nv * 2 * n), idx = [];
  for (let k = 0; k < n; k++) {
    const a = phase + k / n * Math.PI * 2, c = Math.cos(a), s = Math.sin(a);
    for (let i = 0; i < nv; i++) {
      const ct = Math.cos(tilt), st = Math.sin(tilt), dx = P.getX(i), z0 = P.getZ(i), ndx = Nn.getX(i), nz0 = Nn.getZ(i);
      const x = R + dx * ct - z0 * st, z = dx * st + z0 * ct, y = P.getY(i), nx = ndx * ct - nz0 * st, nz = ndx * st + nz0 * ct, ny = Nn.getY(i), o = (k * nv + i);
      pos[o * 3] = x * c - y * s; pos[o * 3 + 1] = x * s + y * c; pos[o * 3 + 2] = z;
      nor[o * 3] = nx * c - ny * s; nor[o * 3 + 1] = nx * s + ny * c; nor[o * 3 + 2] = nz;
      uv[o * 2] = UV.getX(i); uv[o * 2 + 1] = UV.getY(i);
    }
    for (let j = 0; j < I.length; j++) idx.push(I[j] + k * nv);
  }
  geo.dispose();
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.BufferAttribute(nor, 3)); g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  g.setIndex(idx); return g;
}
const CRES_V = /* glsl */`varying vec2 vUv; varying vec3 vN; varying vec3 vV; varying float vZ; varying float vZc;
void main(){ vUv=uv; vec4 mv=modelViewMatrix*vec4(position,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*normal); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }`;
// 刃身：暗色金屬（打光分面）＋刃口一條細亮線＋刃身上斷續的符文刻線；uGhost＝殘影（只剩刃口亮線）
const BLADE_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uRev; uniform float uGhost; uniform float uSd; uniform float uHot;
varying vec2 vUv; varying vec3 vN; varying vec3 vV;
void main(){
  float u=vUv.x, v=vUv.y;
  float vis=smoothstep(uRev,uRev-.06,u);
  float k=vis*uA*smoothstep(0.,.03,u)*smoothstep(1.,.97,u); if(k<=0.) discard;
  vec3 n=normalize(vN); if(!gl_FrontFacing) n=-n;
  vec3 L=normalize(vec3(-.3,.8,.5)); float l=max(dot(n,L),0.); float fr=pow(1.-abs(dot(n,vV)),3.);
  float sp=pow(max(dot(reflect(-L,n),vV),0.),26.);
  float sw=.5+.5*sin(u*7.-uT*9.+uSd);                                    // 刃身上流動的冷光反射
  vec3 body=mix(vec3(.04,.045,.05),vec3(.2,.225,.23),l)+vec3(.55,.66,.63)*(sp*.7+fr*.12*sw);
  float edge=exp(-v*30.)*1.25+exp(-v*8.)*.12;
  float et=(1.-smoothstep(.0,.03,abs(v-.42)))*step(.38,fract(u*9.+uSd))*smoothstep(.12,.3,u)*smoothstep(.88,.7,u);
  float head=exp(-pow((u-uRev+.05)*16.,2.))*step(uRev,1.02);
  vec3 c=body*(1.-uGhost)+WCOL*(edge*(1.+uHot+uGhost*.3)+et*.45*(1.-uGhost)+head*1.2);
  float al=mix(.96,edge*.75+.04,uGhost);
  gl_FragColor=vec4(knee(c)*k,clamp(al,0.,1.)*k); }`;
const bladeU = (o = {}) => Object.assign({ uT: U(0), uA: U(1), uRev: U(2), uGhost: U(0), uSd: U(0), uHot: U(0) }, o);
const bladeMat = (u) => mat(CRES_V, BLADE_F, u, { side: THREE.DoubleSide });

// 細亮灰燼（小亮點）
const ASH = [0.74, 0.92, 0.85];

// ================================================================ 1. 元素物件：符文風球
// 三圈不同軸、互相反轉的符文線圈（陀螺儀）＋繞球公轉的四片彎月刃＋中心收斂的小光核與細光絲＋被捲著轉的黑碎片與亮灰燼＋飛行尾流
export function createOrb(opts = {}) { return fxMake('orb', opts, buildOrb); }
function buildOrb(mob) {
  const inner = new THREE.Group(); let obj = inner, opts = {};
  const body = new THREE.Group(); inner.add(body);
  const RU = runeU({ uBr: U(0.95) }), rm = runeMat(RU);
  const gyro = [];
  for (const [ri, ro, n, sd, ex, ey, spd] of [[0.40, 0.50, 14, 0.3, 1.2, 0.25, 1.3], [0.28, 0.325, 0, 0.7, -0.45, 0.9, -2.1], [0.56, 0.59, 0, 1.3, 0.35, -0.8, 0.8]]) {
    if (mob && ri < 0.3) continue;
    const g = new THREE.Group(); g.rotation.set(ex, ey, 0); body.add(g);
    const sp = new THREE.Group(); g.add(sp); sp.userData.spd = spd;
    mesh(runeGeo([{ ri, ro, n, sd }], mob ? 48 : 72), rm, 4, sp); gyro.push(sp);
  }
  // 公轉的彎月刃（四片合成一個網格）
  const bt = new THREE.Group(); bt.rotation.set(1.05, 0.35, 0.2); body.add(bt);
  const bspin = new THREE.Group(); bt.add(bspin);
  const BU = bladeU({ uSd: U(2.1) });
  mesh(ringBlades(crescentGeo(0.66, 0.42, 0.075, 0.35, mob ? 16 : 28, mob ? 2 : 3, 0.9, 0.2, 9), mob ? 3 : 4, 0.66), bladeMat(BU), 6, bspin);
  // 中心光核（小、克制）
  const core = puffs(body, { n: 1, seed: 9, ro: 7, mode: 1, col: [0.72, 0.95, 0.86], em: 1.0, occ: 0.12, uniforms: { uG: U(1) },
    glsl: /* glsl */`uniform float uG;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){ pos=vec3(0.); sz=.15+.02*sin(uT*7.); a=uG; }` });
  // 中心纏繞的細光絲
  const fil = ribbons(body, { n: mob ? 8 : 16, seg: mob ? 12 : 18, seed: 11, split: true, ro: 3, roFront: 8, bright: 1.3, occ: 0.4, len: 5, flow: 4,
    uniforms: { uSpin: U(5) },
    curve: /* glsl */`uniform float uSpin;
vec3 curve(float s,float id,float sd,out float w,out float a){
  vec3 k=normalize(vec3(h1(sd*3.)-.5,h1(sd*5.)-.5,h1(sd*7.)-.5)+.001); vec3 d0=normalize(cross(k,vec3(.31,.83,.47)));
  float th=sd*6.283+uT*uSpin*(.7+.6*h1(sd*9.))+s*(2.2+1.5*h1(sd*13.));
  float r=.1+.2*h1(sd*17.)+.05*sin(s*6.+uT*3.+sd*9.);
  w=.0045+.003*h1(sd*19.); a=sin(3.1416*s)*(.7+.5*h1(sd*23.)); return rotAx(d0,k,th)*r; }` });
  // 環境：被捲著轉的黑碎片、亮灰燼
  const EU = { uEnv: U(1) };
  const sh = shards(bt, { n: mob ? 7 : 12, seed: 5, ro: 5, str: 0.08, uniforms: EU,
    glsl: /* glsl */`uniform float uEnv;
void shardP(float id,vec4 r,float o,out vec3 pos,out float sz,out float a){
  float t=uT+o; float th=r.x*6.283+t*(1.8+1.2*r.y); float rad=.62+.28*r.z; pos=vec3(cos(th)*rad,sin(th)*rad,(r.w-.5)*.4);
  sz=.035+.035*r.y; a=uEnv; }` });
  const ash = puffs(body, { n: mob ? 10 : 22, seed: 13, ro: 2, mode: 2, col: ASH, em: 0.95, occ: 0.5, uniforms: EU,
    glsl: /* glsl */`uniform float uEnv;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.2+.12*r.w)+r.x); float rad=mix(1.,.4,ph); float th=r.y*6.283+uT*(1.2+.8/rad);
  pos=vec3(cos(th)*rad,(r.z-.5)*.6*rad,sin(th)*rad); sz=.006+.008*r.w; a=uEnv*smoothstep(0.,.25,ph)*smoothstep(1.,.8,ph); }` });
  // 飛行尾流（往 -dir 的細光絲螺旋）
  const trail = ribbons(inner, { n: mob ? 5 : 9, seg: mob ? 14 : 18, seed: 21, split: true, ro: 2, roFront: 9, bright: 1.3, occ: 0.55, len: 8, flow: 10,
    uniforms: { uBack: U(new THREE.Vector3(-1, 0, 0)), uFly: U(0) },
    curve: /* glsl */`uniform vec3 uBack; uniform float uFly;
vec3 curve(float s,float id,float sd,out float w,out float a){
  vec3 ax=normalize(uBack); vec3 u=normalize(cross(ax,abs(ax.y)<.9?vec3(0.,1.,0.):vec3(1.,0.,0.))); vec3 v=cross(ax,u);
  float L=2.2*(.6+.4*h1(sd*3.)); float ph=sd*6.283+s*(4.+3.*h1(sd*7.))-uT*13.;
  float rad=(.28+.22*s)*(.6+.4*h1(sd*9.));
  vec3 p=ax*(s*L+.15)+(u*cos(ph)+v*sin(ph))*rad;
  w=(.009*(1.-s*.75)+.002); a=uFly*smoothstep(0.,.06,s)*pow(1.-s,1.1)*1.5; return p; }` });
  const all = [fil, sh, ash, trail, core, { u: RU }, { u: BU }];
  let fly = 0;
  const dl = new THREE.Vector3(), envM = [...sh.meshes, ...ash.meshes];
  return {
    inner,
    init(o, op) { obj = o; opts = op; obj.scale.setScalar(op.scale ?? 1); fly = 0; },
    update(t, dt, state = {}) {
      const heat = state.heat ?? 0;
      setT(all, t);
      for (const g of gyro) g.rotation.z = t * g.userData.spd * (1 + 0.6 * heat);
      bspin.rotation.z = t * 2.4 * (1 + 0.6 * heat);
      BU.uHot.value = 0.5 * heat; core.u.uG.value = 1 + 0.5 * heat;
      body.scale.setScalar(1 + 0.02 * Math.sin(t * 2.3) + 0.012 * Math.sin(t * 5.1));
      fly += ((state.flying ? 1 : 0) - fly) * Math.min(1, dt * 8);
      trail.u.uFly.value = fly; EU.uEnv.value = (opts.env ?? 1) * (1 - fly);
      const trOn = fly > 5e-4; trail.meshes[0].visible = trOn; trail.meshes[1].visible = trOn;
      const enOn = EU.uEnv.value > 5e-4; for (let i = 0; i < envM.length; i++) envM[i].visible = enOn;
      if (state.dir) trail.u.uBack.value.copy(toLocal(obj, state.dir, dl)).negate();
      return true;
    },
  };
}

// ================================================================ 2. 射擊：彎月風刃（暗色金屬刃身＋刃口亮線＋兩片殘影＋往後拉的長光絲＋被甩下的黑碎片）
export function createBolt(opts = {}) { return fxMake('bolt', opts, buildBolt); }
function buildBolt(mob) {
  const inner = new THREE.Group(); let obj = inner;
  const rig = new THREE.Group(); inner.add(rig);                  // +x＝飛行方向
  const roll = new THREE.Group(); rig.add(roll);
  const geo = crescentGeo(0.5, 1.05, 0.16, 0.45, mob ? 24 : 48, mob ? 3 : 4, 1.3, 0.2, 12);
  const blades = [];
  { const u = bladeU({ uSd: U(0) }); mesh(geo, bladeMat(u), 6, roll); blades.push(u); }
  for (const [x, s, sd] of [[-0.16, 0.9, 0.8], [-0.33, 0.78, -0.7]]) {   // 殘影
    const g = new THREE.Group(); g.position.x = x; g.scale.setScalar(s); g.rotation.x = sd * 0.15; roll.add(g);
    const u = bladeU({ uSd: U(sd + 4), uGhost: U(1) }); mesh(geo, bladeMat(u), 5, g); blades.push(u);
  }
  const tr = ribbons(roll, { n: mob ? 7 : 14, seg: mob ? 14 : 22, seed: 31, ro: 3, bright: 1.25, occ: 0.45, len: 7, flow: 9,
    curve: /* glsl */`vec3 curve(float s,float id,float sd,out float w,out float a){
  float u=.08+.84*h1(sd*3.7); float th=(u-.5)*2.1; vec3 p0=vec3(cos(th)*.47-.5,sin(th)*.47,0.);
  float L=1.2+1.3*h1(sd*7.);
  float wav=sin(s*2.5-uT*6.+sd*20.)*s*.05;
  vec3 p=p0+vec3(-s*L,-p0.y*s*.3+wav,(h1(sd*11.)-.5)*.14*s);
  w=.0055*(1.-s*.6)+.0015; a=smoothstep(0.,.04,s)*pow(1.-s,1.5)*1.4; return p; }` });
  const sh = shards(rig, { n: mob ? 6 : 12, seed: 33, ro: 4, str: 0.1,
    glsl: /* glsl */`void shardP(float id,vec4 r,float o,out vec3 pos,out float sz,out float a){
  float t=uT+o; float ph=fract(t*1.3+r.x); float ang=r.y*6.283; float rad=.1+.25*r.z*ph;
  pos=vec3(-.25-ph*1.5*(.7+.5*r.w),cos(ang)*rad+(r.z-.5)*.4,sin(ang)*rad*.7); sz=.028+.03*r.w; a=sin(ph*3.1416); }` });
  const ash = puffs(rig, { n: mob ? 8 : 16, seed: 35, ro: 2, mode: 2, col: ASH, em: 0.95, occ: 0.5,
    glsl: /* glsl */`void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*1.6+r.x); pos=vec3(-.2-ph*1.9,(r.y-.5)*.75,(r.z-.5)*.5); sz=.006+.007*r.w; a=sin(ph*3.14); }` });
  const all = [tr, sh, ash, ...blades.map((u) => ({ u }))];
  const dir = new THREE.Vector3(1, 0, 0), ux = new THREE.Vector3(1, 0, 0);
  return {
    inner,
    init(o, opts) { obj = o; obj.scale.setScalar(opts.scale ?? 1); dir.set(1, 0, 0); if (opts.dir) toLocal(obj, opts.dir, dir); rig.quaternion.setFromUnitVectors(ux, dir); },
    update(t, dt, state = {}) {
      setT(all, t);
      if (state.dir) { toLocal(obj, state.dir, dir); rig.quaternion.setFromUnitVectors(ux, dir); }
      roll.rotation.x = t * 5;
      const k = sstep(0, 0.06, t); blades[0].uA.value = k; blades[1].uA.value = 0.5 * k; blades[2].uA.value = 0.28 * k;
      return true;
    },
  };
}

// 用 dir 把群組的 +z 轉到指定方向
function faceTo(g, n) { if (n) g.quaternion.setFromUnitVectors(_Zp, _v.copy(n).normalize()); }
function upTo(g, n) { if (n) g.quaternion.setFromUnitVectors(_Y, _v.copy(n).normalize()); }

// ---------------------------------------------------------------- 地面痕跡（2026-12-10 追加）：硬邊的墨黑放射刮痕（uSw>0 變螺旋掃痕）＋刮痕裡會冷卻的細光絲＋淡淡的符文圈
//   貼地平面（離地 0.015、polygonOffset），一個 draw call；全模組共用同一份幾何與同一支著色器（只差 uniform）→ 整個模組只多 1 個 program
//   刮痕＝不透明度（墨黑、輪廓硬），光只在細芯與符文線上、而且很快冷卻；手機 uMob＝1：刮痕少一些、不畫符文刻度（同一支著色器）
const GND_GEO = new THREE.PlaneGeometry(2, 2).rotateX(-Math.PI / 2);
const GND_V = /* glsl */`varying vec2 vP; void main(){ vP=position.xz; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
const GND_F = /* glsl */`${NZ}
uniform float uA; uniform float uF; uniform float uSw; uniform float uSd; uniform float uMob; uniform float uGl; varying vec2 vP;
float lw(float d,float w,float aa){ return 1.-smoothstep(w-aa,w+aa,d); }
void main(){
  float r=length(vP); if(r>1.||uA<=0.) discard;
  float an=atan(vP.y,vP.x); float F=max(uF,.02), q=r/F;
  float n0=vn(vec3(cos(an)*2.,sin(an)*2.,uSd));
  float ph=an+uSw*log(max(r,.06));                                  // uSw＝0 放射、>0 螺旋
  float N=uMob>.5?30.:46.; float x=ph/6.2832*N+.5; float ci=floor(x); float fx=fract(x)-.5;
  float k0=h1(ci+uSd*7.), k1=h1(ci*1.7+uSd*3.+3.), k2=h1(ci*2.3+uSd*5.+5.), k3=h1(ci*3.1+uSd*11.+7.);
  float d=abs(fx-(k0-.5)*.55)/N*6.2832*r;                            // 到這一格刮痕中線的距離
  float r0=.12+.5*k1, r1=min(r0+.2+.55*k2,1.02);
  float s=clamp((q-r0)/(r1-r0),0.,1.); float on=step(r0,q)*step(q,r1)*step(.22,k3);
  float w=(.0035+.009*k3)*pow(sin(3.1416*s),.6);                     // 兩頭尖、中間寬的刃痕
  float aa=fwidth(d)+1e-4;
  float sc=lw(d,w,aa)*on, core=lw(d,w*.3,aa)*on*step(.42,k0), rim=max(lw(d,w*2.2,aa)-lw(d,w*1.1,aa),0.)*on;   // rim：刮痕兩側被翻起的淡灰邊（暗地面上讀得出輪廓）
  // 淡淡的符文圈：兩條細線＋中間一格一格的刻痕（前緣掃過才出現）
  float aR=fwidth(r)+1e-4, rv=smoothstep(.9,.97,F);
  float rg=max(lw(abs(r-.84),.0035,aR),lw(abs(r-.9),.0025,aR))*rv, tk=0.;
  if(uMob<.5){ float u=an/6.2832*56.; float cj=floor(u), fu=fract(u); float dd=min(fu,1.-fu)/56.*6.2832*r;
    tk=lw(dd,.0035,fwidth(dd)+1e-4)*step(.845,r)*step(r,.895)*step(.45,h1(cj+uSd*13.))*rv;
    float m=step(.857,r)*step(r,.883)*step(.7,h1(cj*1.9+uSd)); tk=max(tk,m*lw(abs(fu-.5),.18,fwidth(fu)+1e-4)*.8*rv); }
  float wash=.1*smoothstep(1.,.35,q)*smoothstep(F*(.92+.1*n0)+.01,F*(.92+.1*n0)-.01,r);   // 一層很淡的墨色（輪廓是硬邊）
  vec3 c=WCOL*(core*1.2*uGl+(rg+tk)*(.12+.5*uGl))+vec3(.5,.55,.53)*rim*.1;
  float a=min(sc*.72+core*.2*uGl+(rg+tk)*.32+wash,.85);
  gl_FragColor=vec4(knee(c)*uA,a*uA); }`;
function ground(parent, { sw = 0, sd = 0, mob = false, ro = 0 } = {}) {
  const u = { uA: U(0), uF: U(0.1), uSw: U(sw), uSd: U(sd), uMob: U(mob ? 1 : 0), uGl: U(1) };
  const m = mesh(GND_GEO, mat(GND_V, GND_F, u, { polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }), ro, parent);
  m.position.y = 0.015; m.visible = false;
  return { u, m, set(R, a, f, gl) { m.scale.set(R, 1, R); u.uA.value = a; u.uF.value = f; u.uGl.value = gl; m.visible = a > 0.003; } };
}

// ================================================================ 3. 命中爆炸（約 0.5 秒）：兩道彎月斬弧旋開＋黑碎片往外炸（速度拉長）＋捲曲的細光絲＋短促小閃光＋亮灰燼
export function createExplosion(opts = {}) { return fxMake('boom', opts, buildExplosion); }
function buildExplosion(mob) {
  const inner = new THREE.Group(); let obj = inner, opts = {}, D = 0.5;
  const PU = { uP: U(0), uPr: U(2) };
  const pl = new THREE.Group(); inner.add(pl);
  const bt = new THREE.Group(); bt.rotation.set(0.5, 0.2, 0); pl.add(bt);
  const BU = bladeU({ uRev: U(0), uSd: U(1.3), uGhost: U(0.1) });
  const bm = mesh(ringBlades(crescentGeo(0.56, 0.75, 0.09, 0.4, mob ? 18 : 32, mob ? 2 : 3, 1.0, 0.2, 10), 2, 0.56), bladeMat(BU), 6, bt);
  const curl = ribbons(inner, { n: mob ? 6 : 12, seg: mob ? 14 : 22, seed: 43, ro: 4, bright: 1.25, occ: 0.45, len: 6, flow: 5, uniforms: PU,
    curve: /* glsl */`uniform float uP;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float z=h1(sd*3.)*2.-1.; float ph0=h1(sd*5.)*6.283; vec3 d=vec3(sqrt(1.-z*z)*cos(ph0),z*.7,sqrt(1.-z*z)*sin(ph0));
  vec3 t1=normalize(cross(d,vec3(.3,.8,.5))); float E=(1.-pow(1.-uP,2.5))*1.25;
  float r=E*(.25+.75*s); float th=(1.-s)*1.6*(.6+.8*h1(sd*7.));
  w=.0055*(1.-s)+.0015; a=smoothstep(0.,.25,s)*smoothstep(1.,.75,s)*smoothstep(0.,.05,uP)*(1.-smoothstep(.4,1.,uP))*1.3; return (d*cos(th)+t1*sin(th))*r; }` });
  const coil = ribbons(inner, { n: mob ? 5 : 9, seg: mob ? 22 : 36, seed: 41, ro: 4, bright: 1.3, occ: 0.45, len: 9, flow: 6, uniforms: PU,
    curve: /* glsl */`uniform float uP;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float E=1.-pow(1.-uP,2.4); float th=sd*6.283+s*(7.+3.*h1(sd*5.))-uT*12.;
  float r=mix(.05,.5,s)*(.55+.6*E)*(.8+.4*h1(sd*7.)); float y=mix(.4,-.3,s)-.12*E+.05;
  w=.006*(1.-s*.4)+.0018; a=smoothstep(0.,.1,s)*smoothstep(1.,.7,s)*smoothstep(0.,.05,uP)*(1.-smoothstep(.45,1.,uP))*1.4; return vec3(cos(th)*r,y,sin(th)*r); }` });
  const sh = shards(inner, { n: mob ? 20 : 40, seed: 47, ro: 5, str: 0.18, uniforms: PU,
    glsl: /* glsl */`void shardP(float id,vec4 r,float o,out vec3 pos,out float sz,out float a){
  float p=clamp(uP+o*uPr,0.,1.); float z=r.y*2.-1.; float ph=r.x*6.283; vec3 d=vec3(sqrt(1.-z*z)*cos(ph),z*.75,sqrt(1.-z*z)*sin(ph));
  float E=1.-pow(1.-p,2.6); pos=d*(.05+1.2*E*(.45+.55*r.z))+vec3(0.,-.35*p*p,0.);
  sz=.045+.07*r.w*r.w; a=smoothstep(0.,.03,p)*(1.-smoothstep(.55,1.,p)); }` });
  const ash = puffs(inner, { n: mob ? 18 : 40, seed: 48, ro: 3, mode: 2, col: ASH, em: 0.95, occ: 0.55, uniforms: PU,
    glsl: /* glsl */`uniform float uP;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float z=r.y*2.-1.; float ph=r.x*6.283; vec3 d=vec3(sqrt(1.-z*z)*cos(ph),z*.7,sqrt(1.-z*z)*sin(ph));
  float E=1.-pow(1.-uP,1.8); pos=d*(.08+1.3*E*(.3+.7*r.z))+vec3(0.,-.3*uP*uP,0.); sz=.006+.009*r.w; a=smoothstep(0.,.05,uP)*(1.-smoothstep(.55,1.,uP)); }` });
  const flash = puffs(inner, { n: 1, seed: 46, ro: 8, mode: 1, col: [0.75, 0.95, 0.88], em: 1.3, occ: 0.12, uniforms: PU,
    glsl: /* glsl */`uniform float uP;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){ pos=vec3(0.); sz=.22+.45*uP; a=exp(-uP*18.); }` });
  const all = [curl, coil, sh, ash, flash, { u: BU }];
  return {
    inner,
    init(o, op) { obj = o; opts = op; D = op.duration ?? 0.5; PU.uPr.value = 1 / D; obj.scale.setScalar(op.scale ?? 1); faceTo(pl, op.normal || (op.dir ? _v.copy(op.dir).negate() : null)); },
    update(t) {
      const p = clamp01(t / D); autoNear(obj, opts);
      setT(all, t); PU.uP.value = p;
      BU.uRev.value = 1.1 * sstep(0, 0.32, p); BU.uA.value = 1 - sstep(0.5, 0.95, p);
      bt.rotation.z = 0.6 + 2.2 * (1 - Math.pow(1 - p, 2)); bt.scale.setScalar(0.75 + 0.55 * (1 - Math.pow(1 - p, 2)));
      bm.visible = BU.uA.value > 0;
      flash.meshes[0].visible = p < 0.42;
      return t < D;
    },
  };
}

// ---------------------------------------------------------------- 環形光絲（繞一圈、慢慢翻捲的細光絲；nova 和天降落地用）
function ringFil(parent, { mob, ro = 3, sd = 0, w = 3, roll = 4, nRib = 24 }) {
  const u = { uR: U(1), ur: U(0.3), uH: U(1.3), uLift: U(0.85), uA: U(1), uW: U(w), uRoll: U(roll) };
  const rb = ribbons(parent, { n: mob ? Math.ceil(nRib * 0.5) : nRib, seg: mob ? 12 : 16, seed: 91 + sd, ro, bright: 1.3, occ: 0.5, len: 5, flow: 6, uniforms: u,
    curve: /* glsl */`uniform float uR; uniform float ur; uniform float uH; uniform float uLift; uniform float uA; uniform float uW; uniform float uRoll;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float ph=sd*6.283+uT*uW*(.8+.4*h1(sd*3.))+s*(1.2+1.3*h1(sd*5.));
  float ps=h1(sd*7.)*6.283+s*(.6+.8*h1(sd*11.))+uT*uRoll*.25;
  float k=1.+.18*(h1(sd*13.)-.3); float rx=ur*k, ry=ur*uH*k; vec3 c=vec3(cos(ph),0.,sin(ph));
  w=(.005+.008*h1(sd*17.))*(.6+uR*.3)*(1.-abs(s-.5)); a=sin(3.1416*s)*uA*(.7+.6*h1(sd*19.))*1.5;
  return c*(uR+rx*cos(ps))+vec3(0.,ry*sin(ps)+ry*uLift,0.); }` });
  rb.u = Object.assign(rb.u, u); return rb;
}

// ================================================================ 4. 大範圍爆發（約 1 秒）：地面符文陣往外擴＋四片彎月刃貼地繞圈掃開＋環形光絲＋黑碎片往外甩
export function createNova(opts = {}) { return fxMake('nova', opts, buildNova); }
function buildNova(mob) {
  const inner = new THREE.Group(); let obj = inner, opts = {}, D = 1;
  const g = new THREE.Group(); inner.add(g);
  const PU = { uP: U(0), uPr: U(1), uRR: U(0.3) };
  const RU = runeU({ uRev: U(0) });
  const rg = new THREE.Group(); rg.position.y = 0.02; g.add(rg);
  const rune = mesh(runeGeo([{ ri: 0.86, ro: 1.0, n: 26, sd: 0.4 }, { ri: 0.6, ro: 0.64, n: 0, sd: 0.9 }, { ri: 0, ro: 0.34, n: -1, sd: 0.2 }], mob ? 64 : 96, 'xz'), runeMat(RU), 3, rg);
  const bg = new THREE.Group(); bg.rotation.x = -Math.PI / 2; g.add(bg);
  const BU = bladeU({ uSd: U(3.3), uRev: U(0), uGhost: U(0.15) });
  const bm = mesh(ringBlades(crescentGeo(1, 0.36, 0.075, 0.4, mob ? 16 : 30, mob ? 2 : 3, 0.9, 0.05, 9), mob ? 3 : 4, 1, 0, -1.0), bladeMat(BU), 6, bg);
  const ring = ringFil(g, { mob, ro: 4, sd: 0, w: 2.6, roll: 5, nRib: 22 });
  const sh = shards(g, { n: mob ? 20 : 40, seed: 53, ro: 5, str: 0.12, uniforms: PU,
    glsl: /* glsl */`uniform float uRR;
void shardP(float id,vec4 r,float o,out vec3 pos,out float sz,out float a){
  float p=clamp(uP+o*uPr,0.,1.); float E=1.-pow(1.-p,3.); float th=r.x*6.283+(uT+o)*(1.2+.8*r.y);
  float rad=(.25+2.2*E)*(.82+.3*r.z); float tt=p*.9;
  pos=vec3(cos(th)*rad,max(0.,(.8+1.6*r.y)*tt-2.4*tt*tt)+.04,sin(th)*rad); sz=.04+.06*r.w*r.w; a=smoothstep(0.,.05,p)*(1.-smoothstep(.7,1.,p)); }` });
  const ash = puffs(g, { n: mob ? 24 : 54, seed: 54, ro: 2, mode: 2, col: ASH, em: 0.95, occ: 0.55, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*(2.+2.*r.y); float rad=uRR*(.8+.45*r.z); pos=vec3(cos(th)*rad,(.04+1.1*r.y*r.y)*(.3+uP)*.8,sin(th)*rad);
  sz=.007+.01*r.w; a=smoothstep(0.,.08,uP)*(1.-smoothstep(.6,1.,uP)); }` });
  const flash = puffs(g, { n: 1, seed: 56, ro: 9, mode: 1, col: [0.75, 0.95, 0.88], em: 1.2, occ: 0.1, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){ pos=vec3(0.,.25,0.); sz=.35+.9*uP; a=exp(-uP*12.); }` });
  const gd = ground(g, { sd: 2.3, mob });   // 地面：彎月刃掃過的硬邊放射刮痕＋淡符文圈
  const all = [ring, sh, ash, flash, { u: RU }, { u: BU }];
  return {
    inner,
    init(o, op) { obj = o; opts = op; D = op.duration ?? 1; PU.uPr.value = 1 / D; obj.scale.setScalar(op.scale ?? 1); upTo(g, op.normal); },
    update(t) {
      const p = clamp01(t / D), e = 1 - Math.pow(1 - p, 3); autoNear(obj, opts);
      setT(all, t); PU.uP.value = p;
      const R = 0.25 + 2.2 * e; PU.uRR.value = R;
      const fade = sstep(0, 0.05, p) * (1 - sstep(0.55, 1, p));
      rg.scale.setScalar(R); RU.uRev.value = 1.05 * sstep(0, 0.22, p); RU.uA.value = 1 - sstep(0.6, 1, p); RU.uRot.value = -0.15 * t;
      bg.scale.setScalar(R * 1.02); bg.rotation.z = -1.8 * e; bg.position.y = 0.04 + 0.1 * (1 - e);
      BU.uRev.value = 1.1 * sstep(0, 0.2, p); BU.uA.value = 1 - sstep(0.5, 0.9, p); bm.visible = BU.uA.value > 0;
      ring.u.uR.value = R * 0.95; ring.u.ur.value = 0.1 + 0.18 * e; ring.u.uA.value = fade; ring.u.uH.value = 1.6;
      flash.meshes[0].visible = p < 0.5;
      gd.set(2.5, sstep(0, 0.06, p) * (1 - sstep(0.72, 1, p)), R / 2.5, 0.25 + 0.75 * (1 - sstep(0.25, 0.8, p)));
      return t < D;
    },
  };
}

// ================================================================ 5. 元素柱（2 秒，高約 3）：龍捲柱——編成辮子的細光絲螺旋＋薄薄的墨色氣流殼＋沿螺旋往上甩的黑碎片＋地面符文圈
const FUN = /* glsl */`
uniform float uHt; uniform float uRw;
float funR(float h){ return uRw*(.12+.78*pow(h,1.3)); }
vec2 funO(float h){ return vec2(sin(h*3.1-uT*2.1),cos(h*2.6-uT*1.7))*.16*h; }`;
const FUN_V = /* glsl */`${NZ}
uniform float uT; uniform float uK; ${FUN}
varying vec3 vN; varying vec3 vV; varying float vH; varying float vPh; varying float vZ; varying float vZc;
void main(){ float h=position.y+.5; float ph=atan(position.z,position.x);
  float r=funR(h)*uK*(1.+.06*sin(ph*3.+h*9.-uT*6.)); vec2 o=funO(h);
  vec3 p=vec3(cos(ph)*r+o.x,h*uHt,sin(ph)*r+o.y);
  vec3 n=normalize(vec3(cos(ph),-.35,sin(ph)));
  vec4 mv=modelViewMatrix*vec4(p,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*n); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); vH=h; vPh=ph; gl_Position=projectionMatrix*mv; }`;
const FUN_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uW; uniform float uSd; uniform float uHt;
varying vec3 vN; varying vec3 vV; varying float vH; varying float vPh;
void main(){ float h=vH;
  float env=smoothstep(0.,.07,h)*smoothstep(1.,.78,h); if(uA*env<=0.) discard;
  float a=vPh-uT*uW*(1.25-.45*h)+h*2.2;
  vec3 g=vec3(cos(a)*.8,sin(a)*.8,h*uHt*4.5-uT*2.5+uSd); float rr=rid(vn(g)); float e=pow(rr,34.); float o=pow(rr,3.);
  if(uOc>0.){ g=vec3(cos(a)*1.7,sin(a)*1.7,h*uHt*9.-uT*4.+uSd+5.); rr=rid(vn(g)); e+=.6*qmix(.05,pow(rr,40.)); o+=.3*qmix(o*.4,pow(rr,3.)); } else { e+=.03; o*=1.12; }
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.2),3.)*.4;
  float k=uA*env*edge;
  vec3 c=WCOL*min(e*k*.5,.06);   // 殼只當墨色底＋極淡的紋，亮的交給光絲（亮背景不會變成一層乳白霧）
  gl_FragColor=vec4(knee(c),clamp((o*.34+.05)*k,0.,.7)); }`;
export function createPillar(opts = {}) { return fxMake('pillar', opts, buildPillar); }
function buildPillar(mob) {
  const inner = new THREE.Group(); let obj = inner, opts = {}, D = 2, H = 3;
  const FU = { uT: U(0), uHt: U(0.01), uRw: U(1) };
  const geo = new THREE.CylinderGeometry(1, 1, 1, mob ? 18 : 26, mob ? 8 : 11, true);
  const LU = Object.assign({ uK: U(0.9), uA: U(1), uW: U(3.6), uSd: U(0) }, FU);
  mesh(geo, mat(FUN_V, FUN_F, LU, { side: THREE.BackSide }), 1, inner);
  mesh(geo, mat(FUN_V, FUN_F, LU, { side: THREE.FrontSide }), 8, inner);
  const PU = Object.assign({ uP: U(0), uPr: U(0.5), uA: U(1) }, FU);
  const hel = ribbons(inner, { n: mob ? 10 : 20, seg: mob ? 18 : 30, seed: 61, ro: 4, bright: 1.35, occ: 0.5, len: 7, flow: 5, uniforms: PU,
    curve: /* glsl */`uniform float uP; uniform float uA; ${FUN}
vec3 curve(float s,float id,float sd,out float w,out float a){
  float h0=h1(sd*3.)*.4; float h=h0+s*(.5+.15*h1(sd*5.)); float th=sd*6.283+h*(7.+3.*h1(sd*11.))-uT*(6.+2.*h1(sd*7.));
  float r=funR(h)*(.75+.45*h1(sd*9.)); vec2 o=funO(h);
  w=.005*(1.-abs(s-.5))+.0018; a=sin(3.1416*s)*uA*1.3; return vec3(cos(th)*r+o.x,h*uHt,sin(th)*r+o.y); }` });
  const sh = shards(inner, { n: mob ? 18 : 36, seed: 65, ro: 6, str: 0.06, uniforms: PU,
    glsl: /* glsl */`uniform float uA; ${FUN}
void shardP(float id,vec4 r,float o,out vec3 pos,out float sz,out float a){
  float t=uT+o; float h=fract(r.x+t*(.2+.16*r.w)); float th=r.y*6.283+t*(4.+2.*r.z)+h*6.; float rad=funR(h)*(1.1+.4*r.z)+.06; vec2 of=funO(h);
  pos=vec3(cos(th)*rad+of.x,h*uHt,sin(th)*rad+of.y); sz=(.035+.05*r.w*r.w)*(.6+.6*h); a=uA*smoothstep(0.,.08,h)*smoothstep(1.,.85,h); }` });
  const ash = puffs(inner, { n: mob ? 30 : 70, seed: 64, ro: 3, mode: 2, col: ASH, em: 0.95, occ: 0.55, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${FUN}
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float h=fract(r.x+uT*(.25+.2*r.w)); float th=r.y*6.283+uT*(4.+2.*r.z)+h*6.; float rad=funR(h)*(1.+.5*r.z)+.04; vec2 o=funO(h);
  pos=vec3(cos(th)*rad+o.x,h*uHt,sin(th)*rad+o.y); sz=.006+.009*r.w; a=uA*smoothstep(0.,.1,h)*smoothstep(1.,.75,h); }` });
  const RU = runeU({ uRev: U(0) });
  const rune = mesh(runeGeo([{ ri: 0.62, ro: 0.82, n: 16, sd: 0.6 }, { ri: 0.98, ro: 1.02, n: 0, sd: 0.1 }], mob ? 56 : 80, 'xz'), runeMat(RU), 2, inner); rune.position.y = 0.02;
  const gd = ground(inner, { sw: 1.4, sd: 4.1, mob });   // 地面：龍捲柱底下的螺旋刮痕＋淡符文圈
  const all = [hel, sh, ash, { u: RU }, { u: LU }];
  return {
    inner,
    init(o, op) { obj = o; opts = op; D = op.duration ?? 2; H = op.height ?? 3; PU.uPr.value = 1 / D; obj.scale.setScalar(op.scale ?? 1); },
    update(t) {
      const p = clamp01(t / D); setT(all, t); PU.uP.value = p; autoNear(obj, opts);
      FU.uHt.value = H * Math.max(0.02, sstep(0, 0.35 / D, p) * (0.85 + 0.15 * sstep(0, 1, p)));
      const out = 1 - sstep(0.8, 1, p); FU.uRw.value = 1 + 0.35 * sstep(0.75, 1, p);
      LU.uA.value = 0.85 * out * sstep(0, 0.05, p); PU.uA.value = out;
      RU.uRev.value = 1.05 * sstep(0, 0.25, p); RU.uA.value = out; RU.uRot.value = 0.12 * t; rune.scale.setScalar(FU.uRw.value);
      gd.set(1.35 * FU.uRw.value, sstep(0, 0.1, p) * (1 - sstep(0.75, 1, p)), 0.3 + 0.7 * sstep(0, 0.4, p), 0.35 + 0.65 * out);
      return t < D;
    },
  };
}

// ================================================================ 6. 漩渦（2.8 秒）：墨色螺旋盤上一條條細亮光絲往中心吸＋黑碎片沿螺旋被吸入＋外圈符文環，最後塌縮爆開
const DISK_V = /* glsl */`uniform float uT; uniform float uDep; uniform float uNear; varying vec2 vQ; varying float vZ; varying float vZc; varying float vNf;
void main(){ vec3 p=position; float r=length(p.xy); p.z=-uDep*exp(-r*1.8); vQ=position.xy;
  vec4 mv=modelViewMatrix*vec4(p,1.); vZ=mv.z; vNf=uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)):1.; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z; gl_Position=projectionMatrix*mv; }`;
const DISK_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uI; uniform float uSd; uniform float uRmax; varying vec2 vQ; varying float vNf;
float strands(float r,float an,float K,float A,float B,float sd,float ex,out float wide){
  float ph=an+K*log(max(r,.04))+uT*(1.3+1.5/(r+.3))+.25*vn(vec3(vQ*1.6+sd,uT*.3));
  float rr=rid(vn(vec3(cos(ph)*A,sin(ph)*A,r*B+sd))); wide=pow(rr,3.); return pow(rr,ex); }
void main(){ float r=length(vQ)/uRmax*1.7; float an=atan(vQ.y,vQ.x);
  float K=2.1, w, E=0., Oc=0.;
  float env=smoothstep(1.7,1.05,r)*smoothstep(.1,.4,r);
  float hole=smoothstep(.45,.05,r);
  if(env<=0.){ gl_FragColor=vec4(vec3(0.),clamp(hole*.7*uA*vNf,0.,.85)); return; }
  E+=strands(r,an,K,5.,1.,uSd,24.,w); Oc+=w*.6;
  E+=.9*strands(r,an,K*1.04,9.,1.6,uSd+7.,30.,w); Oc+=w*.4;
  float E3=.035,O3=.3;
  if(uOc>0.){ float s3=strands(r,an,K*.96,16.,2.3,uSd+13.,34.,w); E+=.7*qmix(E3,s3); Oc+=qmix(O3,w)*.25; } else { E+=.7*E3; Oc+=O3*.25; }
  float arm=.5+.5*cos(2.*(an+K*log(max(r,.04))+uT*1.6)); arm=mix(.35,1.,arm);
  float k=uA*env*arm*(.8+uI*.7)*vNf;
  vec3 c=mix(WCOL,vec3(1.),clamp(E*.4,0.,1.))*min(E*k*1.3,1.)*.85;
  float o=clamp(Oc*.45*k+.05*k+hole*.7*uA*vNf,0.,.85);
  gl_FragColor=vec4(knee(c),o); }`;
export function createVortex(opts = {}) { return fxMake('vortex', opts, buildVortex); }
function buildVortex(mob) {
  const inner = new THREE.Group(); let obj = inner, opts = {}, D = 2.8, TC = D - 0.5;
  const pl = new THREE.Group(); inner.add(pl);
  const sw = new THREE.Group(); pl.add(sw);
  const dGeo = new THREE.RingGeometry(0.04, 1.75, mob ? 40 : 56, mob ? 5 : 6);
  const disks = [];
  for (const [z, sd, a, dep, ro] of [[0, 0, 1, 0.9, 3], [0.15, 5.3, 0.55, 0.6, 4]]) {
    const u = { uT: U(0), uA: U(a), uI: U(0), uSd: U(sd), uRmax: U(1.75), uDep: U(dep), uNear: U(0) }; u.a0 = a;
    const m = mesh(dGeo, mat(DISK_V, DISK_F, u, { side: THREE.DoubleSide }), ro, sw); m.position.z = z; disks.push(u);
  }
  const PU = { uP: U(0), uPr: U(1), uA: U(1) };
  const SPIRAL = /* glsl */`vec3 spi(float r,float th,float zz){ return vec3(cos(th)*r,sin(th)*r,-.9*exp(-r*1.8)+zz*r*.3); }`;
  const inflow = ribbons(sw, { n: mob ? 10 : 20, seg: mob ? 16 : 24, seed: 71, ro: 5, bright: 1.3, occ: 0.45, len: 8, flow: -6, uniforms: PU,
    curve: /* glsl */`uniform float uP; uniform float uA; ${SPIRAL}
vec3 curve(float s,float id,float sd,out float w,out float a){
  float ph=fract(uT*(.35+.2*h1(sd*3.))+sd);
  float r0=1.9-1.5*ph; float r=r0*(1.-s*.55); float th=sd*6.283+uT*1.5+log(1./max(r,.1))*2.6+s*.3;
  w=(.006*r0+.0015)*(1.-s*.3); a=sin(3.1416*s)*sin(3.1416*ph)*uA*1.3; return spi(r,th,h1(sd*7.)*2.-1.); }` });
  const sh = shards(sw, { n: mob ? 16 : 34, seed: 75, ro: 6, str: 0.05, uniforms: PU,
    glsl: /* glsl */`uniform float uA; ${SPIRAL}
void shardP(float id,vec4 r,float o,out vec3 pos,out float sz,out float a){
  float t=uT+o; float ph=fract(t*(.2+.15*r.w)+r.x); float rad=1.95*pow(1.-ph,.7)+.05; float th=r.y*6.283+t*1.+log(1./rad)*2.6;
  pos=spi(rad,th,r.z*2.-1.); sz=(.03+.05*r.w*r.w)*min(1.,rad*1.2); a=uA*smoothstep(0.,.1,ph)*smoothstep(1.,.9,ph); }` });
  const ash = puffs(sw, { n: mob ? 24 : 60, seed: 73, ro: 7, mode: 2, col: ASH, em: 0.95, occ: 0.55, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${SPIRAL}
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.25+.2*r.w)+r.x); float rad=1.9*pow(1.-ph,.8)+.06; float th=r.y*6.283+uT*1.2+log(1./rad)*2.6;
  pos=spi(rad,th,r.z*2.-1.); sz=(.006+.009*r.w)*(.5+.5*rad); a=uA*smoothstep(0.,.15,ph)*smoothstep(1.,.85,ph); }` });
  const RU = runeU({ uRev: U(0) });
  mesh(runeGeo([{ ri: 1.62, ro: 1.8, n: 30, sd: 0.8 }, { ri: 1.86, ro: 1.9, n: 0, sd: 0.3 }], mob ? 72 : 112), runeMat(RU), 2, sw);
  const core = puffs(pl, { n: 1, seed: 77, ro: 9, mode: 1, col: [0.72, 0.95, 0.86], em: 1.1, occ: 0.15, uniforms: { uS: U(0.2), uG: U(0) },
    glsl: /* glsl */`uniform float uS; uniform float uG;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){ pos=vec3(0.,0.,-.6); sz=uS; a=uG; }` });
  const gd = ground(inner, { sw: 1.8, sd: 6.7, mob }); let gR = 1.8;   // 地面：被吸進去的螺旋刮痕（不跟著盤面轉，永遠平躺在地上）
  const all = [inflow, sh, ash, core, { u: RU }, ...disks.map((u) => ({ u }))];
  let boom = null;
  return {
    inner,
    init(o, op) { obj = o; opts = op; D = op.duration ?? 2.8; TC = D - 0.5; PU.uPr.value = 1 / TC; boom = null; obj.scale.setScalar(op.scale ?? 1); faceTo(pl, op.normal || (op.dir ? _v.copy(op.dir).negate() : null));
      // 盤面平躺（法線朝上）：痕跡就在盤面底下；盤面直立（遊戲裡面向鏡頭、森林會把底部抬到地面）：痕跡放在盤面最下緣（不低於原本的包圍盒 -1.9，抬高量不變）
      const n = op.normal || op.dir, flat = !n || Math.abs(n.y) > 0.7 * n.length(); gR = flat ? 1.8 : 1.4; gd.m.position.y = flat ? 0.015 : -1.885; },
    end() { if (boom) { boom.dispose(); pl.remove(boom.obj); boom = null; } },
    update(t, dt) {
      setT(all, t); const p = clamp01(t / TC); PU.uP.value = p; autoNear(obj, opts);
      gd.set(gR, sstep(0, 0.5, t) * (1 - sstep(D * 0.75, D, t)), 0.25 + 0.75 * sstep(0, 1.6, t), 0.5 + 0.5 * sstep(TC - 0.2, TC, t) * (1 - sstep(TC, D, t)));
      const intro = sstep(0, 0.35, t);
      const col = sstep(TC - 0.18, TC, t);
      sw.scale.setScalar(1 - 0.97 * col); sw.rotation.z = -col * 2.5;
      for (const u of disks) { u.uA.value = u.a0 * intro; u.uI.value = p * p; }
      PU.uA.value = intro;
      RU.uRev.value = 1.05 * sstep(0, 0.5, t); RU.uRot.value = -0.06 * t;
      core.u.uS.value = 0.08 + 0.3 * p * p + 1.0 * col * (1 - sstep(TC, TC + 0.08, t));
      core.u.uG.value = (0.25 + 0.6 * p * p) * intro * (t < TC + 0.05 ? 1 : 0);
      core.meshes[0].visible = core.u.uG.value > 0;
      if (t >= TC && !boom) { boom = createExplosion({ mobile: mob, scale: 1.5, duration: D - TC }); pl.add(boom.obj); }
      if (boom) boom.update(t - TC, dt);
      sw.visible = t < TC + 0.02;
      return t < D;
    },
  };
}

// ================================================================ 7. 天降：風壓錐（從斜上方砸下、一層層符文圈套著的墨色氣流錐＋往下鑽的光絲），落地地面符文陣擴開、黑碎片四濺
const COL_V = /* glsl */`uniform float uT; uniform float uL; uniform float uRw;
varying vec3 vN; varying vec3 vV; varying float vH; varying float vPh; varying float vZ; varying float vZc;
void main(){ float h=position.y+.5; float ph=atan(position.z,position.x);
  float r=uRw*(.75-.4*h)*(1.+.04*sin(ph*4.+h*12.+uT*10.));
  vec3 p=vec3(cos(ph)*r,h*uL,sin(ph)*r);
  vec4 mv=modelViewMatrix*vec4(p,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*vec3(cos(ph),0.,sin(ph))); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); vH=h; vPh=ph; gl_Position=projectionMatrix*mv; }`;
const COL_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uL; varying vec3 vN; varying vec3 vV; varying float vH; varying float vPh;
void main(){ float h=vH; float a=vPh+h*1.2-uT*2.;
  float env=smoothstep(0.,.05,h)*pow(1.-h,1.3); if(uA*env<=0.) discard;
  vec3 g=vec3(cos(a)*3.,sin(a)*3.,h*uL*.6+uT*7.); float rr=rid(vn(g)); float e=pow(rr,30.); float o=pow(rr,3.);
  if(uOc>0.){ g=vec3(cos(a)*6.5,sin(a)*6.5,h*uL*1.1+uT*11.+4.); rr=rid(vn(g)); e+=.6*qmix(.05,pow(rr,36.)); o+=.3*qmix(o*.1,pow(rr,3.)); } else { e+=.03; o*=1.03; }
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.2),3.5)*.45;
  float k=uA*env*edge;
  vec3 c=mix(WCOL,vec3(1.),clamp(e*.5,0.,1.))*min(e*k*1.6,.5);
  gl_FragColor=vec4(knee(c),clamp((o*.34+.08)*k,0.,.8)); }`;
export function createMeteor(opts = {}) { return fxMake('meteor', opts, buildMeteor); }
function buildMeteor(mob) {
  const inner = new THREE.Group(); let obj = inner, opts = {}, fx = null;
  const from = new THREE.Vector3(), to = new THREE.Vector3(), dir = new THREE.Vector3();
  let TF = 0.55; const TL = 0.75;
  const colG = new THREE.Group(); inner.add(colG);                  // +y＝往後（往天上）
  const CU = { uT: U(0), uL: U(6), uRw: U(1), uA: U(1) };
  const cGeo = new THREE.CylinderGeometry(1, 1, 1, mob ? 18 : 24, mob ? 6 : 8, true);
  mesh(cGeo, mat(COL_V, COL_F, CU, { side: THREE.BackSide }), 2, colG);
  mesh(cGeo, mat(COL_V, COL_F, CU, { side: THREE.FrontSide }), 6, colG);
  const LU = { uL: CU.uL, uA: CU.uA, uRw: CU.uRw };
  const lines = ribbons(colG, { n: mob ? 9 : 18, seg: mob ? 12 : 16, seed: 81, ro: 4, bright: 1.1, occ: 0.45, len: 5, flow: -12, uniforms: LU,
    curve: /* glsl */`uniform float uL; uniform float uA; uniform float uRw;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float h=s*(.55+.45*h1(sd*3.)); float th=sd*6.283+h*4.-uT*4.; float r=uRw*(.75-.4*h)*(.85+.35*h1(sd*5.));
  w=.008*(1.-h)+.002; a=smoothstep(0.,.04,s)*pow(1.-s,1.2)*uA*1.3; return vec3(cos(th)*r,h*uL,sin(th)*r); }` });
  // 套在氣流錐上的一圈圈符文環（隨錐長縮放）
  const rs = new THREE.Group(); colG.add(rs);
  const RS = runeU({ uBr: U(1.0) });
  const stack = []; for (const [h, n, sd] of [[0.06, 14, 0.1], [0.18, 0, 0.5], [0.32, 12, 0.9], [0.5, 0, 0.3]]) { const r = 0.75 - 0.4 * h; stack.push({ ri: r * 1.02, ro: r * 1.18, n, sd, z: h * 6 }); }
  mesh(runeGeo(stack, mob ? 40 : 64, 'xz'), runeMat(RS), 5, rs);
  // 落地
  const land = new THREE.Group(); land.visible = false; inner.add(land);
  const PU = { uP: U(0), uPr: U(1 / TL), uRR: U(0.3) };
  const GR = runeU({ uRev: U(0) }); const grg = new THREE.Group(); grg.position.y = 0.02; land.add(grg);
  mesh(runeGeo([{ ri: 0.86, ro: 1.0, n: 26, sd: 0.7 }, { ri: 0.56, ro: 0.6, n: 0, sd: 0.2 }, { ri: 0, ro: 0.34, n: -1, sd: 0.5 }], mob ? 64 : 96, 'xz'), runeMat(GR), 3, grg);
  const ring = ringFil(land, { mob, ro: 4, sd: 3, w: 3, roll: 6, nRib: 22 }); ring.u.uH.value = 1.4; ring.u.uLift.value = 0.9;
  const spray = ribbons(land, { n: mob ? 12 : 24, seg: mob ? 12 : 16, seed: 83, ro: 5, bright: 1.3, occ: 0.45, len: 6, flow: 8, uniforms: PU,
    curve: /* glsl */`uniform float uP; uniform float uRR;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float th=sd*6.283; vec3 d=vec3(cos(th),0.,sin(th)); float L=uRR*(.7+.6*h1(sd*3.));
  float x=.15+s*L*(.6+.4*s); float y=sin(min(s*1.2,1.)*3.1416*.5)*(.2+1.*h1(sd*5.))*(1.-.35*s)*uRR*.6+.03;
  vec3 t=vec3(-d.z,0.,d.x)*sin(s*3.+sd*9.)*.12*s;
  w=.008*(1.-s*.7)+.002; a=smoothstep(0.,.05,s)*pow(1.-s,1.2)*(1.-smoothstep(.5,1.,uP))*1.3; return d*x+t+vec3(0.,y,0.); }` });
  const sh = shards(land, { n: mob ? 18 : 36, seed: 87, ro: 6, str: 0.12, uniforms: PU,
    glsl: /* glsl */`void shardP(float id,vec4 r,float o,out vec3 pos,out float sz,out float a){
  float p=clamp(uP+o*uPr,0.,1.); float th=r.x*6.283; float tt=p*.75; float rad=.1+tt*(1.6+2.6*r.z);
  pos=vec3(cos(th)*rad,max(0.,(1.2+3.*r.y)*tt-5.*tt*tt)+.03,sin(th)*rad); sz=.04+.07*r.w*r.w; a=smoothstep(0.,.03,p)*(1.-smoothstep(.75,1.,p)); }` });
  const ash = puffs(land, { n: mob ? 30 : 70, seed: 86, ro: 7, mode: 2, col: ASH, em: 0.95, occ: 0.55, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283; float tt=uP*.75; float rad=tt*(2.+3.*r.z); pos=vec3(cos(th)*rad,max(0.,(1.+2.5*r.y)*tt-4.*tt*tt)+.02,sin(th)*rad);
  sz=.006+.009*r.w; a=(1.-smoothstep(.6,1.,uP)); }` });
  const gd = ground(land, { sd: 8.9, mob });   // 地面：落地炸開的硬邊放射刮痕＋淡符文圈
  const all = [lines, ring, spray, sh, ash, { u: RS }, { u: GR }];
  const pos = new THREE.Vector3();
  const init = (o, op, h) => {
    obj = o; opts = op; fx = h; obj.scale.setScalar(op.scale ?? 1);
    from.copy(op.from || pos.set(-1.3, 5.5, 0)); to.copy(op.to || pos.set(0, 0, 0)); TF = op.fallTime ?? 0.55;
    dir.copy(to).sub(from).normalize(); colG.quaternion.setFromUnitVectors(_Y, pos.copy(dir).negate()); land.position.copy(to);
    h.landed = false; h.impactPos = to.clone();
  };
  const update = (t, dt) => {
    setT(all, t); CU.uT.value = t; autoNear(obj, opts);
    const f = clamp01(t / TF), e = f * f * (1.6 - 0.6 * f);
    pos.copy(from).lerp(to, Math.min(1, e));
    colG.position.copy(pos);
    const tl = t - TF;
    if (tl >= 0 && !fx.landed) { fx.landed = true; land.visible = true; if (opts.onLand) opts.onLand(to.clone()); }
    CU.uL.value = 6 * (tl > 0 ? Math.max(0, 1 - tl / 0.22) : sstep(0, 0.12, t)) + 0.001;
    CU.uA.value = tl > 0 ? 1 - sstep(0, 0.22, tl) : 1;
    rs.scale.y = CU.uL.value / 6; RS.uA.value = CU.uA.value; RS.uRot.value = t * 0.5;
    colG.visible = CU.uA.value > 0;
    if (fx.landed) {
      const p = clamp01(tl / TL), ee = 1 - Math.pow(1 - p, 3); PU.uP.value = p; PU.uRR.value = 0.3 + 2.3 * ee;
      grg.scale.setScalar(0.4 + 2.1 * ee); GR.uRev.value = 1.05 * sstep(0, 0.2, p); GR.uA.value = 1 - sstep(0.6, 1, p); GR.uRot.value = 0.2 * tl;
      ring.u.uR.value = 0.3 + 2.1 * ee; ring.u.ur.value = 0.1 + 0.16 * ee; ring.u.uA.value = sstep(0, 0.05, p) * (1 - sstep(0.45, 1, p));
      gd.set(2.7, sstep(0, 0.05, p) * (1 - sstep(0.72, 1, p)), (0.3 + 2.3 * ee) / 2.7, 0.25 + 0.75 * (1 - sstep(0.2, 0.8, p)));
    }
    return t < TF + TL;
  };
  return { inner, init, update };
}

export const WIND_SHARED = { NZ, mat, mesh, halves, ribbons, rocks, puffs, U, rng, sstep, clamp01, ORB_V, ORB_F, RING_F, SURF_V, HALF_F, HALF_T };
