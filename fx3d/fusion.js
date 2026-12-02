import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import * as FIRE from './fire.js';
import * as ICE from './ice.js';
import * as THUNDER from './thunder.js';
import * as WIND from './wind.js';
import * as EARTH from './earth.js';
// 雙元素融合爆發（8 種）＋二合一元素物件。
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

// 中點位移 3D 鋸齒折線
function jag(rc, rf, a, b, levels, rough, fine = 2, flat = false, fall = 0.56) {
  let P = [a[0], a[1], a[2], b[0], b[1], b[2]], r = rough;
  for (let L = 0; L < levels; L++) {
    const rng = L >= levels - fine ? rf : rc, Q = [], n = P.length / 3;
    for (let i = 0; i < n - 1; i++) {
      const x0 = P[i * 3], y0 = P[i * 3 + 1], z0 = P[i * 3 + 2], x1 = P[i * 3 + 3], y1 = P[i * 3 + 4], z1 = P[i * 3 + 5];
      let dx = x1 - x0, dy = y1 - y0, dz = z1 - z0; const len = Math.hypot(dx, dy, dz) || 1e-6; dx /= len; dy /= len; dz /= len;
      let rx = rng() * 2 - 1, ry = flat ? 0 : rng() * 2 - 1, rz = rng() * 2 - 1; if (flat) rng();
      const d = rx * dx + ry * dy + rz * dz; rx -= d * dx; ry -= d * dy; rz -= d * dz;
      const s = len * r; Q.push(x0, y0, z0, (x0 + x1) / 2 + rx * s, (y0 + y1) / 2 + ry * s, (z0 + z1) / 2 + rz * s);
    }
    Q.push(P[P.length - 3], P[P.length - 2], P[P.length - 1]); P = Q; r *= fall;
  }
  return P;
}
// 會分岔的閃電。o: lv ro fi w0 w1 b0 b1 br sp bl grow
function strike(rib, rc, rf, a, b, o, depth) {
  const P = jag(rc, rf, a, b, o.lv, o.ro, o.fi ?? 2, o.flat, o.fa ?? 0.56);
  const n = P.length / 3; const g = o.grow ?? 1; const cut = g >= 1 ? n : Math.floor((n - 1) * g) + 1;
  if (cut >= 2) { const f = (cut - 1) / (n - 1); rib.line(cut < n ? P.slice(0, cut * 3) : P, o.w0, lerp(o.w0, o.w1, f), o.b0, lerp(o.b0, o.b1, f)); }
  if (depth > 0 && o.br > 0) {
    const d = norm([b[0] - a[0], b[1] - a[1], b[2] - a[2]]), L = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
    for (let k = 0; k < o.br; k++) {
      const f = 0.12 + 0.68 * rc(), i = Math.floor(f * (n - 1)); const r = unit(rc);
      const bd = norm([d[0] + r[0] * o.sp, d[1] + r[1] * o.sp, d[2] + r[2] * o.sp]); const bl = L * o.bl * (0.5 + 0.7 * rc());
      const s = [P[i * 3], P[i * 3 + 1], P[i * 3 + 2]]; const e = [s[0] + bd[0] * bl, s[1] + bd[1] * bl, s[2] + bd[2] * bl];
      const u = i / (n - 1);
      strike(rib, rc, rf, s, e, { ...o, lv: Math.max(2, o.lv - 1), ro: Math.max(o.ro, 0.28), fa: 0.6, w0: lerp(o.w0, o.w1, u) * 0.62, w1: o.w1 * 0.5, b0: lerp(o.b0, o.b1, u) * 0.85, b1: o.b1 * 0.4, br: Math.max(1, o.br - 1), grow: g >= 1 ? 1 : clamp((g - f) / Math.max(0.05, 1 - f) * 1.3, 0, 1) }, depth - 1);
    }
  }
  return P;
}

// ---------------- 共用：材質 ----------------
const PM = { transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
const NOISE = `float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
 return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
float h21(vec2 p){ p=fract(p*vec2(123.34,456.21)); p+=dot(p,p+45.32); return fract(p.x*p.y); }
float n2(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f); return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y); }`;

// 帶狀閃電／火花（3D 路徑，寬度朝鏡頭展開）
const RIB_VS = `attribute vec3 tang; attribute vec4 aw; uniform float uVH; varying float vS; varying float vB; varying float vK;
void main(){ vec4 mv=modelViewMatrix*vec4(position,1.); vec3 tv=(modelViewMatrix*vec4(tang,0.)).xyz;
 vec3 e=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):normalize(-mv.xyz); vec3 sd=cross(tv,e); float l=length(sd);
 sd = l>1e-7 ? sd/l : vec3(1.,0.,0.); float sc=length(modelViewMatrix[0].xyz);
 vec4 c0=projectionMatrix*mv; float px=2.*c0.w/(projectionMatrix[1][1]*uVH);
 float hw=aw.y*sc*1.6, hm=max(hw,px*3.);   // 閃電加粗（使用者：電要粗一點）
 mv.xyz+=sd*aw.x*hm; gl_Position=projectionMatrix*mv; vS=aw.x; vK=hw/hm; vB=aw.z*mix(.6,1.,vK); }`;
const RIB_FS = `uniform vec3 uCore; uniform vec3 uHalo; uniform float uCoreW; uniform float uHaloA; varying float vS; varying float vB; varying float vK;
// 橫切面漸層：中心白熱 → 中段亮色 → 邊緣飽和的元素色（紫／橘），一眼看得出「中間白、邊邊有顏色」
void main(){ float d=abs(vS); float cw=mix(.85,max(uCoreW,.5),smoothstep(.25,1.,vK)); float core=uCoreW>0.?smoothstep(cw,cw*.55,d):0.;
 float mid=smoothstep(1.,.3,d), h=pow(max(1.-d*d,0.),1.5);
 float b=clamp(vB,0.,4.); vec3 c=(uHalo*(h*.75+mid*.55)+mix(uHalo,uCore,.5)*mid*core*.4+uCore*core*1.1)*b;
 float a=clamp((core+(h*.6+mid*.5)*uHaloA*1.5)*min(b,1.2),0.,1.);
 gl_FragColor=vec4(c,a); }`;
class Ribbons {
  constructor(maxV, o = {}) {
    this.maxV = maxV; const g = this.geo = new THREE.BufferGeometry();
    this.pos = new Float32Array(maxV * 3); this.tan = new Float32Array(maxV * 3); this.aw = new Float32Array(maxV * 4); this.idx = new Uint16Array(maxV * 3);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(D)); g.setAttribute('tang', new THREE.BufferAttribute(this.tan, 3).setUsage(D));
    g.setAttribute('aw', new THREE.BufferAttribute(this.aw, 4).setUsage(D)); g.setIndex(new THREE.BufferAttribute(this.idx, 1).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uCore: { value: new THREE.Color(o.core ?? 0xfbf6ff) }, uHalo: { value: new THREE.Color(o.halo ?? 0x9a5cff) }, uCoreW: { value: o.coreW ?? 0.3 }, uHaloA: { value: o.haloA ?? 0.55 }, uVH: VH }, vertexShader: RIB_VS, fragmentShader: RIB_FS, ...PM, depthTest: o.depthTest ?? false, side: THREE.DoubleSide });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = o.order ?? 3; this.n = 0; this.ni = 0;
  }
  begin() { this.n = 0; this.ni = 0; }
  line(P, w0, w1, b0, b1) {
    const np = P.length / 3; if (np < 2 || this.n + np * 2 > this.maxV) return;
    const { pos, tan, aw, idx } = this; let v = this.n;
    for (let i = 0; i < np; i++) {
      const u = i / (np - 1), a = Math.max(0, i - 1), c = Math.min(np - 1, i + 1);
      const tx = P[c * 3] - P[a * 3], ty = P[c * 3 + 1] - P[a * 3 + 1], tz = P[c * 3 + 2] - P[a * 3 + 2], w = lerp(w0, w1, u), b = lerp(b0, b1, u);
      for (let s = 0; s < 2; s++) {
        pos[v * 3] = P[i * 3]; pos[v * 3 + 1] = P[i * 3 + 1]; pos[v * 3 + 2] = P[i * 3 + 2]; tan[v * 3] = tx; tan[v * 3 + 1] = ty; tan[v * 3 + 2] = tz;
        aw[v * 4] = s ? 1 : -1; aw[v * 4 + 1] = w; aw[v * 4 + 2] = b; aw[v * 4 + 3] = u; v++;
      }
      if (i < np - 1) { const o = v - 2; idx.set([o, o + 1, o + 2, o + 2, o + 1, o + 3], this.ni); this.ni += 6; }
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
      if (i < np - 1) { const o = v - 2; idx.set([o, o + 1, o + 2, o + 2, o + 1, o + 3], this.ni); this.ni += 6; }
    }
    this.n = v;
  }
  spark(x, y, z, vx, vy, vz, len, w, b) { this.line([x, y, z, x - vx * len, y - vy * len, z - vz * len], w, w * 0.5, b, b * 0.2); }
  end() {
    this.geo.setDrawRange(0, this.ni);
    for (const k of ['position', 'tang', 'aw']) this.geo.attributes[k].needsUpdate = true; this.geo.index.needsUpdate = true;
  }
}

// 光暈點（billboard）
const GL_VS = `attribute vec3 iPos; attribute vec4 iCol; attribute vec2 iSK; varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ vec4 mv=modelViewMatrix*vec4(iPos,1.); float sc=length(modelViewMatrix[0].xyz); mv.xy+=position.xy*iSK.x*sc;
 gl_Position=projectionMatrix*mv; vUv=position.xy; vC=iCol; vK=iSK.y; }`;
const GL_FS = `uniform vec3 uHot; varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ float r2=dot(vUv,vUv); if(r2>1.) discard; float g=(exp(-r2*3.2)-.0408)/.9592; g=g*(.35+.65*g);
 float k=exp(-r2*26.)*vK; vec3 c=vC.rgb*g+uHot*k; float a=clamp(g*vC.a+k*.9,0.,1.); gl_FragColor=vec4(c,a); }`;
