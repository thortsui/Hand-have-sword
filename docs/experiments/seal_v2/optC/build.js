// 法陣 v2 方案 C「魂系符線細絲」：node build.js → layer1..5.svg、center_*.svg、composite_fire.svg、layers.json、preview.html
// 全部 viewBox 0 0 1024 1024、透明底、只用 currentColor；沒有文字、濾鏡、漸層。半徑以半張圖為 1。
const fs = require('fs'), path = require('path');
const C = 512, D2R = Math.PI / 180;
const f = n => (Math.round(n * 100) / 100).toString();
const P = (r, deg) => [C + Math.sin(deg * D2R) * r * C, C - Math.cos(deg * D2R) * r * C];   // 0° 在正上方，順時針
const pt = (r, deg) => P(r, deg).map(f).join(',');
const U = (x, y) => f(C + x * C) + ',' + f(C + y * C);                                       // 中心圖騰用的直角座標
// 環帶片段：內緣 a0→a1，外緣整段偏 skew 度（兩端變成斜切的刀口）
function sec(r0, r1, a0, a1, skew = 0) {
  const R0 = f(r0 * C), R1 = f(r1 * C), big = Math.abs(a1 - a0) > 180 ? 1 : 0;
  return `<path d="M${pt(r0, a0)}A${R0},${R0} 0 ${big} 1 ${pt(r0, a1)}L${pt(r1, a1 + skew)}A${R1},${R1} 0 ${big} 0 ${pt(r1, a0 + skew)}Z"/>`;
}
const arc = (r, a0, a1, w) => { const R = f(r * C); return `<path d="M${pt(r, a0)}A${R},${R} 0 ${Math.abs(a1 - a0) > 180 ? 1 : 0} 1 ${pt(r, a1)}" fill="none" stroke="currentColor" stroke-width="${w}"/>`; };
const poly = pts => `<path d="M${pts.map(p => p.map(f).join(',')).join('L')}Z"/>`;
const line = (a, b, w) => `<path d="M${a.map(f).join(',')}L${b.map(f).join(',')}" fill="none" stroke="currentColor" stroke-width="${w}"/>`;
const dia = (r, a, dr, da) => poly([P(r + dr, a), P(r, a + da), P(r - dr, a), P(r, a - da)]);   // 菱形鉚點（徑向半長 dr、切向半角 da）
const rep = (n, fn) => { let s = ''; for (let k = 0; k < n; k++) s += fn(k * 360 / n); return s; };
const lerp = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];

// ---- 第 1 層 外刃環（0.90–0.98，三次對稱）：粗重的斷開弧段，刀口斜切 ----
const L1 = rep(3, o =>
  sec(0.922, 0.97, o + 2, o + 72, 3) + sec(0.922, 0.97, o + 76, o + 88, 3) +
  poly([P(0.922, o + 30), P(0.922, o + 40), P(0.9, o + 27)]) +                    // 往內的刃齒
  poly([P(0.97, o + 82), P(0.97, o + 91), P(0.98, o + 96)]) +                     // 往外的刃尖
  dia(0.946, o + 106, 0.03, 2.4) + arc(0.905, o + 84, o + 120, 3));
// ---- 第 2 層 細絲放射（0.77–0.86，十二次對稱）：極細、長短錯落 ----
const L2 = rep(12, o => {
  let s = ''; [[0, 1], [5, 0.3], [10, 0.58], [15, 0.2], [20, 0.8], [25, 0.42]].forEach(([d, len], i) => {
    const r1 = 0.772 + 0.086 * len;
    s += i === 0 ? poly([P(0.772, o - 1.3), P(0.772, o + 1.3), P(r1, o)]) : line(P(0.772, o + d), P(r1, o + d), 3);
  });
  return s + arc(0.774, o + 15, o + 25, 2.6) + dia(0.835, o + 10, 0.012, 0.8);
});
// ---- 第 3 層 刀刻斜切帶（0.61–0.73，六次對稱）：粗的斜切平行四邊形成組＋菱形鉚點 ----
const L3 = rep(6, o =>
  [3, 12, 21, 30].map((d, i) => sec(0.625 + (i === 3 ? 0.03 : 0), 0.715, o + d, o + d + 5, 7)).join('') +
  dia(0.67, o + 50, 0.034, 2.6) + arc(0.613, o + 43, o + 57, 3) + arc(0.727, o + 43, o + 57, 3));
