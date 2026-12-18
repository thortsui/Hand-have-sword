// 火系 3D 特效模組（真 3D：物件空間體積光線步進 shader＋立體碎屑＋火星）
// 匯出：createOrb / createBolt / createExplosion / createNova / createPillar / createVortex / createMeteor
// 介面：createXxx(opts) → { obj, update(t, dt, state) → false=播完, dispose() }
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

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
uniform vec3 uC; uniform vec3 uH; uniform float uT; uniform float uFade; uniform float uSeed; uniform float uFrame;
uniform float uQ,uQG;   // 效能：步進數倍率（1＝全品質；每格由 globalThis.__fxq 與特效佔畫面的大小算出來，不用 define → 不會重編著色器）
// 這一格實際的步進數：全品質＝s；降品質時變少（步長跟著變大 → 亮度、濃度一樣，只是較粗），最少 9 步（手機版本來就只有 6～10 步 → 幾乎不再往下降）
int stepN(int s){ return max(min(s,9),int(float(s)*uQ+.5)); }
varying vec3 vPos; varying vec3 vRo; varying vec3 vFwd; varying float vOrtho;
uniform vec2 uNear; uniform float uWS,uNearOn,uCov,uHB;
float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
// V0.1.27 PX1：線性內插的雜訊 → 等值線是一段段接近直線的折線（火舌輪廓有稜角，像切面），不再是圓滑的寫實火焰
float vn(vec3 x){ vec3 i=floor(x),f=fract(x);
  return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
float rdg(float n,float k){ return pow(max(1.-abs(n*2.-1.),0.),k); }
// 液態火絲（與定案 styles3 相同寫法）
float wisps(vec3 q,float T){ vec3 w=q+.7*vec3(vn(q*1.6+T*.25),vn(q*1.6+5.2-T*.25),vn(q*1.6+9.1+T*.2)); float s=0.,a=.6;
  for(int i=0;i<OCT_W;i++){ s+=a*rdg(vn(w),7.); w=w*2.15+vec3(1.3,7.1,4.2); a*=.7; } return s; }
// 稜線 fbm：火舌
float lick(vec3 p){ float s=.8*rdg(vn(p),3.);
#if OCT_F>1
  s+=.22*rdg(vn(p*2.13+vec3(4.1,1.3,7.7)),2.);
#endif
  return s; }
float rfbm(vec3 p){ float s=0.,a=.62; for(int i=0;i<OCT_F;i++){ s+=a*rdg(vn(p),2.2); p=p*2.13+vec3(4.1,1.3,7.7); a*=.48; } return s; }
float fbm(vec3 p){ float s=0.,a=.55; for(int i=0;i<OCT_F;i++){ s+=a*vn(p); p=p*2.07+vec3(1.7,9.2,3.1); a*=.5; } return s; }
vec3 ramp(float h){ h=clamp(h,0.,1.4);
  vec3 c=mix(vec3(.42,.05,.01),vec3(.93,.3,.04),smoothstep(.0,.42,h));
  c=mix(c,vec3(1.,.64,.18),smoothstep(.42,.82,h));
  return mix(c,vec3(1.,.94,.74),smoothstep(.82,1.25,h)); }
// 步進起點抖動：交錯梯度雜訊（IGN，比白雜訊細、不沙沙）＋每格換偏移（不會固定成一層層切片）
float ign(vec2 p){ p+=uFrame*5.588238; float n=fract(52.9829189*fract(dot(p,vec2(.06711056,.00583715)))); return .5+(n-.5)*JIT; }
void addS(inout vec4 acc,vec3 col,float a){ a=clamp(a,0.,1.); acc.rgb+=(1.-acc.a)*col*a; acc.a+=(1.-acc.a)*a; }
void addP(inout vec4 acc,vec4 c){ acc.rgb+=(1.-acc.a)*c.rgb; acc.a+=(1.-acc.a)*c.a; }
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
// ── V0.1.27 PX1：低多邊形魂系火焰＝4 階平面色帶（ref-vfx-sheet 第一欄）──
// 暗邊 #5E1404 → 主色 #FF6A1A → 黃 #FFB84A → 白芯 #FFE2A0（只有白芯 L>80，只在最熱的一小塊）
vec3 band(float h){ h*=uHB;
  vec3 c=vec3(.369,.078,.016);
  c=mix(c,vec3(1.,.416,.102),smoothstep(.33,.36,h));
  c=mix(c,vec3(1.,.722,.29),smoothstep(.76,.79,h));
  return mix(c,vec3(1.,.886,.627),smoothstep(1.14,1.17,h)); }
// 離鏡頭 uNear.x→uNear.y 公尺淡出（只在森林／MR 的透視鏡頭；t＝本地座標的射線距離，uWS＝世界縮放）
float nearK(float t){ if(vOrtho>.5||uNearOn<.5||uNear.y<=0.) return 1.; return smoothstep(uNear.x,uNear.y,t*uWS); }
// 平面色帶合成：沿射線取「火的最大密度、最熱的溫度」，畫成不透明的色帶剪影（中間熱、外圈暗紅＝暗邊）；
// 煙分成火前面／後面兩層，兩階明暗（焦黑 #1A1412／#3A2E28），一般混色
float gD,gH,gSF,gSB,gShF,gShB;
void celInit(){ gD=0.;gH=0.;gSF=0.;gSB=0.;gShF=0.;gShB=0.; }
void celAdd(float t,float d,float h,float s,float sh){ float k=nearK(t); d*=k; s*=k;
  if(d>.3) gH=max(gH,h);
  gD=max(gD,d);
  if(gD<.3){ if(s>gSF){gSF=s;gShF=sh;} } else if(s>gSB){gSB=s;gShB=sh;} }
vec4 smk(float s,float sh){ float a=smoothstep(.2,.3,s)*.9; vec3 c=mix(vec3(.102,.078,.07),vec3(.227,.18,.157),step(.55,sh)); return vec4(c*a,a); }
vec4 overP(vec4 f,vec4 b){ return vec4(f.rgb+(1.-f.a)*b.rgb,f.a+(1.-f.a)*b.a); }
vec4 celOut(){ float af=smoothstep(.24,.34,gD); vec4 fire=vec4(band(gH)*af,af);
  return overP(smk(gSF,gShF),overP(fire,smk(gSB,gShB))); }
`;

const MAIN = /* glsl */`
void main(){
  vec3 rd, ro;
  if(vOrtho>.5){ rd=normalize(vFwd); ro=vPos-rd*60.; } else { ro=vRo; rd=normalize(vPos-vRo); }
  vec2 tb=boxHit(ro,rd,uC-uH,uC+uH); float t0=max(tb.x,0.), t1=tb.y;
  if(t1<=t0) discard;
  vec4 acc=vec4(0.);
  effect(ro,rd,t0,t1,acc);
  acc*=uFade*uCov*uQG; acc.a=min(acc.a,1.);   // uQG：步數變少時整體會略暗 → 補一點亮度（全品質＝1，完全不變）
  if(uCov<.999) acc.rgb=mix(acc.rgb,vec3(dot(acc.rgb,vec3(.3,.55,.15)))*vec3(1.,.93,.88),(1.-uCov)*1.2);   // V0.1.27 PX1：直式被壓淡時降飽和（焦黑灰，不要一片橘褐）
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
  float fil2=wisps(sp*6.5*sc+vec3(3.,-T*1.1,1.),T);
#else
  float fil2=fil*fil*.5;
#endif
  // V0.1.27 PX1：火心只回傳「溫度」，由色帶畫：正面中心偏黃、火絲最亮處才是一小塊白芯
  return vec4(0.,0.,0.,(.7+.3*z*z+.2*fil+.1*fil2)*hot);
}
// 隕石岩心（V0.1.27 PX1）：平面切面的焦黑岩（每面一個深淺）＋細的熔岩裂紋（色帶，不發散光）
vec4 rockCore(vec3 ph,vec3 c,float rc,vec3 rd,mat3 rot,float T){
  vec3 n=normalize(ph-c); float z=clamp(dot(n,-rd),0.,1.);
  vec3 sp=rot*n; vec3 fc=floor(sp*2.6+.5);                  // 切面：把方向量化成一塊塊
  float b=h3(fc*1.7+3.);
  float lt=dot(normalize(fc+.001),normalize(vec3(.3,.8,.4)))*.5+.5;
  vec3 rock=mix(vec3(.11,.07,.05),vec3(.24,.15,.1),b)*(.55+.45*step(.5,lt))*(.6+.4*z);
  float cr=rdg(vn(sp*4.2+2.),14.);
  vec3 col=mix(rock,band(.55+.45*cr),step(.55,cr));
  col=mix(col,vec3(.369,.078,.016),step(z,.22)*.8);        // 輪廓暗紅邊
  return vec4(col,1.);
}`;

// ───────────────────────── 小工具 ─────────────────────────
function rng(seed) { let a = (seed * 2654435761) >>> 0 || 1; return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const BOX = new THREE.BoxGeometry(2, 2, 2);
const _m3 = new THREE.Matrix3();
const WUP = new THREE.Vector3(0, 1, 0);
const clamp01 = x => Math.min(1, Math.max(0, x));
const sstep = (a, b, x) => { const t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const easeOut = x => 1 - Math.pow(1 - clamp01(x), 3);
function toLocal(mesh, wdir, out) { mesh.updateWorldMatrix(true, false); _m3.setFromMatrix4(mesh.matrixWorld).invert(); out.copy(wdir).applyMatrix3(_m3); if (out.lengthSq() < 1e-10) out.set(0, 1, 0); return out.normalize(); }

// V0.1.27 PX1：近鏡頭淡出＋手機直式畫面佔比上限（每格在 onBeforeRender 算）
//   近鏡頭：森林（VR 視角透視鏡頭）／WebXR 才開；near＝[開始, 完全看得到]（公尺）
//   佔比：直式畫面（aspect < 1）時，特效外框估計面積超過 COVER_CAP 就整體壓淡（最多壓到 0.45）
const COVER_CAP = .3, _cv = new THREE.Vector3(), _cs = new THREE.Vector3();
function nearOpt(opts, def) { const n = opts.nearFade; if (typeof n === 'number') return n > 0 ? [n * .4, n] : [0, 0]; return def; }
// 近鏡頭狀態：森林／WebXR＝用各特效自己的距離（公尺）；鏡頭／AR 模式（透視鏡頭 fov < 55，鏡頭在 z＝D 看向畫面那一層）＝比畫面那一層近到 0.7D 以內就淡出
// 最近一次畫火系網格時的鏡頭（新特效第一格還沒畫過時，用它估畫面佔比）
const LASTCAM = { ok: false, xr: false, persp: false, aspect: 1, fov: 50, pos: new THREE.Vector3() };
function nearState(r, cam, u) {
  if (!u._nb) u._nb = u.uNear.value.clone();
  const xr = !!(r.xr && r.xr.isPresenting), persp = !!cam.isPerspectiveCamera;
  LASTCAM.ok = true; LASTCAM.xr = xr; LASTCAM.persp = persp; LASTCAM.aspect = cam.aspect || 1; LASTCAM.fov = cam.fov || 50; cam.getWorldPosition(LASTCAM.pos);
  if (xr || (persp && cam.fov >= 55)) { u.uNearOn.value = 1; u.uNear.value.copy(u._nb); }
  else if (persp) { const D = Math.abs(cam.position.z); u.uNearOn.value = D > 0 ? 1 : 0; u.uNear.value.set(D * .35, D * .7); }
  else u.uNearOn.value = 0;
}
function viewHook(mesh, u) {
  mesh.onBeforeRender = (r, sc, cam) => {
    u.uFrame.value = r.info.render.frame & 63;   // 每格換抖動偏移
    mesh.matrixWorld.decompose(_cv, _q4, _cs); const ws = Math.max(_cs.x, _cs.y, _cs.z); u.uWS.value = ws;
    const xr = !!(r.xr && r.xr.isPresenting), persp = !!cam.isPerspectiveCamera;
    nearState(r, cam, u);
    let cov = 1;
    if (!u._noCov && persp && !xr && cam.aspect < 1) {   // 手機直式（森林／鏡頭模式）：特效外框上限 30% 畫面
      _cv.copy(u.uC.value).applyMatrix4(mesh.matrixWorld); const R = u.uH.value.length() * ws * .8, d = _cv.distanceTo(cam.position);
      const th = Math.tan(cam.fov * Math.PI / 360), rr = d > R ? R / (d * th) : 9, frac = Math.PI * rr * rr / (4 * cam.aspect);
      const cap = COVER_CAP; if (frac > cap) cov = Math.max(.45, Math.sqrt(cap / frac));
    }
    u.uCov.value = cov;
    // 效能：品質係數（主程式每格寫在 globalThis.__fxq，1＝全品質、慢的時候降到約 0.4）→ 步進數；特效外框佔掉大半個畫面時再降一點（分三級 1／0.85／0.7 倍、進出留緩衝，顆粒才不會跟著鏡頭距離閃；佔約 7 成以下不動）
    const pe = cam.projectionMatrix.elements; let frac = 0;
    if (pe[15] === 0) { _cv.copy(u.uC.value).applyMatrix4(mesh.matrixWorld); const R = u.uH.value.length() * ws * .8, d = _cv.distanceTo(_cs.setFromMatrixPosition(cam.matrixWorld)), rr = d > R ? R * pe[5] / d : 9; frac = Math.PI * rr * rr * pe[0] / (4 * pe[5]); }
    const q0 = globalThis.__fxq, q = typeof q0 === 'number' && q0 > 0 ? Math.min(1, q0) : 1; u.uQG.value = 1 + (u._qg || 0) * Math.min(1, (1 - q) / .6); 
    const nk = u._nk || 1; u._nk = nk === 1 ? (frac > 1.38 ? .7 : frac > .69 ? .85 : 1) : nk === .85 ? (frac > 1.38 ? .7 : frac < .51 ? 1 : .85) : (frac < 1.02 ? (frac < .51 ? 1 : .85) : .7);
    u.uQ.value = q * u._nk;
  };
}
const _q4 = new THREE.Quaternion();
function volMesh(body, { defines = {}, uniforms = {}, order = 10, near = [0, 0], hb = 1 } = {}) {
  const u = Object.assign({ uC: { value: new THREE.Vector3() }, uH: { value: new THREE.Vector3(1, 1, 1) }, uT: { value: 0 }, uFade: { value: 1 }, uSeed: { value: 0 }, uFrame: { value: 0 },
    uNear: { value: new THREE.Vector2(...near) }, uWS: { value: 1 }, uNearOn: { value: 0 }, uCov: { value: 1 }, uHB: { value: hb }, uQ: { value: 1 }, uQG: { value: 1 } }, uniforms);
  u._qg = defines.STEPS > 10 ? .22 : 0;   // 效能：步數降到最低時補多少亮度（手機版步數本來就在下限 → 不補）
  const mat = new THREE.ShaderMaterial({
    uniforms: u, defines, vertexShader: VS, fragmentShader: COMMON + CORE + body + MAIN,
    transparent: true, depthWrite: false, side: THREE.BackSide,
    blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
  });
  const mesh = new THREE.Mesh(BOX, mat); mesh.frustumCulled = false; mesh.renderOrder = order;
  viewHook(mesh, u);
  const setBox = (min, max) => { u.uC.value.addVectors(min, max).multiplyScalar(.5); u.uH.value.subVectors(max, min).multiplyScalar(.5); };
  return { mesh, mat, u, setBox };
}
function qDefs(mobile, steps, stepsM, extra = {}) { return Object.assign({ JIT: '0.0', STEPS: mobile ? stepsM : steps, OCT_W: mobile ? 3 : 4, OCT_F: mobile ? 1 : 2 }, mobile ? {} : { CORE2: 1 }, extra); }

// ───────────────────────── 火星／碎屑（GPU 算位置，不閃爍） ─────────────────────────
function nearOnHook(mesh, u) { mesh.onBeforeRender = (r, sc, cam) => { nearState(r, cam, u); }; }
const setNear = (list, near) => { for (const s of list) s.u.uNear.value.set(near[0], near[1]); };
const SPARK_VS = /* glsl */`
attribute vec4 aR; attribute vec4 aS;
uniform float uT,uLife,uSize,uStretch,uSpd,uGrav,uRad,uLen,uDelay,uSc,uMaxL,uFloor;
uniform vec3 uUp,uDir; uniform vec2 uNear; uniform float uNearOn;
varying vec2 vUv; varying float vA; varying float vHeat;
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
  vec4 mv=modelViewMatrix*vec4(pos,1.);
  if(uNearOn>.5&&uNear.y>0.&&projectionMatrix[3][3]<.5) vA*=smoothstep(uNear.x,uNear.y,length(mv.xyz));   // V0.1.27 PX1：近鏡頭淡出
  vec2 v2=(modelViewMatrix*vec4(vel,0.)).xy; float sp2=length(v2);
  vec2 ax=sp2>1e-5?v2/sp2:vec2(0.,1.); vec2 ay=vec2(-ax.y,ax.x);
  float sc=length(modelViewMatrix[0].xyz);
  float sz=uSize*sc*(.6+.7*aS.y); float len=sz+min(sp2*uStretch,sz*uMaxL);
  mv.xy+=ax*position.y*len+ay*position.x*sz;
  vUv=position.xy*2.;
  vec4 m3=mv; m3.z+=position.z*sz;
  gl_Position=vA<=0.?vec4(2.,2.,2.,1.):projectionMatrix*m3;
}`;
const SPARK_FS = /* glsl */`
varying vec2 vUv; varying float vA; varying float vHeat;
void main(){
  // V0.1.27 PX1：硬邊菱形碎火（不是柔光圓點）；2 階：餘燼 #C2300A／黃 #FFB84A
  float d=abs(vUv.x)+abs(vUv.y); if(d>1.||vA<.06) discard;
  vec3 c=mix(vec3(.76,.188,.04),vec3(1.,.722,.29),step(.6,vHeat)*step(d,.55));
  float a=min(1.,vA*1.3);
  gl_FragColor=vec4(c*a,a);
}`;
function makeSparks({ count, mode, seed = 1, order = 12, size = .012, stretch = .03, spd = 1, life = 1, grav = 0, rad = .3, len = .5, delay = 0, maxL = 9 }) {
  const g = new THREE.InstancedBufferGeometry(); const pl = new THREE.IcosahedronGeometry(0.5, 1);   /* 立體：每顆火花是一顆橢球，不是平面方片 */
  g.index = pl.index; g.setAttribute('position', pl.attributes.position);
  const R = rng(seed * 97 + mode * 13 + 5); const aR = new Float32Array(count * 4), aS = new Float32Array(count * 4);
  for (let i = 0; i < count * 4; i++) { aR[i] = R(); aS[i] = R(); }
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(aR, 4)); g.setAttribute('aS', new THREE.InstancedBufferAttribute(aS, 4)); g.instanceCount = count;
  const u = { uT: { value: 0 }, uLife: { value: life }, uSize: { value: size }, uStretch: { value: stretch }, uSpd: { value: spd }, uGrav: { value: grav }, uRad: { value: rad }, uLen: { value: len }, uDelay: { value: delay }, uSc: { value: 1 }, uMaxL: { value: maxL }, uFloor: { value: -99 }, uUp: { value: new THREE.Vector3(0, 1, 0) }, uDir: { value: new THREE.Vector3(1, 0, 0) }, uNear: { value: new THREE.Vector2(0, 0) }, uNearOn: { value: 0 } };
  const mat = new THREE.ShaderMaterial({ uniforms: u, defines: { MODE: mode }, vertexShader: SPARK_VS, fragmentShader: SPARK_FS, side: THREE.DoubleSide, transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor });
  const mesh = new THREE.Mesh(g, mat); mesh.frustumCulled = false; mesh.renderOrder = order; nearOnHook(mesh, u);
  return { mesh, u, dispose() { g.dispose(); pl.dispose(); mat.dispose(); } };
}

// 立體碎石（不規則的焦黑石塊：本體一般混色、邊緣橘色熱光；會翻滾、受重力）
const DEB_VS = /* glsl */`
attribute vec4 aR; attribute vec4 aS;
uniform float uT,uLife,uSpd,uGrav,uRad,uSize,uFloor; uniform vec3 uUp; uniform vec2 uNear; uniform float uNearOn;
varying vec3 vN; varying vec3 vV; varying vec3 vP; varying float vLf; varying float vHot;
vec3 rndDir(vec4 r){ float z=r.y*2.-1.; float a=r.z*6.2832; float s=sqrt(max(1.-z*z,0.)); return vec3(s*cos(a),z,s*sin(a)); }
mat3 rotAx(vec3 a,float t){ a=normalize(a); float c=cos(t),s=sin(t),o=1.-c;
  return mat3(c+a.x*a.x*o, a.y*a.x*o+a.z*s, a.z*a.x*o-a.y*s, a.x*a.y*o-a.z*s, c+a.y*a.y*o, a.z*a.y*o+a.x*s, a.x*a.z*o+a.y*s, a.y*a.z*o-a.x*s, c+a.z*a.z*o); }