class Glows {
  constructor(max, o = {}) {
    const g = this.geo = new THREE.InstancedBufferGeometry(); const q = new THREE.PlaneGeometry(2, 2);
    g.index = q.index; g.setAttribute('position', q.attributes.position);
    this.p = new Float32Array(max * 3); this.c = new Float32Array(max * 4); this.s = new Float32Array(max * 2); this.max = max;
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iCol', new THREE.InstancedBufferAttribute(this.c, 4).setUsage(D)); g.setAttribute('iSK', new THREE.InstancedBufferAttribute(this.s, 2).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uHot: { value: new THREE.Color(o.hot ?? 0xfffaf2) } }, vertexShader: GL_VS, fragmentShader: GL_FS, ...PM, depthTest: false });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = o.order ?? 4; this.n = 0;
  }
  begin() { this.n = 0; }
  add(x, y, z, size, r, g, b, a, core = 0) {
    if (this.n >= this.max || size <= 0 || a <= 0.002 && core <= 0.002) return; const i = this.n++;
    this.p[i * 3] = x; this.p[i * 3 + 1] = y; this.p[i * 3 + 2] = z; this.c[i * 4] = r; this.c[i * 4 + 1] = g; this.c[i * 4 + 2] = b; this.c[i * 4 + 3] = a; this.s[i * 2] = size; this.s[i * 2 + 1] = core;
  }
  end() { this.geo.instanceCount = this.n; for (const k of ['iPos', 'iCol', 'iSK']) this.geo.attributes[k].needsUpdate = true; }
}

// 體積雲團（蒸氣、塵土、煙）：3D 空間裡的一團團軟雲，每團程序雜訊邊緣＋假體積打光（光從世界上方來，任何角度都對），
// 依鏡頭距離由遠到近排序（premultiplied 疊加），亮背景上靠陰影面與不透明度看得清楚。
const PF_VS = `attribute vec3 iPos; attribute vec4 iCol; attribute vec4 iEm; attribute vec4 iS; uniform vec3 uLight;
varying vec2 vUv; varying vec4 vC; varying vec4 vE; varying vec4 vS; varying vec3 vL;
void main(){ vec4 mv=modelViewMatrix*vec4(iPos,1.); float sc=length(modelViewMatrix[0].xyz);
 float c=cos(iS.z), s=sin(iS.z); mv.xy+=mat2(c,s,-s,c)*position.xy*iS.x*sc; gl_Position=projectionMatrix*mv;
 vUv=position.xy; vC=iCol; vE=iEm; vS=iS; vec3 l=normalize((viewMatrix*vec4(uLight,0.)).xyz); l.xy=mat2(c,-s,s,c)*l.xy; vL=l; }`;
const PF_FS = `uniform float uOct; uniform float uT; uniform vec3 uShade; uniform float uSoft; varying vec2 vUv; varying vec4 vC; varying vec4 vE; varying vec4 vS; varying vec3 vL; ${NOISE}
void main(){ vec2 u=vUv; float r=length(u); if(r>1.) discard;
 vec2 q=u*1.25+vS.y*17.3; float n=0.,a=.5,tot=0.;
 for(int i=0;i<4;i++){ if(float(i)>=uOct) break; n+=a*n2(q+vec2(uT*.12*float(i+1),-uT*.07)); tot+=a; q=q*2.07+vec2(3.1,1.7); a*=.52; } n/=tot;
 float rr=r+(n-.5)*1.1*vS.w;
 float d=smoothstep(1.,uSoft,rr)*smoothstep(1.,.72,r);
 vec2 qq=u*2.6+vS.y*5.+vec2(0.,-uT*.1); float c0=n2(qq), cx=n2(qq+vec2(.2,0.)), cy=n2(qq+vec2(0.,.2));
 vec2 g=vec2(cx-c0,cy-c0)*5.;
 vec3 N=normalize(vec3(u*1.1-g*.45, sqrt(max(0.,1.-r*r))+.1));
 float L=clamp(dot(N,vL)*.72+.36,0.,1.);
 float dens=d*(.55+.75*n);
 vec3 col=vC.rgb*mix(uShade,vec3(1.),L)*(.92+.16*n);
 float al=clamp(dens,0.,1.)*vC.a;
 vec3 em=vE.rgb*vE.a*d*(.4+.9*n);
 gl_FragColor=vec4(col*al+em*vC.a*(1.-.5*d), al); }`;
class Puffs {
  constructor(max, o = {}) {
    const g = this.geo = new THREE.InstancedBufferGeometry(); const q = new THREE.PlaneGeometry(2, 2);
    g.index = q.index; g.setAttribute('position', q.attributes.position); this.max = max;
    this.buf = new Float32Array(max * 16); this.ord = new Uint16Array(max); this.dk = new Float32Array(max);
    this.p = new Float32Array(max * 3); this.c = new Float32Array(max * 4); this.e = new Float32Array(max * 4); this.s = new Float32Array(max * 4);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iCol', new THREE.InstancedBufferAttribute(this.c, 4).setUsage(D));
    g.setAttribute('iEm', new THREE.InstancedBufferAttribute(this.e, 4).setUsage(D)); g.setAttribute('iS', new THREE.InstancedBufferAttribute(this.s, 4).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uOct: { value: o.oct ?? 3 }, uT: { value: 0 }, uShade: { value: new THREE.Vector3(...(o.shade ?? [0.6, 0.64, 0.72])) }, uSoft: { value: o.soft ?? 0.3 }, uLight: { value: new THREE.Vector3(0.35, 1, 0.25).normalize() } }, vertexShader: PF_VS, fragmentShader: PF_FS, ...PM, depthTest: false });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = o.order ?? 2; this.n = 0;
  }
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
    for (let i = 0; i < n; i++) { ord[i] = i; const o = i * 16; dk[i] = (B[o] - cx) ** 2 + (B[o + 1] - cy) ** 2 + (B[o + 2] - cz) ** 2; }
    const idx = Array.from(ord.subarray(0, n)).sort((a, b) => dk[b] - dk[a]);
    for (let j = 0; j < n; j++) {
      const o = idx[j] * 16;
      this.p[j * 3] = B[o]; this.p[j * 3 + 1] = B[o + 1]; this.p[j * 3 + 2] = B[o + 2];
      this.c[j * 4] = B[o + 3]; this.c[j * 4 + 1] = B[o + 4]; this.c[j * 4 + 2] = B[o + 5]; this.c[j * 4 + 3] = B[o + 6];
      this.e[j * 4] = B[o + 7]; this.e[j * 4 + 1] = B[o + 8]; this.e[j * 4 + 2] = B[o + 9]; this.e[j * 4 + 3] = B[o + 10];
      this.s[j * 4] = B[o + 11]; this.s[j * 4 + 1] = B[o + 12]; this.s[j * 4 + 2] = B[o + 13]; this.s[j * 4 + 3] = B[o + 14];
    }
    this.geo.instanceCount = n; for (const k of ['iPos', 'iCol', 'iEm', 'iS']) this.geo.attributes[k].needsUpdate = true;
  }
}
const _m4 = new THREE.Matrix4(), _v1 = new THREE.Vector3(), _v2 = new THREE.Vector3(), _q1 = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _s1 = new THREE.Vector3(), _e1 = new THREE.Euler();

// 實體（instanced 網格）：岩石／熔岩塊、冰晶、水珠。世界座標上方打光＋天空/地面半球光，面法線用導數（有稜有角）。
// 每個實例：iA = 顏色 rgb＋不透明度；iB = 熱度（熔岩發光）、種子、霜白、閃電照亮
const SD_VS = `attribute vec4 iA; attribute vec4 iB; varying vec3 vW; varying vec3 vO; varying vec4 vA; varying vec4 vB; varying vec3 vNw;
void main(){ mat4 m=modelMatrix*instanceMatrix; vec4 w=m*vec4(position,1.); vW=w.xyz; vO=position; vNw=normalize(mat3(m)*normal); vA=iA; vB=iB; gl_Position=projectionMatrix*viewMatrix*w; }`;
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
  constructor(geo, max, kind, o = {}) {
    const g = this.geo = geo.clone(); this.max = max;
    this.a = new Float32Array(max * 4); this.b = new Float32Array(max * 4);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iA', new THREE.InstancedBufferAttribute(this.a, 4).setUsage(D)); g.setAttribute('iB', new THREE.InstancedBufferAttribute(this.b, 4).setUsage(D));
    this.mat = new THREE.ShaderMaterial({
      uniforms: { uKind: { value: kind }, uCrF: { value: o.crf ?? 1 }, uSmooth: { value: o.smooth ? 1 : 0 }, uHotA: { value: new THREE.Color(o.hotA ?? 0xe0300a) }, uHotB: { value: new THREE.Color(o.hotB ?? 0xffd070) }, uFlash: { value: new THREE.Color(o.flash ?? 0x9a70ff) } },
      vertexShader: SD_VS, fragmentShader: SD_FS, ...PM, depthTest: true, depthWrite: kind < 0.5, side: kind > 0.5 && kind < 1.5 ? THREE.DoubleSide : THREE.FrontSide
    });
    this.mesh = new THREE.InstancedMesh(g, this.mat, max); this.mesh.frustumCulled = false; this.mesh.renderOrder = o.order ?? 3; this.mesh.count = 0; this.n = 0;
    this.mesh.instanceMatrix.setUsage(D);
  }
  begin() { this.n = 0; }
  // q: THREE.Quaternion；sx,sy,sz 縮放
  add(x, y, z, q, sx, sy, sz, r, g, b, a, heat = 0, seed = 0, frost = 0, flash = 0) {
    if (this.n >= this.max || a <= 0.003 || sx <= 0) return; const i = this.n++;
    _m4.compose(_v1.set(x, y, z), q, _s1.set(sx, sy, sz)); this.mesh.setMatrixAt(i, _m4);
    this.a[i * 4] = r; this.a[i * 4 + 1] = g; this.a[i * 4 + 2] = b; this.a[i * 4 + 3] = a; this.b[i * 4] = heat; this.b[i * 4 + 1] = seed % 31; this.b[i * 4 + 2] = frost; this.b[i * 4 + 3] = flash;
  }
  end() { this.mesh.count = this.n; this.mesh.instanceMatrix.needsUpdate = true; this.geo.attributes.iA.needsUpdate = true; this.geo.attributes.iB.needsUpdate = true; }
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
  return _G;
}

function disposeAll(o) { o.traverse(m => { if (m.geometry) m.geometry.dispose(); if (m.material) m.material.dispose(); }); }
function api(obj, update, extra) { return { obj, update, dispose() { obj.removeFromParent(); disposeAll(obj); if (extra) extra(); } }; }
const _q = new THREE.Quaternion(), _v = new THREE.Vector3();
function localDir(obj, d) { obj.updateWorldMatrix(true, false); obj.getWorldQuaternion(_q).invert(); return _v.copy(d).applyQuaternion(_q).normalize(); }