// ---- 第 4 層 節點連線（0.43–0.57，五次對稱）：菱形節點→粗連桿→空心節點→斷開的細絲，五支不相連的鉤爪 ----
const L4 = rep(5, o => {
  const A = P(0.54, o), B = P(0.455, o + 24), E = P(0.5, o + 52);
  return dia(0.54, o, 0.026, 2.6) + `<circle cx="${f(B[0])}" cy="${f(B[1])}" r="7.5" fill="none" stroke="currentColor" stroke-width="3.5"/>` +
    line(lerp(A, B, 0.16), lerp(B, A, 0.1), 6) +
    line(lerp(B, E, 0.09), lerp(B, E, 0.55), 2.8) + line(lerp(B, E, 0.68), lerp(B, E, 0.9), 2.8) +
    dia(0.5, o + 52, 0.013, 1.5) + line(P(0.515, o), P(0.44, o), 2.8) + arc(0.562, o + 36, o + 62, 2.8);
});
// ---- 第 5 層 內鎖環（0.31–0.39，四次對稱）：粗短弧＋外甩的刃刺＋內扣的齒 ----
const L5 = rep(4, o =>
  sec(0.335, 0.366, o + 8, o + 62, -6) +
  poly([P(0.366, o + 50), P(0.366, o + 58), P(0.39, o + 68)]) +
  poly([P(0.335, o + 10), P(0.335, o + 20), P(0.31, o + 6)]) +
  dia(0.35, o + 78, 0.017, 2.4));

// ---- 中心元素圖騰（半徑 ≤ 0.27） ----
const centers = {};
centers.fire = `<path fill-rule="evenodd" d="M${U(0.01, -0.268)}C${U(0.03, -0.16)} ${U(0.175, -0.08)} ${U(0.175, 0.07)}C${U(0.175, 0.18)} ${U(0.09, 0.25)} ${U(0, 0.25)}C${U(-0.09, 0.25)} ${U(-0.175, 0.18)} ${U(-0.175, 0.07)}C${U(-0.175, 0.0)} ${U(-0.14, -0.06)} ${U(-0.115, -0.125)}C${U(-0.1, -0.06)} ${U(-0.08, -0.03)} ${U(-0.05, -0.02)}C${U(-0.075, -0.11)} ${U(-0.04, -0.2)} ${U(0.01, -0.268)}Z` +
  `M${U(0.015, 0.0)}C${U(0.03, 0.06)} ${U(0.085, 0.09)} ${U(0.085, 0.145)}C${U(0.085, 0.195)} ${U(0.045, 0.215)} ${U(0.0, 0.215)}C${U(-0.045, 0.215)} ${U(-0.085, 0.19)} ${U(-0.085, 0.14)}C${U(-0.085, 0.085)} ${U(-0.01, 0.06)} ${U(0.015, 0.0)}Z"/>`;
centers.ice = rep(6, o => poly([P(0.055, o), P(0.105, o + 11), P(0.268, o), P(0.105, o - 11)]) +
  line(P(0.15, o), P(0.215, o + 15), 9) + line(P(0.15, o), P(0.215, o - 15), 9)) + rep(6, o => dia(0.085, o + 30, 0.03, 9));
const UU = (x, y) => [C + x * C, C + y * C];
centers.thunder = poly([[0.075, -0.265], [-0.12, 0.035], [-0.015, 0.035], [-0.07, 0.265], [0.125, -0.065], [0.02, -0.065]].map(p => UU(...p))) +
  poly([[-0.2, -0.15], [-0.135, -0.185], [-0.215, -0.04]].map(p => UU(...p))) + poly([[0.2, 0.15], [0.135, 0.185], [0.215, 0.04]].map(p => UU(...p)));
centers.wind = rep(3, o => { const a = [], b = []; for (let i = 0; i <= 28; i++) { const u = i / 28, r = 0.045 + 0.2 * u, w = 0.034 * Math.pow(Math.sin(Math.PI * Math.min(1, u * 1.25) * 0.8 + 0.0), 0.8) * (1 - u * u * u) + 0.002, ang = o + u * 205; a.push(P(r + w, ang)); b.unshift(P(r - w, ang)); } return poly(a.concat(b)); }) +
  `<circle cx="512" cy="512" r="13" fill="currentColor"/>`;
{ const A = [-0.01, -0.262], R = [0.09, 0.1], L = [-0.105, 0.1], eL = y => lerp(A, L, (y - A[1]) / (L[1] - A[1])), eR = y => lerp(A, R, (y - A[1]) / (R[1] - A[1]));
  const q = pts => poly(pts.map(p => UU(...p)));
  centers.earth = q([A, eR(-0.1), eL(-0.035)]) + q([eL(-0.005), eR(-0.07), R, L]) +
    q([[-0.165, -0.055], [-0.125, 0.1], [-0.235, 0.1]]) + q([[0.155, -0.115], [0.235, 0.1], [0.11, 0.1]]) +
    q([[-0.225, 0.135], [0.225, 0.135], [0.175, 0.175], [-0.175, 0.175]]) + q([[-0.125, 0.205], [0.125, 0.205], [0.085, 0.237], [-0.085, 0.237]]); }

