import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
// 元素風暴／雙手砲／終極大招 3D 特效模組
// 匯出：createFireTornado、createThunderCloud、createSandstorm、createTornado（持續型，跟著手移動）、
//       createBurst(kind)（風暴被握拳引爆）、createCannonBeam(a, b)（雙手砲光束）、createUltimate（元素崩壞・終焉）
// 共通：工廠回傳 { obj, update(t, dt, state) → false＝播完可移除, dispose() }；t＝出生後經過秒數。
// state：風暴 { pos: 手的位置（會被推著走、下段落後傾斜）, fade: 0..1 出現／消失（不給＝0.7 秒自動出現；給 0 → 回傳 false）, camera（選用，雷雲排序用） }
//        光束 { dir: 世界方向（單位向量，光束跟著轉）, pos: 兩手中間 }；終極大招 { pos }。原點：風暴＝漏斗中段（高 2.5）、光束＝起點、大招＝核心。
// 做法：所有形體都是 GPU 參數化的 3D 曲線（頂點著色器展開成朝鏡頭的細帶）、程序 shader 的網格殼（漏斗／球）、
//       instanced 小石塊（真的立體）與小光點；前後層用「比軸心近／遠」切半＋renderOrder 疊出正確遮擋。
//       材質一律 premultiplied（rgb＝發光＋本色、a＝遮擋），亮背景靠遮擋讀得出來。動畫全由（時間＋種子）決定。

const V3 = THREE.Vector3;
const U = (v) => ({ value: v });
const PREMUL = { blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
  blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
function rng(seed) { let a = seed | 0; return () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const clamp = (x, a, b) => x < a ? a : x > b ? b : x;
const clamp01 = (x) => clamp(x, 0, 1);
const sstep = (a, b, x) => { const t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const lerp = (a, b, t) => a + (b - a) * t;

// ---------------------------------------------------------------- 共用 GLSL
const NZ_A = /* glsl */`
float h1(float n){ return fract(sin(n*127.1+.31)*43758.5453); }
float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
  return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
float rid(float n){ return 1.-abs(n*2.-1.); }`;
const NZ_B = /* glsl */`
vec3 rotAx(vec3 v,vec3 k,float a){ float c=cos(a),s=sin(a); return v*c+cross(k,v)*s+k*dot(k,v)*(1.-c); }
vec3 fireRamp(float x){ vec3 a=mix(vec3(.30,.03,.005),vec3(.92,.30,.035),smoothstep(0.,.42,x));
  vec3 b=mix(vec3(1.,.60,.14),vec3(1.,.95,.78),smoothstep(.78,1.2,x)); return mix(a,b,smoothstep(.38,.85,x)); }
vec3 hue(float h){ return clamp(abs(fract(h+vec3(0.,2./3.,1./3.))*6.-3.)-1.,0.,1.); }
`;
// 頂點著色器用的（每個頂點算一次，很便宜）：雜訊層數固定，形狀不隨品質變
const NZV = NZ_A + /* glsl */`
float fbm(vec3 p){ float s=0.,a=.5; for(int i=0;i<OCT;i++){ s+=a*vn(p); p=p*2.03+vec3(1.7,9.2,3.1); a*=.5; } return s; }
float wisps(vec3 q,float t){ vec3 w=q+.7*vec3(vn(q*1.6+t*.25),vn(q*1.6+5.2-t*.25),vn(q*1.6+9.1+t*.2)); float s=0.,a=.6;
  for(int i=0;i<WOCT;i++){ s+=a*pow(rid(vn(w)),7.); w=w*2.15+vec3(1.3,7.1,4.2); a*=.7; } return s; }` + NZ_B;
// 效能：片段著色器用的（每個像素算一次）：雜訊「實際算幾層」由 uniform 決定（uFo＝fbm、uWo＝細絲；全品質＝OCT／WOCT 層，跟原本完全一樣）。
//   品質降低時後面的層慢慢淡成它的平均值（fbm 每層平均 0.5、細絲每層平均 0.236）→ 亮度、濃度不變，只是較粗；只改 uniform 的數值，不換著色器（不會重編）
//   uWw＝細絲「扭曲」（3 次雜訊）的權重：品質最低那一段才淡掉（細絲變得比較直，粗細、亮度不變）；uDt＝其他「第二層細節雜訊」的權重（1＝全算、0＝用平均值代替）
const NZ = NZ_A + /* glsl */`
uniform float uFo,uWo,uWw,uDt;
float fbm(vec3 p){ float s=0.,a=.5; for(int i=0;i<OCT;i++){ float k=uFo-float(i);
  if(k>=1.) s+=a*vn(p); else if(k>0.) s+=a*mix(.5,vn(p),k); else s+=a*.5;
  p=p*2.03+vec3(1.7,9.2,3.1); a*=.5; } return s; }
float wisps(vec3 q,float t){ vec3 w=q; float s=0.,a=.6;
  if(uWw>=1.) w+=.7*vec3(vn(q*1.6+t*.25),vn(q*1.6+5.2-t*.25),vn(q*1.6+9.1+t*.2));
  else if(uWw>0.) w+=.7*mix(vec3(.5),vec3(vn(q*1.6+t*.25),vn(q*1.6+5.2-t*.25),vn(q*1.6+9.1+t*.2)),uWw); else w+=.35;
  for(int i=0;i<WOCT;i++){ float k=uWo-float(i);
    if(k>=1.) s+=a*pow(rid(vn(w)),7.); else if(k>0.) s+=a*mix(.236,pow(rid(vn(w)),7.),k); else s+=a*.236;
    w=w*2.15+vec3(1.3,7.1,4.2); a*=.7; } return s; }` + NZ_B;
// 元素配色：0 火 1 冰 2 雷 3 風 4 土（c1 主色、c2 亮芯、dk 亮背景上的遮擋色）
const EL = [
  { c1: [1.0, 0.40, 0.05], c2: [1.0, 0.86, 0.5], dk: [0.42, 0.07, 0.01] },
  { c1: [0.42, 0.80, 1.0], c2: [0.9, 0.98, 1.0], dk: [0.06, 0.26, 0.5] },
  { c1: [0.62, 0.36, 1.0], c2: [0.96, 0.9, 1.0], dk: [0.2, 0.06, 0.46] },
  { c1: [0.55, 0.96, 0.80], c2: [0.93, 1.0, 0.97], dk: [0.12, 0.38, 0.32] },
  { c1: [0.86, 0.60, 0.24], c2: [1.0, 0.9, 0.6], dk: [0.34, 0.2, 0.07] },
];
const elU = () => ({ uE1: U(EL.map((e) => new V3(...e.c1))), uE2: U(EL.map((e) => new V3(...e.c2))), uEd: U(EL.map((e) => new V3(...e.dk))) });
// 元素帶狀能量的質感（x＝離帶中心 0..1，u＝沿帶座標（已含流動），id＝種子）→ premultiplied
const ELEM = /* glsl */`
uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform vec3 uEd[5];
vec4 elemShade(int e,float x,float u,float id,float t){
  float edge=1.-x; vec3 c1=uE1[e], c2=uE2[e], dk=uEd[e];
  if(e==0){ // 火：邊緣破碎的火舌，芯白黃
    float n=vn(vec3(u*1.1,x*1.5,id*7.3)), n2=vn(vec3(u*2.8,x*3.,id*3.1+t*2.));
    float fil=pow(rid(vn(vec3(u*.7,x*4.,id*1.7))),5.)+pow(rid(vn(vec3(u*1.6,x*7.,id*2.9+3.))),7.)*.7;
    float body=smoothstep(0.,.55,edge-(n-.5)*1.1-(n2-.5)*.5);
    vec3 c=fireRamp(body*.45+fil*body*.6+.05)*(.9+fil*.7); float a=body*.72; return vec4(c*a,a);
  } else if(e==1){ // 冰：俐落的晶亮刃，細的冷光紋
    float n=vn(vec3(u*.8,id*5.1,1.)); float body=smoothstep(0.,.2,edge-.45*(n-.5));
    float st=pow(rid(vn(vec3(u*1.3,x*5.,id*9.1))),6.)+pow(rid(vn(vec3(u*3.,x*9.,id*4.3))),9.)*.8; float core=pow(edge,5.);
    vec3 c=mix(dk,c1,.4+.6*edge)*(.7+.5*n)+c2*(st*1.1+core*.9); float a=body*(.45+.3*edge+st*.2); return vec4(c*a,a);
  } else if(e==2){ // 雷：俐落的細白電芯（會左右游移）＋收窄的紫光＋一般混色的深紫細描邊（亮背景不會變粉色麵條）
    float fl=.75+.5*vn(vec3(t*24.,id*3.,0.)); float n=vn(vec3(u*2.5,id*4.,t*6.)); float dx=abs(x-(n-.5)*.7);
    float core=smoothstep(.11,0.,dx); float halo=pow(edge,4.)*(.45+.4*n)*smoothstep(.5,.0,dx);
    float fil=pow(rid(vn(vec3(u*4.,x*3.,id*2.+t*5.))),12.)*edge; float ink=smoothstep(.06,.2,dx)*smoothstep(.45,.15,dx)*.3;
    vec3 c=mix(c1,c2,.85)*core*1.3*fl+c1*halo*.7+c2*fil*.5+dk*ink; float a=clamp(core*.9+halo*.45+fil*.25+ink,0.,1.); return vec4(c,a);
  } else if(e==3){ // 風：好幾條細氣流絲
    float s1=pow(rid(vn(vec3(u*.9,x*5.5,id*3.3))),5.), s2=pow(rid(vn(vec3(u*1.7,x*9.,id*7.7+3.))),8.);
    float m=pow(edge,.7); float f=(s1*.8+s2*.7)*m+pow(edge,4.)*.3;
    vec3 c=mix(dk,c1,.35+.4*s1)*f*.9+c2*s2*m*.8; float a=clamp(f*.85,0.,.9); return vec4(c,a);
  }
  // 土：金砂色、帶細顆粒與暗紋
  float n=vn(vec3(u*1.2,x*2.,id*5.3)); float g=h3(floor(vec3(u*30.,x*9.,id*13.)));
  float s1=pow(rid(vn(vec3(u*.8,x*5.,id*3.3))),3.), s2=pow(rid(vn(vec3(u*1.9,x*9.,id*7.1))),5.);
  float body=smoothstep(0.,.45,edge-(n-.5)*.9)*(.45+.55*max(s1,s2*.8));
  vec3 c=mix(dk,c1,.35+.65*s1)*(.7+.45*g)+c2*s2*.5; float a=body*.85; return vec4(c*a,a);
}`;
const defs = (mob) => ({ OCT: mob ? 3 : 4, WOCT: mob ? 3 : 4 });

// ── 效能：品質係數。主程式每格把目前的品質寫在 globalThis.__fxq（1＝全品質，慢的時候往下降到約 0.4；沒設定＝1）──
//   這個模組的每像素成本＝雜訊層數（fbm、細絲）。層數改成 uniform：全部材質共用同一組 uniform 物件（電腦版／手機版各一組），
//   每個特效 update 時依 __fxq 改數值（不用 define → 不會重編著色器）。品質 0.8 以上全算；0.45 以下 fbm、細絲各剩 2 層（中間漸變，不會突然跳一下）
//   再往下（0.6 → 0.4）細絲的「扭曲」也淡掉。「背面那一層」（漏斗、衝擊殼的後半，大部分被前面那層擋住）降得比較快、細絲最少剩 1 層
const fxq = () => { const q = globalThis.__fxq; return typeof q === 'number' && q > 0 ? Math.min(1, q) : 1; };
const QU = (v) => ({ value: v, _q: true });
const QUAL = [4, 3].map((n) => ({ n, uFo: QU(n), uWo: QU(n), uWw: QU(1), uFoB: QU(n), uWoB: QU(n), uWwB: QU(1), uDt: QU(1) }));   // [0]＝電腦版（4 層）、[1]＝手機版（3 層）
let _q0 = 1;
function syncQ() {
  const q = fxq(); if (q === _q0) return; _q0 = q;
  const k = clamp01((q - 0.45) / 0.35), kb = clamp01((q - 0.6) / 0.3);
  for (const Q of QUAL) {
    Q.uFo.value = Math.max(2, Q.n - 2 * (1 - k)); Q.uWo.value = Math.max(2, Q.n - 2 * (1 - k));
    Q.uFoB.value = Math.max(2, Q.n - 2 * (1 - kb)); Q.uWoB.value = Math.max(1, Q.n - 3 * (1 - kb)); Q.uDt.value = k;
    Q.uWw.value = clamp01((q - 0.4) / 0.2); Q.uWwB.value = clamp01((q - 0.55) / 0.25);
  }
}
// o.back：這個材質是「背面那一層」（品質降低時層數降得比較快）
function smat(vs, fs, uniforms, mob, o = {}) {
  const Q = QUAL[mob ? 1 : 0], back = !!o.back; if ('back' in o) { o = Object.assign({}, o); delete o.back; }
  const u = Object.assign({}, uniforms, { uFo: back ? Q.uFoB : Q.uFo, uWo: back ? Q.uWoB : Q.uWo, uWw: back ? Q.uWwB : Q.uWw, uDt: Q.uDt });
  return new THREE.ShaderMaterial(Object.assign({ vertexShader: vs, fragmentShader: fs, uniforms: u, transparent: true, depthWrite: false, defines: defs(mob) }, PREMUL, o));
}
function addMesh(parent, geo, material, ro) { const m = new THREE.Mesh(geo, material); m.renderOrder = ro; m.frustumCulled = false; parent.add(m); return m; }
function disposeAll(obj) { obj.traverse((o) => { if (o.geometry && !o.geometry.userData.shared) o.geometry.dispose(); if (o.material) o.material.dispose(); }); }
// ── 效能：共用幾何。內容只由（數量、段數、種子）決定的幾何（曲線帶、粒子、石塊、漏斗／球的網格）整個模組只建一份，之後每次施放都拿同一份
//   （以前每放一次就重新填一遍頂點陣列、重新上傳）。共用的幾何標 userData.shared → 任何特效的 dispose 都不會釋放它
const GEOS = new Map();
function geoOf(key, make) { let g = GEOS.get(key); if (!g) { g = make(); g.userData.shared = true; GEOS.set(key, g); } return g; }
// ── 效能：物件池（整個特效一組）。特效播完時，裡面那一整組（網格、材質、動態頂點陣列）不釋放，收進池子；下次放同一種（同手機／電腦版、同種類）直接拿出來用：
//   施放那一格不用重新建材質、建幾何、上傳頂點，也不會有新的著色器要連結。拿出來時把所有 uniform、renderOrder、看不看得見、內部狀態都重設回剛建好的樣子
//   · 每次施放回傳的 obj（外層 Group）與 { obj, update, dispose } 都是新的：主程式會改它們（位置、縮放、把附屬掛上去、包一層 update／dispose），不可以留到下一次
//   · 主程式的 fx3dOrder 會把每個物件的 renderOrder 加上基數、手上的球會被設模板 → 重用時全部重設
//   · 著色器被主程式改過的（怪物招式的 enemyTone 會改 fragmentShader）不回收，照舊釋放；每種最多留 POOL_MAX 組、全部最多 POOL_ALL 組（超過就釋放最舊的）
//   · 「這個階段不透明度一定是 0 → 整個不畫」的省法只用在重用的那幾次：新建的那一次（FIRST）照舊每個部分都畫（跟以前一樣第一格就把所有著色器用過一遍，
//     不會變成播到一半才第一次用到某個著色器而卡一下；主程式的預熱也因此照樣涵蓋到每個部分）
//   · 重用時每個網格物件（Mesh）換一個新的（幾何、材質照用）：three 在 renderOrder、深度都一樣時照物件的建立順序畫，
//     網格用新的，疊在同一個位置的其他特效（附屬的岩塊、電弧）跟它的先後順序才會跟「每次新建」時一樣。REFS＝建立時記下哪些地方拿著網格（重用時一起換）
const POOL = new Map(), POOL_MAX = 2, POOL_ALL = 24; let poolN = 0, poolTick = 0, FIRST = true, REFS = null;
function snap(I) {   // 記下剛建好時的樣子
  const seen = new Set(); I.objs = []; I.mats = []; I.us = [];
  I.root.traverse((o) => {
    I.objs.push(o, o.renderOrder, o.visible); const m = o.material; if (!m) return; I.mats.push(m, m.fragmentShader, m.vertexShader);
    const u = m.uniforms; if (u) for (const k in u) { const x = u[k]; if (x._q || seen.has(x)) continue; seen.add(x); const v = x.value;
      I.us.push(x, typeof v === 'number' ? v : Array.isArray(v) ? v.map((e) => e.clone()) : v.clone()); }
  });
}
function restore(I) {   // 重設回剛建好時的樣子
  const O = I.objs, M = I.mats, Us = I.us, map = new Map();
  for (let i = 0; i < O.length; i += 3) {
    const o = O[i]; if (!o.isMesh) { o.renderOrder = O[i + 1]; o.visible = O[i + 2]; continue; }
    const n = new THREE.Mesh(o.geometry, o.material), p = o.parent; n.renderOrder = O[i + 1]; n.visible = O[i + 2]; n.frustumCulled = o.frustumCulled;
    n.position.copy(o.position); n.quaternion.copy(o.quaternion); n.scale.copy(o.scale); if (Object.prototype.hasOwnProperty.call(o, 'onBeforeRender')) n.onBeforeRender = o.onBeforeRender;
    p.children[p.children.indexOf(o)] = n; n.parent = p; o.parent = null; map.set(o, n); O[i] = n;
  }
  for (const r of I.refs) { if (Array.isArray(r)) { for (let j = 0; j < r.length; j++) { const n = map.get(r[j]); if (n) r[j] = n; } } else { const n = map.get(r.mesh); if (n) r.mesh = n; } }
  for (let i = 0; i < M.length; i += 3) { const m = M[i]; m.stencilWrite = false; m.stencilRef = 0; m.stencilFunc = THREE.AlwaysStencilFunc; m.stencilFail = m.stencilZFail = m.stencilZPass = THREE.KeepStencilOp; }
  for (let i = 0; i < Us.length; i += 2) { const x = Us[i], v = Us[i + 1]; if (typeof v === 'number') x.value = v; else if (Array.isArray(v)) { for (let j = 0; j < v.length; j++) x.value[j].copy(v[j]); } else x.value.copy(v); }
}
// 池子滿了（或著色器被改過）要丟掉的那一組：只釋放它專屬的幾何，材質不呼叫 dispose()（直接放掉讓瀏覽器回收）。
//   用過的材質身上掛著好幾種場景狀態（燈數不同）的著色器，一釋放就全部跟著被刪，下次施放會重編
function dropInst(root) { root.traverse((o) => { if (o.geometry && !o.geometry.userData.shared) o.geometry.dispose(); }); }
function instPut(I, obj) {
  obj.remove(I.root); disposeAll(obj);   // 外層剩下的＝主程式另外掛上去的東西（附屬）：照舊釋放
  const M = I.mats; let ok = true;
  for (let i = 0; i < M.length; i += 3) if (M[i].fragmentShader !== M[i + 1] || M[i].vertexShader !== M[i + 2] || (M[i].userData && M[i].userData.enT)) { ok = false; break; }
  let a = POOL.get(I.key); if (!a) POOL.set(I.key, a = []);
  if (!ok || a.length >= POOL_MAX) { dropInst(I.root); return; }
  I.stamp = ++poolTick; a.push(I);
  if (++poolN > POOL_ALL) { let ba = null, bi = -1, bs = Infinity; for (const arr of POOL.values()) for (let i = 0; i < arr.length; i++) if (arr[i].stamp < bs) { bs = arr[i].stamp; ba = arr; bi = i; }
    if (ba) { dropInst(ba.splice(bi, 1)[0].root); poolN--; } }
}
// build() 回傳 { root（裡面那一整組）, update(t, dt, state), reset(opts)（選用：把內部狀態設回一開始） }；root.parent＝這次施放的外層 obj
function pooled(key, opts, build) {
  const a = POOL.get(key); let I = a && a.length ? a.pop() : null;
  if (I) { poolN--; I.first = false; restore(I); } else { REFS = []; try { I = build(); } finally { I && (I.refs = REFS); REFS = null; } I.key = key; I.first = true; snap(I); }
  if (I.reset) I.reset(opts);
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); obj.add(I.root);
  let dead = false;
  return { obj, update(t, dt, st) { if (dead) return false; syncQ(); FIRST = I.first; return I.update(t, dt, st); }, dispose() { if (dead) return; dead = true; instPut(I, obj); } };
}

// ---------------------------------------------------------------- GPU 曲線帶
// curve GLSL：vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col)；可設 gC＝這一點對應的軸心（切前後半用）
// frag GLSL：vec4 shade()（可用 vS 橫向 -1..1、vU 沿線 0..1、vI、vR、vA、vW、vC、vP、uT）
function ribbons(parent, o) {
  const { n, seg = 24, seed = 1, curve, frag, uniforms = {}, mob = false, ro = 4, split = false, roFront = 8 } = o;
  const g = geoOf('rb' + n + '|' + seg + '|' + seed, () => {   // 效能：同樣（條數、段數、種子）的帶子共用一份幾何
    const nv = n * (seg + 1) * 2, aS = new Float32Array(nv * 2), aR = new Float32Array(nv * 4), aI = new Float32Array(nv), idx = [];
    const R = rng(seed); let v = 0;
    for (let i = 0; i < n; i++) {
      const r = [R(), R(), R(), R()];
      for (let k = 0; k <= seg; k++) for (const sd of [-1, 1]) { aS[v * 2] = k / seg; aS[v * 2 + 1] = sd; aR.set(r, v * 4); aI[v] = i; v++; }
      const b = i * (seg + 1) * 2; for (let k = 0; k < seg; k++) { const q = b + k * 2; idx.push(q, q + 1, q + 2, q + 2, q + 1, q + 3); }
    }
    const g0 = new THREE.BufferGeometry();
    g0.setAttribute('position', new THREE.BufferAttribute(new Float32Array(nv * 3), 3));
    g0.setAttribute('aS', new THREE.BufferAttribute(aS, 2)); g0.setAttribute('aR', new THREE.BufferAttribute(aR, 4)); g0.setAttribute('aI', new THREE.BufferAttribute(aI, 1));
    g0.setIndex(idx); return g0;
  });
  const base = Object.assign({ uT: U(0) }, uniforms);
  const VAR = `varying float vS; varying float vU; varying float vI; varying float vA; varying float vW; varying vec4 vR; varying vec3 vC; varying vec3 vP; varying float vZ; varying float vZc;`;
  const vs = /* glsl */`${NZV}
uniform float uT; attribute vec2 aS; attribute vec4 aR; attribute float aI; ${VAR}
vec3 gC=vec3(0.);
${curve}
void main(){ float s=aS.x,w,a,w2,a2; vec3 col,c2;
  vec3 p=curve(s,aI,aR,w,a,col); vec3 cc=gC; float e=.6/float(SEG);
  vec3 pa=curve(max(s-e,0.),aI,aR,w2,a2,c2), pb=curve(min(s+e,1.),aI,aR,w2,a2,c2);
  vec4 mv=modelViewMatrix*vec4(p,1.); vec3 tv=mat3(modelViewMatrix)*(pb-pa);
  vec3 ev=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz);
  vec3 sd=cross(tv,ev); float l=length(sd); sd=l>1e-9?sd/l:vec3(1.,0.,0.);
  float sc=length(modelViewMatrix[0].xyz); if(a<=.001) w=0.;
  mv.xyz+=sd*aS.y*w*sc; gl_Position=projectionMatrix*mv;
  vS=aS.y; vU=s; vI=aI; vR=aR; vA=a; vW=w; vC=col; vP=p; vZ=mv.z; vZc=(modelViewMatrix*vec4(cc,1.)).z; }`;
  const fs = /* glsl */`${NZ}
uniform float uT; uniform float uHalf; ${VAR}
${frag}
void main(){ if(uHalf*(vZ-vZc)<0.||vA<=.001) discard; vec4 c=shade(); if(c.a<.003&&c.r+c.g+c.b<.003) discard; gl_FragColor=c; }`;
  const mk = (h) => smat(vs, fs, Object.assign({}, base, { uHalf: U(h) }), mob, { side: THREE.DoubleSide, defines: Object.assign(defs(mob), { SEG: seg + '.' }) });
  const meshes = split ? [addMesh(parent, g, mk(-1), ro), addMesh(parent, g, mk(1), roFront)] : [addMesh(parent, g, mk(0), ro)];
  if (REFS) REFS.push(meshes);
  return { u: base, meshes, geo: g, tris: n * seg * 2 };
}

// ---------------------------------------------------------------- 小光點／塵煙（instanced 朝鏡頭方片）
// part GLSL：void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col)；stretch>0 依速度拉長成細條
// frag GLSL：vec4 shadeP()（vUv -1..1、vA、vC、vR、vI）
const QUAD = new THREE.IcosahedronGeometry(1, 1); QUAD.userData.shared = true;   /* 立體：每顆粒子是一顆球，不是平面方片 */
function particles(parent, o) {
  const { n, seed = 3, part, frag, uniforms = {}, mob = false, ro = 6, split = false, roFront = 9, stretch = 0 } = o;
  const g = geoOf('pt' + n + '|' + seed, () => {   // 效能：同樣（顆數、種子）的粒子共用一份幾何（都不會被釋放，才可以共用 QUAD 的頂點）
    const g0 = new THREE.InstancedBufferGeometry();
    g0.index = QUAD.index; g0.setAttribute('position', QUAD.getAttribute('position'));
    const R = rng(seed), ar = new Float32Array(n * 4), id = new Float32Array(n);
    for (let i = 0; i < n; i++) { ar.set([R(), R(), R(), R()], i * 4); id[i] = i; }
    g0.setAttribute('iR', new THREE.InstancedBufferAttribute(ar, 4)); g0.setAttribute('iI', new THREE.InstancedBufferAttribute(id, 1));
    g0.instanceCount = n; return g0;
  });
  const base = Object.assign({ uT: U(0), uStr: U(stretch) }, uniforms);
  const VAR = `varying vec2 vUv; varying float vA; varying vec3 vC; varying vec4 vR; varying float vI; varying float vZ; varying float vZc;`;
  const vs = /* glsl */`${NZV}
uniform float uT; uniform float uStr; attribute vec4 iR; attribute float iI; ${VAR}
vec3 gC=vec3(0.);
${part}
void main(){ vec3 p,col,c0; float sz,a,s0,a0; part(iI,iR,uT,p,sz,a,col); vec3 cc=gC;
  vec4 mv=modelViewMatrix*vec4(p,1.); float sc=length(modelViewMatrix[0].xyz); float S=sz*sc;
  vec2 off=position.xy*S;
  if(uStr>0.){ vec3 p0; part(iI,iR,uT-.035,p0,s0,a0,c0); vec2 v=(mv.xy-(modelViewMatrix*vec4(p0,1.)).xy)*uStr; float L=length(v);
    if(L>S){ vec2 d=v/L; off=vec2(-d.y,d.x)*position.x*S+d*position.y*(L*.5+S); mv.xy-=v*.5; } }
  if(a<=.001) off*=0.;
  mv.xy+=off; vec4 m3=mv; m3.z+=position.z*S; gl_Position=projectionMatrix*m3; vUv=position.xy; vA=a; vC=col; vR=iR; vI=iI; vZ=mv.z; vZc=(modelViewMatrix*vec4(cc,1.)).z; }`;
  const fs = /* glsl */`${NZ}
uniform float uT; uniform float uHalf; ${VAR}
${frag}
void main(){ if(uHalf*(vZ-vZc)<0.||vA<=.001) discard; vec4 c=shadeP(); if(c.a<.003&&c.r+c.g+c.b<.003) discard; gl_FragColor=c; }`;
  const mk = (h) => smat(vs, fs, Object.assign({}, base, { uHalf: U(h) }), mob);
  const meshes = split ? [addMesh(parent, g, mk(-1), ro), addMesh(parent, g, mk(1), roFront)] : [addMesh(parent, g, mk(0), ro)];
  if (REFS) REFS.push(meshes);
  return { u: base, meshes, geo: g, tris: n * 2 };
}
// 光暈／火花：在多邊形外框（半徑約 .87）之前衰減到 0（看不到八角形）；光暈做色調壓縮 c/(1+max(c))，不會整片洗白
const P_GLOW = /* glsl */`vec4 shadeP(){ float d=dot(vUv,vUv)/.75; float g=max(0.,1.-d); float c=g*g*g*g; g*=g; vec3 k=(vC*g+vec3(1.)*c*.6)*vA*1.6; k=k*1.3/(1.+max(k.r,max(k.g,k.b))); return vec4(k,g*vA*.45); }`;
const P_SPARK = /* glsl */`vec4 shadeP(){ float d=dot(vUv,vUv)/.75; float g=max(0.,1.-d); g*=g; return vec4(vC*g*vA*2.,g*vA*.8); }`;
// 塵煙：程序雜訊邊緣的軟團；vC＝本色，vR.w 決定雜訊
const P_PUFF = /* glsl */`vec4 shadeP(){ float l=length(vUv); float n=vn(vec3(vUv*1.8+vR.xy*20.,uT*.35+vR.z*9.));
  if(l+(n-.5)*.55-.125>=1.) return vec4(0.);   // 效能：邊緣外面一定是 0（第二層雜訊最多只能往內補 0.125）→ 不算第二層（結果一樣）
  float n2=.5; if(uDt>0.){ n2=vn(vec3(vUv*4.2+vR.yz*13.,uT*.5)); if(uDt<1.) n2=mix(.5,n2,uDt); }   // 效能：品質降低時第二層淡成平均值
  float m=smoothstep(1.,.25,l+(n-.5)*.55+(n2-.5)*.25); float sh=.78+.3*(vUv.y*.5+.5)*n; return vec4(vC*sh*m*vA,m*vA); }`;
const P_GRAIN = /* glsl */`vec4 shadeP(){ float l=length(vUv); float m=smoothstep(1.,.45,l); return vec4(vC*m*vA,m*vA); }`;

// ---------------------------------------------------------------- 立體小石塊（instanced 低多邊形，真的 3D，自己寫深度）
// rock GLSL：void rock(float id,vec4 r,float t,out vec3 pos,out float sz,out vec3 tint,out float hot)
function rockGeo() {
  const g0 = new THREE.IcosahedronGeometry(1, 0); const p = g0.getAttribute('position');
  for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i); const k = 0.72 + 0.5 * (Math.sin(x * 12.9 + y * 78.2 + z * 37.7) * 0.5 + 0.5); p.setXYZ(i, x * k, y * k * 0.8, z * k); }
  const g = g0.index ? g0.toNonIndexed() : g0; g.computeVertexNormals(); return g;
}
const ROCK = rockGeo(); ROCK.userData.shared = true;
function rocks(parent, o) {
  const { n, seed = 7, rock, uniforms = {}, mob = false, ro = 7 } = o;
  const g = geoOf('rk' + n + '|' + seed, () => {   // 效能：同樣（顆數、種子）的石塊共用一份幾何
    const g0 = new THREE.InstancedBufferGeometry();
    g0.setAttribute('position', ROCK.getAttribute('position')); g0.setAttribute('normal', ROCK.getAttribute('normal'));
    const R = rng(seed), ar = new Float32Array(n * 4), id = new Float32Array(n);
    for (let i = 0; i < n; i++) { ar.set([R(), R(), R(), R()], i * 4); id[i] = i; }
    g0.setAttribute('iR', new THREE.InstancedBufferAttribute(ar, 4)); g0.setAttribute('iI', new THREE.InstancedBufferAttribute(id, 1));
    g0.instanceCount = n; return g0;
  });
  const base = Object.assign({ uT: U(0) }, uniforms);
  const vs = /* glsl */`${NZV}
uniform float uT; attribute vec4 iR; attribute float iI; varying vec3 vN; varying vec3 vT; varying float vH; varying float vK; varying vec3 vL;
${rock}
void main(){ vec3 pos,tint; float sz,hot; rock(iI,iR,uT,pos,sz,tint,hot);
  vec3 ax=normalize(iR.xyz-.5+.001); float ang=uT*(1.5+5.*iR.w)+iI*1.7; vec3 sh=vec3(1.,.6+.5*iR.y,.75+.4*iR.z);
  vec3 lp=rotAx(position*sh,ax,ang)*sz+pos; vec3 ln=rotAx(normal/sh,ax,ang);
  vec4 mv=modelViewMatrix*vec4(lp,1.); vN=normalize(normalMatrix*ln); vT=tint; vH=hot; vK=sz; vL=position*sh+iR.xyz*7.; gl_Position=projectionMatrix*mv; }`;
  const fs = /* glsl */`${NZ} uniform float uT; varying vec3 vN; varying vec3 vT; varying float vH; varying float vK; varying vec3 vL;
void main(){ if(vK<=.0005) discard; vec3 n=normalize(vN); float l=clamp(dot(n,normalize(vec3(-.35,.8,.5))),0.,1.);
  vec3 c=vT*(.32+.85*l)+vec3(1.,.9,.75)*pow(1.-abs(n.z),3.)*.18;
  if(vH>0.){ // 熔岩石：暗色岩＋會脈動的發光裂縫（兩層裂紋網）＋邊緣一點熱光
    float c1=pow(rid(vn(vL*2.6)),16.), c2=pow(rid(vn(vL*5.8+3.1)),22.)*.75; float cr=clamp(c1+c2,0.,1.); float pul=.8+.2*sin(uT*4.+vL.x*5.);
    vec3 lava=mix(vec3(.95,.22,.02),vec3(1.,.78,.32),cr*cr)*pul*1.5; c=mix(c,lava,smoothstep(.05,.6,cr)*vH);
    c+=vec3(1.,.38,.06)*vH*pow(1.-abs(n.z),2.5)*.35*pul; }
  gl_FragColor=vec4(c,1.); }`;
  const m = smat(vs, fs, base, mob, { depthWrite: true, depthTest: true });
  const meshes = [addMesh(parent, g, m, ro)]; if (REFS) REFS.push(meshes);
  return { u: base, meshes, geo: g, tris: n * 20 };
}

