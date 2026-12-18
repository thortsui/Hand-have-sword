// fx3d/fxq/core.js — 快速版特效（動漫平塗新特效組）入口：所有招式的快速版都在這個檔案
// 2026-12-14（使用者：「特效也需要有獨立的（為了能快速玩）」；畫質低、中用這一套，高、極高照舊用精美版）
// 風格：場景風格 C（低多邊形＋漸層平塗）、形狀參考 assets/concept/anime-v1/fx_C.jpg —— 低多邊形面片＋平塗色帶、硬邊，沒有光暈團
// 配色：一律讀 fx3d/fxpalette.js（跟精美版同一張表，不另訂顏色）
// 做法（為了載入快、手機順）：
//   ① 只用 MeshBasicMaterial（不打光、平塗）＋頂點色（每個面一個明暗，做出低多邊形的面感）＋每個實例一個顏色（instanceColor）。
//      全部特效共用「同一支」著色器程式（instancing＋instanceColor＋vertexColors），第一次施放只編這一支（幾毫秒）→ 不需要預熱、沒有自訂 ShaderMaterial、沒有後處理
//   ② 幾何（球、晶體、碎片、色帶、閃電、圓環…）整個模組只建一次、大家共用；每一招是幾層 InstancedMesh（一層＝一個 draw call，一招 2～5 個）
//   ③ 物件池：同一招的整組物件（材質＋實例網格）用完收回、下次施放直接拿來用；update 裡不 new 任何東西（全部用事先配好的暫存變數）
//   ④ 動畫只由（時間＋事先算好的亂數）決定，不用 Math.random → 同一個時間點畫面固定（測試可重現），也不會打亂遊戲自己的亂數
// 介面跟精美版一模一樣（遊戲端不用改）：createXxx(opts) → { obj, update(t, dt, state) → false＝播完, dispose() }；
//   每一招的壽命（update 回傳 false 的時間）照精美版量到的數字（tests/fxq-bench.js），判定、傷害、時間軸都在遊戲端，跟特效無關
// 圖層：每層材質 transparent（排在遊戲特效圖層 renderOrder 30 以上，跟精美版一樣由主程式 fx3dOrder 搬過去）、照深度測試，不清畫面、不蓋色
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import * as PAL from '../fxpalette.js';
import { dual2Plan } from '../dual2plan.js';   // V0.3.18 雙手雙屬性合成大招的編排（精美版 fx3d/dual2.js 共用）

const V3 = THREE.Vector3, TAU = Math.PI * 2, SRGB = THREE.SRGBColorSpace;
const clamp = (x, a, b) => (x < a ? a : x > b ? b : x);
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const eOut = x => { x = clamp(x, 0, 1); return 1 - (1 - x) * (1 - x); };
const eOut3 = x => { x = clamp(x, 0, 1); return 1 - (1 - x) * (1 - x) * (1 - x); };
const eBack = x => { const c = 1.7; x = clamp(x, 0, 1) - 1; return 1 + (c + 1) * x * x * x + c * x * x; };
function rng(seed) { let a = (seed * 2654435761) >>> 0 || 1; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const F = n => n / 60 - 1e-4;   // 壽命用「第幾格（1/60 秒）回傳 false」記，跟精美版量到的一樣

// ───────────── 顏色（精美版的著色器直接輸出原始數值 → 這裡用 SRGB 讀進來，畫面上的值跟精美版一樣）─────────────
function raw(v) { const c = new THREE.Color(); if (typeof v === 'number') { const h = new THREE.Color(v); c.setRGB(h.r, h.g, h.b, SRGB); } else c.setRGB(v[0], v[1], v[2], SRGB); return c; }
const hexC = h => new THREE.Color(h);   // dome.js 有做色彩空間轉換 → 16 進位直接當螢幕色
const WHITE = raw([1, 1, 1]);
// 配色跟著玩家選的精美風格（classic／fx1／fx2 各一張表，fx3d/fxpalette.js PALS）：index.html 在載入特效前設 globalThis.__fxStyle；沒設就看設定存的 runeFxVer；其他風格（lowpoly 等）用 classic
const STYLE = (() => { const g = globalThis.__fxStyle; if (PAL.PALS[g]) return g; try { const v = localStorage.getItem('runeFxVer'); if (PAL.PALS[v]) return v; } catch (e) {} return 'classic'; })();
const PP = PAL.PALS[STYLE];
export const FXQ_STYLE = STYLE;
const ELC = PP.EL.map(e => ({ main: raw(e.main), sub: raw(e.sub), hi: raw(e.hi), dk: raw(e.dk), hot: e.hot ? raw(e.hot) : null, hot2: e.hot2 ? raw(e.hot2) : null }));
const STC = PP.STORM.map(e => ({ c1: raw(e.c1), c2: raw(e.c2), dk: raw(e.dk) }));
const FUC = { sand: { lo: raw(PP.FUNNEL.sand.lo), hi: raw(PP.FUNNEL.sand.hi), dk: raw(PP.FUNNEL.sand.dk) }, wind: { lo: raw(PP.FUNNEL.wind.lo), hi: raw(PP.FUNNEL.wind.hi), dk: raw(PP.FUNNEL.wind.dk) } };
const FZ = {}; for (const k in PP.FUSE) { if (k === 'elem') continue; FZ[k] = {}; for (const j in PP.FUSE[k]) FZ[k][j] = raw(PP.FUSE[k][j]); }
const SEC = PAL.SEAL.map(raw), DOC = PAL.DOME.map(hexC);
const SAC = PAL.STANCE.map(e => ({ edge: raw(e.edge), main: raw(e.main), deep: raw(e.deep), dark: raw(e.dark) }));
const GOC = { main: raw(PAL.GOLD.main), dark: raw(PAL.GOLD.dark), hi: raw([1, .94, .7]) };
// 每個元素的四個色（主、副、高光、暗），融合／風暴共用
const pal4 = el => { const e = ELC[clamp(el | 0, 0, 4)]; return [e.main, e.sub, e.hi, e.dk]; };

// ───────────── 共用幾何（整個模組只建一次；非索引＋每個面一個明暗的頂點色）─────────────
const LDIR = new V3(0.35, 0.85, 0.4).normalize();
function shade(g, fn) {   // fn(面法線, 面中心) → 明暗 0～1；預設：朝光的面亮、背光的面暗（低多邊形的面感）
  g = g.index ? g.toNonIndexed() : g; g.deleteAttribute('normal'); g.deleteAttribute('uv');
  const p = g.attributes.position, n = p.count, col = new Float32Array(n * 3), a = new V3(), b = new V3(), c = new V3(), nn = new V3(), m = new V3();
  for (let i = 0; i < n; i += 3) {
    a.fromBufferAttribute(p, i); b.fromBufferAttribute(p, i + 1); c.fromBufferAttribute(p, i + 2);
    nn.subVectors(c, b).cross(m.subVectors(a, b)).normalize(); m.copy(a).add(b).add(c).multiplyScalar(1 / 3);
    const s = fn ? fn(nn, m, i / 3) : 0.62 + 0.38 * Math.max(0, nn.dot(LDIR));
    for (let k = 0; k < 3; k++) { col[(i + k) * 3] = s; col[(i + k) * 3 + 1] = s; col[(i + k) * 3 + 2] = s; }
  }
  g.setAttribute('color', new THREE.BufferAttribute(col, 3)); g.computeBoundingSphere(); return g;
}
function merge(gs) {   // 幾個非索引幾何（都有 position＋color）合成一個
  let n = 0; for (const g of gs) n += g.attributes.position.count;
  const P = new Float32Array(n * 3), C = new Float32Array(n * 3); let o = 0;
  for (const g of gs) { P.set(g.attributes.position.array, o * 3); C.set(g.attributes.color.array, o * 3); o += g.attributes.position.count; }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('color', new THREE.BufferAttribute(C, 3)); g.computeBoundingSphere(); return g;
}
// 平面帶子：pts＝中心線（V3 陣列）、w(s)＝寬度、side＝寬度方向（V3 或函式）；兩條色帶（外緣亮 1、內緣 0.72）＝平塗色帶的硬邊
function strip(pts, w, side, two = true) {
  const P = [], C = [], N = pts.length;
  for (let i = 0; i < N - 1; i++) {
    const s0 = i / (N - 1), s1 = (i + 1) / (N - 1), a = pts[i], b = pts[i + 1];
    const d0 = typeof side === 'function' ? side(s0, a) : side, d1 = typeof side === 'function' ? side(s1, b) : side;
    const w0 = w(s0), w1 = w(s1), lv = two ? [[0, 0.5, 1], [0.5, 1, 0.72]] : [[0, 1, 1]];
    for (const [u0, u1, sh] of lv) {
      const q = (p, d, ww, u) => new V3().copy(p).addScaledVector(d, ww * (u - 0.5));
      const A = q(a, d0, w0, u0), B = q(b, d1, w1, u0), Cc = q(b, d1, w1, u1), D = q(a, d0, w0, u1);
      for (const v of [A, B, Cc, A, Cc, D]) { P.push(v.x, v.y, v.z); C.push(sh, sh, sh); }
    }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.computeBoundingSphere(); return g;
}
const G = {};
{
  G.ball = shade(new THREE.IcosahedronGeometry(1, 0));                                   // 低多邊形球（20 面）
  G.gem = shade(new THREE.OctahedronGeometry(1, 0).scale(0.34, 1, 0.34));               // 菱形碎片（火舌、冰片、光片）：沿 +Y，長 ±1
  G.chip = shade(new THREE.TetrahedronGeometry(1, 0));                                    // 小碎屑（火星、石屑）
  { const pr = shade(new THREE.CylinderGeometry(1, 1, 0.66, 6, 1).translate(0, 0.33, 0)), tp = shade(new THREE.ConeGeometry(1, 0.34, 6, 1).translate(0, 0.83, 0));
    G.crystal = merge([pr, tp]); }                                                         // 六角冰晶：底在 0、尖在 +1
  { const d = new THREE.DodecahedronGeometry(1, 0), p = d.attributes.position;
    for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), h = Math.sin(x * 12.9 + y * 78.2 + z * 37.7) * 43758.5; const k = 0.82 + 0.3 * (h - Math.floor(h)); p.setXYZ(i, x * k, y * k * 0.85, z * k); }
    G.rock = shade(d); }                                                                    // 岩塊（不規則）
  G.ring = shade(new THREE.RingGeometry(0.84, 1, 12, 1).rotateX(-Math.PI / 2), () => 1);   // 地面圓環（XZ 平面）
  G.ringT = shade(new THREE.RingGeometry(0.93, 1, 16, 1).rotateX(-Math.PI / 2), () => 1);  // 細環
  G.disc = shade(new THREE.CircleGeometry(1, 8).rotateX(-Math.PI / 2), () => 1);
  G.box = shade(new THREE.BoxGeometry(1, 1, 1));
  G.tube = shade(new THREE.CylinderGeometry(1, 1, 1, 6, 1, true).translate(0, 0.5, 0), (n, m, i) => (i % 2 ? 0.8 : 1));   // 六角筒（光柱、光束）：0～1
  G.hemi = shade(new THREE.SphereGeometry(1, 10, 4, 0, TAU, 0, Math.PI / 2), (n, m, i) => 0.7 + 0.3 * ((i >> 1) % 2));
  // 色帶：螺旋的一段（半徑 1、繞 1.4 圈的 3/4、往上 0.35），兩端尖 —— 風、龍捲、漩渦的主體（fx_C 的綠色螺旋帶）
  { const pts = []; for (let i = 0; i <= 14; i++) { const s = i / 14, a = s * TAU * 0.78; pts.push(new V3(Math.cos(a), s * 0.35, Math.sin(a))); }
    G.band = strip(pts, s => 0.26 * Math.pow(Math.sin(Math.PI * s), 0.7), new V3(0, 1, 0)); }
  // 閃電：從 (0,0,0) 到 (0,1,0) 的折線＋兩條小分岔，十字交叉兩片（哪個角度看都有）
  { const r = rng(9), main = [new V3()]; for (let i = 1; i < 7; i++) main.push(new V3((r() - 0.5) * 0.34, i / 7, (r() - 0.5) * 0.34)); main.push(new V3(0, 1, 0));
    const br1 = [main[2].clone(), main[2].clone().add(new V3(0.22, 0.12, 0.05)), main[2].clone().add(new V3(0.3, 0.28, -0.04))], br2 = [main[4].clone(), main[4].clone().add(new V3(-0.2, 0.1, 0.06)), main[4].clone().add(new V3(-0.26, 0.24, 0))];
    const W = s => 0.07 * (1 - 0.55 * s), W2 = s => 0.04 * (1 - 0.7 * s), sx = new V3(1, 0, 0), sz = new V3(0, 0, 1);
    G.zig = merge([strip(main, W, sx), strip(main, W, sz), strip(br1, W2, sx, false), strip(br2, W2, sz, false)]); }
  // 新月（劍氣橫劈）：XZ 平面的弧，凸向 -Z（前方）；兩條色帶（刃緣亮、刃背深）
  { const pts = []; for (let i = 0; i <= 16; i++) { const a = -1.15 + 2.3 * i / 16; pts.push(new V3(Math.sin(a), 0, -Math.cos(a))); }
    G.moon = strip(pts, s => 0.34 * Math.pow(Math.sin(Math.PI * s), 0.8), (s, p) => new V3(p.x, 0, p.z).normalize()); }
  // 五芒星（法印）：XY 平面、半徑 1 的五條線
  { const gs = []; for (let i = 0; i < 5; i++) { const a0 = Math.PI / 2 + i * 2 * TAU / 5, a1 = a0 + 2 * TAU / 5; gs.push(strip([new V3(Math.cos(a0), Math.sin(a0), 0), new V3(Math.cos(a1), Math.sin(a1), 0)], () => 0.06, (s, p) => new V3(0, 0, 0).set(-(Math.sin(a1) - Math.sin(a0)), Math.cos(a1) - Math.cos(a0), 0).normalize(), false)); }
    G.star = merge(gs); }
  // 法印環（XY 平面、半徑 1）：外細環＋8 個刻度菱形
  { const ring = shade(new THREE.RingGeometry(0.9, 1, 16, 1), () => 1), ticks = [];
    for (let i = 0; i < 8; i++) { const a = i / 8 * TAU, g = new THREE.OctahedronGeometry(1, 0).scale(0.035, 0.08, 0.01).rotateZ(a - Math.PI / 2).translate(Math.cos(a) * 0.8, Math.sin(a) * 0.8, 0); ticks.push(shade(g, () => 1)); }
    G.sealRing = merge([ring, ...ticks]); }
  G.poly = shade(new THREE.RingGeometry(0.88, 1, 8, 1), () => 1);                          // 八角細環（XY）
  G.wall = shade(new THREE.CylinderGeometry(1, 1, 1, 12, 1, true, -Math.PI / 2, Math.PI).rotateX(-Math.PI / 2).translate(0, 0, 0.5), (n, m, i) => (i % 2 ? 0.75 : 1));   // 半圈矮牆（森林地面結界）：本地 +Y 那半圈，往 +Z 長高
}

