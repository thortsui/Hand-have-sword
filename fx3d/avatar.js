// 連機模式的隊友 3D 人形（低多邊形、扁平著色，跟森林同風格）three.js r170
// 匯出：
//   createAvatar(opts) → { obj, setPose(p), update(dt), setName(name), dispose() }
//     opts = { name, cls: 'mage'|'warrior'|'swordmaster'|'villager', color: 0xRRGGBB, mobile }
//     obj：THREE.Group，原點＝腳底、y 朝上、-z 是他面向的前方，身高約 1.7 公尺
//     setPose(p) 只記下目標，update(dt) 每格平滑過去（網路每秒只來 10～15 次也看起來順）
//     p = { yaw, pitch, hands: [左手, 右手]（null 或 21 個 [x,y,z]，身體座標：原點＝雙眼中間、x 右、y 上、-z 前，單位公尺）,
//           busy: 0～1（施法發光）, blockHp: 0～1（0＝擋怪值用完 → 變暗、半透明）, pos?: [x,y,z]（選用：父座標的位置，也幫你平滑）}
//   handPoints(shape, side, wrist, euler) → 21 個 [x,y,z]（產生測試用／預設的手；shape：open 張開、relax 放鬆、fist 握拳、sword 劍指、point 食指）
//     side 0 左手 1 右手；wrist 手腕位置（身體座標）；euler [rx, ry, rz]（YXZ 順序，以右手為準，左手自動鏡像）
//     未旋轉時：手指朝上（+y）、手心朝前（-z）、右手拇指在左邊（-x）
//   AVATAR_EYE：雙眼中間在 obj 裡的位置（obj 座標）
// 畫法：身體、頭（含職業配件）各合併成一個模型；手臂、腿、手指的「骨頭」一個 InstancedMesh，關節一個 InstancedMesh；手心一個小動態模型；名字一個 sprite
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const V3 = THREE.Vector3;
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const TAU = Math.PI * 2;

// ---------------- 身體比例（obj 座標，公尺）----------------
export const AVATAR_EYE = new V3(0, 1.6, -0.08);   // 雙眼中間：手部資料的原點
const NECK_Y = 1.5;                                 // 頭的轉軸（脖子上端）
const SH = { x: 0.2, y: 1.41, z: 0.01 };            // 肩膀
const L_UP = 0.29, L_FORE = 0.27;                   // 上臂、前臂長
const HIP = { x: 0.09, y: 0.9, z: 0.02 }, L_THIGH = 0.42, L_SHIN = 0.4;
const NAME_Y = 2.25;                                // 名字牌的高度

const SKIN = 0xe2ad8b, HAIR = 0x3a2618, STEEL = 0x9aa3b2, GOLD = 0xe8c25a, SHOE = 0x4a3222;
const CLS = {
  mage: { label: '法師', pants: 0x2b2638, fore: 'dark', foreR: 0.047 },
  warrior: { label: '魔法戰士', pants: 0x3a3f4a, fore: STEEL, foreR: 0.042 },
  swordmaster: { label: '御劍師', pants: 0x2e2a36, fore: 'dark', foreR: 0.038 },
  villager: { label: '村民', pants: 0x6b5134, fore: SKIN, foreR: 0.036 },
};

// MediaPipe 21 點的連線（21 條）
const CONN = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12], [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [0, 17], [17, 18], [18, 19], [19, 20]];
// 每個點的關節球半徑
const JR = [0.015, 0.0125, 0.0115, 0.0105, 0.0095, 0.0118, 0.0105, 0.0098, 0.009, 0.012, 0.0107, 0.01, 0.009, 0.0115, 0.0102, 0.0096, 0.0088, 0.0108, 0.0096, 0.009, 0.0082];
// 手指骨頭粗細（每條連線）：拇指粗一點、小指細一點、手掌外框粗一點
const CONN_R = CONN.map(([i, j]) => i === 0 && j === 1 || i >= 1 && j <= 4 ? 0.0122 : i === 0 || j - i === 4 ? 0.0118 : i >= 17 ? 0.0096 : 0.0106);
const JR2 = JR.map((r, i) => Math.max(r, CONN_R[Math.max(0, i - 1)] * 1.06));

