import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
// 雙手架式特效＋劍氣 3D 模組
//   createGoldBullet / createMuzzleFlash   雙槍連射的金色能量子彈、槍口火光
//   createTimeStop                         時間停止（4 秒立體時鐘＋空間漣漪，最後碎裂）
//   createGravityWell                      重力井（3 秒黑洞＋吸積盤＋碎石被吸入，最後塌縮炸開）
//   createSixSeven                         六七衝鋒（金色立體「67」衝向前方）
//   createSwordWave(el, thrust, opts)      劍氣：el 0 火 1 冰 2 雷 3 風 4 土；thrust=false 新月橫劈、true 突刺
// 每個工廠回傳 { obj, update(t, dt, state) → false＝播完, dispose() }；t＝出生後經過秒數。
// 所有實體都是真的 3D 網格；細線（光軌、電弧、速度線）是「3D 路徑＋寬度朝鏡頭」的帶狀網格，光點才用 billboard。
// 動畫全由（時間＋種子）決定，不用 Math.random。

// ---------------- 共用：亂數與小工具 ----------------
function mul(a) { return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
function RNG(...k) { let h = 2166136261; for (const x of k) { h = Math.imul(h ^ (Math.floor(x) | 0), 16777619); h ^= h >>> 13; h = Math.imul(h, 0x5bd1e995); } return mul(h); }
const clamp = (x, a, b) => x < a ? a : x > b ? b : x;
const lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const easeOutBack = (x) => { const c = 1.9; x = clamp(x, 0, 1) - 1; return 1 + (c + 1) * x * x * x + c * x * x; };
const V3 = THREE.Vector3;
const _v = new V3(), _w = new V3(), _q = new THREE.Quaternion(), _m = new THREE.Matrix4(), _s = new V3(1, 1, 1);
const UP = new V3(0, 1, 0);
// ── 效能：品質係數。主程式每格把目前的品質寫在 globalThis.__fxq（1＝全品質，慢的時候往下降到約 0.4；沒設定＝1）──
//   這個模組每個像素最貴的是 fbm（劍氣片、吸積盤、透鏡環、鐘面、漣漪殼、煙團）：層數由 uniform uQF 控制（所有材質共用同一個 uniform 物件），
//   品質降低只改數值、不換著色器（不會重編）。uQF＝1 時跟原本完全一樣；0 時只算第一層，其餘各層淡成平均值（亮度不變、只是較粗）。細線、光點、實體不受影響
const fxq = () => { const q = globalThis.__fxq; return typeof q === 'number' && q > 0 ? Math.min(1, q) : 1; };
const QF = { value: 1 }, QFS = { value: 1 };   // QFS：劍氣片專用（火舌／電絲是用雜訊的「脊」做的，層數降太多會變亮 → 最低只降到一半；DGX 量過亮度變化在 ±5% 內）
const syncQ = () => { QF.value = clamp((fxq() - 0.4) / 0.4, 0, 1); QFS.value = 0.5 + 0.5 * QF.value; };   // 品質 0.8 以上全部層數；0.4 只剩第一層（中間漸變，不會突然跳一下）
// ── 效能：物件池／快取。特效播完時不把材質、幾何丟掉 ──
//   ① 固定形狀的幾何（球、錐、新月片、時鐘零件、「67」…）：模組層級快取，同參數只建一次、大家共用、永遠不釋放（userData.fxKeep）
//   ② 材質：同一種（同著色器、同 define、同混色設定）用完收進池子，下次拿出來把所有 uniform 重設成新的值再用（pmat）
//   ③ 每格重寫頂點的帶狀線／光點／煙團／實體碎片（Ribbons／Glows／Puffs／Solids）：整個物件（幾何＋材質＋網格）回收重用
//   施放那一格就不必重新建材質、建幾何、上傳頂點；每種最多留 POOL_MAX 個，超過的照舊釋放
const POOL = new Map(), POOL_MAX = 8;
function poolGet(key) { const a = POOL.get(key); return a && a.length ? a.pop() : null; }
function poolPut(key, it) { let a = POOL.get(key); if (!a) POOL.set(key, a = []); if (a.length >= POOL_MAX) return false; a.push(it); return true; }
const GEOC = new Map();
function cgeo(key, make) { let g = GEOC.get(key); if (!g) { g = make(); if (GEOC.size < 96) { g.userData.fxKeep = true; GEOC.set(key, g); } } return g; }   // 超過 96 種（測試用的亂數種子）就不快取，照舊用完釋放
// 把新的一組 uniform 值抄進池子裡那個材質原本的 uniform 物件（顏色、向量用 copy，數字直接設；共用的 uniform 物件不動）
function resetU(dst, src) { for (const k in src) { const d = dst[k], s = src[k]; if (d === s) continue; const v = s.value; if (v && v.copy && d.value && d.value.copy) d.value.copy(v); else d.value = v; } }
function pmat(key, params) {
  const m0 = poolGet('M' + key); if (m0) { m0._in = false; resetU(m0.uniforms, params.uniforms || {}); return m0; }
  const m = new THREE.ShaderMaterial(params); m._in = false;
  m.userData.fxFree = () => { if (m._in) return; m._in = true; poolPut('M' + key, m); };   // 池子滿了：只釋放專屬的幾何，材質不 dispose（重用過的材質身上掛著好幾種場景狀態的 program，一釋放會全部被刪、下次重編），放掉讓 GC 收
  return m;
}
// 每格只上傳「這一格真的用到的前 n 個數字」（以前每格都把整塊預留的緩衝重傳一次）
function upR(a, n) { a.clearUpdateRanges(); a.addUpdateRange(0, n); a.needsUpdate = true; }
const _wb = [0, 0], wb = (w, b) => { _wb[0] = w; _wb[1] = b; return _wb; };   // 帶狀線的 fn(u) 回傳 [寬, 亮度]：共用同一個陣列（以前每個點配一個）
// 釋放一整棵特效：池化的收回池子，共用的幾何不動，其餘照舊釋放
function freeTree(obj) {
  const list = []; obj.traverse(o => list.push(o));
  for (const o of list) {
    if (o.userData.fxPool) { o.userData.fxPool.free(); continue; }
    if (o.geometry && !o.geometry.userData.fxKeep) o.geometry.dispose();
    if (o.material) for (const m of [].concat(o.material)) { if (m.userData.fxFree) m.userData.fxFree(); else m.dispose(); }
  }
}
// 右手座標框：local +z＝dir（前進方向），+y 盡量朝上
function frameQuat(dir, q = new THREE.Quaternion()) {
  const F = _v.copy(dir).normalize(); const up = Math.abs(F.y) > 0.95 ? new V3(0, 0, 1) : new V3(0, 1, 0);
  const X = new V3().crossVectors(up, F).normalize(), Y = new V3().crossVectors(F, X);
  return q.setFromRotationMatrix(new THREE.Matrix4().makeBasis(X, Y, F.clone()));
}
// pre：釋放前先做的事（劍氣的命中爆炸是別的模組做的，要交給它自己的 dispose）
function api(obj, update, extra = {}, pre = null) {
  let done = false;
  return {
    obj, ...extra,
    update(t, dt, state) { syncQ(); return update(t, dt, state); },   // 效能：每格先把品質係數寫進共用的 uniform
    dispose() { if (done) return; done = true; if (pre) pre(); freeTree(obj); obj.removeFromParent(); },   // 主程式可能呼叫兩次：第二次不做事（東西已經回池子、可能正在被別的特效用）
  };
}

// ---------------- 共用：材質與 GLSL ----------------
// premultiplied：亮背景上靠 alpha 遮擋，暗背景上靠顏色發亮
const PM = { transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
const EYE = `vec3 eyeOf(vec4 mv){ return projectionMatrix[2][3]==0. ? vec3(0.,0.,1.) : -mv.xyz; }`;
const NOISE = `float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
 return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
float h2(vec2 p){ vec3 p3=fract(vec3(p.xyx)*.1031); p3+=dot(p3,p3.yzx+33.33); return fract((p3.x+p3.y)*p3.z); }
float n2(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f); return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+vec2(1,1)),f.x),f.y); }
uniform float uQF;   // 效能：品質（0～1）。實際算到第 oq＝1+(oct-1)×uQF 層：整層在 oq 以內照算（uQF＝1 時跟原本完全一樣），跨到的那層淡成平均值 0.5，超過的不算、直接加平均值
float fbm3(vec3 p,float oct){ float s=0.,a=.5,oq=1.+(oct-1.)*uQF; for(int i=0;i<4;i++){ float fi=float(i); if(fi>=oct) break; float w=oq-fi;
 if(w>=1.) s+=a*vn(p); else if(w>0.) s+=a*mix(.5,vn(p),w); else s+=a*.5; p=p*2.03+vec3(1.7,9.2,4.1); a*=.5; } return s; }
float fbm2(vec2 p,float oct){ float s=0.,a=.5,oq=1.+(oct-1.)*uQF; for(int i=0;i<4;i++){ float fi=float(i); if(fi>=oct) break; float w=oq-fi;
 if(w>=1.) s+=a*n2(p); else if(w>0.) s+=a*mix(.5,n2(p),w); else s+=a*.5; p=p*2.03+vec2(1.7,9.2); a*=.5; } return s; }`;

// 畫面高度（像素）：細線至少約 2 像素寬（太細時改成降亮度，不會斷成虛線）。遊戲可呼叫 setViewportHeight()
const VH = { value: 720 };
export function setViewportHeight(h) { VH.value = h; }

// ---- 帶狀線（光軌／速度線／電弧／氣流絲／漣漪環）：每點兩頂點，vertex shader 依鏡頭展開寬度 ----
const RIB_VS = `attribute vec3 tang; attribute vec4 aw; attribute vec3 col; uniform float uVH; varying float vS; varying float vB; varying float vO; varying vec3 vC;
void main(){ vec4 mv=modelViewMatrix*vec4(position,1.); vec3 tv=(modelViewMatrix*vec4(tang,0.)).xyz;
 vec3 e=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):normalize(-mv.xyz); vec3 sd=cross(tv,e); float l=length(sd);
 sd = l>1e-7 ? sd/l : vec3(1.,0.,0.); float sc=length(modelViewMatrix[0].xyz);
 vec4 c0=projectionMatrix*mv; float px=2.*c0.w/(projectionMatrix[1][1]*uVH);
 float hw=aw.y*sc, hm=max(hw,px*1.6);
 mv.xyz+=sd*aw.x*hm; gl_Position=projectionMatrix*mv; vS=aw.x; float k=hw/hm; vB=aw.z*mix(.5,1.,k); vO=aw.w*mix(.4,1.,k); vC=col; }`;
const RIB_FS = `uniform vec3 uCore; uniform float uCoreW; uniform vec3 uDark; uniform float uDarkA; varying float vS; varying float vB; varying float vO; varying vec3 vC;
void main(){ float d=abs(vS); float h=exp(-d*d*4.)*(1.-d*d); float core=smoothstep(uCoreW,uCoreW*.2,d);
 float b=clamp(vB,0.,4.); float rim=uDarkA*smoothstep(.15,.6,d)*(1.-d*d)*min(b,1.);
 vec3 c=(vC*h+uCore*core*.9)*b + uDark*rim; float a=clamp((h*vO+core*.35)*min(b,1.)+rim,0.,1.);
 gl_FragColor=vec4(c,a); }`;
class Ribbons {
  constructor(maxV, o = {}) {
    this.maxV = maxV; const g = this.geo = new THREE.BufferGeometry();
    this.pos = new Float32Array(maxV * 3); this.tan = new Float32Array(maxV * 3); this.aw = new Float32Array(maxV * 4); this.col = new Float32Array(maxV * 3); this.idx = new Uint16Array(maxV * 3);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(D)); g.setAttribute('tang', new THREE.BufferAttribute(this.tan, 3).setUsage(D));
    g.setAttribute('aw', new THREE.BufferAttribute(this.aw, 4).setUsage(D)); g.setAttribute('col', new THREE.BufferAttribute(this.col, 3).setUsage(D));
    g.setIndex(new THREE.BufferAttribute(this.idx, 1).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uCore: { value: new THREE.Color(o.core ?? 0xffffff) }, uCoreW: { value: o.coreW ?? 0.3 }, uDark: { value: new THREE.Color(o.dark ?? 0x000000) }, uDarkA: { value: o.darkA ?? 0 }, uVH: VH }, vertexShader: RIB_VS, fragmentShader: RIB_FS, ...PM, depthTest: o.depthTest ?? false, side: THREE.DoubleSide });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = o.order ?? 5; this.n = 0; this.ni = 0;
    this.c = [1, 1, 1]; this.occ = o.occ ?? 0.5;
    this.mesh.userData.fxPool = this; this.mesh.visible = false; g.setDrawRange(0, 0); this._rp = []; this._in = false; this.key = 'R' + maxV + (this.mat.depthTest ? 'd' : '');   // 還沒有線之前不畫（以前會送出一整塊全是 0 的三角形）
  }
  // 效能：從池子拿（沒有才新建）；用完 free() 收回
  static get(maxV, o = {}) {
    const it = poolGet('R' + maxV + ((o.depthTest ?? false) ? 'd' : '')); if (!it) return new Ribbons(maxV, o);
    const u = it.mat.uniforms; u.uCore.value.set(o.core ?? 0xffffff); u.uCoreW.value = o.coreW ?? 0.3; u.uDark.value.set(o.dark ?? 0x000000); u.uDarkA.value = o.darkA ?? 0;
    it.mesh.renderOrder = o.order ?? 5; it.mesh.visible = false; it.geo.setDrawRange(0, 0); it.n = 0; it.ni = 0; it.c[0] = it.c[1] = it.c[2] = 1; it.occ = o.occ ?? 0.5; it._in = false; return it;
  }
  free() { if (this._in) return; this._in = true; this.mesh.removeFromParent(); if (!poolPut(this.key, this)) this.geo.dispose(); }   // 池子滿了只釋放幾何，材質不 dispose（理由見 pmat）
  begin() { this.n = 0; this.ni = 0; }
  color(r, g, b, occ) { this.c[0] = r; this.c[1] = g; this.c[2] = b; if (occ !== undefined) this.occ = occ; return this; }
  // P：平面陣列 x,y,z…；寬度／亮度沿線從 w0→w1、b0→b1；fn(u) 可回傳 [w,b] 覆蓋
  line(P, w0, w1, b0, b1, fn) {
    const np = P.length / 3; if (np < 2 || this.n + np * 2 > this.maxV) return;
    const { pos, tan, aw, col, idx } = this; let v = this.n; const [cr, cg, cb] = this.c, oc = this.occ;
    for (let i = 0; i < np; i++) {
      const u = i / (np - 1), a = Math.max(0, i - 1), c = Math.min(np - 1, i + 1);
      const tx = P[c * 3] - P[a * 3], ty = P[c * 3 + 1] - P[a * 3 + 1], tz = P[c * 3 + 2] - P[a * 3 + 2];
      let w = lerp(w0, w1, u), b = lerp(b0, b1, u); if (fn) { const r = fn(u, i); w = r[0]; b = r[1]; }
      for (let s = 0; s < 2; s++) {
        pos[v * 3] = P[i * 3]; pos[v * 3 + 1] = P[i * 3 + 1]; pos[v * 3 + 2] = P[i * 3 + 2]; tan[v * 3] = tx; tan[v * 3 + 1] = ty; tan[v * 3 + 2] = tz;
        aw[v * 4] = s ? 1 : -1; aw[v * 4 + 1] = w; aw[v * 4 + 2] = b; aw[v * 4 + 3] = oc; col[v * 3] = cr; col[v * 3 + 1] = cg; col[v * 3 + 2] = cb; v++;
      }
      if (i < np - 1) { const o = v - 2; idx[this.ni++] = o; idx[this.ni++] = o + 1; idx[this.ni++] = o + 2; idx[this.ni++] = o + 2; idx[this.ni++] = o + 1; idx[this.ni++] = o + 3; }
    }
    this.n = v;
  }
  // 圓環：中心 c、兩個正交軸 a,b（單位向量）、半徑 R
  ring(c, a, b, R, seg, w, br, fn) {
    const P = this._rp; P.length = 0; for (let i = 0; i <= seg; i++) { const t = i / seg * 6.2832, x = Math.cos(t) * R, y = Math.sin(t) * R; P.push(c.x + a.x * x + b.x * y, c.y + a.y * x + b.y * y, c.z + a.z * x + b.z * y); }
    this.line(P, w, w, br, br, fn);
  }
  end() {
    // 效能：這一格沒有線就整個不畫（少一個 draw call）；有線也只上傳用到的那一段頂點
    const g = this.geo, at = g.attributes, n = this.n; g.setDrawRange(0, this.ni); this.mesh.visible = this.ni > 0; if (!this.ni) return;
    upR(at.position, n * 3); upR(at.tang, n * 3); upR(at.aw, n * 4); upR(at.col, n * 3); upR(g.index, this.ni);
  }
}

let _ico = null; const ICO = () => _ico || (_ico = new THREE.IcosahedronGeometry(1, 1));   // 效能：光點／煙團的小球只細分一次
// ---- 光點／火花／閃星：instanced billboard（iSK.z：0 圓光暈、1 四芒閃星、2 暗色碎屑） ----
const GL_VS = `attribute vec3 iPos; attribute vec4 iCol; attribute vec3 iSK; varying vec2 vUv; varying vec4 vC; varying vec2 vK;
void main(){ vec4 mv=modelViewMatrix*vec4(iPos,1.); float sc=length(modelViewMatrix[0].xyz); mv.xy+=position.xy*iSK.x*sc;
 vec4 m3=mv; m3.z+=position.z*iSK.x*sc; gl_Position=projectionMatrix*m3; vUv=position.xy; vC=iCol; vK=iSK.yz; }`;
