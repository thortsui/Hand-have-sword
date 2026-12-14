// V0.1.28 PX1（classic＝V0.1.26 風格立體化）：光暈 billboard → 世界空間體積光球、平的草帶 → 立體細錐管；移植近鏡頭淡出（opts.nearFade）、森林縮放上限、石柱 2.3 m、直式整團縮小、落石從上方落下
// 土系 3D 特效模組：元素物件（被拔起來的岩塊）、岩彈、碎裂爆炸、地裂、石柱、重力漩渦、隕石
// 全部是真的網格（岩石用程序生成的多面體＋平面切削，法線用螢幕導數做出稜角切面），貼圖全在 shader 裡程序生成。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { EL, glsl3 } from '../fxpalette.js';   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js（快速版特效也讀同一張表），數值跟原本寫死的一樣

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
  const { detail = 2, seed = 1, size = [1, 1, 1], cuts = 10, cutMin = 0.66, cutVar = 0.14, rough = 0.3, freq = 1.3, soilY = null, base = EL[4].main, tintVar = 0.09, soilCol = null } = o;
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
// 細根：沿曲線的錐形管（3 邊形截面），根部粗、尖端細
function rootGeo(pts, r0, seg = 6, rad = 3, c = [0.42, 0.32, 0.22]) {
  const curve = new THREE.CatmullRomCurve3(pts), fr = curve.computeFrenetFrames(seg, false);
  const P = [], C = [], I = [], p = new V3();
  for (let i = 0; i <= seg; i++) {
    const s = i / seg; curve.getPointAt(s, p); const r = r0 * (1 - s * 0.88);
    for (let j = 0; j < rad; j++) {
      const a = j / rad * TAU, nx = fr.normals[i], bx = fr.binormals[i];
      P.push(p.x + (nx.x * Math.cos(a) + bx.x * Math.sin(a)) * r, p.y + (nx.y * Math.cos(a) + bx.y * Math.sin(a)) * r, p.z + (nx.z * Math.cos(a) + bx.z * Math.sin(a)) * r);
      const k = 0.8 + 0.35 * s; C.push(c[0] * k, c[1] * k, c[2] * k);
    }
  }
  for (let i = 0; i < seg; i++) for (let j = 0; j < rad; j++) { const a = i * rad + j, b = i * rad + (j + 1) % rad, c2 = a + rad, d = b + rad; I.push(a, c2, b, b, c2, d); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.setIndex(I); return g;
}
// 草葉：彎曲變細的帶子（雙面），uv.y＝沿葉子 0..1（擺動權重）
function bladeGeo(root, dir, len, w, droop, seg = 3, c0 = [0.25, 0.33, 0.1], c1 = [0.62, 0.58, 0.3]) {
  const P = [], C = [], U = [], I = [];
  const side = new V3().crossVectors(dir, new V3(0, 1, 0)); if (side.lengthSq() < 1e-4) side.set(1, 0, 0); side.normalize();
  for (let i = 0; i <= seg; i++) {
    const s = i / seg; const p = root.clone().addScaledVector(dir, len * s); p.y -= droop * s * s;
    const hw = w * (1 - s) * 0.5 + 0.001;
    P.push(p.x - side.x * hw, p.y - side.y * hw, p.z - side.z * hw, p.x + side.x * hw, p.y + side.y * hw, p.z + side.z * hw);
    const c = [c0[0] + (c1[0] - c0[0]) * s, c0[1] + (c1[1] - c0[1]) * s, c0[2] + (c1[2] - c0[2]) * s];
    C.push(...c, ...c); U.push(0, s, 1, s);
  }
  for (let i = 0; i < seg; i++) { const a = i * 2; I.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2)); g.setIndex(I); return g;
}
// 草（V0.1.28 PX1 從 V0.1.27 移植）：細的彎曲錐管（3 邊形截面、尖端收到幾乎 0），uv.y＝沿草 0..1（擺動權重）；以前是平的帶子，近看像貼紙
function grassGeo(root, dir, len, r0, droop, c0, c1, seg = 5) {
  const pts = []; for (let i = 0; i <= 3; i++) { const s = i / 3; const p = root.clone().addScaledVector(dir, len * s); p.y -= droop * s * s; pts.push(p); }
  const curve = new THREE.CatmullRomCurve3(pts), fr = curve.computeFrenetFrames(seg, false);
  const P = [], C = [], U = [], I = [], p = new V3(), rad = 3;
  for (let i = 0; i <= seg; i++) {
    const s = i / seg; curve.getPointAt(s, p); const r = r0 * Math.pow(1 - s, 0.8) + 0.0004;
    const c = [c0[0] + (c1[0] - c0[0]) * s, c0[1] + (c1[1] - c0[1]) * s, c0[2] + (c1[2] - c0[2]) * s];
    for (let j = 0; j < rad; j++) {
      const a = j / rad * TAU, nx = fr.normals[i], bx = fr.binormals[i];
      P.push(p.x + (nx.x * Math.cos(a) + bx.x * Math.sin(a)) * r, p.y + (nx.y * Math.cos(a) + bx.y * Math.sin(a)) * r, p.z + (nx.z * Math.cos(a) + bx.z * Math.sin(a)) * r);
      const k = j === 0 ? 1.08 : j === 1 ? 0.9 : 0.75; C.push(c[0] * k, c[1] * k, c[2] * k); U.push(j / rad, s);
    }
  }
  for (let i = 0; i < seg; i++) for (let j = 0; j < rad; j++) { const a = i * rad + j, b = i * rad + (j + 1) % rad, c2 = a + rad, d = b + rad; I.push(a, c2, b, b, c2, d); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2)); g.setIndex(I); return g;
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
vec3 lava(float x){ x=clamp(x,0.,1.4); vec3 c=mix(vec3(.35,.03,.0),${glsl3(EL[4].hot)},smoothstep(0.,.4,x)); c=mix(c,${glsl3(EL[4].hot2)},smoothstep(.35,.8,x)); return mix(c,vec3(1.,.96,.82),smoothstep(.8,1.3,x)); }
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
const ROCK_VS = /* glsl */`
uniform mat4 uLocal; uniform float uTime, uSway;
${NEAR_GLSL}
varying vec3 vOP, vWP, vCol, vLP; varying float vIS, vOY;
void main(){
  vec3 pos=position;
#ifdef SWAY
  float sw=uv.y*uv.y*uSway; pos+=vec3(sin(uTime*2.1+position.x*13.+position.z*7.),0.,cos(uTime*1.7+position.z*11.))*.018*sw;
#endif
  vec4 p=vec4(pos,1.); vIS=0.;
  // V0.1.28 PX1：離鏡頭太近的岩塊整顆縮小（不透明的岩石不做半透明，避免擋住後面）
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
#ifdef WNOISE
  vOP=mat3(instanceMatrix)*pos+vIS*vec3(1.7,3.1,2.3); vOY=(mat3(instanceMatrix)*pos).y;
#else
  vOY=pos.y;
#endif
  vLP=(uLocal*p).xyz;
  vec4 wp=modelMatrix*p; vWP=wp.xyz;
  vCol=vec3(1.);
#ifdef USE_COLOR
  vCol=color;
#endif
  gl_Position=projectionMatrix*viewMatrix*wp;
}`;
const ROCK_FS = /* glsl */`
uniform float uTime,uHeat,uOpacity,uSoilY,uSoil,uPlain,uClipY,uHot,uSeed,uCrack,uMoss,uNS,uCW;
uniform vec4 uCrk[4]; uniform vec3 uHotDir;
varying vec3 vOP, vWP, vCol, vLP; varying float vIS, vOY;
${NOISE}
void main(){
  if(vLP.y<uClipY) discard;
  vec3 n=normalize(cross(dFdx(vWP),dFdy(vWP)));
  vec3 V=viewDir(vWP);
  vec3 p=vOP*uNS;
  float n1=vn(p*3.1+uSeed), n2=vn(p*9.3+uSeed*1.3);
#ifdef HQ
  float n3=.5; if(uOc>0.) n3=qmix(.5,vn(p*27.+uSeed*.7));   // 效能：品質降低時最細的那層雜訊淡成平均值（uOc＝1 跟原本完全一樣）
#else
  float n3=fract(sin(dot(floor(p*40.),vec3(12.9,78.2,37.7)))*43758.5)*.6+.2;
#endif
  vec3 alb; vec3 em=vec3(0.);
  if(uPlain>.5){ alb=vCol*(.8+.4*n2)*(.85+.3*n3); }
  else{
    float gr=fract(sin(dot(floor(vOP*uNS*70.),vec3(12.9,78.2,37.7)))*43758.5);   // 細顆粒（花崗岩的點點）
    alb=vCol*(.8+.28*n1)*(.78+.44*n2)*(.8+.4*n3)*(.9+.2*gr);
    alb=mix(alb,alb*vec3(1.05,1.,.92),smoothstep(.6,.8,n1)*.5);   // 一點風化的暖色
    // 效能：沒有苔蘚（uMoss＝0，或這一點的 n1 讓苔蘚量一定是 0）就不算苔蘚的雜訊（結果一樣）
    if(uMoss>0.&&n1>.35){
      float mz=smoothstep(.6,.68,vn(p*7.3+uSeed+11.)*.6+n3*.4)*smoothstep(-.25,.45,n.y+(n1-.5)*.6)*smoothstep(.35,.6,n1);
      alb=mix(alb,mix(vec3(.13,.19,.06),vec3(.27,.34,.1),n2),mz*uMoss);          // 苔蘚斑點
    }
    float sl=uSoil*smoothstep(uSoilY+.035,uSoilY-.035,vOY+(n1-.5)*.17+(n3-.5)*.05);
    if(sl>0.){   // 效能：這一點沒有土就不算土的雜訊（結果一樣）
      vec3 dirt=mix(vec3(.2,.13,.075),vec3(.42,.3,.19),n2)*(.75+.5*n3);
      float dk=.135; if(uOc>0.) dk=qmix(.135,smoothstep(.62,.72,vn(p*14.+5.))*.7);   // 效能：品質降低時濕土暗塊淡成平均的暗度
      dirt=mix(dirt,vec3(.08,.055,.035),dk);      // 濕土暗塊
      alb=mix(alb,dirt,sl);
    }
    // 岩縫：低頻 3D Voronoi 的格子邊界（把岩石分成幾大塊），邊界被雜訊扭曲成鋸齒，部分邊界才發光
    // 效能：沒有岩縫的材質（碎石、小石子、土塊：uCrack＝0）整段不算（Voronoi＋4 層雜訊；結果一樣）
    if(uCrack>0.){
      float w3=.5,w4=.5; if(uOc>0.){ w3=qmix(.5,vn(p*4.7+3.)); w4=qmix(.5,vn(p*17.+9.)); }   // 效能：品質降低時扭曲岩縫用的兩層細雜訊淡成平均值（岩縫較直、位置不變）
      vec3 wv=(vec3(n1,n2,w3)-.5)*.22+(vec3(n3,w4,n2)-.5)*.07;
      vec2 vc=vor3((vOP+wv)*uCrk[0].w*0.+ (vOP+wv)*2.6+uSeed);
      float m=smoothstep(.3,.5,vn(vOP*2.2+uSeed+2.));
      float w=.034*uCW*(.45+.9*n2);
      float cw=smoothstep(w,w*.4,vc.x)*(.55+.45*m);
      float gl=exp(-vc.x*16.)*m;
      float hotEdge=step(1.5,uCW); if(hotEdge<.5&&m>0.) hotEdge=max(m*smoothstep(.4,.62,vn(vOP*3.7+uSeed+8.)),hotEdge);   // 效能：隕石（uCW≥1.5 → 一定是 1）、m＝0 的地方不算這層雜訊（結果一樣）
      cw*=uCrack*(1.-sl); gl*=uCrack*(1.-sl); hotEdge*=uCrack*(1.-sl);
      alb*=1.-.12*smoothstep(.2,0.,vc.x)*uCrack;   // 縫邊比較暗（陰影）
      alb=mix(alb,vec3(.05,.04,.03),cw*(.35+.5*hotEdge+.15*m));
      float core=cw*hotEdge;
      em=lava(core*(.45+uHeat*.85)*(.75+.35*n2))*core*(.3+uHeat*.9)+vec3(1.,.38,.08)*gl*hotEdge*.12*uHeat;
    }
  }
  n=normalize(n+(vec3(n2,n3,n1)-.5)*.3*(1.-uPlain*.5));     // 細碎凹凸
  vec3 L=normalize(vec3(.45,.85,.5));
  float dif=max(dot(n,L),0.), hemi=.5+.5*n.y;
  vec3 amb=mix(vec3(.11,.095,.085),vec3(.26,.27,.3),hemi);
  float rim=pow(1.-max(dot(n,V),0.),3.);
  vec3 col=alb*(amb+vec3(1.,.96,.9)*dif*1.12)+vec3(.55,.58,.62)*rim*.07*(1.-uPlain)+em;
  col+=alb*vec3(.5,.4,.3)*.35*(1.-uPlain)*smoothstep(uSoilY,uSoilY-.15,vOY)*uSoil;   // 土的部分補一點反光，側面看得出是土
  if(uHot>0.){   // 效能：只有隕石類（uHot>0）才算熔化面
    float hf=uHot*smoothstep(.25,.95,dot(n,uHotDir))*smoothstep(.3,.6,n2+n1*.3);    // 隕石：迎風面燒到熔化
    col=mix(col,lava(.5+.8*n2*hf+.2*n1),hf*(.5+.4*n2));
  }
  gl_FragColor=vec4(col*uOpacity,uOpacity);
}`;
function crackPlanes(R, n = 4, vertical = false) {
  const a = []; for (let i = 0; i < 4; i++) {
    const d = randDir(R); if (vertical) { d.y *= 0.25; d.normalize(); }
    a.push(i < n ? new THREE.Vector4(d.x, d.y, d.z, (R() - 0.5) * 0.3) : new THREE.Vector4(0, 1, 0, 99));
  } return a;
}
function rockMat(o = {}) {
  const R = mulberry32((o.seed || 1) * 31 + 5);
  const u = {
    uTime: { value: 0 }, uHeat: { value: o.heat ?? 0.4 }, uOpacity: { value: 1 }, uSoilY: { value: o.soilY ?? -9 }, uSoil: { value: o.soil ?? 0 },
    uPlain: { value: o.plain ? 1 : 0 }, uClipY: { value: o.clipY ?? -1e9 }, uHot: { value: o.hot ?? 0 }, uHotDir: { value: new V3(0, 0, 1) },
    uSeed: { value: (o.seed || 1) * 1.37 % 40 }, uCrack: { value: o.crack ?? 0 }, uMoss: { value: o.moss ?? 0 }, uNS: { value: o.ns ?? 1 },
    uCrk: { value: o.crk || crackPlanes(R, o.ncrack ?? 3, o.vcrack) }, uCW: { value: o.cw ?? 1 }, uLocal: { value: new THREE.Matrix4() }, uSway: { value: 1 }, ...nearU(),
  };
  // 效能：從材質池拿（同 define、同單雙面、同「是不是給 InstancedMesh 用」才共用 → 著色器不會換來換去）
  return matGet('R' + (o.mobile ? 0 : 1) + (o.sway ? 1 : 0) + (o.wnoise ? 1 : 0) + (o.double ? 1 : 0) + (o.inst ? 1 : 0), u, () => {
    const m = new THREE.ShaderMaterial({
      uniforms: u, vertexShader: ROCK_VS, fragmentShader: ROCK_FS, vertexColors: true, depthTest: true, depthWrite: true, ...PREMUL,
      side: o.double ? THREE.DoubleSide : THREE.FrontSide,
    });
    m.defines = {}; if (!o.mobile) m.defines.HQ = ''; if (o.sway) m.defines.SWAY = ''; if (o.wnoise) m.defines.WNOISE = '';
    return m;
  });
}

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
    uColA: { value: new THREE.Color(...(o.a || EL[4].hi)) }, uColB: { value: new THREE.Color(...(o.b || [0.58, 0.55, 0.5])) },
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
// 地面裂紋（貼地的圓盤）：放射主裂＋龜裂網，裂縫裡透熔岩光
const GROUND_VS = /* glsl */`varying vec3 vOP; void main(){ vOP=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
const GROUND_FS = /* glsl */`
uniform float uR,uGlow,uOpacity,uSeed,uMaxR,uK,uFill;
varying vec3 vOP;
float h21(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float n2(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y);}
vec2 h22(vec2 p){ p=vec2(dot(p,vec2(127.1,311.7)),dot(p,vec2(269.5,183.3))); return fract(sin(p)*43758.5453); }
float vor2(vec2 x){ vec2 i=floor(x),f=fract(x); vec2 mg,mr; float md=8.;
  for(int y=-1;y<=1;y++)for(int xx=-1;xx<=1;xx++){ vec2 g=vec2(xx,y); vec2 r=g+h22(i+g)-f; float d=dot(r,r); if(d<md){md=d;mr=r;mg=g;} }
  md=8.; for(int y=-1;y<=1;y++)for(int xx=-1;xx<=1;xx++){ vec2 g=mg+vec2(xx,y); vec2 r=g+h22(i+g)-f; if(dot(mr-r,mr-r)>1e-5) md=min(md,dot(.5*(mr+r),normalize(r-mr))); }
  return md; }
