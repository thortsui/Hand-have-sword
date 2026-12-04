// 寫實黑暗奇幻風的怪物模型（取代 makeMon 裡的卡通造型）three.js r170
// 風格基準：assets/concept/shadow-knight-ABC.jpg 的 B 款（寫實、暗色金屬／岩石、少量冷色發光，不糊成一團光）
// 模型全部原創、程式建出來；顏色刻意避開森林場景的木頭棕、草綠、泥土色。
//
// 匯出：
//   TYPES = ['slime','boss','bat','golem','eboss']
//   createMonster(type, opts) → { obj, update(dt, state), setFlash(k), dispose(), body, tint, bodyMeshes, info }
//     opts = { mobile, seed, sc: [身體色, 核心色, 芽色]（史萊姆）, inn: 0~4（元素魔像屬性）, col: 屬性色（元素魔像） }
//     obj：THREE.Group，原點＝身體中心，大小約 1 個單位半徑（跟 makeMon 一樣），+z 朝前。主程式照舊縮放、放位置。
//     state = { moving, hop: 0~1（史萊姆跳的高度）, flap: 相位（蝙蝠拍翅，弧度）, hurt: 0~1（被打的後仰） }
//     dt 傳 0 ＝ 動作停住（凍結、時間停止）。
//     tint：THREE.Color，加在所有身體材質的自發光上（閃白、凍結泛藍、電到閃爍）。body = { emissive: tint }，
//       所以主程式原本的 m.body.emissive.setRGB(...) 不用改就能用。setFlash(k) ＝ tint.setScalar(k)。
//     bodyMeshes：會被「焦裂餘燼」燃燒樣式套殼的主要身體網格。
//     dispose()：只釋放這隻自己的材質／幾何（蝙蝠翅膀），共用快取的貼圖、幾何不會被釋放。
//   preload(mobile)：先把共用貼圖、幾何建好（避免第一隻怪出現時卡一下）
// 預算：每隻 < 5000 三角形（手機 < 3000）、貼圖 ≤ 512²（手機 256²），同種共用快取。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

export const TYPES = ['slime', 'boss', 'bat', 'golem', 'eboss'];
const EB_COL = [0xff5a1a, 0x7fd4ff, 0xa07cff, 0x6fffe0, 0xc8823a];
const SLIME_SC = [[0x1c1b22, 0xff8a1e, 0xf0f0f0], [0xf2f2f4, 0x2a2a33, 0x1c1b22], [0xff8a1e, 0x1c1b22, 0xf2f2f4]];
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const V3 = THREE.Vector3;

// ---------------- 快取 ----------------
const CACHE = {};
const cache = (k, f) => CACHE[k] || (CACHE[k] = f());

// ---------------- 亂數、雜訊 ----------------
function rng(seed) { let s = (seed >>> 0) || 1; return () => (s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296; }
function hash(i, j, k, s) { let h = Math.imul(i, 374761393) ^ Math.imul(j, 668265263) ^ Math.imul(k, 1274126177) ^ Math.imul(s, 1442695041); h = Math.imul(h ^ (h >>> 13), 1274126177); h ^= h >>> 16; return (h >>> 0) / 4294967296; }
const fade = t => t * t * (3 - 2 * t), lerp = (a, b, t) => a + (b - a) * t;
function vn3(x, y, z, s) {
  const xi = Math.floor(x), yi = Math.floor(y), zi = Math.floor(z), xf = fade(x - xi), yf = fade(y - yi), zf = fade(z - zi);
  return lerp(lerp(lerp(hash(xi, yi, zi, s), hash(xi + 1, yi, zi, s), xf), lerp(hash(xi, yi + 1, zi, s), hash(xi + 1, yi + 1, zi, s), xf), yf),
    lerp(lerp(hash(xi, yi, zi + 1, s), hash(xi + 1, yi, zi + 1, s), xf), lerp(hash(xi, yi + 1, zi + 1, s), hash(xi + 1, yi + 1, zi + 1, s), xf), yf), zf);
}
function fbm3(x, y, z, s, o = 4) { let a = 0.5, f = 1, t = 0, n = 0; for (let i = 0; i < o; i++) { t += a * vn3(x * f, y * f, z * f, s + i * 17); n += a; a *= 0.5; f *= 2.03; } return t / n; }
// 2D 可接縫（週期）雜訊：u、v 在 0～1，基本格數 px × py
function vn2(x, y, px, py, s) {
  const xi = Math.floor(x), yi = Math.floor(y), xf = fade(x - xi), yf = fade(y - yi);
  const x0 = ((xi % px) + px) % px, x1 = (x0 + 1) % px, y0 = ((yi % py) + py) % py, y1 = (y0 + 1) % py;
  return lerp(lerp(hash(x0, y0, 0, s), hash(x1, y0, 0, s), xf), lerp(hash(x0, y1, 0, s), hash(x1, y1, 0, s), xf), yf);
}
function fbm2(u, v, px, py, s, o = 5) { let a = 0.5, t = 0, n = 0; for (let i = 0; i < o; i++) { const m = 1 << i; t += a * vn2(u * px * m, v * py * m, px * m, py * m, s + i * 31); n += a; a *= 0.5; } return t / n; }

// ---------------- 貼圖工具 ----------------
function canvas(S) { const c = document.createElement('canvas'); c.width = c.height = S; return c; }
function toTex(c, srgb, rx = 1, ry = 1) {
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx, ry); t.anisotropy = 4;
  if (srgb) t.colorSpace = THREE.SRGBColorSpace; return t;
}
// 高度圖 H（Float32，S×S，會接縫）→ 法線貼圖
function normalTex(H, S, str, rx, ry) {
  const c = canvas(S), x = c.getContext('2d'), img = x.createImageData(S, S), d = img.data;
  for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) {
    const l = H[j * S + (i + S - 1) % S], r = H[j * S + (i + 1) % S], u = H[((j + S - 1) % S) * S + i], b = H[((j + 1) % S) * S + i];
    let nx = (l - r) * str, ny = (b - u) * str, nz = 1; const L = Math.hypot(nx, ny, nz); nx /= L; ny /= L; nz /= L;
    const o = (j * S + i) * 4; d[o] = (nx * 0.5 + 0.5) * 255; d[o + 1] = (ny * 0.5 + 0.5) * 255; d[o + 2] = (nz * 0.5 + 0.5) * 255; d[o + 3] = 255;
  }
  x.putImageData(img, 0, 0); return toTex(c, false, rx, ry);
}
function rgbTex(S, f, srgb, rx, ry) {   // f(i, j, out[3]) 填 0～1 的顏色
  const c = canvas(S), x = c.getContext('2d'), img = x.createImageData(S, S), d = img.data, o3 = [0, 0, 0];
  for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) { f(i, j, o3); const o = (j * S + i) * 4; d[o] = clamp(o3[0], 0, 1) * 255; d[o + 1] = clamp(o3[1], 0, 1) * 255; d[o + 2] = clamp(o3[2], 0, 1) * 255; d[o + 3] = 255; }
  x.putImageData(img, 0, 0); return toTex(c, srgb, rx, ry);
}
const S_OF = mobile => (mobile ? 256 : 512);

// 黃昏的環境反射（金屬、果凍光澤要靠它；不靠場景燈光，暗／亮背景都有高光）
function envTex() {
  return cache('env', () => {
    const c = document.createElement('canvas'); c.width = 256; c.height = 128; const x = c.getContext('2d');
    const g = x.createLinearGradient(0, 0, 0, 128);
    g.addColorStop(0, '#0e1a26'); g.addColorStop(0.3, '#2e4f62'); g.addColorStop(0.46, '#c98a5a'); g.addColorStop(0.5, '#6b5042'); g.addColorStop(0.56, '#1f2a22'); g.addColorStop(1, '#0a0d0a');
    x.fillStyle = g; x.fillRect(0, 0, 256, 128);
    const blob = (u, v, r, col) => { const rg = x.createRadialGradient(u * 256, v * 128, 0, u * 256, v * 128, r); rg.addColorStop(0, col); rg.addColorStop(1, 'rgba(0,0,0,0)'); x.fillStyle = rg; x.fillRect(0, 0, 256, 128); };
    blob(0.75, 0.24, 30, 'rgba(255,244,222,1)'); blob(0.75, 0.1, 22, 'rgba(255,250,240,1)');   // 主高光：在看的人頭頂後方 → 朝前、朝上的面有亮點
    blob(0.62, 0.4, 30, 'rgba(255,170,110,0.8)'); blob(0.25, 0.44, 40, 'rgba(255,150,90,0.7)');   // 夕陽
    blob(0.92, 0.3, 18, 'rgba(170,200,255,0.6)');
    const t = new THREE.CanvasTexture(c); t.mapping = THREE.EquirectangularReflectionMapping; t.colorSpace = THREE.SRGBColorSpace; return t;
  });
}