void main(){
  float tt=uT; float life=uLife*(.55+.45*aS.x); vLf=tt/life; vHot=aS.z;
#ifdef SMK
  // V0.1.27 PX1：低多邊形焦黑煙塊：從中心往外、往上翻，先長大再縮掉（不是柔光霧）
  tt=max(uT-aS.w*.12,0.); vLf=tt/life;
  vec3 d0=normalize(rndDir(aR)*vec3(1.,.5,1.)+uUp*.25); float sp=uSpd*(.5+.6*aS.y);
  vec3 c=d0*(uRad+sp*(1.-exp(-2.2*tt))/2.2)+uUp*uGrav*tt*(.6+.6*aS.x);
  mat3 R=rotAx(vec3(aR.x-.5,aS.w-.5,aR.y-.4)+.01,tt*(.8+aS.w)+aR.w*6.);
  float gr=smoothstep(0.,.25,vLf)*(1.-smoothstep(.6,1.,vLf));
  vec3 sc=vec3(1.+.4*aR.w,.8+.3*aS.x,1.+.3*aS.y)*uSize*(.6+.8*aS.y)*gr;
#else
  vec3 d0=normalize(rndDir(aR)+uUp*.35); float sp=uSpd*(.5+.8*aS.y);
  float k=1.6; vec3 c=d0*(uRad+sp*(1.-exp(-k*tt))/k)-uUp*uGrav*tt*tt*.5;
  float fh=dot(c,uUp)-uFloor; if(fh<0.) c-=uUp*fh;
  mat3 R=rotAx(vec3(aR.x-.5,aS.w-.5,aR.y-.4)+.01,tt*(4.+8.*aS.w)+aR.w*6.);
  vec3 sc=vec3(.6+.6*aR.w,1.+.9*aS.x,.7+.5*aS.y)*uSize*(.35+1.3*aS.y*aS.y)*(1.-.4*clamp(vLf,0.,1.));
#endif
  if(uNearOn>.5&&uNear.y>0.&&projectionMatrix[3][3]<.5) sc*=smoothstep(uNear.x,uNear.y,length((modelViewMatrix*vec4(c,1.)).xyz));   // V0.1.27 PX1：近鏡頭的碎塊縮小消失
  vec3 p=R*(position*sc); vN=normalize(normalMatrix*(R*normal)); vP=position+aR.xyz*7.;
  vec4 mv=modelViewMatrix*vec4(c+p,1.); vV=-mv.xyz;
  gl_Position=vLf>=1.?vec4(2.,2.,2.,1.):projectionMatrix*mv;
}`;
const DEB_FS = /* glsl */`
varying vec3 vN; varying vec3 vV; varying vec3 vP; varying float vLf; varying float vHot;
float hh(vec3 p){ p=fract(p*.3183+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
void main(){
  vec3 n=normalize(vN), v=normalize(vV);
  float l=clamp(dot(n,normalize(vec3(.3,.8,.5)))*.6+.4,0.,1.);
#ifdef SMK
  { float a=.92*step(vLf,1.); vec3 c=mix(vec3(.102,.078,.07),vec3(.227,.18,.157),step(.62,l)); gl_FragColor=vec4(c*a,a); return; }
#endif
  float h=clamp(1.-vLf,0.,1.);
  float fr=pow(1.-abs(dot(n,v)),2.2);
  // 焦黑本體（一般混色，亮背景也看得到）＋菲涅耳橘色熱邊＋少許熔岩斑點
  vec3 col=mix(vec3(.05,.036,.03),vec3(.2,.13,.09),hh(floor(vP*3.)))*(.35+.75*l);
  float hot=h*(.55+.45*vHot);
  vec3 glow=mix(vec3(1.,.32,.05),vec3(1.,.72,.3),hot*hot);
  col+=glow*step(.55,fr)*hot*.9+glow*step(.82,hh(floor(vP*5.)+1.7))*hot*.7;   // V0.1.27 PX1：熱邊改硬邊色帶
  float a=smoothstep(1.,.8,vLf);
  gl_FragColor=vec4(col*a,a);
}`;
function rockChunk(seed) {   // 頂點亂數推移的二十面體（不規則碎石，平面著色看得到稜角）
  const g = new THREE.IcosahedronGeometry(1, 1), pa = g.attributes.position, v = new THREE.Vector3();
  const key = (x, y, z) => Math.round(x * 1e3) + ',' + Math.round(y * 1e3) + ',' + Math.round(z * 1e3), R = rng(seed * 53 + 11), cache = new Map();
  for (let i = 0; i < pa.count; i++) { v.fromBufferAttribute(pa, i); const k = key(v.x, v.y, v.z); let d = cache.get(k); if (d === undefined) { d = .68 + R() * .5; cache.set(k, d); } v.multiplyScalar(d); pa.setXYZ(i, v.x, v.y * .8, v.z); }
  g.computeVertexNormals(); return g;
}
function makeDebris({ count, seed = 1, order, size = .03, spd = 1.5, life = .6, grav = 2, rad = .1, smoke = false }) {
  const base = smoke ? new THREE.IcosahedronGeometry(1, 0) : rockChunk(seed);
  const g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', base.attributes.position); g.setAttribute('normal', base.attributes.normal);
  const R = rng(seed * 31 + 7); const aR = new Float32Array(count * 4), aS = new Float32Array(count * 4);
  for (let i = 0; i < count * 4; i++) { aR[i] = R(); aS[i] = R(); }
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(aR, 4)); g.setAttribute('aS', new THREE.InstancedBufferAttribute(aS, 4)); g.instanceCount = count;
  const u = { uT: { value: 0 }, uLife: { value: life }, uSpd: { value: spd }, uGrav: { value: grav }, uRad: { value: rad }, uSize: { value: size }, uFloor: { value: -99 }, uUp: { value: new THREE.Vector3(0, 1, 0) }, uNear: { value: new THREE.Vector2(0, 0) }, uNearOn: { value: 0 } };
  const mat = new THREE.ShaderMaterial({ uniforms: u, defines: smoke ? { SMK: 1 } : {}, vertexShader: DEB_VS, fragmentShader: DEB_FS, transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor });
  const mesh = new THREE.Mesh(g, mat); mesh.frustumCulled = false; mesh.renderOrder = order ?? (smoke ? 9 : 13); nearOnHook(mesh, u);   // 煙塊畫在火後面（從火的邊緣露出來）
  return { mesh, u, dispose() { g.dispose(); base.dispose(); mat.dispose(); } };
}

// ───────────────────────── 火球（元素球／子彈／隕石共用） ─────────────────────────
const FLAMEBALL = /* glsl */`
uniform float uRc,uShell,uReach,uNs,uNa,uSpd,uDen,uHot,uGlow,uGlowR,uCsc,uSmoke,uFv,uFront,uLift,uTaper,uDark;
uniform vec3 uWup;
uniform vec3 uUp; uniform mat3 uRot;
float flame(vec3 p,out float heat,out float smk){
  vec3 u=uUp; float h=dot(p,u); vec3 lat=p-u*h;
  float R0=uRc+uShell;
  float hs=h>0.?h*R0/(R0+uReach):h;
  float upn=h/max(length(p),1e-4);
  vec3 a=perpA(u); vec3 b=cross(u,a);
  vec3 q=vec3(dot(p,a)*uNs,dot(p,b)*uNs,h*uNa-uT*uSpd)+uSeed;
  float n=lick(q)*1.15;
  float lift=uLift*smoothstep(-.25,1.,upn)*(.25+n);
  float tap=1.+max(h,0.)/(R0+uReach)*uTaper;
  float d=length(lat*tap+u*hs)-(n-.45)*uShell*.7-lift;
  float f=1.-(d-uRc)/(uShell*(.62+.38*smoothstep(-1.,.4,upn)));
  smk=0.;
#ifdef SMOKE
  if(f<=-.9){ heat=0.; return 0.; }
#else
  if(f<=-.1){ heat=0.; return 0.; }
#endif
  float v=f*uFv+(n-.64)*1.5-.04;
  heat=clamp(f*.6+n*.5,0.,1.3)*uHot;
#ifdef SMOKE
  // 拖尾外圍的煙：只在火焰後段
  float tail=smoothstep(R0*1.,R0*2.6,h);
  float fo=f+(n-.5)*.6; smk=smoothstep(-.95,-.5,fo)*smoothstep(-.05,-.35,fo)*tail*uSmoke*smoothstep(-.1,.7,dot(normalize(lat+vec3(1e-4)),uWup));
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
  if(!done) a1=min(a1,tc);   // V0.1.27 PX1：核心是不透明的面，只算前面的火
  celInit();
  if(a1>a0){
    int ns=stepN(STEPS); float dt=(a1-a0)/float(ns); float t=a0+dt*ign(gl_FragCoord.xy);
    for(int i=0;i<ns;i++){
      vec3 pp=ro+rd*t; float ht,sm; float d=flame(pp,ht,sm);
      float fc=max(dot(normalize(pp),-rd),0.); d*=mix(1.,uFront,fc*fc);
      celAdd(t,d*1.6,ht,sm*1.4,.5+.5*dot(normalize(pp),uWup));
      t+=dt;
    }
  }
#ifdef ROCK
  vec4 under=vec4(0.);
  if(!done){ under=rockCore(ro+rd*tc,vec3(0.),uRc,rd,uRot,uT); under*=nearK(tc); }
  acc=overP(celOut(),under);
#else
  if(!done){ vec4 fc=fireCore(ro+rd*tc,vec3(0.),uRc,rd,uRot,uT,uHot,uCsc); float k=nearK(tc); gD=max(gD,k); gH=max(gH,fc.a*step(.3,k)); }
  acc=celOut();
#endif
}`;
function makeFlameball(P, mobile, seed, extraDefs = {}, order = 10) {
  const v = volMesh(FLAMEBALL, {
    order, near: P.near || [0, 0], hb: P.hb ?? 1, defines: qDefs(mobile, P.steps || 14, P.stepsM || 8, Object.assign({ JIT: '0.0' }, extraDefs)),   /* 抖動整格（配 IGN＋每格偏移）：不會出現一層層的切片橫紋 */
    uniforms: {
      uRc: { value: P.rc }, uShell: { value: P.shell }, uReach: { value: P.reach }, uNs: { value: P.ns }, uNa: { value: P.na }, uSpd: { value: P.spd },
      uDen: { value: P.den }, uHot: { value: 1 }, uGlow: { value: P.glow }, uGlowR: { value: P.glowR }, uCsc: { value: P.csc || 1 }, uSmoke: { value: P.smoke || 0 }, uFv: { value: P.fv || .95 }, uFront: { value: P.front ?? .18 }, uLift: { value: P.lift || 0 }, uTaper: { value: P.taper ?? 1.4 }, uDark: { value: P.dark ?? .4 },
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
    for (const k of ['x', 'y', 'z']) {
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
  float n=rdg(vn(q),6.)*(.55+.45*vn(q*2.1+3.));
  float env=smoothstep(uRc*.75,uRc*1.25,h)*smoothstep(1.55,.75,h)*smoothstep(.3+.2*h,.05,rl);
  d=n*env*(1.-uFly);
  // 偶爾一小團往上竄的火苗
  fl=0.; flh=0.;
  for(int i=0;i<2;i++){
    float ph=uT*.42+float(i)*.5; float id=floor(ph)+float(i)*17.; ph=fract(ph);
    float on=step(.4,hh1(id));
    vec3 c=uUp*(uRc+.04+ph*.8)+(a*(hh1(id*3.1)-.5)+b*(hh1(id*5.7)-.5))*uRc*.9;
    float rr=.1*(1.-ph*.6)*(.7+.6*hh1(id*9.3));
    vec3 dp=p-c; float up=dot(dp,uUp); float dd=length(dp-uUp*up*(up>0.?.72:.3))/rr*(1.+max(up,0.)/rr*.12);   // 往上拉長、上端變尖的火苗
    float v=on*(1.-ph*ph)*smoothstep(1.,.2,dd+(vn(p*18.-uUp*uT*5.)-.5)*.8);
    if(v>fl){ fl=v; flh=.45+.6*(1.-dd)*(1.-ph); }
  }
  fl*=(1.-uFly);
}
void effect(vec3 ro,vec3 rd,float t0,float t1,inout vec4 acc){
  vec2 sb=boxHit(ro,rd,uB0,uB1); float a0=max(sb.x,t0), a1=min(sb.y,t1);
  // V0.1.27 PX1：拿掉柔的熱氣絲和周圍暖光（B4 不准光暈）；只留偶爾往上竄的小火舌（平面色帶）
  celInit();
  if(a1>a0&&uFly<.98){
    int ns=stepN(STEPS); float dt=(a1-a0)/float(ns); float t=a0+dt*ign(gl_FragCoord.xy);
    for(int i=0;i<ns;i++){
      float d,fl,fh; field(ro+rd*t,d,fl,fh);
      celAdd(t,fl*1.4,fh,0.,0.);
      t+=dt;
    }
  }
  acc=celOut();
}`;
function makeHeatEnv(mobile, seed) {
  const v = volMesh(HEATENV, { order: 9, defines: qDefs(mobile, 12, 6), uniforms: { uUp: { value: new THREE.Vector3(0, 1, 0) }, uB0: { value: new THREE.Vector3() }, uB1: { value: new THREE.Vector3() }, uRc: { value: .33 }, uFly: { value: 0 }, uGlowA: { value: 1 } } });
  v.u.uSeed.value = seed * 1.7 % 20;
  v.setBox(new THREE.Vector3(-1.25, -1.25, -1.25), new THREE.Vector3(1.25, 1.6, 1.25));
  const b0 = v.u.uB0.value, b1 = v.u.uB1.value;
  v.fitSub = (u) => { for (const k of ['x', 'y', 'z']) { const p0 = u[k] * .2, p1 = u[k] * 1.55, r = .5 * Math.sqrt(Math.max(0, 1 - u[k] * u[k])) + .02; b0[k] = Math.min(p0, p1) - r; b1[k] = Math.max(p0, p1) + r; } };
  v.fitSub(v.u.uUp.value);
  return v;
}

// 1. 元素物件（手上那顆）
export function createOrb(opts = {}) {
  const { mobile = false, seed = 1, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const P = { rc: .2, shell: .16, reach: .16, lift: .42, ns: 6, na: 3.4, spd: 4.2, den: .8, glow: 1, glowR: .26, steps: 22, stepsM: opts.stepsM ?? 10, dark: .7, hb: opts.hb ?? 1 };   /* 手機步數 7 → 10（切片橫紋），飛行拖尾在手機縮短（reachK）抵銷效能 */
  const reachK = mobile ? .62 : 1;   // 使用者：不要明顯的球體、要狂野 → 火心小、火舌長而亂
  const fb = makeFlameball(P, mobile, seed); obj.add(fb.mesh);
  const em = makeSparks({ count: mobile ? 10 : 26, mode: 0, seed, order: 11, size: .015, stretch: .02, spd: .4, rad: .3, len: .95 });
  const env = makeHeatEnv(mobile, seed); fb.u._noCov = env.u._noCov = true;   // 2026-12-18：火球、火彈不壓淡、不降飽和（手機直式球離鏡頭近、佔畫面大時會被降成灰白色）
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
      u.uReach.value = (P.reach + fly * .8) * reachK; u.uLift.value = P.lift * (1 - .5 * fly) + .04 * pulse + heat * .08;
      u.uShell.value = P.shell + heat * .03;
      u.uNa.value = P.na / (1 + fly * 1.6); u.uSpd.value = P.spd + fly * 4;
      u.uHot.value = .97 + .06 * pulse + heat * .1;
      spinMat(u.uRot.value, age); fb.fit();
      em.u.uT.value = age; em.u.uUp.value.copy(fl); em.u.uLen.value = .95 - fly * .2; em.u.uSpd.value = .4 + fly * .6;
      const eu = env.u; eu.uT.value = age; eu.uUp.value.copy(upL); eu.uFly.value = fly; eu.uGlowA.value = (.85 + .3 * pulse + heat * .3) * (1 - .4 * fly); env.fitSub(upL);
      return true;
    },
    dispose() { fb.mat.dispose(); em.dispose(); env.mat.dispose(); },
  };
}

// 2. 子彈：小火球彈＋往後拉長的火舌
export function createBolt(opts = {}) {
  const { mobile = false, seed = 2, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const P = { rc: .085, shell: .06, reach: 1.0, ns: 24, na: 1.1, spd: 16, den: .9, glow: 1.1, glowR: .2, csc: .8, steps: 20, stepsM: 8, taper: 1.1, front: .5, dark: .3, near: nearOpt(opts, [.25, .6]), hb: opts.hb ?? 1 };
  const fb = makeFlameball(P, mobile, seed); obj.add(fb.mesh); fb.u._noCov = true;   // 2026-12-18：同火球
  const sp = makeSparks({ count: mobile ? 10 : 22, mode: 4, seed, order: 11, size: .009, stretch: .015, spd: 1.6, rad: .09, len: .9, grav: .05 });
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
      spinMat(u.uRot.value, age * 3, 1.5); fb.fit();
      sp.u.uT.value = age; sp.u.uDir.value.copy(dirL); sp.u.uUp.value.copy(upL);
      return true;
    },
    dispose() { fb.mat.dispose(); sp.dispose(); },
  };
}

