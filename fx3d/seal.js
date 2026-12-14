// 手心法陣（陰陽道風格）three.js r170
// 匯出：createPalmSeal(opts) → { obj, update(t, dt, { fade }), dispose() }（手心小法印，三層錯開）
//       createWardSeal({ el, mobile, order }) → { obj, ring, star, inner, update(t, age, fade, dt), dispose() }（結界／光之盾的大法陣，給 index.html 的 makeSeal 用）
//   opts = { el: 0 火 1 冰 2 雷 3 風 4 土 5 金, el2?: 第二元素（融合）, kind, mobile, scale=1, order=40 }
// 法陣在本地 XY 平面、面向 +Z，直徑約 1。遊戲把 +Z 對齊手心法線。
// 結構（由後往前，Z 方向分層，各層不同速度／方向旋轉）：
//   靈氣環（元素專屬：火焰、冰稜、雷霧、塵沙、金光）→ 細符文帶 → 九字外環 → 雙線五芒星 → 內環刻度＋招式圖樣 → 中心大字
//   ＋邊緣往 +Z 升起的細光柱、光點；元素小特效（火星、霜花、電弧、氣流帶、碎砂、金星）
// 貼圖：canvas 一次畫三個通道（R＝清楚線條、G＝暗色描邊／遮擋、B＝柔光），依 層＋元素＋kind 快取。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { SEAL } from './fxpalette.js';   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js（快速版特效也讀同一張表），數值跟原本寫死的一樣

const PREMUL = { transparent: true, depthWrite: false, depthTest: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const fract = x => x - Math.floor(x);
const hash = n => fract(Math.sin(n * 127.1 + 311.7) * 43758.5453);
const TAU = Math.PI * 2;
// ── 效能：品質係數。主程式每格把目前的品質寫在 globalThis.__fxq（1＝全品質，慢的時候往下降到約 0.4；沒設定＝1）──
//   只有「背景雜訊類」的層跟著降（火舌的第二層雜訊、舊版靈氣環的 fbm 層數），都是 uniform → 不會重編著色器；符字、線條、描邊完全不動
const fxq = () => { const q = globalThis.__fxq; return typeof q === 'number' && q > 0 ? Math.min(1, q) : 1; };
const fxOc = () => clamp((fxq() - 0.45) / 0.35, 0, 1);   // 品質 0.8 以上第二層雜訊照算；0.45 以下不算（中間漸變，不會突然跳一下）
// ── 效能：整組回收。法印／結界播完時不把材質、幾何丟掉，整組（群組＋網格＋材質）收進池子；下次同一種（同元素、同手機版…）直接拿出來，
//   把每個物件的位置／旋轉／縮放／可見／renderOrder 和每個數字 uniform 還原成剛建好時的值再用 → 施放那一格不必重建材質、幾何、上傳頂點
//   每種最多留 SPOOL_MAX 組，超過的照舊釋放；回傳給主程式的是一次性的「租約」（dispose 兩次、或舊的租約之後還被 update 都不會動到下一位使用者）
const SPOOL = new Map(), SPOOL_MAX = 4;
const PLANE1 = new THREE.PlaneGeometry(1, 1);   // 效能：所有光片共用一個方片（模組層級，永遠不釋放）
function snapB(B, ord) {   // 記下剛建好時的狀態（renderOrder 記成相對於 order 的值：主程式的 fx3dOrder 會整組加一個基數）
  B.snap = []; B.obj.traverse(o => { const u = [], U = o.material && o.material.uniforms; if (U) for (const k in U) if (typeof U[k].value === 'number') u.push(k, U[k].value);
    B.snap.push({ o, p: o.position.clone(), q: o.quaternion.clone(), s: o.scale.clone(), v: o.visible, ro: o === B.obj ? 0 : o.renderOrder - ord, u }); });
}
function restoreB(B, ord) {
  for (const e of B.snap) { const o = e.o, U = o.material && o.material.uniforms; o.position.copy(e.p); o.quaternion.copy(e.q); o.scale.copy(e.s); o.visible = e.v; o.renderOrder = o === B.obj ? 0 : ord + e.ro;
    for (let i = 0; i < e.u.length; i += 2) U[e.u[i]].value = e.u[i + 1]; }
}
function takeB(key, ord, build) { const a = SPOOL.get(key); let B = a && a.pop(); if (B) restoreB(B, ord); else { B = build(); B.key = key; snapB(B, ord); } return B; }
function giveB(B) { B.obj.removeFromParent(); let a = SPOOL.get(B.key); if (!a) SPOOL.set(B.key, a = []); if (a.length < SPOOL_MAX) a.push(B); else B.kill(); }

// 元素顏色（主色）與中心字
// V0.1.27：元素色改 B §4 色票（唯一來源）；金（光之盾／玩家）＝舊金 #C8A860（A §1.4，不是亮黃）
const COL = SEAL;   // 表在 fx3d/fxpalette.js（SEAL）：火、冰、雷、風、土、金
const CH = ['火', '冰', '雷', '風', '土', '陣'];
const FIVE = [0xff6a1a, 0x8fd8ff, 0x9b7bff, 0x9ef0d8, 0xe6b04a];
// 每一招：中心字下方的小字、刻度數
const KIND = {
  orb: ['球', 24], bolt: ['矢', 36], spread: ['散', 30], meteor: ['隕', 27], orbit: ['環', 40], rain: ['雨', 48], pillar: ['柱', 32],
  vortex: ['渦', 33], nova: ['爆', 60], ward: ['結', 24], fuse: ['合', 50], cannon: ['砲', 42], ult: ['極', 72], stance: ['構', 64],
};
const FONT = '"Noto Serif TC","PMingLiU","MingLiU","Songti TC","BiauKai","DFKai-SB","Noto Serif JP",serif';
const TINY = '急急如律令天地玄黄日月星辰青龍白虎朱雀玄武勅令元始安鎮普告萬靈岳瀆真官土地祇靈';

// ---------------- canvas 貼圖（三通道）----------------
const TEX = new Map();
function canvasTex(key, N, draw, pp = null) {
  if (TEX.has(key)) return TEX.get(key);
  const cv = document.createElement('canvas'); cv.width = cv.height = N;
  const x = cv.getContext('2d'), c = N / 2, U = N / 1024;
  x.fillStyle = '#000'; x.fillRect(0, 0, N, N);
  x.globalCompositeOperation = 'lighter'; x.translate(c, c); x.lineCap = x.lineJoin = 'round';
  // 三個筆刷：G＝描邊（加粗、微糊）、B＝柔光（加粗、大糊）、R＝線條（清楚）；pp 可覆蓋 [描邊加寬, 描邊糊, 柔光加寬, 柔光糊, 柔光強度]
  const [oE, oB, gE, gB, gA] = pp || [7, 5, 4, 20, 0.75];
  const passes = [
    { col: 'rgb(0,255,0)', ext: oE, blur: oB, alpha: 1, name: 'o' },
    { col: 'rgb(0,0,255)', ext: gE, blur: gB, alpha: gA, name: 'g' },
    { col: 'rgb(255,0,0)', ext: 0, blur: 0, alpha: 1, name: 'l' },
  ];
  for (const P of passes) {
    x.save(); x.strokeStyle = x.fillStyle = P.col; x.shadowColor = P.col; x.shadowBlur = P.blur * U; x.globalAlpha = P.alpha;
    const g = {
      x, c, U, pass: P.name,
      lw(w) { x.lineWidth = (w + P.ext) * U; },
      circ(r, w) { g.lw(w); x.beginPath(); x.arc(0, 0, r * c, 0, TAU); x.stroke(); },
      dot(px, py, r) { x.beginPath(); x.arc(px * c, py * c, r * c + P.ext * 0.5 * U, 0, TAU); x.fill(); },
      poly(pts, w, closed = false) { g.lw(w); x.beginPath(); pts.forEach((p, i) => i ? x.lineTo(p[0] * c, p[1] * c) : x.moveTo(p[0] * c, p[1] * c)); if (closed) x.closePath(); x.stroke(); },
      fillPoly(pts) { x.beginPath(); pts.forEach((p, i) => i ? x.lineTo(p[0] * c, p[1] * c) : x.moveTo(p[0] * c, p[1] * c)); x.closePath(); x.fill(); if (P.ext) { g.lw(0); x.stroke(); } },
      txt(s, px, py, size) { x.font = `bold ${Math.round(size * c)}px ${FONT}`; x.textAlign = 'center'; x.textBaseline = 'middle';
        if (P.ext) { x.lineWidth = P.ext * 1.3 * U; x.strokeText(s, px * c, py * c); } x.fillText(s, px * c, py * c); },
      wash(r, v) { if (P.name !== 'o') return; x.save(); x.shadowBlur = 0; x.globalAlpha = 1; x.fillStyle = `rgb(0,${v},0)`; x.beginPath(); x.arc(0, 0, r * c, 0, TAU); x.fill(); x.restore(); },
      star(R, w, rot = 0) { const P5 = Array.from({ length: 5 }, (_, j) => { const a = -Math.PI / 2 + rot + j * TAU / 5; return [Math.cos(a) * R, Math.sin(a) * R]; });
        g.poly([0, 2, 4, 1, 3].map(k => P5[k]), w, true); return P5; },
      // 在角度 a、半徑 r 的地方，以「往外＝-y」的局部座標畫圖
      at(a, r, fn) { x.save(); x.rotate(a + Math.PI / 2); x.translate(0, -r * c); fn(); x.restore(); },
    };
    draw(g); x.restore();
  }
  const t = new THREE.CanvasTexture(cv); t.anisotropy = 4; t.colorSpace = THREE.NoColorSpace; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter;
  TEX.set(key, t); return t;
}

// 細符文帶（最外圈小字）
function drawBand(g, mobile) {
  g.circ(0.995, 2.5); g.circ(0.985, 1); g.circ(0.905, 2);
  const n = mobile ? 40 : 56;
  for (let j = 0; j < n; j++) { const a = j / n * TAU; g.at(a, 0.946, () => g.txt(TINY[j % TINY.length], 0, 0, 0.05)); }
  for (let j = 0; j < 120; j++) { const a = j / 120 * TAU; g.poly([[Math.cos(a) * 0.985, Math.sin(a) * 0.985], [Math.cos(a) * 0.995, Math.sin(a) * 0.995]], 1); }
}
// 九字外環
function drawRing(g) {
  g.wash(0.99, 45);   // 整片極淡的暗底：亮背景上更清楚
  g.circ(0.885, 6); g.circ(0.862, 1.5);
  const T = '臨兵鬥者皆陣列在前';
  for (let j = 0; j < 9; j++) {
    g.at(j / 9 * TAU, 0.776, () => g.txt(T[j], 0, 0, 0.112));
    g.at((j + 0.5) / 9 * TAU, 0.776, () => { g.fillPoly([[0, -0.034], [0.02, 0], [0, 0.034], [-0.02, 0]]); g.dot(0, -0.058, 0.007); g.dot(0, 0.058, 0.007); });
  }
  g.circ(0.69, 1.5);
  for (let j = 0; j < 72; j++) { const a = j / 72 * TAU; g.dot(Math.cos(a) * 0.671, Math.sin(a) * 0.671, 0.0055); }
  g.circ(0.648, 4);
}
// 雙線五芒星（融合＝雙五芒星）
function drawStar(g, dbl) {
  const R = 0.615; g.circ(R, 3);
  const P = g.star(R, 7); g.star(R * 0.885, 2);
  for (const q of P) { g.lw(3); g.x.beginPath(); g.x.arc(q[0] * g.c, q[1] * g.c, 0.045 * g.c, 0, TAU); g.x.stroke(); g.dot(q[0], q[1], 0.016); }
  if (dbl) { const Q = g.star(R * 0.97, 4.5, Math.PI / 5); g.star(R * 0.86, 1.5, Math.PI / 5); for (const q of Q) g.dot(q[0] * 1.06, q[1] * 1.06, 0.02); }
}
// 內環刻度＋招式專屬圖樣（放在五芒星的五個空隙裡）
function drawInner(g, kind) {
  const lw0 = g.lw; g.lw = w => lw0(w * 1.6);
  const [, ticks] = KIND[kind] || KIND.orb;
  g.circ(0.322, 2.2); g.circ(0.265, 1.2);
  for (let j = 0; j < ticks; j++) { const a = j / ticks * TAU, L = j % 3 === 0 ? 0.315 : 0.296;
    g.poly([[Math.cos(a) * 0.27, Math.sin(a) * 0.27], [Math.cos(a) * L, Math.sin(a) * L]], j % 3 === 0 ? 2.2 : 1.3); }
  const gaps = k => -Math.PI / 2 + Math.PI / 5 + k * TAU / 5, GR = 0.44;
  const each = fn => { for (let k = 0; k < 5; k++) g.at(gaps(k), GR, () => fn(k)); };
  const arrow = (x0, y0, x1, y1, w = 2.4) => { g.poly([[x0, y0], [x1, y1]], w); const a = Math.atan2(y1 - y0, x1 - x0), h = 0.032;
    g.fillPoly([[x1 + Math.cos(a) * 0.012, y1 + Math.sin(a) * 0.012], [x1 - Math.cos(a - 0.45) * h, y1 - Math.sin(a - 0.45) * h], [x1 - Math.cos(a + 0.45) * h, y1 - Math.sin(a + 0.45) * h]]); };
  const ring = (px, py, r, w = 2) => { g.lw(w); g.x.beginPath(); g.x.arc(px * g.c, py * g.c, r * g.c, 0, TAU); g.x.stroke(); };
  switch (kind) {
    case 'orb': g.circ(GR, 1.2); each(() => { ring(0, 0, 0.042, 2.4); g.dot(0, 0, 0.016); }); break;
    case 'bolt': each(() => { arrow(0, 0.07, 0, -0.07); g.poly([[-0.02, 0.085], [0, 0.065], [0.02, 0.085]], 1.6); }); break;
    case 'spread': each(() => { for (const s of [-0.5, 0, 0.5]) arrow(0, 0.06, Math.sin(s) * 0.11, 0.06 - Math.cos(s) * 0.11, 1.8); g.dot(0, 0.06, 0.012); }); break;
    case 'meteor': each(() => { g.poly([[-0.05, -0.02], [0.05, -0.02], [0, 0.075]], 2.4, true); g.fillPoly([[-0.022, 0.0], [0.022, 0.0], [0, 0.04]]);
      for (const s of [-0.03, 0, 0.03]) g.poly([[s, -0.045], [s * 1.4, -0.085 - Math.abs(s) * 0.4]], 1.4); }); break;
    case 'orbit': g.circ(GR, 1.6); g.circ(GR + 0.02, 0.8); each(() => { ring(0, 0, 0.034, 2.2); g.dot(0, 0, 0.013); g.dot(0.05, 0, 0.007); g.dot(-0.05, 0, 0.007); }); break;
    case 'rain': for (let j = 0; j < 40; j++) { const a = j / 40 * TAU; g.poly([[Math.cos(a) * 0.505, Math.sin(a) * 0.505], [Math.cos(a + 0.06) * 0.505, Math.sin(a + 0.06) * 0.505]], 1.2); }
      each(() => { for (const s of [-0.036, 0, 0.036]) { g.poly([[s, -0.06 + Math.abs(s)], [s, 0.03 + Math.abs(s)]], 1.6); g.fillPoly([[s - 0.011, 0.035 + Math.abs(s)], [s + 0.011, 0.035 + Math.abs(s)], [s, 0.06 + Math.abs(s)]]); } }); break;
    case 'pillar': for (let j = 0; j < 40; j++) { const a = j / 40 * TAU, r1 = j % 2 ? 0.46 : 0.52; g.poly([[Math.cos(a) * 0.335, Math.sin(a) * 0.335], [Math.cos(a) * r1, Math.sin(a) * r1]], j % 2 ? 1 : 1.8); }
      each(() => { g.poly([[-0.016, 0.05], [-0.016, -0.06], [0.016, -0.06], [0.016, 0.05]], 2, true); g.dot(0, -0.08, 0.012); }); break;
    case 'vortex': for (let arm = 0; arm < 3; arm++) { const pts = []; for (let s = 0; s <= 40; s++) { const u = s / 40, r = 0.27 + u * 0.27, a = arm * TAU / 3 + u * 3.6; pts.push([Math.cos(a) * r, Math.sin(a) * r]); } g.poly(pts, 2.6);
        const pts2 = pts.map(([px, py]) => { const r = Math.hypot(px, py), a = Math.atan2(py, px) + 0.16; return [Math.cos(a) * r * 0.98, Math.sin(a) * r * 0.98]; }); g.poly(pts2, 1); } break;
    case 'nova': each(() => { g.dot(0, 0, 0.016); for (let j = 0; j < 8; j++) { const a = j / 8 * TAU, L = j % 2 ? 0.045 : 0.075; g.fillPoly([[Math.cos(a) * L, Math.sin(a) * L], [Math.cos(a + 0.35) * 0.02, Math.sin(a + 0.35) * 0.02], [Math.cos(a - 0.35) * 0.02, Math.sin(a - 0.35) * 0.02]]); } });
      for (let j = 0; j < 60; j++) { const a = j / 60 * TAU; g.poly([[Math.cos(a) * 0.5, Math.sin(a) * 0.5], [Math.cos(a) * 0.53, Math.sin(a) * 0.53]], 1.2); } break;
    case 'ward': { const hex = (R, rot) => Array.from({ length: 6 }, (_, j) => { const a = rot + j * TAU / 6; return [Math.cos(a) * R, Math.sin(a) * R]; });
      const H1 = hex(0.5, -Math.PI / 2); g.poly([H1[0], H1[2], H1[4]], 2, true); g.poly([H1[1], H1[3], H1[5]], 2, true); g.poly(hex(0.5, -Math.PI / 2), 1.2, true);
      each(() => g.poly(hex(0.03, 0), 2, true)); break; }
    case 'fuse': g.circ(GR, 1); each(() => { ring(-0.022, 0, 0.036, 2); ring(0.022, 0, 0.036, 2); g.dot(0, 0, 0.01); }); break;
    case 'cannon': g.circ(0.5, 3.5); g.circ(0.515, 1); each(() => { for (const y of [0.05, 0.005, -0.04]) g.poly([[-0.045, y + 0.03], [0, y - 0.015], [0.045, y + 0.03]], 2.6); }); break;
    case 'ult': g.circ(GR + 0.055, 1); each(k => { ring(0, 0, 0.05, 2.4); g.txt('火冰雷風土'[k], 0, 0.003, 0.06); }); break;
    case 'stance': { const TRI = [7, 0, 1, 6, 2, 5, 3, 4];   // 八卦（陽爻＝實線、陰爻＝斷線）
      for (let j = 0; j < 8; j++) g.at(j / 8 * TAU, 0.45, () => { for (let b = 0; b < 3; b++) { const y = -0.03 + b * 0.03, yang = (TRI[j] >> b) & 1;
        if (yang) g.poly([[-0.045, y], [0.045, y]], 3); else { g.poly([[-0.045, y], [-0.01, y]], 3); g.poly([[0.01, y], [0.045, y]], 3); } } });
      break; }
  }
}
// 中心大字（貼圖範圍＝半徑 0.25）
function drawCenter(g, el, el2, kind) {
  g.wash(0.95, 50);
  g.circ(0.94, 6); g.circ(0.82, 1.8);
  for (let j = 0; j < 12; j++) { const a = j / 12 * TAU; g.dot(Math.cos(a) * 0.88, Math.sin(a) * 0.88, 0.012); }
  if (el2 != null && el2 !== el) { g.txt(CH[el], -0.31, -0.08, 0.5); g.txt(CH[el2], 0.31, -0.08, 0.5); g.poly([[0, -0.36], [0, 0.18]], 1.5); }
  else g.txt(CH[el], 0, -0.1, 0.92);
  const [sub] = KIND[kind] || KIND.orb;
  g.txt(sub, 0, 0.58, 0.22); g.poly([[-0.4, 0.58], [-0.17, 0.58]], 1.6); g.poly([[0.17, 0.58], [0.4, 0.58]], 1.6);
}

// ---------------- 光片 shader ----------------
const LAYER_VS = `varying vec2 vUv; varying vec2 vP; uniform float uSz;
void main(){ vUv = uv; vP = position.xy * uSz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const LAYER_FS = `uniform sampler2D map; uniform vec3 uCol, uCol2; uniform vec3 uFive[5]; uniform float uOp, uRev, uSplit, uFlash, uT, uSweep;
varying vec2 vUv; varying vec2 vP;
void main(){
  vec3 tx = texture2D(map, vUv).rgb; float line = tx.r, outl = tx.g, glow = tx.b;
  float r = length(vP), ang = atan(vP.y, vP.x);
  float show = 1.0 - smoothstep(uRev - 0.025, uRev, r);
  float front = exp(-pow((r - uRev) / 0.03, 2.0)) * step(uRev, 0.9);
  vec3 c = uCol;
  if (uSplit > 0.5 && uSplit < 1.5) c = mix(uCol, uCol2, smoothstep(-0.004, 0.004, vP.x));
  if (uSplit > 1.5) { float s = fract((ang + 1.5708 - 0.6283) / 6.2831853 + 1.0) * 5.0; int i = int(floor(s)); float f = fract(s);
    vec3 a = uFive[0], b = uFive[1];
    for (int k = 0; k < 5; k++) { if (k == i) { a = uFive[k]; b = uFive[k == 4 ? 0 : k + 1]; } }
    c = mix(a, b, smoothstep(0.85, 1.0, f)); }
  float sw = 0.82 + 0.18 * sin(ang * uSweep - uT * 2.2) + uFlash;   // 光沿著符文一圈圈流動
  vec3 lineC = mix(c, vec3(1.0), 0.25 + 0.5 * line * line);
  vec3 rgb = c * glow * 0.7 * sw + lineC * line * 1.05 * sw + vec3(1.0) * front * (line + glow * 0.5) * 1.2;
  float a = max(outl * 0.72, line * 0.5);
  float k = show * uOp; if (k * (a + glow) < 0.002) discard;
  gl_FragColor = vec4(rgb * k, a * k);
}`;

// ---------------- 靈氣環 shader（元素專屬）----------------
const NOISE = `
float h21(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float n2(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(h21(i), h21(i + vec2(1, 0)), f.x), mix(h21(i + vec2(0, 1)), h21(i + vec2(1, 1)), f.x), f.y); }
// 效能：層數改成 uniform（uOct＝原本的層數、uOd＝正規化的分母 1-0.5^層數、uOq＝依品質係數實際要算到第幾層；以前是 define）。
//   uOq＝uOct 時跟原本完全一樣；品質降低時後面的層慢慢淡成平均值 0.5（亮度不變、只是較粗），整層淡完就不算
float fbm(vec2 p){ float s = 0.0, a = 0.5; for (int i = 0; i < 4; i++) { float fi = float(i); if (fi >= uOct) break; float w = uOq - fi;
  if (w >= 1.0) s += a * n2(p); else if (w > 0.0) s += a * mix(0.5, n2(p), w); else s += a * 0.5; p = p * 2.03 + vec2(1.7, 9.2); a *= 0.5; } return s / uOd; }
// x 方向有週期（繞圓一圈接得起來）的雜訊
float n2p(vec2 p, float per){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); vec2 j = vec2(mod(i.x + 1.0, per), i.y); i.x = mod(i.x, per);
  return mix(mix(h21(i), h21(vec2(j.x, i.y)), f.x), mix(h21(i + vec2(0, 1)), h21(vec2(j.x, i.y + 1.0)), f.x), f.y); }