// ---------------- 手的樣板（右手；手指朝上、手心朝 -z、拇指在 -x）----------------
const MCP = [[-0.024, 0.09, 0], [-0.003, 0.094, 0], [0.016, 0.089, 0], [0.033, 0.079, 0]];
const PHAL = [[0.04, 0.025, 0.02], [0.045, 0.028, 0.022], [0.042, 0.026, 0.021], [0.032, 0.02, 0.018]];
const SPREAD = [-0.13, -0.02, 0.09, 0.21];
const THUMB = {
  open: [[-0.022, 0.025, -0.005], [-0.048, 0.048, -0.012], [-0.07, 0.068, -0.014], [-0.088, 0.085, -0.014]],
  relax: [[-0.022, 0.025, -0.008], [-0.042, 0.048, -0.022], [-0.054, 0.07, -0.034], [-0.06, 0.09, -0.04]],
  tuck: [[-0.022, 0.025, -0.01], [-0.036, 0.05, -0.03], [-0.022, 0.07, -0.05], [-0.002, 0.078, -0.056]],
};
const CURL = [1.45, 1.6, 0.9], STRAIGHT = [0, 0.03, 0];
const SHAPES = {
  open: { th: 'open', sp: 1, c: [[0.05, 0.05, 0.03], [0.05, 0.05, 0.03], [0.05, 0.05, 0.03], [0.05, 0.05, 0.03]] },
  relax: { th: 'relax', sp: 0.45, c: [[0.3, 0.45, 0.3], [0.35, 0.5, 0.3], [0.4, 0.55, 0.32], [0.45, 0.6, 0.34]] },
  fist: { th: 'tuck', sp: 0.15, c: [CURL, CURL, CURL, CURL] },
  sword: { th: 'tuck', sp: 0, c: [STRAIGHT, STRAIGHT, CURL, CURL] },
  point: { th: 'tuck', sp: 0.3, c: [STRAIGHT, CURL, CURL, CURL] },
};
function handTemplate(shape) {
  const S = SHAPES[shape] || SHAPES.open, out = [new V3(0, 0, 0)];
  for (const p of THUMB[S.th]) out.push(new V3(...p));
  for (let f = 0; f < 4; f++) {
    const s = SPREAD[f] * S.sp, p = new V3(...MCP[f]); out.push(p.clone()); let a = 0;
    for (let j = 0; j < 3; j++) { a += S.c[f][j]; p.add(new V3(Math.sin(s) * Math.cos(a), Math.cos(s) * Math.cos(a), -Math.sin(a)).multiplyScalar(PHAL[f][j])); out.push(p.clone()); }
  }
  return out;
}
export function handPoints(shape = 'open', side = 1, wrist = [0, 0, 0], euler = [0, 0, 0]) {
  const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(euler[0], euler[1], euler[2], 'YXZ'));
  const w = new V3(side ? wrist[0] : -wrist[0], wrist[1], wrist[2]);   // 左手：先當右手做，最後整隻 x 鏡像
  return handTemplate(shape).map(p => { const v = p.applyQuaternion(q).add(w); return [side ? v.x : -v.x, v.y, v.z]; });
}
// 手沒資料時：手臂自然垂下、手心朝身體、拇指朝前
const REST = [handPoints('relax', 0, [-0.235, NECK_Y - 0.64 - AVATAR_EYE.y, 0.07], [0, Math.PI / 2, Math.PI]),
  handPoints('relax', 1, [0.235, NECK_Y - 0.64 - AVATAR_EYE.y, 0.07], [0, Math.PI / 2, Math.PI])];