// ---------------- 幾何工具 ----------------
// 同位置的頂點法線平均（球的接縫、極點不會有明暗斷線）
function weld(g) {
  g.computeVertexNormals(); const p = g.attributes.position, n = g.attributes.normal, M = new Map(), key = i => `${Math.round(p.getX(i) * 1e4)},${Math.round(p.getY(i) * 1e4)},${Math.round(p.getZ(i) * 1e4)}`;
  for (let i = 0; i < p.count; i++) { const k = key(i), a = M.get(k) || [0, 0, 0]; a[0] += n.getX(i); a[1] += n.getY(i); a[2] += n.getZ(i); M.set(k, a); }
  for (let i = 0; i < p.count; i++) { const a = M.get(key(i)), L = Math.hypot(a[0], a[1], a[2]) || 1; n.setXYZ(i, a[0] / L, a[1] / L, a[2] / L); }
  n.needsUpdate = true; return g;
}
function merge(list) {
  let nv = 0, ni = 0; for (const g of list) { nv += g.attributes.position.count; ni += g.index ? g.index.count : g.attributes.position.count; }
  const P = new Float32Array(nv * 3), N = new Float32Array(nv * 3), U = new Float32Array(nv * 2), I = nv < 65536 ? new Uint16Array(ni) : new Uint32Array(ni); let ov = 0, oi = 0;
  for (const g of list) { const p = g.attributes.position, n = g.attributes.normal, u = g.attributes.uv; P.set(p.array, ov * 3); if (n) N.set(n.array, ov * 3); if (u) U.set(u.array, ov * 2);
    if (g.index) for (let k = 0; k < g.index.count; k++) I[oi++] = g.index.getX(k) + ov; else for (let k = 0; k < p.count; k++) I[oi++] = k + ov; ov += p.count; }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(N, 3)); g.setAttribute('uv', new THREE.BufferAttribute(U, 2)); g.setIndex(new THREE.BufferAttribute(I, 1)); return g;
}
const tf = (g, x, y, z, rx = 0, ry = 0, rz = 0, sx = 1, sy = sx, sz = sx) => g.applyMatrix4(new THREE.Matrix4().compose(new V3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz)), new V3(sx, sy, sz)));
// 圓柱連兩點（骨頭、手指）
function rod(a, b, r0, r1, seg) {
  const d = new V3().subVectors(b, a), L = d.length(), g = new THREE.CylinderGeometry(r1, r0, L, seg, 1);
  g.translate(0, L / 2, 0); g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new V3(0, 1, 0), d.normalize())); g.translate(a.x, a.y, a.z); return g;
}
// 岩塊：球 → 幾刀平面切出劈開的平面 → 雜訊凹凸。front：正面切一刀平的（胸口刻符文）
function rockGeo(ws, hs, seed, cuts = 6, rough = 0.22, front = false) {
  const g = new THREE.SphereGeometry(1, ws, hs), p = g.attributes.position, R = rng(seed), pl = [], v = new V3();
  for (let k = 0; k < cuts; k++) { const n = front && k === 0 ? new V3(0, 0.08, 1).normalize() : new V3(R() * 2 - 1, R() * 2 - 1, R() * 2 - 1).normalize(); pl.push([n, front && k === 0 ? 0.74 : 0.56 + R() * 0.22]); }
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i).normalize();
    for (const [n, d] of pl) { const e = v.dot(n) - d; if (e > 0) v.addScaledVector(n, -e * 0.96); }
    const s = 1 + rough * (fbm3(v.x * 1.6 + 5, v.y * 1.6, v.z * 1.6, seed, 3) - 0.5) + rough * 0.3 * (fbm3(v.x * 5, v.y * 5, v.z * 5, seed + 9, 2) - 0.5);
    v.multiplyScalar(s); p.setXYZ(i, v.x, v.y, v.z);
  }
  return weld(g);
}
// 水晶：六角柱＋上下尖端（一面一面的平面）
function crystalGeo(r, h, tipT, tipB) {
  const pts = [new THREE.Vector2(0, -h / 2 - tipB), new THREE.Vector2(r * 0.86, -h / 2), new THREE.Vector2(r, h * 0.15), new THREE.Vector2(r * 0.82, h / 2), new THREE.Vector2(0, h / 2 + tipT)];
  return new THREE.LatheGeometry(pts, 6);
}
const triCount = o => { let t = 0; o.traverse(m => { if (m.isMesh && m.visible) { const g = m.geometry; t += (g.index ? g.index.count : g.attributes.position.count) / 3; } }); return Math.round(t); };

// ---------------- 材質：每隻自己的材質（各自閃白），貼圖／幾何共用 ----------------
// 把 tint 加進自發光；extra(fragSrc) 可再改 shader
function patch(m, tint, extra, key = '') {
  m.onBeforeCompile = sh => {
    sh.uniforms.uTint = { value: tint };
    let f = 'uniform vec3 uTint;\n' + sh.fragmentShader;
    f = f.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n\ttotalEmissiveRadiance += uTint;');
    if (extra) f = extra(f);
    sh.fragmentShader = f;
  };
  m.customProgramCacheKey = () => 'm1' + key;
  return m;
}
// 果凍：邊緣（斜看）比較不透明、稍微暗一點 → 有厚度的濃稠感
const JELLY = f => f.replace('#include <opaque_fragment>', `{ vec3 vd = isOrthographic ? vec3(0.0, 0.0, 1.0) : normalize(vViewPosition);
    float fr = pow(1.0 - clamp(abs(dot(normal, vd)), 0.0, 1.0), 2.2);
    diffuseColor.a = mix(diffuseColor.a, 1.0, fr * 0.8); outgoingLight *= 1.0 - fr * 0.2; }
  #include <opaque_fragment>`);

const INNER = f => f.replace('#include <opaque_fragment>', `{ vec3 vd = isOrthographic ? vec3(0.0, 0.0, 1.0) : normalize(vViewPosition);
    float fr = 1.0 - clamp(abs(dot(normal, vd)), 0.0, 1.0); diffuseColor.a *= 1.0 - smoothstep(0.2, 0.85, fr); }
  #include <opaque_fragment>`);

