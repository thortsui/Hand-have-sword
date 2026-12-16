// fx3d/dual2plan.js — V0.3.18 雙手雙屬性合成大招的「編排」（精美版 fx3d/dual2.js 和快速版 fx3d/fxq/core.js 共用）
// 使用者：「兩階魔法+2階魔法 組合成的雙手技能 或者一共有四個屬性的雙手技能 要和原本單手的有差異」
// 這裡只決定「每一格畫什麼、在哪裡、什麼元素」，不碰 three.js；兩個版本各自把這些圖元畫出來（精美版＝細絲＋墨邊＋立體碎片，快速版＝平塗面片）。
// 座標：原點＝地面中心、+Y 朝上、地上法陣半徑 1（遊戲端整組縮放）。動畫只由（時間＋種子）決定。
// 圖元（P 是畫的人給的介面）：
//   P.rune(a, spin, reveal)                         地上大法陣（N 種屬性各佔一格扇區）
//   P.piece(x, y, z, ax, ay, az, w, h, el, tone)    元素碎片（火舌、冰晶、雷晶、風刃、岩塊），沿 (ax,ay,az) 長 h、寬 w；tone 0 主色 1 副色 2 高光 3 暗色
//   P.beam(x, y, z, dx, dy, dz, len, w, el, tone, a) 細絲／光柱：從 (x,y,z) 沿方向 (dx,dy,dz) 長 len、寬 w；tone 2＝亮芯
//   P.ring(x, y, z, r, w, el, a)                    地上（水平）的圓環
//   P.zig(ax, ay, az, bx, by, bz, el, w, a)         閃電（兩點之間）
// 編排（motif）：0 天降光柱、1 螺旋天柱、2 天雨、3 地湧、4 天牢；三屬性一種、四屬性兩種接力，最後都有「終結」（中央光柱＋放射細絲＋多重衝擊環＋碎片噴發）
const TAU = Math.PI * 2;
const clamp = (x, a, b) => (x < a ? a : x > b ? b : x);
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const eOut = x => { x = clamp(x, 0, 1); return 1 - (1 - x) * (1 - x); };
const eOut3 = x => { x = clamp(x, 0, 1); return 1 - (1 - x) * (1 - x) * (1 - x); };
const eBack = x => { const c = 1.7; x = clamp(x, 0, 1) - 1; return 1 + (c + 1) * x * x * x + c * x * x; };
function rng(seed) { let a = (seed * 2654435761) >>> 0 || 1; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
export const DUAL2_MOTIF = ['天降光柱', '螺旋天柱', '天雨', '地湧', '天牢'];
export const dual2Dur = (n, enh) => (enh ? 3.6 : n >= 4 ? 5.6 : 4.2);   // 秒：加強版 3.6、三屬性 4.2、四屬性 5.6（單手三／四屬性組合技 1.2～2.9 秒）

export function dual2Plan(cfg = {}) {
  const els = (cfg.els && cfg.els.length ? cfg.els : [0, 1, 2]).slice(0, 4), N = els.length, enh = !!cfg.enh, mob = !!cfg.mobile;
  const T = cfg.T ?? dual2Dur(N, enh), FIN = T - 1.0;
  const ms = (cfg.motifs && cfg.motifs.length ? cfg.motifs : [0]).slice(0, 2);
  const W = ms.length === 1 ? [[0.3, FIN]] : [[0.3, 0.3 + (FIN - 0.3) * 0.58], [0.3 + (FIN - 0.3) * 0.42, FIN]];   // 四屬性：兩段接力（中間重疊一點）
  const r = rng((cfg.seed | 0) + 7), TB = [];
  for (let i = 0; i < 64; i++) { const z = r() * 2 - 1, a = r() * TAU, s = Math.sqrt(1 - z * z); TB.push({ a: r(), b: r(), c: r(), dx: Math.cos(a) * s, dy: z, dz: Math.sin(a) * s }); }
  const has = e => els.includes(e), elOf = i => els[((i % N) + N) % N];

  // ── 0 天降光柱：光柱（雷＝閃電）一根根從天上打到法陣裡，落點炸出圓環、碎片往上噴 ──
  function sky(P, t, u, L, k) {
    const K = mob ? 6 : 9, span = Math.max(0.15, L - 0.7);
    for (let j = 0; j < K; j++) {
      const s = u - j * span / K; if (s < 0 || s > 0.9) continue;
      const p = TB[j + k * 20], a = j * 2.399 + p.a, rr = 0.3 + 0.6 * p.b, x = Math.cos(a) * rr, z = Math.sin(a) * rr, e = elOf(j), H = 2.6;
      const grow = eOut(s / 0.12), fade = 1 - sstep(0.35, 0.75, s);
      if (fade > 0.01) {
        if (e === 2) { if (s < 0.55) P.zig(x + (p.c - 0.5) * 0.5, H, z, x, 0, z, e, 0.07 * fade, 1); }
        else { P.beam(x, H, z, 0, -1, 0, H * grow, 0.13 * fade, e, 0, 1); P.beam(x, H, z, 0, -1, 0, H * grow, 0.04 * fade, e, 2, 1); }
      }
      if (s > 0.12) { const q = (s - 0.12) / 0.7; if (q < 1) {
        P.ring(x, 0.02, z, 0.05 + 0.34 * eOut3(q), 0.035, e, 1 - q);
        const tt = s - 0.12;
        for (let m = 0; m < 4; m++) { const d = TB[(j * 4 + m + 7) % 64], vx = d.dx * 0.9, vz = d.dz * 0.9, vy = 1.3 + Math.abs(d.dy); const y = vy * tt - 4.9 * tt * tt; if (y < 0) continue;
          P.piece(x + vx * tt, y, z + vz * tt, vx, vy - 9.8 * tt, vz, 0.05, 0.11 * (1 - q), e, m % 2 ? 0 : 2); } } }
    }
  }
  // ── 1 螺旋天柱：每種屬性兩條細絲繞成往上收窄的螺旋柱，碎片沿著螺旋往上爬，最後收緊 ──
  function spiral(P, t, u, L, k) {
    const S = Math.min(8, N * 2), M = mob ? 6 : 8, H = 2.1 * eOut(u / 0.7) * (1 - sstep(L + 0.2, L + 0.7, u)); if (H < 0.02) return;
    const tight = 1 - 0.55 * sstep(L - 0.6, L, u), rad = y => (0.95 - 0.28 * y) * tight, ang = (ph, y) => ph + t * 2.3 + y * 2.2;
    for (let s = 0; s < S; s++) {
      const e = elOf(s), ph = s / S * TAU + k * 0.4;
      let y0 = 0, a0 = ang(ph, 0), r0 = rad(0), x0 = Math.cos(a0) * r0, z0 = Math.sin(a0) * r0;
      for (let m = 1; m <= M; m++) { const y1 = m / M * H, a1 = ang(ph, y1), r1 = rad(y1), x1 = Math.cos(a1) * r1, z1 = Math.sin(a1) * r1, dx = x1 - x0, dy = y1 - y0, dz = z1 - z0;
        P.beam(x0, y0, z0, dx, dy, dz, Math.hypot(dx, dy, dz), 0.05 * (1 - 0.45 * m / M), e, m % 3 === 0 ? 2 : 0, 1); x0 = x1; y0 = y1; z0 = z1; }
      if (s < N) for (let i = 0; i < (mob ? 4 : 6); i++) { const v = (t * 0.45 + i / (mob ? 4 : 6) + s * 0.13) % 1, y = v * H, a = ang(ph, y) + 0.3, rr = rad(y) * 1.06;
        P.piece(Math.cos(a) * rr, y, Math.sin(a) * rr, -Math.sin(a), 0.35, Math.cos(a), 0.06, 0.16, e, i % 3 === 0 ? 2 : 0); }
    }
    P.ring(0, 0.02, 0, 0.98 * tight, 0.035, elOf(k), 1 - sstep(L, L + 0.5, u));
  }
  // ── 2 天雨：各屬性的碎片（拖著細絲）斜斜落滿整個法陣，落地一圈小環＋地面突刺 ──
  function rain(P, t, u, L, k) {
    const K = mob ? 20 : 32, span = Math.max(0.3, L - 0.5), FD = 0.42;
    for (let j = 0; j < K; j++) {
      const p = TB[(j * 3 + k * 11) % 64], s = u - (j / K * span + p.c * 0.08); if (s < 0 || s > 0.95) continue;
      const e = elOf(j), rr = Math.sqrt(p.a) * 0.95, a = p.b * TAU + j, x = Math.cos(a) * rr, z = Math.sin(a) * rr;
      if (s < FD) { const q = s / FD, px = x + 0.45 * (1 - q), y = 2.7 * (1 - q);
        P.piece(px, y, z, -0.17, -1, 0, 0.075, 0.2, e, j % 3 === 0 ? 2 : 0); P.beam(px, y, z, 0.17, 1, 0, 0.6 * Math.min(1, s / 0.1), 0.035, e, 0, 1); }
      else { const q = (s - FD) / (0.95 - FD); P.ring(x, 0.02, z, 0.04 + 0.27 * eOut3(q), 0.03, e, 1 - q);
        if (q < 0.5) P.piece(x, 0, z, 0, 1, 0, 0.08, 0.24 * eBack(q * 4) * (1 - 2 * q), e, 1); }
    }
  }
  // ── 3 地湧：每種屬性一波，從中心往外擴的地面衝擊環，環上一圈碎片破土而出，地面放射裂紋發光 ──
  function erupt(P, t, u, L, k) {
    const Wn = N + 1, Kp = mob ? 10 : 14;
    for (let w = 0; w < Wn; w++) {
      const s = u - w * Math.max(0.2, L - 0.9) / Wn; if (s < 0 || s > 1.05) continue;
      const e = elOf(w + k), rw = 0.12 + 0.95 * eOut(s / 0.7), fa = 1 - sstep(0.6, 1.05, s);
      P.ring(0, 0.02, 0, rw, 0.05, e, fa);
      const g = eBack(clamp(s / 0.25, 0, 1)) * (1 - sstep(0.5, 0.95, s));
      if (g > 0.01) for (let i = 0; i < Kp; i++) { const a = i / Kp * TAU + w * 0.37 + k, ox = Math.cos(a), oz = Math.sin(a);
        P.piece(ox * rw, 0, oz * rw, ox * 0.45, 1, oz * 0.45, 0.07 + 0.03 * TB[i].a, 0.28 * g * (0.7 + 0.6 * TB[(i + w * 5) % 64].b), e, i % 2 ? 0 : 1); }
      for (let i = 0; i < 6; i++) { const a = i / 6 * TAU + w * 0.9; P.beam(0, 0.015, 0, Math.cos(a), 0, Math.sin(a), rw, 0.028 * fa, e, 2, fa); }
    }
  }
  // ── 4 天牢：一根根經線細絲從地上長成半球籠子，籠子之間有電弧（有雷就用雷），最後籠子收縮到中心 ──
  function cage(P, t, u, L, k) {
    const Ka = mob ? 8 : 10, Ms = 5, Rc = 0.95 * (1 - 0.75 * sstep(L - 0.7, L, u)), fa = 1 - sstep(L + 0.05, L + 0.35, u); if (fa <= 0) return;
    const pt = (a, th) => [Math.cos(a) * Rc * Math.cos(th), 1.25 * Rc * Math.sin(th), Math.sin(a) * Rc * Math.cos(th)];
    for (let i = 0; i < Ka; i++) {
      const a = i / Ka * TAU + 0.2 + k * 0.3, g = eOut(clamp((u - i * 0.06) / 0.55, 0, 1)); if (g <= 0) continue; const e = elOf(i);
      let p0 = pt(a, 0);
      for (let m = 1; m <= Ms; m++) { const p1 = pt(a, m / Ms * Math.PI / 2 * g), dx = p1[0] - p0[0], dy = p1[1] - p0[1], dz = p1[2] - p0[2];
        P.beam(p0[0], p0[1], p0[2], dx, dy, dz, Math.hypot(dx, dy, dz), 0.045 * fa, e, m === Ms ? 2 : 0, fa); p0 = p1; }
      P.piece(Math.cos(a) * Rc, 0, Math.sin(a) * Rc, 0, 1, 0, 0.08, 0.22 * g * fa, e, i % 3 ? 0 : 1);
    }
    if (u > 0.5) { const st = Math.floor(t / 0.06);
      for (let i = 0; i < Ka; i += 2) { const a0 = i / Ka * TAU + 0.2 + k * 0.3, a1 = (i + 1) / Ka * TAU + 0.2 + k * 0.3, th = Math.PI / 4 + 0.25 * Math.sin(st + i), p0 = pt(a0, th), p1 = pt(a1, th);
        P.zig(p0[0], p0[1], p0[2], p1[0], p1[1], p1[2], has(2) ? 2 : elOf(i), 0.05 * fa, 1); } }
  }
  const MOT = [sky, spiral, rain, erupt, cage];
  // ── 加強版（兩手同一對屬性）：兩條粗細絲雙螺旋貫穿全程（兩種顏色各一條）──
  function twin(P, t) {
    const H = 2.3 * eOut(t / 0.6) * (1 - sstep(FIN, FIN + 0.4, t)), M = mob ? 8 : 12; if (H < 0.02) return;
    for (let s = 0; s < 2; s++) { const e = els[s % N], ph = s * Math.PI; let y0 = 0, x0 = Math.cos(ph + t * 3) * 0.5, z0 = Math.sin(ph + t * 3) * 0.5;
      for (let m = 1; m <= M; m++) { const y1 = m / M * H, a = ph + t * 3 + y1 * 3, rr = 0.5 - 0.12 * y1 / 2.3, x1 = Math.cos(a) * rr, z1 = Math.sin(a) * rr, dx = x1 - x0, dy = y1 - y0, dz = z1 - z0, L = Math.hypot(dx, dy, dz);
        P.beam(x0, y0, z0, dx, dy, dz, L, 0.085, e, 0, 1); P.beam(x0, y0, z0, dx, dy, dz, L, 0.028, e, 2, 1); x0 = x1; y0 = y1; z0 = z1; } }
  }
  // ── 終結（最後 1 秒）：中央光柱 → 放射細絲 → 每種屬性一圈衝擊環 → 碎片噴發落下 ──
  function finale(P, s) {
    const pw = 0.3 * (1 - sstep(0.12, 0.55, s));
    if (pw > 0.005) { const h = 3.2 * eOut(s / 0.1); P.beam(0, 0, 0, 0, 1, 0, h, pw, els[0], 0, 1); P.beam(0, 0, 0, 0, 1, 0, h, pw * 0.35, els[N - 1], 2, 1); }
    const NR = mob ? 8 : 14, rw = 0.06 * (1 - sstep(0.2, 0.7, s));
    if (rw > 0.003) for (let i = 0; i < NR; i++) { const d = TB[i]; P.beam(0, 0.25, 0, d.dx, Math.abs(d.dy) * 0.8 + 0.2, d.dz, 1.8 * eOut(s / 0.18) * (0.6 + 0.5 * d.a), rw, elOf(i), i % 2 ? 0 : 2, 1); }
    for (let j = 0; j < N; j++) { const q = clamp((s - j * 0.07) / 0.55, 0, 1); if (q > 0 && q < 1) P.ring(0, 0.03 + j * 0.01, 0, 0.15 + 1.3 * eOut3(q), 0.06 * (1 - q) + 0.015, els[j], 1 - q); }
    const NS = mob ? 5 : 8, sz = 1 - sstep(0.6, 1, s);
    for (let j = 0; j < N; j++) for (let i = 0; i < NS; i++) { const d = TB[(j * NS + i + 20) % 64], v = 1.6 + 1.2 * d.a, y = 0.3 + (Math.abs(d.dy) * v + 1.5) * s - 4.9 * s * s; if (y < 0) continue;
      P.piece(d.dx * v * s, y, d.dz * v * s, d.dx, Math.abs(d.dy) + 0.5 - 3 * s, d.dz, 0.065 * sz, 0.16 * sz, els[j], i % 3 === 0 ? 2 : 0); }
  }
  function frame(t, P) {
    if (t >= T) return false;
    P.rune(eOut(t / 0.35) * (1 - sstep(T - 0.45, T, t)), t * 0.6, eOut(t / 0.5));
    for (let k = 0; k < ms.length; k++) { const [w0, w1] = W[k]; if (t >= w0 && t <= w1 + 0.95) MOT[ms[k] % 5](P, t, t - w0, w1 - w0, k); }
    if (enh) twin(P, t);
    if (t >= FIN) finale(P, t - FIN);
    return true;
  }
  return { T, els, N, enh, frame };
}
