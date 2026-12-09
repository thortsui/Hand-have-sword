import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
// 元素風暴／雙手砲／終極大招 3D 特效模組：2 號「暗黑符文版」（V0.3.1 fx2，從 classic 改寫）
// 風格：暗色灰燼漩渦＋沿螺旋的細亮光絲（fwidth 固定 1～2 像素）、黑曜刃碎片（切面細亮線＋細縫）、餘燼／灰燼、離地幾公分的浮空符文法陣（不改地面）。
//   大小、原點、生命長度、匯出介面都跟 classic 一樣（漏斗形狀參數也一樣，附屬 createAdjuncts 對得上）。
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
  const { n, seg = 24, seed = 1, curve, frag, uniforms = {}, mob = false, ro = 4, split = false, roFront = 8, minPx = 0 } = o;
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
  float sc=length(modelViewMatrix[0].xyz); if(a<=.001) w=0.; float ww=w*sc;
#ifdef MINPX
  { float px=2.*max(-mv.z,1e-3)/(projectionMatrix[1][1]*720.); float mn=px*MINPX; if(!isOrthographic&&ww>0.&&ww<mn){ a*=ww/mn; ww=mn; } }   // 細光絲：最細也有約 1.5 像素寬（變粗的部分按比例變淡，遠處不會閃爍消失）
#endif
  mv.xyz+=sd*aS.y*ww; gl_Position=projectionMatrix*mv;
  vS=aS.y; vU=s; vI=aI; vR=aR; vA=a; vW=w; vC=col; vP=p; vZ=mv.z; vZc=(modelViewMatrix*vec4(cc,1.)).z; }`;
  const fs = /* glsl */`${NZ}
uniform float uT; uniform float uHalf; ${VAR}
${frag}
void main(){ if(uHalf*(vZ-vZc)<0.||vA<=.001) discard; vec4 c=shade(); if(c.a<.003&&c.r+c.g+c.b<.003) discard; gl_FragColor=c; }`;
  const mk = (h) => smat(vs, fs, Object.assign({}, base, { uHalf: U(h) }), mob, { side: THREE.DoubleSide, defines: Object.assign(defs(mob), { SEG: seg + '.' }, minPx ? { MINPX: minPx.toFixed(2) } : {}) });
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

// ============================================================== 2 號（暗黑符文）共用零件
// 黑曜刃碎片：5 邊不規則刃（20 個三角形）／切面球（80 個三角形）；平面法線＋重心座標（aB，用來畫切面細亮線）
function flatGeoS(tris) {
  const n = tris.length, P = new Float32Array(n * 9), N = new Float32Array(n * 9), B = new Float32Array(n * 9);
  const a = new V3(), b = new V3(), c = new V3(), e1 = new V3(), e2 = new V3(), fc = new V3(), o = new V3();
  tris.forEach((t, i) => {
    a.fromArray(t[0]); b.fromArray(t[1]); c.fromArray(t[2]);
    e1.subVectors(b, a); e2.subVectors(c, a); const nn = e1.cross(e2).normalize();
    fc.addVectors(a, b).add(c).multiplyScalar(1 / 3); o.copy(fc); o.y -= t.cy; if (nn.dot(o) < 0) nn.negate();   // 法線朝外
    [a, b, c].forEach((v, j) => { v.toArray(P, i * 9 + j * 3); nn.toArray(N, i * 9 + j * 3); B[i * 9 + j * 3 + j] = 1; });
  });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(N, 3)); g.setAttribute('aB', new THREE.BufferAttribute(B, 3));
  g.userData.shared = true; return g;
}
const BLADE = (() => {   // 刃：底尖（y=-.16）→ 腰（y≈.35）→ 刀尖（y=1）
  const R = rng(4242), NS = 5, A = [], Bv = [], tris = [];
  for (let k = 0; k < NS; k++) { const a = k / NS * 6.2832 + (R() - 0.5) * 0.5, r = 0.55 * (0.8 + 0.4 * R()); A.push([Math.cos(a) * r, 0, Math.sin(a) * r]); }
  for (let k = 0; k < NS; k++) { const a = (k + 0.5) / NS * 6.2832 + (R() - 0.5) * 0.4, r = 0.8 + 0.4 * R(); Bv.push([Math.cos(a) * r, 0.34 + R() * 0.12, Math.sin(a) * r]); }
  const bot = [0, -0.16, 0], tip = [0.05, 1, -0.03], T = (x, y, z, cy) => { const t = [x, y, z]; t.cy = cy; return t; };
  for (let k = 0; k < NS; k++) { const k1 = (k + 1) % NS; tris.push(T(bot, A[k], A[k1], 0.25), T(A[k], A[k1], Bv[k], 0.2), T(Bv[k], A[k1], Bv[k1], 0.2), T(Bv[k], Bv[k1], tip, 0.2)); }
  return flatGeoS(tris);
})();
const BALL = (() => {   // 切面球（頂點同一點推一樣多，不會裂開）
  const ico = new THREE.IcosahedronGeometry(1, 1), p = ico.attributes.position, tris = [];
  const jit = (x, y, z) => { const h = Math.sin(Math.round(x * 97) * 12.99 + Math.round(y * 97) * 78.23 + Math.round(z * 97) * 37.71) * 43758.5453; return 1 + ((h - Math.floor(h)) - 0.5) * 0.16; };
  for (let i = 0; i < p.count; i += 3) { const t = []; for (let j = 0; j < 3; j++) { const x = p.getX(i + j), y = p.getY(i + j), z = p.getZ(i + j), k = jit(x, y, z); t.push([x * k, y * k, z * k]); } t.cy = 0; tris.push(t); }
  ico.dispose(); return flatGeoS(tris);
})();
// shard GLSL：void shard(float id,vec4 r,float t,out vec3 pos,out vec3 ax,out float L,out float W,out float heat,out vec3 sc)
//   pos＝刃底位置、ax＝刃尖方向、L 長、W 寬（厚＝W×uThin）、heat 細縫亮度（>1 偏白熱）、sc 細縫顏色；L＝0 → 不畫
const SHARD_FS = /* glsl */`${NZ} uniform float uT; uniform vec3 uBody; uniform float uEdge;
varying vec3 vN; varying vec3 vV; varying vec3 vL; varying vec3 vB; varying float vH; varying vec3 vSC;
void main(){ vec3 N=normalize(vN); vec3 V=normalize(-vV); if(dot(N,V)<0.) N=-N;
  vec3 Ld=normalize((viewMatrix*vec4(.35,.85,.4,0.)).xyz);
  float ndl=max(dot(N,Ld),0.), ndv=clamp(dot(N,V),0.,1.); float spec=pow(max(dot(N,normalize(Ld+V)),0.),48.);
  // 黑曜石：很暗的底色＋冷色鏡面反光（切面一面面亮暗分明）
  vec3 col=uBody*(.45+1.1*ndl)+vec3(.62,.66,.75)*spec*.45+vec3(.05,.055,.065)*pow(1.-ndv,2.);
  // 細縫：寬度用 fwidth 固定 1～2 像素（遠近都是細線）；碎片在畫面上很小時不畫縫
  float n1=vn(vL), fw1=max(fwidth(n1),1e-5); float cr=(1.-smoothstep(.2,.95,abs(n1-.5)/fw1))*smoothstep(.3,.08,fw1);
  // 切面邊的細亮線（符文幾何感）
  float e=min(vB.x,min(vB.y,vB.z)); float fw=fwidth(e); float ed=(1.-smoothstep(fw*.5,fw*1.6,e))*smoothstep(.3,.08,fw);
  float h=clamp(vH,0.,1.6); vec3 hot=mix(vSC,vec3(1.,.94,.82),smoothstep(1.,1.5,h)*.6);
  col+=hot*cr*min(h,1.25)*1.15+vSC*ed*.32*min(h,1.)*uEdge+vSC*pow(1.-ndv,3.5)*.14*min(h,1.);
  gl_FragColor=vec4(col,1.); }`;
function shards(parent, o) {
  const { n, seed = 7, shard, uniforms = {}, mob = false, ro = 7, geo = BLADE, body = [0.03, 0.027, 0.03], thin = 0.42, edge = 1 } = o;
  const g = geoOf('sh' + n + '|' + seed + '|' + (geo === BALL ? 'b' : 'a'), () => {   // 效能：同樣（片數、種子、形狀）共用一份幾何
    const g0 = new THREE.InstancedBufferGeometry();
    for (const k of ['position', 'normal', 'aB']) g0.setAttribute(k, geo.getAttribute(k));
    const R = rng(seed), ar = new Float32Array(n * 4), id = new Float32Array(n);
    for (let i = 0; i < n; i++) { ar.set([R(), R(), R(), R()], i * 4); id[i] = i; }
    g0.setAttribute('iR', new THREE.InstancedBufferAttribute(ar, 4)); g0.setAttribute('iI', new THREE.InstancedBufferAttribute(id, 1));
    g0.instanceCount = n; return g0;
  });
  const base = Object.assign({ uT: U(0), uBody: U(new V3(...body)), uThin: U(thin), uEdge: U(edge) }, uniforms);
  const vs = /* glsl */`${NZV}