// ---------------- 共用貼圖 ----------------
// 果凍表面的細小起伏
function slimeTex(mobile) {
  return cache('slime' + mobile, () => {
    const S = S_OF(mobile) / 2, H = new Float32Array(S * S);
    for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) { const u = i / S, v = j / S; H[j * S + i] = fbm2(u, v, 6, 3, 11, 4) + 0.3 * fbm2(u, v, 24, 12, 13, 2); }
    return { normal: normalTex(H, S, 2.2, 2, 1) };
  });
}
// 岩石（石像、元素魔像的護甲）：顏色＋法線＋發光裂縫
function rockTex(mobile) {
  return cache('rock' + mobile, () => {
    const S = S_OF(mobile), R = rng(77), k = S / 512;
    // 裂縫：亂走的折線、會分岔；畫在可接縫的位置（九宮格各畫一次）
    const ce = canvas(S), cx = ce.getContext('2d'), cm = canvas(S), mx = cm.getContext('2d');
    cx.fillStyle = '#000'; cx.fillRect(0, 0, S, S); mx.fillStyle = '#000'; mx.fillRect(0, 0, S, S);
    const paths = [];
    const walk = (x, y, a, n, w) => { const pts = [[x, y]]; for (let s = 0; s < n; s++) { a += (R() - 0.5) * 0.55; x += Math.cos(a) * 6 * k; y += Math.sin(a) * 6 * k; pts.push([x, y]); if (R() < 0.06 && w > 0.6) walk(x, y, a + (R() < 0.5 ? 1 : -1) * (0.6 + R() * 0.6), n * 0.45 | 0, w * 0.6); } paths.push([pts, w]); };
    for (let c = 0; c < 6; c++) walk(R() * S, R() * S, R() * 6.28, 30 + R() * 40 | 0, 1);
    const draw = (ctx, col, lw, blur) => { ctx.strokeStyle = col; ctx.lineJoin = ctx.lineCap = 'round'; ctx.shadowColor = col; ctx.shadowBlur = blur;
      for (const [pts, w] of paths) for (const ox of [-S, 0, S]) for (const oy of [-S, 0, S]) { ctx.lineWidth = lw * w; ctx.beginPath(); pts.forEach(([x, y], i) => (i ? ctx.lineTo(x + ox, y + oy) : ctx.moveTo(x + ox, y + oy))); ctx.stroke(); } ctx.shadowBlur = 0; };
    draw(cx, 'rgba(255,255,255,0.28)', 7 * k, 0); draw(cx, '#fff', 1.8 * k, 3 * k);   // 發光：淡淡的寬邊＋亮芯（很細，不糊）
    draw(mx, '#fff', 4.5 * k, 0);
    const md = mx.getImageData(0, 0, S, S).data, H = new Float32Array(S * S), C = new Float32Array(S * S);
    for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) {
      const u = i / S, v = j / S, crack = md[(j * S + i) * 4] / 255;
      const big = fbm2(u, v, 8, 4, 3, 5), fine = fbm2(u, v, 48, 24, 7, 2), pit = fbm2(u, v, 24, 12, 21, 2);
      H[j * S + i] = big * 0.75 + fine * 0.25 - crack * 0.45 - Math.max(0, pit - 0.68) * 1.2;
      C[j * S + i] = 0.6 + (big - 0.5) * 0.8 + (fine - 0.5) * 0.3 - crack * 0.45 - Math.max(0, pit - 0.66) * 1.5;
    }
    const map = rgbTex(S, (i, j, o) => { const c = C[j * S + i]; o[0] = c * 0.9; o[1] = c * 0.97; o[2] = c * 1.1; }, true, 2, 1);
    const normal = normalTex(H, S, 5 * k + 1.5, 2, 1);
    const emis = toTex(ce, true, 2, 1);
    const rough = rgbTex(S / 2, (i, j, o) => { o[0] = o[1] = o[2] = 0.78 + 0.2 * C[(j * 2) * S + i * 2]; }, false, 2, 1);
    return { map, normal, emis, rough };
  });
}
// 刻在胸口／地上的符文（白色線條，材質再上色）
function sigilTex(ring) {
  return cache('sigil' + ring, () => {
    const S = 256, c = canvas(S), x = c.getContext('2d'), R = rng(ring ? 41 : 19), h = S / 2;
    x.clearRect(0, 0, S, S); x.strokeStyle = '#fff'; x.lineCap = 'round'; x.shadowColor = '#fff'; x.shadowBlur = 3;
    const circ = (r, w) => { x.lineWidth = w; x.beginPath(); x.arc(h, h, r, 0, 6.2832); x.stroke(); };
    if (ring) {
      circ(122, 3); circ(108, 1.5); circ(70, 2);
      for (let k = 0; k < 16; k++) { const a = k / 16 * 6.2832; x.save(); x.translate(h + Math.cos(a) * 89, h + Math.sin(a) * 89); x.rotate(a + 1.57); x.lineWidth = 2; x.beginPath();
        const t = R() * 4 | 0; x.moveTo(-7, -8); x.lineTo(t & 1 ? 7 : 0, 8); x.moveTo(t & 2 ? -7 : 7, 0); x.lineTo(0, -8); if (t === 3) { x.moveTo(-7, 8); x.lineTo(7, 8); } x.stroke(); x.restore(); }
      for (let k = 0; k < 3; k++) { const a = k / 3 * 6.2832 - 1.57, b = a + 2.094; x.lineWidth = 1.5; x.beginPath(); x.moveTo(h + Math.cos(a) * 70, h + Math.sin(a) * 70); x.lineTo(h + Math.cos(b) * 70, h + Math.sin(b) * 70); x.stroke(); }
    } else {   // 胸口：一個菱形套圈、中間一道直線、兩側鉤
      x.lineWidth = 5; x.beginPath(); x.moveTo(h, 22); x.lineTo(h + 70, h); x.lineTo(h, S - 22); x.lineTo(h - 70, h); x.closePath(); x.stroke();
      x.lineWidth = 4; x.beginPath(); x.moveTo(h, 50); x.lineTo(h, S - 50); x.moveTo(h - 34, h - 18); x.lineTo(h, h + 8); x.lineTo(h + 34, h - 18); x.stroke();
      circ(26, 3);
    }
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
  });
}
// 蝙蝠毛：直向的細毛紋（u 方向高頻、v 方向低頻）
function furTex(mobile) {
  return cache('fur' + mobile, () => {
    const S = S_OF(mobile) / 2, H = new Float32Array(S * S);
    for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) { const u = i / S, v = j / S; H[j * S + i] = fbm2(u, v, 40, 5, 5, 3) * 0.45 + fbm2(u, v, 12, 6, 6, 4) * 0.55; }
    const map = rgbTex(S, (i, j, o) => { const h = H[j * S + i], t = sstep(0.35, 0.75, h); o[0] = lerp(0.15, 0.4, t); o[1] = lerp(0.11, 0.3, t); o[2] = lerp(0.19, 0.46, t); }, true, 3, 1);
    return { map, normal: normalTex(H, S, 4, 3, 1) };
  });
}
// 翅膀皮膜：照翅膀的平面座標畫血管（從骨頭往皮膜裡分岔）、斑駁的厚薄
// 平面座標（相對肩膀）→ uv：u = (x + 0.3) / 2.5、v = (y + 1.0) / 1.5
const WL = { S: [0, 0], E: [0.6, 0.28], W: [1.1, 0.18], F2: [2.0, 0.34], F3: [1.95, -0.34], F4: [1.55, -0.8], F5: [0.95, -0.88], A: [-0.08, -0.62], T: [1.17, 0.34] };
const wuv = (x, y) => [(x + 0.3) / 2.5, (y + 1.0) / 1.5];
function membraneTex(mobile) {
  return cache('memb' + mobile, () => {
    const S = S_OF(mobile), c = canvas(S), x = c.getContext('2d'), R = rng(5), k = S / 512, H = new Float32Array(S * S);
    const px = (X, Y) => { const [u, v] = wuv(X, Y); return [u * S, (1 - v) * S]; };
    // 底色：斑駁的深紫黑
    const img = x.createImageData(S, S), d = img.data;
    for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) { const u = i / S, v = j / S, n = fbm2(u, v, 6, 6, 8, 5), w = fbm2(u, v, 30, 30, 9, 2); H[j * S + i] = n * 0.6 + w * 0.4;
      const o = (j * S + i) * 4, t = n * 0.8 + w * 0.2; d[o] = (0.13 + 0.12 * t) * 255; d[o + 1] = (0.07 + 0.06 * t) * 255; d[o + 2] = (0.15 + 0.1 * t) * 255; d[o + 3] = 255; }
    x.putImageData(img, 0, 0);
    // 血管
    const bones = [[WL.S, WL.E], [WL.E, WL.W], [WL.W, WL.F2], [WL.W, WL.F3], [WL.W, WL.F4], [WL.W, WL.F5]];
    x.lineCap = 'round';
    const vein = (X, Y, a, n, w) => { x.beginPath(); let [cx0, cy0] = px(X, Y); x.moveTo(cx0, cy0); for (let s = 0; s < n; s++) { a += (R() - 0.5) * 0.7; cx0 += Math.cos(a) * 7 * k; cy0 += Math.sin(a) * 7 * k; x.lineTo(cx0, cy0); if (R() < 0.1 && w > 0.5) { x.lineWidth = w * 2 * k; x.stroke(); vein(...unpx(cx0, cy0), a + (R() - 0.5) * 2, n * 0.5 | 0, w * 0.6); x.beginPath(); x.moveTo(cx0, cy0); } } x.lineWidth = w * 2 * k; x.stroke(); };
    const unpx = (cx0, cy0) => [cx0 / S * 2.5 - 0.3, (1 - cy0 / S) * 1.5 - 1.0];
    x.strokeStyle = 'rgba(120,52,88,0.75)';
    for (let n = 0; n < 34; n++) { const [a, b] = bones[n % bones.length], t = 0.15 + R() * 0.8, X = lerp(a[0], b[0], t), Y = lerp(a[1], b[1], t), dir = Math.atan2(-(b[0] - a[0]), -(b[1] - a[1])) + (R() < 0.5 ? 0 : Math.PI);
      vein(X, Y, dir + (R() - 0.5) * 0.8, 10 + R() * 14 | 0, 1.4); }
    // 骨頭沿線比較深、比較厚
    x.strokeStyle = 'rgba(10,5,12,0.8)'; x.lineWidth = 9 * k; for (const [a, b] of bones) { x.beginPath(); x.moveTo(...px(...a)); x.lineTo(...px(...b)); x.stroke(); }
    const vd = x.getImageData(0, 0, S, S).data; for (let i = 0; i < S * S; i++) H[i] += (vd[i * 4] / 255) * 0.6;
    return { map: toTex(c, true), normal: normalTex(H, S, 3 * k + 1, 1, 1) };
  });
}
// 眼球：球的極點（轉到 +z）＝瞳孔中心；貼圖一列＝離瞳孔的角度（0＝中心、1＝後腦），一行＝繞瞳孔的角度
//   slit：豎直的蛇瞳（史萊姆王）；sclera：眼白顏色
function eyeTex(iris, slit, sclera, mobile) {
  return cache(`eye${iris}${slit}${sclera}${mobile}`, () => {
    const S = mobile ? 64 : 128, ic = new THREE.Color(iris), sc = new THREE.Color(sclera), IR = 0.2;
    return rgbTex(S, (i, j, o) => {
      const phi = i / S * Math.PI * 2, th = j / S, sn = Math.abs(Math.sin(phi));
      const pr = slit ? 0.014 + 0.1 * Math.pow(sn, 14) : 0.085;
      if (th < pr) { o[0] = o[1] = o[2] = 0.01; return; }
      if (th < IR) {   // 虹膜：放射狀的紋、靠瞳孔亮一圈、外緣一圈深色
        const st = 0.5 + 0.5 * Math.sin(phi * 41 + 3 * Math.sin(phi * 13)) * Math.sin(phi * 7 + th * 30), u = (th - pr) / (IR - pr);
        const k = (0.55 + 0.6 * st) * (u < 0.25 ? 1.25 : 1) * (u > 0.8 ? 0.35 : 1);
        o[0] = ic.r * k; o[1] = ic.g * k; o[2] = ic.b * k; return; }
      const v = fbm2(i / S, th, 16, 4, 61, 3), vein = Math.max(0, 0.08 - Math.abs(v - 0.5)) * 8 * sstep(0.28, 0.5, th), sh = 1 - 0.35 * sstep(0.25, 0.6, th);   // 眼白：一點血絲、往後變暗
      o[0] = sc.r * sh * (1 - 0.1 * vein) + 0.35 * vein; o[1] = sc.g * sh * (1 - 0.6 * vein); o[2] = sc.b * sh * (1 - 0.6 * vein);
    }, true, 1, 1);
  });
}
// 金屬（王冠）：細刮痕
function metalTex(mobile) {
  return cache('metal' + mobile, () => {
    const S = S_OF(mobile) / 2, H = new Float32Array(S * S);
    for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) { const u = i / S, v = j / S; H[j * S + i] = fbm2(u, v, 4, 2, 31, 4) * 0.6 + fbm2(u, v, 96, 6, 33, 2) * 0.25 - Math.max(0, fbm2(u, v, 20, 10, 35, 2) - 0.7) * 1.5; }
    return { normal: normalTex(H, S, 3, 4, 1), rough: rgbTex(S, (i, j, o) => { o[0] = o[1] = o[2] = 0.25 + 0.35 * H[j * S + i]; }, false, 4, 1) };
  });
}

