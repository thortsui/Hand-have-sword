import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { PALS } from '../fxpalette.js'; const EL2 = PALS.fx2;   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js 的 PALS.fx2（快速版特效選這個風格時也讀同一張），數值跟原本寫死的一樣
import * as FIRE from './fire.js';
import * as ICE from './ice.js';
import * as THUNDER from './thunder.js';
import * as WIND from './wind.js';
import * as EARTH from './earth.js';
// 2 號（暗黑符文版）雙元素融合爆發（8 種）＋二合一元素物件（V0.3.1，概念圖 assets/concept/fx-v1/fx2-06-fusion.jpg）。
// 風格：俐落硬邊的黑曜刃／冰刃（instanced 硬邊多面體，刃緣一條細亮線）、灰燼與餘燼、細亮的光絲（閃電、餘燼、霜屑都是細芯＋窄元素色＋墨色描邊）、
//   精準的符文幾何線（法陣、符文環），發光克制、輪廓清楚；蒸氣／灰燼雲量少、邊緣切硬。地上的法陣是浮在地面上方的物件，不改地表。
// 基礎建設（物件池、品質係數 __fxq、Ribbons／Glows／Puffs／Solids）沿用 classic；動畫一律由（時間＋種子）決定，不用 Math.random。
// 座標：空中爆發（蒸氣、電漿、冰晶雷暴、磁暴岩、巨岩爆）中心在原點；地面類（熔岩、冰岩崩、暴風雪）原點＝地面中心、+y 往上。
// 遊戲可呼叫 setCamera(cam)（雲團排序用）與 setViewportHeight(px)（細光絲最小寬度用）。

// ---------------- 共用：亂數與小工具 ----------------
function mul(a) { return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
function RNG(...k) { let h = 2166136261; for (const x of k) { h = Math.imul(h ^ (Math.floor(x) | 0), 16777619); h ^= h >>> 13; h = Math.imul(h, 0x5bd1e995); } return mul(h); }
const H = (...k) => RNG(...k)();
const clamp = (x, a, b) => x < a ? a : x > b ? b : x;
const lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
function unit(r) { const z = r() * 2 - 1, a = r() * 6.2832, s = Math.sqrt(1 - z * z); return [Math.cos(a) * s, z, Math.sin(a) * s]; }
function norm(v) { const l = Math.hypot(v[0], v[1], v[2]) || 1e-6; return [v[0] / l, v[1] / l, v[2] / l]; }
const easeOut = (x, p = 3) => 1 - Math.pow(1 - clamp(x, 0, 1), p);

let CAM = null;
export function setCamera(cam) { CAM = cam; }
const VH = { value: 720 };
export function setViewportHeight(h) { VH.value = h; }

const SPARK_P = [0, 0, 0, 0, 0, 0];
// 中點位移 3D 鋸齒折線。效能：寫進預先配置好的暫存陣列（每個 slot 兩塊，輪流當來源／目的），不再每道閃電、每一層都配置新陣列；
//   亂數取用的順序、算式都跟以前一樣 → 形狀完全一樣。回傳暫存陣列（下次用同一個 slot 會被蓋掉），點數在 jagN
const JAG = []; let jagN = 0;
function jagS(slot, rc, rf, ax, ay, az, bx, by, bz, levels, rough, fine = 2, flat = false, fall = 0.56) {
  const need = ((1 << levels) + 1) * 3; let S = JAG[slot];
  if (!S || S[0].length < need) S = JAG[slot] = [new Float64Array(need), new Float64Array(need)];
  let P = S[0], Q = S[1], n = 2, r = rough; P[0] = ax; P[1] = ay; P[2] = az; P[3] = bx; P[4] = by; P[5] = bz;
  for (let L = 0; L < levels; L++) {
    const rng = L >= levels - fine ? rf : rc; let o = 0;
    for (let i = 0; i < n - 1; i++) {
      const x0 = P[i * 3], y0 = P[i * 3 + 1], z0 = P[i * 3 + 2], x1 = P[i * 3 + 3], y1 = P[i * 3 + 4], z1 = P[i * 3 + 5];
      let dx = x1 - x0, dy = y1 - y0, dz = z1 - z0; const len = Math.hypot(dx, dy, dz) || 1e-6; dx /= len; dy /= len; dz /= len;
      let rx = rng() * 2 - 1, ry = flat ? 0 : rng() * 2 - 1, rz = rng() * 2 - 1; if (flat) rng();
      const d = rx * dx + ry * dy + rz * dz; rx -= d * dx; ry -= d * dy; rz -= d * dz;
      const s = len * r; Q[o] = x0; Q[o + 1] = y0; Q[o + 2] = z0; Q[o + 3] = (x0 + x1) / 2 + rx * s; Q[o + 4] = (y0 + y1) / 2 + ry * s; Q[o + 5] = (z0 + z1) / 2 + rz * s; o += 6;
    }
    Q[o] = P[n * 3 - 3]; Q[o + 1] = P[n * 3 - 2]; Q[o + 2] = P[n * 3 - 1]; n = n * 2 - 1; const T = P; P = Q; Q = T; r *= fall;
  }
  jagN = n; return P;
}
// 會分岔的閃電。o: lv ro fi w0 w1 b0 b1 br sp bl grow
function strike(rib, rc, rf, a, b, o, depth) { strikeS(rib, rc, rf, a[0], a[1], a[2], b[0], b[1], b[2], o.lv, o.ro, o.fi ?? 2, !!o.flat, o.fa ?? 0.56, o.w0, o.w1, o.b0, o.b1, o.br, o.sp, o.bl, o.grow ?? 1, depth); }
// 效能：參數直接傳數字（以前每條分岔都複製一份設定物件、好幾個小陣列）；折線放暫存陣列（每一層分岔用自己的 slot：主幹的點在分岔算完之後還要用）
function strikeS(rib, rc, rf, ax, ay, az, bx, by, bz, lv, ro, fi, flat, fa, w0, w1, b0, b1, br, sp, bl, g, depth) {
  const P = jagS(depth, rc, rf, ax, ay, az, bx, by, bz, lv, ro, fi, flat, fa), n = jagN; const cut = g >= 1 ? n : Math.floor((n - 1) * g) + 1;
  if (cut >= 2) { const f = (cut - 1) / (n - 1); rib.line(P, w0, lerp(w0, w1, f), b0, lerp(b0, b1, f), cut < n ? cut : n); }
  if (depth > 0 && br > 0) {
    let dx = bx - ax, dy = by - ay, dz = bz - az; const L = Math.hypot(dx, dy, dz), l0 = L || 1e-6; dx /= l0; dy /= l0; dz /= l0;
    const nb = br * 0.5, nbr = Math.floor(nb) + (rc() < nb % 1 ? 1 : 0);   // 分支減半（以前太多分岔，像一團麵條）
    for (let k = 0; k < nbr; k++) {
      const f = 0.12 + 0.68 * rc(), i = Math.floor(f * (n - 1)); const z = rc() * 2 - 1, an = rc() * 6.2832, q = Math.sqrt(1 - z * z);
      let ex = dx + Math.cos(an) * q * sp, ey = dy + z * sp, ez = dz + Math.sin(an) * q * sp; const el = Math.hypot(ex, ey, ez) || 1e-6; ex /= el; ey /= el; ez /= el;
      const len = L * bl * (0.5 + 0.7 * rc());
      const sx = P[i * 3], sy = P[i * 3 + 1], sz = P[i * 3 + 2], u = i / (n - 1);
      strikeS(rib, rc, rf, sx, sy, sz, sx + ex * len, sy + ey * len, sz + ez * len, Math.max(2, lv - 1), Math.max(ro, 0.28), fi, flat, 0.6, lerp(w0, w1, u) * 0.62, w1 * 0.5, lerp(b0, b1, u) * 0.85, b1 * 0.4, Math.max(1, br - 1), sp, bl, g >= 1 ? 1 : clamp((g - f) / Math.max(0.05, 1 - f) * 1.3, 0, 1), depth - 1);
    }
  }
}

// ---------------- 共用：材質 ----------------
const PM = { transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
const NOISE = `float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
 return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
float h21(vec2 p){ p=fract(p*vec2(123.34,456.21)); p+=dot(p,p+45.32); return fract(p.x*p.y); }
float n2(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f); return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y); }`;

// ── 效能：品質係數。主程式每格把目前的品質寫在 globalThis.__fxq（1＝全品質，慢的時候往下降到約 0.4；沒設定＝1）──
//   雲團、火焰外殼的雜訊層數本來就是 uniform（uOct）；再加一個全模組共用的權重 uQw（1＝全算；品質 0.8 → 0.45 時後面的層慢慢淡成平均值，最後只剩 1 層），
//   雲團的假法線細節也跟著淡掉；uQw2＝火焰細絲「扭曲」的權重（品質 0.6 → 0.4 才淡掉）。每個特效 update 時改數值，不用 define → 不會重編著色器
const fxq = () => { const q = globalThis.__fxq; return typeof q === 'number' && q > 0 ? Math.min(1, q) : 1; };
const QF = { uQw: { value: 1, _q: true }, uQw2: { value: 1, _q: true } }; let _q0 = 1;
function syncQ() { const q = fxq(); if (q === _q0) return; _q0 = q; QF.uQw.value = clamp((q - 0.45) / 0.35, 0, 1); QF.uQw2.value = clamp((q - 0.4) / 0.2, 0, 1); }
// ── 效能：物件池。每個零件（閃電帶、光暈、雲團、實體、單一網格）播完不釋放，收進池子；下次要同一種（同大小、同模式）直接拿出來，
//   把所有 uniform、renderOrder、位置、模板設定、數量都重設成新的值再用 → 施放那一格不用重新配置大陣列、建材質、上傳頂點
//   · 著色器被主程式改過的（怪物招式的 enemyTone）不回收；每種最多留 POOL_MAX 個
//   · 池子滿了要丟掉的：只釋放它專屬的幾何，材質不呼叫 dispose()（用過的材質身上掛著好幾種場景狀態的著色器，一釋放就全部被刪、下次會重編）
//   · 「這一格沒東西 → 整個不畫」只用在重用的零件：新建的那一次（first）照舊每格都畫，跟以前一樣第一格就把著色器用過一遍
const POOL = new Map(), POOL_MAX = 8; let MADE = [];
function poolTake(key) { const a = POOL.get(key); return a && a.length ? a.pop() : null; }
function poolFree(c) {
  if (c._in) return; c._in = true; c.mesh.removeFromParent();
  let a = POOL.get(c.key); if (!a) POOL.set(c.key, a = []);
  if (a.length < POOL_MAX && c.mat.fragmentShader === c._fs && !(c.mat.userData && c.mat.userData.enT)) a.push(c); else c.kill();
}
// 從池子拿出來：網格物件（Mesh）換一個新的（幾何、材質、陣列照用）。three 在 renderOrder、深度都一樣時照物件的建立順序畫 →
//   用新的網格，同一個特效裡各零件的先後順序才會跟「每次新建」時一樣（以前的位置、renderOrder、看不看得見也就不用重設）；材質的模板設定重設（手上的球會被主程式設模板）
function reuse(c) {
  const t = c.mat, old = c.mesh; c._in = false; c.first = false;
  if (old.isInstancedMesh) { c.mesh = new THREE.InstancedMesh(old.geometry, t, 0); c.mesh.instanceMatrix = old.instanceMatrix; c.mesh.count = 0; } else c.mesh = new THREE.Mesh(old.geometry, t);
  c.mesh.frustumCulled = old.frustumCulled;
  t.stencilWrite = false; t.stencilRef = 0; t.stencilFunc = THREE.AlwaysStencilFunc; t.stencilFail = t.stencilZFail = t.stencilZPass = THREE.KeepStencilOp;
}
// 共用幾何：內容固定的網格整個模組只建一份（標 userData.shared → 任何特效的 dispose 都不會釋放它）
const GEOS = new Map();
function geoOf(key, make) { let g = GEOS.get(key); if (g) return g; g = make(); if (GEOS.size < 48) { g.userData.shared = true; GEOS.set(key, g); } return g; }
// 單一網格的零件（火焰外殼、熔岩柱、雪牆）：材質進池子，重用時 uniform 重設回預設值。幾何不是共用的（快取滿了）就不進池子，照舊由 dispose 釋放
function meshPart(key, geo, order, makeMat) {
  let c = geo.userData.shared ? poolTake(key) : null;
  if (c) { reuse(c); c.mesh.geometry = geo; const d = c.def, u = c.mat.uniforms; for (const k in d) { if (typeof d[k] === 'number') u[k].value = d[k]; else u[k].value.copy(d[k]); } }
  else {
    const mat = makeMat(), mesh = new THREE.Mesh(geo, mat), def = {}; for (const k in mat.uniforms) { const x = mat.uniforms[k]; if (!x._q) def[k] = typeof x.value === 'number' ? x.value : x.value.clone(); }
    c = { key, mesh, mat, def, _fs: mat.fragmentShader, _in: false, first: true, kill() { }, free() { poolFree(c); } };
    if (!geo.userData.shared) { mesh.renderOrder = order; return c; }
  }
  c.mesh.renderOrder = order; MADE.push(c); return c;
}
const SPH_ALL = {};
// 帶狀閃電／火花（3D 路徑，寬度朝鏡頭展開）
// uWK＝寬度倍率、uMinPx＝最細幾像素（半寬）、uNear＝離鏡頭這段距離內淡出（公尺，y=0 關）、uFace＝只畫朝向鏡頭那半邊（貼在球面上的裂紋用）
const RIB_VS = `attribute vec3 tang; attribute vec4 aw; uniform float uVH; uniform float uWK; uniform float uMinPx; uniform vec2 uNear; uniform float uFace;
varying float vS; varying float vB; varying float vK; varying float vU;
void main(){ vec4 mv=modelViewMatrix*vec4(position,1.); vec3 tv=(modelViewMatrix*vec4(tang,0.)).xyz; bool orth=projectionMatrix[2][3]==0.;
 vec3 e=orth?vec3(0.,0.,1.):normalize(-mv.xyz); vec3 sd=cross(tv,e); float l=length(sd);
 sd = l>1e-7 ? sd/l : vec3(1.,0.,0.); float sc=length(modelViewMatrix[0].xyz);
 vec4 c0=projectionMatrix*mv; float px=2.*c0.w/(projectionMatrix[1][1]*uVH);
 float hw=aw.y*sc*uWK, hm=max(hw,px*uMinPx);
 float fb=1.;
 if(uNear.y>0.&&!orth) fb*=smoothstep(uNear.x,uNear.y,-mv.z);
 if(uFace>0.){ vec3 cv=(modelViewMatrix*vec4(0.,0.,0.,1.)).xyz; fb*=smoothstep(.02,.35,dot(normalize(mv.xyz-cv),e)); }
 mv.xyz+=sd*aw.x*hm; gl_Position=projectionMatrix*mv; vS=aw.x; vK=hw/hm; vB=aw.z*mix(.6,1.,vK)*fb; vU=aw.w; }`;
// MODE 0：原本的（火花、火舌、熔岩拖尾）；1：閃電（細白芯＋很窄的元素色外緣，不會像粉色麵條）；2：風雪帶（橫向高斯漸淡、沒有硬邊，沿長度有細絲紋）
const RIB_FS = `uniform vec3 uCore; uniform vec3 uHalo; uniform vec3 uInk; uniform float uInkA; uniform float uCoreW; uniform float uHaloA; uniform float uStreak; varying float vS; varying float vB; varying float vK; varying float vU; ${NOISE}
void main(){ float d=abs(vS); float b=clamp(vB,0.,4.); vec3 c; float a;
#if MODE==1
 // 跟 thunder.js 的 RIB_FS2 同一套：細絲白芯＋窄的元素色光＋最外圈一般混色的深色描邊（亮背景也看得到），變暗時芯轉成元素色
 b=clamp(vB,0.,3.); float bm=min(b,1.);
 float cw=mix(.6,max(uCoreW,.3),smoothstep(.25,1.,vK)); float core=uCoreW>0.?smoothstep(cw,cw*.25,d):0.;
 float h=exp(-d*d*6.)*(1.-d*d); float ink=smoothstep(cw*.8,cw*1.8,d)*smoothstep(1.,.75,d)*mix(.35,1.,smoothstep(.2,.8,vK));
 vec3 cc=mix(uHalo,uCore,.85*smoothstep(.12,.75,b))*core*(.8+.35*min(b,1.6))*bm;
 vec3 hc=uHalo*h*(.5+.3*min(b,2.))*bm;   // 2 號：亮度 < 1 時芯也跟著變暗（以前只有不透明度變小、顏色照加 → 淡出的線還是很亮）
 float aI=ink*uInkA*sqrt(bm)*(1.-.5*h), aH=h*uHaloA*1.4*bm;
 a=clamp(core*bm+aH*(1.-core)+aI,0.,1.);
 c=cc+hc*(1.-core)+uInk*aI;
#elif MODE==2
 float prof=max(exp(-d*d*3.4)-.034,0.)/.966;
 float st=uStreak>0.?.35+.65*smoothstep(.25,.75,n2(vec2(vU*uStreak,vS*1.7+3.1))):1.;
 float line=uCoreW>0.?smoothstep(uCoreW,uCoreW*.3,d)*st:0.;
 c=(mix(uHalo,uCore,prof)*prof*st*.85+uCore*line*.55)*b;
 a=clamp((prof*st*uHaloA+line*.35)*min(b,1.2),0.,1.);
#else
 // 橫切面漸層：中心白熱 → 中段亮色 → 邊緣飽和的元素色（紫／橘），一眼看得出「中間白、邊邊有顏色」
 float cw=mix(.85,max(uCoreW,.5),smoothstep(.25,1.,vK)); float core=uCoreW>0.?smoothstep(cw,cw*.55,d):0.;
 float mid=smoothstep(1.,.3,d), h=pow(max(1.-d*d,0.),1.5);
 c=(uHalo*(h*.75+mid*.55)+mix(uHalo,uCore,.5)*mid*core*.4+uCore*core*1.1)*b;
 a=clamp((core+(h*.6+mid*.5)*uHaloA*1.5)*min(b,1.2),0.,1.);
#endif
 gl_FragColor=vec4(c,a); }`;
class Ribbons {
  // o.mode：0 一般、1 閃電（bolt）、2 風雪帶（soft）；o.wk 寬度倍率；o.minPx 最細半寬像素；o.near [淡出起點, 終點]（公尺）；o.face 只畫朝鏡頭那面；o.streak 沿長度細絲紋密度
  static get(maxV, o = {}) { const mode = o.mode ?? 0, key = 'R' + mode + '|' + maxV; let c = poolTake(key); if (c) reuse(c); else { c = new Ribbons(maxV, mode); c.key = key; } c.init(o); MADE.push(c); return c; }
  constructor(maxV, mode) {
    this.maxV = maxV; this.mode = mode; const g = this.geo = new THREE.BufferGeometry();
    this.pos = new Float32Array(maxV * 3); this.tan = new Float32Array(maxV * 3); this.aw = new Float32Array(maxV * 4); this.idx = new Uint16Array(maxV * 3);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(D)); g.setAttribute('tang', new THREE.BufferAttribute(this.tan, 3).setUsage(D));
    g.setAttribute('aw', new THREE.BufferAttribute(this.aw, 4).setUsage(D)); g.setIndex(new THREE.BufferAttribute(this.idx, 1).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uCore: { value: new THREE.Color() }, uHalo: { value: new THREE.Color() }, uCoreW: { value: 0 }, uInk: { value: new THREE.Color() }, uInkA: { value: 0 }, uHaloA: { value: 0 }, uVH: VH,
      uWK: { value: 1 }, uMinPx: { value: 1 }, uNear: { value: new THREE.Vector2() }, uFace: { value: 0 }, uStreak: { value: 0 } },
      defines: { MODE: mode }, vertexShader: RIB_VS, fragmentShader: RIB_FS, ...PM, depthTest: false, side: THREE.DoubleSide });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this._fs = this.mat.fragmentShader; this._in = false; this.first = true;
  }
  // 每次使用（新建或從池子拿出來）都把所有設定重設一遍
  init(o) {
    const u = this.mat.uniforms, mode = this.mode, nr = o.near ?? [0, 0];
    u.uCore.value.set(o.core ?? 0xfbf6ff); u.uHalo.value.set(o.halo ?? 0x9a5cff); u.uCoreW.value = o.coreW ?? 0.3; u.uInk.value.set(o.ink ?? 0x45159e); u.uInkA.value = o.inkA ?? 0.42; u.uHaloA.value = o.haloA ?? 0.55;
    u.uWK.value = o.wk ?? (mode === 1 ? 1.15 : 1.6); u.uMinPx.value = o.minPx ?? (mode === 1 ? 2.2 : 3); u.uNear.value.set(nr[0], nr[1]); u.uFace.value = o.face ? 1 : 0; u.uStreak.value = o.streak ?? 0;
    this.mat.depthTest = o.depthTest ?? false; this.mesh.renderOrder = o.order ?? 3; this.n = 0; this.ni = 0; this.geo.setDrawRange(0, 0);
  }
  free() { poolFree(this); }
  kill() { this.geo.dispose(); }
  begin() { this.n = 0; this.ni = 0; }
  // np：只用 P 的前 np 個點（不給＝全部）
  line(P, w0, w1, b0, b1, np = P.length / 3) {
    if (np < 2 || this.n + np * 2 > this.maxV) return;
    const { pos, tan, aw, idx } = this; let v = this.n;
    for (let i = 0; i < np; i++) {
      const u = i / (np - 1), a = Math.max(0, i - 1), c = Math.min(np - 1, i + 1);
      const tx = P[c * 3] - P[a * 3], ty = P[c * 3 + 1] - P[a * 3 + 1], tz = P[c * 3 + 2] - P[a * 3 + 2], w = lerp(w0, w1, u), b = lerp(b0, b1, u);
      for (let s = 0; s < 2; s++) {
        pos[v * 3] = P[i * 3]; pos[v * 3 + 1] = P[i * 3 + 1]; pos[v * 3 + 2] = P[i * 3 + 2]; tan[v * 3] = tx; tan[v * 3 + 1] = ty; tan[v * 3 + 2] = tz;
        aw[v * 4] = s ? 1 : -1; aw[v * 4 + 1] = w; aw[v * 4 + 2] = b; aw[v * 4 + 3] = u; v++;
      }
      if (i < np - 1) { const o = v - 2, n = this.ni; idx[n] = o; idx[n + 1] = o + 1; idx[n + 2] = o + 2; idx[n + 3] = o + 2; idx[n + 4] = o + 1; idx[n + 5] = o + 3; this.ni = n + 6; }   // 效能：直接寫，不每段配置一個小陣列
    }
    this.n = v;
  }
  // 沿曲線寬度與亮度各點不同（風／雪的帶子用）
  curve(P, W, B) {
    const np = P.length / 3; if (np < 2 || this.n + np * 2 > this.maxV) return;
    const { pos, tan, aw, idx } = this; let v = this.n;
    for (let i = 0; i < np; i++) {
      const a = Math.max(0, i - 1), c = Math.min(np - 1, i + 1);
      for (let s = 0; s < 2; s++) {
        pos[v * 3] = P[i * 3]; pos[v * 3 + 1] = P[i * 3 + 1]; pos[v * 3 + 2] = P[i * 3 + 2];
        tan[v * 3] = P[c * 3] - P[a * 3]; tan[v * 3 + 1] = P[c * 3 + 1] - P[a * 3 + 1]; tan[v * 3 + 2] = P[c * 3 + 2] - P[a * 3 + 2];
        aw[v * 4] = s ? 1 : -1; aw[v * 4 + 1] = W[i]; aw[v * 4 + 2] = B[i]; aw[v * 4 + 3] = i / (np - 1); v++;
      }
      if (i < np - 1) { const o = v - 2, n = this.ni; idx[n] = o; idx[n + 1] = o + 1; idx[n + 2] = o + 2; idx[n + 3] = o + 2; idx[n + 4] = o + 1; idx[n + 5] = o + 3; this.ni = n + 6; }   // 效能：直接寫，不每段配置一個小陣列
    }
    this.n = v;
  }
  spark(x, y, z, vx, vy, vz, len, w, b) { const P = SPARK_P; P[0] = x; P[1] = y; P[2] = z; P[3] = x - vx * len; P[4] = y - vy * len; P[5] = z - vz * len; this.line(P, w, w * 0.5, b, b * 0.2); }   // 效能：共用一個暫存陣列（line 不會留著它）
  // 效能：只上傳這一格真的有寫的那一段（以前每格整塊頂點＋索引都重傳，電漿爆的兩條帶子一格就傳將近 1 MB）；這一格沒東西就整個不畫
  end() {
    const g = this.geo, A = g.attributes, n = this.n, ni = this.ni; g.setDrawRange(0, ni); this.mesh.visible = ni > 0 || this.first; if (!ni) return;
    A.position.clearUpdateRanges(); A.position.addUpdateRange(0, n * 3); A.position.needsUpdate = true; A.tang.clearUpdateRanges(); A.tang.addUpdateRange(0, n * 3); A.tang.needsUpdate = true;
    A.aw.clearUpdateRanges(); A.aw.addUpdateRange(0, n * 4); A.aw.needsUpdate = true; g.index.clearUpdateRanges(); g.index.addUpdateRange(0, ni); g.index.needsUpdate = true;
  }
}