uniform float uT; uniform float uThin; attribute vec4 iR; attribute float iI; attribute vec3 aB;
varying vec3 vN; varying vec3 vV; varying vec3 vL; varying vec3 vB; varying float vH; varying vec3 vSC;
${shard}
void main(){ vec3 c,ax,sc; float L,W,heat; shard(iI,iR,uT,c,ax,L,W,heat,sc);
  ax=normalize(ax+vec3(1e-5)); vec3 r0=abs(ax.y)<.95?vec3(0.,1.,0.):vec3(1.,0.,0.); vec3 b1=normalize(cross(ax,r0)), b2=cross(ax,b1);
  float roll=iR.w*6.2832+uT*(.4+iR.y*.8); float cr=cos(roll), sr=sin(roll); vec3 e1=b1*cr+b2*sr, e2=-b1*sr+b2*cr;
  float Wt=W*uThin; vec3 lp=c+ax*position.y*L+e1*position.x*W+e2*position.z*Wt;
  vec3 nl=ax*normal.y/max(L,1e-4)+e1*normal.x/max(W,1e-4)+e2*normal.z/max(Wt,1e-4);
  vec4 mv=modelViewMatrix*vec4(lp,1.); vN=normalize(normalMatrix*nl); vV=mv.xyz; vB=aB; vH=heat; vSC=sc;
  vL=vec3(position.x*W,position.y*L,position.z*Wt)*14.+iR.xyz*13.;
  gl_Position=(L<1e-3||W<1e-4)?vec4(2.,2.,2.,1.):projectionMatrix*mv; }`;
  const m = smat(vs, SHARD_FS, base, mob, { depthWrite: true, depthTest: true, side: THREE.DoubleSide });
  const meshes = [addMesh(parent, g, m, ro)]; if (REFS) REFS.push(meshes);
  return { u: base, meshes, geo: g, tris: n * (geo === BALL ? 80 : 20) };
}

// 符文法陣（離地幾公分的浮空特效物件，不改地面）：外雙環＋符文字帶、反轉的刻度環、星形（uStar 個角、隔 uSkip 連線）、內雙環
//   pre＋ctr：中心位置的 GLSL（龍捲用漏斗底的位置）；uNrm＝法陣朝向；uRev＝掃描式畫出（0..1）、uRA＝不透明度、uGlow＝脈動亮度
const DISCG = new THREE.PlaneGeometry(2, 2); DISCG.userData.shared = true;
const RUNE_FS = /* glsl */`uniform float uT,uRA,uRev,uSpin,uStar,uSkip,uNR,uGlow,uSeed; uniform vec3 uRC,uRC2; varying vec2 vP;
float hh(float x){ return fract(sin(x*12.9898+uSeed)*43758.5453); }
float segD(vec2 p,vec2 a,vec2 b){ vec2 pa=p-a,ba=b-a; float h=clamp(dot(pa,ba)/dot(ba,ba),0.,1.); return length(pa-ba*h); }
vec2 rot2(vec2 v,float a){ float c=cos(a),s=sin(a); return vec2(c*v.x-s*v.y,s*v.x+c*v.y); }
void main(){ if(uRA<=.002) discard; float r=length(vP); if(r>1.) discard; float px=max(fwidth(r),1e-5);
  #define LN(d,w) (1.-smoothstep(w,w+px*1.5,d))
  vec2 p=rot2(vP,uT*uSpin), p2=rot2(vP,-uT*uSpin*1.7);
  float f=fract(atan(p.y,p.x)/6.2831853+.5), f2=fract(atan(p2.y,p2.x)/6.2831853+.5);
  float I=LN(abs(r-.97),.006); I=max(I,LN(abs(r-.885),.0032)*.85);
  if(r>.885&&r<.97){   // 符文字：每格 2～4 筆
    float cu=f*uNR, id=floor(cu), u=fract(cu)-.5, cw=6.2831853*.9275/uNR; vec2 g=vec2(u*cw,r-.9275)/.034;
    float a1=hh(id),a2=hh(id+7.1),a3=hh(id+13.7); float d=segD(g,vec2(0.,-.42),vec2(0.,.42));
    d=min(d,a1>.5?segD(g,vec2(-.28,.36),vec2(.28,-.06)):segD(g,vec2(-.28,-.36),vec2(.28,.06)));
    if(a2>.45) d=min(d,segD(g,vec2(0.,.14),vec2(.3,.36))); if(a3>.55) d=min(d,segD(g,vec2(-.3,-.12),vec2(0.,-.34))); if(a3<.25) d=min(d,segD(g,vec2(-.22,0.),vec2(.22,0.)));
    I=max(I,LN(d*.034,.0024)*(.75+.25*sin(uT*4.+id*2.3))); }
  I=max(I,LN(abs(r-.64),.0036)*.8); I=max(I,LN(abs(r-.58),.0022)*.6);
  if(r>.58&&r<.64){ float tk=abs(fract(f2*48.)-.5)*6.2831853*.61/48.; I=max(I,LN(tk,.0022)*.6); }
  if(uStar>2.5){ float dm=1e3; for(int k=0;k<9;k++){ if(float(k)>=uStar) break; float a0=float(k)*6.2831853/uStar, b0=(float(k)+uSkip)*6.2831853/uStar;
    dm=min(dm,segD(p,vec2(cos(a0),sin(a0))*.885,vec2(cos(b0),sin(b0))*.885)); } I=max(I,LN(dm,.0032)*.75); }
  I=max(I,LN(abs(r-.3),.0036)*.8); I=max(I,LN(abs(r-.245),.0022)*.55);
  float rev=uRev>=1.?1.:smoothstep(uRev,uRev-.06,f)*smoothstep(0.,.03,uRev); I*=rev;
  vec3 col=mix(uRC,uRC2,I*I*.7)*I*(.8+uGlow*.6); float gl=exp(-r*r*3.5)*uGlow*.1*rev;
  gl_FragColor=vec4((col+uRC*gl)*uRA,I*.82*uRA); }`;
function runeDisc(parent, o) {
  const { mob = false, ro = 1, pre = '', ctr = 'uCtr', uniforms = {}, rad = 1, nrm = [0, 1, 0], col = [1, 0.45, 0.1], col2 = [1, 0.85, 0.55], star = 7, skip = 3, nr = 28, seed = 1, spin = 0.25 } = o;
  const base = Object.assign({ uT: U(0), uCtr: U(new V3()), uNrm: U(new V3(...nrm)), uRad: U(rad), uRC: U(new V3(...col)), uRC2: U(new V3(...col2)), uRA: U(1), uRev: U(1),
    uSpin: U(spin), uStar: U(star), uSkip: U(skip), uNR: U(nr), uGlow: U(0), uSeed: U(seed) }, uniforms);
  const vs = /* glsl */`uniform float uT; uniform vec3 uCtr; uniform vec3 uNrm; uniform float uRad; ${pre} varying vec2 vP;
