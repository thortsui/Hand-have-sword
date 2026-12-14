// 火系 3D 特效模組：2 號「暗黑符文版」
// V0.3.1 fx2：全新風格（不是體積火焰）——黑曜石般的硬邊刃狀碎片（實心、會擋住後面），表面有熔岩細縫與切面發光細線；
//   細亮的光絲（拉長的火星）、餘燼、灰燼；地上的符文法陣（細線、七芒星、符文字，會掃描式畫出）＋地面受光與焦痕。
//   發光克制：碎片本身是黑的，只有縫和邊亮 → 亮背景（白天街道）上輪廓一樣清楚。
// 匯出：createOrb / createBolt / createExplosion / createNova / createPillar / createVortex / createMeteor、FIRE_FX
// 介面：createXxx(opts) → { obj, update(t, dt, state) → false=播完, dispose() }（大小、生命長度照 classic）
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { PALS, glsl3 } from '../fxpalette.js'; const EL2 = PALS.fx2;   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js 的 PALS.fx2（快速版特效選這個風格時也讀同一張），數值跟原本寫死的一樣

// ───────────────────────── 小工具 ─────────────────────────
function rng(seed) { let a = (seed * 2654435761) >>> 0 || 1; return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const _m3 = new THREE.Matrix3();
const WUP = new THREE.Vector3(0, 1, 0);
const clamp01 = x => Math.min(1, Math.max(0, x));
const sstep = (a, b, x) => { const t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const easeOut = x => 1 - Math.pow(1 - clamp01(x), 3);
function toLocal(mesh, wdir, out) { mesh.updateWorldMatrix(true, false); _m3.setFromMatrix4(mesh.matrixWorld).invert(); out.copy(wdir).applyMatrix3(_m3); if (out.lengthSq() < 1e-10) out.set(0, 1, 0); return out.normalize(); }
function perpA(u, out) { return out.set(.31, .17, .93).cross(u).negate().normalize(); }   // 跟 GLSL perpA 一樣：normalize(cross(u, (.31,.17,.93)))

// ── 近鏡頭淡出／直式（跟 classic 同一套）──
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
// 效能：品質係數（globalThis.__fxq，1＝全品質；數字或 {q}）→ 只調粒子數（instanceCount），不換著色器
const fxq = () => { let q = globalThis.__fxq; if (q && typeof q === 'object') q = q.q; return typeof q === 'number' && q > 0 ? Math.min(1, q) : 1; };
function nearOnHook(mesh, u, count) {
  mesh.onBeforeRender = (r, sc, cam) => { nearState(r, cam, u); if (count) mesh.geometry.instanceCount = Math.max(2, Math.round(count * (.45 + .55 * fxq()))); };
}
const setNear = (list, near) => { for (const x of list) if (x) x.u.uNear.value.set(near[0], near[1]); };
// ── 物件池（同 classic）：播完收回，下次同一種直接重設 uniform 再用；被主程式改過著色器的不回收 ──
const POOL = new Map(), POOL_MAX = 12;
function poolGet(key) { const a = POOL.get(key); if (!a || !a.length) return null; const it = a.pop(); it._in = false; return it; }
function poolPut(key, it, kill) {
  if (it._in) return; it.mesh.removeFromParent();
  let a = POOL.get(key); if (!a) POOL.set(key, a = []);
  if (a.length < POOL_MAX && it.mat.fragmentShader === it._fs && !(it.mat.userData && (it.mat.userData.enT || it.mat.userData.ghost))) { it._in = true; a.push(it); } else { it._in = true; kill(it); }
}
function resetU(dst, src) {
  for (const k in src) { const d = dst[k], v = src[k].value; if (!d) { dst[k] = src[k]; continue; } if (v && v.copy && d.value && d.value.copy) d.value.copy(v); else d.value = v; }
  delete dst._nb;
}
function resetMesh(mesh, order) { mesh.position.set(0, 0, 0); mesh.quaternion.identity(); mesh.scale.set(1, 1, 1); mesh.visible = true; mesh.renderOrder = order; }
function fillRand(g, R, count) { const a = g.attributes.aR, s = g.attributes.aS, aR = a.array, aS = s.array; for (let i = 0; i < count * 4; i++) { aR[i] = R(); aS[i] = R(); } a.needsUpdate = true; s.needsUpdate = true; }

const NOISE = /* glsl */`
float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
  return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
float rdg(float n,float k){ return pow(max(1.-abs(n*2.-1.),0.),k); }
`;

// ───────────────────────── 黑曜碎片（實心刃狀，GPU 算位置）─────────────────────────
// 基本形狀：5 邊不規則刃（底尖、腰、刀尖，20 個三角形）、火球用的切面球（80 個三角形）；平面法線＋重心座標（畫切面細線）
const BASE_GEO = {};
function flatGeo(tris) {
  const n = tris.length, P = new Float32Array(n * 9), N = new Float32Array(n * 9), B = new Float32Array(n * 9);
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), e1 = new THREE.Vector3(), e2 = new THREE.Vector3(), fc = new THREE.Vector3();
  tris.forEach((t, i) => {
    a.fromArray(t[0]); b.fromArray(t[1]); c.fromArray(t[2]);
    e1.subVectors(b, a); e2.subVectors(c, a); const nn = e1.cross(e2).normalize();
    fc.addVectors(a, b).add(c).multiplyScalar(1 / 3); const out = fc.clone().sub(new THREE.Vector3(0, t.cy ?? fc.y, 0)); if (t.cy !== undefined && nn.dot(out) < 0) nn.negate();
    [a, b, c].forEach((v, j) => { v.toArray(P, i * 9 + j * 3); nn.toArray(N, i * 9 + j * 3); B[i * 9 + j * 3 + j] = 1; });
  });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(N, 3)); g.setAttribute('aB', new THREE.BufferAttribute(B, 3));
  return g;
}
function shardBase(kind) {
  if (BASE_GEO[kind]) return BASE_GEO[kind];
  let g;
  if (kind === 'ball') {
    const ico = new THREE.IcosahedronGeometry(1, 1), p = ico.attributes.position, tris = [];
    // 頂點往外／往內隨機推一點（同一個頂點推一樣多 → 不會裂開），切面大小不一
    const jit = (x, y, z) => { const h = Math.sin(Math.round(x * 97) * 12.99 + Math.round(y * 97) * 78.23 + Math.round(z * 97) * 37.71) * 43758.5453; return 1 + ((h - Math.floor(h)) - .5) * .13; };
    for (let i = 0; i < p.count; i += 3) {
      const t = []; for (let j = 0; j < 3; j++) { const x = p.getX(i + j), y = p.getY(i + j), z = p.getZ(i + j), k = jit(x, y, z); t.push([x * k, y * k, z * k]); }
      t.cy = 0; tris.push(t);   // cy＝0 → 法線朝「面中心方向」＝朝外
    }
    ico.dispose(); g = flatGeo(tris);
  } else {
    const R = rng(4242), NS = 5, A = [], Bv = [];
    for (let k = 0; k < NS; k++) { const a = k / NS * Math.PI * 2 + (R() - .5) * .5, r = .55 * (.8 + .4 * R()); A.push([Math.cos(a) * r, 0, Math.sin(a) * r]); }
    for (let k = 0; k < NS; k++) { const a = (k + .5) / NS * Math.PI * 2 + (R() - .5) * .4, r = .8 + .4 * R(); Bv.push([Math.cos(a) * r, .34 + R() * .12, Math.sin(a) * r]); }
    const bot = [0, -.16, 0], tip = [.05, 1, -.03], tris = [];
    const T = (x, y, z, cy) => { const t = [x, y, z]; t.cy = cy; return t; };
    for (let k = 0; k < NS; k++) {
      const k1 = (k + 1) % NS;
      tris.push(T(bot, A[k], A[k1], .25), T(A[k], A[k1], Bv[k], .2), T(Bv[k], A[k1], Bv[k1], .2), T(Bv[k], Bv[k1], tip, .2));
    }
    g = flatGeo(tris);
  }
  return BASE_GEO[kind] = g;
}

