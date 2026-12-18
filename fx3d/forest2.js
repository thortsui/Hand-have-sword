// fx3d/forest2.js — VR 森林（V0.1.27 低多邊形魂系）：餘燼黃昏裡的切面雲杉、碎石、殘牆、墓碑、斷劍；全部用程式產生的平面著色幾何＋頂點色
// V0.1.27 改（舊版照片貼圖做法見 old/V0.1.26/fx3d/forest2.js；assets/forest/ 的照片貼圖檔保留給舊版用，新版不載入）
// 用法：const F = buildForest(scene, { mobile, renderer, seed, shadows, detail })
//   V0.3.10 detail＝畫質等級的面數（0 低、1 中、2 高、3 極高；沒給＝手機 1、電腦 2，跟以前一樣）：只管樹／石頭／草的數量、樹的層數與邊數、地面格子大小；
//     材質、燈光、陰影、粒子照舊看 mobile。中＝原本手機版的數字、高＝原本電腦版的數字（低、極高是新加的）
//   → { root, fog, background, lights, renderer: 建議的 renderer 設定, layout, ready（Promise，新版沒有要載的貼圖，直接回傳 0）, update(dt, t), dispose(), setShadows(on), sun, sunDir }
//   root 已經加進 scene；fog / background 只回傳建議值，要不要套由主程式決定（buildForest 不改 scene.fog / scene.background / renderer）。
// 佈局跟舊版一樣：玩家在原點面向 -z；路沿著 z 軸（x≈0、半寬約 2.2～3.5 公尺）；營火 (6, -7)；小木屋 (13.5, -14) 轉 -0.82；
//   路燈在 x=±3.9、z=142-14i（左右交錯）；樹離路中心 3.4 公尺以上；連機牆 z=+3、寬 44 公尺那一帶不放樹和石頭。
//   地面：路、營地、木屋、玩家附近、前方怪物走的地方幾乎是 y=0（起伏 ≤ 5 公分）；離開 20 公尺以上才有明顯的切面起伏（layout.groundY 可以查）。
// 四個方向的地標（A 標準 §7-2）：前＝路＋路燈＋遠處的斷塔；右＝營火＋小木屋；後＝插在地上的巨大斷劍＋火盆＋墓碑；左＝倒塌的石牆和石拱＋火盆＋墓碑
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
// 2026-12-14 場景寫實修正：背景淡化數字、一片一片的草葉、霧先去彩度（跟 town.js 共用同一份；帶同樣的 ?v= → 同一個模組）
const SS = await import('./scenesoft.js' + new URL(import.meta.url).search);
// 2026-12-14 動漫風格 C（畫質低／中，fx3d/animec.js；規則同 assets/models/src_lod/anime_c_rules.json）：toon 兩階、不要每面雜訊、地面色塊硬邊、樹皮直條、
//   樹／石頭／木頭腳下的硬邊陰影面片、漸層天空。高／極高（detail ≥ 2）完全不經過（ANI＝false）
const AC = await import('./animec.js' + new URL(import.meta.url).search);
// V0.3.13 刪看不到的面（docs/experiments/CULL_HIDDEN_V0313.md「程式產生的場景」）：埋進土裡的面、被別的石塊／木板包住的面建好就拿掉（四個畫質都做）。
//   森林自由走（VR.lim 85）、還能開「真實 3D 光影」→ 只用兩條跟影子無關的規則（埋在地面下、在另一個實心方塊裡面），不刪背對鏡頭的面（夕陽的陰影貼圖畫的是背面）
const CF = await import('./cullfaces.js' + new URL(import.meta.url).search);
const REACH = [[-86.5, 0.9, -86.5], [86.5, 2.2, 86.5]];   // 鏡頭到得了的範圍：自由模式 VR.lim 85（index.html）＋VR 頭部 ±1.5 m，鏡頭高固定 1.58（蹲／踮 0.9～2.2）
let ANI = false;   // buildForest 開頭設定；facet() 等幾何函式照它決定要不要每面雜訊（亂數照樣抽，樹和石頭的位置不變）

const TAU = Math.PI * 2, V3 = THREE.Vector3;
const CAMP = { x: 6, z: -7 }, CAB = { x: 13.5, z: -14, ry: -0.82, W: 5, D: 4 };
const LAMPS = Array.from({ length: 22 }, (_, i) => { const s = i % 2 ? 1 : -1; return { x: s * 3.9, z: 150 - 8 - i * 14, side: s }; });
function pathW(z) { return 2.7 + Math.sin(z * 0.31) * 0.5 + Math.sin(z * 0.83 + 1) * 0.3; }   // 路的半寬（跟舊版一樣）

// ---------- 小工具 ----------
function rng(a) { a = (a >>> 0) || 1; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const clamp = (x, a, b) => x < a ? a : x > b ? b : x, lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const hash3 = (x, y, z) => { const h = Math.sin(x * 127.1 + y * 311.7 + z * 74.7) * 43758.5453; return h - Math.floor(h); };
// 值雜訊：n(x, y, px, py) 在 x 方向每 px、y 方向每 py 重複一次；fbm 是幾層疊起來
function Noise(seed) {
  const r = rng(seed), perm = new Uint16Array(512), val = new Float32Array(256);
  for (let i = 0; i < 256; i++) { perm[i] = i; val[i] = r(); }
  for (let i = 255; i > 0; i--) { const j = (r() * (i + 1)) | 0, t = perm[i]; perm[i] = perm[j]; perm[j] = t; }
  for (let i = 0; i < 256; i++) perm[i + 256] = perm[i];
  const h = (x, y) => val[perm[perm[x & 255] + (y & 255)]];
  const n = (x, y, px = 256, py = 256) => { let xi = Math.floor(x), yi = Math.floor(y); const xf = x - xi, yf = y - yi; xi = ((xi % px) + px) % px; yi = ((yi % py) + py) % py; const x1 = (xi + 1) % px, y1 = (yi + 1) % py;
    const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf), a = h(xi, yi), b = h(x1, yi), c = h(xi, y1), d = h(x1, y1); return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v; };
  const fbm = (x, y, px = 256, py = 256, oct = 5, g = 0.5) => { let s = 0, a = 1, t = 0, f = 1; for (let o = 0; o < oct; o++) { s += a * n(x * f, y * f, px * f, py * f); t += a; a *= g; f *= 2; } return s / t; };
  return { n, fbm };
}
// 地面高度（固定的雜訊，跟 seed 無關 → layout.groundY 可以直接查）：路、營地、木屋、連機牆、玩家附近壓平；前方怪物走的扇形只有幾公分
const HN = Noise(4242);
function groundY(x, z) {
  const d = Math.hypot(x, z), off = sstep(pathW(z) + 0.8, pathW(z) + 5, Math.abs(x));
  let amp = 0.05 + 0.3 * sstep(22, 60, d) + 3.2 * sstep(86, 150, d);
  amp *= sstep(5.2, 8.5, Math.hypot(x - CAMP.x, z - CAMP.z)) * sstep(5, 8.5, Math.hypot(x - CAB.x, z - CAB.z)) * (Math.abs(x) < 24 ? sstep(1.5, 3.5, Math.abs(z - 3)) : 1);
  return (HN.fbm(x * 0.055 + 7, z * 0.055 + 3, 256, 256, 3) - 0.5) * 2.4 * amp * off;
}
export const FOREST2_LAYOUT = { CAMP, CAB, LAMPS, WALL: { z: 3, w: 44 }, pathHalfWidth: z => pathW(z), groundY };

// ---------- 顏色（A 標準 §1.1 場景色盤，sRGB 寫，轉成線性用）----------
const C3 = hex => { const c = new THREE.Color(hex); return [c.r, c.g, c.b]; };
const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k], mix3 = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
const PAL = {
  needleD: C3(0x1d2a28), needle: C3(0x283a36), needleL: C3(0x36483f), olive: C3(0x343c30),   // 樹冠：墨綠灰（S ≤ 35%）
  bark: C3(0x33291f), barkL: C3(0x4a3e33), dead: C3(0x3e3833), deadL: C3(0x5e564c),            // 樹幹、枯樹
  dirt: C3(0x2c2a27), dirtL: C3(0x3d3933), grass: C3(0x383c31), grassL: C3(0x4a4b3c),           // 地面：泥土＋橄欖灰
  path: C3(0x4a423a), pathD: C3(0x38322d), ash: C3(0x221d1a),                                    // 路、營地灰燼
  rock: C3(0x4a4a4c), rockL: C3(0x6a6862), moss: C3(0x41432f),                                   // 冷灰石頭、青苔
  wood: C3(0x4e4034), woodL: C3(0x5c4c3c), woodD: C3(0x2e241c), roof: C3(0x332e2a),              // 木頭
  stone: C3(0x55534e), stoneD: C3(0x3c3a37), iron: C3(0x2a2826), rust: C3(0x4c3326), blade: C3(0x8a8a94), bladeF: C3(0x3e3c46),
  warm: C3(0x8a5a36),   // 光池烤進地面的暖色
};

// ---------- 幾何工具：全部「每個三角形自己的頂點」＋平面法線＋每面頂點色 ----------
const prep = g => { if (g.index) g = g.toNonIndexed(); for (const n of ['uv', 'uv1', 'uv2']) if (g.attributes[n]) g.deleteAttribute(n); return g; };
// 方塊／圓柱的角隨機推一點點（同一個角的幾個頂點一起動 → 不會裂開）→ 邊不是完美直線（A §10-13）
function jit(g, a) { g = prep(g); const P = g.attributes.position; for (let i = 0; i < P.count; i++) { const x = P.getX(i), y = P.getY(i), z = P.getZ(i); P.setXYZ(i, x + (hash3(x, y, z) - 0.5) * 2 * a, y + (hash3(y + 3, z, x) - 0.5) * 1.2 * a, z + (hash3(z - 7, x, y) - 0.5) * 2 * a); } return g; }
// 每面上色：fn(重心 x,y,z, 法線 x,y,z) → 線性 rgb；每面明度隨機 ±jt（A §4-M3-1）；vfn(x,y,z)＝每個頂點再乘的倍數（凸邊磨亮、凹處髒污）
// 動漫：地面顏色量化成色階（sRGB 亮度每 1/12 一階（1/7 太粗：暗的路面整片同一階）、色相不變）→ 原本的雜訊漸層變成硬邊色塊（「不要整片素色，但不要細微光影」）
function acBand(c) { const s = c.map(v => Math.pow(Math.max(v, 0), 1 / 2.2)), L = 0.2126 * s[0] + 0.7152 * s[1] + 0.0722 * s[2]; if (L <= 1e-4) return c; const k = Math.max(1, Math.round(L * 12)) / 12 / L; return s.map(v => Math.pow(v * k, 2.2)); }
function facet(g, fn, R, jt = 0.12, vfn) {
  g = prep(g); const P = g.attributes.position, n = P.count, Nn = new Float32Array(n * 3), C = new Float32Array(n * 3), a = new V3(), b = new V3(), c = new V3(), e1 = new V3(), e2 = new V3(), nn = new V3();
  for (let f = 0; f + 2 < n; f += 3) { a.fromBufferAttribute(P, f); b.fromBufferAttribute(P, f + 1); c.fromBufferAttribute(P, f + 2); nn.crossVectors(e1.subVectors(b, a), e2.subVectors(c, a)).normalize();
    const col = fn((a.x + b.x + c.x) / 3, (a.y + b.y + c.y) / 3, (a.z + b.z + c.z) / 3, nn.x, nn.y, nn.z), rj = R(), k = ANI ? 1 : 1 + (rj * 2 - 1) * jt;   // 動漫：不要每面雜訊
    for (let v = 0; v < 3; v++) { const i = f + v, w = vfn && !ANI ? vfn(P.getX(i), P.getY(i), P.getZ(i)) : 1; Nn[i * 3] = nn.x; Nn[i * 3 + 1] = nn.y; Nn[i * 3 + 2] = nn.z; C[i * 3] = col[0] * k * w; C[i * 3 + 1] = col[1] * k * w; C[i * 3 + 2] = col[2] * k * w; } }
  g.setAttribute('normal', new THREE.BufferAttribute(Nn, 3)); g.setAttribute('color', new THREE.BufferAttribute(C, 3)); return g;
}
// 合併（位置、法線、顏色）→ 一個模型一次畫完
function merge(list) {
  list = list.map(prep); let nv = 0; for (const g of list) nv += g.attributes.position.count;
  const P = new Float32Array(nv * 3), Nn = new Float32Array(nv * 3), C = new Float32Array(nv * 3).fill(1); let o = 0;
  for (const g of list) { const A = g.attributes; P.set(A.position.array, o * 3); if (A.normal) Nn.set(A.normal.array, o * 3); if (A.color) C.set(A.color.array, o * 3); o += A.position.count; g.dispose(); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(Nn, 3)); g.setAttribute('color', new THREE.BufferAttribute(C, 3)); return g;
}
// 一個三角形一個三角形自己組（hint＝大概朝外的方向，用來決定繞的方向 → 背面剔除正確）
class FB { constructor(R, jt) { this.p = []; this.n = []; this.c = []; this.R = R; this.jt = jt; }
  tri(a, b, c, col, hint) { const e1 = new V3().subVectors(b, a), e2 = new V3().subVectors(c, a), n = new V3().crossVectors(e1, e2); if (hint && n.dot(hint) < 0) { const t = b; b = c; c = t; n.negate(); } n.normalize();
    const k = 1 + (this.R() * 2 - 1) * this.jt; for (const p of [a, b, c]) { this.p.push(p.x, p.y, p.z); this.n.push(n.x, n.y, n.z); this.c.push(col[0] * k, col[1] * k, col[2] * k); } }
  geo() { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(this.p, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(this.n, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(this.c, 3)); return g; } }
// 從 p0 到 p1 的圓錐台（樹枝、柱子）
function limb(p0, p1, r0, r1, sides) { const d = new V3().subVectors(p1, p0), L = d.length(), g = new THREE.CylinderGeometry(r1, r0, L, sides, 1, true); g.translate(0, L / 2, 0);
  g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new V3(0, 1, 0), d.normalize())); g.translate(p0.x, p0.y, p0.z); return g; }