// ───────────── V0.3.14 低畫質：球狀物改「三片交叉＋換圖」偽 3D（使用者選定）─────────────
// 三張貼圖平面繞球心（本地 Y 軸）各轉 60° 交叉成星形 → 從各角度看都有厚度；每一片在同一個元素的 3 張圖之間輪流換（三片錯開相位）＝燒、轉的感覺。
// 貼圖：載入時用 canvas 畫（每元素 3 張，128 px，動漫平塗、硬邊），配色＝pal4（fxpalette.js 同一張表）。一張圖集 512×640：3 欄×5 列是元素的圖，第 4 欄整欄白色。
// 為了「全部特效仍然只有一支著色器」：卡片模式下每一層材質都掛同一張圖集＋alphaTest（數值是 uniform，只有開關進程式）；
//   不是卡片的幾何 uv 全部指到白色那欄 → 顏色跟以前一樣（白×頂點色×實例色），第一次施放還是只編一支程式。
// 開關：index.html 在載入特效前設 globalThis.__fxqCard（畫質＝低）；網址 ?fxqcard=1／0 強制（測試用）。中畫質不受影響。
const CARD = (() => { try { const v = new URLSearchParams(location.search).get('fxqcard'); if (v === '1') return true; if (v === '0') return false; } catch (e) {} return !!globalThis.__fxqCard; })();
export const FXQ_CARD = CARD;
const CW = 128, AW = 512, AH = 640;   // 一格 128 px；圖集 4 欄×5 列
let ATLAS = null;
const CARD_FPS = [11, 4, 14, 8, 4];   // 每秒換幾張：火、雷快；冰、土慢
const CARD_LIFT = [0.12, 0, 0, 0, 0];   // 火的球心畫在圖的下半（火舌往上竄）→ 卡片沿流動方向抬高，讓球心在原點
const CARD_SZ = [0.88, 0.9, 0.68, 0.76, 0.92];   // 卡片大小：照 tests/fxq-bench.js cover 量到的畫面寬度對齊中畫質的球（雷、風的圖比較滿 → 縮多一點）
function paintCards() {
  const cv = typeof document !== 'undefined' ? document.createElement('canvas') : new OffscreenCanvas(AW, AH); cv.width = AW; cv.height = AH;
  const x = cv.getContext('2d', { willReadFrequently: true }); x.fillStyle = '#fff'; x.fillRect(3 * CW, 0, CW, AH);
  const css = c => '#' + c.getHexString();
  const poly = (pts, fill, stroke, lw) => { x.beginPath(); pts.forEach(([a, b], i) => (i ? x.lineTo(a, b) : x.moveTo(a, b))); x.closePath(); if (fill) { x.fillStyle = fill; x.fill(); } if (stroke) { x.strokeStyle = stroke; x.lineWidth = lw; x.lineJoin = 'miter'; x.stroke(); } };
  const circ = (cx, cy, r, fill) => { x.beginPath(); x.arc(cx, cy, r, 0, TAU); x.fillStyle = fill; x.fill(); };
  const star4 = (cx, cy, r, fill) => poly([[cx, cy - r], [cx + r * 0.25, cy - r * 0.25], [cx + r, cy], [cx + r * 0.25, cy + r * 0.25], [cx, cy + r], [cx - r * 0.25, cy + r * 0.25], [cx - r, cy], [cx - r * 0.25, cy - r * 0.25]], fill);
  // 火焰輪廓：下半是圓，上半是幾條往上竄的火舌（峰／谷交錯）
  const flame = (r, cy, tongues, h, R, sway) => { const pts = [];
    for (let i = 0; i <= 10; i++) { const a = Math.PI * i / 10; pts.push([Math.cos(a) * r, cy + Math.sin(a) * r]); }   // 右 → 下 → 左
    const n = tongues * 2; for (let i = 0; i <= n; i++) { const u = i / n, px = -r + 2 * r * u, peak = i % 2 === 1, top = peak ? cy - r - h * (0.55 + 0.45 * R()) * (1 - 0.55 * Math.abs(u - 0.5) * 2) : cy - r * (0.55 + 0.25 * R());
      pts.push([px + (peak ? sway * (cy - top) : 0), top]); }
    return pts; };
  for (let el = 0; el < 5; el++) {
    const [M, S, H, D] = pal4(el).map(css);
    for (let f = 0; f < 3; f++) {
      const R = rng(100 + el * 7 + f);
      x.save(); x.beginPath(); x.rect(f * CW, el * CW, CW, CW); x.clip(); x.translate(f * CW + CW / 2, el * CW + CW / 2); x.scale(CW / 2 * 0.94, CW / 2 * 0.94);   // 單位：±1＝格子邊（留一點邊）
      if (el === 0) {   // 火：暗紅外圈 → 橘 → 黃 → 白熱核，四層硬邊火舌，每張火舌高低、擺動不同
        const sw = (f - 1) * 0.12;
        poly(flame(0.5, 0.42, 3, 1.0, R, sw), D); poly(flame(0.4, 0.44, 3, 0.8, R, sw * 1.2), M); poly(flame(0.28, 0.47, 2, 0.55, R, sw * 1.4), S); circ(0, 0.5, 0.15, H);
        for (let i = 0; i < 3; i++) { const a = R() * 1.6 - 0.8, d = 0.62 + 0.25 * R(); poly([[Math.sin(a) * d, 0.45 - Math.cos(a) * d - 0.06], [Math.sin(a) * d + 0.05, 0.45 - Math.cos(a) * d], [Math.sin(a) * d, 0.45 - Math.cos(a) * d + 0.06], [Math.sin(a) * d - 0.05, 0.45 - Math.cos(a) * d]], i % 2 ? S : M); }
      } else if (el === 1) {   // 冰：六角星冰晶（長短尖交錯）＋內層反轉小星＋高光切面＋閃光
        const rot = f * 0.18, star = (r1, r2, a0) => { const p = []; for (let i = 0; i < 12; i++) { const a = a0 + i * Math.PI / 6, r = i % 2 ? r2 : (i % 4 ? r1 * 0.78 : r1); p.push([Math.sin(a) * r, -Math.cos(a) * r]); } return p; };
        poly(star(0.98, 0.36, rot), D); poly(star(0.86, 0.3, rot), M); poly(star(0.5, 0.2, rot + Math.PI / 6), S);
        poly([[0, -0.3], [0.26, -0.15], [0, 0], [-0.26, -0.15]], H); circ(0, 0, 0.1, H);
        for (let i = 0; i < 2; i++) { const a = R() * TAU, d = 0.55 + 0.3 * R(); star4(Math.cos(a) * d, Math.sin(a) * d, 0.12 + 0.06 * R(), H); }
      } else if (el === 2) {   // 雷：紫色雷球（暗紫外圈＋紫＋白芯）＋往外劈的鋸齒閃電（每張方向不同）
        circ(0, 0, 0.46, D); circ(0, 0, 0.4, S); circ(0, 0, 0.32, M); circ(-0.05, -0.05, 0.16, H);
        for (let i = 0; i < 4; i++) { const a = (i / 4 + R() * 0.2 + f * 0.13) * TAU, p = [[Math.cos(a) * 0.3, Math.sin(a) * 0.3]]; for (let s = 1; s <= 4; s++) { const r = 0.3 + 0.17 * s, j = (s % 2 ? 1 : -1) * (0.18 + 0.1 * R()); p.push([Math.cos(a + j) * r, Math.sin(a + j) * r]); }
          for (const [c, w] of [[D, 0.16], [M, 0.1], [H, 0.04]]) { x.beginPath(); p.forEach(([a1, b1], k) => (k ? x.lineTo(a1, b1) : x.moveTo(a1, b1))); x.strokeStyle = c; x.lineWidth = w; x.lineJoin = 'miter'; x.lineCap = 'butt'; x.stroke(); } }
      } else if (el === 3) {   // 風：三條綠色螺旋色帶（逗號形）繞白芯，每張轉 40°
        for (let i = 0; i < 3; i++) { const a0 = i * TAU / 3 + f * 0.7, band = (sc, wk) => { const o = [], inn = []; for (let s = 0; s <= 16; s++) { const u = s / 16, a = a0 + u * 2.5, rc = (0.22 + 0.62 * u) * sc, w = 0.3 * wk * Math.sin(Math.PI * Math.pow(u, 0.8)); o.push([Math.cos(a) * (rc + w / 2), Math.sin(a) * (rc + w / 2)]); inn.push([Math.cos(a) * (rc - w / 2), Math.sin(a) * (rc - w / 2)]); } return o.concat(inn.reverse()); };
          poly(band(1, 1.35), D); poly(band(1, 1), i % 2 ? S : M); poly(band(1.02, 0.35), H); }
        circ(0, 0, 0.2, S); circ(0, 0, 0.12, H);
      } else {   // 土：不規則岩塊（暗面／亮面兩塊切面）＋外圈繞的小石塊
        const n = 7, pts = []; for (let i = 0; i < n; i++) { const a = i / n * TAU + f * 0.25, r = 0.5 + 0.12 * R(); pts.push([Math.cos(a) * r, Math.sin(a) * r]); }
        poly(pts.map(([a, b]) => [a * 1.12, b * 1.12]), D); poly(pts, M);
        poly([pts[0], pts[1], pts[2], [0.05, 0.08]], D); poly([pts[4], pts[5], [-0.12, -0.12]], H); poly([[0.05, 0.08], pts[2], [-0.12, -0.12]], S);
        for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2 + f * 0.5 + 0.3, d = 0.8, s = 0.1 + 0.04 * R(); poly([[Math.cos(a) * d - s, Math.sin(a) * d], [Math.cos(a) * d, Math.sin(a) * d - s], [Math.cos(a) * d + s, Math.sin(a) * d + s * 0.4]], i % 2 ? S : D); }
      }
      x.restore();
    }
  }
  // 畫完就把像素拿出來、canvas 釋放：留著 2D canvas 在 SwiftShader 量測時會拖慢之後每一格（V0.3.14 量到 ice.nova 1.8 → 4.8 ms）
  const px = x.getImageData(0, 0, AW, AH).data; cv.width = cv.height = 1;
  ATLAS = new THREE.DataTexture(px, AW, AH, THREE.RGBAFormat); ATLAS.flipY = true; ATLAS.colorSpace = SRGB; ATLAS.generateMipmaps = false; ATLAS.minFilter = ATLAS.magFilter = THREE.LinearFilter; ATLAS.needsUpdate = true;
  return px;
}
// 卡片的外形：每個元素 3 張圖「看得到的像素」聯集，取 16 個方向的最遠距離 → 外切 16 邊形（比整張方形少畫很多透明像素；SwiftShader 量到填色是主要成本）
// 回傳格子座標（0～1，左上原點）的多邊形頂點
function cardHull(px, el) {
  const ND = 16, mx = new Array(ND).fill(0.02), dirs = []; for (let k = 0; k < ND; k++) { const a = k / ND * TAU; dirs.push([Math.cos(a), Math.sin(a)]); }
  for (let f = 0; f < 3; f++) for (let yy = 0; yy < CW; yy += 1) for (let xx = 0; xx < CW; xx += 1) {
    if (px[((el * CW + yy) * AW + f * CW + xx) * 4 + 3] < 100) continue;
    const u = (xx + 0.5) / CW - 0.5, v = (yy + 0.5) / CW - 0.5;
    for (let k = 0; k < ND; k++) { const d = u * dirs[k][0] + v * dirs[k][1]; if (d > mx[k]) mx[k] = d; } }
  const pts = [];
  for (let k = 0; k < ND; k++) { const [a1, b1] = dirs[k], [a2, b2] = dirs[(k + 1) % ND], c1 = Math.min(0.5, mx[k] + 1.5 / CW), c2 = Math.min(0.5, mx[(k + 1) % ND] + 1.5 / CW), det = a1 * b2 - a2 * b1;
    pts.push([clamp((c1 * b2 - c2 * b1) / det, -0.5, 0.5) + 0.5, clamp((a1 * c2 - a2 * c1) / det, -0.5, 0.5) + 0.5]); }
  return pts;
}
// 卡片幾何：三片平面（外形＝上面的 16 邊形）繞 Y 轉 0／60／120°；第 s 個狀態：第 i 片顯示第 (s+i)%3 張 → 每個元素 3 個狀態，換圖＝換幾何（不用上傳任何資料）
G.card = [];
if (CARD) {
  const px = paintCards();
  const WU = 3.5 / 4, WV = 0.5;   // 白色那欄的中心
  for (const k in G) if (k !== 'card') { const g = G[k], n = g.attributes.position.count, uv = new Float32Array(n * 2); for (let i = 0; i < n; i++) { uv[i * 2] = WU; uv[i * 2 + 1] = WV; } g.setAttribute('uv', new THREE.BufferAttribute(uv, 2)); }
  for (let el = 0; el < 5; el++) { G.card[el] = []; const hull = cardHull(px, el);
    for (let s = 0; s < 3; s++) { const P = [], U = [];
      for (let i = 0; i < 3; i++) { const a = i * Math.PI / 3, c = Math.cos(a), sn = Math.sin(a), fr = (s + i) % 3;
        const vtx = ([fx, fy]) => { const h = fx - 0.5, y = 0.5 - fy; P.push(h * c, y, -h * sn); U.push((fr * CW + fx * CW) / AW, 1 - (el * CW + fy * CW) / AH); };   // 本地 XY 平面轉 a 角（繞 Y）；flipY：圖的上緣＝v 1
        for (let k = 0; k < hull.length; k++) { vtx([0.5, 0.5]); vtx(hull[k]); vtx(hull[(k + 1) % hull.length]); } }
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(new Array(P.length).fill(1), 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2)); g.computeBoundingSphere();
      G.card[el].push(g); } }
}

// ───────────── 一層實例網格（一層＝一個 draw call）─────────────
const _m = new THREE.Matrix4(), _p = new V3(), _s = new V3(), _q = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _e = new THREE.Euler(), _v = new V3(), _w = new V3(), _u = new V3();
const YUP = new V3(0, 1, 0), ZAX = new V3(0, 0, 1), XAX = new V3(1, 0, 0), QFLIP = new THREE.Quaternion().setFromAxisAngle(XAX, Math.PI);
class Layer {
  constructor(geo, cap, o = {}) {
    const m = new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, opacity: 1, depthWrite: o.dw ?? true, depthTest: o.dt ?? true, side: o.side ?? THREE.DoubleSide, forceSinglePass: true, toneMapped: false, fog: false });
    if (CARD && o.card) { m.map = ATLAS; m.alphaTest = o.at ?? 0.002; }   // V0.3.14 低畫質球狀物：圖集＋alphaTest（卡片層 0.5＝硬邊、不用排序）。只有球狀物用這支程式；其他招式照舊（量到全部都掛圖集，每一招每格多 0.1～0.3 ms）   // forceSinglePass：透明雙面材質 three.js 預設會分正反兩次畫（2 個 draw call）→ 一次畫完（平塗不需要分面排序）
    const me = new THREE.InstancedMesh(geo, m, cap); me.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    me.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(cap * 3), 3).setUsage(THREE.DynamicDrawUsage);
    me.frustumCulled = false; me.count = 0; me.visible = false; me.renderOrder = o.ro ?? 0;
    this.mesh = me; this.cap = cap; this.n = 0; this.ro = o.ro ?? 0; this.op = o.op ?? 1;
  }
  begin() { this.n = 0; return this; }
  // 放一個實例：位置、旋轉（四元數）、縮放、顏色（乘上 k）
  put(x, y, z, q, sx, sy, sz, c, k = 1) {
    if (this.n >= this.cap || !(sx * sy * sz > 1e-7 || sx * sy * sz < -1e-7)) return;
    _p.set(x, y, z); _s.set(sx, sy, sz); _m.compose(_p, q, _s); _m.toArray(this.mesh.instanceMatrix.array, this.n * 16);
    const a = this.mesh.instanceColor.array, i = this.n * 3; a[i] = c.r * k; a[i + 1] = c.g * k; a[i + 2] = c.b * k; this.n++;
  }
  end() { const me = this.mesh; me.count = this.n; me.visible = this.n > 0; if (this.n) { me.instanceMatrix.needsUpdate = true; me.instanceColor.needsUpdate = true; } }
  alpha(a) { this.mesh.material.opacity = this.op * clamp(a, 0, 1); }
}
// 旋轉小工具（寫進共用的 _q，put 完就可以再用）
const qAxis = (ax, a) => _q.setFromAxisAngle(ax, a);
const qDir = d => (d.y < -0.99999 ? _q.set(1, 0, 0, 0) : _q.setFromUnitVectors(YUP, d));   // +Y 轉到 d
const qEul = (x, y, z) => _q.setFromEuler(_e.set(x, y, z));
const QI = new THREE.Quaternion();

