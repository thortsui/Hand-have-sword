// 風系 3D 特效模組（three.js r170）
// 匯出：createOrb、createBolt、createExplosion、createNova、createPillar、createVortex、createMeteor
// 共通：每個工廠回傳 { obj, update(t, dt, state) → false＝播完, dispose() }；t＝出生後經過秒數
// 材質：transparent、depthWrite:false、premultiplied（rgb＝發光、a＝遮擋），亮背景靠遮擋讀得出來
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

// ---------------------------------------------------------------- 共用 GLSL
const NZ = /* glsl */`
float h1(float n){ return fract(sin(n*127.1+.31)*43758.5453); }
float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
  return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
float rid(float n){ return 1.-abs(n*2.-1.); }
mat2 r2(float a){ float c=cos(a),s=sin(a); return mat2(c,-s,s,c); }
vec3 rotAx(vec3 v,vec3 k,float a){ float c=cos(a),s=sin(a); return v*c+cross(k,v)*s+k*dot(k,v)*(1.-c); }
const vec3 WCOL=vec3(.30,.94,.73);  // V0.1.27：主色改成風元素的青綠（0x3ef0b4 一帶）；白只留在最亮的芯（mix ≤ .4）
const vec3 WDK=vec3(.118,.29,.25);  // V0.1.27 PX2：改色票暗邊 #1E4A40（舊 0x1d6f60 太亮）； // 深青（0x1d6f60）：一般混色的描邊／暗底，亮背景（白天鏡頭）也看得到
const vec3 WCOL0=vec3(.62,.82,1.);  // 舊的淡藍：龍捲柱、真空漩渦維持原樣（已是高品質）
vec3 wHot(vec3 c,float k){ return mix(c,vec3(1.),clamp(k,0.,1.)*.4); }
`;
// 前後半切：uHalf=+1 只畫比物件中心近的、-1 只畫遠的、0 全畫（沒有深度時靠 renderOrder 疊出前後）
const HALF_F = `uniform float uHalf; varying float vZ; varying float vZc;`;
const HALF_T = `if(uHalf*(vZ-vZc)<0.) discard;`;
const SURF_V = /* glsl */`
varying vec3 vP; varying vec3 vN; varying vec3 vV; varying float vZ; varying float vZc;
void main(){ vP=position; vec4 mv=modelViewMatrix*vec4(position,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*normal); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }`;

