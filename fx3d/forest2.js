// fx3d/forest2.js — VR 森林（寫實黑暗奇幻風格）：陰鬱的黃昏森林，全部用程式產生（貼圖、模型都是原創）
// 用法：const F = buildForest(scene, { mobile, renderer, seed, shadows, base })   base＝寫實貼圖資料夾（預設 './assets/forest/'，相對於遊戲頁面）
//   → { root, fog, background, lights, renderer: 建議的 renderer 設定, layout, ready（Promise：照片貼圖載完，回傳換上去的組數）, update(dt, t), dispose() }
//   root 已經加進 scene；fog / background 只回傳建議值，要不要套由主程式決定（buildForest 不改 scene.fog / scene.background / renderer）。
// 佈局跟 index.html 舊的 vrBuild 一樣：玩家在原點面向 -z；路沿著 z 軸（x≈0、半寬約 2.2～3.5 公尺）；營火 (6, -7)；小木屋 (13.5, -14) 轉 -0.82；
//   路燈在 x=±3.9、z=142-14i（左右交錯）；樹離路中心 3.4 公尺以上；連機牆 z=+3、寬 44 公尺那一帶不放樹和石頭。地面全部是 y=0 的平地。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const TAU = Math.PI * 2, V3 = THREE.Vector3;
const CAMP = { x: 6, z: -7 }, CAB = { x: 13.5, z: -14, ry: -0.82, W: 5, D: 4 };
const LAMPS = Array.from({ length: 22 }, (_, i) => { const s = i % 2 ? 1 : -1; return { x: s * 3.9, z: 150 - 8 - i * 14, side: s }; });
export const FOREST2_LAYOUT = { CAMP, CAB, LAMPS, WALL: { z: 3, w: 44 }, pathHalfWidth: z => pathW(z) };
function pathW(z) { return 2.7 + Math.sin(z * 0.31) * 0.5 + Math.sin(z * 0.83 + 1) * 0.3; }   // 路的半寬（跟舊版一樣）

// ---------- 小工具 ----------
function rng(a) { a = (a >>> 0) || 1; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const clamp = (x, a, b) => x < a ? a : x > b ? b : x, lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
// 值雜訊：n(x, y, px, py) 在 x 方向每 px、y 方向每 py 重複一次 → 貼圖可以無縫重複；fbm 是幾層疊起來
function Noise(seed) {
  const r = rng(seed), perm = new Uint16Array(512), val = new Float32Array(256);
  for (let i = 0; i < 256; i++) { perm[i] = i; val[i] = r(); }
  for (let i = 255; i > 0; i--) { const j = (r() * (i + 1)) | 0, t = perm[i]; perm[i] = perm[j]; perm[j] = t; }
  for (let i = 0; i < 256; i++) perm[i + 256] = perm[i];
  const h = (x, y) => val[perm[perm[x & 255] + (y & 255)]];
  const n = (x, y, px = 256, py = 256) => { let xi = Math.floor(x), yi = Math.floor(y); const xf = x - xi, yf = y - yi; xi = ((xi % px) + px) % px; yi = ((yi % py) + py) % py; const x1 = (xi + 1) % px, y1 = (yi + 1) % py;
    const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf), a = h(xi, yi), b = h(x1, yi), c = h(xi, y1), d = h(x1, y1); return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v; };
  const fbm = (x, y, px = 256, py = 256, oct = 5, g = 0.5) => { let s = 0, a = 1, t = 0, f = 1; for (let o = 0; o < oct; o++) { s += a * n(x * f, y * f, px * f, py * f); t += a; a *= g; f *= 2; } return s / t; };
  return { n, fbm };
}

// ---------- 貼圖工具：全部在 CPU 算好 → DataTexture（共用、可重複、有 mipmap）----------
function TexKit(aniso) {
  const all = [];
  // src：一列一列從上到下（跟 canvas 一樣）；放進貼圖時上下翻過來，讓貼圖的 v=1 是 canvas 的上緣
  const tex = (src, W, H, srgb) => { const d = new Uint8Array(W * H * 4); for (let y = 0; y < H; y++) d.set(src.subarray((H - 1 - y) * W * 4, (H - y) * W * 4), y * W * 4);
    const t = new THREE.DataTexture(d, W, H, THREE.RGBAFormat); t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.anisotropy = aniso; t.needsUpdate = true; all.push(t); return t; };
  // 高度圖 → 法線貼圖（k＝凹凸強度）
  const normal = (h, W, H, k) => { const o = new Uint8ClampedArray(W * H * 4);
    for (let y = 0; y < H; y++) { const yu = ((y - 1 + H) % H) * W, yd = ((y + 1) % H) * W, yc = y * W;
      for (let x = 0; x < W; x++) { const xl = (x - 1 + W) % W, xr = (x + 1) % W, dx = h[yc + xr] - h[yc + xl], dy = h[yd + x] - h[yu + x], nx = -dx * k, ny = dy * k, l = Math.hypot(nx, ny, 1), i = (yc + x) * 4;
        o[i] = (nx / l * 0.5 + 0.5) * 255; o[i + 1] = (ny / l * 0.5 + 0.5) * 255; o[i + 2] = (1 / l * 0.5 + 0.5) * 255; o[i + 3] = 255; } }
    return tex(o, W, H, false); };
  const canvas = (W, H) => { const c = document.createElement('canvas'); c.width = W; c.height = H; return c.getContext('2d', { willReadFrequently: true }); };
  const read = (g, W, H) => g.getImageData(0, 0, W, H).data;
  const blur = (h, W, H, r) => { const t = new Float32Array(W * H), n = 2 * r + 1;   // 可重複的方塊模糊（橫、直各一次）
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { let s = 0; for (let k = -r; k <= r; k++) s += h[y * W + ((x + k + W) % W)]; t[y * W + x] = s / n; }
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { let s = 0; for (let k = -r; k <= r; k++) s += t[((y + k + H) % H) * W + x]; h[y * W + x] = s / n; } return h; };
  // 卡片貼圖（有透明）：透明的地方 rgb 補成平均色，mipmap 才不會在邊緣出現黑框
  const bleed = (d, rgb) => { for (let i = 0; i < d.length; i += 4) if (d[i + 3] < 24) { d[i] = rgb[0]; d[i + 1] = rgb[1]; d[i + 2] = rgb[2]; } return d; };
  return { all, tex, normal, canvas, read, blur, bleed };
}
// 在可重複的貼圖上畫東西：靠邊的形狀在另一邊也畫一次
const tiled = (S, x, y, m, fn) => { for (const ox of [-S, 0, S]) for (const oy of [-S, 0, S]) { const X = x + ox, Y = y + oy; if (X < -m || X > S + m || Y < -m || Y > S + m) continue; fn(X, Y); } };
const rgb = (r, g, b) => `rgb(${r | 0},${g | 0},${b | 0})`;
const leafPath = (g, x, y, len, wid, rot) => { g.save(); g.translate(x, y); g.rotate(rot); g.beginPath(); g.moveTo(-len / 2, 0); g.quadraticCurveTo(-len * 0.1, -wid, len / 2, 0); g.quadraticCurveTo(-len * 0.1, wid, -len / 2, 0); g.restore(); };

