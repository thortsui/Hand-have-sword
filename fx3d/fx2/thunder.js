import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { PALS, glsl3 } from '../fxpalette.js'; const EL2 = PALS.fx2;   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js 的 PALS.fx2（快速版特效選這個風格時也讀同一張），數值跟原本寫死的一樣
// 雷系 3D 特效模組（fx2：暗黑符文版）。閃電是 3D 折線（中點位移＋分岔），以「沿路徑、寬度朝鏡頭」的管狀網格繪製；
// 黑曜刃片／灰燼是 instanced 硬邊多面體；符文是精準的 3D 幾何線。動畫一律由（時間＋種子）決定，不用 Math.random。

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
let SD = 0, SN = 0; const SO = [], SA = [], SE = [];
function strike(rib, rc, rf, a, b, o, depth) {
  if (rib.mob && !o._m) { o = { ...o, _m: 1, lv: Math.max(2, o.lv - 1), fi: Math.min(o.fi ?? 2, Math.max(1, o.lv - 2)), br: Math.max(0, (o.br ?? 0) - 1) }; depth = Math.min(depth, 1); }   // 手機：路徑點減半、分岔少一個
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

// ── 效能：品質係數。主程式每格把目前的品質寫在 globalThis.__fxq（1＝全品質，慢的時候往下降到約 0.4；沒設定＝1）──
//   fx2 沒有逐像素雜訊著色器：品質降低時少畫幾條雷絲、幾片灰燼（qn()），著色器不變（不會重編）。每個特效的 update 一開頭讀一次
const fxq = () => { const q = globalThis.__fxq; return typeof q === 'number' && q > 0 ? Math.min(1, q) : 1; };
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

// ================== fx2（暗黑符文版）雷系 ==================
// 風格（assets/concept/fx-v1/fx2-03-thunder.jpg）：細而亮的白紫雷絲、暗色硬邊的黑曜刃片、精準的符文幾何線條、灰燼；
//   發光克制（只有很小的核心光點），輪廓靠「亮細線＋暗硬塊」撐，白天街道也讀得出來。
// 組成：Ribbons（雷絲＋符文線，同一個 draw call）、Shards（instanced 黑曜刃片＋灰燼，同一個 draw call）、Glows（小核心光點）。
//   每個特效 3 個 draw call（碰到地面的招式再加 1 個地面烙印）；全模組 4 個著色器程式。
//   2026-12-10 允許地面效果：爆發、雷柱、雷隕石落地（以及主程式給了地面高度的爆炸、漩渦）在地上留下硬邊焦痕＋發光符文刻線＋硬邊裂紋（見 brand()）。

let CUR_MOB = false;   // 目前正在建立的特效是不是手機版（工廠一開頭設定；手機：管子 3 邊、數量減少）
const TN = 4;
const MINPX = { value: 1.5 };   // fx2：雷絲最細約 3 像素（classic 是 6 像素：fx2 要「細亮的雷絲」）
const RIB_VS = `attribute vec3 tang; attribute vec4 aw; uniform float uVH; uniform float uNear; uniform float uMinPx; varying vec3 vNv; varying vec3 vEv; varying float vB; varying float vK; varying float vNf;
void main(){ vec4 mv=modelViewMatrix*vec4(position,1.); vec3 tv=(modelViewMatrix*vec4(tang,0.)).xyz; float tl=length(tv); tv= tl>1e-7 ? tv/tl : vec3(0.,1.,0.);
 vec3 e=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):normalize(-mv.xyz); vec3 s1=cross(tv,e); float l=length(s1);
 s1 = l>1e-5 ? s1/l : normalize(cross(tv,vec3(.3,.8,.5))); vec3 s2=cross(s1,tv); float sc=length(modelViewMatrix[0].xyz);
 vec4 c0=projectionMatrix*mv; float px=2.*c0.w/(projectionMatrix[1][1]*uVH);
 float hw=aw.y*sc, hm=max(hw,px*uMinPx);
 vec3 n=cos(aw.x)*s1+sin(aw.x)*s2; mv.xyz+=n*hm; gl_Position=projectionMatrix*mv; vNv=n; vEv=e; vK=hw/hm; vB=aw.z*mix(.55,1.,vK);
 vNf=uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)):1.; }`;
// 橫切面：白熱細芯 → 窄的紫色邊 → 最外一圈深紫墨線（一般混色，亮背景也有輪廓）。光暈刻意很窄（不糊成一團）
const RIB_FS = `uniform vec3 uCore; uniform vec3 uHalo; uniform vec3 uInk; uniform float uInkA; uniform float uCoreW; uniform float uHaloA; varying vec3 vNv; varying vec3 vEv; varying float vB; varying float vK; varying float vNf;
void main(){ float ndv=abs(dot(normalize(vNv),normalize(vEv))); float d=sqrt(max(1.-ndv*ndv,0.));
 float cw=mix(.8,max(uCoreW,.45),smoothstep(.25,1.,vK)); float core=uCoreW>0.?smoothstep(cw,cw*.5,d):0.;
 float mid=smoothstep(.9,.35,d);
 float b=clamp(vB,0.,4.)*vNf; vec3 c=(uHalo*mid*.6+uCore*core*1.15)*b;
 float a=clamp((core+mid*uHaloA)*min(b,1.2),0.,1.);
 float ink=smoothstep(.55,.85,d)*uInkA*min(b,1.);
 gl_FragColor=vec4(c*(1.-ink)+uInk*ink,max(a,ink)); }`;
class Ribbons {
  constructor(maxV, o = {}) {
    this.mob = CUR_MOB; const tn = this.tn = CUR_MOB ? 3 : TN; this.maxV = maxV; const g = this.geo = new THREE.BufferGeometry();
    this.pos = new Float32Array(maxV * 3); this.tan = new Float32Array(maxV * 3); this.aw = new Float32Array(maxV * 4); this.idx = new Uint32Array(maxV * 6);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(D)); g.setAttribute('tang', new THREE.BufferAttribute(this.tan, 3).setUsage(D));
    g.setAttribute('aw', new THREE.BufferAttribute(this.aw, 4).setUsage(D)); g.setIndex(new THREE.BufferAttribute(this.idx, 1).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uCore: { value: new THREE.Color() }, uHalo: { value: new THREE.Color() }, uInk: { value: new THREE.Color() }, uInkA: { value: 0.5 }, uCoreW: { value: 0.4 }, uHaloA: { value: 0.3 }, uVH: VH, uMinPx: MINPX, uNear: { value: 0 } }, vertexShader: RIB_VS, fragmentShader: RIB_FS, ...PM, depthTest: o.depthTest ?? true, side: THREE.FrontSide });
    this.mat.userData._fs = this.mat.fragmentShader;
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.n = 0; this.ni = 0;
    this.lens = []; this.ln = 0; this.li = 0; this.d0 = -1;
  }
  init(o) {
    const u = this.mat.uniforms; u.uCore.value.set(o.core ?? 0xf6f2ff); u.uHalo.value.set(o.halo ?? 0x8f74ff); u.uInk.value.set(o.ink ?? 0x0d0720); u.uInkA.value = o.inkA ?? 0.5; u.uCoreW.value = o.coreW ?? 0.42; u.uHaloA.value = o.haloA ?? 0.3; u.uNear.value = 0;
    resetMat(this.mat); resetMesh(this.mesh, o.order ?? 3); this.mob = CUR_MOB; this.n = 0; this.ni = 0; this.geo.setDrawRange(0, 0); return this;
  }
  free() { this.mesh.removeFromParent(); if (matOk(this.mat) && poolPut(this.key, this, this.maxV > 20000 ? 3 : 6)) return; this.geo.dispose(); }
  begin() { this.n = 0; this.ni = 0; this.li = 0; this.d0 = -1; SD = 0; }
  line(P, w0, w1, b0, b1, np = P.length / 3) {
    const TN = this.tn; if (np < 2 || this.n + np * TN > this.maxV) return;
    const { pos, tan, aw, idx } = this; let v = this.n;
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
    if (this.d0 >= 0 && this.ni > this.d0) upd(g.index, this.d0, this.ni, true);
  }
}
const _sp6 = new Float64Array(6), _rb = [];
function ribbons(maxV, o = {}) {
  const tn = CUR_MOB ? 3 : TN; maxV = Math.min(65000, Math.ceil(maxV * tn / 2));
  const key = 'R2' + tn + '|' + maxV + '|' + ((o.depthTest ?? true) ? 1 : 0);
  const r = poolGet(key) || new Ribbons(maxV, o); r.key = key; return r.init(o);
}
// 近鏡頭淡出：模組自己用「物件世界縮放」換算，離鏡頭 < 0.6 個區域單位的部分淡掉；有 opts.nearFade 取較大值
const NEAR_K = 0.6, _ws = new THREE.Vector3();
function autoNear(obj, opts) {
  obj.updateWorldMatrix(true, false); obj.getWorldScale(_ws);
  const n = Math.max(opts.nearFade || 0, NEAR_K * _ws.x); if (obj.userData._near === n) return; obj.userData._near = n;
  obj.traverse(o => { const m = o.material; if (m && m.uniforms && m.uniforms.uNear) m.uniforms.uNear.value = n; });
}

// 小核心光點：instanced 小球（fx2 只用很小、很克制的光點，不做大光暈）
const GL_VS = `attribute vec3 iPos; attribute vec4 iCol; attribute vec2 iSK; uniform float uNear; varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ vec4 mv=modelViewMatrix*vec4(iPos,1.); float sc=length(modelViewMatrix[0].xyz); float nf=uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)-iSK.x*sc*.5):1.; mv.xy+=position.xy*iSK.x*sc;
 vec4 m3=mv; m3.z+=position.z*iSK.x*sc; gl_Position=projectionMatrix*m3; vUv=position.xy; vC=iCol*vec4(1.,1.,1.,nf); vK=iSK.y*nf; }`;
const GL_FS = `varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ float r2=dot(vUv,vUv); if(r2>1.) discard; float g=(exp(-r2*4.5)-.011)/.989; g=g*g;
 float k=exp(-r2*30.)*vK; vec3 c=vC.rgb*g*min(1.,vC.a*1.6)+vec3(1.,.98,1.)*k; float a=clamp(g*vC.a+k*.9,0.,1.); gl_FragColor=vec4(c,a); }`;
class Glows {
  constructor(max, o = {}) {
    const g = this.geo = new THREE.InstancedBufferGeometry(); const q = geoC('glow' + (CUR_MOB ? 0 : 1), () => new THREE.IcosahedronGeometry(1, CUR_MOB ? 0 : 1));
    g.index = q.index ? q.index.clone() : null; g.setAttribute('position', q.attributes.position.clone());
    this.p = new Float32Array(max * 3); this.c = new Float32Array(max * 4); this.s = new Float32Array(max * 2); this.max = max;
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iCol', new THREE.InstancedBufferAttribute(this.c, 4).setUsage(D)); g.setAttribute('iSK', new THREE.InstancedBufferAttribute(this.s, 2).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uNear: { value: 0 } }, vertexShader: GL_VS, fragmentShader: GL_FS, ...PM, depthTest: o.depthTest ?? false });
    this.mat.userData._fs = this.mat.fragmentShader;
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.n = 0;
  }
  init(o) { this.mat.uniforms.uNear.value = 0; resetMat(this.mat); resetMesh(this.mesh, o.order ?? 4); this.n = 0; this.geo.instanceCount = 0; return this; }
  free() { this.mesh.removeFromParent(); if (matOk(this.mat) && poolPut(this.key, this, 8)) return; this.geo.dispose(); }
  begin() { this.n = 0; }
  add(x, y, z, size, r, g, b, a, core = 0) {
    if (this.n >= this.max || size <= 0) return; const i = this.n++, p = this.p, c = this.c, s = this.s;
    p[i * 3] = x; p[i * 3 + 1] = y; p[i * 3 + 2] = z; c[i * 4] = r; c[i * 4 + 1] = g; c[i * 4 + 2] = b; c[i * 4 + 3] = a; s[i * 2] = size; s[i * 2 + 1] = core;
  }
  end() { this.geo.instanceCount = this.n; if (this.n > 0) for (const k of ['iPos', 'iCol', 'iSK']) this.geo.attributes[k].needsUpdate = true; }
}
function glows(max, o = {}) { const key = 'G2' + (CUR_MOB ? 1 : 0) + '|' + max + '|' + ((o.depthTest ?? false) ? 1 : 0); const g = poolGet(key) || new Glows(max, o); g.key = key; return g.init(o); }