const PREMUL = { blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
  blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
function mat(vs, fs, uniforms, o = {}) {
  return new THREE.ShaderMaterial(Object.assign({ vertexShader: vs, fragmentShader: fs, uniforms, transparent: true, depthWrite: false }, PREMUL, o));
}
function mesh(geo, material, ro, parent) { const m = new THREE.Mesh(geo, material); m.renderOrder = ro; m.frustumCulled = false; if (parent) parent.add(m); return m; }
// 同一個網格做前後兩份（後半先畫、前半後畫）
function halves(parent, geo, mk, roBack, roFront) { return [mesh(geo, mk(-1), roBack, parent), mesh(geo, mk(1), roFront, parent)]; }
const U = (v) => ({ value: v });
function rng(seed) { let a = seed | 0; return () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const sstep = (a, b, x) => { const t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t); };

// ---------------------------------------------------------------- 氣流絲（參數化 3D 曲線，頂點著色器展開成朝鏡頭的細帶）
// curveGLSL 要定義：vec3 curve(float s, float id, float sd, out float w, out float a)  s∈[0,1]
function ribbonGeo(n, seg, seed = 1) {
  const R = rng(seed), nv = n * (seg + 1) * 2;
  const pos = new Float32Array(nv * 3), ac = new Float32Array(nv * 4), idx = [];
  let k = 0;
  for (let c = 0; c < n; c++) {
    const sd = R() * 0.999 + 0.0005;
    for (let i = 0; i <= seg; i++) for (const side of [-1, 1]) { ac.set([c, sd, i / seg, side], k * 4); k++; }
    const b = c * (seg + 1) * 2;
    for (let i = 0; i < seg; i++) { const a = b + i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('aC', new THREE.BufferAttribute(ac, 4)); g.setIndex(idx);
  return g;
}
const RIB_V = (curve) => /* glsl */`${NZ}
uniform float uT; uniform float uNear; uniform float uVH; attribute vec4 aC; varying vec4 vR; varying float vZ; varying float vZc; varying float vNf;
${curve}
void main(){ float w,a,w2,a2; float s=aC.z;
  vec3 p=curve(s,aC.x,aC.y,w,a); vec3 p1=curve(max(s-.015,0.),aC.x,aC.y,w2,a2); vec3 p2=curve(min(s+.015,1.),aC.x,aC.y,w2,a2);
  vec4 v=modelViewMatrix*vec4(p,1.); vec3 tv=mat3(modelViewMatrix)*(p2-p1); vec3 vd=isOrthographic?vec3(0.,0.,1.):normalize(-v.xyz);
  vec3 sd=cross(tv,vd); float l=length(sd); sd=l>1e-7?sd/l:vec3(0.,1.,0.);
  float sc=length(modelViewMatrix[0].xyz);
  float px=2.*max(-v.z,.05)/(projectionMatrix[1][1]*uVH); float hw=max(w*sc,px*1.3);   // V0.1.27 PX2：最細 2.6 像素（兩階明暗各一半，亮背景才讀得到）
  v.xyz+=sd*aC.w*hw; vZ=v.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z; gl_Position=projectionMatrix*v; vR=vec4(s,aC.w,aC.y,a);
  vNf=uNear>0.?smoothstep(uNear*.45,uNear,length(v.xyz)):1.; }`;
const RIB_F = /* glsl */`${NZ} ${HALF_F}
uniform float uT; uniform vec3 uCol; uniform float uBright; uniform float uOcc; uniform float uLen; uniform float uFlow; uniform float uDk; uniform float uHot; varying vec4 vR; varying float vNf;
void main(){ ${HALF_T}
  float x=abs(vR.y); float core=pow(max(1.-x,0.),2.2); float hot=pow(max(1.-x,0.),7.);
  float br=.25+.75*smoothstep(.22,.72,vn(vec3(vR.x*uLen-uT*uFlow,vR.z*31.7,1.7)));
  float a=clamp(vR.w,0.,1.)*br*vNf;
  if(uDk<0.){ vec3 c0=(uCol*core+vec3(1.)*hot*.9)*uBright*a; gl_FragColor=vec4(c0,min((core*.6+(1.-x)*.25)*uOcc*a,.95)); return; }   // 舊畫法（龍捲柱、漩渦）
  // V0.1.27 PX2：緞帶兩階明暗（ref-vfx-sheet 風欄位）：一半亮青（白只在中線 ≤ 25%）、一半深青 #1E4A40（一般混色），邊緣硬切；
  //   看得出帶子的翻面，亮背景（鏡頭模式）靠深青那一半讀得到
  float top=step(0.,vR.y), m=1.-smoothstep(.8,.97,x), hl=(1.-smoothstep(.12,.3,x))*top;
  vec3 lit=wHot(uCol,hl*uHot)*(.62+.38*hl)*min(uBright,1.1);   // 亮面本體 L≈55，只有中線接近白
  vec3 c=mix(WDK*.95,lit,top)*m*a;
  float o=m*a*mix(.75*uDk,.38*uOcc+.12,top);
  gl_FragColor=vec4(c,min(o,.95)); }`;
function ribbons(parent, { n, seg = 20, seed = 1, curve, uniforms = {}, col = TEAL, bright = 1, occ = 0.5, len = 6, flow = 3, split = false, ro = 2, roFront = 6, dk = 1, hot = 1 }) {
  const g = ribbonGeo(n, seg, seed);
  const base = Object.assign({ uT: U(0), uCol: U(new THREE.Color(...col)), uBright: U(bright), uOcc: U(occ), uLen: U(len), uFlow: U(flow), uDk: U(dk), uHot: U(hot), uNear: U(0), uVH: VH }, uniforms);
  const mk = (h) => mat(RIB_V(curve), RIB_F, Object.assign({}, base, { uHalf: U(h) }));
  const meshes = split ? halves(parent, g, mk, ro, roFront) : [mesh(g, mk(0), ro, parent)];
  return { u: base, meshes, geo: g };
}

const TEAL = [0.3, 0.94, 0.73], BLUE0 = [0.62, 0.82, 1];
// ---------------------------------------------------------------- 碎屑（實體小石塊，instanced；rockGLSL 定義 void rockP(float id, vec4 r, out vec3 pos, out float sz, out float a)）
const ICO = new THREE.IcosahedronGeometry(1, 0);
function rocks(parent, { n, seed = 7, glsl, uniforms = {}, ro = 5, split = false, roFront = 9 }) {
  const g = new THREE.InstancedBufferGeometry();
  g.setAttribute('position', ICO.getAttribute('position')); g.setAttribute('normal', ICO.getAttribute('normal'));
  const R = rng(seed), ar = new Float32Array(n * 4), id = new Float32Array(n);
  for (let i = 0; i < n; i++) { ar.set([R(), R(), R(), R()], i * 4); id[i] = i; }
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(ar, 4)); g.setAttribute('aId', new THREE.InstancedBufferAttribute(id, 1));
  g.instanceCount = n;
  const base = Object.assign({ uT: U(0) }, uniforms);
  const vs = /* glsl */`${NZ}
uniform float uT; attribute vec4 aR; attribute float aId; varying vec3 vN; varying float vA; varying float vZ; varying float vZc; varying float vTone;
${glsl}
void main(){ vec3 pos; float sz,a; rockP(aId,aR,pos,sz,a);
  vec3 ax=normalize(aR.xyz-.5+.001); float ang=uT*(2.+6.*aR.w)+aId*1.7;
  vec3 sh=vec3(1.,.55+.5*aR.y,.7+.4*aR.z);
  vec3 lp=rotAx(position*sh,ax,ang)*sz+pos; vec3 ln=rotAx(normal/sh,ax,ang);
  vec4 mv=modelViewMatrix*vec4(lp,1.); vN=normalize(normalMatrix*ln); vA=a; vTone=aR.y;
  vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z; gl_Position=projectionMatrix*mv; }`;
  const fs = /* glsl */`${HALF_F} varying vec3 vN; varying float vA; varying float vTone;
void main(){ ${HALF_T} if(vA<.01) discard; vec3 n=normalize(vN); float l=clamp(dot(n,normalize(vec3(-.35,.8,.5))),0.,1.);
  vec3 c=mix(vec3(.22,.2,.18),vec3(.34,.31,.27),vTone)*(.35+.85*l)+vec3(.55,.68,.8)*pow(1.-abs(n.z),3.)*.3;
  gl_FragColor=vec4(c*vA,vA); }`;
  const mk = (h) => mat(vs, fs, Object.assign({}, base, { uHalf: U(h) }), { depthWrite: true });
  const meshes = split ? halves(parent, g, mk, ro, roFront) : [mesh(g, mk(0), ro, parent)];
  return { u: base, meshes, geo: g };
}

// ---------------------------------------------------------------- 塵煙／光暈（朝鏡頭的小方片，instanced；glsl 定義 void puffP(float id, vec4 r, out vec3 pos, out float sz, out float a)）
const QUAD = new THREE.IcosahedronGeometry(0.5, 1);   /* 立體：每團塵煙是一顆球，不是平面方片 */
function puffs(parent, { n, seed = 3, glsl, uniforms = {}, ro = 4, mode = 0, col = [0.62, 0.58, 0.52], em = 0.5, occ = 0.55, split = false, roFront = 8 }) {
  const g = new THREE.InstancedBufferGeometry();
  g.index = QUAD.index; g.setAttribute('position', QUAD.getAttribute('position'));
  const R = rng(seed), ar = new Float32Array(n * 4), id = new Float32Array(n);
  for (let i = 0; i < n; i++) { ar.set([R(), R(), R(), R()], i * 4); id[i] = i; }
  g.setAttribute('aR', new THREE.InstancedBufferAttribute(ar, 4)); g.setAttribute('aId', new THREE.InstancedBufferAttribute(id, 1));
  g.instanceCount = n;
  const base = Object.assign({ uT: U(0), uCol: U(new THREE.Color(...col)), uEm: U(em), uOcc: U(occ), uNear: U(0) }, uniforms);
  const vs = /* glsl */`${NZ}
uniform float uT; uniform float uNear; attribute vec4 aR; attribute float aId; varying vec2 vUv; varying float vA; varying float vSd; varying float vZ; varying float vZc;
${glsl}
void main(){ vec3 pos; float sz,a; puffP(aId,aR,pos,sz,a);
  vec4 mv=modelViewMatrix*vec4(pos,1.); float sc=length(modelViewMatrix[0].xyz);
  mv.xy+=r2(aR.w*6.283+uT*(aR.z-.5)*.8)*position.xy*sz*sc; vUv=position.xy*2.; vA=a*(uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)):1.); vSd=aR.x;
  vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z; vec4 m3=mv; m3.z+=position.z*sz*sc; gl_Position=projectionMatrix*m3; }`;
  const fs = mode === 4 ? /* glsl */`${HALF_F}
uniform vec3 uCol; uniform float uEm; uniform float uOcc; varying vec2 vUv; varying float vA; varying float vSd;
void main(){ ${HALF_T} if(vA<.004) discard; float d=length(vUv); float m=exp(-d*d*3.5)*smoothstep(1.,.55,d);
  gl_FragColor=vec4(uCol*m*vA*uEm,m*vA*uOcc); }`
  : mode === 3 ? /* glsl */`${HALF_F}
uniform vec3 uCol; uniform float uEm; uniform float uOcc; varying vec2 vUv; varying float vA; varying float vSd;
void main(){ ${HALF_T} if(vA<.004) discard; vec2 q=vUv*vec2(1.,2.6); float d=length(q); float m=smoothstep(1.,.75,d);
  float vein=1.-.35*smoothstep(.12,0.,abs(vUv.x));
  vec3 c=mix(uCol,uCol*vec3(1.05,1.,.8),vSd)*(.75+.35*vUv.y)*vein; gl_FragColor=vec4(c*m*vA*uEm,m*vA*uOcc); }`
  : mode === 2 ? /* glsl */`${HALF_F}
uniform vec3 uCol; uniform float uEm; uniform float uOcc; varying vec2 vUv; varying float vA; varying float vSd;
void main(){ ${HALF_T} if(vA<.004) discard; float d=length(vUv); float m=smoothstep(1.,.35,d);
  gl_FragColor=vec4(uCol*(.8+.4*vSd)*m*vA*uEm,m*vA*uOcc); }`
  : mode === 0 ? /* glsl */`${NZ} ${HALF_F}
uniform float uT; uniform vec3 uCol; uniform float uEm; uniform float uOcc; varying vec2 vUv; varying float vA; varying float vSd;
void main(){ ${HALF_T} if(vA<.004) discard; float d=length(vUv);
  float n=vn(vec3(vUv*2.3+vSd*13.,uT*.35+vSd*5.)); float n2=vn(vec3(vUv*5.5+vSd*7.,uT*.5));
  float m=smoothstep(.5,.42,d*.55+(n-.5)*.45+(n2-.5)*.2);   // V0.1.27 PX2：低面數塵團：邊緣用雜訊切硬、上亮下暗 2 階
  vec3 c=uCol*mix(.62,1.,step(-.05,vUv.y+(n2-.5)*.4)); gl_FragColor=vec4(c*m*vA*uEm,m*vA*uOcc); }`
    : /* glsl */`${HALF_F}
uniform vec3 uCol; uniform float uEm; uniform float uOcc; varying vec2 vUv; varying float vA; varying float vSd;
void main(){ ${HALF_T} if(vA<.004) discard; float d=length(vUv); float m=exp(-d*d*5.)+.35*exp(-d*d*28.); m*=smoothstep(1.,.6,d);
  gl_FragColor=vec4((uCol+vec3(.3)*exp(-d*d*30.))*m*vA*uEm,m*vA*uOcc); }`;
  const mk = (h) => mat(vs, fs, Object.assign({}, base, { uHalf: U(h) }));
  const meshes = split ? halves(parent, g, mk, ro, roFront) : [mesh(g, mk(0), ro, parent)];
  return { u: base, meshes, geo: g };
}

function disposeAll(obj) { obj.traverse((o) => { if (o.material) o.material.dispose(); if (o.geometry && o.geometry !== ICO && o.geometry !== QUAD) o.geometry.dispose(); }); }
// 畫面高度（像素）：緞帶最細寬度用；遊戲的 fx3dVH() 會呼叫 setViewportHeight
const VH = { value: 720 };
export function setViewportHeight(h) { VH.value = h; }
function setT(list, t) { for (const x of list) x.u.uT.value = t; }
// 近鏡頭淡出（V0.1.27 PX2）：模組自己用「物件世界縮放」換算，離鏡頭 < 0.6 個區域單位的部分淡掉（森林裡大招不會把鏡頭吞掉）
const NEAR_K = 0.6, _ws = new THREE.Vector3();
function autoNear(obj, opts) {
  obj.updateWorldMatrix(true, false); obj.getWorldScale(_ws);
  const n = Math.max(opts.nearFade || 0, NEAR_K * _ws.x); if (obj.userData._near === n) return; obj.userData._near = n;
  obj.traverse(o => { const ms = Array.isArray(o.material) ? o.material : o.material ? [o.material] : []; for (const m of ms) if (m.uniforms && m.uniforms.uNear) m.uniforms.uNear.value = n; });
}
const _q = new THREE.Quaternion(), _v = new THREE.Vector3();
// 世界方向 → obj 的區域方向
function toLocal(obj, dirW, out) { obj.updateWorldMatrix(true, false); obj.getWorldQuaternion(_q).invert(); return out.copy(dirW).applyQuaternion(_q).normalize(); }

// V0.1.27 PX2（S7）：元素球的暗色硬邊外殼：低多邊形切面殼，輪廓那一圈是硬邊暗色（一般混色），內部只有很淡的暗底
//   亮背景（鏡頭／AR）靠它讀出球的輪廓；暗背景是暗色疊暗色，不會變亮
const HULL_VS = `varying vec3 vN; varying vec3 vW; void main(){ vec4 w=modelMatrix*vec4(position,1.); vW=w.xyz; vN=normalize(mat3(modelMatrix)*normal); gl_Position=projectionMatrix*viewMatrix*w; }`;
const HULL_FS = `uniform vec3 uC; uniform float uA; varying vec3 vN; varying vec3 vW;
void main(){ vec3 V=isOrthographic?vec3(viewMatrix[0][2],viewMatrix[1][2],viewMatrix[2][2]):normalize(cameraPosition-vW);
 float r=1.-abs(dot(normalize(vN),V)); float a=uA*(step(.5,r)*.78+.16); gl_FragColor=vec4(uC*a,a); }`;
function orbHull(col, R, order) {
  const g = new THREE.IcosahedronGeometry(R, 1); g.computeVertexNormals();   // 非索引 → 每面平面法線（切面）
  const m = new THREE.ShaderMaterial({ uniforms: { uC: { value: new THREE.Color(col) }, uA: { value: 1 } }, vertexShader: HULL_VS, fragmentShader: HULL_FS, transparent: true, depthWrite: false, depthTest: false,
    blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor });
  const h = new THREE.Mesh(g, m); h.renderOrder = order; h.frustumCulled = false; return h;
}

// ================================================================ 1. 元素物件：壓縮風球
// 分析式多層氣流殼（光線與球殼求交，前後各一次）＋軸向傾斜的半透明風環＋往外甩的氣流絲＋繞球的小碎屑＋飛行螺旋尾流
const ORB_V = /* glsl */`
varying vec3 vP; varying vec3 vCam; varying vec3 vFwd;
void main(){ vP=position; mat4 im=inverse(modelMatrix); vCam=(im*vec4(cameraPosition,1.)).xyz;
  vec3 fw=-vec3(viewMatrix[0][2],viewMatrix[1][2],viewMatrix[2][2]); vFwd=(im*vec4(fw,0.)).xyz;
  gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
const ORB_F = (shells) => /* glsl */`${NZ}
uniform float uT; uniform float uHeat; uniform float uGlow; uniform float uFade; uniform mat3 uM[3]; uniform vec3 uRad;
varying vec3 vP; varying vec3 vCam; varying vec3 vFwd;
vec2 sph(vec3 ro,vec3 rd,float R){ float b=dot(ro,rd); float c=dot(ro,ro)-R*R; float h=b*b-c; if(h<0.) return vec2(-1.); h=sqrt(h); return vec2(-b-h,-b+h); }
// 一層殼上的螺旋氣流紋：在殼自己的自轉座標裡，沿緯線拉長、略為斜切成螺旋，兩個八度＋斷續
vec2 streak(vec3 b,float sd,float k){
  vec3 g=vec3(b.x*.75,(b.y+.3*b.x+.1*b.z)*k,b.z*.75)+sd;
  float r=rid(vn(g)); float e=pow(r,18.); float o=pow(r,4.);
  g=g*vec3(1.6,2.2,1.6)+vec3(3.1,1.7,5.3); r=rid(vn(g)); e+=.55*pow(r,20.); o+=.35*pow(r,5.);
  float br=smoothstep(.2,.7,vn(b*vec3(1.4,2.6,1.4)+sd+20.+vec3(0.,0.,uT*.25)));
  return vec2(e,o)*(.08+.92*br); }
void layer(inout vec4 acc,vec3 p,vec3 rd,float R,mat3 M,float sd,float k,float wt){
  vec3 n=p/R; vec3 b=M*n; vec2 s=streak(b,sd,k);
  float lim=min(1./max(abs(dot(n,rd)),.2),3.2)*.42;          // 視線斜穿殼面越亮（像體積）
  float pole=.06+.94*smoothstep(.2,.8,length(b.xz));        // 軸心不要出現靶心
  vec3 col=wHot(WCOL,s.x*.9);
  vec3 c=col*s.x*lim*wt*pole*1.5+WCOL*.04*lim*wt+WDK*s.y*.16*lim*wt*pole;
  float a=clamp((s.y*.4+.08)*lim*wt*pole,0.,.85);
  acc.rgb+=(1.-acc.a)*c; acc.a+=(1.-acc.a)*a; }
void main(){
  vec3 rd=isOrthographic?normalize(vFwd):normalize(vP-vCam); vec3 ro=isOrthographic?vP-rd*4.:vCam;
  vec4 acc=vec4(0.);
  vec2 hA=sph(ro,rd,uRad.x), hB=sph(ro,rd,uRad.y), hC=sph(ro,rd,uRad.z);
  float tc=max(dot(-ro,rd),0.); float d=length(ro+rd*tc);
  if(hA.x>0.) layer(acc,ro+rd*hA.x,rd,uRad.x,uM[0],0.,10.,1.);
  ${shells > 2 ? 'if(hB.x>0.) layer(acc,ro+rd*hB.x,rd,uRad.y,uM[1],7.3,12.,.9);' : ''}
  if(hC.x>0.) layer(acc,ro+rd*hC.x,rd,uRad.z,uM[2],13.1,14.,.85);
  // 中心亮核（脈動）
  float pul=1.+.12*sin(uT*7.)+.08*sin(uT*11.3);
  float core=(exp(-d*d/.003)*.85+exp(-d*d/.018)*.2+exp(-d*d/.07)*.04)*pul*uGlow*(1.+.6*uHeat);
  acc.rgb+=(1.-acc.a*.55)*wHot(WCOL,1.)*core; acc.a+=(1.-acc.a)*min(core*.25,.4);
  if(hC.y>0.) layer(acc,ro+rd*hC.y,rd,uRad.z,uM[2],13.1,14.,.5);
  ${shells > 2 ? 'if(hB.y>0.) layer(acc,ro+rd*hB.y,rd,uRad.y,uM[1],7.3,12.,.5);' : ''}
  if(hA.y>0.) layer(acc,ro+rd*hA.y,rd,uRad.x,uM[0],0.,10.,.5);
  // 外圍薄薄的淡藍光暈
  float hl=exp(-max(d-uRad.x,0.)*16.)*smoothstep(uRad.x*.8,uRad.x,d)*smoothstep(.6,.48,d)*.2;
  acc.rgb+=(1.-acc.a)*WCOL*hl; acc.a+=(1.-acc.a)*hl*.25;
  gl_FragColor=acc*uFade; }`;
const RING_F = /* glsl */`${NZ} ${HALF_F}
uniform float uT; uniform float uW; uniform vec2 uR; uniform float uA; uniform float uSd;
varying vec3 vP; varying vec3 vN; varying vec3 vV;
void main(){ ${HALF_T}
  float r=length(vP.xy); float a=atan(vP.y,vP.x)-uT*uW; float u=(r-uR.x)/(uR.y-uR.x);
  vec3 g=vec3(cos(a)*1.1,sin(a)*1.1,u*7.+uSd); float rr=rid(vn(g)); float e=pow(rr,14.); float o=pow(rr,4.);
  g=g*vec3(1.7,1.7,2.3)+5.2; rr=rid(vn(g)); e+=.6*pow(rr,16.); o+=.35*pow(rr,4.);
  float br=smoothstep(.2,.75,vn(vec3(cos(a)*1.4,sin(a)*1.4,u*2.+uSd+9.)));
  float env=smoothstep(0.,.25,u)*smoothstep(1.,.55,u)*(1.2-.5*u);
  float sweep=.45+.55*pow(.5+.5*sin(a*2.+1.3),2.);
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.25),3.)*.5;
  float k=env*sweep*(.1+.9*br)*edge*uA;
  vec3 c=wHot(WCOL,e)*e*k*1.6+WCOL*.05*k+WDK*o*.22*k;
  gl_FragColor=vec4(c,clamp((o*.38+.06)*k,0.,.7)); }`;

export function createOrb(opts = {}) {
  const mob = !!opts.mobile, sc = opts.scale ?? 1;
  const obj = new THREE.Group(); obj.scale.setScalar(sc);
  const body = new THREE.Group(); obj.add(body);           // 呼吸縮放
  const shells = mob ? 2 : 3;
  const uM = [new THREE.Matrix3(), new THREE.Matrix3(), new THREE.Matrix3()];
  const ou = { uT: U(0), uHeat: U(0), uGlow: U(1), uFade: U(1), uM: U(uM), uRad: U(new THREE.Vector3(0.27, 0.22, 0.17)) };   // 球殼縮小（使用者：不要明顯的球體）
  const sphereGeo = new THREE.SphereGeometry(0.62, mob ? 16 : 20, mob ? 12 : 14);
  const orbMat = mat(ORB_V, ORB_F(shells), ou, { side: THREE.BackSide });
  mesh(sphereGeo, orbMat, 5, body);
  body.add(orbHull(0x1e4a40, 0.3, 1));   // S7：深青 #1E4A40 硬邊外殼
  // 風環：兩片傾斜的環，前半在球前面畫、後半在球後面畫
  const tilt = new THREE.Group(); tilt.rotation.set(1.18, 0.25, 0.32); body.add(tilt);
  const ringGeo = new THREE.RingGeometry(0.5, 0.8, mob ? 40 : 56, 2);
  const rings = [];
  for (const [w, sd, rx, a] of [[9, 0, 0, 1], [12.5, 4.7, 0.16, 0.7]]) {
    const ru = { uT: U(0), uW: U(w), uR: U(new THREE.Vector2(0.5, 0.8)), uA: U(a), uSd: U(sd) };
    const g = new THREE.Group(); g.rotation.x = rx; g.rotation.y = -rx * 0.6; tilt.add(g);
    halves(g, ringGeo, (h) => mat(SURF_V, RING_F, Object.assign({}, ru, { uHalf: U(h) }), { side: THREE.DoubleSide }), 2, 8);
    rings.push(ru);
  }
  // 往外甩的細氣流絲（跟著風環平面，略有上下散開）
  const fil = ribbons(tilt, { n: mob ? 14 : 24, seg: mob ? 12 : 16, seed: 11, split: true, ro: 3, roFront: 9, bright: 1.35, occ: 0.45, len: 5, flow: 4,
    uniforms: { uSpin: U(5) },
    curve: /* glsl */`uniform float uSpin;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float sp=.45+.35*h1(sd*3.1); float ph=fract(uT*sp+sd*7.);           // 每條絲自己的生命週期
  float th=sd*6.283+uT*uSpin*(.8+.4*h1(sd*5.))+s*(1.6+ph*1.2);
  float r=.2+s*(.35+.55*ph)*(.6+.8*h1(sd*9.));
  float y=(h1(sd*13.)-.5)*1.1*(.25+s)+sin(s*5.+sd*20.+uT*3.)*.07;
  w=(.011+.012*h1(sd*17.))*(1.-.6*s); a=sin(3.1416*s)*sin(3.1416*ph)*1.2;
  return vec3(cos(th)*r,sin(th)*r,y); }` });
  // 繞球的小碎屑
  const rk = rocks(tilt, { n: mob ? 5 : 9, seed: 5, split: true, ro: 1, roFront: 10,
    glsl: /* glsl */`void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*(3.+2.*r.y); float rad=.55+.32*r.z; pos=vec3(cos(th)*rad,sin(th)*rad,(r.w-.5)*.35);
  sz=.008+.014*r.y*r.y; a=1.; }` });
  // 飛行尾流（往 -dir 的螺旋氣流）
  const trail = ribbons(obj, { n: mob ? 5 : 9, seg: mob ? 14 : 18, seed: 21, split: true, ro: 2, roFront: 9, bright: 1.4, occ: 0.6, len: 8, flow: 10,
    uniforms: { uBack: U(new THREE.Vector3(-1, 0, 0)), uFly: U(0) },
    curve: /* glsl */`uniform vec3 uBack; uniform float uFly;
