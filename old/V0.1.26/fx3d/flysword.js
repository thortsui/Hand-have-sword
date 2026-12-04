// 御劍模式的飛劍：寫實黑暗奇幻風的劍模型＋飛行軌跡（光帶＋殘影）three.js r170
// 匯出：createFlySword(opts) → { obj, setElement(el), update(t, dt, state), dispose(), info }
//   opts = { el: -1 無元素 | 0 火 1 冰 2 雷 3 風 4 土, mobile, length: 劍長公尺（預設 0.62） }
//   state = { flying: 飛行中（要畫軌跡）, speed: 公尺/秒 }
// 方向慣例跟舊的 yjMesh 一樣：劍柄底部在原點附近、劍身沿 +Y（劍尖在 y≈length）。主程式直接設 obj.position / obj.quaternion。
// 模型：菱形斷面＋兩側開鋒斜面的劍身（中間暗色平面上刻元素色符文）、上翹護手＋末端飾球、護手中央寶石、皮革纏繩握柄、八面體劍首。
//   全部合成一個 mesh、一個自製 shader（假環境反射，不靠場景燈光，暗／亮背景都有金屬明暗面）。
// 軌跡：加在 obj.parent（世界）裡，不跟著劍動：
//   ① 光帶：記錄劍身中段最近 0.4 秒的位置，做成面向鏡頭的條帶（亮芯線＋兩條斷續細絲＋淡淡的帶身，additive），
//      底下再墊一層較寬的暗色帶（一般混色），亮背景也看得清楚。尾端漸細、漸淡。
//   ② 殘影：劍身在幾個過去時間點的半透明元素色剪影（手機 2 個、電腦 3 個）。
//   不飛時不再記錄，舊的點自然老化消失（約 0.4 秒收掉），殘影也淡出。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const FIVE = [0xff7a26, 0x7cc8ff, 0x9a6cff, 0x3ef0b4, 0xe8a24e], NONE = 0xfff1c4;
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));