// 常用的上色：上面（朝上的面）亮一點、底部髒一點、偏暖褐（A §4-M3-2、3）
const shadeUp = (col, y0 = 0.35) => (x, y, z, nx, ny) => mul(col, (ny > 0.6 ? 1.18 : ny < -0.6 ? 0.55 : 1) * (y < y0 ? 0.72 : 1));
// 零件工具：方塊／圓柱，先抖動、旋轉、平移（可以再套一個矩陣），再上色，收進 list
function Kit(R, list) {
  const place = (g, o) => { if (o.rx) g.rotateX(o.rx); if (o.rz) g.rotateZ(o.rz); if (o.ry) g.rotateY(o.ry); g.translate(o.x || 0, o.y || 0, o.z || 0); if (o.m) g.applyMatrix4(o.m); return g; };
  // V0.3.13：每個方塊記下「實心範圍」（place 的矩陣＋半邊長，抖動 a 的往內縮 a）→ solids() 給 cullfaces.js 判斷別的面是不是被包在裡面
  const boxes = [], placeM = o => { const M = new THREE.Matrix4().makeRotationX(o.rx || 0).premultiply(new THREE.Matrix4().makeRotationZ(o.rz || 0)).premultiply(new THREE.Matrix4().makeRotationY(o.ry || 0)).premultiply(new THREE.Matrix4().makeTranslation(o.x || 0, o.y || 0, o.z || 0)); if (o.m) M.premultiply(o.m); return M; };
  const bx = (w, h, d, col, o = {}) => { const a = o.j ?? Math.min(w, h, d) * 0.12, g = place(jit(new THREE.BoxGeometry(w, h, d), a), o); boxes.push({ i: list.length, M: placeM(o), h: [w / 2 - a, h / 2 - 0.6 * a, d / 2 - a] }); list.push(facet(g, o.fn || shadeUp(col, o.y0 ?? 0.3), R, o.jt ?? 0.12)); return g; };
  const cy = (rt, rb, h, n, col, o = {}) => { const g = place(jit(new THREE.CylinderGeometry(rt, rb, h, n, 1, !!o.open), o.j ?? Math.min(rt, rb, h) * 0.1), o); list.push(facet(g, o.fn || shadeUp(col, o.y0 ?? 0.3), R, o.jt ?? 0.12)); return g; };
  // merge(list) 之前呼叫：每個方塊在合併後幾何裡的三角形範圍 → 合併成網格 mesh 之後用 bind(mesh) 換成世界座標
  const solids = () => { const off = []; let t = 0; for (const g of list) { off.push(t); t += (g.index ? g.index.count : g.attributes.position.count) / 3; } off.push(t);
    const S = boxes.filter(b => b.h.every(v => v > 0)).map(b => ({ M: b.M, h: b.h, t0: off[b.i], t1: off[b.i + 1] }));
    S.bind = mesh => { mesh.updateMatrixWorld(true); for (const x of S) { x.g = mesh.geometry; x.o = null; x.inv = new THREE.Matrix4().multiplyMatrices(mesh.matrixWorld, x.M).invert(); } return S; }; return S; };
  return { bx, cy, list, solids };
}

// ---------- 樹 ----------
// 雲杉：一層層「大切面錐體」疊起來（參考圖那種），每層＝錐尖→中圈→下緣（下緣有缺口、往下垂）＋底面；每層色差；下面的層比較暗（遮蔽）
function spruceGeo(R, H, tiers, n, kind = 0) {
  const b = new FB(R, 0.1), parts = [];
  // 2026-12-14：樹幹一路穿到最上層樹冠裡（看不到），每一層樹冠都插在樹幹上（原本 0.4H 以上的層只靠上下層互碰，有的差 1 cm）
  const tr = new THREE.CylinderGeometry(0.03, 0.2, H * (kind === 2 ? 0.95 : 0.82), 5, 1, true).translate(0, H * (kind === 2 ? 0.475 : 0.41), 0);
  parts.push(facet(tr, (x, y, z) => { const rb = R() * 0.6;   // 動漫：樹皮直條（依角度每隔一面深淺交替，不用亂數）
    return mul(mix3(PAL.bark, PAL.barkL, ANI ? (((Math.floor((Math.atan2(z, x) + Math.PI) / TAU * 5)) % 2) ? 0.65 : 0.05) : rb), ANI ? 1 : 0.7 + 0.35 * sstep(0, 1.4, y)); }, R, 0.1));
  const tones = [PAL.needleD, PAL.needle, PAL.olive, PAL.needleL];
  for (let i = 0; i < tiers; i++) { const t = tiers > 1 ? i / (tiers - 1) : 0;
    if (kind === 2 && i === tiers - 1) break;   // 斷頂的樹：最上面一層沒有（樹幹露出來）
    const y0 = H * (0.17 + 0.58 * Math.pow(t, 0.92)), y1 = i === tiers - 1 ? H : y0 + H * (0.34 - 0.1 * t), Rb = H * (kind === 1 ? 0.22 : 0.31) * (1 - 0.62 * t) * (0.9 + R() * 0.2);
    const a0 = R() * TAU, apex = new V3((R() - 0.5) * 0.12, y1, (R() - 0.5) * 0.12), mid = [], rim = [], ax = new V3(0, (y0 + y1) / 2, 0);
    for (let k = 0; k < n; k++) { const am = a0 + k * TAU / n + (R() - 0.5) * 0.25, ym = y0 + (y1 - y0) * (0.38 + R() * 0.1), rm = Rb * (0.52 + R() * 0.1);
      mid.push(new V3(Math.cos(am) * rm, ym, Math.sin(am) * rm));
      const ar = a0 + (k + 0.5) * TAU / n + (R() - 0.5) * 0.3, notch = R() < 0.2, rr = Rb * (notch ? 0.7 : 0.9 + R() * 0.2), yr = notch ? y0 + (y1 - y0) * 0.08 : y0 - (y1 - y0) * R() * 0.12;
      rim.push(new V3(Math.cos(ar) * rr, yr, Math.sin(ar) * rr)); }
    const tc = mul(tones[(R() * tones.length) | 0], 0.95 + 0.4 * t), under = new V3(0, y0 + (y1 - y0) * 0.22, 0), out = p => new V3(p.x, 0, p.z), down = new V3(0, -1, 0);
    for (let k = 0; k < n; k++) { const k2 = (k + 1) % n, ca = new V3().addVectors(mid[k], mid[k2]).multiplyScalar(0.5);
      b.tri(apex, mid[k], mid[k2], mul(tc, 1.1), out(ca).add(new V3(0, 0.5, 0)));
      b.tri(mid[k], rim[k], mid[k2], tc, out(rim[k]));
      b.tri(mid[k2], rim[k], rim[k2], mul(tc, 0.92), out(new V3().addVectors(rim[k], rim[k2])));
      b.tri(rim[k], under, rim[k2], mul(tc, 0.42), down); } }
  return merge([...parts, b.geo()]);
}
// 枯樹：歪斜的樹幹、幾根往上張開的枯枝（4～5 面的切面枝）
function deadGeo(R, H = 6.5) {
  const parts = [], P = [new V3(0, 0, 0)]; for (let k = 1; k <= 4; k++) P.push(new V3(Math.sin(k * 1.3) * 0.22 * k / 4, H * k / 4, Math.cos(k * 0.9) * 0.15 * k / 4));
  for (let k = 0; k < 4; k++) parts.push(limb(P[k], P[k + 1], 0.32 * (1 - k / 4.4) * (k ? 1 : 1.4), 0.32 * (1 - (k + 1) / 4.4) + (k === 3 ? 0.02 : 0), 5));   // 2026-12-14：上一段的頂半徑＝下一段的底半徑（原本差 2 cm → 兩段開口圓柱互不接觸，上面整截樹幹＋樹枝懸空）
  const axisAt = y => { const f = clamp(y / H * 4, 0, 3.999), i = Math.floor(f); return P[i].clone().lerp(P[i + 1], f - i); };   // 2026-12-14：樹幹中心線（樹枝要從這裡長出來，原本從 (0,y,0) → 離樹幹最多 16.6 cm 懸空）
  for (let k = 0; k < 6; k++) { const y = 2.0 + R() * 4.0, a = k * 1.9 + R(), up = 0.55 + R() * 0.55, L = (1.3 + R() * 1.6) * (1 - (y - 2) / 8), p0 = axisAt(y), dir = new V3(Math.cos(a) * Math.sin(up), Math.cos(up), Math.sin(a) * Math.sin(up)), p1 = p0.clone().addScaledVector(dir, L);
    parts.push(limb(p0, p1, 0.09 * (1.2 - (y - 2) / 6), 0.02, 4)); const pm = p0.clone().addScaledVector(dir, L * 0.6), d2 = dir.clone().applyAxisAngle(new V3(0, 1, 0), (R() - 0.5) * 2).add(new V3(0, 0.4, 0)).normalize();
    parts.push(limb(pm, pm.clone().addScaledVector(d2, L * 0.5), 0.035, 0.008, 3)); }
  return facet(merge(parts), (x, y) => mix3(PAL.dead, PAL.deadL, sstep(0, 4, y) * 0.8), R, 0.14);
}
// ---------- 石頭：二十面體加雜訊、切幾刀出平面、底部壓平；稜角亮、凹處暗、頂上一點青苔 ----------
function rockGeo(N, R, detail) {
  const g = new THREE.IcosahedronGeometry(1, detail), P = g.attributes.position, cuts = []; for (let k = 0; k < 3; k++) { const n = new V3(R() - 0.5, R() * 0.8 - 0.1, R() - 0.5).normalize(); cuts.push([n, 0.6 + R() * 0.2]); }
  const s = R() * 50, v = new V3(), rad = [];
  for (let i = 0; i < P.count; i++) { v.set(P.getX(i), P.getY(i), P.getZ(i)).normalize(); const f = N.fbm(v.x * 1.3 + s, v.y * 1.3 + v.z * 0.7, 256, 256, 3) * 0.7 + N.fbm(v.z * 1.6 + s * 2, v.x * 1.6 - v.y * 0.5, 256, 256, 2) * 0.3; v.multiplyScalar(0.7 + 0.6 * f);
    for (const [n, o] of cuts) { const dd = v.dot(n); if (dd > o) v.addScaledVector(n, o - dd); }
    let y = v.y * 0.7; if (y < -0.1) y = -0.1 + (y + 0.1) * 0.25; P.setXYZ(i, v.x, y + 0.18, v.z); }
  const ws = (x, y, z) => { const r = Math.hypot(x, (y - 0.18) / 0.7, z); return clamp(0.7 + (r - 0.75) * 0.9, 0.72, 1.16) * (y < 0.12 ? 0.78 : 1); };   // 凸出去的頂點（稜角）亮、凹進去的暗
  return facet(g, (x, y, z, nx, ny) => { const m = sstep(0.55, 0.9, ny) * 0.55; return mix3(mix3(PAL.rock, PAL.rockL, hash3(x * 3, y * 3, z * 3) * 0.7), PAL.moss, m); }, R, 0.1, ws);
}
function logGeo(R) { const g = new THREE.CylinderGeometry(0.27, 0.31, 3.2, 6, 1, false); g.rotateZ(Math.PI / 2); g.translate(0, 0.27, 0);
  return facet(jit(g, 0.03), (x, y, z, nx, ny) => Math.abs(nx) > 0.9 ? C3(0x6a5a48) : mul(PAL.bark, ny > 0.4 ? 1.2 : ny < -0.4 ? 0.6 : 0.95), R, 0.12); }
function stumpGeo(R) { const g = jit(new THREE.CylinderGeometry(0.34, 0.5, 0.65, 6, 1, false), 0.04), P = g.attributes.position;
  for (let i = 0; i < P.count; i++) if (P.getY(i) > 0.3) P.setY(i, P.getY(i) + (hash3(P.getX(i) * 9, 1, P.getZ(i) * 9) - 0.3) * 0.25);   // 斷口參差不齊
  g.translate(0, 0.3, 0); return facet(g, (x, y, z, nx, ny) => ny > 0.5 ? C3(0x5e4e3e) : mul(PAL.bark, 0.7 + 0.4 * sstep(0, 0.6, y)), R, 0.12); }
// 路燈：鐵柱（底座、柱身、頂飾）、往路那邊伸出去的橫臂和斜撐、吊著的四柱提燈（4～6 面、鏽在下半）
function lampGeo(R) { const L = [], K = Kit(R, L), fn = (x, y, z, nx, ny) => mix3(PAL.rust, PAL.iron, sstep(0.1, 0.9, y)).map(v => v * (ny > 0.6 ? 1.3 : 1));
  K.cy(0.13, 0.17, 0.58, 6, 0, { y: -0.01, fn });   // 2026-12-14：底座往下延伸 0.3 m 埋進土裡（坡地上不翹起，原本最多懸空 9.8 cm）
  K.cy(0.045, 0.065, 2.62, 5, 0, { y: 1.45, fn, j: 0.008 }); K.cy(0.075, 0.075, 0.06, 6, 0, { y: 0.3, fn });
  K.cy(0.0, 0.07, 0.22, 4, 0, { y: 2.84, fn }); K.bx(0.62, 0.05, 0.05, 0, { x: 0.3, y: 2.56, fn, j: 0.006 });
  L.push(facet(limb(new V3(0, 2.15, 0), new V3(0.34, 2.54, 0), 0.016, 0.016, 4), fn, R)); K.bx(0.016, 0.1, 0.016, 0, { x: 0.52, y: 2.5, fn, j: 0 });
  K.cy(0.0, 0.17, 0.16, 4, 0, { y: 2.38, x: 0.52, ry: Math.PI / 4, fn, j: 0.01 }); K.bx(0.2, 0.03, 0.2, 0, { x: 0.52, y: 2.0, fn, j: 0.005 }); K.cy(0.06, 0.0, 0.08, 4, 0, { x: 0.52, y: 1.95, ry: Math.PI / 4, fn, j: 0 });
  for (const [dx, dz] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) K.bx(0.022, 0.32, 0.022, 0, { x: 0.52 + dx * 0.085, y: 2.16, z: dz * 0.085, fn, j: 0 });
  return merge(L); }
const LANTERN = new V3(0.52, 2.16, 0);   // 提燈中心（路燈的本地座標）
// 2026-12-14：地面三角形的精確高度（P＝地面幾何的位置陣列，每 9 個數一個三角形）。2 m 一格的格子索引，查 (x, z) 落在哪個三角形、用重心座標內插
function groundSampler(P) {
  const S = 2, O = 170, NB = Math.ceil(2 * O / S), bins = new Map(), nt = P.length / 9, cellOf = v => Math.floor((v + O) / S);
  for (let t = 0; t < nt; t++) { const o = t * 9, x0 = Math.min(P[o], P[o + 3], P[o + 6]), x1 = Math.max(P[o], P[o + 3], P[o + 6]), z0 = Math.min(P[o + 2], P[o + 5], P[o + 8]), z1 = Math.max(P[o + 2], P[o + 5], P[o + 8]);
    for (let i = cellOf(x0); i <= cellOf(x1); i++) for (let j = cellOf(z0); j <= cellOf(z1); j++) { const k = i * NB + j; let L = bins.get(k); if (!L) bins.set(k, L = []); L.push(t); } }
  return (x, z) => { const L = bins.get(cellOf(x) * NB + cellOf(z));
    if (L) for (const t of L) { const o = t * 9, ax = P[o], az = P[o + 2], bx = P[o + 3], bz = P[o + 5], cx = P[o + 6], cz = P[o + 8], d = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz); if (Math.abs(d) < 1e-12) continue;
      const l1 = ((bz - cz) * (x - cx) + (cx - bx) * (z - cz)) / d, l2 = ((cz - az) * (x - cx) + (ax - cx) * (z - cz)) / d, l3 = 1 - l1 - l2;
      if (l1 >= -1e-6 && l2 >= -1e-6 && l3 >= -1e-6) return l1 * P[o + 1] + l2 * P[o + 4] + l3 * P[o + 7]; }
    return groundY(x, z); };
}