vec3 curve(float s,float id,float sd,out float w,out float a){
  vec3 ax=normalize(uBack); vec3 u=normalize(cross(ax,abs(ax.y)<.9?vec3(0.,1.,0.):vec3(1.,0.,0.))); vec3 v=cross(ax,u);
  float L=2.4*(.6+.4*h1(sd*3.)); float ph=sd*6.283+s*(5.+3.*h1(sd*7.))-uT*13.;
  float rad=(.3+.28*s)*(.6+.4*h1(sd*9.));
  vec3 p=ax*(s*L+.15)+(u*cos(ph)+v*sin(ph))*rad;
  w=(.016*(1.-s*.75)+.003); a=uFly*smoothstep(0.,.06,s)*pow(1.-s,1.1)*1.6; return p; }` });
  // ---- 環境特效：被捲進來繞球轉的細沙與碎葉片、一條條被吸進球裡的細氣流絲、下方被吹起的淡塵圈
  const EU = { uEnv: U(1) };
  const sand = puffs(obj, { n: mob ? 30 : 70, seed: 13, ro: 1, mode: 2, col: SAND, em: 0.95, occ: 0.7, split: true, roFront: 10, uniforms: EU,
    glsl: /* glsl */`uniform float uEnv;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.18+.12*r.w)+r.x); float rad=mix(1.15,.5,ph); float th=r.y*6.283+uT*(1.2+.9/rad);
  float y=(r.z-.5)*.55*rad+sin(th*2.+r.x*9.)*.05; pos=vec3(cos(th)*rad,y,sin(th)*rad);
  sz=.007+.01*r.w; a=uEnv*smoothstep(0.,.25,ph)*smoothstep(1.,.85,ph); }` });
  const leaves = puffs(obj, { n: mob ? 4 : 9, seed: 17, ro: 1, mode: 3, col: [0.62, 0.66, 0.42], em: 0.7, occ: 0.9, split: true, roFront: 10, uniforms: EU,
    glsl: /* glsl */`uniform float uEnv;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.1+.06*r.w)+r.x); float rad=mix(1.05,.55,ph); float th=r.y*6.283+uT*(1.+.7/rad);
  pos=vec3(cos(th)*rad,(r.z-.5)*.5*rad,sin(th)*rad); sz=(.03+.025*r.w)*(.6+.4*abs(sin(uT*5.+r.x*20.))); a=uEnv*smoothstep(0.,.2,ph)*smoothstep(1.,.8,ph); }` });
  const suck = ribbons(obj, { n: mob ? 6 : 12, seg: mob ? 12 : 16, seed: 15, split: true, ro: 2, roFront: 9, bright: 0.85, occ: 0.35, len: 6, flow: -7, uniforms: EU,
    curve: /* glsl */`uniform float uEnv;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float ph=fract(uT*(.3+.2*h1(sd*3.))+sd*5.); float r0=mix(1.1,.7,ph); float r=mix(r0,.44,s*s);
  vec3 k=normalize(vec3(h1(sd*9.)-.5,1.2,h1(sd*13.)-.5)+vec3(0.,0.,0.)); k=normalize(mix(k,normalize(vec3(h1(sd*15.),h1(sd*19.),h1(sd*23.))-.5),.75));
  vec3 d0=normalize(cross(k,vec3(.31,.83,.47))); float th=sd*6.283+uT*.9+s*(.7+.5*h1(sd*7.));
  w=(.004+.003*h1(sd*11.))*(.4+.6*(1.-s)); a=uEnv*smoothstep(0.,.3,s)*smoothstep(1.,.8,s)*sin(3.1416*ph)*.8;
  return rotAx(d0,k,th)*r; }` });
  // V0.1.27：球下面被吹起的塵：沿旋轉方向拉長的細塵帶（以前是朝鏡頭的白色圓片，像 2D 白斑）
  const ground = ribbons(obj, { n: mob ? 8 : 16, seg: mob ? 10 : 14, seed: 19, ro: 0, roFront: 9, split: true, col: [0.66, 0.6, 0.48], bright: 0.55, occ: 0.6, len: 4, flow: 3, hot: 0, dk: 0.6, uniforms: EU,
    curve: /* glsl */`uniform float uEnv;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float sp=1.5+.9*h1(sd*3.); float th=sd*6.283+uT*sp+s*(.9+.7*h1(sd*5.)); float rad=(.32+.26*h1(sd*7.))*(1.+.12*s);
  float y=-.5-.08*h1(sd*9.)+.03*sin(s*6.+uT*2.+sd*9.);
  w=(.006+.008*h1(sd*11.))*(1.-.5*abs(s-.5)*2.); a=uEnv*sin(3.1416*s)*(.45+.4*h1(sd*13.)); return vec3(cos(th)*rad,y,sin(th)*rad); }` });
  const all = [fil, rk, trail, sand, leaves, suck, ground, ...rings.map((u) => ({ u }))];
  const axes = [new THREE.Euler(0.35, 0, 0.2), new THREE.Euler(-0.5, 0.8, 0.4), new THREE.Euler(0.9, -0.4, -0.3)];
  const spins = [2.6, -3.4, 4.6];
  const m4 = new THREE.Matrix4(), m4b = new THREE.Matrix4(), dl = new THREE.Vector3();
  let fly = 0;
  return {
    obj,
    update(t, dt, state = {}) {
      const heat = state.heat ?? 0;
      ou.uT.value = t; ou.uHeat.value = heat; setT(all, t);
      for (let i = 0; i < 3; i++) {   // 每層殼：固定傾斜軸＋自轉
        m4.makeRotationFromEuler(axes[i]); m4b.makeRotationY(t * spins[i] * (1 + 0.5 * heat)); m4.multiply(m4b);
        uM[i].setFromMatrix4(m4).transpose();
      }
      tilt.rotation.z = 0.32 + t * 0.4;
      body.scale.setScalar(1 + 0.025 * Math.sin(t * 2.3) + 0.015 * Math.sin(t * 5.1));
      fly += ((state.flying ? 1 : 0) - fly) * Math.min(1, dt * 8);
      trail.u.uFly.value = fly; EU.uEnv.value = (opts.env ?? 1) * (1 - fly);   // 飛行時環境特效淡出（拖尾接手）
      if (state.dir) trail.u.uBack.value.copy(toLocal(obj, state.dir, dl)).negate();
      return true;
    },
    dispose() { disposeAll(obj); },
  };
}

// ---------------------------------------------------------------- 新月刃（3D 楔形：刃緣在 z=0，往內兩片張開；u 沿弧、v 從刃緣 0 到內緣 1）
function crescentGeo(R, A, W, depth, nu = 40, nv = 6, taper = 0.75) {
  const pos = [], uv = [], idx = [];
  for (const sh of [-1, 1]) {
    const b = pos.length / 3;
    for (let j = 0; j <= nv; j++) for (let i = 0; i <= nu; i++) {
      const u = i / nu, v = j / nv, th = (u - 0.5) * 2 * A, w = W * Math.pow(Math.sin(Math.PI * u), taper), rr = R - v * w;
      pos.push(Math.cos(th) * rr - R, Math.sin(th) * rr, sh * v * w * depth); uv.push(u, v);
    }
    for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) { const a = b + j * (nu + 1) + i, c = a + nu + 1; idx.push(a, c, a + 1, a + 1, c, c + 1); }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals(); return g;
}
const CRES_V = /* glsl */`varying vec2 vUv; varying vec3 vN; varying vec3 vV; varying float vZ; varying float vZc;
void main(){ vUv=uv; vec4 mv=modelViewMatrix*vec4(position,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*normal); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }`;
const CRES_F = /* glsl */`${NZ} ${HALF_F}
uniform float uT; uniform float uA; uniform float uFlow; uniform float uSd; uniform float uRev; uniform float uHot;
varying vec2 vUv; varying vec3 vN; varying vec3 vV;
void main(){ ${HALF_T}
  float u=vUv.x, v=vUv.y;
  float vis=smoothstep(uRev,uRev-.08,u);                         // 由一端往另一端劃出來
  float head=exp(-pow((u-uRev+.04)*14.,2.))*step(.001,uRev)*step(uRev,1.02);
  float rim=exp(-v*10.)*1.1+exp(-v*3.)*.3;
  vec3 g=vec3(u*3.-uT*uFlow,v*9.+uSd,uSd); float rr=rid(vn(g)); float e=pow(rr,10.); float o=pow(rr,3.);
  g=vec3(u*6.5-uT*uFlow*1.6,v*17.+uSd,uSd+4.); rr=rid(vn(g)); e+=.6*pow(rr,12.); o+=.3*pow(rr,3.);
  float tip=smoothstep(0.,.14,u)*smoothstep(1.,.86,u); float inner=smoothstep(1.,.45,v);
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.3),2.5)*.55;
  float k=tip*vis*uA;
  vec3 rc=wHot(WCOL,1.);
  float body=smoothstep(.04,.3,v)*smoothstep(1.,.55,v);                     // 刃身：深青半透明（亮背景看得到刃的形狀）
  float back=smoothstep(.62,.8,v)*smoothstep(1.,.92,v);                      // V0.1.27 PX2：刃背一道硬邊深青 #1E4A40（亮背景讀得到月牙）
  vec3 c=(rc*rim*(1.15+uHot)+WCOL*e*inner*.95*edge+WCOL*.1*inner+rc*head*1.3+WDK*body*(.5+.5*o)+WDK*back*.9)*k;
  float al=(rim*.6+o*inner*.35+.1*inner+body*(.42+.25*o)+back*.7)*k;
  gl_FragColor=vec4(c,clamp(al,0.,.9)); }`;
function crescent(parent, geo, { a = 1, flow = 3, sd = 0, rev = 2, hot = 0, ro = 4 } = {}) {
  const u = { uT: U(0), uA: U(a), uFlow: U(flow), uSd: U(sd), uRev: U(rev), uHot: U(hot), uHalf: U(0) };
  const m = mesh(geo, mat(CRES_V, CRES_F, u, { side: THREE.DoubleSide }), ro, parent); return { u, m };
}

// ================================================================ 2. 射擊：新月風刃
export function createBolt(opts = {}) {
  const mob = !!opts.mobile, sc = opts.scale ?? 1;
  const obj = new THREE.Group(); obj.scale.setScalar(sc);
  const rig = new THREE.Group(); obj.add(rig);                  // +x＝飛行方向
  const roll = new THREE.Group(); rig.add(roll);                // 繞飛行軸旋轉
  const geo = crescentGeo(0.5, 1.05, 0.2, 0.3, mob ? 24 : 32, mob ? 3 : 4, 1.3);
  const blades = [crescent(roll, geo, { a: 1, flow: 4, sd: 0, ro: 6 })];
  for (const [x, s, a, sd] of [[-0.17, 0.88, 0.4, 0.8], [-0.36, 0.74, 0.2, -0.7]]) {   // 後面兩片殘影
    const g = new THREE.Group(); g.position.x = x; g.scale.setScalar(s); g.rotation.x = sd * 0.15; roll.add(g); g.userData.sd = sd;
    blades.push(crescent(g, geo, { a, flow: 4, sd: sd + 4, ro: 5 }));
  }
  // 從刃上往後拖的氣流絲（有些扭成螺旋、有些是筆直的速度線）
  const tr = ribbons(roll, { n: mob ? 7 : 14, seg: mob ? 16 : 24, seed: 31, ro: 3, bright: 1.15, occ: 0.5, len: 7, flow: 9,
    curve: /* glsl */`vec3 curve(float s,float id,float sd,out float w,out float a){
  float u=.1+.8*h1(sd*3.7); u=mix(u,step(.5,u),.35); float th=(u-.5)*2.1; vec3 p0=vec3(cos(th)*.47-.5,sin(th)*.47,0.);
  float st=step(.8,h1(sd*5.3));                                     // 少數筆直速度線
  float L=(1.+.9*h1(sd*7.))*(1.+st*.6);
  float wav=sin(s*(3.+2.5*h1(sd*9.))-uT*8.+sd*20.)*s*(1.-st);
  vec3 p=p0+vec3(-s*L,-p0.y*s*.7+wav*.16,cos(s*3.5-uT*8.+sd*13.)*s*.14*(1.-st));
  w=(.013*(1.-s*.7)+.002)*(1.-st*.5); a=smoothstep(0.,.05,s)*pow(1.-s,1.3)*(1.-st*.4)*1.3; return p; }` });
  const rk = rocks(rig, { n: mob ? 4 : 8, seed: 33, ro: 2,
    glsl: /* glsl */`void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*1.3+r.x); pos=vec3(-.3-ph*1.6,(r.y-.5)*.7,(r.z-.5)*.5); sz=.006+.01*r.w; a=sin(ph*3.14); }` });
  const all = [tr, rk, ...blades];
  const dir = new THREE.Vector3(1, 0, 0), ux = new THREE.Vector3(1, 0, 0);
  if (opts.dir) toLocal(obj, opts.dir, dir);
  rig.quaternion.setFromUnitVectors(ux, dir);
  return {
    obj,
    update(t, dt, state = {}) {
      setT(all, t);
      if (state.dir) { toLocal(obj, state.dir, dir); rig.quaternion.setFromUnitVectors(ux, dir); }
      roll.rotation.x = t * 5;
      const k = sstep(0, 0.06, t); blades[0].u.uA.value = k; blades[1].u.uA.value = 0.45 * k; blades[2].u.uA.value = 0.22 * k;
      return true;
    },
    dispose() { disposeAll(obj); },
  };
}

// 用 dir 把群組的 +z 轉到指定方向（平面類特效：X 斬、漩渦盤）
function faceTo(g, n) { if (n) g.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), _v.copy(n).normalize()); }
const SAND = [0.9, 0.85, 0.74];   // 乾淨的淡米色細沙

// ================================================================ 3. 命中爆炸（約 0.5 秒）
// V0.1.27：兩道交叉的新月刃（劈開）＋往外擴的細絲衝擊環＋0.3 秒的漩渦殘影＋往外甩的氣流＋細沙；
// 以前是一個 X 斬痕加灰塵，最後剩一團暗灰污漬 → 灰塵改少、提早淡出
export function createExplosion(opts = {}) {
  const mob = !!opts.mobile, sc = opts.scale ?? 1, D = opts.duration ?? 0.5;
  const obj = new THREE.Group(); obj.scale.setScalar(sc);
  const pl = new THREE.Group(); obj.add(pl); faceTo(pl, opts.normal || (opts.dir ? _v.copy(opts.dir).negate() : null));
  // V0.1.27 PX2：拿掉兩片交叉的巨大新月刃（佔畫面 60% 的 X 貼片，下擊暴流／天翔龍捲／土風漩渦結尾都用這個）；
  //   改成 3～4 條從上往下壓的螺旋緞帶（兩階明暗）＋地面捲起的褐色塵土（ref-vfx-sheet 風欄位落地）
  const PR = { uP: U(0) };
  const press = ribbons(obj, { n: mob ? 3 : 4, seg: mob ? 18 : 26, seed: 49, ro: 7, bright: 1.15, occ: 0.6, len: 5, flow: 5, uniforms: PR,
    curve: /* glsl */`uniform float uP;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float E=1.-pow(1.-uP,2.2); float th=sd*6.283+id*2.1+s*7.5-uT*7.;
  float y=mix(.5,-.28,s)-.18*E+.12; float r=mix(.06,.34,s*s)*(.75+.35*E);
  w=(.04+.016*h1(sd*5.))*(1.-.4*s); a=smoothstep(0.,.12,s)*smoothstep(1.,.8,s)*smoothstep(0.,.08,uP)*(1.-smoothstep(.55,.95,uP))*1.2;
  return vec3(cos(th)*r,y,sin(th)*r); }` });
  const sl = [];
  // 往外擴的細絲衝擊環（不完整的弧，各自略為傾斜 → 立體）
  const ring = ribbons(pl, { n: mob ? 5 : 8, seg: mob ? 22 : 34, seed: 42, ro: 5, bright: 1.1, occ: 0.6, len: 7, flow: 7,
    uniforms: { uP: U(0) },
    curve: /* glsl */`uniform float uP;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float E=(1.-pow(1.-uP,2.6))*(.45+.2*h1(sd*3.)); float th=sd*6.283+s*6.283*(.4+.45*h1(sd*5.))+uT*(1.5+h1(sd*9.));
  float tl=(h1(sd*7.)-.5)*.9; vec3 p=vec3(cos(th)*E,sin(th)*E,0.); p.z=sin(th+sd*9.)*tl*E*.35;
  w=(.008+.007*h1(sd*11.))*(1.-.5*uP); a=sin(3.1416*s)*smoothstep(0.,.04,uP)*(1.-smoothstep(.35,1.,uP))*1.4; return p; }` });
  // 漩渦殘影（約 0.3 秒）：劈開之後原地留一圈往內捲的細絲
  const swirl = ribbons(pl, { n: mob ? 5 : 9, seg: mob ? 16 : 24, seed: 44, ro: 4, bright: 1.05, occ: 0.55, len: 6, flow: -6,
    uniforms: { uP: U(0) },
    curve: /* glsl */`uniform float uP;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float r=(.04+.3*s*(.75+.5*h1(sd*3.)))*(.7+.5*uP); float th=sd*6.283-s*(3.6+1.5*h1(sd*5.))-uT*(8.+3.*h1(sd*7.));
  w=(.006+.008*s)*(.6+.6*h1(sd*9.)); a=sin(3.1416*s)*smoothstep(.3,.45,uP)*(1.-smoothstep(.75,.98,uP))*1.2; return vec3(cos(th)*r,sin(th)*r,(h1(sd*11.)-.5)*.12*s); }` });
  const out = ribbons(obj, { n: mob ? 6 : 12, seg: mob ? 14 : 20, seed: 43, ro: 4, bright: 1, occ: 0.5, len: 6, flow: 5,
    uniforms: { uP: U(0) },
    curve: /* glsl */`uniform float uP;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float z=h1(sd*3.)*2.-1.; float ph0=h1(sd*5.)*6.283; vec3 d=vec3(sqrt(1.-z*z)*cos(ph0),sqrt(1.-z*z)*sin(ph0),z);
  vec3 t1=normalize(cross(d,vec3(.3,.8,.5))); float E=(1.-pow(1.-uP,2.5))*.7;
  float r=E*(.3+.7*s); float th=(1.-s)*1.1*(.6+.8*h1(sd*7.));
  vec3 p=(d*cos(th)+t1*sin(th))*r;
  w=(.011*(1.-s)+.002); a=smoothstep(0.,.3,s)*smoothstep(1.,.75,s)*(1.-smoothstep(.35,1.,uP)); return p; }` });
  const dust = puffs(obj, { n: mob ? 6 : 10, seed: 45, ro: 3, col: [0.61, 0.54, 0.45], em: 0.55, occ: 0.6, uniforms: { uP: U(0) },
    glsl: /* glsl */`uniform float uP;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=r.x*6.283+uT*1.5; float E=1.-pow(1.-uP,2.); float rad=(.15+.3*E)*(.6+.5*r.z);
  pos=vec3(cos(ph)*rad,-.3+.12*r.y*E,sin(ph)*rad);   // 褐色塵土只在下方（地面）捲起
  sz=(.08+.07*r.w)*(.5+.8*E); a=smoothstep(0.,.1,uP)*(1.-smoothstep(.45,.9,uP)); }` });
  const grains = puffs(obj, { n: mob ? 24 : 60, seed: 48, ro: 6, mode: 2, col: SAND, em: 0.9, occ: 0.7, uniforms: { uP: U(0) },
    glsl: /* glsl */`uniform float uP;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float z=r.y*2.-1.; float ph=r.x*6.283; vec3 d=vec3(sqrt(1.-z*z)*cos(ph),sqrt(1.-z*z)*sin(ph),z*.7);
  float E=1.-pow(1.-uP,1.8); pos=d*(.08+.6*E*(.3+.7*r.z))+vec3(0.,-.3*uP*uP,0.); sz=.008+.012*r.w; a=smoothstep(0.,.06,uP)*(1.-smoothstep(.6,1.,uP)); }` });
  const flash = puffs(obj, { n: 1, seed: 46, ro: 8, mode: 1, col: [0.55, 0.95, 0.82], em: 1.3, occ: 0.15, uniforms: { uP: U(0) },
    glsl: /* glsl */`uniform float uP;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){ pos=vec3(0.); sz=.22+.35*uP; a=exp(-uP*14.); }` });
  const rk = rocks(obj, { n: mob ? 8 : 16, seed: 47, ro: 6, uniforms: { uP: U(0) },
    glsl: /* glsl */`uniform float uP;
