// 冰系 3D 特效模組（three.js r170）
// 匯出：createOrb / createBolt / createExplosion / createNova / createPillar / createVortex / createMeteor
// 冰晶都是真的網格（六角柱、兩端尖），用自訂 shader 做半透明、內部裂紋與白霜、稜線發亮；
// 寒氣絲＝沿 3D 曲線的帶狀網格（寬度朝向鏡頭展開）；冰屑、雪、霧團＝點精靈。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const V3 = THREE.Vector3, UP = new V3(0, 1, 0), X1 = new V3(1, 0, 0);
const PREMUL = { transparent: true, depthWrite: false, depthTest: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
const clamp = (x, a, b) => Math.min(b, Math.max(a, x)), lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const fract = x => x - Math.floor(x);
function mulberry32(a) { return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const randDir = (r, out = new V3()) => { const u = r() * 2 - 1, a = r() * Math.PI * 2, s = Math.sqrt(1 - u * u); return out.set(Math.cos(a) * s, u, Math.sin(a) * s); };
const easeOut = x => 1 - Math.pow(1 - clamp(x, 0, 1), 3);

// ---------------- GLSL 共用 ----------------
const NOISE = `
float h31(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
  return mix(mix(mix(h31(i),h31(i+vec3(1,0,0)),f.x),mix(h31(i+vec3(0,1,0)),h31(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h31(i+vec3(0,0,1)),h31(i+vec3(1,0,1)),f.x),mix(h31(i+vec3(0,1,1)),h31(i+vec3(1,1,1)),f.x),f.y),f.z); }
float h21(vec2 p){ p=fract(p*vec2(123.34,456.21)); p+=dot(p,p+45.32); return fract(p.x*p.y); }
float n2(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f); return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y); }
vec3 camZ(){ return vec3(viewMatrix[0][2], viewMatrix[1][2], viewMatrix[2][2]); }
vec3 viewDirW(vec3 w){ return isOrthographic ? camZ() : normalize(cameraPosition - w); }
`;

// ---------------- 冰晶材質 ----------------
const ICE_VS = `
attribute vec3 aBary; attribute vec3 aEm; attribute vec3 aAx; attribute float aLy; attribute float aSeed; attribute float aIop;
varying vec3 vW, vN, vNo, vO, vVo, vBary, vEm, vAx; varying float vLy, vOp;
${NOISE}
void main(){
  mat4 M = modelMatrix; vec3 off = vec3(0.);
#ifdef USE_INSTANCING
  M = modelMatrix * instanceMatrix; off = instanceMatrix[3].xyz * 1.7;
#endif
  vec4 w = M * vec4(position, 1.); vW = w.xyz;
  mat3 m3 = mat3(M); mat3 im = inverse(m3);
  vN = normalize(transpose(im) * normal); vNo = normal;
  vVo = im * viewDirW(w.xyz);
  vO = position + off + aSeed * vec3(3.1, 7.7, 5.3);
  vBary = aBary; vEm = aEm; vAx = aAx; vLy = aLy; vOp = aIop;
  gl_Position = projectionMatrix * viewMatrix * w;
}`;
const ICE_FS = `
uniform float uOp, uBack, uNs, uGlow, uFrost, uT, uNear, uSweep;
uniform vec3 uTint;
varying vec3 vW, vN, vNo, vO, vVo, vBary, vEm, vAx; varying float vLy, vOp;
${NOISE}
void main(){
  vec3 V = viewDirW(vW);
  vec3 N = normalize(vN), No = normalize(vNo);
  if (uBack > .5) { N = -N; No = -No; }
  float ndv = clamp(dot(N, V), 0., 1.);
  float fr = pow(1. - ndv, 2.4);
  vec3 L1 = normalize(vec3(-.35, .85, .45));
  float dif = .5 + .5 * dot(N, L1);
  dif *= .8 + .4 * h31(floor(vN * 40.) + 7.);   // 每個切面亮度稍微不同
  float sp = pow(max(dot(N, normalize(L1 + V)), 0.), 80.) * 1.6 + pow(max(dot(N, normalize(normalize(vec3(.7, .25, -.5)) + V)), 0.), 26.) * .35;
  // 稜線：重心座標（只算真的稜邊，四邊形的對角線不算）
  vec3 bb = vBary + (1. - vEm) * 9.;
  vec3 eb = bb / max(fwidth(vBary), vec3(1e-5));
  float e = min(min(eb.x, eb.y), eb.z);
  float line = 1. - smoothstep(.3, 1.5, e);
  float ew = min(min(bb.x, bb.y), bb.z);
  float halo = exp(-ew * 9.);
  // 內部：沿折射方向往裡面看幾層（視差），沿晶軸拉長的冰紋＋白霧＋細裂紋
  vec3 rd = refract(-normalize(vVo), No, .76);
  vec3 ax = normalize(vAx);
  float acc = 0., crk = 0.;
  for (int i = 0; i < STEPS; i++) {
    float fi = float(i);
    vec3 p = vO * uNs + rd * (.03 + .07 * fi);
    vec3 q = p - ax * dot(p, ax) * .86;
    float s1 = vn(q * 13. + fi * 3.1);
    float streak = pow(1. - abs(s1 * 2. - 1.), 5.);
    float cl = vn(p * 5.5 + 7.);
    float cloud = smoothstep(.4, .85, cl);
    float c2 = vn(p * 9. + 13.);
    crk += pow(1. - abs(c2 * 2. - 1.), 30.) * smoothstep(.35, .65, vn(p * 3. + 2.)) * (1. - .3 * fi);
    acc += (streak * .75 + cloud * .7) * (1. - .2 * fi);
  }
  acc /= float(STEPS) * .7;
  // 表面白霜：晶體根部較多
  vec3 so = vO * uNs;
  float fz = vn(so * 34.), fz2 = vn(so * 85. + 3.);
  float base = smoothstep(-.05, -.9, vLy);
  float frost = smoothstep(.55, .95, fz * .6 + fz2 * .5) * (.25 + .9 * base) * uFrost;
  frost += base * .3 * fz * uFrost;
  // V0.1.27 PX2：切面 3 階明暗（陰面深藍 #1E4A6A 系 → 中藍 → 亮面淡藍），白只留在稜線／高光（森林裡 L>80 不會洗白）
  float dq = floor(dif * 3.) / 2.;
  vec3 deep = mix(mix(vec3(.05, .17, .27), vec3(.12, .29, .42), clamp(dq * 2., 0., 1.)), vec3(.36, .62, .80), clamp(dq * 2. - 1., 0., 1.)) * uTint;
  deep = mix(deep, vec3(.45, .70, .86), smoothstep(.45, 1., vLy) * .2);
  vec3 body = deep + vec3(.55, .80, .95) * acc * .3 + vec3(.75, .9, 1.) * crk * .45 + vec3(.78, .9, .98) * frost * .5;
  float a = .62 + .3 * fr + acc * .12 + frost * .3 + crk * .15;
  // V0.1.27：內部折射閃光（沿晶軸掃過的高光帶＋菲涅耳）＋隨時間閃的內部碎光
  float axp = dot(vO, ax) * 3.2 + dot(vO, vec3(.3, .2, .4)) * 2.;
  float band = exp(-pow(fract(axp * .35 - uT * .45 + vLy * .2) - .5, 2.) * 90.) * uSweep;
  float glint = pow(vn(vO * uNs * 21. + rd * 2.5 + vec3(0., uT * 1.7, uT)), 14.) * 7. * uSweep;
  float gl = min(uGlow, 1.1);
  vec3 add = vec3(.45, .75, .95) * fr * .14 + vec3(.4, .7, .95) * halo * .18 * gl + vec3(.85, .95, 1.) * line * .55 * gl + vec3(1.) * sp * .5
    + vec3(.5, .8, 1.) * band * (.25 + .9 * fr) * .4 + vec3(.85, .97, 1.) * glint * (.3 + .5 * acc) * .6;
  // 亮背景：輪廓（斜看的面）壓深藍（一般混色），白天鏡頭畫面也看得出冰晶的形狀
  float sil = smoothstep(.2, .8, fr) * (1. - line * .7);
  float dline = smoothstep(.9, 1.7, e) * (1. - smoothstep(1.7, 3.4, e));   // 白色稜線兩旁一圈深藍細邊
  sil = max(sil, dline * .9);
  body = mix(body, vec3(.03, .16, .36), sil * .8); a = mix(a, .94, sil * .75);
  if (uBack > .5) { a *= .42; body *= .65; add = vec3(.5, .8, 1.) * (line * .45 + halo * .18) * uGlow; }
  float o = uOp * vOp;
  if (uNear > 0.) o *= smoothstep(uNear * .45, uNear, distance(cameraPosition, vW));   // 靠近鏡頭淡出（森林裡冰刺不要長到鏡頭前）
  a = clamp(a, 0., 1.) * o;
  gl_FragColor = vec4(body * a + add * o, a);
}`;
function iceMat(o = {}) {
  return new THREE.ShaderMaterial({
    uniforms: { uOp: { value: 1 }, uBack: { value: o.back ? 1 : 0 }, uNs: { value: o.ns ?? 1 }, uGlow: { value: 1 }, uFrost: { value: o.frost ?? 1 }, uT: { value: 0 }, uTint: { value: new THREE.Color(o.tint ?? 0xffffff) }, uNear: { value: o.near ?? 0 }, uSweep: { value: o.sweep ?? 0.5 } },
    defines: { STEPS: o.mobile ? 2 : 3 }, vertexShader: ICE_VS, fragmentShader: ICE_FS, ...PREMUL,
    side: o.back ? THREE.BackSide : THREE.FrontSide, extensions: {},
  });
}
// 一組冰晶網格：背面（暗、看得到後面的稜線）→ 深度預先寫入 → 正面（只畫最前面那層）
function makeIce(geo, ro, o = {}) {
  const g = new THREE.Group();
  const mb = iceMat({ ...o, back: true }), mf = iceMat(o);
  const back = new THREE.Mesh(geo, mb); back.renderOrder = ro;
  g.add(back);
  let pre = null;
  if (o.prepass !== false) {
    const mp = iceMat(o); mp.colorWrite = false; mp.depthWrite = true; mp.depthTest = true;   // 同一個頂點 shader，避免深度打架
    pre = new THREE.Mesh(geo, mp); pre.renderOrder = ro + 1; g.add(pre);
    mf.depthTest = true; mf.depthFunc = THREE.LessEqualDepth;
  }
  const front = new THREE.Mesh(geo, mf); front.renderOrder = ro + 2; g.add(front);
  for (const m of g.children) m.frustumCulled = false;
  g.userData.mats = [mb, mf].concat(pre ? [pre.material] : []);
  g.userData.set = (op, glow = 1) => { mb.uniforms.uOp.value = op; mf.uniforms.uOp.value = op; mb.uniforms.uGlow.value = glow; mf.uniforms.uGlow.value = glow; g.visible = op > 0.002; };
  g.userData.time = (t) => { for (const m of g.userData.mats) m.uniforms.uT.value = t; };
  return g;
}
// 一堆同樣的小冰晶（InstancedMesh）：背面＋正面兩次
function makeShards(geo0, n, ro, o = {}) {
  const geo = geo0.clone(); const iop = new THREE.InstancedBufferAttribute(new Float32Array(n).fill(1), 1); geo.setAttribute('aIop', iop);
  const mb = iceMat({ ...o, back: true }), mf = iceMat(o);
  const b = new THREE.InstancedMesh(geo, mb, n), f = new THREE.InstancedMesh(geo, mf, n);
  b.renderOrder = ro; f.renderOrder = ro + 2; b.frustumCulled = f.frustumCulled = false;
  f.instanceMatrix = b.instanceMatrix;
  const g = new THREE.Group(); g.add(b, f);
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), sc = new V3();
  return { obj: g, n, mats: [mb, mf], geo,
    set(i, pos, quat, s, op = 1) { sc.setScalar(Math.max(s, 1e-4)); m4.compose(pos, quat, sc); b.setMatrixAt(i, m4); iop.setX(i, op); },
    setS(i, pos, quat, svec, op = 1) { m4.compose(pos, quat, svec); b.setMatrixAt(i, m4); iop.setX(i, op); },
    commit() { b.instanceMatrix.needsUpdate = true; iop.needsUpdate = true; },
    op(v) { mb.uniforms.uOp.value = v; mf.uniforms.uOp.value = v; },
    time(t) { mb.uniforms.uT.value = t; mf.uniforms.uT.value = t; },
  };
}

// ---------------- 冰晶幾何 ----------------
class GeoB {
  constructor() { this.P = []; this.B = []; this.E = []; this.A = []; this.L = []; this.S = []; }
  tri(a, b, c, fab, fbc, fca, ax, la, lb, lc, seed) {
    this.P.push(a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z);
    this.B.push(1, 0, 0, 0, 1, 0, 0, 0, 1);
    this.E.push(fbc, fca, fab, fbc, fca, fab, fbc, fca, fab);
    for (let k = 0; k < 3; k++) { this.A.push(ax.x, ax.y, ax.z); this.S.push(seed); }
    this.L.push(la, lb, lc);
  }
  build() {
    const g = new THREE.BufferGeometry(), n = this.P.length / 3;
    g.setAttribute('position', new THREE.Float32BufferAttribute(this.P, 3));
    g.setAttribute('aBary', new THREE.Float32BufferAttribute(this.B, 3));
    g.setAttribute('aEm', new THREE.Float32BufferAttribute(this.E, 3));
    g.setAttribute('aAx', new THREE.Float32BufferAttribute(this.A, 3));
    g.setAttribute('aLy', new THREE.Float32BufferAttribute(this.L, 1));
    g.setAttribute('aSeed', new THREE.Float32BufferAttribute(this.S, 1));
    g.setAttribute('aIop', new THREE.Float32BufferAttribute(new Float32Array(n).fill(1), 1));
    g.computeVertexNormals();   // 沒有索引 → 每個三角形自己的平面法線
    g.computeBoundingSphere();
    return g;
  }
}
// 一根六角柱冰晶（兩端尖；tb=0 時底部是平的）
function crystal(B, o) {
  const r = o.r, h = o.h, tt = o.tt, tb = o.tb ?? 0, rng = mulberry32(o.seed ?? 1), jit = o.jit ?? 0.12;
  const dir = (o.dir || UP).clone().normalize();
  const q = new THREE.Quaternion().setFromUnitVectors(UP, dir).multiply(new THREE.Quaternion().setFromAxisAngle(UP, o.twist ?? rng() * 6.28));
  const m = new THREE.Matrix4().compose(o.pos || new V3(), q, new V3(1, 1, 1));
  const y0 = o.flatBase ? 0 : -h / 2, y1 = y0 + h;
  const ring = []; for (let k = 0; k < 6; k++) { const a = k * Math.PI / 3, rk = r * (1 + jit * (rng() * 2 - 1)); ring.push([Math.cos(a) * rk, Math.sin(a) * rk]); }
  const bot = ring.map(([x, z]) => new V3(x, y0, z)), top = ring.map(([x, z]) => new V3(x * (o.taper ?? 1), y1, z * (o.taper ?? 1)));
  const at = new V3((rng() - .5) * r * .35, y1 + tt, (rng() - .5) * r * .35), ab = new V3(0, y0 - tb, 0);
  const lo = y0 - tb, hi = y1 + tt, ly = v => (v.y - lo) / (hi - lo) * 2 - 1;
  const cen = new V3(0, (y0 + y1) / 2, 0), seed = o.seed ?? 1;
  const T = (a, b, c, fab, fbc, fca) => {
    const n = new V3().subVectors(b, a).cross(new V3().subVectors(c, a)), ce = new V3().add(a).add(b).add(c).divideScalar(3).sub(cen);
    if (n.dot(ce) < 0) { [b, c] = [c, b]; [fab, fbc, fca] = [fca, fbc, fab]; }
    B.tri(a.clone().applyMatrix4(m), b.clone().applyMatrix4(m), c.clone().applyMatrix4(m), fab, fbc, fca, dir, ly(a), ly(b), ly(c), seed);
  };
  for (let k = 0; k < 6; k++) {
    const k1 = (k + 1) % 6;
    T(bot[k], bot[k1], top[k1], 1, 1, 0); T(bot[k], top[k1], top[k], 0, 1, 1);
    T(top[k], top[k1], at, 1, 1, 1);
    if (tb > 0) T(bot[k1], bot[k], ab, 1, 1, 1); else T(bot[k1], bot[k], ab, 1, 0, 0);
  }
}
// 碎冰塊（多面體）
function chunk(B, o) {
  const ico = new THREE.IcosahedronGeometry(o.r, o.detail ?? 0), p = ico.attributes.position, rng = mulberry32(o.seed ?? 3);
  const sq = o.squash || new V3(1, 1, 1), m = new THREE.Matrix4().compose(o.pos || new V3(), new THREE.Quaternion().setFromEuler(new THREE.Euler(rng() * 6, rng() * 6, rng() * 6)), sq);
  const key = v => `${v.x.toFixed(4)},${v.y.toFixed(4)},${v.z.toFixed(4)}`, jm = new Map();
  const vs = []; for (let i = 0; i < p.count; i++) { const v = new V3().fromBufferAttribute(p, i), k = key(v); if (!jm.has(k)) jm.set(k, 1 + (o.jit ?? .25) * (rng() * 2 - 1)); vs.push(v.multiplyScalar(jm.get(k)).applyMatrix4(m)); }
  const c = (o.pos || new V3()).clone();
  for (let i = 0; i < vs.length; i += 3) {
    let a = vs[i], b = vs[i + 1], d = vs[i + 2];
    const n = new V3().subVectors(b, a).cross(new V3().subVectors(d, a)), ce = new V3().add(a).add(b).add(d).divideScalar(3).sub(c);
    if (n.dot(ce) < 0) [b, d] = [d, b];
    B.tri(a, b, d, 1, 1, 1, UP, (a.y - c.y) / o.r * .5, (b.y - c.y) / o.r * .5, (d.y - c.y) / o.r * .5, o.seed ?? 3);
  }
  ico.dispose();
}
// 元素物件：一簇天然冰晶（大主晶兩端尖＋根部斜長出 8 根小晶）
function orbGeo(mobile) {
  const B = new GeoB(), rng = mulberry32(17), oy = -0.08;
  crystal(B, { r: 0.115, h: 0.5, tt: 0.22, tb: 0.15, pos: new V3(0, 0.12 + oy, 0), dir: new V3(0.05, 1, 0.03), seed: 3, jit: 0.1 });
  const n = mobile ? 6 : 8;
  for (let i = 0; i < n; i++) {
    const az = i / n * Math.PI * 2 + (rng() - .5) * .6, el = lerp(-0.45, 1.05, (i * 0.618 + rng() * .3) % 1);
    const d = new V3(Math.cos(el) * Math.cos(az), Math.sin(el), Math.cos(el) * Math.sin(az));
    const L = 0.17 + rng() * 0.2, r = 0.03 + rng() * 0.03;
    crystal(B, { r, h: L * 0.62, tt: r * 2.3, tb: r * 1.1, pos: new V3(0, -0.1 + oy, 0).addScaledVector(d, L * 0.42 + 0.06), dir: d, seed: 10 + i, jit: 0.14 });
  }
  return B.build();
}
function shardGeo(seed = 5) { const B = new GeoB(); crystal(B, { r: 0.05, h: 0.16, tt: 0.1, tb: 0.06, seed, jit: 0.2 }); return B.build(); }
function spikeGeo(seed = 9) { const B = new GeoB(); crystal(B, { r: 0.1, h: 0.42, tt: 0.58, flatBase: true, seed, jit: 0.2, taper: 0.8 }); return B.build(); }

// ---------------- 帶狀寒氣絲（沿 3D 曲線，寬度朝鏡頭展開） ----------------
const RIB_VS = `
attribute vec3 aTan; attribute float aS, aU, aW, aA, aId;
varying float vS, vU, vA, vId, vNf;
uniform float uNear;
${NOISE}
void main(){
  vec4 w = modelMatrix * vec4(position, 1.);
  vNf = uNear > 0. ? smoothstep(uNear * .45, uNear, distance(cameraPosition, w.xyz)) : 1.;
  vec3 tw = mat3(modelMatrix) * aTan; float tl = length(tw); tw = tl > 1e-6 ? tw / tl : vec3(1., 0., 0.);
  vec3 V = viewDirW(w.xyz);
  vec3 sd = cross(tw, V); float l = length(sd); sd = l > 1e-4 ? sd / l : vec3(0., 1., 0.);
  float sc = length(modelMatrix[0].xyz);
  w.xyz += sd * aW * sc * aS;
  vS = aS; vU = aU; vA = aA; vId = aId;
  gl_Position = projectionMatrix * viewMatrix * w;
}`;
const RIB_FS = `
uniform float uT, uOp, uFlow, uFreq, uSharp, uAdd, uCross;
uniform vec3 uC1, uC2;
varying float vS, vU, vA, vId, vNf;
${NOISE}
void main(){
  float x = vS; float across = 1. - x * x;
  vec2 q = vec2(vU * uFreq - uT * uFlow, x * uCross + vId * 7.31);
  vec2 w = q + .7 * vec2(n2(q * .6 + 3.1), n2(q * .6 + 9.2));
  float n = n2(w), nb = n2(w * vec2(1.7, 2.3) + 5.);
  float wisp = pow(1. - abs(n * 2. - 1.), uSharp) * .85 + pow(1. - abs(nb * 2. - 1.), uSharp * 1.7) * .55 + .08;
  float a = clamp(wisp * across * vA * uOp * vNf, 0., 1.);
  vec3 c = mix(uC1, uC2, clamp(wisp, 0., 1.));
  if (a < .002) discard;
  gl_FragColor = vec4(c * a, a * (1. - uAdd));
}`;
class Ribbons {
  constructor(nC, nP, o = {}) {
    this.nC = nC; this.nP = nP; const nv = nC * nP * 2;
    this.pts = new Float32Array(nC * nP * 3); this.wa = new Float32Array(nC * nP * 2);
    const g = new THREE.BufferGeometry();
    this.pos = new THREE.BufferAttribute(new Float32Array(nv * 3), 3); this.tan = new THREE.BufferAttribute(new Float32Array(nv * 3), 3);
    this.w = new THREE.BufferAttribute(new Float32Array(nv), 1); this.a = new THREE.BufferAttribute(new Float32Array(nv), 1);
    const s = new Float32Array(nv), u = new Float32Array(nv), id = new Float32Array(nv), idx = [];
    for (let c = 0; c < nC; c++) for (let j = 0; j < nP; j++) { const v = (c * nP + j) * 2; s[v] = -1; s[v + 1] = 1; u[v] = u[v + 1] = j / (nP - 1); id[v] = id[v + 1] = c + (o.idOff ?? 0);
      if (j < nP - 1) idx.push(v, v + 2, v + 1, v + 1, v + 2, v + 3); }
    for (const a of [this.pos, this.tan, this.w, this.a]) a.setUsage(THREE.DynamicDrawUsage);
    g.setAttribute('position', this.pos); g.setAttribute('aTan', this.tan); g.setAttribute('aW', this.w); g.setAttribute('aA', this.a);
    g.setAttribute('aS', new THREE.BufferAttribute(s, 1)); g.setAttribute('aU', new THREE.BufferAttribute(u, 1)); g.setAttribute('aId', new THREE.BufferAttribute(id, 1)); g.setIndex(idx);
    this.closed = !!o.closed;
    this.mat = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 1 }, uFlow: { value: o.flow ?? 1 }, uFreq: { value: o.freq ?? 3 }, uSharp: { value: o.sharp ?? 5 }, uAdd: { value: Math.min(o.add ?? 0.3, 0.2) }, uCross: { value: o.cross ?? 2.2 },
      uC1: { value: new THREE.Color(o.c1 ?? 0x3f78a4) }, uC2: { value: new THREE.Color(o.c2 ?? 0xb4d8ee) }, uNear: { value: 0 } }, vertexShader: RIB_VS, fragmentShader: RIB_FS, ...PREMUL, side: THREE.DoubleSide });
    this.obj = new THREE.Mesh(g, this.mat); this.obj.renderOrder = o.ro ?? 30; this.obj.frustumCulled = false; this.geo = g;
  }
  set(c, j, p, w, a) { const k = c * this.nP + j; this.pts[k * 3] = p.x; this.pts[k * 3 + 1] = p.y; this.pts[k * 3 + 2] = p.z; this.wa[k * 2] = w; this.wa[k * 2 + 1] = a; }
  commit(t) {
    const P = this.pts, nP = this.nP;
    for (let c = 0; c < this.nC; c++) for (let j = 0; j < nP; j++) {
      const k = c * nP + j; let j0 = j - 1, j1 = j + 1;
      if (this.closed) { j0 = (j0 + nP - 1) % (nP - 1); j1 = j1 % (nP - 1); if (j === nP - 1) { j0 = nP - 2; j1 = 1; } } else { j0 = Math.max(0, j0); j1 = Math.min(nP - 1, j1); }
      const a = (c * nP + j0) * 3, b = (c * nP + j1) * 3, tx = P[b] - P[a], ty = P[b + 1] - P[a + 1], tz = P[b + 2] - P[a + 2];
      for (let s = 0; s < 2; s++) { const v = k * 2 + s; this.pos.setXYZ(v, P[k * 3], P[k * 3 + 1], P[k * 3 + 2]); this.tan.setXYZ(v, tx, ty, tz); this.w.setX(v, this.wa[k * 2]); this.a.setX(v, this.wa[k * 2 + 1]); }
    }
    this.pos.needsUpdate = this.tan.needsUpdate = this.w.needsUpdate = this.a.needsUpdate = true;
    this.mat.uniforms.uT.value = t;
  }
  dispose() { this.geo.dispose(); this.mat.dispose(); }
}