const SHARD_VS = /* glsl */`
attribute vec4 aR; attribute vec4 aS; attribute vec3 aB;
uniform float uT,uLife,uSize,uWid,uThin,uSpd,uGrav,uRad,uLen,uK,uK2,uDis,uHeat,uFloor,uMode,uCs;
uniform vec3 uUp,uDir; uniform vec2 uNear; uniform float uNearOn;
varying vec3 vN; varying vec3 vV; varying vec3 vL; varying vec3 vB; varying float vHeat; varying float vDis; varying float vY;
vec3 rndDir(vec4 r){ float z=r.y*2.-1.; float a=r.z*6.2832; float s=sqrt(max(1.-z*z,0.)); return vec3(s*cos(a),z,s*sin(a)); }
vec3 perpA(vec3 u){ return normalize(cross(u,vec3(.31,.17,.93))); }
mat3 rotAx(vec3 a,float t){ a=normalize(a); float c=cos(t),s=sin(t),o=1.-c;
  return mat3(c+a.x*a.x*o, a.y*a.x*o+a.z*s, a.z*a.x*o-a.y*s, a.x*a.y*o-a.z*s, c+a.y*a.y*o, a.z*a.y*o+a.x*s, a.x*a.z*o+a.y*s, a.y*a.z*o-a.x*s, c+a.z*a.z*o); }
float hs(float x){ return fract(sin(x*12.9898+4.1)*43758.5453); }
void main(){
  vec3 ua=perpA(uUp), ub=cross(uUp,ua);
  vec3 c=vec3(0.), ax=uUp; float L=uSize, W=uWid, roll=aR.w*6.2832, heat=uHeat, dis=uDis;
  int md=int(uMode+.5); float fi=float(gl_InstanceID);
  vY=position.y;
  if(md==6){
    // 火球核心：切面黑曜球，慢慢轉
    mat3 R=rotAx(uUp+ua*.35,uT*.45);
    vec3 lp=R*(position*uSize);
    vec4 mv=modelViewMatrix*vec4(lp,1.);
    vN=normalize(normalMatrix*(R*normal)); vV=mv.xyz; vL=position*uSize*uCs+aR.xyz*7.; vB=aB; vHeat=uHeat; vDis=uDis; vY=.5+.5*position.y;
    gl_Position=projectionMatrix*mv; return;
  }
  if(md==0){
    // 元素球周圍繞行的小碎片（斜的軌道），飛行時往內收
    vec3 n=normalize(uUp+ua*.5); vec3 e1=perpA(n), e2=cross(n,e1);
    float ang=aR.z*6.2832+uT*(.55+.45*aS.x);
    float r=uRad*(1.2+.45*aS.z)*(1.-.4*uK);
    vec3 rd=e1*cos(ang)+e2*sin(ang);
    c=rd*r+n*(aS.w-.5)*.12*uRad;
    ax=normalize(-e1*sin(ang)+e2*cos(ang)+n*(aR.x-.5)*.6);
    L=uSize*(.55+.7*aS.y); W=uWid*(.6+.6*aS.x); heat=uHeat*(.55+.45*aR.x);
    roll+=uT*(1.+aS.y*2.);
  } else if(md==1){
    // 爆炸：一部分是從中心炸出的大尖刺（往外長、再碎掉），其餘是往外飛、翻滾、受重力的小碎片
    float tt=max(uT-aS.w*.05,0.);
    vec3 d0=normalize(rndDir(aR)+uUp*.55);
    if(aS.x<.4){
      float g=1.-exp(-tt*30.);
      ax=d0; L=uSize*(.55+.75*aS.y)*g; W=uWid*(.75+.5*aS.z);
      c=d0*(uRad*.1+tt*.35);
      dis=smoothstep(.2,.52,tt+aR.x*.1);
      heat=uHeat*clamp(1.25-tt*1.7,.3,1.25);
    } else {
      float sp=uSpd*(.5+.8*aS.y); float k=2.2;
      c=d0*(uRad*.2+sp*(1.-exp(-k*tt))/k)-uUp*uGrav*tt*tt*.5;
      float fh=dot(c,uUp)-uFloor; if(fh<0.) c-=uUp*fh;
      ax=rotAx(vec3(aR.x-.5,aS.w-.5,aR.y-.4)+.01,tt*(5.+9.*aS.w))*d0;
      L=uSize*.22*(.5+.7*aS.z); W=uWid*.5*(.6+.6*aR.x);
      dis=smoothstep(uLife*.4,uLife,tt*(.8+.45*aS.z));
      heat=uHeat*clamp(1.1-tt*1.5,.2,1.1);
    }
  } else if(md==2){
    // 大範圍爆發：衝擊波（半徑 uK）掃過的地方，地面竄出往外斜的尖刺；中間的最大
    float ri=uRad*(.12+.88*sqrt(aR.y));
    float ang=aR.z*6.2832; vec3 rd=ua*cos(ang)+ub*sin(ang);
    float g=clamp((uK-ri)/(.22*uRad),0.,1.); g=1.-(1.-g)*(1.-g)*(1.-g);
    ax=normalize(uUp+rd*(.2+.65*aS.w*(ri/uRad+.2))+(ua*(aR.x-.5)+ub*(aS.y-.5))*.35);
    L=uSize*(.4+.8*aS.y)*(1.-.5*ri/uRad)*g; W=uWid*(.7+.6*aS.z)*(.5+.5*g);
    c=rd*ri-uUp*.05;
    dis=smoothstep(aS.x*.35,aS.x*.35+.55,uDis);
    heat=uHeat*(.6+.65*(1.-clamp((uK-ri)/uRad*2.2,0.,1.)));
  } else if(md==3){
    // 火柱：一束往上竄的尖刺（中間最高、外圈短而往外張）
    float rf=pow(aR.y,.75); float ri=uRad*rf*1.6;
    float ang=aR.z*6.2832; vec3 rd=ua*cos(ang)+ub*sin(ang), tg=-ua*sin(ang)+ub*cos(ang);
    float g=1.-exp(-max(uT-.02-rf*.16,0.)*10.);
    ax=normalize(uUp+rd*(.05+.5*rf)*(.6+.7*aS.w)+tg*(aS.x-.5)*.25);
    L=uSize*(1.-.8*rf)*(.7+.4*aS.x)*g; W=uWid*(1.-.5*rf)*(.7+.55*aS.z);
    c=rd*ri-uUp*.06;
    dis=uDis>0.?clamp(uDis*1.15-(1.-rf)*.12+aS.y*.1-.05,0.,1.):0.;
    heat=uHeat*(.75+.45*(1.-rf));
  } else if(md==4){
    // 漩渦：刃狀碎片沿漏斗壁高速盤旋（內圈快），收縮時往中心擠、越來越燙
    float S=uK; float y=aR.y;
    float fr=(uRad*.14+(uRad-uRad*.14)*pow(y,1.25))*S*(.8+.4*aS.z);
    float om=uT*(2.6+1.6/(fr/max(S,.05)+.25))+aR.z*6.2832+y*2.6;
    vec3 rd=ua*cos(om)+ub*sin(om), tg=-ua*sin(om)+ub*cos(om);
    c=rd*fr+uUp*(y*uLen*S+uLen*.45*(1.-S));
    ax=normalize(tg+uUp*(.3+.25*aS.w)-rd*.12);
    float Sk=.5+.5*S; L=uSize*Sk*(.55+.7*aS.x)*(.55+.6*y); W=uWid*Sk*(.7+.5*aS.y);
    heat=uHeat*(.55+.5*aS.w)+uK2;
    roll+=uT*2.;
  } else {
    // 飛行中的碎片束（子彈／隕石）：主刃朝前，後面錯開的副刃稍往外張；整束繞前進方向慢慢轉
    vec3 d=normalize(uDir); vec3 pa=perpA(d), pb=cross(d,pa);
    float sp=uT*uSpd;
    if(gl_InstanceID==0){ c=-d*uSize*.3; ax=d; L=uSize; W=uWid; roll+=sp; }
    else {
      float big=step(.6,uRad), a=fi*mix(1.5708,2.39996,big)+aR.z*.3+sp; vec3 lat=pa*cos(a)+pb*sin(a);   // 副刃：四個方向、貼著主刃往後張（箭頭的倒鉤）
      float back=mix(.1+.14*step(2.5,fi)+.06*hs(fi),.05+.45*hs(fi),big)*uSize;
      c=-d*(uSize*.3+back)+lat*uWid*uRad*(1.+.9*aS.x);
      ax=normalize(d+lat*(.3+.2*aS.y)*mix(1.,.45,big));
      L=uSize*(.8-.6*back/uSize)*(.7+.35*aS.z); W=uWid*(.4+.3*aS.y); roll+=sp*(.6+aS.w);
    }
  }
  vec3 r0=abs(ax.y)<.95?vec3(0.,1.,0.):vec3(1.,0.,0.);
  vec3 b1=normalize(cross(ax,r0)), b2=cross(ax,b1);
  float cr=cos(roll), sr=sin(roll); vec3 e1=b1*cr+b2*sr, e2=-b1*sr+b2*cr;
  if(uNearOn>.5&&uNear.y>0.&&projectionMatrix[3][3]<.5){ float s=smoothstep(uNear.x,uNear.y,length((modelViewMatrix*vec4(c,1.)).xyz)); L*=s; W*=s; }
  float Wt=W*uThin;
  vec3 lp=c+ax*position.y*L+e1*position.x*W+e2*position.z*Wt;
  vec3 nl=ax*normal.y/max(L,1e-4)+e1*normal.x/max(W,1e-4)+e2*normal.z/max(Wt,1e-4);
  vec4 mv=modelViewMatrix*vec4(lp,1.);
  vN=normalize(normalMatrix*nl); vV=mv.xyz; vB=aB; vHeat=heat; vDis=dis;
  vL=vec3(position.x*W,position.y*L,position.z*Wt)*uCs+aR.xyz*13.;
  gl_Position=(L<1e-3||W<1e-4||dis>=.999)?vec4(2.,2.,2.,1.):projectionMatrix*mv;
}`;
const SHARD_FS = /* glsl */`
uniform float uT,uHB,uFlow,uEdge;
varying vec3 vN; varying vec3 vV; varying vec3 vL; varying vec3 vB; varying float vHeat; varying float vDis; varying float vY;
${NOISE}
void main(){
  // 碎掉：低頻雜訊門檻（刀尖先碎），碎口有一圈燒紅
  float burn=0.;
  if(vDis>0.){ float n=vn(vL*.7+3.1)*.75+vn(vL*2.1)*.25; float th=vDis*1.15-(1.-clamp(vY,0.,1.))*.15; if(n<th) discard; burn=1.-smoothstep(0.,.03,n-th); }
  vec3 N=normalize(vN); if(!gl_FrontFacing) N=-N;
  vec3 V=normalize(-vV);
  vec3 Ld=normalize((viewMatrix*vec4(.35,.85,.4,0.)).xyz);
  float ndl=max(dot(N,Ld),0.), ndv=clamp(dot(N,V),0.,1.);
  float spec=pow(max(dot(N,normalize(Ld+V)),0.),56.);
  // 黑曜石：很暗的底色＋冷色鏡面反光（切面一面面亮暗分明）
  vec3 col=${glsl3(EL2.EL[0].dk)}*(.45+1.1*ndl)+vec3(.62,.66,.75)*spec*.5+vec3(.05,.055,.065)*pow(1.-ndv,2.);
  // 熔岩細縫（兩層稜線雜訊，取細的那段）；沿刃往上流動的明暗
  // 縫寬用 fwidth 固定在 1～2 像素（遠近都是細線，不會糊成一片），旁邊再加一圈很淡的暖光
  float n1=vn(vL), n2=vn(vL*2.3+7.7), d1=abs(n1-.5), d2=abs(n2-.5);
  float p1=d1/max(fwidth(n1),1e-5), p2=d2/max(fwidth(n2),1e-5);   // 離縫中心幾個像素
  float l1=1.-smoothstep(.2,.95,p1), l2=(1.-smoothstep(.1,.7,p2))*.4*step(.42,vn(vL*.5+11.));
  float far=smoothstep(.3,.08,fwidth(n1));   // 碎片在畫面上很小時縫要少（否則整片都是縫）
  float cr=max(l1,l2)*far, halo=(1.-smoothstep(0.,.03,d1))*.08;
  float h=vHeat;
  float flow=1.+uFlow*(.45*sin(vY*13.-uT*7.+vL.x*.7)-.15);
  float crk=(cr+halo)*clamp(h,0.,1.4)*flow;
  vec3 lava=mix(${glsl3(EL2.EL[0].sub)},${glsl3(EL2.EL[0].main)},clamp(h,0.,1.));
  lava=mix(lava,${glsl3(EL2.EL[0].hi)},smoothstep(.9,1.35,h)*cr);
  // 切面邊的細亮線（符文幾何感）：用重心座標，寬度固定約 1 像素
  float e=min(vB.x,min(vB.y,vB.z)); float fw=fwidth(e); float ed=(1.-smoothstep(fw*.5,fw*1.6,e))*smoothstep(.3,.08,fw);
  col+=lava*crk*1.15*uHB;
  col+=vec3(1.,.42,.1)*ed*.2*clamp(h,0.,1.)*uEdge*uHB;
  col+=vec3(.95,.32,.08)*pow(1.-ndv,3.5)*.18*clamp(h,0.,1.2);   // 邊緣一點暖色反光（不是光暈）
  col+=vec3(.9,.3,.06)*burn*.8;
  col+=lava*smoothstep(1.25,1.9,h)*.55;   // 非常燙（漩渦收縮）時整片透出暗紅熱光
  gl_FragColor=vec4(col,1.);
}`;
function makeShards({ mob = false, count, mode, base = 'blade', seed = 1, order = 10, size = .3, wid = .06, thin = .45, rad = .3, len = 1, spd = 1, grav = 0, life = 1, heat = 1, cs = 14, flow = 0, edge = 1, hb = 1 }) {
  if (mob && count > 2) count = Math.max(2, Math.ceil(count * .55));
  const u = {
    uT: { value: 0 }, uLife: { value: life }, uSize: { value: size }, uWid: { value: wid }, uThin: { value: thin }, uSpd: { value: spd }, uGrav: { value: grav }, uRad: { value: rad }, uLen: { value: len },
    uK: { value: 0 }, uK2: { value: 0 }, uDis: { value: 0 }, uHeat: { value: heat }, uFloor: { value: -99 }, uMode: { value: mode }, uCs: { value: cs }, uFlow: { value: flow }, uEdge: { value: edge }, uHB: { value: hb },
    uUp: { value: new THREE.Vector3(0, 1, 0) }, uDir: { value: new THREE.Vector3(1, 0, 0) }, uNear: { value: new THREE.Vector2(0, 0) }, uNearOn: { value: 0 },
  };
  const key = 'H' + base + '|' + count, R = rng(seed * 53 + mode * 11 + 3);
  let s = poolGet(key);
  if (s) { fillRand(s.mesh.geometry, R, count); resetU(s.u, u); resetMesh(s.mesh, order); return s; }
  const bg = shardBase(base), g = new THREE.InstancedBufferGeometry();
  for (const k of ['position', 'normal', 'aB']) g.setAttribute(k, bg.attributes[k].clone());   // 複製（池子滿了釋放時不會把共用的 GPU 緩衝一起刪掉）
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4)); g.setAttribute('aS', new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4)); g.instanceCount = count;
  fillRand(g, R, count);
  const mat = new THREE.ShaderMaterial({ uniforms: u, vertexShader: SHARD_VS, fragmentShader: SHARD_FS, side: THREE.DoubleSide });
  const mesh = new THREE.Mesh(g, mat); mesh.frustumCulled = false; mesh.renderOrder = order; nearOnHook(mesh, u);
  s = { mesh, mat, u, _fs: mat.fragmentShader, _in: false };
  s.dispose = () => poolPut(key, s, () => { g.dispose(); });   // 收回池子；池子滿了只釋放這組幾何；材質沒有 GPU 資源，丟給 GC（理由同 classic）
  return s;
}