void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float z=r.y*2.-1.; float ph=r.x*6.283; vec3 d=vec3(sqrt(1.-z*z)*cos(ph),sqrt(1.-z*z)*sin(ph),z);
  float tt=uP*.5; pos=d*tt*(1.1+1.3*r.z)+vec3(0.,-2.*tt*tt,0.); sz=.008+.014*r.w*r.w; a=1.-smoothstep(.75,1.,uP); }` });
  const all = [press, ring, swirl, out, dust, grains, flash, rk, ...sl];
  return {
    obj,
    update(t) {
      const p = clamp01(t / D); autoNear(obj, opts);
      setT(all, t); for (const x of [press, ring, swirl, out, dust, grains, flash, rk]) x.u.uP.value = p;
      for (let i = 0; i < sl.length; i++) {
        const c = sl[i], s = c.u, q = clamp01((p - (i % 2) * 0.08 - (i > 1 ? 0.05 : 0)) / 0.2);
        s.uRev.value = q * 1.15; s.uA.value = c.a0 * (1 - sstep(0.4, 0.85, p)); s.uHot.value = 0.8 * (1 - p);
        c.g.scale.setScalar(c.s0 * (0.75 + 0.4 * (1 - Math.pow(1 - p, 3))));   // 劈開：刃一邊劃出一邊往外張
      }
      return t < D;
    },
    dispose() { disposeAll(obj); },
  };
}

// ---------------------------------------------------------------- 颶風環（環面網格，頂點著色器依半徑展開；氣流紋繞環旋轉、繞管子翻捲）
const TORUS_V = /* glsl */`
uniform float uT; uniform float uR; uniform float ur; uniform float uH; uniform float uLift;
varying vec3 vN; varying vec3 vV; varying float vPhi; varying float vPsi; varying float vZ; varying float vZc;
void main(){ float ph=uv.x*6.2832; float ps=uv.y*6.2832+3.1416;
  float wob=1.+.07*sin(ph*3.+uT*4.)+.05*sin(ph*7.-uT*6.);
  float rx=ur*wob, ry=ur*uH*wob; vec3 c=vec3(cos(ph),0.,sin(ph));
  vec3 p=c*(uR+rx*cos(ps))+vec3(0.,ry*sin(ps)+ry*uLift,0.);
  vec3 n=normalize(c*cos(ps)/rx+vec3(0.,sin(ps)/ry,0.));
  vec4 mv=modelViewMatrix*vec4(p,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*n); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); vPhi=ph; vPsi=ps; gl_Position=projectionMatrix*mv; }`;
const TORUS_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uW; uniform float uRoll; uniform float uSd; uniform float uDust;
varying vec3 vN; varying vec3 vV; varying float vPhi; varying float vPsi;
void main(){
  float a=vPhi-uT*uW; float ps=vPsi+uT*uRoll;
  vec3 g=vec3(cos(a)*1.1,sin(a)*1.1,sin(ps)*3.6+cos(ps)*1.3)+uSd; float rr=rid(vn(g)); float e=pow(rr,15.); float o=pow(rr,4.);
  g=vec3(cos(a)*2.3,sin(a)*2.3,sin(ps)*7.5+cos(ps)*2.6)+uSd+7.; rr=rid(vn(g)); e+=.6*pow(rr,17.); o+=.35*pow(rr,4.);
  float br=smoothstep(.2,.7,vn(vec3(cos(a)*1.1,sin(a)*1.1,sin(ps)*.8+uSd+20.)));
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.22),3.)*.4;
  float bot=smoothstep(.2,-.9,sin(vPsi));                         // 環的下緣帶一點沙色
  float k=uA*(.1+.9*br)*edge;
  vec3 col=mix(wHot(WCOL,e),vec3(.92,.86,.74),bot*uDust*.6);
  float fill=(.55+.45*br)*(.6+.4*vn(vec3(cos(a)*3.,sin(a)*3.,ps*1.3+uSd)));         // 半透明塵環：把環填滿（以前偏淡、空心）
  vec3 c=col*e*k*.85+mix(WCOL,vec3(.9,.85,.74),bot*uDust)*.05*k+mix(WDK,vec3(.5,.45,.36),bot*uDust*.7)*fill*.2*k;
  gl_FragColor=vec4(c,clamp((o*.26+.05+fill*.13+bot*uDust*.1)*k,0.,.65)); }`;
