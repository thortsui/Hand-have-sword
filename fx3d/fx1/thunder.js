import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { PALS, glsl3 } from '../fxpalette.js'; const EL1 = PALS.fx1;   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js 的 PALS.fx1（快速版特效選這個風格時也讀同一張），數值跟原本寫死的一樣
// 1 號特效（精緻寫實版）雷系：從 classic 改來。閃電更細更俐落（亮白核心＋藍紫外緣、粗細有變化、會閃爍與重劈），
// 拿掉大片紫色光暈與電漿罩；加上地面焦痕（裂縫發光→餘燼）、飛濺的土石碎塊、橘色火星與煙。
// 2026-12-10 地面效果：焦痕改成樹枝狀電紋（白紫電光→橘色餘燼→由外往內冷成暗紅）＋外緣灰燼；爆炸、漩渦在主程式給了 opts.floor／opts.ground 時也畫。
// 雷系 3D 特效模組：所有閃電都是 3D 折線（中點位移＋分岔），以「沿著路徑、寬度朝向鏡頭」的帶狀網格繪製，
// 從任何角度看都是同一條立體閃電；電漿核心是球體網格＋沿視線取樣的體積 shader；光暈與火花用 billboard。
// 動畫一律由（時間＋種子）決定，不用 Math.random。