const GL_FS = `varying vec2 vUv; varying vec4 vC; varying vec2 vK;
void main(){ float r2=dot(vUv,vUv); if(r2>1.) discard; vec3 c; float a;
 if(vK.y<.5){ float g=(exp(-r2*3.2)-.0408)/.9592; g=g*(.35+.65*g); float k=exp(-r2*26.)*vK.x*min(vC.a*2.,1.); c=vC.rgb*g*min(vC.a*1.6,1.)+vec3(1.,.98,.92)*k; a=clamp(g*vC.a+k*.9,0.,1.); }
 else if(vK.y<1.5){ vec2 q=abs(vUv); float s=max(exp(-q.x*22.)*exp(-q.y*2.6),exp(-q.y*22.)*exp(-q.x*2.6)); float g=exp(-r2*9.); float k=(s+g*.6)*(1.-r2);
  c=(vC.rgb*k+vec3(1.)*pow(k,3.)*vK.x)*min(vC.a*1.3,1.); a=clamp(k*vC.a,0.,1.); }
 else { float g=smoothstep(1.,.55,length(vUv*vec2(1.,1.4))); c=vC.rgb*g; a=g*vC.a; }
 gl_FragColor=vec4(c,a); }`;
class Glows {
  constructor(max, o = {}) {
    const g = this.geo = new THREE.InstancedBufferGeometry(); const q = ICO();   /* 立體：球，不是平面方片 */
    g.index = q.index ? q.index.clone() : null; g.setAttribute('position', q.attributes.position.clone());   // 效能：球只細分一次（ICO），每組複製頂點（不共用 attribute：一組釋放時不會刪到別組的 GL buffer）
    this.p = new Float32Array(max * 3); this.c = new Float32Array(max * 4); this.s = new Float32Array(max * 3); this.max = max;
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iCol', new THREE.InstancedBufferAttribute(this.c, 4).setUsage(D)); g.setAttribute('iSK', new THREE.InstancedBufferAttribute(this.s, 3).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ vertexShader: GL_VS, fragmentShader: GL_FS, ...PM, depthTest: o.depthTest ?? false });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = o.order ?? 6; this.n = 0;
    this.mesh.userData.fxPool = this; this.mesh.visible = false; g.instanceCount = 0; this._in = false; this.key = 'G' + max + (this.mat.depthTest ? 'd' : '');
  }
  static get(max, o = {}) {   // 效能：從池子拿（沒有才新建）
    const it = poolGet('G' + max + ((o.depthTest ?? false) ? 'd' : '')); if (!it) return new Glows(max, o);
    it.mesh.renderOrder = o.order ?? 6; it.mesh.visible = false; it.geo.instanceCount = 0; it.n = 0; it._in = false; return it;
  }
  free() { if (this._in) return; this._in = true; this.mesh.removeFromParent(); if (!poolPut(this.key, this)) this.geo.dispose(); }   // 池子滿了只釋放幾何，材質不 dispose（理由見 pmat）
  begin() { this.n = 0; }
  add(x, y, z, size, r, g, b, a, core = 0, kind = 0) {
    if (this.n >= this.max || size <= 0) return; const i = this.n++;
    this.p[i * 3] = x; this.p[i * 3 + 1] = y; this.p[i * 3 + 2] = z; this.c[i * 4] = r; this.c[i * 4 + 1] = g; this.c[i * 4 + 2] = b; this.c[i * 4 + 3] = a; this.s[i * 3] = size; this.s[i * 3 + 1] = core; this.s[i * 3 + 2] = kind;
  }
  addV(p, size, r, g, b, a, core, kind) { this.add(p.x, p.y, p.z, size, r, g, b, a, core, kind); }
  end() { const at = this.geo.attributes, n = this.n; this.geo.instanceCount = n; this.mesh.visible = n > 0; if (!n) return; upR(at.iPos, n * 3); upR(at.iCol, n * 4); upR(at.iSK, n * 3); }   // 效能：沒有光點就不畫；只上傳用到的那一段
}

// ---- 煙／霧／塵團：instanced billboard＋程序雜訊（遮擋為主，亮背景也看得到） ----
const PF_VS = `attribute vec3 iPos; attribute vec4 iCol; attribute vec4 iSR; varying vec2 vUv; varying vec4 vC; varying vec2 vR;
void main(){ vec4 mv=modelViewMatrix*vec4(iPos,1.); float sc=length(modelViewMatrix[0].xyz); float cs=cos(iSR.y),sn=sin(iSR.y);
 vec2 p=mat2(cs,sn,-sn,cs)*position.xy; mv.xy+=p*iSR.x*sc; vec4 m3=mv; m3.z+=position.z*iSR.x*sc; gl_Position=projectionMatrix*m3; vUv=position.xy; vC=iCol; vR=iSR.zw; }`;
const PF_FS = `uniform float uOct; varying vec2 vUv; varying vec4 vC; varying vec2 vR; ${NOISE}
void main(){ float r=length(vUv); if(r>1.) discard; float n=fbm2(vUv*2.3+vR.x*13.1,uOct); float m=smoothstep(1.,.25,r+(n-.5)*.75);
 float sh=.75+.35*(vUv.y*.5+.5)+.25*(n-.5); float a=m*vC.a*(.7+.5*n); gl_FragColor=vec4(vC.rgb*sh*a,a*vR.y); }`;
class Puffs {
  constructor(max, o = {}) {
    const g = this.geo = new THREE.InstancedBufferGeometry(); const q = ICO();   /* 立體：球，不是平面方片 */
    g.index = q.index ? q.index.clone() : null; g.setAttribute('position', q.attributes.position.clone());
    this.p = new Float32Array(max * 3); this.c = new Float32Array(max * 4); this.s = new Float32Array(max * 4); this.max = max;
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iCol', new THREE.InstancedBufferAttribute(this.c, 4).setUsage(D)); g.setAttribute('iSR', new THREE.InstancedBufferAttribute(this.s, 4).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uOct: { value: o.mobile ? 2 : 3 }, uQF: QF }, vertexShader: PF_VS, fragmentShader: PF_FS, ...PM, depthTest: o.depthTest ?? false });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = o.order ?? 2; this.n = 0;
    this.mesh.userData.fxPool = this; this.mesh.visible = false; g.instanceCount = 0; this._in = false; this.key = 'P' + max + (this.mat.depthTest ? 'd' : '');
  }
  static get(max, o = {}) {   // 效能：從池子拿（沒有才新建）
    const it = poolGet('P' + max + ((o.depthTest ?? false) ? 'd' : '')); if (!it) return new Puffs(max, o);
    it.mat.uniforms.uOct.value = o.mobile ? 2 : 3; it.mesh.renderOrder = o.order ?? 2; it.mesh.visible = false; it.geo.instanceCount = 0; it.n = 0; it._in = false; return it;
  }
  free() { if (this._in) return; this._in = true; this.mesh.removeFromParent(); if (!poolPut(this.key, this)) this.geo.dispose(); }   // 池子滿了只釋放幾何，材質不 dispose（理由見 pmat）
  begin() { this.n = 0; }
  // occ：1＝一般遮擋；<1 時顏色保留但遮擋變少（偏發光）
  add(x, y, z, size, rot, r, g, b, a, seed, occ = 1) {
    if (this.n >= this.max || size <= 0 || a <= 0.002) return; const i = this.n++;
    this.p[i * 3] = x; this.p[i * 3 + 1] = y; this.p[i * 3 + 2] = z; this.c[i * 4] = r; this.c[i * 4 + 1] = g; this.c[i * 4 + 2] = b; this.c[i * 4 + 3] = a;
    this.s[i * 4] = size; this.s[i * 4 + 1] = rot; this.s[i * 4 + 2] = seed; this.s[i * 4 + 3] = occ;
  }
  end() { const at = this.geo.attributes, n = this.n; this.geo.instanceCount = n; this.mesh.visible = n > 0; if (!n) return; upR(at.iPos, n * 3); upR(at.iCol, n * 4); upR(at.iSR, n * 4); }   // 效能：沒有煙團就不畫；只上傳用到的那一段
}

// ---- 實體碎片（岩石／冰晶／玻璃碎片）：InstancedMesh＋程序光照 ----
const SO_VS = `varying vec3 vN; varying vec3 vE; varying vec3 vC; varying vec3 vL; ${EYE}
void main(){ mat4 im=mat4(1.);
#ifdef USE_INSTANCING
 im=instanceMatrix;
#endif
 vec3 c=vec3(1.);
#ifdef USE_INSTANCING_COLOR
 c=instanceColor;
#endif
 vec4 wp=modelMatrix*im*vec4(position,1.); vec4 mv=viewMatrix*wp; vN=normalize(mat3(viewMatrix)*mat3(modelMatrix)*mat3(im)*normal); vE=eyeOf(mv); vC=c;
 vec3 ctr=(modelMatrix*vec4(0.,0.,0.,1.)).xyz; vL=normalize(mat3(viewMatrix)*(ctr-wp.xyz)+vec3(0.,1e-4,0.)); gl_Position=projectionMatrix*mv; }`;
const SO_FS = `uniform float uKind; uniform float uA; uniform vec3 uCol; uniform vec3 uEm; varying vec3 vN; varying vec3 vE; varying vec3 vC; varying vec3 vL;
void main(){ vec3 N=normalize(vN),E=normalize(vE); if(dot(N,E)<0.) N=-N; float ndv=clamp(dot(N,E),0.,1.); vec3 L=normalize(vec3(.35,.8,.5));
 float dif=clamp(dot(N,L),0.,1.); vec3 c; float a=uA;
 if(uKind<.5){ // 岩石：漫射＋底色
  c=uCol*vC*(.28+.85*dif)+uEm*pow(clamp(dot(N,vL),0.,1.),2.)*1.4; }
 else if(uKind<1.5){ // 冰晶：玻璃反光
  float fr=pow(1.-ndv,2.); vec3 R=reflect(-E,N); float sp=pow(clamp(dot(R,L),0.,1.),24.);
  c=mix(uCol*.9,vec3(.94,.99,1.),fr*.8+.15)+vec3(1.)*sp*1.4; c*=vC; a=uA*(.62+.38*fr); c*=a; }
 else { // 黑洞旁的岩石：被吸積盤從中心照亮
  float lit=pow(clamp(dot(N,vL)*.5+.5,0.,1.),2.2); c=uCol*vC*(.16+.3*dif)+uEm*lit*1.5; }
 gl_FragColor=vec4(c,a); }`;
function solidMat(kind, col, em = 0x000000, o = {}) {
  return pmat('SO' + kind + ((o.depthWrite ?? true) ? '' : 'n'), { uniforms: { uKind: { value: kind }, uA: { value: 1 }, uCol: { value: new THREE.Color(col) }, uEm: { value: new THREE.Color(em) } }, vertexShader: SO_VS, fragmentShader: SO_FS, transparent: true, depthWrite: o.depthWrite ?? true, depthTest: true, blending: kind === 1 ? PM.blending : THREE.NormalBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor });
}
// 不規則岩石／冰晶幾何
function rockGeo(seed, detail = 0, sq = [1, 0.8, 0.9]) { return cgeo('rock' + seed + '|' + detail + '|' + sq.join(), () => rockGeo0(seed, detail, sq)); }   // 效能：同種子只建一次
function rockGeo0(seed, detail, sq) {
  const g = new THREE.IcosahedronGeometry(1, detail); const p = g.attributes.position; const r = RNG(seed);
  const map = new Map();
  for (let i = 0; i < p.count; i++) { const k = `${p.getX(i).toFixed(3)},${p.getY(i).toFixed(3)},${p.getZ(i).toFixed(3)}`; if (!map.has(k)) map.set(k, 0.72 + r() * 0.42); const s = map.get(k); p.setXYZ(i, p.getX(i) * s * sq[0], p.getY(i) * s * sq[1], p.getZ(i) * s * sq[2]); }
  g.computeVertexNormals(); return g;
}
function shardGeo(seed) { return cgeo('shard' + seed, () => shardGeo0(seed)); }   // 效能：同種子只建一次
function shardGeo0(seed) {
  const r = RNG(seed); const g = new THREE.OctahedronGeometry(1, 0); const p = g.attributes.position;
  for (let i = 0; i < p.count; i++) { p.setXYZ(i, p.getX(i) * (0.32 + r() * 0.12), p.getY(i) * (p.getY(i) > 0 ? 1 : 0.45), p.getZ(i) * (0.22 + r() * 0.1)); }
  g.computeVertexNormals(); return g;
}
class Solids {
  constructor(geo, max, mat, order = 4) {
    this.mesh = new THREE.InstancedMesh(geo, mat, max); this.mesh.frustumCulled = false; this.mesh.renderOrder = order;
    this.mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage); this.mesh.setColorAt(0, new THREE.Color(1, 1, 1)); this.n = 0; this.max = max;
    this.mesh.userData.fxPool = this; this.mesh.visible = false; this.mesh.count = 0; this._in = false; this._col = false; this.key = 'S' + max;
  }
  static get(geo, max, mat, order = 4) {   // 效能：從池子拿（沒有才新建）；幾何、材質換成這次要用的
    const it = poolGet('S' + max); if (!it) return new Solids(geo, max, mat, order);
    const m = it.mesh; m.geometry = geo; m.material = mat; m.renderOrder = order; m.visible = false; m.count = 0; it.n = 0; it._in = false;
    if (it._col) { m.instanceColor.array.fill(1); m.instanceColor.clearUpdateRanges(); m.instanceColor.needsUpdate = true; it._col = false; } return it;
  }
  free() {
    if (this._in) return; this._in = true; const m = this.mesh; m.removeFromParent();
    if (m.material.userData.fxFree) m.material.userData.fxFree(); if (!m.geometry.userData.fxKeep) m.geometry.dispose();
    if (!poolPut(this.key, this)) m.dispose();
  }
  begin() { this.n = 0; }
  add(p, q, sx, sy = sx, sz = sx, col) {
    if (this.n >= this.max) return; _s.set(sx, sy, sz); _m.compose(p, q, _s); this.mesh.setMatrixAt(this.n, _m);
    if (col) { this.mesh.setColorAt(this.n, col); this._col = this._cd = true; } this.n++;
  }
  end() {   // 效能：沒有碎片就不畫；只上傳用到的那一段矩陣；顏色有改才上傳（以前每格都重傳）
    const m = this.mesh, n = this.n; m.count = n; m.visible = n > 0; if (!n) return; upR(m.instanceMatrix, n * 16);
    if (this._cd) { m.instanceColor.needsUpdate = true; this._cd = false; }
  }
}

// =====================================================================
// 1. 金色能量子彈＋槍口火光
// =====================================================================
// 子彈頭：拉長的白熱膠囊（中心白、邊緣金，帶遮擋）
const HOT_VS = `varying vec3 vN; varying vec3 vE; varying vec3 vP; ${EYE}
void main(){ vP=position; vN=normalMatrix*normal; vec4 mv=modelViewMatrix*vec4(position,1.); vE=eyeOf(mv); gl_Position=projectionMatrix*mv; }`;
const HOT_FS = `uniform float uA; uniform vec3 uC; uniform vec3 uC2; varying vec3 vN; varying vec3 vE; varying vec3 vP;
void main(){ float ndv=clamp(abs(dot(normalize(vN),normalize(vE))),0.,1.); vec3 c=mix(uC2,mix(uC,vec3(1.,.99,.94),smoothstep(.35,.85,ndv)),smoothstep(0.,.4,ndv));
 float a=smoothstep(0.,.3,ndv)*uA; gl_FragColor=vec4(c*a*1.25,a); }`;
function hotMat(c = 0xffd060, c2 = 0xff7a10) { return pmat('HOT', { uniforms: { uA: { value: 1 }, uC: { value: new THREE.Color(c) }, uC2: { value: new THREE.Color(c2) } }, vertexShader: HOT_VS, fragmentShader: HOT_FS, ...PM, depthTest: false }); }

