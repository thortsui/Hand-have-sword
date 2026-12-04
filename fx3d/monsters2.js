// 8 種新怪物的 3D 模型（寫實黑暗奇幻風；全部用程式組幾何＋程式產生貼圖）three.js r170
// 匯出：
//   TYPES = ['icehog','crow','knight','fairy','lizard','mole','mirror','mimic']
//   createMonster(type, opts) → { obj, height, radius, tris, update(dt, state), setFlash(0~1), setTint(el|-1), dispose() }
//     opts = { mobile: 手機（面數、貼圖減半）, seed: 亂數種子（刺、羽毛等細節的小變化） }
//     obj：原點＝腳底中心貼地、y 朝上、+z 是牠面向的前方，尺寸是真實公尺。
//       烏鴉、精靈本身就飛在空中（模型裡面已經抬高：烏鴉身體約 1.5 m、精靈腳底 1.2 m），主程式照樣把 obj 放在地上就好。
//     height：頭頂高度（放血條）；radius：碰撞半徑。
//     state = { moving, speed（公尺/秒）, attack 0~1（攻擊動作進度）, special 0~1（各自的特殊動作）, hurt 0~1 }
//     setTint(el)：鏡面魔像變成那個元素色（0 火 1 冰 2 雷 3 風 4 土，-1 恢復）；其他怪物忽略。
//   disposeShared()：把所有怪物共用的幾何與貼圖釋放（整個遊戲不再用這些怪物時才呼叫）。
// 效能：幾何、貼圖依參數快取，同種怪物共用；材質每隻各一份（閃白、染色才不會互相影響）。
//   每格的 update 不 new 任何物件。dispose() 只釋放這隻的材質，不動共用的幾何／貼圖。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

export const TYPES = ['icehog', 'crow', 'knight', 'fairy', 'lizard', 'mole', 'mirror', 'mimic'];
const FIVE = [0xff7a26, 0x7cc8ff, 0x9a6cff, 0x3ef0b4, 0xe8a24e];
const PI = Math.PI, TAU = PI * 2;
const clamp = (x, a, b) => Math.min(b, Math.max(a, x)), lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const ease = t => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };

// ---------------- 亂數與雜訊 ----------------
function rng(seed) { let s = (seed >>> 0) || 1; return () => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967296; }; }
function h3(x, y, z, s) {
  let h = Math.imul(x | 0, 374761393) ^ Math.imul(y | 0, 668265263) ^ Math.imul(z | 0, 1440662683) ^ Math.imul((s | 0) + 7, 2246822519);
  h = Math.imul(h ^ (h >>> 13), 1274126177); h ^= h >>> 16; return (h >>> 0) / 4294967296;
}
// 2D 值雜訊；p>0 時以 p 為週期（貼圖左右上下無縫）
function vn2(x, y, s, p) {
  const xi = Math.floor(x), yi = Math.floor(y), xf = x - xi, yf = y - yi, u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf);
  const w = a => p ? ((a % p) + p) % p : a, x0 = w(xi), x1 = w(xi + 1), y0 = w(yi), y1 = w(yi + 1);
  const a = h3(x0, y0, 0, s), b = h3(x1, y0, 0, s), c = h3(x0, y1, 0, s), d = h3(x1, y1, 0, s);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
}
function fbm(u, v, f, oct, s) { let a = 0, amp = 0.5, tot = 0; for (let o = 0; o < oct; o++) { a += amp * vn2(u * f, v * f, s + o * 31, f); tot += amp; amp *= 0.5; f *= 2; } return a / tot; }
function vn3(x, y, z, s) {
  const xi = Math.floor(x), yi = Math.floor(y), zi = Math.floor(z), xf = x - xi, yf = y - yi, zf = z - zi;
  const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf), w = zf * zf * (3 - 2 * zf); let r = 0;
  for (let k = 0; k < 2; k++) for (let j = 0; j < 2; j++) for (let i = 0; i < 2; i++) r += h3(xi + i, yi + j, zi + k, s) * (i ? u : 1 - u) * (j ? v : 1 - v) * (k ? w : 1 - w);
  return r;
}
// 無縫的 voronoi：回傳 [邊距（d2-d1）, 格子亂數, d1]
function vor(u, v, n, s) {
  const x = u * n, y = v * n, xi = Math.floor(x), yi = Math.floor(y); let d1 = 9, d2 = 9, id = 0;
  for (let j = -1; j <= 1; j++) for (let i = -1; i <= 1; i++) {
    const cx = xi + i, cy = yi + j, wx = ((cx % n) + n) % n, wy = ((cy % n) + n) % n;
    const px = cx + 0.12 + 0.76 * h3(wx, wy, 1, s), py = cy + 0.12 + 0.76 * h3(wx, wy, 2, s), d = Math.hypot(px - x, py - y);
    if (d < d1) { d2 = d1; d1 = d; id = h3(wx, wy, 3, s); } else if (d < d2) d2 = d;
  }
  return [d2 - d1, id, d1];
}