vec3 pA(vec3 u){ vec3 k=abs(u.y)<.9?vec3(0.,1.,0.):vec3(1.,0.,0.); return normalize(cross(k,u)); }
void main(){ vec3 n=normalize(uNrm); vec3 a=pA(n), b=cross(n,a); vP=position.xy; vec3 c=${ctr};
  gl_Position=projectionMatrix*modelViewMatrix*vec4(c+(a*position.x+b*position.y)*uRad,1.); }`;
  const m = smat(vs, RUNE_FS, base, mob, { side: THREE.DoubleSide });
  const meshes = [addMesh(parent, DISCG, m, ro)]; if (REFS) REFS.push(meshes);
  return { u: base, meshes, geo: DISCG, tris: 2 };
}
// 灰燼：硬邊的小黑片（亮背景上是清楚的黑點）
const P_ASH = /* glsl */`vec4 shadeP(){ vec2 q=abs(vUv); float d=max(q.x*.8+q.y*.45,q.y*1.05); float m=1.-smoothstep(.6,.78,d); return vec4(vC*m*vA,m*vA*.92); }`;
// 細光絲（帶子）：中間一條亮芯、兩側一點暗描邊（亮背景讀得出來）；T1、T2＝顏色（GLSL vec3 字串）
const LINE = (t1, t2, k = '1.') => /* glsl */`vec4 shade(){ float x=abs(vS); float core=1.-smoothstep(.2,.62,x); float ink=smoothstep(.45,.7,x)*(1.-smoothstep(.85,1.,x));
  float br=.6+.6*smoothstep(.3,.7,vn(vec3(vU*6.-uT*3.,vI*3.7,0.)));
  vec3 c=mix(vec3(${t1}),vec3(${t2}),core*core)*core*br*${k}; return vec4(c*vA,clamp(core*br*.85+ink*.25,0.,1.)*vA); }`;

// ============================================================== 1. 火龍捲（暗黑符文：黑灰燼漩渦＋細火絲＋黑曜刃盤旋＋餘燼／灰燼＋底部符文法陣）
// 漏斗殼：暗色灰燼（亮背景上是清楚的黑色剪影）＋沿螺旋的細亮光絲（fwidth 固定 1～2 像素）
const DARK_SHELL = (c) => /* glsl */`uniform float uHot;
void main(){ float y=vY; float v0=fvis(y)*smoothstep(0.,.06,y); if(v0<=0.) discard;
  float fr=abs(dot(normalize(vN),vV)); float u=vAng-y*uTw+uT*uSp;
  vec3 q=vec3(cos(u)*1.3,y*2.4-uT*.5,sin(u)*1.3);
  float f=fbm(q*1.2+vec3(0.,-uT*.3,0.)); float top=y+(f-.5)*.4; if(top>=1.) discard;
  float w=wisps(q*1.7+vec3(2.,-uT*.6,0.),uT);
  float th=mix(2.2,1.,fr); float dens=((f-.4)*2.4+w*.9+uHot*.3)*th;
  float vis=v0*smoothstep(1.,.72,top);
  float sc=u*${c.K}/6.2832+(f-.5)*1.6+uHot*.5; float fw=fwidth(sc); float ds=abs(fract(sc)-.5);
  float ln=fw>.35?0.:(1.-smoothstep(.5,1.6,ds/max(fw,1e-4)))*smoothstep(.42,.62,vn(vec3(sc*.8,y*5.-uT*1.5,uHot*3.)));
  vec3 c=mix(vec3(${c.lo}),vec3(${c.hi}),clamp(f*.8+w*.5,0.,1.))*(.75+.35*fr)${c.glow ? `+vec3(${c.glow})*(pow(1.-y,2.)*.3+w*.22)*(.35+uHot)` : ''};
  float al=smoothstep(.05,.45,dens*.5)*${c.amax}*vis*(uFront>.5?1.:.8)*(1.-uHot*${c.hotA || '.45'});
  vec3 lc=mix(vec3(${c.t1}),vec3(${c.t2}),smoothstep(.3,1.,w))*ln*vis*${c.tb || '1.'};
  gl_FragColor=vec4(c*al+lc,max(al,ln*vis*.8)); }`;
// 漏斗壁上盤旋的刃：sz 長度、wk 寬/長、heat、sc 縫色（GLSL 字串）
const FUN_SHARD = (sz, wk, heat, sc) => /* glsl */`${FUN}
void shard(float id,vec4 r,float t,out vec3 pos,out vec3 ax,out float L,out float W,out float heat,out vec3 sc){
  float y=fract(r.z+t*(.05+.06*r.y)); float th=r.w*6.2832-t*(2.3+1.4*r.x)+y*5.;
  float rr=frad(y)*(1.02+.5*r.x); vec3 rd=vec3(cos(th),0.,sin(th)), tg=vec3(-sin(th),0.,cos(th));
  pos=fax(y)+rd*rr; ax=normalize(-tg+vec3(0.,.35+.3*r.y,0.)-rd*.1);
  float k=smoothstep(0.,.1,y)*smoothstep(1.,.85,y)*fvis(y);
  L=${sz}*(.55+.9*r.y*r.y)*(.6+.8*frad(y))*k; W=L*(${wk}); heat=${heat}; sc=vec3(${sc}); }`;
// 漏斗上的細光絲（帶子）
const FUN_THREAD = /* glsl */`${FUN}
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float ph=fract(uT*(.16+.12*r.y)+r.x); float L=.35+.4*r.z; float y=-.1+ph*1.2+(s-.5)*L*.5; float yc=clamp(y,0.,1.);
  float th=r.w*6.2832-uT*(2.6+1.2*r.y)-s*L*4.+y*2.; float rr=frad(yc)*(.95+.35*r.z);
  vec3 c=fax(yc); gC=c; w=(.006+.009*r.y)*(.6+.9*frad(yc));
  a=sin(3.1416*s)*smoothstep(0.,.12,ph)*smoothstep(1.,.8,ph)*fvis(yc)*step(0.,y)*smoothstep(1.1,.9,y); col=vec3(0.);
  return c+vec3(cos(th)*rr,(y-yc)*uH,sin(th)*rr); }`;
// 漏斗底的符文法陣：中心跟著漏斗底（會被推著走），高度＝離漏斗底 .12（遊戲裡約離地 2～3 公分）
const FUN_RUNE = { pre: FUN, ctr: 'vec3(fax(0.).x,-uH*.5+.12,fax(0.).z)' };
function stormRune(obj, fu, mob, o) { return runeDisc(obj, Object.assign({ mob, ro: 1, uniforms: fu }, FUN_RUNE, o)); }
function runeFollow(rn, fu, t, k = 1) { const f = fu.uFade.value; rn.u.uRA.value = Math.min(1, f * 1.4) * k; rn.u.uRev.value = clamp01(t / 0.9); }

export function createFireTornado(opts = {}) { return pooled('ft' + (opts.mobile ? 1 : 0), opts, () => buildFireTornado(!!opts.mobile)); }
function buildFireTornado(mob) {
  const obj = new THREE.Group();   // 池化的那一整組（外層 obj 由 pooled 每次新建）
  const fu = Object.assign({ uT: U(0) }, funnelU({ R0: 0.1, R1: 0.52, Rp: 1.2, wob: 0.07 }));   // 漏斗形狀跟 classic 一樣（附屬也用同一組數字）
  const SH = DARK_SHELL({ K: '10.', lo: '.028,.02,.017', hi: '.14,.085,.06', glow: '.95,.28,.04', amax: '.9', t1: '1.,.38,.06', t2: '1.,.8,.45' });
  funnelShell(obj, fu, mob, SH, { rm: 1.0, tw: 5.5, sp: 2.4, roBack: 2, front: false, bulge: 0.35, uniforms: { uHot: U(0) } });
  const core = funnelShell(obj, fu, mob, SH, { rm: 0.5, tw: 6.5, sp: 3.4, back: false, roFront: 4, bulge: 0.25, uniforms: { uHot: U(1) } });
  funnelShell(obj, fu, mob, SH, { rm: 1.0, tw: 5.5, sp: 2.4, back: false, roFront: 6, bulge: 0.35, uniforms: { uHot: U(0) } });
  const blades = shards(obj, { n: mob ? 16 : 34, seed: 211, mob, ro: 5, uniforms: fu, shard: FUN_SHARD('.16', '.26+.12*r.x', '.7+.6*r.x', '1.,.4,.07') });
  const threads = ribbons(obj, { n: mob ? 10 : 18, seg: mob ? 12 : 18, seed: 11, mob, split: true, ro: 3, roFront: 7, uniforms: fu, minPx: 0.7, curve: FUN_THREAD, frag: LINE('1.,.4,.07', '1.,.85,.55', '1.4') });
  const embers = particles(obj, { n: mob ? 50 : 110, seed: 17, mob, ro: 9, stretch: 1.4, uniforms: fu,
    part: /* glsl */`${FUN}
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float ph=fract(t*(.25+.25*r.y)+r.x); float y=r.z*.75+ph*.45; float th=r.w*6.2832-t*(2.+r.y)+y*5.;
  float rr=frad(y)*(1.05+ph*1.3); pos=fax(clamp(y,0.,1.))+vec3(cos(th)*rr,(y-clamp(y,0.,1.))*uH,sin(th)*rr);
  sz=.006+.009*r.y; a=smoothstep(0.,.1,ph)*smoothstep(1.,.6,ph)*fvis(min(y,1.)); col=mix(vec3(1.,.42,.07),vec3(1.,.82,.45),r.y); }`,
    frag: P_SPARK });
  const ash = particles(obj, { n: mob ? 24 : 50, seed: 19, mob, ro: 8, uniforms: fu,
    part: /* glsl */`${FUN}
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float ph=fract(t*(.12+.1*r.y)+r.x); float y=r.z*.6+ph*.6; float th=r.w*6.2832-t*(1.6+.8*r.y)+y*4.;
  float rr=frad(min(y,1.))*(1.2+ph*1.6); pos=fax(min(y,1.))+vec3(cos(th)*rr,max(0.,y-1.)*uH,sin(th)*rr);
  sz=.008+.012*r.w; a=smoothstep(0.,.12,ph)*smoothstep(1.,.7,ph)*fvis(min(y,1.)); col=mix(vec3(.05,.04,.035),vec3(.3,.1,.03),step(.8,r.x)); }`,
    frag: P_ASH });
  const rn = stormRune(obj, fu, mob, { rad: 0.8, col: [1, 0.4, 0.07], col2: [1, 0.82, 0.5], star: 7, skip: 3, nr: 26, seed: 3 });
  const all = [threads, embers, ash, core, blades, rn];
  const drive = stormDriver(obj, fu, all);
  return { root: obj, update(t, dt, st) { const r = drive(t, dt, st); runeFollow(rn, fu, t); rn.u.uGlow.value = 0.25 + 0.15 * Math.sin(t * 5); return r; }, reset: drive.reset };
}

// ============================================================== 2. 雷雲（暗黑符文：炭黑雲＋細白紫閃電＋地上的符文法陣，劈到時法陣亮一下）
export function createThunderCloud(opts = {}) { return pooled('tc' + (opts.mobile ? 1 : 0), opts, () => buildThunderCloud(!!opts.mobile)); }
function buildThunderCloud(mob) {
  const obj = new THREE.Group();   // 池化的那一整組
  const fu = Object.assign({ uT: U(0) }, funnelU({ R0: 0.15, R1: 1.0, Rp: 1 }));
  const NP = mob ? 28 : 46, R = rng(29);
  const P = []; for (let i = 0; i < NP; i++) {
    const a = R() * 6.2832, rr = Math.sqrt(R()) * 1.0, big = R();
    P.push({ a, rr, y: 0.7 + (R() - 0.5) * 0.24 + (1 - rr) * 0.2, rad: (0.2 + 0.2 * big * big) * (1 - rr * 0.15) * (mob ? 1.15 : 1), sp: 0.22 + 0.15 * (1 - rr), ph: R() });
  }
  // 雲團：instanced 球形 impostor，CPU 每次畫前依深度排序（同 classic）；顏色改炭黑、邊緣收得比較俐落
  const g = new THREE.InstancedBufferGeometry(); g.index = QUAD.index ? QUAD.index.clone() : null; g.setAttribute('position', QUAD.getAttribute('position').clone());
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
  vec3 nv=vec3(vUv,sqrt(max(0.,1.-d2))); vec3 nw=normalize((vec4(nv,0.)*viewMatrix).xyz);
  vec3 P=vCtr+nw*vRad; float n=fbm(P*2.3+vec3(uT*.12,-uT*.05,vS*7.));
  float edge=1.-sqrt(d2); if(edge*1.1+(n-.5)+.2<=.02) discard;
  float n2=vn(P*6.5+vec3(0.,uT*.25,vS));
  float m=smoothstep(.02,.12,edge*1.1+(n-.5)*1.35+(n2-.5)*.6); if(m<.005) discard;   // 邊緣收得比較硬（不是一團糊）
  float up=nw.y*.5+.5; float bot=smoothstep(.72,.5,P.y);
  float n3=.5; if(uDt>0.){ n3=vn(P*13.+vec3(vS*3.,0.,uT*.3)); if(uDt<1.) n3=mix(.5,n3,uDt); }
  float ao=.25+.85*smoothstep(.3,.75,n)+.2*n2+.15*n3;
  vec3 c=mix(vec3(.022,.022,.026),vec3(.16,.16,.18),up*.7+n*.3)*ao*(1.-bot*.45);   // 炭黑雲
  c+=vec3(.6,.6,.72)*pow(1.-nv.z,3.)*.12*up*smoothstep(.4,.8,n2+.3);          // 冷色細邊光
  c+=vec3(.1,.05,.2)*(1.-up)*.15;                                             // 雲底一點暗紫
  for(int k=0;k<3;k++){ float I=uFl[k].w; if(I>0.){ float dl=length(P-uFl[k].xyz); c+=vec3(.7,.62,.95)*I*exp(-dl*3.4)*(.25+.9*n)*1.1; } }
  float al=m*min(1.,uFade*1.6)*.97; gl_FragColor=vec4(c*al,al); }`;
  const cm = smat(cvs, cfs, cu, mob);
  const cloud = addMesh(obj, g, cm, 4);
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
  // 雲下繞著轉的細光絲（冷白）
  const winds = ribbons(obj, { n: mob ? 8 : 14, seg: mob ? 16 : 22, seed: 31, mob, ro: 3, uniforms: fu, minPx: 0.6,
    curve: /* glsl */`${FUN}
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float th=r.x*6.2832+uT*(1.4+.6*r.y)+s*(2.+1.5*r.z); float y=.48+.2*r.z-s*(.2+.25*r.w); float rr=(1.05+.3*r.w)*(1.-s*.35);
  w=.004+.006*r.y; a=sin(3.1416*s)*fvis(1.)*.8; col=vec3(0.); return vec3(cos(th)*rr,y,sin(th)*rr); }`,
    frag: LINE('.55,.45,.95', '.92,.9,1.', '1.') });
  // 閃電：細白芯＋收窄的紫光＋深紫描邊
  const bolts = new Bolts(obj, mob ? 1200 : 3000, { ro: 5, core: [1, 0.98, 1], halo: [0.55, 0.4, 1], ink: [0.12, 0.05, 0.3], haloA: 0.45 });
  const impact = particles(obj, { n: 3, seed: 37, mob, ro: 6, uniforms: { uG: U([new THREE.Vector4(), new THREE.Vector4(), new THREE.Vector4()]) },
    part: /* glsl */`uniform vec4 uG[3]; void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  vec4 g=uG[int(id)]; pos=g.xyz; sz=.06; a=g.w*.55; col=vec3(.75,.62,1.); }`, frag: P_GLOW });
  // 地上的符文法陣（雲底下、地面 y=-1.25 往上 3 公分左右）
  const rn = runeDisc(obj, { mob, ro: 1, uniforms: { uT: fu.uT }, rad: 1.15, col: [0.62, 0.48, 1], col2: [0.95, 0.92, 1], star: 8, skip: 3, nr: 32, seed: 5, spin: 0.12 });
  rn.u.uCtr.value.set(0, -1.22, 0);
  const PER = 0.62;
  const drive = stormDriver(obj, fu, [winds, impact, rn]);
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
      let hit = 0;
      for (let j = 0; j < 3; j++) {
        const k = Math.floor((t - j * 0.21) / PER), tl = t - j * 0.21 - k * PER, r = rng(k * 7919 + j * 131 + 5);
        if (k < 0 || t < 0.35 || (j > 0 && r() < 0.35) || (mob && j === 2)) continue;
        const b = flick(tl) * fade; if (b <= 0.01) continue;
        const an = r() * 6.28, rr = 0.15 + 0.5 * r(); const a = [Math.cos(an) * rr, 0.55, Math.sin(an) * rr];
        const e = [a[0] + (r() - 0.5) * 0.9, -1.22, a[2] + (r() - 0.5) * 0.9];
        const rs = rng(k * 31 + j * 7 + Math.floor(t * 20) * (tl > 0.17 ? 1 : 0));
        bolts.strike(rs, a, e, mob ? 5 : 6, 0.22, 0.022, mob ? 2 : 3, b * 1.4, 2, clamp01(tl / 0.05));
        flashes[j].set(a[0], a[1] + 0.12, a[2], b); G[j].set(e[0], e[1], e[2], tl > 0.05 ? b * 0.9 : 0); if (tl > 0.05) hit = Math.max(hit, b);
      }
      const k2 = Math.floor(t / 0.37), tl2 = t - k2 * 0.37, r2 = rng(k2 * 613 + 3); const b2 = (tl2 < 0.06 ? 1 : tl2 < 0.1 ? 0.2 : tl2 < 0.16 ? 0.8 : 0) * fade;
      if (b2 > 0) {
        const an = r2() * 6.28, rr = r2() * 0.8, c = [Math.cos(an) * rr, 0.62 + r2() * 0.15, Math.sin(an) * rr];
        flashes[2].set(c[0], c[1], c[2], b2 * 0.8);
        const an2 = an + 0.8 + r2() * 1.2; bolts.strike(rng(k2 * 17 + Math.floor(t * 25)), c, [Math.cos(an2) * (rr + 0.3), c[1] - 0.1, Math.sin(an2) * (rr + 0.3)], 4, 0.3, 0.009, 2, b2 * 0.7, 1);
      }
      bolts.end();
      rn.u.uRA.value = Math.min(1, fade * 1.4); rn.u.uRev.value = clamp01(t / 0.9); rn.u.uGlow.value = 0.15 + Math.min(1.2, hit * 0.8);
      return alive;
    },
    reset() { drive.reset(); lastCam = null; for (let i = 0; i < NP; i++) perm[i] = i; pw.fill(0); writeInst(); bolts.clear(); },
  };
}

