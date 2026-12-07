// 御劍模式的飛劍：寫實黑暗奇幻風的劍模型＋飛行軌跡（光帶＋殘影）three.js r170
// 匯出：createFlySword(opts) → { obj, setElement(el), update(t, dt, state), dispose(), info }
//       createHeldBlade(opts) → { obj, setReveal, setElement, setOpacity, update, dispose, info }（手持劍的實體金屬劍身，說明在檔案最後）
//   opts = { el: -1 無元素 | 0 火 1 冰 2 雷 3 風 4 土, mobile, length: 劍長公尺（預設 0.62） }
//   state = { flying: 飛行中（要畫軌跡）, speed: 公尺/秒 }
// 方向慣例跟舊的 yjMesh 一樣：劍柄底部在原點附近、劍身沿 +Y（劍尖在 y≈length）。主程式直接設 obj.position / obj.quaternion。
// 模型：菱形斷面＋兩側開鋒斜面的劍身（中間暗色平面上刻元素色符文）、上翹護手＋末端飾球、護手中央寶石、皮革纏繩握柄、八面體劍首。
//   全部合成一個 mesh、一個自製 shader（假環境反射，不靠場景燈光，暗／亮背景都有金屬明暗面）。
// 軌跡：加在 obj.parent（世界）裡，不跟著劍動：
//   ① 光帶：記錄劍身中段最近 0.4 秒的位置，做成面向鏡頭的條帶（比劍細；頭端尖、往後展開；亮芯線＋不規則會分叉的連續縱向細絲，additive），
//      底下再墊一層較寬的暗色帶（一般混色），亮背景也看得清楚；外面一層元素拖尾（火舌絲／霜齒／紫電弧／風螺旋絲／塵粒）。尾端漸細、漸淡。
//      沿路撒元素粒子（火星、冰屑實體＋閃光、紫電火花、風絲、碎石實體＋塵屑）。懸浮時：兩條繞劍旋轉的淡細絲＋少量上飄浮塵。
//   ② 殘影：劍身在幾個過去時間點的半透明元素色剪影（手機 2 個、電腦 3 個）。
//   不飛時不再記錄，舊的點自然老化消失（約 0.4 秒收掉），殘影也淡出。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const FIVE = [0xff7a26, 0x7cc8ff, 0x9a6cff, 0x3ef0b4, 0xe8a24e], NONE = 0xfff1c4;
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
// ── 效能 ──（這個模組的片段成本很小：不透明的劍＋很細的光帶，所以不跟品質係數走；光帶上的細絲是判讀用的線條，降了會變暗）
//   ① 幾何模組層級快取：劍身＋護手、殘影用的劍身、懸浮細絲、冰屑／碎石，同尺寸只建一次、所有飛劍共用、永遠不釋放（以前每把飛劍都重新合併十幾個小幾何）
//   ② 每格只上傳用到的那一段頂點；沒有軌跡／粒子時那幾層不畫（少 3～4 個 draw call）；取樣點、矩陣重複使用，不在每一格 new
//   材質不回收（主程式會改手持劍材質的模板設定；飛劍一把用很久，建立次數少）
const GEOC = new Map();
function cgeo(key, make) { let g = GEOC.get(key); if (!g) { g = make(); if (GEOC.size < 48) { g.userData.fxKeep = true; GEOC.set(key, g); } } return g; }   // 超過 48 種尺寸就不快取，照舊用完釋放
const gfree = g => { if (!g.userData.fxKeep) g.dispose(); };
function upR(a, n) { a.clearUpdateRanges(); a.addUpdateRange(0, n); a.needsUpdate = true; }

// ---------------- 幾何：每個頂點帶 aPart（0 劍身平面 1 開鋒斜面 2 鐵件 3 握柄皮革 4 寶石）、aUV ----------------
// rows：[{ f, y, c（斷面中心 x）, pts: 6 點 [x, z] }] → 菱形斷面劍身（劍身平面 aPart 0、開鋒斜面 1、劍根封口 2）
function buildBlade(rows, kFlat) {
  const pos = [], nor = [], uv = [], part = [];
  const A = new THREE.Vector3(), B = new THREE.Vector3(), C = new THREE.Vector3(), N = new THREE.Vector3(), M = new THREE.Vector3();
  const tri = (a, b, c, ua, ub, uc, pt, cx0) => {
    A.fromArray(a); B.fromArray(b); C.fromArray(c);
    N.subVectors(C, B).cross(M.subVectors(A, B)).normalize();
    const cx = (a[0] + b[0] + c[0]) / 3 - cx0, cz = (a[2] + b[2] + c[2]) / 3;   // 法線要朝外
    if (N.x * cx + N.z * cz < 0) { [b, c] = [c, b]; [ub, uc] = [uc, ub]; N.negate(); }
    for (const [p, u] of [[a, ua], [b, ub], [c, uc]]) { pos.push(...p); nor.push(N.x, N.y, N.z); uv.push(...u); part.push(pt); }
  };
  for (let r = 0; r < rows.length - 1; r++) {
    const R0 = rows[r], R1 = rows[r + 1];
    for (let k = 0; k < 6; k++) {
      const k2 = (k + 1) % 6, flat = k === 1 || k === 4;
      const P = (R, i) => [R.pts[i][0], R.y, R.pts[i][1]];
      // 斜面：u＝0 在刃口、1 在斜面線；平面：u＝-1～1（左右）
      const U = (R, i) => flat ? [R.f, (R.pts[i][0] - R.c) / Math.max(1e-6, kFlat * R.hw)] : [R.f, (i === 0 || i === 3) ? 0 : 1];
      const a = P(R0, k), b = P(R0, k2), c = P(R1, k2), d = P(R1, k), cx0 = (R0.c + R1.c) / 2;
      tri(a, b, c, U(R0, k), U(R0, k2), U(R1, k2), flat ? 0 : 1, cx0);
      tri(a, c, d, U(R0, k), U(R1, k2), U(R1, k), flat ? 0 : 1, cx0);
    }
  }
  // 劍根底面封口
  const R = rows[0]; for (let k = 1; k < 5; k++) tri([R.pts[0][0], R.y, R.pts[0][1]], [R.pts[k][0], R.y, R.pts[k][1]], [R.pts[k + 1][0], R.y, R.pts[k + 1][1]], [0, 0], [0, 0], [0, 0], 2, R.c);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  g.setAttribute('aUV', new THREE.Float32BufferAttribute(uv, 2)); g.setAttribute('aPart', new THREE.Float32BufferAttribute(part, 1));
  return g;
}
function bladeGeo(s) {
  const y0 = 0.05 * s, y1 = 0.62 * s, L = y1 - y0;
  // 沿劍身的分段（靠劍尖密一點）
  const F = [0, 0.03, 0.07, 0.14, 0.24, 0.36, 0.48, 0.6, 0.7, 0.78, 0.84, 0.885, 0.925, 0.955, 0.978, 0.993, 1];
  const rows = F.map(f => {
    let w;   // 半寬
    if (f < 0.03) w = 0.0150;   // 劍根（稍窄的護根）
    else if (f < 0.84) w = 0.0182 * (1 - 0.26 * (f - 0.03) / 0.81);
    else { const g = (f - 0.84) / 0.16; w = 0.0182 * 0.74 * Math.pow(Math.max(0, 1 - g), 0.75); }
    w = Math.max(w, 0.00015) * s;
    const t = Math.max(0.0042 * (1 - 0.45 * f), 0.00012) * s * (f > 0.84 ? Math.max(0.05, 1 - (f - 0.84) / 0.16) : 1);
    const k = 0.42;   // 平面寬（佔半寬的比例）
    // 斷面 6 點：右刃、右上斜面線、左上斜面線、左刃、左下、右下
    return { f, y: y0 + f * L, c: 0, hw: w, pts: [[w, 0], [k * w, t], [-k * w, t], [-w, 0], [-k * w, -t], [k * w, -t]] };
  });
  return buildBlade(rows, 0.42);
}
// 手持劍的劍身（劍根在原點、劍尖朝 +Y）：外形跟 index.html 的 SWORDS.blade 一樣（全寬 w、taper 收窄、sh 肩位置、tipX 劍尖偏移 -1～1、sori 彎度）
function heldBladeGeo(L, w, taper, sori, tipX, shL, shR) {
  const tx = tipX * w / 2, F = [];
  for (let i = 0; i <= 14; i++) F.push(i / 14 * Math.min(shL, shR));
  for (let i = 1; i <= 10; i++) { const u = i / 10; F.push(Math.min(shL, shR) + (1 - Math.min(shL, shR)) * (1 - Math.pow(1 - u, 1.6))); }
  const edgeX = (v, side, sh) => { const base = side * w / 2 * (1 - taper * Math.min(v, sh));
    return v <= sh ? base : base + (tx - base) * Math.pow((v - sh) / (1 - sh), side > 0 && sori ? 0.7 : 1); };
  const k = 0.42, rows = [...new Set(F.map(f => +f.toFixed(5)))].sort((a, b) => a - b).map(f => {
    const off = sori * f * f, xr = Math.max(edgeX(f, 1, shR), edgeX(f, -1, shL) + 2e-5) + off, xl = edgeX(f, -1, shL) + off, c = (xr + xl) / 2, hw = Math.max((xr - xl) / 2, 1e-5);
    const t = Math.max(Math.min(w * 0.085 * (1 - 0.4 * f), hw * 0.42), 1e-5);
    return { f, y: f * L, c, hw, pts: [[xr, 0], [c + k * (xr - c), t], [c + k * (xl - c), t], [xl, 0], [c + k * (xl - c), -t], [c + k * (xr - c), -t]] };
  });
  return buildBlade(rows, k);
}
// 一般幾何 → 非索引＋平面法線（低多邊形俐落面）＋aPart、aUV
function prep(geo, partId, m) {
  let g = geo.index ? geo.toNonIndexed() : geo; if (m) g.applyMatrix4(m); g.computeVertexNormals();
  const n = g.attributes.position.count, uv = new Float32Array(n * 2), pa = new Float32Array(n).fill(partId);
  if (g.attributes.uv) uv.set(g.attributes.uv.array);
  g.setAttribute('aUV', new THREE.BufferAttribute(uv, 2)); g.setAttribute('aPart', new THREE.BufferAttribute(pa, 1)); g.deleteAttribute('uv');
  return g;
}
function merge(list) {
  const out = new THREE.BufferGeometry();
  for (const [name, size] of [['position', 3], ['normal', 3], ['aUV', 2], ['aPart', 1]]) {
    const total = list.reduce((a, g) => a + g.attributes[name].count * size, 0), arr = new Float32Array(total); let o = 0;
    for (const g of list) { arr.set(g.attributes[name].array, o); o += g.attributes[name].count * size; }
    out.setAttribute(name, new THREE.BufferAttribute(arr, size));
  }
  list.forEach(g => g.dispose()); return out;
}
const M4 = (x, y, z, rx = 0, ry = 0, rz = 0, sx = 1, sy = 1, sz = 1) => new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz)), new THREE.Vector3(sx, sy, sz));
function hiltGeo(s) {
  const L = [], gy = 0.041 * s;
  // 握柄（皮革纏繩，8 面）
  L.push(prep(new THREE.CylinderGeometry(0.0102 * s, 0.0114 * s, 0.078 * s, 8, 1, true), 3, M4(0, -0.012 * s, 0)));
  // 上下金屬箍
  L.push(prep(new THREE.CylinderGeometry(0.0128 * s, 0.0122 * s, 0.009 * s, 8), 2, M4(0, 0.029 * s, 0)));
  L.push(prep(new THREE.CylinderGeometry(0.0124 * s, 0.0134 * s, 0.008 * s, 8), 2, M4(0, -0.053 * s, 0)));
  // 護手中段（斜切的方塊）＋往劍身上蓋的尖舌
  L.push(prep(new THREE.CylinderGeometry(0.016 * s, 0.013 * s, 0.016 * s, 6), 2, M4(0, gy, 0, 0, Math.PI / 6, 0, 1.25, 1, 0.75)));
  L.push(prep(new THREE.ConeGeometry(0.0105 * s, 0.03 * s, 4), 2, M4(0, gy + 0.022 * s, 0, 0, Math.PI / 4, 0, 1, 1, 0.42)));
  // 兩側護手臂：往劍尖方向上翹，末端飾球；臂下多一片小倒鉤
  for (const sd of [-1, 1]) {
    const ang = -sd * (Math.PI / 2 - 0.26);   // 圓柱 +Y（細端）朝外、往劍尖方向翹
    L.push(prep(new THREE.CylinderGeometry(0.0034 * s, 0.0068 * s, 0.062 * s, 6), 2, M4(sd * 0.042 * s, gy + 0.008 * s, 0, 0, 0, ang, 1, 1, 0.8)));
    L.push(prep(new THREE.OctahedronGeometry(0.0062 * s), 2, M4(sd * 0.073 * s, gy + 0.017 * s, 0, 0, 0, 0.6 * sd, 1, 1.5, 1)));
    L.push(prep(new THREE.ConeGeometry(0.0042 * s, 0.014 * s, 4), 2, M4(sd * 0.019 * s, gy - 0.011 * s, 0, 0, 0, Math.PI + sd * 0.55, 1, 1, 0.6)));
  }
  // 護手中央寶石（前後各露一半）
  L.push(prep(new THREE.OctahedronGeometry(0.0074 * s), 4, M4(0, gy, 0, 0, 0, 0, 0.8, 1.15, 1.45)));
  // 劍首：八面體（細分 1）＋底下小尖
  L.push(prep(new THREE.OctahedronGeometry(0.0145 * s, 1), 2, M4(0, -0.067 * s, 0, 0, Math.PI / 8, 0, 1, 1.25, 0.8)));
  L.push(prep(new THREE.ConeGeometry(0.006 * s, 0.016 * s, 6), 2, M4(0, -0.088 * s, 0, Math.PI, 0, 0)));
  L.push(prep(new THREE.OctahedronGeometry(0.0052 * s), 4, M4(0, -0.067 * s, 0, 0, 0, 0, 0.8, 1, 1.85)));
  return L;
}

