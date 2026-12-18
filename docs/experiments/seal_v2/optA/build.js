// 方案 A「幾何星盤」：node build.js → 產生各層 SVG、composite、layers.json、preview.html
// 半徑以半張圖為 1；全部用 currentColor，不用文字／濾鏡／漸層。
const fs = require('fs'), path = require('path');
const C = 512, TAU = Math.PI * 2, f = n => (Math.round(n * 100) / 100).toString();
const X = x => f(C + x * C), Y = y => f(C + y * C), px = r => f(r * C);
const pol = (r, a) => [Math.cos(a) * r, Math.sin(a) * r];           // a＝0 朝上
const P = (r, a) => pol(r, a - Math.PI / 2);
const pt = p => `${X(p[0])},${Y(p[1])}`;
const circ = (r, w) => `<circle cx="512" cy="512" r="${px(r)}" stroke-width="${w}"/>`;
const line = (a, b, w) => `<path d="M${pt(a)}L${pt(b)}" stroke-width="${w}"/>`;
const poly = (ps, w, close = true) => `<path d="M${ps.map(pt).join('L')}${close ? 'Z' : ''}" stroke-width="${w}"/>`;
const fill = ps => `<path d="M${ps.map(pt).join('L')}Z" fill="currentColor" stroke="none"/>`;
const dot = (p, r) => `<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="${px(r)}" fill="currentColor" stroke="none"/>`;
const ring = (p, r, w) => `<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="${px(r)}" stroke-width="${w}"/>`;
const arc = (r, a0, a1, w) => { const A = P(r, a0), B = P(r, a1); return `<path d="M${pt(A)}A${px(r)} ${px(r)} 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${pt(B)}" stroke-width="${w}"/>`; };
const rep = (n, fn) => Array.from({ length: n }, (_, k) => fn(k / n * TAU, k)).join('');
const rot = (a, s) => `<g transform="rotate(${f(a * 360 / TAU)} 512 512)">${s}</g>`;
const ngon = (n, R, a0 = 0) => Array.from({ length: n }, (_, k) => P(R, a0 + k / n * TAU));

const L = [];
// 1 外框環：粗圓＋細圓＋長短刻度（最密、最細碎）
L.push({ name: '外框環', role: 'outer', rIn: 0.9, rOut: 0.98, spin: -0.35, note: '粗圓＋細圓＋48 道長短刻度，像星盤外緣的度數圈',
  svg: circ(0.965, 15) + circ(0.905, 4) + rep(48, (a, k) => line(P(0.905, a), P(k % 4 ? 0.927 : 0.943, a), k % 4 ? 4 : 8)) });
// 2 弧段節點環：8 段粗弧＋空心節點（斷開的、塊狀的）
L.push({ name: '弧段節點環', role: 'outer', rIn: 0.77, rOut: 0.87, spin: 0.5, note: '8 段斷開的粗弧，缺口放空心圓節點，外側再浮一小段細弧',
  svg: rep(8, a => arc(0.815, a + 0.13, a + TAU / 8 - 0.13, 12) + ring(P(0.815, a), 0.03, 6) + arc(0.86, a + TAU / 16 - 0.16, a + TAU / 16 + 0.16, 4)) });
// 3 八芒星盤：兩個正方形交疊（直線、尖角、最大的圖騰）
L.push({ name: '八芒星盤', role: 'mid', rIn: 0.48, rOut: 0.72, spin: -0.8, note: '兩個正方形交疊成八芒，頂點有實心節點，取代原本的符籙方印',
  svg: poly(ngon(4, 0.7), 11) + poly(ngon(4, 0.7, TAU / 8), 11) + rep(8, a => dot(P(0.7, a), 0.022)) });
// 4 指針環：細圓＋菱形指針＋短刻度
L.push({ name: '指針環', role: 'inner', rIn: 0.355, rOut: 0.465, spin: 1.1, note: '細圓上四長四短的實心菱形指針，像羅盤方位針',
  svg: circ(0.41, 5) + rep(4, a => rot(a, fill([[0, -0.465], [0.03, -0.41], [0, -0.355], [-0.03, -0.41]])))
    + rep(4, a => rot(a + TAU / 8, fill([[0, -0.445], [0.018, -0.41], [0, -0.375], [-0.018, -0.41]])))
    + rep(8, a => rot(a + TAU / 16, line([0, -0.41], [0, -0.432], 4))) });
// 5 六角內環：粗六角形＋頂點節點
L.push({ name: '六角內環', role: 'inner', rIn: 0.25, rOut: 0.33, spin: -0.6, note: '粗線正六角形，頂點實心節點，框住中心圖騰',
  svg: poly(ngon(6, 0.305), 10) + rep(6, a => dot(P(0.305, a), 0.021)) });