// ───────────── 物件池：同一招的整組（群組＋各層）收回重用 ─────────────
const POOL = new Map();
function take(key, build) {
  const a = POOL.get(key); let R = a && a.pop();
  if (!R) { R = build(); R.key = key; R.obj = R.obj || new THREE.Group(); if (!R.inner) R.inner = new THREE.Group(); if (!R.inner.parent) R.obj.add(R.inner); for (const L of R.L) (L.parent || R.inner).add(L.mesh); }
  const o = R.obj; o.position.set(0, 0, 0); o.quaternion.identity(); o.scale.set(1, 1, 1); o.visible = true; o.renderOrder = 0; R.inner.position.set(0, 0, 0); R.inner.quaternion.identity(); R.inner.scale.set(1, 1, 1);
  for (const L of R.L) { const me = L.mesh, m = me.material; me.renderOrder = L.ro; me.count = 0; me.visible = false; m.opacity = L.op; m.stencilWrite = false; m.stencilRef = 0; m.stencilFunc = THREE.AlwaysStencilFunc; m.stencilFail = m.stencilZFail = m.stencilZPass = THREE.KeepStencilOp; }
  return R;
}
function give(R) {
  R.obj.removeFromParent(); let a = POOL.get(R.key); if (!a) POOL.set(R.key, a = []);
  if (a.length < 6) a.push(R); else for (const L of R.L) L.mesh.material.dispose();   // 幾何是共用的，不釋放
}
// 包成遊戲要的介面：update(t, dt, state)；opts.scale；dispose 收回池子
function handle(R, opts, upd, extra) {
  let dead = false; R.obj.scale.setScalar(opts.scale ?? 1);
  return Object.assign({ obj: R.obj, update(t, dt, st) { if (dead) return false; return upd(t, dt || 1 / 60, st || {}) !== false; }, dispose() { if (dead) return; dead = true; give(R); } }, extra || {});
}
const L = (geo, cap, o) => new Layer(geo, cap, o);
// 每次施放的小變化（seed → 整組繞 Y 轉一個角度，碎片位置不會每次都一樣）
const spin = (R, seed) => { if (seed != null) R.inner.rotation.y = (seed * 2.399) % TAU; };
// 世界方向 → obj 的本地方向（精美版的 state.dir 是世界方向）
const _wq = new THREE.Quaternion();
function toLocal(obj, d, out) { obj.getWorldQuaternion(_wq); _wq.invert(); return out.copy(d).applyQuaternion(_wq).normalize(); }
// 事先算好的亂數表（每招建立時算一次）
function table(n, seed, f) { const r = rng(seed), a = []; for (let i = 0; i < n; i++) a.push(f(r, i)); return a; }
const unit = r => { const z = r() * 2 - 1, a = r() * TAU, s = Math.sqrt(1 - z * z); return new V3(Math.cos(a) * s, z, Math.sin(a) * s); };

// ───────────── 大小校正：快速版每一招整組再乘的倍數，讓畫面上的大小跟精美版差不多（tests/fxq-bench.js cover 量兩版的外框寬高來調）─────────────
const SIZE = {
  orb: [2.1, 1.7, 2.0, 2.4, 1.6], bolt: [1.2, 2.4, 1.3, 2.0, 2.5], explosion: [1.1, 1.7, 2.0, 1.2, 0.9], nova: [0.85, 1.45, 1.4, 1.35, 0.6],
  pillar: [1, 1.4, 1.6, 1, 1.1], vortex: [1.1, 1.6, 0.85, 1.55, 1.65], vortexW: [1, 1, 1.6, 1.5, 1.55], meteor: [2.0, 0.4, 1.3, 2.2, 2.8],
  fusedOrb: 1.6, steam: 1.55, plasma: 1, icestorm: 1.2, lava: 0.95, glacier: 1.05, magnet: 1.0, quake: 0.6, blizzard: 0.85,
  cloud: 0.8, ultimate: 2.2, burst: 0.95, sixseven: 1.4, thrust: 0.65, dome: 1.35,
};
const sized = (R, k) => { R.inner.scale.setScalar(k); return R; };

// ───────────── 元素的「碎片」：每個元素用什麼形狀當主體 ─────────────
// fire＝菱形火舌、ice＝六角冰晶、thunder＝閃電、wind＝色帶、earth＝岩塊
const PIECE = [G.gem, G.crystal, G.zig, G.band, G.rock];
const SPARK = [G.chip, G.gem, G.chip, G.gem, G.chip];