float fbmP(vec2 p, float per){ float s = 0.0, a = 0.5; for (int i = 0; i < 4; i++) { float fi = float(i); if (fi >= uOct) break; float w = uOq - fi;
  if (w >= 1.0) s += a * n2p(p, per); else if (w > 0.0) s += a * mix(0.5, n2p(p, per), w); else s += a * 0.5; p = p * 2.0 + vec2(0.0, 7.3); per *= 2.0; a *= 0.5; } return s / uOd; }`;
const AURA_VS = `varying vec2 vP; void main(){ vP = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const AURA_FS = `uniform float uT, uOp, uRev, uMode, uOct, uOd, uOq; uniform vec3 uCol; varying vec2 vP;` + NOISE + `
void main(){
  float r = length(vP), ang = atan(vP.y, vP.x); vec2 dir = vP / max(r, 1e-4);
  float d = (r - 0.5) / 0.2;
  vec3 rgb = vec3(0.0); float al = 0.0;
  float u01 = ang / 6.2831853 + 0.5;
  if (uMode < 0.5) {            // 火：一圈往外竄的細火舌（角度方向有週期，整圈都有）
    float w = fbmP(vec2(u01 * 12.0, r * 4.0 - uT * 1.3), 12.0);
    vec2 q = vec2(u01 * 44.0 + (w - 0.5) * 5.0, r * 10.0 - uT * 3.2);
    float n = fbmP(q, 44.0);
    float dens = n * 1.45 + w * 0.35 - max(d, 0.0) * 1.15 - 0.42;
    float m = smoothstep(0.0, 0.5, dens) * smoothstep(-0.32, 0.0, d);
    float hot = smoothstep(0.1, 0.9, dens);
    vec3 col = mix(vec3(0.5, 0.05, 0.01), vec3(1.0, 0.36, 0.05), smoothstep(0.0, 0.4, hot));
    col = mix(col, vec3(1.0, 0.78, 0.42), smoothstep(0.55, 1.0, hot));
    rgb = col * m * 1.05; al = m * 0.3;
  } else if (uMode < 1.5) {     // 冰：一圈冰稜＋寒霧
    float ca = (ang / 6.2831853 + 0.5) * 44.0, id = floor(ca), f = fract(ca) - 0.5;
    float h = h21(vec2(id, 3.1)), L = 0.25 + 0.75 * h * h;
    float wd = (1.0 - clamp(d / L, 0.0, 1.0)) * 0.36;
    float spike = (1.0 - smoothstep(wd - 0.05, wd, abs(f + (h - 0.5) * 0.2))) * step(0.0, d) * step(d, L);
    float edge = spike * smoothstep(0.0, 0.06, wd - abs(f + (h - 0.5) * 0.2));
    float mist = fbm(vP * 5.0 + vec2(uT * 0.08, -uT * 0.05)) * exp(-abs(d) * 2.5) * 0.35;
    float tw = 0.7 + 0.3 * sin(uT * 3.0 + id * 1.7);
    float ridge = spike * (1.0 - smoothstep(0.0, 0.025, abs(f + (h - 0.5) * 0.2)));   // 冰稜中線
    rgb = mix(uCol, vec3(1.0), 0.5) * (spike * (0.45 + 0.4 * (1.0 - edge)) * tw + ridge * 0.6 + mist * 0.6);
    al = spike * 0.3 + mist * 0.1;
  } else if (uMode < 2.5) {     // 雷：閃爍的電霧
    float n = fbm(vP * 9.0 + vec2(uT * 3.0, -uT * 2.0));
    float fl = 0.65 + 0.35 * sin(uT * 37.0) * sin(uT * 23.0 + 1.0);
    float m = exp(-abs(d) * 4.5) * (0.25 + 0.75 * n * n) * fl * 0.55;
    rgb = mix(uCol, vec3(1.0), 0.2) * m; al = m * 0.12;
  } else if (uMode < 3.5) {     // 風：沿圓周流動的淡氣
    vec2 q = vec2(ang * 3.0 - uT * 2.2, r * 10.0);
    float n = fbm(q);
    float m = exp(-abs(d + 0.1) * 4.0) * smoothstep(0.35, 0.8, n) * 0.5;
    rgb = mix(uCol, vec3(1.0), 0.3) * m; al = m * 0.18;
  } else if (uMode < 4.5) {     // 土：沉沉的塵沙
    float n = fbm(vP * 6.0 + vec2(uT * 0.15, uT * 0.22) - dir * uT * 0.2);
    float m = smoothstep(0.38, 0.8, n) * exp(-max(d, 0.0) * 2.2) * smoothstep(-0.3, 0.0, d);
    rgb = mix(vec3(0.35, 0.21, 0.09), uCol, n) * m * 0.8; al = m * 0.55;
  } else {                      // 金：柔和的放射光
    float rays = pow(abs(cos(ang * 9.0 + uT * 0.4)), 18.0) + 0.6 * pow(abs(cos(ang * 13.0 - uT * 0.3)), 24.0);
    float m = rays * exp(-max(d, 0.0) * 3.0) * smoothstep(-0.2, 0.0, d) * 0.55 + exp(-abs(d) * 6.0) * 0.22;
    rgb = mix(uCol, vec3(1.0, 0.95, 0.8), 0.4) * m; al = m * 0.15;
  }
  float k = uOp * clamp((uRev - 0.42) / 0.12, 0.0, 1.0);
  if ((al + rgb.r + rgb.g + rgb.b) * k < 0.002) discard;
  gl_FragColor = vec4(rgb * k, al * k);
}`;

// ---------------- 粒子（GPU 算位置；面向鏡頭的小方片）----------------
const PART_VS = `attribute vec2 corner; attribute vec4 seed; uniform float uT, uOp, uRev, uMode, uSize; uniform vec3 uCol;
varying vec2 vC; varying float vA; varying vec3 vCol;
float hs(float n){ return fract(sin(n * 127.1 + 311.7) * 43758.5453); }
void main(){
  float life = 0.0, a = 0.0, r = 0.5, rot = 0.0, al = 1.0, sz = uSize * (0.6 + 0.8 * seed.w); vec3 p = vec3(0.0), col = uCol;
  if (uMode < 0.5) {            // 通用：從邊緣往 +Z 升起的光點
    life = fract(uT * (0.3 + 0.3 * seed.y) + seed.z); a = seed.x * 6.2832 + uT * 0.25; r = 0.47 + 0.05 * seed.y;
    p = vec3(cos(a) * r, sin(a) * r, life * 0.5); al = sin(life * 3.1416); col = mix(uCol, vec3(1.0), 0.45); sz *= 1.0 - life * 0.5;
  } else if (uMode < 1.5) {     // 火星
    life = fract(uT * (0.55 + 0.5 * seed.y) + seed.z); a = seed.x * 6.2832 + sin(uT * 1.3 + seed.w * 6.0) * 0.1; r = 0.48 + life * (0.1 + 0.14 * seed.w);
    p = vec3(cos(a) * r, sin(a) * r, life * (0.08 + 0.3 * seed.y)); al = smoothstep(0.0, 0.08, life) * (1.0 - life) * (0.65 + 0.35 * sin(uT * 25.0 + seed.x * 40.0));
    col = mix(vec3(1.0, 0.86, 0.5), vec3(1.0, 0.32, 0.05), life); sz *= 1.0 - life * 0.6;
  } else if (uMode < 2.5) {     // 霜花
    life = fract(uT * (0.12 + 0.1 * seed.y) + seed.z); a = seed.x * 6.2832 + uT * 0.3 * (seed.w - 0.5); r = 0.5 + 0.12 * seed.y + life * 0.05;
    p = vec3(cos(a) * r, sin(a) * r, (seed.w - 0.5) * 0.12 + life * 0.1); al = sin(life * 3.1416); rot = uT * (seed.y - 0.5) + seed.x * 10.0;
    col = mix(uCol, vec3(1.0), 0.65);
  } else if (uMode < 3.5) {     // 風：繞著斜圈飛的氣流光點
    a = seed.x * 6.2832 + uT * (1.6 + 1.4 * seed.y); r = 0.56 + 0.12 * seed.w; float tl = (seed.z - 0.5) * 0.9;
    p = vec3(cos(a) * r, sin(a) * r * cos(tl), sin(a) * r * sin(tl) + 0.06); al = 0.55 + 0.45 * sin(uT * 3.0 + seed.z * 20.0); col = mix(uCol, vec3(1.0), 0.5);
  } else if (uMode < 4.5) {     // 碎砂
    life = fract(uT * (0.2 + 0.15 * seed.y) + seed.z); a = seed.x * 6.2832 + uT * 0.35; r = 0.5 + 0.09 * seed.w;
    p = vec3(cos(a) * r, sin(a) * r, life * 0.32 + 0.02); al = smoothstep(0.0, 0.15, life) * (1.0 - smoothstep(0.75, 1.0, life));
    rot = uT * (seed.y * 4.0 - 2.0) + seed.x * 9.0; col = mix(vec3(0.32, 0.2, 0.09), vec3(0.8, 0.58, 0.32), seed.w);
  } else if (uMode < 5.5) {     // 金星
    a = seed.x * 6.2832 + uT * 0.2; r = 0.28 + 0.36 * seed.y; p = vec3(cos(a) * r, sin(a) * r, seed.w * 0.16);
    al = pow(max(0.0, sin(uT * (2.0 + 3.0 * seed.z) + seed.x * 30.0)), 5.0); col = vec3(1.0, 0.9, 0.62);
  } else {                      // 電火花：每 1/12 秒跳一個位置
    float st = floor(uT * 12.0 + seed.z * 12.0);
    a = hs(st + seed.x * 100.0) * 6.2832; r = 0.5 + 0.08 * hs(st * 1.7 + seed.y * 50.0);
    p = vec3(cos(a) * r, sin(a) * r, (hs(st * 2.3 + seed.w * 30.0) - 0.5) * 0.1); al = step(0.45, hs(st * 3.1 + seed.x)); col = mix(uCol, vec3(1.0), 0.7);
  }
  al *= uOp * clamp((uRev - 0.4) / 0.12, 0.0, 1.0);
  vec4 mv = modelViewMatrix * vec4(p, 1.0); float sc = length((modelViewMatrix * vec4(1.0, 0.0, 0.0, 0.0)).xyz);
  float cr = cos(rot), sr = sin(rot); vec2 cc = vec2(cr * corner.x - sr * corner.y, sr * corner.x + cr * corner.y);
  mv.xy += cc * sz * sc; vC = corner; vA = al; vCol = col;
  gl_Position = projectionMatrix * mv;
}`;
const PART_FS = `uniform float uMode; varying vec2 vC; varying float vA; varying vec3 vCol;
void main(){
  vec2 c = vC; float d = length(c), m = 0.0, occ = 0.15; vec3 col = vCol;
  if (uMode < 1.5 || uMode > 5.5) { m = exp(-d * d * 7.0); col = mix(vCol, vec3(1.0), exp(-d * d * 30.0) * 0.8); }
  else if (uMode < 2.5) { float an = atan(c.y, c.x); float arm = abs(sin(3.0 * an)) * d;
    m = (1.0 - smoothstep(0.03, 0.09, arm)) * (1.0 - smoothstep(0.7, 1.0, d));
    float br = abs(sin(3.0 * an + 0.0)) ; m += (1.0 - smoothstep(0.02, 0.06, abs(d - 0.45))) * (1.0 - smoothstep(0.2, 0.5, br)) * 0.6;
    m = clamp(m, 0.0, 1.0) + exp(-d * d * 25.0) * 0.5; occ = 0.35; }
  else if (uMode < 3.5) { m = exp(-d * d * 6.0) * 0.8; }
  else if (uMode < 4.5) { vec2 q = abs(c); m = 1.0 - smoothstep(0.5, 0.6, max(q.x * 1.15, q.y) + 0.25 * (q.x * q.y)); col = vCol * (0.75 + 0.35 * c.y); occ = 0.9; }
  else { m = exp(-abs(c.x) * 14.0) * exp(-abs(c.y) * 2.2) + exp(-abs(c.y) * 14.0) * exp(-abs(c.x) * 2.2) + exp(-d * d * 18.0); m = min(m, 1.0); col = mix(vCol, vec3(1.0), m * 0.5); }
  float a = m * vA; if (a < 0.003) discard;
  gl_FragColor = vec4(col * a, a * occ);
}`;
const QUAD = (() => { const g = new THREE.InstancedBufferGeometry(); g.setAttribute('corner', new THREE.BufferAttribute(new Float32Array([-1, -1, 1, -1, 1, 1, -1, 1]), 2)); g.setIndex([0, 1, 2, 0, 2, 3]); return g; })();
function makeParticles(mode, n, size, col, seedBase, U) {
  const g = new THREE.InstancedBufferGeometry(); g.setIndex([0, 1, 2, 0, 2, 3]); g.setAttribute('corner', new THREE.BufferAttribute(new Float32Array([-1, -1, 1, -1, 1, 1, -1, 1]), 2));   // 效能／安全：每組自己一份方片頂點（以前跟別組共用同一個 attribute，其中一組釋放時會把共用的 GL buffer 一起刪掉）
  const s = new Float32Array(n * 4); for (let i = 0; i < n * 4; i++) s[i] = hash(seedBase + i * 1.618); g.setAttribute('seed', new THREE.InstancedBufferAttribute(s, 4)); g.instanceCount = n;
  const m = new THREE.ShaderMaterial({ uniforms: { uT: U.uT, uOp: U.uOp, uRev: U.uRev, uMode: { value: mode }, uSize: { value: size }, uCol: { value: new THREE.Color(col) } }, vertexShader: PART_VS, fragmentShader: PART_FS, ...PREMUL, side: THREE.DoubleSide });
  const me = new THREE.Mesh(g, m); me.frustumCulled = false; return me;
}

// ---------------- 從邊緣往 +Z 升起的細光柱（十字交叉的兩片，斜看和側看都看得到）----------------
const STREAK_VS = `attribute vec3 corner; attribute vec4 seed; uniform float uT, uOp, uRev; varying vec2 vUV; varying float vA;
void main(){
  float life = fract(uT * (0.45 + 0.35 * seed.y) + seed.z), a = seed.x * 6.2832 + uT * 0.22, r = 0.47 + 0.025 * seed.w;
  float h = (0.1 + 0.32 * seed.y) * smoothstep(0.0, 0.35, life);
  vec3 base = vec3(cos(a) * r, sin(a) * r, life * 0.14 + corner.x * h);
  vec3 side = corner.z < 0.5 ? vec3(-sin(a), cos(a), 0.0) : vec3(cos(a), sin(a), 0.0);
  vec3 p = base + side * corner.y * 0.0065;
  vUV = corner.xy; vA = sin(life * 3.1416) * uOp * step(0.5, uRev);
  gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
}`;
const STREAK_FS = `uniform vec3 uCol; varying vec2 vUV; varying float vA;
void main(){ float m = pow(sin(vUV.x * 3.1416), 1.3) * (1.0 - vUV.y * vUV.y) * (0.4 + 0.6 * vUV.x); float a = m * vA; if (a < 0.003) discard;
  gl_FragColor = vec4(mix(uCol, vec3(1.0), 0.5 + 0.4 * vUV.x) * a * 1.3, a * 0.15); }`;
const STREAK_GEO = (() => { const g = new THREE.InstancedBufferGeometry(), v = [];
  for (const pl of [0, 1]) for (const [u, w] of [[0, -1], [1, -1], [1, 1], [0, 1]]) v.push(u, w, pl);
  g.setAttribute('corner', new THREE.BufferAttribute(new Float32Array(v), 3)); g.setIndex([0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7]); return g; })();

// ---------------- 風：繞著法陣的斜向氣流帶 ----------------
const RIB_VS = `attribute vec2 aAV; uniform float uR, uW, uTx, uTy, uZ; varying vec2 vAV;
void main(){ float a = aAV.x, r = uR + aAV.y * uW; vec3 p = vec3(cos(a) * r, sin(a) * r, 0.0);
  float cx = cos(uTx), sx = sin(uTx); p = vec3(p.x, p.y * cx - p.z * sx, p.y * sx + p.z * cx);
  float cy = cos(uTy), sy = sin(uTy); p = vec3(p.x * cy + p.z * sy, p.y, -p.x * sy + p.z * cy); p.z += uZ;
  vAV = aAV; gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0); }`;
const RIB_FS = `uniform float uT, uSpd, uOff, uOp, uRev; uniform vec3 uCol; varying vec2 vAV;
void main(){ float s = fract(vAV.x / 6.2831853 * 2.0 - uT * uSpd + uOff);
  float tail = smoothstep(0.0, 0.55, s) * (1.0 - smoothstep(0.55, 0.6, s));
  float edge = 1.0 - vAV.y * vAV.y; float m = (pow(tail, 1.6) + 0.05) * edge * edge;
  float a = m * uOp * clamp((uRev - 0.45) / 0.1, 0.0, 1.0); if (a < 0.003) discard;
  gl_FragColor = vec4(mix(uCol, vec3(1.0), pow(tail, 4.0) * 0.6) * a * 1.1, a * 0.22); }`;
function ribbonGeo(seg) { const v = [], idx = []; for (let i = 0; i <= seg; i++) { const a = i / seg * TAU; v.push(a, -1, a, 1); if (i < seg) { const k = i * 2; idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2); } }
  const g = new THREE.BufferGeometry(); g.setAttribute('aAV', new THREE.BufferAttribute(new Float32Array(v), 2)); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array((seg + 1) * 6), 3)); g.setIndex(idx); return g; }