// 樹皮：直向的深裂紋、一片一片的樹皮塊、一點灰綠色地衣（u＝繞樹幹一圈、v＝往上）
function genBark(K, N, S) {
  const c = new Uint8ClampedArray(S * S * 4), h = new Float32Array(S * S);
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const u = x / S, v = y / S, i = y * S + x;
    const w = N.n(u * 4, v * 12, 4, 12) * 0.9, a = N.fbm(u * 10 + w, v * 3, 10, 3, 5), rd = 1 - Math.abs(2 * a - 1), pl = sstep(0.28, 0.62, rd), fn = N.fbm(u * 48, v * 32, 48, 32, 3), li = N.fbm(u * 3 + 7, v * 3 + 1, 3, 3, 4);
    const hh = pl * 0.75 + fn * 0.25; h[i] = hh;
    let r = lerp(52, 92, fn) * (0.78 + 0.35 * a), g = lerp(45, 80, fn) * (0.78 + 0.35 * a), b = lerp(40, 68, fn) * (0.78 + 0.35 * a);
    const k = 0.32 + 0.68 * pl; r *= k; g *= k; b *= k;
    const L = sstep(0.6, 0.74, li) * 0.55 * pl; r = lerp(r, 92, L); g = lerp(g, 100, L); b = lerp(b, 78, L);
    c[i * 4] = r; c[i * 4 + 1] = g; c[i * 4 + 2] = b; c[i * 4 + 3] = 255; }
  return { map: K.tex(c, S, S, true), nrm: K.normal(h, S, S, 3.2 * S / 512) };
}
// 地面：深色泥土＋落葉（枯黃、鐵鏽色、深褐）＋小碎石＋細枝＋一片片青苔（一格＝3.5 公尺）
function genGround(K, N, R, S) {
  const g = K.canvas(S, S), gh = K.canvas(S, S), im = g.createImageData(S, S), ih = gh.createImageData(S, S);
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const u = x / S, v = y / S, i = (y * S + x) * 4;
    const a = N.fbm(u * 8, v * 8, 8, 8, 6), m = N.fbm(u * 2 + 11, v * 2 + 3, 2, 2, 5), wt = N.fbm(u * 3 + 5, v * 3 + 9, 3, 3, 4);
    let r = lerp(30, 66, a), gg = lerp(24, 52, a), b = lerp(18, 38, a); const M = sstep(0.56, 0.72, m) * 0.85; r = lerp(r, 42, M); gg = lerp(gg, 56, M); b = lerp(b, 26, M);
    const Wt = sstep(0.42, 0.3, wt) * 0.4; r *= 1 - Wt; gg *= 1 - Wt; b *= 1 - Wt * 0.7;
    im.data[i] = r; im.data[i + 1] = gg; im.data[i + 2] = b; im.data[i + 3] = 255; const hv = a * 110 + 20; ih.data[i] = ih.data[i + 1] = ih.data[i + 2] = hv; ih.data[i + 3] = 255; }
  g.putImageData(im, 0, 0); gh.putImageData(ih, 0, 0);
  const sc = S / 1024, nL = 2200, LC = [[92, 58, 30], [110, 78, 38], [70, 44, 26], [58, 42, 30], [120, 92, 50], [84, 40, 24], [64, 60, 36]];
  for (let k = 0; k < 160; k++) { const x = R() * S, y = R() * S, len = (40 + R() * 80) * sc, a = R() * TAU, wd = (2 + R() * 2.5) * sc, c = 34 + R() * 20;   // 細枝
    tiled(S, x, y, len, (X, Y) => { for (const [G, col, lw] of [[g, rgb(c * 1.25, c, c * 0.75), wd], [gh, 'rgb(190,190,190)', wd]]) { G.strokeStyle = col; G.lineWidth = lw; G.lineCap = 'round'; G.beginPath(); G.moveTo(X, Y); G.quadraticCurveTo(X + Math.cos(a + 0.3) * len * 0.5, Y + Math.sin(a + 0.3) * len * 0.5, X + Math.cos(a) * len, Y + Math.sin(a) * len); G.stroke(); } }); }
  for (let k = 0; k < nL; k++) { const x = R() * S, y = R() * S, len = (14 + R() * 26) * sc, wid = len * (0.25 + R() * 0.2), rot = R() * TAU, L = LC[(R() * LC.length) | 0], br = 0.55 + R() * 0.55, hv = 120 + (k / nL) * 110;   // 落葉：後畫的比較高
    tiled(S, x, y, len, (X, Y) => { leafPath(g, X, Y, len, wid, rot); g.fillStyle = rgb(L[0] * br, L[1] * br, L[2] * br); g.fill(); leafPath(gh, X, Y, len, wid, rot); gh.fillStyle = rgb(hv, hv, hv); gh.fill();
      g.strokeStyle = rgb(L[0] * br * 0.6, L[1] * br * 0.6, L[2] * br * 0.6); g.lineWidth = Math.max(1, 1.2 * sc); g.beginPath(); g.moveTo(X - Math.cos(rot) * len * 0.45, Y - Math.sin(rot) * len * 0.45); g.lineTo(X + Math.cos(rot) * len * 0.45, Y + Math.sin(rot) * len * 0.45); g.stroke(); }); }
  for (let k = 0; k < 420; k++) { const x = R() * S, y = R() * S, r0 = (2 + R() * 6) * sc + 0.8, c = 62 + R() * 50, rot = R() * TAU;   // 小碎石
    tiled(S, x, y, r0 * 2, (X, Y) => { g.fillStyle = rgb(c, c * 0.97, c * 0.92); g.beginPath(); g.ellipse(X, Y, r0, r0 * 0.75, rot, 0, TAU); g.fill();
      const gr = gh.createRadialGradient(X, Y, 0, X, Y, r0); gr.addColorStop(0, 'rgb(255,255,255)'); gr.addColorStop(1, 'rgb(150,150,150)'); gh.fillStyle = gr; gh.beginPath(); gh.ellipse(X, Y, r0, r0 * 0.75, rot, 0, TAU); gh.fill(); }); }
  const d = K.read(g, S, S), hd = K.read(gh, S, S), h = new Float32Array(S * S);
  for (let i = 0; i < S * S; i++) { h[i] = hd[i * 4] / 255; const ao = 0.62 + 0.5 * h[i]; d[i * 4] *= ao; d[i * 4 + 1] *= ao; d[i * 4 + 2] *= ao; }
  return { map: K.tex(d, S, S, true), nrm: K.normal(K.blur(h, S, S, 1), S, S, 2.2 * S / 512) };
}
// 路：壓實的泥土＋嵌在土裡的扁石板＋碎石，低窪處比較濕、比較暗（一格＝3 公尺）
function genPath(K, N, R, S) {
  const g = K.canvas(S, S), gh = K.canvas(S, S), im = g.createImageData(S, S), ih = gh.createImageData(S, S);
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const u = x / S, v = y / S, i = (y * S + x) * 4, a = N.fbm(u * 6, v * 6, 6, 6, 6), f = N.n(u * 160, v * 160, 160, 160), wt = N.fbm(u * 2 + 3, v * 2 + 7, 2, 2, 5);
    let r = lerp(50, 82, a) + (f - 0.5) * 18, gg = lerp(42, 70, a) + (f - 0.5) * 16, b = lerp(34, 56, a) + (f - 0.5) * 14; const W = sstep(0.4, 0.28, wt) * 0.45; r *= 1 - W; gg *= 1 - W; b *= 1 - W * 0.6;
    im.data[i] = r; im.data[i + 1] = gg; im.data[i + 2] = b; im.data[i + 3] = 255; const hv = 60 + a * 60 + f * 20; ih.data[i] = ih.data[i + 1] = ih.data[i + 2] = hv; ih.data[i + 3] = 255; }
  g.putImageData(im, 0, 0); gh.putImageData(ih, 0, 0);
  const sc = S / 512;
  for (let k = 0; k < 26; k++) { const x = R() * S, y = R() * S, rr = (26 + R() * 34) * sc, n = 7 + ((R() * 4) | 0), pts = [], c = 78 + R() * 40, rot = R() * TAU;   // 石板：不規則多邊形
    for (let j = 0; j < n; j++) { const a = rot + j / n * TAU, q = rr * (0.7 + R() * 0.35); pts.push([Math.cos(a) * q, Math.sin(a) * q * 0.8]); }
    tiled(S, x, y, rr * 1.2, (X, Y) => { for (const [G, col] of [[g, rgb(c, c * 0.96, c * 0.9)], [gh, 'rgb(215,215,215)']]) { G.fillStyle = col; G.beginPath(); pts.forEach(([px, py], j) => j ? G.lineTo(X + px, Y + py) : G.moveTo(X + px, Y + py)); G.closePath(); G.fill(); } }); }
  for (let k = 0; k < 500; k++) { const x = R() * S, y = R() * S, r0 = (1.5 + R() * 4) * sc + 0.6, c = 70 + R() * 55;
    tiled(S, x, y, r0 * 2, (X, Y) => { g.fillStyle = rgb(c, c * 0.95, c * 0.88); g.beginPath(); g.arc(X, Y, r0, 0, TAU); g.fill(); gh.fillStyle = 'rgb(200,200,200)'; gh.beginPath(); gh.arc(X, Y, r0, 0, TAU); gh.fill(); }); }
  const d = K.read(g, S, S), hd = K.read(gh, S, S), h = new Float32Array(S * S);
  for (let i = 0; i < S * S; i++) h[i] = hd[i * 4] / 255; K.blur(h, S, S, Math.max(1, Math.round(2 * sc)));
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const i = y * S + x, n = N.fbm(x / S * 24, y / S * 24, 24, 24, 3); h[i] += (n - 0.5) * 0.12; const ao = 0.7 + 0.42 * h[i], st = h[i] > 0.62 ? (n - 0.5) * 0.35 : 0;
    d[i * 4] *= ao + st; d[i * 4 + 1] *= ao + st; d[i * 4 + 2] *= ao + st; }
  return { map: K.tex(d, S, S, true), nrm: K.normal(h, S, S, 3.0 * S / 512) };
}
// 岩石：灰色、有層理和裂縫、淡黃綠的地衣斑點
function genRock(K, N, S) {
  const c = new Uint8ClampedArray(S * S * 4), h = new Float32Array(S * S);
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const u = x / S, v = y / S, i = y * S + x;
    const a = N.fbm(u * 6, v * 6, 6, 6, 6), st = N.fbm(u * 2, v * 14, 2, 14, 4), cr = 1 - Math.abs(2 * N.fbm(u * 5 + 3, v * 5 + 1, 5, 5, 5) - 1), li = N.fbm(u * 10 + 9, v * 10, 10, 10, 4), dk = N.fbm(u * 4 + 1, v * 4 + 9, 4, 4, 4);
    const crack = sstep(0.93, 0.985, cr); h[i] = a * 0.7 + st * 0.3 - crack * 0.35;
    let base = lerp(72, 118, a) * (0.85 + 0.25 * st); let r = base, g = base * 0.98, b = base * 0.95;
    const D = sstep(0.58, 0.7, dk) * 0.45; r *= 1 - D; g *= 1 - D; b *= 1 - D * 0.9;
    const L = sstep(0.66, 0.74, li); r = lerp(r, 126, L * 0.7); g = lerp(g, 124, L * 0.7); b = lerp(b, 84, L * 0.7);
    r *= 1 - crack * 0.6; g *= 1 - crack * 0.6; b *= 1 - crack * 0.6; c[i * 4] = r; c[i * 4 + 1] = g; c[i * 4 + 2] = b; c[i * 4 + 3] = 255; }
  return { map: K.tex(c, S, S, true), nrm: K.normal(h, S, S, 3.5 * S / 512) };
}
// 木板牆：橫向重疊的木板（上緣被上一片壓住比較暗）、木紋、接縫、釘子、風化的灰褐色（一格＝1.6 公尺、8 片）
function genPlanks(K, N, R, S) {
  const c = new Uint8ClampedArray(S * S * 4), h = new Float32Array(S * S), NB = 8, bh = S / NB, seam = [], tone = [];
  for (let b = 0; b < NB; b++) { seam.push(R() * S); tone.push(R()); }
  for (let y = 0; y < S; y++) { const b = Math.floor(y / bh), ly = (y - b * bh) / bh;
    for (let x = 0; x < S; x++) { const u = x / S, v = y / S, i = y * S + x;
      const gr = N.fbm(u * 2 + b * 0.37, v * 48, 2, 48, 5), st = N.n(u * 8, v * 192, 8, 192), we = N.fbm(u * 3 + 4, v * 3, 3, 3, 4), kn = N.n(u * 12 + b * 5, v * 24, 12, 24);
      let r = lerp(66, 104, tone[b]), g = lerp(52, 84, tone[b]), bb = lerp(40, 64, tone[b]); const Wt = sstep(0.45, 0.7, we) * 0.5; r = lerp(r, 96, Wt); g = lerp(g, 92, Wt); bb = lerp(bb, 84, Wt);
      const k = (0.7 + 0.42 * gr) * (0.88 + 0.2 * st) * (0.62 + 0.38 * sstep(0, 0.3, ly)) * (kn > 0.86 ? 0.6 : 1); r *= k; g *= k; bb *= k;
      let hh = 0.35 + 0.5 * ly + gr * 0.12; const sd = Math.min(Math.abs(x - seam[b]), S - Math.abs(x - seam[b]));
      if (ly > 0.93 || sd < 1.6 * S / 512) { r *= 0.3; g *= 0.3; bb *= 0.3; hh = 0.05; }
      else if (Math.abs(sd - 7 * S / 512) < 1.6 * S / 512 && Math.abs(ly - 0.55) < 0.06) { r = g = bb = 30; hh = 0.9; }
      h[i] = hh; c[i * 4] = r; c[i * 4 + 1] = g; c[i * 4 + 2] = bb; c[i * 4 + 3] = 255; } }
  return { map: K.tex(c, S, S, true), nrm: K.normal(h, S, S, 2.4 * S / 512) };
}
// 石頭砌的牆基／煙囪：一排一排大小不一的石塊、深色灰泥縫（一格＝1.5 公尺）
function genMasonry(K, N, R, S) {
  const g = K.canvas(S, S), gh = K.canvas(S, S); g.fillStyle = rgb(38, 35, 31); g.fillRect(0, 0, S, S); gh.fillStyle = 'rgb(30,30,30)'; gh.fillRect(0, 0, S, S);
  const rows = []; let sum = 0; while (sum < S) { const hh = S * (0.1 + R() * 0.08); rows.push(hh); sum += hh; } const ks = S / sum; let y0 = 0; const gap = 3.5 * S / 512;
  for (const rh0 of rows) { const rh = rh0 * ks; let x = R() * S * 0.2; const x0 = x;
    while (x < x0 + S - S * 0.05) { let w = S * (0.12 + R() * 0.16); if (x + w > x0 + S - S * 0.06) w = x0 + S - x; const c = 70 + R() * 45, t = R(), j = () => (R() - 0.5) * gap * 1.6;
      const pts = [[x + gap + j(), y0 + gap + j()], [x + w - gap + j(), y0 + gap + j()], [x + w - gap + j(), y0 + rh - gap + j()], [x + gap + j(), y0 + rh - gap + j()]];
      for (const ox of [-S, 0, S]) for (const oy of [-S, 0, S]) for (const [G, col] of [[g, rgb(c * (0.95 + t * 0.1), c * 0.95, c * (0.86 + t * 0.06))], [gh, 'rgb(220,220,220)']]) {
        G.fillStyle = col; G.beginPath(); G.moveTo(pts[0][0] + ox, pts[0][1] + oy); for (let k = 1; k < 4; k++) G.lineTo(pts[k][0] + ox, pts[k][1] + oy); G.closePath(); G.fill(); }
      x += w; }
    y0 += rh; }
  const d = K.read(g, S, S), hd = K.read(gh, S, S), h = new Float32Array(S * S);
  for (let i = 0; i < S * S; i++) h[i] = hd[i * 4] / 255; K.blur(h, S, S, Math.max(1, Math.round(3 * S / 512)));
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const i = y * S + x, n = N.fbm(x / S * 12, y / S * 12, 12, 12, 5), m = N.fbm(x / S * 3 + 5, y / S * 3, 3, 3, 4); h[i] += (n - 0.5) * 0.25;
    const k = (0.7 + 0.55 * n) * (0.72 + 0.32 * h[i]), M = sstep(0.62, 0.75, m) * 0.6; d[i * 4] = lerp(d[i * 4] * k, 48, M); d[i * 4 + 1] = lerp(d[i * 4 + 1] * k, 60, M); d[i * 4 + 2] = lerp(d[i * 4 + 2] * k, 32, M); }
  return { map: K.tex(d, S, S, true), nrm: K.normal(h, S, S, 3.2 * S / 512) };
}
// 屋頂：一排一排交錯的木瓦，風化發黑、長了青苔（一格＝1.2 公尺、10 排）
function genShingles(K, N, R, S) {
  const c = new Uint8ClampedArray(S * S * 4), h = new Float32Array(S * S), NR = 10, rh = S / NR, cuts = [];
  for (let r = 0; r < NR; r++) { const a = []; let x = R() * 30; while (x < S) { a.push(x); x += S * (0.06 + R() * 0.06); } cuts.push(a); }
  for (let y = 0; y < S; y++) { const r = Math.floor(y / rh), ly = (y - r * rh) / rh, cs = cuts[r];
    for (let x = 0; x < S; x++) { const u = x / S, v = y / S, i = y * S + x; let k = 0; while (k < cs.length - 1 && cs[k + 1] <= x) k++; const dx = Math.min(Math.abs(x - cs[k]), k + 1 < cs.length ? Math.abs(cs[k + 1] - x) : 99, Math.abs(S - x + cs[0]));
      const gr = N.fbm(u * 3 + r * 0.7, v * 40, 3, 40, 4), m = N.fbm(u * 3 + 2, v * 3 + 8, 3, 3, 5), t = N.n(k * 3.7 + r * 11.3, 0.5);
      let rr = lerp(50, 82, t) * (0.75 + 0.35 * gr), gg = lerp(42, 70, t) * (0.75 + 0.35 * gr), bb = lerp(36, 58, t) * (0.75 + 0.35 * gr);
      const M = sstep(0.55, 0.72, m) * 0.75; rr = lerp(rr, 52, M); gg = lerp(gg, 66, M); bb = lerp(bb, 34, M);
      let hh = 0.3 + 0.6 * ly; const ao = 0.55 + 0.45 * sstep(0, 0.35, ly); rr *= ao; gg *= ao; bb *= ao;
      if (dx < 2 * S / 512 || ly > 0.95) { rr *= 0.3; gg *= 0.3; bb *= 0.3; hh = 0.1; }
      h[i] = hh + gr * 0.1; c[i * 4] = rr; c[i * 4 + 1] = gg; c[i * 4 + 2] = bb; c[i * 4 + 3] = 255; } }
  return { map: K.tex(c, S, S, true), nrm: K.normal(h, S, S, 2.6 * S / 512) };
}
// 針葉樹枝（有透明）：中間一根枝、兩邊一層層小枝、上面密密的短針葉；下緣＝靠樹幹、上緣＝枝尖
function genNeedles(K, R, S) {
  const g = K.canvas(S, S); g.lineCap = 'round'; const base = S * 0.99, tip = S * 0.03, P = t => [S / 2 + Math.sin(t * 3) * S * 0.015, base - (base - tip) * t];
  const nc = t => { const k = 0.8 + R() * 0.45; return t > 0.78 && R() < 0.6 ? rgb(66 * k, 90 * k, 56 * k) : rgb((26 + R() * 18) * k, (44 + R() * 26) * k, (34 + R() * 18) * k); };
  const twig = (x0, y0, ang, len, t0) => { const st = Math.max(5, len / (S * 0.009)), ca = Math.cos(ang), sa = Math.sin(ang);
    g.strokeStyle = rgb(46, 34, 24); g.lineWidth = S * 0.006; g.beginPath(); g.moveTo(x0, y0); g.lineTo(x0 + ca * len, y0 + sa * len); g.stroke();
    for (let s = 0; s < st; s++) { const t = s / st, px = x0 + ca * len * t, py = y0 + sa * len * t, nl = S * (0.03 + 0.02 * R()) * (1 - t * 0.45);
      for (const sd of [-1, 1]) { const na = ang + sd * (0.85 + R() * 0.4); g.strokeStyle = nc(Math.max(t, t0)); g.lineWidth = S * (0.0035 + R() * 0.002); g.beginPath(); g.moveTo(px, py); g.lineTo(px + Math.cos(na) * nl, py + Math.sin(na) * nl); g.stroke(); } } };
  for (let k = 0; k < 14; k++) { const t = 0.05 + k * 0.066, [x, y] = P(t); for (const sd of [-1, 1]) twig(x, y, -Math.PI / 2 + sd * (0.72 + R() * 0.28), S * 0.42 * (1 - t * 0.78) * (0.8 + R() * 0.3), t); }
  const [x0, y0] = P(0); twig(x0, y0, -Math.PI / 2, base - tip, 0);
  return K.tex(K.bleed(K.read(g, S, S), [32, 50, 38]), S, S, true);
}
// 闊葉樹的一叢葉子（有透明）：一團卵形葉，裡面暗、外面亮，少數枯黃
function genLeaves(K, R, S) {
  const g = K.canvas(S, S), cx = S / 2, cy = S * 0.5, rm = S * 0.42; g.lineCap = 'round';
  g.strokeStyle = rgb(44, 34, 26); for (let k = 0; k < 7; k++) { g.lineWidth = S * 0.008; g.beginPath(); g.moveTo(cx, S); g.quadraticCurveTo(cx + (R() - 0.5) * S * 0.2, cy + S * 0.2, cx + (R() - 0.5) * S * 0.7, cy + (R() - 0.5) * S * 0.6); g.stroke(); }
  const L = []; for (let k = 0; k < 190; k++) { const a = R() * TAU, d = Math.sqrt(R()) * rm; L.push({ x: cx + Math.cos(a) * d, y: cy + Math.sin(a) * d * 0.92, a, d }); } L.sort((p, q) => p.d - q.d);
  for (const p of L) { const len = S * (0.075 + R() * 0.045), k = 0.55 + 0.6 * p.d / rm + (R() - 0.5) * 0.2, rot = p.a + (R() - 0.5) * 1.4, au = R() < 0.1;
    leafPath(g, p.x, p.y, len, len * 0.42, rot); g.fillStyle = au ? rgb(98 * k, 72 * k, 30 * k) : rgb((34 + R() * 14) * k, (50 + R() * 20) * k, (22 + R() * 10) * k); g.fill();
    g.strokeStyle = rgb(20 * k, 28 * k, 14 * k); g.lineWidth = S * 0.0025; g.beginPath(); g.moveTo(p.x - Math.cos(rot) * len * 0.45, p.y - Math.sin(rot) * len * 0.45); g.lineTo(p.x + Math.cos(rot) * len * 0.4, p.y + Math.sin(rot) * len * 0.4); g.stroke(); }
  return K.tex(K.bleed(K.read(g, S, S), [36, 50, 24]), S, S, true);
}
// 草（有透明）：一叢細長彎曲的草葉，根部深綠、葉尖枯黃
function genGrass(K, R, S) {
  const g = K.canvas(S, S);
  for (let b = 0; b < 140; b++) { const x0 = S * (0.08 + 0.84 * R()), h = S * (0.3 + 0.66 * R()), lean = (R() - 0.5) * S * 0.42, w = S * (0.005 + 0.007 * R()), dry = R() < 0.22, k = 0.8 + R() * 0.4;
    const gr = g.createLinearGradient(0, S, 0, S - h); gr.addColorStop(0, rgb(16, 22, 10)); gr.addColorStop(0.4, rgb(40 * k, 56 * k, 24 * k)); gr.addColorStop(1, dry ? rgb(112 * k, 100 * k, 56 * k) : rgb(76 * k, 94 * k, 42 * k)); g.fillStyle = gr;
    g.beginPath(); g.moveTo(x0 - w, S); g.quadraticCurveTo(x0 - w * 0.4 + lean * 0.25, S - h * 0.6, x0 + lean, S - h); g.quadraticCurveTo(x0 + w * 0.4 + lean * 0.25, S - h * 0.6, x0 + w, S); g.closePath(); g.fill(); }
  return K.tex(K.bleed(K.read(g, S, S), [48, 60, 28]), S, S, true);
}
// 蕨類葉（有透明）：中軸＋兩排羽狀小葉，越往尖端越短
function genFern(K, R, S) {
  const g = K.canvas(S, S); g.lineCap = 'round'; const P = t => [S / 2 + Math.sin(t * 2.4) * S * 0.04, S * (0.99 - 0.95 * t)];
  g.strokeStyle = rgb(48, 58, 26); g.lineWidth = S * 0.012; g.beginPath(); for (let t = 0; t <= 1.0001; t += 0.05) { const [x, y] = P(t); t ? g.lineTo(x, y) : g.moveTo(x, y); } g.stroke();
  for (let i = 0; i < 22; i++) { const t = 0.05 + i * 0.043, [x, y] = P(t), L = S * 0.42 * Math.sin(Math.PI * (0.12 + t * 0.85)) * (1 - t * 0.45);
    for (const sd of [-1, 1]) { const a = -Math.PI / 2 + sd * (1.15 - t * 0.35), k = 0.75 + R() * 0.45; leafPath(g, x + Math.cos(a) * L / 2, y + Math.sin(a) * L / 2, L, L * 0.22, a);
      g.fillStyle = rgb((36 + R() * 14) * k, (62 + R() * 22) * k, (28 + R() * 10) * k); g.fill(); } }
  return K.tex(K.bleed(K.read(g, S, S), [40, 64, 30]), S, S, true);
}
// 圓形的柔和透明圖（腳下的接觸陰影、林間空地的邊）
function genRadial(K, S) { const c = new Uint8ClampedArray(S * S * 4); for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const dx = (x + 0.5) / S * 2 - 1, dy = (y + 0.5) / S * 2 - 1, r = Math.hypot(dx, dy), a = r >= 1 ? 0 : Math.pow(1 - r * r, 1.6), i = (y * S + x) * 4; c[i] = c[i + 1] = c[i + 2] = 255; c[i + 3] = a * 255; }
  const t = K.tex(c, S, S, false); t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; return t; }