function hurricane(parent, { mob, ro = 3, roF = 9, sd = 0, w = 3, roll = 4, dust = 1, nRib = 34, surf = true }) {
  const u = { uT: U(0), uR: U(1), ur: U(0.3), uH: U(1.3), uLift: U(0.85), uA: U(1), uW: U(w), uRoll: U(roll), uSd: U(sd), uDust: U(dust) };
  if (surf) {
    const geo = new THREE.TorusGeometry(1, 1, mob ? 6 : 8, mob ? 28 : 40);
    mesh(geo, mat(TORUS_V, TORUS_F, u, { side: THREE.BackSide }), ro, parent);
    mesh(geo, mat(TORUS_V, TORUS_F, u, { side: THREE.FrontSide }), roF, parent);
  }
  // 環面上一條條繞環、慢慢翻捲的清楚氣流線（主要的「風」感）
  const rb = ribbons(parent, { n: mob ? Math.ceil(nRib * 0.45) : nRib, seg: mob ? 12 : 16, seed: 91 + sd, split: false, ro: ro + 1, roFront: roF + 1, bright: 1.25, occ: 0.5, len: 5, flow: 6,
    uniforms: { uR: u.uR, ur: u.ur, uH: u.uH, uLift: u.uLift, uA: u.uA, uW: u.uW, uRoll: u.uRoll },
    curve: /* glsl */`uniform float uR; uniform float ur; uniform float uH; uniform float uLift; uniform float uA; uniform float uW; uniform float uRoll;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float ph=sd*6.283+uT*uW*(.8+.4*h1(sd*3.))+s*(1.2+1.3*h1(sd*5.));
  float ps=h1(sd*7.)*6.283+s*(.6+.8*h1(sd*11.))+uT*uRoll*.25;
  float k=1.+.18*(h1(sd*13.)-.3); float rx=ur*k, ry=ur*uH*k; vec3 c=vec3(cos(ph),0.,sin(ph));
  w=(.006+.012*h1(sd*17.))*(.5+uR*.35)*(1.-abs(s-.5)); a=sin(3.1416*s)*uA*(.6+.6*h1(sd*19.))*1.3;
  return c*(uR+rx*cos(ps))+vec3(0.,ry*sin(ps)+ry*uLift,0.); }` });
  return { u };
}
function upTo(g, n) { if (n) g.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), _v.copy(n).normalize()); }