const wrap = body => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" fill="currentColor">${body}</svg>\n`;
const layers = [
  { file: 'layer1.svg', body: L1, name: '外刃環', role: 'outer', rIn: 0.90, rOut: 0.98, spin: -0.6, note: '粗重的斷開弧段，刀口斜切、帶刃齒與菱形鉚點；三次對稱，最外圈輪廓' },
  { file: 'layer2.svg', body: L2, name: '細絲放射', role: 'outer', rIn: 0.77, rOut: 0.86, spin: 1.1, note: '長短錯落的極細放射線與細楔；十二次對稱，是整張圖最輕的一層' },
  { file: 'layer3.svg', body: L3, name: '刀刻斜切帶', role: 'mid', rIn: 0.61, rOut: 0.73, spin: -1.6, note: '成組的粗斜切平行四邊形＋菱形鉚點；六次對稱，轉起來像鋸齒' },
  { file: 'layer4.svg', body: L4, name: '節點連線', role: 'mid', rIn: 0.43, rOut: 0.57, spin: 0.8, note: '菱形節點、空心節點與斷開的細絲組成五支鉤爪；五次對稱、帶旋向' },
  { file: 'layer5.svg', body: L5, name: '內鎖環', role: 'inner', rIn: 0.31, rOut: 0.39, spin: -0.55, note: '粗短弧配外甩刃刺與內扣齒；四次對稱，框住中心圖騰' },
  { file: 'center_{el}.svg', body: null, name: '中心元素圖騰', role: 'center', rIn: 0, rOut: 0.27, spin: 0, note: '火焰／冰晶／閃電／風渦／山岩五選一，實心剪影；火、雷、土有上下方向，建議不轉' },
];
const dir = __dirname, w = (n, s) => fs.writeFileSync(path.join(dir, n), s);
for (const l of layers) if (l.body) w(l.file, wrap(l.body));
for (const el in centers) w(`center_${el}.svg`, wrap(centers[el]));
const comp = el => wrap(layers.map(l => `<g>${l.body || centers[el]}</g>`).join(''));
w('composite_fire.svg', comp('fire'));
w('layers.json', JSON.stringify(layers.map(({ body, ...r }) => r), null, 2) + '\n');
// 預覽頁（深色底、火色）：合成大圖＋96／48 px 縮圖＋各層＋五個中心
const box = (svg, px, cap) => `<div class="b" style="width:${px}px"><div style="width:${px}px;height:${px}px">${svg}</div>${cap ? `<p>${cap}</p>` : ''}</div>`;
w('preview.html', `<!doctype html><meta charset="utf-8"><style>body{margin:0;width:1024px;background:#0b0d11;color:#ff6a1a;font:12px sans-serif}.r{display:flex;flex-wrap:wrap;align-items:flex-end;gap:4px;padding:4px}.b p{margin:2px 0;color:#889;text-align:center}svg{display:block;width:100%;height:100%}</style>
<div class="r">${box(comp('fire'), 500, '')}<div><div class="r">${['fire', 'ice', 'thunder', 'wind', 'earth'].map(e => box(comp(e), 96, '96')).join('')}</div><div class="r">${['fire', 'ice', 'thunder', 'wind', 'earth'].map(e => box(comp(e), 48, '48')).join('')}</div><div class="r">${['fire', 'ice', 'thunder', 'wind', 'earth'].map(e => box(wrap(centers[e]), 96, e)).join('')}</div></div></div>
<div class="r">${layers.filter(l => l.body).map((l, i) => box(wrap(l.body), 198, 'L' + (i + 1))).join('')}</div>
<div class="r">${['fire', 'ice', 'thunder', 'wind', 'earth'].map(e => box(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="350 350 324 324" fill="currentColor">${L5}${centers[e]}</svg>`, 198, e)).join('')}</div>`);
console.log('ok', fs.readdirSync(dir).join(' '));
