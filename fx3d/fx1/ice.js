// 冰系 3D 特效模組（three.js r170）
// 匯出：createOrb / createBolt / createExplosion / createNova / createPillar / createVortex / createMeteor
// 冰晶都是真的網格（六角柱、兩端尖），用自訂 shader 做半透明、內部裂紋與白霜、稜線發亮；
// 寒氣絲＝沿 3D 曲線的帶狀網格（寬度朝向鏡頭展開）；冰屑、雪、霧團＝點精靈。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { PALS, glsl3 } from '../fxpalette.js'; const EL1 = PALS.fx1;   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js 的 PALS.fx1（快速版特效選這個風格時也讀同一張），數值跟原本寫死的一樣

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
varying vec3 vW, vN, vNo, vO, vVo, vBary, vEm, vAx, vLp; varying float vLy, vOp;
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
  vO = position + off + aSeed * vec3(3.1, 7.7, 5.3); vLp = position;
  vBary = aBary; vEm = aEm; vAx = aAx; vLy = aLy; vOp = aIop;
  gl_Position = projectionMatrix * viewMatrix * w;
  if (aIop <= 0.) gl_Position = vec4(2., 2., 2., 1.);   // 效能：透明度是 0 的那一顆（還沒長出來的冰刺、還沒飛出去的碎冰）整顆移到畫面外，不用一個個像素去算
}`;
const ICE_FS = `
uniform float uOp, uBack, uNs, uGlow, uFrost, uT, uNear, uPre, uSt, uAG, uCG, uCore, uCoreR;
uniform vec3 uTint;
varying vec3 vW, vN, vNo, vO, vVo, vBary, vEm, vAx, vLp; varying float vLy, vOp;
${NOISE}
void main(){
  if (uPre > .5) { gl_FragColor = vec4(0.); return; }   // 效能：「只寫深度」的那一層不輸出顏色 → 整段冰晶計算都不用做（深度一樣、畫面一樣）
  vec3 fw = max(fwidth(vBary), vec3(1e-5));
  float o = uOp * vOp;
  if (uNear > 0.) o *= smoothstep(uNear * .45, uNear, distance(cameraPosition, vW));   // V0.1.28：近鏡頭淡出
  if (o <= 0.) discard;   // 效能：完全透明的像素不算（結果一樣）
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
  vec3 eb = bb / fw;
  float e = min(min(eb.x, eb.y), eb.z);
  float line = 1. - smoothstep(.3, 1.5, e);
  float ew = min(min(bb.x, bb.y), bb.z);
  float halo = exp(-ew * 9.);
  // 內部：沿折射方向往裡面看幾層（視差），沿晶軸拉長的冰紋＋白霧＋細裂紋
  vec3 rd = refract(-normalize(vVo), No, .76);
  vec3 ax = normalize(vAx);
  float acc = 0., crk = 0.;
  // 效能：層數由 uSt 決定（全品質＝STEPS，跟原本完全一樣）；wq＝這一層的權重（最後一層可以只算一部分 → 品質變動時不會跳一下）
  for (int i = 0; i < STEPS; i++) {
    float fi = float(i); float wq = clamp(uSt - fi, 0., 1.); if (wq <= 0.) break;
    vec3 p = vO * uNs + rd * (.03 + .07 * fi);
    vec3 q = p - ax * dot(p, ax) * .86;
    float s1 = vn(q * 13. + fi * 3.1);
    float streak = pow(1. - abs(s1 * 2. - 1.), 5.);
    float cl = vn(p * 5.5 + 7.);
    float cloud = smoothstep(.4, .85, cl);
    float c2 = vn(p * 9. + 13.); float ck = pow(1. - abs(c2 * 2. - 1.), 30.);
    if (ck > 1e-4) crk += ck * smoothstep(.35, .65, vn(p * 3. + 2.)) * (1. - .3 * fi) * wq;   // 效能：這一點沒有裂紋（小於萬分之一）就不算裂紋的遮罩雜訊
    acc += (streak * .75 + cloud * .7) * (1. - .2 * fi) * wq;
  }
  acc = acc * uAG / (float(STEPS) * .7); crk *= uCG;
  // 表面白霜：晶體根部較多
  vec3 so = vO * uNs;
  float fz = vn(so * 34.), fz2 = vn(so * 85. + 3.);
  float base = smoothstep(-.05, -.9, vLy);
  float frost = smoothstep(.55, .95, fz * .6 + fz2 * .5) * (.25 + .9 * base) * uFrost;
  frost += base * .3 * fz * uFrost;
  vec3 deep = mix(${glsl3(EL1.EL[1].dk)}, ${glsl3(EL1.EL[1].main)}, dif) * uTint;
  deep = mix(deep, ${glsl3(EL1.EL[1].sub)}, smoothstep(.35, 1., vLy) * .25);
  vec3 body = deep + vec3(.75, .92, 1.) * acc * .62 + vec3(.85, .96, 1.) * crk * .9 + ${glsl3(EL1.EL[1].hi)} * frost * .85;
  float a = .4 + .5 * fr + acc * .22 + frost * .45 + crk * .25;
  // fx1 精緻寫實：反射天光（菲涅耳）＋折射到後面的明暗（像透過冰看到扭曲的天空與地面）＋邊緣微色散＋晶體內部發光的核心
  vec3 Rw = reflect(-V, N), Tw = refract(-V, N, .76);
  float skyR = smoothstep(-.25, .75, Rw.y), skyT = smoothstep(-.6, .5, Tw.y);
  vec3 envR = mix(vec3(.05, .1, .17), vec3(.78, .92, 1.), skyR);
  body *= mix(.62, 1.28, skyT);
  float cbd = dot(N, normalize(vec3(.3, -.2, .9)));
  vec3 disp = vec3(.5 + .5 * sin(cbd * 9.), .5 + .5 * sin(cbd * 9. + 2.1), .5 + .5 * sin(cbd * 9. + 4.2));
  float cdist = length(vLp - rd * dot(vLp, rd));
  float core = uCore * exp(-cdist * cdist / max(uCoreR * uCoreR, 1e-4)) * (.55 + .45 * ndv);
  vec3 add = vec3(.6, .88, 1.) * fr * .35 + envR * fr * .55 + disp * vec3(.5, .8, 1.) * pow(fr, 3.) * .25
    + vec3(.55, .85, 1.) * halo * .42 * uGlow + vec3(.92, .99, 1.) * line * .75 * uGlow + vec3(1.) * sp * .9 + vec3(.55, .82, 1.) * core;
  a = max(a, core * .35);
  if (uBack > .5) { a *= .42; body *= .65; add = vec3(.5, .8, 1.) * (line * .45 + halo * .18) * uGlow + vec3(.5, .8, 1.) * core * .5; }
  a = clamp(a, 0., 1.) * o;
  gl_FragColor = vec4(knee(body * a + add * o), a);
}`;
function iceMat(o = {}) {
  const m = new THREE.ShaderMaterial({
    uniforms: { uNear: { value: 0 }, uOp: { value: 1 }, uBack: { value: o.back ? 1 : 0 }, uPre: { value: o.pre ? 1 : 0 }, uNs: { value: 1 }, uGlow: { value: 1 }, uFrost: { value: 1 }, uT: { value: 0 }, uCore: { value: 0 }, uCoreR: { value: .15 }, uTint: { value: new THREE.Color() }, ...IQ[o.mobile ? 1 : 0] },
    defines: { STEPS: o.mobile ? 2 : 3 }, vertexShader: ICE_VS, fragmentShader: ICE_FS, ...PREMUL,
    side: o.back ? THREE.BackSide : THREE.FrontSide, extensions: {},
  });
  m.userData._fs = m.fragmentShader; return m;
}
// 效能：新建或從池子拿出來的冰晶材質都走這裡，把所有 uniform／狀態設成這次要的值
function setIce(m, o) { const u = m.uniforms; u.uNear.value = 0; u.uOp.value = 1; u.uNs.value = o.ns ?? 1; u.uGlow.value = 1; u.uFrost.value = o.frost ?? 1; u.uT.value = 0; u.uCore.value = o.core ?? 0; u.uCoreR.value = o.coreR ?? .15; u.uTint.value.set(o.tint ?? 0xffffff); resetMat(m); }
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
  const ico = new THREE.IcosahedronGeometry(o.r, o.detail ?? 0), p = ico.attributes.position, rng = mulberry32(o.seed ?? 3);   // 效能：二十面體本來就沒有索引，不必再 toNonIndexed()（每次施放都多複製一份、還在主控台印一行警告）
  const sq = o.squash || new V3(1, 1, 1), m = new THREE.Matrix4().compose(o.pos || new V3(), new THREE.Quaternion().setFromEuler(new THREE.Euler(rng() * 6, rng() * 6, rng() * 6)), sq);
  const key = v => `${v.x.toFixed(4)},${v.y.toFixed(4)},${v.z.toFixed(4)}`, jm = new Map();
  const vs = []; for (let i = 0; i < p.count; i++) { const v = new V3().fromBufferAttribute(p, i), k = key(v); if (!jm.has(k)) jm.set(k, 1 + (o.jit ?? .25) * (rng() * 2 - 1)); vs.push(v.multiplyScalar(jm.get(k)).applyMatrix4(m)); }
  const c = (o.pos || new V3()).clone();
  for (let i = 0; i < vs.length; i += 3) {
    let a = vs[i], b = vs[i + 1], d = vs[i + 2];
    const n = new V3().subVectors(b, a).cross(new V3().subVectors(d, a)), ce = new V3().add(a).add(b).add(d).divideScalar(3).sub(c);
    if (n.dot(ce) < 0) [b, d] = [d, b];
    // fx1：edgeK＜1 時只畫一部分稜線（同一條邊兩側的三角形用同一個雜湊決定 → 看起來是比較大、不規則的切面，不是一顆網格球）
    const ek = o.edgeK ?? 1, E = (x, y) => { if (ek >= 1) return 1; const ka = key(x), kb = key(y), s = ka < kb ? ka + kb : kb + ka; let h = 2166136261; for (let z = 0; z < s.length; z++) h = Math.imul(h ^ s.charCodeAt(z), 16777619); return ((h >>> 0) % 1000) / 1000 < ek ? 1 : 0; };
    B.tri(a, b, d, E(a, b), E(b, d), E(d, a), UP, (a.y - c.y) / o.r * .5, (b.y - c.y) / o.r * .5, (d.y - c.y) / o.r * .5, o.seed ?? 3);
  }
  ico.dispose();
}
// fx1 元素物件：一顆切面分明的冰晶寶石（蛋形、多切面；內部有發亮的核心，見 ICE_FS 的 uCore）＋底部嵌著幾根小冰晶
function orbGeo(mobile) {
  const B = new GeoB(), rng = mulberry32(17);
  chunk(B, { r: 0.29, detail: 1, seed: 6, jit: 0.16, edgeK: .42, squash: new V3(0.86, 1.2, 0.86), pos: new V3(0, 0.02, 0) });
  const n = mobile ? 2 : 4;
  for (let i = 0; i < n; i++) {
    const az = i / n * Math.PI * 2 + rng() * .8, el = -0.25 - rng() * .5;
    const d = new V3(Math.cos(el) * Math.cos(az), Math.sin(el), Math.cos(el) * Math.sin(az));
    const r = 0.03 + rng() * 0.02;
    crystal(B, { r, h: 0.08, tt: r * 2.4, tb: r, pos: d.clone().multiplyScalar(0.26).add(new V3(0, 0.02, 0)), dir: d, seed: 10 + i, jit: 0.14 });
  }
  return B.build();
}
function shardGeo(seed = 5) { const B = new GeoB(); crystal(B, { r: 0.05, h: 0.16, tt: 0.1, tb: 0.06, seed, jit: 0.2 }); return B.build(); }
function spikeGeo(seed = 9) { const B = new GeoB(); crystal(B, { r: 0.1, h: 0.42, tt: 0.58, flatBase: true, seed, jit: 0.2, taper: 0.8 }); return B.build(); }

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
const RIB_FS = `
uniform float uT, uOp, uFlow, uFreq, uSharp, uAdd, uCross, uOc;
uniform vec3 uC1, uC2;
varying float vS, vU, vA, vId;
${NOISE}
void main(){
  float x = vS; float across = 1. - x * x;
  if (across * vA * uOp * 1.48 < .002) discard;   // 效能：這一點最多也淡到看不見（管子邊緣、兩端）→ 不算雜訊（結果一樣）
  vec2 q = vec2(vU * uFreq - uT * uFlow, x * uCross + vId * 7.31);
  vec2 w = q + .7 * vec2(n2(q * .6 + 3.1), n2(q * .6 + 9.2));
  float n = n2(w);
  // 效能：品質降低時第二層細絲慢慢淡成它的平均值（uOc＝1 時跟原本完全一樣；0 時整層不算）
  float w2 = 1. / (1. + 1.01 * uSharp); if (uOc > 0.) w2 = mix(w2, pow(1. - abs(n2(w * vec2(1.7, 2.3) + 5.) * 2. - 1.), uSharp * 1.7), uOc);
  float wisp = pow(1. - abs(n * 2. - 1.), uSharp) * .85 + w2 * .55 + .08;
  float a = clamp(wisp * across * vA * uOp, 0., 1.);
  vec3 c = mix(uC1, uC2, clamp(wisp, 0., 1.));
  if (a < .002) discard;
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
    u.uNear.value = 0; u.uT.value = 0; u.uOp.value = 1; u.uFlow.value = o.flow ?? 1; u.uFreq.value = o.freq ?? 3; u.uSharp.value = o.sharp ?? 5; u.uAdd.value = o.add ?? 0.3; u.uCross.value = o.cross ?? 2.2; u.uC1.value.set(o.c1 ?? 0x7fb4dc); u.uC2.value.set(o.c2 ?? 0xcfe3f1);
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
  if (iK > 2.5) { mat3 R = rotY(iSd * 6.28 + uT * 3.) * rotX(iSd * 9.1 + uT * 2.); vec3 sh = vec3(.42, 1., .16); l = R * (position * sh); n = normalize(R * (position / sh)); }
  else if (iK > .5 && iK < 1.5) r *= .35;
  vec4 c = modelMatrix * vec4(iPos, 1.); vec3 w = c.xyz + mat3(modelMatrix) * l * r / max(sc, 1e-6) * sc;
  vW = w; vN = normalize(mat3(modelMatrix) * n); vL = position;
  float nf = uNear > 0. ? smoothstep(uNear * .45, uNear, distance(cameraPosition, c.xyz)) : 1.;
  vA = iA * nf; vK = iK; vSd = iSd;
  gl_Position = projectionMatrix * viewMatrix * vec4(w, 1.);
  if (vA * uOp < .003) gl_Position = vec4(2., 2., 2., 1.);   // 效能：這一顆淡到看不見（片段著色器本來就會整顆丟掉）→ 直接移到畫面外，不用一個個像素去丟
}`;
const PT_FS = `
uniform float uT, uOp, uOc; uniform vec3 uC, uF1, uF2;
varying float vA, vK, vSd; varying vec3 vN, vW, vL;
${NOISE}
void main(){
  vec3 V = viewDirW(vW); float ndv = abs(dot(normalize(vN), V));
  float a; vec3 c; float add = 0.;
  if (vK < .5) { a = pow(ndv, 1.4); c = mix(uC, vec3(1.), pow(ndv, 4.)); add = .3; }
  else if (vK < 1.5) { a = pow(ndv, 2.5); c = vec3(.9, .97, 1.); add = .75; }
  else if (vK < 2.5) { // 霧團（立體霧球）
    float e0 = pow(ndv, 1.2);
    if (e0 * vA * uOp < .003) discard;   // 效能：霧球邊緣最多也淡到看不見 → 不算雜訊（結果一樣）
    vec3 q = vL * 1.4 + vSd * 13.7 + vec3(0., uT * .15, 0.);
    float nq = .5; if (uOc > 0.) nq = mix(.5, vn(q * 2.3 + 4.1), uOc);   // 效能：品質降低時第二層雜訊淡成平均值（uOc＝1 時跟原本完全一樣）
    float n = vn(q) * .6 + nq * .4;
    a = e0 * smoothstep(.12, .8, n * .85 + ndv * .45); c = mix(uF1, uF2, smoothstep(.3, .8, n)); add = 0.; }
  else { // 小冰片（有厚度的菱形晶片）
    a = smoothstep(0., .35, ndv) * .95; c = mix(vec3(.45, .7, .9), vec3(.95, 1., 1.), ndv * .8); add = .1; }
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
    const u = this.mat.uniforms; u.uNear.value = 0; u.uT.value = 0; u.uOp.value = 1; u.uC.value.set(o.c ?? 0xbfe6ff); u.uF1.value.set(o.f1 ?? 0xa3bdd2); u.uF2.value.set(o.f2 ?? 0xeaf4fc);   // fx1：霧色更白（亮背景上不會變成灰藍的髒團）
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

// ---------------- 地面霜花圓盤（XZ 平面）：結霜的地面 ----------------
// 2026-12-10 規則改成允許地面效果 → 真的畫出來：貼地平面（離地 0.012、polygonOffset、做深度測試＝不會蓋到怪物）
//   樹枝狀白藍霜花＋霜霧底色＋會隨視角閃的晶體反光；退去＝霜一塊一塊融掉（雜訊門檻往上推，不是整片一起變淡）
//   uMob＝1：手機只算兩層霜紋、不算細紋與反光（uniform 分支，同一個 program）；uNear＝近鏡頭淡出（autoNear 會填）
const DISC_FS = `
uniform float uT, uOp, uR, uMax, uEdge, uNear, uMob;
varying vec2 vP; varying vec3 vW;
${NOISE}
void main(){
  float r = length(vP), an = atan(vP.y, vP.x), rn = r / uMax;
  vec3 pp = vec3(vP * 4.4 / uMax, 1.7);
  float bn = vn(vec3(vP * 2.2 / uMax, 3.1));   // 邊界不是正圓：霜往外長得不整齊
  float R = uR * (.9 + .2 * bn);
  if (r > R + .06 * uMax) discard;
  float nf = uNear > 0. ? smoothstep(uNear * .45, uNear, distance(cameraPosition, vW)) : 1.;
  // 退去：霜一塊一塊融掉（patch 低的先消失、外圈先退）
  float patchN = vn(pp * .9 + 7.) * .8 + .2 * (1. - rn), ret = 1. - uOp;
  float keep = smoothstep(ret * .95 - .1, ret * .95 + .04, patchN);
  float vis = smoothstep(R + .05 * uMax, R - .03 * uMax, r) * keep * nf;
  if (vis < .003) discard;
  // 霜：斑駁的白霜殼（大塊亮、小塊薄）＋多層稜線＝主霜脈、往旁邊長的細分枝、最細的冰針；越細的層只長在霜殼上
  float fb = vn(pp * 1.3 + 2.) * .6 + vn(pp * 3.1 + 9.) * .4;
  float crust = smoothstep(.32, .78, fb);
  float r1 = 1. - abs(vn(pp * 2.6 + 4.) * 2. - 1.), v1 = pow(r1, 12.);
  float v2 = pow(1. - abs(vn(pp * 6.5 + r1 * 1.5 + 5.) * 2. - 1.), 16.) * smoothstep(.55, .95, r1 + crust * .3);
  float br = v1 * .7, br2 = v2 * .65, fine = 0., speck = 0., glint = 0.;
  if (uMob < .5) {
    float wa = an + (vn(pp * 1.6 + 3.) - .5) * 2.2;
    vec2 cw = vec2(cos(wa), sin(wa)); float nd = vn(vec3(cw * 26., rn * 90.)) * .5 + vn(vec3(cw * 52. + 7., rn * 160.)) * .5;   // 細冰針：順著霜往外長的方向拉長的細紋
    fine = pow(smoothstep(.5, .95, nd), 2.) * crust * .7 + pow(1. - abs(vn(pp * 15. + 11.) * 2. - 1.), 20.) * .4 * crust;
    speck = smoothstep(.72, .96, vn(pp * 26.)) * (.3 + .7 * crust);
    // 晶體反光：細格子裡少數幾顆小晶面，亮度隨視角與時間閃（像陽光下的霜）
    vec2 gc = vP / uMax * 46.; vec2 gi = floor(gc), gf = fract(gc) - .5;
    float h = h21(gi), h2 = h21(gi + 17.3);
    vec3 V = viewDirW(vW);
    float tw = pow(max(0., sin(h * 40. + dot(V, vec3(h2 - .5, 1., h - .5)) * 26. + uT * (2. + 4. * h2))), 10.);
    glint = step(.84, h) * smoothstep(.2, .0, length(gf - (vec2(h2, h) - .5) * .5)) * tw * (.4 + .6 * crust);
  }
  float inner = smoothstep(R, R * .2, r);
  float edge = exp(-abs(r - R) / (.035 * uMax)) * uEdge;
  float pat = br + br2 + fine + speck * .3;
  float a = pat * (.3 + .7 * crust) * (.5 + .5 * smoothstep(0., .5, inner)) + crust * (.16 + .18 * inner) + .05 + edge * .55;
  a = clamp(a * vis, 0., 1.);
  vec3 c = mix(vec3(.68, .83, .96), vec3(.96, .99, 1.), clamp(pat + edge, 0., 1.));
  vec3 col = c * a + vec3(.9, .97, 1.) * glint * vis * 1.4;
  gl_FragColor = vec4(col, a * .6);   // 透明度比亮度低一點＝白霜蓋在地上是「變亮」，不會把地面塗成一片灰
}`;
function frostDisc(maxR, ro, seg, mobile) {
  const g = geoC('disc' + maxR + '|' + seg, () => { const g = new THREE.CircleGeometry(maxR * 1.1, seg); g.rotateX(-Math.PI / 2);
    const p = g.attributes.position; for (let i = 0; i < p.count; i++) p.setY(i, 0.012); return g; });   // 離地 0.012（再加 polygonOffset，不會跟地面閃爍）
  return fxMesh('DISC', g, () => new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 1 }, uR: { value: 0 }, uMax: { value: maxR }, uEdge: { value: 1 }, uNear: { value: 0 }, uMob: { value: 0 } },
    vertexShader: `varying vec2 vP; varying vec3 vW; void main(){ vP = position.xz; vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`, fragmentShader: DISC_FS, ...PREMUL,
    depthTest: true, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }),
    u => { u.uT.value = 0; u.uOp.value = 1; u.uR.value = 0; u.uMax.value = maxR; u.uEdge.value = 1; u.uNear.value = 0; u.uMob.value = mobile ? 1 : 0; }, ro);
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
  vec3 c = mix(vec3(.62, .8, .95), vec3(.97, .99, 1.), clamp(streak + lead, 0., 1.));
  if (a < .003) discard;
  gl_FragColor = vec4(c * a, a * .85);
}`;
// V0.1.28 classic：地面的平面霜環 → 往外擴的立體霜牆（矮圓筒，底部最亮、往上淡出；側面看是一圈立起來的霜）
const RINGW_FS = `
uniform float uT, uOp; varying float vH, vAn;
${NOISE}
void main(){
  vec2 ca = vec2(cos(vAn), sin(vAn));
  float st = n2(ca * 18. + vec2(vH * 2., 0.)), st2 = n2(ca * 45. + 3. + vec2(0., vH * 4.));
  float streak = pow(1. - abs(st * 2. - 1.), 4.) * .7 + pow(1. - abs(st2 * 2. - 1.), 6.) * .5;
  float prof = pow(1. - vH, 1.6), lead = exp(-pow(vH * 5., 2.));
  float a = clamp((prof * (.25 + .55 * streak) + lead * .4) * uOp, 0., 1.);
  vec3 c = mix(vec3(.62, .8, .95), vec3(.97, .99, 1.), clamp(streak * prof + lead, 0., 1.));
  if (a < .003) discard;
  gl_FragColor = vec4(c * a, a * .85);
}`;
function frostRing(ro, seg) {
  const sg = Math.min(seg, 64), g = geoC('ring' + sg, () => { const g = new THREE.CylinderGeometry(1, 1.06, 1, sg, 1, true); g.translate(0, .5, 0); return g; });
  return fxMesh('RING', g, () => new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 1 }, uR: { value: .5 }, uW: { value: .2 } },
    vertexShader: `uniform float uR, uW; varying float vH, vAn; void main(){ vH = position.y; vAn = atan(position.z, position.x); vec3 p = vec3(position.x * uR, position.y * (uW * .9 + .05), position.z * uR); gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.); }`, fragmentShader: RINGW_FS, ...PREMUL, side: THREE.DoubleSide }),
    u => { u.uT.value = 0; u.uOp.value = 1; u.uR.value = .5; u.uW.value = .2; }, ro);
}

// ---------------- 衝擊波殼（半球，菲涅耳亮邊＋霜紋） ----------------
const SHELL_VS = `varying vec3 vW, vN, vL; ${NOISE} void main(){ vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; vN = normalize(mat3(modelMatrix) * normal); vL = position; gl_Position = projectionMatrix * viewMatrix * w; }`;
const SHELL_FS = `
uniform float uT, uOp, uOc; varying vec3 vW, vN, vL;
${NOISE}
void main(){
  float low = smoothstep(.85, .0, vL.y);
  if (low * uOp * 1.67 < .003) discard;   // 效能：殼頂、已經淡完的地方最多也淡到看不見 → 不算雜訊（結果一樣）
  vec3 V = viewDirW(vW); vec3 N = normalize(vN); if (!gl_FrontFacing) N = -N;
  float fr = pow(1. - abs(dot(N, V)), 2.2);
  float n = .5; if (uOc > 0.) n = mix(.5, vn(vL * 7. + vec3(0., -uT * 2., 0.)), uOc);   // 效能：品質降低時這層淡淡的霧紋淡成平均值（uOc＝1 時跟原本完全一樣）
  float st = pow(1. - abs(vn(vec3(atan(vL.z, vL.x) * 5., vL.y * 3. - uT * 3., 1.)) * 2. - 1.), 6.);
  float a = (fr * .9 + st * .5 * fr + n * .15 + st * .12) * low * uOp;
  a = clamp(a, 0., 1.); vec3 c = mix(vec3(.55, .8, .97), vec3(.95, .99, 1.), fr);
  if (a < .003) discard;
  gl_FragColor = vec4(c * a, a * .7);
}`;
function shell(ro, mobile, hemi = true) {
  const g = geoC('shell' + (mobile ? 1 : 0) + (hemi ? 1 : 0), () => new THREE.SphereGeometry(1, mobile ? 20 : 32, mobile ? 6 : 10, 0, Math.PI * 2, 0, hemi ? Math.PI / 2 : Math.PI));
  return fxMesh('SHELL', g, () => new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 1 }, uOc: QOC }, vertexShader: SHELL_VS, fragmentShader: SHELL_FS, ...PREMUL, side: THREE.DoubleSide }),
    u => { u.uT.value = 0; u.uOp.value = 1; }, ro);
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
// 1. 元素物件：冰晶簇
// =====================================================================
export function createOrb(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const geo = geoC('orb' + (mobile ? 1 : 0), () => orbGeo(mobile));   // 效能：冰晶簇的形狀是固定的，只建一次、所有冰球共用
  const halo = glow(0x6fb8ff, 0.3, ro - 2); halo.scale.setScalar(1.5); obj.add(halo);
  const spin = new THREE.Group(); obj.add(spin);
  const ice = makeIce(geo, ro + 2, { mobile, core: 1.1, coreR: .12, frost: .55 }); spin.add(ice);
  // 寒氣絲：繞著冰晶慢慢下沉
  const nM = mobile ? 3 : 5, mist = ribbons(nM, 26, { ro: ro, flow: .35, freq: 2.0, sharp: 3.5, add: .25, cross: 2.0 }); obj.add(mist.obj);
  // 小冰晶繞轉
  const nSh = mobile ? 4 : 7, sh = makeShards('sh21', () => shardGeo(21), nSh, ro + 6, { mobile, frost: .6 }); obj.add(sh.obj);
  // 冰屑＋星芒
  const nD = mobile ? 26 : 50, nS = mobile ? 10 : 22, nP = 0, dust = pts(nD + nS + nP, { ro: ro + 9 }); obj.add(dust.obj);
  // 環境：乾冰般的冷霧（從冰晶根部往下沉、往外慢慢散開）
  const nF = mobile ? 8 : 16, fog = pts(nF, { ro: ro + 7, f1: 0xc4d8e8, f2: 0xffffff }); obj.add(fog.obj);
  const nFl = mobile ? 3 : 5, flow = ribbons(nFl, 22, { ro: ro + 1, flow: .5, freq: 2.2, sharp: 2.6, add: .15, cross: 1.8, idOff: 20, c1: 0xa9c6dc, c2: 0xffffff }); obj.add(flow.obj);
  // 環境：冰晶表面偶爾冒出的白霜（跟著冰晶一起轉）
  const nFr = mobile ? 5 : 10, frostP = pts(nFr * 4, { ro: ro + 8, f1: 0xdbe9f4, f2: 0xffffff }); spin.add(frostP.obj);
  // 飛行拖尾
  const trail = ribbons(mobile ? 2 : 4, 24, { ro: ro - 1, flow: 2.6, freq: 2.6, sharp: 4.5, add: .2, cross: 2.4, idOff: 10 }); obj.add(trail.obj);
  const nT = mobile ? 30 : 60, tdust = pts(nT, { ro: ro + 8 }); obj.add(tdust.obj);
  const r = mulberry32(99), D = Array.from({ length: nD + nS + nP }, () => [r(), r(), r(), r(), r()]), TS = Array.from({ length: nT }, () => [r(), r(), r(), r()]);
  const M = Array.from({ length: nM }, () => [r(), r(), r()]), SH = Array.from({ length: nSh }, () => [r(), r(), r(), r()]);
  const FG = Array.from({ length: nF }, () => [r(), r(), r(), r()]), FL = Array.from({ length: nFl }, () => [r(), r(), r()]);
  const gp = geo.attributes.position, gn = geo.attributes.normal;
  const FR = Array.from({ length: nFr }, (_, i) => { const v = i % 3 === 2 ? Math.floor(r() * gp.count) : Math.floor(r() * 72); return { p: new V3().fromBufferAttribute(gp, v), n: new V3().fromBufferAttribute(gn, v), per: 1.8 + r() * 2, off: r() * 5, sz: r(), sp: randDir(r), sp2: randDir(r) }; });
  let fly = 0; const ld = new V3(1, 0, 0), pa = new V3(), pb = new V3(), p = new V3();
  return fxApi(obj, (t, dt = 1 / 60, st = {}) => {
    const heat = st.heat ?? .5, live = .85 + .15 * Math.sin(t * 2.3) + .1 * heat;
    fly = clamp(fly + (st.flying ? 1 : -1) * dt * 5, 0, 1);
    if (st.dir) localDir(obj, st.dir, ld);
    spin.rotation.set(.12 * Math.sin(t * .7), t * .45, .08 * Math.sin(t * .9));
    ice.userData.set(1, live); { const cv = .9 + .35 * Math.sin(t * 2.3) + .3 * heat; for (const m of ice.userData.mats) m.uniforms.uCore.value = cv; }
    halo.material.opacity = .28 + .1 * Math.sin(t * 2.3) + .1 * heat;
    // 寒氣絲
    for (let c = 0; c < nM; c++) { const [a0, b0, c0] = M[c], ph = fract(t * .12 + a0);
      for (let j = 0; j < 26; j++) { const u = j / 25, ang = a0 * 6.28 + t * (.35 + .2 * b0) + u * (1.8 + b0), rad = .36 + .16 * u + .06 * Math.sin(u * 7 + t + c);
        p.set(Math.cos(ang) * rad, .25 - c0 * .2 - u * .5 - ph * .25 + .04 * Math.sin(u * 9 + t * 1.3), Math.sin(ang) * rad);
        mist.set(c, j, p, .035 + .06 * Math.sin(u * Math.PI), Math.sin(u * Math.PI) * sstep(0, .25, ph) * sstep(1, .7, ph) * .7 * (1 - fly * .7)); } }
    mist.commit(t);
    // 繞轉小冰晶
    for (let i = 0; i < nSh; i++) { const [a, b, c, d] = SH[i], ang = a * 6.28 + t * (.5 + .4 * b), rad = .5 + .14 * c;
      p.set(Math.cos(ang) * rad, (d - .5) * .5 + .05 * Math.sin(t * 1.3 + i), Math.sin(ang) * rad);
      _e.set(t * (1 + b) + a * 6, t * .7 + c * 6, d * 6); _q.setFromEuler(_e); sh.set(i, p, _q, .22 + .22 * c, (1 - fly * .5) * .85); }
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
    for (let i = 0; i < nF; i++) { const [a, b, c, d] = FG[i], ph = fract(a + t * (.16 + .1 * b)), ang = b * 6.28 + ph * (.5 + c) * (d > .5 ? 1 : -1);
      const rad = .08 + .62 * Math.pow(ph, 1.25) * (.7 + .5 * c), y = -.12 - .62 * Math.pow(ph, .75) + .1 * ph * ph;
      p.set(Math.cos(ang) * rad, y, Math.sin(ang) * rad);
      fog.set(i, p, .16 + .6 * ph * (.7 + .5 * d), sstep(0, .18, ph) * sstep(1, .5, ph) * .5 * calm, 2); }
    fog.commit(t);
    // 往下流的冷霧帶（像乾冰的霧從邊緣流下去）
    for (let c = 0; c < nFl; c++) { const [a0, b0, c0] = FL[c], ph = fract(t * .14 + a0);
      for (let j = 0; j < 22; j++) { const u = j / 21, ang = a0 * 6.28 + c * 1.3 + u * (.4 + .4 * b0) + t * .08, rad = .1 + .55 * Math.pow(u, 1.4) * (.8 + .4 * c0);
        p.set(Math.cos(ang) * rad, -.1 - .62 * u + .18 * u * u - .05 * ph, Math.sin(ang) * rad);
        flow.set(c, j, p, .04 + .17 * u, Math.sin(Math.PI * Math.min(1, u * 1.15)) * sstep(0, .25, ph) * sstep(1, .7, ph) * .55 * calm); } }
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
  }, [halo, ice, mist, sh, dust, fog, flow, frostP, trail, tdust]);
}

// =====================================================================
// 2. 子彈：細長冰錐（往 dir 飛，後面拖冰霧和冰屑）
// =====================================================================
export function createBolt(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const body = new THREE.Group(); obj.add(body);   // 區域 +X ＝ 飛行方向
  const geo = geoC('bolt', () => { const B = new GeoB();   // 效能：冰錐的形狀是固定的，只建一次
    // fx1：像一支冰晶矛頭——細長主晶（長尖端）＋往後張開的一圈層疊刃片＋尾端幾根小冰晶
    crystal(B, { r: 0.064, h: 0.5, tt: 0.56, tb: 0.1, pos: new V3(0.02, 0, 0), dir: X1, seed: 41, jit: .1, taper: .82 });
    for (let i = 0; i < 4; i++) { const a = i / 4 * Math.PI * 2 + .4, cy = Math.cos(a), sz = Math.sin(a);
      crystal(B, { r: 0.026, h: 0.14, tt: 0.12, tb: 0.03, pos: new V3(-0.12 - .04 * (i % 2), cy * .05, sz * .05), dir: new V3(-1, cy * .2, sz * .2), seed: 44 + i, jit: .15, taper: .7 });
      crystal(B, { r: 0.036, h: 0.26, tt: 0.3, tb: 0.04, pos: new V3(0.06 + .04 * (i % 2), cy * .055, sz * .055), dir: new V3(1, cy * .1, sz * .1), seed: 50 + i, jit: .15, taper: .7 }); }
    crystal(B, { r: 0.03, h: 0.16, tt: 0.1, tb: 0.04, pos: new V3(-0.22, 0.035, 0.01), dir: new V3(-1, .16, .05), seed: 42 });
    crystal(B, { r: 0.026, h: 0.12, tt: 0.09, tb: 0.03, pos: new V3(-0.26, -0.03, -0.02), dir: new V3(-1, -.14, -.12), seed: 43 });
    return B.build(); });
  const roll = new THREE.Group(); body.add(roll);
  const ice = makeIce(geo, ro + 3, { mobile, frost: .7, core: .7, coreR: .07 }); roll.add(ice);
  const tip = glow(0xbfe8ff, .5, ro + 8); tip.scale.setScalar(.3); tip.position.set(.78, 0, 0); body.add(tip);
  const nC = mobile ? 2 : 4, mist = ribbons(nC, 28, { ro, flow: 4, freq: 2.2, sharp: 4.5, add: .2, cross: 2.6 }); body.add(mist.obj);
  const spir = ribbons(2, 40, { ro: ro + 1, flow: 6, freq: 5, sharp: 6, add: .5, cross: 1.5, idOff: 5, c1: 0xa8d8ff }); body.add(spir.obj);
  const nT = mobile ? 40 : 90, pt = pts(nT, { ro: ro + 9 }); body.add(pt.obj);
  const rr = mulberry32(7), TS = Array.from({ length: nT }, () => [rr(), rr(), rr(), rr()]);
  const d = new V3(1, 0, 0), p = new V3();
  if (opts.dir) d.copy(opts.dir);
  const Lt = 2.8;
  return fxApi(obj, (t, dt = 1 / 60, st = {}) => {
    if (st.dir) localDir(obj, st.dir, d); else if (opts.dir) localDir(obj, opts.dir, d);
    body.quaternion.setFromUnitVectors(X1, d);
    roll.rotation.x = t * 5;
    tip.material.opacity = .3 + .1 * Math.sin(t * 30); ice.userData.set(1, .55);
    for (let c = 0; c < nC; c++) for (let j = 0; j < 28; j++) { const u = j / 27, x = -.12 - u * Lt, wob = .05 * u + .02;
      p.set(x, Math.sin(u * 6 + t * 9 + c * 2.1) * wob + (c - 1.5) * .025 * u, Math.cos(u * 5 + t * 8 + c * 1.3) * wob);
      mist.set(c, j, p, (.05 + .42 * Math.pow(u, .75)) * (c === 0 ? 1.2 : .8), sstep(0, .06, u) * Math.pow(1 - u, 1.3) * (c === 0 ? .95 : .7)); }
    mist.commit(t);
    for (let c = 0; c < 2; c++) for (let j = 0; j < 40; j++) { const u = j / 39, x = -.05 - u * 1.5, ang = u * 16 - t * 14 + c * Math.PI, rad = .04 + .16 * u;
      p.set(x, Math.cos(ang) * rad, Math.sin(ang) * rad); spir.set(c, j, p, .008 + .012 * u, sstep(0, .05, u) * Math.pow(1 - u, 1.5) * .9); }
    spir.commit(t);
    for (let i = 0; i < nT; i++) { const [a, b, c, e] = TS[i], ph = fract(a + t * (1.8 + 1.4 * c)), x = -.1 - ph * Lt * (.6 + .4 * b), rad = (.02 + .3 * ph) * Math.sqrt(b), ang = e * 6.28 + ph * 2;
      p.set(x, Math.cos(ang) * rad, Math.sin(ang) * rad);
      const k = i % 5 === 4 ? 2 : i % 7 === 0 ? 1 : i % 3 === 0 ? 3 : 0; pt.set(i, p, k === 2 ? .2 + .35 * ph : k === 1 ? .08 : k === 3 ? .03 + .02 * c : .012 + .016 * c, (1 - ph) * (k === 2 ? .35 * sstep(0, .15, ph) : .6 + .4 * e), k); }
    pt.commit(t);
    return true;
  }, [ice, tip, mist, spir, pt]);
}

// =====================================================================
// 3. 命中爆炸（約 0.5 秒）：冰晶碎片四散、白霜霧、霜環
// =====================================================================
export function createExplosion(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 0.55;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 123);
  const fl = glow(0xd8f2ff, 1, ro + 12); obj.add(fl);
  const fl2 = glow(0x5aa8ff, .6, ro - 1); obj.add(fl2);
  // 碎冰晶
  // fx1：碎冰是細長的冰針，沿飛行方向排列（像概念圖往外噴的冰刃），不是翻滾的小方塊
  const nS = mobile ? 14 : 26, sh = makeShards('nd77', () => { const B = new GeoB(); crystal(B, { r: 0.026, h: 0.2, tt: 0.15, tb: 0.1, seed: 77, jit: 0.22, taper: .85 }); return B.build(); }, nS, ro + 4, { mobile }); obj.add(sh.obj); sh.mats.forEach(m => m.uniforms.uGlow.value = .7);
  const S = Array.from({ length: nS }, () => { const d = randDir(r); d.y = Math.abs(d.y) * .8 + .1; d.normalize(); return { d, v: 2.2 + r() * 2.6, s: .35 + r() * .65, ax: randDir(r), w: 6 + r() * 14, q0: new THREE.Quaternion().setFromUnitVectors(UP, d) }; });
  // 中心爆開的冰晶花（一瞬間長出來再碎掉）
  // fx1：冰晶從撞擊點往上、往外炸開成一叢長冰刺（中間一根最高）
  const B = new GeoB(); crystal(B, { r: .06, h: .3, tt: .26, tb: .05, pos: new V3(0, .12, 0), dir: new V3(.05, 1, .03), seed: 199, taper: .85 });
  for (let i = 0; i < (mobile ? 7 : 12); i++) { const d = randDir(r); d.y = Math.abs(d.y) * 1.4 + .35; d.normalize(); const L = .16 + r() * .22; crystal(B, { r: .035 + r() * .03, h: L, tt: .1 + L * .5, tb: .04, pos: d.clone().multiplyScalar(.06 + L * .45), dir: d, seed: 200 + i, taper: .8 }); }
  const bloomGeo = B.build('bloom'), bloom = makeIce(bloomGeo, ro + 3, { mobile, prepass: false }); obj.add(bloom);
  // 白霜霧團
  const nF = mobile ? 10 : 22, nSp = mobile ? 30 : 60, pt = pts(nF + nSp, { ro: ro + 2, f1: 0xb4cbdc, f2: 0xf4faff }); obj.add(pt.obj);
  const F = Array.from({ length: nF + nSp }, (_, i) => { const d = randDir(r); if (i < nF) d.y = d.y * .5 + .35; return { d: d.normalize(), a: r(), b: r(), c: r() }; });
  // 放射冰霜細絲＋霜環
  const nR = mobile ? 10 : 20, rays = ribbons(nR, 8, { ro: ro + 6, flow: 0, freq: 1.5, sharp: 3, add: .55, cross: 1.2, c1: 0xbfe6ff }); obj.add(rays.obj);
  const RD = Array.from({ length: nR }, () => ({ d: randDir(r), l: .12 + r() * .25, v: .8 + r() * .7 }));
  const ring = frostRing(ro + 1, mobile ? 48 : 96); obj.add(ring);
  // V0.1.28：碎冰往外飛的範圍上限（相對鏡頭距離）：森林裡主程式把爆炸放很大，碎冰會飛到鏡頭前蓋住畫面 → 飛散半徑 ≤ 鏡頭距離 30%
  { const _cp = new V3(), _hp = new V3(), _hs = new V3();
    sh.obj.children[0].onBeforeRender = (r, sc, cam) => { obj.getWorldPosition(_hp); cam.getWorldPosition(_cp); obj.getWorldScale(_hs);
      const k = Math.min(1, 0.3 * _hp.distanceTo(_cp) / Math.max(1.4 * _hs.x, 1e-6)); sh.obj.scale.setScalar(k); pt.obj.scale.setScalar(k); rays.obj.scale.setScalar(k); }; }
  const p = new V3(), q = new THREE.Quaternion();
  return fxApi(obj, t => { autoNear(obj, opts);
    const k = t / dur;
    fl.scale.setScalar(.6 + 1.8 * easeOut(k * 3)); glowOp(fl, Math.pow(1 - clamp(k * 5.5, 0, 1), 2));   // 白閃 ≤ 0.1 秒
    fl2.scale.setScalar(1.0 + 1.4 * easeOut(k * 2)); glowOp(fl2, .5 * (1 - clamp(k * 1.6, 0, 1)));
    const bs = easeOut(k * 8) * (1 - sstep(.3, .6, k) * .3); bloom.scale.setScalar(Math.max(bs, 1e-3)); bloom.userData.set(1 - sstep(.3, .6, k), 1.3);
    for (let i = 0; i < nS; i++) { const o = S[i], kk = 4, dist = o.v / kk * (1 - Math.exp(-kk * t));
      p.copy(o.d).multiplyScalar(.1 + dist); p.y -= 2.2 * t * t;
      _v.copy(o.d).multiplyScalar(o.v * Math.exp(-kk * t)); _v.y -= 4.4 * t; _v.normalize(); q.setFromUnitVectors(UP, _v); _q.setFromAxisAngle(UP, o.w * t); q.multiply(_q);
      sh.set(i, p, q, o.s * (1 - sstep(.65, 1, k) * .8), 1 - sstep(.7, 1, k)); }
    sh.commit();
    for (let i = 0; i < nF + nSp; i++) { const o = F[i];
      if (i < nF) { const e = easeOut(k * 1.6); p.copy(o.d).multiplyScalar((.1 + .55 * e) * (.6 + .5 * o.a)); p.y += .3 * k;
        pt.set(i, p, (.38 + .48 * e) * (.7 + .5 * o.b), (1 - sstep(.4, 1.05, k)) * sstep(0, .06, k) * .8, 2); }
      else { const e = easeOut(k * 1.3); p.copy(o.d).multiplyScalar((.15 + 1.25 * e) * (.5 + .6 * o.a)); p.y -= .4 * k * k;
        const kind = i % 4 === 0 ? 1 : i % 3 === 0 ? 3 : 0; pt.set(i, p, kind === 1 ? .1 + .06 * o.b : kind === 3 ? .035 : .015 + .015 * o.b, (1 - sstep(.5, 1, k)) * (kind === 1 ? Math.abs(Math.sin(t * 40 + i)) : 1), kind); } }
    pt.commit(t);
    for (let c = 0; c < nR; c++) { const o = RD[c], e = easeOut(k * 2.2) * o.v;
      for (let j = 0; j < 8; j++) { const u = j / 7; p.copy(o.d).multiplyScalar(.12 + e * (.35 + o.l * u)); rays.set(c, j, p, .01 + .008 * (1 - u), Math.sin(u * Math.PI) * (1 - sstep(.2, .6, k)) * .7); } }
    rays.commit(t);
    { const u = ring.material.uniforms; u.uR.value = .2 + .85 * easeOut(k * 1.4); u.uW.value = .12 + .3 * k; u.uOp.value = (1 - sstep(.3, 1, k)) * sstep(0, .05, k); u.uT.value = t; ring.visible = u.uOp.value > 0; }
    ring.position.y = -.05;
    return t < dur + .05;
  }, [fl, fl2, sh, bloom, { free: () => geoFree(bloomGeo) }, pt, rays, ring]);
}

// =====================================================================
// 4. 大範圍爆發（約 1 秒）：地面一圈圈冒冰刺的冰霜衝擊波＋3D 衝擊殼
// =====================================================================
export function createNova(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 1.0, R = 2.2;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 321);
  const disc = frostDisc(R, ro - 2, mobile ? 48 : 96, mobile); obj.add(disc);   // 地面結霜（2026-12-10 起真的畫出來）
  const sh3 = shell(ro + 1, mobile); obj.add(sh3);
  const fl = glow(0xd8f2ff, 1, ro + 12); fl.position.y = .3; obj.add(fl);
  // 冰刺：4 圈
  // fx1：像概念圖的「荊棘冰環」——冰刺集中在外圈一條密的環帶（內外交錯、往兩邊斜），中間只留少數矮冰刺
  const rings = mobile ? [[.5, 4], [1.05, 6], [1.62, 18], [1.95, 22]] : [[.5, 6], [1.05, 10], [1.62, 30], [1.95, 38]];
  const SP = []; for (const [rad, n] of rings) { const band = rad > 1.4; for (let i = 0; i < n; i++) { const a = (i + r() * .7) / n * Math.PI * 2, rr = rad + (r() - .5) * (band ? .2 : .25);
    SP.push({ pos: new V3(Math.cos(a) * rr, 0, Math.sin(a) * rr), a, rr, h: band ? (.42 + .62 * r()) * (r() < .15 ? 1.5 : 1) : .3 + .35 * r(), w: band ? .45 + r() * .4 : .4 + r() * .3, tilt: band ? (r() - .4) * 1.1 : .15 + r() * .4, tw: r() * 6, side: (r() - .5) * .7 }); } }
  // 效能：每根冰刺的朝向是固定的（跟時間無關）→ 建立時算一次（以前每格每根都重算、還 new 一個向量）
  for (const o of SP) o.q = new THREE.Quaternion().setFromAxisAngle(_v.set(-Math.sin(o.a), 0, Math.cos(o.a)), -o.tilt).multiply(_q.setFromAxisAngle(UP, o.tw)).multiply(_q2.setFromAxisAngle(X1, o.side * .4));
  const spikes = makeShards('sp51', () => spikeGeo(51), SP.length, ro + 4, { mobile, frost: 1.1 }); obj.add(spikes.obj); spikes.mats.forEach(m => m.uniforms.uGlow.value = .55);
  // 碎冰屑、霧
  // fx1：地面結霜＝波前掃過的地面留下一片閃爍的霜晶（nG 顆貼地的小亮點；不畫地面貼圖，遵守「招式不影響地表」）
  const nF = mobile ? 14 : 28, nD = mobile ? 60 : 120, nG = mobile ? 40 : 90, pt = pts(nF + nD + nG, { ro: ro + 8, f1: 0xa9c2d6, f2: 0xf0f7ff }); obj.add(pt.obj);
  const F = Array.from({ length: nF + nD + nG }, () => [r(), r(), r(), r()]);
  const wave = ribbons(1, 65, { ro: ro + 2, closed: true, flow: 1.2, freq: 22, sharp: 3, add: .3, cross: 2.2 }); obj.add(wave.obj);
  const p = new V3(), sv = new V3();
  const front = t => R * 1.05 * easeOut(t / .6);
  return fxApi(obj, t => { autoNear(obj, opts);
    const k = t / dur, rf = front(t), fade = 1 - sstep(.7, 1, k);
    disc.material.uniforms.uR.value = rf; disc.material.uniforms.uOp.value = fade; disc.material.uniforms.uEdge.value = 1 - sstep(.45, .75, k); disc.material.uniforms.uT.value = t;
    sh3.scale.set(rf, rf * .42, rf); sh3.material.uniforms.uOp.value = (1 - sstep(.2, .75, k)); sh3.material.uniforms.uT.value = t; sh3.visible = sh3.material.uniforms.uOp.value > 0;   // 效能：衝擊殼淡完之後整個不畫
    fl.scale.setScalar(1 + 3 * easeOut(k * 4)); glowOp(fl, Math.pow(1 - clamp(k * 10, 0, 1), 2));   // 白閃 ≤ 0.1 秒
    SP.forEach((o, i) => { const t0 = (o.rr / (R * 1.05)); const ta = .6 * (1 - Math.cbrt(1 - t0)); // 波前抵達的時間
      const e = t - ta; let g = 0; if (e > 0) g = e < .12 ? easeOut(e / .12) * 1.12 : 1.12 - .12 * sstep(.12, .22, e);
      const down = sstep(.92 * dur - ta * .3 - .25, dur, t);
      const hh = o.h * g * (1 - down * .9);
      sv.set(o.w * (.6 + .4 * Math.min(g, 1)), Math.max(hh, 1e-3), o.w * (.6 + .4 * Math.min(g, 1)));
      spikes.setS(i, o.pos, o.q, sv, e > 0 ? 1 - down : 0); });
    spikes.commit();
    for (let c = 0; c < 1; c++) for (let j = 0; j < 65; j++) { const a = j / 64 * Math.PI * 2; p.set(Math.cos(a) * rf, .12 + .05 * Math.sin(a * 7 + t * 5), Math.sin(a) * rf); wave.set(c, j, p, .16 + .1 * k, 1 - sstep(.35, .8, k)); }
    wave.commit(t);
    for (let i = 0; i < nF + nD; i++) { const [a, b, c, d] = F[i], ang = a * 6.28;
      if (i < nF) { const rr = rf * (.75 + .3 * b); p.set(Math.cos(ang) * rr, .15 + .25 * c * k, Math.sin(ang) * rr); pt.set(i, p, (.5 + .5 * c) * (.7 + .6 * k), (1 - sstep(.45, 1, k)) * sstep(0, .1, k) * .75, 2); }
      else { const ta = .6 * (1 - Math.cbrt(1 - b * .95)), e = Math.max(0, t - ta), rr = b * R + e * (.6 + c), y = e * (2.4 + 2 * d) - 4.5 * e * e;
        p.set(Math.cos(ang) * rr, Math.max(y, 0), Math.sin(ang) * rr); const kind = i % 5 === 0 ? 1 : i % 2 ? 3 : 0;
        pt.set(i, p, kind === 1 ? .12 : kind === 3 ? .04 + .03 * d : .02 + .02 * d, e > 0 ? (1 - sstep(.55, 1, k)) * (y > -.05 ? 1 : 0) : 0, kind); } }
    for (let i = nF + nD; i < nF + nD + nG; i++) { const [a, b, c, d] = F[i], rr = R * (.15 + .9 * Math.sqrt(b)), ang = a * 6.28, on = rf > rr ? 1 : 0, kind = i % 3 === 0 ? 1 : 0;
      p.set(Math.cos(ang) * rr, .012, Math.sin(ang) * rr);
      pt.set(i, p, kind ? .08 + .07 * c : .014 + .016 * c, on * fade * (kind ? Math.pow(Math.max(0, Math.sin(t * (4 + 6 * d) + c * 20)), 6) : .75), kind); }
    pt.commit(t);
    return t < dur + .05;
  }, [disc, sh3, fl, spikes, pt, wave]);
}

// =====================================================================
// 5. 元素柱（2 秒，高約 3）：地面刺出的巨大冰晶柱群
// =====================================================================
export function createPillar(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 2.0;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 555);
  // 每根晶柱各自一個網格（各自長高）；用同一份材質
  const defs = [{ r: .27, h: 2.25, tt: .85, x: 0, z: 0, tilt: 0 }];
  const nC = mobile ? 8 : 14;
  for (let i = 1; i < nC; i++) { const outer = i > (nC - 1) * .45, a = i * 2.39996 + r() * .3, d = outer ? .55 + r() * .3 : .22 + r() * .18, hh = outer ? .6 + r() * .7 : 1.0 + r() * .8;   // fx1：中間主柱明顯最高（像概念圖的一根尖塔）
    const rad = outer ? .1 + r() * .08 : .16 + r() * .09;
    defs.push({ r: rad, h: hh, tt: rad * (1.8 + r()), x: Math.cos(a) * d, z: Math.sin(a) * d, tilt: (outer ? .45 + r() * .35 : .12 + r() * .18), a }); }
  // 效能：所有晶柱的頂點放進同一個幾何（一次上傳、緩衝區從池子重用），每根晶柱只畫其中自己那一段（每根 72 個頂點）
  const CB = new GeoB(); defs.forEach((o, i) => crystal(CB, { r: o.r, h: o.h, tt: o.tt, flatBase: true, seed: 600 + i, jit: .12, taper: .92 }));
  const cgeo = CB.build('pil'), cv = geoViews(cgeo, 72);
  const crys = defs.map((o, i) => {
    const m = makeIce(cv[i], ro + 4 + (i % 3) * 3, { mobile, ns: .55, frost: 1.1 }); m.position.set(o.x, -.05, o.z);
    if (o.tilt) m.quaternion.setFromAxisAngle(new V3(-Math.sin(o.a), 0, Math.cos(o.a)), -o.tilt);
    m.userData.base = m.quaternion.clone(); obj.add(m); return m; });
  const disc = frostDisc(1.6, ro - 2, mobile ? 40 : 80, mobile); obj.add(disc);   // 地面結霜（2026-12-10 起真的畫出來）
  // fx1：底部一圈往外斜張開的冰刺（像概念圖冰柱根部炸開的一叢冰晶），跟晶柱一起刺出來
  const nBs = mobile ? 8 : 18, bsp = makeShards('sp52', () => spikeGeo(52), nBs, ro + 3, { mobile, frost: 1.2 }); obj.add(bsp.obj); bsp.mats.forEach(m => m.uniforms.uGlow.value = .6);
  const BS = Array.from({ length: nBs }, (_, i) => { const a = i / nBs * 6.28 + r() * .5, d = .3 + r() * .45, tilt = .55 + r() * .5;
    return { pos: new V3(Math.cos(a) * d, -.04, Math.sin(a) * d), q: new THREE.Quaternion().setFromAxisAngle(new V3(-Math.sin(a), 0, Math.cos(a)), -tilt).multiply(new THREE.Quaternion().setFromAxisAngle(UP, r() * 6)), sv: new V3(.45 + r() * .4, .45 + r() * .7, .45 + r() * .4), t0: .04 + r() * .12 }; });
  const _sv = new V3();
  // 底部碎冰塊
  const nK = mobile ? 10 : 20, nBr = mobile ? 12 : 26, sh = makeShards('sh88', () => shardGeo(88), nK + nBr, ro + 14, { mobile }); obj.add(sh.obj);
  // 最後碎裂：從晶柱各高度往外飛的碎冰
  const BR = Array.from({ length: nBr }, () => { const a = r() * 6.28, y = .2 + r() * 2.6; return { p0: new V3(Math.cos(a) * .25, y, Math.sin(a) * .25), d: new V3(Math.cos(a), .3 + r() * .5, Math.sin(a)).normalize(), v: 2 + r() * 3, s: .8 + r() * 1.4, ax: randDir(r), w: 6 + r() * 10 }; });
  const K = Array.from({ length: nK }, () => { const a = r() * 6.28; return { a, d: .45 + r() * .7, v: 1.5 + r() * 2.5, s: .6 + r() * 1.2, ax: randDir(r), w: 4 + r() * 8, rest: r() < .5 }; });
  // 寒氣：底部滾動的霧、往上爬的寒氣絲、冰屑星芒
  const nF = mobile ? 10 : 22, nD = mobile ? 50 : 110, pt = pts(nF + nD, { ro: ro + 18, f1: 0xa9c2d6, f2: 0xf0f7ff }); obj.add(pt.obj);
  const F = Array.from({ length: nF + nD }, () => [r(), r(), r(), r()]);
  const nW = mobile ? 3 : 6, wisps = ribbons(nW, 30, { ro: ro + 17, flow: .6, freq: 3, sharp: 5, add: .3, cross: 2.4 }); obj.add(wisps.obj);
  const W = Array.from({ length: nW }, () => [r(), r(), r()]);
  const fl = glow(0xa8dcff, .7, ro + 20); fl.position.y = .3; obj.add(fl);
  const p = new V3(), q = new THREE.Quaternion();
  return fxApi(obj, t => { autoNear(obj, opts);
    const end = sstep(dur - .45, dur, t);
    crys.forEach((m, i) => { const t0 = i === 0 ? 0 : .03 + (i % 5) * .035, e = t - t0; let g = 0;
      if (e > 0) g = e < .22 ? easeOut(e / .22) * 1.06 : 1.06 - .06 * sstep(.22, .4, e);
      m.scale.set(.8 + .2 * Math.min(g, 1), Math.max(g, 1e-3), .8 + .2 * Math.min(g, 1));
      m.position.y = -.05 - end * .4;
      m.userData.set((e > 0 ? 1 : 0) * (1 - end), 1 + .4 * Math.exp(-e * 6) + .1 * Math.sin(t * 3 + i)); });
    for (let i = 0; i < nBs; i++) { const o = BS[i], e = t - o.t0, g = e > 0 ? (e < .16 ? easeOut(e / .16) * 1.08 : 1.08 - .08 * sstep(.16, .3, e)) : 0;
      _sv.set(o.sv.x, Math.max(o.sv.y * g, 1e-3), o.sv.z); p.copy(o.pos); p.y -= end * .4; bsp.setS(i, p, o.q, _sv, e > 0 ? 1 - end : 0); }
    bsp.commit();
    disc.material.uniforms.uR.value = 1.6 * easeOut(t / .35); disc.material.uniforms.uOp.value = 1 - end; disc.material.uniforms.uEdge.value = 1 - sstep(.3, .6, t);
    fl.scale.setScalar(1.5 + 3 * easeOut(t * 4)); glowOp(fl, Math.pow(1 - clamp(t * 9, 0, 1), 2) * .9);   // 白閃 ≤ 0.1 秒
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
      if (i < nF) { const e = easeOut((t - .05) / .6), rr = (.45 + 1.1 * b) * (.5 + .5 * e) + .12 * t; p.set(Math.cos(ang + t * .15) * rr, .08 + .2 * c + .05 * t, Math.sin(ang + t * .15) * rr);
        pt.set(i, p, (.45 + .45 * c) * (.6 + .5 * e), sstep(.02, .2, t) * (1 - end) * .5, 2); }
      else { const ph = fract(b + t * (.25 + .3 * c)), rr = .35 + .7 * d, y = ph * 3.2; p.set(Math.cos(ang + ph) * rr, y, Math.sin(ang + ph) * rr);
        const kind = i % 6 === 0 ? 1 : i % 3 === 0 ? 3 : 0; pt.set(i, p, kind === 1 ? .14 : kind === 3 ? .045 : .02 + .02 * c, Math.sin(ph * Math.PI) * sstep(.1, .4, t) * (1 - end) * (kind === 1 ? Math.pow(Math.abs(Math.sin(t * 3 + i)), 4) : .9), kind); } }
    pt.commit(t);
    return t < dur;
  }, [...crys, { free: () => geoFree(cgeo) }, disc, bsp, sh, pt, wisps, fl]);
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
  float n = n2(vec2(sp * 2.2 / 6.2832 * 6., r * 6.) );   // 效能：原本這裡多算一個沒用到的雜訊，拿掉（結果一樣）
  float band = pow(s1, 3.) * (.55 + .6 * n);
  float fil = pow(1. - abs(sin(sp * 9. + n * 3.)), 10.) * .6 * smoothstep(.2, .7, s1);
  // fx1：再加一層更細的白色氣流絲（像概念圖一條條被捲進去的霜風），中心留一個暗的風眼
  float fil2 = pow(1. - abs(sin(sp * 23. + n * 5. + r * 4.)), 14.) * .45 * (.4 + .6 * n);
  float outer = smoothstep(1., .65, r), inner = smoothstep(.0, .25, r);
  float a = (band * .7 + fil + fil2 + .05) * outer * (.5 + .5 * inner) * uOp;
  float core = exp(-r * 7.) * (.1 + .4 * uB);
  vec3 c = mix(vec3(.5, .72, .9), vec3(.95, .99, 1.), clamp(band + fil + fil2, 0., 1.));
  float eye = smoothstep(.3, .06, r) * .6 * uOp * (1. - .6 * uB); c *= 1. - eye; a = max(a, eye * .8);
  float ed = clamp(.5 / max(abs(dot(normalize(vN), viewDirW(vW))), .2), 1., 2.4);   // V0.1.28：斜看／側看時加濃（以前側面比雷漩渦淡）；正面不變
  a = clamp(a * ed, 0., 1.);
  vec3 col = knee(c * a + vec3(.45, .85, 1.) * core * uOp);
  if (a + core < .003) discard;
  gl_FragColor = vec4(col, a * .9);
}`;
export function createVortex(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 2.8, Rv = 1.6;
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 777);
  // 漏斗面：極座標網格，中心往後凹
  const FDI = 1.5;
  const fg = geoC('funnel' + (mobile ? 1 : 0), () => { const nr = mobile ? 9 : 12, na = mobile ? 36 : 56, P = [], I = [];
    for (let i = 0; i <= nr; i++) for (let j = 0; j <= na; j++) { const rr = Math.pow(i / nr, 1.3) * Rv, a = j / na * Math.PI * 2; P.push(Math.cos(a) * rr, Math.sin(a) * rr, -FDI * Math.pow(1 - rr / Rv, 1.6)); }   // V0.1.28：漏斗加深（以前 0.7、側面只剩一條線）
    for (let i = 0; i < nr; i++) for (let j = 0; j < na; j++) { const a = i * (na + 1) + j, b = a + na + 1; I.push(a, b, a + 1, a + 1, b, b + 1); }
    const fg = new THREE.BufferGeometry(); fg.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); fg.setIndex(I); fg.computeVertexNormals(); return fg; });
  const funnel = fxMesh('VTX', fg, () => new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uOp: { value: 0 }, uB: { value: 0 } }, vertexShader: VTX_VS, fragmentShader: VTX_FS, ...PREMUL, side: THREE.DoubleSide }),
    u => { u.uT.value = 0; u.uOp.value = 0; u.uB.value = 0; }, ro), fm = funnel.material; funnel.scale.setScalar(1 / Rv * 1.6); obj.add(funnel);
  // （原本這裡還建了「第二層漏斗」的材質與網格，但從來沒有加進場景、畫面上沒有它 → 效能：不建了）
  // 螺旋寒氣絲（3D：一邊轉一邊往中心、往後）
  const nA = mobile ? 4 : 7, arms = ribbons(nA, 40, { ro: ro + 2, flow: 2.2, freq: 4, sharp: 5, add: .35, cross: 2.2 }); obj.add(arms.obj);
  const A = Array.from({ length: nA }, () => [r(), r(), r()]);
  // 碎冰晶、雪
  // fx1：碎冰是細長冰刃，順著螺旋的切線方向飛（像概念圖被風捲著走的冰片）
  const nS = mobile ? 16 : 34, sh = makeShards('nd31', () => { const B = new GeoB(); crystal(B, { r: 0.03, h: 0.22, tt: 0.17, tb: 0.13, seed: 31, jit: 0.2, taper: .85 }); return B.build(); }, nS, ro + 5, { mobile }); obj.add(sh.obj);
  const S = Array.from({ length: nS }, () => ({ a: r(), b: r(), c: r(), ax: randDir(r) }));
  const nP = mobile ? 120 : 260, pt = pts(nP, { ro: ro + 9 }); obj.add(pt.obj);
  const PP = Array.from({ length: nP }, () => [r(), r(), r(), r()]);
  // 中心凍結成的冰球
  const B = new GeoB(); chunk(B, { r: .3, detail: 1, seed: 9, jit: .14 }); for (let i = 0; i < (mobile ? 6 : 10); i++) { const d = randDir(r); crystal(B, { r: .05 + r() * .03, h: .16 + r() * .1, tt: .12, tb: .03, pos: d.clone().multiplyScalar(.26), dir: d, seed: 300 + i }); }
  const ballGeo = B.build('ball'), ball = makeIce(ballGeo, ro + 12, { mobile, frost: 1.2 }); obj.add(ball);
  const core = glow(0x9ad8ff, 0, ro + 15); obj.add(core);
  const boom = createExplosion({ mobile, scale: 1.5, renderOrder: ro + 16, seed: 991, dur: .5 }); boom.obj.visible = false; obj.add(boom.obj);
  const tB = dur - .45, p = new V3(), q = new THREE.Quaternion();
  const spiralPos = (ph, a0, out) => { // ph 0→1：從外圈捲到中心
    const rr = Rv * Math.pow(1 - ph, 1.35) + .04, ang = a0 * 6.28 + ph * 9 + 2.6 * Math.log(1 / (rr + .05));
    return out.set(Math.cos(ang) * rr, Math.sin(ang) * rr, -FDI * Math.pow(Math.max(0, 1 - rr / Rv), 1.6) + .1); };
  return fxApi(obj, t => { autoNear(obj, opts);
    const inA = sstep(0, .35, t), collapse = sstep(tB - .5, tB, t), bright = sstep(.2, tB, t), after = t > tB;
    fm.uniforms.uT.value = t; fm.uniforms.uOp.value = inA * (1 - collapse); fm.uniforms.uB.value = bright; funnel.visible = fm.uniforms.uOp.value > 0;   // 效能：漏斗淡完之後整個不畫
    const sc = (1 - collapse * .85); funnel.scale.setScalar(1.6 / Rv * sc);
    funnel.rotation.z = t * .6;
    const spawnEnd = tB - .7;
    for (let c = 0; c < nA; c++) { const [a0, b0, c0] = A[c];
      for (let j = 0; j < 40; j++) { const u = j / 39, ph = clamp(u * .85 + fract(t * .25 + b0) * .15, 0, 1); spiralPos(ph, a0 + t * .35, p); p.multiplyScalar(sc); if (c % 2) p.z = -p.z * .55; p.z += .05 + .1 * c0;   // 一半的寒氣絲沿前凸的那層走
        arms.set(c, j, p, (.09 + .06 * (1 - u)) * sc, Math.sin(u * Math.PI) * inA * (1 - collapse) * (.6 + .4 * bright)); } }
    arms.commit(t);
    for (let i = 0; i < nS; i++) { const o = S[i]; let ph = fract(o.a + t / (1.4 + o.b * .8)); const born = t - ph * (1.4 + o.b * .8);
      if (born > spawnEnd) ph = 1; spiralPos(ph, o.c, p); p.multiplyScalar(sc); if (i % 2) p.z = -p.z * .55;
      spiralPos(Math.min(1, ph + .02), o.c, _v2); _v2.multiplyScalar(sc); if (i % 2) _v2.z = -_v2.z * .55; _v2.sub(p); if (_v2.lengthSq() < 1e-8) _v2.set(0, 1, 0);
      q.setFromUnitVectors(UP, _v2.normalize()); _q.setFromAxisAngle(UP, t * 4 + o.a * 9); q.multiply(_q); sh.set(i, p, q, (.45 + .6 * o.b) * (1 - ph * .6), ph >= 1 ? 0 : sstep(0, .08, ph) * sstep(1, .85, ph) * inA * (after ? 0 : 1)); }
    sh.commit();
    for (let i = 0; i < nP; i++) { const [a, b, c, d] = PP[i]; let ph = fract(a + t / (1 + b)); const born = t - ph * (1 + b); if (born > spawnEnd) ph = 1;
      spiralPos(ph, c, p); p.multiplyScalar(sc); p.z += (d - .5) * .7 * (1 - ph);
      const kind = i % 9 === 0 ? 1 : i % 4 === 0 ? 3 : 0;
      pt.set(i, p, kind === 1 ? .1 : kind === 3 ? .04 + .02 * d : .014 + .018 * d, ph >= 1 || after ? 0 : sstep(0, .1, ph) * sstep(1, .8, ph) * inA * (.7 + .5 * bright), kind); }
    pt.commit(t);
    const bs = sstep(tB - 1.0, tB - .05, t); ball.scale.setScalar(Math.max(1e-3, (.4 + .95 * bs) * (1 + .05 * Math.sin(t * 30) * collapse)));
    ball.rotation.set(t * .5, t * 1.4, 0); ball.userData.set(after ? 0 : sstep(tB - 1.0, tB - .7, t), .8 + .5 * collapse);
    glowOp(core, after ? 0 : (.15 + .4 * bright) * inA * (1 - .4 * bs)); core.scale.setScalar(.6 + .7 * bright + collapse * .5);
    boom.obj.visible = after; if (after) boom.update(t - tB);
    return t < dur;
  }, [{ free: () => boom.dispose() }, funnel, arms, sh, pt, ball, { free: () => geoFree(ballGeo) }, core]);
}