// ---------------------------------------------------------------- CPU 閃電（3D 折線＋分岔，寬度朝鏡頭）
// 中點位移 3D 鋸齒折線。效能：寫進預先配置好的暫存陣列（每個 slot 兩塊，輪流當來源／目的），不再每道閃電、每一層都配置新陣列；
//   亂數取用的順序、算式都跟以前一樣 → 形狀完全一樣。回傳暫存陣列（下次用同一個 slot 會被蓋掉），點數在 jagN
const JAG = []; let jagN = 0;
function jagS(slot, r, ax, ay, az, bx, by, bz, levels, rough) {
  const need = ((1 << levels) + 1) * 3; let S = JAG[slot];
  if (!S || S[0].length < need) S = JAG[slot] = [new Float64Array(need), new Float64Array(need)];
  let P = S[0], Q = S[1], n = 2, ro = rough; P[0] = ax; P[1] = ay; P[2] = az; P[3] = bx; P[4] = by; P[5] = bz;
  for (let L = 0; L < levels; L++) {
    let o = 0;
    for (let i = 0; i < n - 1; i++) {
      const x0 = P[i * 3], y0 = P[i * 3 + 1], z0 = P[i * 3 + 2], x1 = P[i * 3 + 3], y1 = P[i * 3 + 4], z1 = P[i * 3 + 5];
      let dx = x1 - x0, dy = y1 - y0, dz = z1 - z0; const len = Math.hypot(dx, dy, dz) || 1e-6; dx /= len; dy /= len; dz /= len;
      let rx = r() * 2 - 1, ry = r() * 2 - 1, rz = r() * 2 - 1; const d = rx * dx + ry * dy + rz * dz; rx -= d * dx; ry -= d * dy; rz -= d * dz;
      const s = len * ro; Q[o] = x0; Q[o + 1] = y0; Q[o + 2] = z0; Q[o + 3] = (x0 + x1) / 2 + rx * s; Q[o + 4] = (y0 + y1) / 2 + ry * s; Q[o + 5] = (z0 + z1) / 2 + rz * s; o += 6;
    }
    Q[o] = P[n * 3 - 3]; Q[o + 1] = P[n * 3 - 2]; Q[o + 2] = P[n * 3 - 1]; n = n * 2 - 1; const T = P; P = Q; Q = T; ro *= 0.55;
  }
  jagN = n; return P;
}
const BOLT_VS = /* glsl */`attribute vec3 tang; attribute vec3 aw; varying float vS; varying float vB; varying float vK;
void main(){ vec4 mv=modelViewMatrix*vec4(position,1.); vec3 tv=mat3(modelViewMatrix)*tang;
 vec3 e=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); vec3 sd=cross(tv,e); float l=length(sd); sd=l>1e-9?sd/l:vec3(1.,0.,0.);
 float sc=length(modelViewMatrix[0].xyz); vec4 c0=projectionMatrix*mv; float px=2.*c0.w/(projectionMatrix[1][1]*720.);
 float hw=max(aw.y*sc,px*2.); mv.xyz+=sd*aw.x*hw; gl_Position=projectionMatrix*mv; vS=aw.x; vB=aw.z; vK=aw.y*sc/hw; }`;
// 俐落細絲：白芯只在正中一條細線、紫色光暈收窄、外圈一般混色的深紫描邊（亮背景讀得出來，不會變粉色麵條）
const BOLT_FS = /* glsl */`uniform vec3 uCore; uniform vec3 uHalo; uniform vec3 uInk; uniform float uHaloA; varying float vS; varying float vB; varying float vK;
void main(){ float d=abs(vS); float cw=mix(.6,.3,smoothstep(.25,1.,vK)); float core=smoothstep(cw,cw*.25,d); float h=exp(-d*d*6.)*(1.-d*d);
 float ink=smoothstep(cw*.8,cw*1.8,d)*smoothstep(1.,.75,d)*mix(.35,1.,smoothstep(.2,.8,vK));
 float b=clamp(vB,0.,3.), bm=min(b,1.);
 vec3 c=mix(uHalo,uCore,.85*smoothstep(.12,.75,b))*core*(.8+.35*min(b,1.6))+uHalo*h*(.5+.3*min(b,2.))*(1.-core);
 float aI=ink*.42*sqrt(bm)*(1.-.5*h); float a=clamp(core*bm+h*uHaloA*1.3*bm*(1.-core)+aI,0.,1.);
 gl_FragColor=vec4(c+uInk*aI,a); }`;
