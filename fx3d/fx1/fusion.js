import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { PALS, glsl3 } from '../fxpalette.js'; const EL1 = PALS.fx1;   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js 的 PALS.fx1（快速版特效選這個風格時也讀同一張），數值跟原本寫死的一樣
import * as FIRE from './fire.js';
import * as ICE from './ice.js';
import * as THUNDER from './thunder.js';
import * as WIND from './wind.js';
import * as EARTH from './earth.js';
// 雙元素融合爆發（8 種）＋二合一元素物件。
// V0.3.1 fx1（1 號：精緻寫實版）：照 assets/concept/fx-v1/fx1-06-fusion.jpg 從 classic 改良，介面、大小、生命長度都跟 classic 一樣——
//   蒸氣爆：放射狀長冰刺刺出後碎裂＋蒸氣陰影更深、底部被火映暖＋往上飄的餘燼；電漿爆：不再換成藍紫鬼火，橘金火團＋橘色分岔細電絲（修正大火團沒更新）；
//   冰晶雷暴：繞中心旋轉的霜流＋捲著轉的細冰屑，碎裂閃光縮小；磁暴岩：深色玄武岩、岩石間電網加倍、岩石表面爬動的小電弧；
//   熔岩爆：熔岩柱外一層翻騰的火焰雲團、黑色岩塊加多、煙更深；冰岩崩：鋸齒冰刃＋根部被頂起的深色岩塊；巨岩爆：塵土更深、碎岩加多且畫在塵土前；
//   暴風雪：雪屑、流線、冰片、雪霧加多；二合一球：火的外殼加螺旋火流，風環改成柔邊細絲氣流帶。地面本身不畫任何東西（招式不影響地表）。
// 全部是真的 3D：岩石／冰晶／水珠／熔岩塊＝實體網格（程序 shader 打光）；閃電＝3D 折線帶狀網格；
// 蒸氣／塵土／煙＝分散在 3D 空間的體積雲團（每團程序雜訊＋假體積打光，依鏡頭距離排序）；地裂＝貼地網格。
// 動畫一律由（時間＋種子）決定，不用 Math.random。
// 座標：空中爆發（蒸氣、電漿、冰晶雷暴、磁暴岩）中心在原點；地面類（熔岩、冰岩崩、大地震、暴風雪）原點＝地面中心、+y 往上。
// 遊戲可呼叫 setCamera(cam)（雲團排序用）與 setViewportHeight(px)（細電弧最小寬度用）。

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
 vec3 cc=mix(uHalo,uCore,.85*smoothstep(.12,.75,b))*core*(.8+.35*min(b,1.6));
 vec3 hc=uHalo*h*(.5+.3*min(b,2.));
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
    // fx1 冰岩崩用：鋸齒冰刃（五角錐、中段往外凸凹不平、扁一點 → 像概念圖破土而出的大冰片；y 0..1，底半徑約 1）
    blade: (() => { const g = new THREE.CylinderGeometry(0, 1, 1, 5, 4, false); const p = g.attributes.position;
      for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i) + 0.5, z = p.getZ(i), k = Math.round(Math.atan2(z, x) * 3) + Math.round(y * 8) * 17, j = y > 0.02 && y < 0.98 ? 0.75 + 0.5 * H(31, k) : 1;
        p.setXYZ(i, x * j, y + (y > 0.02 && y < 0.98 ? (H(32, k) - 0.5) * 0.08 : 0), z * j * 0.62); }
      g.computeVertexNormals(); return g; })(),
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