// 天空（等距柱狀投影，跟 SphereGeometry 的 uv 對齊）：上面深藍黑、地平線灰紫、太陽那一邊一抹暗橘的餘暉、被夕陽從下面照亮的雲
function genSky(K, N, W, H, sun) {
  const d = new Uint8ClampedArray(W * H * 4), Z = [9, 12, 22], M = [28, 33, 50], HZ = [70, 66, 78], G1 = [232, 112, 52], G2 = [255, 200, 132], CD = [26, 27, 38], CL = [196, 98, 54];
  for (let py = 0; py < H; py++) { const th = (py + 0.5) / H * Math.PI, y = Math.cos(th), s = Math.sin(th), e = Math.max(0, y), t1 = sstep(0, 0.3, e), t2 = sstep(0.2, 0.95, e), hb = Math.exp(-e * 7);
    for (let px = 0; px < W; px++) { const ph = (px + 0.5) / W * TAU, x = -Math.cos(ph) * s, z = Math.sin(ph) * s, sd = Math.max(0, x * sun.x + y * sun.y + z * sun.z), i = (py * W + px) * 4;
      const g1 = Math.pow(sd, 3) * 0.5 * hb + Math.pow(sd, 14) * 0.45, g2 = Math.pow(sd, 120) * 1.1 + Math.pow(sd, 36) * 0.3 * hb, out = [0, 0, 0];
      for (let k = 0; k < 3; k++) out[k] = lerp(lerp(HZ[k], M[k], t1), Z[k], t2) + G1[k] * g1 + G2[k] * g2;
      if (y > 0.004) { const q = 1 / (y + 0.09), cu = x * q * 0.8, cv = z * q * 0.8; let dn = N.fbm(cu + 40, cv + 40, 256, 256, 5), dn2 = N.fbm(cu * 3 + 9, cv * 3 + 2, 256, 256, 3);
        dn = sstep(0.45, 0.7, dn * 0.85 + dn2 * 0.15) * sstep(0.004, 0.1, y) * (1 - 0.75 * sstep(0.45, 1.0, y));
        const lit = Math.pow(sd, 2.2) * (0.3 + 0.7 * hb) * (1.15 - dn * 0.5);
        for (let k = 0; k < 3; k++) out[k] = lerp(out[k], lerp(CD[k], CL[k], clamp(lit, 0, 1)), dn * 0.93); }
      d[i] = out[0]; d[i + 1] = out[1]; d[i + 2] = out[2]; d[i + 3] = 255; } }
  const t = K.tex(d, W, H, true); t.wrapT = THREE.ClampToEdgeWrapping; return t;
}

// ---------- 幾何工具 ----------
// 自己組幾何：一個一個頂點（位置、法線、uv、顏色）加進去
class GB { constructor() { this.p = []; this.n = []; this.u = []; this.c = []; this.i = []; }
  v(p, n, u, v, c) { this.p.push(p.x, p.y, p.z); this.n.push(n.x, n.y, n.z); this.u.push(u, v); if (typeof c === 'number') this.c.push(c, c, c); else this.c.push(c[0], c[1], c[2]); return this.p.length / 3 - 1; }
  quad(a, b, c, d) { this.i.push(a, b, c, a, c, d); }
  geo() { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(this.p, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(this.n, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(this.u, 2)); g.setAttribute('color', new THREE.Float32BufferAttribute(this.c, 3)); g.setIndex(this.i); return g; } }
// 合併幾何（位置、法線、uv、顏色；沒有顏色的當白色）→ 一個模型一次畫完
function merge(list) {
  let nv = 0, ni = 0; for (const g of list) { nv += g.attributes.position.count; ni += g.index ? g.index.count : g.attributes.position.count; }
  const P = new Float32Array(nv * 3), Nn = new Float32Array(nv * 3), U = new Float32Array(nv * 2), C = new Float32Array(nv * 3).fill(1), I = new Uint32Array(ni); let vo = 0, io = 0;
  for (const g of list) { const n = g.attributes.position.count, A = g.attributes; P.set(A.position.array, vo * 3); if (A.normal) Nn.set(A.normal.array, vo * 3); if (A.uv) U.set(A.uv.array, vo * 2); if (A.color) C.set(A.color.array, vo * 3);
    if (g.index) { const a = g.index.array; for (let i = 0; i < a.length; i++) I[io + i] = a[i] + vo; io += a.length; } else { for (let i = 0; i < n; i++) I[io + i] = vo + i; io += n; }
    vo += n; g.dispose(); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(Nn, 3)); g.setAttribute('uv', new THREE.BufferAttribute(U, 2)); g.setAttribute('color', new THREE.BufferAttribute(C, 3)); g.setIndex(new THREE.BufferAttribute(I, 1)); return g;
}
const paint = (g, fn) => { const P = g.attributes.position, Nn = g.attributes.normal, c = new Float32Array(P.count * 3); for (let i = 0; i < P.count; i++) { const o = fn(P.getX(i), P.getY(i), P.getZ(i), Nn ? Nn.getX(i) : 0, Nn ? Nn.getY(i) : 1, Nn ? Nn.getZ(i) : 0); c[i * 3] = o[0]; c[i * 3 + 1] = o[1]; c[i * 3 + 2] = o[2]; } g.setAttribute('color', new THREE.BufferAttribute(c, 3)); return g; };
const scaleUV = (g, su, sv) => { const U = g.attributes.uv; for (let i = 0; i < U.count; i++) U.setXY(i, U.getX(i) * su, U.getY(i) * sv); return g; };
// 方塊，uv 照實際尺寸（每 tile 公尺重複一次），可以交換 uv 的方向
function boxU(w, h, d, tile, x = 0, y = 0, z = 0, swap = false) { const g = new THREE.BoxGeometry(w, h, d), U = g.attributes.uv, dm = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]];
  for (let f = 0; f < 6; f++) for (let k = 0; k < 4; k++) { const i = f * 4 + k, a = U.getX(i) * dm[f][0] / tile, b = U.getY(i) * dm[f][1] / tile; swap ? U.setXY(i, b, a) : U.setXY(i, a, b); }
  return g.translate(x, y, z); }