// 光暈點（billboard）
const GL_VS = `attribute vec3 iPos; attribute vec4 iCol; attribute vec2 iSK; varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ vec4 mv=modelViewMatrix*vec4(iPos,1.); float sc=length(modelViewMatrix[0].xyz); mv.xy+=position.xy*iSK.x*sc;
 vec4 m3=mv; m3.z+=position.z*iSK.x*sc; gl_Position=projectionMatrix*m3; vUv=position.xy; vC=iCol; vK=iSK.y; }`;
const GL_FS = `uniform vec3 uHot; varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ float r2=dot(vUv,vUv); if(r2>1.) discard; float g=(exp(-r2*3.2)-.0408)/.9592; g=g*(.35+.65*g);
 float k=exp(-r2*26.)*vK; vec3 c=vC.rgb*g+uHot*k; c=c*1.35/(1.+max(c.r,max(c.g,c.b)));   // 色調壓縮（跟 thunder.js GL_FS2 一樣），白芯不會整片死白
 float a=clamp(g*vC.a+k*.9,0.,1.); gl_FragColor=vec4(c,a); }`;
// 立體球的細分：桌機 3 層（320 面）；手機 1 層（80 面，三角形數跟 lowpoly 的平面貼片差不多）
const SPH_DET = (typeof location !== 'undefined' && /[?&]mobile(&|$)/.test(location.search)) || (typeof navigator !== 'undefined' && /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent)) ? 1 : 3;
// 效能：光暈／雲團用的球只細分一次，每個零件複製它的頂點（以前每建一個零件就重新細分一顆 320 面的球）；零件的幾何會被釋放，所以用複製的、不共用
function sphBase() { return SPH_ALL.g || (SPH_ALL.g = new THREE.IcosahedronGeometry(1, SPH_DET)); }
class Glows {
  static get(max, o = {}) { const key = 'G' + max; let c = poolTake(key); if (c) reuse(c); else { c = new Glows(max); c.key = key; } c.init(o); MADE.push(c); return c; }
  constructor(max) {
    const g = this.geo = new THREE.InstancedBufferGeometry(); const q = sphBase();   /* V0.1.28 classic：立體（320 面球，朝鏡頭那一半畫出來、有前後深度），不是平面貼片 */
    g.index = q.index ? q.index.clone() : null; g.setAttribute('position', q.attributes.position.clone());
    this.p = new Float32Array(max * 3); this.c = new Float32Array(max * 4); this.s = new Float32Array(max * 2); this.max = max;
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iCol', new THREE.InstancedBufferAttribute(this.c, 4).setUsage(D)); g.setAttribute('iSK', new THREE.InstancedBufferAttribute(this.s, 2).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uHot: { value: new THREE.Color() } }, vertexShader: GL_VS, fragmentShader: GL_FS, ...PM, depthTest: false });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this._fs = this.mat.fragmentShader; this._in = false; this.first = true;
  }
  init(o) { this.mat.uniforms.uHot.value.set(o.hot ?? 0xfffaf2); this.mesh.renderOrder = o.order ?? 4; this.n = 0; this.geo.instanceCount = 0; }
  free() { poolFree(this); }
  kill() { this.geo.dispose(); }
  begin() { this.n = 0; }
  add(x, y, z, size, r, g, b, a, core = 0) {
    if (this.n >= this.max || size <= 0 || a <= 0.002 && core <= 0.002) return; const i = this.n++;
    this.p[i * 3] = x; this.p[i * 3 + 1] = y; this.p[i * 3 + 2] = z; this.c[i * 4] = r; this.c[i * 4 + 1] = g; this.c[i * 4 + 2] = b; this.c[i * 4 + 3] = a; this.s[i * 2] = size; this.s[i * 2 + 1] = core;
  }
  end() { const A = this.geo.attributes; this.geo.instanceCount = this.n; this.mesh.visible = this.n > 0 || this.first; A.iPos.needsUpdate = true; A.iCol.needsUpdate = true; A.iSK.needsUpdate = true; }   // 效能：這一格一顆都沒有就整個不畫
}

// 體積雲團（蒸氣、塵土、煙）：3D 空間裡的一團團軟雲，每團程序雜訊邊緣＋假體積打光（光從世界上方來，任何角度都對），
// 依鏡頭距離由遠到近排序（premultiplied 疊加），亮背景上靠陰影面與不透明度看得清楚。
const PF_VS = `attribute vec3 iPos; attribute vec4 iCol; attribute vec4 iEm; attribute vec4 iS; uniform vec3 uLight; uniform vec2 uNear;
varying vec2 vUv; varying vec4 vC; varying vec4 vE; varying vec4 vS; varying vec3 vL;
void main(){ vec4 mv=modelViewMatrix*vec4(iPos,1.); float sc=length(modelViewMatrix[0].xyz);
 float c=cos(iS.z), s=sin(iS.z); mv.xy+=mat2(c,s,-s,c)*position.xy*iS.x*sc; vec4 m3=mv; m3.z+=position.z*iS.x*sc; gl_Position=projectionMatrix*m3;
 vUv=position.xy; vC=iCol; if(uNear.y>0.&&projectionMatrix[2][3]!=0.) vC.a*=smoothstep(uNear.x,uNear.y,-mv.z); vE=iEm; vS=iS; vec3 l=normalize((viewMatrix*vec4(uLight,0.)).xyz); l.xy=mat2(c,-s,s,c)*l.xy; vL=l; }`;
const PF_FS = `uniform float uOct; uniform float uQw; uniform float uT; uniform vec3 uShade; uniform float uSoft; uniform float uPost; varying vec2 vUv; varying vec4 vC; varying vec4 vE; varying vec4 vS; varying vec3 vL; ${NOISE}
void main(){ vec2 u=vUv; float r=length(u); if(r>1.||vC.a<=0.) discard;   // 效能：不透明度是 0（近鏡頭淡出）→ 不算雜訊（結果一樣）
 vec2 q=u*1.25+vS.y*17.3; float n=0.,a=.5,tot=0.; float act=1.+(uOct-1.)*uQw;   // 效能：實際算幾層（全品質＝uOct，跟原本完全一樣；降品質時最後一層的比重慢慢降到 0 再整層不算。除以總比重 → 平均濃度不變，只是較粗）
 for(int i=0;i<4;i++){ if(float(i)>=act) break; float wk=min(act-float(i),1.); n+=a*wk*n2(q+vec2(uT*.12*float(i+1),-uT*.07)); tot+=a*wk; q=q*2.07+vec2(3.1,1.7); a*=.52; } n/=tot;
 float rr=r+(n-.5)*1.1*vS.w;
 float d=mix(smoothstep(1.,uSoft,rr)*smoothstep(1.,.72,r), smoothstep(1.,.87,rr)*smoothstep(1.,.93,r), uPost);   // V0.1.27（B §1-S6）：低多邊形雲團＝邊緣切硬（不是高斯圓斑）
 if(d<=0.) discard;   // 效能：雲團邊緣外面（濃度 0 → 顏色、自發光都是 0）→ 不算下面的假法線（結果一樣）
 vec2 g=vec2(0.);
 if(uQw>0.){ vec2 qq=u*2.6+vS.y*5.+vec2(0.,-uT*.1); float c0=n2(qq), cx=n2(qq+vec2(.2,0.)), cy=n2(qq+vec2(0.,.2));
  g=vec2(cx-c0,cy-c0)*5.; if(uQw<1.) g*=uQw; }   // 效能：品質降低時假法線的細節淡掉（變成單純的球面打光）
 vec3 N=normalize(vec3(u*1.1-g*.45, sqrt(max(0.,1.-r*r))+.1));
 float L=clamp(dot(N,vL)*.72+.36,0.,1.); L=mix(L,floor(L*2.999)/2.,uPost);   // 2～3 階明暗（上亮下暗）
 float dens=d*mix(.55+.75*n,.82+.2*n,uPost);
 vec3 col=vC.rgb*mix(uShade,vec3(1.),L)*(.92+.16*n);
 float al=clamp(dens,0.,1.)*vC.a;
 vec3 em=vE.rgb*vE.a*d*(.4+.9*n);
 gl_FragColor=vec4(col*al+em*vC.a*(1.-.5*d), al); }`;
class Puffs {
  static get(max, o = {}) { const key = 'P' + max; let c = poolTake(key); if (c) reuse(c); else { c = new Puffs(max); c.key = key; } c.init(o); MADE.push(c); return c; }
  constructor(max) {
    const g = this.geo = new THREE.InstancedBufferGeometry(); const q = sphBase();   /* V0.1.28 classic：立體（320 面球，朝鏡頭那一半畫出來、有前後深度），不是平面貼片 */
    g.index = q.index ? q.index.clone() : null; g.setAttribute('position', q.attributes.position.clone()); this.max = max;
    this.buf = new Float32Array(max * 16); this.ord = new Uint16Array(max); this.dk = new Float32Array(max);
    this.p = new Float32Array(max * 3); this.c = new Float32Array(max * 4); this.e = new Float32Array(max * 4); this.s = new Float32Array(max * 4);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iCol', new THREE.InstancedBufferAttribute(this.c, 4).setUsage(D));
    g.setAttribute('iEm', new THREE.InstancedBufferAttribute(this.e, 4).setUsage(D)); g.setAttribute('iS', new THREE.InstancedBufferAttribute(this.s, 4).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uOct: { value: 3 }, uQw: QF.uQw, uT: { value: 0 }, uShade: { value: new THREE.Vector3() }, uSoft: { value: 0.3 }, uPost: { value: 0 }, uLight: { value: new THREE.Vector3(0.35, 1, 0.25).normalize() }, uNear: { value: new THREE.Vector2() } }, vertexShader: PF_VS, fragmentShader: PF_FS, ...PM, depthTest: false });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this._fs = this.mat.fragmentShader; this._in = false; this.first = true;
  }
  init(o) {
    const u = this.mat.uniforms, sh = o.shade ?? [0.6, 0.64, 0.72], nr = o.near ?? [0, 0];
    u.uOct.value = o.oct ?? 3; u.uT.value = 0; u.uShade.value.set(sh[0], sh[1], sh[2]); u.uSoft.value = o.soft ?? 0.3; u.uPost.value = o.post ?? 0;   /* V0.1.28 classic：預設柔邊寫實雲（lowpoly 版是切硬邊） */
    u.uNear.value.set(nr[0], nr[1]); this.mesh.renderOrder = o.order ?? 2; this.n = 0; this.geo.instanceCount = 0;
  }
  free() { poolFree(this); }
  kill() { this.geo.dispose(); }
  begin(t = 0) { this.n = 0; this.mat.uniforms.uT.value = t; }
  // 位置、大小、顏色 rgb、不透明度、自發光 rgb、自發光強度、種子、粗糙度
  add(x, y, z, size, r, g, b, a, er = 0, eg = 0, eb = 0, ek = 0, seed = 0, rough = 1) {
    if (this.n >= this.max || size <= 0 || a <= 0.003) return; const o = this.n++ * 16, B = this.buf;
    B[o] = x; B[o + 1] = y; B[o + 2] = z; B[o + 3] = r; B[o + 4] = g; B[o + 5] = b; B[o + 6] = a; B[o + 7] = er; B[o + 8] = eg; B[o + 9] = eb; B[o + 10] = ek;
    B[o + 11] = size; B[o + 12] = seed % 97; B[o + 13] = seed * 2.399 % 6.2832; B[o + 14] = rough;
  }
  end() {
    const n = this.n, B = this.buf, ord = this.ord, dk = this.dk;
    let cx = 0, cy = 0, cz = 1e4;
    if (CAM) { this.mesh.updateWorldMatrix(true, false); _m4.copy(this.mesh.matrixWorld).invert(); CAM.updateMatrixWorld(); _v1.setFromMatrixPosition(CAM.matrixWorld).applyMatrix4(_m4); cx = _v1.x; cy = _v1.y; cz = _v1.z; }
    // 效能：排序不配置陣列（以前每格每組雲團都複製一份再排）。從編號順序開始做插入排序：距離一樣的照編號，跟原本的穩定排序結果完全一樣
    for (let i = 0; i < n; i++) { const o = i * 16; dk[i] = (B[o] - cx) ** 2 + (B[o + 1] - cy) ** 2 + (B[o + 2] - cz) ** 2; const d = dk[i]; let j = i - 1; while (j >= 0 && dk[ord[j]] < d) { ord[j + 1] = ord[j]; j--; } ord[j + 1] = i; }
    for (let j = 0; j < n; j++) {
      const o = ord[j] * 16;
      this.p[j * 3] = B[o]; this.p[j * 3 + 1] = B[o + 1]; this.p[j * 3 + 2] = B[o + 2];
      this.c[j * 4] = B[o + 3]; this.c[j * 4 + 1] = B[o + 4]; this.c[j * 4 + 2] = B[o + 5]; this.c[j * 4 + 3] = B[o + 6];
      this.e[j * 4] = B[o + 7]; this.e[j * 4 + 1] = B[o + 8]; this.e[j * 4 + 2] = B[o + 9]; this.e[j * 4 + 3] = B[o + 10];
      this.s[j * 4] = B[o + 11]; this.s[j * 4 + 1] = B[o + 12]; this.s[j * 4 + 2] = B[o + 13]; this.s[j * 4 + 3] = B[o + 14];
    }
    const A = this.geo.attributes; this.geo.instanceCount = n; this.mesh.visible = n > 0 || this.first; A.iPos.needsUpdate = true; A.iCol.needsUpdate = true; A.iEm.needsUpdate = true; A.iS.needsUpdate = true;   // 效能：這一格一團都沒有就整個不畫
  }
}
const _m4 = new THREE.Matrix4(), _v1 = new THREE.Vector3(), _v2 = new THREE.Vector3(), _q1 = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _s1 = new THREE.Vector3(), _e1 = new THREE.Euler();

// 實體（instanced 網格）：岩石／熔岩塊、冰晶、水珠。世界座標上方打光＋天空/地面半球光，面法線用導數（有稜有角）。
// 每個實例：iA = 顏色 rgb＋不透明度；iB = 熱度（熔岩發光）、種子、霜白、閃電照亮
const SD_VS = `attribute vec4 iA; attribute vec4 iB; uniform vec2 uNear; varying vec3 vW; varying vec3 vO; varying vec4 vA; varying vec4 vB; varying vec3 vNw;
void main(){ mat4 m=modelMatrix*instanceMatrix; vec4 w=m*vec4(position,1.); vW=w.xyz; vO=position; vNw=normalize(mat3(m)*normal); vA=iA; vB=iB; vec4 vv=viewMatrix*w; if(uNear.y>0.&&projectionMatrix[2][3]!=0.) vA.a*=smoothstep(uNear.x,uNear.y,-vv.z); gl_Position=projectionMatrix*vv; }`;
const SD_FS = `uniform float uKind; uniform float uCrF; uniform float uSmooth; uniform vec3 uHotA; uniform vec3 uHotB; uniform vec3 uFlash; varying vec3 vW; varying vec3 vO; varying vec4 vA; varying vec4 vB; varying vec3 vNw; ${NOISE}
vec3 viewDir(){ return isOrthographic ? normalize(vec3(viewMatrix[0][2],viewMatrix[1][2],viewMatrix[2][2])) : normalize(cameraPosition-vW); }
void main(){ vec3 E=viewDir(); vec3 LW=normalize(vec3(.35,1.,.3));
 vec3 Nf=normalize(cross(dFdx(vW),dFdy(vW))); if(uSmooth>.5) Nf=normalize(vNw); if(dot(Nf,E)<0.) Nf=-Nf;
 float sd=vB.y*7.13; vec3 c; float a=vA.a;
 if(uKind<.5){ // 岩石／熔岩
   vec3 Np=normalize(Nf+(vec3(vn(vO*7.+sd),vn(vO*7.+sd+3.),vn(vO*7.+sd+6.))-.5)*.5);
   float n1=vn(vO*2.6+sd), n2=vn(vO*8.+sd*1.7), n3=vn(vO*21.+sd);
   vec3 alb=vA.rgb*(.72+.5*n1)*(.86+.28*n2)*(.9+.2*n3);
   float dif=max(dot(Np,LW),0.); float hemi=.5+.5*Np.y;
   c=alb*(.2+.32*hemi+.95*dif);
   float cav=smoothstep(.55,.2,n2); c*=1.-.25*cav;
   c=mix(c,vec3(.92,.95,1.),vB.z*smoothstep(.1,.7,Np.y+n2*.4-.2));          // 霜／積雪
   float heat=vB.x; if(heat>0.){
     float cr=1.-abs(vn(vO*4.5*uCrF+sd)*2.-1.); float cr2=1.-abs(vn(vO*11.*uCrF+sd+2.)*2.-1.);
     float crack=pow(cr,7.)+.6*pow(cr2,10.);
     vec3 hot=mix(uHotA,uHotB,clamp(heat*crack*1.2,0.,1.));
     float molten=smoothstep(.55,1.,heat)*(.55+.45*n1);
     c=mix(c*(1.-.5*heat),hot*1.7,clamp(crack*heat*1.6+molten,0.,1.));
     c+=uHotA*heat*.25*pow(1.-max(dot(Nf,E),0.),2.);
   }
 } else if(uKind<1.5){ // 冰
   float ndv=abs(dot(Nf,E)); float fr=pow(1.-ndv,2.2); vec3 R=reflect(-E,Nf);
   float sky=smoothstep(-.1,.6,R.y); vec3 env=mix(vec3(.3,.42,.55),vec3(.97,.99,1.),sky)+vec3(1.)*1.4*smoothstep(.93,.99,dot(R,normalize(vec3(.5,.7,.45))));
   float st=vn(vec3(vO.x*10.,vO.y*1.6,vO.z*10.)+sd); float st2=vn(vO*14.+sd);
   float inner=pow(1.-abs(st*2.-1.),6.);
   float dif=max(dot(Nf,LW),0.);
   vec3 deep=vec3(.16,.42,.66), lite=vec3(.78,.92,1.);
   c=mix(deep,lite,clamp(.3+.55*dif+.25*st2,0.,1.));
   c=mix(c,env,.35+.5*fr)+vec3(.9,.97,1.)*inner*.45;
   a*=clamp(.5+.45*fr+.25*inner+.15*dif,0.,1.);
   c=mix(c,vec3(.95,.98,1.),vB.z*.6); a=mix(a,vA.a,vB.z*.5);
 } else { // 水珠
   vec3 N=normalize(vNw); if(dot(N,E)<0.) N=-N; float ndv=max(dot(N,E),0.); vec3 R=reflect(-E,N);
   float sky=smoothstep(-.2,.7,R.y); c=mix(vec3(.3,.46,.6),vec3(.88,.95,1.),sky);
   c+=vec3(1.)*2.*pow(max(dot(R,LW),0.),30.); a*=mix(.9,.4,ndv);
 }
 c+=uFlash*vB.w;
 gl_FragColor=vec4(c*a,a); }`;