// ============================================================== 3. 沙塵暴 / 4. 龍捲風（共用：暗色氣流漏斗＋細光絲＋硬邊碎片＋底部法陣）
function airFunnel(opts, k) { return pooled('af' + k + (opts.mobile ? 1 : 0), opts, () => buildAirFunnel(!!opts.mobile, k)); }
function buildAirFunnel(mob, k) {
  const obj = new THREE.Group();   // 池化的那一整組
  const sand = k === 'sand';
  const fu = Object.assign({ uT: U(0) }, funnelU(sand ? { R0: 0.16, R1: 0.82, Rp: 1.25, wob: 0.08 } : { R0: 0.08, R1: 0.95, Rp: 1.7, wob: 0.06 }));
  const C = sand
    ? { K: '12.', lo: '.13,.095,.06', hi: '.36,.28,.18', amax: '.9', t1: '.85,.66,.36', t2: '1.,.9,.65', tb: '.45', hotA: '.35' }
    : { K: '8.', lo: '.04,.055,.05', hi: '.2,.27,.25', amax: '.8', t1: '.35,.9,.62', t2: '.8,1.,.9', tb: '1.', hotA: '.4' };
  const SH = DARK_SHELL(C);
  funnelShell(obj, fu, mob, SH, { rm: 1, tw: sand ? 4.5 : 5.5, sp: sand ? 2.8 : 3.4, bulge: 0.12, roBack: 2, roFront: 7, uniforms: { uHot: U(0) } });
  const inner = funnelShell(obj, fu, mob, SH, { rm: 0.55, tw: 6.5, sp: 4.2, bulge: 0.2, back: false, roFront: 4, uniforms: { uHot: U(1) } });
  // 細光絲（沙＝淡金沙流、風＝薄荷綠細絲）
  const fil = ribbons(obj, { n: mob ? 12 : (sand ? 20 : 24), seg: mob ? 14 : 20, seed: sand ? 41 : 43, mob, split: true, ro: 3, roFront: 8, uniforms: fu, minPx: 0.7, curve: FUN_THREAD,
    frag: LINE(C.t1, C.t2, sand ? '.9' : '1.35') });
  // 硬邊碎片（沙＝厚的暗褐石片、風＝薄的黑彎刃）
  const blades = shards(obj, { n: mob ? 12 : (sand ? 28 : 24), seed: sand ? 223 : 227, mob, ro: 5, uniforms: fu,
    body: sand ? [0.1, 0.075, 0.05] : [0.025, 0.032, 0.03], thin: sand ? 0.6 : 0.3,
    shard: sand ? FUN_SHARD('.12', '.4+.2*r.x', '.25+.25*r.x', '.95,.7,.32') : FUN_SHARD('.15', '.2+.08*r.x', '.6+.5*r.x', '.35,1.,.65') });
  // 細沙粒／黑碎屑
  const grains = particles(obj, { n: mob ? 70 : (sand ? 160 : 100), seed: 47, mob, ro: 9, stretch: 0.8, uniforms: fu,
    part: /* glsl */`${FUN}
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float y=fract(r.z+t*(.05+.08*r.y)); float th=r.w*6.2832-t*(3.2+2.*r.x)+y*2.; float rr=frad(y)*(.7+.75*r.x);
  pos=fax(y)+vec3(cos(th)*rr,0.,sin(th)*rr); gC=fax(y); sz=${sand ? '.005+.008*r.y' : '.006+.009*r.y'}; a=smoothstep(0.,.08,y)*smoothstep(1.,.9,y)*fvis(y);
  col=${sand ? 'mix(vec3(.3,.22,.12),vec3(.85,.72,.48),r.y)' : 'mix(vec3(.03,.035,.035),vec3(.12,.14,.13),r.y)'}; }`,
    frag: sand ? P_GRAIN : P_ASH });
  // 底部捲起的塵（壓暗、小一點）
  const dust = particles(obj, { n: mob ? 12 : 24, seed: 59, mob, split: true, ro: 1, roFront: 9, uniforms: fu,
    part: /* glsl */`${FUN}
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float ph=fract(t*(.35+.2*r.y)+r.x); float th=r.w*6.2832-t*2.2-ph*2.; float rr=frad(0.)*.6+ph*(.45+.4*r.z);
  pos=fax(0.)+vec3(cos(th)*rr,.02+ph*(.1+.2*r.y)*(1.-ph*.5),sin(th)*rr); gC=fax(0.); sz=(.06+.06*r.z)*(.5+ph*.9); a=smoothstep(0.,.15,ph)*smoothstep(1.,.45,ph)*${sand ? '.45' : '.35'}*fvis(0.);
  col=${sand ? 'vec3(.5,.4,.27)' : 'vec3(.16,.19,.18)'}; }`,
    frag: P_PUFF });
  const rn = stormRune(obj, fu, mob, sand ? { rad: 1.0, col: [0.9, 0.68, 0.32], col2: [1, 0.9, 0.62], star: 6, skip: 2, nr: 30, seed: 7 } : { rad: 1.05, col: [0.35, 0.92, 0.62], col2: [0.82, 1, 0.9], star: 5, skip: 2, nr: 24, seed: 9 });
  const all = [inner, fil, grains, blades, dust, rn];
  const drive = stormDriver(obj, fu, all);
  return { root: obj, update(t, dt, st) { const r = drive(t, dt, st); runeFollow(rn, fu, t, sand ? 0.7 : 1); rn.u.uGlow.value = 0.2 + 0.1 * Math.sin(t * 4); return r; }, reset: drive.reset };
}
export function createSandstorm(opts = {}) { return airFunnel(opts, 'sand'); }
export function createTornado(opts = {}) { return airFunnel(opts, 'wind'); }