export function createGoldBullet(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 11, speed = opts.speed ?? 11, LIFE = opts.life ?? 0.5, selfMove = opts.selfMove ?? true;
  const dir = (opts.dir ? opts.dir.clone() : new V3(0, 0, -1)).normalize();
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const head = new THREE.Group(); obj.add(head);
  const core = new THREE.Mesh(cgeo('bul' + mob, () => new THREE.SphereGeometry(1, mob ? 10 : 14, mob ? 6 : 8)), hotMat()); core.renderOrder = 7; head.add(core);
  const rib = Ribbons.get(mob ? 260 : 520, { order: 5, coreW: 0.32, dark: 0x3a1800, darkA: 0.28 }); obj.add(rib.mesh);
  const gl = Glows.get(mob ? 14 : 30, { order: 8 }); obj.add(gl.mesh);
  const q = frameQuat(dir); const R = RNG(seed); const ph = R() * 6.28;
  const X = new V3(1, 0, 0).applyQuaternion(q), Y = new V3(0, 1, 0).applyQuaternion(q);
  core.quaternion.copy(q); core.scale.set(0.018, 0.018, 0.07);
  const NS = mob ? 4 : 8, sparks = Array.from({ length: NS }, () => ({ t0: R() * 0.4, sp: 0.25 + R() * 0.5, a: R() * 6.28, l: 0.4 + R() * 0.5 }));
  const P = [], hp = new V3();
  function update(t, dt, state = {}) {
    if (state.dir && state.dir !== dir) { dir.copy(state.dir).normalize(); frameQuat(dir, q); core.quaternion.copy(q); X.set(1, 0, 0).applyQuaternion(q); Y.set(0, 1, 0).applyQuaternion(q); }
    const e = t / LIFE, fade = 1 - sstep(0.82, 1, e), born = sstep(0, 0.03, t);
    const trav = speed * t; hp.copy(dir).multiplyScalar(selfMove ? trav : 0); head.position.copy(hp);
    core.material.uniforms.uA.value = fade * born; core.visible = fade * born > 0;   // 效能：透明度 0 就不畫
    rib.begin(); gl.begin();
    // 主光軌：從彈頭往後延伸，長度隨飛行距離增加（最長 0.85）
    const L = Math.min(1.0, trav + 0.04), n = mob ? 8 : 14;
    P.length = 0; for (let i = 0; i < n; i++) { const u = i / (n - 1); P.push(hp.x - dir.x * L * u, hp.y - dir.y * L * u, hp.z - dir.z * L * u); }
    rib.color(1, 0.72, 0.22, 0.75); rib.line(P, 0, 0, 0, 0, (u) => wb(0.016 * (1 - u * 0.8), 2.2 * fade * Math.pow(1 - u, 1.6) * born));
    rib.color(1, 0.42, 0.06, 0.65); rib.line(P, 0, 0, 0, 0, (u) => wb(0.034 * (1 - u * 0.5), 0.6 * fade * Math.pow(1 - u, 2.2) * born));
    // 兩條螺旋細絲纏著光軌（3D，正面看是小圓圈）
    if (!mob) for (let k = 0; k < 2; k++) {
      P.length = 0; const m = 18, Lh = L * 0.75;
      for (let i = 0; i < m; i++) { const u = i / (m - 1), a = ph + k * 3.14 + u * 14 - t * 40, rr = 0.004 + 0.011 * u; P.push(hp.x - dir.x * Lh * u + (X.x * Math.cos(a) + Y.x * Math.sin(a)) * rr, hp.y - dir.y * Lh * u + (X.y * Math.cos(a) + Y.y * Math.sin(a)) * rr, hp.z - dir.z * Lh * u + (X.z * Math.cos(a) + Y.z * Math.sin(a)) * rr); }
      rib.color(1, 0.82, 0.4, 0.4); rib.line(P, 0, 0, 0, 0, (u) => wb(0.0028, 0.9 * fade * Math.pow(1 - u, 1.3) * born));
    }
    // 每 0.06 秒留下一個往外擴散的能量環（垂直於飛行方向）
    const ringN = 2, per = 0.05;
    for (let k = 0; k < ringN; k++) {
      const tk = (Math.floor(t / per) - k) * per; if (tk < 0) continue; const age = t - tk; if (age > per * ringN) continue;
      const c = _w.copy(dir).multiplyScalar(selfMove ? speed * tk : -speed * age); if (!selfMove) c.add(hp);
      const ra = 0.02 + age * 0.4; rib.color(1, 0.75, 0.3, 0.3); rib.ring(c, X, Y, ra, mob ? 14 : 22, 0.0035, 0.9 * (1 - age / (per * ringN)) * fade);
    }
    // 掉落的小火花（往後飄散）
    for (const s of sparks) {
      const age = (t - s.t0); if (age < 0 || age > s.l) continue; const k = 1 - age / s.l;
      const base = _w.copy(dir).multiplyScalar(selfMove ? speed * s.t0 : -speed * age).add(selfMove ? _v.set(0, 0, 0) : hp);
      const ox = Math.cos(s.a) * s.sp * age, oy = Math.sin(s.a) * s.sp * age - 0.4 * age * age;
      const px = base.x + X.x * ox + Y.x * oy, py = base.y + X.y * ox + Y.y * oy, pz = base.z + X.z * ox + Y.z * oy;
      rib.color(1, 0.7, 0.25, 0.5); rib.line([px, py, pz, px - dir.x * 0.03, py - dir.y * 0.03, pz - dir.z * 0.03], 0.004, 0.002, 1.6 * k * fade, 0.2);
    }
    gl.add(hp.x, hp.y, hp.z, 0.12, 1, 0.5, 0.08, 0.22 * fade * born, 0.7, 0);
    gl.add(hp.x - dir.x * 0.03, hp.y - dir.y * 0.03, hp.z - dir.z * 0.03, 0.07, 1, 0.9, 0.6, 0.5 * fade * born, 1.2, 0);
    rib.end(); gl.end();
    return t < LIFE;
  }
  return api(obj, update, { head });
}

// 槍口火光：3D 花瓣錐（前錐＋四片側瓣）＋星形閃光盤＋火花＋煙
const FL_VS = `varying vec2 vUv; varying vec3 vN; varying vec3 vE; ${EYE}
void main(){ vUv=uv; vN=normalMatrix*normal; vec4 mv=modelViewMatrix*vec4(position,1.); vE=eyeOf(mv); gl_Position=projectionMatrix*mv; }`;
const FL_FS = `uniform float uA; uniform float uSeed; uniform float uT; varying vec2 vUv; varying vec3 vN; varying vec3 vE; ${NOISE}
void main(){ float v=vUv.y; // 0＝根部 1＝尖端
 float n=fbm2(vec2(vUv.x*6.+uSeed,v*3.-uT*14.),2.); float ndv=abs(dot(normalize(vN),normalize(vE)));
 float k=pow(1.-v,1.4)*(.55+.6*n)*smoothstep(.05,.55,ndv); vec3 c=mix(vec3(1.,.35,.05),mix(vec3(1.,.78,.3),vec3(1.,.98,.9),smoothstep(.6,1.,k)),smoothstep(.15,.6,k));
 float a=clamp(k*1.7,0.,1.)*uA; gl_FragColor=vec4(c*a*1.3,a); }`;
const STAR_FS = `uniform float uA; uniform float uSeed; varying vec2 vUv; ${NOISE}
void main(){ vec2 p=vUv*2.-1.; float r=length(p); float an=atan(p.y,p.x); float sp=pow(abs(cos(an*3.+uSeed)),18.)*.8+pow(n2(vec2(an*5.,uSeed)),3.)*.9;
 float k=exp(-r*r*14.)*1.3+sp*exp(-r*3.2)*(1.-r); k*=1.-smoothstep(.8,1.,r); vec3 c=mix(vec3(1.,.5,.1),vec3(1.,.95,.8),clamp(k,0.,1.));
 float a=clamp(k,0.,1.)*uA; gl_FragColor=vec4(c*a*1.3,a); }`;
export function createMuzzleFlash(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 5, FL = opts.flash ?? 0.09, LIFE = opts.life ?? 0.6;
  const dir = (opts.dir ? opts.dir.clone() : new V3(0, 0, -1)).normalize();
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const loc = new THREE.Group(); loc.quaternion.copy(frameQuat(dir)); obj.add(loc);
  const R = RNG(seed);
  const cone = cgeo('cone' + mob, () => { const c = new THREE.ConeGeometry(1, 1, mob ? 10 : 16, 3, true); c.translate(0, 0.5, 0); c.rotateX(Math.PI / 2); return c; }); // 根部在原點，尖端在 +z
  // ConeGeometry 的 uv.y：底部 0 → 尖 1（rotate 後保持）
  const petals = [];
  const mkPetal = (len, rad, tilt, roll) => {
    const m = new THREE.Mesh(cone, pmat('FL', { uniforms: { uA: { value: 1 }, uSeed: { value: R() * 10 }, uT: { value: 0 }, uQF: QF }, vertexShader: FL_VS, fragmentShader: FL_FS, ...PM, depthTest: false, side: THREE.DoubleSide }));
    m.scale.set(rad, rad * 0.75, len); m.rotation.set(0, 0, roll); const g = new THREE.Group(); g.rotation.set(0, 0, roll); m.rotation.set(tilt, 0, 0); g.add(m); m.renderOrder = 6; loc.add(g); petals.push({ m, len, rad });
  };
  mkPetal(0.34, 0.068, 0, 0);
  for (let i = 0; i < 4; i++) mkPetal(0.16 + R() * 0.05, 0.042, -0.9 - R() * 0.15, i * Math.PI / 2 + Math.PI / 4);
  const star = new THREE.Mesh(cgeo('pl036', () => new THREE.PlaneGeometry(0.36, 0.36)), pmat('STAR', { uniforms: { uA: { value: 1 }, uSeed: { value: R() * 6 } }, vertexShader: FL_VS, fragmentShader: STAR_FS, ...PM, depthTest: false, side: THREE.DoubleSide }));
  star.position.z = 0.02; star.renderOrder = 6; loc.add(star);
  const rib = Ribbons.get(mob ? 120 : 240, { order: 7, coreW: 0.3 }); obj.add(rib.mesh);
  const gl = Glows.get(4, { order: 8 }); obj.add(gl.mesh);
  const pf = Puffs.get(6, { mobile: mob, order: 2 }); loc.add(pf.mesh);
  const NS = mob ? 8 : 16, sparks = Array.from({ length: NS }, () => { const a = R() * 6.28, sp = 0.15 + R() * 0.55; return { d: new V3(Math.cos(a) * sp, Math.sin(a) * sp, 1).normalize(), v: 2.5 + R() * 3, l: 0.12 + R() * 0.16 }; });
  const smokes = Array.from({ length: mob ? 3 : 5 }, (_, i) => ({ z: 0.08 + i * 0.06, s: 0.04 + i * 0.016, off: [(R() - 0.5) * 0.06, (R() - 0.5) * 0.06], rot: R() * 6, sd: R() }));
  const Pw = new V3();
  function update(t) {
    const f = Math.exp(-Math.max(0, t) / FL * 1.6) * sstep(0, 0.01, t), alive = t < FL * 2.6;
    for (const p of petals) { p.m.visible = alive; p.m.material.uniforms.uA.value = f; p.m.material.uniforms.uT.value = t; const gr = 0.6 + 0.6 * sstep(0, FL, t); p.m.scale.z = p.len * gr; }
    star.visible = alive; star.material.uniforms.uA.value = f; star.scale.setScalar(0.7 + 0.8 * sstep(0, FL, t)); star.rotation.z = 0.3;
    rib.begin(); gl.begin(); pf.begin();
    for (const s of sparks) {
      if (t > s.l) continue; const k = 1 - t / s.l, d = s.v * (1 - Math.exp(-t * 6)) / 6;
      Pw.copy(s.d).multiplyScalar(d).applyQuaternion(loc.quaternion); _w.copy(s.d).applyQuaternion(loc.quaternion);
      rib.color(1, 0.72, 0.3, 0.6); rib.line([Pw.x, Pw.y, Pw.z, Pw.x - _w.x * 0.05 * k, Pw.y - _w.y * 0.05 * k, Pw.z - _w.z * 0.05 * k], 0.006, 0.003, 2 * k, 0.3);
    }
    _w.copy(dir).multiplyScalar(0.05);
    gl.add(_w.x, _w.y, _w.z, 0.22, 1, 0.5, 0.1, 0.3 * f, 0.8, 0);
    // 槍口煙：亮背景上也看得到的灰煙，往前飄並散開
    for (const s of smokes) {
      const a = sstep(0.02, 0.08, t) * (1 - sstep(0.15, LIFE, t)); if (a <= 0) continue;
      const g = 1 + t * 2.2; pf.add(s.off[0] * g, s.off[1] * g + t * 0.08, s.z + t * 0.35 * (0.6 + s.sd), s.s * (0.7 + t * 1.8), s.rot + t * 0.6, 0.46, 0.44, 0.42, 0.42 * a, s.sd * 7);
    }
    rib.end(); gl.end(); pf.end();
    return t < LIFE;
  }
  return api(obj, update);
}

// =====================================================================
// 2. 時間停止：半透明巨大立體時鐘環（羅馬刻度、指針倒轉）＋灰藍空間漣漪，最後碎裂
// =====================================================================
// 可碎裂的時鐘幾何：每個零件帶自己的中心 aC、亂數 aR、種類 aK（0 外框 1 刻度 2 數字 3 時針 4 分針 5 秒針 6 內環）
class PieceBuilder {
  constructor() { this.p = []; this.n = []; this.c = []; this.r = []; this.k = []; this.idx = []; this.rng = RNG(77); }
  quad(a, b, c, d, nrm, ctr, rr, k) {
    const o = this.p.length / 3;
    for (const v of [a, b, c, d]) { this.p.push(v[0], v[1], v[2]); this.n.push(nrm[0], nrm[1], nrm[2]); this.c.push(ctr[0], ctr[1], ctr[2]); this.r.push(...rr); this.k.push(k); }
    this.idx.push(o, o + 1, o + 2, o, o + 2, o + 3);
  }
  // 在鐘面平面（xy）上的旋轉方塊；z 是厚度方向
  box(cx, cy, cz, hx, hy, hz, rot, k, ctr) {
    const cs = Math.cos(rot), sn = Math.sin(rot), rr = [this.rng(), this.rng(), this.rng(), this.rng()]; ctr = ctr || [cx, cy, cz];
    const P = (x, y, z) => [cx + x * cs - y * sn, cy + x * sn + y * cs, cz + z];
    const N = (x, y, z) => [x * cs - y * sn, x * sn + y * cs, z];
    const v = [P(-hx, -hy, hz), P(hx, -hy, hz), P(hx, hy, hz), P(-hx, hy, hz), P(-hx, -hy, -hz), P(hx, -hy, -hz), P(hx, hy, -hz), P(-hx, hy, -hz)];
    this.quad(v[0], v[1], v[2], v[3], N(0, 0, 1), ctr, rr, k); this.quad(v[5], v[4], v[7], v[6], N(0, 0, -1), ctr, rr, k);
    this.quad(v[1], v[5], v[6], v[2], N(1, 0, 0), ctr, rr, k); this.quad(v[4], v[0], v[3], v[7], N(-1, 0, 0), ctr, rr, k);
    this.quad(v[3], v[2], v[6], v[7], N(0, 1, 0), ctr, rr, k); this.quad(v[4], v[5], v[1], v[0], N(0, -1, 0), ctr, rr, k);
  }
  // 環形扇段（立體）
  arc(r0, r1, a0, a1, z0, z1, steps, k) {
    const am = (a0 + a1) / 2, rm = (r0 + r1) / 2, ctr = [Math.cos(am) * rm, Math.sin(am) * rm, (z0 + z1) / 2], rr = [this.rng(), this.rng(), this.rng(), this.rng()];
    for (let i = 0; i < steps; i++) {
      const b0 = lerp(a0, a1, i / steps), b1 = lerp(a0, a1, (i + 1) / steps), c0 = Math.cos(b0), s0 = Math.sin(b0), c1 = Math.cos(b1), s1 = Math.sin(b1);
      this.quad([c0 * r0, s0 * r0, z1], [c1 * r0, s1 * r0, z1], [c1 * r1, s1 * r1, z1], [c0 * r1, s0 * r1, z1], [0, 0, 1], ctr, rr, k);
      this.quad([c1 * r0, s1 * r0, z0], [c0 * r0, s0 * r0, z0], [c0 * r1, s0 * r1, z0], [c1 * r1, s1 * r1, z0], [0, 0, -1], ctr, rr, k);
      const cm = Math.cos((b0 + b1) / 2), sm = Math.sin((b0 + b1) / 2);
      this.quad([c0 * r1, s0 * r1, z1], [c1 * r1, s1 * r1, z1], [c1 * r1, s1 * r1, z0], [c0 * r1, s0 * r1, z0], [cm, sm, 0], ctr, rr, k);
      this.quad([c1 * r0, s1 * r0, z1], [c0 * r0, s0 * r0, z1], [c0 * r0, s0 * r0, z0], [c1 * r0, s1 * r0, z0], [-cm, -sm, 0], ctr, rr, k);
    }
  }
  // 平面多邊形（扇形）＋厚度（指針用）
  prism(pts, z0, z1, k, ctr) {
    const rr = [this.rng(), this.rng(), this.rng(), this.rng()]; const n = pts.length; ctr = ctr || [0, 0, (z0 + z1) / 2];
    let cx = 0, cy = 0; for (const p of pts) { cx += p[0] / n; cy += p[1] / n; }
    for (let i = 0; i < n; i++) {
      const a = pts[i], b = pts[(i + 1) % n];
      this.quad([cx, cy, z1], [cx, cy, z1], [a[0], a[1], z1], [b[0], b[1], z1], [0, 0, 1], ctr, rr, k);
      this.quad([cx, cy, z0], [cx, cy, z0], [b[0], b[1], z0], [a[0], a[1], z0], [0, 0, -1], ctr, rr, k);
      const ex = b[0] - a[0], ey = b[1] - a[1], l = Math.hypot(ex, ey) || 1;
      this.quad([a[0], a[1], z1], [a[0], a[1], z0], [b[0], b[1], z0], [b[0], b[1], z1], [ey / l, -ex / l, 0], ctr, rr, k);
    }
  }
  build() {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(this.p, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(this.n, 3));
    g.setAttribute('aC', new THREE.Float32BufferAttribute(this.c, 3)); g.setAttribute('aR', new THREE.Float32BufferAttribute(this.r, 4)); g.setAttribute('aK', new THREE.Float32BufferAttribute(this.k, 1));
    g.setIndex(this.idx); return g;
  }
}
// 羅馬數字筆畫（字高 1；回傳 [x中心, 傾斜角, 半長] 的列表），I＝直、V＝兩斜、X＝交叉
function romanStrokes(s) {
  const out = []; let x = 0; const W = { I: 0.22, V: 0.52, X: 0.56 };
  const items = [];
  for (const ch of s) { items.push([ch, x]); x += W[ch] + 0.08; }
  const tot = x - 0.08;
  for (const [ch, x0] of items) {
    const c = x0 + W[ch] / 2 - tot / 2;
    if (ch === 'I') out.push([c, 0, 0.5]);
    else if (ch === 'V') { out.push([c - 0.12, 0.26, 0.51], [c + 0.12, -0.26, 0.51]); }
    else { out.push([c, 0.5, 0.56], [c, -0.5, 0.56]); }
  }
  return { strokes: out, width: tot };
}
const CK_VS = `attribute vec3 aC; attribute vec4 aR; attribute float aK; uniform float uHour; uniform float uMin; uniform float uSec; uniform float uShat; uniform float uTrem;
varying vec3 vN; varying vec3 vE; varying float vK; varying float vF; varying vec3 vP; ${EYE}
mat3 rotA(vec3 a,float t){ float c=cos(t),s=sin(t),o=1.-c; return mat3(c+a.x*a.x*o, a.y*a.x*o+a.z*s, a.z*a.x*o-a.y*s, a.x*a.y*o-a.z*s, c+a.y*a.y*o, a.z*a.y*o+a.x*s, a.x*a.z*o+a.y*s, a.y*a.z*o-a.x*s, c+a.z*a.z*o); }
void main(){ vec3 p=position, n=normal, c=aC; float ang=0.;
 if(aK>2.5&&aK<3.5) ang=uHour; else if(aK>3.5&&aK<4.5) ang=uMin; else if(aK>4.5&&aK<5.5) ang=uSec;
 if(ang!=0.){ float cs=cos(ang),sn=sin(ang); mat2 m=mat2(cs,sn,-sn,cs); p.xy=m*p.xy; n.xy=m*n.xy; c.xy=m*c.xy; }
 p.xy+=uTrem*vec2(sin(aR.x*40.+uTrem*900.),cos(aR.y*40.+uTrem*700.))*.006;
 float s=clamp((uShat-aR.w*.3)/.7,0.,1.); vF=1.;
 if(s>0.){ vec3 ax=normalize(aR.xyz*2.-1.+vec3(0.,0.,.01)); mat3 R=rotA(ax,s*(3.+aR.x*7.)); p=R*(p-c)+c; n=R*n;
   vec3 o=normalize(vec3(c.xy,0.)+(aR.xyz-.5)*.9+vec3(0.,0.,(aR.y-.35)*1.4)); p+=o*s*(.5+aR.z*1.3)+vec3(0.,-.9,0.)*s*s; vF=1.-s*s; }
 vP=p; vN=normalMatrix*n; vec4 mv=modelViewMatrix*vec4(p,1.); vE=eyeOf(mv); vK=aK; gl_Position=projectionMatrix*mv; }`;