// ---------------- 幾何：每個頂點帶 aPart（0 劍身平面 1 開鋒斜面 2 鐵件 3 握柄皮革 4 寶石）、aUV ----------------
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
    return { f, y: y0 + f * L, w, pts: [[w, 0], [k * w, t], [-k * w, t], [-w, 0], [-k * w, -t], [k * w, -t]] };
  });
  const pos = [], nor = [], uv = [], part = [];
  const A = new THREE.Vector3(), B = new THREE.Vector3(), C = new THREE.Vector3(), N = new THREE.Vector3(), M = new THREE.Vector3();
  const tri = (a, b, c, ua, ub, uc, pt) => {
    A.fromArray(a); B.fromArray(b); C.fromArray(c);
    N.subVectors(C, B).cross(M.subVectors(A, B)).normalize();
    const cx = (a[0] + b[0] + c[0]) / 3, cz = (a[2] + b[2] + c[2]) / 3;   // 法線要朝外
    if (N.x * cx + N.z * cz < 0) { [b, c] = [c, b]; [ub, uc] = [uc, ub]; N.negate(); }
    for (const [p, u] of [[a, ua], [b, ub], [c, uc]]) { pos.push(...p); nor.push(N.x, N.y, N.z); uv.push(...u); part.push(pt); }
  };
  for (let r = 0; r < rows.length - 1; r++) {
    const R0 = rows[r], R1 = rows[r + 1];
    for (let k = 0; k < 6; k++) {
      const k2 = (k + 1) % 6, flat = k === 1 || k === 4;
      const P = (R, i) => [R.pts[i][0], R.y, R.pts[i][1]];
      // 斜面：u＝0 在刃口、1 在斜面線；平面：u＝-1～1（左右）
      const U = (R, i) => flat ? [R.f, R.pts[i][0] / (0.42 * R.w)] : [R.f, (i === 0 || i === 3) ? 0 : 1];
      const a = P(R0, k), b = P(R0, k2), c = P(R1, k2), d = P(R1, k);
      tri(a, b, c, U(R0, k), U(R0, k2), U(R1, k2), flat ? 0 : 1);
      tri(a, c, d, U(R0, k), U(R1, k2), U(R1, k), flat ? 0 : 1);
    }
  }
  // 劍根底面封口
  const R = rows[0]; for (let k = 1; k < 5; k++) tri([R.pts[0][0], R.y, R.pts[0][1]], [R.pts[k][0], R.y, R.pts[k][1]], [R.pts[k + 1][0], R.y, R.pts[k + 1][1]], [0, 0], [0, 0], [0, 0], 2);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  g.setAttribute('aUV', new THREE.Float32BufferAttribute(uv, 2)); g.setAttribute('aPart', new THREE.Float32BufferAttribute(part, 1));
  return g;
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
const TRAIL_VS = `attribute vec3 aTan; attribute float aSide; attribute float aAge; attribute float aLen;
uniform float uW; uniform float uWMul; uniform float uMinW;
varying float vSide; varying float vAge; varying float vLen;
#ifdef USE_FOG
varying float vFogDepth;
#endif
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vec3 t = normalize((modelViewMatrix * vec4(aTan, 0.0)).xyz + 1e-6), side = cross(t, normalize(-mv.xyz));
  float sl = length(side); side = sl > 1e-3 ? side / sl : vec3(1.0, 0.0, 0.0);
  float tap = pow(max(1.0 - aAge, 0.0), 0.65) * (0.3 + 0.7 * smoothstep(0.0, 0.22, aLen));
  // 世界寬度，但遠的時候至少有畫面高的 uMinW（飛到 8 公尺外還看得到一條線）
  float w = uWMul * tap * max(uW, uMinW * -mv.z / projectionMatrix[1][1]);
  mv.xyz += side * aSide * w;
  vSide = aSide; vAge = aAge; vLen = aLen; gl_Position = projectionMatrix * mv;
#ifdef USE_FOG
  vFogDepth = -mv.z;
#endif
}`;
const TRAIL_FS_GLOW = `uniform vec3 uCol; uniform float uGain; uniform float uTime;
varying float vSide; varying float vAge; varying float vLen;
${FOG_DECL}
void main() {
  float s = abs(vSide), age = clamp(vAge, 0.0, 1.0), fade = pow(1.0 - age, 1.5) * uGain * smoothstep(0.0, 0.14, vLen);
  float aa = fwidth(s) * 1.3;
  float core = 1.0 - smoothstep(0.15, 0.15 + aa, s);                      // 亮芯線（俐落、不糊）
  float body = pow(1.0 - s, 2.0) * 0.42;                                   // 淡淡的帶身
  float fil = (1.0 - smoothstep(0.035, 0.035 + aa, abs(s - 0.6))) * step(0.62, fract(vLen * 7.0 - uTime * 3.0 + floor(vLen * 2.3) * 0.37)) * (1.0 - smoothstep(0.35, 0.7, age));   // 斷續細絲
  float fil2 = (1.0 - smoothstep(0.03, 0.03 + aa, abs(s - 0.84))) * (1.0 - smoothstep(0.15, 0.45, age)) * 0.7;
  float hot = 1.0 - smoothstep(0.03, 0.03 + aa, s);
  vec3 col = uCol * (body + fil * 1.1 + fil2 * 0.9 + core * 1.5) + vec3(1.0) * hot * 0.5;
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
  float a = (1.0 - smoothstep(0.55, 1.0, s)) * pow(1.0 - age, 1.1) * 0.72 * uGain * smoothstep(0.0, 0.14, vLen) * (1.0 - fogF());
  gl_FragColor = vec4(uDark, a);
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

export function createFlySword(opts = {}) {
  const mobile = !!opts.mobile, len = opts.length || 0.62, s = len / 0.62;
  const MAXN = mobile ? 24 : 40, SUB = mobile ? 2 : 3, WIN = 0.4, NG = mobile ? 2 : 3, GAP = 0.035;
  const obj = new THREE.Group(); obj.name = 'flysword';
  const fogU = THREE.UniformsUtils.clone(THREE.UniformsLib.fog);
  const uCol = { value: new THREE.Color(NONE) };
  const swordU = { ...fogU, uCol, uRune: { value: 0.4 }, uTime: { value: 0 }, uFly: { value: 0 }, uLen: { value: len } };
  const bg = bladeGeo(s);
  const geo = merge([bg.clone(), ...hiltGeo(s)]);
  const mat = new THREE.ShaderMaterial({ uniforms: swordU, vertexShader: SWORD_VS, fragmentShader: SWORD_FS, fog: true });
  const mesh = new THREE.Mesh(geo, mat); obj.add(mesh);

  // ---- 軌跡（掛在 parent 上）----
  const trail = new THREE.Group(); trail.name = 'flysword-trail';
  const NP = (MAXN - 1) * SUB + 1, NV = NP * 2;
  const tg = new THREE.BufferGeometry();
  const aPos = new THREE.BufferAttribute(new Float32Array(NV * 3), 3).setUsage(THREE.DynamicDrawUsage);
  const aTan = new THREE.BufferAttribute(new Float32Array(NV * 3), 3).setUsage(THREE.DynamicDrawUsage);
  const aAge = new THREE.BufferAttribute(new Float32Array(NV), 1).setUsage(THREE.DynamicDrawUsage);
  const aLen = new THREE.BufferAttribute(new Float32Array(NV), 1).setUsage(THREE.DynamicDrawUsage);
  const side = new Float32Array(NV); for (let i = 0; i < NP; i++) { side[i * 2] = -1; side[i * 2 + 1] = 1; }
  tg.setAttribute('position', aPos); tg.setAttribute('aTan', aTan); tg.setAttribute('aAge', aAge); tg.setAttribute('aLen', aLen); tg.setAttribute('aSide', new THREE.BufferAttribute(side, 1));
  const idx = []; for (let i = 0; i < NP - 1; i++) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } tg.setIndex(idx); tg.setDrawRange(0, 0);
  const gain = { value: 0 }, uTime = swordU.uTime;
  const glowM = new THREE.ShaderMaterial({ uniforms: { ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog), uCol, uGain: gain, uTime, uW: { value: 0.05 * s }, uWMul: { value: 1 }, uMinW: { value: 0.006 } },
    vertexShader: TRAIL_VS, fragmentShader: TRAIL_FS_GLOW, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, fog: true });
  const darkCol = { value: new THREE.Color(0x07060a) };
  const darkM = new THREE.ShaderMaterial({ uniforms: { ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog), uDark: darkCol, uGain: gain, uW: { value: 0.05 * s }, uWMul: { value: 1.6 }, uMinW: { value: 0.006 } },
    vertexShader: TRAIL_VS, fragmentShader: TRAIL_FS_DARK, transparent: true, depthWrite: false, side: THREE.DoubleSide, fog: true });
  const dark = new THREE.Mesh(tg, darkM), glow = new THREE.Mesh(tg, glowM);
  for (const [m, o] of [[dark, 1], [glow, 3]]) { m.frustumCulled = false; m.renderOrder = o; trail.add(m); }
  const ghosts = [];
  for (let k = 0; k < NG; k++) { const gm = new THREE.ShaderMaterial({ uniforms: { uCol, uA: { value: 0 } }, vertexShader: GHOST_VS, fragmentShader: GHOST_FS, transparent: true, depthWrite: false });
    const g = new THREE.Mesh(bg, gm); g.matrixAutoUpdate = false; g.frustumCulled = false; g.visible = false; g.renderOrder = 2; trail.add(g); ghosts.push(g); }

  const S = [];   // 取樣：{ t（自己的時鐘）, c（劍身中段，parent 座標）, m（obj.matrix）}
  let clock = 0, flyK = 0, tParent = null, disposed = false;
  // 光帶從劍的「後端」拉出來（劍尖朝前飛＝從劍首後面；側掃＝劍身中段），才不會蓋住劍
  const mid = new THREE.Vector3(0, 0.27 * s, 0), HALF = 0.34 * s, prevC = new THREE.Vector3(), axis = new THREE.Vector3(); let rearOff = 0, hasPrev = false;
  const tmp = new THREE.Vector3(), P0 = new THREE.Vector3(), P1 = new THREE.Vector3(), P2 = new THREE.Vector3(), P3 = new THREE.Vector3(), Q = new THREE.Vector3(), T = new THREE.Vector3();
  const cr = (o, a, b, c, d, u) => { const u2 = u * u, u3 = u2 * u;   // Catmull-Rom
    return o.set(0, 0, 0).addScaledVector(a, -0.5 * u3 + u2 - 0.5 * u).addScaledVector(b, 1.5 * u3 - 2.5 * u2 + 1).addScaledVector(c, -1.5 * u3 + 2 * u2 + 0.5 * u).addScaledVector(d, 0.5 * u3 - 0.5 * u2); };

  function setElement(el) {
    uCol.value.set(el >= 0 && el < 5 ? FIVE[el] : NONE);
    swordU.uRune.value = el >= 0 && el < 5 ? 1 : 0.4;   // 沒元素：淡金色細紋
  }
  setElement(opts.el ?? -1);

  function rebuild() {
    const n = S.length; if (n < 2) { tg.setDrawRange(0, 0); return; }
    // 由新到舊：第 0 點＝劍的位置（頭）
    let o = 0, acc = 0; const pa = aPos.array, ta = aTan.array, ag = aAge.array, la = aLen.array;
    for (let i = n - 1; i > 0; i--) {
      const a = S[Math.min(n - 1, i + 1)].c, b = S[i].c, c = S[i - 1].c, d = S[Math.max(0, i - 2)].c;
      const tb = S[i].t, tc = S[i - 1].t;
      for (let k = 0; k < SUB; k++) {
        const u = k / SUB; cr(Q, a, b, c, d, u); cr(T, a, b, c, d, Math.min(1, u + 0.05)).sub(Q);
        if (o > 0) acc += tmp.set(pa[(o - 1) * 6], pa[(o - 1) * 6 + 1], pa[(o - 1) * 6 + 2]).distanceTo(Q);
        const age = clamp((clock - (tb + (tc - tb) * u)) / WIN, 0, 1);
        for (let j = 0; j < 2; j++) { const v = o * 2 + j; pa[v * 3] = Q.x; pa[v * 3 + 1] = Q.y; pa[v * 3 + 2] = Q.z; ta[v * 3] = T.x; ta[v * 3 + 1] = T.y; ta[v * 3 + 2] = T.z; ag[v] = age; la[v] = acc; }
        o++;
      }
    }
    // 最後（最舊）一點
    const L = S[0]; acc += tmp.set(pa[(o - 1) * 6], pa[(o - 1) * 6 + 1], pa[(o - 1) * 6 + 2]).distanceTo(L.c);
    T.subVectors(L.c, S[1].c); const age = clamp((clock - L.t) / WIN, 0, 1);
    for (let j = 0; j < 2; j++) { const v = o * 2 + j; pa[v * 3] = L.c.x; pa[v * 3 + 1] = L.c.y; pa[v * 3 + 2] = L.c.z; ta[v * 3] = T.x; ta[v * 3 + 1] = T.y; ta[v * 3 + 2] = T.z; ag[v] = age; la[v] = acc; }
    o++;
    aPos.needsUpdate = aTan.needsUpdate = aAge.needsUpdate = aLen.needsUpdate = true;
    tg.setDrawRange(0, (o - 1) * 6);
  }

  function update(t, dt, state = {}) {
    if (disposed) return;
    dt = clamp(dt || 0, 0, 0.1); clock += dt; uTime.value = t;
    const flying = !!state.flying, speed = state.speed ?? (flying ? 12 : 0);
    flyK = flying ? Math.min(1, flyK + dt * 8) : Math.max(0, flyK - dt / 0.35);
    swordU.uFly.value = flyK;
    // 軌跡掛到劍的 parent（第一次 update 才知道；換 parent 就跟著搬）
    const p = obj.parent;
    if (p !== tParent) { if (tParent) tParent.remove(trail); tParent = p; if (p) p.add(trail); S.length = 0; }
    if (!p) return;
    obj.updateMatrix();
    if (flying) {
      const c = mid.clone().applyMatrix4(obj.matrix), last = S[S.length - 1];
      axis.set(0, 1, 0).applyQuaternion(obj.quaternion); tmp.subVectors(c, prevC); const vl = tmp.length();
      if (hasPrev && vl > 1e-4) rearOff += (-HALF * clamp(axis.dot(tmp) / vl, -1, 1) - rearOff) * Math.min(1, dt * 25);
      prevC.copy(c); hasPrev = true; c.addScaledVector(axis, rearOff);
      if (last && last.c.distanceTo(c) > Math.max(2, speed * dt * 4)) S.length = 0;   // 瞬移（重設位置）就不要拉出一條長線
      if (last && clock - last.t < 1 / 90) { last.c.copy(c); last.m.copy(obj.matrix); last.t = clock; }
      else { S.push({ t: clock, c, m: obj.matrix.clone() }); if (S.length > MAXN) S.shift(); }
    }
    if (!flying) hasPrev = false;
    while (S.length && clock - S[0].t > WIN) S.shift();
    gain.value = clamp(0.45 + speed / 14, 0.45, 1) * (0.35 + 0.65 * flyK) * (flying ? 1 : 0.9);
    if (S.length && !flying && clock - S[S.length - 1].t > WIN) S.length = 0;
    rebuild();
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
    geo.dispose(); bg.dispose(); tg.dispose(); mat.dispose(); glowM.dispose(); darkM.dispose(); ghosts.forEach(g => g.material.dispose());
    S.length = 0;
  }
  const info = { tris: geo.attributes.position.count / 3, trailTrisMax: (NP - 1) * 2 * 2 + NG * bg.attributes.position.count / 3 };
  return { obj, setElement, update, dispose, info };
}