// ---------------- 點：冰屑、星芒、雪、霧團 ----------------
const PT_VS = `
attribute float aSz, aA, aK, aSd;
uniform float uVH, uNear;
varying float vA, vK, vSd;
${NOISE}
void main(){
  vec4 mv = modelViewMatrix * vec4(position, 1.);
  float nf = uNear > 0. ? smoothstep(uNear * .45, uNear, length(mv.xyz)) : 1.;
  gl_Position = projectionMatrix * mv;
  float sc = length(modelMatrix[0].xyz);
  float ps = aSz * sc * projectionMatrix[1][1] * uVH * .5;
  if (!isOrthographic) ps /= max(-mv.z, .05);
  gl_PointSize = clamp(ps, 0., 400.);
  vA = aA * smoothstep(.3, 1.5, ps) * nf; vK = aK; vSd = aSd;
}`;
const PT_FS = `
uniform float uT, uOp; uniform vec3 uC, uF1, uF2;
varying float vA, vK, vSd;
${NOISE}
void main(){
  vec2 p = gl_PointCoord * 2. - 1.; float r = length(p);
  float a; vec3 c; float add = 0.;
  if (vK < .5) { a = smoothstep(1., .15, r); a *= a; c = mix(uC, vec3(1.), smoothstep(.6, 0., r)); add = .3; }
  else if (vK < 1.5) { float st = .03 / (abs(p.x * p.y) * 40. + .03) * smoothstep(.7, .1, r) + smoothstep(.2, 0., r);
    a = clamp(st, 0., 1.) * .55; c = vec3(.8, .93, 1.); add = .5; }
  else if (vK < 2.5) { // 霧團
    vec2 q = p * 1.2 + vSd * 13.7 + vec2(0., uT * .12);
    float n = n2(q) * .7 + n2(q * 2.1 + 4.1) * .3;
    // V0.1.27 PX2：低面數冷霧團：邊緣用雜訊切硬、上亮下暗 2 階（一般混色，亮背景也看得到；不再是白色柔霧）
    float fall = clamp(1. - r * r, 0., 1.); float m = fall * .9 + (n - .5) * .5;
    a = smoothstep(.42, .47, m) * .48 + smoothstep(.62, .66, m) * .1; c = mix(uF1, uF2, step(0., -p.y * .8 + (n - .5) * .4)); add = 0.; }
  else { // 小冰片（菱形）
    float ang = vSd * 6.28 + uT * 3.; vec2 e = mat2(cos(ang), -sin(ang), sin(ang), cos(ang)) * p;
    float d = abs(e.x) + abs(e.y) * 2.4; a = smoothstep(1., .8, d); c = mix(vec3(.45, .7, .9), vec3(.95, 1., 1.), smoothstep(.2, -.4, e.y) * .6 + smoothstep(.7, 1., d)); add = .1; }
  a *= vA * uOp; if (a < .003) discard;
  gl_FragColor = vec4(c * a, a * (1. - add));
}`;
const _vp = new THREE.Vector4();
class Pts {
  constructor(n, o = {}) {
    this.n = n; const g = new THREE.BufferGeometry();
    this.pos = new THREE.BufferAttribute(new Float32Array(n * 3), 3); this.sz = new THREE.BufferAttribute(new Float32Array(n), 1);
    this.al = new THREE.BufferAttribute(new Float32Array(n), 1); this.k = new THREE.BufferAttribute(new Float32Array(n), 1); this.sd = new THREE.BufferAttribute(new Float32Array(n), 1);
    for (const a of [this.pos, this.sz, this.al, this.k]) a.setUsage(THREE.DynamicDrawUsage);
    g.setAttribute('position', this.pos); g.setAttribute('aSz', this.sz); g.setAttribute('aA', this.al); g.setAttribute('aK', this.k); g.setAttribute('aSd', this.sd);
    for (let i = 0; i < n; i++) this.sd.setX(i, fract(i * 0.6180339 + 0.13));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 1 }, uVH: { value: 720 }, uC: { value: new THREE.Color(o.c ?? 0xbfe6ff) },
      uF1: { value: new THREE.Color(o.f1 ?? 0x2f5f82) }, uF2: { value: new THREE.Color(o.f2 ?? 0x8fb8d4) }, uNear: { value: 0 } }, vertexShader: PT_VS, fragmentShader: PT_FS, ...PREMUL });
    this.obj = new THREE.Points(g, this.mat); this.obj.renderOrder = o.ro ?? 34; this.obj.frustumCulled = false; this.geo = g;
    const mat = this.mat; this.obj.onBeforeRender = r => { r.getCurrentViewport(_vp); mat.uniforms.uVH.value = _vp.w; };
  }
  set(i, p, size, a, kind = 0) { this.pos.setXYZ(i, p.x, p.y, p.z); this.sz.setX(i, size); this.al.setX(i, a); this.k.setX(i, kind); }
  commit(t) { this.pos.needsUpdate = this.sz.needsUpdate = this.al.needsUpdate = this.k.needsUpdate = true; this.mat.uniforms.uT.value = t; }
  dispose() { this.geo.dispose(); this.mat.dispose(); }
}