const CK_FS = `uniform float uA; uniform float uGlow; varying vec3 vN; varying vec3 vE; varying float vK; varying float vF; varying vec3 vP;
void main(){ vec3 N=normalize(vN),E=normalize(vE); float ndv=abs(dot(N,E)); vec3 R=reflect(-E,N*sign(dot(N,E)+1e-4));
 vec3 L=normalize(vec3(-.4,.7,.6)); float dif=clamp(abs(dot(N,L)),0.,1.); float sp=pow(clamp(dot(R,L),0.,1.),30.);
 float sky=smoothstep(-.3,.8,R.y);
 vec3 base=mix(vec3(.42,.55,.72),vec3(.86,.94,1.),sky)*(.55+.45*dif);
 float fr=pow(1.-ndv,2.);
 vec3 c=base+vec3(.75,.9,1.)*fr*.9+vec3(1.)*sp*1.2+vec3(.55,.8,1.)*uGlow*.35;
 float a=uA*vF*mix(.78,.95,fr);
 gl_FragColor=vec4(c*a,a); }`;
// 鐘面：深色半透明玻璃＋同心細環＋倒轉的螺旋紋＋最後的裂痕
const FACE_VS = `varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
const FACE_FS = `uniform float uA; uniform float uT; uniform float uRev; uniform float uCrack; uniform float uShat; uniform float uR; uniform float uOct; uniform float uMode; varying vec2 vP; ${NOISE}
vec3 cell(vec2 p){ vec2 i=floor(p),f=fract(p); float d1=8.,d2=8.; vec2 id=vec2(0.);
 for(int y=-1;y<=1;y++) for(int x=-1;x<=1;x++){ vec2 g=vec2(x,y); vec2 o=vec2(h2(i+g),h2(i+g+17.3)); vec2 r=g+o-f; float d=dot(r,r); if(d<d1){ d2=d1; d1=d; id=i+g; } else if(d<d2) d2=d; }
 return vec3(sqrt(d2)-sqrt(d1),h2(id+3.1),0.); }