class Solids {
  static get(geo, max, kind, o = {}) { const key = 'S' + (geo.userData.gk || geo.uuid) + '|' + max + '|' + kind; let c = poolTake(key); if (c) reuse(c); else { c = new Solids(geo, max, kind); c.key = key; } c.init(o); MADE.push(c); return c; }
  constructor(geo, max, kind) {
    const g = this.geo = geo.clone(); this.max = max;
    this.a = new Float32Array(max * 4); this.b = new Float32Array(max * 4);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iA', new THREE.InstancedBufferAttribute(this.a, 4).setUsage(D)); g.setAttribute('iB', new THREE.InstancedBufferAttribute(this.b, 4).setUsage(D));
    this.mat = new THREE.ShaderMaterial({
      uniforms: { uKind: { value: kind }, uCrF: { value: 1 }, uSmooth: { value: 0 }, uHotA: { value: new THREE.Color() }, uHotB: { value: new THREE.Color() }, uFlash: { value: new THREE.Color() }, uNear: { value: new THREE.Vector2() } },
      vertexShader: SD_VS, fragmentShader: SD_FS, ...PM, depthTest: true, depthWrite: kind < 0.5, side: kind > 0.5 && kind < 1.5 ? THREE.DoubleSide : THREE.FrontSide
    });
    this.mesh = new THREE.InstancedMesh(g, this.mat, max); this.mesh.frustumCulled = false; this.mesh.count = 0; this.n = 0;
    this.mesh.instanceMatrix.setUsage(D); this._fs = this.mat.fragmentShader; this._in = false; this.first = true;
  }
  init(o) {
    const u = this.mat.uniforms, nr = o.near ?? [0, 0];
    u.uCrF.value = o.crf ?? 1; u.uSmooth.value = o.smooth ? 1 : 0; u.uHotA.value.set(o.hotA ?? 0xe0300a); u.uHotB.value.set(o.hotB ?? 0xffd070); u.uFlash.value.set(o.flash ?? 0x9a70ff); u.uNear.value.set(nr[0], nr[1]);
    this.mesh.renderOrder = o.order ?? 3; this.mesh.count = 0; this.n = 0;
  }
  free() { poolFree(this); }
  kill() { this.geo.dispose(); this.mesh.dispose(); }
  begin() { this.n = 0; }
  // q: THREE.Quaternion；sx,sy,sz 縮放
  add(x, y, z, q, sx, sy, sz, r, g, b, a, heat = 0, seed = 0, frost = 0, flash = 0) {
    if (this.n >= this.max || a <= 0.003 || sx <= 0) return; const i = this.n++;
    _m4.compose(_v1.set(x, y, z), q, _s1.set(sx, sy, sz)); this.mesh.setMatrixAt(i, _m4);
    this.a[i * 4] = r; this.a[i * 4 + 1] = g; this.a[i * 4 + 2] = b; this.a[i * 4 + 3] = a; this.b[i * 4] = heat; this.b[i * 4 + 1] = seed % 31; this.b[i * 4 + 2] = frost; this.b[i * 4 + 3] = flash;
  }
  end() { this.mesh.count = this.n; this.mesh.visible = this.n > 0 || this.first; this.mesh.instanceMatrix.needsUpdate = true; this.geo.attributes.iA.needsUpdate = true; this.geo.attributes.iB.needsUpdate = true; }   // 效能：這一格一顆都沒有就整個不畫
}
// 依種子與時間的翻滾姿態
function tumble(q, rs, t, spin = 1) { const ax = unit(rs); _v2.set(ax[0], ax[1], ax[2]); q.setFromAxisAngle(_v2, rs() * 6.28 + t * spin * (1 + 3 * rs())); return q; }

// ---------------- 共用幾何 ----------------
function rockGeo(detail, seed, rough = 0.28) {
  const g = new THREE.IcosahedronGeometry(1, detail); const p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), z = p.getZ(i); const k = [Math.round(x * 1000), Math.round(y * 1000), Math.round(z * 1000)];
    const r = RNG(seed, k[0], k[1], k[2]); let f = 1 + (r() - 0.5) * rough * 2;
    // 切面：幾個平面把石頭削平，看起來像碎岩
    for (let j = 0; j < 3; j++) { const pr = RNG(seed, 99, j); const n = unit(pr); const d = x * n[0] + y * n[1] + z * n[2]; const cut = 0.62 + 0.25 * pr(); if (d * f > cut) f = cut / d; }
    p.setXYZ(i, x * f, y * f, z * f);
  }
  g.computeVertexNormals(); return g;
}
function latheGeo(pts, seg) { return new THREE.LatheGeometry(pts.map(([x, y]) => new THREE.Vector2(x, y)), seg); }
let _G = null;
function GEO() {
  if (_G) return _G;
  _G = {
    rockA: rockGeo(1, 3), rockB: rockGeo(1, 8, 0.34), pebble: rockGeo(0, 5, 0.3),
    drop: new THREE.IcosahedronGeometry(1, 1), dropLo: new THREE.IcosahedronGeometry(1, 0),
    // 冰晶：六角柱＋兩端尖（長軸 y，長度 1、半徑約 0.16）
    crystal: latheGeo([[0, -0.5], [0.13, -0.33], [0.16, -0.25], [0.16, 0.22], [0.12, 0.32], [0, 0.5]], 6),
    // 冰刺：底寬尖頂（y 0..1，底半徑 1）
    spike: latheGeo([[0, -0.05], [1, -0.05], [0.9, 0.18], [0.55, 0.55], [0, 1]], 6),
    // 碎冰片：拉長的不規則八面體
    shard: (() => { const g = new THREE.OctahedronGeometry(1, 0); const p = g.attributes.position; for (let i = 0; i < p.count; i++) { const y = p.getY(i); p.setXYZ(i, p.getX(i) * 0.45, y * (y > 0 ? 1.2 : 0.7), p.getZ(i) * 0.3); } g.computeVertexNormals(); return g; })(),
    // 地面石板：扁平碎岩
    slab: (() => {
      const g = new THREE.CylinderGeometry(1, 0.88, 0.32, 7, 1); const p = g.attributes.position;
      for (let i = 0; i < p.count; i++) {
        const x = p.getX(i), y = p.getY(i), z = p.getZ(i), a = Math.atan2(z, x), k = Math.round((a + Math.PI) / (Math.PI * 2) * 7) % 7;
        const r = H(21, k), f = 0.7 + 0.45 * r, yy = y > 0 ? y + (H(22, k) - 0.5) * 0.08 : y * (0.8 + 0.5 * H(23, k));
        p.setXYZ(i, x * f, yy, z * f * (0.8 + 0.3 * H(24, k)));
      }
      g.computeVertexNormals(); return g;
    })(),
  };
  for (const k in _G) _G[k].userData.gk = k;   // 實體零件的池子用這個名字分種類
  return _G;
}

function disposeAll(o) { o.traverse(m => { if (m.geometry && !m.geometry.userData.shared) m.geometry.dispose(); if (m.material) m.material.dispose(); }); }
// 效能：dispose 時先把這次用到的零件收回池子、再讓借來的其他模組特效（extra）自己收（它們有自己的池子；以前這裡先把它們的材質、共用幾何整個釋放掉，
//   它們的池子拿回去還要重新初始化），最後才釋放剩下沒進池子的東西。dispose 可能被呼叫兩次 → 第二次不做事；dispose 之後 update 不再動（零件可能已經被別的特效拿去用）
function api(obj, update, extra) {
  const comps = MADE; MADE = []; let dead = false;
  return { obj, update(t, dt, st) { if (dead) return false; syncQ(); return update(t, dt, st); },
    dispose() { if (dead) return; dead = true; obj.removeFromParent(); for (const c of comps) c.free(); if (extra) extra(); disposeAll(obj); } };
}
const _q = new THREE.Quaternion(), _v = new THREE.Vector3();
function localDir(obj, d) { obj.updateWorldMatrix(true, false); obj.getWorldQuaternion(_q).invert(); return _v.copy(d).applyQuaternion(_q).normalize(); }


// ======================================================================================
// fx2（2 號：暗黑符文版）共用零件
// ======================================================================================
const TAU = Math.PI * 2;
// ── 黑曜刃／冰刃（instanced 硬邊多面體，一個 draw call 可以同時有黑曜與冰刃：每個實例自己的種類）──
// 形狀：5 邊不規則刃（底尖 y=-0.3、刀尖 y=1，寬約 0.44、厚約 0.16），平面著色＝硬邊切面；重心座標畫刃緣細亮線。
// 每個實例：位置、四元數、iS＝(大小, 長度倍率, 熱度, 不透明度)、iK＝(種類 0 黑曜／1 冰刃, 寬度倍率)
// 黑曜：幾乎全黑，只有刃緣一條細亮線＋熱的時候中脊的熔岩縫（uEA／uVA）；冰刃：暗藍黑的晶體，青白稜線＋內部一道銳利斷裂線（uEB）
// 淡出一律靠「縮小」（不靠半透明）→ 輪廓永遠俐落；一般混色＋寫深度 → 會擋住後面（亮背景也讀得出形狀）
function bladeGeo() {
  const T = [0.02, 1.0, 0.0], B = [0, -0.3, 0], ctr = [0, 0.15, 0], R = [];
  const ys = [0.1, 0.19, 0.25, 0.05, 0.14], rk = [1, 0.85, 1.05, 0.8, 0.95];
  for (let k = 0; k < 5; k++) { const a = k / 5 * TAU; R.push([Math.cos(a) * 0.22 * rk[k], ys[k], Math.sin(a) * 0.08 * rk[k]]); }
  const pos = [];
  const tri = (a, b, c) => {
    const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2], vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
    const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
    const mx = (a[0] + b[0] + c[0]) / 3 - ctr[0], my = (a[1] + b[1] + c[1]) / 3 - ctr[1], mz = (a[2] + b[2] + c[2]) / 3 - ctr[2];
    if (nx * mx + ny * my + nz * mz < 0) pos.push(...a, ...c, ...b); else pos.push(...a, ...b, ...c);
  };
  for (let i = 0; i < 5; i++) { const p = R[i], q = R[(i + 1) % 5]; tri(T, p, q); tri(B, q, p); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.computeVertexNormals();
  const bc = []; for (let i = 0; i < pos.length / 9; i++) bc.push(1, 0, 0, 0, 1, 0, 0, 0, 1); g.setAttribute('bary', new THREE.Float32BufferAttribute(bc, 3));
  return g;
}
let _BG = null; const BLADE = () => _BG || (_BG = bladeGeo());
const BL_VS = `attribute vec3 iPos; attribute vec4 iQ; attribute vec4 iS; attribute vec2 iK; attribute vec3 bary; uniform vec2 uNear;
varying vec3 vN; varying vec3 vL; varying vec3 vV; varying vec3 vBc; varying float vH; varying float vA; varying float vK;
vec3 qr(vec4 q, vec3 v){ return v+2.*cross(q.xyz,cross(q.xyz,v)+q.w*v); }
void main(){ vL=position; vBc=bary; vec3 sc=vec3(iK.y,iS.y,iK.y); vec3 lp=qr(iQ,position*sc)*iS.x; vec4 mv=modelViewMatrix*vec4(iPos+lp,1.); gl_Position=projectionMatrix*mv;
 vN=normalize(normalMatrix*qr(iQ,normalize(normal/sc))); vV=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):normalize(-mv.xyz); vH=iS.z; vK=iK.x;
 vA=iS.w; if(uNear.y>0.&&projectionMatrix[2][3]!=0.) vA*=smoothstep(uNear.x,uNear.y,-mv.z); }`;
const BL_FS = `uniform vec3 uEA; uniform vec3 uEB; uniform vec3 uVA; varying vec3 vN; varying vec3 vL; varying vec3 vV; varying vec3 vBc; varying float vH; varying float vA; varying float vK;
void main(){ if(vA<=.004) discard; vec3 N=normalize(vN), V=normalize(vV); float nv=dot(N,V); if(nv<0.){ N=-N; nv=-nv; }
 vec3 L=normalize(vec3(-.35,.8,.45)); float df=max(dot(N,L),0.); float sp=pow(max(dot(N,normalize(L+V)),0.),48.);
 float fr=pow(1.-nv,2.5); float be=min(min(vBc.x,vBc.y),vBc.z); float edge=1.-smoothstep(0.,fwidth(be)*1.5,be);
 float h=clamp(vH,0.,2.);
 // 黑曜
 float vein=smoothstep(.045,0.,abs(vL.x*2.4+.04*sin(vL.y*15.)))*smoothstep(1.,.3,vL.y)*smoothstep(-.3,0.,vL.y);
 vec3 cO=vec3(.035,.032,.036)+vec3(.11,.105,.115)*df+vec3(.85)*sp*.6+uEA*fr*(.22+.9*h)+uVA*vein*h*h*1.3+mix(uEA,vec3(1.),.25)*edge*(.45+.55*fr)*(.4+1.1*h);
 // 冰刃
 float fc=smoothstep(.03,0.,abs(vL.x*1.7-vL.z*3.+.22*sin(vL.y*7.+1.)-.04))*smoothstep(.95,.2,vL.y)*smoothstep(-.25,.05,vL.y);
 vec3 cI=vec3(.07,.14,.21)+vec3(.2,.36,.5)*df+vec3(.9,.97,1.)*sp*.8+uEB*fr*.65+uEB*fc*(.5+.8*h)+mix(uEB,vec3(1.),.4)*edge*(.6+.4*fr)*(.7+.8*h);
 float k=clamp(vK,0.,1.); vec3 c=mix(cO,cI,k); float a=mix(1.,.82+.18*fr,k)*vA;
 gl_FragColor=vec4(c*vA,a); }`;
const _bq = [0, 0, 0, 0];
function qFromY(dx, dy, dz, roll, out) {   // 把 +Y 轉到 (dx,dy,dz)，再繞刃軸轉 roll
  const l = Math.hypot(dx, dy, dz) || 1; dx /= l; dy /= l; dz /= l;
  let qx = dz, qy = 0, qz = -dx, qw = 1 + dy; if (qw < 1e-4) { qx = 1; qy = 0; qz = 0; qw = 0; } else { const m = Math.hypot(qx, qz, qw); qx /= m; qz /= m; qw /= m; }
  const s = Math.sin(roll * 0.5), c = Math.cos(roll * 0.5);
  out[0] = qx * c - qz * s; out[1] = qw * s + qy * c; out[2] = qx * s + qz * c; out[3] = qw * c - qy * s; return out;
}
function qFromYZ(yx, yy, yz, zx, zy, zz, out) {   // 刃尖朝 Y、寬面朝 Z
  let l = Math.hypot(yx, yy, yz) || 1; yx /= l; yy /= l; yz /= l; const d = zx * yx + zy * yy + zz * yz; zx -= d * yx; zy -= d * yy; zz -= d * yz;
  l = Math.hypot(zx, zy, zz); if (l < 1e-4) return qFromY(yx, yy, yz, 0, out); zx /= l; zy /= l; zz /= l;
  const xx = yy * zz - yz * zy, xy = yz * zx - yx * zz, xz = yx * zy - yy * zx;
  const m00 = xx, m01 = yx, m02 = zx, m10 = xy, m11 = yy, m12 = zy, m20 = xz, m21 = yz, m22 = zz, tr = m00 + m11 + m22; let qx, qy, qz, qw;
  if (tr > 0) { const s = 0.5 / Math.sqrt(tr + 1); qw = 0.25 / s; qx = (m21 - m12) * s; qy = (m02 - m20) * s; qz = (m10 - m01) * s; }
  else if (m00 > m11 && m00 > m22) { const s = 2 * Math.sqrt(1 + m00 - m11 - m22); qw = (m21 - m12) / s; qx = 0.25 * s; qy = (m01 + m10) / s; qz = (m02 + m20) / s; }
  else if (m11 > m22) { const s = 2 * Math.sqrt(1 + m11 - m00 - m22); qw = (m02 - m20) / s; qx = (m01 + m10) / s; qy = 0.25 * s; qz = (m12 + m21) / s; }
  else { const s = 2 * Math.sqrt(1 + m22 - m00 - m11); qw = (m10 - m01) / s; qx = (m02 + m20) / s; qy = (m12 + m21) / s; qz = 0.25 * s; }
  out[0] = qx; out[1] = qy; out[2] = qz; out[3] = qw; return out;
}
class Blades {
  static get(max, o = {}) { const key = 'B' + max; let c = poolTake(key); if (c) reuse(c); else { c = new Blades(max); c.key = key; } c.init(o); MADE.push(c); return c; }
  constructor(max) {
    const g = this.geo = new THREE.InstancedBufferGeometry(), q = BLADE(); this.max = max;
    g.setAttribute('position', q.attributes.position.clone()); g.setAttribute('normal', q.attributes.normal.clone()); g.setAttribute('bary', q.attributes.bary.clone());
    this.p = new Float32Array(max * 3); this.q = new Float32Array(max * 4); this.s = new Float32Array(max * 4); this.k = new Float32Array(max * 2);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iQ', new THREE.InstancedBufferAttribute(this.q, 4).setUsage(D));
    g.setAttribute('iS', new THREE.InstancedBufferAttribute(this.s, 4).setUsage(D)); g.setAttribute('iK', new THREE.InstancedBufferAttribute(this.k, 2).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uEA: { value: new THREE.Color() }, uEB: { value: new THREE.Color() }, uVA: { value: new THREE.Color() }, uNear: { value: new THREE.Vector2() } },
      vertexShader: BL_VS, fragmentShader: BL_FS, ...PM, depthWrite: true, depthTest: true, side: THREE.DoubleSide });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this._fs = this.mat.fragmentShader; this._in = false; this.first = true;
  }
  init(o) {
    const u = this.mat.uniforms, nr = o.near ?? [0, 0];
    u.uEA.value.set(o.ea ?? 0xff5a12); u.uEB.value.set(o.eb ?? 0x8fe4ff); u.uVA.value.set(o.va ?? 0xffc070); u.uNear.value.set(nr[0], nr[1]);
    this.mesh.renderOrder = o.order ?? 3; this.n = 0; this.geo.instanceCount = 0;
  }
  free() { poolFree(this); }
  kill() { this.geo.dispose(); }
  begin() { this.n = 0; }
  _put(x, y, z, Q, size, elong, width, hot, a, kind) {
    const i = this.n++; this.p[i * 3] = x; this.p[i * 3 + 1] = y; this.p[i * 3 + 2] = z;
    this.q[i * 4] = Q[0]; this.q[i * 4 + 1] = Q[1]; this.q[i * 4 + 2] = Q[2]; this.q[i * 4 + 3] = Q[3];
    this.s[i * 4] = size; this.s[i * 4 + 1] = Math.max(0.05, elong); this.s[i * 4 + 2] = hot; this.s[i * 4 + 3] = Math.min(1, a); this.k[i * 2] = kind; this.k[i * 2 + 1] = Math.max(0.05, width);
  }
  // (dx,dy,dz)＝刃尖方向；roll＝繞刃軸轉角；size＝整體大小（刃長 ≈ 1.3×size×elong）；kind 0 黑曜、1 冰刃
  add(x, y, z, dx, dy, dz, roll, size, elong, width, hot, a = 1, kind = 0) { if (this.n >= this.max || size <= 0.0008 || a <= 0.01) return; this._put(x, y, z, qFromY(dx, dy, dz, roll, _bq), size, elong, width, hot, a, kind); }
  // 刃根在 (x,y,z)（底尖），刃長 len
  root(x, y, z, dx, dy, dz, roll, len, size, width, hot, a = 1, kind = 0) {
    if (len <= 0.002) return; const l = Math.hypot(dx, dy, dz) || 1, e = len / (1.3 * size), o = 0.3 * size * e / l;
    this.add(x + dx * o, y + dy * o, z + dz * o, dx, dy, dz, roll, size, e, width, hot, a, kind);
  }
  // 刃尖朝 Y、寬面朝 Z
  addB(x, y, z, yx, yy, yz, zx, zy, zz, size, elong, width, hot, a = 1, kind = 0) { if (this.n >= this.max || size <= 0.0008 || a <= 0.01) return; this._put(x, y, z, qFromYZ(yx, yy, yz, zx, zy, zz, _bq), size, elong, width, hot, a, kind); }
  end() { const A = this.geo.attributes; this.geo.instanceCount = this.n; this.mesh.visible = this.n > 0 || this.first; A.iPos.needsUpdate = true; A.iQ.needsUpdate = true; A.iS.needsUpdate = true; A.iK.needsUpdate = true; }
}
// 翻滾中的碎片方向（依種子與時間）
const _td = [0, 0, 0];
function spinDir(r0, r1, t, w) { const th = r0 * TAU + t * w, ph = r1 * 3.1 + t * w * 0.7; _td[0] = Math.cos(th) * Math.sin(ph); _td[1] = Math.cos(ph); _td[2] = Math.sin(th) * Math.sin(ph); return _td; }