// ───────────────────────── 符文法陣（地面／繞球的環）─────────────────────────
const QUAD = new THREE.PlaneGeometry(2, 2);
const RUNE_VS = /* glsl */`
uniform vec3 uUp; uniform float uR,uLift;
varying vec2 vP; varying float vD;
vec3 perpA(vec3 u){ return normalize(cross(u,vec3(.31,.17,.93))); }
void main(){ vec3 a=perpA(uUp), b=cross(uUp,a); vP=position.xy;
  vec4 mv=modelViewMatrix*vec4((a*position.x+b*position.y)*uR+uUp*uLift,1.); vD=-mv.z; gl_Position=projectionMatrix*mv; }`;
const RUNE_FS = /* glsl */`
uniform float uT,uA,uRev,uGlow,uScorch,uStar,uHB,uSpin,uInner,uSeedR,uNR; uniform vec2 uNear; uniform float uNearOn;
uniform float uSF,uEmb,uLo,uEgA;   // 2026-12-10 地面焦痕：uSF＝燒到多遠（本方片半徑的比例）、uEmb＝餘燼溫度（1→0 冷卻）、uLo＝手機簡化、uEgA＝刻線的角度（跟法陣一起轉，法陣淡掉後就停住）
varying vec2 vP; varying float vD;
${NOISE}
float hh(float x){ return fract(sin(x*12.9898+uSeedR)*43758.5453); }
float segD(vec2 p,vec2 a,vec2 b){ vec2 pa=p-a,ba=b-a; float h=clamp(dot(pa,ba)/dot(ba,ba),0.,1.); return length(pa-ba*h); }
// 硬邊裂紋：Voronoi 格子的邊（F2－F1 很小＝在兩格交界上）→ 直線、有角的碎裂紋，不是軟軟的雜訊線
float vorE(vec2 x){ vec2 n=floor(x),f=fract(x); float d1=8.,d2=8.;
  for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++){ vec2 g=vec2(float(i),float(j)); vec2 c=n+g;
    vec2 o=vec2(hh(dot(c,vec2(7.1,113.3))),hh(dot(c,vec2(57.7,13.9))+3.))*.85+.075; float d=length(g+o-f);
    if(d<d1){ d2=d1; d1=d; } else if(d<d2) d2=d; }
  return d2-d1; }
void main(){
  float r=length(vP); if(r>1.) discard;
  float px=max(fwidth(r),1e-5);
  float cs=cos(uT*uSpin), sn=sin(uT*uSpin); vec2 p=vec2(cs*vP.x-sn*vP.y,sn*vP.x+cs*vP.y);
  float f=fract(atan(p.y,p.x)/6.2831853+.5);
  #define LN(d,w) (1.-smoothstep(w,w+px*1.4,d))
  float I=0.;
  I=max(I,LN(abs(r-.78),.0042));
  I=max(I,LN(abs(r-.70),.0026)*.85);
  if(r>.70&&r<.78){
    // 符文字：每格一個由 2～4 筆劃組成的字
    float cu=f*uNR, id=floor(cu), u=fract(cu)-.5, cw=6.2831853*.74/uNR;
    vec2 g=vec2(u*cw,r-.74)/.052;
    float h1=hh(id),h2=hh(id+7.1),h3_=hh(id+13.7);
    float d=segD(g,vec2(0.,-.42),vec2(0.,.42));
    d=min(d,h1>.5?segD(g,vec2(-.28,.36),vec2(.28,-.06)):segD(g,vec2(-.28,-.36),vec2(.28,.06)));
    if(h2>.45) d=min(d,segD(g,vec2(0.,.14),vec2(.3,.36)));
    if(h3_>.55) d=min(d,segD(g,vec2(-.3,-.12),vec2(0.,-.34)));
    if(h3_<.25) d=min(d,segD(g,vec2(-.22,.0),vec2(.22,.0)));
    I=max(I,LN(d*.052,.0026)*(.75+.25*sin(uT*4.+id*2.3)));
  }
  if(uStar>.5){
    float dm=1e3;
    for(int k=0;k<7;k++){ float a0=float(k)*.8975979, a1=float(k+3)*.8975979;
      dm=min(dm,segD(p,vec2(cos(a0),sin(a0))*.70,vec2(cos(a1),sin(a1))*.70)); }
    I=max(I,LN(dm,.003)*.8);
    I=max(I,LN(abs(r-.34),.0028)*.8);
    I=max(I,LN(abs(r-.27),.0018)*.6);
    if(r>.27&&r<.34){ float tk=abs(fract(f*42.)-.5)*6.2831853*.3/42.; I=max(I,LN(tk,.0016)*.55); }
  }
  float rev=uRev>=1.?1.:smoothstep(uRev,uRev-.05,f)*smoothstep(0.,.04,uRev);
  I*=rev*step(uInner,r);
  float nk=1.; if(uNearOn>.5&&uNear.y>0.) nk=smoothstep(uNear.x,uNear.y,vD);
  vec3 col=mix(vec3(1.,.42,.1),vec3(1.,.8,.48),I*I*.5)*I*uA*uHB;
  float al=I*uA*.72;
  // 地面受光（柔、淡）
  float gl=exp(-r*r*4.5)*uGlow*smoothstep(1.,.55,r);
  col+=vec3(1.,.4,.1)*gl*.32;
  // 2026-12-10 地面焦痕（2 號風格）：硬邊鋸齒的焦黑地面＋斷續的灰邊＋發光的硬邊碎裂紋與放射裂縫＋燒進地裡的符文刻線（法陣消失後還在發紅、慢慢冷卻）
  //   用不跟著法陣旋轉的座標 vP（地上的痕跡不會轉）；法陣本身畫在焦痕上面
  if(uScorch>.001){
    vec2 q=vP; float an=atan(q.y,q.x);
    float sid=floor((an/6.2831853+.5)*17.);
    float E=uSF*(.9+(hh(sid+3.)-.5)*.16+(vn(vec3(q*3.5,uSeedR))-.5)*.12);   // 鋸齒邊界：一段一段直的（硬邊），不是軟的圓
    float burn=1.-smoothstep(E-.006-px,E,r);
    float soot=burn*(.84+.16*vn(vec3(q*10.,uSeedR+2.)));
    float ar=r-E; float ash=step(0.,ar)*(1.-smoothstep(.0,.04,ar))*step(.45,vn(vec3(q*38.,uSeedR+6.)))*.7   // 斷續的灰邊（硬邊小塊）
      +burn*smoothstep(E*.82,E,r)*.35;
    float heat=uEmb*(.55+.6*vn(vec3(q*1.6,uSeedR+11.)));
    float lw=.0035;
    float cr=0.;
    if(uLo<.5){ float ce=vorE(q*5.5+uSeedR*1.7); cr=(1.-smoothstep(.034,.034+fwidth(ce)*1.4,ce))*step(.34,vn(vec3(q*2.2,uSeedR+9.))); }   // 手機省掉 Voronoi（只留放射裂縫）
    float rd=1e3;
    for(int k=0;k<7;k++){ float fk=float(k); float a0=(fk+hh(fk+5.)*.7)*.8975979; float L=E*(.5+.45*hh(fk*3.1+1.));
      vec2 m=vec2(cos(a0+.12),sin(a0+.12))*L*.55; rd=min(rd,min(segD(q,vec2(cos(a0),sin(a0))*.05,m),segD(q,m,vec2(cos(a0-.05),sin(a0-.05))*L))); }
    float fis=LN(rd,lw);
    cr=max(cr*smoothstep(E,E*.6,r),fis)*burn;
    // 燒進地裡的符文刻線：法陣的七芒星＋內圈燒進地面（跟法陣重疊；法陣淡掉後刻線停住、還在發紅慢慢冷卻）
    float eg=0.;
    if(uStar>.5){ float ce_=cos(uEgA), se_=sin(uEgA); vec2 pe=vec2(ce_*q.x-se_*q.y,se_*q.x+ce_*q.y); float dm=1e3;
      for(int k=0;k<7;k++){ float a0=float(k)*.8975979, a1=float(k+3)*.8975979; dm=min(dm,segD(pe,vec2(cos(a0),sin(a0))*.70,vec2(cos(a1),sin(a1))*.70)); }
      eg=max(LN(dm,.0045),LN(abs(r-.34),.004)*.8)*burn; }
    vec3 hc=mix(vec3(.5,.05,.01),vec3(1.,.36,.06),smoothstep(.2,.7,heat)); hc=mix(hc,vec3(1.,.72,.36),smoothstep(.9,1.1,heat));
    float ge=cr*smoothstep(.05,.3,heat)*heat*2.3+eg*heat*1.8*(1.-uA*.7);
    float sa=soot*.9, aa=ash*.42*(1.-sa);
    vec3 sc=vec3(.012,.01,.009)*sa+vec3(.33,.31,.29)*aa+hc*ge;
    float sca=clamp(sa+aa,0.,1.);
    col+=sc*uScorch*(1.-al); al+=sca*uScorch*(1.-al);
  }
  gl_FragColor=vec4(col,clamp(al,0.,1.))*nk;
}`;
function makeRune({ order = 9, star = 1, inner = 0, hb = 1, seed = 1, nr = 30, mob = false } = {}) {
  const u = { uT: { value: 0 }, uA: { value: 1 }, uRev: { value: 1 }, uGlow: { value: 0 }, uScorch: { value: 0 }, uSF: { value: .8 }, uEmb: { value: 0 }, uLo: { value: mob ? 1 : 0 }, uEgA: { value: 0 }, uStar: { value: star }, uHB: { value: hb }, uSpin: { value: 0 }, uInner: { value: inner }, uSeedR: { value: (seed * 3.7) % 11 }, uNR: { value: nr },
    uUp: { value: new THREE.Vector3(0, 1, 0) }, uR: { value: 1 }, uLift: { value: .012 }, uNear: { value: new THREE.Vector2(0, 0) }, uNearOn: { value: 0 } };
  let s = poolGet('R');
  if (s) { resetU(s.u, u); resetMesh(s.mesh, order); return s; }
  const mat = new THREE.ShaderMaterial({ uniforms: u, vertexShader: RUNE_VS, fragmentShader: RUNE_FS, side: THREE.DoubleSide, transparent: true, depthWrite: false,
    blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });   // 2026-12-10：貼地不閃
  const mesh = new THREE.Mesh(QUAD, mat); mesh.frustumCulled = false; mesh.renderOrder = order; nearOnHook(mesh, u);
  s = { mesh, mat, u, _fs: mat.fragmentShader, _in: false };
  s.dispose = () => poolPut('R', s, () => {});
  return s;
}