class Bolts {
  constructor(parent, maxV, o = {}) {
    this.maxV = maxV; const g = this.geo = new THREE.BufferGeometry();
    this.pos = new Float32Array(maxV * 3); this.tan = new Float32Array(maxV * 3); this.aw = new Float32Array(maxV * 3); this.idx = new Uint16Array(maxV * 3);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(D)); g.setAttribute('tang', new THREE.BufferAttribute(this.tan, 3).setUsage(D));
    g.setAttribute('aw', new THREE.BufferAttribute(this.aw, 3).setUsage(D)); g.setIndex(new THREE.BufferAttribute(this.idx, 1).setUsage(D));
    const m = new THREE.ShaderMaterial(Object.assign({ uniforms: { uCore: U(new THREE.Color(...(o.core || [1, 0.97, 1]))), uHalo: U(new THREE.Color(...(o.halo || [0.6, 0.35, 1]))), uInk: U(new THREE.Color(...(o.ink || [0.27, 0.08, 0.62]))), uHaloA: U(o.haloA ?? 0.6) },
      vertexShader: BOLT_VS, fragmentShader: BOLT_FS, transparent: true, depthWrite: false, side: THREE.DoubleSide }, PREMUL));
    this.mesh = addMesh(parent, g, m, o.ro ?? 8); this.n = 0; this.ni = 0;
    g.setDrawRange(0, 0); if (REFS) REFS.push(this);
  }
  clear() { this.n = 0; this.ni = 0; this.geo.setDrawRange(0, 0); }
  begin() { this.n = 0; this.ni = 0; }
  // np：只用 P 的前 np 個點（不給＝全部）
  line(P, w0, w1, b0, b1, np = P.length / 3) {
    if (np < 2 || this.n + np * 2 > this.maxV) return;
    const { pos, tan, aw, idx } = this; let v = this.n;
    for (let i = 0; i < np; i++) {
      const u = i / (np - 1), a = Math.max(0, i - 1), c = Math.min(np - 1, i + 1);
      const tx = P[c * 3] - P[a * 3], ty = P[c * 3 + 1] - P[a * 3 + 1], tz = P[c * 3 + 2] - P[a * 3 + 2];
      for (let s = 0; s < 2; s++) {
        pos[v * 3] = P[i * 3]; pos[v * 3 + 1] = P[i * 3 + 1]; pos[v * 3 + 2] = P[i * 3 + 2]; tan[v * 3] = tx; tan[v * 3 + 1] = ty; tan[v * 3 + 2] = tz;
        aw[v * 3] = s ? 1 : -1; aw[v * 3 + 1] = lerp(w0, w1, u); aw[v * 3 + 2] = lerp(b0, b1, u); v++;
      }
      if (i < np - 1) { const q = v - 2, n = this.ni; idx[n] = q; idx[n + 1] = q + 1; idx[n + 2] = q + 2; idx[n + 3] = q + 2; idx[n + 4] = q + 1; idx[n + 5] = q + 3; this.ni = n + 6; }   // 效能：直接寫，不每段配置一個小陣列
    }
    this.n = v;
  }
  // 一道會分岔的閃電（a、b＝[x, y, z]）
  strike(r, a, b, lv, rough, w, br, bright, depth = 2, grow = 1) { this.strikeS(r, a[0], a[1], a[2], b[0], b[1], b[2], lv, rough, w, br, bright, depth, grow); }
  // 效能：座標直接傳數字、折線放在暫存陣列（每一層分岔用自己的 slot：主幹的點在分岔算完之後還要用）、只畫前 cut 個點時不再複製一份
  strikeS(r, ax, ay, az, bx, by, bz, lv, rough, w, br, bright, depth, grow) {
    const P = jagS(depth, r, ax, ay, az, bx, by, bz, lv, rough); const n = jagN; const cut = Math.max(2, Math.floor((n - 1) * clamp01(grow)) + 1);
    this.line(P, w, w * 0.45, bright, bright * 0.7, cut < n ? cut : n);
    if (depth <= 0) return;
    const L = Math.hypot(bx - ax, by - ay, bz - az);
    for (let k = 0; k < br; k++) {
      const f = 0.15 + 0.65 * r(), i = Math.floor(f * (n - 1)); if (i >= cut - 1) { r(); r(); r(); r(); continue; }
      const sx = P[i * 3], sy = P[i * 3 + 1], sz = P[i * 3 + 2]; const dx = (bx - ax) / L, dy = (by - ay) / L, dz = (bz - az) / L;
      const z = r() * 2 - 1, an = r() * 6.2832, q = Math.sqrt(1 - z * z); let ex = dx + Math.cos(an) * q * 0.9, ey = dy + z * 0.9, ez = dz + Math.sin(an) * q * 0.9;
      const bl = L * (0.18 + 0.25 * r()) / (Math.hypot(ex, ey, ez) || 1);
      this.strikeS(r, sx, sy, sz, sx + ex * bl, sy + ey * bl, sz + ez * bl, Math.max(2, lv - 1), 0.32, w * 0.55, Math.max(0, br - 2), bright * 0.8, depth - 1, grow >= 1 ? 1 : clamp01((grow - f) / (1 - f) * 1.5));
    }
  }
  // 效能：只上傳這一格真的有寫的那一段（以前每格整塊頂點＋索引都重傳）；這一格沒有閃電就整個不畫
  end() {
    const g = this.geo, ni = this.ni; g.setDrawRange(0, ni); this.mesh.visible = ni > 0 || FIRST; if (!ni) return;
    for (const k of BOLT_ATTR) { const a = g.attributes[k]; a.clearUpdateRanges(); a.addUpdateRange(0, this.n * 3); a.needsUpdate = true; }
    g.index.clearUpdateRanges(); g.index.addUpdateRange(0, ni); g.index.needsUpdate = true;
  }
}
const BOLT_ATTR = ['position', 'tang', 'aw'];

// ---------------------------------------------------------------- 漏斗（龍捲）共用
// y01：0＝底、1＝頂；物件原點在漏斗中段，高 uH
const FUN = /* glsl */`
uniform float uH; uniform float uR0; uniform float uR1; uniform float uRp; uniform vec3 uLean; uniform float uFade; uniform float uWob;
float frad(float y){ return uR0+(uR1-uR0)*pow(max(y,0.),uRp); }
vec3 fax(float y){ float k=(1.-y)*(1.-y)*.9+y*y*.4-.325;
  return vec3(sin(y*4.1+uT*1.7)*uWob*(.3+y)+uLean.x*k,(y-.5)*uH,cos(y*3.3+uT*1.3)*uWob*(.3+y)+uLean.z*k); }
float fvis(float y){ return smoothstep(0.,.22,uFade*1.25-y)*min(1.,uFade*2.5); }`;
function funnelU(o) {
  return { uH: U(o.H ?? 2.5), uR0: U(o.R0), uR1: U(o.R1), uRp: U(o.Rp), uLean: U(new V3()), uFade: U(0), uWob: U(o.wob ?? 0.07) };
}
// 漏斗網格殼：頂點著色器把圓柱捲成漏斗；ang 由 uv 算（避免接縫）
const SHELL_VS = /* glsl */`${NZV} uniform float uT; ${FUN} uniform float uRm; uniform float uBulge; uniform float uTw; uniform float uSp;
varying float vY; varying float vAng; varying vec3 vP; varying vec3 vN; varying vec3 vV;
void main(){ float y=position.y+.5; float ang=uv.x*6.2832; float u=ang-y*uTw+uT*uSp;
  float r=frad(y)*uRm*(1.+uBulge*(vn(vec3(cos(u)*1.7,y*4.-uT*.8,sin(u)*1.7))-.5));
  vec3 p=fax(y)+vec3(sin(ang)*r,0.,cos(ang)*r);
  float dr=(frad(min(y+.03,1.))-frad(max(y-.03,0.)))/.06*uRm/uH;
  vec3 nrm=normalize(vec3(sin(ang),-dr,cos(ang)));
  vec4 mv=modelViewMatrix*vec4(p,1.); vN=normalize(normalMatrix*nrm); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz);
  vY=y; vAng=ang; vP=p; gl_Position=projectionMatrix*mv; }`;
function funnelShell(parent, fu, mob, fsBody, o) {
  const rs = mob ? 14 : o.rad ?? 20, hs = mob ? 9 : o.hs ?? 11;
  const g = geoOf('fn' + rs + '|' + hs, () => new THREE.CylinderGeometry(1, 1, 1, rs, hs, true));   // 效能：漏斗的圓柱網格共用一份
  const base = Object.assign({}, fu, { uRm: U(o.rm ?? 1), uBulge: U(o.bulge ?? 0.15), uTw: U(o.tw ?? 5), uSp: U(o.sp ?? 2.2) }, o.uniforms || {});
  const fs = /* glsl */`${NZ} uniform float uT; ${FUN} uniform float uRm; uniform float uTw; uniform float uSp; uniform float uFront;
varying float vY; varying float vAng; varying vec3 vP; varying vec3 vN; varying vec3 vV;
${fsBody}`;
  const mk = (front) => smat(SHELL_VS, fs, Object.assign({}, base, { uT: fu.uT, uFront: U(front) }), mob, { side: front ? THREE.FrontSide : THREE.BackSide, back: !front });
  const ms = [];
  if (o.back !== false) ms.push(addMesh(parent, g, mk(0), o.roBack ?? 2));
  if (o.front !== false) ms.push(addMesh(parent, g, mk(1), o.roFront ?? 7));
  if (REFS) REFS.push(ms);
  return { meshes: ms, geo: g, u: base, tris: g.index.count / 3 };
}

// 跟著手：pos＋速度 → 漏斗下段落後的傾斜；fade 0..1（沒給就 0.7 秒自動出現）
// obj＝池化的那一整組（root）；位置、縮放在它的外層（obj.parent＝這次施放回傳的 obj）
function stormDriver(obj, fu, all) {
  const last = new V3(), vel = new V3(), lean = new V3(), tmp = new V3(); let hasLast = false, fade = 0, had = false;
  const drive = (t, dt, st = {}) => {
    dt = Math.max(dt || 0.016, 1e-3); const O = obj.parent;
    if (st.pos) {
      if (hasLast) { tmp.subVectors(st.pos, last).divideScalar(dt); vel.lerp(tmp, 1 - Math.exp(-dt * 6)); }
      last.copy(st.pos); hasLast = true; O.position.copy(st.pos);
    }
    tmp.copy(vel).multiplyScalar(-0.5 / (O.scale.x || 1)); if (tmp.length() > 0.8) tmp.setLength(0.8);
    lean.lerp(tmp, 1 - Math.exp(-dt * 4)); fu.uLean.value.copy(lean);
    if (st.fade !== undefined) { fade = st.fade; had = true; } else fade = Math.min(1, t / 0.7);
    fu.uFade.value = fade; fu.uT.value = t; for (const s of all) if (s.u.uT !== fu.uT) s.u.uT.value = t;
    obj.visible = fade > 0 || FIRST;   // 效能：完全淡出時（每個部分的不透明度都乘上 fade → 全是 0）整組不畫
    return !(had && fade <= 0 && t > 0.2);
  };
  drive.reset = () => { hasLast = false; vel.set(0, 0, 0); lean.set(0, 0, 0); fade = 0; had = false; };   // 重用時回到一開始
  return drive;
}

// ============================================================== 1. 火龍捲
export function createFireTornado(opts = {}) { return pooled('ft' + (opts.mobile ? 1 : 0), opts, () => buildFireTornado(!!opts.mobile)); }
function buildFireTornado(mob) {
  const obj = new THREE.Group();   // 池化的那一整組（外層 obj 由 pooled 每次新建）
  // V0.1.27（組合技融合）：照 ref-combo-fusion-tornado 改成高、窄的漏斗（高：寬 ≈ 2.5：1），外殼是亮橘／暗紅交替的平面色帶
  const fu = Object.assign({ uT: U(0) }, funnelU({ R0: 0.1, R1: 0.52, Rp: 1.2, wob: 0.07 }));
  // V0.1.28 classic：外殼換回 V0.1.26 的絲狀火焰（柔光寫實）；漏斗維持高、窄（高：寬 ≈ 2.5：1）
  const FIRE_SHELL = /* glsl */`uniform float uHot;
void main(){ float y=vY; float v0=fvis(y)*smoothstep(0.,.06,y); if(v0<=0.) discard;   // 效能：還沒長到這個高度（或最底那一圈）→ 不透明度一定是 0，不算雜訊（結果一樣）
  float fr=abs(dot(normalize(vN),vV)); float u=vAng-y*uTw+uT*uSp;
  vec3 q=vec3(cos(u)*1.25,y*2.6-uT*1.0,sin(u)*1.25);
  float f=fbm(q*1.25+vec3(0.,-uT*.4,0.)); if(y+(f-.5)*.4>=1.) discard;   // 效能：頂端已經淡到 0（細火絲只會讓它更淡）→ 不算細火絲（結果一樣）
  float w=wisps(q*1.9+vec3(3.,-uT*.7,0.),uT);
  float th=mix(2.3,1.,fr);
  float dens=((f-.36)*2.6+w*1.05+uHot*.5)*th;
  float vis=v0*smoothstep(1.,.7,y+(f-.5)*.4+w*.1);
  float heat=clamp(dens*.55+(1.-y)*.2+uHot*.3,0.,1.3);
  vec3 c=fireRamp(heat)*(.85+w*.9);
  float soot=(1.-uHot)*smoothstep(.5,.12,heat)*smoothstep(.1,.45,dens*.5);   // fx1：火焰外緣比較冷的地方＝帶煤灰的暗紅黑煙（核心→火焰→煙有層次，亮背景讀得出來）
  c=mix(c,vec3(.085,.05,.035)+fireRamp(heat)*.12,soot*.8);
  float sm=smoothstep(.55,1.,y); c=mix(c,vec3(.06,.045,.04)*(1.+f),sm*.9);
  float al=clamp(dens*.5+soot*.22+sm*.12,0.,.95)*vis*(uFront>.5?1.:.85); if(uHot>.5) al*=.9;
  gl_FragColor=vec4(c*al,al); }`;
  const back = funnelShell(obj, fu, mob, FIRE_SHELL, { rm: 1.0, tw: 5.5, sp: 2.4, roBack: 2, front: false, bulge: 0.4, uniforms: { uHot: U(0) } });
  const core = funnelShell(obj, fu, mob, FIRE_SHELL, { rm: 0.5, tw: 6.5, sp: 3.4, back: false, roFront: 4, bulge: 0.25, uniforms: { uHot: U(1) } });
  const front = funnelShell(obj, fu, mob, FIRE_SHELL, { rm: 1.0, tw: 5.5, sp: 2.4, back: false, roFront: 6, bulge: 0.4, uniforms: { uHot: U(0) } });
  // 火舌：沿漏斗螺旋往上竄
  const tongues = ribbons(obj, { n: mob ? 12 : 22, seg: mob ? 12 : 18, seed: 11, mob, split: true, ro: 3, roFront: 7, uniforms: fu,
    curve: /* glsl */`${FUN}
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float ph=fract(uT*(.32+.22*r.y)+r.x); float L=.2+.28*r.z; float y=-.12+ph*1.2+(s-.5)*L; float yc=clamp(y,0.,1.);
  float th=r.w*6.2832-uT*(2.4+.8*r.y)+y*5.5; float rr=frad(yc)*(.9+.5*r.z*r.z)+s*.06*r.z;
  vec3 c=fax(yc); gC=c; w=(.04+.08*r.y)*(.55+.9*frad(yc))*pow(1.-s,.7)*smoothstep(0.,.2,s);
  a=sin(3.1416*s)*smoothstep(0.,.15,ph)*smoothstep(1.,.75,ph)*fvis(yc)*step(0.,y)*step(y,1.)*(1.-smoothstep(.7,1.,yc)*.6); col=vec3(0.);
  return c+vec3(cos(th)*rr,0.,sin(th)*rr); }`,
    frag: /* glsl */`vec4 shade(){ float x=abs(vS); float n=vn(vec3(vU*4.-uT*3.,vS*1.2,vI*7.3)), n2=vn(vec3(vU*10.-uT*5.,vS*2.5,vI*3.1));
  float fil=pow(rid(vn(vec3(vU*2.5-uT*2.,vS*3.2,vI*1.7))),5.)+pow(rid(vn(vec3(vU*5.-uT*3.,vS*6.,vI*2.9))),7.)*.7;
  float edge=1.-x; float body=smoothstep(0.,.5,edge-(n-.5)*1.1-(n2-.5)*.45-vU*.3);
  float heat=body*.5+fil*body*.55+(1.-vU)*.12; vec3 c=fireRamp(heat)*(.9+fil*.7); float al=body*vA*.8; return vec4(c*al,al); }` });
  // 底部地面火焰：短火舌往上舔
  const base = ribbons(obj, { n: mob ? 6 : 12, seg: 8, seed: 13, mob, split: true, ro: 3, roFront: 7, uniforms: fu,
    curve: /* glsl */`${FUN}
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float ph=fract(uT*(.9+.5*r.y)+r.x); float an=r.w*6.2832+uT*.6; float rr=.08+.22*r.z;
  vec3 c=fax(0.); gC=c; vec3 p=c+vec3(cos(an)*rr*(1.+s*.2),s*(.25+.35*r.y)*(1.-ph*.4),sin(an)*rr*(1.+s*.2));
  p.x+=sin(s*4.+uT*6.+r.x*9.)*.04; w=(.05+.05*r.z)*pow(1.-s,.6)*(.4+.6*smoothstep(0.,.15,s)); a=sin(3.1416*(1.-pow(1.-ph,2.)))*smoothstep(1.,.6,s)*fvis(0.); col=vec3(0.); return p; }`,
    frag: /* glsl */`vec4 shade(){ float x=abs(vS); float n=vn(vec3(vU*3.-uT*6.,vS*1.5,vI*5.)), n2=vn(vec3(vU*7.-uT*9.,vS*3.,vI*2.)); float edge=1.-x;
  float fil=pow(rid(vn(vec3(vU*2.-uT*3.,vS*3.,vI*1.3))),5.);
  float body=smoothstep(0.,.5,edge-(n-.5)*1.2-(n2-.5)*.5-vU*.35); vec3 c=fireRamp(body*(1.-vU*.55)*.85+fil*.3+.08)*(1.+fil*.5); float al=body*vA*.75; return vec4(c*al,al); }` });
  // 火星：螺旋往上、往外甩
  const embers = particles(obj, { n: mob ? 60 : 140, seed: 17, mob, ro: 9, stretch: 1.2, uniforms: fu,
    part: /* glsl */`${FUN}
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float ph=fract(t*(.25+.25*r.y)+r.x); float y=r.z*.75+ph*.45; float th=r.w*6.2832-t*(2.+r.y)+y*5.;
  float rr=frad(y)*(1.05+ph*1.3); pos=fax(clamp(y,0.,1.))+vec3(cos(th)*rr,(y-clamp(y,0.,1.))*uH,sin(th)*rr);
  sz=.008+.014*r.y; a=smoothstep(0.,.1,ph)*smoothstep(1.,.6,ph)*fvis(min(y,1.)); col=mix(vec3(1.,.45,.08),vec3(1.,.85,.45),r.y); }`,
    frag: P_SPARK });
  // 頂端黑煙
  const smoke = particles(obj, { n: mob ? 12 : 26, seed: 19, mob, ro: 1, uniforms: fu,
    part: /* glsl */`${FUN}
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float ph=fract(t*.2+r.x); float y=.8+ph*.42; float th=r.w*6.2832-t*1.1; float rr=frad(1.)*(.45+.6*r.z+ph*.45);
  pos=fax(1.)+vec3(cos(th)*rr,(y-1.)*uH+.05,sin(th)*rr); sz=(.12+.11*r.y)*(.7+ph*.8); a=smoothstep(0.,.2,ph)*smoothstep(1.,.5,ph)*.34*fvis(1.);
  col=vec3(.1,.08,.07)+vec3(.45,.16,.03)*pow(1.-ph,2.)*.6; }`,
    frag: P_PUFF });
  // fx1：被捲起來的焦黑碎塊（少數燒紅），沿漏斗下半段螺旋往上
  const debris = rocks(obj, { n: mob ? 6 : 12, seed: 21, mob, ro: 5, uniforms: fu,
    rock: /* glsl */`${FUN}
void rock(float id,vec4 r,float t,out vec3 pos,out float sz,out vec3 tint,out float hot){
  float y=fract(r.z+t*(.08+.06*r.y))*.75; float th=r.w*6.2832-t*(2.6+1.2*r.x)+y*4.; float rr=frad(y)*(1.15+.5*r.x);
  pos=fax(y)+vec3(cos(th)*rr,0.,sin(th)*rr); sz=(.016+.03*r.y*r.y)*smoothstep(0.,.08,y)*smoothstep(.75,.6,y)*fvis(y);
  tint=mix(vec3(.09,.07,.06),vec3(.2,.15,.12),r.x); hot=step(.55,r.y); }` });
  const all = [tongues, base, embers, smoke, core, debris];
  const drive = stormDriver(obj, fu, all);
  return { root: obj, update: drive, reset: drive.reset };
}