// ---------------- 共用幾何 ----------------
// 史萊姆的身體形狀：上面圓、下面被重量壓扁攤開；同一個函式也拿來找表面上的點（放垂滴）
function slimeShape(v, seed) {
  const n = fbm3(v.x * 1.4 + seed * 0.37, v.y * 1.4, v.z * 1.4, seed, 3) - 0.5;
  let x = v.x * (1 + n * 0.14), y = v.y * (1 + n * 0.14), z = v.z * (1 + n * 0.14);
  const sag = sstep(0.25, -1, y), sp = 1 + 0.3 * sag;
  x *= sp; z *= sp * 0.9; y *= 0.95;
  if (y < -0.6) y = -0.6 + (y + 0.6) * 0.42;
  return v.set(x, y, z);
}
const SLIME_VAR = 4;
function slimeGeos(mobile, variant) {
  return cache(`sg${mobile}${variant}`, () => {
    const seed = 101 + variant * 7, ws = mobile ? 26 : 40, hs = mobile ? 18 : 28;
    const shell = new THREE.SphereGeometry(1, ws, hs), p = shell.attributes.position, v = new V3();
    for (let i = 0; i < p.count; i++) { slimeShape(v.fromBufferAttribute(p, i), seed); p.setXYZ(i, v.x, v.y, v.z); }
    weld(shell);
    const inner = new THREE.SphereGeometry(1, mobile ? 14 : 20, mobile ? 10 : 14), q = inner.attributes.position;
    for (let i = 0; i < q.count; i++) { slimeShape(v.fromBufferAttribute(q, i), seed); v.multiplyScalar(0.72); v.y -= 0.06; q.setXYZ(i, v.x, v.y, v.z); }
    weld(inner);
    return { shell, inner, seed };
  });
}
function blobGeo(detail, seed, amp) {   // 不規則的小團（核心）
  return cache(`blob${detail}${seed}`, () => { const g = new THREE.IcosahedronGeometry(1, detail), p = g.attributes.position, v = new V3();
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i).normalize(); v.multiplyScalar(1 + amp * (fbm3(v.x * 2 + 3, v.y * 2, v.z * 2, seed, 3) - 0.5)); p.setXYZ(i, v.x, v.y, v.z); } return weld(g); });
}
function dripGeo(mobile) {   // 垂下來的黏液滴（頂端粗、中間細、末端一顆小珠）
  return cache('drip' + mobile, () => new THREE.LatheGeometry([[0, -1], [0.22, -0.95], [0.4, -0.84], [0.42, -0.72], [0.3, -0.5], [0.55, -0.25], [1, 0]].map(([r, y]) => new THREE.Vector2(r, y)), mobile ? 6 : 8));
}
function crownGeo(mobile) {   // 王冠：一圈有厚度的金屬帶，上緣 5 個高尖＋5 個矮尖；上下兩道圓邊
  return cache('crown' + mobile, () => {
    const seg = mobile ? 40 : 60, P = [], U = [], I = [], hgt = a => { const t = a / (Math.PI * 2) * 10, c = Math.floor(t), f = t - c, tri = 1 - Math.abs(2 * f - 1); return 0.34 + (c % 2 ? 0.26 : 0.66) * Math.pow(tri, 1.6); };
    for (let s = 0; s <= seg; s++) { const a = s / seg * Math.PI * 2, ca = Math.sin(a), sa = Math.cos(a), h = hgt(a);
      for (const [r, y] of [[1, 0], [1, h], [0.93, h], [0.93, 0]]) { P.push(ca * r, y, sa * r); U.push(s / seg * 4, y); } }
    for (let s = 0; s < seg; s++) for (let k = 0; k < 4; k++) { const a = s * 4 + k, b = s * 4 + (k + 1) % 4, c = a + 4, d = b + 4; I.push(a, c, b, b, c, d); }
    const band = new THREE.BufferGeometry(); band.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); band.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2)); band.setIndex(I); band.computeVertexNormals();
    const rim = new THREE.TorusGeometry(1, 0.055, 4, mobile ? 20 : 30); rim.rotateX(Math.PI / 2); const rim2 = rim.clone(); tf(rim2, 0, 0.3, 0, 0, 0, 0, 0.99, 0.6, 0.99);
    return merge([band, rim, rim2]);
  });
}
// 毛茸茸的團：球面加高頻凹凸（外形不會是光滑的球）
function furBlob(mobile, name, ws, hs, amp, sd) {
  return cache('fb' + name + mobile, () => { const g = new THREE.SphereGeometry(1, ws, hs), p = g.attributes.position, v = new V3();
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); const n = fbm3(v.x * 4 + sd, v.y * 4, v.z * 4, sd, 2); v.multiplyScalar(1 + amp * (n - 0.5) * 2 * (0.5 + 0.5 * Math.abs(v.y) ** 0.3)); p.setXYZ(i, v.x, v.y, v.z); }
    return weld(g); });
}
function rockSet(mobile, name, ws, hs, seed, cuts, rough, front) { return cache(`r${name}${mobile}`, () => rockGeo(mobile ? Math.max(8, ws * 0.6 | 0) : ws, mobile ? Math.max(6, hs * 0.6 | 0) : hs, seed, cuts, rough, front)); }

// ---------------- 建立 ----------------
export function preload(mobile) { envTex(); slimeTex(mobile); rockTex(mobile); furTex(mobile); membraneTex(mobile); metalTex(mobile); sigilTex(false); sigilTex(true); for (let v = 0; v < SLIME_VAR; v++) slimeGeos(mobile, v); }