// ---------------- 共用：亂數 ----------------
function mul(a) { return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
function RNG(...k) { let h = 2166136261; for (const x of k) { h = Math.imul(h ^ (Math.floor(x) | 0), 16777619); h ^= h >>> 13; h = Math.imul(h, 0x5bd1e995); } return mul(h); }
const H = (...k) => RNG(...k)();
const clamp = (x, a, b) => x < a ? a : x > b ? b : x;
const lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
function unit(r) { const z = r() * 2 - 1, a = r() * 6.2832, s = Math.sqrt(1 - z * z); return [Math.cos(a) * s, z, Math.sin(a) * s]; }
function norm(v) { const l = Math.hypot(v[0], v[1], v[2]) || 1e-6; return [v[0] / l, v[1] / l, v[2] / l]; }

// 中點位移產生 3D 鋸齒折線（x,y,z,...）。粗層用 rc（決定大形，幾次/秒換一次），細層用 rf（每幀小抖動）
// 效能：以前每一層都 new 一個陣列、一個一個 push（每格幾百道閃電 × 5～8 層）→ 改成寫進重用的暫存區（Float64Array，數值跟以前完全一樣）。
//   回傳暫存區本身，點數放在 JN；d＝第幾組暫存區（strike 分岔時母線的點還要用，每一層分岔各用一組；直接呼叫的用第 3 組）
const JBUF = []; let JN = 0;
function jbuf(d, need) { let b = JBUF[d]; if (!b || b[0].length < need) b = JBUF[d] = [new Float64Array(Math.max(need, 3 * 1025)), new Float64Array(Math.max(need, 3 * 1025))]; return b; }
function jag(rc, rf, a, b, levels, rough, fine = 2, flat = false, fall = 0.56, d = 3) {
  const bf = jbuf(d, 3 * ((1 << levels) + 1)); let P = bf[levels & 1], Q = bf[1 - (levels & 1)], n = 2, r = rough;   // 來回換兩個暫存區，最後一定落在 bf[0]
  P[0] = a[0]; P[1] = a[1]; P[2] = a[2]; P[3] = b[0]; P[4] = b[1]; P[5] = b[2];
  for (let L = 0; L < levels; L++) {
    const rng = L >= levels - fine ? rf : rc; let o = 0;
    for (let i = 0; i < n - 1; i++) {
      const x0 = P[i * 3], y0 = P[i * 3 + 1], z0 = P[i * 3 + 2], x1 = P[i * 3 + 3], y1 = P[i * 3 + 4], z1 = P[i * 3 + 5];
      let dx = x1 - x0, dy = y1 - y0, dz = z1 - z0; const len = Math.hypot(dx, dy, dz) || 1e-6; dx /= len; dy /= len; dz /= len;
      let rx = rng() * 2 - 1, ry = flat ? 0 : rng() * 2 - 1, rz = rng() * 2 - 1; if (flat) rng();
      const dd = rx * dx + ry * dy + rz * dz; rx -= dd * dx; ry -= dd * dy; rz -= dd * dz;
      const s = len * r; Q[o++] = x0; Q[o++] = y0; Q[o++] = z0; Q[o++] = (x0 + x1) / 2 + rx * s; Q[o++] = (y0 + y1) / 2 + ry * s; Q[o++] = (z0 + z1) / 2 + rz * s;
    }
    Q[o++] = P[n * 3 - 3]; Q[o++] = P[n * 3 - 2]; Q[o++] = P[n * 3 - 1]; n = n * 2 - 1; const t = P; P = Q; Q = t; r *= fall;
  }
  JN = n; return P;
}
// 把多個控制點串成鋸齒折線（效能：結果寫進重用的暫存區 PJ，點數放在 JN；呼叫的人要馬上用掉）
let PJ = new Float64Array(3 * 2048); const _ja = [0, 0, 0], _jb = [0, 0, 0];
function polyJag(rc, rf, B, levels, rough, flat = false) {
  const n = B.length / 3, need = 3 * ((n - 1) * (1 << levels) + 1); if (PJ.length < need) PJ = new Float64Array(need * 2);
  let o = 0;
  for (let i = 0; i < n - 1; i++) {
    _ja[0] = B[i * 3]; _ja[1] = B[i * 3 + 1]; _ja[2] = B[i * 3 + 2]; _jb[0] = B[i * 3 + 3]; _jb[1] = B[i * 3 + 4]; _jb[2] = B[i * 3 + 5];
    const P = jag(rc, rf, _ja, _jb, levels, rough, levels, flat), m = JN * 3;
    for (let j = i ? 3 : 0; j < m; j++) PJ[o++] = P[j];
  }
  JN = o / 3; return PJ;
}
// 一道會分岔的閃電。o: lv rough fine w0 w1 b0 b1 br(分岔數) sp(分岔張開) bl(分岔長度比) grow(0..1 由起點長出去) flat
// 效能：分岔用的參數物件、起點／終點改成每一層重用一組（SO／SA／SE），不再每個分岔 new 一堆小物件；亂數取用的順序跟以前一樣 → 形狀完全一樣
//   回傳主線的點（暫存區），點數放在 SN
let SD = 0, SN = 0; const SO = [], SA = [], SE = [], MO = [];
function strike(rib, rc, rf, a, b, o, depth) {
  if (rib.mob && !o._m) { const m = MO[SD] || (MO[SD] = {}); Object.assign(m, o); m.grow = o.grow; m.flat = o.flat; m.fa = o.fa; m._m = 1; m.lv = Math.max(2, o.lv - 1); m.fi = Math.min(o.fi ?? 2, Math.max(1, o.lv - 2)); m.br = Math.max(0, (o.br ?? 0) - 1); o = m; depth = Math.min(depth, 1); }   // fx1：不再每次 new 物件   // 手機：路徑點減半、分岔少一個
  const sd = SD, P = jag(rc, rf, a, b, o.lv, o.ro, o.fi ?? 2, o.flat, o.fa ?? 0.56, sd), n = JN;
  const g = o.grow ?? 1; const cut = g >= 1 ? n : Math.floor((n - 1) * g) + 1;
  if (cut >= 2) { const f = (cut - 1) / (n - 1); rib.line(P, o.w0, lerp(o.w0, o.w1, f), o.b0, lerp(o.b0, o.b1, f), cut); }
  if (depth > 0 && o.br > 0) {
    let dx = b[0] - a[0], dy = b[1] - a[1], dz = b[2] - a[2]; const L = Math.hypot(dx, dy, dz), l0 = L || 1e-6; dx /= l0; dy /= l0; dz /= l0;
    const so = SO[sd] || (SO[sd] = {}), s = SA[sd] || (SA[sd] = [0, 0, 0]), e = SE[sd] || (SE[sd] = [0, 0, 0]);
    SD = sd + 1;
    for (let k = 0; k < o.br; k++) {
      const f = 0.12 + 0.68 * rc(), i = Math.floor(f * (n - 1));
      const z = rc() * 2 - 1, an = rc() * 6.2832, sn = Math.sqrt(1 - z * z), rx = Math.cos(an) * sn, ry = o.flat ? 0 : z, rz = Math.sin(an) * sn;
      let ex = dx + rx * o.sp, ey = dy + ry * o.sp, ez = dz + rz * o.sp; const el = Math.hypot(ex, ey, ez) || 1e-6; ex /= el; ey /= el; ez /= el;
      const bl = L * o.bl * (0.5 + 0.7 * rc());
      s[0] = P[i * 3]; s[1] = P[i * 3 + 1]; s[2] = P[i * 3 + 2]; e[0] = s[0] + ex * bl; e[1] = s[1] + ey * bl; e[2] = s[2] + ez * bl;
      const u = i / (n - 1);
      so.lv = Math.max(2, o.lv - 1); so.ro = Math.max(o.ro, 0.28); so.fi = o.fi; so.fa = 0.6; so.w0 = lerp(o.w0, o.w1, u) * 0.62; so.w1 = o.w1 * 0.5; so.b0 = lerp(o.b0, o.b1, u) * 0.85; so.b1 = o.b1 * 0.4;
      so.br = Math.max(1, o.br - 1); so.sp = o.sp; so.bl = o.bl; so.grow = g >= 1 ? 1 : clamp((g - f) / Math.max(0.05, 1 - f) * 1.3, 0, 1); so.flat = o.flat; so._m = o._m;
      strike(rib, rc, rf, s, e, so, depth - 1);
    }
    SD = sd;
  }
  SN = n; return P;
}

// ---------------- 共用：材質 ----------------
const PM = { transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
const EYE = `vec3 eyeOf(vec4 mv){ return projectionMatrix[2][3]==0. ? vec3(0.,0.,1.) : -mv.xyz; }`;

// ── 效能：品質係數。主程式每格把目前的品質寫在 globalThis.__fxq（1＝全品質，慢的時候往下降到約 0.4；沒設定＝1）──
//   電漿類著色器每個像素要算「3 次扭曲雜訊＋2～3 層電絲雜訊」：層數（uOct）、扭曲的後兩次（uWq）都是 uniform，
//   品質降低只改數值、不換著色器（不會重編）。所有材質共用下面這幾個 uniform 物件，每個特效的 update 一開頭呼叫 syncQ() 更新一次
const fxq = () => { const q = globalThis.__fxq; return typeof q === 'number' && q > 0 ? Math.min(1, q) : 1; };
const QU = { o3: { value: 3 }, o2: { value: 2 }, w: { value: 1 } };   // o3／o2＝桌機／手機目前要算幾層電絲（全品質 3／2 → 最低 1）；w＝扭曲雜訊後兩次的權重
function syncQ() { const q = fxq(), k = clamp((q - 0.4) / 0.6, 0, 1); QU.o3.value = 1 + 2 * k; QU.o2.value = 1 + k; QU.w.value = clamp((q - 0.4) / 0.35, 0, 1); }
// ── 效能：物件池。特效播完時不把材質／幾何丟掉，收進池子；下次同一種直接拿出來、把所有 uniform／狀態重設成新的值再用 ──
//   施放那一格就不必重新配置幾 MB 的頂點陣列、建材質、上傳緩衝區（那些是施放瞬間卡頓的來源）；每種最多留幾個，超過的照舊釋放
//   被主程式改過著色器的（怪物招式的 enemyTone 會改 fragmentShader）不回收，照舊釋放
const POOL = new Map();
function poolGet(key) { const a = POOL.get(key); return a && a.length ? a.pop() : null; }
function poolPut(key, it, max) { let a = POOL.get(key); if (!a) POOL.set(key, a = []); if (a.length >= max) return false; a.push(it); return true; }
const matOk = m => m.fragmentShader === m.userData._fs && !m.userData.enT;
function resetMat(m) { m.stencilWrite = false; m.stencilRef = 0; m.stencilFunc = THREE.AlwaysStencilFunc; m.stencilFail = m.stencilZFail = m.stencilZPass = THREE.KeepStencilOp; }   // 主程式會在元素球的材質上設模板（setStencil）→ 重用前還原
function resetMesh(mesh, order) { mesh.position.set(0, 0, 0); mesh.quaternion.identity(); mesh.scale.set(1, 1, 1); mesh.visible = true; mesh.renderOrder = order; }   // 主程式的 fx3dOrder 會把 renderOrder 加上一個基數 → 重用時設回模組原本的值
// 同參數的幾何只建一次、所有特效共用，永遠不釋放（種類是固定的幾種；真的太多種時才不快取，由特效自己釋放）
const GEO = new Map();
function geoC(key, make) { let g = GEO.get(key); if (!g) { g = make(); if (GEO.size < 48) { GEO.set(key, g); g.userData.shared = true; } } return g; }
// 一個「網格＋材質」：從池子拿，沒有才新建。setU(uniforms)＝把這次要的 uniform 值全部填好
function fxMesh(key, geo, mk, setU, order) {
  let it = poolGet(key);
  if (!it) { const mat = mk(); mat.userData._fs = mat.fragmentShader; const mesh = new THREE.Mesh(geo, mat); it = { mesh, mat, geo };
    it.free = () => { mesh.removeFromParent(); const g = it.geo; it.geo = null; if (g && !g.userData.shared) g.dispose(); if (matOk(mat)) poolPut(key, it, 8); }; }   // 池子滿了就直接丟掉、不呼叫 mat.dispose()（重用過的材質身上掛著好幾種場景狀態的 program，一釋放就全部被刪、下次施放會重編）
  else { it.mesh.geometry = it.geo = geo; resetMat(it.mat); }
  setU(it.mat.uniforms); resetMesh(it.mesh, order); return it;
}
// 只更新緩衝區有用到的那一段（以前每格把整個最大容量的陣列重新上傳，一條大閃電帶約 2 MB）
function upd(a, s, e, merge) { const r = a.updateRanges; if (merge) for (let i = 0; i < r.length; i++) { s = Math.min(s, r[i].start); e = Math.max(e, r[i].start + r[i].count); } a.clearUpdateRanges(); a.addUpdateRange(s, e - s); a.needsUpdate = true; }

// 帶狀閃電：每個點兩個頂點，在 vertex shader 依鏡頭方向展開寬度（3D 路徑＋朝鏡頭寬度）
// 畫面高度（像素）：用來保證細電弧至少約 1.5 像素寬（變細時改成降亮度，不會斷成虛線）。遊戲可呼叫 setViewportHeight()
const VH = { value: 720 };
export function setViewportHeight(h) { VH.value = h; }
// V0.1.28 classic：帶狀閃電改成「真的管子」：每個路徑點一圈 TN 個頂點（圓形截面），從側面、上面看都是一根圓管，不會扁成一片；
//   截面的亮度漸層用「法線跟視線的夾角」算（＝圓管投影到畫面上的離中心距離），所以正面看跟舊版帶狀閃電一模一樣（使用者認可的樣子）
let CUR_MOB = false;   // V0.1.28：目前正在建立的特效是不是手機版（工廠一開頭設定；手機：管子 3 邊、路徑點減半、分岔少一層）
const TN = 4;   // 4 邊（頂點一個朝鏡頭、兩個在輪廓）＋法線內插 → 看起來是圓管，三角形省 1/3
const RIB_VS = `attribute vec3 tang; attribute vec4 aw; uniform float uVH; uniform float uNear; varying vec3 vNv; varying vec3 vEv; varying float vB; varying float vK; varying float vNf;
void main(){ vec4 mv=modelViewMatrix*vec4(position,1.); vec3 tv=(modelViewMatrix*vec4(tang,0.)).xyz; float tl=length(tv); tv= tl>1e-7 ? tv/tl : vec3(0.,1.,0.);
 vec3 e=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):normalize(-mv.xyz); vec3 s1=cross(tv,e); float l=length(s1);
 s1 = l>1e-5 ? s1/l : normalize(cross(tv,vec3(.3,.8,.5))); vec3 s2=cross(s1,tv); float sc=length(modelViewMatrix[0].xyz);
 vec4 c0=projectionMatrix*mv; float px=2.*c0.w/(projectionMatrix[1][1]*uVH);
 float hw=aw.y*sc*1.6, hm=max(hw,px*3.);   // 閃電加粗（使用者：電要粗一點）
 vec3 n=cos(aw.x)*s1+sin(aw.x)*s2; mv.xyz+=n*hm; gl_Position=projectionMatrix*mv; vNv=n; vEv=e; vK=hw/hm; vB=aw.z*mix(.6,1.,vK);
 vNf=uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)):1.; }`;
const RIB_FS = `uniform vec3 uCore; uniform vec3 uHalo; uniform vec3 uInk; uniform float uInkA; uniform float uCoreW; uniform float uHaloA; varying vec3 vNv; varying vec3 vEv; varying float vB; varying float vK; varying float vNf;
// 橫切面漸層：中心白熱 → 中段亮色 → 邊緣飽和的元素色（紫／橘），一眼看得出「中間白、邊邊有顏色」
void main(){ float ndv=abs(dot(normalize(vNv),normalize(vEv))); float d=sqrt(max(1.-ndv*ndv,0.));
 float cw=mix(.85,max(uCoreW,.5),smoothstep(.25,1.,vK)); float core=uCoreW>0.?smoothstep(cw,cw*.55,d):0.;
 float mid=smoothstep(1.,.3,d), h=pow(max(1.-d*d,0.),1.5);
 float b=clamp(vB,0.,4.)*vNf; vec3 c=(uHalo*(h*.75+mid*.55)+mix(uHalo,uCore,.5)*mid*core*.4+uCore*core*1.1)*b;
 float a=clamp((core+(h*.6+mid*.5)*uHaloA*1.5)*min(b,1.2),0.,1.);
 float ink=smoothstep(.62,.9,d)*uInkA*min(b,1.);   // V0.1.28：外緣淡淡的深紫底（一般混色），亮背景讀得出電弧；暗背景看不出差別
 gl_FragColor=vec4(c*(1.-ink)+uInk*ink,max(a,ink)); }`;
class Ribbons {
  constructor(maxV, o = {}) {
    this.mob = CUR_MOB; const tn = this.tn = CUR_MOB ? 3 : TN; this.maxV = maxV; const g = this.geo = new THREE.BufferGeometry();
    this.pos = new Float32Array(maxV * 3); this.tan = new Float32Array(maxV * 3); this.aw = new Float32Array(maxV * 4); this.idx = new Uint32Array(maxV * 6);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(D)); g.setAttribute('tang', new THREE.BufferAttribute(this.tan, 3).setUsage(D));
    g.setAttribute('aw', new THREE.BufferAttribute(this.aw, 4).setUsage(D)); g.setIndex(new THREE.BufferAttribute(this.idx, 1).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uCore: { value: new THREE.Color() }, uHalo: { value: new THREE.Color() }, uInk: { value: new THREE.Color(0x2a1660) }, uInkA: { value: 0.4 }, uCoreW: { value: 0.3 }, uHaloA: { value: 0.55 }, uVH: VH, uNear: { value: 0 } }, vertexShader: RIB_VS, fragmentShader: RIB_FS, ...PM, depthTest: o.depthTest ?? true, side: THREE.FrontSide });
    this.mat.userData._fs = this.mat.fragmentShader;
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.n = 0; this.ni = 0;
    this.lens = []; this.ln = 0; this.li = 0; this.d0 = -1;   // 效能：上一格每條線的點數（索引只跟這個有關 → 前面一樣的部分不必重寫、不必重傳）
  }
  // 效能：新建或從池子拿出來都走這裡：把所有 uniform、狀態設成這次要的值
  init(o) {
    const u = this.mat.uniforms; u.uCore.value.set(o.core ?? 0xfdfbff); u.uHalo.value.set(o.halo ?? 0x8478ff); u.uInk.value.set(0x1c1650); u.uInkA.value = o.inkA ?? 0.4; u.uCoreW.value = o.coreW ?? 0.3; u.uHaloA.value = o.haloA ?? 0.55; u.uNear.value = 0;
    resetMat(this.mat); resetMesh(this.mesh, o.order ?? 3); this.mob = CUR_MOB; this.n = 0; this.ni = 0; this.geo.setDrawRange(0, 0); return this;
  }
  free() { this.mesh.removeFromParent(); if (matOk(this.mat) && poolPut(this.key, this, this.maxV > 20000 ? 3 : 6)) return; this.geo.dispose(); }   // 池子滿了只釋放幾何；材質不 dispose（理由見 fxMesh）
  begin() { this.n = 0; this.ni = 0; this.li = 0; this.d0 = -1; SD = 0; }
  line(P, w0, w1, b0, b1, np = P.length / 3) {
    const TN = this.tn; if (np < 2 || this.n + np * TN > this.maxV) return;
    const { pos, tan, aw, idx } = this; let v = this.n;
    // 效能：這條線的點數跟上一格同一個位置的線一樣（而且前面都一樣）→ 索引原封不動，不用重寫
    const same = this.d0 < 0 && this.li < this.ln && this.lens[this.li] === np; this.lens[this.li++] = np;
    if (!same && this.d0 < 0) this.d0 = this.ni;
    for (let i = 0; i < np; i++) {
      const u = i / (np - 1), a = Math.max(0, i - 1), c = Math.min(np - 1, i + 1);
      const tx = P[c * 3] - P[a * 3], ty = P[c * 3 + 1] - P[a * 3 + 1], tz = P[c * 3 + 2] - P[a * 3 + 2], w = lerp(w0, w1, u), b = lerp(b0, b1, u);
      for (let s = 0; s < TN; s++) {
        pos[v * 3] = P[i * 3]; pos[v * 3 + 1] = P[i * 3 + 1]; pos[v * 3 + 2] = P[i * 3 + 2]; tan[v * 3] = tx; tan[v * 3 + 1] = ty; tan[v * 3 + 2] = tz;
        aw[v * 4] = s / TN * 6.2832; aw[v * 4 + 1] = w; aw[v * 4 + 2] = b; aw[v * 4 + 3] = u; v++;
      }
      if (!same && i < np - 1) { const o = v - TN; for (let s = 0; s < TN; s++) { const p0 = o + s, p1 = o + (s + 1) % TN; idx[this.ni++] = p0; idx[this.ni++] = p0 + TN; idx[this.ni++] = p1; idx[this.ni++] = p1; idx[this.ni++] = p0 + TN; idx[this.ni++] = p1 + TN; } }
    }
    if (same) this.ni += (np - 1) * TN * 6;
    this.n = v;
  }
  spark(x, y, z, vx, vy, vz, len, w, b) { const P = _sp6; P[0] = x; P[1] = y; P[2] = z; P[3] = x - vx * len; P[4] = y - vy * len; P[5] = z - vz * len; this.line(P, w, w * 0.5, b, b * 0.2, 2); }
  ring(rc, rf, cx, cy, cz, R, seg, lv, ro, w, b, flat = true, yj = 0) {
    const B = _rb; B.length = 0; const a0 = rc() * 6.28;
    for (let i = 0; i <= seg; i++) { const a = a0 + i / seg * 6.2832, rr = R * (1 + (rc() - .5) * 0.08); B.push(cx + Math.cos(a) * rr, cy + (rc() - .5) * yj, cz + Math.sin(a) * rr); }
    B[B.length - 3] = B[0]; B[B.length - 2] = B[1]; B[B.length - 1] = B[2];
    const P = polyJag(rc, rf, B, lv, ro, flat); this.line(P, w, w, b, b, JN);
  }
  end() {
    const g = this.geo, n = this.n; g.setDrawRange(0, this.ni); this.ln = this.li;
    if (n > 0) { upd(g.attributes.position, 0, n * 3); upd(g.attributes.tang, 0, n * 3); upd(g.attributes.aw, 0, n * 4); }
    if (this.d0 >= 0 && this.ni > this.d0) upd(g.index, this.d0, this.ni, true);   // 索引只傳「跟上一格不一樣」的那一段（上一段還沒傳出去的話併在一起）
  }
}
const _sp6 = new Float64Array(6), _rb = [];
// 效能：閃電帶從池子拿（同樣容量的重用同一組陣列與 GPU 緩衝區）
function ribbons(maxV, o = {}) {
  const tn = CUR_MOB ? 3 : TN; maxV = Math.min(65000, Math.ceil(maxV * tn / 2));
  const key = 'R' + tn + '|' + maxV + '|' + ((o.depthTest ?? true) ? 1 : 0);
  const r = poolGet(key) || new Ribbons(maxV, o); r.key = key; return r.init(o);
}
// 近鏡頭淡出（V0.1.28，從 V0.1.27 移植）：模組自己用「物件世界縮放」換算，離鏡頭 < 0.6 個區域單位的部分淡掉；有 opts.nearFade 取較大值
const NEAR_K = 0.6, _ws = new THREE.Vector3();
function autoNear(obj, opts) {
  obj.updateWorldMatrix(true, false); obj.getWorldScale(_ws);
  const n = Math.max(opts.nearFade || 0, NEAR_K * _ws.x); if (obj.userData._near === n) return; obj.userData._near = n;
  obj.traverse(o => { const m = o.material; if (m && m.uniforms && m.uniforms.uNear) m.uniforms.uNear.value = n; });
}

// 光暈／火花點：instanced billboard
const GL_VS = `attribute vec3 iPos; attribute vec4 iCol; attribute vec2 iSK; uniform float uNear; varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ vec4 mv=modelViewMatrix*vec4(iPos,1.); float sc=length(modelViewMatrix[0].xyz); float nf=uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)-iSK.x*sc*.5):1.; mv.xy+=position.xy*iSK.x*sc;
 vec4 m3=mv; m3.z+=position.z*iSK.x*sc; gl_Position=projectionMatrix*m3; vUv=position.xy; vC=iCol*vec4(1.,1.,1.,nf); vK=iSK.y*nf; }`;