// ============================================================== 2. 雷雲
export function createThunderCloud(opts = {}) { return pooled('tc' + (opts.mobile ? 1 : 0), opts, () => buildThunderCloud(!!opts.mobile)); }
function buildThunderCloud(mob) {
  const obj = new THREE.Group();   // 池化的那一整組
  const fu = Object.assign({ uT: U(0) }, funnelU({ R0: 0.15, R1: 1.0, Rp: 1 }));
  const NP = mob ? 28 : 46, R = rng(29);
  const P = []; for (let i = 0; i < NP; i++) {
    const a = R() * 6.2832, rr = Math.sqrt(R()) * 1.0, big = R();
    P.push({ a, rr, y: 0.7 + (R() - 0.5) * 0.24 + (1 - rr) * 0.2, rad: (0.2 + 0.2 * big * big) * (1 - rr * 0.15) * (mob ? 1.15 : 1), sp: 0.22 + 0.15 * (1 - rr), ph: R() });
  }
  // 雲團：instanced 球形 impostor（法線由球面重建，雜訊取 3D 球面座標 → 從任何角度看都一致），CPU 每次畫前依深度排序
  const g = new THREE.InstancedBufferGeometry(); g.index = QUAD.index ? QUAD.index.clone() : null; g.setAttribute('position', QUAD.getAttribute('position').clone());   // 這份幾何會被釋放 → 頂點自己複製一份，不跟共用的 QUAD 共用（釋放時會連 QUAD 的頂點一起刪掉）
  const iC = new Float32Array(NP * 4), iS = new Float32Array(NP);
  g.setAttribute('iC', new THREE.InstancedBufferAttribute(iC, 4).setUsage(THREE.DynamicDrawUsage)); g.setAttribute('iS', new THREE.InstancedBufferAttribute(iS, 1).setUsage(THREE.DynamicDrawUsage));
  g.instanceCount = NP;
  const flashes = [new THREE.Vector4(), new THREE.Vector4(), new THREE.Vector4()];
  const cu = { uT: fu.uT, uFade: fu.uFade, uFl: U(flashes) };
  const cvs = /* glsl */`attribute vec4 iC; attribute float iS; varying vec2 vUv; varying vec3 vCtr; varying float vRad; varying float vS;
void main(){ vec4 mv=modelViewMatrix*vec4(iC.xyz,1.); float sc=length(modelViewMatrix[0].xyz); mv.xy+=position.xy*iC.w*1.25*sc;
  vec4 m3=mv; m3.z+=position.z*iC.w*1.25*sc; gl_Position=projectionMatrix*m3; vUv=position.xy*1.25; vCtr=iC.xyz; vRad=iC.w; vS=iS; }`;
  const cfs = /* glsl */`${NZ} uniform float uT; uniform float uFade; uniform vec4 uFl[3]; varying vec2 vUv; varying vec3 vCtr; varying float vRad; varying float vS;
void main(){ float d2=dot(vUv,vUv); if(d2>1.5625) discard;
  vec3 nv=vec3(vUv,sqrt(max(0.,1.-d2))); vec3 nw=normalize((vec4(nv,0.)*viewMatrix).xyz);   // 世界＝物件（雲不旋轉物件本身）
  vec3 P=vCtr+nw*vRad; float n=fbm(P*2.3+vec3(uT*.12,-uT*.05,vS*7.));
  float edge=1.-sqrt(d2); if(edge*1.1+(n-.5)+.2<=.02) discard;   // 效能：雲團邊緣外面（第二層雜訊最多只能補 0.2）一定是 0 → 不算後面兩層（結果一樣）
  float n2=vn(P*6.5+vec3(0.,uT*.25,vS));
  float m=smoothstep(.02,.3,edge*1.1+(n-.5)*1.0+(n2-.5)*.4); if(m<.005) discard;
  float up=nw.y*.5+.5; float bot=smoothstep(.72,.5,P.y);
  float n3=.5; if(uDt>0.){ n3=vn(P*13.+vec3(vS*3.,0.,uT*.3)); if(uDt<1.) n3=mix(.5,n3,uDt); }   // 效能：品質降低時最細的那層淡成平均值
  float ao=.25+.85*smoothstep(.3,.75,n)+.2*n2+.15*n3;
  // fx1：厚重的鉛灰色積雨雲（頂亮底暗、邊緣一點冷光），只在打雷時被內部的閃光照亮成白紫色
  vec3 c=mix(vec3(.04,.042,.055),vec3(.34,.35,.4),up*.7+n*.3)*ao*(1.-bot*.5);
  c+=vec3(.52,.54,.62)*pow(1.-nv.z,2.5)*.3*up*smoothstep(.4,.8,n2+.3);  // 邊緣透光
  c+=vec3(.06,.045,.1)*(1.-up)*.5;              // 雲底一點點冷紫
  for(int k=0;k<3;k++){ float I=uFl[k].w; if(I>0.){ float dl=length(P-uFl[k].xyz); c+=vec3(.82,.8,1.)*I*exp(-dl*2.2)*(.35+.9*n)*2.; } }
  float al=m*min(1.,uFade*1.6)*.96; gl_FragColor=vec4(c*al,al); }`;
  const cm = smat(cvs, cfs, cu, mob);
  const cloud = addMesh(obj, g, cm, 4);
  // 排序：畫之前用這台相機算遠→近的順序（three 在 onBeforeRender 之前已上傳屬性，所以順序在下一次 update 套用；鏡頭一幀的落差看不出來）
  // 效能：排序不配置任何陣列（以前每次排序都建好幾個陣列，每格排兩次）。從編號順序開始做插入排序：深度一樣的照編號，跟原本的穩定排序結果完全一樣
  const perm = new Uint16Array(NP), zs = new Float64Array(NP); for (let i = 0; i < NP; i++) perm[i] = i;
  let lastCam = null;
  const _v = new V3(), _m = new THREE.Matrix4();
  const pw = new Float32Array(NP * 4);
  const sortBy = (cam) => {
    _m.multiplyMatrices(cam.matrixWorldInverse, obj.matrixWorld);
    for (let i = 0; i < NP; i++) { zs[i] = _v.set(pw[i * 4], pw[i * 4 + 1], pw[i * 4 + 2]).applyMatrix4(_m).z; let j = i - 1; while (j >= 0 && zs[perm[j]] > zs[i]) { perm[j + 1] = perm[j]; j--; } perm[j + 1] = i; }
  };
  const writeInst = () => { for (let k = 0; k < NP; k++) { const i = perm[k] * 4, o = k * 4; iC[o] = pw[i]; iC[o + 1] = pw[i + 1]; iC[o + 2] = pw[i + 2]; iC[o + 3] = pw[i + 3]; iS[k] = perm[k] * 0.37; } g.attributes.iC.needsUpdate = true; g.attributes.iS.needsUpdate = true; };
  cloud.onBeforeRender = (r, s, cam) => { lastCam = cam; sortBy(cam); writeInst(); };
  // 雲下繞著轉的氣流（風）
  const winds = ribbons(obj, { n: mob ? 10 : 20, seg: mob ? 16 : 22, seed: 31, mob, split: true, ro: 2, roFront: 6, uniforms: fu,
    curve: /* glsl */`${FUN}
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float th=r.x*6.2832+uT*(1.4+.6*r.y)+s*(2.+1.5*r.z); float y=.5+.25*r.z-s*(.25+.3*r.w); float rr=(1.05+.3*r.w)*(1.-s*.35);
  w=.006+.012*r.y; a=sin(3.1416*s)*fvis(1.)*.85; col=vec3(0.); return vec3(cos(th)*rr,y,sin(th)*rr); }`,
    frag: /* glsl */`vec4 shade(){ float x=abs(vS); float st=smoothstep(.35,.75,vn(vec3(vU*7.-uT*3.,vI*3.,0.))); float m=pow(1.-x,1.5)*st*vA;
  return vec4(vec3(.6,.62,.7)*m*.8,m*.38); }` });
  // 閃電（fx1：白芯＋淡藍紫光，分岔多一層）
  const bolts = new Bolts(obj, mob ? 1400 : 3600, { ro: 5, core: [1, 0.98, 1], halo: [0.62, 0.56, 1], ink: [0.16, 0.1, 0.4], haloA: 0.7 });
  // fx1：雲下的雨絲（細、淡、斜斜往下落）
  const rain = particles(obj, { n: mob ? 50 : 130, seed: 39, mob, ro: 3, stretch: 1.6, uniforms: fu,
    part: /* glsl */`${FUN}
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float ph=fract(t*(1.3+.5*r.y)+r.x); float an=r.z*6.2832; float R=sqrt(r.w)*.95;
  pos=vec3(cos(an)*R+ph*.12,.5-ph*1.75,sin(an)*R); sz=.0045+.003*r.y; a=fvis(1.)*.55*smoothstep(0.,.06,ph)*smoothstep(1.,.9,ph); col=vec3(.62,.66,.76); }`,
    frag: /* glsl */`vec4 shadeP(){ float m=smoothstep(1.,.3,length(vUv)); return vec4(vC*m*vA*.7,m*vA*.6); }` });
  const impact = particles(obj, { n: 3, seed: 37, mob, ro: 6, uniforms: { uG: U([new THREE.Vector4(), new THREE.Vector4(), new THREE.Vector4()]) },
    part: /* glsl */`uniform vec4 uG[3]; void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  vec4 g=uG[int(id)]; pos=g.xyz; sz=.07; a=g.w*.5; col=vec3(.85,.82,1.); }`, frag: P_GLOW });
  const PER = 0.62;
  const drive = stormDriver(obj, fu, [winds, impact, rain]);
  const flick = (tl) => tl < 0.05 ? 1.5 : tl < 0.085 ? 0.25 : tl < 0.17 ? 1.15 : tl < 0.3 ? (1 - (tl - 0.17) / 0.13) * 0.8 : 0;
  return {
    root: obj,
    update(t, dt, st = {}) {
      const alive = drive(t, dt, st); const fade = fu.uFade.value;
      for (let i = 0; i < NP; i++) {
        const p = P[i]; const a = p.a + t * p.sp; const bob = Math.sin(t * 0.9 + p.ph * 6.28) * 0.025, o = i * 4;
        pw[o] = Math.cos(a) * p.rr * 1.05; pw[o + 1] = p.y + bob; pw[o + 2] = Math.sin(a) * p.rr * 1.05; pw[o + 3] = p.rad * (0.55 + 0.45 * Math.min(1, fade * 1.5));
      }
      if (st.camera) sortBy(st.camera); else if (lastCam) { obj.parent.updateMatrixWorld(); sortBy(lastCam); }
      writeInst();
      bolts.begin(); const G = impact.u.uG.value; for (const g4 of G) g4.w = 0; for (const f of flashes) f.w = 0;
      // 主閃電：每 PER 秒劈一次（偶爾兩道）
      for (let j = 0; j < 3; j++) {
        const k = Math.floor((t - j * 0.21) / PER), tl = t - j * 0.21 - k * PER, r = rng(k * 7919 + j * 131 + 5);
        if (k < 0 || t < 0.35 || (j > 0 && r() < 0.35) || (mob && j === 2)) continue;
        const b = flick(tl) * fade; if (b <= 0.01) continue;
        const an = r() * 6.28, rr = 0.15 + 0.5 * r(); const a = [Math.cos(an) * rr, 0.55, Math.sin(an) * rr];
        const e = [a[0] + (r() - 0.5) * 0.9, -1.25, a[2] + (r() - 0.5) * 0.9];
        const rs = rng(k * 31 + j * 7 + Math.floor(t * 20) * (tl > 0.17 ? 1 : 0));
        bolts.strike(rs, a, e, mob ? 5 : 6, 0.22, 0.036, mob ? 2 : 4, b * 1.45, 2, clamp01(tl / 0.05));
        flashes[j].set(a[0], a[1] + 0.12, a[2], b); G[j].set(e[0], e[1], e[2], tl > 0.05 ? b * 0.9 : 0);
      }
      // 雲裡的小閃光＋短電弧
      const k2 = Math.floor(t / 0.37), tl2 = t - k2 * 0.37, r2 = rng(k2 * 613 + 3); const b2 = (tl2 < 0.06 ? 1 : tl2 < 0.1 ? 0.2 : tl2 < 0.16 ? 0.8 : 0) * fade;
      if (b2 > 0) {
        const an = r2() * 6.28, rr = r2() * 0.8, c = [Math.cos(an) * rr, 0.62 + r2() * 0.15, Math.sin(an) * rr];
        flashes[2].set(c[0], c[1], c[2], b2 * 0.8);
        const an2 = an + 0.8 + r2() * 1.2; bolts.strike(rng(k2 * 17 + Math.floor(t * 25)), c, [Math.cos(an2) * (rr + 0.3), c[1] - 0.1, Math.sin(an2) * (rr + 0.3)], 4, 0.3, 0.012, 2, b2 * 0.7, 1);
      }
      bolts.end();
      return alive;
    },
    reset() { drive.reset(); lastCam = null; for (let i = 0; i < NP; i++) perm[i] = i; pw.fill(0); writeInst(); bolts.clear(); },
  };
}

// ============================================================== 3. 沙塵暴 / 4. 龍捲風（共用氣流漏斗）
function airFunnel(opts, k) { return pooled('af' + k + (opts.mobile ? 1 : 0), opts, () => buildAirFunnel(!!opts.mobile, k)); }
function buildAirFunnel(mob, k) {
  const obj = new THREE.Group();   // 池化的那一整組
  const sand = k === 'sand';
  const fu = Object.assign({ uT: U(0) }, funnelU(sand ? { R0: 0.16, R1: 0.82, Rp: 1.25, wob: 0.08 } : { R0: 0.08, R1: 0.95, Rp: 1.7, wob: 0.06 }));
  const col = sand ? { lo: '.36,.26,.15', hi: '.88,.74,.52', dk: '.24,.17,.1' } : { lo: '.42,.45,.5', hi: '.95,.97,1.', dk: '.24,.27,.32' };   // fx1：顏色拉開（暗面更暗）→ 看得出體積
  // 殼：沿螺旋拉長的細條紋（乾淨的流線，不是一團霧）
  const SH = /* glsl */`
void main(){ float y=vY; float v0=fvis(y)*smoothstep(0.,.05,y); if(v0<=0.) discard;   // 效能：還沒長到這個高度（或最底那一圈）→ 不透明度一定是 0，不算雜訊（結果一樣）
  float fr=abs(dot(normalize(vN),vV)); float u=vAng-y*uTw+uT*uSp;
  vec3 q=vec3(cos(u)*3.2,y*1.6-uT*.25,sin(u)*3.2);
  float s1=fbm(q); if(y+(s1-.5)*.35-.036>=1.) discard;   // 效能：頂端已經淡到 0（條紋最多只能補 0.036）→ 不算條紋（結果一樣）
  float s2=pow(rid(vn(q*vec3(2.2,.6,2.2)+vec3(0.,-uT*.6,0.))),4.);
  float s3=.266; if(uDt>0.){ s3=pow(rid(vn(q*vec3(4.5,1.,4.5)+5.)),6.); if(uDt<1.) s3=mix(.266,s3,uDt); }   // 效能：品質降低時最細的條紋淡成平均值
  float th=mix(2.4,1.,fr);
  float dens=(${sand ? '(s1-.3)*3.2+s2*.35+s3*.3' : '(s1-.33)*2.6+s2*.7+s3*.5'})*th;   // fx1：沙暴以翻滾的塵團為主、龍捲風以流線為主
  float vis=v0*smoothstep(1.,.72,y+(s1-.5)*.35+(s2-.3)*.12);
  vec3 lv=normalize(vec3(-.4,.7,.6)); float li=.42+.58*max(dot(normalize(vN),lv),-.3);
  vec3 c=mix(vec3(${col.lo}),vec3(${col.hi}),clamp(s1*.8+s2*.45+s3*.4,0.,1.))*li*(.78+.3*s2);
  float al=clamp(dens*.6,0.,${sand ? '.86' : '.8'})*vis*(uFront>.5?1.:.8);
  gl_FragColor=vec4(c*al,al); }`;
  const back = funnelShell(obj, fu, mob, SH, { rm: 1, tw: sand ? 4.5 : 5.5, sp: sand ? 2.8 : 3.4, bulge: 0.12, roBack: 2, roFront: 7 });
  const inner = funnelShell(obj, fu, mob, SH, { rm: 0.55, tw: 6.5, sp: 4.2, bulge: 0.2, back: false, roFront: 4 });
  // 氣流絲 / 沙流
  const fil = ribbons(obj, { n: mob ? 16 : (sand ? 30 : 36), seg: mob ? 14 : 20, seed: sand ? 41 : 43, mob, split: true, ro: 3, roFront: 8, uniforms: fu,
    curve: /* glsl */`${FUN}
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float ph=fract(uT*(.12+.1*r.y)+r.x); float L=.3+.4*r.z; float y=-.1+ph*1.15+(s-.5)*L*.5; float yc=clamp(y,0.,1.);
  float th=r.w*6.2832-uT*(3.+1.5*r.y)-s*L*4.5+y*1.5; float rr=frad(max(y,0.))*(.88+.3*r.z);
  vec3 c=fax(yc); gC=c; w=(r.y>.7?.03+.05*r.z:.006+.016*r.y)*(.5+.8*frad(yc));
  a=sin(3.1416*s)*smoothstep(0.,.12,ph)*smoothstep(1.,.8,ph)*fvis(yc)*step(0.,y)*smoothstep(1.15,.9,y); col=vec3(0.);
  float ye=y-yc; return c+vec3(cos(th)*rr,ye*uH,sin(th)*rr); }`,
    frag: /* glsl */`vec4 shade(){ float x=abs(vS); float wide=step(.7,vR.y); float st=.25+.75*smoothstep(.25,.75,vn(vec3(vU*6.+uT*2.,vI*3.7,vS*wide*2.)));
  float sk=wide>.5?.55+.45*pow(rid(vn(vec3(vU*3.,vS*4.,vI))),3.):1.;
  float core=pow(1.-x,wide>.5?1.:1.6)*sk; float m=vA*st*(wide>.5?.6:.85);
  vec3 c=mix(vec3(${col.dk}),vec3(${col.hi}),.35+.65*core)*core;
  return vec4(c*m,min(core*m*${sand ? '.85' : '.75'},.9)); }` });
  // 細沙粒 / 細碎屑：繞著漏斗高速飛
  const grains = particles(obj, { n: mob ? 80 : (sand ? 180 : 120), seed: 47, mob, ro: 9, stretch: 0.6, uniforms: fu,
    part: /* glsl */`${FUN}
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float y=fract(r.z+t*(.05+.08*r.y)); float th=r.w*6.2832-t*(3.2+2.*r.x)+y*2.; float rr=frad(y)*(.7+.75*r.x);
  pos=fax(y)+vec3(cos(th)*rr,0.,sin(th)*rr); gC=fax(y); sz=${sand ? '.006+.01*r.y' : '.005+.008*r.y'}; a=smoothstep(0.,.08,y)*smoothstep(1.,.9,y)*fvis(y);
  col=${sand ? 'mix(vec3(.4,.29,.16),vec3(.78,.64,.44),r.y)' : 'mix(vec3(.25,.25,.27),vec3(.55,.55,.58),r.y)'}; }`,
    frag: P_GRAIN });
  // 碎石：真的立體小石塊
  const rk = rocks(obj, { n: mob ? 8 : (sand ? 22 : 14), seed: 53, mob, ro: 5, uniforms: fu,
    rock: /* glsl */`${FUN}
void rock(float id,vec4 r,float t,out vec3 pos,out float sz,out vec3 tint,out float hot){
  float y=fract(r.z+t*(.04+.05*r.y)); float th=r.w*6.2832-t*(2.2+1.2*r.x)+y*2.; float rr=frad(y)*(.95+.5*r.x);
  pos=fax(y)+vec3(cos(th)*rr,0.,sin(th)*rr); sz=(.018+.04*r.y*r.y)*smoothstep(0.,.1,y)*smoothstep(1.,.85,y)*fvis(y);
  tint=${sand ? 'mix(vec3(.42,.32,.2),vec3(.68,.55,.38),r.x)' : 'mix(vec3(.3,.28,.26),vec3(.5,.48,.45),r.x)'}; hot=0.; }` });
  // 底部捲起的塵煙
  const dust = particles(obj, { n: mob ? 16 : 34, seed: 59, mob, split: true, ro: 1, roFront: 9, uniforms: fu,
    part: /* glsl */`${FUN}
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float ph=fract(t*(.35+.2*r.y)+r.x); float th=r.w*6.2832-t*2.2-ph*2.; float rr=frad(0.)*.6+ph*(.45+.4*r.z);
  pos=fax(0.)+vec3(cos(th)*rr,.02+ph*(.1+.2*r.y)*(1.-ph*.5),sin(th)*rr); gC=fax(0.); sz=(.07+.08*r.z)*(.5+ph*.9); a=smoothstep(0.,.15,ph)*smoothstep(1.,.45,ph)*${sand ? '.5' : '.5'}*fvis(0.);
  col=${sand ? 'vec3(.86,.73,.52)' : 'vec3(.9,.92,.95)'}; }`,
    frag: P_PUFF });
  // fx1：沙暴＝漏斗外翻滾的塵團（受光：上亮下暗）；龍捲風＝被捲起來翻飛的葉片
  const extra = sand ? particles(obj, { n: mob ? 14 : 30, seed: 61, mob, split: true, ro: 2, roFront: 8, uniforms: fu,
    part: /* glsl */`${FUN}
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float y=fract(r.z+t*(.06+.05*r.y)); float th=r.w*6.2832-t*(1.6+.8*r.x)+y*2.; float rr=frad(y)*(1.+.3*r.x);
  pos=fax(y)+vec3(cos(th)*rr,0.,sin(th)*rr); gC=fax(y); sz=(.13+.12*r.y)*(.6+frad(y)); a=smoothstep(0.,.1,y)*smoothstep(1.,.8,y)*fvis(y)*.62;
  col=mix(vec3(.4,.3,.18),vec3(.8,.66,.46),r.x*.4+y*.6); }`, frag: P_PUFF })
    : particles(obj, { n: mob ? 22 : 48, seed: 61, mob, ro: 9, uniforms: fu,
    part: /* glsl */`${FUN}
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float y=fract(r.z+t*(.07+.06*r.y)); float th=r.w*6.2832-t*(2.6+1.6*r.x)+y*2.; float rr=frad(y)*(.95+.6*r.x);
  pos=fax(y)+vec3(cos(th)*rr,0.,sin(th)*rr); sz=.03+.026*r.y; a=smoothstep(0.,.08,y)*smoothstep(1.,.88,y)*fvis(y);
  col=r.y<.65?mix(vec3(.14,.2,.07),vec3(.3,.36,.12),r.x):mix(vec3(.36,.26,.1),vec3(.5,.38,.14),r.x); }`,
    frag: /* glsl */`vec4 shadeP(){ float an=vR.x*6.2832+uT*(4.+6.*vR.y); float ca=cos(an),sa=sin(an); vec2 q=vec2(ca*vUv.x-sa*vUv.y,sa*vUv.x+ca*vUv.y);
  float fl=abs(sin(uT*(3.+5.*vR.z)+vR.w*6.)); q.x/=max(fl,.2); float w=.36*(1.-q.y*q.y);
  float m=smoothstep(.05,0.,abs(q.x)-w)*step(abs(q.y),.9); float vein=smoothstep(.06,0.,abs(q.x))*.4;
  vec3 c=vC*(.65+.55*fl)*(1.-vein); return vec4(c*m*vA,m*vA); }` });
  const all = [inner, fil, grains, rk, dust, extra];
  const drive = stormDriver(obj, fu, all);
  return { root: obj, update: drive, reset: drive.reset };
}
export function createSandstorm(opts = {}) { return airFunnel(opts, 'sand'); }
export function createTornado(opts = {}) { return airFunnel(opts, 'wind'); }