// ---------------- 光暈 ----------------
let _glowTex = null;
function glowTex() {
  if (_glowTex) return _glowTex;
  const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d');
  const g = x.createRadialGradient(64, 64, 0, 64, 64, 64); g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.2, 'rgba(255,255,255,0.55)'); g.addColorStop(0.5, 'rgba(255,255,255,0.14)'); g.addColorStop(1, 'rgba(255,255,255,0)');
  x.fillStyle = g; x.fillRect(0, 0, 128, 128); _glowTex = new THREE.CanvasTexture(c); return _glowTex;
}
function glow(col, op, ro) { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex(), color: col, transparent: true, opacity: op, blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false })); s.renderOrder = ro; s.frustumCulled = false; return s; }

// ---------------- 地面霜花圓盤（XZ 平面） ----------------
const DISC_VS = `varying vec2 vP; void main(){ vP = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }`;
const DISC_FS = `
uniform float uT, uOp, uR, uMax, uEdge;
varying vec2 vP;
${NOISE}
void main(){
  float r = length(vP), an = atan(vP.y, vP.x);
  if (r > uR + .08 * uMax) discard;
  vec3 pp = vec3(vP * 2.2 / uMax * 2., 1.7);
  // 樹枝狀霜紋：放射方向的稜線雜訊 + 細分枝
  float n1 = vn(vec3(cos(an), sin(an), 0.) * 11. + vec3(0., 0., r / uMax * 1.6));
  float br = pow(1. - abs(n1 * 2. - 1.), 16.) * smoothstep(.0, .3, r / uMax);
  float n2v = vn(pp * 5.5 + 5.), br2 = pow(1. - abs(n2v * 2. - 1.), 22.) * .7;
  float n3 = vn(pp * 9. + 11.), fine = pow(1. - abs(n3 * 2. - 1.), 9.) * .6;
  float speck = smoothstep(.7, .95, vn(pp * 22.));
  float inner = smoothstep(uR, uR * .2, r);
  float edge = exp(-abs(r - uR) / (.035 * uMax)) * uEdge;
  float a = (br * .55 + br2 * .45 + fine * .35 + speck * .25) * (.35 + .65 * smoothstep(0., .5, inner)) + .1 * inner + edge * .7;
  a *= smoothstep(uR + .06 * uMax, uR - .02 * uMax, r) * uOp;
  a = clamp(a, 0., 1.);
  vec3 c = mix(vec3(.55, .78, .95), vec3(.95, .99, 1.), clamp(br + br2 + edge, 0., 1.));
  if (a < .003) discard;
  gl_FragColor = vec4(c * a, a * .85);
}`;
function frostDisc(maxR, ro, seg) {
  const g = new THREE.CircleGeometry(maxR * 1.1, seg); g.rotateX(-Math.PI / 2);
  // 旋轉後 position.xy 不再是平面座標，改用自訂：重新放回 xz 對應
  const p = g.attributes.position; for (let i = 0; i < p.count; i++) p.setY(i, 0.003);
  const m = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 1 }, uR: { value: 0 }, uMax: { value: maxR }, uEdge: { value: 1 } },
    vertexShader: `varying vec2 vP; void main(){ vP = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }`, fragmentShader: DISC_FS, ...PREMUL, side: THREE.DoubleSide });
  const mesh = new THREE.Mesh(g, m); mesh.renderOrder = ro; mesh.frustumCulled = false; return mesh;
}

// ---------------- 平面霜環（XZ 平面；放射狀霜紋、內緣最亮） ----------------
const RING_FS = `
uniform float uT, uOp, uR, uW;
varying vec2 vP;
${NOISE}
void main(){
  float r = length(vP), an = atan(vP.y, vP.x);
  float x = (r - uR) / uW;   // -1 內緣 → 1 外緣
  if (abs(x) > 1.2) discard;
  vec2 ca = vec2(cos(an), sin(an));
  float st = n2(ca * 18. + vec2(r * 2.5, 0.)), st2 = n2(ca * 45. + 3.);
  float streak = pow(1. - abs(st * 2. - 1.), 4.) * .7 + pow(1. - abs(st2 * 2. - 1.), 6.) * .5;
  float prof = smoothstep(1., -.2, x) * smoothstep(-1., -.55, x);
  float lead = exp(-pow((x + .5) * 3.2, 2.));
  float cl = n2(ca * 6. + vec2(uT * .8, r * 3.));
  float a = (prof * (.25 + .5 * streak + .3 * cl) + lead * .45) * uOp;
  a = clamp(a, 0., 1.);
  vec3 c = mix(vec3(.2, .4, .56), vec3(.7, .86, .96), clamp(streak + lead, 0., 1.) * .8);   // V0.1.27 PX2：霜環改深藍→淡藍（以前近白，亮度洗白）
  if (a < .003) discard;
  gl_FragColor = vec4(c * a, a * .85);
}`;
function frostRing(ro, seg) {
  const g = new THREE.RingGeometry(0.01, 3, seg, 1); g.rotateX(-Math.PI / 2);
  const m = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 1 }, uR: { value: .5 }, uW: { value: .2 } },
    vertexShader: `varying vec2 vP; void main(){ vP = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }`, fragmentShader: RING_FS, ...PREMUL, side: THREE.DoubleSide });
  const mesh = new THREE.Mesh(g, m); mesh.renderOrder = ro; mesh.frustumCulled = false; return mesh;
}

