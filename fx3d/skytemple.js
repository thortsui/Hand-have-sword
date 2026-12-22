// fx3d/skytemple.js — Boss 模式的場地「雲海上的浮空神殿」（2026-12-22，使用者給的參考圖：灰調、雲海、石造神殿平台、火盆、浮空島、漂浮碎石）
// 全部程式生成（不下載模型、貼圖）。繪製次數固定：神殿 1、地磚 1、遠景 1、碎石 2、火 1、瀑布 1、雲海 1、天空 1。
// 座標跟 boss.js 一樣：玩家在原點、面向 -z；平台頂 y＝PY；巨人在 z＝-22，腳在 y＝0，雲海蓋住牠的腳（y＝SEA）。
// 規則：巨人兩臂的法陣最低在 y≈3，正前方（|x| < 6）不放欄杆和柱子，站在平台上任何位置都看得到。
import * as THREE from 'three';

export const SEA = 2.7;
const HORIZON = [196, 194, 190];   // 地平線的顏色＝霧的顏色（0～255，sRGB），遠景才接得起來

function rng(seed) { let s = seed >>> 0; return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296; }
// ---- 數值雜訊（烤天空、雲海用）----
function noise3(seed) {
  const r = rng(seed), P = new Float32Array(4096); for (let i = 0; i < 4096; i++) P[i] = r();
  const h = (x, y, z) => P[((x * 73 + y * 1579 + z * 3391) % 4096 + 4096) % 4096], f = t => t * t * (3 - 2 * t);
  return (x, y, z) => { const X = Math.floor(x), Y = Math.floor(y), Z = Math.floor(z), u = f(x - X), v = f(y - Y), w = f(z - Z), l = (a, b, t) => a + (b - a) * t;
    return l(l(l(h(X, Y, Z), h(X + 1, Y, Z), u), l(h(X, Y + 1, Z), h(X + 1, Y + 1, Z), u), v), l(l(h(X, Y, Z + 1), h(X + 1, Y, Z + 1), u), l(h(X, Y + 1, Z + 1), h(X + 1, Y + 1, Z + 1), u), v), w); };
}
const sm = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

