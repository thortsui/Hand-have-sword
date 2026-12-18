// 方案 B「青銅圖騰紋章」：執行 node build.js 產生各層 SVG、composite、layers.json、preview.html
// 座標：以畫布中心為原點、單位 px（半張圖 = 512）。全部用 currentColor，無文字、無濾鏡、無漸層。
const fs = require('fs'), path = require('path');
const C = 512, TAU = Math.PI * 2, f = n => +n.toFixed(1);
const rep = (n, inner, off = 0) => Array.from({ length: n }, (_, k) => `<g transform="rotate(${f(off + k * 360 / n)})">${inner}</g>`).join('');
const S = (w, extra = '') => `fill="none" stroke="currentColor" stroke-width="${w}" ${extra}`;
const ring = (r, w) => `<circle r="${f(r * C)}" ${S(w)}/>`;
const pl = (pts, w, extra = 'stroke-linejoin="miter" stroke-linecap="butt"') => `<path d="M${pts.map(p => f(p[0]) + ' ' + f(p[1])).join('L')}" ${S(w, extra)}/>`;
// 極座標折線（r 以半張圖為 1、a 弧度）：等半徑的段會自動變成圓弧
function polar(pts, w, extra) {
  const out = [];
  for (let i = 0; i < pts.length; i++) {
    if (i === 0) { out.push(pts[0]); continue; }
    const [r0, a0] = pts[i - 1], [r1, a1] = pts[i], n = Math.max(1, Math.ceil(Math.abs(a1 - a0) / 0.03));
    for (let s = 1; s <= n; s++) out.push([r0 + (r1 - r0) * s / n, a0 + (a1 - a0) * s / n]);
  }
  return pl(out.map(([r, a]) => [C * r * Math.cos(a), C * r * Math.sin(a)]), w, extra);
}

// 1 外框環：厚實銅鏡緣＋向內鋸齒紋
function layer1() {
  const n = 60, da = TAU / n, r0 = 0.952 * C, r1 = 0.912 * C;
  const tooth = `<path d="M${f(r0 * Math.cos(-da * 0.42))} ${f(r0 * Math.sin(-da * 0.42))}L${f(r1)} 0L${f(r0 * Math.cos(da * 0.42))} ${f(r0 * Math.sin(da * 0.42))}Z" fill="currentColor"/>`;
  return ring(0.965, 14) + rep(n, tooth);
}
// 2 回紋帶：24 個方折回紋（雷紋）
function layer2() {
  const n = 24, da = TAU / n, R = v => 0.775 + v * 0.09;
  const unit = polar([[0.08, 0], [0.08, 1], [0.92, 1], [0.92, 0], [0.36, 0], [0.36, 0.64], [0.64, 0.64], [0.64, 0.32]].map(([u, v]) => [R(v), u * da]), 7);
  return rep(n, unit);
}
// 3 乳釘雲紋環：12 顆乳釘＋12 個 S 形勾連雲紋
function layer3() {
  const r = 0.675 * C, sp = [];
  for (let i = 0; i <= 60; i++) { const th = i / 60 * 2.5 * Math.PI, R = 22 * (1 - th / (3.2 * Math.PI)); sp.push([-22 + R * Math.cos(th), R * Math.sin(th)]); }
  const s = sp.slice().reverse().concat(sp.slice(1).map(p => [-p[0], -p[1]]));
  // 區域座標 x＝切線、y＝徑向；放在角度 0（+X 方向）：世界 = (r + y, x)
  const scroll = pl(s.map(([x, y]) => [r + y, x]), 5, 'stroke-linejoin="round" stroke-linecap="round"');
  const boss = `<circle cx="${f(r)}" r="14" fill="currentColor"/><circle cx="${f(r)}" r="25" ${S(3.5)}/>`;
  return rep(12, boss) + rep(12, scroll, 15);
}
// 4 外圓內方：圓內接粗方框＋每邊一個 T 形與一對方折勾（博局鏡式）
function layer4() {
  const h = 0.40 * C, u = v => v * C;
  const side = pl([[0, -h], [0, -u(0.47)]], 9) + pl([[-u(0.10), -u(0.47)], [u(0.10), -u(0.47)]], 9)
    + [1, -1].map(m => pl([[m * u(0.15), -u(0.445)], [m * u(0.235), -u(0.445)], [m * u(0.235), -u(0.505)], [m * u(0.18), -u(0.505)]], 5)).join('');
  return ring(0.585, 5) + `<rect x="${-h}" y="${-h}" width="${2 * h}" height="${2 * h}" ${S(12)}/>` + rep(4, side);
}
// 5 繩紋內環：雙細圈夾斜向繩紋
function layer5() {
  const n = 24, da = TAU / n;
  return ring(0.34, 3) + ring(0.285, 3) + rep(n, polar([[0.297, 0], [0.328, da * 0.55]], 5));
}
// 6 中心元素圖騰（半徑 ≤ 0.24）
const centers = {
  // 火：三道往外竄的實心火舌（尖端帶勾）＋中心圓珠
  fire: () => rep(3, `<path fill-rule="evenodd" fill="currentColor" d="M-8 -18C-52 -30 -58 -78 -18 -92C-10 -100 -6 -110 -4 -122C14 -104 44 -84 40 -52C38 -32 22 -18 -8 -18ZM-4 -38C-22 -46 -20 -66 -2 -80C10 -66 18 -50 -4 -38Z"/>`) + `<circle r="9" ${S(5)}/>`,
  // 冰：六角心＋六支方折分枝的晶柱
  ice: () => `<path d="M${Array.from({ length: 6 }, (_, k) => f(26 * Math.cos(k * TAU / 6)) + ' ' + f(26 * Math.sin(k * TAU / 6))).join('L')}Z" ${S(7)}/>`
    + rep(6, pl([[0, -34], [0, -116]], 9) + pl([[-24, -80], [0, -58], [24, -80]], 7) + pl([[-16, -102], [0, -86], [16, -102]], 7)),
  // 雷：實心閃電＋兩側一對方折回紋勾
  thunder: () => `<path fill="currentColor" d="M20 -118L-50 10L-8 10L-20 118L50 -10L8 -10Z"/>` + rep(2, pl([[-88, -20], [-88, -76], [-48, -76], [-48, -46]], 9)),
  // 風：四臂渦紋＋中心小環
  wind: () => { const pts = []; for (let i = 0; i <= 40; i++) { const t = i / 40, r = 28 + t * 86, a = t * 2.0; pts.push([r * Math.cos(a), r * Math.sin(a)]); }
    return rep(4, pl(pts, 11, 'stroke-linejoin="round" stroke-linecap="round"')) + `<circle r="13" ${S(6)}/>`; },
  // 土：階梯狀方折山岩（實心）＋中空方心＋小菱
  earth: () => { const q = [[28, -112], [28, -84], [56, -84], [56, -56], [84, -56], [84, -28], [112, -28]], all = [];
    for (let k = 0; k < 4; k++) { const c = Math.cos(k * TAU / 4), s = Math.sin(k * TAU / 4); for (const [x, y] of [[-28, -112], ...q]) all.push([x * c - y * s, x * s + y * c]); }
    // 每象限：(-28,-112)→(28,-112)→階梯→(112,-28)，旋轉四次接成閉合外形
    return `<path fill-rule="evenodd" fill="currentColor" d="M${all.map(p => f(p[0]) + ' ' + f(p[1])).join('L')}ZM-34 -34L-34 34L34 34L34 -34Z"/><path d="M0 -16L16 0L0 16L-16 0Z" fill="currentColor"/>`; },
};