vec3 lava(float x){ x=clamp(x,0.,1.4); vec3 c=mix(vec3(.35,.03,.0),${glsl3(EL[4].hot)},smoothstep(0.,.4,x)); c=mix(c,${glsl3(EL[4].hot2)},smoothstep(.35,.8,x)); return mix(c,vec3(1.,.96,.82),smoothstep(.8,1.3,x)); }
void main(){
  vec2 q=vOP.xz; float r=length(q); float a=atan(q.y,q.x);
  float wob=n2(vec2(r*3.,uSeed))-.5;
  float fr=abs(fract(a/6.2831853*uK+wob*.35+n2(vec2(r*9.,uSeed+4.))*.08)-.5)/uK*6.2831853*r;   // 放射主裂（離裂線的距離，世界單位）
  float br=n2(vec2(a*uK*.5,uSeed+9.));  // 主裂在某些角度斷掉
  float w=.03*(1.-.6*r/uMaxR)+.006;
  float main=smoothstep(w,w*.2,fr)*smoothstep(.25,.45,br+.2)*smoothstep(uMaxR,uMaxR*.55,r);
  float cell=vor2(q*2.1+uSeed);
  float net=smoothstep(.045,.0,cell)*smoothstep(uMaxR*.85,uMaxR*.1,r)*smoothstep(.35,.6,n2(q*2.+uSeed+2.));
  float front=uR+(n2(vec2(a*3.,uSeed))-.5)*.25*uR;
  float vis=smoothstep(front,front-.15,r);
  float cr=max(main,net*.85)*vis;
  float core=max(main*smoothstep(w*.55,0.,fr),net*smoothstep(.02,0.,cell))*vis;
  float dust=smoothstep(.2,0.,min(fr,cell*.6))*.22*vis*smoothstep(uMaxR,uMaxR*.3,r);
  float fill=uFill*vis*smoothstep(uMaxR,uMaxR*.75+(n2(q*3.+uSeed)-.5)*.3,r);   // 破開的土面（邊緣不規則）
  float grain=n2(q*14.+uSeed)*.5+n2(q*37.)*.5;
  vec3 soilc=mix(vec3(.24,.2,.16),vec3(.42,.37,.31),grain);
  vec3 c=mix(vec3(.3,.23,.17),vec3(.05,.035,.025),cr);
  c=mix(soilc*(1.-.5*cr),c,max(cr,1.-fill));
  float al=max(max(cr,dust),fill*(.75+.25*grain));
  vec3 e=lava(core*uGlow*(1.1-.5*r/uMaxR))*core*uGlow;
  al*=uOpacity; c=c*al+e*uOpacity;
  if(al<.003&&dot(e,e)<1e-5) discard;
  gl_FragColor=vec4(c,al);
}`;
function groundMat(maxR, seed, K = 9) {
  return new THREE.ShaderMaterial({ uniforms: { uR: { value: 0 }, uGlow: { value: 1 }, uOpacity: { value: 1 }, uSeed: { value: seed }, uMaxR: { value: maxR }, uK: { value: K }, uFill: { value: 0 } },
    vertexShader: GROUND_VS, fragmentShader: GROUND_FS, depthTest: true, depthWrite: false, side: THREE.DoubleSide, ...PREMUL });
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
const RO = { ground: 10, rock: 20, dust: 30, trail: 25, glow: 40 };   // 各圖層的 renderOrder（相對值，遊戲可整體加 offset）
function ro(o, k) { o.renderOrder = RO[k]; nearHook(o); return o; }

// 一包「碎石四散」：給爆炸、漩渦塌縮、石柱噴發共用
function makeShardBurst(root, R, o) {
  let { n = 24, detail = 1, sizeMin = 0.06, sizeMax = 0.16, speed = [2.6, 4.4], up = 0.3, drag = 3, grav = 5.5, mobile = false, seed = 3, heat = 0.25, hot = 0, plane = null, clipY } = o;
  if (mobile) { n = Math.max(3, Math.ceil(n / 2)); detail = 0; }   // V0.1.28 PX1：手機碎石減半、最簡幾何
  const geo = rockGeoC({ detail, seed, cuts: 7, cutMin: 0.55, cutVar: 0.2, rough: 0.45 }, o.site || "");
  const mat = rockMat({ seed, crack: 0, moss: 0.25, mobile, heat, hot, clipY, inst: true });
  const im = ro(new THREE.InstancedMesh(geo, mat, n), 'rock'); im.frustumCulled = false; root.add(im);
  const P = []; for (let i = 0; i < n; i++) {
    const d = randDir(R).clone(); if (plane === 'xz') { d.y = Math.abs(d.y) * 0.5 + 0.35; } d.y += up; d.normalize();
    P.push({ d, v: speed[0] + (speed[1] - speed[0]) * R(), s: sizeMin + (sizeMax - sizeMin) * Math.pow(R(), 1.6), ax: randDir(R).clone(), w: 6 + R() * 14, sq: new V3(0.7 + R() * 0.6, 0.6 + R() * 0.5, 0.7 + R() * 0.6), o: randDir(R).clone().multiplyScalar(0.12 * R()) });
  }
  return {
    im, mat,
    set(t, life, origin = null, scaleK = 1) {   // t＝爆開後經過時間；life＝全長
      if (t < 0 || t >= life) { im.visible = false; return; } im.visible = true;   // 效能：還沒爆開、或全部縮到 0 之後整組不畫、也不用每格重填矩陣（畫面一樣）
      for (let i = 0; i < n; i++) {
        const p = P[i]; if (t < 0) { hideInst(im, i); continue; }
        const k = (1 - Math.exp(-drag * t)) / drag;
        _v.copy(p.o).addScaledVector(p.d, p.v * k * scaleK); _v.y -= 0.5 * grav * t * t * scaleK; if (origin) _v.add(origin);
        _q.setFromAxisAngle(p.ax, p.w * t + i);
        const sc = p.s * scaleK * (1 - smooth(life * 0.6, life, t));
        _s.copy(p.sq).multiplyScalar(sc); setInstS(im, i, _v, _q, _s);
      }
      im.instanceMatrix.needsUpdate = true;
    }
  };
}
function makeGrit(root, R, o) {
  let { n = 36, size = [0.018, 0.04], speed = [3.5, 6], up = 0.2, drag = 2.5, grav = 6, col = EL[4].sub, plane = null } = o;
  if (o.mobile) n = Math.max(3, Math.ceil(n / 2));   // V0.1.28 PX1：手機碎屑減半
  const geo = gritGeoC(col), mat = rockMat({ plain: true, mobile: o.mobile, clipY: o.clipY, inst: true });
  const im = ro(new THREE.InstancedMesh(geo, mat, n), 'rock'); im.frustumCulled = false; root.add(im);
  const P = []; for (let i = 0; i < n; i++) { const d = randDir(R).clone(); if (plane === 'xz') d.y = Math.abs(d.y) * 0.6 + 0.3; d.y += up; d.normalize(); P.push({ d, v: speed[0] + (speed[1] - speed[0]) * R(), s: size[0] + (size[1] - size[0]) * R(), ax: randDir(R).clone(), w: 10 + R() * 20, delay: R() * 0.05 }); }
  return {
    im, mat,
    set(t, life, origin = null, scaleK = 1) {
      if (t < 0 || t >= life + 0.05) { im.visible = false; return; } im.visible = true;   // 效能：同上（每顆最多晚 0.05 秒出發）
      for (let i = 0; i < n; i++) {
        const p = P[i], tt = t - p.delay; if (tt < 0) { hideInst(im, i); continue; }
        const k = (1 - Math.exp(-drag * tt)) / drag;
        _v.copy(p.d).multiplyScalar(p.v * k * scaleK); _v.y -= 0.5 * grav * tt * tt * scaleK; if (origin) _v.add(origin);
        _q.setFromAxisAngle(p.ax, p.w * tt);
        setInst(im, i, _v, _q, p.s * scaleK * (1 - smooth(life * 0.55, life, tt)));
      }
      im.instanceMatrix.needsUpdate = true;
    }
  };
}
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

// 往外噴的塵柱（一絲一絲的沙）：沿 -z 的錐殼，mesh 轉到噴的方向
function makeJets(root, R, o) {
  const { dirs, len = 1.2, r0 = 0.06, r1 = 0.35, seed = 1, opa = 0.6, mobile = false, origin = null } = o;
  const geo = coneGeoC(len, r0, r1, mobile ? 6 : 8, 4);
  const list = dirs.map((d, i) => {
    const m = trailMat({ len, speed: 3, seed: seed + i * 2.7, streak: 1.3, puff: 1 });
    const mesh = ro(new THREE.Mesh(geo, m), 'dust'); mesh.frustumCulled = false; root.add(mesh);
    mesh.quaternion.setFromUnitVectors(_Z, d.clone().negate()); if (origin && origin[i]) mesh.position.copy(origin[i]);
    return { mesh, m, k: 0.7 + R() * 0.5, dl: R() * 0.04 };
  });
  return {
    list,
    set(t, life, tm = 0) {
      for (const p of list) {
        const u = (t - p.dl) / life; if (u < 0 || u > 1) { p.mesh.visible = false; continue; } p.mesh.visible = true;
        const e = 1 - Math.pow(1 - u, 3); p.mesh.scale.set(0.4 + 0.8 * e, 0.4 + 0.8 * e, (0.15 + 0.85 * e) * p.k);
        p.m.uniforms.uOpacity.value = opa * smooth(0, 0.1, u) * (1 - smooth(0.3, 1, u)); p.m.uniforms.uTime.value = tm + t; showOp(p.mesh, p.m.uniforms.uOpacity.value);
      }
    }
  };
}

// ═════════════ 1. 元素物件：被拔起來的岩塊 ═════════════
export function createOrb(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 11, R = mulberry32(seed);
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const spin = new THREE.Group(); root.add(spin);
  const SOILY = -0.08;
  const rock = ro(new THREE.Mesh(
    rockGeoC({ detail: mob ? 2 : 3, seed, size: [1.06, 0.95, 0.96], cuts: 15, cutMin: 0.6, cutVar: 0.16, rough: 0.24, soilY: SOILY }),   // 效能：岩塊形狀從快取拿（見 geoV）
    rockMat({ seed, soil: 1, soilY: SOILY, crack: 1, moss: 1, heat: 0.4, mobile: mob, ncrack: 3 })), 'rock');
  spin.add(rock);
  // 底下黏的土塊
  const lumps = [];
  const nl = mob ? 2 : 4;
  for (let i = 0; i < nl; i++) {
    const a = i / nl * TAU + R() * 0.8, rr = 0.12 + R() * 0.12;
    const g = rockGeoC({ detail: 1, seed: seed + 50 + i, cuts: 0, rough: 0.7, freq: 2.2, soilCol: [0.3, 0.21, 0.13], tintVar: 0.06 }, "lump" + i);
    const m = ro(new THREE.Mesh(g, rockMat({ seed: seed + 50 + i, soil: 1, soilY: 9, mobile: mob })), 'rock');
    const s = 0.2 + R() * 0.14; m.scale.set(s, s * 0.8, s); m.position.set(Math.cos(a) * rr, -0.36 - R() * 0.06, Math.sin(a) * rr); m.rotation.set(R() * 3, R() * 3, R() * 3);
    spin.add(m); lumps.push(m);
  }
  // 細根＋被扯斷的草
  // 效能：細根、草的合併幾何跟主石一樣照種子快取（最多 VAR_MAX 組）；同一個種子重用時把亂數跳到當初算完之後的狀態 → 後面的碎屑、軌道跟以前一模一樣
  const kit = orbKit(seed, mob, R, () => {
  const parts = [];
  const nr = mob ? 4 : 8;
  for (let i = 0; i < nr; i++) {
    const a = R() * TAU, r0 = 0.18 + R() * 0.15, L = 0.18 + R() * 0.3;
    const p0 = new V3(Math.cos(a) * r0, -0.3 - R() * 0.1, Math.sin(a) * r0);
    const out = new V3(Math.cos(a + (R() - 0.5)), 0, Math.sin(a + (R() - 0.5)));
    const p1 = p0.clone().addScaledVector(out, 0.1).add(new V3(0, -0.08, 0));
    const p2 = p1.clone().addScaledVector(out, L * 0.4).add(new V3((R() - 0.5) * 0.1, -L * 0.45, (R() - 0.5) * 0.1));
    const p3 = p2.clone().addScaledVector(out, L * 0.3).add(new V3((R() - 0.5) * 0.12, -L * 0.35, (R() - 0.5) * 0.12));
    parts.push(rootGeo([p0, p1, p2, p3], 0.008 + R() * 0.008, mob ? 4 : 6, 3, R() < 0.5 ? [0.45, 0.35, 0.24] : [0.33, 0.25, 0.17]));
  }
  const blades = []; const ng = mob ? 9 : 18;
  for (let i = 0; i < ng; i++) {
    const a = R() * TAU, rr = 0.36 + R() * 0.06;
    const rootP = new V3(Math.cos(a) * rr, SOILY - 0.02 - R() * 0.06, Math.sin(a) * rr);
    const out = new V3(Math.cos(a), 0, Math.sin(a));
    const up = R() < 0.65 ? 0.4 + R() * 0.7 : -0.4 - R() * 0.4;
    const dir = out.clone().multiplyScalar(0.6 + R() * 0.5).add(new V3((R() - 0.5) * 0.5, up, (R() - 0.5) * 0.5)).normalize();
    const dry = R() < 0.35;
    blades.push(grassGeo(rootP, dir, 0.12 + R() * 0.2, (0.018 + R() * 0.012) * 0.32, 0.05 + R() * 0.08, dry ? [0.42, 0.4, 0.2] : [0.22, 0.32, 0.09], dry ? [0.7, 0.62, 0.36] : [0.48, 0.55, 0.22], mob ? 4 : 5));   // V0.1.28 PX1：草從平的帶子改成立體細錐管
  }
  return { roots: mergeGeos(parts), grass: mergeGeos(blades) }; });
  const rootsMesh = ro(new THREE.Mesh(kit.roots, rockMat({ plain: true, mobile: mob })), 'rock'); spin.add(rootsMesh);
  const grass = ro(new THREE.Mesh(kit.grass, rockMat({ plain: true, mobile: mob, double: true, sway: true })), 'rock'); spin.add(grass);
  // 往下掉的泥土碎屑（固定週期、用種子，不會閃）
  const NC = mob ? 10 : 22;
  const crumbs = ro(new THREE.InstancedMesh(gritGeoC([0.3, 0.21, 0.13]), rockMat({ plain: true, mobile: mob, inst: true }), NC), 'rock'); crumbs.frustumCulled = false; root.add(crumbs);
  const CP = []; for (let i = 0; i < NC; i++) CP.push({ per: 0.9 + R() * 0.9, ph: R(), x: (R() - 0.5) * 0.45, z: (R() - 0.5) * 0.45, s: 0.018 + R() * 0.03, ax: randDir(R).clone(), dx: (R() - 0.5) * 0.15, dz: (R() - 0.5) * 0.15 });
  // 飛行拖尾：一絲一絲的沙塵＋碎石
  const trailG = new THREE.Group(); root.add(trailG);
  const tmat = trailMat({ len: 2.0, speed: 7, seed: seed, streak: 3.2 });
  const trail = ro(new THREE.Mesh(coneGeoC(2.0, 0.24, 0.5, mob ? 10 : 14, mob ? 5 : 8), tmat), 'trail'); trail.frustumCulled = false; trailG.add(trail);
  const NO = mob ? 3 : 5, NP = mob ? 3 : 6, NS = mob ? 6 : 14;
  const pebMat = rockMat({ seed: seed + 9, moss: 0.3, mobile: mob, inst: true });
  const orbit = ro(new THREE.InstancedMesh(rockGeoC({ detail: 0, seed: seed + 9, cuts: 4, rough: 0.5 }, "orb"), pebMat, NO + NP), 'rock'); orbit.frustumCulled = false; root.add(orbit);
  const OP = []; for (let i = 0; i < NO; i++) OP.push({ r: 0.62 + R() * 0.16, a: i / NO * TAU + R() * 0.6, w: 0.35 + R() * 0.25, y: (R() - 0.5) * 0.35, tl: (R() - 0.5) * 0.5, s: 0.045 + R() * 0.035, ax: randDir(R).clone() });
  const PP = []; for (let i = 0; i < NP; i++) PP.push({ per: 1.4 + R() * 1.2, ph: R(), x: (R() - 0.5) * 0.4, z: (R() - 0.5) * 0.4, s: 0.03 + R() * 0.025, ax: randDir(R).clone() });
  const sandMat = rockMat({ plain: true, mobile: mob, inst: true });
  const sand = ro(new THREE.InstancedMesh(gritGeoC([0.8, 0.75, 0.66]), sandMat, NS), 'rock'); sand.frustumCulled = false; root.add(sand);
  const SP = []; for (let i = 0; i < NS; i++) SP.push({ per: 2 + R() * 2, ph: R(), a: R() * TAU, r: 0.3 + R() * 0.35, s: 0.008 + R() * 0.01, sw: R() * 6 });
  const mats = [rock.material, rootsMesh.material, grass.material, crumbs.material, tmat, pebMat, sandMat, ...lumps.map(l => l.material)];
  let fly = 0; const dl = new V3(0, 0, -1), down = new V3();
  return handle(obj, (t, dt = 1 / 60, state = {}) => {
      setTime(mats, t);
      const heat = state.heat ?? 0;
      rock.material.uniforms.uHeat.value = 0.4 + heat * 0.8 + 0.2 * Math.sin(t * 2.3) + 0.07 * Math.sin(t * 5.1);   // 岩縫的光在呼吸
      spin.rotation.set(Math.sin(t * 0.71) * 0.09, t * 0.35, Math.sin(t * 0.53) * 0.07);
      spin.position.y = Math.sin(t * 1.4) * 0.018;
      fly += ((state.flying ? 1 : 0) - fly) * Math.min(1, (dt || 0.016) * 10);
      if (state.flying && state.dir) worldDirToLocal(root, state.dir, dl);
      trailG.quaternion.setFromUnitVectors(_Z, dl);
      trail.visible = fly > 0.02; tmat.uniforms.uOpacity.value = fly * 0.75;
      worldDirToLocal(root, _v.set(0, -1, 0), down);
      for (let i = 0; i < NC; i++) {
        const c = CP[i], ph = (t / c.per + c.ph) % 1, age = ph * c.per;
        _v.set(c.x + c.dx * age, -0.38, c.z + c.dz * age).addScaledVector(down, 0.5 * 2.2 * age * age + 0.15 * age);
        _v.addScaledVector(dl, -fly * 2.6 * age);
        _q.setFromAxisAngle(c.ax, age * 6 + i);
        setInst(crumbs, i, _v, _q, c.s * (1 - ph) * (ph < 0.06 ? ph / 0.06 : 1) * (1 + fly * 0.5));
      }
      crumbs.instanceMatrix.needsUpdate = true;
      for (let i = 0; i < NO; i++) {   // 周圍幾顆小碎石慢慢繞轉（略傾斜的軌道）
        const o = OP[i], a = o.a + t * o.w;
        _v.set(Math.cos(a) * o.r, o.y + Math.sin(a) * o.tl * o.r + Math.sin(t * 1.3 + i) * 0.03, Math.sin(a) * o.r);
        _v.addScaledVector(dl, -fly * 0.25 * (1 + Math.sin(a)));
        _q.setFromAxisAngle(o.ax, t * 1.5 + i); setInst(orbit, i, _v, _q, o.s);
      }
      for (let i = 0; i < NP; i++) {   // 偶爾掉下來的小石子
        const c = PP[i], ph = (t / c.per + c.ph) % 1, age = ph * c.per;
        _v.set(c.x, -0.36, c.z).addScaledVector(down, 0.5 * 3 * age * age).addScaledVector(dl, -fly * 2.6 * age);
        _q.setFromAxisAngle(c.ax, age * 5); setInst(orbit, NO + i, _v, _q, ph < 0.55 ? c.s * (1 - smooth(0.4, 0.55, ph)) : 0);
      }
      orbit.instanceMatrix.needsUpdate = true;
      for (let i = 0; i < NS; i++) {   // 偶爾飄起的細沙：從岩石旁邊慢慢往上、往外飄，淡出
        const c = SP[i], ph = (t / c.per + c.ph) % 1, a = c.a + ph * 1.2;
        const r = c.r + ph * 0.25;
        _v.set(Math.cos(a) * r + Math.sin(t * 2 + c.sw) * 0.02, -0.15 + ph * 0.75, Math.sin(a) * r);
        _v.addScaledVector(dl, -fly * 1.5 * ph);
        _q.setFromAxisAngle(_Z, t + i); setInst(sand, i, _v, _q, c.s * Math.sin(ph * Math.PI));
      }
      sand.instanceMatrix.needsUpdate = true;
      return true;
    });
}
const ORBKIT = [[], []];
function orbKit(seed, mob, R, build) {
  const [e, same] = varPick(ORBKIT[mob ? 1 : 0], seed, () => { const k = build(); k.roots.userData.shared = k.grass.userData.shared = true; k.end = R.st(); return k; });
  if (same) R.st(e.end);
  return e;
}

// ═════════════ 2. 岩彈 ═════════════
const isVR0 = (r, cam) => !!((r.xr && r.xr.isPresenting) || (cam.isPerspectiveCamera && cam.fov >= 55));
export function createBolt(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 21, R = mulberry32(seed);
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const aim = new THREE.Group(); root.add(aim);
  const shardG = new THREE.Group(); aim.add(shardG);
  const shard = ro(new THREE.Mesh(rockGeoC({ detail: mob ? 1 : 2, seed, size: [0.5, 0.45, 1.25], cuts: 9, cutMin: 0.5, cutVar: 0.18, rough: 0.35 }),
    rockMat({ seed, crack: 1, ncrack: 2, heat: 0.7, moss: 0.3, mobile: mob })), 'rock');
  shard.scale.setScalar(0.44); shardG.add(shard);
  // 森林／MR：整組岩彈（岩塊、塵拖尾、碎石）×2.2（在 render 前依鏡頭決定，第一格就生效）
  { const h0 = shard.onBeforeRender; shard.onBeforeRender = (r, sc, cam) => { h0 && h0(r, sc, cam); const vr = isVR0(r, cam), k = vr ? 2.2 : 1; if (aim.scale.x !== k) { aim.scale.setScalar(k); aim.updateMatrixWorld(true); }
    dband.visible = vr; }; }   // 效能：暗塵拖尾只有森林／MR 才看得到（其他模式透明度是 0）→ 其他模式下一格起不畫
  const tmat = trailMat({ len: 1.7, speed: 9, seed, streak: 2.4, puff: 1 });
  const trail = ro(new THREE.Mesh(coneGeoC(1.7, 0.1, 0.36, mob ? 8 : 12, mob ? 5 : 8), tmat), 'trail'); trail.frustumCulled = false; aim.add(trail);
  // V0.1.28 PX1：森林裡岩彈太小看不到 → 森林／MR 時岩塊放大 1.8 倍，加一條暗色塵拖尾（深褐，亮天空／暗地面都看得出方向）
  const dmat = trailMat({ len: 1.6, speed: 6, seed: seed + 5, streak: 1.3, puff: 1, pf: 0.9, a: [0.36, 0.3, 0.24], b: [0.16, 0.13, 0.1] });
  const dband = ro(new THREE.Mesh(coneGeoC(1.6, 0.12, 0.3, mob ? 6 : 10, mob ? 4 : 6), dmat), 'trail'); dband.frustumCulled = false; aim.add(dband);
  // 每格在 render 前依鏡頭決定（第一格就生效）：森林／MR → 岩塊 ×2.2＋暗塵拖尾；其他 → 照舊
  const isVR = (r, cam) => !!((r.xr && r.xr.isPresenting) || (cam.isPerspectiveCamera && cam.fov >= 55));
  let dOp = 0;
  { const h0 = dband.onBeforeRender; dband.onBeforeRender = (r, sc, cam) => { h0 && h0(r, sc, cam); dmat.uniforms.uOpacity.value = isVR(r, cam) ? dOp : 0; }; }
  const NP = mob ? 10 : 20;
  const peb = ro(new THREE.InstancedMesh(rockGeoC({ detail: 0, seed: seed + 3, cuts: 4, rough: 0.5 }, "bolt"), rockMat({ seed: seed + 3, moss: 0, mobile: mob, inst: true }), NP), 'rock'); peb.frustumCulled = false; aim.add(peb);
  const NG = mob ? 12 : 30;
  const grit = ro(new THREE.InstancedMesh(gritGeoC([0.5, 0.46, 0.4]), rockMat({ plain: true, mobile: mob, inst: true }), NG), 'rock'); grit.frustumCulled = false; aim.add(grit);
  const PP = []; for (let i = 0; i < NP + NG; i++) PP.push({ per: 0.28 + R() * 0.2, ph: R(), r: randDir(R).clone(), s: i < NP ? 0.03 + R() * 0.035 : 0.012 + R() * 0.014, ax: randDir(R).clone(), v: 2.2 + R() * 1.6 });
  const mats = [shard.material, tmat, peb.material, grit.material, dmat];
  applyNear(obj, nearOpt(opts, [0.25, 0.6]));
  const dir = new V3(0, 0, -1), down = new V3();
  if (opts.dir) dir.copy(opts.dir);
  return handle(obj, (t, dt, state = {}) => {
      setTime(mats, t);
      if (state.dir) dir.copy(state.dir); tmat.uniforms.uOpacity.value = 0.75;
      aimGroup(aim, root, dir);
      dOp = 0.7 * smooth(0.05, 0.3, t);
      shardG.rotation.z = t * 16; shard.rotation.x = Math.sin(t * 9) * 0.15;
      shard.material.uniforms.uHeat.value = 0.7 + 0.2 * Math.sin(t * 17);
      worldDirToLocal(aim, _v.set(0, -1, 0), down);
      for (let i = 0; i < NP + NG; i++) {
        const p = PP[i], ph = (t / p.per + p.ph) % 1, age = ph * p.per, im = i < NP ? peb : grit, k = i < NP ? i : i - NP;
        _v.set(p.r.x * 0.05, p.r.y * 0.05, -0.08).addScaledVector(_Z, -p.v * age);
        _v.x += p.r.x * age * 0.5; _v.y += p.r.y * age * 0.5; _v.addScaledVector(down, 2.5 * age * age);
        _q.setFromAxisAngle(p.ax, age * 20 + i);
        setInst(im, k, _v, _q, p.s * (1 - ph * ph));
      }
      peb.instanceMatrix.needsUpdate = true; grit.instanceMatrix.needsUpdate = true;
      return true;
    });
}

// ═════════════ 3. 命中爆炸（岩石碎裂） ═════════════
export function createExplosion(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 31, R = mulberry32(seed), LIFE = opts.life ?? 0.55;
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const shards = makeShardBurst(root, R, { n: mob ? 12 : 20, detail: 1, mobile: mob, seed, sizeMin: 0.06, sizeMax: 0.21, speed: [2.4, 4.2], heat: 0.3 });
  const grit = makeGrit(root, R, { n: mob ? 20 : 40, mobile: mob, col: [0.44, 0.4, 0.34], speed: [3, 6.5] });
  const puffs = makePuffs(root, R, { n: mob ? 2 : 4, mobile: mob, seed, r0: 0.1, r1: 0.36, dist: 0.3, opa: 0.42 });
  const nj = mob ? 5 : 9, dirs = []; for (let i = 0; i < nj; i++) { const d = randDir(R).clone(); d.y = d.y * 0.7 + 0.2; dirs.push(d.normalize()); }
  const jets = makeJets(root, R, { dirs, len: 1.1, r0: 0.09, r1: 0.5, seed, opa: 0.55, mobile: mob });
  const flash = ro(glowMesh([1, 0.55, 0.18], 1.0, mob), 'glow'); root.add(flash);
  const mats = [shards.mat, grit.mat];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  const capS0 = scaleCap(root, S, 0.45, shards.im, 1.6);   // V0.1.28 PX1：碎石外緣不超過離鏡頭距離的 0.45 倍；直式整團縮小
  // 森林／MR：主程式有時把爆炸中心放在地面下（奧義×3.4 時 y≈-1.7），縮小後整團埋在地下看不到 → 中心至少抬到地面上 0.3 公尺
  const _wp = new V3(), _ws2 = new V3(); let slowK = 0;
  const capS = () => { capS0(slowK > 1 ? 0.65 : 0.45); root.position.set(0, 0, 0);   // 大招落地岩爆：外緣可到離鏡頭距離的 0.65 倍
    if (!LASTCAM.ok || !(LASTCAM.xr || (LASTCAM.persp && LASTCAM.fov >= 55))) return;
    root.updateWorldMatrix(true, false); root.getWorldPosition(_wp); if (_wp.y >= 0.3) return; obj.getWorldScale(_ws2); root.position.y = (0.3 - _wp.y) / Math.max(_ws2.y, 1e-6); };
  return handle(obj, (t) => {
      // V0.1.28 PX1：主程式給很大的縮放（奧義等大招落地，世界縮放 > 4）時，整段慢 1.8 倍播（岩爆看得到 1 秒），不是一閃就沒
      if (slowK === 0) { root.updateWorldMatrix(true, false); root.getWorldScale(_ws2); slowK = _ws2.x > 4 ? 1.8 : 1; }
      t /= slowK;
      setTime(mats, t); capS();
      shards.set(t, LIFE); grit.set(t, LIFE); puffs.set(t, LIFE * 1.05); jets.set(t, LIFE);
      glowSet(flash, Math.exp(-t * 22) * 0.9, 0.5 + t * 3);
      return t < LIFE + 0.02;
    });
}

// ═════════════ 4. 大範圍爆發：地裂＋石板翹起＋往外擴的震波 ═════════════
export function createNova(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 41, R = mulberry32(seed), LIFE = 1.0, MAXR = 2.2, WAVE = 4.0;
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  // 效能：地面裂紋的圓盤以前還是會建（放在第 31 層，任何鏡頭都不畫它：招式不影響地表）→ 不建了（少一個幾何、一個材質；畫面一樣）
  // 石板：不規則多邊形厚板，一圈圈從地裡翹起來（地面以下裁掉）
  const rings = mob ? [[0.45, 6], [0.95, 8], [1.5, 9]] : [[0.42, 7], [0.9, 9], [1.35, 11], [1.8, 13]];
  const NS = rings.reduce((a, r) => a + r[1], 0);
  const smat = rockMat({ seed: seed + 1, crack: 0.45, ncrack: 2, heat: 0.8, moss: 0.3, mobile: mob, clipY: 0, ns: 1.2, wnoise: true, soil: 1, soilY: -0.05, inst: true });
  const geoA = prismGeoC({ base: [0.36, 0.355, 0.345], sides: 5, r: 0.5, h: 0.15, seed: seed + 1, jit: 0.5, tip: 0.03, tilt: 0.04, hs: 1, taper: 0.05 }, -0.08);
  const geoB = prismGeoC({ base: [0.34, 0.335, 0.325], sides: 6, r: 0.5, h: 0.16, seed: seed + 2, jit: 0.45, tip: 0.02, tilt: 0.05, hs: 1, taper: 0.08 }, -0.08);
  const half = Math.ceil(NS / 2);
  const slA = ro(new THREE.InstancedMesh(geoA, smat, half), 'rock'), slB = ro(new THREE.InstancedMesh(geoB, smat, NS - half), 'rock');
  slA.frustumCulled = slB.frustumCulled = false; root.add(slA, slB);
  const SL = []; for (const [rr, n] of rings) for (let i = 0; i < n; i++) {
    const a = (i + R() * 0.4) / n * TAU + rr * 2; const r = rr + (R() - 0.5) * 0.12;
    SL.push({ a, r, tk: r / WAVE, sx: (0.5 + R() * 0.3) * (0.75 + rr * 0.2), sz: (0.4 + R() * 0.25) * (0.75 + rr * 0.2), tilt: 0.18 + R() * 0.5 + rr * 0.08, yaw: R() * TAU, rise: 0.04 + R() * 0.08, roll: (R() - 0.5) * 0.35 });
  }
  // 震波：貼地往外擴的細塵環＋往上噴的塵柱
  const torMat = dustMat({ seed: seed + 2, nf: 3.2, edge: 0.25 });
  const torus = ro(new THREE.Mesh(geoC('novaTorus' + mob, () => new THREE.TorusGeometry(1, 0.13, 6, mob ? 24 : 36).rotateX(Math.PI / 2)), torMat), 'dust'); torus.frustumCulled = false; root.add(torus);
  const wallMat = dustMat({ seed: seed + 3, nf: 4, yf: 1, edge: 0.2, side: THREE.DoubleSide });
  const wall = ro(new THREE.Mesh(geoC('novaWall' + mob, () => new THREE.CylinderGeometry(1, 1.06, 1, mob ? 24 : 40, 2, true).translate(0, 0.5, 0)), wallMat), 'dust'); wall.frustumCulled = false; root.add(wall);
  const nj = mob ? 5 : 10, jd = [], jo = [], jt = [];
  for (let i = 0; i < nj; i++) { const a = i / nj * TAU + R() * 0.5, r = 0.5 + R() * 1.3; jo.push(new V3(Math.cos(a) * r, 0.02, Math.sin(a) * r)); jd.push(new V3(Math.cos(a) * 0.35, 1, Math.sin(a) * 0.35).normalize()); jt.push(r / WAVE); }
  const jets = makeJets(root, R, { dirs: jd, origin: jo, len: 1.3, r0: 0.08, r1: 0.4, seed: seed + 5, opa: 0.6, mobile: mob });
  jets.list.forEach((p, i) => p.dl = jt[i]);
  // 被震飛的碎石
  const NG = mob ? 16 : 34;
  const gmat2 = rockMat({ plain: true, mobile: mob, clipY: -0.02, inst: true });
  const grit = ro(new THREE.InstancedMesh(gritGeoC([0.42, 0.38, 0.32]), gmat2, NG), 'rock'); grit.frustumCulled = false; root.add(grit);
  const GP = []; for (let i = 0; i < NG; i++) { const r = 0.2 + R() * MAXR * 0.9; GP.push({ a: R() * TAU, r, tk: r / WAVE, vy: 2 + R() * 2.2, vo: 0.4 + R() * 0.8, s: 0.025 + R() * 0.05, ax: randDir(R).clone() }); }
  const glow = ro(glowMesh([1, 0.5, 0.15], 1.4, mob), 'glow'); glow.position.y = 0.1; root.add(glow);
  const mats = [smat, torMat, wallMat, gmat2];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  const capS = scaleCap(root, S, 0.75, slA, 2.5);   // 地面石板圈：外緣不超過離鏡頭距離的 0.75 倍
  const up = new V3(0, 1, 0), tang = new V3(), pos = new V3(), sv = new V3();
  return handle(obj, (t) => {
      setTime(mats, t); capS();
      for (let i = 0; i < NS; i++) {
        const s = SL[i], u = t - s.tk, im = i < half ? slA : slB, k = i < half ? i : i - half;
        if (u < 0) { hideInst(im, k); continue; }
        const lift = -0.04 + s.rise * (1 - Math.exp(-u * 14)) - smooth(0.45, 0.85, u) * 0.35;
        const tilt = s.tilt * (1 - Math.exp(-u * 13)) * (1 - 0.45 * smooth(0.45, 0.9, u));
        pos.set(Math.cos(s.a) * s.r, lift, Math.sin(s.a) * s.r);
        tang.set(-Math.sin(s.a), 0, Math.cos(s.a));
        _q.setFromAxisAngle(up, s.yaw); _q2.setFromAxisAngle(tang, -tilt); _q.premultiply(_q2);
        _q2.setFromAxisAngle(_v.set(Math.cos(s.a), 0, Math.sin(s.a)), s.roll * (1 - Math.exp(-u * 10))); _q.premultiply(_q2);
        sv.set(s.sx, 1, s.sz); setInstS(im, k, pos, _q, sv);
      }
      slA.instanceMatrix.needsUpdate = true; slB.instanceMatrix.needsUpdate = true;
      smat.uniforms.uHeat.value = 0.3 + 0.8 * Math.exp(-t * 2.5);
      const tr = Math.min(1, t / 0.75), TR = 0.2 + 2.2 * (1 - Math.pow(1 - tr, 2));
      torus.scale.set(TR, 1 + tr * 1.2, TR); torus.position.y = 0.08 + 0.06 * tr;
      torMat.uniforms.uOpacity.value = smooth(0, 0.08, t) * (1 - smooth(0.3, 0.95, t)) * 0.6; torMat.uniforms.uEdge.value = 0.25 + 0.3 * tr; showOp(torus, torMat.uniforms.uOpacity.value);
      wall.scale.set(TR * 0.97, 0.3 + 0.5 * tr, TR * 0.97);
      wallMat.uniforms.uOpacity.value = smooth(0, 0.1, t) * (1 - smooth(0.25, 0.85, t)) * 0.5; wallMat.uniforms.uEdge.value = 0.2 + 0.35 * tr; showOp(wall, wallMat.uniforms.uOpacity.value);
      jets.set(t, 0.7, t);
      for (let i = 0; i < NG; i++) {
        const p = GP[i], u = t - p.tk; if (u < 0) { hideInst(grit, i); continue; }
        _v.set(Math.cos(p.a) * (p.r + p.vo * u), p.vy * u - 4.9 * u * u, Math.sin(p.a) * (p.r + p.vo * u));
        _q.setFromAxisAngle(p.ax, u * 15); setInst(grit, i, _v, _q, p.s * (1 - smooth(0.5, 0.75, u)));
      }
      grit.instanceMatrix.needsUpdate = true;
      glowSet(glow, Math.exp(-t * 7) * 0.7, 1 + t * 3);
      return t < LIFE + 0.05;
    });
}

// ═════════════ 5. 石柱：一叢玄武岩柱破土而出 ═════════════
export function createPillar(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 51, R = mulberry32(seed), LIFE = 2.0;
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  // 效能：地面裂紋的圓盤不建了（理由同大範圍爆發：第 31 層、任何鏡頭都不畫）
  const pmat = rockMat({ seed, crack: 0.8, ncrack: 4, heat: 0.6, moss: 0.45, soil: 1, soilY: 0.4, ns: 0.85, mobile: mob, clipY: 0, wnoise: true, inst: true });
  // 一叢柱子：中間最高（約 3），周圍矮一點、往外斜；兩種形狀 × 不同縮放
  const C = mob ? [[0, 0, 3.0, 0.3], [0.42, 0.1, 2.2, 0.26], [-0.36, 0.25, 2.5, 0.27], [0.05, -0.42, 1.9, 0.25], [-0.3, -0.3, 1.5, 0.22]]
    : [[0, 0, 3.0, 0.3], [0.42, 0.1, 2.3, 0.26], [-0.38, 0.24, 2.6, 0.27], [0.06, -0.43, 2.0, 0.25], [-0.33, -0.3, 1.6, 0.22], [0.3, 0.45, 1.7, 0.23], [0.5, -0.35, 1.2, 0.2], [-0.55, -0.05, 1.1, 0.2]];
  const gA = prismGeoC({ sides: 6, r: 1, h: 1, seed: seed + 1, jit: 0.25, tip: 0.12, tilt: 0.1, hs: 4, taper: 0.06 });
  const gB = prismGeoC({ sides: 5, r: 1, h: 1, seed: seed + 2, jit: 0.3, tip: 0.18, tilt: 0.12, hs: 4, taper: 0.1 });
  const nA = Math.ceil(C.length / 2);
  const colA = ro(new THREE.InstancedMesh(gA, pmat, nA), 'rock'), colB = ro(new THREE.InstancedMesh(gB, pmat, C.length - nA), 'rock');
  colA.frustumCulled = colB.frustumCulled = false; root.add(colA, colB);
  const CP = C.map(([x, z, h, r], i) => ({ x, z, h, r, delay: i === 0 ? 0 : 0.03 + R() * 0.12, lean: Math.hypot(x, z) > 0 ? new V3(z, 0, -x).normalize() : new V3(1, 0, 0), la: 0.04 + Math.hypot(x, z) * 0.3, yaw: R() * TAU, sink: 0.05 + R() * 0.1 }));
  const burst = makeShardBurst(root, R, { n: mob ? 10 : 18, detail: 0, mobile: mob, seed: seed + 2, site: 'pil', sizeMin: 0.07, sizeMax: 0.2, speed: [3, 5], up: 0.9, plane: 'xz', grav: 9, drag: 1.5, clipY: -0.05 });
  const grit = makeGrit(root, R, { n: mob ? 14 : 30, mobile: mob, plane: 'xz', speed: [3, 6], up: 0.8, grav: 9, clipY: -0.02, col: [0.42, 0.37, 0.3] });
  const ring = dustMat({ seed: seed + 5, nf: 3, edge: 0.25 });
  const torus = ro(new THREE.Mesh(geoC('pillarTorus' + mob, () => new THREE.TorusGeometry(1, 0.2, 6, mob ? 24 : 32).rotateX(Math.PI / 2)), ring), 'dust'); torus.frustumCulled = false; root.add(torus);
  const puffs = makePuffs(root, R, { n: mob ? 2 : 3, mobile: mob, seed: seed + 9, r0: 0.2, r1: 0.5, dist: 0.9, up: 0, plane: 'xz', opa: 0.4 });
  const nj = mob ? 4 : 8, jd = [], jo = []; for (let i = 0; i < nj; i++) { const a = i / nj * TAU + R() * 0.6; jo.push(new V3(Math.cos(a) * 0.55, 0.02, Math.sin(a) * 0.55)); jd.push(new V3(Math.cos(a) * 0.6, 1, Math.sin(a) * 0.6).normalize()); }
  const jets = makeJets(root, R, { dirs: jd, origin: jo, len: 1.4, r0: 0.08, r1: 0.4, seed: seed + 3, opa: 0.55, mobile: mob });
  const NF = mob ? 5 : 10;
  const fall = ro(new THREE.InstancedMesh(rockGeoC({ detail: 0, seed: seed + 7, cuts: 3, rough: 0.5 }), rockMat({ seed: seed + 7, mobile: mob, clipY: 0, inst: true }), NF), 'rock'); fall.frustumCulled = false; root.add(fall);
  const FP = []; for (let i = 0; i < NF; i++) { const c = C[i % C.length]; FP.push({ a: R() * TAU, c, y0: c[2] * (0.4 + R() * 0.5), t0: 0.55 + R() * 1.0, s: 0.04 + R() * 0.05, ax: randDir(R).clone() }); }
  const mats = [pmat, burst.mat, grit.mat, ring, fall.material];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  const base = new V3(0, 0.05, 0), sv = new V3();
  let yMain = -3.4;
  // V0.1.28 PX1：森林／MR（公尺）裡最高的柱子不超過 2.3 公尺（約怪物身高 1.5 倍）
  let vrCam = null; const nh = colA.onBeforeRender; colA.onBeforeRender = (r, sc, cam) => { vrCam = !!((r.xr && r.xr.isPresenting) || (cam.isPerspectiveCamera && cam.fov >= 55)); nh(r, sc, cam); };
  const _ws = new V3();
  return handle(obj, (t) => {
      setTime(mats, t);
      { root.scale.setScalar(S); obj.updateWorldMatrix(true, false); obj.getWorldScale(_ws); const hw = C[0][2] * S * _ws.y; if ((vrCam ?? LAST_VR) && hw > 2.3) root.scale.setScalar(S * 2.3 / hw); }
      const shake = t < 0.6 ? Math.exp(-t * 5) * 0.03 : 0;
      for (let i = 0; i < CP.length; i++) { const p = CP[i];
        const im = i < nA ? colA : colB, k = i < nA ? i : i - nA, t0 = 0.12 + p.delay;
        let y; if (t < t0) y = -p.h - 0.4; else if (t < t0 + 0.32) y = (-p.h - 0.4) * (1 - easeOutBack(smooth(t0, t0 + 0.32, t) ** 0.8)); else y = 0;
        y -= p.sink; y -= (p.h + 0.6) * Math.pow(smooth(1.6 + p.delay * 0.5, 2.0, t), 1.6);
        if (i === 0) yMain = y;
        _q.setFromAxisAngle(p.lean, p.la); _q2.setFromAxisAngle(_v.set(0, 1, 0), p.yaw); _q.multiply(_q2);
        _v.set(p.x + Math.sin(t * 71 + i) * shake, y, p.z + Math.cos(t * 63 + i) * shake);
        sv.set(p.r * 1.25, p.h, p.r * 1.25); setInstS(im, k, _v, _q, sv);
      }
      colA.instanceMatrix.needsUpdate = true; colB.instanceMatrix.needsUpdate = true;
      pmat.uniforms.uHeat.value = 0.4 + 0.6 * Math.exp(-Math.max(0, t - 0.3) * 1.5) + 0.12 * Math.sin(t * 4);
      burst.set(t - 0.14, 1.1, base); grit.set(t - 0.12, 0.9, base);
      const tr = smooth(0.12, 1.2, t), TR = 0.45 + 1.3 * (1 - Math.pow(1 - tr, 2));
      torus.scale.set(TR, 1 + tr, TR); torus.position.y = 0.12 + 0.1 * tr;
      ring.uniforms.uOpacity.value = smooth(0.12, 0.25, t) * (1 - smooth(0.6, 1.3, t)) * 0.6; ring.uniforms.uEdge.value = 0.25 + 0.3 * tr; showOp(torus, ring.uniforms.uOpacity.value);
      puffs.set(t - 0.15, 1.5, base, 1, t); jets.set(t - 0.14, 1.4, t);
      for (let i = 0; i < NF; i++) {
        const p = FP[i], u = t - p.t0; if (u < 0 || yMain < -0.3) { hideInst(fall, i); continue; }
        const r = p.c[3] * 1.05 + 0.2 * u;
        _v.set(p.c[0] + Math.cos(p.a) * r, p.y0 - 4.9 * u * u, p.c[1] + Math.sin(p.a) * r);
        _q.setFromAxisAngle(p.ax, u * 8); setInst(fall, i, _v, _q, _v.y < 0 ? 0 : p.s);
      }
      fall.instanceMatrix.needsUpdate = true;
      return t < LIFE;
    });
}

// ═════════════ 6. 重力漩渦 ═════════════
// 漩渦面＝XY 平面（朝 +z＝朝玩家）；漏斗：外圈在前（+z）、中心往後陷 → 側面、俯視看得出深度
export function createVortex(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 61, R = mulberry32(seed), LIFE = 2.8, TC = 2.3;
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const RMAX = 1.9, ZB = -0.5, ZF = 0.5;
  const funZ = r => ZB + (ZF - ZB) * clamp01((r - 0.12) / (RMAX - 0.12));
  // 螺旋臂（跟 shader 的臂同一條公式）：3a + 7·log(r+.05) + 7t = π/2 + 2πk
  const armA = (r, t, k) => (Math.PI / 2 + TAU * k - 7 * Math.log(r + 0.05) - 7 * t) / 3;
  const NR = mob ? 7 : 12, NG = mob ? 30 : 60;
  const rmat = rockMat({ seed, moss: 0.4, crack: 0.5, heat: 0.4, mobile: mob, inst: true });
  const rocks = ro(new THREE.InstancedMesh(rockGeoC({ detail: 1, seed, cuts: 7, cutMin: 0.55, rough: 0.4 }), rmat, NR), 'rock'); rocks.frustumCulled = false; root.add(rocks);
  const gm = rockMat({ plain: true, mobile: mob, inst: true });
  const grit = ro(new THREE.InstancedMesh(gritGeoC([0.46, 0.42, 0.36]), gm, NG), 'rock'); grit.frustumCulled = false; root.add(grit);
  const P = []; for (let i = 0; i < NR + NG; i++) { const big = i < NR; P.push({ big, k: i % 3, r0: big ? 1.3 + R() * 0.5 : 0.8 + R() * 1.1, per: big ? 1.0 + R() * 0.3 : 0.6 + R() * 0.5, ph: R(), s: big ? 0.08 + R() * 0.08 : 0.016 + R() * 0.026, ax: randDir(R).clone(), ja: (R() - 0.5) * (big ? 0.5 : 0.9), zj: (R() - 0.5) * 0.12 }); }
  // 中心岩球：一顆核心＋一圈被吸過來黏上去的岩塊
  const core = ro(new THREE.Mesh(rockGeoC({ detail: mob ? 1 : 2, seed: seed + 4, cuts: 9, cutMin: 0.62, rough: 0.3 }), rockMat({ seed: seed + 4, crack: 1, heat: 0.3, moss: 0.15, mobile: mob })), 'rock'); root.add(core);
  const NB = mob ? 8 : 14;
  const bmat = rockMat({ seed: seed + 6, crack: 0, heat: 0.3, moss: 0.25, mobile: mob, inst: true });
  const chunks = ro(new THREE.InstancedMesh(rockGeoC({ detail: 0, seed: seed + 6, cuts: 5, cutMin: 0.5, rough: 0.4 }), bmat, NB), 'rock'); chunks.frustumCulled = false; root.add(chunks);
  const BP = []; for (let i = 0; i < NB; i++) { const d = randDir(R).clone(); BP.push({ d, s: 0.5 + R() * 0.3, ax: randDir(R).clone(), an: R() * 6, at: (i + 0.5) / NB }); }
  const SPIRAL_FS = () => /* glsl */`
  uniform float uTime,uOpacity,uHeat; varying vec3 vOP,vWP,vWN; varying float vIS;
  ${NOISE}
  void main(){
    float r=length(vOP.xy); float a=atan(vOP.y,vOP.x);
    // 效能：先看這一點「最多」能有多濃，一定看不到（內外緣、全透明、兩條旋臂中間的空隙）就不算雜訊（結果跟原本完全一樣；漏斗有四成多的像素在這裡結束）
    if(smoothstep(1.9,1.1,r)*smoothstep(.1,.4,r)*uOpacity<.0029) discard;
    float arm=sin(a*3.+log(r+.05)*7.+uTime*7.+vIS);   // vIS＝層的扭轉（V0.1.28 PX1）
    if(smoothstep(-.2,1.,arm)*1.345<=.3) discard;
    vec2 sw=vec2(cos(a),sin(a))*r;
    float nb=.5,fine=.5; if(uOc>0.){ nb=vn(vec3(sw*9.+3.,uTime)); fine=qmix(.5,vn(vec3(r*40.,a*2.,uTime*.5))); }   // 效能：品質降低時第二層雜訊、細沙紋淡出；fine＝一圈一圈的細沙紋
    float nz=qmix2(vn(vec3(sw*3.,uTime*.8)),.55,nb,.45);
    float d=smoothstep(-.2,1.,arm)*(.3+nz*.9)*(.88+.24*fine);
    float al=smoothstep(.3,.85,d)*smoothstep(1.9,1.1,r)*smoothstep(.1,.4,r)*uOpacity; if(al<.003) discard; al*=1.+.06*(1.-uOc);   // 效能：品質降低時少了細紋會略淡，補一點（uOc＝1 時乘 1）
    vec3 c=mix(vec3(.56,.53,.48),vec3(.86,.83,.77),clamp(nz*.8+fine*.4,0.,1.));
    c=mix(c,lava(.45+uHeat*.6),smoothstep(.65,.15,r)*uHeat*.55);
    gl_FragColor=vec4(c*al,al);
  }`;
  // V0.1.28 PX1：漏斗從「一層幾乎是平面的薄殼」改成 3 層前後錯開、旋臂互相扭轉的殼（合成一個網格、一個 draw call）→ 從側面／上面看是有厚度的立體漩渦，不會扁成一條線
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
  const smatS = matGet('S', su, () => new THREE.ShaderMaterial({ uniforms: su, vertexShader: 'attribute float aTw; ' + DUST_VS.replace('vIS=0.;', 'vIS=aTw;'), fragmentShader: SPIRAL_FS(), depthTest: true, depthWrite: false, side: THREE.DoubleSide, ...PREMUL }));
  const funnel = ro(new THREE.Mesh(fun, smatS), 'dust'); funnel.frustumCulled = false; root.add(funnel);
  const glow = ro(glowMesh([1, 0.5, 0.15], 1, mob), 'glow'); glow.position.z = ZB + 0.1; root.add(glow);
  const burstO = new V3(0, 0, ZB + 0.1);
  const burst = makeShardBurst(root, R, { n: mob ? 10 : 16, detail: 0, mobile: mob, seed: seed + 8, site: 'vor', sizeMin: 0.08, sizeMax: 0.2, speed: [3, 5.5], up: 0, grav: 3, heat: 1.2 });
  burst.mat.uniforms.uCrack.value = 1;
  const bgrit = makeGrit(root, R, { n: mob ? 12 : 24, mobile: mob, speed: [4, 7], up: 0, grav: 3, col: [0.46, 0.42, 0.36] });
  const puffs = makePuffs(root, R, { n: mob ? 2 : 3, mobile: mob, seed: seed + 3, r0: 0.25, r1: 0.65, dist: 0.7, up: 0, opa: 0.4 });
  const mats = [rmat, gm, core.material, bmat, smatS, burst.mat, bgrit.mat];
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
        _q.setFromAxisAngle(p.ax, t * 5 + i);
        const sc = p.s * smooth(0, 0.12, s) * (1 - smooth(0.88, 1, s));
        _s.set(sc * (1 + 0.6 * s), sc, sc); setInstS(im, k, _v, _q, _s);
      }
      rocks.instanceMatrix.needsUpdate = true; grit.instanceMatrix.needsUpdate = true;
      // 岩球：吸到越多越大、岩縫越亮；最後被擠壓再炸開
      const sq = smooth(TC - 0.18, TC, t);
      let bs = 0.18 + 0.3 * Math.pow(charge, 0.8); bs *= 1 - 0.35 * sq;
      const vis = t < TC;
      core.visible = chunks.visible = vis;
      core.position.set(0, 0, ZB + 0.1); core.scale.set(bs * (1 + 0.08 * Math.sin(t * 40) * sq), bs * (1 - 0.06 * Math.sin(t * 40) * sq), bs);
      core.rotation.set(t * 1.3, t * 2.1, 0);
      core.material.uniforms.uHeat.value = 0.15 + 1.1 * Math.pow(charge, 2) + 0.5 * sq;
      for (let i = 0; i < NB; i++) {
        const b = BP[i], on = smooth(b.at * 0.9, b.at * 0.9 + 0.08, charge);
        _v.copy(b.d).applyEuler(_e.set(t * 1.3, t * 2.1, 0)).multiplyScalar(bs * 0.5 * (1 + 0.6 * (1 - on)) * (1 - 0.15 * sq)).add(core.position);
        _q.setFromAxisAngle(b.ax, b.an + t * 2); setInst(chunks, i, _v, _q, on * bs * b.s * 0.85);
      }
      chunks.instanceMatrix.needsUpdate = true;
      bmat.uniforms.uHeat.value = core.material.uniforms.uHeat.value;
      smatS.uniforms.uOpacity.value = smooth(0, 0.35, t) * (1 - smooth(TC - 0.25, TC + 0.05, t)) * 0.5;   // 3 層疊起來，單層淡一點
      smatS.uniforms.uHeat.value = charge * charge; showOp(funnel, smatS.uniforms.uOpacity.value);
      const tb = t - TC;
      glowSet(glow, t < TC ? 0.05 + 0.45 * Math.pow(charge, 3) + 0.4 * sq : Math.exp(-tb * 10) * 1.1, t < TC ? 0.5 + 0.6 * charge : 1.2 + tb * 5);
      burst.set(tb, LIFE - TC, burstO); bgrit.set(tb, LIFE - TC, burstO); puffs.set(tb, LIFE - TC, burstO, 1, t);
      burst.mat.uniforms.uHeat.value = 1.4 * Math.exp(-Math.max(0, tb) * 4);
      return t < LIFE;
    });
}

// ═════════════ 7. 隕石：巨大燃燒岩石從斜上方砸下來 ═════════════
// opts.from / opts.to（本地座標，預設從左上後方砸到原點）、opts.dur（預設 0.9 秒）、opts.onImpact(worldPos)
// update 播到落地時回傳 false（impacted=true、impactPos＝世界座標），遊戲在那裡接 createExplosion（建議 scale 1.8）
export function createMeteor(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 71, R = mulberry32(seed), DUR = opts.dur ?? 0.9;
  const from = (opts.from || new V3(-2.6, 4.2, -1.2)).clone(), to = (opts.to || new V3(0, 0, 0)).clone();
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const body = new THREE.Group(); root.add(body);
  const aim = new THREE.Group(); body.add(aim);
  const rmat = rockMat({ seed, crack: 1, heat: 1.25, moss: 0, hot: 0.9, mobile: mob, cw: 2.2 });
  const rock = ro(new THREE.Mesh(rockGeoC({ detail: mob ? 2 : 3, seed, size: [1.08, 1, 1.02], cuts: 13, cutMin: 0.62, cutVar: 0.16, rough: 0.3, base: EL[4].dk }), rmat), 'rock'); rock.scale.setScalar(1.1); body.add(rock);
  const fmat = trailMat({ len: 1.3, speed: 14, seed, fire: true, streak: 2.6 });
  const fire = ro(new THREE.Mesh(coneGeoC(1.3, 0.5, 0.16, mob ? 10 : 14, mob ? 5 : 8), fmat), 'trail'); fire.frustumCulled = false; fire.position.z = 0.15; aim.add(fire);
  const smat = trailMat({ len: 5, speed: 4, seed: seed + 1, a: [0.46, 0.44, 0.42], b: [0.12, 0.115, 0.11], streak: 1.2, puff: 1, pf: 0.35 });
  const smoke = ro(new THREE.Mesh(coneGeoC(5, 0.5, 1.4, mob ? 10 : 14, mob ? 6 : 10), smat), 'trail'); smoke.frustumCulled = false; smoke.position.z = -0.2; aim.add(smoke);
  const halo = ro(glowMesh([1, 0.42, 0.1], 2.0, mob), 'glow'); body.add(halo);
  const ND = mob ? 12 : 26;
  const dmat = rockMat({ seed: seed + 2, hot: 1, heat: 1, mobile: mob, inst: true });
  const deb = ro(new THREE.InstancedMesh(rockGeoC({ detail: 0, seed: seed + 2, cuts: 4, rough: 0.5 }, "met"), dmat, ND), 'rock'); deb.frustumCulled = false; root.add(deb);
  const DP = []; for (let i = 0; i < ND; i++) DP.push({ te: (i + R() * 0.5) / ND * DUR * 0.95, v: randDir(R).clone().multiplyScalar(0.6 + R() * 1.2), s: i % 3 === 0 ? 0.06 + R() * 0.07 : 0.02 + R() * 0.03, ax: randDir(R).clone() });
  const dir = to.clone().sub(from).normalize(), path = (u, out) => out.copy(from).lerp(to, u * u * 0.35 + u * 0.65);
  const mats = [rmat, fmat, smat, dmat];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  // V0.1.28 PX1：軌跡改成從目標上方／側上方落下（不穿過鏡頭前）；距離不變 → 落地時間、落點跟主程式判定一致
  const fromIn = from.clone(); let aimed = false, rW = 0;
  // 只有原本的軌跡會穿過鏡頭 1.5 公尺＋岩塊半徑內才改從上方落下（奧義等主程式自己算好的 3D 拋物線不動）
  // 森林裡起點太高（> 目標上方 4.5 公尺，鏡頭平視時在畫面外）→ 沿原方向把起點拉近到 4.5 公尺高：落地時間、落點不變，整段落下都看得到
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
      if (!aimed) { aimed = true; if (pathNearCam()) reaim(); else { root.getWorldScale(_s); rW = 0.6 * _s.x; lowerStart(); } for (const m of [rmat, dmat, fmat, smat]) { const nv = m.uniforms.uNear.value; if (nv.y > 0) { nv.set(1.5 + rW, 2.2 + rW * 1.5); m.userData.nb = nv.clone(); } } }
      const u = Math.min(1, t / DUR);
      path(u, body.position);
      root.updateWorldMatrix(true, false); wdir.copy(dir).transformDirection(root.matrixWorld);
      aim.quaternion.setFromUnitVectors(_Z, dir);
      rock.rotation.set(t * 2.2, t * 1.4, t * 0.9);
      rmat.uniforms.uHotDir.value.copy(wdir); dmat.uniforms.uHotDir.value.copy(wdir).negate();
      rmat.uniforms.uHeat.value = 0.95 + 0.15 * Math.sin(t * 13);
      const fade = smooth(0, 0.08, t);
      fmat.uniforms.uOpacity.value = fade * 0.9; smat.uniforms.uOpacity.value = fade * 0.95;
      halo.material.uniforms.uOpacity.value = 0.35 * fade;
      for (let i = 0; i < ND; i++) {
        const p = DP[i], a = t - p.te; if (a < 0) { hideInst(deb, i); continue; }
        path(p.te / DUR, _v); _v.addScaledVector(dir, -0.4 * a).addScaledVector(p.v, a); _v.y -= 3 * a * a;
        _q.setFromAxisAngle(p.ax, a * 12); setInst(deb, i, _v, _q, p.s * (1 - smooth(0.25, 0.8, a)));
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