// ───────────────────────── 餘燼／光絲／灰燼（GPU 算位置，不閃爍；同 classic 的火星，多一個灰燼色）─────────────────────────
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
  float ph=fract(uT*uSpd*(.55+.7*aS.x)+aR.w); lf=ph;
  vec3 d0=normalize(rndDir(aR)+uUp*.9);
  float sw=sin(ph*5.+aS.y*6.28)*.06*ph;
  pos=d0*uRad*(1.+.2*aS.z)+uUp*ph*uLen+ua*sw+ub*cos(ph*4.+aS.y*9.)*.04*ph;
  vel=uUp*uLen*uSpd+d0*.15; a=sin(3.1416*ph);
#elif MODE==1
  float tt=max(uT-aS.w*uDelay,0.); float life=uLife*(.45+.55*aS.x); lf=tt/life;
  vec3 d0=rndDir(aR); float sp=uSpd*(.35+.9*aS.y);
  float k=2.6; float tr=sp*(1.-exp(-k*tt))/k;
  pos=d0*(uRad*(.3+.7*aS.z)+tr)-uUp*uGrav*tt*tt*.5;
  vel=d0*sp*exp(-k*tt)-uUp*uGrav*tt; a=(uT<aS.w*uDelay)?0.:pow(max(1.-lf,0.),1.3);
  float fh=dot(pos,uUp)-uFloor; if(fh<0.){ pos-=uUp*fh; vel-=uUp*dot(vel,uUp); }
