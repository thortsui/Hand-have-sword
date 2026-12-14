// fx2（2 號：暗黑符文版）土系：照 assets/concept/fx-v1/fx2-05-earth.jpg 重做——
//   黑色玄武岩（平面切削的稜角、濕亮的硬邊高光）、刃狀岩片與碎片、琥珀色符文縫（Voronoi 岩板邊界）＋每塊岩板上的幾何符文刻線、
//   細亮的琥珀光絲與餘燼、暗灰的灰燼塵；發光克制、輪廓俐落。不畫地表（招式不影響地表），破土處的光只畫在岩刃本身。
//   介面、大小、生命長度跟 classic 相同（從 classic 複製來重寫）。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { PALS, glsl3 } from '../fxpalette.js'; const EL2 = PALS.fx2;   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js 的 PALS.fx2（快速版特效選這個風格時也讀同一張），數值跟原本寫死的一樣

const V3 = THREE.Vector3;
const TAU = Math.PI * 2;

// ───────────── JS 端：亂數、雜訊 ─────────────
function mulberry32(a) {
  const f = function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  f.st = v => v === undefined ? a : (a = v);   // 效能：讀／寫亂數目前的狀態（重用快取的幾何時，把亂數直接跳到「當初算完那批幾何之後」的狀態）
  return f;
}
function hash3(x, y, z) { const h = Math.sin(x * 127.1 + y * 311.7 + z * 74.7) * 43758.5453; return h - Math.floor(h); }
function vnoise(x, y, z) {
  const ix = Math.floor(x), iy = Math.floor(y), iz = Math.floor(z);
  let fx = x - ix, fy = y - iy, fz = z - iz; fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy); fz = fz * fz * (3 - 2 * fz);
  const L = (a, b, t) => a + (b - a) * t, h = (a, b, c) => hash3(ix + a, iy + b, iz + c);
  return L(L(L(h(0, 0, 0), h(1, 0, 0), fx), L(h(0, 1, 0), h(1, 1, 0), fx), fy), L(L(h(0, 0, 1), h(1, 0, 1), fx), L(h(0, 1, 1), h(1, 1, 1), fx), fy), fz);
}
function fbm3(x, y, z, o = 3) { let s = 0, a = 0.5, n = 0; for (let i = 0; i < o; i++) { s += a * vnoise(x, y, z); n += a; x = x * 2.03 + 1.7; y = y * 2.03 + 3.1; z = z * 2.03 + 5.3; a *= 0.5; } return s / n; }
const clamp01 = x => x < 0 ? 0 : x > 1 ? 1 : x;
const smooth = (a, b, x) => { const t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const easeOutBack = x => { const c1 = 1.9, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); };
function randDir(R, out = new V3()) { const y = R() * 2 - 1, a = R() * TAU, r = Math.sqrt(1 - y * y); return out.set(Math.cos(a) * r, y, Math.sin(a) * r); }