// ================== 1. 蒸氣爆炸（冰＋火，2.8 秒） ==================
// V0.1.28 classic：蒸氣爆炸換回 V0.1.26 的柔霧蒸氣（大小由主程式 FUSE_VK 壓小，不洗白）
export function createSteamBurst(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 11, DUR = 2.8;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const G = GEO();
  const back = Glows.get(6, { order: 0 }); obj.add(back.mesh);
  const pf = Puffs.get(mob ? 48 : 110, { order: 2, oct: mob ? 2 : 3, shade: [0.34, 0.38, 0.47], soft: 0.22 }); obj.add(pf.mesh);   // fx1：陰影面更深 → 蒸氣有體積（亮背景也看得出團塊）
  const cores = Puffs.get(mob ? 8 : 16, { order: 3, oct: mob ? 2 : 3, shade: [0.5, 0.5, 0.5], soft: 0.2 }); obj.add(cores.mesh);
  const drops = Solids.get(mob ? G.dropLo : G.drop, mob ? 22 : 46, 2, { order: 3 }); obj.add(drops.mesh);
  const NSP = mob ? 7 : 13;   // fx1：冰被炸出來的長冰刺（概念圖：一圈放射狀的長冰晶刺穿蒸氣）
  const chips = Solids.get(G.shard, (mob ? 8 : 18) + (mob ? 14 : 30), 1, { order: 3 }); obj.add(chips.mesh);
  const spk = Solids.get(G.crystal, NSP, 1, { order: 3 }); obj.add(spk.mesh);
  const sp = Ribbons.get(mob ? 700 : 1600, { order: 4, core: 0xfff0c0, halo: 0xff6a12, coreW: 0.4, haloA: 0.6 }); obj.add(sp.mesh);
  const gl = Glows.get(12, { order: 5 }); obj.add(gl.mesh);
  const q = new THREE.Quaternion(), Y = new THREE.Vector3(0, 1, 0);
  const NB = mob ? 30 : 72, NC = mob ? 14 : 34;
  // 冰刺方向：偏上半球、往兩側張開（像概念圖的扇形），長短不一
  const SPK = Array.from({ length: NSP }, (_, i) => { const r = RNG(seed, 900 + i), a = (i / NSP - 0.5) * 2.9 + (r() - 0.5) * 0.3, z = (r() - 0.5) * 0.9;
    const d = norm([Math.sin(a), Math.cos(a) * 0.95 + 0.05, z]); return { d, L: 0.5 + 0.5 * r() * (1 - 0.4 * Math.abs(Math.sin(a))) + (Math.abs(a) < 0.5 ? 0.25 : 0), w: 0.26 + 0.14 * r(), t0: 0.01 + 0.05 * r(), tb: 0.75 + 0.35 * r(), r }; });
  function update(t) {
    pf.begin(t); cores.begin(t); drops.begin(); chips.begin(); spk.begin(); sp.begin(); gl.begin(); back.begin();
    // fx1：冰刺 0.1 秒內刺出、停一下、0.8～1.1 秒碎掉（碎冰片往外飛）
    for (let i = 0; i < NSP; i++) {
      const S = SPK[i], tt = t - S.t0; if (tt <= 0) continue;
      const g = easeOut(tt / 0.11, 3), brk = tt - S.tb;
      if (brk < 0) {
        const L = S.L * g, sh = brk > -0.15 ? 0.012 * Math.sin(t * 90 + i) : 0;
        q.setFromUnitVectors(Y, _v.set(S.d[0], S.d[1], S.d[2])); _q2.setFromAxisAngle(Y, i * 1.3); q.multiply(_q2);
        spk.add(S.d[0] * (L * 0.5 + 0.05) + sh, S.d[1] * (L * 0.5 + 0.05), S.d[2] * (L * 0.5 + 0.05), q, S.w, L, S.w, 1, 1, 1, 0.95, 0, i * 3 + 1, 0.15 + 0.25 * sstep(0.3, 0.8, tt), 0);
      } else if (brk < 0.7) {   // 碎冰：沿冰刺分布、往外噴、受重力
        const per = mob ? 2 : 3;
        for (let j = 0; j < per; j++) {
          const rs = RNG(seed, 950 + i, j), u = 0.2 + 0.8 * rs(), dd = unit(rs), v = 0.8 + 1.4 * rs();
          const x = S.d[0] * S.L * u + (dd[0] + S.d[0]) * v * brk, y = S.d[1] * S.L * u + (dd[1] + S.d[1]) * v * brk - 2.4 * brk * brk, z = S.d[2] * S.L * u + (dd[2] + S.d[2]) * v * brk;
          tumble(q, rs, brk, 5); const s = (0.02 + 0.03 * rs()) * (1 - sstep(0.4, 0.7, brk));
          chips.add(x, y, z, q, s, s * 1.4, s, 1, 1, 1, 0.95, 0, 40 + i * 3 + j, 0.3);
        }
      }
    }
    // 中心冰火相撞的閃光（前 0.5 秒）：一邊橘紅、一邊冰藍
    const fl = Math.exp(-t * 7), fl2 = sstep(0, 0.05, t) * Math.exp(-t * 2.6);
    gl.add(-0.1, 0.02, 0.05, 0.6 * (0.6 + 0.6 * fl2), 1 * fl2, 0.42 * fl2, 0.1 * fl2, 0.5 * fl2, 0);
    gl.add(0.1, -0.02, 0.04, 0.55 * (0.6 + 0.6 * fl2), 0.3 * fl2, 0.75 * fl2, 1 * fl2, 0.45 * fl2, 0);
    gl.add(0, 0, 0.06, 0.3, fl, 0.95 * fl, 0.9 * fl, 0.4 * fl, 1.2 * fl);
    const bk = 0.1 * Math.exp(-t * 1.5); back.add(0, 0, 0, 2.4, 0.5 * bk, 0.55 * bk, 0.6 * bk, bk, 0);
    // 第一波：往外噴的蒸氣雲（越飛越慢、越漲越大，略往上飄）
    for (let i = 0; i < NB; i++) {
      const rs = RNG(seed, i); const d = unit(rs); d[1] = d[1] * 0.75 + 0.12; const dn = norm(d);
      const delay = rs() * 0.1, tt = t - delay; if (tt <= 0) continue;
      const life = 1.5 + 1.1 * rs(), e = tt / life; if (e >= 1) continue;
      const spd = 1.0 + 0.9 * rs(), k = 2.8, s = (1 - Math.exp(-k * tt)) / k * spd * 1.55 + 0.05;
      const lay = rs();                                 // 內層小、外層大
      const x = dn[0] * s * (0.55 + 0.45 * lay), y = dn[1] * s * (0.55 + 0.45 * lay) + 0.1 * tt * tt, z = dn[2] * s * (0.55 + 0.45 * lay);
      const size = (0.11 + 0.3 * easeOut(tt / 0.9, 2) + 0.12 * e) * (0.6 + 0.65 * rs()) * 0.75;   // V0.1.28 classic：雲團小一點、淡一點（森林 L>80）
      const a = sstep(0, 0.05, tt) * (1 - sstep(0.4, 1, e)) * (0.78 + 0.2 * rs()) * 0.7;
      // 一開始內層帶冰火的顏色（自發光），很快變成乾淨的白蒸氣
      const hot = i % 3 === 0, cold = i % 3 === 1, tint = Math.exp(-tt * 2.6) * (1 - lay * 0.5);
      const er = hot ? 1 : 0.35, eg = hot ? 0.38 : 0.78, eb = hot ? 0.08 : 1;
      // fx1：底部的蒸氣被中心的火映成暖橘（前 1.2 秒），上面是冷白
      const warm = Math.exp(-tt * 1.6) * sstep(0.3, -0.2, dn[1]) * 0.55;
      pf.add(x, y, z, size, 0.86, 0.87, 0.9, a * 1.08, hot || !cold ? 1 : er, hot || !cold ? 0.45 : eg, hot || !cold ? 0.12 : eb, (hot || cold) ? 1.3 * tint : warm, i * 7 + 3, 1.15);
    }
    // 雲裡透出來的火焰（-x 側）與冰藍寒氣（+x 側）：疊在蒸氣上、0.9 秒內熄掉
    for (let j = 0; j < (mob ? 8 : 16); j++) {
      const rs = RNG(seed, 200 + j), fire = j % 2 === 0; const d = unit(rs); const sd = fire ? -1 : 1;
      const tt = t - 0.02 * rs(); if (tt <= 0) continue; const e = tt / (0.75 + 0.35 * rs()); if (e >= 1) continue;
      const s = 0.1 + 0.38 * easeOut(tt / 0.5, 2) * (0.5 + 0.5 * rs());
      const x = sd * (0.12 + 0.12 * rs()) + d[0] * s, y = d[1] * s * 0.8, z = d[2] * s * 0.6 + 0.1;
      const k = (1 - sstep(0.3, 1, e)) * sstep(0, 0.04, tt);
      const sz = (0.12 + 0.2 * easeOut(tt / 0.6)) * (0.7 + 0.5 * rs());
      if (fire) cores.add(x, y, z, sz, 0.7, 0.12, 0.03, 0.34 * k, 1, 0.42, 0.08, 3.2 * k, j * 5 + 1, 1.5);
      else cores.add(x, y, z, sz, 0.2, 0.5, 0.85, 0.3 * k, 0.35, 0.8, 1, 2.6 * k, j * 5 + 1, 1.5);
    }
    // 中心持續冒出的蒸氣柱（0.5 秒後），往上翻騰
    for (let j = 0; j < NC; j++) {
      const rs = RNG(seed, 300 + j); const t0 = 0.35 + (j / NC) * 1.9 + 0.05 * rs(), tt = t - t0; if (tt <= 0) continue;
      const life = 1.1 + 0.6 * rs(), e = tt / life; if (e >= 1) continue;
      const ang = rs() * 6.28, rr = 0.05 + 0.18 * rs() + 0.25 * e;
      const x = Math.cos(ang) * rr, z = Math.sin(ang) * rr, y = 0.05 + (0.45 + 0.4 * rs()) * tt + 0.15 * tt * tt;
      const fade = 1 - sstep(2.3, 2.8, t);
      const size = (0.1 + 0.26 * easeOut(e, 2)) * (0.7 + 0.5 * rs());
      pf.add(x, y, z, size * 0.8, 0.8, 0.82, 0.86, sstep(0, 0.15, e) * (1 - sstep(0.45, 1, e)) * 0.45 * fade, 0, 0, 0, 0, j * 13 + 5, 1.1);
    }
    // 水珠：往外甩、受重力掉落，沿速度方向拉長
    for (let i = 0; i < (mob ? 22 : 46); i++) {
      const rs = RNG(seed, 600 + i); const d = unit(rs); d[1] = Math.abs(d[1]) * 0.7 + 0.1;
      const v = 2.2 + 2.2 * rs(), tt = t - 0.02 - 0.05 * rs(); if (tt <= 0) continue; const life = 0.9 + 0.6 * rs(); if (tt > life) continue;
      const x = d[0] * v * tt, y = d[1] * v * tt - 2.4 * tt * tt, z = d[2] * v * tt;
      const vx = d[0] * v, vy = d[1] * v - 4.8 * tt, vz = d[2] * v; const vl = Math.hypot(vx, vy, vz);
      q.setFromUnitVectors(_v.set(0, 1, 0), _v2.set(vx / vl, vy / vl, vz / vl));
      const r0 = (0.008 + 0.014 * rs()) * (1 - sstep(0.7, 1, tt / life));
      drops.add(x, y, z, q, r0, r0 * (1.4 + vl * 0.5), r0, 1, 1, 1, 0.95);
    }
    // 碎冰片（冰被炸碎）
    for (let i = 0; i < (mob ? 8 : 18); i++) {
      const rs = RNG(seed, 700 + i); const d = unit(rs); const v = 1.6 + 1.8 * rs(), tt = t - 0.02; if (tt <= 0) continue; const life = 0.8 + 0.5 * rs(); if (tt > life) continue;
      const x = d[0] * v * tt, y = d[1] * v * tt - 2.0 * tt * tt, z = d[2] * v * tt; tumble(q, rs, tt, 3);
      const s = (0.025 + 0.035 * rs()) * (1 - sstep(0.6, 1, tt / life));
      chips.add(x, y, z, q, s, s, s, 1, 1, 1, 0.95, 0, i);
    }
    // 火星：細長火花往外飛、受重力下墜
    for (let i = 0; i < (mob ? 22 : 56); i++) {
      const rs = RNG(seed, 800 + i); const d = unit(rs); const v = 1.8 + 2.4 * rs(), tt = t - 0.03 * rs(); if (tt <= 0) continue; const life = 0.5 + 0.9 * rs(); if (tt > life) continue;
      const k = 1.6, s = (1 - Math.exp(-k * tt)) / k * v, ve = Math.exp(-k * tt);
      const x = d[0] * s, y = d[1] * s - 0.8 * tt * tt, z = d[2] * s, b = (1 - tt / life) * (1.2 + 0.6 * rs());
      sp.spark(x, y, z, d[0] * ve, d[1] * ve - 1.6 * tt, d[2] * ve, 0.09, 0.012, b);
    }
    // fx1：餘燼——蒸氣裡慢慢往上飄、一閃一閃的小火星（層次：核心→火→蒸氣→餘燼）
    for (let i = 0; i < (mob ? 10 : 24); i++) {
      const rs = RNG(seed, 1100 + i), t0 = 0.15 + 1.2 * rs(), tt = t - t0; if (tt <= 0) continue; const life = 0.9 + 0.8 * rs(); if (tt > life) continue;
      const a0 = rs() * 6.28, r0 = 0.1 + 0.5 * rs(), x = Math.cos(a0) * r0 + 0.08 * Math.sin(tt * 3 + i), z = Math.sin(a0) * r0 * 0.7, y = -0.1 + 0.6 * rs() + (0.3 + 0.25 * rs()) * tt;
      const b = Math.sin(Math.PI * tt / life) * (0.8 + 0.5 * Math.sin(t * 23 + i * 3)) * 1.3;
      sp.spark(x, y, z, 0.15 * Math.cos(tt * 4 + i), 1, 0, 0.02, 0.007, b);
    }
    pf.end(); cores.end(); drops.end(); chips.end(); spk.end(); sp.end(); gl.end(); back.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ---------------- 共用：放射閃電 ----------------
// 從 c 點往外的放射閃電（t 從 0 開始，dur 內長出並熄滅）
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
// 往外噴的火花（受重力）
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

// 電漿球 shader：表面不穩定起伏（頂點位移），內部滿滿的橘色與紫色細電絲，兩種顏色的區域互相翻攪
const PZ_VS = `uniform float uT; uniform float uWob; varying vec3 vN; varying vec3 vE; varying vec3 vP; ${NOISE}
void main(){ vec3 p=position; float w=vn(p*2.3+vec3(0.,uT*1.4,uT*.8))-.5; w+=.5*(vn(p*5.1-vec3(uT*2.,0.,uT))-.5); p+=normal*w*uWob;
 vP=position; vN=normalMatrix*normal; vec4 mv=modelViewMatrix*vec4(p,1.); vE=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):-mv.xyz; gl_Position=projectionMatrix*mv; }`;
const PZ_FS = `uniform float uT; uniform float uA; uniform float uOct; uniform vec3 uC1; uniform vec3 uC2; uniform float uFS; uniform float uFill; uniform float uHot;
varying vec3 vN; varying vec3 vE; varying vec3 vP; ${NOISE}
float fil(vec3 q,float tt){ vec3 w=q+.9*vec3(vn(q*1.1+tt*.6),vn(q*1.1+5.2-tt*.5),vn(q*1.1+9.1+tt*.4)); float s=0.,a=1.;
 for(int i=0;i<3;i++){ if(float(i)>=uOct) break; float n=vn(w); float rd=1.-abs(n*2.-1.); s+=a*(pow(rd,18.)+.3*pow(rd,5.)); w=w*2.1+vec3(1.3,7.1,4.2); a*=.6; } return s; }
void main(){ vec3 N=normalize(vN),E=normalize(vE); float ndv=abs(dot(N,E)); float rim=pow(1.-ndv,2.2);
 float m=smoothstep(.38,.62,vn(vP*1.7+vec3(uT*.5,-uT*.35,uT*.25)));
 float f1=fil(vP*uFS+vec3(0.,-uT*.9,0.),uT), f2=fil(vP*uFS*1.25+vec3(4.,uT*.7,2.),uT*1.3);
 float f=mix(f2,f1,m); vec3 col=mix(uC2,uC1,m);
 vec3 c=col*(uFill*.35+rim*1.1)+mix(col,vec3(1.,.96,.92),.5+.3*uHot)*f*(.7+1.2*rim)+vec3(1.,.9,.85)*uHot*.5*ndv;
 float a=clamp(uFill*.5+rim*.65+f*.7,0.,1.)*uA;
 gl_FragColor=vec4(c*uA,a); }`;
function plasmaBallMat(o = {}) {
  return new THREE.ShaderMaterial({
    uniforms: { uT: { value: 0 }, uA: { value: 1 }, uWob: { value: 0 }, uOct: { value: o.mobile ? 2 : 3 }, uFS: { value: o.fs ?? 2.4 }, uFill: { value: o.fill ?? 1 }, uHot: { value: 0 }, uC1: { value: new THREE.Color(o.c1 ?? 0xff6a14) }, uC2: { value: new THREE.Color(o.c2 ?? 0x8a3cff) } },
    vertexShader: PZ_VS, fragmentShader: PZ_FS, ...PM, depthTest: false, side: THREE.DoubleSide
  });
}

// ================== 2. 電漿爆（火＋雷，2.4 秒）：鬼火 ==================
// 風格跟火元素球一樣（同一套立體火焰），只是換成鬼火的藍紫色：
// 中間一團大鬼火＋幾團小鬼火繞著它飄（尾巴拖在後面），鬼火之間有密集的電弧；全部被吸回中心 → 鬼火大爆炸＋放射閃電。
// 換色：在火焰著色器最後把紅、藍對調（橘 → 藍紫，白熱的地方還是白）
// fx1：不再呼叫 ghostTint（概念圖是橘金色電漿；而且改著色器會汙染火元素模組共用的材質），函式留著備用
function ghostTint(root) {
  root.traverse(o => { const m = o.material; if (!m || !m.fragmentShader || m.userData.ghost) return; m.userData.ghost = true;
    m.fragmentShader = m.fragmentShader.replace(/void\s+main\s*\(\s*\)/, 'void mainFire()') + '\nvoid main(){ mainFire(); vec3 c=gl_FragColor.rgb; gl_FragColor.rgb=vec3(c.b+.2*c.r, c.g*.75+.15*c.r, c.r+.3*c.b); }\n';
    m.needsUpdate = true; });
}
export function createPlasmaBurst(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 23, DUR = 1.8, TC = 0.55, TD = 0.7;   // V0.1.27 PC（B §8.1）：0.55 秒漲大 → 0.15 秒塌縮到 70% → 炸開，1 秒內收掉
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const back = Glows.get(4, { order: 0 }); obj.add(back.mesh);
  const NW = mob ? 2 : 5, wisps = [];   // 手機：小鬼火 3 → 2 團（每團都是一塊要逐點計算的立體火焰，量到整招是舊版的 6.7 倍）
  // V0.3.1（使用者選「藍紫鬼火（舊）」）：火團照 classic 換成藍紫鬼火；1 號新加的往外爬細電絲保留（藍紫色）
  const mk = (sd, st) => { const h = FIRE.createOrb({ mobile: mob, seed: sd, stepsM: st }); ghostTint(h.obj); obj.add(h.obj); return h; };   // V0.1.28 classic：換回 V0.1.26 的藍紫鬼火
  const main = mk(seed, 6);
  for (let k = 0; k < NW; k++) wisps.push({ h: mk(seed + 3 + k, 4), st: { flying: true, dir: new THREE.Vector3(1, 0, 0), heat: 0.6 }, p: new THREE.Vector3(), q: new THREE.Vector3() });
  const ribP = Ribbons.get(mob ? 5000 : 10000, { order: 30, mode: 1, core: 0xfdfbff, halo: 0x6a3cff, haloA: 0.55 }); obj.add(ribP.mesh);
  const ribB = Ribbons.get(mob ? 4000 : 8000, { order: 30, mode: 1, core: 0xf6fcff, halo: 0x2a6cff, ink: 0x14247e, haloA: 0.55 }); obj.add(ribB.mesh);
  const gl = Glows.get(12, { order: 31 }); obj.add(gl.mesh);
  const mainSt = { flying: false, heat: 1 }; let boom = null, last = 0;
  function update(t) {
    const dt = Math.max(0, Math.min(0.05, t - last)); last = t;
    ribP.begin(); ribB.begin(); gl.begin(); back.begin();
    const g = sstep(0.05, TC, t), col = t < TC ? 0 : clamp((t - TC) / (TD - TC), 0, 1), cs = lerp(1, 0.08, col * col), live = t < TD;
    main.obj.visible = live; for (const w of wisps) w.h.obj.visible = false;
    if (live) {
      const grow = sstep(0, 0.3, t), pu = 0.9 + 0.1 * Math.sin(t * 27) * Math.sin(t * 17);
      // 中間的大鬼火：越燒越大，塌縮時更亮
      main.obj.scale.setScalar((0.68 + 0.42 * g) * grow * (1 - 0.3 * col)); mainSt.heat = 0.5 + 0.3 * g; main.update(t, dt, mainSt);   // fx1：修正 classic 這行的更新被註解吃掉（大火團沒在動）；火團大一點、蓄力越久越熱
      // 繞著飄的小鬼火（軌道一高一低、一正一反，越轉越快；尾巴往後拖）
      const pos = [];
      for (let k = 0; k < NW; k++) {
        const w = wisps[k], app = sstep(0.12 + k * 0.14, 0.4 + k * 0.14, t); if (app <= 0) { pos.push(null); continue; }
        const sg = k % 2 ? -1 : 1, an = k / NW * 6.2832 + sg * (t * (1.5 + 0.25 * k) + 1.5 * t * t), Ro = (0.85 + 0.16 * (k % 3) + 0.4 * g) * cs;
        w.q.copy(w.p); w.p.set(Math.cos(an) * Ro, (0.28 * Math.sin(t * 2.4 + k * 1.7) + 0.16 * sg) * cs, Math.sin(an) * Ro * 0.6);
        if (w.q.distanceToSquared(w.p) > 1e-10) { w.st.dir.copy(w.p).sub(w.q).normalize(); obj.localToWorld(w.q.copy(w.p).add(w.st.dir)); obj.localToWorld(_v.copy(w.p)); w.st.dir.copy(w.q).sub(_v).normalize(); }
        w.h.obj.visible = true; w.h.obj.position.copy(w.p); w.h.obj.scale.setScalar((0.4 + 0.22 * g) * app * (1 - 0.6 * col)); w.st.heat = 0.6 + 0.8 * g; w.h.update(t + k * 3.7, dt, w.st);
        pos.push([w.p.x, w.p.y, w.p.z]);
      }
      // 密集的電弧：鬼火 ↔ 中心、鬼火 ↔ 鬼火、還有從中心往外亂竄的
      const NA = Math.round((mob ? 7 : 12) + (mob ? 6 : 12) * g + 8 * col);
      for (let i = 0; i < NA; i++) {
        const kk = Math.floor(t * 12 + i * 0.41), ph = (t * 12 + i * 0.41) % 1; if (ph > 0.7) continue; const f = 1 - ph / 0.7;
        const rc = RNG(seed, i, kk), rf = RNG(seed, i, kk, Math.floor(t * 45)), pick = rc();
        let a = pos[Math.floor(rc() * NW)], b2;
        if (pick < 0.4 || !a) { const d = unit(rc), L = (0.6 + 0.9 * rc()) * (0.6 + 0.6 * g) * cs; a = [0, 0.1, 0]; b2 = [d[0] * L, 0.1 + d[1] * L, d[2] * L]; }
        else if (pick < 0.75) b2 = [0, 0.15, 0]; else { b2 = pos[Math.floor(rc() * NW)]; if (!b2 || b2 === a) b2 = [0, 0.15, 0]; }
        strike(i % 2 ? ribP : ribB, rc, rf, a, b2, { lv: mob ? 4 : 5, ro: 0.3, w0: 0.032, w1: 0.012, b0: 1.9 * f, b1: 0.9 * f, br: mob ? 1 : 2, sp: 1.2, bl: 0.45, grow: sstep(0, 0.2, ph) }, mob ? 1 : 2);
      }
      // fx1：細電絲——從火團表面往外爬的細長分岔電絲（概念圖的放射狀橘色細絲），一閃一閃
      const NF = mob ? 5 : 10;
      for (let i = 0; i < NF; i++) {
        const kk = Math.floor(t * 16 + i * 0.37), ph = (t * 16 + i * 0.37) % 1; if (ph > 0.55 || t < 0.12) continue; const f = (1 - ph / 0.55) * (0.5 + 0.5 * g);
        const rc = RNG(seed, 700 + i, kk), rf = RNG(seed, 701 + i, Math.floor(t * 45)), d = unit(rc), r0 = 0.22 * (0.6 + 0.35 * g), L = (0.7 + 0.7 * rc()) * (0.5 + 0.6 * g) * cs;
        strike(ribB, rc, rf, [d[0] * r0, 0.1 + d[1] * r0, d[2] * r0], [d[0] * L, 0.1 + d[1] * L, d[2] * L], { lv: mob ? 4 : 5, ro: 0.34, w0: 0.016, w1: 0.005, b0: 1.7 * f, b1: 0.6 * f, br: mob ? 2 : 3, sp: 1.3, bl: 0.5, grow: sstep(0, 0.15, ph) }, mob ? 1 : 2);
      }
      const pg = 0.25 * g * (0.8 + 0.2 * Math.sin(t * 31)); gl.add(0, 0.1, 0, 0.55 + 0.2 * g, 0.45 * pg, 0.3 * pg, 0.9 * pg, 0.35 * pg, 0.3 * pg);   // 火團裡的光（小、藍紫，不是大片光暈）
    }
    // 爆開：鬼火大爆炸（跟火的爆炸同一套）＋密集的放射閃電
    const td = t - TD;
    if (td >= 0) {
      if (!boom && FIRE.createExplosion) { boom = FIRE.createExplosion({ mobile: mob, seed: seed + 11 }); ghostTint(boom.obj); boom.obj.scale.setScalar(0.55); obj.add(boom.obj); boom.alive = true; }
      if (boom && boom.alive) { boom.alive = boom.update(td, dt, {}) !== false; boom.obj.visible = boom.alive; }
      burstBolts(ribP, seed + 1, td, { n: mob ? 6 : 8, len: 1.5, w: 0.05, dur: 0.45, mob });   // 高峰：8～12 道分岔閃電（B §8.1）
      burstBolts(ribB, seed + 2, td, { n: mob ? 3 : 4, len: 1.2, w: 0.045, dur: 0.4, mob });
      sparkBurst(ribB, seed + 3, td, { n: mob ? 30 : 70, v: 3.6, life: 0.6, len: 0.12, w: 0.013, g: 0.9 });
      const f = Math.exp(-td * 14); gl.add(0, 0, 0, 0.5 * (0.5 + 0.5 * f), f, 0.7 * f, 0.4 * f, 0.4 * f, 1.0 * f);
    }
    ribP.end(); ribB.end(); gl.end(); back.end();
    return t < DUR;
  }
  return api(obj, update, () => { for (const h of [main, boom, ...wisps.map(w => w.h)]) if (h && h.dispose) { try { h.dispose(); } catch (e) {} } });
}

// ================== 3. 冰晶雷暴（冰＋雷，3 秒） ==================
// 六顆大冰晶在 XY 平面圍成一圈（尖端朝外）繞 z 軸轉，一顆顆從無到有長出來、自轉、越長越長，旁邊再長出小冰晶；
// 中間一團旋轉的冷霧＋一陣陣往外噴的冰屑；閃電是「冰晶連冰晶」的鏈（依序跳、蓄滿後整圈連起來，內圈小冰晶也串進去）；
// 2.25 秒全部碎裂放電，噴出冰霧
export function createIceStorm(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 31, DUR = 3.0, TS = 2.25, RR = 0.72, N = 6, NI = mob ? 4 : 7, NSD = mob ? 1 : 2, NDUST = mob ? 18 : 40;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const back = Glows.get(4, { order: 0 }); obj.add(back.mesh);
  const mist = Puffs.get(mob ? 16 : 34, { order: 1, oct: 2, shade: [0.38, 0.46, 0.62], soft: 0.15 }); obj.add(mist.mesh);
  // fx1（概念圖：冰晶被捲進旋轉的霜風）：繞著中心旋轉的霜流（柔邊、沿長度有細絲紋）＋被捲著轉的細冰屑
  const NSW = mob ? 5 : 10, NSWP = 18, NSWD = mob ? 10 : 26;
  const frost = Ribbons.get(NSW * NSWP * 2 + 8, { order: 1, mode: 2, core: 0xffffff, halo: 0x9fbce4, coreW: 0, haloA: 0.5, streak: 9, minPx: 1 }); obj.add(frost.mesh);
  const SWP = new Array(NSWP * 3).fill(0), SWW = new Array(NSWP).fill(0), SWB = new Array(NSWP).fill(0);
  const cry = Solids.get(G.crystal, N * (1 + NSD) + NI, 1, { order: 2, flash: EL1.FUSE.iceStorm.flash }); obj.add(cry.mesh);
  const shards = Solids.get(G.shard, (mob ? 36 : 60) + NDUST + NSWD, 1, { order: 2, flash: EL1.FUSE.iceStorm.flash }); obj.add(shards.mesh);
  const rib = Ribbons.get(mob ? 3000 : 7000, { order: 3, mode: 1, core: EL1.FUSE.iceStorm.core, halo: EL1.FUSE.iceStorm.halo, ink: EL1.FUSE.iceStorm.ink, inkA: 0.5, haloA: 0.6 }); obj.add(rib.mesh);
  const gl = Glows.get(28, { order: 4 }); obj.add(gl.mesh);
  const q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), Y = new THREE.Vector3(0, 1, 0);
  const pos = [], tips = [], inner = [];
  const spin = t => 0.5 * t + 0.55 * t * t;
  // 長出來：0 → 1.12 → 1（彈一下）
  const grow = x => x <= 0 ? 0 : x < 1 ? easeOut(x, 3) * 1.12 : 1 + 0.12 * Math.exp(-(x - 1) * 5) * Math.cos((x - 1) * 9);
  function update(t) {
    mist.begin(t); frost.begin(); cry.begin(); shards.begin(); rib.begin(); gl.begin(); back.begin();
    const tc = Math.min(t, TS), ang0 = spin(tc); pos.length = 0; tips.length = 0; inner.length = 0;
    const charge = sstep(0.4, 1.6, t), alive = t < TS;
    // fx1：霜流——跟著冰晶環同方向轉、往內捲的螺旋帶；碎裂時往外甩開、淡掉
    { const F = sstep(0.05, 0.7, t) * (1 - sstep(TS + 0.1, DUR, t)), ex = t > TS ? easeOut((t - TS) / 0.6, 2) : 0;
      for (let i = 0; i < NSW; i++) {
        const r = RNG(seed, 1200 + i), r0 = RR * (0.35 + 0.75 * r()) * (1 + 0.8 * ex), th0 = r() * 6.28 + spin(tc) * (0.8 + 0.4 * r()) + ex * 1.2, arc = 1.0 + 1.3 * r(), z0 = (r() - 0.5) * 0.5, w = 0.05 + 0.06 * r(), tl = (r() - 0.5) * 0.8;
        for (let k = 0; k < NSWP; k++) {
          const u = k / (NSWP - 1), th = th0 - u * arc, rr = r0 * (1 + 0.6 * u), bell = Math.sin(u * Math.PI), y = Math.sin(th) * rr;
          SWP[k * 3] = Math.cos(th) * rr; SWP[k * 3 + 1] = y * Math.cos(tl); SWP[k * 3 + 2] = z0 + y * Math.sin(tl) + 0.1 * Math.sin(u * 4 + t * 2 + i);
          SWW[k] = w * (0.2 + 0.8 * bell) * (1 + ex); SWB[k] = 0.6 * bell * bell * F * (0.7 + 0.3 * charge) * (1 - ex);
        }
        frost.curve(SWP, SWW, SWB);
      }
      if (alive) for (let j = 0; j < NSWD; j++) {   // 被霜風捲著轉的細冰屑
        const r = RNG(seed, 1300 + j), rr = RR * (0.4 + 0.9 * r()), th = r() * 6.28 + spin(tc) * (1.1 + 0.5 * r()), z = (r() - 0.5) * 0.45;
        tumble(q, r, t, 4); const s = (0.012 + 0.016 * r()) * F;
        shards.add(Math.cos(th) * rr, Math.sin(th) * rr, z, q, s, s * 1.5, s, 1, 1, 1, 0.92, 0, 120 + j, 0.4, 0.3 * charge);
      } }
    const step = 0.11, ks = Math.floor(Math.max(0, t - 0.45) / step), hitPh = (Math.max(0, t - 0.45) % step) / step;
    for (let i = 0; i < N; i++) {
      const a = ang0 + i / N * 6.2832, rs = RNG(seed, i);
      const gi = grow((tc - i * 0.07) / 0.32), len = (0.62 + 0.26 * charge) * gi * (0.92 + 0.16 * rs());
      const r = RR * (0.62 + 0.38 * Math.min(gi, 1)) + 0.025 * Math.sin(t * 3 + i);
      const x = Math.cos(a) * r, y = Math.sin(a) * r, z = 0.1 * Math.sin(t * 2.3 + i * 1.7);
      pos.push([x, y, z]); tips.push([x + Math.cos(a) * len * 0.45, y + Math.sin(a) * len * 0.45, z]);
      if (!alive || gi <= 0) continue;
      // 主冰晶：尖端朝外、自轉；輪到電弧打到的那顆最亮
      _v.set(Math.cos(a), Math.sin(a), 0.18 * Math.sin(t * 1.7 + i)).normalize(); q.setFromUnitVectors(Y, _v); q2.setFromAxisAngle(Y, t * (1.6 + 0.5 * rs()) + i); q.multiply(q2);
      const lit = t > 0.45 ? (((ks % N) === i) ? (1 - hitPh) : (((ks - 1) % N) === i ? 0.4 * (1 - hitPh) : 0)) : 0;
      cry.add(x, y, z, q, 0.85 * Math.min(gi, 1.05), len, 0.85 * Math.min(gi, 1.05), 1, 1, 1, 0.95, 0, i * 3 + 1, 0, 0.7 * lit + 0.25 * charge);
      gl.add(tips[i][0], tips[i][1], z, 0.1 + 0.1 * lit, 0.5 * lit, 0.45 * lit, lit, 0.4 * lit, 0.9 * lit);
      // 從主冰晶根部斜長出來的小冰晶（晚一點才長）
      for (let k = 0; k < NSD; k++) {
        const sg = k ? -1 : 1, gs = grow((tc - 0.35 - i * 0.07 - k * 0.12) / 0.3); if (gs <= 0) continue;
        const aa = a + sg * (0.45 + 0.15 * rs()), bx = x - Math.cos(a) * 0.08, by = y - Math.sin(a) * 0.08;
        _v.set(Math.cos(aa), Math.sin(aa), sg * 0.35).normalize(); q.setFromUnitVectors(Y, _v); q2.setFromAxisAngle(Y, -t * 2.2 + k); q.multiply(q2);
        const sl = (0.26 + 0.12 * charge) * gs;
        cry.add(bx + _v.x * sl * 0.5, by + _v.y * sl * 0.5, z + _v.z * sl * 0.5, q, 0.5 * Math.min(gs, 1), sl, 0.5 * Math.min(gs, 1), 1, 1, 1, 0.92, 0, i * 3 + k + 40, 0.15, 0.3 * charge);
      }
    }
    // 內圈小冰晶：反方向快轉、有 3D 傾角，也會被電鏈串起來
    for (let j = 0; j < NI; j++) {
      const rs = RNG(seed, 50 + j), gi = grow((tc - 0.5 - j * 0.06) / 0.3);
      const a = -ang0 * 1.6 + j / NI * 6.2832, r = 0.36 + 0.05 * Math.sin(t * 2 + j), tl = 0.5 * Math.sin(j * 2.3);
      const x = Math.cos(a) * r, y = Math.sin(a) * r * Math.cos(tl), z = Math.sin(a) * r * Math.sin(tl) + 0.05;
      inner.push([x, y, z]); if (!alive || gi <= 0) continue;
      tumble(q, rs, t, 1.5); const s = (0.3 + 0.08 * rs()) * Math.min(gi, 1.1);
      cry.add(x, y, z, q, 0.5 * s, s, 0.5 * s, 1, 1, 1, 0.9, 0, 60 + j, 0.1, 0.4 * charge);
    }
    // 電鏈：主電弧依序跳（冰晶 → 下一顆冰晶）；蓄電越久整圈越多段一起亮；內圈小冰晶彼此、和外圈冰晶之間也有細電弧
    if (t > 0.45 && alive) {
      const i0 = ks % N, i1 = (ks + 1) % N; const rc = RNG(seed, 100, ks), rf = RNG(seed, 101, Math.floor(t * 50));
      const f = 1 - 0.6 * hitPh;
      strike(rib, rc, rf, tips[i0], tips[i1], { lv: mob ? 5 : 6, ro: 0.26, w0: 0.03, w1: 0.024, b0: 2.0 * f, b1: 1.7 * f, br: 1, sp: 0.9, bl: 0.3 }, 1);
      const ring = Math.round(N * charge);
      for (let j = 0; j < ring; j++) {
        const a = (i1 + j) % N, b = (a + 1) % N; if (a === i0) continue;
        const kk = Math.floor(t * 12 + j * 0.31); const rc2 = RNG(seed, 200 + j, kk), rf2 = RNG(seed, 201 + j, Math.floor(t * 50));
        const fl = 0.65 + 0.35 * Math.sin(t * 40 + j * 2);
        strike(rib, rc2, rf2, tips[a], tips[b], { lv: mob ? 4 : 5, ro: 0.28, w0: 0.022, w1: 0.018, b0: 1.4 * fl * charge, b1: 1.3 * fl * charge, br: 0, sp: 1, bl: 0.3 }, 0);
      }
      // 內圈：小冰晶串成內環，偶爾一條連到外圈的冰晶
      if (charge > 0.2) for (let j = 0; j < NI; j++) {
        const kk = Math.floor(t * 9 + j * 0.43), ph = (t * 9 + j * 0.43) % 1; if (ph > 0.6 || H(seed, 250 + j, kk) > 0.35 + 0.5 * charge) continue;
        const rc2 = RNG(seed, 260 + j, kk), rf2 = RNG(seed, 261 + j, Math.floor(t * 50));
        const toOut = rc2() < 0.35, b = toOut ? pos[Math.floor(rc2() * N)] : inner[(j + 1) % NI];
        strike(rib, rc2, rf2, inner[j], b, { lv: 4, ro: 0.3, w0: 0.016, w1: 0.012, b0: 1.3 * (1 - ph / 0.6) * charge, b1: 1.0 * charge, br: 0, sp: 1, bl: 0.3 }, 0);
      }
      const ck = 0.2 + 0.4 * charge; gl.add(0, 0, 0.05, 0.22 + 0.12 * charge, 0.55 * ck, 0.6 * ck, ck, 0.35 * ck, 0.7 * charge);
    }
    // 核心：一團旋轉的冷霧（越蓄越濃），加上外圈稀薄寒氣
    const NMc = mob ? 8 : 18;
    for (let j = 0; j < NMc; j++) {
      const rs = RNG(seed, 400 + j), a = rs() * 6.28 + ang0 * (0.8 + 0.6 * rs()), r = 0.08 + 0.26 * rs() * (0.6 + 0.4 * charge);
      const e = sstep(0.1, 0.7, t), x = Math.cos(a) * r, y = Math.sin(a) * r, z = (rs() - 0.5) * 0.25;
      const sz = (0.13 + 0.1 * rs()) * (0.7 + 0.5 * charge) + (t > TS ? (t - TS) * 0.9 : 0);
      mist.add(x, y, z, sz, 0.82, 0.9, 1, (0.2 + 0.18 * charge) * e * (1 - sstep(TS + 0.15, DUR, t)), 0.45, 0.6, 1, 0.12 + 0.25 * charge, j * 11, 1.4);   // fx1：冷霧自發光降低（有體積、不是一團光）
    }
    for (let j = 0; j < (mob ? 6 : 12); j++) {
      const rs = RNG(seed, 450 + j), a = rs() * 6.28 + ang0 * 0.5, r = RR * (0.8 + 0.45 * rs());
      const e = sstep(0, 0.6, t), x = Math.cos(a) * r, y = Math.sin(a) * r, z = (rs() - 0.5) * 0.35;
      mist.add(x, y, z, 0.17 + 0.1 * rs(), 0.86, 0.92, 1, 0.12 * e * (1 - sstep(TS, TS + 0.3, t)), 0.5, 0.6, 1, 0.25 * charge, j * 13 + 5, 1.2);
    }
    // 冰屑：從核心一陣一陣往外噴（小、很多、帶一點電光）
    if (alive) for (let j = 0; j < NDUST; j++) {
      const P0 = 0.55 + 0.35 * H(seed, 470, j), ph0 = t / P0 + H(seed, 471, j), k = Math.floor(ph0), ph = ph0 - k; if (t - ph * P0 < 0.35) continue;
      const rs = RNG(seed, 480 + j, k), d = unit(rs); d[2] *= 0.5; const dn = norm(d), rr = 0.05 + 0.75 * easeOut(ph, 2);
      tumble(q, rs, t, 5); const s = (0.012 + 0.016 * rs()) * Math.sin(Math.PI * ph) * (0.6 + 0.4 * charge);
      shards.add(dn[0] * rr, dn[1] * rr, dn[2] * rr, q, s, s, s, 1, 1, 1, 0.95, 0, 90 + j, 0.4, 0.5 * charge);
    }
    // 碎裂：碎冰飛散＋冰霧噴開＋放射閃電
    const ts = t - TS;
    if (ts >= 0) {
      const per = Math.floor((mob ? 36 : 60) / N), e = ts / (DUR - TS);
      for (let i = 0; i < N; i++) {
        const a = ang0 + i / N * 6.2832, c = pos[i];
        for (let j = 0; j < per; j++) {
          const rs = RNG(seed, 500 + i, j); const d = unit(rs); const out = 1.2 + 1.6 * rs();
          const vx = Math.cos(a) * out * 0.7 + d[0] * 0.8, vy = Math.sin(a) * out * 0.7 + d[1] * 0.8, vz = d[2] * 1.0;
          const kk = 2.2, s = (1 - Math.exp(-kk * ts)) / kk;
          tumble(q, rs, ts, 4); const sz = (0.035 + 0.06 * rs()) * (1 - sstep(0.55, 1, e));
          const off = (rs() - 0.5) * 0.3;
          shards.add(c[0] + Math.cos(a) * off + vx * s, c[1] + Math.sin(a) * off + vy * s - 0.6 * ts * ts, c[2] + vz * s, q, sz, sz * 1.3, sz, 1, 1, 1, 0.95, 0, i * 7 + j, 0.2, 0.8 * Math.exp(-ts * 6));
        }
        // 每顆冰晶碎掉的地方噴出一團冰霧
        for (let j = 0; j < (mob ? 1 : 2); j++) {
          const rs = RNG(seed, 560 + i, j), s = 0.06 + 0.5 * easeOut(ts / 0.6, 2) * (0.6 + 0.4 * rs());
          mist.add(c[0] + Math.cos(a) * s, c[1] + Math.sin(a) * s, c[2] + (rs() - 0.5) * 0.2, (0.12 + 0.26 * easeOut(e, 2)) * (0.8 + 0.4 * rs()), 0.9, 0.95, 1, 0.42 * (1 - sstep(0.35, 1, e)), 0.5, 0.6, 1, 0.6 * Math.exp(-ts * 5), 70 + i * 3 + j, 1.2);
        }
      }
      const dirs = pos.map(p => norm([p[0], p[1], p[2]])).concat(Array.from({ length: 6 }, (_, j) => unit(RNG(seed, 600 + j))));
      burstBolts(rib, seed + 7, ts, { n: mob ? 9 : 12, len: 1.4, w: 0.04, dur: DUR - TS, mob, dirs });
      const f = Math.exp(-ts * 10);   // fx1：碎裂的閃光小而短（不糊成一大團光）
      gl.add(0, 0, 0, 0.42 * (0.6 + 0.4 * f), 0.7 * f, 0.75 * f, f, 0.55 * f, 1.4 * f);
      for (let i = 0; i < N; i++) gl.add(pos[i][0], pos[i][1], pos[i][2], 0.14, 0.6 * f, 0.65 * f, f, 0.45 * f, 1.0 * f);
    }
    const bk = 0.07 * (0.4 + 0.6 * charge) * (1 - sstep(TS, DUR, t)); back.add(0, 0, 0, 1.5, 0.4 * bk, 0.35 * bk, 0.8 * bk, bk, 0);
    mist.end(); frost.end(); cry.end(); shards.end(); rib.end(); gl.end(); back.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 6. 磁暴岩（雷＋土，3 秒） ==================
// 岩石被磁力從下方浮起、繞中心轉，岩石之間紫色電弧；2.2 秒被吸向中心，2.45 秒互相撞碎
export function createMagnetRocks(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 41, DUR = 3.0, TP = 2.2, TX = 2.45, NR = mob ? 5 : 7, NP = mob ? 6 : 14;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const back = Glows.get(4, { order: 0 }); obj.add(back.mesh);
  const dust = Puffs.get(mob ? 14 : 30, { order: 1, oct: mob ? 2 : 3, shade: [0.55, 0.52, 0.5], soft: 0.25 }); obj.add(dust.mesh);
  const rocksA = Solids.get(G.rockA, NR, 0, { order: 2 }); obj.add(rocksA.mesh);
  const peb = Solids.get(G.pebble, NP + (mob ? 26 : 56), 0, { order: 2 }); obj.add(peb.mesh);
  // fx1（概念圖：深色玄武岩浮在空中，岩石之間佈滿紫色的細電網）：電弧加多、加細，岩石表面也有爬動的小電弧
  const rib = Ribbons.get(mob ? 4500 : 10000, { order: 3, mode: 1, core: EL1.FUSE.magnet.core, halo: EL1.FUSE.magnet.halo, ink: EL1.FUSE.magnet.ink, inkA: 0.5, haloA: 0.6 }); obj.add(rib.mesh);
  const gl = Glows.get(20, { order: 4 }); obj.add(gl.mesh);
  const q = new THREE.Quaternion(); const P = [];
  const RC = [0.34, 0.32, 0.31];   // 玄武岩色（暗、略冷）
  const orb = Array.from({ length: NR + NP }, (_, i) => {
    const r = RNG(seed, i), big = i < NR;
    return { R: big ? 0.66 + 0.28 * r() : 0.4 + 0.65 * r(), inc: (r() - 0.5) * 2.6, node: r() * 6.28, ph: i / (big ? NR : NP) * 6.28 + r() * 0.5, w: (big ? 1.1 : 1.6) * (0.8 + 0.4 * r()), sz: big ? 0.19 + 0.11 * r() : 0.03 + 0.035 * r(), y0: -0.9 - 0.3 * r(), del: r() * 0.3, sx: 0.8 + 0.4 * r(), sy: 0.75 + 0.4 * r() };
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
  function update(t) {
    dust.begin(t); rocksA.begin(); peb.begin(); rib.begin(); gl.begin(); back.begin(); P.length = 0;
    const charge = sstep(0.3, 1.2, t);
    if (t < TX) {
      for (let i = 0; i < NR + NP; i++) {
        const o = orb[i], p = rockPos(o, t, [0, 0, 0]); P.push(p);
        const rs = RNG(seed, 50 + i); tumble(q, rs, t, 0.5);
        const s = o.sz, fl = i < NR ? 0.1 * charge * (0.6 + 0.4 * Math.sin(t * 30 + i * 2)) : 0;
        (i < NR ? rocksA : peb).add(p[0], p[1], p[2], q, s * o.sx, s * o.sy, s, RC[0], RC[1], RC[2], 1, 0, i * 5 + 2, 0, fl);
      }
      for (let ii = 0; ii < NR * 2; ii++) {   // fx1：每顆岩石連到下一顆和隔一顆（電網）
        const i = ii % NR, j = (i + 1 + (ii >= NR ? 1 : 0)) % NR; const kk = Math.floor(t * 11 + ii * 0.29), ph = (t * 11 + ii * 0.29) % 1;
        const on = H(seed, 70 + ii, kk) < (ii >= NR ? 0.7 : 0.85) * charge + 0.12; if (!on || t < 0.35) continue;
        const rc = RNG(seed, 71 + i, kk), rf = RNG(seed, 72 + i, Math.floor(t * 45)), f = (1 - ph * 0.6) * charge;
        const a = P[i], b = P[j], da = norm([b[0] - a[0], b[1] - a[1], b[2] - a[2]]);
        const sa = orb[i].sz * 0.8, sb = orb[j].sz * 0.8;
        strike(rib, rc, rf, [a[0] + da[0] * sa, a[1] + da[1] * sa, a[2] + da[2] * sa], [b[0] - da[0] * sb, b[1] - da[1] * sb, b[2] - da[2] * sb], { lv: mob ? 5 : 6, ro: 0.32, w0: ii >= NR ? 0.016 : 0.024, w1: 0.012, b0: 1.6 * f, b1: 1.3 * f, br: mob ? 1 : 3, sp: 1.1, bl: 0.4 }, 1);
      }
      // fx1：岩石表面爬動的小電弧（從一點繞到另一點，貼著岩石外面）＋往外亂竄的細電絲
      if (t > 0.3) for (let i = 0; i < NR; i++) {
        const kk = Math.floor(t * 14 + i * 0.53), rc = RNG(seed, 1400 + i, kk), rf = RNG(seed, 1401 + i, Math.floor(t * 45)); if (rc() > 0.35 + 0.55 * charge) continue;
        const c = P[i], s = orb[i].sz * 0.95, u = unit(rc), v = norm([u[0] + rc() - 0.5, u[1] + rc() - 0.5, u[2] + rc() - 0.5]);
        strike(rib, rc, rf, [c[0] + u[0] * s, c[1] + u[1] * s, c[2] + u[2] * s], [c[0] + v[0] * s * 1.1, c[1] + v[1] * s * 1.1, c[2] + v[2] * s * 1.1], { lv: 4, ro: 0.45, w0: 0.012, w1: 0.008, b0: 1.5 * charge, b1: 1.1 * charge, br: 0, sp: 1, bl: 0.3 }, 0);
        if (rc() < 0.6) { const d = unit(rc), L = s + 0.25 + 0.35 * rc(); strike(rib, rc, rf, [c[0] + d[0] * s, c[1] + d[1] * s, c[2] + d[2] * s], [c[0] + d[0] * L, c[1] + d[1] * L, c[2] + d[2] * L], { lv: 4, ro: 0.35, w0: 0.012, w1: 0.004, b0: 1.3 * charge, b1: 0.3, br: 1, sp: 1.2, bl: 0.5 }, 1); }
      }
      for (let j = 0; j < (mob ? 3 : 7); j++) {   // fx1：中心 → 岩石、岩石 → 小碎石的電弧加多
        const kk = Math.floor(t * 8 + j * 0.37), ph = (t * 8 + j * 0.37) % 1; if (ph > 0.5 || t < 0.5) continue;
        const rc = RNG(seed, 90 + j, kk), rf = RNG(seed, 91 + j, Math.floor(t * 45)); const a = j >= (mob ? 2 : 4) ? P[NR + Math.floor(rc() * NP)] : P[Math.floor(rc() * NR)];
        strike(rib, rc, rf, [0, 0, 0], a, { lv: 5, ro: 0.3, w0: 0.028, w1: 0.012, b0: 1.5 * (1 - ph * 2) * charge, b1: 0.9 * charge, br: 1, sp: 1.1, bl: 0.4 }, 1);
      }
      const pu = (0.8 + 0.2 * Math.sin(t * 27)) * charge, pull = t > TP ? sstep(TP, TX, t) : 0;
      gl.add(0, 0, 0, 0.16 + 0.1 * pull, pu, 0.9 * pu, pu, 0.6 * pu, 1.3 * pu + pull);
      gl.add(0, 0, 0, 0.36, 0.4 * pu, 0.22 * pu, 0.8 * pu, 0.25 * pu, 0);   // fx1：外圈紫光縮小
      const bk = 0.07 * charge; back.add(0, 0, 0, 1.5, 0.5 * bk, 0.3 * bk, 0.85 * bk, bk, 0);
    }
    const tx = t - TX;
    if (tx >= 0) {
      const e = tx / (DUR - TX), M = mob ? 26 : 56;
      for (let i = 0; i < M; i++) {
        const rs = RNG(seed, 800 + i); const d = unit(rs); const v = 1.8 + 2.2 * rs(), k = 1.4, s = 0.08 + (1 - Math.exp(-k * tx)) / k * v;
        tumble(q, rs, tx, 3); const sz = (0.035 + 0.07 * rs()) * (1 - sstep(0.75, 1, e));
        peb.add(d[0] * s, d[1] * s - 1.4 * tx * tx, d[2] * s, q, sz * 1.2, sz, sz, RC[0], RC[1], RC[2], 1, 0, i, 0, 0.25 * Math.exp(-tx * 8));
      }
      for (let j = 0; j < (mob ? 14 : 30); j++) {
        const rs = RNG(seed, 900 + j); const d = unit(rs); const v = 1.0 + 1.4 * rs(), s = 0.1 + (1 - Math.exp(-2.5 * tx)) / 2.5 * v;
        dust.add(d[0] * s, d[1] * s + 0.1 * tx, d[2] * s, (0.1 + 0.26 * easeOut(tx / 0.5)) * (0.6 + 0.6 * rs()), 0.6, 0.55, 0.5, 0.75 * (1 - sstep(0.3, 1, e)), 0.6, 0.4, 1, 0.5 * Math.exp(-tx * 5), j * 7, 1.15);
      }
      burstBolts(rib, seed + 5, tx, { n: mob ? 5 : 8, len: 1.2, w: 0.04, dur: DUR - TX, mob });
      const f = Math.exp(-tx * 9);
      gl.add(0, 0, 0, 1.0 * (0.6 + 0.4 * f), 0.85 * f, 0.75 * f, f, 0.6 * f, 1.8 * f);
    }
    dust.end(); rocksA.end(); peb.end(); rib.end(); gl.end(); back.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ---------------- 共用：地裂（貼地網格，Voronoi 裂縫＋放射裂縫） ----------------
// kind 0＝熔岩（紅橘發光裂縫＋燒黑地面）、1＝土（深色裂縫＋塵土）、2＝冰霜（沿 x 方向一條結霜帶）
const GC_VS = `varying vec3 vP; void main(){ vP=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
const GC_FS = `uniform float uT; uniform float uR; uniform float uRM; uniform float uA; uniform float uKind; uniform float uF; uniform float uW; uniform float uGlow; uniform float uSeed; uniform vec2 uBand;
varying vec3 vP; ${NOISE}
vec2 h22(vec2 p){ return vec2(h21(p),h21(p+17.3)); }
void main(){ vec2 p=vP.xz; float r=length(p); float an=atan(p.y,p.x);
 vec2 w=p+(vec2(n2(p*4.+uSeed),n2(p*4.+uSeed+7.))-.5)*.14;
 vec2 g=w*uF; vec2 i=floor(g), f=fract(g); float d1=8.,d2=8.;
 for(int y=-1;y<=1;y++) for(int x=-1;x<=1;x++){ vec2 b=vec2(float(x),float(y)); vec2 o=h22(i+b+uSeed); vec2 rr=b+o-f; float d=dot(rr,rr); if(d<d1){d2=d1;d1=d;} else if(d<d2){d2=d;} }
 float edgeW=(sqrt(d2)-sqrt(d1))/uF;
 float K=7.; float ra=an/6.2832*K+(n2(vec2(r*3.5,an*1.3+uSeed))-.5)*.35; float rayD=abs(fract(ra)-.5)*(6.2832/K)*r;
 float RM=uRM, reach;
 if(uKind>1.5){ reach=smoothstep(uBand.x+.05,uBand.x-.25,p.x)*smoothstep(uBand.y,uBand.y*.4,abs(p.y)+(n2(p*3.+uSeed)-.5)*.25)*smoothstep(RM,RM*.85,abs(p.x)); }
 else reach=smoothstep(uR*(.8+.35*n2(vec2(an*2.5,uSeed))),uR*(.6+.3*n2(vec2(an*2.5,uSeed))),r)*smoothstep(RM,RM*.75,r);
 float cw=uW*(1.-.55*clamp(r/RM,0.,1.));
 float crack=max(smoothstep(cw,cw*.25,edgeW)*smoothstep(.05,.25,r+.2), uKind>1.5?0.:smoothstep(cw*1.5,cw*.35,rayD)*smoothstep(.04,.12,r))*reach;
 float nz=n2(p*9.+uSeed), nz2=n2(p*23.+uSeed);
 vec3 c; float a;
 if(uKind<.5){
   float dark=.55*reach*(.7+.3*nz);
   float hal=exp(-min(edgeW,rayD+.02)/(cw*2.5))*reach;
   vec3 hot=mix(vec3(.75,.08,.01),vec3(1.,.78,.3),smoothstep(.45,1.,crack)*(.6+.4*nz2))*uGlow;
   c=vec3(.07,.045,.035)*(.7+.6*nz2)*dark*(1.-crack)+hot*crack*1.5+vec3(1.,.32,.05)*hal*.35*uGlow;
   a=max(dark*(1.-crack),crack*.95);
 } else if(uKind<1.5){
   float dust=.22*reach*(.6+.4*nz);
   float lip=smoothstep(cw*3.,cw,edgeW)*(1.-crack)*reach;
   c=vec3(.66,.58,.47)*dust*(1.-crack)+vec3(.05,.035,.025)*crack+vec3(.78,.7,.58)*lip*.4;
   a=max(dust,max(crack*.92,lip*.4));
 } else {
   float fr=reach*(.35+.65*nz)*(.55+.45*smoothstep(cw*4.,0.,edgeW));
   c=mix(vec3(.62,.78,.92),vec3(.96,.99,1.),nz2)*fr; a=fr*.75;
 }
 a*=uA; gl_FragColor=vec4(c*uA,a); }`;
function crackMat(kind, o = {}) {
  return new THREE.ShaderMaterial({
    uniforms: { uT: { value: 0 }, uR: { value: 0 }, uRM: { value: o.rm ?? 1.4 }, uA: { value: 1 }, uKind: { value: kind }, uF: { value: o.f ?? 3.2 }, uW: { value: o.w ?? 0.035 }, uGlow: { value: 1 }, uSeed: { value: o.seed ?? 3 }, uBand: { value: new THREE.Vector2(-9, 0.4) } },
    vertexShader: GC_VS, fragmentShader: GC_FS, ...PM, depthTest: false
  });
}
function crackMesh(kind, o = {}) {
  const R = o.rm ?? 1.4; const g = new THREE.PlaneGeometry(R * 2, o.band ? (o.bh ?? 1) * 2 : R * 2).rotateX(-Math.PI / 2);
  const m = new THREE.Mesh(g, crackMat(kind, o)); m.position.y = 0.004; m.renderOrder = o.order ?? 0; m.frustumCulled = false;
  m.layers.set(31);   // 不畫地面的裂縫（使用者：招式不要影響地表）—— 物件還在，程式其他地方照常更新它
  return m;
}

// 熔岩柱 shader：往上流動的熔岩（面向鏡頭處最亮），表面有暗色結皮條紋
const JET_VS = `uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vE;
void main(){ vec3 p=position; p.x+=sin(p.y*7.-uT*9.)*.035*p.y; p.z+=cos(p.y*6.-uT*7.)*.03*p.y; vP=position; vN=normalMatrix*normal;
 vec4 mv=modelViewMatrix*vec4(p,1.); vE=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):-mv.xyz; gl_Position=projectionMatrix*mv; }`;
const JET_FS = `uniform float uT; uniform float uA; varying vec3 vP; varying vec3 vN; varying vec3 vE; ${NOISE}
void main(){ vec3 N=normalize(vN),E=normalize(vE); float ndv=abs(dot(N,E));
 float fl=vn(vec3(vP.x*7.,vP.y*3.5-uT*4.,vP.z*7.)); float fl2=vn(vec3(vP.x*15.,vP.y*8.-uT*7.,vP.z*15.));
 float crust=smoothstep(.5,.78,fl*.6+fl2*.5);
 float rid=pow(1.-abs(vn(vec3(vP.x*9.,vP.y*2.2-uT*5.,vP.z*9.))*2.-1.),8.);
 vec3 c=mix(vec3(.78,.1,.02),vec3(1.,.8,.34),pow(ndv,1.3)*(.45+.55*fl2));
 c=mix(c,vec3(.14,.04,.02),crust*.8*(1.-.5*ndv))+vec3(1.,.9,.6)*rid*.7;
 float top=smoothstep(1.,.55,vP.y)*smoothstep(-.02,.06,vP.y);
 float a=clamp(smoothstep(0.,.35,ndv+fl*.25),0.,1.)*top*uA;
 gl_FragColor=vec4(c*a*1.25,a); }`;

// ================== 4. 熔岩爆（火＋土，4 秒；原點＝地面） ==================
export function createLavaBurst(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 51, DUR = 4.0, NB = mob ? 16 : 34, NK = mob ? 8 : 18, NFL = mob ? 10 : 22;   // fx1：岩塊加多（概念圖：大量黑色岩塊被炸飛）
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const cracks = crackMesh(0, { rm: 1.45, f: 3.0, w: 0.04, seed: 5, order: 0 }); obj.add(cracks);
  const smoke = Puffs.get(mob ? 12 : 26, { order: 1, oct: mob ? 2 : 3, shade: [0.3, 0.28, 0.29], soft: 0.22 }); obj.add(smoke.mesh);
  // fx1：熔岩柱外面一層翻騰的火焰（自發光的體積雲團，從噴口往上竄、變暗成煙）＝火柱有體積、有層次
  const flame = Puffs.get(NFL, { order: 2, oct: mob ? 2 : 3, shade: [0.35, 0.2, 0.15], soft: 0.3 }); obj.add(flame.mesh);
  const back = Glows.get(6, { order: 1 }); obj.add(back.mesh);
  // 效能：熔岩柱的網格共用一份、材質進池子
  const jet = meshPart('J', geoOf('jet' + (mob ? 1 : 0), () => new THREE.CylinderGeometry(0.1, 0.22, 1, mob ? 10 : 16, mob ? 4 : 8, true).translate(0, 0.5, 0)), 2,
    () => new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uA: { value: 1 } }, vertexShader: JET_VS, fragmentShader: JET_FS, ...PM, depthTest: false, side: THREE.DoubleSide })).mesh;
  obj.add(jet);
  const trail = Ribbons.get(mob ? 500 : 1200, { order: 2, core: EL1.FUSE.lava.trailCore, halo: EL1.FUSE.lava.trailHalo, coreW: 0.25, haloA: 0.7 }); obj.add(trail.mesh);
  const blobs = Solids.get(G.drop, NB, 0, { order: 3, hotA: EL1.FUSE.lava.hotA, hotB: EL1.FUSE.lava.hotB, crf: 0.45, smooth: true }); obj.add(blobs.mesh);
  const chunks = Solids.get(G.rockA, NK, 0, { order: 3, hotA: 0xd8280a, hotB: 0xffc060, crf: 0.6 }); obj.add(chunks.mesh);
  const sp = Ribbons.get(mob ? 400 : 900, { order: 4, core: 0xfff0c0, halo: 0xff5a10, coreW: 0.4, haloA: 0.6 }); obj.add(sp.mesh);
  const gl = Glows.get(8, { order: 5 }); obj.add(gl.mesh);
  const q = new THREE.Quaternion();
  const GR = 6.0, TRP = new Array(18).fill(0), TRW = new Array(6).fill(0), TRB = new Array(6).fill(0);
  const fade = t => 1 - sstep(3.4, DUR, t);
  // 拋物線：起點（噴口附近）、速度
  function blob(i) { const r = RNG(seed, i); const a = r() * 6.28, h = 0.35 + 1.0 * r(); return { t0: 0.12 + (i / NB) * 2.9 + 0.08 * r(), vx: Math.cos(a) * h, vz: Math.sin(a) * h, vy: 3.0 + 1.7 * r(), sz: 0.035 + 0.04 * r(), r }; }
  const BL = Array.from({ length: NB }, (_, i) => blob(i));
  function update(t) {
    smoke.begin(t); flame.begin(t); back.begin(); trail.begin(); blobs.begin(); chunks.begin(); sp.begin(); gl.begin();
    const F = fade(t);
    // 地裂：0.35 秒內裂開到最大，裂縫發光脈動
    const U = cracks.material.uniforms; U.uR.value = 1.4 * easeOut(t / 0.4, 2); U.uT.value = t; U.uGlow.value = (0.85 + 0.15 * Math.sin(t * 9)) * (0.6 + 0.4 * F); U.uA.value = F;
    // 中央噴發的熔岩柱
    const act = sstep(0.08, 0.25, t) * (1 - sstep(3.0, 3.5, t));
    const hgt = (1.05 + 0.3 * Math.sin(t * 7.3) + 0.15 * Math.sin(t * 13.1 + 1)) * act;
    jet.visible = hgt > 0.02; jet.scale.set(1 + 0.15 * Math.sin(t * 11), Math.max(hgt, 0.01), 1 + 0.15 * Math.sin(t * 11)); jet.material.uniforms.uT.value = t;
    // fx1：火焰雲團——沿熔岩柱往上竄（白黃 → 橘 → 暗紅 → 變成煙），柱子越高火越高
    for (let j = 0; j < NFL; j++) {
      const P0 = 0.55 + 0.25 * H(seed, 1500 + j), ph0 = t / P0 + H(seed, 1501 + j), k = Math.floor(ph0), ph = ph0 - k; if (t - ph * P0 < 0.08) continue;
      const rs = RNG(seed, 1502 + j, k), a = rs() * 6.28, rr = (0.05 + 0.12 * rs()) * (1 + 0.8 * ph), y = 0.04 + ph * (0.5 + 0.9 * rs()) * Math.max(0.4, hgt);
      const heat = 1 - ph, ek = (0.8 + 2.2 * heat * heat) * act, sz = (0.11 + 0.15 * rs()) * (0.6 + 0.7 * Math.sin(Math.PI * Math.min(1, ph * 1.3)));
      flame.add(Math.cos(a) * rr + 0.04 * Math.sin(t * 9 + j), y, Math.sin(a) * rr, sz, 0.2 + 0.1 * heat, 0.08, 0.05, 0.8 * Math.sin(Math.PI * Math.min(1, ph * 1.15)) * act, 1, 0.3 + 0.5 * heat * heat, 0.06 + 0.2 * heat * heat * heat, ek, j * 11 + k, 1.4);
    }
    // 噴口強光
    const pu = 0.85 + 0.15 * Math.sin(t * 17);
    gl.add(0, 0.08, 0, 0.28 * act, 1 * pu * act, 0.55 * pu * act, 0.15 * act, 0.45 * act, 0.6 * act);   // V0.1.28 classic：噴口光縮小（以前橘色柔光球蓋住畫面）
    back.add(0, 0.25, 0, 0.6, 0.5 * 0.12 * F, 0.12 * 0.12 * F, 0.02 * F, 0.08 * F, 0);
    // 熔岩塊：持續噴出、畫拋物線，落地攤平後冷卻
    for (let i = 0; i < NB; i++) {
      const b = BL[i], tt = t - b.t0; if (tt < 0) continue;
      const tl = 2 * b.vy / GR, land = tt > tl;
      const te = Math.min(tt, tl);
      const x = b.vx * te, z = b.vz * te, y = Math.max(0, b.vy * te - 0.5 * GR * te * te);
      const after = land ? tt - tl : 0; if (after > 0.9) continue;
      const cool = land ? 0.85 - 0.5 * (after / 0.9) : 1 - 0.1 * (te / tl);
      const a = land ? 1 - sstep(0.4, 0.9, after) : 1;
      if (!land) {
        const vy = b.vy - GR * te, vl = Math.hypot(b.vx, vy, b.vz);
        q.setFromUnitVectors(_v.set(0, 1, 0), _v2.set(b.vx / vl, vy / vl, b.vz / vl));
        blobs.add(x, y, z, q, b.sz, b.sz * (1 + 0.12 * vl), b.sz, 0.25, 0.1, 0.06, a * F, cool, i);
        // 拖尾：沿拋物線往回取幾個點
        const P = TRP, W = TRW, Bv = TRB; const NS = 6;   // 效能：固定長度的暫存陣列
        for (let k = 0; k < NS; k++) { const tk = Math.max(0, te - k * 0.035); P[k * 3] = b.vx * tk; P[k * 3 + 1] = Math.max(0, b.vy * tk - 0.5 * GR * tk * tk); P[k * 3 + 2] = b.vz * tk; W[k] = b.sz * 0.8 * (1 - k / NS); Bv[k] = 1.2 * (1 - k / NS) * F; }
        trail.curve(P, W, Bv);
      } else {
        q.identity(); const sp2 = 1 + 0.6 * sstep(0, 0.12, after);
        blobs.add(x, 0.01, z, q, b.sz * 1.5 * sp2, b.sz * 0.35, b.sz * 1.5 * sp2, 0.25, 0.1, 0.06, a * F, cool, i);
      }
    }
    // 開場被炸飛的大塊熔岩石（裂縫發光、翻滾、落地）
    for (let i = 0; i < NK; i++) {
      const r = RNG(seed, 200 + i), a0 = r() * 6.28, h = 0.8 + 0.9 * r(), vy = 2.4 + 1.6 * r(), tt = t - 0.1 - 0.05 * r(); if (tt < 0) continue;
      const tl = 2 * vy / GR, te = Math.min(tt, tl), after = Math.max(0, tt - tl);
      const x = Math.cos(a0) * (0.15 + h * te), z = Math.sin(a0) * (0.15 + h * te), y = Math.max(0, vy * te - 0.5 * GR * te * te);
      tumble(q, r, te, 2.5); const s = (0.05 + 0.08 * r()) * (i % 3 === 0 ? 1.2 : 0.8), hot = i % 3 === 0;   // fx1：三分之一是燒紅的熔岩石，其他是黑色岩塊（只有細縫微亮）
      chunks.add(x, y + s * 0.6, z, q, s * 1.2, s, s * 1.1, 0.12, 0.11, 0.11, F * (1 - sstep(2.6, 3.4, t)), hot ? 0.65 - 0.3 * clamp(after / 2, 0, 1) : 0.22 * Math.exp(-tt * 1.5), i * 3);
    }
    // 黑煙（上升、翻滾，底部被熔岩映紅）
    for (let j = 0; j < (mob ? 12 : 26); j++) {
      const rs = RNG(seed, 400 + j); const t0 = 0.2 + j / (mob ? 12 : 26) * 2.6, tt = t - t0; if (tt < 0) continue; const life = 1.6 + 0.6 * rs(), e = tt / life; if (e >= 1) continue;
      const a = rs() * 6.28, rr = 0.08 + 0.3 * e * rs();
      const y = 0.4 + (0.55 + 0.3 * rs()) * tt + 0.1 * tt * tt, x = Math.cos(a) * rr + 0.12 * tt, z = Math.sin(a) * rr;
      const glow = Math.exp(-tt * 2.2);
      smoke.add(x, y, z, (0.14 + 0.32 * easeOut(e, 2)) * (0.7 + 0.5 * rs()), 0.26, 0.24, 0.24, 0.62 * sstep(0, 0.12, e) * (1 - sstep(0.5, 1, e)) * F, 1, 0.32, 0.06, 0.9 * glow, j * 9 + 1, 1.2);
    }
    // 火星／餘燼：從噴口往上噴
    for (let i = 0; i < (mob ? 20 : 48); i++) {
      const P0 = 0.5 + 0.4 * H(seed, i, 1), ph0 = t / P0 + H(seed, i, 2), k = Math.floor(ph0), ph = ph0 - k; if (t - ph * P0 < 0.15 || t > 3.3) continue;
      const rs = RNG(seed, i, k, 3), a = rs() * 6.28, h = 0.3 + 0.8 * rs(), vy = 2 + 2.5 * rs(), tt = ph * P0;
      const x = Math.cos(a) * h * tt, z = Math.sin(a) * h * tt, y = 0.05 + vy * tt - 2.5 * tt * tt;
      if (y < 0) continue;
      sp.spark(x, y, z, Math.cos(a) * h, vy - 5 * tt, Math.sin(a) * h, 0.03, 0.01, (1 - ph) * 1.4 * F);
    }
    smoke.end(); flame.end(); back.end(); trail.end(); blobs.end(); chunks.end(); sp.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 5. 冰岩崩（冰＋土，3 秒；原點＝地面） ==================
// 冰柱從中心往外一圈圈放射狀刺出（中間最高、外圈較矮、往外傾、高低錯落；朝鏡頭那側較矮不擋視線），
// 停留時冰柱還會慢慢長、表面有光掃過、根部冒寒氣；2.3 秒全部碎裂、噴出冰霧
export function createGlacier(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 61, DUR = 3.0, TS = 2.3;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const frost = crackMesh(2, { rm: 1.6, band: true, bh: 0.55, f: 4.5, w: 0.03, seed: 9, order: 0 }); obj.add(frost);
  // 叢的配置：中心 1 叢＋內圈 6 叢＋外圈（手機 4／電腦 8）叢
  const SPOTS = [[0, 0, 0]]; const N1 = 6, N2 = mob ? 4 : 8;
  for (let i = 0; i < N1; i++) SPOTS.push([0.55, i / N1 * 6.2832 + 0.3, 1]);
  for (let i = 0; i < N2; i++) SPOTS.push([1.1, i / N2 * 6.2832 + 0.05, 2]);
  const NC = SPOTS.length;
  const dust = Puffs.get(mob ? 26 : 56, { order: 1, oct: mob ? 2 : 3, shade: [0.52, 0.56, 0.64], soft: 0.25 }); obj.add(dust.mesh);
  const rocks = Solids.get(G.pebble, mob ? 22 : 44, 0, { order: 2 }); obj.add(rocks.mesh);
  // fx1（概念圖：冰刃夾著深色岩塊破土而出）：每叢根部被頂起的深色岩塊（帶霜）
  const boulders = Solids.get(G.rockB, NC * 2, 0, { order: 2 }); obj.add(boulders.mesh);
  const spikes = Solids.get(G.blade, NC * 4, 1, { order: 3, flash: 0xffffff }); obj.add(spikes.mesh);
  const shards = Solids.get(G.shard, mob ? 60 : 130, 1, { order: 3, flash: 0xffffff }); obj.add(shards.mesh);
  const gl = Glows.get(NC + 4, { order: 4, hot: 0xf4fbff }); obj.add(gl.mesh);
  const q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), Y = new THREE.Vector3(0, 1, 0);
  // 每一叢：主冰柱（往外傾）＋1~3 根斜的小冰柱
  const CL = SPOTS.map(([rr, an, ring], c) => {
    const r = RNG(seed, c), a = an + (r() - 0.5) * 0.35, rad = rr * (0.85 + 0.3 * r());
    const x = Math.cos(a) * rad, z = Math.sin(a) * rad, front = z > 0.2 ? 0.55 : 1, lk = z > 0.2 ? 0.4 : 1;   // 朝鏡頭那側矮一點
    const H0 = ring === 0 ? 1.05 + 0.2 * r() : ring === 1 ? 0.55 + 0.4 * r() : 0.3 + 0.3 * r();
    const sp = []; const n = ring === 0 ? 4 : 2 + (r() < 0.5 ? 1 : 0);
    for (let k = 0; k < n; k++) {
      const main = k === 0, sa = main ? a : a + (r() - 0.5) * 2.4;
      const lean = (ring === 0 && main ? (r() - 0.5) * 0.15 : main ? 0.18 + 0.12 * ring + 0.15 * r() : 0.45 + 0.4 * r()) * lk;
      sp.push({ ox: main ? 0 : Math.cos(sa) * 0.08, oz: main ? 0 : Math.sin(sa) * 0.08, ax: [Math.sin(sa), 0, -Math.cos(sa)], tilt: lean,
        h: (main ? H0 : H0 * (0.35 + 0.35 * r())) * front, w: (main ? (ring === 0 ? 0.17 : 0.12) + 0.04 * r() : 0.05 + 0.04 * r()) * (front < 1 ? 0.7 : 1), d: main ? 0 : 0.03 + 0.07 * r(), rot: r() * 6.28 });
    }
    return { x, z, te: 0.06 + rr * 0.28 + 0.05 * r(), sp, r, ring };
  });
  function update(t) {
    dust.begin(t); rocks.begin(); boulders.begin(); spikes.begin(); shards.begin(); gl.begin();
    const FU = frost.material.uniforms; FU.uBand.value.set(2, 0.5); FU.uA.value = sstep(0, 0.15, t) * (1 - sstep(2.5, DUR, t));
    const ts = t - TS;
    for (let c = 0; c < NC; c++) {
      const C = CL[c], tt = t - C.te; if (tt < 0) continue;
      const creep = 1 + 0.1 * sstep(0.3, TS, tt);                        // 停留時慢慢再長一點
      const glint = Math.pow(Math.max(0, Math.sin(t * 2.2 - Math.hypot(C.x, C.z) * 3 + c)), 12);   // 一道光從中心往外掃過
      for (let k = 0; k < C.sp.length; k++) {
        const S = C.sp[k], tk = tt - S.d; if (tk < 0) continue;
        const g = clamp(tk / 0.16, 0, 1), grow = g < 1 ? easeOut(g, 3) * 1.08 : 1 + 0.08 * Math.exp(-(tk - 0.16) * 12) * Math.cos((tk - 0.16) * 30);
        if (ts < 0) {
          _v.set(S.ax[0], 0, S.ax[2]); q.setFromAxisAngle(_v, S.tilt); q2.setFromAxisAngle(Y, S.rot); q.multiply(q2);
          spikes.add(C.x + S.ox, -0.02, C.z + S.oz, q, S.w * 1.1 * (0.9 + 0.1 * creep), S.h * Math.min(grow, 1.1) * creep, S.w * 1.1, 1, 1, 1, 0.92, 0, c * 10 + k, 0.12 + 0.1 * C.ring, 0.5 * Math.exp(-tk * 6) + 0.35 * glint);
        }
      }
      if (tt < 0.06 && ts < 0) gl.add(C.x, 0.1, C.z, 0.3, 0.6, 0.7, 0.8, 0.4, 0.5);
      // fx1：根部的岩塊——跟冰刃一起被頂起來、斜斜卡在冰裡；碎裂時往外翻滾落下
      for (let k = 0; k < (C.ring === 2 ? 1 : 2); k++) {
        const rb = RNG(seed, 1600 + c, k), a = rb() * 6.28, d = 0.08 + 0.1 * rb(), s = (C.ring === 0 ? 0.13 : 0.08) * (0.7 + 0.5 * rb()) * Math.min(1, easeOut(tt / 0.2, 3) * 1.05), lift = s * (0.4 + 0.8 * rb());
        let bx = C.x + Math.cos(a) * d, by = lift * Math.min(1, tt / 0.15), bz = C.z + Math.sin(a) * d;
        if (ts >= 0) { const v = 0.6 + 0.8 * rb(); bx += Math.cos(a) * v * ts; bz += Math.sin(a) * v * ts; by = Math.max(s * 0.4, by + 1.2 * ts - 4 * ts * ts); }
        tumble(q, rb, ts >= 0 ? ts : 0, 2); const fa = ts >= 0 ? 1 - sstep(0.4, 0.7, ts / (DUR - TS)) : 1;
        boulders.add(bx, by, bz, q, s * 1.2, s * 0.9, s, 0.16, 0.16, 0.18, fa, 0, c * 5 + k, 0.55, 0);
      }
      // 刺出時炸起的土石
      const per = Math.floor((mob ? 22 : 44) / NC);
      for (let j = 0; j < per; j++) {
        const rs = RNG(seed, 100 + c, j); const a = rs() * 6.28, h = 0.3 + 0.8 * rs(), vy = 1.6 + 1.8 * rs(), tj = tt - 0.02 * rs(); if (tj < 0) continue;
        const tl = 2 * vy / 7.5, te = Math.min(tj, tl), after = tj - tl; if (after > 0.5) continue;
        tumble(q, rs, te, 3); const s = (0.02 + 0.03 * rs()) * (after > 0 ? 1 - after / 0.5 : 1);
        rocks.add(C.x + Math.cos(a) * h * te, Math.max(0.01, vy * te - 3.75 * te * te), C.z + Math.sin(a) * h * te, q, s * 1.2, s, s, 0.3, 0.29, 0.3, 1, 0, j + c * 7, 0.35);
      }
      // 刺出時的雪霧＋停留時根部飄的寒氣
      if (ts < 0) for (let j = 0; j < (mob ? 1 : 2); j++) {
        const rs = RNG(seed, 300 + c, j); const a = rs() * 6.28, life = 1.0 + 0.6 * rs(), e = tt / life;
        if (e < 1) { const s = 0.06 + 0.3 * easeOut(e, 2) * (0.5 + 0.5 * rs());
          dust.add(C.x + Math.cos(a) * s, 0.06 + 0.22 * e * rs(), C.z + Math.sin(a) * s, (0.1 + 0.2 * easeOut(e)) * (0.7 + 0.5 * rs()), 0.92, 0.95, 0.99, 0.5 * sstep(0, 0.08, e) * (1 - sstep(0.4, 1, e)), 0, 0, 0, 0, j * 5 + c * 3, 1); }
        const P0 = 1.3 + 0.5 * rs(), ph = ((tt + rs() * P0) % P0) / P0;
        if (tt > 0.5) dust.add(C.x + Math.cos(a) * 0.1 + 0.15 * ph, 0.04 + 0.12 * ph, C.z + Math.sin(a) * 0.1, 0.08 + 0.1 * ph, 0.9, 0.95, 1, 0.22 * Math.sin(Math.PI * ph), 0.5, 0.65, 1, 0.12, 40 + c * 3 + j, 1.2);
      }
    }
    // 全部碎裂：冰柱炸成碎冰往外噴、落下；每叢噴一團冰霧
    if (ts >= 0) {
      const e = ts / (DUR - TS), per = Math.floor((mob ? 60 : 130) / NC);
      for (let c = 0; c < NC; c++) {
        const C = CL[c], S = C.sp[0], dir = norm([C.x + 0.001, 0, C.z]);
        for (let j = 0; j < per; j++) {
          const rs = RNG(seed, 500 + c, j); const hy = rs() * S.h, d = unit(rs); const v = 0.6 + 1.5 * rs();
          const ox = -Math.sin(S.tilt) * hy * S.ax[2], oz = Math.sin(S.tilt) * hy * S.ax[0];
          const x = C.x + ox + (d[0] * 0.7 + dir[0] * 0.6) * v * ts, z = C.z + oz + (d[2] * 0.7 + dir[2] * 0.6) * v * ts, y = Math.max(0.02, hy * 0.9 + (d[1] * 0.5 + 0.5) * v * ts - 3.5 * ts * ts);
          tumble(q, rs, ts, 4); const sz = (0.035 + 0.07 * rs()) * (1 - sstep(0.6, 1, e)) * (0.7 + S.h * 0.4);
          shards.add(x, y, z, q, sz, sz * 1.2, sz, 1, 1, 1, 0.92, 0, c * 13 + j, 0, 0.6 * Math.exp(-ts * 8));
        }
        for (let j = 0; j < (C.ring === 2 && mob ? 1 : 2); j++) {
          const rs = RNG(seed, 700 + c, j), s = 0.05 + 0.4 * easeOut(ts / 0.5, 2) * (0.5 + 0.5 * rs());
          dust.add(C.x + dir[0] * s + (rs() - 0.5) * 0.2, 0.1 + S.h * (0.25 + 0.5 * rs()) + 0.15 * ts, C.z + dir[2] * s, (0.12 + 0.3 * easeOut(e, 2)) * (0.7 + 0.5 * rs()), 0.93, 0.96, 1, 0.5 * (1 - sstep(0.35, 1, e)), 0.55, 0.7, 1, 0.4 * Math.exp(-ts * 5), c * 7 + j + 60, 1.1);
        }
      }
      const f = Math.exp(-ts * 8); gl.add(0, 0.4, 0, 0.9, 0.7 * f, 0.8 * f, 0.9 * f, 0.4 * f, 0.8 * f);
    }
    dust.end(); rocks.end(); boulders.end(); spikes.end(); shards.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 7. 巨岩爆（土＋土，2.5 秒；浮在空中，不碰地面） ==================
// 以前是「大地震」（地面裂開、石板翹起）。使用者：不要地震、地板型的招式，要純粹的魔法 →
// 一顆浮在空中的巨岩越脹越大、抖動，表面裂出會發光的細分岔裂紋（不封閉、不畫圈），然後整顆炸開（土的爆炸）
// ＋一圈往外推的塵土環、翻滾的塵土雲團、四散落下的碎石，塵土慢慢散掉。
export function createQuake(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 71, DUR = 2.5, TB = 1.0, G = GEO();
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const rock = EARTH.createOrb({ mobile: mob, seed }); obj.add(rock.obj);
  // 土元素球本身的「平面切割裂縫」放大後會變成一圈圈 O 形 → 關掉，改用下面自己畫的分岔裂紋
  let rockMesh = null; rock.obj.traverse(o => { const u = o.material && o.material.uniforms; if (u && u.uCrack) { u.uCrack.value = 0; rockMesh = rockMesh || o; } });
  const BB = new THREE.Box3(); if (rockMesh) { rockMesh.geometry.computeBoundingBox(); BB.copy(rockMesh.geometry.boundingBox); } else BB.set(_v.set(-0.38, -0.36, -0.36), _v2.set(0.38, 0.36, 0.36));
  const crkG = new THREE.Group(); rock.obj.add(crkG);
  const crk = Ribbons.get(mob ? 700 : 1600, { order: 35, mode: 1, core: EL1.FUSE.quake.core, halo: EL1.FUSE.quake.halo, ink: EL1.FUSE.quake.ink, coreW: 0.3, haloA: 0.75, wk: 1.0, minPx: 1.2, face: true }); crkG.add(crk.mesh);
  // fx1（概念圖：深褐色的濃塵＋大量往上斜噴的深色碎岩）：塵土更深、陰影面更暗；碎石加多、分大小兩種
  const dust = Puffs.get(mob ? 22 : 48, { order: 36, oct: mob ? 2 : 3, shade: [0.3, 0.27, 0.24], soft: 0.22 }); obj.add(dust.mesh);
  const peb = Solids.get(G.pebble, mob ? 26 : 64, 0, { order: 37 }); obj.add(peb.mesh);   // fx1：碎岩畫在塵土之後（概念圖：岩塊在塵土前面清楚可見）
  const gl = Glows.get(6, { order: 41, hot: 0xfff0d8 }); obj.add(gl.mesh);
  const q = new THREE.Quaternion();
  // 裂紋：從幾個點沿球面走出去的鋸齒折線（開口、不閉合），各帶 1～2 條短分岔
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
  // 裂紋貼的橢球：岩石網格的外框（略縮進去一點，削平的切面上會稍微浮起，但只畫朝鏡頭那面，看起來就是貼在表面）
  const RS = 0.93, SX = (BB.max.x - BB.min.x) / 2 * RS, SY = (BB.max.y - BB.min.y) / 2 * RS, SZ = (BB.max.z - BB.min.z) / 2 * RS, CX = (BB.max.x + BB.min.x) / 2, CY = (BB.max.y + BB.min.y) / 2, CZ = (BB.max.z + BB.min.z) / 2;
  const flat = (P, n, out) => { out.length = 0; for (let k = 0; k < n; k++) out.push(CX + P[k][0] * SX, CY + P[k][1] * SY, CZ + P[k][2] * SZ); return out; };
  const tmp = [];
  const st = { flying: false, heat: 0.3 }; let boom = null, last = 0;
  function update(t) {
    const dt = Math.max(0, Math.min(0.05, t - last)); last = t;
    crk.begin(); dust.begin(t); peb.begin(); gl.begin();
    if (t < TB) {
      const g = t / TB, sh = 0.035 * g * g;
      rock.obj.visible = true; rock.obj.scale.setScalar(0.55 + 0.32 * easeOut(g, 2) + 0.03 * Math.sin(t * 40) * g);   // 最大約畫面高 35%
      rock.obj.position.set(sh * Math.sin(t * 61), 0.15 + sh * Math.sin(t * 47 + 1), sh * Math.sin(t * 53 + 2)); st.heat = 0.3 + 0.6 * g; rock.update(t, dt, st);
      crkG.rotation.set(Math.sin(t * 0.71) * 0.09, t * 0.35, Math.sin(t * 0.53) * 0.07);   // 跟著岩石自轉
      // 裂紋一條條長出來、越來越亮，快爆的時候閃爍
      const fl = 0.85 + 0.15 * Math.sin(t * 37) + 0.25 * sstep(0.75, 1, g) * Math.sin(t * 71);
      for (const C of CR) {
        const e = clamp((t - C.t0) / 0.45, 0, 1); if (e <= 0) continue;
        const n = Math.max(2, Math.round(C.main.length * easeOut(e, 2))), b = (0.9 + 1.3 * g) * fl;
        crk.line(flat(C.main, n, tmp), 0.009, 0.003, b, b * 0.5);
        for (const B of C.br) { if (B.at >= n - 1) continue; const eb = clamp((n - B.at) / 4, 0, 1), nb = Math.max(2, Math.round(B.P.length * eb)); crk.line(flat(B.P, nb, tmp), 0.006, 0.002, b * 0.8, b * 0.3); }
      }
      const pg = sstep(0.6, 1, g); gl.add(rock.obj.position.x, rock.obj.position.y, 0.2, 0.3 * pg, 0.9 * pg, 0.5 * pg, 0.2 * pg, 0.35 * pg, 0);
    } else {
      rock.obj.visible = false;
      if (!boom) { boom = EARTH.createExplosion({ mobile: mob, seed: seed + 5 }); boom.obj.scale.setScalar(1.6); boom.obj.position.y = 0.15; obj.add(boom.obj); boom.alive = true; }
      if (boom.alive) { boom.alive = boom.update(t - TB, dt, {}) !== false; boom.obj.visible = boom.alive; }
      const tb = t - TB, e = tb / (DUR - TB), F = 1 - sstep(0.55, 1, e);
      const f = Math.exp(-tb * 10); gl.add(0, 0.15, 0.2, 1.0 * (0.5 + 0.5 * f), 1 * f, 0.62 * f, 0.3 * f, 0.5 * f, 1.4 * f);
      // 塵土雲團：往外翻滾、越飄越大、慢慢往上散
      const ND = mob ? 12 : 28;
      for (let j = 0; j < ND; j++) {
        const rs = RNG(seed, 300 + j), d = unit(rs); d[1] = d[1] * 0.7 + 0.1; const dn = norm(d);
        const v = 1.3 + 1.2 * rs(), s = 0.15 + (1 - Math.exp(-2.6 * tb)) / 2.6 * v;
        const sz = (0.16 + 0.42 * easeOut(tb / 1.1, 2)) * (0.65 + 0.6 * rs());
        dust.add(dn[0] * s, 0.15 + dn[1] * s + 0.12 * tb, dn[2] * s, sz, 0.46, 0.39, 0.31, 0.74 * sstep(0, 0.06, tb) * F, 0.9, 0.45, 0.15, 0.45 * Math.exp(-tb * 4), j * 7 + 2, 1.25);
      }
      // 塵土環：在岩石下緣往外推的一圈（像衝擊波揚起的灰）
      const NR = mob ? 9 : 18;
      for (let j = 0; j < NR; j++) {
        const rs = RNG(seed, 360 + j), a = j / NR * 6.2832 + rs() * 0.3, s = 0.3 + (1 - Math.exp(-3.2 * tb)) / 3.2 * (2.6 + 0.6 * rs());
        dust.add(Math.cos(a) * s, -0.25 + 0.06 * rs() + 0.05 * tb, Math.sin(a) * s, (0.12 + 0.24 * easeOut(tb / 0.9, 2)) * (0.8 + 0.4 * rs()), 0.55, 0.48, 0.4, 0.65 * sstep(0, 0.05, tb) * F, 0, 0, 0, 0, 100 + j * 5, 1.3);
      }
      // 碎石：往外噴、受重力落下、翻滾
      const NP = mob ? 26 : 64;
      for (let i = 0; i < NP; i++) {
        const rs = RNG(seed, 400 + i), d = unit(rs), big = i % 4 === 0; d[1] = d[1] * 0.6 + 0.4; const v = (big ? 1.3 : 1.8) + 2.4 * rs(), k = 1.2, s = 0.1 + (1 - Math.exp(-k * tb)) / k * v;
        tumble(q, rs, tb, big ? 2 : 4); const sz = (big ? 0.06 + 0.06 * rs() : 0.018 + 0.035 * rs()) * (1 - sstep(0.7, 1, e)), dk = 0.75 + 0.35 * rs();
        peb.add(d[0] * s, 0.15 + d[1] * s - 2.2 * tb * tb, d[2] * s, q, sz * 1.25, sz, sz * 1.1, 0.27 * dk, 0.23 * dk, 0.19 * dk, 1, (big ? 0.3 : 0.1) * Math.exp(-tb * 3), i * 3 + 1, 0, 0);
      }
    }
    crk.end(); dust.end(); peb.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update, () => { for (const h of [rock, boom]) if (h && h.dispose) { try { h.dispose(); } catch (e) {} } });
}

// ================== 8. 暴風雪（冰＋風，8 秒；原點＝地面中心，opts.radius 控制範圍） ==================
// 強風斜斜往 +x、往下掃過：很多條細的風雪絲帶（橫向柔和漸淡、沿長度有細絲紋，沒有硬邊）＋大量很小的雪屑短線＋細冰屑
// ＋翻滾的冰晶＋雪霧＋貼地吹過的吹雪帶。離鏡頭 2 公尺內的東西都會淡掉（站在暴風雪裡不會被大白片糊住）
const WALL_VS = `varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main(){ vUv=uv; vec4 mv=modelViewMatrix*vec4(position,1.); vN=normalize(normalMatrix*normal); vV=normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }`;
const WALL_FS = `uniform float uT; uniform float uA; varying vec2 vUv; varying vec3 vN; varying vec3 vV; ${NOISE}
void main(){ float a=fract(vUv.x*3.+uT*.05); float arc=smoothstep(0.,.12,a)*smoothstep(.82,.62,a); float h=vUv.y;
 if(arc<=0.||uA<=0.) discard;   // 效能：三段弧之間的空隙（不透明度 0）→ 不算雜訊（結果一樣）
 float n=n2(vec2(vUv.x*46.-uT*2.2,h*5.+uT*.3)), n2b=n2(vec2(vUv.x*120.-uT*4.,h*14.));
 float top=smoothstep(1.,.45,h+(n-.5)*.35), bot=smoothstep(0.,.08,h); float body=arc*top*bot;
 float fr=abs(dot(normalize(vN),vV)); float rim=1.-smoothstep(.15,.55,fr);
 float edgeA=1.-smoothstep(.1,.35,min(min(a,.82-a)*4.,1.-h));
 vec3 snowC=mix(vec3(.62,.72,.84),vec3(.9,.94,.98),smoothstep(.2,.9,n*.7+h*.5))*(.85+.25*n2b);
 vec3 c=mix(snowC,vec3(.118,.29,.416),clamp(edgeA*.7+rim*.55,0.,.85));
 float al=body*(.78+.18*n)*uA; if(al<.004) discard; gl_FragColor=vec4(c*al,al); }`;
export function createBlizzard(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 81, DUR = opts.dur ?? 8, R = opts.radius ?? 2.5, HH = Math.max(1.6, R * 0.8);
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  // fx1（概念圖：濃密旋轉的風雪，夾著大小冰片）：雪屑 400（上限）、風雪流線、外圈大冰片 6 → 10、細冰屑、雪霧都加多
  const NF = mob ? 180 : 400, NW = mob ? 12 : 24, NI = mob ? 7 : 10, NG = mob ? 14 : 36, NM = mob ? 10 : 20, NGB = mob ? 6 : 11, NSTR = 3, NPW = 22, NPG = 18;   // V0.1.27：雪屑 ≤ 400（B §5）
  const NEAR = [0.5, 2.0];
  const mist = Puffs.get(NM, { order: 1, oct: 2, shade: [0.5, 0.58, 0.72], soft: 0.05, near: [0.8, 2.6] }); obj.add(mist.mesh);
  const ground = Ribbons.get(NGB * NPG * 2 + 8, { order: 1, mode: 2, core: 0xffffff, halo: 0xa8bcd4, coreW: 0, haloA: 0.7, ink: 0x1e4a6a, inkA: 0.45, streak: 4, near: NEAR }); obj.add(ground.mesh);
  const wind = Ribbons.get(NW * NSTR * NPW * 2 + 8, { order: 2, mode: 2, core: 0xffffff, halo: EL1.FUSE.blizzard.wind, coreW: 0.07, haloA: 0.75, ink: EL1.FUSE.blizzard.ink, inkA: 0.55, streak: 5, minPx: 1.2, near: NEAR }); obj.add(wind.mesh);   // V0.1.28 classic：雪帶加深藍暗邊、更不透明（森林／亮背景都看得到實體）（修正：上一版這行的 obj.add 被註解吃掉，雪帶根本沒畫）
  // V0.1.28 classic：暴風雪主體＝貼地、寬扁、會轉的「雪牆」（三段弧形帶，舊風格柔邊；中心不透明度約 0.8、深藍暗邊、雪粒沿牆面流動）
  const WALL_H = Math.min(HH, R * 0.33) * 0.95, WALL_R = R * 0.55;
  // 效能：雪牆的網格（同半徑）共用一份、材質進池子
  const wallP = meshPart('W', geoOf('wl' + WALL_R + '|' + WALL_H + '|' + (mob ? 1 : 0), () => new THREE.CylinderGeometry(WALL_R, WALL_R * 1.12, WALL_H, mob ? 40 : 72, 1, true).translate(0, WALL_H / 2, 0)), 2, () => new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uA: { value: 0 } }, ...PM, depthWrite: false, side: THREE.DoubleSide, vertexShader: WALL_VS, fragmentShader: WALL_FS }));
  const wall = wallP.mesh, wallU = wallP.mat.uniforms;
  wall.frustumCulled = false; obj.add(wall);
  const ice = Solids.get(G.shard, NI + NG, 1, { order: 3, near: [0.4, 1.4] }); obj.add(ice.mesh);
  const snow = Ribbons.get(NF * 4 + 8, { order: 4, mode: 2, core: 0xffffff, halo: 0x6f86a8, coreW: 0, haloA: 0.75, minPx: 0.7, near: [0.4, 1.6] }); obj.add(snow.mesh);
  const q = new THREE.Quaternion();
  const WD = norm([1, -0.38, 0.22]), WG = norm([1, 0, 0.22]);
  const wrap = (v, a, b) => a + ((((v - a) % (b - a)) + (b - a)) % (b - a));
  // 範圍邊緣淡出（水平圓柱＋上下）
  const edge = (x, y, z) => (1 - sstep(R * 0.7, R, Math.hypot(x, z))) * sstep(0, 0.25, y) * (1 - sstep(HH * 0.8, HH, y));
  const edgeH = (x, z) => 1 - sstep(R * 0.65, R, Math.hypot(x, z));
  const Pw = new Array(NPW * 3).fill(0), Ww = new Array(NPW).fill(0), Bw = new Array(NPW).fill(0), Pg = new Array(NPG * 3).fill(0), Wg = new Array(NPG).fill(0), Bg = new Array(NPG).fill(0);   // 效能：固定長度、每格重複使用（以前每條帶子 length = 0 再 push，儲存空間每次都重新配置）
  function update(t) {
    mist.begin(t); ground.begin(); wind.begin(); ice.begin(); snow.begin();
    const F = sstep(0, 0.8, t) * (1 - sstep(DUR - 0.9, DUR, t));
    const gust = 0.85 + 0.15 * Math.sin(t * 1.7) + 0.1 * Math.sin(t * 4.1);
    const ws = 0.7 + 0.3 * R / 2.5;
    // V0.1.27 改（B §8.1 暴風雪＝風形・冰質）：貼地的寬扁漩渦（寬：高 ≈ 3：1），雪流線沿螺旋走（不是滿畫面的斜線），外圈 6 片冰片繞著轉。舊版見 old/V0.1.26/fx3d/fusion.js
    const HV = Math.min(HH, R * 0.33), om = rr => (1.5 + 1.2 * (1 - rr / R)) * gust;   // 內圈轉得快
    const edgeS = (rr, y) => (1 - sstep(R * 0.85, R * 1.02, rr)) * sstep(0, 0.05, y) * (1 - sstep(HV * 0.85, HV * 1.1, y));
    for (let i = 0; i < NW; i++) {   // 雪流線：沿著圓周、往內收一點、往上一點（螺旋）
      const r = RNG(seed, i), rr0 = R * (0.25 + 0.7 * r()), y0 = HV * (0.08 + 0.75 * r()), L = (0.9 + 1.1 * r()) * Math.min(rr0, 1.4), th0 = r() * 6.28 + om(rr0) * t, amp = 0.02 + 0.04 * r(), w = (0.012 + 0.02 * r()) * ws, ph = r() * 6.28;
      for (let st = 0; st < NSTR; st++) {
        const so = (st - 1) * w * 2.2; const bw = st === 1 ? 1 : 0.55;
        for (let k = 0; k < NPW; k++) {
          const u = k / (NPW - 1), th = th0 + (u - 0.5) * L / rr0, rr = rr0 * (1 + 0.14 * (0.5 - u)) + so, y = y0 + 0.12 * (u - 0.5) + Math.sin(u * 5 + ph + t * 3) * amp;
          const x = Math.cos(th) * rr, z = Math.sin(th) * rr; Pw[k * 3] = x; Pw[k * 3 + 1] = y; Pw[k * 3 + 2] = z; const bell = Math.sin(u * Math.PI);
          Ww[k] = w * 1.7 * (0.2 + 0.8 * bell); Bw[k] = 0.9 * bw * bell * bell * edgeS(rr, y) * F;   // V0.1.28 classic：雪流線加粗（森林看得清楚）
        }
        wind.curve(Pw, Ww, Bw);
      }
    }
    for (let i = 0; i < NGB; i++) {   // 貼地吹雪：寬一點的淡白雪帶貼著地面繞
      const r = RNG(seed, 500 + i), rr0 = R * (0.35 + 0.6 * r()), L = (1.0 + 1.0 * r()) * Math.min(rr0, 1.4), th0 = r() * 6.28 + om(rr0) * 0.8 * t, y0 = 0.03 + 0.06 * r(), w = (0.05 + 0.06 * r()) * ws;
      for (let k = 0; k < NPG; k++) { const u = k / (NPG - 1), th = th0 + (u - 0.5) * L / rr0; Pg[k * 3] = Math.cos(th) * rr0; Pg[k * 3 + 1] = y0; Pg[k * 3 + 2] = Math.sin(th) * rr0; const bell = Math.sin(u * Math.PI); Wg[k] = w * (0.3 + 0.7 * bell); Bg[k] = 0.5 * bell * edgeH(Math.cos(th) * rr0, Math.sin(th) * rr0) * F; }
      ground.curve(Pg, Wg, Bg);
    }
    for (let i = 0; i < NF; i++) {   // 雪屑：沿切線方向的短線，繞著轉
      const r = RNG(seed, 1000 + i), rr = R * (0.12 + 0.88 * Math.sqrt(r())), th = r() * 6.28 + om(rr) * t, y = HV * r() * (1 - 0.5 * rr / R) + 0.03 * Math.sin(t * 4 + i);
      const e = edgeS(rr, y) * F; if (e < 0.02) continue;
      const tx = -Math.sin(th), tz = Math.cos(th), v = om(rr) * rr;
      snow.spark(Math.cos(th) * rr, y, Math.sin(th) * rr, tx, 0.08, tz, 0.02 + 0.012 * v, 0.0035 + 0.004 * r(), (0.9 + 0.6 * r()) * e);
    }
    for (let i = 0; i < NI + NG; i++) {   // 外圈 6 片大冰片＋少量細冰屑
      const big = i < NI, r = RNG(seed, 2000 + i), rr = big ? R * (0.82 + 0.1 * r()) : R * (0.2 + 0.75 * r()), th = (big ? i / NI * 6.2832 : r() * 6.28) + om(rr) * t * (big ? 0.7 : 1), y = big ? HV * (0.35 + 0.3 * r()) : HV * r();
      const e = (big ? 1 : edgeS(rr, y)) * F; if (e < 0.05) continue;
      tumble(q, r, t, big ? 2 : 6); const sz = (big ? 0.1 + 0.08 * r() : 0.008 + 0.012 * r()) * e;   // 外圈冰片大小不一
      ice.add(Math.cos(th) * rr, y, Math.sin(th) * rr, q, sz, sz * (big ? 1.6 : 1.6), sz, 1, 1, 1, 0.92, 0, i, big ? 0 : 0.3);
    }
    for (let i = 0; i < NM; i++) {   // 雪霧：低低的幾團，跟著繞
      const r = RNG(seed, 3000 + i), rr = R * (0.3 + 0.6 * r()), th = r() * 6.28 + om(rr) * 0.6 * t, y = HV * (0.2 + 0.5 * r());
      const e = edgeS(rr, y) * F; if (e < 0.03) continue;
      mist.add(Math.cos(th) * rr, y * 0.6, Math.sin(th) * rr, (0.11 + 0.1 * r()) * (0.6 + 0.4 * R / 2.5), 0.78, 0.84, 0.92, 0.85 * e, 0, 0, 0, 0, i * 7, 1.5);   // V0.1.28 classic：貼地雪霧有體積（灰白、不洗白）
    }
    wallU.uT.value = t; wallU.uA.value = F; wall.rotation.y = -t * 0.9;   // 雪牆跟著漩渦轉
    mist.end(); ground.end(); wind.end(); ice.end(); snow.end();
    return t < DUR;
  }
  return api(obj, update);
}

// 火焰外殼：包住核心的球殼，頂點往「上」（飛行時往後）拉長成火舌，片段用往上流動的細火絲雜訊
const FL_VS = `uniform vec3 uUp; uniform float uT; uniform float uLen; varying vec3 vN; varying vec3 vE; varying vec3 vP; varying float vH; ${NOISE}
void main(){ float h=max(0.,dot(normal,uUp)); float n=vn(position*2.6-uUp*uT*2.+vec3(0.,0.,uT*.3)); float n2=vn(position*6.-uUp*uT*3.5);
 float s=pow(h,1.6)*uLen*(.45+.9*n)+h*.12*n2;
 vec3 p=position*(1.+.1*(n-.5))+uUp*s; vH=clamp(s/uLen,0.,1.4); vP=position;
 vN=normalMatrix*normal; vec4 mv=modelViewMatrix*vec4(p,1.); vE=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):-mv.xyz; gl_Position=projectionMatrix*mv; }`;
const FL_FS = `uniform vec3 uUp; uniform float uT; uniform float uOct; uniform float uA; uniform float uQw; uniform float uQw2; varying vec3 vN; varying vec3 vE; varying vec3 vP; varying float vH; ${NOISE}
// 效能：實際算幾層由 uQw 決定（全品質＝uOct 層，跟原本完全一樣；降品質時後面的層淡成平均值 0.266，最後只剩 1 層）；uQw2＝扭曲的權重
float wisps(vec3 q){ vec3 w=q; float s=0.,a=.6; float act=1.+(uOct-1.)*uQw;
 if(uQw2>=1.) w+=.7*vec3(vn(q*1.4+uT*.3),vn(q*1.4+5.2-uT*.3),vn(q*1.4+9.1));
 else if(uQw2>0.) w+=.7*mix(vec3(.5),vec3(vn(q*1.4+uT*.3),vn(q*1.4+5.2-uT*.3),vn(q*1.4+9.1)),uQw2); else w+=.35;
 for(int i=0;i<4;i++){ if(float(i)>=uOct) break; float k=act-float(i);
  if(k>=1.){ float n=vn(w); s+=a*pow(1.-abs(n*2.-1.),6.); } else if(k>0.){ float n=vn(w); s+=a*mix(.266,pow(1.-abs(n*2.-1.),6.),k); } else s+=a*.266;
  w=w*2.15+vec3(1.3,7.1,4.2); a*=.7; } return s; }
void main(){ if(uA<=0.||vH>=1.25) discard;   // 效能：火舌尖端已經淡到 0 → 不算雜訊（結果一樣）
 vec3 N=normalize(vN),E=normalize(vE); float ndv=abs(dot(N,E)); float rim=pow(1.-ndv,1.4);
 vec3 q=vP*3.-uUp*uT*2.4; float w=wisps(q);
 float sil=smoothstep(.0,.5,ndv+w*.7-.14); if(sil<=0.) discard;   // 效能：輪廓外（不透明度 0）→ 不算火焰本體那層雜訊（結果一樣）
 float body=smoothstep(.3,.8,vn(vP*2.2-uUp*uT*1.7)+.3*(1.-vH));
 float up=dot(normalize(vP),uUp)*.5+.5;
 float a=clamp((body*.32+w*1.)*(.06+1.05*rim)*sil*(.35+.65*up)*(1.-smoothstep(.35,1.25,vH)),0.,1.)*uA;
 vec3 c=mix(vec3(1.,.86,.5),vec3(.95,.32,.05),clamp(vH*1.1+(1.-w)*.35,0.,1.));
 gl_FragColor=vec4(c*a*1.35,a*.85); }`;
// ================== 9. 二合一元素物件 ==================
// a、b：0 火 1 冰 2 雷 3 風 4 土。實體感較強的元素當「核心」（土＞冰＞雷＞火＞風，用各元素自己的 createOrb），
// 另一個元素變成纏繞在核心外面的「外殼／氣場」（火舌、冰晶環、電弧、風環、浮石），合成一顆。
const ELEM_MOD = () => [FIRE, ICE, THUNDER, WIND, EARTH];
const T8P = new Array(24).fill(0), T8W = new Array(8).fill(0), T8B = new Array(8).fill(0), T16P = new Array(48).fill(0), T16W = new Array(16).fill(0), T16B = new Array(16).fill(0), CAT = new Float64Array(33 * 3);
const PRIO = [1, 3, 2, 0, 4];
export function createFusedOrb(a, b, opts = {}) {
  const mob = !!opts.mobile; a = clamp(a | 0, 0, 4); b = clamp(b | 0, 0, 4);
  const [core, aura] = PRIO[a] >= PRIO[b] ? [a, b] : [b, a];
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const coreFx = ELEM_MOD()[core].createOrb({ mobile: mob }); const CS = a === b ? 0.9 : 0.74; coreFx.obj.scale.setScalar(CS); obj.add(coreFx.obj);
  const rig = new THREE.Group(); obj.add(rig);
  const Y = new THREE.Vector3(0, 1, 0), q = new THREE.Quaternion(), D = new THREE.Vector3();
  const CR = 0.36 * (CS / 0.74);
  let parts = [], upd;
  if (aura === 0) {          // 火：核心外面一層往上竄的火焰（發光雲團＝火的體積）＋細火舌＋火星
    // 效能：外殼的球網格共用一份、材質進池子
    const shP = meshPart('F' + (mob ? 1 : 0), geoOf('fl' + (mob ? 1 : 0), () => new THREE.SphereGeometry(1, mob ? 22 : 34, mob ? 14 : 22)), 5,
      () => new THREE.ShaderMaterial({ uniforms: { uUp: { value: new THREE.Vector3(0, 1, 0) }, uT: { value: 0 }, uLen: { value: 0.3 }, uOct: { value: mob ? 2 : 3 }, uA: { value: 1 }, uQw: QF.uQw, uQw2: QF.uQw2 }, vertexShader: FL_VS, fragmentShader: FL_FS, ...PM, depthTest: false, side: THREE.DoubleSide }));
    const shellM = shP.mat, shell = shP.mesh; shell.scale.setScalar(CR * 1.12);
    const flame = { mesh: shell, begin() { }, end() { } };
    const tongues = Ribbons.get(mob ? 700 : 1400, { order: 6, core: 0xffeeb8, halo: 0xff6a12, coreW: 0.2, haloA: 0.6 });
    const sp = Ribbons.get(mob ? 200 : 420, { order: 6, core: 0xfff0c0, halo: 0xff6a10, coreW: 0.4, haloA: 0.6 });
    const gl = Glows.get(4, { order: 0 }); parts = [gl, flame, tongues, sp];
    upd = (t, fly, dl) => {
      const up = fly ? [-dl.x, -dl.y, -dl.z] : [0, 1, 0];
      shellM.uniforms.uUp.value.set(up[0], up[1], up[2]); shellM.uniforms.uT.value = t; shellM.uniforms.uLen.value = fly ? 1.5 : 0.6;
      // 細火舌：從表面切線方向竄起，往上收尖
      const NT = mob ? 3 : 6;
      for (let i = 0; i < NT; i++) {
        const r = RNG(77, i), P0 = 0.45 + 0.35 * r(), ph0 = t / P0 + r(), k = Math.floor(ph0), ph = ph0 - k, rk = RNG(77, i, k);
        const d = unit(rk); if (!fly) d[1] = Math.abs(d[1]) * 0.8 - 0.1;
        const base = [d[0] * CR * 0.98, d[1] * CR * 0.98, d[2] * CR * 0.98];
        const L = (0.16 + 0.18 * rk()) * (fly ? 2 : 1) * (0.4 + 0.6 * Math.sin(Math.min(1, ph * 1.5) * 1.57));
        const P = T8P, W = T8W, B = T8B; const NP = 8, sw = rk() * 6.28;   // 效能：固定長度的暫存陣列（這顆球一直拿在手上，以前每格每條火舌都配置三個新陣列）
        for (let j = 0; j < NP; j++) {
          const u = j / (NP - 1), wob = Math.sin(u * 5 + t * 10 + sw) * 0.025 * u;
          P[j * 3] = base[0] + d[0] * 0.05 * u + up[0] * L * u + wob; P[j * 3 + 1] = base[1] + d[1] * 0.05 * u + up[1] * L * u; P[j * 3 + 2] = base[2] + d[2] * 0.05 * u + up[2] * L * u + wob * 0.7;
          W[j] = 0.03 * Math.pow(1 - u, 0.8); B[j] = 1.1 * (1 - u) * (1 - ph * 0.7);
        }
        tongues.curve(P, W, B);
      }
      for (let i = 0; i < (mob ? 6 : 14); i++) {
        const P0 = 0.4 + 0.3 * H(78, i), ph0 = t / P0 + H(79, i), k = Math.floor(ph0), ph = ph0 - k, rs = RNG(80, i, k);
        const d = unit(rs), v = 0.4 + 0.5 * rs(), rr = CR + v * ph;
        sp.spark(d[0] * rr + up[0] * ph * 0.4, d[1] * rr + up[1] * ph * 0.4, d[2] * rr + up[2] * ph * 0.4, up[0] + d[0] * 0.3, up[1] + d[1] * 0.3, up[2] + d[2] * 0.3, 0.04, 0.008, (1 - ph) * 1.2);
      }
      // fx1（概念圖：火焰繞著球旋轉成漩渦）：幾條沿螺旋繞著核心轉的火流（頭亮尾暗、兩端收尖），飛行時往後拖
      const NSW = mob ? 2 : 4;
      for (let i = 0; i < NSW; i++) {
        const r = RNG(76, i), inc = (r() - 0.5) * 1.4, node = r() * 6.28, sp = 3.2 + 1.5 * r(), arc = 2.2 + 1.2 * r(), rr0 = CR * (1.02 + 0.12 * r());
        const P = T16P, W = T16W, B = T16B; const NP = 16;
        for (let k = 0; k < NP; k++) {
          const u = k / (NP - 1), an = t * sp + i * 1.57 - u * arc, rr = rr0 * (1 + 0.25 * u);
          let x = Math.cos(an) * rr, y = 0.12 * Math.sin(u * 3 + t * 4 + i), z = Math.sin(an) * rr; [y, z] = [y * Math.cos(inc) - z * Math.sin(inc), y * Math.sin(inc) + z * Math.cos(inc)]; [x, z] = [x * Math.cos(node) - z * Math.sin(node), x * Math.sin(node) + z * Math.cos(node)];
          const l = u * 0.3; x += up[0] * l; y += up[1] * l; z += up[2] * l;
          P[k * 3] = x; P[k * 3 + 1] = y; P[k * 3 + 2] = z; W[k] = 0.034 * Math.sin(Math.PI * Math.min(1, u * 1.4 + 0.08)) * (1 - 0.5 * u); B[k] = 1.15 * sstep(0, 0.12, u) * Math.pow(1 - u, 1.2);
        }
        tongues.curve(P, W, B);
      }
      gl.add(0, 0, 0, 1.1, 0.35 * 0.3, 0.12 * 0.3, 0.02 * 0.3, 0.3, 0);
    };
  } else if (aura === 1) {   // 冰：一圈繞著轉的冰晶＋寒氣
    const cry = Solids.get(G.crystal, 8, 1, { order: 5 });
    const mist = Puffs.get(mob ? 6 : 12, { order: 4, oct: 2, shade: [0.6, 0.68, 0.8], soft: 0.15 });
    const gl = Glows.get(10, { order: 6, hot: 0xeaf6ff }); parts = [mist, cry, gl];
    upd = (t, fly, dl) => {
      const NI = mob ? 5 : 8;
      for (let i = 0; i < NI; i++) {
        const a0 = i / NI * 6.28 + t * 1.2, inc = 0.5 * Math.sin(i * 2.1), r = CR + 0.12;
        let x = Math.cos(a0) * r, y = Math.sin(a0) * r * Math.sin(inc) + 0.05 * Math.sin(t * 2 + i), z = Math.sin(a0) * r * Math.cos(inc);
        let lag = 0; if (fly) { lag = 0.15 + 0.25 * ((i * 0.37) % 1); x -= dl.x * lag; y -= dl.y * lag; z -= dl.z * lag; }
        q.setFromUnitVectors(Y, _v.set(x, y, z).normalize()); const s = 0.32 + 0.08 * Math.sin(i * 1.7);
        cry.add(x, y, z, q, s * 0.75, s, s * 0.75, 1, 1, 1, 0.95, 0, i * 5);
        if ((i + Math.floor(t * 3)) % 3 === 0) gl.add(x * 1.1, y * 1.1, z * 1.1, 0.05, 0.5, 0.6, 0.7, 0.3, 0.9);
      }
      for (let j = 0; j < (mob ? 6 : 12); j++) {
        const r = RNG(81, j), a0 = r() * 6.28 + t * 0.5, rr = CR + 0.1 + 0.1 * r();
        let x = Math.cos(a0) * rr, y = (r() - 0.5) * 0.5, z = Math.sin(a0) * rr; if (fly) { const l = 0.2 + 0.5 * r(); x -= dl.x * l; y -= dl.y * l; z -= dl.z * l; }
        mist.add(x, y, z, 0.14 + 0.08 * r(), 0.88, 0.94, 1, 0.22, 0.4, 0.6, 1, 0.2, j * 3, 1.2);
      }
    };
  } else if (aura === 2) {   // 雷：在核心外面亂竄、偶爾往外劈的電弧
    const rib = Ribbons.get(mob ? 1600 : 3600, { order: 6, mode: 1, core: 0xfdfbff, halo: 0x7a50ff });
    const gl = Glows.get(10, { order: 0 }); parts = [gl, rib];
    upd = (t, fly, dl) => {
      const NA = mob ? 4 : 7, kj = Math.floor(t * 20);
      for (let i = 0; i < NA; i++) {
        const rc = RNG(82, i, kj), rf = RNG(83, i, Math.floor(t * 50));
        const u = unit(rc), v = norm([u[0] + (rc() - 0.5) * 1.8, u[1] + (rc() - 0.5) * 1.8, u[2] + (rc() - 0.5) * 1.8]), m = norm([u[0] + v[0], u[1] + v[1], u[2] + v[2]]);
        const r1 = CR * 1.05, rm = CR * 1.3;
        const A = [u[0] * r1, u[1] * r1, u[2] * r1], M = [m[0] * rm, m[1] * rm, m[2] * rm], B = [v[0] * r1, v[1] * r1, v[2] * r1];
        if (fly) { const l = 0.25; for (const p of [M, B]) { p[0] -= dl.x * l; p[1] -= dl.y * l; p[2] -= dl.z * l; } }
        let n = 0; const s1 = jagS(0, rc, rf, A[0], A[1], A[2], M[0], M[1], M[2], 4, 0.3); for (let j = 0; j < jagN * 3; j++) CAT[n++] = s1[j];   // 效能：兩段折線接在暫存陣列裡
        const s2 = jagS(0, rc, rf, M[0], M[1], M[2], B[0], B[1], B[2], 4, 0.3); for (let j = 3; j < jagN * 3; j++) CAT[n++] = s2[j];
        rib.line(CAT, 0.02, 0.012, 1.4, 1.1, n / 3);
      }
      for (let i = 0; i < (mob ? 2 : 3); i++) {
        const P0 = 0.3 + 0.2 * i, ph0 = t / P0 + i * 0.3, k = Math.floor(ph0), ph = ph0 - k; if (ph > 0.3) continue;
        const rc = RNG(84, i, k), rf = RNG(85, i, Math.floor(t * 50)); let d = unit(rc); if (fly) d = norm([d[0] - dl.x * 1.5, d[1] - dl.y * 1.5, d[2] - dl.z * 1.5]);
        const L = CR + 0.25 + 0.2 * rc();
        strike(rib, rc, rf, [d[0] * CR, d[1] * CR, d[2] * CR], [d[0] * L, d[1] * L, d[2] * L], { lv: 4, ro: 0.35, w0: 0.024, w1: 0.006, b0: 1.6 * (1 - ph / 0.3), b1: 0.3, br: 1, sp: 1.1, bl: 0.45 }, 1);
      }
      gl.add(0, 0, 0, 1.0, 0.55 * 0.2, 0.3 * 0.2, 1 * 0.2, 0.22, 0);
    };
  } else if (aura === 3) {   // 風：好幾圈不同傾角、轉得很快的白色風環
    // fx1：風環改成柔邊、有細絲紋的氣流帶（以前是實心白管、頭尾硬切），頭尾都收尖淡出，多一條細的
    const rib = Ribbons.get(mob ? 1300 : 3200, { order: 6, mode: 2, core: 0xffffff, halo: 0xc4d6ec, coreW: 0.05, haloA: 0.6, streak: 7, minPx: 1 }); parts = [rib];
    upd = (t, fly, dl) => {
      const NR = mob ? 4 : 7;
      for (let i = 0; i < NR; i++) {
        const r = RNG(86, i), inc = (r() - 0.5) * 2.2, node = r() * 6.28, rr = CR + 0.06 + 0.1 * r(), sp = 5 + 3 * r(), arc = 2.2 + 1.5 * r();
        for (let st = 0; st < 3; st++) {
          const P = T16P, W = T16W, B = T16B; const NP = 16, ro = rr + st * 0.022;   // 效能：固定長度的暫存陣列
          for (let k = 0; k < NP; k++) {
            const u = k / (NP - 1), an = t * sp + i * 1.3 - u * arc * (st ? 0.7 : 1);
            let x = Math.cos(an) * ro, y = 0, z = Math.sin(an) * ro; [y, z] = [-z * Math.sin(inc), z * Math.cos(inc)]; [x, z] = [x * Math.cos(node) - z * Math.sin(node), x * Math.sin(node) + z * Math.cos(node)];
            if (fly) { const l = u * 0.35 + 0.05; x -= dl.x * l; y -= dl.y * l; z -= dl.z * l; }
            P[k * 3] = x; P[k * 3 + 1] = y; P[k * 3 + 2] = z; W[k] = (st === 0 ? 0.034 : st === 1 ? 0.012 : 0.008) * (1 - u * 0.75) * sstep(0, 0.1, u + 0.02); B[k] = (st === 0 ? 0.55 : st === 1 ? 1.1 : 0.8) * sstep(0, 0.1, u) * Math.pow(1 - u, 1.4);
          }
          rib.curve(P, W, B);
        }
      }
    };
  } else {                   // 土：繞著核心轉的浮石＋細沙
    const rk = Solids.get(G.pebble, mob ? 6 : 10, 0, { order: 5 });
    const dust = Puffs.get(mob ? 4 : 8, { order: 4, oct: 2, shade: [0.6, 0.55, 0.5], soft: 0.2 }); parts = [dust, rk];
    upd = (t, fly, dl) => {
      const NI = mob ? 6 : 10;
      for (let i = 0; i < NI; i++) {
        const r = RNG(87, i), a0 = r() * 6.28 + t * (1 + 0.6 * r()), inc = (r() - 0.5) * 1.6, rr = CR + 0.08 + 0.1 * r();
        let x = Math.cos(a0) * rr, y = 0, z = Math.sin(a0) * rr; [y, z] = [-z * Math.sin(inc), z * Math.cos(inc)];
        if (fly) { const l = 0.1 + 0.4 * r(); x -= dl.x * l; y -= dl.y * l; z -= dl.z * l; }
        tumble(q, r, t, 1); const s = 0.035 + 0.035 * r();
        rk.add(x, y, z, q, s * 1.2, s, s, 0.58, 0.5, 0.42, 1, core === 0 ? 0.6 : 0, i * 3, core === 1 ? 0.5 : 0, 0);
      }
      for (let j = 0; j < (mob ? 4 : 8); j++) {
        const r = RNG(88, j), a0 = r() * 6.28 + t * 0.8, rr = CR + 0.12;
        let x = Math.cos(a0) * rr, y = (r() - 0.5) * 0.4, z = Math.sin(a0) * rr; if (fly) { const l = 0.3 + 0.4 * r(); x -= dl.x * l; y -= dl.y * l; z -= dl.z * l; }
        dust.add(x, y, z, 0.1 + 0.06 * r(), 0.8, 0.72, 0.6, 0.3, 0, 0, 0, 0, j * 5, 1);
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