// ============================================================== 5. 引爆
const KIND = { fire: 0, firetornado: 0, thunder: 1, cloud: 1, thundercloud: 1, sand: 2, sandstorm: 2, earth: 2, wind: 3, tornado: 3 };
export function createBurst(kind = 'fire', opts = {}) {
  if (typeof kind === 'object') { opts = kind; kind = opts.kind; }
  const K = typeof kind === 'number' ? kind : (KIND[String(kind).toLowerCase()] ?? 0);
  return pooled('bu' + K + (opts.mobile ? 1 : 0), opts, () => buildBurst(!!opts.mobile, K));
}
function buildBurst(mob, K) {
  const obj = new THREE.Group();   // 池化的那一整組
  const D = 1.5;
  const PAL = [
    { a: '1.,.42,.06', b: '1.,.9,.6', dk: '.3,.06,.01' },
    { a: '.62,.38,1.', b: '.95,.9,1.', dk: '.16,.08,.35' },
    { a: '.86,.66,.38', b: '1.,.92,.7', dk: '.42,.3,.16' },
    { a: '.72,.86,.98', b: '1.,1.,1.', dk: '.36,.42,.52' },
  ][K];
  const bu = { uT: U(0), uP: U(0), uR: U(0) };
  // 球形衝擊殼
  const sg = geoOf('bs' + (mob ? 1 : 0), () => new THREE.SphereGeometry(1, mob ? 18 : 24, mob ? 12 : 16));   // 效能：球殼網格共用一份
  const SVS = /* glsl */`${NZV} uniform float uR; uniform float uT; uniform float uP; varying vec3 vO; varying vec3 vN; varying vec3 vV;
void main(){ vO=position; float d=fbm(position*1.8+vec3(0.,-uT*.6,uT*.3)); vec3 p=position*uR*(1.+(d-.45)*.38);
  vec4 mv=modelViewMatrix*vec4(p,1.); vN=normalize(normalMatrix*normal); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }`;
  const SFS = /* glsl */`${NZ} uniform float uT; uniform float uP; uniform float uR; uniform float uFront; varying vec3 vO; varying vec3 vN; varying vec3 vV;
void main(){ float fr=abs(dot(normalize(vN),vV)); float rim=pow(1.-fr,1.5)${K >= 1 ? '*.55' : ''};
  float life=smoothstep(1.,.15,uP); if(life<=0.) discard;
  vec3 q=vO*2.4; float f=fbm(q+vec3(0.,-uT*.9,0.));
  float sil=${K >= 1 ? 'smoothstep(.05,.6,fr+(f-.5)*.9)' : 'smoothstep(0.,.28,fr+(f-.5)*.5)'};                  // 輪廓被雜訊打散，不是乾淨的圓
  if(sil<=0.||f+.381<=uP*1.15-.2) discard;   // 效能：輪廓外、或這一點一定已經破成洞（細絲最多只能補 0.38）→ 不透明度一定是 0，不算細絲（結果一樣）
  float w=wisps(q*1.2+vec3(uT*.3),uT);
  float early=smoothstep(.45,.0,uP);                         // 一開始是實心火球，之後變成空心的殼
  float holes=smoothstep(uP*1.15-.2,uP*1.15+.12,f+w*.25);
  float dens=(rim*1.1+.1+early*(1.-rim)*${['1.2', '.6', '.25', '0.'][K]})*(.5+f*.9+w*.7)*holes*life*sil;
  ${K === 0 ? 'vec3 c=fireRamp(min(dens*.55+w*.4+early*.12,1.08))*(.95+w*.45); c=mix(c,vec3(.07,.045,.035),smoothstep(.3,.85,uP)*(1.-w)*.75);'
    : K === 1 ? 'vec3 c=mix(vec3(' + PAL.dk + '),vec3(' + PAL.a + '),clamp(dens*1.5,0.,1.))+vec3(' + PAL.b + ')*w*.8*life; c=c*1.2/(1.+max(c.r,max(c.g,c.b)));'
    : 'vec3 c=mix(vec3(' + PAL.dk + '),vec3(' + PAL.b + '),clamp(f*1.1+w*.3,0.,1.))*(.8+.3*fr);'}
  float al=clamp(dens*${K === 1 ? '.55' : K === 3 ? '.6' : K === 2 ? '1.' : '.8'},0.,.93)*(uFront>.5?1.:.75); gl_FragColor=vec4(c*al,al); }`;
  const smk = (front) => smat(SVS, SFS, Object.assign({}, bu, { uFront: U(front) }), mob, { side: front ? THREE.FrontSide : THREE.BackSide, back: !front });
  const shY = [1, 1, 0.62, 0.42][K];
  const sh = [addMesh(obj, sg, smk(0), 2), addMesh(obj, sg, smk(1), 7)]; sh[0].scale.y = shY; sh[1].scale.y = shY; REFS.push(sh);
  // 往外甩的條紋（火＝火舌、雷＝電光、沙＝沙流、風＝螺旋氣流）：頭亮、尾巴細長淡出
  const radial = ribbons(obj, { n: mob ? 14 : (K === 3 ? 40 : 28), seg: mob ? 10 : 16, seed: 61 + K, mob, split: true, ro: 3, roFront: 8, uniforms: bu,
    curve: /* glsl */`uniform float uP; uniform float uR;
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float z=r.x*2.-1.; z*=${K === 3 ? '.4' : K === 2 ? '.55' : '.9'}; float an=r.y*6.2832; float q=sqrt(1.-z*z); vec3 d=vec3(cos(an)*q,z,sin(an)*q);
  float head=uR*(1.+.4*r.z); float L=(.35+.45*r.w)*uR*${K === 3 ? '1.6' : '1.'}; float rr=max(0.,head-L*(1.-s));
  ${K === 3 ? 'd=rotAx(d,vec3(0.,1.,0.),-(1.-s)*2.2-uP*1.5); rr*=1.15;' : ''}
  w=${K === 0 ? '(.05+.06*r.z)' : K === 1 ? '(.015+.025*r.z)' : '(.02+.035*r.z)'}*pow(sin(3.1416*(.12+.86*s)),.6)*(.5+.5*uR); a=pow(s,1.3)*smoothstep(1.,.88,s)*smoothstep(1.,.4,uP)*smoothstep(0.,.03,uP); col=vec3(0.); return d*rr; }`,
    frag: K === 1 ? /* glsl */`vec4 shade(){ float x=abs(vS); float n=vn(vec3(vU*6.-uT*9.,vI*3.,uT*10.)); float core=smoothstep(.3,0.,abs(x-(n-.5)*.8)); float h=pow(1.-x,2.);
  float m=vA; return vec4((vec3(${PAL.b})*core*1.5+vec3(${PAL.a})*h)*m,clamp(core*.9+h*.5,0.,1.)*m); }`
      : /* glsl */`vec4 shade(){ float x=abs(vS); float n=vn(vec3(vU*4.-uT*4.,vS*1.4,vI*5.1)); float edge=1.-x;
  float body=${K === 0 ? 'smoothstep(0.,.5,edge-(n-.5)*1.1)' : 'pow(edge,1.6)*(.5+.6*n)'};
  ${K === 0 ? 'vec3 c=fireRamp(body*.55+vU*.45+.05)*(1.+pow(edge,4.)*.5); c=mix(c,vec3(.07,.045,.035),smoothstep(.45,.05,vU)*.7);' : 'vec3 c=mix(vec3(' + PAL.dk + '),vec3(' + PAL.b + '),.35+.65*pow(edge,2.));'}
  float al=body*vA*${K === 3 ? '.7' : '.85'}; return vec4(c*al,al); }` });
  // 火星／碎沙／氣流點
  const sparks = particles(obj, { n: mob ? 70 : 170, seed: 67 + K, mob, ro: 9, stretch: 1, uniforms: bu,
    part: /* glsl */`uniform float uP;
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float z=r.x*2.-1.; float an=r.y*6.2832; float q=sqrt(1.-z*z); vec3 d=vec3(cos(an)*q,z,sin(an)*q);
  float sp=1.6+2.6*r.z; float tt=max(0.,t-.02*r.w); float dist=sp*(1.-exp(-tt*2.6))/2.6*1.6;
  pos=d*dist+vec3(0.,${K === 2 ? '-tt*tt*1.4' : K === 0 ? 'tt*tt*.4' : '0.'},0.);
  sz=${K === 2 ? '.009+.012*r.w' : '.0045+.007*r.w'}; a=smoothstep(1.,.35,uP+r.w*.15)*step(.001,t);   // fx1：火花細一點（俐落的火星，不是粗條）
  col=${K === 0 ? 'mix(vec3(1.,.4,.06),vec3(1.,.85,.4),r.w)' : K === 1 ? 'mix(vec3(.6,.4,1.),vec3(.95,.9,1.),r.w)' : K === 2 ? 'mix(vec3(.55,.4,.22),vec3(.95,.85,.6),r.w)' : 'vec3(.8,.9,1.)'}; }`,
    frag: K === 2 ? P_GRAIN : P_SPARK });
  const extra = [];
  let bolts = null;
  if (K === 1) bolts = new Bolts(obj, mob ? 800 : 1800, { ro: 9, core: [1, 0.97, 1], halo: [0.6, 0.35, 1], haloA: 0.7 });
  if (K === 2 || K === 3) extra.push(rocks(obj, { n: mob ? 12 : (K === 2 ? 34 : 18), seed: 71 + K, mob, ro: 5, uniforms: { uP: bu.uP },
    rock: /* glsl */`uniform float uP;
void rock(float id,vec4 r,float t,out vec3 pos,out float sz,out vec3 tint,out float hot){
  float z=r.x*1.2-.35; float an=r.y*6.2832; float q=sqrt(max(0.,1.-z*z)); vec3 d=vec3(cos(an)*q,z,sin(an)*q);
  float sp=1.5+2.2*r.z; pos=d*sp*(1.-exp(-t*2.))/2.*1.5+vec3(0.,-t*t*1.8,0.);
  sz=(.03+.06*r.w*r.w)*${K === 3 ? '.6' : '1.'}*smoothstep(1.,.75,uP)*step(.001,t); tint=${K === 2 ? 'mix(vec3(.42,.32,.2),vec3(.7,.56,.38),r.x)' : 'mix(vec3(.3,.29,.28),vec3(.52,.5,.48),r.x)'}; hot=0.; }` }));
  // 中心閃光＋殘煙
  const flash = particles(obj, { n: 1, seed: 73, mob, ro: 10, uniforms: bu,
    part: /* glsl */`uniform float uP; void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  pos=vec3(0.); sz=(.6+t*1.5)*${K >= 2 ? '.6' : K === 1 ? '.5' : '1.'}; a=exp(-t*${K === 1 ? '10.' : '7.'})*${K >= 2 ? '.8' : K === 1 ? '.7' : '1.2'}; col=vec3(${PAL.b}); }`, frag: P_GLOW });
  const smoke = K === 1 ? null /* 效能：雷的殘煙不透明度寫死是 0（從來不會畫出東西）→ 不建 */ : particles(obj, { n: mob ? 12 : 24, seed: 79, mob, ro: 1, uniforms: bu,
    part: /* glsl */`uniform float uP; uniform float uR; void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float z=r.x*1.4-.5; float an=r.y*6.2832; float q=sqrt(max(0.,1.-z*z)); vec3 d=vec3(cos(an)*q,z,sin(an)*q);
  pos=d*uR*(.55+.35*r.z)+vec3(0.,t*.3,0.); sz=(.3+.25*r.w)*(.5+uP); a=smoothstep(.05,.3,uP)*smoothstep(1.,.5,uP)*${K === 3 ? '.18' : K === 1 ? '.0' : K === 0 ? '.3' : '.4'};
  col=${K === 0 ? 'vec3(.12,.095,.08)' : K === 1 ? 'vec3(.2,.17,.3)' : K === 2 ? 'vec3(.8,.67,.47)' : 'vec3(.9,.92,.95)'}; }`, frag: P_PUFF });
  // fx1：水平擴散的衝擊環（空中的一圈能量／塵環，不貼地面）
  const ring = ribbons(obj, { n: 2, seg: 40, seed: 81 + K, mob, ro: 8, uniforms: bu,
    curve: /* glsl */`uniform float uP; uniform float uR;
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float an=s*6.2832; float k=clamp(uP*1.6-id*.12,0.,1.); float rad=(.2+2.1*(1.-pow(1.-k,3.)))*(1.-id*.25);
  w=(.05+.04*(1.-id))*(1.-k)*(${K >= 2 ? '1.6' : '1.'}); a=step(.001,k)*(1.-k)*sin(3.1416*min(1.,k*8.)); col=vec3(0.);
  return vec3(cos(an)*rad,${K === 2 ? '-.1' : '0.'}+id*.05,sin(an)*rad); }`,
    frag: /* glsl */`vec4 shade(){ float x=abs(vS); float n=vn(vec3(vU*40.,vS*2.,vI*3.+uT*2.)); float m=pow(1.-x,1.5)*(.55+.6*n)*vA;
  ${K === 0 ? 'vec3 c=fireRamp(.55+.5*(1.-x)); return vec4(c*m,m*.8);' : K === 1 ? 'vec3 c=mix(vec3(.6,.45,1.),vec3(1.),pow(1.-x,4.)); return vec4(c*m*1.2,m*.6);' : K === 2 ? 'vec3 c=vec3(.66,.52,.34)*(.7+.4*n); return vec4(c*m,m*.85);' : 'vec3 c=vec3(.88,.92,.96); return vec4(c*m*.8,m*.55);'} }` });
  const all = [radial, sparks, flash, smoke, ring, ...extra].filter(Boolean);
  const FLK = K === 1 ? 10 : 7, FLA = K >= 2 ? 0.8 : K === 1 ? 0.7 : 1.2;   // 中心閃光的衰減速度、強度（跟上面 flash 的著色器同一組數字）
  return {
    root: obj,
    update(t, dt) {
      const p = clamp01(t / D); bu.uT.value = t; bu.uP.value = p; bu.uR.value = 0.3 + 1.7 * (1 - Math.pow(1 - p, 3));
      for (const s of all) { s.u.uT.value = t; if (s.u.uP) s.u.uP.value = p; if (s.u.uR) s.u.uR.value = bu.uR.value; }
      // 效能：不透明度已經是 0 的部分整個不畫（少幾次 draw call、頂點也不用算）。條件跟各自著色器裡「乘出來是 0」的條件一樣 → 畫面不變
      const on = p < 1 || FIRST; sh[0].visible = sh[1].visible = on; for (const m of radial.meshes) m.visible = on && (p > 0 || FIRST); sparks.meshes[0].visible = on && (t >= 0.001 || FIRST);
      for (const m of ring.meshes) m.visible = on; flash.meshes[0].visible = Math.exp(-t * FLK) * FLA > 0.001 || FIRST; if (smoke) smoke.meshes[0].visible = on && (p > 0.05 || FIRST); for (const e of extra) e.meshes[0].visible = on && (t >= 0.001 || FIRST);
      if (bolts) {
        bolts.begin(); const b = clamp01(1 - p * 1.4) * (0.7 + 0.5 * Math.sin(t * 60)); const r0 = rng(Math.floor(t * 18) + 9);
        const n = mob ? 6 : 10; const R1 = bu.uR.value * 1.15;
        for (let i = 0; i < n && b > 0.02; i++) {
          const z = rng(i * 13 + 1)() * 1.6 - 0.8, an = i / n * 6.2832 + 0.3 * r0(), q = Math.sqrt(1 - z * z);
          bolts.strike(r0, [0, 0, 0], [Math.cos(an) * q * R1, z * R1, Math.sin(an) * q * R1], mob ? 4 : 5, 0.26, 0.015, 1, b * 1.2, 1, clamp01(t / 0.08));
        }
        bolts.end();
      }
      return t < D + 0.05;
    },
    reset() { if (bolts) bolts.clear(); },
  };
}