// ---------------- 程式產生貼圖（快取；電腦 512²、手機 256²） ----------------
const TEX = new Map();
function pix(g, S, fn) {
  const id = g.createImageData(S, S), d = id.data, o = [0, 0, 0, 255];
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { o[3] = 255; fn(x / S, 1 - y / S, o); const k = (y * S + x) * 4; d[k] = o[0]; d[k + 1] = o[1]; d[k + 2] = o[2]; d[k + 3] = o[3]; }
  g.putImageData(id, 0, 0);
}
const rgba = (r, g, b, a) => `rgba(${r | 0},${g | 0},${b | 0},${a})`;
function strokes(gs, R, S, n, len, ang, angJ, w, cols) {   // 一堆短線（毛、刮痕）：gs = [[ctx, 顏色組], ...]
  // V0.1.25 修正：以前每條線各 stroke 一次（毛皮 512² 要 1.7 萬次），iPhone Safari（WebKit）會卡死 → 同一張圖、同顏色、同粗細（分 3 級）的線先收進同一條路徑，最後一次畫完；亂數呼叫順序不變
  const bins = gs.map(() => new Map());
  for (let i = 0; i < n; i++) {
    const x = R() * S, y = R() * S, L = S * (len[0] + R() * (len[1] - len[0])), a = ang + (R() - 0.5) * angJ, ci = (R() * cols) | 0, bend = (R() - 0.5) * 0.5;
    for (let gi = 0; gi < gs.length; gi++) {
      const cs = gs[gi][1], wk = Math.min(2, ((R() * 0.8) / 0.8 * 3) | 0), key = (ci % cs.length) + ':' + wk; let P = bins[gi].get(key);
      if (!P) bins[gi].set(key, P = { col: cs[ci % cs.length], lw: w * (0.6 + (wk + 0.5) / 3 * 0.8), pts: [] });
      P.pts.push(x, y, x + Math.cos(a + bend) * L * 0.5, y + Math.sin(a + bend) * L * 0.5, x + Math.cos(a) * L, y + Math.sin(a) * L);
    }
  }
  gs.forEach(([g], gi) => { for (const P of bins[gi].values()) { g.strokeStyle = P.col; g.lineWidth = P.lw; g.beginPath(); const q = P.pts; for (let k = 0; k < q.length; k += 6) { g.moveTo(q[k], q[k + 1]); g.quadraticCurveTo(q[k + 2], q[k + 3], q[k + 4], q[k + 5]); } g.stroke(); } });
}
function spots(g, R, S, n, r0, r1, col, a0, a1) {
  for (let i = 0; i < n; i++) {
    const x = R() * S, y = R() * S, r = S * (r0 + R() * (r1 - r0)), gr = g.createRadialGradient(x, y, 0, x, y, r);
    gr.addColorStop(0, rgba(col[0], col[1], col[2], a0 + R() * (a1 - a0))); gr.addColorStop(1, rgba(col[0], col[1], col[2], 0)); g.fillStyle = gr; g.fillRect(x - r, y - r, 2 * r, 2 * r);
  }
}
function cracks(gs, R, S, n, seg, w) {
  for (let i = 0; i < n; i++) {
    let x = R() * S, y = R() * S, a = R() * TAU; const pts = [[x, y]];
    for (let k = 0; k < seg; k++) { a += (R() - 0.5) * 1.2; const L = S * (0.01 + R() * 0.03); x += Math.cos(a) * L; y += Math.sin(a) * L; pts.push([x, y]); }
    for (const [g, c] of gs) { g.strokeStyle = c; g.lineWidth = w; g.beginPath(); pts.forEach((p, k) => k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.stroke(); }
  }
}
const DRAW = {
  // 冰晶刺蝟的毛：灰白，帶深色斑和霜點
  fur(g, b, S, R, pal) {
    if (!pal) return DRAW.scales(g, b, S, R);   // V0.1.25（使用者：刺蝟的毛不要一條一條，改成像鱗片一樣貼上去）
    const [c0, c1] = pal || [[205, 210, 216], [120, 126, 134]];
    pix(g, S, (u, v, o) => { const n = fbm(u, v, 5, 4, 3), m = sstep(0.35, 0.75, fbm(u, v, 2, 3, 9)); for (let k = 0; k < 3; k++) o[k] = lerp(c0[k], c1[k], m * 0.8) * (0.75 + 0.45 * n); });
    pix(b, S, (u, v, o) => { const n = fbm(u, v, 8, 3, 5) * 120 + 70; o[0] = o[1] = o[2] = n; });
    const L = pal ? [rgba(c0[0] * 1.3, c0[1] * 1.3, c0[2] * 1.4, 0.35), rgba(c1[0] * 0.5, c1[1] * 0.5, c1[2] * 0.5, 0.5)] : ['rgba(250,252,255,0.4)', 'rgba(60,64,72,0.45)', 'rgba(235,240,245,0.3)'];
    strokes([[g, L], [b, ['rgba(255,255,255,0.35)', 'rgba(0,0,0,0.35)', 'rgba(255,255,255,0.3)']]], R, S, S * S / 30, [0.012, 0.035], PI / 2, 0.7, S / 700, 3);
    if (!pal) spots(g, R, S, S / 2, 0.002, 0.006, [255, 255, 255], 0.5, 0.9);
  },
  // 冰晶刺蝟的身體：一片片重疊的霜白鱗片（上一排被下一排蓋住一半，像穿山甲／鳥羽），每片中間亮、邊緣深、尖端帶霜；左右無縫
  scales(g, b, S, R) {
    pix(g, S, (u, v, o) => { const n = fbm(u, v, 4, 3, 3); o[0] = 92 + 30 * n; o[1] = 98 + 30 * n; o[2] = 108 + 32 * n; });   // 鱗片縫裡的深色底
    b.fillStyle = '#000'; b.fillRect(0, 0, S, S);
    const NX = 8, w = S / NX, h = w * 1.25, NY = Math.ceil(S / (h * 0.5)) + 2;
    for (let j = NY - 1; j >= -1; j--) {   // 從下往上畫：上一排蓋住下一排的根部 → 每片的尖端露在外面（屋瓦、鱗片的疊法）
      const y = j * h * 0.5, off = (j & 1) * w * 0.5;
      for (let i = -1; i <= NX; i++) {
        const x = i * w + off + (R() - 0.5) * w * 0.12, ww = w * (0.98 + R() * 0.12), hh = h * (0.95 + R() * 0.15), tone = R(), frost = R();
        for (const dx of [0, -S, S]) {   // 超出左右邊的也畫到另一邊 → 貼圖左右接得起來
          const cx = x + dx; if (cx < -w || cx > S + w) continue;
          const path = c => { c.beginPath(); c.moveTo(cx - ww / 2, y); c.bezierCurveTo(cx - ww * 0.55, y + hh * 0.55, cx - ww * 0.12, y + hh * 0.85, cx, y + hh); c.bezierCurveTo(cx + ww * 0.12, y + hh * 0.85, cx + ww * 0.55, y + hh * 0.55, cx + ww / 2, y); c.closePath(); };
          const gr = g.createLinearGradient(cx, y, cx, y + hh), base = 150 + tone * 50;
          gr.addColorStop(0, rgba(base * 0.42, base * 0.47, base * 0.56, 1)); gr.addColorStop(0.5, rgba(base * 0.86, base * 0.93, base * 1.04, 1)); gr.addColorStop(0.85, rgba(205 + 30 * frost, 226 + 20 * frost, 248, 1)); gr.addColorStop(1, rgba(240, 248, 255, 1));
          path(g); g.fillStyle = gr; g.fill(); g.strokeStyle = 'rgba(22,28,40,0.7)'; g.lineWidth = S / 300; g.stroke();
          g.strokeStyle = 'rgba(255,255,255,0.35)'; g.lineWidth = S / 600; g.beginPath(); g.moveTo(cx, y + hh * 0.2); g.lineTo(cx, y + hh * 0.85); g.stroke();   // 中間的脊
          const gb = b.createRadialGradient(cx, y + hh * 0.55, 0, cx, y + hh * 0.5, ww * 0.6); gb.addColorStop(0, '#fff'); gb.addColorStop(0.7, '#9a9a9a'); gb.addColorStop(1, '#202020');
          path(b); b.fillStyle = gb; b.fill();   // 凹凸：每片中間鼓起、邊緣低
        }
      }
    }
    spots(g, R, S, 60, 0.003, 0.008, [255, 255, 255], 0.4, 0.8);   // 霜點
  },
  // 冰晶：淡藍，內部白色裂紋
  ice(g, b, S, R) {
    pix(g, S, (u, v, o) => { const n = fbm(u, v, 3, 4, 11), m = fbm(u, v, 9, 2, 12); o[0] = 120 + 90 * n + 20 * m; o[1] = 190 + 50 * n; o[2] = 230 + 25 * n; });
    pix(b, S, (u, v, o) => { o[0] = o[1] = o[2] = 128 + 60 * (fbm(u, v, 6, 3, 13) - 0.5); });
    cracks([[g, 'rgba(245,252,255,0.75)'], [b, 'rgba(255,255,255,0.9)']], R, S, 26, 9, S / 200);
    cracks([[g, 'rgba(40,110,170,0.5)']], R, S, 14, 6, S / 260);
  },
  // 鋼鐵（暗）：鐵灰底＋刮痕＋小鏽點
  steel(g, b, S, R) {
    pix(g, S, (u, v, o) => { const n = fbm(u, v, 6, 4, 21), m = fbm(u, v, 2, 3, 22); const c = 66 + 40 * n - 18 * m; o[0] = c; o[1] = c; o[2] = c + 5; });
    pix(b, S, (u, v, o) => { o[0] = o[1] = o[2] = 140 + 40 * (fbm(u, v, 5, 3, 23) - 0.5); });
    strokes([[g, ['rgba(170,172,182,0.35)', 'rgba(20,20,24,0.4)']], [b, ['rgba(40,40,40,0.8)', 'rgba(70,70,70,0.6)']]], R, S, S * 1.1, [0.02, 0.14], 0, TAU, S / 500, 2);
    spots(g, R, S, 26, 0.004, 0.02, [92, 48, 30], 0.35, 0.7);
    spots(b, R, S, 26, 0.004, 0.02, [90, 90, 90], 0.3, 0.6);
  },
  // 鎖子甲
  chain(g, b, S) {
    g.fillStyle = '#121214'; g.fillRect(0, 0, S, S); b.fillStyle = '#000'; b.fillRect(0, 0, S, S);
    const n = 24, d = S / n;
    for (let j = -1; j <= n; j++) for (let i = -1; i <= n; i++) {
      const x = (i + (j & 1) * 0.5) * d, y = j * d * 0.8;
      g.strokeStyle = (i + j) % 3 ? '#7c7e86' : '#5e6066'; g.lineWidth = d * 0.22; g.beginPath(); g.ellipse(x, y, d * 0.38, d * 0.3, 0, 0, TAU); g.stroke();
      b.strokeStyle = '#fff'; b.lineWidth = d * 0.22; b.beginPath(); b.ellipse(x, y, d * 0.38, d * 0.3, 0, 0, TAU); b.stroke();
    }
  },
  // 深色皮革
  leather(g, b, S, R) {
    pix(g, S, (u, v, o) => { const n = fbm(u, v, 7, 4, 31); o[0] = 40 + 30 * n; o[1] = 30 + 22 * n; o[2] = 28 + 18 * n; });
    pix(b, S, (u, v, o) => { o[0] = o[1] = o[2] = 100 + 90 * fbm(u, v, 9, 3, 32); });
    strokes([[g, ['rgba(10,8,8,0.5)', 'rgba(90,70,60,0.3)']], [b, ['rgba(0,0,0,0.7)']]], R, S, S / 2, [0.02, 0.08], 0, TAU, S / 400, 2);
  },
  // 骨頭：象牙白＋裂紋＋鏽污
  bone(g, b, S, R) {
    pix(g, S, (u, v, o) => { const n = fbm(u, v, 5, 4, 41), m = sstep(0.55, 0.8, fbm(u, v, 3, 3, 42)); o[0] = lerp(222, 120, m) * (0.85 + 0.2 * n); o[1] = lerp(214, 88, m) * (0.85 + 0.2 * n); o[2] = lerp(196, 60, m) * (0.85 + 0.2 * n); });
    pix(b, S, (u, v, o) => { o[0] = o[1] = o[2] = 130 + 70 * (fbm(u, v, 7, 3, 43) - 0.5); });
    cracks([[g, 'rgba(70,52,40,0.6)'], [b, 'rgba(0,0,0,0.8)']], R, S, 18, 6, S / 300);
    spots(g, R, S, 30, 0.004, 0.015, [100, 62, 36], 0.4, 0.8);
  },
  // 單根羽毛（透明背景，底部＝羽根，頂部＝羽尖，邊緣有缺口）
  feather(g, b, S, R) {
    g.clearRect(0, 0, S, S); const cx = S / 2;
    for (let y = S * 0.02; y < S * 0.99; y += 1) {
      const t = 1 - y / S, hw = S * 0.46 * Math.pow(Math.sin(PI * Math.min(1, t * 0.98 + 0.02)), 0.55) * (t < 0.12 ? t / 0.12 * 0.6 + 0.4 : 1) * (1 - 0.25 * t);
      const nL = vn2(y * 0.08, 1, 51, 0), nR = vn2(y * 0.08, 5, 52, 0);
      const l = hw * (0.78 + 0.22 * nL) * (nL > 0.86 ? 0.55 : 1), r = hw * (0.7 + 0.3 * nR) * (nR > 0.88 ? 0.5 : 1);
      const sh = 18 + 22 * vn2(y * 0.02, 3, 53, 0);
      g.fillStyle = rgba(sh, sh + 3, sh + 9, 1); g.fillRect(cx - l, y, l + r, 1);
    }
    g.globalCompositeOperation = 'source-atop';   // 羽枝線只畫在羽片上
    strokes([[g, ['rgba(70,78,96,0.5)', 'rgba(5,6,8,0.6)']]], R, S, 260, [0.05, 0.18], -PI / 2 - 0.6, 0.15, 1, 2);
    strokes([[g, ['rgba(70,78,96,0.5)', 'rgba(5,6,8,0.6)']]], R, S, 260, [0.05, 0.18], -PI / 2 + 0.6, 0.15, 1, 2);
    g.globalCompositeOperation = 'source-over';
    g.strokeStyle = '#5a5a5e'; g.lineWidth = S / 90; g.beginPath(); g.moveTo(cx, S); g.lineTo(cx, S * 0.05); g.stroke();
    g.globalCompositeOperation = 'destination-out';   // 破洞
    for (let i = 0; i < 3; i++) { g.beginPath(); g.ellipse(cx + (R() - 0.5) * S * 0.4, S * (0.25 + R() * 0.5), S * 0.04, S * 0.02, R(), 0, TAU); g.fill(); }
    g.globalCompositeOperation = 'source-over';
    b.fillStyle = '#808080'; b.fillRect(0, 0, S, S);
  },
  // 紅色鱗片（蜥蜴）；pal＝[底色, 縫色]
  scale(g, b, S, R, pal) {
    const [c0, c1, n] = pal || [[150, 26, 18], [45, 8, 6], 14];
    pix(g, S, (u, v, o) => { const [e, id] = vor(u, v, n, 61), k = sstep(0.02, 0.22, e), f = fbm(u, v, 6, 3, 62); for (let i = 0; i < 3; i++) o[i] = lerp(c1[i], c0[i] * (0.8 + 0.35 * id), k) * (0.8 + 0.35 * f); });
    pix(b, S, (u, v, o) => { const [e] = vor(u, v, n, 61); o[0] = o[1] = o[2] = 40 + 200 * sstep(0, 0.35, e); });
  },
  // 熔岩裂縫的自發光貼圖（黑底橘線）
  lava(g, b, S) {
    pix(g, S, (u, v, o) => { const [e] = vor(u, v, 9, 71), m = sstep(0.45, 0.7, fbm(u, v, 3, 3, 72)), k = (1 - sstep(0.0, 0.07, e)) * m; o[0] = 255 * k; o[1] = 110 * k * k; o[2] = 20 * k * k * k; });
    b.fillStyle = '#000'; b.fillRect(0, 0, S, S);
  },
  // 黑色甲片（蜥蜴背、刺）
  plate(g, b, S, R) {
    pix(g, S, (u, v, o) => { const n = fbm(u, v, 5, 4, 81); o[0] = 30 + 26 * n; o[1] = 26 + 20 * n; o[2] = 26 + 18 * n; });
    pix(b, S, (u, v, o) => { o[0] = o[1] = o[2] = 120 + 100 * (fbm(u, v, 8, 3, 82) - 0.5); });
    cracks([[g, 'rgba(0,0,0,0.6)'], [b, 'rgba(0,0,0,0.9)']], R, S, 20, 6, S / 250);
  },
  // 殭屍鼴鼠：紫灰皮膚、污斑、縫線、皺紋
  mole(g, b, S, R) {
    pix(g, S, (u, v, o) => { const n = fbm(u, v, 5, 4, 91), m = sstep(0.55, 0.78, fbm(u, v, 4, 4, 92)); o[0] = lerp(112, 56, m) * (0.8 + 0.3 * n); o[1] = lerp(100, 46, m) * (0.8 + 0.3 * n); o[2] = lerp(126, 48, m) * (0.8 + 0.3 * n); });
    pix(b, S, (u, v, o) => { o[0] = o[1] = o[2] = 128 + 60 * (fbm(u, v, 10, 3, 93) - 0.5); });
    strokes([[g, ['rgba(40,32,44,0.35)']], [b, ['rgba(0,0,0,0.6)']]], R, S, S / 2, [0.03, 0.1], 0.2, 0.6, S / 420, 1);   // 皺紋
    for (let i = 0; i < 7; i++) {   // 縫線
      let x = R() * S, y = R() * S, a = R() * TAU; const L = S * (0.15 + R() * 0.2), st = S / 40;
      g.strokeStyle = 'rgba(38,22,30,0.9)'; g.lineWidth = S / 220; g.beginPath(); g.moveTo(x, y);
      const pts = []; for (let t = 0; t <= L; t += st) { a += (R() - 0.5) * 0.15; x += Math.cos(a) * st; y += Math.sin(a) * st; g.lineTo(x, y); pts.push([x, y, a]); } g.stroke();
      g.strokeStyle = 'rgba(205,190,160,0.95)'; g.lineWidth = S / 300;
      for (const [px, py, pa] of pts) { const c = Math.cos(pa + PI / 2) * S / 90, s2 = Math.sin(pa + PI / 2) * S / 90; g.beginPath(); g.moveTo(px - c, py - s2); g.lineTo(px + c, py + s2); g.stroke(); }
      b.strokeStyle = 'rgba(0,0,0,0.9)'; b.lineWidth = S / 160; b.beginPath(); pts.forEach((p, k) => k ? b.lineTo(p[0], p[1]) : b.moveTo(p[0], p[1])); b.stroke();
    }
    for (let i = 0; i < 4; i++) {   // 傷口（深紅＋白骨縫）
      const x = R() * S, y = R() * S, r = S * (0.008 + R() * 0.014), a = R() * PI;
      g.fillStyle = 'rgba(80,22,32,0.9)'; g.beginPath(); g.ellipse(x, y, r * 2, r, a, 0, TAU); g.fill();
      g.fillStyle = 'rgba(225,215,190,0.95)'; g.beginPath(); g.ellipse(x, y, r * 1.2, r * 0.3, a, 0, TAU); g.fill();
      b.fillStyle = 'rgba(0,0,0,0.8)'; b.beginPath(); b.ellipse(x, y, r * 2, r, a, 0, TAU); b.fill();
    }
    spots(g, R, S, 40, 0.005, 0.02, [40, 26, 24], 0.4, 0.8);
  },
  // 鏡面（魔像）：近白底＋鏽斑；第二張是粗糙度（鏽＝粗）
  chrome(g, b, S, R) {
    const rust = (u, v) => sstep(0.74, 0.8, fbm(u, v, 9, 4, 101)) * 0.85 + sstep(0.88, 0.92, fbm(u, v, 24, 2, 102)) * 0.5;
    pix(g, S, (u, v, o) => { const m = clamp(rust(u, v), 0, 1), n = fbm(u, v, 20, 2, 103); o[0] = lerp(236, 116 + 40 * n, m); o[1] = lerp(238, 64 + 25 * n, m); o[2] = lerp(242, 36 + 15 * n, m); });
    pix(b, S, (u, v, o) => { const m = clamp(rust(u, v), 0, 1); o[0] = o[1] = o[2] = lerp(6 + 12 * fbm(u, v, 6, 2, 104), 235, m); });
    strokes([[g, ['rgba(120,124,132,0.4)']], [b, ['rgba(150,150,150,0.8)']]], R, S, S / 3, [0.03, 0.15], 0, TAU, S / 600, 1);
  },
  // 古銅（魔像的框）
  bronze(g, b, S, R) {
    pix(g, S, (u, v, o) => { const n = fbm(u, v, 6, 4, 111), m = sstep(0.55, 0.75, fbm(u, v, 3, 3, 112)); o[0] = lerp(150, 70, m) * (0.8 + 0.3 * n); o[1] = lerp(112, 50, m) * (0.8 + 0.3 * n); o[2] = lerp(72, 36, m) * (0.8 + 0.3 * n); });
    pix(b, S, (u, v, o) => { o[0] = o[1] = o[2] = lerp(90, 220, sstep(0.55, 0.75, fbm(u, v, 3, 3, 112))); });
    spots(g, R, S, 20, 0.005, 0.02, [40, 30, 20], 0.4, 0.8);
  },
  // 金（精靈飾邊、寶箱包角）
  gold(g, b, S, R) {
    pix(g, S, (u, v, o) => { const n = fbm(u, v, 6, 4, 121), m = sstep(0.6, 0.8, fbm(u, v, 3, 3, 122)); o[0] = lerp(232, 110, m) * (0.82 + 0.25 * n); o[1] = lerp(184, 80, m) * (0.82 + 0.25 * n); o[2] = lerp(92, 40, m) * (0.82 + 0.25 * n); });
    pix(b, S, (u, v, o) => { o[0] = o[1] = o[2] = lerp(70, 200, sstep(0.6, 0.8, fbm(u, v, 3, 3, 122))); });
    strokes([[g, ['rgba(255,240,190,0.35)', 'rgba(60,40,10,0.35)']]], R, S, S / 3, [0.02, 0.1], 0, TAU, S / 600, 2);
  },
  // 紫色木板（寶箱）：橫向木板＋木紋＋刮痕
  wood(g, b, S, R) {
    const rows = 4;
    pix(g, S, (u, v, o) => {
      const r = Math.floor(v * rows), fv = v * rows - r, id = h3(r, 0, 0, 131), gr = fbm(u * 0.25 + id, v * 4, 8, 3, 132), grain = 0.5 + 0.5 * Math.sin((v * 60 + gr * 9 + id * 20) * 1.0);
      const gap = 1 - sstep(0.0, 0.05, fv) * (1 - sstep(0.95, 1, fv)), c = (0.7 + 0.25 * id) * (0.78 + 0.28 * grain) * (1 - 0.75 * gap);
      o[0] = 92 * c; o[1] = 56 * c; o[2] = 108 * c;
    });
    pix(b, S, (u, v, o) => { const r = Math.floor(v * rows), fv = v * rows - r, gap = 1 - sstep(0.0, 0.05, fv) * (1 - sstep(0.95, 1, fv)); o[0] = o[1] = o[2] = 170 - 150 * gap + 40 * (fbm(u * 0.25, v * 4, 8, 3, 132) - 0.5); });
    strokes([[g, ['rgba(160,130,170,0.35)', 'rgba(20,10,24,0.5)']], [b, ['rgba(0,0,0,0.7)']]], R, S, 90, [0.02, 0.1], 0, TAU, S / 400, 2);
  },
  // 口腔肉（寶箱、蜥蜴嘴）
  flesh(g, b, S, R) {
    pix(g, S, (u, v, o) => { const n = fbm(u, v, 5, 4, 141), f = 0.5 + 0.5 * Math.sin(v * 40 + fbm(u, v, 3, 2, 142) * 12); o[0] = (120 + 50 * n) * (0.75 + 0.3 * f); o[1] = (34 + 20 * n) * (0.75 + 0.3 * f); o[2] = (70 + 28 * n) * (0.75 + 0.3 * f); });
    pix(b, S, (u, v, o) => { o[0] = o[1] = o[2] = 128 + 100 * (Math.sin(v * 40 + fbm(u, v, 3, 2, 142) * 12) * 0.5); });
  },
  // 精靈長袍：米白布＋下襬金邊花紋＋破爛下緣（透明）
  cloth(g, b, S, R) {
    pix(g, S, (u, v, o) => {
      const f = 0.5 + 0.5 * Math.sin(u * TAU * 9 + fbm(u, v, 3, 3, 151) * 6), n = fbm(u, v, 6, 3, 152), dirt = sstep(0.25, 0, v) * sstep(0.4, 0.7, fbm(u, v, 5, 3, 153));
      let c = [226, 222, 214].map(x => x * (0.78 + 0.22 * f) * (0.9 + 0.12 * n) * (1 - 0.35 * dirt));
      const band = v > 0.05 && v < 0.15, band2 = v > 0.17 && v < 0.19;
      if (band || band2) { const zig = Math.abs(((u * 48) % 2) - 1), orn = band ? 1 - 0.55 * sstep(0.85, 0.95, zig) * (Math.abs(v - 0.1) < 0.03 ? 1 : 0) : 1; const gd = [214, 170, 86].map(x => x * (0.8 + 0.3 * n)); c = gd.map(x => x * orn); }
      o[0] = c[0]; o[1] = c[1]; o[2] = c[2];
      const tear = 0.035 + 0.04 * vn2(u * 40, 0, 154, 40) + (vn2(u * 9, 0, 155, 9) > 0.78 ? 0.06 : 0); o[3] = v < tear ? 0 : 255;
    });
    pix(b, S, (u, v, o) => { const band = v > 0.05 && v < 0.19; o[0] = o[1] = o[2] = (band ? 200 : 110) + 50 * Math.sin(u * TAU * 9 + fbm(u, v, 3, 3, 151) * 6) * 0.5; });
  },
  // 精靈翅膀：半透明白、金色翅脈、亮點（根部在左邊中間）
  wing(g, b, S, R) {
    g.clearRect(0, 0, S, S); const H = S / 2;
    const shape = () => { g.beginPath(); g.moveTo(S * 0.02, H); g.bezierCurveTo(S * 0.3, H - S * 0.42, S * 0.85, H - S * 0.5, S * 0.98, H - S * 0.12); g.bezierCurveTo(S * 1.0, H + S * 0.12, S * 0.6, H + S * 0.32, S * 0.02, H + S * 0.06); g.closePath(); };
    shape(); const gr = g.createLinearGradient(0, 0, S, 0); gr.addColorStop(0, 'rgba(255,236,190,0.55)'); gr.addColorStop(1, 'rgba(250,250,255,0.22)'); g.fillStyle = gr; g.fill();
    g.save(); shape(); g.clip();
    g.strokeStyle = 'rgba(214,170,84,0.9)';
    for (let i = 0; i < 9; i++) { const a = -0.5 + i * 0.13; g.lineWidth = S / (140 + i * 20); g.beginPath(); g.moveTo(S * 0.02, H); g.quadraticCurveTo(S * 0.5, H + Math.sin(a) * S * 0.5, S * 1.0, H + Math.sin(a * 1.25) * S * 0.62); g.stroke(); }
    g.lineWidth = S / 500; for (let i = 0; i < 40; i++) { const x = S * (0.15 + R() * 0.8), y = H + (R() - 0.5) * S * 0.6; g.beginPath(); g.moveTo(x, y); g.lineTo(x + (R() - 0.5) * S * 0.08, y + (R() - 0.5) * S * 0.08); g.stroke(); }
    for (let i = 0; i < 110; i++) { const x = S * R(), y = H + (R() - 0.5) * S * 0.7, r = S * (0.002 + R() * 0.004); g.fillStyle = 'rgba(255,248,220,0.95)'; g.fillRect(x - r, y - r, 2 * r, 2 * r); }
    g.restore(); shape(); g.strokeStyle = 'rgba(214,170,84,0.95)'; g.lineWidth = S / 150; g.stroke();
    b.fillStyle = '#808080'; b.fillRect(0, 0, S, S);
  },
  // 騎士盾牌正面：鋼鐵＋凸起的邊框、中線、葉形紋
  shield(g, b, S, R) {
    DRAW.steel(g, b, S, R);
    const path = (ctx, k) => { const W = S * 0.5 * k, cx = S / 2, top = S * (0.02 + (1 - k) * 0.5 * 0.9), bot = S * (1 - (1 - k) * 0.25) - S * 0.02;
      ctx.beginPath(); ctx.moveTo(cx - W, top); ctx.lineTo(cx + W, top); ctx.bezierCurveTo(cx + W, S * 0.45, cx + W * 0.7, S * 0.8, cx, bot); ctx.bezierCurveTo(cx - W * 0.7, S * 0.8, cx - W, S * 0.45, cx - W, top); };
    for (const [ctx, c, w] of [[g, 'rgba(140,142,150,0.8)', S / 28], [b, 'rgba(255,255,255,1)', S / 28]]) { ctx.strokeStyle = c; ctx.lineWidth = w; path(ctx, 0.93); ctx.stroke(); }
    for (const [ctx, c] of [[g, 'rgba(25,25,28,0.7)'], [b, 'rgba(0,0,0,0.9)']]) { ctx.strokeStyle = c; ctx.lineWidth = S / 120; path(ctx, 0.84); ctx.stroke(); }
    const leaf = (ctx, sx, c, w) => { ctx.strokeStyle = c; ctx.lineWidth = w; for (let i = 0; i < 5; i++) { const y = S * (0.3 + i * 0.09); ctx.beginPath(); ctx.moveTo(S / 2, y + S * 0.06); ctx.bezierCurveTo(S / 2 + sx * S * 0.12, y, S / 2 + sx * S * 0.22, y - S * 0.06, S / 2 + sx * S * (0.26 - i * 0.03), y - S * 0.14); ctx.stroke(); } };
    for (const sx of [-1, 1]) { leaf(g, sx, 'rgba(150,152,160,0.75)', S / 70); leaf(b, sx, 'rgba(255,255,255,1)', S / 70); }
    for (const [ctx, c] of [[g, 'rgba(150,152,160,0.8)'], [b, '#fff']]) { ctx.strokeStyle = c; ctx.lineWidth = S / 45; ctx.beginPath(); ctx.moveTo(S / 2, S * 0.1); ctx.lineTo(S / 2, S * 0.9); ctx.stroke(); }
  },
  // 土堆
  dirt(g, b, S, R) {
    pix(g, S, (u, v, o) => { const n = fbm(u, v, 6, 4, 161), [e] = vor(u, v, 30, 162), p = 0.6 + 0.4 * sstep(0.0, 0.15, e); o[0] = (52 + 34 * n) * (0.7 + 0.3 * p); o[1] = (42 + 26 * n) * (0.7 + 0.3 * p); o[2] = (40 + 22 * n) * (0.7 + 0.3 * p); });
    pix(b, S, (u, v, o) => { const [e] = vor(u, v, 30, 162); o[0] = o[1] = o[2] = 90 + 100 * sstep(0, 0.3, e) + 60 * fbm(u, v, 6, 3, 161); });
  },
};
function tex(name, S, pal, palKey) {
  const k = name + (palKey || '') + '|' + S;
  if (TEX.has(k)) return TEX.get(k);
  const mk = () => { const c = document.createElement('canvas'); c.width = c.height = S; return c; };
  const c1 = mk(), c2 = mk();
  DRAW[name](c1.getContext('2d'), c2.getContext('2d'), S, rng(name.length * 977 + (palKey ? palKey.length * 31 : 0) + 5), pal);
  const t1 = new THREE.CanvasTexture(c1), t2 = new THREE.CanvasTexture(c2);
  for (const t of [t1, t2]) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 4; }
  t1.colorSpace = THREE.SRGBColorSpace;
  const r = { map: t1, bump: t2 }; TEX.set(k, r); return r;
}