// ================================================================ 4. 大範圍爆發（約 1 秒）：往外擴的颶風衝擊環＋捲起的細沙與碎屑
export function createNova(opts = {}) {
  const mob = !!opts.mobile, sc = opts.scale ?? 1, D = opts.duration ?? 1;
  const obj = new THREE.Group(); obj.scale.setScalar(sc);
  const g = new THREE.Group(); obj.add(g); upTo(g, opts.normal);
  // V0.1.27：風痕加密（環上的氣流線 34→52、內環 14→26、外圈 14→24），環面改成半透明塵環填滿
  const ring = hurricane(g, { mob, ro: 3, roF: 9, sd: 0, w: 2.6, roll: 5, nRib: 52 });
  const ring2 = hurricane(g, { mob, ro: 2, roF: 8, sd: 9, w: 3.6, roll: 7, dust: 0, nRib: 26, surf: false });
  const PU = { uP: U(0), uRR: U(0.3) };
  const sw = ribbons(g, { n: mob ? 11 : 24, seg: mob ? 12 : 16, seed: 51, ro: 4, bright: 1.1, occ: 0.5, len: 6, flow: 6, uniforms: PU,
    curve: /* glsl */`uniform float uP; uniform float uRR;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float th=sd*6.283+uT*(2.2+1.2*h1(sd*3.))+s*(.9+.8*h1(sd*5.));
  float r=uRR*(.92+.26*h1(sd*7.))+(s-.5)*.08; float y=.05+uRR*.55*(.15+1.1*h1(sd*9.))+sin(s*6.+sd*9.)*.04;
  w=.011*(1.-abs(s-.5))+.002; a=sin(3.1416*s)*(1.-smoothstep(.55,1.,uP))*smoothstep(0.,.08,uP)*1.3; return vec3(cos(th)*r,y,sin(th)*r); }` });
  const dust = puffs(g, { n: mob ? 20 : 46, seed: 53, ro: 5, col: SAND, em: 0.5, occ: 0.4, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*1.4; float rad=uRR*(.85+.32*r.z); pos=vec3(cos(th)*rad,.06+.3*r.y*r.y*(.4+uP),sin(th)*rad);
  sz=(.3+.35*r.w)*(.6+.8*uP); a=smoothstep(0.,.12,uP)*(1.-smoothstep(.5,1.,uP))*.75; }` });
  const grains = puffs(g, { n: mob ? 36 : 80, seed: 54, ro: 6, mode: 2, col: SAND, em: 0.95, occ: 0.75, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*(2.+2.*r.y); float rad=uRR*(.8+.5*r.z); pos=vec3(cos(th)*rad,(.05+1.2*r.y*r.y)*(.3+uP)*.9,sin(th)*rad);
  sz=.018+.022*r.w; a=smoothstep(0.,.08,uP)*(1.-smoothstep(.65,1.,uP)); }` });
  const rk = rocks(g, { n: mob ? 7 : 13, seed: 55, ro: 7, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*1.8; float tt=uP; float rad=uRR*(.85+.35*r.z);
  pos=vec3(cos(th)*rad,max(0.,(1.5+1.5*r.y)*tt-3.*tt*tt)+.05,sin(th)*rad); sz=.018+.03*r.w*r.w; a=1.-smoothstep(.8,1.,uP); }` });
  const flash = puffs(g, { n: 1, seed: 56, ro: 10, mode: 1, col: [0.55, 0.95, 0.82], em: 1.3, occ: 0.12, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){ pos=vec3(0.,.3,0.); sz=.8+2.*uP; a=exp(-uP*8.); }` });
  const all = [ring, ring2, sw, dust, grains, rk, flash];
  return {
    obj,
    update(t) {
      const p = clamp01(t / D), e = 1 - Math.pow(1 - p, 3); autoNear(obj, opts);
      setT(all, t); PU.uP.value = p;
      const R = 0.25 + 2.2 * e; PU.uRR.value = R;
      const fade = sstep(0, 0.06, p) * (1 - sstep(0.5, 1, p));
      Object.assign(ring.u, {}); ring.u.uR.value = R; ring.u.ur.value = 0.14 + 0.24 * e; ring.u.uA.value = fade; ring.u.uH.value = 1.9;
      ring2.u.uR.value = R * 0.8; ring2.u.ur.value = 0.08 + 0.14 * e; ring2.u.uA.value = fade * 0.7; ring2.u.uH.value = 1.5;
      return t < D;
    },
    dispose() { disposeAll(obj); },
  };
}

// ================================================================ 5. 元素柱（2 秒，高約 3）：龍捲柱
const FUN = /* glsl */`
uniform float uHt; uniform float uRw;
float funR(float h){ return uRw*(.14+.82*pow(h,1.3)); }
vec2 funO(float h){ return vec2(sin(h*3.1-uT*2.1),cos(h*2.6-uT*1.7))*.16*h; }`;
const FUN_V = /* glsl */`${NZ}
uniform float uT; uniform float uK; ${FUN}
varying vec3 vN; varying vec3 vV; varying float vH; varying float vPh; varying float vZ; varying float vZc;
void main(){ float h=position.y+.5; float ph=atan(position.z,position.x);
  float r=funR(h)*uK*(1.+.07*sin(ph*3.+h*9.-uT*6.)); vec2 o=funO(h);
  vec3 p=vec3(cos(ph)*r+o.x,h*uHt,sin(ph)*r+o.y);
  vec3 n=normalize(vec3(cos(ph),-.35,sin(ph)));
  vec4 mv=modelViewMatrix*vec4(p,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*n); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); vH=h; vPh=ph; gl_Position=projectionMatrix*mv; }`;
const FUN_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uW; uniform float uSd; uniform float uDust; uniform float uHt;
varying vec3 vN; varying vec3 vV; varying float vH; varying float vPh;
void main(){ float h=vH;
  float a=vPh-uT*uW*(1.25-.45*h)+h*2.2;
  vec3 g=vec3(cos(a)*.8,sin(a)*.8,h*uHt*4.5-uT*2.5+uSd); float rr=rid(vn(g)); float e=pow(rr,15.); float o=pow(rr,4.);
  g=vec3(cos(a)*1.7,sin(a)*1.7,h*uHt*9.-uT*4.+uSd+5.); rr=rid(vn(g)); e+=.5*pow(rr,17.); o+=.3*pow(rr,4.);
  float br=smoothstep(.2,.72,vn(vec3(cos(a)*.9,sin(a)*.9,h*uHt*1.4-uT+uSd+20.)));
  float env=smoothstep(0.,.07,h)*smoothstep(1.,.78,h);
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.2),3.)*.4;
  float sand=uDust*smoothstep(.45,0.,h);
  float k=uA*env*(.1+.9*br)*edge;
  vec3 col=mix(mix(WCOL0,vec3(1.),clamp(e,0.,1.)),vec3(.93,.87,.75),sand*.7);
  vec3 c=col*e*k*1.7+mix(WCOL0,vec3(.9,.85,.74),sand)*.035*k;
  gl_FragColor=vec4(c,clamp((o*.3+.035+sand*.1)*k,0.,.8)); }`;
export function createPillar(opts = {}) {
  const mob = !!opts.mobile, sc = opts.scale ?? 1, D = opts.duration ?? 2, H = opts.height ?? 3;
  const obj = new THREE.Group(); obj.scale.setScalar(sc);
  const FU = { uT: U(0), uHt: U(0.01), uRw: U(1) };
  const geo = new THREE.CylinderGeometry(1, 1, 1, mob ? 20 : 28, mob ? 8 : 11, true);
  const layers = [];
  for (const [k, w, sd, dust, a, ro] of [[1, 3.2, 0, 1, 1, 2], [0.62, 4.6, 6.1, 0.4, 0.8, 1]]) {
    const u = Object.assign({ uK: U(k), uA: U(a), uW: U(w), uSd: U(sd), uDust: U(dust) }, FU); u.a0 = a;
    mesh(geo, mat(FUN_V, FUN_F, u, { side: THREE.BackSide }), ro, obj);
    mesh(geo, mat(FUN_V, FUN_F, u, { side: THREE.FrontSide }), ro + 7, obj);
    layers.push(u);
  }
  const PU = Object.assign({ uP: U(0), uA: U(1) }, FU);
  const hel = ribbons(obj, { n: mob ? 6 : 11, seg: mob ? 16 : 24, seed: 61, split: false, ro: 4, roFront: 10, bright: 1.1, occ: 0.5, len: 7, flow: 5, uniforms: PU, col: BLUE0, dk: -1,
    curve: /* glsl */`uniform float uP; uniform float uA; ${FUN}