// ---------------- fx2 共用：黑曜刃片／灰燼（instanced 硬邊多面體，一般混色、會擋住後面） ----------------
// 刃片沿本地 +Y：底尖 y=-0.4、頂尖 y=1，菱形截面（寬 0.24、厚 0.09），平面著色＝硬邊切面。
// 每個實例：位置、四元數、(大小, 長度倍率, 熱度, 不透明度)。熱度＝邊緣的紫色電光＋中脊的白紫裂紋（剛被雷打到）→ 冷卻成純黑
function shardGeo() {
  const T = [0.03, 1.0, 0.0], B = [0, -0.4, 0], R = [[0.34, 0.12, 0], [0, 0.04, 0.13], [-0.28, 0.2, 0], [0, 0.14, -0.11]];
  const pos = [], ctr = [0, 0.2, 0];
  const tri = (a, b, c) => {
    const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2], vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
    const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
    const mx = (a[0] + b[0] + c[0]) / 3 - ctr[0], my = (a[1] + b[1] + c[1]) / 3 - ctr[1], mz = (a[2] + b[2] + c[2]) / 3 - ctr[2];
    if (nx * mx + ny * my + nz * mz < 0) pos.push(...a, ...c, ...b); else pos.push(...a, ...b, ...c);
  };
  for (let i = 0; i < 4; i++) { const p = R[i], q = R[(i + 1) % 4]; tri(T, p, q); tri(B, q, p); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.computeVertexNormals();
  const bc = []; for (let i = 0; i < pos.length / 9; i++) bc.push(1, 0, 0, 0, 1, 0, 0, 0, 1); g.setAttribute('bary', new THREE.Float32BufferAttribute(bc, 3)); return g;   // 重心座標：畫刃緣的細亮線
}
const SH_VS = `attribute vec3 iPos; attribute vec4 iQ; attribute vec4 iS; attribute vec3 bary; uniform float uNear; varying vec3 vN; varying vec3 vL; varying vec3 vV; varying vec3 vBc; varying float vH; varying float vA;
vec3 qr(vec4 q, vec3 v){ return v+2.*cross(q.xyz,cross(q.xyz,v)+q.w*v); }
void main(){ vL=position; vBc=bary; vec3 lp=qr(iQ,position*vec3(1.,iS.y,1.))*iS.x; vec4 mv=modelViewMatrix*vec4(iPos+lp,1.); gl_Position=projectionMatrix*mv;
 vN=normalize(normalMatrix*qr(iQ,normalize(normal*vec3(iS.y,1.,iS.y)))); vV=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):normalize(-mv.xyz); vH=iS.z;
 vA=iS.w*(uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)):1.); }`;
const SH_FS = `varying vec3 vN; varying vec3 vL; varying vec3 vV; varying vec3 vBc; varying float vH; varying float vA;
void main(){ vec3 N=normalize(vN), V=normalize(vV); float nv=dot(N,V); if(nv<0.){ N=-N; nv=-nv; }
 vec3 L=normalize(vec3(-.4,.75,.5)); float df=max(dot(N,L),0.); float sp=pow(max(dot(N,normalize(L+V)),0.),40.);
 float fr=pow(1.-nv,2.5); float be=min(min(vBc.x,vBc.y),vBc.z); float edge=1.-smoothstep(0.,fwidth(be)*1.6,be);
 float vein=smoothstep(.06,.0,abs(vL.x*2.6+.05*sin(vL.y*13.)))*smoothstep(1.,.35,vL.y)*smoothstep(-.4,-.05,vL.y);
 vec3 c=${glsl3(EL2.EL[2].dk)}+vec3(.085,.08,.11)*df+vec3(.8,.78,1.)*sp*.6+${glsl3(EL2.EL[2].sub)}*fr*(.3+1.5*vH)+vec3(.95,.9,1.)*vein*vH*vH*1.3+vec3(.78,.7,1.)*edge*(.35+.65*fr)*(.25+1.1*vH);
 gl_FragColor=vec4(c*vA,vA); }`;
class Shards {
  constructor(max) {
    const g = this.geo = new THREE.InstancedBufferGeometry(); const q = geoC('shard', shardGeo);
    g.setAttribute('position', q.attributes.position.clone()); g.setAttribute('normal', q.attributes.normal.clone()); g.setAttribute('bary', q.attributes.bary.clone());
    this.p = new Float32Array(max * 3); this.q = new Float32Array(max * 4); this.s = new Float32Array(max * 4); this.max = max;
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iQ', new THREE.InstancedBufferAttribute(this.q, 4).setUsage(D)); g.setAttribute('iS', new THREE.InstancedBufferAttribute(this.s, 4).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uNear: { value: 0 } }, vertexShader: SH_VS, fragmentShader: SH_FS, ...PM, depthWrite: true, depthTest: true, side: THREE.DoubleSide }); this.mat.userData._fs = this.mat.fragmentShader;
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.n = 0;
  }
  init(o) { this.mat.uniforms.uNear.value = 0; resetMat(this.mat); resetMesh(this.mesh, o.order ?? 2); this.n = 0; this.geo.instanceCount = 0; return this; }
  free() { this.mesh.removeFromParent(); if (matOk(this.mat) && poolPut(this.key, this, 8)) return; this.geo.dispose(); }
  begin() { this.n = 0; }
  // (dx,dy,dz)＝刃尖朝向（不必是單位向量）；roll＝繞刃軸的轉角
  add(x, y, z, dx, dy, dz, roll, size, elong, hot, a) {
    if (this.n >= this.max || size <= 0.0005 || a <= 0.01) return; const i = this.n++;
    const l = Math.hypot(dx, dy, dz) || 1; dx /= l; dy /= l; dz /= l;
    let qx = dz, qy = 0, qz = -dx, qw = 1 + dy; if (qw < 1e-4) { qx = 1; qy = 0; qz = 0; qw = 0; } else { const m = Math.hypot(qx, qz, qw); qx /= m; qz /= m; qw /= m; }
    const s = Math.sin(roll * 0.5), c = Math.cos(roll * 0.5);
    this.p[i * 3] = x; this.p[i * 3 + 1] = y; this.p[i * 3 + 2] = z;
    this.q[i * 4] = qx * c - qz * s; this.q[i * 4 + 1] = qw * s + qy * c; this.q[i * 4 + 2] = qx * s + qz * c; this.q[i * 4 + 3] = qw * c - qy * s;
    this.s[i * 4] = size; this.s[i * 4 + 1] = elong; this.s[i * 4 + 2] = hot; this.s[i * 4 + 3] = Math.min(1, a);
  }
  // 指定刃尖方向 Y 與刃面朝向 Z（刃的寬面對著 Z；漩渦裡的刃片寬面朝鏡頭）
  addB(x, y, z, yx, yy, yz, zx, zy, zz, size, elong, hot, a) {
    if (this.n >= this.max || size <= 0.0005 || a <= 0.01) return;
    let l = Math.hypot(yx, yy, yz) || 1; yx /= l; yy /= l; yz /= l; const d = zx * yx + zy * yy + zz * yz; zx -= d * yx; zy -= d * yy; zz -= d * yz;
    l = Math.hypot(zx, zy, zz); if (l < 1e-4) return this.add(x, y, z, yx, yy, yz, 0, size, elong, hot, a); zx /= l; zy /= l; zz /= l;
    const xx = yy * zz - yz * zy, xy = yz * zx - yx * zz, xz = yx * zy - yy * zx;   // X＝Y×Z
    const m00 = xx, m01 = yx, m02 = zx, m10 = xy, m11 = yy, m12 = zy, m20 = xz, m21 = yz, m22 = zz, tr = m00 + m11 + m22; let qx, qy, qz, qw;
    if (tr > 0) { const s = 0.5 / Math.sqrt(tr + 1); qw = 0.25 / s; qx = (m21 - m12) * s; qy = (m02 - m20) * s; qz = (m10 - m01) * s; }
    else if (m00 > m11 && m00 > m22) { const s = 2 * Math.sqrt(1 + m00 - m11 - m22); qw = (m21 - m12) / s; qx = 0.25 * s; qy = (m01 + m10) / s; qz = (m02 + m20) / s; }
    else if (m11 > m22) { const s = 2 * Math.sqrt(1 + m11 - m00 - m22); qw = (m02 - m20) / s; qx = (m01 + m10) / s; qy = 0.25 * s; qz = (m12 + m21) / s; }
    else { const s = 2 * Math.sqrt(1 + m22 - m00 - m11); qw = (m10 - m01) / s; qx = (m02 + m20) / s; qy = (m12 + m21) / s; qz = 0.25 * s; }
    const i = this.n++; this.p[i * 3] = x; this.p[i * 3 + 1] = y; this.p[i * 3 + 2] = z; this.q[i * 4] = qx; this.q[i * 4 + 1] = qy; this.q[i * 4 + 2] = qz; this.q[i * 4 + 3] = qw;
    this.s[i * 4] = size; this.s[i * 4 + 1] = elong; this.s[i * 4 + 2] = hot; this.s[i * 4 + 3] = Math.min(1, a);
  }
  end() { this.geo.instanceCount = this.n; if (this.n > 0) for (const k of ['iPos', 'iQ', 'iS']) this.geo.attributes[k].needsUpdate = true; }
}
function shards(max, o = {}) { const key = 'S2|' + max; const d = poolGet(key) || new Shards(max); d.key = key; return d.init(o); }