// ── 符文幾何線（精準的圓、符文字、多芒星、輻條；畫進 Ribbons mode 1，細亮芯＋窄元素色＋墨色描邊）──
// 地上的法陣是「浮在地面上方的物件」（y≈0.02～0.03），不改地表本身（使用者：招式不影響地表）
const _RB = new Float64Array(3 * 200);
const PXZ = [[1, 0, 0], [0, 0, 1]], PXY = [[1, 0, 0], [0, 1, 0]];
function rpt(i, cx, cy, cz, U, V, r, a, o) {
  const c = Math.cos(a), s = Math.sin(a), ex = U[0] * c + V[0] * s, ey = U[1] * c + V[1] * s, ez = U[2] * c + V[2] * s, tx = -U[0] * s + V[0] * c, ty = -U[1] * s + V[1] * c, tz = -U[2] * s + V[2] * c;
  _RB[i * 3] = cx + ex * r + tx * o; _RB[i * 3 + 1] = cy + ey * r + ty * o; _RB[i * 3 + 2] = cz + ez * r + tz * o;
}
function rCircle(rib, cx, cy, cz, R, P, seg, a0, frac, w, b) {
  if (frac <= 0.002 || b <= 0.01 || R <= 0) return; const n = Math.min(199, Math.max(2, Math.ceil(seg * frac) + 1));
  for (let i = 0; i < n; i++) rpt(i, cx, cy, cz, P[0], P[1], R, a0 + Math.min(i / seg, frac) * TAU, 0);
  rib.line(_RB, w, w, b, b, n);
}
function rGlyphs(rib, cx, cy, cz, R0, R1, P, n, a0, seed, frac, w, b) {
  if (frac <= 0.002 || b <= 0.01) return; const U = P[0], V = P[1], h = R1 - R0, m = (R0 + R1) / 2, sw = h * 0.42;
  for (let k = 0; k < n; k++) {
    if (k / n > frac) break; const a = a0 + (k + 0.5) / n * TAU, ty = Math.floor(H(seed, k) * 4);
    if (ty === 0) { rpt(0, cx, cy, cz, U, V, R0, a, 0); rpt(1, cx, cy, cz, U, V, R1, a, 0); rib.line(_RB, w, w, b, b, 2); }
    else if (ty === 1) { rpt(0, cx, cy, cz, U, V, R0, a, -sw); rpt(1, cx, cy, cz, U, V, R1, a, 0); rpt(2, cx, cy, cz, U, V, R0, a, sw); rib.line(_RB, w, w, b, b, 3); }
    else if (ty === 2) { rpt(0, cx, cy, cz, U, V, R0 + h * 0.1, a, 0); rpt(1, cx, cy, cz, U, V, m, a, sw * 0.8); rpt(2, cx, cy, cz, U, V, R1 - h * 0.1, a, 0); rpt(3, cx, cy, cz, U, V, m, a, -sw * 0.8); rpt(4, cx, cy, cz, U, V, R0 + h * 0.1, a, 0); rib.line(_RB, w, w, b, b, 5); }
    else { rpt(0, cx, cy, cz, U, V, R0, a, 0); rpt(1, cx, cy, cz, U, V, R1, a, 0); rib.line(_RB, w, w, b, b, 2); rpt(0, cx, cy, cz, U, V, m, a, -sw); rpt(1, cx, cy, cz, U, V, m, a, sw); rib.line(_RB, w, w, b, b, 2); }
  }
}
function rStar(rib, cx, cy, cz, R, P, n, step, a0, frac, w, b) {   // 多芒星：頂點 k 連到 k+step
  if (frac <= 0.002 || b <= 0.01) return;
  for (let k = 0; k < n; k++) { if (k / n >= frac) break; rpt(0, cx, cy, cz, P[0], P[1], R, a0 + k / n * TAU, 0); rpt(1, cx, cy, cz, P[0], P[1], R, a0 + ((k + step) % n) / n * TAU, 0); rib.line(_RB, w, w, b, b, 2); }
}
function rTicks(rib, cx, cy, cz, R0, R1, P, n, a0, frac, w, b) { if (frac <= 0.002 || b <= 0.01) return; for (let k = 0; k < n; k++) { if (k / n >= frac) break; const a = a0 + k / n * TAU; rpt(0, cx, cy, cz, P[0], P[1], R0, a, 0); rpt(1, cx, cy, cz, P[0], P[1], R1, a, 0); rib.line(_RB, w, w, b * 0.7, b * 0.7, 2); } }
// 一整個法陣：外圈＋符文字帶＋內圈＋多芒星＋中心小圈（frac＝畫到幾成，開場像一筆一筆畫出來）
function runeSeal(rib, cx, cy, cz, R, P, a0, seed, frac, w, b, star = 7) {
  rCircle(rib, cx, cy, cz, R, P, 96, a0, frac, w * 1.25, b);
  rGlyphs(rib, cx, cy, cz, R * 0.87, R * 0.97, P, 22, a0, seed, frac, w * 0.85, b * 0.85);
  rCircle(rib, cx, cy, cz, R * 0.85, P, 88, -a0, frac, w, b * 0.85);
  rStar(rib, cx, cy, cz, R * 0.85, P, star, star >= 7 ? 3 : 2, -a0 * 0.5, frac, w * 0.8, b * 0.7);
  rCircle(rib, cx, cy, cz, R * 0.3, P, 40, a0 * 2, frac, w * 0.8, b * 0.65);
  rTicks(rib, cx, cy, cz, R * 1.02, R * 1.08, P, 36, a0, frac, w * 0.7, b * 0.6);
}
// 傾斜轉動的平面（陀螺儀般的符文環）
function tiltPlane(out, tilt, yaw) {
  const cy = Math.cos(yaw), sy = Math.sin(yaw), ct = Math.cos(tilt), st = Math.sin(tilt);
  out[0][0] = cy; out[0][1] = 0; out[0][2] = -sy; out[1][0] = ct * sy; out[1][1] = -st; out[1][2] = ct * cy; return out;
}
// 各元素的光絲顏色（芯、元素色、墨色描邊）
const EC = EL2.FUSE.elem;   // 表在 fx3d/fxpalette.js（PALS.fx2.FUSE.elem）：火、冰、雷、風、土
const filR = (max, el, o = {}) => Ribbons.get(max, { mode: 1, core: EC[el].core, halo: EC[el].halo, ink: EC[el].ink, inkA: 0.32, haloA: 0.5, wk: 1, minPx: 1.2, ...o });
// 法陣用的光絲（有深度測試：會被前面的刃片擋住）
const runeR = (max, el, o = {}) => filR(max, el, { order: 1, depthTest: true, haloA: 0.42, inkA: 0.4, minPx: 1, ...o });