// 樹枝／樹幹的一段：從 p0 到 p1 的圓錐台
function limb(p0, p1, r0, r1, sides, vRep = 2.5) { const d = new V3().subVectors(p1, p0), L = d.length(), g = new THREE.CylinderGeometry(r1, r0, L, sides, 1, true); g.translate(0, L / 2, 0);
  g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new V3(0, 1, 0), d.normalize())); g.translate(p0.x, p0.y, p0.z); return scaleUV(g, 1, L / vRep); }
function trunkGeo(rb, rt, h, sides, hs, flare) { const g = new THREE.CylinderGeometry(rt, rb, h, sides, hs, true); g.translate(0, h / 2, 0); const P = g.attributes.position;
  for (let i = 0; i < P.count; i++) { const y = P.getY(i); if (y < 0.9) { const k = 1 + (0.9 - y) / 0.9 * flare; P.setX(i, P.getX(i) * k); P.setZ(i, P.getZ(i) * k); } }
  scaleUV(g, 2, h / 2.5); return paint(g, (x, y) => { const a = 0.62 + 0.38 * sstep(0, 2.2, y); return [a, a, a]; }); }
// 用位置把重複的頂點找出來，法線取平均（石頭表面變平滑）
function smoothNormals(g) { const P = g.attributes.position, Nn = g.attributes.normal, map = new Map();
  for (let i = 0; i < P.count; i++) { const k = `${P.getX(i).toFixed(4)},${P.getY(i).toFixed(4)},${P.getZ(i).toFixed(4)}`; let a = map.get(k); if (!a) map.set(k, a = [0, 0, 0, []]); a[0] += Nn.getX(i); a[1] += Nn.getY(i); a[2] += Nn.getZ(i); a[3].push(i); }
  for (const a of map.values()) { const l = Math.hypot(a[0], a[1], a[2]) || 1; for (const i of a[3]) Nn.setXYZ(i, a[0] / l, a[1] / l, a[2] / l); } return g; }

// 雲杉（深色針葉樹）：有樹皮的樹幹＋一輪一輪下垂的針葉卡片（每根枝兩片交叉），下面的枝長、上面的短
function spruceGeo(R, H, nW) {
  const b = new GB(), y0 = H * 0.17, top = H * 0.97, S = new V3(), D = new V3(), Up = new V3(), Bp = new V3(), T = new V3(), q = new V3(), nn = new V3();
  for (let i = 0; i < nW; i++) { const t = i / (nW - 1), y = y0 + (top - y0 - 0.5) * Math.pow(t, 0.85), nb = t > 0.75 ? 4 : 5;
    for (let j = 0; j < nb; j++) { const a = i * 2.4 + j * TAU / nb + (R() - 0.5) * 0.6, L = (0.45 + 2.6 * Math.pow(1 - t, 1.05)) * (0.82 + R() * 0.3), dr = 0.2 + 0.42 * (1 - t) + R() * 0.12, Wd = L * (0.78 + R() * 0.14);
      const ca = Math.cos(a), sa = Math.sin(a), cd = Math.cos(dr), sd = Math.sin(dr), rb = 0.1 * (1 - t) + 0.03;
      D.set(ca * cd, -sd, sa * cd); S.set(-sa, 0, ca); Up.set(sd * ca, cd, sd * sa); Bp.set(ca * rb, y + (R() - 0.5) * 0.15, sa * rb); T.copy(Bp).addScaledVector(D, L);
      nn.set(ca * 0.8, 0.55, sa * 0.8).normalize(); const a0 = (0.32 + 0.2 * t), a1 = (0.72 + 0.32 * t);
      for (const [ax, w] of [[S, Wd / 2], [Up, Wd * 0.3]]) { const v0 = b.v(q.copy(Bp).addScaledVector(ax, -w), nn, 0, 0, a0), v1 = b.v(q.copy(Bp).addScaledVector(ax, w), nn, 1, 0, a0), v2 = b.v(q.copy(T).addScaledVector(ax, w), nn, 1, 1, a1), v3 = b.v(q.copy(T).addScaledVector(ax, -w), nn, 0, 1, a1); b.quad(v0, v1, v2, v3); } } }
  for (const a of [0, Math.PI / 2]) { S.set(Math.cos(a), 0, Math.sin(a)); nn.set(0, 1, 0); const yb = top - 1.0, w = 0.38;   // 樹梢
    const v0 = b.v(new V3(-S.x * w, yb, -S.z * w), nn, 0, 0, 0.8), v1 = b.v(new V3(S.x * w, yb, S.z * w), nn, 1, 0, 0.8), v2 = b.v(new V3(S.x * w, top + 0.4, S.z * w), nn, 1, 1, 1), v3 = b.v(new V3(-S.x * w, top + 0.4, -S.z * w), nn, 0, 1, 1); b.quad(v0, v1, v2, v3); }
  return { trunk: trunkGeo(0.27, 0.03, top, 8, 3, 0.55), crown: b.geo() };
}
// 闊葉樹（橡樹類）：粗樹幹分出四根大枝，枝頭和樹冠裡有一叢一叢的葉片卡片；法線從樹冠中心往外（光照比較柔）
function oakGeo(R, nC) {
  const H = 4.0, parts = [trunkGeo(0.36, 0.22, H, 8, 2, 0.6)], C = new V3(0, 6.1, 0), ends = [];
  for (let k = 0; k < 4; k++) { const a = k * TAU / 4 + (R() - 0.5) * 0.8, up = 0.55 + R() * 0.35, L = 2.4 + R() * 0.8, p0 = new V3(0, H - 0.6 - R() * 0.6, 0), p1 = p0.clone().add(new V3(Math.cos(a) * Math.sin(up) * L, Math.cos(up) * L, Math.sin(a) * Math.sin(up) * L));
    parts.push(paint(limb(p0, p1, 0.17, 0.07, 6), (x, y) => { const s = 0.5 + 0.5 * sstep(2, 6, y); return [s, s, s]; })); ends.push(p1); }
  const b = new GB(), q = new V3(), t1 = new V3(), t2 = new V3(), n = new V3(), nn = new V3(), pts = ends.slice();
  while (pts.length < nC) { const a = R() * TAU, r = Math.sqrt(R()); pts.push(new V3(C.x + Math.cos(a) * r * 2.5, C.y + (R() - 0.35) * 2.6, C.z + Math.sin(a) * r * 2.5)); }
  for (const p of pts) for (let k = 0; k < 3; k++) { const s = 1.7 + R() * 0.8; n.set(R() - 0.5, R() - 0.3, R() - 0.5).normalize(); t1.crossVectors(n, Math.abs(n.y) > 0.9 ? new V3(1, 0, 0) : new V3(0, 1, 0)).normalize(); t2.crossVectors(n, t1);
    const ang = R() * TAU, c1 = t1.clone().multiplyScalar(Math.cos(ang)).addScaledVector(t2, Math.sin(ang)), c2 = new V3().crossVectors(n, c1), cx = p.x + (R() - 0.5) * 0.6, cy = p.y + (R() - 0.5) * 0.5, cz = p.z + (R() - 0.5) * 0.6, ids = [];
    for (const [u, v] of [[0, 0], [1, 0], [1, 1], [0, 1]]) { q.set(cx, cy, cz).addScaledVector(c1, (u - 0.5) * s).addScaledVector(c2, (v - 0.5) * s); nn.subVectors(q, C).add(new V3(0, 1.2, 0)).normalize();
      const ao = clamp(0.42 + 0.5 * sstep(C.y - 2.5, C.y + 2.2, q.y) + 0.2 * clamp(q.distanceTo(C) / 3, 0, 1), 0.3, 1.1); ids.push(b.v(q, nn, u, v, ao)); }
    b.quad(ids[0], ids[1], ids[2], ids[3]); }
  return { trunk: merge(parts), crown: b.geo() };
}
// 枯樹：歪斜的樹幹、幾根往上張開的枯枝和細枝（黑暗森林的氣氛）
function deadGeo(R) {
  const H = 6.5, parts = [], P = [new V3(0, 0, 0)]; for (let k = 1; k <= 4; k++) P.push(new V3(Math.sin(k * 1.3) * 0.18 * k / 4, H * k / 4, Math.cos(k * 0.9) * 0.12 * k / 4));
  for (let k = 0; k < 4; k++) parts.push(limb(P[k], P[k + 1], 0.32 * (1 - k / 4.4) * (k ? 1 : 1.35), 0.32 * (1 - (k + 1) / 4.4) + 0.02, 7));
  for (let k = 0; k < 7; k++) { const y = 2.0 + R() * 4.0, a = R() * TAU, up = 0.6 + R() * 0.55, L = (1.2 + R() * 1.6) * (1 - (y - 2) / 8), p0 = new V3(0, y, 0), dir = new V3(Math.cos(a) * Math.sin(up), Math.cos(up), Math.sin(a) * Math.sin(up)), p1 = p0.clone().addScaledVector(dir, L);
    parts.push(limb(p0, p1, 0.09 * (1.2 - (y - 2) / 6), 0.02, 5)); const pm = p0.clone().addScaledVector(dir, L * 0.6), d2 = dir.clone().applyAxisAngle(new V3(0, 1, 0), (R() - 0.5) * 2).add(new V3(0, 0.4, 0)).normalize();
    parts.push(limb(pm, pm.clone().addScaledVector(d2, L * 0.5), 0.035, 0.008, 4)); }
  return paint(merge(parts), (x, y) => { const a = 0.45 + 0.4 * sstep(0, 3, y); return [a * 0.85, a * 0.85, a * 0.88]; });
}
// 石頭：二十面體加雜訊、切幾刀變成有平面的岩塊，底部壓平；上面長青苔、下面比較暗
function rockGeo(N, R, detail) {
  const g = new THREE.IcosahedronGeometry(1, detail), P = g.attributes.position, cuts = []; for (let k = 0; k < 4; k++) { const n = new V3(R() - 0.5, R() * 0.8 - 0.1, R() - 0.5).normalize(); cuts.push([n, 0.62 + R() * 0.2]); }
  const s = R() * 50, v = new V3();
  for (let i = 0; i < P.count; i++) { v.set(P.getX(i), P.getY(i), P.getZ(i)).normalize(); const f = N.fbm(v.x * 1.4 + s, v.y * 1.4 + v.z * 0.7, 256, 256, 4) * 0.6 + N.fbm(v.z * 1.6 + s * 2, v.x * 1.6 - v.y * 0.5, 256, 256, 3) * 0.4; v.multiplyScalar(0.72 + 0.55 * f);
    for (const [n, o] of cuts) { const dd = v.dot(n); if (dd > o) v.addScaledVector(n, o - dd); }
    let y = v.y * 0.68; if (y < -0.12) y = -0.12 + (y + 0.12) * 0.25; P.setXYZ(i, v.x, y + 0.2, v.z); }
  g.computeVertexNormals(); smoothNormals(g); const U = g.attributes.uv, Nn = g.attributes.normal;
  for (let f = 0; f < P.count; f += 3) { const nx = Nn.getX(f) + Nn.getX(f + 1) + Nn.getX(f + 2), ny = Nn.getY(f) + Nn.getY(f + 1) + Nn.getY(f + 2), nz = Nn.getZ(f) + Nn.getZ(f + 1) + Nn.getZ(f + 2), ax = Math.abs(nx), ay = Math.abs(ny), az = Math.abs(nz);   // 每個三角形照朝向選一個平面投影 uv（沒有接縫問題）
    for (let k = f; k < f + 3; k++) { const x = P.getX(k), y = P.getY(k), z = P.getZ(k); if (ay >= ax && ay >= az) U.setXY(k, x * 0.7, z * 0.7); else if (ax >= az) U.setXY(k, z * 0.7, y * 0.7); else U.setXY(k, x * 0.7, y * 0.7); } }
  return paint(g, (x, y, z, nx, ny) => { const m = sstep(0.5, 0.85, ny) * clamp(0.4 + N.fbm(x * 2 + 9, z * 2, 256, 256, 3), 0, 1), ao = 0.55 + 0.45 * sstep(0.0, 0.5, y); return [lerp(1, 0.52, m) * ao, lerp(1, 0.66, m) * ao, lerp(1, 0.36, m) * ao]; });
}
// 倒下的圓木：樹皮、切口比較亮、上面長青苔
function logGeo() { const g = new THREE.CylinderGeometry(0.28, 0.32, 3.2, 10, 1, false); g.rotateZ(Math.PI / 2); g.translate(0, 0.3, 0); scaleUV(g, 1, 1.3);
  return paint(g, (x, y, z, nx, ny) => Math.abs(nx) > 0.9 ? [2.6, 2.0, 1.4] : ny > 0.45 ? [0.8, 0.95, 0.65] : [0.85, 0.85, 0.85]); }
function stumpGeo() { const g = trunkGeo(0.48, 0.36, 0.6, 10, 1, 0.4), cap = new THREE.CircleGeometry(0.36, 10).rotateX(-Math.PI / 2).translate(0, 0.6, 0); scaleUV(cap, 0.3, 0.3); paint(cap, () => [1.8, 1.45, 1.05]); return merge([g, cap]); }
// 草叢：三片交叉的卡片；法線一律朝上（跟地面一樣亮，不會一片黑一片白）
function grassGeo() { const b = new GB(), up = new V3(0, 1, 0), q = new V3();
  for (let k = 0; k < 3; k++) { const a = k * Math.PI / 3, cx = Math.cos(a) * 0.32, cz = Math.sin(a) * 0.32, ids = [];
    for (const [u, v] of [[0, 0], [1, 0], [1, 1], [0, 1]]) ids.push(b.v(q.set((u - 0.5) * 2 * cx, v * 0.5, (u - 0.5) * 2 * cz), up, u, v, 0.45 + 0.6 * v)); b.quad(...ids); }
  return b.geo(); }