// ---------------- 假環境（黃昏天空＋地平線＋樹影的小立方體貼圖）：金屬、鏡面不靠場景燈也有反射 ----------------
let ENV = null;
function envCube() {
  if (ENV) return ENV;
  const S = 128, faces = [];
  for (let f = 0; f < 6; f++) {
    const c = document.createElement('canvas'); c.width = c.height = S; const g = c.getContext('2d');
    if (f === 2) { const rg = g.createRadialGradient(S / 2, S / 2, 0, S / 2, S / 2, S * 0.7); rg.addColorStop(0, '#7486a8'); rg.addColorStop(1, '#465674'); g.fillStyle = rg; g.fillRect(0, 0, S, S); }
    else if (f === 3) { g.fillStyle = '#272a2e'; g.fillRect(0, 0, S, S); }
    else {
      const gr = g.createLinearGradient(0, 0, 0, S);
      gr.addColorStop(0, '#5a6c90'); gr.addColorStop(0.3, '#9aa0bc'); gr.addColorStop(0.45, '#ffb878'); gr.addColorStop(0.5, '#b07858'); gr.addColorStop(0.52, '#3a3e44'); gr.addColorStop(1, '#25282c');
      g.fillStyle = gr; g.fillRect(0, 0, S, S);
      g.fillStyle = 'rgba(14,18,20,0.9)';
      for (let i = 0; i < 9; i++) { const x = (f * 74 + i * 47) % S, w = 4 + (i * 7 + f) % 8, h = S * (0.12 + ((i * 13 + f * 5) % 10) / 35); g.beginPath(); g.moveTo(x, S * 0.5 - h); g.lineTo(x - w, S * 0.52); g.lineTo(x + w, S * 0.52); g.fill(); }
      if (f === 0 || f === 4) { const rg = g.createRadialGradient(S * 0.35, S * 0.42, 0, S * 0.35, S * 0.42, S * 0.22); rg.addColorStop(0, 'rgba(255,230,180,1)'); rg.addColorStop(1, 'rgba(255,170,90,0)'); g.fillStyle = rg; g.fillRect(0, 0, S, S); }
    }
    faces.push(c);
  }
  ENV = new THREE.CubeTexture(faces); ENV.colorSpace = THREE.SRGBColorSpace; ENV.needsUpdate = true; return ENV;
}

// ---------------- 幾何快取 ----------------
const GEO = new Map();
function geo(key, make) { let g = GEO.get(key); if (!g) { g = make(); GEO.set(key, g); } return g; }
const G = {
  box: (w, h, d) => geo(`box${w},${h},${d}`, () => new THREE.BoxGeometry(w, h, d)),
  sph: (r, ws, hs, p0 = 0, pl = TAU, t0 = 0, tl = PI) => geo(`sph${r},${ws},${hs},${p0},${pl},${t0},${tl}`, () => new THREE.SphereGeometry(r, ws, hs, p0, pl, t0, tl)),
  cyl: (rt, rb, h, s, open = false, t0 = 0, tl = TAU) => geo(`cyl${rt},${rb},${h},${s},${open},${t0},${tl}`, () => new THREE.CylinderGeometry(rt, rb, h, s, 1, open, t0, tl)),
  cone: (r, h, s) => geo(`cone${r},${h},${s}`, () => new THREE.ConeGeometry(r, h, s)),
  tor: (R, r, rs, ts, arc = TAU) => geo(`tor${R},${r},${rs},${ts},${arc}`, () => new THREE.TorusGeometry(R, r, rs, ts, arc)),
  cap: (r, l, cs, rs) => geo(`cap${r},${l},${cs},${rs}`, () => new THREE.CapsuleGeometry(r, l, cs, rs)),
  ico: (r, d) => geo(`ico${r},${d}`, () => new THREE.IcosahedronGeometry(r, d)),
  dode: (r) => geo(`dode${r}`, () => new THREE.DodecahedronGeometry(r, 0)),
  lathe: (key, pts, s) => geo(`lathe${key},${s}`, () => new THREE.LatheGeometry(pts.map(p => new THREE.Vector2(p[0], p[1])), s)),
  // 平板（底在原點，往 +y 長；用在火焰）
  plane: (w, h) => geo(`plane${w},${h}`, () => new THREE.PlaneGeometry(w, h).translate(0, h / 2, 0)),
  // 羽毛／翅膀用的平板：躺在 XZ 平面，根部在原點、往 -z 延伸（貼圖底部＝根部）
  feather: (w, l) => geo(`fea${w},${l}`, () => new THREE.PlaneGeometry(w, l).rotateX(-PI / 2).translate(0, 0, -l / 2)),
  // 翅膀片：根部在原點、往 +x 延伸，面朝 z
  wingP: (w, h) => geo(`wing${w},${h}`, () => new THREE.PlaneGeometry(w, h).translate(w / 2, 0, 0)),
};
// 有機形狀：單位球加上平滑雜訊起伏（amp）和逐點亂毛（shag），之後用 mesh.scale 拉成橢球
function blob(key, ws, hs, amp, freq, shag) {
  return geo(`blob${key},${ws},${hs}`, () => {
    const g = new THREE.SphereGeometry(1, ws, hs), p = g.attributes.position, v = new THREE.Vector3();
    for (let i = 0; i < p.count; i++) {
      v.fromBufferAttribute(p, i);
      const n = vn3(v.x * freq + 3.1, v.y * freq + 1.7, v.z * freq + 5.3, key.length), hh = h3(Math.round(v.x * 997), Math.round(v.y * 997), Math.round(v.z * 997), 9);
      const s = 1 + amp * (n - 0.5) * 2 + shag * (hh - 0.5); p.setXYZ(i, v.x * s, v.y * s, v.z * s);
    }
    g.computeVertexNormals(); return g;
  });
}
// 盾牌（騎士）：把格子壓進盾形輪廓，正面微凸，有厚度
function shieldGeo(nx, ny) {
  return geo(`shield${nx},${ny}`, () => {
    const W = 0.3, T = 0.4, B = -0.46, D = 0.03, pos = [], uv = [], idx = [];
    const hw = y => { const k = clamp((0.08 - y) / (0.08 - B), 0, 1); return W * Math.max(0.0, 1 - Math.pow(k, 1.7)) + 0.002; };
    const P = (u, j, back) => { const y = T + (B - T) * j / ny, x = u * hw(y); const z = (back ? -D : 0) - x * x * 1.4 + (back ? 0 : 0.012 * (1 - Math.abs(u))); pos.push(x, y, z); uv.push(x / (2 * W) + 0.5, (y - B) / (T - B)); };
    for (const back of [0, 1]) for (let j = 0; j <= ny; j++) for (let i = 0; i <= nx; i++) P(i / nx * 2 - 1, j, back);
    const N = (nx + 1) * (ny + 1), id = (b, i, j) => b * N + j * (nx + 1) + i;
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const a = id(0, i, j), b = id(0, i + 1, j), c = id(0, i, j + 1), d = id(0, i + 1, j + 1); idx.push(a, c, b, b, c, d);
      const a2 = id(1, i, j), b2 = id(1, i + 1, j), c2 = id(1, i, j + 1), d2 = id(1, i + 1, j + 1); idx.push(a2, b2, c2, b2, d2, c2);
    }
    // 側邊：沿輪廓把前後兩面接起來
    const ring = []; for (let i = 0; i <= nx; i++) ring.push([i, 0]); for (let j = 1; j <= ny; j++) ring.push([nx, j]); for (let j = ny - 1; j >= 0; j--) ring.push([0, j]);
    for (let k = 0; k < ring.length - 1; k++) { const [i0, j0] = ring[k], [i1, j1] = ring[k + 1], a = id(0, i0, j0), b = id(0, i1, j1), c = id(1, i0, j0), d = id(1, i1, j1); idx.push(a, b, c, b, d, c); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals(); return g;
  });
}

