// 冰系 3D 特效模組（three.js r170）—— 2 號：暗黑符文版（V0.3.1，概念圖 assets/concept/fx-v1/fx2-02-ice.jpg）
// 匯出：createOrb / createBolt / createExplosion / createNova / createPillar / createVortex / createMeteor（介面跟 classic 一樣）
// 風格：俐落硬邊的「冰刃」（菱形斷面、兩端尖的刃狀晶體），內部暗、稜線是一條細亮的青線、裡面有銳利的斷裂面；
//   黑曜石般的黑色碎片；細亮的青色光絲（不是一團霧）；地面／周圍的符文幾何圓環（細線、刻字、八芒星）。發光克制、輪廓清楚。
// 基礎建設（物件池、品質係數 __fxq、近鏡頭淡出 nearFade）沿用 classic。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { PALS, glsl3 } from '../fxpalette.js'; const EL2 = PALS.fx2;   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js 的 PALS.fx2（快速版特效選這個風格時也讀同一張），數值跟原本寫死的一樣

const V3 = THREE.Vector3, UP = new V3(0, 1, 0), X1 = new V3(1, 0, 0);
const PREMUL = { transparent: true, depthWrite: false, depthTest: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
const clamp = (x, a, b) => Math.min(b, Math.max(a, x)), lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const fract = x => x - Math.floor(x);
function mulberry32(a) { return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const randDir = (r, out = new V3()) => { const u = r() * 2 - 1, a = r() * Math.PI * 2, s = Math.sqrt(1 - u * u); return out.set(Math.cos(a) * s, u, Math.sin(a) * s); };
const easeOut = x => 1 - Math.pow(1 - clamp(x, 0, 1), 3);

// ── 效能：品質係數。主程式每格把目前的品質寫在 globalThis.__fxq（1＝全品質，慢的時候往下降到約 0.4；沒設定＝1）──
//   冰晶內部每個像素要沿折射方向取 2～3 層（每層 4 次雜訊）：層數改成 uniform（uSt，可以是小數，最後一層慢慢淡出），
//   層數變少時把剩下的層加權補回來（uAG／uCG）→ 亮度一樣、只是內部紋路比較粗；霧團／寒氣絲／衝擊殼的第二層雜訊用 uOc 淡成平均值。
//   品質降低只改 uniform 的數值、不換著色器（不會重編）。所有材質共用下面這幾個 uniform 物件，每個特效 update 一開頭呼叫 syncQ() 更新
const fxq = () => { const q = globalThis.__fxq; return typeof q === 'number' && q > 0 ? Math.min(1, q) : 1; };
const IQ = [{ uSt: { value: 3 }, uAG: { value: 1 }, uCG: { value: 1 } }, { uSt: { value: 2 }, uAG: { value: 1 }, uCG: { value: 1 } }];   // [桌機（3 層）, 手機（2 層）]
const QOC = { value: 1 };   // 第二層雜訊的權重（1＝全算、0＝不算）
function stepQ(N, q, o) {
  const st = Math.max(1, N * q); let sa = 0, sc = 0, fa = 0, fc = 0;
  for (let i = 0; i < N; i++) { const w = clamp(st - i, 0, 1); sa += w * (1 - .2 * i); sc += w * (1 - .3 * i); fa += 1 - .2 * i; fc += 1 - .3 * i; }
  o.uSt.value = st; o.uAG.value = fa / sa; o.uCG.value = fc / sc;   // 全品質時 st＝N、兩個補償都剛好是 1
}
let _lastQ = -1;
function syncQ() { const q = fxq(); if (q === _lastQ) return; _lastQ = q; stepQ(3, q, IQ[0]); stepQ(2, q, IQ[1]); QOC.value = clamp((q - .45) / .35, 0, 1); }
// ── 效能：物件池。特效播完時不把材質／幾何丟掉，收進池子；下次同一種直接拿出來、把所有 uniform／狀態重設成新的值再用 ──
//   施放那一格就不必重新建材質、建幾何、上傳頂點（那些是施放瞬間卡頓的來源）；每種最多留幾個，超過的照舊釋放
//   被主程式改過著色器的（怪物招式的 enemyTone 會改 fragmentShader）不回收，照舊釋放
const POOL = new Map();
function poolGet(key) { const a = POOL.get(key); return a && a.length ? a.pop() : null; }
function poolPut(key, it, max) { let a = POOL.get(key); if (!a) POOL.set(key, a = []); if (a.length >= max) return false; a.push(it); return true; }
const matOk = m => m.fragmentShader === m.userData._fs && !m.userData.enT;
function resetMat(m) { m.stencilWrite = false; m.stencilRef = 0; m.stencilFunc = THREE.AlwaysStencilFunc; m.stencilFail = m.stencilZFail = m.stencilZPass = THREE.KeepStencilOp; }   // 主程式會在元素球的材質上設模板（setStencil）→ 重用前還原
function resetMesh(m, ro) { m.position.set(0, 0, 0); m.quaternion.identity(); m.scale.set(1, 1, 1); m.visible = true; m.renderOrder = ro; m.layers.set(0); }   // 主程式的 fx3dOrder 會把 renderOrder 加上一個基數 → 重用時設回模組原本的值
// 同參數的幾何只建一次、所有特效共用，永遠不釋放（種類固定：元素球冰晶簇、冰錐、幾種小冰晶、圓盤／環／殼／漏斗）
const GEO = new Map();
function geoC(key, make) { let g = GEO.get(key); if (!g) GEO.set(key, g = make()); return g; }
const NOGEO = new THREE.BufferGeometry();   // 收進池子的網格暫時掛這個空幾何
// 一個「網格＋材質」：從池子拿，沒有才新建（幾何都是 geoC 共用的）。setU(uniforms)＝把這次要的 uniform 值全部填好
function fxMesh(key, geo, mk, setU, ro) {
  let m = poolGet(key);
  if (!m) { const mat = mk(); mat.userData._fs = mat.fragmentShader; m = new THREE.Mesh(geo, mat); m.frustumCulled = false; const mesh = m;
    mesh.free = () => { mesh.removeFromParent(); if (matOk(mat)) poolPut(key, mesh, 8); }; }   // 池子滿了就直接丟掉、不呼叫 mat.dispose()（重用過的材質身上掛著好幾種場景狀態的 program，一釋放就全部被刪、下次施放會重編）
  else { m.geometry = geo; resetMat(m.material); }
  setU(m.material.uniforms); resetMesh(m, ro); return m;
}
// 特效回傳的物件：dispose 改成把各部件收回池子（可重複呼叫；收回之後 update 不再動任何東西，避免寫到已經被別的特效拿去用的部件）。每格 update 前先同步品質係數
function fxApi(obj, update, parts) {
  let dead = false;
  return { obj, update(t, dt, st) { if (dead) return false; syncQ(); return update(t, dt, st); }, dispose() { if (dead) return; dead = true; obj.removeFromParent(); for (const p of parts) p.free(); } };
}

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
vec3 knee(vec3 c){ float m=max(c.r,max(c.g,c.b)); return m>.58 ? c*(.58+(m-.58)*.25)/m : c; }   // V0.1.28：只壓最亮的白（森林 L>80），顏色與柔光不變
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
  if (aIop <= 0.) gl_Position = vec4(2., 2., 2., 1.);   // 效能：透明度是 0 的那一顆（還沒長出來的冰刺、還沒飛出去的碎冰）整顆移到畫面外，不用一個個像素去算
}`;
// 2 號：暗黑符文冰刃。內部是暗的深藍黑（不是一團白霧），裡面有幾道銳利的青白斷裂線；稜線是一條 1 px 左右的細亮青線；
//   每個切面明暗差大（硬邊、俐落）；uDark＝1 時是黑曜石碎片（幾乎全黑、只有稜線與斷裂線發青光）。
//   跟 classic 一樣是預乘透明：alpha 比 classic 高（輪廓清楚，在白天街道上也看得出形狀）
const ICE_FS = `
uniform float uOp, uBack, uNs, uGlow, uFrost, uT, uNear, uPre, uSt, uAG, uCG, uDark;
uniform vec3 uTint;
varying vec3 vW, vN, vNo, vO, vVo, vBary, vEm, vAx; varying float vLy, vOp;
${NOISE}
void main(){
  if (uPre > .5) { gl_FragColor = vec4(0.); return; }   // 效能：「只寫深度」的那一層不輸出顏色
  vec3 fw = max(fwidth(vBary), vec3(1e-5));
  float o = uOp * vOp;
  if (uNear > 0.) o *= smoothstep(uNear * .45, uNear, distance(cameraPosition, vW));   // 近鏡頭淡出
  if (o <= 0.) discard;
  vec3 V = viewDirW(vW);
  vec3 N = normalize(vN), No = normalize(vNo);
  if (uBack > .5) { N = -N; No = -No; }
  float ndv = clamp(dot(N, V), 0., 1.);
  float fr = pow(1. - ndv, 3.);
  vec3 L1 = normalize(vec3(-.35, .85, .45));
  float dif = clamp(.5 + .5 * dot(N, L1), 0., 1.);
  dif = dif * dif * (.65 + .7 * h31(floor(vN * 40.) + 7.));   // 硬切面：每一面的明暗差很大
  float sp = pow(max(dot(N, normalize(L1 + V)), 0.), 140.) * 1.8;
  // 稜線：重心座標（只算真的稜邊），約 1 px 寬的細亮線
  vec3 bb = vBary + (1. - vEm) * 9.;
  vec3 eb = bb / fw;
  float e = min(min(eb.x, eb.y), eb.z);
  float line = 1. - smoothstep(.35, 1.35, e);
  float ew = min(min(bb.x, bb.y), bb.z);
  float halo = exp(-ew * 24.);
  // 內部：沿折射方向往裡面看幾層（視差）——銳利的斷裂面（細亮線）＋暗色的內部陰影塊
  vec3 rd = refract(-normalize(vVo), No, .74);
  vec3 ax = normalize(vAx);
  float crk = 0., vein = 0.;
  for (int i = 0; i < STEPS; i++) {
    float fi = float(i); float wq = clamp(uSt - fi, 0., 1.); if (wq <= 0.) break;
    vec3 p = vO * uNs + rd * (.04 + .09 * fi);
    vec3 q = p - ax * dot(p, ax) * .8;
    float k1 = 1. - abs(vn(q * 7. + fi * 3.1) * 2. - 1.);
    crk += smoothstep(.93, .985, k1) * (1. - .3 * fi) * wq;
    vein += smoothstep(.55, .75, vn(p * 4. + fi * 5.7 + 11.)) * (1. - .2 * fi) * wq;
  }
  crk *= uCG * uFrost; vein = vein * uAG / (float(STEPS) * .8);
  vec3 deep = mix(${glsl3(EL2.EL[1].dk)}, ${glsl3(EL2.EL[1].main)}, dif) * uTint;
  deep = mix(deep, deep * .35, clamp(vein, 0., 1.) * .8);
  deep += vec3(.08, .26, .38) * smoothstep(.2, 1., vLy) * .45;   // 越往尖端越透亮
  vec3 crkC = ${glsl3(EL2.EL[1].sub)};
  float a0 = .62;
  if (uDark > .5) { deep = mix(vec3(.006, .01, .016), vec3(.06, .08, .11), dif); crkC = vec3(.3, .75, .95); a0 = .93; }
  vec3 body = deep + crkC * crk * .9;
  float a = a0 + .3 * fr + crk * .2;
  vec3 add = vec3(.35, .8, 1.) * fr * .3 + vec3(.4, .85, 1.) * halo * .22 * uGlow + ${glsl3(EL2.EL[1].hi)} * line * .95 * uGlow + vec3(1.) * sp * .7;
  if (uBack > .5) { a *= .5; body *= .5; add = vec3(.35, .8, 1.) * line * .45 * uGlow; }
  a = clamp(a, 0., 1.) * o;
  gl_FragColor = vec4(knee(body * a + add * o), a);
}`;
function iceMat(o = {}) {
  const m = new THREE.ShaderMaterial({
    uniforms: { uNear: { value: 0 }, uOp: { value: 1 }, uBack: { value: o.back ? 1 : 0 }, uPre: { value: o.pre ? 1 : 0 }, uNs: { value: 1 }, uGlow: { value: 1 }, uFrost: { value: 1 }, uDark: { value: 0 }, uT: { value: 0 }, uTint: { value: new THREE.Color() }, ...IQ[o.mobile ? 1 : 0] },
    defines: { STEPS: o.mobile ? 2 : 3 }, vertexShader: ICE_VS, fragmentShader: ICE_FS, ...PREMUL,
    side: o.back ? THREE.BackSide : THREE.FrontSide, extensions: {},
  });
  m.userData._fs = m.fragmentShader; return m;
}
// 效能：新建或從池子拿出來的冰晶材質都走這裡，把所有 uniform／狀態設成這次要的值（uFrost＝斷裂線亮度、uDark＝黑曜石碎片）
function setIce(m, o) { const u = m.uniforms; u.uNear.value = 0; u.uOp.value = 1; u.uNs.value = o.ns ?? 1; u.uGlow.value = 1; u.uFrost.value = o.frost ?? 1; u.uDark.value = o.dark ? 1 : 0; u.uT.value = 0; u.uTint.value.set(o.tint ?? 0xffffff); resetMat(m); }
// 一組冰晶網格：背面（暗、看得到後面的稜線）→ 深度預先寫入 → 正面（只畫最前面那層）
function makeIce(geo, ro, o = {}) {
  const hasPre = o.prepass !== false, key = 'I' + (o.mobile ? 1 : 0) + (hasPre ? 1 : 0);
  let g = poolGet(key);
  if (!g) {
    g = new THREE.Group(); const grp = g;
    const mb = iceMat({ ...o, back: true }), mf = iceMat(o);
    const back = new THREE.Mesh(geo, mb); g.add(back);
    let pre = null;
    if (hasPre) {
      const mp = iceMat({ ...o, pre: true }); mp.colorWrite = false; mp.depthWrite = true; mp.depthTest = true;   // 同一個頂點 shader，避免深度打架
      pre = new THREE.Mesh(geo, mp); g.add(pre);
      mf.depthTest = true; mf.depthFunc = THREE.LessEqualDepth;
    }
    const front = new THREE.Mesh(geo, mf); g.add(front);
    for (const m of g.children) m.frustumCulled = false;
    const mats = g.userData.mats = [mb, mf].concat(pre ? [pre.material] : []);
    g.userData.set = (op, glow = 1) => { mb.uniforms.uOp.value = op; mf.uniforms.uOp.value = op; mb.uniforms.uGlow.value = glow; mf.uniforms.uGlow.value = glow; grp.visible = op > 0.002; };
    g.free = () => { grp.removeFromParent(); for (const m of grp.children) { m.geometry = NOGEO; delete m.onBeforeRender; } if (mats.every(matOk)) poolPut(key, grp, 32); };   // 池子滿了：材質不 dispose（理由見 fxMesh）
  }
  const ch = g.children;
  for (let i = 0; i < ch.length; i++) { const m = ch[i]; m.geometry = geo; delete m.onBeforeRender; resetMesh(m, ro + (i === ch.length - 1 ? 2 : i)); }   // 背面 ro、深度 ro+1、正面 ro+2
  for (const m of g.userData.mats) setIce(m, o);
  resetMesh(g, 0);
  return g;
}
// 一堆同樣的小冰晶（InstancedMesh）：背面＋正面兩次。效能：gk／mkGeo＝基本形狀的名字與做法（只算一次），整組從池子拿
const _m4 = new THREE.Matrix4();
function makeShards(gk, mkGeo, n, ro, o = {}) {
  const key = 'S' + gk + '|' + n + '|' + (o.mobile ? 1 : 0);
  let s = poolGet(key);
  if (!s) {
    const geo = geoC(gk, mkGeo).clone(); const iop = new THREE.InstancedBufferAttribute(new Float32Array(n).fill(1), 1); geo.setAttribute('aIop', iop);
    const mb = iceMat({ ...o, back: true }), mf = iceMat(o);
    const b = new THREE.InstancedMesh(geo, mb, n), f = new THREE.InstancedMesh(geo, mf, n);
    b.frustumCulled = f.frustumCulled = false;
    f.instanceMatrix = b.instanceMatrix;
    const g = new THREE.Group(); g.add(b, f);
    const m4 = new THREE.Matrix4(), sc = new V3();
    const it = s = { obj: g, n, mats: [mb, mf], geo, iop, b, f,
      set(i, pos, quat, s, op = 1) { sc.setScalar(Math.max(s, 1e-4)); m4.compose(pos, quat, sc); b.setMatrixAt(i, m4); iop.setX(i, op); },
      setS(i, pos, quat, svec, op = 1) { m4.compose(pos, quat, svec); b.setMatrixAt(i, m4); iop.setX(i, op); },
      commit() { b.instanceMatrix.needsUpdate = true; iop.needsUpdate = true; },
      op(v) { mb.uniforms.uOp.value = v; mf.uniforms.uOp.value = v; },
      free() { g.removeFromParent(); delete b.onBeforeRender; if (matOk(mb) && matOk(mf) && poolPut(key, it, 6)) return; geo.dispose(); b.dispose(); },   // 池子滿了只釋放幾何與實例緩衝區；材質不 dispose（理由見 fxMesh）
    };
  }
  for (const m of s.mats) setIce(m, o);
  delete s.b.onBeforeRender; resetMesh(s.b, ro); resetMesh(s.f, ro + 2); resetMesh(s.obj, 0);
  s.iop.array.fill(1); s.iop.needsUpdate = true; _m4.identity(); for (let i = 0; i < n; i++) s.b.setMatrixAt(i, _m4); s.b.instanceMatrix.needsUpdate = true;
  return s;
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
  // 效能：pk＝有給名字的話，同樣頂點數的幾何從池子拿出來重填（形狀跟種子有關、每次不同，但緩衝區可以重用），用完用 geoFree 收回
  build(pk) {
    const n = this.P.length / 3, key = pk ? 'g' + pk + '|' + n : ''; let g = key ? poolGet(key) : null;
    if (g) { const A = g.attributes; A.position.array.set(this.P); A.aBary.array.set(this.B); A.aEm.array.set(this.E); A.aAx.array.set(this.A); A.aLy.array.set(this.L); A.aSeed.array.set(this.S);
      A.position.needsUpdate = A.aBary.needsUpdate = A.aEm.needsUpdate = A.aAx.needsUpdate = A.aLy.needsUpdate = A.aSeed.needsUpdate = true; }
    else {
      g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(this.P, 3));
      g.setAttribute('aBary', new THREE.Float32BufferAttribute(this.B, 3));
      g.setAttribute('aEm', new THREE.Float32BufferAttribute(this.E, 3));
      g.setAttribute('aAx', new THREE.Float32BufferAttribute(this.A, 3));
      g.setAttribute('aLy', new THREE.Float32BufferAttribute(this.L, 1));
      g.setAttribute('aSeed', new THREE.Float32BufferAttribute(this.S, 1));
      g.setAttribute('aIop', new THREE.Float32BufferAttribute(new Float32Array(n).fill(1), 1));
      if (key) g.userData.pk = key;
    }
    g.computeVertexNormals();   // 沒有索引 → 每個三角形自己的平面法線
    g.computeBoundingSphere();
    return g;
  }
}
function geoFree(g) { const k = g.userData.pk; if (k && poolPut(k, g, 6)) return; if (g.userData.views) for (const v of g.userData.views) v.dispose(); g.dispose(); }
// 效能：一個大幾何裡每 per 個頂點是一根晶柱 → 做成幾個「只畫其中一段」的幾何（共用同一組頂點緩衝區，一次上傳），給各自長高的晶柱用
function geoViews(g, per) {
  let v = g.userData.views;
  if (!v) { v = g.userData.views = []; const n = g.attributes.position.count / per;
    for (let i = 0; i < n; i++) { const w = new THREE.BufferGeometry(); for (const k in g.attributes) w.setAttribute(k, g.attributes[k]); w.setDrawRange(i * per, per); v.push(w); } }
  return v;
}
// 一根晶體：sides 邊形的柱子、兩端尖（tb=0 時底部是平的）。2 號：sides＝4、flat＜1 → 菱形斷面的「冰刃」（扁、薄、硬邊）
//   每根晶體的頂點數 ＝ sides × 12
function crystal(B, o) {
  const r = o.r, h = o.h, tt = o.tt, tb = o.tb ?? 0, rng = mulberry32(o.seed ?? 1), jit = o.jit ?? 0.12, ns = o.sides ?? 6, fl = o.flat ?? 1;
  const dir = (o.dir || UP).clone().normalize();
  const q = new THREE.Quaternion().setFromUnitVectors(UP, dir).multiply(new THREE.Quaternion().setFromAxisAngle(UP, o.twist ?? rng() * 6.28));
  const m = new THREE.Matrix4().compose(o.pos || new V3(), q, new V3(1, 1, 1));
  const y0 = o.flatBase ? 0 : -h / 2, y1 = y0 + h;
  const ring = []; for (let k = 0; k < ns; k++) { const a = k * Math.PI * 2 / ns, rk = r * (1 + jit * (rng() * 2 - 1)); ring.push([Math.cos(a) * rk, Math.sin(a) * rk * fl]); }
  const bot = ring.map(([x, z]) => new V3(x, y0, z)), top = ring.map(([x, z]) => new V3(x * (o.taper ?? 1), y1, z * (o.taper ?? 1)));
  const tj = o.tipJ ?? .35, at = new V3((rng() - .5) * r * tj, y1 + tt, (rng() - .5) * r * tj * fl), ab = new V3(0, y0 - tb, 0);
  const lo = y0 - tb, hi = y1 + tt, ly = v => (v.y - lo) / (hi - lo) * 2 - 1;
  const cen = new V3(0, (y0 + y1) / 2, 0), seed = o.seed ?? 1;
  const T = (a, b, c, fab, fbc, fca) => {
    const n = new V3().subVectors(b, a).cross(new V3().subVectors(c, a)), ce = new V3().add(a).add(b).add(c).divideScalar(3).sub(cen);
    if (n.dot(ce) < 0) { [b, c] = [c, b]; [fab, fbc, fca] = [fca, fbc, fab]; }
    B.tri(a.clone().applyMatrix4(m), b.clone().applyMatrix4(m), c.clone().applyMatrix4(m), fab, fbc, fca, dir, ly(a), ly(b), ly(c), seed);
  };
  for (let k = 0; k < ns; k++) {
    const k1 = (k + 1) % ns;
    T(bot[k], bot[k1], top[k1], 1, 1, 0); T(bot[k], top[k1], top[k], 0, 1, 1);
    T(top[k], top[k1], at, 1, 1, 1);
    if (tb > 0) T(bot[k1], bot[k], ab, 1, 1, 1); else T(bot[k1], bot[k], ab, 1, 0, 0);
  }
}
// 冰刃：菱形斷面、兩端尖、很薄（區域 Z 是薄的方向；twist＝0 時刃面朝 ±Z）
const blade = (B, o) => crystal(B, { sides: 4, flat: .4, jit: .06, tipJ: .15, ...o });
// 從原點往 d 方向長出一把長 len 的冰刃（根部在原點附近）
function bladeOut(B, d, len, r, seed, o = {}) { const h = len * .42, tb = len * .1; blade(B, { r, h, tt: len * .48, tb, pos: d.clone().normalize().multiplyScalar(h / 2 + tb + (o.gap ?? .03)), dir: d, seed, ...o }); }
// 碎冰塊（多面體）
function chunk(B, o) {
  const ico = new THREE.IcosahedronGeometry(o.r, o.detail ?? 0), p = ico.attributes.position, rng = mulberry32(o.seed ?? 3);   // 效能：二十面體本來就沒有索引，不必再 toNonIndexed()（每次施放都多複製一份、還在主控台印一行警告）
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
// 元素物件：符文冰星（概念圖第 1 格）——中心一顆小雙錐，往外長出八芒星的冰刃（上下左右長、斜的短，刃面朝 ±Z），
//   前後再各一把短刃、加幾把斜出的小刃（從側面看也是立體的星，不是一張平面）
function starGeo(mobile) {
  const B = new GeoB(), rng = mulberry32(23);
  crystal(B, { sides: 6, r: .1, h: .07, tt: .1, tb: .1, dir: new V3(0, 0, 1), seed: 2, jit: .05 });
  for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2; bladeOut(B, new V3(Math.cos(a), Math.sin(a), 0), i === 1 ? .6 : .52, .078, 30 + i, { twist: 0 }); }   // 主刃（上方最長）
  for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2 + Math.PI / 4; bladeOut(B, new V3(Math.cos(a), Math.sin(a), 0), .33, .055, 40 + i, { twist: 0 }); }   // 斜刃
  if (!mobile) for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4 + Math.PI / 8; bladeOut(B, new V3(Math.cos(a), Math.sin(a), 0), .2, .034, 50 + i, { twist: 0 }); }   // 細刃
  bladeOut(B, new V3(0, 0, 1), .28, .05, 60); bladeOut(B, new V3(0, 0, -1), .28, .05, 61);
  const n3 = mobile ? 4 : 8;
  for (let i = 0; i < n3; i++) { const a = i / n3 * Math.PI * 2 + .3, d = new V3(Math.cos(a), Math.sin(a), (i % 2 ? 1 : -1) * (.9 + rng() * .4)); bladeOut(B, d, .22 + rng() * .06, .035, 70 + i); }
  return B.build();
}
function shardGeo(seed = 5) { const B = new GeoB(); blade(B, { r: 0.05, h: 0.12, tt: 0.16, tb: 0.09, seed }); return B.build(); }   // 飛散的小冰刃
function longShardGeo(seed = 5) { const B = new GeoB(); blade(B, { r: 0.042, h: 0.2, tt: 0.22, tb: 0.16, flat: .3, seed }); return B.build(); }   // 細長的刃片（漩渦、隕石尾巴）
function spikeGeo(seed = 9) { const B = new GeoB(); blade(B, { r: 0.1, h: 0.36, tt: 0.64, flatBase: true, seed, flat: .5, taper: 0.78 }); return B.build(); }   // 地面刺出的冰刃（高 1）

// ---------------- 寒氣絲（V0.1.28 classic：沿 3D 曲線的「真的細管」，每點一圈 TNI 個頂點；正面看跟舊版的帶一樣，側面也有體積） ----------------
let CUR_MOB = false;   // V0.1.28：目前正在建立的特效是不是手機版（手機：寒氣管 3 邊、小立體用 8 面體、數量減半）
const TNI = 4;
const RIB_VS = `
attribute vec3 aTan; attribute float aQ, aU, aW, aA, aId;
uniform float uNear;
varying float vS, vU, vA, vId;
${NOISE}
void main(){
  vec4 w = modelMatrix * vec4(position, 1.);
  vec3 tw = mat3(modelMatrix) * aTan; float tl = length(tw); tw = tl > 1e-6 ? tw / tl : vec3(1., 0., 0.);
  vec3 V = viewDirW(w.xyz);
  vec3 sd = cross(tw, V); float l = length(sd); sd = l > 1e-4 ? sd / l : normalize(cross(tw, vec3(.3, .8, .5))); vec3 s2 = cross(sd, tw);
  float sc = length(modelMatrix[0].xyz);
  vec3 nn = cos(aQ) * sd + sin(aQ) * s2;
  w.xyz += nn * aW * sc;
  vS = cos(aQ); vU = aU; vId = aId;
  float nf = uNear > 0. ? smoothstep(uNear * .45, uNear, distance(cameraPosition, w.xyz)) : 1.;
  vA = aA * nf;
  gl_Position = projectionMatrix * viewMatrix * w;
}`;
// 2 號：光絲＝很細、中心一條銳利亮線的青色細絲（uSharp 越大越細），沿路一段一段斷開（uCross＝斷續程度 0～1），不是一團霧
//   uC1、uC2 都給暗色、uAdd＝0 時就是「黑色灰燼線」
const RIB_FS = `
uniform float uT, uOp, uFlow, uFreq, uSharp, uAdd, uCross, uOc;
uniform vec3 uC1, uC2;
varying float vS, vU, vA, vId;
${NOISE}
void main(){
  float x = vS; float across = max(1. - x * x, 0.);
  float A = vA * uOp; if (across * A < .002) discard;   // 效能：邊緣、兩端最多也淡到看不見 → 不算雜訊
  float core = pow(across, uSharp);
  float n = n2(vec2(vU * uFreq - uT * uFlow, vId * 7.31));
  float dash = mix(1., smoothstep(.3, .5, n), uCross);
  // 效能：品質降低時第二層細碎明暗淡掉（uOc＝1 時全算）
  if (uOc > 0.) dash *= mix(1., .7 + .6 * n2(vec2(vU * uFreq * 3.1 - uT * uFlow * 1.7, vId * 3.3 + 5.)), uOc * .6);
  float a = clamp((core * .9 + across * .1) * dash * A, 0., 1.);
  if (a < .002) discard;
  vec3 c = mix(uC1, uC2, core);
  gl_FragColor = vec4(knee(c * a), a * (1. - uAdd));
}`;
class Ribbons {
  constructor(nC, nP, o = {}) {
    const TNI = this.tn = CUR_MOB ? 3 : 4;
    this.nC = nC; this.nP = nP; const nv = nC * nP * TNI;
    this.pts = new Float32Array(nC * nP * 3); this.wa = new Float32Array(nC * nP * 2);
    const g = new THREE.BufferGeometry();
    this.pos = new THREE.BufferAttribute(new Float32Array(nv * 3), 3); this.tan = new THREE.BufferAttribute(new Float32Array(nv * 3), 3);
    this.w = new THREE.BufferAttribute(new Float32Array(nv), 1); this.a = new THREE.BufferAttribute(new Float32Array(nv), 1);
    const s = new Float32Array(nv), u = new Float32Array(nv), id = new Float32Array(nv), idx = [];
    for (let c = 0; c < nC; c++) for (let j = 0; j < nP; j++) { const v = (c * nP + j) * TNI;
      for (let q = 0; q < TNI; q++) { s[v + q] = q / TNI * 6.2832; u[v + q] = j / (nP - 1); id[v + q] = c + (o.idOff ?? 0); }
      if (j < nP - 1) for (let q = 0; q < TNI; q++) { const a0 = v + q, a1 = v + (q + 1) % TNI; idx.push(a0, a0 + TNI, a1, a1, a0 + TNI, a1 + TNI); } }
    for (const a of [this.pos, this.tan, this.w, this.a]) a.setUsage(THREE.DynamicDrawUsage);
    g.setAttribute('position', this.pos); g.setAttribute('aTan', this.tan); g.setAttribute('aW', this.w); g.setAttribute('aA', this.a);
    g.setAttribute('aQ', new THREE.BufferAttribute(s, 1)); g.setAttribute('aU', new THREE.BufferAttribute(u, 1)); g.setAttribute('aId', new THREE.BufferAttribute(id, 1)); g.setIndex(idx);
    this.mat = new THREE.ShaderMaterial({ uniforms: { uNear: { value: 0 }, uT: { value: 0 }, uOp: { value: 1 }, uFlow: { value: 1 }, uFreq: { value: 3 }, uSharp: { value: 5 }, uAdd: { value: 0.3 }, uCross: { value: 2.2 }, uOc: QOC,
      uC1: { value: new THREE.Color() }, uC2: { value: new THREE.Color() } }, vertexShader: RIB_VS, fragmentShader: RIB_FS, ...PREMUL, side: THREE.FrontSide });
    this.mat.userData._fs = this.mat.fragmentShader;
    this.obj = new THREE.Mesh(g, this.mat); this.obj.frustumCulled = false; this.geo = g;
  }
  // 效能：新建或從池子拿出來都走這裡：把所有 uniform、狀態設成這次要的值；第一次 commit 之前什麼都不畫
  init(o) {
    this.closed = !!o.closed; const u = this.mat.uniforms;
    u.uNear.value = 0; u.uT.value = 0; u.uOp.value = 1; u.uFlow.value = o.flow ?? 1; u.uFreq.value = o.freq ?? 3; u.uSharp.value = o.sharp ?? 5; u.uAdd.value = o.add ?? 0.3; u.uCross.value = o.cross ?? 2.2; u.uC1.value.set(o.c1 ?? 0x2f8fd0); u.uC2.value.set(o.c2 ?? 0xd8f6ff);
    resetMat(this.mat); resetMesh(this.obj, o.ro ?? 30); this.geo.setDrawRange(0, 0); this.fresh = true; this.ma = 0; this.pts.fill(0); this.wa.fill(0); return this;
  }
  set(c, j, p, w, a) { const k = c * this.nP + j; this.pts[k * 3] = p.x; this.pts[k * 3 + 1] = p.y; this.pts[k * 3 + 2] = p.z; this.wa[k * 2] = w; this.wa[k * 2 + 1] = a; if (a > this.ma) this.ma = a; }
  commit(t) {
    const P = this.pts, W = this.wa, nP = this.nP, TNI = this.tn, pos = this.pos.array, tan = this.tan.array, wA = this.w.array, aA = this.a.array;   // 效能：直接寫陣列（以前每個頂點呼叫四次 setXYZ／setX）
    for (let c = 0; c < this.nC; c++) for (let j = 0; j < nP; j++) {
      const k = c * nP + j; let j0 = j - 1, j1 = j + 1;
      if (this.closed) { j0 = (j0 + nP - 1) % (nP - 1); j1 = j1 % (nP - 1); if (j === nP - 1) { j0 = nP - 2; j1 = 1; } } else { j0 = Math.max(0, j0); j1 = Math.min(nP - 1, j1); }
      const a = (c * nP + j0) * 3, b = (c * nP + j1) * 3, tx = P[b] - P[a], ty = P[b + 1] - P[a + 1], tz = P[b + 2] - P[a + 2];
      const px = P[k * 3], py = P[k * 3 + 1], pz = P[k * 3 + 2], w = W[k * 2], al = W[k * 2 + 1];
      for (let q = 0; q < TNI; q++) { const v = k * TNI + q, v3 = v * 3; pos[v3] = px; pos[v3 + 1] = py; pos[v3 + 2] = pz; tan[v3] = tx; tan[v3 + 1] = ty; tan[v3 + 2] = tz; wA[v] = w; aA[v] = al; }
    }
    this.pos.needsUpdate = this.tan.needsUpdate = this.w.needsUpdate = this.a.needsUpdate = true;
    this.mat.uniforms.uT.value = t;
    if (this.fresh) { this.fresh = false; this.geo.setDrawRange(0, Infinity); }
    this.obj.visible = this.ma > 0; this.ma = 0;   // 效能：整組寒氣絲的透明度都是 0（還沒出現／已經淡完）→ 整個不畫（結果一樣）
  }
  free() { this.obj.removeFromParent(); if (matOk(this.mat) && poolPut(this.key, this, 12)) return; this.geo.dispose(); }   // 池子滿了只釋放幾何；材質不 dispose（理由見 fxMesh）
}
function ribbons(nC, nP, o = {}) { const key = 'R' + nC + '|' + nP + '|' + (CUR_MOB ? 3 : 4) + '|' + (o.idOff ?? 0); const r = poolGet(key) || new Ribbons(nC, nP, o); r.key = key; return r.init(o); }

// ---------------- 冰屑、星芒、雪、霧團（V0.1.28 classic：以前是朝鏡頭的方形點，改成 instanced 小立體：
//   冰屑＝小球、星芒＝會閃的小亮球、霧團＝有體積的霧球（邊緣用法線淡出＋雜訊）、小冰片＝有厚度的扁菱形晶片，側面看都不會扁掉） ----------------
const PT_GEO = new THREE.IcosahedronGeometry(1, 0), PT_GEOM = new THREE.OctahedronGeometry(1, 0);   // 手機：8 面
// 2 號的小立體：0＝細冰針（拉長、會轉，邊緣青亮）、1＝小火花（細小的青白亮點）、2＝冷灰霧（暗、淡，少量）、3＝黑曜石碎片（扁、黑、邊緣一絲青光）
const PT_VS = `
attribute vec3 iPos; attribute float iSz, iA, iK, iSd;
uniform float uT, uNear, uOp;
varying float vA, vK, vSd; varying vec3 vN, vW, vL;
${NOISE}
mat3 rotY(float a){ float c=cos(a),s=sin(a); return mat3(c,0.,-s, 0.,1.,0., s,0.,c); }
mat3 rotX(float a){ float c=cos(a),s=sin(a); return mat3(1.,0.,0., 0.,c,s, 0.,-s,c); }
void main(){
  float sc = length(modelMatrix[0].xyz);
  vec3 l = position, n = position;
  float r = iSz * .5;
  if (iK < .5 || iK > 2.5) { vec3 sh = iK < .5 ? vec3(.22, 1., .22) : vec3(.55, 1., .12);
    mat3 R = rotY(iSd * 6.28 + uT * 2.5) * rotX(iSd * 9.1 + uT * 1.7); l = R * (position * sh); n = normalize(R * (position / sh)); }
  else if (iK < 1.5) r *= .35;
  vec4 c = modelMatrix * vec4(iPos, 1.); vec3 w = c.xyz + mat3(modelMatrix) * l * r;
  vW = w; vN = normalize(mat3(modelMatrix) * n); vL = position;
  float nf = uNear > 0. ? smoothstep(uNear * .45, uNear, distance(cameraPosition, c.xyz)) : 1.;
  vA = iA * nf; vK = iK; vSd = iSd;
  gl_Position = projectionMatrix * viewMatrix * vec4(w, 1.);
  if (vA * uOp < .003) gl_Position = vec4(2., 2., 2., 1.);   // 效能：淡到看不見的整顆移到畫面外
}`;
const PT_FS = `
uniform float uT, uOp, uOc; uniform vec3 uC, uF1, uF2;
varying float vA, vK, vSd; varying vec3 vN, vW, vL;
${NOISE}
void main(){
  vec3 V = viewDirW(vW); float ndv = abs(dot(normalize(vN), V));
  float a; vec3 c; float add = 0.;
  if (vK < .5) { a = .92; c = mix(vec3(.04, .12, .2), vec3(.7, .95, 1.), pow(1. - ndv, 2.)); add = .2; }
  else if (vK < 1.5) { a = pow(ndv, 2.); c = vec3(.62, .93, 1.); add = .8; }
  else if (vK < 2.5) { // 冷灰霧（暗、淡）
    float e0 = pow(ndv, 1.5);
    if (e0 * vA * uOp < .003) discard;
    vec3 q = vL * 1.4 + vSd * 13.7 + vec3(0., uT * .15, 0.);
    float nq = .5; if (uOc > 0.) nq = mix(.5, vn(q * 2.3 + 4.1), uOc);
    float n = vn(q) * .6 + nq * .4;
    a = e0 * smoothstep(.2, .8, n * .85 + ndv * .4); c = mix(uF1, uF2, smoothstep(.3, .8, n)); add = 0.; }
  else { a = .95; c = mix(vec3(.008, .012, .018), vec3(.25, .62, .82), pow(1. - ndv, 5.)); add = 0.; }
  a *= vA * uOp; if (a < .003) discard;
  gl_FragColor = vec4(knee(c * a), a * (1. - add));
}`;
class Pts {
  constructor(n, o = {}) {
    this.n = n; const g = new THREE.InstancedBufferGeometry(); const PG = CUR_MOB ? PT_GEOM : PT_GEO; g.index = PG.index ? PG.index.clone() : null; g.setAttribute('position', PG.getAttribute('position').clone());   // 效能：整組會留在池子裡重用 → 自己一份頂點（不跟別組共用緩衝區）
    const IA = (k) => new THREE.InstancedBufferAttribute(new Float32Array(n * k), k);
    this.pos = IA(3); this.sz = IA(1); this.al = IA(1); this.k = IA(1); this.sd = IA(1);
    for (const a of [this.pos, this.sz, this.al, this.k]) a.setUsage(THREE.DynamicDrawUsage);
    g.setAttribute('iPos', this.pos); g.setAttribute('iSz', this.sz); g.setAttribute('iA', this.al); g.setAttribute('iK', this.k); g.setAttribute('iSd', this.sd); this.cnt = CUR_MOB ? Math.ceil(n / 2) : n; g.instanceCount = 0;
    for (let i = 0; i < n; i++) this.sd.setX(i, fract(i * 0.6180339 + 0.13));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uNear: { value: 0 }, uT: { value: 0 }, uOp: { value: 1 }, uOc: QOC, uC: { value: new THREE.Color() },
      uF1: { value: new THREE.Color() }, uF2: { value: new THREE.Color() } }, vertexShader: PT_VS, fragmentShader: PT_FS, ...PREMUL });
    this.mat.userData._fs = this.mat.fragmentShader;
    this.obj = new THREE.Mesh(g, this.mat); this.obj.frustumCulled = false; this.geo = g;
  }
  // 效能：新建或從池子拿出來都走這裡；第一次 commit 之前什麼都不畫
  init(o) {
    const u = this.mat.uniforms; u.uNear.value = 0; u.uT.value = 0; u.uOp.value = 1; u.uC.value.set(o.c ?? 0xbfe6ff); u.uF1.value.set(o.f1 ?? 0x1e2a35); u.uF2.value.set(o.f2 ?? 0x5a7286);
    resetMat(this.mat); resetMesh(this.obj, o.ro ?? 34); this.geo.instanceCount = 0; this.any = false;
    this.pos.array.fill(0); this.sz.array.fill(0); this.al.array.fill(0); this.k.array.fill(0); return this;
  }
  set(i, p, size, a, kind = 0) { this.pos.setXYZ(i, p.x, p.y, p.z); this.sz.setX(i, size); this.al.setX(i, a); this.k.setX(i, kind); if (a > 0) this.any = true; }
  commit(t) { this.pos.needsUpdate = this.sz.needsUpdate = this.al.needsUpdate = this.k.needsUpdate = true; this.mat.uniforms.uT.value = t; this.geo.instanceCount = this.cnt;
    this.obj.visible = this.any; this.any = false; }   // 效能：整組的透明度都是 0 → 整個不畫（結果一樣）
  free() { this.obj.removeFromParent(); if (matOk(this.mat) && poolPut(this.key, this, 12)) return; this.geo.dispose(); }   // 池子滿了只釋放幾何；材質不 dispose（理由見 fxMesh）
}
function pts(n, o = {}) { const key = 'P' + n + '|' + (CUR_MOB ? 1 : 0); const q = poolGet(key) || new Pts(n, o); q.key = key; return q.init(o); }

// ---------------- 光暈 ----------------
let _glowTex = null;
function glowTex() {
  if (_glowTex) return _glowTex;
  const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d');
  const g = x.createRadialGradient(64, 64, 0, 64, 64, 64); g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.2, 'rgba(255,255,255,0.55)'); g.addColorStop(0.5, 'rgba(255,255,255,0.14)'); g.addColorStop(1, 'rgba(255,255,255,0)');
  x.fillStyle = g; x.fillRect(0, 0, 128, 128); _glowTex = new THREE.CanvasTexture(c); return _glowTex;
}
// V0.1.28 classic：光暈不再是朝鏡頭的平面貼圖（Sprite），改成體積光球：球心最亮、越靠輪廓越淡（從任何角度看都是一團立體的光）
const GLOW_GEO = new THREE.IcosahedronGeometry(0.5, 2);
const GLOW_VS = `uniform float uNear; varying vec3 vN, vW; varying float vNf; void main(){ vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; vN = normalize(mat3(modelMatrix) * normal);
  vec3 c = (modelMatrix * vec4(0., 0., 0., 1.)).xyz; vNf = uNear > 0. ? smoothstep(uNear * .45, uNear, distance(cameraPosition, c)) : 1.; gl_Position = projectionMatrix * viewMatrix * w; }`;
const GLOW_FS = `uniform vec3 uC; uniform float uOp; varying vec3 vN, vW; varying float vNf; ${NOISE}
void main(){ float ndv = abs(dot(normalize(vN), viewDirW(vW))); float g = pow(ndv, 2.6) * .9 + pow(ndv, 9.) * .6; gl_FragColor = vec4(uC * g * uOp * vNf, 0.); }`;
function glow(col, op, ro) {
  let s = poolGet('GL');
  if (!s) {
    const m = new THREE.ShaderMaterial({ vertexShader: GLOW_VS, fragmentShader: GLOW_FS, transparent: true, opacity: op, blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false });
    m.uniforms = { uNear: { value: 0 }, uC: { value: new THREE.Color(col) }, uOp: { get value() { return m.opacity; } } };
    m.userData._fs = m.fragmentShader;
    const mesh = s = new THREE.Mesh(GLOW_GEO, m); s.frustumCulled = false;   // GLOW_GEO 是共用的，不釋放（以前每個特效結束都把它釋放掉、下一次又重新上傳）
    s.free = () => { mesh.removeFromParent(); if (matOk(m)) poolPut('GL', mesh, 12); };   // 池子滿了：材質不 dispose（理由見 fxMesh）
  }
  const m = s.material; m.uniforms.uC.value.set(col); m.uniforms.uNear.value = 0; m.opacity = op; resetMat(m); resetMesh(s, ro); return s;
}
// 效能：亮度是 0 的光球整顆不畫（加 0 上去本來就沒差）
const glowOp = (s, v) => { s.material.opacity = v; s.visible = v > 0; };

// ---------------- 符文法陣（XZ 平面，半徑 1；縮放決定大小） ----------------
//   全部是用 fwidth 算的細線（約 1 px、硬邊）：外圈雙線、刻字環（每格隨機幾筆的符文）、內圈雙線；
//   uMode＝0：完整法陣（再加八芒星＝兩個正方形、16 條放射線、中心小圈）；1：只有外圈刻字環（元素球旁邊的符文環）
//   uR＝目前展開到的半徑（0～1.1，波前那一圈稍亮）；uSpin＝刻字環轉動；法陣裡面淡淡壓暗一層（亮背景上也看得到）
const RUNE_FS = `
uniform float uT, uOp, uR, uMode, uSpin; uniform vec3 uC;
varying vec2 vP;
${NOISE}
float segD(vec2 p, vec2 a, vec2 b){ vec2 pa = p - a, ba = b - a; float h = clamp(dot(pa, ba) / dot(ba, ba), 0., 1.); return length(pa - ba * h); }
void main(){
  float r = length(vP);
  if (r > 1.01 || r > uR + .02 || (uMode > .5 && r < .62)) discard;
  float px = max(fwidth(r), 1e-4), an = atan(vP.y, vP.x), L = 0.;
  L = max(L, 1. - smoothstep(.004, .004 + px * 1.2, abs(r - .985)));
  L = max(L, 1. - smoothstep(.0025, .0025 + px * 1.2, abs(r - .945)));
  L = max(L, 1. - smoothstep(.0025, .0025 + px * 1.2, abs(r - .7)));
  L = max(L, 1. - smoothstep(.004, .004 + px * 1.2, abs(r - .655)));
  float ga = an / 6.2832 * 28. + uSpin, cell = floor(ga); vec2 g = vec2(fract(ga) - .5, (r - .72) / .2 - .5);
  if (abs(g.y) < .5) {
    float h = h21(vec2(cell, 3.7)), h2 = fract(h * 7.13), h3 = fract(h * 13.7);
    vec2 gp = vec2(g.x * .9, g.y);
    float d = segD(gp, vec2(0., -.3), vec2(0., .3));
    d = min(d, segD(gp, vec2(0., .3), vec2(h > .5 ? .22 : -.22, .08)));
    if (h2 > .33) d = min(d, segD(gp, vec2(0., -.04), vec2(h2 > .66 ? .22 : -.22, -.28)));
    if (h3 > .6) d = min(d, segD(gp, vec2(-.18, h3 > .8 ? .12 : -.12), vec2(.18, h3 > .8 ? .12 : -.12)));
    L = max(L, (1. - smoothstep(.016, .016 + px * 6., d)) * .9);
  }
  float fill = 0.;
  if (uMode < .5) {
    vec2 p = vP, p2 = vec2(p.x + p.y, p.x - p.y) * .70710678;
    float sq = min(abs(max(abs(p.x), abs(p.y)) - .45), abs(max(abs(p2.x), abs(p2.y)) - .45));
    L = max(L, 1. - smoothstep(.003, .003 + px * 1.2, sq));
    float sd = abs(fract(an / 6.2832 * 16. + .5) - .5) * 6.2832 / 16. * r;
    L = max(L, (1. - smoothstep(.002, .002 + px * 1.2, sd)) * step(.13, r) * step(r, .655) * .6);
    L = max(L, 1. - smoothstep(.003, .003 + px * 1.2, abs(r - .24)));
    L = max(L, 1. - smoothstep(.003, .003 + px * 1.2, abs(r - .12)));
    fill = .16 * smoothstep(1., .9, r);
  }
  float front = exp(-abs(r - uR) / .025) * step(r, uR + .02) * step(uR, 1.);
  float la = clamp(L * (1. + front * .8), 0., 1.) * uOp;
  float fa = (fill + front * .12) * uOp;
  float a = max(la, fa);
  if (a < .003) discard;
  gl_FragColor = vec4(knee(uC * (la + front * .25 * uOp)), a);
}`;
function runeDisc(ro, seg, mode) {
  const g = geoC('rune' + seg, () => { const g = new THREE.CircleGeometry(1.03, seg); g.rotateX(-Math.PI / 2); return g; });
  return fxMesh('RUNE', g, () => new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 1 }, uR: { value: 1.1 }, uMode: { value: 0 }, uSpin: { value: 0 }, uC: { value: new THREE.Color(0x8fe2ff) } },
    vertexShader: `varying vec2 vP; void main(){ vP = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }`, fragmentShader: RUNE_FS, ...PREMUL, side: THREE.DoubleSide }),
    u => { u.uT.value = 0; u.uOp.value = 1; u.uR.value = 1.1; u.uMode.value = mode; u.uSpin.value = 0; u.uC.value.set(0x8fe2ff); }, ro);
}

// ---------------- 地面結霜（2026-12-10 允許地面效果）：硬邊的冰板＋細亮的冰裂線 ----------------
//   貼地平面（離地 0.012、polygonOffset、做深度測試＝不會蓋到怪物），畫在符文法陣（離地 0.03）底下：
//   地面被凍成一塊塊有稜角的冰板（Voronoi 格），格與格之間是 fwidth 算的 1 px 細冰裂線（跟法陣同一種硬邊細線、但比法陣暗，主角還是法陣）；
//   每塊冰板有自己的斜面 → 隨視角閃一下反光，板內有細的結晶條紋；外緣是一格一格的鋸齒（不是正圓）
//   展開：波前經過時整塊冰板出現；退去：每塊冰板各自縮小消失（硬邊，不是糊糊地變淡）
//   uMob＝1：手機不算條紋與反光（uniform 分支，同一個 program）；uNear＝近鏡頭淡出（autoNear 會填）
const GFROST_FS = `
uniform float uT, uOp, uR, uMax, uNear, uMob;
varying vec2 vP; varying vec3 vW;
${NOISE}
vec2 h22(vec2 p){ return vec2(h21(p), h21(p + 19.19)); }
void main(){
  float nf = uNear > 0. ? smoothstep(uNear * .45, uNear, distance(cameraPosition, vW)) : 1.;
  if (nf < .003) discard;
  vec2 gp = vP / uMax * 7.; vec2 gi = floor(gp), gf = fract(gp);
  float d1 = 8., d2 = 8.; vec2 c1 = vec2(0.), f1 = vec2(0.);
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) { vec2 o = vec2(float(i), float(j)); vec2 pt = o + h22(gi + o) * .8 + .1; float d = length(pt - gf);
    if (d < d1) { d2 = d1; d1 = d; c1 = gi + o; f1 = pt; } else if (d < d2) d2 = d; }
  float ch = h21(c1 + 3.1), ch2 = h21(c1 + 8.7);
  vec2 cp = (gi + f1) / 7.;   // 這塊冰板中心（以 uMax 為 1）
  float cr = length(cp);
  if (cr > uR / uMax * (.86 + .24 * ch)) discard;   // 波前還沒到這塊板／外緣鋸齒
  float ret = clamp((1. - uOp) * 1.5 - ch2 * .5, 0., 1.);   // 退去：每塊板各自縮小
  float bd = d2 - d1, px = max(fwidth(bd), 1e-4);
  if (bd < ret * .9) discard;   // 從邊往中心縮＝退的時候還是有稜角的多邊形
  float crack = 1. - smoothstep(.03, .03 + px * 1.3, bd - ret * .9);
  float shade = .55 + .45 * ch;   // 每塊板亮度不同＝有稜角的冰面
  float glint = 0., stri = 0.;
  if (uMob < .5) {
    float sa = ch * 6.2832; vec2 sd = vec2(cos(sa), sin(sa));
    float sp = dot(gf, sd) * 9. + ch2 * 4., sw = max(fwidth(sp), 1e-4);
    stri = (1. - smoothstep(.04, .04 + sw * 1.3, abs(fract(sp) - .5))) * step(.55, ch2) * .35;   // 板內細結晶條紋（硬邊）
    vec3 V = viewDirW(vW), n = normalize(vec3((ch - .5) * .7, 1., (ch2 - .5) * .7));
    glint = pow(max(dot(reflect(-V, n), normalize(vec3(-.3, 1., .4))), 0.), 40.) + pow(max(0., sin(uT * 3. + ch * 30.)), 30.) * .25;
  }
  float edgeL = smoothstep(.75, .95, cr / max(uR / uMax, 1e-3));   // 外圈的板稍亮（霜正往外長）
  float fill = (.03 + .09 * shade * step(.3, ch) + .05 * edgeL) * nf, ln = (crack * .5 + stri * .3) * nf;   // 有些板只剩裂線（不是整片蓋滿）
  float a = clamp(fill + ln * .6, 0., 1.);
  vec3 col = vec3(.62, .78, .9) * fill * (.8 + .4 * shade) + vec3(.55, .9, 1.) * ln + vec3(.85, .97, 1.) * glint * .6 * nf;
  gl_FragColor = vec4(knee(col), a);
}`;
function groundFrost(maxR, ro, seg, mobile) {
  const g = geoC('gfr' + maxR + '|' + seg, () => { const g = new THREE.CircleGeometry(maxR * 1.12, seg); g.rotateX(-Math.PI / 2); g.translate(0, .012, 0); return g; });
  return fxMesh('GFROST', g, () => new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 1 }, uR: { value: 0 }, uMax: { value: maxR }, uNear: { value: 0 }, uMob: { value: 0 } },
    vertexShader: `varying vec2 vP; varying vec3 vW; void main(){ vP = position.xz; vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`, fragmentShader: GFROST_FS, ...PREMUL,
    depthTest: true, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }),
    u => { u.uT.value = 0; u.uOp.value = 1; u.uR.value = 0; u.uMax.value = maxR; u.uNear.value = 0; u.uMob.value = mobile ? 1 : 0; }, ro);
}

// 近鏡頭淡出（V0.1.28，從 V0.1.27 移植）：模組自己用「物件世界縮放」換算，離鏡頭 < 0.6 個區域單位的部分淡掉；有 opts.nearFade 取較大值
const NEAR_K = 0.6, _ws = new V3();
function autoNear(obj, opts) {
  obj.updateWorldMatrix(true, false); obj.getWorldScale(_ws);
  const n = Math.max(opts.nearFade || 0, NEAR_K * _ws.x); if (obj.userData._near === n) return; obj.userData._near = n;
  obj.traverse(o => { const ms = Array.isArray(o.material) ? o.material : o.material ? [o.material] : []; for (const m of ms) if (m.uniforms && m.uniforms.uNear) m.uniforms.uNear.value = n; });
}
// ---------------- 小工具 ----------------
const _q = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _v = new V3(), _v2 = new V3(), _v3 = new V3(), _e = new THREE.Euler();
// 世界方向 → obj 的區域座標
function localDir(obj, dir, out) { obj.getWorldQuaternion(_q2); return out.copy(dir).applyQuaternion(_q2.invert()).normalize(); }
function perpBasis(d, a, b) { a.copy(Math.abs(d.y) < .9 ? UP : X1).cross(d).normalize(); b.crossVectors(d, a).normalize(); }

// =====================================================================
// 1. 元素物件：符文冰星（八芒星冰刃＋兩圈慢轉的符文環＋繞行的細光絲＋黑曜石碎片）
// =====================================================================
export function createOrb(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const geo = geoC('star' + (mobile ? 1 : 0), () => starGeo(mobile));   // 效能：形狀固定，只建一次、所有冰球共用
  const halo = glow(0x3f9fff, 0.16, ro - 2); halo.scale.setScalar(1.2); obj.add(halo);
  const spin = new THREE.Group(); obj.add(spin);
  const ice = makeIce(geo, ro + 2, { mobile, ns: 1.3 }); spin.add(ice);
  // 符文環（像陀螺儀：一圈正面、一圈斜的；手機只有一圈）
  const gyro = new THREE.Group(); obj.add(gyro);
  const rA = runeDisc(ro + 1, mobile ? 48 : 72, 1); rA.scale.setScalar(.6); rA.rotation.x = Math.PI / 2; gyro.add(rA);
  const rB = mobile ? null : runeDisc(ro + 1, 72, 1); if (rB) { rB.scale.setScalar(.52); rB.rotation.set(.35, 0, .5); gyro.add(rB); }
  // 繞行的細光絲（不同傾角的圓弧，像星軌）
  const r = mulberry32(99);
  const nM = mobile ? 3 : 5, fil = ribbons(nM, 28, { ro: ro + 3, flow: 1.5, freq: 3, sharp: 9, add: .55, cross: .35 }); obj.add(fil.obj);
  const M = Array.from({ length: nM }, () => { const n = randDir(r), e1 = new V3(), e2 = new V3(); perpBasis(n, e1, e2); return { e1, e2, a: r(), b: r(), R: .44 + r() * .16 }; });
  // 繞轉的黑曜石碎刃
  const nSh = mobile ? 4 : 7, sh = makeShards('bl21', () => shardGeo(21), nSh, ro + 6, { mobile, dark: true }); obj.add(sh.obj);
  const SH = Array.from({ length: nSh }, () => [r(), r(), r(), r()]);
  // 細碎：黑片、冰針、火花（緩緩飄）
  const nD = mobile ? 16 : 32, dust = pts(nD, { ro: ro + 8 }); obj.add(dust.obj);
  const D = Array.from({ length: nD }, () => [r(), r(), r(), r(), r()]);
  // 飛行：往後拉的直線光絲（速度線）＋黑片
  const nL = mobile ? 3 : 6, trail = ribbons(nL, 18, { ro: ro - 1, flow: 4, freq: 2.5, sharp: 8, add: .5, cross: .7, idOff: 10 }); obj.add(trail.obj);
  const TL = Array.from({ length: nL }, () => [r(), r(), r()]);
  const nT = mobile ? 24 : 48, tdust = pts(nT, { ro: ro + 7 }); obj.add(tdust.obj);
  const TS = Array.from({ length: nT }, () => [r(), r(), r(), r()]);
  let fly = 0; const ld = new V3(1, 0, 0), pa = new V3(), pb = new V3(), p = new V3();
  return fxApi(obj, (t, dt = 1 / 60, st = {}) => {
    const heat = st.heat ?? .5, live = .9 + .1 * Math.sin(t * 2.3) + .1 * heat;
    fly = clamp(fly + (st.flying ? 1 : -1) * dt * 5, 0, 1);
    if (st.dir) localDir(obj, st.dir, ld);
    spin.rotation.set(.1 * Math.sin(t * .7), .55 * Math.sin(t * .35) + t * .12, .06 * Math.sin(t * .9));
    ice.userData.set(1, live);
    glowOp(halo, .12 + .05 * Math.sin(t * 2.3) + .06 * heat);
    gyro.rotation.set(.2 * Math.sin(t * .4), .4 * Math.sin(t * .27), 0);
    rA.material.uniforms.uSpin.value = t * .8; rA.material.uniforms.uOp.value = .85 * (1 - fly * .6);
    if (rB) { rB.material.uniforms.uSpin.value = -t * 1.1; rB.material.uniforms.uOp.value = .6 * (1 - fly * .6); }
    for (let c = 0; c < nM; c++) { const o = M[c], ph = fract(t * .3 + o.a);
      for (let j = 0; j < 28; j++) { const u = j / 27, ang = o.a * 6.28 + t * (1.1 + .8 * o.b) + u * 2.4;
        p.copy(o.e1).multiplyScalar(Math.cos(ang) * o.R).addScaledVector(o.e2, Math.sin(ang) * o.R);
        fil.set(c, j, p, .007 + .004 * Math.sin(u * Math.PI), Math.pow(u, 1.5) * sstep(0, .2, ph) * sstep(1, .75, ph) * (1 - fly * .6)); } }
    fil.commit(t);
    for (let i = 0; i < nSh; i++) { const [a, b, c, d] = SH[i], ang = a * 6.28 + t * (.5 + .4 * b), rad = .56 + .14 * c;
      p.set(Math.cos(ang) * rad, (d - .5) * .5 + .05 * Math.sin(t * 1.3 + i), Math.sin(ang) * rad);
      _e.set(t * (1 + b) + a * 6, t * .7 + c * 6, d * 6); _q.setFromEuler(_e); sh.set(i, p, _q, .5 + .35 * c, (1 - fly * .5)); }
    sh.commit();
    for (let i = 0; i < nD; i++) { const [a, b, c, d, e] = D[i], ph = fract(b + t * (.1 + .08 * c)), ang = a * 6.28 + t * (.2 + .3 * d) * (e > .5 ? 1 : -1), rad = .4 + .35 * c;
      p.set(Math.cos(ang) * rad, .45 - ph * .95, Math.sin(ang) * rad);
      const k = i % 3 === 0 ? 1 : i % 3 === 1 ? 3 : 0, env = sstep(0, .2, ph) * sstep(1, .75, ph);
      dust.set(i, p, k === 1 ? .05 : k === 3 ? .03 + .025 * d : .035 + .02 * d, env * (k === 1 ? Math.pow(Math.max(0, Math.sin(t * (2 + 3 * d) + e * 30)), 6) : .85), k); }
    dust.commit(t);
    trail.obj.visible = tdust.obj.visible = fly > .01;
    if (fly > .01) { perpBasis(ld, pa, pb);
      for (let c = 0; c < nL; c++) { const [a, b, cc] = TL[c], ang = a * 6.28, rad = .08 + .3 * b, Lc = 1.3 + 1.1 * cc;
        for (let j = 0; j < 18; j++) { const u = j / 17;
          p.copy(ld).multiplyScalar(-.25 - Lc * u).addScaledVector(pa, Math.cos(ang) * rad * (.6 + .4 * u)).addScaledVector(pb, Math.sin(ang) * rad * (.6 + .4 * u));
          trail.set(c, j, p, .008 + .006 * (1 - u), fly * sstep(0, .08, u) * Math.pow(1 - u, 1.3) * .95); } }
      trail.commit(t);
      for (let i = 0; i < nT; i++) { const [a, b, c, d] = TS[i], ph = fract(a + t * (1.4 + c)), L = .2 + ph * 2, rad = (.08 + .3 * ph) * b, ang = d * 6.28 + ph * 2;
        p.copy(ld).multiplyScalar(-L).addScaledVector(pa, Math.cos(ang) * rad).addScaledVector(pb, Math.sin(ang) * rad);
        const k = i % 4 === 0 ? 1 : i % 2 ? 3 : 0; tdust.set(i, p, k === 1 ? .05 : .03 + .03 * c, fly * (1 - ph) * .9, k); }
      tdust.commit(t); }
    return true;
  }, [halo, ice, rA, ...(rB ? [rB] : []), fil, sh, dust, trail, tdust]);
}

// =====================================================================
// 2. 子彈：鋸齒冰刃箭（往 dir 飛，後面拖細直的青色光絲與黑片）
// =====================================================================
export function createBolt(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const body = new THREE.Group(); obj.add(body);   // 區域 +X ＝ 飛行方向
  const geo = geoC('bolt2', () => { const B = new GeoB();   // 效能：形狀固定，只建一次
    blade(B, { r: 0.075, h: 0.5, tt: 0.5, tb: 0.16, pos: new V3(0, 0, 0), dir: X1, seed: 41, twist: 0, flat: .36 });
    // 倒鉤：兩側往後斜的小刃（箭頭的鋸齒），上下一對、前後兩排
    for (const [x, L, rr] of [[.16, .2, .036], [-.04, .24, .04], [-.22, .2, .034]]) for (const sd of [1, -1]) {
      const d = new V3(-1, sd * .62, 0).normalize(); blade(B, { r: rr, h: L * .3, tt: L * .55, tb: L * .1, pos: new V3(x, sd * .03, 0).addScaledVector(d, L * .25), dir: d, seed: 42 + x * 10 + sd, twist: 0, flat: .35 }); }
    for (const sd of [1, -1]) { const d = new V3(-1, 0, sd * .5).normalize(); blade(B, { r: .03, h: .06, tt: .12, tb: .02, pos: new V3(-.1, 0, sd * .025).addScaledVector(d, .05), dir: d, seed: 48 + sd }); }
    return B.build(); });
  const roll = new THREE.Group(); body.add(roll);
  const ice = makeIce(geo, ro + 3, { mobile, ns: 1.5 }); roll.add(ice);
  const tip = glow(0x9fe2ff, .2, ro + 8); tip.scale.setScalar(.2); tip.position.set(.74, 0, 0); body.add(tip);
  const nC = mobile ? 4 : 8, lines = ribbons(nC, 16, { ro, flow: 5, freq: 3, sharp: 8, add: .55, cross: .6 }); body.add(lines.obj);
  const rr = mulberry32(7), LN = Array.from({ length: nC }, () => [rr(), rr(), rr()]);
  const nT = mobile ? 24 : 50, pt = pts(nT, { ro: ro + 9 }); body.add(pt.obj);
  const TS = Array.from({ length: nT }, () => [rr(), rr(), rr(), rr()]);
  const d = new V3(1, 0, 0), p = new V3();
  if (opts.dir) d.copy(opts.dir);
  const Lt = 2.2;
  return fxApi(obj, (t, dt = 1 / 60, st = {}) => {
    if (st.dir) localDir(obj, st.dir, d); else if (opts.dir) localDir(obj, opts.dir, d);
    body.quaternion.setFromUnitVectors(X1, d);
    roll.rotation.x = t * 3;
    glowOp(tip, .16 + .06 * Math.sin(t * 30)); ice.userData.set(1, .9);
    for (let c = 0; c < nC; c++) { const [a, b, cc] = LN[c], ang = a * 6.28 + t * .5, rad = .03 + .13 * b, Lc = Lt * (.55 + .45 * cc);
      for (let j = 0; j < 16; j++) { const u = j / 15;
        p.set(-.12 - u * Lc, Math.cos(ang) * rad * (.5 + .5 * u), Math.sin(ang) * rad * (.5 + .5 * u));
        lines.set(c, j, p, .005 + .005 * (1 - u), sstep(0, .06, u) * Math.pow(1 - u, 1.2) * (.7 + .3 * cc)); } }
    lines.commit(t);
    for (let i = 0; i < nT; i++) { const [a, b, c, e] = TS[i], ph = fract(a + t * (1.8 + 1.4 * c)), x = -.15 - ph * Lt * (.5 + .5 * b), rad = (.03 + .26 * ph) * Math.sqrt(b), ang = e * 6.28 + ph * 2;
      p.set(x, Math.cos(ang) * rad, Math.sin(ang) * rad);
      const k = i % 4 === 0 ? 1 : i % 3 === 0 ? 0 : 3; pt.set(i, p, k === 1 ? .05 : k === 0 ? .04 + .02 * c : .025 + .03 * c, (1 - ph) * (.75 + .25 * e), k); }
    pt.commit(t);
    return true;
  }, [ice, tip, lines, pt]);
}

// =====================================================================
// 3. 命中爆炸（約 0.5 秒）：一叢冰刃瞬間往上往外刺開（概念圖第 3 格）→ 碎成小冰刃＋黑片四散，放射細光絲、一圈細的衝擊線
// =====================================================================
export function createExplosion(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 0.55;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 123);
  const fl = glow(0xcff0ff, .55, ro + 12); obj.add(fl);
  // 冰刃花：長刃往上、往外刺
  const B = new GeoB(), nB = mobile ? 7 : 12;
  for (let i = 0; i < nB; i++) { const d = randDir(r); d.y = Math.abs(d.y) * 1.3 + .2; d.normalize(); const L = .3 + r() * .32; bladeOut(B, d, L, .03 + r() * .025, 200 + i, { gap: .02 }); }
  const bloomGeo = B.build('bloom2'), bloom = makeIce(bloomGeo, ro + 3, { mobile, prepass: false, ns: 1.4 }); obj.add(bloom);
  // 碎冰刃（尖端朝飛行方向）
  const nS = mobile ? 12 : 24, sh = makeShards('bl77', () => shardGeo(77), nS, ro + 4, { mobile }); obj.add(sh.obj); sh.mats.forEach(m => m.uniforms.uGlow.value = .85);
  const S = Array.from({ length: nS }, () => { const d = randDir(r); d.y = Math.abs(d.y) * .8 + .1; d.normalize(); return { d, v: 2.2 + r() * 2.6, s: .5 + r() * 1.0, ax: d.clone(), w: 4 + r() * 8, q0: new THREE.Quaternion().setFromUnitVectors(UP, d) }; });
  // 黑片、冰針、火花
  const nP = mobile ? 26 : 52, pt = pts(nP, { ro: ro + 2 }); obj.add(pt.obj);
  const F = Array.from({ length: nP }, () => ({ d: randDir(r), a: r(), b: r(), c: r() }));
  // 放射細光絲＋一圈水平的細衝擊線
  const nR = mobile ? 8 : 14, rays = ribbons(nR, 8, { ro: ro + 6, flow: 0, freq: 1.5, sharp: 8, add: .6, cross: 0 }); obj.add(rays.obj);
  const RD = Array.from({ length: nR }, () => { const d = randDir(r); d.y = d.y * .6 + .2; return { d: d.normalize(), l: .3 + r() * .5, v: .8 + r() * .6 }; });
  const ring = ribbons(1, 48, { ro: ro + 1, closed: true, flow: 3, freq: 14, sharp: 7, add: .5, cross: .4, idOff: 3 }); obj.add(ring.obj);
  // 碎片往外飛的範圍上限（相對鏡頭距離）：森林裡主程式把爆炸放很大，碎片會飛到鏡頭前蓋住畫面 → 飛散半徑 ≤ 鏡頭距離 30%（同 classic）
  { const _cp = new V3(), _hp = new V3(), _hs = new V3();
    sh.obj.children[0].onBeforeRender = (rd, sc, cam) => { obj.getWorldPosition(_hp); cam.getWorldPosition(_cp); obj.getWorldScale(_hs);
      const k = Math.min(1, 0.3 * _hp.distanceTo(_cp) / Math.max(1.4 * _hs.x, 1e-6)); sh.obj.scale.setScalar(k); pt.obj.scale.setScalar(k); rays.obj.scale.setScalar(k); }; }
  const p = new V3(), q = new THREE.Quaternion();
  return fxApi(obj, t => { autoNear(obj, opts);
    const k = t / dur;
    fl.scale.setScalar(.5 + 1.2 * easeOut(k * 3)); glowOp(fl, .55 * Math.pow(1 - clamp(k * 7, 0, 1), 2));   // 白閃 < 0.08 秒、很克制
    const bs = easeOut(k * 9) * (1.08 - sstep(.12, .4, k) * .2); bloom.scale.setScalar(Math.max(bs, 1e-3)); bloom.userData.set(1 - sstep(.18, .4, k), 1.2);
    for (let i = 0; i < nS; i++) { const o = S[i], kk = 4, dist = o.v / kk * (1 - Math.exp(-kk * t));
      p.copy(o.d).multiplyScalar(.1 + dist); p.y -= 2.2 * t * t;
      _q.setFromAxisAngle(o.ax, o.w * t); q.copy(_q).multiply(o.q0);
      sh.set(i, p, q, o.s * (1 - sstep(.65, 1, k) * .8) * sstep(0, .08, k), 1 - sstep(.7, 1, k)); }
    sh.commit();
    for (let i = 0; i < nP; i++) { const o = F[i], e = easeOut(k * 1.4); p.copy(o.d).multiplyScalar((.15 + 1.2 * e) * (.45 + .6 * o.a)); p.y -= .45 * k * k;
      const kind = i % 5 === 0 ? 1 : i % 5 === 1 ? 0 : 3;
      pt.set(i, p, kind === 1 ? .05 : kind === 0 ? .05 + .03 * o.b : .03 + .045 * o.b, (1 - sstep(.5, 1, k)) * sstep(0, .04, k) * (kind === 1 ? .6 + .4 * Math.abs(Math.sin(t * 40 + i)) : 1), kind); }
    pt.commit(t);
    for (let c = 0; c < nR; c++) { const o = RD[c], e = easeOut(k * 2.4) * o.v;
      for (let j = 0; j < 8; j++) { const u = j / 7; p.copy(o.d).multiplyScalar(.1 + e * (.25 + o.l * u)); rays.set(c, j, p, .006 + .006 * (1 - u), Math.sin(u * Math.PI) * (1 - sstep(.2, .55, k)) * .95); } }
    rays.commit(t);
    { const rf = .2 + 1.0 * easeOut(k * 1.6), op = (1 - sstep(.3, .85, k)) * sstep(0, .04, k);
      for (let j = 0; j < 48; j++) { const a = j / 47 * Math.PI * 2; p.set(Math.cos(a) * rf, -.05 + .02 * Math.sin(a * 5), Math.sin(a) * rf); ring.set(0, j, p, .012 + .01 * (1 - k), op * .9); }
      ring.commit(t); }
    return t < dur + .05;
  }, [fl, sh, bloom, { free: () => geoFree(bloomGeo) }, pt, rays, ring]);
}

// =====================================================================
// 4. 大範圍爆發（約 1 秒）：地面展開的符文法陣＋一圈圈刺出的冰刃（中心一叢高冰刃，概念圖第 4 格）＋細的衝擊線
// =====================================================================
export function createNova(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 1.0, R = 2.2;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 321);
  const rune = runeDisc(ro, mobile ? 64 : 128, 0); rune.scale.setScalar(R * 1.05); rune.position.y = .03; obj.add(rune);
  const gfr = groundFrost(R * 1.05, ro - 2, mobile ? 32 : 48, mobile); obj.add(gfr);   // 地面結霜（在法陣底下）
  const fl = glow(0xd8f2ff, .5, ro + 12); fl.position.y = .3; obj.add(fl);
  // 冰刃：中心一叢＋4 圈
  const SP = [];
  for (let i = 0; i < (mobile ? 5 : 7); i++) { const a = r() * 6.28, rr = .04 + r() * .14; SP.push({ pos: new V3(Math.cos(a) * rr, 0, Math.sin(a) * rr), a, rr, h: i === 0 ? 1.75 : 1.0 + r() * .6, w: i === 0 ? 1.3 : .8 + r() * .4, tilt: i === 0 ? .02 : .12 + r() * .25, tw: r() * 6, side: 0 }); }
  const rings = mobile ? [[.5, 7], [.95, 10], [1.5, 13], [2.0, 15]] : [[.5, 9], [.95, 14], [1.45, 19], [1.95, 24]];
  for (const [rad, n] of rings) for (let i = 0; i < n; i++) { const a = (i + r() * .6) / n * Math.PI * 2, rr = rad + (r() - .5) * .22;
    SP.push({ pos: new V3(Math.cos(a) * rr, 0, Math.sin(a) * rr), a, rr, h: (1.25 - rr * .38) * (.5 + .7 * r()), w: .45 + r() * .4, tilt: .2 + r() * .45, tw: r() * 6, side: (r() - .5) * .5 }); }
  for (const o of SP) o.q = new THREE.Quaternion().setFromAxisAngle(_v.set(-Math.sin(o.a), 0, Math.cos(o.a)), -o.tilt).multiply(_q.setFromAxisAngle(UP, o.tw)).multiply(_q2.setFromAxisAngle(X1, o.side * .4));
  const spikes = makeShards('bsp51', () => spikeGeo(51), SP.length, ro + 4, { mobile, ns: 1.2 }); obj.add(spikes.obj); spikes.mats.forEach(m => m.uniforms.uGlow.value = .8);
  // 往上噴的黑片、冰針、火花＋很少量的冷灰霧
  const nF = mobile ? 4 : 8, nD = mobile ? 56 : 110, pt = pts(nF + nD, { ro: ro + 8, f1: 0x1e2a35, f2: 0x5a7286 }); obj.add(pt.obj);
  const F = Array.from({ length: nF + nD }, () => [r(), r(), r(), r()]);
  const wave = ribbons(2, 65, { ro: ro + 2, closed: true, flow: 2, freq: 18, sharp: 7, add: .5, cross: .45 }); obj.add(wave.obj);
  const p = new V3(), sv = new V3();
  const front = t => R * 1.05 * easeOut(t / .6);
  return fxApi(obj, t => { autoNear(obj, opts);
    const k = t / dur, rf = front(t), fade = 1 - sstep(.7, 1, k);
    { const u = rune.material.uniforms; u.uR.value = rf / (R * 1.05); u.uOp.value = fade * sstep(0, .05, t); u.uSpin.value = t * .6; u.uT.value = t; rune.visible = u.uOp.value > 0; }
    { const u = gfr.material.uniforms; u.uR.value = rf; u.uOp.value = fade; u.uT.value = t; gfr.visible = fade > 0; }
    fl.scale.setScalar(1 + 2 * easeOut(k * 4)); glowOp(fl, .5 * Math.pow(1 - clamp(k * 10, 0, 1), 2));
    SP.forEach((o, i) => { const t0 = (o.rr / (R * 1.05)); const ta = .6 * (1 - Math.cbrt(1 - t0));
      const e = t - ta; let g = 0; if (e > 0) g = e < .1 ? easeOut(e / .1) * 1.1 : 1.1 - .1 * sstep(.1, .2, e);
      const down = sstep(.92 * dur - ta * .3 - .25, dur, t);
      const hh = o.h * g * (1 - down * .9);
      sv.set(o.w * (.6 + .4 * Math.min(g, 1)), Math.max(hh, 1e-3), o.w * (.6 + .4 * Math.min(g, 1)));
      spikes.setS(i, o.pos, o.q, sv, e > 0 ? 1 - down : 0); });
    spikes.commit();
    for (let c = 0; c < 2; c++) { const rr = rf * (c ? .9 : 1), y = c ? .14 : .05;
      for (let j = 0; j < 65; j++) { const a = j / 64 * Math.PI * 2; p.set(Math.cos(a) * rr, y, Math.sin(a) * rr); wave.set(c, j, p, c ? .012 : .02, (1 - sstep(.35, .8, k)) * (c ? .6 : .95)); } }
    wave.commit(t);
    for (let i = 0; i < nF + nD; i++) { const [a, b, c, d] = F[i], ang = a * 6.28;
      if (i < nF) { const rr = rf * (.8 + .25 * b); p.set(Math.cos(ang) * rr, .12 + .2 * c * k, Math.sin(ang) * rr); pt.set(i, p, (.4 + .4 * c) * (.7 + .5 * k), (1 - sstep(.4, 1, k)) * sstep(0, .1, k) * .35, 2); }
      else { const ta = .6 * (1 - Math.cbrt(1 - b * .95)), e = Math.max(0, t - ta), rr = b * R + e * (.6 + c), y = e * (2.6 + 2 * d) - 4.5 * e * e;
        p.set(Math.cos(ang) * rr, Math.max(y, 0), Math.sin(ang) * rr); const kind = i % 5 === 0 ? 1 : i % 3 === 0 ? 0 : 3;
        pt.set(i, p, kind === 1 ? .06 : kind === 0 ? .06 + .04 * d : .04 + .05 * d, e > 0 ? (1 - sstep(.55, 1, k)) * (y > -.05 ? 1 : 0) : 0, kind); } }
    pt.commit(t);
    return t < dur + .05;
  }, [rune, gfr, fl, spikes, pt, wave]);
}

// =====================================================================
// 5. 元素柱（2 秒，高約 3）：地面刺出的一大叢冰刃（概念圖第 5 格），腳下符文法陣、往上盤繞的細光絲；最後碎成冰刃與黑片
// =====================================================================
export function createPillar(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 2.0;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 555);
  const defs = [{ r: .26, h: 2.1, tt: 1.0, x: 0, z: 0, tilt: 0 }];
  const nC = mobile ? 8 : 14;
  for (let i = 1; i < nC; i++) { const outer = i > (nC - 1) * .45, a = i * 2.39996 + r() * .3, d = outer ? .5 + r() * .3 : .2 + r() * .16, hh = outer ? .6 + r() * .7 : 1.4 + r() * .8;
    const rad = outer ? .09 + r() * .07 : .14 + r() * .08;
    defs.push({ r: rad, h: hh, tt: rad * (3.5 + 1.5 * r()), x: Math.cos(a) * d, z: Math.sin(a) * d, tilt: (outer ? .45 + r() * .4 : .1 + r() * .18), a }); }
  // 效能：所有冰刃的頂點放進同一個幾何（一次上傳、緩衝區從池子重用），每根只畫自己那一段（菱形斷面：每根 48 個頂點）
  const CB = new GeoB(); defs.forEach((o, i) => blade(CB, { r: o.r, h: o.h, tt: o.tt, flatBase: true, seed: 600 + i, flat: i === 0 ? .7 : .5, taper: .85, jit: .08 }));
  const cgeo = CB.build('pil2'), cv = geoViews(cgeo, 48);
  const crys = defs.map((o, i) => {
    const m = makeIce(cv[i], ro + 4 + (i % 3) * 3, { mobile, ns: .7 }); m.position.set(o.x, -.05, o.z);
    if (o.tilt) m.quaternion.setFromAxisAngle(new V3(-Math.sin(o.a), 0, Math.cos(o.a)), -o.tilt);
    m.userData.base = m.quaternion.clone(); obj.add(m); return m; });
  const rune = runeDisc(ro, mobile ? 48 : 96, 0); rune.scale.setScalar(1.5); rune.position.y = .03; obj.add(rune);
  const gfr = groundFrost(1.5, ro - 2, mobile ? 32 : 48, mobile); obj.add(gfr);   // 地面結霜（在法陣底下）
  // 腳下的黑曜石碎塊＋最後碎裂飛出的冰刃
  const nK = mobile ? 8 : 16, nBr = mobile ? 12 : 24;
  const rub = makeShards('bl88', () => shardGeo(88), nK, ro + 14, { mobile, dark: true }); obj.add(rub.obj);
  const sh = makeShards('bl89', () => shardGeo(89), nBr, ro + 15, { mobile }); obj.add(sh.obj);
  const BR = Array.from({ length: nBr }, () => { const a = r() * 6.28, y = .2 + r() * 2.6; return { p0: new V3(Math.cos(a) * .25, y, Math.sin(a) * .25), d: new V3(Math.cos(a), .3 + r() * .5, Math.sin(a)).normalize(), v: 2 + r() * 3, s: .8 + r() * 1.3, ax: randDir(r), w: 6 + r() * 10 }; });
  const K = Array.from({ length: nK }, () => { const a = r() * 6.28; return { a, d: .45 + r() * .7, v: 1.5 + r() * 2.5, s: .7 + r() * 1.1, ax: randDir(r), w: 4 + r() * 8, rest: r() < .5 }; });
  // 往上盤繞的細光絲、往上飄的黑片／冰針／火花、很少量的冷灰霧
  const nF = mobile ? 4 : 8, nD = mobile ? 44 : 90, pt = pts(nF + nD, { ro: ro + 18, f1: 0x1e2a35, f2: 0x5a7286 }); obj.add(pt.obj);
  const F = Array.from({ length: nF + nD }, () => [r(), r(), r(), r()]);
  const nW = mobile ? 3 : 6, wisps = ribbons(nW, 30, { ro: ro + 17, flow: 1.5, freq: 4, sharp: 9, add: .55, cross: .4 }); obj.add(wisps.obj);
  const W = Array.from({ length: nW }, () => [r(), r(), r()]);
  const fl = glow(0xa8dcff, .45, ro + 20); fl.position.y = .3; obj.add(fl);
  const p = new V3(), q = new THREE.Quaternion();
  return fxApi(obj, t => { autoNear(obj, opts);
    const end = sstep(dur - .45, dur, t);
    crys.forEach((m, i) => { const t0 = i === 0 ? 0 : .03 + (i % 5) * .035, e = t - t0; let g = 0;
      if (e > 0) g = e < .18 ? easeOut(e / .18) * 1.06 : 1.06 - .06 * sstep(.18, .35, e);
      m.scale.set(.8 + .2 * Math.min(g, 1), Math.max(g, 1e-3), .8 + .2 * Math.min(g, 1));
      m.position.y = -.05 - end * .4;
      m.userData.set((e > 0 ? 1 : 0) * (1 - end), 1 + .5 * Math.exp(-e * 6) + .08 * Math.sin(t * 3 + i)); });
    { const u = rune.material.uniforms; u.uR.value = 1.1 * easeOut(t / .35); u.uOp.value = (1 - end) * .9; u.uSpin.value = -t * .5; rune.visible = u.uOp.value > 0; }
    { const u = gfr.material.uniforms; u.uR.value = 1.5 * 1.1 * easeOut(t / .35); u.uOp.value = 1 - end; u.uT.value = t; gfr.visible = end < 1; }
    fl.scale.setScalar(1.2 + 2 * easeOut(t * 4)); glowOp(fl, Math.pow(1 - clamp(t * 9, 0, 1), 2) * .45);
    K.forEach((o, i) => { const tt = Math.min(t, o.rest ? .55 : 1.2); const dist = o.d + o.v * .35 * (1 - Math.exp(-3 * tt)); let y = o.v * tt - 4.9 * tt * tt * .9; y = Math.max(y, 0) + .03;
      p.set(Math.cos(o.a) * dist, y, Math.sin(o.a) * dist); q.setFromAxisAngle(o.ax, o.w * tt);
      rub.set(i, p, q, o.s, (1 - end) * sstep(0, .03, t)); });
    rub.commit();
    BR.forEach((o, i) => { const e = t - (dur - .45); if (e <= 0) { sh.set(i, o.p0, q, 1e-4, 0); return; }
      p.copy(o.d).multiplyScalar(o.v * e).add(o.p0); p.y -= 4.9 * e * e; q.setFromAxisAngle(o.ax, o.w * e); sh.set(i, p, q, o.s * (1 - sstep(.25, .45, e)), 1 - sstep(.3, .45, e)); });
    sh.commit();
    for (let c = 0; c < nW; c++) { const [a, b, cc] = W[c], ph = fract(t * .35 + a);
      for (let j = 0; j < 30; j++) { const u = j / 29, ang = a * 6.28 + u * (2.6 + b) + t * 1.1, rad = .6 + .3 * cc - u * .3;
        p.set(Math.cos(ang) * rad, u * 2.7 * (.6 + .4 * b) + ph * .4, Math.sin(ang) * rad);
        wisps.set(c, j, p, .008 + .005 * Math.sin(u * Math.PI), Math.sin(u * Math.PI) * sstep(0, .3, ph) * sstep(1, .7, ph) * .95 * sstep(.15, .5, t) * (1 - end)); } }
    wisps.commit(t);
    for (let i = 0; i < nF + nD; i++) { const [a, b, c, d] = F[i], ang = a * 6.28;
      if (i < nF) { const e = easeOut((t - .05) / .6), rr = (.5 + .8 * b) * (.5 + .5 * e) + .08 * t; p.set(Math.cos(ang + t * .15) * rr, .1 + .15 * c, Math.sin(ang + t * .15) * rr);
        pt.set(i, p, (.4 + .4 * c) * (.6 + .5 * e), sstep(.02, .2, t) * (1 - end) * .3, 2); }
      else { const ph = fract(b + t * (.25 + .3 * c)), rr = .35 + .7 * d, y = ph * 3.2; p.set(Math.cos(ang + ph) * rr, y, Math.sin(ang + ph) * rr);
        const kind = i % 5 === 0 ? 1 : i % 3 === 0 ? 0 : 3; pt.set(i, p, kind === 1 ? .06 : kind === 0 ? .05 + .03 * c : .035 + .04 * c, Math.sin(ph * Math.PI) * sstep(.1, .4, t) * (1 - end) * (kind === 1 ? Math.pow(Math.abs(Math.sin(t * 3 + i)), 4) : .9), kind); } }
    pt.commit(t);
    return t < dur;
  }, [...crys, { free: () => geoFree(cgeo) }, rune, gfr, rub, sh, pt, wisps, fl]);
}

// =====================================================================
// 6. 漩渦（2.8 秒）：細亮的螺旋線＋沿螺旋切線排列的刃片捲向中心（概念圖第 6 格），凝成冰刃球，最後炸碎
//    漩渦面朝區域 +Z（正面看是圓盤，往 -Z 凹成漏斗）
// =====================================================================
const VTX_VS = `varying vec2 vP; varying vec3 vW, vN; void main(){ vP = position.xy; vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; vN = normalize(mat3(modelMatrix) * normal); gl_Position = projectionMatrix * viewMatrix * w; }`;
// 2 號：漏斗面不再是一層霧，而是幾條硬邊的細亮螺旋線（主線 3 條＋細的副線），中間夾一層淡淡的暗帶（亮背景上看得到螺旋）
const VTX_FS = `
uniform float uT, uOp, uB;
varying vec2 vP; varying vec3 vW, vN;
${NOISE}
void main(){
  float r = length(vP), an = atan(vP.y, vP.x);
  float sp = an + log(max(r, .02)) * 2.6 + uT * (2.2 + 1.5 * uB);   // 對數螺旋
  float ph = sp * 3. / 6.2832, w = max(fwidth(ph), 1e-4);
  float d1 = abs(fract(ph) - .5);
  float main = 1. - smoothstep(.012, .012 + w * 1.3, d1 - .0);
  float ph2 = ph * 3. + .5, w2 = w * 3.;
  float sub = (1. - smoothstep(.02, .02 + w2 * 1.3, abs(fract(ph2) - .5))) * .45 * step(.5, n2(vec2(floor(ph2), r * 4. - uT)));
  float band = pow(.5 + .5 * cos(sp * 3. + 3.1416), 3.) * .3;
  float outer = smoothstep(1., .7, r), inner = smoothstep(.0, .2, r);
  float ln = min(1., max(main, sub) * 1.4) * outer * (.4 + .6 * inner) * uOp;
  float ed = clamp(.5 / max(abs(dot(normalize(vN), viewDirW(vW))), .2), 1., 2.4);   // 斜看／側看時加濃
  ln = clamp(ln * ed, 0., 1.);
  float fa = band * outer * uOp;
  float core = exp(-r * 8.) * (.1 + .35 * uB) * uOp;
  float a = max(ln, fa);
  if (a + core < .003) discard;
  gl_FragColor = vec4(knee(vec3(.5, .88, 1.) * ln + vec3(.4, .8, 1.) * core), a);
}`;
export function createVortex(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 2.8, Rv = 1.6;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 777);
  const FDI = 1.5;
  const fg = geoC('funnel' + (mobile ? 1 : 0), () => { const nr = mobile ? 9 : 12, na = mobile ? 36 : 56, P = [], I = [];
    for (let i = 0; i <= nr; i++) for (let j = 0; j <= na; j++) { const rr = Math.pow(i / nr, 1.3) * Rv, a = j / na * Math.PI * 2; P.push(Math.cos(a) * rr, Math.sin(a) * rr, -FDI * Math.pow(1 - rr / Rv, 1.6)); }
    for (let i = 0; i < nr; i++) for (let j = 0; j < na; j++) { const a = i * (na + 1) + j, b = a + na + 1; I.push(a, b, a + 1, a + 1, b, b + 1); }
    const fg = new THREE.BufferGeometry(); fg.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); fg.setIndex(I); fg.computeVertexNormals(); return fg; });
  const funnel = fxMesh('VTX2', fg, () => new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 0 }, uB: { value: 0 } }, vertexShader: VTX_VS, fragmentShader: VTX_FS, ...PREMUL, side: THREE.DoubleSide }),
    u => { u.uT.value = 0; u.uOp.value = 0; u.uB.value = 0; }, ro), fm = funnel.material; funnel.scale.setScalar(1 / Rv * 1.6); obj.add(funnel);
  // 螺旋細光絲（3D：一邊轉一邊往中心、往後）
  const nA = mobile ? 4 : 8, arms = ribbons(nA, 40, { ro: ro + 2, flow: 3, freq: 5, sharp: 8, add: .55, cross: .4 }); obj.add(arms.obj);
  const A = Array.from({ length: nA }, () => [r(), r(), r()]);
  // 刃片（沿螺旋切線排列，像一片片彎刃）
  const nS = mobile ? 16 : 32, sh = makeShards('bl31', () => longShardGeo(31), nS, ro + 5, { mobile, ns: 1.4 }); obj.add(sh.obj);
  const S = Array.from({ length: nS }, () => ({ a: r(), b: r(), c: r() }));
  // 黑片、冰針、火花
  const nP = mobile ? 70 : 150, pt = pts(nP, { ro: ro + 9 }); obj.add(pt.obj);
  const PP = Array.from({ length: nP }, () => [r(), r(), r(), r()]);
  // 中心凝成的冰刃球（刃從中心往外刺）
  const B = new GeoB(); crystal(B, { sides: 6, r: .14, h: .12, tt: .16, tb: .16, seed: 9, jit: .05 });
  for (let i = 0; i < (mobile ? 8 : 14); i++) { const d = randDir(r); bladeOut(B, d, .3 + r() * .2, .045 + r() * .02, 300 + i); }
  const ballGeo = B.build('ball2'), ball = makeIce(ballGeo, ro + 12, { mobile, ns: 1.3 }); obj.add(ball);
  const core = glow(0x9ad8ff, 0, ro + 15); obj.add(core);
  const boom = createExplosion({ mobile, scale: 1.5, renderOrder: ro + 16, seed: 991, dur: .5 }); boom.obj.visible = false; obj.add(boom.obj);
  const tB = dur - .45, p = new V3(), p2 = new V3(), q = new THREE.Quaternion(), q2 = new THREE.Quaternion();
  const spiralPos = (ph, a0, out) => { // ph 0→1：從外圈捲到中心
    const rr = Rv * Math.pow(1 - ph, 1.35) + .04, ang = a0 * 6.28 + ph * 9 + 2.6 * Math.log(1 / (rr + .05));
    return out.set(Math.cos(ang) * rr, Math.sin(ang) * rr, -FDI * Math.pow(Math.max(0, 1 - rr / Rv), 1.6) + .1); };
  return fxApi(obj, t => { autoNear(obj, opts);
    const inA = sstep(0, .35, t), collapse = sstep(tB - .5, tB, t), bright = sstep(.2, tB, t), after = t > tB;
    fm.uniforms.uT.value = t; fm.uniforms.uOp.value = inA * (1 - collapse); fm.uniforms.uB.value = bright; funnel.visible = fm.uniforms.uOp.value > 0;
    const sc = (1 - collapse * .85); funnel.scale.setScalar(1.6 / Rv * sc);
    funnel.rotation.z = t * .6;
    const spawnEnd = tB - .7;
    for (let c = 0; c < nA; c++) { const [a0, b0, c0] = A[c];
      for (let j = 0; j < 40; j++) { const u = j / 39, ph = clamp(u * .85 + fract(t * .25 + b0) * .15, 0, 1); spiralPos(ph, a0 + t * .35, p); p.multiplyScalar(sc); if (c % 2) p.z = -p.z * .55; p.z += .05 + .1 * c0;
        arms.set(c, j, p, (.008 + .008 * (1 - u)) * sc, Math.sin(u * Math.PI) * inA * (1 - collapse) * (.7 + .3 * bright)); } }
    arms.commit(t);
    for (let i = 0; i < nS; i++) { const o = S[i]; let ph = fract(o.a + t / (1.4 + o.b * .8)); const born = t - ph * (1.4 + o.b * .8);
      if (born > spawnEnd) ph = 1; spiralPos(ph, o.c, p); spiralPos(Math.min(ph + .02, 1), o.c, p2); p.multiplyScalar(sc); p2.multiplyScalar(sc);
      if (i % 2) { p.z = -p.z * .55; p2.z = -p2.z * .55; }
      p2.sub(p); if (p2.lengthSq() < 1e-8) p2.set(1, 0, 0); p2.normalize();
      q.setFromUnitVectors(UP, p2); q2.setFromAxisAngle(UP, o.a * 6 + t * 2); q.multiply(q2);   // 刃沿著螺旋方向、自己慢慢翻
      sh.set(i, p, q, (.7 + .7 * o.b) * (1 - ph * .55), ph >= 1 ? 0 : sstep(0, .08, ph) * sstep(1, .85, ph) * inA * (after ? 0 : 1)); }
    sh.commit();
    for (let i = 0; i < nP; i++) { const [a, b, c, d] = PP[i]; let ph = fract(a + t / (1 + b)); const born = t - ph * (1 + b); if (born > spawnEnd) ph = 1;
      spiralPos(ph, c, p); p.multiplyScalar(sc); p.z += (d - .5) * .6 * (1 - ph);
      const kind = i % 4 === 0 ? 1 : i % 3 === 0 ? 0 : 3;
      pt.set(i, p, kind === 1 ? .05 : kind === 0 ? .05 + .03 * d : .03 + .04 * d, ph >= 1 || after ? 0 : sstep(0, .1, ph) * sstep(1, .8, ph) * inA * (.75 + .3 * bright), kind); }
    pt.commit(t);
    const bs = sstep(tB - 1.0, tB - .05, t); ball.scale.setScalar(Math.max(1e-3, (.4 + .95 * bs) * (1 + .05 * Math.sin(t * 30) * collapse)));
    ball.rotation.set(t * .5, t * 1.4, 0); ball.userData.set(after ? 0 : sstep(tB - 1.0, tB - .7, t), .9 + .5 * collapse);
    glowOp(core, after ? 0 : (.1 + .25 * bright) * inA * (1 - .4 * bs)); core.scale.setScalar(.5 + .5 * bright + collapse * .4);
    boom.obj.visible = after; if (after) boom.update(t - tB);
    return t < dur;
  }, [{ free: () => boom.dispose() }, funnel, arms, sh, pt, ball, { free: () => geoFree(ballGeo) }, core]);
}

// =====================================================================
// 7. 天降：巨大冰刃長矛從斜上方砸下（概念圖第 7 格；落地交給 createExplosion）
//    obj.position ＝ 落點；隕石在區域座標從 from 飛到原點
// =====================================================================
export function createMeteor(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 0.9;
  const from = (opts.from || new V3(-2.6, 4.4, 1.2)).clone();
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 4242);
  const head = new THREE.Group(); obj.add(head);
  const vdir = new V3().copy(from).negate().normalize();
  // 主矛：一把粗長的冰刃尖端朝飛行方向；周圍一層層往前斜的副刃，尾端幾把往後的短刃
  const B = new GeoB();
  blade(B, { r: .27, h: .75, tt: .8, tb: .32, pos: vdir.clone().multiplyScalar(.05), dir: vdir, seed: 5, flat: .6, jit: .05 });
  const pa0 = new V3(), pb0 = new V3(); perpBasis(vdir, pa0, pb0);
  const nc = mobile ? 6 : 10; for (let i = 0; i < nc; i++) { const ang = i / nc * 6.28 + r() * .4, side = pa0.clone().multiplyScalar(Math.cos(ang)).addScaledVector(pb0, Math.sin(ang));
    const d = vdir.clone().addScaledVector(side, .35 + r() * .2).normalize(), L = .45 + r() * .3, rr = .07 + r() * .05;
    blade(B, { r: rr, h: L * .4, tt: L * .5, tb: L * .1, pos: vdir.clone().multiplyScalar(-.15 - r() * .4).addScaledVector(side, .12 + r() * .06), dir: d, seed: 400 + i, flat: .4 }); }
  for (let i = 0; i < 3; i++) { const ang = i / 3 * 6.28, side = pa0.clone().multiplyScalar(Math.cos(ang)).addScaledVector(pb0, Math.sin(ang)), d = vdir.clone().negate().addScaledVector(side, .5).normalize();
    bladeOut(B, d, .35, .05, 420 + i, { gap: .2 }); }
  const geo = B.build('met2');
  const tumble = new THREE.Group(); tumble.scale.setScalar(1.15); head.add(tumble);
  const ice = makeIce(geo, ro + 6, { mobile, ns: .9 }); tumble.add(ice);
  // 隕石頭的大小上限（相對鏡頭距離，同 classic）：頭的半徑 ≤ 鏡頭距離 8%／0.9
  { const _cp = new V3(), _hp = new V3(), _hs = new V3();
    ice.children[0].onBeforeRender = (rd, sc, cam) => { head.getWorldPosition(_hp); cam.getWorldPosition(_cp); obj.getWorldScale(_hs);
      const R = 0.9 * _hs.x; head.scale.setScalar(Math.min(1, 0.08 * _hp.distanceTo(_cp) / Math.max(R, 1e-6))); }; }
  const hg = glow(0x6cc8ff, .22, ro + 3); hg.scale.setScalar(1.1); head.add(hg);
  // 拖尾：直的細光絲（速度線）＋黑片／冰針／火花＋細長刃片
  const nC = mobile ? 5 : 10, lines = ribbons(nC, 24, { ro: ro, flow: 4, freq: 2.5, sharp: 8, add: .5, cross: .55 }); head.add(lines.obj);
  const LN = Array.from({ length: nC }, () => [r(), r(), r()]);
  const nT = mobile ? 45 : 90, pt = pts(nT, { ro: ro + 10 }); head.add(pt.obj);
  const TS = Array.from({ length: nT }, () => [r(), r(), r(), r()]);
  const nS = mobile ? 5 : 10, sh = makeShards('bl61', () => longShardGeo(61), nS, ro + 8, { mobile }); head.add(sh.obj);
  const SS = Array.from({ length: nS }, () => ({ a: r(), b: r(), c: r() }));
  const pa = new V3(), pb = new V3(), p = new V3(), q = new THREE.Quaternion(), q0 = new THREE.Quaternion().setFromUnitVectors(UP, vdir);
  perpBasis(vdir, pa, pb);
  const L = 3.6;
  const api = fxApi(obj, t => { autoNear(obj, opts);
    const k = clamp(t / dur, 0, 1), e = k * k * (.4 + .6 * k);   // 加速落下
    head.position.copy(from).multiplyScalar(1 - e);
    tumble.quaternion.setFromAxisAngle(vdir, t * 1.6);
    ice.userData.set(1, .9);
    glowOp(hg, .18 + .04 * Math.sin(t * 9));
    const flow = sstep(0, .15, t);
    for (let c = 0; c < nC; c++) { const [a, b, cc] = LN[c], ang = a * 6.28 + t * .4, rad = .1 + .4 * b, Lc = L * (.55 + .45 * cc);
      for (let j = 0; j < 24; j++) { const u = j / 23;
        p.copy(vdir).multiplyScalar(-(.3 + u * Lc)).addScaledVector(pa, Math.cos(ang) * rad * (.6 + .5 * u)).addScaledVector(pb, Math.sin(ang) * rad * (.6 + .5 * u));
        lines.set(c, j, p, .01 + .008 * (1 - u), flow * sstep(0, .06, u) * Math.pow(1 - u, 1.1) * (.7 + .3 * cc)); } }
    lines.commit(t);
    for (let i = 0; i < nT; i++) { const [a, b, c, d] = TS[i], ph = fract(a + t * (1.2 + c)), rad = (.15 + .6 * ph) * Math.sqrt(b), ang = d * 6.28 + ph * 2;
      p.copy(vdir).multiplyScalar(-(.3 + ph * L * (.5 + .5 * b))).addScaledVector(pa, Math.cos(ang) * rad).addScaledVector(pb, Math.sin(ang) * rad);
      const kind = i % 4 === 0 ? 1 : i % 3 === 0 ? 0 : 3; pt.set(i, p, kind === 1 ? .07 : kind === 0 ? .07 + .04 * c : .05 + .05 * c, flow * (1 - ph) * (.7 + .3 * d), kind); }
    pt.commit(t);
    for (let i = 0; i < nS; i++) { const o = SS[i], ph = fract(o.a + t * (.9 + o.b)), rad = (.35 + .45 * ph) * (.5 + .5 * o.c), ang = o.c * 6.28 + ph;
      p.copy(vdir).multiplyScalar(-(.4 + ph * 2.2)).addScaledVector(pa, Math.cos(ang) * rad).addScaledVector(pb, Math.sin(ang) * rad);
      q.setFromAxisAngle(vdir, t * 3 + o.a * 6).multiply(q0); sh.set(i, p, q, (.8 + .8 * o.b) * (1 - ph * .5), flow * (1 - ph)); }
    sh.commit();
    if (k >= 1) api.landed = true;
    return k < 1;
  }, [ice, { free: () => geoFree(geo) }, hg, lines, pt, sh]);
  api.landed = false;
  return api;
}
