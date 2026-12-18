// 火系 3D 特效模組（真 3D：物件空間體積光線步進 shader＋立體碎屑＋火星）
// V0.3.1 fx1（1 號：精緻寫實版）：從 classic 改良——火焰色階外緣暗紅帶煤灰（核心→火焰→煙→餘燼有層次）、煙被底下的火照亮、
//   地面受光＋焦痕（打到地面那一點，柔邊）、地面特效外框底部貼地（修正外框鑽到地下時近端整塊被深度測試吃掉）、碎屑改成黑色岩塊＋少數燒紅的、餘燼變多
// V0.1.28 PX1（classic＝V0.1.26 風格立體化）：火星改成 3D 空間沿速度拉長的橢球、柱腳地面光碟改立體光團；移植近鏡頭淡出（opts.nearFade）、直式佔比／整團縮小、opts.hb
// 匯出：createOrb / createBolt / createExplosion / createNova / createPillar / createVortex / createMeteor
// 介面：createXxx(opts) → { obj, update(t, dt, state) → false=播完, dispose() }
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { PALS, glsl3 } from '../fxpalette.js'; const EL1 = PALS.fx1;   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js 的 PALS.fx1（快速版特效選這個風格時也讀同一張），數值跟原本寫死的一樣

// ───────────────────────── 共用 GLSL ─────────────────────────
const VS = /* glsl */`
uniform vec3 uC; uniform vec3 uH;
varying vec3 vPos; varying vec3 vRo; varying vec3 vFwd; varying float vOrtho;
void main(){
  vec3 p = position*uH + uC; vPos = p;
  mat4 im = inverse(modelMatrix);
  vRo = (im*vec4(cameraPosition,1.)).xyz;
  vec3 fw = -vec3(viewMatrix[0][2], viewMatrix[1][2], viewMatrix[2][2]);
  vFwd = (im*vec4(fw,0.)).xyz;
  vOrtho = projectionMatrix[3][3];
  gl_Position = projectionMatrix*modelViewMatrix*vec4(p,1.);
}`;

const COMMON = /* glsl */`
uniform vec3 uC; uniform vec3 uH; uniform float uT; uniform float uFade; uniform float uSeed;
uniform vec2 uNear; uniform float uWS,uNearOn,uCov,uHB,uDS;   // V0.1.28 PX1：近鏡頭淡出、直式佔比、亮度倍率
uniform float uQ,uOc,uQG;   // 效能：uQ＝步進數倍率、uOc＝第二層雜訊的權重（都是 1＝全品質；每格由 globalThis.__fxq 與特效佔畫面的大小算出來，不用 define → 不會重編著色器）
varying vec3 vPos; varying vec3 vRo; varying vec3 vFwd; varying float vOrtho;
// 這一格實際的步進數：全品質＝s；降品質時變少（步長跟著變大 → 亮度、濃度一樣，只是較粗），最少 9 步（手機版本來就只有 6～9 步 → 不再往下降）
int stepN(int s){ return max(min(s,9),int(float(s)*uQ+.5)); }
// 雜訊的最大值（用來先估「這一點最多能有多少火」，一定沒有就不算雜訊）
#if OCT_F>1
#define LICK_MAX 1.18
#define RFBM_MAX .92
#else
#define LICK_MAX .93
#define RFBM_MAX .625
#endif
float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
  return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
float rdg(float n,float k){ return pow(max(1.-abs(n*2.-1.),0.),k); }
// 液態火絲（與定案 styles3 相同寫法）
float wisps(vec3 q,float T){ vec3 w=q+.7*vec3(vn(q*1.6+T*.25),vn(q*1.6+5.2-T*.25),vn(q*1.6+9.1+T*.2)); float s=0.,a=.6;
  for(int i=0;i<OCT_W;i++){ s+=a*rdg(vn(w),7.); w=w*2.15+vec3(1.3,7.1,4.2); a*=.7; } return s; }
// 稜線 fbm：火舌
float lick(vec3 p){ float s=.8*rdg(vn(p),3.);
#if OCT_F>1
  // 效能：品質降低時第二層慢慢淡成它的平均值（uOc＝1 時跟原本完全一樣；0 時整層不算）
  if(uOc>0.) s+=.22*mix(.53,rdg(vn(p*2.13+vec3(4.1,1.3,7.7)),2.),uOc); else s+=.22*.53;
#endif
  return s; }
float rfbm(vec3 p){ float s=.62*rdg(vn(p),2.2);
#if OCT_F>1
  if(uOc>0.) s+=(.62*.48)*mix(.5,rdg(vn(p*2.13+vec3(4.1,1.3,7.7)),2.2),uOc); else s+=(.62*.48)*.5;
#endif
  return s; }
float fbm(vec3 p){ float s=0.,a=.55; for(int i=0;i<OCT_F;i++){ s+=a*vn(p); p=p*2.07+vec3(1.7,9.2,3.1); a*=.5; } return s; }
// fx1：外緣是帶煤灰的暗紅（不再整團橘）→ 往內橘 → 金黃 → 只有最熱的地方偏白
vec3 ramp(float h){ h=clamp(h*uHB,0.,1.4);
  vec3 c=mix(${glsl3(EL1.EL[0].dk)},${glsl3(EL1.EL[0].mid)},smoothstep(.0,.26,h));
  c=mix(c,${glsl3(EL1.EL[0].main)},smoothstep(.22,.52,h));
  c=mix(c,${glsl3(EL1.EL[0].sub)},smoothstep(.52,.88,h));
  return mix(c,${glsl3(EL1.EL[0].hi)},smoothstep(.9,1.32,h)); }
// 煙：本身是暗灰褐，靠近火的地方被火從下面照成暗橘（lit 0～1）
vec3 smokeC(float lit){ return mix(vec3(.06,.052,.047),vec3(.36,.14,.05),clamp(lit,0.,1.)); }
float ign(vec2 p){ vec3 q=fract(vec3(p.xyx)*.1031); q+=dot(q,q.yzx+33.33); return .5+(fract((q.x+q.y)*q.z)-.5)*JIT; }
// V0.1.28 PX1：近鏡頭淡出（森林 VR 視角／WebXR；鏡頭模式用畫面那一層的距離）——每個步進樣本乘 gNK
float gNK=1.;
float nearK(float t){ if(vOrtho>.5||uNearOn<.5||uNear.y<=0.) return 1.; return smoothstep(uNear.x,uNear.y,t*uWS); }
void addS(inout vec4 acc,vec3 col,float a){ a=clamp(a*gNK,0.,1.); acc.rgb+=(1.-acc.a)*col*a; acc.a+=(1.-acc.a)*a; }
void addP(inout vec4 acc,vec4 c){ c*=gNK; acc.rgb+=(1.-acc.a)*c.rgb; acc.a+=(1.-acc.a)*c.a; }
vec2 boxHit(vec3 ro,vec3 rd,vec3 bmin,vec3 bmax){ vec3 inv=1./(rd+vec3(1e-6)); vec3 t0=(bmin-ro)*inv,t1=(bmax-ro)*inv;
  vec3 tn=min(t0,t1),tf=max(t0,t1); return vec2(max(max(tn.x,tn.y),tn.z),min(min(tf.x,tf.y),tf.z)); }
vec2 sphHit(vec3 ro,vec3 rd,vec3 c,float r){ vec3 oc=ro-c; float b=dot(oc,rd); float h=b*b-dot(oc,oc)+r*r;
  if(h<0.) return vec2(1e9,-1e9); h=sqrt(h); return vec2(-b-h,-b+h); }
// 沿 u 方向拉長的橢球（ra=沿 u 半軸、rl=側向半徑）
vec2 ellHit(vec3 ro,vec3 rd,vec3 c,vec3 u,float ra,float rl){ vec3 o=ro-c; float k=rl/ra;
  vec3 o2=o+u*dot(o,u)*(k-1.), d2=rd+u*dot(rd,u)*(k-1.);
  float A=dot(d2,d2),B=dot(o2,d2),C=dot(o2,o2)-rl*rl; float D=B*B-A*C; if(D<0.) return vec2(1e9,-1e9);
  D=sqrt(D); return vec2((-B-D)/A,(-B+D)/A); }
vec3 perpA(vec3 u){ return normalize(cross(u,vec3(.31,.17,.93))); }
// 地面受光＋焦痕：射線打到地面（沿 up 高度 0）的那一點；外框底部要在 0 上面一點點（見 groundBox），所以從底面出去的射線一定剛好打到地面
//   L＝暖光強度、S＝焦痕（變暗）；兩者都要在外框邊緣前淡到 0，不然看得到邊
vec3 gHit(vec3 ro,vec3 rd,vec3 up,float t0,float t1,out float ok){ ok=0.; float gz=dot(rd,up); if(gz>-.02) return vec3(0.);
  float tg=-dot(ro,up)/gz; if(tg<t0||tg>t1+.01/(-gz)+.002) return vec3(0.); ok=1.; gNK=nearK(tg); return ro+rd*tg; }
// 2026-12-10：焦痕改由貼地網格 makeScorch 畫（S 不再壓暗，避免雙重變黑）；這裡只留火照在地上的暖光
void addGround(inout vec4 acc,float L,float S){ L*=gNK; acc.rgb+=(1.-acc.a)*vec3(1.,.42,.12)*L; }
`;

const MAIN = /* glsl */`
void main(){
  vec3 rd, ro;
  if(vOrtho>.5){ rd=normalize(vFwd); ro=vPos-rd*60.; } else { ro=vRo; rd=normalize(vPos-vRo); }
  vec2 tb=boxHit(ro,rd,uC-uH,uC+uH); float t0=max(tb.x,0.), t1=tb.y;
  if(t1<=t0) discard;
  vec4 acc=vec4(0.);
  effect(ro,rd,t0,t1,acc);
  acc*=uFade*uCov*uQG; acc.a=min(acc.a,1.);   // uQG：步數變少時細火絲容易被跳過、整體會略暗 → 補一點亮度（全品質＝1，完全不變）
  float ds=clamp((1.-uCov)*1.2+uDS,0.,1.);   // 直式：整體稍降飽和（uDS），被壓淡時再多降
  if(ds>.001) acc.rgb=mix(acc.rgb,vec3(dot(acc.rgb,vec3(.3,.55,.15)))*vec3(1.,.93,.88),ds);   // V0.1.28 PX1：直式被壓淡時降飽和
  if(acc.a<.002 && dot(acc.rgb,vec3(1.))<.006) discard;
  gl_FragColor=acc;
}`;

// 火球核心表面：液態亮黃白火絲，邊緣被火絲打散
const CORE = /* glsl */`
vec4 fireCore(vec3 ph,vec3 c,float rc,vec3 rd,mat3 rot,float T,float hot,float sc){
  vec3 n=normalize(ph-c); float z=clamp(dot(n,-rd),0.,1.);
  vec3 sp=rot*n;
  float fil=wisps(sp*3.2*sc+vec3(0.,-T*.6,0.),T);
#ifdef CORE2
  float fil2=fil*fil*.5; if(uOc>0.) fil2=mix(fil2,wisps(sp*6.5*sc+vec3(3.,-T*1.1,1.),T),uOc);   // 效能：品質降低時第二層火絲淡成手機版的簡化算法
#else
  float fil2=fil*fil*.5;
#endif
  float lit=.55+.45*z;
  vec3 col=mix(vec3(.95,.38,.05),vec3(1.,.72,.22),lit)*(.55+.5*lit)*hot+vec3(1.,.9,.6)*fil*1.1*hot+vec3(1.,.97,.85)*fil2*.6;
  col*=mix(vec3(.5,.3,.22),vec3(1.),smoothstep(.04,.42,fil+.12*z));   // fx1：火絲之間是較暗的熔紅（翻滾的火球表面有層次，不是一顆平均發亮的球）
  float r=sqrt(max(1.-z*z,0.));
  float al=smoothstep(1.,.9,r)*(.86+.14*z); float edge=smoothstep(.62,1.,r);
  al*=mix(1.,clamp(fil*1.8+fil2,0.,1.),edge); col*=mix(1.,.9,edge);
  vec3 rim=vec3(1.,.5,.12)*smoothstep(.8,1.,r)*(1.-al)*.45*hot;   // 邊緣的暖光，不留暗圈
  return vec4(col*al+rim,al);
}
// 隕石岩心：暗色岩石＋發亮的熔岩裂縫
vec4 rockCore(vec3 ph,vec3 c,float rc,vec3 rd,mat3 rot,float T){
  vec3 n=normalize(ph-c); float z=clamp(dot(n,-rd),0.,1.);
  vec3 sp=rot*n;
  float b=vn(sp*3.1)*.6+vn(sp*7.3)*.4;
  float cr=rdg(vn(sp*4.2+2.),9.)+rdg(vn(sp*9.+7.),11.)*.6;
  vec3 rock=mix(vec3(.07,.05,.04),vec3(.26,.17,.12),b)*(.35+.65*z);
  vec3 lava=mix(vec3(1.,.35,.04),vec3(1.,.85,.45),cr)*cr*1.4;
  vec3 rim=vec3(1.,.42,.08)*pow(1.-z,2.)*1.2;
  return vec4(rock+lava+rim,1.);
}`;