const wrap = inner => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024"><g transform="translate(512 512)">${inner}</g></svg>\n`;
const shared = [layer1, layer2, layer3, layer4, layer5].map(fn => fn());
const out = (name, s) => fs.writeFileSync(path.join(__dirname, name), s);
shared.forEach((s, i) => out(`layer${i + 1}.svg`, wrap(s)));
const cen = {}; for (const k in centers) { cen[k] = centers[k](); out(`center_${k}.svg`, wrap(cen[k])); }
const comp = k => wrap(shared.join('') + cen[k]);
out('composite_fire.svg', comp('fire'));

out('layers.json', JSON.stringify([
  { file: 'layer1.svg', name: '外框環（鏡緣鋸齒紋）', role: 'outer', rIn: 0.91, rOut: 0.98, spin: 0.12, note: '最粗的實心鏡緣，內側 60 個鋸齒；縮小後就是一圈粗框。' },
  { file: 'layer2.svg', name: '回紋帶（雷紋）', role: 'outer', rIn: 0.765, rOut: 0.875, spin: -0.25, note: '24 個方折回紋，中粗線、最密的一層。' },
  { file: 'layer3.svg', name: '乳釘雲紋環', role: 'mid', rIn: 0.62, rOut: 0.73, spin: 0.4, note: '12 顆實心乳釘與 12 個 S 形雲紋相間，唯一用曲線與圓點的一層。' },
  { file: 'layer4.svg', name: '外圓內方（博局方框）', role: 'mid', rIn: 0.385, rOut: 0.59, spin: -0.18, note: '細圓內接粗方框，每邊一個 T 形加一對方折勾；四重對稱、留白最多。' },
  { file: 'layer5.svg', name: '繩紋內環', role: 'inner', rIn: 0.28, rOut: 0.345, spin: 0.7, note: '雙細圈夾 24 道斜繩紋，轉最快。' },
  { file: 'center_{fire|ice|thunder|wind|earth}.svg', name: '中心元素圖騰', role: 'center', rIn: 0, rOut: 0.24, spin: -0.3, note: '火＝三道鏤空火舌、冰＝六支晶柱、雷＝實心閃電加回紋勾、風＝四臂渦紋、土＝階梯方岩；五選一。' },
], null, 2) + '\n');

// 預覽頁（只給檢查用）
const els = Object.keys(centers), box = (s, px, label) => `<div style="display:inline-block;text-align:center;margin:4px"><div style="width:${px}px;height:${px}px">${s.replace('<svg ', `<svg width="${px}" height="${px}" `)}</div>${label ? `<small>${label}</small>` : ''}</div>`;
out('preview.html', `<!doctype html><meta charset="utf-8"><body style="margin:0;background:#0b0d11;color:#ff6a1a;font:12px sans-serif;width:1024px">
<div style="display:flex;align-items:center">${box(comp('fire'), 500)}<div>${els.map(k => box(comp(k), 96)).join('')}<br>${els.map(k => box(comp(k), 48)).join('')}<br>${els.map(k => box(wrap(cen[k]), 96)).join('')}</div></div>
<div>${shared.map((s, i) => box(wrap(s), 190, 'L' + (i + 1))).join('')}</div>
<div>${els.map(k => box(wrap(`<g transform="scale(3.6)">${cen[k]}</g>`), 190, k)).join('')}</div></body>`);
console.log('ok');