// ---------------- 衝擊波殼（半球，菲涅耳亮邊＋霜紋） ----------------
const SHELL_VS = `varying vec3 vW, vN, vL; ${NOISE} void main(){ vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; vN = normalize(mat3(modelMatrix) * normal); vL = position; gl_Position = projectionMatrix * viewMatrix * w; }`;
const SHELL_FS = `
uniform float uT, uOp, uNear; varying vec3 vW, vN, vL;
${NOISE}
void main(){
  vec3 V = viewDirW(vW); vec3 N = normalize(vN); if (!gl_FrontFacing) N = -N;
  float nf = uNear > 0. ? smoothstep(uNear * .45, uNear, distance(cameraPosition, vW)) : 1.;
  float fr = pow(1. - abs(dot(N, V)), 2.2);
  float n = vn(vL * 7. + vec3(0., -uT * 2., 0.)), st = pow(1. - abs(vn(vec3(atan(vL.z, vL.x) * 5., vL.y * 3. - uT * 3., 1.)) * 2. - 1.), 6.);
  float low = smoothstep(.85, .0, vL.y);
  float a = (fr * .9 + st * .5 * fr + n * .15 + st * .12) * low * uOp * nf;
  a = clamp(a, 0., 1.); vec3 c = mix(vec3(.55, .8, .97), vec3(.95, .99, 1.), fr);
  if (a < .003) discard;
  gl_FragColor = vec4(c * a, a * .7);
}`;
function shell(ro, mobile, hemi = true, near = 0) {
  const g = new THREE.SphereGeometry(1, mobile ? 20 : 32, mobile ? 6 : 10, 0, Math.PI * 2, 0, hemi ? Math.PI / 2 : Math.PI);
  const m = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 1 }, uNear: { value: near } }, vertexShader: SHELL_VS, fragmentShader: SHELL_FS, ...PREMUL, side: THREE.DoubleSide });
  const s = new THREE.Mesh(g, m); s.renderOrder = ro; s.frustumCulled = false; return s;
}

// ---------------- 暗座（V0.1.27 PX2：ref-vfx-sheet 冰欄位底下的深藍切面岩座；一般混色、3 階明暗） ----------------
const DARK_VS = `attribute vec3 aBary; varying vec3 vW, vN, vBary; void main(){ vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; vN = normalize(mat3(modelMatrix) * normal); vBary = aBary; gl_Position = projectionMatrix * viewMatrix * w; }`;
const DARK_FS = `
uniform float uOp, uNear; varying vec3 vW, vN, vBary;
void main(){
  vec3 N = normalize(vN); float d = .5 + .5 * dot(N, normalize(vec3(-.35, .85, .45))); float q = floor(d * 3.) / 2.;
  vec3 c = mix(vec3(.03, .10, .17), vec3(.118, .29, .416), q);
  vec3 eb = vBary / max(fwidth(vBary), vec3(1e-5)); float e = min(min(eb.x, eb.y), eb.z); c += vec3(.22, .42, .58) * (1. - smoothstep(.5, 1.6, e)) * .45;
  float nf = uNear > 0. ? smoothstep(uNear * .45, uNear, distance(cameraPosition, vW)) : 1.;
  float a = .9 * uOp * nf; gl_FragColor = vec4(c * a, a);
}`;
function darkBase(r, seed, ro, squash) {
  const B = new GeoB(); chunk(B, { r, detail: 0, seed, jit: .3, squash }); const g = B.build();
  const m = new THREE.ShaderMaterial({ uniforms: { uOp: { value: 1 }, uNear: { value: 0 } }, vertexShader: DARK_VS, fragmentShader: DARK_FS, ...PREMUL });
  const mesh = new THREE.Mesh(g, m); mesh.renderOrder = ro; mesh.frustumCulled = false; return mesh;
}
// V0.1.27 PX2（S7）：冰晶簇的深藍反轉外殼（背面、放大 8%）：亮背景下冰晶有 #1E4A6A 硬邊輪廓；暗背景是暗色疊暗色，不變亮
function iceHull(geo, ro) {
  const m = new THREE.ShaderMaterial({ uniforms: { uA: { value: .85 } }, vertexShader: `void main(){ gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }`,
    fragmentShader: `uniform float uA; void main(){ gl_FragColor = vec4(vec3(.118, .29, .416) * uA, uA); }`, ...PREMUL, side: THREE.BackSide });
  const h = new THREE.Mesh(geo, m); h.scale.setScalar(1.08); h.renderOrder = ro; h.frustumCulled = false; return h;
}
// 近鏡頭淡出（V0.1.27 PX2）：不用等主程式傳 nearFade，模組自己用「物件的世界縮放」換算：離鏡頭 < 0.6 個區域單位的部分淡掉
// （森林裡元素柱縮放約 7.5 → 4.5 公尺內淡出；鏡頭畫面縮放約 0.5 → 0.3，不影響）；shader 內一律用 cameraPosition／視線距離判斷
const NEAR_K = 0.6, _ws = new V3();
function autoNear(obj, opts) {
  obj.updateWorldMatrix(true, false); obj.getWorldScale(_ws);
  const n = Math.max(opts.nearFade || 0, NEAR_K * _ws.x); if (obj.userData._near === n) return; obj.userData._near = n;
  obj.traverse(o => { const ms = Array.isArray(o.material) ? o.material : o.material ? [o.material] : []; for (const m of ms) if (m.uniforms && m.uniforms.uNear) m.uniforms.uNear.value = n; });
}

// ---------------- 小工具 ----------------
function disposeTree(obj, extra = []) {
  const seen = new Set();
  obj.traverse(o => { if (o.geometry && !seen.has(o.geometry)) { seen.add(o.geometry); o.geometry.dispose(); } const ms = Array.isArray(o.material) ? o.material : o.material ? [o.material] : []; for (const m of ms) if (!seen.has(m)) { seen.add(m); m.dispose(); } });
  for (const e of extra) e && e.dispose && e.dispose();
  obj.removeFromParent();
}
const _q = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _v = new V3(), _v2 = new V3(), _v3 = new V3(), _e = new THREE.Euler();
// 世界方向 → obj 的區域座標
function localDir(obj, dir, out) { obj.getWorldQuaternion(_q2); return out.copy(dir).applyQuaternion(_q2.invert()).normalize(); }
function perpBasis(d, a, b) { a.copy(Math.abs(d.y) < .9 ? UP : X1).cross(d).normalize(); b.crossVectors(d, a).normalize(); }

