// fx3d/zombie.js — 殭屍模式（原型，2026-12-20）
// 使用者：「殭屍模式：在現代的城市裡面，有源源不斷的殭屍湧向你，你在車上（不斷倒退），殭屍在後面追，你的隨便的法術都能炸飛一群殭屍，
//   殭屍源源不斷，很多都擠成一團（在城市的街道上（直線））」
// 這個檔只管畫面與殭屍本身（城市街道、皮卡、殭屍群、炸飛物理）；進入方式、命中判定的座標換算、血量、計分畫面在 index.html（搜「殭屍模式」）。
//
// 座標（VR 森林同一套：VR.scene 的公尺，y 朝上）：玩家站在皮卡後斗、面向 -z（車尾）；車頭朝 +z。
//   車子「不動」，改成地面往 -z 流（速度 V）：街道區段往遠方流走、到盡頭再搬回車後（區段回收，不新建物件）。
//   殭屍在地面上往車子跑（地面速度 V＋追趕速度 gain）→ 在車子座標裡每秒靠近 gain 公尺。被炸飛的在空中飛、落地後跟著地面往後流、沉進地面消失。
// 效能：殭屍用 InstancedMesh（身體＋左腿＋右腿＋腳下影子＝4 次繪製，數量上限依畫質 110／170／260／320）；
//   街道 4 種區段樣式、每種一個合併好的模型，7 個區段共用（7 次繪製）；推擠用 0.8 公尺格子（只比鄰近 9 格）。
// 外觀：低多邊形動漫風 C（頂點色、兩階硬邊 toon、平面著色；牆有磚縫錯色、窗戶、店面雨棚），全部程式產生（還沒給使用者看過，原型）。
// 場景規則：面不共面（窗戶、標線、路緣都是插進牆面／地面的方塊）、物件不懸空（殭屍腳底貼地、路燈插進人行道）、遠處進霧變淡。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const SEG_L = 24, SEG_N = 7, ROAD_W = 5, WALK_W = 3.2, BLD_X = ROAD_W + WALK_W;   // 區段長、區段數、路半寬、人行道寬、建築正面 x
const BED_Y = 0.9, TAIL_Z = -1.15;   // 後斗地板高、車尾板外側
const CAP = [110, 170, 260, 320];   // 殭屍同時上限（畫質 低／中／高／極高）
const G = 18;   // 炸飛的重力（比真的大一點，飛得俐落）
const FOG = 0xd8bfae, SKY_TOP = 0x9f9cc8, SKY_MID = 0xd9b2b4, SKY_HOR = 0xe6c8b0;

function rng(seed) { let s = seed >>> 0; return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296; }
let _grad = null;
function gradMap() { if (_grad) return _grad; _grad = new THREE.DataTexture(new Uint8Array([70, 255]), 2, 1, THREE.RedFormat); _grad.minFilter = _grad.magFilter = THREE.NearestFilter; _grad.needsUpdate = true; return _grad; }
function toonMat(extra = {}) { const m = new THREE.MeshToonMaterial(Object.assign({ vertexColors: true, gradientMap: gradMap() }, extra)); m.flatShading = true; return m; }

