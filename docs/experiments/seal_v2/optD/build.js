// 法陣 v2 方案 D「元素自然圖騰」：node build.js → 產生各層 SVG、composite、layers.json、preview.html
// 全部 viewBox 0 0 1024 1024、透明底、只用 currentColor；沒有文字、濾鏡、漸層。
// 半徑單位：半張圖＝1。角度 0＝正上方、順時針。
const fs = require('fs'), path = require('path');
const OUT = __dirname, TAU = Math.PI * 2, C = 512;
const f = n => (Math.round(n * 100) / 100).toString();
// 區域座標：在角度 a、半徑 r0 的位置，u＝切線方向、v＝往外
const loc = (a, r0, u, v) => { const s = Math.sin(a), c = Math.cos(a); return [C + C * ((r0 + v) * s + u * c), C + C * (-(r0 + v) * c + u * s)]; };
const pol = (r, a) => loc(a, 0, 0, r);
// cmds: [['M',u,v],['L',u,v],['C',u1,v1,u2,v2,u,v],['Z']]
const pathD = (a, r0, cmds, mir = 1) => cmds.map(c => { if (c[0] === 'Z') return 'Z'; let s = c[0]; for (let i = 1; i < c.length; i += 2) { const p = loc(a, r0, c[i] * mir, c[i + 1]); s += f(p[0]) + ' ' + f(p[1]) + ' '; } return s.trim(); }).join('');
const polyD = (a, r0, pts, close = true) => pts.map((p, i) => { const q = loc(a, r0, p[0], p[1]); return (i ? 'L' : 'M') + f(q[0]) + ' ' + f(q[1]); }).join('') + (close ? 'Z' : '');
const fill = d => `<path fill="currentColor" fill-rule="evenodd" d="${d}"/>`;
const stroke = (d, w, join = 'round', cap = 'round') => `<path fill="none" stroke="currentColor" stroke-width="${w}" stroke-linejoin="${join}" stroke-linecap="${cap}" stroke-miterlimit="8" d="${d}"/>`;
const circ = (r, w) => `<circle cx="512" cy="512" r="${f(r * C)}" fill="none" stroke="currentColor" stroke-width="${w}"/>`;
const ring = (n, fn, off = 0) => { let s = ''; for (let k = 0; k < n; k++) s += fn(off + k / n * TAU, k); return s; };
const spiral = (a0, span, r0, r1, n = 28, pw = 1) => Array.from({ length: n + 1 }, (_, i) => { const u = i / n; return [a0 + span * u, r0 + (r1 - r0) * Math.pow(u, pw), u]; });
const ptsD = (pts, close) => pts.map((p, i) => (i ? 'L' : 'M') + f(p[0]) + ' ' + f(p[1])).join('') + (close ? 'Z' : '');
// 兩頭尖、中間胖的弧形月牙（沿螺線）
const crescent = (a0, span, r0, r1, th, n = 30) => { const sp = spiral(a0, span, r0, r1, n); const A = sp.map(([a, r]) => pol(r, a)), B = sp.map(([a, r, u]) => pol(r - th * Math.pow(Math.sin(Math.PI * Math.pow(u, 0.75)), 0.8), a)).reverse(); return ptsD(A.concat(B), true); };
const scaleCmds = (cmds, k, ou, ov) => cmds.map(c => c.map((x, i) => i === 0 ? x : (i % 2 ? ou + (x - ou) * k : ov + (x - ov) * k)));

// ---------------------------------------------------------------- 共用骨架（3 層）
const shared = {
  // 主框環：一粗一細雙圈＋8 個方釘
  'layer1.svg': circ(0.738, 13) + circ(0.696, 4) + ring(8, a => fill(polyD(a, 0.705, [[-0.02, 0], [0.02, 0], [0.02, 0.024], [-0.02, 0.024]]))),
  // 分隔環：一圈菱形珠
  'layer2.svg': ring(24, a => fill(polyD(a, 0.42, [[0, -0.026], [0.02, 0], [0, 0.026], [-0.02, 0]]))),
  // 內框環：細雙圈＋12 個朝內的小三角齒
  'layer3.svg': circ(0.351, 8) + circ(0.3, 3.5) + ring(12, a => fill(polyD(a, 0.31, [[-0.016, 0.032], [0.016, 0.032], [0, 0]]))),
};