// ---------------- 雷：沿外緣跳動的電弧（CPU 每 1/16 秒換形狀，十字雙片）----------------
const ARC_VS = `attribute float aV; varying float vV; void main(){ vV = aV; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const ARC_FS = `uniform vec3 uCol; uniform float uOp; varying float vV;
void main(){ float d = abs(vV); float core = exp(-d * d * 18.0), m = exp(-d * d * 3.0) * 0.5 + core; float a = m * uOp; if (a < 0.003) discard;
  gl_FragColor = vec4(mix(uCol, vec3(1.0), core * 0.85) * a * 1.3, a * 0.12); }`;

// ---------------- 工廠 ----------------
let instSeed = 0;
export function createPalmSealFancy(opts = {}) {   // 舊版（複雜的大法陣），保留
  const el = clamp(opts.el ?? 0, 0, 5) | 0, el2 = opts.el2 != null && opts.el2 !== el ? clamp(opts.el2, 0, 5) | 0 : null;
  const kind = KIND[opts.kind] ? opts.kind : 'orb', mobile = !!opts.mobile, S = opts.scale ?? 1, ord = opts.order ?? 40;
  const N = mobile ? 512 : 1024, ult = kind === 'ult', fuseDbl = kind === 'fuse' || el2 != null;
  const obj = new THREE.Group(), mats = [], geos = [];
  const OCT = mobile ? 2 : 4, U = { uT: { value: 0 }, uOp: { value: 0 }, uRev: { value: 0 }, uOq: { value: OCT } };   // 效能：uOq＝靈氣環 fbm 實際算的層數（每格依品質係數更新）
  const cA = new THREE.Color(ult ? COL[5] : COL[el]), cB = new THREE.Color(el2 != null ? COL[el2] : (ult ? COL[5] : COL[el]));
  const five = FIVE.map(h => new THREE.Color(h));
  const seedBase = (instSeed++ % 7) * 31.7 + el * 3.1;

  // 光片
  const PLANE = new THREE.PlaneGeometry(1, 1); geos.push(PLANE);
  const layer = (tex, z, ro, col, opt = {}) => {
    const m = new THREE.ShaderMaterial({ uniforms: { map: { value: tex }, uCol: { value: col.clone() }, uCol2: { value: (opt.col2 || col).clone() }, uFive: { value: five },
      uOp: { value: 0 }, uRev: { value: 0 }, uSplit: { value: opt.split || 0 }, uFlash: { value: 0 }, uT: U.uT, uSz: { value: opt.sz || 1 }, uSweep: { value: opt.sweep || 3 } },
      vertexShader: LAYER_VS, fragmentShader: LAYER_FS, side: THREE.DoubleSide, ...PREMUL });
    const me = new THREE.Mesh(PLANE, m); me.scale.setScalar(opt.sz || 1); me.position.z = z; me.renderOrder = ord + ro; me.frustumCulled = false; me.userData.z = z; obj.add(me); mats.push(m); return me;
  };
  const L = {
    band: layer(canvasTex(`band|${N}|${mobile}`, N, g => drawBand(g, mobile)), -0.045, 1, cA, { sweep: 2 }),
    ring: layer(canvasTex(`ring|${N}`, N, drawRing), 0, 2, cA, { sweep: 3 }),
    star: layer(canvasTex(`star|${fuseDbl}|${N}`, N, g => drawStar(g, fuseDbl)), 0.05, 3, cB, { split: ult ? 2 : 0, sweep: 5 }),
    inner: layer(canvasTex(`inner|${kind}|${N}`, N, g => drawInner(g, kind)), 0.1, 4, ult ? cA : cA.clone().lerp(new THREE.Color(1, 1, 1), 0.3), { split: ult ? 2 : 0, sweep: 4 }),
    center: layer(canvasTex(`center|${el}|${el2}|${kind}|${N}`, mobile ? 256 : 512, g => drawCenter(g, el, el2, kind)), 0.15, 5, cA, { sz: 0.5, split: el2 != null ? 1 : 0, col2: cB, sweep: 1 }),
  };
  const order = [L.center, L.inner, L.star, L.ring, L.band];   // 由內往外點亮

  // 元素特效
  const els = el2 != null ? [el, el2] : [el], k = el2 != null ? 0.6 : 1, mk = n => Math.max(3, Math.round(n * k * (mobile ? 0.5 : 1)));
  const auras = [], parts = [], ribbons = [], arcSets = [];
  const AURA_GEO = new THREE.RingGeometry(0.36, 0.8, mobile ? 64 : 128, 1); geos.push(AURA_GEO);
  for (const e of els) {
    const am = new THREE.ShaderMaterial({ uniforms: { uT: U.uT, uOp: { value: 0 }, uRev: U.uRev, uMode: { value: e }, uCol: { value: new THREE.Color(COL[e]) }, uOct: { value: OCT }, uOd: { value: 1 - Math.pow(0.5, OCT) }, uOq: U.uOq },
      vertexShader: AURA_VS, fragmentShader: AURA_FS, side: THREE.DoubleSide, ...PREMUL });
    const a = new THREE.Mesh(AURA_GEO, am); a.position.z = -0.045; a.renderOrder = ord; a.frustumCulled = false; a.userData.z = -0.045; obj.add(a); mats.push(am); auras.push(a);
    const pmode = [1, 2, 6, 3, 4, 5][e], pn = [44, 26, 22, 34, 40, 30][e], psz = [0.014, 0.034, 0.012, 0.011, 0.016, 0.028][e];
    const p = makeParticles(pmode, mk(pn), psz, COL[e], seedBase + e * 101, U); p.renderOrder = ord + 9; obj.add(p); mats.push(p.material); geos.push(p.geometry); parts.push(p);
    if (e === 3) for (let i = 0; i < (mobile ? 2 : 3); i++) {
      const g = ribbonGeo(mobile ? 64 : 128); geos.push(g);
      const m = new THREE.ShaderMaterial({ uniforms: { uT: U.uT, uOp: { value: 0 }, uRev: U.uRev, uCol: { value: new THREE.Color(COL[3]) }, uR: { value: 0.56 + i * 0.06 }, uW: { value: 0.018 - i * 0.003 },
        uTx: { value: [0.42, -0.3, 0.18][i] }, uTy: { value: [0.25, 0.35, -0.45][i] }, uZ: { value: 0.04 + i * 0.03 }, uSpd: { value: [0.55, -0.42, 0.7][i] }, uOff: { value: i * 0.31 } },
        vertexShader: RIB_VS, fragmentShader: RIB_FS, side: THREE.DoubleSide, ...PREMUL });
      const r = new THREE.Mesh(g, m); r.frustumCulled = false; r.renderOrder = ord + 6; obj.add(r); mats.push(m); ribbons.push(r);
    }
    if (e === 2) {
      const nA = mobile ? 3 : 6, seg = 14, nv = nA * 2 * (seg + 1) * 2;
      const g = new THREE.BufferGeometry(), pos = new Float32Array(nv * 3), av = new Float32Array(nv), idx = [];
      for (let q = 0; q < nA * 2; q++) for (let s = 0; s <= seg; s++) { const b = (q * (seg + 1) + s) * 2; av[b] = -1; av[b + 1] = 1; if (s < seg) idx.push(b, b + 1, b + 2, b + 1, b + 3, b + 2); }
      g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('aV', new THREE.BufferAttribute(av, 1)); g.setIndex(idx); geos.push(g);
      const m = new THREE.ShaderMaterial({ uniforms: { uCol: { value: new THREE.Color(0xb49cff) }, uOp: { value: 0 } }, vertexShader: ARC_VS, fragmentShader: ARC_FS, side: THREE.DoubleSide, ...PREMUL });
      const me = new THREE.Mesh(g, m); me.frustumCulled = false; me.renderOrder = ord + 7; obj.add(me); mats.push(m); arcSets.push({ me, g, pos, nA, seg, ep: -1 });
    }
  }
  // 通用光點＋光柱
  const motes = makeParticles(0, mobile ? 10 : 22, 0.012, el2 != null ? COL[el2] : (ult ? COL[5] : COL[el]), seedBase + 7, U); motes.renderOrder = ord + 8; obj.add(motes); mats.push(motes.material); geos.push(motes.geometry);
  const sg = new THREE.InstancedBufferGeometry(); sg.index = STREAK_GEO.index.clone(); sg.setAttribute('corner', STREAK_GEO.attributes.corner.clone());
  const nS = mobile ? 8 : 18, ss = new Float32Array(nS * 4); for (let i = 0; i < nS * 4; i++) ss[i] = hash(seedBase + 500 + i * 2.3); sg.setAttribute('seed', new THREE.InstancedBufferAttribute(ss, 4)); sg.instanceCount = nS; geos.push(sg);
  const smat = new THREE.ShaderMaterial({ uniforms: { uT: U.uT, uOp: U.uOp, uRev: U.uRev, uCol: { value: cA.clone() } }, vertexShader: STREAK_VS, fragmentShader: STREAK_FS, side: THREE.DoubleSide, ...PREMUL });
  const streaks = new THREE.Mesh(sg, smat); streaks.frustumCulled = false; streaks.renderOrder = ord + 8; obj.add(streaks); mats.push(smat);

  function updArcs(A, t) {
    const ep = Math.floor(t * 16); if (ep === A.ep) return; A.ep = ep; const P = A.pos;
    for (let i = 0; i < A.nA; i++) {
      const h = n => hash(ep * 13.7 + i * 71.3 + n * 5.1 + seedBase);
      const on = h(0) < 0.75, a0 = h(1) * TAU, span = 0.5 + h(2) * 0.9, bul = 0.06 + h(3) * 0.12, pts = [];
      for (let s = 0; s <= A.seg; s++) { const u = s / A.seg, env = Math.sin(u * Math.PI), a = a0 + span * u;
        const r = on ? 0.5 + bul * env + (h(10 + s) - 0.5) * 0.07 * env : 0, z = (h(40 + s) - 0.5) * 0.08 * env + 0.02;
        pts.push([Math.cos(a) * r, Math.sin(a) * r, on ? z : 0, a]); }
      for (let pl = 0; pl < 2; pl++) for (let s = 0; s <= A.seg; s++) {
        const [px, py, pz, a] = pts[s], w = on ? 0.009 * (0.5 + Math.sin(s / A.seg * Math.PI)) : 0, b = ((i * 2 + pl) * (A.seg + 1) + s) * 2 * 3;
        const sx = pl ? 0 : Math.cos(a) * w, sy = pl ? 0 : Math.sin(a) * w, sz = pl ? w : 0;
        P[b] = px - sx; P[b + 1] = py - sy; P[b + 2] = pz - sz; P[b + 3] = px + sx; P[b + 4] = py + sy; P[b + 5] = pz + sz;
      }
    }
    A.g.attributes.position.needsUpdate = true;
  }

  let age = 0, seen = false;
  return {
    obj,
    update(t, dt, state = {}) {
      age += dt; const fade = clamp(state.fade ?? 1, 0, 1); if (fade > 0.01) seen = true;
      const e = clamp(age / 0.25, 0, 1), eo = 1 - Math.pow(1 - e, 3);
      const rev = e < 1 ? 0.03 + 0.55 * eo : 2.0;
      U.uT.value = t; U.uRev.value = rev; U.uOp.value = fade * eo; U.uOq.value = 1 + (OCT - 1) * clamp((fxq() - 0.4) / 0.4, 0, 1);   // 效能：品質 0.8 以上全部層數；0.4 只剩第一層
      obj.scale.setScalar(S * (0.72 + 0.28 * eo) * (0.5 + 0.5 * Math.sqrt(fade)));
      const zf = 0.35 + 0.65 * eo, spin = (1 - eo) * 1.6;
      for (const ch of obj.children) if (ch.userData.z !== undefined) ch.position.z = ch.userData.z * zf;
      L.band.rotation.z = t * 0.1 + spin; L.ring.rotation.z = t * 0.2 + spin * 0.7; L.star.rotation.z = -t * 0.32 - spin;
      L.inner.rotation.z = t * 0.55 + spin * 1.4; L.center.rotation.z = Math.sin(t * 0.7) * 0.05;
      order.forEach((me, i) => { const u = me.material.uniforms; u.uOp.value = fade; u.uRev.value = rev;
        u.uFlash.value = 0.9 * Math.exp(-Math.pow((age - 0.08 - i * 0.05) / 0.05, 2)) + 0.12 * Math.sin(t * 3.0 + i) ; });
      for (const a of auras) a.material.uniforms.uOp.value = fade * (0.85 + 0.15 * Math.sin(t * 2.3));
      for (const r of ribbons) r.material.uniforms.uOp.value = fade;
      for (const A of arcSets) { updArcs(A, t); A.me.material.uniforms.uOp.value = fade * clamp((rev - 0.45) / 0.1, 0, 1) * (0.75 + 0.25 * Math.sin(t * 40)); }
      return !(seen && fade <= 0.001);
    },
    dispose() { obj.removeFromParent(); for (const m of mats) m.dispose(); for (const g of geos) g.dispose(); },
  };
}
export const SEAL_ELEMENTS = CH;

// ============================================================== 手心法陣（簡潔版）
// 一個圓圈＋外圈一圈符文，只有手掌大小。直徑 1（遊戲依手掌大小縮放）；+Z 朝外（手心方向）
// V0.1.27：三層在 Z 方向錯開（外圈符字帶 → 符籙方印 → 小符字環＋元素篆字），轉手時有視差、不像貼紙；
//   每層一張三通道貼圖、一次 premultiplied 繪製：暗色描邊（亮背景看得清楚）＋元素色柔光＋亮線芯（只有線芯加亮）。
//   外圈往 +Z 冒少量元素細絲＋光點。
// V0.1.27 改（主 agent 拍板「五芒星改自訂符籙紋」，委員 A §10-5）：全部改成道家符籙語彙，掌印與結界一致——
//   ① 外圈：方折篆刻感的「符字」（不用字型；不是北歐符文）；② 中層：「外圓內方」的符籙方印（雙線方框，四邊外側各一個同向旋的雲紋）；
//   ③ 前層：元素篆字（火、冰、雷、風、土、陣的簡化篆刻筆畫）。舊版五芒星在 old/V0.1.26/fx3d/seal.js。
// 符字（座標 -0.5～0.5，y 往下）：方折、少斜線，像印章上的篆刻
const RUNE_SHAPES = [
  [[[-.3, -.3], [-.3, .4], [.3, .4], [.3, -.3]], [[0, -.45], [0, .4]]],                              // 山
  [[[-.32, -.42], [.32, -.42]], [[-.24, 0], [.24, 0]], [[-.36, .42], [.36, .42]], [[0, -.42], [0, .42]]],   // 王
  [[[-.3, -.4], [.3, -.4], [.3, -.05], [-.3, -.05], [-.3, .4], [.35, .4], [.35, .22]]],           // 己
  [[[-.3, -.4], [.3, -.4]], [[0, -.4], [0, .4]], [[-.36, .4], [.36, .4]]],                          // 工
  [[[-.28, -.42], [.26, -.42], [.26, -.12], [-.24, -.12], [-.24, .16], [.26, .16], [.2, .44]]],     // 弓
  [[[-.28, -.42], [.28, -.42], [.28, .42], [-.28, .42], [-.28, -.42]], [[-.28, 0], [.28, 0]]],     // 日
  [[[0, -.46], [0, .46]], [[-.34, -.26], [.34, -.26]], [[-.26, .02], [.26, .02]], [[-.18, .28], [.18, .28]]],   // 丰
  [[[-.3, .1], [-.3, -.3], [.3, -.3], [.3, .1], [-.08, .1], [-.08, -.1], [.1, -.1]], [[-.36, .38], [.36, .38]]],   // 雲紋字
  [[[-.26, -.4], [-.2, .4]], [[0, -.44], [0, .44]], [[.26, -.4], [.2, .4]]],                        // 川
  [[[-.3, -.2], [.3, -.2], [.3, .2], [-.3, .2], [-.3, -.2]], [[0, -.46], [0, .46]]],               // 中
  [[[-.3, -.42], [.3, -.42], [.3, .42], [-.3, .42], [-.3, -.42]], [[-.3, 0], [.3, 0]], [[0, -.42], [0, .42]]],   // 田
  [[[-.34, -.1], [.34, -.1]], [[0, -.44], [0, .36]], [[-.4, .36], [.4, .36]]],                      // 土
  [[[-.3, -.44], [-.3, .2], [.0, .44], [.3, .2], [.3, -.44]], [[-.3, -.1], [.3, -.1]]],            // 印框
];
function runeG(g, k, s, w) { for (const pl of RUNE_SHAPES[k % RUNE_SHAPES.length]) g.poly(pl.map(p => [p[0] * s, p[1] * s]), w); }
// 元素篆字（取代鍊金術三角）：火、冰、雷、風、土、陣（金）的簡化篆刻筆畫，半徑 r
const GLYPHS = [
  [[[-.36, -.08], [-.2, .16]], [[.36, -.08], [.2, .16]], [[0, -.48], [0, .08], [-.38, .48]], [[0, .08], [.38, .48]]],                        // 火
  [[[-.34, -.44], [-.06, -.2]], [[-.34, .44], [-.06, .1]], [[.12, -.48], [.12, .48]], [[.12, -.04], [.42, -.3]], [[.12, .04], [.42, .4]]],   // 冰（冫＋水）
  [[[-.42, -.46], [.42, -.46]], [[0, -.46], [0, -.2]], [[-.3, -.32], [-.12, -.32]], [[.12, -.32], [.3, -.32]],
   [[-.32, -.12], [.32, -.12], [.32, .46], [-.32, .46], [-.32, -.12]], [[-.32, .17], [.32, .17]], [[0, -.12], [0, .46]]],                     // 雷（雨＋田）
  [[[-.38, .48], [-.32, -.42], [.32, -.42], [.36, .4], [.46, .3]], [[-.14, -.18], [.14, -.18], [.14, .12], [-.14, .12], [-.14, -.18]], [[0, -.3], [0, .3]]],   // 風
  [[[-.36, -.06], [.36, -.06]], [[0, -.46], [0, .38]], [[-.46, .38], [.46, .38]]],                                                         // 土
  [[[-.4, -.44], [.4, -.44]], [[-.3, -.02], [.3, -.02]], [[-.44, .42], [.44, .42]], [[0, -.44], [0, .42]], [[.2, .14], [.3, .26]]],           // 陣（玉）
];
function sigilG(g, el, r, w) { for (const pl of GLYPHS[Math.max(0, Math.min(5, el | 0))]) g.poly(pl.map(p => [p[0] * r * 2, p[1] * r * 2]), w); }
// 雲紋（如意頭的單邊捲）：在 at() 的局部座標畫，中心 (0,0)、大小 s、往 +x 拖一條尾巴（全部同一個旋向 → 轉起來有方向）
function cloudG(g, s, w) { const pts = []; for (let k = 0; k <= 22; k++) { const u = k / 22, a = Math.PI * 0.5 + u * Math.PI * 1.75, r = s * (1 - 0.78 * u); pts.push([Math.cos(a) * r, Math.sin(a) * r * 0.8]); }
  g.poly([[s * 2.1, s * 0.8], [s * 0.9, s * 0.8], ...pts.map(p => [p[0], p[1]])], w); }
// 符籙方印：外圓內方（雙線方框，角碰圓）＋四邊外側的雲紋；inner＞0 時方框內四邊再放小符字
function fuG(g, R, w, inner = 0) {
  g.circ(R, w * 0.45);
  const sq = (h, ww) => g.poly([[-h, -h], [h, -h], [h, h], [-h, h]], ww, true);
  sq(R * 0.7, w); sq(R * 0.62, w * 0.42);
  for (let k = 0; k < 4; k++) g.at(k / 4 * TAU, R * 0.855, () => cloudG(g, R * 0.075, w * 0.62));
  for (let k = 0; k < 4; k++) g.at((k + 0.5) / 4 * TAU, R * 0.875, () => g.dot(0, 0, R * 0.022));   // 角上的符點
  if (inner) for (let k = 0; k < 4; k++) g.at(k / 4 * TAU, R * 0.535, () => runeG(g, k * 4 + 1, R * 0.1, inner));
}
const ring2 = (g, px, py, r, w) => { g.lw(w); g.x.beginPath(); g.x.arc(px * g.c, py * g.c, r * g.c, 0, TAU); g.x.stroke(); };

// 三通道光片 shader（R＝線芯、G＝暗描邊、B＝柔光）；V0.1.27：描邊範圍內壓掉柔光（真的變成暗邊，亮背景才看得到線，B2）；uRev＞1＝全部顯示，否則從正上方順時針畫出來
const SL_VS = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const SL_FS = `uniform sampler2D map; uniform vec3 uCol; uniform float uOp, uDark, uBright, uRev, uT, uSw;
varying vec2 vUv;
void main(){
  vec3 tx = texture2D(map, vUv).rgb; float line = tx.r, outl = tx.g, glow = tx.b;
  float a = clamp(max(outl * uDark, line * 0.9), 0.0, 1.0);
  if (uOp * (a + glow) < 0.003) discard;   // 效能：貼圖上這一點是空的（或整層已經淡到看不見）→ 後面一定也會被丟掉（k ≤ uOp），先丟、不算下面的角度／流光（結果完全一樣；光片大部分面積是空的）
  vec2 p = vUv - 0.5; float ang = fract(atan(p.x, p.y) / 6.2831853 + 1.0);
  float show = 1.0 - smoothstep(uRev - 0.015, uRev, ang), tip = exp(-pow((ang - uRev) / 0.02, 2.0)) * step(uRev, 1.0);
  float sw = 1.0 + uSw * (0.25 * sin(atan(p.y, p.x) * 3.0 - uT * 2.4));           // 光沿著線一圈圈流動
  vec3 rgb = uCol * glow * 0.7 * sw * (1.0 - 0.8 * outl * (1.0 - line)) + mix(uCol, vec3(1.0), 0.4) * line * uBright * sw + mix(uCol, vec3(1.0), 0.4) * tip * (line + glow * 0.5) * 1.2;
  float k = max(show, tip * 0.8) * uOp; if (k * (a + glow) < 0.003) discard;
  gl_FragColor = vec4(rgb * k, a * k);
}`;
function slMat(tex, col, o = {}) {
  return new THREE.ShaderMaterial({ uniforms: { map: { value: tex }, uCol: { value: new THREE.Color(col) }, uOp: { value: 0 }, uDark: { value: o.dark ?? 0.8 }, uBright: { value: o.bright ?? 1.6 }, uRev: { value: 2 }, uT: { value: 0 }, uSw: { value: o.sw ?? 0 } },
    vertexShader: SL_VS, fragmentShader: SL_FS, side: THREE.DoubleSide, ...PREMUL });
}

// ---- 掌心法印的三張貼圖 ----
const PALM_PP = [26, 4, 34, 22, 0.65];   // 描邊很粗（手心法印在畫面上只有幾十像素）
function palmTex(part, el, mobile) {
  const N = mobile ? 256 : 512;
  return canvasTex(`palm|${part}|${el}|${N}`, N, g => {
    if (part === 'A') {          // 外圈：粗圓＋符文帶內緣＋12 個符文
      g.circ(0.86, 30); g.circ(0.62, 14);
      for (let k = 0; k < 12; k++) g.at(k / 12 * TAU, 0.74, () => runeG(g, k * 5 + 2, 0.15, 17));
    } else if (part === 'B') {   // V0.1.27：符籙方印（外圓內方＋雲紋），取代五芒星
      fuG(g, 0.56, 22);
    } else {                     // 前層小符文環：兩圈＋8 個小符文＋中心元素符號
      g.circ(0.36, 13); g.circ(0.215, 9);
      for (let k = 0; k < 8; k++) g.at(k / 8 * TAU, 0.288, () => runeG(g, k * 3 + 1, 0.085, 10));
      sigilG(g, el, 0.12, 12);
    }
  }, PALM_PP);
}

// ---- 往 +Z 升起的細絲（十字雙片，參數化）----
const PST_VS = `attribute vec3 corner; attribute vec4 seed; uniform float uT, uOp, uR, uH, uW, uSpd; varying vec2 vUV; varying float vA;
void main(){
  float life = fract(uT * uSpd * (0.6 + 0.6 * seed.y) + seed.z), a = seed.x * 6.2832 + uT * 0.22, r = uR * (1.0 + 0.06 * seed.w);
  float h = uH * (0.4 + 0.6 * seed.y) * smoothstep(0.0, 0.35, life);
  float wob = sin(uT * 3.0 + seed.x * 20.0) * 0.12 * corner.x * h;
  vec3 base = vec3(cos(a) * (r + wob), sin(a) * (r + wob), life * uH * 0.4 + corner.x * h);
  vec3 side = corner.z < 0.5 ? vec3(-sin(a), cos(a), 0.0) : vec3(cos(a), sin(a), 0.0);
  vec3 p = base + side * corner.y * uW;
  vUV = corner.xy; vA = sin(life * 3.1416) * uOp;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
}`;
const PST_FS = `uniform vec3 uCol; varying vec2 vUV; varying float vA;
void main(){ float m = pow(sin(vUV.x * 3.1416), 1.3) * (1.0 - vUV.y * vUV.y) * (0.4 + 0.6 * vUV.x); float a = m * vA; if (a < 0.003) discard;
  gl_FragColor = vec4(mix(uCol, vec3(1.0), 0.15 + 0.25 * vUV.x) * a * 1.4, a * 0.45); }`;
function makeStreaks(n, col, seedBase, o) {
  const sg = new THREE.InstancedBufferGeometry(); sg.index = STREAK_GEO.index.clone(); sg.setAttribute('corner', STREAK_GEO.attributes.corner.clone());   // 每組自己一份頂點（理由同 makeParticles）
  const ss = new Float32Array(n * 4); for (let i = 0; i < n * 4; i++) ss[i] = hash(seedBase + 500 + i * 2.3); sg.setAttribute('seed', new THREE.InstancedBufferAttribute(ss, 4)); sg.instanceCount = n;
  const m = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 0 }, uR: { value: o.r }, uH: { value: o.h }, uW: { value: o.w }, uSpd: { value: o.spd ?? 0.6 }, uCol: { value: new THREE.Color(col) } },
    vertexShader: PST_VS, fragmentShader: PST_FS, side: THREE.DoubleSide, ...PREMUL });
  const me = new THREE.Mesh(sg, m); me.frustumCulled = false; return me;
}

export function createPalmSeal(opts = {}) {
  const el = typeof opts.el === 'number' ? opts.el : 5, el2 = typeof opts.el2 === 'number' ? opts.el2 : el, mobile = !!opts.mobile, ord = opts.order ?? 0;
  // 效能：同一種法印（同元素組合、同手機版）整組回收重用；回傳一次性的租約
  const B = takeB(`P|${el}|${el2}|${mobile}`, ord, () => buildPalmSeal(el, el2, mobile, ord)); let dead = false;
  return { obj: B.obj, update(t, dt, s) { return dead ? false : B.update(t, dt, s); }, dispose() { if (dead) return; dead = true; giveB(B); } };
}
function buildPalmSeal(el, el2, mobile, ord) {
  const eA = Math.max(0, Math.min(5, el | 0)), eB = Math.max(0, Math.min(5, el2 | 0));
  const cA = COL[eA], cB = COL[eB];
  const obj = new THREE.Group(), geo = PLANE1, mats = [], geos = [];
  const Z = 0.03;   // 層距＝0.03×直徑
  const lay = (part, col, z, ro, o) => { const m = slMat(palmTex(part, eA, mobile), col, o); const me = new THREE.Mesh(geo, m); me.position.z = z; me.renderOrder = ord + ro; me.frustumCulled = false; obj.add(me); mats.push(m); return me; };
  const outer = lay('A', cA, -Z, 0, { sw: 0.6 }), star = lay('B', cA, 0, 1, { sw: 0.4 }), inner = lay('C', cB, Z, 2, { sw: 0.3 });
  // 外圈往上冒的細絲＋光點＋元素小粒子
  const st = makeStreaks(mobile ? 5 : 9, cB, el * 7.1 + 3, { r: 0.45, h: 0.2, w: 0.009, spd: 0.55 }); st.renderOrder = ord + 3; obj.add(st); mats.push(st.material); geos.push(st.geometry);
  const U = { uT: { value: 0 }, uOp: { value: 0 }, uRev: { value: 2 } };
  const pmode = [1, 2, 6, 3, 4, 5][eB], psz = [0.022, 0.05, 0.02, 0.018, 0.024, 0.04][eB];
  const pt = makeParticles(pmode, mobile ? 8 : 16, psz, cB, el * 13.3 + 9, U); pt.renderOrder = ord + 4; obj.add(pt); mats.push(pt.material); geos.push(pt.geometry);
  const DARK_OP = 0.8, LAY = [outer, star, inner];   // 效能：每格不再臨時建陣列
  return {
    obj,
    update(t, dt, s = {}) {
      const f = s.fade ?? 1, grow = Math.min(1, t / 0.18), eg = 1 - Math.pow(1 - grow, 3);   // 0.18 秒展開
      const sc = 0.6 + 0.4 * eg; for (const m of LAY) m.scale.setScalar(sc);
      outer.position.z = -Z * eg; inner.position.z = Z * eg;
      outer.rotation.z = -t * 2.1;                       // 外圈順時針，約 3 秒一圈
      star.rotation.z = t * 1.6;                         // 符籙方印反方向轉
      inner.rotation.z = -t * 0.55;                      // 前層小符文環慢慢反轉
      const op = f * grow * (0.92 + 0.08 * Math.sin(t * 9));
      for (const m of LAY) { const u = m.material.uniforms; u.uOp.value = op; u.uDark.value = DARK_OP; u.uT.value = t; }
      st.material.uniforms.uT.value = t; st.material.uniforms.uOp.value = op * eg;
      U.uT.value = t; U.uOp.value = op * eg;
      return f > 0 || t < 0.2;
    },
    kill() { for (const g of geos) g.dispose(); obj.removeFromParent(); },   // 池子滿了：只釋放專屬的幾何，材質不 dispose（重用過的材質身上掛著好幾種場景狀態的 program，一釋放會全部被刪、下次重編），放掉讓 GC 收
  };
}

// ============================================================== 連印疊陣的一圈（2026-12-12，使用者：「用之前的那種法陣 多個屬性 往外多一圈」）
// 跟手心法印外圈同一種畫法（粗圓＋方折符字帶＋暗描邊＋元素色柔光），只是中間空的、做成一條環帶，遊戲一圈圈往外套：
//   環帶外緣半徑 0.4875、內緣 0.415（平面邊長 1）→ 下一圈放大 1.175 倍剛好接在外面。
// createStackRing({ el, mobile }) → { obj, set(el, op, t) }；所有圈共用一張貼圖、同一支著色器（每圈自己的材質只為了顏色、透明度）
function stackRingTex(mobile) {
  const N = mobile ? 256 : 512;
  return canvasTex(`stk|${N}`, N, g => {
    g.circ(0.972, 15); g.circ(0.84, 9);
    for (let k = 0; k < 24; k++) g.at(k / 24 * TAU, 0.906, () => runeG(g, k * 5 + 2, 0.08, 10));
  }, [12, 3, 14, 14, 0.6]);
}
export function createStackRing(opts = {}) {
  const m = slMat(stackRingTex(!!opts.mobile), COL[Math.max(0, Math.min(5, opts.el | 0))], { sw: 0.5 });
  m.depthTest = true;   // 照深度測試：手背遮罩擋得住（疊陣在手臂後面）
  const obj = new THREE.Mesh(PLANE1, m); obj.frustumCulled = false;
  const U = m.uniforms;
  return { obj, set(el, op, t) { U.uCol.value.setHex(COL[Math.max(0, Math.min(5, el | 0))]); U.uOp.value = op; U.uT.value = t; U.uDark.value = 0.8; } };
}

// ============================================================== 結界／光之盾的大法陣（給 index.html 的 makeSeal 用）
// createWardSeal({ el: 0 火 1 冰 2 雷 3 風 4 土 5 金（光之盾）, mobile, order, ground?, sigLo? })
//   → { obj, ring, star, inner, update(t, age, fade, dt), dispose() }
// obj：本地 XY 平面、直徑 1（半徑 0.5）、+Z 朝外（跟舊的 sealGeo 平面一樣，makeSeal 把群組縮放成 2R）。
// 三層前後錯開（後：外圈符字帶、中：符籙方印、前：內環＋元素圖樣＋元素篆字），每層都有暗色描邊（一般混色效果，亮背景看得到）。
// 外圈各元素自己的立體邊：火＝一圈火舌（十字雙片）、冰＝一圈冰晶齒（實體）、雷＝外圈跳動電弧、風＝繞圈斜細絲、土＝一圈岩塊（實體）、金＝往前升起的光絲。
// ring／star：外圈、中層方印的物件（名稱沿用 star 以相容主程式）（丟出去時主程式會直接改 rotation.z 讓它轉快）。
const WARD_PP = [12, 4, 9, 24, 0.7];
function wardTex(part, el, mobile) {
  const N = mobile ? 512 : 1024;
  return canvasTex(`ward|${part}|${el}|${N}`, N, g => {
    if (part === 'A') {
      g.circ(0.975, 9); g.circ(0.935, 3);
      for (let j = 0; j < 72; j++) { const a = j / 72 * TAU, r1 = j % 3 ? 0.948 : 0.96; g.poly([[Math.cos(a) * 0.935, Math.sin(a) * 0.935], [Math.cos(a) * r1, Math.sin(a) * r1]], j % 3 ? 2 : 3.5); }
      for (let k = 0; k < 20; k++) g.at(k / 20 * TAU, 0.86, () => runeG(g, k * 7 + 3, 0.085, 5));
      for (let k = 0; k < 20; k++) g.at((k + 0.5) / 20 * TAU, 0.86, () => g.dot(0, 0, 0.007));
      g.circ(0.79, 6); g.circ(0.765, 2);
    } else if (part === 'B') {   // V0.1.27：符籙方印（外圓內方＋雲紋＋方框內四個符字），取代五芒星
      fuG(g, 0.74, 8, 3.5);
    } else {
      g.circ(0.37, 6); g.circ(0.325, 2.2);
      for (let j = 0; j < 36; j++) { const a = j / 36 * TAU; g.poly([[Math.cos(a) * 0.33, Math.sin(a) * 0.33], [Math.cos(a) * 0.36, Math.sin(a) * 0.36]], j % 3 ? 1.5 : 3); }
      const each = (n, fn) => { for (let k = 0; k < n; k++) g.at(k / n * TAU, 0, fn); };
      if (el === 0) each(6, () => { g.poly([[0, -0.15], [0.03, -0.2], [-0.005, -0.25], [0.025, -0.3]], 5); g.poly([[-0.03, -0.16], [-0.045, -0.22], [-0.02, -0.26]], 3); });   // 火：往外竄的火苗
      else if (el === 1) each(6, () => { g.poly([[0, -0.15], [0, -0.3]], 5); for (const y of [-0.2, -0.25]) { g.poly([[0, y], [0.035, y - 0.035]], 3.5); g.poly([[0, y], [-0.035, y - 0.035]], 3.5); } });   // 冰：六芒雪花
      else if (el === 2) for (let k = 0; k < 3; k++) g.at(k / 3 * TAU, 0, () => g.poly([[0, -0.14], [0.04, -0.2], [-0.03, -0.22], [0.03, -0.3]], 5));   // 雷：三道閃電
      else if (el === 3) for (let arm = 0; arm < 3; arm++) { const pts = []; for (let s = 0; s <= 24; s++) { const u = s / 24, r = 0.15 + u * 0.15, a = arm * TAU / 3 + u * 2.6; pts.push([Math.cos(a) * r, Math.sin(a) * r]); } g.poly(pts, 5); }   // 風：三臂漩渦
      else if (el === 4) { const hex = (R, rot) => Array.from({ length: 6 }, (_, j) => { const a = rot + j * TAU / 6; return [Math.cos(a) * R, Math.sin(a) * R]; }); g.poly(hex(0.29, -Math.PI / 2), 5, true); g.poly(hex(0.2, 0), 3, true);
        each(6, () => g.poly([[-0.04, -0.21], [0, -0.26], [0.04, -0.21]], 3.5)); }   // 土：雙六角＋山形
      else each(12, () => g.poly([[0, -0.17], [0, -0.29]], 3.5));   // 金：光芒
      sigilG(g, el, 0.11, 6);
    }
  }, WARD_PP);
}
// 冰晶齒／岩塊：實體（假光照，不靠場景燈）
const SOL_VS = `varying vec3 vN; varying vec3 vV; varying vec3 vLP;
void main(){ mat4 im = mat4(1.0);
#ifdef USE_INSTANCING
  im = instanceMatrix;
#endif
  vec4 lp = im * vec4(position, 1.0); vLP = lp.xyz; vec4 mv = modelViewMatrix * lp; vN = normalize(normalMatrix * mat3(im) * normal); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }`;
const SOL_FS = `uniform vec3 uCol; uniform vec3 uGlow; uniform float uOp, uKind;
varying vec3 vN; varying vec3 vV; varying vec3 vLP;
void main(){ vec3 N = normalize(vN), V = normalize(vV); if (dot(N, V) < 0.0) N = -N; float ndv = clamp(dot(N, V), 0.0, 1.0);
  vec3 L = normalize(vec3(0.4, 0.8, 0.5)); float dif = clamp(dot(N, L), 0.0, 1.0); vec3 R = reflect(-V, N); float sp = pow(max(dot(R, L), 0.0), 22.0);
  vec3 c; float a;
  if (uKind < 0.5) { float fr = pow(1.0 - ndv, 2.0);   // 冰：玻璃
    c = mix(uCol * 0.5, mix(uCol, vec3(0.92, 0.98, 1.0), 0.45), fr * 0.7 + 0.1 + 0.25 * dif) + vec3(1.0) * sp * 0.9; a = 0.62 + 0.38 * fr; }
  else { float inner = smoothstep(0.0, 1.0, dot(N, normalize(-vec3(vLP.xy, 0.0))));   // 岩石：漫射＋朝法陣中心那面被元素光照亮
    c = uCol * (0.25 + 0.85 * dif) + uGlow * inner * 0.9 + vec3(0.25) * sp; a = 1.0; }
  a *= uOp; if (a < 0.003) discard; gl_FragColor = vec4(c * a, a); }`;
// 火舌（十字雙片）
const TONG_VS = `attribute vec4 aD; uniform float uT, uR, uGrow, uUp; varying vec2 vUV; varying float vS;
void main(){ float a = position.x, v = position.y, u = position.z;
  float L = aD.x * uGrow * (0.7 + 0.3 * sin(uT * (7.0 + aD.w * 6.0) + aD.w * 40.0)), w = aD.y;
  vec2 rd = vec2(cos(a), sin(a)), tg = vec2(-rd.y, rd.x);
  float sway = sin(uT * 6.0 + aD.w * 30.0 + v * 3.0) * 0.4 * v * v * L;
  float wd = w * pow(1.0 - v, 0.8) * (0.55 + 0.45 * sin(min(v * 4.0, 1.5708)));
  vec3 p = vec3(rd * (uR + v * L) + tg * sway, v * v * L * 0.35);
  if (aD.z < 0.5) p.xy += tg * u * wd; else p.z += u * wd;
  if (uUp > 0.0) { p = vec3(rd * (uR + v * L * 0.18) + tg * sway * 0.5, v * L * uUp); if (aD.z < 0.5) p.xy += tg * u * wd; else p.xy += rd * u * wd; }   // 地面結界：火舌往上竄（+Z＝上）
  vUV = vec2(u, v); vS = aD.w; gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0); }`;
const TONG_FS = `uniform float uT, uOp, uOc; varying vec2 vUV; varying float vS;
float th(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float tn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(th(i), th(i + vec2(1, 0)), f.x), mix(th(i + vec2(0, 1)), th(i + vec2(1, 1)), f.x), f.y); }
void main(){ float v = vUV.y, u = abs(vUV.x);
  float n2 = 0.5; if (uOc > 0.0) { n2 = tn(vec2(vUV.x * 6.0, v * 9.0 - uT * 8.0)); if (uOc < 1.0) n2 = mix(0.5, n2, uOc); }   // 效能：品質降低時第二層細雜訊淡成平均值（uOc＝1 時跟原本完全一樣；0 時不算）
  float n = tn(vec2(vUV.x * 2.5 + vS * 17.0, v * 4.0 - uT * 5.0)) * 0.65 + n2 * 0.35;
  float m = smoothstep(1.0, 0.45, u + (n - 0.5) * 0.6) * smoothstep(1.0, 0.55, v + (n - 0.5) * 0.45);
  float hot = smoothstep(0.5, 0.0, u) * (1.0 - v) * m;
  vec3 c = mix(vec3(0.55, 0.06, 0.01), vec3(1.0, 0.42, 0.06), smoothstep(0.1, 0.7, m)); c = mix(c, vec3(1.0, 0.78, 0.48), hot * 0.6);
  float a = m * uOp; if (a < 0.003) discard; gl_FragColor = vec4(c * a * 1.25, a * 0.7); }`;
function tongueGeo(n, seed, span = TAU) {
  const pos = [], aD = [], idx = [], NV = 6;
  for (let i = 0; i < n; i++) { const a = (i + (span < TAU ? 0.5 : 0) + (hash(seed + i) - 0.5) * 0.5) / n * span, L = 0.07 + 0.08 * hash(seed + i * 3.1), w = 0.026 + 0.014 * hash(seed + i * 5.7), sd = hash(seed + i * 9.1);
    for (let pl = 0; pl < 2; pl++) { const b = pos.length / 3;
      for (let j = 0; j <= NV; j++) for (const u of [-1, 1]) { pos.push(a, j / NV, u); aD.push(L, w, pl, sd); }
      for (let j = 0; j < NV; j++) { const k = b + j * 2; idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2); } } }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('aD', new THREE.Float32BufferAttribute(aD, 4)); g.setIndex(idx); return g;
}
// 沿圓周跳動的電弧（CPU 每 1/16 秒換形狀；十字雙片）：芯偏白（≤0.4）、外圈紫、alpha 遮一點背景（亮背景也看得到）
const ARC2_FS = `uniform vec3 uCol; uniform float uOp; varying float vV;
void main(){ float d = abs(vV); float core = exp(-d * d * 14.0), m = exp(-d * d * 2.5) * 0.6 + core; float a = m * uOp; if (a < 0.003) discard;
  gl_FragColor = vec4(mix(uCol, vec3(1.0), core * 0.4) * a * 1.4, a * 0.6); }`;
function makeArcs(nA, seg, col, r0, bul, zj, wBase, seedBase, z0 = 0, aSpan = 0) {
  const nv = nA * 2 * (seg + 1) * 2, g = new THREE.BufferGeometry(), pos = new Float32Array(nv * 3), av = new Float32Array(nv), idx = [];
  for (let q = 0; q < nA * 2; q++) for (let s = 0; s <= seg; s++) { const b = (q * (seg + 1) + s) * 2; av[b] = -1; av[b + 1] = 1; if (s < seg) idx.push(b, b + 1, b + 2, b + 1, b + 3, b + 2); }
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('aV', new THREE.BufferAttribute(av, 1)); g.setIndex(idx);
  const m = new THREE.ShaderMaterial({ uniforms: { uCol: { value: new THREE.Color(col) }, uOp: { value: 0 } }, vertexShader: ARC_VS,
    fragmentShader: ARC2_FS, side: THREE.DoubleSide, ...PREMUL });
  const me = new THREE.Mesh(g, m); me.frustumCulled = false; let ep = -1;
  const pts = new Float64Array((seg + 1) * 4);   // 效能：換形狀時重用同一塊暫存（以前每條電弧每次都配一串小陣列）
  function upd(t) {
    const e = Math.floor(t * 16); if (e === ep) return; ep = e;
    for (let i = 0; i < nA; i++) {
      const h = n => hash(e * 13.7 + i * 71.3 + n * 5.1 + seedBase);
      const span = 0.35 + h(2) * 0.7, on = h(0) < 0.8, a0 = aSpan ? 0.1 + h(1) * Math.max(0, aSpan - span - 0.2) : h(1) * TAU, b = bul * (0.4 + h(3));
      for (let s = 0; s <= seg; s++) { const u = s / seg, env = Math.sin(u * Math.PI), a = a0 + span * u;
        const r = on ? r0 + b * env + (h(10 + s) - 0.5) * bul * 0.9 * env : 0, z = on ? z0 + (h(40 + s) - 0.5) * zj * env : 0;
        pts[s * 4] = Math.cos(a) * r; pts[s * 4 + 1] = Math.sin(a) * r; pts[s * 4 + 2] = z; pts[s * 4 + 3] = a; }
      for (let pl = 0; pl < 2; pl++) for (let s = 0; s <= seg; s++) {
        const px = pts[s * 4], py = pts[s * 4 + 1], pz = pts[s * 4 + 2], a = pts[s * 4 + 3], w = on ? wBase * (0.45 + Math.sin(s / seg * Math.PI)) : 0, k = ((i * 2 + pl) * (seg + 1) + s) * 2 * 3;
        const sx = pl ? 0 : Math.cos(a) * w, sy = pl ? 0 : Math.sin(a) * w, sz = pl ? w : 0;
        pos[k] = px - sx; pos[k + 1] = py - sy; pos[k + 2] = pz - sz; pos[k + 3] = px + sx; pos[k + 4] = py + sy; pos[k + 5] = pz + sz;
      }
    }
    g.attributes.position.needsUpdate = true;
  }
  return { me, upd, mat: m, geo: g };
}

// V0.1.27（批判 #12）：opts.ground＝地面結界（森林）——整個法陣躺在地上當範圍圈（+Z＝上），外圈換成各元素「站起來」的低多邊形立體圍欄當主體：
//   火＝往上竄的火舌環＋焦黑石、冰＝直立冰牆片、雷＝暗紫樁＋兩層電網、風＝三層流線環＋暗綠塵屑、土＝岩柱圍欄。
//   符籙紋只在起手 0.4 秒內亮，之後淡到 opts.sigLo（地面 0.22、直立 0.4；光之盾 1）。
function solMat(body, glow, kind) {
  return new THREE.ShaderMaterial({ uniforms: { uCol: { value: new THREE.Color(body) }, uGlow: { value: new THREE.Color(glow) }, uOp: { value: 0 }, uKind: { value: kind } },
    vertexShader: SOL_VS, fragmentShader: SOL_FS, transparent: true, depthWrite: true, depthTest: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor });
}
function flatGeo(g) { g = g.index ? g.toNonIndexed() : g; g.computeVertexNormals(); return g; }
const _qz = new THREE.Quaternion(), _qx = new THREE.Quaternion(), _Z = new THREE.Vector3(0, 0, 1), _X = new THREE.Vector3(1, 0, 0);
// 一圈直立的實體：place(i, a) 回傳 [半徑, 高, 寬（切線）, 厚（徑向）, 往外傾]
function solRing(n, geo, mat, seed, place, span = TAU) {
  const me = new THREE.InstancedMesh(geo, mat, n), M = new THREE.Matrix4(), P = new THREE.Vector3(), S = new THREE.Vector3(), q = new THREE.Quaternion();
  for (let i = 0; i < n; i++) { const a = (i + (span < TAU ? 0.5 : 0) + (hash(i * 3.7 + seed) - 0.5) * 0.35) / n * span, [r, h, w, d, tilt] = place(i, a, hash(i * 5.3 + seed), hash(i * 9.1 + seed * 2));
    _qz.setFromAxisAngle(_Z, a + Math.PI / 2); _qx.setFromAxisAngle(_X, Math.PI / 2 + tilt); q.copy(_qz).multiply(_qx);   // 本地 Y（長軸）→ 往上，X → 切線
    P.set(Math.cos(a) * r, Math.sin(a) * r, h * 0.42); S.set(w, h / 2, d); M.compose(P, q, S); me.setMatrixAt(i, M); }
  return me;
}
export function createWardSeal(opts = {}) {
  const el = Math.max(0, Math.min(5, (opts.el ?? 5) | 0)), mobile = !!opts.mobile, ord = opts.order ?? 33, ground = !!opts.ground && el < 5;
  const sigLo = opts.sigLo ?? (el === 5 ? 1 : ground ? 0.05 : 0.15);   // 最終審核 S3：符紋只在起手 0.4 秒內，之後 0.2 秒內幾乎淡掉（只留一點點範圍感）
  // opts.arc（V0.1.27，結界擋怪距離維持 1 m）：只做本地 +Y 那半圈（遠半圈）當「矮牆」，高度 ×1.25；近半圈、往上的光絲、光點都不畫
  const arc = ground && !!opts.arc;
  // 效能：同一種結界（同元素、同手機版、同地面／矮牆）整組回收重用；回傳一次性的租約（ring／star／inner 還是同一組物件）
  const B = takeB(`W|${el}|${mobile}|${ground}|${arc}`, ord, () => buildWardSeal(el, mobile, ord, ground, arc)); let dead = false;
  return { obj: B.obj, ring: B.ring, star: B.star, inner: B.inner, update(t, age, fade, dt) { if (!dead) B.update(t, age, fade, dt, sigLo); }, dispose() { if (dead) return; dead = true; giveB(B); } };
}
function buildWardSeal(el, mobile, ord, ground, arc) {
  const SP = arc ? Math.PI : TAU, HK = arc ? 1.25 : 1;
  const col = COL[el], obj = new THREE.Group(), geo = PLANE1, mats = [], geos = [];
  const ZS = 0.03;   // 層距（半徑 0.6 公尺的結界 ≈ 3.6 公分）
  const lay = (part, z, ro, o) => { const m = slMat(wardTex(part, el, mobile), col, o); const me = new THREE.Mesh(geo, m); me.position.z = z; me.renderOrder = ord + ro; me.frustumCulled = false; obj.add(me); mats.push(m); return me; };
  const ring = lay('A', -ZS, 0, { dark: 0.78, bright: 1.25, sw: 0.5 }), star = lay('B', 0, 3, { dark: 0.75, bright: 1.3, sw: 0.4 }), inner = lay('C', ZS, 4, { dark: 0.8, bright: 1.3, sw: 0.3 });
  // ---- 外圈元素立體邊 ----
  const rim = new THREE.Group(); rim.renderOrder = ord + 1; obj.add(rim);
  const add = (me, ro) => { me.renderOrder = ord + ro; me.frustumCulled = false; rim.add(me); mats.push(me.material); geos.push(me.geometry); return me; };
  let tong = null, sol = null, arcs = null, arcs2 = null; const ribs = [], sols = [];
  if (ground) {
    const nn = (a, b) => mobile ? a : b;
    if (el === 0) {
      tong = add(new THREE.Mesh(tongueGeo(arc ? nn(12, 20) : nn(20, 34), 7.7, SP), new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 0 }, uR: { value: 0.48 }, uGrow: { value: 0 }, uUp: { value: 2.0 * HK }, uOc: { value: 1 } }, vertexShader: TONG_VS, fragmentShader: TONG_FS, side: THREE.DoubleSide, ...PREMUL })), 3);
      sols.push(add(solRing(nn(10, 16), flatGeo(new THREE.IcosahedronGeometry(1, 0)), solMat(0x2a1610, 0xff6a1a, 1), 3.1, (i, a, h1, h2) => [0.5 + (h1 - 0.5) * 0.03, 0.04 + 0.03 * h2, 0.03 + 0.015 * h1, 0.03, h1 * 2], SP), 2));   // 焦黑石
    } else if (el === 1) {
      const g = new THREE.OctahedronGeometry(1, 0); g.scale(1, 1, 0.45);
      sols.push(add(solRing(nn(14, 22), flatGeo(g), solMat(0x8fd8ff, col, 0), 1.7, (i, a, h1, h2) => [0.5 + (h2 - 0.5) * 0.04, (i % 3 === 0 ? 0.3 : 0.17) * (0.75 + 0.5 * h1) * HK, 0.05 + 0.03 * h2, 0.035, -0.12 + 0.24 * h1], SP), 2));   // 冰牆片
    } else if (el === 2) {
      sols.push(add(solRing(nn(8, 12), flatGeo(new THREE.OctahedronGeometry(1, 0)), solMat(0x2a1660, 0x9b7bff, 1), 2.9, (i, a, h1) => [0.5, (0.3 + 0.04 * h1) * HK, 0.012, 0.012, 0], SP), 2));   // 暗紫樁
      arcs = makeArcs(nn(5, 8), 14, 0x9b7bff, 0.5, 0.012, 0.06, 0.008, 4.4, 0.11 * HK, arc ? SP : 0); add(arcs.me, 5);
      arcs2 = makeArcs(nn(4, 7), 14, 0x9b7bff, 0.5, 0.012, 0.06, 0.007, 9.1, 0.24 * HK, arc ? SP : 0); add(arcs2.me, 5);   // 兩層電網
    } else if (el === 3) {
      for (let i = 0; i < (mobile ? 3 : 4); i++) {
        const m = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 0 }, uRev: { value: 2 }, uCol: { value: new THREE.Color(col) }, uR: { value: 0.5 - i * 0.025 }, uW: { value: 0.022 - i * 0.003 },
          uTx: { value: [0.1, -0.08, 0.12, -0.05][i] }, uTy: { value: [0.06, 0.1, -0.08, 0.04][i] }, uZ: { value: (0.03 + i * 0.075) * HK }, uSpd: { value: [0.6, -0.5, 0.75, -0.4][i] }, uOff: { value: i * 0.27 } },
          vertexShader: RIB_VS, fragmentShader: RIB_FS.replace('a * 0.22', 'a * 0.6').replace('void main(){', arc ? 'void main(){ if (sin(vAV.x) < -0.02) discard;' : 'void main(){'), side: THREE.DoubleSide, ...PREMUL });
        ribs.push(add(new THREE.Mesh(ribbonGeo(mobile ? 64 : 128), m), 5)); }
      sols.push(add(solRing(nn(10, 16), flatGeo(new THREE.TetrahedronGeometry(1, 0)), solMat(0x1e4a40, 0x9ef0d8, 1), 6.3, (i, a, h1, h2) => [0.47 + 0.05 * h1, (0.02 + 0.02 * h2) * HK, 0.012, 0.012, h1 * 3], SP), 2));   // 暗綠塵屑（跟著轉）
    } else {
      const g = new THREE.IcosahedronGeometry(1, 0), p = g.attributes.position; for (let i = 0; i < p.count; i++) { const k = 0.8 + 0.35 * hash(Math.round(p.getX(i) * 7) * 3.1 + Math.round(p.getY(i) * 7) * 5.3 + Math.round(p.getZ(i) * 7) * 7.9); p.setXYZ(i, p.getX(i) * k, p.getY(i) * k, p.getZ(i) * k); }
      sols.push(add(solRing(nn(9, 14), flatGeo(g), solMat(0x6a6256, 0xa8823a, 1), 4.2, (i, a, h1, h2) => [0.5 + (h2 - 0.5) * 0.03, (i % 2 ? 0.16 : 0.28) * (0.8 + 0.4 * h1) * HK, 0.045 + 0.02 * h2, 0.04, (h1 - 0.5) * 0.3], SP), 2));   // 岩柱圍欄
    }
  } else if (el === 0) {
    const g = tongueGeo(mobile ? 18 : 32, 7.7);
    tong = add(new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 0 }, uR: { value: 0.47 }, uGrow: { value: 0 }, uUp: { value: 0 }, uOc: { value: 1 } }, vertexShader: TONG_VS, fragmentShader: TONG_FS, side: THREE.DoubleSide, ...PREMUL })), 2);
  } else if (el === 1 || el === 4) {
    const n = el === 1 ? (mobile ? 18 : 30) : (mobile ? 10 : 18);
    let sg;
    if (el === 1) { sg = new THREE.OctahedronGeometry(1, 0); sg.scale(0.55, 1, 0.38); }
    else { sg = new THREE.IcosahedronGeometry(1, 0); const p = sg.attributes.position; for (let i = 0; i < p.count; i++) { const k = 0.75 + 0.4 * hash(Math.round(p.getX(i) * 7) * 3.1 + Math.round(p.getY(i) * 7) * 5.3 + Math.round(p.getZ(i) * 7) * 7.9); p.setXYZ(i, p.getX(i) * k, p.getY(i) * k * 0.8, p.getZ(i) * k); } }
    sg = sg.index ? sg.toNonIndexed() : sg; sg.computeVertexNormals();
    const m = new THREE.ShaderMaterial({ uniforms: { uCol: { value: new THREE.Color(el === 1 ? 0x7cc8ff : 0x6b4a2c) }, uGlow: { value: new THREE.Color(col) }, uOp: { value: 0 }, uKind: { value: el === 1 ? 0 : 1 } },
      vertexShader: SOL_VS, fragmentShader: SOL_FS, transparent: true, depthWrite: true, depthTest: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor });
    sol = new THREE.InstancedMesh(sg, m, n); const M = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), P = new THREE.Vector3(), S = new THREE.Vector3();
    for (let i = 0; i < n; i++) {
      const a = (i + (hash(i * 3.7 + el) - 0.5) * 0.4) / n * TAU, h1 = hash(i * 5.3 + 1.1), h2 = hash(i * 9.1 + 2.3);
      if (el === 1) { const L = (i % 2 ? 0.06 : 0.1) * (0.8 + 0.5 * h1); P.set(Math.cos(a) * (0.49 + L * 0.5), Math.sin(a) * (0.49 + L * 0.5), (h2 - 0.5) * 0.03);
        e.set((h2 - 0.5) * 0.9, (h1 - 0.5) * 0.6, a - Math.PI / 2); S.set(0.02 + 0.01 * h2, L * 0.6, 0.02); }
      else { const r = 0.5 + 0.03 * h1, sz = 0.02 + 0.02 * h2; P.set(Math.cos(a) * r, Math.sin(a) * r, (h1 - 0.5) * 0.05); e.set(h1 * 6, h2 * 6, a); S.set(sz * 1.2, sz, sz); }
      M.compose(P, q.setFromEuler(e), S); sol.setMatrixAt(i, M);
    }
    add(sol, 2);
  } else if (el === 2) {
    arcs = makeArcs(mobile ? 4 : 7, 14, 0x9a6cff, 0.49, 0.05, 0.07, 0.009, 4.4); add(arcs.me, 5);
  } else if (el === 3) {
    for (let i = 0; i < (mobile ? 2 : 3); i++) {
      const g = ribbonGeo(mobile ? 64 : 128);
      const m = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 0 }, uRev: { value: 2 }, uCol: { value: new THREE.Color(col) }, uR: { value: 0.5 + i * 0.035 }, uW: { value: 0.01 - i * 0.002 },
        uTx: { value: [0.42, -0.3, 0.18][i] }, uTy: { value: [0.25, 0.35, -0.45][i] }, uZ: { value: 0.01 + i * 0.015 }, uSpd: { value: [0.55, -0.42, 0.7][i] }, uOff: { value: i * 0.31 } },
        vertexShader: RIB_VS, fragmentShader: RIB_FS.replace('a * 0.22', 'a * 0.45'), side: THREE.DoubleSide, ...PREMUL });
      ribs.push(add(new THREE.Mesh(g, m), 5));
    }
  }
  // 共用：往前升起的光絲（金色光之盾多一點）＋光點
  const st = makeStreaks(el === 5 ? (mobile ? 10 : 18) : (mobile ? 5 : 9), col, el * 3.3 + 1, { r: 0.485, h: el === 5 ? 0.16 : 0.11, w: 0.004, spd: 0.5 });
  add(st, 6);
  const U = { uT: { value: 0 }, uOp: { value: 0 }, uRev: { value: 2 } };
  const pmode = [1, 2, 6, 3, 4, 5][el], psz = [0.01, 0.022, 0.009, 0.008, 0.012, 0.018][el];
  const pt = makeParticles(pmode, mobile ? 14 : 28, psz, col, el * 17.7 + 5, U); add(pt, 7);
  const LAY = [ring, star, inner], rv = [0, 0, 0];   // 效能：每格不再臨時建陣列／函式
  return {
    obj, ring, star, inner,
    // t：時間（秒）；age：出現多久（筆畫動畫）；fade：0～1；sigLo：符紋淡到多少（每次租用可以不同）
    update(t, age, fade, dt, sigLo) {
      const op = fade * (0.92 + 0.08 * Math.sin(t * 4)), sk = age < 0.4 ? 1 : Math.max(sigLo, 1 - (age - 0.4) / 0.2 * (1 - sigLo)), sop = op * sk;   // 符紋只在起手亮
      ring.rotation.z = t * 0.3; star.rotation.z = -t * 0.5; inner.rotation.z = t * 0.2;
      rv[0] = Math.min(1.05, age / 0.5); rv[1] = Math.min(1.05, Math.max(0, age - 0.12) / 0.5); rv[2] = Math.min(1.05, Math.max(0, age - 0.22) / 0.4);
      for (let i = 0; i < 3; i++) { const u = LAY[i].material.uniforms; u.uOp.value = sop; u.uRev.value = rv[i] >= 1.05 ? 2 : rv[i]; u.uT.value = t; }
      const sp = Math.min(1, Math.max(0, age / 0.35)); ring.position.z = -ZS * sp; inner.position.z = ZS * sp;   // 層慢慢分開
      const rk = op * Math.min(1, Math.max(0, (age - 0.3) / 0.3)), grow = 1 - Math.pow(1 - Math.min(1, Math.max(0, (age - 0.3) / 0.35)), 3);
      rim.rotation.z = ground ? 0 : el === 4 ? t * 0.25 : el === 1 ? -t * 0.12 : 0;
      for (const m of sols) { m.material.uniforms.uOp.value = rk; m.scale.set(1, 1, 0.05 + 0.95 * grow); m.visible = rk > 0.003; if (el === 3 && !arc) m.rotation.z = t * 1.4; }   // 地面：從地上長出來
      if (tong) { const u = tong.material.uniforms; u.uT.value = t; u.uOp.value = rk; u.uGrow.value = grow; u.uOc.value = fxOc(); tong.visible = rk >= 0.003; }   // 效能：火舌還沒長出來（透明度 0，本來每個像素都會被丟掉）就不畫
      if (sol) { sol.material.uniforms.uOp.value = rk; sol.scale.setScalar(0.6 + 0.4 * grow); sol.visible = rk > 0.003; }
      if (arcs) { arcs.upd(t); arcs.mat.uniforms.uOp.value = rk * (0.75 + 0.25 * Math.sin(t * 40)); }
      if (arcs2) { arcs2.upd(t + 0.37); arcs2.mat.uniforms.uOp.value = rk * (0.75 + 0.25 * Math.sin(t * 33)); }
      for (const r of ribs) { r.material.uniforms.uT.value = t; r.material.uniforms.uOp.value = rk; }
      st.material.uniforms.uT.value = t; st.material.uniforms.uOp.value = rk; st.visible = !arc && rk >= 0.003;   // 效能：透明度 0（每個像素都會被丟掉）時不畫
      U.uT.value = t; U.uOp.value = rk; pt.visible = !arc && rk > 0;
    },
    kill() { for (const g of geos) g.dispose(); for (const m of sols) m.dispose(); if (sol) sol.dispose(); obj.removeFromParent(); },   // 池子滿了：只釋放專屬的幾何，材質不 dispose（重用過的材質身上掛著好幾種場景狀態的 program，一釋放會全部被刪、下次重編），放掉讓 GC 收
  };
}