// ---- 幾何累積器：全部是不共用頂點的三角形（每面平的）＋頂點色 ----
class Acc {
  constructor() { this.P = []; this.C = []; }
  // 方塊：中心 c、尺寸 s、顏色 col（或 fn(中心點, 法線) → 顏色）、可選旋轉 ry（繞 y）、rx；seg＝細分（磚縫、地磚用）；skip＝不要的面（'py'、'ny'…）
  box(c, s, col, o = {}) {
    const g = new THREE.BoxGeometry(s[0], s[1], s[2], o.seg ? o.seg[0] : 1, o.seg ? o.seg[1] : 1, o.seg ? o.seg[2] : 1).toNonIndexed();
    if (o.rx || o.ry || o.rz) g.applyMatrix4(new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(o.rx || 0, o.ry || 0, o.rz || 0, 'YXZ')));
    g.translate(c[0], c[1], c[2]); this.addGeo(g, col, o); g.dispose();
  }
  addGeo(g, col, o = {}) {
    const P = g.attributes.position, n = P.count, cc = new THREE.Color(), ctr = new THREE.Vector3(), a = new THREE.Vector3(), b = new THREE.Vector3(), nn = new THREE.Vector3();
    for (let i = 0; i < n; i += 3) {
      ctr.set(0, 0, 0); for (let k = 0; k < 3; k++) ctr.x += P.getX(i + k) / 3, ctr.y += P.getY(i + k) / 3, ctr.z += P.getZ(i + k) / 3;
      a.set(P.getX(i + 1) - P.getX(i), P.getY(i + 1) - P.getY(i), P.getZ(i + 1) - P.getZ(i)); b.set(P.getX(i + 2) - P.getX(i), P.getY(i + 2) - P.getY(i), P.getZ(i + 2) - P.getZ(i)); nn.crossVectors(a, b).normalize();
      if (o.skip && o.skip(nn)) continue;
      if (typeof col === 'function') cc.copy(col(ctr, nn)); else cc.set(col);
      if (o.jit) { const h = Math.abs(Math.sin(ctr.x * 12.99 + ctr.y * 78.23 + ctr.z * 37.71) * 43758.55) % 1, k = 1 + (h * 2 - 1) * o.jit; cc.multiplyScalar(k); }
      for (let k = 0; k < 3; k++) { this.P.push(P.getX(i + k), P.getY(i + k), P.getZ(i + k)); this.C.push(cc.r, cc.g, cc.b); }
    }
  }
  geo() { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(this.P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(this.C, 3)); g.computeVertexNormals(); g.computeBoundingSphere(); return g; }
}
const C3 = h => new THREE.Color(h);
const tone = (h, k) => new THREE.Color(h).multiplyScalar(k);
// 錯縫磚牆：照面中心算列（高 0.5）、行（寬 1.0，奇數列錯半格），每格三種深淺之一＝磚縫看得出來
const brick = (base, cw = 1.0, ch = 0.5) => (p, n) => { const row = Math.floor(p.y / ch), u = Math.abs(n.x) > 0.5 ? p.z : p.x, col = Math.floor((u + (row % 2 ? cw / 2 : 0)) / cw), h = Math.abs(Math.sin((row * 31 + col) * 12.9898) * 43758.5453) % 1; return tone(base, h < 0.33 ? 0.86 : h < 0.66 ? 1 : 1.07); };