// 蕨類：六片往外拱、尾端下垂的葉子
function fernGeo() { const b = new GB(), q = new V3(), n = new V3();
  for (let k = 0; k < 6; k++) { const a = k * TAU / 6 + 0.3, ca = Math.cos(a), sa = Math.sin(a), sx = -sa * 0.15, sz = ca * 0.15; n.set(ca * 0.3, 1, sa * 0.3).normalize(); const pts = [[0.02, 0.06, 0, 0.45], [0.3, 0.34, 0.45, 0.85], [0.66, 0.2, 1, 1]], ids = [];
    for (const [r, y, v, c] of pts) ids.push(b.v(q.set(ca * r - sx, y, sa * r - sz), n, 0, v, c), b.v(q.set(ca * r + sx, y, sa * r + sz), n, 1, v, c));
    b.quad(ids[0], ids[1], ids[3], ids[2]); b.quad(ids[2], ids[3], ids[5], ids[4]); }
  return b.geo(); }
function shroomGeo() { const ps = []; for (const [x, z, k] of [[0, 0, 1], [0.09, 0.05, 0.7], [-0.05, 0.08, 0.55]]) { ps.push(paint(new THREE.CylinderGeometry(0.022 * k, 0.03 * k, 0.12 * k, 5, 1, true).translate(x, 0.06 * k, z), () => [0.78, 0.72, 0.62]));
    ps.push(paint(new THREE.SphereGeometry(0.075 * k, 8, 3, 0, TAU, 0, Math.PI / 2).scale(1, 0.55, 1).translate(x, 0.115 * k, z), (px, py) => { const a = 0.75 + 0.4 * sstep(0.1 * k, 0.16 * k, py); return [0.5 * a, 0.38 * a, 0.27 * a]; })); } return merge(ps); }
// 路燈：鐵柱（底座、柱身、頂飾）、往路那邊伸出去的橫臂和斜撐、吊著的四柱提燈
function lampGeo() { const ps = [new THREE.CylinderGeometry(0.13, 0.17, 0.28, 8).translate(0, 0.14, 0), new THREE.CylinderGeometry(0.045, 0.065, 2.62, 8).translate(0, 1.45, 0), new THREE.CylinderGeometry(0.075, 0.075, 0.06, 8).translate(0, 0.3, 0),
    new THREE.SphereGeometry(0.07, 8, 5).translate(0, 2.78, 0), new THREE.ConeGeometry(0.03, 0.16, 6).translate(0, 2.92, 0), boxU(0.62, 0.045, 0.045, 1, 0.3, 2.56, 0), limb(new V3(0, 2.15, 0), new V3(0.34, 2.54, 0), 0.016, 0.016, 4),
    boxU(0.016, 0.1, 0.016, 1, 0.52, 2.5, 0), new THREE.ConeGeometry(0.17, 0.16, 4).rotateY(Math.PI / 4).translate(0.52, 2.38, 0), boxU(0.2, 0.03, 0.2, 1, 0.52, 2.0, 0), new THREE.ConeGeometry(0.06, 0.08, 4).rotateY(Math.PI / 4).rotateX(Math.PI).translate(0.52, 1.95, 0)];
  for (const [dx, dz] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) ps.push(boxU(0.022, 0.32, 0.022, 1, 0.52 + dx * 0.085, 2.16, dz * 0.085));
  return merge(ps); }
const LANTERN = new V3(0.52, 2.16, 0);   // 提燈中心（路燈的本地座標）

// ---------- 材質 ----------
function addWind(mat, amp, weight, faceFix, U) {   // 風吹：葉子、草的頂點跟著時間輕輕晃（weight＝晃動權重的 GLSL 式子）；faceFix＝雙面卡片背面不要把法線翻過去（卡片兩面一樣亮）
  mat.onBeforeCompile = sh => { sh.uniforms.uTime = U;
    sh.vertexShader = 'uniform float uTime;\n' + sh.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
      { vec3 ip = vec3(0.0);
      #ifdef USE_INSTANCING
        ip = instanceMatrix[3].xyz;
      #endif
      float wk = ${weight}, ph = ip.x * 0.37 + ip.z * 0.23;
      transformed.x += (sin(uTime * 1.6 + ph + position.y * 0.4) * 0.7 + sin(uTime * 3.7 + ph * 2.1) * 0.3) * ${amp.toFixed(3)} * wk;
      transformed.z += (cos(uTime * 1.3 + ph * 1.3 + position.y * 0.3)) * ${(amp * 0.6).toFixed(3)} * wk; }`);
    // 遠處 mipmap 把透明度平均掉、卡片被 alphaTest 吃光變稀疏 → 依 mip 層數把透明度放大（遠處的樹冠還是濃密的）
    sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
      #ifdef USE_MAP
      { vec2 ts = vec2(textureSize(map, 0)), ddx = dFdx(vMapUv * ts), ddy = dFdy(vMapUv * ts); float lod = max(0.0, 0.5 * log2(max(dot(ddx, ddx), dot(ddy, ddy)))); diffuseColor.a *= 1.0 + lod * 0.28; }
      #endif`);
    if (faceFix) sh.fragmentShader = sh.fragmentShader.replace('#include <normal_fragment_begin>', THREE.ShaderChunk.normal_fragment_begin.replace(/normal \*= faceDirection;/g, '').replace(/normal = normal \* faceDirection;/g, '')); };
  mat.customProgramCacheKey = () => `wind${amp}${weight}${faceFix}`; return mat; }