#elif MODE==2
  float ph=fract(uT*uSpd*(.6+.6*aS.x)+aR.w); lf=ph;
  float ang=aR.z*6.2832+ph*(2.+aS.y*3.); float rr=uRad*(.5+.9*aR.y)*(1.+ph*.4);
  pos=ua*cos(ang)*rr+ub*sin(ang)*rr+uUp*ph*uLen;
  vel=uUp*uLen*uSpd+(-ua*sin(ang)+ub*cos(ang))*rr*3.; a=sin(3.1416*ph)*step(ph*uLen,uLife);
#elif MODE==3
  float ph=fract(uT*uSpd*(.6+.6*aS.x)+aR.w); lf=ph;
  float hh=aR.y*uLen; float rr=uRad*(.25+.75*pow(aR.y,1.2))*(1.15-ph*.8)+.04;
  float ang=aR.z*6.2832+ph*(5.+aS.y*3.)+uT*2.;
  pos=ua*cos(ang)*rr+ub*sin(ang)*rr+uUp*hh*(1.-ph*.35);
  vel=(-ua*sin(ang)+ub*cos(ang))*rr*8.-(ua*cos(ang)+ub*sin(ang))*1.5; a=sin(3.1416*ph);
#else
  float ph=fract(uT*uSpd*(.6+.8*aS.x)+aR.w); lf=ph;
  vec3 d0=rndDir(aR);
  pos=d0*uRad*(.6+.6*aS.z)-uDir*ph*uLen*(.6+.6*aS.y)+d0*ph*uLen*.18-uUp*ph*ph*uGrav;
  vel=-uDir*uLen*uSpd+d0*.3; a=sin(3.1416*min(ph*1.6,1.))*(1.-ph*.3);