// ---------------- shader ----------------
const FOG_DECL = `#ifdef USE_FOG
uniform vec3 fogColor; varying float vFogDepth;
#ifdef FOG_EXP2
uniform float fogDensity;
#else
uniform float fogNear; uniform float fogFar;
#endif
#endif
float fogF() {
#ifdef USE_FOG
#ifdef FOG_EXP2
  return 1.0 - exp(-fogDensity * fogDensity * vFogDepth * vFogDepth);
#else
  return smoothstep(fogNear, fogFar, vFogDepth);
#endif
#else
  return 0.0;
#endif
}`;
const SWORD_VS = `attribute vec2 aUV; attribute float aPart;
varying vec3 vWP; varying vec3 vWN; varying vec2 vUV; varying float vPart; varying vec3 vLP;
#ifdef USE_FOG
varying float vFogDepth;
#endif
void main() {
  vec4 wp = modelMatrix * vec4(position, 1.0); vWP = wp.xyz; vWN = normalize(mat3(modelMatrix) * normal); vUV = aUV; vPart = aPart; vLP = position;
  vec4 mv = viewMatrix * wp; gl_Position = projectionMatrix * mv;
#ifdef USE_FOG
  vFogDepth = -mv.z;
#endif
}`;
const SWORD_FS = `uniform vec3 uCol; uniform float uRune; uniform float uTime; uniform float uFly; uniform float uLen;
varying vec3 vWP; varying vec3 vWN; varying vec2 vUV; varying float vPart; varying vec3 vLP;
${FOG_DECL}
float h1(float n) { return fract(sin(n * 91.7 + 13.1) * 43758.5453); }
// 假環境：上面天空、下面暗地、地平線一條亮帶、一個斜上方的硬高光 → 金屬面會有清楚的明暗交界
float env(vec3 R) {
  float y = R.y, az = atan(R.z, R.x);
  float e = y < 0.0 ? mix(0.10, 0.04, clamp(-y * 2.0, 0.0, 1.0)) : mix(0.34, 0.62, y);
  e += 1.15 * exp(-pow((y - 0.07) / 0.055, 2.0)) * (0.75 + 0.25 * sin(az * 3.0));
  e += 2.4 * pow(max(dot(R, normalize(vec3(0.45, 0.75, 0.5))), 0.0), 70.0);
  e += 0.9 * pow(max(dot(R, normalize(vec3(-0.6, 0.25, -0.75))), 0.0), 24.0);
  return e;
}
float seg(vec2 p, vec2 a, vec2 b) { vec2 pa = p - a, ba = b - a; float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0); return length(pa - ba * h); }
// 符文：沿劍身中線一格一格的小刻字（筆畫由雜湊挑）
float glyph(vec2 q, float id) {
  float d = 9.0, r1 = h1(id), r2 = h1(id + 7.3), r3 = h1(id + 3.1), r4 = h1(id + 5.9);
  d = min(d, seg(q, vec2(0.0, -0.8), vec2(0.0, 0.8)));
  if (r1 > 0.35) d = min(d, seg(q, vec2(-0.7, 0.45), vec2(0.7, 0.45)));
  if (r2 > 0.5) d = min(d, seg(q, vec2(-0.7, -0.5), vec2(0.0, 0.05))); else d = min(d, seg(q, vec2(0.7, -0.5), vec2(0.0, 0.05)));
  if (r3 > 0.55) d = min(d, seg(q, vec2(-0.6, -0.15), vec2(0.6, -0.15)));
  if (r4 > 0.6) d = min(d, seg(q, vec2(-0.55, 0.8), vec2(0.55, 0.8)));
  return d;
}
void main() {
  vec3 N = normalize(vWN); if (!gl_FrontFacing) N = -N;
  vec3 V = normalize(vWP - cameraPosition), R = reflect(V, N);
  float ndv = abs(dot(N, V)), fres = pow(1.0 - ndv, 3.0), e = env(R);
  float pulse = 0.55 + 0.45 * sin(uTime * 1.7 - vUV.x * 9.0);   // 懸停：光由劍根往劍尖慢慢流
  float runeK = uRune * mix(pulse, 1.0, uFly * 0.6);
  vec3 col; float glow = 0.0;
  if (vPart < 0.5) {   // 劍身中間平面：暗色（發藍黑）鋼，刻符文
    col = vec3(0.30, 0.32, 0.36) * e * 0.75;
    float f = vUV.x, u = vUV.y;
    if (f > 0.05 && f < 0.8) {
      float cy = (f - 0.05) / 0.038, id = floor(cy);
      vec2 q = vec2(u / 0.62, fract(cy) * 2.0 - 1.0);
      float d = h1(id + 1.7) < 0.14 ? 9.0 : glyph(q, id);
      d = min(d, abs(u) / 0.62 + (abs(fract(cy) - 0.5) < 0.42 ? 9.0 : 0.0));   // 字跟字之間的細中線
      float aa = fwidth(d) * 1.2, line = 1.0 - smoothstep(0.11, 0.11 + aa, d), groove = 1.0 - smoothstep(0.22, 0.22 + aa, d);
      col *= 1.0 - 0.55 * groove;   // 刻痕（暗）
      glow = line * runeK * smoothstep(0.8, 0.7, f);
    }
  } else if (vPart < 1.5) {   // 開鋒斜面：亮的拋光鋼＋刃口細亮線
    col = vec3(0.80, 0.82, 0.86) * e;
    float u = vUV.y, aa = fwidth(u) * 1.5, edge = 1.0 - smoothstep(0.06, 0.06 + aa, u);
    col += vec3(0.55) * edge * (0.4 + 0.6 * e);
    glow = edge * uRune * (0.35 + 0.4 * pulse + 0.5 * uFly) * 0.8;
  } else if (vPart < 2.5) {   // 鐵件（護手、劍首、箍）：黑鐵帶一點古銅
    col = vec3(0.26, 0.21, 0.16) * e + vec3(0.05, 0.04, 0.03);
  } else if (vPart < 3.5) {   // 握柄：皮革斜纏
    float w = fract(vUV.x * 3.0 + vUV.y * 7.0), band = smoothstep(0.0, 0.12, w) * smoothstep(1.0, 0.82, w);
    float lam = 0.45 + 0.55 * max(dot(N, normalize(vec3(0.4, 0.8, 0.45))), 0.0);
    col = vec3(0.16, 0.095, 0.06) * lam * mix(0.35, 1.0, band) + vec3(0.12) * pow(max(dot(R, normalize(vec3(0.45, 0.75, 0.5))), 0.0), 12.0) * band;
  } else {   // 寶石：元素色，懸停時慢慢呼吸
    col = uCol * (0.55 + 0.5 * pulse + 0.4 * uFly) + vec3(1.0) * pow(max(dot(R, normalize(vec3(0.45, 0.75, 0.5))), 0.0), 30.0) * 0.8 + uCol * fres * 0.6;
  }
  col += uCol * glow * 1.7 + vec3(1.0) * glow * 0.35;   // 元素色細紋光（芯偏白）
  col += uCol * fres * 0.18 * (0.5 + uFly);             // 很淡的元素色輪廓（不做大光暈）
  col = mix(col, fogColorV(), fogF());
  gl_FragColor = vec4(col, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`.replace('fogColorV()', '\n#ifdef USE_FOG\nfogColor\n#else\nvec3(0.0)\n#endif\n');