void main(){ float r=length(vP)/uR; if(r>1.) discard; float an=atan(vP.y,vP.x);
 float sw=an+uRev+log(max(r,.02))*2.6; float sp=fbm3(vec3(cos(sw)*2.2,sin(sw)*2.2,r*5.),uOct);
 float rings=0.; for(int i=0;i<4;i++){ float rr=.22+float(i)*.16; rings+=smoothstep(.012,0.,abs(r-rr))*(.45+.25*float(i==2)); }
 float sweep=pow(fract((an-uRev*1.4)/6.2832),6.)*smoothstep(.15,.9,r);
 vec3 dark=vec3(.07,.1,.16); vec3 glow=vec3(.55,.78,1.);
 float cr=0., drop=0.;
 if(uCrack>0.){ vec3 cc=cell(vP/uR*4.2+vec2(3.1,7.7)); float lim=uCrack*1.3-r*.6; cr=smoothstep(.07,0.,cc.x)*step(0.,lim); drop=step(cc.y,uShat*1.3-.15+r*.2); }
 float a, k;
 if(uMode<.5){ a=(.5+.18*smoothstep(.3,1.,r))*smoothstep(1.,.97,r); k=sp*.12+rings*.6+sweep*.12+cr*1.6+.03; }
 else { float sl=pow(1.-abs(sp*2.-1.),9.); a=.0; k=sl*.55*smoothstep(1.,.35,r)*smoothstep(.05,.3,r)+rings*.25; }
 a*=uA*(1.-drop); k*=uA*(1.-drop);
 vec3 c=dark*a+glow*k; gl_FragColor=vec4(c,clamp(a+k*.3,0.,1.)); }`;
// 空間漣漪殼：灰藍、邊緣一圈亮線＋外側一圈較暗的遮擋帶（亮背景也看得到）
const RIP_VS = `varying vec3 vN; varying vec3 vE; varying vec3 vP; ${EYE}
void main(){ vP=position; vN=normalMatrix*normal; vec4 mv=modelViewMatrix*vec4(position,1.); vE=eyeOf(mv); gl_Position=projectionMatrix*mv; }`;
const RIP_FS = `uniform float uA; uniform float uT; uniform float uOct; uniform vec3 uC; varying vec3 vN; varying vec3 vE; varying vec3 vP; ${NOISE}
void main(){ float ndv=abs(dot(normalize(vN),normalize(vE))); float n=fbm3(vP*3.+vec3(0.,uT*.4,0.),uOct);
 float g=1.-ndv+(n-.5)*.22; float line=smoothstep(.62,.9,g)*smoothstep(1.,.92,g); float band=smoothstep(.3,.75,g)*(1.-line);
 float line2=smoothstep(.8,.93,g)*smoothstep(1.,.95,g); vec3 c=uC*line2*.55+vec3(.2,.25,.32)*band*.25+uC*.03*n; float a=(line2*.22+band*.12+.02*n)*uA; gl_FragColor=vec4(c*uA,a); }`;

export function createTimeStop(opts = {}) {
  const mob = !!opts.mobile, DUR = opts.dur ?? 4, RC = opts.radius ?? 1.35, seed = opts.seed ?? 3;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const clk = new THREE.Group(); obj.add(clk);
  if (opts.normal) clk.quaternion.setFromUnitVectors(new V3(0, 0, 1), opts.normal.clone().normalize());
  const R = RNG(seed);
  // ---- 立體時鐘零件 ----
  const geo = cgeo('clock' + mob + '|' + RC, () => { const B = new PieceBuilder();   // 效能：時鐘零件只建一次（同半徑、同手機版）
  const segs = mob ? 16 : 28, st = 2;
  for (let i = 0; i < segs; i++) { const a0 = i / segs * 6.2832 + 0.004, a1 = (i + 1) / segs * 6.2832 - 0.004; B.arc(RC * 0.955, RC, a0, a1, -0.05, 0.05, st, 0); }
  for (let i = 0; i < segs; i++) { const a0 = i / segs * 6.2832 + 0.1, a1 = (i + 1) / segs * 6.2832 + 0.1 - 0.005; B.arc(RC * 0.875, RC * 0.89, a0, a1, -0.02, 0.025, st, 6); }
  for (let i = 0; i < (mob ? 8 : 12); i++) { const n = mob ? 8 : 12, a0 = i / n * 6.2832 + 0.05, a1 = (i + 1) / n * 6.2832 - 0.05; B.arc(RC * 0.33, RC * 0.345, a0, a1, -0.02, 0.02, st, 6); }
  const nt = mob ? 12 : 60;
  for (let i = 0; i < nt; i++) { const a = i / nt * 6.2832, major = mob || i % 5 === 0, r = RC * (major ? 0.91 : 0.925), L = RC * (major ? 0.04 : 0.02); B.box(Math.cos(a) * r, Math.sin(a) * r, 0, L, major ? 0.009 : 0.004, 0.02, a, 1); }
  const NUM = ['XII', 'I', 'II', 'III', 'IIII', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI'];
  const hN = RC * 0.12, rN = RC * 0.74;
  NUM.forEach((s, i) => {
    const a = Math.PI / 2 - i / 12 * 6.2832, cx = Math.cos(a) * rN, cy = Math.sin(a) * rN; const { strokes, width } = romanStrokes(s); const ctr = [cx, cy, 0];
    for (const [x, tilt, hl] of strokes) B.box(cx + x * hN, cy, 0.01, 0.045 * hN, hl * hN, 0.018, tilt, 2, ctr);
    // 上下橫線（襯線）
    B.box(cx, cy + 0.5 * hN, 0.01, (width / 2 + 0.06) * hN, 0.035 * hN, 0.018, 0, 2, ctr); B.box(cx, cy - 0.5 * hN, 0.01, (width / 2 + 0.06) * hN, 0.035 * hN, 0.018, 0, 2, ctr);
  });
  // 指針：菱形尖頭＋尾錘（本地座標沿 +y，靠 uniform 旋轉）
  const hand = (L, W, z, k) => {
    B.prism([[0, -L * 0.18], [W, 0], [W * 0.45, L * 0.7], [W * 1.6, L * 0.78], [0, L], [-W * 1.6, L * 0.78], [-W * 0.45, L * 0.7], [-W, 0]], z - 0.012, z + 0.012, k, [0, L * 0.4, z]);
  };
  hand(RC * 0.5, RC * 0.028, 0.05, 3); hand(RC * 0.78, RC * 0.02, 0.08, 4);
  B.prism([[0, -RC * 0.2], [RC * 0.006, 0], [0, RC * 0.88], [-RC * 0.006, 0]], 0.1, 0.11, 5, [0, RC * 0.3, 0.105]);
  { const pts = []; for (let i = 0; i < 12; i++) { const a = i / 12 * 6.2832; pts.push([Math.cos(a) * RC * 0.05, Math.sin(a) * RC * 0.05]); } B.prism(pts, 0.03, 0.13, 6, [0, 0, 0.08]); }
  return B.build(); });
  const ckMat = pmat('CK', { uniforms: { uA: { value: 1 }, uGlow: { value: 0 }, uHour: { value: 0 }, uMin: { value: 0 }, uSec: { value: 0 }, uShat: { value: 0 }, uTrem: { value: 0 } }, vertexShader: CK_VS, fragmentShader: CK_FS, ...PM, depthTest: true, depthWrite: true, side: THREE.DoubleSide });
  const clock = new THREE.Mesh(geo, ckMat); clock.renderOrder = 6; clk.add(clock);
  // 鐘面（前）與內層螺旋面（後，製造景深）
  const faceGeo = cgeo('face' + mob + '|' + RC, () => new THREE.CircleGeometry(RC * 0.955, mob ? 48 : 72));
  const mkFace = (mode, z, rs) => { const m = new THREE.Mesh(faceGeo, pmat('FACE', { uniforms: { uA: { value: 1 }, uT: { value: 0 }, uRev: { value: 0 }, uCrack: { value: 0 }, uShat: { value: 0 }, uR: { value: RC * 0.955 }, uOct: { value: mob ? 2 : 3 }, uMode: { value: mode }, uQF: QF }, vertexShader: FACE_VS, fragmentShader: FACE_FS, ...PM, depthTest: false, side: THREE.DoubleSide })); m.position.z = z; m.scale.setScalar(rs); clk.add(m); return m; };
  const back = mkFace(1, -0.32, 0.8); back.renderOrder = 3; const face = mkFace(0, -0.03, 1); face.renderOrder = 4; const FACES = [face, back];
  // 漣漪殼
  const sg = cgeo('rip' + mob, () => new THREE.SphereGeometry(1, mob ? 24 : 36, mob ? 12 : 18));
  const ripM = () => pmat('RIP', { uniforms: { uA: { value: 0 }, uT: { value: 0 }, uOct: { value: mob ? 1 : 2 }, uC: { value: new THREE.Color(0x9fb8d8) }, uQF: QF }, vertexShader: RIP_VS, fragmentShader: RIP_FS, ...PM, depthTest: false, side: THREE.DoubleSide });
  const ripples = [new THREE.Mesh(sg, ripM())]; ripples[0].renderOrder = 1; obj.add(ripples[0]);
  // 陀螺儀外環＋漣漪平面環（3D 帶狀線）
  const rib = Ribbons.get(mob ? 1400 : 3000, { order: 7, coreW: 0.25, dark: 0x0c1420, darkA: 0.35 }); clk.add(rib.mesh);
  const ribR = Ribbons.get(mob ? 800 : 1600, { order: 2, coreW: 0.02, dark: 0x101a28, darkA: 0.12 }); clk.add(ribR.mesh);
  const gl = Glows.get(mob ? 60 : 140, { order: 8 }); obj.add(gl.mesh);
  const shardM = solidMat(1, 0x9fc4e8); const shards = Solids.get(shardGeo(5), mob ? 10 : 22, shardM, 5); obj.add(shards.mesh);
  const SH = Array.from({ length: shards.max }, () => { const d = new V3(R() * 2 - 1, R() * 2 - 1, R() * 2 - 1).normalize(); return { p: d.multiplyScalar(RC * (0.75 + R() * 0.75)), ax: new V3(R() - 0.5, R() - 0.5, R() - 0.5).normalize(), s: 0.02 + R() * 0.035, w: (R() - 0.5) * 2, ph: R() * 6 }; });
  const DUST = Array.from({ length: mob ? 40 : 100 }, () => { const d = new V3(R() * 2 - 1, R() * 2 - 1, R() * 2 - 1); if (d.length() > 1) d.normalize(); return { p: d.multiplyScalar(RC * 1.6), s: 0.006 + R() * 0.014, dark: R() < 0.45, ph: R() * 6, v: new V3(R() - 0.5, R() - 0.5, R() - 0.5).multiplyScalar(0.25) }; });
  const gyro = [{ ax: new V3(1, 0.15, 0).normalize(), tilt: 1.15, R: 1.12, sp: 0.35 }, { ax: new V3(0.2, 1, 0).normalize(), tilt: 1.05, R: 1.2, sp: -0.25 }];
  const P = [], tmpA = new V3(), tmpB = new V3(), qq = new THREE.Quaternion(), c0 = new V3();
  const T_STOP = 3.05, T_CR = 3.1, T_SH = 3.45;
  function update(t) {
    const app = easeOutBack(t / 0.5), fadeIn = sstep(0, 0.35, t), end = sstep(T_SH, DUR, t);
    clk.scale.setScalar(lerp(0.55, 1, app));
    // 指針倒轉：一開始很快，之後越來越慢，3.05 秒停住（時間停止）
    const k = clamp(t / T_STOP, 0, 1), spin = T_STOP * (k - k * k * k / 3) * 1.5; // 積分 1.5*(1-k²)
    const mn = 1.2 + spin * 3.2, hr = -0.6 + spin * 3.2 / 12, sc = 0.4 + spin * 14;
    const u = ckMat.uniforms; u.uHour.value = hr; u.uMin.value = mn; u.uSec.value = sc;
    u.uShat.value = clamp((t - T_SH) / (DUR - T_SH) * 1.15, 0, 1);
    u.uTrem.value = t > T_CR && t < T_SH ? (t - T_CR) / (T_SH - T_CR) * 0.6 + 0.001 * t : 0;
    u.uA.value = fadeIn; u.uGlow.value = 0.4 + 0.6 * Math.exp(-t * 3) + 1.4 * sstep(T_CR, T_SH, t) * (1 - end);
    for (const f of FACES) { const fu = f.material.uniforms; fu.uA.value = fadeIn * (1 - sstep(T_SH + 0.1, DUR - 0.1, t)); fu.uT.value = t; fu.uRev.value = (f === back ? 1.6 : 0.8) * spin; fu.uCrack.value = sstep(T_CR, T_SH + 0.05, t); fu.uShat.value = sstep(T_SH, DUR - 0.15, t);
      f.visible = fu.uA.value > 0; }   // 效能：鐘面透明度 0（剛出現、碎完之後）就不畫（每個像素一個 fbm）
    // 漣漪殼：每 1.1 秒從中心擴出一圈（停住後變慢），碎裂時再一圈大的
    // 碎裂時一圈往外擴的空間波（立體球殼）
    { const m = ripples[0], e = clamp((t - T_SH) / (DUR - T_SH), 0, 1); m.visible = t > T_SH; m.scale.setScalar(lerp(RC * 0.6, RC * 2.4, 1 - Math.pow(1 - e, 2))); m.material.uniforms.uA.value = Math.sin(e * Math.PI); m.material.uniforms.uT.value = t; }
    rib.begin(); ribR.begin(); gl.begin(); shards.begin();
    // 空間漣漪：鐘面平面上往外擴散、帶 3D 起伏的同心波紋；時間停止後波紋也凍結
    const tr = Math.min(t, T_STOP) + Math.max(0, t - T_SH) * 0.8, NRP = mob ? 3 : 4;
    for (let k = 0; k < NRP; k++) {
      const per = 1.6, age = tr - k * per / NRP; if (age < 0) continue; const e = (age % per) / per;
      const Rr = RC * (1.03 + 1.15 * e), amp = 0.07 * (1 - e) + 0.015, a1 = Math.sin(e * Math.PI) * fadeIn * (1 - end);
      if (a1 < 0.01) continue; P.length = 0; const seg = mob ? 56 : 96;
      for (let i = 0; i <= seg; i++) { const a = i / seg * 6.2832, r = Rr * (1 + 0.012 * Math.sin(a * 7 + k)); P.push(Math.cos(a) * r, Math.sin(a) * r, amp * Math.sin(a * 3 + k * 1.7 + tr * 2.2)); }
      ribR.color(0.5, 0.62, 0.8, 0.35); ribR.line(P, 0, 0, 0, 0, () => wb(0.07 * (1 - e) + 0.02, 0.45 * a1));
      ribR.color(0.78, 0.9, 1, 0.2); ribR.line(P, 0, 0, 0, 0, () => wb(0.005, 0.5 * a1));
    }
    // 陀螺儀環（點虛線），也會隨時間停止而停住
    const ringA = 1 - end;
    for (const g of gyro) {
      qq.setFromAxisAngle(g.ax, g.tilt); const rot = g.sp * spin * 1.2;
      tmpA.set(Math.cos(rot), Math.sin(rot), 0).applyQuaternion(qq); tmpB.set(-Math.sin(rot), Math.cos(rot), 0).applyQuaternion(qq);
      const Rg = RC * g.R * lerp(1, 1.25, end);
      rib.color(0.7, 0.86, 1, 0.5); rib.ring(c0, tmpA, tmpB, Rg, mob ? 64 : 120, 0.006, 0, (uu) => wb(0.006, fadeIn * ringA * (0.35 + 0.9 * Math.pow(Math.max(0, Math.cos(uu * 6.2832 * 18)), 6))));
    }
    // 鐘面平面上的一圈細刻度環（外側，帶虛線）
    tmpA.set(1, 0, 0); tmpB.set(0, 1, 0);
    rib.color(0.75, 0.9, 1, 0.5); rib.ring(c0, tmpA, tmpB, RC * 1.045, mob ? 72 : 144, 0.005, 0, (uu) => wb(0.005, fadeIn * ringA * (uu * 72 % 1 < 0.6 ? 0.9 : 0.15)));
    // 碎裂瞬間的白光
    const fl = Math.exp(-Math.max(0, t - T_SH) * 7) * sstep(T_SH - 0.05, T_SH, t);
    if (fl > 0.01) gl.add(0, 0, 0.05, RC * 0.8, 0.5, 0.7, 1, 0.14 * fl, 0.25 * fl, 0);
    gl.add(0, 0, 0.14, RC * 0.07, 0.8, 0.9, 1, 0.5 * fadeIn * (1 - end), 0.8, 0);
    // 凝結在空中的灰塵與碎片（幾乎不動，碎裂時被吹開）
    for (const d of DUST) {
      const drift = Math.sin(t * 0.6 + d.ph) * 0.02 * (1 - k), push = end * end * 1.4;
      _v.copy(d.p).multiplyScalar(1 + push * 0.4).addScaledVector(d.v, drift * 4);
      const a = fadeIn * (1 - end);
      if (d.dark) gl.add(_v.x, _v.y, _v.z, d.s * 1.3, 0.16, 0.2, 0.26, 0.75 * a, 0, 2);
      else gl.add(_v.x, _v.y, _v.z, d.s * 2.2, 0.62, 0.8, 1, 0.55 * a, 0.8, 0);
    }
    for (const s of SH) {
      _v.copy(s.p).multiplyScalar(1 + end * 0.6); qq.setFromAxisAngle(s.ax, s.ph + s.w * t * (1 - k) * 2 + end * 6);
      const sc2 = s.s * fadeIn * (1 - end * 0.7); shards.add(_v, qq, sc2, sc2 * 1.6, sc2);
    }
    shardM.uniforms.uA.value = fadeIn * (1 - end);
    rib.end(); ribR.end(); gl.end(); shards.end();
    return t < DUR;
  }
  return api(obj, update);
}

// =====================================================================
// 3. 重力井：小黑洞＋立體吸積盤＋重力透鏡光環＋碎石被吸入，最後塌縮炸開
// =====================================================================
const DSK_VS = `varying vec2 vP; varying vec3 vW; varying vec3 vVel; varying vec3 vE; ${EYE}
void main(){ vP=position.xy; vec4 mv=modelViewMatrix*vec4(position,1.); vE=normalize(eyeOf(mv));
 vVel=normalize((modelViewMatrix*vec4(-position.y,position.x,0.,0.)).xyz); gl_Position=projectionMatrix*mv; }`;
const DSK_FS = `uniform float uT; uniform float uA; uniform float uRi; uniform float uRo; uniform float uSeed; uniform float uOct; uniform float uHot; uniform float uSpin; varying vec2 vP; varying vec3 vVel; varying vec3 vE; ${NOISE}
void main(){ float r=length(vP); if(r<uRi*.92||r>uRo) discard; float an=atan(vP.y,vP.x); float x=(r-uRi)/(uRo-uRi);
 float om=uSpin*1.6/pow(max(r,uRi)/uRi,1.5); float sw=an-uT*om+log(r)*2.2;
 float n=fbm3(vec3(cos(sw)*1.6,sin(sw)*1.6,r*14.+uSeed),uOct); float st=fbm3(vec3(cos(sw)*5.,sin(sw)*5.,r*34.+uSeed*2.),max(uOct-1.,1.));
 float dens=clamp(n*1.25+(st-.5)*.7-.12,0.,1.);
 float T=pow(clamp(1.-x,0.,1.),1.6); float dop=1.+.55*dot(vVel,vE);
 vec3 hot=mix(vec3(.7,.16,.04),mix(vec3(1.,.55,.15),vec3(1.,.95,.82),smoothstep(.55,.9,T)),smoothstep(.15,.6,T));
 vec3 dust=vec3(.26,.2,.17);
 float edge=smoothstep(uRi*.92,uRi*1.12,r)*smoothstep(1.,.65,x);
 float glow=T*dens*edge*uHot*dop;
 float occ=(dens*.75+.15)*edge*mix(.95,.6,x);
 vec3 c=hot*glow*1.6+dust*occ*(1.-T)*.6;
 float a=clamp(occ*.85+glow*.25,0.,1.)*uA; gl_FragColor=vec4(c*uA,a); }`;
// 透鏡光環（朝鏡頭的環）：盤後方被彎過來的影像＋光子環＋外圍暗影
const LEN_VS = `uniform vec3 uN; varying vec2 vP; varying float vNp; varying vec2 vND;
void main(){ vP=position.xy; vec4 mv=modelViewMatrix*vec4(0.,0.,0.,1.); float sc=length(modelViewMatrix[0].xyz); mv.xy+=position.xy*sc;
 vec3 nv=normalize(normalMatrix*uN); vND=nv.xy; vNp=length(nv.xy); gl_Position=projectionMatrix*mv; }`;
const LEN_FS = `uniform float uT; uniform float uA; uniform float uRh; uniform float uOct; uniform float uSpin; varying vec2 vP; varying float vNp; varying vec2 vND; ${NOISE}
void main(){ float r=length(vP)/uRh; if(r>4.2) discard; float an=atan(vP.y,vP.x);
 vec2 dirv=vP/max(length(vP),1e-5); float up= vNp>.02 ? abs(dot(dirv,normalize(vND))) : 1.;
 float sw=an*1.-uT*uSpin*2.5; float n=(r>1.02&&r<2.4)?fbm3(vec3(cos(sw)*1.8,sin(sw)*1.8,r*4.),uOct):0.;   // 效能：雜訊只用在彎過來的影像（r 1.02～2.4），外面那一大片暗影不算（結果一樣）
 float lens=smoothstep(1.02,1.16,r)*smoothstep(2.4,1.25,r)*(.3+.8*n)*mix(.25,1.25,pow(up,1.5));
 float ph=exp(-pow((r-1.07)/.035,2.));
 float shade=smoothstep(4.2,1.4,r)*smoothstep(.95,1.3,r);
 vec3 hot=mix(vec3(1.,.5,.15),vec3(1.,.92,.75),n);
 vec3 c=hot*lens*1.3+vec3(1.,.9,.75)*ph*1.6; float a=clamp(lens*.55+ph*.6+shade*.38,0.,1.)*uA;
 gl_FragColor=vec4(c*uA,a); }`;
const HOR_FS = `varying vec3 vN; varying vec3 vE; varying vec3 vP; uniform float uA; void main(){ gl_FragColor=vec4(0.,0.,0.,uA); }`;
const SHK_FS = `uniform float uA; uniform vec3 uC; varying vec3 vN; varying vec3 vE; varying vec3 vP;
void main(){ float ndv=abs(dot(normalize(vN),normalize(vE))); float g=pow(1.-ndv,5.); vec3 c=uC*g*1.1+vec3(1.)*pow(g,10.); float a=clamp(g*.3,0.,1.)*uA; gl_FragColor=vec4(c*uA,a); }`;

export function createGravityWell(opts = {}) {
  const mob = !!opts.mobile, DUR = opts.dur ?? 3, seed = opts.seed ?? 9, RH = 0.15, RI = 0.21, RO = 0.95;
  const T_COL = DUR - 0.62, T_BOOM = DUR - 0.36;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const disk = new THREE.Group(); obj.add(disk);
  // 盤面預設往鏡頭傾斜（正面也看得到盤的橢圓）
  disk.rotation.x = opts.tilt ?? 0.38; disk.rotation.z = opts.roll ?? -0.18;
  const R = RNG(seed);
  // 事件視界（不透明黑球，寫深度：盤的後半被它擋住）
  const horMat = pmat('HOR', { uniforms: { uA: { value: 1 } }, vertexShader: RIP_VS, fragmentShader: HOR_FS, transparent: true, depthWrite: true, depthTest: true });
  const hor = new THREE.Mesh(cgeo('hor', () => new THREE.SphereGeometry(RH, 28, 16)), horMat); hor.renderOrder = 3; obj.add(hor);
  // 透鏡光環（先畫，在黑球外圍）
  const lensMat = pmat('LEN', { uniforms: { uT: { value: 0 }, uA: { value: 0 }, uRh: { value: RH }, uOct: { value: mob ? 2 : 3 }, uSpin: { value: 1 }, uN: { value: new V3(0, 1, 0) }, uQF: QF }, vertexShader: LEN_VS, fragmentShader: LEN_FS, ...PM, depthTest: false });
  const lens = new THREE.Mesh(cgeo('lens', () => new THREE.PlaneGeometry(RH * 8.4, RH * 8.4)), lensMat); lens.renderOrder = 2; lens.frustumCulled = false; obj.add(lens);
  // 吸積盤：兩層（上下錯開＝有厚度），外層灰色塵埃旋臂
  const ringGeo = cgeo('disk' + mob, () => new THREE.RingGeometry(RI * 0.92, RO, mob ? 72 : 120, mob ? 4 : 6));
  const dmat = (sd, hot, ro, ri) => pmat('DSK', { uniforms: { uT: { value: 0 }, uA: { value: 0 }, uRi: { value: ri }, uRo: { value: ro }, uSeed: { value: sd }, uOct: { value: mob ? 2 : 3 }, uHot: { value: hot }, uSpin: { value: 1 }, uQF: QF }, vertexShader: DSK_VS, fragmentShader: DSK_FS, ...PM, depthTest: true, side: THREE.DoubleSide });
  const layers = [];
  for (const [y, sd, hot, sc] of [[-0.012, 1.3, 1, 1], [0.012, 7.7, 0.85, 1], [0, 3.3, 0.35, 1.55]]) {
    if (mob && sc > 1.2) continue;
    const m = new THREE.Mesh(ringGeo, dmat(sd, hot, RO, RI)); m.rotation.x = -Math.PI / 2; m.position.y = y; m.scale.setScalar(sc); m.renderOrder = 4; disk.add(m); layers.push(m);
    if (sc > 1.2) { m.material.uniforms.uRi.value = RI; m.material.uniforms.uRo.value = RO; }
  }
  // 碎石（被照亮的那面朝向盤心）
  const rockM = solidMat(2, 0x6a625a, 0xff8a3a); const rocks = Solids.get(rockGeo(4, mob ? 0 : 1), mob ? 9 : 18, rockM, 5); disk.add(rocks.mesh);
  const NR = rocks.max, ROCK = Array.from({ length: NR }, (_, i) => ({ per: 1.3 + R() * 0.9, off: R(), ph: R() * 6.28, r0: 0.75 + R() * 0.75, y: (R() - 0.5) * 0.25, s: 0.025 + R() * 0.035, ax: new V3(R() - 0.5, R() - 0.5, R() - 0.5).normalize(), w: 2 + R() * 6, sd: i }));
  const NP = mob ? 16 : 34, PART = Array.from({ length: NP }, () => ({ per: 0.9 + R() * 0.8, off: R(), ph: R() * 6.28, r0: 0.4 + R() * 0.9, y: (R() - 0.5) * 0.12, hot: R() }));
  const rib = Ribbons.get(mob ? 900 : 2200, { order: 6, coreW: 0.3, dark: 0x1a0d06, darkA: 0.25 }); disk.add(rib.mesh);
  const ribW = Ribbons.get(mob ? 500 : 1000, { order: 8, coreW: 0.3 }); obj.add(ribW.mesh);
  const gl = Glows.get(mob ? 40 : 80, { order: 7 }); obj.add(gl.mesh);
  const bg = Glows.get(2, { order: 1 }); obj.add(bg.mesh);
  const shell = new THREE.Mesh(cgeo('shk' + mob, () => new THREE.SphereGeometry(1, mob ? 20 : 28, mob ? 10 : 14)), pmat('SHK', { uniforms: { uA: { value: 0 }, uC: { value: new THREE.Color(0xff9a50) } }, vertexShader: RIP_VS, fragmentShader: SHK_FS, ...PM, depthTest: false })); shell.renderOrder = 9; obj.add(shell);
  const SPK = Array.from({ length: mob ? 16 : 36 }, () => { const d = new V3(R() * 2 - 1, (R() * 2 - 1) * 0.5, R() * 2 - 1).normalize(); return { d, v: 2 + R() * 2.5, l: 0.2 + R() * 0.25 }; });
  const P = [], q = new THREE.Quaternion(), pp = new V3(), nW = new V3(), X = new V3(1, 0, 0), Z = new V3(0, 0, 1), c0 = new V3();
  // 公轉位置（盤面座標，y 上）；e 0→1 從外圈螺旋落入
  const orbit = (r0, ph, e, out) => { const r = r0 * Math.pow(1 - e, 0.75) + RH * 0.9 * e; const ang = ph + (1.2 / Math.pow(Math.max(r, RH), 1.5)) * e * 0.9 + e * e * 3; return out.set(Math.cos(ang) * r, 0, -Math.sin(ang) * r); };
  function update(t) {
    const grow = easeOutBack(t / 0.45), fin = sstep(T_COL, T_BOOM, t), gone = t > T_BOOM;
    const spin = 1 + fin * 6, A = sstep(0, 0.35, t) * (gone ? 0 : 1);
    const hs = gone ? 0 : grow * (1 + 0.15 * fin);
    hor.scale.setScalar(Math.max(hs, 1e-4)); hor.visible = !gone; lens.visible = !gone; lens.scale.setScalar(Math.max(hs, 1e-4));
    disk.scale.setScalar(Math.max(1e-4, lerp(0.35, 1, sstep(0, 0.55, t)) * (1 - 0.82 * fin * fin)));
    for (const m of layers) { const u = m.material.uniforms; u.uT.value = t; u.uA.value = A; u.uSpin.value = spin; u.uHot.value = (m.scale.x > 1.2 ? 0.35 : 1) * (1 + fin * 1.5); m.visible = A > 0; }   // 效能：盤面透明度 0（塌縮炸開之後的 0.36 秒）就不畫（每個像素兩個 fbm）
    nW.set(0, 1, 0).applyEuler(disk.rotation); lensMat.uniforms.uN.value.copy(nW); lensMat.uniforms.uT.value = t; lensMat.uniforms.uA.value = A; lensMat.uniforms.uSpin.value = spin;
    rib.begin(); gl.begin(); rocks.begin(); ribW.begin(); bg.begin();
    if (!gone) {
      // 碎石：週期性從外面螺旋被吸進去，越靠近越拉長、變小，最後消失
      for (const s of ROCK) {
        const cyc = (t / s.per + s.off), k = Math.floor(cyc), e0 = cyc - k; const rr = RNG(seed, s.sd, k);
        const r0 = s.r0 * (0.85 + rr() * 0.3), ph = s.ph + rr() * 6.28; let e = Math.min(1, e0 * (1 + fin * 2));
        if (t < 0.25 && e0 > t / s.per + 0.02) continue;
        orbit(r0, ph, e, pp); pp.y = s.y * (1 - e) * 0.8;
        const sz = s.s * sstep(0, 0.12, e0) * (1 - sstep(0.75, 0.97, e)) * (1.1 - e * 0.4); if (sz <= 0.001) continue;
        q.setFromAxisAngle(s.ax, t * s.w); const str = 1 + sstep(0.5, 0.95, e) * 2.2; rocks.add(pp, q, sz * str, sz, sz);
        // 被吸入時拖出的塵埃細線
        if (e > 0.35) { P.length = 0; for (let j = 0; j < 6; j++) { orbit(r0, ph, Math.max(0, e - j * 0.03), _v); P.push(_v.x, pp.y, _v.z); } rib.color(1, 0.55, 0.22, 0.4); rib.line(P, sz * 0.5, sz * 0.15, 1.4 * sstep(0.35, 0.7, e), 0); }
      }
      // 發光微粒：沿著軌道的弧形短線
      for (const s of PART) {
        const cyc = (t / s.per + s.off), k = Math.floor(cyc), e = cyc - k; const rr = RNG(seed + 1, k, s.ph * 100);
        if (t < 0.25 && e > t / s.per + 0.02) continue;
        const r0 = s.r0 * (0.8 + rr() * 0.4), ph = s.ph + rr() * 6.28; P.length = 0;
        for (let j = 0; j < 4; j++) { orbit(r0, ph, Math.max(0, e - j * 0.018), _v); P.push(_v.x, s.y * (1 - e), _v.z); }
        const b = sstep(0, 0.15, e) * (1 - sstep(0.85, 1, e)) * (1 + fin);
        const hc = s.hot; rib.color(1, lerp(0.42, 0.75, hc), lerp(0.12, 0.4, hc), 0.4); rib.line(P, 0.004, 0.0015, (0.6 + 0.8 * hc) * b, 0);
      }
      // 盤緣兩圈極細的亮線（在盤面上，強調立體橢圓）
      rib.color(1, 0.7, 0.35, 0.3); rib.ring(c0, X, Z, RI * 1.05, mob ? 48 : 80, 0.004, 1.3 * A * (1 + fin));
      bg.add(0, 0, 0, RH * 6, 1, 0.55, 0.2, 0.16 * A, 0, 0);
    }
    // 塌縮瞬間：閃光＋盤面衝擊環＋垂直環＋外擴光殼＋火花
    if (t > T_BOOM - 0.05) {
      const e = clamp((t - T_BOOM) / (DUR - T_BOOM), 0, 1), f = Math.exp(-(t - T_BOOM) * 9) * sstep(T_BOOM - 0.05, T_BOOM, t);
      gl.add(0, 0, 0, 0.5 + e * 0.6, 1, 0.7, 0.4, 0.7 * f + 0.08 * (1 - e), 1.6 * f, 0);
      const rr = 0.1 + 1.6 * (1 - Math.pow(1 - e, 2.5));
      rib.color(1, 0.65, 0.3, 0.5); rib.ring(c0, X, Z, rr, mob ? 48 : 96, 0.03 * (1 - e) + 0.004, 1.8 * (1 - e));
      rib.color(1, 0.85, 0.6, 0.3); rib.ring(c0, X, Z, rr * 0.8, mob ? 40 : 80, 0.008, 1.5 * (1 - e));
      shell.visible = true; shell.scale.setScalar(0.1 + 1.0 * (1 - Math.pow(1 - e, 2))); shell.material.uniforms.uA.value = (1 - e) * sstep(0, 0.1, e);
      for (const s of SPK) {
        const tt = t - T_BOOM; if (tt < 0 || tt > s.l) continue; const k = 1 - tt / s.l, d = s.v * (1 - Math.exp(-tt * 5)) / 5;
        _v.copy(s.d).multiplyScalar(d).applyEuler(disk.rotation); _w.copy(s.d).applyEuler(disk.rotation);
        ribW.color(1, 0.7, 0.35, 0.5); ribW.line([_v.x, _v.y, _v.z, _v.x - _w.x * 0.12 * k, _v.y - _w.y * 0.12 * k, _v.z - _w.z * 0.12 * k], 0.008, 0.003, 2 * k, 0.2);
      }
    } else shell.visible = false;
    rib.end(); gl.end(); rocks.end(); ribW.end(); bg.end();
    return t < DUR;
  }
  return api(obj, update);
}

// =====================================================================
// 4. 六七衝鋒：發光金色立體「67」衝向前方（速度線＋金色粒子＋殘影）
// =====================================================================
const GOLD_VS = `varying vec3 vN; varying vec3 vE; varying vec3 vP; ${EYE}
void main(){ vP=position; vN=normalize(normalMatrix*normal); vec4 mv=modelViewMatrix*vec4(position,1.); vE=eyeOf(mv); gl_Position=projectionMatrix*mv; }`;
const GOLD_FS = `uniform float uA; uniform float uGlow; uniform float uSheen; uniform float uGhost; varying vec3 vN; varying vec3 vE; varying vec3 vP;
vec3 env(vec3 r){ float y=r.y; vec3 c=mix(vec3(.18,.1,.03),vec3(.95,.82,.55),smoothstep(-.35,.7,y)); c*=1.-.55*exp(-y*y*40.);
 c+=vec3(1.)*1.6*smoothstep(.22,.05,length(r.xy-vec2(.5,.55))); c+=vec3(1.,.9,.7)*.9*smoothstep(.12,.02,abs(r.x+.6))*smoothstep(.6,.3,abs(r.y-.1)); return c; }