const GL_FS = `varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ float r2=dot(vUv,vUv); if(r2>1.) discard; float g=(exp(-r2*3.2)-.0408)/.9592; g=g*(.35+.65*g);
 float k=exp(-r2*26.)*vK; vec3 c=vC.rgb*g+vec3(1.,.97,1.)*k; float a=clamp(g*vC.a+k*.9,0.,1.); gl_FragColor=vec4(c,a); }`;
class Glows {
  constructor(max, o = {}) {
    const g = this.geo = new THREE.InstancedBufferGeometry(); const q = geoC('glow' + (CUR_MOB ? 0 : 1), () => new THREE.IcosahedronGeometry(1, CUR_MOB ? 0 : 1));   // 手機：20 面   /* 立體：球，不是平面方片 */
    g.index = q.index ? q.index.clone() : null; g.setAttribute('position', q.attributes.position.clone());   // 效能：基本球只算一次，每組光點複製一份頂點（不共用緩衝區）
    this.p = new Float32Array(max * 3); this.c = new Float32Array(max * 4); this.s = new Float32Array(max * 2); this.max = max;
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iCol', new THREE.InstancedBufferAttribute(this.c, 4).setUsage(D)); g.setAttribute('iSK', new THREE.InstancedBufferAttribute(this.s, 2).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uNear: { value: 0 } }, vertexShader: GL_VS, fragmentShader: GL_FS, ...PM, depthTest: o.depthTest ?? false });
    this.mat.userData._fs = this.mat.fragmentShader;
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.n = 0;
  }
  init(o) { this.mat.uniforms.uNear.value = 0; resetMat(this.mat); resetMesh(this.mesh, o.order ?? 4); this.n = 0; this.geo.instanceCount = 0; return this; }
  free() { this.mesh.removeFromParent(); if (matOk(this.mat) && poolPut(this.key, this, 8)) return; this.geo.dispose(); }   // 池子滿了只釋放幾何；材質不 dispose（理由見 fxMesh）
  begin() { this.n = 0; }
  add(x, y, z, size, r, g, b, a, core = 0) {
    if (this.n >= this.max || size <= 0) return; const i = this.n++, p = this.p, c = this.c, s = this.s;
    p[i * 3] = x; p[i * 3 + 1] = y; p[i * 3 + 2] = z; c[i * 4] = r; c[i * 4 + 1] = g; c[i * 4 + 2] = b; c[i * 4 + 3] = a; s[i * 2] = size; s[i * 2 + 1] = core;   // 效能：直接寫陣列（以前每個光點 new 三個小陣列）
  }
  end() { this.geo.instanceCount = this.n; if (this.n > 0) for (const k of ['iPos', 'iCol', 'iSK']) this.geo.attributes[k].needsUpdate = true; }
}
function glows(max, o = {}) { const key = 'G' + (CUR_MOB ? 1 : 0) + '|' + max + '|' + ((o.depthTest ?? false) ? 1 : 0); const g = poolGet(key) || new Glows(max, o); g.key = key; return g.init(o); }

// 3D 雜訊（電漿殼、雷柱、漩渦盤共用）
const NOISE = `float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
 return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }`;
// 電漿殼／體積：細電絲（扭曲後的高次方稜線雜訊）＋邊緣或中心的電離光
const PL_VS = `varying vec3 vN; varying vec3 vE; varying vec3 vP; ${EYE}
void main(){ vP=position; vN=normalMatrix*normal; vec4 mv=modelViewMatrix*vec4(position,1.); vE=eyeOf(mv); gl_Position=projectionMatrix*mv; }`;
// 效能：uOct＝目前要算幾層電絲（跟著品質降，可以是小數：最後一層慢慢淡成它的平均值 0.162）、uOctB＝全品質的層數（桌機 3／手機 2）、
//   uWq＝扭曲雜訊後兩次的權重（0 時只算一次、另外兩個方向用同一個值代替）。全品質（uOct＝uOctB、uWq＝1）時算出來的跟原本完全一樣
const PL_FS = `uniform float uT; uniform float uA; uniform float uMode; uniform float uOct; uniform float uOctB; uniform float uWq; uniform float uFS; uniform vec3 uC; uniform vec3 uFlow;
uniform float uCut; uniform vec4 uYF; uniform vec2 uRing; varying vec3 vN; varying vec3 vE; varying vec3 vP; ${NOISE}
float fil(vec3 q){ float w0=vn(q*1.1+uT*.6); vec2 w1=vec2(1.-w0,w0); if(uWq>0.) w1=mix(w1,vec2(vn(q*1.1+5.2-uT*.5),vn(q*1.1+9.1+uT*.4)),uWq);
 vec3 w=q+.85*vec3(w0,w1); float s=0.,a=1.;
 for(int i=0;i<3;i++){ float fi=float(i); if(fi>=uOctB) break; float k=clamp(uOct-fi,0.,1.);
  if(k>0.){ float n=vn(w); float rd=1.-abs(n*2.-1.); float v=pow(rd,22.)+.25*pow(rd,5.); s+=a*(k<1.?mix(.162,v,k):v); w=w*2.1+vec3(1.3,7.1,4.2); } else s+=a*.162;
  a*=.62; } return s; }
void main(){ if(vP.y<uCut) discard; vec3 N=normalize(vN),E=normalize(vE); float ndv=abs(dot(N,E));
 float yf = mix(1.,clamp(1.-(vP.y-uYF.x)/uYF.y,0.,1.)*clamp((vP.y-uYF.z)/uYF.w,0.,1.),step(.001,uYF.y));
 if(uRing.y>0.){ float rr=length(vP.xy); yf*=pow(clamp(1.-abs(rr-uRing.x)/uRing.y,0.,1.),1.5); }
 if(uA*yf<.0005) discard;   // 效能：這一點已經淡到看不見（上下兩端、淡出結束）→ 不算雜訊
 float f=fil(vP*uFS+uFlow*uT);
 float w = uMode<.5 ? pow(1.-ndv,2.) : pow(ndv,1.6);
 float a=uA*yf*clamp(w*.75+f*(.22+.9*w),0.,1.);
 vec3 c=uA*yf*(uC*w*.85+mix(uC,vec3(1.,.97,1.),.65)*f*(.25+1.1*w));
 gl_FragColor=vec4(c,a); }`;
function plasmaMat(o = {}) {
  return new THREE.ShaderMaterial({
    uniforms: { uT: { value: 0 }, uA: { value: 1 }, uMode: { value: 0 }, uOct: o.mobile ? QU.o2 : QU.o3, uOctB: { value: o.mobile ? 2 : 3 }, uWq: QU.w, uFS: { value: 2.2 }, uC: { value: new THREE.Color() }, uFlow: { value: new THREE.Vector3() }, uCut: { value: -1e9 }, uYF: { value: new THREE.Vector4(0, 0, 0, 1) }, uRing: { value: new THREE.Vector2() } },
    vertexShader: PL_VS, fragmentShader: PL_FS, ...PM, depthTest: o.depthTest ?? false, side: THREE.DoubleSide
  });
}
// 效能：電漿網格（材質從池子拿、幾何共用）。o 跟以前 plasmaMat 的參數一樣
function plasma(geo, o, order) {
  return fxMesh('PL' + (o.mobile ? 1 : 0), geo, () => plasmaMat(o), u => { u.uT.value = 0; u.uA.value = 1; u.uMode.value = o.mode ?? 0; u.uFS.value = o.fs ?? 2.2; u.uC.value.set(o.color ?? 0x8a52ff);
    const f = o.flow ?? [0, 0, 0], y = o.yf ?? [0, 0, 0, 1], r = o.ring ?? [0, 0]; u.uFlow.value.set(f[0], f[1], f[2]); u.uCut.value = o.cut ?? -1e9; u.uYF.value.set(y[0], y[1], y[2], y[3]); u.uRing.value.set(r[0], r[1]); }, order);
}
// 效能：透明度是 0 的網格整個不畫（結果一樣）
function setA(it, a) { it.mat.uniforms.uA.value = a; it.mesh.visible = a > 0; }

// 共用頂點 shader（子彈頭、漩渦盤）
const MT_VS = `varying vec3 vN; varying vec3 vE; varying vec3 vP; varying vec3 vUp; ${EYE}
void main(){ vP=position; vN=normalMatrix*normal; vUp=normalize(normalMatrix*vec3(0.,1.,0.)); vec4 mv=modelViewMatrix*vec4(position,1.); vE=eyeOf(mv); gl_Position=projectionMatrix*mv; }`;
// 白熱高溫核（子彈頭）
const HOT_FS = `varying vec3 vN; varying vec3 vE; varying vec3 vP; varying vec3 vUp; uniform float uA;
void main(){ float ndv=clamp(abs(dot(normalize(vN),normalize(vE))),0.,1.); vec3 c=mix(vec3(.62,.4,1.),vec3(1.,.98,1.),smoothstep(.15,.7,ndv)); float a=smoothstep(0.,.45,ndv)*uA; gl_FragColor=vec4(c*a*1.2,a); }`;
function hotMat() { return new THREE.ShaderMaterial({ uniforms: { uA: { value: 1 } }, vertexShader: MT_VS, fragmentShader: HOT_FS, ...PM, depthTest: true }); }

// 漩渦盤：螺旋電漿條紋
const VX_FS = `uniform float uT; uniform float uA; uniform float uRot; uniform float uOct; uniform float uOctB; varying vec3 vN; varying vec3 vE; varying vec3 vP; varying vec3 vUp; ${NOISE}
// fx1：電絲更細更亮、電絲帶之間是暗紫黑的煙（一般混色、會變暗 → 亮背景也看得出漩渦），中心不再是一大團白光
void main(){ float r=length(vP.xy); float an=atan(vP.y,vP.x);
 float s=an*3./6.2832+log(max(r,.02))*1.35-uRot; float st=1.-abs(fract(s)*2.-1.);
 vec3 q=vec3(cos(an-uRot*2.1+log(r)*2.)*r*4.,sin(an-uRot*2.1+log(r)*2.)*r*4.,uT*.6);
 float n=vn(q*1.7); float fl=pow(1.-abs(n*2.-1.),20.);
 if(uOctB>2.5){ float k2=clamp(uOct-2.,0.,1.);
  if(k2>0.){ float n2=vn(q*3.9+3.); float v2=pow(1.-abs(n2*2.-1.),16.); fl+=.6*(k2<1.?mix(.1156,v2,k2):v2); } else fl+=.6*.1156; }
 float band=pow(st,3.)*(.55+.45*vn(q*.8+7.));
 float rim=smoothstep(1.,.78,r)*smoothstep(.0,.12,r); float core=exp(-r*r*70.);
 float smoke=(1.-st)*(.6+.4*vn(q*1.1+2.))*rim;
 vec3 c=(vec3(.4,.36,.95)*band*.4+vec3(.88,.86,1.)*fl*(.35+1.3*band))*rim+vec3(1.)*core*.55+vec3(.035,.03,.06)*smoke;
 float a=clamp((band*.4+fl*.7)*rim+smoke*.55+core*.7,0.,1.);
 gl_FragColor=vec4(c*uA,a*uA); }`;
function vortexMat(mobile) { return new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uA: { value: 1 }, uRot: { value: 0 }, uOct: mobile ? QU.o2 : QU.o3, uOctB: { value: mobile ? 2 : 3 } }, vertexShader: MT_VS, fragmentShader: VX_FS, ...PM, depthTest: false, side: THREE.DoubleSide }); }

const _q = new THREE.Quaternion(), _v = new THREE.Vector3();
function localDir(obj, d) { obj.updateWorldMatrix(true, false); obj.getWorldQuaternion(_q).invert(); return _v.copy(d).applyQuaternion(_q).normalize(); }
// 效能：dispose 改成把各部件收回池子（可重複呼叫；收回之後 update 不再動任何東西，避免寫到已經被別的特效拿去用的部件）。每格 update 前先同步品質係數
function api(obj, update, parts) { let dead = false; return { obj, update(t, dt, st) { if (dead) return false; syncQ(); return update(t, dt, st); }, dispose() { if (dead) return; dead = true; obj.removeFromParent(); for (const p of parts) p.free(); } }; }
const PURP = [0.55, 0.3, 1.0];

const VIO = [0.5, 0.45, 1.0];   // fx1：概念圖的藍紫色（比 classic 的紫偏藍、淡一點）