// ---------------------------------------------------------------- 元素專屬層
const flame = (w, h) => [['M', -w, 0], ['C', -1.5 * w, 0.35 * h, -0.2 * w, 0.5 * h, 0.5 * w, h], ['C', 0.4 * w, 0.72 * h, 1.7 * w, 0.45 * h, w, 0], ['C', 0.5 * w, -0.14 * h, -0.5 * w, -0.14 * h, -w, 0], ['Z']];
const BOLT = [[0.07, 0.19], [-0.1, 0.078], [-0.016, 0.078], [-0.076, 0], [0.11, 0.114], [0.024, 0.114]];
const el = {
  fire: {
    // 外：大小火舌交錯（實心剪影）
    A: circ(0.79, 7) + ring(9, a => fill(pathD(a, 0.8, flame(0.1, 0.178)))) + ring(9, a => fill(pathD(a, 0.795, flame(0.055, 0.105))), TAU / 18),
    // 內：反向的空心火苗＋火星
    B: ring(9, a => stroke(pathD(a, 0.5, flame(0.068, 0.15), -1), 8)) + ring(9, a => fill(polyD(a, 0.585, [[0, -0.04], [0.02, 0], [0, 0.04], [-0.02, 0]])), TAU / 18),
    center: (() => { const o = [['M', 0, -0.25], ['C', -0.25, -0.25, -0.17, 0.04, 0.03, 0.26], ['C', 0.0, 0.12, 0.2, 0.05, 0.17, -0.1], ['C', 0.15, -0.2, 0.08, -0.25, 0, -0.25], ['Z']];
      return fill(pathD(0, 0, o) + pathD(0, 0, scaleCmds(o, 0.46, 0.005, -0.215))); })(),
  },
  ice: {
    // 外：6 支雪花枝＋冰晶菱
    A: ring(6, a => stroke(polyD(a, 0.78, [[0, 0], [0, 0.195]], false) + polyD(a, 0.78, [[-0.062, 0.115], [0, 0.06], [0.062, 0.115]], false) + polyD(a, 0.78, [[-0.042, 0.168], [0, 0.128], [0.042, 0.168]], false), 12, 'miter', 'butt'))
      + ring(6, a => fill(polyD(a, 0.78, [[0, 0.005], [0.055, 0.08], [0, 0.175], [-0.055, 0.08]])), TAU / 12)
      + ring(12, a => fill(polyD(a, 0.78, [[0, 0.01], [0.028, 0.05], [0, 0.1], [-0.028, 0.05]])), TAU / 24),
    // 內：六角框＋朝內的枝與菱
    B: stroke(ptsD(Array.from({ length: 6 }, (_, k) => pol(0.652, k / 6 * TAU)), true), 11, 'miter')
      + ring(6, a => stroke(polyD(a, 0.48, [[0, 0], [0, 0.125]], false) + polyD(a, 0.48, [[-0.04, 0.035], [0, 0.075], [0.04, 0.035]], false), 8, 'miter', 'butt'))
      + ring(6, a => fill(polyD(a, 0.475, [[0, 0], [0.022, 0.032], [0, 0.064], [-0.022, 0.032]])), TAU / 12),
    center: ring(6, a => stroke(polyD(a, 0, [[0, 0.07], [0, 0.262]], false) + polyD(a, 0, [[-0.055, 0.2], [0, 0.145], [0.055, 0.2]], false) + polyD(a, 0, [[-0.035, 0.252], [0, 0.215], [0.035, 0.252]], false), 11, 'miter', 'butt'))
      + stroke(ptsD(Array.from({ length: 6 }, (_, k) => pol(0.075, k / 6 * TAU)), true), 10, 'miter'),
  },
  thunder: {
    // 外：8 道閃電剪影＋分岔電弧
    A: ring(8, a => fill(polyD(a, 0.785, BOLT))) + ring(8, a => stroke(polyD(a, 0.79, [[-0.035, 0], [0.03, 0.055], [-0.03, 0.075], [0.02, 0.14]], false) + polyD(a, 0.79, [[0.03, 0.055], [0.075, 0.09]], false), 8, 'miter', 'butt'), TAU / 16),
    // 內：連續鋸齒雷紋（慢升急降）
    B: (() => { const n = 16, pts = []; for (let k = 0; k < n; k++) { const a = k / n * TAU, st = TAU / n; pts.push(pol(0.5, a), pol(0.645, a + st * 0.78)); } return stroke(ptsD(pts, true), 10, 'miter'); })(),
    center: fill(polyD(0, 0, [[0.07, 0.258], [-0.14, -0.025], [-0.025, -0.025], [-0.07, -0.258], [0.14, 0.04], [0.025, 0.04]])),
  },
  wind: {
    // 外：8 片順向的渦卷月牙＋底下的流線
    A: ring(8, a => fill(crescent(a, 1.0, 0.8, 0.975, 0.062)) + stroke(ptsD(spiral(a + 0.5, 0.36, 0.79, 0.8, 10).map(([x, r]) => pol(r, x)), false), 4)),
    // 內：6 組雙流線，尾端收捲
    B: ring(6, a => stroke(ptsD(spiral(a, 1.75, 0.49, 0.652, 30).map(([x, r]) => pol(r, x)), false), 8) + stroke(ptsD(spiral(a + 0.75, 0.8, 0.492, 0.535, 16).map(([x, r]) => pol(r, x)), false), 3.5)),
    center: ring(3, a => fill(crescent(a, 4.3, 0.035, 0.262, 0.085, 44))),
  },
  earth: {
    // 外：8 塊帶裂縫的岩塊＋8 座山形
    A: ring(8, a => fill(polyD(a, 0.79, [[-0.11, 0], [-0.12, 0.09], [-0.06, 0.14], [0.07, 0.13], [0.12, 0.07], [0.1, 0]]) + polyD(a, 0.79, [[-0.022, 0.118], [0.01, 0.066], [-0.022, 0.022], [-0.004, 0.022], [0.032, 0.066], [-0.002, 0.118]])))
      + ring(8, a => fill(polyD(a, 0.79, [[-0.055, 0], [0, 0.183], [0.055, 0]])), TAU / 16),
    // 內：斷層階梯紋（弧—落差—弧）
    B: ring(8, a => { const arc = (r, a0, a1) => Array.from({ length: 9 }, (_, i) => pol(r, a + (a0 + (a1 - a0) * i / 8) * Math.PI / 180));
      return stroke(ptsD([...arc(0.643, 0, 17), ...arc(0.57, 17, 31), ...arc(0.497, 31, 41)], false), 13, 'miter', 'butt'); }),
    center: fill(polyD(0, 0, [[-0.235, -0.12], [-0.075, 0.2], [0, 0.07], [0.075, 0.225], [0.235, -0.12]]) + polyD(0, 0, [[-0.012, 0.03], [-0.047, -0.02], [-0.007, -0.045], [-0.032, -0.1], [-0.012, -0.1], [0.022, -0.04], [-0.018, -0.015], [0.01, 0.03]]))
      + fill(polyD(0, 0, [[-0.19, -0.155], [0.19, -0.155], [0.19, -0.188], [-0.19, -0.188]])) + fill(polyD(0, 0, [[-0.11, -0.215], [0.11, -0.215], [0.11, -0.243], [-0.11, -0.243]])),
  },
};
const ELS = ['fire', 'ice', 'thunder', 'wind', 'earth'];