// ================================================================ 元素招式
// 手上的球／融合球的核心（球心在原點、直徑約 1）
function orbParts(el, mob, solid = false) {   // solid：低畫質也用真 3D（V0.3.23 鏡頭模式手上的球）
  if (CARD && !solid) return [L(G.card[el][0], 1, { ro: 3, at: 0.5, card: true })];   // V0.3.14 低畫質：只有一層卡片星（1 個 draw call；小火星、閃光畫在圖裡）
  return [L(el === 3 ? G.ball : el === 4 ? G.rock : G.ball, 2, { ro: 2 }), L(PIECE[el], mob ? 7 : 9, { ro: 3 }), L(SPARK[el], mob ? 4 : 6, { ro: 4 })];
}
// V0.3.14 低畫質卡片球：星形軸對準流動方向（手上＝往上；丟出去＝往後拖），繞軸慢轉；換圖＝換幾何（三片錯開相位）
function cardDraw(R, el, t, flowL, heat, k) {
  const cd = R.L[0];
  cd.mesh.geometry = G.card[el][Math.floor(t * CARD_FPS[el] + R.T[0].ph * 3) % 3];
  const sz = CARD_SZ[el] * (el === 0 ? 1 + 0.15 * heat : 1) * k, lift = CARD_LIFT[el] * sz, spinA = t * (el === 3 ? 3.2 : el === 1 ? 0.6 : 1.4);
  _q2.copy(qDir(flowL)).multiply(qAxis(YUP, spinA));
  cd.begin(); cd.put(flowL.x * lift, flowL.y * lift, flowL.z * lift, _q2, sz, sz, sz, WHITE); cd.end();
}
// 2026-12-18 火球變白修正：亮白小芯要「偏向鏡頭」才看得到（芯藏在金橘核心裡面就看不到）→ 核心層畫的時候記下這一格的鏡頭，下一格換成核心所在群組的本地方向
const _cw = new V3(), _cq = new THREE.Quaternion();
function camHook(R) { const me = R.L[0].mesh; if (!me.userData.camHook) { me.userData.camHook = true; me.onBeforeRender = (r, sc, cam) => { R.cam = cam; }; } }
function camL(R, out) {   // 鏡頭方向（核心所在 inner 群組的本地座標、單位向量）；還沒畫過＝沒有鏡頭 → null
  if (!R.cam) return null; R.inner.getWorldPosition(_cw); R.cam.getWorldPosition(out).sub(_cw); if (out.lengthSq() < 1e-10) return null;
  R.inner.getWorldQuaternion(_cq); return out.applyQuaternion(_cq.invert()).normalize();
}
function orbDraw(R, el, t, flowL, heat, k = 1, solid = false) {
  if (CARD && !solid) return cardDraw(R, el, t, flowL, heat, k);
  const [core, pc, sp] = R.L, [M, S, H, D] = pal4(el), T = R.T;
  core.begin(); pc.begin(); sp.begin();
  if (el === 0) {   // 火：金橘核心＋偏向鏡頭的白熱小芯＋往上（飛行時往後）竄的菱形火舌；每 3 片有 1 片往四周、往下包住核心（橘紅／暗紅）
    // 2026-12-18 修「火球常常變白」：以前核心整顆用高光色 H（米白、幾乎整顆球）、火舌全部往上竄 → 球中間下半部沒有橘色，看起來是米白低多邊形球
    core.put(0, 0, 0, qEul(t * 2, t * 3, 0), 0.2 * k, 0.2 * k, 0.2 * k, S);
    { const c = camL(R, _u); const o = c ? 0.13 * k : 0; core.put(c ? c.x * o : 0, c ? c.y * o : 0, c ? c.z * o : 0, qEul(t * 3, t * 2, 0), 0.09 * k, 0.09 * k, 0.09 * k, H); }
    for (let i = 0; i < pc.cap; i++) { const p = T[i], f = 0.75 + 0.25 * Math.sin(t * 17 + p.ph * 9), wrap = i % 3 === 0, ln = (wrap ? 0.17 + 0.08 * p.a : 0.2 + 0.2 * p.a) * f * (1 + 0.4 * heat) * k;
      if (wrap) { _v.copy(p.d).addScaledVector(flowL, -p.d.dot(flowL)); if (_v.lengthSq() < 1e-4) _v.set(1, 0, 0); _v.normalize().addScaledVector(flowL, -0.45).normalize(); }   // 包下半部：往側邊、稍微往下（跟流動方向相反）
      else _v.copy(flowL).multiplyScalar(1.2).add(_w.copy(p.d).multiplyScalar(0.8)).normalize();
      qDir(_v); const b = wrap ? 0.1 * k : 0.14 * k, pd = wrap ? _v : p.d;
      pc.put(pd.x * b + _v.x * ln * 0.7, pd.y * b + _v.y * ln * 0.7, pd.z * b + _v.z * ln * 0.7, _q, ln * 0.85, ln, ln * 0.85, wrap ? (i % 2 ? D : M) : i % 2 ? M : S); }
    for (let i = 0; i < sp.cap; i++) { const p = T[i], e = (t * (0.9 + p.a) + p.ph) % 1, r = (0.2 + 0.4 * e) * k; _v.copy(flowL).multiplyScalar(r).addScaledVector(p.d, 0.12 * k);
      sp.put(_v.x, _v.y, _v.z, qEul(t * 7 + i, i, 0), 0.03 * (1 - e) * k, 0.03 * (1 - e) * k, 0.03 * (1 - e) * k, S); }
  } else if (el === 1) {   // 冰：冰藍多面核＋放射的六角冰晶，整組慢轉
    core.put(0, 0, 0, qEul(t * 0.6, t * 0.9, 0.3), 0.21 * k, 0.21 * k, 0.21 * k, M);
    for (let i = 0; i < pc.cap; i++) { const p = T[i]; _v.copy(p.d).applyAxisAngle(YUP, t * 0.7); qDir(_v); const s = (0.07 + 0.04 * p.a) * k, ln = (0.22 + 0.12 * p.a) * k;
      pc.put(_v.x * 0.1 * k, _v.y * 0.1 * k, _v.z * 0.1 * k, _q, s, ln, s, i % 3 ? S : H); }
    for (let i = 0; i < sp.cap; i++) { const a = t * 2 + i / sp.cap * TAU, r = 0.38 * k; sp.put(Math.cos(a) * r, Math.sin(a * 1.3 + i) * 0.1 * k, Math.sin(a) * r, qAxis(YUP, a), 0.025 * k, 0.06 * k, 0.025 * k, H); }
  } else if (el === 2) {   // 雷：白芯＋從中心往外的閃電（每 0.06 秒換一個方向，一閃一閃）
    core.put(0, 0, 0, qEul(t * 5, t * 3, 0), 0.16 * k, 0.16 * k, 0.16 * k, M);   // 2026-12-18：核心改電紫（以前整顆白芯 H 太白）＋偏向鏡頭的白色小芯
    { const c = camL(R, _u); const o = 0.1 * k; core.put(c ? c.x * o : 0, c ? c.y * o : 0, c ? c.z * o : 0, qEul(t * 7, t * 4, 0), 0.08 * k, 0.08 * k, 0.08 * k, H); }
    const st = Math.floor(t / 0.06);
    for (let i = 0; i < Math.min(pc.cap, 5); i++) { const p = T[(i * 7 + st * 3) % T.length]; qDir(p.d); const ln = (0.3 + 0.18 * p.a) * k;
      pc.put(0, 0, 0, _q, (st + i) % 2 ? ln : -ln, ln, ln, i % 2 ? M : S); }
    for (let i = 0; i < sp.cap; i++) { const a = t * 4 + i / sp.cap * TAU, r = 0.3 * k; sp.put(Math.cos(a) * r, Math.sin(a * 2 + i) * 0.12 * k, Math.sin(a) * r, qEul(t * 9, i, 0), 0.03 * k, 0.03 * k, 0.03 * k, M); }
  } else if (el === 3) {   // 風：三圈傾斜的色帶繞著小白芯快轉
    core.put(0, 0, 0, QI, 0.08 * k, 0.08 * k, 0.08 * k, H);
    for (let i = 0; i < 3; i++) { _q2.setFromEuler(_e.set(0.5 * (i - 1), 0, 0.35 * (i - 1))); qAxis(YUP, t * (7 + i) + i * 2.1); _q2.multiply(_q); const r = (0.22 + 0.06 * i) * k;
      pc.put(0, -0.06 * k, 0, _q2, r, r * 0.8, r, i === 2 ? S : M); }   // 2026-12-18：內兩圈主綠、只有最外圈淡綠（以前中間那圈淡綠＋白芯 → 球心看起來白白的）
    for (let i = 0; i < sp.cap; i++) { const a = -t * 6 + i / sp.cap * TAU, r = 0.36 * k; sp.put(Math.cos(a) * r, (i % 3 - 1) * 0.1 * k, Math.sin(a) * r, qEul(0, -a, Math.PI / 2), 0.02 * k, 0.07 * k, 0.02 * k, M); }
  } else {   // 土：岩核慢轉＋繞圈的小石塊
    core.put(0, 0, 0, qEul(t * 0.8, t * 0.5, 0), 0.24 * k, 0.24 * k, 0.24 * k, M);
    for (let i = 0; i < pc.cap; i++) { const p = T[i], a = t * (1.2 + 0.3 * p.a) + p.ph * TAU, r = (0.34 + 0.06 * p.a) * k, s = (0.05 + 0.03 * p.a) * k;
      pc.put(Math.cos(a) * r, (p.d.y * 0.38) * k, Math.sin(a) * r, qEul(t * 2 + i, i, 0), s, s, s, i % 3 ? S : D); }
    for (let i = 0; i < sp.cap; i++) { const a = -t * 1.7 + i / sp.cap * TAU, r = 0.42 * k; sp.put(Math.cos(a) * r, 0.04 * (i % 2) * k, Math.sin(a) * r, qEul(t * 3, i, 1), 0.025 * k, 0.025 * k, 0.025 * k, S); }
  }
  core.end(); pc.end(); sp.end();
}
const orbTab = seed => table(12, seed, r => ({ d: unit(r), a: r(), ph: r() }));
export function createOrb(opts = {}) {
  const el = clamp(opts.el ?? 0, 0, 4) | 0, mob = !!opts.mobile, sol = CARD && !!opts.solid;   // opts.solid：低畫質也不用卡片（V0.3.23 鏡頭模式手上的球要真 3D）
  const R = sized(take('orb' + el + mob + (sol ? 's' : ''), () => ({ L: orbParts(el, mob, sol), T: orbTab(11 + el) })), SIZE.orb[el]); camHook(R);
  const flowL = new V3(0, 1, 0), dl = new V3(); let fly = 0;
  return handle(R, opts, (t, dt, st) => {
    fly += ((st.flying ? 1 : 0) - fly) * Math.min(1, dt * 7);
    if (st.dir && fly > 0.01) { toLocal(R.obj, st.dir, dl).negate(); flowL.set(0, 1, 0).lerp(dl, fly).normalize(); } else flowL.set(0, 1, 0);
    orbDraw(R, el, t, flowL, st.heat ?? 0, 1, sol);
  });
}
// 射擊用的彈（沿 dir 飛）：頭＋往後的一串碎片
export function createBolt(opts = {}) {
  const el = clamp(opts.el ?? 0, 0, 4) | 0, mob = !!opts.mobile;
  const R = take('bolt' + el + mob, () => ({ L: [L(el === 4 ? G.rock : el === 1 ? G.crystal : G.gem, el === 0 ? 2 : 1, { ro: 3 }), L(el === 2 ? G.zig : el === 3 ? G.band : PIECE[el] === G.rock ? G.rock : G.gem, mob ? 5 : 7, { ro: 2 })], T: orbTab(31 + el) })); sized(R, SIZE.bolt[el]);
  const wd = new V3(1, 0, 0), dl = new V3(); if (opts.dir) wd.copy(opts.dir).normalize();
  return handle(R, opts, (t, dt, st) => {
    if (st.dir) wd.copy(st.dir); toLocal(R.obj, wd, dl); const [head, tr] = R.L, [M, S, H, D] = pal4(el), T = R.T;
    head.begin(); tr.begin(); qDir(dl);
    if (el === 4) head.put(0, 0, 0, qEul(t * 6, t * 4, 0), 0.16, 0.16, 0.16, M);
    else if (el === 1) { qDir(dl); head.put(-dl.x * 0.2, -dl.y * 0.2, -dl.z * 0.2, _q, 0.09, 0.42, 0.09, H); }
    else if (el === 0) { head.put(0, 0, 0, _q, 0.13, 0.3, 0.13, S); head.put(dl.x * 0.17, dl.y * 0.17, dl.z * 0.17, _q, 0.09, 0.14, 0.09, H); }   // 2026-12-18 火：彈頭金橘、白熱只留尖端（以前整個彈頭白色 H）
    else head.put(0, 0, 0, _q, 0.13, 0.3, 0.13, H);
    for (let i = 0; i < tr.cap; i++) { const p = T[i], e = i / tr.cap, back = 0.18 + e * 0.75, w = (1 - e * 0.7);
      _w.copy(p.d).multiplyScalar(0.05 * Math.sin(t * 20 + i));
      if (el === 2) { qDir(dl); const st2 = Math.floor(t / 0.05) + i; tr.put(-dl.x * (back + 0.2) + _w.x, -dl.y * (back + 0.2) + _w.y, -dl.z * (back + 0.2) + _w.z, _q, st2 % 2 ? 0.5 * w : -0.5 * w, 0.35, 0.5 * w, i % 2 ? M : S); }
      else if (el === 3) { _q2.copy(qDir(dl)); _q2.multiply(qAxis(YUP, t * 14 + i)); tr.put(-dl.x * back, -dl.y * back, -dl.z * back, _q2, 0.18 * w, 0.4, 0.18 * w, i % 2 ? M : S); }
      else { qDir(dl); const s = 0.1 * w; tr.put(-dl.x * back + _w.x, -dl.y * back + _w.y, -dl.z * back + _w.z, el === 4 ? qEul(t * 5 + i, i, 0) : _q, el === 4 ? s * 0.8 : s, el === 4 ? s * 0.8 : 0.16 * w, el === 4 ? s * 0.8 : s, i % 3 === 2 ? D : i % 2 ? S : M); }
    }
    head.end(); tr.end();
  });
}
// 爆炸：白芯一閃→碎片放射飛出（邊飛邊縮小）＋一圈細環
const EXPL_F = [48, 36, 31, 31, 35];   // 精美版量到的壽命（格數）：火 0.8 秒、冰 0.6、雷 0.517、風 0.517、土 0.583
export function createExplosion(opts = {}) {
  const el = clamp(opts.el ?? 0, 0, 4) | 0, mob = !!opts.mobile, LIFE = F(EXPL_F[el]);
  const R = take('ex' + el + mob, () => ({ L: [L(G.ball, 1, { ro: 4 }), L(PIECE[el], mob ? 10 : 14, { ro: 3 }), L(SPARK[el], mob ? 6 : 10, { ro: 3 }), L(G.ringT, 1, { ro: 2 })], T: table(16, 41 + el, r => ({ d: unit(r), a: r(), ph: r() })) })); sized(R, SIZE.explosion[el]);
  spin(R, opts.seed); const nrm = new V3(0, 0, 1).copy(opts.normal || ZAX).normalize(), qr = new THREE.Quaternion().setFromUnitVectors(YUP, nrm);
  return handle(R, opts, (t) => {
    if (t >= LIFE) return false;
    const e = t / LIFE, [core, pc, sp, ring] = R.L, [M, S, H, D] = pal4(el), T = R.T, Rm = el === 4 ? 0.7 : 0.62;
    core.begin(); pc.begin(); sp.begin(); ring.begin();
    const cs = 0.42 * eOut(t / 0.07) * (1 - sstep(0.05, 0.45, e));
    core.put(0, 0, 0, qEul(t * 4, t * 3, 0), cs, cs, cs, el === 4 ? S : H);
    for (let i = 0; i < pc.cap; i++) { const p = T[i], d = Rm * (0.55 + 0.45 * p.a) * eOut3(e * 1.35), sz = (1 - sstep(0.35, 1, e)) * (0.7 + 0.5 * p.a);
      if (el === 3) { const r = d * 1.1; _q2.copy(qDir(p.d)); pc.put(0, 0, 0, qAxis(p.d, t * 9 + i).multiply(_q2), r * sz, r * 0.6 * sz, r * sz, i % 2 ? M : S); continue; }
      qDir(p.d); const ln = el === 2 ? d * 1.1 : (0.14 + 0.12 * p.a) * sz, wd = el === 2 ? (i % 2 ? ln : -ln) : el === 4 ? ln : ln * 0.8;
      const off = el === 2 ? 0 : d; pc.put(p.d.x * off, p.d.y * off, p.d.z * off, el === 4 ? qEul(t * 6 + i, i, 0) : _q, wd, ln * (el === 1 ? 1.6 : 1), wd, i % 4 === 3 ? D : i % 2 ? M : S); }
    for (let i = 0; i < sp.cap; i++) { const p = T[15 - i], d = Rm * 1.25 * eOut(e * 1.2) * (0.7 + 0.3 * p.a), s = 0.035 * (1 - e); qDir(p.d);
      sp.put(p.d.x * d, p.d.y * d, p.d.z * d, _q, s, s * (el === 1 || el === 3 ? 2.2 : 1), s, S); }
    const rr = Rm * 1.35 * eOut(e * 1.6); ring.put(0, 0, 0, qr, rr, rr, rr, el === 4 ? H : S); ring.alpha(1 - sstep(0.4, 0.9, e));
    core.end(); pc.end(); sp.end(); ring.end();
  });
}
// 衝擊環：地上一圈往外擴的硬邊環＋環的前緣冒出元素碎片
const NOVA_F = [69, 63, 60, 60, 63];
export function createNova(opts = {}) {
  const el = clamp(opts.el ?? 0, 0, 4) | 0, mob = !!opts.mobile, LIFE = F(NOVA_F[el]), RR = 1.75;
  const R = take('nv' + el + mob, () => ({ L: [L(G.ring, 2, { ro: 1 }), L(PIECE[el], mob ? 12 : 18, { ro: 3 }), L(SPARK[el], mob ? 8 : 12, { ro: 3 })], T: table(18, 51 + el, r => ({ a: r(), b: r(), ph: r() })) })); sized(R, SIZE.nova[el]);
  spin(R, opts.seed); const nrm = new V3().copy(opts.normal || YUP).normalize(); R.inner.quaternion.setFromUnitVectors(YUP, nrm);
  return handle(R, opts, (t) => {
    if (t >= LIFE) return false;
    const e = t / LIFE, [ring, pc, sp] = R.L, [M, S, H, D] = pal4(el), T = R.T, r0 = RR * eOut3(e * 1.25);
    ring.begin(); pc.begin(); sp.begin();
    ring.put(0, 0.01, 0, QI, r0, 1, r0, M); const r1 = RR * 0.82 * eOut3(Math.max(0, e - 0.08) * 1.25); ring.put(0, 0.02, 0, QI, r1, 1, r1, S); ring.alpha(1 - sstep(0.55, 1, e));
    const n = pc.cap;
    for (let i = 0; i < n; i++) { const p = T[i], a = (i + p.a * 0.5) / n * TAU, ca = Math.cos(a), sa = Math.sin(a), rr = r0 * (0.9 + 0.1 * p.b), life = sstep(0, 0.15, e) * (1 - sstep(0.5, 1, e)), h = (0.25 + 0.3 * p.b) * life;
      if (el === 2) { pc.put(ca * rr, 0, sa * rr, qAxis(YUP, a + t * 30), i % 2 ? h * 1.4 : -h * 1.4, h * 1.4, h * 1.4, i % 2 ? M : H); continue; }
      if (el === 3) { const s = h * 0.9; pc.put(ca * rr, 0.05, sa * rr, qAxis(YUP, -a + t * 6), s, s * 0.7, s, i % 2 ? M : S); continue; }
      if (el === 4) { const s = 0.12 * life * (0.7 + 0.6 * p.b); pc.put(ca * rr, s + 0.3 * Math.sin(Math.PI * clamp(e * 1.6 - p.a * 0.2, 0, 1)), sa * rr, qEul(t * 5 + i, a, 0), s, s, s, i % 3 ? M : D); continue; }
      _v.set(ca * 0.35, 1, sa * 0.35).normalize(); qDir(_v); const w = el === 1 ? 0.07 : 0.09;
      pc.put(ca * rr, el === 1 ? 0 : h * 0.6, sa * rr, _q, w * life * 1.5, h, w * life * 1.5, i % 4 === 3 ? D : i % 2 ? M : S); }
    for (let i = 0; i < sp.cap; i++) { const p = T[i], a = p.ph * TAU, rr = r0 * (0.6 + 0.5 * p.a), y = 0.6 * p.b * Math.sin(Math.PI * e), s = 0.03 * (1 - e);
      sp.put(Math.cos(a) * rr, y, Math.sin(a) * rr, qEul(t * 6, a, 0), s, s * 1.6, s, el === 4 ? S : H); }
    ring.end(); pc.end(); sp.end();
  });
}
// 光柱：從地面衝上來的元素柱（高 3）＋底部圓環；0.15 秒長出、最後 0.4 秒收掉
const PIL_F = [124, 121, 121, 121, 121];
export function createPillar(opts = {}) {
  const el = clamp(opts.el ?? 0, 0, 4) | 0, mob = !!opts.mobile, LIFE = F(PIL_F[el]), HT = opts.height ?? 3;
  const R = take('pl' + el + mob, () => ({ L: [L(el === 1 ? G.crystal : el === 4 ? G.rock : G.tube, el === 1 ? 5 : el === 4 ? 7 : 2, { ro: 2 }), L(PIECE[el], mob ? 10 : 14, { ro: 3 }), L(G.ring, 2, { ro: 1 })], T: table(16, 61 + el, r => ({ a: r(), b: r(), ph: r() })) })); sized(R, SIZE.pillar[el]);
  spin(R, opts.seed);
  return handle(R, opts, (t) => {
    if (t >= LIFE) return false;
    const [col, pc, ring] = R.L, [M, S, H, D] = pal4(el), T = R.T, g = eOut3(t / 0.15), out = 1 - sstep(LIFE - 0.4, LIFE, t), k = g * out;
    col.begin(); pc.begin(); ring.begin();
    if (el === 1) { for (let i = 0; i < col.cap; i++) { const p = T[i], a = i / col.cap * TAU, r = i ? 0.22 : 0, h = (i ? 1.1 + 0.6 * p.a : 2.3) * k, w = (i ? 0.13 : 0.22) * Math.min(1, k * 2); col.put(Math.cos(a) * r, 0, Math.sin(a) * r, i ? qEul(Math.sin(a) * 0.35, 0, -Math.cos(a) * 0.35) : QI, w, h, w, i % 2 ? M : S); } }
    else if (el === 4) { for (let i = 0; i < col.cap; i++) { const p = T[i], y = (i / col.cap) * HT * 0.8 * k, s = (0.32 - i * 0.025) * Math.min(1, k * 1.5); col.put(Math.sin(i * 2.1) * 0.06, y, Math.cos(i * 2.1) * 0.06, qEul(i, t * 0.6 + i, 0), s, s, s, i % 2 ? M : D); } }
    else { const w = 0.36 * (el === 2 ? 0.4 : 0.75) * Math.min(1, k * 1.3) * (el === 2 ? 0.8 + 0.4 * Math.sin(t * 40) : 1); col.put(0, 0, 0, qAxis(YUP, t * 3), w, HT * k, w, el === 3 ? M : el === 2 ? H : S); col.put(0, 0, 0, qAxis(YUP, -t * 2), w * 0.45, HT * k * 1.02, w * 0.45, H); }
    for (let i = 0; i < pc.cap; i++) { const p = T[i], u = ((t * (0.8 + 0.5 * p.a) + p.ph) % 1), y = u * HT * k, a = p.ph * TAU + t * (el === 3 ? 6 : 2.5), r = (el === 3 ? 0.45 : 0.3) * (0.8 + 0.4 * p.b) * (el === 3 ? 0.6 + 0.6 * u : 1);
      if (el === 2) { const st = Math.floor(t / 0.05) + i; pc.put(Math.cos(a) * r * 0.5, y * 0.85, Math.sin(a) * r * 0.5, qAxis(YUP, st * 1.7), st % 2 ? 0.7 * k : -0.7 * k, 0.7 * k, 0.7 * k, i % 2 ? M : S); continue; }
      if (el === 3) { const s = r * k; pc.put(0, y * 0.9, 0, qAxis(YUP, a), s, s * 0.8, s, i % 2 ? M : S); continue; }
      if (el === 4) { const s = 0.06 * (1 - u) * k; pc.put(Math.cos(a) * r * 1.4, y * 0.8, Math.sin(a) * r * 1.4, qEul(t * 4 + i, i, 0), s, s, s, S); continue; }
      const s = (1 - u) * k, ln = (el === 1 ? 0.12 : 0.22) * s; pc.put(Math.cos(a) * r, y, Math.sin(a) * r, QI, ln * 0.6, ln * (el === 1 ? 1.5 : 1.3), ln * 0.6, i % 3 === 2 ? D : i % 2 ? M : S); }
    const rr = (0.55 + 0.25 * eOut(t / 0.3)) * k; ring.put(0, 0.01, 0, QI, rr, 1, rr, M); ring.put(0, 0.015, 0, QI, rr * 0.7, 1, rr * 0.7, S);
    col.end(); pc.end(); ring.end();
  });
}
// 漩渦：一層層色帶疊成漏斗（下窄上寬）快轉＋碎片沿著螺旋往上吸
const VOR_F = [188, 169, 169, 169, 169];
export function createVortex(opts = {}) {
  const el = clamp(opts.el ?? 0, 0, 4) | 0, mob = !!opts.mobile, LIFE = F(VOR_F[el]), H = 2.2, R0 = 0.09 * SIZE.vortexW[el], R1 = 0.64 * SIZE.vortexW[el];
  const R = take('vx' + el + mob, () => ({ L: [L(G.band, mob ? 6 : 8, { ro: 2 }), L(el === 3 ? G.gem : PIECE[el] === G.band ? G.gem : PIECE[el], mob ? 8 : 12, { ro: 3 })], T: table(14, 71 + el, r => ({ a: r(), b: r(), ph: r() })) })); sized(R, SIZE.vortex[el]);
  spin(R, opts.seed);
  return handle(R, opts, (t) => {
    if (t >= LIFE) return false;
    const [bd, pc] = R.L, [M, S, H2, D] = pal4(el), T = R.T, k = eOut3(t / 0.25) * (1 - sstep(LIFE - 0.45, LIFE, t));
    bd.begin(); pc.begin();
    for (let i = 0; i < bd.cap; i++) { const u = i / (bd.cap - 1), y = u * H * k, r = (R0 + (R1 - R0) * Math.pow(u, 1.3)) * k + 0.02; bd.put(0, y, 0, qAxis(YUP, -t * (9 - 3 * u) - i * 1.3), r, r * 0.9, r, el === 4 ? (i % 2 ? S : D) : i % 2 ? S : M); }
    for (let i = 0; i < pc.cap; i++) { const p = T[i], u = ((t * (0.5 + 0.4 * p.a) + p.ph) % 1), y = u * H * k, r = (R0 + (R1 - R0) * u) * 1.15 * k, a = p.ph * TAU - t * 8 * (1.2 - u);
      if (el === 2) { const st = Math.floor(t / 0.05) + i; pc.put(Math.cos(a) * r, y, Math.sin(a) * r, qAxis(YUP, st), st % 2 ? 0.35 * k : -0.35 * k, 0.4 * k, 0.35 * k, i % 2 ? M : H2); continue; }
      const s = (0.05 + 0.04 * p.b) * k; pc.put(Math.cos(a) * r, y, Math.sin(a) * r, el === 4 ? qEul(t * 3 + i, i, 0) : qEul(0, -a, 1.1), s, s * (el === 4 ? 1 : el === 1 ? 2.2 : 2.6), s, i % 3 === 2 ? H2 : i % 2 ? S : M); }
    bd.end(); pc.end();
  });
}
// 隕石：從 opts.from 沿路砸到原點（obj 放在落點），到了回傳 false（爆炸由遊戲做）
export function createMeteor(opts = {}) {
  const el = clamp(opts.el ?? 0, 0, 4) | 0, mob = !!opts.mobile, moving = !!opts.from, DUR = Math.max(0.05, opts.dur ?? opts.fallTime ?? 0.9);
  const LIFE = el === 3 ? (opts.fallTime ?? 0.55) + 0.75 + 0.008 : DUR;   // 精美版：風的隕石照 fallTime 落下，落地後還有 0.75 秒的氣流炸開（多半格＝跟精美版同一格結束）
  const from = moving ? new V3().copy(opts.from) : new V3(0, 0, 0);
  const R = take('mt' + el + mob, () => ({ L: [L(el === 4 ? G.rock : el === 1 ? G.crystal : G.ball, 2, { ro: 4 }), L(el === 2 ? G.zig : PIECE[el] === G.band ? G.band : el === 4 ? G.rock : G.gem, mob ? 8 : 11, { ro: 3 })], T: table(12, 81 + el, r => ({ d: unit(r), a: r(), ph: r() })) })); const KS = SIZE.meteor[el]; sized(R, KS);
  const wd = new V3(0.55, -1, 0.25).normalize(); if (opts.dir) wd.copy(opts.dir).normalize(); else if (moving && from.lengthSq() > 1e-6) wd.copy(from).negate().normalize();
  const hp = new V3(), up = new V3();
  return handle(R, opts, (t, dt, st) => {
    if (t >= LIFE) return false;
    if (st.dir) wd.copy(st.dir);
    const [head, tr] = R.L, [M, S, H, D] = pal4(el), T = R.T, e = clamp(t / DUR, 0, 1), arrived = t >= DUR, k = arrived ? 1 - sstep(DUR, LIFE, t) : eOut(t / 0.12);
    hp.copy(from).multiplyScalar((1 - e * e * 0.35 - e * 0.65) / KS); if (e >= 1) hp.set(0, 0, 0); up.copy(wd).negate();   // 整組放大 KS 倍（碎片變大），路徑除回去（落點、起點不變）
    head.begin(); tr.begin();
    if (el === 2) {   // 天雷：一道從天上劈到球頭的閃電＋白芯
      if (!arrived) { const L2 = from.distanceTo(_w.copy(hp).multiplyScalar(KS)) / KS + 0.3; qDir(up); const st2 = Math.floor(t / 0.05); head.put(hp.x, hp.y, hp.z, qEul(t * 5, t * 3, 0), 0.2, 0.2, 0.2, H);
        tr.put(hp.x, hp.y, hp.z, _q, st2 % 2 ? 0.8 : -0.8, L2, 0.8, M); tr.put(hp.x, hp.y, hp.z, _q, st2 % 2 ? -0.5 : 0.5, L2 * 0.9, -0.5, S); }
    } else if (!arrived || el === 3) {
      const hs = el === 3 ? 0.18 : 0.3; qDir(up);
      if (el === 1) head.put(hp.x, hp.y, hp.z, qDir(wd), 0.2 * k, 0.7 * k, 0.2 * k, H); else if (el === 4) head.put(hp.x, hp.y, hp.z, qEul(t * 3, t * 2, 0), 0.34 * k, 0.34 * k, 0.34 * k, D); else head.put(hp.x, hp.y, hp.z, qEul(t * 4, t * 3, 0), hs * k, hs * k, hs * k, el === 3 ? H : el === 0 ? S : M);
      if (el === 0) head.put(hp.x, hp.y, hp.z, qEul(t * 2, t * 5, 0), 0.22 * k, 0.22 * k, 0.22 * k, H);
      for (let i = 0; i < tr.cap; i++) { const p = T[i], u = i / tr.cap, back = 0.2 + u * 1.6;
        if (el === 3) { const r = (0.35 + 0.15 * u) * k; _q2.copy(qDir(up)); tr.put(hp.x + up.x * u * 0.6, hp.y + up.y * u * 0.6, hp.z + up.z * u * 0.6, qAxis(up, -t * 10 - i).multiply(_q2), r, r * 0.8, r, i % 2 ? M : S); continue; }
        const s = (0.22 * (1 - u * 0.7) + 0.06 * p.a) * k;
        _v.copy(up).multiplyScalar(back).addScaledVector(p.d, 0.12 * (1 + u)); qDir(up);
        tr.put(hp.x + _v.x, hp.y + _v.y, hp.z + _v.z, el === 4 ? qEul(t * 4 + i, i, 0) : _q, el === 4 ? s * 0.6 : s * 0.7, el === 4 ? s * 0.6 : s * 2.4, el === 4 ? s * 0.6 : s * 0.7, i % 4 === 3 ? D : i % 2 ? M : S); }
    }
    head.end(); tr.end();
  });
}