// =====================================================================
// 1. 元素物件：冰晶簇
// =====================================================================
export function createOrb(opts = {}) {
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const geo = orbGeo(mobile);
  const halo = glow(0x6fb8ff, 0.12, ro - 2); halo.scale.setScalar(1.25); obj.add(halo);   // V0.1.27：光暈縮小變淡（亮背景會洗白）
  const spin = new THREE.Group(); obj.add(spin);
  const ice = makeIce(geo, ro + 2, { mobile, sweep: .6 }); spin.add(ice);
  const seat = darkBase(.15, 61, ro + 1, new V3(1.35, .45, 1.35)); seat.position.y = -.2; spin.add(seat);
  spin.add(iceHull(geo, ro + 1));   // S7：深藍硬邊外殼   // V0.1.27 PX2：深藍暗座（亮背景也讀得出冰晶簇）
  // 寒氣絲：繞著冰晶慢慢下沉
  const nM = mobile ? 3 : 5, mist = new Ribbons(nM, 26, { ro: ro, flow: .35, freq: 2.0, sharp: 3.5, add: .25, cross: 2.0 }); obj.add(mist.obj);
  // 小冰晶繞轉
  const nSh = mobile ? 4 : 7, sg = shardGeo(21), sh = makeShards(sg, nSh, ro + 6, { mobile, frost: .6 }); obj.add(sh.obj);
  // 冰屑＋星芒
  const nD = mobile ? 26 : 50, nS = mobile ? 10 : 22, nP = 0, dust = new Pts(nD + nS + nP, { ro: ro + 9 }); obj.add(dust.obj);
  // 環境（V0.1.27）：往下沉的冷氣細流（細絲）＋少量往下滴的拉長冰霧粒；以前是一大團軟軟的霧，亮背景洗成灰色光暈
  const nFl = mobile ? 5 : 9, flow = new Ribbons(nFl, 22, { ro: ro + 1, flow: .7, freq: 2.6, sharp: 3.6, add: .12, cross: 2.2, idOff: 20, c1: 0x5f9fd2, c2: 0xe6f5ff }); obj.add(flow.obj);
  const nDr = mobile ? 4 : 8, drips = new Ribbons(nDr, 4, { ro: ro + 7, flow: 0, freq: 1, sharp: 1.5, add: .3, cross: 1, idOff: 40, c1: 0x6aa8dc, c2: 0xf0faff }); obj.add(drips.obj);
  // 環境：冰晶表面偶爾冒出的白霜（跟著冰晶一起轉）
  const nFr = mobile ? 5 : 10, frostP = new Pts(nFr * 4, { ro: ro + 8, f1: 0xdbe9f4, f2: 0xffffff }); spin.add(frostP.obj);
  // 飛行拖尾
  const trail = new Ribbons(mobile ? 2 : 4, 24, { ro: ro - 1, flow: 2.6, freq: 2.6, sharp: 4.5, add: .2, cross: 2.4, idOff: 10 }); obj.add(trail.obj);
  const nT = mobile ? 30 : 60, tdust = new Pts(nT, { ro: ro + 8 }); obj.add(tdust.obj);
  const r = mulberry32(99), D = Array.from({ length: nD + nS + nP }, () => [r(), r(), r(), r(), r()]), TS = Array.from({ length: nT }, () => [r(), r(), r(), r()]);
  const M = Array.from({ length: nM }, () => [r(), r(), r()]), SH = Array.from({ length: nSh }, () => [r(), r(), r(), r()]);
  const DR = Array.from({ length: nDr }, () => [r(), r(), r(), r()]), FL = Array.from({ length: nFl }, () => [r(), r(), r()]);
  const gp = geo.attributes.position, gn = geo.attributes.normal;
  const FR = Array.from({ length: nFr }, (_, i) => { const v = i % 3 === 2 ? Math.floor(r() * gp.count) : Math.floor(r() * 72); return { p: new V3().fromBufferAttribute(gp, v), n: new V3().fromBufferAttribute(gn, v), per: 1.8 + r() * 2, off: r() * 5, sz: r(), sp: randDir(r), sp2: randDir(r) }; });
  let fly = 0; const ld = new V3(1, 0, 0), pa = new V3(), pb = new V3(), p = new V3();
  return { obj, update(t, dt = 1 / 60, st = {}) {
    const heat = st.heat ?? .5, live = .85 + .15 * Math.sin(t * 2.3) + .1 * heat;
    fly = clamp(fly + (st.flying ? 1 : -1) * dt * 5, 0, 1);
    if (st.dir) localDir(obj, st.dir, ld);
    spin.rotation.set(.12 * Math.sin(t * .7), t * .45, .08 * Math.sin(t * .9));
    ice.userData.set(1, live); ice.userData.time(t); sh.time(t);
    halo.material.opacity = .1 + .04 * Math.sin(t * 2.3) + .05 * heat;
    // 寒氣絲
    for (let c = 0; c < nM; c++) { const [a0, b0, c0] = M[c], ph = fract(t * .12 + a0);
      for (let j = 0; j < 26; j++) { const u = j / 25, ang = a0 * 6.28 + t * (.35 + .2 * b0) + u * (1.8 + b0), rad = .36 + .16 * u + .06 * Math.sin(u * 7 + t + c);
        p.set(Math.cos(ang) * rad, .25 - c0 * .2 - u * .5 - ph * .25 + .04 * Math.sin(u * 9 + t * 1.3), Math.sin(ang) * rad);
        mist.set(c, j, p, .035 + .06 * Math.sin(u * Math.PI), Math.sin(u * Math.PI) * sstep(0, .25, ph) * sstep(1, .7, ph) * .7 * (1 - fly * .7)); } }
    mist.commit(t);
    // 周圍小碎冰（V0.1.27）：貼著冰晶慢慢長出來 → 剝落、往外飄、邊轉邊縮小消失 → 循環
    for (let i = 0; i < nSh; i++) { const [a, b, c, d] = SH[i], per = 3.2 + 1.6 * b, ph = fract(t / per + a), grow = sstep(0, .3, ph), go = sstep(.3, 1, ph);
      const ang = a * 6.28 + t * (.25 + .2 * b) + go * (.8 + .6 * c), rad = .22 + .1 * c + go * (.45 + .2 * d);
      p.set(Math.cos(ang) * rad, (d - .5) * .45 + .05 * Math.sin(t * 1.3 + i) - go * go * .25, Math.sin(ang) * rad);
      _e.set(a * 6 + go * (2 + 2 * b), c * 6 + go * 3, d * 6); _q.setFromEuler(_e); sh.set(i, p, _q, (.2 + .22 * c) * (.15 + .85 * grow) * (1 - .55 * go), (1 - fly * .5) * .9 * sstep(1, .82, ph)); }
    sh.commit();
    // 冰屑（往下飄、會重來）、星芒
    for (let i = 0; i < nD + nS + nP; i++) { const [a, b, c, d, e] = D[i];
      if (i < nD) { const ph = fract(b + t * (.08 + .06 * c)), ang = a * 6.28 + t * (.2 + .3 * d) * (e > .5 ? 1 : -1), rad = .42 + .32 * c;
        p.set(Math.cos(ang) * rad, .45 - ph * 1.0, Math.sin(ang) * rad); dust.set(i, p, .012 + .018 * d, sstep(0, .2, ph) * sstep(1, .75, ph) * (.6 + .4 * e), e > .7 ? 3 : 0); }
      else if (i < nD + nS) { const ang = a * 6.28 + t * .1 * (e > .5 ? 1 : -1), rad = .3 + .5 * c, tw = Math.pow(Math.max(0, Math.sin(t * (1.6 + 3 * d) + e * 30)), 10);
        p.set(Math.cos(ang) * rad, (b - .55) * 1.1 - .05 * fract(t * .05 + a), Math.sin(ang) * rad); dust.set(i, p, .06 + .08 * d, tw, 1); }
    }
    dust.commit(t);
    // 冷霧團：根部冒出 → 往下沉、往外散、越來越大越淡
    const calm = 1 - fly * .85;
    // 拉長的冷霧粒：從冰晶底下往下滴、越落越長越淡
    for (let i = 0; i < nDr; i++) { const [a, b, c, d] = DR[i], ph = fract(a + t * (.35 + .25 * b)), ang = b * 6.28 + t * .1, rad = .06 + .3 * c + .12 * ph;
      const y = -.2 - .75 * ph * ph - .1 * ph, L = .05 + .14 * ph;
      for (let j = 0; j < 4; j++) { const u = j / 3; p.set(Math.cos(ang) * rad, y + L * u, Math.sin(ang) * rad); drips.set(i, j, p, .006 + .004 * d, (1 - u) * sstep(0, .15, ph) * sstep(1, .6, ph) * .85 * calm); } }
    drips.commit(t);
    // 往下沉的冷氣細流（像乾冰的冷氣從邊緣流下去、到底再慢慢散開）
    for (let c = 0; c < nFl; c++) { const [a0, b0, c0] = FL[c], ph = fract(t * .14 + a0);
      for (let j = 0; j < 22; j++) { const u = j / 21, ang = a0 * 6.28 + c * .7 + u * (.4 + .5 * b0) + t * .08, rad = .08 + .55 * Math.pow(u, 2.2) * (.8 + .4 * c0) + .03 * Math.sin(u * 7 + t + c);
        p.set(Math.cos(ang) * rad, -.08 - .7 * Math.pow(u, .85) - .06 * ph, Math.sin(ang) * rad);
        flow.set(c, j, p, .012 + .05 * u * (.6 + .6 * b0), Math.sin(Math.PI * Math.min(1, u * 1.1)) * sstep(0, .25, ph) * sstep(1, .7, ph) * .75 * calm); } }
    flow.commit(t);
    // 表面白霜：偶爾在冰晶表面冒一小團霜＋一個亮點
    for (let i = 0; i < nFr; i++) { const o = FR[i], ph = fract((t + o.off) / o.per), k = ph * o.per;   // k：這次冒霜後過了幾秒
      const kk = Math.min(k, 1.1), env = k < 1.1 ? sstep(0, .08, k) * (1 - sstep(.35, 1.1, k)) : 0;
      p.copy(o.p).addScaledVector(o.n, .015 + .06 * kk);
      frostP.set(i * 4, p, (.09 + .07 * o.sz) * (1 + 1.4 * kk), env * .95, 2);
      frostP.set(i * 4 + 1, p, .09 + .05 * o.sz, env * (1 - sstep(.1, .45, k)), 1);
      _v.copy(o.p).addScaledVector(o.n, .02).addScaledVector(o.sp, .1 * kk); _v.y -= .06 * kk * kk; frostP.set(i * 4 + 2, _v, .018, env, 0);
      _v.copy(o.p).addScaledVector(o.n, .02).addScaledVector(o.sp2, .08 * kk); _v.y -= .06 * kk * kk; frostP.set(i * 4 + 3, _v, .014, env, 3); }
    frostP.commit(t);
    // 拖尾：往 -dir（區域座標）
    trail.obj.visible = tdust.obj.visible = fly > .01;
    if (fly > .01) { perpBasis(ld, pa, pb);
      for (let c = 0; c < trail.nC; c++) for (let j = 0; j < 24; j++) { const u = j / 23, L = 2.3 * u, wob = .12 * u;
        p.copy(ld).multiplyScalar(-L - .1).addScaledVector(pa, Math.sin(u * 5 + t * 6 + c * 2) * wob * (c % 2 ? 1 : -1) + (c - 1.5) * .06 * u).addScaledVector(pb, Math.cos(u * 4 + t * 5 + c) * wob);
        trail.set(c, j, p, (.14 + .32 * u) * (c === 0 ? 1.2 : .7), fly * sstep(0, .08, u) * Math.pow(1 - u, 1.4) * (c === 0 ? .9 : .7)); }
      trail.commit(t);
      for (let i = 0; i < nT; i++) { const [a, b, c, d] = TS[i], ph = fract(a + t * (1.4 + c)), L = .15 + ph * 2.2, rad = (.08 + .35 * ph) * b, ang = d * 6.28 + ph * 3;
        p.copy(ld).multiplyScalar(-L).addScaledVector(pa, Math.cos(ang) * rad).addScaledVector(pb, Math.sin(ang) * rad);
        tdust.set(i, p, .015 + .025 * c, fly * (1 - ph) * (.7 + .3 * d), i % 5 === 0 ? 1 : i % 3 === 0 ? 3 : 0); if (i % 5 === 0) tdust.sz.setX(i, .1); }
      tdust.commit(t); }
    return true;
  }, dispose() { disposeTree(obj, [mist, dust, trail, tdust, drips, flow, frostP, sg]); geo.dispose(); } };
}

// =====================================================================
// 2. 子彈：細長冰錐（往 dir 飛，後面拖冰霧和冰屑）
// =====================================================================
export function createBolt(opts = {}) {
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const body = new THREE.Group(); obj.add(body);   // 區域 +X ＝ 飛行方向
  const B = new GeoB();
  crystal(B, { r: 0.068, h: 0.52, tt: 0.46, tb: 0.12, pos: new V3(0.0, 0, 0), dir: X1, seed: 41, jit: .1, taper: .88 });
  crystal(B, { r: 0.03, h: 0.16, tt: 0.1, tb: 0.04, pos: new V3(-0.2, 0.035, 0.01), dir: new V3(-1, .16, .05), seed: 42 });
  crystal(B, { r: 0.026, h: 0.12, tt: 0.09, tb: 0.03, pos: new V3(-0.24, -0.03, -0.02), dir: new V3(-1, -.14, -.12), seed: 43 });
  const geo = B.build();
  const roll = new THREE.Group(); body.add(roll);
  const ice = makeIce(geo, ro + 3, { mobile, frost: .7, sweep: .8 }); roll.add(ice);
  const tip = glow(0xbfe8ff, .5, ro + 8); tip.scale.setScalar(.35); tip.position.set(.66, 0, 0); body.add(tip);
  const nC = mobile ? 2 : 4, mist = new Ribbons(nC, 28, { ro, flow: 4, freq: 2.2, sharp: 4.5, add: .2, cross: 2.6 }); body.add(mist.obj);
  const spir = new Ribbons(2, 40, { ro: ro + 1, flow: 6, freq: 5, sharp: 6, add: .5, cross: 1.5, idOff: 5, c1: 0xa8d8ff }); body.add(spir.obj);
  // V0.1.27：淡藍細線（一般混色），亮背景也看得到拖尾的方向
  const nL = mobile ? 3 : 6, lines = new Ribbons(nL, 20, { ro: ro + 2, flow: 5, freq: 3, sharp: 2.2, add: 0, cross: 1, idOff: 60, c1: 0x3f86c4, c2: 0x9fd2f4 }); body.add(lines.obj);
  const nT = mobile ? 40 : 90, pts = new Pts(nT, { ro: ro + 9 }); body.add(pts.obj);
  const rr = mulberry32(7), TS = Array.from({ length: nT }, () => [rr(), rr(), rr(), rr()]), LN = Array.from({ length: nL }, () => [rr(), rr(), rr()]);
  const d = new V3(1, 0, 0), p = new V3();
  if (opts.dir) d.copy(opts.dir);
  const Lt = 2.4;
  return { obj, update(t, dt = 1 / 60, st = {}) {
    if (st.dir) localDir(obj, st.dir, d); else if (opts.dir) localDir(obj, opts.dir, d);
    body.quaternion.setFromUnitVectors(X1, d);
    roll.rotation.x = t * 5;
    tip.material.opacity = .3 + .1 * Math.sin(t * 30); ice.userData.set(1, .55); ice.userData.time(t * 2);
    for (let c = 0; c < nL; c++) { const [a0, b0, c0] = LN[c], ang = a0 * 6.28 + t * (2 + 2 * b0), rad0 = .03 + .07 * c0, L = 1.3 + 1.1 * b0;
      for (let j = 0; j < 20; j++) { const u = j / 19, rad = rad0 + .1 * u * c0; p.set(-.15 - u * L, Math.cos(ang + u * 2) * rad, Math.sin(ang + u * 2) * rad);
        lines.set(c, j, p, .0045 + .002 * (1 - u), sstep(0, .06, u) * Math.pow(1 - u, 1.2) * .8); } }
    lines.commit(t);
    for (let c = 0; c < nC; c++) for (let j = 0; j < 28; j++) { const u = j / 27, x = -.12 - u * Lt, wob = .05 * u + .02;
      p.set(x, Math.sin(u * 6 + t * 9 + c * 2.1) * wob + (c - 1.5) * .025 * u, Math.cos(u * 5 + t * 8 + c * 1.3) * wob);
      mist.set(c, j, p, (.05 + .36 * Math.pow(u, .8)) * (c === 0 ? 1.15 : .75), sstep(0, .06, u) * Math.pow(1 - u, 1.3) * (c === 0 ? .95 : .7)); }
    mist.commit(t);
    for (let c = 0; c < 2; c++) for (let j = 0; j < 40; j++) { const u = j / 39, x = -.05 - u * 1.5, ang = u * 16 - t * 14 + c * Math.PI, rad = .04 + .16 * u;
      p.set(x, Math.cos(ang) * rad, Math.sin(ang) * rad); spir.set(c, j, p, .008 + .012 * u, sstep(0, .05, u) * Math.pow(1 - u, 1.5) * .9); }
    spir.commit(t);
    for (let i = 0; i < nT; i++) { const [a, b, c, e] = TS[i], ph = fract(a + t * (1.8 + 1.4 * c)), x = -.1 - ph * Lt * (.6 + .4 * b), rad = (.02 + .3 * ph) * Math.sqrt(b), ang = e * 6.28 + ph * 2;
      p.set(x, Math.cos(ang) * rad, Math.sin(ang) * rad);
      const k = i % 5 === 4 ? 2 : i % 7 === 0 ? 1 : i % 3 === 0 ? 3 : 0; pts.set(i, p, k === 2 ? .2 + .35 * ph : k === 1 ? .08 : k === 3 ? .03 + .02 * c : .012 + .016 * c, (1 - ph) * (k === 2 ? .18 * sstep(0, .15, ph) : .6 + .4 * e), k); }
    pts.commit(t);
    return true;
  }, dispose() { disposeTree(obj, [mist, spir, pts, lines]); } };
}