#endif
  vHeat=clamp(1.-lf*.9,0.,1.)*(.7+.3*aR.x);
  vA=(lf<0.||lf>1.)?0.:a*(.6+.4*aS.z);
  float spd=length(vel); vec3 ax=spd>1e-5?vel/spd:uUp; vec3 b1=normalize(cross(ax,abs(ax.y)<.9?vec3(0.,1.,0.):vec3(1.,0.,0.))); vec3 b2=cross(ax,b1);
  float sz=uSize*(.6+.7*aS.y); float len=sz+min(spd*uStretch,sz*uMaxL);
  vec3 lp=pos+ax*position.y*len+b1*position.x*sz+b2*position.z*sz;
  vec4 mv=modelViewMatrix*vec4(lp,1.);
  vec3 nv=normalize(normalMatrix*(ax*position.y/max(len,1e-5)+b1*position.x/sz+b2*position.z/sz));
  vF=abs(dot(nv,normalize(-mv.xyz)));
  vUv=position.xy*2.;
  if(uNearOn>.5&&uNear.y>0.&&projectionMatrix[3][3]<.5) vA*=smoothstep(uNear.x,uNear.y,length(mv.xyz));
  gl_Position=vA<=0.?vec4(2.,2.,2.,1.):projectionMatrix*mv;
}`;
const SPARK_FS = /* glsl */`
uniform float uAsh,uHB;
varying vec2 vUv; varying float vA; varying float vHeat; varying float vF;
void main(){
  float d=1.-vF*vF;
  if(uAsh>.5){ float a=smoothstep(.95,.55,d)*vA; if(a<.01) discard; vec3 c=mix(vec3(.05,.045,.045),vec3(.55,.14,.03),vHeat*vHeat*.5); gl_FragColor=vec4(c*a,a*.9); return; }   // 灰燼：小黑片，剛噴出來邊緣帶一點紅
  float a=exp(-d*4.)*vA; if(a<.004) discard;
  vec3 c=mix(vec3(1.,.3,.04),vec3(1.,.62,.24),vHeat);
  c=mix(c,vec3(1.,.9,.7),exp(-d*14.)*vHeat*.2);
  gl_FragColor=vec4(c*a*uHB,a*.85);
}`;
const PART_GEO = {};
function partGeo(kind) { return PART_GEO[kind] || (PART_GEO[kind] = kind === 'oct' ? new THREE.OctahedronGeometry(1, 0) : new THREE.IcosahedronGeometry(0.5, kind === 'ico0' ? 0 : 1)); }
function makeSparks({ mob = false, count, mode, seed = 1, order = 12, size = .012, stretch = .03, spd = 1, life = 1, grav = 0, rad = .3, len = .5, delay = 0, maxL = 9, ash = 0, hb = 1 }) {
  if (mob) count = Math.max(2, Math.ceil(count / 2));
  const u = { uT: { value: 0 }, uLife: { value: life }, uSize: { value: size }, uStretch: { value: stretch }, uSpd: { value: spd }, uGrav: { value: grav }, uRad: { value: rad }, uLen: { value: len }, uDelay: { value: delay }, uSc: { value: 1 }, uMaxL: { value: maxL }, uFloor: { value: -99 }, uAsh: { value: ash }, uHB: { value: hb }, uUp: { value: new THREE.Vector3(0, 1, 0) }, uDir: { value: new THREE.Vector3(1, 0, 0) }, uNear: { value: new THREE.Vector2(0, 0) }, uNearOn: { value: 0 } };
  const key = 'S' + (mob ? 1 : 0) + '|' + mode + '|' + count, R = rng(seed * 97 + mode * 13 + 5 + ash * 29);
  let s = poolGet(key);
  if (s) { fillRand(s.mesh.geometry, R, count); resetU(s.u, u); resetMesh(s.mesh, order); s.mesh.geometry.instanceCount = count; return s; }
  const g = new THREE.InstancedBufferGeometry(), pl = partGeo(mob ? 'ico0' : 'ico1');
  g.index = pl.index ? pl.index.clone() : null; g.setAttribute('position', pl.attributes.position.clone());
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4)); g.setAttribute('aS', new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4)); g.instanceCount = count;
  fillRand(g, R, count);
  const mat = new THREE.ShaderMaterial({ uniforms: u, defines: { MODE: mode }, vertexShader: SPARK_VS, fragmentShader: SPARK_FS, side: THREE.DoubleSide, transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor });
  const mesh = new THREE.Mesh(g, mat); mesh.frustumCulled = false; mesh.renderOrder = order; nearOnHook(mesh, u, count);
  s = { mesh, mat, u, _fs: mat.fragmentShader, _in: false };
  s.dispose = () => poolPut(key, s, () => g.dispose());
  return s;
}

// ───────────────────────── 1. 元素物件（手上那顆）：切面黑曜球＋熔岩縫＋斜的符文環＋繞行碎片＋往上竄的餘燼 ─────────────────────────
const _n = new THREE.Vector3(), _s = new THREE.Vector3();
export function createOrb(opts = {}) {
  const { mobile = false, seed = 1, scale = 1 } = opts, hb = opts.hb ?? 1;
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const core = makeShards({ count: 1, mode: 6, base: 'ball', seed, order: 10, size: .19, cs: 11, heat: 1, flow: 1, edge: .35, hb });
  const frag = makeShards({ mob: mobile, count: 9, mode: 0, seed, order: 10, size: .085, wid: .026, thin: .42, rad: .3, cs: 20, heat: .9, edge: .7, hb });
  const ring = makeRune({ order: 11, star: 0, inner: .64, hb, seed, nr: 22 }); ring.u.uR.value = .44 / .78; ring.u.uLift.value = 0; ring.u.uSpin.value = .5;
  const em = makeSparks({ mob: mobile, count: mobile ? 10 : 22, mode: 0, seed, order: 12, size: .009, stretch: .025, spd: .4, rad: .26, len: .9, hb });
  obj.add(core.mesh, frag.mesh, ring.mesh, em.mesh);
  let age = 0, fly = 0; const upL = new THREE.Vector3(), dirL = new THREE.Vector3(), fl = new THREE.Vector3();
  return {
    obj,
    update(t, dt, state = {}) {
      age += dt || 0;
      fly += ((state.flying ? 1 : 0) - fly) * Math.min(1, (dt || 0) * 7);
      toLocal(core.mesh, WUP, upL);
      if (state.dir) toLocal(core.mesh, state.dir, dirL).negate(); else dirL.copy(upL);
      fl.copy(upL).multiplyScalar(1 - fly).addScaledVector(dirL, fly); if (fl.lengthSq() < 1e-6) fl.copy(dirL); fl.normalize();
      const heat = state.heat ?? 0, pulse = .5 + .5 * Math.sin(age * 2.3) * Math.sin(age * 1.37 + 1);
      const hot = .9 + .2 * pulse + heat * .25 + fly * .15;
      core.u.uT.value = age; core.u.uUp.value.copy(upL); core.u.uHeat.value = hot;
      frag.u.uT.value = age; frag.u.uUp.value.copy(upL); frag.u.uK.value = fly; frag.u.uHeat.value = hot * .9;
      // 符文環：斜斜的、慢慢進動；飛行時轉成面向前進方向（像槍口的法印）
      perpA(upL, _s); const pa = age * .35; _n.copy(_s).multiplyScalar(Math.sin(pa)).addScaledVector(_s.cross(upL), Math.cos(pa)).multiplyScalar(.42).add(upL).normalize();
      _n.multiplyScalar(1 - fly).addScaledVector(dirL, fly); if (_n.lengthSq() < 1e-6) _n.copy(upL); _n.normalize();
      ring.u.uT.value = age; ring.u.uUp.value.copy(_n); ring.u.uA.value = (.8 + .25 * pulse + heat * .2) * (1 - .3 * fly); ring.u.uR.value = (.44 / .78) * (1 - .25 * fly);
      em.u.uT.value = age; em.u.uUp.value.copy(fl); em.u.uLen.value = .9 - fly * .2; em.u.uSpd.value = .4 + fly * .6;
      return true;
    },
    dispose() { core.dispose(); frag.dispose(); ring.dispose(); em.dispose(); },
  };
}

// ───────────────────────── 2. 子彈：黑曜刃箭頭（主刃＋往後錯開的副刃）＋往後拉的細光絲＋餘燼 ─────────────────────────
export function createBolt(opts = {}) {
  const { mobile = false, seed = 2, scale = 1 } = opts, hb = opts.hb ?? 1, near = nearOpt(opts, [.25, .6]);
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const sh = makeShards({ count: mobile ? 3 : 5, mode: 5, seed, order: 10, size: .34, wid: .065, thin: .4, rad: .4, spd: 5, heat: 1.15, cs: 16, flow: 1, hb });
  const fil = makeSparks({ mob: mobile, count: mobile ? 12 : 18, mode: 4, seed, order: 11, size: .0042, stretch: .32, spd: 1.8, rad: .05, len: .95, maxL: 110, hb });
  const em = mobile ? null : makeSparks({ count: 14, mode: 4, seed: seed + 3, order: 12, size: .008, stretch: .02, spd: 1.2, rad: .08, len: .7, grav: .1, hb });
  obj.add(sh.mesh, fil.mesh); if (em) obj.add(em.mesh);
  const parts = [sh, fil, em]; setNear(parts, near);
  let age = 0; const dirL = new THREE.Vector3(), upL = new THREE.Vector3(), wd = new THREE.Vector3(1, 0, 0);
  if (opts.dir) wd.copy(opts.dir).normalize();
  return {
    obj,
    update(t, dt, state = {}) {
      age += dt || 0;
      if (state.dir) wd.copy(state.dir);
      toLocal(sh.mesh, wd, dirL); toLocal(sh.mesh, WUP, upL);
      const grow = easeOut(age / .12);
      sh.u.uT.value = age; sh.u.uDir.value.copy(dirL); sh.u.uUp.value.copy(upL); sh.u.uSize.value = .34 * (.5 + .5 * grow);
      for (const s of [fil, em]) if (s) { s.u.uT.value = age; s.u.uDir.value.copy(dirL); s.u.uUp.value.copy(upL); }
      fil.u.uLen.value = .95 * (.25 + .75 * grow);
      return true;
    },
    dispose() { sh.dispose(); fil.dispose(); if (em) em.dispose(); },
  };
}

// ───────────────────────── 7. 天降火流星：一大束黑曜巨刃（熔岩縫）＋長光絲拖尾＋餘燼＋灰燼 ─────────────────────────
export function createMeteor(opts = {}) {
  const { mobile = false, seed = 7, scale = 1 } = opts, hb = opts.hb ?? 1, near = nearOpt(opts, [.8, 2]);
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const moving = !!opts.from, from = moving ? new THREE.Vector3().copy(opts.from) : null, DUR = Math.max(.05, opts.dur ?? opts.fallTime ?? .9);
  const head = new THREE.Group(); obj.add(head); if (moving) head.position.copy(from);
  const sh = makeShards({ count: mobile ? 7 : 11, mode: 5, seed, order: 10, size: 1.05, wid: .19, thin: .6, rad: .75, spd: .9, heat: 1.1, cs: 6, flow: 1, hb });
  const fil = makeSparks({ mob: mobile, count: mobile ? 22 : 34, mode: 4, seed, order: 11, size: .008, stretch: .45, spd: 1.1, rad: .26, len: 2.6, maxL: 140, hb });
  const em = makeSparks({ mob: mobile, count: mobile ? 22 : 40, mode: 4, seed: seed + 3, order: 12, size: .014, stretch: .02, spd: .9, rad: .32, len: 2.2, grav: .3, hb });
  const ash = mobile ? null : makeSparks({ count: 22, mode: 4, seed: seed + 9, order: 12, size: .022, stretch: .004, spd: .55, rad: .35, len: 1.6, grav: .4, ash: 1 });
  head.add(sh.mesh, fil.mesh, em.mesh); if (ash) head.add(ash.mesh);
  const parts = [sh, fil, em, ash]; setNear(parts, near);
  let age = 0; const dirL = new THREE.Vector3(), upL = new THREE.Vector3(), wd = new THREE.Vector3(.55, -1, .25).normalize();
  if (opts.dir) wd.copy(opts.dir).normalize(); else if (moving && from.lengthSq() > 1e-6) wd.copy(from).negate().normalize();
  return {
    obj,
    update(t, dt, state = {}) {
      age += dt || 0;
      if (state.dir) wd.copy(state.dir);
      if (moving) { const k = Math.min(1, age / DUR); head.position.copy(from).multiplyScalar(1 - k); if (k >= 1) return false; }
      toLocal(sh.mesh, wd, dirL); toLocal(sh.mesh, WUP, upL);
      const grow = easeOut(age / .35);
      sh.u.uSize.value = 1.0 * (.6 + .4 * grow);
      for (const s of parts) if (s) { s.u.uT.value = age; s.u.uDir.value.copy(dirL); s.u.uUp.value.copy(upL); }
      fil.u.uLen.value = 2.6 * (.3 + .7 * grow);
      return true;
    },
    dispose() { for (const s of parts) if (s) s.dispose(); },
  };
}

// 灰燼碎塊（八面體翻滾、受重力；剛噴出時燒紅，很快變黑）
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
  vec3 sc=vec3(.5+.5*aR.w,.9+.9*aS.x,.35+.3*aS.y)*uSize*(1.-.4*clamp(vLf,0.,1.));
  if(uNearOn>.5&&uNear.y>0.&&projectionMatrix[3][3]<.5) sc*=smoothstep(uNear.x,uNear.y,length((modelViewMatrix*vec4(c,1.)).xyz));
  vec3 p=R*(position*sc); vN=normalize(normalMatrix*(R*normal));
  gl_Position=vLf>=1.?vec4(2.,2.,2.,1.):projectionMatrix*modelViewMatrix*vec4(c+p,1.);
}`;
const DEB_FS = /* glsl */`
varying vec3 vN; varying float vLf; varying float vHot;
void main(){
  float l=clamp(dot(normalize(vN),normalize(vec3(.3,.8,.5)))*.5+.5,0.,1.);
  float h=clamp(1.-vLf*2.2,0.,1.)*vHot;
  vec3 col=mix(vec3(.035,.03,.03)*(.5+.9*l),vec3(1.,.38,.06)*(.6+.5*l),h*h);
  float a=smoothstep(1.,.8,vLf);
  gl_FragColor=vec4(col*a,a);
}`;
function makeDebris({ mob = false, count, seed = 1, order = 13, size = .03, spd = 1.5, life = .6, grav = 2, rad = .1 }) {
  if (mob) count = Math.max(2, Math.ceil(count / 2));
  const u = { uT: { value: 0 }, uLife: { value: life }, uSpd: { value: spd }, uGrav: { value: grav }, uRad: { value: rad }, uSize: { value: size }, uFloor: { value: -99 }, uUp: { value: new THREE.Vector3(0, 1, 0) }, uNear: { value: new THREE.Vector2(0, 0) }, uNearOn: { value: 0 } };
  const key = 'D' + count, R = rng(seed * 31 + 7);
  let s = poolGet(key);
  if (s) { fillRand(s.mesh.geometry, R, count); resetU(s.u, u); resetMesh(s.mesh, order); return s; }
  const base = partGeo('oct');
  const g = new THREE.InstancedBufferGeometry(); g.index = base.index ? base.index.clone() : null; g.setAttribute('position', base.attributes.position.clone()); g.setAttribute('normal', base.attributes.normal.clone());
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4)); g.setAttribute('aS', new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4)); g.instanceCount = count;
  fillRand(g, R, count);
  const mat = new THREE.ShaderMaterial({ uniforms: u, vertexShader: DEB_VS, fragmentShader: DEB_FS, transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor });
  const mesh = new THREE.Mesh(g, mat); mesh.frustumCulled = false; mesh.renderOrder = order; nearOnHook(mesh, u);
  s = { mesh, mat, u, _fs: mat.fragmentShader, _in: false };
  s.dispose = () => poolPut(key, s, () => g.dispose());
  return s;
}