// ---------------- 材質：閃白（每隻一個 uniform）＋火焰 shader ----------------
function patchFlash(m, U) {
  m.onBeforeCompile = s => {
    s.uniforms.uFlash = U;
    s.fragmentShader = 'uniform float uFlash;\n' + s.fragmentShader.replace('#include <dithering_fragment>', '#include <dithering_fragment>\n\tgl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(1.0), uFlash);');
  };
  m.customProgramCacheKey = () => 'm2flash';
}
const FLAME_V = `varying vec2 vUv; varying float vS;
void main(){ vUv = uv; vS = dot(modelMatrix[3].xyz, vec3(12.9898, 7.233, 5.137)); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
// 火焰：一片平板上用雜訊切出銳利的火舌（不是糊糊的光團），外緣深色、芯亮色；一般混色，亮背景也看得到
const FLAME_F = `uniform float uT; uniform vec3 uA; uniform vec3 uB; uniform float uI; uniform float uFlash; uniform float uRev; varying vec2 vUv; varying float vS;
float hs(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float ns(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(hs(i), hs(i + vec2(1.0, 0.0)), f.x), mix(hs(i + vec2(0.0, 1.0)), hs(i + vec2(1.0, 1.0)), f.x), f.y); }
void main(){
  vec2 p = vUv; float t = uT + fract(vS) * 10.0;
  float q = ns(vec2(p.x * 4.0 + vS, p.y * 2.6 - t * 2.6)) * 0.62 + ns(vec2(p.x * 9.0 - vS, p.y * 6.0 - t * 4.3)) * 0.38;
  float x = abs(p.x - 0.5) * 2.0, py = mix(p.y, 1.0 - p.y * 0.85, uRev);
  float sh = (1.0 - x * (0.9 + 0.5 * py)) * (1.0 - py * 0.78) + (q - 0.5) * (0.35 + 0.9 * py) - 0.3;
  sh *= smoothstep(0.0, 0.14, p.y) * mix(1.0, 1.0 - smoothstep(0.7, 1.0, p.y), uRev);
  float a = smoothstep(0.0, 0.045, sh);
  if (a < 0.02) discard;
  float core = smoothstep(0.16, 0.36, sh);
  vec3 c = mix(uA, uB, core) * uI;
  gl_FragColor = vec4(mix(c, vec3(1.0), uFlash), a * 0.94);
  #include <colorspace_fragment>
}`;

// ---------------- 每隻怪物的建構環境 ----------------
const _q = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _v = new THREE.Vector3(), Y = new THREE.Vector3(0, 1, 0);
function makeCtx(mobile, seed) {
  const root = new THREE.Group(), shake = new THREE.Group(), rig = new THREE.Group(); root.add(shake); shake.add(rig);
  const C = {
    mobile, Q: mobile ? 0.6 : 1, TS: mobile ? 256 : 512, R: rng(seed * 7919 + 13), t: 0, U: { value: 0 }, UT: { value: 0 }, mats: [], ups: [], root, shake, rig,
    q: n => Math.max(3, Math.round(n * (mobile ? 0.6 : 1))),
    tx: (name, pal, pk) => tex(name, mobile ? 256 : 512, pal, pk),
    mat(p, envI = 0.5) { const m = new THREE.MeshStandardMaterial(Object.assign({ envMap: envCube(), envMapIntensity: envI }, p)); patchFlash(m, C.U); C.mats.push(m); return m; },
    glow(col, I = 2) { return C.mat({ color: 0x000000, emissive: col, emissiveIntensity: I, roughness: 0.3, metalness: 0 }, 0.2); },
    flameMat(a, b, I = 1.5, rev = 0) {
      const m = new THREE.ShaderMaterial({ uniforms: { uT: C.UT, uA: { value: new THREE.Color(a) }, uB: { value: new THREE.Color(b) }, uI: { value: I }, uFlash: C.U, uRev: { value: rev } }, vertexShader: FLAME_V, fragmentShader: FLAME_F, transparent: true, depthWrite: false, side: THREE.DoubleSide });
      C.mats.push(m); return m;
    },
    m(g, mat, parent, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, sx = 1, sy = sx, sz = sx) {
      const o = new THREE.Mesh(g, mat); o.position.set(x, y, z); o.rotation.set(rx, ry, rz); o.scale.set(sx, sy, sz); o.castShadow = true; o.receiveShadow = true; parent.add(o); return o;
    },
    P(parent, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) { const g = new THREE.Group(); g.position.set(x, y, z); g.rotation.set(rx, ry, rz); parent.add(g); return g; },
    // 一團火（兩片交叉的平板；update 時永遠扶正朝上）
    flame(parent, mat, x, y, z, w, h) {
      const g = C.P(parent, x, y, z); g.scale.set(w, h, w); const pg = G.plane(1, 1);
      for (const r of [0, PI / 2]) { const o = new THREE.Mesh(pg, mat); o.rotation.y = r + 0.4; o.renderOrder = 5; g.add(o); }
      C.ups.push(g); return g;
    },
  };
  return C;
}
// 被打到的晃動（在 shake 層，不影響各自的骨架動畫）
function hurtShake(C, h, t, k = 1) {
  const s = C.shake; s.rotation.z = Math.sin(t * 47) * 0.08 * h; s.rotation.x = -0.1 * h + Math.sin(t * 39) * 0.03 * h; s.position.x = Math.sin(t * 61) * 0.035 * h * k;
}

// ================================================================
// 冰晶刺蝟（身長 0.5 m）：灰白長毛、背上一叢淡藍冰晶刺、發光冰藍眼
//   special：刺豎起變長、發亮，部分冰刺往外射出（special 越大射越遠）
// ================================================================
function buildIcehog(C) {
  const { rig } = C, ft = C.tx('fur');
  const fur = C.mat({ map: ft.map, bumpMap: ft.bump, bumpScale: 0.8, roughness: 0.95, metalness: 0 }, 0.35);
  const face = C.mat({ map: ft.map, bumpMap: ft.bump, bumpScale: 0.6, roughness: 0.9, color: 0xffffff, emissive: 0x303438, emissiveIntensity: 0.5 }, 0.35);
  const skin = C.mat({ color: 0x34363c, roughness: 0.7, map: C.tx('leather').map }, 0.4);
  const it = C.tx('ice');
  const ice = C.mat({ map: it.map, bumpMap: it.bump, bumpScale: 1.5, color: 0xd8f0ff, roughness: 0.1, metalness: 0.2, emissive: 0x2c8fd6, emissiveIntensity: 0.4, flatShading: true }, 1.6);
  const eye = C.glow(0x3fc8ff, 1.7), nose = C.mat({ color: 0x0c0c0e, roughness: 0.15 }, 1.2), claw = C.mat({ color: 0x18181a, roughness: 0.3 }, 0.8);
  const body = C.P(rig, 0, 0.17, 0);
  C.m(blob('hog', C.q(22), C.q(16), 0.05, 2.0, 0.12), fur, body, 0, 0.01, -0.03, 0, 0, 0, 0.2, 0.17, 0.26);
  const head = C.P(body, 0, -0.02, 0.17);
  C.m(blob('hogh', C.q(16), C.q(12), 0.04, 2.5, 0.08), face, head, 0, 0, 0.04, 0, 0, 0, 0.1, 0.09, 0.12);
  C.m(G.cone(0.045, 0.12, C.q(12)), face, head, 0, -0.025, 0.15, PI / 2 - 0.1, 0, 0, 1, 1, 0.8);
  C.m(G.cone(0.024, 0.05, C.q(10)), skin, head, 0, -0.033, 0.2, PI / 2 - 0.1, 0, 0, 1, 1, 0.8);
  C.m(G.sph(0.019, C.q(10), C.q(8)), nose, head, 0, -0.035, 0.225);
  for (const s of [-1, 1]) {
    C.m(G.sph(0.017, C.q(10), C.q(8)), eye, head, s * 0.05, 0.015, 0.115);
    C.m(G.sph(0.018, C.q(10), C.q(8)), skin, head, s * 0.07, 0.07, -0.01, 0, s * 0.6, 0, 1, 1.1, 0.4);
  }
  const legs = [];
  for (const [x, z] of [[-1, 1], [1, 1], [-1, -1], [1, -1]]) {
    const p = C.P(body, x * 0.11, -0.08, z * 0.13 - 0.02); legs.push(p);
    C.m(G.cyl(0.028, 0.022, 0.07, C.q(8)), skin, p, 0, -0.035, 0);
    C.m(G.box(0.045, 0.02, 0.06), skin, p, 0, -0.078, 0.012);
    if (!C.mobile) for (let k = -1; k <= 1; k++) C.m(G.cone(0.006, 0.03, 4), claw, p, k * 0.014, -0.083, 0.045, PI / 2 + 0.3, 0, 0);
  }
  // 冰晶刺：取身體後上半部的點，方向＝表面法線偏後偏上
  const N = C.mobile ? 30 : 58, spikes = [], crys = G.lathe('crys', [[0, 0], [0.5, 0.12], [0.42, 0.72], [0, 1]], 5), R = C.R, d = new THREE.Vector3(), n = new THREE.Vector3(), back = new THREE.Vector3(0, 0.35, -1).normalize();
  for (let i = 0, tries = 0; i < N && tries < 2000; tries++) {
    d.set(R() * 2 - 1, R() * 2 - 1, R() * 2 - 1); if (d.lengthSq() > 1 || d.lengthSq() < 0.05) continue; d.normalize();
    if (d.y < -0.2 || d.z > 0.55 - 0.3 * (1 - d.y)) continue;
    const top = clamp(d.y, 0, 1), L = (0.07 + 0.17 * Math.sqrt(top) * (0.45 + 0.65 * R())) * (d.z < -0.6 ? 0.85 : 1), w = L * (0.2 + 0.12 * R());
    n.set(d.x / 0.19, d.y / 0.16, d.z / 0.25).normalize(); const dir = n.clone().multiplyScalar(0.5 + 0.25 * top).addScaledVector(back, 0.55).normalize();
    const pos = new THREE.Vector3(d.x * 0.19, d.y * 0.16, d.z * 0.25 - 0.03).multiplyScalar(0.86);
    const o = C.m(crys, ice, body, pos.x, pos.y, pos.z, 0, 0, 0, w, L, w);
    o.quaternion.setFromUnitVectors(Y, dir); o.rotateY(R() * TAU);
    spikes.push({ o, pos, dir, L, w, fly: i % 4 === 1 && top > 0.3 }); i++;
  }
  let ph = 0;
  return {
    height: 0.42, radius: 0.28,
    anim(t, dt, st) {
      const mv = st.moving ? 1 : 0, sp = st.special || 0, a = st.attack || 0;
      ph += dt * (mv ? 8 + (st.speed || 0) * 14 : 0);
      const sw = Math.sin(ph) * 0.6 * mv;
      legs[0].rotation.x = legs[3].rotation.x = sw; legs[1].rotation.x = legs[2].rotation.x = -sw;
      body.position.y = 0.17 + Math.abs(Math.sin(ph)) * 0.012 * mv + Math.sin(t * 2.2) * 0.003;
      const puff = 1 + 0.06 * sp + 0.012 * Math.sin(t * 2.2); body.scale.set(puff, puff, 1 + 0.03 * sp);
      body.rotation.z = Math.sin(ph * 0.5) * 0.04 * mv;
      rig.position.z = Math.sin(PI * a) * 0.1; head.rotation.x = Math.sin(PI * a) * 0.35 - 0.05 * sp; head.rotation.y = Math.sin(t * 0.7) * 0.1 * (1 - mv);
      const fl = clamp((sp - 0.3) / 0.7, 0, 1);
      for (const s of spikes) {
        const k = 1 + 0.35 * sp; s.o.scale.set(s.w, s.L * k, s.w);
        if (s.fly) { const f = fl * fl * 0.6; s.o.position.copy(s.pos).addScaledVector(s.dir, f); }
      }
      ice.emissiveIntensity = 0.4 + 1.4 * sp;
      hurtShake(C, st.hurt || 0, t, 0.5);
    },
  };
}

// ================================================================
// 骷髏烏鴉（翼展 1 m，飛在約 1.5 m 高）：黑羽＋外露的骨架肋骨、骨頭頭骨、單顆冰青色眼光
//   special：俯衝（翅膀收起、頭朝下往下掉約 0.8 m）；attack：爪子往前抓＋啄
// ================================================================
function buildCrow(C) {
  const { rig } = C, H = 1.5, bt = C.tx('bone'), ft = C.tx('feather'), dt0 = C.tx('fur', [[34, 36, 44], [10, 10, 14]], 'dark');
  const bone = C.mat({ map: bt.map, bumpMap: bt.bump, bumpScale: 1.5, roughness: 0.6 }, 0.5), boneD = C.mat({ map: bt.map, roughness: 0.6, color: 0x9a948a }, 0.4);
  const fea = C.mat({ map: ft.map, alphaTest: 0.5, side: THREE.DoubleSide, roughness: 0.5, metalness: 0.15, color: 0x8a8e98 }, 0.7);
  const down = C.mat({ map: dt0.map, bumpMap: dt0.bump, bumpScale: 2, roughness: 0.85 }, 0.4);
  const dark = C.mat({ color: 0x050506, roughness: 0.9 }, 0.1), eye = C.glow(0x8ff6ff, 3.5), talon = C.mat({ color: 0x3a3632, roughness: 0.5, map: bt.map }, 0.5);
  const fly = C.P(rig, 0, H, 0), body = C.P(fly, 0, 0, 0, 0.15, 0, 0);
  C.m(blob('crowb', C.q(16), C.q(12), 0.06, 2.5, 0.08), down, body, 0, 0, 0, 0, 0, 0, 0.1, 0.1, 0.18);
  // 外露的肋骨（下半圈）＋胸骨
  const nr = C.mobile ? 4 : 6;
  for (let i = 0; i < nr; i++) { const z = 0.07 - i * 0.028, r = 0.083 - Math.abs(i - 1.5) * 0.006; C.m(G.tor(r, 0.0055, 4, C.q(12), PI * 0.95), bone, body, 0, 0.005, z, 0, 0, PI + 0.08, 1, 1, 1); }
  C.m(G.box(0.012, 0.03, 0.17), bone, body, 0, -0.078, 0.0);
  C.m(G.cyl(0.008, 0.008, 0.2, 5), bone, body, 0, 0.07, -0.02, PI / 2, 0, 0);
  // 頭骨
  const head = C.P(body, 0, 0.045, 0.16);
  C.m(blob('crowsk', C.q(14), C.q(10), 0.03, 3, 0), bone, head, 0, 0.01, 0.02, 0, 0, 0, 0.05, 0.047, 0.06);
  C.m(G.cone(0.027, 0.12, C.q(8)), bone, head, 0, -0.02, 0.11, PI / 2 + 0.38, 0, 0, 1, 1, 0.7);
  for (const s of [-1, 1]) { C.m(G.sph(0.017, 8, 6), dark, head, s * 0.03, 0.018, 0.035); C.m(G.sph(0.009, 8, 6), eye, head, s * 0.036, 0.018, 0.04); }
  C.m(blob('crown', C.q(12), C.q(8), 0.08, 3, 0.25), down, body, 0, 0.03, 0.12, 0, 0, 0, 0.06, 0.06, 0.06);
  // 翅膀：肩→肘→腕三節，各節掛羽毛
  const wings = [];
  for (const s of [-1, 1]) {
    const sh = C.P(body, s * 0.06, 0.04, 0.04), el = C.P(sh, s * 0.12, 0, 0), wr = C.P(el, s * 0.13, 0, 0);
    C.m(G.cyl(0.0055, 0.005, 0.12, 5), boneD, sh, s * 0.06, 0.006, 0.012, 0, 0, PI / 2);
    C.m(G.cyl(0.005, 0.0045, 0.13, 5), boneD, el, s * 0.065, 0.006, 0.012, 0, 0, PI / 2);
    C.m(G.cyl(0.0045, 0.003, 0.09, 5), boneD, wr, s * 0.045, 0.006, 0.008, 0, 0, PI / 2);
    for (const j of [sh, el, wr]) C.m(G.sph(0.008, 6, 5), boneD, j, 0, 0.006, 0.012);
    const nf = C.mobile ? 4 : 7, np = C.mobile ? 5 : 8;
    for (let i = 0; i < 4; i++) C.m(G.feather(0.08, 0.15 + i * 0.012), fea, sh, s * (0.015 + i * 0.03), 0.004 + i * 0.001, 0.012, 0.05, -s * 0.12, 0);
    for (let i = 0; i < nf; i++) C.m(G.feather(0.085, 0.2 + i * 0.008), fea, el, s * (0.0 + i * 0.13 / nf), 0.003 + i * 0.0012, 0.01, 0.04, -s * (0.04 + i * 0.045), 0);
    if (!C.mobile) for (let i = 0; i < 4; i++) C.m(G.feather(0.08, 0.11), fea, el, s * (0.01 + i * 0.032), 0.012 + i * 0.001, 0.012, 0.06, -s * 0.1, 0);
    for (let i = 0; i < np; i++) { const f = i / (np - 1); C.m(G.feather(0.075, 0.26 + 0.06 * Math.sin(f * PI)), fea, wr, s * (0.0 + f * 0.085), 0.004 + i * 0.0012, 0.006, 0.03, -s * (0.3 + f * 1.1), 0); }
    wings.push({ s, sh, el, wr });
  }
  // 尾羽
  const tail = C.P(body, 0, 0.01, -0.15, -0.12, 0, 0), nt = C.mobile ? 5 : 7;
  for (let i = 0; i < nt; i++) { const f = i / (nt - 1) - 0.5; C.m(G.feather(0.07, 0.24 - Math.abs(f) * 0.06), fea, tail, f * 0.04, 0.001 * i, 0, 0, -f * 0.9, 0); }
  // 骨腳＋爪
  const legs = [];
  for (const s of [-1, 1]) {
    const p = C.P(body, s * 0.03, -0.06, -0.02, 0.5, 0, 0); legs.push(p);
    C.m(G.cyl(0.006, 0.005, 0.1, 5), talon, p, 0, -0.05, 0);
    for (let k = -1; k <= 1; k++) C.m(G.cone(0.005, 0.045, 4), talon, p, k * 0.012, -0.1, 0.015, PI / 2 + 0.7, k * 0.35, 0);
    C.m(G.cone(0.005, 0.035, 4), talon, p, 0, -0.1, -0.012, -PI / 2 - 0.5, 0, 0);
  }
  let ph = 0;
  return {
    height: H + 0.14, radius: 0.4,
    anim(t, dt, st) {
      const mv = st.moving ? 1 : 0, sp = st.special || 0, a = st.attack || 0, sa = Math.sin(PI * a);
      ph += dt * (mv ? 9 + (st.speed || 0) * 1.5 : 6.5);
      const fold = Math.max(sp, 0) * 0.9;
      for (const w of wings) {
        const s = w.s, f = Math.sin(ph);
        w.sh.rotation.z = s * (f * 0.75 * (1 - fold) + 0.12 + fold * 0.3);
        w.sh.rotation.y = s * (fold * 1.1 + Math.cos(ph) * 0.12);
        w.el.rotation.z = s * (-0.15 + 0.28 * Math.cos(ph) * (1 - fold)); w.el.rotation.y = s * fold * 1.2;
        w.wr.rotation.z = s * (0.3 * Math.sin(ph - 0.8) * (1 - fold)); w.wr.rotation.y = s * fold * 0.9;
      }
      fly.position.y = H + Math.sin(ph + PI) * 0.035 * (1 - fold) - ease(sp) * 0.8;
      fly.rotation.x = ease(sp) * 0.75 - sa * 0.3;
      head.rotation.x = Math.sin(t * 1.7) * 0.1 + sa * 0.35; head.rotation.y = Math.sin(t * 0.9) * 0.25;
      tail.rotation.x = -0.12 + Math.sin(ph) * 0.06; tail.rotation.y = Math.sin(t * 1.3) * 0.08;
      for (const l of legs) l.rotation.x = 0.5 - sa * 1.6;
      fly.position.z = sa * 0.25;
      hurtShake(C, st.hurt || 0, t, 1);
    },
  };
}

// ================================================================
// 暗影騎士（2 m）：暗鋼全身甲、鎖子甲裙、深色皮帶、大盾、長劍；頭盔、雙肩、劍身燃著紫火
//   attack：舉劍過頭往下斬；special：舉盾擋在身前
// ================================================================
function buildKnight(C) {
  const { rig } = C, stt = C.tx('steel'), ct = C.tx('chain'), lt = C.tx('leather'), sht = C.tx('shield');
  const steel = C.mat({ map: stt.map, bumpMap: stt.bump, bumpScale: 1.2, metalness: 0.88, roughness: 0.42, color: 0xffffff }, 1.0);
  const steelL = C.mat({ map: stt.map, bumpMap: stt.bump, bumpScale: 1.2, metalness: 0.9, roughness: 0.3, color: 0xd8dae6 }, 1.1);
  const blade = C.mat({ map: stt.map, metalness: 0.95, roughness: 0.22, color: 0xf0f2fa }, 1.6);
  const shieldM = C.mat({ map: sht.map, bumpMap: sht.bump, bumpScale: 4, metalness: 0.85, roughness: 0.45 }, 1.0);
  const chain = C.mat({ map: ct.map, bumpMap: ct.bump, bumpScale: 2, metalness: 0.9, roughness: 0.5, side: THREE.DoubleSide }, 0.9);
  ct.map.repeat.set(3, 2); ct.bump.repeat.set(3, 2);
  const leather = C.mat({ map: lt.map, bumpMap: lt.bump, bumpScale: 1.5, roughness: 0.75, color: 0x9a8070 }, 0.3);
  const black = C.mat({ color: 0x050407, roughness: 0.9 }, 0.1), visor = C.glow(0xb455ff, 3.2);
  const fire = C.flameMat(0x5a12b0, 0xf0ccff, 1.45);
  const q = C.q;
  const pelvis = C.P(rig, 0, 0.98, 0), torso = C.P(pelvis, 0, 0.02, 0);
  // 軀幹
  C.m(G.lathe('kchest', [[0.16, 0], [0.205, 0.1], [0.235, 0.27], [0.25, 0.42], [0.225, 0.52], [0.16, 0.6], [0.075, 0.635]], q(16)), steel, torso, 0, 0.06, 0, 0, 0, 0, 1, 1, 0.72);
  C.m(G.box(0.03, 0.46, 0.03), steelL, torso, 0, 0.36, 0.165, -0.06, PI / 4, 0, 1, 1, 1);
  C.m(G.cyl(0.2, 0.215, 0.07, q(16), true), steel, torso, 0, 0.04, 0, 0, 0, 0, 1, 1, 0.74);
  C.m(G.cyl(0.215, 0.23, 0.07, q(16), true), steel, torso, 0, -0.02, 0, 0, 0, 0, 1, 1, 0.75);
  C.m(G.cyl(0.085, 0.1, 0.09, q(12)), chain, torso, 0, 0.66, 0);
  const sash = C.P(torso, 0, 0.33, 0, 0, 0, -0.75); C.m(G.tor(0.265, 0.014, 4, q(20)), leather, sash, 0, 0, 0, PI / 2, 0, 0, 1, 0.72, 1);
  // 腰帶、鎖子甲裙、腿甲片
  C.m(G.tor(0.222, 0.02, 5, q(20)), leather, pelvis, 0, 0.0, 0, PI / 2, 0, 0, 1, 0.76, 1);
  C.m(G.box(0.06, 0.05, 0.02), steelL, pelvis, 0.0, 0.0, 0.172);
  C.m(G.box(0.035, 0.16, 0.012), leather, pelvis, 0.06, -0.09, 0.172, 0, 0, 0.1);
  C.m(G.cyl(0.21, 0.255, 0.32, q(16), true), chain, pelvis, 0, -0.17, 0, 0, 0, 0, 1, 1, 0.76);
  for (const s of [-1, 1]) C.m(G.box(0.15, 0.2, 0.02), steel, pelvis, s * 0.11, -0.13, 0.175, -0.1, s * 0.3, 0);
  // 頭盔（大盔：圓頂＋前方縱脊＋紫光眼縫）
  const head = C.P(torso, 0, 0.69, 0);
  C.m(G.cyl(0.118, 0.125, 0.2, q(16)), steel, head, 0, 0.1, 0, 0, 0, 0, 1, 1, 1.05);
  C.m(G.sph(0.118, q(16), q(8), 0, TAU, 0, PI / 2), steel, head, 0, 0.2, 0, 0, 0, 0, 1, 0.9, 1.05);
  C.m(G.cyl(0.125, 0.14, 0.05, q(16)), steel, head, 0, -0.01, 0, 0, 0, 0, 1, 1, 1.05);
  C.m(G.box(0.05, 0.3, 0.05), steelL, head, 0, 0.13, 0.1, 0, PI / 4, 0, 1, 1, 1);
  C.m(G.box(0.2, 0.04, 0.03), black, head, 0, 0.13, 0.112);
  C.m(G.box(0.17, 0.012, 0.02), visor, head, 0, 0.132, 0.124);
  C.flame(head, fire, -0.02, 0.2, -0.05, 0.26, 0.42); C.flame(head, fire, 0.06, 0.16, -0.06, 0.16, 0.26);
  // 手臂
  const arms = [];
  for (const s of [-1, 1]) {
    const sh = C.P(torso, s * 0.28, 0.53, 0);
    C.m(G.sph(0.14, q(14), q(7), 0, TAU, 0, PI * 0.5), steel, sh, s * 0.03, 0.0, 0, 0, 0, s * -0.3, 1.3, 0.62, 1.25);
    C.m(G.cyl(0.165, 0.185, 0.06, q(14), true), steelL, sh, s * 0.05, -0.04, 0, 0, 0, s * -0.3, 1, 1, 1.0);
    C.m(G.cyl(0.15, 0.17, 0.06, q(14), true), steel, sh, s * 0.07, -0.09, 0, 0, 0, s * -0.3, 1, 1, 0.95);
    C.m(G.cyl(0.064, 0.056, 0.28, q(10)), steel, sh, 0, -0.17, 0);
    const el = C.P(sh, 0, -0.32, 0);
    C.m(G.sph(0.062, q(10), q(8)), steelL, el, 0, 0, 0);
    C.m(G.cyl(0.06, 0.05, 0.26, q(10)), steel, el, 0, -0.14, 0);
    C.m(G.tor(0.05, 0.01, 4, q(12)), leather, el, 0, -0.2, 0, PI / 2, 0, 0);
    const hand = C.P(el, 0, -0.3, 0);
    C.m(G.box(0.085, 0.1, 0.095), steel, hand, 0, -0.01, 0.0);
    C.m(G.box(0.08, 0.045, 0.05), steelL, hand, 0, -0.04, 0.045, 0.3, 0, 0);
    C.flame(sh, fire, s * 0.05, 0.08, 0, 0.26, 0.38); C.flame(sh, fire, s * 0.1, 0.04, -0.05, 0.16, 0.24);
    arms.push({ s, sh, el, hand });
  }
  // 劍（右手＝-x）
  const sw = C.P(arms[0].hand, 0, -0.02, 0.02, -0.75, 0, -0.32);
  C.m(G.cyl(0.038, 0.028, 0.84, 4), blade, sw, 0, -0.52, 0, 0, 0, 0, 1, 1, 0.22);
  C.m(G.cone(0.028, 0.14, 4), blade, sw, 0, -1.01, 0, PI, 0, 0, 1, 1, 0.22);
  C.m(G.box(0.26, 0.026, 0.035), steel, sw, 0, -0.09, 0);
  C.m(G.cyl(0.017, 0.017, 0.15, 6), leather, sw, 0, 0, 0);
  C.m(G.sph(0.03, 8, 6), steel, sw, 0, 0.09, 0);
  for (const [y, w, h] of [[-0.3, 0.1, 0.18], [-0.48, 0.13, 0.24], [-0.66, 0.15, 0.28], [-0.84, 0.12, 0.22]]) C.flame(sw, fire, 0, y, 0, w, h);
  // 盾（左前臂＝+x）
  const shield = C.P(arms[1].el, 0.09, -0.14, 0.08, 0, 0.35, 0);
  const SH_P0 = shield.position.clone(), SH_Q0 = shield.quaternion.clone(), SH_T = new THREE.Vector3(0.06, 0.28, 0.36), SH_QT = new THREE.Quaternion().setFromEuler(new THREE.Euler(-0.08, -0.12, 0)), shP = new THREE.Vector3(), shQ = new THREE.Quaternion();
  C.m(shieldGeo(C.mobile ? 6 : 10, C.mobile ? 9 : 14), shieldM, shield, 0, 0, 0);
  // 腿
  const legs = [];
  for (const s of [-1, 1]) {
    const hip = C.P(pelvis, s * 0.11, -0.04, 0);
    C.m(G.cyl(0.1, 0.08, 0.42, q(12)), steel, hip, 0, -0.21, 0);
    if (!C.mobile) C.m(G.tor(0.08, 0.012, 4, 12), leather, hip, 0, -0.3, 0, PI / 2, 0, 0);
    const kn = C.P(hip, 0, -0.43, 0);
    C.m(G.sph(0.082, q(10), q(8)), steelL, kn, 0, 0, 0.02, 0, 0, 0, 1, 1, 1.15);
    C.m(G.cone(0.04, 0.09, 4), steelL, kn, 0, 0.0, 0.08, PI / 2, PI / 4, 0, 1, 1, 0.5);
    C.m(G.cyl(0.078, 0.058, 0.4, q(12)), steel, kn, 0, -0.21, 0, 0, 0, 0, 1, 1, 1.1);
    const ft = C.P(kn, 0, -0.43, 0);
    C.m(G.box(0.11, 0.075, 0.25), steel, ft, 0, -0.02, 0.05);
    C.m(G.cone(0.05, 0.08, 4), steelL, ft, 0, -0.02, 0.2, PI / 2, PI / 4, 0, 1, 1, 0.6);
    legs.push({ s, hip, kn, ft });
  }
  let ph = 0;
  return {
    height: 2.02, radius: 0.45,
    anim(t, dt, st) {
      const mv = st.moving ? 1 : 0, sp = ease(st.special || 0), a = st.attack || 0;
      ph += dt * (mv ? 2.2 + (st.speed || 0) * 2.6 : 0);
      for (const L of legs) { const p = ph + (L.s > 0 ? PI : 0), sn = Math.sin(p); L.hip.rotation.x = -sn * 0.42 * mv; L.kn.rotation.x = (0.06 + 0.55 * Math.max(0, Math.sin(p - 1.3))) * mv; L.ft.rotation.x = -0.15 * Math.max(0, -sn) * mv; }
      pelvis.position.y = 0.98 - Math.abs(Math.cos(ph)) * 0.025 * mv + Math.sin(t * 1.8) * 0.004;
      pelvis.rotation.y = Math.sin(ph) * 0.06 * mv;
      torso.rotation.y = -Math.sin(ph) * 0.05 * mv; torso.scale.y = 1 + Math.sin(t * 1.8) * 0.006;
      // 右手：劍
      const R = arms[0], L = arms[1];
      let sx = -Math.sin(ph + PI) * 0.18 * mv + 0.05, ex = -0.25, tz = 0;
      if (a > 0) { if (a < 0.4) { const k = ease(a / 0.4); sx = lerp(sx, -2.6, k); ex = lerp(ex, -0.9, k); tz = 0.25 * k; } else if (a < 0.62) { const k = ease((a - 0.4) / 0.22); sx = lerp(-2.6, 0.5, k); ex = lerp(-0.9, -0.1, k); tz = lerp(0.25, -0.3, k); } else { const k = ease((a - 0.62) / 0.38); sx = lerp(0.5, sx, k); ex = lerp(-0.1, ex, k); tz = lerp(-0.3, 0, k); } }
      R.sh.rotation.set(sx, 0, 0.12); R.el.rotation.x = ex; torso.rotation.y += tz;
      // 左手：盾（special 舉到身前）
      L.sh.rotation.set(lerp(-Math.sin(ph) * 0.12 * mv - 0.08, -0.85, sp), lerp(0, -0.3, sp), lerp(-0.1, 0.35, sp)); L.el.rotation.x = lerp(-0.5, -1.2, sp);
      if (sp > 0.001) { C.root.updateMatrixWorld(true); torso.localToWorld(shP.copy(SH_T)); L.el.worldToLocal(shP); shield.position.lerpVectors(SH_P0, shP, sp); L.el.getWorldQuaternion(shQ).invert(); torso.getWorldQuaternion(_q2); shQ.multiply(_q2).multiply(SH_QT); shield.quaternion.slerpQuaternions(SH_Q0, shQ, sp); }
      else { shield.position.copy(SH_P0); shield.quaternion.copy(SH_Q0); }
      head.rotation.y = Math.sin(t * 0.6) * 0.08; head.rotation.x = 0.06 * sp;
      hurtShake(C, st.hurt || 0, t, 1.2);
    },
  };
}

// ================================================================
// 治療精靈（身高 0.6 m，腳底離地 1.2 m 漂浮）：米白金邊長袍、銀白長髮、尖耳、金環、半透明金脈翅膀、手持金色法杖頂端光球
//   special：法杖高舉、光球變大變亮，身體周圍擴散一圈治療光環＋上升光點；attack：法杖往前一指
// ================================================================
function buildFairy(C) {
  const { rig } = C, clt = C.tx('cloth'), gt = C.tx('gold'), wt = C.tx('wing'), q = C.q;
  const robe = C.mat({ map: clt.map, bumpMap: clt.bump, bumpScale: 1.2, alphaTest: 0.5, side: THREE.DoubleSide, roughness: 0.8 }, 0.5);
  const gold = C.mat({ map: gt.map, bumpMap: gt.bump, bumpScale: 1, metalness: 0.95, roughness: 0.3 }, 1.2);
  const skin = C.mat({ color: 0xd9d3dc, roughness: 0.6 }, 0.4), hair = C.mat({ color: 0xe9e6de, roughness: 0.55, metalness: 0.1, map: C.tx('fur', [[235, 232, 224], [180, 176, 168]], 'hair').map }, 0.6);
  const boot = C.mat({ color: 0xc9c4be, roughness: 0.6 }, 0.5);
  const wing = C.mat({ map: wt.map, transparent: true, depthWrite: false, side: THREE.DoubleSide, roughness: 0.3, emissive: 0xffe2a0, emissiveMap: wt.map, emissiveIntensity: 0.55 }, 0.8);
  const eye = C.glow(0xffe0a0, 1.6), orbM = C.glow(0xffd27a, 3.5), gem = C.glow(0xffb84a, 2);
  const ringM = C.mat({ color: 0x000000, emissive: 0xf0d070, emissiveIntensity: 1.3, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide }, 0);
  const fl = C.P(rig, 0, 1.2, 0), body = C.P(fl, 0, 0, 0);
  // 長袍、肩披、腰帶
  const robeP = C.P(body, 0, 0.04, 0);
  C.m(G.lathe('frobe', [[0.115, 0], [0.095, 0.1], [0.072, 0.2], [0.056, 0.3], [0.058, 0.38], [0.04, 0.43], [0.018, 0.45]], q(18)), robe, robeP, 0, 0, 0, 0, 0, 0, 1, 1, 0.85);
  C.m(G.lathe('fmant', [[0.085, 0], [0.07, 0.03], [0.045, 0.06], [0.02, 0.07]], q(14)), gold, body, 0, 0.385, 0, 0, 0, 0, 1, 1, 0.8);
  C.m(G.tor(0.058, 0.007, 4, q(16)), gold, body, 0, 0.29, 0, PI / 2, 0, 0, 1, 0.82, 1);
  C.m(G.sph(0.009, 6, 5), gem, body, 0, 0.29, 0.05);
  // 腳（袍下露出靴尖，往下垂）
  for (const s of [-1, 1]) { C.m(G.cyl(0.014, 0.009, 0.08, 6), boot, body, s * 0.025, 0.02, 0.01, 0.15, 0, 0); C.m(G.tor(0.016, 0.004, 3, 8), gold, body, s * 0.025, 0.05, 0.01, PI / 2, 0, 0); }
  // 頭、頭髮、尖耳、金環、眼
  const head = C.P(body, 0, 0.47, 0.0);
  C.m(G.sph(0.042, q(14), q(10)), skin, head, 0, 0.03, 0, 0, 0, 0, 0.86, 1.05, 0.92);
  C.m(G.sph(0.047, q(14), q(10), 0, TAU, 0, PI * 0.6), hair, head, 0, 0.038, -0.006, -0.25, 0, 0, 0.95, 1, 1);
  C.m(G.cyl(0.042, 0.06, 0.24, q(12), true, PI * 0.55, PI * 0.9), hair, head, 0, -0.08, -0.008, 0, PI, 0, 1, 1, 0.8);
  for (const s of [-1, 1]) { C.m(G.cone(0.01, 0.05, 4), skin, head, s * 0.04, 0.035, -0.005, 0, 0, -s * 1.15, 1, 1, 0.5); C.m(G.sph(0.0055, 6, 5), eye, head, s * 0.015, 0.035, 0.036); }
  C.m(G.tor(0.044, 0.0035, 3, q(16)), gold, head, 0, 0.055, 0, PI / 2 - 0.25, 0, 0);
  C.m(G.sph(0.006, 6, 5), gem, head, 0, 0.06, 0.044);
  // 手臂（袖子往下開成喇叭）
  const arms = [];
  for (const s of [-1, 1]) {
    const sh = C.P(body, s * 0.055, 0.39, 0, 0, 0, s * 0.25);
    C.m(G.cyl(0.016, 0.04, 0.17, q(10), true), robe, sh, 0, -0.085, 0);
    C.m(G.tor(0.04, 0.005, 3, q(10)), gold, sh, 0, -0.165, 0, PI / 2, 0, 0);
    const hd = C.P(sh, 0, -0.17, 0); C.m(G.sph(0.011, 6, 5), skin, hd, 0, -0.01, 0);
    arms.push({ s, sh, hd });
  }
  // 法杖（右手）：金色杖身、頂端新月爪＋光球
  const staff = C.P(arms[0].hd, 0, -0.01, 0, 0, 0, -0.25);
  C.m(G.cyl(0.006, 0.005, 0.56, 6), gold, staff, 0, 0.04, 0);
  C.m(G.tor(0.03, 0.0045, 3, q(12), PI * 1.35), gold, staff, 0, 0.36, 0, 0, 0, -PI * 0.18);
  const orb = C.m(G.sph(0.022, q(12), q(10)), orbM, staff, 0, 0.36, 0);
  // 翅膀（上大下小，各兩片）
  const wings = [];
  for (const s of [-1, 1]) {
    const w = C.P(body, s * 0.01, 0.37, -0.035); w.scale.x = s;
    C.m(G.wingP(0.34, 0.17), wing, w, 0, 0.0, 0, 0, 0, 0.55).renderOrder = 3;
    C.m(G.wingP(0.24, 0.12), wing, w, 0, -0.03, -0.005, 0, 0, -0.45).renderOrder = 3;
    wings.push(w);
  }
  // 治療光環、上升光點
  const ring = C.m(G.tor(1, 0.012, 3, q(40)), ringM, fl, 0, 0.12, 0, PI / 2, 0, 0); ring.visible = false; ring.castShadow = false;
  const motes = [], nm = C.mobile ? 5 : 10, moteM = C.glow(0xfff2c0, 2.6);
  for (let i = 0; i < nm; i++) { const o = C.m(G.ico(0.006, 0), moteM, fl, 0, 0, 0); o.castShadow = false; motes.push({ o, a: i / nm * TAU, r: 0.12 + (i % 3) * 0.05, y: (i * 0.37) % 1 }); }
  return {
    height: 1.82, radius: 0.3,
    anim(t, dt, st) {
      const mv = st.moving ? 1 : 0, sp = st.special || 0, a = st.attack || 0, sa = Math.sin(PI * a), es = ease(sp * 1.4);
      fl.position.y = 1.2 + Math.sin(t * 1.6) * 0.035; body.rotation.x = 0.22 * Math.min(1, (st.speed || 0) / 2) * mv; body.rotation.z = Math.sin(t * 0.9) * 0.04;
      robeP.rotation.x = -0.12 * mv + Math.sin(t * 1.6 + 1) * 0.03;
      for (const w of wings) { w.rotation.y = 0.35 + Math.sin(t * 34) * 0.32; w.rotation.x = Math.sin(t * 34 + 1) * 0.08; }
      const R = arms[0], L = arms[1];
      R.sh.rotation.x = lerp(-0.35 - sa * 1.1, -2.6, es); R.sh.rotation.z = lerp(-0.25, -0.1, es);
      L.sh.rotation.x = lerp(-0.15 + Math.sin(t * 1.3) * 0.05, -1.3, es * 0.6); L.sh.rotation.z = lerp(0.3, 0.6, es);
      staff.rotation.x = -R.sh.rotation.x * 0.9 + 0.12;
      const pulse = 1 + 0.08 * Math.sin(t * 5);
      orb.scale.setScalar(pulse * (1 + 1.3 * sp + 0.4 * sa)); orbM.emissiveIntensity = 3.5 + 4 * sp + 2 * sa;
      head.rotation.y = Math.sin(t * 0.5) * 0.15; head.rotation.x = -0.15 * es;
      ring.visible = sp > 0.02; if (ring.visible) { const k = (t * 0.9) % 1; ring.scale.setScalar(0.15 + 0.85 * k); ringM.opacity = (1 - k) * Math.min(1, sp * 2); }
      for (const m of motes) { const k = (m.y + t * (0.25 + 0.6 * sp)) % 1, r = m.r * (1 + sp); m.o.position.set(Math.cos(m.a + t * 0.8) * r, 0.05 + k * (0.45 + 0.3 * sp), Math.sin(m.a + t * 0.8) * r); m.o.scale.setScalar((1 - k) * (1 + sp)); }
      hurtShake(C, st.hurt || 0, t, 0.6);
    },
  };
}

// ================================================================
// 火焰蜥蜴（身長 2 m，含尾巴）：深紅鱗片＋熔岩裂縫光、背上黑色甲片與尖刺、黃眼、滿口尖牙、尾巴尖端著火
//   attack：撲咬；special：張口吐火（火柱長度跟著 special）
// ================================================================
function buildLizard(C) {
  const { rig } = C, q = C.q, st0 = C.tx('scale'), lv = C.tx('lava'), pt = C.tx('plate'), fl = C.tx('flesh');
  const skin = C.mat({ map: st0.map, bumpMap: st0.bump, bumpScale: 2.5, roughness: 0.55, metalness: 0.05, emissive: 0xffffff, emissiveMap: lv.map, emissiveIntensity: 1.3 }, 0.5);
  st0.map.repeat.set(2, 1); st0.bump.repeat.set(2, 1);
  const plate = C.mat({ map: pt.map, bumpMap: pt.bump, bumpScale: 2, roughness: 0.45, metalness: 0.2, emissive: 0xffffff, emissiveMap: lv.map, emissiveIntensity: 1.0, flatShading: true }, 0.6);
  const mouth = C.mat({ map: fl.map, color: 0xffb080, roughness: 0.35, emissive: 0xff5010, emissiveIntensity: 0.25 }, 0.4);
  const tooth = C.mat({ color: 0xe8dcc0, roughness: 0.35 }, 0.6), eye = C.glow(0xffc21a, 3.2), claw = C.mat({ color: 0x2a1c18, roughness: 0.3 }, 0.6);
  const fire = C.flameMat(0xc82a06, 0xffe07a, 1.5), fireB = C.flameMat(0xc82a06, 0xffe07a, 1.5, 1);
  const body = C.P(rig, 0, 0.5, 0.05);
  C.m(blob('lzb', q(22), q(14), 0.04, 2.0, 0), skin, body, 0, 0, 0, 0, 0, 0, 0.29, 0.26, 0.52);
  C.m(blob('lzc', q(16), q(12), 0.05, 2.5, 0), skin, body, 0, 0.04, 0.34, 0, 0, 0, 0.24, 0.23, 0.26);
  // 背甲與背刺
  const nsp = C.mobile ? 7 : 11;
  for (let i = 0; i < nsp; i++) { const f = i / (nsp - 1), z = 0.5 - f * 0.95, y = 0.22 + 0.03 * Math.sin(f * PI) - 0.04 * f; C.m(G.cone(0.04, 0.12 + 0.05 * Math.sin(f * PI), 4), plate, body, 0, y, z, -0.6, PI / 4, 0, 1, 1, 0.5); }
  const npl = C.mobile ? 6 : 12;
  for (let i = 0; i < npl; i++) { const s = i % 2 ? 1 : -1, f = Math.floor(i / 2) / (npl / 2 - 1), z = 0.4 - f * 0.75; C.m(G.dode(0.07), plate, body, s * 0.13, 0.17 - 0.02 * f, z, 0.3, 0, s * 0.5, 1, 0.35, 1.2); }
  // 頸、頭、上下顎、牙、角、眼
  const neck = C.P(body, 0, 0.08, 0.5, -0.35, 0, 0);
  C.m(blob('lzn', q(14), q(10), 0.04, 2.5, 0), skin, neck, 0, 0.0, 0.08, 0, 0, 0, 0.15, 0.15, 0.2);
  const head = C.P(neck, 0, 0.04, 0.22, 0.3, 0, 0);
  C.m(blob('lzh', q(16), q(10), 0.05, 3, 0), skin, head, 0, 0.03, 0.14, 0, 0, 0, 0.12, 0.085, 0.22);
  C.m(G.box(0.15, 0.035, 0.3), mouth, head, 0, -0.03, 0.14);
  const jaw = C.P(head, 0, -0.02, 0.0);
  C.m(blob('lzj', q(14), q(8), 0.05, 3, 0), skin, jaw, 0, -0.04, 0.13, 0, 0, 0, 0.1, 0.04, 0.2);
  const nt = C.mobile ? 4 : 6;
  for (const s of [-1, 1]) for (let i = 0; i < nt; i++) {
    const f = i / (nt - 1), z = 0.3 - f * 0.22, x = s * (0.045 + 0.04 * f);
    C.m(G.cone(0.012, 0.05 - 0.015 * f, 4), tooth, head, x, -0.035, z, PI, 0, 0);
    C.m(G.cone(0.01, 0.04 - 0.01 * f, 4), tooth, jaw, x * 0.9, -0.01, z - 0.01, 0, 0, 0);
  }
  for (const s of [-1, 1]) {
    C.m(G.sph(0.019, 8, 6), eye, head, s * 0.07, 0.07, 0.16);
    C.m(G.cone(0.025, 0.2, 4), plate, head, s * 0.06, 0.1, 0.02, -1.15, 0, s * -0.25, 1, 1, 0.6);
    C.m(G.cone(0.02, 0.14, 4), plate, head, s * 0.09, 0.06, -0.01, -1.3, 0, s * -0.6, 1, 1, 0.6);
    C.m(G.cone(0.015, 0.08, 4), plate, jaw, s * 0.08, -0.06, 0.02, -2.2, 0, 0, 1, 1, 0.6);
  }
  // 口中火柱（special）
  const breath = C.P(head, 0, -0.02, 0.32);
  const bf = []; for (let i = 0; i < (C.mobile ? 2 : 3); i++) { const g = C.P(breath, 0, 0, 0, PI / 2, i * 0.75, 0); const pg = G.plane(1, 1); for (const r of [0, PI / 2]) { const o = new THREE.Mesh(pg, fireB); o.rotation.y = r; o.renderOrder = 5; g.add(o); } bf.push(g); }
  breath.visible = false;
  // 尾巴（7 節，越後越細、往上捲；尾尖著火）
  const tail = []; let par = body, z0 = -0.46;
  for (let i = 0; i < 7; i++) {
    const r0 = 0.15 * (1 - i / 7.5), r1 = 0.15 * (1 - (i + 1) / 7.5), L = 0.17 - i * 0.006, g = C.P(par, 0, i ? 0 : 0.0, z0);
    C.m(G.cyl(r1, r0, L, q(10)), skin, g, 0, 0, -L / 2, -PI / 2, 0, 0);
    C.m(G.cone(0.03 * (1 - i / 8), 0.08 * (1 - i / 9), 4), plate, g, 0, r0 * 0.9, -L * 0.4, -0.7, PI / 4, 0, 1, 1, 0.5);
    tail.push(g); par = g; z0 = -L;
  }
  const tipF = C.flame(par, fire, 0, 0.0, z0, 0.28, 0.5);
  // 四肢（外八）
  const legs = [];
  for (const [s, zf] of [[-1, 1], [1, 1], [-1, -1], [1, -1]]) {
    const hip = C.P(body, s * 0.22, -0.05, zf > 0 ? 0.32 : -0.28);
    const up = C.P(hip, 0, 0, 0, 0, 0, s * 0.68);
    C.m(G.cap(0.095, 0.16, 3, q(8)), skin, up, 0, -0.13, 0);
    const kn = C.P(up, 0, -0.27, 0, 0, 0, -s * 0.95);
    C.m(G.cap(0.07, 0.17, 3, q(8)), skin, kn, 0, -0.12, 0);
    const ft = C.P(kn, 0, -0.26, 0, 0, 0, s * 0.27);
    C.m(G.box(0.1, 0.035, 0.12), skin, ft, 0, -0.0, 0.04);
    for (let k = -1; k <= 1; k++) C.m(G.cone(0.012, 0.07, 4), claw, ft, k * 0.035, -0.01, 0.12, PI / 2 + 0.25, 0, 0);
    legs.push({ s, zf, hip, up, kn });
  }
  let ph = 0;
  return {
    height: 0.95, radius: 0.6,
    anim(t, dt, st) {
      const mv = st.moving ? 1 : 0, sp = st.special || 0, a = st.attack || 0, sa = Math.sin(PI * a);
      ph += dt * (mv ? 3 + (st.speed || 0) * 4 : 0);
      for (const L of legs) { const p = ph + ((L.s > 0) === (L.zf > 0) ? 0 : PI), sn = Math.sin(p); L.hip.rotation.x = -sn * 0.5 * mv; L.hip.rotation.y = 0; L.up.position.y = Math.max(0, Math.cos(p)) * 0.05 * mv; }
      body.rotation.y = Math.sin(ph) * 0.1 * mv; body.position.y = 0.5 + Math.sin(t * 1.5) * 0.006 + Math.abs(Math.sin(ph)) * 0.015 * mv;
      for (let i = 0; i < tail.length; i++) { tail[i].rotation.y = Math.sin(t * 1.6 + ph * 0.8 - i * 0.6) * (0.07 + 0.05 * mv); tail[i].rotation.x = i < 2 ? -0.05 : 0.2 + 0.04 * Math.sin(t * 1.3 - i); }
      neck.rotation.x = -0.35 - 0.12 * sp + 0.2 * sa; head.rotation.x = 0.25 + 0.1 * sp;
      neck.position.z = 0.5 + sa * 0.15; head.rotation.y = Math.sin(t * 0.6) * 0.12 * (1 - sp);
      jaw.rotation.x = 0.55 * Math.max(ease(sp * 2.5), Math.sin(PI * clamp(a * 1.4, 0, 1))) + 0.04 * Math.sin(t * 2);
      breath.visible = sp > 0.03;
      if (breath.visible) { const L = 0.3 + 1.3 * ease(sp), w = 0.25 + 0.4 * ease(sp); breath.rotation.x = 0.35; bf.forEach((g, i) => { g.scale.set(w * (1 - i * 0.2), L * (1 - i * 0.18), w * (1 - i * 0.2)); }); }
      mouth.emissiveIntensity = 0.25 + 2 * sp;
      tipF.scale.set(0.28 * (1 + 0.1 * Math.sin(t * 9)), 0.5, 0.28);
      hurtShake(C, st.hurt || 0, t, 1);
    },
  };
}

// ================================================================
// 殭屍鼴鼠（高 1 m）：紫灰腐皮、縫線、外露肋骨、乳白死魚眼、粉紫星形鼻觸手、黑色長爪
//   attack：雙爪往下撓；special：鑽地（身體往下沉、前傾，地面冒出土堆；special=1 時只剩土堆）
// ================================================================
function buildMole(C) {
  const { rig } = C, q = C.q, mt = C.tx('mole'), bt = C.tx('bone'), dt0 = C.tx('dirt');
  const skin = C.mat({ map: mt.map, bumpMap: mt.bump, bumpScale: 2.5, roughness: 0.7, metalness: 0.02 }, 0.45);
  const bone = C.mat({ map: bt.map, bumpMap: bt.bump, bumpScale: 1, roughness: 0.55 }, 0.5);
  const wound = C.mat({ color: 0x2a0c12, roughness: 0.4 }, 0.3), nose = C.mat({ color: 0xb85a9c, roughness: 0.35, emissive: 0x401030, emissiveIntensity: 0.4 }, 0.5);
  const eyeM = C.mat({ color: 0xe8e8e0, roughness: 0.15, emissive: 0x9aa0a0, emissiveIntensity: 0.35 }, 0.8), claw = C.mat({ color: 0x0c0a0c, roughness: 0.25, metalness: 0.1 }, 0.9);
  const dirt = C.mat({ map: dt0.map, bumpMap: dt0.bump, bumpScale: 3, roughness: 0.95 }, 0.2);
  const all = C.P(rig, 0, 0, 0), body = C.P(all, 0, 0, 0);
  C.m(blob('mlb', q(22), q(16), 0.06, 2.2, 0), skin, body, 0, 0.37, -0.25, 0, 0, 0, 0.34, 0.32, 0.42);
  const front = C.P(body, 0, 0.45, 0.08, -0.25, 0, 0);
  C.m(blob('mlf', q(18), q(14), 0.06, 2.4, 0), skin, front, 0, 0.1, 0.05, 0, 0, 0, 0.29, 0.34, 0.27);
  // 側腹外露的肋骨
  const nr = C.mobile ? 3 : 5;
  for (let i = 0; i < nr; i++) { const z = -0.12 - i * 0.07; C.m(G.tor(0.3, 0.012, 4, q(10), 0.9), bone, body, 0.02, 0.37, z, 0, 0, -0.5, 1.08, 1.0, 1); }
  C.m(G.sph(0.1, q(10), q(8)), wound, body, 0.28, 0.4, -0.24, 0, 0, 0, 0.35, 1.1, 1.8);
  // 頭：乳白眼、小耳、星形鼻
  const head = C.P(front, 0, 0.42, 0.2, 0.3, 0, 0);
  C.m(blob('mlh', q(16), q(12), 0.05, 2.6, 0), skin, head, 0, 0.02, 0.06, 0, 0, 0, 0.16, 0.15, 0.2);
  C.m(G.cone(0.075, 0.16, q(10)), skin, head, 0, -0.01, 0.26, PI / 2, 0, 0, 1, 1, 0.8);
  const star = C.P(head, 0, -0.01, 0.345), tent = [];
  C.m(G.sph(0.035, q(10), q(8)), nose, star, 0, 0, 0, 0, 0, 0, 1, 1, 0.6);
  const ntn = C.mobile ? 7 : 11;
  for (let i = 0; i < ntn; i++) { const a = i / ntn * TAU, g = C.P(star, Math.cos(a) * 0.03, Math.sin(a) * 0.03, 0, 0, 0, a - PI / 2); C.m(G.cone(0.011, 0.075, 5), nose, g, 0, 0.035, 0); tent.push(g); }
  for (const s of [-1, 1]) { C.m(G.sph(0.028, q(10), q(8)), eyeM, head, s * 0.1, 0.06, 0.15); C.m(G.sph(0.03, 8, 6), skin, head, s * 0.15, 0.1, 0.0, 0, 0, 0, 0.5, 1, 1); }
  // 毛刺
  if (!C.mobile) for (let i = 0; i < 14; i++) { const a = (i / 14 - 0.5) * 2.2, z = -0.5 + i * 0.05; C.m(G.cone(0.004, 0.07, 3), claw, body, Math.sin(a) * 0.12, 0.66 + Math.cos(a) * 0.02 - Math.abs(z + 0.2) * 0.1, z, -0.5, 0, Math.sin(a) * 0.6); }
  // 手臂（往前舉，大黑爪）
  const arms = [];
  for (const s of [-1, 1]) {
    const sh = C.P(front, s * 0.22, 0.12, 0.12, -0.9, 0, s * 0.2);
    C.m(G.cap(0.07, 0.14, 3, q(8)), skin, sh, 0, -0.1, 0);
    const el = C.P(sh, 0, -0.2, 0, -0.6, 0, 0);
    C.m(G.cap(0.06, 0.12, 3, q(8)), skin, el, 0, -0.09, 0);
    const hd = C.P(el, 0, -0.18, 0, 0.6, 0, 0);
    C.m(G.sph(0.085, q(10), q(8)), skin, hd, 0, 0, 0.02, 0, 0, 0, 1.1, 0.5, 1.2);
    for (let k = 0; k < 4; k++) { const x = (k - 1.5) * 0.04; C.m(G.cone(0.022, 0.24, 5), claw, hd, x, -0.06, 0.12, PI / 2 + 0.75, 0, (k - 1.5) * 0.08, 1, 1, 0.6); }
    arms.push({ s, sh, el });
  }
  // 腳（前腳粗、後腳短）＋尾巴
  const legs = [];
  for (const [s, z, r, L] of [[-1, 0.08, 0.1, 0.18], [1, 0.08, 0.1, 0.18], [-1, -0.45, 0.08, 0.12], [1, -0.45, 0.08, 0.12]]) {
    const hip = C.P(body, s * 0.2, 0.3, z);
    C.m(G.cap(r, L, 3, q(8)), skin, hip, 0, -0.13, 0.02);
    C.m(G.box(0.11, 0.03, 0.14), skin, hip, 0, -0.28, 0.05);
    for (let k = -1; k <= 1; k++) C.m(G.cone(0.01, 0.06, 4), claw, hip, k * 0.035, -0.285, 0.13, PI / 2 + 0.3, 0, 0);
    legs.push({ s, hip, f: z > 0 });
  }
  const tail = C.P(body, 0, 0.25, -0.62, 0.3, 0, 0);
  C.m(G.cone(0.065, 0.45, q(8)), skin, tail, 0, 0, -0.22, -PI / 2, 0, 0);
  // 鑽地的土堆
  const mound = C.P(rig, 0, 0, 0.0);
  C.m(blob('mlm', q(16), q(8), 0.22, 2.2, 0.12), dirt, mound, 0, 0, 0, 0, 0, 0, 0.45, 0.22, 0.47);
  const clods = []; for (let i = 0; i < (C.mobile ? 5 : 9); i++) { const a = i * 2.39; clods.push(C.m(G.dode(0.04 + (i % 3) * 0.02), dirt, mound, Math.cos(a) * (0.42 + (i % 2) * 0.08), 0.02, Math.sin(a) * (0.42 + (i % 2) * 0.08), i, i * 2, 0)); }
  mound.scale.setScalar(0.001); mound.visible = false;
  let ph = 0;
  return {
    height: 1.02, radius: 0.5,
    anim(t, dt, st) {
      const mv = st.moving ? 1 : 0, sp = st.special || 0, a = st.attack || 0, sa = Math.sin(PI * a);
      ph += dt * (mv ? 3 + (st.speed || 0) * 4.5 : 0);
      for (const L of legs) { const p = ph + (L.s > 0 ? 0 : PI) + (L.f ? 0 : PI / 2); L.hip.rotation.x = -Math.sin(p) * 0.4 * mv; }
      body.rotation.z = Math.sin(ph) * 0.05 * mv; body.position.y = Math.abs(Math.sin(ph)) * 0.02 * mv + Math.sin(t * 1.4) * 0.006;
      front.rotation.x = -0.25 + 0.12 * Math.sin(t * 1.4) * 0.2 + sa * 0.35;
      for (const A of arms) { A.sh.rotation.x = -0.9 + Math.sin(ph + (A.s > 0 ? 0 : PI)) * 0.25 * mv - sa * 1.0 + Math.sin(t * 1.7 + A.s) * 0.05; A.el.rotation.x = -0.6 + sa * 0.8; }
      head.rotation.y = Math.sin(t * 0.8) * 0.15; head.rotation.x = 0.3 + Math.sin(t * 2.3) * 0.04;
      for (let i = 0; i < tent.length; i++) tent[i].rotation.x = Math.sin(t * 6 + i * 1.7) * 0.35;
      tail.rotation.y = Math.sin(t * 1.5 + ph) * 0.25;
      // 鑽地
      const e = ease(sp); all.position.y = -1.15 * e; all.rotation.x = 0.55 * ease(sp * 1.5); all.visible = sp < 0.97;
      mound.visible = sp > 0.02; if (mound.visible) { const k = ease(sp * 1.6); mound.scale.set(k, k * (1 + 0.05 * Math.sin(t * 7) * (1 - sp)), k); clods.forEach((c, i) => { c.position.y = 0.02 + Math.max(0, Math.sin(t * 5 + i)) * 0.06 * (1 - sp * 0.7); }); }
      hurtShake(C, st.hurt || 0, t, 1);
    },
  };
}

// ================================================================
// 鏡面魔像（2.5 m）：鉻鏡面裝甲板（假環境反射）＋古銅框與鉚釘、板縫透出白光、黑色纜線關節、大拳頭
//   setTint(el)：板縫光與鏡面反射變成該元素色；attack：右拳重擊；special：雙臂護在身前、板縫光大亮（反射姿勢）
// ================================================================
function buildMirror(C) {
  const { rig } = C, q = C.q, cr = C.tx('chrome'), bz = C.tx('bronze');
  const mirror = C.mat({ map: cr.map, roughnessMap: cr.bump, metalness: 1, roughness: 1, color: 0xffffff, flatShading: true }, 2.2);
  const mirrorS = C.mat({ map: cr.map, roughnessMap: cr.bump, metalness: 1, roughness: 1, color: 0xffffff }, 2.2);
  const bronze = C.mat({ map: bz.map, roughnessMap: bz.bump, metalness: 0.9, roughness: 1, color: 0xc0a080 }, 0.9);
  const cable = C.mat({ color: 0x0c0c0e, roughness: 0.55, metalness: 0.3 }, 0.4);
  const seam = C.mat({ color: 0x000000, emissive: 0xe8f4ff, emissiveIntensity: 2.4 }, 0);
  const hexP = (par, x, y, z, r, d, rx = 0, ry = 0, rz = 0, sx = 1, sy = 1) => { const g = C.P(par, x, y, z, rx, ry, rz); g.scale.set(sx, sy, 1); C.m(G.cyl(r, r, d, 6), mirror, g, 0, 0, 0, PI / 2, 0, 0); C.m(G.tor(r, 0.022, 3, 6), bronze, g, 0, 0, d / 2, 0, 0, PI / 2); return g; };
  const pelvis = C.P(rig, 0, 1.12, 0), torso = C.P(pelvis, 0, 0.1, 0);
  // 腰：黑纜線＋古銅腰帶
  C.m(G.cyl(0.24, 0.27, 0.22, q(10)), cable, torso, 0, 0.02, 0, 0, 0, 0, 1, 1, 0.75);
  C.m(G.tor(0.3, 0.035, 4, 8), bronze, pelvis, 0, 0.0, 0, PI / 2, 0, PI / 8, 1, 0.72, 1);
  C.m(G.cyl(0.24, 0.2, 0.22, 6), mirror, pelvis, 0, -0.1, 0.02, 0, 0, 0, 1.1, 1, 0.7);
  // 胸：八角桶＋三塊六角板＋縫光
  C.m(G.cyl(0.46, 0.33, 0.62, 8), mirror, torso, 0, 0.45, 0, 0, PI / 8, 0, 1, 1, 0.62);
  C.m(G.box(0.012, 0.4, 0.02), seam, torso, 0, 0.5, 0.255);
  for (const s of [-1, 1]) C.m(G.box(0.2, 0.01, 0.02), seam, torso, s * 0.1, 0.36, 0.245, 0, 0, s * 0.35);
  for (const s of [-1, 1]) hexP(torso, s * 0.19, 0.58, 0.25, 0.17, 0.06, -0.08, s * 0.25, 0, 1.15, 0.95);
  hexP(torso, 0, 0.2, 0.22, 0.14, 0.05, 0.1, 0, 0, 1.2, 0.9);
  C.m(G.cyl(0.38, 0.42, 0.06, 8), bronze, torso, 0, 0.77, 0, 0, PI / 8, 0, 1, 1, 0.62);
  // 頭：鏡面蛋形面罩＋古銅側框，脖子是纜線
  const head = C.P(torso, 0, 0.86, 0.04);
  for (let i = 0; i < 3; i++) C.m(G.cyl(0.035, 0.035, 0.16, 6), cable, head, (i - 1) * 0.07, -0.02, -0.02, 0.2, 0, (i - 1) * 0.2);
  C.m(G.sph(0.17, q(14), q(10)), mirrorS, head, 0, 0.16, 0.02, 0, 0, 0, 0.82, 1.1, 0.95);
  C.m(G.tor(0.15, 0.022, 4, q(12), PI * 1.2), bronze, head, 0, 0.18, -0.02, 0, PI / 2, -PI * 0.1, 1, 1.15, 1);
  // 手臂
  const arms = [];
  for (const s of [-1, 1]) {
    const sh = C.P(torso, s * 0.52, 0.62, 0);
    C.m(G.sph(0.3, 8, 6), mirror, sh, s * 0.05, 0.06, 0, 0, 0, 0, 1.0, 0.82, 0.95);
    C.m(G.tor(0.27, 0.03, 3, 8), bronze, sh, s * 0.05, -0.05, 0, PI / 2, 0, 0, 1, 1, 1);
    C.m(G.cyl(0.14, 0.13, 0.36, 8), mirror, sh, 0, -0.32, 0);
    const el = C.P(sh, 0, -0.55, 0);
    C.m(G.cyl(0.11, 0.11, 0.14, q(10)), cable, el, 0, 0, 0);
    C.m(G.tor(0.09, 0.018, 3, q(12)), seam, el, s * 0.11, 0.0, 0, 0, PI / 2, 0);
    C.m(G.cyl(0.21, 0.17, 0.5, 8), mirror, el, 0, -0.3, 0);
    C.m(G.tor(0.205, 0.03, 3, 8), bronze, el, 0, -0.12, 0, PI / 2, 0, 0); C.m(G.tor(0.18, 0.03, 3, 8), bronze, el, 0, -0.48, 0, PI / 2, 0, 0);
    C.m(G.tor(0.185, 0.012, 3, 8), seam, el, 0, -0.53, 0, PI / 2, 0, 0);
    const fist = C.P(el, 0, -0.68, 0);
    C.m(G.box(0.3, 0.26, 0.3), mirror, fist, 0, 0, 0.02);
    C.m(G.box(0.26, 0.1, 0.08), mirror, fist, 0, -0.08, 0.17, 0.4, 0, 0);
    C.m(G.box(0.32, 0.05, 0.32), bronze, fist, 0, 0.1, 0.02);
    arms.push({ s, sh, el, fist });
  }
  // 腿
  const legs = [];
  for (const s of [-1, 1]) {
    const hip = C.P(pelvis, s * 0.2, -0.12, 0);
    C.m(G.cyl(0.17, 0.15, 0.4, 8), mirror, hip, 0, -0.22, 0);
    C.m(G.box(0.04, 0.38, 0.02), bronze, hip, s * 0.06, -0.22, 0.15);
    const kn = C.P(hip, 0, -0.45, 0);
    C.m(G.cyl(0.11, 0.11, 0.12, q(10)), cable, kn, 0, 0, 0);
    hexP(kn, 0, 0, 0.1, 0.11, 0.06, 0, 0, 0, 1, 1.1);
    C.m(G.cyl(0.18, 0.14, 0.42, 8), mirror, kn, 0, -0.27, 0);
    C.m(G.tor(0.17, 0.028, 3, 8), bronze, kn, 0, -0.08, 0, PI / 2, 0, 0);
    const ft = C.P(kn, 0, -0.5, 0);
    C.m(G.box(0.26, 0.13, 0.42), mirror, ft, 0, -0.0, 0.06);
    C.m(G.box(0.27, 0.04, 0.43), bronze, ft, 0, 0.07, 0.06);
    legs.push({ s, hip, kn });
  }
  const baseSeam = new THREE.Color(0xe8f4ff), tintC = new THREE.Color(), WHITE = new THREE.Color(0xffffff);
  let ph = 0, tintEl = -1;
  return {
    height: 2.55, radius: 0.8,
    tint(el) { tintEl = el; if (el >= 0 && el < 5) { tintC.set(FIVE[el]); seam.emissive.copy(tintC); mirror.color.copy(WHITE).lerp(tintC, 0.45); mirror.emissive.copy(tintC).multiplyScalar(0.22); } else { seam.emissive.copy(baseSeam); mirror.color.copy(WHITE); mirror.emissive.setRGB(0, 0, 0); } mirrorS.color.copy(mirror.color); mirrorS.emissive.copy(mirror.emissive); },
    anim(t, dt, st) {
      const mv = st.moving ? 1 : 0, sp = ease(st.special || 0), a = st.attack || 0;
      ph += dt * (mv ? 1.6 + (st.speed || 0) * 2.0 : 0);
      for (const L of legs) { const p = ph + (L.s > 0 ? PI : 0), sn = Math.sin(p); L.hip.rotation.x = -sn * 0.32 * mv; L.kn.rotation.x = (0.05 + 0.4 * Math.max(0, Math.sin(p - 1.3))) * mv; }
      pelvis.position.y = 1.12 - Math.abs(Math.cos(ph)) * 0.04 * mv; pelvis.rotation.z = Math.sin(ph) * 0.04 * mv;
      torso.rotation.y = Math.sin(ph) * 0.06 * mv; torso.rotation.x = 0.06;
      const R = arms[0], L = arms[1];
      let rx = Math.sin(ph) * 0.2 * mv, ex = -0.15, tz = 0;
      if (a > 0) { if (a < 0.45) { const k = ease(a / 0.45); rx = lerp(rx, 0.5, k); ex = lerp(ex, -1.6, k); tz = -0.3 * k; } else if (a < 0.65) { const k = ease((a - 0.45) / 0.2); rx = lerp(0.5, -1.45, k); ex = lerp(-1.6, -0.1, k); tz = lerp(-0.3, 0.35, k); } else { const k = ease((a - 0.65) / 0.35); rx = lerp(-1.45, 0, k); ex = lerp(-0.1, -0.15, k); tz = lerp(0.35, 0, k); } }
      R.sh.rotation.set(lerp(rx, -1.25, sp), 0, lerp(0.08, 0.5, sp)); R.el.rotation.set(lerp(ex, -1.3, sp), 0, 0);
      L.sh.rotation.set(lerp(-Math.sin(ph) * 0.2 * mv, -1.25, sp), 0, lerp(-0.08, -0.5, sp)); L.el.rotation.set(lerp(-0.15, -1.3, sp), 0, 0);
      torso.rotation.y += tz;
      seam.emissiveIntensity = 2.4 + 4 * sp + 0.4 * Math.sin(t * 3);
      head.rotation.y = Math.sin(t * 0.4) * 0.1;
      hurtShake(C, st.hurt || 0, t, 1.5);
    },
  };
}

// ================================================================
// 寶箱怪（寬 0.8 m）：紫色木板＋金色包角＋鐵條鉚釘、鑰匙孔；張口是一圈尖牙、紫紅舌頭、裡面金幣微光；四隻紫鱗爪腳
//   不動也沒攻擊時腳縮起來（裝成普通寶箱）；moving＝伸腳快跑（逃跑）；attack＝咬合一下；special＝張口程度（0 關、1 全開吐舌）
// ================================================================
function buildMimic(C) {
  const { rig } = C, q = C.q, wt = C.tx('wood'), gt = C.tx('gold'), stt = C.tx('steel'), fl = C.tx('flesh'), sc = C.tx('scale', [[100, 66, 118], [30, 18, 36], 26], 'purple');
  const wood = C.mat({ map: wt.map, bumpMap: wt.bump, bumpScale: 2.5, roughness: 0.75 }, 0.4);
  const gold = C.mat({ map: gt.map, bumpMap: gt.bump, bumpScale: 1, metalness: 0.95, roughness: 0.35 }, 1.2);
  const iron = C.mat({ map: stt.map, bumpMap: stt.bump, bumpScale: 1, metalness: 0.85, roughness: 0.5, color: 0xc0c0c8 }, 0.9);
  const flesh = C.mat({ map: fl.map, bumpMap: fl.bump, bumpScale: 2, roughness: 0.3, color: 0xffffff, side: THREE.DoubleSide }, 0.7), tongM = C.mat({ map: fl.map, roughness: 0.25, color: 0xd070c0 }, 0.8);
  const tooth = C.mat({ color: 0xe6d6a8, roughness: 0.35 }, 0.6), coin = C.mat({ color: 0xd8a830, metalness: 1, roughness: 0.3, emissive: 0xffa020, emissiveIntensity: 0.6 }, 1.0);
  const legM = C.mat({ map: sc.map, bumpMap: sc.bump, bumpScale: 2, roughness: 0.6 }, 0.5), claw = C.mat({ color: 0xd8ccb0, roughness: 0.4 }, 0.5), black = C.mat({ color: 0x050505, roughness: 0.9 }, 0);
  const W = 0.8, D = 0.55, Hb = 0.4, T = 0.035, LEG = 0.22;
  const box = C.P(rig, 0, LEG, 0);
  // 箱身：四面牆＋底（上面開口，嘴才看得到裡面）
  C.m(G.box(W, T, D), wood, box, 0, T / 2, 0);
  C.m(G.box(W, Hb, T), wood, box, 0, Hb / 2, D / 2 - T / 2); C.m(G.box(W, Hb, T), wood, box, 0, Hb / 2, -D / 2 + T / 2);
  C.m(G.box(T, Hb, D - 2 * T), wood, box, W / 2 - T / 2, Hb / 2, 0); C.m(G.box(T, Hb, D - 2 * T), wood, box, -W / 2 + T / 2, Hb / 2, 0);
  C.m(G.box(W - 2 * T, 0.02, D - 2 * T), flesh, box, 0, Hb - 0.1, 0);
  for (let i = 0; i < (C.mobile ? 3 : 6); i++) C.m(G.cyl(0.03, 0.03, 0.008, 8), coin, box, -0.25 + i * 0.1, Hb - 0.085 + (i % 2) * 0.006, -0.12 + (i % 3) * 0.05, 0.3 * (i % 2), 0, 0.2);
  // 金包角、鐵條、鑰匙孔、把手
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) for (const y of [0.05, Hb - 0.05]) C.m(G.box(0.1, 0.1, 0.1), gold, box, sx * (W / 2 - 0.04), y, sz * (D / 2 - 0.04), 0, 0, 0, 1.04, 1, 1.04);
  for (const sx of [-1, 1]) { C.m(G.box(0.05, Hb, 0.012), iron, box, sx * 0.2, Hb / 2, D / 2 + 0.004); C.m(G.box(0.05, Hb, 0.012), iron, box, sx * 0.2, Hb / 2, -D / 2 - 0.004); }
  for (const sz of [-1, 1]) C.m(G.box(W + 0.01, 0.04, T + 0.012), iron, box, 0, Hb - 0.02, sz * (D / 2 - T / 2));
  for (const sx of [-1, 1]) C.m(G.box(T + 0.012, 0.04, D - 2 * T), iron, box, sx * (W / 2 - T / 2), Hb - 0.02, 0);
  for (const sz of [-1, 1]) C.m(G.box(W - 2 * T, Hb - 0.1, 0.01), flesh, box, 0, Hb / 2 + 0.05, sz * (D / 2 - T - 0.006));
  for (const sx of [-1, 1]) C.m(G.box(0.01, Hb - 0.1, D - 2 * T), flesh, box, sx * (W / 2 - T - 0.006), Hb / 2 + 0.05, 0);
  C.m(G.box(0.1, 0.13, 0.015), iron, box, 0, Hb - 0.1, D / 2 + 0.01); C.m(G.box(0.022, 0.05, 0.01), black, box, 0, Hb - 0.11, D / 2 + 0.018);
  for (const sx of [-1, 1]) C.m(G.tor(0.05, 0.008, 4, 8, PI), iron, box, sx * (W / 2 + 0.012), Hb * 0.62, 0, 0, sx * PI / 2, PI);
  // 下排牙（沿箱口內緣，朝上）
  const nt = C.mobile ? 7 : 11;
  for (let i = 0; i < nt; i++) { const x = (i / (nt - 1) - 0.5) * (W - 0.14), h = 0.06 + 0.04 * ((i * 7) % 3 === 0 ? 1 : 0); C.m(G.cone(0.02, h, 5), tooth, box, x, Hb + h / 2 - 0.03, D / 2 - T - 0.025); }
  for (const sx of [-1, 1]) for (let i = 0; i < (C.mobile ? 2 : 4); i++) C.m(G.cone(0.018, 0.06, 5), tooth, box, sx * (W / 2 - T - 0.025), Hb - 0.0, 0.14 - i * 0.09);
  // 蓋子（後上緣是鉸鏈；半圓筒壓扁）
  const lid = C.P(box, 0, Hb, -D / 2);
  const lidG = C.P(lid, 0, 0, D / 2); lidG.scale.set(1, 0.6, 1);
  C.m(G.cyl(D / 2, D / 2, W, q(12), false, 0, PI), wood, lidG, 0, 0, 0, 0, 0, PI / 2);
  for (const x of [-0.2, 0.2]) C.m(G.cyl(D / 2 + 0.008, D / 2 + 0.008, 0.05, q(12), true, 0, PI), iron, lidG, x, 0, 0, 0, 0, PI / 2);
  for (const sx of [-1, 1]) C.m(G.cyl(D / 2 + 0.012, D / 2 + 0.012, 0.07, q(12), true, 0, PI), gold, lidG, sx * (W / 2 - 0.03), 0, 0, 0, 0, PI / 2);
  C.m(G.box(W - 0.02, 0.012, D - 0.02), flesh, lid, 0, 0.004, D / 2);
  C.m(G.box(0.1, 0.06, 0.015), iron, lid, 0, -0.01, D + 0.006);
  for (let i = 0; i < nt; i++) { const x = (i / (nt - 1) - 0.5) * (W - 0.14), h = 0.07 + 0.05 * ((i * 5) % 3 === 0 ? 1 : 0); C.m(G.cone(0.022, h, 5), tooth, lid, x, -h / 2 + 0.01, D - T - 0.03, PI, 0, 0); }
  for (const sx of [-1, 1]) for (let i = 0; i < (C.mobile ? 2 : 4); i++) C.m(G.cone(0.018, 0.06, 5), tooth, lid, sx * (W / 2 - T - 0.03), -0.02, D - 0.14 - i * 0.09, PI, 0, 0);
  // 舌頭（6 節，從嘴底往前捲出來）
  const tongue = [], tg = C.P(box, 0.06, Hb - 0.1, -0.12); let par = tg;
  for (let i = 0; i < 7; i++) { const r = 0.05 * (1 - i / 9), g = C.P(par, 0, 0, i ? 0.1 : 0); C.m(G.cap(r, 0.07, 3, q(8)), tongM, g, 0, 0, 0.05, PI / 2, 0, 0, 1.3, 1, 0.75); tongue.push(g); par = g; }
  // 腳（四角，紫鱗＋爪）
  const legs = [];
  for (const [sx, sz] of [[-1, 1], [1, 1], [-1, -1], [1, -1]]) {
    const hip = C.P(box, sx * (W / 2 - 0.1), 0.02, sz * (D / 2 - 0.1));
    const up = C.P(hip, 0, 0, 0, 0, 0, sx * 0.25);
    C.m(G.cap(0.05, 0.08, 3, q(8)), legM, up, 0, -0.06, 0);
    const kn = C.P(up, 0, -0.12, 0, 0, 0, -sx * 0.25);
    C.m(G.cap(0.035, 0.07, 3, q(8)), legM, kn, 0, -0.05, 0);
    C.m(G.box(0.07, 0.025, 0.08), legM, kn, 0, -0.1, 0.02);
    for (let k = -1; k <= 1; k++) C.m(G.cone(0.008, 0.04, 4), claw, kn, k * 0.025, -0.105, 0.07, PI / 2 + 0.3, 0, 0);
    legs.push({ sx, sz, hip, up });
  }
  let ph = 0, out = 0;
  return {
    height: 0.95, radius: 0.45,
    anim(t, dt, st) {
      const mv = st.moving ? 1 : 0, sp = st.special || 0, a = st.attack || 0, spd = st.speed || 0;
      const want = (mv || a > 0 || sp > 0.01) ? 1 : 0; out += (want - out) * Math.min(1, dt * 6);
      ph += dt * (mv ? 6 + spd * 6 : 0);
      for (const L of legs) { const p = ph + ((L.sx > 0) === (L.sz > 0) ? 0 : PI); L.hip.scale.y = 0.08 + 0.92 * out; L.hip.rotation.x = -Math.sin(p) * 0.7 * mv * out; }
      box.position.y = LEG * (0.08 + 0.92 * out) + Math.abs(Math.sin(ph)) * 0.04 * mv * out;
      box.rotation.z = Math.sin(ph) * 0.06 * mv; box.rotation.x = -0.08 * mv * Math.min(1, spd / 3);
      const chomp = Math.sin(PI * clamp(a * 1.2, 0, 1)), run = mv ? Math.max(0, Math.sin(ph * 0.5)) * 0.25 : 0;
      lid.rotation.x = -Math.max(ease(sp) * 1.15, chomp * 0.9, run) - 0.03 * Math.max(0, Math.sin(t * 2.3)) * out;
      const tk = ease(clamp((sp - 0.25) / 0.75, 0, 1)); tg.visible = tk > 0.01;
      if (tg.visible) { tg.scale.setScalar(Math.max(0.01, tk)); for (let i = 0; i < tongue.length; i++) { tongue[i].rotation.x = [-0.55, 0.0, 0.2, 0.55, 0.6, -0.4, -1.0][i] * tk + Math.sin(t * 4 - i) * 0.08; tongue[i].rotation.y = Math.sin(t * 2.5 - i * 0.8) * 0.25; } }
      rig.position.z = chomp * 0.12;
      hurtShake(C, st.hurt || 0, t, 0.6);
    },
  };
}

const BUILD = { icehog: buildIcehog, crow: buildCrow, knight: buildKnight, fairy: buildFairy, lizard: buildLizard, mole: buildMole, mirror: buildMirror, mimic: buildMimic };
const EMPTY = {};
function countTris(o) { let n = 0; o.traverse(m => { if (m.isMesh) { const g = m.geometry; n += (g.index ? g.index.count : g.attributes.position.count) / 3; } }); return Math.round(n); }

export function createMonster(type, opts = {}) {
  const B = BUILD[type]; if (!B) throw new Error('未知的怪物種類：' + type);
  const C = makeCtx(!!opts.mobile, (opts.seed ?? 1) | 0), r = B(C), obj = C.root;
  obj.name = 'monster2-' + type;
  const self = {
    obj, type, height: r.height, radius: r.radius, tris: countTris(obj),
    update(dt, state) {
      dt = Math.min(dt || 0, 0.1); C.t += dt; C.UT.value = C.t;
      r.anim(C.t, dt, state || EMPTY);
      // 火焰永遠朝上（抵消父層的旋轉，只保留整隻怪物的朝向）
      if (C.ups.length) { obj.getWorldQuaternion(_q2); for (const f of C.ups) { f.parent.getWorldQuaternion(_q); f.quaternion.copy(_q.invert().multiply(_q2)); } }
    },
    setFlash(f) { C.U.value = clamp(f || 0, 0, 1) * 0.85; },
    setTint(el) { if (r.tint) r.tint(el); },
    dispose() { if (obj.parent) obj.parent.remove(obj); for (const m of C.mats) m.dispose(); C.mats.length = 0; },
  };
  self.update(0, EMPTY);
  return self;
}
export function disposeShared() { for (const g of GEO.values()) g.dispose(); GEO.clear(); for (const t of TEX.values()) { t.map.dispose(); t.bump.dispose(); } TEX.clear(); if (ENV) { ENV.dispose(); ENV = null; } }