// ============================================================== 6. 雙手砲光束
export function createCannonBeam(a = 0, b = 2, opts = {}) {
  if (typeof a === 'object') { opts = a; a = opts.a ?? 0; b = opts.b ?? 2; }
  return pooled('cb' + a + '_' + b + (opts.mobile ? 'm' : ''), opts, () => buildCannonBeam(a, b, !!opts.mobile));
}
function buildCannonBeam(a, b, mob) {
  const obj = new THREE.Group();   // 池化的那一整組
  let LEN = 6, DUR = 3;   // 每次施放由 reset(opts) 設定
  const pivot = new THREE.Group(); obj.add(pivot);   // 本地 +Z＝光束方向
  const ca = EL[a], cb = EL[b];
  const bu = Object.assign({ uT: U(0), uLen: U(0), uA: U(0), uW: U(1), uEa: U(a), uEb: U(b) }, elU());
  // 中心能量柱：真的圓柱網格（從迎面看也是實心的）
  const cg = geoOf('cb' + (mob ? 1 : 0), () => { const g0 = new THREE.CylinderGeometry(1, 1, 1, mob ? 10 : 14, mob ? 14 : 20, true); g0.rotateX(Math.PI / 2); g0.translate(0, 0, 0.5); return g0; });   // 效能：圓柱網格共用一份
  const CVS = /* glsl */`${NZV} uniform float uT; uniform float uLen; uniform float uW; varying vec3 vO; varying vec3 vN; varying vec3 vV; varying float vZ;
void main(){ float z=position.z*uLen; float r=.2*uW*(.55+.45*smoothstep(0.,.5,z))*(1.+.12*sin(z*6.-uT*30.));
  vec3 p=vec3(position.xy*r,z); vec4 mv=modelViewMatrix*vec4(p,1.); vN=normalize(normalMatrix*vec3(position.xy,0.)); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz);
  vO=vec3(position.xy,z); vZ=position.z; gl_Position=projectionMatrix*mv; }`;
  const CFS = /* glsl */`${NZ} uniform float uT; uniform float uA; uniform float uLen; uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform vec3 uEd[5]; uniform int uEa; uniform int uEb; varying vec3 vO; varying vec3 vN; varying vec3 vV; varying float vZ;
void main(){ float fr=abs(dot(normalize(vN),vV)); float an=atan(vO.y,vO.x);
  float n=vn(vec3(cos(an)*2.,sin(an)*2.,vO.z*3.-uT*14.)); float st=pow(rid(vn(vec3(cos(an)*3.,sin(an)*3.,vO.z*1.2-uT*9.))),5.);
  float side=smoothstep(-.4,.4,sin(an*1.+vO.z*5.-uT*12.)); vec3 ec=mix(uE1[uEa],uE1[uEb],side);
  vec3 c=mix(ec,vec3(1.,.97,.92),pow(fr,1.8)*.95)*(1.1+st*.6)+ec*n*.4;   // fx1：白熱芯更集中，外層是元素色
  float al=(.5+.45*pow(fr,.6))*uA*smoothstep(1.,.96,vZ); vec3 dk=mix(uEd[uEa],uEd[uEb],side); float rim=pow(1.-fr,2.);   // V0.1.27（B2）：光束邊緣一圈元素暗色（亮背景讀得出來）
  vec3 cc=c*al*1.25; cc=mix(cc,dk*al,rim*.75); al=min(1.,al+rim*.3*uA*smoothstep(1.,.96,vZ)); gl_FragColor=vec4(cc,al); }`;
  const coreMesh = addMesh(pivot, cg, smat(CVS, CFS, bu, mob, { side: THREE.FrontSide }), 5);
  // 兩種元素的能量螺旋纏繞往前流：每個元素 1 條粗主流＋幾條細流
  const NS = mob ? 3 : 5;
  const strands = ribbons(pivot, { n: NS * 2, seg: mob ? 40 : 64, seed: 83, mob, split: true, ro: 3, roFront: 7, uniforms: bu,
    curve: /* glsl */`uniform float uLen; uniform float uA; uniform float uW;
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float el=floor(id/${NS}.); float k=mod(id,${NS}.); float z=s*uLen;
  float R=.4*uW*(.3+.7*smoothstep(0.,1.2,z))*(k<.5?1.:(.7+.7*r.z))*(1.+.12*sin(z*3.+uT*5.+r.x*6.));
  float th=el*3.1416+(k<.5?0.:(r.x-.5)*1.6)-uT*7.+z*2.1;
  gC=vec3(0.,0.,z); w=(k<.5?.15:.04+.06*r.w)*uW*(.4+.6*smoothstep(0.,.8,z));
  a=uA*smoothstep(1.,.95,s)*smoothstep(0.,.03,s); col=vec3(el,k,0.); return vec3(cos(th)*R,sin(th)*R,z); }`,
    frag: /* glsl */`${ELEM} uniform int uEa; uniform int uEb; uniform float uLen;
vec4 shade(){ int e=vC.x<.5?uEa:uEb; float x=abs(vS); vec4 c=elemShade(e,x,vU*uLen*2.2-uT*16.,vI,uT); return c*vA*(vC.y<.5?1.:.85); }` });
  // 光束外圍的柔光（兩色沿著流動）
  const halo = ribbons(pivot, { n: 1, seg: 32, seed: 87, mob, ro: 2, uniforms: bu,
    curve: /* glsl */`uniform float uLen; uniform float uA; uniform float uW;
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){ float z=s*uLen; w=.42*uW*(.35+.65*smoothstep(0.,1.,z));   /* V0.1.27：外圍柔光變窄（B4） */ a=uA*smoothstep(1.,.92,s); col=vec3(0.); return vec3(0.,0.,z); }`,
    frag: /* glsl */`uniform vec3 uE1[5]; uniform int uEa; uniform int uEb; uniform float uLen;
vec4 shade(){ float x=abs(vS); float n=vn(vec3(vU*uLen*1.5-uT*10.,vS*2.,1.)); vec3 c=mix(uE1[uEa],uE1[uEb],smoothstep(.3,.7,n));
  float g=exp(-x*x*4.)*(1.-x*x)*(.7+.5*n); return vec4(c*g*vA*.6,g*vA*.2); }` });
  // 元素碎屑（各元素的特徵粒子）沿光束飛
  const bits = particles(pivot, { n: mob ? 80 : 200, seed: 89, mob, ro: 8, stretch: 0.5, uniforms: bu,
    part: /* glsl */`uniform float uLen; uniform float uA; uniform float uW; uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform int uEa; uniform int uEb;
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float ph=fract(t*(.5+.4*r.y)+r.x); float z=ph*6.; float th=r.z*6.2832-t*4.+z*2.; float R=(.25+.55*r.w)*uW*smoothstep(0.,1.,z);
  pos=vec3(cos(th)*R,sin(th)*R,z); sz=.014+.022*r.y; a=uA*step(z,uLen)*smoothstep(0.,.1,ph)*smoothstep(1.,.85,z/6.);
  int e=r.y<.5?uEa:uEb; col=mix(uE1[e],uE2[e],r.w); }`, frag: P_SPARK });
  const rockBits = (a === 4 || b === 4) ? rocks(pivot, { n: mob ? 6 : 14, seed: 97, mob, ro: 6, uniforms: bu,
    rock: /* glsl */`uniform float uLen; uniform float uA; uniform float uW;
void rock(float id,vec4 r,float t,out vec3 pos,out float sz,out vec3 tint,out float hot){
  float ph=fract(t*(.35+.25*r.y)+r.x); float z=ph*6.; float th=r.z*6.2832-t*3.+z*2.4; float R=(.3+.25*r.w)*uW*smoothstep(0.,1.,z);
  pos=vec3(cos(th)*R,sin(th)*R,z); sz=(.03+.05*r.w)*uA*step(z,uLen)*smoothstep(1.,.85,z/6.); ${(a === 0 || b === 0) ? 'tint=mix(vec3(.11,.085,.075),vec3(.2,.15,.12),r.y); hot=1.;' : 'tint=mix(vec3(.4,.3,.18),vec3(.66,.5,.3),r.y); hot=0.;'} }` }) : null;
  // 起點集氣光＋尾端衝擊（光暈＋往回噴的火花＋衝擊環）
  const glows = particles(pivot, { n: 4, seed: 101, mob, ro: 10, uniforms: bu,
    part: /* glsl */`uniform float uLen; uniform float uA; uniform float uW; uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform int uEa; uniform int uEb;
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float pul=1.+.12*sin(t*40.+id); if(id<.5){ pos=vec3(0.,0.,.02); sz=.22*uW*pul; a=uA*.4; col=mix(uE1[uEa],uE1[uEb],.5); }
  else if(id<1.5){ pos=vec3(0.,0.,.05); sz=.16*uW; a=uA*.8; col=vec3(1.); }
  else if(id<2.5){ pos=vec3(0.,0.,uLen); sz=.22*uW*pul; a=uA*smoothstep(5.,6.,uLen)*.4; col=mix(uE1[uEa],uE1[uEb],.5); }
  else { pos=vec3(0.,0.,uLen); sz=.16*uW; a=uA*smoothstep(5.,6.,uLen)*.75; col=vec3(1.); } }`, frag: P_GLOW });
  const impact = particles(pivot, { n: mob ? 50 : 120, seed: 103, mob, ro: 9, stretch: 1, uniforms: bu,
    part: /* glsl */`uniform float uLen; uniform float uA; uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform int uEa; uniform int uEb;
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float ph=fract(t*(1.6+r.y)+r.x); float an=r.z*6.2832; float sp=(.6+r.w)*1.6; vec3 d=normalize(vec3(cos(an)*1.3,sin(an)*1.3,-(.2+r.y*.9)));
  pos=vec3(0.,0.,uLen)+d*ph*sp; sz=.016+.016*r.w; a=uA*smoothstep(5.,6.,uLen)*(1.-ph); int e=r.x<.5?uEa:uEb; col=mix(uE1[e],uE2[e],.5); }`, frag: P_SPARK });
  const rings = ribbons(pivot, { n: mob ? 4 : 6, seg: 28, seed: 107, mob, ro: 9, uniforms: bu,
    curve: /* glsl */`uniform float uLen; uniform float uA; uniform float uW;
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  bool st=id<2.; float ph=fract(uT*(st?2.2:1.6)+id*.37); float an=s*6.2832+r.x*6.;
  float rad=st?(.75-.55*ph)*uW:(.15+.95*ph)*uW; float z=st?.05+ph*.08:uLen-.05-ph*.35;
  w=st?.03:.05*(1.-ph); a=uA*(st?smoothstep(0.,.3,ph):1.)*(1.-ph)*(st?1.:smoothstep(5.,6.,uLen)); col=vec3(st?1.:0.,mod(id,2.),0.);
  return vec3(cos(an)*rad,sin(an)*rad,z); }`,
    frag: /* glsl */`${ELEM} uniform int uEa; uniform int uEb;
vec4 shade(){ int e=vC.y<.5?uEa:uEb; float x=abs(vS); float m=pow(1.-x,1.5)*vA; vec3 c=mix(uE1[e],uE2[e],pow(1.-x,3.)); return vec4(c*m*1.3,m*.7); }` });
  // 往前推進的螺旋環：每圈是一段繞著光束轉一圈的螺旋，沿光束往前跑；正對（或從身後看）光束時是一圈圈由大到小的同心環，看得出縱深
  const spir = ribbons(pivot, { n: mob ? 5 : 9, seg: mob ? 28 : 40, seed: 109, mob, split: true, ro: 3, roFront: 8, uniforms: bu,
    curve: /* glsl */`uniform float uLen; uniform float uA; uniform float uW;
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float N=${mob ? '5.' : '9.'}; float ph=fract(uT*.42+id/N); float z0=ph*uLen; float z=z0+s*.55*uW;
  float R=(.48+.08*sin(s*6.2832*2.+uT*9.+id))*uW*(.45+.55*smoothstep(0.,1.2,z))*(1.+.4*ph);
  float th=s*6.2832*1.15+id*2.4-uT*7.+z*2.1; gC=vec3(0.,0.,z);
  w=(.032+.016*r.w)*uW*sin(3.1416*s); a=uA*smoothstep(0.,.08,ph)*smoothstep(1.,.8,ph)*smoothstep(uLen,uLen-.5,z)*step(z,uLen);
  col=vec3(mod(id,2.),0.,0.); return vec3(cos(th)*R,sin(th)*R,z); }`,
    frag: /* glsl */`uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform vec3 uEd[5]; uniform int uEa; uniform int uEb;
vec4 shade(){ int e=vC.x<.5?uEa:uEb; float x=abs(vS); float core=smoothstep(.45,.05,x); float h=pow(1.-x,1.6);
  vec3 c=mix(uE1[e],uE2[e],core*.45)*(core*.9+h*.45); float al=clamp(core*.75+h*.3,0.,1.)*vA; vec3 ink=uEd[e]*(1.-core)*h*.6;
  return vec4((c+ink)*vA,al); }` });
  // 雷元素：沿光束纏繞的真閃電
  const bolts = (a === 2 || b === 2) ? new Bolts(pivot, mob ? 700 : 1500, { ro: 8, core: [1, 0.97, 1], halo: [0.62, 0.36, 1], haloA: 0.6 }) : null;
  // fx1：砲口往前（帶點往外）噴的火花與能量碎屑，像概念圖那樣從砲口炸開
  const muzzle = particles(pivot, { n: mob ? 40 : 100, seed: 113, mob, ro: 9, stretch: 1.3, uniforms: bu,
    part: /* glsl */`uniform float uA; uniform float uW; uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform int uEa; uniform int uEb;
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float ph=fract(t*(1.4+1.2*r.y)+r.x); float an=r.z*6.2832; float sp=(.25+.9*r.w*r.w);
  vec3 d=normalize(vec3(cos(an)*sp,sin(an)*sp,.35+.8*r.y)); pos=d*ph*(1.2+1.6*r.w)*uW+vec3(0.,-ph*ph*.25,0.);
  sz=(.008+.012*r.w)*uW; a=uA*(1.-ph)*smoothstep(.09,.16,ph); int e=r.x<.5?uEa:uEb; col=mix(uE2[e],vec3(1.,.95,.85),.35+.4*r.y); }`, frag: P_SPARK });
  const all = [strands, halo, bits, glows, impact, rings, rockBits, spir, muzzle].filter(Boolean);
  const _z = new V3(0, 0, 1), _d = new V3(0, 0, 1);
  const SEG = 18, JL = mob ? 2 : 3, pts = new Float64Array((SEG + 1) * 3), BP = new Float64Array((SEG * (1 << JL) + 1) * 3);   // 效能：纏繞閃電的折線用固定的暫存陣列（以前每格每道都配置好幾十個小陣列）
  return {
    root: obj,
    reset(opts) { LEN = opts.length ?? 6; DUR = opts.duration ?? 3; pivot.quaternion.identity(); if (bolts) bolts.clear(); },
    update(t, dt, st = {}) {
      if (st.dir) { _d.copy(st.dir).normalize(); pivot.quaternion.setFromUnitVectors(_z, _d); }
      if (st.pos) obj.parent.position.copy(st.pos);
      const len = LEN * sstep(0, 0.28, t) * (t > DUR - 0.25 ? 1 : 1);
      const A = sstep(0, 0.12, t) * (1 - sstep(DUR - 0.3, DUR, t));
      const W = (0.6 + 0.4 * sstep(0, 0.3, t)) * (1 - 0.7 * sstep(DUR - 0.3, DUR, t));
      bu.uT.value = t; bu.uLen.value = len; bu.uA.value = A; bu.uW.value = W;
      for (const s of all) s.u.uT.value = t;
      // 效能：整道光束的不透明度都乘上 A → A＝0（一開始、結束那一格）整組不畫；尾端的衝擊火花要光束長度超過 5 才有（著色器裡的 smoothstep(5,6,uLen)）→ 沒到就不畫
      pivot.visible = A > 0 || FIRST; impact.meshes[0].visible = len > 5 || FIRST;
      if (bolts) {
        bolts.begin(); const r0 = rng(Math.floor(t * 22) * 3 + 1); const nb = mob ? 2 : 3;
        for (let i = 0; i < nb && A > 0.02; i++) {
          const ph = (a === 2 ? 0 : Math.PI) + i * 2.1;
          for (let k = 0; k <= SEG; k++) { const z = k / SEG * len, th = ph - t * 7 + z * 2.1 + (r0() - 0.5) * 0.7, R = (0.42 + 0.2 * r0()) * W * (0.3 + 0.7 * sstep(0, 1.2, z)); pts[k * 3] = Math.cos(th) * R; pts[k * 3 + 1] = Math.sin(th) * R; pts[k * 3 + 2] = z; }
          let n = 0; for (let k = 0; k < SEG; k++) { const o = k * 3, s = jagS(0, r0, pts[o], pts[o + 1], pts[o + 2], pts[o + 3], pts[o + 4], pts[o + 5], JL, 0.3); for (let j = k ? 3 : 0; j < jagN * 3; j++) BP[n++] = s[j]; }
          bolts.line(BP, 0.019 * W, 0.012 * W, A * 1.3, A * 1.0, n / 3);
        }
        bolts.end();
      }
      return t < DUR + 0.02;
    },
  };
}

// ============================================================== 7. 元素崩壞・終焉
// fx1（精緻寫實版）：照 fx1-07-ultimate 第 6 格重做——頭上一面巨大的金色法陣（同心圓、兩圈符文、五芒星、五個元素印記，
//   線條俐落、外圍有暗色描邊，亮背景讀得出來），集氣時五色元素粒子往印記匯聚；爆開那一刻五道元素柱從印記砸到地上：
//   火＝帶煤灰的火柱＋往上竄的火星＋黑煙　冰＝冰晶刃柱＋地上冒出的立體冰刺＋霜霧　雷＝真的分岔閃電一直劈＋電漿芯
//   風＝螺旋氣流絲＋翻飛的氣流屑　土＝砂土流＋立體岩塊往下砸、往外噴＋塵土。不是彩虹色：每一柱只用自己元素的真實質感。
//   時間跟 classic 一樣（TB＝2.3 秒爆開、4 秒播完）；整體範圍約 ±2.8（法陣半徑）、上 3、下 1.6（classic 光柱長 5.2）
const ULT_CY = 1.55, ULT_RC = 2.8, ULT_TILT = 0.6,   // V0.3.1 遊戲內實測：法陣原本 2.6 高、傾 0.3，森林裡大半個圓跑出畫面上方 → 降低、多朝鏡頭傾
  ULT_GY = -1.6, ULT_RP = 0.66;
const ULT_PE = [2, 4, 3, 0, 1];   // 五芒星頂點 k 對應的元素（前排左火、右風；後排左冰、右土；雷在正後方）
export function createUltimate(opts = {}) { return pooled('ul' + (opts.mobile ? 1 : 0), opts, () => buildUltimate(!!opts.mobile)); }
function buildUltimate(mob) {
  const obj = new THREE.Group();   // 池化的那一整組
  const TB = 2.3, DUR = 4.0;   // TB：爆開（元素柱落下）時間
  // 五根柱子的上端（法陣上的印記，法陣往鏡頭那側抬高 TILT）與下端（地上）；以元素編號排
  const TOP = [], BOT = [];
  for (let e = 0; e < 5; e++) { TOP.push(new V3()); BOT.push(new V3()); }
  for (let k = 0; k < 5; k++) {
    const ph = -Math.PI / 2 + k * Math.PI * 2 / 5, x = Math.cos(ph) * ULT_RP * ULT_RC, z = Math.sin(ph) * ULT_RP * ULT_RC, e = ULT_PE[k];
    TOP[e].set(x, ULT_CY + z * Math.sin(ULT_TILT), z * Math.cos(ULT_TILT)); BOT[e].set(x, ULT_GY, z);
  }
  const uu = Object.assign({ uT: U(0), uC: U(0), uB: U(0), uDrop: U(0), uL: U(0), uI: U(0), uOn: U(0), uTop: U(TOP), uBot: U(BOT) }, elU());
  // ── 法陣：一片圓盤，線條全在片段著色器裡畫（fwidth 抗鋸齒 → 遠近都俐落）
  const dg = geoOf('ud', () => new THREE.CircleGeometry(1, 72));
  const DVS = /* glsl */`varying vec2 vP; void main(){ vP=vec2(position.x,-position.y); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
  const DFS = /* glsl */`${NZ} uniform float uT; uniform float uI; uniform float uOn; uniform float uC; uniform float uB; uniform vec3 uE1[5]; uniform vec3 uE2[5]; varying vec2 vP;
float ln(float d,float w){ float a=fwidth(d)*1.1+1e-5; return 1.-smoothstep(w-a,w+a,abs(d)); }
float seg(vec2 p,vec2 a,vec2 b){ vec2 pa=p-a,ba=b-a; float h=clamp(dot(pa,ba)/dot(ba,ba),0.,1.); return length(pa-ba*h); }
float glyph(vec2 q,float h){ q=q*2.-1.; float g=0.;
  g=max(g,step(.3,fract(h*7.1))*ln(q.x-(fract(h*5.3)-.5)*.5,.1)*step(abs(q.y),.78));
  g=max(g,step(.45,fract(h*13.7))*ln(q.y-(fract(h*3.1)-.5)*.9,.09)*step(abs(q.x),.62));
  g=max(g,step(.62,fract(h*29.3))*ln(q.x*.8-q.y*.6,.08)*step(length(q),.8));
  g=max(g,step(.7,fract(h*41.9))*ln(length(q-vec2(0.,.35))-.28,.08));
  return g; }
float band(float r,float an,float r0,float r1,float N,float rot,float sd){ if(r<r0||r>r1) return 0.;
  float a=fract((an+rot)/6.2832+1.)*N; float c=floor(a); return glyph(vec2(fract(a)*1.2-.1,(r-r0)/(r1-r0)),h1(c+sd)); }
void main(){ vec2 p=vP; float r=length(p); if(r>1.03||uI<=.002) discard; float an=atan(p.y,p.x);
  // 一開始照角度一圈畫出來（內圈晚一點）
  float sw=fract((an+1.5708)/6.2832+1.); float rev=smoothstep(sw-.04,sw,uOn*1.15-(1.-r)*.25);
  float L=0.;
  L=max(L,ln(r-.985,.007)); L=max(L,ln(r-.955,.0035)); L=max(L,ln(r-.80,.005)); L=max(L,ln(r-.78,.0025));
  L=max(L,ln(r-.66,.004)); L=max(L,ln(r-.53,.0035)); L=max(L,ln(r-.39,.004)); L=max(L,ln(r-.15,.004)); L=max(L,ln(r-.12,.0025));
  // 刻度
  if(r>.955&&r<.985){ float tk=fract(an/6.2832*120.); L=max(L,ln(tk-.5,.06)*.8); }
  // 兩圈符文（反向慢轉）
  L=max(L,band(r,an,.81,.945,64.,uT*.10,3.)*.95);
  L=max(L,band(r,an,.40,.52,36.,-uT*.16,11.)*.9);
  // 五芒星＋五邊形外接圓上的印記
  float sig=0.; vec3 sc=vec3(0.);
  for(int k=0;k<5;k++){ float a0=-1.5708+float(k)*1.2566, a2=a0+2.5133; vec2 A=vec2(cos(a0),sin(a0))*${ULT_RP.toFixed(2)}, B=vec2(cos(a2),sin(a2))*${ULT_RP.toFixed(2)};
    float d=seg(p,A,B); if(length(p-A)>.09&&length(p-B)>.09) L=max(L,ln(d,.004));
    float dr=length(p-A); float s=max(ln(dr-.085,.006),ln(dr-.06,.003)); s=max(s,ln(max(abs(p.x-A.x),abs(p.y-A.y))-.035,.003)*step(dr,.06));
    int e=${'k==0?2:k==1?4:k==2?3:k==3?0:1'}; sig=max(sig,s); sc+=uE1[e]*s+uE1[e]*exp(-dr*dr*260.)*(.2+uC*.8+uB*.9)*.4; }
  // 中心：六芒星
  for(int k=0;k<3;k++){ float a0=float(k)*2.0944+uT*.3; vec2 A=vec2(cos(a0),sin(a0))*.15, B=vec2(cos(a0+2.0944),sin(a0+2.0944))*.15, C=vec2(cos(a0+1.0472),sin(a0+1.0472))*.15, D=vec2(cos(a0+3.1416),sin(a0+3.1416))*.15;
    L=max(L,ln(seg(p,A,B),.0035)); L=max(L,ln(seg(p,C,D),.0035)); }
  L*=rev; sig*=rev; sc*=rev;
  // 金色線＋白熱芯；線外一圈柔光；圓盤內淡淡的暗色能量霧（亮背景看得出輪廓）
  float flick=.92+.08*sin(uT*23.+r*30.);
  float haze=smoothstep(1.,.9,r)*(.1+.08*vn(vec3(p*6.,uT*.4)))*rev;
  vec3 gold=vec3(1.,.58,.16), hot=vec3(1.,.9,.7);
  vec3 c=mix(gold,hot,L*L*.7)*L*1.25*flick + sc*1.1;
  float al=clamp(L*.9+sig*.6+haze,0.,1.)*uI;
  vec3 ink=vec3(.06,.025,.005)*haze;   // 暗色底霧：亮背景上法陣的輪廓靠它
  gl_FragColor=vec4((c*uI+ink*uI),al); }`;
  const disk = addMesh(obj, dg, smat(DVS, DFS, uu, mob, { side: THREE.DoubleSide }), 3);
  disk.position.set(0, ULT_CY, 0); disk.rotation.x = -Math.PI / 2 - ULT_TILT; disk.scale.setScalar(ULT_RC); REFS.push([disk]);
  // ── 五道元素柱：每元素一條主柱＋幾條纏繞的細流（形與質感依元素不同）
  const NPP = mob ? 4 : 7;
  const pillars = ribbons(obj, { n: NPP * 5, seg: mob ? 14 : 22, seed: 131, mob, ro: 6, uniforms: uu,
    curve: /* glsl */`uniform float uDrop; uniform float uL; uniform vec3 uTop[5]; uniform vec3 uBot[5];
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float e=floor(id/${NPP}.); float k=mod(id,${NPP}.); int ie=int(e); vec3 A=uTop[ie], B=uBot[ie];
  float sy=s*uDrop; vec3 c=mix(A,B,sy); gC=c; col=vec3(e,k,0.);
  float on=step(.001,uDrop)*uL; float tip=smoothstep(1.,.93,s);
  if(k<.5){ float W=e<.5?.36:e<1.5?.27:e<2.5?.1:e<3.5?.28:.34;
    w=W*(.7+.25*sy+.45*sy*sy*sy)*(.6+.4*uL)*(1.+.08*sin(sy*14.-uT*20.)); a=on*smoothstep(0.,.03,s)*tip; return c; }
  float sp=e>2.5&&e<3.5?2.2:1.; float th=r.x*6.2832+sy*(5.+4.*r.y)*sp-uT*(4.+3.*r.z)*sp;
  float R=(e>2.5&&e<3.5?.2+.3*r.z:.1+.22*r.z)*(.7+.5*sy);
  w=(e>2.5&&e<3.5?.012+.02*r.w:.03+.05*r.w)*(.5+.5*uL); a=on*sin(3.1416*s)*(.55+.45*r.y)*tip;
  return c+vec3(cos(th)*R,0.,sin(th)*R); }`,
    frag: /* glsl */`uniform float uL;