// =====================================================================
// 3. 命中爆炸（約 0.5 秒）：冰晶碎片四散、白霜霧、霜環
// =====================================================================
export function createExplosion(opts = {}) {
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 0.55;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 123);
  const fl = glow(0xd8f2ff, .8, ro + 12); obj.add(fl);
  const fl2 = glow(0x3f86c4, .25, ro - 1); obj.add(fl2);
  // 碎冰晶
  const nS = mobile ? 14 : 26, sg = shardGeo(77), sh = makeShards(sg, nS, ro + 4, { mobile }); obj.add(sh.obj); sh.mats.forEach(m => m.uniforms.uGlow.value = .7);
  const S = Array.from({ length: nS }, () => { const d = randDir(r); d.y = Math.abs(d.y) * .8 + .1; d.normalize(); return { d, v: 2.2 + r() * 2.6, s: .5 + r() * 1.1, ax: randDir(r), w: 6 + r() * 14, q0: new THREE.Quaternion().setFromUnitVectors(UP, d) }; });
  // 中心爆開的冰晶花（一瞬間長出來再碎掉）
  const B = new GeoB(); for (let i = 0; i < (mobile ? 6 : 9); i++) { const d = randDir(r); d.y = Math.abs(d.y) + .15; d.normalize(); crystal(B, { r: .045 + r() * .03, h: .18 + r() * .14, tt: .12, tb: .04, pos: d.clone().multiplyScalar(.14), dir: d, seed: 200 + i }); }
  const bloomGeo = B.build(), bloom = makeIce(bloomGeo, ro + 3, { mobile, prepass: false }); obj.add(bloom);
  // 白霜霧團
  const nF = mobile ? 10 : 22, nSp = mobile ? 30 : 60, pts = new Pts(nF + nSp, { ro: ro + 2 }); obj.add(pts.obj);   // V0.1.27 PX2：冷霧改預設的深藍 2 階（以前白霧）
  const F = Array.from({ length: nF + nSp }, (_, i) => { const d = randDir(r); if (i < nF) d.y = d.y * .5 + .15; return { d: d.normalize(), a: r(), b: r(), c: r() }; });
  // 放射冰霜細絲＋霜環
  const nR = mobile ? 10 : 20, rays = new Ribbons(nR, 8, { ro: ro + 6, flow: 0, freq: 1.5, sharp: 3, add: .55, cross: 1.2, c1: 0xbfe6ff }); obj.add(rays.obj);
  const RD = Array.from({ length: nR }, () => ({ d: randDir(r), l: .12 + r() * .25, v: .8 + r() * .7 }));
  const ring = frostRing(ro + 1, mobile ? 48 : 96); obj.add(ring);
  const p = new V3(), q = new THREE.Quaternion();
  return { obj, update(t) {
    const k = t / dur; autoNear(obj, opts);
    fl.scale.setScalar(.4 + .7 * easeOut(k * 3)); fl.material.opacity = .8 * Math.pow(1 - clamp(k * 4, 0, 1), 2);   // 白閃 ≤ 0.1 秒、半徑小
    fl2.scale.setScalar(.8 + .5 * easeOut(k * 2)); fl2.material.opacity = .22 * (1 - clamp(k * 1.6, 0, 1));
    const bs = easeOut(k * 8) * (1 - sstep(.18, .4, k) * .3); bloom.scale.setScalar(Math.max(bs, 1e-3)); bloom.userData.set(1 - sstep(.15, .38, k), 1.3);
    for (let i = 0; i < nS; i++) { const o = S[i], kk = 4, dist = o.v / kk * (1 - Math.exp(-kk * t));
      p.copy(o.d).multiplyScalar(.1 + dist); p.y -= 2.2 * t * t;
      _q.setFromAxisAngle(o.ax, o.w * t); q.copy(_q).multiply(o.q0);
      sh.set(i, p, q, o.s * (1 - sstep(.65, 1, k) * .8), 1 - sstep(.7, 1, k)); }
    sh.commit();
    for (let i = 0; i < nF + nSp; i++) { const o = F[i];
      if (i < nF) { const e = easeOut(k * 1.6); p.copy(o.d).multiplyScalar((.1 + .55 * e) * (.6 + .5 * o.a)); p.x *= 1 + .6 * k; p.z *= 1 + .6 * k; p.y -= .35 * k * k + .1 * k;   // 冷霧往下沉、往外攤
        pts.set(i, p, (.18 + .26 * e) * (.7 + .5 * o.b), (1 - sstep(.45, 1.05, k)) * sstep(0, .06, k) * .85, 2); }
      else { const e = easeOut(k * 1.3); p.copy(o.d).multiplyScalar((.15 + 1.25 * e) * (.5 + .6 * o.a)); p.y -= .4 * k * k;
        const kind = i % 4 === 0 ? 1 : i % 3 === 0 ? 3 : 0; pts.set(i, p, kind === 1 ? .1 + .06 * o.b : kind === 3 ? .035 : .015 + .015 * o.b, (1 - sstep(.5, 1, k)) * (kind === 1 ? Math.abs(Math.sin(t * 40 + i)) : 1), kind); } }
    pts.commit(t);
    for (let c = 0; c < nR; c++) { const o = RD[c], e = easeOut(k * 2.2) * o.v;
      for (let j = 0; j < 8; j++) { const u = j / 7; p.copy(o.d).multiplyScalar(.12 + e * (.35 + o.l * u)); rays.set(c, j, p, .01 + .008 * (1 - u), Math.sin(u * Math.PI) * (1 - sstep(.2, .6, k)) * .7); } }
    rays.commit(t);
    { const u = ring.material.uniforms; u.uR.value = .2 + 1.0 * easeOut(k * 1.4); u.uW.value = .12 + .3 * k; u.uOp.value = (1 - sstep(.3, 1, k)) * sstep(0, .05, k); u.uT.value = t; }
    ring.position.y = -.05;
    return t < dur + .05;
  }, dispose() { disposeTree(obj, [pts, rays, sg]); } };
}

// =====================================================================
// 4. 大範圍爆發（約 1 秒）：地面一圈圈冒冰刺的冰霜衝擊波＋3D 衝擊殼
// =====================================================================
export function createNova(opts = {}) {
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 1.0, R = 2.2;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 321);
  const disc = frostDisc(R, ro, mobile ? 48 : 96); obj.add(disc); disc.traverse(o => o.layers.set(31));   /* 不畫地面的霜（招式不影響地表） */
  const sh3 = shell(ro + 1, mobile, true, opts.nearFade ?? 0); obj.add(sh3);
  const fl = glow(0xd8f2ff, .7, ro + 12); fl.position.y = .3; obj.add(fl);
  // 冰刺：4 圈
  const rings = mobile ? [[.45, 7], [.95, 11], [1.5, 14], [2.0, 16]] : [[.45, 9], [.95, 15], [1.45, 21], [1.95, 27]];
  const SP = []; for (const [rad, n] of rings) for (let i = 0; i < n; i++) { const a = (i + r() * .6) / n * Math.PI * 2, rr = rad + (r() - .5) * .22;
    SP.push({ pos: new V3(Math.cos(a) * rr, 0, Math.sin(a) * rr), a, rr, h: (1.35 - rr * .4) * (.55 + .75 * r()), w: .5 + r() * .45, tilt: .15 + r() * .45, tw: r() * 6, side: (r() - .5) * .5 }); }
  const sg = spikeGeo(51), spikes = makeShards(sg, SP.length, ro + 4, { mobile, frost: 1.1, near: opts.nearFade ?? 0 }); obj.add(spikes.obj); spikes.mats.forEach(m => m.uniforms.uGlow.value = .55);   // nearFade（世界單位，例：森林 2）＝離鏡頭這麼近開始淡出
  // 碎冰屑、霧
  const nF = mobile ? 14 : 28, nD = mobile ? 60 : 120, pts = new Pts(nF + nD, { ro: ro + 8 }); obj.add(pts.obj);
  const F = Array.from({ length: nF + nD }, () => [r(), r(), r(), r()]);
  const wave = new Ribbons(1, 65, { ro: ro + 2, closed: true, flow: 1.2, freq: 22, sharp: 3, add: .3, cross: 2.2 }); obj.add(wave.obj);
  const p = new V3(), sv = new V3(), q = new THREE.Quaternion();
  const front = t => R * 1.05 * easeOut(t / .6);
  return { obj, update(t) {
    const k = t / dur, rf = front(t), fade = 1 - sstep(.7, 1, k); autoNear(obj, opts);
    disc.material.uniforms.uR.value = rf; disc.material.uniforms.uOp.value = fade; disc.material.uniforms.uEdge.value = 1 - sstep(.45, .75, k); disc.material.uniforms.uT.value = t;
    sh3.scale.set(rf, rf * .42, rf); sh3.material.uniforms.uOp.value = (1 - sstep(.2, .75, k)); sh3.material.uniforms.uT.value = t;
    fl.scale.setScalar(.8 + 1.0 * easeOut(k * 4)); fl.material.opacity = .7 * Math.pow(1 - clamp(k * 5, 0, 1), 2);
    SP.forEach((o, i) => { const t0 = (o.rr / (R * 1.05)); const ta = .6 * (1 - Math.cbrt(1 - t0)); // 波前抵達的時間
      const e = t - ta; let g = 0; if (e > 0) g = e < .12 ? easeOut(e / .12) * 1.12 : 1.12 - .12 * sstep(.12, .22, e);
      const down = sstep(.92 * dur - ta * .3 - .25, dur, t);
      const hh = o.h * g * (1 - down * .9);
      _e.set(0, 0, 0); q.setFromAxisAngle(new V3(-Math.sin(o.a), 0, Math.cos(o.a)), -o.tilt).multiply(_q.setFromAxisAngle(UP, o.tw)).multiply(_q2.setFromAxisAngle(X1, o.side * .4));
      sv.set(o.w * (.6 + .4 * Math.min(g, 1)), Math.max(hh, 1e-3), o.w * (.6 + .4 * Math.min(g, 1)));
      spikes.setS(i, o.pos, q, sv, e > 0 ? 1 - down : 0); });
    spikes.commit(); spikes.time(t);
    for (let c = 0; c < 1; c++) for (let j = 0; j < 65; j++) { const a = j / 64 * Math.PI * 2; p.set(Math.cos(a) * rf, .12 + .05 * Math.sin(a * 7 + t * 5), Math.sin(a) * rf); wave.set(c, j, p, .16 + .1 * k, 1 - sstep(.35, .8, k)); }
    wave.commit(t);
    for (let i = 0; i < nF + nD; i++) { const [a, b, c, d] = F[i], ang = a * 6.28;
      if (i < nF) { const rr = rf * (.75 + .3 * b); p.set(Math.cos(ang) * rr, .15 + .25 * c * k, Math.sin(ang) * rr); pts.set(i, p, (.3 + .3 * c) * (.7 + .6 * k), (1 - sstep(.45, 1, k)) * sstep(0, .1, k) * .75, 2); }
      else { const ta = .6 * (1 - Math.cbrt(1 - b * .95)), e = Math.max(0, t - ta), rr = b * R + e * (.6 + c), y = e * (2.4 + 2 * d) - 4.5 * e * e;
        p.set(Math.cos(ang) * rr, Math.max(y, 0), Math.sin(ang) * rr); const kind = i % 5 === 0 ? 1 : i % 2 ? 3 : 0;
        pts.set(i, p, kind === 1 ? .12 : kind === 3 ? .04 + .03 * d : .02 + .02 * d, e > 0 ? (1 - sstep(.55, 1, k)) * (y > -.05 ? 1 : 0) : 0, kind); } }
    pts.commit(t);
    return t < dur + .05;
  }, dispose() { disposeTree(obj, [pts, wave, sg]); } };
}