// ---------------- fx2 共用：地面烙印（2026-12-10 允許地面效果） ----------------
// 貼地的平面（離地 0.012、polygonOffset），一個著色器給所有雷系招式共用：
//   硬邊焦痕（不規則多邊形，邊是直的）＋外圈硬邊灰燼斑；7 條放射的鋸齒硬裂紋（直線段折角＋一條分岔），裂紋本身是深色的溝、溝底透出電光；
//   焦痕裡細碎的多邊形龜裂（Voronoi 邊）；一圈刻進地面的符文（兩道圓＋一圈小符號，跟浮空的符文環同一套符號）。
//   電光：白紫（uHot，剛劈下）→ 紫色餘燼（uEmb）→ 熄掉只剩黑色刻痕；符文（uRune）冷得比裂紋慢。uRev＝由中心往外顯現到哪（爆發的波前）。
//   uShape＝(焦痕半徑, 裂紋長度, 符文內圈半徑, 符文帶寬)（都是 0..1 的比例，0＝不畫符文）；手機 uQ＝0：不做 Voronoi 龜裂
const GD_VS = `varying vec2 vP; void main(){ vP=position.xz; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
const GD_FS = `uniform float uA; uniform float uHot; uniform float uEmb; uniform float uRune; uniform float uRev; uniform float uSeed; uniform float uQ; uniform vec4 uShape; varying vec2 vP;
float hs(float n){ return fract(sin(n*12.9898+uSeed*7.31)*43758.5453); }
vec2 hv(vec2 p){ return fract(sin(vec2(dot(p,vec2(127.1,311.7)),dot(p,vec2(269.5,183.3)))+uSeed*3.7)*43758.5453); }
float vn2(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f); return mix(mix(hv(i).x,hv(i+vec2(1.,0.)).x,f.x),mix(hv(i+vec2(0.,1.)).x,hv(i+vec2(1.,1.)).x,f.x),f.y); }
float sgd(vec2 p, vec2 a, vec2 b){ vec2 pa=p-a, ba=b-a; float h=clamp(dot(pa,ba)/dot(ba,ba),0.,1.); return length(pa-ba*h); }
float ln(float d, float w, float aa){ return 1.-smoothstep(w,w+aa,d); }
float vor(vec2 x){ vec2 n=floor(x), f=fract(x), mg=vec2(0.), mr=vec2(0.); float md=8.;
 for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++){ vec2 g=vec2(float(i),float(j)), r=g+hv(n+g)-f; float d=dot(r,r); if(d<md){ md=d; mr=r; mg=g; } }
 md=8.; for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++){ vec2 g=mg+vec2(float(i),float(j)), r=g+hv(n+g)-f, dd=r-mr; if(dot(dd,dd)>1e-5) md=min(md,dot(.5*(mr+r),normalize(dd))); }
 return md; }