// ============================================================== 5. 引爆（暗黑符文：黑曜刃炸開＋細亮放射光絲＋擴散的符文環＋火星／灰燼）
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
    { a: '1.,.4,.07', b: '1.,.85,.5', body: [0.03, 0.027, 0.03], ash: 'vec3(.05,.04,.035)' },
    { a: '.62,.45,1.', b: '.95,.92,1.', body: [0.03, 0.028, 0.04], ash: 'vec3(.04,.035,.06)' },
    { a: '.95,.72,.36', b: '1.,.92,.7', body: [0.1, 0.075, 0.05], ash: 'vec3(.2,.15,.09)' },
    { a: '.38,.95,.65', b: '.85,1.,.93', body: [0.025, 0.032, 0.03], ash: 'vec3(.03,.04,.038)' },
  ][K];
  const bu = { uT: U(0), uP: U(0), uR: U(0) };
  const ZK = ['.9', '.9', '.55', '.4'][K], GR = ['1.2', '1.', '1.8', '.3'][K];
  // 黑曜刃：前 6 片是從中心刺出的大尖刺（刺出後碎掉），其餘往外飛、翻滾、受重力
  const blades = shards(obj, { n: mob ? 16 : 32, seed: 233 + K, mob, ro: 6, uniforms: bu, body: PAL.body, thin: K === 2 ? 0.6 : 0.4,
    shard: /* glsl */`uniform float uP;
void shard(float id,vec4 r,float t,out vec3 pos,out vec3 ax,out float L,out float W,out float heat,out vec3 sc){
  float z=(r.x*2.-1.)*${ZK}; float an=r.y*6.2832; float q=sqrt(max(0.,1.-z*z)); vec3 d=vec3(cos(an)*q,z,sin(an)*q);
  float tt=max(0.,t-.03*r.w); float big=step(id,5.5);
  float sp=big>.5?.6+.5*r.z:1.4+2.2*r.z; float k=big>.5?5.:2.6;
  pos=d*(.06+sp*(1.-exp(-tt*k))/k*1.5)+vec3(0.,-tt*tt*${GR}*(1.-big),0.);
  ${K === 3 ? 'pos=rotAx(pos,vec3(0.,1.,0.),-tt*2.2);' : ''}
  ax=big>.5?d:rotAx(d,normalize(r.zwx-.5+.01),tt*(4.+7.*r.w));
  float g=1.-exp(-tt*28.); float life=1.-smoothstep(big>.5?.3:.45,big>.5?.6:.95,uP+r.w*.1);
  L=(big>.5?.42+.3*r.w:.07+.11*r.w)*g*life*step(.001,t); W=L*(big>.5?.2:.34); heat=(big>.5?1.35:1.05)*(1.-uP*.5); sc=vec3(${PAL.a}); }` });
  // 往外放射的細亮光絲（頭亮、尾細）
  const radial = ribbons(obj, { n: mob ? 14 : (K === 3 ? 30 : 24), seg: mob ? 10 : 14, seed: 61 + K, mob, split: true, ro: 3, roFront: 8, uniforms: bu, minPx: 0.7,
    curve: /* glsl */`uniform float uP; uniform float uR;
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float z=(r.x*2.-1.)*${ZK}; float an=r.y*6.2832; float q=sqrt(1.-z*z); vec3 d=vec3(cos(an)*q,z,sin(an)*q);
  float head=uR*(1.05+.45*r.z); float L=(.3+.35*r.w)*uR*${K === 3 ? '1.5' : '1.'}; float rr=max(0.,head-L*(1.-s));
  ${K === 3 ? 'd=rotAx(d,vec3(0.,1.,0.),-(1.-s)*2.-uP*1.5); rr*=1.1;' : ''}
  w=(.008+.01*r.z)*pow(sin(3.1416*(.12+.86*s)),.6)*(.5+.5*uR); a=pow(s,1.3)*smoothstep(1.,.88,s)*smoothstep(.85,.3,uP)*smoothstep(0.,.03,uP); col=vec3(0.); return d*rr; }`,
    frag: LINE(PAL.a, PAL.b, '1.5') });
  const sparks = particles(obj, { n: mob ? 60 : 130, seed: 67 + K, mob, ro: 9, stretch: 1.2, uniforms: bu,
    part: /* glsl */`uniform float uP;
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float z=r.x*2.-1.; float an=r.y*6.2832; float q=sqrt(1.-z*z); vec3 d=vec3(cos(an)*q,z,sin(an)*q);
  float sp=1.6+2.6*r.z; float tt=max(0.,t-.02*r.w); float dist=sp*(1.-exp(-tt*2.6))/2.6*1.6;
  pos=d*dist+vec3(0.,${K === 2 ? '-tt*tt*1.4' : K === 0 ? 'tt*tt*.4' : '0.'},0.);
  sz=.006+.009*r.w; a=smoothstep(1.,.35,uP+r.w*.15)*step(.001,t); col=mix(vec3(${PAL.a}),vec3(${PAL.b}),r.w); }`,
    frag: K === 2 ? P_GRAIN : P_SPARK });
  const ash = particles(obj, { n: mob ? 20 : 40, seed: 79 + K, mob, ro: 7, uniforms: bu,
    part: /* glsl */`uniform float uP; uniform float uR; void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float z=r.x*1.5-.5; float an=r.y*6.2832; float q=sqrt(max(0.,1.-z*z)); vec3 d=vec3(cos(an)*q,z,sin(an)*q);
  pos=d*uR*(.45+.6*r.z)+vec3(0.,t*.2-t*t*.15,0.); sz=.012+.02*r.w; a=smoothstep(.02,.12,uP)*smoothstep(1.,.6,uP+r.z*.2); col=${PAL.ash}; }`, frag: P_ASH });
  const flash = particles(obj, { n: 1, seed: 73, mob, ro: 10, uniforms: bu,
    part: /* glsl */`uniform float uP; void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  pos=vec3(0.); sz=.3+t*1.2; a=exp(-t*12.)*.7; col=vec3(${PAL.b}); }`, frag: P_GLOW });
  // 擴散的符文環（水平、跟著衝擊半徑變大）
  const rn = runeDisc(obj, { mob, ro: 2, uniforms: { uT: bu.uT }, rad: 1, col: PAL.a.split(',').map(Number), col2: PAL.b.split(',').map(Number), star: [7, 6, 6, 5][K], skip: [3, 2, 2, 2][K], nr: 26, seed: 11 + K, spin: 0.6 });
  let bolts = null;
  if (K === 1) bolts = new Bolts(obj, mob ? 800 : 1800, { ro: 9, core: [1, 0.98, 1], halo: [0.6, 0.4, 1], ink: [0.12, 0.05, 0.3], haloA: 0.5 });
  const all = [blades, radial, sparks, ash, flash, rn];
  return {
    root: obj,
    update(t, dt) {
      const p = clamp01(t / D); bu.uT.value = t; bu.uP.value = p; bu.uR.value = 0.3 + 1.7 * (1 - Math.pow(1 - p, 3));
      for (const s of all) s.u.uT.value = t;
      const on = p < 1 || FIRST;
      for (const m of radial.meshes) m.visible = on && (p > 0 || FIRST); sparks.meshes[0].visible = on && (t >= 0.001 || FIRST); blades.meshes[0].visible = on;
      ash.meshes[0].visible = on && (p > 0.02 || FIRST); flash.meshes[0].visible = Math.exp(-t * 12) * 0.7 > 0.001 || FIRST;
      rn.u.uRad.value = 0.35 + 1.15 * (1 - Math.pow(1 - p, 2.2)); rn.u.uRA.value = sstep(0, 0.04, t) * (1 - sstep(0.35, 0.85, p)); rn.u.uRev.value = 1; rn.u.uGlow.value = 0.6 * (1 - p);
      rn.meshes[0].visible = rn.u.uRA.value > 0.002 || FIRST;
      if (bolts) {
        bolts.begin(); const b = clamp01(1 - p * 1.4) * (0.7 + 0.5 * Math.sin(t * 60)); const r0 = rng(Math.floor(t * 18) + 9);
        const n = mob ? 6 : 10; const R1 = bu.uR.value * 1.15;
        for (let i = 0; i < n && b > 0.02; i++) {
          const z = rng(i * 13 + 1)() * 1.6 - 0.8, an = i / n * 6.2832 + 0.3 * r0(), q = Math.sqrt(1 - z * z);
          bolts.strike(r0, [0, 0, 0], [Math.cos(an) * q * R1, z * R1, Math.sin(an) * q * R1], mob ? 4 : 5, 0.26, 0.011, 1, b * 1.2, 1, clamp01(t / 0.08));
        }
        bolts.end();
      }
      return t < D + 0.05;
    },
    reset() { if (bolts) bolts.clear(); },
  };
}

