// fx3d/zombie.js — 殭屍模式（原型，2026-12-20）
// 使用者：「殭屍模式：在現代的城市裡面，有源源不斷的殭屍湧向你，你在車上（不斷倒退），殭屍在後面追，你的隨便的法術都能炸飛一群殭屍，
//   殭屍源源不斷，很多都擠成一團（在城市的街道上（直線））」
// 這個檔只管畫面與殭屍本身（城市街道、皮卡、殭屍群、炸飛物理）；進入方式、命中判定的座標換算、血量、計分畫面在 index.html（搜「殭屍模式」）。
//
// 座標（VR 森林同一套：VR.scene 的公尺，y 朝上）：玩家站在皮卡後斗、面向 -z（車尾）；車頭朝 +z。
//   車子「不動」，改成地面往 -z 流（速度 V）：街道區段往遠方流走、到盡頭再搬回車後（區段回收，不新建物件）。
//   殭屍在地面上往車子跑（地面速度 V＋追趕速度 gain）→ 在車子座標裡每秒靠近 gain 公尺。被炸飛的在空中飛、落地後跟著地面往後流、沉進地面消失。
// 效能：殭屍用 InstancedMesh（身體＋雙腿合成一個模型、擺腿在頂點著色器＋腳下影子＝整群 2 次繪製，數量上限依畫質 300／500／800／1100，見 CAP）；
//   街道 4 種區段樣式、每種一個合併好的模型，7 個區段共用（7 次繪製）；推擠用 0.8 公尺格子（只比鄰近 9 格）。
// 外觀：低多邊形動漫風 C（頂點色、兩階硬邊 toon、平面著色；牆有磚縫錯色、窗戶、店面雨棚），全部程式產生（還沒給使用者看過，原型）。
// 場景規則：面不共面（窗戶、標線、路緣都是插進牆面／地面的方塊）、物件不懸空（殭屍腳底貼地、路燈插進人行道）、遠處進霧變淡。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const SEG_L = 24, SEG_N = 7, ROAD_W = 5, WALK_W = 3.2, BLD_X = ROAD_W + WALK_W;   // 區段長、區段數、路半寬、人行道寬、建築正面 x
const BED_Y = 0.9, TAIL_Z = -1.15;   // 後斗地板高、車尾板外側
// 2026-12-20 使用者：「殭屍離玩家太遠了，距離近一點，而且數量更大，要塞滿整條街道」
//   數量（同時在場上限，畫質 低／中／高／極高；手機再 ×0.8）：舊 110／170／260／320 → 新 300／500／800／1100。
//   另外有自動降量：實際 FPS 連續 2.5 秒低於 40 就把目標數量 ×0.85（最少上限的一半），穩定 55 以上再慢慢加回去（效能優先）。
const CAP = [300, 500, 800, 1100], MOBILE_K = 0.8;
//   距離（車尾往後算的公尺）：舊＝從 48～66 公尺外（霧裡）一小群一小群跑過來，開場要 15 秒才到、街上大半是空的。
//   新＝開場就把 8～52 公尺整條街（路面＋兩側人行道，寬 15 公尺）鋪滿；少了從 42～58 公尺補（躲在人群和霧後面，看不到憑空出現）；
//     14 公尺內越近越慢（最慢剩 25%：跑不贏車子）→ 一大群擠在車後 3～15 公尺、伸手可及，偶爾衝上來抓車尾。
const FAR_D0 = 43, FAR_MIN = 0.02, FAR_RES = 0.08, FAR_HZ = 0.03;   // 2026-12-21 後方補殭屍（見 tick 補殭屍那段）：車尾後 43～48、48～53 公尺兩格
const FRONT0 = 8, FILL_FAR = 52, SPAWN_NEAR = 42, SPAWN_FAR = 58, NEAR_Z = 14, NEAR_MIN = 0.25;
const CURB_H = 0.15, X_MAX = 7.7;   // 人行道頂面高度；殭屍中心 x 上限（建築正面最靠路的是 8.0 的門框／玻璃，殭屍半徑 0.27）
const FOG_NEAR = 20, FOG_FAR = 82;
// 2026-12-21 使用者：「殭屍的速度慢一點，目前距離不錯」→ 慢 30%；接著「殭屍和車速在減速後再砍一半」
//   殭屍追趕速度 GAIN（車子座標裡每秒靠近幾公尺）＝舊 ×0.7×0.5＝×0.35；車速 TRUCK_V 舊 4.5 → 2.25（×0.5）。距離（FRONT0／FILL_FAR／SPAWN_*／NEAR_Z）不變
const TRUCK_V = 2.25, ZB_SPD = 0.35;
const ATK_D = 2.6, ATK_HZ = 1.2, WALK_K = 0.33;   // 新模型：離車尾 2.6 公尺內換成撲抓動作（每秒 1.2 次）；走路每秒幾個循環＝殭屍真正的地面速度 ×0.33（一個循環 3 公尺＝兩步，腳跟地面同速、不滑步）
//   2026-12-21：地面速度改用 S.V＋GAIN×近車減速 f（以前用 S.V＋GAIN，近車慢下來時腳步比地面快 ~30%）。車速 2.25＋追趕約 1 → 約 1.1 循環／秒（拖著腳走）   // 霧：舊 24～100 → 補殭屍的 42～58 公尺已經半進霧裡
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
//   回傳 { geo, obs }：obs＝殭屍不能穿過的障礙物（區段座標的地面矩形 [x0, x1, z0, z1]：路燈、消防栓、垃圾桶、廢棄車）
function buildSegment(variant, qlv, seed) {
  const obs = [], ob = (x, z, hx, hz2) => obs.push([x - hx, x + hx, z - hz2, z + hz2]);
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
    ob(sx * (ROAD_W + 0.45), lz, 0.07, 0.07);
    A.box([sx * (ROAD_W + 0.45), 2.6, lz], [0.14, 5.5, 0.14], 0x4a4e58); A.box([sx * (ROAD_W - 0.2), 5.25, lz], [1.4, 0.1, 0.1], 0x4a4e58); A.box([sx * (ROAD_W - 0.85), 5.15, lz], [0.4, 0.16, 0.26], 0xf0e0b0);   // 燈頭插進手臂
    // 消防栓、垃圾桶（底部埋進人行道 2 公分）
    if (qlv >= 1 || variant % 2) { ob(sx * (ROAD_W + 0.6), lz + 6, 0.17, 0.17); A.box([sx * (ROAD_W + 0.6), 0.43, lz + 6], [0.26, 0.6, 0.26], 0xc8403a); A.box([sx * (ROAD_W + 0.6), 0.78, lz + 6], [0.34, 0.12, 0.34], 0xa83630); }
    obs.push(sx > 0 ? [BLD_X - 0.9, BLD_X + 0.3, -lz + 2.7, -lz + 3.3] : [-BLD_X - 0.3, -BLD_X + 0.9, -lz + 2.7, -lz + 3.3]);   // 垃圾桶的障礙一直延伸到牆（跟牆中間的縫殭屍擠不過去，不然會卡在縫裡抖）
    A.box([sx * (BLD_X - 0.6), 0.58, -lz + 3], [0.6, 0.9, 0.6], 0x4e6a50, { jit: 0.05 });   // 垃圾桶（底部埋進人行道 2 公分）
  }
  // 停在路邊的廢棄車（每個區段 0～1 台，靠路邊白線外）
  if (variant !== 3) { const sx = variant % 2 ? 1 : -1, cz = variant === 2 ? 6 : -5, col = [0x6d8fb0, 0xd0c8b8, 0x8a5a48][variant % 3];
    ob(sx * 4.25, cz, 0.9, 2.12);
    A.box([sx * 4.25, 0.62, cz], [1.75, 0.75, 4.2], col); A.box([sx * 4.25, 1.22, cz + 0.2], [1.6, 0.55, 2.3], tone(col, 0.9)); A.box([sx * 4.25, 1.22, cz + 0.2], [1.64, 0.4, 2.0], 0x3a4454);   // 車窗＝比車頂寬一點的深色帶（相交）
    for (const wz of [-1.35, 1.35]) for (const wx of [-0.8, 0.8]) A.box([sx * 4.25 + wx, 0.31, cz + wz], [0.3, 0.66, 0.66], 0x24242a); }   // 輪子底部埋進路面 2 公分
  return { geo: A.geo(), obs };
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
  // 2026-12-20 殭屍群：身體＋兩條腿合成「一個」模型（一次繪製）。每個頂點多一個 zpart：0 身體、-1 左腿、+1 右腿；
  //   走路擺腿在頂點著色器裡做（每隻一個 zsw＝擺腿角度，繞髖關節 (±0.1, 0.88, 0) 轉 x 軸）→ 每隻殭屍每格只要寫 1 個矩陣＋1 個數字。
  const bg = B.geo(), lg = Lg.geo(), nb = bg.attributes.position.count, nl = lg.attributes.position.count, n = nb + nl * 2;
  const P = new Float32Array(n * 3), C = new Float32Array(n * 3), part = new Float32Array(n);
  P.set(bg.attributes.position.array, 0); C.set(bg.attributes.color.array, 0);
  for (const [k, sx] of [[0, -1], [1, 1]]) { const o = nb + nl * k, lp = lg.attributes.position.array;
    for (let i = 0; i < nl; i++) { P[(o + i) * 3] = lp[i * 3] + sx * 0.1; P[(o + i) * 3 + 1] = lp[i * 3 + 1] + 0.88; P[(o + i) * 3 + 2] = lp[i * 3 + 2]; part[o + i] = sx; }
    C.set(lg.attributes.color.array, o * 3); }
  bg.dispose(); lg.dispose();
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('color', new THREE.BufferAttribute(C, 3)); g.setAttribute('zpart', new THREE.BufferAttribute(part, 1));
  g.computeVertexNormals(); g.computeBoundingSphere(); return g;
}
// 殭屍的材質：toon＋頂點著色器擺腿（flatShading：法線由畫面導數算，轉腿不用另外轉法線）
function zombieMat() {
  const m = toonMat();
  m.onBeforeCompile = sh => {
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nattribute float zpart;\nattribute float zsw;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
      if (zpart != 0.0) { float za = -zpart * zsw, zc = cos(za), zs = sin(za); vec3 zh = vec3(0.1 * zpart, 0.88, 0.0), zq = transformed - zh; transformed = zh + vec3(zq.x, zq.y * zc - zq.z * zs, zq.y * zs + zq.z * zc); }`);
  };
  m.customProgramCacheKey = () => 'zbLegs1';
  return m;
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

// ---- 2026-12-20 第二階段：新殭屍「魔紋石污染的石化殭屍」（使用者選設計 B）＝Blender 模型，四級畫質各一個 ----
//   檔案：assets/models/zombie/rune_zombie_l／_m／rune_zombie（高）／_u.glb（assets/models/src_monsters/rune_zombie_build.py 產生），
//   lods.json 的鍵 'zombie/rune_zombie'（lazy：切畫質時的整批下載不抓它，進殭屍模式才用 lod.js 的 getGlb 下載、存快取）。
//   模型＝11 個剛體零件節點（pelvis／body／head／arm／fore／leg／shin，樞紐在關節）＋一條動畫（走路 0～24、攻擊 25～45、亂揮 46～58 格，根節點 extras.clips）。
//   這裡把全部零件合成「一個」幾何（每個頂點記住自己屬於哪個零件 zpart、是不是符文裂縫 zglow），
//   再把動畫每一格、每個零件「相對靜止姿勢」的矩陣烘成一張小浮點貼圖（寬＝零件數×3 格，高＝影格數；剛體零件的烘焙動畫貼圖 VAT）。
//   遊戲裡上千隻殭屍＝一個 InstancedMesh：每隻只給一個 zf（目前在第幾格，可以有小數），頂點著色器查前後兩格的矩陣內插 → 整群一次繪製。
//   低／中＝動漫 C（toon、平面著色）；高／極高＝寫實（MeshStandardMaterial、平滑法線，法線跟著零件旋轉）。
//   符文裂縫：自發光＝頂點色 ×1.6（細條本身就是光，不加光暈，使用者「不要糊光」）。
const ZB_KEY = 'zombie/rune_zombie', PARTS = ['pelvis', 'body', 'head', 'arm_l', 'arm_r', 'fore_l', 'fore_r', 'leg_l', 'leg_r', 'shin_l', 'shin_r'];
// 2026-12-21 使用者：「殭屍一共需要有 3 種不同的參雜」「動畫也要有不同種且速度不同步（利用隨機值）」→ 三種外觀混在一起，能力完全一樣（血量、追趕速度、命中、爆炸都不看種類）
//   key＝lods.json 的鍵；w＝出現比例（隨機分配；有一種下載失敗就由載好的種類照比例分）；walk／atk／fly＝這一種的動作快慢倍率（只影響動畫，不影響移動）：
//   上班族拖著右腿、步子碎；石化殭屍＝原本的動作；盔甲衛兵沉重跨步、一下重擊。再乘上每一隻自己的隨機倍率 ASP（0.85～1.15）＋隨機起始相位 → 看不出整齊劃一
const KINDS = [
  { id: 'office', key: 'zombie/zombie_office', w: 0.50, walk: 1.10, atk: 1.10, fly: 1.12, rough: 0.9 },
  { id: 'rune', key: ZB_KEY, w: 0.32, walk: 1, atk: 1, fly: 1, rough: 0.88 },
  { id: 'guard', key: 'zombie/zombie_guard', w: 0.18, walk: 0.84, atk: 0.82, fly: 0.75, rough: 0.62 }];
const ASP_R = 0.15;   // 每隻動畫快慢的隨機範圍 ±15%（再大腳會明顯滑步）
const OPT_PARTS = ['cape_u', 'cape_l', 'tabard'];   // 有些種類多的會動零件（盔甲衛兵的披風上下兩截、戰裙）
const _models = new Map();
/** 三種一起載：回傳 { lv, real, rows, tris（最多面的那種）, kinds: [模型…], missing: [沒載到的種類 id] }；全部失敗才丟錯誤（index.html 會改用方塊殭屍） */
export async function loadZombieModels(lv = 'low') {
  const res = await Promise.allSettled(KINDS.map(k => loadZombieModel(lv, k.id))), kinds = res.filter(r => r.status === 'fulfilled').map(r => r.value), missing = KINDS.filter((k, i) => res[i].status !== 'fulfilled').map(k => k.id);
  // 2026-12-23 效能：遠的殭屍改用低面數那一版（每隻約 4,000 → 920 面；材質照這個畫質的）。載不到就整群用原本的
  if (lv !== 'low') await Promise.all(kinds.map(m => loadZombieModel('low', m.K.id, m.real).then(f => { m.far = JSON.stringify(f.clips) === JSON.stringify(m.clips) ? f : null; }, () => { m.far = null; })));
  if (!kinds.length) throw res[0].reason;
  if (missing.length) console.warn('殭屍模型少了', missing.join('、'), '→ 用載好的種類頂替');
  return { lv, real: kinds[0].real, rows: Math.min(...kinds.map(k => k.rows)), tris: Math.max(...kinds.map(k => k.tris)), kinds, missing };
}
export function loadZombieModel(lv = 'low', id = 'rune', real = null) {   // real：指定材質（遠的那一版：低面數、但用高畫質的材質）
  const K = KINDS.find(k => k.id === id), mk = lv + '/' + id + (real === null ? '' : '/' + real);
  if (!_models.has(mk)) _models.set(mk, (async () => {
    const [{ GLTFLoader }, L] = await Promise.all([import('https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/loaders/GLTFLoader.js'), import('./lod.js' + new URL(import.meta.url).search)]);
    const buf = await L.getGlb(K.key, lv), g = await new GLTFLoader().parseAsync(buf, new URL('../assets/models/', import.meta.url).href);
    return Object.assign(buildZombieModel(g, lv), { K }, real === null ? {} : { real });
  })().catch(e => { _models.delete(mk); throw e; }));
  return _models.get(mk);
}
function buildZombieModel(g, lv) {
  const sc = g.scene; let root = null; sc.traverse(o => { if (!root && o.userData && o.userData.clips) root = o; });
  if (!root) root = sc.getObjectByName('rune_zombie') || sc;
  const clips = JSON.parse(root.userData.clips || '{"walk":[0,24,true],"attack":[25,45,false],"flail":[46,58,true]}'), fps = root.userData.fps || 24;
  const nodes = PARTS.map(n => root.getObjectByName(n));
  if (nodes.some(n => !n)) throw new Error('殭屍模型缺零件節點');
  for (const n of OPT_PARTS) { const o = root.getObjectByName(n); if (o) nodes.push(o); }
  sc.updateMatrixWorld(true);
  const rootInv = new THREE.Matrix4().copy(root.matrixWorld).invert(), rel = o => new THREE.Matrix4().multiplyMatrices(rootInv, o.matrixWorld);
  const restInv = nodes.map(n => rel(n).invert());
  // 合併幾何（靜止姿勢、根節點座標）
  const P = [], Nm = [], Cl = [], Pt = [], Gl = [], v = new THREE.Vector3(), nm = new THREE.Vector3(), m3 = new THREE.Matrix3();
  let tris = 0;
  root.traverse(o => {
    if (!o.isMesh) return;
    let p = o, pi = -1; while (p && pi < 0) { pi = nodes.indexOf(p); p = p.parent; }
    if (pi < 0) pi = 0;
    const glow = !!(o.userData.glow || /^rune_crack/.test(o.name) || (o.parent && /^rune_crack/.test(o.parent.name))) ? 1 : 0;
    const geo = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry, M = rel(o); m3.getNormalMatrix(M);
    const pa = geo.attributes.position, na = geo.attributes.normal, ca = geo.attributes.color;
    for (let i = 0; i < pa.count; i++) {
      v.fromBufferAttribute(pa, i).applyMatrix4(M); P.push(v.x, v.y, v.z);
      if (na) { nm.fromBufferAttribute(na, i).applyMatrix3(m3).normalize(); Nm.push(nm.x, nm.y, nm.z); } else Nm.push(0, 1, 0);
      if (ca) Cl.push(ca.getX(i), ca.getY(i), ca.getZ(i)); else Cl.push(0.6, 0.6, 0.6);
      Pt.push(pi); Gl.push(glow);
    }
    tris += pa.count / 3; if (geo !== o.geometry) geo.dispose();
  });
  // 髖關節填充（2026-12-21）：大腿和骨盆是兩個開口的零件，腿往前後擺時中間會裂開一條縫看到背景 → 左右各塞一顆大腿顏色的低面數橢球（跟著骨盆，平常藏在褲子裡）。每隻多 40 面
  for (const side of ['leg_l', 'leg_r']) { const pi = PARTS.indexOf(side), J = new THREE.Vector3().setFromMatrixPosition(rel(nodes[pi])), lo = [9, 9], hi = [-9, -9], c = [0, 0, 0]; let n = 0;
    for (let i = 0; i < Pt.length; i++) if (Pt[i] === pi && !Gl[i] && Math.abs(P[i * 3 + 1] - J.y) < 0.09) { n++; for (let k = 0; k < 2; k++) { const q = P[i * 3 + k * 2]; lo[k] = Math.min(lo[k], q); hi[k] = Math.max(hi[k], q); } for (let k = 0; k < 3; k++) c[k] += Cl[i * 3 + k]; }
    if (!n) continue; const g0 = new THREE.IcosahedronGeometry(1, 0), a = g0.attributes.position, rx = (hi[0] - lo[0]) * 0.46, rz = (hi[1] - lo[1]) * 0.46;
    for (let i = 0; i < a.count; i++) { const x = a.getX(i), y = a.getY(i), z = a.getZ(i); P.push((lo[0] + hi[0]) / 2 + x * rx, J.y - 0.015 + y * 0.12, (lo[1] + hi[1]) / 2 + z * rz); nm.set(x / rx, y / 0.12, z / rz).normalize(); Nm.push(nm.x, nm.y, nm.z); Cl.push(c[0] / n, c[1] / n, c[2] / n); Pt.push(0); Gl.push(0); }
    tris += a.count / 3; g0.dispose(); }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); geo.setAttribute('normal', new THREE.Float32BufferAttribute(Nm, 3));
  geo.setAttribute('color', new THREE.Float32BufferAttribute(Cl, 3)); geo.setAttribute('zpart', new THREE.Float32BufferAttribute(Pt, 1)); geo.setAttribute('zglow', new THREE.Float32BufferAttribute(Gl, 1));
  geo.computeBoundingSphere();
  // 烘焙動畫貼圖：每一格 × 每個零件，存「動畫中的矩陣 × 靜止矩陣的反矩陣」的前三列（3 個 RGBA）
  const last = Math.max(...Object.values(clips).map(c => c[1])), rows = last + 1, W = nodes.length * 3, data = new Float32Array(W * rows * 4);
  const mixer = g.animations.length ? new THREE.AnimationMixer(sc) : null;
  if (mixer) for (const c of g.animations) mixer.clipAction(c).play();   // 2026-12-21 修：Blender 匯出時每個零件各一段動畫（11～14 段），以前只播第一段 → 線上版的石化殭屍只有一個零件在動（腿不會走）
  const D = new THREE.Matrix4();
  for (let f = 0; f < rows; f++) {
    if (mixer) { mixer.setTime(f / fps); sc.updateMatrixWorld(true); }
    for (let p = 0; p < nodes.length; p++) {
      D.multiplyMatrices(rel(nodes[p]), restInv[p]); const e = D.elements;   // 欄優先：列 r＝e[r], e[4+r], e[8+r], e[12+r]
      for (let r = 0; r < 3; r++) data.set([e[r], e[4 + r], e[8 + r], e[12 + r]], ((f * W) + p * 3 + r) * 4);
    }
  }
  if (mixer) mixer.stopAllAction();
  const tex = new THREE.DataTexture(data, W, rows, THREE.RGBAFormat, THREE.FloatType); tex.minFilter = tex.magFilter = THREE.NearestFilter; tex.needsUpdate = true;
  const real = lv === 'high' || lv === 'ultra';
  return { geo, tex, clips, fps, rows, tris, real, lv };
}
function vatMat(model) {
  const m = model.real ? new THREE.MeshStandardMaterial({ vertexColors: true, roughness: model.K ? model.K.rough : 0.88, metalness: 0 }) : toonMat();
  m.onBeforeCompile = sh => {
    sh.uniforms.zVat = { value: model.tex };
    sh.vertexShader = sh.vertexShader.replace('#include <common>', `#include <common>
      attribute float zpart; attribute float zglow; attribute float zf; uniform highp sampler2D zVat; varying float vZGlow;
      mat4 zM(int p, int r) { vec4 a = texelFetch(zVat, ivec2(p * 3, r), 0), b = texelFetch(zVat, ivec2(p * 3 + 1, r), 0), c = texelFetch(zVat, ivec2(p * 3 + 2, r), 0);
        return mat4(a.x, b.x, c.x, 0.0, a.y, b.y, c.y, 0.0, a.z, b.z, c.z, 0.0, a.w, b.w, c.w, 1.0); }`)
      .replace('#include <beginnormal_vertex>', `#include <beginnormal_vertex>
      int zP = int(zpart + 0.5); float zF0 = floor(zf); int zR = int(zF0); float zT = zf - zF0; mat4 zA = zM(zP, zR), zB = zM(zP, zR + 1);
      objectNormal = normalize(mat3(zA) * objectNormal);`)
      .replace('#include <begin_vertex>', `#include <begin_vertex>
      transformed = mix((zA * vec4(transformed, 1.0)).xyz, (zB * vec4(transformed, 1.0)).xyz, zT); vZGlow = zglow;`);
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying float vZGlow;')
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n  totalEmissiveRadiance += vColor.rgb * vZGlow * 1.6;');
  };
  m.customProgramCacheKey = () => 'zbVat1' + (model.real ? 'r' : 't');
  return m;
}

export function createZombieWorld(scene, opt = {}) {
  const qlv = Math.max(0, Math.min(3, opt.qlv ?? 0)), cap = opt.cap || Math.round(CAP[qlv] * (opt.mobile ? MOBILE_K : 1));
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
  // 街道區段：4 種樣式各一個模型，7 個區段輪流用；每個區段記住自己的障礙物（區段座標）
  const segDef = [0, 1, 2, 3].map(v => buildSegment(v, qlv, 101 + v * 977)), segGeo = segDef.map(d => d.geo), segs = [], segObs = [];
  for (let i = 0; i < SEG_N; i++) { const v = (i * 3 + 1) % 4, m = new THREE.Mesh(segGeo[v], mat); m.position.z = SEG_L - i * SEG_L; m.matrixAutoUpdate = true; root.add(m); segs.push(m); segObs.push(segDef[v].obs); }
  // 皮卡
  const tg = truckGeo(), truck = new THREE.Mesh(tg.body, mat), wheels = new THREE.Mesh(tg.wheels, mat); truck.name = 'zbTruck'; root.add(truck);
  wheels.position.y = 0.42; root.add(wheels);
  // 殭屍：一個 InstancedMesh（身體＋雙腿，擺腿在著色器）；格數＝上限 ×1.4（追車的最多 cap 隻，另外留給被炸飛／倒地還沒消失的，炸掉一群可以馬上補）＋一個影子 InstancedMesh＝整群只要 2 次繪製
  //   （2026-12-20 版：實例編號＝殭屍編號、死掉的寫縮放 0；2026-12-21 改成每格往前排，見下面）
  //   opt.model（loadZombieModel 載好的新殭屍）有給 → 用它＋烘焙動畫貼圖；沒給（下載失敗、測試）→ 舊的程式方塊殭屍（擺腿在著色器）
  //   2026-12-21 三種混合：每種一個 InstancedMesh（名字都叫 zbHorde，userData.kind＝種類）＋共用一個影子＝4 次繪製（只載到一種＝2 次）。
  //     編號 i 仍是全群唯一（st、X、Y、Z… 都照舊）；每一格 draw() 把活著的依種類往前排進各自的 InstancedMesh（第幾個＝slot），
  //     count 剛好＝這種活著的數量，沒有空格白跑頂點；矩陣只上傳用到的那一段（addUpdateRange）。顏色只在 slot 換人時重寫。
  const MS_ = !opt.model ? null : opt.model.kinds || [opt.model], MD = !!MS_, N = Math.ceil(cap * 2);
  const mkIM = (g, m) => { const im = new THREE.InstancedMesh(g, m, N); im.count = 0; im.frustumCulled = false; im.instanceMatrix.setUsage(THREE.DynamicDrawUsage); root.add(im); return im; };
  const mkKind = md => { const g = md ? md.geo.clone() : zombieGeo(), m = md ? vatMat(md) : zombieMat(), F = new Float32Array(N), fa = new THREE.InstancedBufferAttribute(F, 1);
    fa.setUsage(THREE.DynamicDrawUsage); g.setAttribute(md ? 'zf' : 'zsw', fa); const im = mkIM(g, m); im.name = 'zbHorde'; im.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(N * 3).fill(1), 3);
    const K = (md && md.K) || { id: md ? 'rune' : 'box', w: 1, walk: 1, atk: 1, fly: 1 }; im.userData.kind = K.id;
    return { md, K, g, m, im, F, fa, M: im.instanceMatrix.array, C: im.instanceColor.array, OWN: new Int32Array(N).fill(-1), n: 0, dirty: false, cl: md ? [md.clips.walk, md.clips.attack, md.clips.flail] : null }; };
  //   FM：同一種的低面數版，離玩家超過 LOD_D 公尺的用它畫（只影響畫面；KD、命中、數量都不變）
  const KM = (MS_ || [null]).map(mkKind), FM = KM.map(m => { const f = m.md && m.md.far && mkKind(m.md.far); if (f) f.im.name = 'zbHordeFar'; return f || null; }), IMS = KM.concat(FM.filter(Boolean)), LOD_D2 = (qlv >= 3 ? 14 : 10) ** 2;
  const wSum = KM.reduce((a, m) => a + m.K.w, 0), pickKind = () => { let r = Math.random() * wSum; for (let k = 0; k < KM.length - 1; k++) if ((r -= KM[k].K.w) < 0) return k; return KM.length - 1; };
  const KD = new Uint8Array(N), AP = new Float32Array(N), AK = new Uint8Array(N), ASP = new Float32Array(N).fill(1), WK = new Float32Array(N), TI = new Uint8Array(N), GEN = new Uint32Array(N);   // 種類（KM 的第幾個）、動畫相位（0～1）、目前動作 0 走 1 攻擊 2 亂揮、動畫快慢倍率、走路每公尺幾個循環、色調、第幾次出生
  const shMat = new THREE.MeshBasicMaterial({ color: 0x1a1218, transparent: true, opacity: 0.32, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  const imS = mkIM(new THREE.CircleGeometry(0.34, 10).rotateX(-Math.PI / 2), shMat); imS.renderOrder = 1; imS.name = 'zbShadow';
  const tints = [[1, 1, 1], [1, 0.82, 0.78], [0.8, 0.9, 1.05], [0.92, 1.02, 0.86], [0.9, 0.8, 0.95], [1.05, 0.95, 0.8], [0.75, 0.78, 0.8]].map(t => new THREE.Color(t[0], t[1], t[2]));
  // 每隻殭屍的狀態（陣列，不新建物件）：st 0 空、1 追、2 飛、3 倒地；LX＝自己的「車道」x（遠的時候沿著它走，近了才往車子靠）
  const st = new Uint8Array(N), X = new Float32Array(N), Y = new Float32Array(N), Z = new Float32Array(N), VX = new Float32Array(N), VY = new Float32Array(N), VZ = new Float32Array(N),
    YAW = new Float32Array(N), RX = new Float32Array(N), RZ = new Float32Array(N), WX = new Float32Array(N), WZ = new Float32Array(N), T = new Float32Array(N), PH = new Float32Array(N), GAIN = new Float32Array(N), SC = new Float32Array(N), LX = new Float32Array(N);
  const S = { V: TRUCK_V, t: 0, dist: 0, spawnAcc: 0, alive: 0, launched: 0, grabs: 0, free: [], walk: 0, far: 0, target: cap, filled: false, adaptive: opt.adaptive !== false, fpsEma: 60, lowT: 0, highT: 0, lastNow: 0, hi: 0 };
  for (let i = N - 1; i >= 0; i--) S.free.push(i);
  const R = Math.random;
  const ground = x => (Math.abs(x) > ROAD_W ? CURB_H : 0);   // 人行道比路高 15 公分：走上人行道腳底跟著墊高（不浮空、不陷進去）
  function spawn(x, z, gain) {
    const i = S.free.pop(); if (i === undefined) return -1;
    x = Math.max(-X_MAX, Math.min(X_MAX, x));
    const kd = pickKind(), KK = KM[kd].K; KD[i] = kd; ASP[i] = 1 + (R() * 2 - 1) * ASP_R; WK[i] = WALK_K * KK.walk * ASP[i]; AK[i] = 0; AP[i] = R();   // 種類、動畫快慢、起始相位都隨機（移動速度 gain 不看種類）
    st[i] = 1; X[i] = x; LX[i] = x; Y[i] = ground(x); Z[i] = z; VX[i] = VY[i] = VZ[i] = 0; YAW[i] = 0; RX[i] = RZ[i] = 0; T[i] = 0; PH[i] = R() * 6.28; GAIN[i] = gain; SC[i] = 0.9 + R() * 0.18;
    TI[i] = Math.floor(R() * tints.length); GEN[i]++;
    S.alive++; if (i >= S.hi) S.hi = i + 1; return i;
  }
  // 空格清單由大到小排（pop 拿到最小的編號）：新殭屍一律補最前面的空格 → 使用中的編號集中在前面，每格要掃的範圍（S.hi）不會被零星的高編號撐大
  function freePush(i) { const F = S.free; let lo = 0, hi = F.length; while (lo < hi) { const m = (lo + hi) >> 1; if (F[m] > i) lo = m + 1; else hi = m; } F.splice(lo, 0, i); }
  function kill(i) { if (!st[i]) return; st[i] = 0; freePush(i); S.alive--; }
  // 炸飛：從 (cx, cz) 往外（沒給中心＝往遠離車子的方向）＋往上；power 0～1.5
  function launch(i, cx, cz, power = 1) {
    if (st[i] !== 1) return false;
    let dx = X[i] - (cx ?? X[i] * 0.3), dz = Z[i] - (cz ?? 2); const d = Math.hypot(dx, dz) || 1; dx /= d; dz /= d;
    const k = 0.7 + 0.5 * Math.min(1.5, power), h = (3.5 + R() * 5) * k;
    st[i] = 2; T[i] = 0; VX[i] = dx * h + (R() - 0.5) * 2; VZ[i] = dz * h + GAIN[i] * 0.3 - S.V * 0.15; VY[i] = (6 + R() * 5) * k; WX[i] = (R() < 0.5 ? -1 : 1) * (5 + R() * 8); WZ[i] = (R() - 0.5) * 10; Y[i] = Math.max(Y[i], ground(X[i]) + 0.05);
    S.launched++; return true;
  }
  function knockOff(i) {   // 抓到車尾後被甩下車（不算分）
    if (st[i] !== 1) return; st[i] = 2; T[i] = 0; VX[i] = (R() - 0.5) * 3; VZ[i] = -3 - R() * 2; VY[i] = 3 + R() * 2; WX[i] = -4 - R() * 4; WZ[i] = (R() - 0.5) * 4; Y[i] = ground(X[i]) + 0.05;
  }
  // 推擠：0.8 公尺格子（型別陣列做的串列，不每格新建陣列）；只管追車中的（範圍 x ±8.4、z -68～2）
  const CELL = 0.8, GX0 = -8.4, GZ0 = -68, GW = Math.ceil(16.8 / CELL), GH = Math.ceil(70 / CELL), head = new Int32Array(GW * GH), nxt = new Int32Array(N);
  const cellOf = (x, z) => { const cx = Math.max(0, Math.min(GW - 1, Math.floor((x - GX0) / CELL))), cz = Math.max(0, Math.min(GH - 1, Math.floor((z - GZ0) / CELL))); return cz * GW + cx; };
  let sepAcc = 0, sepOdd = false;
  function separate(dt) {
    sepAcc += dt; sepOdd = !sepOdd; if (sepOdd && S.hi > 400) return;   // 上百隻以上：推擠隔一格做一次（時間累積起來推，看不出差別，省一半）
    dt = sepAcc; sepAcc = 0;
    head.fill(-1);
    for (let i = 0; i < S.hi; i++) if (st[i] === 1) { const c = cellOf(X[i], Z[i]); nxt[i] = head[c]; head[c] = i; }
    const RR = 0.58, push = Math.min(1, dt * 12);
    for (let i = 0; i < S.hi; i++) { if (st[i] !== 1) continue; const c = cellOf(X[i], Z[i]), gx = c % GW, gz = (c - gx) / GW;
      for (let oz = -1; oz <= 1; oz++) { const zz = gz + oz; if (zz < 0 || zz >= GH) continue;
        for (let ox = -1; ox <= 1; ox++) { const xx = gx + ox; if (xx < 0 || xx >= GW) continue;
          for (let j = head[zz * GW + xx]; j >= 0; j = nxt[j]) { if (j <= i) continue; const dx = X[j] - X[i], dz = Z[j] - Z[i], d2 = dx * dx + dz * dz, rr = RR * (SC[i] + SC[j]) * 0.5; if (d2 >= rr * rr) continue;
            if (d2 < 1e-8) { X[j] += (R() - 0.5) * 0.05; continue; }
            const d = Math.sqrt(d2), o = (rr - d) * 0.5 * push, ux = dx / d, uz = dz / d; X[i] -= ux * o; Z[i] -= uz * o * 0.6; X[j] += ux * o; Z[j] += uz * o * 0.6; } } } }   // z 方向推得少一點：前後擠成一團、往兩側散開
  }
  // 障礙物：建築正面（x 夾在 ±X_MAX）＋各區段的路燈、消防栓、垃圾桶、廢棄車；被擋住時往比較近的一邊繞過去（不會卡在車屁股後面）
  function collide(i, dt) {
    if (X[i] > -3 && X[i] < 3) return;   // 障礙物都在路邊（|x| ≥ 3.35）：路中間的不用查
    const r = 0.27 * SC[i];
    for (let k = 0; k < SEG_N; k++) { const lz = Z[i] - segs[k].position.z; if (lz < -SEG_L / 2 - 0.5 || lz > SEG_L / 2 + 0.5) continue;
      for (const o of segObs[k]) { const x0 = o[0] - r, x1 = o[1] + r, z0 = o[2] - r, z1 = o[3] + r, x = X[i]; if (x <= x0 || x >= x1 || lz <= z0 || lz >= z1) continue;
        const pl = x - x0, pr = x1 - x, pb = lz - z0, pf = z1 - lz, mx = Math.min(pl, pr), mz = Math.min(pb, pf);
        if (mx < mz) X[i] += pl < pr ? -pl : pr;
        else { Z[i] += pb < pf ? -pb : pf; X[i] += (pl < pr ? -1 : 1) * Math.min(mx, 2.2 * dt); }   // 從前後撞上：推回去＋往近的那側滑
      } }
    if (X[i] > X_MAX) X[i] = X_MAX; else if (X[i] < -X_MAX) X[i] = -X_MAX;
  }
  // 補殭屍：開場先把整條街（車尾後 FRONT0～FILL_FAR 公尺）鋪滿；之後少了就從後方（SPAWN_NEAR～SPAWN_FAR，躲在人群和霧後面）一群一群補上
  // 追趕速度：舊 min(6.5, 2.3＋0～1.4＋0.025×秒) 全部 ×ZB_SPD（0.35）→ 起始 0.81～1.30、每秒 +0.00875、上限 2.275（約 2 分鐘後碰頂）
  const gainOf = () => Math.min(6.5 * ZB_SPD, (2.3 + R() * 1.4 + S.t * 0.025) * ZB_SPD);
  function fillStreet(n) { for (let k = 0; k < n; k++) if (spawn((R() * 2 - 1) * X_MAX, -FRONT0 - Math.pow(R(), 0.85) * (FILL_FAR - FRONT0), gainOf()) < 0) break; }
  let hurtCd = 0;
  // ctx：{ px, pz（玩家在後斗的位置）, onGrab(n), spawnOn }
  function tick(dt, ctx = {}) {
    dt = Math.min(dt, 0.1); S.t += dt; S.dist += S.V * dt; hurtCd -= dt;
    // 自動降量：真實時間算 FPS，連續 2.5 秒低於 40 → 目標數量 ×0.85（最少一半）；連續 6 秒高於 55 → 慢慢加回上限
    const now = performance.now(); if (S.lastNow) { const fdt = Math.min(0.5, (now - S.lastNow) / 1000); if (fdt > 0) S.fpsEma += (1 / fdt - S.fpsEma) * 0.05; } S.lastNow = now;
    if (S.adaptive) { if (S.fpsEma < 40) { S.lowT += dt; S.highT = 0; if (S.lowT > 2.5) { S.lowT = 0; S.target = Math.max(Math.round(cap * 0.5), Math.round(S.target * 0.85)); } }
      else if (S.fpsEma > 55) { S.highT += dt; S.lowT = 0; if (S.highT > 6 && S.target < cap) { S.highT = 0; S.target = Math.min(cap, Math.round(S.target * 1.1)); } } else S.lowT = S.highT = 0; }
    // 街道往後流、到盡頭搬回車後（不新建物件）
    for (const m of segs) { m.position.z -= S.V * dt; if (m.position.z < SEG_L - SEG_N * SEG_L) m.position.z += SEG_N * SEG_L; }
    if (ctx.spawnOn !== false) {
      if (!S.filled) { S.filled = true; fillStreet(Math.round(S.target * 0.9) - S.alive); }
      // 2026-12-21 使用者選「遠處人少就多補」（殭屍、車子變慢後：開場鋪滿的那群慢慢往前，車尾 48～53 公尺會空掉；炸掉一大群後補不回來）
      //   ① 預留：一般補殭屍留 FAR_RES（目標的 8%）不補；後方兩格（車尾後 43～48、48～53 公尺）較少的那格在追的少於 FAR_MIN（目標的 2%）時，
      //     用預留的名額補在車尾後 48～56 公尺（在 SPAWN_NEAR～SPAWN_FAR 裡面、霧裡），每秒最多目標的 3%（FAR_HZ）。開場到開始被抓（churn）之前靠這個撐住後段
      //     → 開場、站著不出手時後段一直有殭屍；「同時在追」仍然 ≤ 目標（上限 300／500／800／1100，手機 ×0.8，FPS < 40 自動降量都不變）
      //   ② 補的速度：每秒「目標的 30%」（至少 60 隻；舊 20%／45 隻），而且不再越補越慢（舊：剩 n 隻就每秒補 n 隻 → 最後一段拖很久）
      //   ③ 陣列格數：上限 ×1.4 → ×2（被炸飛、倒地的還佔 2～3 秒的格子；舊的炸掉一大群時格子不夠，補不進來）。
      //     多的記憶體：每格約 200 bytes（兩個 InstancedMesh 的矩陣 128＋顏色、動畫欄位、型別陣列）→ 極高 1100 上限多 660 格 ≈ 130 KB
      if (S.far < S.target * FAR_MIN && S.walk < S.target && S.free.length) { S.farAcc = Math.min(8, (S.farAcc || 0) + S.target * FAR_HZ * dt);
        while (S.farAcc >= 1 && S.walk < S.target) { S.farAcc--; if (spawn((R() * 2 - 1) * X_MAX, TAIL_Z - 0.25 - FAR_D0 - 5 - R() * 8, gainOf()) < 0) break; S.walk++; } }
      const res = Math.round(S.target * FAR_RES), lack = Math.min(S.target - S.walk - res, S.free.length);
      if (lack > 0) { S.spawnAcc = Math.min(30, S.spawnAcc + (Math.max(60, S.target * 0.3) + S.t * 0.3) * dt);
        while (S.spawnAcc >= 1 && S.walk < S.target) { const n = Math.min(Math.floor(S.spawnAcc), 4 + Math.floor(R() * 10), Math.max(1, Math.min(S.target - S.walk - res, S.free.length))); S.spawnAcc -= n; const cx = (R() * 2 - 1) * (X_MAX - 1), cz = -SPAWN_NEAR - R() * (SPAWN_FAR - SPAWN_NEAR - 3);
          for (let k = 0; k < n; k++) if (spawn(cx + (R() * 2 - 1) * 1.8, cz - R() * 3, gainOf()) >= 0) S.walk++; } }
      else S.spawnAcc = 0;
    }
    const tx = Math.max(-0.7, Math.min(0.7, ctx.px || 0)), grabZ = TAIL_Z - 0.25; let grab = 0;
    for (let i = 0; i < S.hi; i++) {
      const s0 = st[i]; if (!s0) continue; T[i] += dt;
      if (s0 === 1) {   // 追車：遠的全速追（車子座標裡每秒靠近 GAIN），進到 NEAR_Z 公尺內越近越慢（跑不贏車子）→ 一大群擠在車後 3～15 公尺；近了（9.5 公尺內）才往車尾中間靠
        const dist = grabZ - Z[i], g = GAIN[i], f = dist > NEAR_Z ? 1 : NEAR_MIN + (1 - NEAR_MIN) * dist / NEAR_Z, w = Math.max(0, Math.min(1, 1 - (dist - 1.5) / 8));   /* 車尾後 9.5 公尺內才往車尾中間靠：人行道上也一直有殭屍 */
        const want = LX[i] + (tx - LX[i]) * w * w, dx = want - X[i], vx = Math.max(-1, Math.min(1, dx)) * g * 0.6;
        X[i] += vx * dt; Z[i] += g * f * dt; YAW[i] = Math.atan2(vx * 0.6, g * f); const gv = S.V + g * f; PH[i] += gv * dt * 2.2;
        if (MD) { const atk = dist < ATK_D && Math.abs(X[i] - tx) < 2.2; if (atk !== (AK[i] === 1)) { AK[i] = atk ? 1 : 0; AP[i] = atk ? R() * 0.15 : R(); }   // 快抓到車尾：撲上去抓（攻擊動作循環）
          AP[i] += atk ? dt * ATK_HZ * KM[KD[i]].K.atk * ASP[i] : dt * gv * WK[i]; }
        collide(i, dt); Y[i] = ground(X[i]);
        if (Z[i] >= grabZ) { if (Math.abs(X[i] - tx) < 1.6) { grab++; knockOff(i); } else Z[i] = grabZ; }   // 旁邊的（人行道上）被車尾擋住：只能卡在車後，靠過來才抓得到
      } else if (s0 === 2) {   // 飛
        if (MD) { if (AK[i] !== 2) { AK[i] = 2; AP[i] = R(); } AP[i] += dt * 2.2 * KM[KD[i]].K.fly * ASP[i]; }   // 飛：拋物線＋翻滾；車子座標裡地面往 -z 流，空中的不受地面影響（保留原本的地面速度＝跟車子的相對速度不變）
        VY[i] -= G * dt; X[i] += VX[i] * dt; Y[i] += VY[i] * dt; Z[i] += VZ[i] * dt; RX[i] += WX[i] * dt; RZ[i] += WZ[i] * dt; PH[i] += dt * 14;
        if (Math.abs(X[i]) > BLD_X - 0.4) { X[i] = Math.sign(X[i]) * (BLD_X - 0.4); VX[i] *= -0.4; }   // 撞到建築彈回來
        const gy = ground(X[i]); if (Y[i] <= gy && VY[i] < 0) { if (MD) { AK[i] = 0; AP[i] = 0; } st[i] = 3; T[i] = 0; Y[i] = gy; RX[i] = -Math.PI / 2; RZ[i] = (R() - 0.5) * 0.6; }   // 落地：仰躺（臉朝上、頭朝遠方、雙手朝天）
        if (T[i] > 4 || Z[i] < -150) kill(i);
      } else if (s0 === 3) {   // 倒地：跟著地面往後流，0.7 秒後沉進地面消失
        Z[i] -= S.V * dt; if (T[i] > 0.7) Y[i] -= dt * 0.9; if (T[i] > 1.4 || Z[i] < -150) kill(i);
      }
    }
    if (grab && ctx.onGrab) {   // 被抓到：車尾附近的整群一起被甩開（不然一群一起到會連續扣光）
      for (let i = 0; i < S.hi; i++) if (st[i] === 1 && Z[i] > grabZ - 3.5 && Math.abs(X[i] - tx) < 3) knockOff(i);   // 車尾後 3.5 公尺、左右 3 公尺內的一起甩開（街上塞滿了，範圍太小會連續被抓）
      S.grabs += grab; if (hurtCd <= 0) { hurtCd = 0.6; ctx.onGrab(grab); }
    }
    const tA = S.prof ? performance.now() : 0; separate(dt); const tB = S.prof ? performance.now() : 0;
    draw();
    if (S.prof) { const tC = performance.now(); S.prof.sep += tB - tA; S.prof.draw += tC - tB; S.prof.n++; }
  }
  // 直接寫進實例矩陣陣列（不經過 Euler／四元數／Matrix4 物件；上千隻時這段是每格最花時間的）：旋轉 YXZ（跟 THREE.Euler 'YXZ' 同一個公式）×縮放＋位移
  const MS = imS.instanceMatrix.array, upM = (im, n) => { const a = im.instanceMatrix; im.count = n; a.clearUpdateRanges(); if (n) { a.addUpdateRange(0, n * 16); a.needsUpdate = true; } };
  function draw() {
    let hi = 0, nw = 0, nf0 = 0, nf1 = 0, ns = 0; for (const m of IMS) m.n = 0;
    for (let i = 0; i < S.hi; i++) {
      const s0 = st[i]; if (!s0) continue; hi = i + 1; const walk = s0 === 1;
      if (walk) { nw++; const fd = TAIL_Z - 0.25 - Z[i] - FAR_D0; if (fd >= 0 && fd < 5) nf0++; else if (fd >= 5 && fd < 10) nf1++; if (X[i] > X_MAX) X[i] = X_MAX; else if (X[i] < -X_MAX) X[i] = -X_MAX; Y[i] = ground(X[i]); }   // 推擠可能把牠推進牆、推上／推下人行道：夾回牆前、腳底重新貼地
      const sc = SC[i], ph = PH[i], sp = Math.sin(ph), sh = walk ? Math.sin(ph * 0.5) : 0;
      const ax = walk ? (MD ? 0 : 0.1) : RX[i], ay = walk ? YAW[i] + (MD ? 0 : sh * 0.12) : YAW[i], az = walk ? (MD ? 0 : sh * 0.09) : RZ[i];   // 新模型：前傾、搖晃都在動畫裡
      const a = Math.cos(ax), b = Math.sin(ax), c = Math.cos(ay), d = Math.sin(ay), e = Math.cos(az), f = Math.sin(az), ce = c * e, cf = c * f, de = d * e, df = d * f, KI = (X[i] * X[i] + Z[i] * Z[i] > LOD_D2 && FM[KD[i]]) || KM[KD[i]], sl = KI.n++, o = sl * 16, MZ = KI.M, own = GEN[i] * N + i;
      if (KI.OWN[sl] !== own) { KI.OWN[sl] = own; const t = tints[TI[i]]; KI.C[sl * 3] = t.r; KI.C[sl * 3 + 1] = t.g; KI.C[sl * 3 + 2] = t.b; KI.dirty = true; }   // 這一格換人了才重寫顏色
      MZ[o] = (ce + df * b) * sc; MZ[o + 1] = a * f * sc; MZ[o + 2] = (cf * b - de) * sc; MZ[o + 3] = 0;
      MZ[o + 4] = (de * b - cf) * sc; MZ[o + 5] = a * e * sc; MZ[o + 6] = (df + ce * b) * sc; MZ[o + 7] = 0;
      MZ[o + 8] = a * d * sc; MZ[o + 9] = -b * sc; MZ[o + 10] = a * c * sc; MZ[o + 11] = 0;
      let px = X[i], py = Y[i] + (walk ? (MD ? 0 : Math.abs(sp) * 0.06) : s0 === 3 ? 0.12 * sc : 0), pz = Z[i];
      if (s0 === 2) { px -= 0.9 * MZ[o + 4]; py += 0.9 * sc - 0.9 * MZ[o + 5]; pz -= 0.9 * MZ[o + 6]; }   // 飛的時候繞身體中心（離地 0.9）轉，不是繞腳底
      MZ[o + 12] = px; MZ[o + 13] = py; MZ[o + 14] = pz; MZ[o + 15] = 1;
      if (MD) { const c = KI.cl[AK[i]], ph = AP[i] - Math.floor(AP[i]); KI.F[sl] = c[0] + Math.min(ph * (c[1] - c[0]), c[1] - c[0] - 1e-3); }   // 這一格在烘焙貼圖的第幾列（小數＝跟下一列內插）
      else KI.F[sl] = walk ? sp * 0.55 : s0 === 2 ? sp * 0.9 : 0.2;
      const gy = ground(X[i]), hs = s0 === 2 ? Math.max(0.3, 1 - (Y[i] - gy) * 0.12) : s0 === 3 ? Math.max(0, 1 - T[i]) : 1;   // 影子：飛越高越小、倒地慢慢淡掉
const q = ns++ * 16;
      MS[q] = hs * sc * (s0 === 3 ? 1.6 : 1); MS[q + 1] = MS[q + 2] = MS[q + 3] = MS[q + 4] = MS[q + 6] = MS[q + 7] = MS[q + 8] = MS[q + 9] = MS[q + 11] = 0; MS[q + 5] = 1;
      MS[q + 10] = hs * sc * (s0 === 3 ? 2.4 : 1); MS[q + 12] = X[i]; MS[q + 13] = gy + 0.02; MS[q + 14] = Z[i]; MS[q + 15] = 1;
    }
    S.hi = hi; S.walk = nw; S.far = Math.min(nf0, nf1);
    for (const m of IMS) { upM(m.im, m.n); if (m.n) { m.fa.clearUpdateRanges(); m.fa.addUpdateRange(0, m.n); m.fa.needsUpdate = true; } if (m.dirty) { m.dirty = false; m.im.instanceColor.needsUpdate = true; } }
    upM(imS, ns);
  }
  // 命中：fn(x, y, z) → 0（沒打到）～1（正中）；y 是身體中心（離地 1 公尺）。回傳炸飛幾隻
  function hit(fn, cx, cz, power = 1) { let n = 0; for (let i = 0; i < S.hi; i++) { if (st[i] !== 1) continue; const k = fn(X[i], Y[i] + 1.0 * SC[i], Z[i]); if (k > 0 && launch(i, cx, cz, power * k)) n++; } return n; }
  // 2026-12-21 射線找第一隻殭屍（index.html zbAimPt：球還在手邊就爆 → 沿相機→球的方向找落點）：(o, d 單位向量)，身體＝垂直膠囊（中心離地 1×SC、上下各 0.55、半徑 rad）
  //   回傳沿線距離 t（最近那一隻的最近點），沒有 → -1。只看還在追車的（st 1），t 在 0.5～maxT 之間
  function ray(ox, oy, oz, dx, dy, dz, rad, maxT) { let best = -1; for (let i = 0; i < S.hi; i++) { if (st[i] !== 1) continue; const cx = X[i] - ox, cy = Y[i] + 1.0 * SC[i] - oy, cz = Z[i] - oz, t = cx * dx + cy * dy + cz * dz;
      if (t < 0.5 || t > maxT || (best >= 0 && t >= best)) continue; const ex = cx - dx * t, ez = cz - dz * t, ey = Math.max(0, Math.abs(cy - dy * t) - 0.55); if (ex * ex + ey * ey + ez * ez < rad * rad) best = t; } return best; }
  function any(fn) { for (let i = 0; i < S.hi; i++) if (st[i] === 1 && fn(X[i], Y[i] + 1.0 * SC[i], Z[i]) > 0) return true; return false; }
  // 離 (x, z) 最近的 n 隻（追車中的）：[{ i, x, z, d }]（插入法只留前 n 名，上千隻也不用整群排序）
  function nearest(n, x, z) { const out = []; for (let i = 0; i < S.hi; i++) { if (st[i] !== 1) continue; const d = Math.hypot(X[i] - x, Z[i] - z); if (out.length >= n && d >= out[out.length - 1].d) continue;
    let k = out.length; if (k >= n) { out.pop(); k--; } while (k > 0 && out[k - 1].d > d) k--; out.splice(k, 0, { i, x: X[i], z: Z[i], d }); } return out; }
  // V0.3.48 尋敵：test(x, y, z) 回傳距離（不合格 -1）→ 最近的一隻（身體中心）；at(i, out)：這一隻現在的位置，不在追車了 → null
  function closest(test) { let b = null; for (let i = 0; i < S.hi; i++) { if (st[i] !== 1) continue; const y = Y[i] + 1.0 * SC[i], d = test(X[i], y, Z[i]); if (d >= 0 && (!b || d < b.d)) b = { i, x: X[i], y, z: Z[i], d }; } return b; }
  function at(i, out) { return st[i] === 1 ? out.set(X[i], Y[i] + 1.0 * SC[i], Z[i]) : null; }
  function reset() { for (let i = 0; i < N; i++) if (st[i]) kill(i); S.t = 0; S.dist = 0; S.spawnAcc = 0; S.launched = 0; S.grabs = 0; S.filled = false; hurtCd = 0; for (let i = 0; i < SEG_N; i++) segs[i].position.z = SEG_L - i * SEG_L; draw(); }
  function stats() { let w = 0, f = 0, d = 0, zmin = 0, zmax = -999, xmin = 99, xmax = -99; for (let i = 0; i < S.hi; i++) { if (st[i] === 1) { w++; zmin = Math.min(zmin, Z[i]); zmax = Math.max(zmax, Z[i]); xmin = Math.min(xmin, X[i]); xmax = Math.max(xmax, X[i]); } else if (st[i] === 2) f++; else if (st[i] === 3) d++; }
    let objs = 0; root.traverse(() => objs++);
    const kinds = KM.map(() => 0); for (let i = 0; i < S.hi; i++) if (st[i]) kinds[KD[i]]++;
    return { kinds, alive: S.alive, walk: w, fly: f, down: d, cap, target: S.target, fpsEma: +S.fpsEma.toFixed(1), t: +S.t.toFixed(2), dist: +S.dist.toFixed(1), launched: S.launched, grabs: S.grabs, objs, segZ: segs.map(m => +m.position.z.toFixed(1)),
      near: w ? +(grabZOf() - zmax).toFixed(2) : null, far: w ? +(grabZOf() - zmin).toFixed(2) : null, xmin: +xmin.toFixed(2), xmax: +xmax.toFixed(2) }; }
  const grabZOf = () => TAIL_Z - 0.25;
  function dispose() { scene.remove(root); for (const g of segGeo) g.dispose(); tg.body.dispose(); tg.wheels.dispose(); for (const m of IMS) { m.g.dispose(); m.im.dispose(); m.m.dispose(); } imS.dispose(); mat.dispose(); shMat.dispose(); }
  const fog = new THREE.Fog(FOG, FOG_NEAR, FOG_FAR), background = new THREE.Color(FOG);
  // 測試、截圖用：直接放一群在指定位置
  function crowd(n, cx, cz, spread = 2.5) { let k = 0; for (; k < n; k++) if (spawn(Math.max(-4, Math.min(4, cx + (R() * 2 - 1) * spread)), cz + (R() * 2 - 1) * spread, 2.5 + R()) < 0) break; draw(); return k; }
  // 障礙物（世界座標）：測試用（檢查殭屍有沒有穿進去）
  function obstacles() { const out = []; for (let k = 0; k < SEG_N; k++) for (const o of segObs[k]) out.push([o[0], o[1], o[2] + segs[k].position.z, o[3] + segs[k].position.z]); return out; }
  return { root, tick, hit, any, ray, nearest, closest, at, reset, stats, dispose, crowd, launch, obstacles, fog, background, bedY: BED_Y, tailZ: TAIL_Z, S, setSpeed: v => { S.V = v; },
    model: MD ? { lv: MS_[0].lv, tris: Math.max(...MS_.map(m => m.tris)), real: MS_[0].real, kinds: KM.map(m => ({ id: m.K.id, w: m.K.w / wSum, tris: m.md.tris })) } : null,
    setTarget: n => { S.target = Math.max(0, Math.min(cap, n | 0)); }, setAdaptive: b => { S.adaptive = !!b; }, ground, _a: { st, X, Y, Z, SC, GAIN, AP, KD, AK, ASP, WK, TI } };   // _a：測試用（直接看陣列；2026-12-21 加 SC、GAIN、AP 給 tests/zombie-fixed-blast-test.js）
}