void main(){ float r=length(vP); if(r>1.||r>uRev+.01) discard; const float TAU=6.2831853;
 float an=atan(vP.y,vP.x), aa=fwidth(r)*1.2+1e-4, rev=1.-smoothstep(uRev-.025,uRev,r);
 // 1. 硬邊焦痕：11 邊的不規則多邊形
 float K=11., fa=an/TAU*K+K, i0=floor(fa), fr=fract(fa);
 float re=uShape.x*mix(.75+.45*hs(mod(i0,K)),.75+.45*hs(mod(i0+1.,K)),fr);
 float soot=1.-smoothstep(re-aa,re+aa,r), deep=smoothstep(re,0.,r);
 // 2. 外圈硬邊灰燼斑
 float ab=smoothstep(re-aa,re+aa,r)*(1.-smoothstep(re*1.08,re*1.3,r));
 float ash=(step(.64,vn2(vP*34.))*.7+.1)*ab;
 // 3. 放射的鋸齒硬裂紋（每個扇區一條：直線段折角，再分出一條岔）
 float K2=7., fs=an/TAU*K2+K2, s=floor(fs), sid=mod(s,K2);
 float ac=(s+.5+.55*(hs(sid+11.)-.5))/K2*TAU, len=uShape.y*(.62+.38*hs(sid+23.)), ph=hs(sid+31.), zf=3.+2.5*hs(sid+37.);
 vec2 rd=vec2(cos(ac),sin(ac)), td=vec2(-rd.y,rd.x); float al=dot(vP,rd);
 float zz=((abs(fract(al*zf+ph)*2.-1.)-.5)*.2+(abs(fract(al*zf*2.7+ph*3.1)*2.-1.)-.5)*.07)/zf*min(1.,al*6.);   // 兩層折線：大折角＋小鋸齒（不規則，不是一格一格的階梯）
 float dc=abs(dot(vP,td)-zz)+(al<.02||al>len?9.:0.);
 float wc=.0075*(1.-.7*clamp(al/len,0.,1.))+.002;
 float tb=len*(.32+.3*hs(sid+41.)), sg=hs(sid+53.)>.5?1.:-1.;
 vec2 pb=rd*tb+td*((abs(fract(tb*zf+ph)*2.-1.)-.5)*.2+(abs(fract(tb*zf*2.7+ph*3.1)*2.-1.)-.5)*.07)/zf;
 float fg=ac+sg*(.38+.25*hs(sid+61.)); vec2 fd=vec2(cos(fg),sin(fg)), pe=pb+fd*len*(.28+.2*hs(sid+67.)), pm=mix(pb,pe,.5)+vec2(-fd.y,fd.x)*.025*sg;
 float df=min(sgd(vP,pb,pm),sgd(vP,pm,pe));
 float crk=max(ln(dc,wc,aa),ln(df,wc*.7,aa)), grv=max(ln(dc,wc*2.3,aa),ln(df,wc*1.7,aa));
 // 4. 焦痕裡細碎的多邊形龜裂
 float shat=0.; if(uQ>.5){ float e=vor(vP*9.+uSeed); shat=ln(e,.03,fwidth(e)*1.2)*soot*(.35+.65*deep); }
 // 5. 刻進地面的符文圈
 float rn=0.;
 if(uShape.z>0.){ float R1=uShape.z, R2=uShape.z+uShape.w, rm=(R1+R2)*.5, hw=uShape.w*.5, lw=max(.003,aa*.5);
  rn=max(ln(abs(r-R1),lw,aa),ln(abs(r-R2),lw*.8,aa));
  float N=max(8.,floor(rm*30.)), ga=an/TAU*N+N, gi=floor(ga), gf=fract(ga)-.5; vec2 q=vec2(gf*TAU/N*rm,r-rm);
  float ty=floor(hs(mod(gi,N)+71.)*4.), sw=hw*.7, hh=hw*.68, dg;
  if(ty<1.) dg=sgd(q,vec2(0.,-hh),vec2(0.,hh));
  else if(ty<2.) dg=min(sgd(q,vec2(-sw,-hh),vec2(0.,hh)),sgd(q,vec2(0.,hh),vec2(sw,-hh)));
  else if(ty<3.) dg=min(min(sgd(q,vec2(0.,-hh),vec2(sw,0.)),sgd(q,vec2(sw,0.),vec2(0.,hh))),min(sgd(q,vec2(0.,hh),vec2(-sw,0.)),sgd(q,vec2(-sw,0.),vec2(0.,-hh))));
  else dg=min(sgd(q,vec2(0.,-hh),vec2(0.,hh)),sgd(q,vec2(-sw,0.),vec2(sw,0.)));
  rn=max(rn,ln(dg,lw*.8,aa)); }
 // 合成：深色的地（焦痕、溝、刻痕）一般混色；電光另外加
 vec3 HOT=${glsl3(EL2.EL[2].hi)}, EMB=${glsl3(EL2.EL[2].main)};
 float hr=1.-.55*smoothstep(0.,.9,r);
 vec3 em=(HOT*uHot*1.8+EMB*uEmb*1.3)*crk*hr+(HOT*uHot*.7+EMB*uEmb*.45)*shat+mix(EMB*.85,HOT*1.2,clamp(uHot,0.,1.))*rn*uRune+HOT*uHot*exp(-r*r*60.)*.5;
 float aD=max(soot*(.8+.15*deep),max(grv*.92,max(shat*.85,rn*.8)));
 float aAsh=ash*(1.-aD);
 vec3 c=vec3(.017,.014,.022)*aD+vec3(.3,.29,.31)*aAsh;
 gl_FragColor=vec4((c+em)*rev*uA,(aD+aAsh)*rev*uA); }`;
function brandMat() { return new THREE.ShaderMaterial({ uniforms: { uA: { value: 0 }, uHot: { value: 0 }, uEmb: { value: 0 }, uRune: { value: 0 }, uRev: { value: 1 }, uSeed: { value: 0 }, uQ: { value: 1 }, uShape: { value: new THREE.Vector4() } }, vertexShader: GD_VS, fragmentShader: GD_FS, ...PM, depthTest: true, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }); }
// 地面烙印的網格（材質從池子拿、平面幾何共用）。R＝半徑（招式範圍）；y＝地面高度（本物件座標）；shape＝[焦痕, 裂紋長, 符文內圈, 符文帶寬]
function brand(seed, R, y, shape, zk = 1) {
  const it = fxMesh('GD', geoC('brand', () => new THREE.PlaneGeometry(2, 2).rotateX(-Math.PI / 2)), brandMat, u => { u.uA.value = 0; u.uHot.value = 0; u.uEmb.value = 0; u.uRune.value = 0; u.uRev.value = 1; u.uSeed.value = (seed % 97) * 1.37; u.uQ.value = CUR_MOB ? 0 : 1; u.uShape.value.set(shape[0], shape[1], shape[2], shape[3]); }, 0);
  it.mesh.position.y = y + 0.012; it.mesh.scale.set(R, 1, R * zk); it.mesh.visible = false; return it;
}
function setBrand(it, a, hot, emb, rune, rev = 1) { const u = it.mat.uniforms; u.uA.value = a; u.uHot.value = hot; u.uEmb.value = emb; u.uRune.value = rune; u.uRev.value = rev; it.mesh.visible = a > 0.003 && rev > 0.01; }
// 地面高度（本物件座標）：opts.floor（數字）或 opts.ground＝true（用 def）；都沒給＝不知道地面在哪 → null（不畫地面痕跡）
function floorOf(opts, def) { return typeof opts.floor === 'number' ? opts.floor : opts.ground === true ? def : null; }

// ---------------- fx2 共用：符文幾何線（精準的圓、輻條、小符號；畫進雷絲同一組 Ribbons，不多 draw call） ----------------
const _RB = new Float64Array(3 * 200), _U = [0, 0, 0], _W = [0, 0, 0];
const PXZ = [[1, 0, 0], [0, 0, 1]], PXY = [[1, 0, 0], [0, 1, 0]], PYZ = [[0, 1, 0], [0, 0, 1]];
function rpt(i, cx, cy, cz, U, V, r, a, o) {   // 平面上極座標 (r, a) 再沿切線偏 o
  const c = Math.cos(a), s = Math.sin(a), ex = U[0] * c + V[0] * s, ey = U[1] * c + V[1] * s, ez = U[2] * c + V[2] * s, tx = -U[0] * s + V[0] * c, ty = -U[1] * s + V[1] * c, tz = -U[2] * s + V[2] * c;
  _RB[i * 3] = cx + ex * r + tx * o; _RB[i * 3 + 1] = cy + ey * r + ty * o; _RB[i * 3 + 2] = cz + ez * r + tz * o;
}
// 圓（frac＝畫到幾成：開場時像用筆一筆畫出來）
function rCircle(rib, cx, cy, cz, R, P, seg, a0, frac, w, b) {
  if (frac <= 0.002 || b <= 0.01 || R <= 0) return; const n = Math.min(199, Math.max(2, Math.ceil(seg * frac) + 1));
  for (let i = 0; i < n; i++) rpt(i, cx, cy, cz, P[0], P[1], R, a0 + Math.min(i / seg, frac) * 6.2832, 0);
  rib.line(_RB, w, w, b, b, n);
}
// 兩圈之間的一圈小符號（直槓、尖角、菱形、十字槓，由種子決定）；frac＝出現到第幾個
function rGlyphs(rib, cx, cy, cz, R0, R1, P, n, a0, seed, frac, w, b) {
  if (frac <= 0.002 || b <= 0.01) return; const U = P[0], V = P[1], h = R1 - R0, m = (R0 + R1) / 2, sw = h * 0.42;
  for (let k = 0; k < n; k++) {
    if (k / n > frac) break; const a = a0 + (k + 0.5) / n * 6.2832, ty = Math.floor(H(seed, k) * 4);
    if (ty === 0) { rpt(0, cx, cy, cz, U, V, R0, a, 0); rpt(1, cx, cy, cz, U, V, R1, a, 0); rib.line(_RB, w, w, b, b, 2); }
    else if (ty === 1) { rpt(0, cx, cy, cz, U, V, R0, a, -sw); rpt(1, cx, cy, cz, U, V, R1, a, 0); rpt(2, cx, cy, cz, U, V, R0, a, sw); rib.line(_RB, w, w, b, b, 3); }
    else if (ty === 2) { rpt(0, cx, cy, cz, U, V, R0 + h * 0.1, a, 0); rpt(1, cx, cy, cz, U, V, m, a, sw * 0.8); rpt(2, cx, cy, cz, U, V, R1 - h * 0.1, a, 0); rpt(3, cx, cy, cz, U, V, m, a, -sw * 0.8); rpt(4, cx, cy, cz, U, V, R0 + h * 0.1, a, 0); rib.line(_RB, w, w, b, b, 5); }
    else { rpt(0, cx, cy, cz, U, V, R0, a, 0); rpt(1, cx, cy, cz, U, V, R1, a, 0); rib.line(_RB, w, w, b, b, 2); rpt(0, cx, cy, cz, U, V, m, a, -sw); rpt(1, cx, cy, cz, U, V, m, a, sw); rib.line(_RB, w, w, b, b, 2); }
  }
}
// 輻條（從 r0 到 r1 的直線）
function rSpoke(rib, cx, cy, cz, r0, r1, P, a, w, b) { if (b <= 0.01) return; rpt(0, cx, cy, cz, P[0], P[1], r0, a, 0); rpt(1, cx, cy, cz, P[0], P[1], r1, a, 0); rib.line(_RB, w, w * 0.6, b, b * 0.7, 2); }
// 傾斜轉動的平面（陀螺儀般的符文環）：先繞 X 傾斜 tilt，再繞 Y 轉 yaw
function tiltPlane(out, tilt, yaw) {
  const cy = Math.cos(yaw), sy = Math.sin(yaw), ct = Math.cos(tilt), st = Math.sin(tilt);
  out[0][0] = cy; out[0][1] = 0; out[0][2] = -sy;
  const vx = 0, vy = -st, vz = ct; out[1][0] = vx * cy + vz * sy; out[1][1] = vy; out[1][2] = -vx * sy + vz * cy; return out;
}

// ---------------- fx2 共用：亂數小工具、閃爍、放射雷絲 ----------------
const VIO = [0.56, 0.46, 1.0];
function SOpt(o, lv, ro, w0, w1, b0, b1, br, sp, bl, grow = 1, flat = false, fi = 2, fa = 0.56) { o.lv = lv; o.ro = ro; o.w0 = w0; o.w1 = w1; o.b0 = b0; o.b1 = b1; o.br = br; o.sp = sp; o.bl = bl; o.grow = grow; o.flat = flat; o.fi = fi; o.fa = fa; o._m = 0; return o; }
function V3(a, x, y, z) { a[0] = x; a[1] = y; a[2] = z; return a; }
function unitTo(r, a) { const z = r() * 2 - 1, an = r() * 6.2832, s = Math.sqrt(1 - z * z); a[0] = Math.cos(an) * s; a[1] = z; a[2] = Math.sin(an) * s; return a; }
// 閃電的閃爍：「亮－暗－再劈一次」，不是平順的呼吸
function flicker(id, t) { const k = Math.floor(t * 24), h = H(id, k); return h < 0.12 ? 0.3 : h > 0.86 ? 1.35 : 0.8 + 0.3 * H(id, k, 1); }
// 品質係數：降品質時少畫幾條雷絲／幾片碎片（不換著色器）
let QK = 1; const qn = n => Math.max(1, Math.round(n * (0.5 + 0.5 * QK)));
const _bo = {}, _bs = [0, 0, 0], _be = [0, 0, 0], _bd = [0, 0, 0], _ba = [0, 0, 0];
function burst(rib, seed, t, o) {
  const { n, len, w, dur, mob } = o; const e = clamp(t / dur, 0, 1); if (e >= 1) return;
  const k = Math.floor(t * 22), fall = Math.pow(1 - e, 1.3) * flicker(seed + 7, t);
  for (let i = 0; i < n; i++) {
    const rs = RNG(seed, i); const d = unitTo(rs, _bd); if (o.up) d[1] = Math.abs(d[1]) * 0.6 + 0.1;
    const L = len * (0.55 + 0.6 * rs()) * (0.55 + 0.45 * sstep(0, 0.12, e) + 0.15 * e);
    const rc = RNG(seed, i, k >> 1), rf = RNG(seed, i, k, 9);
    strike(rib, rc, rf, V3(_bs, d[0] * 0.04, d[1] * 0.04, d[2] * 0.04), V3(_be, d[0] * L, d[1] * L, d[2] * L), SOpt(_bo, mob ? 4 : 5, 0.36, w, w * 0.2, 1.9 * fall, 0.2 * fall, mob ? 1 : 2, 1.05, 0.45, sstep(0, 0.08, e)), mob ? 1 : 2);
  }
}
// 灰燼：小黑片（部分帶一點紫色餘燼），往外噴、受阻力、慢慢落下
function ash(sh, seed, t, n, spd, life, upb, sz = 1, g = 0.8) {
  for (let i = 0; i < n; i++) {
    const r = RNG(seed, 900 + i), d = unitTo(r, _ba); d[1] = d[1] * upb + (upb > 0.5 ? 0.25 : 0); const v = spd * (0.4 + 0.9 * r()), lf = life * (0.55 + 0.5 * r());
    if (t > lf) continue; const k = 2.2, s = (1 - Math.exp(-k * t)) / k, f = 1 - t / lf;
    const hot = r() < 0.3 ? 0.9 * f : 0, size = (0.014 + 0.016 * r()) * sz * (0.4 + 0.6 * f);
    sh.add(d[0] * v * s + 0.05 * Math.sin(t * 5 + i), d[1] * v * s - g * t * t, d[2] * v * s, r() - 0.5, r() - 0.5, r() - 0.5, t * (4 + 8 * r()), size, 0.5 + 0.6 * r(), hot, Math.min(1, f * 2.5));
  }
}

const _q = new THREE.Quaternion(), _v = new THREE.Vector3();
function localDir(obj, d) { obj.updateWorldMatrix(true, false); obj.getWorldQuaternion(_q).invert(); return _v.copy(d).applyQuaternion(_q).normalize(); }
function api(obj, update, parts) { let dead = false; return { obj, update(t, dt, st) { if (dead) return false; QK = fxq(); return update(t, dt, st); }, dispose() { if (dead) return; dead = true; obj.removeFromParent(); for (const p of parts) p.free(); } }; }
const _P2 = [[0, 0, 0], [0, 0, 0]], _P3 = [[0, 0, 0], [0, 0, 0]], _d = [0, 0, 0], _e = [0, 0, 0], _o = {};

// ================== 1. 元素物件：黑曜雷核 ==================
// 一簇往外放射的黑曜刃片（慢慢轉、刃緣與中脊透出白紫電光），刃縫中間一點白熱；外面細亮雷絲不停竄出、一層雷絲網貼著刃簇爬；
// 兩圈陀螺儀般傾斜轉動的符文環（精準圓＋小符號）；幾片灰燼繞著飄。飛行時往 -dir 拖出雷絲與灰燼。
export function createOrb(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const rig = new THREE.Group(); obj.add(rig);
  const sh = shards(mob ? 20 : 34, { order: 4 }); rig.add(sh.mesh);
  const rib = ribbons(mob ? 2600 : 5200, { order: 3, depthTest: false }); rig.add(rib.mesh);
  const gl = glows(4, { order: 5 }); rig.add(gl.mesh);
  const UP = new THREE.Vector3(0, 1, 0), NB = mob ? 7 : 11;
  function update(t, dt, state = {}) {
    const fly = !!state.flying, heat = state.heat ?? 0.3;
    if (fly && state.dir) rig.quaternion.setFromUnitVectors(UP, localDir(obj, state.dir)); else rig.quaternion.identity();
    sh.begin(); rib.begin(); gl.begin();
    const kj = Math.floor(t * 22), fl = flicker(3, t), spin = t * 0.8;
    // 黑曜刃簇（刃尖往外、偏上；整簇慢慢轉）
    const cs = Math.cos(spin), sn = Math.sin(spin);
    for (let i = 0; i < NB; i++) {
      const r = RNG(11, i), d = unitTo(r, _d); d[1] = d[1] * 0.75 + (i < 2 ? -0.2 : 0.3); const x = d[0] * cs - d[2] * sn, z = d[0] * sn + d[2] * cs;
      const size = (i === 0 ? 0.14 : 0.095 + 0.045 * r()) * (1 + 0.03 * Math.sin(t * 9 + i)), el = 1.25 + 0.55 * r(), l = Math.hypot(x, d[1], z) || 1;
      sh.add(x / l * size * 0.3, d[1] / l * size * 0.3, z / l * size * 0.3, x, d[1], z, r() * 6.28 + t * 0.4, size, el, (0.45 + 0.35 * heat) * (0.7 + 0.3 * fl), 1);
    }
    // 刃縫中的白熱點（很小）
    gl.add(0, 0.01, 0, 0.045 * (0.85 + 0.25 * fl), VIO[0], VIO[1], VIO[2], 0.6, 1.4 * fl);
    gl.add(0, 0, 0, 0.26, VIO[0] * 0.35, VIO[1] * 0.35, VIO[2] * 0.35, 0.1 * (0.8 + 0.4 * heat), 0);
    // 往外竄的細雷絲
    const NA = qn(Math.round((mob ? 6 : 16) * (0.85 + 0.3 * heat)));
    for (let i = 0; i < NA; i++) {
      const rc = RNG(i, kj, 3), rf = RNG(i, Math.floor(t * 45), 4);
      let d = unitTo(rc, _d); if (fly) { d[0] *= 0.8; d[1] = d[1] * 0.8 - 1.1; d[2] *= 0.8; }
      const l0 = Math.hypot(d[0], d[1], d[2]); d[0] /= l0; d[1] /= l0; d[2] /= l0;
      const len = (rc() < 0.4 ? 0.36 + 0.14 * rc() : 0.2 + 0.14 * rc()) * (fly ? 1.4 : 1), b = (0.8 + 0.35 * heat) * fl * (0.7 + 0.3 * rc());
      const r = unitTo(rc, _e), ox = d[0] + r[0] * 0.7, oy = d[1] + r[1] * 0.7, oz = d[2] + r[2] * 0.7, ol = Math.hypot(ox, oy, oz) || 1;
      strike(rib, rc, rf, V3(_bs, d[0] * 0.05, d[1] * 0.05, d[2] * 0.05), V3(_be, ox / ol * len, oy / ol * len, oz / ol * len), SOpt(_o, mob ? 4 : 5, 0.42, 0.011, 0.003, 1.9 * b, 0.25 * b, mob ? 1 : 2, 1.2, 0.5), mob ? 1 : 2);
    }
    // 貼著刃簇爬的雷絲網（球面上的短弧）
    for (let j = 0; j < qn(mob ? 2 : 6); j++) {
      const rc = RNG(30, j, kj >> 1), rf = RNG(31, j, Math.floor(t * 40)); const a = unitTo(rc, _d), c = unitTo(rc, _e), R = 0.2 + 0.08 * rc();
      const B = _rb; B.length = 0; for (let m = 0; m <= 4; m++) { const s = m / 4, x = lerp(a[0], c[0], s), y = lerp(a[1], c[1], s), z = lerp(a[2], c[2], s), l = Math.hypot(x, y, z) || 1; B.push(x / l * R, y / l * R, z / l * R); }
      const P = polyJag(rc, rf, B, 2, 0.32); rib.line(P, 0.008, 0.008, 1.6 * fl, 1.6 * fl, JN);
    }
    // 符文環（陀螺儀）
    const rev = sstep(0, 0.4, t);
    for (let k = 0; k < (mob ? 1 : 2); k++) {
      const P = tiltPlane(k ? _P3 : _P2, 1.05 + 0.55 * k + 0.12 * Math.sin(t * 0.7 + k), t * (0.5 + 0.35 * k) + k * 2.1), R = 0.34 + 0.07 * k, a0 = t * (k ? -1.4 : 1.1), b = 0.55 * (0.85 + 0.15 * fl);
      rCircle(rib, 0, 0, 0, R, P, mob ? 32 : 56, a0, rev, 0.0045, b);
      if (k === 0) { rCircle(rib, 0, 0, 0, R + 0.045, P, mob ? 32 : 56, -a0, rev, 0.003, b * 0.7); rGlyphs(rib, 0, 0, 0, R + 0.008, R + 0.037, P, mob ? 8 : 14, a0, 5, rev, 0.003, b * 0.9); }
      else for (let s = 0; s < 4; s++) rSpoke(rib, 0, 0, 0, R - 0.03, R + 0.03, P, a0 + s * 1.5708, 0.004, b);
    }
    // 灰燼（繞著飄、往上漂）
    for (let j = 0; j < (mob ? 5 : 12); j++) {
      const P = 1.3 + 0.8 * H(j, 40), ph0 = t / P + H(j, 41), kk = Math.floor(ph0), ph = ph0 - kk, rs = RNG(j, kk, 42);
      const a = rs() * 6.28 + ph * 1.5, rr = 0.2 + 0.22 * rs(), y = (rs() - 0.5) * 0.3 + ph * 0.25 - (fly ? ph * 0.8 : 0);
      sh.add(Math.cos(a) * rr, y, Math.sin(a) * rr, rs() - 0.5, rs() - 0.5, rs() - 0.5, t * 5 + j, 0.012 + 0.01 * rs(), 0.6, rs() < 0.35 ? 0.9 : 0, Math.sin(ph * Math.PI) * 1.5);
    }
    // 飛行：往 -dir（rig 的 -Y）拖出雷絲
    if (fly) for (let j = 0; j < (mob ? 2 : 3); j++) {
      const rc = RNG(90, j, kj), rf = RNG(91, j, Math.floor(t * 50)); const L = 0.7 + 0.45 * rc();
      strike(rib, rc, rf, V3(_bs, 0, -0.05, 0), V3(_be, (rc() - .5) * 0.3, -L, (rc() - .5) * 0.3), SOpt(_o, mob ? 5 : 6, 0.24, 0.014, 0.003, 1.5 * fl, 0.05, 1, 0.8, 0.35), 1);
    }
    sh.end(); rib.end(); gl.end();
    return true;
  }
  return api(obj, update, [sh, rib, gl]);
}

// ================== 2. 子彈：符文雷矛 ==================
// 黑曜刃尖（刃緣白紫電光）＋後面一道筆直的白亮細光束；光束兩側不斷分岔出細雷絲（往後掃）；光束上套兩個轉動的小符文環；往後剝落灰燼。
export function createBolt(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const rig = new THREE.Group(); obj.add(rig);
  const sh = shards(mob ? 10 : 18, { order: 4 }); rig.add(sh.mesh);
  const rib = ribbons(mob ? 1200 : 2600, { order: 3, depthTest: false }); rig.add(rib.mesh);
  const gl = glows(3, { order: 5 }); rig.add(gl.mesh);
  const X = new THREE.Vector3(1, 0, 0); const D0 = (opts.dir ?? new THREE.Vector3(1, 0, 0)).clone();
  function update(t, dt, state = {}) {
    rig.quaternion.setFromUnitVectors(X, localDir(obj, state.dir ?? D0));
    sh.begin(); rib.begin(); gl.begin();
    const Lc = 1.15, fl = flicker(9, t), kc = Math.floor(t * 18), k = Math.floor(t * 40);
    // 刃尖（指向 +X）＋兩片繞光束轉的細刃
    sh.add(-0.04, 0, 0, 1, 0, 0, t * 6, 0.12, 1.7, 0.9 * fl, 1);
    for (let j = 0; j < 2; j++) { const a = t * 7 + j * 3.14, c = Math.cos(a), s = Math.sin(a); sh.add(-0.1, c * 0.045, s * 0.045, 1, c * 0.25, s * 0.25, a, 0.04, 1.5, 0.6 * fl, 1); }
    // 筆直的白亮光束（幾乎不抖）
    rib.line(jag(RNG(3, kc), RNG(4, k), V3(_bs, 0.02, 0, 0), V3(_be, -Lc * 0.85, 0, 0), 5, 0.025, 2), 0.014, 0.003, 2.2 * (0.85 + 0.15 * fl), 0.08, JN);
    // 光束兩側的分岔雷絲（往後掃）
    for (let j = 0; j < qn(mob ? 3 : 7); j++) {
      const rc = RNG(10, j, kc), rf = RNG(11, j, k); const u = 0.06 + 0.62 * rc(), x0 = -u * Lc * 0.85, d = unitTo(rc, _d), sp = 0.12 + 0.28 * rc() * (1 - u * 0.5);
      const b = (1.4 - u) * fl;
      strike(rib, rc, rf, V3(_bs, x0, 0, 0), V3(_be, x0 - 0.18 - 0.3 * rc(), d[1] * sp, d[2] * sp), SOpt(_o, mob ? 4 : 5, 0.38, 0.009, 0.0025, 1.7 * b, 0.2 * b, mob ? 1 : 2, 1.1, 0.5), 1);
    }
    // 光束上的小符文環（垂直光束的平面）
    for (let j = 0; j < 2; j++) {
      const x = -0.14 - 0.22 * j, R = 0.06 - 0.015 * j, a0 = t * (j ? -5 : 4), b = 1.0 * (0.8 + 0.2 * fl);
      rCircle(rib, x, 0, 0, R, PYZ, mob ? 16 : 24, a0, 1, 0.003, b);
      if (!mob) rGlyphs(rib, x, 0, 0, R + 0.006, R + 0.03, PYZ, 6, a0, 20 + j, 1, 0.0025, b * 0.9);
    }
    // 往後剝落的灰燼
    for (let j = 0; j < (mob ? 5 : 10); j++) {
      const P = 0.35 + 0.2 * H(j, 5), ph0 = t / P + H(j, 6), kk = Math.floor(ph0), ph = ph0 - kk, rs = RNG(j, kk, 7);
      const x0 = -rs() * Lc * 0.7, d = unitTo(rs, _d), sp = 0.15 + 0.25 * rs();
      sh.add(x0 - ph * 0.35, d[1] * sp * ph, d[2] * sp * ph, rs() - .5, rs() - .5, rs() - .5, t * 9 + j, 0.012 + 0.01 * rs(), 0.6, rs() < 0.4 ? 0.9 * (1 - ph) : 0, (1 - ph) * 1.5);
    }
    gl.add(0.02, 0, 0, 0.06 * (0.9 + 0.2 * fl), VIO[0], VIO[1], VIO[2], 0.6, 1.3 * fl);
    gl.add(-0.1, 0, 0, 0.22, VIO[0] * 0.4, VIO[1] * 0.4, VIO[2] * 0.4, 0.12, 0);
    sh.end(); rib.end(); gl.end();
    return true;
  }
  return api(obj, update, [sh, rib, gl]);
}

// ================== 3. 命中爆炸（0.5 秒） ==================
// 黑曜刃片往外炸開成一圈尖刺（刃緣電光迅速冷卻成黑）、細雷絲放射、一圈符文衝擊環（面向鏡頭平面）往外擴、灰燼四散；中心白閃 < 0.1 秒
export function createExplosion(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, DUR = opts.dur ?? 0.5, seed = opts.seed ?? 7;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const NB = mob ? 8 : 16, NA = mob ? 14 : 36;
  // 地面烙印：只有主程式告訴我們地面在哪（opts.floor＝地面高度，本物件座標；或 opts.ground＝true＝爆炸就在地面上）而且雷絲劈得到地面時才畫
  const FL = floorOf(opts, 0), FH = FL === null ? 9 : Math.max(0, -FL), RG = FH < 1.0 ? Math.min(1.1, Math.sqrt(Math.max(0, 1.25 * 1.25 - FH * FH))) : 0;
  const gd = RG > 0.2 ? brand(seed, RG, FL, [0.5, 0.95, 0, 0]) : null; if (gd) obj.add(gd.mesh);
  const sh = shards(NB + NA + 2, { order: 4 }); obj.add(sh.mesh);
  const rib = ribbons(mob ? 2400 : 4800, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = glows(3, { order: 5 }); obj.add(gl.mesh);
  function update(t) {
    const e = clamp(t / DUR, 0, 1); autoNear(obj, opts); sh.begin(); rib.begin(); gl.begin();
    if (gd) setBrand(gd, 0.9 * sstep(0, 0.06, e) * (1 - sstep(0.75, 1, e)), 1.1 * Math.exp(-t * 10), 0.8 * sstep(0.03, 0.25, e) * (1 - 0.5 * e), 0, 0.3 + 0.7 * sstep(0, 0.25, e));
    // 刃片：放射噴出、阻力減速、最後縮掉
    const env = sstep(0, 0.05, t) * (1 - sstep(0.62, 1, e));
    for (let i = 0; i < NB; i++) {
      const r = RNG(seed, 40 + i), d = unitTo(r, _d); d[1] += 0.25; const l = Math.hypot(d[0], d[1], d[2]); d[0] /= l; d[1] /= l; d[2] /= l;
      const L = 0.45 + 0.5 * r(), kk = 9, s = (1 - Math.exp(-kk * t)) / (1 - Math.exp(-kk * DUR)), dist = 0.06 + L * s;
      const size = (0.13 + 0.09 * r()) * env, el = 1.6 + 1.0 * r();
      sh.add(d[0] * dist, d[1] * dist - 0.15 * t * t, d[2] * dist, d[0], d[1], d[2], r() * 6.28 + t * (2 + 4 * r()), size, el, Math.exp(-t * 5) * 0.9 + 0.3, 1);
    }
    ash(sh, seed, t, qn(NA), 2.4, DUR * 1.05, 1, 1, 1.2);
    // 細雷絲放射
    burst(rib, seed, t, { n: qn(mob ? 7 : 16), len: 1.15, w: 0.02, dur: DUR * 0.9, mob });
    // 符文衝擊環（本地 XY 平面＝面向鏡頭）
    const R = 0.22 + 0.9 * (1 - Math.pow(1 - e, 3)), rb = Math.pow(1 - e, 1.6) * 0.9 * sstep(0, 0.03, t);
    rCircle(rib, 0, 0, 0, R, PXY, mob ? 36 : 64, t * 2, 1, 0.005, rb);
    rCircle(rib, 0, 0, 0, R * 0.84, PXY, mob ? 32 : 56, -t * 2, 1, 0.0035, rb * 0.7);
    rGlyphs(rib, 0, 0, 0, R * 0.87, R * 0.97, PXY, mob ? 10 : 18, t * 2, seed, 1, 0.003, rb * 0.85);
    const f = Math.exp(-t * 24);
    gl.add(0, 0, 0, 0.3 * (0.4 + 0.6 * f), VIO[0], VIO[1], VIO[2], 0.55 * f + 0.05 * (1 - e), 1.6 * f);
    sh.end(); rib.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update, gd ? [gd, sh, rib, gl] : [sh, rib, gl]);
}

// ================== 4. 大範圍爆發（1 秒，地面符文雷陣） ==================
// 原點＝地面中心。一座立體的符文陣（同心圓、輻條、符號帶，浮在地面上方的發光線，不是地面貼圖）一筆畫出並往外擴到半徑約 2.2；
// 外圈輻條端點豎起細雷柱；波前一圈黑曜刃片從地裡竄出（往外傾）；波前踢起灰燼。
export function createNova(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, DUR = opts.dur ?? 1.0, seed = opts.seed ?? 21, RMAX = 2.2;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const NB = mob ? 10 : 20, NA = mob ? 12 : 30;
  // 地面烙印（半徑＝招式範圍 RMAX）：波前掃過的地方燒出來（uRev）；符文刻線在浮空符文陣的內圈（R×0.62）正下方
  const gd = brand(seed, RMAX, 0, [0.42, 0.97, 0.56, 0.075]); obj.add(gd.mesh);
  const sh = shards(NB + NA, { order: 4 }); obj.add(sh.mesh);
  const rib = ribbons(mob ? 3000 : 6000, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = glows(2, { order: 5 }); obj.add(gl.mesh);
  const Rof = e => 0.15 + (RMAX - 0.15) * (1 - Math.pow(1 - e, 2.4));
  function update(t) {
    const e = clamp(t / DUR, 0, 1); autoNear(obj, opts); sh.begin(); rib.begin(); gl.begin();
    const R = Rof(e), A = sstep(0, 0.05, e) * Math.pow(1 - e, 1.1), fl = flicker(seed, t), Y = 0.05;
    setBrand(gd, 0.92 * sstep(0, 0.06, e) * (1 - sstep(0.75, 1, e)), 1.0 * A * fl * (1 - 0.6 * e), 0.85 * sstep(0.05, 0.35, e) * (1 - 0.55 * sstep(0.4, 1, e)), 0.9 * sstep(0.1, 0.4, e) * (1 - 0.55 * sstep(0.45, 1, e)), R / RMAX * 1.01);   // 最後 25% 淡出；符文冷得比裂紋慢
    const rev = sstep(0, 0.22, t), rot = t * 0.35, b = 1.15 * A * (0.85 + 0.15 * fl), SEG = mob ? 40 : 72;
    // 符文陣（同心圓＋符號帶＋輻條＋小節點圓）
    rCircle(rib, 0, Y, 0, R, PXZ, SEG, rot, rev, 0.011, b);
    rCircle(rib, 0, Y, 0, R * 0.93, PXZ, SEG, -rot, rev, 0.006, b * 0.8);
    rGlyphs(rib, 0, Y, 0, R * 0.8, R * 0.9, PXZ, mob ? 12 : 24, rot, seed, rev, 0.005, b * 0.85);
    rCircle(rib, 0, Y, 0, R * 0.62, PXZ, mob ? 28 : 48, rot * 1.5, rev, 0.006, b * 0.75);
    if (!mob) rCircle(rib, 0, Y, 0, R * 0.3, PXZ, 28, -rot, rev, 0.006, b * 0.7);
    const NSP = 8;
    for (let s = 0; s < NSP; s++) {
      const a = s / NSP * 6.2832 + rot * 0.5; rSpoke(rib, 0, Y, 0, R * 0.12, R * (1.06 + 0.05 * (s & 1)), PXZ, a, 0.006, b * 0.8 * sstep(s / NSP * 0.15, s / NSP * 0.15 + 0.12, t));
      if (!mob) { const c = Math.cos(a) * R * 0.62, z = Math.sin(a) * R * 0.62; rCircle(rib, c, Y, z, 0.05 * (0.5 + 0.5 * R / RMAX), PXZ, 10, 0, rev, 0.004, b * 0.8); }
    }
    // 外圈豎起的細雷柱（輻條端點）
    const kc = Math.floor(t * 14), k = Math.floor(t * 30), NS = qn(mob ? 5 : 8);
    for (let i = 0; i < NS; i++) {
      const a = i / NS * 6.2832 + rot * 0.5 + 0.2, c = Math.cos(a), s = Math.sin(a), rc = RNG(seed, 100 + i, kc), rf = RNG(seed, 100 + i, k);
      const h = (0.55 + 0.5 * rc()) * (1 - 0.35 * e), fb = flicker(seed + i, t) * A;
      strike(rib, rc, rf, V3(_bs, c * R, Y, s * R), V3(_be, c * R * 1.02, h, s * R * 1.02), SOpt(_o, mob ? 4 : 5, 0.2, 0.013, 0.003, 1.9 * fb, 0.4 * fb, mob ? 1 : 2, 0.7, 0.3), 1);
    }
    // 波前的鋸齒雷環
    rib.ring(RNG(seed, 7, kc), RNG(seed, 8, k), 0, Y + 0.02, 0, R * 1.005, mob ? 20 : 36, 1, 0.3, 0.008, 1.1 * A, false, 0.05);
    // 波前竄出的黑曜刃片（往外傾）
    const env = sstep(0, 0.08, e) * (1 - sstep(0.55, 0.95, e));
    for (let i = 0; i < NB; i++) {
      const r = RNG(seed, 300 + i), a = (i + r() * 0.7) / NB * 6.2832, c = Math.cos(a), s = Math.sin(a), rr = R * (0.95 + 0.07 * r());
      const size = (0.13 + 0.1 * r()) * env * (0.6 + 0.4 * R / RMAX), el = 1.5 + 0.9 * r(), dx = c * (0.35 + 0.3 * r()), dz = s * (0.35 + 0.3 * r());
      sh.add(c * rr, size * el * 0.15, s * rr, dx + (r() - .5) * 0.2, 1, dz, r() * 6.28, size, el, 0.25 + 0.75 * Math.exp(-t * 3), 1);
    }
    // 波前踢起的灰燼
    for (let j = 0; j < qn(NA); j++) {
      const r = RNG(seed, 500 + j), ts = r() * 0.6 * DUR, age = t - ts; if (age < 0 || age > 0.5) continue;
      const a = r() * 6.2832, r0 = Rof(ts / DUR), vr = 0.4 + 0.8 * r(), vy = 0.8 + 1.2 * r(), y = vy * age - 2.5 * age * age; if (y < 0) continue;
      const rr = r0 + vr * age, f = 1 - age / 0.5;
      sh.add(Math.cos(a) * rr, y + 0.02, Math.sin(a) * rr, r() - .5, r() - .5, r() - .5, age * 10 + j, 0.016 + 0.012 * r(), 0.6, r() < 0.3 ? 0.9 * f : 0, f * 2);
    }
    const f = Math.exp(-t * 9);
    gl.add(0, 0.1, 0, 0.45 * (0.4 + 0.6 * f), VIO[0], VIO[1], VIO[2], 0.5 * f + 0.05 * A, 1.4 * f);
    sh.end(); rib.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update, [gd, sh, rib, gl]);
}

// ================== 5. 雷柱（2 秒，高約 3） ==================
// 原點＝地面落點。一道細而亮、會「亮—暗—再劈」的主雷從天而降（細分岔），三道水平符文環依序套在雷柱上、交錯旋轉；
// 落點一圈黑曜刃片從地裡竄出（往外傾、刃緣電光）、灰燼沿雷柱往上捲；地面幾道平貼的細雷絲＋地面烙印（焦痕、裂紋、符文刻線）。
export function createPillar(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, DUR = opts.dur ?? 2.0, HT = opts.height ?? 3.0, seed = opts.seed ?? 33;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const NB = mob ? 6 : 10, NA = mob ? 12 : 28;
  // 地面烙印（半徑 1.15，同 1 號雷柱的焦痕）：符文刻線在最低那道浮空符文環（半徑 0.42～0.47）正下方
  const gd = brand(seed, 1.15, 0, [0.4, 0.95, 0.365, 0.045]); obj.add(gd.mesh);
  const sh = shards(NB + NA, { order: 4 }); obj.add(sh.mesh);
  const rib = ribbons(mob ? 3800 : 7500, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = glows(3, { order: 5 }); obj.add(gl.mesh);
  function update(t) {
    const A = sstep(0, 0.07, t) * (1 - sstep(DUR - 0.45, DUR, t)), grow = clamp(t / 0.09, 0, 1);
    autoNear(obj, opts); sh.begin(); rib.begin(); gl.begin();
    const k = Math.floor(t * 30), kc = Math.floor(t * 7), top = HT + 0.3, fl = flicker(seed + 5, t);
    setBrand(gd, 0.92 * sstep(0.03, 0.15, t) * (1 - sstep(DUR * 0.75, DUR, t)), (0.35 + 0.9 * Math.exp(-Math.max(0, t - 0.08) * 4)) * A * fl, 0.8 * sstep(0.1, 0.5, t) * (1 - 0.5 * sstep(DUR * 0.4, DUR, t)), 0.9 * sstep(0.1, 0.45, t), 0.15 + 0.85 * sstep(0.03, 0.2, t));   // 最後 25% 淡出
    // 主雷（細、亮、由上往下長；每次「再劈」換形狀）
    let rc = RNG(seed, 1, kc), rf = RNG(seed, 2, k);
    const tx = (rc() - .5) * 0.3, tz = (rc() - .5) * 0.3;
    strike(rib, rc, rf, V3(_bs, tx, top, tz), V3(_be, 0, 0, 0), SOpt(_o, mob ? 6 : 7, 0.12, 0.028, 0.038, 2.2 * A * fl, 2.4 * A * fl, mob ? 3 : 6, 0.9, 0.2, grow, false, 3, 0.68), 2);
    // 周圍的細雷絲（往下、各自閃一下）
    const NS = qn(mob ? 3 : 7);
    for (let j = 0; j < NS; j++) {
      const P = 0.22 + 0.12 * H(j, 3), ph0 = t / P + H(j, 4), kk = Math.floor(ph0), ph = ph0 - kk; if (ph > 0.55) continue;
      const r2 = RNG(seed, 10 + j, kk), f2 = RNG(seed, 30 + j, k); const a = r2() * 6.28, rr = 0.12 + 0.3 * r2();
      const y0 = top * (0.45 + 0.5 * r2()), y1 = top * 0.2 * r2(), b = (1 - ph / 0.55) * A;
      strike(rib, r2, f2, V3(_bs, Math.cos(a) * rr, y0, Math.sin(a) * rr), V3(_be, Math.cos(a + 1) * rr * 1.3, y1, Math.sin(a + 1) * rr * 1.3), SOpt(_o, mob ? 5 : 6, 0.2, 0.009, 0.004, 1.4 * b, 0.8 * b, 2, 1.0, 0.22, grow), 1);
    }
    // 三道水平符文環（依序出現、交錯轉）
    const HK = HT / 3;
    for (let r = 0; r < 3; r++) {
      const y = [0.35, 1.25, 2.3][r] * HK + 0.04 * Math.sin(t * 2 + r), R = [0.42, 0.3, 0.24][r], fr = sstep(0.06 + 0.12 * r, 0.4 + 0.12 * r, t), a0 = t * (r & 1 ? -1.3 : 1.0) + r, b = 0.9 * A * (0.85 + 0.15 * fl);
      rCircle(rib, 0, y, 0, R, PXZ, mob ? 28 : 44, a0, fr, 0.005, b);
      if (!mob || r === 0) { rCircle(rib, 0, y, 0, R + 0.05, PXZ, mob ? 28 : 44, -a0, fr, 0.0035, b * 0.7); rGlyphs(rib, 0, y, 0, R + 0.008, R + 0.042, PXZ, mob ? 8 : 12, a0, seed + r, fr, 0.0035, b * 0.9); }
    }
    // 落點的黑曜刃冠
    const rise = sstep(0.03, 0.16, t) * (1 - sstep(DUR - 0.4, DUR, t)), imp = Math.exp(-Math.max(0, t - 0.08) * 5);
    for (let i = 0; i < NB; i++) {
      const r = RNG(seed, 40 + i), a = (i + 0.4 * r()) / NB * 6.2832, c = Math.cos(a), s = Math.sin(a), rr = 0.13 + 0.12 * r();
      const size = (0.14 + 0.08 * r()) * rise, el = 1.5 + 0.8 * r();
      sh.add(c * rr, size * el * 0.2, s * rr, c * (0.5 + 0.4 * r()), 1, s * (0.5 + 0.4 * r()), r() * 6.28, size, el, 0.3 + 0.7 * imp * fl, 1);
    }
    // 沿雷柱往上捲的灰燼
    for (let j = 0; j < qn(NA); j++) {
      const P = 1.0 + 0.6 * H(j, 11), ph0 = t / P + H(j, 12), kk = Math.floor(ph0), ph = ph0 - kk, rs = RNG(seed, j, kk, 13);
      const a = rs() * 6.28 + ph * 3, rr = 0.15 + 0.45 * rs() + ph * 0.2, y = ph * (0.8 + 1.4 * rs());
      sh.add(Math.cos(a) * rr, y, Math.sin(a) * rr, rs() - .5, rs() - .5, rs() - .5, t * 6 + j, 0.013 + 0.012 * rs(), 0.6, rs() < 0.35 ? 0.9 * (1 - ph) : 0, Math.sin(ph * Math.PI) * 1.6 * A);
    }
    // 地面平貼的細雷絲（地上的烙印另外由 brand() 畫）
    for (let j = 0; j < qn(mob ? 3 : 6); j++) {
      const r2 = RNG(seed, 80 + j, kc), f2 = RNG(seed, 90 + j, k); const a = (j + r2()) / (mob ? 3 : 6) * 6.28, L = 0.4 + 0.4 * r2();
      strike(rib, r2, f2, V3(_bs, 0, 0.03, 0), V3(_be, Math.cos(a) * L, 0.03, Math.sin(a) * L), SOpt(_o, 4, 0.3, 0.012, 0.004, 1.3 * A * fl, 0.2 * A, 1, 0.9, 0.35, 1, true), 1);
    }
    gl.add(0, 0.08, 0, 0.32 + 0.25 * imp, VIO[0], VIO[1], VIO[2], (0.3 + 0.4 * imp) * A, (0.6 + imp) * A * fl);
    gl.add(0, top * 0.5, 0, 0.5, VIO[0] * 0.25, VIO[1] * 0.25, VIO[2] * 0.25, 0.06 * A, 0);
    sh.end(); rib.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update, [gd, sh, rib, gl]);
}

// ================== 6. 雷之漩渦（2.8 秒） ==================
// 漩渦平面＝本地 XY（面向 +Z），中心往 -Z 凹成漏斗。黑曜刃片沿對數螺旋手臂被捲進中心（刃尖順著運動方向）、
// 手臂上纏著細雷絲、灰燼一起被吸；外緣一圈反向轉的符文環；中心是暗的（不放大光團）。最後塌縮、刃片與雷絲往外炸開。
export function createVortex(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, DUR = opts.dur ?? 2.8, RMAX = opts.radius ?? 1.4, seed = opts.seed ?? 51;
  const T1 = DUR - 0.42, T2 = DUR - 0.28, FD = 1.3;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const NB = mob ? 16 : 36, NA = mob ? 10 : 26, ARMS = mob ? 3 : 5;
  // 地面烙印：漩渦盤直立（面向鏡頭），最下緣碰地；主程式要告訴我們地面在哪（opts.floor 或 opts.ground＝true＝盤的最下緣 y＝-radius）才畫
  //   （鏡頭／MR 畫面漩渦浮在手前方、沒有地面 → 不畫）。盤緣磨地 → 沿盤面（x）拉長的焦痕＋裂紋，不刻符文；塌縮爆開時裂紋再亮一次
  const FL = floorOf(opts, -RMAX), gd = FL !== null ? brand(seed, RMAX * 0.8, FL, [0.45, 0.95, 0, 0], 0.55) : null; if (gd) obj.add(gd.mesh);
  const sh = shards(NB + NA, { order: 4 }); obj.add(sh.mesh);
  const rib = ribbons(mob ? 3000 : 6000, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = glows(3, { order: 5 }); obj.add(gl.mesh);
  // 螺旋上半徑 r（0..1）處的位置
  const spiral = (out, arm, r, rot, R, sgn) => { const a = arm / ARMS * 6.2832 - rot + Math.log(Math.max(r, 0.02)) * -2.2; out[0] = Math.cos(a) * r * R; out[1] = Math.sin(a) * r * R; out[2] = sgn * FD * Math.pow(1 - r, 2) * R * 0.85; return out; };
  function update(t) {
    autoNear(obj, opts); sh.begin(); rib.begin(); gl.begin();
    const k = Math.floor(t * 30), kc = Math.floor(t * 10);
    const pre = clamp(t / T1, 0, 1), col = clamp((t - T1) / (T2 - T1), 0, 1), post = clamp((t - T2) / (DUR - T2), 0, 1);
    const R = t < T2 ? RMAX * (1 - 0.5 * pre * pre) * (1 - sstep(0, 1, col) * 0.97) : 0.0001;
    const rot = 1.5 * t + 1.3 * t * t, live = t < T2 ? 1 : 0, fadeIn = sstep(0, 0.25, t), fl = flicker(seed, t);
    if (gd) { const ig = t > T2 ? Math.exp(-(t - T2) * 14) : 0; setBrand(gd, 0.85 * sstep(0.15, 0.9, t) * (1 - sstep(DUR * 0.75, DUR, t)), 0.3 * fadeIn * fl * live + 1.2 * ig, 0.7 * sstep(0.3, 1.2, t) * (1 - 0.5 * sstep(1.5, DUR, t)), 0, 0.3 + 0.7 * sstep(0.15, 1.4, t)); }
    if (live) {
      // 黑曜刃片沿螺旋被捲進去
      const flow = t * (0.35 + 0.25 * pre);
      for (let j = 0; j < NB; j++) {
        const arm = j % ARMS, r0 = 1 - ((H(seed, j) + flow * (0.8 + 0.4 * H(seed, j, 1))) % 1); const r = 0.08 + 0.92 * r0;
        const a = sstep(0.08, 0.2, r) * sstep(1, 0.88, r) * fadeIn; if (a <= 0.01) continue;
        const off = (H(seed, j, 2) - 0.5) * 0.12;
        spiral(_d, arm, r + off * 0.3, rot + off, R, -1); spiral(_e, arm, r + off * 0.3 - 0.03, rot + off, R, -1);
        const size = (0.1 + 0.09 * H(seed, j, 3)) * (0.45 + 0.55 * r) * Math.sqrt(R / RMAX) * a;
        const tw = Math.sin(t * 3 + j) * 0.35; sh.addB(_d[0], _d[1], _d[2], _e[0] - _d[0], _e[1] - _d[1], _e[2] - _d[2], tw * _d[0], tw * _d[1], 1, size, 1.8 + H(seed, j, 5), 0.4 + 0.5 * pre, 1);
      }
      // 被吸進去的灰燼
      for (let j = 0; j < qn(NA); j++) {
        const P = 0.7 + 0.4 * H(j, 3), ph0 = t / P + H(j, 4), kk = Math.floor(ph0), ph = ph0 - kk, rs = RNG(j, kk, 5);
        const r = (1.12 - ph) * (0.85 + 0.25 * rs()); if (r <= 0.05) continue; const a = rs() * 6.28 - rot - ph * 3;
        const x = Math.cos(a) * r * R, y = Math.sin(a) * r * R, z = -FD * Math.pow(Math.max(0, 1 - r), 2) * R * 0.85;
        sh.add(x, y, z, rs() - .5, rs() - .5, rs() - .5, t * 7 + j, 0.014 + 0.01 * rs(), 0.6, rs() < 0.35 ? 0.9 : 0, Math.min(1, ph * 3) * fadeIn);
      }
      // 手臂上的細雷絲
      for (let j = 0; j < ARMS; j++) {
        const rc = RNG(seed, j, kc), rf = RNG(seed, j, k, 2), B = _rb; B.length = 0; const N = mob ? 12 : 18, r1 = 0.05 + 0.08 * rc();
        for (let m = 0; m <= N; m++) { spiral(_d, j, lerp(0.98, r1, m / N), rot + 0.25, R, j % 2 ? 0.4 : -1); B.push(_d[0], _d[1], _d[2] + 0.02); }
        const b = (0.6 + 0.8 * pre) * fadeIn * (0.75 + 0.25 * H(j, Math.floor(t * 20))) * fl;
        const PP = polyJag(rc, rf, B, mob ? 1 : 2, 0.3); rib.line(PP, 0.016 * (0.6 + 0.4 * R / RMAX), 0.007, 0.8 * b, 1.7 * b, JN);
        const i0 = Math.floor(B.length / 3 * 0.3) * 3; strike(rib, rc, rf, V3(_bs, B[i0], B[i0 + 1], B[i0 + 2]), V3(_be, B[i0] * 1.3, B[i0 + 1] * 1.3, B[i0 + 2] + (rc() - .5) * 0.3), SOpt(_o, 4, 0.3, 0.009, 0.003, 1.0 * b, 0.1, 1, 0.9, 0.4), 1);
      }
      // 外緣反向轉的符文環
      const rb = 0.85 * fadeIn * (0.85 + 0.15 * fl), rr = R * 1.04, a0 = -rot * 0.25, rev = sstep(0, 0.5, t);
      rCircle(rib, 0, 0, 0.02, rr, PXY, mob ? 40 : 64, a0, rev, 0.006, rb);
      rCircle(rib, 0, 0, 0.02, rr * 1.09, PXY, mob ? 40 : 64, -a0, rev, 0.004, rb * 0.7);
      rGlyphs(rib, 0, 0, 0.02, rr * 1.012, rr * 1.078, PXY, mob ? 12 : 22, a0, seed, rev, 0.0035, rb * 0.9);
      // 中心：只有塌縮時才亮一點
      const cg = 0.15 * pre + 0.9 * col;
      gl.add(0, 0, -FD * R * 0.7, 0.08 + 0.2 * cg, VIO[0], VIO[1], VIO[2], 0.4 * cg, 1.2 * cg);
    } else {
      // 爆開：刃片從中心往外炸、細雷絲放射
      const tb = t - T2, e = clamp(tb / (DUR - T2 + 0.02), 0, 1);
      for (let j = 0; j < NB; j++) {
        const a = H(seed, j, 6) * 6.2832, zz = (H(seed, j, 7) - 0.5) * 0.8, dx = Math.cos(a), dy = Math.sin(a), l = Math.hypot(dx, dy, zz), v = 1.2 + 1.2 * H(seed, j, 8);
        const s = (1 - Math.exp(-7 * tb)) / 7 * v * 3;
        sh.add(dx / l * s, dy / l * s, zz / l * s, dx, dy, zz, j + tb * 5, (0.1 + 0.08 * H(seed, j, 3)) * (1 - e * e), 1.8, 1.0 * (1 - e), 1);
      }
      burst(rib, seed + 9, tb, { n: qn(mob ? 8 : 16), len: 1.5, w: 0.018, dur: DUR - T2 + 0.02, mob });
      const f = Math.exp(-tb * 22); gl.add(0, 0, 0, 0.4 * (0.5 + 0.5 * f), VIO[0], VIO[1], VIO[2], 0.7 * f + 0.05, 1.8 * f);
    }
    sh.end(); rib.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update, gd ? [gd, sh, rib, gl] : [sh, rib, gl]);
}

// ================== 7. 雷隕石：纏著雷絲的黑曜石塊從斜上方砸下 ==================
// 原點＝落點（地面）。0~land 秒：一團黑曜刃片組成的石塊從 from 直線落向原點（翻滾），身上纏著細雷絲、後面拖著長長的分岔雷絲與一路灑落的灰燼；
// land 秒落地（設定 landed／呼叫 opts.onLand）：石塊碎成刃片往外往上噴、細雷絲放射、灰燼揚起、地面平貼幾道細雷絲；dur 秒結束（回傳 false）。
export function createMeteor(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, seed = opts.seed ?? 71, TL = opts.land ?? 0.38, DUR = opts.dur ?? 0.75;
  const S = opts.from ? [opts.from.x, opts.from.y, opts.from.z] : [-1.6, 6.2, 0.8];
  const BK = opts.branchK ?? 1;   // 主幹很長時（從天上劈下來），分岔、鋸齒照原本的絕對長度
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const NR = mob ? 6 : 9, NT = mob ? 14 : 34, NI = mob ? 10 : 24;
  // 地面烙印（落地後；半徑 1.2，同 1 號天雷的焦痕）：符文刻線一圈（石塊砸下時刻進地面）
  const gd = brand(seed, 1.2, 0, [0.42, 0.95, 0.4, 0.06]); obj.add(gd.mesh);
  const sh = shards(NR + NT + NI, { order: 4 }); obj.add(sh.mesh);
  const rib = ribbons(mob ? 3200 : 6400, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = glows(3, { order: 5 }); obj.add(gl.mesh);
  const SL = Math.hypot(S[0], S[1], S[2]) || 1, DX = -S[0] / SL, DY = -S[1] / SL, DZ = -S[2] / SL;   // 落下方向
  // 垂直落下方向的兩個軸
  let ux = DY, uy = -DX, uz = 0; { const l = Math.hypot(ux, uy, uz); if (l < 1e-3) { ux = 1; uy = 0; uz = 0; } else { ux /= l; uy /= l; } }
  const vx = DY * uz - DZ * uy, vy = DZ * ux - DX * uz, vz = DX * uy - DY * ux;
  const res = api(obj, update, [gd, sh, rib, gl]); res.landed = false;
  function update(t) {
    autoNear(obj, opts); sh.begin(); rib.begin(); gl.begin();
    const landed = t >= TL; if (landed && !res.landed) { res.landed = true; opts.onLand?.(); }
    const p = clamp(t / Math.max(TL, 1e-3), 0, 1), px = S[0] * (1 - p), py = S[1] * (1 - p), pz = S[2] * (1 - p);
    const k = Math.floor(t * 30), kc = Math.floor(t * 18), fl = flicker(seed, t), tr = t - TL;
    const A = landed ? 1 - sstep(0.55, 1, tr / Math.max(DUR - TL, 0.05)) : 1;
    if (landed) { const fs = Math.max(DUR * 0.75, TL + 0.4 * (DUR - TL));   // 最後 25% 淡出（落地後太短時至少留 40% 給烙印）
      setBrand(gd, 0.92 * sstep(0, 0.05, tr) * (1 - sstep(fs, DUR, t)), 1.2 * Math.exp(-tr * 7), 0.85 * sstep(0.02, 0.15, tr), 0.95 * sstep(0.02, 0.2, tr), 0.25 + 0.75 * sstep(0, 0.12, tr)); }
    else setBrand(gd, 0, 0, 0, 0);
    if (!landed) {
      // 黑曜石塊（刃片朝後、整團翻滾）
      const tum = t * 5;
      for (let i = 0; i < NR; i++) {
        const r = RNG(seed, 40 + i), d = unitTo(r, _d), ca = Math.cos(tum + i), sa = Math.sin(tum + i);
        const ox = (ux * d[0] + vx * d[1]) * 0.1, oy = (uy * d[0] + vy * d[1]) * 0.1, oz = (uz * d[0] + vz * d[1]) * 0.1 + 0, of = d[2] * 0.06;
        const rx = ox * ca + (ux * d[1] - vx * d[0]) * 0.1 * sa, ry = oy * ca + (uy * d[1] - vy * d[0]) * 0.1 * sa, rz = oz * ca + (uz * d[1] - vz * d[0]) * 0.1 * sa;
        const size = i === 0 ? 0.26 : 0.15 + 0.08 * r(), el = i === 0 ? 1.3 : 1.3 + 0.8 * r();
        sh.add(px + rx + DX * of, py + ry + DY * of, pz + rz + DZ * of, -DX + rx * 4, -DY + ry * 4, -DZ + rz * 4, tum * 0.7 + r() * 6.28, size, el, 0.45 + 0.4 * fl, 1);
      }
      // 纏在石塊上的細雷絲
      for (let i = 0; i < qn(mob ? 3 : 7); i++) {
        const rc = RNG(seed, 100 + i, kc), rf = RNG(seed, 100 + i, k), d = unitTo(rc, _d), L = 0.25 + 0.4 * rc();
        strike(rib, rc, rf, V3(_bs, px + DX * 0.08 + d[0] * 0.06, py + DY * 0.08 + d[1] * 0.06, pz + DZ * 0.08 + d[2] * 0.06),
          V3(_be, px - DX * L + d[0] * 0.25, py - DY * L + d[1] * 0.25, pz - DZ * L + d[2] * 0.25), SOpt(_o, mob ? 4 : 5, 0.4, 0.011, 0.003, 1.8 * fl, 0.3 * fl, mob ? 1 : 2, 1.1, 0.45), mob ? 1 : 2);
      }
      // 後面拖的長雷絲
      const Lt = Math.min(SL * p, 2.6);
      for (let i = 0; i < (mob ? 2 : 3); i++) {
        const rc = RNG(seed, 200 + i, kc >> 1), rf = RNG(seed, 200 + i, k), jx = (rc() - .5) * 0.5, jy = (rc() - .5) * 0.5;
        strike(rib, rc, rf, V3(_bs, px, py, pz), V3(_be, px - DX * Lt + (ux * jx + vx * jy), py - DY * Lt + (uy * jx + vy * jy), pz - DZ * Lt + (uz * jx + vz * jy)),
          SOpt(_o, mob ? 5 : 6, 0.2 * Math.max(0.5, BK), i ? 0.008 : 0.016, 0.002, 1.9 * fl, 0.05, mob ? 1 : 3, 0.8, 0.3 * BK, 1, false, 2, 0.6), 1);
      }
      gl.add(px, py, pz, 0.05 * (0.9 + 0.2 * fl), VIO[0], VIO[1], VIO[2], 0.6, 1.4 * fl);
      gl.add(px, py, pz, 0.3, VIO[0] * 0.35, VIO[1] * 0.35, VIO[2] * 0.35, 0.12, 0);
    } else {
      // 落地：石塊碎成刃片往外往上噴
      for (let i = 0; i < NR; i++) {
        const r = RNG(seed, 40 + i), d = unitTo(r, _d); d[1] = Math.abs(d[1]) * 0.8 + 0.5; const l = Math.hypot(d[0], d[1], d[2]), v = 0.9 + 0.8 * r();
        const s = (1 - Math.exp(-6 * tr)) / 6 * v * 3; let y = d[1] / l * s - 1.6 * tr * tr; const size = (i === 0 ? 0.16 : 0.1 + 0.07 * r()) * (1 - sstep(0.5, 1, tr / Math.max(DUR - TL, 0.05)));
        if (y < 0.02) y = 0.02;
        sh.add(d[0] / l * s, y, d[2] / l * s, d[0], d[1], d[2], r() * 6.28 + tr * 8, size, 1.5 + 0.8 * r(), Math.exp(-tr * 5) + 0.1, 1);
      }
      ash(sh, seed + 2, tr, qn(NI), 1.8, Math.max(0.3, DUR - TL), 0.9, 1, 1.0);
      burst(rib, seed + 3, tr, { n: qn(mob ? 5 : 11), len: 1.0, w: 0.016, dur: Math.max(0.2, DUR - TL), mob, up: true });
      for (let j = 0; j < qn(mob ? 3 : 6); j++) {
        const r2 = RNG(seed, 80 + j, Math.floor(t * 12)), f2 = RNG(seed, 90 + j, k), a = (j + r2()) / (mob ? 3 : 6) * 6.28, L = 0.5 + 0.5 * r2();
        strike(rib, r2, f2, V3(_bs, 0, 0.03, 0), V3(_be, Math.cos(a) * L, 0.03, Math.sin(a) * L), SOpt(_o, 4, 0.3, 0.012, 0.004, 1.4 * A * fl, 0.2 * A, 1, 0.9, 0.35, 1, true), 1);
      }
      const f = Math.exp(-tr * 20);
      gl.add(0, 0.12, 0, 0.4 * (0.5 + 0.5 * f), VIO[0], VIO[1], VIO[2], 0.6 * f + 0.05 * A, 1.8 * f);
    }
    // 一路灑落的灰燼（從石塊經過的地方留下，慢慢飄散）
    for (let j = 0; j < qn(NT); j++) {
      const r = RNG(seed, 600 + j), ts = (j + 0.5) / NT * TL, age = t - ts, life = 0.35 + 0.3 * r(); if (age < 0 || age > life) continue;
      const q = 1 - ts / Math.max(TL, 1e-3), f = 1 - age / life, jx = (r() - .5) * 0.25, jy = (r() - .5) * 0.25;
      const x = S[0] * q + ux * jx + vx * jy + (r() - .5) * age * 0.6, y = S[1] * q + uy * jx + vy * jy - age * 0.3, z = S[2] * q + uz * jx + vz * jy + (r() - .5) * age * 0.6;
      sh.add(x, y, z, r() - .5, r() - .5, r() - .5, age * 9 + j, (0.014 + 0.014 * r()) * (0.5 + 0.5 * f), 0.6, r() < 0.35 ? 0.9 * f : 0, f * 2 * A);
    }
    sh.end(); rib.end(); gl.end();
    return t < DUR;
  }
  return res;
}
