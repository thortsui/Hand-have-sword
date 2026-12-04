// 手心法陣（陰陽道風格）three.js r170
// 匯出：createPalmSeal(opts) → { obj, update(t, dt, { fade }), dispose() }
//   opts = { el: 0 火 1 冰 2 雷 3 風 4 土 5 金, el2?: 第二元素（融合）, kind, mobile, scale=1, order=40 }
// 法陣在本地 XY 平面、面向 +Z，直徑約 1。遊戲把 +Z 對齊手心法線。
// 結構（由後往前，Z 方向分層，各層不同速度／方向旋轉）：
//   靈氣環（元素專屬：火焰、冰稜、雷霧、塵沙、金光）→ 細符文帶 → 九字外環 → 雙線五芒星 → 內環刻度＋招式圖樣 → 中心大字
//   ＋邊緣往 +Z 升起的細光柱、光點；元素小特效（火星、霜花、電弧、氣流帶、碎砂、金星）
// 貼圖：canvas 一次畫三個通道（R＝清楚線條、G＝暗色描邊／遮擋、B＝柔光），依 層＋元素＋kind 快取。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const PREMUL = { transparent: true, depthWrite: false, depthTest: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const fract = x => x - Math.floor(x);
const hash = n => fract(Math.sin(n * 127.1 + 311.7) * 43758.5453);
const TAU = Math.PI * 2;

// 元素顏色（主色）與中心字
const COL = [0xff7a26, 0x7cc8ff, 0x9a6cff, 0x3ef0b4, 0xe8a24e, 0xffc850];
const CH = ['火', '冰', '雷', '風', '土', '陣'];
const FIVE = [0xff7a26, 0x7cc8ff, 0x9a6cff, 0x3ef0b4, 0xe8a24e];
// 每一招：中心字下方的小字、刻度數
const KIND = {
  orb: ['球', 24], bolt: ['矢', 36], spread: ['散', 30], meteor: ['隕', 27], orbit: ['環', 40], rain: ['雨', 48], pillar: ['柱', 32],
  vortex: ['渦', 33], nova: ['爆', 60], ward: ['結', 24], fuse: ['合', 50], cannon: ['砲', 42], ult: ['極', 72], stance: ['構', 64],
};
const FONT = '"Noto Serif TC","PMingLiU","MingLiU","Songti TC","BiauKai","DFKai-SB","Noto Serif JP",serif';
const TINY = '急急如律令天地玄黄日月星辰青龍白虎朱雀玄武勅令元始安鎮普告萬靈岳瀆真官土地祇靈';