// ================================================================ 雙屬性融合大招（fusion）
// 融合球：優先序高的元素當核心（縮小）、另一個元素的碎片繞在外面（精美版 PRIO 同一套）
const PRIO = [1, 3, 2, 0, 4];
export function createFusedOrb(a, b, opts = {}) {
  const mob = !!opts.mobile, sol = CARD && !!opts.solid; a = clamp(a | 0, 0, 4); b = clamp(b | 0, 0, 4);   // opts.solid：同 createOrb
  const [core, aura] = PRIO[a] >= PRIO[b] ? [a, b] : [b, a];
  const R = take('fo' + core + aura + mob + (sol ? 's' : ''), () => ({ L: [...orbParts(core, mob, sol), L(aura === 3 ? G.band : aura === 2 ? G.zig : PIECE[aura], mob ? 5 : 7, { ro: 5, card: true })], T: orbTab(91 + core) })); sized(R, SIZE.fusedOrb); camHook(R);
  const flowL = new V3(0, 1, 0), dl = new V3(); let fly = 0; const CS = a === b ? 0.9 : 0.74;
  return handle(R, opts, (t, dt, st) => {
    fly += ((st.flying ? 1 : 0) - fly) * Math.min(1, dt * 7);
    if (st.dir && fly > 0.01) { toLocal(R.obj, st.dir, dl).negate(); flowL.set(0, 1, 0).lerp(dl, fly).normalize(); } else flowL.set(0, 1, 0);
    orbDraw(R, core, t, flowL, st.heat ?? 0, CS, sol);
    const au = R.L[R.L.length - 1], [M, S, H] = pal4(aura); au.begin();   // 光環層一定是最後一層（低畫質卡片球只有 2 層核心）
    for (let i = 0; i < au.cap; i++) { const an = t * (aura === 3 ? 5 : 2.2) + i / au.cap * TAU, r = 0.42, y = Math.sin(an * 1.4 + i) * 0.12;
      if (aura === 3) { au.put(0, -0.04, 0, qAxis(YUP, an), 0.46, 0.38, 0.46, i % 2 ? M : S); if (i >= 1) break; continue; }
      if (aura === 2) { const st2 = Math.floor(t / 0.06) + i; au.put(Math.cos(an) * r * 0.5, y, Math.sin(an) * r * 0.5, qAxis(YUP, st2 * 2.3), st2 % 2 ? 0.3 : -0.3, 0.3, 0.3, i % 2 ? M : H); continue; }
      _v.set(Math.cos(an), 0.6, Math.sin(an)).normalize(); qDir(aura === 0 ? flowL : _v); const s = aura === 4 ? 0.06 : 0.07;
      au.put(Math.cos(an) * r, y, Math.sin(an) * r, aura === 4 ? qEul(t * 2 + i, i, 0) : _q, s, aura === 4 ? s : s * 2.4, s, i % 2 ? M : S); }
    au.end();
  });
}
// 共用的「融合爆發」骨架：每招自己決定每一層畫什麼
function fuseFx(key, opts, mob, layers, dur, draw) {
  const R = take(key + mob, () => ({ L: layers(), T: table(40, key.length * 13 + 7, r => ({ d: unit(r), a: r(), b: r(), ph: r() })) }));
  spin(R, opts.seed); sized(R, SIZE[key] ?? 1);
  return handle(R, opts, (t) => { if (t >= dur) return false; for (const l of R.L) l.begin(); draw(R, t, R.T); for (const l of R.L) l.end(); });
}
// 蒸氣爆炸（火＋冰，2.8 秒）：白蒸氣團往外湧、往上飄；一開始左邊橘紅、右邊冰藍兩色對撞
export function createSteamBurst(opts = {}) {
  const mob = !!opts.mobile, fz = FZ.steam;
  return fuseFx('steam', opts, mob, () => [L(G.ball, mob ? 14 : 20, { ro: 2 }), L(G.ball, 8, { ro: 3 }), L(G.chip, mob ? 8 : 12, { ro: 4 })], F(169), (R, t, T) => {
    const [pf, co, sp] = R.L;
    for (let i = 0; i < pf.cap; i++) { const p = T[i], tt = t - p.a * 0.1, life = 1.5 + 1.1 * p.b, e = tt / life; if (tt <= 0 || e >= 1) continue;
      const s = (1 - Math.exp(-2.8 * tt)) / 2.8 * (1 + 0.9 * p.ph) * 1.55, sz = (0.11 + 0.3 * eOut(tt / 0.9)) * (0.6 + 0.65 * p.b) * 0.8 * (1 - sstep(0.6, 1, e));
      pf.put(p.d.x * s, p.d.y * 0.75 * s + 0.12 + 0.1 * tt * tt, p.d.z * s * 0.8, qEul(i, tt * 0.5, 0), sz, sz * 0.8, sz, i % 4 === 0 && tt < 0.5 ? (i % 8 ? fz.hot : fz.cold) : fz.body, i % 3 ? 1 : 0.85); }
    for (let i = 0; i < co.cap; i++) { const p = T[20 + i], fire = i % 2 === 0, e = t / 0.9; if (e >= 1) continue; const sd = fire ? -1 : 1, s = 0.1 + 0.38 * eOut(t / 0.5) * (0.5 + 0.5 * p.a), sz = (0.12 + 0.2 * eOut(t / 0.6)) * (1 - e);
      co.put(sd * (0.15 + 0.1 * p.b) + p.d.x * s, p.d.y * s * 0.8, p.d.z * s * 0.6 + 0.1, QI, sz, sz, sz, fire ? fz.hot : fz.cold); }
    for (let i = 0; i < sp.cap; i++) { const p = T[28 + i], e = t / 1.2; if (e >= 1) continue; const d = 1.3 * eOut(e) * (0.6 + 0.4 * p.a), s = 0.03 * (1 - e); qDir(p.d); sp.put(p.d.x * d, p.d.y * d, p.d.z * d, _q, s, s * 2.5, s, fz.sparkHalo); }
  });
}
// 電漿爆（火＋雷，1.8 秒）：電漿球 0.55 秒漲大 → 0.7 秒塌到 70% → 炸開；外面一圈紫電、一圈藍電
export function createPlasmaBurst(opts = {}) {
  const mob = !!opts.mobile, fz = FZ.plasma, TC = 0.55, TD = 0.7;
  return fuseFx('plasma', opts, mob, () => [L(G.ball, 2, { ro: 3 }), L(G.zig, mob ? 8 : 12, { ro: 4 }), L(G.gem, mob ? 10 : 14, { ro: 2 }), L(G.ringT, 1, { ro: 1 })], F(109), (R, t, T) => {
    const [bl, zg, sh, rg] = R.L, gro = t < TC ? eOut(t / TC) : t < TD ? 1 - 0.3 * sstep(TC, TD, t) : 0.7 * (1 - sstep(TD, TD + 0.25, t)), r = 0.55 * gro;
    bl.put(0, 0, 0, qEul(t * 3, t * 2, 0), r, r, r, ELC[0].main); bl.put(0, 0, 0, qEul(-t * 2, t * 4, 0), r * 0.6, r * 0.6, r * 0.6, fz.core);
    const st = Math.floor(t / 0.05), on = t < TD + 0.35 ? 1 : 0;
    for (let i = 0; i < zg.cap && on; i++) { const p = T[(i * 5 + st * 3) % 40]; qDir(p.d); const ln = (0.5 + 0.5 * p.a) * Math.max(gro, t > TD ? 1.3 : 0); zg.put(p.d.x * r * 0.8, p.d.y * r * 0.8, p.d.z * r * 0.8, _q, (st + i) % 2 ? ln : -ln, ln, ln, i % 2 ? fz.halo : fz.haloB); }
    if (t > TD) { const e = (t - TD) / (1.8 - TD); for (let i = 0; i < sh.cap; i++) { const p = T[i], d = 1.6 * eOut3(e * 1.3) * (0.6 + 0.4 * p.b), s = 0.14 * (1 - e); qDir(p.d); sh.put(p.d.x * d, p.d.y * d, p.d.z * d, _q, s * 0.6, s * 1.6, s * 0.6, i % 3 ? ELC[0].sub : fz.halo); }
      const rr = 2 * eOut(e * 1.5); rg.put(0, 0, 0, qAxis(XAX, Math.PI / 2), rr, rr, rr, fz.haloB); rg.alpha(1 - e); }
  });
}
// 冰晶雷暴（冰＋雷，3 秒）：6 根冰晶在周圍長出來、中間電弧亂竄，2.25 秒一起擊發碎裂
export function createIceStorm(opts = {}) {
  const mob = !!opts.mobile, fz = FZ.iceStorm, TS = 2.25, RR = 0.72, N = 6;
  return fuseFx('icestorm', opts, mob, () => [L(G.crystal, N + 3, { ro: 2 }), L(G.zig, mob ? 6 : 9, { ro: 4 }), L(G.gem, mob ? 12 : 18, { ro: 3 })], F(181), (R, t, T) => {
    const [cr, zg, sh] = R.L, I = ELC[1], g = eOut3(t / 0.6), gone = sstep(TS, TS + 0.12, t);
    for (let i = 0; i < N + 3; i++) { const p = T[i], a = i / N * TAU, r = i < N ? RR : 0.12 * (i - N), h = (i < N ? 0.7 + 0.35 * p.a : 1.2) * g * (1 - gone), w = (i < N ? 0.14 : 0.2) * g * (1 - gone);
      cr.put(Math.cos(a) * r, -0.3, Math.sin(a) * r, i < N ? qEul(Math.sin(a) * 0.3, 0, -Math.cos(a) * 0.3) : QI, w, h, w, i % 2 ? I.main : I.sub); }
    const st = Math.floor(t / 0.05);
    for (let i = 0; i < zg.cap; i++) { if (t > TS + 0.3) break; const p = T[(i * 7 + st * 5) % 40], a = (i % N) / N * TAU; _v.set(-Math.cos(a), 0.3 * (p.a - 0.5), -Math.sin(a)).normalize(); qDir(_v); const ln = RR * (t > TS ? 1.6 : 1) * (0.6 + 0.5 * p.b) * g;
      zg.put(Math.cos(a) * RR, -0.3 + 0.5 * p.a, Math.sin(a) * RR, _q, (st + i) % 2 ? ln * 0.8 : -ln * 0.8, ln, ln * 0.8, i % 2 ? fz.halo : fz.core); }
    if (t > TS) { const e = (t - TS) / (3 - TS); for (let i = 0; i < sh.cap; i++) { const p = T[i], d = 2 * eOut3(e * 1.4) * (0.5 + 0.5 * p.b), s = 0.12 * (1 - e); qDir(p.d); sh.put(p.d.x * d, p.d.y * d * 0.7, p.d.z * d, _q, s * 0.5, s * 1.8, s * 0.5, i % 3 ? I.hi : fz.flash); } }
  });
}
// 熔岩爆（火＋土，4 秒）：岩塊被炸上天、拋物線落下，熔岩滴四濺，地上一圈熔岩環
export function createLavaBurst(opts = {}) {
  const mob = !!opts.mobile, fz = FZ.lava;
  return fuseFx('lava', opts, mob, () => [L(G.rock, mob ? 6 : 9, { ro: 2 }), L(G.gem, mob ? 12 : 18, { ro: 3 }), L(G.ring, 2, { ro: 1 }), L(G.ball, 1, { ro: 4 })], F(241), (R, t, T) => {
    const [rk, dr, rg, fl] = R.L, fs = 0.5 * eOut(t / 0.08) * (1 - sstep(0.1, 0.5, t)); fl.put(0, 0.2, 0, QI, fs, fs, fs, fz.hotB);
    for (let i = 0; i < rk.cap; i++) { const p = T[i], tt = t - 0.05 * p.a, vy = 3 + 2 * p.b, vh = 0.9 + 0.8 * p.ph, a = i / rk.cap * TAU + p.a; let y = vy * tt - 4.9 * tt * tt; const land = y < 0 && tt > 0.2; if (land) y = 0;
      const r = Math.min(tt, vy / 4.9) * vh, s = (0.16 + 0.1 * p.b) * (1 - sstep(3.3, 4, t)); rk.put(Math.cos(a) * r, y + s * 0.5, Math.sin(a) * r, qEul(tt * 3 + i, i, land ? 0 : tt * 4), s, s, s, i % 3 ? ELC[4].dk : fz.hotA); }
    for (let i = 0; i < dr.cap; i++) { const p = T[12 + i], tt = t - 0.1 * p.a; if (tt <= 0) continue; const vy = 2.4 + 1.8 * p.b, a = p.ph * TAU, vh = 0.6 + 1.2 * p.a; const y = vy * tt - 4.9 * tt * tt; if (y < -0.05) continue;
      const vx = Math.cos(a) * vh, vz = Math.sin(a) * vh; _v.set(vx, vy - 9.8 * tt, vz).normalize(); qDir(_v); const s = 0.07 * (0.7 + 0.6 * p.b); dr.put(vx * tt, y, vz * tt, _q, s, s * 2, s, i % 2 ? fz.hotA : fz.hotB); }
    const rr = 1.3 * eOut3(t / 0.6); rg.put(0, 0.01, 0, QI, rr, 1, rr, fz.hotA); rg.put(0, 0.02, 0, QI, rr * 0.75, 1, rr * 0.75, fz.chunkB); rg.alpha(1 - sstep(2.8, 4, t));
  });
}
// 冰岩崩（冰＋土，3 秒）：地面一圈大冰刺＋岩塊衝出來，2.3 秒碎裂
export function createGlacier(opts = {}) {
  const mob = !!opts.mobile, fz = FZ.glacier, TS = 2.3;
  return fuseFx('glacier', opts, mob, () => [L(G.crystal, mob ? 9 : 12, { ro: 2 }), L(G.rock, mob ? 5 : 7, { ro: 2 }), L(G.gem, mob ? 12 : 18, { ro: 3 })], F(181), (R, t, T) => {
    const [cr, rk, sh] = R.L, I = ELC[1], E = ELC[4], gone = sstep(TS, TS + 0.1, t);
    for (let i = 0; i < cr.cap; i++) { const p = T[i], a = i / cr.cap * TAU + p.a * 0.3, r = 0.35 + 0.65 * p.b, g = eBack((t - p.ph * 0.5) / 0.3), h = (0.6 + 0.8 * (1 - p.b)) * g * (1 - gone), w = 0.16 * g * (1 - gone);
      cr.put(Math.cos(a) * r, -0.1, Math.sin(a) * r, qEul(Math.sin(a) * 0.4 * p.b, 0, -Math.cos(a) * 0.4 * p.b), w, h, w, i % 3 === 0 ? fz.glow : i % 2 ? I.main : I.sub); }
    for (let i = 0; i < rk.cap; i++) { const p = T[20 + i], a = i / rk.cap * TAU + 0.4, r = 0.5 + 0.4 * p.a, g = eOut((t - 0.2 - p.b * 0.4) / 0.3), s = (0.14 + 0.08 * p.b) * g * (1 - gone); rk.put(Math.cos(a) * r, s * 0.4, Math.sin(a) * r, qEul(i, p.a * 6, 0), s, s, s, i % 2 ? E.main : E.dk); }
    if (t > TS) { const e = (t - TS) / (3 - TS); for (let i = 0; i < sh.cap; i++) { const p = T[i], d = 1.8 * eOut3(e * 1.3) * (0.5 + 0.5 * p.b), s = 0.12 * (1 - e); qDir(p.d); sh.put(p.d.x * d, Math.abs(p.d.y) * d * 0.8 + 0.2, p.d.z * d, _q, s * 0.5, s * 1.8, s * 0.5, i % 3 ? I.hi : fz.flash); } }
  });
}
// 磁暴岩（雷＋土，3 秒）：岩塊被吸過來繞圈、紫電把它們連起來，2.2 秒收到中心、2.45 秒炸開
export function createMagnetRocks(opts = {}) {
  const mob = !!opts.mobile, fz = FZ.magnet, TP = 2.2, TX = 2.45, NR = mob ? 5 : 7;
  return fuseFx('magnet', opts, mob, () => [L(G.rock, NR, { ro: 2 }), L(G.zig, mob ? 6 : 9, { ro: 4 }), L(G.gem, mob ? 10 : 16, { ro: 3 }), L(G.ball, 1, { ro: 4 })], F(181), (R, t, T) => {
    const [rk, zg, sh, co] = R.L, E = ELC[4], gat = sstep(0, 0.5, t), pull = sstep(1.6, TP, t), boom = t > TX ? (t - TX) / (3 - TX) : 0, P = [];
    for (let i = 0; i < NR; i++) { const p = T[i], a = i / NR * TAU + t * (1.5 + 2 * pull), r = (1.6 - 0.6 * gat) * (1 - 0.8 * pull) + 2.2 * eOut(boom), y = (0.6 * (p.b - 0.5) + 0.25 * Math.sin(t * 2 + i)) * (1 - pull) + p.d.y * 1.5 * eOut(boom), s = (0.16 + 0.08 * p.a) * (1 - boom);
      _v.set(Math.cos(a) * r, y, Math.sin(a) * r); P.push(_v.clone()); rk.put(_v.x, _v.y, _v.z, qEul(t * 2 + i, i, t), s, s, s, i % 2 ? E.main : E.dk); }
    const st = Math.floor(t / 0.05);
    for (let i = 0; i < zg.cap && t < TX; i++) { const a = P[i % NR], b = (i + 1) % NR === i % NR ? P[0] : P[(i + 1) % NR], ln = a.distanceTo(b); _w.subVectors(b, a).normalize(); qDir(_w); zg.put(a.x, a.y, a.z, _q, (st + i) % 2 ? ln * 0.5 : -ln * 0.5, ln, ln * 0.5, i % 2 ? fz.halo : fz.core); }
    const cs = 0.3 * sstep(1.4, TP, t) * (1 - sstep(TX, TX + 0.15, t)); co.put(0, 0, 0, qEul(t * 4, t * 3, 0), cs, cs, cs, fz.halo);
    if (boom > 0) for (let i = 0; i < sh.cap; i++) { const p = T[i], d = 2 * eOut3(boom * 1.3) * (0.5 + 0.5 * p.b), s = 0.1 * (1 - boom); qDir(p.d); sh.put(p.d.x * d, p.d.y * d, p.d.z * d, _q, s * 0.6, s * 1.8, s * 0.6, i % 2 ? fz.halo : E.hi); }
  });
}
// 巨岩爆（2.5 秒）：地面裂紋發光、1.0 秒大岩塊爆出飛起再落下
export function createQuake(opts = {}) {
  const mob = !!opts.mobile, fz = FZ.quake, TB = 1.0;
  return fuseFx('quake', opts, mob, () => [L(G.gem, mob ? 10 : 14, { ro: 1 }), L(G.rock, mob ? 7 : 10, { ro: 2 }), L(G.chip, mob ? 10 : 14, { ro: 3 }), L(G.ring, 1, { ro: 1 })], F(151), (R, t, T) => {
    const [ck, rk, gr, rg] = R.L, E = ELC[4], cg = eOut(t / 0.6) * (1 - sstep(2, 2.5, t));
    for (let i = 0; i < ck.cap; i++) { const p = T[i], a = i / ck.cap * TAU + p.a * 0.4, r = (0.5 + 0.7 * p.b) * cg, ln = (0.4 + 0.5 * p.ph) * cg;   // 裂紋：平躺在地上的細長菱形，往外排
      _q2.setFromEuler(_e.set(-Math.PI / 2, 0, 0)); qAxis(YUP, -a + Math.PI / 2).multiply(_q2); ck.put(Math.cos(a) * r, 0.01, Math.sin(a) * r, _q, 0.05 * cg, ln, 0.05 * cg, i % 2 ? fz.halo : fz.core); }
    if (t > TB) { const tt = t - TB;
      for (let i = 0; i < rk.cap; i++) { const p = T[i + 14], a = i / rk.cap * TAU + p.a, vy = 3 + 2.5 * p.b, vh = 0.5 + 0.8 * p.ph; let y = vy * tt - 4.9 * tt * tt; if (y < 0) y = 0; const r = Math.min(tt, vy / 4.9) * vh, s = (0.2 + 0.14 * p.b) * (1 - sstep(2.1, 2.5, t));
        rk.put(Math.cos(a) * r, y + s * 0.6, Math.sin(a) * r, qEul(tt * 3 + i, i, tt * 2), s, s, s, i % 3 ? E.main : E.dk); }
      for (let i = 0; i < gr.cap; i++) { const p = T[i + 24], e = tt / 1.2; if (e >= 1) continue; const d = 1.4 * eOut(e) * (0.5 + 0.5 * p.a), s = 0.05 * (1 - e); gr.put(p.d.x * d, Math.abs(p.d.y) * d + 0.1, p.d.z * d, qEul(tt * 6, i, 0), s, s, s, i % 2 ? E.sub : fz.glow); }
      const rr = 1.6 * eOut3(tt / 0.4); rg.put(0, 0.02, 0, QI, rr, 1, rr, fz.halo); rg.alpha(1 - sstep(0.2, 0.9, tt)); }
  });
}
// 暴風雪（冰＋風，dur 秒）：周圍一圈旋轉的白色風帶、雪片斜斜掃過、地上淡藍霜環
export function createBlizzard(opts = {}) {
  const mob = !!opts.mobile, fz = FZ.blizzard, DUR = opts.dur ?? 8, RAD = opts.radius ?? 2.5;
  return fuseFx('blizzard', opts, mob, () => [L(G.band, mob ? 6 : 9, { ro: 2 }), L(G.gem, mob ? 16 : 26, { ro: 3 }), L(G.ring, 2, { ro: 1 })], F(Math.round(DUR * 60) + 1), (R, t, T) => {
    const [bd, sn, rg] = R.L, k = eOut3(t / 0.5) * (1 - sstep(DUR - 0.5, DUR, t)), HH = Math.max(1.6, RAD * 0.8) * 0.5;
    for (let i = 0; i < bd.cap; i++) { const p = T[i], r = RAD * (0.55 + 0.4 * p.a) * k, y = (i / bd.cap) * HH; bd.put(0, y, 0, qAxis(YUP, -t * (2.5 + p.b) - i * 1.9), r, r * 0.5, r, i % 3 === 0 ? ELC[1].sub : i % 3 === 1 ? fz.wind : fz.core); }   // 冰藍＋風綠＋白三色輪流（使用者：暴風雪加一點綠）
    for (let i = 0; i < sn.cap; i++) { const p = T[i], u = (t * (0.6 + 0.4 * p.b) + p.ph) % 1, a = p.a * TAU - t * 2.6, r = RAD * (0.3 + 0.7 * p.b) * k, y = (1 - u) * HH * 1.6; _v.set(-Math.sin(a), -0.5, Math.cos(a)).normalize(); qDir(_v);
      sn.put(Math.cos(a) * r, y, Math.sin(a) * r, _q, 0.03 * k, 0.12 * k, 0.03 * k, i % 3 === 0 ? ELC[1].main : i % 3 === 1 ? fz.snow : fz.core); }
    const rr = RAD * k; rg.put(0, 0.01, 0, QI, rr, 1, rr, ELC[1].sub); rg.put(0, 0.02, 0, QI, rr * 0.6, 1, rr * 0.6, fz.ground); rg.alpha(0.85);
  });
}
// V0.3.14 低畫質：球狀物那支程式（圖集＋alphaTest）在載入時先編好 → 第一次起手（球＋手心法印同一格出現）不會一次編兩支
export function prewarm(renderer, camera) {
  if (!CARD || !renderer || !renderer.compile) return;
  const sc = new THREE.Scene(), l = L(G.card[0][0], 1, { at: 0.5, card: true }); l.begin(); l.put(0, 0, -2, QI, 1, 1, 1, WHITE); l.end(); sc.add(l.mesh);
  const l2 = L(G.ball, 1, {}); l2.begin(); l2.put(0, 0, -2, QI, 1, 1, 1, WHITE); l2.end(); sc.add(l2.mesh);   // V0.3.23：鏡頭模式手上的真 3D 球（一般那支程式）也先編
  try { renderer.compile(sc, camera || new THREE.PerspectiveCamera()); if (renderer.initTexture) renderer.initTexture(ATLAS); } catch (e) {}   // 圖集也先上傳
  l.mesh.material.dispose(); l2.mesh.material.dispose();
}
export function setCamera() {}          // 精美版有（排序用）；快速版不需要
export function setViewportHeight() {}  // 精美版有（細線最小線寬）；快速版的面片不需要