// =====================================================================
// 5. 元素柱（2 秒，高約 3）：地面刺出的巨大冰晶柱群
// =====================================================================
export function createPillar(opts = {}) {
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 2.0;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 555);
  // 每根晶柱各自一個網格（各自長高）；用同一份材質
  const defs = [{ r: .3, h: 2.35, tt: .65, x: 0, z: 0, tilt: 0 }];
  const nC = mobile ? 8 : 14;
  for (let i = 1; i < nC; i++) { const outer = i > (nC - 1) * .45, a = i * 2.39996 + r() * .3, d = outer ? .55 + r() * .3 : .22 + r() * .18, hh = outer ? .7 + r() * .7 : 1.5 + r() * .8;
    const rad = outer ? .1 + r() * .08 : .16 + r() * .09;
    defs.push({ r: rad, h: hh, tt: rad * (1.8 + r()), x: Math.cos(a) * d, z: Math.sin(a) * d, tilt: (outer ? .45 + r() * .35 : .12 + r() * .18), a }); }
  const crys = defs.map((o, i) => { const B = new GeoB(); crystal(B, { r: o.r, h: o.h, tt: o.tt, flatBase: true, seed: 600 + i, jit: .12, taper: .92 }); const g = B.build();
    const m = makeIce(g, ro + 4 + (i % 3) * 3, { mobile, ns: .55, frost: 1.1, near: opts.nearFade ?? 0 }); m.position.set(o.x, -.05, o.z);
    if (o.tilt) m.quaternion.setFromAxisAngle(new V3(-Math.sin(o.a), 0, Math.cos(o.a)), -o.tilt);
    m.userData.base = m.quaternion.clone(); m.userData.geo = g; obj.add(m); return m; });
  const disc = frostDisc(1.6, ro, mobile ? 40 : 80); obj.add(disc); disc.traverse(o => o.layers.set(31));
  // 底部碎冰塊
  const nK = mobile ? 10 : 20, nBr = mobile ? 12 : 26, sg = shardGeo(88), sh = makeShards(sg, nK + nBr, ro + 14, { mobile }); obj.add(sh.obj);
  // 最後碎裂：從晶柱各高度往外飛的碎冰
  const BR = Array.from({ length: nBr }, () => { const a = r() * 6.28, y = .2 + r() * 2.6; return { p0: new V3(Math.cos(a) * .25, y, Math.sin(a) * .25), d: new V3(Math.cos(a), .3 + r() * .5, Math.sin(a)).normalize(), v: 2 + r() * 3, s: .8 + r() * 1.4, ax: randDir(r), w: 6 + r() * 10 }; });
  const K = Array.from({ length: nK }, () => { const a = r() * 6.28; return { a, d: .45 + r() * .7, v: 1.5 + r() * 2.5, s: .6 + r() * 1.2, ax: randDir(r), w: 4 + r() * 8, rest: r() < .5 }; });
  // 寒氣：底部滾動的霧、往上爬的寒氣絲、冰屑星芒
  const nF = mobile ? 10 : 22, nD = mobile ? 50 : 110, pts = new Pts(nF + nD, { ro: ro + 18 }); obj.add(pts.obj);
  const F = Array.from({ length: nF + nD }, () => [r(), r(), r(), r()]);
  const nW = mobile ? 3 : 6, wisps = new Ribbons(nW, 30, { ro: ro + 17, flow: .6, freq: 3, sharp: 5, add: .3, cross: 2.4 }); obj.add(wisps.obj);
  const W = Array.from({ length: nW }, () => [r(), r(), r()]);
  const fl = glow(0xa8dcff, .45, ro + 20); fl.position.y = .3; obj.add(fl);
  const seat = darkBase(.75, 71, ro + 3, new V3(1.25, .38, 1.25)); seat.position.y = .02; obj.add(seat);   // V0.1.27 PX2：深藍切面暗座
  const p = new V3(), q = new THREE.Quaternion();
  return { obj, update(t) {
    const end = sstep(dur - .45, dur, t); autoNear(obj, opts);
    seat.scale.setScalar(Math.max(1e-3, easeOut(t / .25))); seat.material.uniforms.uOp.value = 1 - end; seat.position.y = .02 - end * .3;
    crys.forEach((m, i) => { const t0 = i === 0 ? 0 : .03 + (i % 5) * .035, e = t - t0; let g = 0;
      if (e > 0) g = e < .22 ? easeOut(e / .22) * 1.06 : 1.06 - .06 * sstep(.22, .4, e);
      m.scale.set(.8 + .2 * Math.min(g, 1), Math.max(g, 1e-3), .8 + .2 * Math.min(g, 1));
      m.position.y = -.05 - end * .4;
      m.userData.set((e > 0 ? 1 : 0) * (1 - end), 1 + .4 * Math.exp(-e * 6) + .1 * Math.sin(t * 3 + i)); });
    disc.material.uniforms.uR.value = 1.6 * easeOut(t / .35); disc.material.uniforms.uOp.value = 1 - end; disc.material.uniforms.uEdge.value = 1 - sstep(.3, .6, t);
    fl.scale.setScalar(1 + 1.2 * easeOut(t * 4)); fl.material.opacity = Math.pow(1 - clamp(t * 6, 0, 1), 2) * .45;
    K.forEach((o, i) => { const tt = Math.min(t, o.rest ? .55 : 1.2); const dist = o.d + o.v * .35 * (1 - Math.exp(-3 * tt)); let y = o.v * tt - 4.9 * tt * tt * .9; y = Math.max(y, 0) + .03;
      p.set(Math.cos(o.a) * dist, y, Math.sin(o.a) * dist); q.setFromAxisAngle(o.ax, o.w * tt);
      sh.set(i, p, q, o.s, (1 - end) * sstep(0, .03, t)); });
    BR.forEach((o, i) => { const e = t - (dur - .45); if (e <= 0) { sh.set(nK + i, o.p0, q, 1e-4, 0); return; }
      p.copy(o.d).multiplyScalar(o.v * e).add(o.p0); p.y -= 4.9 * e * e; q.setFromAxisAngle(o.ax, o.w * e); sh.set(nK + i, p, q, o.s * (1 - sstep(.25, .45, e)), 1 - sstep(.3, .45, e)); });
    sh.commit();
    for (let c = 0; c < nW; c++) { const [a, b, cc] = W[c], ph = fract(t * .35 + a);
      for (let j = 0; j < 30; j++) { const u = j / 29, ang = a * 6.28 + u * (2.2 + b) + t * .8, rad = .55 + .3 * cc - u * .25;
        p.set(Math.cos(ang) * rad, u * 2.6 * (.6 + .4 * b) + ph * .4, Math.sin(ang) * rad);
        wisps.set(c, j, p, .05 + .06 * Math.sin(u * Math.PI), Math.sin(u * Math.PI) * sstep(0, .3, ph) * sstep(1, .7, ph) * .8 * sstep(.15, .5, t) * (1 - end)); } }
    wisps.commit(t);
    for (let i = 0; i < nF + nD; i++) { const [a, b, c, d] = F[i], ang = a * 6.28;
      if (i < nF) { const e = easeOut((t - .05) / .6), rr = (.5 + .9 * b) * (.5 + .5 * e) + .12 * t; p.set(Math.cos(ang + t * .15) * rr, .06 + .14 * c * (1 - e * .6), Math.sin(ang + t * .15) * rr);   // 冷霧貼地往外攤
        pts.set(i, p, (.28 + .28 * c) * (.6 + .5 * e), sstep(.02, .2, t) * (1 - end) * .8, 2); }
      else { const ph = fract(b + t * (.25 + .3 * c)), rr = .35 + .7 * d, y = ph * 3.2; p.set(Math.cos(ang + ph) * rr, y, Math.sin(ang + ph) * rr);
        const kind = i % 6 === 0 ? 1 : i % 3 === 0 ? 3 : 0; pts.set(i, p, kind === 1 ? .14 : kind === 3 ? .045 : .02 + .02 * c, Math.sin(ph * Math.PI) * sstep(.1, .4, t) * (1 - end) * (kind === 1 ? Math.pow(Math.abs(Math.sin(t * 3 + i)), 4) : .9), kind); } }
    pts.commit(t);
    return t < dur;
  }, dispose() { crys.forEach(m => m.userData.geo.dispose()); disposeTree(obj, [pts, wisps, sg]); } };
}