// ---- 一個街道區段（local z：-L/2～L/2）----
function buildSegment(variant, qlv, seed) {
  const A = new Acc(), r = rng(seed), L = SEG_L, hz = L / 2, BW = qlv ? 1.0 : 1.5, BH = qlv ? 0.5 : 0.75;   // 磚格：低畫質大一號（面數少）
  // 路面：細分成 2 公尺一格、柏油深淺微差（只有頂面，下面沒有別的面跟它重疊）
  A.box([0, -0.15, 0], [ROAD_W * 2, 0.3, L], (p, n) => (n.y > 0.5 ? tone(0x5d5c68, 0.94 + (Math.abs(Math.sin(Math.floor(p.x / 2) * 7.1 + Math.floor(p.z / 2) * 3.3) * 999) % 1) * 0.1) : C3(0x45444e)), { seg: [5, 1, 12], skip: n => n.y < 0.5 });   // 只留頂面（側面、端面在地下，跟人行道、下一段不重疊）
  // 標線：插進路面的薄方塊（上面高出 1.2 公分、下面埋進路面）
  for (let z = -hz + 1; z < hz; z += 4) A.box([0, -0.004, z], [0.16, 0.032, 2], 0xe8d27a);   // 中線（黃虛線）
  for (const sx of [-1, 1]) A.box([sx * (ROAD_W - 0.35), -0.004, 0], [0.14, 0.032, L], 0xeeeeea);   // 路邊白線
  if (variant === 3) for (let x = -ROAD_W + 0.8; x < ROAD_W - 0.5; x += 1.1) A.box([x, -0.004, -4], [0.6, 0.032, 3.2], 0xf2f2ee);   // 斑馬線
  for (const sx of [-1, 1]) {
    // 人行道：比路高 15 公分；頂面 1.5 公尺地磚錯色；朝路的那一面＝路緣
    A.box([sx * (ROAD_W + WALK_W / 2), -0.025, 0], [WALK_W, 0.35, L], (p, n) => (n.y > 0.5 ? tone(0xb9ab9c, (Math.floor(p.x / 1.5) + Math.floor(p.z / 1.5)) % 2 ? 0.93 : 1.04) : C3(0x9c9187)), { seg: [2, 1, 16], skip: n => n.y < -0.5 || Math.abs(n.z) > 0.5 || n.x * sx > 0.5 });   // 不要底面、端面（跟下一段同一個平面）、外側面（被建築擋住）
    // 建築：一側 2～3 棟，正面 x 交錯（8.2／8.5），寬度互相重疊 0.2 公尺（相交，側面不共面）
    const widths = variant === 1 ? [10, 14] : variant === 2 ? [7, 9, 8] : variant === 3 ? [9, 6, 9] : [12, 12];
    let z0 = -hz; const pal = [0xc98f73, 0xb7a58a, 0x9fa6b5, 0xd2b48c, 0xa88c9c, 0x8ea39a];
    widths.forEach((w, k) => {
      const fx = BLD_X + (k === 0 ? 0 : k % 2 ? 0.3 : 0.55), dep = 7,   /* 正面 x：第一棟 8.2、之後 8.5／8.75 → 區段接縫兩邊的正面一定不同深度 */ h = 7 + Math.floor(r() * (qlv >= 2 ? 6 : 4)) * 3, base = pal[Math.floor(r() * pal.length)], cz = z0 + w / 2, x = sx * (fx + dep / 2);
      A.box([x, h / 2, cz], [dep, h, w + 0.2], brick(base, BW, BH), { seg: [Math.round(dep / BW), Math.round(h / BH), Math.round(w / BW)], skip: n => n.y < -0.5 || n.x * sx > 0.5 });   // 背面、底面看不到 → 不做
      A.box([x, h + 0.25, cz], [dep + 0.3, 0.5, w + 0.1], tone(base, 0.75));   // 頂上的女兒牆（插進牆頂）
      // 一樓店面：深色玻璃＋雨棚（斜的、插進牆面）＋招牌
      const shop = (k + variant) % 3 !== 2, wx = sx * (fx - 0.06);
      if (shop) { A.box([wx, 1.35, cz], [0.2, 2.3, w - 1.6], 0x3a4250); A.box([sx * (fx - 0.7), 2.85, cz], [1.5, 0.12, w - 1.2], [0xb84a3c, 0x3c7a6a, 0xd0a040, 0x5a6aa8][(k + variant * 2) % 4], { rz: sx * 0.28 });
        A.box([wx, 3.35, cz], [0.24, 0.6, Math.min(5, w - 2)], [0xe8e0c8, 0xf0c060, 0xd86050][(k * 7 + variant) % 3]); }
      else { A.box([wx, 1.1, cz - w / 4], [0.22, 2.2, 1.4], 0x5a4030); A.box([wx, 1.1, cz - w / 4], [0.26, 2.4, 1.6], 0x806a58, { skip: n => n.x * sx < -0.5 }); }   /* 門框不要朝路那一面 → 看得到門 */   // 住宅門（門框比門大、只露正面以外的邊）
      // 窗戶：每層一排，窗框插進牆面 6 公分、玻璃再凸 2 公分（兩個面不同深度，不共面）；低畫質不做窗框
      for (let y = 4.6; y < h - 1; y += 3) for (let zz = z0 + 1.4; zz < z0 + w - 1; zz += 2.2) {
        if (qlv >= 1) A.box([sx * (fx - 0.03), y, zz], [0.18, 1.6, 1.25], tone(base, 0.62));
        const lit = r() < 0.12, broke = r() < 0.15;
        A.box([sx * (fx - 0.05), y, zz], [0.18, 1.35, 1.0], lit ? 0xf3d48a : broke ? 0x222630 : 0x52627a);
      }
      z0 += w;
    });
    // 路燈：燈桿插進人行道、手臂伸向路、燈頭
    const lz = sx * 5 - 2 + (variant % 2) * 3;
    A.box([sx * (ROAD_W + 0.45), 2.6, lz], [0.14, 5.5, 0.14], 0x4a4e58); A.box([sx * (ROAD_W - 0.2), 5.25, lz], [1.4, 0.1, 0.1], 0x4a4e58); A.box([sx * (ROAD_W - 0.85), 5.15, lz], [0.4, 0.16, 0.26], 0xf0e0b0);   // 燈頭插進手臂
    // 消防栓、垃圾桶（底部埋進人行道 2 公分）
    if (qlv >= 1 || variant % 2) { A.box([sx * (ROAD_W + 0.6), 0.43, lz + 6], [0.26, 0.6, 0.26], 0xc8403a); A.box([sx * (ROAD_W + 0.6), 0.78, lz + 6], [0.34, 0.12, 0.34], 0xa83630); }
    A.box([sx * (BLD_X - 0.6), 0.58, -lz + 3], [0.6, 0.9, 0.6], 0x4e6a50, { jit: 0.05 });   // 垃圾桶（底部埋進人行道 2 公分）
  }
  // 停在路邊的廢棄車（每個區段 0～1 台，靠路邊白線外）
  if (variant !== 3) { const sx = variant % 2 ? 1 : -1, cz = variant === 2 ? 6 : -5, col = [0x6d8fb0, 0xd0c8b8, 0x8a5a48][variant % 3];
    A.box([sx * 4.25, 0.62, cz], [1.75, 0.75, 4.2], col); A.box([sx * 4.25, 1.22, cz + 0.2], [1.6, 0.55, 2.3], tone(col, 0.9)); A.box([sx * 4.25, 1.22, cz + 0.2], [1.64, 0.4, 2.0], 0x3a4454);   // 車窗＝比車頂寬一點的深色帶（相交）
    for (const wz of [-1.35, 1.35]) for (const wx of [-0.8, 0.8]) A.box([sx * 4.25 + wx, 0.31, cz + wz], [0.3, 0.66, 0.66], 0x24242a); }   // 輪子底部埋進路面 2 公分
  return A.geo();
}