export function createMonster(type, opts = {}) {
  const mobile = !!opts.mobile, seed = (opts.seed ?? Math.random() * 1e6) >>> 0, R = rng(seed + 1);
  const root = new THREE.Group(), tint = new THREE.Color(0, 0, 0), mats = [], own = [], bodyMeshes = [];
  root.name = 'monster1:' + type;
  const std = (o, extra, key) => { const m = patch(new THREE.MeshStandardMaterial({ envMap: envTex(), ...o }), tint, extra, key); mats.push(m); return m; };
  const basic = o => { const m = new THREE.MeshBasicMaterial({ toneMapped: false, ...o }); mats.push(m); return m; };
  const mesh = (geo, mat, par, x = 0, y = 0, z = 0, sx = 1, sy = sx, sz = sx) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.scale.set(sx, sy, sz); par.add(m); return m; };
  const group = (par, x = 0, y = 0, z = 0) => { const g = new THREE.Group(); g.position.set(x, y, z); par.add(g); return g; };
  let upd = () => {}, t = 0;
  const lean = group(root);   // 被打的後仰（繞身體中心）

  if (type === 'slime' || type === 'boss') {
    // ===== 史萊姆／史萊姆王：半透明的濃稠果凍、裡面浮著核心＋氣泡＋消化到一半的碎骨（王：斷劍）；底部被重量壓扁攤開 =====
    const boss = type === 'boss', sc = boss ? (opts.sc || [0x6e0f1c, 0xff3a1a, 0x5a5e68]) : (opts.sc || SLIME_SC[seed % 3]);
    const G = slimeGeos(mobile, seed % SLIME_VAR), TX = slimeTex(mobile);
    const bodyC = new THREE.Color(sc[0]), coreC = new THREE.Color(sc[1]), lum = c => c.r * 0.3 + c.g * 0.55 + c.b * 0.15;
    const dark = lum(bodyC) < 0.1, light = lum(bodyC) > 0.7;
    const BOT = -0.77, sq = group(lean, 0, BOT, 0), body = group(sq, 0, -BOT, 0);   // sq：壓扁伸長的支點在底部
    // 核心（不透明，先畫）：亮色的核心會自己發光
    const coreGlow = !(lum(coreC) < 0.15) && !light ? 1 : 0;
    const coreM = std({ color: coreC, roughness: 0.35, metalness: 0, emissive: coreGlow ? coreC : 0x000000, emissiveIntensity: coreGlow ? (boss ? 1.1 : 0.85) : 0, envMapIntensity: 0.6 });
    const core = mesh(blobGeo(mobile || boss ? 1 : 2, 7 + seed % 5, 0.45), coreM, body, 0.06, -0.12, -0.04, boss ? 0.3 : 0.32);
    // 懸浮物：碎骨（芽色）、王：斷劍的碎片
    const debris = group(body), dM = std({ color: sc[2], roughness: boss ? 0.32 : 0.6, metalness: boss ? 0.85 : 0, envMapIntensity: boss ? 1.2 : 0.5 });
    const nD = boss ? 3 : (mobile ? 2 : 3);
    for (let k = 0; k < nD; k++) { const a = k / nD * 6.28 + R(), r = 0.32 + R() * 0.2, g = boss ? cache('blade', () => tf(new THREE.BoxGeometry(0.06, 0.5, 0.012), 0, 0, 0)) : cache('bone' + mobile, () => new THREE.CylinderGeometry(0.018, 0.028, 0.22, mobile ? 4 : 6));
      const m = mesh(g, dM, debris, Math.cos(a) * r, -0.15 + R() * 0.45, Math.sin(a) * r * 0.7); m.rotation.set(R() * 3, R() * 3, R() * 3); }
    const bubM = std({ color: 0xffffff, roughness: 0.02, transparent: true, opacity: dark ? 0.35 : 0.22, depthWrite: false, envMapIntensity: 1.6 });
    const nB = boss ? 2 : (mobile ? 4 : 7);
    for (let k = 0; k < nB; k++) { const a = R() * 6.28, r = 0.15 + R() * 0.45; mesh(cache('bub', () => new THREE.SphereGeometry(1, 8, 6)), bubM, debris, Math.cos(a) * r, -0.35 + R() * 0.8, Math.sin(a) * r * 0.7, 0.025 + R() * 0.045); }
    // 內層（比較濃、比較暗）＋外殼（光滑、反光、邊緣比較不透明）
    const innerC = dark ? new THREE.Color(0x060608) : bodyC.clone().multiplyScalar(light ? 0.6 : 0.5);
    if (light) innerC.lerp(new THREE.Color(0x6a7488), 0.45);
    const innerM = std({ color: innerC, roughness: 0.4, transparent: true, opacity: dark ? 0.6 : light ? 0.55 : 0.5, depthWrite: false, envMapIntensity: 0.3 }, INNER, 'inner');
    const inner = mesh(G.inner, innerM, body); inner.renderOrder = 1;
    const shellM = std({ color: bodyC, roughness: 0.07, metalness: 0, transparent: true, opacity: dark ? 0.78 : light ? 0.8 : 0.72, normalMap: TX.normal, normalScale: new THREE.Vector2(0.35, 0.35), envMapIntensity: dark ? 1.8 : 1.4 }, JELLY, 'jelly');
    const shell = mesh(G.shell, shellM, body); shell.renderOrder = 2; bodyMeshes.push(shell);
    // ===== 臉（V0.1.25 使用者：史萊姆需要臉）=====
    // 眼睛、嘴都是不透明材質，一半陷在果凍裡（露在外面的部分很清楚，陷進去的部分被果凍染色＝「埋在果凍裡」的感覺）。
    // 都放在 body 群組裡 → 跟著跳躍壓扁一起變形。
    const face = group(body), Z = new V3(0, 0, 1);
    const surf = (x, y) => {   // 果凍正面 (x, y) 附近的表面點與法線（跟外殼網格同一個形狀函式）
      const d = new V3(x, y, Math.sqrt(Math.max(0.05, 1 - x * x - y * y))).normalize(), e = 0.03, P0 = slimeShape(d.clone(), G.seed);
      const pa = slimeShape(d.clone().add(new V3(e, 0, 0)).normalize(), G.seed).sub(P0), pb = slimeShape(d.clone().add(new V3(0, e, 0)).normalize(), G.seed).sub(P0);
      const n = pa.cross(pb).normalize(); if (n.z < 0) n.negate(); return { p: P0, n };
    };
    const orient = (o, dir) => o.quaternion.setFromUnitVectors(Z, dir.clone().normalize());
    // 眼睛：濕亮的眼球（貼圖畫虹膜、瞳孔）＋角膜高光點；一般史萊姆眼睛大，王的眼睛小、豎瞳、半瞇
    const IRIS = boss ? 0xffc21a : dark ? 0xff9a1a : light ? 0x4a0a10 : 0x123a4a;
    const eyeM = std({ color: 0xffffff, map: eyeTex(IRIS, boss, boss ? 0xe8c8a0 : 0xf4f1ea, mobile), roughness: 0.05, metalness: 0, envMapIntensity: 1.3,
      emissive: 0xffffff, emissiveMap: eyeTex(IRIS, boss, boss ? 0xe8c8a0 : 0xf4f1ea, mobile), emissiveIntensity: dark ? 0.32 : boss ? 0.18 : 0.12 });   // 黑史萊姆：眼白要亮
    const hiM = basic({ color: 0xffffff }), eyeG = cache('eyeball' + mobile, () => new THREE.SphereGeometry(1, mobile ? 8 : 12, 6).rotateX(Math.PI / 2));
    const lidM = shellM, ER = boss ? 0.075 : 0.13, EX = boss ? 0.21 : 0.28, EY = boss ? 0.24 : 0.2, eyes = [];
    for (const sd of [-1, 1]) {
      const { p, n } = surf(sd * EX, EY), eg = group(face); eg.position.copy(p).addScaledVector(n, -ER * 0.5); orient(eg, n.clone().multiplyScalar(0.5).add(new V3(-sd * 0.06, 0, 0.6)));
      const ball = group(eg); mesh(eyeG, eyeM, ball, 0, 0, 0, ER); mesh(cache('hi', () => new THREE.IcosahedronGeometry(1, 0)), hiM, ball, -ER * 0.32, ER * 0.34, ER * 0.93, ER * 0.14);
      if (!boss) { const lid = mesh(cache('lid' + mobile, () => new THREE.TorusGeometry(1, 0.17, 4, mobile ? 8 : 10)), lidM, eg, 0, 0, ER * 0.36, ER * 1.04); lid.renderOrder = 3; }   // 眼眶：果凍在眼睛周圍隆起一圈
      eyes.push(ball);
    }
    // 嘴：暗色的開口（不透明，表面稍微凸出一點點），嘴角往下＝有點威脅；一般史萊姆半開、露一點舌頭和兩顆小尖牙；王嘴大、牙齒不整齊有缺口
    const mouthG = cache('mouth' + boss + mobile, () => { const g = new THREE.SphereGeometry(1, mobile ? 8 : 10, 6), q = g.attributes.position;
      for (let i = 0; i < q.count; i++) { const x = q.getX(i); let y = q.getY(i) * (boss ? 0.5 : 0.36); y += (boss ? -0.32 : -0.22) * x * x + (boss ? 0 : 0.06 * x); if (boss) y += 0.05 * Math.sin(x * 9); q.setY(i, y); q.setZ(i, q.getZ(i) * 0.45); }
      return weld(g); });
    const MW = boss ? 0.3 : 0.17, MY = boss ? -0.1 : -0.06, mo = surf(0, MY), mg = group(face); mg.position.copy(mo.p).addScaledVector(mo.n, -0.012); orient(mg, mo.n.clone().add(Z));
    const mouthM = std({ color: boss ? 0x120202 : dark ? 0x2a0604 : 0x140507, roughness: 0.5, emissive: boss ? 0x9a1406 : dark ? 0xff5a10 : 0x000000, emissiveIntensity: boss ? 0.28 : dark ? 0.12 : 0, envMapIntensity: 0.4 });
    mesh(mouthG, mouthM, mg, 0, 0, 0, MW, MW, MW * 0.5);
    const tooth = std({ color: 0xe2d8c2, roughness: 0.35, envMapIntensity: 0.8 }), tG = cache('tooth', () => new THREE.ConeGeometry(1, 1, 4).rotateX(Math.PI)), H0 = MW * (boss ? 0.5 : 0.36);
    const topY = x => H0 * Math.sqrt(Math.max(0, 1 - x * x)) + (boss ? -0.32 : -0.22) * x * x * MW + (boss ? 0 : 0.06 * x * MW);
    if (boss) {   // 上排 6 顆（缺 2 顆、大小不一）、下排 3 顆往上
      [[-0.72, 0.6], [-0.48, 1], [-0.22, 0.75], [0.3, 1.1], [0.55, 0.7], [0.78, 0.5]].forEach(([u, k]) => mesh(tG, tooth, mg, u * MW, topY(u) - 0.05 * k, 0.035, 0.03 * k, 0.1 * k, 0.024));
      [[-0.4, 0.8], [0.12, 1], [0.6, 0.7]].forEach(([u, k]) => mesh(tG, tooth, mg, u * MW, -topY(u) + 0.02 - 0.04 * u * u + 0.045 * k, 0.035, 0.026 * k, -0.085 * k, 0.02));
      // 眉弓：深色的果凍厚褶，內側壓低（皺眉），壓住眼睛上半
      const browM = std({ color: bodyC.clone().multiplyScalar(0.45), roughness: 0.12, envMapIntensity: 1.2, normalMap: TX.normal, normalScale: new THREE.Vector2(0.3, 0.3) });
      for (const sd of [-1, 1]) { const { p, n } = surf(sd * (EX - 0.01), EY + 0.075), b = group(face); b.position.copy(p).addScaledVector(n, -0.015); orient(b, n); const bm = mesh(cache('brow' + mobile, () => new THREE.SphereGeometry(1, mobile ? 6 : 7, 5)), browM, b, 0, 0, 0, 0.13, 0.034, 0.045); bm.rotation.z = sd * 0.5; }
    } else {
      for (const sd of [-1, 1]) mesh(tG, tooth, mg, sd * 0.45 * MW, topY(sd * 0.45) - 0.018, 0.02, 0.011, 0.038, 0.01);   // 兩顆小尖牙
      mesh(cache('tongue', () => new THREE.SphereGeometry(1, 6, 4)), std({ color: 0x8a2a3a, roughness: 0.25, envMapIntensity: 0.9 }), mg, 0.02, -H0 * 0.55, 0.025, MW * 0.4, H0 * 0.35, 0.03);
    }
    let blinkT = 1 + R() * 3, blinkU = -1;
    const EYS = boss ? 0.72 : 1;   // 王：眼睛半瞇
    // 王冠：有厚度的金屬帶＋寶石＋尖端的珍珠，歪一邊、下緣陷進果凍裡
    let crown = null;
    if (boss) {
      const MT = metalTex(mobile);
      const gold = std({ color: 0xd8a640, metalness: 1, roughness: 0.3, roughnessMap: MT.rough, normalMap: MT.normal, normalScale: new THREE.Vector2(0.6, 0.6), envMapIntensity: 1.4, side: THREE.DoubleSide });
      crown = group(body, 0.05, 0.8, -0.02); crown.rotation.set(-0.12, 0.2, 0.16);
      mesh(crownGeo(mobile), gold, crown, 0, 0, 0, 0.42, 0.5, 0.42);
      const gemM = std({ color: 0x8a0018, emissive: 0xff1838, emissiveIntensity: 0.55, roughness: 0.04, metalness: 0.1, flatShading: true, envMapIntensity: 2 });
      const pearl = std({ color: 0xe8e4dc, roughness: 0.18, envMapIntensity: 1.2 });
      for (let k = 0; k < 5; k++) { const a = k / 5 * Math.PI * 2 + Math.PI / 10;
        const gm = mesh(cache('gem', () => new THREE.OctahedronGeometry(1, 0)), gemM, crown, Math.sin(a) * 0.43, 0.085, Math.cos(a) * 0.43, 0.045, 0.06, 0.03); gm.rotation.y = a;
        const tipA = (2 * k + 0.5) / 10 * Math.PI * 2; mesh(cache('pearl', () => new THREE.IcosahedronGeometry(1, 1)), pearl, crown, Math.sin(tipA) * 0.42, 0.5, Math.cos(tipA) * 0.42, 0.03); }
    }
    // 動畫：跳起來伸長、落地壓扁再回彈（彈簧）；核心跟懸浮物晚一拍
    let sx = 0, sv = 0, ph = 0, pH = 0;
    upd = (dt, st) => {
      const hop = clamp(st.hop || 0, 0, 1); dt = Math.min(dt, 0.05);
      if (dt > 0) { if (pH > 0.06 && hop <= 0.02) sv += boss ? 2.2 : 3; if ((st.hurt || 0) > ph + 0.4) sv += 2; sv += (-140 * sx - 8 * sv) * dt; sx += sv * dt; }
      pH = hop; ph = st.hurt || 0;
      const sy = clamp(1 + 0.13 * hop - 0.3 * sx + 0.015 * Math.sin(t * 3.1), 0.65, 1.3), sxz = 1 / Math.sqrt(sy);
      sq.scale.set(sxz, sy, sxz);
      core.position.y = -0.12 - 0.07 * hop + 0.05 * sx + 0.02 * Math.sin(t * 1.3); debris.position.y = -0.04 * hop + 0.03 * sx; debris.rotation.y = t * 0.15;
      coreM.emissiveIntensity = coreGlow ? (boss ? 1.1 : 0.85) * (1 + 0.15 * Math.sin(t * 2.4)) : 0;
      if (crown) crown.position.y = 0.8 + 0.03 * hop - 0.06 * sx;
      // 眨眼：每 2～5 秒一次，0.15 秒（把眼球 y 壓扁）；落地壓扁時眼睛也跟著瞇一下
      if (dt > 0) { if (blinkU >= 0) { blinkU += dt / 0.15; if (blinkU >= 1) { blinkU = -1; blinkT = 2 + R() * 3; } } else if ((blinkT -= dt) <= 0) blinkU = 0; }
      const bl = blinkU >= 0 ? Math.sin(Math.PI * blinkU) : 0, ey = EYS * (1 - 0.88 * bl) * clamp(1 - 0.6 * Math.max(0, sx), 0.5, 1);
      for (const e of eyes) e.scale.y = ey;
      face.position.y = 0.01 * hop;
    };
  } else if (type === 'bat') {
    // ===== 蝙蝠：紫黑色的大蝙蝠；毛茸茸的身體＋頸部毛領、大尖耳、鼻葉、尖牙、紅眼；皮膜翅膀（指骨＋扇形的皮膜，拍翅時外段晚一拍折） =====
    const FT = furTex(mobile), WT = membraneTex(mobile);
    const fur = std({ color: 0xffffff, map: FT.map, normalMap: FT.normal, normalScale: new THREE.Vector2(0.9, 0.9), roughness: 0.9, envMapIntensity: 0.85 });
    const skin = std({ color: 0x3a2633, roughness: 0.55, envMapIntensity: 0.6 });
    const ivory = std({ color: 0xe6dccb, roughness: 0.3, envMapIntensity: 0.8 });
    const mouthM = std({ color: 0x1a0508, roughness: 0.6 });
    const memb = std({ color: 0xffffff, map: WT.map, normalMap: WT.normal, normalScale: new THREE.Vector2(0.8, 0.8), roughness: 0.55, side: THREE.DoubleSide, envMapIntensity: 0.55 });
    const boneM = std({ color: 0x24182a, roughness: 0.6, side: THREE.DoubleSide, envMapIntensity: 0.5 });
    const eyeM = basic({ color: 0xff2a14 }), eyeHi = basic({ color: 0xffd0b0 });
    const bodyG = group(lean);
    const torso = mesh(furBlob(mobile, 'bt', mobile ? 14 : 20, mobile ? 10 : 14, 0.07, 1), fur, bodyG, 0, -0.08, 0, 0.3, 0.4, 0.27); bodyMeshes.push(torso);
    const chestM = std({ color: 0xd0c0dc, map: FT.map, normalMap: FT.normal, roughness: 0.95, envMapIntensity: 0.7 });
    bodyMeshes.push(mesh(furBlob(mobile, 'bc', 12, 9, 0.12, 2), chestM, bodyG, 0, -0.02, 0.11, 0.21, 0.28, 0.18));   // 胸前比較淺的毛
    // 毛領：蓬鬆、不規則的一圈（表面凹凸很大 → 外形毛毛的）
    const ruff = mesh(furBlob(mobile, 'ruff', mobile ? 14 : 22, mobile ? 8 : 12, 0.35, 3), fur, bodyG, 0, 0.24, 0.02, 0.33, 0.17, 0.3); bodyMeshes.push(ruff);
    const head = group(bodyG, 0, 0.42, 0.1);
    bodyMeshes.push(mesh(furBlob(mobile, 'bh', mobile ? 12 : 18, mobile ? 9 : 12, 0.06, 4), fur, head, 0, 0, 0, 0.27, 0.25, 0.26));
    mesh(cache('bs' + mobile, () => weld(new THREE.SphereGeometry(1, 10, 8))), skin, head, 0, -0.06, 0.18, 0.12, 0.09, 0.12);   // 口鼻
    const leaf = mesh(cache('leaf', () => new THREE.ConeGeometry(1, 1, 4)), skin, head, 0, 0.03, 0.29, 0.05, 0.12, 0.02); leaf.rotation.x = -0.25;   // 鼻葉
    mesh(cache('mouth', () => new THREE.SphereGeometry(1, 10, 6, 0, Math.PI * 2, Math.PI * 0.5, Math.PI * 0.5)), mouthM, head, 0, -0.1, 0.2, 0.09, 0.07, 0.08);   // 張開的嘴（下半球）
    const fang = cache('fang', () => new THREE.ConeGeometry(1, 1, 5).rotateX(Math.PI));
    for (const sd of [-1, 1]) { mesh(fang, ivory, head, sd * 0.045, -0.15, 0.25, 0.016, 0.11, 0.016); mesh(fang, ivory, head, sd * 0.03, -0.17, 0.235, 0.01, -0.05, 0.01).position.y = -0.2; }
    // 眼睛：深陷、發紅光
    for (const sd of [-1, 1]) { mesh(cache('eye', () => new THREE.IcosahedronGeometry(1, 1)), eyeM, head, sd * 0.1, 0.06, 0.215, 0.038, 0.03, 0.025); mesh(cache('eye', () => null), eyeHi, head, sd * 0.107, 0.068, 0.236, 0.01); }
    // 耳朵：中空的尖錐（壓扁）、往外斜
    const earM = std({ color: 0x4a2c3e, roughness: 0.5, side: THREE.DoubleSide, envMapIntensity: 0.6 });
    const earG = cache('ear' + mobile, () => { const g = new THREE.ConeGeometry(1, 1, mobile ? 6 : 8, 1, true); g.translate(0, 0.5, 0); return g; });
    for (const sd of [-1, 1]) { const e = mesh(earG, earM, head, sd * 0.14, 0.14, -0.02, 0.105, 0.46, 0.055); e.rotation.set(-0.2, sd * 0.35, -sd * 0.38); bodyMeshes.push(e); }
    // 腳：垂在後下方的爪子
    for (const sd of [-1, 1]) { const f = group(bodyG, sd * 0.12, -0.44, -0.08); mesh(cache('leg', () => new THREE.CylinderGeometry(0.02, 0.03, 0.2, 5).translate(0, -0.1, 0)), skin, f).rotation.x = 0.4;
      for (let c = -1; c <= 1; c++) { const cl = mesh(fang, ivory, f, c * 0.025, -0.2, 0.05, 0.008, 0.07, 0.008); cl.rotation.x = -0.6; } }
    // 翅膀：在 CPU 上算形變（頂點很少）。肩膀 → 手肘 → 手腕 繞 z 軸上下拍，手腕之後的指骨再多折一段（晚一拍）
    const mkWing = () => {
      const P = [], U = [], I = []; let base = 0;
      const pv = (x, y) => { P.push(x, y, 0); U.push(...wuv(x, y)); };
      const scal = (a, b, t, depth, toward) => { const x = lerp(a[0], b[0], t), y = lerp(a[1], b[1], t), s = Math.sin(Math.PI * t) * depth; return [x + (toward[0] - x) * s, y + (toward[1] - y) * s]; };
      const grid = (fn, nu, nv) => { for (let j = 0; j <= nv; j++) for (let i = 0; i <= nu; i++) pv(...fn(i / nu, j / nv)); for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) { const a = base + j * (nu + 1) + i, b = a + 1, c = a + nu + 1, d = c + 1; I.push(a, b, c, b, d, c); } base += (nu + 1) * (nv + 1); };
      const nu = mobile ? 3 : 5, nv = mobile ? 3 : 5;
      for (const [ta, tb] of [[WL.F2, WL.F3], [WL.F3, WL.F4], [WL.F4, WL.F5]]) grid((u, v) => { const e = scal(ta, tb, v, 0.22, WL.W); return [lerp(WL.W[0], e[0], u), lerp(WL.W[1], e[1], u)]; }, nu, nv);
      const arm = t => (t < 0.5 ? [lerp(WL.W[0], WL.E[0], t * 2), lerp(WL.W[1], WL.E[1], t * 2)] : [lerp(WL.E[0], WL.S[0], t * 2 - 1), lerp(WL.E[1], WL.S[1], t * 2 - 1)]);
      grid((u, v) => { const L = arm(u), e = scal(WL.F5, WL.A, u, 0.0, L), T = [e[0], e[1] + Math.sin(Math.PI * u) * 0.2]; return [lerp(L[0], T[0], v), lerp(L[1], T[1], v)]; }, mobile ? 4 : 6, nv);
      const mg = new THREE.BufferGeometry(); mg.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); mg.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2)); mg.setIndex(I); mg.computeVertexNormals();
      const v2 = (a, z = 0) => new V3(a[0], a[1], z), sg = mobile ? 4 : 5;
      const bg = merge([rod(v2(WL.S), v2(WL.E), 0.05, 0.035, sg), rod(v2(WL.E), v2(WL.W), 0.035, 0.028, sg), rod(v2(WL.W), v2(WL.F2), 0.022, 0.008, sg), rod(v2(WL.W), v2(WL.F3), 0.02, 0.007, sg), rod(v2(WL.W), v2(WL.F4), 0.018, 0.007, sg), rod(v2(WL.W), v2(WL.F5), 0.018, 0.007, sg), rod(v2(WL.W), v2(WL.T), 0.025, 0.004, sg),
        tf(new THREE.SphereGeometry(0.04, sg + 1, 4), WL.W[0], WL.W[1], 0), tf(new THREE.SphereGeometry(0.045, sg + 1, 4), WL.E[0], WL.E[1], 0)]);
      own.push(mg, bg);
      return { mg, bg, rm: Float32Array.from(mg.attributes.position.array), rb: Float32Array.from(bg.attributes.position.array) };
    };
    const wings = [];
    for (const sd of [-1, 1]) { const w = mkWing(), g = group(bodyG, sd * 0.24, 0.2, -0.04); g.scale.x = sd; const mm = mesh(w.mg, memb, g), bm = mesh(w.bg, boneM, g); mm.frustumCulled = bm.frustumCulled = false; bodyMeshes.push(mm); wings.push(w); }
    const W0 = new V3(WL.W[0], WL.W[1], 0), q = new V3(), wp = new V3();
    const deform = (rest, attr, a1, a2, cup) => {
      const c1 = Math.cos(a1), s1 = Math.sin(a1), c2 = Math.cos(a1 + a2), s2 = Math.sin(a1 + a2), A = attr.array;
      wp.set(W0.x * c1 - W0.y * s1, W0.x * s1 + W0.y * c1, 0);
      for (let i = 0; i < A.length; i += 3) { const x = rest[i], y = rest[i + 1], z = rest[i + 2], w = sstep(0.85, 1.25, x);
        const x1 = x * c1 - y * s1, y1 = x * s1 + y * c1, dx = x - W0.x, dy = y - W0.y, x2 = wp.x + dx * c2 - dy * s2, y2 = wp.y + dx * s2 + dy * c2;
        const span = Math.max(0, x) / 2.0; q.set(lerp(x1, x2, w), lerp(y1, y2, w), z + cup * span * span * 0.55 + Math.abs(cup) * 0.12 * Math.sin(Math.PI * clamp(-y, 0, 1)) * span);
        A[i] = q.x; A[i + 1] = q.y; A[i + 2] = q.z; }
      attr.needsUpdate = true;
    };
    let lastF = 1e9;
    upd = (dt, st) => {
      const f = st.flap != null ? st.flap : t * 14;
      if (f !== lastF) { lastF = f;
        const s = Math.sin(f), a1 = 0.12 + 0.72 * s, a2 = -0.2 + 0.5 * Math.sin(f - 1.2), cup = 0.55 * Math.cos(f);
        for (const w of wings) { deform(w.rm, w.mg.attributes.position, a1, a2, cup); w.mg.computeVertexNormals(); deform(w.rb, w.bg.attributes.position, a1, a2, cup); w.bg.computeVertexNormals(); }
        bodyG.position.y = -0.06 * s; head.rotation.x = 0.08 * Math.sin(f + 0.8); ruff.scale.y = 0.17 * (1 + 0.04 * s); }
    };
  } else if (type === 'golem') {
    // ===== 石像：藍灰色的岩石魔像，一塊塊劈開的石頭疊成駝背的巨人；裂縫與胸口符文發紫藍色的光 =====
    const RT = rockTex(mobile), RUNE = 0x9d7bff;
    const stone = std({ color: 0xb0c0d8, map: RT.map, normalMap: RT.normal, normalScale: new THREE.Vector2(1.1, 1.1), roughnessMap: RT.rough, roughness: 1, emissive: RUNE, emissiveMap: RT.emis, emissiveIntensity: 1.6, envMapIntensity: 0.45 });
    const stoneD = std({ color: 0x7f8ca2, map: RT.map, normalMap: RT.normal, normalScale: new THREE.Vector2(1.1, 1.1), roughnessMap: RT.rough, roughness: 1, emissive: RUNE, emissiveMap: RT.emis, emissiveIntensity: 1.6, envMapIntensity: 0.4 });
    const glow = basic({ color: 0xd8c8ff }), sig = basic({ color: RUNE, map: sigilTex(false), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 });
    const rk = (name, ws, hs, sd, cuts, rough, front) => rockSet(mobile, name, ws, hs, sd, cuts, rough, front);
    const bodyG = group(lean); bodyG.rotation.x = 0.12;   // 駝背、往前傾
    const torso = mesh(rk('torso', 18, 13, 3, 7, 0.2, true), stone, bodyG, 0, 0.14, 0, 0.62, 0.5, 0.44); bodyMeshes.push(torso);
    mesh(MPLANE(), sig, bodyG, 0, 0.17, 0.44 * 0.8 * 1.02 + 0.012, 0.3, 0.3);   // 胸口的符文刻在正面切平的那一面
    const pelvis = mesh(rk('pelvis', 14, 10, 8, 6, 0.25), stoneD, bodyG, 0, -0.36, -0.02, 0.4, 0.24, 0.32); bodyMeshes.push(pelvis);
    const head = mesh(rk('head', 14, 10, 13, 7, 0.22), stone, bodyG, 0, 0.6, 0.16, 0.2, 0.18, 0.21); bodyMeshes.push(head);
    for (const sd of [-1, 1]) { const e = mesh(cache('slit', () => new THREE.BoxGeometry(1, 1, 1)), glow, head, sd * 0.36, 0.05, 1.0, 0.28, 0.08, 0.12); e.rotation.z = sd * 0.25; }   // 眼縫（頭的區域座標）
    for (const sd of [-1, 1]) bodyMeshes.push(mesh(rk('sh' + sd, 14, 10, 20 + sd, 6, 0.26), stoneD, bodyG, sd * 0.6, 0.44, -0.02, 0.32, 0.27, 0.3));
    const arms = [], legs = [];
    for (const sd of [-1, 1]) {
      const a = group(bodyG, sd * 0.78, 0.36, 0.02); arms.push(a);
      bodyMeshes.push(mesh(rk('ua', 12, 9, 30, 5, 0.22), stone, a, sd * 0.06, -0.24, 0, 0.18, 0.3, 0.18));
      bodyMeshes.push(mesh(rk('fist', 14, 10, 40, 7, 0.24), stoneD, a, sd * 0.1, -0.66, 0.08, 0.28, 0.27, 0.28));
      const l = group(bodyG, sd * 0.27, -0.46, -0.02); legs.push(l);
      bodyMeshes.push(mesh(rk('leg', 12, 9, 50, 5, 0.22), stone, l, 0, -0.14, 0, 0.19, 0.22, 0.2));
      bodyMeshes.push(mesh(rk('foot', 12, 9, 60, 6, 0.2), stoneD, l, 0, -0.32, 0.05, 0.23, 0.12, 0.28));
    }
    let ph = R() * 6;
    upd = (dt, st) => {
      if (st.moving !== false) ph += dt * 4;
      const s = Math.sin(ph); legs[0].rotation.x = 0.35 * s; legs[1].rotation.x = -0.35 * s;
      arms[0].rotation.x = -0.3 * s; arms[1].rotation.x = 0.3 * s; arms[0].rotation.z = -0.08; arms[1].rotation.z = 0.08;
      bodyG.position.y = -0.03 * Math.abs(Math.cos(ph)); bodyG.rotation.z = 0.04 * s;
      const p = 1.45 + 0.35 * Math.sin(t * 2.2); stone.emissiveIntensity = stoneD.emissiveIntensity = p;
    };
  } else if (type === 'eboss') {
    // ===== 元素魔像：浮空的元素水晶核心（一簇水晶）＋深色玄武岩護甲（裂縫發屬性色的光）、頭盔眼縫、水晶角、浮空的岩石手臂、繞身的碎片、腳下的符文圈 =====
    const inn = opts.inn ?? 0, ecHex = opts.col ?? EB_COL[inn] ?? EB_COL[0], ec = new THREE.Color(ecHex), RT = rockTex(mobile);
    const crys = std({ color: ec.clone().multiplyScalar(0.8).lerp(new THREE.Color(1, 1, 1), 0.08), emissive: ec, emissiveIntensity: 0.7, roughness: 0.06, metalness: 0.05, flatShading: true, transparent: true, opacity: 0.86, envMapIntensity: 1.8 });
    const armor = std({ color: 0x40434e, map: RT.map, normalMap: RT.normal, normalScale: new THREE.Vector2(1.2, 1.2), roughnessMap: RT.rough, roughness: 1, emissive: ec, emissiveMap: RT.emis, emissiveIntensity: 1.5, envMapIntensity: 0.5 });
    const glow = basic({ color: ec.clone().lerp(new THREE.Color(1, 1, 1), 0.3) });
    const bodyG = group(lean);
    // 水晶核心：中間一根大的，旁邊幾根小的斜插；裡面一顆亮核
    const cr = group(bodyG, 0, -0.02, 0.05);
    const big = mesh(cache('cBig', () => crystalGeo(0.3, 0.7, 0.32, 0.28)), crys, cr, 0, 0, 0); bodyMeshes.push(big);
    for (let k = 0; k < (mobile ? 3 : 5); k++) { const a = k / (mobile ? 3 : 5) * 6.28 + 0.4, c = mesh(cache('cSm', () => crystalGeo(0.12, 0.34, 0.16, 0.1)), crys, cr, Math.cos(a) * 0.2, -0.08 + (k % 2) * 0.16, Math.sin(a) * 0.14 + 0.02, 1, 1 + (k % 3) * 0.2, 1); c.rotation.set(Math.sin(a) * 0.7, 0, -Math.cos(a) * 0.8); }
    const heart = mesh(blobGeo(1, 9, 0.2), glow, cr, 0, 0, 0, 0.13); heart.renderOrder = -1;
    // 護甲：胸甲左右兩片（中間露出水晶）、肩甲、腰甲、頭盔
    const rk = (name, ws, hs, sd, cuts, rough, front) => rockSet(mobile, 'e' + name, ws, hs, sd, cuts, rough, front);
    for (const sd of [-1, 1]) {
      const c = mesh(rk('chest' + sd, 14, 10, 70 + sd, 6, 0.2, true), armor, bodyG, sd * 0.32, 0.2, 0.1, 0.3, 0.36, 0.2); c.rotation.y = sd * 0.45; bodyMeshes.push(c);
      bodyMeshes.push(mesh(rk('sh' + sd, 14, 10, 80 + sd, 7, 0.26), armor, bodyG, sd * 0.66, 0.48, -0.02, 0.36, 0.22, 0.3));
      bodyMeshes.push(mesh(rk('hip' + sd, 12, 9, 90 + sd, 6, 0.22), armor, bodyG, sd * 0.28, -0.52, 0.02, 0.24, 0.2, 0.24));
    }
    const head = group(bodyG, 0, 0.8, 0.04);
    bodyMeshes.push(mesh(rk('helm', 14, 10, 99, 7, 0.16, true), armor, head, 0, 0, 0, 0.26, 0.25, 0.25));
    mesh(cache('slit', () => new THREE.BoxGeometry(1, 1, 1)), glow, head, 0, 0.0, 0.205, 0.3, 0.035, 0.03);   // 頭盔的一字眼縫（B 款騎士的感覺）
    for (const sd of [-1, 1]) mesh(cache('slit', () => null), glow, head, sd * 0.085, 0.0, 0.21, 0.05, 0.06, 0.03);
    for (let k = 0; k < 5; k++) { const a = (k - 2) * 0.42, c = mesh(cache('cHorn', () => crystalGeo(0.05, 0.12, 0.24, 0.02)), crys, head, Math.sin(a) * 0.17, 0.2 + (k === 2 ? 0.05 : 0), -0.02 + Math.cos(a) * 0.04, 1, k === 2 ? 1.5 : 1.1, 1); c.rotation.z = -a * 0.75; c.rotation.x = -0.15; }
    // 手臂：浮空的岩石前臂＋水晶拳
    const arms = [];
    for (const sd of [-1, 1]) { const a = group(bodyG, sd * 1.0, 0.05, 0.05); arms.push(a);
      bodyMeshes.push(mesh(rk('fa' + sd, 12, 9, 110 + sd, 6, 0.22), armor, a, 0, 0.18, 0, 0.17, 0.28, 0.17));
      const f = mesh(cache('cFist', () => crystalGeo(0.15, 0.22, 0.08, 0.22)), crys, a, 0, -0.26, 0.02); f.rotation.z = sd * 0.15; }
    // 繞身的碎片（水晶＋碎石）
    const orb = group(bodyG);
    for (let k = 0; k < (mobile ? 6 : 8); k++) { const a = k / (mobile ? 6 : 8) * 6.28, isC = k % 2 === 0, r = 1.3 + (k % 3) * 0.08;
      const m = isC ? mesh(cache('cSh', () => crystalGeo(0.05, 0.12, 0.08, 0.08)), crys, orb, Math.cos(a) * r, 0.12 * Math.sin(k * 2.1), Math.sin(a) * r)
        : mesh(rk('deb', 8, 6, 120, 5, 0.3), armor, orb, Math.cos(a) * r, 0.12 * Math.sin(k * 2.1), Math.sin(a) * r, 0.08);
      m.rotation.set(R() * 3, R() * 3, R() * 3); }
    // 腳下的符文圈（屬性色、慢慢轉）
    const ring = mesh(MPLANE(), basic({ color: ec, map: sigilTex(true), transparent: true, opacity: 0.85, depthWrite: false, side: THREE.DoubleSide }), root, 0, -1.05, 0, 2.4, 2.4); ring.rotation.x = -Math.PI / 2;
    upd = (dt, st) => {
      bodyG.position.y = 0.06 * Math.sin(t * 2); const s = Math.sin(t * 2.5) * 0.1; arms[0].position.y = 0.05 + s; arms[1].position.y = 0.05 - s;
      arms[0].rotation.z = -0.1 + s * 0.5; arms[1].rotation.z = 0.1 + s * 0.5;
      orb.rotation.y += dt * 1.4; ring.rotation.z += dt * 0.3; heart.scale.setScalar(0.13 * (1 + 0.12 * Math.sin(t * 4)));
      crys.emissiveIntensity = 0.65 + 0.18 * Math.sin(t * 3); armor.emissiveIntensity = 1.3 + 0.35 * Math.sin(t * 2.2 + 1);
    };
  } else throw new Error('monsters1: 不認得的種類 ' + type);

  const api = {
    obj: root, tint, body: { emissive: tint }, bodyMeshes, type,
    update(dt, st = {}) { t += dt; upd(dt, st); const h = clamp(st.hurt || 0, 0, 1); lean.rotation.x = -0.28 * h; lean.position.z = -0.08 * h; },
    setFlash(k) { tint.setScalar(clamp(k, 0, 1)); },
    dispose() { root.parent && root.parent.remove(root); for (const m of mats) m.dispose(); for (const g of own) g.dispose(); },
    info: null,
  };
  api.update(0, { hop: 0, flap: 0.6 });
  api.info = { tris: triCount(root), mats: mats.length };
  return api;
}
// 共用的單位平面（符文用）
function MPLANE() { return cache('plane', () => new THREE.PlaneGeometry(1, 1)); }
