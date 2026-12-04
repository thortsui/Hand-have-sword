// 土系 3D 特效模組：元素物件（被拔起來的岩塊）、岩彈、碎裂爆炸、地裂、石柱、重力漩渦、隕石
// 全部是真的網格（岩石用程序生成的多面體＋平面切削，法線用螢幕導數做出稜角切面），貼圖全在 shader 裡程序生成。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const V3 = THREE.Vector3;
const TAU = Math.PI * 2;

// ───────────── JS 端：亂數、雜訊 ─────────────
function mulberry32(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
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
  const { detail = 2, seed = 1, size = [1, 1, 1], cuts = 10, cutMin = 0.66, cutVar = 0.14, rough = 0.3, freq = 1.3, soilY = null, base = [0.416, 0.384, 0.337], tintVar = 0.03, soilCol = null } = o;   // V0.1.27 PX1：岩體色票 #6A6256、每面 ±6%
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
  const { sides = 6, r = 0.3, h = 1, seed = 1, jit = 0.18, tip = 0.15, tilt = 0.1, hs = 3, taper = 0.1, base = [0.416, 0.384, 0.337], soilH = 0 } = o;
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
// 破地石板（V0.1.27）：鋸齒狀外緣（9～12 點、一凸一凹）、上緣不規則斜角、頂面微微起伏的厚板；頂點色：側面越往下越暗（AO）、斜角邊緣偏暗
function slabGeo(o = {}) {
  const { n = 10, r = 0.5, h = 0.24, seed = 1, jit = 0.32, bev = 0.16, base = [0.36, 0.355, 0.345] } = o;
  const R = mulberry32(seed * 131 + 7), P = [], C = [], I = [];
  const a0 = R() * TAU, ring = [];
  for (let i = 0; i < n; i++) { const a = a0 + (i + (R() - 0.5) * 0.55) / n * TAU; const rr = r * (1 - jit * (R() < 0.3 ? 0.6 + 0.4 * R() : 0.25 * Math.pow(R(), 1.5))); ring.push({ a, r: rr, b: bev * (0.6 + 0.8 * R()), dh: (R() - 0.5) * 0.05, fl: 1 + (R() - 0.5) * 0.08 }); }
  const push = (x, y, z, k) => { P.push(x, y, z); const t = (R() - 0.5) * 0.03; C.push((base[0] + t) * k, (base[1] + t) * k * 0.98, (base[2] + t) * k * 0.95); return P.length / 3 - 1; };
  const L = [[], [], [], []];   // 底、側中、斜角下緣、斜角上緣
  for (const v of ring) {
    const c = Math.cos(v.a), s = Math.sin(v.a);
    L[0].push(push(c * v.r * 0.92, 0, s * v.r * 0.92, 0.42));
    L[1].push(push(c * v.r * v.fl, h * 0.55, s * v.r * v.fl, 0.68));
    L[2].push(push(c * v.r, h * 0.86 + v.dh * 0.4, s * v.r, 0.82));
    L[3].push(push(c * v.r * (1 - v.b), h + v.dh, s * v.r * (1 - v.b), 0.96));
  }
  for (let k = 0; k < 3; k++) for (let i = 0; i < n; i++) { const j = (i + 1) % n, a = L[k][i], b = L[k][j], c2 = L[k + 1][i], d = L[k + 1][j]; I.push(a, c2, b, b, c2, d); }
  // 頂面：內圈（略有高低）＋中心
  const inner = ring.map(v => push(Math.cos(v.a) * v.r * 0.45, h + 0.012 + (R() - 0.5) * 0.03, Math.sin(v.a) * v.r * 0.45, 1.04));
  const cen = push(0, h + 0.02, 0, 1.06);
  for (let i = 0; i < n; i++) { const j = (i + 1) % n; I.push(L[3][i], inner[i], L[3][j], L[3][j], inner[i], inner[j], inner[i], cen, inner[j]); }
  const bc = push(0, 0, 0, 0.35); for (let i = 0; i < n; i++) { const j = (i + 1) % n; I.push(L[0][j], L[0][i], bc); }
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
// 草（V0.1.27）：細的彎曲錐管（3 邊形截面、尖端收到幾乎 0），uv.y＝沿草 0..1（擺動權重）；以前是平的帶子，近看像貼紙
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

// ───────────── shader ─────────────
const NOISE = /* glsl */`
float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
  return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
vec3 lava(float x){ x=clamp(x,0.,1.4); vec3 c=mix(vec3(.35,.03,.0),vec3(1.,.3,.03),smoothstep(0.,.4,x)); c=mix(c,vec3(1.,.68,.2),smoothstep(.35,.8,x)); return mix(c,vec3(1.,.96,.82),smoothstep(.8,1.3,x)); }
vec3 h33(vec3 p){ p=vec3(dot(p,vec3(127.1,311.7,74.7)),dot(p,vec3(269.5,183.3,246.1)),dot(p,vec3(113.5,271.9,124.6))); return fract(sin(p)*43758.5453); }
// 3D Voronoi：x＝F2-F1（離格子邊界多近），y＝格子 id
vec2 vor3(vec3 x){ vec3 i=floor(x),f=fract(x); float d1=9.,d2=9.,id=0.;
  for(int z=-1;z<=1;z++)for(int y=-1;y<=1;y++)for(int xx=-1;xx<=1;xx++){ vec3 g=vec3(xx,y,z); vec3 o=h33(i+g); vec3 r=g+o-f; float d=dot(r,r);
    if(d<d1){d2=d1;d1=d;id=o.x;}else if(d<d2)d2=d; } return vec2(sqrt(d2)-sqrt(d1),id); }
vec3 viewDir(vec3 wp){ return isOrthographic ? normalize(vec3(viewMatrix[0][2],viewMatrix[1][2],viewMatrix[2][2])) : normalize(cameraPosition-wp); }
`;
const PREMUL = { transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
const ADD = { transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor };

// V0.1.27 PX1：近鏡頭淡出（森林 VR 視角／WebXR 才開）：uNear＝[開始, 完全看得到]（公尺）、uNearOn 全部材質共用一個
const NEAR_ON = { value: 0 };
const NEAR_GLSL = /* glsl */`uniform vec2 uNear; uniform float uNearOn;
float nearK(vec3 wp){ if(uNearOn<.5||uNear.y<=0.||isOrthographic) return 1.; return smoothstep(uNear.x,uNear.y,distance(cameraPosition,wp)); }`;
// 森林／WebXR＝用各特效自己的距離（公尺）；鏡頭／AR 模式（透視鏡頭 fov < 55，鏡頭在 z＝D 看向畫面那一層）＝比畫面那一層近到 0.7D 以內就淡出／縮小
let LAST_VR = false;   // 最近一次畫土系網格時是不是森林／MR 視角（新特效第一格還沒畫過時用它判斷）
function nearHook(o) { o.onBeforeRender = (r, sc, cam) => {
  const m = o.material, u = m && m.uniforms && m.uniforms.uNear; if (u && !m.userData.nb) m.userData.nb = u.value.clone();
  const xr = !!(r.xr && r.xr.isPresenting), persp = !!cam.isPerspectiveCamera; LAST_VR = xr || (persp && cam.fov >= 55);
  if (xr || (persp && cam.fov >= 55)) { NEAR_ON.value = 1; if (u) u.value.copy(m.userData.nb); }
  else if (persp) { const D = Math.abs(cam.position.z), k = m && m.userData.dustK ? [.55, .95] : [.35, .7]; NEAR_ON.value = D > 0 ? 1 : 0; if (u) u.value.set(D * k[0], D * k[1]); }   // 半透明的塵：範圍大一點（鏡頭前不留一大片塵霧）
  else NEAR_ON.value = 0; }; }
// V0.1.27 PX1：森林／MR（公尺）裡整體縮放上限：主程式有時給很大的縮放（例：落石命中爆炸 ×27 → 碎石一顆好幾公尺、從鏡頭前飛過）
//   第一個網格 render 時記下是不是森林／MR 視角，update 時把 root 的世界縮放壓到 cap 以內
function scaleCap(root, S, cap, mesh) {
  let vr = null; const nh = mesh.onBeforeRender;
  mesh.onBeforeRender = (r, sc, cam) => { vr = !!((r.xr && r.xr.isPresenting) || (cam.isPerspectiveCamera && cam.fov >= 55)); nh && nh(r, sc, cam); };
  const w = new V3();
  return () => { root.scale.setScalar(S); root.updateWorldMatrix(true, false); root.getWorldScale(w);
    if (!(vr ?? LAST_VR) && w.x <= 6) return;   // 還沒畫過、但縮放大到不合理（> 6）也當成森林處理
    if (w.x > cap) root.scale.setScalar(S * cap / w.x); };
}
function applyNear(obj, near) { obj.traverse(o => { const m = o.material; if (m && m.uniforms && m.uniforms.uNear) m.uniforms.uNear.value.set(near[0], near[1]); }); }
function nearOpt(opts, def) { const n = opts.nearFade; if (typeof n === 'number') return n > 0 ? [n * .4, n] : [0, 0]; return def; }
const nearU = () => ({ uNear: { value: new THREE.Vector2(0, 0) }, uNearOn: NEAR_ON });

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
  // V0.1.27 PX1：離鏡頭太近的岩塊整顆縮小（不透明的岩石不用半透明淡出，避免擋住後面）
#ifdef USE_INSTANCING
  vec3 ic=(modelMatrix*instanceMatrix*vec4(0.,0.,0.,1.)).xyz;
#else
  vec3 ic=(modelMatrix*vec4(0.,0.,0.,1.)).xyz;
#endif
  float nk=nearK(ic); p.xyz*=nk;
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
// V0.1.27 PX1：岩石改成「平面著色低多邊形」：拿掉 fbm 雜訊、花崗岩顆粒、苔蘚、岩層紋（照片質感）；
//   每一面一個深淺（頂點色 ±6%），3 階打光，輪廓的面壓暗（#2A2520）＝亮背景的暗邊；
//   裂縫＝3D Voronoi 的格子邊界（直線段的多邊形裂紋），細線、琥珀金 #E6B04A（面積 ≤ 15%），只有部分裂縫發光
const ROCK_FS = /* glsl */`
uniform float uTime,uHeat,uOpacity,uSoilY,uSoil,uPlain,uClipY,uHot,uSeed,uCrack,uMoss,uNS,uCW,uRimHot;
uniform vec4 uCrk[4]; uniform vec3 uHotDir;
varying vec3 vOP, vWP, vCol, vLP; varying float vIS, vOY;
${NOISE}
vec3 amber(float x){ return x<.5 ? mix(vec3(.54,.24,.06),vec3(.902,.69,.29),step(.25,x)) : mix(vec3(.902,.69,.29),vec3(.91,.824,.627),step(.85,x)); }
void main(){
  if(vLP.y<uClipY) discard;
  vec3 n=normalize(cross(dFdx(vWP),dFdy(vWP)));
  vec3 V=viewDir(vWP);
  float fh=h3(floor(n*5.+.5)+vec3(vIS*.37,uSeed,0.));          // 每一面一個亂數（同一面同一個值）
  vec3 alb=vCol*(.95+.1*fh);
  vec3 em=vec3(0.);
  vec3 DK=vec3(.165,.145,.125);
  if(uPlain<.5){
    float sl=uSoil*step(vOY,uSoilY);
    alb=mix(alb,vec3(.29,.215,.15)*(.95+.1*fh),sl);
    vec2 vc=vor3(vOP*2.6+uSeed);
    float w=.02*uCW;
    float cw=(1.-smoothstep(w*.55,w,vc.x))*uCrack*(1.-sl);
    float on=step(.68,fract(vc.y*7.31+.2));                       // 只有約三成的裂縫發光（其餘是暗縫）
    alb=mix(alb,DK,cw*(.45+.45*on));
    float br=.8+.2*sin(uTime*2.7+vc.y*37.);
    float ht=clamp(uHeat*br,0.,1.4);
    em=amber(.3+.45*ht+.3*step(vc.x,w*.3))*cw*on*smoothstep(.05,.35,ht);
  }
  vec3 L=normalize(vec3(.45,.85,.5));
  float dif=max(dot(n,L),0.);
  float lit=dif>.62?1.:dif>.25?.74:.5;                           // 3 階平面打光
  vec3 col=alb*lit*mix(vec3(.85,.86,.9),vec3(1.04,1.,.94),step(.25,dif))+em;
  float rim=1.-max(dot(n,V),0.);
  col=mix(col,DK*.8,smoothstep(.62,.8,rim)*.8);                   // 暗邊（輪廓的面）
  float hf=uHot*step(.5,dot(n,uHotDir)+fh*.3);                    // 隕石迎風面燒紅（平面色帶）
  col=mix(col,amber(.35+.5*fh),hf*.85);
  if(uRimHot>.35) col=mix(col,amber(.3+.4*fh),step(.74,rim)*clamp((uRimHot-.35)*1.5,0.,1.)*.85);   // 剛炸開的碎石：熱邊（只在剛炸開那一下）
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
  const m = new THREE.ShaderMaterial({
    uniforms: {
      uTime: { value: 0 }, uHeat: { value: o.heat ?? 0.4 }, uOpacity: { value: 1 }, uSoilY: { value: o.soilY ?? -9 }, uSoil: { value: o.soil ?? 0 },
      uPlain: { value: o.plain ? 1 : 0 }, uClipY: { value: o.clipY ?? -1e9 }, uHot: { value: o.hot ?? 0 }, uHotDir: { value: new V3(0, 0, 1) },
      uSeed: { value: (o.seed || 1) * 1.37 % 40 }, uCrack: { value: o.crack ?? 0 }, uMoss: { value: o.moss ?? 0 }, uNS: { value: o.ns ?? 1 },
      uCrk: { value: o.crk || crackPlanes(R, o.ncrack ?? 3, o.vcrack) }, uCW: { value: o.cw ?? 1 }, uRimHot: { value: o.rimHot ?? 0 }, uLocal: { value: new THREE.Matrix4() }, uSway: { value: 1 }, ...nearU(),
    },
    vertexShader: ROCK_VS, fragmentShader: ROCK_FS, vertexColors: true, depthTest: true, depthWrite: true, ...PREMUL,
    side: o.double ? THREE.DoubleSide : THREE.FrontSide,
  });
  m.defines = {}; if (!o.mobile) m.defines.HQ = ''; if (o.sway) m.defines.SWAY = ''; if (o.wnoise) m.defines.WNOISE = '';
  return m;
}

// 塵土（乾淨、有體積感的沙色煙團）：網格（球、環、圓筒）＋ 視角厚度 × 雜訊
const DUST_VS = /* glsl */`
varying vec3 vOP,vWP,vWN; varying float vIS;
void main(){ vec4 p=vec4(position,1.); vec3 nr=normal; vIS=0.;
#ifdef USE_INSTANCING
  p=instanceMatrix*p; nr=mat3(instanceMatrix)*nr; vIS=float(gl_InstanceID);
#endif
  vOP=position; vec4 wp=modelMatrix*p; vWP=wp.xyz; vWN=normalize(mat3(modelMatrix)*nr); gl_Position=projectionMatrix*viewMatrix*wp; }`;
// V0.1.27 PX1：塵團改成硬邊、2 階明暗（上亮下暗）的低面數雲塊（B S6），顏色用土的色票（塵 #9C8A72／暗 #4A3F33）
const DUST_FS = /* glsl */`
uniform float uTime,uOpacity,uNF,uYF,uSeed,uEdge; uniform vec3 uColA,uColB,uWarm; uniform float uWarmAmt;
varying vec3 vOP,vWP,vWN; varying float vIS;
${NOISE}
${NEAR_GLSL}
void main(){
  vec3 n=normalize(vWN); vec3 V=viewDir(vWP); float f=abs(dot(n,V));
  vec3 q=vOP*uNF+vIS*7.3+uSeed;
  float nz=vn(q+vec3(0.,-uTime*.7,uTime*.2))*.62+vn(q*2.7+vec3(uTime*.3,0.,0.))*.38;
  float d=pow(f,1.5)*(.1+nz*1.4);
  float a=smoothstep(uEdge+.18,uEdge+.26,d)*.72;
  if(uYF>0.) a*=step(vOP.y,uYF*.8)*step(0.,vOP.y);
  a*=uOpacity*nearK(vWP); if(a<.01) discard;
  float lit=.5+.5*dot(n,normalize(vec3(.4,.85,.45)));
  vec3 c=mix(uColB,uColA,step(.55,lit*.75+nz*.35));
  c=mix(c,uWarm,uWarmAmt*.5);
  gl_FragColor=vec4(c*a,a);
}`;
const DUST_A = [0.61, 0.54, 0.45], DUST_B = [0.29, 0.247, 0.2];
function dustMat(o = {}) {
  return dustK(new THREE.ShaderMaterial({
    uniforms: { uTime: { value: 0 }, uOpacity: { value: 1 }, uNF: { value: o.nf ?? 3 }, uYF: { value: o.yf ?? 0 }, uSeed: { value: o.seed ?? 0 }, uEdge: { value: o.edge ?? 0.18 },
      uColA: { value: new THREE.Color(...DUST_A) }, uColB: { value: new THREE.Color(...DUST_B) },   // V0.1.27 PX1：一律用土的色票（以前米白，亮背景看不到）
      uWarm: { value: new THREE.Color(1, 0.45, 0.12) }, uWarmAmt: { value: o.warm ?? 0 }, ...nearU() },
    vertexShader: DUST_VS, fragmentShader: DUST_FS, depthTest: true, depthWrite: false, side: o.side ?? THREE.FrontSide, ...PREMUL,
  }));
}
function dustK(m) { m.userData.dustK = 1; return m; }
// 拖尾：沿 -z 的錐殼，一絲一絲往後流的條紋
const TRAIL_FS = /* glsl */`
uniform float uTime,uOpacity,uLen,uSpeed,uSeed,uFire,uStreak,uPuff,uPF; uniform vec3 uColA,uColB;
varying vec3 vOP,vWP,vWN; varying float vIS;
${NOISE}
${NEAR_GLSL}
void main(){
  vec3 n=normalize(vWN); vec3 V=viewDir(vWP); float f=abs(dot(n,V));
  float s=clamp(-vOP.z/uLen,0.,1.);
  vec2 ang=normalize(vOP.xy+1e-5);
  float z=s*uLen;
  float st=vn(vec3(ang*uStreak,z*2.2-uTime*uSpeed+uSeed))*.6+vn(vec3(ang*uStreak*2.4+3.+uSeed,z*5.-uTime*uSpeed*1.4))*.4;
  if(uPuff>0.){ float pf=vn(vOP*vec3(5.,5.,2.5)*uPF+vec3(0.,0.,uTime*uSpeed*.5)+uSeed)*.6+vn(vOP*11.*uPF+uSeed)*.4; st=mix(st,pf,.45)*(.7+.5*pf); }   // 蓬鬆的沙團
  // V0.1.27 PX1：硬邊條紋、2 階色（一般混色）；火尾改成琥珀／餘燼色帶，不再用加法
  float a=step(s*.55+.42,st)*smoothstep(0.,.08,s)*step(.18,f)*(1.-s*.5)*.9;
  a*=uOpacity*nearK(vWP); if(a<.01) discard;
  vec3 c;
  if(uFire>.5){ float h=1.2-s*1.3+st*.35; c=h>.75?vec3(.902,.69,.29):h>.4?vec3(.76,.3,.06):vec3(.37,.1,.03); }
  else c=mix(uColB,uColA,step(.6,st*1.1-s*.25+.1));
  gl_FragColor=vec4(c*a,a);
}`;
function trailMat(o = {}) {
  return dustK(new THREE.ShaderMaterial({
    uniforms: { uTime: { value: 0 }, uOpacity: { value: 1 }, uLen: { value: o.len ?? 1 }, uSpeed: { value: o.speed ?? 6 }, uSeed: { value: o.seed ?? 0 }, uFire: { value: o.fire ? 1 : 0 }, uStreak: { value: o.streak ?? 2.2 }, uPuff: { value: o.puff ?? 0 }, uPF: { value: o.pf ?? 1 },
      uColA: { value: new THREE.Color(...(o.a || DUST_A)) }, uColB: { value: new THREE.Color(...(o.b || DUST_B)) }, ...nearU() },
    vertexShader: DUST_VS, fragmentShader: TRAIL_FS, depthTest: true, depthWrite: false, side: THREE.DoubleSide, ...PREMUL,
  }));
}
// 光暈（小 billboard，加亮）
const GLOW_VS = /* glsl */`uniform float uSize; varying vec2 vU;
void main(){ vU=position.xy; vec4 mv=modelViewMatrix*vec4(0.,0.,0.,1.); float sc=length(modelMatrix[0].xyz); mv.xy+=position.xy*uSize*sc; mv.z+=position.z*uSize*sc; gl_Position=projectionMatrix*mv; }`;
const GLOW_FS = /* glsl */`uniform vec3 uCol; uniform float uOpacity; varying vec2 vU;
void main(){ float r=length(vU)*2.; float a=step(r,.7)*(.5+.5*step(r,.4))*min(uOpacity,.6); gl_FragColor=vec4(uCol*a,0.); }`;   // V0.1.27 PX1：只當 ≤0.1 秒的硬邊閃光，不再是柔光暈
function glowMesh(col, size) {   // V0.1.27 PX1：不畫（硬邊閃光碟在鏡頭前很醜；B4 不准光暈），保留物件讓介面不變
  const m = new THREE.Mesh(new THREE.IcosahedronGeometry(0.5, 2), new THREE.ShaderMaterial({ uniforms: { uCol: { value: new THREE.Color(...col) }, uSize: { value: size }, uOpacity: { value: 1 } }, vertexShader: GLOW_VS, fragmentShader: GLOW_FS, depthTest: false, depthWrite: false, ...ADD }));
  m.frustumCulled = false; m.visible = false; m.onBeforeRender = () => { m.visible = false; }; return m;
}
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
vec3 lava(float x){ x=clamp(x,0.,1.4); vec3 c=mix(vec3(.35,.03,.0),vec3(1.,.3,.03),smoothstep(0.,.4,x)); c=mix(c,vec3(1.,.68,.2),smoothstep(.35,.8,x)); return mix(c,vec3(1.,.96,.82),smoothstep(.8,1.3,x)); }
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
function disposeAll(obj) { obj.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.material) (Array.isArray(o.material) ? o.material : [o.material]).forEach(m => m.dispose()); }); }
function setTime(mats, t) { for (const m of mats) if (m.uniforms.uTime) m.uniforms.uTime.value = t; }
const RO = { ground: 10, rock: 20, dust: 30, trail: 25, glow: 40 };   // 各圖層的 renderOrder（相對值，遊戲可整體加 offset）
function ro(o, k) { o.renderOrder = RO[k]; nearHook(o); return o; }

// 一包「碎石四散」：給爆炸、漩渦塌縮、石柱噴發共用
function makeShardBurst(root, R, o) {
  const { n = 24, detail = 1, sizeMin = 0.06, sizeMax = 0.16, speed = [2.6, 4.4], up = 0.3, drag = 3, grav = 5.5, mobile = false, seed = 3, heat = 0.25, hot = 0, plane = null, clipY } = o;
  const geo = rockGeo({ detail, seed, cuts: 7, cutMin: 0.55, cutVar: 0.2, rough: 0.45 });
  const mat = rockMat({ seed, crack: 0, moss: 0.25, mobile, heat, hot, clipY });
  const im = ro(new THREE.InstancedMesh(geo, mat, n), 'rock'); im.frustumCulled = false; root.add(im);
  const P = []; for (let i = 0; i < n; i++) {
    const d = randDir(R).clone(); if (plane === 'xz') { d.y = Math.abs(d.y) * 0.5 + 0.35; } d.y += up; d.normalize();
    P.push({ d, v: speed[0] + (speed[1] - speed[0]) * R(), s: sizeMin + (sizeMax - sizeMin) * Math.pow(R(), 1.6), ax: randDir(R).clone(), w: 6 + R() * 14, sq: new V3(0.7 + R() * 0.6, 0.6 + R() * 0.5, 0.7 + R() * 0.6), o: randDir(R).clone().multiplyScalar(0.12 * R()) });
  }
  return {
    im, mat,
    set(t, life, origin = null, scaleK = 1) {   // t＝爆開後經過時間；life＝全長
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
  const { n = 36, size = [0.018, 0.04], speed = [3.5, 6], up = 0.2, drag = 2.5, grav = 6, col = [0.36, 0.27, 0.18], plane = null } = o;
  const geo = gritGeo(col), mat = rockMat({ plain: true, mobile: o.mobile, clipY: o.clipY });
  const im = ro(new THREE.InstancedMesh(geo, mat, n), 'rock'); im.frustumCulled = false; root.add(im);
  const P = []; for (let i = 0; i < n; i++) { const d = randDir(R).clone(); if (plane === 'xz') d.y = Math.abs(d.y) * 0.6 + 0.3; d.y += up; d.normalize(); P.push({ d, v: speed[0] + (speed[1] - speed[0]) * R(), s: size[0] + (size[1] - size[0]) * R(), ax: randDir(R).clone(), w: 10 + R() * 20, delay: R() * 0.05 }); }
  return {
    im, mat,
    set(t, life, origin = null, scaleK = 1) {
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
// 熔岩火星（V0.1.27，能量感）：沿速度方向拉長的小菱形，加亮；底下墊一圈暗紅（一般混色）讓亮背景也看得到
const SPARK_VS = /* glsl */`
attribute vec4 aSp; uniform float uSz; varying float vK; varying vec2 vQ;
void main(){ vK=aSp.w; vQ=position.xy; vec4 c=modelViewMatrix*vec4(aSp.xyz,1.);
  float sc=length(modelMatrix[0].xyz); c.xy+=position.xy*uSz*sc*aSp.w; gl_Position=projectionMatrix*c; }`;
const SPARK_FS = /* glsl */`
uniform float uOpacity,uDark; varying float vK; varying vec2 vQ;
${'vec3 lava(float x){ x=clamp(x,0.,1.4); vec3 c=mix(vec3(.35,.03,.0),vec3(1.,.3,.03),smoothstep(0.,.4,x)); c=mix(c,vec3(1.,.68,.2),smoothstep(.35,.8,x)); return mix(c,vec3(1.,.96,.82),smoothstep(.8,1.3,x)); }'}
void main(){ float r=(abs(vQ.x)+abs(vQ.y))*2.; if(r>1.) discard;   // V0.1.27 PX1：硬邊菱形（琥珀金芯＋暗邊），一般混色
  float a=uOpacity*step(.001,vK);
  if(uDark>.5){ gl_FragColor=vec4(vec3(.165,.145,.125)*a*.8,a*.8); return; }
  if(r>.62) discard; vec3 c=r<.3?vec3(.91,.824,.627):vec3(.902,.69,.29); gl_FragColor=vec4(c*a,a); }`;
function makeSparks(root, n, o = {}) {
  const g = new THREE.InstancedBufferGeometry(); const pl = new THREE.PlaneGeometry(1, 1); g.index = pl.index; g.setAttribute('position', pl.attributes.position);
  const sp = new THREE.InstancedBufferAttribute(new Float32Array(n * 4), 4); sp.setUsage(THREE.DynamicDrawUsage); g.setAttribute('aSp', sp); g.instanceCount = n;
  const mk = (dark) => new THREE.ShaderMaterial({ uniforms: { uOpacity: { value: 1 }, uSz: { value: o.size ?? 0.035 }, uDark: { value: dark ? 1 : 0 } }, vertexShader: SPARK_VS, fragmentShader: SPARK_FS, depthTest: true, depthWrite: false, ...PREMUL });
  const md = mk(true), ma = mk(false);
  const d = new THREE.Mesh(g, md), a = new THREE.Mesh(g, ma); d.frustumCulled = a.frustumCulled = false; d.renderOrder = RO.glow - 1; a.renderOrder = RO.glow; root.add(d, a);
  return { mats: [md, ma], set(i, p, k) { sp.setXYZW(i, p.x, p.y, p.z, Math.max(0, k)); }, commit() { sp.needsUpdate = true; }, opacity(v) { md.uniforms.uOpacity.value = ma.uniforms.uOpacity.value = v; }, dispose() { g.dispose(); pl.dispose(); } };
}
// 幾團乾淨的塵（低面數球，往外擴散、淡出）
function makePuffs(root, R, o) {
  const { n = 6, mobile = false, r0 = 0.12, r1 = 0.45, dist = 0.5, up = 0.15, a = null, b = null, seed = 1, opa = 0.45, plane = null } = o;
  const geo = new THREE.IcosahedronGeometry(1, 1);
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
        p.m.uniforms.uOpacity.value = opa * smooth(0, 0.12, u) * (1 - smooth(0.35, 1, u));
        p.m.uniforms.uEdge.value = 0.18 + 0.35 * u;    // 越散越稀，邊緣一絲一絲
        p.m.uniforms.uTime.value = tm + t;
      }
    }
  };
}

// 往外噴的塵柱（一絲一絲的沙）：沿 -z 的錐殼，mesh 轉到噴的方向
function makeJets(root, R, o) {
  const { dirs, len = 1.2, r0 = 0.06, r1 = 0.35, seed = 1, opa = 0.6, mobile = false, origin = null } = o;
  const geo = coneGeo(len, r0, r1, mobile ? 6 : 8, 4);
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
        p.m.uniforms.uOpacity.value = opa * smooth(0, 0.1, u) * (1 - smooth(0.3, 1, u)); p.m.uniforms.uTime.value = tm + t;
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
    rockGeo({ detail: mob ? 2 : 3, seed, size: [1.06, 0.95, 0.96], cuts: 15, cutMin: 0.6, cutVar: 0.16, rough: 0.24, soilY: SOILY }),
    rockMat({ seed, soil: 1, soilY: SOILY, crack: 1, moss: 1, heat: 0.4, mobile: mob, ncrack: 3 })), 'rock');
  spin.add(rock);
  // 底下黏的土塊
  const lumps = [];
  const nl = mob ? 2 : 4;
  for (let i = 0; i < nl; i++) {
    const a = i / nl * TAU + R() * 0.8, rr = 0.12 + R() * 0.12;
    const g = rockGeo({ detail: 1, seed: seed + 50 + i, cuts: 0, rough: 0.7, freq: 2.2, soilCol: [0.3, 0.21, 0.13], tintVar: 0.06 });
    const m = ro(new THREE.Mesh(g, rockMat({ seed: seed + 50 + i, soil: 1, soilY: 9, mobile: mob })), 'rock');
    const s = 0.2 + R() * 0.14; m.scale.set(s, s * 0.8, s); m.position.set(Math.cos(a) * rr, -0.36 - R() * 0.06, Math.sin(a) * rr); m.rotation.set(R() * 3, R() * 3, R() * 3);
    spin.add(m); lumps.push(m);
  }
  // 細根＋被扯斷的草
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
  const rootsMesh = ro(new THREE.Mesh(mergeGeos(parts), rockMat({ plain: true, mobile: mob })), 'rock'); spin.add(rootsMesh);
  const blades = []; const ng = mob ? 9 : 18;
  for (let i = 0; i < ng; i++) {
    const a = R() * TAU, rr = 0.36 + R() * 0.06;
    const rootP = new V3(Math.cos(a) * rr, SOILY - 0.02 - R() * 0.06, Math.sin(a) * rr);
    const out = new V3(Math.cos(a), 0, Math.sin(a));
    const up = R() < 0.65 ? 0.4 + R() * 0.7 : -0.4 - R() * 0.4;
    const dir = out.clone().multiplyScalar(0.6 + R() * 0.5).add(new V3((R() - 0.5) * 0.5, up, (R() - 0.5) * 0.5)).normalize();
    const dry = R() < 0.35;
    blades.push(grassGeo(rootP, dir, 0.1 + R() * 0.16, 0.0045 + R() * 0.003, 0.04 + R() * 0.07, dry ? [0.4, 0.37, 0.19] : [0.2, 0.29, 0.08], dry ? [0.66, 0.58, 0.34] : [0.44, 0.52, 0.2], mob ? 4 : 5));
  }
  const grass = ro(new THREE.Mesh(mergeGeos(blades), rockMat({ plain: true, mobile: mob, double: true, sway: true })), 'rock'); spin.add(grass);
  // 往下掉的泥土碎屑（固定週期、用種子，不會閃）
  const NC = mob ? 10 : 22;
  const crumbs = ro(new THREE.InstancedMesh(gritGeo([0.3, 0.21, 0.13]), rockMat({ plain: true, mobile: mob }), NC), 'rock'); crumbs.frustumCulled = false; root.add(crumbs);
  const CP = []; for (let i = 0; i < NC; i++) CP.push({ per: 0.9 + R() * 0.9, ph: R(), x: (R() - 0.5) * 0.45, z: (R() - 0.5) * 0.45, s: 0.018 + R() * 0.03, ax: randDir(R).clone(), dx: (R() - 0.5) * 0.15, dz: (R() - 0.5) * 0.15 });
  // 飛行拖尾：一絲一絲的沙塵＋碎石
  const trailG = new THREE.Group(); root.add(trailG);
  const tmat = trailMat({ len: 2.0, speed: 7, seed: seed, streak: 3.2 });
  const trail = ro(new THREE.Mesh(coneGeo(2.0, 0.24, 0.5, mob ? 10 : 14, mob ? 5 : 8), tmat), 'trail'); trail.frustumCulled = false; trailG.add(trail);
  const NO = mob ? 3 : 5, NP = mob ? 3 : 6, NS = mob ? 6 : 14;
  const pebMat = rockMat({ seed: seed + 9, moss: 0.3, mobile: mob });
  const orbit = ro(new THREE.InstancedMesh(rockGeo({ detail: 0, seed: seed + 9, cuts: 4, rough: 0.5 }), pebMat, NO + NP), 'rock'); orbit.frustumCulled = false; root.add(orbit);
  const OP = []; for (let i = 0; i < NO; i++) OP.push({ r: 0.62 + R() * 0.16, a: i / NO * TAU + R() * 0.6, w: 0.35 + R() * 0.25, y: (R() - 0.5) * 0.35, tl: (R() - 0.5) * 0.5, s: 0.045 + R() * 0.035, ax: randDir(R).clone() });
  const PP = []; for (let i = 0; i < NP; i++) PP.push({ per: 1.4 + R() * 1.2, ph: R(), x: (R() - 0.5) * 0.4, z: (R() - 0.5) * 0.4, s: 0.03 + R() * 0.025, ax: randDir(R).clone() });
  const sandMat = rockMat({ plain: true, mobile: mob });
  const sand = ro(new THREE.InstancedMesh(gritGeo([0.8, 0.75, 0.66]), sandMat, NS), 'rock'); sand.frustumCulled = false; root.add(sand);
  const SP = []; for (let i = 0; i < NS; i++) SP.push({ per: 2 + R() * 2, ph: R(), a: R() * TAU, r: 0.3 + R() * 0.35, s: 0.008 + R() * 0.01, sw: R() * 6 });
  // V0.1.27：飛行時的塵帶（一般混色的土色，亮背景看得到）＋往後甩的碎石；平常從岩縫冒出的熔岩火星
  const dmat = trailMat({ len: 2.6, speed: 5, seed: seed + 3, streak: 1.4, puff: 1, pf: 0.8, a: [0.62, 0.52, 0.4], b: [0.3, 0.23, 0.16] });
  const dband = ro(new THREE.Mesh(coneGeo(2.6, 0.3, 0.85, mob ? 10 : 14, mob ? 5 : 8), dmat), 'trail'); dband.frustumCulled = false; trailG.add(dband);
  const NTR = mob ? 6 : 12, trm = rockMat({ seed: seed + 13, moss: 0.2, mobile: mob, crack: 1, cw: 2, heat: 0.8, rimHot: 0.5 });
  const trk = ro(new THREE.InstancedMesh(rockGeo({ detail: 0, seed: seed + 13, cuts: 4, rough: 0.5 }), trm, NTR), 'rock'); trk.frustumCulled = false; root.add(trk);
  const TRP = []; for (let i = 0; i < NTR; i++) TRP.push({ per: 0.45 + R() * 0.35, ph: R(), o: randDir(R).clone().multiplyScalar(0.18 + R() * 0.2), s: 0.035 + R() * 0.045, ax: randDir(R).clone(), v: 2.4 + R() * 1.8 });
  const NE = mob ? 8 : 16, sparks = makeSparks(root, NE, { size: 0.03 });
  const EP = []; for (let i = 0; i < NE; i++) EP.push({ per: 0.9 + R() * 0.9, ph: R(), d: randDir(R).clone(), w: (R() - 0.5) * 2 });
  const mats = [rock.material, rootsMesh.material, grass.material, crumbs.material, tmat, pebMat, sandMat, dmat, trm, ...lumps.map(l => l.material)];
  let fly = 0; const dl = new V3(0, 0, -1), down = new V3(), side = new V3();
  return {
    obj,
    update(t, dt = 1 / 60, state = {}) {
      setTime(mats, t);
      const heat = state.heat ?? 0;
      rock.material.uniforms.uHeat.value = 0.4 + heat * 0.8 + 0.2 * Math.sin(t * 2.3) + 0.07 * Math.sin(t * 5.1);   // 岩縫的光在呼吸
      spin.rotation.set(Math.sin(t * 0.71) * 0.09, t * 0.35, Math.sin(t * 0.53) * 0.07);
      spin.position.y = Math.sin(t * 1.4) * 0.018;
      fly += ((state.flying ? 1 : 0) - fly) * Math.min(1, (dt || 0.016) * 10);
      if (state.flying && state.dir) worldDirToLocal(root, state.dir, dl);
      trailG.quaternion.setFromUnitVectors(_Z, dl);
      trail.visible = dband.visible = fly > 0.02; tmat.uniforms.uOpacity.value = fly * 0.8; dmat.uniforms.uOpacity.value = fly * 0.7;
      for (let i = 0; i < NTR; i++) {   // 飛行時往後甩的碎石（帶熔岩邊）
        const c = TRP[i], ph = (t / c.per + c.ph) % 1;
        if (fly < 0.05) { hideInst(trk, i); continue; }
        _v.copy(c.o).multiplyScalar(1 + ph * 1.6).addScaledVector(dl, -(0.3 + c.v * ph * c.per));
        _q.setFromAxisAngle(c.ax, t * 9 + i); setInst(trk, i, _v, _q, c.s * fly * (1 - ph * ph) * Math.min(1, ph * 12));
      }
      trk.instanceMatrix.needsUpdate = true;
      for (let i = 0; i < NE; i++) {   // 岩縫冒出的火星：從表面往上、往外飄，邊飄邊暗
        const c = EP[i], ph = (t / c.per + c.ph) % 1;
        _v.copy(c.d).multiplyScalar(0.42 + ph * 0.25); _v.y = Math.abs(_v.y) * 0.6 - 0.05 + ph * 0.45;
        side.set(-c.d.z, 0, c.d.x).multiplyScalar(Math.sin(t * 3 + i) * 0.04 * ph); _v.add(side).addScaledVector(dl, -fly * 1.8 * ph);
        sparks.set(i, _v, (1 - ph) * Math.min(1, ph * 8) * (0.6 + 0.4 * heat + 0.3 * Math.sin(t * 9 + i * 2)));
      }
      sparks.commit();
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
    },
    dispose() { disposeAll(obj); sparks.dispose(); obj.removeFromParent(); },
  };
}

// ═════════════ 2. 岩彈 ═════════════
export function createBolt(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 21, R = mulberry32(seed);
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const aim = new THREE.Group(); root.add(aim);
  const shardG = new THREE.Group(); aim.add(shardG);
  const shard = ro(new THREE.Mesh(rockGeo({ detail: mob ? 1 : 2, seed, size: [0.5, 0.45, 1.25], cuts: 9, cutMin: 0.5, cutVar: 0.18, rough: 0.35 }),
    rockMat({ seed, crack: 1, ncrack: 2, heat: 0.9, moss: 0.3, mobile: mob, rimHot: 0.45 })), 'rock');
  shard.scale.setScalar(0.66); shardG.add(shard);   // V0.1.27：岩彈放大 1.5 倍＋熔岩發光邊
  const tmat = trailMat({ len: 1.9, speed: 9, seed, streak: 2.4, puff: 1 });
  const trail = ro(new THREE.Mesh(coneGeo(1.9, 0.14, 0.48, mob ? 8 : 12, mob ? 5 : 8), tmat), 'trail'); trail.frustumCulled = false; aim.add(trail);
  const dmat = trailMat({ len: 2.4, speed: 6, seed: seed + 5, streak: 1.3, puff: 1, pf: 0.9, a: [0.6, 0.5, 0.38], b: [0.28, 0.21, 0.14] });   // 濃的土色塵帶（一般混色）
  const dband = ro(new THREE.Mesh(coneGeo(2.0, 0.16, 0.42, mob ? 8 : 12, mob ? 5 : 8), dmat), 'trail'); dband.frustumCulled = false; aim.add(dband);   // V0.1.27 PX1：塵帶細一點
  const NP = mob ? 10 : 20;
  const peb = ro(new THREE.InstancedMesh(rockGeo({ detail: 0, seed: seed + 3, cuts: 4, rough: 0.5 }), rockMat({ seed: seed + 3, moss: 0, mobile: mob, crack: 1, cw: 2, heat: 0.7, rimHot: 0.35 }), NP), 'rock'); peb.frustumCulled = false; aim.add(peb);
  const NG = mob ? 12 : 30;
  const grit = ro(new THREE.InstancedMesh(gritGeo([0.5, 0.46, 0.4]), rockMat({ plain: true, mobile: mob }), NG), 'rock'); grit.frustumCulled = false; aim.add(grit);
  const PP = []; for (let i = 0; i < NP + NG; i++) PP.push({ per: 0.28 + R() * 0.2, ph: R(), r: randDir(R).clone(), s: i < NP ? 0.04 + R() * 0.05 : 0.014 + R() * 0.016, ax: randDir(R).clone(), v: 2.2 + R() * 1.6 });
  const mats = [shard.material, tmat, dmat, peb.material, grit.material];
  applyNear(obj, nearOpt(opts, [0.25, 0.6]));
  const dir = new V3(0, 0, -1), down = new V3();
  if (opts.dir) dir.copy(opts.dir);
  return {
    obj,
    update(t, dt, state = {}) {
      setTime(mats, t);
      if (state.dir) dir.copy(state.dir); tmat.uniforms.uOpacity.value = 0.5 * smooth(0.04, 0.3, t); dmat.uniforms.uOpacity.value = 0.5 * smooth(0.06, 0.35, t);   // V0.1.27 PX1：剛出手（在鏡頭前）先不拖塵
      aimGroup(aim, root, dir);
      shardG.rotation.z = t * 16; shard.rotation.x = Math.sin(t * 9) * 0.15;
      shard.material.uniforms.uHeat.value = 0.85 + 0.25 * Math.sin(t * 17);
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
    },
    dispose() { disposeAll(obj); obj.removeFromParent(); },
  };
}

// ═════════════ 3. 命中爆炸（岩石碎裂） ═════════════
export function createExplosion(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 31, R = mulberry32(seed), LIFE = opts.life ?? 0.55;
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  // V0.1.27：碎石放大 1.5 倍、帶熔岩發光邊（慢慢冷卻）、塵尾加濃、加熔岩火星
  const shards = makeShardBurst(root, R, { n: mob ? 12 : 20, detail: 1, mobile: mob, seed, sizeMin: 0.09, sizeMax: 0.32, speed: [2.4, 4.2], heat: 0.9 });
  shards.mat.uniforms.uCrack.value = 1; shards.mat.uniforms.uCW.value = 2; shards.mat.uniforms.uRimHot.value = 1.2;
  const grit = makeGrit(root, R, { n: mob ? 20 : 40, mobile: mob, col: [0.44, 0.4, 0.34], speed: [3, 6.5], size: [0.022, 0.055] });
  const puffs = makePuffs(root, R, { n: mob ? 3 : 5, mobile: mob, seed, r0: 0.1, r1: 0.28, dist: 0.42, opa: 0.32 });   // V0.1.27 PX1：塵團縮小（土色深了，大團會蓋畫面）
  const nj = mob ? 6 : 10, dirs = []; for (let i = 0; i < nj; i++) { const d = randDir(R).clone(); d.y = d.y * 0.7 + 0.2; dirs.push(d.normalize()); }
  const jets = makeJets(root, R, { dirs, len: 0.8, r0: 0.06, r1: 0.28, seed, opa: 0.4, mobile: mob });
  const NE = mob ? 10 : 22, sparks = makeSparks(root, NE, { size: 0.04 });
  const EP = []; for (let i = 0; i < NE; i++) { const d = randDir(R).clone(); d.y = Math.abs(d.y) * 0.8 + 0.1; EP.push({ d: d.normalize(), v: 3 + R() * 3.5, k: 0.6 + R() * 0.6 }); }
  const flash = ro(glowMesh([0.902, 0.69, 0.29], 0.7), 'glow'); root.add(flash);
  const mats = [shards.mat, grit.mat];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  const capS = scaleCap(root, S, 1.6, shards.im);   // 碎石最遠約 1.5 單位 → 森林裡半徑 ≤ 約 2.4 公尺
  return {
    obj,
    update(t) {
      setTime(mats, t); capS();
      shards.set(t, LIFE); grit.set(t, LIFE); puffs.set(t, LIFE * 1.1); jets.set(t, LIFE);
      shards.mat.uniforms.uRimHot.value = 0.25 + 1.1 * Math.exp(-t * 5); shards.mat.uniforms.uHeat.value = 0.4 + 0.9 * Math.exp(-t * 4);
      for (let i = 0; i < NE; i++) { const e = EP[i], k = (1 - Math.exp(-3 * t)) / 3; _v.copy(e.d).multiplyScalar(e.v * k); _v.y -= 2.5 * t * t; sparks.set(i, _v, e.k * (1 - smooth(LIFE * 0.4, LIFE, t))); }
      sparks.commit();
      flash.material.uniforms.uOpacity.value = t < 0.08 ? 0.6 : 0;   // V0.1.27 PX1：≤0.08 秒的小閃光
      flash.material.uniforms.uSize.value = 0.4 + t * 3;
      return t < LIFE + 0.02;
    },
    dispose() { disposeAll(obj); sparks.dispose(); obj.removeFromParent(); },
  };
}

// ═════════════ 4. 大範圍爆發：地裂＋石板翹起＋往外擴的震波 ═════════════
export function createNova(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 41, R = mulberry32(seed), LIFE = 1.35, MAXR = 2.2, WAVE = 4.0;   // V0.1.27：1.0→1.35 秒（最外圈石板沉完才結束，不會突然消失）
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const gmat = groundMat(MAXR + 0.2, seed * 0.37, 9); gmat.uniforms.uFill.value = 0.5;
  const ground = ro(new THREE.Mesh(new THREE.CircleGeometry(MAXR + 0.3, 48).rotateX(-Math.PI / 2), gmat), 'ground'); ground.position.y = 0.005; root.add(ground); ground.layers.set(31);   /* 不畫地面裂紋（招式不影響地表） */
  // 石板：不規則多邊形厚板，一圈圈從地裡翹起來（地面以下裁掉）
  const rings = mob ? [[0.45, 6], [0.95, 8], [1.5, 9]] : [[0.42, 7], [0.9, 9], [1.35, 11], [1.8, 13]];
  const NS = rings.reduce((a, r) => a + r[1], 0);
  const smat = rockMat({ seed: seed + 1, crack: 0.55, ncrack: 2, heat: 0.8, moss: 0.3, mobile: mob, clipY: 0, ns: 3.4, wnoise: true, soil: 1, soilY: -0.03 });
  const geoA = slabGeo({ base: [0.42, 0.39, 0.345], n: 10, r: 0.5, h: 0.24, seed: seed + 1, jit: 0.3, bev: 0.15 });
  const geoB = slabGeo({ base: [0.39, 0.36, 0.32], n: 12, r: 0.5, h: 0.26, seed: seed + 2, jit: 0.36, bev: 0.18 });
  geoA.translate(0, -0.11, 0); geoB.translate(0, -0.12, 0);
  const half = Math.ceil(NS / 2);
  const slA = ro(new THREE.InstancedMesh(geoA, smat, half), 'rock'), slB = ro(new THREE.InstancedMesh(geoB, smat, NS - half), 'rock');
  slA.frustumCulled = slB.frustumCulled = false; root.add(slA, slB);
  const SL = []; for (const [rr, n] of rings) for (let i = 0; i < n; i++) {
    const a = (i + R() * 0.4) / n * TAU + rr * 2; const r = rr + (R() - 0.5) * 0.12;
    SL.push({ a, r, tk: r / WAVE, sx: (0.4 + R() * 0.24) * (0.75 + rr * 0.2), sz: (0.32 + R() * 0.2) * (0.75 + rr * 0.2),   /* V0.1.27 PX1：石板 ×0.8 */ tilt: 0.18 + R() * 0.5 + rr * 0.08, yaw: R() * TAU, rise: 0.04 + R() * 0.08, roll: (R() - 0.5) * 0.35 });
  }
  // 震波：貼地往外擴的細塵環＋往上噴的塵柱
  const torMat = dustMat({ seed: seed + 2, nf: 3.2, edge: 0.25 });
  const torus = ro(new THREE.Mesh(new THREE.TorusGeometry(1, 0.13, 6, mob ? 24 : 36).rotateX(Math.PI / 2), torMat), 'dust'); torus.frustumCulled = false; root.add(torus);
  const wallMat = dustMat({ seed: seed + 3, nf: 4, yf: 1, edge: 0.2, side: THREE.DoubleSide });
  const wall = ro(new THREE.Mesh(new THREE.CylinderGeometry(1, 1.06, 1, mob ? 24 : 40, 2, true).translate(0, 0.5, 0), wallMat), 'dust'); wall.frustumCulled = false; root.add(wall);
  const nj = mob ? 5 : 10, jd = [], jo = [], jt = [];
  for (let i = 0; i < nj; i++) { const a = i / nj * TAU + R() * 0.5, r = 0.5 + R() * 1.3; jo.push(new V3(Math.cos(a) * r, 0.02, Math.sin(a) * r)); jd.push(new V3(Math.cos(a) * 0.35, 1, Math.sin(a) * 0.35).normalize()); jt.push(r / WAVE); }
  const jets = makeJets(root, R, { dirs: jd, origin: jo, len: 1.3, r0: 0.08, r1: 0.4, seed: seed + 5, opa: 0.6, mobile: mob });
  jets.list.forEach((p, i) => p.dl = jt[i]);
  // 被震飛的碎石
  const NG = mob ? 16 : 34;
  const gmat2 = rockMat({ plain: true, mobile: mob, clipY: -0.02 });
  const grit = ro(new THREE.InstancedMesh(gritGeo([0.42, 0.38, 0.32]), gmat2, NG), 'rock'); grit.frustumCulled = false; root.add(grit);
  const GP = []; for (let i = 0; i < NG; i++) { const r = 0.2 + R() * MAXR * 0.9; GP.push({ a: R() * TAU, r, tk: r / WAVE, vy: 2 + R() * 2.2, vo: 0.4 + R() * 0.8, s: 0.025 + R() * 0.05, ax: randDir(R).clone() }); }
  const glow = ro(glowMesh([1, 0.5, 0.15], 1.4), 'glow'); glow.position.y = 0.1; root.add(glow);
  // 石板沉回地下時冒的塵霧（遮住石板和地面的接縫）
  const NSD = mob ? 8 : 16, sdMat = dustMat({ seed: seed + 7, nf: 2.6, edge: 0.2, a: [0.78, 0.72, 0.64], b: [0.44, 0.39, 0.33] });
  const sdust = ro(new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 1), sdMat, NSD), 'dust'); sdust.frustumCulled = false; root.add(sdust);
  const SD = []; for (let i = 0; i < NSD; i++) { const sl = SL[Math.floor(i / NSD * NS + R() * 2) % NS]; SD.push({ sl, k: 0.7 + R() * 0.5, sq: new V3(1.3 + R() * 0.4, 0.55 + R() * 0.2, 1.3 + R() * 0.4), j: new V3((R() - 0.5) * 0.25, 0, (R() - 0.5) * 0.25) }); }
  const mats = [smat, torMat, wallMat, gmat2, sdMat];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  const capS = scaleCap(root, S, 1.8, slA);
  const up = new V3(0, 1, 0), tang = new V3(), pos = new V3(), sv = new V3();
  return {
    obj,
    update(t) {
      setTime(mats, t); capS();
      const fr = Math.min(MAXR + 0.25, WAVE * t * (1 - 0.25 * smooth(0, LIFE, t)));
      gmat.uniforms.uR.value = fr;
      gmat.uniforms.uGlow.value = (0.4 + 0.9 * Math.exp(-t * 3)) * (1 - smooth(0.6, LIFE, t)) + 0.15;
      gmat.uniforms.uOpacity.value = 1 - smooth(0.75, LIFE, t);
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
      torMat.uniforms.uOpacity.value = smooth(0, 0.08, t) * (1 - smooth(0.3, 0.95, t)) * 0.6; torMat.uniforms.uEdge.value = 0.25 + 0.3 * tr;
      wall.scale.set(TR * 0.97, 0.3 + 0.5 * tr, TR * 0.97);
      wallMat.uniforms.uOpacity.value = smooth(0, 0.1, t) * (1 - smooth(0.25, 0.85, t)) * 0.5; wallMat.uniforms.uEdge.value = 0.2 + 0.35 * tr;
      jets.set(t, 0.7, t);
      for (let i = 0; i < NG; i++) {
        const p = GP[i], u = t - p.tk; if (u < 0) { hideInst(grit, i); continue; }
        _v.set(Math.cos(p.a) * (p.r + p.vo * u), p.vy * u - 4.9 * u * u, Math.sin(p.a) * (p.r + p.vo * u));
        _q.setFromAxisAngle(p.ax, u * 15); setInst(grit, i, _v, _q, p.s * (1 - smooth(0.5, 0.75, u)));
      }
      grit.instanceMatrix.needsUpdate = true;
      glow.material.uniforms.uOpacity.value = t < 0.08 ? 0.45 : 0; glow.material.uniforms.uSize.value = 0.6 + t * 3;   // V0.1.27 PX1：只留 ≤0.08 秒閃光
      for (let i = 0; i < NSD; i++) {
        const d = SD[i], u = t - d.sl.tk, e = smooth(0.38, 0.62, u) * (1 - smooth(0.75, 1.0, u)); if (e <= 0.001) { hideInst(sdust, i); continue; }
        _v.set(Math.cos(d.sl.a) * d.sl.r, 0.03 + 0.05 * smooth(0.4, 0.9, u), Math.sin(d.sl.a) * d.sl.r).add(d.j);
        _s.copy(d.sq).multiplyScalar(0.36 * d.k * (0.55 + 0.6 * smooth(0.38, 0.9, u)) * e * (0.75 + 0.2 * d.sl.r)); setInstS(sdust, i, _v, _q.identity(), _s);
      }
      sdust.instanceMatrix.needsUpdate = true; sdMat.uniforms.uOpacity.value = 0.75; sdMat.uniforms.uEdge.value = 0.2;
      return t < LIFE + 0.05;
    },
    dispose() { disposeAll(obj); obj.removeFromParent(); },
  };
}

// ═════════════ 5. 石柱：一叢玄武岩柱破土而出 ═════════════
export function createPillar(opts = {}) {
  const mob = !!opts.mobile, S = opts.scale ?? 1, seed = opts.seed ?? 51, R = mulberry32(seed), LIFE = 2.0;
  const obj = new THREE.Group(), root = new THREE.Group(); root.scale.setScalar(S); obj.add(root);
  const gmat = groundMat(1.5, seed * 0.41, 7); gmat.uniforms.uFill.value = 0.55;
  const ground = ro(new THREE.Mesh(new THREE.CircleGeometry(1.6, 40).rotateX(-Math.PI / 2), gmat), 'ground'); ground.position.y = 0.005; root.add(ground); ground.layers.set(31);   /* 不畫地面裂紋（招式不影響地表） */
  const pmat = rockMat({ seed, crack: 0.8, ncrack: 4, heat: 0.6, moss: 0.45, soil: 1, soilY: 0.4, ns: 0.85, mobile: mob, clipY: 0, wnoise: true });
  // 一叢柱子：中間最高（約 3），周圍矮一點、往外斜；兩種形狀 × 不同縮放
  // V0.1.27 PX1：柱子高度 ×0.72（最高 2.15；以前 3.0 在亮背景蓋住六成畫面）
  const C = (mob ? [[0, 0, 3.0, 0.3], [0.42, 0.1, 2.2, 0.26], [-0.36, 0.25, 2.5, 0.27], [0.05, -0.42, 1.9, 0.25], [-0.3, -0.3, 1.5, 0.22]]
    : [[0, 0, 3.0, 0.3], [0.42, 0.1, 2.3, 0.26], [-0.38, 0.24, 2.6, 0.27], [0.06, -0.43, 2.0, 0.25], [-0.33, -0.3, 1.6, 0.22], [0.3, 0.45, 1.7, 0.23], [0.5, -0.35, 1.2, 0.2], [-0.55, -0.05, 1.1, 0.2]]).map(([x, z, h, r]) => [x, z, h * 0.72, r]);
  const gA = prismGeo({ sides: 6, r: 1, h: 1, seed: seed + 1, jit: 0.25, tip: 0.12, tilt: 0.1, hs: 4, taper: 0.06 });
  const gB = prismGeo({ sides: 5, r: 1, h: 1, seed: seed + 2, jit: 0.3, tip: 0.18, tilt: 0.12, hs: 4, taper: 0.1 });
  const nA = Math.ceil(C.length / 2);
  const colA = ro(new THREE.InstancedMesh(gA, pmat, nA), 'rock'), colB = ro(new THREE.InstancedMesh(gB, pmat, C.length - nA), 'rock');
  colA.frustumCulled = colB.frustumCulled = false; root.add(colA, colB);
  const CP = C.map(([x, z, h, r], i) => ({ x, z, h, r, delay: i === 0 ? 0 : 0.03 + R() * 0.12, lean: Math.hypot(x, z) > 0 ? new V3(z, 0, -x).normalize() : new V3(1, 0, 0), la: 0.04 + Math.hypot(x, z) * 0.3, yaw: R() * TAU, sink: 0.05 + R() * 0.1 }));
  const burst = makeShardBurst(root, R, { n: mob ? 10 : 18, detail: 0, mobile: mob, seed: seed + 2, sizeMin: 0.07, sizeMax: 0.2, speed: [3, 5], up: 0.9, plane: 'xz', grav: 9, drag: 1.5, clipY: -0.05 });
  const grit = makeGrit(root, R, { n: mob ? 14 : 30, mobile: mob, plane: 'xz', speed: [3, 6], up: 0.8, grav: 9, clipY: -0.02, col: [0.42, 0.37, 0.3] });
  const ring = dustMat({ seed: seed + 5, nf: 3, edge: 0.25 });
  const torus = ro(new THREE.Mesh(new THREE.TorusGeometry(1, 0.2, 6, mob ? 24 : 32).rotateX(Math.PI / 2), ring), 'dust'); torus.frustumCulled = false; root.add(torus);
  const puffs = makePuffs(root, R, { n: mob ? 2 : 3, mobile: mob, seed: seed + 9, r0: 0.2, r1: 0.5, dist: 0.9, up: 0, plane: 'xz', opa: 0.4 });
  const nj = mob ? 4 : 8, jd = [], jo = []; for (let i = 0; i < nj; i++) { const a = i / nj * TAU + R() * 0.6; jo.push(new V3(Math.cos(a) * 0.55, 0.02, Math.sin(a) * 0.55)); jd.push(new V3(Math.cos(a) * 0.6, 1, Math.sin(a) * 0.6).normalize()); }
  const jets = makeJets(root, R, { dirs: jd, origin: jo, len: 1.4, r0: 0.08, r1: 0.4, seed: seed + 3, opa: 0.55, mobile: mob });
  const NF = mob ? 5 : 10;
  const fall = ro(new THREE.InstancedMesh(rockGeo({ detail: 0, seed: seed + 7, cuts: 3, rough: 0.5 }), rockMat({ seed: seed + 7, mobile: mob, clipY: 0 }), NF), 'rock'); fall.frustumCulled = false; root.add(fall);
  const FP = []; for (let i = 0; i < NF; i++) { const c = C[i % C.length]; FP.push({ a: R() * TAU, c, y0: c[2] * (0.4 + R() * 0.5), t0: 0.55 + R() * 1.0, s: 0.04 + R() * 0.05, ax: randDir(R).clone() }); }
  const mats = [pmat, burst.mat, grit.mat, ring, fall.material];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  const base = new V3(0, 0.05, 0), sv = new V3();
  let yMain = -3.4;
  // V0.1.27 PX1：森林／MR（公尺）裡最高的柱子不超過 2.3 公尺（約怪物身高 1.5 倍），不會蓋滿畫面
  let vrCam = null; const nh = colA.onBeforeRender; colA.onBeforeRender = (r, sc, cam) => { vrCam = !!((r.xr && r.xr.isPresenting) || (cam.isPerspectiveCamera && cam.fov >= 55)); nh(r, sc, cam); };
  const _ws = new V3();
  return {
    obj,
    update(t) {
      setTime(mats, t);
      if (vrCam ?? LAST_VR) { root.scale.setScalar(S); obj.updateWorldMatrix(true, false); obj.getWorldScale(_ws); const hw = C[0][2] * S * _ws.y; root.scale.setScalar(hw > 2.3 ? S * 2.3 / hw : S); }
      gmat.uniforms.uR.value = 1.6 * smooth(0, 0.3, t);
      gmat.uniforms.uGlow.value = 0.25 + 0.9 * Math.exp(-Math.max(0, t - 0.2) * 2.5);
      gmat.uniforms.uOpacity.value = 1 - smooth(1.7, 2.0, t);
      const shake = t < 0.6 ? Math.exp(-t * 5) * 0.03 : 0;
      CP.forEach((p, i) => {
        const im = i < nA ? colA : colB, k = i < nA ? i : i - nA, t0 = 0.12 + p.delay;
        let y; if (t < t0) y = -p.h - 0.4; else if (t < t0 + 0.32) y = (-p.h - 0.4) * (1 - easeOutBack(smooth(t0, t0 + 0.32, t) ** 0.8)); else y = 0;
        y -= p.sink; y -= (p.h + 0.6) * Math.pow(smooth(1.6 + p.delay * 0.5, 2.0, t), 1.6);
        if (i === 0) yMain = y;
        _q.setFromAxisAngle(p.lean, p.la); _q2.setFromAxisAngle(_v.set(0, 1, 0), p.yaw); _q.multiply(_q2);
        _v.set(p.x + Math.sin(t * 71 + i) * shake, y, p.z + Math.cos(t * 63 + i) * shake);
        sv.set(p.r * 1.25, p.h, p.r * 1.25); setInstS(im, k, _v, _q, sv);
      });
      colA.instanceMatrix.needsUpdate = true; colB.instanceMatrix.needsUpdate = true;
      pmat.uniforms.uHeat.value = 0.4 + 0.6 * Math.exp(-Math.max(0, t - 0.3) * 1.5) + 0.12 * Math.sin(t * 4);
      burst.set(t - 0.14, 1.1, base); grit.set(t - 0.12, 0.9, base);
      const tr = smooth(0.12, 1.2, t), TR = 0.45 + 1.3 * (1 - Math.pow(1 - tr, 2));
      torus.scale.set(TR, 1 + tr, TR); torus.position.y = 0.12 + 0.1 * tr;
      ring.uniforms.uOpacity.value = smooth(0.12, 0.25, t) * (1 - smooth(0.6, 1.3, t)) * 0.6; ring.uniforms.uEdge.value = 0.25 + 0.3 * tr;
      puffs.set(t - 0.15, 1.5, base, 1, t); jets.set(t - 0.14, 1.4, t);
      for (let i = 0; i < NF; i++) {
        const p = FP[i], u = t - p.t0; if (u < 0 || yMain < -0.3) { hideInst(fall, i); continue; }
        const r = p.c[3] * 1.05 + 0.2 * u;
        _v.set(p.c[0] + Math.cos(p.a) * r, p.y0 - 4.9 * u * u, p.c[1] + Math.sin(p.a) * r);
        _q.setFromAxisAngle(p.ax, u * 8); setInst(fall, i, _v, _q, _v.y < 0 ? 0 : p.s);
      }
      fall.instanceMatrix.needsUpdate = true;
      return t < LIFE;
    },
    dispose() { disposeAll(obj); obj.removeFromParent(); },
  };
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
  const rmat = rockMat({ seed, moss: 0.4, crack: 0.5, heat: 0.4, mobile: mob });
  const rocks = ro(new THREE.InstancedMesh(rockGeo({ detail: 1, seed, cuts: 7, cutMin: 0.55, rough: 0.4 }), rmat, NR), 'rock'); rocks.frustumCulled = false; root.add(rocks);
  const gm = rockMat({ plain: true, mobile: mob });
  const grit = ro(new THREE.InstancedMesh(gritGeo([0.46, 0.42, 0.36]), gm, NG), 'rock'); grit.frustumCulled = false; root.add(grit);
  const P = []; for (let i = 0; i < NR + NG; i++) { const big = i < NR; P.push({ big, k: i % 3, r0: big ? 1.3 + R() * 0.5 : 0.8 + R() * 1.1, per: big ? 1.0 + R() * 0.3 : 0.6 + R() * 0.5, ph: R(), s: big ? 0.08 + R() * 0.08 : 0.016 + R() * 0.026, ax: randDir(R).clone(), ja: (R() - 0.5) * (big ? 0.5 : 0.9), zj: (R() - 0.5) * 0.12 }); }
  // 中心岩球：一顆核心＋一圈被吸過來黏上去的岩塊
  const core = ro(new THREE.Mesh(rockGeo({ detail: mob ? 1 : 2, seed: seed + 4, cuts: 9, cutMin: 0.62, rough: 0.3 }), rockMat({ seed: seed + 4, crack: 1, heat: 0.3, moss: 0.15, mobile: mob })), 'rock'); root.add(core);
  const NB = mob ? 8 : 14;
  const bmat = rockMat({ seed: seed + 6, crack: 0, heat: 0.3, moss: 0.25, mobile: mob });
  const chunks = ro(new THREE.InstancedMesh(rockGeo({ detail: 0, seed: seed + 6, cuts: 5, cutMin: 0.5, rough: 0.4 }), bmat, NB), 'rock'); chunks.frustumCulled = false; root.add(chunks);
  const BP = []; for (let i = 0; i < NB; i++) { const d = randDir(R).clone(); BP.push({ d, s: 0.5 + R() * 0.3, ax: randDir(R).clone(), an: R() * 6, at: (i + 0.5) / NB }); }
  const SPIRAL_FS = /* glsl */`
  uniform float uTime,uOpacity,uHeat; varying vec3 vOP,vWP,vWN; varying float vIS;
  ${NOISE}
  ${NEAR_GLSL}
  void main(){
    float r=length(vOP.xy); float a=atan(vOP.y,vOP.x);
    float arm=sin(a*3.+log(r+.05)*7.+uTime*7.);
    vec2 sw=vec2(cos(a),sin(a))*r;
    float nz=vn(vec3(sw*3.,uTime*.8))*.55+vn(vec3(sw*9.+3.,uTime))*.45;
    float fine=vn(vec3(r*40.,a*2.,uTime*.5));     // 一圈一圈的細沙紋
    float d=smoothstep(-.2,1.,arm)*(.3+nz*.9)*(.88+.24*fine);
    float al=step(.55,d)*step(r,1.6)*step(.15,r)*uOpacity*.85*nearK(vWP); if(al<.01) discard;   // V0.1.27 PX1：硬邊螺旋臂、2 階土色＋中心琥珀
    vec3 c=mix(vec3(.29,.247,.2),vec3(.61,.54,.45),step(.55,nz*.8+fine*.4));
    c=mix(c,vec3(.902,.69,.29),step(r,.55)*step(.35,uHeat)*.8);
    gl_FragColor=vec4(c*al,al);
  }`;
  const fun = new THREE.CylinderGeometry(RMAX, 0.12, ZF - ZB, mob ? 24 : 32, 4, true).rotateX(Math.PI / 2).translate(0, 0, (ZF + ZB) / 2);
  const smatS = new THREE.ShaderMaterial({ uniforms: { uTime: { value: 0 }, uOpacity: { value: 0 }, uHeat: { value: 0 }, ...nearU() }, vertexShader: DUST_VS, fragmentShader: SPIRAL_FS, depthTest: true, depthWrite: false, side: THREE.DoubleSide, ...PREMUL });
  const funnel = ro(new THREE.Mesh(fun, smatS), 'dust'); funnel.frustumCulled = false; root.add(funnel);
  const glow = ro(glowMesh([1, 0.5, 0.15], 1), 'glow'); glow.position.z = ZB + 0.1; root.add(glow);
  const burstO = new V3(0, 0, ZB + 0.1);
  const burst = makeShardBurst(root, R, { n: mob ? 10 : 16, detail: 0, mobile: mob, seed: seed + 8, sizeMin: 0.08, sizeMax: 0.2, speed: [3, 5.5], up: 0, grav: 3, heat: 1.2 });
  burst.mat.uniforms.uCrack.value = 1;
  const bgrit = makeGrit(root, R, { n: mob ? 12 : 24, mobile: mob, speed: [4, 7], up: 0, grav: 3, col: [0.46, 0.42, 0.36] });
  const puffs = makePuffs(root, R, { n: mob ? 2 : 3, mobile: mob, seed: seed + 3, r0: 0.25, r1: 0.65, dist: 0.7, up: 0, opa: 0.4 });
  const mats = [rmat, gm, core.material, bmat, smatS, burst.mat, bgrit.mat];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  return {
    obj,
    update(t) {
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
      smatS.uniforms.uOpacity.value = smooth(0, 0.35, t) * (1 - smooth(TC - 0.25, TC + 0.05, t)) * 0.75;
      smatS.uniforms.uHeat.value = charge * charge;
      const tb = t - TC;
      glow.material.uniforms.uOpacity.value = t < TC ? 0 : tb < 0.08 ? 0.5 : 0;   // V0.1.27 PX1：只在塌縮爆開時閃 0.08 秒
      glow.material.uniforms.uSize.value = 0.6 + Math.max(0, tb) * 4;
      burst.set(tb, LIFE - TC, burstO); bgrit.set(tb, LIFE - TC, burstO); puffs.set(tb, LIFE - TC, burstO, 1, t);
      burst.mat.uniforms.uHeat.value = 1.4 * Math.exp(-Math.max(0, tb) * 4);
      return t < LIFE;
    },
    dispose() { disposeAll(obj); obj.removeFromParent(); },
  };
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
  const rock = ro(new THREE.Mesh(rockGeo({ detail: mob ? 2 : 3, seed, size: [1.08, 1, 1.02], cuts: 13, cutMin: 0.62, cutVar: 0.16, rough: 0.3, base: [0.22, 0.21, 0.2] }), rmat), 'rock'); rock.scale.setScalar(1.1); body.add(rock);
  const fmat = trailMat({ len: 1.3, speed: 14, seed, fire: true, streak: 2.6 });
  const fire = ro(new THREE.Mesh(coneGeo(1.3, 0.5, 0.16, mob ? 10 : 14, mob ? 5 : 8), fmat), 'trail'); fire.frustumCulled = false; fire.position.z = 0.15; aim.add(fire);
  const smat = trailMat({ len: 5, speed: 4, seed: seed + 1, a: [0.46, 0.44, 0.42], b: [0.12, 0.115, 0.11], streak: 1.2, puff: 1, pf: 0.35 });
  const smoke = ro(new THREE.Mesh(coneGeo(5, 0.5, 1.4, mob ? 10 : 14, mob ? 6 : 10), smat), 'trail'); smoke.frustumCulled = false; smoke.position.z = -0.2; aim.add(smoke);
  const halo = ro(glowMesh([1, 0.42, 0.1], 2.0), 'glow'); body.add(halo);
  const ND = mob ? 12 : 26;
  const dmat = rockMat({ seed: seed + 2, hot: 1, heat: 1, mobile: mob });
  const deb = ro(new THREE.InstancedMesh(rockGeo({ detail: 0, seed: seed + 2, cuts: 4, rough: 0.5 }), dmat, ND), 'rock'); deb.frustumCulled = false; root.add(deb);
  const DP = []; for (let i = 0; i < ND; i++) DP.push({ te: (i + R() * 0.5) / ND * DUR * 0.95, v: randDir(R).clone().multiplyScalar(0.6 + R() * 1.2), s: i % 3 === 0 ? 0.06 + R() * 0.07 : 0.02 + R() * 0.03, ax: randDir(R).clone() });
  const dir = to.clone().sub(from).normalize(), path = (u, out) => out.copy(from).lerp(to, u * u * 0.35 + u * 0.65);
  // V0.1.27 PX1：軌跡改成「從目標上方／側上方落下」（以前從手邊斜飛過去，森林裡會穿過鏡頭前）；距離不變 → 落地時間和落點跟主程式的判定一樣
  const fromIn = from.clone(); let aimed = false, rW = 0;
  const reaim = () => {
    root.updateWorldMatrix(true, false); const upL = worldDirToLocal(root, _v.set(0, 1, 0), new V3());
    const d = fromIn.clone().sub(to), L = d.length(); if (L < 1e-4) return;
    const h = d.clone().addScaledVector(upL, -d.dot(upL)); const hl = h.length();
    const dd = (hl > 1e-4 ? h.multiplyScalar(0.3 / hl) : h.set(0, 0, 0)).addScaledVector(upL, 1).normalize();
    from.copy(to).addScaledVector(dd, L); dir.copy(to).sub(from).normalize();
    root.getWorldScale(_s); rW = 0.6 * _s.x;   // 岩心的世界半徑（約）
  };
  const mats = [rmat, fmat, smat, dmat];
  applyNear(obj, nearOpt(opts, [0.8, 2]));
  let hit = false; const impactPos = new V3();
  const wdir = new V3();
  const api = {
    obj, impactPos, impacted: false,
    update(t) {
      setTime(mats, t);
      if (!aimed) { aimed = true; reaim();
        // 近鏡頭縮小的距離依岩塊大小加大：大岩塊在 1.5 m＋半徑內就整顆縮小隱藏
        for (const m of [rmat, dmat, fmat, smat]) { const nv = m.uniforms.uNear.value; if (nv.y > 0) { nv.set(1.5 + rW, 2.2 + rW * 1.5); m.userData.nb = nv.clone(); } } }
      const u = Math.min(1, t / DUR);
      path(u, body.position);
      root.updateWorldMatrix(true, false); wdir.copy(dir).transformDirection(root.matrixWorld);
      aim.quaternion.setFromUnitVectors(_Z, dir);
      rock.rotation.set(t * 2.2, t * 1.4, t * 0.9);
      rmat.uniforms.uHotDir.value.copy(wdir); dmat.uniforms.uHotDir.value.copy(wdir).negate();
      rmat.uniforms.uHeat.value = 0.95 + 0.15 * Math.sin(t * 13);
      const fade = smooth(0, 0.08, t);
      fmat.uniforms.uOpacity.value = fade * 0.9; smat.uniforms.uOpacity.value = fade * 0.95;
      halo.material.uniforms.uOpacity.value = 0; halo.visible = false;   // V0.1.27 PX1：拿掉隕石外圍柔光暈（X1）
      for (let i = 0; i < ND; i++) {
        const p = DP[i], a = t - p.te; if (a < 0) { hideInst(deb, i); continue; }
        path(p.te / DUR, _v); _v.addScaledVector(dir, -0.4 * a).addScaledVector(p.v, a); _v.y -= 3 * a * a;
        _q.setFromAxisAngle(p.ax, a * 12); setInst(deb, i, _v, _q, p.s * (1 - smooth(0.25, 0.8, a)));
      }
      deb.instanceMatrix.needsUpdate = true;
      if (u >= 1 && !hit) { hit = true; api.impacted = true; impactPos.copy(to); root.localToWorld(impactPos); opts.onImpact && opts.onImpact(impactPos.clone()); }
      return u < 1;
    },
    dispose() { disposeAll(obj); obj.removeFromParent(); },
  };
  return api;
}

// 給測試頁／遊戲查效能用：數三角形
export function countTris(obj) {
  let n = 0; obj.traverse(o => { if (!o.geometry) return; const g = o.geometry, c = g.index ? g.index.count / 3 : g.attributes.position.count / 3; n += c * (o.isInstancedMesh ? o.count : 1); }); return Math.round(n);
}