// ---- 殭屍（原點＝腳底，面向 +z；身高約 1.7 公尺）----
//   身體（軀幹前傾、頭歪、雙手往前伸＝肩膀屈曲約 80°，在真實關節範圍內）一個模型；兩條腿各一個（原點在髖關節，往下長），走路時繞 x 擺
function zombieGeo() {
  const B = new Acc(), skin = 0x93a87a, shirt = 0x7a8aa0, dark = 0x4a4f5a, hair = 0x2e2a28;
  B.box([0, 1.2, 0.03], [0.44, 0.62, 0.25], (p, n) => (p.y < 1.0 ? C3(0x5a5048) : tone(shirt, p.x > 0.1 && p.y > 1.3 ? 0.7 : 1)), { rx: 0.22 });   // 軀幹（前傾 13°；腰帶深色、左胸一塊破洞較深）
  B.box([0, 0.92, 0], [0.4, 0.14, 0.24], dark);   // 腰（接腿）
  B.box([0, 1.56, 0.12], [0.12, 0.14, 0.12], skin);   // 脖子
  const HC = [0.02, 1.71, 0.17], HR = 0.18, rot = (ox, oy) => [HC[0] + ox * Math.cos(HR) - oy * Math.sin(HR), HC[1] + ox * Math.sin(HR) + oy * Math.cos(HR)];   // 頭歪 10°（繞 z）：頭上的零件跟著轉
  B.box(HC, [0.23, 0.26, 0.24], skin, { rz: HR });   // 頭
  { const [x, y] = rot(0, 0.11); B.box([x, y, HC[2] - 0.01], [0.25, 0.08, 0.26], hair, { rz: HR }); }   // 頭髮（插進頭頂、比頭大一圈）
  for (const ex of [-0.055, 0.055]) { const [x, y] = rot(ex, 0.02); B.box([x, y, HC[2] + 0.12], [0.05, 0.035, 0.03], 0xd23a2a, { rz: HR }); }   // 眼睛（暗紅、一半插進臉）
  for (const sx of [-1, 1]) {
    B.box([sx * 0.27, 1.38, 0.3], [0.12, 0.12, 0.5], sx < 0 ? shirt : tone(shirt, 0.9), { rx: 0.12 });   // 上臂＋前臂往前伸（略往下 7°）
    B.box([sx * 0.27, 1.33, 0.62], [0.1, 0.1, 0.2], skin, { rx: 0.18 });   // 手
  }
  const Lg = new Acc();
  Lg.box([0, -0.42, 0], [0.16, 0.8, 0.18], 0x3e4658);   // 褲管
  Lg.box([0, -0.86, 0.05], [0.17, 0.1, 0.28], 0x2a2420);   // 鞋（底面在 -0.91 → 擺到 y＝0.88 時腳底稍微插進地面 3 公分）
  return { body: B.geo(), leg: Lg.geo() };
}

// ---- 皮卡（玩家站在後斗；車頭 +z）----
function truckGeo() {
  const A = new Acc(), red = 0xb4503e, dk = 0x2a2a30, chrome = 0xb8bcc4;
  A.box([0, 0.82, -0.15], [1.9, 0.16, 2.0], (p, n) => (n.y > 0.5 ? tone(0x6a6660, Math.floor((p.x + 1) / 0.19) % 2 ? 0.9 : 1.05) : tone(red, 0.8)), { seg: [10, 1, 1] });   // 後斗地板（防滑條紋）
  for (const sx of [-1, 1]) A.box([sx * 0.9, 1.13, -0.15], [0.12, 0.62, 2.0], red);   // 側板（插進地板）
  A.box([0, 1.08, TAIL_Z + 0.06], [1.92, 0.64, 0.1], red);   // 車尾板
  A.box([0, 1.36, TAIL_Z + 0.06], [1.94, 0.05, 0.13], tone(red, 0.7));   // 車尾板上緣
  for (const sx of [-1, 1]) A.box([sx * 0.88, 1.12, TAIL_Z + 0.02], [0.16, 0.3, 0.06], 0xe03028);   // 尾燈（插進側板）
  A.box([0, 0.55, TAIL_Z - 0.06], [2.0, 0.2, 0.18], chrome);   // 後保險桿
  A.box([0, 0.55, 1.575], [1.96, 0.5, 5.45], tone(red, 0.85), { skip: n => n.y < -0.5 });   // 車身下半（車尾 -1.15 到車頭 4.3；後斗地板、保險桿插在裡面）
  A.box([0, 1.6, 1.8], [1.92, 1.25, 1.9], red);   // 駕駛室
  A.box([0, 1.82, 0.84], [1.6, 0.55, 0.06], 0x3a4454);   // 後窗（凸出駕駛室背面 2 公分）
  for (const sx of [-1, 1]) A.box([sx * 0.95, 1.85, 1.8], [0.06, 0.5, 1.5], 0x3a4454);   // 側窗
  A.box([0, 1.05, 3.4], [1.9, 0.5, 1.8], red);   // 引擎蓋
  A.box([0, 0.02, 0.9], [2.3, 0.02, 6.4], 0x2a2620);   // 車底陰影（只高出地面 1 公分、在路面標線之上；用暗色方塊代替即時陰影）
  const W = new Acc();
  for (const z of [-0.55, 3.0]) for (const sx of [-1, 1]) { const g = new THREE.CylinderGeometry(0.42, 0.42, 0.3, 10).toNonIndexed(); g.rotateZ(Math.PI / 2); g.translate(sx * 0.92, 0, z); W.addGeo(g, (p, n) => (Math.abs(n.x) > 0.5 ? C3(0x6a6a70) : C3(dk))); g.dispose(); }
  return { body: A.geo(), wheels: W.geo() };
}