// 6 中心元素圖騰（半徑 0.22 內）
const bez = d => d.replace(/(-?[\d.]+),(-?[\d.]+)/g, (_, x, y) => `${X(+x)},${Y(+y)}`);
const centers = {
  fire: `<path d="${bez('M0,-0.22C0.05,-0.13 0.07,-0.09 0.075,-0.02C0.1,-0.06 0.13,-0.1 0.15,-0.13C0.19,-0.03 0.19,0.05 0.17,0.1C0.14,0.18 0.07,0.21 0,0.21C-0.07,0.21 -0.14,0.18 -0.17,0.1C-0.19,0.05 -0.19,-0.03 -0.15,-0.13C-0.13,-0.1 -0.1,-0.06 -0.075,-0.02C-0.07,-0.09 -0.05,-0.13 0,-0.22Z')}" stroke-width="11"/>`
    + `<path d="${bez('M0,0C0.02,0.04 0.06,0.07 0.06,0.11C0.06,0.14 0.035,0.16 0,0.16C-0.035,0.16 -0.06,0.14 -0.06,0.11C-0.06,0.07 -0.02,0.04 0,0Z')}" fill="currentColor" stroke="none"/>`,
  ice: rep(6, a => rot(a, line([0, -0.05], [0, -0.215], 10) + [0.11, 0.165].map(y => poly([[-0.042, -y - 0.036], [0, -y], [0.042, -y - 0.036]], 8, false)).join(''))) + fill(ngon(6, 0.05)),
  thunder: fill([[0.02, -0.21], [-0.11, 0.03], [-0.015, 0.03], [-0.06, 0.21], [0.11, -0.045], [0.02, -0.045], [0.09, -0.21]])
    + poly([[-0.17, -0.1], [-0.2, -0.04], [-0.17, -0.03], [-0.19, 0.02]], 6, false) + poly([[0.17, 0.1], [0.2, 0.04], [0.17, 0.03], [0.19, -0.02]], 6, false),
  wind: rep(3, a0 => { const ps = []; for (let s = 0; s <= 28; s++) { const u = s / 28; ps.push(P(0.035 + u * 0.175, a0 + u * 3.3)); } return poly(ps, 12 , false); }) + dot([0, 0], 0.02),
  earth: poly([[-0.18, 0.1], [0, -0.21], [0.18, 0.1]], 11) + poly([[-0.075, -0.08], [-0.033, -0.03], [0, -0.08], [0.033, -0.03], [0.075, -0.08]], 7, false)
    + fill([[0, -0.01], [0.04, 0.035], [0, 0.08], [-0.04, 0.035]]) + line([-0.12, 0.17], [0.12, 0.17], 9),
};
const cName = { fire: '火焰', ice: '冰晶', thunder: '閃電', wind: '風渦', earth: '山岩' };

const wrap = s => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round">${s}</svg>\n`;
const out = (n, s) => fs.writeFileSync(path.join(__dirname, n), s);
const meta = [];
L.forEach((l, i) => { const file = `layer${i + 1}.svg`; out(file, wrap(l.svg)); meta.push({ file, name: l.name, role: l.role, rIn: l.rIn, rOut: l.rOut, spin: l.spin, note: l.note }); });
for (const k in centers) { out(`center_${k}.svg`, wrap(centers[k]));
  meta.push({ file: `center_${k}.svg`, name: `中心圖騰・${cName[k]}`, role: 'center', rIn: 0, rOut: 0.22, spin: 0, note: '第 6 層，五選一；有上下方向，建議不轉（或只輕微擺動）' }); }
const comp = L.map(l => `<g>${l.svg}</g>`).join('') + `<g>${centers.fire}</g>`;
out('composite_fire.svg', wrap(comp));
out('layers.json', JSON.stringify(meta, null, 2) + '\n');

// 預覽頁（給 DGX 截圖用）
const rd = n => fs.readFileSync(path.join(__dirname, n), 'utf8');
const box = (n, w) => `<div style="width:${w}px;height:${w}px;display:inline-block">${rd(n).replace('<svg ', `<svg width="${w}" height="${w}" `)}</div>`;
out('preview.html', `<!doctype html><meta charset="utf-8"><body style="margin:0;background:#0b0d11;color:#ff6a1a;width:1024px;font-size:0;line-height:0">
<div style="display:flex;align-items:center">${box('composite_fire.svg', 520)}<div style="width:504px">${box('composite_fire.svg', 96)}<span style="display:inline-block;width:24px"></span>${box('composite_fire.svg', 48)}<br>${Object.keys(centers).map(k => box(`center_${k}.svg`, 250).replace('viewBox="0 0 1024 1024"', 'viewBox="256 256 512 512"').replace(/250px/g, '100px').replace(/"250"/g, '"100"')).join('')}</div></div>
<div>${L.map((_, i) => box(`layer${i + 1}.svg`, 204)).join('')}</div></body>`);
console.log('ok', meta.length);