// ============================================================== 6. 雙手砲光束（暗黑符文：細白熱芯＋兩元素細光絲纏繞＋垂直於光束的符文法陣＋沿光束飛的黑曜刃）
export function createCannonBeam(a = 0, b = 2, opts = {}) {
  if (typeof a === 'object') { opts = a; a = opts.a ?? 0; b = opts.b ?? 2; }
  return pooled('cb' + a + '_' + b + (opts.mobile ? 'm' : ''), opts, () => buildCannonBeam(a, b, !!opts.mobile));
}
function buildCannonBeam(a, b, mob) {
  const obj = new THREE.Group();   // 池化的那一整組
  let LEN = 6, DUR = 3;   // 每次施放由 reset(opts) 設定
  const pivot = new THREE.Group(); obj.add(pivot);   // 本地 +Z＝光束方向
  const bu = Object.assign({ uT: U(0), uLen: U(0), uA: U(0), uW: U(1), uEa: U(a), uEb: U(b) }, elU());
  const cg = geoOf('cb' + (mob ? 1 : 0), () => { const g0 = new THREE.CylinderGeometry(1, 1, 1, mob ? 10 : 14, mob ? 14 : 20, true); g0.rotateX(Math.PI / 2); g0.translate(0, 0, 0.5); return g0; });
  const CVS = /* glsl */`${NZV} uniform float uT; uniform float uLen; uniform float uW; varying vec3 vO; varying vec3 vN; varying vec3 vV; varying float vZ;
void main(){ float z=position.z*uLen; float r=.14*uW*(.55+.45*smoothstep(0.,.5,z))*(1.+.08*sin(z*6.-uT*30.));
  vec3 p=vec3(position.xy*r,z); vec4 mv=modelViewMatrix*vec4(p,1.); vN=normalize(normalMatrix*vec3(position.xy,0.)); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz);
  vO=vec3(position.xy,z); vZ=position.z; gl_Position=projectionMatrix*mv; }`;
  // 芯：正中白熱、往外轉成元素色，邊緣一圈元素暗色（亮背景讀得出來），沿光束流動的細紋
  const CFS = /* glsl */`${NZ} uniform float uT; uniform float uA; uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform vec3 uEd[5]; uniform int uEa; uniform int uEb; varying vec3 vO; varying vec3 vN; varying vec3 vV; varying float vZ;
void main(){ float fr=abs(dot(normalize(vN),vV)); float an=atan(vO.y,vO.x);
  float st=pow(rid(vn(vec3(cos(an)*3.,sin(an)*3.,vO.z*1.5-uT*14.))),6.);
  float side=smoothstep(-.4,.4,sin(an+vO.z*5.-uT*12.)); vec3 ec=mix(uE1[uEa],uE1[uEb],side);
  float core=smoothstep(.25,.85,fr); vec3 c=mix(ec*.85,vec3(1.,.98,.93),core)*(1.+st*.4);
  float end=smoothstep(1.,.96,vZ); float al=(.3+.7*pow(fr,1.1))*uA*end;
  vec3 dk=mix(uEd[uEa],uEd[uEb],side); float rim=smoothstep(.45,.08,fr);
  vec3 cc=mix(c*al*1.2,dk*.5*al,rim); al=min(1.,al+rim*.35*uA*end); gl_FragColor=vec4(cc,al); }`;
  addMesh(pivot, cg, smat(CVS, CFS, bu, mob, { side: THREE.FrontSide }), 5);
  // 兩種元素的細光絲螺旋纏繞往前流
  const NS = mob ? 3 : 4;
  const strands = ribbons(pivot, { n: NS * 2, seg: mob ? 40 : 64, seed: 83, mob, split: true, ro: 3, roFront: 7, uniforms: bu, minPx: 0.6,
    curve: /* glsl */`uniform float uLen; uniform float uA; uniform float uW;
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float el=floor(id/${NS}.); float k=mod(id,${NS}.); float z=s*uLen;
  float R=.3*uW*(.3+.7*smoothstep(0.,1.2,z))*(k<.5?1.:(.8+.8*r.z))*(1.+.12*sin(z*3.+uT*5.+r.x*6.));
  float th=el*3.1416+(k<.5?0.:(r.x-.5)*1.6)-uT*7.+z*2.1;
  gC=vec3(0.,0.,z); w=(k<.5?.026:.01+.008*r.w)*uW*(.4+.6*smoothstep(0.,.8,z));
  a=uA*smoothstep(1.,.95,s)*smoothstep(0.,.03,s); col=vec3(el,k,0.); return vec3(cos(th)*R,sin(th)*R,z); }`,
    frag: /* glsl */`uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform vec3 uEd[5]; uniform int uEa; uniform int uEb; uniform float uLen;
vec4 shade(){ int e=vC.x<.5?uEa:uEb; float x=abs(vS); float core=1.-smoothstep(.15,.55,x); float ink=smoothstep(.35,.6,x)*(1.-smoothstep(.8,1.,x));
  float br=.55+.7*pow(rid(vn(vec3(vU*uLen*1.5-uT*12.,vI*2.3,0.))),3.);
  vec3 c=mix(uE1[e],uE2[e],core*core*.7)*core*br*1.3+uEd[e]*ink*.4; return vec4(c*vA,clamp(core*br*.9+ink*.4,0.,1.)*vA); }` });
  // 沿光束往前飛的黑曜刃（縫是兩種元素色）
  const blades = shards(pivot, { n: mob ? 10 : 22, seed: 239, mob, ro: 6, uniforms: bu,
    shard: /* glsl */`uniform float uLen; uniform float uA; uniform float uW; uniform vec3 uE1[5]; uniform int uEa; uniform int uEb;
void shard(float id,vec4 r,float t,out vec3 pos,out vec3 ax,out float L,out float W,out float heat,out vec3 sc){
  float ph=fract(t*(.42+.3*r.y)+r.x); float z=ph*6.; float th=r.z*6.2832-t*3.+z*1.6; float R=(.24+.36*r.w)*uW*smoothstep(0.,1.,z);
  pos=vec3(cos(th)*R,sin(th)*R,z); ax=normalize(vec3(-sin(th)*.2,cos(th)*.2,1.));
  L=(.07+.08*r.y)*uW*uA*step(z,uLen)*smoothstep(0.,.08,ph)*smoothstep(1.,.85,z/6.); W=L*.28; heat=1.15; sc=r.y<.5?uE1[uEa]:uE1[uEb]; }` });
  const bits = particles(pivot, { n: mob ? 60 : 140, seed: 89, mob, ro: 8, stretch: 0.9, uniforms: bu,
    part: /* glsl */`uniform float uLen; uniform float uA; uniform float uW; uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform int uEa; uniform int uEb;
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float ph=fract(t*(.5+.4*r.y)+r.x); float z=ph*6.; float th=r.z*6.2832-t*4.+z*2.; float R=(.2+.5*r.w)*uW*smoothstep(0.,1.,z);
  pos=vec3(cos(th)*R,sin(th)*R,z); sz=.007+.01*r.y; a=uA*step(z,uLen)*smoothstep(0.,.1,ph)*smoothstep(1.,.85,z/6.);
  int e=r.y<.5?uEa:uEb; col=mix(uE1[e],uE2[e],r.w); }`, frag: P_SPARK });
  const glows = particles(pivot, { n: 2, seed: 101, mob, ro: 10, uniforms: bu,
    part: /* glsl */`uniform float uLen; uniform float uA; uniform float uW;
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float pul=1.+.12*sin(t*40.+id); if(id<.5){ pos=vec3(0.,0.,.05); sz=.13*uW*pul; a=uA*.7; col=vec3(1.); }
  else { pos=vec3(0.,0.,uLen); sz=.14*uW*pul; a=uA*smoothstep(5.,6.,uLen)*.7; col=vec3(1.); } }`, frag: P_GLOW });
  const impact = particles(pivot, { n: mob ? 40 : 90, seed: 103, mob, ro: 9, stretch: 1, uniforms: bu,
    part: /* glsl */`uniform float uLen; uniform float uA; uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform int uEa; uniform int uEb;
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float ph=fract(t*(1.6+r.y)+r.x); float an=r.z*6.2832; float sp=(.6+r.w)*1.6; vec3 d=normalize(vec3(cos(an)*1.3,sin(an)*1.3,-(.2+r.y*.9)));
  pos=vec3(0.,0.,uLen)+d*ph*sp; sz=.008+.01*r.w; a=uA*smoothstep(5.,6.,uLen)*(1.-ph); int e=r.x<.5?uEa:uEb; col=mix(uE1[e],uE2[e],.5); }`, frag: P_SPARK });
  // 符文法陣：起點一個（面向前方、慢轉），另一個沿光束往前推進、慢慢縮小
  const ca = EL[a], cb = EL[b];
  const rA = runeDisc(pivot, { mob, ro: 4, uniforms: { uT: bu.uT }, nrm: [0, 0, 1], rad: 0.6, col: ca.c1, col2: ca.c2, star: 6, skip: 2, nr: 24, seed: 13, spin: 0.9 });
  const rB = runeDisc(pivot, { mob, ro: 4, uniforms: { uT: bu.uT }, nrm: [0, 0, 1], rad: 0.45, col: cb.c1, col2: cb.c2, star: 5, skip: 2, nr: 20, seed: 17, spin: -1.3 });
  const bolts = (a === 2 || b === 2) ? new Bolts(pivot, mob ? 700 : 1500, { ro: 8, core: [1, 0.98, 1], halo: [0.6, 0.4, 1], ink: [0.12, 0.05, 0.3], haloA: 0.45 }) : null;
  const all = [strands, blades, bits, glows, impact, rA, rB];
  const _z = new V3(0, 0, 1), _d = new V3(0, 0, 1);
  const SEG = 18, JL = mob ? 2 : 3, pts = new Float64Array((SEG + 1) * 3), BP = new Float64Array((SEG * (1 << JL) + 1) * 3);
  return {
    root: obj,
    reset(opts) { LEN = opts.length ?? 6; DUR = opts.duration ?? 3; pivot.quaternion.identity(); if (bolts) bolts.clear(); },
    update(t, dt, st = {}) {
      if (st.dir) { _d.copy(st.dir).normalize(); pivot.quaternion.setFromUnitVectors(_z, _d); }
      if (st.pos) obj.parent.position.copy(st.pos);
      const len = LEN * sstep(0, 0.28, t);
      const A = sstep(0, 0.12, t) * (1 - sstep(DUR - 0.3, DUR, t));
      const W = (0.6 + 0.4 * sstep(0, 0.3, t)) * (1 - 0.7 * sstep(DUR - 0.3, DUR, t));
      bu.uT.value = t; bu.uLen.value = len; bu.uA.value = A; bu.uW.value = W;
      for (const s of all) s.u.uT.value = t;
      pivot.visible = A > 0 || FIRST; impact.meshes[0].visible = len > 5 || FIRST;
      rA.u.uCtr.value.set(0, 0, 0.04); rA.u.uRad.value = 0.5 * W * (0.7 + 0.3 * sstep(0, 0.25, t)); rA.u.uRA.value = A; rA.u.uRev.value = sstep(0, 0.3, t); rA.u.uGlow.value = 0.35 + 0.15 * Math.sin(t * 9);
      const ph = (t * 0.55) % 1, zb = 0.3 + ph * Math.max(0, len - 0.6);
      rB.u.uCtr.value.set(0, 0, zb); rB.u.uRad.value = (0.5 - 0.22 * ph) * W; rB.u.uRA.value = A * sstep(0, 0.12, ph) * (1 - sstep(0.75, 1, ph)) * sstep(0.2, 0.4, t); rB.u.uRev.value = 1; rB.u.uGlow.value = 0.3;
      if (bolts) {
        bolts.begin(); const r0 = rng(Math.floor(t * 22) * 3 + 1); const nb = mob ? 2 : 3;
        for (let i = 0; i < nb && A > 0.02; i++) {
          const ph0 = (a === 2 ? 0 : Math.PI) + i * 2.1;
          for (let k = 0; k <= SEG; k++) { const z = k / SEG * len, th = ph0 - t * 7 + z * 2.1 + (r0() - 0.5) * 0.7, R = (0.32 + 0.16 * r0()) * W * (0.3 + 0.7 * sstep(0, 1.2, z)); pts[k * 3] = Math.cos(th) * R; pts[k * 3 + 1] = Math.sin(th) * R; pts[k * 3 + 2] = z; }
          let n = 0; for (let k = 0; k < SEG; k++) { const o = k * 3, s = jagS(0, r0, pts[o], pts[o + 1], pts[o + 2], pts[o + 3], pts[o + 4], pts[o + 5], JL, 0.3); for (let j = k ? 3 : 0; j < jagN * 3; j++) BP[n++] = s[j]; }
          bolts.line(BP, 0.013 * W, 0.008 * W, A * 1.3, A * 1.0, n / 3);
        }
        bolts.end();
      }
      return t < DUR + 0.02;
    },
  };
}