// 光帶：每個點兩個頂點，在 vertex shader 依鏡頭方向往兩側撐開（任何角度看都有寬度）
// V0.1.27：比劍細（uW 0.025·s）、頭端做尖往後展開（aLen 0→uHead 由 0 長到全寬）；aOdo＝這個點在路上的里程（細絲固定在路上，不跟著劍滑）
const TRAIL_VS = `attribute vec3 aTan; attribute float aSide; attribute float aAge; attribute float aLen; attribute float aOdo;
uniform float uW; uniform float uWMul; uniform float uMinW; uniform float uHead;
varying float vSide; varying float vAge; varying float vLen; varying float vOdo;
#ifdef USE_FOG
varying float vFogDepth;
#endif
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vec3 t = normalize((modelViewMatrix * vec4(aTan, 0.0)).xyz + 1e-6), side = cross(t, normalize(-mv.xyz));
  float sl = length(side); side = sl > 1e-3 ? side / sl : vec3(1.0, 0.0, 0.0);
  float tap = pow(max(1.0 - aAge, 0.0), 0.65) * pow(clamp(aLen / uHead, 0.0, 1.0), 0.75);
  // 世界寬度，但遠的時候至少有畫面高的 uMinW（飛到 8 公尺外還看得到一條線）
  float w = uWMul * tap * max(uW, uMinW * -mv.z / projectionMatrix[1][1]);
  mv.xyz += side * aSide * w;
  vSide = aSide; vAge = aAge; vLen = aLen; vOdo = aOdo; gl_Position = projectionMatrix * mv;
#ifdef USE_FOG
  vFogDepth = -mv.z;
#endif
}`;
const TRAIL_NOISE = `float hh(float n) { return fract(sin(n * 127.1 + 31.7) * 43758.5453); }
float vn1(float x) { float i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f); return mix(hh(i), hh(i + 1.0), f); }
float fil(float s, float c, float w, float aa) { return 1.0 - smoothstep(w, w + aa, abs(s - c)); }`;
const TRAIL_FS_GLOW = `uniform vec3 uCol; uniform float uGain; uniform float uTime;
varying float vSide; varying float vAge; varying float vLen; varying float vOdo;
${FOG_DECL}
${TRAIL_NOISE}
void main() {
  float sg = vSide, s = abs(sg), age = clamp(vAge, 0.0, 1.0), fade = pow(1.0 - age, 1.5) * uGain * smoothstep(0.0, 0.06, vLen);
  float aa = fwidth(sg) * 1.3;
  float core = 1.0 - smoothstep(0.13, 0.13 + aa, s);                      // 亮芯線（俐落、不糊）
  float body = pow(1.0 - s, 2.0) * 0.28;                                   // 淡淡的帶身
  // 不規則、會分叉的連續縱向細絲（座標＝路上的里程，固定在路上）
  float o = vOdo * 5.0, F = 0.0;
  for (int i = 0; i < 3; i++) { float fi = float(i), sgn = mod(fi, 2.0) < 0.5 ? 1.0 : -1.0;
    float c = (fi - 1.0) * 0.5 + (vn1(o * 0.8 + fi * 7.3 + uTime * 0.5) - 0.5) * 0.55;
    float br = smoothstep(0.55, 0.9, vn1(o * 0.45 + fi * 13.1));            // 分叉：子絲從主絲岔出去再收回來
    float inten = 0.4 + 0.6 * vn1(o * 1.6 + fi * 3.1 - uTime * 1.2);
    F += (fil(sg, c, 0.04, aa) + fil(sg, c + sgn * br * 0.38, 0.03, aa) * br * 0.85) * inten; }
  F *= 1.0 - smoothstep(0.35, 0.8, age);
  float hot = 1.0 - smoothstep(0.035, 0.035 + aa, s);
  vec3 col = uCol * (body + F * 1.05 + core * 1.4) + vec3(1.0) * hot * 0.4;
  col *= fade * (1.0 - fogF());
  gl_FragColor = vec4(col, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;
const TRAIL_FS_DARK = `uniform vec3 uDark; uniform float uGain;
varying float vSide; varying float vAge; varying float vLen;
${FOG_DECL}
void main() {
  float s = abs(vSide), age = clamp(vAge, 0.0, 1.0);
  float a = (1.0 - smoothstep(0.55, 1.0, s)) * pow(1.0 - age, 1.1) * 0.72 * uGain * smoothstep(0.0, 0.06, vLen) * (1.0 - fogF());
  gl_FragColor = vec4(uDark, a);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;
// 元素拖尾（光帶外面更寬的一層，premultiplied：亮的地方發光、alpha 遮一點背景，亮背景也看得到）
//   0 火＝從帶邊竄出的火舌細絲、1 冰＝帶邊一排霜齒、2 雷＝兩道每 1/20 秒換形的紫色折線電弧、3 風＝三條繞著路徑轉的螺旋細絲、4 土＝暗色塵粒
const TRAIL_FS_AUX = `uniform vec3 uCol; uniform float uGain; uniform float uTime; uniform float uMode;
varying float vSide; varying float vAge; varying float vLen; varying float vOdo;
${FOG_DECL}
${TRAIL_NOISE}
void main() {
  float sg = vSide, s = abs(sg), age = clamp(vAge, 0.0, 1.0), fade = pow(1.0 - age, 1.2) * uGain * smoothstep(0.02, 0.12, vLen) * (1.0 - fogF());
  float aa = fwidth(sg) * 1.3, o = vOdo; vec3 col = vec3(0.0); float a = 0.0;
  if (uMode < 0.5) {
    for (int i = 0; i < 2; i++) { float fi = float(i), sgn = fi < 0.5 ? 1.0 : -1.0;   // 一道道從帶邊往外、往後斜竄的火舌細絲（鋸齒狀，不是對稱的圈）
      float q = o * 11.0 + fi * 0.43, id = floor(q), f = fract(q), on = step(0.35, hh(id * 3.7 + fi * 9.1));
      float c = sgn * (0.38 + 0.62 * f * (0.6 + 0.6 * hh(id * 1.3 + fi)));
      float m = fil(sg, c, 0.045, aa) * on * (1.0 - f) * smoothstep(0.0, 0.15, f) * (1.0 - smoothstep(0.45, 0.85, age));
      col += mix(vec3(1.0, 0.34, 0.05), vec3(1.0, 0.75, 0.42), (1.0 - f) * 0.6) * m * 1.2; a += m * 0.55; }
  } else if (uMode < 1.5) {
    float id = floor(o * 30.0), f = fract(o * 30.0), h = hh(id);
    for (int i = 0; i < 2; i++) { float sgn = i == 0 ? 1.0 : -1.0;
      float c = sgn * (0.42 + 0.22 * (1.0 - abs(f - 0.5) * 2.0) * (0.4 + h));
      float m = fil(sg, c, 0.035, aa) * (1.0 - smoothstep(0.3, 0.75, age));
      col += mix(uCol, vec3(1.0), 0.4) * m; a += m * 0.6; }
  } else if (uMode < 2.5) {
    float ep = floor(uTime * 20.0);
    for (int i = 0; i < 2; i++) { float fi = float(i), sgm = o * 7.0 + fi * 0.5, id = floor(sgm), f = fract(sgm);
      float y0 = hh(id * 1.7 + ep * 7.1 + fi * 3.3) * 2.0 - 1.0, y1 = hh((id + 1.0) * 1.7 + ep * 7.1 + fi * 3.3) * 2.0 - 1.0;
      float on = step(0.3, hh(id * 3.9 + ep * 1.3 + fi));
      float c = mix(y0, y1, f) * 0.85, m = fil(sg, c, 0.016, aa) * on, gw = exp(-pow((sg - c) / 0.09, 2.0)) * on * 0.3;
      col += mix(vec3(0.62, 0.4, 1.0), vec3(1.0), 0.3) * m * 1.15 + vec3(0.5, 0.26, 1.0) * gw; a += m * 0.75 + gw * 0.3; }
    col *= 1.0 - smoothstep(0.25, 0.6, age); a *= 1.0 - smoothstep(0.25, 0.6, age);
  } else if (uMode < 3.5) {
    for (int i = 0; i < 3; i++) { float fi = float(i), ph = o * 9.0 + fi * 2.094 - uTime * 7.0;
      float c = 0.78 * sin(ph), dep = 0.5 + 0.5 * cos(ph);
      float m = fil(sg, c, 0.03, aa) * (0.3 + 0.7 * dep) * (1.0 - smoothstep(0.4, 0.85, age));
      col += mix(uCol, vec3(1.0), 0.35) * m; a += m * 0.5; }
  } else {
    float id = floor(o * 26.0), f = fract(o * 26.0);
    for (int i = 0; i < 2; i++) { float fi = float(i), c = (hh(id * 2.3 + fi * 9.1) * 2.0 - 1.0) * 0.9, e = hh(id * 5.1 + fi);
      float m = (1.0 - smoothstep(0.08, 0.08 + aa, length(vec2((f - 0.5) * 0.6, sg - c)))) * step(0.35, e) * (1.0 - smoothstep(0.5, 0.95, age));
      col += vec3(0.22, 0.15, 0.09) * m; a += m * 0.85; }
  }
  a = clamp(a, 0.0, 1.0) * fade; col *= fade; if (a + col.r + col.g + col.b < 0.003) discard;
  gl_FragColor = vec4(col, a);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;
// 細線粒子（火星、電火花、冰屑閃光、風絲、塵屑、浮塵、出鞘火花線）：面向鏡頭、沿速度拉長的細長方片
const STK_VS = `attribute vec2 corner; attribute vec3 iP; attribute vec3 iT; attribute vec4 iC; attribute vec2 iW;
varying vec2 vC; varying vec4 vCol; varying float vK;
void main() {
  vec4 a = modelViewMatrix * vec4(iP, 1.0), b = modelViewMatrix * vec4(iP - iT, 1.0);
  bool ortho = projectionMatrix[2][3] == 0.0;
  vec2 d = ortho ? b.xy - a.xy : b.xy / max(-b.z, 1e-3) - a.xy / max(-a.z, 1e-3); float dl = length(d); d = dl > 1e-6 ? d / dl : vec2(1.0, 0.0);
  vec4 p = mix(a, b, corner.x * 0.5 + 0.5);
  float px = ortho ? 0.0 : 1.2 * -p.z / projectionMatrix[1][1] / 450.0;   // 至少約 1 像素寬
  p.xy += vec2(-d.y, d.x) * corner.y * max(iW.x, px) + d * corner.x * iW.x;
  vC = corner; vCol = vec4(iC.rgb, iC.a * min(1.0, iW.x / max(px, 1e-6))); vK = iW.y; gl_Position = projectionMatrix * p;
}`;
const STK_FS = `varying vec2 vC; varying vec4 vCol; varying float vK;
void main() {
  float across = abs(vC.y), along = vC.x * 0.5 + 0.5;
  vec4 o;
  if (vK < 0.5) { float m = (1.0 - smoothstep(0.25, 1.0, across)) * (1.0 - along * 0.9) * vCol.a;
    o = vec4(mix(vCol.rgb, vec3(1.0), 0.35 * (1.0 - across) * (1.0 - along)) * m * 1.4, m * 0.4); }
  else { float m = (1.0 - smoothstep(0.55, 1.0, max(across, abs(vC.x)))) * vCol.a; o = vec4(vCol.rgb * m, m); }
  if (o.a + o.r < 0.003) discard;
  gl_FragColor = o;
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;
const PMB = { transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
class Streaks {
  constructor(max) {
    const g = this.geo = new THREE.InstancedBufferGeometry();
    g.setAttribute('corner', new THREE.BufferAttribute(new Float32Array([-1, -1, 1, -1, 1, 1, -1, 1]), 2)); g.setIndex([0, 1, 2, 0, 2, 3]);
    this.max = max; const D = THREE.DynamicDrawUsage;
    for (const [k, n] of [['iP', 3], ['iT', 3], ['iC', 4], ['iW', 2]]) { this[k] = new Float32Array(max * n); g.setAttribute(k, new THREE.InstancedBufferAttribute(this[k], n).setUsage(D)); }
    g.instanceCount = 0;
    this.mat = new THREE.ShaderMaterial({ vertexShader: STK_VS, fragmentShader: STK_FS, ...PMB, side: THREE.DoubleSide });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.visible = false;
    this.pool = Array.from({ length: max }, () => ({ p: new THREE.Vector3(), v: new THREE.Vector3(), col: [1, 1, 1], age: 1, life: 0 })); this.n = 0;   // 預先配好，不在每一格 new
  }
  // 拿一個空位（滿了就蓋掉最舊的），回傳後由呼叫端填：p, v, life, len（拖尾秒數）, w, col, a, kind 0 亮 1 暗, grav, drag, flick
  spawn() { let q; if (this.n < this.max) q = this.pool[this.n++]; else { q = this.pool.shift(); this.pool.push(q); }
    q.age = 0; q.grav = 0; q.drag = 0; q.flick = false; q.kind = 0; q.ph = Math.random() * 6.28; return q; }
  step(dt) {
    const P = this.pool; let n = 0;
    for (let i = 0; i < this.n; i++) { const q = P[i]; q.age += dt; if (q.age >= q.life) continue;
      if (q.grav) q.v.y -= q.grav * dt; if (q.drag) q.v.multiplyScalar(Math.exp(-q.drag * dt)); q.p.addScaledVector(q.v, dt);
      if (n !== i) { P[i] = P[n]; P[n] = q; } n++; }
    this.n = n; const { iP, iT, iC, iW } = this;
    for (let i = 0; i < n; i++) { const q = P[i], k = 1 - q.age / q.life, env = Math.min(1, q.age / 0.04) * (q.flick ? 0.55 + 0.45 * Math.sin(q.age * 60 + q.ph) : 1);
      iP[i * 3] = q.p.x; iP[i * 3 + 1] = q.p.y; iP[i * 3 + 2] = q.p.z; iT[i * 3] = q.v.x * q.len; iT[i * 3 + 1] = q.v.y * q.len; iT[i * 3 + 2] = q.v.z * q.len;
      iC[i * 4] = q.col[0]; iC[i * 4 + 1] = q.col[1]; iC[i * 4 + 2] = q.col[2]; iC[i * 4 + 3] = q.a * k * env; iW[i * 2] = q.w * (0.4 + 0.6 * k); iW[i * 2 + 1] = q.kind; }
    this.geo.instanceCount = n; this.mesh.visible = n > 0; if (!n) return;   // 效能：沒有粒子就不畫、不上傳；有也只上傳用到的那一段
    const at = this.geo.attributes; upR(at.iP, n * 3); upR(at.iT, n * 3); upR(at.iC, n * 4); upR(at.iW, n * 2);
  }
  clear() { this.n = 0; this.geo.instanceCount = 0; this.mesh.visible = false; }
  dispose() { this.geo.dispose(); this.mat.dispose(); }
}
// 冰屑／碎石：實體（假光照）
const CHIP_VS = `varying vec3 vN; varying vec3 vV;
void main() { mat4 im = mat4(1.0);
#ifdef USE_INSTANCING
  im = instanceMatrix;
#endif
  vec4 mv = modelViewMatrix * im * vec4(position, 1.0); vN = normalize(normalMatrix * mat3(im) * normal); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }`;
const CHIP_FS = `uniform vec3 uCol; uniform float uKind; varying vec3 vN; varying vec3 vV;
void main() { vec3 N = normalize(vN), V = normalize(vV); if (dot(N, V) < 0.0) N = -N; float ndv = clamp(dot(N, V), 0.0, 1.0);
  vec3 L = normalize(vec3(0.4, 0.8, 0.5)); float dif = clamp(dot(N, L), 0.0, 1.0), sp = pow(max(dot(reflect(-V, N), L), 0.0), 22.0); vec3 c;
  if (uKind < 0.5) { float fr = pow(1.0 - ndv, 2.0); c = mix(uCol * 0.55, vec3(0.9, 0.97, 1.0), fr * 0.7 + 0.15 + 0.2 * dif) + vec3(1.0) * sp; }
  else c = uCol * (0.22 + 0.85 * dif) + vec3(0.2) * sp;
  gl_FragColor = vec4(c, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;
// 殘影：劍身剪影，中間淡、輪廓濃（元素色），一般混色 → 亮背景也看得到
const GHOST_VS = `varying vec3 vN; varying vec3 vV;
void main() { vec4 mv = modelViewMatrix * vec4(position, 1.0); vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }`;
const GHOST_FS = `uniform vec3 uCol; uniform float uA; varying vec3 vN; varying vec3 vV;
void main() { float f = pow(1.0 - abs(dot(normalize(vN), vV)), 1.5); gl_FragColor = vec4(mix(uCol * 0.55, mix(uCol, vec3(1.0), 0.3), f), uA * (0.45 + 0.55 * f));
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;

// 懸浮時繞著劍身轉的兩條淡細絲（劍的本地座標；寬度朝鏡頭）
const AURA_VS = `attribute vec3 aTan; attribute float aSide; attribute float aU; uniform float uW;
varying float vSide; varying float vU;
void main() { vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vec3 t = normalize((modelViewMatrix * vec4(aTan, 0.0)).xyz + 1e-6), sd = cross(t, normalize(-mv.xyz)); float sl = length(sd); sd = sl > 1e-3 ? sd / sl : vec3(1.0, 0.0, 0.0);
  float px = 1.1 * -mv.z / projectionMatrix[1][1] / 450.0; mv.xyz += sd * aSide * max(uW, px);
  vSide = aSide; vU = aU; gl_Position = projectionMatrix * mv; }`;
const AURA_FS = `uniform vec3 uCol; uniform float uOp; uniform float uTime;
varying float vSide; varying float vU;
float hh(float n) { return fract(sin(n * 127.1 + 31.7) * 43758.5453); }
float vn1(float x) { float i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f); return mix(hh(i), hh(i + 1.0), f); }
void main() { float s = abs(vSide), m = (1.0 - smoothstep(0.2, 1.0, s)) * pow(sin(fract(vU) * 3.1416), 1.5) * smoothstep(0.3, 0.75, vn1(fract(vU) * 6.0 - uTime * 1.4 + floor(vU) * 3.0)) * uOp;   // 一段段斷開、慢慢往上流，不是整條螺旋
  if (m < 0.003) discard;
  gl_FragColor = vec4(mix(uCol, vec3(1.0), 0.3) * m * 1.3, m * 0.3);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;
function auraGeo(s) {
  const pos = [], tan = [], side = [], au = [], idx = [], N = 56;
  for (let k = 0; k < 2; k++) { const b = pos.length / 3;
    for (let i = 0; i <= N; i++) { const u = i / N, y = (0.1 + 0.5 * u) * s, a = k * Math.PI + u * Math.PI * 2 * 1.5, r = (0.034 - 0.012 * u) * s, a2 = a + 0.05;
      const x = Math.cos(a) * r, z = Math.sin(a) * r, tx = Math.cos(a2) * r - x, ty = 0.5 * s * 0.05 / (Math.PI * 2 * 1.5), tz = Math.sin(a2) * r - z;
      for (const sd of [-1, 1]) { pos.push(x, y, z); tan.push(tx, ty, tz); side.push(sd); au.push(u + k); } }
    for (let i = 0; i < N; i++) { const a = b + i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('aTan', new THREE.Float32BufferAttribute(tan, 3));
  g.setAttribute('aSide', new THREE.Float32BufferAttribute(side, 1)); g.setAttribute('aU', new THREE.Float32BufferAttribute(au, 1)); g.setIndex(idx); return g;
}
function chipGeo(kind) {
  let g;
  if (kind === 0) { g = new THREE.OctahedronGeometry(1, 0); g.scale(0.45, 1, 0.32); }
  else { g = new THREE.IcosahedronGeometry(1, 0); const p = g.attributes.position; for (let i = 0; i < p.count; i++) { const k = 0.72 + 0.45 * (Math.abs(Math.sin(Math.round(p.getX(i) * 7) * 3.1 + Math.round(p.getY(i) * 7) * 5.3 + Math.round(p.getZ(i) * 7) * 7.9) * 43758.5) % 1); p.setXYZ(i, p.getX(i) * k, p.getY(i) * k * 0.8, p.getZ(i) * k); } }
  g = g.index ? g.toNonIndexed() : g; g.computeVertexNormals(); return g;
}

export function createFlySword(opts = {}) {
  const mobile = !!opts.mobile, len = opts.length || 0.62, s = len / 0.62;
  const MAXN = mobile ? 24 : 40, SUB = mobile ? 2 : 3, WIN = 0.4, NG = mobile ? 2 : 3, GAP = 0.035;
  const obj = new THREE.Group(); obj.name = 'flysword';
  const fogU = THREE.UniformsUtils.clone(THREE.UniformsLib.fog);
  const uCol = { value: new THREE.Color(NONE) };
  const swordU = { ...fogU, uCol, uRune: { value: 0.4 }, uTime: { value: 0 }, uFly: { value: 0 }, uLen: { value: len } };
  const bg = cgeo('blade' + s, () => bladeGeo(s));
  const geo = cgeo('sword' + s, () => merge([bladeGeo(s), ...hiltGeo(s)]));
  const mat = new THREE.ShaderMaterial({ uniforms: swordU, vertexShader: SWORD_VS, fragmentShader: SWORD_FS, fog: true });
  const mesh = new THREE.Mesh(geo, mat); obj.add(mesh);
  // 懸浮的「氣」：兩條繞劍旋轉的淡細絲（跟著劍）
  const auraG = cgeo('aura' + s, () => auraGeo(s)), auraM = new THREE.ShaderMaterial({ uniforms: { uCol, uOp: { value: 0 }, uTime: swordU.uTime, uW: { value: 0.0016 * s } }, vertexShader: AURA_VS, fragmentShader: AURA_FS, ...PMB, side: THREE.DoubleSide });
  const aura = new THREE.Mesh(auraG, auraM); aura.frustumCulled = false; aura.renderOrder = 2; obj.add(aura);

  // ---- 軌跡（掛在 parent 上）----
  const trail = new THREE.Group(); trail.name = 'flysword-trail';
  const NP = (MAXN - 1) * SUB + 1, NV = NP * 2;
  const tg = new THREE.BufferGeometry();
  const aPos = new THREE.BufferAttribute(new Float32Array(NV * 3), 3).setUsage(THREE.DynamicDrawUsage);
  const aTan = new THREE.BufferAttribute(new Float32Array(NV * 3), 3).setUsage(THREE.DynamicDrawUsage);
  const aAge = new THREE.BufferAttribute(new Float32Array(NV), 1).setUsage(THREE.DynamicDrawUsage);
  const aLen = new THREE.BufferAttribute(new Float32Array(NV), 1).setUsage(THREE.DynamicDrawUsage);
  const aOdo = new THREE.BufferAttribute(new Float32Array(NV), 1).setUsage(THREE.DynamicDrawUsage);
  const side = new Float32Array(NV); for (let i = 0; i < NP; i++) { side[i * 2] = -1; side[i * 2 + 1] = 1; }
  tg.setAttribute('position', aPos); tg.setAttribute('aTan', aTan); tg.setAttribute('aAge', aAge); tg.setAttribute('aLen', aLen); tg.setAttribute('aOdo', aOdo); tg.setAttribute('aSide', new THREE.BufferAttribute(side, 1));
  const idx = []; for (let i = 0; i < NP - 1; i++) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } tg.setIndex(idx); tg.setDrawRange(0, 0);
  const gain = { value: 0 }, uTime = swordU.uTime, uHead = { value: 0.3 * s }, uW = { value: 0.025 * s };
  const glowM = new THREE.ShaderMaterial({ uniforms: { ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog), uCol, uGain: gain, uTime, uW, uWMul: { value: 1 }, uMinW: { value: 0.004 }, uHead },
    vertexShader: TRAIL_VS, fragmentShader: TRAIL_FS_GLOW, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, fog: true });
  const darkCol = { value: new THREE.Color(0x07060a) };
  const darkM = new THREE.ShaderMaterial({ uniforms: { ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog), uDark: darkCol, uGain: gain, uW, uWMul: { value: 1.7 }, uMinW: { value: 0.004 }, uHead },
    vertexShader: TRAIL_VS, fragmentShader: TRAIL_FS_DARK, transparent: true, depthWrite: false, side: THREE.DoubleSide, fog: true });
  const uMode = { value: 0 };
  const auxM = new THREE.ShaderMaterial({ uniforms: { ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog), uCol, uGain: gain, uTime, uMode, uW, uWMul: { value: 2.8 }, uMinW: { value: 0.006 }, uHead },
    vertexShader: TRAIL_VS, fragmentShader: TRAIL_FS_AUX, ...PMB, side: THREE.DoubleSide, fog: true });
  const dark = new THREE.Mesh(tg, darkM), glow = new THREE.Mesh(tg, glowM), aux = new THREE.Mesh(tg, auxM);
  for (const [m, o] of [[dark, 1], [aux, 3], [glow, 4]]) { m.frustumCulled = false; m.renderOrder = o; trail.add(m); }
  const ghosts = [];
  for (let k = 0; k < NG; k++) { const gm = new THREE.ShaderMaterial({ uniforms: { uCol, uA: { value: 0 } }, vertexShader: GHOST_VS, fragmentShader: GHOST_FS, transparent: true, depthWrite: false });
    const g = new THREE.Mesh(bg, gm); g.matrixAutoUpdate = false; g.frustumCulled = false; g.visible = false; g.renderOrder = 2; trail.add(g); ghosts.push(g); }
  // 沿路撒的元素粒子（細線）＋冰屑／碎石（實體）
  const sp = new Streaks(mobile ? 50 : 110); sp.mesh.renderOrder = 5; trail.add(sp.mesh);
  const NCH = mobile ? 8 : 16, chipG = [cgeo('chip0', () => chipGeo(0)), cgeo('chip1', () => chipGeo(1))], chipU = { uCol: { value: new THREE.Color(0x8cc8ff) }, uKind: { value: 0 } };
  const chipM = new THREE.ShaderMaterial({ uniforms: chipU, vertexShader: CHIP_VS, fragmentShader: CHIP_FS });
  const chips = new THREE.InstancedMesh(chipG[0], chipM, NCH); chips.frustumCulled = false; chips.count = 0; chips.visible = false; chips.renderOrder = 4; chips.instanceMatrix.setUsage(THREE.DynamicDrawUsage); trail.add(chips);
  const CH = Array.from({ length: NCH }, () => ({ p: new THREE.Vector3(), v: new THREE.Vector3(), ax: new THREE.Vector3(1, 0, 0), age: 1, life: 0, sz: 0, w: 0 })); let nCh = 0;
  const _m4 = new THREE.Matrix4(), _q = new THREE.Quaternion(), _sc = new THREE.Vector3();

  const S = [];   // 取樣：{ t（自己的時鐘）, c（劍身中段，parent 座標）, m（obj.matrix）, o（里程）}
  // 效能：取樣點重複使用（以前每格 new 一個向量＋一個矩陣）
  const FREE = [], cNow = new THREE.Vector3();
  const sTake = () => FREE.pop() || { t: 0, c: new THREE.Vector3(), m: new THREE.Matrix4(), o: 0 }, sShift = () => { FREE.push(S.shift()); }, sClear = () => { while (S.length) FREE.push(S.pop()); };
  let trailN = 0;
  let clock = 0, flyK = 0, tParent = null, disposed = false, odo = 0, curEl = -1, emitAcc = 0, dustAcc = 0, chipAcc = 0;
  // 光帶從劍的「後端」拉出來（劍尖朝前飛＝從劍首後面；側掃＝劍身中段），才不會蓋住劍
  const mid = new THREE.Vector3(0, 0.27 * s, 0), HALF = 0.34 * s, prevC = new THREE.Vector3(), axis = new THREE.Vector3(); let rearOff = 0, hasPrev = false;
  const tmp = new THREE.Vector3(), tmp2 = new THREE.Vector3(), Q = new THREE.Vector3(), T = new THREE.Vector3();
  const cr = (o, a, b, c, d, u) => { const u2 = u * u, u3 = u2 * u;   // Catmull-Rom
    return o.set(0, 0, 0).addScaledVector(a, -0.5 * u3 + u2 - 0.5 * u).addScaledVector(b, 1.5 * u3 - 2.5 * u2 + 1).addScaledVector(c, -1.5 * u3 + 2 * u2 + 0.5 * u).addScaledVector(d, 0.5 * u3 - 0.5 * u2); };

  function setElement(el) {
    curEl = el >= 0 && el < 5 ? el | 0 : -1;
    uCol.value.set(curEl >= 0 ? FIVE[curEl] : NONE);
    swordU.uRune.value = curEl >= 0 ? 1 : 0.4;   // 沒元素：淡金色細紋
    uMode.value = Math.max(0, curEl); aux.visible = curEl >= 0 && trailN > 0;
    if (curEl === 1 || curEl === 4) { chips.geometry = chipG[curEl === 1 ? 0 : 1]; chipU.uKind.value = curEl === 1 ? 0 : 1; chipU.uCol.value.set(curEl === 1 ? 0x8cc8ff : 0x7a5a3a); }
  }
  setElement(opts.el ?? -1);

  function rebuild() {
    const n = S.length; if (n < 2) { tg.setDrawRange(0, 0); trailN = 0; dark.visible = glow.visible = aux.visible = false; return; }   // 效能：沒有軌跡時三層光帶都不畫
    // 由新到舊：第 0 點＝劍的位置（頭）
    let o = 0, acc = 0; const pa = aPos.array, ta = aTan.array, ag = aAge.array, la = aLen.array, oa = aOdo.array;
    for (let i = n - 1; i > 0; i--) {
      const a = S[Math.min(n - 1, i + 1)].c, b = S[i].c, c = S[i - 1].c, d = S[Math.max(0, i - 2)].c;
      const tb = S[i].t, tc = S[i - 1].t, ob = S[i].o, oc = S[i - 1].o;
      for (let k = 0; k < SUB; k++) {
        const u = k / SUB; cr(Q, a, b, c, d, u); cr(T, a, b, c, d, Math.min(1, u + 0.05)).sub(Q);
        if (o > 0) acc += tmp.set(pa[(o - 1) * 6], pa[(o - 1) * 6 + 1], pa[(o - 1) * 6 + 2]).distanceTo(Q);
        const age = clamp((clock - (tb + (tc - tb) * u)) / WIN, 0, 1), od = ob + (oc - ob) * u;
        for (let j = 0; j < 2; j++) { const v = o * 2 + j; pa[v * 3] = Q.x; pa[v * 3 + 1] = Q.y; pa[v * 3 + 2] = Q.z; ta[v * 3] = T.x; ta[v * 3 + 1] = T.y; ta[v * 3 + 2] = T.z; ag[v] = age; la[v] = acc; oa[v] = od; }
        o++;
      }
    }
    // 最後（最舊）一點
    const L = S[0]; acc += tmp.set(pa[(o - 1) * 6], pa[(o - 1) * 6 + 1], pa[(o - 1) * 6 + 2]).distanceTo(L.c);
    T.subVectors(L.c, S[1].c); const age = clamp((clock - L.t) / WIN, 0, 1);
    for (let j = 0; j < 2; j++) { const v = o * 2 + j; pa[v * 3] = L.c.x; pa[v * 3 + 1] = L.c.y; pa[v * 3 + 2] = L.c.z; ta[v * 3] = T.x; ta[v * 3 + 1] = T.y; ta[v * 3 + 2] = T.z; ag[v] = age; la[v] = acc; oa[v] = L.o; }
    o++;
    upR(aPos, o * 6); upR(aTan, o * 6); upR(aAge, o * 2); upR(aLen, o * 2); upR(aOdo, o * 2);   // 效能：只上傳這一格用到的那一段
    tg.setDrawRange(0, (o - 1) * 6); trailN = o - 1; dark.visible = glow.visible = trailN > 0; aux.visible = trailN > 0 && curEl >= 0;
  }
  const R = Math.random, rs = (v, k) => v.set(R() - 0.5, R() - 0.5, R() - 0.5).multiplyScalar(k);
  // 飛行中沿拖尾撒元素粒子：位置在最近一段路上、拖尾帶旁邊
  function emitFly(dt, speed) {
    const n = S.length; if (n < 2) return;
    const A = S[n - 1].c, B = S[n - 2].c, rate = (mobile ? 0.5 : 1) * clamp(speed / 10, 0.4, 1.6), el = curEl;
    const perS = [70, 30, 60, 32, 34][el] ?? 22;
    emitAcc += dt * perS * rate;
    while (emitAcc >= 1) { emitAcc -= 1; const q = sp.spawn(); q.p.lerpVectors(A, B, R()).add(rs(tmp, 0.05 * s));
      tmp2.subVectors(A, B).normalize();   // 前進方向
      if (el === 0) { rs(q.v, 1.4).addScaledVector(tmp2, -0.6); q.v.y += 0.35; q.life = 0.3 + R() * 0.3; q.len = 0.045; q.w = 0.0032 * s; q.col = R() < 0.5 ? [1, 0.5, 0.12] : [1, 0.78, 0.4]; q.a = 1; q.flick = true; q.drag = 2; q.grav = -0.4; }
      else if (el === 1) { rs(q.v, 0.7).addScaledVector(tmp2, -0.3); q.life = 0.2 + R() * 0.25; q.len = 0.025; q.w = 0.0026 * s; q.col = [0.78, 0.94, 1]; q.a = 0.9; q.flick = true; q.drag = 3; }
      else if (el === 2) { rs(q.v, 4).addScaledVector(tmp2, -0.5); q.life = 0.1 + R() * 0.12; q.len = 0.03; q.w = 0.0026 * s; q.col = R() < 0.5 ? [0.72, 0.5, 1] : [0.92, 0.85, 1]; q.a = 1; q.flick = true; q.drag = 6; }
      else if (el === 3) { rs(q.v, 0.9).addScaledVector(tmp2, 0.5); q.life = 0.35 + R() * 0.3; q.len = 0.16; q.w = 0.0018 * s; q.col = [0.62, 1, 0.86]; q.a = 0.85; q.drag = 1.5; }
      else if (el === 4) { rs(q.v, 0.8); q.life = 0.35 + R() * 0.3; q.len = 0.02; q.w = 0.0038 * s; q.col = [0.24, 0.17, 0.1]; q.a = 0.9; q.kind = 1; q.grav = 2.5; q.drag = 1; }
      else { rs(q.v, 0.4); q.life = 0.3 + R() * 0.3; q.len = 0.05; q.w = 0.0022 * s; q.col = [1, 0.9, 0.62]; q.a = 0.7; q.drag = 2; }
    }
    if (el === 1 || el === 4) { chipAcc += dt * (el === 1 ? 20 : 16) * rate;
      while (chipAcc >= 1) { chipAcc -= 1; let c; if (nCh < NCH) c = CH[nCh++]; else { c = CH.shift(); CH.push(c); }
        c.p.lerpVectors(A, B, R()).add(rs(tmp, 0.04 * s)); rs(c.v, el === 1 ? 0.6 : 0.9); c.v.y += el === 4 ? 0.3 : 0; rs(c.ax, 1).normalize(); c.age = 0; c.life = 0.45 + R() * 0.35; c.sz = (el === 1 ? 0.007 : 0.008) * s * (0.6 + R() * 0.8); c.w = 6 + R() * 10; } }
  }
  function stepChips(dt) {
    let n = 0;
    for (let i = 0; i < nCh; i++) { const c = CH[i]; c.age += dt; if (c.age >= c.life) continue;
      if (curEl === 4) c.v.y -= 3 * dt; c.v.multiplyScalar(Math.exp(-1.5 * dt)); c.p.addScaledVector(c.v, dt);
      if (n !== i) { CH[i] = CH[n]; CH[n] = c; } n++; }
    nCh = n;
    for (let i = 0; i < n; i++) { const c = CH[i], k = 1 - c.age / c.life; _q.setFromAxisAngle(c.ax, c.age * c.w); const z = c.sz * Math.min(1, k * 2.5); _m4.compose(c.p, _q, _sc.set(z, z, z)); chips.setMatrixAt(i, _m4); }
    chips.count = n; chips.visible = n > 0; if (n) upR(chips.instanceMatrix, n * 16);
  }
  // 懸浮時劍身附近慢慢上飄的少量浮塵
  function emitDust(dt) {
    dustAcc += dt * (mobile ? 3 : 6) * (1 - flyK);
    while (dustAcc >= 1) { dustAcc -= 1; const q = sp.spawn(), a = R() * 6.283, r = (0.03 + 0.05 * R()) * s;
      q.p.set(Math.cos(a) * r, (0.08 + 0.55 * R()) * s, Math.sin(a) * r).applyMatrix4(obj.matrix);
      q.v.set((R() - 0.5) * 0.02, 0.03 + 0.05 * R(), (R() - 0.5) * 0.02); q.life = 1.2 + R(); q.len = 0.25; q.w = 0.0014 * s;
      const c = uCol.value; q.col = [c.r * 0.7 + 0.3, c.g * 0.7 + 0.3, c.b * 0.7 + 0.3]; q.a = 0.75; }
  }

  function update(t, dt, state = {}) {
    if (disposed) return;
    dt = clamp(dt || 0, 0, 0.1); clock += dt; uTime.value = t;
    const flying = !!state.flying, speed = state.speed ?? (flying ? 12 : 0);
    flyK = flying ? Math.min(1, flyK + dt * 8) : Math.max(0, flyK - dt / 0.35);
    swordU.uFly.value = flyK;
    aura.rotation.y = t * 2.4; auraM.uniforms.uOp.value = (1 - flyK) * 0.38; aura.visible = flyK < 0.99;
    // 軌跡掛到劍的 parent（第一次 update 才知道；換 parent 就跟著搬）
    const p = obj.parent;
    if (p !== tParent) { if (tParent) tParent.remove(trail); tParent = p; if (p) p.add(trail); sClear(); sp.clear(); nCh = 0; }
    if (!p) return;
    obj.updateMatrix();
    if (flying) {
      const c = cNow.copy(mid).applyMatrix4(obj.matrix), last = S[S.length - 1];
      axis.set(0, 1, 0).applyQuaternion(obj.quaternion); tmp.subVectors(c, prevC); const vl = tmp.length();
      if (hasPrev && vl > 1e-4) rearOff += (-HALF * clamp(axis.dot(tmp) / vl, -1, 1) - rearOff) * Math.min(1, dt * 25);
      prevC.copy(c); hasPrev = true; c.addScaledVector(axis, rearOff);
      if (last && last.c.distanceTo(c) > Math.max(2, speed * dt * 4)) sClear();   // 瞬移（重設位置）就不要拉出一條長線
      if (last && S.length) odo = (odo + last.c.distanceTo(c)) % 1000;
      if (last && S.length && clock - last.t < 1 / 90) { last.c.copy(c); last.m.copy(obj.matrix); last.t = clock; last.o = odo; }
      else { const q = sTake(); q.t = clock; q.c.copy(c); q.m.copy(obj.matrix); q.o = odo; S.push(q); if (S.length > MAXN) sShift(); }
      emitFly(dt, speed);
    }
    if (!flying) hasPrev = false;
    while (S.length && clock - S[0].t > WIN) sShift();
    gain.value = clamp(0.45 + speed / 14, 0.45, 1) * (0.35 + 0.65 * flyK) * (flying ? 1 : 0.9);
    if (S.length && !flying && clock - S[S.length - 1].t > WIN) sClear();
    rebuild();
    if (flyK < 0.5) emitDust(dt);
    sp.step(dt); stepChips(dt);
    // 殘影：過去 GAP×k 秒的劍身
    for (let k = 0; k < NG; k++) {
      const g = ghosts[k], want = clock - GAP * (k + 1); let best = null;
      for (let i = S.length - 1; i >= 0; i--) if (S[i].t <= want + 1e-4) { best = S[i]; break; }
      const a = best ? 0.42 * (1 - k / (NG + 0.5)) * flyK * clamp(1 - (clock - best.t) / WIN, 0, 1) : 0;
      g.visible = a > 0.01; if (g.visible) { g.matrix.copy(best.m); g.matrixWorldNeedsUpdate = true; g.material.uniforms.uA.value = a; }
    }
  }

  function dispose() {
    if (disposed) return; disposed = true;
    if (trail.parent) trail.parent.remove(trail); if (obj.parent) obj.parent.remove(obj);
    gfree(geo); gfree(bg); tg.dispose(); mat.dispose(); glowM.dispose(); darkM.dispose(); auxM.dispose(); ghosts.forEach(g => g.material.dispose());
    gfree(auraG); auraM.dispose(); sp.dispose(); chipG.forEach(gfree); chipM.dispose(); chips.dispose();   // 共用的幾何不釋放
    S.length = 0;
  }
  const info = { tris: geo.attributes.position.count / 3, trailTrisMax: (NP - 1) * 2 * 3 + NG * bg.attributes.position.count / 3 };
  return { obj, setElement, update, dispose, info };
}

// ============================================================== 手持劍（實體金屬劍身）
// createHeldBlade({ length, width, taper, sori, tipX, shL, shR, mobile, el, color })
//   → { obj, setReveal(0~1), setElement(el|-1), setOpacity(k), update(t, dt), dispose(), info }
// 座標：劍根（護手處）在原點、劍尖朝 +Y（劍尖在 y = length）、劍身寬度方向＝X、厚度方向＝Z；長度單位跟呼叫端給的一樣。
//   外形參數同 index.html 的 SWORDS[].blade：width＝全寬、taper 收窄、shL/shR 肩位置（預設 0.85）、tipX 劍尖偏移（-1～1）、sori 彎度（往 +X 彎，sori·v²）。
// 材質：沿用飛劍（菱形斷面、開鋒斜面、劍身中間刻符文、不透明一般混色、假環境反射）。只有劍身，護手／握柄還是主程式畫。
// setReveal(r)：劍身從劍根長到 r（劍身長度比例），前緣一條白熱細線＋一小束細火花線（不是圓點）。
// setOpacity(k)：k<1 時由劍尖往劍柄碎成細絲消散（不是整把半透明）；k=0 整把不見。
// setElement(el)：-1 無元素（color 或淡金色細紋）、0～4 元素色符文與刃光。
const HELD_FS = SWORD_FS
  .replace('uniform float uLen;', `uniform float uLen; uniform float uRev; uniform float uDis; uniform float uHW; uniform float uSori;
float hq(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnz(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(hq(i), hq(i + vec2(1.0, 0.0)), f.x), mix(hq(i + vec2(0.0, 1.0)), hq(i + vec2(1.0, 1.0)), f.x), f.y); }`)
  .replace('void main() {\n  vec3 N = normalize(vWN);', `void main() {
  float fL = vUV.x;
  if (fL > uRev + 0.0005) discard;
  float across = (vLP.x - uSori * fL * fL) / uHW, dz = -1.0;
  if (uDis > 0.001) {   // 碎成細絲：沿劍身方向拉長的雜訊 → 邊界是一條條往劍柄縮的纖維
    float fib = vnz(vec2(across * 7.0, fL * 1.3 + uTime * 0.15)) * 0.7 + vnz(vec2(across * 19.0, fL * 3.0)) * 0.3;
    dz = fL + (fib - 0.5) * 0.5 - (1.0 - uDis * 1.35);
    if (dz > 0.0) discard;
  }
  vec3 N = normalize(vWN);`)
  // V0.1.27：手持劍改「暗鋼刃」（委員 A §4-M5／§12）——平面 sRGB V ≤ 0.37、開鋒斜面 V ≤ 0.47（線性值，輸出時轉 sRGB）（不再是亮拋光鋼）、只有刃口一條亮線；
  //   符文光收斂（沒附魔：低調暗金；附魔：元素色但不加白），整把不再像金黃光劍。飛劍本體不受影響。
  .replace('col = vec3(0.30, 0.32, 0.36) * e * 0.75;', 'col = vec3(0.062, 0.066, 0.078) * min(e, 1.5);')
  .replace(`    col = vec3(0.80, 0.82, 0.86) * e;
    float u = vUV.y, aa = fwidth(u) * 1.5, edge = 1.0 - smoothstep(0.06, 0.06 + aa, u);
    col += vec3(0.55) * edge * (0.4 + 0.6 * e);
    glow = edge * uRune * (0.35 + 0.4 * pulse + 0.5 * uFly) * 0.8;`, `    col = vec3(0.11, 0.115, 0.13) * min(e, 1.45);
    float u = vUV.y, aa = fwidth(u) * 1.5, edge = 1.0 - smoothstep(0.07, 0.07 + aa, u);
    col = mix(col, vec3(0.86, 0.87, 0.9) * (0.55 + 0.35 * min(e, 1.3)), edge);
    glow = edge * uRune * (0.15 + 0.2 * pulse) * 0.5;`)
  .replace('col += uCol * glow * 1.7 + vec3(1.0) * glow * 0.35;', 'col += uCol * glow * 1.05;')
  .replace('col += uCol * fres * 0.18 * (0.5 + uFly);', 'col += uCol * fres * 0.06;')
  // V0.1.27（批判 #27）：手持劍／主選單的劍改「平面打光」——每一面只看自己的法線（主光＋背光），不用隨視角變化的假環境反射，
  //   一面一個亮度＝低多邊形切面；刻痕壓淡（不再像寫實細紋），只留中線符文細光
  .replace('fres = pow(1.0 - ndv, 3.0), e = env(R);', 'fres = pow(1.0 - ndv, 3.0), e = 0.42 + 0.95 * max(dot(N, normalize(vec3(0.45, 0.75, 0.5))), 0.0) + 0.3 * max(dot(N, normalize(vec3(-0.6, 0.25, -0.75))), 0.0);')
  .replace('col *= 1.0 - 0.55 * groove;', 'col *= 1.0 - 0.2 * groove;')
  .replace('  col = mix(col,', `  float front = uRev < 0.999 ? exp(-pow((uRev - fL) / 0.007, 2.0)) : 0.0;
  col += mix(uCol, vec3(1.0), 0.4) * front * 2.4;
  if (uDis > 0.001) col += mix(uCol, vec3(1.0), 0.3) * smoothstep(-0.06, 0.0, dz) * 1.8;   // 碎裂邊界一圈元素色亮邊
  col = mix(col,`);
export function createHeldBlade(opts = {}) {
  const L = opts.length ?? 0.8, W = opts.width ?? 0.05, taper = opts.taper ?? 0.12, sori = opts.sori ?? 0, tipX = opts.tipX ?? 0, mobile = !!opts.mobile;
  const shL = opts.shL ?? 0.85, shR = opts.shR ?? 0.85, noneCol = opts.color ?? NONE, k = L / 0.8;
  const obj = new THREE.Group(); obj.name = 'heldblade';
  const uCol = { value: new THREE.Color(noneCol) };
  const U = { ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog), uCol, uRune: { value: 0.4 }, uTime: { value: 0 }, uFly: { value: 0 }, uLen: { value: L },
    uRev: { value: 1 }, uDis: { value: 0 }, uHW: { value: W / 2 }, uSori: { value: sori } };
  const geo = heldBladeGeo(L, W, taper, sori, tipX, shL, shR);
  const mat = new THREE.ShaderMaterial({ uniforms: U, vertexShader: SWORD_VS, fragmentShader: HELD_FS, fog: true, side: THREE.DoubleSide });
  const mesh = new THREE.Mesh(geo, mat); obj.add(mesh);
  const sp = new Streaks(mobile ? 24 : 48); sp.mesh.renderOrder = 1; obj.add(sp.mesh);
  let rev = 1, dis = 0, acc = 0, accD = 0, el = -1; const hot = [1, 1, 1], tint = [1, 1, 1];
  const R = Math.random, xAt = (f, u) => { const base = W / 2 * (1 - taper * Math.min(f, Math.min(shL, shR))); return u * base * (f > 0.85 ? Math.max(0.05, 1 - (f - 0.85) / 0.15) : 1) + sori * f * f; };
  function setElement(e) { el = e >= 0 && e < 5 ? e | 0 : -1; uCol.value.set(el >= 0 ? FIVE[el] : noneCol); U.uRune.value = el >= 0 ? 1 : 0.4; }
  setElement(opts.el ?? -1);
  function setReveal(r) { rev = clamp(r, 0, 1); U.uRev.value = rev; }
  function setOpacity(o) { dis = 1 - clamp(o, 0, 1); U.uDis.value = dis; mesh.visible = dis < 0.999; }
  function update(t, dt = 1 / 60) {
    dt = clamp(dt || 0, 0, 0.1); U.uTime.value = t;
    const c = uCol.value; hot[0] = c.r * 0.6 + 0.4; hot[1] = c.g * 0.6 + 0.4; hot[2] = c.b * 0.6 + 0.4; tint[0] = c.r * 0.85 + 0.1; tint[1] = c.g * 0.85 + 0.1; tint[2] = c.b * 0.85 + 0.1;
    if (rev > 0.002 && rev < 0.999 && dis < 0.5) {   // 出鞘前緣：一小束細火花線（往兩側、稍微往劍根噴）
      acc += dt * (mobile ? 30 : 60);
      while (acc >= 1) { acc -= 1; const q = sp.spawn(), u = R() * 2 - 1; q.p.set(xAt(rev, u), rev * L, (R() - 0.5) * W * 0.1);
        q.v.set(Math.sign(u || 1) * (0.25 + 0.7 * R()) * k, -(0.1 + 0.5 * R()) * k, (R() - 0.5) * 0.5 * k); q.life = 0.1 + R() * 0.15; q.len = 0.05; q.w = 0.0016 * k; q.col = hot; q.a = 1; q.drag = 4; q.flick = true; }
    } else acc = 0;
    if (dis > 0.001 && dis < 0.999) {   // 消散邊界飄出的細絲
      accD += dt * (mobile ? 30 : 60);
      const f0 = clamp(1 - dis * 1.35 + 0.1, 0, 1);
      while (accD >= 1) { accD -= 1; const q = sp.spawn(), f = clamp(f0 + (R() - 0.5) * 0.25, 0, 1); q.p.set(xAt(f, R() * 2 - 1), f * L, (R() - 0.5) * W * 0.1);
        q.v.set((R() - 0.5) * 0.15 * k, (0.08 + 0.2 * R()) * k, (R() - 0.5) * 0.15 * k); q.life = 0.35 + R() * 0.35; q.len = 0.35; q.w = 0.0011 * k; q.col = tint; q.a = 0.9; q.drag = 1; }
    } else accD = 0;
    sp.step(dt);
  }
  function dispose() { obj.removeFromParent(); geo.dispose(); mat.dispose(); sp.dispose(); }
  return { obj, setReveal, setElement, setOpacity, update, dispose, info: { tris: geo.attributes.position.count / 3 } };
}