// 發光（路燈、窗戶、營火的光暈，和地上的光圈）：一個 shader 畫很多個，對著鏡頭；被霧遮的時候一起變暗（不會變成一團霧色）
function glowMesh(list, flat, fog, U) {
  const n = list.length, g = new THREE.InstancedBufferGeometry(), base = new THREE.PlaneGeometry(1, 1); g.index = base.index; g.setAttribute('position', base.attributes.position); g.setAttribute('uv', base.attributes.uv);
  const P = new Float32Array(n * 3), C = new Float32Array(n * 3), S = new Float32Array(n * 2);
  list.forEach((o, i) => { P.set(o.p, i * 3); C.set(o.c, i * 3); S[i * 2] = o.s; S[i * 2 + 1] = o.f || 0; });
  g.setAttribute('iPos', new THREE.InstancedBufferAttribute(P, 3)); g.setAttribute('iCol', new THREE.InstancedBufferAttribute(C, 3)); g.setAttribute('iSize', new THREE.InstancedBufferAttribute(S, 2)); g.instanceCount = n;
  const m = new THREE.ShaderMaterial({ uniforms: { uTime: U, uFogN: { value: fog.near }, uFogF: { value: fog.far } }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false,
    polygonOffset: flat, polygonOffsetFactor: -4, polygonOffsetUnits: -4,
    vertexShader: `attribute vec3 iPos; attribute vec3 iCol; attribute vec2 iSize; uniform float uTime, uFogN, uFogF; varying vec2 vUv; varying vec3 vCol; varying float vFog;
      void main() { vUv = uv; float fl = 1.0 + iSize.y * (0.07 * sin(uTime * 9.0 + iPos.x * 3.1 + iPos.z) + 0.05 * sin(uTime * 23.0 + iPos.z * 1.7)); vCol = iCol * fl; vec4 mv;
        ${flat ? 'mv = viewMatrix * modelMatrix * vec4(iPos + vec3(position.x, 0.0, -position.y) * iSize.x, 1.0);' : 'mv = viewMatrix * modelMatrix * vec4(iPos, 1.0); mv.xy += position.xy * iSize.x;'}
        vFog = smoothstep(uFogN, uFogF, -mv.z); gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `varying vec2 vUv; varying vec3 vCol; varying float vFog;
      void main() { vec2 d = vUv * 2.0 - 1.0; float r2 = dot(d, d); float a = max(0.0, exp(-r2 * ${flat ? '2.6' : '5.0'}) - exp(-${flat ? '2.6' : '5.0'}))${flat ? '' : ' + exp(-r2 * 60.0) * 0.6'};
        gl_FragColor = vec4(vCol * a * (1.0 - vFog * 0.8), 1.0); }` });
  const mesh = new THREE.Mesh(g, m); mesh.frustumCulled = false; mesh.renderOrder = flat ? -1 : 5; return mesh;
}
// 營火的火焰：幾片永遠對著鏡頭（只轉水平）的卡片，在 shader 裡用往上流動的雜訊畫火舌，中心黃白、外面橘紅
function fireMesh(U) {
  const P = [], UV = [], Q = [], I = []; let v = 0;
  for (const [ox, w, h, sd] of [[0, 1.7, 1.85, 0.1], [-0.18, 1.1, 1.35, 0.55], [0.2, 1.0, 1.2, 0.9], [0, 0.75, 0.95, 0.3]]) { for (const [x, y] of [[-0.5, 0], [0.5, 0], [0.5, 1], [-0.5, 1]]) { P.push(x, y, 0); UV.push(x + 0.5, y); Q.push(ox, w, h, sd); } I.push(v, v + 1, v + 2, v, v + 2, v + 3); v += 4; }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(UV, 2)); g.setAttribute('aQ', new THREE.Float32BufferAttribute(Q, 4)); g.setIndex(I);
  const m = new THREE.ShaderMaterial({ uniforms: { uTime: U }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false, side: THREE.DoubleSide,
    vertexShader: `attribute vec4 aQ; varying vec2 vUv; varying float vSeed;
      void main() { vUv = uv; vSeed = aQ.w; vec3 c = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz; vec3 r = normalize(vec3(viewMatrix[0][0], viewMatrix[1][0], viewMatrix[2][0]));
        vec3 wp = c + r * (position.x * aQ.y + aQ.x) + vec3(0.0, position.y * aQ.z, 0.0); gl_Position = projectionMatrix * viewMatrix * vec4(wp, 1.0); }`,
    fragmentShader: `uniform float uTime; varying vec2 vUv; varying float vSeed;
      float hs(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float ns(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(hs(i), hs(i + vec2(1.0, 0.0)), f.x), mix(hs(i + vec2(0.0, 1.0)), hs(i + vec2(1.0, 1.0)), f.x), f.y); }
      float fb(vec2 p) { float s = 0.0, a = 0.5; for (int i = 0; i < 4; i++) { s += a * ns(p); p *= 2.03; a *= 0.5; } return s; }
      void main() { float x = vUv.x * 2.0 - 1.0, y = vUv.y, t = uTime * (1.0 + vSeed * 0.35);
        float n = fb(vec2(x * 2.2 + vSeed * 7.0, y * 3.0 - t * 2.4)), n2 = fb(vec2(x * 4.6 - vSeed * 3.0, y * 6.5 - t * 4.2));
        float w = mix(0.66, 0.05, pow(y, 0.75)), d = abs(x + (n - 0.5) * 0.6 * y) / w;
        float f = (1.0 - d) * smoothstep(0.0, 0.1, y) * (1.12 - y) + (n2 - 0.5) * 0.75 * y; f = clamp(f * 1.55, 0.0, 1.0);
        vec3 col = mix(vec3(0.42, 0.04, 0.0), vec3(1.0, 0.34, 0.03), smoothstep(0.04, 0.45, f)); col = mix(col, vec3(1.0, 0.78, 0.38), smoothstep(0.5, 0.88, f)); col = mix(col, vec3(1.0, 0.96, 0.82), smoothstep(0.9, 1.0, f));
        gl_FragColor = vec4(col * f * 1.35, 1.0); }` });
  const mesh = new THREE.Mesh(g, m); mesh.frustumCulled = false; mesh.renderOrder = 6; return mesh;
}
// 天空球：跟著鏡頭（shader 只用旋轉）、畫在最遠的深度；遠山、近丘、樹林剪影在 shader 裡用方位角的雜訊畫，不會糊
function skyMesh(map, fogC, sun) {
  const m = new THREE.ShaderMaterial({ uniforms: { map: { value: map }, uFog: { value: fogC.clone() }, uM1: { value: new THREE.Color(0x3b3a48) }, uM2: { value: new THREE.Color(0x2c2e3a) }, uGlow: { value: new THREE.Color(0x8a5038) }, uSun: { value: sun.clone() } },
    depthWrite: false, depthTest: true, fog: false, side: THREE.BackSide,
    vertexShader: `varying vec3 vDir; varying vec2 vUv; void main() { vUv = uv; vDir = position; vec4 vp = viewMatrix * vec4(position, 0.0); gl_Position = projectionMatrix * vec4(vp.xyz, 1.0); gl_Position.z = gl_Position.w * 0.99999; }`,
    fragmentShader: `uniform sampler2D map; uniform vec3 uFog, uM1, uM2, uGlow, uSun; varying vec3 vDir; varying vec2 vUv;
      float h1(float x) { return fract(sin(x * 127.1 + 11.3) * 43758.5453); }
      float n1(float x, float P) { float i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f); return mix(h1(mod(i, P)), h1(mod(i + 1.0, P)), f); }
      float f1(float x, float P) { float s = 0.0, a = 0.5, t = 0.0; for (int k = 0; k < 5; k++) { s += a * n1(x, P); t += a; x *= 2.0; P *= 2.0; a *= 0.5; } return s / t; }
      void main() { vec3 d = normalize(vDir); vec3 col = texture2D(map, vUv).rgb; float u = atan(d.x, -d.z) / 6.2831853 + 0.5, e = d.y, aa = max(fwidth(e), 1e-4) * 1.2;
        float sf = pow(max(dot(normalize(vec3(d.x, 0.0, d.z) + 1e-5), normalize(vec3(uSun.x, 0.0, uSun.z))), 0.0), 5.0);
        float m1 = 0.03 + 0.09 * pow(f1(u * 7.0, 7.0), 1.7); vec3 c1 = mix(uM1, uGlow, sf * 0.45); c1 = mix(c1, col, 0.3 * smoothstep(0.0, m1, e)); col = mix(col, c1, 1.0 - smoothstep(m1 - aa, m1 + aa, e));
        float m2 = 0.012 + 0.05 * pow(f1(u * 13.0 + 3.0, 13.0), 1.3); vec3 c2 = mix(uM2, uGlow, sf * 0.18); col = mix(col, c2, 1.0 - smoothstep(m2 - aa, m2 + aa, e));
        float P3 = 360.0, sp = fract(u * P3), ht = h1(mod(floor(u * P3), P3)); float tl = 0.004 + 0.014 * f1(u * 30.0, 30.0) + pow(1.0 - abs(sp * 2.0 - 1.0), 1.4) * (0.004 + 0.016 * ht);
        col = mix(col, uFog, 1.0 - smoothstep(tl - aa, tl + aa, e)); col = mix(col, uFog, 1.0 - smoothstep(-0.03, 0.0, e));
        gl_FragColor = vec4(col, 1.0);
        #include <colorspace_fragment>
      }` });
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(100, 48, 24), m); mesh.frustumCulled = false; mesh.renderOrder = 1000; return mesh;   // 最後才畫（不透明的東西都畫完）→ 只填空著的地方，省手機的填充率
}

// =================== 主函式 ===================
export function buildForest(scene, opts = {}) {
  const mobile = !!opts.mobile, R = rng(opts.seed ?? 12345), N = Noise((opts.seed ?? 12345) * 7 + 3), shadows = !!opts.shadows && !mobile;
  const aniso = mobile ? 2 : Math.min(8, opts.renderer && opts.renderer.capabilities ? opts.renderer.capabilities.getMaxAnisotropy() : 4);
  const K = TexKit(aniso), S = mobile ? 256 : 512, SG = mobile ? 512 : 1024, TIME = { value: 0 };
  const root = new THREE.Group(); root.name = 'forest2'; scene.add(root);
  const FOGC = new THREE.Color(0x272b34), fog = new THREE.Fog(FOGC.getHex(), 10, 88), SUN = new V3(-0.62, 0.13, -0.77).normalize();
  // ---- 貼圖（全部共用）----
  const bark = genBark(K, N, S), ground = genGround(K, N, R, SG), pathT = genPath(K, N, R, S), rock = genRock(K, N, S), planks = genPlanks(K, N, R, S), mason = genMasonry(K, N, R, S), shing = genShingles(K, N, R, S);
  const needT = genNeedles(K, R, S), leafT = genLeaves(K, R, S), grassT = genGrass(K, R, mobile ? 256 : 512), fernT = genFern(K, R, mobile ? 128 : 256), radT = genRadial(K, 64), skyT = genSky(K, N, mobile ? 512 : 1024, mobile ? 256 : 512, SUN);
  // ---- 材質：桌機用 Standard（粗糙度），手機用 Lambert（便宜很多）----
  const M = p => { if (mobile) { const q = { ...p }; delete q.roughness; delete q.metalness; return new THREE.MeshLambertMaterial(q); } return new THREE.MeshStandardMaterial(p); };
  const nS = new THREE.Vector2(1, 1);
  const mBark = M({ map: bark.map, normalMap: bark.nrm, normalScale: nS, vertexColors: true, roughness: 0.95 });
  const mNeedle = addWind(M({ map: needT, alphaTest: 0.5, side: THREE.DoubleSide, vertexColors: true, roughness: 0.9 }), 0.05, 'clamp(length(position.xz) / 2.6, 0.0, 1.0) * position.y / 10.0', true, TIME);
  const mLeaf = addWind(M({ color: 0x8c9a78, map: leafT, alphaTest: 0.5, side: THREE.DoubleSide, vertexColors: true, roughness: 0.85 }), 0.06, 'clamp((position.y - 3.5) / 4.0, 0.0, 1.0)', true, TIME);
  const mGrass = addWind(M({ map: grassT, alphaTest: 0.45, side: THREE.DoubleSide, vertexColors: true, roughness: 0.9 }), 0.07, 'position.y * 2.0', true, TIME);
  const mFern = addWind(M({ map: fernT, alphaTest: 0.45, side: THREE.DoubleSide, vertexColors: true, roughness: 0.9 }), 0.035, 'position.y * 2.5', true, TIME);
  const mGround = M({ map: ground.map, normalMap: ground.nrm, normalScale: nS, vertexColors: true, roughness: 0.96 });
  const mPath = M({ map: pathT.map, normalMap: pathT.nrm, normalScale: nS, vertexColors: true, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1, roughness: 0.9 });
  const mRock = M({ map: rock.map, normalMap: rock.nrm, normalScale: nS, vertexColors: true, roughness: 0.88 });
  const mPlank = M({ map: planks.map, normalMap: planks.nrm, normalScale: nS, roughness: 0.9 }), mDark = M({ map: planks.map, normalMap: planks.nrm, normalScale: nS, color: 0x6a5848, roughness: 0.85 });
  const mStone = M({ map: mason.map, normalMap: mason.nrm, normalScale: nS, roughness: 0.92 }), mRoof = M({ map: shing.map, normalMap: shing.nrm, normalScale: nS, roughness: 0.9 });
  const mIron = M({ color: 0x24221f, roughness: 0.55, metalness: 0.45 }), mShroom = M({ vertexColors: true, roughness: 0.7 }), mGlass = new THREE.MeshBasicMaterial({ color: 0xffb35c });
  const mBlob = new THREE.MeshBasicMaterial({ color: 0x000000, alphaMap: radT, transparent: true, opacity: 0.45, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  const castAll = [], recv = []; const add = (o, cast) => { root.add(o); if (cast) castAll.push(o); return o; };
  // ---- 位置規則：避開路、營地、木屋、連機牆；前方怪物走過來的扇形裡樹少一點（才看得到怪物）----
  const free = (x, z, pad) => Math.abs(x) > 3.4 + pad && Math.hypot(x - CAMP.x, z - CAMP.z) > 5.2 + pad && Math.hypot(x - CAB.x, z - CAB.z) > 4.6 + pad && !(Math.abs(z - 3) < 1.0 + pad && Math.abs(x) < 23);
  const open = (x, z) => z < -6 && Math.abs(x) < -z * 0.85;
  const pick = (Rr, pad, thin) => { for (let t = 0; t < 60; t++) { const x = (R() * 2 - 1) * Rr, z = (R() * 2 - 1) * Rr; if (!free(x, z, pad)) continue; if (thin && open(x, z) && R() < thin) continue; return [x, z]; } return null; };
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), qe = new THREE.Euler(), sc = new V3(), pp = new V3(), col = new THREE.Color();
  const mat = (x, y, z, ry, sx, sy = sx, sz = sx, tx = 0, tz = 0) => m4.compose(pp.set(x, y, z), q.setFromEuler(qe.set(tx, ry, tz)), sc.set(sx, sy, sz)).clone();
  const inst = (geo, material, list, cols, cast) => { const im = new THREE.InstancedMesh(geo, material, Math.max(1, list.length)); list.forEach((m, i) => im.setMatrixAt(i, m)); if (cols) cols.forEach((c, i) => im.setColorAt(i, c)); im.count = list.length; im.computeBoundingSphere(); return add(im, cast); };
  const blobs = [];   // 樹、石頭底下的接觸陰影（假的 AO）
  // ---- 天空 ----
  add(skyMesh(skyT, FOGC, SUN));
  // ---- 地面：大平面（uv 每 3.5 公尺重複），用頂點色加大範圍的明暗、青苔、踩出來的路邊 ----
  { const seg = mobile ? 40 : 72, g = new THREE.PlaneGeometry(320, 320, seg, seg).rotateX(-Math.PI / 2), P = g.attributes.position, U = g.attributes.uv;
    for (let i = 0; i < P.count; i++) U.setXY(i, P.getX(i) / 3.5, -P.getZ(i) / 3.5);
    paint(g, (x, y, z) => { const a = N.fbm(x * 0.035 + 50, z * 0.035, 256, 256, 4), m = N.fbm(x * 0.06, z * 0.06 + 30, 256, 256, 3), nearP = sstep(pathW(z) + 3, pathW(z), Math.abs(x)) * 0.25, k = 0.62 + 0.55 * a + nearP;
      const g2 = sstep(0.5, 0.7, m) * 0.25; return [k * (1 - g2 * 0.5), k * (1 + g2 * 0.15), k * (1 - g2 * 0.6)]; });
    const gm = add(new THREE.Mesh(g, mGround)); gm.receiveShadow = shadows; recv.push(gm); }
  // ---- 路＋營地空地＋木屋門口：同一個材質、邊緣用頂點透明度淡出，一次畫完 ----
  { const cols = mobile ? 9 : 13, dz = mobile ? 1.6 : 1.0, rows = Math.round(320 / dz), P = [], Nn = [], Uv = [], C = [], I = [];
    const push = (x, z, a, k = 1) => { P.push(x, 0.012, z); Nn.push(0, 1, 0); Uv.push(x / 3, -z / 3); C.push(k, k, k, a); return P.length / 3 - 1; };
    for (let r = 0; r <= rows; r++) { const z = -160 + r * dz, w = pathW(z);
      for (let j = 0; j < cols; j++) { const s = j / (cols - 1) * 2 - 1, x = s * (w + 1.0), e = Math.abs(x) + (N.n(z * 0.8 + 3, s * 3 + 9) - 0.5) * 1.1, a = 1 - sstep(w - 0.6, w + 0.55, e); push(x, z, a, 0.92 + 0.12 * (1 - Math.abs(s))); }
      if (r) for (let j = 0; j < cols - 1; j++) { const a = (r - 1) * cols + j, b = r * cols + j; I.push(a, b, b + 1, a, b + 1, a + 1); } }
    for (const [cx, cz, Rr] of [[CAMP.x, CAMP.z, 5.6], [CAB.x + Math.sin(CAB.ry) * 3.4, CAB.z + Math.cos(CAB.ry) * 3.4, 3.0]]) {   // 圓形空地：同心圈的頂點
      const NR = 6, NA = mobile ? 24 : 36, o = P.length / 3; push(cx, cz, 1);
      for (let r = 1; r <= NR; r++) for (let k = 0; k < NA; k++) { const a = k / NA * TAU, rr = Rr * r / NR, x = cx + Math.cos(a) * rr, z = cz + Math.sin(a) * rr, e = rr + (N.n(a * 3 + cx, r * 0.7, 256, 256) - 0.5) * Rr * 0.35; push(x, z, 1 - sstep(Rr * 0.55, Rr * 0.98, e), 0.85); }
      for (let k = 0; k < NA; k++) I.push(o, o + 1 + (k + 1) % NA, o + 1 + k);
      for (let r = 1; r < NR; r++) for (let k = 0; k < NA; k++) { const a = o + 1 + (r - 1) * NA + k, b = o + 1 + (r - 1) * NA + (k + 1) % NA, c = a + NA, d = b + NA; I.push(a, d, c, a, b, d); } }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(Nn, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(Uv, 2)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 4)); g.setIndex(I);
    const pm = add(new THREE.Mesh(g, mPath)); pm.renderOrder = -2; pm.frustumCulled = false; pm.receiveShadow = shadows; recv.push(pm); }
  // ---- 樹 ----
  const tint = (k) => col.setRGB(1 - R() * k, 1 - R() * k * 0.6, 1 - R() * k).clone();
  { const vars = mobile ? 1 : 2, nWh = mobile ? 8 : 11, per = mobile ? [100, 75] : [150, 100];   // 雲杉：桌機 2 種造型、手機 1 種
    for (let v = 0; v < vars; v++) { const G = spruceGeo(R, 10 + v * 1.5, nWh - v), mt = [], ct = []; 
      for (const [Rr, n, th] of [[95, per[0] / vars, 0.5], [42, per[1] / vars, 0.65]]) for (let i = 0; i < n; i++) { const p = pick(Rr, 1.2, th); if (!p) continue; const k = 0.7 + R() * 0.75;
        mt.push(mat(p[0], 0, p[1], R() * TAU, k, k * (0.9 + R() * 0.25), k, (R() - 0.5) * 0.04, (R() - 0.5) * 0.04)); ct.push(tint(0.28)); blobs.push([p[0], p[1], 2.4 * k]); }
      inst(G.trunk, mBark, mt, null, true); inst(G.crown, mNeedle, mt, ct, true); } }
  { const G = oakGeo(R, mobile ? 10 : 14), mt = [], ct = [];   // 闊葉樹
    for (let i = 0; i < (mobile ? 28 : 64); i++) { const p = pick(80, 2.0, 0.6); if (!p) continue; const k = 0.75 + R() * 0.55; mt.push(mat(p[0], 0, p[1], R() * TAU, k)); ct.push(tint(0.3)); blobs.push([p[0], p[1], 3.2 * k]); }
    inst(G.trunk, mBark, mt, null, true); inst(G.crown, mLeaf, mt, ct, true); }
  { const G = deadGeo(R), mt = [];   // 枯樹：有幾棵在路邊比較近的地方（剪影很有氣氛）
    for (let i = 0; i < (mobile ? 10 : 22); i++) { const p = pick(i < 6 ? 30 : 80, 0.8, 0.3); if (!p) continue; const k = 0.75 + R() * 0.5; mt.push(mat(p[0], 0, p[1], R() * TAU, k, k, k, (R() - 0.5) * 0.12, (R() - 0.5) * 0.12)); blobs.push([p[0], p[1], 1.4 * k]); }
    inst(G, mBark, mt, null, true); }
  // ---- 石頭、圓木、樹樁、蘑菇（營火的石圈、圓木椅、柴堆也放進同一批，省 draw call）----
  const rocksS = [], rocksB = [], logs = [], stumps = [], shrooms = [];
  for (let i = 0; i < (mobile ? 50 : 110); i++) { const p = pick(80, 0.25); if (!p) continue; const k = 0.25 + Math.pow(R(), 2) * 1.4; (k > 0.9 ? rocksB : rocksS).push(mat(p[0], 0, p[1], R() * TAU, k * (0.9 + R() * 0.4), k, k * (0.9 + R() * 0.4))); blobs.push([p[0], p[1], 1.6 * k]); }
  for (let i = 0; i < (mobile ? 16 : 34); i++) { const p = pick(70, 1.4); if (!p) continue; const k = 0.75 + R() * 0.5, ry = R() * TAU; logs.push(mat(p[0], 0, p[1], ry, k, k, k)); blobs.push([p[0], p[1], 1.9 * k]);
    if (R() < 0.6) shrooms.push(mat(p[0] + Math.sin(ry) * 0.5, 0, p[1] + Math.cos(ry) * 0.5, R() * TAU, 0.8 + R() * 0.8)); }
  for (let i = 0; i < (mobile ? 14 : 30); i++) { const p = pick(70, 0.6); if (!p) continue; const k = 0.7 + R() * 0.6; stumps.push(mat(p[0], 0, p[1], R() * TAU, k)); blobs.push([p[0], p[1], 1.2 * k]); if (R() < 0.5) shrooms.push(mat(p[0] + 0.5 * k, 0, p[1] + 0.2, R() * TAU, 0.8 + R() * 0.7)); }
  for (let i = 0; i < (mobile ? 40 : 110); i++) { const z = (R() * 2 - 1) * 50, x = (R() < 0.5 ? -1 : 1) * (pathW(z) - 0.3 + R() * 1.2); if (Math.hypot(x - CAMP.x, z - CAMP.z) < 6 || Math.abs(z - 3) < 1) continue;   // 路邊的小石頭
    const k = 0.06 + Math.pow(R(), 2) * 0.2; rocksS.push(mat(x, -0.03, z, R() * TAU, k * 1.3, k, k)); }
  for (let i = 0; i < (mobile ? 24 : 60); i++) { const p = pick(40, -0.3); if (!p) continue; shrooms.push(mat(p[0], 0, p[1], R() * TAU, 0.7 + R() * 0.9)); }
  // ---- 營火：石圈、燒黑的木柴塔＋灰燼、火焰 shader、火星、會閃的火光、四根圓木椅 ----
  const camp = new THREE.Group(); camp.position.set(CAMP.x, 0, CAMP.z); root.add(camp); let fireL, embers;
  { for (let i = 0; i < 11; i++) { const a = i / 11 * TAU, k = 0.2 + R() * 0.08; rocksS.push(mat(CAMP.x + Math.cos(a) * 0.82, -0.04, CAMP.z + Math.sin(a) * 0.82, R() * TAU, k * 1.1, k * 0.9, k)); }
    const ps = []; for (let i = 0; i < 6; i++) { const a = i * TAU / 6 + 0.3; ps.push(limb(new V3(Math.cos(a) * 0.5, 0.04, Math.sin(a) * 0.5), new V3(Math.cos(a) * 0.06, 0.78, Math.sin(a) * 0.06), 0.07, 0.04, 6, 1)); }
    const ash = new THREE.CircleGeometry(0.66, 14).rotateX(-Math.PI / 2).translate(0, 0.02, 0); scaleUV(ash, 0.4, 0.4); ps.push(ash);
    camp.add(new THREE.Mesh(paint(merge(ps), (x, y) => { const k = 0.22 + 0.25 * sstep(0.1, 0.6, y); return y < 0.12 ? [0.4, 0.22, 0.12] : [k, k * 0.9, k * 0.85]; }), mBark));
    const f = fireMesh(TIME); f.position.y = 0.04; camp.add(f);
    for (let i = 0; i < 4; i++) { const a = 0.6 + i * 1.5708 + (R() - 0.5) * 0.3, r = 2.7 + R() * 0.3; logs.push(mat(CAMP.x + Math.cos(a) * r, 0, CAMP.z + Math.sin(a) * r, -a + Math.PI / 2 + (R() - 0.5) * 0.3, 0.85)); }
    fireL = new THREE.PointLight(0xff8a3c, 16, 22, 1.4); fireL.position.set(0, 1.0, 0); camp.add(fireL);
    const NE = mobile ? 18 : 34, eg = new THREE.BufferGeometry(), ep = new Float32Array(NE * 3); eg.setAttribute('position', new THREE.BufferAttribute(ep, 3));
    embers = { ep, eg, s: Array.from({ length: NE }, () => [R() * TAU, R(), 0.5 + R() * 0.8, (R() - 0.5) * 0.6]) };
    const em = new THREE.Points(eg, new THREE.PointsMaterial({ color: 0xffa040, size: 0.045, transparent: true, opacity: 0.95, depthWrite: false, blending: THREE.AdditiveBlending, fog: false })); em.frustumCulled = false; camp.add(em); }
  // ---- 小木屋：石頭牆基、橫向木板牆、山牆、木瓦屋頂、屋脊、角柱、門、亮著的窗、石頭煙囪、石階、門口提燈、旁邊的柴堆 ----
  const glows = [], pools = [];
  const cab = new THREE.Group(); cab.position.set(CAB.x, 0, CAB.z); cab.rotation.y = CAB.ry; root.add(cab);
  { const W = CAB.W, D = CAB.D, FH = 0.55, WH = 2.45, TOP = FH + WH, APEX = TOP + 1.65, OV = 0.45, st = [], pl = [], rf = [], dk = [], gl = [], ir = [];
    st.push(boxU(W + 0.3, FH, D + 0.3, 1.5, 0, FH / 2, 0)); pl.push(boxU(W, WH, D, 1.6, 0, FH + WH / 2, 0));
    for (const s of [1, -1]) { const g = new THREE.BufferGeometry(), z = s * D / 2, v = s > 0 ? [-W / 2, TOP, z, W / 2, TOP, z, 0, APEX, z] : [W / 2, TOP, z, -W / 2, TOP, z, 0, APEX, z];
      g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute([0, 0, s, 0, 0, s, 0, 0, s], 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute([v[0] / 1.6, v[1] / 1.6, v[3] / 1.6, v[4] / 1.6, 0, APEX / 1.6], 2)); pl.push(g); }
    const run = W / 2 + OV, ta = (APEX - TOP) / (W / 2), a = Math.atan(ta), L = run / Math.cos(a), eave = APEX - run * ta;
    for (const s of [1, -1]) rf.push(boxU(L + 0.12, 0.12, D + 0.9, 1.2, 0, 0, 0, true).rotateZ(-s * a).translate(s * run / 2, (APEX + eave) / 2 + 0.08, 0));
    dk.push(boxU(0.22, 0.2, D + 1.0, 1.6, 0, APEX + 0.12, 0));
    for (const [x, z] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) dk.push(boxU(0.2, WH + 0.05, 0.2, 1.6, x * W / 2, FH + WH / 2, z * D / 2));
    dk.push(boxU(W + 0.1, 0.16, 0.12, 1.6, 0, TOP - 0.05, D / 2 + 0.02), boxU(W + 0.1, 0.16, 0.12, 1.6, 0, TOP - 0.05, -D / 2 - 0.02));
    dk.push(boxU(1.0, 1.95, 0.08, 0.8, 0, FH + 0.975, D / 2 + 0.04, true), boxU(1.26, 0.14, 0.14, 1.6, 0, FH + 2.02, D / 2 + 0.05), boxU(0.12, 2.0, 0.14, 1.6, -0.56, FH + 1.0, D / 2 + 0.05), boxU(0.12, 2.0, 0.14, 1.6, 0.56, FH + 1.0, D / 2 + 0.05));
    ir.push(boxU(0.05, 0.05, 0.05, 1, 0.38, FH + 0.95, D / 2 + 0.1));
    const win = (x, y, z, ry) => { const mm = new THREE.Matrix4().makeRotationY(ry).setPosition(x, y, z), fr = [boxU(0.98, 0.1, 0.1, 1.6, 0, 0.42, 0), boxU(0.98, 0.1, 0.12, 1.6, 0, -0.42, 0.02), boxU(0.1, 0.84, 0.1, 1.6, -0.44, 0, 0), boxU(0.1, 0.84, 0.1, 1.6, 0.44, 0, 0), boxU(0.05, 0.76, 0.05, 1.6, 0, 0, 0.01), boxU(0.8, 0.05, 0.05, 1.6, 0, 0, 0.01), boxU(1.1, 0.07, 0.2, 1.6, 0, -0.5, 0.06)];
      fr.forEach(g => dk.push(g.applyMatrix4(mm))); gl.push(boxU(0.8, 0.76, 0.02, 1, 0, 0, -0.03).applyMatrix4(mm)); glows.push({ l: new V3(0, 0, 0.2).applyMatrix4(mm), s: 1.6, c: [0.5, 0.3, 0.12], f: 0.3 }); };
    win(-1.55, FH + 1.3, D / 2 + 0.03, 0); win(1.55, FH + 1.3, D / 2 + 0.03, 0); win(W / 2 + 0.03, FH + 1.3, 0.3, Math.PI / 2);
    st.push(boxU(0.72, APEX + 0.9, 0.72, 1.5, -(W / 2 + 0.34), (APEX + 0.9) / 2, -0.7), boxU(0.84, 0.1, 0.84, 1.5, -(W / 2 + 0.34), APEX + 0.92, -0.7));
    st.push(boxU(1.8, 0.2, 0.95, 1.5, 0, 0.1, D / 2 + 0.6), boxU(1.5, 0.4, 0.5, 1.5, 0, 0.2, D / 2 + 0.38));
    for (const x of [-0.92, 0.92]) { ir.push(boxU(0.04, 0.22, 0.04, 1, x, FH + 2.0, D / 2 + 0.1), boxU(0.2, 0.03, 0.2, 1, x, FH + 1.82, D / 2 + 0.25), new THREE.ConeGeometry(0.15, 0.13, 4).rotateY(Math.PI / 4).translate(x, FH + 2.13, D / 2 + 0.25)); for (const [dx, dz] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) ir.push(boxU(0.02, 0.24, 0.02, 1, x + dx * 0.075, FH + 1.95, D / 2 + 0.25 + dz * 0.075));
      gl.push(boxU(0.13, 0.2, 0.13, 1, x, FH + 1.95, D / 2 + 0.25)); glows.push({ l: new V3(x, FH + 1.95, D / 2 + 0.25), s: 1.3, c: [0.9, 0.52, 0.2], f: 1 }); pools.push({ l: new V3(x * 0.5, 0, D / 2 + 1.0), s: 4.2, c: [0.42, 0.24, 0.09] }); }
    for (const [list, mt] of [[st, mStone], [pl, mPlank], [rf, mRoof], [dk, mDark], [ir, mIron]]) { const m = new THREE.Mesh(merge(list), mt); m.castShadow = m.receiveShadow = shadows; cab.add(m); castAll.push(m); }
    cab.add(new THREE.Mesh(merge(gl), mGlass)); cab.updateMatrixWorld(true);
    for (let r = 0; r < 3; r++) for (let k = 0; k < 4 - r; k++) logs.push(new THREE.Matrix4().multiplyMatrices(cab.matrixWorld, mat(-0.5 + k * 0.62 + r * 0.31, 0.2 + r * 0.52 - 0.3 + 0.0, -D / 2 - 0.5, Math.PI / 2, 0.45, 0.85, 0.85)));   // 柴堆（靠後牆）
    blobs.push([CAB.x, CAB.z, 6.2]);
    for (const o of glows) o.p = cab.localToWorld(o.l.clone()).toArray(); for (const o of pools) { const w = cab.localToWorld(o.l.clone()); o.p = [w.x, 0.03, w.z]; }
    if (!mobile) { const l = new THREE.PointLight(0xffb060, 6, 10, 1.5); l.position.set(0, 2.4, D / 2 + 1.3); cab.add(l); cab.userData.light = l; } }
  // 柵欄：從木屋兩邊各往外排一段（跟舊版同一個位置公式）
  { const g = merge([boxU(0.13, 1.15, 0.13, 1.6, -1.02, 0.575, 0), boxU(0.13, 1.15, 0.13, 1.6, 1.02, 0.575, 0), boxU(2.15, 0.1, 0.07, 1.6, 0, 0.42, 0.06, true).rotateZ(0.02), boxU(2.15, 0.1, 0.07, 1.6, 0, 0.86, 0.06, true).rotateZ(-0.025)]), mt = [], cr = Math.cos(CAB.ry), sr = Math.sin(CAB.ry);
    for (let i = 0; i < 12; i++) { const lx = (i < 6 ? -1 : 1) * (3.7 + (i % 6) * 2.1), lz = 1.2 + Math.sin(i * 1.7) * 0.25; mt.push(mat(CAB.x + lx * cr + lz * sr, 0, CAB.z - lx * sr + lz * cr, CAB.ry + Math.sin(i * 2.3) * 0.07, 1, 1, 1, 0, Math.sin(i * 3.1) * 0.04)); }
    inst(g, mDark, mt, null, true); }
  // ---- 路燈：沿著路每 14 公尺一盞、左右交錯；燈罩發光＋光暈＋地上的光圈；桌機只給離起點最近的兩盞真的點光源 ----
  const lights = [fireL];
  { const mt = []; for (const L of LAMPS) { const ry = L.side > 0 ? Math.PI : 0; mt.push(mat(L.x, 0, L.z, ry, 1)); const lx = L.x + Math.cos(ry) * LANTERN.x;
      glows.push({ p: [lx, LANTERN.y, L.z], s: 1.7, c: [0.95, 0.55, 0.22], f: 1 }); pools.push({ p: [lx * 0.85, 0.03, L.z], s: 6.5, c: [0.4, 0.23, 0.09] }); }
    inst(lampGeo(), mIron, mt, null, true); const gG = new THREE.BoxGeometry(0.15, 0.27, 0.15).translate(LANTERN.x, LANTERN.y, 0); inst(gG, mGlass, mt);
    if (!mobile) for (const L of LAMPS.filter(l => Math.abs(l.z + 5) < 9)) { const ry = L.side > 0 ? Math.PI : 0, l = new THREE.PointLight(0xffa458, 5, 13, 1.6); l.position.set(L.x + Math.cos(ry) * LANTERN.x, LANTERN.y - 0.1, L.z); root.add(l); lights.push(l); } }
  if (cab.userData.light) lights.push(cab.userData.light);
  glows.push({ p: [CAMP.x, 0.75, CAMP.z], s: 4.2, c: [0.55, 0.22, 0.06], f: 1.5 }); pools.push({ p: [CAMP.x, 0.03, CAMP.z], s: 10, c: [0.5, 0.2, 0.05], f: 1.2 });
  add(glowMesh(glows.map(o => ({ p: o.p, s: o.s, c: o.c, f: o.f })), false, fog, TIME)); add(glowMesh(pools, true, fog, TIME));
  // ---- 灑草叢和蕨類：大多在玩家附近 40 公尺內、路邊比較密；路中間、營火石圈、木屋裡面不長 ----
  { const inCab = (x, z) => { const dx = x - CAB.x, dz = z - CAB.z, lx = dx * Math.cos(CAB.ry) - dz * Math.sin(CAB.ry), lz = dx * Math.sin(CAB.ry) + dz * Math.cos(CAB.ry); return Math.abs(lx) < 3.3 && lz > -2.6 && lz < 3.6; };
    const ok = (x, z) => Math.abs(x) > pathW(z) - 0.5 && Math.hypot(x - CAMP.x, z - CAMP.z) > 3.4 && !inCab(x, z);
    const gm = [], gc = [], fm = []; const NG = mobile ? 1500 : 5200, NF = mobile ? 260 : 700;
    for (let i = 0; i < NG; i++) { let x, z, t = 0; do { if (R() < 0.55) { z = (R() * 2 - 1) * 45; x = (R() < 0.5 ? -1 : 1) * (pathW(z) - 0.4 + Math.pow(R(), 1.5) * 6); } else { x = (R() * 2 - 1) * 45; z = (R() * 2 - 1) * 45; } } while (!ok(x, z) && ++t < 20); if (t >= 20) continue;
      const k = (0.7 + R() * 0.8) * (0.45 + 0.55 * sstep(pathW(z) - 0.5, pathW(z) + 1.5, Math.abs(x))); gm.push(mat(x, 0, z, R() * TAU, k, k * (0.75 + R() * 0.6), k)); gc.push(col.setRGB(0.8 + R() * 0.3, 0.8 + R() * 0.3, 0.7 + R() * 0.3).clone()); }
    for (let i = 0; i < NF; i++) { const p = pick(50, 0.6); if (!p || !ok(p[0], p[1])) continue; const k = 0.8 + R() * 0.9; fm.push(mat(p[0], 0, p[1], R() * TAU, k, k * (0.8 + R() * 0.4), k)); }
    inst(grassGeo(), mGrass, gm, gc); inst(fernGeo(), mFern, fm, null); }
  inst(rockGeo(N, R, 1), mRock, rocksS, null, true); inst(rockGeo(N, R, mobile ? 1 : 2), mRock, rocksB, null, true); inst(logGeo(), mBark, logs, logs.map(() => col.setRGB(1.45, 1.35, 1.25).clone()), true); inst(stumpGeo(), mBark, stumps, null, true); inst(shroomGeo(), mShroom, shrooms, null);
  { const mt = blobs.map(([x, z, r]) => mat(x, 0.02, z, R() * TAU, r * 1.25, 1, r)); const im = inst(new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2), mBlob, mt); im.renderOrder = -1; }
  // ---- 光：低角度的暖色夕陽（前方偏左）＋冷色天光；陰影只給桌機、而且要 opts.shadows ----
  const hemi = new THREE.HemisphereLight(0x8496b8, 0x2a2419, 1.55), sun = new THREE.DirectionalLight(0xffb07a, 1.6); sun.position.copy(SUN).multiplyScalar(60); root.add(hemi, sun, sun.target); lights.push(hemi, sun);
  // ---- Poly Haven（CC0）寫實貼圖：先用程式產生的頂著，載到了就換上去；載不到就一直用程式貼圖 ----
  // repeat＝「我的 uv 一格幾公尺 ÷ 照片一格幾公尺」（照片的實際尺寸照 assets/forest 的說明）
  const base = opts.base ?? './assets/forest/', loader = new THREE.TextureLoader(), jobs = [];
  const load = (file, srgb, rep) => new Promise(res => loader.load(base + file, t => { t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = aniso; t.repeat.set(rep[0], rep[1]); K.all.push(t); res(t); }, undefined, () => res(null)));
  const swap = (mats, name, rep, tone) => jobs.push(Promise.all([load(name + '_diff.jpg', true, rep), load(name + '_nor.jpg', false, rep)]).then(([d, n]) => { if (!d) return false;
    for (const m of mats) { m.map = d; if (n) m.normalMap = n; if (tone != null && m.userData.tone !== false) m.color.setHex(tone); m.needsUpdate = true; } return true; }));
  mDark.userData.tone = false;
  swap([mGround], 'ground', [1.75, 1.75], 0x7c7a70); swap([mPath], 'path', [3 / 2.11, 3 / 2.11], 0x9a8c80); swap([mBark], 'bark', [1, 2], 0xc8bfb6);
  swap([mRock], 'rock', [0.5, 0.5], 0xb0aca4); swap([mPlank, mDark], 'planks', [0.8, 0.8], 0xb8b0a8); swap([mStone], 'wall', [0.6, 0.6], 0xa8a098);
  // 冷杉枝條（一張圖裡有好幾枝）→ 每片卡片隨機挑一枝，把 uv 換到那一枝的範圍（枝的根部在下）
  const TW = [[160, 205, 330, 397], [325, 230, 490, 428], [335, 18, 482, 190], [95, 22, 222, 162]];
  jobs.push(load('fir_twig.png', true, [1, 1]).then(t => { if (!t || !t.image) return false; const img = t.image, S2 = mobile ? 256 : 512, g = K.canvas(S2, S2), r2 = rng(77);
    // 把照片裡的幾小枝拼成一整片濃密的枝條（中間一枝、兩邊一層層往外斜的側枝），卡片 uv 不用改
    const stamp = (r, x, y, ang, len) => { const w = r[2] - r[0], h = r[3] - r[1], k = len / h; g.save(); g.translate(x, y); g.rotate(ang); g.drawImage(img, r[0], r[1], w, h, -w * k / 2, -h * k, w * k, h * k); g.restore(); };
    for (let k = 0; k < 11; k++) { const tt = 0.04 + k * 0.083; for (const sd of [-1, 1]) stamp(TW[(r2() * 4) | 0], S2 / 2, S2 * (0.99 - 0.8 * tt), sd * (0.5 + r2() * 0.4), S2 * 0.52 * (1 - tt * 0.6)); }
    stamp(TW[0], S2 / 2, S2 * 0.995, 0, S2 * 0.6); stamp(TW[1], S2 / 2, S2 * 0.55, 0.05, S2 * 0.5);
    const ct = new THREE.CanvasTexture(g.canvas); ct.colorSpace = THREE.SRGBColorSpace; ct.anisotropy = aniso; K.all.push(ct); t.dispose();
    mNeedle.map = ct; mNeedle.alphaTest = 0.4; mNeedle.color.setHex(0x5f7868); mNeedle.needsUpdate = true; return true; }));
  const ready = Promise.all(jobs).then(r => r.filter(Boolean).length);
  if (shadows) { sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -40, right: 40, top: 40, bottom: -40, near: 1, far: 140 }); sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.03; sun.position.set(SUN.x * 60, SUN.y * 60, SUN.z * 60 - 10); sun.target.position.set(0, 0, -10);
    for (const o of castAll) o.castShadow = true; }
  // V0.1.25：設定裡的「真實 3D 光影」可以隨時開關（主程式也要開 renderer.shadowMap）。cabin 那些零件 castAll 裡已經有，另外標上 layer 1：技能點光源的陰影只畫 layer 1（怪物、小屋），樹太多不畫
  for (const o of cab.children) o.layers.enable(1);
  const setShadows = (on) => { sun.castShadow = on; if (on) { sun.shadow.mapSize.set(mobile ? 1024 : 2048, mobile ? 1024 : 2048); Object.assign(sun.shadow.camera, { left: -40, right: 40, top: 40, bottom: -40, near: 1, far: 140 }); sun.shadow.camera.updateProjectionMatrix(); sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.03; sun.position.set(SUN.x * 60, SUN.y * 60, SUN.z * 60 - 10); sun.target.position.set(0, 0, -10); }
    for (const o of castAll) o.castShadow = on; for (const o of recv) o.receiveShadow = on; for (const o of cab.children) o.receiveShadow = on;
    root.traverse(o => { const ms = o.material ? (Array.isArray(o.material) ? o.material : [o.material]) : []; for (const m of ms) m.needsUpdate = true; }); };
  // ---- 每一格 ----
  let at = 0;
  const update = (dt = 1 / 60, t) => { at = t != null ? t : at + dt; TIME.value = at;
    fireL.intensity = 15 + Math.sin(at * 11) * 2.4 + Math.sin(at * 27.3) * 1.7 + Math.sin(at * 4.1) * 1.2; fireL.position.x = Math.sin(at * 7) * 0.07; fireL.position.z = Math.cos(at * 5.3) * 0.05;
    const E = embers; for (let i = 0; i < E.s.length; i++) { const e = E.s[i]; e[1] += dt * 0.3 * e[2]; if (e[1] > 1) e[1] -= 1; const r = 0.1 + e[1] * (0.5 + e[3]); E.ep[i * 3] = Math.cos(e[0] + e[1] * 5) * r; E.ep[i * 3 + 1] = 0.5 + e[1] * 3.6; E.ep[i * 3 + 2] = Math.sin(e[0] + e[1] * 5) * r; }
    E.eg.attributes.position.needsUpdate = true; };
  update(0, 0);
  const dispose = () => { root.parent && root.parent.remove(root); const seen = new Set(); root.traverse(o => { if (o.geometry && !seen.has(o.geometry)) { seen.add(o.geometry); o.geometry.dispose(); } const ms = o.material ? (Array.isArray(o.material) ? o.material : [o.material]) : []; for (const m of ms) if (!seen.has(m)) { seen.add(m); m.dispose(); } if (o.dispose && o.isInstancedMesh) o.dispose(); }); K.all.forEach(t => t.dispose()); };
  return { root, fog, background: FOGC.clone(), lights, layout: FOREST2_LAYOUT, update, dispose, ready, setShadows, sun,
    renderer: { toneMapping: THREE.NoToneMapping, toneMappingExposure: 1, outputColorSpace: THREE.SRGBColorSpace, shadowMapEnabled: shadows, shadowMapType: THREE.PCFSoftShadowMap }, sunDir: SUN.clone() };
}