const LAYERS = [
  { file: 'totemA_{el}.svg', name: '外側元素圖騰環', role: 'outer', perElement: true, rIn: 0.78, rOut: 0.98, spin: -0.35, note: '輪廓就是元素：火舌／雪花枝／閃電／渦卷／岩塊山形，實心剪影為主' },
  { file: 'layer1.svg', name: '主框環', role: 'outer', perElement: false, rIn: 0.69, rOut: 0.75, spin: 0.25, note: '一粗一細雙圈＋8 方釘，全元素共用的骨架' },
  { file: 'totemB_{el}.svg', name: '內側元素圖騰環', role: 'mid', perElement: true, rIn: 0.47, rOut: 0.66, spin: 0.6, note: '線條為主：空心火苗／六角框／鋸齒雷紋／雙流線／斷層階梯' },
  { file: 'layer2.svg', name: '分隔環', role: 'mid', perElement: false, rIn: 0.40, rOut: 0.44, spin: -0.9, note: '24 顆菱形珠，沒有連續線，轉得最快' },
  { file: 'layer3.svg', name: '內框環', role: 'inner', perElement: false, rIn: 0.29, rOut: 0.36, spin: 0.5, note: '細雙圈＋12 個朝內小三角齒' },
  { file: 'center_{el}.svg', name: '中心元素圖騰', role: 'center', perElement: true, rIn: 0, rOut: 0.27, spin: 0, note: '火焰／六角雪花／閃電／三臂風渦／雙峰山，取代原本的篆字；建議不轉（風、冰可慢轉）' },
];

const svg = body => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">${body}</svg>\n`;
const files = { ...shared };
for (const e of ELS) { files[`totemA_${e}.svg`] = el[e].A; files[`totemB_${e}.svg`] = el[e].B; files[`center_${e}.svg`] = el[e].center; }
for (const e of ELS) files[`composite_${e}.svg`] = LAYERS.map(L => `<g>${files[L.file.replace('{el}', e)]}</g>`).join('');
for (const k in files) fs.writeFileSync(path.join(OUT, k), svg(files[k]));
fs.writeFileSync(path.join(OUT, 'layers.json'), JSON.stringify(LAYERS, null, 2) + '\n');

// 預覽頁（只給截圖檢查用）
const COL = { fire: '#ff6a1a', ice: '#8fd8ff', thunder: '#9b7bff', wind: '#9ef0d8', earth: '#e6b04a' };
const box = (name, sz, col) => `<div style="width:${sz}px;height:${sz}px;color:${col};display:inline-block">${svg(files[name])}</div>`;
const row = s => `<div style="display:flex;justify-content:space-around;align-items:center;margin:6px 0">${s}</div>`;
fs.writeFileSync(path.join(OUT, 'preview.html'), `<!doctype html><meta charset="utf-8"><body style="margin:0;background:#0b0d11;width:1024px">`
  + row(ELS.map(e => box(`composite_${e}.svg`, 200, COL[e])).join(''))
  + row(LAYERS.map(L => box(L.file.replace('{el}', 'fire'), 164, COL.fire)).join(''))
  + row(ELS.map(e => box(`totemA_${e}.svg`, 96, COL[e]) + box(`totemB_${e}.svg`, 96, COL[e])).join(''))
  + row(ELS.map(e => box(`composite_${e}.svg`, 96, '#ffffff') + box(`composite_${e}.svg`, 48, '#ffffff') + box(`center_${e}.svg`, 40, '#ffffff')).join(''))
  + `</body>`);
console.log('wrote', Object.keys(files).length, 'svg');