vec3 curve(float s,float id,float sd,out float w,out float a){
  float h0=h1(sd*3.)*.45; float h=h0+s*(.45+.15*h1(sd*5.)); float th=sd*6.283+h*5.-uT*(5.5+2.*h1(sd*7.));
  float r=funR(h)*(1.1+.2*h1(sd*9.)); vec2 o=funO(h);
  w=.012*(1.-abs(s-.5))+.003; a=sin(3.1416*s)*uA*1.2; return vec3(cos(th)*r+o.x,h*uHt,sin(th)*r+o.y); }` });
  const dust = puffs(obj, { n: mob ? 16 : 34, seed: 63, ro: 5, col: SAND, em: 0.5, occ: 0.32, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283+uT*(1.6+r.y); float rad=.3+.8*r.z; pos=vec3(cos(th)*rad,.1+.3*r.y*r.y,sin(th)*rad);
  sz=.42+.4*r.w; a=uA*smoothstep(0.,.15,uP)*.45; }` });
  const grains = puffs(obj, { n: mob ? 50 : 140, seed: 64, ro: 6, mode: 2, col: SAND, em: 0.95, occ: 0.75, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${FUN}
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float h=fract(r.x+uT*(.25+.2*r.w)); float th=r.y*6.283+uT*(4.+2.*r.z)+h*6.; float rad=funR(h)*(1.05+.35*r.z)+.05; vec2 o=funO(h);
  pos=vec3(cos(th)*rad+o.x,h*uHt,sin(th)*rad+o.y); sz=.016+.02*r.w; a=uA*smoothstep(0.,.1,h)*smoothstep(1.,.75,h); }` });
  const rk = rocks(obj, { n: mob ? 6 : 12, seed: 65, ro: 7, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${FUN}
void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float h=fract(r.x+uT*(.18+.15*r.w)); float th=r.y*6.283+uT*(3.+2.*r.z)+h*6.; float rad=funR(h)*(1.1+.3*r.z)+.08; vec2 o=funO(h);
  pos=vec3(cos(th)*rad+o.x,h*uHt,sin(th)*rad+o.y); sz=(.02+.035*r.w*r.w); a=uA*smoothstep(0.,.08,h)*smoothstep(1.,.85,h); }` });
  const all = [hel, dust, grains, rk, ...layers.map((u) => ({ u }))];
  return {
    obj,
    update(t) {
      const p = clamp01(t / D); setT(all, t); PU.uP.value = p; autoNear(obj, opts);
      FU.uHt.value = H * Math.max(0.02, sstep(0, 0.35 / D, p) * (0.85 + 0.15 * sstep(0, 1, p)));
      const out = 1 - sstep(0.8, 1, p); FU.uRw.value = 1 + 0.35 * sstep(0.75, 1, p);
      for (const u of layers) u.uA.value = u.a0 * out * sstep(0, 0.05, p);
      PU.uA.value = out;
      return t < D;
    },
    dispose() { disposeAll(obj); },
  };
}

// ================================================================ 6. 漩渦（2.8 秒）：真空漩渦，周圍空氣與碎屑一圈圈往中心吸、越來越亮，最後塌縮爆開
const DISK_V = /* glsl */`uniform float uT; uniform float uDep; uniform float uNear; varying vec2 vQ; varying float vZ; varying float vZc; varying float vNf;
void main(){ vec3 p=position; float r=length(p.xy); p.z=-uDep*exp(-r*1.8); vQ=position.xy;
  vec4 mv=modelViewMatrix*vec4(p,1.); vZ=mv.z; vNf=uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)):1.; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z; gl_Position=projectionMatrix*mv; }`;
const DISK_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uI; uniform float uSd; uniform float uRmax; varying vec2 vQ; varying float vNf;
float strands(float r,float an,float K,float A,float B,float sd,out float wide){
  float ph=an+K*log(max(r,.04))+uT*(1.3+1.5/(r+.3))+.3*vn(vec3(vQ*1.6+sd,uT*.3));
  float rr=rid(vn(vec3(cos(ph)*A,sin(ph)*A,r*B+sd))); wide=pow(rr,3.5); return pow(rr,10.); }
void main(){ float r=length(vQ)/uRmax*1.7; float an=atan(vQ.y,vQ.x);
  float K=2.1, w, E=0., Oc=0.;
  E+=strands(r,an,K,5.,1.,uSd,w); Oc+=w*.55;
  E+=.9*strands(r,an,K*1.04,9.,1.6,uSd+7.,w); Oc+=w*.4;
  E+=.7*strands(r,an,K*.96,16.,2.3,uSd+13.,w); Oc+=w*.25;
  float arm=.5+.5*cos(2.*(an+K*log(max(r,.04))+uT*1.6)); arm=mix(.4,1.,arm);
  float env=smoothstep(1.7,1.,r)*smoothstep(.1,.42,r);
  float hole=smoothstep(.45,.05,r);                                      // 中心真空：暗
  float k=uA*env*arm*(.8+uI*.6)*vNf;
  float ek=clamp(E*k,0.,1.2);
  vec3 c=mix(WCOL0*.8,vec3(.88,.95,1.),clamp(ek-.8,0.,1.)*.5)*ek*.62+WCOL0*.04*k+WDK*Oc*.35*k;   // V0.1.27 PX2：白絲亮度封頂（森林 L>80 39%）、條紋之間加深青暗底
  float o=clamp(Oc*.45*k+.06*k+hole*.55*uA*vNf,0.,.8);
  gl_FragColor=vec4(c,o); }`;
export function createVortex(opts = {}) {
  const mob = !!opts.mobile, sc = opts.scale ?? 1, D = opts.duration ?? 2.8, TC = D - 0.5;   // TC：塌縮時間
  const obj = new THREE.Group(); obj.scale.setScalar(sc);
  const pl = new THREE.Group(); obj.add(pl); faceTo(pl, opts.normal || (opts.dir ? _v.copy(opts.dir).negate() : null));
  const sw = new THREE.Group(); pl.add(sw);                          // 會塌縮的部分
  const dGeo = new THREE.RingGeometry(0.04, 1.75, mob ? 40 : 56, mob ? 5 : 6);
  const disks = [];
  for (const [z, sd, a, dep, ro] of [[0, 0, 1, 0.9, 3], [0.15, 5.3, 0.6, 0.6, 4]]) {
    const u = { uT: U(0), uA: U(a), uI: U(0), uSd: U(sd), uRmax: U(1.75), uDep: U(dep), uNear: U(0) }; u.a0 = a;
    const m = mesh(dGeo, mat(DISK_V, DISK_F, u, { side: THREE.DoubleSide }), ro, sw); m.position.z = z; disks.push(u);
  }
  const PU = { uP: U(0), uA: U(1) };
  const SPIRAL = /* glsl */`vec3 spi(float r,float th,float zz){ return vec3(cos(th)*r,sin(th)*r,-.9*exp(-r*1.8)+zz*r*.3); }`;
  const inflow = ribbons(sw, { n: mob ? 8 : 14, seg: mob ? 16 : 22, seed: 71, ro: 5, bright: 0.95, occ: 0.5, len: 8, flow: -6, uniforms: PU, col: [0.5, 0.86, 0.82], dk: 1,
    curve: /* glsl */`uniform float uP; uniform float uA; ${SPIRAL}