export function buildSkyTemple({ low = true, py = 3.6, dist = 22 } = {}) {
  const root = new THREE.Group(); root.name = 'skyTemple'; const near = new THREE.Group(); root.add(near);   // near：平台、地磚、火、巨人腰際的霧；直拿時跟巨人一起往後移（shift）
  const R = rng(1222), PY = py, time = { value: 0 };
  const fogCol = new THREE.Color().setRGB(HORIZON[0] / 255, HORIZON[1] / 255, HORIZON[2] / 255, THREE.SRGBColorSpace);
  const background = fogCol.clone(), fog = new THREE.Fog(fogCol.clone(), 30, 130);

  // ---- 天空：一次烤成一張貼圖（灰雲、左上方的太陽和光束），之後每格只是貼圖 ----
  {
    const W = low ? 512 : 1024, H = W / 4, D = new Uint8Array(W * H * 4), n = noise3(7), sun = new THREE.Vector3(-0.5, 0.42, -0.76).normalize(), up = new THREE.Vector3(0, 1, 0), sx = new THREE.Vector3().crossVectors(up, sun).normalize(), sy = new THREE.Vector3().crossVectors(sun, sx);
    for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {   // 上半球：v 0（地平線）→ 1（頭頂）
      const el = (j / (H - 1)) * Math.PI / 2, az = i / W * Math.PI * 2, x = Math.sin(az) * Math.cos(el), y = Math.sin(el), z = -Math.cos(az) * Math.cos(el);
      const k = 1 / (y + 0.28), a = x * k * 2.1 + 40, b = z * k * 2.1 + 40; let c = 0, am = 0.5, fr = 1; for (let o = 0; o < (low ? 4 : 5); o++) { c += am * n(a * fr, b * fr, o * 9.1 + y * 1.5); am *= 0.5; fr *= 2.07; }
      const c2 = n(a * 1.9 - 0.35 * sun.x + 3, b * 1.9 + 7, 3), cl = sm(0.36, 0.62, c), sd = Math.max(0, x * sun.x + y * sun.y + z * sun.z);
      const px = x * sx.x + y * sx.y + z * sx.z, pyy = x * sy.x + y * sy.y + z * sy.z, an = Math.atan2(px, -pyy), ray = Math.pow(n(an * 7 + 20, 1, 1), 2) * sm(0.55, 0.97, sd) * sm(1.35, 0.1, Math.abs(an));
      const glow = Math.pow(sd, 26) * 1.1 + Math.pow(sd, 5) * 0.34, dark = sm(0.05, 0.75, y) * 0.62 + 0.12 * sm(0, 1, x);
      const base = [150 - 74 * dark, 156 - 72 * dark, 166 - 66 * dark], lit = [214 - 92 * dark - 50 * c2 * cl, 211 - 90 * dark - 50 * c2 * cl, 207 - 84 * dark - 46 * c2 * cl], warm = [255, 232, 188], hz = sm(0.24, 0.0, y), q = (j * W + i) * 4;
      for (let e = 0; e < 3; e++) { let v = base[e] + (lit[e] - base[e]) * cl; v += (warm[e] - v) * Math.min(0.92, glow * (0.55 + 0.45 * cl) + ray * 0.5); v += (HORIZON[e] - v) * hz; D[q + e] = Math.max(0, Math.min(255, v)); } D[q + 3] = 255;
    }
    const tx = new THREE.DataTexture(D, W, H, THREE.RGBAFormat); tx.colorSpace = THREE.SRGBColorSpace; tx.magFilter = tx.minFilter = THREE.LinearFilter; tx.wrapS = THREE.RepeatWrapping; tx.needsUpdate = true;
    const g = new THREE.SphereGeometry(130, 40, 14, 0, Math.PI * 2, 0, Math.PI / 2 + 0.06), P = g.attributes.position, U = g.attributes.uv;
    // uv：u＝方位（0＝正前方 -z，往右增加）、v＝仰角；接縫放在背後
    const ng = g.toNonIndexed(); const Q = ng.attributes.position, V = ng.attributes.uv; for (let t = 0; t < Q.count; t += 3) { const us = [0, 1, 2].map(k => Math.atan2(Q.getX(t + k), -Q.getZ(t + k)) / (Math.PI * 2)); const top = [0, 1, 2].map(k => Math.hypot(Q.getX(t + k), Q.getZ(t + k)) < 1); const ref = us[top.indexOf(false)]; for (let k = 0; k < 3; k++) { let u = top[k] ? ref : us[k]; if (u - ref > 0.5) u -= 1; if (ref - u > 0.5) u += 1; V.setXY(t + k, u, Math.max(0.004, Math.min(0.996, Math.asin(Math.max(-1, Math.min(1, Q.getY(t + k) / 130))) / (Math.PI / 2)))); } }
    g.dispose();
    const m = new THREE.Mesh(ng, new THREE.MeshBasicMaterial({ map: tx, side: THREE.BackSide, fog: false, depthWrite: false })); m.renderOrder = -20; m.frustumCulled = false; m.name = 'sky'; root.add(m);
  }

  // ---- 合併幾何：每個零件帶頂點色，最後一次畫完 ----
  const bag = () => ({ p: [], c: [] });
  const M = new THREE.Matrix4(), V3 = THREE.Vector3, E = new THREE.Euler(), Qt = new THREE.Quaternion();
  function put(b, geo, x, y, z, o = {}) {   // o：s 縮放（數字或 [x,y,z]）、r 旋轉 [x,y,z]、v 明度、t 色偏 [r,g,b]、base 外層矩陣
    const g = geo.index ? geo.toNonIndexed() : geo, P = g.attributes.position, s = o.s == null ? [1, 1, 1] : Array.isArray(o.s) ? o.s : [o.s, o.s, o.s], r = o.r || [0, 0, 0], t = o.t || [1, 0.975, 0.93], v0 = o.v == null ? 0.52 : o.v, a = new V3(), pv = 0.82 + R() * 0.36, hue = (R() - 0.5) * 0.1;   // 每塊石頭自己的明暗、冷暖
    M.compose(new V3(x, y, z), Qt.setFromEuler(E.set(r[0], r[1], r[2])), new V3(s[0], s[1], s[2])); if (o.base) M.premultiply(o.base);
    for (let i = 0; i < P.count; i += 3) { const v = v0 * pv * (0.93 + R() * 0.14); for (let k = 0; k < 3; k++) { a.fromBufferAttribute(P, i + k).applyMatrix4(M); b.p.push(a.x, a.y, a.z); b.c.push(v * t[0] * (1 + hue), v * t[1], v * t[2] * (1 - hue)); } }
    if (g !== geo) g.dispose();
  }
  const stone = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95, metalness: 0, flatShading: true });
  const done = (b, name) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(b.p, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(b.c, 3)); g.computeVertexNormals(); const m = new THREE.Mesh(g, stone); m.name = name; m.renderOrder = -5; (name === 'temple' ? near : root).add(m); return m; };
  const box = new THREE.BoxGeometry(1, 1, 1), SEG = low ? 7 : 12, cyl = new THREE.CylinderGeometry(0.5, 0.5, 1, SEG), cylT = new THREE.CylinderGeometry(0.42, 0.5, 1, SEG), bal = new THREE.CylinderGeometry(0.5, 0.5, 1, low ? 4 : 6), rock = new THREE.IcosahedronGeometry(1, 0), rock1 = new THREE.IcosahedronGeometry(1, 1);
  const arch = (() => {   // 一格拱：寬 1、柱頂到橫樑（單位拱，寬 1 高 0.72 深 1；拱洞半徑 0.4）
    const s = new THREE.Shape(); s.moveTo(-0.5, 0); s.lineTo(-0.4, 0); s.absarc(0, 0, 0.4, Math.PI, 0, true); s.lineTo(0.5, 0); s.lineTo(0.5, 0.6); s.lineTo(-0.5, 0.6); s.closePath();
    const g = new THREE.ExtrudeGeometry(s, { depth: 1, bevelEnabled: false, curveSegments: low ? 6 : 12 }); g.translate(0, 0, -0.5); return g;
  })();
  const gable = (() => { const s = new THREE.Shape(); s.moveTo(-0.5, 0); s.lineTo(0.5, 0); s.lineTo(0, 0.42); s.closePath(); const g = new THREE.ExtrudeGeometry(s, { depth: 1, bevelEnabled: false }); g.translate(0, 0, -0.5); return g; })();
  const column = (b, x, y, z, h, w, base, broken) => { put(b, box, x, y + 0.09 * w / 0.5, z, { s: [w * 1.45, 0.18 * w / 0.5, w * 1.45], base }); put(b, cylT, x, y + h / 2, z, { s: [w, h, w], v: 0.56, base }); if (broken) put(b, rock, x, y + h, z, { s: [w * 0.47, w * 0.35, w * 0.47], r: [R(), R() * 6, 0], base }); else { put(b, cyl, x, y + h - 0.1 * w, z, { s: [w * 1.15, 0.2 * w, w * 1.15], base }); put(b, box, x, y + h + 0.08 * w, z, { s: [w * 1.5, 0.2 * w, w * 1.5], v: 0.58, base }); } };
  // 一排拱廊：從 x＝0 沿 +x 走 n 格，每格寬 s，柱高 h；br＝最後幾格斷掉
  const arcade = (b, n, s, h, dp, base, br = 0) => { for (let i = 0; i <= n; i++) column(b, i * s, 0, 0, i > n - br ? h * (0.35 + R() * 0.4) : h, s * 0.2, base, i > n - br); for (let i = 0; i < n - br; i++) { put(b, arch, (i + 0.5) * s, h + s * 0.03, 0, { s: [s, s, dp], base }); put(b, box, (i + 0.5) * s, h + s * 0.66, 0, { s: [s * 1.02, s * 0.1, dp * 1.35], v: 0.6, base }); } if (br) for (let k = 0; k < 3; k++) put(b, box, (n - br) * s + 0.1 * s * k, h + s * (0.12 + 0.16 * k), 0, { s: [s * (0.34 - 0.08 * k), s * 0.17, dp * 0.92], r: [0, 0, (R() - 0.5) * 0.2], base }); };
  const at = (x, y, z, ry = 0, s = 1, rz = 0) => new THREE.Matrix4().compose(new V3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(0, ry, rz)), new V3(s, s, s));

  // ---- 平台：x ±9、z -6～8，頂面 PY；邊緣一圈線腳、底下是懸空的岩體 ----
  const T = bag(), X0 = 9, ZF = -6, ZB = 15, ZC = (ZF + ZB) / 2, ZL = ZB - ZF;
  put(T, box, 0, PY - 0.42, ZC, { s: [X0 * 2, 0.78, ZL], v: 0.46 }); put(T, box, 0, PY - 0.95, ZC, { s: [X0 * 2 - 0.5, 0.5, ZL - 0.5], v: 0.38 });
  put(T, box, 0, PY - 0.12, ZF + 0.02, { s: [X0 * 2 + 0.3, 0.2, 0.5], v: 0.56 }); for (const s of [-1, 1]) put(T, box, s * X0, PY - 0.13, ZC, { s: [0.5, 0.2, ZL + 0.26], v: 0.56 });
  for (let k = 0; k < (low ? 22 : 44); k++) { const u = R() * 2 - 1, w = R() * 2 - 1, d = 1 - Math.max(Math.abs(u), Math.abs(w)); put(T, rock, u * X0 * 0.86, PY - 1.7 - d * 5 - R(), ZC + w * ZL * 0.42, { s: [1.3 + R() * 1.4, 1 + R() * 2.4, 1.3 + R() * 1.4], r: [R(), R() * 6, R()], v: 0.3, t: [1, 0.98, 0.95] }); }
  // 欄杆：前緣留 |x| < 6 的缺口（巨人貼著平台，手臂在這裡），左右兩側、後面都有；有幾段斷掉
  const rail = (x0, z0, x1, z1) => { const L = Math.hypot(x1 - x0, z1 - z0), a = -Math.atan2(z1 - z0, x1 - x0), B = at(x0, PY, z0, a), n = Math.round(L / (low ? 0.42 : 0.32)); put(T, box, L / 2, 0.07, 0, { s: [L, 0.14, 0.3], base: B }); let run = 0;
    for (let i = 0; i < n; i++) { const x = (i + 0.5) * L / n; put(T, bal, x, 0.37, 0, { s: [0.13, 0.5, 0.13], v: 0.58, base: B }); } put(T, box, L / 2, 0.68, 0, { s: [L, 0.13, 0.32], v: 0.6, base: B }); return run; };
  const post = (x, z, h = 0.92) => { put(T, box, x, PY + h / 2, z, { s: [0.52, h, 0.52], v: 0.54 }); put(T, box, x, PY + h + 0.04, z, { s: [0.66, 0.12, 0.66], v: 0.6 }); };
  for (const s of [-1, 1]) { rail(s * 6.7, ZF + 0.3, s * 8.4, ZF + 0.3); post(s * 6.4, ZF + 0.3, 0.98); post(s * 8.68, ZF + 0.3, 1.0); rail(s * 8.7, ZF + 0.6, s * 8.7, -3.6); rail(s * 8.7, 1.6, s * 8.7, ZB - 0.4); }
  rail(-8.4, ZB - 0.3, 8.4, ZB - 0.3); put(T, rock, 2.2, PY + 0.02, ZF + 0.5, { s: [0.24, 0.16, 0.2], v: 0.5 }); put(T, rock, -2.35, PY + 0.02, ZF + 0.9, { s: [0.18, 0.13, 0.22], v: 0.5 });
  // 斷柱（前緣）、兩側的山牆門樓、拱廊
  for (const s of [-1, 1]) {
    column(T, s * 7.3, PY, ZF + 1.0, 2.4 - (s > 0 ? 0.9 : 0), 0.42, null, true);
    for (const z of [-3.1, -0.9]) for (const x of [7.4, 8.8]) column(T, s * x, PY, z, 3.3, 0.46, null, false);   // 門樓四根柱
    put(T, box, s * 8.1, PY + 3.62, -2, { s: [2.3, 0.42, 3.2], v: 0.56 }); put(T, gable, s * 8.1, PY + 3.83, -2, { s: [3.5, 2.6, 2.5], r: [0, Math.PI / 2, 0], v: 0.54 });
    arcade(T, 4, 1.75, 2.7, 0.5, at(s * 8.1, PY, 0.4, -Math.PI / 2), s > 0 ? 1 : 2);
  }
  // 火盆（四個；火焰另外畫）
  const bowls = []; const bowlG = new THREE.CylinderGeometry(0.42, 0.2, 0.26, SEG); for (const s of [-1, 1]) for (const [x, y, z] of [[6.4, PY + 1.08, ZF + 0.3], [8.68, PY + 1.1, ZF + 0.3]]) { put(T, bowlG, s * x, y + 0.13, z, { v: 0.2, t: [1, 0.88, 0.74] }); bowls.push([s * x, y + 0.24, z]); }
  done(T, 'temple');

  // ---- 地磚（貼圖一張：方磚、縫、裂痕、中央圓形拼花）----
  {
    const N = low ? 512 : 1024, cv = document.createElement('canvas'); cv.width = cv.height = N; const g = cv.getContext('2d'), k = N / 18; g.fillStyle = '#a29d93'; g.fillRect(0, 0, N, N);
    for (let y = 0; y < 18; y++) for (let x = 0; x < 18; x++) { const v = 150 + R() * 26 | 0; g.fillStyle = `rgb(${v},${v - 4},${v - 13})`; g.fillRect(x * k + 1, y * k + 1, k - 2, k - 2); }
    const cx = N / 2, cy = 6 * k * 18 / ZL, Y = z => (z - ZF) / ZL * N, zy = Y(0), kx = N / 18, kz = N / ZL; g.save(); g.translate(cx, zy); g.scale(kx, kz);   // 之後單位＝公尺，圓心＝玩家
    g.fillStyle = '#938b7e'; g.beginPath(); g.arc(0, 0, 3.6, 0, 7); g.fill(); g.strokeStyle = '#6d665b'; for (const [r, w] of [[3.6, 0.12], [3.2, 0.05], [2.2, 0.09], [1.0, 0.08]]) { g.lineWidth = w; g.beginPath(); g.arc(0, 0, r, 0, 7); g.stroke(); }
    for (let i = 0; i < 24; i++) { const a = i / 24 * Math.PI * 2; g.fillStyle = i % 2 ? '#7f776a' : '#aaa294'; g.beginPath(); g.arc(0, 0, 3.12, a, a + Math.PI / 12); g.arc(0, 0, 2.32, a + Math.PI / 12, a, true); g.fill(); }
    g.lineWidth = 0.07; g.strokeStyle = '#6d665b'; for (let q = 0; q < 2; q++) { g.beginPath(); for (let i = 0; i <= 4; i++) { const a = (i / 4 + q / 8) * Math.PI * 2; g.lineTo(Math.cos(a) * 2.15, Math.sin(a) * 2.15); } g.stroke(); }
    g.lineWidth = 0.035; g.strokeStyle = '#5d574e'; for (let i = 0; i < 12; i++) { let x = (R() - 0.5) * 16, y = -5.5 + R() * 12, a = R() * 6.3; g.beginPath(); g.moveTo(x, y); for (let s = 0; s < 6; s++) { a += (R() - 0.5) * 1.3; x += Math.cos(a) * 0.45; y += Math.sin(a) * 0.45; g.lineTo(x, y); } g.stroke(); } g.restore();
    const tx = new THREE.CanvasTexture(cv); tx.colorSpace = THREE.SRGBColorSpace; tx.anisotropy = 4; const f = new THREE.PlaneGeometry(X0 * 2 - 0.4, ZL - 0.4); f.rotateX(-Math.PI / 2);
    const m = new THREE.Mesh(f, new THREE.MeshStandardMaterial({ map: tx, roughness: 0.95 })); m.position.set(0, PY, ZC); m.renderOrder = -4; m.name = 'floor'; near.add(m);
  }

  // ---- 遠景：浮空島＋遺跡、從雲裡伸出來的斷拱廊 ----
  const F = bag(), falls = [];
  const island = (x, y, z, s, ry, kind) => { const B = at(x, y, z, ry, s); for (let k = 0; k < (low ? 9 : 16); k++) { const a = R() * 6.3, r = Math.sqrt(R()) * 3.4, d = 1 - r / 4; put(F, rock1, Math.cos(a) * r, -0.9 - d * 1.9 * R(), Math.sin(a) * r * 0.7, { s: [1.3 + R(), 0.8 + d * 2.6, 1.2 + R()], r: [R() * 0.5, R() * 6, R() * 0.5], v: 0.33, base: B }); }
    put(F, cyl, 0, 0.1, 0, { s: [8.6, 0.5, 6], v: 0.4, t: [0.93, 1, 0.84], base: B });
    if (kind === 0) { arcade(F, 4, 1.3, 2.1, 0.5, B.clone().multiply(at(-2.6, 0.3, 0.4)), 1); put(F, box, 1.6, 1.0, -1.2, { s: [1.6, 1.6, 1.4], base: B }); put(F, gable, 1.6, 1.8, -1.2, { s: [2, 1.6, 1.7], base: B }); }
    else { for (const q of [-0.8, 0.8]) for (const w of [-0.8, 0.8]) column(F, q, 0.3, w, 2.5, 0.3, B, false); put(F, box, 0, 3.02, 0, { s: [2.3, 0.35, 2.3], base: B }); for (const q of [-0.5, 0.5]) for (const w of [-0.5, 0.5]) column(F, q, 3.2, w, 1.2, 0.2, B, false); put(F, cyl, 0, 4.6, 0, { s: [1.6, 0.4, 1.6], base: B }); arcade(F, 2, 1.2, 1.5, 0.4, B.clone().multiply(at(1.4, 0.3, 0.2)), 1); }
    falls.push([x + s * 1.9 * Math.cos(ry), y + 0.1 * s, z + s * 3.02, s * 0.75, s * 7]); };
  island(-31, 11, -48, 1.7, 0.3, 0); island(34, 12.5, -52, 1.8, -0.35, 1); island(24, 6.5, -44, 1.15, -0.5, 0); island(-52, 8, -30, 1.8, 0.9, 1); island(56, 9, 14, 2, -1.6, 0); island(-46, 10, 30, 2, 2.1, 0); island(8, 9, 62, 2, 3.1, 1);
  for (const [x, z, ry, n, s, rz] of [[-26, -30, 0.5, 4, 3.2, 0.1], [18, -34, -0.35, 4, 3, -0.08], [-13, -46, 0.1, 3, 3.4, -0.12], [31, -22, -0.9, 4, 3.4, 0.06], [-34, -8, 1.3, 4, 3.4, -0.05], [30, 16, -1.8, 5, 3.4, 0.05], [-20, 34, 2.6, 5, 3.4, 0.05]]) arcade(F, n, 1, 1.9, 0.42, at(x, SEA - 1.4, z, ry, s, rz), 1);
  done(F, 'ruins');

  // ---- 瀑布：從島緣流下，往下變淡（一次繪製）----
  {
    const p = [], u = []; for (const [x, y, z, w, h] of falls) for (const [a, b] of [[0, 0], [1, 0], [1, 1], [0, 0], [1, 1], [0, 1]]) { p.push(x + (a - 0.5) * w * (1 + 0.5 * b), y - b * h, z + 0.3 * b); u.push(a, b); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(u, 2));
    const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms: { t: time }, transparent: true, depthWrite: false, side: THREE.DoubleSide, vertexShader: 'varying vec2 u; void main(){ u = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: 'uniform float t; varying vec2 u; void main(){ float a = sin(u.x * 31.0 + sin(u.y * 5.0 - t * 2.0)) * 0.5 + 0.5, b = sin(u.x * 53.0 + u.y * 9.0 - t * 7.0) * 0.5 + 0.5; float e = smoothstep(0.0, 0.18, u.x) * smoothstep(1.0, 0.82, u.x); gl_FragColor = vec4(mix(vec3(0.62, 0.68, 0.72), vec3(0.9, 0.93, 0.95), a * 0.6 + b * 0.4), e * (0.45 + 0.4 * a) * smoothstep(1.0, 0.45, u.y)); }' })); m.renderOrder = -3; m.name = 'falls'; root.add(m);
  }

  // ---- 雲海：一片大圓面，兩層雜訊慢慢流；近處看得到起伏，遠處併進地平線的顏色 ----
  {
    const N = 128, D = new Uint8Array(N * N * 4), n = noise3(31), tile = (x, y, f) => { const u = x / N * f, v = y / N * f, a = sm(0, 1, x / N), b = sm(0, 1, y / N); return (n(u, v, f) * (1 - a) + n(u - f, v, f) * a) * (1 - b) + (n(u, v - f, f) * (1 - a) + n(u - f, v - f, f) * a) * b; };
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const v = tile(x, y, 4) * 0.5 + tile(x, y, 8) * 0.28 + tile(x, y, 16) * 0.15 + tile(x, y, 32) * 0.07, q = (y * N + x) * 4; D[q] = D[q + 1] = D[q + 2] = Math.max(0, Math.min(255, v * 255)); D[q + 3] = 255; }
    const tx = new THREE.DataTexture(D, N, N, THREE.RGBAFormat); tx.wrapS = tx.wrapT = THREE.RepeatWrapping; tx.magFilter = THREE.LinearFilter; tx.minFilter = THREE.LinearMipmapLinearFilter; tx.generateMipmaps = true; tx.needsUpdate = true;
    const g = new THREE.CircleGeometry(128, 48); g.rotateX(-Math.PI / 2);
    const mat = (k, a) => new THREE.ShaderMaterial({ uniforms: { t: time, m: { value: tx }, h: { value: fogCol }, k: { value: k }, a: { value: a } }, transparent: true, depthWrite: false, side: THREE.DoubleSide, vertexShader: 'varying vec3 p; void main(){ p = (modelMatrix * vec4(position, 1.0)).xyz; gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0); }',
      fragmentShader: `uniform sampler2D m; uniform vec3 h; uniform float t, k, a; varying vec3 p; void main(){ vec2 q = p.xz * 0.022 * k; float n = texture2D(m, q + vec2(t * 0.004, t * 0.0022)).r * 0.6 + texture2D(m, q * 2.3 - vec2(t * 0.006, 0.0)).r * 0.4; float d = length(p.xz);
        vec3 c = mix(vec3(0.19, 0.21, 0.25), vec3(0.76, 0.75, 0.73), smoothstep(0.36, 0.62, n)); float f = smoothstep(24.0, 112.0, d); gl_FragColor = vec4(mix(c, h, f), max(f, mix(a, 1.0, smoothstep(0.3, 0.55, n)))); if (a < 0.5) gl_FragColor.a = (1.0 - f) * smoothstep(0.46, 0.64, n) * 0.72;
        #include <colorspace_fragment>
      }` });
    const lo = new THREE.Mesh(g, mat(1, 0.97)); lo.position.y = SEA; lo.renderOrder = 4; lo.name = 'sea'; root.add(lo);
    if (!low) { const hi = new THREE.Mesh(g, mat(1.7, 0)); hi.position.y = SEA + 0.7; hi.renderOrder = 5; root.add(hi); }
  }

  // ---- 巨人腰際的霧：幾片面向玩家的軟雲，蓋住石頭切進雲海的那條直線 ----
  {
    const p = [], u = [], sd = [], n = low ? 7 : 12; for (let i = 0; i < n; i++) { const x = (i / (n - 1) - 0.5) * 17 + (R() - 0.5) * 1.5, z = 4.4 - dist - R() * 1.6 - (i % 2) * 1.2, w = 3 + R() * 1.6, h = 0.95 + R() * 0.55; for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) { p.push(x + a * w, SEA + 0.1 + b * h, z); u.push(a, b); sd.push(i * 1.7); } }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(u, 2)); g.setAttribute('sd', new THREE.Float32BufferAttribute(sd, 1));
    const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms: { t: time }, transparent: true, depthWrite: false, vertexShader: 'attribute float sd; uniform float t; varying vec2 u; varying float s; void main(){ u = uv; s = sd; gl_Position = projectionMatrix * modelViewMatrix * vec4(position + vec3(sin(t * 0.12 + sd) * 0.9, sin(t * 0.2 + sd * 2.0) * 0.12, 0.0), 1.0); }',
      fragmentShader: `uniform float t; varying vec2 u; varying float s; void main(){ float r = length(u * vec2(1.0, 1.0 + 0.25 * sin(u.x * 5.0 + s))); float e = 0.16 * sin(u.x * 6.0 + s * 3.0 + t * 0.15) + 0.1 * sin(u.x * 13.0 - s + u.y * 6.0); float a = smoothstep(1.0, 0.25, r + max(0.0, u.y) * e * 2.0) * 0.8; gl_FragColor = vec4(mix(vec3(0.5, 0.52, 0.55), vec3(0.8, 0.79, 0.77), smoothstep(-0.6, 0.7, u.y)), a);
        #include <colorspace_fragment>
      }` })); m.renderOrder = 6; m.name = 'mist'; m.frustumCulled = false; near.add(m);
  }

  // ---- 漂浮的碎石、斷柱：慢慢浮沉、自轉（不擋正前方）----
  const NR = low ? 34 : 70, NC = low ? 7 : 12, colG = (() => { const g = cylT.toNonIndexed(), n = g.attributes.position.count; g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(n * 3).fill(0.5), 3)); return g; })();
  const rockG = (() => { const g = rock1.toNonIndexed(), P = g.attributes.position, C = new Float32Array(P.count * 3), n = noise3(5); for (let i = 0; i < P.count; i++) { const k = 0.72 + 0.55 * n(P.getX(i) * 1.7 + 9, P.getY(i) * 1.7 + 9, P.getZ(i) * 1.7 + 9); P.setXYZ(i, P.getX(i) * k, P.getY(i) * k * 0.85, P.getZ(i) * k); } for (let i = 0; i < P.count; i += 3) { const v = 0.4 + R() * 0.1; for (let q = 0; q < 3; q++) C.set([v, v * 0.98, v * 0.94], (i + q) * 3); } g.setAttribute('color', new THREE.BufferAttribute(C, 3)); return g; })();
  const float = (geo, n, size) => { const im = new THREE.InstancedMesh(geo, stone, n), it = []; for (let i = 0; i < n; i++) { let a = R() * 6.283, d = 15 + Math.pow(R(), 1.4) * 48, x = Math.sin(a) * d, z = -Math.cos(a) * d; if (z < 0 && Math.abs(x) < 12.5 + (-z - 20) * 0.25) x = (x < 0 ? -1 : 1) * (13 + R() * 9); it.push({ x, y: PY + 0.5 + R() * 13, z, s: size(d), r: [R() * 6, R() * 6, R() * 6], w: (R() - 0.5) * 0.16, f: 0.25 + R() * 0.3, p: R() * 6 }); } { const c = new THREE.Color(); for (let i = 0; i < n; i++) { const v = 0.62 + R() * 0.7; im.setColorAt(i, c.setRGB(v * (0.94 + R() * 0.12), v, v * (0.9 + R() * 0.16))); } } im.frustumCulled = false; im.renderOrder = -5; root.add(im); return { im, it }; };
  const flo = [float(rockG, NR, () => { const s = 0.16 + Math.pow(R(), 3) * 1.05; return [s, s, s]; }), float(colG, NC, () => { const w = 0.45 + R() * 0.45; return [w, w * (2.2 + R() * 1.4), w]; })];
  const fp = new V3(), fs = new V3();
  function floatTick(t) { for (const { im, it } of flo) { for (let i = 0; i < it.length; i++) { const o = it[i]; M.compose(fp.set(o.x, o.y + Math.sin(t * o.f + o.p) * 0.35, o.z), Qt.setFromEuler(E.set(o.r[0] + t * o.w, o.r[1] + t * o.w * 0.7, o.r[2])), fs.set(o.s[0], o.s[1], o.s[2])); im.setMatrixAt(i, M); } im.instanceMatrix.needsUpdate = true; } }
  floatTick(0);

  // ---- 火盆的火：每盆兩片交叉的火舌（俐落的尖舌，不疊光暈）----
  {
    const p = [], u = [], s = []; bowls.forEach(([x, y, z], i) => { for (let c = 0; c < 3; c++) { const a = c * Math.PI / 3, X = Math.cos(a) * 0.42, Z = Math.sin(a) * 0.42; for (const [e, b] of [[-1, 0], [1, 0], [1, 1], [-1, 0], [1, 1], [-1, 1]]) { p.push(x + X * e, y + b * 1.15, z + Z * e); u.push(e, b); s.push(i * 2.3 + c); } } });
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(u, 2)); g.setAttribute('sd', new THREE.Float32BufferAttribute(s, 1));
    const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms: { t: time }, transparent: true, depthWrite: false, side: THREE.DoubleSide, vertexShader: 'attribute float sd; varying vec2 u; varying float s; void main(){ u = uv; s = sd; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: 'uniform float t; varying vec2 u; varying float s; void main(){ float y = u.y, x = u.x + 0.22 * y * sin(y * 5.0 - t * 7.0 + s); float w = (0.62 - 0.1 * sin(t * 9.0 + s * 2.0)) * pow(1.0 - y, 0.75) * (0.55 + 1.6 * y * (1.0 - y)) + 0.13 * sin(y * 13.0 - t * 12.0 + s * 3.0) * (1.0 - y); float d = w - abs(x); float a = smoothstep(0.0, 0.07, d); if (a < 0.02) discard; vec3 c = mix(vec3(0.93, 0.33, 0.06), vec3(1.0, 0.68, 0.2), smoothstep(0.05, 0.25, d)); c = mix(c, vec3(1.0, 0.95, 0.75), smoothstep(0.26, 0.48, d)); gl_FragColor = vec4(c, a * 0.95); }' })); m.renderOrder = 1; m.name = 'braziers'; near.add(m);
  }
  let fN = 0;
  // 2026-12-22 使用者：「不要限制玩家走，只要在平台上都可以」→ 整個平台都能走，只擋欄杆、前緣和柱子（v：{ px, pz }，直接改）
  const BLOCK = []; for (const s of [-1, 1]) { BLOCK.push([s * 7.3, ZF + 1.0, 0.5], [s * 6.4, ZF + 0.3, 0.35]); for (const z of [-3.1, -0.9]) for (const x of [7.4, 8.8]) BLOCK.push([s * x, z, 0.5]); for (let i = 0; i <= 4; i++) BLOCK.push([s * 8.1, 0.4 + i * 1.75, 0.38]); }
  const WALK = { x: X0 - 0.75, f: ZF + 1.8 /* 巨人的胸口和手肘佔到 z≈-5 */, b: ZB - 0.85, r: 0.35 };
  function walk(v) {
    const dz = near.position.z; let x = v.px, z = v.pz - dz;
    for (const [bx, bz, br] of BLOCK) { const ax = x - bx, az = z - bz, d = Math.hypot(ax, az), m = br + WALK.r; if (d < m) { if (d < 1e-4) { x = bx - Math.sign(bx) * m; continue; } x = bx + ax / d * m; z = bz + az / d * m; } }
    v.px = Math.max(-WALK.x, Math.min(WALK.x, x)); v.pz = Math.max(WALK.f, Math.min(WALK.b, z)) + dz;
  }

  return { root, background, fog, walk, halfX: X0, shift(z) { near.position.z = z; }, front: () => ZF + near.position.z, back: () => ZB + near.position.z, tick(t) { time.value = t; if (!low || (fN = (fN + 1) % 2) === 0) floatTick(t); } };
}