export function createZombieWorld(scene, opt = {}) {
  const qlv = Math.max(0, Math.min(3, opt.qlv ?? 0)), cap = opt.cap || CAP[qlv];
  const root = new THREE.Group(); root.name = 'zombieWorld'; scene.add(root);
  const mat = toonMat();
  // 燈：暖色斜陽＋偏紫的天光（動漫 C 的配色）；只在殭屍模式的 root 底下（森林那組燈藏起來）
  root.add(new THREE.HemisphereLight(0xd8c8f0, 0x6a5878, 1.3));
  const sun = new THREE.DirectionalLight(0xffd0a0, 2.0); sun.position.set(-6, 10, -4); root.add(sun);
  // 天空：頂點色漸層半球（跟著鏡頭、不吃霧）
  { const g = new THREE.SphereGeometry(1, 20, 12), P = g.attributes.position, col = new Float32Array(P.count * 3), a = new THREE.Color(), top = C3(SKY_TOP), mid = C3(SKY_MID), hor = C3(SKY_HOR);
    for (let i = 0; i < P.count; i++) { const y = P.getY(i); if (y <= 0) a.copy(hor); else if (y < 0.3) a.copy(hor).lerp(mid, y / 0.3); else a.copy(mid).lerp(top, Math.min(1, (y - 0.3) / 0.6)); col.set([a.r, a.g, a.b], i * 3); }
    g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    const dome = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide, fog: false, depthWrite: false, depthTest: false }));
    dome.frustumCulled = false; dome.renderOrder = -1000; dome.name = 'zbSky';
    dome.onBeforeRender = (r, s, cam) => { dome.position.setFromMatrixPosition(cam.matrixWorld); dome.scale.setScalar((cam.far || 100) * 0.9); dome.updateMatrixWorld(); };
    root.add(dome); }
  // 街道區段：4 種樣式各一個模型，7 個區段輪流用
  const segGeo = [0, 1, 2, 3].map(v => buildSegment(v, qlv, 101 + v * 977)), segs = [];
  for (let i = 0; i < SEG_N; i++) { const m = new THREE.Mesh(segGeo[(i * 3 + 1) % 4], mat); m.position.z = SEG_L - i * SEG_L; m.matrixAutoUpdate = true; root.add(m); segs.push(m); }
  // 皮卡
  const tg = truckGeo(), truck = new THREE.Mesh(tg.body, mat), wheels = new THREE.Mesh(tg.wheels, mat); truck.name = 'zbTruck'; root.add(truck);
  wheels.position.y = 0.42; root.add(wheels);
  // 殭屍
  const zg = zombieGeo(), mkIM = (g, m) => { const im = new THREE.InstancedMesh(g, m, cap); im.count = 0; im.frustumCulled = false; im.instanceMatrix.setUsage(THREE.DynamicDrawUsage); root.add(im); return im; };
  const imB = mkIM(zg.body, mat), imL = mkIM(zg.leg, mat), imR = mkIM(zg.leg, mat);
  const shMat = new THREE.MeshBasicMaterial({ color: 0x1a1218, transparent: true, opacity: 0.32, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  const imS = mkIM(new THREE.CircleGeometry(0.34, 10).rotateX(-Math.PI / 2), shMat); imS.renderOrder = 1;
  const tints = [[1, 1, 1], [1, 0.82, 0.78], [0.8, 0.9, 1.05], [0.92, 1.02, 0.86], [0.9, 0.8, 0.95], [1.05, 0.95, 0.8], [0.75, 0.78, 0.8]].map(t => new THREE.Color(t[0], t[1], t[2]));
  const col0 = new THREE.Color(1, 1, 1); for (const im of [imB, imL, imR]) { for (let i = 0; i < cap; i++) im.setColorAt(i, col0); }
  // 每隻殭屍的狀態（陣列，不新建物件）：st 0 空、1 追、2 飛、3 倒地
  const N = cap, st = new Uint8Array(N), X = new Float32Array(N), Y = new Float32Array(N), Z = new Float32Array(N), VX = new Float32Array(N), VY = new Float32Array(N), VZ = new Float32Array(N),
    YAW = new Float32Array(N), RX = new Float32Array(N), RZ = new Float32Array(N), WX = new Float32Array(N), WZ = new Float32Array(N), T = new Float32Array(N), PH = new Float32Array(N), GAIN = new Float32Array(N), SC = new Float32Array(N), TI = new Uint8Array(N);
  const S = { V: 4.5, t: 0, dist: 0, spawnAcc: 0, alive: 0, launched: 0, grabs: 0, free: [] };
  for (let i = N - 1; i >= 0; i--) S.free.push(i);
  const m4 = new THREE.Matrix4(), m4b = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), p = new THREE.Vector3(), s = new THREE.Vector3(), hip = new THREE.Matrix4(), cTmp = new THREE.Color();
  const R = Math.random;
  function spawn(x, z, gain) {
    const i = S.free.pop(); if (i === undefined) return -1;
    st[i] = 1; X[i] = x; Y[i] = 0; Z[i] = z; VX[i] = VY[i] = VZ[i] = 0; YAW[i] = 0; RX[i] = RZ[i] = 0; T[i] = 0; PH[i] = R() * 6.28; GAIN[i] = gain; SC[i] = 0.9 + R() * 0.18; TI[i] = Math.floor(R() * tints.length); S.alive++; return i;
  }
  function kill(i) { if (!st[i]) return; st[i] = 0; S.free.push(i); S.alive--; }
  // 炸飛：從 (cx, cz) 往外（沒給中心＝往遠離車子的方向）＋往上；power 0～1.5
  function launch(i, cx, cz, power = 1) {
    if (st[i] !== 1) return false;
    let dx = X[i] - (cx ?? X[i] * 0.3), dz = Z[i] - (cz ?? 2); const d = Math.hypot(dx, dz) || 1; dx /= d; dz /= d;
    const k = 0.7 + 0.5 * Math.min(1.5, power), h = (3.5 + R() * 5) * k;
    st[i] = 2; T[i] = 0; VX[i] = dx * h + (R() - 0.5) * 2; VZ[i] = dz * h + GAIN[i] * 0.3 - S.V * 0.15; VY[i] = (6 + R() * 5) * k; WX[i] = (R() < 0.5 ? -1 : 1) * (5 + R() * 8); WZ[i] = (R() - 0.5) * 10; Y[i] = Math.max(Y[i], 0.05);
    S.launched++; return true;
  }
  function knockOff(i) {   // 抓到車尾後被甩下車（不算分）
    if (st[i] !== 1) return; st[i] = 2; T[i] = 0; VX[i] = (R() - 0.5) * 3; VZ[i] = -3 - R() * 2; VY[i] = 3 + R() * 2; WX[i] = -4 - R() * 4; WZ[i] = (R() - 0.5) * 4; Y[i] = 0.05;
  }
  // 推擠：0.8 公尺格子
  const CELL = 0.8, grid = new Map(); const key = (cx, cz) => cx * 4096 + cz;
  function separate(dt) {
    grid.clear();
    for (let i = 0; i < N; i++) if (st[i] === 1) { const k = key(Math.floor(X[i] / CELL) + 2048, Math.floor(Z[i] / CELL) + 2048); let a = grid.get(k); if (!a) grid.set(k, a = []); a.push(i); }
    const RR = 0.58, push = Math.min(1, dt * 12);
    for (let i = 0; i < N; i++) { if (st[i] !== 1) continue; const gx = Math.floor(X[i] / CELL) + 2048, gz = Math.floor(Z[i] / CELL) + 2048;
      for (let ox = -1; ox <= 1; ox++) for (let oz = -1; oz <= 1; oz++) { const a = grid.get(key(gx + ox, gz + oz)); if (!a) continue;
        for (const j of a) { if (j <= i) continue; const dx = X[j] - X[i], dz = Z[j] - Z[i], d2 = dx * dx + dz * dz, rr = RR * (SC[i] + SC[j]) * 0.5; if (d2 >= rr * rr || d2 < 1e-8) continue;
          const d = Math.sqrt(d2), o = (rr - d) * 0.5 * push, ux = dx / d, uz = dz / d; X[i] -= ux * o; Z[i] -= uz * o * 0.6; X[j] += ux * o; Z[j] += uz * o * 0.6; } } }   // z 方向推得少一點：前後擠成一團、往兩側散開
  }
  let hurtCd = 0;
  // ctx：{ px, pz（玩家在後斗的位置）, onGrab(n), spawnOn }
  function tick(dt, ctx = {}) {
    dt = Math.min(dt, 0.1); S.t += dt; S.dist += S.V * dt; hurtCd -= dt;
    // 街道往後流、到盡頭搬回車後（不新建物件）
    for (const m of segs) { m.position.z -= S.V * dt; if (m.position.z < SEG_L - SEG_N * SEG_L) m.position.z += SEG_N * SEG_L; }
    // 出生：越久越多、越快；一群一群從霧裡跑出來
    if (ctx.spawnOn !== false) {
      const rate = Math.min(18, 3.5 + S.t * 0.15);   // 每秒幾隻（開場 3.5、20 秒 6.5、1 分鐘 12.5；同時在場的上限看畫質）
      S.spawnAcc += rate * dt;
      while (S.spawnAcc >= 1) { const n = Math.min(Math.floor(S.spawnAcc), 6 + Math.floor(R() * 14)); S.spawnAcc -= n; const cx = (R() * 2 - 1) * 2.6, cz = -48 - R() * 14;
        for (let k = 0; k < n; k++) spawn(Math.max(-3.8, Math.min(3.8, cx + (R() * 2 - 1) * 1.6)), cz - R() * 4, Math.min(6.5, 2.3 + R() * 1.4 + S.t * 0.025)); }
    }
    const tx = Math.max(-0.7, Math.min(0.7, ctx.px || 0)), grabZ = TAIL_Z - 0.25; let grab = 0;
    for (let i = 0; i < N; i++) {
      const s0 = st[i]; if (!s0) continue; T[i] += dt;
      if (s0 === 1) {   // 追車：朝車尾跑（車子座標裡每秒靠近 GAIN）
        const dx = tx - X[i], dz = grabZ - Z[i], d = Math.hypot(dx, dz) || 1, g = GAIN[i];
        X[i] += dx / d * g * dt * 0.9; Z[i] += Math.max(0.4, dz / d) * g * dt; YAW[i] = Math.atan2(dx, dz); PH[i] += (S.V + g) * dt * 2.2;
        X[i] = Math.max(-4.4, Math.min(4.4, X[i]));
        if (Z[i] >= grabZ) { grab++; knockOff(i); }
      } else if (s0 === 2) {   // 飛：拋物線＋翻滾；車子座標裡地面往 -z 流，空中的不受地面影響（保留原本的地面速度＝跟車子的相對速度不變）
        VY[i] -= G * dt; X[i] += VX[i] * dt; Y[i] += VY[i] * dt; Z[i] += VZ[i] * dt; RX[i] += WX[i] * dt; RZ[i] += WZ[i] * dt; PH[i] += dt * 14;
        if (Math.abs(X[i]) > BLD_X - 0.4) { X[i] = Math.sign(X[i]) * (BLD_X - 0.4); VX[i] *= -0.4; }   // 撞到建築彈回來
        if (Y[i] <= 0 && VY[i] < 0) { st[i] = 3; T[i] = 0; Y[i] = 0; RX[i] = -Math.PI / 2; RZ[i] = (R() - 0.5) * 0.6; }   // 落地：仰躺（臉朝上、頭朝遠方、雙手朝天）
        if (T[i] > 4 || Z[i] < -150) kill(i);
      } else if (s0 === 3) {   // 倒地：跟著地面往後流，0.7 秒後沉進地面消失
        Z[i] -= S.V * dt; if (T[i] > 0.7) Y[i] -= dt * 0.9; if (T[i] > 1.4 || Z[i] < -150) kill(i);
      }
    }
    if (grab && ctx.onGrab) {   // 被抓到：車尾附近的整群一起被甩開（不然一群一起到會連續扣光）
      for (let i = 0; i < N; i++) if (st[i] === 1 && Z[i] > grabZ - 2.2) knockOff(i);
      S.grabs += grab; if (hurtCd <= 0) { hurtCd = 0.6; ctx.onGrab(grab); }
    }
    separate(dt);
    draw();
  }
  function draw() {
    let j = 0;
    for (let i = 0; i < N; i++) {
      const s0 = st[i]; if (!s0) continue;
      const sc = SC[i], ph = PH[i], walk = s0 === 1;
      const bob = walk ? Math.abs(Math.sin(ph)) * 0.06 : 0;
      if (walk) e.set(0.1, YAW[i] + Math.sin(ph * 0.5) * 0.12, Math.sin(ph * 0.5) * 0.09, 'YXZ'); else e.set(RX[i], YAW[i], RZ[i], 'YXZ');
      q.setFromEuler(e); p.set(X[i], Y[i] + bob + (s0 === 3 ? 0.12 * sc : 0), Z[i]); s.set(sc, sc, sc); m4.compose(p, q, s);
      if (s0 === 2) { m4.multiply(m4b.makeTranslation(0, -0.9, 0)); m4.premultiply(m4b.makeTranslation(0, 0.9 * sc, 0)); }   // 飛的時候繞身體中心（離地 0.9）轉，不是繞腳底
      imB.setMatrixAt(j, m4);
      const sw = walk ? Math.sin(ph) * 0.55 : s0 === 2 ? Math.sin(ph) * 0.9 : 0.2;
      hip.makeRotationX(sw); hip.setPosition(-0.1, 0.88, 0); m4b.multiplyMatrices(m4, hip); imL.setMatrixAt(j, m4b);
      hip.makeRotationX(-sw); hip.setPosition(0.1, 0.88, 0); m4b.multiplyMatrices(m4, hip); imR.setMatrixAt(j, m4b);
      const hs = s0 === 2 ? Math.max(0.3, 1 - Y[i] * 0.12) : s0 === 3 ? Math.max(0, 1 - T[i]) : 1;
      m4b.makeScale(hs * sc * (s0 === 3 ? 1.6 : 1), 1, hs * sc * (s0 === 3 ? 2.4 : 1)); m4b.setPosition(X[i], 0.02, Z[i]); imS.setMatrixAt(j, m4b);
      cTmp.copy(tints[TI[i]]); imB.setColorAt(j, cTmp); imL.setColorAt(j, cTmp); imR.setColorAt(j, cTmp);
      j++;
    }
    for (const im of [imB, imL, imR, imS]) { im.count = j; im.instanceMatrix.needsUpdate = true; if (im.instanceColor) im.instanceColor.needsUpdate = true; }
  }
  // 命中：fn(x, y, z) → 0（沒打到）～1（正中）；y 是身體中心（離地 1 公尺）。回傳炸飛幾隻
  function hit(fn, cx, cz, power = 1) { let n = 0; for (let i = 0; i < N; i++) { if (st[i] !== 1) continue; const k = fn(X[i], 1.0 * SC[i], Z[i]); if (k > 0 && launch(i, cx, cz, power * k)) n++; } return n; }
  function any(fn) { for (let i = 0; i < N; i++) if (st[i] === 1 && fn(X[i], 1.0 * SC[i], Z[i]) > 0) return true; return false; }
  // 離 (x, z) 最近的 n 隻（追車中的）：[{ i, x, z, d }]
  function nearest(n, x, z) { const out = []; for (let i = 0; i < N; i++) if (st[i] === 1) out.push({ i, x: X[i], z: Z[i], d: Math.hypot(X[i] - x, Z[i] - z) }); out.sort((a, b) => a.d - b.d); return out.slice(0, n); }
  function reset() { for (let i = 0; i < N; i++) if (st[i]) kill(i); S.t = 0; S.dist = 0; S.spawnAcc = 0; S.launched = 0; S.grabs = 0; hurtCd = 0; for (let i = 0; i < SEG_N; i++) segs[i].position.z = SEG_L - i * SEG_L; draw(); }
  function stats() { let w = 0, f = 0, d = 0; for (let i = 0; i < N; i++) { if (st[i] === 1) w++; else if (st[i] === 2) f++; else if (st[i] === 3) d++; } let objs = 0; root.traverse(() => objs++); return { alive: S.alive, walk: w, fly: f, down: d, cap: N, t: +S.t.toFixed(2), dist: +S.dist.toFixed(1), launched: S.launched, grabs: S.grabs, objs, segZ: segs.map(m => +m.position.z.toFixed(1)) }; }
  function dispose() { scene.remove(root); for (const g of segGeo) g.dispose(); tg.body.dispose(); tg.wheels.dispose(); zg.body.dispose(); zg.leg.dispose(); for (const im of [imB, imL, imR, imS]) im.dispose(); mat.dispose(); shMat.dispose(); }
  const fog = new THREE.Fog(FOG, 24, 100), background = new THREE.Color(FOG);
  // 測試、截圖用：直接放一群在指定位置
  function crowd(n, cx, cz, spread = 2.5) { let k = 0; for (; k < n; k++) if (spawn(Math.max(-4, Math.min(4, cx + (R() * 2 - 1) * spread)), cz + (R() * 2 - 1) * spread, 2.5 + R()) < 0) break; draw(); return k; }
  return { root, tick, hit, any, nearest, reset, stats, dispose, crowd, launch, fog, background, bedY: BED_Y, tailZ: TAIL_Z, S, setSpeed: v => { S.V = v; }, _a: { st, X, Y, Z } };   // _a：測試用（直接看陣列）
}