vec3 curve(float s,float id,float sd,out float w,out float a){
  float ph=fract(uT*(.35+.2*h1(sd*3.))+sd);                        // 一圈圈被吸進去
  float r0=1.9-1.5*ph; float r=r0*(1.-s*.55); float th=sd*6.283+uT*1.5+log(1./max(r,.1))*2.6+s*.3;
  w=(.012*r0+.002)*(1.-s*.3); a=sin(3.1416*s)*sin(3.1416*ph)*uA*1.3; return spi(r,th,h1(sd*7.)*2.-1.); }` });
  const grains = puffs(sw, { n: mob ? 50 : 120, seed: 73, ro: 6, mode: 2, col: SAND, em: 0.95, occ: 0.75, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${SPIRAL}
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.25+.2*r.w)+r.x); float rad=1.9*pow(1.-ph,.8)+.06; float th=r.y*6.283+uT*1.2+log(1./rad)*2.6;
  pos=spi(rad,th,r.z*2.-1.); sz=(.012+.018*r.w)*(.5+.5*rad); a=uA*smoothstep(0.,.15,ph)*smoothstep(1.,.85,ph); }` });
  const rk = rocks(sw, { n: mob ? 8 : 18, seed: 75, ro: 7, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uA; ${SPIRAL}
void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float ph=fract(uT*(.2+.15*r.w)+r.x); float rad=1.95*pow(1.-ph,.7)+.05; float th=r.y*6.283+uT*1.+log(1./rad)*2.6;
  pos=spi(rad,th,r.z*2.-1.); sz=(.015+.03*r.w*r.w)*min(1.,rad*1.5); a=uA*smoothstep(0.,.1,ph)*smoothstep(1.,.9,ph); }` });
  const core = puffs(pl, { n: 1, seed: 77, ro: 9, mode: 1, col: [0.6, 0.8, 0.95], em: 0.9, occ: 0.15, uniforms: { uS: U(0.2), uG: U(0) },
    glsl: /* glsl */`uniform float uS; uniform float uG;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){ pos=vec3(0.,0.,-.6); sz=uS; a=uG; }` });
  const all = [inflow, grains, rk, core, ...disks.map((u) => ({ u }))];
  let boom = null;
  return {
    obj,
    update(t, dt) {
      setT(all, t); const p = clamp01(t / TC); PU.uP.value = p; autoNear(obj, opts);
      const intro = sstep(0, 0.35, t);
      const col = sstep(TC - 0.18, TC, t);                                      // 塌縮
      sw.scale.setScalar(1 - 0.97 * col); sw.rotation.z = -col * 2.5;
      for (const u of disks) { u.uA.value = u.a0 * intro; u.uI.value = p * p; }
      PU.uA.value = intro;
      core.u.uS.value = 0.08 + 0.25 * p * p + 0.6 * col * (1 - sstep(TC, TC + 0.08, t));
      core.u.uG.value = (0.25 + 0.75 * p * p) * intro * (t < TC + 0.05 ? 1 : 0);
      if (t >= TC && !boom) { boom = createExplosion({ mobile: mob, scale: 1.5, duration: D - TC }); pl.add(boom.obj); }
      if (boom) boom.update(t - TC, dt);
      sw.visible = t < TC + 0.02;
      return t < D;
    },
    dispose() { if (boom) boom.dispose(); disposeAll(obj); },
  };
}

// ================================================================ 7. 天降：下擊暴流（從斜上方砸下的壓縮氣流柱＋長拖尾，落地往四周炸開）
const COL_V = /* glsl */`uniform float uT; uniform float uL; uniform float uRw;
varying vec3 vN; varying vec3 vV; varying float vH; varying float vPh; varying float vZ; varying float vZc;
void main(){ float h=position.y+.5; float ph=atan(position.z,position.x);
  float r=uRw*(.75-.4*h)*(1.+.05*sin(ph*4.+h*12.+uT*10.));
  vec3 p=vec3(cos(ph)*r,h*uL,sin(ph)*r);
  vec4 mv=modelViewMatrix*vec4(p,1.); vZ=mv.z; vZc=(modelViewMatrix*vec4(0.,0.,0.,1.)).z;
  vN=normalize(normalMatrix*vec3(cos(ph),0.,sin(ph))); vV=isOrthographic?vec3(0.,0.,1.):normalize(-mv.xyz); vH=h; vPh=ph; gl_Position=projectionMatrix*mv; }`;
const COL_F = /* glsl */`${NZ}
uniform float uT; uniform float uA; uniform float uL; varying vec3 vN; varying vec3 vV; varying float vH; varying float vPh;
void main(){ float h=vH; float a=vPh+h*1.2-uT*2.;
  vec3 g=vec3(cos(a)*3.,sin(a)*3.,h*uL*.6+uT*7.); float rr=rid(vn(g)); float e=pow(rr,10.); float o=pow(rr,3.);
  g=vec3(cos(a)*6.5,sin(a)*6.5,h*uL*1.1+uT*11.+4.); rr=rid(vn(g)); e+=.6*pow(rr,12.); o+=.3*pow(rr,3.);
  float env=smoothstep(0.,.05,h)*pow(1.-h,1.3);
  float edge=min(1./max(abs(dot(normalize(vN),vV)),.2),3.5)*.45;
  float k=uA*env*edge;
  vec3 c=wHot(WCOL,e*.5)*min(e*k,1.)*.85+WCOL*.05*k+WDK*o*.45*k;   // V0.1.27 PX2：氣流柱白紋封頂、暗紋加深
  gl_FragColor=vec4(c,clamp((o*.45+.1)*k,0.,.8)); }`;
export function createMeteor(opts = {}) {
  const mob = !!opts.mobile, sc = opts.scale ?? 1;
  const from = (opts.from || new THREE.Vector3(-1.3, 5.5, 0)).clone(), to = (opts.to || new THREE.Vector3(0, 0, 0)).clone();
  const TF = opts.fallTime ?? 0.55, TL = 0.75;          // 落下時間、落地後炸開時間
  const obj = new THREE.Group(); obj.scale.setScalar(sc);
  const dir = to.clone().sub(from).normalize();
  // 氣流柱：+y＝往後（往天上）
  const colG = new THREE.Group(); obj.add(colG); colG.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().negate());
  const CU = { uT: U(0), uL: U(6), uRw: U(1), uA: U(1) };
  const cGeo = new THREE.CylinderGeometry(1, 1, 1, mob ? 18 : 24, mob ? 6 : 8, true);
  mesh(cGeo, mat(COL_V, COL_F, CU, { side: THREE.BackSide }), 2, colG);
  mesh(cGeo, mat(COL_V, COL_F, CU, { side: THREE.FrontSide }), 6, colG);
  const LU = { uL: CU.uL, uA: CU.uA, uRw: CU.uRw };
  const lines = ribbons(colG, { n: mob ? 10 : 18, seg: mob ? 12 : 14, seed: 81, ro: 4, bright: 0.85, occ: 0.5, hot: 0.3, len: 5, flow: -12, uniforms: LU,
    curve: /* glsl */`uniform float uL; uniform float uA; uniform float uRw;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float h=s*(.55+.45*h1(sd*3.)); float th=sd*6.283+h*2.5-uT*3.; float r=uRw*(.75-.4*h)*(.7+.6*h1(sd*5.));
  w=.022*(1.-h)+.004; a=smoothstep(0.,.04,s)*pow(1.-s,1.2)*uA*1.3; return vec3(cos(th)*r,h*uL,sin(th)*r); }` });
  const head = createOrb({ mobile: true, env: 0 });   // 落下很快，用省三角形的版本
  head.obj.scale.setScalar(1.5); colG.add(head.obj);   // V0.1.27：以前這行被寫進註解裡 → 頭部的壓縮風球從來沒加進場景（柱子看起來空心）
  // 落地：貼地往外擴的扁平颶風環＋往四周噴的氣流＋細沙＋碎屑
  const land = new THREE.Group(); land.position.copy(to); land.visible = false; obj.add(land);
  const ring = hurricane(land, { mob, ro: 3, roF: 9, sd: 3, w: 3, roll: 6, nRib: 40 }); ring.u.uH.value = 1.4; ring.u.uLift.value = 0.9;
  const PU = { uP: U(0), uRR: U(0.3) };
  const spray = ribbons(land, { n: mob ? 16 : 28, seg: mob ? 12 : 16, seed: 83, ro: 5, bright: 0.9, occ: 0.5, hot: 0.4, len: 6, flow: 8, uniforms: PU,
    curve: /* glsl */`uniform float uP; uniform float uRR;
vec3 curve(float s,float id,float sd,out float w,out float a){
  float th=sd*6.283; vec3 d=vec3(cos(th),0.,sin(th)); float L=uRR*(.7+.6*h1(sd*3.));
  float x=.15+s*L*(.6+.4*s); float y=sin(min(s*1.2,1.)*3.1416*.5)*(.2+1.*h1(sd*5.))*(1.-.35*s)*uRR*.6+.03;
  vec3 t=vec3(-d.z,0.,d.x)*sin(s*3.+sd*9.)*.12*s;
  w=.028*(1.-s*.7)+.004; a=smoothstep(0.,.05,s)*pow(1.-s,1.2)*(1.-smoothstep(.5,1.,uP))*1.3; return d*x+t+vec3(0.,y,0.); }` });
  const dust = puffs(land, { n: mob ? 16 : 32, seed: 85, ro: 6, col: SAND, em: 0.5, occ: 0.42, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283; float rad=uRR*(.3+.8*r.z); pos=vec3(cos(th)*rad,.08+.35*r.y*uP,sin(th)*rad);
  sz=(.3+.4*r.w)*(.5+uP); a=smoothstep(0.,.1,uP)*(1.-smoothstep(.45,1.,uP))*.75; }` });
  const grains = puffs(land, { n: mob ? 40 : 100, seed: 86, ro: 7, mode: 2, col: SAND, em: 0.95, occ: 0.75, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void puffP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283; float tt=uP*.75; float rad=tt*(2.+3.*r.z); pos=vec3(cos(th)*rad,max(0.,(1.+2.5*r.y)*tt-4.*tt*tt)+.02,sin(th)*rad);
  sz=.016+.02*r.w; a=(1.-smoothstep(.6,1.,uP)); }` });
  const rk = rocks(land, { n: mob ? 8 : 14, seed: 87, ro: 8, uniforms: PU,
    glsl: /* glsl */`uniform float uP; uniform float uRR;
void rockP(float id,vec4 r,out vec3 pos,out float sz,out float a){
  float th=r.x*6.283; float tt=uP*.75; float rad=tt*(1.5+2.5*r.z); pos=vec3(cos(th)*rad,max(0.,(1.5+3.*r.y)*tt-5.*tt*tt)+.03,sin(th)*rad);
  sz=.02+.035*r.w*r.w; a=1.-smoothstep(.8,1.,uP); }` });
  const all = [lines, ring, spray, dust, grains, rk];
  const pos = new THREE.Vector3(), st = { flying: true, dir: dir.clone(), heat: 1 };
  const fx = { obj, landed: false, impactPos: to.clone(), update: null, dispose: null };
  fx.update = (t, dt) => {
    setT(all, t); CU.uT.value = t; autoNear(obj, opts);
    const f = clamp01(t / TF), e = f * f * (1.6 - 0.6 * f);      // 越落越快
    pos.copy(from).lerp(to, Math.min(1, e));
    colG.position.copy(pos);
    // 落地後：氣流柱縮進地面
    const tl = t - TF;
    if (tl >= 0 && !fx.landed) { fx.landed = true; land.visible = true; if (opts.onLand) opts.onLand(to.clone()); }
    CU.uL.value = 6 * (tl > 0 ? Math.max(0, 1 - tl / 0.22) : sstep(0, 0.12, t)) + 0.001;
    CU.uA.value = tl > 0 ? 1 - sstep(0, 0.22, tl) : 1;
    head.obj.visible = tl < 0.06; head.update(t, dt, st);
    if (fx.landed) {
      const p = clamp01(tl / TL), ee = 1 - Math.pow(1 - p, 3); PU.uP.value = p; PU.uRR.value = 0.3 + 2.3 * ee;
      ring.u.uR.value = 0.3 + 2.1 * ee; ring.u.ur.value = 0.12 + 0.2 * ee; ring.u.uA.value = sstep(0, 0.05, p) * (1 - sstep(0.45, 1, p));
    }
    return t < TF + TL;
  };
  fx.dispose = () => { head.dispose(); disposeAll(obj); };
  return fx;
}

// 測試用：其他項目之後補上
export const WIND_SHARED = { NZ, mat, mesh, halves, ribbons, rocks, puffs, U, rng, sstep, clamp01, ORB_V, ORB_F, RING_F, SURF_V, HALF_F, HALF_T };