// ───────────── 幾何：岩塊 ─────────────
// 二十面體 → 低頻雜訊鼓起 → 一堆平面切削（大塊平切面＝稜角）→ 每個三角形依「屬於哪個切面」上不同深淺的灰
function rockGeo(o = {}) {
  const { detail = 2, seed = 1, size = [1, 1, 1], cuts = 10, cutMin = 0.66, cutVar = 0.14, rough = 0.3, freq = 1.3, soilY = null, base = EL2.EL[4].main, tintVar = 0.09, soilCol = null } = o;
  const g = new THREE.IcosahedronGeometry(0.5, detail);
  const R = mulberry32(seed * 7919 + 13), off = R() * 50;
  const pos = g.attributes.position, N = pos.count, v = new V3(), u = new V3();
  const planes = [];
  for (let i = 0; i < cuts; i++) {
    const n = randDir(R).clone();
    if (soilY !== null && n.y < -0.25) n.y = Math.abs(n.y) * 0.6;   // 底部是粗糙斷面，不切平
    n.normalize();
    planes.push({ n, d: 0.5 * (cutMin + cutVar * R()), tint: (R() - 0.5) * 2 * tintVar });
  }
  const pid = new Int16Array(N).fill(-1);
  for (let j = 0; j < N; j++) {
    u.fromBufferAttribute(pos, j).normalize();
    const r = 0.5 * (1 - rough * 0.5 + rough * fbm3(u.x * freq + off, u.y * freq, u.z * freq, 3));
    v.copy(u).multiplyScalar(r); v.x *= size[0]; v.y *= size[1]; v.z *= size[2];
    if (soilY !== null && v.y < soilY) {   // 底下黏著的土塊：往內收、表面坑坑疤疤
      const k = smooth(soilY, soilY - 0.35, v.y);
      v.x *= 1 - 0.2 * k; v.z *= 1 - 0.2 * k;
      const s = 1 + 0.22 * (fbm3(u.x * 5 + off, u.y * 5, u.z * 5, 2) - 0.5) * (0.4 + k);
      v.multiplyScalar(s); v.y -= 0.04 * k;
    }
    for (let k = 0; k < planes.length; k++) { const pl = planes[k], d = v.dot(pl.n); if (d > pl.d) { v.addScaledVector(pl.n, pl.d - d); pid[j] = k; } }
    pos.setXYZ(j, v.x, v.y, v.z);
  }
  const col = new Float32Array(N * 3);
  for (let f = 0; f < N; f += 3) {
    let t = 0;
    if (pid[f] >= 0 && pid[f] === pid[f + 1] && pid[f] === pid[f + 2]) t = planes[pid[f]].tint;
    else { const cx = (pos.getX(f) + pos.getX(f + 1) + pos.getX(f + 2)) / 3, cy = (pos.getY(f) + pos.getY(f + 1) + pos.getY(f + 2)) / 3, cz = (pos.getZ(f) + pos.getZ(f + 1) + pos.getZ(f + 2)) / 3; t = (vnoise(cx * 6 + off, cy * 6, cz * 6) - 0.5) * tintVar * 1.6; }
    const warm = (R() - 0.5) * 0.02;
    for (let k = 0; k < 3; k++) {
      const c = soilCol || base;
      col[(f + k) * 3] = c[0] + t + warm; col[(f + k) * 3 + 1] = c[1] + t; col[(f + k) * 3 + 2] = c[2] + t - warm;
    }
  }
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  g.computeVertexNormals();
  return g;
}
// 不規則稜柱：底在 y=0、頂在 y=h；頂端斷口不平（tip＝中心凸起），側面每個頂點半徑亂一點 → 玄武岩柱／破地板
function prismGeo(o = {}) {
  const { sides = 6, r = 0.3, h = 1, seed = 1, jit = 0.18, tip = 0.15, tilt = 0.1, hs = 3, taper = 0.1, base = [0.42, 0.415, 0.4], soilH = 0 } = o;
  const R = mulberry32(seed * 977 + 3), P = [], C = [], I = [];
  const rad = []; const a0 = R() * TAU; for (let i = 0; i < sides; i++) rad.push({ a: a0 + (i + (R() - 0.5) * 0.5) / sides * TAU, r: r * (1 - jit / 2 + jit * R()) });
  const tops = rad.map(() => (R() - 0.5) * tilt * 2);
  const tint = () => (R() - 0.5) * 0.06;
  const push = (x, y, z, t) => { P.push(x, y, z); const k = y < soilH ? 0.62 : 1; C.push((base[0] + t) * k * (y < soilH ? 1.05 : 1), (base[1] + t) * k * (y < soilH ? 0.92 : 1), (base[2] + t) * k * (y < soilH ? 0.8 : 1)); return P.length / 3 - 1; };
  for (let i = 0; i < sides; i++) {   // 每一面獨立頂點（平面切面、每面深淺不同）
    const j = (i + 1) % sides, t = tint(), A = rad[i], B = rad[j];
    let prev = null;
    for (let k = 0; k <= hs; k++) {
      const f = k / hs, sc = 1 - taper * f;
      const ya = h * f + (k === hs ? tops[i] : 0), yb = h * f + (k === hs ? tops[j] : 0);
      const a = push(Math.cos(A.a) * A.r * sc, ya, Math.sin(A.a) * A.r * sc, t), b = push(Math.cos(B.a) * B.r * sc, yb, Math.sin(B.a) * B.r * sc, t);
      if (prev) I.push(prev[0], a, prev[1], prev[1], a, b);
      prev = [a, b];
    }
  }
  const tc = push(0, h + tip, 0, 0.03); const st = 1 - taper;
  for (let i = 0; i < sides; i++) { const j = (i + 1) % sides, A = rad[i], B = rad[j], t = tint(); const a = push(Math.cos(A.a) * A.r * st, h + tops[i], Math.sin(A.a) * A.r * st, t), b = push(Math.cos(B.a) * B.r * st, h + tops[j], Math.sin(B.a) * B.r * st, t); const c = push(0, h + tip, 0, t); I.push(a, c, b); }
  for (let i = 0; i < sides; i++) { const j = (i + 1) % sides, A = rad[i], B = rad[j]; const a = push(Math.cos(A.a) * A.r, 0, Math.sin(A.a) * A.r, -0.05), b = push(Math.cos(B.a) * B.r, 0, Math.sin(B.a) * B.r, -0.05), c = push(0, 0, 0, -0.05); I.push(a, b, c); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.setIndex(I); g.computeVertexNormals(); return g;
}
// 細小碎屑：八面體（8 個三角形），頂點色
function gritGeo(c = [0.33, 0.24, 0.16]) {
  const g = new THREE.OctahedronGeometry(0.5, 0); const n = g.attributes.position.count, col = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { const k = 0.85 + 0.3 * hash3(i, 3, 7); col[i * 3] = c[0] * k; col[i * 3 + 1] = c[1] * k; col[i * 3 + 2] = c[2] * k; }
  g.setAttribute('color', new THREE.BufferAttribute(col, 3)); return g;
}
function mergeGeos(list) {   // 合併（都有 position/color，可選 uv）
  let nv = 0, ni = 0; for (const g of list) { const gi = g.index ? g : null; nv += g.attributes.position.count; ni += gi ? g.index.count : g.attributes.position.count; }
  const P = new Float32Array(nv * 3), C = new Float32Array(nv * 3), U = new Float32Array(nv * 2), I = new Uint32Array(ni); let ov = 0, oi = 0;
  for (const g of list) {
    const n = g.attributes.position.count; P.set(g.attributes.position.array, ov * 3); C.set(g.attributes.color.array, ov * 3); if (g.attributes.uv) U.set(g.attributes.uv.array, ov * 2);
    if (g.index) { for (let k = 0; k < g.index.count; k++) I[oi++] = g.index.array[k] + ov; } else { for (let k = 0; k < n; k++) I[oi++] = k + ov; }
    ov += n; g.dispose();
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('color', new THREE.BufferAttribute(C, 3)); g.setAttribute('uv', new THREE.BufferAttribute(U, 2)); g.setIndex(new THREE.BufferAttribute(I, 1)); return g;
}
// 沿 -z 的錐形殼（頭在 z=0 半徑 r0，尾在 z=-len 半徑 r1）
function coneGeo(len, r0, r1, rad = 14, seg = 10) {
  const g = new THREE.CylinderGeometry(r0, r1, len, rad, seg, true); g.translate(0, -len / 2, 0); g.rotateX(Math.PI / 2); return g;
}
// ── 效能：幾何快取（模組層級，所有特效共用；共用的幾何標 userData.shared，單一特效 dispose 時不釋放）──
//   geoC：參數固定的形狀（球、環、錐殼、碎屑…）每種只建一次
//   geoV：跟種子有關的形狀（岩塊、稜柱：現場算雜訊＋切面，主石一顆就要幾毫秒）每種最多留 VAR_MAX 組：
//         前 VAR_MAX 個出現過的種子照原樣算出來留著（同種子＝跟以前一模一樣）；之後沒見過的種子不再重算，改用其中一組（種子 mod VAR_MAX）
//         → 遊戲裡種子是 0～998 的亂數，等於每種岩石有 8 種外型輪流出現；施放那一格不用再算雜訊、不用再上傳頂點
const GEO = new Map(), GEOV = new Map(), VAR_MAX = 8;
function geoC(key, make) { let g = GEO.get(key); if (!g) { g = make(); g.userData.shared = true; GEO.set(key, g); } return g; }
function varPick(a, seed, make) {   // 回傳 [那一組, 是不是剛好同一個種子]
  for (const e of a) if (e.seed === seed) return [e, true];
  if (a.length < VAR_MAX) { const e = make(); e.seed = seed; a.push(e); return [e, true]; }
  return [a[Math.abs(Math.floor(seed)) % VAR_MAX], false];
}
function geoV(key, seed, make) { let a = GEOV.get(key); if (!a) GEOV.set(key, a = []); return varPick(a, seed, () => { const g = make(); g.userData.shared = true; return { g }; })[0].g; }
//   site＝哪一招的哪一顆（每個用途各留自己的 VAR_MAX 組，不互相佔位置）
function rockGeoC(o, site = '') { const { seed = 1, ...rest } = o; return geoV('rock' + site + JSON.stringify(rest), seed, () => rockGeo(o)); }
function prismGeoC(o, ty = 0, site = '') { const { seed = 1, ...rest } = o; return geoV('prism' + site + ty + JSON.stringify(rest), seed, () => { const g = prismGeo(o); if (ty) g.translate(0, ty, 0); return g; }); }
const gritGeoC = c => geoC('grit' + c.join(), () => gritGeo(c));
const coneGeoC = (len, r0, r1, rad = 14, seg = 10) => geoC('cone' + [len, r0, r1, rad, seg].join(), () => coneGeo(len, r0, r1, rad, seg));

// ───────────── shader ─────────────
const NOISE = /* glsl */`
float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
  return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
vec3 lava(float x){ x=clamp(x,0.,1.4); vec3 c=mix(vec3(.35,.03,.0),vec3(1.,.3,.03),smoothstep(0.,.4,x)); c=mix(c,vec3(1.,.68,.2),smoothstep(.35,.8,x)); return mix(c,vec3(1.,.96,.82),smoothstep(.8,1.3,x)); }
vec3 h33(vec3 p){ p=vec3(dot(p,vec3(127.1,311.7,74.7)),dot(p,vec3(269.5,183.3,246.1)),dot(p,vec3(113.5,271.9,124.6))); return fract(sin(p)*43758.5453); }
// 3D Voronoi：x＝F2-F1（離格子邊界多近）
// 效能：27 格照「中間 → 共面 6 格 → 共邊 12 格 → 角落 8 格」的順序看；某一格裡的點「最近也比目前第二近的遠」就整格跳過（不算雜湊）
//   結果跟 27 格全算一樣（跳過的格子本來就不會改變最近、第二近），平均只要算十來格
const vec3 VO[27]=vec3[27](vec3(0.,0.,0.),
  vec3(-1.,0.,0.),vec3(1.,0.,0.),vec3(0.,-1.,0.),vec3(0.,1.,0.),vec3(0.,0.,-1.),vec3(0.,0.,1.),
  vec3(-1.,-1.,0.),vec3(1.,-1.,0.),vec3(-1.,1.,0.),vec3(1.,1.,0.),vec3(-1.,0.,-1.),vec3(1.,0.,-1.),vec3(-1.,0.,1.),vec3(1.,0.,1.),vec3(0.,-1.,-1.),vec3(0.,1.,-1.),vec3(0.,-1.,1.),vec3(0.,1.,1.),
  vec3(-1.,-1.,-1.),vec3(1.,-1.,-1.),vec3(-1.,1.,-1.),vec3(1.,1.,-1.),vec3(-1.,-1.,1.),vec3(1.,-1.,1.),vec3(-1.,1.,1.),vec3(1.,1.,1.));
vec2 vor3(vec3 x){ vec3 i=floor(x),f=fract(x); float d1=9.,d2=9.;
  for(int k=0;k<27;k++){ vec3 g=VO[k]; vec3 e=max(max(g-f,f-g-1.),0.); if(dot(e,e)>=d2) continue;
    vec3 o=h33(i+g); vec3 r=g+o-f; float d=dot(r,r);
    if(d<d1){d2=d1;d1=d;}else if(d<d2)d2=d; } return vec2(sqrt(d2)-sqrt(d1),0.); }
// 效能：uOc＝細節層（較細的雜訊）的權重（1＝全品質，跟原本完全一樣；0＝整層不算，用它的平均值 c 代替 → 亮度一致、只是較粗）
uniform float uOc;
float qmix(float c,float x){ return uOc>=1.?x:mix(c,x,uOc); }
// 兩層雜訊 a、b（權重 wa、wb）相加：品質降低時 b 淡出，同時把 a 的起伏放大補回來（平均、起伏大小都不變 → 濃度看起來一致；uOc＝1 跟原本完全一樣）
float qmix2(float a,float wa,float b,float wb){ return uOc>=1.?a*wa+b*wb:.5*(wa+wb)+(a-.5)*sqrt(wa*wa+wb*wb*(1.-uOc*uOc))+(b-.5)*wb*uOc; }
vec3 viewDir(vec3 wp){ return isOrthographic ? normalize(vec3(viewMatrix[0][2],viewMatrix[1][2],viewMatrix[2][2])) : normalize(cameraPosition-wp); }
`;
const PREMUL = { transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
const ADD = { transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor };

// ── V0.1.28 PX1：從 V0.1.27 移植的實用行為 ──
// 近鏡頭淡出：森林（VR 視角 fov ≥ 55）／WebXR＝各特效自己的距離（公尺）；鏡頭／AR 模式＝比畫面那一層近到 0.7D 內（半透明的塵 0.95D）
const NEAR_ON = { value: 0 };
const NEAR_GLSL = /* glsl */`uniform vec2 uNear; uniform float uNearOn;
float nearK(vec3 wp){ if(uNearOn<.5||uNear.y<=0.||isOrthographic) return 1.; return smoothstep(uNear.x,uNear.y,distance(cameraPosition,wp)); }`;
let LAST_VR = false;
const LASTCAM = { ok: false, xr: false, persp: false, aspect: 1, fov: 50, pos: new V3() };
// ── 效能：品質係數。主程式每格把目前的品質寫在 globalThis.__fxq（1＝全品質，慢的時候往下降到約 0.4；沒設定＝1）──
//   每個像素要算的雜訊層數改成 uniform（uOc）控制：品質降低只改數值、不換著色器（不會重編）；所有材質共用同一個 OC，每格畫之前寫入
const fxq = () => { const q = globalThis.__fxq; return typeof q === 'number' && q > 0 ? Math.min(1, q) : 1; };
const OC = { value: 1 };
function nearHook(o) { o.onBeforeRender = (r, sc, cam) => {
  OC.value = clamp01((fxq() - .45) / .35);   // 品質 0.8 以上細節層都算；0.45 以下只算主要的幾層（中間漸變，不會突然跳一下）
  const m = o.material, u = m && m.uniforms && m.uniforms.uNear; if (u && !m.userData.nb) m.userData.nb = u.value.clone();
  const xr = !!(r.xr && r.xr.isPresenting), persp = !!cam.isPerspectiveCamera; LAST_VR = xr || (persp && cam.fov >= 55);
  LASTCAM.ok = true; LASTCAM.xr = xr; LASTCAM.persp = persp; LASTCAM.aspect = cam.aspect || 1; LASTCAM.fov = cam.fov || 50; cam.getWorldPosition(LASTCAM.pos);
  if (LAST_VR) { NEAR_ON.value = 1; if (u) u.value.copy(m.userData.nb); }
  else if (persp) { const D = Math.abs(cam.position.z), k = m && m.userData.dustK ? [.55, .95] : [.35, .7]; NEAR_ON.value = D > 0 ? 1 : 0; if (u) u.value.set(D * k[0], D * k[1]); }
  else NEAR_ON.value = 0; }; }
function applyNear(obj, near) { obj.traverse(o => { const m = o.material; if (m && m.uniforms && m.uniforms.uNear) m.uniforms.uNear.value.set(near[0], near[1]); }); }
function nearOpt(opts, def) { const n = opts.nearFade; if (typeof n === 'number') return n > 0 ? [n * .4, n] : [0, 0]; return def; }
const nearU = () => ({ uNear: { value: new THREE.Vector2(0, 0) }, uNearOn: NEAR_ON, uOc: OC });
// ── 效能：材質池。特效播完時材質不丟掉，收進池子；下次同一種（同著色器、同 define、同單雙面）直接拿出來，把所有 uniform 重設成新的值再用 ──
//   施放那一格不用重新建材質、初始化 uniform 表；著色器也一直有人用著，不會被釋放重編。每種最多留 MPOOL_MAX 個，超過的照舊釋放
//   被主程式改過著色器的（enemyTone 會改 fragmentShader）不回收，照舊釋放
const MPOOL = new Map(), MPOOL_MAX = 32;
function resetU(dst, src) {   // 把新的一組 uniform 值抄進池子裡那個材質原本的 uniform 物件（向量、矩陣、顏色用 copy；數字、陣列直接設；共用的不動）
  for (const k in src) { const d = dst[k], v = src[k].value; if (d === src[k]) continue; if (v && v.copy && d.value && d.value.copy) d.value.copy(v); else d.value = v; }
}
function matGet(key, u, make) {
  const a = MPOOL.get(key); let m = a && a.length ? a.pop() : null;
  if (m) { resetU(m.uniforms, u); delete m.userData.nb; m.userData.inPool = false; m.userData.reused = true; return m; }
  m = make(); m.userData.pk = key; m.userData.fs0 = m.fragmentShader; m.userData.inPool = false; return m;
}
function matPut(m) {
  if (m.userData.inPool) return; m.userData.inPool = true;   // 同一個材質被兩個網格共用、或 dispose 被呼叫兩次：只收一次
  const key = m.userData.pk; let a = key && MPOOL.get(key); if (key && !a) MPOOL.set(key, a = []);
  if (key && a.length < MPOOL_MAX && !m.userData.enT && m.fragmentShader === m.userData.fs0) a.push(m);
  else if (!m.userData.reused) m.dispose();   // 池子滿了／被改過著色器：沒被重用過的照舊釋放；重用過的不呼叫 dispose（它身上掛著好幾種場景狀態的 program，一釋放會全部被刪、下次重編），直接放掉讓 GC 收
}
function dustK(m) { m.userData.dustK = 1; return m; }
// V0.1.28 PX1（第二版）：整體大小上限改成「看離鏡頭多遠」：特效半徑（rLocal×世界縮放）不超過離鏡頭距離的 kd 倍
//   → 不會把鏡頭包進去、畫面佔比約 ≤ 25～35%；但遠處的大招（奧義×3.4）可以照設計放大（以前固定上限會把奧義壓扁）
//   手機直式再加：整團估計佔畫面 > 20% 就縮小（最小 0.3）
function scaleCap(root, S, kd, mesh, rLocal) {
  const w = new V3(), wp = new V3();
  return (kdx = kd) => { root.scale.setScalar(S); root.updateWorldMatrix(true, false); root.getWorldScale(w); root.getWorldPosition(wp);
    if (!LASTCAM.ok) { if (w.x > 6) root.scale.setScalar(S * 2 / w.x); return; }   // 還沒畫過任何土系（不知道鏡頭在哪）：只壓掉明顯不合理的縮放
    const d = wp.distanceTo(LASTCAM.pos), R = rLocal * w.x; let k = 1;
    if (!LASTCAM.xr && LASTCAM.persp && LASTCAM.aspect < 1) {
      const th = Math.tan(LASTCAM.fov * Math.PI / 360), rr = d > R ? R / (d * th) : 9, frac = Math.PI * rr * rr / (4 * LASTCAM.aspect); if (frac > .2) k = Math.max(.3, Math.sqrt(.2 / frac));
    }
    if ((LASTCAM.xr || (LASTCAM.persp && LASTCAM.fov >= 55)) && R * k > kdx * d) k = kdx * d / R;   // 只在森林／MR（鏡頭模式照舊，不縮）
    if (k < 1) root.scale.setScalar(S * k); };
}

// ───────────── fx2：刃狀岩片、光絲、符文圈的幾何 ─────────────
// 刃狀岩片：沿 +z 的雙錐（扁的多邊形截面 → 中段收窄一圈 → 前端長尖、後端短尖），每一面獨立頂點、深淺不同（硬邊切面）
function bladeGeo(o = {}) {
  const { seed = 1, lf = 0.5, lb = 0.3, w = 0.12, th = 0.05, n = 6, jit = 0.3, kink = 0.4, base = [0.13, 0.13, 0.14], tintVar = 0.05 } = o;
  const R = mulberry32(seed * 613 + 7), P = [], C = [], r0 = [], r1 = [];
  for (let i = 0; i < n; i++) { const a = (i + (R() - 0.5) * 0.45) / n * TAU, k = 1 - jit / 2 + jit * R(); r0.push(new V3(Math.cos(a) * w * k, Math.sin(a) * th * k, (R() - 0.5) * lb * 0.3)); }
  for (let i = 0; i < n; i++) { const k = 0.5 + R() * 0.22; r1.push(new V3(r0[i].x * k + (R() - 0.5) * w * 0.1, r0[i].y * k, lf * kink + (R() - 0.5) * lf * 0.12)); }
  const tf = new V3((R() - 0.5) * w * 0.35, (R() - 0.5) * th * 0.3, lf), tb = new V3((R() - 0.5) * w * 0.5, (R() - 0.5) * th * 0.4, -lb);
  const e1 = new V3(), e2 = new V3(), nn = new V3(), cc = new V3();
  const tri = (a, b, c) => {
    e1.subVectors(b, a); e2.subVectors(c, a); nn.crossVectors(e1, e2); cc.copy(a).add(b).add(c).multiplyScalar(1 / 3); cc.z -= Math.max(-lb * 0.5, Math.min(lf * 0.5, cc.z));
    if (nn.dot(cc) < 0) { const sw = b; b = c; c = sw; }   // 法線朝外（正面）
    const tn = (R() - 0.5) * 2 * tintVar; for (const v of [a, b, c]) { P.push(v.x, v.y, v.z); C.push(base[0] + tn, base[1] + tn, base[2] + tn * 1.1); }
  };
  for (let i = 0; i < n; i++) { const j = (i + 1) % n; tri(r0[i], r0[j], r1[i]); tri(r1[i], r0[j], r1[j]); tri(r1[i], r1[j], tf); tri(r0[j], r0[i], tb); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.computeVertexNormals(); return g;
}
const bladeGeoC = (o, site = '') => { const { seed = 1, ...rest } = o; return geoV('blade' + site + JSON.stringify(rest), seed, () => bladeGeo(o)); };
// 光絲／火星：沿 -z 的細長菱形（頭在 z=0、尾在 z=-1），uv.y＝1 頭 → 0 尾；8 個三角形
function streakGeo() {
  const P = [0, 0, 0], U = [0.5, 1]; for (let i = 0; i < 4; i++) { const a = i / 4 * TAU; P.push(Math.cos(a) * 0.5, Math.sin(a) * 0.5, -0.14); U.push(i / 4, 0.86); } P.push(0, 0, -1); U.push(0.5, 0);
  const I = []; for (let i = 0; i < 4; i++) { const j = (i + 1) % 4; I.push(0, 1 + i, 1 + j, 5, 1 + j, 1 + i); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2)); g.setIndex(I); return g;
}
const streakGeoC = () => geoC('streak', streakGeo);
// 合併只有 position＋uv 的幾何（符文圈用）
function mergePU(list) {
  const P = [], U = [], I = []; let ov = 0;
  for (const g of list) { const pa = g.attributes.position, ua = g.attributes.uv; for (let i = 0; i < pa.count; i++) { P.push(pa.getX(i), pa.getY(i), pa.getZ(i)); U.push(ua.getX(i), ua.getY(i)); }
    if (g.index) for (let k = 0; k < g.index.count; k++) I.push(g.index.array[k] + ov); else for (let k = 0; k < pa.count; k++) I.push(k + ov); ov += pa.count; g.dispose(); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2)); g.setIndex(I); return g;
}
const TICK = 28;   // 符文圈的刻度數（uv.x × TICK 的小數 < 0.16 的地方斷開）
const solidUV = g => { const uv = g.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setX(i, 0.6 / TICK); return g; };   // 整條都不斷
// 元素物件外圍的符文星盤：有刻度的主圈＋內外細圈＋一圈斜的＋十字輻射線＋45° 小刻線
function haloGeo(mob) {
  const seg = mob ? 72 : 120, parts = [];
  parts.push(new THREE.TorusGeometry(0.74, 0.0065, 3, seg));
  parts.push(solidUV(new THREE.TorusGeometry(0.82, 0.0048, 3, seg)));
  parts.push(solidUV(new THREE.TorusGeometry(0.78, 0.0045, 3, seg)).rotateX(1.25).rotateY(0.4));
  for (let k = 0; k < 4; k++) parts.push(solidUV(new THREE.BoxGeometry(0.4, 0.008, 0.008)).translate(0.72, 0, 0).rotateZ(k * Math.PI / 2));
  for (let k = 0; k < 4; k++) parts.push(solidUV(new THREE.BoxGeometry(0.07, 0.007, 0.007)).translate(0.86, 0, 0).rotateZ(Math.PI / 4 + k * Math.PI / 2));
  return mergePU(parts);
}
// 地裂環的浮空符文圈（XZ 平面、半徑 1；有刻度的外圈＋細內圈）
function runeRingGeo(mob) {
  const seg = mob ? 64 : 112;
  return mergePU([new THREE.TorusGeometry(1, 0.011, 3, seg).rotateX(Math.PI / 2), solidUV(new THREE.TorusGeometry(0.92, 0.007, 3, seg)).rotateX(Math.PI / 2)]);
}

// ───────────── shader ─────────────
const AMBER = /* glsl */`vec3 amber(float x){ x=clamp(x,0.,1.5); vec3 c=mix(vec3(.45,.12,.02),${glsl3(EL2.EL[4].hot)},smoothstep(0.,.45,x)); c=mix(c,${glsl3(EL2.EL[4].hot2)},smoothstep(.45,.95,x)); return mix(c,vec3(1.,.95,.8),smoothstep(.95,1.45,x)); }`;
const ROCK_VS = /* glsl */`
uniform mat4 uLocal;
${NEAR_GLSL}
varying vec3 vOP, vWP, vCol, vLP; varying float vIS;
void main(){
  vec3 pos=position; vec4 p=vec4(pos,1.); vIS=0.;
  // 離鏡頭太近的岩塊整顆縮小（不透明的岩石不做半透明，避免擋住後面）
#ifdef USE_INSTANCING
  vec3 ic=(modelMatrix*instanceMatrix*vec4(0.,0.,0.,1.)).xyz;
#else
  vec3 ic=(modelMatrix*vec4(0.,0.,0.,1.)).xyz;
#endif
  p.xyz*=nearK(ic);
#ifdef USE_INSTANCING
  p=instanceMatrix*p; vIS=float(gl_InstanceID);
#endif
  vOP=pos+vIS*vec3(1.7,3.1,2.3);
#if defined(WNOISE)&&defined(USE_INSTANCING)
  vOP=mat3(instanceMatrix)*pos+vIS*vec3(1.7,3.1,2.3);
#endif
  vLP=(uLocal*p).xyz;
  vec4 wp=modelMatrix*p; vWP=wp.xyz;
  vCol=vec3(1.);
#ifdef USE_COLOR
  vCol=color;
#endif
  gl_Position=projectionMatrix*viewMatrix*wp;
}`;
// 玄武岩：深色、稜角切面（螢幕導數法線）、濕亮高光；琥珀符文縫＝3D Voronoi 岩板邊界（細、硬邊）；部分岩板刻有幾何符文（穿過中心的直線＋圈）
const ROCK_FS = /* glsl */`
uniform float uTime,uHeat,uOpacity,uPlain,uClipY,uHot,uSeed,uCrack,uNS,uCW,uBase,uGeo,uSeal,uCS;
uniform vec3 uHotDir;
varying vec3 vOP, vWP, vCol, vLP; varying float vIS;
${NOISE}
${AMBER}
float vorR(vec3 x,out vec3 q,out vec3 cid){ vec3 i=floor(x),f=fract(x); float d1=9.,d2=9.; vec3 r1=vec3(0.),c1=i;
  for(int k=0;k<27;k++){ vec3 g=VO[k]; vec3 e=max(max(g-f,f-g-1.),0.); if(dot(e,e)>=d2) continue;
    vec3 r=g+h33(i+g)-f; float d=dot(r,r);
    if(d<d1){d2=d1;d1=d;r1=r;c1=i+g;}else if(d<d2)d2=d; }
  q=-r1; cid=c1; return sqrt(d2)-sqrt(d1); }
float lineK(float d,float w){ return smoothstep(w,w*.35,d); }
void main(){
  if(vLP.y<uClipY) discard;
  vec3 n=normalize(cross(dFdx(vWP),dFdy(vWP)));
  vec3 V=viewDir(vWP);
  vec3 p=vOP*uNS;
  float n1=vn(p*3.1+uSeed), n2=vn(p*9.3+uSeed*1.3);
#ifdef HQ
  float n3=.5; if(uOc>0.) n3=qmix(.5,vn(p*27.+uSeed*.7));
#else
  float n3=fract(sin(dot(floor(p*40.),vec3(12.9,78.2,37.7)))*43758.5)*.6+.2;
#endif
  vec3 alb=vCol*(.78+.4*n1)*(.86+.28*n2)*(.9+.2*n3); vec3 em=vec3(0.); float groove=0.;
  if(uPlain<.5){
    alb*=.9+.1*smoothstep(-.6,.6,sin(vOP.y*48.+n1*5.));   // 玄武岩的細層理
    if(uCrack>0.){
      vec3 q,cid; float e=vorR(p*uCS+uSeed+(vec3(n1,n2,n3)-.5)*.05,q,cid);
      float w=.03*uCW;
      float seam=lineK(e,w);
      float ch=h3(cid*1.37+vec3(3.1,1.7,5.3));
      float lit=.25+.75*step(.3,fract(ch*7.31));      // 大部分縫亮、少數只是暗縫
      groove=smoothstep(w*3.,0.,e);
      float gl=0.;
      if(uGeo>0.&&fract(ch*3.7)<uGeo){   // 這塊岩板刻了符文：幾條穿過中心的直線＋一個圈（有的格子沒有圈）
        float L=length(q), ww=w*.62;
        vec3 a1=normalize(h33(cid+1.3)-.5), a2=normalize(h33(cid+2.9)-.5), a3=normalize(h33(cid+5.1)-.5);
        float s1=lineK(abs(dot(q,a1)),ww)*step(L,.36);
        float s2=lineK(abs(dot(q,a2)),ww)*step(L,.27);
        float s3=lineK(abs(dot(q,a3)),ww)*step(L,.2)*step(.45,fract(ch*13.1));
        float rg=lineK(abs(L-.2),ww)*step(.5,fract(ch*5.3));
        gl=max(max(s1,s2),max(s3,rg))*smoothstep(w*.6,w*1.6,e);
      }
      float cut=max(seam*lit,gl*.9)*uCrack;
      alb*=1.-.45*groove*uCrack;
      alb=mix(alb,${glsl3(EL2.EL[4].dk)},max(seam,gl)*uCrack);
      em+=amber(cut*(.45+uHeat*.75)*(.85+.3*n2))*cut*(.3+uHeat*.85);
    }
    if(uSeal>0.){   // 隕石側面的符文印（兩圈＋六條輻射線＋內三角），刻在 ±x 兩面
      vec2 s=vOP.yz*vec2(1.,.62); float L=length(s), an=atan(s.y,s.x), w=.008;
      float sl=max(lineK(abs(L-.27),w),lineK(abs(L-.2),w*.8));
      sl=max(sl,lineK(abs(sin(an*3.))*L,w)*step(L,.2)*step(.05,L));
      float tri=max(max(dot(s,vec2(0.,1.)),dot(s,vec2(.866,-.5))),dot(s,vec2(-.866,-.5)));
      sl=max(sl,lineK(abs(tri-.1),w*.8));
      sl*=smoothstep(.12,.26,abs(vOP.x))*uSeal;
      alb=mix(alb,${glsl3(EL2.EL[4].dk)},sl);
      em+=amber(sl*(.55+uHeat*.5))*sl*(.35+uHeat*.5);
    }
    if(uBase>0.){   // 破土處：岩刃根部透出琥珀光（只畫在岩刃本身，不畫地表）
      float bh=vLP.y-uClipY; float bk=smoothstep(.2,0.,bh+(n2-.5)*.07)*(.55+.45*n1)*uBase;
      em+=amber(.55+.5*bk)*bk*.8; alb*=1.-.5*bk;
    }
  }
  n=normalize(n+(vec3(n2,n3,n1)-.5)*.07);
  vec3 L=normalize(vec3(.45,.85,.5)), H=normalize(L+V);
  float dif=max(dot(n,L),0.), hemi=.5+.5*n.y;
  vec3 amb=mix(vec3(.06,.058,.056),vec3(.2,.21,.235),hemi);
  float rim=pow(1.-max(dot(n,V),0.),3.);
  float sp=pow(max(dot(n,H),0.),30.)*(1.-groove*.8);
  vec3 col=alb*(amb+vec3(1.,.95,.88)*dif*1.05)+vec3(.78,.82,.9)*sp*.32*(1.-uPlain*.6)+vec3(.48,.52,.6)*rim*.14*(1.-uPlain)+em;
  if(uHot>0.){ float hf=uHot*smoothstep(.25,.95,dot(n,uHotDir)); col+=amber(.55+.35*n2)*hf*(.18+.3*n1*n2); }   // 隕石迎風面微微發燙（克制）
  gl_FragColor=vec4(col*uOpacity,uOpacity);
}`;
function rockMat(o = {}) {
  const u = {
    uTime: { value: 0 }, uHeat: { value: o.heat ?? 0.5 }, uOpacity: { value: 1 }, uPlain: { value: o.plain ? 1 : 0 }, uClipY: { value: o.clipY ?? -1e9 },
    uHot: { value: o.hot ?? 0 }, uHotDir: { value: new V3(0, 0, 1) }, uSeed: { value: (o.seed || 1) * 1.37 % 40 }, uCrack: { value: o.crack ?? 0 }, uNS: { value: o.ns ?? 1 },
    uCW: { value: o.cw ?? 1 }, uBase: { value: o.base ?? 0 }, uGeo: { value: o.geo ?? 0 }, uSeal: { value: o.seal ?? 0 }, uCS: { value: o.cs ?? 2.4 },
    uLocal: { value: new THREE.Matrix4() }, ...nearU(),
  };
  // 效能：從材質池拿（同 define、同單雙面、同「是不是給 InstancedMesh 用」才共用 → 著色器不會換來換去；品質用 uOc uniform 調，不換 define）
  return matGet('R2' + (o.mobile ? 0 : 1) + (o.wnoise ? 1 : 0) + (o.double ? 1 : 0) + (o.inst ? 1 : 0), u, () => {
    const m = new THREE.ShaderMaterial({ uniforms: u, vertexShader: ROCK_VS, fragmentShader: ROCK_FS, vertexColors: true, depthTest: true, depthWrite: true, ...PREMUL, side: o.double ? THREE.DoubleSide : THREE.FrontSide });
    m.defines = {}; if (!o.mobile) m.defines.HQ = ''; if (o.wnoise) m.defines.WNOISE = '';
    return m;
  });
}
// 光絲／火星／符文圈：細的發光幾何（premultiplied、alpha 只給一部分 → 暗背景像發光、亮背景看得到琥珀色而不是被洗白）
//   uMode 0＝光絲（頭亮尾淡）；1＝符文圈（uv.x×uTick 做刻度斷點，uTime 讓刻度轉動）
const GLINT_VS = /* glsl */`varying vec2 vUv; varying vec3 vWP; varying float vIS;
void main(){ vec4 p=vec4(position,1.); vIS=0.;
#ifdef USE_INSTANCING
  p=instanceMatrix*p; vIS=float(gl_InstanceID);
#endif
  vUv=uv; vec4 wp=modelMatrix*p; vWP=wp.xyz; gl_Position=projectionMatrix*viewMatrix*wp; }`;
const GLINT_FS = /* glsl */`uniform vec3 uCol; uniform float uOpacity,uTick,uMode,uTime,uAlpha;
varying vec2 vUv; varying vec3 vWP; varying float vIS;
${NEAR_GLSL}
void main(){
  float a=uOpacity*nearK(vWP), k=1.; vec3 c=uCol;
  if(uMode<.5){ float s=vUv.y; k=s*s*(.55+.45*fract(sin(vIS*12.9898)*43758.5453)); c=mix(uCol,vec3(1.,.9,.7),s*s*s*.85); }
  else { k=step(.16,fract(vUv.x*uTick+uTime)); c=mix(uCol,vec3(1.,.88,.62),.25); }
  a*=k; if(a<.003) discard;
  gl_FragColor=vec4(c*a,a*uAlpha);
}`;
function glintMat(o = {}) {
  const u = { uCol: { value: new THREE.Color(...(o.col || [1, 0.52, 0.16])) }, uOpacity: { value: o.op ?? 1 }, uTick: { value: o.tick ?? TICK }, uMode: { value: o.mode ?? 0 }, uTime: { value: 0 }, uAlpha: { value: o.alpha ?? 0.45 }, ...nearU() };
  return matGet('L' + (o.inst ? 1 : 0), u, () => new THREE.ShaderMaterial({ uniforms: u, vertexShader: GLINT_VS, fragmentShader: GLINT_FS, depthTest: true, depthWrite: false, side: THREE.DoubleSide, ...PREMUL }));
}
// 灰燼色（塵、拖尾）
const ASH_A = EL2.EL[4].sub, ASH_B = [0.11, 0.105, 0.1], ASH_G = [0.075, 0.07, 0.066];

// 塵土（乾淨、有體積感的沙色煙團）：網格（球、環、圓筒）＋ 視角厚度 × 雜訊
const DUST_VS = /* glsl */`
varying vec3 vOP,vWP,vWN; varying float vIS;
void main(){ vec4 p=vec4(position,1.); vec3 nr=normal; vIS=0.;
#ifdef USE_INSTANCING
  p=instanceMatrix*p; nr=mat3(instanceMatrix)*nr; vIS=float(gl_InstanceID);
#endif
  vOP=position; vec4 wp=modelMatrix*p; vWP=wp.xyz; vWN=normalize(mat3(modelMatrix)*nr); gl_Position=projectionMatrix*viewMatrix*wp; }`;
const DUST_FS = /* glsl */`
uniform float uTime,uOpacity,uNF,uYF,uSeed,uEdge; uniform vec3 uColA,uColB,uWarm; uniform float uWarmAmt;
varying vec3 vOP,vWP,vWN; varying float vIS;
${NOISE}
${NEAR_GLSL}
void main(){
  vec3 n=normalize(vWN); vec3 V=viewDir(vWP); float f=abs(dot(n,V));
  // 效能：先用雜訊的最大值估這一點「最多」能有多濃，一定看不到（太淡、或在煙團邊緣）就不算雜訊（結果跟原本完全一樣）
  float fp=pow(f,1.5); if(uOpacity*nearK(vWP)<.0029||fp*1.5<=uEdge) discard;
  vec3 q=vOP*uNF+vIS*7.3+uSeed;
  float nb=.5; if(uOc>0.) nb=vn(q*2.7+vec3(uTime*.3,0.,0.));   // 效能：品質降低時第二層雜訊淡出（uOc＝0 整層不算）
  float nz=qmix2(vn(q+vec3(0.,-uTime*.7,uTime*.2)),.62,nb,.38);
  float d=fp*(.1+nz*1.4);
  float a=smoothstep(uEdge,uEdge+.55,d)*(.55+.45*smoothstep(.45,.75,nz));
  if(uYF>0.) a*=smoothstep(uYF,uYF*.1,vOP.y)*smoothstep(-.02,.06,vOP.y);
  a*=uOpacity*nearK(vWP); if(a<.003) discard;
  float lit=.5+.5*dot(n,normalize(vec3(.4,.85,.45)));
  vec3 c=mix(uColB,uColA,clamp(lit*.75+nz*.45,0.,1.));
  c=mix(c,uWarm,uWarmAmt*(1.-f*.5));
  gl_FragColor=vec4(c*a,a);
}`;
function dustMat(o = {}) {
  const u = { uTime: { value: 0 }, uOpacity: { value: 1 }, uNF: { value: o.nf ?? 3 }, uYF: { value: o.yf ?? 0 }, uSeed: { value: o.seed ?? 0 }, uEdge: { value: o.edge ?? 0.18 },
    uColA: { value: new THREE.Color(...(o.a || EL2.EL[4].hi)) }, uColB: { value: new THREE.Color(...(o.b || [0.58, 0.55, 0.5])) },
    uWarm: { value: new THREE.Color(1, 0.45, 0.12) }, uWarmAmt: { value: o.warm ?? 0 }, ...nearU() };
  return matGet('D' + (o.side ?? THREE.FrontSide), u, () => dustK(new THREE.ShaderMaterial({
    uniforms: u, vertexShader: DUST_VS, fragmentShader: DUST_FS, depthTest: true, depthWrite: false, side: o.side ?? THREE.FrontSide, ...PREMUL,
  })));
}
// 拖尾：沿 -z 的錐殼，一絲一絲往後流的條紋
const TRAIL_FS = /* glsl */`
uniform float uTime,uOpacity,uLen,uSpeed,uSeed,uFire,uStreak,uPuff,uPF; uniform vec3 uColA,uColB;
varying vec3 vOP,vWP,vWN; varying float vIS;
${NOISE}
${NEAR_GLSL}
void main(){
  vec3 n=normalize(vWN); vec3 V=viewDir(vWP); float f=abs(dot(n,V));
  float s=clamp(-vOP.z/uLen,0.,1.);
  // 效能：先看這一點「最多」能有多濃（條紋當成全滿），一定看不到（頭尾兩端、邊緣、全透明）就不算雜訊（結果跟原本完全一樣）
  if(pow(1.-s,1.4)*smoothstep(0.,.1,s)*pow(f,1.6)*uOpacity*nearK(vWP)<.0029) discard;
  vec2 ang=normalize(vOP.xy+1e-5);
  float z=s*uLen;
  float sb=.5; if(uOc>0.) sb=vn(vec3(ang*uStreak*2.4+3.+uSeed,z*5.-uTime*uSpeed*1.4));   // 效能：品質降低時第二層條紋淡出（uOc＝0 整層不算）
  float st=qmix2(vn(vec3(ang*uStreak,z*2.2-uTime*uSpeed+uSeed)),.6,sb,.4);
  if(uPuff>0.){ float pb=.5; if(uOc>0.) pb=vn(vOP*11.*uPF+uSeed); float pf=qmix2(vn(vOP*vec3(5.,5.,2.5)*uPF+vec3(0.,0.,uTime*uSpeed*.5)+uSeed),.6,pb,.4); st=mix(st,pf,.45)*(.7+.5*pf); }   // 蓬鬆的沙團
  float a=pow(1.-s,1.4)*smoothstep(0.,.1,s)*smoothstep(.3,.72,st)*pow(f,1.6);
  a*=uOpacity*nearK(vWP); if(a<.003) discard;
  vec3 c;
  if(uFire>.5){ c=lava(1.25-s*1.3+st*.35); }
  else c=mix(uColB,uColA,clamp(st*1.1-s*.25+.1,0.,1.));
  gl_FragColor=vec4(c*a,a);
}`;
function trailMat(o = {}) {
  const u = { uTime: { value: 0 }, uOpacity: { value: 1 }, uLen: { value: o.len ?? 1 }, uSpeed: { value: o.speed ?? 6 }, uSeed: { value: o.seed ?? 0 }, uFire: { value: o.fire ? 1 : 0 }, uStreak: { value: o.streak ?? 2.2 }, uPuff: { value: o.puff ?? 0 }, uPF: { value: o.pf ?? 1 },
    uColA: { value: new THREE.Color(...(o.a || [0.86, 0.83, 0.77])) }, uColB: { value: new THREE.Color(...(o.b || [0.55, 0.52, 0.47])) }, ...nearU() };
  return matGet('T' + (o.fire ? 1 : 0), u, () => dustK(new THREE.ShaderMaterial({
    uniforms: u, vertexShader: DUST_VS, fragmentShader: TRAIL_FS, depthTest: true, depthWrite: false, side: THREE.DoubleSide, ...(o.fire ? ADD : PREMUL),
  })));
}
// 光暈（V0.1.28 PX1：從「永遠面向鏡頭的 billboard 光片」改成世界空間的體積光球——
//   球體網格在世界座標裡（會被遮、有前後深度），片段算「視線到球心的最近距離」與穿過球的厚度 → 從側面／上面看都是一團立體的光，不會扁成一片）
const GLOW_VS = /* glsl */`uniform float uSize; varying vec3 vWP; varying vec3 vC; varying float vR;
void main(){ vec4 wp=modelMatrix*vec4(position*uSize,1.); vWP=wp.xyz; vC=(modelMatrix*vec4(0.,0.,0.,1.)).xyz; vR=.5*uSize*length(modelMatrix[0].xyz); gl_Position=projectionMatrix*viewMatrix*wp; }`;
const GLOW_FS = /* glsl */`uniform vec3 uCol; uniform float uOpacity; varying vec3 vWP; varying vec3 vC; varying float vR;
${NEAR_GLSL}
void main(){ vec3 ro=cameraPosition, rd=isOrthographic?-normalize(vec3(viewMatrix[0][2],viewMatrix[1][2],viewMatrix[2][2])):normalize(vWP-cameraPosition);
  if(isOrthographic) ro=vWP-rd*50.;
  float tm=max(dot(vC-ro,rd),0.); float dm=length(ro+rd*tm-vC); float r=dm/max(vR,1e-4);
  float th=sqrt(max(1.-r*r,0.));                                   // 穿過球的厚度（中心厚、邊緣薄）
  float a=(exp(-r*r*5.)*.9+exp(-r*2.5)*.25)*(.55+.45*th); a*=smoothstep(1.,.85,r)*uOpacity*nearK(vC);
  gl_FragColor=vec4(uCol*a,0.); }`;
function glowMesh(col, size, mob = false) {
  const u = { uCol: { value: new THREE.Color(...col) }, uSize: { value: size }, uOpacity: { value: 1 }, ...nearU() };
  const m = new THREE.Mesh(geoC('glow' + (mob ? 1 : 2), () => new THREE.IcosahedronGeometry(0.5, mob ? 1 : 2)),
    matGet('G', u, () => new THREE.ShaderMaterial({ uniforms: u, vertexShader: GLOW_VS, fragmentShader: GLOW_FS, depthTest: false, depthWrite: false, side: THREE.BackSide, ...ADD })));
  m.frustumCulled = false; return m;
}
// 效能：光暈淡到看不見（貢獻不到半個色階）就不畫
function glowSet(g, op, size) { g.material.uniforms.uOpacity.value = op; g.material.uniforms.uSize.value = size; g.visible = op > 0.0015; }
// 地面痕跡（2026-12-10 追加：允許地面效果）：貼地平面（離地約 1.5 公分、polygonOffset），一個著色器、全部土系招式共用（材質池 'GR2'）
//   暗黑符文風：多邊形硬邊的焦黑灰燼地＋直線折角的硬邊裂紋（縫是全黑、正中一條細細的琥珀光）＋沿裂紋刻的琥珀符文線（斷續的平行刻線＋一格格刻度，
//   跟浮空的刻度符文圈同一種語言）＋中心幾塊硬邊碎裂的地板＋落下的灰。全部是放射方向的線，不畫任何圓圈；外緣是不規則多邊形。uLite＝手機版（不算碎裂地板）
const GROUND_VS = /* glsl */`uniform float uMaxR; varying vec2 vP; void main(){ vP=position.xz*uMaxR; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
const GROUND_FS = /* glsl */`
uniform float uR,uGlow,uOpacity,uSeed,uMaxR,uK,uLite,uDust,uRune;
varying vec2 vP;
${AMBER}
float h21(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float n2(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y);}
vec2 h22(vec2 p){ p=vec2(dot(p,vec2(127.1,311.7)),dot(p,vec2(269.5,183.3))); return fract(sin(p)*43758.5453); }
float pl(float x,float sd){ float i=floor(x),f=fract(x); return mix(h21(vec2(i,sd)),h21(vec2(i+1.,sd)),f)-.5; }   // 折線雜訊：直線段＋硬折角
vec2 vor2(vec2 x){ vec2 i=floor(x),f=fract(x); vec2 mg,mr; float md=8.;
  for(int y=-1;y<=1;y++)for(int xx=-1;xx<=1;xx++){ vec2 g=vec2(xx,y); vec2 r=g+h22(i+g)-f; float d=dot(r,r); if(d<md){md=d;mr=r;mg=g;} }
  vec2 cid=i+mg; md=8.;
  for(int y=-1;y<=1;y++)for(int xx=-1;xx<=1;xx++){ vec2 g=mg+vec2(xx,y); vec2 r=g+h22(i+g)-f; if(dot(mr-r,mr-r)>1e-5) md=min(md,dot(.5*(mr+r),normalize(r-mr))); }
  return vec2(md,h21(cid*1.7+uSeed)); }
// 一組 K 條放射裂紋（折線）：x＝到最近一條的帶號距離、y＝第幾條
vec2 rcrack(float a,float r,float K,float sd){ float wob=pl(r*3.,sd)*.55+pl(r*8.5,sd+3.)*.13; float fa=a/6.2831853*K+wob+sd*.37; float c=mod(floor(fa+.5),K); return vec2((fract(fa+.5)-.5)/K*6.2831853*r,c); }
float hard(float w,float d){ float aa=fwidth(d)*.75+1e-4; return 1.-smoothstep(w-aa,w+aa,d); }   // 硬邊（只做一個像素的反鋸齒）
void main(){
  vec2 q=vP; float r=length(q); if(r>uMaxR||uOpacity<.003) discard;
  float a=atan(q.y,q.x), rn=r/uMaxR;
  // 外緣：不規則多邊形（11 個頂點、每個頂點半徑不同，邊是直的）
  float sa=a/6.2831853*11.+uSeed, si=floor(sa), sf=fract(sa);
  float t0=(si-uSeed)*.5711987, t1=t0+.5711987; vec2 P0=vec2(cos(t0),sin(t0))*uMaxR*(.4+.55*h21(vec2(mod(si,11.),uSeed))), P1=vec2(cos(t1),sin(t1))*uMaxR*(.4+.55*h21(vec2(mod(si+1.,11.),uSeed))), dv=vec2(cos(a),sin(a));
  float edgeR=(P0.x*P1.y-P0.y*P1.x)/(dv.x*(P1.y-P0.y)-dv.y*(P1.x-P0.x));   // 這條射線跟多邊形邊的交點（邊是真的直線）
  float front=uR*(.75+.5*h21(vec2(mod(si,11.),uSeed+4.)));
  float vis=hard(front,r); if(vis<=.001) discard;
  vec2 L=normalize(vec2(.45,.55));
  // 放射裂紋：主裂（從中心出發，帶符文刻線）＋次裂（從半路裂開、比較細）
  vec2 k1=rcrack(a,r,uK,uSeed), k2=rcrack(a,r,floor(uK*.7),uSeed+5.3);
  float h1=h21(vec2(k1.y+3.1,uSeed)), h2=h21(vec2(k2.y+8.7,uSeed));
  float st1=uMaxR*.08*h1, len1=uMaxR*(.55+.43*h21(vec2(k1.y,uSeed+6.)));
  float st2=uMaxR*(.3+.3*h2), len2=uMaxR*(.55+.4*h21(vec2(k2.y,uSeed+9.)));
  float w1=(.034*(1.-.5*rn)+.01)*step(st1,r)*smoothstep(len1,len1*.6,r);
  float w2=(.022*(1.-.4*rn)+.006)*step(st2,r)*smoothstep(len2,len2*.6,r)*step(.3,h2);
  float ad1=abs(k1.x), ad2=abs(k2.x);
  float cr=max(hard(w1,ad1)*step(.003,w1),hard(w2,ad2)*step(.003,w2));
  float coreL=max(hard(w1*.3,ad1)*step(.006,w1),hard(w2*.25,ad2)*step(.006,w2));   // 縫正中的細光
  // 裂縫兩側的硬邊翹起：朝光那側一條亮灰邊
  bool u2=ad2-w2<ad1-w1; float off=u2?k2.x:k1.x, w=u2?w2:w1;
  vec2 rd=q/max(r,1e-4), pn=vec2(-rd.y,rd.x)*sign(off);
  float lipL=(hard(w+.012,abs(off))-hard(w,abs(off)))*step(.003,w), lit=dot(pn,L);
  // 中心硬邊碎裂的地板
  float plate=0., pid=.5; float cz=smoothstep(uMaxR*.42,uMaxR*.1,r);
  if(uLite<.5&&cz>0.){ vec2 vc=vor2(q*3.2+uSeed); pid=vc.y; plate=hard(.012*cz+.002,vc.x)*step(.05,cz); }
  // 焦黑灰燼地（硬邊多邊形）
  float fill=hard(edgeR,r);
  float g1=n2(q*11.+uSeed), g2=h21(floor(q*40.)+uSeed);
  vec3 c=mix(vec3(.03,.028,.026),vec3(.075,.07,.066),g1*.7+g2*.3)*(.85+.3*pid);
  float al=fill*(.62+.2*g1);
  c=mix(c,vec3(.34,.32,.3),lipL*clamp(lit*1.2+.2,0.,1.)); al=max(al,lipL*.8*fill);
  float C=max(cr,plate);
  c=mix(c,vec3(.008,.007,.006),C); al=max(al,C);
  vec3 em=amber(.55+.6*uGlow)*coreL*uGlow*(1.-.4*rn)*(.55+.45*step(.4,n2(vec2(r*4.,k1.y+uSeed))));
  em+=amber(.4+.4*uGlow)*plate*uGlow*.35*cz;
  // 符文刻線：沿每條主裂兩側（有的只刻一側）斷續的平行細線＋一格格刻度，跟浮空符文圈一樣的琥珀色
  float rr=r-st1, rl=len1*.85-st1;
  float span=step(.12,rr)*step(rr,rl)*step(.006,w1);
  float side=step(.35,h1)+step(off*(h1-.5),0.)*step(h1,.35);
  float lo=.032+w1*1.1;
  float tk=fract(r*7.+h1*5.);
  float dash=step(.14,fract(r*3.5+h1*3.));
  float line=hard(.0075,abs(ad1-lo))*dash;
  float tick=hard(.0075,abs(tk-.5)/7.)*step(ad1,lo+.05)*step(lo,ad1+.0001);     // 刻度：從刻線往外一小段
  float rune=max(line,tick)*span*min(side,1.)*fill;
  em+=amber(.85)*rune*uRune*(1.3+.2*h1);
  c=mix(c,vec3(.02,.018,.016),rune*.6); al=max(al,rune*.7);
  // 落下的灰（一開始濃、慢慢散）
  float du=uDust*fill*smoothstep(.4,.7,n2(q*2.4+uSeed+9.))*(1.-C);
  c=mix(c,vec3(.26,.25,.24),du*.22); al=max(al,du*.25);
  al*=vis*uOpacity; em*=vis*uOpacity;
  if(al<.003&&dot(em,em)<1e-5) discard;
  gl_FragColor=vec4(c*al+em,al);
}`;
function groundMat(o = {}) {
  const u = { uR: { value: 0 }, uGlow: { value: 1 }, uOpacity: { value: 0 }, uSeed: { value: ((o.seed ?? 1) % 37) * 1.37 }, uMaxR: { value: o.maxR ?? 1 }, uK: { value: o.k ?? 9 }, uLite: { value: o.mobile ? 1 : 0 }, uDust: { value: 0 }, uRune: { value: 0 } };
  return matGet('GR2', u, () => new THREE.ShaderMaterial({ uniforms: u, vertexShader: GROUND_VS, fragmentShader: GROUND_FS, depthTest: true, depthWrite: false,
    polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2, ...PREMUL }));
}
// 建一片地面痕跡（先藏起來）；set(...) 每格更新；lift() 讓它在任何縮放下都離地約 1.5 公分
function groundMark(parent, o) {
  const m = groundMat(o), mesh = ro(new THREE.Mesh(geoC('gmark', () => new THREE.PlaneGeometry(2, 2, 1, 1).rotateX(-Math.PI / 2)), m), 'ground');
  mesh.scale.set(o.maxR, 1, o.maxR); mesh.frustumCulled = false; mesh.visible = false; parent.add(mesh);
  const u = m.uniforms, ws = new V3();
  return {
    mesh, u,
    set(rv, glow, op, dust, rune) { u.uR.value = rv; u.uGlow.value = glow; u.uOpacity.value = op; u.uDust.value = dust; u.uRune.value = rune; mesh.visible = op > 0.003; },
    lift(y = 0) { mesh.parent.updateWorldMatrix(true, false); mesh.parent.getWorldScale(ws); mesh.position.y = y + 0.015 / Math.max(ws.y, 1e-4); },
  };
}

// ───────────── 共用小工具 ─────────────
const _q = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _m = new THREE.Matrix4(), _v = new V3(), _v2 = new V3(), _s = new V3(), _e = new THREE.Euler(), _Z = new V3(0, 0, 1);
function setInst(im, i, p, q, s) { _s.set(s, s, s); _m.compose(p, q, _s); im.setMatrixAt(i, _m); }
function setInstS(im, i, p, q, sv) { _m.compose(p, q, sv); im.setMatrixAt(i, _m); }
function hideInst(im, i) { _m.makeScale(0, 0, 0); im.setMatrixAt(i, _m); }
// 把「世界方向」換成某個物件的本地方向（只考慮旋轉）
function worldDirToLocal(o, dir, out) { o.updateWorldMatrix(true, false); o.getWorldQuaternion(_q2); return out.copy(dir).applyQuaternion(_q2.invert()).normalize(); }
function aimGroup(g, parent, dir) { const d = worldDirToLocal(parent, dir, _v2); g.quaternion.setFromUnitVectors(_Z, d); }
// 效能：共用的幾何（userData.shared）不釋放；材質收回材質池；InstancedMesh 自己的實例矩陣緩衝順便釋放
function disposeAll(obj) { obj.traverse(o => { if (o.geometry && !o.geometry.userData.shared) o.geometry.dispose(); if (o.isInstancedMesh) o.dispose(); if (o.material) (Array.isArray(o.material) ? o.material : [o.material]).forEach(matPut); }); }
// 每個特效回傳的 { obj, update, dispose }：dispose 可能被主程式呼叫兩次（第二次不做事）；dispose 之後的 update 不再動材質（材質可能已經被下一個特效拿去用）
function handle(obj, update, extra) {
  let dead = false;
  return Object.assign({ obj, update(t, dt, state) { return dead ? false : update(t, dt, state); }, dispose() { if (dead) return; dead = true; disposeAll(obj); obj.removeFromParent(); } }, extra);
}
const showOp = (mesh, op) => { mesh.visible = op >= .003; };   // 效能：塵／拖尾的透明度小於 0.003 時著色器本來就整片丟掉 → 乾脆不畫（畫面一樣）
function setTime(mats, t) { for (const m of mats) if (m.uniforms.uTime) m.uniforms.uTime.value = t; }

// 幾團乾淨的塵（低面數球，往外擴散、淡出）
function makePuffs(root, R, o) {
  const { n = 6, mobile = false, r0 = 0.12, r1 = 0.45, dist = 0.5, up = 0.15, a = null, b = null, seed = 1, opa = 0.45, plane = null } = o;
  const geo = geoC('puff', () => new THREE.IcosahedronGeometry(1, 1));
  const list = []; for (let i = 0; i < n; i++) {
    const m = dustMat({ a, b, seed: seed + i * 3.1, nf: 2.2 }); const mesh = ro(new THREE.Mesh(geo, m), 'dust'); mesh.frustumCulled = false; root.add(mesh);
    const d = randDir(R).clone(); if (plane === 'xz') d.y = Math.abs(d.y) * 0.4 + 0.15; d.y += up; d.normalize();
    list.push({ mesh, m, d, k: 0.7 + R() * 0.6, sq: new V3(1 + R() * 0.3, 0.8 + R() * 0.3, 1 + R() * 0.3) });
  }
  return {
    list,
    set(t, life, origin = null, scaleK = 1, tm = 0) {
      for (const p of list) {
        const u = clamp01(t / life); if (t < 0) { p.mesh.visible = false; continue; } p.mesh.visible = true;
        const e = 1 - Math.pow(1 - u, 2.2);
        p.mesh.position.copy(p.d).multiplyScalar(dist * p.k * e * scaleK); if (origin) p.mesh.position.add(origin);
        p.mesh.scale.copy(p.sq).multiplyScalar((r0 + (r1 - r0) * e) * p.k * scaleK);
        p.m.uniforms.uOpacity.value = opa * smooth(0, 0.12, u) * (1 - smooth(0.35, 1, u)); showOp(p.mesh, p.m.uniforms.uOpacity.value);
        p.m.uniforms.uEdge.value = 0.18 + 0.35 * u;    // 越散越稀，邊緣一絲一絲
        p.m.uniforms.uTime.value = tm + t;
      }
    }
  };
}

const RO = { ground: 10, rock: 20, dust: 30, trail: 25, glint: 35, glow: 40 };   // 各圖層的 renderOrder（相對值，遊戲可整體加 offset）
function ro(o, k) { o.renderOrder = RO[k]; nearHook(o); return o; }
// 光絲：頭在 head、沿 dir（單位向量）往後拖 len 長、粗 w
function setStreak(im, i, head, dir, w, len) { _q.setFromUnitVectors(_Z, dir); _s.set(w, w, Math.max(len, 1e-4)); _m.compose(head, _q, _s); im.setMatrixAt(i, _m); }
// 碎石落地彈跳（解析解、不配置物件；跟 fx1 同一套）：從地面上 h 高、往上速度 vy 拋出，回傳此刻離地高度
function bounceY(h, vy, g, t, e = 0.36) {
  let v = vy, y0 = Math.max(h, 0);
  for (let b = 0; b < 4; b++) {
    const ti = (v + Math.sqrt(v * v + 2 * g * y0)) / g;
    if (t < ti) return y0 + v * t - 0.5 * g * t * t;
    t -= ti; v = e * (g * ti - v); y0 = 0; if (v < 0.25) return 0;
  }
  return 0;
}
const _vel = new V3(), _hd = new V3();

// 一包「刃狀岩片四散」：岩片順著飛行方向（尖端朝前）、繞自己的長軸翻轉；給爆炸、漩渦塌縮、石柱噴發共用
function makeBladeBurst(root, R, o) {
  let { n = 20, sizeMin = 0.08, sizeMax = 0.2, speed = [2.6, 4.4], up = 0.3, drag = 3, grav = 5.5, mobile = false, seed = 3, heat = 0.6, clipY, plane = null, crack = 1, geo = 0 } = o;
  if (mobile) n = Math.max(3, Math.ceil(n / 2));
  const g = bladeGeoC({ seed, lf: 0.5, lb: 0.32, w: 0.17, th: 0.07, n: mobile ? 5 : 6 }, o.site || '');
  const mat = rockMat({ seed, crack, geo, cw: 1.3, cs: 3.2, mobile, heat, clipY, inst: true });
  const im = ro(new THREE.InstancedMesh(g, mat, n), 'rock'); im.frustumCulled = false; root.add(im);
  const P = []; for (let i = 0; i < n; i++) {
    const d = randDir(R).clone(); if (plane === 'xz') d.y = Math.abs(d.y) * 0.5 + 0.35; d.y += up; d.normalize();
    P.push({ d, v: speed[0] + (speed[1] - speed[0]) * R(), s: sizeMin + (sizeMax - sizeMin) * Math.pow(R(), 1.4), r0: R() * TAU, w: (R() - 0.5) * 14, o: randDir(R).clone().multiplyScalar(0.1 * R()), sw: 0.75 + R() * 0.35 });
  }
  return {
    im, mat,
    set(t, life, origin = null, scaleK = 1) {
      if (t < 0 || t >= life) { im.visible = false; return; } im.visible = true;
      for (let i = 0; i < n; i++) {
        const p = P[i], ex = Math.exp(-drag * t), k = (1 - ex) / drag;
        _v.copy(p.o).addScaledVector(p.d, p.v * k * scaleK); _v.y -= 0.5 * grav * t * t * scaleK; if (origin) _v.add(origin);
        _vel.copy(p.d).multiplyScalar(p.v * ex); _vel.y -= grav * t; if (_vel.lengthSq() < 1e-6) _vel.copy(p.d); _vel.normalize();
        _q.setFromUnitVectors(_Z, _vel); _q2.setFromAxisAngle(_Z, p.r0 + p.w * t); _q.multiply(_q2);
        const sc = p.s * scaleK * (1 - smooth(life * 0.6, life, t));
        _s.set(sc * p.sw, sc * p.sw, sc * 1.6); setInstS(im, i, _v, _q, _s);
      }
      im.instanceMatrix.needsUpdate = true;
    }
  };
}
// 灰燼碎屑（深色八面體）
function makeAsh(root, R, o) {
  let { n = 36, size = [0.016, 0.036], speed = [3.5, 6], up = 0.2, drag = 2.5, grav = 6, col = ASH_G, plane = null } = o;
  if (o.mobile) n = Math.max(3, Math.ceil(n / 2));
  const mat = rockMat({ plain: true, mobile: o.mobile, clipY: o.clipY, inst: true });
  const im = ro(new THREE.InstancedMesh(gritGeoC(col), mat, n), 'rock'); im.frustumCulled = false; root.add(im);
  const P = []; for (let i = 0; i < n; i++) { const d = randDir(R).clone(); if (plane === 'xz') d.y = Math.abs(d.y) * 0.6 + 0.3; d.y += up; d.normalize(); P.push({ d, v: speed[0] + (speed[1] - speed[0]) * R(), s: size[0] + (size[1] - size[0]) * R(), ax: randDir(R).clone(), w: 10 + R() * 20, delay: R() * 0.05, sq: 0.35 + R() * 0.4 }); }
  return {
    im, mat,
    set(t, life, origin = null, scaleK = 1) {
      if (t < 0 || t >= life + 0.05) { im.visible = false; return; } im.visible = true;
      for (let i = 0; i < n; i++) {
        const p = P[i], tt = t - p.delay; if (tt < 0) { hideInst(im, i); continue; }
        const k = (1 - Math.exp(-drag * tt)) / drag;
        _v.copy(p.d).multiplyScalar(p.v * k * scaleK); _v.y -= 0.5 * grav * tt * tt * scaleK; if (origin) _v.add(origin);
        _q.setFromAxisAngle(p.ax, p.w * tt);
        const sc = p.s * scaleK * (1 - smooth(life * 0.55, life, tt)); _s.set(sc, sc * p.sq, sc); setInstS(im, i, _v, _q, _s);   // 扁的灰燼片
      }
      im.instanceMatrix.needsUpdate = true;
    }
  };
}
// 琥珀火星／光絲往外噴：順著速度拉長，越慢越短
function makeSparks(root, R, o) {
  let { n = 20, speed = [3, 6], up = 0.2, drag = 3.5, grav = 2, len = [0.08, 0.25], w = [0.008, 0.016], plane = null, delay = 0.04, mobile = false, col, op = 1 } = o;
  if (mobile) n = Math.max(3, Math.ceil(n / 2));
  const mat = glintMat({ inst: true, col, alpha: 0.5 });
  const im = ro(new THREE.InstancedMesh(streakGeoC(), mat, n), 'glint'); im.frustumCulled = false; root.add(im);
  const P = []; for (let i = 0; i < n; i++) { const d = randDir(R).clone(); if (plane === 'xz') d.y = Math.abs(d.y) * 0.6 + 0.3; d.y += up; d.normalize(); P.push({ d, v: speed[0] + (speed[1] - speed[0]) * R(), len: len[0] + (len[1] - len[0]) * R(), w: w[0] + (w[1] - w[0]) * R(), dl: R() * delay }); }
  return {
    im, mat,
    set(t, life, origin = null, scaleK = 1) {
      if (t < 0 || t >= life + delay) { im.visible = false; return; } im.visible = true;
      mat.uniforms.uOpacity.value = op;
      for (let i = 0; i < n; i++) {
        const p = P[i], tt = t - p.dl; if (tt < 0) { hideInst(im, i); continue; }
        const ex = Math.exp(-drag * tt), k = (1 - ex) / drag;
        _v.copy(p.d).multiplyScalar(p.v * k * scaleK); _v.y -= 0.5 * grav * tt * tt * scaleK; if (origin) _v.add(origin);
        _vel.copy(p.d).multiplyScalar(p.v * ex); _vel.y -= grav * tt; const sp = _vel.length(); if (sp < 1e-5) _vel.copy(p.d); else _vel.multiplyScalar(1 / sp);
        const f = 1 - smooth(life * 0.45, life, tt);
        setStreak(im, i, _v, _vel, p.w * scaleK * (0.4 + 0.6 * f), p.len * scaleK * Math.max(0.2, Math.min(1, sp / p.v)) * f);
      }
      im.instanceMatrix.needsUpdate = true;
    }
  };
}

// ═════════════ 1. 元素物件：浮在掌上的玄武岩符文球 ═════════════
// 多切面的黑色岩球（琥珀符文縫＋岩板刻紋）＋外圍的符文星盤（細圈、刻度、十字線）＋繞轉的岩刃＋往上飄的火星＋落下的灰燼
export function createOrb(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 11, R = mulberry32(seed);
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const spin = new THREE.Group(); root.add(spin);
  // 注意：fusion.js 會找第一個有 uCrack 的網格當「主石」（量包圍盒、關掉縫）→ 主石要是第一個
  const rock = ro(new THREE.Mesh(
    rockGeoC({ detail: mob ? 2 : 3, seed, size: [1.02, 0.98, 1], cuts: 24, cutMin: 0.74, cutVar: 0.1, rough: 0.1, freq: 1.1, base: [0.14, 0.14, 0.15], tintVar: 0.06 }, 'orb2'),
    rockMat({ seed, crack: 1, geo: 0.6, heat: 0.5, cw: 0.9, cs: 2.6, mobile: mob })), 'rock');
  spin.add(rock);
  // 符文星盤
  const haloG = new THREE.Group(); root.add(haloG);
  const hmat = glintMat({ mode: 1, col: [1, 0.56, 0.2], alpha: 0.5 });
  const halo = ro(new THREE.Mesh(geoC('orbHalo' + mob, () => haloGeo(mob)), hmat), 'glint'); halo.frustumCulled = false; haloG.add(halo);
  // 繞轉的岩刃
  const NO = mob ? 4 : 7;
  const omat = rockMat({ seed: seed + 9, crack: 1, heat: 0.5, cw: 1.4, cs: 3.5, mobile: mob, inst: true });
  const orbit = ro(new THREE.InstancedMesh(bladeGeoC({ seed: seed + 9, lf: 0.5, lb: 0.3, w: 0.16, th: 0.06, n: 5 }, 'orb'), omat, NO), 'rock'); orbit.frustumCulled = false; root.add(orbit);
  const OP = []; for (let i = 0; i < NO; i++) OP.push({ r: 0.66 + R() * 0.2, a: i / NO * TAU + R() * 0.5, w: 0.35 + R() * 0.3, y: (R() - 0.5) * 0.3, tl: (R() - 0.5) * 0.6, s: 0.1 + R() * 0.07, r0: R() * TAU });
  // 火星（往上飄）
  const NE = mob ? 8 : 16;
  const emat = glintMat({ inst: true, alpha: 0.5 });
  const emb = ro(new THREE.InstancedMesh(streakGeoC(), emat, NE), 'glint'); emb.frustumCulled = false; root.add(emb);
  const EP = []; for (let i = 0; i < NE; i++) { const d = randDir(R).clone(); d.y = Math.abs(d.y) * 0.8 - 0.1; d.normalize(); EP.push({ d, per: 0.9 + R() * 0.8, ph: R(), len: 0.035 + R() * 0.04, w: 0.007 + R() * 0.006, sw: R() * 6 }); }
  // 灰燼（慢慢落下、翻轉）
  const NA = mob ? 6 : 12;
  const amat = rockMat({ plain: true, mobile: mob, inst: true });
  const ash = ro(new THREE.InstancedMesh(gritGeoC(ASH_G), amat, NA), 'rock'); ash.frustumCulled = false; root.add(ash);
  const AP = []; for (let i = 0; i < NA; i++) AP.push({ per: 1.2 + R() * 1.2, ph: R(), x: (R() - 0.5) * 0.6, z: (R() - 0.5) * 0.6, s: 0.016 + R() * 0.02, ax: randDir(R).clone(), dx: (R() - 0.5) * 0.2, dz: (R() - 0.5) * 0.2 });
  // 飛行拖尾：灰燼塵
  const trailG = new THREE.Group(); root.add(trailG);
  const tmat = trailMat({ len: 1.8, speed: 7, seed, streak: 3, a: ASH_A, b: ASH_B });
  const trail = ro(new THREE.Mesh(coneGeoC(1.8, 0.22, 0.42, mob ? 10 : 14, mob ? 5 : 8), tmat), 'trail'); trail.frustumCulled = false; trailG.add(trail);
  const mats = [rock.material, omat, amat, tmat];
  let fly = 0; const dl = new V3(0, 0, -1), down = new V3(), upL = new V3();
  return handle(obj, (t, dt = 1 / 60, state = {}) => {
      setTime(mats, t);
      const heat = state.heat ?? 0;
      rock.material.uniforms.uHeat.value = 0.45 + heat * 0.8 + 0.18 * Math.sin(t * 2.3) + 0.06 * Math.sin(t * 5.1);   // 符文縫的光在呼吸
      omat.uniforms.uHeat.value = 0.4 + heat * 0.6;
      spin.rotation.set(Math.sin(t * 0.71) * 0.09, t * 0.35, Math.sin(t * 0.53) * 0.07);
      spin.position.y = Math.sin(t * 1.4) * 0.018;
      fly += ((state.flying ? 1 : 0) - fly) * Math.min(1, (dt || 0.016) * 10);
      if (state.flying && state.dir) worldDirToLocal(root, state.dir, dl);
      trailG.quaternion.setFromUnitVectors(_Z, dl);
      trail.visible = fly > 0.02; tmat.uniforms.uOpacity.value = fly * 0.6;
      haloG.rotation.set(Math.sin(t * 0.4) * 0.3, Math.sin(t * 0.29) * 0.5, t * 0.15);
      hmat.uniforms.uTime.value = t * 0.06; hmat.uniforms.uOpacity.value = (0.5 + 0.1 * Math.sin(t * 3)) * (1 - fly * 0.8); halo.visible = hmat.uniforms.uOpacity.value > 0.003;
      worldDirToLocal(root, _v.set(0, -1, 0), down); upL.copy(down).negate();
      for (let i = 0; i < NO; i++) {   // 岩刃沿略傾斜的軌道繞轉，尖端朝前進方向
        const o = OP[i], a = o.a + t * o.w;
        _v.set(Math.cos(a) * o.r, o.y + Math.sin(a) * o.tl * o.r + Math.sin(t * 1.3 + i) * 0.03, Math.sin(a) * o.r);
        _v.addScaledVector(dl, -fly * 0.25 * (1 + Math.sin(a)));
        _vel.set(-Math.sin(a), Math.cos(a) * o.tl, Math.cos(a)).normalize();
        _q.setFromUnitVectors(_Z, _vel); _q2.setFromAxisAngle(_Z, o.r0 + t * 0.8); _q.multiply(_q2);
        _s.set(o.s * 0.8, o.s * 0.8, o.s * 1.4); setInstS(orbit, i, _v, _q, _s);
      }
      orbit.instanceMatrix.needsUpdate = true;
      for (let i = 0; i < NE; i++) {   // 火星：從岩球表面冒出、往上飄、淡出；飛行時往後拖長
        const c = EP[i], ph = (t / c.per + c.ph) % 1, age = ph * c.per;
        _v.copy(c.d).multiplyScalar(0.46 + 0.1 * ph).addScaledVector(upL, 0.5 * age).addScaledVector(dl, -fly * 2.2 * age);
        _v.x += Math.sin(t * 2 + c.sw) * 0.02 * ph;
        _vel.copy(upL).multiplyScalar(0.5).addScaledVector(c.d, 0.1).addScaledVector(dl, -fly * 2.2).normalize();
        const f = Math.sin(ph * Math.PI);
        setStreak(emb, i, _v, _vel, c.w * f, c.len + fly * 0.3 * f);
      }
      emb.instanceMatrix.needsUpdate = true;
      for (let i = 0; i < NA; i++) {   // 灰燼
        const c = AP[i], ph = (t / c.per + c.ph) % 1, age = ph * c.per;
        _v.set(c.x + c.dx * age, -0.36, c.z + c.dz * age).addScaledVector(down, 0.5 * 0.9 * age * age + 0.1 * age).addScaledVector(dl, -fly * 2.4 * age);
        _q.setFromAxisAngle(c.ax, age * 4 + i);
        const sc = c.s * (1 - ph) * (ph < 0.08 ? ph / 0.08 : 1); _s.set(sc, sc * 0.4, sc); setInstS(ash, i, _v, _q, _s);
      }
      ash.instanceMatrix.needsUpdate = true;
      return true;
    });
}

// ═════════════ 2. 岩彈：疊層的玄武岩刃＋往後拖的琥珀光絲 ═════════════
const isVR0 = (r, cam) => !!((r.xr && r.xr.isPresenting) || (cam.isPerspectiveCamera && cam.fov >= 55));
export function createBolt(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 21, R = mulberry32(seed);
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const aim = new THREE.Group(); root.add(aim);
  const shardG = new THREE.Group(); aim.add(shardG);
  const blade = ro(new THREE.Mesh(bladeGeoC({ seed, lf: 0.62, lb: 0.38, w: 0.2, th: 0.11, n: mob ? 5 : 7, jit: 0.35, kink: 0.42 }, 'bolt'),
    rockMat({ seed, crack: 1, geo: 0.45, heat: 0.75, cw: 1.1, cs: 2.8, mobile: mob })), 'rock');
  blade.scale.setScalar(0.5); shardG.add(blade);
  // 疊在主刃後面的三片小岩板（像概念圖那樣一層層）
  const pmat = rockMat({ seed: seed + 4, crack: 1, heat: 0.6, cw: 1.3, cs: 3.4, mobile: mob, inst: true });
  const plates = ro(new THREE.InstancedMesh(bladeGeoC({ seed: seed + 4, lf: 0.5, lb: 0.4, w: 0.2, th: 0.06, n: 5 }, 'boltP'), pmat, 3), 'rock'); plates.frustumCulled = false; shardG.add(plates);
  [[0.0, 0.05, -0.07, 0.22, 0.12], [0.05, -0.03, -0.11, 0.2, -0.2], [-0.05, 0.0, -0.13, 0.18, 0.3]].forEach(([x, y, z, s, rz], i) => { _v.set(x, y, z); _q.setFromEuler(_e.set((R() - 0.5) * 0.15, (R() - 0.5) * 0.2, rz)); _s.set(s, s, s); setInstS(plates, i, _v, _q, _s); });
  // 森林／MR：整組岩彈 ×2.2（在 render 前依鏡頭決定，第一格就生效）
  { const h0 = blade.onBeforeRender; blade.onBeforeRender = (r, sc, cam) => { h0 && h0(r, sc, cam); const k = isVR0(r, cam) ? 2.2 : 1; if (aim.scale.x !== k) { aim.scale.setScalar(k); aim.updateMatrixWorld(true); } }; }
  const tmat = trailMat({ len: 1.5, speed: 8, seed, streak: 2.2, puff: 1, pf: 0.9, a: ASH_A, b: ASH_B });
  const trail = ro(new THREE.Mesh(coneGeoC(1.5, 0.08, 0.3, mob ? 8 : 12, mob ? 5 : 8), tmat), 'trail'); trail.frustumCulled = false; aim.add(trail);
  // 琥珀光絲：從刃的後緣剝出、往後流
  const NS = mob ? 12 : 26;
  const smat = glintMat({ inst: true, alpha: 0.5 });
  const streaks = ro(new THREE.InstancedMesh(streakGeoC(), smat, NS), 'glint'); streaks.frustumCulled = false; aim.add(streaks);
  const SP = []; for (let i = 0; i < NS; i++) { const a = R() * TAU, r = 0.02 + R() * 0.12; SP.push({ x: Math.cos(a) * r, y: Math.sin(a) * r * 0.6, per: 0.2 + R() * 0.2, ph: R(), v: 2.4 + R() * 2.2, len: 0.16 + R() * 0.34, w: 0.007 + R() * 0.007, sp: 0.6 + R() * 1.2 }); }
  const NA = mob ? 8 : 16;
  const amat = rockMat({ plain: true, mobile: mob, inst: true });
  const ash = ro(new THREE.InstancedMesh(gritGeoC(ASH_G), amat, NA), 'rock'); ash.frustumCulled = false; aim.add(ash);
  const AP = []; for (let i = 0; i < NA; i++) AP.push({ per: 0.28 + R() * 0.2, ph: R(), r: randDir(R).clone(), s: 0.014 + R() * 0.018, ax: randDir(R).clone(), v: 2 + R() * 1.6 });
  const mats = [blade.material, pmat, tmat, amat];
  applyNear(obj, nearOpt(opts, [0.25, 0.6]));
  const dir = new V3(0, 0, -1), down = new V3(), back = new V3(0, 0, -1);
  if (opts.dir) dir.copy(opts.dir);
  return handle(obj, (t, dt, state = {}) => {
      setTime(mats, t);
      if (state.dir) dir.copy(state.dir);
      tmat.uniforms.uOpacity.value = 0.5 * smooth(0, 0.08, t);
      aimGroup(aim, root, dir);
      shardG.rotation.z = t * 4.5; blade.rotation.x = Math.sin(t * 9) * 0.06;
      blade.material.uniforms.uHeat.value = 0.75 + 0.15 * Math.sin(t * 17);
      worldDirToLocal(aim, _v.set(0, -1, 0), down);
      for (let i = 0; i < NS; i++) {
        const p = SP[i], ph = (t / p.per + p.ph) % 1, age = ph * p.per, f = 1 - ph;
        _v.set(p.x * (1 + age * p.sp * 4), p.y * (1 + age * p.sp * 4), -0.12 - p.v * age).addScaledVector(down, 0.6 * age * age);
        _vel.set(p.x * p.sp * 0.6, p.y * p.sp * 0.6, 1).normalize();
        setStreak(streaks, i, _v, _vel, p.w * (0.5 + 0.5 * f), p.len * (0.3 + 0.7 * Math.min(1, ph * 4)) * f);
      }
      streaks.instanceMatrix.needsUpdate = true;
      for (let i = 0; i < NA; i++) {
        const p = AP[i], ph = (t / p.per + p.ph) % 1, age = ph * p.per;
        _v.set(p.r.x * 0.05, p.r.y * 0.05, -0.1).addScaledVector(back, p.v * age);
        _v.x += p.r.x * age * 0.5; _v.y += p.r.y * age * 0.5; _v.addScaledVector(down, 2.5 * age * age);
        _q.setFromAxisAngle(p.ax, age * 20 + i); const sc = p.s * (1 - ph * ph); _s.set(sc, sc * 0.45, sc); setInstS(ash, i, _v, _q, _s);
      }
      ash.instanceMatrix.needsUpdate = true;
      return true;
    });
}

// ═════════════ 3. 命中爆炸：岩刃放射炸開＋琥珀火星＋灰燼 ═════════════
export function createExplosion(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 31, R = mulberry32(seed), LIFE = opts.life ?? 0.55;
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const shards = makeBladeBurst(root, R, { n: mob ? 12 : 20, mobile: mob, seed, site: 'exp', sizeMin: 0.14, sizeMax: 0.34, speed: [2.4, 4.4], heat: 0.9, geo: 0.3 });
  const ash = makeAsh(root, R, { n: mob ? 18 : 36, mobile: mob, speed: [3, 6.5] });
  const sparks = makeSparks(root, R, { n: mob ? 14 : 28, mobile: mob, speed: [4, 8], len: [0.12, 0.38], w: [0.008, 0.016], drag: 4, grav: 2.5 });
  const puffs = makePuffs(root, R, { n: mob ? 2 : 3, mobile: mob, seed, r0: 0.1, r1: 0.34, dist: 0.3, opa: 0.38, a: ASH_A, b: ASH_B });
  const flash = ro(glowMesh([1, 0.5, 0.15], 0.8, mob), 'glow'); root.add(flash);
  const mats = [shards.mat, ash.mat];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  const capS0 = scaleCap(root, S, 0.45, shards.im, 1.6);   // 碎片外緣不超過離鏡頭距離的 0.45 倍；直式整團縮小
  // 地面痕跡（2026-12-10）：只有遊戲直接放的爆炸（有 opts.normal；融合技裡借用的爆炸不畫，例如浮空的巨岩爆）、森林／MR（地面＝世界 y=0）、
  //   而且爆炸中心離地夠近（< 0.8 倍半徑）才畫：放在爆炸正下方的地上、永遠水平，離地越高越小
  const gm = opts.normal ? groundMark(obj, { seed: seed + 4, maxR: 1.2, k: 7, mobile: mob }) : null;
  const _gw = new V3(), _gs = new V3(), _gq = new THREE.Quaternion();
  const placeMark = (t) => {
    if (LASTCAM.ok && !(LASTCAM.xr || (LASTCAM.persp && LASTCAM.fov >= 55))) { gm.mesh.visible = false; return; }   // 鏡頭／AR 模式：不知道地面在哪 → 不畫
    obj.updateWorldMatrix(true, false); obj.getWorldPosition(_gw); root.updateWorldMatrix(false, false); root.getWorldScale(_gs); const ws = _gs.x, hk = 1 - clamp01(_gw.y / (0.8 * ws));
    if (hk <= 0) { gm.mesh.visible = false; return; }
    _gw.y = 0.015; obj.worldToLocal(gm.mesh.position.copy(_gw)); gm.mesh.quaternion.copy(obj.getWorldQuaternion(_gq)).invert();
    obj.getWorldScale(_gs); const Rw = 1.15 * ws * (0.55 + 0.45 * hk); gm.mesh.scale.set(Rw / _gs.x, 1 / _gs.y, Rw / _gs.z);
    gm.set(1.2 * Math.min(1, t * 9), 0.3 + 1.1 * Math.exp(-t * 3), smooth(0, 0.04, t) * (1 - smooth(LIFE * 0.75, LIFE, t)), 0.25 + 0.6 * smooth(0.03, 0.2, t), 0.75 * smooth(0.05, 0.2, t));
  };
  // 森林／MR：主程式有時把爆炸中心放在地面下（奧義×3.4 時 y≈-1.7），縮小後整團埋在地下看不到 → 中心至少抬到地面上 0.3 公尺
  const _wp = new V3(), _ws2 = new V3(); let slowK = 0;
  const capS = () => { capS0(slowK > 1 ? 0.65 : 0.45); root.position.set(0, 0, 0);
    if (!LASTCAM.ok || !(LASTCAM.xr || (LASTCAM.persp && LASTCAM.fov >= 55))) return;
    root.updateWorldMatrix(true, false); root.getWorldPosition(_wp); if (_wp.y >= 0.3) return; obj.getWorldScale(_ws2); root.position.y = (0.3 - _wp.y) / Math.max(_ws2.y, 1e-6); };
  return handle(obj, (t) => {
      // 主程式給很大的縮放（奧義等大招落地，世界縮放 > 4）時，整段慢 1.8 倍播
      if (slowK === 0) { root.updateWorldMatrix(true, false); root.getWorldScale(_ws2); slowK = _ws2.x > 4 ? 1.8 : 1; }
      t /= slowK;
      setTime(mats, t); capS(); if (gm) placeMark(t);
      shards.mat.uniforms.uHeat.value = 0.3 + 1.0 * Math.exp(-t * 5);
      shards.set(t, LIFE); ash.set(t, LIFE); sparks.set(t, LIFE * 0.85); puffs.set(t, LIFE * 1.05);
      glowSet(flash, Math.exp(-t * 26) * 0.6, 0.4 + t * 2.5);
      return t < LIFE + 0.02;
    });
}

// ═════════════ 4. 地裂環：一圈圈岩刃斜斜破土＋浮空符文圈往外擴 ═════════════
export function createNova(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 41, R = mulberry32(seed), LIFE = 1.0, MAXR = 2.2, WAVE = 4.0;
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  // 地面痕跡（2026-12-10）：跟著震波裂開的焦黑地面＋硬邊裂紋＋沿裂紋的琥珀符文刻線（配合上面浮空的刻度符文圈），最後 25% 淡出
  const gm = groundMark(root, { seed, maxR: 2.3, k: 9, mobile: mob });
  const rings = mob ? [[0.5, 6], [1.0, 8], [1.55, 9]] : [[0.48, 7], [0.95, 9], [1.42, 11], [1.9, 12]];
  const NS = rings.reduce((a, r) => a + r[1], 0);
  const smat = rockMat({ seed: seed + 1, crack: 1, geo: 0.35, heat: 0.9, cw: 1.1, cs: 2.2, mobile: mob, clipY: 0, wnoise: true, base: 0.8, inst: true });
  const geoA = prismGeoC({ base: [0.13, 0.13, 0.14], sides: 4, r: 0.5, h: 1, seed: seed + 1, jit: 0.45, tip: 0.6, tilt: 0.18, hs: 2, taper: 0.5 }, 0, 'nv');
  const geoB = prismGeoC({ base: [0.12, 0.12, 0.13], sides: 5, r: 0.5, h: 1, seed: seed + 2, jit: 0.4, tip: 0.5, tilt: 0.15, hs: 2, taper: 0.45 }, 0, 'nv');
  const half = Math.ceil(NS / 2);
  const slA = ro(new THREE.InstancedMesh(geoA, smat, half), 'rock'), slB = ro(new THREE.InstancedMesh(geoB, smat, NS - half), 'rock');
  slA.frustumCulled = slB.frustumCulled = false; root.add(slA, slB);
  const SL = []; for (const [rr, n] of rings) for (let i = 0; i < n; i++) {
    const a = (i + R() * 0.4) / n * TAU + rr * 2, r = rr + (R() - 0.5) * 0.12, h = (0.34 + R() * 0.3) * (0.8 + rr * 0.22);
    SL.push({ a, r, h, tk: r / WAVE, sx: (0.32 + R() * 0.16) * (0.8 + rr * 0.15), sz: (0.22 + R() * 0.12) * (0.8 + rr * 0.15), tilt: 0.35 + R() * 0.4, yaw: R() * TAU, roll: (R() - 0.5) * 0.4 });
  }
  // 浮空符文圈（離地 6 公分，跟著震波往外擴）
  const rmat = glintMat({ mode: 1, col: [1, 0.55, 0.18], alpha: 0.55 });
  const ring = ro(new THREE.Mesh(geoC('novaRune' + mob, () => runeRingGeo(mob)), rmat), 'glint'); ring.frustumCulled = false; root.add(ring);
  // 震波前緣往上竄的琥珀光絲
  const NE = mob ? 10 : 22;
  const emat = glintMat({ inst: true, alpha: 0.5 });
  const emb = ro(new THREE.InstancedMesh(streakGeoC(), emat, NE), 'glint'); emb.frustumCulled = false; root.add(emb);
  const EP = []; for (let i = 0; i < NE; i++) { const r = 0.3 + R() * MAXR * 0.85; EP.push({ a: R() * TAU, r, tk: r / WAVE + R() * 0.05, vy: 2 + R() * 1.8, vo: 0.2 + R() * 0.4, len: 0.14 + R() * 0.24, w: 0.008 + R() * 0.007 }); }
  // 灰燼塵環
  const torMat = dustMat({ seed: seed + 2, nf: 3.2, edge: 0.25, a: ASH_A, b: ASH_B });
  const torus = ro(new THREE.Mesh(geoC('novaTorus' + mob, () => new THREE.TorusGeometry(1, 0.13, 6, mob ? 24 : 36).rotateX(Math.PI / 2)), torMat), 'dust'); torus.frustumCulled = false; root.add(torus);
  // 被震飛、落地彈跳的黑色碎屑
  const NG = mob ? 14 : 30;
  const gmat2 = rockMat({ plain: true, mobile: mob, clipY: -0.02, inst: true });
  const grit = ro(new THREE.InstancedMesh(gritGeoC(ASH_G), gmat2, NG), 'rock'); grit.frustumCulled = false; root.add(grit);
  const GP = []; for (let i = 0; i < NG; i++) { const r = 0.2 + R() * MAXR * 0.9; GP.push({ a: R() * TAU, r, tk: r / WAVE, vy: 1.6 + R() * 2, vo: 0.3 + R() * 0.7, s: 0.025 + R() * 0.045, ax: randDir(R).clone() }); }
  const glow = ro(glowMesh([1, 0.5, 0.15], 1.0, mob), 'glow'); glow.position.y = 0.1; root.add(glow);
  const mats = [smat, torMat, gmat2];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  const capS = scaleCap(root, S, 0.75, slA, 2.5);   // 外緣不超過離鏡頭距離的 0.75 倍
  const up = new V3(0, 1, 0), tang = new V3(), pos = new V3(), sv = new V3();
  return handle(obj, (t) => {
      setTime(mats, t); capS();
      gm.lift(); gm.set(WAVE * 1.15 * t, 0.25 + 1.0 * Math.exp(-t * 2.4), smooth(0, 0.05, t) * (1 - smooth(0.75, 1.0, t)), 0.2 + 0.6 * smooth(0.05, 0.3, t) * (1 - smooth(0.5, 0.95, t)), smooth(0.08, 0.3, t) * (1 - 0.4 * smooth(0.5, 0.9, t)));
      for (let i = 0; i < NS; i++) {
        const s = SL[i], u = t - s.tk, im = i < half ? slA : slB, k = i < half ? i : i - half;
        if (u < 0) { hideInst(im, k); continue; }
        const H = s.h * 1.5;   // 含尖端的總高
        const rise = u < 0.16 ? easeOutBack(smooth(0, 0.16, u)) : 1;
        const lift = -H - 0.05 + (H - 0.03) * rise - (H + 0.1) * Math.pow(smooth(0.42, 0.78, u), 1.5);
        const tilt = s.tilt * (0.7 + 0.3 * rise);
        pos.set(Math.cos(s.a) * s.r, lift, Math.sin(s.a) * s.r);
        tang.set(-Math.sin(s.a), 0, Math.cos(s.a));
        _q.setFromAxisAngle(up, s.yaw); _q2.setFromAxisAngle(tang, -tilt); _q.premultiply(_q2);
        _q2.setFromAxisAngle(_v.set(Math.cos(s.a), 0, Math.sin(s.a)), s.roll); _q.premultiply(_q2);
        sv.set(s.sx, s.h, s.sz); setInstS(im, k, pos, _q, sv);
      }
      slA.instanceMatrix.needsUpdate = true; slB.instanceMatrix.needsUpdate = true;
      smat.uniforms.uHeat.value = 0.35 + 0.9 * Math.exp(-t * 2.5); smat.uniforms.uBase.value = 0.3 + 0.6 * Math.exp(-t * 2.2);
      const tr = Math.min(1, t / 0.6), TR = 0.2 + 2.15 * (1 - Math.pow(1 - tr, 2.4));
      ring.scale.set(TR, 1, TR); ring.position.y = 0.06; ring.rotation.y = t * 0.6;
      rmat.uniforms.uOpacity.value = smooth(0, 0.05, t) * (1 - smooth(0.45, 0.9, t)) * 0.7; ring.visible = rmat.uniforms.uOpacity.value > 0.003;
      const tr2 = Math.min(1, t / 0.75), TR2 = 0.2 + 2.2 * (1 - Math.pow(1 - tr2, 2));
      torus.scale.set(TR2, 1 + tr2 * 1.2, TR2); torus.position.y = 0.08 + 0.06 * tr2;
      torMat.uniforms.uOpacity.value = smooth(0, 0.08, t) * (1 - smooth(0.3, 0.95, t)) * 0.5; torMat.uniforms.uEdge.value = 0.25 + 0.3 * tr2; showOp(torus, torMat.uniforms.uOpacity.value);
      for (let i = 0; i < NE; i++) {
        const p = EP[i], u = t - p.tk; if (u < 0 || u > 0.5) { hideInst(emb, i); continue; }
        const vy = p.vy - 5 * u, f = 1 - smooth(0.2, 0.5, u);
        _v.set(Math.cos(p.a) * (p.r + p.vo * u), p.vy * u - 2.5 * u * u + 0.05, Math.sin(p.a) * (p.r + p.vo * u));
        _vel.set(Math.cos(p.a) * p.vo, Math.max(vy, 0.3), Math.sin(p.a) * p.vo).normalize();
        setStreak(emb, i, _v, _vel, p.w * (0.4 + 0.6 * f), p.len * f);
      }
      emb.instanceMatrix.needsUpdate = true;
      for (let i = 0; i < NG; i++) {
        const p = GP[i], u = t - p.tk; if (u < 0) { hideInst(grit, i); continue; }
        const ro2 = p.r + p.vo * u * Math.exp(-u * 1.5);
        _v.set(Math.cos(p.a) * ro2, p.s * 0.3 + bounceY(0, p.vy, 9.8, u), Math.sin(p.a) * ro2);
        _q.setFromAxisAngle(p.ax, u * 15 * Math.exp(-u * 2)); const sc = p.s * (1 - smooth(0.6, 0.85, u)); _s.set(sc, sc * 0.5, sc); setInstS(grit, i, _v, _q, _s);
      }
      grit.instanceMatrix.needsUpdate = true;
      glowSet(glow, Math.exp(-t * 8) * 0.4, 0.8 + t * 2.5);
      return t < LIFE + 0.05;
    });
}

// ═════════════ 5. 石柱：一叢尖銳的玄武岩刃破土而出（往外張開） ═════════════
export function createPillar(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 51, R = mulberry32(seed), LIFE = 2.0;
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const pmat = rockMat({ seed, crack: 1, geo: 0.4, heat: 0.7, cw: 1.0, cs: 2.0, ns: 0.85, mobile: mob, clipY: 0, wnoise: true, base: 1, inst: true });
  // 地面痕跡（2026-12-10）：岩刃破土處裂開的焦黑地面＋硬邊裂紋＋琥珀符文刻線，最後 25% 淡出
  const gm = groundMark(root, { seed: seed + 3, maxR: 2.0, k: 8, mobile: mob });
  // 中間最高（約 3），周圍矮一點、往外張；外圈再加幾片斜得很厲害的小岩刃
  const C = mob ? [[0, 0, 3.0, 0.3], [0.42, 0.1, 2.2, 0.26], [-0.36, 0.25, 2.5, 0.27], [0.05, -0.42, 1.9, 0.25], [-0.3, -0.3, 1.5, 0.22], [0.62, 0.45, 0.9, 0.18], [-0.66, -0.1, 0.8, 0.17]]
    : [[0, 0, 3.0, 0.3], [0.42, 0.1, 2.3, 0.26], [-0.38, 0.24, 2.6, 0.27], [0.06, -0.43, 2.0, 0.25], [-0.33, -0.3, 1.6, 0.22], [0.3, 0.45, 1.7, 0.23], [0.5, -0.35, 1.2, 0.2], [-0.55, -0.05, 1.1, 0.2],
      [0.72, 0.2, 0.85, 0.17], [-0.2, 0.68, 0.8, 0.16], [-0.7, 0.42, 0.7, 0.15], [0.25, -0.72, 0.75, 0.16]];
  const gA = prismGeoC({ base: [0.13, 0.13, 0.14], sides: 5, r: 1, h: 1, seed: seed + 1, jit: 0.3, tip: 0.38, tilt: 0.12, hs: 3, taper: 0.45 }, 0, 'pil');
  const gB = prismGeoC({ base: [0.12, 0.12, 0.13], sides: 4, r: 1, h: 1, seed: seed + 2, jit: 0.35, tip: 0.45, tilt: 0.15, hs: 3, taper: 0.5 }, 0, 'pil');
  const nA = Math.ceil(C.length / 2);
  const colA = ro(new THREE.InstancedMesh(gA, pmat, nA), 'rock'), colB = ro(new THREE.InstancedMesh(gB, pmat, C.length - nA), 'rock');
  colA.frustumCulled = colB.frustumCulled = false; root.add(colA, colB);
  const CP = C.map(([x, z, h, r], i) => { const d = Math.hypot(x, z); return { x, z, h, r, delay: i === 0 ? 0 : 0.03 + R() * 0.12 + (d > 0.6 ? 0.04 : 0), lean: d > 0 ? new V3(z, 0, -x).normalize() : new V3(1, 0, 0), la: 0.06 + d * 0.42 + (d > 0.6 ? 0.25 : 0), yaw: R() * TAU, sink: 0.05 + R() * 0.1 }; });
  const base = new V3(0, 0.05, 0);
  const burst = makeBladeBurst(root, R, { n: mob ? 10 : 18, mobile: mob, seed: seed + 2, site: 'pil', sizeMin: 0.09, sizeMax: 0.22, speed: [3, 5], up: 0.9, plane: 'xz', grav: 9, drag: 1.5, clipY: -0.05, heat: 0.6 });
  const ash = makeAsh(root, R, { n: mob ? 14 : 28, mobile: mob, plane: 'xz', speed: [3, 6], up: 0.8, grav: 9, clipY: -0.02 });
  // 從岩刃根部往上飄的火星
  const NE = mob ? 10 : 20;
  const emat = glintMat({ inst: true, alpha: 0.5 });
  const emb = ro(new THREE.InstancedMesh(streakGeoC(), emat, NE), 'glint'); emb.frustumCulled = false; root.add(emb);
  const EP = []; for (let i = 0; i < NE; i++) EP.push({ a: R() * TAU, r: 0.15 + R() * 0.55, h0: R() * 0.5, per: 0.7 + R() * 0.6, ph: R(), len: 0.05 + R() * 0.07, w: 0.007 + R() * 0.006, sw: R() * 6 });
  const ring = dustMat({ seed: seed + 5, nf: 3, edge: 0.25, a: ASH_A, b: ASH_B });
  const torus = ro(new THREE.Mesh(geoC('pillarTorus' + mob, () => new THREE.TorusGeometry(1, 0.2, 6, mob ? 24 : 32).rotateX(Math.PI / 2)), ring), 'dust'); torus.frustumCulled = false; root.add(torus);
  const puffs = makePuffs(root, R, { n: mob ? 2 : 3, mobile: mob, seed: seed + 9, r0: 0.2, r1: 0.5, dist: 0.9, up: 0, plane: 'xz', opa: 0.36, a: ASH_A, b: ASH_B });
  // 從岩刃上崩落、落地彈跳的碎片
  const NF = mob ? 5 : 10;
  const fmat = rockMat({ seed: seed + 7, crack: 1, heat: 0.5, cw: 1.5, cs: 3.5, mobile: mob, clipY: -0.01, inst: true });
  const fall = ro(new THREE.InstancedMesh(bladeGeoC({ seed: seed + 7, lf: 0.4, lb: 0.3, w: 0.2, th: 0.09, n: 5 }, 'pilF'), fmat, NF), 'rock'); fall.frustumCulled = false; root.add(fall);
  const FP = []; for (let i = 0; i < NF; i++) { const c = C[i % 6]; FP.push({ a: R() * TAU, c, y0: c[2] * (0.35 + R() * 0.45), t0: 0.55 + R() * 0.9, s: 0.07 + R() * 0.07, ax: randDir(R).clone() }); }
  const mats = [pmat, burst.mat, ash.mat, ring, fmat];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  const sv = new V3(), upV = new V3(0, 1, 0);
  let yMain = -3.4;
  // 森林／MR（公尺）裡最高的柱子不超過 2.3 公尺（約怪物身高 1.5 倍）
  let vrCam = null; const nh = colA.onBeforeRender; colA.onBeforeRender = (r, sc, cam) => { vrCam = !!((r.xr && r.xr.isPresenting) || (cam.isPerspectiveCamera && cam.fov >= 55)); nh(r, sc, cam); };
  const _ws = new V3();
  return handle(obj, (t) => {
      setTime(mats, t);
      { root.scale.setScalar(S); obj.updateWorldMatrix(true, false); obj.getWorldScale(_ws); const hw = C[0][2] * S * _ws.y; if ((vrCam ?? LAST_VR) && hw > 2.3) root.scale.setScalar(S * 2.3 / hw); }
      gm.lift(); gm.set(7 * Math.max(0, t - 0.1), 0.3 + 0.9 * Math.exp(-Math.max(0, t - 0.15) * 1.4), smooth(0.1, 0.16, t) * (1 - smooth(1.5, 1.95, t)), 0.25 + 0.6 * smooth(0.15, 0.45, t) * (1 - smooth(1.0, 1.8, t)), smooth(0.2, 0.5, t) * (1 - 0.35 * smooth(1.0, 1.6, t)));
      const shake = t < 0.6 ? Math.exp(-t * 5) * 0.03 : 0;
      for (let i = 0; i < CP.length; i++) { const p = CP[i];
        const im = i < nA ? colA : colB, k = i < nA ? i : i - nA, t0 = 0.12 + p.delay, H = p.h * 1.45;
        let y; if (t < t0) y = -H - 0.4; else if (t < t0 + 0.28) y = (-H - 0.4) * (1 - easeOutBack(smooth(t0, t0 + 0.28, t) ** 0.8)); else y = 0;
        y -= p.sink; y -= (H + 0.6) * Math.pow(smooth(1.6 + p.delay * 0.5, 2.0, t), 1.6);
        if (i === 0) yMain = y;
        _q.setFromAxisAngle(p.lean, p.la); _q2.setFromAxisAngle(_v.set(0, 1, 0), p.yaw); _q.multiply(_q2);
        _v.set(p.x + Math.sin(t * 71 + i) * shake, y, p.z + Math.cos(t * 63 + i) * shake);
        sv.set(p.r * 1.2, p.h, p.r * 1.2); setInstS(im, k, _v, _q, sv);
      }
      colA.instanceMatrix.needsUpdate = true; colB.instanceMatrix.needsUpdate = true;
      pmat.uniforms.uHeat.value = 0.4 + 0.7 * Math.exp(-Math.max(0, t - 0.3) * 1.5) + 0.1 * Math.sin(t * 4);
      pmat.uniforms.uBase.value = 0.35 + 0.75 * Math.exp(-Math.max(0, t - 0.2) * 1.8);
      burst.set(t - 0.14, 1.1, base); ash.set(t - 0.12, 0.9, base);
      const tr = smooth(0.12, 1.2, t), TR = 0.45 + 1.3 * (1 - Math.pow(1 - tr, 2));
      torus.scale.set(TR, 1 + tr, TR); torus.position.y = 0.12 + 0.1 * tr;
      ring.uniforms.uOpacity.value = smooth(0.12, 0.25, t) * (1 - smooth(0.6, 1.3, t)) * 0.5; ring.uniforms.uEdge.value = 0.25 + 0.3 * tr; showOp(torus, ring.uniforms.uOpacity.value);
      puffs.set(t - 0.15, 1.5, base, 1, t);
      const env = smooth(0.15, 0.35, t) * (1 - smooth(1.35, 1.75, t));
      emb.visible = env > 0.003;
      if (emb.visible) {
        for (let i = 0; i < NE; i++) {
          const c = EP[i], ph = (t / c.per + c.ph) % 1, age = ph * c.per, f = Math.sin(ph * Math.PI) * env;
          _v.set(Math.cos(c.a + age * 0.8) * (c.r + 0.1 * age), c.h0 + 0.9 * age, Math.sin(c.a + age * 0.8) * (c.r + 0.1 * age));
          _vel.set(-Math.sin(c.a) * 0.15, 1, Math.cos(c.a) * 0.15).normalize();
          setStreak(emb, i, _v, _vel, c.w * f, c.len * f);
        }
        emb.instanceMatrix.needsUpdate = true;
      }
      for (let i = 0; i < NF; i++) {
        const p = FP[i], u = t - p.t0; if (u < 0 || yMain < -0.3) { hideInst(fall, i); continue; }
        const r = p.c[3] * 1.1 + 0.25 * u;
        _v.set(p.c[0] + Math.cos(p.a) * r, p.s * 0.25 + bounceY(p.y0, 0, 9.8, u, 0.32), p.c[1] + Math.sin(p.a) * r);   // 掉到地上彈兩下
        _q.setFromAxisAngle(p.ax, u * 8 * Math.exp(-u)); _q.multiply(_q2.setFromUnitVectors(_Z, upV));
        const sc = p.s * (1 - smooth(0.9, 1.2, u)); _s.set(sc, sc, sc * 1.4); setInstS(fall, i, _v, _q, _s);
      }
      fall.instanceMatrix.needsUpdate = true;
      return t < LIFE;
    });
}

// ═════════════ 6. 重力漩渦：灰燼漩渦裡流著琥珀光絲，岩刃被捲進中心的符文岩核 ═════════════
// 漩渦面＝XY 平面（朝 +z＝朝玩家）；漏斗：外圈在前（+z）、中心往後陷 → 側面、俯視看得出深度
export function createVortex(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 61, R = mulberry32(seed), LIFE = 2.8, TC = 2.3;
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const RMAX = 1.9, ZB = -0.5, ZF = 0.5;
  const funZ = r => ZB + (ZF - ZB) * clamp01((r - 0.12) / (RMAX - 0.12));
  // 螺旋臂（跟 shader 的臂同一條公式）：3a + 7·log(r+.05) + 7t = π/2 + 2πk
  const armA = (r, t, k) => (Math.PI / 2 + TAU * k - 7 * Math.log(r + 0.05) - 7 * t) / 3;
  const NR = mob ? 8 : 16, NG = mob ? 26 : 52;
  const rmat = rockMat({ seed, crack: 1, heat: 0.5, cw: 1.3, cs: 3.2, mobile: mob, inst: true });
  const rocks = ro(new THREE.InstancedMesh(bladeGeoC({ seed, lf: 0.5, lb: 0.32, w: 0.18, th: 0.07, n: mob ? 5 : 6 }, 'vor'), rmat, NR), 'rock'); rocks.frustumCulled = false; root.add(rocks);
  const gm = rockMat({ plain: true, mobile: mob, inst: true });
  const grit = ro(new THREE.InstancedMesh(gritGeoC(ASH_G), gm, NG), 'rock'); grit.frustumCulled = false; root.add(grit);
  const P = []; for (let i = 0; i < NR + NG; i++) { const big = i < NR; P.push({ big, k: i % 3, r0: big ? 1.3 + R() * 0.5 : 0.8 + R() * 1.1, per: big ? 1.0 + R() * 0.3 : 0.6 + R() * 0.5, ph: R(), s: big ? 0.2 + R() * 0.14 : 0.016 + R() * 0.024, ja: (R() - 0.5) * (big ? 0.5 : 0.9), zj: (R() - 0.5) * 0.12, r0a: R() * TAU }); }
  // 中心：符文岩核＋一圈被吸過來黏上去的岩刃
  const core = ro(new THREE.Mesh(rockGeoC({ detail: mob ? 1 : 2, seed: seed + 4, cuts: 14, cutMin: 0.7, rough: 0.12, base: [0.13, 0.13, 0.14] }, 'vor2'), rockMat({ seed: seed + 4, crack: 1, geo: 0.6, heat: 0.3, cw: 1.2, cs: 2.4, mobile: mob })), 'rock'); root.add(core);
  const NB = mob ? 8 : 14;
  const bmat = rockMat({ seed: seed + 6, crack: 1, heat: 0.3, cw: 1.5, cs: 3.5, mobile: mob, inst: true });
  const chunks = ro(new THREE.InstancedMesh(bladeGeoC({ seed: seed + 6, lf: 0.45, lb: 0.25, w: 0.2, th: 0.08, n: 5 }, 'vorB'), bmat, NB), 'rock'); chunks.frustumCulled = false; root.add(chunks);
  const BP = []; for (let i = 0; i < NB; i++) { const d = randDir(R).clone(); BP.push({ d, s: 0.55 + R() * 0.3, an: R() * 6, at: (i + 0.5) / NB }); }
  const SPIRAL_FS = () => /* glsl */`
  uniform float uTime,uOpacity,uHeat; varying vec3 vOP,vWP,vWN; varying float vIS;
  ${NOISE}
  ${AMBER}
  void main(){
    float r=length(vOP.xy); float a=atan(vOP.y,vOP.x);
    if(smoothstep(1.9,1.1,r)*smoothstep(.1,.4,r)*uOpacity<.0029) discard;
    float ph=a*3.+log(r+.05)*7.+uTime*7.+vIS;   // vIS＝層的扭轉
    float arm=sin(ph);
    if(smoothstep(-.2,1.,arm)*1.345<=.3) discard;
    vec2 sw=vec2(cos(a),sin(a))*r;
    float nb=.5,fine=.5; if(uOc>0.){ nb=vn(vec3(sw*9.+3.,uTime)); fine=qmix(.5,vn(vec3(r*40.,a*2.,uTime*.5))); }
    float nz=qmix2(vn(vec3(sw*3.,uTime*.8)),.55,nb,.45);
    float d=smoothstep(-.2,1.,arm)*(.3+nz*.9)*(.88+.24*fine);
    float env=smoothstep(1.9,1.1,r)*smoothstep(.1,.4,r);
    float al=smoothstep(.3,.85,d)*env*uOpacity; al*=1.+.06*(1.-uOc);
    // 琥珀光絲：沿旋臂的兩條細線（相位固定 → 跟著臂一起轉），越靠中心越亮
    float fp=fract(ph/6.2831853);
    float fl=max(smoothstep(.012,.003,abs(fp-.2)),smoothstep(.009,.002,abs(fp-.31))*.6)*smoothstep(.42,.62,nz);   // 斷成一段一段
    float fil=fl*smoothstep(1.85,1.,r)*smoothstep(.12,.32,r)*uOpacity*(.7+.9*uHeat);
    if(al<.003&&fil<.003) discard;
    vec3 c=mix(vec3(.05,.047,.045),vec3(.2,.19,.18),clamp(nz*.8+fine*.4,0.,1.));
    vec3 e=amber(.6+.5*fil)*fil;
    gl_FragColor=vec4(c*al+e,al+fil*.4);
  }`;
  // 3 層前後錯開、旋臂互相扭轉的殼（合成一個網格、一個 draw call）→ 從側面／上面看是有厚度的立體漩渦
  const fun = geoC('funnel' + mob, () => {
    const L = [[-0.55, 0.9, 0], [0, 1, 0.9], [0.45, 0.82, 1.8]], P = [], N = [], T = [], I = []; let ov = 0;
    for (const [dz, k, tw] of L) {
      const g = new THREE.CylinderGeometry(RMAX * k, 0.12, (ZF - ZB) * (1.4 - 0.3 * k), mob ? 24 : 32, 4, true).rotateX(Math.PI / 2).translate(0, 0, (ZF + ZB) / 2 + dz);
      const pa = g.attributes.position, na = g.attributes.normal; for (let i = 0; i < pa.count; i++) { P.push(pa.getX(i), pa.getY(i), pa.getZ(i)); N.push(na.getX(i), na.getY(i), na.getZ(i)); T.push(tw); }
      for (let i = 0; i < g.index.count; i++) I.push(g.index.array[i] + ov); ov += pa.count; g.dispose();
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3)); g.setAttribute('aTw', new THREE.Float32BufferAttribute(T, 1)); g.setIndex(I); return g;
  });
  const su = { uTime: { value: 0 }, uOpacity: { value: 0 }, uHeat: { value: 0 }, uOc: OC };
  const smatS = matGet('S2', su, () => new THREE.ShaderMaterial({ uniforms: su, vertexShader: 'attribute float aTw; ' + DUST_VS.replace('vIS=0.;', 'vIS=aTw;'), fragmentShader: SPIRAL_FS(), depthTest: true, depthWrite: false, side: THREE.DoubleSide, ...PREMUL }));
  const funnel = ro(new THREE.Mesh(fun, smatS), 'dust'); funnel.frustumCulled = false; root.add(funnel);
  const glow = ro(glowMesh([1, 0.5, 0.15], 0.8, mob), 'glow'); glow.position.z = ZB + 0.1; root.add(glow);
  const burstO = new V3(0, 0, ZB + 0.1);
  const burst = makeBladeBurst(root, R, { n: mob ? 10 : 16, mobile: mob, seed: seed + 8, site: 'vorX', sizeMin: 0.1, sizeMax: 0.24, speed: [3, 5.5], up: 0, grav: 3, heat: 1.2 });
  const sparks = makeSparks(root, R, { n: mob ? 12 : 24, mobile: mob, speed: [4.5, 8], up: 0, len: [0.15, 0.4], drag: 3.5, grav: 1.5 });
  const bash = makeAsh(root, R, { n: mob ? 10 : 20, mobile: mob, speed: [4, 7], up: 0, grav: 3 });
  const puffs = makePuffs(root, R, { n: 2, mobile: mob, seed: seed + 3, r0: 0.25, r1: 0.6, dist: 0.7, up: 0, opa: 0.34, a: ASH_A, b: ASH_B });
  const mats = [rmat, gm, core.material, bmat, smatS, burst.mat, bash.mat];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  return handle(obj, (t) => {
      setTime(mats, t);
      const charge = smooth(0, TC, t);
      for (let i = 0; i < NR + NG; i++) {
        const p = P[i], im = p.big ? rocks : grit, k = p.big ? i : i - NR;
        const ph = t / p.per + p.ph - 1, cyc = Math.floor(ph), s = ph - cyc;
        const endT = (cyc + 1 - p.ph + 1) * p.per;
        if (ph < 0 || endT > TC + 0.02) { hideInst(im, k); continue; }
        const rr = p.r0 * Math.pow(1 - s, 1.3) + 0.14 * (1 - s) + 0.05;
        const ang = armA(rr, t, p.k + cyc) + p.ja * (0.4 + 0.6 * rr / p.r0);
        _v.set(Math.cos(ang) * rr, Math.sin(ang) * rr, funZ(rr) + p.zj);
        const sc = p.s * smooth(0, 0.12, s) * (1 - smooth(0.88, 1, s));
        if (p.big) {   // 岩刃：尖端朝旋轉方向（往內捲）
          _vel.set(Math.sin(ang), -Math.cos(ang), 0).multiplyScalar(-1).addScaledVector(_hd.set(-Math.cos(ang), -Math.sin(ang), 0), 0.5).normalize();
          _q.setFromUnitVectors(_Z, _vel); _q2.setFromAxisAngle(_Z, p.r0a + t * 3); _q.multiply(_q2);
          _s.set(sc * 0.85, sc * 0.85, sc * (1.4 + 0.6 * s));
        } else { _q.setFromAxisAngle(_hd.set(0.3, 0.8, 0.5).normalize(), t * 5 + i); _s.set(sc * (1 + 0.6 * s), sc * 0.5, sc); }
        setInstS(im, k, _v, _q, _s);
      }
      rocks.instanceMatrix.needsUpdate = true; grit.instanceMatrix.needsUpdate = true;
      // 岩核：吸到越多越大、符文越亮；最後被擠壓再炸開
      const sq = smooth(TC - 0.18, TC, t);
      let bs = 0.18 + 0.3 * Math.pow(charge, 0.8); bs *= 1 - 0.35 * sq;
      const vis = t < TC;
      core.visible = chunks.visible = vis;
      core.position.set(0, 0, ZB + 0.1); core.scale.set(bs * (1 + 0.08 * Math.sin(t * 40) * sq), bs * (1 - 0.06 * Math.sin(t * 40) * sq), bs);
      core.rotation.set(t * 1.3, t * 2.1, 0);
      core.material.uniforms.uHeat.value = 0.2 + 1.0 * Math.pow(charge, 2) + 0.5 * sq;
      for (let i = 0; i < NB; i++) {   // 黏上去的岩刃：尖端朝外
        const b = BP[i], on = smooth(b.at * 0.9, b.at * 0.9 + 0.08, charge);
        _hd.copy(b.d).applyEuler(_e.set(t * 1.3, t * 2.1, 0));
        _v.copy(_hd).multiplyScalar(bs * 0.48 * (1 + 0.6 * (1 - on)) * (1 - 0.15 * sq)).add(core.position);
        _q.setFromUnitVectors(_Z, _hd); _q2.setFromAxisAngle(_Z, b.an); _q.multiply(_q2);
        const sc = on * bs * b.s * 0.8; _s.set(sc, sc, sc * 1.3); setInstS(chunks, i, _v, _q, _s);
      }
      chunks.instanceMatrix.needsUpdate = true;
      bmat.uniforms.uHeat.value = core.material.uniforms.uHeat.value;
      smatS.uniforms.uOpacity.value = smooth(0, 0.35, t) * (1 - smooth(TC - 0.25, TC + 0.05, t)) * 0.85;
      smatS.uniforms.uHeat.value = charge * charge; showOp(funnel, smatS.uniforms.uOpacity.value);
      const tb = t - TC;
      glowSet(glow, t < TC ? 0.04 + 0.3 * Math.pow(charge, 3) + 0.3 * sq : Math.exp(-tb * 12) * 0.8, t < TC ? 0.5 + 0.5 * charge : 1.0 + tb * 4);
      burst.set(tb, LIFE - TC, burstO); sparks.set(tb, (LIFE - TC) * 0.85, burstO); bash.set(tb, LIFE - TC, burstO); puffs.set(tb, LIFE - TC, burstO, 1, t);
      burst.mat.uniforms.uHeat.value = 1.4 * Math.exp(-Math.max(0, tb) * 4);
      return t < LIFE;
    });
}

// ═════════════ 7. 隕石：刻著符文印的巨大玄武岩刃從斜上方砸下來 ═════════════
// opts.from / opts.to（本地座標，預設從左上後方砸到原點）、opts.dur（預設 0.9 秒）、opts.onImpact(worldPos)
// update 播到落地時回傳 false（impacted=true、impactPos＝世界座標），遊戲在那裡接 createExplosion（建議 scale 1.8）
export function createMeteor(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 71, R = mulberry32(seed), DUR = opts.dur ?? 0.9;
  const from = (opts.from || new V3(-2.6, 4.2, -1.2)).clone(), to = (opts.to || new V3(0, 0, 0)).clone();
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const body = new THREE.Group(); root.add(body);
  const aim = new THREE.Group(); body.add(aim);
  const rmat = rockMat({ seed, crack: 1, geo: 0, heat: 0.75, hot: 0.25, cw: 0.75, cs: 1.8, seal: 0.8, mobile: mob });
  const rock = ro(new THREE.Mesh(rockGeoC({ detail: mob ? 2 : 3, seed, size: [0.8, 0.74, 1.38], cuts: 16, cutMin: 0.66, cutVar: 0.14, rough: 0.16, base: [0.12, 0.12, 0.13], tintVar: 0.06 }, 'met2'), rmat), 'rock');
  rock.scale.setScalar(1.1); aim.add(rock);   // 長軸順著飛行方向（尖端朝前），繞長軸慢慢滾
  const smat = trailMat({ len: 5, speed: 4, seed: seed + 1, a: [0.3, 0.28, 0.26], b: [0.07, 0.065, 0.06], streak: 1.2, puff: 1, pf: 0.35 });
  const smoke = ro(new THREE.Mesh(coneGeoC(5, 0.45, 1.3, mob ? 10 : 14, mob ? 6 : 10), smat), 'trail'); smoke.frustumCulled = false; smoke.position.z = -0.35; aim.add(smoke);
  // 琥珀光絲：從岩刃邊緣剝下來、往後拖
  const NS = mob ? 14 : 30;
  const lmat = glintMat({ inst: true, alpha: 0.5 });
  const streaks = ro(new THREE.InstancedMesh(streakGeoC(), lmat, NS), 'glint'); streaks.frustumCulled = false; aim.add(streaks);
  const SP = []; for (let i = 0; i < NS; i++) { const a = R() * TAU, r = 0.3 + R() * 0.2; SP.push({ x: Math.cos(a) * r, y: Math.sin(a) * r * 0.9, z: (R() - 0.3) * 0.5, per: 0.22 + R() * 0.25, ph: R(), v: 4 + R() * 3, len: 0.4 + R() * 0.9, w: 0.01 + R() * 0.012, sp: 0.2 + R() * 0.4 }); }
  const ND = mob ? 12 : 24;
  const dmat = rockMat({ seed: seed + 2, crack: 1, hot: 1, heat: 1, cw: 1.5, cs: 3.5, mobile: mob, inst: true });
  const deb = ro(new THREE.InstancedMesh(bladeGeoC({ seed: seed + 2, lf: 0.5, lb: 0.3, w: 0.17, th: 0.07, n: 5 }, 'met'), dmat, ND), 'rock'); deb.frustumCulled = false; root.add(deb);
  const DP = []; for (let i = 0; i < ND; i++) DP.push({ te: (i + R() * 0.5) / ND * DUR * 0.95, v: randDir(R).clone().multiplyScalar(0.6 + R() * 1.2), s: i % 3 === 0 ? 0.1 + R() * 0.08 : 0.04 + R() * 0.04, ax: randDir(R).clone() });
  const dir = to.clone().sub(from).normalize(), path = (u, out) => out.copy(from).lerp(to, u * u * 0.35 + u * 0.65);
  const mats = [rmat, smat, dmat];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  // 軌跡從目標上方／側上方落下（不穿過鏡頭前）；距離不變 → 落地時間、落點跟主程式判定一致
  const fromIn = from.clone(); let aimed = false, rW = 0;
  const lowerStart = () => {
    if (!LASTCAM.ok || !(LASTCAM.xr || (LASTCAM.persp && LASTCAM.fov >= 55))) return;
    root.updateWorldMatrix(true, false); const a = root.localToWorld(from.clone()), b = root.localToWorld(to.clone()), dy = a.y - b.y;
    if (dy <= 4.5) return; const k = 4.5 / dy; from.copy(to).lerp(fromIn, k); dir.copy(to).sub(from).normalize();
  };
  const pathNearCam = () => {
    if (!LASTCAM.ok) return false; root.updateWorldMatrix(true, false); root.getWorldScale(_s);
    const a = root.localToWorld(fromIn.clone()), b = root.localToWorld(to.clone()), ab = b.clone().sub(a), t = Math.max(0, Math.min(1, LASTCAM.pos.clone().sub(a).dot(ab) / Math.max(ab.lengthSq(), 1e-6)));
    return a.addScaledVector(ab, t).distanceTo(LASTCAM.pos) < 1.5 + 0.6 * _s.x;
  };
  const reaim = () => {
    root.updateWorldMatrix(true, false); const upL = worldDirToLocal(root, _v.set(0, 1, 0), new V3());
    const d = fromIn.clone().sub(to), L = d.length(); if (L < 1e-4) return;
    const h = d.clone().addScaledVector(upL, -d.dot(upL)); const hl = h.length();
    const dd = (hl > 1e-4 ? h.multiplyScalar(0.3 / hl) : h.set(0, 0, 0)).addScaledVector(upL, 1).normalize();
    from.copy(to).addScaledVector(dd, L); dir.copy(to).sub(from).normalize();
    root.getWorldScale(_s); rW = 0.6 * _s.x;
  };
  let hit = false; const impactPos = new V3();
  const wdir = new V3();
  const api = handle(obj, (t) => {
      setTime(mats, t);
      if (!aimed) { aimed = true; if (pathNearCam()) reaim(); else { root.getWorldScale(_s); rW = 0.6 * _s.x; lowerStart(); } for (const m of [rmat, dmat, smat, lmat]) { const nv = m.uniforms.uNear.value; if (nv.y > 0) { nv.set(1.5 + rW, 2.2 + rW * 1.5); m.userData.nb = nv.clone(); } } }
      const u = Math.min(1, t / DUR);
      path(u, body.position);
      root.updateWorldMatrix(true, false); wdir.copy(dir).transformDirection(root.matrixWorld);
      aim.quaternion.setFromUnitVectors(_Z, dir);
      rock.rotation.set(Math.sin(t * 2.1) * 0.08, Math.sin(t * 1.7) * 0.08, t * 1.3);
      rmat.uniforms.uHotDir.value.copy(wdir); dmat.uniforms.uHotDir.value.copy(wdir).negate();
      rmat.uniforms.uHeat.value = 0.75 + 0.1 * Math.sin(t * 13);
      const fade = smooth(0, 0.08, t);
      smat.uniforms.uOpacity.value = fade * 0.85; lmat.uniforms.uOpacity.value = fade;
      for (let i = 0; i < NS; i++) {
        const p = SP[i], ph = (t / p.per + p.ph) % 1, age = ph * p.per, f = 1 - ph;
        _v.set(p.x * (1 + age * p.sp * 3), p.y * (1 + age * p.sp * 3), p.z - 0.3 - p.v * age);
        _vel.set(p.x * p.sp * 0.4, p.y * p.sp * 0.4, 1).normalize();
        setStreak(streaks, i, _v, _vel, p.w * (0.5 + 0.5 * f), p.len * Math.min(1, ph * 5) * f);
      }
      streaks.instanceMatrix.needsUpdate = true;
      for (let i = 0; i < ND; i++) {
        const p = DP[i], a = t - p.te; if (a < 0) { hideInst(deb, i); continue; }
        path(p.te / DUR, _v); _v.addScaledVector(dir, -0.4 * a).addScaledVector(p.v, a); _v.y -= 3 * a * a;
        _q.setFromAxisAngle(p.ax, a * 12); const sc = p.s * (1 - smooth(0.25, 0.8, a)); _s.set(sc * 0.8, sc * 0.8, sc * 1.4); setInstS(deb, i, _v, _q, _s);
      }
      deb.instanceMatrix.needsUpdate = true;
      if (u >= 1 && !hit) { hit = true; api.impacted = true; impactPos.copy(to); root.localToWorld(impactPos); opts.onImpact && opts.onImpact(impactPos.clone()); }
      return u < 1;
    }, { impactPos, impacted: false });
  return api;
}

// 給測試頁／遊戲查效能用：數三角形
export function countTris(obj) {
  let n = 0; obj.traverse(o => { if (!o.geometry) return; const g = o.geometry, c = g.index ? g.index.count / 3 : g.attributes.position.count / 3; n += c * (o.isInstancedMesh ? o.count : 1); }); return Math.round(n);
}