// ---------- 小木屋（本地座標：門在 +z）：石塊牆基、一條條木板牆（每條色差）、階梯狀山牆、木板屋頂（左後一塊塌了、露出椽）、煙囪、門、窗 ----------
function cabinGeo(R) {
  const S = [], G = [], K = Kit(R, S), KG = Kit(R, G), glows = [], pools = [], W = CAB.W, D = CAB.D, FH = 0.55, WH = 2.45, TOP = FH + WH, APEX = TOP + 1.65, OV = 0.45;
  const wood = () => mix3(PAL.wood, PAL.woodL, R()), glass = () => () => C3(0xffd8a0);
  for (const s of [1, -1]) { K.bx(W + 0.4, FH, 0.42, PAL.stone, { y: FH / 2, z: s * D / 2, j: 0.06 }); K.bx(0.42, FH, D, PAL.stone, { x: s * W / 2, y: FH / 2, j: 0.06 }); }   // 牆基
  // 2026-12-14（使用者：木板不能彎）：木頭零件 j＝0（不再逐頂點亂數扭曲，原本板面不平 2～4 cm），手作感只留整塊的小角度旋轉；
  //   板縫 3.5 cm → 1 cm（bh×0.97），後面補一層暗色內牆板擋住透光（像填縫）
  const nb = 7, bh = WH / nb;
  for (let k = 0; k < nb; k++) { const y = FH + bh * (k + 0.5);
    for (const s of [1, -1]) { K.bx(W + 0.25, bh * 0.97, 0.16, wood(), { y, z: s * (D / 2 - 0.06), rz: (R() - 0.5) * 0.012, j: 0, y0: 0 }); K.bx(0.16, bh * 0.97, D + 0.25, wood(), { x: s * (W / 2 - 0.06), y, rx: (R() - 0.5) * 0.012, j: 0, y0: 0 }); } }
  for (const s of [1, -1]) { K.bx(W - 0.1, WH, 0.05, mul(PAL.woodD, 0.6), { y: FH + WH / 2, z: s * (D / 2 - 0.15), j: 0 }); K.bx(0.05, WH, D - 0.1, mul(PAL.woodD, 0.6), { x: s * (W / 2 - 0.15), y: FH + WH / 2, j: 0 }); }   // 內牆板（填縫）
  for (const s of [1, -1]) for (let k = 0; k < 4; k++) { const hh = (APEX - TOP) / 4; K.bx(W * (1 - (k + 0.6) / 4.2), hh * 0.97, 0.14, wood(), { y: TOP + hh * (k + 0.5) - 0.01, z: s * (D / 2 - 0.07), j: 0, y0: 0 }); }   // 山牆
  const run = W / 2 + OV, ta = (APEX - TOP) / (W / 2), a = Math.atan(ta), L = run / Math.cos(a), eave = APEX - run * ta, PD = (D + 0.9) / 3;
  for (const s of [1, -1]) for (let p = 0; p < 3; p++) { const zc = -(D + 0.9) / 2 + (p + 0.5) * PD;
    if (s === -1 && p === 0) {   // 塌掉的一塊：只剩半片往下垂，露出兩根椽
      K.bx(L * 0.55, 0.12, PD - 0.05, PAL.roof, { rz: -s * (a + 0.42), x: s * run * 0.32, y: (APEX + eave) / 2 + 0.25, z: zc, j: 0 });
      for (const dz of [-0.45, 0.45]) K.bx(L, 0.16, 0.08, PAL.woodD, { rz: -s * a, x: s * run / 2, y: (APEX + eave) / 2 - 0.02, z: zc + dz, j: 0 });   // 椽 8×16（原 9×9 偏細）
      continue; }
    K.bx(L + 0.12, 0.13, PD - 0.04, PAL.roof, { rz: -s * a + (R() - 0.5) * 0.03, x: s * run / 2, y: (APEX + eave) / 2 + 0.08, z: zc, j: 0 }); }
  K.bx(0.22, 0.2, D + 1.0, PAL.woodD, { y: APEX + 0.12, j: 0 });
  for (const [x, z] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) K.bx(0.22, WH + 0.05, 0.22, PAL.woodD, { x: x * W / 2, y: FH + WH / 2, z: z * D / 2, j: 0 });   // 角柱（牆角收邊）
  K.bx(0.98, 1.93, 0.08, mul(PAL.woodD, 0.85), { y: FH + 0.965, z: D / 2 + 0.055, j: 0 });   /* V0.3.12：門板背面原本跟牆板正面同平面 → 往牆裡插 5 mm */ K.bx(1.26, 0.14, 0.14, PAL.woodD, { y: FH + 2.02, z: D / 2 + 0.07, j: 0 });   // 門＋門楣（V0.3.12 共面：門 1.0×1.95 時兩側面貼門框內側、頂面貼門楣底 → 0.98×1.93，留 1～2 cm 門縫）
  for (const x of [-0.56, 0.56]) K.bx(0.12, 2.0, 0.14, PAL.woodD, { x, y: FH + 1.0, z: D / 2 + 0.07, j: 0 });   // 門框
  const win = (x, y, z, ry) => { const m = new THREE.Matrix4().makeRotationY(ry).setPosition(x, y, z);
    for (const [w, h, d, px, py] of [[0.96, 0.1, 0.12, 0, 0.42], [0.96, 0.1, 0.14, 0, -0.42],   /* V0.3.12：上下框 0.98 時兩端跟左右框外側同平面 → 0.96 */ [0.1, 0.84, 0.12, -0.44, 0], [0.1, 0.84, 0.12, 0.44, 0], [0.05, 0.76, 0.06, 0, 0], [1.1, 0.07, 0.22, 0, -0.5]]) K.bx(w, h, d, PAL.woodD, { x: px, y: py, z: 0.04, m, j: 0 });   // 窗框、窗台（不扭曲）
    KG.bx(0.8, 0.76, 0.02, 0, { z: -0.015, m, j: 0, jt: 0, fn: glass() });   /* V0.3.12：z −0.02 時玻璃正面跟牆板正面同平面 → 往外 5 mm */ glows.push({ l: new V3(0, 0, 0.2).applyMatrix4(m), s: 1.5, c: [0.45, 0.3, 0.16], f: 0.3 }); };
  win(-1.55, FH + 1.3, D / 2 + 0.03, 0); win(1.55, FH + 1.3, D / 2 + 0.03, 0); win(W / 2 + 0.03, FH + 1.3, 0.3, Math.PI / 2);
  { let y = 0; const cx = -(W / 2 + 0.34), cz = -0.7; for (const [w, h] of [[0.86, 1.4], [0.78, 1.5], [0.72, 1.4], [0.66, 1.0], [0.6, 0.9]]) { if (y + h > APEX + 0.9) break; K.bx(w, h, w, PAL.stone, { x: cx + (R() - 0.5) * 0.06, y: y + h / 2, z: cz + (R() - 0.5) * 0.06, ry: (R() - 0.5) * 0.15, j: 0.05 }); y += h; }
    K.bx(0.72, 0.12, 0.72, PAL.stoneD, { x: cx, y: y + 0.06, z: cz, j: 0.03 }); }
  K.bx(1.8, 0.2, 0.95, PAL.stone, { y: 0.1, z: D / 2 + 0.6, j: 0.05 }); K.bx(1.5, 0.4, 0.5, PAL.stone, { y: 0.2, z: D / 2 + 0.38, j: 0.05 });
  const ironFn = (x, y, z, nx, ny) => mul(PAL.iron, ny > 0.6 ? 1.3 : 1);
  // 壁燈（2026-12-14：原本燈離牆 15 cm、只有一根不相連的鐵桿 → 加牆上的鐵板＋水平橫臂吊住燈頂；玻璃上下各接到底盤和燈罩）
  for (const x of [-0.92, 0.92]) { K.bx(0.08, 0.3, 0.03, 0, { x, y: FH + 2.1, z: D / 2 + 0.03, fn: ironFn, j: 0 }); K.bx(0.03, 0.03, 0.3, 0, { x, y: FH + 2.19, z: D / 2 + 0.16,   /* V0.3.12：橫臂末端原本剛好貼牆板正面 → 插進牆 1 cm */ fn: ironFn, j: 0 });
    K.bx(0.2, 0.03, 0.2, 0, { x, y: FH + 1.82, z: D / 2 + 0.25, fn: ironFn, j: 0 });
    K.cy(0, 0.15, 0.13, 4, 0, { x, y: FH + 2.13, z: D / 2 + 0.25, ry: Math.PI / 4, fn: ironFn, j: 0 });
    KG.bx(0.13, 0.25, 0.13, 0, { x, y: FH + 1.952, z: D / 2 + 0.25, j: 0, jt: 0, fn: glass() });
    glows.push({ l: new V3(x, FH + 1.95, D / 2 + 0.25), s: 1.3, c: [0.9, 0.55, 0.25], f: 1 }); pools.push({ l: new V3(x * 0.5, 0, D / 2 + 1.0), s: 4.0, c: [0.3, 0.2, 0.1] }); }
  const sol = K.solids(); return { solid: merge(S), sol, glass: merge(G), glows, pools };
}