// ---------------- fx1 共用：重用的參數物件／向量（update 裡不 new） ----------------
function SOpt(o, lv, ro, w0, w1, b0, b1, br, sp, bl, grow = 1, flat = false, fi = 2, fa = 0.56) { o.lv = lv; o.ro = ro; o.w0 = w0; o.w1 = w1; o.b0 = b0; o.b1 = b1; o.br = br; o.sp = sp; o.bl = bl; o.grow = grow; o.flat = flat; o.fi = fi; o.fa = fa; o._m = 0; return o; }
function V3(a, x, y, z) { a[0] = x; a[1] = y; a[2] = z; return a; }
function unitTo(r, a) { const z = r() * 2 - 1, an = r() * 6.2832, s = Math.sqrt(1 - z * z); a[0] = Math.cos(an) * s; a[1] = z; a[2] = Math.sin(an) * s; return a; }
// 閃電的閃爍：真的閃電會「亮－暗－再劈一次」，不是平順的呼吸
function flicker(id, t) { const k = Math.floor(t * 24), h = H(id, k); return h < 0.12 ? 0.35 : h > 0.86 ? 1.35 : 0.8 + 0.3 * H(id, k, 1); }

// ---------------- fx1 共用：飛濺的土石碎塊（instanced 低面數石塊，一般混色、會擋住後面；剛炸開時邊緣燒紅） ----------------
const DB_VS = `attribute vec3 iPos; attribute vec4 iQ; attribute vec3 iS; varying vec3 vN; varying float vH; varying float vA; varying float vY;
vec3 qr(vec4 q, vec3 v){ return v+2.*cross(q.xyz,cross(q.xyz,v)+q.w*v); }
void main(){ vec3 lp=qr(iQ,position*vec3(1.,.6,.8)); vec4 mv=modelViewMatrix*vec4(iPos+lp*iS.x,1.); gl_Position=projectionMatrix*mv;
 vec3 n=qr(iQ,normal); vN=normalize(normalMatrix*n); vY=n.y; vH=iS.y; vA=iS.z; }`;
const DB_FS = `varying vec3 vN; varying float vH; varying float vA; varying float vY;
void main(){ vec3 N=normalize(vN); float l=.3+.7*clamp(vY*.5+.5,0.,1.); float rim=pow(1.-abs(N.z),2.);
 vec3 c=vec3(.085,.07,.06)*l+vec3(1.,.42,.13)*vH*(.3+rim)+vec3(.7,.66,1.)*vH*vH*rim*.7;
 gl_FragColor=vec4(c*vA,vA); }`;
class Debris {
  constructor(max) {
    const g = this.geo = new THREE.InstancedBufferGeometry(); const q = geoC('rock', () => new THREE.IcosahedronGeometry(1, 0));
    g.setAttribute('position', q.attributes.position.clone()); g.setAttribute('normal', q.attributes.normal.clone());
    this.p = new Float32Array(max * 3); this.q = new Float32Array(max * 4); this.s = new Float32Array(max * 3); this.max = max;
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iQ', new THREE.InstancedBufferAttribute(this.q, 4).setUsage(D)); g.setAttribute('iS', new THREE.InstancedBufferAttribute(this.s, 3).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ vertexShader: DB_VS, fragmentShader: DB_FS, ...PM, depthTest: true }); this.mat.userData._fs = this.mat.fragmentShader;
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.n = 0;
  }
  init(o) { resetMat(this.mat); resetMesh(this.mesh, o.order ?? 2); this.n = 0; this.geo.instanceCount = 0; return this; }
  free() { this.mesh.removeFromParent(); if (matOk(this.mat) && poolPut(this.key, this, 8)) return; this.geo.dispose(); }
  begin() { this.n = 0; }
  // 軸 (ax,ay,az) 要是單位向量；ang＝旋轉角
  add(x, y, z, size, ax, ay, az, ang, hot, a) {
    if (this.n >= this.max || size <= 0 || a <= 0.01) return; const i = this.n++, h = ang * 0.5, sn = Math.sin(h);
    this.p[i * 3] = x; this.p[i * 3 + 1] = y; this.p[i * 3 + 2] = z;
    this.q[i * 4] = ax * sn; this.q[i * 4 + 1] = ay * sn; this.q[i * 4 + 2] = az * sn; this.q[i * 4 + 3] = Math.cos(h);
    this.s[i * 3] = size; this.s[i * 3 + 1] = hot; this.s[i * 3 + 2] = Math.min(1, a);
  }
  end() { this.geo.instanceCount = this.n; if (this.n > 0) for (const k of ['iPos', 'iQ', 'iS']) this.geo.attributes[k].needsUpdate = true; }
}
function debris(max, o = {}) { const key = 'D|' + max; const d = poolGet(key) || new Debris(max); d.key = key; return d.init(o); }
// 一顆碎塊的拋物線（往外＋往上噴、空氣阻力、重力、落地停住）。r＝這顆的亂數
const _dA = [0, 0, 0], _dB = [0, 0, 0];
function rockArc(db, r, t, spd, up, g, hotK, a, ground = true, sz = 1) {
  const d = unitTo(r, _dA); d[1] = Math.abs(d[1]) * up + 0.25; const l = Math.hypot(d[0], d[1], d[2]); const v = spd * (0.6 + 0.8 * r());
  const k = 1.4, s = (1 - Math.exp(-k * t)) / k; let y = d[1] / l * v * s - 0.5 * g * t * t; const size = (0.018 + 0.05 * r() * r()) * sz;
  const ax = unitTo(r, _dB), hot = hotK * (r() < 0.65 ? 1 : 0.25); let spin = (5 + 12 * r()) * t;
  if (ground && y < size) { y = size * 0.6; spin = 1.3; }
  db.add(d[0] / l * v * s, y, d[2] / l * v * s, size, ax[0], ax[1], ax[2], spin, hot, a);
}

// ---------------- fx1 共用：地面焦痕（不規則燒黑的地面＋發光裂縫，裂縫由白紫閃電色冷卻成橘紅餘燼） ----------------
const SC_VS = `varying vec2 vP; void main(){ vP=position.xz; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
// 地面效果（2026-12-10 允許地面效果）：
//   焦土（不規則燒黑）＋樹枝狀電紋（Lichtenberg：粗主幹從中心往外一路分岔成細枝，沿電紋的土也燒黑）＋外緣一圈淺灰的灰燼斑；
//   電紋先是白紫的電光（uHot），接著變成橘色餘燼（uEmb），冷卻（uCool 0→1）時由外往內轉暗紅、熄掉，只剩燒黑的紋路。
//   手機（uQ＝0）：少一層最細的分枝、不做扭曲（同一個著色器，不多 program）
const SC_FS = `uniform float uA; uniform float uHot; uniform float uEmb; uniform float uCool; uniform float uSeed; uniform float uQ; varying vec2 vP; ${NOISE}
float rdg(vec3 p){ return 1.-abs(vn(p)*2.-1.); }
void main(){ float r=length(vP); if(r>1.) discard; vec2 dir=vP/max(r,1e-4);
 vec3 s=vec3(vP*2.6,uSeed); float n=vn(s)*.55+vn(s*2.3+4.)*.3+vn(s*5.1+9.)*.15;
 float edge=.44+.4*n; float burn=smoothstep(edge,edge*.5,r);
 float soot=burn*(.62+.38*vn(vec3(dir*4.,r*3.+uSeed+5.)));
 // 灰邊：焦痕外緣一圈淺灰的灰燼（斑駁、不是一圈均勻的光環）
 float ab=smoothstep(edge*.6,edge*.95,r)*smoothstep(edge*1.45,edge*1.02,r);
 float ash=ab*(.2+.8*smoothstep(.42,.68,vn(vec3(vP*17.,uSeed+21.))));
 // 樹枝狀電紋：極座標上「角度方向密、半徑方向疏」的稜線雜訊 → 沿半徑的細線；越往外層數越多（越細）→ 主幹往外分岔
 vec2 w=(vec2(vn(vec3(vP*3.2,uSeed+31.)),vn(vec3(vP*3.2,uSeed+37.)))-.5)*(.3+.45*uQ);
 if(uQ>.5) w+=(vec2(vn(vec3(vP*13.,uSeed+43.)),vn(vec3(vP*13.,uSeed+47.)))-.5)*.16;   // 細的扭曲 → 電紋一折一折的（不是平滑的髮絲）
 vec2 d2=normalize(dir+w);
 float L=.52+.46*vn(vec3(d2*2.5,uSeed+41.)); float reach=smoothstep(L,L-.18,r)*smoothstep(.015,.07,r);
 float tp=mix(10.,26.,clamp(r,0.,1.));
 float b0=pow(rdg(vec3(d2*2.4,r*1.5+uSeed*.7)),tp);
 float b1=pow(rdg(vec3(d2*5.2+7.,r*3.+uSeed*.7+3.)),tp*1.25)*smoothstep(.12,.32,r);
 float b2=uQ>.5?pow(rdg(vec3(d2*10.5+13.,r*4.2+uSeed*.7+6.)),tp*1.5)*smoothstep(.3,.55,r):0.;
 float br=max(b0,max(b1*.85,b2*.7))*reach;
 // 焦土裡細碎的龜裂（熱脹裂開的土）
 float cn=vn(vec3(vP*4.6,uSeed+13.))*.75+vn(vec3(vP*11.,uSeed+17.))*.25; float crk=pow(1.-abs(cn*2.-1.),16.)*burn;
 // 冷卻：外圈的細枝先熄、轉暗紅；中心最後冷
 float outer=smoothstep(.12,.85,r), heat=clamp(1.-uCool*(.45+.9*outer),0.,1.);
 vec3 embC=mix(vec3(.55,.07,.02),vec3(1.,.46,.13),heat);
 vec3 em=vec3(.84,.8,1.)*uHot*br*(2.1-.9*outer)+vec3(.62,.58,1.)*uHot*pow(br,.35)*reach*.18*(1.-outer)
   +embC*uEmb*heat*(br*1.6+crk*.9*(1.-outer*.5))
   +vec3(.75,.72,1.)*uHot*exp(-r*r*18.)*.6+embC*uEmb*heat*exp(-r*r*12.)*.3;
 float aS=max(soot*.88,br*.72);
 float aAsh=ash*.55*(1.-aS);
 vec3 c=vec3(.02,.017,.015)*aS+vec3(.31,.295,.28)*aAsh;
 gl_FragColor=vec4((c+em)*uA,(aS+aAsh)*uA); }`;
function scorchMat() { return new THREE.ShaderMaterial({ uniforms: { uA: { value: 0 }, uHot: { value: 0 }, uEmb: { value: 0 }, uCool: { value: 0 }, uSeed: { value: 0 }, uQ: { value: 1 } }, vertexShader: SC_VS, fragmentShader: SC_FS, ...PM, depthTest: true, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }); }
function scorch(seed, order = 0, mob = CUR_MOB) {
  const it = fxMesh('SC', geoC('scorch', () => new THREE.PlaneGeometry(2, 2).rotateX(-Math.PI / 2)), scorchMat, u => { u.uA.value = 0; u.uHot.value = 0; u.uEmb.value = 0; u.uCool.value = 0; u.uSeed.value = (seed % 97) * 1.37; u.uQ.value = mob ? 0 : 1; }, order);
  it.mesh.position.y = 0.012; it.mesh.visible = false; return it;
}
// R＝半徑（招式範圍）；cool＝冷卻程度 0..1；zk＝z 方向的比例（漩渦底下的焦痕是橢圓）
function setScorch(it, R, a, hot, emb, cool = 0, zk = 1) { const u = it.mat.uniforms; u.uA.value = a; u.uHot.value = hot; u.uEmb.value = emb; u.uCool.value = cool; it.mesh.visible = a > 0.003; it.mesh.scale.set(R, 1, R * zk); }
// 地面高度（本物件座標）：opts.floor（數字）或 opts.ground＝true（用 def）；都沒給＝不知道地面在哪 → null（不畫地面痕跡）
function floorOf(opts, def) { return typeof opts.floor === 'number' ? opts.floor : opts.ground === true ? def : null; }

// 由原點往外的放射閃電＋火花（爆炸、漩渦收尾、天雷落點共用）。upb＝往上偏多少（0＝四面八方）
const _bo = {}, _bs = [0, 0, 0], _be = [0, 0, 0], _bd = [0, 0, 0];
function burst(rib, seed, t, o) {
  const { n, len, w, dur, mob } = o; const e = clamp(t / dur, 0, 1); if (e >= 1) return;
  const k = Math.floor(t * 22), fall = Math.pow(1 - e, 1.3) * flicker(seed + 7, t);
  for (let i = 0; i < n; i++) {
    const rs = RNG(seed, i); const d = unitTo(rs, _bd); if (o.up) d[1] = Math.abs(d[1]) * 0.6 + 0.1; else if (o.upb) { d[1] += o.upb; const l = Math.hypot(d[0], d[1], d[2]); d[0] /= l; d[1] /= l; d[2] /= l; }
    const L = len * (0.55 + 0.6 * rs()) * (0.55 + 0.45 * sstep(0, 0.12, e) + 0.15 * e);
    const rc = RNG(seed, i, k >> 1), rf = RNG(seed, i, k, 9);
    strike(rib, rc, rf, V3(_bs, d[0] * 0.04, d[1] * 0.04, d[2] * 0.04), V3(_be, d[0] * L, d[1] * L, d[2] * L), SOpt(_bo, mob ? 4 : 5, 0.34, w, w * 0.18, 1.9 * fall, 0.2 * fall, mob ? 1 : 3, 1.05, 0.42, sstep(0, 0.09, e)), mob ? 1 : 2);
  }
  for (let i = 0; i < o.sparks; i++) {
    const rs = RNG(seed, 500 + i); const d = unitTo(rs, _bd); if (o.upb) d[1] = Math.abs(d[1]) * 0.8 + 0.1; const sp = (1.2 + 2.4 * rs()) * len, kk = 3;
    const tt = t * (0.8 + 0.4 * rs()); const s = (1 - Math.exp(-kk * tt)) / kk;
    const x = d[0] * sp * s, y = d[1] * sp * s - 0.9 * tt * tt, z = d[2] * sp * s; const ve = Math.exp(-kk * tt);
    const b = (1 - e) * (0.7 + 0.6 * rs()); if (b <= 0.02) continue;
    rib.spark(x, y, z, d[0] * ve, d[1] * ve - 1.6 * tt, d[2] * ve, 0.07 * len, 0.008 * len, b * 1.7);
  }
}
// 橘色火星（被雷燒熱的碎屑），用光點畫（小、硬、會掉）
function embers(gl, seed, t, n, spd, life, upb = 0.6) {
  for (let i = 0; i < n; i++) {
    const r = RNG(seed, 900 + i), d = unitTo(r, _bd); d[1] = Math.abs(d[1]) * upb + 0.2; const v = spd * (0.5 + 0.8 * r()), lf = life * (0.5 + 0.6 * r());
    if (t > lf) continue; const k = 1.6, s = (1 - Math.exp(-k * t)) / k, f = 1 - t / lf;
    gl.add(d[0] * v * s, d[1] * v * s - 1.6 * t * t, d[2] * v * s, 0.012 + 0.012 * r(), 1.0, 0.5, 0.16, 0.9 * f, 0.7 * f * (H(i, Math.floor(t * 30)) < 0.2 ? 0.3 : 1));
  }
}

const CORE_VS = `varying vec3 vP; varying vec3 vD;
void main(){ vP=position; vec4 mv=modelViewMatrix*vec4(position,1.); mat4 iv=inverse(modelViewMatrix);
 vD = projectionMatrix[2][3]==0. ? normalize((iv*vec4(0.,0.,-1.,0.)).xyz) : normalize(position-(iv*vec4(0.,0.,0.,1.)).xyz);
 gl_Position=projectionMatrix*mv; }`;
// 效能：跟電漿殼一樣，層數（uOct／uOctB）與扭曲（uWq）跟著品質走；全品質時算出來的跟原本完全一樣
const CORE_FS = `uniform float uT; uniform float uJ; uniform float uA; uniform float uOct; uniform float uOctB; uniform float uWq; varying vec3 vP; varying vec3 vD; ${NOISE}
vec2 bolts(vec3 q){ float w0=vn(q*1.6+uJ); vec2 w1=vec2(1.-w0,w0); if(uWq>0.) w1=mix(w1,vec2(vn(q*1.6+5.2-uJ),vn(q*1.6+9.1+uJ*.7)),uWq);
 vec3 w=q+.9*vec3(w0,w1); vec2 s=vec2(0.); float a=1.;
 for(int i=0;i<3;i++){ float fi=float(i); if(fi>=uOctB) break; float k=clamp(uOct-fi,0.,1.);
  if(k>0.){ float n=vn(w); float rd=1.-abs(n*2.-1.); vec2 v=vec2(pow(rd,24.),pow(rd,6.)); s+=a*(k<1.?mix(vec2(.0792,.2654),v,k):v); w=w*2.2+vec3(1.3,7.1,4.2); } else s+=a*vec2(.0792,.2654);
  a*=.6; } return s; }