// ───────────────────────── 3. 命中爆炸（約 0.8 秒）：中心炸出一圈黑曜尖刺（燒紅的縫）→ 碎成灰；放射光絲、餘燼、灰燼塊 ─────────────────────────
export function createExplosion(opts = {}) {
  const { mobile = false, seed = 3, scale = 1 } = opts, hb = opts.hb ?? 1, near = nearOpt(opts, [1.2, 2.8]);
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const Rm = .55;
  const inner = new THREE.Group(); obj.add(inner);
  const sh = makeShards({ mob: mobile, count: 30, mode: 1, seed, order: 10, size: .62, wid: .085, thin: .5, rad: .1, spd: 2.4, grav: 2, life: .75, heat: 1.2, cs: 15, hb });
  const sp = makeSparks({ mob: mobile, count: mobile ? 20 : 44, mode: 1, seed, order: 12, size: .009, stretch: .05, spd: 2.6, life: .62, grav: 1.2, rad: .1, delay: .05, hb });
  const db = makeDebris({ mob: mobile, count: mobile ? 8 : 16, seed, size: .035, spd: 1.9, life: .75, grav: 2.2, rad: .08 });
  const sk = mobile ? null : makeSparks({ count: 28, mode: 1, seed: seed + 5, order: 12, size: .006, stretch: .2, spd: 4.6, life: .28, grav: 0, rad: .04, maxL: 70, hb });
  inner.add(sh.mesh, sp.mesh, db.mesh); if (sk) inner.add(sk.mesh);
  const parts = [sh, sp, db, sk]; setNear(parts, near);
  // 2026-12-10：打在地上（有給 opts.floor＝本物件座標的地面高度）才留焦痕：用同一個法陣著色器、只畫焦痕（不畫法陣線）
  const fl = typeof opts.floor === 'number' && opts.scorch !== false ? Math.min(0, opts.floor) : null;
  const gs = fl !== null ? makeRune({ order: 9, star: 0, hb, seed, nr: 20, mob: mobile }) : null;
  if (gs) { gs.u.uA.value = 0; gs.u.uR.value = .95; obj.add(gs.mesh); }
  let age = 0; const upL = new THREE.Vector3(), wp = new THREE.Vector3(), wsc = new THREE.Vector3();
  // 同 classic：VR／森林世界縮放上限 1.2；手機直式佔畫面 > 20% 整團縮小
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
      age += dt || 0; portraitFit();
      toLocal(sh.mesh, WUP, upL);
      for (const s of parts) if (s) { s.u.uT.value = age; s.u.uUp.value.copy(upL); }
      sh.mesh.visible = age < .78;
      if (gs) { const g = gs.u, ik = inner.scale.x; g.uUp.value.copy(upL); g.uT.value = age; g.uR.value = .95 * ik; g.uLift.value = fl * ik + .012;
        g.uScorch.value = sstep(0, .06, age) * (1 - sstep(.58, .8, age)); g.uSF.value = .85 * easeOut(age / .25); g.uEmb.value = 1 - .55 * sstep(.2, .8, age); g.uGlow.value = .9 * (1 - sstep(.1, .6, age)); }
      return age < .8;
    },
    dispose() { for (const s of parts) if (s) s.dispose(); if (gs) gs.dispose(); },
  };
}