// ---------------- canvas 貼圖（三通道）----------------
const TEX = new Map();
function canvasTex(key, N, draw) {
  if (TEX.has(key)) return TEX.get(key);
  const cv = document.createElement('canvas'); cv.width = cv.height = N;
  const x = cv.getContext('2d'), c = N / 2, U = N / 1024;
  x.fillStyle = '#000'; x.fillRect(0, 0, N, N);
  x.globalCompositeOperation = 'lighter'; x.translate(c, c); x.lineCap = x.lineJoin = 'round';
  // 三個筆刷：G＝描邊（加粗、微糊）、B＝柔光（加粗、大糊）、R＝線條（清楚）
  const passes = [
    { col: 'rgb(0,255,0)', ext: 7, blur: 5, alpha: 1, name: 'o' },
    { col: 'rgb(0,0,255)', ext: 4, blur: 20, alpha: 0.75, name: 'g' },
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
float fbm(vec2 p){ float s = 0.0, a = 0.5; for (int i = 0; i < OCT; i++) { s += a * n2(p); p = p * 2.03 + vec2(1.7, 9.2); a *= 0.5; } return s / (1.0 - pow(0.5, float(OCT))); }
// x 方向有週期（繞圓一圈接得起來）的雜訊
float n2p(vec2 p, float per){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); vec2 j = vec2(mod(i.x + 1.0, per), i.y); i.x = mod(i.x, per);
  return mix(mix(h21(i), h21(vec2(j.x, i.y)), f.x), mix(h21(i + vec2(0, 1)), h21(vec2(j.x, i.y + 1.0)), f.x), f.y); }
float fbmP(vec2 p, float per){ float s = 0.0, a = 0.5; for (int i = 0; i < OCT; i++) { s += a * n2p(p, per); p = p * 2.0 + vec2(0.0, 7.3); per *= 2.0; a *= 0.5; } return s / (1.0 - pow(0.5, float(OCT))); }`;
const AURA_VS = `varying vec2 vP; void main(){ vP = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const AURA_FS = `uniform float uT, uOp, uRev, uMode; uniform vec3 uCol; varying vec2 vP;` + NOISE + `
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
  const g = new THREE.InstancedBufferGeometry(); g.index = QUAD.index; g.setAttribute('corner', QUAD.attributes.corner);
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
  const U = { uT: { value: 0 }, uOp: { value: 0 }, uRev: { value: 0 } };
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
    const am = new THREE.ShaderMaterial({ uniforms: { uT: U.uT, uOp: { value: 0 }, uRev: U.uRev, uMode: { value: e }, uCol: { value: new THREE.Color(COL[e]) } },
      defines: { OCT: mobile ? 2 : 4 }, vertexShader: AURA_VS, fragmentShader: AURA_FS, side: THREE.DoubleSide, ...PREMUL });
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
  const sg = new THREE.InstancedBufferGeometry(); sg.index = STREAK_GEO.index; sg.setAttribute('corner', STREAK_GEO.attributes.corner);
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
      U.uT.value = t; U.uRev.value = rev; U.uOp.value = fade * eo;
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
// 符文（不用字型、不是中文字）：北歐古符文風格的線條，座標 -0.5～0.5
const RUNE_SHAPES = [
  [[[0, -.5], [0, .5]], [[0, -.2], [.3, -.45]], [[0, 0], [.3, -.25]]],
  [[[-.2, .5], [-.2, -.5], [.25, -.2], [.25, .5]]],
  [[[-.15, -.5], [-.15, .5]], [[-.15, -.25], [.2, 0], [-.15, .25]]],
  [[[-.1, -.5], [-.1, .5]], [[-.1, -.35], [.25, -.15]], [[-.1, -.1], [.25, .1]]],
  [[[-.2, .5], [-.2, -.5], [.2, -.3], [-.2, -.05], [.2, .5]]],
  [[[.2, -.4], [-.2, 0], [.2, .4]]],
  [[[-.25, -.4], [.25, .4]], [[.25, -.4], [-.25, .4]]],
  [[[-.15, .5], [-.15, -.5], [.2, -.3], [-.15, -.1]]],
  [[[-.2, -.5], [-.2, .5]], [[.2, -.5], [.2, .5]], [[-.2, -.15], [.2, .15]]],
  [[[-.05, -.4], [-.25, -.15], [-.05, .1]], [[.05, -.1], [.25, .15], [.05, .4]]],
  [[[0, -.5], [0, .5]], [[0, -.5], [.2, -.3]], [[0, .5], [-.2, .3]]],
  [[[0, -.5], [0, .5]], [[-.25, -.5], [0, -.15], [.25, -.5]]],
  [[[0, -.5], [0, .5]], [[-.25, -.25], [0, -.5], [.25, -.25]]],
  [[[-.2, -.5], [-.2, .5]], [[-.2, -.5], [.2, -.25], [-.2, 0], [.2, .25], [-.2, .5]]],
  [[[-.2, -.5], [-.2, .5]], [[.2, -.5], [.2, .5]], [[-.2, -.5], [.2, -.1]], [[.2, -.5], [-.2, -.1]]],
  [[[-.2, .5], [.2, -.05], [0, -.4], [-.2, -.05], [.2, .5]]],
  [[[-.25, -.4], [-.25, .4], [.25, -.4], [.25, .4], [-.25, -.4]]],
];
function drawRune(x, k, s, w) {   // 在原點畫第 k 個符文，高 s、線寬 w
  x.save(); x.lineWidth = w; x.lineCap = x.lineJoin = 'round'; x.beginPath();
  for (const pl of RUNE_SHAPES[k % RUNE_SHAPES.length]) pl.forEach((p, j) => j ? x.lineTo(p[0] * s, p[1] * s) : x.moveTo(p[0] * s, p[1] * s));
  x.stroke(); x.restore();
}
function drawSigil(x, el, r, w) {   // 元素符號（鍊金術風格）：火△ 冰▽ 風△加橫線 土▽加橫線 雷＝閃電折線 其他＝雙圓
  x.save(); x.lineWidth = w; x.lineCap = x.lineJoin = 'round'; x.beginPath();
  const tri = up => { const s = up ? -1 : 1; x.moveTo(0, s * r); x.lineTo(r * 0.87, -s * r * 0.5); x.lineTo(-r * 0.87, -s * r * 0.5); x.closePath(); };
  if (el === 0) tri(true);
  else if (el === 1) tri(false);
  else if (el === 3) { tri(true); x.moveTo(-r * 0.62, 0.05 * r); x.lineTo(r * 0.62, 0.05 * r); }
  else if (el === 4) { tri(false); x.moveTo(-r * 0.62, -0.05 * r); x.lineTo(r * 0.62, -0.05 * r); }
  else if (el === 2) { x.moveTo(r * 0.25, -r); x.lineTo(-r * 0.35, r * 0.1); x.lineTo(r * 0.3, r * 0.05); x.lineTo(-r * 0.25, r); }
  else { x.arc(0, 0, r * 0.8, 0, Math.PI * 2); x.moveTo(r * 0.4, 0); x.arc(0, 0, r * 0.4, 0, Math.PI * 2); }
  x.stroke(); x.restore();
}

const _texCache = new Map();
// V0.1.20（使用者要求）：線條約 2 倍粗、亮度約 1.6 倍；外圈（圓＋符文）和中間星形分成兩張，反方向轉
function simpleSealTex(cA, cB, mobile, part, dark = false) {   // dark：暗色描邊版（墊在底下，亮背景上線條才不會糊成一片白）
  const key = cA + '_' + cB + (mobile ? 'm' : '') + part + (dark ? 'd' : '');
  if (_texCache.has(key)) return _texCache.get(key);
  const N = mobile ? 256 : 512, cv = document.createElement('canvas'); cv.width = cv.height = N;
  const x = cv.getContext('2d'), c = N / 2, DK = 'rgba(8,6,20,1)', hex = v => (dark ? DK : '#' + v.toString(16).padStart(6, '0'));
  x.translate(c, c);
  const ring = (r, w, col, blur) => { if (dark) { if (col === '#ffffff') return; col = DK; w += 0.03; blur = 0; } x.beginPath(); x.arc(0, 0, r * c, 0, Math.PI * 2); x.lineWidth = w * c; x.strokeStyle = col; x.shadowColor = col; x.shadowBlur = blur * c; x.stroke(); };
  if (part === 'outer') {
    ring(0.86, 0.12, hex(cA), 0.08); ring(0.86, 0.048, '#ffffff', 0.03);   // 外圈：一個清楚的圓
    ring(0.62, 0.05, hex(cA), 0.04);                                       // 符文帶內緣
    const n = 12;   // 符文（線條畫的，不是文字），沿著圓排一圈
    for (let k = 0; k < n; k++) { const a = k / n * Math.PI * 2; x.save(); x.rotate(a); x.translate(0, -0.74 * c);
      x.shadowColor = x.strokeStyle = hex(cB); x.shadowBlur = dark ? 0 : 0.05 * c; drawRune(x, k * 5 + 2, 0.14 * c, (dark ? 0.11 : 0.08) * c);
      if (!dark) { x.shadowBlur = 0; x.strokeStyle = 'rgba(255,255,255,0.9)'; drawRune(x, k * 5 + 2, 0.14 * c, 0.036 * c); } x.restore(); }
  } else {
    // 中間一顆五角星（一筆畫的星形，尖角碰到內圈）：先畫元素色的光，再疊一條白色的線
    const star = (w, col, blur) => { x.beginPath(); for (let k = 0; k <= 5; k++) { const a = -Math.PI / 2 + k * 2 * (Math.PI * 2 / 5), px = Math.cos(a) * 0.56 * c, py = Math.sin(a) * 0.56 * c; if (k) x.lineTo(px, py); else x.moveTo(px, py); }
      x.closePath(); x.lineJoin = 'round'; x.lineWidth = w * c; x.strokeStyle = col; x.shadowColor = col; x.shadowBlur = blur * c; x.stroke(); };
    if (dark) star(0.13, DK, 0); else { star(0.1, hex(cA), 0.07); star(0.04, 'rgba(255,255,255,0.95)', 0.02); }
  }
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  _texCache.set(key, t); return t;
}
export function createPalmSeal(opts = {}) {
  const el = typeof opts.el === 'number' ? opts.el : 5, el2 = typeof opts.el2 === 'number' ? opts.el2 : el;
  const cA = COL[Math.max(0, Math.min(5, el))], cB = COL[Math.max(0, Math.min(5, el2))];
  const obj = new THREE.Group(), geo = new THREE.PlaneGeometry(1, 1), BRIGHT = 1.6;
  const mk = (part, dark) => { const mat = new THREE.MeshBasicMaterial({ map: simpleSealTex(cA, cB, !!opts.mobile, part, dark), transparent: true, depthWrite: false, depthTest: false, blending: dark ? THREE.NormalBlending : THREE.AdditiveBlending, side: THREE.DoubleSide, opacity: 0 });
    if (!dark) mat.color.setScalar(BRIGHT); const m = new THREE.Mesh(geo, mat); m.renderOrder = (opts.order ?? 0) - (dark ? 1 : 0); m.frustumCulled = false; obj.add(m); return m; };
  const outerD = mk('outer', true), innerD = mk('inner', true), outer = mk('outer'), inner = mk('inner'), DARK_OP = 0.45;
  return {
    obj,
    update(t, dt, st = {}) {
      const f = st.fade ?? 1, grow = Math.min(1, t / 0.18);                 // 0.18 秒展開
      const sc = 0.6 + 0.4 * (1 - Math.pow(1 - grow, 3)); for (const m of [outer, inner, outerD, innerD]) m.scale.setScalar(sc);
      outer.rotation.z = outerD.rotation.z = -t * 2.1;                       // 外圈順時針，約 3 秒一圈
      inner.rotation.z = innerD.rotation.z = t * 1.6;                        // 中間星形反方向轉
      const op = f * grow * (0.9 + 0.1 * Math.sin(t * 9)); outer.material.opacity = inner.material.opacity = op; outerD.material.opacity = innerD.material.opacity = op * DARK_OP;
      return f > 0 || t < 0.2;
    },
    dispose() { geo.dispose(); for (const m of [outer, inner, outerD, innerD]) m.material.dispose(); },
  };
}