vec4 shade(){ int e=int(vC.x+.5); float x=abs(vS), edge=1.-x; bool mn=vC.y<.5; float u=vU*5.-uT*7.;
  if(e==0){ // 火：火焰本體＋外緣煤灰，芯白黃
    float n=vn(vec3(u*1.2,vS*1.6,vI*3.)), n2=vn(vec3(u*3.,vS*3.5,vI*7.+uT*3.));
    float fil=pow(rid(vn(vec3(u*.8,vS*3.,vI*1.7))),5.);
    float body=smoothstep(0.,.42,edge-(n-.5)*.9-(n2-.5)*.45); float heat=body*(.5+.45*n2)+fil*.35+pow(edge,4.)*.45;
    vec3 c=fireRamp(heat*1.1)*(.95+fil*.5); float soot=smoothstep(.42,.08,heat)*body; c=mix(c,vec3(.05,.035,.03),soot*.75);
    float a=body*.92*vA; return vec4(c*a,a); }
  if(e==1){ // 冰：晶刃（切面色塊）＋冷白芯＋細裂紋
    float f=h3(floor(vec3(u*2.2,vS*3.,vI*5.))); float n=vn(vec3(u*.9,vI*5.,1.));
    float body=smoothstep(0.,.1,edge-.25*(n-.5)-.1); float cr=pow(rid(vn(vec3(u*1.6,vS*5.,vI*9.))),10.);
    vec3 c=mix(vec3(.04,.17,.33),vec3(.45,.78,.98),.25+.55*pow(edge,.7)+f*.25)+vec3(.9,.97,1.)*(pow(edge,7.)*.9+cr*.6);
    float a=body*(mn?.78:.6)*vA; return vec4(c*a,a); }
  if(e==2){ // 雷：窄的電漿芯（真正的閃電另外畫）
    float fl=.7+.5*vn(vec3(uT*30.,vI,0.)); float core=pow(edge,6.), h=pow(edge,2.2)*.5;
    vec3 c=vec3(.95,.92,1.)*core*1.3*fl+vec3(.5,.34,1.)*h*fl; float a=clamp(core*.85+h*.55,0.,1.)*vA; return vec4(c*a,a); }
  if(e==3){ // 風：好幾條亮綠白的氣流絲
    float s1=pow(rid(vn(vec3(u*.7,vS*5.,vI*3.3))),5.), s2=pow(rid(vn(vec3(u*1.5,vS*9.,vI*7.7+3.))),8.);
    float m=pow(edge,.8); float f=(s1*.85+s2*.7)*m+pow(edge,5.)*(mn?.35:.15);
    vec3 c=mix(vec3(.16,.36,.27),vec3(.62,1.,.74),.3+.6*s1)+vec3(.92,1.,.95)*s2*.6; float a=clamp(f*.9,0.,.92)*vA; return vec4(c*a,a); }
  // 土：砂土流（暗褐、顆粒）＋發熱的橘色裂光
  float n=vn(vec3(u*1.1,vS*2.,vI*5.3)); float g=h3(floor(vec3(u*26.,vS*8.,vI*13.)));
  float s1=pow(rid(vn(vec3(u*.8,vS*5.,vI*3.3))),3.); float lv=pow(rid(vn(vec3(u*1.4,vS*3.,vI*2.1+7.))),14.);
  float body=smoothstep(0.,.35,edge-(n-.5)*.8)*(.55+.45*s1);
  vec3 c=mix(vec3(.16,.1,.05),vec3(.6,.42,.22),.3+.6*s1)*(.7+.45*g)+vec3(1.,.5,.12)*lv*1.4*pow(edge,.5);
  float a=body*.92*vA; return vec4(c*a,a); }` });
  // ── 雷柱的真閃電（集氣時沿法陣外圈爬的小電弧）
  const bolts = new Bolts(obj, mob ? 1400 : 3000, { ro: 8, core: [1, 0.98, 1], halo: [0.6, 0.45, 1], ink: [0.2, 0.08, 0.45], haloA: 0.65 });
  // ── 土柱：立體岩塊（一半沿柱往下砸、一半在落點往外噴）
  const NRK = mob ? 12 : 24;
  const rk = rocks(obj, { n: NRK, seed: 141, mob, ro: 7, uniforms: uu,
    rock: /* glsl */`uniform float uB; uniform float uDrop; uniform float uL; uniform vec3 uTop[5]; uniform vec3 uBot[5];
void rock(float id,vec4 r,float t,out vec3 pos,out float sz,out vec3 tint,out float hot){
  vec3 A=uTop[4], B=uBot[4]; float tb=max(0.,t-${TB.toFixed(2)}); tint=mix(vec3(.2,.16,.13),vec3(.42,.34,.26),r.x); hot=step(.7,r.y)*.9;
  if(id<${(NRK / 2).toFixed(1)}){ float ph=fract(r.x+tb*(.9+.7*r.y)); float an=r.z*6.2832+tb*3.; float R=.15+.3*r.w;
    pos=mix(A,B,ph*uDrop)+vec3(cos(an)*R,0.,sin(an)*R); sz=(.05+.09*r.w*r.w)*step(.001,uDrop)*uL*smoothstep(0.,.08,ph); }
  else { float an=r.z*6.2832; vec3 d=normalize(vec3(cos(an),.6+1.4*r.y,sin(an))); float sp=1.5+2.5*r.w;
    vec3 p=B+d*sp*tb+vec3(0.,-4.5*tb*tb,0.); p.y=max(p.y,B.y+.03); pos=p; sz=(.04+.1*r.x*r.x)*step(.001,tb)*(1.-smoothstep(1.,1.6,tb)); } }` });
  // ── 冰柱：落點冒出的立體冰刺（＋沿柱掉的冰晶）
  const NCR = mob ? 9 : 16;
  const ice = crystals(obj, { n: NCR, seed: 151, mob, ro: 7, uniforms: uu,
    cry: /* glsl */`uniform float uB; uniform float uDrop; uniform float uL; uniform vec3 uTop[5]; uniform vec3 uBot[5];
void cry(float id,vec4 r,float t,out vec3 pos,out vec3 dir,out float len,out float wid){
  vec3 A=uTop[1], B=uBot[1]; float tb=max(0.,t-${TB.toFixed(2)}-.12);
  if(id<${(NCR * 0.7).toFixed(1)}){ float an=r.x*6.2832; float R=.1+.45*r.y; pos=B+vec3(cos(an)*R,-.05,sin(an)*R);
    dir=normalize(vec3(cos(an)*(.3+.8*r.y),1.,sin(an)*(.3+.8*r.y))); float g=smoothstep(0.,.16+.1*r.z,tb)*uL;
    len=(.35+.75*r.z*(1.-r.y*.5))*g; wid=(.12+.1*r.w)*len/(.35+.75*r.z); }
  else { float ph=fract(r.x+tb*(1.2+.6*r.y)); float an=r.z*6.2832+tb*2.; pos=mix(A,B,ph*uDrop)+vec3(cos(an),0.,sin(an))*(.2+.15*r.w);
    dir=normalize(vec3(r.y-.5,-1.,r.w-.5)); len=.16*step(.001,uDrop)*uL*smoothstep(0.,.1,ph); wid=.04; } }` });
  // ── 元素粒子：前 40％＝集氣時往印記匯聚的光點；其餘＝落地後各元素的碎屑（火星往上竄、冰屑閃、雷火花、風屑繞、土粒飛落）
  const NSP = mob ? 100 : 180, NM = Math.floor(NSP * 0.4);
  const sparks = particles(obj, { n: NSP, seed: 137, mob, ro: 10, stretch: 1, uniforms: uu,
    part: /* glsl */`uniform float uB; uniform float uC; uniform float uL; uniform vec3 uTop[5]; uniform vec3 uBot[5]; uniform vec3 uE1[5]; uniform vec3 uE2[5];
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  int e=int(mod(id,5.)); vec3 A=uTop[e], B=uBot[e]; col=mix(uE1[e],uE2[e],r.w*.6);
  if(id<${NM}.){ float ph=fract(t*(.45+.3*r.y)+r.x); float an=r.z*6.2832+ph*5.; float R=(1.-ph)*(.5+.9*r.w);
    pos=mix(B+vec3(0.,.6,0.),A,ph*ph)+vec3(cos(an)*R,0.,sin(an)*R); sz=.012+.014*r.w; a=uC*smoothstep(0.,.15,ph)*smoothstep(1.,.85,ph); return; }
  float tb=max(0.,t-${TB.toFixed(2)}); float an=r.z*6.2832; vec3 h=vec3(cos(an),0.,sin(an));
  a=step(.001,tb)*uL; sz=.01+.014*r.w;
  if(e==0){ float ph=fract(r.x+tb*(.5+.4*r.y)); pos=B+h*(.2+.9*ph*r.y)+vec3(sin(ph*9.+r.x*6.)*.1,ph*(1.5+1.5*r.w),0.); a*=smoothstep(1.,.6,ph); col=mix(vec3(1.,.42,.06),vec3(1.,.82,.4),r.w); }
  else if(e==1){ float ph=fract(r.x+tb*.35); pos=mix(A,B,.3+.7*r.y)+h*(.3+.5*r.w)+vec3(0.,-ph*.8,0.); a*=sin(3.1416*ph)*(.5+.5*sin(t*20.+id)); sz=.008+.008*r.w; col=vec3(.85,.95,1.); }
  else if(e==2){ float ph=fract(r.x+tb*(1.6+r.y)); vec3 d=normalize(h+vec3(0.,.4+r.y,0.)); pos=B+d*ph*(.8+1.2*r.w)+vec3(0.,-ph*ph*.8,0.); a*=1.-ph; col=mix(vec3(.75,.6,1.),vec3(1.),r.w); }
  else if(e==3){ float ph=fract(r.x+tb*(.4+.3*r.y)); float th=an+tb*(4.+2.*r.y); float R=.35+.5*r.w; pos=mix(B,A,ph*.8)+vec3(cos(th)*R,0.,sin(th)*R); a*=sin(3.1416*ph)*.8; col=mix(vec3(.5,.85,.6),vec3(.9,1.,.92),r.w); }
  else { vec3 d=normalize(h+vec3(0.,.8+1.2*r.y,0.)); float sp=1.2+2.5*r.w; vec3 p=B+d*sp*tb+vec3(0.,-4.*tb*tb,0.); p.y=max(p.y,B.y); pos=p; a*=1.-smoothstep(.8,1.4,tb); col=mix(vec3(.3,.22,.14),vec3(.62,.46,.28),r.w); } }`,
    frag: /* glsl */`vec4 shadeP(){ float d=dot(vUv,vUv)/.75; float g=max(0.,1.-d); g*=g; int e=int(mod(vI,5.));
  if(e==4&&vI>=${NM}.){ float m=smoothstep(1.,.4,sqrt(d)); return vec4(vC*m*vA,m*vA); }   // 土粒：不發光、實心
  return vec4(vC*g*vA*2.,g*vA*.8); }` });
  // ── 落點的煙／霧／塵（依元素：火＝黑煙、冰＝白霜霧、雷＝焦煙、風＝淡塵、土＝褐色塵土）
  const NPF = mob ? 20 : 30;
  const puffs = particles(obj, { n: NPF, seed: 157, mob, ro: 5, uniforms: uu,
    part: /* glsl */`uniform float uB; uniform float uL; uniform vec3 uBot[5];
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  int e=int(mod(id,5.)); vec3 B=uBot[e]; float tb=max(0.,t-${TB.toFixed(2)}); float k=1.-exp(-tb*2.5);
  float an=r.z*6.2832; pos=B+vec3(cos(an)*(.2+.9*r.y)*k,.15+k*(.3+.6*r.w)+(e==0?tb*.5:0.),sin(an)*(.2+.9*r.y)*k);
  sz=(.13+.13*r.w)*(.5+k*.8); a=step(.001,tb)*smoothstep(0.,.12,tb)*uL*(e==0?.55:e==1?.32:e==2?.35:e==3?.2:.55);
  col=e==0?vec3(.1,.075,.06):e==1?vec3(.82,.9,.97):e==2?vec3(.2,.18,.24):e==3?vec3(.66,.74,.68):vec3(.52,.4,.26); }`,
    frag: P_PUFF });
  // ── 光：五個落點的衝擊閃光、法陣中心的集氣光
  const glow = particles(obj, { n: 6, seed: 149, mob, ro: 11, uniforms: uu,
    part: /* glsl */`uniform float uB; uniform float uC; uniform float uL; uniform float uI; uniform vec3 uBot[5]; uniform vec3 uE1[5];
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  if(id>4.5){ pos=vec3(0.,${ULT_CY.toFixed(2)},0.); sz=.35+uC*.3; a=uC*.25*(.8+.2*sin(t*30.)); col=vec3(1.,.7,.35); return; }
  int e=int(id); float tb=max(0.,t-${TB.toFixed(2)}); pos=uBot[e]+vec3(0.,.15,0.); sz=.32+tb*.4; a=step(.001,tb)*(exp(-tb*8.)*.7+.06*uL); col=mix(uE1[e],vec3(1.),.3); }`, frag: P_GLOW });
  const all = [pillars, rk, ice, sparks, puffs, glow];
  const vis = (s, on) => { for (const m of s.meshes) m.visible = on; };
  const _a = new V3(), _b = new V3();
  return {
    root: obj,
    reset() { bolts.clear(); },
    update(t, dt, st = {}) {
      if (st.pos) obj.parent.position.copy(st.pos);
      const C = sstep(0.3, 1.2, t) * (1 - sstep(TB, TB + 0.3, t));
      const B = t < TB ? 0 : clamp((t - TB) / (DUR - TB), 0.0001, 1);
      const drop = t < TB ? 0 : sstep(TB, TB + 0.2, t), Lf = 1 - sstep(DUR - 0.75, DUR - 0.05, t);
      const I = sstep(0, 0.5, t) * (1 + 0.6 * Math.exp(-Math.max(0, t - TB) * 5) * (t >= TB ? 1 : 0) + 0.25 * C) * (1 - sstep(DUR - 1.0, DUR, t));
      uu.uT.value = t; uu.uC.value = C; uu.uB.value = B; uu.uDrop.value = drop; uu.uL.value = Lf; uu.uI.value = I; uu.uOn.value = sstep(0, 1.1, t);
      for (const s of all) s.u.uT.value = t;
      // 效能：這個階段不透明度一定是 0 的部分整個不畫。條件跟各自著色器裡的一樣
      const bOn = t >= TB || FIRST;
      disk.visible = I > 0.002 || FIRST; vis(pillars, bOn); vis(rk, bOn); vis(ice, bOn); vis(puffs, bOn);
      // 閃電：落下後雷柱一直劈（0.06 秒換形狀、2～3 道、有分岔）；集氣時法陣外圈偶爾爬一道小電弧
      bolts.begin();
      if (t >= TB && Lf > 0.01) {
        const k = Math.floor(t / 0.06), r = rng(k * 7919 + 13), A = TOP[2], Bt = BOT[2], n = mob ? 2 : 3;
        for (let j = 0; j < n; j++) {
          const fl = (j === 0 ? 1.3 : 0.75 + 0.5 * r()) * Lf;
          _a.set(A.x + (r() - 0.5) * 0.15, A.y, A.z + (r() - 0.5) * 0.15);
          _b.set(Bt.x + (r() - 0.5) * 0.7, Bt.y + (_a.y - Bt.y) * (1 - drop), Bt.z + (r() - 0.5) * 0.7);
          bolts.strikeS(r, _a.x, _a.y, _a.z, _b.x, _b.y, _b.z, mob ? 5 : 6, 0.18, j === 0 ? 0.05 : 0.03, mob ? 2 : 3, fl, 2, 1);
        }
      } else if (C > 0.2) {
        const k = Math.floor(t / 0.11), r = rng(k * 613 + 7);
        if (r() < 0.6) { const a0 = r() * 6.28, a1 = a0 + 0.3 + r() * 0.5, R0 = ULT_RC * 0.97, s = Math.sin(ULT_TILT), c = Math.cos(ULT_TILT);
          bolts.strikeS(r, Math.cos(a0) * R0, ULT_CY + Math.sin(a0) * R0 * s, Math.sin(a0) * R0 * c, Math.cos(a1) * R0, ULT_CY + Math.sin(a1) * R0 * s, Math.sin(a1) * R0 * c, 4, 0.25, 0.018, 1, C * 0.9, 1, 1); }
      }
      bolts.end();
      return t < DUR + 0.05;
    },
  };
}

// ---------------------------------------------------------------- 立體冰晶（instanced 六角尖柱，真的 3D、自己寫深度）
// cry GLSL：void cry(float id,vec4 r,float t,out vec3 pos,out vec3 dir,out float len,out float wid)（pos＝底部、dir＝朝向、len＝長、wid＝寬）
const CRYG = (() => { const g0 = new THREE.LatheGeometry([new THREE.Vector2(0, 0), new THREE.Vector2(0.5, 0.06), new THREE.Vector2(0.44, 0.7), new THREE.Vector2(0, 1)], 6); const g = g0.toNonIndexed(); g.computeVertexNormals(); g.userData.shared = true; return g; })();
const CRY_FS = /* glsl */`${NZ} uniform float uT; varying vec3 vN; varying vec3 vV; varying float vY; varying float vK; varying vec3 vL;
void main(){ if(vK<=.0005) discard; vec3 n=normalize(vN); float fr=pow(1.-abs(dot(n,normalize(vV))),2.);
  float l=clamp(dot(n,normalize(vec3(-.35,.8,.5))),0.,1.); float cr=pow(rid(vn(vL*3.2)),12.)+pow(rid(vn(vL*7.+2.)),16.)*.6;
  vec3 c=mix(vec3(.03,.14,.3),vec3(.36,.68,.92),l*.75+.15)+vec3(.85,.95,1.)*(fr*.75+cr*.45+pow(l,12.)*.6);
  c=mix(c,vec3(.92,.97,1.),smoothstep(.72,1.,vY)*.55);
  float a=.66+.3*fr; gl_FragColor=vec4(c*a,a); }`;
function crystals(parent, o) {
  const { n, seed = 9, cry, uniforms = {}, mob = false, ro = 7 } = o;
  const g = geoOf('cr' + n + '|' + seed, () => {
    const g0 = new THREE.InstancedBufferGeometry();
    g0.setAttribute('position', CRYG.getAttribute('position')); g0.setAttribute('normal', CRYG.getAttribute('normal'));
    const R = rng(seed), ar = new Float32Array(n * 4), id = new Float32Array(n);
    for (let i = 0; i < n; i++) { ar.set([R(), R(), R(), R()], i * 4); id[i] = i; }
    g0.setAttribute('iR', new THREE.InstancedBufferAttribute(ar, 4)); g0.setAttribute('iI', new THREE.InstancedBufferAttribute(id, 1));
    g0.instanceCount = n; return g0;
  });
  const base = Object.assign({ uT: U(0) }, uniforms);
  const vs = /* glsl */`${NZV}