// ================================================================ 風暴、雙手砲、終焉、附屬（storm）
// 持續型風暴：原點＝漏斗中段（高 2.5）；state.fade 0～1（沒給＝0.7 秒自動出現；給 0 → 回傳 false）
function funnel(key, opts, R0, R1, Rp, cols, extra) {
  const mob = !!opts.mobile;
  const R = take(key + mob, () => ({ L: [L(G.band, mob ? 7 : 10, { ro: 2 }), L(extra.geo, mob ? 8 : 12, { ro: 3 }), ...(extra.cloud ? [L(G.ball, mob ? 6 : 9, { ro: 4 })] : [])], T: table(16, key.length * 7 + 3, r => ({ a: r(), b: r(), ph: r(), d: unit(r) })) }));
  sized(R, key === 'qtc' ? SIZE.cloud : 1); let had = false, fade = 0;
  return handle(R, opts, (t, dt, st) => {
    if (st.fade !== undefined) { fade = st.fade; had = true; } else fade = Math.min(1, t / 0.7);
    R.obj.visible = fade > 0;
    const [bd, pc, cl] = R.L, T = R.T, k = eOut(fade), H = 2.5; bd.begin(); pc.begin(); if (cl) cl.begin();
    for (let i = 0; i < bd.cap; i++) { const u = i / (bd.cap - 1), y = (u - 0.5) * H, r = (R0 + (R1 - R0) * Math.pow(u, Rp)) * k + 0.03; bd.put(Math.sin(t * 2 + u * 3) * 0.05 * (1 - u), y, 0, qAxis(YUP, -t * (8 - 4 * u) - i * 1.7), r, r * 0.7, r, i % 3 === 0 ? cols[2] : i % 2 ? cols[1] : cols[0]); }
    extra.draw(pc, T, t, k, H);
    if (cl) for (let i = 0; i < cl.cap; i++) { const p = T[i], a = i / cl.cap * TAU, r = 0.75 * k, s = (0.42 + 0.2 * p.a) * k; cl.put(Math.cos(a + t * 0.3) * r, H * 0.5 + 0.1 * p.b, Math.sin(a + t * 0.3) * r, qEul(i, t * 0.2, 0), s, s * 0.55, s, i % 2 ? cols[2] : cols[0]); }
    bd.end(); pc.end(); if (cl) cl.end();
    return !(had && fade <= 0 && t > 0.2);
  });
}
const orbitPieces = (ccol, kind) => (pc, T, t, k, H) => { for (let i = 0; i < pc.cap; i++) { const p = T[i], u = (t * (0.35 + 0.3 * p.a) + p.ph) % 1, y = (u - 0.5) * H, r = (0.2 + 0.8 * u) * k, a = p.b * TAU - t * 7 * (1.2 - u), s = (0.06 + 0.04 * p.a) * k;
  if (kind === 'rock') pc.put(Math.cos(a) * r, y, Math.sin(a) * r, qEul(t * 3 + i, i, 0), s * 1.4, s * 1.4, s * 1.4, i % 2 ? ccol[0] : ccol[2]);
  else pc.put(Math.cos(a) * r, y, Math.sin(a) * r, qEul(0, -a, kind === 'flame' ? 0.2 : 1.2), s, s * 2.6, s, i % 3 === 2 ? ccol[1] : ccol[0]); } };