// ================== 1. 蒸氣爆炸（冰＋火，2.8 秒） ==================
export function createSteamBurst(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 11, DUR = 2.8;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const G = GEO();
  const back = new Glows(6, { order: 0 }); obj.add(back.mesh);
  const pf = new Puffs(mob ? 48 : 110, { order: 2, oct: mob ? 2 : 3, shade: [0.5, 0.56, 0.66], soft: 0.25 }); obj.add(pf.mesh);
  const cores = new Puffs(mob ? 8 : 16, { order: 3, oct: mob ? 2 : 3, shade: [0.5, 0.5, 0.5], soft: 0.2 }); obj.add(cores.mesh);
  const drops = new Solids(mob ? G.dropLo : G.drop, mob ? 22 : 46, 2, { order: 3 }); obj.add(drops.mesh);
  const chips = new Solids(G.shard, mob ? 8 : 18, 1, { order: 3 }); obj.add(chips.mesh);
  const sp = new Ribbons(mob ? 500 : 1100, { order: 4, core: 0xfff0c0, halo: 0xff6a12, coreW: 0.4, haloA: 0.6 }); obj.add(sp.mesh);
  const gl = new Glows(12, { order: 5 }); obj.add(gl.mesh);
  const q = new THREE.Quaternion();
  const NB = mob ? 30 : 72, NC = mob ? 14 : 34;
  function update(t) {
    pf.begin(t); cores.begin(t); drops.begin(); chips.begin(); sp.begin(); gl.begin(); back.begin();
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
      const size = (0.11 + 0.3 * easeOut(tt / 0.9, 2) + 0.12 * e) * (0.6 + 0.65 * rs());
      const a = sstep(0, 0.05, tt) * (1 - sstep(0.4, 1, e)) * (0.78 + 0.2 * rs());
      // 一開始內層帶冰火的顏色（自發光），很快變成乾淨的白蒸氣
      const hot = i % 3 === 0, cold = i % 3 === 1, tint = Math.exp(-tt * 2.6) * (1 - lay * 0.5);
      const er = hot ? 1 : 0.35, eg = hot ? 0.38 : 0.78, eb = hot ? 0.08 : 1;
      pf.add(x, y, z, size, 0.96, 0.975, 1, a, er, eg, eb, (hot || cold) ? 2.4 * tint : 0, i * 7 + 3, 1);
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
      pf.add(x, y, z, size, 0.97, 0.98, 1, sstep(0, 0.15, e) * (1 - sstep(0.45, 1, e)) * 0.6 * fade, 0, 0, 0, 0, j * 13 + 5, 1.1);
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
    for (let i = 0; i < (mob ? 14 : 34); i++) {
      const rs = RNG(seed, 800 + i); const d = unit(rs); const v = 1.8 + 2.4 * rs(), tt = t - 0.03 * rs(); if (tt <= 0) continue; const life = 0.5 + 0.7 * rs(); if (tt > life) continue;
      const k = 1.6, s = (1 - Math.exp(-k * tt)) / k * v, ve = Math.exp(-k * tt);
      const x = d[0] * s, y = d[1] * s - 0.8 * tt * tt, z = d[2] * s, b = (1 - tt / life) * (1.2 + 0.6 * rs());
      sp.spark(x, y, z, d[0] * ve, d[1] * ve - 1.6 * tt, d[2] * ve, 0.09, 0.012, b);
    }
    pf.end(); cores.end(); drops.end(); chips.end(); sp.end(); gl.end(); back.end();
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
// 中間一團大鬼火＋幾團小鬼火繞著它飄（紫、藍的火舌，白熱的火心，尾巴拖在後面），鬼火之間不時有電弧跳；
// 越燒越旺 → 全部被吸回中心 → 炸開成一圈往外竄的火舌、放射閃電與火星。不畫實心球，全部是火舌和電弧。
export function createPlasmaBurst(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 23, DUR = 2.4, TC = 1.7, TD = 1.95;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const back = new Glows(16, { order: 0 }); obj.add(back.mesh);
  const ribP = new Ribbons(mob ? 3600 : 7000, { order: 3, core: 0xfbf4ff, halo: 0x8a3cff, haloA: 0.6 }); obj.add(ribP.mesh);   // 紫
  const ribB = new Ribbons(mob ? 3000 : 6000, { order: 3, core: 0xf2fbff, halo: 0x2a7cff, haloA: 0.6 }); obj.add(ribB.mesh);   // 藍
  const ribO = new Ribbons(mob ? 1600 : 3200, { order: 3, core: 0xfff2d0, halo: 0xff5a08 }); obj.add(ribO.mesh);               // 橘（火心、火星）
  const gl = new Glows(24, { order: 4 }); obj.add(gl.mesh);
  const NW = mob ? 4 : 6, NT = mob ? 5 : 7, NP = mob ? 7 : 9, W = new Array(NP), B = new Array(NP);
  // 一團鬼火：從 (cx,cy,cz) 往上竄的幾條火舌（底部寬、尖端細，左右搖），lean＝被風吹歪的方向（拖尾）
  function wisp(cx, cy, cz, s, t, id, lx, ly, lz, bri) {
    for (let j = 0; j < NT; j++) {
      const hA = H(seed, id, j, 1), hB = H(seed, id, j, 2), a = hA * 6.2832 + t * 1.6, br = 0.17 * s * (j ? 1 : 0), bx = Math.cos(a) * br, bz = Math.sin(a) * br;
      const P0 = 0.3 + 0.25 * hB, ph = (t / P0 + hA) % 1, len = s * (0.9 + 1.0 * hB) * (0.75 + 0.35 * Math.sin(ph * Math.PI)) * (j ? 1 : 1.3), P = [];
      for (let i = 0; i < NP; i++) {
        const u = i / (NP - 1), sw = Math.sin(t * (6 + 3 * hA) + j * 2.1 + u * 4.5) * 0.2 * s * u, sw2 = Math.cos(t * (5 + 2 * hB) + j * 1.3 + u * 3.7) * 0.16 * s * u;
        P.push(cx + bx * (1 - u * 0.6) + sw + lx * u * u * s, cy - 0.12 * s + u * len + ly * u * u * s, cz + bz * (1 - u * 0.6) + sw2 + lz * u * u * s);
        W[i] = s * (j ? 0.17 : 0.22) * Math.pow(1 - u, 1.0) * (0.7 + 0.6 * Math.sin(u * 3.14)) + 0.004; B[i] = bri * (1.7 - 1.2 * u) * (0.75 + 0.25 * Math.sin(t * 23 + j * 3 + id));
      }
      ((j + id) % 2 ? ribP : ribB).curve(P, W, B);   // 鬼火：只用紫和藍（橘色留給火星）
    }
    gl.add(cx, cy, cz, 0.42 * s, 0.75 * bri, 0.6 * bri, 1 * bri, 0.45, 1.1 * bri); back.add(cx, cy + 0.3 * s, cz, 1.3 * s, 0.3 * bri, 0.2 * bri, 0.8 * bri, 0.2, 0);   // 火心＋外圍的幽光
  }
  function update(t) {
    ribP.begin(); ribB.begin(); ribO.begin(); gl.begin(); back.begin();
    const g = sstep(0.05, TC, t), col = t < TC ? 0 : clamp((t - TC) / (TD - TC), 0, 1), cs = lerp(1, 0.1, col * col);
    if (t < TD) {
      const pu = 0.85 + 0.15 * Math.sin(t * 29) * Math.sin(t * 17), grow = sstep(0, 0.3, t);
      // 中間的大鬼火
      wisp(0, 0.05 * Math.sin(t * 3), 0, (0.6 + 0.6 * g) * grow * (1 + 0.4 * col), t, 0, 0.04 * Math.sin(t * 2.3), 0, 0.04 * Math.cos(t * 1.9), (1 + col) * pu);
      // 繞著飄的小鬼火（各自的軌道高低不同，尾巴往後拖）
      const pos = [];
      for (let k = 0; k < NW; k++) {
        const app = sstep(0.15 + k * 0.12, 0.45 + k * 0.12, t); if (app <= 0) { pos.push(null); continue; }
        const sg = k % 2 ? -1 : 1, an = k / NW * 6.2832 + sg * (t * (1.6 + 0.25 * k) + 1.4 * t * t), Ro = (0.7 + 0.15 * (k % 3) + 0.4 * g) * cs;
        const x = Math.cos(an) * Ro, z = Math.sin(an) * Ro, y = (0.2 * Math.sin(t * 2.4 + k * 1.7) + 0.12 * (k % 2 ? 1 : -1)) * cs;
        const lx = Math.sin(an) * sg * 0.55, lz = -Math.cos(an) * sg * 0.55;   // 尾巴往運動的反方向歪
        wisp(x, y, z, (0.34 + 0.2 * g) * app * (1 - 0.5 * col), t, k + 1, lx, 0.1, lz, 0.95 * pu); pos.push([x, y, z]);
      }
      // 鬼火之間、鬼火和中心之間跳的電弧
      const NA = Math.round((mob ? 2 : 3) + (mob ? 2 : 5) * g + 4 * col);
      for (let i = 0; i < NA; i++) {
        const kk = Math.floor(t * 11 + i * 0.41), ph = (t * 11 + i * 0.41) % 1; if (ph > 0.65) continue; const f = 1 - ph / 0.65;
        const rc = RNG(seed, i, kk), rf = RNG(seed, i, kk, Math.floor(t * 45)), a = pos[Math.floor(rc() * NW)], b2 = rc() < 0.5 ? [0, 0.15, 0] : pos[Math.floor(rc() * NW)];
        if (!a || !b2 || a === b2) continue;
        strike(i % 2 ? ribP : ribB, rc, rf, a, b2, { lv: mob ? 4 : 5, ro: 0.3, w0: 0.036, w1: 0.016, b0: 1.8 * f, b1: 1.0 * f, br: 1, sp: 1.2, bl: 0.4 }, 1);
      }
      // 往上飄散的火星（塌縮時改成被吸回中心）
      for (let i = 0; i < (mob ? 10 : 22); i++) {
        const P0 = 0.5 + 0.4 * H(seed, i, 7), ph0 = t / P0 + H(seed, i, 8), kk = Math.floor(ph0), ph = ph0 - kk, rs = RNG(seed, i, kk, 9);
        const a = rs() * 6.2832, r0 = (0.15 + 0.75 * rs()) * (0.6 + 0.5 * g), rr = col > 0 ? r0 * (1 - col) : r0, y = col > 0 ? (0.6 * rs() - 0.1) * (1 - col) : -0.1 + ph * (0.7 + 0.6 * rs());
        (i % 3 === 0 ? ribO : i % 3 === 1 ? ribP : ribB).spark(Math.cos(a) * rr, y, Math.sin(a) * rr, 0.25 * Math.sin(t * 5 + i), col > 0 ? -1 : 1, 0.25 * Math.cos(t * 4 + i), 0.09, 0.012, (1 - ph) * 1.3 * grow);
      }
      const bk = 0.2 * pu; back.add(0, 0.15, 0, (1.5 + 1.3 * g) * cs + 0.4, 0.4 * bk, 0.3 * bk, 1 * bk, bk, 0);
    }
    // 爆開：一圈往外竄的大火舌（先急速伸長再燒完）、放射閃電、火星、一瞬間的白光
    const td = t - TD;
    if (td >= 0) {
      const e = clamp(td / (DUR - TD), 0, 1), fall = Math.pow(1 - e, 1.3), NF = mob ? 12 : 20;
      for (let j = 0; j < NF; j++) {
        const rs = RNG(seed, 400 + j), d = unit(rs), sd = unit(rs), L = (0.9 + 0.8 * rs()) * (0.25 + 0.75 * easeOut(e, 3)), P = [], hA = rs();
        for (let i = 0; i < NP; i++) {
          const u = i / (NP - 1), r = L * (0.1 + 0.9 * u), sw = Math.sin(t * 9 + j * 2.1 + u * 5) * 0.12 * u * L;
          P.push(d[0] * r + sd[0] * sw, d[1] * r + sd[1] * sw + 0.25 * u * u * e, d[2] * r + sd[2] * sw);
          W[i] = (0.1 + 0.16 * hA) * Math.pow(1 - u, 0.9) * (0.4 + 0.6 * fall) + 0.004; B[i] = 2.2 * fall * (1 - 0.6 * u);
        }
        (j % 5 === 0 ? ribO : j % 2 ? ribP : ribB).curve(P, W, B);
      }
      burstBolts(ribP, seed + 1, td, { n: mob ? 8 : 12, len: 1.7, w: 0.06, dur: DUR - TD, mob });
      burstBolts(ribB, seed + 2, td, { n: mob ? 5 : 8, len: 1.35, w: 0.05, dur: DUR - TD, mob });
      sparkBurst(ribO, seed + 3, td, { n: mob ? 30 : 70, v: 3.6, life: 0.45, len: 0.12, w: 0.013, g: 0.6 });
      const f = Math.exp(-td * 11);
      gl.add(0, 0, 0, 1.0 * (0.5 + 0.5 * f), 0.85 * f, 0.8 * f, f, 0.6 * f, 2 * f);
      const bk = 0.28 * (1 - e); back.add(0, 0, 0, 3.2, 0.4 * bk, 0.3 * bk, 0.95 * bk, bk, 0);
    }
    ribP.end(); ribB.end(); ribO.end(); gl.end(); back.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 3. 冰晶雷暴（冰＋雷，3 秒） ==================
// 六顆冰晶在 XY 平面圍成一圈（尖端朝外）繞 z 軸轉，閃電在冰晶之間依序跳；2.25 秒全部碎裂放電
export function createIceStorm(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 31, DUR = 3.0, TS = 2.25, RR = 0.72, N = 6;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const back = new Glows(4, { order: 0 }); obj.add(back.mesh);
  const mist = new Puffs(mob ? 10 : 22, { order: 1, oct: 2, shade: [0.55, 0.62, 0.75], soft: 0.15 }); obj.add(mist.mesh);
  const cry = new Solids(G.crystal, N, 1, { order: 2, flash: 0xb8a8ff }); obj.add(cry.mesh);
  const shards = new Solids(G.shard, mob ? 36 : 60, 1, { order: 2, flash: 0xb8a8ff }); obj.add(shards.mesh);
  const rib = new Ribbons(mob ? 3000 : 7000, { order: 3, core: 0xf6f2ff, halo: 0x8a6cff }); obj.add(rib.mesh);
  const gl = new Glows(24, { order: 4 }); obj.add(gl.mesh);
  const q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), Y = new THREE.Vector3(0, 1, 0);
  const pos = [];
  const spin = t => 0.5 * t + 0.55 * t * t;
  function update(t) {
    mist.begin(t); cry.begin(); shards.begin(); rib.begin(); gl.begin(); back.begin();
    const ang0 = spin(Math.min(t, TS)); pos.length = 0;
    const charge = sstep(0.4, 1.6, t);
    const step = 0.11, ks = Math.floor(Math.max(0, t - 0.45) / step), hitPh = (Math.max(0, t - 0.45) % step) / step;
    for (let i = 0; i < N; i++) {
      const a = ang0 + i / N * 6.2832, rs = RNG(seed, i);
      const app = sstep(i * 0.06, i * 0.06 + 0.35, t), pop = app * (1 + 0.15 * Math.sin(app * 3.14));
      const r = RR * (0.6 + 0.4 * app) + 0.02 * Math.sin(t * 3 + i);
      const x = Math.cos(a) * r, y = Math.sin(a) * r, z = 0.05 * Math.sin(t * 2.3 + i * 1.7);
      pos.push([x, y, z]);
      if (t < TS) {
        q.setFromUnitVectors(Y, _v.set(Math.cos(a), Math.sin(a), 0)); q2.setFromAxisAngle(Y, t * 1.5 + i); q.multiply(q2);
        const lit = t > 0.45 ? (((ks % N) === i) ? (1 - hitPh) : (((ks - 1) % N) === i ? 0.4 * (1 - hitPh) : 0)) : 0;
        const sc = pop * (0.95 + 0.1 * rs());
        cry.add(x, y, z, q, 0.85 * sc, 0.62 * sc, 0.85 * sc, 1, 1, 1, 0.95, 0, i * 3 + 1, 0, 0.7 * lit + 0.25 * charge);
        gl.add(x * 1.25, y * 1.25, z, 0.12 + 0.1 * lit, 0.5 * lit, 0.45 * lit, lit, 0.4 * lit, 0.9 * lit);
      }
    }
    // 冰晶之間的閃電：依序一顆跳一顆（主電弧），蓄電越久越多細電弧把整圈串起來
    if (t > 0.45 && t < TS) {
      const i0 = ks % N, i1 = (ks + 1) % N; const rc = RNG(seed, 100, ks), rf = RNG(seed, 101, Math.floor(t * 50));
      const f = 1 - 0.6 * hitPh;
      strike(rib, rc, rf, pos[i0], pos[i1], { lv: mob ? 5 : 6, ro: 0.3, w0: 0.04, w1: 0.03, b0: 1.8 * f, b1: 1.5 * f, br: mob ? 1 : 2, sp: 1.0, bl: 0.35 }, 1);
      const ring = Math.round(N * charge);
      for (let j = 0; j < ring; j++) {
        const a = (i1 + j) % N, b = (a + 1) % N; if (a === i0) continue;
        const kk = Math.floor(t * 12 + j * 0.31); const rc2 = RNG(seed, 200 + j, kk), rf2 = RNG(seed, 201 + j, Math.floor(t * 50));
        const fl = 0.65 + 0.35 * Math.sin(t * 40 + j * 2);
        strike(rib, rc2, rf2, pos[a], pos[b], { lv: mob ? 4 : 5, ro: 0.33, w0: 0.028, w1: 0.022, b0: 1.3 * fl * charge, b1: 1.2 * fl * charge, br: 1, sp: 1.1, bl: 0.3 }, mob ? 0 : 1);
      }
      if (charge > 0.3) for (let j = 0; j < 2; j++) {
        const kk = Math.floor(t * 7 + j * 0.5), ph = (t * 7 + j * 0.5) % 1; if (ph > 0.4) continue;
        const rc2 = RNG(seed, 300 + j, kk), rf2 = RNG(seed, 301 + j, Math.floor(t * 50)); const a = Math.floor(rc2() * N);
        strike(rib, rc2, rf2, pos[a], [0, 0, 0], { lv: 5, ro: 0.3, w0: 0.026, w1: 0.012, b0: 1.4 * (1 - ph / 0.4), b1: 0.8, br: 1, sp: 1, bl: 0.35 }, 1);
      }
      const ck = 0.25 + 0.5 * charge; gl.add(0, 0, 0, 0.35 + 0.2 * charge, 0.55 * ck, 0.5 * ck, ck, 0.35 * ck, 0.6 * charge);
    }
    // 寒氣
    for (let j = 0; j < (mob ? 10 : 22); j++) {
      const rs = RNG(seed, 400 + j), a = rs() * 6.28 + ang0 * 0.6, r = RR * (0.75 + 0.5 * rs());
      const e = sstep(0, 0.5, t), x = Math.cos(a) * r, y = Math.sin(a) * r, z = (rs() - 0.5) * 0.3;
      mist.add(x, y, z, 0.16 + 0.12 * rs() + (t > TS ? (t - TS) * 0.5 : 0), 0.85, 0.92, 1, 0.14 * e * (1 - sstep(TS + 0.2, DUR, t)), 0.5, 0.6, 1, 0.3 * charge, j * 11, 1.2);
    }
    // 碎裂
    const ts = t - TS;
    if (ts >= 0) {
      const per = Math.floor((mob ? 36 : 60) / N), e = ts / (DUR - TS);
      for (let i = 0; i < N; i++) {
        const a = ang0 + i / N * 6.2832, c = pos[i];
        for (let j = 0; j < per; j++) {
          const rs = RNG(seed, 500 + i, j); const d = unit(rs); const out = 1.2 + 1.6 * rs();
          const vx = Math.cos(a) * out * 0.7 + d[0] * 0.8, vy = Math.sin(a) * out * 0.7 + d[1] * 0.8, vz = d[2] * 1.0;
          const kk = 2.2, s = (1 - Math.exp(-kk * ts)) / kk;
          tumble(q, rs, ts, 4); const sz = (0.045 + 0.06 * rs()) * (1 - sstep(0.55, 1, e));
          const off = (rs() - 0.5) * 0.3;
          shards.add(c[0] + Math.cos(a) * off + vx * s, c[1] + Math.sin(a) * off + vy * s - 0.6 * ts * ts, c[2] + vz * s, q, sz, sz, sz, 1, 1, 1, 0.95, 0, i * 7 + j, 0, 0.8 * Math.exp(-ts * 6));
        }
      }
      const dirs = pos.map(p => norm([p[0], p[1], p[2]])).concat(Array.from({ length: 6 }, (_, j) => unit(RNG(seed, 600 + j))));
      burstBolts(rib, seed + 7, ts, { n: mob ? 9 : 12, len: 1.4, w: 0.05, dur: DUR - TS, mob, dirs });
      const f = Math.exp(-ts * 8);
      gl.add(0, 0, 0, 1.0 * (0.6 + 0.4 * f), 0.75 * f, 0.7 * f, f, 0.6 * f, 1.6 * f);
      for (let i = 0; i < N; i++) gl.add(pos[i][0], pos[i][1], pos[i][2], 0.3, 0.6 * f, 0.6 * f, f, 0.5 * f, 1.2 * f);
    }
    const bk = 0.18 * (0.4 + 0.6 * charge) * (1 - sstep(TS, DUR, t)); back.add(0, 0, 0, 2.6, 0.4 * bk, 0.35 * bk, 0.8 * bk, bk, 0);
    mist.end(); cry.end(); shards.end(); rib.end(); gl.end(); back.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 6. 磁暴岩（雷＋土，3 秒） ==================
// 岩石被磁力從下方浮起、繞中心轉，岩石之間紫色電弧；2.2 秒被吸向中心，2.45 秒互相撞碎
export function createMagnetRocks(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 41, DUR = 3.0, TP = 2.2, TX = 2.45, NR = mob ? 5 : 7, NP = mob ? 6 : 14;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const back = new Glows(4, { order: 0 }); obj.add(back.mesh);
  const dust = new Puffs(mob ? 14 : 30, { order: 1, oct: mob ? 2 : 3, shade: [0.55, 0.52, 0.5], soft: 0.25 }); obj.add(dust.mesh);
  const rocksA = new Solids(G.rockA, NR, 0, { order: 2 }); obj.add(rocksA.mesh);
  const peb = new Solids(G.pebble, NP + (mob ? 26 : 56), 0, { order: 2 }); obj.add(peb.mesh);
  const rib = new Ribbons(mob ? 3000 : 7000, { order: 3, core: 0xf8f0ff, halo: 0x9a50ff }); obj.add(rib.mesh);
  const gl = new Glows(20, { order: 4 }); obj.add(gl.mesh);
  const q = new THREE.Quaternion(); const P = [];
  const orb = Array.from({ length: NR + NP }, (_, i) => {
    const r = RNG(seed, i), big = i < NR;
    return { R: big ? 0.66 + 0.28 * r() : 0.4 + 0.65 * r(), inc: (r() - 0.5) * 2.6, node: r() * 6.28, ph: i / (big ? NR : NP) * 6.28 + r() * 0.5, w: (big ? 1.1 : 1.6) * (0.8 + 0.4 * r()), sz: big ? 0.17 + 0.1 * r() : 0.03 + 0.035 * r(), y0: -0.9 - 0.3 * r(), del: r() * 0.3, sx: 0.8 + 0.4 * r(), sy: 0.75 + 0.4 * r() };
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
        (i < NR ? rocksA : peb).add(p[0], p[1], p[2], q, s * o.sx, s * o.sy, s, 0.6, 0.53, 0.45, 1, 0, i * 5 + 2, 0, fl);
      }
      for (let i = 0; i < NR; i++) {
        const j = (i + 1) % NR; const kk = Math.floor(t * 11 + i * 0.29), ph = (t * 11 + i * 0.29) % 1;
        const on = H(seed, 70 + i, kk) < 0.75 * charge + 0.1; if (!on || t < 0.35) continue;
        const rc = RNG(seed, 71 + i, kk), rf = RNG(seed, 72 + i, Math.floor(t * 45)), f = (1 - ph * 0.6) * charge;
        const a = P[i], b = P[j], da = norm([b[0] - a[0], b[1] - a[1], b[2] - a[2]]);
        const sa = orb[i].sz * 0.8, sb = orb[j].sz * 0.8;
        strike(rib, rc, rf, [a[0] + da[0] * sa, a[1] + da[1] * sa, a[2] + da[2] * sa], [b[0] - da[0] * sb, b[1] - da[1] * sb, b[2] - da[2] * sb], { lv: mob ? 5 : 6, ro: 0.3, w0: 0.03, w1: 0.024, b0: 1.6 * f, b1: 1.4 * f, br: mob ? 1 : 2, sp: 1, bl: 0.35 }, 1);
      }
      for (let j = 0; j < (mob ? 2 : 4); j++) {
        const kk = Math.floor(t * 8 + j * 0.37), ph = (t * 8 + j * 0.37) % 1; if (ph > 0.5 || t < 0.5) continue;
        const rc = RNG(seed, 90 + j, kk), rf = RNG(seed, 91 + j, Math.floor(t * 45)); const a = P[Math.floor(rc() * NR)];
        strike(rib, rc, rf, [0, 0, 0], a, { lv: 5, ro: 0.3, w0: 0.028, w1: 0.012, b0: 1.5 * (1 - ph * 2) * charge, b1: 0.9 * charge, br: 1, sp: 1.1, bl: 0.4 }, 1);
      }
      const pu = (0.8 + 0.2 * Math.sin(t * 27)) * charge, pull = t > TP ? sstep(TP, TX, t) : 0;
      gl.add(0, 0, 0, 0.16 + 0.1 * pull, pu, 0.9 * pu, pu, 0.6 * pu, 1.3 * pu + pull);
      gl.add(0, 0, 0, 0.5, 0.45 * pu, 0.25 * pu, 0.8 * pu, 0.35 * pu, 0);
      const bk = 0.16 * charge; back.add(0, 0, 0, 2.4, 0.5 * bk, 0.3 * bk, 0.85 * bk, bk, 0);
    }
    const tx = t - TX;
    if (tx >= 0) {
      const e = tx / (DUR - TX), M = mob ? 26 : 56;
      for (let i = 0; i < M; i++) {
        const rs = RNG(seed, 800 + i); const d = unit(rs); const v = 1.8 + 2.2 * rs(), k = 1.4, s = 0.08 + (1 - Math.exp(-k * tx)) / k * v;
        tumble(q, rs, tx, 3); const sz = (0.035 + 0.07 * rs()) * (1 - sstep(0.75, 1, e));
        peb.add(d[0] * s, d[1] * s - 1.4 * tx * tx, d[2] * s, q, sz * 1.2, sz, sz, 0.6, 0.53, 0.45, 1, 0, i, 0, 0.25 * Math.exp(-tx * 8));
      }
      for (let j = 0; j < (mob ? 14 : 30); j++) {
        const rs = RNG(seed, 900 + j); const d = unit(rs); const v = 1.0 + 1.4 * rs(), s = 0.1 + (1 - Math.exp(-2.5 * tx)) / 2.5 * v;
        dust.add(d[0] * s, d[1] * s + 0.1 * tx, d[2] * s, (0.1 + 0.26 * easeOut(tx / 0.5)) * (0.6 + 0.6 * rs()), 0.78, 0.71, 0.62, 0.75 * (1 - sstep(0.3, 1, e)), 0, 0, 0, 0, j * 7, 1);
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
  const m = new THREE.Mesh(g, crackMat(kind, o)); m.position.y = 0.004; m.renderOrder = o.order ?? 0; m.frustumCulled = false; return m;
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
  const mob = !!opts.mobile, seed = opts.seed ?? 51, DUR = 4.0, NB = mob ? 16 : 34, NK = mob ? 5 : 9;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const cracks = crackMesh(0, { rm: 1.45, f: 3.0, w: 0.04, seed: 5, order: 0 }); obj.add(cracks);
  const smoke = new Puffs(mob ? 12 : 26, { order: 1, oct: mob ? 2 : 3, shade: [0.45, 0.43, 0.44], soft: 0.22 }); obj.add(smoke.mesh);
  const back = new Glows(6, { order: 1 }); obj.add(back.mesh);
  const jet = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.22, 1, mob ? 10 : 16, mob ? 4 : 8, true).translate(0, 0.5, 0), new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uA: { value: 1 } }, vertexShader: JET_VS, fragmentShader: JET_FS, ...PM, depthTest: false, side: THREE.DoubleSide }));
  jet.renderOrder = 2; obj.add(jet);
  const trail = new Ribbons(mob ? 500 : 1200, { order: 2, core: 0xffd890, halo: 0xff4a08, coreW: 0.25, haloA: 0.7 }); obj.add(trail.mesh);
  const blobs = new Solids(G.drop, NB, 0, { order: 3, hotA: 0xd8280a, hotB: 0xffd27a, crf: 0.45, smooth: true }); obj.add(blobs.mesh);
  const chunks = new Solids(G.rockA, NK, 0, { order: 3, hotA: 0xd8280a, hotB: 0xffc060, crf: 0.6 }); obj.add(chunks.mesh);
  const sp = new Ribbons(mob ? 400 : 900, { order: 4, core: 0xfff0c0, halo: 0xff5a10, coreW: 0.4, haloA: 0.6 }); obj.add(sp.mesh);
  const gl = new Glows(8, { order: 5 }); obj.add(gl.mesh);
  const q = new THREE.Quaternion();
  const GR = 6.0;
  const fade = t => 1 - sstep(3.4, DUR, t);
  // 拋物線：起點（噴口附近）、速度
  function blob(i) { const r = RNG(seed, i); const a = r() * 6.28, h = 0.35 + 1.0 * r(); return { t0: 0.12 + (i / NB) * 2.9 + 0.08 * r(), vx: Math.cos(a) * h, vz: Math.sin(a) * h, vy: 3.0 + 1.7 * r(), sz: 0.035 + 0.04 * r(), r }; }
  const BL = Array.from({ length: NB }, (_, i) => blob(i));
  function update(t) {
    smoke.begin(t); back.begin(); trail.begin(); blobs.begin(); chunks.begin(); sp.begin(); gl.begin();
    const F = fade(t);
    // 地裂：0.35 秒內裂開到最大，裂縫發光脈動
    const U = cracks.material.uniforms; U.uR.value = 1.4 * easeOut(t / 0.4, 2); U.uT.value = t; U.uGlow.value = (0.85 + 0.15 * Math.sin(t * 9)) * (0.6 + 0.4 * F); U.uA.value = F;
    // 中央噴發的熔岩柱
    const act = sstep(0.08, 0.25, t) * (1 - sstep(3.0, 3.5, t));
    const hgt = (1.05 + 0.3 * Math.sin(t * 7.3) + 0.15 * Math.sin(t * 13.1 + 1)) * act;
    jet.visible = hgt > 0.02; jet.scale.set(1 + 0.15 * Math.sin(t * 11), Math.max(hgt, 0.01), 1 + 0.15 * Math.sin(t * 11)); jet.material.uniforms.uT.value = t;
    // 噴口強光
    const pu = 0.85 + 0.15 * Math.sin(t * 17);
    gl.add(0, 0.08, 0, 0.6 * act, 1 * pu * act, 0.55 * pu * act, 0.15 * act, 0.6 * act, 0.8 * act);
    back.add(0, 0.25, 0, 2.2, 0.5 * 0.25 * F, 0.12 * 0.25 * F, 0.02 * F, 0.22 * F, 0);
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
        const P = [], W = [], Bv = []; const NS = 6;
        for (let k = 0; k < NS; k++) { const tk = Math.max(0, te - k * 0.035); P.push(b.vx * tk, Math.max(0, b.vy * tk - 0.5 * GR * tk * tk), b.vz * tk); W.push(b.sz * 0.8 * (1 - k / NS)); Bv.push(1.2 * (1 - k / NS) * F); }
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
      tumble(q, r, te, 2.5); const s = 0.07 + 0.07 * r();
      chunks.add(x, y + s * 0.6, z, q, s * 1.2, s, s * 1.1, 0.28, 0.23, 0.2, F * (1 - sstep(2.6, 3.4, t)), 0.65 - 0.3 * clamp(after / 2, 0, 1), i * 3);
    }
    // 黑煙（上升、翻滾，底部被熔岩映紅）
    for (let j = 0; j < (mob ? 12 : 26); j++) {
      const rs = RNG(seed, 400 + j); const t0 = 0.2 + j / (mob ? 12 : 26) * 2.6, tt = t - t0; if (tt < 0) continue; const life = 1.6 + 0.6 * rs(), e = tt / life; if (e >= 1) continue;
      const a = rs() * 6.28, rr = 0.08 + 0.3 * e * rs();
      const y = 0.4 + (0.55 + 0.3 * rs()) * tt + 0.1 * tt * tt, x = Math.cos(a) * rr + 0.12 * tt, z = Math.sin(a) * rr;
      const glow = Math.exp(-tt * 2.2);
      smoke.add(x, y, z, (0.14 + 0.32 * easeOut(e, 2)) * (0.7 + 0.5 * rs()), 0.4, 0.37, 0.36, 0.5 * sstep(0, 0.12, e) * (1 - sstep(0.5, 1, e)) * F, 1, 0.35, 0.08, 0.8 * glow, j * 9 + 1, 1);
    }
    // 火星／餘燼：從噴口往上噴
    for (let i = 0; i < (mob ? 14 : 30); i++) {
      const P0 = 0.5 + 0.4 * H(seed, i, 1), ph0 = t / P0 + H(seed, i, 2), k = Math.floor(ph0), ph = ph0 - k; if (t - ph * P0 < 0.15 || t > 3.3) continue;
      const rs = RNG(seed, i, k, 3), a = rs() * 6.28, h = 0.3 + 0.8 * rs(), vy = 2 + 2.5 * rs(), tt = ph * P0;
      const x = Math.cos(a) * h * tt, z = Math.sin(a) * h * tt, y = 0.05 + vy * tt - 2.5 * tt * tt;
      if (y < 0) continue;
      sp.spark(x, y, z, Math.cos(a) * h, vy - 5 * tt, Math.sin(a) * h, 0.03, 0.01, (1 - ph) * 1.4 * F);
    }
    smoke.end(); back.end(); trail.end(); blobs.end(); chunks.end(); sp.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 5. 冰岩崩（冰＋土，3 秒；原點＝地面，冰柱沿 +x 一列刺出） ==================
export function createGlacier(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 61, DUR = 3.0, TS = 2.3, NC = mob ? 5 : 7, X0 = -1.25, X1 = 1.25;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const frost = crackMesh(2, { rm: 1.6, band: true, bh: 0.55, f: 4.5, w: 0.03, seed: 9, order: 0 }); obj.add(frost);
  const dust = new Puffs(mob ? 16 : 36, { order: 1, oct: mob ? 2 : 3, shade: [0.58, 0.6, 0.66], soft: 0.25 }); obj.add(dust.mesh);
  const rocks = new Solids(G.pebble, mob ? 24 : 48, 0, { order: 2 }); obj.add(rocks.mesh);
  const spikes = new Solids(G.spike, NC * 4, 1, { order: 3, flash: 0xffffff }); obj.add(spikes.mesh);
  const shards = new Solids(G.shard, mob ? 40 : 80, 1, { order: 3, flash: 0xffffff }); obj.add(shards.mesh);
  const gl = new Glows(NC + 2, { order: 4, hot: 0xf4fbff }); obj.add(gl.mesh);
  const q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), Y = new THREE.Vector3(0, 1, 0);
  // 每一叢：主冰柱＋2~3 根斜的小冰柱
  const CL = Array.from({ length: NC }, (_, c) => {
    const r = RNG(seed, c), x = lerp(X0, X1, c / (NC - 1)) + (r() - 0.5) * 0.12, mid = 1 - Math.abs(c / (NC - 1) - 0.5) * 0.9;
    const sp = []; const n = 3 + (r() < 0.5 ? 1 : 0);
    for (let k = 0; k < n; k++) {
      const main = k === 0, a = r() * 6.28, tilt = main ? (r() - 0.5) * 0.35 : 0.35 + 0.45 * r();
      sp.push({ ox: main ? 0 : Math.cos(a) * 0.1, oz: main ? 0 : Math.sin(a) * 0.12, ax: [Math.sin(a), 0, -Math.cos(a)], tilt: main ? tilt : tilt, h: main ? (0.75 + 0.45 * r()) * (0.75 + 0.35 * mid) : 0.3 + 0.35 * r(), w: main ? 0.13 + 0.05 * r() : 0.06 + 0.04 * r(), d: main ? 0 : 0.03 + 0.06 * r(), rot: r() * 6.28 });
    }
    return { x, z: (r() - 0.5) * 0.25, te: 0.08 + c * 0.13, sp, r };
  });
  function update(t) {
    dust.begin(t); rocks.begin(); spikes.begin(); shards.begin(); gl.begin();
    const front = X0 - 0.2 + (t - 0.08) / 0.13 * ((X1 - X0) / (NC - 1));
    const FU = frost.material.uniforms; FU.uBand.value.set(Math.min(front + 0.25, 2), 0.5); FU.uA.value = sstep(0, 0.15, t) * (1 - sstep(2.5, DUR, t));
    const ts = t - TS;
    for (const C of CL) {
      const tt = t - C.te; if (tt < 0) continue;
      for (let k = 0; k < C.sp.length; k++) {
        const S = C.sp[k], tk = tt - S.d; if (tk < 0) continue;
        const g = clamp(tk / 0.16, 0, 1), grow = g < 1 ? easeOut(g, 3) * 1.08 : 1 + 0.08 * Math.exp(-(tk - 0.16) * 12) * Math.cos((tk - 0.16) * 30);
        if (ts < 0) {
          _v.set(S.ax[0], 0, S.ax[2]); q.setFromAxisAngle(_v, S.tilt); q2.setFromAxisAngle(Y, S.rot); q.multiply(q2);
          spikes.add(C.x + S.ox, -0.02, C.z + S.oz, q, S.w, S.h * Math.min(grow, 1.1), S.w * 0.9, 1, 1, 1, 0.92, 0, C.x * 10 + k, 0, 0.5 * Math.exp(-tk * 6));
        }
      }
      if (tt < 0.05 && ts < 0) gl.add(C.x, 0.1, C.z, 0.6, 0.6, 0.7, 0.8, 0.5, 0.5);
      // 刺出時炸起的土石
      const per = Math.floor((mob ? 24 : 48) / NC);
      for (let j = 0; j < per; j++) {
        const rs = RNG(seed, 100 + C.x * 10, j); const a = rs() * 6.28, h = 0.3 + 0.8 * rs(), vy = 1.6 + 1.8 * rs(), tj = tt - 0.02 * rs(); if (tj < 0) continue;
        const tl = 2 * vy / 7.5, te = Math.min(tj, tl), after = tj - tl; if (after > 0.5) continue;
        tumble(q, rs, te, 3); const s = (0.02 + 0.03 * rs()) * (after > 0 ? 1 - after / 0.5 : 1);
        rocks.add(C.x + Math.cos(a) * h * te, Math.max(0.01, vy * te - 3.75 * te * te), C.z + Math.sin(a) * h * te, q, s * 1.2, s, s, 0.45, 0.38, 0.32, 1, 0, j + C.x * 7, 0.25);
      }
      // 雪霧＋塵土
      for (let j = 0; j < Math.floor((mob ? 16 : 36) / NC); j++) {
        const rs = RNG(seed, 300 + C.x * 10, j); const a = rs() * 6.28, life = 1.0 + 0.6 * rs(), e = tt / life; if (e >= 1) continue;
        const s = 0.08 + 0.35 * easeOut(e, 2) * (0.5 + 0.5 * rs());
        dust.add(C.x + Math.cos(a) * s, 0.08 + 0.25 * e * rs(), C.z + Math.sin(a) * s, (0.12 + 0.22 * easeOut(e)) * (0.7 + 0.5 * rs()), 0.92, 0.94, 0.97, 0.55 * sstep(0, 0.08, e) * (1 - sstep(0.4, 1, e)), 0, 0, 0, 0, j * 5 + C.x * 3, 1);
      }
    }
    // 全部碎裂
    if (ts >= 0) {
      const e = ts / (DUR - TS), per = Math.floor((mob ? 40 : 80) / NC);
      for (let c = 0; c < NC; c++) {
        const C = CL[c], S = C.sp[0];
        for (let j = 0; j < per; j++) {
          const rs = RNG(seed, 500 + c, j); const hy = rs() * S.h, d = unit(rs); const v = 0.6 + 1.4 * rs();
          const x = C.x + d[0] * v * ts + Math.sin(S.tilt) * hy * S.ax[2], z = C.z + d[2] * v * ts, y = Math.max(0.02, hy * 0.9 + (d[1] * 0.5 + 0.6) * v * ts - 3.5 * ts * ts);
          tumble(q, rs, ts, 4); const sz = (0.05 + 0.08 * rs()) * (1 - sstep(0.6, 1, e)) * (0.7 + S.h * 0.4);
          shards.add(x, y, z, q, sz, sz, sz, 1, 1, 1, 0.92, 0, c * 13 + j, 0, 0.6 * Math.exp(-ts * 8));
        }
        for (let j = 0; j < 3; j++) { const rs = RNG(seed, 700 + c, j); dust.add(C.x + (rs() - 0.5) * 0.3, 0.15 + rs() * 0.5, C.z, 0.16 + 0.25 * easeOut(e), 0.94, 0.96, 1, 0.28 * (1 - sstep(0.3, 1, e)), 0, 0, 0, 0, c * 7 + j, 1); }
        gl.add(C.x, 0.4, C.z, 0.55, 0.7 * Math.exp(-ts * 8), 0.8 * Math.exp(-ts * 8), 0.9 * Math.exp(-ts * 8), 0.4 * Math.exp(-ts * 8), 0.8 * Math.exp(-ts * 8));
      }
    }
    dust.end(); rocks.end(); spikes.end(); shards.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 7. 大地震（土＋土，1.5 秒；原點＝地面） ==================
export function createQuake(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 71, DUR = 1.5, NS = mob ? 7 : 11, RM = 1.85;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const cracks = crackMesh(1, { rm: RM, f: 2.4, w: 0.045, seed: 13, order: 0 }); obj.add(cracks);
  const dust = new Puffs(mob ? 14 : 30, { order: 2, oct: mob ? 2 : 3, shade: [0.62, 0.57, 0.52], soft: 0.25 }); obj.add(dust.mesh);
  const slabs = new Solids(G.slab, NS, 0, { order: 1 }); obj.add(slabs.mesh);
  const deb = new Solids(G.pebble, mob ? 18 : 40, 0, { order: 1 }); obj.add(deb.mesh);
  const q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), Y = new THREE.Vector3(0, 1, 0);
  const SL = Array.from({ length: NS }, (_, i) => {
    const r = RNG(seed, i), a = i / NS * 6.28 + (r() - 0.5) * 0.5, rr = 0.4 + 1.0 * r();
    return { a, rr, t0: 0.04 + rr * 0.12 + 0.04 * r(), tilt: 0.55 + 0.55 * r(), sx: 0.26 + 0.16 * r(), sz: 0.2 + 0.12 * r(), th: 0.55 + 0.3 * r(), rot: r() * 6.28, up: 0.05 + 0.12 * r(), r };
  });
  function update(t) {
    dust.begin(t); slabs.begin(); deb.begin();
    const F = 1 - sstep(1.15, DUR, t);
    const U = cracks.material.uniforms; U.uR.value = RM * easeOut(t / 0.3, 2); U.uA.value = F; U.uT.value = t;
    // 石板翹起：繞切線方向的邊翹起來（外側抬高），震動後慢慢下沉
    for (const S of SL) {
      const tt = t - S.t0; if (tt < 0) continue;
      const g = easeOut(tt / 0.18, 3), shake = 0.08 * Math.exp(-tt * 5) * Math.sin(tt * 40);
      const sink = sstep(1.0, DUR, t);
      const tilt = S.tilt * g + shake;
      const ca = Math.cos(S.a), sa = Math.sin(S.a);
      // 切線軸
      _v.set(-sa, 0, ca); q.setFromAxisAngle(_v, -tilt); q2.setFromAxisAngle(Y, S.rot); q.multiply(q2);
      const x = ca * S.rr, z = sa * S.rr, y = S.up * g + S.sx * 0.35 * Math.sin(tilt) - 0.15 * sink;
      slabs.add(x, y, z, q, S.sx, S.th * S.sx * 1.6, S.sz, 0.5, 0.43, 0.34, 1 - sink, 0, S.a * 10, 0);
    }
    // 飛起的碎石
    for (let i = 0; i < (mob ? 18 : 40); i++) {
      const rs = RNG(seed, 100 + i), a = rs() * 6.28, r0 = 0.2 + 1.2 * rs(), tt = t - 0.05 - r0 * 0.12; if (tt < 0) continue;
      const vy = 1.4 + 2.2 * rs(), h = 0.2 + 0.6 * rs(), tl = 2 * vy / 8, te = Math.min(tt, tl), after = tt - tl; if (after > 0.4) continue;
      tumble(q, rs, te, 3); const s = (0.02 + 0.04 * rs()) * (after > 0 ? 1 - after / 0.4 : 1);
      deb.add(Math.cos(a) * (r0 + h * te), Math.max(0.01, vy * te - 4 * te * te), Math.sin(a) * (r0 + h * te), q, s * 1.2, s, s, 0.6, 0.53, 0.44, 1, 0, i);
    }
    // 塵土：沿地面往外翻滾，乾淨的沙色
    for (let j = 0; j < (mob ? 14 : 30); j++) {
      const rs = RNG(seed, 300 + j), a = rs() * 6.28, r0 = 0.25 + 1.4 * rs(), tt = t - 0.03 - r0 * 0.12; if (tt < 0) continue;
      const life = 0.9 + 0.5 * rs(), e = tt / life; if (e >= 1) continue;
      const out = r0 + 0.5 * easeOut(e, 2), y = 0.06 + 0.35 * e * rs() + 0.05;
      dust.add(Math.cos(a) * out, y, Math.sin(a) * out, (0.1 + 0.24 * easeOut(e, 2)) * (0.6 + 0.6 * rs()), 0.82, 0.74, 0.62, 0.42 * sstep(0, 0.1, e) * (1 - sstep(0.4, 1, e)) * (0.5 + 0.5 * F), 0, 0, 0, 0, j * 3 + 1, 1);
    }
    dust.end(); slabs.end(); deb.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 8. 暴風雪（冰＋風，8 秒；原點＝地面中心，opts.radius 控制範圍） ==================
// 強風斜斜往 +x、往下掃過：一條條寬的風雪帶＋大量被吹成短線的雪花＋翻滾的冰晶＋雪霧
export function createBlizzard(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 81, DUR = opts.dur ?? 8, R = opts.radius ?? 2.5, HH = Math.max(1.6, R * 0.8);
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const G = GEO();
  const NF = mob ? 200 : 520, NW = mob ? 9 : 20, NI = mob ? 10 : 26, NM = mob ? 6 : 14, NSTR = 3;
  const mist = new Puffs(NM, { order: 1, oct: 2, shade: [0.7, 0.76, 0.86], soft: 0.02 }); obj.add(mist.mesh);
  const wind = new Ribbons(NW * NSTR * 28 * 2 + 8, { order: 2, core: 0xffffff, halo: 0xb8cce6, coreW: 0.18, haloA: 0.55 }); obj.add(wind.mesh);
  const ice = new Solids(G.shard, NI, 1, { order: 3 }); obj.add(ice.mesh);
  const snow = new Ribbons(NF * 4 + 8, { order: 4, core: 0xffffff, halo: 0x6f86a8, coreW: 0.6, haloA: 0.6 }); obj.add(snow.mesh);
  const q = new THREE.Quaternion();
  const WD = norm([1, -0.38, 0.22]);
  const wrap = (v, a, b) => a + ((((v - a) % (b - a)) + (b - a)) % (b - a));
  // 範圍邊緣淡出（水平圓柱＋上下）
  const edge = (x, y, z) => (1 - sstep(R * 0.7, R, Math.hypot(x, z))) * sstep(0, 0.25, y) * (1 - sstep(HH * 0.8, HH, y));
  function update(t) {
    mist.begin(t); wind.begin(); ice.begin(); snow.begin();
    const F = sstep(0, 0.8, t) * (1 - sstep(DUR - 0.9, DUR, t));
    const gust = 0.85 + 0.15 * Math.sin(t * 1.7) + 0.1 * Math.sin(t * 4.1);
    // 風雪帶：沿風向的長帶，帶有波浪，兩端漸細
    for (let i = 0; i < NW; i++) {
      const r = RNG(seed, i), L = (1.2 + 1.2 * r()) * Math.min(1.6, R * 0.6), v = (2.6 + 1.4 * r()) * gust;
      const ox = (r() * 2 - 1) * R, oy = r() * HH, oz = (r() * 2 - 1) * R, ph = r() * 6.28, amp = 0.05 + 0.12 * r(), w = (0.025 + 0.05 * r()) * (0.7 + 0.3 * R / 2.5);
      const s0 = v * t;
      let cx = wrap(ox + WD[0] * s0, -R * 1.2, R * 1.2), cy = wrap(oy + WD[1] * s0, -0.1, HH + 0.1), cz = wrap(oz + WD[2] * s0, -R * 1.2, R * 1.2);
      // 每條風雪帶由幾股細絲組成（像被吹開的絲綢），各自有一點錯位
      for (let st = 0; st < NSTR; st++) {
        const so = (st - 1) * w * 1.6, sph = st * 1.1, P = [], W = [], B = []; const NP = 26, bw = st === 1 ? 1 : 0.55;
        for (let k = 0; k < NP; k++) {
          const u = k / (NP - 1), s = (u - 0.5) * L * (st === 1 ? 1 : 0.8);
          const wv = Math.sin(u * 5 + ph + t * 3 + sph * 0.3) * amp + so, wv2 = Math.cos(u * 3.3 + ph * 1.7 + t * 2) * amp * 0.7 + so * 0.5;
          const x = cx + WD[0] * s - WD[1] * wv, y = cy + WD[1] * s + WD[0] * wv, z = cz + WD[2] * s + wv2;
          P.push(x, y, z); const bell = Math.sin(u * Math.PI);
          W.push(w * bw * (0.25 + 0.75 * bell)); B.push(0.8 * bw * bell * bell * edge(x, y, z) * F);
        }
        wind.curve(P, W, B);
      }
    }
    // 雪花：被風吹成短短的線（長度跟風速成正比），加上小亂流
    for (let i = 0; i < NF; i++) {
      const r = RNG(seed, 1000 + i), v = (2.4 + 2.0 * r()) * gust;
      const s0 = v * t, tw = r() * 6.28;
      const x = wrap(r() * 2 * R - R + WD[0] * s0 + 0.12 * Math.sin(t * 3 + tw), -R, R), y = wrap(r() * HH + WD[1] * s0 + 0.1 * Math.sin(t * 4.3 + tw * 2), 0, HH), z = wrap(r() * 2 * R - R + WD[2] * s0 + 0.12 * Math.cos(t * 2.7 + tw), -R, R);
      const e = edge(x, y, z) * F; if (e < 0.02) continue;
      const len = 0.03 + 0.03 * v, sz = 0.008 + 0.01 * r();
      snow.spark(x, y, z, WD[0], WD[1], WD[2], len, sz, (0.9 + 0.6 * r()) * e);
    }
    // 冰晶：翻滾著被吹過
    for (let i = 0; i < NI; i++) {
      const r = RNG(seed, 2000 + i), v = (2.0 + 1.5 * r()) * gust, s0 = v * t;
      const x = wrap(r() * 2 * R - R + WD[0] * s0, -R, R), y = wrap(r() * HH + WD[1] * s0, 0, HH), z = wrap(r() * 2 * R - R + WD[2] * s0, -R, R);
      const e = edge(x, y, z) * F; if (e < 0.05) continue;
      tumble(q, r, t, 3); const s = (0.03 + 0.04 * r()) * e;
      ice.add(x, y, z, q, s, s, s, 1, 1, 1, 0.9, 0, i);
    }
    // 雪霧：大團、淡、跟著風飄
    for (let i = 0; i < NM; i++) {
      const r = RNG(seed, 3000 + i), v = 1.2 + 0.8 * r(), s0 = v * t;
      const x = wrap(r() * 2 * R - R + WD[0] * s0, -R, R), y = wrap(r() * HH * 0.8 + WD[1] * s0 * 0.4, 0.1, HH * 0.8), z = wrap(r() * 2 * R - R + WD[2] * s0, -R, R);
      const e = edge(x, y, z) * F; if (e < 0.03) continue;
      mist.add(x, y, z, (0.7 + 0.5 * r()) * (0.6 + 0.4 * R / 2.5), 0.95, 0.97, 1, 0.13 * e, 0, 0, 0, 0, i * 7, 1.4);
    }
    mist.end(); wind.end(); ice.end(); snow.end();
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
const FL_FS = `uniform vec3 uUp; uniform float uT; uniform float uOct; uniform float uA; varying vec3 vN; varying vec3 vE; varying vec3 vP; varying float vH; ${NOISE}
float wisps(vec3 q){ vec3 w=q+.7*vec3(vn(q*1.4+uT*.3),vn(q*1.4+5.2-uT*.3),vn(q*1.4+9.1)); float s=0.,a=.6;
 for(int i=0;i<4;i++){ if(float(i)>=uOct) break; float n=vn(w); s+=a*pow(1.-abs(n*2.-1.),6.); w=w*2.15+vec3(1.3,7.1,4.2); a*=.7; } return s; }
void main(){ vec3 N=normalize(vN),E=normalize(vE); float ndv=abs(dot(N,E)); float rim=pow(1.-ndv,1.4);
 vec3 q=vP*3.-uUp*uT*2.4; float w=wisps(q); float body=smoothstep(.3,.8,vn(vP*2.2-uUp*uT*1.7)+.3*(1.-vH));
 float up=dot(normalize(vP),uUp)*.5+.5;
 float sil=smoothstep(.0,.5,ndv+w*.7-.14);
 float a=clamp((body*.32+w*1.)*(.06+1.05*rim)*sil*(.35+.65*up)*(1.-smoothstep(.35,1.25,vH)),0.,1.)*uA;
 vec3 c=mix(vec3(1.,.86,.5),vec3(.95,.32,.05),clamp(vH*1.1+(1.-w)*.35,0.,1.));
 gl_FragColor=vec4(c*a*1.35,a*.85); }`;
// ================== 9. 二合一元素物件 ==================
// a、b：0 火 1 冰 2 雷 3 風 4 土。實體感較強的元素當「核心」（土＞冰＞雷＞火＞風，用各元素自己的 createOrb），
// 另一個元素變成纏繞在核心外面的「外殼／氣場」（火舌、冰晶環、電弧、風環、浮石），合成一顆。
const ELEM_MOD = () => [FIRE, ICE, THUNDER, WIND, EARTH];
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
    const shellM = new THREE.ShaderMaterial({ uniforms: { uUp: { value: new THREE.Vector3(0, 1, 0) }, uT: { value: 0 }, uLen: { value: 0.3 }, uOct: { value: mob ? 2 : 3 }, uA: { value: 1 } }, vertexShader: FL_VS, fragmentShader: FL_FS, ...PM, depthTest: false, side: THREE.DoubleSide });
    const shell = new THREE.Mesh(new THREE.SphereGeometry(1, mob ? 22 : 34, mob ? 14 : 22), shellM); shell.scale.setScalar(CR * 1.12); shell.renderOrder = 5;
    const flame = { mesh: shell, begin() { }, end() { } };
    const tongues = new Ribbons(mob ? 500 : 1100, { order: 6, core: 0xffeeb8, halo: 0xff6a12, coreW: 0.2, haloA: 0.6 });
    const sp = new Ribbons(mob ? 200 : 420, { order: 6, core: 0xfff0c0, halo: 0xff6a10, coreW: 0.4, haloA: 0.6 });
    const gl = new Glows(4, { order: 0 }); parts = [gl, flame, tongues, sp];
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
        const P = [], W = [], B = []; const NP = 8, sw = rk() * 6.28;
        for (let j = 0; j < NP; j++) {
          const u = j / (NP - 1), wob = Math.sin(u * 5 + t * 10 + sw) * 0.025 * u;
          P.push(base[0] + d[0] * 0.05 * u + up[0] * L * u + wob, base[1] + d[1] * 0.05 * u + up[1] * L * u, base[2] + d[2] * 0.05 * u + up[2] * L * u + wob * 0.7);
          W.push(0.03 * Math.pow(1 - u, 0.8)); B.push(1.1 * (1 - u) * (1 - ph * 0.7));
        }
        tongues.curve(P, W, B);
      }
      for (let i = 0; i < (mob ? 6 : 14); i++) {
        const P0 = 0.4 + 0.3 * H(78, i), ph0 = t / P0 + H(79, i), k = Math.floor(ph0), ph = ph0 - k, rs = RNG(80, i, k);
        const d = unit(rs), v = 0.4 + 0.5 * rs(), rr = CR + v * ph;
        sp.spark(d[0] * rr + up[0] * ph * 0.4, d[1] * rr + up[1] * ph * 0.4, d[2] * rr + up[2] * ph * 0.4, up[0] + d[0] * 0.3, up[1] + d[1] * 0.3, up[2] + d[2] * 0.3, 0.04, 0.008, (1 - ph) * 1.2);
      }
      gl.add(0, 0, 0, 1.1, 0.35 * 0.3, 0.12 * 0.3, 0.02 * 0.3, 0.3, 0);
    };
  } else if (aura === 1) {   // 冰：一圈繞著轉的冰晶＋寒氣
    const cry = new Solids(G.crystal, 8, 1, { order: 5 });
    const mist = new Puffs(mob ? 6 : 12, { order: 4, oct: 2, shade: [0.6, 0.68, 0.8], soft: 0.15 });
    const gl = new Glows(10, { order: 6, hot: 0xeaf6ff }); parts = [mist, cry, gl];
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
    const rib = new Ribbons(mob ? 1600 : 3600, { order: 6, core: 0xfbf6ff, halo: 0x9a5cff });
    const gl = new Glows(10, { order: 0 }); parts = [gl, rib];
    upd = (t, fly, dl) => {
      const NA = mob ? 4 : 7, kj = Math.floor(t * 20);
      for (let i = 0; i < NA; i++) {
        const rc = RNG(82, i, kj), rf = RNG(83, i, Math.floor(t * 50));
        const u = unit(rc), v = norm([u[0] + (rc() - 0.5) * 1.8, u[1] + (rc() - 0.5) * 1.8, u[2] + (rc() - 0.5) * 1.8]), m = norm([u[0] + v[0], u[1] + v[1], u[2] + v[2]]);
        const r1 = CR * 1.05, rm = CR * 1.3;
        const A = [u[0] * r1, u[1] * r1, u[2] * r1], M = [m[0] * rm, m[1] * rm, m[2] * rm], B = [v[0] * r1, v[1] * r1, v[2] * r1];
        if (fly) { const l = 0.25; for (const p of [M, B]) { p[0] -= dl.x * l; p[1] -= dl.y * l; p[2] -= dl.z * l; } }
        rib.line(jag(rc, rf, A, M, 4, 0.3).concat(jag(rc, rf, M, B, 4, 0.3).slice(3)), 0.02, 0.012, 1.4, 1.1);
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
    const rib = new Ribbons(mob ? 900 : 2200, { order: 6, core: 0xffffff, halo: 0xbfd4ee, coreW: 0.16, haloA: 0.5 }); parts = [rib];
    upd = (t, fly, dl) => {
      const NR = mob ? 4 : 7;
      for (let i = 0; i < NR; i++) {
        const r = RNG(86, i), inc = (r() - 0.5) * 2.2, node = r() * 6.28, rr = CR + 0.06 + 0.1 * r(), sp = 5 + 3 * r(), arc = 2.2 + 1.5 * r();
        for (let st = 0; st < 2; st++) {
          const P = [], W = [], B = []; const NP = 16, ro = rr + st * 0.025;
          for (let k = 0; k < NP; k++) {
            const u = k / (NP - 1), an = t * sp + i * 1.3 - u * arc * (st ? 0.7 : 1);
            let x = Math.cos(an) * ro, y = 0, z = Math.sin(an) * ro; [y, z] = [-z * Math.sin(inc), z * Math.cos(inc)]; [x, z] = [x * Math.cos(node) - z * Math.sin(node), x * Math.sin(node) + z * Math.cos(node)];
            if (fly) { const l = u * 0.35 + 0.05; x -= dl.x * l; y -= dl.y * l; z -= dl.z * l; }
            P.push(x, y, z); W.push((st ? 0.012 : 0.03) * (1 - u * 0.8)); B.push((st ? 1.1 : 0.7) * Math.pow(1 - u, 1.5));
          }
          rib.curve(P, W, B);
        }
      }
    };
  } else {                   // 土：繞著核心轉的浮石＋細沙
    const rk = new Solids(G.pebble, mob ? 6 : 10, 0, { order: 5 });
    const dust = new Puffs(mob ? 4 : 8, { order: 4, oct: 2, shade: [0.6, 0.55, 0.5], soft: 0.2 }); parts = [dust, rk];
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