// ───────────────────────── 4. 大範圍爆發（約 1.15 秒）：地上畫出符文法陣，衝擊波掃過處竄出黑曜尖刺 ─────────────────────────
export function createNova(opts = {}) {
  const { mobile = false, seed = 4, scale = 1 } = opts, hb = opts.hb ?? 1, near = nearOpt(opts, [.8, 2]);
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const RR = 1.75;
  const inner = new THREE.Group(); obj.add(inner);
  const wp = new THREE.Vector3(), wsc = new THREE.Vector3();
  const portraitFit = () => {
    inner.scale.setScalar(1);
    if (!LASTCAM.ok || LASTCAM.xr || !LASTCAM.persp || LASTCAM.aspect >= 1) return;
    obj.updateWorldMatrix(true, false); obj.getWorldPosition(wp); obj.getWorldScale(wsc);
    const R = RR * 1.12 * wsc.x, d = wp.distanceTo(LASTCAM.pos), th = Math.tan(LASTCAM.fov * Math.PI / 360);
    const rr = d > R ? R / (d * th) : 9, frac = Math.PI * rr * rr / (4 * LASTCAM.aspect);
    if (frac > .22) inner.scale.setScalar(Math.max(.35, Math.sqrt(.22 / frac)));
  };
  const rune = makeRune({ order: 9, star: 1, hb, seed, nr: 34, mob: mobile }); rune.u.uR.value = RR * 1.08 / .78; rune.u.uSpin.value = .12;
  const sh = makeShards({ mob: mobile, count: 56, mode: 2, seed, order: 10, size: 1.0, wid: .13, thin: .5, rad: RR, heat: 1.1, cs: 16, flow: .6, hb });
  const sp = makeSparks({ mob: mobile, count: mobile ? 30 : 60, mode: 1, seed, order: 12, size: .013, stretch: .05, spd: 3.2, life: 1, grav: 1.4, rad: .3, delay: .1, hb });
  const db = makeDebris({ mob: mobile, count: mobile ? 8 : 18, seed, size: .05, spd: 2.6, life: 1.05, grav: 2.4, rad: .2 });
  const sk = mobile ? null : makeSparks({ count: 32, mode: 1, seed: seed + 5, order: 12, size: .008, stretch: .2, spd: 6.5, life: .38, grav: 0, rad: .06, maxL: 80, hb });
  inner.add(rune.mesh, sh.mesh, sp.mesh, db.mesh); if (sk) inner.add(sk.mesh);
  const parts = [rune, sh, sp, db, sk]; setNear(parts, near);
  let age = 0; const upL = new THREE.Vector3();
  return {
    obj,
    update(t, dt) {
      age += dt || 0; portraitFit();
      toLocal(sh.mesh, WUP, upL);
      for (const s of parts) if (s) { s.u.uT.value = age; s.u.uUp.value.copy(upL); }
      const wave = .2 + (RR * 1.05 - .2) * easeOut(age / .8);
      sh.u.uK.value = wave; sh.u.uDis.value = sstep(.5, 1.05, age); sh.u.uHeat.value = 1.15 - .35 * sstep(.3, 1, age);
      const ru = rune.u; ru.uRev.value = easeOut(age / .32); ru.uA.value = 1 - sstep(.8, 1.12, age);
      ru.uGlow.value = (1 - sstep(.15, 1, age)) * 1.1 + .25; ru.uScorch.value = sstep(.03, .2, age) * (1 - sstep(.85, 1.15, age));
      ru.uSF.value = Math.min(.8, (wave + .1) / ru.uR.value); ru.uEgA.value = ru.uSpin.value * Math.min(age, 1.12); ru.uEmb.value = 1 - .6 * sstep(.35, 1.1, age);   // 2026-12-10：焦痕跟著衝擊波往外擴，最後 0.3 秒淡出
      for (const s of [sp, db, sk]) if (s) { s.u.uFloor.value = -.35; s.mesh.position.copy(upL).multiplyScalar(.35); }
      sh.mesh.visible = age < 1.1;
      return age < 1.15;
    },
    dispose() { for (const s of parts) if (s) s.dispose(); },
  };
}

// ───────────────────────── 5. 火柱（約 2 秒）：一束往上竄的黑曜尖刺（熔岩縫往上流）＋腳下法陣＋往上捲的餘燼 ─────────────────────────
export function createPillar(opts = {}) {
  const { mobile = false, seed = 5, scale = 1 } = opts, hb = opts.hb ?? 1, near = nearOpt(opts, [.8, 2]);
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const H = 3, Rd = .36;
  const rune = makeRune({ order: 9, star: 1, hb, seed, nr: 24, mob: mobile }); rune.u.uR.value = Rd * 2.8 / .78; rune.u.uSpin.value = -.4;
  const sh = makeShards({ mob: mobile, count: 46, mode: 3, seed, order: 10, size: H, wid: .17, thin: .55, rad: Rd, heat: 1.1, cs: 9, flow: 1.2, hb });
  const em = makeSparks({ mob: mobile, count: mobile ? 24 : 50, mode: 2, seed, order: 12, size: .011, stretch: .03, spd: .45, rad: Rd * 1.1, len: H * 1.1, life: H * 1.2, hb });
  obj.add(rune.mesh, sh.mesh, em.mesh); const parts = [rune, sh, em]; setNear(parts, near);
  let age = 0; const upL = new THREE.Vector3();
  return {
    obj,
    update(t, dt) {
      age += dt || 0;
      toLocal(sh.mesh, WUP, upL);
      const top = easeOut(age / .32), end = sstep(1.45, 2, age);
      for (const s of parts) { s.u.uT.value = age; s.u.uUp.value.copy(upL); }
      sh.u.uDis.value = end; sh.u.uHeat.value = 1.15 - .3 * sstep(.4, 1.6, age);
      const ru = rune.u; ru.uRev.value = easeOut(age / .22); ru.uA.value = 1 - end; ru.uGlow.value = (1.2 - .4 * sstep(.3, 1.4, age)) * (1 - end); ru.uScorch.value = sstep(.03, .25, age) * (1 - sstep(1.5, 2.05, age));
      ru.uSF.value = .74 * easeOut(age / .35); ru.uEgA.value = ru.uSpin.value * Math.min(age, 2); ru.uEmb.value = 1 - .65 * sstep(1.1, 2.05, age);   // 2026-12-10：柱腳焦痕
      em.u.uLife.value = H * top * 1.2;
      sh.mesh.visible = age < 2.02; em.mesh.visible = age < 2;
      return age < 2.05;
    },
    dispose() { for (const s of parts) s.dispose(); },
  };
}

// ───────────────────────── 6. 火焰漩渦（約 3.1 秒）：刃狀碎片沿漏斗盤旋 → 收縮變燙 → 炸開（用本檔的爆炸 ×1.7）─────────────────────────
export function createVortex(opts = {}) {
  const { mobile = false, seed = 6, scale = 1 } = opts, hb = opts.hb ?? 1, near = nearOpt(opts, [.8, 2]);
  const obj = new THREE.Group(); obj.scale.setScalar(scale);
  const H = 2.2, R1 = .64;
  const rune = makeRune({ order: 9, star: 1, hb, seed, nr: 26, mob: mobile }); rune.u.uR.value = R1 * 1.5 / .78; rune.u.uSpin.value = 1.1;
  const sh = makeShards({ mob: mobile, count: 64, mode: 4, seed, order: 10, size: .5, wid: .085, thin: .4, rad: R1, len: H, heat: .95, cs: 15, hb });
  const em = makeSparks({ mob: mobile, count: mobile ? 24 : 50, mode: 3, seed, order: 12, size: .01, stretch: .015, spd: .5, rad: R1 * 1.2, len: H, hb });
  obj.add(rune.mesh, sh.mesh, em.mesh); const parts = [rune, sh, em]; setNear(parts, near);
  let age = 0, boom = null; const upL = new THREE.Vector3();
  const TC = 2.3;
  return {
    obj,
    update(t, dt) {
      age += dt || 0;
      toLocal(sh.mesh, WUP, upL);
      const grow = easeOut(age / .45), col = sstep(1.55, TC, age);
      const S = Math.max(.08, grow * (1 - .85 * col)), off = H * .45 * (1 - S);
      for (const s of parts) { s.u.uT.value = age; s.u.uUp.value.copy(upL); }
      sh.u.uK.value = S; sh.u.uK2.value = sstep(.6, TC, age) * .3 + col * .9;
      const ru = rune.u; ru.uRev.value = easeOut(age / .4); ru.uA.value = 1 - sstep(1.7, TC, age); ru.uGlow.value = (.6 + .5 * sstep(.6, TC, age)) * (1 - col * .7); ru.uScorch.value = sstep(.05, .4, age) * (1 - sstep(TC, TC + .8, age));
      ru.uSF.value = .74 * easeOut(age / .6); ru.uEgA.value = ru.uSpin.value * Math.min(age, TC); ru.uEmb.value = 1 - .6 * sstep(TC - .2, TC + .8, age);   // 2026-12-10：漩渦腳下焦痕
      em.mesh.position.copy(upL).multiplyScalar(off); em.u.uRad.value = R1 * 1.2 * S; em.u.uLen.value = H * S;
      sh.mesh.visible = age < TC + .02; em.mesh.visible = age < TC; rune.mesh.visible = age < TC + .8;
      if (age >= TC && !boom) { boom = createExplosion({ mobile, seed: seed + 11, hb }); boom.obj.scale.setScalar(1.7); obj.add(boom.obj); }
      if (boom) { boom.obj.position.copy(upL).multiplyScalar(H * .45); if (!boom.update(t, dt)) { boom.obj.visible = false; } }
      return age < TC + .82;
    },
    dispose() { for (const s of parts) s.dispose(); if (boom) boom.dispose(); },
  };
}

export const FIRE_FX = { createOrb, createBolt, createExplosion, createNova, createPillar, createVortex, createMeteor };