// ================== 1. 蒸氣爆（火＋冰，2.8 秒；高峰 0.45） ==================
// 2 號：左邊一扇燒紅縫的黑曜刃、右邊一扇青白稜線的冰刃，0.42 秒冰火相撞時同時刺出（概念圖第 1 格）；
//   中間往上翻騰的灰白蒸氣（邊緣切硬、量少，不糊成一團）、左邊往外噴的餘燼光絲、右邊的霜屑細線；1.7 秒起刃碎成小碎片落下
export function createSteamBurst(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 11, DUR = 2.8, TB = 0.42;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const NF = mob ? 7 : 12, NFR = mob ? 2 : 3, NPF = mob ? 16 : 34;
  const pf = Puffs.get(NPF, { order: 2, oct: 2, shade: [0.42, 0.46, 0.54], soft: 0.2, post: 0.6 }); obj.add(pf.mesh);
  const bl = Blades.get(NF * 2 * (1 + NFR) + 8, { order: 3, ea: 0xff5a12, eb: 0x8fe4ff, va: 0xffc070 }); obj.add(bl.mesh);
  const emb = filR(mob ? 600 : 1300, 0, { order: 4 }); obj.add(emb.mesh);
  const frs = filR(mob ? 500 : 1100, 1, { order: 4 }); obj.add(frs.mesh);
  const gl = Glows.get(4, { order: 5 }); obj.add(gl.mesh);
  // 兩扇刃：火在 -x、冰在 +x；方向＝往外上方的扇形
  const FAN = [];
  for (let s = 0; s < 2; s++) for (let i = 0; i < NF; i++) {
    const r = RNG(seed, s * 50 + i), sd = s ? 1 : -1, ph = -0.35 + 1.55 * (i + r()) / NF, ps = (r() - 0.5) * 1.3;
    const d = norm([sd * Math.cos(ph) * Math.cos(ps), Math.sin(ph), Math.sin(ps) * 0.85]);
    const L = (0.6 + 0.75 * r()) * (1 - 0.3 * Math.abs(ph - 0.4));
    FAN.push({ s, d, L, sz: 0.3 + 0.1 * r(), w: 1.1 + 0.7 * r(), roll: r() * TAU, del: 0.05 * r(), tb: 1.65 + 0.45 * r(), r0: r() });
  }
  function update(t) {
    pf.begin(t); bl.begin(); emb.begin(); frs.begin(); gl.begin();
    const tb = t - TB;
    if (tb < 0) {
      // 蓄力：兩邊各三片小刃往中心收（火刃燒紅、冰刃發青），沿路拖著餘燼／霜絲
      const e = clamp(t / TB, 0, 1), cv = e * e;
      for (let s = 0; s < 2; s++) for (let k = 0; k < 3; k++) {
        const sd = s ? 1 : -1, a = k / 3 * TAU + t * 7 * sd, rr = 0.12 * (1 - cv) + 0.02;
        const x = sd * (0.62 * (1 - cv) + 0.04) + Math.cos(a) * rr * 0.4, y = Math.sin(a) * rr, z = Math.cos(a) * rr * 0.6;
        bl.add(x, y, z, -sd, 0.15 * Math.sin(a), 0.1, a, 0.16 + 0.06 * e, 1.1, 1.2, s ? 0.5 + e : 0.8 + e, 1, s);
        (s ? frs : emb).spark(x + sd * 0.08, y, z, -sd, 0, 0, 0.18 + 0.2 * e, 0.006, 1.2 * sstep(0, 0.15, t));
      }
      gl.add(-0.04, 0, 0.05, 0.05 + 0.08 * cv, 0.9 * cv, 0.4 * cv, 0.1 * cv, 0.5 * cv, 0.3 * cv);
      gl.add(0.04, 0, 0.05, 0.05 + 0.08 * cv, 0.3 * cv, 0.7 * cv, 1 * cv, 0.5 * cv, 0.3 * cv);
    } else {
      // 相撞的白光（很短、很小）
      const f = Math.exp(-tb * 12); gl.add(0, 0, 0.06, 0.32 * (0.5 + 0.5 * f), f, 0.95 * f, 0.9 * f, 0.45 * f, 1.1 * f);
      // 兩扇刃刺出（0.12 秒、彈一下），慢慢冷卻；1.65～2.1 秒起縮掉、碎成小碎片
      for (let i = 0; i < FAN.length; i++) {
        const B = FAN[i], te = tb - B.del; if (te < 0) continue; const ice = B.s, sd = ice ? 1 : -1;
        const g = clamp(te / 0.12, 0, 1), gr = g < 1 ? easeOut(g, 3) * 1.1 : 1 + 0.1 * Math.exp(-(te - 0.12) * 9) * Math.cos((te - 0.12) * 26);
        const brk = t - B.tb, k = 1 - sstep(0, 0.22, brk);
        const hot = ice ? 0.25 + 0.9 * Math.exp(-te * 3) : 0.35 + 1.1 * Math.exp(-te * 1.3);
        const rx = sd * 0.05, ry = -0.08 + 0.02 * Math.sin(t * 3 + i);
        if (k > 0) bl.root(rx + B.d[0] * 0.04, ry + B.d[1] * 0.04, B.d[2] * 0.04, B.d[0], B.d[1], B.d[2], B.roll + 0.15 * te, B.L * gr * (0.6 + 0.4 * k), B.sz * k, B.w, hot, 1, ice);
        if (brk > 0) for (let j = 0; j < NFR; j++) {   // 碎片：從刃身上掉下來、往外甩
          const rs = RNG(seed, 300 + i, j), u = 0.25 + 0.65 * rs(), v = 0.5 + 0.9 * rs(), tt = brk; if (tt > 0.75) continue;
          const x = rx + B.d[0] * B.L * u + (B.d[0] * 0.6 + (rs() - 0.5)) * v * tt, y = ry + B.d[1] * B.L * u + (0.3 + 0.4 * rs()) * v * tt - 2.4 * tt * tt, z = B.d[2] * B.L * u + (rs() - 0.5) * v * tt;
          const sd2 = spinDir(rs(), rs(), tt, 9);
          bl.add(x, y, z, sd2[0], sd2[1], sd2[2], 0, B.sz * (0.28 + 0.2 * rs()) * (1 - sstep(0.4, 0.75, tt)), 0.9, 1, ice ? 0.4 : 0.5 * Math.exp(-tt * 3), 1, ice);
        }
      }
      // 餘燼（火那一側往外上噴、受重力）
      const NE = mob ? 16 : 34;
      for (let i = 0; i < NE; i++) {
        const rs = RNG(seed, 800 + i), d = unit(rs); d[0] = -Math.abs(d[0]) * 0.9 - 0.1; d[1] = d[1] * 0.7 + 0.25;
        const v = 1.6 + 2.2 * rs(), tt = tb - 0.03 * rs(); if (tt <= 0) continue; const life = 0.5 + 0.8 * rs(); if (tt > life) continue;
        const kk = 1.7, s = (1 - Math.exp(-kk * tt)) / kk * v, ve = Math.exp(-kk * tt);
        emb.spark(d[0] * s, d[1] * s - 0.7 * tt * tt, d[2] * s, d[0] * ve, d[1] * ve - 1.4 * tt, d[2] * ve, 0.1, 0.008, (1 - tt / life) * (1.3 + 0.5 * rs()));
      }
      // 慢慢往上飄的餘燼（後段）
      for (let i = 0; i < (mob ? 6 : 12); i++) {
        const P0 = 0.9 + 0.5 * H(seed, 850, i), ph0 = tb / P0 + H(seed, 851, i), kq = Math.floor(ph0), ph = ph0 - kq; if (tb - ph * P0 < 0.2) continue;
        const rs = RNG(seed, 852 + i, kq), x = -0.15 - 0.6 * rs() + 0.1 * Math.sin(ph * 6 + i), y = -0.1 + 0.9 * ph, z = (rs() - 0.5) * 0.6;
        emb.spark(x, y, z, 0.1, 1, 0, 0.035, 0.006, Math.sin(Math.PI * ph) * 1.1 * (1 - sstep(2.3, 2.8, t)));
      }
      // 霜屑細線（冰那一側往外飛）
      const NI = mob ? 12 : 26;
      for (let i = 0; i < NI; i++) {
        const rs = RNG(seed, 900 + i), d = unit(rs); d[0] = Math.abs(d[0]) * 0.9 + 0.1; d[1] = d[1] * 0.7 + 0.15;
        const v = 1.4 + 2.0 * rs(), tt = tb - 0.03 * rs(); if (tt <= 0) continue; const life = 0.45 + 0.6 * rs(); if (tt > life) continue;
        const kk = 2.2, s = (1 - Math.exp(-kk * tt)) / kk * v, ve = Math.exp(-kk * tt);
        frs.spark(d[0] * s, d[1] * s - 0.5 * tt * tt, d[2] * s, d[0] * ve, d[1] * ve, d[2] * ve, 0.08, 0.006, (1 - tt / life) * 1.4);
      }
      // 蒸氣：從相撞點往上、往兩側翻起（灰白、邊緣切硬、量少）
      const NB = mob ? 8 : 18;
      for (let i = 0; i < NB; i++) {
        const rs = RNG(seed, 100 + i), d = unit(rs); d[0] *= 0.55; d[1] = Math.abs(d[1]) * 0.9 + 0.15; d[2] *= 0.5; const dn = norm(d);
        const tt = tb - 0.06 * rs(); if (tt <= 0) continue; const life = 1.3 + 0.9 * rs(), e = tt / life; if (e >= 1) continue;
        const s = (1 - Math.exp(-2.6 * tt)) / 2.6 * (0.9 + 0.8 * rs()) * 1.3 + 0.04;
        const size = (0.07 + 0.18 * easeOut(tt / 0.9, 2) + 0.06 * e) * (0.6 + 0.6 * rs());
        const a = sstep(0, 0.06, tt) * (1 - sstep(0.45, 1, e)) * 0.5;
        const tint = Math.exp(-tt * 3), hot = i % 3 === 0, cold = i % 3 === 1;
        pf.add(dn[0] * s, dn[1] * s + 0.12 * tt * tt, dn[2] * s, size, 0.78, 0.8, 0.84, a, hot ? 1 : 0.35, hot ? 0.38 : 0.78, hot ? 0.08 : 1, (hot || cold) ? 0.9 * tint : 0, i * 7 + 3, 1);
      }
      const NC = mob ? 6 : 14;
      for (let j = 0; j < NC; j++) {
        const rs = RNG(seed, 200 + j), t0 = 0.25 + j / NC * 1.7, tt = tb - t0; if (tt <= 0) continue; const life = 1.0 + 0.5 * rs(), e = tt / life; if (e >= 1) continue;
        const ang = rs() * TAU, rr = 0.04 + 0.12 * rs() + 0.2 * e;
        pf.add(Math.cos(ang) * rr, 0.08 + (0.45 + 0.35 * rs()) * tt, Math.sin(ang) * rr * 0.6, (0.08 + 0.2 * easeOut(e, 2)) * (0.7 + 0.5 * rs()), 0.8, 0.82, 0.86, sstep(0, 0.15, e) * (1 - sstep(0.4, 1, e)) * 0.42 * (1 - sstep(2.3, 2.8, t)), 0, 0, 0, 0, j * 13 + 5, 1.1);
      }
    }
    pf.end(); bl.end(); emb.end(); frs.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ---------------- 共用：放射閃電 ----------------
function burstBolts(rib, seed, t, o) {
  const { n, len, w, dur, mob } = o; const e = clamp(t / dur, 0, 1); if (e >= 1 || t < 0) return;
  const c = o.c ?? [0, 0, 0], k = Math.floor(t * 22), fall = Math.pow(1 - e, 1.3);
  for (let i = 0; i < n; i++) {
    const rs = RNG(seed, i); const d = o.dirs ? o.dirs[i % o.dirs.length] : unit(rs);
    const L = len * (0.6 + 0.55 * rs()) * (0.55 + 0.45 * sstep(0, 0.12, e) + 0.15 * e);
    const rc = RNG(seed, i, k >> 1), rf = RNG(seed, i, k, 9);
    strike(rib, rc, rf, [c[0] + d[0] * 0.05, c[1] + d[1] * 0.05, c[2] + d[2] * 0.05], [c[0] + d[0] * L, c[1] + d[1] * L, c[2] + d[2] * L], { lv: mob ? 4 : 5, ro: 0.3, w0: w, w1: w * 0.25, b0: 1.6 * fall, b1: 0.25 * fall, br: mob ? 1 : 2, sp: 1.0, bl: 0.4, grow: sstep(0, 0.09, e) }, mob ? 1 : 2);
  }
}
function sparkBurst(rib, seed, t, o) {
  const { n, v, life, len, w, g = 0.8, c = [0, 0, 0], up = 0 } = o;
  for (let i = 0; i < n; i++) {
    const rs = RNG(seed, 500 + i); const d = unit(rs); if (up) d[1] = Math.abs(d[1]) * up + (1 - up) * d[1];
    const tt = t - 0.03 * rs(); if (tt <= 0) continue; const lf = life * (0.5 + 0.7 * rs()); if (tt > lf) continue;
    const vv = v * (0.5 + 0.8 * rs()), k = 1.8, s = (1 - Math.exp(-k * tt)) / k * vv, ve = Math.exp(-k * tt);
    const b = (1 - tt / lf) * (1.1 + 0.7 * rs());
    rib.spark(c[0] + d[0] * s, c[1] + d[1] * s - g * tt * tt, c[2] + d[2] * s, d[0] * ve, d[1] * ve - 2 * g * tt, d[2] * ve, len, w, b);
  }
}

// ================== 2. 電漿爆（火＋雷；高峰 0.7、1.8 秒）：鬼火 ==================
// 沿用 2 號火系的元素球／爆炸（換成藍紫鬼火色調 ghostTint），外面加 2 號的零件：
//   蓄力時一圈黑曜刃繞著鬼火轉、慢慢收緊；身後一個紫色符文法陣一筆一筆畫出來；爆開時黑曜刃全部往外射出（刃緣紫光、冷卻變黑），加橘色餘燼（概念圖第 2 格）
function ghostTint(root) {
  root.traverse(o => { const m = o.material; if (!m || !m.fragmentShader || m.userData.ghost) return; m.userData.ghost = true;
    m.fragmentShader = m.fragmentShader.replace(/void\s+main\s*\(\s*\)/, 'void mainFire()') + '\nvoid main(){ mainFire(); vec3 c=gl_FragColor.rgb; gl_FragColor.rgb=vec3(c.b+.2*c.r, c.g*.75+.15*c.r, c.r+.3*c.b); }\n';
    m.needsUpdate = true; });
}
export function createPlasmaBurst(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 23, DUR = 1.8, TC = 0.55, TD = 0.7;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const NW = mob ? 2 : 4, wisps = [];
  const mk = (sd, st) => { const h = FIRE.createOrb({ mobile: mob, seed: sd, stepsM: st }); ghostTint(h.obj); obj.add(h.obj); return h; };
  const main = mk(seed, 6);
  for (let k = 0; k < NW; k++) wisps.push({ h: mk(seed + 3 + k, 4), st: { flying: true, dir: new THREE.Vector3(1, 0, 0), heat: 0.6 }, p: new THREE.Vector3(), q: new THREE.Vector3() });
  const rune = runeR(mob ? 1400 : 2000, 2, { order: 0, depthTest: false }); obj.add(rune.mesh);
  const NS = mob ? 12 : 22;
  const bl = Blades.get(NS + 4, { order: 20, ea: 0x9a6cff, va: 0xe8dcff }); obj.add(bl.mesh);
  const ribP = Ribbons.get(mob ? 4000 : 7000, { order: 30, mode: 1, core: 0xfdfbff, halo: 0x6a3cff, haloA: 0.55 }); obj.add(ribP.mesh);
  const ribB = Ribbons.get(mob ? 3000 : 5500, { order: 30, mode: 1, core: 0xf6fcff, halo: 0x2a6cff, ink: 0x14247e, haloA: 0.55 }); obj.add(ribB.mesh);
  const emb = filR(mob ? 400 : 900, 0, { order: 31 }); obj.add(emb.mesh);
  const gl = Glows.get(6, { order: 32 }); obj.add(gl.mesh);
  const SH = Array.from({ length: NS }, (_, i) => { const r = RNG(seed, 40 + i); return { a: i / NS * TAU + r() * 0.3, el: (r() - 0.5) * 1.3, R: 0.75 + 0.35 * r(), sz: 0.2 + 0.12 * r(), e: 1.3 + 0.8 * r(), w: 1.1 + 0.6 * r(), roll: r() * TAU, v: 2.4 + 1.8 * r(), r0: r(), r1: r() }; });
  const mainSt = { flying: false, heat: 1 }; let boom = null, last = 0;
  const P = PXY;
  function update(t) {
    const dt = Math.max(0, Math.min(0.05, t - last)); last = t;
    ribP.begin(); ribB.begin(); gl.begin(); rune.begin(); bl.begin(); emb.begin();
    const g = sstep(0.05, TC, t), col = t < TC ? 0 : clamp((t - TC) / (TD - TC), 0, 1), cs = lerp(1, 0.08, col * col), live = t < TD;
    main.obj.visible = live; for (const w of wisps) w.h.obj.visible = false;
    // 法陣（在鬼火後面，面向鏡頭的平面）：0～0.45 秒畫出，爆開後 0.3 秒內熄掉
    const rf = sstep(0.02, 0.45, t), rb = (0.55 + 0.5 * g) * (1 - sstep(TD, TD + 0.3, t)) * (0.85 + 0.15 * Math.sin(t * 31));
    runeSeal(rune, 0, 0, -0.25, 1.05 * (1 - 0.15 * col), P, t * 0.6, seed, rf, 0.005, rb * 0.55, 7);
    if (live) {
      const grow = sstep(0, 0.3, t);
      main.obj.scale.setScalar((0.6 + 0.35 * g) * grow * (1 - 0.3 * col)); mainSt.heat = 0.55 + 0.35 * g; main.update(t, dt, mainSt);
      const pos = [];
      for (let k = 0; k < NW; k++) {
        const w = wisps[k], app = sstep(0.12 + k * 0.14, 0.4 + k * 0.14, t); if (app <= 0) { pos.push(null); continue; }
        const sg = k % 2 ? -1 : 1, an = k / NW * TAU + sg * (t * (1.5 + 0.25 * k) + 1.5 * t * t), Ro = (0.85 + 0.16 * (k % 3) + 0.4 * g) * cs;
        w.q.copy(w.p); w.p.set(Math.cos(an) * Ro, (0.28 * Math.sin(t * 2.4 + k * 1.7) + 0.16 * sg) * cs, Math.sin(an) * Ro * 0.6);
        if (w.q.distanceToSquared(w.p) > 1e-10) { w.st.dir.copy(w.p).sub(w.q).normalize(); obj.localToWorld(w.q.copy(w.p).add(w.st.dir)); obj.localToWorld(_v.copy(w.p)); w.st.dir.copy(w.q).sub(_v).normalize(); }
        w.h.obj.visible = true; w.h.obj.position.copy(w.p); w.h.obj.scale.setScalar((0.4 + 0.22 * g) * app * (1 - 0.6 * col)); w.st.heat = 0.6 + 0.8 * g; w.h.update(t + k * 3.7, dt, w.st);
        pos.push([w.p.x, w.p.y, w.p.z]);
      }
      const NA = Math.round((mob ? 6 : 10) + (mob ? 5 : 10) * g + 8 * col);
      for (let i = 0; i < NA; i++) {
        const kk = Math.floor(t * 12 + i * 0.41), ph = (t * 12 + i * 0.41) % 1; if (ph > 0.7) continue; const f = 1 - ph / 0.7;
        const rc = RNG(seed, i, kk), rfn = RNG(seed, i, kk, Math.floor(t * 45)), pick = rc();
        let a = pos[Math.floor(rc() * NW)], b2;
        if (pick < 0.4 || !a) { const d = unit(rc), L = (0.6 + 0.9 * rc()) * (0.6 + 0.6 * g) * cs; a = [0, 0.1, 0]; b2 = [d[0] * L, 0.1 + d[1] * L, d[2] * L]; }
        else if (pick < 0.75) b2 = [0, 0.15, 0]; else { b2 = pos[Math.floor(rc() * NW)]; if (!b2 || b2 === a) b2 = [0, 0.15, 0]; }
        strike(i % 2 ? ribP : ribB, rc, rfn, a, b2, { lv: mob ? 4 : 5, ro: 0.3, w0: 0.026, w1: 0.01, b0: 1.9 * f, b1: 0.9 * f, br: mob ? 1 : 2, sp: 1.2, bl: 0.45, grow: sstep(0, 0.2, ph) }, mob ? 1 : 2);
      }
    }
    // 黑曜刃：繞著轉、收緊（刃尖朝外）→ 爆開時往外射出、翻滾、冷卻、縮掉
    const td = t - TD;
    for (let i = 0; i < NS; i++) {
      const S = SH[i], app = sstep(0.08 + 0.02 * i, 0.3 + 0.02 * i, t); if (app <= 0) continue;
      const ca = Math.cos(S.el), dx0 = Math.cos(S.a + t * 1.6) * ca, dy0 = Math.sin(S.el), dz0 = Math.sin(S.a + t * 1.6) * ca * 0.55;
      if (td < 0) {
        const R = S.R * (1 - 0.45 * g) * (1 - 0.5 * col * col);
        bl.add(dx0 * R, dy0 * R, dz0 * R, dx0, dy0, dz0, S.roll + t * 2, S.sz * app, S.e, S.w, 0.25 + 0.9 * g + 0.6 * col, 1, 0);
      } else {
        const R0 = S.R * 0.55 * 0.5, kk = 1.6, s = (1 - Math.exp(-kk * td)) / kk * S.v, k = 1 - sstep(0.55, 1.05, td);
        const sd = spinDir(S.r0, S.r1, td, 3 * td);
        bl.add(dx0 * (R0 + s), dy0 * (R0 + s) - 0.5 * td * td, dz0 * (R0 + s), dx0 + sd[0] * td, dy0 + sd[1] * td, dz0 + sd[2] * td, S.roll, S.sz * k * 1.1, S.e, S.w, 1.6 * Math.exp(-td * 3.5), 1, 0);
      }
    }
    if (td >= 0) {
      if (!boom && FIRE.createExplosion) { boom = FIRE.createExplosion({ mobile: mob, seed: seed + 11 }); ghostTint(boom.obj); boom.obj.scale.setScalar(0.55); obj.add(boom.obj); boom.alive = true; }
      if (boom && boom.alive) { boom.alive = boom.update(td, dt, {}) !== false; boom.obj.visible = boom.alive; }
      burstBolts(ribP, seed + 1, td, { n: mob ? 6 : 8, len: 1.5, w: 0.042, dur: 0.45, mob });
      burstBolts(ribB, seed + 2, td, { n: mob ? 3 : 4, len: 1.2, w: 0.038, dur: 0.4, mob });
      sparkBurst(ribB, seed + 3, td, { n: mob ? 20 : 44, v: 3.6, life: 0.45, len: 0.12, w: 0.011, g: 0.6 });
      sparkBurst(emb, seed + 4, td, { n: mob ? 16 : 34, v: 2.6, life: 0.9, len: 0.07, w: 0.008, g: 0.9 });
      const f = Math.exp(-td * 14); gl.add(0, 0, 0, 0.42 * (0.5 + 0.5 * f), f, 0.7 * f, 0.4 * f, 0.4 * f, 1.0 * f);
    }
    ribP.end(); ribB.end(); gl.end(); rune.end(); bl.end(); emb.end();
    return t < DUR;
  }
  return api(obj, update, () => { for (const h of [main, boom, ...wisps.map(w => w.h)]) if (h && h.dispose) { try { h.dispose(); } catch (e) {} } });
}

// ================== 3. 冰晶雷暴（冰＋雷，3 秒；碎裂 2.25） ==================
// 六把大冰刃在 XY 平面圍成一圈（刃尖朝外）繞 z 軸轉、一把把長出來，根部再斜長出小冰刃；內圈小冰刃反方向快轉。
// 冰刃之間是依序跳的紫白電鏈；後面一個紫色符文環一筆一筆畫出來；核心是一點小白光＋往外噴的冰針（不是一團霧）。
// 2.25 秒全部碎裂：碎冰刃＋黑曜碎片往外飛、放射閃電
export function createIceStorm(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 31, DUR = 3.0, TS = 2.25, RR = 0.72, N = 6, NI = mob ? 4 : 7, NSD = mob ? 1 : 2, NDUST = mob ? 16 : 34;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const mist = Puffs.get(mob ? 8 : 14, { order: 1, oct: 2, shade: [0.4, 0.46, 0.6], soft: 0.15, post: 0.8 }); obj.add(mist.mesh);
  const PER = Math.floor((mob ? 30 : 54) / N);
  const bl = Blades.get(N * (1 + NSD) + NI + N * PER + 4, { order: 2, ea: 0x9a7cff, eb: 0x9fe6ff, va: 0xe0d8ff }); obj.add(bl.mesh);
  const nd = filR(mob ? 500 : 1100, 1, { order: 3 }); obj.add(nd.mesh);
  const rib = Ribbons.get(mob ? 4000 : 8000, { order: 4, mode: 1, core: 0xfcfaff, halo: 0x6a5cff, haloA: 0.6 }); obj.add(rib.mesh);
  const gl = Glows.get(12, { order: 5 }); obj.add(gl.mesh);
  const pos = [], tips = [], inner = [];
  const spin = t => 0.5 * t + 0.55 * t * t;
  const grow = x => x <= 0 ? 0 : x < 1 ? easeOut(x, 3) * 1.12 : 1 + 0.12 * Math.exp(-(x - 1) * 5) * Math.cos((x - 1) * 9);
  function update(t) {
    mist.begin(t); bl.begin(); nd.begin(); rib.begin(); gl.begin();
    const tc = Math.min(t, TS), ang0 = spin(tc); pos.length = 0; tips.length = 0; inner.length = 0;
    const charge = sstep(0.4, 1.6, t), alive = t < TS;
    const step = 0.11, ks = Math.floor(Math.max(0, t - 0.45) / step), hitPh = (Math.max(0, t - 0.45) % step) / step;
    // 後面的符文環
    const rf = sstep(0.05, 0.7, t), rb = (0.45 + 0.6 * charge) * (1 - sstep(TS, TS + 0.2, t));
    runeSeal(rib, 0, 0, -0.12, RR * 1.42, PXY, -ang0 * 0.25, seed, rf, 0.005, rb * 0.45, 6);
    for (let i = 0; i < N; i++) {
      const a = ang0 + i / N * TAU, rs = RNG(seed, i);
      const gi = grow((tc - i * 0.07) / 0.32), len = (0.62 + 0.26 * charge) * gi * (0.92 + 0.16 * rs());
      const r = RR * (0.62 + 0.38 * Math.min(gi, 1)) + 0.025 * Math.sin(t * 3 + i);
      const x = Math.cos(a) * r, y = Math.sin(a) * r, z = 0.1 * Math.sin(t * 2.3 + i * 1.7);
      pos.push([x, y, z]); tips.push([x + Math.cos(a) * len * 0.5, y + Math.sin(a) * len * 0.5, z]);
      if (!alive || gi <= 0) continue;
      const lit = t > 0.45 ? (((ks % N) === i) ? (1 - hitPh) : (((ks - 1) % N) === i ? 0.4 * (1 - hitPh) : 0)) : 0;
      const dz = 0.18 * Math.sin(t * 1.7 + i);
      // 主冰刃：中心在 (x,y,z)、刃尖朝外，繞自己的軸轉
      bl.root(x - Math.cos(a) * len * 0.5, y - Math.sin(a) * len * 0.5, z, Math.cos(a), Math.sin(a), dz, t * (1.6 + 0.5 * rs()) + i, len * 1.05, 0.3 * Math.min(gi, 1.05), 1.5, 0.15 + 0.9 * lit + 0.3 * charge, 1, 1);
      gl.add(tips[i][0], tips[i][1], z, 0.06 + 0.06 * lit, 0.5 * lit, 0.45 * lit, lit, 0.35 * lit, 0.8 * lit);
      for (let k = 0; k < NSD; k++) {
        const sg = k ? -1 : 1, gs = grow((tc - 0.35 - i * 0.07 - k * 0.12) / 0.3); if (gs <= 0) continue;
        const aa = a + sg * (0.45 + 0.15 * rs()), bx = x - Math.cos(a) * 0.12, by = y - Math.sin(a) * 0.12;
        bl.root(bx, by, z, Math.cos(aa), Math.sin(aa), sg * 0.35, -t * 2.2 + k, (0.3 + 0.12 * charge) * gs, 0.18 * Math.min(gs, 1), 1.2, 0.15 + 0.3 * charge, 1, 1);
      }
    }
    for (let j = 0; j < NI; j++) {   // 內圈小冰刃
      const rs = RNG(seed, 50 + j), gi = grow((tc - 0.5 - j * 0.06) / 0.3);
      const a = -ang0 * 1.6 + j / NI * TAU, r = 0.36 + 0.05 * Math.sin(t * 2 + j), tl = 0.5 * Math.sin(j * 2.3);
      const x = Math.cos(a) * r, y = Math.sin(a) * r * Math.cos(tl), z = Math.sin(a) * r * Math.sin(tl) + 0.05;
      inner.push([x, y, z]); if (!alive || gi <= 0) continue;
      const sd = spinDir(rs(), rs(), t, 1.5), s = (0.16 + 0.04 * rs()) * Math.min(gi, 1.1);
      bl.add(x, y, z, sd[0], sd[1], sd[2], 0, s * 1.2, 1.3, 1.1, 0.2 + 0.4 * charge, 1, j % 3 === 0 ? 0 : 1);
    }
    if (t > 0.45 && alive) {   // 電鏈
      const i0 = ks % N, i1 = (ks + 1) % N; const rc = RNG(seed, 100, ks), rfn = RNG(seed, 101, Math.floor(t * 50));
      const f = 1 - 0.6 * hitPh;
      strike(rib, rc, rfn, tips[i0], tips[i1], { lv: mob ? 5 : 6, ro: 0.26, w0: 0.024, w1: 0.018, b0: 2.0 * f, b1: 1.7 * f, br: 1, sp: 0.9, bl: 0.3 }, 1);
      const ring = Math.round(N * charge);
      for (let j = 0; j < ring; j++) {
        const a = (i1 + j) % N, b = (a + 1) % N; if (a === i0) continue;
        const kk = Math.floor(t * 12 + j * 0.31); const rc2 = RNG(seed, 200 + j, kk), rf2 = RNG(seed, 201 + j, Math.floor(t * 50));
        const fl = 0.65 + 0.35 * Math.sin(t * 40 + j * 2);
        strike(rib, rc2, rf2, tips[a], tips[b], { lv: mob ? 4 : 5, ro: 0.28, w0: 0.016, w1: 0.013, b0: 1.4 * fl * charge, b1: 1.3 * fl * charge, br: 0, sp: 1, bl: 0.3 }, 0);
      }
      if (charge > 0.2) for (let j = 0; j < NI; j++) {
        const kk = Math.floor(t * 9 + j * 0.43), ph = (t * 9 + j * 0.43) % 1; if (ph > 0.6 || H(seed, 250 + j, kk) > 0.35 + 0.5 * charge) continue;
        const rc2 = RNG(seed, 260 + j, kk), rf2 = RNG(seed, 261 + j, Math.floor(t * 50));
        const toOut = rc2() < 0.35, b = toOut ? pos[Math.floor(rc2() * N)] : inner[(j + 1) % NI];
        strike(rib, rc2, rf2, inner[j], b, { lv: 4, ro: 0.3, w0: 0.012, w1: 0.009, b0: 1.3 * (1 - ph / 0.6) * charge, b1: 1.0 * charge, br: 0, sp: 1, bl: 0.3 }, 0);
      }
      const ck = 0.2 + 0.4 * charge; gl.add(0, 0, 0.05, 0.1 + 0.06 * charge, 0.55 * ck, 0.6 * ck, ck, 0.35 * ck, 0.7 * charge);
    }
    // 核心：淡淡的冷霧（少量、邊緣切硬）＋一陣陣往外噴的冰針
    for (let j = 0; j < (mob ? 4 : 7); j++) {
      const rs = RNG(seed, 400 + j), a = rs() * TAU + ang0 * (0.8 + 0.6 * rs()), r = 0.06 + 0.2 * rs() * (0.6 + 0.4 * charge);
      const e = sstep(0.1, 0.7, t), sz = (0.08 + 0.06 * rs()) * (0.7 + 0.5 * charge) + (t > TS ? (t - TS) * 0.5 : 0);
      mist.add(Math.cos(a) * r, Math.sin(a) * r, (rs() - 0.5) * 0.2, sz, 0.7, 0.78, 0.92, (0.1 + 0.1 * charge) * e * (1 - sstep(TS + 0.1, DUR, t)), 0.45, 0.55, 1, 0.25 + 0.35 * charge, j * 11, 1.3);
    }
    if (alive) for (let j = 0; j < NDUST; j++) {
      const P0 = 0.55 + 0.35 * H(seed, 470, j), ph0 = t / P0 + H(seed, 471, j), k = Math.floor(ph0), ph = ph0 - k; if (t - ph * P0 < 0.35) continue;
      const rs = RNG(seed, 480 + j, k), d = unit(rs); d[2] *= 0.5; const dn = norm(d), rr = 0.05 + 0.8 * easeOut(ph, 2);
      nd.spark(dn[0] * rr, dn[1] * rr, dn[2] * rr, dn[0], dn[1], dn[2], 0.04 + 0.05 * (1 - ph), 0.005, Math.sin(Math.PI * ph) * (0.7 + 0.6 * charge));
    }
    const ts = t - TS;
    if (ts >= 0) {
      const e = ts / (DUR - TS);
      for (let i = 0; i < N; i++) {
        const a = ang0 + i / N * TAU, c = pos[i];
        for (let j = 0; j < PER; j++) {
          const rs = RNG(seed, 500 + i, j); const d = unit(rs); const out = 1.2 + 1.6 * rs();
          const vx = Math.cos(a) * out * 0.7 + d[0] * 0.8, vy = Math.sin(a) * out * 0.7 + d[1] * 0.8, vz = d[2] * 1.0;
          const kk = 2.2, s = (1 - Math.exp(-kk * ts)) / kk, off = (rs() - 0.5) * 0.3;
          const sd = spinDir(rs(), rs(), ts, 6), sz = (0.08 + 0.12 * rs()) * (1 - sstep(0.5, 1, e));
          bl.add(c[0] + Math.cos(a) * off + vx * s, c[1] + Math.sin(a) * off + vy * s - 0.6 * ts * ts, c[2] + vz * s, sd[0], sd[1], sd[2], 0, sz, 1.1, 1.3, 1.2 * Math.exp(-ts * 5), 1, j % 4 === 0 ? 0 : 1);
        }
        mist.add(c[0] + Math.cos(a) * 0.2 * easeOut(ts / 0.5), c[1] + Math.sin(a) * 0.2 * easeOut(ts / 0.5), c[2], (0.08 + 0.16 * easeOut(e, 2)), 0.78, 0.84, 0.95, 0.35 * (1 - sstep(0.3, 1, e)), 0.5, 0.6, 1, 0.5 * Math.exp(-ts * 5), 70 + i * 3, 1.2);
      }
      const dirs = pos.map(p => norm([p[0], p[1], p[2]])).concat(Array.from({ length: 6 }, (_, j) => unit(RNG(seed, 600 + j))));
      burstBolts(rib, seed + 7, ts, { n: mob ? 9 : 12, len: 1.4, w: 0.034, dur: DUR - TS, mob, dirs });
      sparkBurst(nd, seed + 8, ts, { n: mob ? 14 : 30, v: 3.0, life: 0.6, len: 0.08, w: 0.006, g: 0.5 });
      const f = Math.exp(-ts * 9); gl.add(0, 0, 0, 0.4 * (0.6 + 0.4 * f), 0.75 * f, 0.7 * f, f, 0.5 * f, 1.4 * f);
    }
    mist.end(); bl.end(); nd.end(); rib.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 6. 磁暴岩（雷＋土，3 秒；2.2 吸回、2.45 撞碎） ==================
// 黑色玄武岩被磁力從下方的紫色符文法陣浮起、繞中心轉（岩石上有紫色符文縫）；法陣的七芒星頂點拉出細細的紫線連到大岩石，
// 岩石之間是紫白電弧；2.2 秒被吸向中心，2.45 秒撞碎：黑曜碎片四射＋放射閃電＋暗灰灰燼（概念圖第 4 格）
export function createMagnetRocks(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 41, DUR = 3.0, TP = 2.2, TX = 2.45, NR = mob ? 5 : 7, NP = mob ? 6 : 12, NX = mob ? 22 : 44;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const rune = runeR(mob ? 1400 : 2200, 2); obj.add(rune.mesh);
  const dust = Puffs.get(mob ? 10 : 20, { order: 1, oct: 2, shade: [0.5, 0.48, 0.52], soft: 0.2, post: 1 }); obj.add(dust.mesh);
  const rocksA = Solids.get(G.rockA, NR, 0, { order: 2, hotA: EL2.FUSE.magnet.hotA, hotB: EL2.FUSE.magnet.hotB, crf: 0.8 }); obj.add(rocksA.mesh);
  const bl = Blades.get(NP + NX, { order: 2, ea: 0x9a6cff, va: 0xeee6ff }); obj.add(bl.mesh);
  const rib = Ribbons.get(mob ? 3000 : 7000, { order: 3, mode: 1, core: 0xfcfaff, halo: 0x7a48ff }); obj.add(rib.mesh);
  const gl = Glows.get(8, { order: 4 }); obj.add(gl.mesh);
  const q = new THREE.Quaternion(); const P = [];
  const orb = Array.from({ length: NR + NP }, (_, i) => {
    const r = RNG(seed, i), big = i < NR;
    return { R: big ? 0.66 + 0.28 * r() : 0.4 + 0.65 * r(), inc: (r() - 0.5) * 2.6, node: r() * 6.28, ph: i / (big ? NR : NP) * 6.28 + r() * 0.5, w: (big ? 1.1 : 1.6) * (0.8 + 0.4 * r()), sz: big ? 0.17 + 0.1 * r() : 0.05 + 0.04 * r(), y0: -0.9 - 0.3 * r(), del: r() * 0.3, sx: 0.8 + 0.4 * r(), sy: 0.75 + 0.4 * r(), r0: r(), r1: r() };
  });
  function rockPos(o, t, out) {
    const rise = easeOut(clamp((t - o.del) / 0.7, 0, 1), 3);
    let R = o.R * (0.35 + 0.65 * rise); const w = o.w;
    let ang = o.ph + w * t + 0.8 * Math.max(0, t - 1.6) ** 2;
    if (t > TP) { const g = clamp((t - TP) / (TX - TP), 0, 1); R *= 1 - g * g * 0.92; ang += 3 * g * g; }
    const ca = Math.cos(ang), sa = Math.sin(ang); let x = ca * R, y = 0, z = sa * R;
    const ci = Math.cos(o.inc), si = Math.sin(o.inc); [y, z] = [-z * si, z * ci];
    const cn = Math.cos(o.node), sn = Math.sin(o.node); [x, z] = [x * cn - z * sn, x * sn + z * cn];
    y += 0.05 * Math.sin(t * 2.2 + o.ph * 3);
    y = lerp(o.y0, y, rise);
    out[0] = x; out[1] = y; out[2] = z; return out;
  }
  const RY = -0.9, RRn = 1.0;
  function update(t) {
    dust.begin(t); rocksA.begin(); bl.begin(); rib.begin(); gl.begin(); rune.begin(); P.length = 0;
    const charge = sstep(0.3, 1.2, t);
    // 下方的符文法陣（浮在空中的平面，不是地面）：畫出 → 蓄力變亮 → 撞碎後熄掉
    const rf = sstep(0, 0.6, t), rb = (0.5 + 0.5 * charge) * (1 - sstep(TX, TX + 0.35, t)) * (0.9 + 0.1 * Math.sin(t * 23));
    runeSeal(rune, 0, RY, 0, RRn, PXZ, t * 0.3, seed, rf, 0.006, rb * 0.75, 7);
    if (t < TX) {
      for (let i = 0; i < NR + NP; i++) {
        const o = orb[i], p = rockPos(o, t, [0, 0, 0]); P.push(p);
        if (i < NR) {
          const rs = RNG(seed, 50 + i); tumble(q, rs, t, 0.5);
          rocksA.add(p[0], p[1], p[2], q, o.sz * o.sx, o.sz * o.sy, o.sz, 0.16, 0.15, 0.17, 1, 0.025 + 0.035 * charge * (0.7 + 0.3 * Math.sin(t * 13 + i)), i * 5 + 2, 0, 0.05 * charge * (0.6 + 0.4 * Math.sin(t * 30 + i * 2)));
        } else { const sd = spinDir(o.r0, o.r1, t, 1.2); bl.add(p[0], p[1], p[2], sd[0], sd[1], sd[2], 0, o.sz * 1.3, 1.1, 1.3, 0.25 + 0.5 * charge, 1, 0); }
      }
      // 法陣頂點 → 大岩石的細紫線（磁力線）
      if (t < TP + 0.1) for (let i = 0; i < NR; i++) {
        const a = t * 0.3 * -0.5 + (i % 7) / 7 * TAU, f = charge * (0.55 + 0.45 * Math.sin(t * 17 + i * 1.7)) * (1 - sstep(TP - 0.1, TP + 0.1, t));
        if (f < 0.02) continue; _RB[0] = Math.cos(a) * RRn * 0.85; _RB[1] = RY; _RB[2] = Math.sin(a) * RRn * 0.85; _RB[3] = P[i][0]; _RB[4] = P[i][1]; _RB[5] = P[i][2];
        rune.line(_RB, 0.005, 0.004, 0.9 * f, 0.5 * f, 2);
      }
      for (let i = 0; i < NR; i++) {
        const j = (i + 1) % NR; const kk = Math.floor(t * 11 + i * 0.29), ph = (t * 11 + i * 0.29) % 1;
        const on = H(seed, 70 + i, kk) < 0.75 * charge + 0.1; if (!on || t < 0.35) continue;
        const rc = RNG(seed, 71 + i, kk), rfn = RNG(seed, 72 + i, Math.floor(t * 45)), f = (1 - ph * 0.6) * charge;
        const a = P[i], b = P[j], da = norm([b[0] - a[0], b[1] - a[1], b[2] - a[2]]);
        const sa = orb[i].sz * 0.8, sb = orb[j].sz * 0.8;
        strike(rib, rc, rfn, [a[0] + da[0] * sa, a[1] + da[1] * sa, a[2] + da[2] * sa], [b[0] - da[0] * sb, b[1] - da[1] * sb, b[2] - da[2] * sb], { lv: mob ? 5 : 6, ro: 0.3, w0: 0.024, w1: 0.018, b0: 1.6 * f, b1: 1.4 * f, br: mob ? 1 : 2, sp: 1, bl: 0.35 }, 1);
      }
      for (let j = 0; j < (mob ? 2 : 4); j++) {
        const kk = Math.floor(t * 8 + j * 0.37), ph = (t * 8 + j * 0.37) % 1; if (ph > 0.5 || t < 0.5) continue;
        const rc = RNG(seed, 90 + j, kk), rfn = RNG(seed, 91 + j, Math.floor(t * 45)); const a = P[Math.floor(rc() * NR)];
        strike(rib, rc, rfn, [0, 0, 0], a, { lv: 5, ro: 0.3, w0: 0.022, w1: 0.01, b0: 1.5 * (1 - ph * 2) * charge, b1: 0.9 * charge, br: 1, sp: 1.1, bl: 0.4 }, 1);
      }
      const pu = (0.8 + 0.2 * Math.sin(t * 27)) * charge, pull = t > TP ? sstep(TP, TX, t) : 0;
      gl.add(0, 0, 0, 0.08 + 0.08 * pull, pu, 0.9 * pu, pu, 0.5 * pu, 1.1 * pu + pull);
    }
    const tx = t - TX;
    if (tx >= 0) {
      const e = tx / (DUR - TX);
      for (let i = 0; i < NX; i++) {
        const rs = RNG(seed, 800 + i); const d = unit(rs); const v = 1.8 + 2.2 * rs(), k = 1.4, s = 0.08 + (1 - Math.exp(-k * tx)) / k * v;
        const sd = spinDir(rs(), rs(), tx, 5), sz = (0.08 + 0.12 * rs()) * (1 - sstep(0.7, 1, e));
        bl.add(d[0] * s, d[1] * s - 1.4 * tx * tx, d[2] * s, d[0] + sd[0] * 0.6, d[1] + sd[1] * 0.6, d[2] + sd[2] * 0.6, rs() * TAU, sz, 1 + 0.6 * rs(), 0.9 + 0.5 * rs(), 1.3 * Math.exp(-tx * 4), 1, 0);
      }
      for (let j = 0; j < (mob ? 6 : 12); j++) {
        const rs = RNG(seed, 900 + j); const d = unit(rs); const v = 1.0 + 1.4 * rs(), s = 0.1 + (1 - Math.exp(-2.5 * tx)) / 2.5 * v;
        dust.add(d[0] * s, d[1] * s + 0.1 * tx, d[2] * s, (0.06 + 0.14 * easeOut(tx / 0.5)) * (0.6 + 0.6 * rs()), 0.3, 0.29, 0.31, 0.55 * (1 - sstep(0.25, 1, e)), 0.6, 0.4, 1, 0.5 * Math.exp(-tx * 6), j * 7, 1);
      }
      burstBolts(rib, seed + 5, tx, { n: mob ? 5 : 8, len: 1.2, w: 0.034, dur: DUR - TX, mob });
      const f = Math.exp(-tx * 9); gl.add(0, 0, 0, 0.45 * (0.6 + 0.4 * f), 0.85 * f, 0.75 * f, f, 0.5 * f, 1.5 * f);
    }
    dust.end(); rocksA.end(); bl.end(); rib.end(); gl.end(); rune.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 4. 熔岩爆（火＋土，4 秒；原點＝地面；高峰 0.3） ==================
// 地面上方浮著一個橘色符文法陣；中間一圈燒紅刃緣的黑曜巨板從地面斜斜刺出、往中間靠成一座尖帳（概念圖第 5 格），
// 縫裡往上噴細亮的熔岩光絲＋熔岩塊（拋物線、落地攤平冷卻）＋開場炸飛的玄武岩塊＋往上飄的餘燼與暗色灰燼
export function createLavaBurst(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 51, DUR = 4.0, NB = mob ? 14 : 28, NK = mob ? 5 : 8, NS1 = mob ? 6 : 9, NS2 = mob ? 5 : 9;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const rune = runeR(mob ? 1400 : 2000, 0); obj.add(rune.mesh);
  const smoke = Puffs.get(mob ? 10 : 18, { order: 1, oct: 2, shade: [0.42, 0.4, 0.42], soft: 0.2, post: 1 }); obj.add(smoke.mesh);
  const bl = Blades.get(NS1 + NS2 + 2, { order: 2, ea: 0xff5210, va: 0xffb060 }); obj.add(bl.mesh);
  const blobs = Solids.get(G.drop, NB, 0, { order: 3, hotA: EL2.FUSE.lava.hotA, hotB: EL2.FUSE.lava.hotB, crf: 0.45, smooth: true }); obj.add(blobs.mesh);
  const chunks = Solids.get(G.rockA, NK, 0, { order: 3, hotA: 0xd8280a, hotB: 0xffc060, crf: 0.6 }); obj.add(chunks.mesh);
  const emb = filR(mob ? 1400 : 3000, 0, { order: 4 }); obj.add(emb.mesh);
  const gl = Glows.get(4, { order: 5 }); obj.add(gl.mesh);
  const q = new THREE.Quaternion();
  const GR = 6.0, TRP = new Array(18).fill(0), TRW = new Array(6).fill(0), TRB = new Array(6).fill(0);
  const fade = t => 1 - sstep(3.4, DUR, t);
  function blob(i) { const r = RNG(seed, i); const a = r() * 6.28, h = 0.35 + 1.0 * r(); return { t0: 0.12 + (i / NB) * 2.9 + 0.08 * r(), vx: Math.cos(a) * h, vz: Math.sin(a) * h, vy: 3.0 + 1.7 * r(), sz: 0.025 + 0.03 * r(), r }; }
  const BL = Array.from({ length: NB }, (_, i) => blob(i));
  // 巨板：內圈往中間傾（尖帳）、外圈較矮往外傾
  const SL = [];
  for (let k = 0; k < NS1 + NS2; k++) {
    const r = RNG(seed, 700 + k), inner = k < NS1, a = (inner ? k / NS1 : (k - NS1) / NS2 + 0.5 / NS2) * TAU + (r() - 0.5) * 0.4;
    const rad = inner ? 0.2 + 0.18 * r() : 0.62 + 0.3 * r(), lean = inner ? -(0.45 + 0.35 * r()) : 0.35 + 0.4 * r();
    const z = Math.sin(a) * rad, front = z > 0.25 ? 0.65 : 1;   // 朝鏡頭那側矮一點（不擋視線）
    SL.push({ x: Math.cos(a) * rad, z, d: [Math.cos(a) * Math.sin(lean), Math.cos(lean), Math.sin(a) * Math.sin(lean)], L: (inner ? 0.85 + 0.35 * r() : 0.4 + 0.25 * r()) * front, sz: inner ? 0.42 + 0.1 * r() : 0.28 + 0.08 * r(), w: 1.8 + 0.8 * r(), roll: a + Math.PI / 2 + (r() - 0.5) * 0.5, t0: 0.04 + (inner ? 0.03 * k : 0.12 + 0.02 * k), ph: r() * 6 });
  }
  function update(t) {
    smoke.begin(t); bl.begin(); blobs.begin(); chunks.begin(); emb.begin(); gl.begin(); rune.begin();
    const F = fade(t);
    // 浮在地面上方的法陣（0.3 秒畫出，最後 0.6 秒熄掉）
    runeSeal(rune, 0, 0.025, 0, 1.3, PXZ, t * 0.12, seed, sstep(0, 0.3, t), 0.007, (0.5 + 0.1 * Math.sin(t * 9)) * F, 7);
    const act = sstep(0.08, 0.25, t) * (1 - sstep(3.0, 3.5, t));
    // 黑曜巨板：刺出（0.14 秒、彈一下）→ 刃緣燒紅、縫在呼吸 → 最後沉下去（縮小）
    for (let k = 0; k < SL.length; k++) {
      const S = SL[k], te = t - S.t0; if (te < 0) continue;
      const g = clamp(te / 0.14, 0, 1), gr = g < 1 ? easeOut(g, 3) * 1.08 : 1 + 0.08 * Math.exp(-(te - 0.14) * 10) * Math.cos((te - 0.14) * 28);
      const k2 = 1 - sstep(3.3, 3.9, t), hot = (0.55 + 0.25 * Math.sin(t * 5 + S.ph)) * (0.5 + 0.5 * act) + 0.5 * Math.exp(-te * 3);
      bl.root(S.x, -0.04, S.z, S.d[0], S.d[1], S.d[2], S.roll, S.L * gr * k2, S.sz, S.w, hot, 1, 0);
    }
    // 縫裡往上噴的細亮熔岩光絲（取代以前的熔岩柱）
    const NJ = mob ? 12 : 26;
    for (let i = 0; i < NJ; i++) {
      const P0 = 0.4 + 0.3 * H(seed, 60, i), ph0 = t / P0 + H(seed, 61, i), kq = Math.floor(ph0), ph = ph0 - kq;
      const rs = RNG(seed, 62 + i, kq), a = rs() * TAU, sp = 0.05 + 0.25 * rs(), h = (0.9 + 0.7 * rs()) * act; if (h < 0.05) continue;
      const y = 0.08 + h * easeOut(ph, 1.6), x = Math.cos(a) * (0.03 + sp * ph), z = Math.sin(a) * (0.03 + sp * ph);
      emb.spark(x, y, z, Math.cos(a) * sp, h * (1 - ph) + 0.3, Math.sin(a) * sp, 0.08 + 0.12 * (1 - ph), 0.008 + 0.006 * rs(), (1 - ph) * 1.6 * F);
    }
    const pu = 0.85 + 0.15 * Math.sin(t * 17);
    gl.add(0, 0.12, 0, 0.16 * act, 1 * pu * act, 0.5 * pu * act, 0.12 * act, 0.4 * act, 0.5 * act);
    for (let i = 0; i < NB; i++) {   // 熔岩塊
      const b = BL[i], tt = t - b.t0; if (tt < 0) continue;
      const tl = 2 * b.vy / GR, land = tt > tl, te = Math.min(tt, tl);
      const x = b.vx * te, z = b.vz * te, y = Math.max(0, b.vy * te - 0.5 * GR * te * te);
      const after = land ? tt - tl : 0; if (after > 0.9) continue;
      const cool = land ? 0.85 - 0.5 * (after / 0.9) : 1 - 0.1 * (te / tl), a = land ? 1 - sstep(0.4, 0.9, after) : 1;
      if (!land) {
        const vy = b.vy - GR * te, vl = Math.hypot(b.vx, vy, b.vz);
        q.setFromUnitVectors(_v.set(0, 1, 0), _v2.set(b.vx / vl, vy / vl, b.vz / vl));
        blobs.add(x, y, z, q, b.sz, b.sz * (1 + 0.12 * vl), b.sz, 0.12, 0.05, 0.04, a * F, cool, i);
        const P = TRP, W = TRW, Bv = TRB; const NS = 6;
        for (let k = 0; k < NS; k++) { const tk = Math.max(0, te - k * 0.035); P[k * 3] = b.vx * tk; P[k * 3 + 1] = Math.max(0, b.vy * tk - 0.5 * GR * tk * tk); P[k * 3 + 2] = b.vz * tk; W[k] = b.sz * 0.35 * (1 - k / NS); Bv[k] = 1.3 * (1 - k / NS) * F; }
        emb.curve(P, W, Bv);
      } else { q.identity(); const sp2 = 1 + 0.6 * sstep(0, 0.12, after); blobs.add(x, 0.01, z, q, b.sz * 1.5 * sp2, b.sz * 0.35, b.sz * 1.5 * sp2, 0.12, 0.05, 0.04, a * F, cool, i); }
    }
    for (let i = 0; i < NK; i++) {   // 開場炸飛的玄武岩塊
      const r = RNG(seed, 200 + i), a0 = r() * 6.28, h = 0.8 + 0.9 * r(), vy = 2.4 + 1.6 * r(), tt = t - 0.1 - 0.05 * r(); if (tt < 0) continue;
      const tl = 2 * vy / GR, te = Math.min(tt, tl), after = Math.max(0, tt - tl);
      const x = Math.cos(a0) * (0.15 + h * te), z = Math.sin(a0) * (0.15 + h * te), y = Math.max(0, vy * te - 0.5 * GR * te * te);
      tumble(q, r, te, 2.5); const s = (0.07 + 0.07 * r()) * (1 - sstep(2.8, 3.4, t));
      chunks.add(x, y + s * 0.6, z, q, s * 1.2, s, s * 1.1, 0.13, 0.12, 0.12, F, 0.5 - 0.25 * clamp(after / 2, 0, 1), i * 3);
    }
    for (let j = 0; j < (mob ? 10 : 18); j++) {   // 暗色灰燼雲（邊緣切硬、底部被熔岩映紅）
      const rs = RNG(seed, 400 + j); const t0 = 0.2 + j / (mob ? 10 : 18) * 2.6, tt = t - t0; if (tt < 0) continue; const life = 1.5 + 0.6 * rs(), e = tt / life; if (e >= 1) continue;
      const a = rs() * 6.28, rr = 0.08 + 0.3 * e * rs();
      const y = 0.5 + (0.5 + 0.3 * rs()) * tt + 0.1 * tt * tt, x = Math.cos(a) * rr + 0.1 * tt, z = Math.sin(a) * rr;
      smoke.add(x, y, z, (0.1 + 0.24 * easeOut(e, 2)) * (0.7 + 0.5 * rs()), 0.2, 0.19, 0.19, 0.6 * sstep(0, 0.12, e) * (1 - sstep(0.5, 1, e)) * F, 1, 0.35, 0.08, 0.7 * Math.exp(-tt * 2.2), j * 9 + 1, 1);
    }
    for (let i = 0; i < (mob ? 14 : 30); i++) {   // 餘燼
      const P0 = 0.5 + 0.4 * H(seed, i, 1), ph0 = t / P0 + H(seed, i, 2), k = Math.floor(ph0), ph = ph0 - k; if (t - ph * P0 < 0.15 || t > 3.3) continue;
      const rs = RNG(seed, i, k, 3), a = rs() * 6.28, h = 0.3 + 0.8 * rs(), vy = 2 + 2.5 * rs(), tt = ph * P0;
      const x = Math.cos(a) * h * tt, z = Math.sin(a) * h * tt, y = 0.05 + vy * tt - 2.5 * tt * tt; if (y < 0) continue;
      emb.spark(x, y, z, Math.cos(a) * h, vy - 5 * tt, Math.sin(a) * h, 0.03, 0.007, (1 - ph) * 1.4 * F);
    }
    smoke.end(); bl.end(); blobs.end(); chunks.end(); emb.end(); gl.end(); rune.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 5. 冰岩崩（冰＋土，3 秒；原點＝地面；2.3 碎裂） ==================
// 冰刃一叢叢從中心往外放射刺出（中間最高、外圈矮、往外傾；朝鏡頭那側矮一點），地面上方浮著一個青色符文法陣；
// 刺出時炸起黑色碎石、根部冒少量寒氣與冰針；2.3 秒全部碎裂：碎冰刃＋黑曜碎片＋青色光絲往外噴（概念圖第 6 格）
export function createGlacier(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 61, DUR = 3.0, TS = 2.3;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const SPOTS = [[0, 0, 0]]; const N1 = 6, N2 = mob ? 4 : 8;
  for (let i = 0; i < N1; i++) SPOTS.push([0.55, i / N1 * TAU + 0.3, 1]);
  for (let i = 0; i < N2; i++) SPOTS.push([1.1, i / N2 * TAU + 0.05, 2]);
  const NC = SPOTS.length, NRK = mob ? 22 : 40, NSH = mob ? 50 : 100;
  const rune = runeR(mob ? 1400 : 2000, 1); obj.add(rune.mesh);
  const dust = Puffs.get(mob ? 16 : 32, { order: 1, oct: 2, shade: [0.46, 0.5, 0.6], soft: 0.2, post: 0.8 }); obj.add(dust.mesh);
  const bl = Blades.get(NC * 4 + NRK + NSH, { order: 3, ea: 0x6fd0ff, eb: 0x9fe6ff, va: 0xd0f4ff }); obj.add(bl.mesh);
  const nd = filR(mob ? 600 : 1300, 1, { order: 4 }); obj.add(nd.mesh);
  const gl = Glows.get(NC + 2, { order: 5, hot: 0xf4fbff }); obj.add(gl.mesh);
  const CL = SPOTS.map(([rr, an, ring], c) => {
    const r = RNG(seed, c), a = an + (r() - 0.5) * 0.35, rad = rr * (0.85 + 0.3 * r());
    const x = Math.cos(a) * rad, z = Math.sin(a) * rad, front = z > 0.2 ? 0.55 : 1, lk = z > 0.2 ? 0.4 : 1;
    const H0 = ring === 0 ? 1.05 + 0.2 * r() : ring === 1 ? 0.55 + 0.4 * r() : 0.3 + 0.3 * r();
    const sp = []; const n = ring === 0 ? 4 : 2 + (r() < 0.5 ? 1 : 0);
    for (let k = 0; k < n; k++) {
      const main = k === 0, sa = main ? a : a + (r() - 0.5) * 2.4;
      const lean = (ring === 0 && main ? (r() - 0.5) * 0.15 : main ? 0.18 + 0.12 * ring + 0.15 * r() : 0.45 + 0.4 * r()) * lk;
      sp.push({ ox: main ? 0 : Math.cos(sa) * 0.08, oz: main ? 0 : Math.sin(sa) * 0.08, d: [Math.cos(sa) * Math.sin(lean), Math.cos(lean), Math.sin(sa) * Math.sin(lean)],
        h: (main ? H0 : H0 * (0.35 + 0.35 * r())) * front, w: (main ? (ring === 0 ? 0.17 : 0.12) + 0.04 * r() : 0.05 + 0.04 * r()) * (front < 1 ? 0.7 : 1), dl: main ? 0 : 0.03 + 0.07 * r(), rot: r() * 6.28 });
    }
    return { x, z, te: 0.06 + rr * 0.28 + 0.05 * r(), sp, r, ring };
  });
  function update(t) {
    dust.begin(t); bl.begin(); nd.begin(); gl.begin(); rune.begin();
    const ts = t - TS, RF = 1 - sstep(2.5, DUR, t);
    runeSeal(rune, 0, 0.02, 0, 1.45, PXZ, -t * 0.15, seed, sstep(0, 0.35, t), 0.007, 0.55 * RF, 8);
    for (let c = 0; c < NC; c++) {
      const C = CL[c], tt = t - C.te; if (tt < 0) continue;
      const creep = 1 + 0.1 * sstep(0.3, TS, tt);
      const glint = Math.pow(Math.max(0, Math.sin(t * 2.2 - Math.hypot(C.x, C.z) * 3 + c)), 12);
      if (ts < 0) for (let k = 0; k < C.sp.length; k++) {
        const S = C.sp[k], tk = tt - S.dl; if (tk < 0) continue;
        const g = clamp(tk / 0.16, 0, 1), grow = g < 1 ? easeOut(g, 3) * 1.08 : 1 + 0.08 * Math.exp(-(tk - 0.16) * 12) * Math.cos((tk - 0.16) * 30);
        const L = S.h * Math.min(grow, 1.1) * creep * 1.15;
        bl.root(C.x + S.ox, -0.03, C.z + S.oz, S.d[0], S.d[1], S.d[2], S.rot, L, Math.min(L / 1.3, S.w * 2.6), 1.9, 0.15 + 0.6 * Math.exp(-tk * 6) + 0.6 * glint, 1, 1);
      }
      if (tt < 0.06 && ts < 0) gl.add(C.x, 0.08, C.z, 0.14, 0.6, 0.75, 0.9, 0.4, 0.5);
      const per = Math.floor(NRK / NC);   // 刺出時炸起的黑色碎石
      for (let j = 0; j < per; j++) {
        const rs = RNG(seed, 100 + c, j); const a = rs() * 6.28, h = 0.3 + 0.8 * rs(), vy = 1.6 + 1.8 * rs(), tj = tt - 0.02 * rs(); if (tj < 0) continue;
        const tl = 2 * vy / 7.5, te = Math.min(tj, tl), after = tj - tl; if (after > 0.5) continue;
        const sd = spinDir(rs(), rs(), te, 6), s = (0.035 + 0.05 * rs()) * (after > 0 ? 1 - after / 0.5 : 1);
        bl.add(C.x + Math.cos(a) * h * te, Math.max(0.01, vy * te - 3.75 * te * te), C.z + Math.sin(a) * h * te, sd[0], sd[1], sd[2], 0, s, 0.8, 1.1, 0, 1, 0);
      }
      if (ts < 0) {   // 刺出時的雪霧（少量）＋停留時往上飄的冰針
        const rs = RNG(seed, 300 + c), a = rs() * 6.28, life = 0.9 + 0.5 * rs(), e = tt / life;
        if (e < 1 && (C.ring < 2 || !mob)) { const s = 0.06 + 0.26 * easeOut(e, 2) * (0.5 + 0.5 * rs());
          dust.add(C.x + Math.cos(a) * s, 0.05 + 0.18 * e * rs(), C.z + Math.sin(a) * s, (0.07 + 0.15 * easeOut(e)) * (0.7 + 0.5 * rs()), 0.82, 0.86, 0.92, 0.45 * sstep(0, 0.08, e) * (1 - sstep(0.4, 1, e)), 0, 0, 0, 0, c * 3, 1); }
        const P0 = 0.9 + 0.5 * rs(), ph = ((tt + rs() * P0) % P0) / P0;
        if (tt > 0.4) nd.spark(C.x + Math.cos(a) * 0.12, 0.05 + 0.45 * ph, C.z + Math.sin(a) * 0.12, 0, 1, 0, 0.05, 0.005, Math.sin(Math.PI * ph) * 1.1);
      }
    }
    if (ts >= 0) {   // 全部碎裂
      const e = ts / (DUR - TS), per = Math.floor(NSH / NC);
      for (let c = 0; c < NC; c++) {
        const C = CL[c], S = C.sp[0], dir = norm([C.x + 0.001, 0, C.z]);
        for (let j = 0; j < per; j++) {
          const rs = RNG(seed, 500 + c, j); const hy = rs() * S.h, d = unit(rs); const v = 0.6 + 1.5 * rs();
          const x = C.x + S.d[0] * hy + (d[0] * 0.7 + dir[0] * 0.6) * v * ts, z = C.z + S.d[2] * hy + (d[2] * 0.7 + dir[2] * 0.6) * v * ts, y = Math.max(0.02, hy * 0.9 + (d[1] * 0.5 + 0.5) * v * ts - 3.5 * ts * ts);
          const sd = spinDir(rs(), rs(), ts, 7), sz = (0.06 + 0.09 * rs()) * (1 - sstep(0.55, 1, e)) * (0.7 + S.h * 0.4);
          bl.add(x, y, z, sd[0], sd[1], sd[2], 0, sz, 1.2, 0.9, 1.0 * Math.exp(-ts * 6), 1, j % 5 === 0 ? 0 : 1);
        }
        if (C.ring < 2 || !mob) { const rs = RNG(seed, 700 + c), s = 0.05 + 0.35 * easeOut(ts / 0.5, 2) * (0.5 + 0.5 * rs());
          dust.add(C.x + dir[0] * s, 0.1 + S.h * (0.25 + 0.5 * rs()) + 0.15 * ts, C.z + dir[2] * s, (0.07 + 0.15 * easeOut(e, 2)) * (0.7 + 0.5 * rs()), 0.88, 0.92, 0.98, 0.3 * (1 - sstep(0.3, 1, e)), 0.55, 0.7, 1, 0.35 * Math.exp(-ts * 5), c * 7 + 60, 1.1); }
      }
      sparkBurst(nd, seed + 9, ts, { n: mob ? 18 : 40, v: 2.8, life: 0.55, len: 0.1, w: 0.007, g: 0.6, c: [0, 0.45, 0], up: 0.6 });
      const f = Math.exp(-ts * 9); gl.add(0, 0.45, 0, 0.35, 0.7 * f, 0.8 * f, 0.9 * f, 0.35 * f, 0.8 * f);
    }
    dust.end(); bl.end(); nd.end(); gl.end(); rune.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 7. 巨岩爆（土＋土，2.5 秒；1.0 秒炸開；浮在空中，不碰地面） ==================
// 一顆浮在空中的玄武岩（2 號土系的元素球）越脹越大、抖動，表面裂出琥珀色的分岔細裂紋（不封閉、不畫圈），
// 然後整顆炸開（2 號土系的爆炸）＋黑曜碎片四射＋琥珀光絲＋暗灰灰燼雲。
// 使用者不要「O 形圈」：土系球本身的平面切割縫關掉、2 號土系球的符文星盤整個藏起來
export function createQuake(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 71, DUR = 2.5, TB = 1.0;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const rock = EARTH.createOrb({ mobile: mob, seed }); obj.add(rock.obj);
  let rockMesh = null; const hide = [];
  rock.obj.traverse(o => {
    const u = o.material && o.material.uniforms; if (!u) return;
    if (u.uCrack) { u.uCrack.value = 0; rockMesh = rockMesh || o; }
    // 符文星盤（O 形圈）：非 instanced、glint 材質 mode 1 的那個網格 → 把它的父群組關掉（網格自己的 visible 每格會被土系模組重設）
    if (!o.isInstancedMesh && u.uMode && u.uMode.value === 1 && o.parent && o.parent !== rock.obj) hide.push(o.parent);
  });
  for (const g of hide) g.visible = false;
  const BB = new THREE.Box3(); if (rockMesh) { rockMesh.geometry.computeBoundingBox(); BB.copy(rockMesh.geometry.boundingBox); } else BB.set(_v.set(-0.38, -0.36, -0.36), _v2.set(0.38, 0.36, 0.36));
  const crkG = new THREE.Group(); rock.obj.add(crkG);
  const crk = Ribbons.get(mob ? 700 : 1600, { order: 35, mode: 1, core: EL2.FUSE.quake.core, halo: EL2.FUSE.quake.halo, ink: EL2.FUSE.quake.ink, coreW: 0.3, haloA: 0.7, wk: 1.0, minPx: 1.1, face: true }); crkG.add(crk.mesh);
  const dust = Puffs.get(mob ? 16 : 34, { order: 36, oct: 2, shade: [0.45, 0.43, 0.42], soft: 0.2, post: 1 }); obj.add(dust.mesh);
  const NP = mob ? 18 : 36;
  const bl = Blades.get(NP, { order: 34, ea: 0xff8a2a, va: 0xffc070 }); obj.add(bl.mesh);
  const emb = filR(mob ? 500 : 1100, 4, { order: 40 }); obj.add(emb.mesh);
  const gl = Glows.get(4, { order: 41, hot: 0xfff0d8 }); obj.add(gl.mesh);
  const walk = (r, p0, d0, n, stp) => {
    let p = norm(p0), t0 = norm(d0); const P = [p];
    for (let k = 0; k < n; k++) {
      const j = unit(r); let tx = t0[0] + j[0] * 0.55, ty = t0[1] + j[1] * 0.55, tz = t0[2] + j[2] * 0.55;
      const dd = tx * p[0] + ty * p[1] + tz * p[2]; tx -= dd * p[0]; ty -= dd * p[1]; tz -= dd * p[2]; t0 = norm([tx, ty, tz]);
      p = norm([p[0] + t0[0] * stp, p[1] + t0[1] * stp, p[2] + t0[2] * stp]); P.push(p);
    }
    return P;
  };
  const CR = Array.from({ length: mob ? 5 : 8 }, (_, i) => {
    const r = RNG(seed, 30 + i), p0 = unit(r), d0 = unit(r), main = walk(r, p0, d0, 9 + Math.floor(r() * 4), 0.11);
    const br = []; for (let k = 0; k < 1 + (r() < 0.5 ? 1 : 0); k++) { const at = 2 + Math.floor(r() * (main.length - 4)); br.push({ at, P: walk(r, main[at], unit(r), 4 + Math.floor(r() * 3), 0.09) }); }
    return { main, br, t0: 0.12 + i * 0.07 + 0.06 * r() };
  });
  const RS = 0.93, SX = (BB.max.x - BB.min.x) / 2 * RS, SY = (BB.max.y - BB.min.y) / 2 * RS, SZ = (BB.max.z - BB.min.z) / 2 * RS, CX = (BB.max.x + BB.min.x) / 2, CY = (BB.max.y + BB.min.y) / 2, CZ = (BB.max.z + BB.min.z) / 2;
  const flat = (P, n, out) => { out.length = 0; for (let k = 0; k < n; k++) out.push(CX + P[k][0] * SX, CY + P[k][1] * SY, CZ + P[k][2] * SZ); return out; };
  const tmp = [];
  const st = { flying: false, heat: 0.3 }; let boom = null, last = 0;
  function update(t) {
    const dt = Math.max(0, Math.min(0.05, t - last)); last = t;
    crk.begin(); dust.begin(t); bl.begin(); emb.begin(); gl.begin();
    if (t < TB) {
      const g = t / TB, sh = 0.035 * g * g;
      rock.obj.visible = true; rock.obj.scale.setScalar(0.55 + 0.32 * easeOut(g, 2) + 0.03 * Math.sin(t * 40) * g);
      rock.obj.position.set(sh * Math.sin(t * 61), 0.15 + sh * Math.sin(t * 47 + 1), sh * Math.sin(t * 53 + 2)); st.heat = 0.3 + 0.6 * g; rock.update(t, dt, st);
      for (const h of hide) h.visible = false;
      crkG.rotation.set(Math.sin(t * 0.71) * 0.09, t * 0.35, Math.sin(t * 0.53) * 0.07);
      const fl = 0.85 + 0.15 * Math.sin(t * 37) + 0.25 * sstep(0.75, 1, g) * Math.sin(t * 71);
      for (const C of CR) {
        const e = clamp((t - C.t0) / 0.45, 0, 1); if (e <= 0) continue;
        const n = Math.max(2, Math.round(C.main.length * easeOut(e, 2))), b = (0.9 + 1.3 * g) * fl;
        crk.line(flat(C.main, n, tmp), 0.008, 0.003, b, b * 0.5);
        for (const B of C.br) { if (B.at >= n - 1) continue; const eb = clamp((n - B.at) / 4, 0, 1), nb = Math.max(2, Math.round(B.P.length * eb)); crk.line(flat(B.P, nb, tmp), 0.005, 0.002, b * 0.8, b * 0.3); }
      }
      // 快爆的時候從裂縫冒出的細亮光絲（往外、很短）
      const pg = sstep(0.55, 1, g);
      for (let i = 0; i < (mob ? 6 : 12); i++) {
        const P0 = 0.25 + 0.15 * H(seed, 90, i), ph0 = t / P0 + H(seed, 91, i), kq = Math.floor(ph0), ph = ph0 - kq, rs = RNG(seed, 92 + i, kq), d = unit(rs), R0 = 0.33 * rock.obj.scale.x;
        emb.spark(rock.obj.position.x + d[0] * (R0 + 0.15 * ph), rock.obj.position.y + d[1] * (R0 + 0.15 * ph), rock.obj.position.z + d[2] * (R0 + 0.15 * ph), d[0], d[1], d[2], 0.05, 0.006, (1 - ph) * 1.4 * pg);
      }
      gl.add(rock.obj.position.x, rock.obj.position.y, 0.2, 0.14 * pg, 0.9 * pg, 0.5 * pg, 0.2 * pg, 0.3 * pg, 0);
    } else {
      rock.obj.visible = false;
      if (!boom) { boom = EARTH.createExplosion({ mobile: mob, seed: seed + 5 }); boom.obj.scale.setScalar(1.6); boom.obj.position.y = 0.15; obj.add(boom.obj); boom.alive = true; }
      if (boom.alive) { boom.alive = boom.update(t - TB, dt, {}) !== false; boom.obj.visible = boom.alive; }
      const tb = t - TB, e = tb / (DUR - TB), F = 1 - sstep(0.55, 1, e);
      const f = Math.exp(-tb * 11); gl.add(0, 0.15, 0.2, 0.45 * (0.5 + 0.5 * f), 1 * f, 0.62 * f, 0.3 * f, 0.45 * f, 1.3 * f);
      const ND = mob ? 5 : 10;   // 暗灰灰燼雲（量少：主體是 2 號土系的爆炸）
      for (let j = 0; j < ND; j++) {
        const rs = RNG(seed, 300 + j), d = unit(rs); d[1] = d[1] * 0.7 + 0.1; const dn = norm(d);
        const v = 1.3 + 1.2 * rs(), s = 0.15 + (1 - Math.exp(-2.6 * tb)) / 2.6 * v;
        const sz = (0.08 + 0.2 * easeOut(tb / 1.1, 2)) * (0.65 + 0.6 * rs());
        dust.add(dn[0] * s, 0.15 + dn[1] * s + 0.12 * tb, dn[2] * s, sz, 0.36, 0.33, 0.3, 0.5 * sstep(0, 0.06, tb) * F, 0.9, 0.5, 0.2, 0.45 * Math.exp(-tb * 4), j * 7 + 2, 1.15);
      }
      const NRg = mob ? 0 : 0;
      for (let j = 0; j < NRg; j++) {
        const rs = RNG(seed, 360 + j), a = j / NRg * TAU + rs() * 0.3, s = 0.3 + (1 - Math.exp(-3.2 * tb)) / 3.2 * (2.6 + 0.6 * rs());
        dust.add(Math.cos(a) * s, -0.25 + 0.06 * rs() + 0.05 * tb, Math.sin(a) * s, (0.09 + 0.18 * easeOut(tb / 0.9, 2)) * (0.8 + 0.4 * rs()), 0.4, 0.37, 0.34, 0.6 * sstep(0, 0.05, tb) * F, 0, 0, 0, 0, 100 + j * 5, 1.2);
      }
      for (let i = 0; i < NP; i++) {   // 黑曜碎片（剛炸開時刃緣燒成琥珀色）
        const rs = RNG(seed, 400 + i), d = unit(rs); d[1] = d[1] * 0.6 + 0.35; const v = 1.6 + 2.2 * rs(), k = 1.2, s = 0.1 + (1 - Math.exp(-k * tb)) / k * v;
        const sd = spinDir(rs(), rs(), tb, 5), sz = (0.08 + 0.13 * rs()) * (1 - sstep(0.7, 1, e));
        bl.add(d[0] * s, 0.15 + d[1] * s - 2.2 * tb * tb, d[2] * s, d[0] + sd[0] * 0.7, d[1] + sd[1] * 0.7, d[2] + sd[2] * 0.7, rs() * TAU, sz, 0.9 + 0.6 * rs(), 1 + 0.6 * rs(), 1.4 * Math.exp(-tb * 3), 1, 0);
      }
      sparkBurst(emb, seed + 6, tb, { n: mob ? 16 : 34, v: 3.0, life: 0.7, len: 0.1, w: 0.008, g: 0.9, c: [0, 0.15, 0] });
    }
    crk.end(); dust.end(); bl.end(); emb.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update, () => { for (const h of [rock, boom]) if (h && h.dispose) { try { h.dispose(); } catch (e) {} } });
}

// ================== 8. 暴風雪（冰＋風，預設 8 秒；原點＝地面中心，opts.radius 控制範圍） ==================
// 2 號：貼地、寬扁的冰刃漩渦（概念圖：螺旋狀的冰刃）——細長的冰刃（夾幾片黑曜碎片）沿螺旋盤旋，刃尖順著轉動方向；
//   細亮的青白風絲沿螺旋走、很多細雪屑短線；地面上方浮著一個慢慢轉的青色符文法陣；只有少量低低的寒霧。
//   離鏡頭近的東西會淡掉／縮掉（站在暴風雪裡不會被糊住）
export function createBlizzard(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 81, DUR = opts.dur ?? 8, R = opts.radius ?? 2.5, HH = Math.max(1.6, R * 0.8);
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const NB = mob ? 22 : 44, NW = mob ? 9 : 18, NPW = 20, NF = mob ? 110 : 220, NM = mob ? 4 : 8;
  const NEAR = [0.5, 2.0];
  const rune = runeR(mob ? 1400 : 2000, 1, { near: NEAR }); obj.add(rune.mesh);
  const mist = Puffs.get(NM, { order: 1, oct: 2, shade: [0.52, 0.58, 0.7], soft: 0.1, post: 0.8, near: [0.8, 2.6] }); obj.add(mist.mesh);
  const bl = Blades.get(NB, { order: 3, ea: 0x7fd8ff, eb: 0x9fe6ff, va: 0xd8f6ff, near: [0.4, 1.4] }); obj.add(bl.mesh);
  const wind = filR(NW * NPW * 2 + 8, 1, { order: 2, core: 0xf4fcff, halo: EL2.FUSE.blizzard.wind, haloA: 0.45, inkA: 0.35, minPx: 1.1, near: NEAR }); obj.add(wind.mesh);
  const snow = filR(NF * 4 + 8, 1, { order: 4, core: 0xffffff, halo: EL2.FUSE.blizzard.snow, haloA: 0.4, inkA: 0.25, minPx: 0.8, near: [0.4, 1.6] }); obj.add(snow.mesh);
  const Pw = new Array(NPW * 3).fill(0), Ww = new Array(NPW).fill(0), Bw = new Array(NPW).fill(0);
  function update(t) {
    mist.begin(t); bl.begin(); wind.begin(); snow.begin(); rune.begin();
    const F = sstep(0, 0.8, t) * (1 - sstep(DUR - 0.9, DUR, t));
    const gust = 0.85 + 0.15 * Math.sin(t * 1.7) + 0.1 * Math.sin(t * 4.1);
    const ws = 0.7 + 0.3 * R / 2.5;
    const HV = Math.min(HH, R * 0.33), om = rr => (1.5 + 1.2 * (1 - rr / R)) * gust;
    const edgeS = (rr, y) => (1 - sstep(R * 0.85, R * 1.02, rr)) * sstep(0, 0.05, y) * (1 - sstep(HV * 0.85, HV * 1.1, y));
    // 浮在地面上方的法陣
    runeSeal(rune, 0, 0.03, 0, R * 0.62, PXZ, -t * 0.35, seed, sstep(0, 0.8, t), 0.008, 0.7 * F, 8);
    // 冰刃漩渦
    for (let i = 0; i < NB; i++) {
      const r = RNG(seed, i), u = (i + r()) / NB, rr = R * (0.16 + 0.52 * Math.sqrt(u)), y = HV * (0.06 + 0.85 * r()) * (1 - 0.4 * rr / R);
      const th = r() * TAU + om(rr) * t, c = Math.cos(th), s = Math.sin(th);
      const big = i % 3 === 0, obs = i % 5 === 4, e = edgeS(rr, y) * F; if (e < 0.03) continue;
      const tx = -s, tz = c, pitch = 0.18 + 0.1 * Math.sin(t * 2 + i);
      const size = (big ? 0.22 : 0.15) * (0.8 + 0.4 * r()) * ws * e, el = big ? 2.0 + 0.7 * r() : 1.5 + 0.6 * r();
      bl.addB(c * rr, y, s * rr, tx - c * 0.22, pitch, tz - s * 0.22, c, 0.5, s, size, el, obs ? 1.3 : 1.0, obs ? 0.3 : 0.25 + 0.5 * Math.pow(Math.max(0, Math.sin(t * 3 + i * 1.3)), 8), 1, obs ? 0 : 1);
    }
    // 細亮風絲（沿螺旋：往內收、往上一點）
    for (let i = 0; i < NW; i++) {
      const r = RNG(seed, 100 + i), rr0 = R * (0.2 + 0.6 * r()), y0 = HV * (0.06 + 0.7 * r()), L = (1.0 + 1.2 * r()) * Math.min(rr0, 1.4), th0 = r() * TAU + om(rr0) * t, amp = 0.02 + 0.03 * r(), w = (0.004 + 0.004 * r()) * ws, ph = r() * TAU;
      for (let k = 0; k < NPW; k++) {
        const u = k / (NPW - 1), th = th0 + (u - 0.5) * L / rr0, rr = rr0 * (1 + 0.22 * (0.5 - u)), y = y0 + 0.14 * (u - 0.5) + Math.sin(u * 5 + ph + t * 3) * amp;
        Pw[k * 3] = Math.cos(th) * rr; Pw[k * 3 + 1] = y; Pw[k * 3 + 2] = Math.sin(th) * rr; const bell = Math.sin(u * Math.PI);
        Ww[k] = w * (0.3 + 0.7 * bell); Bw[k] = 1.1 * bell * bell * edgeS(rr, y) * F;
      }
      wind.curve(Pw, Ww, Bw);
    }
    for (let i = 0; i < NF; i++) {   // 雪屑短線
      const r = RNG(seed, 1000 + i), rr = R * (0.12 + 0.8 * Math.sqrt(r())), th = r() * TAU + om(rr) * t, y = HV * r() * (1 - 0.5 * rr / R) + 0.03 * Math.sin(t * 4 + i);
      const e = edgeS(rr, y) * F; if (e < 0.02) continue;
      const v = om(rr) * rr;
      snow.spark(Math.cos(th) * rr, y, Math.sin(th) * rr, -Math.sin(th), 0.08, Math.cos(th), 0.02 + 0.012 * v, 0.003 + 0.002 * r(), (0.9 + 0.6 * r()) * e);
    }
    for (let i = 0; i < NM; i++) {   // 低低的寒霧（少量）
      const r = RNG(seed, 3000 + i), rr = R * (0.3 + 0.5 * r()), th = r() * TAU + om(rr) * 0.6 * t, y = HV * (0.15 + 0.3 * r());
      const e = edgeS(rr, y) * F; if (e < 0.03) continue;
      mist.add(Math.cos(th) * rr, y * 0.6, Math.sin(th) * rr, (0.1 + 0.07 * r()) * (0.6 + 0.4 * R / 2.5), 0.6, 0.66, 0.76, 0.5 * e, 0, 0, 0, 0, i * 7, 1.4);
    }
    mist.end(); bl.end(); wind.end(); snow.end(); rune.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 9. 二合一元素物件 ==================
// a、b：0 火 1 冰 2 雷 3 風 4 土。實體感較強的元素當「核心」（土＞冰＞雷＞火＞風，用各元素 2 號的 createOrb），
// 另一個元素變成纏繞在核心外面的 2 號零件：一圈斜的符文環（概念圖第 9 格）＋繞行的黑曜刃／冰刃／玄武岩塊／電弧／風刃與光絲
const ELEM_MOD = () => [FIRE, ICE, THUNDER, WIND, EARTH];
const T16P = new Array(48).fill(0), T16W = new Array(16).fill(0), T16B = new Array(16).fill(0), CAT = new Float64Array(33 * 3);
const PRIO = [1, 3, 2, 0, 4];
export function createFusedOrb(a, b, opts = {}) {
  const mob = !!opts.mobile; a = clamp(a | 0, 0, 4); b = clamp(b | 0, 0, 4);
  const [core, aura] = PRIO[a] >= PRIO[b] ? [a, b] : [b, a];
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const coreFx = ELEM_MOD()[core].createOrb({ mobile: mob }); const CS = a === b ? 0.9 : 0.74; coreFx.obj.scale.setScalar(CS); obj.add(coreFx.obj);
  const rig = new THREE.Group(); obj.add(rig);
  const q = new THREE.Quaternion(), D = new THREE.Vector3(), PL = [[0, 0, 0], [0, 0, 0]];
  const CR = 0.36 * (CS / 0.74);
  const fil = filR(aura === 2 ? (mob ? 1800 : 3800) : (mob ? 900 : 1800), aura, { order: 6 });
  let parts = [fil], upd;
  // 斜的符文環（兩圈細線＋刻度＋符文字），飛行時往後拖一點
  const ring = (t, fly, dl, b) => {
    const tilt = 0.42 + 0.1 * Math.sin(t * 0.7), yaw = t * 0.5; tiltPlane(PL, tilt, yaw);
    const ox = fly ? -dl.x * 0.12 : 0, oy = fly ? -dl.y * 0.12 : 0, oz = fly ? -dl.z * 0.12 : 0, R0 = CR * 1.6, a0 = t * 0.9;
    rCircle(fil, ox, oy, oz, R0, PL, 72, a0, 1, 0.0045, b);
    rCircle(fil, ox, oy, oz, R0 * 1.1, PL, 72, -a0, 1, 0.0035, b * 0.75);
    rGlyphs(fil, ox, oy, oz, R0 * 1.015, R0 * 1.085, PL, mob ? 14 : 20, a0 * 0.5, 7 + aura, 1, 0.003, b * 0.7);
  };
  const lag = (fly, dl, l, out) => { if (fly) { out[0] -= dl.x * l; out[1] -= dl.y * l; out[2] -= dl.z * l; } return out; };
  const pp = [0, 0, 0];
  if (aura === 0 || aura === 1 || aura === 3) {   // 火：燒紅刃緣的黑曜刃＋往上飄的餘燼；冰：冰刃＋霜屑；風：快轉的黑色風刃＋白色風絲
    const NI = aura === 3 ? (mob ? 5 : 8) : (mob ? 5 : 8);
    const bl = Blades.get(8, { order: 5, ea: aura === 0 ? 0xff5a12 : aura === 1 ? 0x7fd8ff : 0xd8e8ff, eb: 0x9fe6ff, va: 0xffc070 }); parts.push(bl);
    upd = (t, fly, dl) => {
      ring(t, fly, dl, aura === 3 ? 0.8 : 0.9);
      for (let i = 0; i < NI; i++) {
        const sp = aura === 3 ? 3.2 : 1.2, a0 = i / NI * TAU + t * sp * (aura === 3 && i % 2 ? -1 : 1), inc = 0.5 * Math.sin(i * 2.1), r = CR + (aura === 3 ? 0.16 : 0.13) + 0.03 * Math.sin(i * 1.7);
        pp[0] = Math.cos(a0) * r; pp[1] = Math.sin(a0) * r * Math.sin(inc) + 0.05 * Math.sin(t * 2 + i); pp[2] = Math.sin(a0) * r * Math.cos(inc); lag(fly, dl, 0.12 + 0.2 * ((i * 0.37) % 1), pp);
        if (aura === 1) bl.add(pp[0], pp[1], pp[2], pp[0], pp[1], pp[2], t * 2 + i, 0.09 + 0.012 * Math.sin(i * 1.7), 1.4, 1.2, 0.3 + 0.4 * Math.pow(Math.max(0, Math.sin(t * 3 + i)), 6), 1, 1);
        else {   // 刃尖朝轉動方向（切線）
          const sg = aura === 3 && i % 2 ? -1 : 1, tx = -Math.sin(a0) * sg, ty = Math.cos(a0) * Math.sin(inc) * sg, tz = Math.cos(a0) * Math.cos(inc) * sg;
          bl.addB(pp[0], pp[1], pp[2], tx, ty, tz, pp[0], pp[1], pp[2], aura === 3 ? 0.075 : 0.09, aura === 3 ? 1.8 : 1.4, aura === 3 ? 0.9 : 1.3, aura === 0 ? 0.7 + 0.3 * Math.sin(t * 6 + i) : 0.3, 1, 0);
        }
      }
      const NE = mob ? 6 : 12;
      for (let i = 0; i < NE; i++) {
        const P0 = 0.4 + 0.3 * H(78, i), ph0 = t / P0 + H(79, i), k = Math.floor(ph0), ph = ph0 - k, rs = RNG(80, i, k), d = unit(rs);
        if (aura === 3) {   // 風：沿著切線飛走的短風絲
          const an = rs() * TAU + t * 4, rr = CR + 0.06 + 0.1 * ph, inc = (rs() - 0.5) * 2;
          pp[0] = Math.cos(an) * rr; pp[1] = Math.sin(an) * rr * Math.sin(inc); pp[2] = Math.sin(an) * rr * Math.cos(inc); lag(fly, dl, 0.3 * ph, pp);
          fil.spark(pp[0], pp[1], pp[2], -Math.sin(an), 0, Math.cos(an), 0.12, 0.005, (1 - ph) * 1.2);
        } else {
          const up = fly ? [-dl.x, -dl.y, -dl.z] : aura === 0 ? [0, 1, 0] : d, v = 0.35 + 0.4 * rs(), rr = CR * 0.98 + v * ph * (aura === 0 ? 0.3 : 0.6);
          fil.spark(d[0] * rr + up[0] * ph * 0.4, d[1] * rr + up[1] * ph * 0.4, d[2] * rr + up[2] * ph * 0.4, up[0] + d[0] * 0.3, up[1] + d[1] * 0.3, up[2] + d[2] * 0.3, 0.045, 0.006, (1 - ph) * 1.3);
        }
      }
    };
  } else if (aura === 2) {   // 雷：在核心外面亂竄、偶爾往外劈的電弧＋紫色符文環
    upd = (t, fly, dl) => {
      ring(t, fly, dl, 0.85);
      const NA = mob ? 4 : 6, kj = Math.floor(t * 20);
      for (let i = 0; i < NA; i++) {
        const rc = RNG(82, i, kj), rf = RNG(83, i, Math.floor(t * 50));
        const u = unit(rc), v = norm([u[0] + (rc() - 0.5) * 1.8, u[1] + (rc() - 0.5) * 1.8, u[2] + (rc() - 0.5) * 1.8]), m = norm([u[0] + v[0], u[1] + v[1], u[2] + v[2]]);
        const r1 = CR * 1.05, rm = CR * 1.3;
        const A = [u[0] * r1, u[1] * r1, u[2] * r1], M = [m[0] * rm, m[1] * rm, m[2] * rm], B = [v[0] * r1, v[1] * r1, v[2] * r1];
        if (fly) { const l = 0.25; for (const p of [M, B]) { p[0] -= dl.x * l; p[1] -= dl.y * l; p[2] -= dl.z * l; } }
        let n = 0; const s1 = jagS(0, rc, rf, A[0], A[1], A[2], M[0], M[1], M[2], 4, 0.3); for (let j = 0; j < jagN * 3; j++) CAT[n++] = s1[j];
        const s2 = jagS(0, rc, rf, M[0], M[1], M[2], B[0], B[1], B[2], 4, 0.3); for (let j = 3; j < jagN * 3; j++) CAT[n++] = s2[j];
        fil.line(CAT, 0.016, 0.01, 1.4, 1.1, n / 3);
      }
      for (let i = 0; i < (mob ? 2 : 3); i++) {
        const P0 = 0.3 + 0.2 * i, ph0 = t / P0 + i * 0.3, k = Math.floor(ph0), ph = ph0 - k; if (ph > 0.3) continue;
        const rc = RNG(84, i, k), rf = RNG(85, i, Math.floor(t * 50)); let d = unit(rc); if (fly) d = norm([d[0] - dl.x * 1.5, d[1] - dl.y * 1.5, d[2] - dl.z * 1.5]);
        const L = CR + 0.25 + 0.2 * rc();
        strike(fil, rc, rf, [d[0] * CR, d[1] * CR, d[2] * CR], [d[0] * L, d[1] * L, d[2] * L], { lv: 4, ro: 0.35, w0: 0.02, w1: 0.005, b0: 1.6 * (1 - ph / 0.3), b1: 0.3, br: 1, sp: 1.1, bl: 0.45 }, 1);
      }
    };
  } else {                   // 土：繞著核心轉的玄武岩塊（琥珀符文縫）＋琥珀符文環＋往下掉的灰燼光點
    const NI = mob ? 6 : 9;
    const rk = Solids.get(G.pebble, NI, 0, { order: 5, hotA: 0xd8520a, hotB: 0xffc070, crf: 0.9 }); parts.push(rk);
    upd = (t, fly, dl) => {
      ring(t, fly, dl, 0.85);
      for (let i = 0; i < NI; i++) {
        const r = RNG(87, i), a0 = r() * 6.28 + t * (1 + 0.6 * r()), inc = (r() - 0.5) * 1.6, rr = CR + 0.1 + 0.08 * r();
        pp[0] = Math.cos(a0) * rr; pp[1] = 0; pp[2] = Math.sin(a0) * rr; [pp[1], pp[2]] = [-pp[2] * Math.sin(inc), pp[2] * Math.cos(inc)]; lag(fly, dl, 0.1 + 0.4 * r(), pp);
        tumble(q, r, t, 1); const s = 0.04 + 0.035 * r();
        rk.add(pp[0], pp[1], pp[2], q, s * 1.2, s, s, 0.14, 0.13, 0.13, 1, core === 0 ? 0.5 : 0.3, i * 3, core === 1 ? 0.4 : 0, 0);
      }
      for (let i = 0; i < (mob ? 5 : 10); i++) {
        const P0 = 0.6 + 0.4 * H(88, i), ph0 = t / P0 + H(89, i), k = Math.floor(ph0), ph = ph0 - k, rs = RNG(90, i, k), d = unit(rs), rr = CR + 0.05 + 0.2 * ph;
        fil.spark(d[0] * rr, d[1] * rr - 0.1 * ph, d[2] * rr, d[0], d[1] - 0.5, d[2], 0.035, 0.005, Math.sin(Math.PI * ph) * 1.2);
      }
    };
  }
  for (const p of parts) rig.add(p.mesh);
  function update(t, dt, state = {}) {
    const fly = !!state.flying && !!state.dir;
    coreFx.update(t, dt, state);
    const dl = fly ? D.copy(localDir(obj, state.dir)) : D.set(0, 0, 0);
    for (const p of parts) p.begin(t);
    upd(t, fly, dl);
    for (const p of parts) p.end();
    return true;
  }
  return api(obj, update, () => coreFx.dispose());
}

export const FUSION_FX = {};