// ============================================================== 7. 元素崩壞・終焉（暗黑符文：金色符文法陣層層展開＋黑曜核心（金色裂縫）＋五道元素黑曜長矛射出）
export function createUltimate(opts = {}) { return pooled('ul' + (opts.mobile ? 1 : 0), opts, () => buildUltimate(!!opts.mobile)); }
function buildUltimate(mob) {
  const obj = new THREE.Group();   // 池化的那一整組
  const TB = 2.3, DUR = 4.0;   // TB：爆開時間
  const DIRS = [[0.0, 1, 0.15], [-0.95, 0.3, 0.45], [0.95, 0.3, -0.45], [-0.6, -0.8, -0.4], [0.6, -0.8, 0.4]].map((d) => new V3(...d).normalize());
  const uu = Object.assign({ uT: U(0), uC: U(0), uB: U(0), uS: U(0), uR: U(0), uD: U(DIRS) }, elU());
  // 匯聚的五色細光絲：從遠處螺旋流進中心
  const NPE = mob ? 4 : 7;
  const streams = ribbons(obj, { n: NPE * 5, seg: mob ? 12 : 16, seed: 113, mob, ro: 3, uniforms: uu, minPx: 0.6,
    curve: /* glsl */`uniform float uC; uniform vec3 uD[5];
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  float e=floor(id/${NPE}.); vec3 D=uD[int(e)]; vec3 B1=normalize(cross(D,abs(D.y)>.9?vec3(1.,0.,0.):vec3(0.,1.,0.))); vec3 B2=cross(D,B1);
  float ph=fract(uT*(.45+.2*r.y)+r.x); float L=.6+.4*r.z; float q=clamp(ph*(1.+L)-L+s*L,0.,1.);
  float rad=3.*pow(1.-q,1.1)+.03; float sw=q*q*2.4; vec3 d=D*cos(sw)+B1*sin(sw); vec3 b1=B1*cos(sw)-D*sin(sw);
  float tube=.3*(1.-q)+.04; float ang=r.w*6.2832+q*7.+uT*2.;
  vec3 p=d*rad+(b1*cos(ang)+B2*sin(ang))*tube*(.35+.65*r.z);
  w=(.012+.016*r.y)*(.35+.65*(1.-q)); a=uC*sin(3.1416*s)*smoothstep(0.,.12,ph)*smoothstep(.97,.8,q); col=vec3(e,0.,0.); return p; }`,
    frag: /* glsl */`uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform vec3 uEd[5];
vec4 shade(){ int e=int(vC.x+.5); float x=abs(vS); float core=1.-smoothstep(.15,.55,x); float ink=smoothstep(.35,.6,x)*(1.-smoothstep(.8,1.,x));
  float br=.6+.6*smoothstep(.3,.7,vn(vec3(vU*5.-uT*4.,vI*3.1,0.)));
  vec3 c=mix(uE1[e],uE2[e],core*core*.6)*core*br*1.3+uEd[e]*ink*.4; return vec4(c*vA,clamp(core*br*.9+ink*.4,0.,1.)*vA); }` });
  // 黑曜核心：切面球，金色裂縫越集越亮
  const core = shards(obj, { n: 1, seed: 241, mob, ro: 5, geo: BALL, thin: 1, uniforms: uu, edge: 1.5,
    shard: /* glsl */`uniform float uS; uniform float uC;
void shard(float id,vec4 r,float t,out vec3 pos,out vec3 ax,out float L,out float W,out float heat,out vec3 sc){
  pos=vec3(0.); ax=normalize(vec3(sin(t*.7)*.4,1.,cos(t*.5)*.4)); L=uS*.8; W=uS*.8; heat=.8+uC*.75; sc=vec3(1.,.72,.28); }` });
  // 符文法陣：面向鏡頭（遊戲會把 +z 轉向鏡頭）、稍微往上仰的大陣（五芒星＝五元素）＋兩個傾斜的小陣，集氣時掃描畫出、反向旋轉；爆開時大陣往外擴散淡掉
  const GOLD = [1, 0.74, 0.3], GOLD2 = [1, 0.94, 0.75];
  const rBig = runeDisc(obj, { mob, ro: 2, uniforms: { uT: uu.uT }, nrm: [0, 0.35, 1], rad: 1.8, col: GOLD, col2: GOLD2, star: 5, skip: 2, nr: 36, seed: 19, spin: 0.35 });
  const rT1 = runeDisc(obj, { mob, ro: 4, uniforms: { uT: uu.uT }, nrm: [0.45, 0.8, 0.4], rad: 1.1, col: GOLD, col2: GOLD2, star: 6, skip: 2, nr: 26, seed: 23, spin: -0.7 });
  const rT2 = runeDisc(obj, { mob, ro: 4, uniforms: { uT: uu.uT }, nrm: [-0.6, 0.35, 0.72], rad: 0.78, col: GOLD, col2: GOLD2, star: 0, skip: 2, nr: 20, seed: 29, spin: 1.1 });
  // 五道元素長矛（黑曜大刃，縫是元素色）＋旁邊的小刃：爆開時沿五個方向射出
  const SPEAR = /* glsl */`uniform float uB; uniform vec3 uD[5];
void spearD(float id,out vec3 d,out float dist,out float mn,out float e,out float on){
  e=mod(id,5.); mn=id<5.?1.:0.; vec3 D=uD[int(e)];
  vec3 j=normalize(vec3(h1(id),h1(id+3.1),h1(id+7.7))-.5+.001); float w0=h1(id+11.3);
  d=normalize(D+j*(mn>.5?0.:.3+.45*w0)); float tb=uB*1.7; on=(uB>0.&&uB<1.)?1.:0.;
  dist=(mn>.5?4.4:2.4+1.8*w0)*(1.-exp(-tb*3.2)); }`;
  const NSP = mob ? 15 : 25;
  const spears = shards(obj, { n: NSP, seed: 251, mob, ro: 6, uniforms: uu,
    shard: /* glsl */`${SPEAR} uniform vec3 uE1[5];
void shard(float id,vec4 r,float t,out vec3 pos,out vec3 ax,out float L,out float W,out float heat,out vec3 sc){
  vec3 d; float dist,mn,e,on; spearD(id,d,dist,mn,e,on);
  L=(mn>.5?1.3:.34+.24*r.z)*on*smoothstep(0.,.03,uB)*(1.-smoothstep(.6,1.,uB)); pos=d*max(0.,dist-L*.9); ax=d; W=L*(mn>.5?.14:.2);
  heat=1.3; sc=uE1[int(e)]; }` });
  // 長矛拖出的元素細光絲（尾巴）
  const trails = ribbons(obj, { n: NSP, seg: 10, seed: 131, mob, ro: 3, uniforms: uu, minPx: 0.6,
    curve: /* glsl */`${SPEAR}
vec3 curve(float s,float id,vec4 r,out float w,out float a,out vec3 col){
  vec3 d; float dist,mn,e,on; spearD(id,d,dist,mn,e,on);
  float s0=max(0.,dist-(mn>.5?3.4:1.6)); vec3 p=d*mix(s0,dist,s);
  w=(mn>.5?.075:.022)*(.25+.75*s); a=on*s*s*(1.-smoothstep(.5,.95,uB)); col=vec3(e,mn,0.); return p; }`,
    frag: /* glsl */`uniform vec3 uE1[5]; uniform vec3 uE2[5]; uniform vec3 uEd[5];
vec4 shade(){ int e=int(vC.x+.5); float x=abs(vS); float core=1.-smoothstep(.12,.5,x); float ink=smoothstep(.35,.6,x)*(1.-smoothstep(.8,1.,x));
  vec3 c=mix(uE1[e],uE2[e],core*core*(.5+.4*vC.y))*core*1.4+uEd[e]*ink*.4; return vec4(c*vA,clamp(core*.9+ink*.4,0.,1.)*vA); }` });
  // 爆開的五色火花
  const sparks = particles(obj, { n: mob ? 70 : 140, seed: 137, mob, ro: 10, stretch: 1.2, uniforms: uu,
    part: /* glsl */`uniform float uB; uniform vec3 uE1[5]; uniform vec3 uE2[5];
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float z=r.x*2.-1.; float an=r.y*6.2832; float q=sqrt(1.-z*z); vec3 d=vec3(cos(an)*q,z,sin(an)*q);
  float tb=uB*1.7; float sp=2.+4.*r.z; pos=d*sp*(1.-exp(-tb*2.2))/2.2*1.3; sz=.007+.01*r.w; a=(uB>0.?1.:0.)*smoothstep(1.,.5,uB+r.w*.2);
  int e=int(mod(id,5.)); col=mix(uE1[e],uE2[e],r.w); }`, frag: P_SPARK });
  // 匯聚中被吸進來的元素小粒子
  const motes = particles(obj, { n: mob ? 36 : 70, seed: 139, mob, ro: 6, stretch: 1, uniforms: uu,
    part: /* glsl */`uniform float uC; uniform vec3 uD[5]; uniform vec3 uE1[5]; uniform vec3 uE2[5];
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  int e=int(mod(id,5.)); vec3 D=uD[e]; vec3 j=normalize(vec3(r.x,r.y,r.z)-.5);
  float ph=fract(t*(.5+.4*r.w)+r.x); float rad=3.2*(1.-ph); vec3 d=normalize(D+j*.45); d=rotAx(d,D,ph*ph*3.);
  pos=d*rad; sz=.008+.01*r.w; a=uC*smoothstep(0.,.15,ph)*smoothstep(1.,.85,ph); col=mix(uE1[e],uE2[e],r.y); }`, frag: P_SPARK });
  // 中心光（集氣時小、爆開那一下短閃）
  const glow = particles(obj, { n: 2, seed: 149, mob, ro: 11, uniforms: uu,
    part: /* glsl */`uniform float uC; uniform float uB; uniform float uS;
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  pos=vec3(0.); if(id<.5){ sz=uS*1.2+.1; a=uC*(.22+.08*sin(t*30.))*(uB>0.?0.:1.); col=vec3(1.,.82,.5); }
  else { float k=max(0.,t-${TB.toFixed(2)}); sz=.5+k*1.3; a=(uB>0.?1.:0.)*exp(-k*11.)*.6; col=vec3(1.,.95,.85); } }`, frag: P_GLOW });
  // 爆開後散開的灰燼
  const ash = particles(obj, { n: mob ? 24 : 48, seed: 151, mob, ro: 7, uniforms: uu,
    part: /* glsl */`uniform float uB; uniform float uR;
void part(float id,vec4 r,float t,out vec3 pos,out float sz,out float a,out vec3 col){
  float z=r.x*2.-1.; float an=r.y*6.2832; float q=sqrt(1.-z*z); vec3 d=vec3(cos(an)*q,z,sin(an)*q);
  pos=d*uR*(.5+.6*r.z); sz=.016+.024*r.w; a=(uB>0.?1.:0.)*smoothstep(0.,.08,uB)*smoothstep(1.,.55,uB+r.z*.2); col=mix(vec3(.04,.035,.035),vec3(.35,.24,.08),step(.85,r.w)); }`, frag: P_ASH });
  const all = [streams, core, spears, trails, sparks, motes, glow, ash, rBig, rT1, rT2];
  const vis = (s, on) => { for (const m of s.meshes) m.visible = on; };
  return {
    root: obj,
    update(t, dt, st = {}) {
      if (st.pos) obj.parent.position.copy(st.pos);
      const C = sstep(0, 0.4, t) * (1 - sstep(TB - 0.15, TB, t));
      const S = t < TB ? 0.12 + 0.5 * sstep(0.2, TB - 0.1, t) + 0.04 * Math.sin(t * 25) * sstep(1.4, TB, t) - 0.25 * sstep(TB - 0.18, TB, t) : 0.4 * (1 - sstep(TB, TB + 0.35, t));
      const B = t < TB ? 0 : clamp((t - TB) / (DUR - TB), 0.0001, 1);
      uu.uT.value = t; uu.uC.value = C; uu.uS.value = Math.max(0, S); uu.uB.value = B; uu.uR.value = 0.5 + 1.7 * (1 - Math.pow(1 - B, 3));
      for (const s of all) s.u.uT.value = t;
      // 法陣：集氣時掃描畫出；爆開時大陣往外擴、小陣很快淡掉
      const rev = sstep(0.05, 1.3, t), pre = t < TB ? 1 : 0;
      rBig.u.uRev.value = rev; rBig.u.uRad.value = 1.8 * (1 + 1.3 * (1 - Math.pow(1 - B, 2.5))); rBig.u.uRA.value = sstep(0, 0.3, t) * (pre ? 1 : 1 - sstep(0.25, 0.85, B)); rBig.u.uGlow.value = pre ? 0.2 + 0.6 * sstep(1.2, TB, t) : 1.2 * (1 - B);
      rT1.u.uRev.value = sstep(0.3, 1.6, t); rT1.u.uRA.value = sstep(0.3, 0.6, t) * (pre ? 1 : 1 - sstep(0, 0.18, B)); rT1.u.uGlow.value = 0.3 * C;
      rT2.u.uRev.value = sstep(0.6, 1.9, t); rT2.u.uRA.value = sstep(0.6, 0.9, t) * (pre ? 1 : 1 - sstep(0, 0.15, B)); rT2.u.uGlow.value = 0.3 * C;
      rT1.u.uRad.value = 1.1 * (1 - 0.25 * sstep(1.6, TB, t)); rT2.u.uRad.value = 0.78 * (1 - 0.3 * sstep(1.6, TB, t));
      const cOn = C > 0 || FIRST, bOn = (B > 0 && B < 1) || FIRST;
      vis(streams, cOn); vis(motes, cOn); vis(core, uu.uS.value >= 0.001 || FIRST);
      vis(spears, bOn); vis(trails, bOn); vis(sparks, bOn); vis(ash, bOn); vis(glow, cOn || B > 0);
      vis(rBig, rBig.u.uRA.value > 0.002 || FIRST); vis(rT1, rT1.u.uRA.value > 0.002 || FIRST); vis(rT2, rT2.u.uRA.value > 0.002 || FIRST);
      return t < DUR + 0.05;
    },
  };
}