export function createFireTornado(opts = {}) { const c = STC[0]; return funnel('qft', opts, 0.12, 0.62, 1.4, [c.c1, c.c2, c.dk], { geo: G.gem, draw: orbitPieces([c.c1, c.c2, c.dk], 'flame') }); }
export function createSandstorm(opts = {}) { const c = FUC.sand; return funnel('qss', opts, 0.16, 0.82, 1.25, [c.lo, c.hi, c.dk], { geo: G.rock, draw: orbitPieces([c.lo, c.hi, c.dk], 'rock') }); }
export function createTornado(opts = {}) { const c = FUC.wind; return funnel('qtn', opts, 0.08, 0.95, 1.7, [c.lo, c.hi, c.dk], { geo: G.gem, draw: orbitPieces([c.lo, c.hi, c.dk], 'line') }); }
export function createThunderCloud(opts = {}) {
  const c = STC[2];
  return funnel('qtc', opts, 0.15, 1.0, 1, [c.c1, c.c2, c.dk], { geo: G.zig, cloud: true, draw: (pc, T, t, k, H) => { const st = Math.floor(t / 0.07);
    for (let i = 0; i < pc.cap; i++) { const p = T[(i * 3 + st) % 16], a = p.b * TAU + st, r = 0.6 * p.a * k, ln = (0.8 + 0.9 * p.ph) * k; if ((st + i) % 3 === 0) continue;
      qAxis(YUP, a).premultiply(QFLIP); pc.put(Math.cos(a) * r, H * 0.45, Math.sin(a) * r, _q, (st + i) % 2 ? ln * 0.6 : -ln * 0.6, ln, ln * 0.6, i % 2 ? c.c1 : c.c2); } } });
}
// 風暴被握拳引爆（1.567 秒）
const BK = { fire: 0, firetornado: 0, thunder: 2, cloud: 2, thundercloud: 2, sand: 4, sandstorm: 4, earth: 4, wind: 3, tornado: 3 };
export function createBurst(kind = 'fire', opts = {}) {
  if (typeof kind === 'object') { opts = kind; kind = opts.kind; }
  const K = typeof kind === 'number' ? [0, 2, 4, 3][kind] ?? 0 : (BK[String(kind).toLowerCase()] ?? 0), mob = !!opts.mobile;
  const cols = K === 4 ? [FUC.sand.lo, FUC.sand.hi, FUC.sand.dk] : K === 3 ? [FUC.wind.lo, FUC.wind.hi, FUC.wind.dk] : [STC[K].c1, STC[K].c2, STC[K].dk];
  const R = take('qbu' + K + mob, () => ({ L: [L(G.band, mob ? 6 : 8, { ro: 2 }), L(K === 2 ? G.zig : K === 4 ? G.rock : G.gem, mob ? 12 : 18, { ro: 3 }), L(G.ringT, 2, { ro: 1 }), L(G.ball, 1, { ro: 4 })], T: table(20, 101 + K, r => ({ d: unit(r), a: r(), b: r() })) })); sized(R, SIZE.burst);
  return handle(R, opts, (t) => {
    if (t >= F(94)) return false;
    const e = t / 1.567, [bd, pc, rg, fl] = R.L, T = R.T; bd.begin(); pc.begin(); rg.begin(); fl.begin();
    const fs = 0.8 * eOut(t / 0.06) * (1 - sstep(0.05, 0.35, t)); fl.put(0, 0, 0, QI, fs, fs, fs, cols[1]);
    for (let i = 0; i < bd.cap; i++) { const r = (0.6 + 2.2 * eOut3(e * 1.2)) * (0.6 + 0.08 * i) * (1 - sstep(0.6, 1, e)); bd.put(0, (i / bd.cap - 0.5) * 1.6 * (1 - e), 0, qAxis(YUP, -t * 6 - i * 1.3), r, r * 0.5, r, i % 2 ? cols[0] : cols[1]); }
    const st = Math.floor(t / 0.05);
    for (let i = 0; i < pc.cap; i++) { const p = T[i], d = 2.4 * eOut3(e * 1.3) * (0.4 + 0.6 * p.a), s = (K === 4 ? 0.18 : 0.14) * (1 - sstep(0.4, 1, e)); qDir(p.d);
      if (K === 2) pc.put(p.d.x * d * 0.4, p.d.y * d * 0.4, p.d.z * d * 0.4, _q, (st + i) % 2 ? d * 0.5 : -d * 0.5, d * 0.6, d * 0.5, i % 2 ? cols[0] : cols[1]);
      else pc.put(p.d.x * d, p.d.y * d, p.d.z * d, K === 4 ? qEul(t * 4 + i, i, 0) : _q, s * (K === 4 ? 1 : 0.5), s * (K === 4 ? 1 : 2), s * (K === 4 ? 1 : 0.5), i % 3 === 2 ? cols[2] : i % 2 ? cols[0] : cols[1]); }
    const rr = 3 * eOut(e * 1.4); rg.put(0, 0, 0, QI, rr, rr, rr, cols[0]); rg.put(0, 0, 0, qAxis(XAX, Math.PI / 2), rr * 0.8, rr * 0.8, rr * 0.8, cols[1]); rg.alpha(1 - e);
    bd.end(); pc.end(); rg.end(); fl.end();
  });
}
// 雙手砲光束（3.033 秒）：原點＝起點，沿 state.dir（世界方向）射出去，長度 opts.length；a 的色當主體、b 的色帶纏在外面
export function createCannonBeam(a = 0, b = 2, opts = {}) {
  if (typeof a === 'object') { opts = a; a = opts.a ?? 0; b = opts.b ?? 2; }
  a = clamp(a | 0, 0, 4); b = clamp(b | 0, 0, 4); const mob = !!opts.mobile, LEN = opts.length ?? 6;
  const R = take('qcb' + a + b + mob, () => { const aim = new THREE.Group(); const Ls = [L(G.tube, 3, { ro: 3 }), L(G.band, mob ? 8 : 12, { ro: 4 }), L(G.ring, 3, { ro: 5 }), L(G.gem, mob ? 8 : 12, { ro: 4 })]; for (const l of Ls) l.parent = aim; const inner = new THREE.Group(); inner.add(aim); return { L: Ls, inner, aim, T: table(12, 111, r => ({ a: r(), b: r() })) }; });
  const dl = new V3(1, 0, 0);
  return handle(R, opts, (t, dt, st) => {
    if (t >= F(182)) return false;
    if (st.dir) toLocal(R.obj, st.dir, dl); R.aim.quaternion.setFromUnitVectors(YUP, dl);
    const [tb, bd, rg, sp] = R.L, A = STC[a], B = STC[b], g = eOut3(t / 0.15) * (1 - sstep(3.033 - 0.45, 3.033, t)), ln = LEN * eOut(t / 0.12); tb.begin(); bd.begin(); rg.begin(); sp.begin();
    const w = 0.22 * g * (1 + 0.06 * Math.sin(t * 50));
    tb.put(0, 0, 0, qAxis(YUP, t * 4), w, ln, w, A.c1); tb.put(0, 0, 0, qAxis(YUP, -t * 3), w * 0.55, ln * 1.01, w * 0.55, A.c2); tb.put(0, 0, 0, qAxis(YUP, t * 2), w * 1.35, ln * 0.98, w * 1.35, A.dk, 1);
    tb.mesh.material.opacity = 1;
    for (let i = 0; i < bd.cap; i++) { const u = i / bd.cap, y = u * ln, r = w * 1.7; bd.put(0, y, 0, qAxis(YUP, -t * 16 - i * 1.1), r, ln / bd.cap * 1.4, r, i % 2 ? B.c1 : B.c2); }
    for (let i = 0; i < 3; i++) { const u = ((t * 2.2 + i / 3) % 1), rr = w * (2 + 2.5 * u); rg.put(0, u * Math.min(ln, 1.5), 0, QI, rr, 1, rr, i % 2 ? A.c2 : B.c1); }
    for (let i = 0; i < sp.cap; i++) { const p = R.T[i], u = (t * (1.5 + p.a) + p.b) % 1, a2 = p.a * TAU + t * 9, r = w * 2.2; sp.put(Math.cos(a2) * r, u * ln, Math.sin(a2) * r, QI, 0.03 * g, 0.18 * g, 0.03 * g, i % 2 ? B.c2 : A.c2); }
    tb.end(); bd.end(); rg.end(); sp.end();
  });
}
// 元素崩壞・終焉（4.067 秒）：五色碎片螺旋收進核心（2.3 秒）→ 五色光柱＋圓環炸開
export function createUltimate(opts = {}) {
  const mob = !!opts.mobile, TB = 2.3;
  const R = take('qul' + mob, () => ({ L: [L(G.gem, mob ? 20 : 30, { ro: 3 }), L(G.ball, 2, { ro: 4 }), L(G.tube, 5, { ro: 2 }), L(G.ringT, 5, { ro: 1 })], T: table(30, 121, r => ({ d: unit(r), a: r(), b: r(), ph: r() })) })); sized(R, SIZE.ultimate);
  return handle(R, opts, (t) => {
    if (t >= F(244)) return false;
    const [sh, co, pl, rg] = R.L, T = R.T; sh.begin(); co.begin(); pl.begin(); rg.begin();
    const pre = t < TB, e = pre ? t / TB : (t - TB) / (4.067 - TB);
    for (let i = 0; i < sh.cap; i++) { const p = T[i], c = STC[i % 5], s = 0.12 * (0.7 + 0.6 * p.b);
      if (pre) { const r = 2.6 * (1 - eOut(e)) * (0.6 + 0.4 * p.a) + 0.2, a = p.ph * TAU + t * (2 + 3 * e); _v.set(Math.cos(a) * r, p.d.y * r * 0.6, Math.sin(a) * r); _w.copy(_v).negate().normalize(); qDir(_w); sh.put(_v.x, _v.y, _v.z, _q, s * 0.5, s * 2, s * 0.5, i % 2 ? c.c1 : c.c2); }
      else { const d = 3.4 * eOut3(e * 1.2) * (0.5 + 0.5 * p.a), k = 1 - sstep(0.5, 1, e); qDir(p.d); sh.put(p.d.x * d, p.d.y * d, p.d.z * d, _q, s * 0.5 * k, s * 2.4 * k, s * 0.5 * k, i % 2 ? c.c1 : c.c2); } }
    const cs = pre ? 0.15 + 0.35 * sstep(0.3, 1, e) + 0.04 * Math.sin(t * 30) : 0.5 * (1 - sstep(0, 0.25, e)); co.put(0, 0, 0, qEul(t * 2, t * 3, 0), cs, cs, cs, STC[0].c2); co.put(0, 0, 0, qEul(-t * 3, t, 0), cs * 1.25, cs * 1.25, cs * 1.25, STC[2].c1);
    if (!pre) { const k = 1 - sstep(0.55, 1, e); for (let i = 0; i < 5; i++) { const a = i / 5 * TAU, r = 0.9 * eOut(e * 2), w = 0.18 * k; pl.put(Math.cos(a) * r, -1.5, Math.sin(a) * r, QI, w, 4.5 * eOut(e * 3) * k, w, STC[i].c1); const rr = (1 + i * 0.5) * eOut3(e * 1.3); rg.put(0, 0, 0, qAxis(XAX, i * 0.5), rr, rr, rr, STC[i].c2); } rg.alpha(1 - e); }
    sh.end(); co.end(); pl.end(); rg.end();
  });
}
// 附屬特效（多屬性招式的「其他元素」）：石塊／冰晶／電弧依形狀排好 → gather 聚集 → peak 炸開 → end 結束
export function createAdjuncts(o = {}) {
  const mob = !!o.mobile, shape = o.shape || 'sphere';
  const NR = Math.min(8, o.rocks | 0), NI = Math.min(mob ? 8 : 12, o.ice | 0), NA = Math.min(4, o.arcs | 0);
  const Rr = o.R ?? 1, H = o.H ?? 2.5, R0 = o.R0 ?? 0.1, R1 = o.R1 ?? 0.52, Rp = o.Rp ?? 1.2, LEN = o.L ?? 6;
  const gather = o.gather ?? 1, gatherT = o.gatherT ?? 0.5, peak = o.peak ?? null, end = o.end ?? (peak != null ? peak + 1.4 : 4);
  const R = take('qadj' + NR + '_' + NI + '_' + NA + mob, () => ({ L: [L(G.rock, Math.max(1, NR), { ro: 3 }), L(G.crystal, Math.max(1, NI), { ro: 3 }), L(G.zig, Math.max(1, NA), { ro: 4 })], T: table(24, 131, r => ({ d: unit(r), a: r(), b: r() })) }));
  const rockC = o.hot ? [ELC[4].hot, ELC[4].dk] : [ELC[4].main, ELC[4].dk], E = ELC[1], A = STC[2];
  const slot = (i, n, out) => { const p = R.T[i], u = n > 1 ? i / n : 0.5;   // 這一塊在形狀上的位置
    if (shape === 'funnel') { const y = (u - 0.5) * H, rr = R0 + (R1 - R0) * Math.pow(Math.max(0, u), Rp); return out.set(Math.cos(p.a * TAU) * rr * 1.2, y, Math.sin(p.a * TAU) * rr * 1.2); }
    if (shape === 'cloud') return out.set((p.a - 0.5) * 1.8, 1.1 + 0.3 * p.b, (p.b - 0.5) * 1.2);
    if (shape === 'beam') { const a = p.a * TAU; return out.set(Math.cos(a) * Rr * 1.5, u * LEN, Math.sin(a) * Rr * 1.5); }
    return out.copy(p.d).multiplyScalar(Rr * (0.85 + 0.3 * p.b)); };
  const pos = new V3();
  return handle(R, o, (t) => {
    if (t >= end + 1e-4) return false;
    const [rk, ic, ar] = R.L; rk.begin(); ic.begin(); ar.begin();
    const gin = 1 + (gather - 1) * (1 - eOut(t / gatherT)), bst = peak != null && t > peak ? eOut3((t - peak) / 0.6) : 0, out = 1 - sstep(end - 0.35, end, t), k = eOut(t / 0.2) * out;
    const place = (i, n) => { slot(i, n, pos).multiplyScalar(gin * (1 + 1.2 * bst)); pos.y += Math.sin(t * 2 + i) * 0.05; return pos; };
    for (let i = 0; i < NR; i++) { place(i, NR); const s = (0.1 + 0.05 * R.T[i].b) * k; rk.put(pos.x, pos.y, pos.z, qEul(t * 2 + i, i, t), s, s, s, i % 2 ? rockC[0] : rockC[1]); }
    for (let i = 0; i < NI; i++) { place(i + 8, NI); _w.copy(pos).normalize(); if (_w.lengthSq() < 0.5) _w.set(0, 1, 0); qDir(_w); ic.put(pos.x, pos.y, pos.z, _q, 0.06 * k, 0.22 * k, 0.06 * k, i % 2 ? E.main : E.hi); }
    const st = Math.floor(t / 0.06);
    for (let i = 0; i < NA; i++) { place(i + 16, NA); const ln = (0.4 + 0.2 * R.T[i].a) * k; ar.put(pos.x, pos.y, pos.z, qAxis(YUP, st * 1.9 + i), (st + i) % 2 ? ln : -ln, ln, ln, i % 2 ? A.c1 : A.c2); }
    rk.end(); ic.end(); ar.end();
  });
}
// ================================================================ V0.3.18 雙手雙屬性合成大招（編排在 fx3d/dual2plan.js，精美版 fx3d/dual2.js 共用同一份）
// 一招＝法陣 3 層＋細絲（六角筒）＋圓環＋閃電＋每種屬性一層碎片 → 3＋3＋N 個 draw call
const D2_PIECE = [G.gem, G.crystal, G.gem, G.chip, G.rock];   // 火舌、冰晶、雷晶、風刃碎片、岩塊
export function createDual2(opts = {}) {
  const mob = !!opts.mobile, plan = dual2Plan(opts), els = plan.els, N = els.length;
  const R = take('qd2' + els.join('') + mob, () => ({ L: [L(G.sealRing, 2, { ro: 0 }), L(G.ring, 1, { ro: 0 }), L(G.star, 1, { ro: 1 }),
    L(G.tube, mob ? 96 : 140, { ro: 3 }), L(G.ringT, 24, { ro: 1 }), L(G.zig, 16, { ro: 4 }), ...els.map(e => L(D2_PIECE[e], mob ? 32 : 48, { ro: 2 }))] }));
  const [sr, rg0, st, tb, rg, zg, ...pcs] = R.L, pc = {}; els.forEach((e, j) => { pc[e] = pcs[j]; });
  const QF = new THREE.Quaternion().setFromAxisAngle(XAX, -Math.PI / 2), qy = new THREE.Quaternion(), dv = new V3();
  const P = {
    rune(a, spin, rv) { if (a < 0.02) return; const s = rv;
      qy.setFromAxisAngle(YUP, spin).multiply(QF); sr.put(0, 0.01, 0, qy, s, s, s, STC[els[0]].c1);
      qy.setFromAxisAngle(YUP, -spin * 1.6).multiply(QF); sr.put(0, 0.012, 0, qy, s * 0.62, s * 0.62, s * 0.62, STC[els[1 % N]].c1);
      rg0.put(0, 0.008, 0, QI, s * 1.06, 1, s * 1.06, ELC[els[N - 1]].dk); qy.setFromAxisAngle(YUP, spin * 0.5).multiply(QF); st.put(0, 0.014, 0, qy, s * 0.6, s * 0.6, s * 0.6, STC[els[N > 2 ? 2 : 0]].c2);
      for (const l of [sr, rg0, st]) l.alpha(a); },
    piece(x, y, z, ax, ay, az, w, h, el, tone) { const l = pc[el]; if (!l || h < 0.004) return; dv.set(ax, ay, az); if (dv.lengthSq() < 1e-8) dv.set(0, 1, 0); dv.normalize(); qDir(dv);
      const c = pal4(el)[tone | 0];
      if (el === 1) l.put(x, y, z, _q, w, 2 * h, w, c);
      else if (el === 4) { const s = h * 0.7 + w * 0.5; l.put(x + dv.x * h * 0.6, y + dv.y * h * 0.6, z + dv.z * h * 0.6, _q, s, s, s, c); }
      else if (el === 3) l.put(x + dv.x * h, y + dv.y * h, z + dv.z * h, _q, w, h, w, c);
      else l.put(x + dv.x * h, y + dv.y * h, z + dv.z * h, _q, w / 0.34, h, w / 0.34, c); },
    beam(x, y, z, dx, dy, dz, len, w, el, tone, a = 1) { if (len < 1e-3 || a < 0.03 || w < 0.002) return; dv.set(dx, dy, dz).normalize(); qDir(dv); const r = w * 0.5 * Math.min(1, 0.4 + 0.6 * a);
      tb.put(x, y, z, _q, r, len, r, tone === 2 ? STC[el].c2 : STC[el].c1); },
    ring(x, y, z, r, w, el, a = 1) { if (a < 0.04 || r < 0.01) return; rg.put(x, y, z, QI, r, 1, r, STC[el].c1, 0.45 + 0.55 * a); },
    zig(ax, ay, az, bx, by, bz, el, w, a = 1) { if (a < 0.04 || w < 0.003) return; dv.set(bx - ax, by - ay, bz - az); const ln = dv.length(); if (ln < 1e-3) return; dv.multiplyScalar(1 / ln); qDir(dv);
      const sx = Math.max(w / 0.07, ln * 0.35), flip = (zg.n + Math.floor(ax * 37 + bz * 11)) % 2 ? -1 : 1; zg.put(ax, ay, az, _q, sx * flip, ln, sx, zg.n % 2 ? STC[el].c2 : STC[el].c1); },
  };
  return handle(R, opts, (t) => { for (const l of R.L) l.begin(); const ok = plan.frame(t, P); for (const l of R.L) l.end(); return ok; });
}
export function countTris(obj) { let n = 0; obj.traverse(x => { if (x.isMesh && x.geometry) n += x.geometry.attributes.position.count / 3 * (x.isInstancedMesh ? x.count : 1); }); return Math.round(n); }