// 7. 天降火流星：岩心＋火焰＋很長的拖尾＋煙
// opts.from / opts.to（obj 本身座標；主程式把 obj 放在落點，to=原點）、opts.dur（秒）：沿路徑從 from 砸到 to，到了回傳 false（爆炸由主程式做）
// 沒給 from（預覽頁）：停在原點、火焰朝 opts.dir 的反方向（舊行為）
export function createMeteor(opts = {}) {
  const { mobile = false, seed = 7, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const body = new THREE.Group(); obj.add(body);   // 會移動的本體（岩心＋火焰＋火星都跟著它）
  const P = { rc: .26, shell: .22, reach: 2.6, ns: 6.5, na: 1.0, spd: 7, den: 1.45, glow: 1.3, glowR: .5, steps: 24, stepsM: 9, smoke: .6, taper: .55, lift: .06, front: .8, dark: .4, near: nearOpt(opts, [.8, 2]), hb: opts.hb ?? 1 };
  const fb = makeFlameball(P, mobile, seed, mobile ? { ROCK: 1 } : { ROCK: 1, SMOKE: 1 }); body.add(fb.mesh);
  const sp = makeSparks({ count: mobile ? 18 : 46, mode: 4, seed, order: 11, size: .016, stretch: .02, spd: .9, rad: .28, len: 2.4, grav: .25 });
  const deb = makeSparks({ count: mobile ? 6 : 14, mode: 4, seed: seed + 3, order: 11, size: .03, stretch: .004, spd: .6, rad: .3, len: 1.6, grav: .4 });
  body.add(sp.mesh, deb.mesh); setNear([sp, deb], fb.u.uNear.value.toArray());
  const moving = !!opts.from;
  const to = opts.to ? new THREE.Vector3().copy(opts.to) : new THREE.Vector3(), from = moving ? new THREE.Vector3().copy(opts.from) : to.clone();
  const DUR = Math.max(.05, opts.dur ?? opts.fallTime ?? .9), dist = from.distanceTo(to);
  const wd = new THREE.Vector3(.55, -1, .25).normalize();
  if (moving && dist > 1e-4) wd.subVectors(to, from).normalize(); else if (opts.dir) wd.copy(opts.dir).normalize();
  const path = (u, out) => out.copy(from).lerp(to, u * u * .35 + u * .65);   // 越落越快
  let age = 0; const dirL = new THREE.Vector3(), upL = new THREE.Vector3();
  body.position.copy(from);
  return {
    obj,
    update(t, dt, state = {}) {
      age += dt || 0;
      if (!moving && state.dir) wd.copy(state.dir).normalize();
      const u = moving ? Math.min(1, age / DUR) : 0;
      if (moving) path(u, body.position);
      // body 跟 obj 同方向（沒有旋轉）→ obj 座標的飛行方向就是火焰網格自己的座標方向
      if (moving) dirL.copy(wd); else toLocal(fb.mesh, wd, dirL);
      toLocal(fb.mesh, WUP, upL);
      const f = fb.u; f.uT.value = age; f.uUp.value.copy(dirL).negate();   // 火焰／拖尾朝飛行反方向
      // 拖尾：一出現先短、跟著飛過的距離拉長（不會從半空中憑空長出一整條）
      const trav = moving ? dist * (u * u * .35 + u * .65) : 99;
      f.uReach.value = Math.min(P.reach * (.3 + .7 * easeOut(age / .35)), .35 + trav * .9);
      f.uHot.value = 1.18; spinMat(f.uRot.value, age * 2, 1.2, .6); fb.fit();
      f.uWup.value.copy(upL);
      const fade = moving ? sstep(0, .08, age) : 1; f.uFade.value = fade;
      for (const s of [sp, deb]) { s.u.uT.value = age; s.u.uDir.value.copy(dirL); s.u.uUp.value.copy(upL); s.u.uLen.value = Math.min(s === sp ? 2.4 : 1.6, .3 + trav); }
      return moving ? u < 1 : true;
    },
    dispose() { fb.mat.dispose(); sp.dispose(); deb.dispose(); },
  };
}

// ───────────────────────── 爆炸／大範圍爆發 ─────────────────────────
const BURST = /* glsl */`
uniform float uK,uR,uW,uNs,uRm,uCore,uSmoke,uDen,uInner; uniform vec3 uCtr;
uniform vec3 uUp;
#ifdef NOVA
uniform float uRR,uRW,uRH,uRK;
#endif
// 球殼火環：上半部較厚、火舌往上
void shellF(vec3 p0,out float d,out float heat,out float sm){
  vec3 p=p0-uCtr; float r=length(p); vec3 n=p/max(r,1e-4); float upn=dot(n,uUp);
  const mat3 RM=mat3(.8,.6,0.,-.48,.64,.6,.36,-.48,.8);
  vec3 q=RM*(p*uNs/uRm-uUp*uT*2.4)+uSeed;
  float nn=rfbm(q);
  float w=uW*(1.+1.3*max(upn,0.)*nn);
  float off=(r-uR-(nn-.5)*uW*1.4)/w;
  float sh=1.-abs(off);
  float v=sh+(nn-.55)*1.3-uK*.5;
  d=smoothstep(0.,.7,v);
  float fil=rdg(vn(q*1.5+7.),5.);
  heat=clamp(.22+sh*.45+nn*.55+fil*.4*sh-uK*.7,0.,1.35);
  float se=smoothstep(.0,.8,1.-abs((r-uR*1.12)/(uW*1.6+uR*.18)))*uSmoke;
  sm=se>.001?se*smoothstep(.45,.75,fbm(q*.5+3.))*(.5+.5*max(upn,0.)):0.;
#ifdef NOVA
  float gcl=smoothstep(-.02,.08,dot(p0,uUp)); d*=gcl; sm*=gcl;
#endif
}
#ifdef NOVA
// 地面火環：水平環＋往上竄的火舌＋往內的放射火絲＋中間的煙
void ringF(vec3 p,out float d,out float heat,out float sm){
  float h=dot(p,uUp); vec3 lat=p-uUp*h; float rl=length(lat);
  vec3 q=vec3(lat*uNs/uRm*1.3)+uUp*(h*uNs/uRm*.6-uT*2.6)+uSeed;
  float nn=rfbm(q);
  float tall=uRH*(.25+nn*1.5);
  float dr=(rl-uRR)/uRW; float dh=max(h,0.)/tall+max(-h,0.)/.04;
  float ring=1.-length(vec2(dr,dh))+(nn-.5)*.8;
  d=smoothstep(0.,.45,ring);
  vec3 dn=lat/max(rl,1e-4);
  float st=1.4*smoothstep(.3,.8,rdg(vn(dn*13.+uSeed+11.),8.))*smoothstep(uRR*1.02,uRR*.3,rl)*smoothstep(uRR*.08,uRR*.3,rl)*smoothstep(.06,0.,abs(h-.015))*(.4+.6*nn);
  heat=clamp(.24+ring*.5+nn*.45,0.,1.3);
  if(st*.9>d) heat=max(heat,.75+st*.3);
  d=max(d,min(st,1.)*.9)*uRK; heat*=mix(.6,1.,uRK);
  float se=smoothstep(uRR*.85,uRR*.1,rl)*smoothstep(.3,0.,abs(h-.12))*uSmoke;
  sm=se>.001?se*smoothstep(.42,.72,fbm(q*.7+5.))*1.4:0.;
}
#endif
// V0.1.27 PX1：每一段各自算平面色帶剪影，再依前後順序疊（不再一層層半透明累加 → 不會變成一團柔光）
vec4 seg(vec3 ro,vec3 rd,float a,float b,int n,int kind){
  if(b<=a) return vec4(0.);
  celInit();
  float dt=(b-a)/float(n); float t=a+dt*ign(gl_FragCoord.xy);
  for(int i=0;i<n;i++){   // 效能：以前是寫死 64 圈再跳出，改成直接跑 n 圈
    float d,ht,sm; vec3 p=ro+rd*t;
#ifdef NOVA
    if(kind==1) ringF(p,d,ht,sm); else
#endif
    shellF(p,d,ht,sm);
    if(kind==0){ float r=length(p-uCtr)/uR; float cr=smoothstep(.75,.35,r)*uCore; d=max(d,cr); ht=max(ht,.8+.35*cr); }   // 中心熾熱核（小）
    celAdd(t,d*1.5,ht,sm*1.3,.5+.5*dot(normalize(p-uCtr),uUp));
    t+=dt;
  }
  return celOut();
}
void effect(vec3 ro,vec3 rd,float t0,float t1,inout vec4 acc){
  float Ro=uR+uW*2.6+uR*.25;
  vec2 o=sphHit(ro,rd,uCtr,Ro);
  int n=stepN(STEPS)/2;
#ifdef NOVA
  // 地面火環分成火球前、後兩段
  float hm=uRH*1.7; float dz=dot(rd,uUp); float s0=(-.05-dot(ro,uUp))/dz, s1=(hm-dot(ro,uUp))/dz;
  float sa=max(min(s0,s1),t0), sb=min(max(s0,s1),t1);
  float midT=dot(uCtr-ro,rd);
  vec4 ringA=seg(ro,rd,sa,min(sb,midT),n,1), ringB=seg(ro,rd,max(sa,midT),sb,n,1);
  acc=overP(ringA,overP(seg(ro,rd,max(o.x,t0),min(o.y,t1),n*2,0),ringB));
#else
  acc=seg(ro,rd,max(o.x,t0),min(o.y,t1),n*2,0);
#endif
}`;
function makeBurst(mobile, seed, nova, order, near = [0, 0], hb = 1) {
  const defs = qDefs(mobile, nova ? 18 : 16, nova ? 8 : 7, nova ? { NOVA: 1 } : {});
  if (mobile) defs.MOBILE = 1;
  const v = volMesh(BURST, {
    order, near, hb, defines: defs,
    uniforms: { uK: { value: 0 }, uR: { value: .2 }, uW: { value: .1 }, uNs: { value: 5 }, uRm: { value: .6 }, uCore: { value: 1 }, uInner: { value: 1 }, uCtr: { value: new THREE.Vector3() }, uSmoke: { value: 0 }, uDen: { value: 3.2 }, uUp: { value: new THREE.Vector3(0, 1, 0) }, uRR: { value: .2 }, uRW: { value: .1 }, uRH: { value: .3 }, uRK: { value: 1 } },
  });
  v.u.uSeed.value = (seed * 5.7) % 40;
  return v;
}

// 3. 命中爆炸（火球約 0.5 秒，黑煙拖到約 0.9 秒）
// 實心體積：中心白熱核心 → 外層翻滾的火（往上浮、上半拉長下半壓扁）→ 由外往內燒成深灰煙（一般混色：亮背景靠煙看得到）
const BOOM = /* glsl */`
uniform float uR,uK,uCore,uSmoke,uDen,uBurn,uNs; uniform vec3 uCtr,uUp;
void boomF(vec3 p0,out float fire,out float heat,out float sm,out float lit){
  vec3 p=p0-uCtr; float h=dot(p,uUp);
  vec3 ps=p-uUp*h*(h>0.?.3*uK:-.35*uK);                       // 上升形變：上半拉長、下半壓扁
  float r=length(ps)/uR;
  // 翻滾：雜訊跟著火球一起長大（貼在物質上），整體往上流、表面往外捲
  vec3 q=ps/uR*uNs-uUp*uT*1.3+uSeed;
  q+=(vec3(vn(q*.7+9.1),vn(q*.7+3.7),vn(q*.7+5.3))-.5)*1.05;   // 扭曲座標：一團團翻滾的火雲
#if OCT_F>1
  float nn=fbm(q)*1.21;
#else
  float nn=fbm(q)*1.82;   // 手機只有一層雜訊：換算成同樣的範圍
#endif
  float bil=1.-abs(vn(q*2.3+4.1)*2.-1.);
#if OCT_F>1
  float bil2=1.-abs(vn(q*5.1+1.3)*2.-1.);   // 細的一顆顆翻捲（近看不糊）
#else
  float bil2=.6;
#endif
  float body=1.-r-(nn-.55)*.8-(bil-.5)*.4-(bil2-.6)*.3;
  float dens=smoothstep(0.,.1,body);
  // 燒盡：從外、從下往內被煙吞掉；中心最後熄
  float fm=smoothstep(0.,.22,(1.-r)+(nn-.5)*.9+.6-uBurn*1.45-max(-h/uR,0.)*.35*uBurn);
  fire=dens*fm;
  float core=uCore*smoothstep(.8,0.,r+(nn-.5)*.35);
  heat=clamp(.36+(1.-r)*.9+(nn-.5)*1.1+(bil-.6)*.45+(bil2-.6)*.3-uBurn*.6,0.,1.2)*fm;   // 摺進去的地方暗紅、鼓出來的亮黃
  heat=max(heat,core*1.32); fire=max(fire,core);
  sm=dens*(1.-fm)*uSmoke*smoothstep(.25,.75,nn+(bil-.5)*.3)*1.2;   // 一團一團的煙（不是一整片）
  lit=fm;                                                       // 煙靠近火的地方被火照亮
}
void effect(vec3 ro,vec3 rd,float t0,float t1,inout vec4 acc){
  vec3 bc=uCtr+uUp*uR*.25; vec2 o=sphHit(ro,rd,bc,uR*1.75);
  float a0=max(o.x,t0), a1=min(o.y,t1);
  // V0.1.27 PX1：平面色帶火球＋兩階焦黑煙；鏡頭在爆炸裡（森林眼前）由 nearK 淡掉；拿掉周圍暖光
  celInit();
  if(a1>a0){
    int ns=stepN(STEPS); float dt=(a1-a0)/float(ns); float t=a0+dt*ign(gl_FragCoord.xy);
    for(int i=0;i<ns;i++){
      vec3 p=ro+rd*t; float f,ht,sm,lt; boomF(p,f,ht,sm,lt);
      celAdd(t,f,ht,sm*1.3,.5+.5*dot(normalize(p-uCtr),uUp));
      t+=dt;
    }
  }
  acc=celOut();
}`;
export function createExplosion(opts = {}) {
  const { mobile = false, seed = 3, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const inner = new THREE.Group(); obj.add(inner);   // V0.1.27 PX1：手機直式時整團縮小用
  const Rm = .5;
  const b = volMesh(BOOM, { order: 10, near: nearOpt(opts, [1.2, 2.8]), hb: opts.hb ?? 1, defines: qDefs(mobile, 22, 10), uniforms: { uR: { value: .1 }, uK: { value: 0 }, uCore: { value: 1 }, uSmoke: { value: 0 }, uDen: { value: 5.5 }, uBurn: { value: 0 }, uNs: { value: 2.1 }, uCtr: { value: new THREE.Vector3() }, uUp: { value: new THREE.Vector3(0, 1, 0) } } });
  b.u.uSeed.value = (seed * 5.7) % 40; inner.add(b.mesh);
  const sp = makeSparks({ count: mobile ? 22 : 56, mode: 1, seed, order: 12, size: .012, stretch: .05, spd: 2.6, life: .62, grav: 1.2, rad: .1, delay: .05 });
  const db = makeDebris({ count: mobile ? 14 : 32, seed, size: .014, spd: 1.9, life: .75, grav: 2.2, rad: .08 });
  const sk = makeSparks({ count: mobile ? 10 : 20, mode: 1, seed: seed + 5, order: 12, size: .018, stretch: .05, spd: 4.2, life: .3, grav: 1.5, rad: .04, maxL: 6 });   // V0.1.27 PX1：短碎火（以前是一圈放射長線，X4）
  const tg = makeSparks({ count: mobile ? 5 : 8, mode: 1, seed: seed + 9, order: 11, size: .045, stretch: .25, spd: 1.3, life: .45, grav: -.3, rad: .12, maxL: 3 });   // 外層拉長的火舌碎片
  const smc = makeDebris({ count: mobile ? 4 : 6, seed: seed + 21, smoke: true, size: .045, spd: 1.1, life: .85, grav: .5, rad: .22 });   // V0.1.27 PX1：低多邊形焦黑煙塊（外圍、往上翻）
  inner.add(sp.mesh, db.mesh, sk.mesh, tg.mesh, smc.mesh); setNear([sp, db, sk, tg, smc], b.u.uNear.value.toArray());
  let age = 0; const upL = new THREE.Vector3(), mn = new THREE.Vector3(), mx = new THREE.Vector3(), wp = new THREE.Vector3(), wsc = new THREE.Vector3();
  // 手機直式（森林／鏡頭模式）：整團爆炸（含煙）估計佔畫面 > 20% 就整團縮小（最小 0.3 倍）
  const portraitFit = () => {
    inner.scale.setScalar(1);
    if (!LASTCAM.ok || LASTCAM.xr || !LASTCAM.persp || LASTCAM.aspect >= 1) return;
    obj.updateWorldMatrix(true, false); obj.getWorldPosition(wp); obj.getWorldScale(wsc);
    const R = (Rm * 1.75 + .15) * wsc.x, d = wp.distanceTo(LASTCAM.pos), th = Math.tan(LASTCAM.fov * Math.PI / 360);
    const rr = d > R ? R / (d * th) : 9, frac = Math.PI * rr * rr / (4 * LASTCAM.aspect);
    if (frac > .2) inner.scale.setScalar(Math.max(.3, Math.sqrt(.2 / frac)));
  };
  return {
    obj,
    update(t, dt) {
      age += dt || 0; portraitFit();
      toLocal(b.mesh, WUP, upL);
      const u = b.u; u.uT.value = age + seed; u.uUp.value.copy(upL);
      u.uK.value = clamp01(age / .7);
      u.uR.value = .1 + (Rm - .1) * easeOut(age / .36) + .12 * age;
      u.uCore.value = Math.pow(1 - sstep(0, .3, age), 1.5) * 1.15;
      u.uBurn.value = sstep(.1, .7, age);
      u.uSmoke.value = sstep(.1, .28, age) * (1 - sstep(.5, .85, age));
      u.uCtr.value.copy(upL).multiplyScalar(.28 * age);   // 整團往上浮
      u.uFade.value = 1 - sstep(.72, .9, age);
      const R = u.uR.value * 1.75, c = u.uCtr.value; for (const k of ['x', 'y', 'z']) { const cc = c[k] + upL[k] * u.uR.value * .25; mn[k] = cc - R; mx[k] = cc + R; }
      b.setBox(mn, mx);
      for (const s of [sp, db, sk, tg, smc]) { s.u.uT.value = age; s.u.uUp.value.copy(upL); }
      b.mesh.visible = age < .92;
      return age < .95;
    },
    dispose() { b.mat.dispose(); sp.dispose(); db.dispose(); sk.dispose(); tg.dispose(); smc.dispose(); },
  };
}

// 4. 大範圍爆發（約 1 秒，地面火環衝擊波往外擴）
export function createNova(opts = {}) {
  const { mobile = false, seed = 4, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const Rm = .8, RR = 1.3;  /* 主 agent：0.95 會比傷害範圍小太多，取 1.3 */   // V0.1.27 PX1：中央火球 1.0→0.8、地面火環半徑 1.75→0.95（森林裡兩側不超過畫面寬 60%）
  const b = makeBurst(mobile, seed, true, 10, nearOpt(opts, [.8, 2]), opts.hb ?? .85); obj.add(b.mesh);
  b.setBox(new THREE.Vector3(-RR * 1.12, -.12, -RR * 1.12), new THREE.Vector3(RR * 1.12, Rm * 1.75, RR * 1.12));
  b.u.uRm.value = Rm; b.u.uNs.value = 4; b.u.uDen.value = 2.6;   // V0.1.27 PX1：雜訊頻率 6→4（大塊火舌，不再碎碎的）
  const sp = makeSparks({ count: mobile ? 30 : 80, mode: 1, seed, order: 12, size: .018, stretch: .05, spd: 3.6, life: 1, grav: 1.4, rad: .2, delay: .1 });
  const db = makeDebris({ count: mobile ? 16 : 40, seed, size: .0225, spd: 2.8, life: 1.05, grav: 2.4, rad: .15 });
  const sk = makeSparks({ count: mobile ? 10 : 22, mode: 1, seed: seed + 5, order: 12, size: .028, stretch: .05, spd: 6, life: .4, grav: 1.5, rad: .06, maxL: 6 });
  const smc = makeDebris({ count: mobile ? 5 : 8, seed: seed + 21, smoke: true, size: .08, spd: 1.4, life: 1.05, grav: .5, rad: .5 });   // V0.1.27 PX1：低多邊形焦黑煙塊
  obj.add(sp.mesh, db.mesh, sk.mesh, smc.mesh); setNear([sp, db, sk, smc], b.u.uNear.value.toArray());
  let age = 0; const upL = new THREE.Vector3();
  return {
    obj,
    update(t, dt) {
      age += dt || 0; const k = clamp01(age / 1);
      toLocal(b.mesh, WUP, upL);
      const u = b.u; u.uT.value = age + seed; u.uUp.value.copy(upL);
      // 中央火球（往上浮、逐漸散掉）
      u.uK.value = clamp01(age / .75); u.uR.value = .15 + (Rm * .62 - .15) * easeOut(age / .55);
      u.uW.value = .1 + .1 * k; u.uCore.value = Math.pow(1 - sstep(0, .45, age), 1.5) * 1.2;
      // 地面火環
      u.uRR.value = .2 + (RR - .2) * easeOut(age / .8); u.uRW.value = .12 + .1 * k; u.uRH.value = .36 * (1 - .45 * k) + .05;   // V0.1.27 PX1：地面火環矮一點（以前像兩面火牆）
      u.uCtr.value.copy(upL).multiplyScalar(u.uR.value * .7 + .05);
      u.uRK.value = 1 - sstep(.7, 1, age);
      u.uSmoke.value = sstep(.15, .45, age) * (1 - sstep(.75, 1, age)) * .9;
      u.uFade.value = 1 - sstep(.85, 1.02, age);
      for (const s of [sp, db, sk, smc]) { s.u.uT.value = age; s.u.uUp.value.copy(upL); s.u.uFloor.value = -.35; s.mesh.position.copy(upL).multiplyScalar(.35); }
      b.mesh.visible = age < 1.05;
      return age < 1.15;
    },
    dispose() { b.mat.dispose(); sp.dispose(); db.dispose(); sk.dispose(); smc.dispose(); },
  };
}

// ───────────────────────── 5. 火柱 ─────────────────────────
const PILLAR = /* glsl */`
uniform float uHt,uTop,uRad,uNs,uEnd,uDen,uSmoke; uniform vec3 uUp;
void field(vec3 p,out float d,out float heat,out float sm){
  float h=dot(p,uUp); vec3 lat=p-uUp*h; float rr=length(lat);
  float top=uTop*uHt; d=0.; heat=0.; sm=0.;
  vec3 a=perpA(uUp), b=cross(uUp,a);
  float y=clamp(h/max(top,.01),0.,1.);
  // 半徑：底部外擴、中段略收、頂端張開
  float rad=uRad*(.72+1.1*exp(-max(h,0.)*4.)+.55*smoothstep(.55,1.,y)+.08*sin(h*4.-uT*5.));
  vec3 q=vec3(dot(p,a)*uNs,dot(p,b)*uNs,h*1.15-uT*4.8)+uSeed;
  float n=rfbm(q);
  // 柱身：往上流的火絲；外圍火舌靠雜訊撕開
  float body=1.-rr/(rad*(1.+.5*n));
  float tipf=smoothstep(top+uRad*.9*(.4+n),top-uRad*.6,h);
  float base=smoothstep(-.06,.04,h);
  float v=body*1.3+(n-.5)*1.7-.25-uEnd*(.55+.8*(1.-y));
  d=smoothstep(0.,.35,v)*tipf*base;
  // 中空感：中心稍淡（俯視看得到圓筒）
  d*=.55+.45*smoothstep(.0,.55,rr/rad);
  heat=clamp(.28+body*.75+n*.45-y*.15+exp(-max(h,0.)*3.)*.2,0.,1.35);
  // 頂端翻滾 + 煙
  float ty=h-top;
  float se=smoothstep(-.1,.4,ty)*smoothstep(1.,.0,ty)*smoothstep(rad*1.6,rad*.3,rr)*uSmoke;
  sm=se>.001?se*smoothstep(.5,.75,fbm(q*.55+vec3(0.,0.,uT*.6)))*.55:0.;
}
void effect(vec3 ro,vec3 rd,float t0,float t1,inout vec4 acc){
  // V0.1.27 PX1：平面色帶火柱＋頂端兩階黑煙；拿掉地面暖光
  int ns=stepN(STEPS); float dt=(t1-t0)/float(ns); float t=t0+dt*ign(gl_FragCoord.xy);
  celInit();
  for(int i=0;i<ns;i++){
    vec3 p=ro+rd*t; float d,ht,sm; field(p,d,ht,sm);
    celAdd(t,d*1.3,ht,sm*1.6,vn(p*2.3+uSeed));
    t+=dt;
  }
  acc=celOut();
}`;
export function createPillar(opts = {}) {
  const { mobile = false, seed = 5, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const H = 3, Rd = .36;
  const v = volMesh(PILLAR, { order: 10, near: nearOpt(opts, [.8, 2]), hb: opts.hb ?? .8, defines: qDefs(mobile, 22, 8), uniforms: { uHt: { value: H }, uTop: { value: 0 }, uRad: { value: Rd }, uNs: { value: 5.5 }, uEnd: { value: 0 }, uDen: { value: 5 }, uSmoke: { value: 1 }, uUp: { value: new THREE.Vector3(0, 1, 0) } } });
  v.u.uSeed.value = seed * 3.3 % 30;
  obj.add(v.mesh);
  const em = makeSparks({ count: mobile ? 24 : 60, mode: 2, seed, order: 11, size: .016, stretch: .02, spd: .45, rad: Rd * 1.1, len: H * 1.15, life: H * 1.2 });
  obj.add(em.mesh); setNear([em], v.u.uNear.value.toArray());
  let age = 0; const upL = new THREE.Vector3(), mn = new THREE.Vector3(), mx = new THREE.Vector3();
  return {
    obj,
    update(t, dt) {
      age += dt || 0;
      toLocal(v.mesh, WUP, upL);
      const top = easeOut(age / .32), end = sstep(1.45, 2, age);
      const u = v.u; u.uT.value = age + seed; u.uTop.value = top; u.uEnd.value = end; u.uUp.value.copy(upL);
      u.uSmoke.value = sstep(.2, .6, age) * (1 - end);
      const L = H * top + .9, R = Rd * 2.1;
      for (const k of ['x', 'y', 'z']) { const c = upL[k] * L * .5, e = Math.abs(upL[k]) * L * .5 + R * Math.sqrt(Math.max(0, 1 - upL[k] * upL[k])) + .02; mn[k] = c - e - .06 * Math.abs(upL[k]); mx[k] = c + e; }
      v.setBox(mn, mx);
      em.u.uT.value = age; em.u.uUp.value.copy(upL); em.u.uLife.value = H * top * 1.2;
      em.mesh.visible = age < 2;
      return age < 2.05;
    },
    dispose() { v.mat.dispose(); em.dispose(); },
  };
}

// ───────────────────────── 6. 火焰漩渦（龍捲） ─────────────────────────
const VORTEX = /* glsl */`
uniform float uHt,uR0,uR1,uS,uK,uNs,uDen,uCore,uSmoke; uniform vec3 uUp;
void field(vec3 p,out float d,out float heat,out float sm){
  d=0.; heat=0.; sm=0.;
  p-=uUp*uHt*.45*(1.-uS);
  float h=dot(p,uUp); vec3 lat=p-uUp*h;
  float y=h/(uHt*uS);
  vec3 a=perpA(uUp), b=cross(uUp,a);
  float x=dot(lat,a), z=dot(lat,b); float rl=length(lat);
  float fr=(uR0+(uR1-uR0)*pow(clamp(y,0.,1.),1.25))*uS;   // 漏斗半徑：下窄上寬
  // 差速旋轉（內圈快）→ 雜訊自然被扯成螺旋火絲
  float om=uT*(2.2+1.6/(rl/uS+.25))+y*2.2;
  float c=cos(om),s=sin(om); vec2 xr=vec2(c*x-s*z,s*x+c*z);
  float th=atan(z,x);
  float spir=pow(.5+.5*cos(3.*th-y*11.-uT*6.+(vn(p*2.5/uS+uSeed)-.5)*2.),3.);
  vec3 q=vec3(xr*uNs/uS,h*1.6/uS-uT*1.5)+uSeed;
  float n=rfbm(q);
  float wall=1.-abs(rl-fr)/(fr*.3+.05*uS);
  float fill=smoothstep(fr*.9,0.,rl)*.25;
  float v=(rl<fr?max(wall,fill):wall)+(n-.5)*.75+(spir-.4)*2.1-.25;
  float env=smoothstep(-.03,.06,y)*smoothstep(1.08,.8,y+(n-.5)*.35);
  d=smoothstep(0.,.35,v)*env;
  heat=clamp(wall*.25+n*.3+spir*.5*smoothstep(.0,.6,wall+.3)+uK*.2+(1.-y)*.08,0.,1.35);
  // 收縮時中心越來越亮
  float cd=length(p-uUp*uHt*uS*.45)/(.06+.22*uCore);
  float co=smoothstep(1.,0.,cd)*uCore; d=max(d,co); heat=max(heat,co*1.4);
  float se=smoothstep(.85,1.15,y)*smoothstep(fr*1.4,fr*.3,rl)*uSmoke;
  sm=se>.001?se*smoothstep(.4,.7,fbm(q*.5+2.)):0.;
}
void effect(vec3 ro,vec3 rd,float t0,float t1,inout vec4 acc){
  // V0.1.27 PX1：平面色帶龍捲＋頂端兩階黑煙；拿掉中心柔光
  int ns=stepN(STEPS); float dt=(t1-t0)/float(ns); float t=t0+dt*ign(gl_FragCoord.xy);
  celInit();
  for(int i=0;i<ns;i++){
    vec3 p=ro+rd*t; float d,ht,sm; field(p,d,ht,sm);
    celAdd(t,d*1.3,ht,sm*1.6,vn(p*2.3+uSeed));
    t+=dt;
  }
  acc=celOut();
}`;
export function createVortex(opts = {}) {
  const { mobile = false, seed = 6, scale = 1 } = opts;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const H = 2.2, R0 = .09, R1 = .64;
  const v = volMesh(VORTEX, { order: 10, near: nearOpt(opts, [.8, 2]), hb: opts.hb ?? 1, defines: qDefs(mobile, 22, 8), uniforms: { uHt: { value: H }, uR0: { value: R0 }, uR1: { value: R1 }, uS: { value: 1 }, uK: { value: 0 }, uNs: { value: 4.5 }, uDen: { value: 5.5 }, uCore: { value: 0 }, uSmoke: { value: 0 }, uUp: { value: new THREE.Vector3(0, 1, 0) } } });
  v.u.uSeed.value = seed * 2.9 % 30;
  obj.add(v.mesh);
  const em = makeSparks({ count: mobile ? 24 : 60, mode: 3, seed, order: 11, size: .014, stretch: .012, spd: .5, rad: R1 * 1.2, len: H });
  obj.add(em.mesh);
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
      for (const k of ['x', 'y', 'z']) { const c = upL[k] * (L * .5 + off), e = Math.abs(upL[k]) * L * .5 + R; mn[k] = c - e; mx[k] = c + e; }
      v.setBox(mn, mx);
      v.mesh.visible = age < TC + .12; em.mesh.position.copy(upL).multiplyScalar(off);
      em.u.uT.value = age; em.u.uUp.value.copy(upL); em.u.uRad.value = R1 * 1.2 * S; em.u.uLen.value = H * S;
      em.mesh.visible = age < TC;
      if (age >= TC && !boom) { boom = createExplosion({ mobile, seed: seed + 11 }); boom.obj.scale.setScalar(1.7); obj.add(boom.obj); }
      if (boom) { boom.obj.position.copy(upL).multiplyScalar(H * .45); if (!boom.update(t, dt)) { boom.obj.visible = false; } }
      return age < TC + .82;
    },
    dispose() { v.mat.dispose(); em.dispose(); if (boom) boom.dispose(); },
  };
}

export const FIRE_FX = { createOrb, createBolt, createExplosion, createNova, createPillar, createVortex, createMeteor };