// ============================================================== 7. 組合技的附屬（V0.1.27，B §7.3）
// 多元素招式＝一個主體（形×質的雙元素融合）＋其他元素的「附屬」。附屬只用自己的語彙、放在固定位置：
//   土＝4～8 顆低多邊形岩塊在主體外圍環繞（傾斜 15°；龍捲是沿螺旋往上繞）　雷＝2～4 道鋸齒電弧在附屬物之間跳（沒有別的附屬時沿主體表面爬）
//   冰＝主體表面的冰刺殼（雷雲時改成往下落的冰雹）
// createAdjuncts({ shape, rocks, ice, arcs, ... }) 疊在主體同一個位置、同一個縮放；高峰（peak）那一下附屬被主體帶走：先往內吸 0.12 秒，再被炸飛、受重力落下、熄掉。
//   shape：'funnel'（龍捲：原點在漏斗中段，H、R0、R1、Rp 跟漏斗一樣）、'sphere'（瞬間爆：半徑 R）、'cloud'（雷雲：雲在上、地面在 y=-1.25）、'beam'（光束：沿 +z 長 L、半徑 R）
//   gather：一開始的半徑倍數（相爆：從多邊形的角被吸過來），gatherT：吸到定位的秒數；peak：高峰秒數（null＝沒有高峰，end 前淡掉）；end：最晚結束
//   hot：岩塊是燒紅的（主體是火／熔岩）；lit：主體的光色（岩塊靠主體那一側的反光）
// 2 號：附屬的岩塊、冰刺改成切面平塗的硬邊碎片（黑曜岩＋1～2 像素細縫；冰＝暗藍晶體＋亮細邊），輪廓俐落
const ICEG = (() => { const g0 = new THREE.ConeGeometry(0.5, 1, 6, 1).translate(0, 0.5, 0); const g = g0.toNonIndexed(); g0.dispose(); g.computeVertexNormals(); g.userData.shared = true; return g; })();
const ROCKS = (() => { const g = new THREE.IcosahedronGeometry(1, 1); const p = g.getAttribute('position'); for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), k = 0.78 + 0.35 * (Math.sin(x * 9.1 + y * 5.7 + z * 7.3) * 0.5 + 0.5); p.setXYZ(i, x * k, y * k * 0.85, z * k); } g.computeVertexNormals(); g.userData.shared = true; return g; })();
const ADJ_VS = /* glsl */`varying vec3 vN; varying vec3 vL; varying float vY;
void main(){ vec4 p=instanceMatrix*vec4(position,1.); vN=normalize(normalMatrix*(mat3(instanceMatrix)*normal)); vL=position*2.7+instanceMatrix[3].xyz*3.1; vY=position.y;
  gl_Position=projectionMatrix*modelViewMatrix*p; }`;
const ADJ_ROCK_FS = /* glsl */`${NZV} uniform float uT; uniform float uHot; uniform vec3 uLit; uniform vec3 uCrk; uniform float uA; varying vec3 vN; varying vec3 vL; varying float vY;
void main(){ vec3 n=normalize(vN); float l=clamp(dot(n,normalize(vec3(-.35,.8,.5))),0.,1.);
  vec3 c=mix(vec3(.03,.028,.03),vec3(.2,.19,.2),l*l)+vec3(.55,.58,.65)*pow(l,24.)*.35;   // 黑曜切面：亮面／暗面分明＋一點冷色反光
  float n1=vn(vL*1.2), fw=max(fwidth(n1),1e-5); float cr=(1.-smoothstep(.2,.95,abs(n1-.5)/fw))*smoothstep(.3,.08,fw);   // 細縫固定 1～2 像素
  float pul=.8+.2*sin(uT*5.+vL.x*3.);
  c+=uCrk*cr*pul*(.6+.8*uHot);                                                          // 細縫微光（燒紅的岩塊比較亮）
  c+=uLit*pow(1.-abs(n.z),3.)*.3;                                                       // 主體照過來的邊緣反光
  gl_FragColor=vec4(c*uA,uA); }`;
const ADJ_ICE_FS = /* glsl */`uniform float uA; varying vec3 vN; varying vec3 vL; varying float vY;
void main(){ vec3 n=normalize(vN); float l=clamp(dot(n,normalize(vec3(-.35,.8,.5))),0.,1.); float fr=1.-abs(n.z);
  vec3 c=mix(vec3(.03,.07,.12),vec3(.28,.52,.72),step(.5,l)*.6+l*.25);                // 暗藍晶體（2 階切面）
  c+=vec3(.7,.92,1.)*pow(fr,3.)*.45;                                                    // 冷色細邊光
  c=mix(c,vec3(.88,.96,1.),smoothstep(.82,1.,vY)*.75);                                 // 尖端霜白
  float a=.95*uA; gl_FragColor=vec4(c*a,a); }`;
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