void main(){ vec3 N=normalize(vN),E=normalize(vE); float ndv=clamp(dot(N,E),0.,1.); vec3 R=reflect(-E,N); float fr=pow(1.-ndv,3.);
 vec3 gold=vec3(1.,.7,.2); vec3 c=env(R)*gold*mix(.85,1.15,fr)+vec3(.16,.08,0.); c*=.8+.35*smoothstep(-.6,.6,vP.y+vP.x*.3);
 float sh=smoothstep(.07,0.,abs(fract((vP.x+vP.y)*.6-uSheen)-.5)); c+=vec3(1.,.95,.8)*sh*1.2;
 c+=vec3(1.,.6,.12)*fr*uGlow*1.5;
 if(uGhost>0.){ float g=pow(1.-ndv,1.5)*.9+.15; gl_FragColor=vec4(vec3(1.,.7,.2)*g*uGhost,g*uGhost*.25); return; }
 gl_FragColor=vec4(c*uA,uA); }`;
function digitShapes(mob) {
  const S = [];
  // 7
  const s7 = new THREE.Shape(); s7.moveTo(-0.30, 0.50); s7.lineTo(0.33, 0.50); s7.lineTo(0.33, 0.39); s7.quadraticCurveTo(0.08, 0.02, -0.02, -0.50); s7.lineTo(-0.19, -0.50); s7.quadraticCurveTo(-0.08, 0.02, 0.15, 0.36); s7.lineTo(-0.30, 0.36); s7.lineTo(-0.30, 0.50);
  // 6：下方圓環＋上方彎勾
  const ring = new THREE.Shape(); ring.absarc(0, -0.2, 0.3, 0, Math.PI * 2, false); const hole = new THREE.Path(); hole.absarc(0, -0.2, 0.15, 0, Math.PI * 2, true); ring.holes.push(hole);
  const arm = new THREE.Shape(); arm.moveTo(0.27, 0.5); arm.quadraticCurveTo(-0.33, 0.44, -0.30, -0.2); arm.lineTo(-0.15, -0.2); arm.quadraticCurveTo(-0.15, 0.31, 0.22, 0.36); arm.lineTo(0.27, 0.5);
  return { six: [ring, arm], seven: [s7] };
}
export function createSixSeven(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 67, DUR = opts.dur ?? 1.9, speed = opts.dist ?? 4.5, selfMove = opts.selfMove ?? true;
  const dir = (opts.dir ? opts.dir.clone() : new V3(0, 0, -1)).normalize(), face = (opts.face ? opts.face.clone() : new V3(0, 0, 1)).normalize();
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const mover = new THREE.Group(); obj.add(mover);
  const orient = new THREE.Group(); mover.add(orient); orient.quaternion.setFromUnitVectors(new V3(0, 0, 1), face);
  const R = RNG(seed);
  const { six, seven } = digitShapes(mob);
  const ex = { depth: 0.14, bevelEnabled: true, bevelThickness: 0.045, bevelSize: 0.032, bevelSegments: mob ? 1 : 2, curveSegments: mob ? 7 : 12 };
  // 效能：立體字的擠出幾何只建一次；材質回收重用（殘影用的是另一種混色設定 → 另一個池子）
  const g6 = cgeo('six' + mob, () => { const g = new THREE.ExtrudeGeometry(six, ex); g.translate(0, 0, -0.07); return g; }), g7 = cgeo('seven' + mob, () => { const g = new THREE.ExtrudeGeometry(seven, ex); g.translate(0, 0, -0.07); return g; });
  const gm = (ghost) => { const p = { uniforms: { uA: { value: 1 }, uGlow: { value: 0.5 }, uSheen: { value: 0 }, uGhost: { value: 0 } }, vertexShader: GOLD_VS, fragmentShader: GOLD_FS, transparent: true, depthWrite: true, depthTest: true };
    return ghost ? pmat('GOLDG', { ...p, ...PM, depthWrite: false }) : pmat('GOLD', p); };
  const mat = gm();
  const S = 0.5; // 字高
  const d6 = new THREE.Mesh(g6, mat), d7 = new THREE.Mesh(g7, mat);
  const p6 = new THREE.Group(), p7 = new THREE.Group(); p6.add(d6); p7.add(d7); d6.scale.setScalar(S); d7.scale.setScalar(S);
  p6.position.x = -0.19; p7.position.x = 0.19; d6.renderOrder = d7.renderOrder = 6; orient.add(p6, p7);
  // 殘影（同樣的幾何，加亮半透明，落後在路徑上）
  const ghosts = [0.06, 0.12].map((lag, i) => {
    const gmm = gm(true); gmm.uniforms.uGhost.value = 0.6 - i * 0.25;
    const g = new THREE.Group(), go = new THREE.Group(); go.quaternion.copy(orient.quaternion); g.add(go);
    const a = new THREE.Mesh(g6, gmm), b = new THREE.Mesh(g7, gmm); a.scale.setScalar(S); b.scale.setScalar(S); a.position.x = -0.19; b.position.x = 0.19; a.renderOrder = b.renderOrder = 4; go.add(a, b); obj.add(g);
    return { g, go, a, b, lag, m: gmm };
  });
  const rib = Ribbons.get(mob ? 500 : 1100, { order: 3, coreW: 0.3, dark: 0x2a1600, darkA: 0.35 }); obj.add(rib.mesh);
  const gl = Glows.get(mob ? 50 : 110, { order: 7 }); obj.add(gl.mesh);
  const halo = Glows.get(2, { order: 2 }); mover.add(halo.mesh);
  const q = frameQuat(dir), X = new V3(1, 0, 0).applyQuaternion(q), Y = new V3(0, 1, 0).applyQuaternion(q);
  const LINES = Array.from({ length: mob ? 10 : 20 }, () => ({ a: R() * 6.28, r: 0.22 + R() * 0.38, l: 0.35 + R() * 0.7, sp: 0.6 + R() * 0.8, ph: R() }));
  const PARTS = Array.from({ length: mob ? 24 : 60 }, (_, i) => ({ t0: 0.62 + i / (mob ? 24 : 60) * (DUR - 0.8), a: R() * 6.28, r: R() * 0.25, v: new V3(R() - 0.5, R() - 0.5, R() - 0.5).multiplyScalar(0.5), s: 0.02 + R() * 0.03, star: R() < 0.35, l: 0.3 + R() * 0.4 }));
  const POP = Array.from({ length: mob ? 6 : 10 }, (_, i) => ({ a: i / (mob ? 6 : 10) * 6.28 + R() * 0.4, v: 0.5 + R() * 0.4, s: 0.03 + R() * 0.03 }));
  const T_GO = 0.62;
  const posAt = (t) => { if (t <= T_GO) return 0; const e = clamp((t - T_GO) / (DUR - T_GO), 0, 1); return speed * (0.35 * e + 0.65 * e * e) - 0.12 * Math.sin(Math.min(1, (t - T_GO) / 0.15) * Math.PI) * 0; };
  const wind = (t) => t < T_GO ? -0.1 * sstep(0.35, T_GO, t) : -0.1 * (1 - sstep(T_GO, T_GO + 0.08, t));
  const hp = new V3(), P = [], lean = new THREE.Quaternion(), leanAx = new V3();
  function update(t, dt, state = {}) {
    const pop = easeOutBack(t / 0.3), fade = 1 - sstep(DUR - 0.25, DUR, t);
    const dist = posAt(t) + wind(t); hp.copy(dir).multiplyScalar(selfMove ? dist : 0); mover.position.copy(hp);
    // 彩蛋動作：出場彈跳＋「6、7」交替上下掂（像兩手秤重的梗），衝出去時往前傾、沿前進方向拉長
    const bob = t < T_GO ? Math.sin(t * 22) * 0.07 * sstep(0.15, 0.3, t) * (1 - sstep(0.5, T_GO, t)) : 0;
    p6.position.y = bob; p7.position.y = -bob; p6.rotation.z = bob * 1.2; p7.rotation.z = -bob * 1.2;
    const spd = t > T_GO ? sstep(T_GO, T_GO + 0.15, t) : 0;
    leanAx.crossVectors(UP, dir); if (leanAx.lengthSq() < 1e-4) leanAx.set(1, 0, 0); leanAx.normalize();
    lean.setFromAxisAngle(leanAx, 0.28 * spd - 0.15 * sstep(0.35, T_GO, t) * (1 - spd) + Math.sin(t * 14) * 0.04 * spd);
    mover.quaternion.copy(lean); mover.scale.setScalar(Math.max(1e-4, pop * fade + (1 - fade) * 0.001));
    orient.scale.set(1 + 0.06 * Math.sin(t * 30) * spd, 1 - 0.05 * Math.sin(t * 30) * spd, 1);
    mat.uniforms.uSheen.value = t * 1.6; mat.uniforms.uGlow.value = 0.6 + 0.5 * spd + 0.4 * Math.exp(-t * 6);
    for (const g of ghosts) {
      const d2 = posAt(t - g.lag) + wind(t - g.lag); g.g.position.copy(dir).multiplyScalar(selfMove ? d2 : -(dist - d2)); g.g.quaternion.copy(lean); g.g.scale.setScalar(mover.scale.x);
      g.g.visible = spd > 0.05; g.m.uniforms.uGhost.value = (0.6 - ghosts.indexOf(g) * 0.25) * spd * fade;
    }
    rib.begin(); gl.begin(); halo.begin();
    halo.add(0, 0, 0, 0.55, 1, 0.5, 0.08, 0.1 * pop * fade, 0, 0);
    // 出場閃星
    for (const s of POP) {
      const e = clamp(t / 0.45, 0, 1); if (e >= 1) continue; const r = 0.15 + s.v * (1 - Math.pow(1 - e, 3)) * 0.8;
      _v.set(Math.cos(s.a) * r, Math.sin(s.a) * r, 0).applyQuaternion(orient.quaternion).add(hp);
      gl.addV(_v, s.s * 3 * (1 - e), 1, 0.85, 0.4, 0.9 * (1 - e), 1.3, 1);
    }
    // 速度線：圍在字的周圍、平行於前進方向，往後滑
    if (spd > 0) for (const L of LINES) {
      const sl = ((t * L.sp * 3 + L.ph) % 1); const off = 0.1 + sl * 0.6, len = L.l * spd;
      const ox = Math.cos(L.a) * L.r, oy = Math.sin(L.a) * L.r * 0.8;
      const sx = hp.x + X.x * ox + Y.x * oy - dir.x * off, sy = hp.y + X.y * ox + Y.y * oy - dir.y * off, sz = hp.z + X.z * ox + Y.z * oy - dir.z * off;
      rib.color(1, 0.88, 0.55, 0.45); rib.line([sx, sy, sz, sx - dir.x * len * 0.5, sy - dir.y * len * 0.5, sz - dir.z * len * 0.5, sx - dir.x * len, sy - dir.y * len, sz - dir.z * len], 0, 0, 0, 0, (u) => wb(0.007 * (1 - u * 0.6), 1.4 * Math.sin(Math.PI * Math.min(1, sl * 1.2)) * (1 - u) * fade));
    }
    // 起跑衝擊環（垂直於前進方向）
    if (t > T_GO && t < T_GO + 0.4) { const e = (t - T_GO) / 0.4, c = _w.copy(dir).multiplyScalar(selfMove ? posAt(T_GO + 0.02) : -(dist - posAt(T_GO + 0.02))); rib.color(1, 0.8, 0.4, 0.5); rib.ring(c, X, Y, 0.3 + e * 0.6, mob ? 36 : 64, 0.012 * (1 - e) + 0.003, 1.5 * (1 - e)); }
    // 金色粒子＋閃星：從字的後方灑出，留在路徑上
    for (const p of PARTS) {
      const age = t - p.t0; if (age < 0 || age > p.l) continue; const k = 1 - age / p.l;
      const base = posAt(p.t0) + wind(p.t0); const rel = selfMove ? base : base - dist;
      const ox = Math.cos(p.a) * p.r, oy = Math.sin(p.a) * p.r * 0.8;
      _v.copy(dir).multiplyScalar(rel - 0.1).addScaledVector(X, ox).addScaledVector(Y, oy).addScaledVector(p.v, age).addScaledVector(Y, -0.3 * age * age);
      if (p.star) gl.addV(_v, p.s * 2.4 * k, 1, 0.8, 0.3, 0.85 * k * fade, 1.2, 1); else gl.addV(_v, p.s * k, 1, 0.68, 0.18, 0.75 * k * fade, 0.9, 0);
    }
    rib.end(); gl.end(); halo.end();
    return t < DUR;
  }
  return api(obj, update);
}

// =====================================================================
// 5. 劍氣：新月形橫劈／細長突刺（5 元素）
// =====================================================================
const EL_COL = [
  { edge: [1, 0.86, 0.55], main: [1, 0.45, 0.1], deep: [0.55, 0.08, 0.02], dark: 0x2a0800 },   // 火
  { edge: [0.82, 0.97, 1], main: [0.36, 0.82, 1], deep: [0.1, 0.38, 0.72], dark: 0x06182c },   // 冰（偏青藍）
  { edge: [0.9, 0.8, 1], main: [0.66, 0.38, 1], deep: [0.34, 0.1, 0.75], dark: 0x16062c },      // 雷（偏紫）
  { edge: [0.95, 1, 0.97], main: [0.55, 0.95, 0.8], deep: [0.2, 0.55, 0.5], dark: 0x08241c },   // 風
  { edge: [1, 0.9, 0.62], main: [0.9, 0.62, 0.28], deep: [0.4, 0.27, 0.14], dark: 0x1c1208 },   // 土
];
// 劍氣片的 shader：vU.x＝沿刃（-1..1）、vU.y＝0 刃緣 →1 刃背 →(1..2) 拖尾；vQ＝雜訊座標（3D，避免接縫）
const SW_VS = `attribute vec2 aU; attribute vec3 aQ; varying vec2 vU; varying vec3 vQ; varying vec3 vN; varying vec3 vE; ${EYE}
void main(){ vU=aU; vQ=aQ; vN=normalMatrix*normal; vec4 mv=modelViewMatrix*vec4(position,1.); vE=eyeOf(mv); gl_Position=projectionMatrix*mv; }`;
const SW_FS = `uniform float uT; uniform float uA; uniform float uOct; uniform vec3 uE; uniform vec3 uM; uniform vec3 uD; uniform float uTrail; uniform float uHit; varying vec2 vU; varying vec3 vQ; varying vec3 vN; varying vec3 vE; ${NOISE}
void main(){ float s=vU.x, t=vU.y; float as=abs(s); float ndv=abs(dot(normalize(vN),normalize(vE)));
 vec3 q=vQ+vec3(0.,0.,-uT*3.2);
 float n=fbm3(q*vec3(1.,1.,1.),uOct); float rd=1.-abs(n*2.-1.);
 float tip=1.-smoothstep(.55,1.,as);
 float edge=exp(-t*9.)*(t<1.?1.:0.);
 float blade=(1.-smoothstep(.55,1.05,t))*tip;
 float tt=clamp((t-1.)/max(uTrail,1e-3),0.,1.); float trail=step(1.,t)*pow(1.-tt,1.3)*pow(1.-as,.8);
 vec3 c=vec3(0.); float a=0.;
#if EL==0
 float lick=pow(rd,3.)*(.5+.9*n); float fl=blade*(.55+.6*n)+trail*(lick*1.5+n*n*.35);
 vec3 col=mix(uM*.8,mix(uM,uE,smoothstep(.5,1.,fl+edge)),smoothstep(.05,.4,fl+edge*.6));
 c=col*(fl*1.35+edge*1.4); a=clamp(fl*fl*1.1+fl*.25+edge*.9,0.,1.);
#elif EL==1
 float streak=trail>0.?pow(vn(vec3(vQ.x*16.,vQ.y*1.3-uT*2.,2.)),4.)*1.8:0.;   // 效能：霜紋只出現在拖尾（下面都乘 trail）→ 刃的部分不算這層雜訊（結果一樣）
 vec3 cq=floor(vQ*vec3(70.,34.,1.)); float hs=h3(cq+3.);
 float spk=step(.975,hs)*pow(.5+.5*sin(uT*18.+hs*60.),3.)*trail;
 float fl=blade*(.7+.4*n)+trail*(n*.5+streak*.55);
 vec3 col=mix(uM*.8,mix(uM,uE,smoothstep(.5,1.,fl+edge)),smoothstep(.05,.5,fl+edge*.6));
 c=col*(fl*1.1+edge*1.5)+vec3(.92,.98,1.)*(streak*trail*.3+spk*2.); a=clamp(fl*.78+edge*.9+spk*.6,0.,1.);
#elif EL==2
 float fil=pow(rd,18.)*1.8; float fl=blade*(.5+.5*n)+trail*(n*.35+fil*1.3);
 vec3 col=mix(uD,mix(uM,uE,smoothstep(.5,1.,fl+edge)),smoothstep(.1,.5,fl+edge*.6));
 c=col*(fl*1.3+edge*1.6)+vec3(.9,.85,1.)*fil*(blade+trail)*.7; a=clamp(fl*.7+edge*.9,0.,1.);
#elif EL==3
 float sl=pow(.5+.5*sin(vQ.x*26.+n*7.),14.); float fl=blade*(.55+.45*n)+trail*(sl*.9+n*.25);
 vec3 col=mix(uD,mix(uM,uE,smoothstep(.5,1.,fl+edge)),smoothstep(.1,.5,fl+edge*.6));
 c=col*(fl*1.05+edge*1.4); a=clamp(fl*.75+edge*.9,0.,1.);
#else
 float sand=trail>0.?pow(vn(vec3(vQ.x*22.,vQ.y*2.-uT*3.,7.)),3.)*1.5:0.;   // 效能：砂紋只出現在拖尾 → 刃的部分不算（結果一樣）
 float speck=step(.94,h3(floor(vQ*vec3(80.,40.,9.))+5.))*trail;
 float fl=blade*(.6+.5*n)+trail*(n*.4+sand*.6);
 vec3 col=mix(uD,mix(uM,uE,smoothstep(.55,1.,fl+edge)),smoothstep(.1,.5,fl+edge*.6));
 c=col*(fl*1.15+edge*1.3)*(1.-speck*.7); a=clamp(fl*.85+edge*.9+speck*.45,0.,1.);
#endif
 float vis=mix(.55,1.,smoothstep(0.,.35,ndv));
 a*=uA*vis; c*=uA*vis; gl_FragColor=vec4(c,a); }`;
// 新月劍氣幾何（本地：+z 前進、+x 橫向、+y 上）
function crescentGeo(mob, o) {
  const NS = mob ? 26 : 44, NT1 = mob ? 4 : 6, NT2 = mob ? 6 : 10, A = o.A, Rr = o.R, W0 = o.W, Lt = o.Lt, rise = o.rise, H = o.H;
  const pos = [], nrm = [], au = [], aq = [], idx = [];
  const C = (s) => { const a = s * A; return [Math.sin(a) * Rr, rise * (1 - Math.cos(a)) / (1 - Math.cos(A)), Math.cos(a) * Rr - Rr]; };
  const Nr = (s) => { const a = s * A; return [Math.sin(a), 0, Math.cos(a)]; };
  // 片 A：新月（刃）＋往後的拖尾
  const rows = NT1 + NT2 + 1;
  for (let i = 0; i < NS; i++) {
    const s = i / (NS - 1) * 2 - 1, c = C(s), n = Nr(s), w = W0 * Math.pow(Math.max(0, 1 - s * s), 0.6);
    for (let j = 0; j < rows; j++) {
      let t, p;
      if (j <= NT1) { t = j / NT1; p = [c[0] - n[0] * w * t, c[1], c[2] - n[2] * w * t]; }
      else { const u = (j - NT1) / NT2; t = 1 + u * o.trailU; const back = Lt * u * Math.pow(Math.max(0, 1 - s * s), 0.5); p = [c[0] - n[0] * w, c[1] + 0.03 * u * u, c[2] - n[2] * w - back]; }
      pos.push(...p); nrm.push(0, 1, 0); au.push(s, t); aq.push(s * 2.4, (j <= NT1 ? t * 0.35 : 0.35 + (t - 1) * 1.2), s * 0.7);
    }
  }
  for (let i = 0; i < NS - 1; i++) for (let j = 0; j < rows - 1; j++) { const a = i * rows + j, b = a + rows; idx.push(a, b, a + 1, a + 1, b, b + 1); }
  // 片 B：沿刃緣的直立鰭（讓平視時也有厚度）
  const base = pos.length / 3, NV = 4;
  for (let i = 0; i < NS; i++) {
    const s = i / (NS - 1) * 2 - 1, c = C(s), n = Nr(s), w = W0 * Math.pow(Math.max(0, 1 - s * s), 0.6), h = H * Math.pow(Math.max(0, 1 - s * s), 0.8);
    for (let j = 0; j <= NV; j++) { const v = j / NV * 2 - 1; const back = w * 0.55 * Math.abs(v); pos.push(c[0] - n[0] * (w * 0.12 + back), c[1] + h * v, c[2] - n[2] * (w * 0.12 + back)); nrm.push(n[0], 0, n[2]); au.push(s, Math.abs(v) * 0.8); aq.push(s * 2.4, v * 0.3 + 5, s * 0.7); }
  }
  for (let i = 0; i < NS - 1; i++) for (let j = 0; j < NV; j++) { const a = base + i * (NV + 1) + j, b = a + NV + 1; idx.push(a, b, a + 1, a + 1, b, b + 1); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
  g.setAttribute('aU', new THREE.Float32BufferAttribute(au, 2)); g.setAttribute('aQ', new THREE.Float32BufferAttribute(aq, 3)); g.setIndex(idx);
  return { geo: g, C, Nr };
}
// 突刺：紡錘（刃）＋往後張開的尾流錐
function thrustGeo(mob, o) {
  const NA = mob ? 10 : 16, NL = mob ? 10 : 18, NW = mob ? 8 : 12;
  const pos = [], nrm = [], au = [], aq = [], idx = [];
  const add = (zf, rf, n, uf) => {
    const b = pos.length / 3;
    for (let j = 0; j < n; j++) {
      const v = j / (n - 1), z = zf(v), r = rf(v);
      for (let i = 0; i <= NA; i++) { const a = i / NA * 6.2832; pos.push(Math.cos(a) * r, Math.sin(a) * r, z); nrm.push(Math.cos(a), Math.sin(a), 0); au.push(Math.cos(a) * 0.3, uf(v)); aq.push(Math.cos(a) * 0.8, Math.sin(a) * 0.8, -z * 3.5); }
    }
    for (let j = 0; j < n - 1; j++) for (let i = 0; i < NA; i++) { const a = b + j * (NA + 1) + i, c = a + NA + 1; idx.push(a, c, a + 1, a + 1, c, c + 1); }
  };
  // 刃：v 0＝尖端 → 1＝尾端
  add(v => o.tip - v * o.len, v => o.r * Math.pow(Math.sin(Math.min(1, v * 1.25) * Math.PI * 0.5), 0.8) * (1 - 0.65 * sstep(0.5, 1, v)), NL, v => v < 0.12 ? (1 - v / 0.12) * 0.0 + v * 2 : 0.25 + v * 0.65);
  // 尾流：從刃身往後張開
  add(v => o.tip - o.len * 0.35 - v * o.wake, v => o.r * (0.9 + v * 2.2), NW, v => 1 + v * o.trailU);
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
  g.setAttribute('aU', new THREE.Float32BufferAttribute(au, 2)); g.setAttribute('aQ', new THREE.Float32BufferAttribute(aq, 3)); g.setIndex(idx);
  return g;
}
// 命中爆炸：各元素模組（非 classic 版的 fire／ice／thunder／wind／earth）的 createExplosion；還沒載好時用內建的小爆光
// 效能：以前這個模組一載入就把五個元素模組全部抓下來（約 330 KB），但主程式的劍氣不會「命中」（沒有傳 hitAt／state.hit、也不呼叫 hit()），
//   預設的 classic 風格下這五個檔根本用不到 → 改成真的需要時才載：
//   ① 建立劍氣時有給 hitAt（事先知道會命中）→ 當下就開始載那個元素的模組；② 命中的那一刻（state.hit／hit()）還沒載 → 這時才載；
//   載好之前照舊用內建的小爆光，載好的那一格換成模組的爆炸（跟以前「模組還沒載好」時的行為一樣）。
//   要保證第一下命中就是完整的爆炸：先 await preloadSwordHits()（全部）或 preloadSwordHits(el)（單一元素）
const HIT_MODS = ['./fire.js', './ice.js', './thunder.js', './wind.js', './earth.js'];
const HIT = [], _hitL = [];
function loadHit(i) { return _hitL[i] || (_hitL[i] = import(new URL(HIT_MODS[i], import.meta.url).href).then(M => { HIT[i] = M.createExplosion; }).catch(() => { HIT[i] = null; })); }
let _hitP = null;
export function preloadSwordHits(el) {
  if (typeof el === 'number') return loadHit(clamp(el | 0, 0, 4));
  if (!_hitP) _hitP = Promise.all(HIT_MODS.map((m, i) => loadHit(i)));
  return _hitP;
}

const CRES = [null, null];
export function createSwordWave(el = 0, thrust = false, opts = {}) {
  if (typeof el === 'object') { opts = el; el = opts.el ?? 0; thrust = !!opts.thrust; }
  el = clamp(el | 0, 0, 4);
  const mob = !!opts.mobile, seed = opts.seed ?? (17 + el * 7 + (thrust ? 3 : 0)), selfMove = opts.selfMove ?? true;
  const speed = opts.speed ?? (thrust ? 9 : 6.5), LIFE = opts.life ?? (thrust ? 0.5 : 0.65), hitAt = opts.hitAt ?? null;
  const dir = (opts.dir ? opts.dir.clone() : new V3(0, 0, -1)).normalize();
  const K = EL_COL[el];
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const head = new THREE.Group(); obj.add(head);
  const loc = new THREE.Group(); head.add(loc); loc.quaternion.copy(frameQuat(dir));
  const roll = new THREE.Group(); loc.add(roll); roll.rotation.z = opts.roll ?? (thrust ? 0 : 0.32);
  const R = RNG(seed);
  if (hitAt !== null) loadHit(el);   // 效能：事先知道會命中才載那個元素的爆炸模組（見 preloadSwordHits 上面的說明）
  const mat = pmat('SW' + el, { defines: { EL: el }, uniforms: { uT: { value: 0 }, uA: { value: 1 }, uOct: { value: mob ? 2 : 3 }, uE: { value: new THREE.Vector3(...K.edge) }, uM: { value: new THREE.Vector3(...K.main) }, uD: { value: new THREE.Vector3(...K.deep) }, uTrail: { value: 1 }, uHit: { value: 0 }, uQF: QFS }, vertexShader: SW_VS, fragmentShader: SW_FS, ...PM, depthTest: false, side: THREE.DoubleSide });
  let blade, edgeP = [];
  const CR = { A: 1.12, R: 0.66, W: 0.21, Lt: 0.6, rise: 0.12, H: 0.12, trailU: 1 };   // 刃緣中點＝C(0)＝原點（主程式放的位置就是刃緣中點）
  const TH = { tip: 0.3, len: 0.9, r: 0.09, wake: 0.85, trailU: 1 };
  if (!thrust) {
    const cg = CRES[mob ? 1 : 0] || (CRES[mob ? 1 : 0] = crescentGeo(mob, CR)); cg.geo.userData.fxKeep = true; blade = new THREE.Mesh(cg.geo, mat);   // 效能：新月片只建一次（共用、不釋放）
    const n = mob ? 20 : 36; for (let i = 0; i < n; i++) { const s = i / (n - 1) * 2 - 1; edgeP.push(...cg.C(s)); }
  } else {
    blade = new THREE.Mesh(cgeo('thrust' + mob, () => thrustGeo(mob, TH)), mat);
    edgeP = [0, 0, TH.tip, 0, 0, TH.tip - TH.len * 0.8];
  }
  blade.renderOrder = 5; roll.add(blade); const EPJ = edgeP.slice();
  // 刃緣亮線（本地座標；跟著劍氣走）
  const ribL = Ribbons.get(mob ? 400 : 800, { order: 7, coreW: 0.35, dark: K.dark, darkA: 0.6 }); roll.add(ribL.mesh);
  // 世界（obj）座標的元素拖尾：留在路徑上
  const ribW = Ribbons.get(mob ? 1100 : 2400, { order: 6, coreW: 0.3, dark: K.dark, darkA: 0.6 }); obj.add(ribW.mesh);
  const gl = Glows.get(mob ? 50 : 110, { order: 8 }); obj.add(gl.mesh);
  const pf = Puffs.get(mob ? 10 : 22, { mobile: mob, order: 3 }); obj.add(pf.mesh);
  let sol = null, solM = null;
  if (el === 1) { solM = solidMat(1, 0x8cc8ff); sol = Solids.get(shardGeo(seed), mob ? 14 : 28, solM, 6); obj.add(sol.mesh); }
  if (el === 4) { solM = solidMat(0, 0xb89068, 0x000000); sol = Solids.get(rockGeo(seed, 0), mob ? 12 : 24, solM, 6); obj.add(sol.mesh); }
  const NATT = sol ? (thrust ? (mob ? 3 : 5) : (mob ? 6 : el === 4 ? 7 : 13)) : 0;
  const ATT = Array.from({ length: NATT }, (_, i) => ({ s: thrust ? i / Math.max(1, NATT - 1) * 2 - 1 : (i / (NATT - 1) * 2 - 1) * 0.82, b: 0.8 + R() * 0.3, sz: 0.6 + R() * 0.6, ax: new V3(R() - 0.5, R() - 0.5, R() - 0.5).normalize(), w: (R() - 0.5) * 8, tilt: (R() - 0.5) * 0.8 }));
  const UPV = new V3(0, 1, 0), dv = new V3();
  const ts = thrust ? 0.75 : 1; // 突刺較小
  // 拖尾粒子：在刃上某處生成，留在原地飄散
  const NPART = Math.round((mob ? 22 : 50) * (thrust ? 0.6 : 1));
  const PARTS = Array.from({ length: NPART }, (_, i) => ({ t0: 0.05 + i / NPART * LIFE * 0.87,   // 0.05 秒後才開始留（出手點不留一團）
    s: R() * 2 - 1, v: new V3(R() - 0.5, R() - 0.5, R() - 0.5), l: 0.25 + R() * 0.35, sz: R(), rot: R() * 6, ax: new V3(R() - 0.5, R() - 0.5, R() - 0.5).normalize(), w: 4 + R() * 10 }));
  const NSTR = el === 3 ? (mob ? 5 : 9) : el === 2 ? (mob ? 4 : 7) : 0;
  const STR = Array.from({ length: NSTR }, () => ({ s: (R() * 2 - 1) * 0.9, off: R() * 0.04, ph: R() * 6.28, amp: 0.03 + R() * 0.06 }));
  const P = [], hp = new V3(), wq = new THREE.Quaternion(), lp = new V3(), Xw = new V3(), Yw = new V3(), Fw = new V3();
  let hitT = hitAt, boom = null, boomT = 0, hitPos = new V3();
  const headAt = (tt) => selfMove ? Math.min(tt, hitT ?? 1e9) * speed : 0;
  // 刃上的點（本地 → obj 座標）：s∈[-1,1]，在時間 tt 時的位置
  const bladePt = (s, back, out, tt) => {
    if (!thrust) { const a = s * CR.A, w = CR.W * Math.pow(Math.max(0, 1 - s * s), 0.6); out.set(Math.sin(a) * (CR.R - w * back), CR.rise * (1 - Math.cos(a)) / (1 - Math.cos(CR.A)), Math.cos(a) * (CR.R - w * back) - CR.R); }
    else { out.set(Math.cos(s * 3.14) * TH.r * 1.2, Math.sin(s * 3.14) * TH.r * 1.2, TH.tip - TH.len * (0.3 + back * 0.6)); }
    out.applyQuaternion(roll.quaternion).applyQuaternion(loc.quaternion);
    return out.addScaledVector(dir, headAt(tt));
  };
  function doHit(tt) {
    if (boom) return; hitT = Math.min(tt, hitT ?? tt); hitPos.copy(dir).multiplyScalar(headAt(hitT));
    const f = HIT[el]; if (f === undefined) loadHit(el);   // 效能：爆炸模組還沒載 → 現在才載（載好之前用下面內建的小爆光）
    try { if (f) boom = f({ mobile: mob, scale: thrust ? 0.38 : 0.5, seed: seed + 5, dir: dir.clone(), normal: dir.clone().negate() }); } catch (e) { boom = null; }
    if (boom) { boom.obj.position.copy(hitPos); obj.add(boom.obj); }
    boomT = hitT;
  }
  function update(t, dt = 1 / 60, state = {}) {
    if (state.hit && !boom) doHit(t);
    if (hitT !== null && t >= hitT && !boom) doHit(hitT);
    const hitE = hitT !== null ? sstep(hitT, hitT + 0.08, t) : 0;
    const born = sstep(0, 0.06, t), fade = (1 - sstep(LIFE * 0.8, LIFE, t)) * (1 - hitE);
    hp.copy(dir).multiplyScalar(headAt(t)); head.position.copy(hp);
    const grow = lerp(0.55, 1, easeOutBack(t / 0.14)) * (1 + 0.25 * sstep(0, LIFE, t));
    loc.scale.setScalar(grow);
    mat.uniforms.uT.value = t; mat.uniforms.uA.value = born * fade; blade.visible = born * fade > 0.003;
    Xw.set(1, 0, 0).applyQuaternion(loc.quaternion); Yw.set(0, 1, 0).applyQuaternion(loc.quaternion); Fw.copy(dir);
    ribL.begin(); ribW.begin(); gl.begin(); pf.begin(); if (sol) sol.begin();
    const A = born * fade;
    if (A > 0.003) {
      // 刃緣亮線
      if (!thrust) {
        let EP = edgeP;
        if (el === 2) {   // 雷：刃緣本身是跳動的鋸齒電光（每 1/24 秒換形）
          const rr = RNG(seed, Math.floor(t * 24), 3); EP = EPJ; for (let i = 0; i < EP.length; i++) EP[i] = edgeP[i] + (i >= 3 && i < EP.length - 3 ? (rr() - 0.5) * 0.035 : 0);
        }
        ribL.color(...K.main, 0.6); ribL.line(EP, 0, 0, 0, 0, (u) => { const s = u * 2 - 1; return wb(0.03 * Math.pow(1 - s * s, 0.7), 1.6 * A * Math.pow(1 - s * s, 0.5)); });
        ribL.color(...K.edge, 0.4); ribL.line(EP, 0, 0, 0, 0, (u) => { const s = u * 2 - 1; return wb(0.009 * Math.pow(1 - s * s, 0.5) + 0.002, 2.4 * A * Math.pow(1 - s * s, 0.4)); });
        if (el === 1) {   // 冰：刃緣一排往前長的冰晶齒（鋸齒白線）
          P.length = 0; const nz = mob ? 22 : 36; for (let i = 0; i <= nz; i++) { const s = i / nz * 1.8 - 0.9, a = s * CR.A, out = (i % 2) * 0.045 * Math.pow(1 - s * s, 0.6) * (0.7 + 0.6 * ((i * 37) % 7) / 7); P.push(Math.sin(a) * (CR.R + out), CR.rise * (1 - Math.cos(a)) / (1 - Math.cos(CR.A)), Math.cos(a) * (CR.R + out) - CR.R); }
          ribL.color(0.86, 0.97, 1, 0.6); ribL.line(P, 0, 0, 0, 0, (u) => { const s = u * 1.8 - 0.9; return wb(0.004 + 0.002 * (1 - s * s), 1.9 * A * Math.pow(1 - s * s, 0.4)); });
        }
      } else {
        ribL.color(...K.main, 0.6); ribL.line(edgeP, 0.022, 0.006, 1.6 * A, 0.5 * A);
        // 白熱細長流線（面向鏡頭）：從劍尖前方一路拉到尾流
        { const c = K.main, w = 0.4; ribL.color(c[0] + (1 - c[0]) * w, c[1] + (1 - c[1]) * w, c[2] + (1 - c[2]) * w, 0.5); }
        ribL.line([0, 0, TH.tip + 0.06, 0, 0, TH.tip - TH.len * 0.5, 0, 0, TH.tip - TH.len * 1.25], 0, 0, 0, 0, (u) => wb(0.012 * (1 - u) + 0.002, 2.6 * A * (1 - u * 0.8)));
        // 突刺：繞著刃的螺旋細絲
        if (!mob) for (let k = 0; k < 2; k++) { P.length = 0; for (let i = 0; i < 40; i++) { const u = i / 39, a = k * 3.14 + u * 8 - t * 26, r = TH.r * (1.05 + u * 1.3); P.push(Math.cos(a) * r, Math.sin(a) * r, TH.tip - 0.12 - u * 0.6); } ribL.color(...K.main, 0.35); ribL.line(P, 0, 0, 0, 0, (u) => wb(0.0035, 1.0 * A * Math.sin(u * 3.14))); }
      }
      // 頭部光暈
      _v.copy(Fw).multiplyScalar((thrust ? TH.tip - 0.04 : -0.06) * grow).add(hp);
      gl.addV(_v, thrust ? 0.16 : 0.2, ...K.main, 0.08 * A, 0.1, 0);
      if (thrust) gl.addV(_v.copy(Fw).multiplyScalar(TH.tip * grow).add(hp), 0.09, ...K.edge, 0.7 * A, 1.4, 0);
    }
    // 突刺：沿路徑留下往外擴的衝擊環
    if (thrust) for (let k = 0; k < 4; k++) {
      const tk = 0.02 + k * 0.08; const age = t - tk; if (age < 0 || age > 0.3 || (hitT !== null && tk > hitT)) continue; const e = age / 0.3;
      _v.copy(dir).multiplyScalar(headAt(tk) + TH.tip * 0.3);
      ribW.color(...K.main, 0.65); ribW.ring(_v, Xw, Yw, 0.08 + e * 0.32, mob ? 24 : 40, 0.012 * (1 - e) + 0.003, 1.8 * (1 - e));
    }
    // 元素拖尾
    for (const p of PARTS) {
      const age = t - p.t0; if (age < 0 || age > p.l || (hitT !== null && p.t0 > hitT)) continue; const k = 1 - age / p.l, k0 = sstep(0, 0.05, age);
      bladePt(p.s * 0.85, el === 4 || el === 1 ? 0.8 : 0.6, lp, p.t0); if (!selfMove) lp.addScaledVector(dir, -speed * age);
      const vx = p.v.x, vy = p.v.y, vz = p.v.z;
      if (el === 0) { // 火：火星＋小火團
        lp.addScaledVector(Xw, vx * 0.5 * age).addScaledVector(Yw, (vy * 0.4 + 0.6) * age).addScaledVector(Fw, -0.3 * age);
        if (p.sz < 0.6) { ribW.color(1, 0.6, 0.18, 0.5); ribW.line([lp.x, lp.y, lp.z, lp.x - Yw.x * 0.025, lp.y - Yw.y * 0.025, lp.z - Yw.z * 0.025], 0.005 * ts + 0.002, 0.002, 2.0 * k * k0, 0.3); }
        else gl.addV(lp, (0.025 + 0.03 * k) * ts * 1.3, 1, 0.5, 0.12, 0.5 * k * k0, 0.9 * k, 0);
      } else if (el === 1) { // 冰：冰屑（實體）＋白霧
        lp.addScaledVector(Xw, vx * 0.4 * age).addScaledVector(Yw, vy * 0.3 * age - 0.5 * age * age).addScaledVector(Fw, -0.2 * age);
        if (p.sz < 0.55) { wq.setFromAxisAngle(p.ax, p.rot + age * p.w); const sc = (0.012 + 0.02 * p.sz) * k * ts * 1.6 + 0.004; sol.add(lp, wq, sc, sc * 1.3, sc); }
        else { const L = 0.05 + 0.05 * p.sz; ribW.color(0.8, 0.95, 1, 0.55); ribW.line([lp.x, lp.y, lp.z, lp.x - Fw.x * L + Yw.x * 0.01, lp.y - Fw.y * L + Yw.y * 0.01, lp.z - Fw.z * L + Yw.z * 0.01], 0.004 * ts + 0.002, 0.001, 1.8 * k * k0, 0.2 * k * k0); }   // 冰：霜絲（不是霧團）
      } else if (el === 2) { // 雷：電火花
        lp.addScaledVector(Xw, vx * 0.9 * age).addScaledVector(Yw, vy * 0.9 * age);
        if (p.sz < 0.4) { const rr = RNG(seed, Math.floor(t * 30), p.t0 * 999); const d = 0.04 * ts + 0.01; ribW.color(0.7, 0.5, 1, 0.5); ribW.line([lp.x, lp.y, lp.z, lp.x + (rr() - 0.5) * d, lp.y + (rr() - 0.5) * d, lp.z + (rr() - 0.5) * d, lp.x + (rr() - 0.5) * d * 2, lp.y + (rr() - 0.5) * d * 2, lp.z + (rr() - 0.5) * d * 2], 0.004, 0.002, 1.6 * k * k0, 0.5); }
        else gl.addV(lp, 0.03 * ts + 0.012, 0.65, 0.5, 1, 0.45 * k, 0.8 * k, 0);
      } else if (el === 3) { // 風：淡淡的氣團
        lp.addScaledVector(Xw, vx * 0.5 * age).addScaledVector(Yw, vy * 0.5 * age);
        if (p.sz > 0.55) { P.length = 0; const r0 = 0.03 + 0.04 * p.sz + 0.08 * age; for (let i = 0; i < 7; i++) { const a = p.rot + age * 7 + i * 0.55; P.push(lp.x + (Xw.x * Math.cos(a) + Yw.x * Math.sin(a)) * r0 * (1 - i * 0.08) - Fw.x * i * 0.012, lp.y + (Xw.y * Math.cos(a) + Yw.y * Math.sin(a)) * r0 * (1 - i * 0.08) - Fw.y * i * 0.012, lp.z + (Xw.z * Math.cos(a) + Yw.z * Math.sin(a)) * r0 * (1 - i * 0.08) - Fw.z * i * 0.012); }
          ribW.color(0.8, 1, 0.92, 0.5); ribW.line(P, 0, 0, 0, 0, (u) => wb(0.0035 * ts + 0.0015, 1.3 * k * k0 * Math.sin(Math.PI * u))); }   // 風：捲起的細絲（不是氣團）
      } else { // 土：碎石（實體）＋塵土
        lp.addScaledVector(Xw, vx * 0.6 * age).addScaledVector(Yw, vy * 0.4 * age - 1.6 * age * age).addScaledVector(Fw, -0.25 * age);
        if (p.sz < 0.6) { wq.setFromAxisAngle(p.ax, p.rot + age * p.w); const sc = (0.012 + 0.022 * p.sz) * ts * 1.6 * (0.5 + 0.5 * k); sol.add(lp, wq, sc, sc * 0.8, sc * 0.9); }
        else pf.add(lp.x, lp.y, lp.z, (0.03 + 0.07 * age) * ts * 1.2, p.rot, 0.62, 0.5, 0.36, 0.3 * k * k0, p.rot);
      }
    }
    // 雷：沿刃緣與拖尾竄動的鋸齒電弧；風：從刃後拖出的氣流絲
    if (A > 0.003 && NSTR) for (const s of STR) {
      P.length = 0;
      if (el === 2) {
        const rr = RNG(seed, Math.floor(t * 24), s.ph * 100); const n = 9;
        for (let i = 0; i < n; i++) { const u = i / (n - 1); bladePt(clamp(s.s + (u - 0.5) * 0.5, -1, 1), 0.2 + u * 0.5, lp, t); if (!thrust) lp.addScaledVector(Fw, -u * 0.25 * grow); else lp.addScaledVector(Fw, -u * 0.35); const j = (i === 0 || i === n - 1) ? 0 : 0.035 * ts + 0.01; P.push(lp.x + (rr() - 0.5) * j, lp.y + (rr() - 0.5) * j, lp.z + (rr() - 0.5) * j); }
        ribW.color(0.7, 0.5, 1, 0.5); ribW.line(P, 0.006 * ts + 0.003, 0.003, 2.4 * A, 0.8 * A);
        if (!thrust && rr() < 0.7) {   // 從刃緣往前、往外竄出去的分叉電弧
          P.length = 0; bladePt(s.s, 0, lp, t); const ox = (rr() - 0.5) * 0.25, oy = (rr() - 0.5) * 0.2, L = 0.1 + rr() * 0.12;
          for (let i = 0; i < 6; i++) { const u = i / 5, j = i ? 0.03 : 0; P.push(lp.x + (Fw.x * L + Xw.x * ox + Yw.x * oy) * grow * u + (rr() - 0.5) * j, lp.y + (Fw.y * L + Xw.y * ox + Yw.y * oy) * grow * u + (rr() - 0.5) * j, lp.z + (Fw.z * L + Xw.z * ox + Yw.z * oy) * grow * u + (rr() - 0.5) * j); }
          ribW.color(0.85, 0.75, 1, 0.5); ribW.line(P, 0.004, 0.0015, 2.6 * A, 0.6 * A);
          const b = 2 * 3; const Q = [P[b], P[b + 1], P[b + 2]]; for (let i = 1; i < 4; i++) Q.push(P[b] + (rr() - 0.5) * 0.06 * i + Yw.x * 0.02 * i, P[b + 1] + (rr() - 0.5) * 0.06 * i + Yw.y * 0.02 * i, P[b + 2] + (rr() - 0.5) * 0.06 * i + Yw.z * 0.02 * i);
          ribW.line(Q, 0.003, 0.001, 2 * A, 0.4 * A);
        }
      } else {
        const n = 14; for (let i = 0; i < n; i++) {
          const u = i / (n - 1), tt = Math.max(0, t - u * (thrust ? 0.07 : 0.1)); bladePt(s.s, 0.9, lp, tt); if (!selfMove) lp.addScaledVector(dir, -speed * (t - tt));
          const w = Math.sin(u * 7 + s.ph + t * 9) * s.amp * u; lp.addScaledVector(Yw, w).addScaledVector(Xw, w * 0.6 + s.s * u * 0.12);
          P.push(lp.x, lp.y, lp.z);
        }
        ribW.color(0.8, 1, 0.92, 0.55); ribW.line(P, 0, 0, 0, 0, (u) => wb(0.005 * ts + 0.002, 1.1 * A * Math.sin(Math.PI * Math.min(1, u * 1.4 + 0.05))));
      }
    }
    // 刃上附著的冰晶／碎石（跟著劍氣走）
    if (sol && A > 0.003) for (const a of ATT) {
      const fall = 1 - Math.abs(a.s) * 0.55;
      if (el === 1) { bladePt(a.s, 0, _v, t); bladePt(a.s, 1, lp, t); dv.subVectors(_v, lp).normalize().multiplyScalar(0.6).addScaledVector(Fw, -1).addScaledVector(Yw, a.tilt).normalize(); wq.setFromUnitVectors(UPV, dv);
        lp.lerp(_v, 0.35); const sc = 0.03 * a.sz * ts * 1.4 * fall * grow * A; sol.add(lp, wq, sc, sc * 1.8, sc); }
      else { bladePt(a.s, a.b, lp, t); wq.setFromAxisAngle(a.ax, t * a.w + a.tilt * 4); const sc = 0.024 * a.sz * ts * 1.5 * fall * grow * A; sol.add(lp, wq, sc, sc * 0.8, sc * 0.9); }
    }
    if (sol) solM.uniforms.uA.value = 1;
    // 命中：自己的小爆光（模組爆炸還沒載入時的備案）＋模組爆炸
    if (hitT !== null && t >= hitT) {
      const e = t - hitT;
      if (!boom) { const f = Math.exp(-e * 8); gl.addV(hitPos, 0.6 * (0.5 + e), ...K.main, 0.6 * f, 1.5 * f, 0); }
      else { const alive = boom.update(e, dt, { dir }); if (alive === false) { boom.obj.visible = false; boom.done = true; } }
    }
    ribL.end(); ribW.end(); gl.end(); pf.end(); if (sol) sol.end();
    if (hitT !== null) return t < hitT + 0.7 && !(boom && boom.done && t > hitT + 0.45);
    return t < LIFE + 0.35;
  }
  return api(obj, update, { hit(t) { doHit(t ?? 0); }, head }, () => { if (boom) { try { boom.obj.removeFromParent(); if (boom.dispose) boom.dispose(); } catch (e) {} } });   // 命中爆炸是別的模組的：交給它自己的 dispose（它也有自己的池子／共用幾何）
}

// 匯出：一次取得全部
export const STANCE_FX = { createGoldBullet, createMuzzleFlash, createTimeStop, createGravityWell, createSixSeven, createSwordWave, preloadSwordHits, setViewportHeight };