// ---------------- 合併模型的小工具（跟森林一樣：每一面一個顏色、明暗差一點點）----------------
let seed = 1;
const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
const tmpC = new THREE.Color();
function part(geo, hex, t = {}, jit = 0.06) {
  let g = geo.index ? geo.toNonIndexed() : geo; if (g !== geo) geo.dispose();
  if (t.pre) g.translate(...t.pre);
  if (t.s) g.scale(...t.s);
  if (t.r) { const m = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(t.r[0], t.r[1], t.r[2], t.ro || 'XYZ')); g.applyMatrix4(m); }
  if (t.p) g.translate(...t.p);
  const n = g.attributes.position.count, c = new Float32Array(n * 3);
  for (let i = 0; i < n; i += 3) { tmpC.set(hex); const k = 1 + (rnd() * 2 - 1) * jit; for (let j = 0; j < 3; j++) { c[(i + j) * 3] = tmpC.r * k; c[(i + j) * 3 + 1] = tmpC.g * k; c[(i + j) * 3 + 2] = tmpC.b * k; } }
  g.setAttribute('color', new THREE.BufferAttribute(c, 3)); g.deleteAttribute('uv'); g.deleteAttribute('normal'); return g;
}
function join(ps) {
  let n = 0; for (const g of ps) n += g.attributes.position.count;
  const P = new Float32Array(n * 3), C = new Float32Array(n * 3); let o = 0;
  for (const g of ps) { P.set(g.attributes.position.array, o); C.set(g.attributes.color.array, o); o += g.attributes.position.count * 3; g.dispose(); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('color', new THREE.BufferAttribute(C, 3)); g.computeVertexNormals(); return g;
}
const cyl = (rt, rb, h, n, open) => new THREE.CylinderGeometry(rt, rb, h, n, 1, !!open);
const cone = (r, h, n) => new THREE.ConeGeometry(r, h, n);
const box = (x, y, z) => new THREE.BoxGeometry(x, y, z);
const mul = (hex, k) => tmpC.set(hex).multiplyScalar(k).getHex();
const mix = (a, b, t) => new THREE.Color(a).lerp(new THREE.Color(b), t).getHex();

// 身體（不會動的部分：腰、軀幹、脖子、職業配件）
function buildBody(cls, col, mob) {
  const dark = mul(col, 0.62), C = CLS[cls], ps = [];
  ps.push(part(cyl(0.15, 0.135, 0.16, 6), C.pants, { s: [1, 1, 0.72], p: [0, 0.95, 0.02] }));                         // 腰
  ps.push(part(cyl(0.19, 0.15, 0.48, 6), col, { s: [1, 1, 0.62], p: [0, 1.2, 0.01] }));                              // 軀幹
  ps.push(part(cyl(0.05, 0.056, 0.09, 5), SKIN, { p: [0, 1.47, 0.01] }));                                            // 脖子
  ps.push(part(cyl(0.156, 0.156, 0.05, 6), 0x5a3a22, { s: [1, 1, 0.73], p: [0, 0.99, 0.015] }));                    // 腰帶
  if (cls === 'mage') {
    ps.push(part(cyl(0.17, 0.3, 0.64, 8), dark, { s: [1, 1, 0.78], p: [0, 0.64, 0.02] }));                           // 長袍下擺
    ps.push(part(cyl(0.302, 0.31, 0.04, 8), GOLD, { s: [1, 1, 0.78], p: [0, 0.34, 0.02] }));                         // 下擺金邊
    ps.push(part(cyl(0.1, 0.13, 0.06, 6), GOLD, { s: [1, 1, 0.8], p: [0, 1.43, 0.01] }));                            // 領口
    ps.push(part(box(0.05, 0.42, 0.02), GOLD, { p: [0, 1.18, -0.115] }));                                            // 胸前的金色長條
    ps.push(part(new THREE.OctahedronGeometry(0.035, 0), 0x7ad8ff, { s: [1, 1.3, 0.6], p: [0, 1.0, -0.12] }, 0));     // 腰帶上的魔石
  } else if (cls === 'warrior') {
    for (const sd of [-1, 1]) {
      ps.push(part(new THREE.DodecahedronGeometry(0.1, 0), STEEL, { s: [1.25, 0.72, 1.05], p: [sd * 0.235, 1.46, 0.01] }));   // 肩甲
      ps.push(part(cyl(0.11, 0.13, 0.03, 7), col, { s: [1.1, 1, 0.95], p: [sd * 0.24, 1.405, 0.01] }));                      // 肩甲邊（玩家色）
    }
    ps.push(part(box(0.27, 0.24, 0.05), STEEL, { p: [0, 1.29, -0.1] }));                                             // 胸甲
    ps.push(part(new THREE.OctahedronGeometry(0.032, 0), col, { s: [1, 1.2, 0.5], p: [0, 1.29, -0.13] }));          // 胸甲中間的寶石
    ps.push(part(box(0.3, 0.16, 0.18), mul(C.pants, 1.15), { p: [0, 0.83, 0.02] }));                                 // 短裙甲
  } else if (cls === 'swordmaster') {
    ps.push(part(box(0.055, 0.66, 0.02), dark, { r: [0, 0, 0.62], p: [0, 1.2, -0.118] }));                          // 斜背帶（前）
    ps.push(part(box(0.055, 0.66, 0.02), dark, { r: [0, 0, -0.62], p: [0, 1.2, 0.135] }));                          // 斜背帶（後）
    // 背上的劍：劍鞘＋護手＋劍柄，從左下斜到右肩上
    const sw = [part(box(0.06, 0.74, 0.03), dark, { p: [0, -0.02, 0] }), part(box(0.065, 0.06, 0.035), GOLD, { p: [0, -0.39, 0] }),
      part(box(0.17, 0.028, 0.045), GOLD, { p: [0, 0.37, 0] }), part(cyl(0.016, 0.016, 0.15, 5), 0x2a1a12, { p: [0, 0.46, 0] }),
      part(new THREE.OctahedronGeometry(0.026, 0), GOLD, { p: [0, 0.55, 0] })];
    for (const g of sw) { g.rotateZ(-0.62); g.translate(0.02, 1.16, 0.16); ps.push(g); }
    ps.push(part(cyl(0.157, 0.157, 0.045, 6), col, { s: [1, 1, 0.74], p: [0, 1.04, 0.015] }));                     // 腰帶上的布（玩家色）
  } else {   // 村民
    ps.push(part(box(0.27, 0.42, 0.02), 0xc9a878, { p: [0, 1.0, -0.115] }));                                         // 圍裙
    ps.push(part(box(0.3, 0.03, 0.02), 0x8a6a44, { p: [0, 1.2, -0.115] }));
    ps.push(part(cyl(0.085, 0.1, 0.05, 6), 0xd0503a, { p: [0, 1.445, 0.0] }));                                       // 領巾
  }
  return join(ps);
}
// 頭（會跟著 pitch 轉；原點＝脖子上端）
function buildHead(cls, col, mob) {
  const dark = mul(col, 0.62), ps = [];
  const head = new THREE.IcosahedronGeometry(0.115, mob ? 0 : 1);
  ps.push(part(head, SKIN, { s: [0.95, 1.08, 1], p: [0, 0.1, 0] }, 0.04));
  ps.push(part(new THREE.SphereGeometry(0.122, 8, 4, 0, TAU, 0, Math.PI * 0.5), HAIR, { p: [0, 0.112, 0.01] }));   // 頭髮
  ps.push(part(box(0.2, 0.1, 0.08), HAIR, { p: [0, 0.09, 0.06] }));                                                  // 後腦的頭髮
  for (const sd of [-1, 1]) ps.push(part(box(0.022, 0.03, 0.012), 0x1a120c, { p: [sd * 0.042, 0.103, -0.112] }, 0)); // 眼睛
  ps.push(part(box(0.022, 0.032, 0.022), mul(SKIN, 0.9), { p: [0, 0.075, -0.115] }));                                // 鼻子
  if (cls === 'mage') {   // 尖帽：寬帽沿＋往後歪的尖錐＋金色帽帶
    ps.push(part(cyl(0.21, 0.21, 0.016, 10), dark, { p: [0, 0.185, 0.005] }));
    ps.push(part(cone(0.125, 0.36, 8), dark, { pre: [0, 0.18, 0], r: [0.3, 0, 0], p: [0, 0.19, 0.0] }));
    ps.push(part(cyl(0.127, 0.127, 0.03, 8), GOLD, { p: [0, 0.205, 0.0] }));
  } else if (cls === 'warrior') {   // 頭盔＋護鼻＋頂上的冠（玩家色）
    ps.push(part(new THREE.SphereGeometry(0.132, 8, 4, 0, TAU, 0, Math.PI * 0.5), STEEL, { p: [0, 0.12, 0.0] }));
    ps.push(part(cyl(0.134, 0.134, 0.03, 8), mul(STEEL, 0.8), { p: [0, 0.125, 0] }));
    ps.push(part(box(0.022, 0.075, 0.02), STEEL, { p: [0, 0.09, -0.13] }));
    ps.push(part(box(0.03, 0.07, 0.22), col, { p: [0, 0.27, 0.01] }));
  } else if (cls === 'swordmaster') {   // 頭帶（玩家色）＋後面兩條飄帶＋髮髻
    ps.push(part(cyl(0.124, 0.124, 0.03, 8), col, { p: [0, 0.155, 0] }));
    for (const sd of [-1, 1]) ps.push(part(box(0.03, 0.17, 0.008), col, { r: [0.35, 0, sd * 0.22], p: [sd * 0.03, 0.07, 0.135] }));
    ps.push(part(new THREE.IcosahedronGeometry(0.045, 0), HAIR, { p: [0, 0.255, 0.03] }));
  } else {   // 村民：草帽
    ps.push(part(cone(0.3, 0.07, 10), 0xd9b45a, { p: [0, 0.205, 0.0] }));
    ps.push(part(cyl(0.1, 0.12, 0.09, 8), 0xd9b45a, { p: [0, 0.255, 0.0] }));
    ps.push(part(cyl(0.122, 0.122, 0.025, 8), col, { p: [0, 0.225, 0.0] }));
  }
  return join(ps);
}

// ---------------- 名字牌 ----------------
function drawTag(cv, name, label, col, hp) {
  const x = cv.getContext('2d'), W = cv.width, H = cv.height, u = W / 256;
  x.clearRect(0, 0, W, H);
  const r = 14 * u; x.fillStyle = 'rgba(12,16,22,0.62)'; x.beginPath(); x.roundRect(2 * u, 2 * u, W - 4 * u, H - 4 * u, r); x.fill();
  x.fillStyle = '#' + new THREE.Color(col).getHexString(); x.beginPath(); x.roundRect(8 * u, 12 * u, 8 * u, 48 * u, 4 * u); x.fill();
  x.textBaseline = 'middle'; x.textAlign = 'left';
  x.font = `bold ${30 * u}px "Noto Sans TC","Microsoft JhengHei","PingFang TC","Noto Sans CJK TC",sans-serif`;
  x.lineWidth = 4 * u; x.strokeStyle = 'rgba(0,0,0,0.6)'; x.strokeText(name, 24 * u, 26 * u, W - 34 * u); x.fillStyle = '#fff'; x.fillText(name, 24 * u, 26 * u, W - 34 * u);
  x.font = `bold ${20 * u}px "Noto Sans TC","Microsoft JhengHei","PingFang TC","Noto Sans CJK TC",sans-serif`; x.fillStyle = '#d8e4f0'; x.fillText(label, 24 * u, 54 * u, W - 34 * u);
  // 擋怪值條
  const bx = 14 * u, by = 72 * u, bw = W - 28 * u, bh = 12 * u;
  x.fillStyle = 'rgba(0,0,0,0.7)'; x.beginPath(); x.roundRect(bx - 2 * u, by - 2 * u, bw + 4 * u, bh + 4 * u, 5 * u); x.fill();
  if (hp > 0) { x.fillStyle = hp > 0.5 ? '#6cff5a' : hp > 0.25 ? '#ffd23a' : '#ff5a3a'; x.beginPath(); x.roundRect(bx, by, Math.max(bh, bw * hp), bh, 4 * u); x.fill(); }
  else { x.fillStyle = '#ff8a7a'; x.font = `bold ${12 * u}px sans-serif`; x.textAlign = 'center'; x.fillText('—', W / 2, by + bh / 2); }
}

// ---------------- 人形 ----------------
export function createAvatar(opts = {}) {
  const cls = CLS[opts.cls] ? opts.cls : 'villager', C = CLS[cls], col = opts.color ?? 0x4a8cff, mob = !!opts.mobile;
  let name = String(opts.name ?? '');
  seed = 1 + Math.floor(Math.abs(col) % 9973);
  const dark = mul(col, 0.62);
  const obj = new THREE.Group(); obj.name = 'avatar';

  // 材質（身體和頭共用一個）
  const bodyMat = new THREE.MeshLambertMaterial({ vertexColors: true, flatShading: true });
  const segMat = new THREE.MeshLambertMaterial({ color: 0xffffff, flatShading: true });
  const jointMat = new THREE.MeshLambertMaterial({ color: 0xffffff, flatShading: true });
  const palmMat = new THREE.MeshLambertMaterial({ color: SKIN, flatShading: true, side: THREE.DoubleSide });
  const MATS = [bodyMat, segMat, jointMat, palmMat];

  const bodyGeo = buildBody(cls, col, mob), body = new THREE.Mesh(bodyGeo, bodyMat); obj.add(body);
  const headGeo = buildHead(cls, col, mob), headPivot = new THREE.Group(); headPivot.position.set(0, NECK_Y, 0.01); obj.add(headPivot);
  const head = new THREE.Mesh(headGeo, bodyMat); head.scale.setScalar(1.1); headPivot.add(head);   // 頭大一點，遠遠的也認得出

  // 骨頭（單位圓柱：半徑 1、高 1、沿 y）：手指 42＋手臂 4＋腿 4
  const NSEG = 42 + 4 + 4, SEG_ARM = 42, SEG_LEG = 46;
  const segGeo = new THREE.CylinderGeometry(1, 1, 1, mob ? 5 : 6, 1, false);
  const segs = new THREE.InstancedMesh(segGeo, segMat, NSEG); segs.frustumCulled = false; obj.add(segs);
  // 關節：手 42＋肩 2＋手肘 2＋手腕袖口 2＋膝蓋 2＋腳 2
  const NJ = 42 + 12, J_SH = 42, J_EL = 44, J_CUFF = 46, J_KNEE = 48, J_FOOT = 50, J_PALM = 52;
  const jointGeo = mob ? new THREE.OctahedronGeometry(1, 0) : new THREE.IcosahedronGeometry(1, 0);
  const joints = new THREE.InstancedMesh(jointGeo, jointMat, NJ); joints.frustumCulled = false; obj.add(joints);
  // 顏色
  const foreCol = C.fore === 'dark' ? dark : C.fore;
  for (let i = 0; i < 42; i++) { segs.setColorAt(i, tmpC.set(SKIN)); joints.setColorAt(i, tmpC.set(i % 21 === 0 ? mul(SKIN, 0.95) : SKIN)); }
  for (let s = 0; s < 2; s++) {
    segs.setColorAt(SEG_ARM + s * 2, tmpC.set(col)); segs.setColorAt(SEG_ARM + s * 2 + 1, tmpC.set(foreCol));
    segs.setColorAt(SEG_LEG + s * 2, tmpC.set(C.pants)); segs.setColorAt(SEG_LEG + s * 2 + 1, tmpC.set(mul(C.pants, 0.9)));
    joints.setColorAt(J_SH + s, tmpC.set(cls === 'warrior' ? STEEL : col)); joints.setColorAt(J_EL + s, tmpC.set(mix(col, foreCol, 0.5)));
    joints.setColorAt(J_CUFF + s, tmpC.set(cls === 'villager' ? mul(col, 0.85) : cls === 'warrior' ? mul(STEEL, 0.85) : GOLD));
    joints.setColorAt(J_KNEE + s, tmpC.set(C.pants)); joints.setColorAt(J_FOOT + s, tmpC.set(SHOE)); joints.setColorAt(J_PALM + s, tmpC.set(SKIN));
  }
  segs.instanceColor.needsUpdate = joints.instanceColor.needsUpdate = true;

  // 手心：每隻手 4 個三角形（0-1-5、0-5-9、0-9-13、0-13-17）
  const PALM_TRI = [[0, 1, 5], [0, 5, 9], [0, 9, 13], [0, 13, 17]];
  const palmGeo = new THREE.BufferGeometry(), palmPos = new Float32Array(2 * 4 * 9);
  palmGeo.setAttribute('position', new THREE.BufferAttribute(palmPos, 3)); palmGeo.attributes.position.setUsage(THREE.DynamicDrawUsage);
  const palm = new THREE.Mesh(palmGeo, palmMat); palm.frustumCulled = false; obj.add(palm);

  // 施法光圈（腳底）
  const ringGeo = new THREE.RingGeometry(0.4, 0.47, mob ? 12 : 18, 1); ringGeo.rotateX(-Math.PI / 2);
  const ringMat = new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide });
  const ring = new THREE.Mesh(ringGeo, ringMat); ring.position.y = 0.02; ring.visible = false; obj.add(ring);

  // 名字牌
  const cv = document.createElement('canvas'); cv.width = mob ? 192 : 256; cv.height = cv.width * 92 / 256;
  const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace; tex.minFilter = THREE.LinearFilter; tex.generateMipmaps = false;
  const tagMat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false, depthWrite: false });
  const tag = new THREE.Sprite(tagMat); tag.position.set(0, NAME_Y, 0); tag.renderOrder = 50;
  const TAG_W = 0.72, TAG_H = TAG_W * 92 / 256; tag.scale.set(TAG_W, TAG_H, 1); obj.add(tag);
  const _wp = new V3(), _cp = new V3();
  tag.onBeforeRender = (r, s, cam) => {   // 名字牌大小跟距離走：近的不會擋臉、遠的不會小到看不見
    tag.getWorldPosition(_wp); cam.getWorldPosition(_cp); const k = Math.max(0.55, Math.pow(_wp.distanceTo(_cp) / 6, 0.85));
    tag.scale.set(TAG_W * k, TAG_H * k, 1); tag.updateMatrixWorld();
  };
  let tagHp = -1;
  const redrawTag = hp => { const q = Math.round(clamp(hp, 0, 1) * 40); if (q === tagHp) return; tagHp = q; drawTag(cv, name, C.label, col, q / 40); tex.needsUpdate = true; };

  // ---- 目標與目前狀態 ----
  const tgt = new Float32Array(126), cur = new Float32Array(126);
  const loadRest = (arr, h) => { for (let i = 0; i < 21; i++) for (let k = 0; k < 3; k++) arr[(h * 21 + i) * 3 + k] = REST[h][i][k]; };
  loadRest(tgt, 0); loadRest(tgt, 1); cur.set(tgt);
  const st = { yaw: 0, pitch: 0, busy: 0, hp: 1, tYaw: 0, tPitch: 0, tBusy: 0, tHp: 1, dim: 0, t: 0, walk: 0, phase: 0, tPos: null, last: null, first: true, transp: false };

  function setPose(p = {}) {
    if (Number.isFinite(p.yaw)) st.tYaw = p.yaw;
    if (Number.isFinite(p.pitch)) st.tPitch = clamp(p.pitch, -1.2, 1.2);
    if (Number.isFinite(p.busy)) st.tBusy = clamp(p.busy, 0, 1);
    if (Number.isFinite(p.blockHp)) st.tHp = clamp(p.blockHp, 0, 1);
    if (p.pos && Number.isFinite(p.pos[0])) st.tPos = (st.tPos || new V3()).set(p.pos[0], p.pos[1], p.pos[2]);
    if ('hands' in p) for (let h = 0; h < 2; h++) {
      const H = p.hands && p.hands[h];
      let ok = Array.isArray(H) && H.length >= 21;
      if (ok) for (let i = 0; i < 21 && ok; i++) { const q = H[i]; ok = !!q && Number.isFinite(q[0]) && Number.isFinite(q[1]) && Number.isFinite(q[2]); }
      if (ok) for (let i = 0; i < 21; i++) for (let k = 0; k < 3; k++) tgt[(h * 21 + i) * 3 + k] = H[i][k];
      else loadRest(tgt, h);
    }
    if (st.first) {   // 第一次：直接到位，不要從預設姿勢滑過去
      st.first = false; st.yaw = st.tYaw; st.pitch = st.tPitch; st.busy = st.tBusy; st.hp = st.tHp; st.dim = st.tHp <= 0.001 ? 1 : 0; cur.set(tgt);
      if (st.tPos) obj.position.copy(st.tPos);
    }
  }

  // ---- 每格更新 ----
  const m4 = new THREE.Matrix4(), q4 = new THREE.Quaternion(), sv = new V3(), UP = new V3(0, 1, 0);
  const a = new V3(), b = new V3(), d = new V3(), mid = new V3(), P = Array.from({ length: 42 }, () => new V3());
  const ax = new V3(), ay = new V3(), az = new V3(), S = new V3(), W = new V3(), E = new V3(), pole = new V3(), perp = new V3(), hipP = new V3(), knee = new V3(), ank = new V3();
  function seg(i, p0, p1, r) {
    d.subVectors(p1, p0); const len = d.length();
    if (len < 1e-5) { m4.makeScale(0, 0, 0); segs.setMatrixAt(i, m4); return; }
    mid.addVectors(p0, p1).multiplyScalar(0.5); q4.setFromUnitVectors(UP, d.divideScalar(len)); sv.set(r, len, r);
    m4.compose(mid, q4, sv); segs.setMatrixAt(i, m4);
  }
  function joint(i, p, sx, sy = sx, sz = sx, q = null) { sv.set(sx, sy, sz); m4.compose(p, q || q4.identity(), sv); joints.setMatrixAt(i, m4); }
  const wrap = x => Math.atan2(Math.sin(x), Math.cos(x));

  function update(dt = 1 / 60) {
    dt = clamp(dt, 0, 0.1); st.t += dt;
    const kH = 1 - Math.exp(-dt * 14), kY = 1 - Math.exp(-dt * 10), kS = 1 - Math.exp(-dt * 6);
    for (let i = 0; i < 126; i++) cur[i] += (tgt[i] - cur[i]) * kH;
    st.yaw += wrap(st.tYaw - st.yaw) * kY; st.pitch += (st.tPitch - st.pitch) * kY;
    st.busy += (st.tBusy - st.busy) * kS; st.hp += (st.tHp - st.hp) * kS;
    st.dim += ((st.tHp <= 0.001 ? 1 : 0) - st.dim) * kS;
    // 位置（有給 pos 才管）＋走路擺腿
    const before = st.last || obj.position.clone();
    if (st.tPos) obj.position.lerp(st.tPos, 1 - Math.exp(-dt * 10));
    const sp = dt > 0 ? Math.hypot(obj.position.x - before.x, obj.position.z - before.z) / dt : 0;
    st.last = (st.last || new V3()).copy(obj.position);
    st.walk += (clamp(sp / 1.4, 0, 1) - st.walk) * (1 - Math.exp(-dt * 5));
    st.phase += dt * (2 + sp * 4.5);

    obj.rotation.y = st.yaw; headPivot.rotation.x = st.pitch;

    // 手的點（obj 座標）
    for (let i = 0; i < 42; i++) P[i].set(cur[i * 3], cur[i * 3 + 1], cur[i * 3 + 2]).add(AVATAR_EYE);
    for (let h = 0; h < 2; h++) {
      const o = h * 21;
      for (let c = 0; c < 21; c++) seg(o + c, P[o + CONN[c][0]], P[o + CONN[c][1]], CONN_R[c]);
      for (let i = 0; i < 21; i++) joint(o + i, P[o + i], JR2[i]);
      // 手掌的厚度：一顆壓扁的多面體，方向照手腕→中指根、食指根→小指根
      ay.subVectors(P[o + 9], P[o]); const pl = ay.length(); ax.subVectors(P[o + 17], P[o + 5]); const pw = ax.length();
      if (pl > 1e-4 && pw > 1e-4) { ay.divideScalar(pl); ax.addScaledVector(ay, -ax.dot(ay)).normalize(); az.crossVectors(ax, ay);
        q4.setFromRotationMatrix(m4.makeBasis(ax, ay, az)); a.copy(P[o]).add(P[o + 5]).add(P[o + 9]).add(P[o + 17]).multiplyScalar(0.25);
        joint(J_PALM + h, a, pw * 0.62, pl * 0.56, 0.0135, q4); } else joint(J_PALM + h, P[o], 0);
      // 手臂：兩段 IK，手肘往下、往外、稍微往後
      const sd = h ? 1 : -1; S.set(sd * SH.x, SH.y, SH.z); W.copy(P[o]);
      d.subVectors(W, S); let dist = Math.max(d.length(), 0.05); d.normalize();
      const Lsum = L_UP + L_FORE;
      if (dist >= Lsum * 0.999) E.copy(S).addScaledVector(d, dist * L_UP / Lsum);   // 伸直（太遠就拉長）
      else {
        dist = Math.max(dist, Math.abs(L_UP - L_FORE) + 0.01);
        const x = (L_UP * L_UP - L_FORE * L_FORE + dist * dist) / (2 * dist), hh = Math.sqrt(Math.max(0, L_UP * L_UP - x * x));
        pole.set(sd * 0.5, -1, 0.35); perp.copy(pole).addScaledVector(d, -pole.dot(d));
        if (perp.lengthSq() < 1e-6) { perp.set(sd, 0, 0.3); perp.addScaledVector(d, -d.dot(perp)); }
        perp.normalize(); E.copy(S).addScaledVector(d, x).addScaledVector(perp, hh);
      }
      seg(SEG_ARM + h * 2, S, E, 0.052); seg(SEG_ARM + h * 2 + 1, E, W, C.foreR);
      joint(J_SH + h, S, cls === 'warrior' ? 0.07 : 0.062); joint(J_EL + h, E, C.foreR * 1.08);
      // 手腕袖口：在前臂上靠近手腕的地方
      a.subVectors(E, W); const fl = a.length(); a.multiplyScalar(fl > 1e-5 ? Math.min(0.045, fl * 0.4) / fl : 0).add(W);
      q4.setFromUnitVectors(UP, b.subVectors(W, E).normalize()); if (mob) joint(J_CUFF + h, a, 0); else joint(J_CUFF + h, a, C.foreR * 1.18, 0.022, C.foreR * 1.18, q4);   // 手機版的八面體壓扁會變尖刺 → 不畫
      // 手心
      for (let t = 0; t < 4; t++) for (let v = 0; v < 3; v++) { const p = P[o + PALM_TRI[t][v]], k = ((h * 4 + t) * 3 + v) * 3; palmPos[k] = p.x; palmPos[k + 1] = p.y; palmPos[k + 2] = p.z; }
      // 腿：走路時前後擺、膝蓋往後彎
      const ph = st.phase * 1 + (h ? Math.PI : 0), sw = Math.sin(ph) * 0.42 * st.walk, bend = (0.08 + Math.max(0, Math.sin(ph + 1.3)) * 0.7) * st.walk + 0.04;
      hipP.set(sd * HIP.x, HIP.y, HIP.z);
      knee.set(sd * (HIP.x + 0.005), HIP.y - Math.cos(sw) * L_THIGH, HIP.z - Math.sin(sw) * L_THIGH);
      ank.set(sd * (HIP.x + 0.01), knee.y - Math.cos(sw - bend) * L_SHIN, knee.z - Math.sin(sw - bend) * L_SHIN);
      const lift = Math.max(0, 0.08 - ank.y); ank.y += lift; knee.y += lift * 0.5;
      seg(SEG_LEG + h * 2, hipP, knee, 0.066); seg(SEG_LEG + h * 2 + 1, knee, ank, 0.056);
      joint(J_KNEE + h, knee, 0.06);
      a.set(ank.x, Math.max(0.035, ank.y - 0.045), ank.z - 0.05); joint(J_FOOT + h, a, 0.055, 0.038, 0.11);
    }
    segs.instanceMatrix.needsUpdate = joints.instanceMatrix.needsUpdate = true;
    palmGeo.attributes.position.needsUpdate = true; palmGeo.computeVertexNormals(); palmGeo.computeBoundingSphere();

    // 施法發光
    const pulse = 0.82 + 0.18 * Math.sin(st.t * 9), bz = st.busy * pulse;
    bodyMat.emissive.set(col).multiplyScalar(bz * 0.12); jointMat.emissive.set(col).multiplyScalar(bz * 0.4); segMat.emissive.set(col).multiplyScalar(bz * 0.14);
    palmMat.emissive.set(col).multiplyScalar(bz * 0.25);
    ring.visible = st.busy > 0.02; ringMat.opacity = st.busy * 0.75 * pulse * (1 - st.dim * 0.6); ring.rotation.y = st.t * 1.4; ring.scale.setScalar(1 + 0.06 * Math.sin(st.t * 5));
    // 擋怪值用完：變暗＋半透明
    const dim = st.dim, op = 1 - 0.45 * dim, shade = 1 - 0.45 * dim, tr = dim > 0.01;
    for (const m of MATS) {
      if (m === palmMat) m.color.set(SKIN).multiplyScalar(shade); else m.color.setScalar(shade);
      m.opacity = op; if (m.transparent !== tr) { m.transparent = tr; m.needsUpdate = true; }
    }
    tagMat.opacity = 1 - 0.35 * dim;
    redrawTag(st.hp);
  }

  function setName(n) { name = String(n ?? ''); tagHp = -1; redrawTag(st.hp); }

  function dispose() {
    obj.removeFromParent();
    for (const g of [bodyGeo, headGeo, segGeo, jointGeo, palmGeo, ringGeo]) g.dispose();
    for (const m of [...MATS, ringMat, tagMat]) m.dispose();
    tex.dispose(); segs.dispose(); joints.dispose();
  }

  update(0);
  return { obj, setPose, update, setName, dispose };
}