// ---------- 材質 ----------
function addWind(mat, amp, weight, U, faceFix) {   // 風吹：樹、草的頂點跟著時間輕輕晃（weight＝晃動權重的 GLSL 式子）
  mat.onBeforeCompile = sh => { sh.uniforms.uTime = U;
    sh.vertexShader = 'uniform float uTime;\n' + sh.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
      { vec3 ip = vec3(0.0);
      #ifdef USE_INSTANCING
        ip = instanceMatrix[3].xyz;
      #endif
      float wk = ${weight}, ph = ip.x * 0.37 + ip.z * 0.23;
      transformed.x += (sin(uTime * 1.6 + ph + position.y * 0.4) * 0.7 + sin(uTime * 3.7 + ph * 2.1) * 0.3) * ${amp.toFixed(3)} * wk;
      transformed.z += (cos(uTime * 1.3 + ph * 1.3 + position.y * 0.3)) * ${(amp * 0.6).toFixed(3)} * wk; }`);
    if (faceFix) sh.fragmentShader = sh.fragmentShader.replace('#include <normal_fragment_begin>', THREE.ShaderChunk.normal_fragment_begin.replace(/normal \*= faceDirection;/g, '').replace(/normal = normal \* faceDirection;/g, '')); };   // 雙面的草：背面不要把法線翻成朝下（不然一片黑）
  mat.customProgramCacheKey = () => `wind${amp}${weight}${faceFix}`; return mat; }
// 圓形的柔和透明圖（火星用）
function genRadial(S) { const c = new Uint8Array(S * S * 4); for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const dx = (x + 0.5) / S * 2 - 1, dy = (y + 0.5) / S * 2 - 1, r = Math.hypot(dx, dy), a = r >= 1 ? 0 : Math.pow(1 - r * r, 1.6), i = (y * S + x) * 4; c[i] = c[i + 1] = c[i + 2] = 255; c[i + 3] = a * 255; }
  const t = new THREE.DataTexture(c, S, S, THREE.RGBAFormat); t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t; }
// 天空底色（等距柱狀投影，跟 SphereGeometry 的 uv 對齊）：天頂暗藍灰、地平線紫灰、太陽那一邊一條低飽和的橘紅（A §1.1：夕陽帶 S ≤ 65%、只在地平線附近）
function genSky(W, H, sun) {
  const d = new Uint8Array(W * H * 4), Z = [19, 20, 30], M = [42, 40, 54], HZ = [88, 76, 88], G1 = [150, 70, 46], G2 = [215, 150, 110];
  for (let py = 0; py < H; py++) { const th = (py + 0.5) / H * Math.PI, y = Math.cos(th), s = Math.sin(th), e = Math.max(0, y), t1 = sstep(0, 0.3, e), t2 = sstep(0.2, 0.95, e), hb = Math.exp(-e * 9);
    for (let px = 0; px < W; px++) { const ph = (px + 0.5) / W * TAU, x = -Math.cos(ph) * s, z = Math.sin(ph) * s, sd = Math.max(0, x * sun.x + y * sun.y + z * sun.z), i = (py * W + px) * 4;
      const g1 = Math.pow(sd, 3) * 0.55 * hb + Math.pow(sd, 14) * 0.4 * hb, g2 = Math.pow(sd, 120) * 0.9 + Math.pow(sd, 36) * 0.25 * hb;
      for (let k = 0; k < 3; k++) d[i + k] = clamp(lerp(lerp(HZ[k], M[k], t1), Z[k], t2) + G1[k] * g1 + G2[k] * g2, 0, 255); d[i + 3] = 255; } }
  const t = new THREE.DataTexture(d, W, H, THREE.RGBAFormat); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = THREE.RepeatWrapping; t.wrapT = THREE.ClampToEdgeWrapping; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t;
}
// 發光（路燈、窗戶、火盆、營火的光暈，和地上的光圈）：一個 shader 畫很多個，對著鏡頭；被霧遮的時候一起變暗
function glowMesh(list, flat, fog, U) {
  const n = list.length, g = new THREE.InstancedBufferGeometry(), base = new THREE.PlaneGeometry(1, 1); g.index = base.index; g.setAttribute('position', base.attributes.position); g.setAttribute('uv', base.attributes.uv);
  const P = new Float32Array(n * 3), C = new Float32Array(n * 3), S = new Float32Array(n * 2);
  list.forEach((o, i) => { P.set(o.p, i * 3); if (flat) P[i * 3 + 1] += (i % 9) * 0.0017;   /* V0.3.12：地上光圈彼此重疊時不能在同一個高度 → 每片再錯開 (i%9)×1.7 mm（i×1.5 mm 時第 26 片墊高 4 cm，剛好碰到城門前石塊底面） */ C.set(o.c, i * 3); S[i * 2] = o.s; S[i * 2 + 1] = o.f || 0; });
  g.setAttribute('iPos', new THREE.InstancedBufferAttribute(P, 3)); g.setAttribute('iCol', new THREE.InstancedBufferAttribute(C, 3)); g.setAttribute('iSize', new THREE.InstancedBufferAttribute(S, 2)); g.instanceCount = n;
  const m = new THREE.ShaderMaterial({ uniforms: { uTime: U, uFogN: { value: fog.near }, uFogF: { value: fog.far } }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false,
    polygonOffset: flat, polygonOffsetFactor: -4, polygonOffsetUnits: -4,
    vertexShader: `attribute vec3 iPos; attribute vec3 iCol; attribute vec2 iSize; uniform float uTime, uFogN, uFogF; varying vec2 vUv; varying vec3 vCol; varying float vFog;
      void main() { vUv = uv; float fl = 1.0 + iSize.y * (0.07 * sin(uTime * 9.0 + iPos.x * 3.1 + iPos.z) + 0.05 * sin(uTime * 23.0 + iPos.z * 1.7) + 0.05 * sin(uTime * 2.3 + iPos.z * 0.7)); vCol = iCol * fl; vec4 mv;
        ${flat ? 'mv = viewMatrix * modelMatrix * vec4(iPos + vec3(position.x, 0.0, -position.y) * iSize.x, 1.0);' : 'mv = viewMatrix * modelMatrix * vec4(iPos, 1.0); mv.xy += position.xy * iSize.x;'}
        vFog = smoothstep(uFogN, uFogF, -mv.z); gl_Position = projectionMatrix * mv; }`,
    // 光池（flat）：一圈一圈硬邊的同心多邊形階梯（低多邊形的光池，有明確邊界，A §2.2）；光暈：小核心＋短光暈（≤ 1.3 倍核心）
    fragmentShader: `varying vec2 vUv; varying vec3 vCol; varying float vFog;
      void main() { vec2 d = vUv * 2.0 - 1.0; float r2 = dot(d, d);
        ${flat ? 'float an = atan(d.y, d.x), rr = sqrt(r2) / (0.94 + 0.06 * cos(7.0 * an)); float a = floor((1.0 - clamp(rr, 0.0, 1.0)) * 4.0) / 4.0; a = a * a * 0.9;'
               : 'float a = max(0.0, exp(-r2 * 7.0) - exp(-7.0)) * 0.75 + exp(-r2 * 22.0) * 1.1;'}
        gl_FragColor = vec4(vCol * a * (1.0 - vFog * 0.8), 1.0); }` });
  const mesh = new THREE.Mesh(g, m); mesh.frustumCulled = false; mesh.renderOrder = flat ? -1 : 5; return mesh;
}
// 營火的火焰：幾片永遠對著鏡頭（只轉水平）的卡片，在 shader 裡用往上流動的雜訊畫火舌，中心黃白、外面橘紅
function fireMesh(U) {
  const P = [], UV = [], Q = [], I = []; let v = 0;
  for (const [ox, w, h, sd] of [[0, 1.7, 1.85, 0.1], [-0.18, 1.1, 1.35, 0.55], [0.2, 1.0, 1.2, 0.9], [0, 0.75, 0.95, 0.3]]) { for (const [x, y] of [[-0.5, 0], [0.5, 0], [0.5, 1], [-0.5, 1]]) { P.push(x, y, sd * 0.02); UV.push(x + 0.5, y); Q.push(ox, w, h, sd); }   /* V0.3.12：z＝每片沿視線錯開 2～18 mm（原本 4 片卡片永遠在同一個平面上） */ I.push(v, v + 1, v + 2, v, v + 2, v + 3); v += 4; }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(UV, 2)); g.setAttribute('aQ', new THREE.Float32BufferAttribute(Q, 4)); g.setIndex(I);
  const m = new THREE.ShaderMaterial({ uniforms: { uTime: U }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false, side: THREE.DoubleSide,
    vertexShader: `attribute vec4 aQ; varying vec2 vUv; varying float vSeed;
      void main() { vUv = uv; vSeed = aQ.w; vec3 c = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz; vec3 r = normalize(vec3(viewMatrix[0][0], viewMatrix[1][0], viewMatrix[2][0]));
        vec3 wp = c + r * (position.x * aQ.y + aQ.x) + vec3(0.0, position.y * aQ.z, 0.0) + normalize(cameraPosition - c) * position.z; gl_Position = projectionMatrix * viewMatrix * vec4(wp, 1.0); }`,
    fragmentShader: `uniform float uTime; varying vec2 vUv; varying float vSeed;
      float hs(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float ns(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(hs(i), hs(i + vec2(1.0, 0.0)), f.x), mix(hs(i + vec2(0.0, 1.0)), hs(i + vec2(1.0, 1.0)), f.x), f.y); }
      float fb(vec2 p) { float s = 0.0, a = 0.5; for (int i = 0; i < 3; i++) { s += a * ns(p); p *= 2.03; a *= 0.5; } return s; }
      void main() { float x = vUv.x * 2.0 - 1.0, y = vUv.y, t = uTime * (1.0 + vSeed * 0.35);
        float n = fb(vec2(x * 2.2 + vSeed * 7.0, y * 3.0 - t * 2.4)), n2 = fb(vec2(x * 4.6 - vSeed * 3.0, y * 6.5 - t * 4.2));
        float w = mix(0.66, 0.05, pow(y, 0.75)), d = abs(x + (n - 0.5) * 0.6 * y) / w;
        float f = (1.0 - d) * smoothstep(0.0, 0.1, y) * (1.12 - y) + (n2 - 0.5) * 0.75 * y; f = clamp(f * 1.55, 0.0, 1.0);
        vec3 col = mix(vec3(0.42, 0.04, 0.0), vec3(1.0, 0.34, 0.03), smoothstep(0.04, 0.45, f)); col = mix(col, vec3(1.0, 0.78, 0.38), smoothstep(0.5, 0.88, f)); col = mix(col, vec3(1.0, 0.96, 0.82), smoothstep(0.9, 1.0, f));
        gl_FragColor = vec4(col * f * 1.25, 1.0); }` });
  const mesh = new THREE.Mesh(g, m); mesh.frustumCulled = false; mesh.renderOrder = 6; return mesh;
}
// 天空球：跟著鏡頭（shader 只用旋轉）、畫在最遠的深度
// V0.1.27 低多邊形：雲＝會飄的水平分層硬邊雲塊（每朵 3 層扁平六邊形，下暗上亮）；遠山＝折線山脊＋每段色差；樹林剪影＝直邊三角
function skyMesh(map, fogC, sun, U, cloud, mobile) {
  const sc = (r, g, b) => new THREE.Color().setRGB(r / 255, g / 255, b / 255, THREE.SRGBColorSpace);
  const m = new THREE.ShaderMaterial({ uniforms: { map: { value: map }, uTime: U, uCD: { value: sc(50, 47, 62) }, uCL: { value: sc(128, 74, 62) },
      uFog: { value: fogC.clone() }, uM1: { value: sc(50, 48, 62) }, uM2: { value: sc(38, 40, 50) }, uGlow: { value: sc(110, 70, 60) }, uSun: { value: sun.clone() } },
    defines: mobile ? { MOBILE: 1 } : {}, depthWrite: false, depthTest: true, fog: false, side: THREE.BackSide,
    vertexShader: `varying vec3 vDir; varying vec2 vUv; void main() { vUv = uv; vDir = position; vec4 vp = viewMatrix * vec4(position, 0.0); gl_Position = projectionMatrix * vec4(vp.xyz, 1.0); gl_Position.z = gl_Position.w * 0.99999; }`,
    fragmentShader: `uniform sampler2D map; uniform float uTime; uniform vec3 uFog, uM1, uM2, uGlow, uSun, uCD, uCL; varying vec3 vDir; varying vec2 vUv;
      float h1(float x) { return fract(sin(x * 127.1 + 11.3) * 43758.5453); }
      float h2(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float n1(float x, float P) { float i = floor(x), f = fract(x); return mix(h1(mod(i, P)), h1(mod(i + 1.0, P)), f); }   // 線性內插＝直線段（折線山脊）
      // V0.1.27 雲：一層水平的雲層（平面投影 → 雲的邊在畫面上是直線、越近地平線越扁），雲塊＝沿風向拉長的扁平六邊形；
      // 每朵 3 階：底層最大最暗，往「遠離鏡頭」的方向錯開、越上層越小越亮 → 靠地平線看起來是一層層疊上去、上亮下暗；整片沿風向慢慢飄
      float cshape(vec2 Q, float W, float fw) {   // 回傳這一點在第幾朵雲裡的覆蓋（0～1）
        float r = floor(Q.y), fy = Q.y - r, ci = floor(Q.x / 2.6), cov = 0.0;
        for (int di = -1; di <= 1; di++) { float c = ci + float(di); vec2 id = vec2(c, r);
          if (h2(id + 0.37) > 0.6) continue;
          float cx = (c + 0.5 + (h2(id + 1.3) - 0.5) * 0.5) * 2.6, len = (0.9 + 0.9 * h2(id + 2.7)) * W, ym = 0.5 + (h2(id + 3.9) - 0.5) * 0.2, hh = (0.27 + 0.15 * h2(id + 5.1)) * W;
          float dx = abs(Q.x - cx), dy = abs(fy - ym), hw = len - dy / hh * len * 0.35;
          cov = max(cov, clamp(min(hw - dx, hh - dy) / fw + 0.5, 0.0, 1.0)); }
        return cov; }
      vec3 clouds(vec3 col, vec2 P, float lit, float fw, float fade) {
        vec2 wd = vec2(0.86, 0.5), rd = normalize(P + 1e-5); mat2 rot = mat2(wd.x, -wd.y, wd.y, wd.x);
        vec3 c0 = uCD * 0.74, c1 = mix(uCD * 0.92, uCL, lit * 0.38), c2 = mix(uCD * 1.14, uCL * 1.05, lit * 0.75);
        for (int t = 0; t < 3; t++) { float ft = float(t); vec2 Q = rot * (P - rd * ft * 0.13); Q.x += uTime * 0.05;
          float a = cshape(Q, 1.0 - ft * 0.24, fw);
          col = mix(col, t == 0 ? c0 : (t == 1 ? c1 : c2), a * fade * 0.97); }
        return col; }
      void main() { vec3 d = normalize(vDir); vec3 col = texture2D(map, vUv).rgb; float u = atan(d.x, -d.z) / 6.2831853 + 0.5, e = d.y, aa = max(fwidth(e), 1e-4) * 1.2;
        // ---- 雲（會飄）：被夕陽那一邊、越靠地平線，上層越亮越暖 ----
        { vec2 P = d.xz / (max(e, 0.0) + 0.05) * 0.85; float fw = max(max(fwidth(P.x), fwidth(P.y)), 1e-4), sd = max(dot(d, uSun), 0.0);
          if (e > 0.012) col = clouds(col, P, clamp(pow(sd, 2.0) * (0.3 + 0.7 * exp(-e * 6.0)) + 0.12, 0.0, 1.0), fw, smoothstep(0.012, 0.06, e) * (1.0 - 0.5 * smoothstep(0.55, 1.0, e))); }
        float sf = pow(max(dot(normalize(vec3(d.x, 0.0, d.z) + 1e-5), normalize(vec3(uSun.x, 0.0, uSun.z))), 0.0), 5.0);
        // 遠山：折線山脊，每一段一個色調（切面），被夕陽那一邊帶一點暖
        float x1 = u * 9.0, m1 = 0.03 + 0.085 * (n1(x1, 9.0) * 0.7 + n1(x1 * 2.0 + 0.37, 18.0) * 0.3), seg = h1(floor(x1 * 2.0) + 3.0);
        vec3 c1 = mix(uM1, uGlow, sf * 0.4) * (0.86 + 0.24 * seg); col = mix(col, c1, 1.0 - smoothstep(m1 - aa, m1 + aa, e));
        float x2 = u * 17.0 + 3.0, m2 = 0.012 + 0.045 * (n1(x2, 17.0) * 0.75 + n1(x2 * 2.0, 34.0) * 0.25), sg2 = h1(floor(x2 * 2.0) + 9.0);
        vec3 c2 = mix(uM2, uGlow, sf * 0.15) * (0.9 + 0.18 * sg2); col = mix(col, c2, 1.0 - smoothstep(m2 - aa, m2 + aa, e));
        float P3 = 300.0, sp = fract(u * P3), ht = h1(mod(floor(u * P3), P3)); float tl = 0.004 + 0.012 * n1(u * 30.0, 30.0) + (1.0 - abs(sp * 2.0 - 1.0)) * (0.006 + 0.018 * ht);   // 樹林剪影：直邊三角
        col = mix(col, uFog, 1.0 - smoothstep(tl - aa, tl + aa, e)); col = mix(col, uFog, 1.0 - smoothstep(-0.03, 0.0, e));
        gl_FragColor = vec4(col, 1.0);
        #include <colorspace_fragment>
      }` });
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(100, 40, 20), m); mesh.frustumCulled = false; mesh.renderOrder = 1000; return mesh;   // 最後才畫 → 只填空著的地方
}

// =================== 主函式 ===================
export function buildForest(scene, opts = {}) {
  const mobile = !!opts.mobile, DL = Math.max(0, Math.min(3, opts.detail ?? (mobile ? 1 : 2))), _ani = (ANI = DL <= 1), Q = (...v) => v[DL], R = rng(opts.seed ?? 12345), N = Noise((opts.seed ?? 12345) * 7 + 3), shadows = !!opts.shadows && !mobile, TIME = { value: 0 }, texs = [];
  const root = new THREE.Group(); root.name = 'forest2'; scene.add(root);
  const FOGC = new THREE.Color(ANI ? AC.SKY.forest.fog : 0x272b34), fog = new THREE.Fog(FOGC.getHex(), ANI ? AC.SKY.forest.near : 10, ANI ? AC.SKY.forest.far : 88), SUN = new V3(-0.62, 0.13, -0.77).normalize();
  const skyT = genSky(mobile ? 256 : 512, mobile ? 128 : 256, SUN), radT = genRadial(32); texs.push(skyT, radT);
  // ---- 材質：全部平面著色＋頂點色（A §3.3、§4）；桌機 Standard、手機 Lambert ----
  const M = p => { if (ANI) { const q = { ...p }, fs = !!q.flatShading; delete q.roughness; delete q.metalness; delete q.flatShading; const t = new THREE.MeshToonMaterial({ ...q, gradientMap: AC.gradMap() }); t.flatShading = fs; return t; }   // 動漫：toon 兩階
    if (mobile) { const q = { ...p }; delete q.roughness; delete q.metalness; return new THREE.MeshLambertMaterial(q); } return new THREE.MeshStandardMaterial(p); };
  const mFlat = M({ vertexColors: true, flatShading: true, roughness: 0.93 });
  const mTree = addWind(M({ vertexColors: true, flatShading: true, roughness: 0.92 }), 0.035, 'clamp(position.y / 10.0, 0.0, 1.0)', TIME);
  const mGrass = SS.grassMaterial(M({ vertexColors: true, side: THREE.DoubleSide, roughness: 0.95 }), TIME, SUN, 0xffb07a, 0.45);   // 草葉：風（高度平方）＋逆光透光＋雙面不翻法線
  const mIron = M({ vertexColors: true, flatShading: true, roughness: 0.6, metalness: 0.55 });
  const mGlow = new THREE.MeshBasicMaterial({ vertexColors: true }), mLampG = new THREE.MeshBasicMaterial({ color: 0xffdca8 });
  const castAll = [], recv = [], buried = []; const add = (o, cast) => { root.add(o); if (cast) castAll.push(o); return o; };
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), qe = new THREE.Euler(), sc = new V3(), pp = new V3(), col = new THREE.Color();
  const mat = (x, y, z, ry, sx, sy = sx, sz = sx, tx = 0, tz = 0) => m4.compose(pp.set(x, y, z), q.setFromEuler(qe.set(tx, ry, tz)), sc.set(sx, sy, sz)).clone();
  // 效能：同一個材質不能同時給一般 Mesh 和 InstancedMesh 用（three.js 每畫一次就要在兩種著色器之間重新比對一次，每格好幾次）→ InstancedMesh 用自己的一份（設定完全一樣，畫面不變）
  const instMat = new Map(), ownMat = m => { if (m !== mFlat) return m; let c = instMat.get(m); if (!c) instMat.set(m, c = m.clone()); return c; };
  const inst = (geo, material, list, cols, cast) => { const im = new THREE.InstancedMesh(geo, ownMat(material), Math.max(1, list.length)); list.forEach((m, i) => im.setMatrixAt(i, m)); if (cols) cols.forEach((c, i) => im.setColorAt(i, c)); im.count = list.length; im.computeBoundingSphere(); return add(im, cast); };
  // 2026-12-14：地面網格是三角形線性內插，跟 groundY 雜訊在大格子（遠處 3～4.6 m 一格）裡差好幾公分 → 東西放在 groundY 上會懸空。
  //   地面建好後 gy 換成「查實際地面三角形」的精確高度；gm(x, z, r)＝底面一圈（半徑 r）最低的地面，坡地上整個底面都插進土裡
  let gy = groundY; const gm = (x, z, r) => Math.min(gy(x, z), gy(x + r, z), gy(x - r, z), gy(x, z + r), gy(x, z - r));
  // ---- 地標位置（四個方向）＋不放樹的範圍 ----
  const SWORD = { x: -5.8, z: 13 }, BRZ_B = { x: -3.9, z: 10.4 }, RUIN = { x: -15.5, z: -1 }, BRZ_L = { x: -12.4, z: -1.2 }, TOWER = { x: -15, z: -62 }, DEADBIG = { x: 8, z: 18.5 };
  const BRZ_X = [{ x: -6.2, z: -14.5 }, { x: 11, z: 0.4 }, { x: 7.4, z: 10.2 }, { x: -8.4, z: 8.4 }, { x: -9.6, z: -9.4 }];   // 另外五個火盆：前方路邊、東、東南、西南、西北（每個方向都有 L>80 的焦點光，A §18-1）
  const EXCL = [[CAMP.x, CAMP.z, 5.2], [CAB.x, CAB.z, 4.8], [SWORD.x, SWORD.z, 4.5], [BRZ_B.x, BRZ_B.z, 2.5], [RUIN.x, RUIN.z - 2, 6.5], [RUIN.x, RUIN.z + 4, 4.5], [BRZ_L.x, BRZ_L.z, 2.5], [TOWER.x, TOWER.z, 4.5], [DEADBIG.x, DEADBIG.z, 3.2], [-10, 6.5, 2.5], [5.6, 12.5, 2.5], [-5.6, -23, 2], [5.4, -35, 2], [0, 0, 5]].concat(BRZ_X.map(b => [b.x, b.z, 2.4]));
  const free = (x, z, pad) => Math.abs(x) > pathW(z) + 0.9 + pad && !(Math.abs(z - 3) < 1.0 + pad && Math.abs(x) < 23) && EXCL.every(([ex, ez, r]) => Math.hypot(x - ex, z - ez) > r + pad);
  const combat = (x, z) => z < -1.5 && z > -11 && Math.abs(x) < -z * 0.84 + 0.8;   // 玩家前方 2～10 m、±40°：不放高於 0.5 m 的東西（A §7-5）
  const open = (x, z) => z < -6 && Math.abs(x) < -z * 0.85;   // 前方怪物走過來的扇形：樹少一點
  // ---- 樹：成群（3～7 棵一群），群之間留空地（A §7-4）----
  const trees = [];   // [x, z, 大小, 造型]
  { const tooClose = (x, z, r) => trees.some(t => (t[0] - x) ** 2 + (t[1] - z) ** 2 < r * r);
    const groups = Q(32, 44, 64, 80);   // 畫質：低／中／高／極高（中＝舊手機版、高＝舊電腦版）
    for (let gI = 0; gI < groups; gI++) { let cx, cz, ok = false; for (let t = 0; t < 40 && !ok; t++) { const a = R() * TAU, r = 7 + Math.pow(R(), 0.8) * 52; cx = Math.cos(a) * r; cz = Math.sin(a) * r; ok = free(cx, cz, 1) && !(open(cx, cz) && R() < 0.6); }
      if (!ok) continue; const n = 3 + ((R() * 5) | 0);
      for (let k = 0; k < n; k++) { const a = R() * TAU, r = k ? 1.6 + R() * 3.6 : 0, x = cx + Math.cos(a) * r, z = cz + Math.sin(a) * r; if (!free(x, z, 0.9) || combat(x, z) || tooClose(x, z, 1.5)) continue;
        trees.push([x, z, 0.75 + R() * 0.6, R() < 0.12 ? 2 : R() < 0.35 ? 1 : 0]); } }
    for (let i = 0; i < Q(45, 70, 130, 170); i++) { const a = R() * TAU, r = 58 + R() * 45, x = Math.cos(a) * r, z = Math.sin(a) * r; if (!free(x, z, 1) || (open(x, z) && R() < 0.4) || tooClose(x, z, 2.2)) continue; trees.push([x, z, 0.9 + R() * 0.6, R() < 0.3 ? 1 : 0]); }   // 遠處的林牆
  }
  const deads = [[DEADBIG.x, DEADBIG.z, 1.55]]; for (let i = 0; i < Q(4, 6, 10, 14); i++) { for (let t = 0; t < 30; t++) { const a = R() * TAU, r = 9 + R() * 45, x = Math.cos(a) * r, z = Math.sin(a) * r; if (free(x, z, 0.8) && !combat(x, z)) { deads.push([x, z, 0.7 + R() * 0.4]); break; } } }
  // ---- 光池（烤進地面頂點色＋地上的硬邊光圈）----
  const pools = [], glows = [], BAKE = [];   // BAKE：[x, z, 半徑, 強度]
  const lampLit = LAMPS.map((L, i) => !(i === 5 || i === 15));   // 兩盞熄掉的燈（歪的、不亮：歲月感，A §11 路燈）
  LAMPS.forEach((L, i) => { if (!lampLit[i]) return; const lx = L.x + (L.side > 0 ? -1 : 1) * LANTERN.x; BAKE.push([lx * 0.85, L.z, 4.2, 0.55]); });
  BAKE.push([CAMP.x, CAMP.z, 6.5, 1.0], [BRZ_B.x, BRZ_B.z, 5.2, 0.9], [BRZ_L.x, BRZ_L.z, 5.2, 0.9], ...BRZ_X.map(b => [b.x, b.z, 4.6, 0.8]));
  { const cr = Math.cos(CAB.ry), sr = Math.sin(CAB.ry), lz = CAB.D / 2 + 1.0; BAKE.push([CAB.x + lz * sr, CAB.z + lz * cr, 4.0, 0.6]); }
  // ---- 地面：切面地形（非等距的格子，玩家附近 0.9～1.5 公尺一格、遠處越來越大），每一面一個顏色：泥土／橄欖灰草地／路／營地灰；樹下暗（遮蔽）、光池暖 ----
  { const axis = (lim, steps) => { const a = [0]; let x = 0; const last = steps[steps.length - 1]; while (x < lim) { const s = steps.find(v => x < v[0]); x += s ? s[1] : last[1] * (1 + (x - last[0]) / 16); a.push(Math.min(x, lim)); } return [...a.slice(1).map(v => -v).reverse(), ...a]; };
    const xs = axis(160, Q([[7, 1.6], [45, 3.4], [70, 4.6]], [[7, 1.2], [45, 2.6], [70, 3.6]], [[7, 0.9], [45, 1.5], [70, 2.4]], [[7, 0.7], [45, 1.1], [70, 1.8]])), zs = axis(160, Q([[50, 3.0], [75, 4.4]], [[50, 2.2], [75, 3.4]], [[60, 1.4], [80, 2.4]], [[60, 1.05], [80, 1.8]])), nx = xs.length, nz = zs.length;
    const V = new Float32Array(nx * nz * 3);
    for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) { let x = xs[i], z = zs[j];
      if (i > 0 && i < nx - 1) x += (R() - 0.5) * 0.4 * Math.min(xs[i] - xs[i - 1], xs[i + 1] - xs[i]); if (j > 0 && j < nz - 1) z += (R() - 0.5) * 0.4 * Math.min(zs[j] - zs[j - 1], zs[j + 1] - zs[j]);
      const o = (j * nx + i) * 3; V[o] = x; V[o + 1] = gy(x, z); V[o + 2] = z; }
    const cell = 6, grid = new Map(); for (const t of trees) { const k = `${Math.floor(t[0] / cell)},${Math.floor(t[1] / cell)}`; if (!grid.has(k)) grid.set(k, []); grid.get(k).push(t); }
    const ao = (x, z) => { let a = 1; const ci = Math.floor(x / cell), cj = Math.floor(z / cell); for (let di = -1; di <= 1; di++) for (let dj = -1; dj <= 1; dj++) { const L = grid.get(`${ci + di},${cj + dj}`); if (L) for (const t of L) { const r = 2.4 * t[2], d = Math.hypot(x - t[0], z - t[1]); if (d < r) a *= 0.55 + 0.45 * (d / r); } } return a; };
    const faceCol = (x, z) => { const pw = pathW(z), e = Math.abs(x) + (N.n(x * 0.7 + 3, z * 0.7) - 0.5) * 1.3, dc = Math.hypot(x - CAMP.x, z - CAMP.z);
      let c; const a = N.fbm(x * 0.05 + 50, z * 0.05, 256, 256, 3), m = N.fbm(x * 0.08, z * 0.08 + 30, 256, 256, 3);
      if (e < pw - 0.25) c = mix3(PAL.pathD, PAL.path, clamp(0.25 + N.n(x * 1.1, z * 0.6 + 9) * 0.9, 0, 1));
      else if (e < pw + 0.5) c = mix3(PAL.pathD, PAL.dirtL, 0.5);
      else { c = mix3(PAL.dirt, PAL.dirtL, a); c = mix3(c, mix3(PAL.grass, PAL.grassL, m), sstep(0.36, 0.56, m) * 0.85); }
      if (dc < 4.6) c = mix3(c, dc < 1.4 ? PAL.ash : PAL.pathD, sstep(4.6, 3.2, dc + (N.n(x * 2, z * 2) - 0.5)));
      if (!ANI) c = mul(c, ao(x, z));   // 動漫：不要軟的 AO（改用下面的硬邊陰影面片）
      for (const [bx, bz, br, bs] of BAKE) { const d = Math.hypot(x - bx, z - bz); if (d < br) { const k = Math.pow(1 - d / br, 1.6) * bs; c = [c[0] + PAL.warm[0] * k * 0.22, c[1] + PAL.warm[1] * k * 0.22, c[2] + PAL.warm[2] * k * 0.22]; } }
      c = mul(c, SS.SOFT.forest.groundMul); const lu = c[0] * 0.2126 + c[1] * 0.7152 + c[2] * 0.0722; return mix3(c, [lu, lu, lu], SS.SOFT.forest.groundGray); };   // 背景淡化：抬一點亮度、去彩度（原 ×1.3）
    const P = new Float32Array((nx - 1) * (nz - 1) * 18), C = new Float32Array(P.length), Nn = new Float32Array(P.length), a = new V3(), b = new V3(), c = new V3(), e1 = new V3(), e2 = new V3(), nn = new V3(); let o = 0;
    const tri = (ia, ib, ic) => { a.fromArray(V, ia * 3); b.fromArray(V, ib * 3); c.fromArray(V, ic * 3); nn.crossVectors(e1.subVectors(b, a), e2.subVectors(c, a)).normalize(); if (nn.y < 0) { const t = b.clone(); b.copy(c); c.copy(t); nn.negate(); }
      const cl0 = faceCol((a.x + b.x + c.x) / 3, (a.z + b.z + c.z) / 3), rj = R(), cl = ANI ? acBand(cl0) : cl0, k = ANI ? 1 : 1 + (rj * 2 - 1) * SS.SOFT.forest.groundJit[DL];   // 每面亂數 ±11% → ±6%（大色塊雜訊少一點）
      for (const p of [a, b, c]) { P[o] = p.x; P[o + 1] = p.y; P[o + 2] = p.z; Nn[o] = nn.x; Nn[o + 1] = nn.y; Nn[o + 2] = nn.z; C[o] = cl[0] * k; C[o + 1] = cl[1] * k; C[o + 2] = cl[2] * k; o += 3; } };
    for (let j = 0; j < nz - 1; j++) for (let i = 0; i < nx - 1; i++) { const A = j * nx + i, B = A + 1, Cc = A + nx, D = Cc + 1; if (R() < 0.5) { tri(A, Cc, B); tri(B, Cc, D); } else { tri(A, Cc, D); tri(A, D, B); } }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(Nn, 3)); g.setAttribute('color', new THREE.BufferAttribute(C, 3));
    const gmh = add(new THREE.Mesh(g, mFlat)); gmh.receiveShadow = shadows; gmh.frustumCulled = false; recv.push(gmh); gy = groundSampler(P); }
  // ---- 天空 ----
  const skyM = add(skyMesh(skyT, FOGC, SUN, TIME, null, mobile));
  // V0.3.37：動漫（低／中畫質）原本在這裡把上面的雲天空藏起來、另外加一層漸層天空；但 index.html 的 vrArPass(false) 會把森林所有子物件的 visible 設回 true，
  //   所以從 V0.3.12 起玩家看到的一直是「雲天空蓋在漸層天空上」＝兩層都畫、漸層那層完全看不到。使用者看過對照圖，選「維持現在的暗紫＋雲」→ 拿掉沒人看到的漸層那層（畫面不變、少一次繪製）。
  // ---- 樹（InstancedMesh：每種造型一次畫完；樹幹＋樹冠合併成一個幾何）----
  { const kinds = Q([spruceGeo(R, 10, 3, 5, 0), spruceGeo(R, 11, 3, 5, 1), spruceGeo(R, 9.5, 3, 5, 2)], [spruceGeo(R, 10, 3, 6, 0), spruceGeo(R, 11, 4, 6, 1), spruceGeo(R, 9.5, 3, 6, 2)],
      [spruceGeo(R, 10, 4, 7, 0), spruceGeo(R, 11.5, 5, 7, 1), spruceGeo(R, 10, 4, 7, 2)], [spruceGeo(R, 10, 5, 9, 0), spruceGeo(R, 11.5, 6, 9, 1), spruceGeo(R, 10, 5, 9, 2)]);
    kinds.forEach((G, kI) => { const mt = [], ct = []; for (const [x, z, k, kd] of trees) { if (kd !== kI) continue; mt.push(mat(x, gm(x, z, 0.2 * k) - 0.05, z, R() * TAU, k, k * (0.88 + R() * 0.25), k, (R() - 0.5) * 0.05, (R() - 0.5) * 0.05));
      const v = 0.82 + R() * 0.3, h = R(); ct.push(col.setRGB(v * (0.97 + h * 0.06), v, v * (1.03 - h * 0.08)).clone()); }
      inst(G, mTree, mt, ct, true); }); }
  inst(deadGeo(R), mTree, deads.map(([x, z, k]) => mat(x, gm(x, z, 0.35 * k) - 0.06, z, R() * TAU, k, k, k, (R() - 0.5) * 0.12, (R() - 0.5) * 0.12)), null, true);
  // ---- 石頭（成群）、圓木、樹樁 ----
  const rocksS = [], rocksB = [], logs = [], stumps = [];
  for (let gI = 0; gI < Q(10, 14, 24, 30); gI++) { let cx = 0, cz = 0, ok = false; for (let t = 0; t < 30 && !ok; t++) { const a = R() * TAU, r = 6 + R() * 50; cx = Math.cos(a) * r; cz = Math.sin(a) * r; ok = free(cx, cz, 0.3); } if (!ok) continue;
    const n = 3 + ((R() * 5) | 0); for (let k = 0; k < n; k++) { const x = cx + (R() - 0.5) * 3.4, z = cz + (R() - 0.5) * 3.4; if (!free(x, z, 0)) continue; let s = (k ? 0.25 + Math.pow(R(), 2) * 0.8 : 0.8 + R() * 0.8); if (combat(x, z)) s = Math.min(s, 0.35);
      (s > 0.85 ? rocksB : rocksS).push(mat(x, gm(x, z, 0.6 * s) - 0.04 - 0.08 * s, z, R() * TAU, s * (0.9 + R() * 0.4), s, s * (0.9 + R() * 0.4))); } }
  for (let i = 0; i < Q(20, 30, 60, 80); i++) { const z = (R() * 2 - 1) * 50, x = (R() < 0.5 ? -1 : 1) * (pathW(z) - 0.2 + R() * 1.4); if (Math.hypot(x - CAMP.x, z - CAMP.z) < 6 || Math.abs(z - 3) < 1) continue;   // 路邊的小碎石
    const k = 0.06 + Math.pow(R(), 2) * 0.16; rocksS.push(mat(x, gm(x, z, k) - 0.02 - 0.08 * k, z, R() * TAU, k * 1.3, k, k)); }
  for (let i = 0; i < Q(7, 10, 18, 24); i++) { for (let t = 0; t < 20; t++) { const a = R() * TAU, r = 8 + R() * 45, x = Math.cos(a) * r, z = Math.sin(a) * r; if (!free(x, z, 1.4) || combat(x, z)) continue; const ry = R() * TAU, k = 0.75 + R() * 0.5, ex = Math.cos(ry) * 1.6 * k, ez = -Math.sin(ry) * 1.6 * k; logs.push(mat(x, Math.min(gm(x, z, 0.3), gm(x + ex, z + ez, 0.3), gm(x - ex, z - ez, 0.3)) - 0.03, z, ry, k)); break; } }   // 兩端都量地面（坡地上不懸空）
  for (let i = 0; i < Q(7, 10, 18, 24); i++) { for (let t = 0; t < 20; t++) { const a = R() * TAU, r = 7 + R() * 45, x = Math.cos(a) * r, z = Math.sin(a) * r; if (!free(x, z, 0.5) || combat(x, z)) continue; const k = 0.7 + R() * 0.6; stumps.push(mat(x, gm(x, z, 0.5 * k) - 0.05, z, R() * TAU, k)); break; } }
  // ---- 營火：切面石圈、燒黑的木柴塔＋灰燼、火焰 shader、火星、會閃的火光、四根圓木椅 ----
  const camp = new THREE.Group(); camp.position.set(CAMP.x, 0, CAMP.z); root.add(camp); let fireL, embers;
  { for (let i = 0; i < 9; i++) { const a = i / 9 * TAU + R() * 0.2, k = 0.22 + R() * 0.08; rocksS.push(mat(CAMP.x + Math.cos(a) * 0.85, -0.04, CAMP.z + Math.sin(a) * 0.85, R() * TAU, k * 1.15, k * 0.85, k)); }
    const ps = []; for (let i = 0; i < 6; i++) { const a = i * TAU / 6 + 0.3; ps.push(limb(new V3(Math.cos(a) * 0.5, 0.04, Math.sin(a) * 0.5), new V3(Math.cos(a) * 0.06, 0.78, Math.sin(a) * 0.06), 0.07, 0.04, 4)); }
    ps.push(new THREE.CircleGeometry(0.68, 7).rotateX(-Math.PI / 2).translate(0, 0.02, 0));
    camp.add(new THREE.Mesh(facet(merge(ps), (x, y) => y < 0.1 ? C3(0x2a2420) : mix3(C3(0x1a1614), C3(0x4a2a1a), sstep(0.5, 0.1, y)), R, 0.15), mFlat));
    const f = fireMesh(TIME); f.position.y = 0.04; camp.add(f);
    for (let i = 0; i < 4; i++) { const a = 0.6 + i * 1.5708 + (R() - 0.5) * 0.3, r = 2.7 + R() * 0.3; logs.push(mat(CAMP.x + Math.cos(a) * r, 0, CAMP.z + Math.sin(a) * r, -a + Math.PI / 2 + (R() - 0.5) * 0.3, 0.85)); }
    // 營火光：A §11 強度 16 → 9、距離 22 → 14（光池有邊界，不把整片地染橘）
    fireL = new THREE.PointLight(0xff8a3c, 9, 14, 1.4); fireL.position.set(0, 1.0, 0); camp.add(fireL);
    // 營火也投影子（只有桌機、設定開「真實 3D 光影」時）；只畫 layer 1（怪物、小屋、圓木），整片樹林算 6 面太慢
    fireL.shadow.mapSize.set(512, 512); fireL.shadow.camera.near = 0.3; fireL.shadow.camera.far = 14; fireL.shadow.bias = -0.004; fireL.shadow.normalBias = 0.025; fireL.shadow.radius = 2; fireL.shadow.camera.layers.set(1);
    // 火星：圓形柔邊＋近大遠小；剛飛出來黃白、越往上越紅、最後淡掉
    const NE = mobile ? 20 : 44, eg = new THREE.BufferGeometry(), ep = new Float32Array(NE * 3), el = new Float32Array(NE), es = new Float32Array(NE);
    eg.setAttribute('position', new THREE.BufferAttribute(ep, 3)); eg.setAttribute('aLife', new THREE.BufferAttribute(el, 1)); eg.setAttribute('aSeed', new THREE.BufferAttribute(es, 1));
    embers = { ep, el, eg, s: Array.from({ length: NE }, (_, i) => { es[i] = R(); return [R() * TAU, R(), 0.5 + R() * 0.8, (R() - 0.5) * 0.6]; }) };
    const EU = { uTime: TIME, uMap: { value: radT }, uH: { value: 600 } }, v2 = new THREE.Vector2();
    const em = new THREE.Points(eg, new THREE.ShaderMaterial({ uniforms: EU, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false,
      vertexShader: `attribute float aLife, aSeed; uniform float uTime, uH; varying vec3 vCol; varying float vA;
        void main() { vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mv;
          float l = aLife, fl = 0.62 + 0.38 * sin(uTime * (11.0 + aSeed * 19.0) + aSeed * 40.0) * sin(uTime * (5.0 + aSeed * 7.0) + aSeed * 13.0);
          vCol = mix(vec3(1.0, 0.86, 0.52), vec3(1.0, 0.42, 0.08), smoothstep(0.0, 0.35, l)); vCol = mix(vCol, vec3(0.62, 0.07, 0.02), smoothstep(0.35, 0.9, l));
          vA = smoothstep(0.0, 0.06, l) * (1.0 - smoothstep(0.55, 1.0, l)) * fl;
          float sz = (0.035 + aSeed * aSeed * 0.05) * (1.0 - 0.45 * l); gl_PointSize = max(1.5, sz * projectionMatrix[1][1] * uH * 0.5 / -mv.z); }`,
      fragmentShader: `uniform sampler2D uMap; varying vec3 vCol; varying float vA;
        void main() { float a = texture2D(uMap, gl_PointCoord).a; float core = a * a * a; gl_FragColor = vec4((vCol * a * 0.7 + mix(vCol, vec3(1.0), 0.35) * core * 0.6) * vA * 1.6, 1.0); }` }));
    em.onBeforeRender = (r) => { r.getDrawingBufferSize(v2); EU.uH.value = v2.y; };
    em.frustumCulled = false; camp.add(em); }
  // ---- 小木屋 ----
  const cab = new THREE.Group(); cab.position.set(CAB.x, 0, CAB.z); cab.rotation.y = CAB.ry; root.add(cab);
  { const C = cabinGeo(R), m = new THREE.Mesh(C.solid, mFlat); m.castShadow = m.receiveShadow = shadows; cab.add(m); castAll.push(m); cab.add(new THREE.Mesh(C.glass, mGlow)); cab.updateMatrixWorld(true);
    CF.cullHidden(m, { solids: C.sol.bind(m), reach: REACH });   // V0.3.13：疊在一起的木板、牆基、角柱互相包住的面（木屋地面壓平在 0，沒有埋進土的面）
    for (let r = 0; r < 3; r++) for (let k = 0; k < 4 - r; k++) logs.push(new THREE.Matrix4().multiplyMatrices(cab.matrixWorld, mat(-0.5 + k * 0.62 + r * 0.31, -0.1 + r * 0.5, -CAB.D / 2 - 0.5, Math.PI / 2, 0.45, 0.85, 0.85)));   // 柴堆（靠後牆）
    for (const o of C.glows) glows.push({ p: cab.localToWorld(o.l.clone()).toArray(), s: o.s, c: o.c, f: o.f }); for (const o of C.pools) { const w = cab.localToWorld(o.l.clone()); pools.push({ p: [w.x, 0.03, w.z], s: o.s, c: o.c }); }
    if (!mobile) { const l = new THREE.PointLight(0xffb060, 5, 10, 1.5); l.position.set(0, 2.4, CAB.D / 2 + 1.3); cab.add(l); cab.userData.light = l; } }
  // 柵欄：從木屋兩邊各往外排一段（跟舊版同一個位置公式）；兩格缺掉、一格歪倒
  // 2026-12-14：立柱往下延伸 0.5 m 埋進土裡（原本只埋 2.5 cm）；相鄰兩段共用立柱（原本交界處兩根柱只差 6 cm）→ 每段只帶左邊一根，
  //   一排的最後一段（右邊沒有下一段）另外補一根；木頭零件不扭曲（j＝0），柱頂斜切（防雨）
  { const L = [], K = Kit(R, L), PL = [], KP = Kit(R, PL); K.bx(0.14, 1.65, 0.14, PAL.woodD, { x: -1.05, y: 0.3, j: 0 }); K.cy(0, 0.1, 0.1, 4, PAL.woodD, { x: -1.05, y: 1.17, ry: Math.PI / 4, j: 0 });
    K.bx(2.2, 0.1, 0.08, PAL.wood, { y: 0.42, z: 0.09, rz: 0.03, j: 0 }); K.bx(2.2, 0.1, 0.08, PAL.wood, { y: 0.86, z: 0.09, rz: -0.035, j: 0 });
    KP.bx(0.14, 1.6, 0.14, PAL.woodD, { x: 1.05, y: 0.28, j: 0 }); KP.cy(0, 0.1, 0.1, 4, PAL.woodD, { x: 1.05, y: 1.12, ry: Math.PI / 4, j: 0 });
    const g = merge(L), mt = [], ends = [], cr = Math.cos(CAB.ry), sr = Math.sin(CAB.ry), has = i => i >= 0 && i < 12 && i !== 3 && i !== 9;
    for (let i = 0; i < 12; i++) { if (!has(i)) continue; const lx = (i < 6 ? -1 : 1) * (3.7 + (i % 6) * 2.1), lz = 1.2 + Math.sin(i * 1.7) * 0.25, x = CAB.x + lx * cr + lz * sr, z = CAB.z - lx * sr + lz * cr;
      const M4 = mat(x, gy(x, z), z, CAB.ry + Math.sin(i * 2.3) * 0.07, 1, 1, 1, i === 7 ? 0.5 : 0, Math.sin(i * 3.1) * 0.04); mt.push(M4);
      const nxt = i < 6 ? i - 1 : i + 1; if (!(i < 6 ? nxt >= 0 && has(nxt) : nxt < 12 && has(nxt))) ends.push(M4); }   // 本地 +x 那一邊沒有下一段 → 補右柱
    buried.push(inst(g, mFlat, mt, null, true), inst(merge(PL), mFlat, ends, null, true)); }
  // ---- 魂系地標（合併成一個模型一次畫完）：巨大斷劍、墓碑、殘牆、石拱、火盆、斷塔、插在地上的斷劍 ----
  const RU = [], RK = Kit(R, RU), EG = [], EK = Kit(R, EG), lights = [fireL], lampLs = [];
  const stoneFn = (x, y, z, nx, ny) => mul(mix3(PAL.stoneD, PAL.stone, hash3(x * 2, y * 2, z * 2)), (ny > 0.6 ? 1.15 : ny < -0.6 ? 0.55 : 1) * (y < 0.4 ? 0.7 : 1));
  const brazier = (x, z) => { const y = gm(x, z, 0.25) - 0.02; RK.cy(0.16, 0.24, 0.75, 5, PAL.stoneD, { x, y: y + 0.36, z, j: 0.03 }); RK.cy(0.5, 0.26, 0.34, 6, PAL.iron, { x, y: y + 0.88, z, j: 0.03, fn: (a, b, c, nx, ny) => mul(mix3(PAL.rust, PAL.iron, 0.5), ny > 0.5 ? 0.4 : 1) });
    EK.cy(0.42, 0.42, 0.06, 6, 0, { x, y: y + 1.04, z, j: 0.04, jt: 0.25, fn: () => C3(0xffb868) });
    glows.push({ p: [x, y + 1.3, z], s: 2.8, c: [1.1, 0.6, 0.26], f: 1.4 }); pools.push({ p: [x, 0.03, z], s: 7.5, c: [0.3, 0.17, 0.08], f: 1 }); };
  const grave = (x, z, ry, kind) => { const y = gm(x, z, 0.7) - 0.05, m = new THREE.Matrix4().compose(new V3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler((R() - 0.5) * 0.25, ry, (R() - 0.5) * 0.25)), new V3(1, 1, 1));
    if (kind === 0) { RK.bx(0.62, 0.85, 0.16, 0, { y: 0.36, m, j: 0.03, fn: stoneFn }); RK.cy(0.31, 0.31, 0.16, 5, 0, { rx: Math.PI / 2, y: 0.78, m, j: 0.02, fn: stoneFn }); }
    else if (kind === 1) { RK.bx(0.16, 1.15, 0.14, 0, { y: 0.5, m, j: 0.02, fn: stoneFn }); RK.bx(0.62, 0.15, 0.14, 0, { y: 0.78, x: 0.04, m, rz: 0.05, j: 0.02, fn: stoneFn }); }
    else { RK.bx(0.55, 0.5, 0.2, 0, { y: 0.18, m, rz: 0.12, j: 0.06, fn: stoneFn }); }   // 斷掉的墓碑
    RK.bx(0.8, 0.08, 1.2, PAL.dirt, { y: 0.0, z: 0.7, m, j: 0.04 }); };
  const smallSword = (x, z, ry, tilt) => { const y = gy(x, z), m = new THREE.Matrix4().compose(new V3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(tilt, ry, tilt * 0.6)), new V3(1, 1, 1));
    RK.bx(0.07, 0.75, 0.018, PAL.bladeF, { y: 0.3, m, j: 0.004 }); RK.bx(0.34, 0.05, 0.06, PAL.iron, { y: 0.69, m, j: 0.005 }); RK.cy(0.022, 0.022, 0.2, 4, PAL.woodD, { y: 0.82, m, j: 0 }); };
  // 後方：插在地上的巨大斷劍（劍尖朝下、劍身中段斷了一截躺在旁邊；刃口一條亮線）＋火盆＋墓碑群
  { const m = new THREE.Matrix4().compose(new V3(SWORD.x, gy(SWORD.x, SWORD.z) - 0.4, SWORD.z), new THREE.Quaternion().setFromEuler(new THREE.Euler(-0.1, 0.5, 0.17)), new V3(1.5, 1.5, 1.5));
    const fb = new FB(R, 0.06), w = 0.36, t = 0.09, Lb = 3.4, sec = (y, k) => [[-w * k, y, 0], [-w * 0.84 * k, y, t], [w * 0.84 * k, y, t], [w * k, y, 0], [w * 0.84 * k, y, -t], [-w * 0.84 * k, y, -t]].map(a => new V3(...a));
    const lo = sec(0, 0.82), md = sec(Lb * 0.5, 0.92), hi = sec(Lb, 1); md[3].x -= 0.2; md[2].x -= 0.1; md[4].x -= 0.1;   // 劍身中段右邊崩掉一大塊（缺口）
    for (const [A, B] of [[lo, md], [md, hi]]) for (let k = 0; k < 6; k++) { const k2 = (k + 1) % 6, edge = k === 0 || k === 2 || k === 3 || k === 5, cc = edge ? PAL.blade : PAL.bladeF, hint = new V3().addVectors(A[k], A[k2]).setY(0);
      fb.tri(A[k], A[k2], B[k2], cc, hint); fb.tri(A[k], B[k2], B[k], cc, hint); }
    const tip = new V3(0, -0.9, 0); for (let k = 0; k < 6; k++) fb.tri(lo[k], tip, lo[(k + 1) % 6], mul(PAL.iron, 0.8), new V3().addVectors(lo[k], lo[(k + 1) % 6]).setY(-0.3));
    for (let k = 1; k < 5; k++) fb.tri(hi[0], hi[k], hi[k + 1], mul(PAL.iron, 1.3), new V3(0, 1, 0));
    const blade = fb.geo(); blade.applyMatrix4(m); RU.push(blade);
    RK.bx(1.9, 0.2, 0.3, PAL.iron, { y: Lb + 0.1, m, j: 0.03, x: -0.12, rz: 0.04 }); RK.bx(0.5, 0.16, 0.26, PAL.rust, { y: Lb + 0.05, x: 0.95, rz: -0.5, m, j: 0.03 });   // 護手（一邊斷掉翹起）
    RK.cy(0.07, 0.08, 1.15, 5, PAL.woodD, { y: Lb + 0.78, m, j: 0.01 }); RK.cy(0.16, 0.16, 0.22, 6, PAL.iron, { y: Lb + 1.45, m, j: 0.02 });
    // 斷下來的那截劍身躺在地上
    const m2 = new THREE.Matrix4().compose(new V3(SWORD.x + 2.2, gm(SWORD.x + 2.2, SWORD.z + 1.8, 0.8) + 0.03, SWORD.z + 1.8), new THREE.Quaternion().setFromEuler(new THREE.Euler(Math.PI / 2 - 0.08, 0, 0.9)), new V3(1, 1, 1));
    RK.bx(0.62, 1.6, 0.14, PAL.blade, { m: m2, j: 0.04, fn: (x, y, z, nx, ny) => Math.abs(nx) > 0.5 ? PAL.blade : PAL.bladeF });
    brazier(BRZ_B.x, BRZ_B.z);
    [[-8.6, 16.6, 0.3, 0], [-9.4, 13.2, 0.1, 1], [-7.6, 18.8, -0.2, 2], [-3.8, 17.8, 0.4, 0], [5.0, 12.0, -0.3, 1], [6.4, 13.4, -0.1, 0], [4.6, 14.6, 0.2, 2]].forEach(([x, z, ry, k]) => grave(x, z, ry, k));
    smallSword(-5.0, 18.6, 0.6, 0.2); smallSword(6.0, 11.4, -0.4, -0.25); }
  // 左方：倒塌的石牆（上緣參差）＋石拱（拱頂斷了一半）＋掉在地上的石塊＋火盆＋墓碑
  { const blk = (x, y, z, w, h, d, ry) => RK.bx(w, h, d, 0, { x, y, z, ry, j: 0.05, fn: stoneFn });
    const wall = (z0, z1, x0, hMax, drop) => { const n = Math.round(Math.abs(z1 - z0) / 0.62); for (let i = 0; i < n; i++) { const z = z0 + (z1 - z0) * (i + 0.5) / n, t = i / (n - 1 || 1), x = x0 + Math.sin(i * 1.3) * 0.05, h = hMax * (drop ? 1 - 0.75 * t : 0.25 + 0.75 * t) * (0.7 + R() * 0.45), y0 = gm(x, z, 0.35);
        let y = -0.08; let r = 0; while (y < h) { const bh = 0.38 + R() * 0.14; blk(x + (R() - 0.5) * 0.06, y0 + y + bh / 2, z, 0.55, bh, 0.6 + (r % 2) * 0.05, (R() - 0.5) * 0.08); y += bh - 0.06; r++; } } };   // 2026-12-14：每塊往下壓 6 cm（角的亂數抖動 ±3 cm，原本會留縫懸空）；第一塊埋進土 8 cm
    wall(RUIN.z - 7, RUIN.z - 1.9, RUIN.x, 2.4, false); wall(RUIN.z + 1.9, RUIN.z + 6, RUIN.x + 0.3, 2.0, true);
    for (const dz of [-1.6, 1.6]) { const z = RUIN.z + dz, y0 = gm(RUIN.x, z, 0.45); for (let k = 0; k < (dz < 0 ? 7 : 5); k++) blk(RUIN.x, y0 + 0.22 + k * 0.5, z, 0.8, 0.56, 0.8, (R() - 0.5) * 0.1); }   // 拱腳：石塊 0.48→0.56 高（上下重疊 6 cm，原本每塊間 2 cm 縫）
    { const y0 = gy(RUIN.x, RUIN.z - 1.6) + 3.5; RK.bx(0.7, 0.5, 1.7, 0, { x: RUIN.x, y: y0 + 0.1, z: RUIN.z - 0.75, rx: -0.35, j: 0.06, fn: stoneFn }); }   // 拱頂（只剩一半，斜著）
    for (let i = 0; i < 9; i++) { const x = RUIN.x + 1.2 + R() * 2.6, z = RUIN.z - 5 + R() * 10; if (Math.abs(z - RUIN.z) < 1.2) continue; const s = 0.35 + R() * 0.3; RK.bx(s * 1.2, s * 0.8, s, 0, { x, y: gm(x, z, 0.6 * s) + s * 0.25, z, ry: R() * 3, rx: (R() - 0.5) * 0.5, rz: (R() - 0.5) * 0.5, j: 0.05, fn: stoneFn }); }
    brazier(BRZ_L.x, BRZ_L.z);
    [[-10.4, 6.4, 1.2, 0], [-9.2, 7.4, 1.6, 1], [-11.4, 7.8, 1.4, 2]].forEach(([x, z, ry, k]) => grave(x, z, ry, k));
    smallSword(-11.6, -4.2, 1.3, 0.3); }
  // 路邊的殘牆兩段（前方 20 公尺以外）
  for (const [x, z, n] of [[-5.6, -23, 4], [5.4, -35, 3]]) for (let i = 0; i < n; i++) { const zz = z + (i - n / 2) * 0.62, h = (0.5 + R() * 1.1) * (i === 0 || i === n - 1 ? 0.6 : 1); let y = -0.08; const y0 = gm(x, zz, 0.35); while (y < h) { const bh = 0.34 + R() * 0.12; RK.bx(0.5, bh, 0.6, 0, { x: x + (R() - 0.5) * 0.08, y: y0 + y + bh / 2, z: zz, ry: (R() - 0.5) * 0.1, j: 0.05, fn: stoneFn }); y += bh - 0.06; } }
  // 前方遠處：斷塔（六角、上緣崩壞），塔頂一扇暗暗的窗
  { const g = jit(new THREE.CylinderGeometry(1.75, 2.1, 9, 6, 3, true), 0.12), P = g.attributes.position; for (let i = 0; i < P.count; i++) if (P.getY(i) > 4) P.setY(i, P.getY(i) - hash3(P.getX(i) * 5, 2, P.getZ(i) * 5) * 3.2);
    g.translate(TOWER.x, gm(TOWER.x, TOWER.z, 2.1) + 4.3, TOWER.z); RU.push(facet(g, stoneFn, R, 0.12));
    for (let i = 0; i < 6; i++) { const a = R() * TAU, r = 2.6 + R() * 2, x = TOWER.x + Math.cos(a) * r, z = TOWER.z + Math.sin(a) * r, s = 0.5 + R() * 0.5; RK.bx(s * 1.3, s * 0.8, s, 0, { x, y: gm(x, z, 0.7 * s) + s * 0.25, z, ry: R() * 3, rz: (R() - 0.5) * 0.6, j: 0.06, fn: stoneFn }); }
    glows.push({ p: [TOWER.x + 1.2, gy(TOWER.x, TOWER.z) + 5.2, TOWER.z + 1.5], s: 1.4, c: [0.5, 0.3, 0.14], f: 0.4 }); }
  for (const b of BRZ_X) brazier(b.x, b.z);
  smallSword(-4.3, -14.5, 0.4, -0.2); smallSword(4.6, -27, -0.8, 0.25);
  { const sol = RK.solids(), m = add(new THREE.Mesh(merge(RU), mFlat), true); m.receiveShadow = shadows; recv.push(m); m.layers.enable(1); add(new THREE.Mesh(merge(EG), mGlow));
    CF.cullHidden(m, { ground: gy, solids: sol.bind(m), reach: REACH }); }   // V0.3.13：殘牆／拱腳一塊塊往下壓 6 cm、第一塊埋進土 8 cm → 埋在土裡、被上下左右石塊包住的面不建
  // ---- 路燈：沿著路每 14 公尺一盞、左右交錯；兩盞熄掉（歪）；燈罩發光＋光暈＋地上的光圈；桌機只給離起點最近的兩盞真的點光源 ----
  const lampY = LAMPS.map(L => gm(L.x, L.z, 0.2) - 0.02);   // 2026-12-14：路燈放在底座一圈最低的地面（原本一律 y＝0，坡地上懸空最多 9.8 cm）
  { const mt = [], gc = []; LAMPS.forEach((L, i) => { const ry = L.side > 0 ? Math.PI : 0, lit = lampLit[i], ly = lampY[i]; mt.push(mat(L.x, ly, L.z, ry, 1, 1, 1, lit ? 0 : 0.12, lit ? 0 : -0.08)); gc.push(col.setRGB(lit ? 1 : 0.06, lit ? 1 : 0.05, lit ? 1 : 0.05).clone()); if (!lit) return;
      const lx = L.x + Math.cos(ry) * LANTERN.x; glows.push({ p: [lx, LANTERN.y + ly, L.z], s: 1.5, c: [0.95, 0.6, 0.3], f: 1 }); pools.push({ p: [lx * 0.85, gy(lx * 0.85, L.z) + 0.03, L.z], s: 6.0, c: [0.26, 0.17, 0.09], f: 0.7 }); });
    buried.push(inst(lampGeo(R), mIron, mt, null, true)); inst(new THREE.BoxGeometry(0.15, 0.27, 0.15).translate(LANTERN.x, LANTERN.y, 0), mLampG, mt, gc);
    if (!mobile) for (const L of LAMPS.filter(l => Math.abs(l.z + 5) < 9)) { const ry = L.side > 0 ? Math.PI : 0, l = new THREE.PointLight(0xffa458, 4, 12, 1.6); l.position.set(L.x + Math.cos(ry) * LANTERN.x, LANTERN.y - 0.1 + lampY[LAMPS.indexOf(L)], L.z); root.add(l); lights.push(l); lampLs.push(l); } }
  if (cab.userData.light) lights.push(cab.userData.light);
  if (!mobile) for (const B of [BRZ_B, BRZ_L]) { const l = new THREE.PointLight(0xff8a3c, 3.2, 9, 1.6); l.position.set(B.x, gy(B.x, B.z) + 1.5, B.z); root.add(l); lights.push(l); }   // 後、左兩個火盆（只有桌機有真的光）
  glows.push({ p: [CAMP.x, 0.75, CAMP.z], s: 3.2, c: [0.55, 0.24, 0.08], f: 1.5 }); pools.push({ p: [CAMP.x, 0.03, CAMP.z], s: 9, c: [0.34, 0.16, 0.06], f: 1.2 });
  add(glowMesh(glows, false, fog, TIME)); add(glowMesh(pools, true, fog, TIME));
  // ---- 草葉（2026-12-14 使用者：草要一枝一枝、一片一片；vegetation_ground.md 第 5 節）----
  //   0～R1 公尺：葉片幾何（每叢 N 片窄長條、2×段數−1 個三角形，根暗尖亮、10～20% 枯葉、隨機彎曲傾斜）；R1～R2：十字草卡片（貼圖執行期畫，0 下載；低畫質沒有）；更遠只留地面顏色
  //   分布＝適合度：路中間踩實不長、路緣外 0～1 m 最茂密、雲杉樹冠下 ×0.15、石頭／樹樁／圓木旁 +50%、越遠越疏；營火、木屋、前方戰鬥區照舊不長
  //   畫質（SOFT.grass.levels）：低 500 叢×8 片×1 三角形（≈4k）、中 900×12×3、高 1600×20×5、極高 2600×30×7；每種叢型一個 InstancedMesh
  { const GL = SS.SOFT.grass.levels[DL], GS = SS.SOFT.grass;
    const inCab = (x, z) => { const dx = x - CAB.x, dz = z - CAB.z, lx = dx * Math.cos(CAB.ry) - dz * Math.sin(CAB.ry), lz = dx * Math.sin(CAB.ry) + dz * Math.cos(CAB.ry); return Math.abs(lx) < 3.3 && lz > -2.6 && lz < 3.6; };
    const ok = (x, z) => Math.abs(x) > pathW(z) - 0.3 && Math.hypot(x - CAMP.x, z - CAMP.z) > 3.4 && !inCab(x, z) && !combat(x, z);
    const cell = 6, tg = new Map(); for (const t of trees) { const k = `${Math.floor(t[0] / cell)},${Math.floor(t[1] / cell)}`; if (!tg.has(k)) tg.set(k, []); tg.get(k).push(t); }
    const canopy = (x, z) => { let a = 1; const ci = Math.floor(x / cell), cj = Math.floor(z / cell); for (let di = -1; di <= 1; di++) for (let dj = -1; dj <= 1; dj++) { const L = tg.get(`${ci + di},${cj + dj}`); if (L) for (const t of L) { const r = 2.6 * t[2], d = Math.hypot(x - t[0], z - t[1]); if (d < r) a *= 0.15 + 0.85 * (d / r) * (d / r); } } return a; };
    const props = [...rocksB, ...stumps, ...logs].map(m => [m.elements[12], m.elements[14]]);
    const suit = (x, z) => { if (!ok(x, z)) return 0; const e = Math.abs(x) - pathW(z); let s = e < 1.0 ? 1.6 : 1; s *= canopy(x, z); if (props.some(([px, pz]) => (px - x) ** 2 + (pz - z) ** 2 < 1.6)) s *= 1.5; return s; };
    const sample = (n, r0, r1, fall) => { const out = []; for (let t = 0; t < n * 14 && out.length < n; t++) { const r = Math.sqrt(r0 * r0 + R() * (r1 * r1 - r0 * r0)), a = R() * TAU, x = Math.cos(a) * r, z = Math.sin(a) * r;
      if (R() < suit(x, z) / 2.4 * (1 - fall * ((r - r0) / (r1 - r0 || 1)) ** 2)) out.push([x, z, Math.abs(x) - pathW(z) < 1.0]); } return out; };
    const base = new THREE.Color(...mul(mix3(PAL.grass, PAL.grassL, 0.6), 1.3)), dryCol = new THREE.Color(...mul(C3(0x6a5a3a), 0.75)), fogL = FOGC.clone();   // Color(hex) 已經是線性
    const KIND = [{ hMin: 0.18, hMax: 0.42, rMax: 0.08, leanMax: 0.6, dry: GS.dry, w: 0.45 }, { hMin: 0.30, hMax: 0.62, rMax: 0.1, leanMax: 0.5, dry: 0.1, w: 0.2 },
      { hMin: 0.08, hMax: 0.22, rMax: 0.06, leanMax: 0.65, dry: 0.1, w: 0.2 }, { hMin: 0.15, hMax: 0.38, rMax: 0.08, leanMax: 0.6, dry: 0.55, w: 0.15 }].slice(0, GL.kinds);
    if (GL.kinds === 2) KIND[1] = { hMin: 0.1, hMax: 0.28, rMax: 0.07, leanMax: 0.6, dry: 0.3, w: 0.45 };   // 低畫質：一般＋矮枯兩種
    const wsum = KIND.reduce((a, k) => a + k.w, 0), lists = KIND.map(() => [[], []]);
    for (const [x, z, edge] of sample(GL.clumps, 0, GL.R1, 0.45)) { let u = R() * wsum, kI = 0; if (edge && GL.kinds > 2 && R() < 0.35) kI = 1; else for (; kI < KIND.length - 1 && u > KIND[kI].w; kI++) u -= KIND[kI].w;
      const s = 0.8 + R() * 0.45; lists[kI][0].push(mat(x, gm(x, z, 0.1 * s), z, R() * TAU, s, s * (0.85 + R() * 0.3), s)); const v = 0.92 + R() * 0.16; lists[kI][1].push(col.setRGB(v * (0.98 + R() * 0.04), v, v * 0.96).clone()); }
    KIND.forEach((K, kI) => { const im = inst(SS.grassClumpGeo(R, { blades: GL.blades, segs: GL.segs, hMin: K.hMin, hMax: K.hMax, rMax: K.rMax, wRoot: GL.wRoot, leanMax: K.leanMax, dry: K.dry, base, dryCol, fog: fogL }), mGrass, lists[kI][0], lists[kI][1]); im.name = 'grassBlades'; });
    if (GL.cards) { const ct = SS.grassCardTex(GL.tex); texs.push(ct); const cm = SS.grassMaterial(M({ map: ct, alphaTest: 0.5, side: THREE.DoubleSide, roughness: 0.95 }), TIME, SUN, 0xffb07a, 0.38), cl = [], cc = [];
      for (const [x, z] of sample(GL.cards, GL.R1, GL.R2, 0.3)) { const s = 0.8 + R() * 0.5; cl.push(mat(x, gm(x, z, 0.3 * s), z, R() * TAU, s, s * (0.8 + R() * 0.4), s)); const v = 0.85 + R() * 0.2; cc.push(col.setRGB(v, v, v * 0.95).clone()); }
      const im = inst(SS.grassCardGeo(0.7, 0.38), cm, cl, cc); im.name = 'grassCards'; } }
  const rkS = inst(rockGeo(N, R, DL >= 3 ? 1 : 0), mFlat, rocksS, null, true), rkB = inst(rockGeo(N, R, DL >= 3 ? 2 : DL ? 1 : 0), mFlat, rocksB, null, true), logIM = inst(logGeo(R), mFlat, logs, null, true), stIM = inst(stumpGeo(R), mFlat, stumps, null, true);
  // V0.3.13：石頭底部、樹樁底面、柵欄柱腳、路燈底座底面埋在土裡 → 每個實例都埋著的三角形從共用幾何拿掉（共用幾何：要每一個實例都看不到才刪）
  for (const o of [rkS, rkB, logIM, stIM, ...buried]) CF.cullHidden(o, { ground: gy });
  // ---- 光：低角度的暖色夕陽（前方偏左）＋冷色天光（地色改偏冷，A §11）；陰影只給桌機、而且要 opts.shadows ----
  const hemi = new THREE.HemisphereLight(0x8496b8, 0x1e2026, 2.3), sun = new THREE.DirectionalLight(0xffb07a, 1.6); sun.position.copy(SUN).multiplyScalar(60); root.add(hemi, sun, sun.target); lights.push(hemi, sun);
  if (ANI) { const L = AC.SKY.forest.light; hemi.color.set(L.sky); hemi.groundColor.set(L.gnd); hemi.intensity = L.hemi; sun.color.set(L.sun); sun.intensity = L.sunI;
    // 硬邊陰影面片（使用者：「陰影也是需要有呈現出來的」）：樹、石頭、樹樁、圓木腳下各一片偏紫的六邊形，往背光方向拉長；一個 InstancedMesh（1 個 draw call）。
    //   夕陽太低（仰角 7°）真的影子會有 70 m 長 → 長度上限＝1.6×樹冠半徑＋0.25×高（風格化）；面片貼地、往下偏移深度避免閃
    const dir = new V3(-SUN.x, 0, -SUN.z).normalize(), yaw = Math.atan2(dir.x, dir.z), list = [], e = new THREE.Matrix4(), pos = new V3(), qq = new THREE.Quaternion(), ss = new V3(), up = new V3(0, 1, 0);
    // V0.3.12 稽核：原本用 list.length % 7 錯開高度 → 編號差 7 的倍數、又剛好重疊的兩片會在同一個高度（tests/scene-dump-v0312 量到低畫質 7 對）
    //   → 改成：高度從「地面＋3 mm」往上每次加 1.5 mm 試，直到跟每一片外接圓會重疊的面片（含上面已經放好的地上光圈 pools，glowMesh 會再錯開 (i%9)×1.7 mm）都差 ≥ 1.5 mm
    const placed = pools.map((o, i) => [o.p[0], o.p[2], o.s * 0.71, o.p[1] + (i % 9) * 0.0017]);
    const put = (x, z, len, wid) => { const cx = x + dir.x * len * 0.45, cz = z + dir.z * len * 0.45, rr = 0.5 * Math.max(wid, len), near = placed.filter(p => Math.hypot(p[0] - cx, p[1] - cz) < p[2] + rr);
      let gmax = gy(cx, cz); for (let k = 0; k < 6; k++) { const an = k * Math.PI / 3, lx = 0.5 * Math.cos(an) * wid, lz = 0.5 * Math.sin(an) * len, ca = Math.cos(yaw), sa = Math.sin(yaw); for (const f of [0.5, 1]) gmax = Math.max(gmax, gy(cx + (lx * ca + lz * sa) * f, cz + (-lx * sa + lz * ca) * f)); }
      let y = gmax + 0.003; while (near.some(p => Math.abs(p[3] - y) < 0.0015)) y += 0.0015;   /* V0.3.12：離地 3 cm 會被懸空檢查（> 5 mm 沒接觸）抓到 → 面片範圍內地面最高點＋3 mm（再低就會在別處跟平的地面三角形同高）、重疊的每片再錯開 1.5 mm */ placed.push([cx, cz, rr, y]);
      /* 使用者規則：面不能疊在同一個座標 → 重疊的面片高度錯開、跟地面離 3 mm（坡上會插進地面＝相交，可以） */ list.push(new THREE.Matrix4().compose(new V3(cx, y, cz), new THREE.Quaternion().setFromAxisAngle(up, yaw), new V3(wid, 1, len))); };
    for (const [x, z, k] of trees) put(x, z, (1.6 * 3.1 + 0.25 * 10) * k * 0.55, 3.1 * k * 0.55);
    for (const L2 of [rocksS, rocksB, logs, stumps]) for (const m of L2) { m.decompose(pos, qq, ss); const r = Math.max(ss.x, ss.z) * (L2 === logs ? 1.6 : 1); put(pos.x, pos.z, r * 2.2, r * 1.4); }
    const hg = new THREE.CircleGeometry(0.5, 6).rotateX(-Math.PI / 2);
    const hm = new THREE.MeshBasicMaterial({ color: AC.SKY.forest.shadow, transparent: true, opacity: 0.42, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
    const sh = new THREE.InstancedMesh(hg, hm, Math.max(1, list.length)); list.forEach((m, i) => sh.setMatrixAt(i, m)); sh.count = list.length; sh.computeBoundingSphere(); sh.name = 'acShadows'; sh.renderOrder = 1; root.add(sh); }
  // 2026-12-14 重點補光（vegetation_ground.md A4：森林裡人物／怪物 L*12 比地面 L*21 還暗）：從玩家背後低角度打的冷色天光，
  //   直立面（人物、怪物正面）吃到 cos(仰角)≈0.98、平的地面只吃 sin(仰角)≈0.18 → 重點變亮、背景幾乎不變；不用改 chars.js／glbmon.js
  { const F = SS.SOFT.forest.fill, fill = new THREE.DirectionalLight(F.color, F.intensity); fill.position.set(0, Math.sin(F.elev) * 60, Math.cos(F.elev) * 60); fill.name = 'fillLight'; root.add(fill); lights.push(fill); }
  const ready = Promise.resolve(0);   // 新版沒有照片貼圖要載
  if (shadows) { sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -40, right: 40, top: 40, bottom: -40, near: 1, far: 140 }); sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.03; sun.position.set(SUN.x * 60, SUN.y * 60, SUN.z * 60 - 10); sun.target.position.set(0, 0, -10);
    for (const o of castAll) o.castShadow = true; }
  // 「真實 3D 光影」可以隨時開關（主程式也要開 renderer.shadowMap）。小屋、圓木、地標標上 layer 1：營火、技能點光源的陰影只畫 layer 1，樹太多不畫
  for (const o of cab.children) o.layers.enable(1);
  logIM.layers.enable(1);
  const setShadows = (on) => { sun.castShadow = on; if (on) { sun.shadow.mapSize.set(mobile ? 1024 : 2048, mobile ? 1024 : 2048); Object.assign(sun.shadow.camera, { left: -40, right: 40, top: 40, bottom: -40, near: 1, far: 140 }); sun.shadow.camera.updateProjectionMatrix(); sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.03; sun.position.set(SUN.x * 60, SUN.y * 60, SUN.z * 60 - 10); sun.target.position.set(0, 0, -10); }
    fireL.castShadow = on && !mobile; fireL.shadow.needsUpdate = true;
    // 開光影時：夕陽加強、天光減一點 → 地上的影子對比看得出來（關掉時回到原本的亮度，整體亮度差不多）
    sun.intensity = on ? 2.4 : 1.6; hemi.intensity = on ? 2.05 : 2.3;
    for (const o of castAll) o.castShadow = on; for (const o of recv) o.receiveShadow = on; for (const o of cab.children) o.receiveShadow = on;
    root.traverse(o => { const ms = o.material ? (Array.isArray(o.material) ? o.material : [o.material]) : []; for (const m of ms) m.needsUpdate = true; }); };
  // ---- 每一格 ----
  let at = 0, fireSh = 0;
  const update = (dt = 1 / 60, t) => { at = t != null ? t : at + dt; TIME.value = at;
    fireL.intensity = 9 + Math.sin(at * 11) * 1.4 + Math.sin(at * 27.3) * 1.0 + Math.sin(at * 4.1) * 0.7; fireL.position.x = Math.sin(at * 7) * 0.07; fireL.position.z = Math.cos(at * 5.3) * 0.05;
    const E = embers; for (let i = 0; i < E.s.length; i++) { const e = E.s[i]; e[1] += dt * 0.3 * e[2]; if (e[1] > 1) e[1] -= 1; const r = 0.1 + e[1] * (0.5 + e[3]); E.ep[i * 3] = Math.cos(e[0] + e[1] * 5) * r; E.ep[i * 3 + 1] = 0.5 + e[1] * 3.6; E.ep[i * 3 + 2] = Math.sin(e[0] + e[1] * 5) * r; E.el[i] = e[1]; }
    E.eg.attributes.position.needsUpdate = true; E.eg.attributes.aLife.needsUpdate = true;
    for (const l of lampLs) { const x = l.position.x, z = l.position.z; l.intensity = 4 * (1 + 0.07 * Math.sin(at * 9 + x * 3.1 + z) + 0.05 * Math.sin(at * 23 + z * 1.7) + 0.05 * Math.sin(at * 2.3 + z * 0.7)); }   // 跟燈罩光暈（glowMesh）同一個公式 → 一起閃
    if (fireL.castShadow) { fireL.shadow.autoUpdate = false; if (++fireSh % 2 === 0) fireL.shadow.needsUpdate = true; } };
  update(0, 0);
  const dispose = () => { root.parent && root.parent.remove(root); const seen = new Set(); root.traverse(o => { if (o.geometry && !seen.has(o.geometry)) { seen.add(o.geometry); o.geometry.dispose(); } const ms = o.material ? (Array.isArray(o.material) ? o.material : [o.material]) : []; for (const m of ms) if (!seen.has(m)) { seen.add(m); m.dispose(); } if (o.dispose && o.isInstancedMesh) o.dispose(); }); texs.forEach(t => t.dispose()); };
  return { root, fog, background: FOGC.clone(), lights, layout: FOREST2_LAYOUT, update, dispose, ready, setShadows, sun,
    renderer: { toneMapping: THREE.NoToneMapping, toneMappingExposure: 1, outputColorSpace: THREE.SRGBColorSpace, shadowMapEnabled: shadows, shadowMapType: THREE.PCFSoftShadowMap }, sunDir: SUN.clone() };
}