// ───────────────────────── 小工具 ─────────────────────────
function rng(seed) { let a = (seed * 2654435761) >>> 0 || 1; return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const BOX = new THREE.BoxGeometry(2, 2, 2);
const _m3 = new THREE.Matrix3();
const WUP = new THREE.Vector3(0, 1, 0), XYZ = ['x', 'y', 'z'];
const clamp01 = x => Math.min(1, Math.max(0, x));
const sstep = (a, b, x) => { const t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const easeOut = x => 1 - Math.pow(1 - clamp01(x), 3);
function toLocal(mesh, wdir, out) { mesh.updateWorldMatrix(true, false); _m3.setFromMatrix4(mesh.matrixWorld).invert(); out.copy(wdir).applyMatrix3(_m3); if (out.lengthSq() < 1e-10) out.set(0, 1, 0); return out.normalize(); }

// ── V0.1.28 PX1：從 V0.1.27 移植的實用行為（近鏡頭淡出、直式畫面佔比、亮度倍率 opts.hb）──
//   近鏡頭：森林（VR 視角透視鏡頭 fov ≥ 55）／WebXR＝各特效自己的距離（公尺）；鏡頭／AR 模式（透視鏡頭在 z＝D 看畫面那一層）＝比那一層近到 0.7D 內淡出
//   直式（aspect < 1）：特效外框估計超過畫面 30% 就整體壓淡（最多到 0.45）並降飽和
const COVER_CAP = .3, _cv = new THREE.Vector3(), _cs = new THREE.Vector3(), _q4 = new THREE.Quaternion();
const LASTCAM = { ok: false, xr: false, persp: false, aspect: 1, fov: 50, pos: new THREE.Vector3() };
function nearOpt(opts, def) { const n = opts.nearFade; if (typeof n === 'number') return n > 0 ? [n * .4, n] : [0, 0]; return def; }
function nearState(r, cam, u) {
  if (!u._nb) u._nb = u.uNear.value.clone();
  const xr = !!(r.xr && r.xr.isPresenting), persp = !!cam.isPerspectiveCamera;
  LASTCAM.ok = true; LASTCAM.xr = xr; LASTCAM.persp = persp; LASTCAM.aspect = cam.aspect || 1; LASTCAM.fov = cam.fov || 50; cam.getWorldPosition(LASTCAM.pos);
  if (xr || (persp && cam.fov >= 55)) { u.uNearOn.value = 1; u.uNear.value.copy(u._nb); }
  else if (persp) { const D = Math.abs(cam.position.z); u.uNearOn.value = D > 0 ? 1 : 0; u.uNear.value.set(D * .35, D * .7); }
  else u.uNearOn.value = 0;
}
// ── 效能：品質係數。主程式每格把目前的品質寫在 globalThis.__fxq（1＝全品質，慢的時候往下降到約 0.4；沒設定＝1）──
//   體積火焰每個像素要跑「步進數 × 雜訊」：步進數、第二層雜訊都改成 uniform（uQ／uOc），品質降低只改數值、不換著色器（不會重編）
//   另外：特效離鏡頭很近、外框佔掉大半個畫面時（要算的像素變很多倍），步進數自動再降一點（分三級：1／0.85／0.7 倍；外框佔畫面約 7 成以下不動）
//   分級＋進出留緩衝：步數不會跟著鏡頭距離一步一步變（那樣顆粒會閃）
const fxq = () => { const q = globalThis.__fxq; return typeof q === 'number' && q > 0 ? Math.min(1, q) : 1; };
function nearLevel(cur, frac) {
  if (cur === 1) return frac > 1.38 ? .7 : frac > .69 ? .85 : 1;
  if (cur === .85) return frac > 1.38 ? .7 : frac < .51 ? 1 : .85;
  return frac < 1.02 ? (frac < .51 ? 1 : .85) : .7;
}
function viewHook(mesh, u) {
  mesh.onBeforeRender = (r, sc, cam) => {
    mesh.matrixWorld.decompose(_cv, _q4, _cs); const ws = Math.max(_cs.x, _cs.y, _cs.z); u.uWS.value = ws;
    nearState(r, cam, u);
    let cov = 1, frac = 0; const pe = cam.projectionMatrix.elements, flat = cam.isPerspectiveCamera && !(r.xr && r.xr.isPresenting);
    _cv.copy(u.uC.value).applyMatrix4(mesh.matrixWorld); const R = u.uH.value.length() * ws * .8;
    if (!u._noCov && flat && cam.aspect < 1) {   // _noCov：自己用縮小控制佔比的招（爆炎）不壓淡
      const d = _cv.distanceTo(cam.position);
      const th = Math.tan(cam.fov * Math.PI / 360), rr = d > R ? R / (d * th) : 9, fr = Math.PI * rr * rr / (4 * cam.aspect);
      if (fr > COVER_CAP) cov = Math.max(.45, Math.sqrt(COVER_CAP / fr));
    }
    u.uCov.value = cov; u.uDS.value = (flat && cam.aspect < 1) ? (u._ds ?? .3) : 0;
    if (pe[15] === 0) {   // 透視鏡頭（含 WebXR 的左右眼）：特效外框大約佔畫面多少（用鏡頭的世界位置與投影矩陣算）
      const d = _cv.distanceTo(_cs.setFromMatrixPosition(cam.matrixWorld)), rr = d > R ? R * pe[5] / d : 9; frac = Math.PI * rr * rr * pe[0] / (4 * pe[5]);
    }
    const q = fxq();
    u.uQ.value = q * (u._nk = nearLevel(u._nk || 1, frac));
    u.uQG.value = 1 + (u._qg || 0) * clamp01((1 - q) / .6);
    u.uOc.value = clamp01((q - .45) / .35);   // 品質 0.8 以上兩層雜訊都算；0.45 以下只算第一層（中間漸變，不會突然跳一下）
  };
}
function nearOnHook(mesh, u) { mesh.onBeforeRender = (r, sc, cam) => { nearState(r, cam, u); }; }
const setNear = (list, near) => { for (const x of list) x.u.uNear.value.set(near[0], near[1]); };
// ── 效能：物件池。特效播完時不把材質／幾何丟掉，收進池子；下次同一種（同著色器、同 define）直接拿出來、把所有 uniform 重設成新的值再用 ──
//   施放那一格就不必重新建材質、建幾何、上傳頂點（那些是施放瞬間卡頓的來源）；每種最多留 POOL_MAX 個，超過的照舊釋放
//   被主程式改過著色器的（怪物火球的 enemyTone 會改 fragmentShader）不回收，照舊釋放
const POOL = new Map(), POOL_MAX = 12, FS_ID = new Map();
function poolGet(key) { const a = POOL.get(key); if (!a || !a.length) return null; const it = a.pop(); it._in = false; return it; }
function poolPut(key, it, kill) {
  if (it._in) return; it.mesh.removeFromParent();
  let a = POOL.get(key); if (!a) POOL.set(key, a = []);
  if (a.length < POOL_MAX && it.mat.fragmentShader === it._fs && !(it.mat.userData && it.mat.userData.enT)) { it._in = true; a.push(it); } else { it._in = true; kill(it); }
}
// 把新的一組 uniform 值抄進池子裡那個材質原本的 uniform 物件（向量、矩陣用 copy，數字直接設）；順便清掉掛在上面的旗標
function resetU(dst, src) {
  for (const k in src) { const d = dst[k], v = src[k].value; if (!d) { dst[k] = src[k]; continue; } if (v && v.copy && d.value && d.value.copy) d.value.copy(v); else d.value = v; }
  delete dst._nb; delete dst._noCov; delete dst._ds; delete dst._nk;
}
function resetMesh(mesh, order) { mesh.position.set(0, 0, 0); mesh.quaternion.identity(); mesh.scale.set(1, 1, 1); mesh.visible = true; mesh.renderOrder = order; }
function volMesh(body, { defines = {}, uniforms = {}, order = 10, near = [0, 0], hb = 1, qg = 0 } = {}) {
  const u = Object.assign({ uC: { value: new THREE.Vector3() }, uH: { value: new THREE.Vector3(1, 1, 1) }, uT: { value: 0 }, uFade: { value: 1 }, uSeed: { value: 0 },
    uNear: { value: new THREE.Vector2(...near) }, uWS: { value: 1 }, uNearOn: { value: 0 }, uCov: { value: 1 }, uHB: { value: hb }, uDS: { value: 0 }, uQ: { value: 1 }, uOc: { value: 1 }, uQG: { value: 1 } }, uniforms);
  let id = FS_ID.get(body); if (!id) FS_ID.set(body, id = FS_ID.size + 1);
  const key = 'V' + id + JSON.stringify(defines);
  if (!(defines.STEPS > 9)) qg = 0;   // 手機版步數本來就在下限、不會再降 → 不必補亮度
  let v = poolGet(key);
  if (v) { resetU(v.u, u); v.u._qg = qg; resetMesh(v.mesh, order); return v; }
  u._qg = qg;   // 品質最低時補多少亮度（各特效在 DGX 量出來的：步數降到 0.4 倍時變暗的比例）
  const mat = new THREE.ShaderMaterial({
    uniforms: u, defines, vertexShader: VS, fragmentShader: COMMON + CORE + body + MAIN,
    transparent: true, depthWrite: false, side: THREE.BackSide,
    blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
  });
  const mesh = new THREE.Mesh(BOX, mat); mesh.frustumCulled = false; mesh.renderOrder = order; viewHook(mesh, u);
  const setBox = (min, max) => { u.uC.value.addVectors(min, max).multiplyScalar(.5); u.uH.value.subVectors(max, min).multiplyScalar(.5); };
  v = { mesh, mat, u, setBox, _fs: mat.fragmentShader, _in: false };
  v.free = () => poolPut(key, v, () => {});   // 用完收回池子（取代以前的 mat.dispose()）；池子滿了就直接丟掉、不呼叫 mat.dispose()：
  //   重用過的材質身上掛著好幾種場景狀態（燈數不同）的著色器，一釋放那些著色器會跟著被刪 → 下次要重編（DGX 實測雷火流星雨每放一次多 3 個著色器）。材質本身沒有 GPU 資源，丟給 GC 即可
  return v;
}
function qDefs(mobile, steps, stepsM, extra = {}) { return Object.assign({ JIT: '0.35', STEPS: mobile ? stepsM : steps, OCT_W: mobile ? 3 : 4, OCT_F: mobile ? 1 : 2 }, mobile ? {} : { CORE2: 1 }, extra); }

// ───────────────────────── fx1：地面焦痕（貼地網格，2026-12-10 追加「允許地面效果」）─────────────────────────
//   一張貼地的方片（離地 0.012、polygonOffset 不閃）：不規則燒黑的焦土＋邊緣一圈灰＋還在發光、慢慢冷卻的餘燼裂紋（黃→橘→暗紅→熄）、冷掉後浮出白灰屑
//   全模組共用一個著色器（沒有 define → 只多 1 個 program）；手機用 uLo 跳過細的第二層裂紋／灰屑（同一個 program）；用物件池重用
//   畫在特效本體之前（renderOrder 1）：火焰、地面受光疊在焦痕上面；不寫深度 → 不會擋到怪物或特效
const GQUAD = new THREE.PlaneGeometry(2, 2).rotateX(-Math.PI / 2);
const GS_VS = /* glsl */`varying vec2 vP; void main(){ vP=position.xz; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
const GS_FS = /* glsl */`
uniform float uA,uF,uHot,uEmb,uSeed,uLo; varying vec2 vP;
float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
  return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
float rdg(float n,float k){ return pow(max(1.-abs(n*2.-1.),0.),k); }
void main(){
  float r=length(vP); if(r>1.||uA<.003) discard;
  float n=vn(vec3(vP*2.3,uSeed))*.62+vn(vec3(vP*5.2,uSeed+4.))*.38;
  float E=uF*(.74+.3*n);                                       // 燒到哪裡：邊界不規則（不是一個圓）
  float burn=smoothstep(E,E*.62,r);                            // 焦黑（中間最黑）
  float det=vn(vec3(vP*11.,uSeed+3.));
  float soot=burn*(.72+.28*det);
  float ash=smoothstep(E*.55,E*.9,r)*smoothstep(E*1.22,E*.97,r)*(.45+.55*vn(vec3(vP*16.,uSeed+7.)));   // 邊緣一圈灰（斑駁）
  // 餘燼裂紋：兩層稜線雜訊（大裂縫＋細裂縫），只在焦土裡面
  float c1=rdg(vn(vec3(vP*4.4,uSeed+13.))*.8+vn(vec3(vP*9.,uSeed+19.))*.2,13.);
  float c2=uLo>.5?0.:rdg(vn(vec3(vP*13.,uSeed+21.)),18.)*.45*smoothstep(.45,.75,vn(vec3(vP*3.,uSeed+25.)));   // 細裂縫只在一塊塊地方（不然像電路板）
  float crack=max(c1,c2)*smoothstep(E*.98,E*.35,r);
  // 溫度：整體冷卻（uEmb）× 斑駁的熱點（同一片地有的地方先冷）＋剛燒時中心更燙（uHot）
  float heat=clamp(uEmb*(.45+.75*vn(vec3(vP*1.7,uSeed+31.)))+uHot*exp(-r*r*3.5)*.45,0.,1.25);
  vec3 hc=mix(vec3(.42,.045,.01),vec3(1.,.36,.05),smoothstep(.18,.62,heat));
  hc=mix(hc,vec3(1.,.74,.34),smoothstep(.85,1.2,heat));
  float cm=crack*smoothstep(.06,.35,heat);                     // 冷了裂縫就熄
  float coal=uLo>.5?0.:smoothstep(.68,.9,vn(vec3(vP*7.5,uSeed+41.)))*burn*heat*.22;   // 一小塊一小塊還紅著的炭
  vec3 em=hc*(cm*heat*1.9+coal);
  float fl=uLo>.5?0.:smoothstep(.8,.9,vn(vec3(vP*26.,uSeed+51.)))*burn*(1.-smoothstep(.1,.5,heat))*.5;   // 冷掉後浮出的白灰屑
  float sa=soot*.84, aa=ash*.36*(1.-sa), fa=fl*(1.-sa*.3);
  vec3 col=vec3(.022,.018,.015)*sa+vec3(.34,.32,.29)*aa+vec3(.5,.48,.45)*fa*.4+em;
  float a=sa+aa+fa*.2;
  gl_FragColor=vec4(col,clamp(a,0.,1.))*uA;
}`;
function makeScorch(mobile, seed) {
  const u = { uA: { value: 0 }, uF: { value: 1 }, uHot: { value: 0 }, uEmb: { value: 0 }, uSeed: { value: (seed * 3.17) % 23 }, uLo: { value: mobile ? 1 : 0 } };
  let s = poolGet('G');
  if (s) { resetU(s.u, u); resetMesh(s.mesh, 1); }
  else {
    const mat = new THREE.ShaderMaterial({ uniforms: u, vertexShader: GS_VS, fragmentShader: GS_FS, transparent: true, depthWrite: false, depthTest: true,
      blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
    const mesh = new THREE.Mesh(GQUAD, mat); mesh.frustumCulled = false; mesh.renderOrder = 1;
    s = { mesh, mat, u, _fs: mat.fragmentShader, _in: false };
    s.free = () => poolPut('G', s, () => {});
  }
  s.mesh.visible = false;
  return s;
}
// up＝本物件座標的上方；h＝地面高度（沿 up）；R＝焦痕半徑；a＝整體淡入淡出；f＝燒到多遠（0～1）；hot＝剛燒的中心熱度；emb＝餘燼溫度（1→0 冷卻）
function setScorch(s, up, h, R, a, f, hot, emb) {
  const m = s.mesh; m.visible = a > .003 && f > .01 && R > 1e-3; if (!m.visible) return;
  m.quaternion.setFromUnitVectors(WUP, up); m.position.copy(up).multiplyScalar(h + .012); m.scale.set(R, 1, R);
  const u = s.u; u.uA.value = Math.min(1, a); u.uF.value = Math.min(1, f); u.uHot.value = hot; u.uEmb.value = emb;
}

// ───────────────────────── 火星／碎屑（GPU 算位置，不閃爍） ─────────────────────────
const SPARK_VS = /* glsl */`
attribute vec4 aR; attribute vec4 aS;
uniform float uT,uLife,uSize,uStretch,uSpd,uGrav,uRad,uLen,uDelay,uSc,uMaxL,uFloor;
uniform vec3 uUp,uDir; uniform vec2 uNear; uniform float uNearOn;
varying vec2 vUv; varying float vA; varying float vHeat; varying float vF;
vec3 rndDir(vec4 r){ float z=r.y*2.-1.; float a=r.z*6.2832; float s=sqrt(max(1.-z*z,0.)); return vec3(s*cos(a),z,s*sin(a)); }
vec3 perpA(vec3 u){ return normalize(cross(u,vec3(.31,.17,.93))); }
void main(){
  vec3 pos=vec3(0.), vel=vec3(0.,1.,0.); float lf=0., a=1.;
  vec3 ua=perpA(uUp), ub=cross(uUp,ua);
#if MODE==0
  // 元素球的火星：沿火焰方向往上竄（循環）
  float ph=fract(uT*uSpd*(.55+.7*aS.x)+aR.w); lf=ph;
  vec3 d0=normalize(rndDir(aR)+uUp*.9);
  float sw=sin(ph*5.+aS.y*6.28)*.06*ph;
  pos=d0*uRad*(1.+.2*aS.z)+uUp*ph*uLen+ua*sw+ub*cos(ph*4.+aS.y*9.)*.04*ph;
  vel=uUp*uLen*uSpd+d0*.15; a=sin(3.1416*ph);
#elif MODE==1
  // 爆炸：往外噴、受重力、減速（單次）
  float tt=max(uT-aS.w*uDelay,0.); float life=uLife*(.45+.55*aS.x); lf=tt/life;
  vec3 d0=rndDir(aR); float sp=uSpd*(.35+.9*aS.y);
  float k=2.6; float tr=sp*(1.-exp(-k*tt))/k;
  pos=d0*(uRad*(.3+.7*aS.z)+tr)-uUp*uGrav*tt*tt*.5;
  vel=d0*sp*exp(-k*tt)-uUp*uGrav*tt; a=(uT<aS.w*uDelay)?0.:pow(max(1.-lf,0.),1.3);
  float fh=dot(pos,uUp)-uFloor; if(fh<0.){ pos-=uUp*fh; vel-=uUp*dot(vel,uUp); }
#elif MODE==2
  // 火柱：繞著柱身往上捲（循環）
  float ph=fract(uT*uSpd*(.6+.6*aS.x)+aR.w); lf=ph;
  float ang=aR.z*6.2832+ph*(2.+aS.y*3.); float rr=uRad*(.5+.9*aR.y)*(1.+ph*.4);
  pos=ua*cos(ang)*rr+ub*sin(ang)*rr+uUp*ph*uLen;
  vel=uUp*uLen*uSpd+(-ua*sin(ang)+ub*cos(ang))*rr*3.; a=sin(3.1416*ph)*step(ph*uLen,uLife);
#elif MODE==3
  // 漩渦：沿龍捲壁面螺旋往中心收（循環）
  float ph=fract(uT*uSpd*(.6+.6*aS.x)+aR.w); lf=ph;
  float hh=aR.y*uLen; float rr=uRad*(.25+.75*pow(aR.y,1.2))*(1.15-ph*.8)+.04;
  float ang=aR.z*6.2832+ph*(5.+aS.y*3.)+uT*2.;
  pos=ua*cos(ang)*rr+ub*sin(ang)*rr+uUp*hh*(1.-ph*.35);
  vel=(-ua*sin(ang)+ub*cos(ang))*rr*8.-(ua*cos(ang)+ub*sin(ang))*1.5; a=sin(3.1416*ph);
#else
  // 拖尾掉落的火星：往 -dir 落後（循環）
  float ph=fract(uT*uSpd*(.6+.8*aS.x)+aR.w); lf=ph;
  vec3 d0=rndDir(aR);
  pos=d0*uRad*(.6+.6*aS.z)-uDir*ph*uLen*(.6+.6*aS.y)+d0*ph*uLen*.18-uUp*ph*ph*uGrav;
  vel=-uDir*uLen*uSpd+d0*.3; a=sin(3.1416*min(ph*1.6,1.))*(1.-ph*.3);
#endif
  vHeat=clamp(1.-lf*.9,0.,1.)*(.7+.3*aR.x);
  vA=(lf<0.||lf>1.)?0.:a*(.6+.4*aS.z);
  // V0.1.28 PX1：火星改成「在 3D 空間沿速度方向拉長的橢球」（以前是在螢幕平面上展開、永遠面向鏡頭的光片；從側面／上面看會扁）
  float spd=length(vel); vec3 ax=spd>1e-5?vel/spd:uUp; vec3 b1=normalize(cross(ax,abs(ax.y)<.9?vec3(0.,1.,0.):vec3(1.,0.,0.))); vec3 b2=cross(ax,b1);
  float sz=uSize*(.6+.7*aS.y); float len=sz+min(spd*uStretch,sz*uMaxL);
  vec3 lp=pos+ax*position.y*len+b1*position.x*sz+b2*position.z*sz;
  vec4 mv=modelViewMatrix*vec4(lp,1.);
  vec3 nv=normalize(normalMatrix*(ax*position.y/max(len,1e-5)+b1*position.x/sz+b2*position.z/sz));
  vF=abs(dot(nv,normalize(-mv.xyz)));                          // 正對鏡頭的那面最亮（立體的亮芯）
  vUv=position.xy*2.;
  if(uNearOn>.5&&uNear.y>0.&&projectionMatrix[3][3]<.5) vA*=smoothstep(uNear.x,uNear.y,length(mv.xyz));
  gl_Position=vA<=0.?vec4(2.,2.,2.,1.):projectionMatrix*mv;
}`;
const SPARK_FS = /* glsl */`
varying vec2 vUv; varying float vA; varying float vHeat; varying float vF;
void main(){
  float d=1.-vF*vF; float a=exp(-d*3.5)*vA; if(a<.004) discard;
  vec3 c=mix(vec3(1.,.32,.04),vec3(1.,.8,.45),vHeat);   // V0.1.28 PX1：最熱的火星偏金黃（以前近白，森林 L>80 超標）
  c=mix(c,vec3(1.,1.,.92),exp(-d*12.)*vHeat*.4);   // V0.1.28 PX1：白芯收斂（森林 L>80 ≤ 5%）
  gl_FragColor=vec4(c*a*1.15,a*.85);
}`;
// 效能：火星／碎屑的基本形狀（二十面體、八面體）只算一次，每組粒子從這裡複製頂點（以前每次施放都重新細分一顆二十面體）
const BASE_GEO = {};
function baseGeo(kind) { return BASE_GEO[kind] || (BASE_GEO[kind] = kind === 'oct' ? new THREE.OctahedronGeometry(1, 0) : new THREE.IcosahedronGeometry(0.5, kind === 'ico0' ? 0 : 1)); }
// 每顆粒子的亂數（依種子）：重用池子裡的幾何時只重填這兩個陣列再上傳
function fillRand(g, R, count) { const a = g.attributes.aR, s = g.attributes.aS, aR = a.array, aS = s.array; for (let i = 0; i < count * 4; i++) { aR[i] = R(); aS[i] = R(); } a.needsUpdate = true; s.needsUpdate = true; }
function makeSparks({ mob = false, count, mode, seed = 1, order = 12, size = .012, stretch = .03, spd = 1, life = 1, grav = 0, rad = .3, len = .5, delay = 0, maxL = 9 }) {
  if (mob) count = Math.max(2, Math.ceil(count / 2));   // V0.1.28 PX1：手機數量減半、最簡二十面體（20 面）   /* 立體：每顆火花是一顆橢球，不是平面方片 */
  const u = { uT: { value: 0 }, uLife: { value: life }, uSize: { value: size }, uStretch: { value: stretch }, uSpd: { value: spd }, uGrav: { value: grav }, uRad: { value: rad }, uLen: { value: len }, uDelay: { value: delay }, uSc: { value: 1 }, uMaxL: { value: maxL }, uFloor: { value: -99 }, uUp: { value: new THREE.Vector3(0, 1, 0) }, uDir: { value: new THREE.Vector3(1, 0, 0) }, uNear: { value: new THREE.Vector2(0, 0) }, uNearOn: { value: 0 } };
  const key = 'S' + (mob ? 1 : 0) + '|' + mode + '|' + count, R = rng(seed * 97 + mode * 13 + 5);
  let s = poolGet(key);
  if (s) { fillRand(s.mesh.geometry, R, count); resetU(s.u, u); resetMesh(s.mesh, order); return s; }
  const g = new THREE.InstancedBufferGeometry(), pl = baseGeo(mob ? 'ico0' : 'ico1');
  g.index = pl.index ? pl.index.clone() : null; g.setAttribute('position', pl.attributes.position.clone());
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4)); g.setAttribute('aS', new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4)); g.instanceCount = count;
  fillRand(g, R, count);
  const mat = new THREE.ShaderMaterial({ uniforms: u, defines: { MODE: mode }, vertexShader: SPARK_VS, fragmentShader: SPARK_FS, side: THREE.DoubleSide, transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor });
  const mesh = new THREE.Mesh(g, mat); mesh.frustumCulled = false; mesh.renderOrder = order; nearOnHook(mesh, u);
  s = { mesh, mat, u, _fs: mat.fragmentShader, _in: false };
  s.dispose = () => poolPut(key, s, () => g.dispose());   // 收回池子（池子滿了只釋放幾何；材質不 dispose，理由見 volMesh）
  return s;
}

// 立體發亮碎屑（八面體，會翻滾、受重力）
const DEB_VS = /* glsl */`
attribute vec4 aR; attribute vec4 aS;
uniform float uT,uLife,uSpd,uGrav,uRad,uSize,uFloor; uniform vec3 uUp; uniform vec2 uNear; uniform float uNearOn;
varying vec3 vN; varying float vLf; varying float vHot;
vec3 rndDir(vec4 r){ float z=r.y*2.-1.; float a=r.z*6.2832; float s=sqrt(max(1.-z*z,0.)); return vec3(s*cos(a),z,s*sin(a)); }
mat3 rotAx(vec3 a,float t){ a=normalize(a); float c=cos(t),s=sin(t),o=1.-c;
  return mat3(c+a.x*a.x*o, a.y*a.x*o+a.z*s, a.z*a.x*o-a.y*s, a.x*a.y*o-a.z*s, c+a.y*a.y*o, a.z*a.y*o+a.x*s, a.x*a.z*o+a.y*s, a.y*a.z*o-a.x*s, c+a.z*a.z*o); }
void main(){
  float tt=uT; float life=uLife*(.55+.45*aS.x); vLf=tt/life; vHot=aS.z;
  vec3 d0=normalize(rndDir(aR)+uUp*.35); float sp=uSpd*(.5+.8*aS.y);
  float k=1.6; vec3 c=d0*(uRad+sp*(1.-exp(-k*tt))/k)-uUp*uGrav*tt*tt*.5;
  float fh=dot(c,uUp)-uFloor; if(fh<0.) c-=uUp*fh;
  mat3 R=rotAx(vec3(aR.x-.5,aS.w-.5,aR.y-.4)+.01,tt*(4.+8.*aS.w)+aR.w*6.);
  vec3 sc=vec3(.6+.6*aR.w,1.+.9*aS.x,.7+.5*aS.y)*uSize*(1.-.5*clamp(vLf,0.,1.));
  if(uNearOn>.5&&uNear.y>0.&&projectionMatrix[3][3]<.5) sc*=smoothstep(uNear.x,uNear.y,length((modelViewMatrix*vec4(c,1.)).xyz));   // V0.1.28 PX1：近鏡頭縮小
  vec3 p=R*(position*sc); vN=normalize(normalMatrix*(R*normal));
  gl_Position=vLf>=1.?vec4(2.,2.,2.,1.):projectionMatrix*modelViewMatrix*vec4(c+p,1.);
}`;
const DEB_FS = /* glsl */`
varying vec3 vN; varying float vLf; varying float vHot;
void main(){
  float l=clamp(dot(normalize(vN),normalize(vec3(.3,.8,.5)))*.5+.5,0.,1.);
  float h=clamp(1.-vLf,0.,1.);
  // fx1：大部分是黑色岩塊（上面受天光、下面被火照成暗橘），只有約 3 成是燒紅的
  vec3 rock=vec3(.075,.062,.052)*(.35+.9*l)+vec3(.45,.13,.03)*(1.-l)*h*.6;
  vec3 hot=mix(vec3(1.,.4,.06),vec3(1.,.85,.45),h*vHot)*(.45+.75*l);
  vec3 col=mix(rock,mix(rock,hot,smoothstep(.0,.55,h)),step(.68,vHot));
  float a=smoothstep(1.,.75,vLf);
  gl_FragColor=vec4(col*a,a);
}`;
function makeDebris({ mob = false, count, seed = 1, order = 13, size = .03, spd = 1.5, life = .6, grav = 2, rad = .1 }) {
  if (mob) count = Math.max(2, Math.ceil(count / 2));
  const u = { uT: { value: 0 }, uLife: { value: life }, uSpd: { value: spd }, uGrav: { value: grav }, uRad: { value: rad }, uSize: { value: size }, uFloor: { value: -99 }, uUp: { value: new THREE.Vector3(0, 1, 0) }, uNear: { value: new THREE.Vector2(0, 0) }, uNearOn: { value: 0 } };
  const key = 'D' + count, R = rng(seed * 31 + 7);
  let s = poolGet(key);
  if (s) { fillRand(s.mesh.geometry, R, count); resetU(s.u, u); resetMesh(s.mesh, order); return s; }
  const base = baseGeo('oct');
  const g = new THREE.InstancedBufferGeometry(); g.index = base.index ? base.index.clone() : null; g.setAttribute('position', base.attributes.position.clone()); g.setAttribute('normal', base.attributes.normal.clone());
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4)); g.setAttribute('aS', new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4)); g.instanceCount = count;
  fillRand(g, R, count);
  const mat = new THREE.ShaderMaterial({ uniforms: u, vertexShader: DEB_VS, fragmentShader: DEB_FS, transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor });
  const mesh = new THREE.Mesh(g, mat); mesh.frustumCulled = false; mesh.renderOrder = order; nearOnHook(mesh, u);
  s = { mesh, mat, u, _fs: mat.fragmentShader, _in: false };
  s.dispose = () => poolPut(key, s, () => g.dispose());   // 收回池子（池子滿了只釋放幾何；材質不 dispose，理由見 volMesh）
  return s;
}

// ───────────────────────── 火球（元素球／子彈／隕石共用） ─────────────────────────
const FLAMEBALL = /* glsl */`
uniform float uRc,uShell,uReach,uNs,uNa,uSpd,uDen,uHot,uGlow,uGlowR,uCsc,uSmoke,uFv,uFront,uLift,uTaper;
uniform vec3 uWup;
uniform vec3 uUp; uniform mat3 uRot;
float gSL=0.;
float flame(vec3 p,out float heat,out float smk){
  vec3 u=uUp; float h=dot(p,u); vec3 lat=p-u*h;
  float R0=uRc+uShell;
  float hs=h>0.?h*R0/(R0+uReach):h;
  float upn=h/max(length(p),1e-4);
  float tap=1.+max(h,0.)/(R0+uReach)*uTaper;
  float dg=length(lat*tap+u*hs), ls=uLift*smoothstep(-.25,1.,upn), fw=uShell*(.62+.38*smoothstep(-1.,.4,upn));
  smk=0.; heat=0.;
#ifdef SMOKE
#define FCUT -.9
#else
#define FCUT -.1
#endif
  // 效能：先用雜訊的最大值估這一點「最多」能有多少火，一定沒有就不算雜訊（結果跟原本完全一樣；火舌只往上竄，旁邊、下面大部分取樣點都在這裡結束）
  if(1.-(dg-(LICK_MAX-.45)*uShell*.7-ls*(.25+LICK_MAX)-uRc)/fw<=FCUT) return 0.;
  vec3 a=perpA(u); vec3 b=cross(u,a);
  vec3 q=vec3(dot(p,a)*uNs,dot(p,b)*uNs,h*uNa-uT*uSpd)+uSeed;
  float n=lick(q)*1.15;
  float lift=ls*(.25+n);
  float d=dg-(n-.45)*uShell*.7-lift;
  float f=1.-(d-uRc)/fw;
  if(f<=FCUT) return 0.;
  float v=f*uFv+(n-.64)*1.5-.04;
  heat=clamp(f*.6+n*.5,0.,1.3)*uHot;
#ifdef SMOKE
  // 拖尾外圍的煙：只在火焰後段
  float tail=smoothstep(R0*1.,R0*2.6,h)*smoothstep(uReach+R0*1.2,uReach*.45,h);   // fx1：煙在拖尾末端慢慢散掉（不會被外框切出一條直邊）
  float fo=f+(n-.5)*.6; smk=smoothstep(-.95,-.5,fo)*smoothstep(-.05,-.35,fo)*tail*uSmoke*smoothstep(-.35,.6,dot(normalize(lat+vec3(1e-4)),uWup));
  gSL=smoothstep(-.7,-.15,fo)*(1.-smoothstep(R0*1.,R0*5.,h));   // fx1：貼著火的煙被火照亮
#endif
  return smoothstep(0.,.8,v);
}
void effect(vec3 ro,vec3 rd,float t0,float t1,inout vec4 acc){
  float R0=uRc+uShell;
#ifdef SMOKE
  float Re=R0*1.9;
#else
  float Re=R0+uShell*.6+uLift*1.25;
#endif
  float ea=Re+uReach*.5; float el=Re*ea/sqrt(max(ea*ea-uReach*uReach*.25,1e-4));
  vec2 eh=ellHit(ro,rd,uUp*uReach*.5,uUp,ea,el);
  float a0=max(t0,eh.x), a1=min(t1,eh.y);
  vec2 cs=sphHit(ro,rd,vec3(0.),uRc);
  float tc=cs.x; bool done=!(cs.y>0.&&cs.x>0.&&cs.x<1e8);
  if(!done){ float zc=(cs.y-cs.x)/(2.*uRc); a1=min(a1,tc+(cs.y-tc)*mix(1.,.2,smoothstep(.45,.8,zc))); }   // 核心後面幾乎看不到：步進集中在前面
  if(a1>a0){
    int ns=stepN(STEPS);
    float dt=(a1-a0)/float(ns); float t=a0+dt*ign(gl_FragCoord.xy);
    for(int i=0;i<ns;i++){ gNK=nearK(t);
      if(!done&&t>tc){
#ifdef ROCK
        gNK=nearK(tc); addP(acc,rockCore(ro+rd*tc,vec3(0.),uRc,rd,uRot,uT));
#else
        gNK=nearK(tc); addP(acc,fireCore(ro+rd*tc,vec3(0.),uRc,rd,uRot,uT,uHot,uCsc));
#endif
        done=true; }
      if(acc.a>.985) break;
      vec3 pp=ro+rd*t; float ht,sm; float d=flame(pp,ht,sm);
      float fc=max(dot(normalize(pp),-rd),0.); d*=mix(1.,uFront,fc*fc);
      if(d>.002) addS(acc,ramp(ht)*1.08,1.-exp(-d*dt/uShell*uDen));
#ifdef SMOKE
      if(sm>.002) addS(acc,smokeC(gSL),1.-exp(-sm*dt/uShell*1.1));
#endif
      t+=dt;
    }
  }
  if(!done){
#ifdef ROCK
    gNK=nearK(tc); addP(acc,rockCore(ro+rd*tc,vec3(0.),uRc,rd,uRot,uT));
#else
    gNK=nearK(tc); addP(acc,fireCore(ro+rd*tc,vec3(0.),uRc,rd,uRot,uT,uHot,uCsc));
#endif
  }
  // 暖色光暈
  float tm=max(-dot(ro,rd),0.); float dm=length(ro+rd*tm);
  float g=exp(-max(dm-uRc,0.)/uGlowR*2.6)*smoothstep(uRc+uGlowR,uRc+uGlowR*.3,dm)*uGlow; g*=nearK(tm);
  acc.rgb+=(1.-acc.a)*vec3(1.,.45,.1)*g*.6; acc.a+=(1.-acc.a)*g*.1;
}`;
function makeFlameball(P, mobile, seed, extraDefs = {}, order = 10) {
  const v = volMesh(FLAMEBALL, {
    order, near: P.near || [0, 0], hb: P.hb ?? 1, qg: .05, defines: qDefs(mobile, P.steps || 14, P.stepsM || 8, extraDefs),
    uniforms: {
      uRc: { value: P.rc }, uShell: { value: P.shell }, uReach: { value: P.reach }, uNs: { value: P.ns }, uNa: { value: P.na }, uSpd: { value: P.spd },
      uDen: { value: P.den }, uHot: { value: 1 }, uGlow: { value: P.glow }, uGlowR: { value: P.glowR }, uCsc: { value: P.csc || 1 }, uSmoke: { value: P.smoke || 0 }, uFv: { value: P.fv || .95 }, uFront: { value: P.front ?? .18 }, uLift: { value: P.lift || 0 }, uTaper: { value: P.taper ?? 1.4 },
      uUp: { value: new THREE.Vector3(0, 1, 0) }, uWup: { value: new THREE.Vector3(0, 1, 0) }, uRot: { value: new THREE.Matrix3() },
    },
  });
  v.u.uSeed.value = (seed * 7.31) % 50;
  const mn = new THREE.Vector3(), mx = new THREE.Vector3(), ctr = new THREE.Vector3();
  const smokeK = extraDefs.SMOKE ? 1.9 : 1, padK = extraDefs.SMOKE ? 0 : .6;
  v.fit = () => { // 依目前形狀算 AABB
    const u = v.u.uUp.value, rc = v.u.uRc.value, L = v.u.uLift.value, R0 = (rc + v.u.uShell.value) * smokeK + v.u.uShell.value * padK + L * .85, re = v.u.uReach.value;   // 火舌只往上竄：兩側留 0.85、上面 1.25、下面 0.25 倍（以前四面八方都留 1.25，要算的範圍多出快一倍）
    const ra = R0 + re * .5, rl = R0 * ra / Math.sqrt(Math.max(ra * ra - re * re * .25, 1e-4)); ctr.copy(u).multiplyScalar(re * .5);
    const G = rc + v.u.uGlowR.value + .01;
    for (const k of XYZ) {
      const e = Math.sqrt(ra * ra * u[k] * u[k] + rl * rl * (1 - u[k] * u[k])) + .01;
      const up = Math.max(0, u[k]), dn = Math.max(0, -u[k]);
      mn[k] = Math.min(ctr[k] - e - L * .4 * dn + L * .6 * up, -G); mx[k] = Math.max(ctr[k] + e + L * .4 * up - L * .6 * dn, G);
    }
    v.setBox(mn, mx);
  };
  v.fit();
  return v;
}
const _e = new THREE.Euler(), _m4 = new THREE.Matrix4();
function spinMat(m3, t, sp = .5, tilt = .35) { _e.set(tilt, t * sp, 0, 'YXZ'); _m4.makeRotationFromEuler(_e); m3.setFromMatrix4(_m4); }

// 元素物件的環境特效：往上飄的半透明熱氣絲、偶爾往上竄的小火苗、周圍淡淡的暖光
const HEATENV = /* glsl */`
uniform vec3 uUp,uB0,uB1; uniform float uRc,uFly,uGlowA;
float hh1(float x){ return fract(sin(x*12.9898+uSeed)*43758.5453); }
void field(vec3 p,out float d,out float fl,out float flh){
  float h=dot(p,uUp); vec3 lat=p-uUp*h; float rl=length(lat);
  vec3 a=perpA(uUp), b=cross(uUp,a);
  // 熱氣絲：細薄、擺動、往上飄
  vec2 l2=vec2(dot(lat,a),dot(lat,b));
  l2+=vec2(sin(h*3.1-uT*1.4),cos(h*2.7-uT*1.2))*.07*h;
  vec3 q=vec3(l2*4.5,h*1.3-uT*.9)+uSeed;
  float env=smoothstep(uRc*.75,uRc*1.25,h)*smoothstep(1.55,.75,h)*smoothstep(.3+.2*h,.05,rl);
  float n=env>0.?rdg(vn(q),6.)*(.55+.45*vn(q*2.1+3.)):0.;   // 效能：熱氣範圍外不算雜訊（結果一樣）
  d=n*env*(1.-uFly);
  // 偶爾一小團往上竄的火苗
  fl=0.; flh=0.;
  for(int i=0;i<2;i++){
    float ph=uT*.42+float(i)*.5; float id=floor(ph)+float(i)*17.; ph=fract(ph);
    float on=step(.4,hh1(id));
    vec3 c=uUp*(uRc+.04+ph*.8)+(a*(hh1(id*3.1)-.5)+b*(hh1(id*5.7)-.5))*uRc*.9;
    float rr=.1*(1.-ph*.6)*(.7+.6*hh1(id*9.3));
    vec3 dp=p-c; float up=dot(dp,uUp); float dd=length(dp-uUp*up*(up>0.?.72:.3))/rr*(1.+max(up,0.)/rr*.12);   // 往上拉長、上端變尖的火苗
    if(on<.5||dd>=1.4) continue;   // 效能：這顆火苗沒出現、或這一點離它太遠（雜訊最多只能補 0.4）→ 不算雜訊（結果一樣）
    float v=on*(1.-ph*ph)*smoothstep(1.,.2,dd+(vn(p*18.-uUp*uT*5.)-.5)*.8);
    if(v>fl){ fl=v; flh=.45+.6*(1.-dd)*(1.-ph); }
  }
  fl*=(1.-uFly);
}
void effect(vec3 ro,vec3 rd,float t0,float t1,inout vec4 acc){
  vec2 sb=boxHit(ro,rd,uB0,uB1); float a0=max(sb.x,t0), a1=min(sb.y,t1);
  if(a1>a0&&uFly<.98){
    int ns=stepN(STEPS);
    float dt=(a1-a0)/float(ns); float t=a0+dt*ign(gl_FragCoord.xy);
    for(int i=0;i<ns;i++){ gNK=nearK(t);
      float d,fl,fh; field(ro+rd*t,d,fl,fh);
      if(fl>.003) addS(acc,ramp(fh)*1.05,1.-exp(-fl*dt*28.));
      if(d>.003) addS(acc,mix(smokeC(.7-dot(ro+rd*t,uUp)*.5),vec3(1.,.6,.3),.25),1.-exp(-d*dt*4.));   // fx1：火上方是被照亮的薄煙＋熱氣，不是發白的光絲
      t+=dt;
    }
  }
  // 周圍的暖色光暈（打在周圍空氣上）
  float tm=max(-dot(ro,rd),0.); float dm=length(ro+rd*tm);
  float g=exp(-dm/.5)*uGlowA*smoothstep(uH.x*.98,uH.x*.45,dm); g*=nearK(tm);
  acc.rgb+=(1.-acc.a)*vec3(1.,.5,.15)*g*.32; acc.a+=(1.-acc.a)*g*.06;
}`;
function makeHeatEnv(mobile, seed) {
  const v = volMesh(HEATENV, { order: 9, defines: qDefs(mobile, 12, 6), uniforms: { uUp: { value: new THREE.Vector3(0, 1, 0) }, uB0: { value: new THREE.Vector3() }, uB1: { value: new THREE.Vector3() }, uRc: { value: .33 }, uFly: { value: 0 }, uGlowA: { value: 1 } } });
  v.u.uSeed.value = seed * 1.7 % 20;
  v.setBox(new THREE.Vector3(-1.25, -1.25, -1.25), new THREE.Vector3(1.25, 1.6, 1.25));
  const b0 = v.u.uB0.value, b1 = v.u.uB1.value;
  v.fitSub = (u) => { for (const k of XYZ) { const p0 = u[k] * .2, p1 = u[k] * 1.55, r = .5 * Math.sqrt(Math.max(0, 1 - u[k] * u[k])) + .02; b0[k] = Math.min(p0, p1) - r; b1[k] = Math.max(p0, p1) + r; } };
  v.fitSub(v.u.uUp.value);
  return v;
}

// 1. 元素物件（手上那顆）
export function createOrb(opts = {}) {
  const { mobile = false, seed = 1, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const P = { rc: .2, shell: .16, reach: .16, lift: .42, ns: 6, na: 3.4, spd: 4.2, den: .8, glow: 1, glowR: .26, steps: 22, stepsM: opts.stepsM ?? 7, hb: opts.hb ?? 1 };   /* 手機步數 10 → 7（火舌拉長後要算的範圍變大，量到每格多 5 成） */   // 使用者：不要明顯的球體、要狂野 → 火心小、火舌長而亂
  const fb = makeFlameball(P, mobile, seed); obj.add(fb.mesh);
  const em = makeSparks({ mob: mobile, count: mobile ? 12 : 38, mode: 0, seed, order: 11, size: .015, stretch: .02, spd: .4, rad: .3, len: .95 });
  const env = makeHeatEnv(mobile, seed); fb.u._noCov = env.u._noCov = true; fb.u._ds = env.u._ds = 0;   // 2026-12-18：火球、火彈不壓淡、不降飽和（手機直式球離鏡頭近、佔畫面大時會被降成灰白色）
  obj.add(em.mesh, env.mesh);
  let age = 0, fly = 0; const upL = new THREE.Vector3(), dirL = new THREE.Vector3(), fl = new THREE.Vector3();
  return {
    obj,
    update(t, dt, state = {}) {
      age += dt || 0;
      fly += ((state.flying ? 1 : 0) - fly) * Math.min(1, (dt || 0) * 7);
      toLocal(fb.mesh, WUP, upL);
      if (state.dir) toLocal(fb.mesh, state.dir, dirL).negate(); else dirL.copy(upL);
      fl.copy(upL).multiplyScalar(1 - fly).addScaledVector(dirL, fly); if (fl.lengthSq() < 1e-6) fl.copy(dirL); fl.normalize();
      const heat = state.heat ?? 0;
      const pulse = .5 + .5 * Math.sin(age * 2.3) * Math.sin(age * 1.37 + 1);
      const u = fb.u; u.uT.value = age; u.uUp.value.copy(fl);
      u.uReach.value = P.reach + fly * .8; u.uLift.value = P.lift * (1 - .5 * fly) + .04 * pulse + heat * .08;
      u.uShell.value = P.shell + heat * .03;
      u.uNa.value = P.na / (1 + fly * 1.6); u.uSpd.value = P.spd + fly * 4;
      u.uHot.value = .97 + .06 * pulse + heat * .1;
      spinMat(u.uRot.value, age); fb.fit();
      em.u.uT.value = age; em.u.uUp.value.copy(fl); em.u.uLen.value = .95 - fly * .2; em.u.uSpd.value = .4 + fly * .6;
      const eu = env.u; eu.uT.value = age; eu.uUp.value.copy(upL); eu.uFly.value = fly; eu.uGlowA.value = (.85 + .3 * pulse + heat * .3) * (1 - .4 * fly); env.fitSub(upL);
      return true;
    },
    dispose() { fb.free(); em.dispose(); env.free(); },
  };
}

// 2. 子彈：小火球彈＋往後拉長的火舌
export function createBolt(opts = {}) {
  const { mobile = false, seed = 2, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const P = { rc: .085, shell: .06, reach: 1.0, ns: 24, na: 1.1, spd: 16, den: .9, glow: 1.1, glowR: .2, csc: .8, steps: 20, stepsM: 8, taper: 1.1, front: .5, near: nearOpt(opts, [.25, .6]), hb: opts.hb ?? 1 };
  P.smoke = .45;   // fx1：桌機版拖尾外圍加一層被火照亮的薄煙（手機不加，省一個著色器分支）
  const fb = makeFlameball(P, mobile, seed, mobile ? {} : { SMOKE: 1 }); obj.add(fb.mesh); fb.u._noCov = true; fb.u._ds = 0;   // 2026-12-18：同火球
  const sp = makeSparks({ mob: mobile, count: mobile ? 12 : 34, mode: 4, seed, order: 11, size: .009, stretch: .015, spd: 1.6, rad: .09, len: .9, grav: .05 });
  obj.add(sp.mesh);
  let age = 0; const dirL = new THREE.Vector3(), upL = new THREE.Vector3(), wd = new THREE.Vector3(1, 0, 0);
  if (opts.dir) wd.copy(opts.dir).normalize();
  return {
    obj,
    update(t, dt, state = {}) {
      age += dt || 0;
      if (state.dir) wd.copy(state.dir);
      toLocal(fb.mesh, wd, dirL); toLocal(fb.mesh, WUP, upL);
      const u = fb.u; u.uT.value = age; u.uUp.value.copy(dirL).negate();
      const grow = easeOut(age / .12); u.uReach.value = P.reach * (.25 + .75 * grow);
      spinMat(u.uRot.value, age * 3, 1.5); fb.fit(); u.uWup.value.copy(upL);
      sp.u.uT.value = age; sp.u.uDir.value.copy(dirL); sp.u.uUp.value.copy(upL);
      return true;
    },
    dispose() { fb.free(); sp.dispose(); },
  };
}

// 7. 天降火流星：岩心＋火焰＋很長的拖尾＋煙
export function createMeteor(opts = {}) {
  const { mobile = false, seed = 7, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  // V0.1.29：opts.from／opts.dur（obj 本身座標，主程式把 obj 放在落點）：沿路徑從天上砸到原點，到了回傳 false（爆炸由主程式做）；以前沒有下墜，隕石直接出現在落點
  const moving = !!opts.from, from = moving ? new THREE.Vector3().copy(opts.from) : null, DUR = Math.max(.05, opts.dur ?? opts.fallTime ?? .9);
  const head = new THREE.Group(); obj.add(head); if (moving) head.position.copy(from);
  const P = { rc: .26, shell: .22, reach: 2.6, ns: 8, na: 1.3, spd: 7, den: 1.6, glow: 1.1, glowR: .5, steps: 24, stepsM: 9, smoke: 1.25, taper: .55, lift: .06, front: .8, near: nearOpt(opts, [.8, 2]), hb: opts.hb ?? .86 };   // fx1：拖尾不再整條發白（亮度 ×0.86、火絲更碎）、煙更濃
  const fb = makeFlameball(P, mobile, seed, mobile ? { ROCK: 1 } : { ROCK: 1, SMOKE: 1 }); head.add(fb.mesh); fb.u._ds = .6;   // V0.1.28 PX1：直式時隕石本體／尾焰多降飽和
  const sp = makeSparks({ mob: mobile, count: mobile ? 20 : 64, mode: 4, seed, order: 11, size: .014, stretch: .02, spd: .9, rad: .28, len: 2.4, grav: .25 });
  head.add(sp.mesh);
  const deb = makeSparks({ mob: mobile, count: mobile ? 6 : 14, mode: 4, seed: seed + 3, order: 11, size: .03, stretch: .004, spd: .6, rad: .3, len: 1.6, grav: .4 });
  head.add(deb.mesh); const parts = [sp, deb]; setNear(parts, fb.u.uNear.value.toArray()); if (mobile) deb.mesh.visible = false;   // V0.1.28 PX1：手機省一個 draw call
  let age = 0; const dirL = new THREE.Vector3(), upL = new THREE.Vector3(), wd = new THREE.Vector3(.55, -1, .25).normalize();
  if (opts.dir) wd.copy(opts.dir).normalize(); else if (moving && from.lengthSq() > 1e-6) wd.copy(from).negate().normalize();
  return {
    obj,
    update(t, dt, state = {}) {
      age += dt || 0;
      if (state.dir) wd.copy(state.dir);
      if (moving) { const k = Math.min(1, age / DUR); head.position.copy(from).multiplyScalar(1 - k); if (k >= 1) return false; }
      toLocal(fb.mesh, wd, dirL); toLocal(fb.mesh, WUP, upL);
      const u = fb.u; u.uT.value = age; u.uUp.value.copy(dirL).negate();
      u.uReach.value = P.reach * (.3 + .7 * easeOut(age / .35));
      u.uHot.value = 1.04; spinMat(u.uRot.value, age * 2, 1.2, .6); fb.fit();
      u.uWup.value.copy(upL);
      for (const s of parts) { s.u.uT.value = age; s.u.uDir.value.copy(dirL); s.u.uUp.value.copy(upL); }
      return true;
    },
    dispose() { fb.free(); sp.dispose(); deb.dispose(); },
  };
}

// ───────────────────────── 爆炸／大範圍爆發 ─────────────────────────
const BURST = /* glsl */`
uniform float uK,uR,uW,uNs,uRm,uCore,uSmoke,uDen,uInner; uniform vec3 uCtr;
uniform vec3 uUp;
#ifdef NOVA
uniform float uRR,uRW,uRH,uRK,uGnd;
#endif
// 球殼火環：上半部較厚、火舌往上
void shellF(vec3 p0,out float d,out float heat,out float sm){
  vec3 p=p0-uCtr; float r=length(p); vec3 n=p/max(r,1e-4); float upn=dot(n,uUp);
  d=0.; heat=0.; sm=0.;
  // fx1：煙球比火球大一點、而且隨時間往上飄（煙往上竄，火留在原地）
  vec3 ps=p-uUp*uR*.4*uK; float rs=length(ps);
  float se=smoothstep(.0,.8,1.-abs((rs-uR*1.1)/(uW*1.6+uR*.24)))*uSmoke;
  // 效能：先用雜訊的最大值估這一點「最多」能有多少火／煙，一定沒有就不算雜訊（結果跟原本完全一樣）
  { float rr=r-uR, lo=-1.1*uW, hi=(RFBM_MAX-.5)*2.2*uW;
    float om=max(max(lo-rr,rr-hi),0.)/(uW*(1.+1.8*max(upn,0.)*RFBM_MAX));
    if(1.-om+(RFBM_MAX-.55)*1.3-uK*.5<=0.&&se<=.001) return; }
#ifdef NOVA
  float gcl=smoothstep(-.02,.08,dot(p0,uUp)); if(gcl<=0.) return;
#endif
  const mat3 RM=mat3(.8,.6,0.,-.48,.64,.6,.36,-.48,.8);
  vec3 q=RM*(p*uNs/uRm-uUp*uT*2.4)+uSeed;
  float nn=rfbm(q);
  float w=uW*(1.+1.8*max(upn,0.)*nn);
  float off=(r-uR-(nn-.5)*uW*2.2)/w;   // fx1：火團邊緣起伏更大（不是一顆圓球）
  float sh=1.-abs(off);
  float v=sh+(nn-.55)*1.3-uK*.5;
  d=smoothstep(0.,.7,v);
  if(d>0.){ float fil=rdg(vn(q*1.5+7.),5.);   // 效能：沒有火的地方用不到溫度 → 不算這層火絲
    heat=clamp(.22+sh*.45+nn*.55+fil*.4*sh-uK*.7,0.,1.35); }
  sm=se>.001?se*smoothstep(.32,.66,fbm(q*.5+3.))*(.55+.6*max(dot(normalize(ps),uUp),0.)):0.;
#ifdef NOVA
  d*=gcl; sm*=gcl;
#endif
}
#ifdef NOVA
// 地面火環：水平環＋往上竄的火舌＋往內的放射火絲＋中間的煙
void ringF(vec3 p,out float d,out float heat,out float sm){
  float h=dot(p,uUp); vec3 lat=p-uUp*h; float rl=length(lat);
  d=0.; heat=0.; sm=0.;
  float dr=(rl-uRR)/uRW;
  float sk=smoothstep(uRR*1.02,uRR*.3,rl)*smoothstep(uRR*.08,uRR*.3,rl)*smoothstep(.06,0.,abs(h-.015));   // 放射火絲出現的範圍
  float se=smoothstep(uRR*.85,uRR*.1,rl)*smoothstep(.3,0.,abs(h-.12))*uSmoke;
  // 效能：火環、放射火絲、煙三樣在這一點都一定沒有 → 不算雜訊（結果跟原本完全一樣）
  if(1.-length(vec2(dr,max(h,0.)/(uRH*(.25+RFBM_MAX*1.5))+max(-h,0.)/.04))+(RFBM_MAX-.5)*.8<=0.&&sk<=0.&&se<=.001) return;
  vec3 q=vec3(lat*uNs/uRm*1.3)+uUp*(h*uNs/uRm*.6-uT*2.6)+uSeed;
  float nn=rfbm(q);
  float tall=uRH*(.25+nn*1.5);
  float dh=max(h,0.)/tall+max(-h,0.)/.04;
  float ring=1.-length(vec2(dr,dh))+(nn-.5)*.8;
  d=smoothstep(0.,.45,ring);
  vec3 dn=lat/max(rl,1e-4);
  float st=sk>0.?1.4*smoothstep(.3,.8,rdg(vn(dn*13.+uSeed+11.),8.))*sk*(.4+.6*nn):0.;
  heat=clamp(.24+ring*.5+nn*.45,0.,1.3);
  if(st*.9>d) heat=max(heat,.75+st*.3);
  d=max(d,min(st,1.)*.9)*uRK; heat*=mix(.6,1.,uRK);
  sm=se>.001?se*smoothstep(.42,.72,fbm(q*.7+5.))*1.4:0.;
}
#endif
void seg(vec3 ro,vec3 rd,float a,float b,int n,int kind,inout vec4 acc){
  if(b<=a||acc.a>.985) return;
  float dt=(b-a)/float(n); float t=a+dt*ign(gl_FragCoord.xy);
  for(int i=0;i<n;i++){ gNK=nearK(t);   // 效能：以前是寫死 64 圈再跳出，改成直接跑 n 圈
    float d,ht,sm; vec3 p=ro+rd*t;
#ifdef NOVA
    if(kind==1) ringF(p,d,ht,sm); else
#endif
    shellF(p,d,ht,sm);
    if(d>.002) addS(acc,ramp(ht)*1.08,1.-exp(-d*dt*uDen));
    if(sm>.002) addS(acc,smokeC(d*2.5+ht*.3),1.-exp(-sm*dt*uDen*.6));   // fx1：煙被同一點的火照亮
    if(acc.a>.985) break;
    t+=dt;
  }
}
void effect(vec3 ro,vec3 rd,float t0,float t1,inout vec4 acc){
  // 只在球殼的兩段（前、後）步進：細節夠、顆粒少
  float Ro=uR*1.62+uW*2.6, Ri=max(uR-uW*1.4,0.);   // fx1：外圈放大給往上飄的煙
  vec2 o=sphHit(ro,rd,uCtr,Ro), ii=sphHit(ro,rd,uCtr,Ri);
  int n=stepN(STEPS)/2;
  vec4 front=vec4(0.);
  // 中心白熱球（解析式，不用步進）
  vec2 cc=sphHit(ro,rd,uCtr,uR*.7); float ch=max(cc.y-max(cc.x,0.),0.)/(uR*1.4);
  float core=(1.-exp(-ch*ch*3.))*uCore;
#ifdef NOVA
  // 地面火環先畫（它可能在火球前面或後面，用距離判斷）
  float hm=uRH*1.7; float dz=dot(rd,uUp); float s0=(-.05-dot(ro,uUp))/dz, s1=(hm-dot(ro,uUp))/dz;
  float sa=max(min(s0,s1),t0), sb=min(max(s0,s1),t1);
  float midT=dot(uCtr-ro,rd);
  vec4 ringA=vec4(0.), ringB=vec4(0.);
  seg(ro,rd,sa,min(sb,midT),n,1,ringA);
  seg(ro,rd,max(sa,midT),sb,n,1,ringB);
  gNK=1.; addP(acc,ringA);
#endif
  if(ii.y>ii.x&&ii.y>0.){
    seg(ro,rd,max(o.x,t0),max(ii.x,t0),n,0,acc);
    gNK=nearK(max(cc.x,0.)); addS(acc,mix(vec3(1.,.7,.25),vec3(1.,.97,.85),core*uHB*.8),core);
    // 中心暗紅（亮背景也看得出是一團火）
    float inn=max(ii.y-max(ii.x,0.),0.)/(Ri*2.+1e-3);
    addS(acc,vec3(.5,.08,.02)*.6,inn*.3*(1.-uK*.8)*uInner);
    seg(ro,rd,max(ii.y,t0),min(o.y,t1),n,0,acc);
  } else {
    seg(ro,rd,max(o.x,t0),min(o.y,t1),n*2,0,acc);
  }
#ifdef NOVA
  gNK=1.; addP(acc,ringB);
  // fx1：地面受光（火環照亮的那一圈地面＋中心火球的光）＋火環掃過後留下的焦痕
  { float ok; vec3 pg=gHit(ro,rd,uUp,t0,t1,ok);
    if(ok>.5){ float rl=length(pg-uUp*dot(pg,uUp)); float eg=smoothstep(uH.x*.98,uH.x*.78,rl);
      float L=(exp(-abs(rl-uRR)/(.18+uRW))*.55*uRK+exp(-rl/.55)*(uCore*.7+.12*(1.-uK)))*eg*uGnd;
      float S=smoothstep(uRR*1.05,uRR*.6,rl)*.38*eg*uGnd;
      addGround(acc,L,S); } }
#endif
  float tm=max(dot(uCtr-ro,rd),0.); float dm=length(ro+rd*tm-uCtr);
  float g=exp(-dm/(uR*.8+.05)*2.)*uCore*.8+exp(-abs(dm-uR)/(uW*2.))*(1.-uK)*.22; g*=nearK(tm);
  g*=smoothstep(uH.x*.98,uH.x*.6,dm);
  acc.rgb+=(1.-acc.a)*vec3(1.,.5,.12)*g; acc.a+=(1.-acc.a)*g*.08;
}`;
function makeBurst(mobile, seed, nova, order, near = [0, 0], hb = 1) {
  const defs = qDefs(mobile, nova ? 18 : 16, nova ? 8 : 7, nova ? { NOVA: 1 } : {});
  if (mobile) defs.MOBILE = 1;
  const v = volMesh(BURST, {
    order, near, hb, qg: nova ? .11 : .05, defines: defs,
    uniforms: { uK: { value: 0 }, uR: { value: .2 }, uW: { value: .1 }, uNs: { value: 5 }, uRm: { value: .6 }, uCore: { value: 1 }, uInner: { value: 1 }, uCtr: { value: new THREE.Vector3() }, uSmoke: { value: 0 }, uDen: { value: 3.2 }, uUp: { value: new THREE.Vector3(0, 1, 0) }, uRR: { value: .2 }, uRW: { value: .1 }, uRH: { value: .3 }, uRK: { value: 1 }, uGnd: { value: 1 } },
  });
  v.u.uSeed.value = (seed * 5.7) % 40;
  return v;
}

// 3. 命中爆炸（約 0.5 秒）
export function createExplosion(opts = {}) {
  const { mobile = false, seed = 3, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const Rm = .55;
  const inner = new THREE.Group(); obj.add(inner);   // V0.1.28 PX1：手機直式時整團縮小用
  const b = makeBurst(mobile, seed, false, 10, nearOpt(opts, [1.2, 2.8]), opts.hb ?? .8); inner.add(b.mesh);   // 預設亮度 ×0.8：中心白熱收一點
  // fx1：opts.floor（選用，本物件座標）＝地面高度：外框底部不鑽到地下（漩渦塌縮的大爆炸會碰到地面，地面會把外框底面整塊擋掉 → 爆炸下半截被切平）
  const box = Rm * 1.75, fl = typeof opts.floor === 'number' ? Math.max(-box, Math.min(0, opts.floor + .004)) : -box;
  b.setBox(new THREE.Vector3(-box, fl, -box), new THREE.Vector3(box, box * 1.15, box));
  b.u.uRm.value = Rm; b.u.uNs.value = 3.5; b.u.uDen.value = 4.5;
  const sp = makeSparks({ mob: mobile, count: mobile ? 26 : 84, mode: 1, seed, order: 12, size: .011, stretch: .05, spd: 2.6, life: .7, grav: 1.2, rad: .1, delay: .05 });
  const db = makeDebris({ mob: mobile, count: mobile ? 10 : 26, seed, size: .034, spd: 2.1, life: .78, grav: 2.2, rad: .08 });   // fx1：碎屑多數是黑色岩塊
  const sk = makeSparks({ mob: mobile, count: mobile ? 14 : 34, mode: 1, seed: seed + 5, order: 12, size: .022, stretch: .16, spd: 4.2, life: .3, grav: 0, rad: .04, maxL: 22 });
  inner.add(sp.mesh, db.mesh, sk.mesh); const parts = [sp, db, sk]; setNear(parts, b.u.uNear.value.toArray()); if (mobile) sk.mesh.visible = false;   // V0.1.28 PX1：手機省放射長火星的 draw call
  // 2026-12-10：打在地上（有給 opts.floor）才留焦痕；opts.scorch === false＝呼叫端自己有焦痕（漩渦收尾的大爆炸）
  const gs = (fl > -box && opts.scorch !== false) ? makeScorch(mobile, seed) : null; if (gs) obj.add(gs.mesh);
  let age = 0; const upL = new THREE.Vector3(), wp = new THREE.Vector3(), wsc = new THREE.Vector3();
  // V0.1.28 PX1：手機直式（森林／鏡頭模式）整團爆炸估計佔畫面 > 20% 就整團縮小（最小 0.3 倍）
  // V0.1.28 PX1：森林／MR（公尺）裡世界縮放上限 1.2（火團半徑約 1.1 公尺）：主程式給天火隕石落地爆炸 ×9.4 → 半徑 9 公尺把鏡頭整個包住、畫面一片橘
  //   還沒畫過（LASTCAM 未知）時，縮放 > 6 這種不合理值也直接套上限 → 從第一格就生效
  const portraitFit = () => {
    inner.scale.setScalar(1);
    obj.updateWorldMatrix(true, false); obj.getWorldPosition(wp); obj.getWorldScale(wsc);
    const vr = LASTCAM.ok ? (LASTCAM.xr || (LASTCAM.persp && LASTCAM.fov >= 55)) : false;
    let k = ((vr || wsc.x > 6) && wsc.x > 1.2) ? 1.2 / wsc.x : 1;
    if (LASTCAM.ok && !LASTCAM.xr && LASTCAM.persp && LASTCAM.aspect < 1) {
      const R = (Rm * 1.75 + .15) * wsc.x * k, d = wp.distanceTo(LASTCAM.pos), th = Math.tan(LASTCAM.fov * Math.PI / 360);
      const rr = d > R ? R / (d * th) : 9, frac = Math.PI * rr * rr / (4 * LASTCAM.aspect);
      if (frac > .2) k *= Math.max(.3, Math.sqrt(.2 / frac));
    }
    if (k < 1) inner.scale.setScalar(k);
  };
  return {
    obj,
    update(t, dt) {
      age += dt || 0; portraitFit(); const k = clamp01(age / .45);   // fx1：火冷得快一點，後半段讓煙當主角
      toLocal(b.mesh, WUP, upL);
      const u = b.u; u.uT.value = age + seed; u.uK.value = k; u.uUp.value.copy(upL);
      u.uR.value = .1 + (Rm - .1) * easeOut(age / .42);
      u.uW.value = .07 + .07 * k;
      u.uCore.value = Math.pow(1 - sstep(0, .3, age), 1.5) * 1.1;
      u.uSmoke.value = sstep(.05, .22, age) * (1 - sstep(.52, .72, age)) * 1.25;   // fx1：煙早一點出來、濃一點、留久一點（火已經熄、煙還在）
      u.uFade.value = 1 - sstep(.5, .72, age);
      for (const s of parts) { s.u.uT.value = age; s.u.uUp.value.copy(upL); if (fl > -box) s.u.uFloor.value = fl; }
      b.mesh.visible = age < .74;
      if (gs) { const ik = inner.scale.x; setScorch(gs, upL, fl * ik, .85 * ik, sstep(0, .06, age) * (1 - sstep(.58, .8, age)), easeOut(age / .25), 1 - sstep(.05, .4, age), 1 - .55 * sstep(.2, .8, age)); }
      return age < .8;
    },
    dispose() { b.free(); sp.dispose(); db.dispose(); sk.dispose(); if (gs) gs.free(); },
  };
}

// 4. 大範圍爆發（約 1 秒，地面火環衝擊波往外擴）
export function createNova(opts = {}) {
  const { mobile = false, seed = 4, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const Rm = 1.0, RR = 1.75;
  const inner = new THREE.Group(); obj.add(inner);
  const b = makeBurst(mobile, seed, true, 10, nearOpt(opts, [.8, 2]), opts.hb ?? 1); inner.add(b.mesh); b.u._noCov = true;
  // V0.1.28 PX1：直式不再整體壓淡（火會變稀、份量弱），改成整團縮到約佔畫面 22%（只縮不放大）
  const wp = new THREE.Vector3(), wsc = new THREE.Vector3();
  const portraitFit = () => {
    inner.scale.setScalar(1);
    if (!LASTCAM.ok || LASTCAM.xr || !LASTCAM.persp || LASTCAM.aspect >= 1) return;
    obj.updateWorldMatrix(true, false); obj.getWorldPosition(wp); obj.getWorldScale(wsc);
    const R = RR * 1.12 * wsc.x, d = wp.distanceTo(LASTCAM.pos), th = Math.tan(LASTCAM.fov * Math.PI / 360);
    const rr = d > R ? R / (d * th) : 9, frac = Math.PI * rr * rr / (4 * LASTCAM.aspect);
    if (frac > .22) inner.scale.setScalar(Math.max(.35, Math.sqrt(.22 / frac)));
  };
  b.setBox(new THREE.Vector3(-RR * 1.12, .004, -RR * 1.12), new THREE.Vector3(RR * 1.12, Rm * 1.75, RR * 1.12));   // fx1：底部貼地（以前在地下 12 公分 → 地面把外框底面的像素整塊擋掉，火環近端缺一塊）
  b.u.uRm.value = Rm; b.u.uNs.value = 6; b.u.uDen.value = 2.6;
  const sp = makeSparks({ mob: mobile, count: mobile ? 34 : 110, mode: 1, seed, order: 12, size: .016, stretch: .05, spd: 3.6, life: 1, grav: 1.4, rad: .2, delay: .1 });
  const db = makeDebris({ mob: mobile, count: mobile ? 10 : 28, seed, size: .045, spd: 2.8, life: 1.05, grav: 2.4, rad: .15 });
  const sk = makeSparks({ mob: mobile, count: mobile ? 16 : 40, mode: 1, seed: seed + 5, order: 12, size: .035, stretch: .16, spd: 7, life: .4, grav: 0, rad: .06, maxL: 24 });
  inner.add(sp.mesh, db.mesh, sk.mesh); const parts = [sp, db, sk]; setNear(parts, b.u.uNear.value.toArray()); if (mobile) sk.mesh.visible = false;   // V0.1.28 PX1：手機省放射長火星的 draw call
  const gs = makeScorch(mobile, seed); inner.add(gs.mesh);   // 2026-12-10：火環掃過的地方燒黑、留下發光的餘燼裂紋
  let age = 0; const upL = new THREE.Vector3();
  return {
    obj,
    update(t, dt) {
      age += dt || 0; portraitFit(); const k = clamp01(age / 1);
      toLocal(b.mesh, WUP, upL);
      const u = b.u; u.uT.value = age + seed; u.uUp.value.copy(upL);
      // 中央火球（往上浮、逐漸散掉）
      u.uK.value = clamp01(age / .75); u.uR.value = .15 + (Rm * .62 - .15) * easeOut(age / .55);
      u.uW.value = .1 + .1 * k; u.uCore.value = Math.pow(1 - sstep(0, .45, age), 1.5) * 1.2;
      // 地面火環
      u.uRR.value = .2 + (RR - .2) * easeOut(age / .8); u.uRW.value = .12 + .1 * k; u.uRH.value = .62 * (1 - .45 * k) + .06;
      u.uCtr.value.copy(upL).multiplyScalar(u.uR.value * .7 + .05);
      u.uRK.value = 1 - sstep(.7, 1, age);
      u.uSmoke.value = sstep(.1, .4, age) * (1 - sstep(.8, 1.02, age)) * 1.25;
      u.uFade.value = 1 - sstep(.85, 1.02, age);
      for (const s of parts) { s.u.uT.value = age; s.u.uUp.value.copy(upL); s.u.uFloor.value = -.35; s.mesh.position.copy(upL).multiplyScalar(.35); }
      b.mesh.visible = age < 1.05;
      // 焦痕跟著火環往外擴（半徑 RR×1.1）；最後 0.3 秒淡出、餘燼一路冷卻
      setScorch(gs, upL, 0, RR * 1.12, sstep(0, .1, age) * (1 - sstep(.85, 1.15, age)), (u.uRR.value + u.uRW.value * .5) / (RR * 1.12) * 1.18, 1 - sstep(.1, .6, age), 1 - .62 * sstep(.3, 1.1, age));
      return age < 1.15;
    },
    dispose() { b.free(); sp.dispose(); db.dispose(); sk.dispose(); gs.free(); },
  };
}

// ───────────────────────── 5. 火柱 ─────────────────────────
const PILLAR = /* glsl */`
uniform float uHt,uTop,uRad,uNs,uEnd,uDen,uSmoke,uGnd; uniform vec3 uUp;
float gSL=0.;
void field(vec3 p,out float d,out float heat,out float sm){
  float h=dot(p,uUp); vec3 lat=p-uUp*h; float rr=length(lat);
  float top=uTop*uHt; d=0.; heat=0.; sm=0.;
  float y=clamp(h/max(top,.01),0.,1.);
  // 半徑：底部外擴、中段略收、頂端張開
  float rad=uRad*(.72+1.1*exp(-max(h,0.)*4.)+.55*smoothstep(.55,1.,y)+.08*sin(h*4.-uT*5.));
  float ty=h-top;
  float se=smoothstep(-.35-.8*uEnd,.3,ty)*smoothstep(1.,.0,ty)*smoothstep(rad*(1.7+.4*max(ty,0.)),rad*.3,rr)*uSmoke;   // fx1：頂端的煙更大團；熄的時候煙往下沿著柱身
  // 效能：先用雜訊的最大值估這一點「最多」能有多少火／煙，一定沒有就不算雜訊（結果跟原本完全一樣；外框裡柱身以外的取樣點都在這裡結束）
  if(((1.-rr/(rad*(1.+.5*RFBM_MAX)))*1.3+(RFBM_MAX-.5)*1.7-.25-uEnd*(.55+.8*(1.-y))<=0.||h<=-.06||h>=top+uRad*.9*(.4+RFBM_MAX))&&se<=.001) return;
  vec3 a=perpA(uUp), b=cross(uUp,a);
  vec3 q=vec3(dot(p,a)*uNs,dot(p,b)*uNs,h*1.9-uT*5.4)+uSeed;
  q.xy+=vec2(vn(q*.37+vec3(3.,0.,uT*.4)),vn(q*.37+vec3(8.,5.,uT*.4)))*1.6-.8;   // fx1：域扭曲 → 一條條往上捲的火舌，不是平行的直條紋
  float n=rfbm(q);
  // 柱身：往上流的火絲；外圍火舌靠雜訊撕開
  float body=1.-rr/(rad*(1.+.5*n));
  float tipf=smoothstep(top+uRad*.9*(.4+n),top-uRad*.6,h);
  float base=smoothstep(-.06,.04,h);
  float v=body*1.3+(n-.5)*1.7-.25-uEnd*(.55+.8*(1.-y));
  d=smoothstep(0.,.35,v)*tipf*base;
  // 中空感：中心稍淡（俯視看得到圓筒）
  d*=.55+.45*smoothstep(.0,.55,rr/rad);
  heat=clamp(.28+body*.75+n*.45-y*.15+exp(-max(h,0.)*3.)*.2,0.,1.35)*(1.-.55*uEnd);   // fx1：熄的時候降溫變暗紅（以前會變一根發白的光柱）
  // 頂端翻滾 + 煙
  sm=se>.001?se*smoothstep(.45,.72,fbm(q*.45+vec3(0.,0.,uT*.6)))*.75:0.;
  gSL=d*2.+.35*smoothstep(.6,-.2,ty);
}
void effect(vec3 ro,vec3 rd,float t0,float t1,inout vec4 acc){
  int ns=stepN(STEPS);
  float dt=(t1-t0)/float(ns); float t=t0+dt*ign(gl_FragCoord.xy);
  for(int i=0;i<ns;i++){ gNK=nearK(t);
    float d,ht,sm; field(ro+rd*t,d,ht,sm);
    if(d>.002) addS(acc,ramp(ht)*1.08,1.-exp(-d*dt*uDen));
    if(sm>.002) addS(acc,smokeC(gSL),1.-exp(-sm*dt*uDen*.38));
    if(acc.a>.985) break;
    t+=dt;
  }
  // fx1：地面受光（柱腳一圈被照亮）＋焦痕
  { float ok; vec3 pg=gHit(ro,rd,uUp,t0,t1,ok);
    if(ok>.5){ float rl=length(pg-uUp*dot(pg,uUp)); float eg=smoothstep(min(uH.x,uH.z)*.98,min(uH.x,uH.z)*.7,rl);
      addGround(acc,exp(-rl/(uRad*1.5))*.75*(1.-uEnd*.85)*uTop*eg*uGnd,smoothstep(uRad*2.4,uRad*.8,rl)*.42*uTop*eg*uGnd); } }
  // 地面暖光
  // V0.1.28 PX1：地面暖光從「貼地的平面光碟」改成柱腳的立體光團（射線到柱腳中心的最近距離，從側面／上面看都是一團光，不是一片圓盤）
  { vec3 bc=uUp*uRad*.35; float tm=max(dot(bc-ro,rd),0.); float dm=length(ro+rd*tm-bc);
    float g=exp(-dm/(uRad*.9))*(1.-uEnd)*uTop*.45*smoothstep(uRad*2.,uRad*.8,dm)*nearK(tm); acc.rgb+=(1.-acc.a)*vec3(1.,.45,.1)*g; acc.a+=(1.-acc.a)*g*.1; }
}`;
export function createPillar(opts = {}) {
  const { mobile = false, seed = 5, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const H = 3, Rd = .36;
  const v = volMesh(PILLAR, { order: 10, near: nearOpt(opts, [.8, 2]), hb: opts.hb ?? 1, qg: .13, defines: qDefs(mobile, 22, 8), uniforms: { uHt: { value: H }, uTop: { value: 0 }, uRad: { value: Rd }, uNs: { value: 5.5 }, uEnd: { value: 0 }, uDen: { value: 5 }, uSmoke: { value: 1 }, uGnd: { value: 1 }, uUp: { value: new THREE.Vector3(0, 1, 0) } } });
  v.u.uSeed.value = seed * 3.3 % 30;
  obj.add(v.mesh);
  const em = makeSparks({ mob: mobile, count: mobile ? 26 : 80, mode: 2, seed, order: 11, size: .016, stretch: .02, spd: .45, rad: Rd * 1.1, len: H * 1.15, life: H * 1.2 });
  obj.add(em.mesh); setNear([em], v.u.uNear.value.toArray());
  const gs = makeScorch(mobile, seed); obj.add(gs.mesh);   // 2026-12-10：柱腳燒黑一圈＋餘燼裂紋
  let age = 0; const upL = new THREE.Vector3(), mn = new THREE.Vector3(), mx = new THREE.Vector3();
  return {
    obj,
    update(t, dt) {
      age += dt || 0;
      toLocal(v.mesh, WUP, upL);
      const top = easeOut(age / .32), end = sstep(1.45, 2, age);
      const u = v.u; u.uT.value = age + seed; u.uTop.value = top; u.uEnd.value = end; u.uUp.value.copy(upL);
      u.uSmoke.value = sstep(.15, .5, age) * (1 - sstep(1.7, 2.02, age));
      const L = H * top + .9, R = Rd * 2.5;
      for (const k of XYZ) { const c = upL[k] * L * .5, e = Math.abs(upL[k]) * L * .5 + R * Math.sqrt(Math.max(0, 1 - upL[k] * upL[k])) + .02; mn[k] = c - e; mx[k] = c + e; }
      if (upL.y > .95) mn.y = Math.max(mn.y, .004);   // fx1：底部貼地（以前在地下 → 地面把外框底面整塊擋掉，柱腳近端缺一塊；見 gHit）
      v.setBox(mn, mx);
      em.u.uT.value = age; em.u.uUp.value.copy(upL); em.u.uLife.value = H * top * 1.2;
      em.mesh.visible = age < 2;
      setScorch(gs, upL, 0, Rd * 2.7, sstep(0, .12, age) * (1 - sstep(1.5, 2.05, age)), easeOut(age / .35), (1 - end) * (1 - .5 * sstep(.3, 1.2, age)), 1 - .7 * sstep(1.1, 2.05, age));
      return age < 2.05;
    },
    dispose() { v.free(); em.dispose(); gs.free(); },
  };
}

// ───────────────────────── 6. 火焰漩渦（龍捲） ─────────────────────────
const VORTEX = /* glsl */`
uniform float uHt,uR0,uR1,uS,uK,uNs,uDen,uCore,uSmoke,uGnd; uniform vec3 uUp;
float gSL=0.;
void field(vec3 p,out float d,out float heat,out float sm){
  d=0.; heat=0.; sm=0.;
  p-=uUp*uHt*.45*(1.-uS);
  float h=dot(p,uUp); vec3 lat=p-uUp*h;
  float y=h/(uHt*uS);
  vec3 a=perpA(uUp), b=cross(uUp,a);
  float x=dot(lat,a), z=dot(lat,b); float rl=length(lat);
  float fr=(uR0+(uR1-uR0)*pow(clamp(y,0.,1.),1.25))*uS;   // 漏斗半徑：下窄上寬
  float wall=1.-abs(rl-fr)/(fr*.3+.05*uS);
  float fill=smoothstep(fr*.9,0.,rl)*.25;
  float wf=rl<fr?max(wall,fill):wall;
  float th=atan(z,x);
  float sa=3.*th-y*11.-uT*6.;
  float cd=length(p-uUp*uHt*uS*.45)/(.06+.22*uCore);
  float co=smoothstep(1.,0.,cd)*uCore;
  float se=smoothstep(.78,.98,y)*smoothstep(1.1,.98,y)*smoothstep(fr*1.3,fr*.2,rl)*uSmoke;   // fx1：煙只在漏斗口、外框頂端之前淡掉
  // 效能：先用雜訊的最大值估這一點「最多」能有多少火／煙，一定沒有就不算雜訊（結果跟原本完全一樣）
  //   螺旋項的相位最多被雜訊推 ±1 → 這個範圍裡 cos 的最大值可以直接算
  { float sm0=mod(sa+1.,6.2831853); float cm=sm0<2.?1.:max(cos(sa-1.),cos(sa+1.)); cm=.5+.5*cm;
    if((wf+(RFBM_MAX-.5)*.75+(cm*cm*cm-.4)*2.1-.25+.55<=-.01||y<=-.03||y>=1.26)&&co<=0.&&se<=.001) return; }   // +.55：fx1 多的細火絲最多能補的量
  // 差速旋轉（內圈快）→ 雜訊自然被扯成螺旋火絲
  float om=uT*(2.2+1.6/(rl/uS+.25))+y*2.2;
  float c=cos(om),s=sin(om); vec2 xr=vec2(c*x-s*z,s*x+c*z);
  float spir=pow(.5+.5*cos(sa+(vn(p*2.5/uS+uSeed)-.5)*2.),3.);
  vec3 q=vec3(xr*uNs/uS,h*1.6/uS-uT*1.5)+uSeed;
  float n=rfbm(q);
  // fx1：主螺旋帶之間再加一層細的螺旋火絲（轉得更快、更密）→ 像被氣流扯開的火，不是幾條粗帶子
  float sp2=pow(max(1.-abs(fract((7.*th-y*17.-uT*9.)/6.2831853+n*.6)*2.-1.),0.),5.);
  float v=wf+(n-.5)*.75+(spir-.4)*2.1-.25+sp2*.55*smoothstep(-.6,.2,wall);
  float env=smoothstep(-.03,.06,y)*smoothstep(1.08,.8,y+(n-.5)*.35);
  d=smoothstep(0.,.35,v)*env;
  heat=clamp(wall*.25+n*.3+spir*.5*smoothstep(.0,.6,wall+.3)+uK*.2+(1.-y)*.08,0.,1.35);
  // 收縮時中心越來越亮
  d=max(d,co); heat=max(heat,co*1.4);
  sm=se>.001?se*smoothstep(.38,.68,fbm(vec3(x,z,h*.8-uT*.7)*2.6/uS+uSeed+2.)):0.;   // fx1：煙用不跟著差速旋轉的雜訊（以前被扯成一根根直條紋）
  gSL=d*2.5+.3*(1.-smoothstep(.9,1.3,y));
}
void effect(vec3 ro,vec3 rd,float t0,float t1,inout vec4 acc){
  int ns=stepN(STEPS);
  float dt=(t1-t0)/float(ns); float t=t0+dt*ign(gl_FragCoord.xy);
  for(int i=0;i<ns;i++){ gNK=nearK(t);
    float d,ht,sm; field(ro+rd*t,d,ht,sm);
    if(d>.002) addS(acc,ramp(ht)*1.08,1.-exp(-d*dt*uDen));
    if(sm>.002) addS(acc,smokeC(gSL),1.-exp(-sm*dt*uDen*.36));
    if(acc.a>.985) break;
    t+=dt;
  }
  // fx1：地面受光（漩渦腳下一圈）＋焦痕；收縮升空後地面光跟著變弱
  { float ok; vec3 pg=gHit(ro,rd,uUp,t0,t1,ok);
    if(ok>.5){ float rl=length(pg-uUp*dot(pg,uUp)); float eg=smoothstep(min(uH.x,uH.z)*.98,min(uH.x,uH.z)*.7,rl), gs=smoothstep(.35,.9,uS)*uGnd;
      addGround(acc,exp(-rl/.42)*.7*gs*eg,smoothstep(.75,.2,rl)*.4*gs*eg); } }
  vec3 cc=uUp*uHt*.45; float tm=max(dot(cc-ro,rd),0.); float dm=length(ro+rd*tm-cc);
  float g=exp(-dm/(.08+.18*uCore)*1.5)*uCore*.8*smoothstep(uH.x*.95,uH.x*.4,dm)*nearK(tm); acc.rgb+=(1.-acc.a)*vec3(1.,.5,.12)*g; acc.a+=(1.-acc.a)*g*.08;
}`;
export function createVortex(opts = {}) {
  const { mobile = false, seed = 6, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const H = 2.2, R0 = .09, R1 = .64;
  const v = volMesh(VORTEX, { order: 10, near: nearOpt(opts, [.8, 2]), hb: opts.hb ?? 1, defines: qDefs(mobile, 22, 8), uniforms: { uHt: { value: H }, uR0: { value: R0 }, uR1: { value: R1 }, uS: { value: 1 }, uK: { value: 0 }, uNs: { value: 4.5 }, uDen: { value: 5.5 }, uCore: { value: 0 }, uSmoke: { value: 0 }, uGnd: { value: 1 }, uUp: { value: new THREE.Vector3(0, 1, 0) } } });
  v.u.uSeed.value = seed * 2.9 % 30;
  obj.add(v.mesh);
  const em = makeSparks({ mob: mobile, count: mobile ? 26 : 84, mode: 3, seed, order: 11, size: .014, stretch: .012, spd: .5, rad: R1 * 1.2, len: H });
  obj.add(em.mesh); setNear([em], v.u.uNear.value.toArray());
  const gs = makeScorch(mobile, seed); obj.add(gs.mesh);   // 2026-12-10：漩渦腳下燒黑＋餘燼裂紋（螺旋拉長的焦痕）
  let age = 0, boom = null; const upL = new THREE.Vector3(), mn = new THREE.Vector3(), mx = new THREE.Vector3();
  const TC = 2.3; // 塌縮爆開的時間點
  return {
    obj,
    update(t, dt) {
      age += dt || 0;
      toLocal(v.mesh, WUP, upL);
      const grow = easeOut(age / .45), col = sstep(1.55, TC, age);
      const S = Math.max(.08, grow * (1 - .85 * col));
      const u = v.u; u.uT.value = age + seed; u.uUp.value.copy(upL); u.uS.value = S;
      u.uK.value = clamp01(age / TC); u.uCore.value = sstep(.6, TC, age) * (1 + col);
      u.uDen.value = 5.5 + col * 8; u.uSmoke.value = sstep(.3, .9, age) * (1 - col);
      u.uFade.value = 1 - sstep(TC, TC + .1, age);
      const L = H * S * 1.1, R = (R1 * S + .1) * 1.25 + .3 * u.uCore.value;
      const off = H * .45 * (1 - S);
      for (const k of XYZ) { const c = upL[k] * (L * .5 + off), e = Math.abs(upL[k]) * L * .5 + R; mn[k] = c - e; mx[k] = c + e; }
      if (upL.y > .95) mn.y = Math.max(mn.y, .004);   // fx1：底部不鑽到地下（地面會把外框底面整塊擋掉；見 gHit）
      v.setBox(mn, mx);
      v.mesh.visible = age < TC + .12; em.mesh.position.copy(upL).multiplyScalar(off);
      em.u.uT.value = age; em.u.uUp.value.copy(upL); em.u.uRad.value = R1 * 1.2 * S; em.u.uLen.value = H * S;
      em.mesh.visible = age < TC;
      if (age >= TC && !boom) { boom = createExplosion({ mobile, seed: seed + 11, floor: -H * .45 / 1.7, scorch: false }); boom.obj.scale.setScalar(1.7); obj.add(boom.obj); }
      if (boom) { boom.obj.position.copy(upL).multiplyScalar(H * .45); if (!boom.update(t, dt)) { boom.obj.visible = false; } }
      setScorch(gs, upL, 0, R1 * 1.45, sstep(0, .2, age) * (1 - sstep(TC, TC + .8, age)), easeOut(age / .6), (1 - col) * .8 + col * .5, 1 - .6 * sstep(TC - .2, TC + .8, age));
      return age < TC + .82;
    },
    dispose() { v.free(); em.dispose(); if (boom) boom.dispose(); gs.free(); },
  };
}

export const FIRE_FX = { createOrb, createBolt, createExplosion, createNova, createPillar, createVortex, createMeteor };