mat3 ry(float a){float c=cos(a),s=sin(a);return mat3(c,0,s,0,1,0,-s,0,c);}
void main(){ vec3 d=normalize(vD); vec3 p0=normalize(vP); float tl=max(-2.*dot(p0,d),0.); vec3 pm=p0+d*tl*.5, p1=p0+d*tl;
 float dm=length(pm); mat3 M=ry(uT*.8); vec3 fl=vec3(0.,-uT*.5,0.);
 vec2 f0=bolts(M*p0*2.3+fl), f1=bolts(M*pm*2.3+fl+3.1), f2=bolts(M*p1*2.3+fl);
 float core=exp(-dm*dm*16.), thick=tl*.5;
 vec3 body=mix(${glsl3(EL1.EL[2].dk)},${glsl3(EL1.EL[2].sub)},thick);
 vec3 c=body+${glsl3(EL1.EL[2].main)}*(f0.y*.35+f1.y*.22+f2.y*.18)+vec3(.92,.9,1.)*(f0.x*1.3+f1.x*.8)+vec3(.6,.56,1.)*f2.x*.6
   +${glsl3(EL1.EL[2].hi)}*core*core*1.1+vec3(.78,.58,1.)*core*.5;
 float a=clamp(.55+.45*thick+core,0.,1.)*smoothstep(0.,.25,thick+.05)*uA;
 gl_FragColor=vec4(c*uA,a); }`;

// ================== 1. 元素物件：雷電漿球 ==================
// fx1：核心外面一圈圈不同方向的鋸齒電弧纏成一顆「閃電球」（概念圖第 1 格），再往外竄出細的分岔閃電；
//   拿掉紫色電離霧團、光暈縮小 → 俐落不糊。飛行時往 -dir 拖尾。
export function createOrb(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const rig = new THREE.Group(); obj.add(rig);
  const CR = 0.085;                                                     // 電漿核心半徑；電弧可竄到半徑約 0.5
  const back = glows(2, { order: 0 }); rig.add(back.mesh);
  const coreIt = fxMesh('CORE' + (mob ? 1 : 0), geoC('core' + (mob ? 1 : 0), () => new THREE.SphereGeometry(1, mob ? 24 : 32, mob ? 16 : 22)),
    () => new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uJ: { value: 0 }, uA: { value: 1 }, uOct: mob ? QU.o2 : QU.o3, uOctB: { value: mob ? 2 : 3 }, uWq: QU.w }, vertexShader: CORE_VS, fragmentShader: CORE_FS, ...PM, depthTest: false }),
    u => { u.uT.value = 0; u.uJ.value = 0; u.uA.value = 1; }, 2);
  const core = coreIt.mesh, coreMat = coreIt.mat; rig.add(core);
  const trail = ribbons(200, { order: 1, coreW: 0, haloA: 0.4, halo: 0x6f62ff, depthTest: false }); rig.add(trail.mesh);
  const rib = ribbons(mob ? 4200 : 11000, { order: 3, depthTest: false, coreW: 0.38 }); rig.add(rib.mesh);
  const fr = glows(40, { order: 4 }); rig.add(fr.mesh);
  const UP = new THREE.Vector3(0, 1, 0), so = {}, A = [0, 0, 0], B = [0, 0, 0], U = [0, 0, 0], W = [0, 0, 0], CB = [], Z3 = [0, 0, 0], E1 = [0, -1.2, 0];
  function update(t, dt, state = {}) {
    const fly = !!state.flying, heat = state.heat ?? 0.3;
    if (fly && state.dir) rig.quaternion.setFromUnitVectors(UP, localDir(obj, state.dir)); else rig.quaternion.identity();
    rib.begin(); trail.begin(); fr.begin(); back.begin();
    const kj = Math.floor(t * 25);                                     // 每 0.04 秒重新長一次
    const flick = flicker(3, t), jit = 1 + 0.07 * (H(2, kj) - 0.5) + 0.04 * Math.sin(t * 37);
    core.scale.setScalar(CR * jit); coreMat.uniforms.uT.value = t; coreMat.uniforms.uJ.value = kj * 0.37;
    const bri = (0.85 + 0.4 * heat) * flick;
    // 閃電纏成的球殼：一圈圈（部分或整圈）不同方向的鋸齒電弧，貼在核心外面
    const NC = mob ? 4 : 11;
    for (let i = 0; i < NC; i++) {
      const rc = RNG(i, kj, 5), rf = RNG(i, Math.floor(t * 50), 6); unitTo(rc, A);
      if (Math.abs(A[1]) < 0.9) V3(U, A[2], 0, -A[0]); else V3(U, 0, -A[2], A[1]); { const l = Math.hypot(U[0], U[1], U[2]) || 1; U[0] /= l; U[1] /= l; U[2] /= l; }
      V3(W, A[1] * U[2] - A[2] * U[1], A[2] * U[0] - A[0] * U[2], A[0] * U[1] - A[1] * U[0]);
      const R = CR * (1.6 + 0.9 * rc()) * (fly ? 1.1 : 1), a0 = rc() * 6.2832, span = 2.6 + 3.7 * rc(), seg = mob ? 6 : 9; CB.length = 0;
      for (let m = 0; m <= seg; m++) { const a = a0 + m / seg * span, c = Math.cos(a), s = Math.sin(a), rr = R * (1 + (rc() - 0.5) * 0.22); CB.push((U[0] * c + W[0] * s) * rr, (U[1] * c + W[1] * s) * rr, (U[2] * c + W[2] * s) * rr); }
      const P = polyJag(rc, rf, CB, mob ? 1 : 2, 0.36); const b = bri * (0.75 + 0.45 * rc()); rib.line(P, 0.016, 0.011, 2.0 * b, 1.5 * b, JN);
    }
    // 往外竄出的分岔閃電（細、亮白核心、末端分岔）
    const NA = Math.round((mob ? 4 : 11) * (0.8 + 0.4 * heat));
    for (let i = 0; i < NA; i++) {
      const rc = RNG(i, kj, 3), rf = RNG(i, kj, Math.floor(t * 50));
      const d = unitTo(rc, A); if (fly) { d[0] *= 0.8; d[1] = d[1] * 0.8 - 1.1; d[2] *= 0.8; const l = Math.hypot(d[0], d[1], d[2]); d[0] /= l; d[1] /= l; d[2] /= l; }
      const long = rc() < 0.45; const len = (long ? 0.5 + 0.35 * rc() : 0.22 + 0.2 * rc()) * (fly ? 1.5 : 1) * (0.9 + 0.3 * heat);
      const r = unitTo(rc, B); const ox = d[0] + r[0] * 0.8, oy = d[1] + r[1] * 0.8, oz = d[2] + r[2] * 0.8; const ol = Math.hypot(ox, oy, oz) || 1; const R0 = (CR * 0.9 + len) / ol;
      const b = bri * (0.7 + 0.3 * rc());
      strike(rib, rc, rf, V3(U, d[0] * CR * 1.3, d[1] * CR * 1.3, d[2] * CR * 1.3), V3(W, ox * R0, oy * R0, oz * R0), SOpt(so, mob ? 4 : 5, 0.44, 0.022, 0.004, 2.0 * b, 0.3 * b, mob ? 1 : 3, 1.3, 0.5), mob ? 1 : 2);
    }
    // 空氣中一閃即逝的小電火花
    const NS = mob ? 4 : 12;
    for (let j = 0; j < NS; j++) {
      const P = 0.45 + 0.5 * H(j, 40), ph0 = t / P + H(j, 41), k = Math.floor(ph0), ph = ph0 - k; if (ph > 0.16) continue;
      const rs = RNG(j, k, 42); const d = unitTo(rs, A); const rr = 0.3 + 0.35 * rs(); const f = Math.sin(ph / 0.16 * Math.PI);
      const x = d[0] * rr, y = d[1] * rr - (fly ? 0.2 : 0), z = d[2] * rr;
      fr.add(x, y, z, 0.016 + 0.01 * rs(), 0.7, 0.66, 1, 0.6 * f, 1.2 * f);
      rib.spark(x, y, z, d[0], d[1] + (fly ? -1 : 0), d[2], 0.035, 0.006, 1.4 * f);
    }
    // 偶爾一條小電弧打到旁邊空氣
    for (let j = 0; j < (mob ? 0 : 2); j++) {
      const P = 0.55 + 0.3 * j, ph0 = t / P + 0.3 * j, k = Math.floor(ph0), ph = ph0 - k; if (ph > 0.14) continue;
      const rc = RNG(60, j, k), rf = RNG(61, j, Math.floor(t * 50)); const d = unitTo(rc, A), rr = 0.36 + 0.2 * rc();
      const e = unitTo(rc, B), L = 0.12 + 0.1 * rc(), f = 1 - ph / 0.14;
      strike(rib, rc, rf, V3(U, d[0] * rr, d[1] * rr, d[2] * rr), V3(W, d[0] * rr + e[0] * L, d[1] * rr + e[1] * L, d[2] * rr + e[2] * L), SOpt(so, 4, 0.4, 0.014, 0.005, 1.5 * f, 0.6 * f, 1, 1.2, 0.5), 1);
    }
    // 飛行拖尾
    if (fly) {
      for (let j = 0; j < (mob ? 2 : 3); j++) {
        const rc = RNG(90, j, kj), rf = RNG(91, j, Math.floor(t * 50)); const L = 0.8 + 0.5 * rc();
        strike(rib, rc, rf, V3(U, 0, -CR * 0.5, 0), V3(W, (rc() - .5) * 0.35, -L, (rc() - .5) * 0.35), SOpt(so, mob ? 5 : 6, 0.26, 0.022, 0.003, 1.6, 0.05, mob ? 1 : 2, 0.8, 0.35), 1);
      }
      trail.line(jag(RNG(95, Math.floor(t * 10)), RNG(96, Math.floor(t * 20)), Z3, E1, 4, 0.08, 2), CR * 0.8, 0.02, 0.8, 0.0, JN);
    }
    // 核心白熱點＋小小一圈藍紫光（不再是一大團）
    fr.add(0, 0, 0, CR * 0.9 * jit, 0.6, 0.55, 1, 0.3 * flick, 0.9 * flick);
    back.add(0, 0, 0, CR * (2.4 + 0.4 * heat) * jit, VIO[0] * 0.45, VIO[1] * 0.45, VIO[2] * 0.45, 0.16, 0);
    rib.end(); trail.end(); fr.end(); back.end();
    return true;
  }
  return api(obj, update, [back, coreIt, trail, rib, fr]);
}

// ================== 2. 子彈：雷射線（分岔的閃電束） ==================
// fx1：白熱彈頭往後拉出一束分岔閃電（概念圖第 2 格的叉狀閃電），越往後張得越開；拿掉大紫光暈
export function createBolt(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const rig = new THREE.Group(); obj.add(rig);
  const halo = ribbons(120, { order: 1, coreW: 0, haloA: 0.4, halo: 0x6f62ff, depthTest: false }); rig.add(halo.mesh);
  const rib = ribbons(mob ? 1800 : 4600, { order: 3, depthTest: false, coreW: 0.38 }); rig.add(rib.mesh);
  const headIt = fxMesh('HOT', geoC('head', () => new THREE.SphereGeometry(0.05, 16, 10)), hotMat, u => { u.uA.value = 1; }, 4), head = headIt.mesh; head.scale.set(1.5, 0.75, 0.75); rig.add(head);
  const gl = glows(8, { order: 5 }); rig.add(gl.mesh);
  const X = new THREE.Vector3(1, 0, 0); const D0 = (opts.dir ?? new THREE.Vector3(1, 0, 0)).clone();
  const so = {}, A = [0, 0, 0], B = [0, 0, 0], Lc = 1.15, H0 = [0, 0, 0], HT = [-Lc * 0.95, 0, 0], M0 = [0.03, 0, 0], MT = [-Lc * 0.8, 0, 0];
  function update(t, dt, state = {}) {
    rig.quaternion.setFromUnitVectors(X, localDir(obj, state.dir ?? D0));
    rib.begin(); halo.begin(); gl.begin();
    const fl = flicker(11, t);
    halo.line(jag(RNG(1, Math.floor(t * 12)), RNG(2, Math.floor(t * 30)), H0, HT, 4, 0.05, 2), 0.055, 0.008, 0.6, 0.0, JN);
    // 主幹
    rib.line(jag(RNG(3, Math.floor(t * 16)), RNG(4, Math.floor(t * 40)), M0, MT, 5, 0.12, 2), 0.032, 0.006, 2.0 * fl, 0.1, JN);
    // 往後張開的叉狀分岔閃電
    const NF = mob ? 3 : 5;
    for (let j = 0; j < NF; j++) {
      const rc = RNG(10, j, Math.floor(t * 14 + j * 0.37)), rf = RNG(11, j, Math.floor(t * 40));
      const x0 = -Lc * (0.05 + 0.25 * rc()), L = Lc * (0.65 + 0.4 * rc()), an = (j + rc() * 0.7) / NF * 6.2832, sp = 0.18 + 0.3 * rc();
      strike(rib, rc, rf, V3(A, x0, 0, 0), V3(B, x0 - L, Math.cos(an) * sp, Math.sin(an) * sp), SOpt(so, mob ? 5 : 6, 0.24, 0.022, 0.004, 1.7 * fl, 0.12, mob ? 1 : 3, 0.85, 0.32), mob ? 1 : 2);
    }
    // 往外甩的電火花
    for (let j = 0; j < (mob ? 6 : 14); j++) {
      const P = 0.22 + 0.15 * H(j, 5), ph0 = t / P + H(j, 6), k = Math.floor(ph0), ph = ph0 - k, rs = RNG(j, k, 7);
      const x0 = -rs() * Lc * 0.7, d = unitTo(rs, A); d[0] = d[0] * 0.3 - 0.6; const sp = 0.4 + 0.5 * rs();
      rib.spark(x0 + d[0] * sp * ph, d[1] * sp * ph, d[2] * sp * ph, d[0], d[1], d[2], 0.04, 0.006, (1 - ph) * 1.4);
    }
    const pu = 1 + 0.08 * Math.sin(t * 40);
    gl.add(0, 0, 0, 0.26 * pu, VIO[0] * 0.7, VIO[1] * 0.7, VIO[2] * 0.7, 0.28, 0);
    gl.add(0.01, 0, 0, 0.13 * pu, 0.9, 0.88, 1, 0.65, 1.6 * fl);
    rib.end(); halo.end(); gl.end();
    return true;
  }
  return api(obj, update, [halo, rib, headIt, gl]);
}

// ================== 3. 命中爆炸（0.5 秒） ==================
// fx1：白閃＋往外（偏上）劈開的分岔閃電、飛濺的土石碎塊（邊緣燒紅）、橘色火星、一點黑煙（概念圖第 3 格）
export function createExplosion(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, DUR = opts.dur ?? 0.5, seed = opts.seed ?? 7;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  // 地面痕跡：只有主程式告訴我們地面在哪（opts.floor＝地面高度，本物件座標，例如 -0.3；或 opts.ground＝true＝爆炸就在地面上）而且雷劈得到地面時才畫
  const FL = floorOf(opts, 0), FH = FL === null ? 9 : Math.max(0, -FL), RG = FH < 1.05 ? Math.sqrt(Math.max(0, 1.3 * 1.3 - FH * FH)) : 0;
  const scIt = RG > 0.2 ? scorch(seed, 0, mob) : null; if (scIt) { scIt.mesh.position.y = FL + 0.012; obj.add(scIt.mesh); }
  const smoke = glows(mob ? 4 : 7, { order: 0, depthTest: true }); obj.add(smoke.mesh);
  const deb = debris(mob ? 10 : 24, { order: 2 }); obj.add(deb.mesh);
  const rib = ribbons(mob ? 5200 : 12000, { order: 3, depthTest: false, coreW: 0.38 }); obj.add(rib.mesh);
  const gl = glows(mob ? 14 : 34, { order: 4 }); obj.add(gl.mesh);
  const A = [0, 0, 0];
  function update(t) {
    const e = clamp(t / DUR, 0, 1); autoNear(obj, opts); rib.begin(); gl.begin(); smoke.begin(); deb.begin();
    if (scIt) setScorch(scIt, Math.min(1.1, RG) * (0.6 + 0.4 * sstep(0, 0.12, e)), 0.85 * sstep(0, 0.08, e) * (1 - sstep(0.75, 1, e)), 1.1 * Math.exp(-t * 9), 0.8 * sstep(0.04, 0.3, e), sstep(0.2, 1, e));
    burst(rib, seed, t, { n: mob ? 8 : 18, len: 1.2, w: 0.04, dur: DUR, mob, sparks: mob ? 12 : 46, upb: 0.4 });
    // 土石碎塊
    const ND = mob ? 10 : 24, fade = 1 - sstep(DUR * 0.7, DUR, t);
    for (let i = 0; i < ND; i++) rockArc(deb, RNG(seed, 700 + i), t, 3.0, 0.9, 7, Math.exp(-t * 7), fade, false, 1.7);
    // 火星
    embers(gl, seed, t, mob ? 10 : 30, 3.2, DUR * 1.1);
    // 黑煙（少量、慢慢往上擴散）
    for (let i = 0; i < (mob ? 4 : 7); i++) {
      const r = RNG(seed, 800 + i), d = unitTo(r, A); const rr = 0.12 + 0.3 * e * (0.6 + 0.6 * r());
      smoke.add(d[0] * rr, d[1] * rr * 0.6 + 0.3 * e, d[2] * rr, (0.16 + 0.22 * r()) * (0.5 + 0.7 * sstep(0, 0.6, e)), 0.05, 0.048, 0.055, 0.42 * sstep(0, 0.08, t) * (1 - e * e), 0);
    }
    const f = Math.exp(-t * 25);   // 白閃 ≤ 0.1 秒（小而亮，不是一大團）
    gl.add(0, 0, 0, 0.34 * (0.5 + 0.5 * f), 0.8, 0.78, 1, 0.6 * f + 0.05 * (1 - e), 1.6 * f);
    rib.end(); gl.end(); smoke.end(); deb.end();
    return t < DUR;
  }
  return api(obj, update, scIt ? [scIt, smoke, deb, rib, gl] : [smoke, deb, rib, gl]);
}

// ================== 4. 大範圍爆發（1 秒，地面電環） ==================
// 原點＝地面中心；鋸齒閃電環沿地面往外擴到半徑約 2.2（概念圖第 4 格），環上竄出短閃電；地面留下燒黑焦痕與發光裂縫
export function createNova(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, DUR = opts.dur ?? 1.0, seed = opts.seed ?? 21, RMAX = 2.2;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const scIt = scorch(seed, 0); obj.add(scIt.mesh);
  const gl0 = glows(2, { order: 0 }); obj.add(gl0.mesh);
  const mk = mob ? 1 : 0;
  const bandIt = plasma(geoC('band' + mk, () => new THREE.TorusGeometry(0.93, 0.09, mob ? 6 : 8, mob ? 40 : 64)), { mobile: mob, fs: 4.0, mode: 0, color: 0x6c62ff }, 1), band = bandIt.mesh; band.rotation.x = -Math.PI / 2; band.position.y = 0.05; obj.add(band);
  const wallIt = plasma(geoC('wall' + mk, () => new THREE.CylinderGeometry(1, 1, 1, mob ? 32 : 48, 1, true)), { mobile: mob, fs: 3.2, mode: 0, color: 0x6c62ff, yf: [-0.5, 1.0, -0.5, 0.06], flow: [0, -1, 0] }, 1), wall = wallIt.mesh; obj.add(wall);
  const rib = ribbons(mob ? 6500 : 15000, { order: 3, depthTest: false, coreW: 0.38 }); obj.add(rib.mesh);
  const gl = glows(4, { order: 4 }); obj.add(gl.mesh);
  const so = {}, A = [0, 0, 0], B = [0, 0, 0];
  function update(t) {
    const e = clamp(t / DUR, 0, 1); autoNear(obj, opts); rib.begin(); gl.begin(); gl0.begin();
    const R = 0.15 + (RMAX - 0.15) * (1 - Math.pow(1 - e, 2.4)), A0 = sstep(0, 0.05, e) * Math.pow(1 - e, 1.1), fl = flicker(seed, t), Ab = A0 * fl;
    setScorch(scIt, Math.min(R * 1.02, RMAX), 0.9 * sstep(0, 0.15, e) * (1 - sstep(0.75, 1, e)), 0.9 * A0, 0.8 * sstep(0.08, 0.35, e), sstep(0.3, 0.95, e));   // 最後 25% 淡出；電紋白紫→橘→暗紅
    const WH = 0.35 * (1 - 0.5 * e); wall.scale.set(R, WH, R); wall.position.y = WH / 2; wall.material.uniforms.uT.value = t * 3; setA(wallIt, 0.45 * A0);
    band.scale.set(R, R, 0.6 + 0.3 * R); band.material.uniforms.uT.value = t * 3; setA(bandIt, 0.55 * A0);
    const k = Math.floor(t * 20), kc = Math.floor(t * 10);
    // 波前：兩三圈不規則的鋸齒閃電環（主角）
    for (let j = 0; j < (mob ? 2 : 3); j++) rib.ring(RNG(seed, j, kc), RNG(seed, j, k, 1), 0, 0.04 + j * 0.04, 0, R * (1 - j * 0.035), mob ? 18 : 36, mob ? 1 : 2, 0.42, j ? 0.018 : 0.03, (j ? 1.4 : 2.1) * Ab, false, 0.1);
    // 環上往外、往上竄出的短分岔閃電
    const NB = mob ? 8 : 20;
    for (let i = 0; i < NB; i++) {
      const rc = RNG(seed, 100 + i, kc), rf = RNG(seed, 100 + i, k); const a = (i + rc() * 0.8) / NB * 6.2832, L = 0.25 + 0.4 * rc();
      const c = Math.cos(a), s = Math.sin(a), up = 0.05 + rc() * 0.5;
      strike(rib, rc, rf, V3(A, c * R, 0.06, s * R), V3(B, c * (R + L), up, s * (R + L)), SOpt(so, mob ? 4 : 5, 0.36, 0.02, 0.004, 1.6 * Ab, 0.25 * Ab, mob ? 1 : 2, 1.0, 0.45), 1);
    }
    for (let i = 0; i < (mob ? 6 : 12); i++) {
      const rc = RNG(seed, 200 + i, k >> 1), rf = RNG(seed, 200 + i, k); const a = rc() * 6.2832, h = (0.3 + 0.6 * rc()) * (1 - 0.45 * e);
      const c = Math.cos(a), s = Math.sin(a), lean = (rc() - 0.3) * 0.4;
      strike(rib, rc, rf, V3(A, c * R, 0.02, s * R), V3(B, c * (R + lean), h, s * (R + lean)), SOpt(so, mob ? 4 : 5, 0.32, 0.018, 0.004, 1.5 * Ab, 0.15 * Ab, 2, 1.0, 0.4), 1);
    }
    // 地面上從中心往環爬的細電流（貼地）
    const NC = mob ? 5 : 14;
    for (let i = 0; i < NC; i++) {
      const rc = RNG(seed, 300 + i, kc >> 1), rf = RNG(seed, 300 + i, k); const a = (i + rc()) / NC * 6.2832;
      strike(rib, rc, rf, V3(A, 0, 0.02, 0), V3(B, Math.cos(a) * R * 0.97, 0.02, Math.sin(a) * R * 0.97), SOpt(so, mob ? 4 : 5, 0.32, 0.008, 0.016, 0.35 * Ab, 1.0 * Ab, mob ? 1 : 2, 0.9, 0.3, 1, true), 1);
    }
    // 地面火花
    for (let i = 0; i < (mob ? 16 : 40); i++) {
      const rs = RNG(seed, 600 + i); const a = rs() * 6.2832, sp = RMAX * (0.8 + 0.6 * rs()), tt = t * (0.7 + 0.5 * rs());
      const r = sp * (1 - Math.exp(-2.6 * tt)) / 2.6 * 2.4, vy = 1.2 * rs(), y = Math.max(0, vy * tt - 2 * tt * tt);
      rib.spark(Math.cos(a) * r, y + 0.02, Math.sin(a) * r, Math.cos(a), vy - 4 * tt, Math.sin(a), 0.07, 0.009, (1 - e) * 1.5);
    }
    const f = Math.exp(-t * 7);
    gl0.add(0, 0.1, 0, 1.1 * (0.5 + 0.5 * e), VIO[0], VIO[1], VIO[2], 0.1 * A0, 0);
    gl.add(0, 0.12, 0, 0.45 * (0.4 + 0.6 * f), 0.8, 0.78, 1, 0.7 * f + 0.06 * A0, 1.5 * f);
    rib.end(); gl.end(); gl0.end();
    return t < DUR;
  }
  return api(obj, update, [scIt, gl0, bandIt, wallIt, rib, gl]);
}

// ================== 5. 雷柱（2 秒，高約 3） ==================
// 原點＝地面落點。fx1：天上劈下一道很多細分岔、會閃爍重劈的主閃電（概念圖第 5 格），細電弧平行往下，
//   落點小而刺眼的白光、燒黑焦痕、被炸起的土石與火星；拿掉大片紫色光柱
export function createPillar(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, DUR = opts.dur ?? 2.0, HT = opts.height ?? 3.0, seed = opts.seed ?? 33;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const scIt = scorch(seed, 0); obj.add(scIt.mesh);
  const gl0 = glows(2, { order: 0 }); obj.add(gl0.mesh);
  const mk = mob ? 1 : 0;
  const colIt = plasma(geoC('col' + mk + '|' + HT, () => new THREE.CylinderGeometry(0.24, 0.3, HT + 0.4, mob ? 18 : 28, 1, true)), { mobile: mob, mode: 1, fs: 3.4, color: 0x6c62ff, flow: [0, -2.5, 0], yf: [(HT + 0.4) / 2 - 0.9, 0.9, -(HT + 0.4) / 2, 0.15] }, 1), col = colIt.mesh;
  col.position.y = (HT + 0.4) / 2; col.scale.set(0.55, 1, 0.55); obj.add(col);
  const deb = debris(mob ? 8 : 18, { order: 2 }); obj.add(deb.mesh);
  const rib = ribbons(mob ? 7500 : 17000, { order: 3, depthTest: false, coreW: 0.4 }); obj.add(rib.mesh);
  const gl = glows(mob ? 12 : 26, { order: 4 }); obj.add(gl.mesh);
  const so = {}, A = [0, 0, 0], B = [0, 0, 0], CB = [];
  function update(t) {
    const A0 = sstep(0, 0.07, t) * (1 - sstep(DUR - 0.45, DUR, t)); const grow = clamp(t / 0.09, 0, 1);
    autoNear(obj, opts); rib.begin(); gl.begin(); gl0.begin(); deb.begin();
    const k = Math.floor(t * 30), kc = Math.floor(t * 9), top = HT + 0.3, fl = flicker(seed, t), Af = A0 * fl;
    col.material.uniforms.uT.value = t; setA(colIt, 0.16 * Af * grow);
    setScorch(scIt, 1.15 * (0.75 + 0.25 * sstep(0, 0.3, t)), 0.9 * sstep(0.03, 0.2, t) * (1 - sstep(DUR * 0.75, DUR, t)), 0.8 * Af, 0.75 * sstep(0.15, 0.6, t), sstep(DUR * 0.35, DUR * 0.95, t));   // 最後 25% 淡出
    // 主閃電（亮白、粗細有變化、很多細分岔；重劈時換形）
    const rc = RNG(seed, 1, kc), rf = RNG(seed, 2, k);
    const tx = (rc() - .5) * 0.3, tz = (rc() - .5) * 0.3;
    strike(rib, rc, rf, V3(A, tx, top, tz), V3(B, 0, 0, 0), SOpt(so, mob ? 6 : 7, 0.13, 0.06, 0.085, 2.2 * Af, 2.4 * Af, mob ? 3 : 6, 0.95, 0.22, grow, false, 3, 0.68), 2);
    // 周圍的細閃電（平行往下、各自閃一下）
    const NS = mob ? 4 : 10;
    for (let j = 0; j < NS; j++) {
      const P = 0.18 + 0.1 * H(j, 3), ph0 = t / P + H(j, 4), kk = Math.floor(ph0), ph = ph0 - kk; if (ph > 0.55) continue;
      const r2 = RNG(seed, 10 + j, kk), f2 = RNG(seed, 30 + j, k); const a = r2() * 6.28, rr = 0.2 + 0.45 * r2();
      const y0 = top * (0.55 + 0.45 * r2()), y1 = top * 0.2 * r2(), b = (1 - ph / 0.55) * A0;
      strike(rib, r2, f2, V3(A, Math.cos(a) * rr * 0.5, y0, Math.sin(a) * rr * 0.5), V3(B, Math.cos(a + 0.6) * rr * 1.3, y1, Math.sin(a + 0.6) * rr * 1.3), SOpt(so, mob ? 5 : 6, 0.22, 0.016, 0.005, 1.5 * b, 0.8 * b, 2, 1.0, 0.25, grow), 1);
    }
    // 纏繞主柱的螺旋電弧（少、細）
    for (let j = 0; j < (mob ? 1 : 2); j++) {
      const r2 = RNG(seed, 50 + j, Math.floor(t * 12)), f2 = RNG(seed, 60 + j, k); CB.length = 0;
      const y0 = (t * 1.2 + j / 2) % 1 * top * 0.7, len = top * (0.3 + 0.2 * H(j, 9));
      for (let m = 0; m <= 10; m++) { const s = m / 10, a = s * 7 + t * 7 + j * 2.1, rr = 0.16 + 0.06 * Math.sin(s * 9 + t * 4); CB.push(Math.cos(a) * rr, Math.min(top, y0 + s * len), Math.sin(a) * rr); }
      const PP = polyJag(r2, f2, CB, mob ? 1 : 2, 0.32); rib.line(PP, 0.012, 0.012, 1.1 * Af * grow, 1.1 * Af * grow, JN);
    }
    // 落點：貼地放射的電流
    for (let j = 0; j < (mob ? 5 : 9); j++) {
      const r2 = RNG(seed, 80 + j, kc), f2 = RNG(seed, 90 + j, k); const a = (j + r2()) / (mob ? 5 : 9) * 6.28, L = 0.45 + 0.5 * r2();
      strike(rib, r2, f2, V3(A, 0, 0.03, 0), V3(B, Math.cos(a) * L, 0.03, Math.sin(a) * L), SOpt(so, 4, 0.32, 0.018, 0.004, 1.4 * Af, 0.2 * Af, 2, 0.9, 0.35, 1, true), 1);
    }
    // 地面往上噴的電火花
    for (let j = 0; j < (mob ? 12 : 26); j++) {
      const P = 0.4 + 0.3 * H(j, 11), ph0 = t / P + H(j, 12), kk = Math.floor(ph0), ph = ph0 - kk, rs = RNG(j, kk, 13);
      const a = rs() * 6.28, hs = 0.8 + 1.4 * rs(), vy = 1.2 + 2 * rs(), tt = ph * P;
      const x = Math.cos(a) * hs * tt, z = Math.sin(a) * hs * tt, y = vy * tt - 4 * tt * tt; if (y < 0) continue;
      rib.spark(x, y, z, Math.cos(a) * hs, vy - 8 * tt, Math.sin(a) * hs, 0.03, 0.008, (1 - ph) * 1.5 * A0);
    }
    // 打下去時炸起的土石＋火星
    const ti = t - 0.06;
    if (ti > 0) { for (let i = 0; i < (mob ? 8 : 18); i++) rockArc(deb, RNG(seed, 700 + i), ti, 2.6, 1.3, 7, Math.exp(-ti * 3), 1 - sstep(DUR - 0.4, DUR, t), true, 1.5); embers(gl, seed, ti, mob ? 8 : 20, 2.6, 1.0, 1.0); }
    gl0.add(0, 0.05, 0, 0.5, VIO[0], VIO[1], VIO[2], 0.12 * Af, 0);
    const imp = Math.exp(-Math.max(0, t - 0.08) * 6);
    gl.add(0, 0.08, 0, 0.16 + 0.2 * imp, 0.85, 0.82, 1, (0.4 + 0.4 * imp) * Af, (0.7 + imp) * Af);
    rib.end(); gl.end(); gl0.end(); deb.end();
    return t < DUR;
  }
  return api(obj, update, [scIt, gl0, colIt, deb, rib, gl]);
}

// ================== 6. 雷之漩渦（2.8 秒） ==================
// 漩渦平面＝本地 XY（面向 +Z），中心往 -Z 凹成漏斗；遊戲可旋轉 obj 改方向
// fx1：更多更細的螺旋電絲、電絲間是暗煙（概念圖第 6 格），中心與最後爆開的白光縮小
export function createVortex(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, DUR = opts.dur ?? 2.8, RMAX = opts.radius ?? 1.4, seed = opts.seed ?? 51;
  const T1 = DUR - 0.42, T2 = DUR - 0.28, FD = 1.3;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  // 地面痕跡：漩渦盤是直立的（面向鏡頭），最下緣碰地；主程式要告訴我們地面在哪（opts.floor 或 opts.ground＝true＝盤的最下緣 y＝-radius）才畫
  //   （鏡頭／MR 畫面漩渦浮在手前方，沒有地面 → 不畫，否則會有一塊黑影浮在半空）。盤緣磨地 → 沿盤面（x）拉長的橢圓焦痕，塌縮爆開時電紋再亮一次
  const FL = floorOf(opts, -RMAX), scIt = FL !== null ? scorch(seed, 0, mob) : null; if (scIt) { scIt.mesh.position.y = FL + 0.012; obj.add(scIt.mesh); }
  const gl0 = glows(2, { order: 0 }); obj.add(gl0.mesh);
  const dg = geoC('vx' + (mob ? 1 : 0), () => { const dg = new THREE.RingGeometry(0.0, 1, mob ? 40 : 56, mob ? 7 : 10); const pa = dg.attributes.position;
    for (let i = 0; i < pa.count; i++) { const r = Math.hypot(pa.getX(i), pa.getY(i)); pa.setZ(i, -FD * Math.pow(1 - r, 2)); }
    dg.computeVertexNormals(); return dg; });
  const diskIt = fxMesh('VX' + (mob ? 1 : 0), dg, () => vortexMat(mob), u => { u.uT.value = 0; u.uA.value = 1; u.uRot.value = 0; }, 1), disk = diskIt.mesh; obj.add(disk);
  const disk2 = new THREE.Mesh(dg, disk.material); disk2.renderOrder = 1; obj.add(disk2);
  const rib = ribbons(mob ? 7000 : 17000, { order: 3, depthTest: false, coreW: 0.38 }); obj.add(rib.mesh);
  const gl = glows(mob ? 20 : 40, { order: 4 }); obj.add(gl.mesh);
  const so = {}, A = [0, 0, 0], Bq = [0, 0, 0], CB = [];
  function update(t) {
    autoNear(obj, opts); rib.begin(); gl.begin(); gl0.begin();
    const k = Math.floor(t * 30), kc = Math.floor(t * 10);
    const pre = clamp(t / T1, 0, 1), col = clamp((t - T1) / (T2 - T1), 0, 1), post = clamp((t - T2) / (DUR - T2), 0, 1);
    const R = t < T2 ? RMAX * (1 - 0.55 * pre * pre) * (1 - sstep(0, 1, col) * 0.97) : 0.0001;
    const rot = 1.5 * t + 1.3 * t * t, bright = (0.6 + 0.9 * pre) * (t < T2 ? 1 : 0), fadeIn = sstep(0, 0.25, t);
    if (scIt) { const tb = Math.max(0, t - T2), ig = tb > 0 ? Math.exp(-tb * 14) : 0;
      setScorch(scIt, RMAX * (0.55 + 0.25 * sstep(0.2, 1.6, t)), 0.8 * sstep(0.15, 0.9, t) * (1 - sstep(DUR * 0.75, DUR, t)), 0.35 * fadeIn * flicker(seed + 3, t) * (t < T2 ? 1 - pre * 0.5 : 0) + 1.2 * ig, 0.7 * sstep(0.3, 1.2, t), Math.min(1, sstep(0.8, DUR, t) * (1 - 0.6 * ig)), 0.55); }
    disk.scale.set(R, R, R); disk2.scale.set(R * 0.72, R * 0.72, -R * 0.55); disk2.rotation.z = 1.1; disk.material.uniforms.uRot.value = rot * 0.6; disk.material.uniforms.uT.value = t; setA(diskIt, (0.6 + 0.4 * pre) * fadeIn * (t < T2 ? 1 : 0)); disk2.visible = disk.visible;
    // 螺旋電弧：很多條細的，一圈圈往中心捲
    const ARMS = mob ? 5 : 12;
    for (let j = 0; j < ARMS; j++) {
      const rc = RNG(seed, j, kc), rf = RNG(seed, j, k, 2); CB.length = 0; const N = mob ? 16 : 22;
      const ofs = (rc() - 0.5) * 0.5, r0 = 0.5 + 0.5 * rc(), r1 = 0.05 + 0.12 * rc();
      for (let m = 0; m <= N; m++) {
        const s = m / N, r = lerp(r0, r1, s), a = j / ARMS * 6.2832 + ofs - rot + Math.log(r) * -2.2;
        CB.push(Math.cos(a) * r * R, Math.sin(a) * r * R, (j % 2 ? 0.42 : -1) * FD * Math.pow(1 - r, 2) * R + 0.02);
      }
      const b = bright * fadeIn * flicker(seed + j, t);
      { const PP = polyJag(rc, rf, CB, mob ? 1 : 2, 0.34); rib.line(PP, 0.026 * (0.6 + 0.4 * R / RMAX), 0.012, 0.8 * b, 1.9 * b, JN); }
      // 手臂外側甩出的小分岔
      if (j % 2 === 0 || !mob) { const i0 = Math.floor(CB.length / 3 * (0.2 + 0.3 * rc())) * 3; strike(rib, rc, rf, V3(A, CB[i0], CB[i0 + 1], CB[i0 + 2]), V3(Bq, CB[i0] * 1.3, CB[i0 + 1] * 1.3, CB[i0 + 2] + (rc() - .5) * 0.3), SOpt(so, 4, 0.34, 0.012, 0.003, 1.1 * b, 0.1, 1, 0.9, 0.4), 1); }
    }
    // 被吸進去的電火花（點點電光）
    if (t < T2) for (let j = 0; j < (mob ? 14 : 36); j++) {
      const P = 0.6 + 0.4 * H(j, 3), ph0 = t / P + H(j, 4), kk = Math.floor(ph0), ph = ph0 - kk, rs = RNG(j, kk, 5);
      const a0 = rs() * 6.28, r = R * (1.15 - ph) * (0.8 + 0.3 * rs()), a = a0 - rot - ph * 3; if (r <= 0.02) continue;
      const x = Math.cos(a) * r, y = Math.sin(a) * r, z = -FD * Math.pow(Math.max(0, 1 - r / Math.max(R, 1e-3)), 2) * R;
      rib.spark(x, y, z, -Math.sin(a) * 0.7 + Math.cos(a) * 0.4, Math.cos(a) * 0.7 + Math.sin(a) * 0.4, 0, 0.05, 0.007, ph * 1.5 * fadeIn);
    }
    // 中心：小而亮（不再是一大團光）
    const cg = t < T2 ? (0.2 + 0.5 * pre + 0.6 * col) : 0;
    gl0.add(0, 0, -FD * R * 0.8, RMAX * 1.1 * Math.max(R / RMAX, 0.3), VIO[0] * 0.6, VIO[1] * 0.6, VIO[2] * 0.6, 0.08 * fadeIn * (t < T2 ? 1 : 1 - post), 0);
    if (t < T2) gl.add(0, 0, -FD * R, 0.1 + 0.18 * cg, 0.85, 0.82, 1, 0.6 * cg, 1.3 * cg);
    // 爆開
    if (t >= T2) {
      const tb = t - T2; burst(rib, seed + 9, tb, { n: mob ? 12 : 22, len: 1.5, w: 0.04, dur: DUR - T2 + 0.02, mob, sparks: mob ? 20 : 44 });
      embers(gl, seed, tb, mob ? 8 : 24, 2.4, 0.5, 0.3);
      const f = Math.exp(-tb * 25); gl.add(0, 0, 0, 0.24 * (0.6 + 0.4 * f), 0.85, 0.82, 1, 0.7 * f + 0.05, 1.3 * f);
    }
    rib.end(); gl.end(); gl0.end();
    return t < DUR;
  }
  return api(obj, update, scIt ? [scIt, gl0, diskIt, rib, gl] : [gl0, diskIt, rib, gl]);
}

// ================== 7. 天雷：從斜上方直劈而下 ==================
// 原點＝落點（地面）。0~TL 先導閃電帶著分岔一段段往下探（尖端一點白熱電漿），TL 主回擊（最亮、會再劈兩下）並設定 landed／呼叫 opts.onLand，
// 之後通道殘光閃爍到 DUR 結束（回傳 false）。落點：焦痕、炸起的土石、火星、往上的分岔閃電。branchK：主幹很長時分岔照原本的絕對長度
export function createMeteor(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, seed = opts.seed ?? 71, TL = opts.land ?? 0.38, DUR = opts.dur ?? 0.75;
  const S = opts.from ? [opts.from.x, opts.from.y, opts.from.z] : [-1.6, 6.2, 0.8];
  const BK = opts.branchK ?? 1;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const scIt = scorch(seed, 0); obj.add(scIt.mesh);
  const gl0 = glows(3, { order: 0 }); obj.add(gl0.mesh);
  const trail = ribbons(400, { order: 1, coreW: 0, haloA: 0.45, halo: 0x6c5cff, depthTest: false }); obj.add(trail.mesh);
  const deb = debris(mob ? 8 : 20, { order: 2 }); obj.add(deb.mesh);
  const rib = ribbons(mob ? 8000 : 19000, { order: 3, depthTest: false, coreW: 0.4 }); obj.add(rib.mesh);
  const gl = glows(mob ? 14 : 30, { order: 4 }); obj.add(gl.mesh);
  const res = api(obj, update, [scIt, gl0, trail, deb, rib, gl]); res.landed = false;
  const so = {}, A = [0, 0, 0], B = [0, 0, 0], Z = [0, 0, 0];
  function update(t) {
    autoNear(obj, opts); rib.begin(); gl.begin(); gl0.begin(); trail.begin(); deb.begin();
    const step = Math.floor(t / 0.032) * 0.032, grow = clamp(step / TL, 0, 1) * 0.92 + (t >= TL ? 0.08 : 0);
    const landed = t >= TL; if (landed && !res.landed) { res.landed = true; opts.onLand?.(); }
    const tr = t - TL, k = Math.floor(t * 30);
    // 回擊：先最亮，0.09、0.17 秒再各劈一下（真實閃電的多次回擊），之後殘光閃爍
    const ret = landed ? 2.4 * Math.exp(-tr * 10) + 1.3 * Math.exp(-Math.abs(tr - 0.09) * 40) + 1.0 * Math.exp(-Math.abs(tr - 0.17) * 35) + 0.45 * (1 - sstep(0, DUR - TL, tr)) * flicker(seed, t) : 0;
    const A0 = landed ? 1 - sstep(DUR - TL - 0.15, DUR - TL, tr) : 1;
    const ldB = landed ? ret : 0.8 + 0.4 * H(1, k);
    const rcMain = RNG(seed, 1, 0), rf = RNG(seed, 2, k);
    const mainW = landed ? 0.065 * (0.6 + 0.4 * Math.min(1, ret)) : 0.03;
    const P = strike(rib, rcMain, rf, S, Z, SOpt(so, mob ? 6 : 8, 0.15 * Math.max(0.4, BK), mainW, mainW * 1.15, ldB * A0, ldB * A0 * 1.1, mob ? 2 : 10, 1.05, 0.34 * BK, grow, false, 3, 0.72), mob ? 1 : 2);
    // 通道外的藍紫電離尾（窄）
    const n = SN, cut = Math.max(2, Math.floor((n - 1) * grow) + 1);
    trail.line(P, 0.12 * (landed ? 1.2 : 0.8), 0.16, 0.45 * A0, (landed ? 0.9 : 0.7) * A0, cut);
    // 先導尖端：一小團白熱電漿
    if (!landed) { const i = cut - 1; gl.add(P[i * 3], P[i * 3 + 1], P[i * 3 + 2], 0.22, 0.82, 0.8, 1, 0.75, 1.6); }
    // 雲端的光（小）
    gl0.add(S[0], S[1], S[2], 1.2, VIO[0] * 0.7, VIO[1] * 0.7, VIO[2] * 0.7, 0.2 * A0, 0);
    if (landed) {
      const fs = Math.max(DUR * 0.75, TL + 0.4 * (DUR - TL));   // 最後 25% 淡出（落地後太短時至少留 40% 給焦痕）
      setScorch(scIt, 1.2 * (0.7 + 0.3 * sstep(0, 0.12, tr)), 0.9 * sstep(0, 0.06, tr) * (1 - sstep(fs, DUR, t)), Math.min(1.2, ret * 0.6), 0.8 * sstep(0.03, 0.2, tr), sstep(0.1, Math.max(0.15, DUR - TL), tr));
      burst(rib, seed + 3, tr, { n: mob ? 6 : 16, len: 1.0, w: 0.036, dur: DUR - TL, mob, sparks: mob ? 12 : 60, up: true });
      for (let j = 0; j < (mob ? 5 : 9); j++) {
        const r2 = RNG(seed, 80 + j, Math.floor(t * 12)), f2 = RNG(seed, 90 + j, k); const a = (j + r2()) / 9 * 6.28, L = 0.6 + 0.6 * r2();
        strike(rib, r2, f2, V3(A, 0, 0.03, 0), V3(B, Math.cos(a) * L, 0.03, Math.sin(a) * L), SOpt(so, 4, 0.32, 0.02, 0.004, 1.5 * A0, 0.2 * A0, 2, 0.9, 0.35, 1, true), 1);
      }
      for (let i = 0; i < (mob ? 8 : 20); i++) rockArc(deb, RNG(seed, 700 + i), tr, 3.0, 1.2, 7, Math.exp(-tr * 5), A0, true, 1.5);
      embers(gl, seed, tr, mob ? 10 : 26, 3.0, DUR - TL + 0.1, 1.0);
      const f = Math.exp(-tr * 20);   // 白閃 ≤ 0.1 秒
      gl0.add(0, 0.1, 0, 0.6 * (0.6 + 0.4 * f), VIO[0], VIO[1], VIO[2], 0.14 * A0, 0);
      gl.add(0, 0.12, 0, 0.3 * (0.5 + 0.5 * f), 0.85, 0.82, 1, 0.8 * f + 0.06 * A0, 2.0 * f);
    } else setScorch(scIt, 1, 0, 0, 0);
    rib.end(); gl.end(); gl0.end(); trail.end(); deb.end();
    return t < DUR;
  }
  return res;
}