// =====================================================================
// 6. 漩渦（2.8 秒）：冰晶碎片和雪捲向中心，凍結成冰球，最後炸碎
//    漩渦面朝區域 +Z（正面看是圓盤，往 -Z 凹成漏斗）
// =====================================================================
const VTX_VS = `varying vec2 vP; varying vec3 vW, vN; void main(){ vP = position.xy; vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; vN = normalize(mat3(modelMatrix) * normal); gl_Position = projectionMatrix * viewMatrix * w; }`;
const VTX_FS = `
uniform float uT, uOp, uB;
varying vec2 vP; varying vec3 vW, vN;
${NOISE}
void main(){
  float r = length(vP), an = atan(vP.y, vP.x);
  float sp = an + log(max(r, .02)) * 2.6 + uT * (2.2 + 1.5 * uB);   // 對數螺旋
  float s1 = sin(sp * 3.) * .5 + .5;
  vec2 q = vec2(sp * 1.4, r * 3.);
  float n = n2(vec2(sp * 2.2 / 6.2832 * 6., r * 6.) ), nb = n2(vec2(cos(sp), sin(sp)) * 3. + r * 9.);
  float band = pow(s1, 3.) * (.55 + .6 * n);
  float fil = pow(1. - abs(sin(sp * 9. + n * 3.)), 10.) * .6 * smoothstep(.2, .7, s1);
  float outer = smoothstep(1., .65, r), inner = smoothstep(.0, .25, r);
  float a = (band * .7 + fil + .05) * outer * (.5 + .5 * inner) * uOp;
  float core = exp(-r * 7.) * (.15 + .6 * uB);
  vec3 c = mix(vec3(.5, .72, .9), vec3(.95, .99, 1.), clamp(band + fil, 0., 1.));
  a = clamp(a, 0., 1.);
  vec3 col = c * a + vec3(.45, .85, 1.) * core * uOp;
  if (a + core < .003) discard;
  gl_FragColor = vec4(col, a * .9);
}`;
export function createVortex(opts = {}) {
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 2.8, Rv = 1.6;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 777);
  // 漏斗面：極座標網格，中心往後凹
  const nr = mobile ? 9 : 12, na = mobile ? 36 : 56, P = [], I = [];
  for (let i = 0; i <= nr; i++) for (let j = 0; j <= na; j++) { const rr = Math.pow(i / nr, 1.3) * Rv, a = j / na * Math.PI * 2; P.push(Math.cos(a) * rr, Math.sin(a) * rr, -.7 * Math.pow(1 - rr / Rv, 2.5)); }
  for (let i = 0; i < nr; i++) for (let j = 0; j < na; j++) { const a = i * (na + 1) + j, b = a + na + 1; I.push(a, b, a + 1, a + 1, b, b + 1); }
  const fg = new THREE.BufferGeometry(); fg.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); fg.setIndex(I); fg.computeVertexNormals();
  const fm = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 0 }, uB: { value: 0 } }, vertexShader: VTX_VS, fragmentShader: VTX_FS, ...PREMUL, side: THREE.DoubleSide });
  const funnel = new THREE.Mesh(fg, fm); funnel.renderOrder = ro; funnel.frustumCulled = false; funnel.scale.setScalar(1 / Rv * 1.6); obj.add(funnel);
  // 第二層（前面一點、轉得較快，看得出層次）
  const fm2 = fm.clone(); fm2.uniforms = THREE.UniformsUtils.clone(fm.uniforms); const funnel2 = new THREE.Mesh(fg, fm2); funnel2.renderOrder = ro + 1; funnel2.position.z = .18; funnel2.scale.set(.78, .78, .6); funnel2.rotation.z = 1.3; funnel2.frustumCulled = false; obj.add(funnel2);
  // 螺旋寒氣絲（3D：一邊轉一邊往中心、往後）
  const nA = mobile ? 4 : 7, arms = new Ribbons(nA, 40, { ro: ro + 2, flow: 2.2, freq: 4, sharp: 5, add: .35, cross: 2.2 }); obj.add(arms.obj);
  const A = Array.from({ length: nA }, () => [r(), r(), r()]);
  // 碎冰晶、雪
  const nS = mobile ? 16 : 34, sg = shardGeo(31), sh = makeShards(sg, nS, ro + 5, { mobile }); obj.add(sh.obj);
  const S = Array.from({ length: nS }, () => ({ a: r(), b: r(), c: r(), ax: randDir(r) }));
  const nP = mobile ? 120 : 260, pts = new Pts(nP, { ro: ro + 9 }); obj.add(pts.obj);
  const PP = Array.from({ length: nP }, () => [r(), r(), r(), r()]);
  // 中心凍結成的冰球
  const B = new GeoB(); chunk(B, { r: .3, detail: 1, seed: 9, jit: .14 }); for (let i = 0; i < (mobile ? 6 : 10); i++) { const d = randDir(r); crystal(B, { r: .05 + r() * .03, h: .16 + r() * .1, tt: .12, tb: .03, pos: d.clone().multiplyScalar(.26), dir: d, seed: 300 + i }); }
  const ballGeo = B.build(), ball = makeIce(ballGeo, ro + 12, { mobile, frost: 1.2 }); obj.add(ball);
  const core = glow(0x9ad8ff, 0, ro + 15); obj.add(core);
  const boom = createExplosion({ mobile, scale: 1.5, renderOrder: ro + 16, seed: 991, dur: .5 }); boom.obj.visible = false; obj.add(boom.obj);
  const tB = dur - .45, p = new V3(), q = new THREE.Quaternion();
  const spiralPos = (ph, a0, out) => { // ph 0→1：從外圈捲到中心
    const rr = Rv * Math.pow(1 - ph, 1.35) + .04, ang = a0 * 6.28 + ph * 9 + 2.6 * Math.log(1 / (rr + .05));
    return out.set(Math.cos(ang) * rr, Math.sin(ang) * rr, -.7 * Math.pow(Math.max(0, 1 - rr / Rv), 2.5) + .1); };
  return { obj, update(t) {
    const inA = sstep(0, .35, t), collapse = sstep(tB - .5, tB, t), bright = sstep(.2, tB, t), after = t > tB; autoNear(obj, opts);
    fm.uniforms.uT.value = t; fm.uniforms.uOp.value = inA * (1 - collapse); fm.uniforms.uB.value = bright;
    fm2.uniforms.uT.value = t * 1.35; fm2.uniforms.uOp.value = inA * (1 - collapse) * .7; fm2.uniforms.uB.value = bright;
    const sc = (1 - collapse * .85); funnel.scale.setScalar(1.6 / Rv * sc); funnel2.scale.set(.78 * sc, .78 * sc, .6);
    funnel.rotation.z = t * .6; funnel2.rotation.z = 1.3 + t * 1.1;
    const spawnEnd = tB - .7;
    for (let c = 0; c < nA; c++) { const [a0, b0, c0] = A[c];
      for (let j = 0; j < 40; j++) { const u = j / 39, ph = clamp(u * .85 + fract(t * .25 + b0) * .15, 0, 1); spiralPos(ph, a0 + t * .35, p); p.multiplyScalar(sc); p.z += .05 + .1 * c0;
        arms.set(c, j, p, (.09 + .06 * (1 - u)) * sc, Math.sin(u * Math.PI) * inA * (1 - collapse) * (.6 + .4 * bright)); } }
    arms.commit(t);
    for (let i = 0; i < nS; i++) { const o = S[i]; let ph = fract(o.a + t / (1.4 + o.b * .8)); const born = t - ph * (1.4 + o.b * .8);
      if (born > spawnEnd) ph = 1; spiralPos(ph, o.c, p); p.multiplyScalar(sc);
      q.setFromAxisAngle(o.ax, t * 6 + o.a * 9); sh.set(i, p, q, (.45 + .6 * o.b) * (1 - ph * .6), ph >= 1 ? 0 : sstep(0, .08, ph) * sstep(1, .85, ph) * inA * (after ? 0 : 1)); }
    sh.commit();
    for (let i = 0; i < nP; i++) { const [a, b, c, d] = PP[i]; let ph = fract(a + t / (1 + b)); const born = t - ph * (1 + b); if (born > spawnEnd) ph = 1;
      spiralPos(ph, c, p); p.multiplyScalar(sc); p.z += (d - .5) * .7 * (1 - ph);
      const kind = i % 9 === 0 ? 1 : i % 4 === 0 ? 3 : 0;
      pts.set(i, p, kind === 1 ? .1 : kind === 3 ? .04 + .02 * d : .014 + .018 * d, ph >= 1 || after ? 0 : sstep(0, .1, ph) * sstep(1, .8, ph) * inA * (.7 + .5 * bright), kind); }
    pts.commit(t);
    const bs = sstep(tB - 1.0, tB - .05, t); ball.scale.setScalar(Math.max(1e-3, (.4 + .95 * bs) * (1 + .05 * Math.sin(t * 30) * collapse)));
    ball.rotation.set(t * .5, t * 1.4, 0); ball.userData.set(after ? 0 : sstep(tB - 1.0, tB - .7, t), .8 + .5 * collapse);
    core.material.opacity = after ? 0 : (.15 + .4 * bright) * inA * (1 - .4 * bs); core.scale.setScalar(.6 + .7 * bright + collapse * .5);
    boom.obj.visible = after; if (after) boom.update(t - tB);
    return t < dur;
  }, dispose() { boom.dispose(); disposeTree(obj, [arms, pts, sg]); } };
}

// =====================================================================
// 7. 天降：巨大冰晶隕石從斜上方砸下（落地交給 createExplosion）
//    obj.position ＝ 落點；隕石在區域座標從 from 飛到原點
// =====================================================================
export function createMeteor(opts = {}) {
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 0.9;
  const from = (opts.from || new V3(-2.6, 4.4, 1.2)).clone();
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 4242);
  const head = new THREE.Group(); obj.add(head);
  const vdir = new V3().copy(from).negate().normalize();
  // 隕石：一團冰塊＋多根大致朝同一方向（往前下方）長的粗冰晶，像一大塊冰晶簇
  const B = new GeoB(); chunk(B, { r: .42, detail: 1, seed: 5, jit: .16, squash: new V3(1, .85, 1) });
  const nc = mobile ? 8 : 14; for (let i = 0; i < nc; i++) { const d = randDir(r).multiplyScalar(.85).addScaledVector(vdir, i < nc * .6 ? .9 : -.3).normalize();
    const L = .4 + r() * .45, rr = .09 + r() * .08; crystal(B, { r: rr, h: L * .65, tt: rr * 1.9, tb: rr * .8, pos: d.clone().multiplyScalar(.12 + L * .3).addScaledVector(randDir(r), .08), dir: d, seed: 400 + i, jit: .14 }); }
  const geo = B.build();
  const tumble = new THREE.Group(); tumble.scale.setScalar(1.0); head.add(tumble);   // V0.1.27 PX2：1.3 → 1.0（森林裡隕石頭佔半個畫面）
  const ice = makeIce(geo, ro + 6, { mobile, frost: .6, sweep: .3 }); tumble.add(ice);
  const hg = glow(0x8cd0ff, .2, ro + 3); hg.scale.setScalar(1.1); head.add(hg);   // V0.1.27 PX2：光暈 2.2 → 1.1、不洗白
  // 拖尾（區域：沿 -速度方向）
  const nC = mobile ? 3 : 6, mist = new Ribbons(nC, 34, { ro: ro, flow: 3, freq: 2.4, sharp: 4, add: .15, cross: 2.4 }); head.add(mist.obj);
  const nT = mobile ? 60 : 140, pts = new Pts(nT, { ro: ro + 10 }); head.add(pts.obj);
  const TS = Array.from({ length: nT }, () => [r(), r(), r(), r()]);
  const nS = mobile ? 6 : 12, sg = shardGeo(61), sh = makeShards(sg, nS, ro + 8, { mobile }); head.add(sh.obj);
  const SS = Array.from({ length: nS }, () => ({ a: r(), b: r(), c: r(), ax: randDir(r) }));
  const pa = new V3(), pb = new V3(), p = new V3(), q = new THREE.Quaternion();
  perpBasis(vdir, pa, pb);
  const L = 3.6;
  const api = { obj, landed: false, update(t) {
    const k = clamp(t / dur, 0, 1), e = k * k * (.4 + .6 * k) / 1; autoNear(obj, opts);   // 加速落下
    head.position.copy(from).multiplyScalar(1 - e);
    tumble.quaternion.setFromAxisAngle(vdir, t * 1.6); tumble.rotateX(.15 * Math.sin(t * 3));
    ice.userData.set(1, .5);
    const flow = sstep(0, .15, t);
    for (let c = 0; c < nC; c++) for (let j = 0; j < 34; j++) { const u = j / 33, wob = .2 * u + .05;
      p.copy(vdir).multiplyScalar(-(.1 + u * L)).addScaledVector(pa, Math.sin(u * 4 + t * 7 + c * 1.9) * wob + (c - nC / 2) * .07 * u).addScaledVector(pb, Math.cos(u * 3.5 + t * 6 + c) * wob);
      mist.set(c, j, p, (.12 + .32 * Math.pow(u, .7)) * (c < 2 ? 1 : .6), flow * sstep(0, .06, u) * Math.pow(1 - u, 1.4) * (c < 2 ? .7 : .5)); }
    mist.commit(t);
    for (let i = 0; i < nT; i++) { const [a, b, c, d] = TS[i], ph = fract(a + t * (1.2 + c)), rad = (.15 + .7 * ph) * Math.sqrt(b), ang = d * 6.28 + ph * 2;
      p.copy(vdir).multiplyScalar(-(.2 + ph * L * (.5 + .5 * b))).addScaledVector(pa, Math.cos(ang) * rad).addScaledVector(pb, Math.sin(ang) * rad);
      const kind = i % 4 === 2 ? 2 : i % 6 === 0 ? 1 : i % 3 === 0 ? 3 : 0; pts.set(i, p, kind === 2 ? .2 + .3 * ph : kind === 1 ? .09 : kind === 3 ? .07 + .04 * c : .02 + .025 * c, flow * (1 - ph) * (kind === 2 ? .55 * sstep(0, .1, ph) : .6 + .4 * d), kind); }
    pts.commit(t);
    for (let i = 0; i < nS; i++) { const o = SS[i], ph = fract(o.a + t * (.9 + o.b)), rad = (.35 + .5 * ph) * (.5 + .5 * o.c), ang = o.c * 6.28 + ph;
      p.copy(vdir).multiplyScalar(-(.3 + ph * 2.2)).addScaledVector(pa, Math.cos(ang) * rad).addScaledVector(pb, Math.sin(ang) * rad);
      q.setFromAxisAngle(o.ax, t * 8 + o.a * 6); sh.set(i, p, q, (.6 + .8 * o.b) * (1 - ph * .5), flow * (1 - ph)); }
    sh.commit();
    if (k >= 1) api.landed = true;
    return k < 1;
  }, dispose() { disposeTree(obj, [mist, pts, sg]); } };
  return api;
}