uniform float uT; attribute vec4 iR; attribute float iI; varying vec3 vN; varying vec3 vV; varying float vY; varying float vK; varying vec3 vL;
${cry}
void main(){ vec3 pos,dir; float len,wid; cry(iI,iR,uT,pos,dir,len,wid);
  vec3 up=normalize(dir); vec3 s0=normalize(cross(up,abs(up.y)>.9?vec3(1.,0.,0.):vec3(0.,1.,0.))); vec3 f0=cross(s0,up);
  float ca=cos(iR.w*6.2832), sa=sin(iR.w*6.2832); vec3 sd=s0*ca+f0*sa, fw=f0*ca-s0*sa; float wd=max(wid,1e-4), ld=max(len,1e-4);
  vec3 lp=pos+sd*position.x*wid+up*position.y*len+fw*position.z*wid; vec3 ln=normalize(sd*normal.x/wd+up*normal.y/ld+fw*normal.z/wd);
  vec4 mv=modelViewMatrix*vec4(lp,1.); vN=normalize(normalMatrix*ln); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz);
  vY=position.y; vK=len; vL=position*vec3(2.,1.,2.)+iR.xyz*7.; gl_Position=projectionMatrix*mv; }`;
  const m = smat(vs, CRY_FS, base, mob, { depthWrite: true, depthTest: true });
  const meshes = [addMesh(parent, g, m, ro)]; if (REFS) REFS.push(meshes);
  return { u: base, meshes, geo: g, tris: n * 36 };
}


// ============================================================== 7. 組合技的附屬（V0.1.27，B §7.3）
// 多元素招式＝一個主體（形×質的雙元素融合）＋其他元素的「附屬」。附屬只用自己的語彙、放在固定位置：
//   土＝4～8 顆低多邊形岩塊在主體外圍環繞（傾斜 15°；龍捲是沿螺旋往上繞）　雷＝2～4 道鋸齒電弧在附屬物之間跳（沒有別的附屬時沿主體表面爬）
//   冰＝主體表面的冰刺殼（雷雲時改成往下落的冰雹）
// createAdjuncts({ shape, rocks, ice, arcs, ... }) 疊在主體同一個位置、同一個縮放；高峰（peak）那一下附屬被主體帶走：先往內吸 0.12 秒，再被炸飛、受重力落下、熄掉。
//   shape：'funnel'（龍捲：原點在漏斗中段，H、R0、R1、Rp 跟漏斗一樣）、'sphere'（瞬間爆：半徑 R）、'cloud'（雷雲：雲在上、地面在 y=-1.25）、'beam'（光束：沿 +z 長 L、半徑 R）
//   gather：一開始的半徑倍數（相爆：從多邊形的角被吸過來），gatherT：吸到定位的秒數；peak：高峰秒數（null＝沒有高峰，end 前淡掉）；end：最晚結束
//   hot：岩塊是燒紅的（主體是火／熔岩）；lit：主體的光色（岩塊靠主體那一側的反光）
// V0.1.28 classic：附屬的岩塊、冰刺用平滑法線（柔光寫實，不是切面平塗）
const ICEG = (() => { const g = new THREE.ConeGeometry(0.5, 1, 7, 2).translate(0, 0.5, 0); g.computeVertexNormals(); g.userData.shared = true; return g; })();
const ROCKS = (() => { const g = new THREE.IcosahedronGeometry(1, 1); const p = g.getAttribute('position'); for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), k = 0.78 + 0.35 * (Math.sin(x * 9.1 + y * 5.7 + z * 7.3) * 0.5 + 0.5); p.setXYZ(i, x * k, y * k * 0.85, z * k); } g.computeVertexNormals(); g.userData.shared = true; return g; })();
const ADJ_VS = /* glsl */`varying vec3 vN; varying vec3 vL; varying float vY;
void main(){ vec4 p=instanceMatrix*vec4(position,1.); vN=normalize(normalMatrix*(mat3(instanceMatrix)*normal)); vL=position*2.7+instanceMatrix[3].xyz*3.1; vY=position.y;
  gl_Position=projectionMatrix*modelViewMatrix*p; }`;
const ADJ_ROCK_FS = /* glsl */`${NZV} uniform float uT; uniform float uHot; uniform vec3 uLit; uniform vec3 uCrk; uniform float uA; varying vec3 vN; varying vec3 vL; varying float vY;
void main(){ vec3 n=normalize(vN); float l=clamp(dot(n,normalize(vec3(-.35,.8,.5))),0.,1.);
  vec3 c=mix(vec3(.13,.115,.1),vec3(.42,.39,.34),l)*(.78+.4*vn(vL*5.))*(.85+.15*vn(vL*13.));   // 灰黑岩：亮面／暗面＋細顆粒（fx1）
  float cr=pow(rid(vn(vL*1.9)),14.); float pul=.8+.2*sin(uT*5.+vL.x*3.);
  c=mix(c,uCrk*pul*1.3,smoothstep(.12,.7,cr)*(.35+.65*uHot));                           // 裂縫微光（燒紅的岩塊比較亮）
  c+=uLit*pow(1.-abs(n.z),2.)*.45;                                                    // 主體照過來的邊緣反光
  gl_FragColor=vec4(c*uA,uA); }`;
const ADJ_ICE_FS = /* glsl */`uniform float uA; varying vec3 vN; varying vec3 vL; varying float vY;
void main(){ vec3 n=normalize(vN); float l=clamp(dot(n,normalize(vec3(-.35,.8,.5))),0.,1.); float fr=1.-abs(n.z);
  vec3 c=mix(vec3(.04,.16,.31),vec3(.42,.74,.96),l*.8+.1)+vec3(.85,.95,1.)*(pow(fr,2.)*.7+pow(l,10.)*.5);   // fx1：深藍→冰藍、邊緣菲涅耳亮光、高光
  c=mix(c,vec3(.93,.975,1.),smoothstep(.7,1.,vY)*.6);                                // 尖端霜白
  float a=(.74+.24*fr)*uA; gl_FragColor=vec4(c*a,a); }`;
export function createAdjuncts(o = {}) {
  const mob = !!o.mobile, obj = new THREE.Group(), shape = o.shape || 'sphere';
  const NR = Math.min(8, o.rocks | 0), NI = Math.min(mob ? 8 : 12, o.ice | 0), NA = Math.min(4, o.arcs | 0);
  const R = o.R ?? 1, H = o.H ?? 2.5, R0 = o.R0 ?? 0.1, R1 = o.R1 ?? 0.52, Rp = o.Rp ?? 1.2, L = o.L ?? 6;
  const gather = o.gather ?? 1, gatherT = o.gatherT ?? 0.5, peak = o.peak ?? null, end = o.end ?? (peak != null ? peak + 1.4 : 4);
  const rs = rng(o.seed ?? 17), lit = new THREE.Color(...(o.lit || [1, 0.45, 0.1]));
  const frad = y => R0 + (R1 - R0) * Math.pow(Math.max(y, 0), Rp);
  const uR = { uT: U(0), uHot: U(o.hot ? 1 : 0), uLit: U(new V3(lit.r, lit.g, lit.b)), uCrk: U(new V3(...(o.hot ? [1, 0.42, 0.06] : [0.9, 0.69, 0.29]))), uA: U(1) };
  const rockM = NR ? new THREE.InstancedMesh(ROCKS, new THREE.ShaderMaterial({ vertexShader: ADJ_VS, fragmentShader: ADJ_ROCK_FS, uniforms: uR, transparent: true, depthWrite: true, ...PREMUL, defines: defs(mob) }), NR) : null;
  const uI = { uA: U(1) };
  const iceM = NI ? new THREE.InstancedMesh(ICEG, new THREE.ShaderMaterial({ vertexShader: ADJ_VS, fragmentShader: ADJ_ICE_FS, uniforms: uI, transparent: true, depthWrite: true, ...PREMUL }), NI) : null;
  for (const m of [rockM, iceM]) if (m) { m.frustumCulled = false; m.renderOrder = 6; obj.add(m); }
  const bolts = NA ? new Bolts(obj, mob ? 900 : 1600, { ro: 9, core: [1, 0.97, 1], halo: [0.61, 0.48, 1], ink: [0.165, 0.086, 0.376], haloA: 0.55 }) : null;
  // 每顆岩塊／冰刺的固定參數
  const RK = Array.from({ length: NR }, (_, i) => ({ a: i / NR * 6.2832 + rs() * 0.5, y: 0.12 + 0.78 * ((i + rs() * 0.6) / NR), s: 0.75 + 0.5 * rs(), sp: 0.9 + 0.5 * rs(), tilt: rs() * 6.28, v: [rs() - 0.5, 0.6 + rs() * 0.8, rs() - 0.5] }));
  const IC = Array.from({ length: NI }, (_, i) => { const z = 1 - 2 * (i + 0.5) / NI, an = i * 2.39996 + rs() * 0.3; return { a: an, z, y: 0.1 + 0.8 * rs(), s: 0.7 + 0.6 * rs(), ph: rs(), v: [rs() - 0.5, 0.3 + rs() * 0.6, rs() - 0.5] }; });
  const _m = new THREE.Matrix4(), _q = new THREE.Quaternion(), _p = new V3(), _s = new V3(), _d = new V3(), Y = new V3(0, 1, 0);
  const rp = RK.map(() => new V3()), ip = IC.map(() => new V3()), it = IC.map(() => new V3()), pk0 = { r: null, i: null };
  const tilt = 0.26;   // 外圍軌道傾斜 15°
  function base(t) {   // 高峰前：附屬在固定位置（時間＝t）
    const g = gather === 1 ? 1 : gather + (1 - gather) * (1 - Math.pow(1 - clamp01(t / gatherT), 3));
    RK.forEach((k, i) => {
      const a = k.a + t * k.sp * 1.6;
      if (shape === 'funnel') { const y = k.y, rr = (frad(y) * 1.32 + 0.1) * g; rp[i].set(Math.cos(a) * rr, (y - 0.5) * H + Math.sin(a * 2 + k.tilt) * 0.06, Math.sin(a) * rr); }
      else if (shape === 'cloud') { const y = k.y, rr = (0.22 + 0.45 * y) * g; rp[i].set(Math.cos(a * 1.4) * rr, -1.15 + 1.2 * y, Math.sin(a * 1.4) * rr); }
      else if (shape === 'beam') { const z = ((k.y + t * 0.35) % 1) * L, rr = R * 2.1 * g; rp[i].set(Math.cos(a * 1.8) * rr, Math.sin(a * 1.8) * rr, z); }
      else { const rr = R * 1.35 * g; rp[i].set(Math.cos(a) * rr, Math.sin(a) * rr * tilt + Math.sin(t * 1.7 + k.tilt) * R * 0.05, Math.sin(a) * rr); }
    });
    IC.forEach((k, i) => {
      if (shape === 'cloud') { const ph = (k.ph + t * 1.1) % 1, rr = 0.25 + 0.65 * Math.abs(Math.sin(k.a)); ip[i].set(Math.cos(k.a) * rr, 0.35 - ph * 1.6, Math.sin(k.a) * rr); it[i].set(0, -1, 0); return; }
      if (shape === 'funnel') { const a = k.a + t * 2.4 - k.y * 5.5, rr = frad(k.y) * 0.98; it[i].set(Math.cos(a), 0.25, Math.sin(a)).normalize(); ip[i].set(Math.cos(a) * rr, (k.y - 0.5) * H, Math.sin(a) * rr); return; }
      if (shape === 'beam') { const z = ((k.ph + t * 0.25) % 1) * L, a = k.a + t * 1.5; it[i].set(Math.cos(a), Math.sin(a), 0.35).normalize(); ip[i].set(Math.cos(a) * R * 0.9, Math.sin(a) * R * 0.9, z); return; }
      const q = Math.sqrt(1 - k.z * k.z), a = k.a + t * 0.5; it[i].set(Math.cos(a) * q, k.z, Math.sin(a) * q); ip[i].copy(it[i]).multiplyScalar(R * 0.9 * (gather === 1 ? 1 : 0.5 + 0.5 * clamp01(t / gatherT)));
    });
  }
  const rockSz = shape === 'funnel' ? 0.13 : shape === 'cloud' ? 0.08 : shape === 'beam' ? R * 0.8 : R * 0.13, iceL = shape === 'funnel' ? 0.26 : shape === 'cloud' ? 0.12 : shape === 'beam' ? R * 1.4 : R * 0.36;
  function place(t) {
    const pre = peak == null || t < peak, grow = clamp01(t / 0.2), fadeE = 1 - sstep(end - 0.5, end, t);
    if (pre) base(t);
    let suck = 1, fly = -1;
    if (!pre) { if (!pk0.r) { base(peak); pk0.r = rp.map(v => v.clone()); pk0.i = ip.map(v => v.clone()); } const u = t - peak; if (u < 0.12) suck = 1 - 0.55 * (u / 0.12); else fly = u - 0.12; }
    const gk = shape === 'funnel' || shape === 'cloud' ? 1 : R;   // 重力（模組單位／秒²）
    RK.forEach((k, i) => {
      if (!pre) { const p0 = pk0.r[i]; if (fly < 0) rp[i].copy(p0).multiplyScalar(suck); else { _d.set(p0.x, 0, p0.z).normalize(); rp[i].copy(p0).multiplyScalar(0.45).addScaledVector(_d, fly * 2.6 * gk).add(_p.set(k.v[0] * fly, k.v[1] * fly * 2.2 * gk - 4.9 * fly * fly * gk, k.v[2] * fly)); } }
      const sc = rockSz * k.s * grow * fadeE * (fly < 0 ? 1 : Math.max(0, 1 - fly / 1.1));
      _q.setFromAxisAngle(_d.set(Math.sin(k.tilt), Math.cos(k.tilt), 0.3).normalize(), t * (1.2 + k.sp) + k.tilt);
      _m.compose(rp[i], _q, _s.set(sc, sc * 0.8, sc)); rockM.setMatrixAt(i, _m);
    });
    IC.forEach((k, i) => {
      let p = ip[i], d = it[i];
      if (!pre) { const p0 = pk0.i[i]; if (fly < 0) p.copy(p0).multiplyScalar(suck); else { d = _d.copy(p0).normalize(); p.copy(p0).multiplyScalar(0.6).addScaledVector(d, fly * 2.4 * gk).add(_p.set(k.v[0] * fly, -4.9 * fly * fly * gk, k.v[2] * fly)); } }
      const sc = iceL * k.s * grow * fadeE * (fly < 0 ? 1 : Math.max(0, 1 - fly / 0.9)) * (shape === 'cloud' ? 1 : 1);
      _q.setFromUnitVectors(Y, d.lengthSq() > 1e-6 ? d.clone().normalize() : Y);
      _m.compose(p, _q, _s.set(sc * 0.3, sc, sc * 0.3)); iceM.setMatrixAt(i, _m);
    });
    if (rockM) rockM.instanceMatrix.needsUpdate = true; if (iceM) iceM.instanceMatrix.needsUpdate = true;
    return { pre, fly, fadeE };
  }
  function drawArcs(t, s) {
    if (!bolts) return; bolts.begin();
    const on = s.pre ? clamp01(t / 0.25) * s.fadeE : (t - peak < 0.12 ? 1.3 : 0);   // 高峰那一下最後閃一次，之後熄掉
    if (on > 0.01) {
      const k = Math.floor(t / 0.075), r = rng(k * 7907 + 3);   // 0.075 秒換一次形狀
      const anchors = NR >= 2 ? rp : NI >= 2 ? ip.map((p, i) => p.clone().addScaledVector(it[i], iceL * IC[i].s * 0.9)) : null;
      for (let j = 0; j < NA; j++) {
        let a, b;
        if (anchors) { const n = anchors.length, i0 = (j * 2 + k) % n, i1 = (i0 + 1 + (r() < 0.3 ? 1 : 0)) % n; a = anchors[i0]; b = anchors[i1]; }
        else if (shape === 'funnel') { const y0 = ((j / NA + t * 0.45) % 1) * 0.8 + 0.05, an = j * 2.1 - t * 2.4 + y0 * 5.5, an2 = an + 0.9; a = new V3(Math.cos(an) * frad(y0) * 1.08, (y0 - 0.5) * H, Math.sin(an) * frad(y0) * 1.08); const y1 = Math.min(1, y0 + 0.16); b = new V3(Math.cos(an2) * frad(y1) * 1.08, (y1 - 0.5) * H, Math.sin(an2) * frad(y1) * 1.08); }
        else if (shape === 'cloud') { const an = r() * 6.28, rr = 0.2 + 0.5 * r(); a = new V3(Math.cos(an) * rr, 0.55 + 0.15 * r(), Math.sin(an) * rr); b = new V3(a.x + (r() - 0.5) * 0.9, 0.5 + 0.2 * r(), a.z + (r() - 0.5) * 0.9); }
        else { const u1 = new V3(r() - 0.5, r() - 0.5, r() - 0.5).normalize(), u2 = u1.clone().add(new V3(r() - 0.5, r() - 0.5, r() - 0.5).multiplyScalar(1.2)).normalize(); a = u1.multiplyScalar(R * (shape === 'beam' ? 1 : 0.55)); b = u2.multiplyScalar(R * (shape === 'beam' ? 1 : 0.95)); if (shape === 'beam') { a.z = Math.abs(a.z) * L; b.z = a.z + L * 0.15; } }
        const w = (shape === 'funnel' || shape === 'cloud' ? 0.03 : R * 0.04);
        bolts.strike(rng(k * 31 + j * 7), [a.x, a.y, a.z], [b.x, b.y, b.z], mob ? 4 : 5, 0.28, w, 1, on * (0.9 + 0.4 * r()), 1, 1);
      }
    }
    bolts.end();
  }
  return {
    obj,
    update(t, dt, st = {}) {
      if (st.pos) obj.position.copy(st.pos); if (st.quat) obj.quaternion.copy(st.quat);
      FIRST = true; uR.uT.value = t; const s = place(t); drawArcs(t, s);   // 附屬不進池子（每次新建）→ 閃電照舊每格都畫
      const a = s.fadeE; uR.uA.value = a; uI.uA.value = a;
      return t < end;
    },
    dispose() { disposeAll(obj); },
  };
}

// 三角形計數（測試用）
export function countTris(obj) { let n = 0; const seen = new Set(); obj.traverse((o) => { if (o.isMesh && o.geometry && !seen.has(o.geometry)) { seen.add(o.geometry); const g = o.geometry; const c = Math.min(g.index ? g.index.count : g.attributes.position.count, g.drawRange.count); n += (c / 3) * (g.isInstancedBufferGeometry ? g.instanceCount : 1); } }); return n; }