// ================================================================ 架式、劍氣（stance）
// 六七衝鋒（1.9 秒）：金色七段顯示器風格的立體「6」「7」＋暗金描邊，出場彈跳、掂一掂，0.62 秒後往前衝
const SEG = { a: [0, 1, 0.62, 0.14], b: [0.31, 0.5, 0.14, 0.62], c: [0.31, -0.5, 0.14, 0.62], d: [0, -1, 0.62, 0.14], e: [-0.31, -0.5, 0.14, 0.62], f: [-0.31, 0.5, 0.14, 0.62], g: [0, 0, 0.62, 0.14] };
const DIGIT = { 6: 'acdefg', 7: 'abc' };
export function createSixSeven(opts = {}) {
  const mob = !!opts.mobile, DUR = opts.dur ?? 1.9, speed = opts.dist ?? 4.5, selfMove = opts.selfMove ?? true, T_GO = 0.62;
  const dir = (opts.dir ? new V3().copy(opts.dir) : new V3(0, 0, -1)).normalize(), face = (opts.face ? new V3().copy(opts.face) : new V3(0, 0, 1)).normalize();
  const R = take('q67' + mob, () => ({ L: [L(G.box, 12, { ro: 6 }), L(G.box, 12, { ro: 5 }), L(G.gem, mob ? 10 : 16, { ro: 3 })], T: table(16, 67, r => ({ a: r() * TAU, r: 0.22 + r() * 0.38, l: 0.35 + r() * 0.7, ph: r() })) })); sized(R, SIZE.sixseven);
  const qf = new THREE.Quaternion().setFromUnitVectors(ZAX, face), mv = new V3();
  return handle(R, opts, (t) => {
    if (t > DUR) return false;
    const [fc, ol, ln] = R.L; fc.begin(); ol.begin(); ln.begin();
    const pop = eBack(t / 0.3), fade = 1 - sstep(DUR - 0.25, DUR, t), dist = t <= T_GO ? 0 : speed * (0.35 * ((t - T_GO) / (DUR - T_GO)) + 0.65 * ((t - T_GO) / (DUR - T_GO)) ** 2);
    mv.copy(dir).multiplyScalar(selfMove ? dist : 0); const S = 0.25 * pop * fade, bob = t < T_GO ? Math.sin(t * 22) * 0.07 * sstep(0.15, 0.3, t) * (1 - sstep(0.5, T_GO, t)) : 0;
    for (const [dg, x0, by] of [[6, -0.19, bob], [7, 0.19, -bob]]) for (const sname of DIGIT[dg]) { const s = SEG[sname];
      _v.set(x0 + s[0] * S * 0.8, by + s[1] * S, 0).applyQuaternion(qf).add(mv);
      fc.put(_v.x, _v.y, _v.z, qf, s[2] * S, s[3] * S, 0.14 * S * 2, GOC.main); ol.put(_v.x, _v.y, _v.z, qf, s[2] * S + 0.05 * S * 2, s[3] * S + 0.05 * S * 2, 0.1 * S * 2, GOC.dark); }
    if (t > T_GO) for (let i = 0; i < ln.cap; i++) { const p = R.T[i], u = ((t - T_GO) * (1.5 + p.l) + p.ph) % 1; _v.set(Math.cos(p.a) * p.r, Math.sin(p.a) * p.r, 0).applyQuaternion(qf).add(mv).addScaledVector(dir, -u * 1.2); qDir(dir);
      ln.put(_v.x, _v.y, _v.z, _q, 0.015 * fade, p.l * 0.5 * fade, 0.015 * fade, i % 2 ? GOC.main : GOC.hi); }
    fc.end(); ol.end(); ln.end();
  });
}
// 劍氣：el 0 火 1 冰 2 雷 3 風 4 土；thrust＝false 新月橫劈、true 突刺；沿 dir 以 speed 前進（selfMove）；life 秒後 0.35 秒散掉
export function createSwordWave(el = 0, thrust = false, opts = {}) {
  if (typeof el === 'object') { opts = el; el = opts.el ?? 0; thrust = !!opts.thrust; }
  el = clamp(el | 0, 0, 4); const mob = !!opts.mobile, selfMove = opts.selfMove ?? true;
  const speed = opts.speed ?? (thrust ? 9 : 6.5), LIFE = opts.life ?? (thrust ? 0.5 : 0.65), hitAt = opts.hitAt ?? null, END = LIFE + 0.35;
  const dir = (opts.dir ? new V3().copy(opts.dir) : new V3(0, 0, -1)).normalize();
  const R = take('qsw' + el + (thrust ? 't' : '') + mob, () => ({ L: [L(thrust ? G.gem : G.moon, 3, { ro: 4 }), L(PIECE[el] === G.band ? G.gem : PIECE[el], mob ? 8 : 12, { ro: 3 }), L(G.ringT, 2, { ro: 2 })], T: table(14, 141 + el, r => ({ d: unit(r), a: r(), b: r() })) })); sized(R, thrust ? SIZE.thrust : 1);
  const K = SAC[el], qd = new THREE.Quaternion().setFromUnitVectors(new V3(0, 0, -1), dir).multiply(new THREE.Quaternion().setFromAxisAngle(new V3(0, 0, -1), 0.45)),   /* 新月往一邊斜 0.45 弧度：側面看也看得到一道弧（精美版的刀光有厚度） */ mv = new V3(), qt = new THREE.Quaternion().setFromUnitVectors(YUP, dir);
  return handle(R, opts, (t) => {
    if (t >= END - 1e-4) return false;
    const [bl, pc, rg] = R.L; bl.begin(); pc.begin(); rg.begin();
    const fade = 1 - sstep(LIFE, END, t), g = eOut(t / 0.06); mv.copy(dir).multiplyScalar(selfMove ? speed * Math.min(t, LIFE) : 0);
    if (thrust) { const ln = 0.9 * g, w = 0.16 * fade; bl.put(mv.x, mv.y, mv.z, qt, w * 1.5, ln * 1.05, w * 1.5, K.dark); bl.put(mv.x, mv.y, mv.z, qt, w, ln, w, K.main); bl.put(mv.x, mv.y, mv.z, qt, w * 0.45, ln * 1.08, w * 0.45, K.edge);
      for (let i = 0; i < 2; i++) { const u = (t * 3 + i * 0.5) % 1, rr = 0.15 + 0.35 * u; _v.copy(mv).addScaledVector(dir, -u * 0.8); rg.put(_v.x, _v.y, _v.z, qt, rr * fade, rr, rr * fade, i ? K.edge : K.main); } }
    else { const s = 0.8 * g, sp = 1 + 0.25 * eOut(t / LIFE); _q2.copy(qd); bl.put(mv.x, mv.y, mv.z, _q2, s * sp * 1.06, 1, s * 1.08, K.dark); bl.put(mv.x, mv.y + 0.001, mv.z, _q2, s * sp, 1, s, K.main); bl.put(mv.x, mv.y + 0.002, mv.z, _q2, s * sp * 0.98, 1, s * 1.02, K.edge, 1); bl.mesh.material.opacity = fade; }
    for (let i = 0; i < pc.cap; i++) { const p = R.T[i], u = (t * 2.5 + p.a) % 1, x = (p.a - 0.5) * 1.4; _v.set(x, (p.b - 0.5) * 0.2, 0.15 + u * 0.6).applyQuaternion(qd).add(mv); const s = 0.05 * (1 - u) * fade;
      if (el === 2) { pc.put(_v.x, _v.y, _v.z, qAxis(YUP, i + Math.floor(t / 0.05)), s * 6, s * 6, s * 6, i % 2 ? K.main : K.edge); continue; }
      pc.put(_v.x, _v.y, _v.z, el === 4 ? qEul(t * 5 + i, i, 0) : qt, s, el === 4 ? s : s * 3, s, i % 2 ? K.main : K.deep); }
    if (hitAt != null && t > hitAt) { const e = clamp((t - hitAt) / 0.35, 0, 1), rr = 0.6 * eOut(e); rg.put(mv.x, mv.y, mv.z, qt, rr, rr, rr, K.edge); rg.alpha(1 - e); }
    bl.end(); pc.end(); rg.end();
  });
}
// 精美版 stance.js 還有雙槍子彈、時間停止、重力井（遊戲目前沒有呼叫）→ 快速版不做；preloadSwordHits 保留空函式（介面一樣）
export function preloadSwordHits() { return Promise.resolve(); }

// ================================================================ 法印、疊陣、結界（seal）
// 手心法印：XY 平面、面向 +Z、直徑約 1：外圈刻度環＋八角內環＋五芒星，內外反方向轉；el2＝融合時內圈換第二個元素的色
export function createPalmSeal(opts = {}) {
  const el = typeof opts.el === 'number' ? clamp(opts.el, 0, 5) | 0 : 5, el2 = typeof opts.el2 === 'number' ? clamp(opts.el2, 0, 5) | 0 : el, mob = !!opts.mobile;
  const R = take('qps' + el + '_' + el2, () => ({ L: [L(G.sealRing, 1, { ro: 0, dw: false }), L(G.poly, 2, { ro: 1, dw: false }), L(G.star, 1, { ro: 2, dw: false })] }));
  const c1 = SEC[el], c2 = SEC[el2];
  return handle(R, opts, (t, dt, s) => {
    const fade = s.fade ?? 1; if (fade <= 0 && t > 0.05) return false;
    const [rg, pl, st] = R.L, k = eBack(t / 0.18); rg.begin(); pl.begin(); st.begin();
    rg.put(0, 0, 0, qAxis(ZAX, t * 0.6), 0.5 * k, 0.5 * k, 1, c1); pl.put(0, 0, 0.01, qAxis(ZAX, -t * 0.9), 0.36 * k, 0.36 * k, 1, c2); pl.put(0, 0, 0.02, qAxis(ZAX, t * 1.2 + 0.4), 0.2 * k, 0.2 * k, 1, c1, 0.85);
    st.put(0, 0, 0.015, qAxis(ZAX, -t * 0.4), 0.33 * k, 0.33 * k, 1, c2);
    for (const l of R.L) l.alpha(fade); rg.end(); pl.end(); st.end();
  });
}
// 連印疊陣的一圈：介面跟精美版一樣只有 obj（一個網格）＋ set(el, op, t)；照深度測試（手背遮罩擋得住）
export function createStackRing(opts = {}) {
  const ly = L(G.sealRing, 1, { dw: false }); const me = ly.mesh; me.visible = true; me.count = 1;
  ly.begin(); ly.put(0, 0, 0, QI, 0.5, 0.5, 1, SEC[clamp(opts.el | 0, 0, 5)]); ly.end(); me.visible = true;
  let cur = -1;
  return { obj: me, set(el, op, t) { el = clamp(el | 0, 0, 5); if (el !== cur) { cur = el; const c = SEC[el], a = me.instanceColor.array; a[0] = c.r; a[1] = c.g; a[2] = c.b; me.instanceColor.needsUpdate = true; } me.material.opacity = clamp(op, 0, 1); } };
}
// 結界法陣（光之盾的大法陣）：{ obj, ring, star, inner, update(t, age, fade, dt), dispose }；直徑 1（遊戲群組縮放 2R）
//   ground＋arc：森林地面結界 → 本地 +Y 那半圈的矮牆（往 +Z 長高），近半圈不畫
export function createWardSeal(opts = {}) {
  const el = clamp((opts.el ?? 5) | 0, 0, 5), ground = !!opts.ground && el < 5, arc = ground && !!opts.arc;
  const R = take('qws' + el + (arc ? 'a' : ''), () => ({ L: [L(G.sealRing, 1, { ro: 0, dw: false }), L(G.star, 1, { ro: 1, dw: false }), L(G.poly, 1, { ro: 2, dw: false }), L(G.wall, 1, { ro: 3, dw: false })] }));
  const c = SEC[el], [rg, st, inn, wall] = R.L; let dead = false;
  return { obj: R.obj, ring: rg.mesh, star: st.mesh, inner: inn.mesh,
    update(t, age, fade, dt) { if (dead) return; const rv = eOut(age / 0.5), rs = eOut(Math.max(0, age - 0.12) / 0.5), op = fade * (0.9 + 0.1 * Math.sin(t * 4));
      rg.begin(); st.begin(); inn.begin(); wall.begin();
      if (arc) { const h = 0.25 * 1.25 * rv; wall.put(0, 0, 0, QI, 0.5, 0.5, h, c); rg.put(0, 0, 0, qAxis(ZAX, t * 0.3), 0.5 * rv, 0.5 * rv, 1, c, 0.8); }
      else { rg.put(0, 0, 0, qAxis(ZAX, t * 0.3), 0.5 * rv, 0.5 * rv, 1, c); st.put(0, 0, 0.005, qAxis(ZAX, -t * 0.5), 0.42 * rs, 0.42 * rs, 1, c, 0.9); inn.put(0, 0, 0.01, qAxis(ZAX, t * 0.8), 0.22 * rs, 0.22 * rs, 1, c); }
      for (const l of R.L) l.alpha(op); rg.end(); st.end(); inn.end(); wall.end(); },
    dispose() { if (dead) return; dead = true; give(R); } };
}
export const SEAL_ELEMENTS = ['火', '冰', '雷', '風', '土', '陣'];

// ================================================================ 落地半球（dome）
// 原點＝半球底部中心、y 朝上；obj 已依 radius 縮放（遊戲不要再改 obj.scale）
// 時間軸跟精美版一樣：0～0.12 秒撐開（略衝過頭再回彈）→ 停 linger 秒 → 0.25 秒由上往下收掉
export function createDome(opts = {}) {
  const el = clamp(Math.round(typeof opts.el === 'number' ? opts.el : 5), 0, 5), RAD = Math.max(0.2, +opts.radius || 2.5), LG = clamp(opts.linger ?? 0.8, 0.5, 1), mob = !!opts.mobile;
  const R = take('qdm' + el, () => ({ L: [L(G.hemi, 1, { ro: 1, dw: false, op: 0.32 }), L(G.ring, 2, { ro: 3, dw: false }), L(el === 1 ? G.crystal : el === 4 ? G.rock : el === 2 ? G.zig : G.gem, 8, { ro: 4 })], T: table(8, 151 + el, r => ({ a: r(), b: r() })) })); sized(R, SIZE.dome);
  const c = DOC[el], END = 0.12 + LG + 0.25;
  const h = handle(R, { scale: RAD }, (t) => {
    if (t > END) return false;
    const [hm, rg, pc] = R.L; hm.begin(); rg.begin(); pc.begin();
    const g = t < 0.12 ? eBack(t / 0.12) : 1, out = sstep(0.12 + LG, END, t), sy = g * (1 - out);
    hm.put(0, 0, 0, qAxis(YUP, t * 0.4), g, sy, g, c); hm.alpha(1 - out * 0.5);
    rg.put(0, 0.01, 0, QI, g, 1, g, c); rg.put(0, 0.015, 0, QI, g * 0.9, 1, g * 0.9, c, 0.7); rg.alpha(1 - out);
    const fl = sstep(0, 0.05, t) * (1 - sstep(0.15, 0.3, t));
    for (let i = 0; i < pc.cap; i++) { const p = R.T[i], a = i / pc.cap * TAU + p.a * 0.5, s = 0.06 * (fl + (1 - out) * 0.5); pc.put(Math.cos(a) * 0.95 * g, 0.1 + 0.5 * p.b * fl, Math.sin(a) * 0.95 * g, el === 4 ? qEul(i, t * 3, 0) : QI, s, s * (el === 4 ? 1 : 2.5), s, c); }
    hm.end(); rg.end(); pc.end();
  });
  return h;
}
export const DOME_TIMING = { grow: 0.12, fade: 0.25 };