// =====================================================================
// 7. 天降：巨大冰晶隕石從斜上方砸下（落地交給 createExplosion）
//    obj.position ＝ 落點；隕石在區域座標從 from 飛到原點
// =====================================================================
export function createMeteor(opts = {}) { CUR_MOB = !!opts.mobile;
  const mobile = !!opts.mobile, s = opts.scale ?? 1, ro = opts.renderOrder ?? 30, dur = opts.dur ?? 0.9;
  const from = (opts.from || new V3(-2.6, 4.4, 1.2)).clone();
  const obj = new THREE.Group(); obj.scale.setScalar(s);
  const r = mulberry32(opts.seed ?? 4242);
  const head = new THREE.Group(); obj.add(head);
  const vdir = new V3().copy(from).negate().normalize();
  // 隕石：一團冰塊＋多根大致朝同一方向（往前下方）長的粗冰晶，像一大塊冰晶簇
  // fx1：像概念圖的一顆巨大細長冰晶（尖端朝落下方向），周圍疊著幾片同方向的晶體＝層層切面；內部有發光的核心
  const B = new GeoB(); crystal(B, { r: .3, h: .62, tt: .78, tb: .38, pos: new V3(), dir: vdir, seed: 5, jit: .22, taper: .9 });
  const nc = mobile ? 5 : 9; for (let i = 0; i < nc; i++) { const side = randDir(r); side.addScaledVector(vdir, -side.dot(vdir)).normalize();
    const d = vdir.clone().addScaledVector(side, .05 + r() * .15).addScaledVector(randDir(r), .1).normalize();
    const L = .35 + r() * .35, rr = .1 + r() * .07; crystal(B, { r: rr, h: L, tt: .2 + r() * .2, tb: rr * 1.4, pos: side.multiplyScalar(.17 + r() * .07).addScaledVector(vdir, -.15 - r() * .35), dir: d, seed: 400 + i, jit: .18, taper: .85 }); }
  const geo = B.build('met');
  const tumble = new THREE.Group(); tumble.scale.setScalar(1.15); head.add(tumble);
  const ice = makeIce(geo, ro + 6, { mobile, frost: 1.0, core: 1.0, coreR: .2 }); tumble.add(ice);
  // V0.1.28：隕石頭的大小上限（相對鏡頭距離）：森林裡主程式縮放很大（約 12 倍），頭從鏡頭前飛過會蓋掉半個畫面 → 頭的半徑 ≤ 鏡頭距離 22%
  { const _cp = new V3(), _hp = new V3(), _hs = new V3();
    ice.children[0].onBeforeRender = (r, sc, cam) => { head.getWorldPosition(_hp); cam.getWorldPosition(_cp); obj.getWorldScale(_hs);
      const R = 0.9 * _hs.x; head.scale.setScalar(Math.min(1, 0.08 * _hp.distanceTo(_cp) / Math.max(R, 1e-6))); }; }
  const hg = glow(0x8cd0ff, .55, ro + 3); hg.scale.setScalar(1.4); head.add(hg);
  // 拖尾（區域：沿 -速度方向）
  const nC = mobile ? 3 : 6, mist = ribbons(nC, 34, { ro: ro, flow: 3, freq: 2.4, sharp: 4, add: .15, cross: 2.4 }); head.add(mist.obj);
  const nT = mobile ? 60 : 140, pt = pts(nT, { ro: ro + 10 }); head.add(pt.obj);
  const TS = Array.from({ length: nT }, () => [r(), r(), r(), r()]);
  const nS = mobile ? 6 : 12, sh = makeShards('sh61', () => shardGeo(61), nS, ro + 8, { mobile }); head.add(sh.obj);
  const SS = Array.from({ length: nS }, () => ({ a: r(), b: r(), c: r(), ax: randDir(r) }));
  const pa = new V3(), pb = new V3(), p = new V3(), q = new THREE.Quaternion();
  perpBasis(vdir, pa, pb);
  const L = 3.6;
  const api = fxApi(obj, t => { autoNear(obj, opts);
    const k = clamp(t / dur, 0, 1), e = k * k * (.4 + .6 * k) / 1;   // 加速落下
    head.position.copy(from).multiplyScalar(1 - e);
    tumble.quaternion.setFromAxisAngle(vdir, t * 1.6); tumble.rotateX(.15 * Math.sin(t * 3));
    ice.userData.set(1, .45);
    const flow = sstep(0, .15, t);
    for (let c = 0; c < nC; c++) for (let j = 0; j < 34; j++) { const u = j / 33, wob = .2 * u + .05;
      p.copy(vdir).multiplyScalar(-(.1 + u * L)).addScaledVector(pa, Math.sin(u * 4 + t * 7 + c * 1.9) * wob + (c - nC / 2) * .07 * u).addScaledVector(pb, Math.cos(u * 3.5 + t * 6 + c) * wob);
      mist.set(c, j, p, (.18 + .55 * Math.pow(u, .7)) * (c < 2 ? 1 : .65), flow * sstep(0, .06, u) * Math.pow(1 - u, 1.2) * (c < 2 ? .95 : .7)); }
    mist.commit(t);
    for (let i = 0; i < nT; i++) { const [a, b, c, d] = TS[i], ph = fract(a + t * (1.2 + c)), rad = (.15 + .7 * ph) * Math.sqrt(b), ang = d * 6.28 + ph * 2;
      p.copy(vdir).multiplyScalar(-(.2 + ph * L * (.5 + .5 * b))).addScaledVector(pa, Math.cos(ang) * rad).addScaledVector(pb, Math.sin(ang) * rad);
      const kind = i % 4 === 2 ? 2 : i % 6 === 0 ? 1 : i % 3 === 0 ? 3 : 0; pt.set(i, p, kind === 2 ? .3 + .55 * ph : kind === 1 ? .14 : kind === 3 ? .06 + .03 * c : .02 + .025 * c, flow * (1 - ph) * (kind === 2 ? .55 * sstep(0, .1, ph) : .6 + .4 * d), kind); }
    pt.commit(t);
    for (let i = 0; i < nS; i++) { const o = SS[i], ph = fract(o.a + t * (.9 + o.b)), rad = (.35 + .5 * ph) * (.5 + .5 * o.c), ang = o.c * 6.28 + ph;
      p.copy(vdir).multiplyScalar(-(.3 + ph * 2.2)).addScaledVector(pa, Math.cos(ang) * rad).addScaledVector(pb, Math.sin(ang) * rad);
      q.setFromAxisAngle(o.ax, t * 8 + o.a * 6); sh.set(i, p, q, (.6 + .8 * o.b) * (1 - ph * .5), flow * (1 - ph)); }
    sh.commit();
    if (k >= 1) api.landed = true;
    return k < 1;
  }, [ice, { free: () => geoFree(geo) }, hg, mist, pt, sh]);
  api.landed = false;
  return api;
}
