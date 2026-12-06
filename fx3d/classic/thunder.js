import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
// 雷系 3D 特效模組：所有閃電都是 3D 折線（中點位移＋分岔），以「沿著路徑、寬度朝向鏡頭」的帶狀網格繪製，
// 從任何角度看都是同一條立體閃電；電漿核心是球體網格＋沿視線取樣的體積 shader；光暈與火花用 billboard。
// 動畫一律由（時間＋種子）決定，不用 Math.random。

// ---------------- 共用：亂數 ----------------
function mul(a) { return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
function RNG(...k) { let h = 2166136261; for (const x of k) { h = Math.imul(h ^ (Math.floor(x) | 0), 16777619); h ^= h >>> 13; h = Math.imul(h, 0x5bd1e995); } return mul(h); }
const H = (...k) => RNG(...k)();
const clamp = (x, a, b) => x < a ? a : x > b ? b : x;
const lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
function unit(r) { const z = r() * 2 - 1, a = r() * 6.2832, s = Math.sqrt(1 - z * z); return [Math.cos(a) * s, z, Math.sin(a) * s]; }
function norm(v) { const l = Math.hypot(v[0], v[1], v[2]) || 1e-6; return [v[0] / l, v[1] / l, v[2] / l]; }

// 中點位移產生 3D 鋸齒折線（平面陣列 x,y,z,...）。粗層用 rc（決定大形，幾次/秒換一次），細層用 rf（每幀小抖動）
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
// 把多個控制點串成鋸齒折線
function polyJag(rc, rf, B, levels, rough, flat = false) {
  const out = []; const n = B.length / 3;
  for (let i = 0; i < n - 1; i++) {
    const P = jag(rc, rf, [B[i * 3], B[i * 3 + 1], B[i * 3 + 2]], [B[i * 3 + 3], B[i * 3 + 4], B[i * 3 + 5]], levels, rough, levels, flat);
    for (let j = i ? 3 : 0; j < P.length; j++) out.push(P[j]);
  }
  return out;
}
// 一道會分岔的閃電。o: lv rough fine w0 w1 b0 b1 br(分岔數) sp(分岔張開) bl(分岔長度比) grow(0..1 由起點長出去) flat
function strike(rib, rc, rf, a, b, o, depth) {
  if (rib.mob && !o._m) { o = { ...o, _m: 1, lv: Math.max(2, o.lv - 1), fi: Math.min(o.fi ?? 2, Math.max(1, o.lv - 2)), br: Math.max(0, (o.br ?? 0) - 1) }; depth = Math.min(depth, 1); }   // 手機：路徑點減半、分岔少一個
  let P = jag(rc, rf, a, b, o.lv, o.ro, o.fi ?? 2, o.flat, o.fa ?? 0.56);
  const n = P.length / 3; const g = o.grow ?? 1; const cut = g >= 1 ? n : Math.floor((n - 1) * g) + 1;
  if (cut >= 2) { const f = (cut - 1) / (n - 1); rib.line(cut < n ? P.slice(0, cut * 3) : P, o.w0, lerp(o.w0, o.w1, f), o.b0, lerp(o.b0, o.b1, f)); }
  if (depth > 0 && o.br > 0) {
    const d = norm([b[0] - a[0], b[1] - a[1], b[2] - a[2]]), L = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
    for (let k = 0; k < o.br; k++) {
      const f = 0.12 + 0.68 * rc(), i = Math.floor(f * (n - 1)); const r = unit(rc); if (o.flat) r[1] = 0;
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
const EYE = `vec3 eyeOf(vec4 mv){ return projectionMatrix[2][3]==0. ? vec3(0.,0.,1.) : -mv.xyz; }`;

// 帶狀閃電：每個點兩個頂點，在 vertex shader 依鏡頭方向展開寬度（3D 路徑＋朝鏡頭寬度）
// 畫面高度（像素）：用來保證細電弧至少約 1.5 像素寬（變細時改成降亮度，不會斷成虛線）。遊戲可呼叫 setViewportHeight()
const VH = { value: 720 };
export function setViewportHeight(h) { VH.value = h; }
// V0.1.28 classic：帶狀閃電改成「真的管子」：每個路徑點一圈 TN 個頂點（圓形截面），從側面、上面看都是一根圓管，不會扁成一片；
//   截面的亮度漸層用「法線跟視線的夾角」算（＝圓管投影到畫面上的離中心距離），所以正面看跟舊版帶狀閃電一模一樣（使用者認可的樣子）
let CUR_MOB = false;   // V0.1.28：目前正在建立的特效是不是手機版（工廠一開頭設定；手機：管子 3 邊、路徑點減半、分岔少一層）
const TN = 4;   // 4 邊（頂點一個朝鏡頭、兩個在輪廓）＋法線內插 → 看起來是圓管，三角形省 1/3
const RIB_VS = `attribute vec3 tang; attribute vec4 aw; uniform float uVH; uniform float uNear; varying vec3 vNv; varying vec3 vEv; varying float vB; varying float vK; varying float vNf;
void main(){ vec4 mv=modelViewMatrix*vec4(position,1.); vec3 tv=(modelViewMatrix*vec4(tang,0.)).xyz; float tl=length(tv); tv= tl>1e-7 ? tv/tl : vec3(0.,1.,0.);
 vec3 e=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):normalize(-mv.xyz); vec3 s1=cross(tv,e); float l=length(s1);
 s1 = l>1e-5 ? s1/l : normalize(cross(tv,vec3(.3,.8,.5))); vec3 s2=cross(s1,tv); float sc=length(modelViewMatrix[0].xyz);
 vec4 c0=projectionMatrix*mv; float px=2.*c0.w/(projectionMatrix[1][1]*uVH);
 float hw=aw.y*sc*1.6, hm=max(hw,px*3.);   // 閃電加粗（使用者：電要粗一點）
 vec3 n=cos(aw.x)*s1+sin(aw.x)*s2; mv.xyz+=n*hm; gl_Position=projectionMatrix*mv; vNv=n; vEv=e; vK=hw/hm; vB=aw.z*mix(.6,1.,vK);
 vNf=uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)):1.; }`;
const RIB_FS = `uniform vec3 uCore; uniform vec3 uHalo; uniform vec3 uInk; uniform float uInkA; uniform float uCoreW; uniform float uHaloA; varying vec3 vNv; varying vec3 vEv; varying float vB; varying float vK; varying float vNf;
// 橫切面漸層：中心白熱 → 中段亮色 → 邊緣飽和的元素色（紫／橘），一眼看得出「中間白、邊邊有顏色」
void main(){ float ndv=abs(dot(normalize(vNv),normalize(vEv))); float d=sqrt(max(1.-ndv*ndv,0.));
 float cw=mix(.85,max(uCoreW,.5),smoothstep(.25,1.,vK)); float core=uCoreW>0.?smoothstep(cw,cw*.55,d):0.;
 float mid=smoothstep(1.,.3,d), h=pow(max(1.-d*d,0.),1.5);
 float b=clamp(vB,0.,4.)*vNf; vec3 c=(uHalo*(h*.75+mid*.55)+mix(uHalo,uCore,.5)*mid*core*.4+uCore*core*1.1)*b;
 float a=clamp((core+(h*.6+mid*.5)*uHaloA*1.5)*min(b,1.2),0.,1.);
 float ink=smoothstep(.62,.9,d)*uInkA*min(b,1.);   // V0.1.28：外緣淡淡的深紫底（一般混色），亮背景讀得出電弧；暗背景看不出差別
 gl_FragColor=vec4(c*(1.-ink)+uInk*ink,max(a,ink)); }`;
class Ribbons {
  constructor(maxV, o = {}) {
    this.mob = CUR_MOB; const tn = this.tn = CUR_MOB ? 3 : TN; maxV = Math.min(65000, Math.ceil(maxV * tn / 2)); this.maxV = maxV; const g = this.geo = new THREE.BufferGeometry();
    this.pos = new Float32Array(maxV * 3); this.tan = new Float32Array(maxV * 3); this.aw = new Float32Array(maxV * 4); this.idx = new Uint32Array(maxV * 6);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(D)); g.setAttribute('tang', new THREE.BufferAttribute(this.tan, 3).setUsage(D));
    g.setAttribute('aw', new THREE.BufferAttribute(this.aw, 4).setUsage(D)); g.setIndex(new THREE.BufferAttribute(this.idx, 1).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uCore: { value: new THREE.Color(o.core ?? 0xfbf6ff) }, uHalo: { value: new THREE.Color(o.halo ?? 0x9a5cff) }, uInk: { value: new THREE.Color(0x2a1660) }, uInkA: { value: o.inkA ?? 0.4 }, uCoreW: { value: o.coreW ?? 0.3 }, uHaloA: { value: o.haloA ?? 0.55 }, uVH: VH, uNear: { value: 0 } }, vertexShader: RIB_VS, fragmentShader: RIB_FS, ...PM, depthTest: o.depthTest ?? true, side: THREE.FrontSide });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = o.order ?? 3; this.n = 0; this.ni = 0;
  }
  begin() { this.n = 0; this.ni = 0; }
  line(P, w0, w1, b0, b1) {
    const np = P.length / 3, TN = this.tn; if (np < 2 || this.n + np * TN > this.maxV) return;
    const { pos, tan, aw, idx } = this; let v = this.n;
    for (let i = 0; i < np; i++) {
      const u = i / (np - 1), a = Math.max(0, i - 1), c = Math.min(np - 1, i + 1);
      const tx = P[c * 3] - P[a * 3], ty = P[c * 3 + 1] - P[a * 3 + 1], tz = P[c * 3 + 2] - P[a * 3 + 2], w = lerp(w0, w1, u), b = lerp(b0, b1, u);
      for (let s = 0; s < TN; s++) {
        pos[v * 3] = P[i * 3]; pos[v * 3 + 1] = P[i * 3 + 1]; pos[v * 3 + 2] = P[i * 3 + 2]; tan[v * 3] = tx; tan[v * 3 + 1] = ty; tan[v * 3 + 2] = tz;
        aw[v * 4] = s / TN * 6.2832; aw[v * 4 + 1] = w; aw[v * 4 + 2] = b; aw[v * 4 + 3] = u; v++;
      }
      if (i < np - 1) { const o = v - TN; for (let s = 0; s < TN; s++) { const p0 = o + s, p1 = o + (s + 1) % TN; idx[this.ni++] = p0; idx[this.ni++] = p0 + TN; idx[this.ni++] = p1; idx[this.ni++] = p1; idx[this.ni++] = p0 + TN; idx[this.ni++] = p1 + TN; } }
    }
    this.n = v;
  }
  spark(x, y, z, vx, vy, vz, len, w, b) { this.line([x, y, z, x - vx * len, y - vy * len, z - vz * len], w, w * 0.5, b, b * 0.2); }
  ring(rc, rf, cx, cy, cz, R, seg, lv, ro, w, b, flat = true, yj = 0) {
    const B = []; const a0 = rc() * 6.28;
    for (let i = 0; i <= seg; i++) { const a = a0 + i / seg * 6.2832, rr = R * (1 + (rc() - .5) * 0.08); B.push(cx + Math.cos(a) * rr, cy + (rc() - .5) * yj, cz + Math.sin(a) * rr); }
    B[B.length - 3] = B[0]; B[B.length - 2] = B[1]; B[B.length - 1] = B[2];
    this.line(polyJag(rc, rf, B, lv, ro, flat), w, w, b, b);
  }
  end() {
    this.geo.setDrawRange(0, this.ni);
    for (const k of ['position', 'tang', 'aw']) this.geo.attributes[k].needsUpdate = true; this.geo.index.needsUpdate = true;
  }
}
// 近鏡頭淡出（V0.1.28，從 V0.1.27 移植）：模組自己用「物件世界縮放」換算，離鏡頭 < 0.6 個區域單位的部分淡掉；有 opts.nearFade 取較大值
const NEAR_K = 0.6, _ws = new THREE.Vector3();
function autoNear(obj, opts) {
  obj.updateWorldMatrix(true, false); obj.getWorldScale(_ws);
  const n = Math.max(opts.nearFade || 0, NEAR_K * _ws.x); if (obj.userData._near === n) return; obj.userData._near = n;
  obj.traverse(o => { const m = o.material; if (m && m.uniforms && m.uniforms.uNear) m.uniforms.uNear.value = n; });
}

// 光暈／火花點：instanced billboard
const GL_VS = `attribute vec3 iPos; attribute vec4 iCol; attribute vec2 iSK; uniform float uNear; varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ vec4 mv=modelViewMatrix*vec4(iPos,1.); float sc=length(modelViewMatrix[0].xyz); float nf=uNear>0.?smoothstep(uNear*.45,uNear,length(mv.xyz)-iSK.x*sc*.5):1.; mv.xy+=position.xy*iSK.x*sc;
 vec4 m3=mv; m3.z+=position.z*iSK.x*sc; gl_Position=projectionMatrix*m3; vUv=position.xy; vC=iCol*vec4(1.,1.,1.,nf); vK=iSK.y*nf; }`;
const GL_FS = `varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ float r2=dot(vUv,vUv); if(r2>1.) discard; float g=(exp(-r2*3.2)-.0408)/.9592; g=g*(.35+.65*g);
 float k=exp(-r2*26.)*vK; vec3 c=vC.rgb*g+vec3(1.,.97,1.)*k; float a=clamp(g*vC.a+k*.9,0.,1.); gl_FragColor=vec4(c,a); }`;
class Glows {
  constructor(max, o = {}) {
    const g = this.geo = new THREE.InstancedBufferGeometry(); const q = new THREE.IcosahedronGeometry(1, CUR_MOB ? 0 : 1);   // 手機：20 面   /* 立體：球，不是平面方片 */
    g.index = q.index; g.setAttribute('position', q.attributes.position);
    this.p = new Float32Array(max * 3); this.c = new Float32Array(max * 4); this.s = new Float32Array(max * 2); this.max = max;
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iCol', new THREE.InstancedBufferAttribute(this.c, 4).setUsage(D)); g.setAttribute('iSK', new THREE.InstancedBufferAttribute(this.s, 2).setUsage(D));
    this.mat = new THREE.ShaderMaterial({ uniforms: { uNear: { value: 0 } }, vertexShader: GL_VS, fragmentShader: GL_FS, ...PM, depthTest: o.depthTest ?? false });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = o.order ?? 4; this.n = 0;
  }
  begin() { this.n = 0; }
  add(x, y, z, size, r, g, b, a, core = 0) {
    if (this.n >= this.max || size <= 0) return; const i = this.n++;
    this.p.set([x, y, z], i * 3); this.c.set([r, g, b, a], i * 4); this.s.set([size, core], i * 2);
  }
  end() { this.geo.instanceCount = this.n; for (const k of ['iPos', 'iCol', 'iSK']) this.geo.attributes[k].needsUpdate = true; }
}

// 3D 雜訊（電漿殼、雷柱、漩渦盤共用）
const NOISE = `float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
 return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }`;
// 電漿殼／體積：細電絲（扭曲後的高次方稜線雜訊）＋邊緣或中心的電離光
const PL_VS = `varying vec3 vN; varying vec3 vE; varying vec3 vP; ${EYE}
void main(){ vP=position; vN=normalMatrix*normal; vec4 mv=modelViewMatrix*vec4(position,1.); vE=eyeOf(mv); gl_Position=projectionMatrix*mv; }`;
const PL_FS = `uniform float uT; uniform float uA; uniform float uMode; uniform float uOct; uniform float uFS; uniform vec3 uC; uniform vec3 uFlow;
uniform float uCut; uniform vec4 uYF; uniform vec2 uRing; varying vec3 vN; varying vec3 vE; varying vec3 vP; ${NOISE}
float fil(vec3 q){ vec3 w=q+.85*vec3(vn(q*1.1+uT*.6),vn(q*1.1+5.2-uT*.5),vn(q*1.1+9.1+uT*.4)); float s=0.,a=1.;
 for(int i=0;i<3;i++){ if(float(i)>=uOct) break; float n=vn(w); float rd=1.-abs(n*2.-1.); s+=a*(pow(rd,22.)+.25*pow(rd,5.)); w=w*2.1+vec3(1.3,7.1,4.2); a*=.62; } return s; }
void main(){ if(vP.y<uCut) discard; vec3 N=normalize(vN),E=normalize(vE); float ndv=abs(dot(N,E));
 float f=fil(vP*uFS+uFlow*uT);
 float w = uMode<.5 ? pow(1.-ndv,2.) : pow(ndv,1.6);
 float yf = mix(1.,clamp(1.-(vP.y-uYF.x)/uYF.y,0.,1.)*clamp((vP.y-uYF.z)/uYF.w,0.,1.),step(.001,uYF.y));
 if(uRing.y>0.){ float rr=length(vP.xy); yf*=pow(clamp(1.-abs(rr-uRing.x)/uRing.y,0.,1.),1.5); }
 float a=uA*yf*clamp(w*.75+f*(.22+.9*w),0.,1.);
 vec3 c=uA*yf*(uC*w*.85+mix(uC,vec3(1.,.97,1.),.65)*f*(.25+1.1*w));
 gl_FragColor=vec4(c,a); }`;
function plasmaMat(o = {}) {
  return new THREE.ShaderMaterial({
    uniforms: { uT: { value: 0 }, uA: { value: 1 }, uMode: { value: o.mode ?? 0 }, uOct: { value: o.mobile ? 2 : 3 }, uFS: { value: o.fs ?? 2.2 }, uC: { value: new THREE.Color(o.color ?? 0x8a52ff) }, uFlow: { value: new THREE.Vector3(...(o.flow ?? [0, 0, 0])) }, uCut: { value: o.cut ?? -1e9 }, uYF: { value: new THREE.Vector4(...(o.yf ?? [0, 0, 0, 1])) }, uRing: { value: new THREE.Vector2(...(o.ring ?? [0, 0])) } },
    vertexShader: PL_VS, fragmentShader: PL_FS, ...PM, depthTest: o.depthTest ?? false, side: THREE.DoubleSide
  });
}

// 共用頂點 shader（子彈頭、漩渦盤）
const MT_VS = `varying vec3 vN; varying vec3 vE; varying vec3 vP; varying vec3 vUp; ${EYE}
void main(){ vP=position; vN=normalMatrix*normal; vUp=normalize(normalMatrix*vec3(0.,1.,0.)); vec4 mv=modelViewMatrix*vec4(position,1.); vE=eyeOf(mv); gl_Position=projectionMatrix*mv; }`;
// 白熱高溫核（子彈頭）
const HOT_FS = `varying vec3 vN; varying vec3 vE; varying vec3 vP; varying vec3 vUp; uniform float uA;
void main(){ float ndv=clamp(abs(dot(normalize(vN),normalize(vE))),0.,1.); vec3 c=mix(vec3(.62,.4,1.),vec3(1.,.98,1.),smoothstep(.15,.7,ndv)); float a=smoothstep(0.,.45,ndv)*uA; gl_FragColor=vec4(c*a*1.2,a); }`;
function hotMat() { return new THREE.ShaderMaterial({ uniforms: { uA: { value: 1 } }, vertexShader: MT_VS, fragmentShader: HOT_FS, ...PM, depthTest: true }); }

// 漩渦盤：螺旋電漿條紋
const VX_FS = `uniform float uT; uniform float uA; uniform float uRot; uniform float uOct; varying vec3 vN; varying vec3 vE; varying vec3 vP; varying vec3 vUp; ${NOISE}
void main(){ float r=length(vP.xy); float an=atan(vP.y,vP.x);
 float s=an*3./6.2832+log(max(r,.02))*1.35-uRot; float st=1.-abs(fract(s)*2.-1.);
 vec3 q=vec3(cos(an-uRot*2.1+log(r)*2.)*r*4.,sin(an-uRot*2.1+log(r)*2.)*r*4.,uT*.6);
 float n=vn(q*1.7); float fl=pow(1.-abs(n*2.-1.),14.); if(uOct>2.5){ float n2=vn(q*3.9+3.); fl+=.6*pow(1.-abs(n2*2.-1.),16.); }
 float band=pow(st,3.)*(.55+.45*vn(q*.8+7.));
 float rim=smoothstep(1.,.78,r)*smoothstep(.0,.12,r); float core=exp(-r*r*30.);
 vec3 c=vec3(.36,.2,.85)*band*.8+vec3(.85,.75,1.)*fl*(.5+band)+vec3(1.,.97,1.)*core*.9;
 float a=clamp(band*.8+fl*.5+core,0.,1.)*rim+core*.5; a*=uA; gl_FragColor=vec4(c*rim*uA+vec3(1.)*core*uA*.3,min(a,1.)); }`;
function vortexMat(mobile) { return new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uA: { value: 1 }, uRot: { value: 0 }, uOct: { value: mobile ? 2 : 3 } }, vertexShader: MT_VS, fragmentShader: VX_FS, ...PM, depthTest: false, side: THREE.DoubleSide }); }

function disposeAll(o) { o.traverse(m => { if (m.geometry) m.geometry.dispose(); if (m.material) m.material.dispose(); }); }
const _q = new THREE.Quaternion(), _v = new THREE.Vector3();
function localDir(obj, d) { obj.updateWorldMatrix(true, false); obj.getWorldQuaternion(_q).invert(); return _v.copy(d).applyQuaternion(_q).normalize(); }
function api(obj, update) { return { obj, update, dispose() { obj.removeFromParent(); disposeAll(obj); } }; }
const PURP = [0.55, 0.3, 1.0];

// 由原點往外的放射閃電＋火花（爆炸、漩渦收尾、天雷落點共用）
function burst(rib, gl, seed, t, o) {
  const { n, len, w, dur, mob } = o; const e = clamp(t / dur, 0, 1); if (e >= 1) return;
  const k = Math.floor(t * 22), fall = Math.pow(1 - e, 1.3);
  for (let i = 0; i < n; i++) {
    const rs = RNG(seed, i); const d = unit(rs); if (o.up) d[1] = Math.abs(d[1]) * 0.6 + 0.1;
    const L = len * (0.6 + 0.55 * rs()) * (0.55 + 0.45 * sstep(0, 0.12, e) + 0.15 * e);
    const rc = RNG(seed, i, k >> 1), rf = RNG(seed, i, k, 9);
    strike(rib, rc, rf, [d[0] * 0.05, d[1] * 0.05, d[2] * 0.05], [d[0] * L, d[1] * L, d[2] * L], { lv: mob ? 4 : 5, ro: 0.3, w0: w, w1: w * 0.25, b0: 1.6 * fall, b1: 0.25 * fall, br: mob ? 1 : 2, sp: 1.0, bl: 0.4, grow: sstep(0, 0.09, e) }, mob ? 1 : 2);
  }
  const ns = o.sparks;
  for (let i = 0; i < ns; i++) {
    const rs = RNG(seed, 500 + i); const d = unit(rs); const sp = (1.2 + 2.4 * rs()) * len; const kk = 3;
    const tt = t * (0.8 + 0.4 * rs()); const s = (1 - Math.exp(-kk * tt)) / kk;
    const x = d[0] * sp * s, y = d[1] * sp * s - 0.6 * tt * tt, z = d[2] * sp * s; const ve = Math.exp(-kk * tt);
    const b = (1 - e) * (0.7 + 0.6 * rs()); if (b <= 0.02) continue;
    rib.spark(x, y, z, d[0] * ve, d[1] * ve - 1.2 * tt, d[2] * ve, 0.08 * len, 0.012 * len, b * 1.6);
  }
}

// ================== 1. 元素物件：雷電漿球 ==================
// 刺眼的白紫電漿核心（真 3D：沿視線穿過球體取前／中／後三層電流紋，側面看也一樣）＋往四面八方亂竄、每 0.04 秒重新長的 3D 分岔閃電
// ＋紫色光暈；環境：空氣中細小電火花閃點、偶爾一條小電弧打到旁邊空氣、淡淡電離紫霧。飛行時往 -dir 拖尾。
const CORE_VS = `varying vec3 vP; varying vec3 vD;
void main(){ vP=position; vec4 mv=modelViewMatrix*vec4(position,1.); mat4 iv=inverse(modelViewMatrix);
 vD = projectionMatrix[2][3]==0. ? normalize((iv*vec4(0.,0.,-1.,0.)).xyz) : normalize(position-(iv*vec4(0.,0.,0.,1.)).xyz);
 gl_Position=projectionMatrix*mv; }`;
const CORE_FS = `uniform float uT; uniform float uJ; uniform float uA; uniform float uOct; varying vec3 vP; varying vec3 vD; ${NOISE}
vec2 bolts(vec3 q){ vec3 w=q+.9*vec3(vn(q*1.6+uJ),vn(q*1.6+5.2-uJ),vn(q*1.6+9.1+uJ*.7)); vec2 s=vec2(0.); float a=1.;
 for(int i=0;i<3;i++){ if(float(i)>=uOct) break; float n=vn(w); float rd=1.-abs(n*2.-1.); s+=a*vec2(pow(rd,24.),pow(rd,6.)); w=w*2.2+vec3(1.3,7.1,4.2); a*=.6; } return s; }
mat3 ry(float a){float c=cos(a),s=sin(a);return mat3(c,0,s,0,1,0,-s,0,c);}
void main(){ vec3 d=normalize(vD); vec3 p0=normalize(vP); float tl=max(-2.*dot(p0,d),0.); vec3 pm=p0+d*tl*.5, p1=p0+d*tl;
 float dm=length(pm); mat3 M=ry(uT*.8); vec3 fl=vec3(0.,-uT*.5,0.);
 vec2 f0=bolts(M*p0*2.3+fl), f1=bolts(M*pm*2.3+fl+3.1), f2=bolts(M*p1*2.3+fl);
 float core=exp(-dm*dm*16.), thick=tl*.5;
 vec3 body=mix(vec3(.07,.02,.2),vec3(.26,.1,.6),thick);
 vec3 c=body+vec3(.55,.32,1.)*(f0.y*.45+f1.y*.3+f2.y*.25)+vec3(.85,.8,1.)*(f0.x*.9+f1.x*.6)+vec3(.62,.5,1.)*f2.x*.55
   +vec3(1.,.96,1.)*core*core*1.1+vec3(.78,.58,1.)*core*.5;
 float a=clamp(.55+.45*thick+core,0.,1.)*smoothstep(0.,.25,thick+.05)*uA;
 gl_FragColor=vec4(c*uA,a); }`;
export function createOrb(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const rig = new THREE.Group(); obj.add(rig);
  const CR = 0.085;                                                     // 電漿核心半徑；電弧可竄到半徑約 0.5
  const back = new Glows(10, { order: 0 }); rig.add(back.mesh);        // 光暈＋電離紫霧
  const coreMat = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uJ: { value: 0 }, uA: { value: 1 }, uOct: { value: mob ? 2 : 3 } }, vertexShader: CORE_VS, fragmentShader: CORE_FS, ...PM, depthTest: false });
  const core = new THREE.Mesh(new THREE.SphereGeometry(1, mob ? 24 : 32, mob ? 16 : 22), coreMat); core.renderOrder = 2; rig.add(core);
  const trail = new Ribbons(200, { order: 1, coreW: 0, haloA: 0.5, halo: 0x7a48ff, depthTest: false }); rig.add(trail.mesh);
  const rib = new Ribbons(mob ? 4200 : 9000, { order: 3, depthTest: false }); rig.add(rib.mesh);
  const fr = new Glows(48, { order: 4 }); rig.add(fr.mesh);
  const UP = new THREE.Vector3(0, 1, 0);
  function update(t, dt, state = {}) {
    const fly = !!state.flying, heat = state.heat ?? 0.3;
    if (fly && state.dir) rig.quaternion.setFromUnitVectors(UP, localDir(obj, state.dir)); else rig.quaternion.identity();
    rib.begin(); trail.begin(); fr.begin(); back.begin();
    const kj = Math.floor(t * 25);                                     // 每 0.04 秒重新長一次
    const flick = 0.82 + 0.18 * H(1, kj) + 0.1 * Math.sin(t * 37), jit = 1 + 0.07 * (H(2, kj) - 0.5) + 0.04 * Math.sin(t * 23);
    core.scale.setScalar(CR * jit); coreMat.uniforms.uT.value = t; coreMat.uniforms.uJ.value = kj * 0.37;
    // 往四面八方亂竄的閃電
    const NA = Math.round((mob ? 5 : 22) * (0.8 + 0.4 * heat))   /* 使用者：雷要更多更密 */, bri = (0.85 + 0.4 * heat) * flick;
    for (let i = 0; i < NA; i++) {
      const rc = RNG(i, kj, 3), rf = RNG(i, kj, Math.floor(t * 50));
      let d = unit(rc); if (fly) d = norm([d[0] * 0.8, d[1] * 0.8 - 1.1, d[2] * 0.8]);
      const long = rc() < 0.45; const len = (long ? 0.5 + 0.35 * rc() : 0.24 + 0.2 * rc()) * (fly ? 1.5 : 1) * (0.9 + 0.3 * heat);
      const st = [d[0] * CR * 0.55, d[1] * CR * 0.55, d[2] * CR * 0.55];
      const r = unit(rc); const od = norm([d[0] + r[0] * 0.8, d[1] + r[1] * 0.8, d[2] + r[2] * 0.8]);
      const R0 = CR * 0.9 + len, en = [od[0] * R0, od[1] * R0, od[2] * R0];
      const b = bri * (0.7 + 0.3 * rc());
      strike(rib, rc, rf, st, en, { lv: mob ? 4 : 5, ro: 0.42, w0: 0.034, w1: 0.008, b0: 1.9 * b, b1: 0.35 * b, br: mob ? 1 : 3, sp: 1.3, bl: 0.5 }, mob ? 1 : 2);
      fr.add(d[0] * CR * 0.95, d[1] * CR * 0.95, d[2] * CR * 0.95, 0.06, 0.6, 0.4, 1, 0.3 * b, 0.6 * b);
    }
    // 環境：空氣中細小電火花閃點（各自短暫亮一下）
    const NS = mob ? 4 : 18;
    for (let j = 0; j < NS; j++) {
      const P = 0.45 + 0.5 * H(j, 40), ph0 = t / P + H(j, 41), k = Math.floor(ph0), ph = ph0 - k; if (ph > 0.16) continue;
      const rs = RNG(j, k, 42); const d = unit(rs); const rr = 0.3 + 0.35 * rs(); const f = Math.sin(ph / 0.16 * Math.PI);
      const x = d[0] * rr, y = d[1] * rr - (fly ? 0.2 : 0), z = d[2] * rr;
      fr.add(x, y, z, 0.035 + 0.02 * rs(), 0.65, 0.45, 1, 0.5 * f, 1.1 * f);
      if (rs() < 0.5) rib.spark(x, y, z, d[0], d[1] + (fly ? -1 : 0), d[2], 0.03, 0.007, 1.2 * f);
    }
    // 環境：偶爾一條小電弧打到旁邊空氣（不連核心）
    for (let j = 0; j < (mob ? 0 : 2); j++) {
      const P = 0.55 + 0.3 * j, ph0 = t / P + 0.3 * j, k = Math.floor(ph0), ph = ph0 - k; if (ph > 0.14) continue;
      const rc = RNG(60, j, k), rf = RNG(61, j, Math.floor(t * 50)); const d = unit(rc), rr = 0.36 + 0.2 * rc();
      const a = [d[0] * rr, d[1] * rr, d[2] * rr], e = unit(rc), L = 0.12 + 0.1 * rc(), f = 1 - ph / 0.14;
      strike(rib, rc, rf, a, [a[0] + e[0] * L, a[1] + e[1] * L, a[2] + e[2] * L], { lv: 4, ro: 0.4, w0: 0.016, w1: 0.006, b0: 1.3 * f, b1: 0.6 * f, br: 1, sp: 1.2, bl: 0.5 }, 1);
    }
    // 飛行拖尾：往 -dir（rig 的 -Y）拖出電流＋寬的紫色電離尾
    if (fly) {
      for (let j = 0; j < (mob ? 2 : 3); j++) {
        const rc = RNG(90, j, kj), rf = RNG(91, j, Math.floor(t * 50)); const L = 0.8 + 0.5 * rc();
        strike(rib, rc, rf, [0, -CR * 0.5, 0], [(rc() - .5) * 0.35, -L, (rc() - .5) * 0.35], { lv: mob ? 5 : 6, ro: 0.24, w0: 0.028, w1: 0.004, b0: 1.4, b1: 0.05, br: 1, sp: 0.8, bl: 0.35 }, 1);
      }
      trail.line(jag(RNG(95, Math.floor(t * 10)), RNG(96, Math.floor(t * 20)), [0, 0, 0], [0, -1.2, 0], 4, 0.08, 2), CR * 1.3, 0.03, 1.1, 0.0);
    }
    // 核心強光、紫色光暈、淡淡的電離紫霧（幾團慢慢飄的軟光）
    fr.add(0, 0, 0, CR * 1.1 * jit, 0.5, 0.4, 0.8, 0.3 * flick, 0.8 * flick);
    back.add(0, 0, 0, CR * (3.4 + 0.6 * heat) * jit, PURP[0] * 0.5, PURP[1] * 0.5, PURP[2] * 0.5, 0.26, 0);
    for (let j = 0; j < (mob ? 3 : 6); j++) {
      const a = H(j, 70) * 6.28 + t * (0.3 + 0.2 * H(j, 71)), y = (H(j, 72) - 0.5) * 0.5 + 0.06 * Math.sin(t * 0.9 + j), rr = 0.3 + 0.15 * H(j, 73);
      back.add(Math.cos(a) * rr, y - (fly ? 0.3 : 0), Math.sin(a) * rr, 0.34 + 0.14 * H(j, 74), 0.075, 0.04, 0.16, 0.07, 0);
    }
    rib.end(); trail.end(); fr.end(); back.end();
    return true;
  }
  return api(obj, update);
}

// ================== 2. 子彈：雷射電光彈 ==================
export function createBolt(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const rig = new THREE.Group(); obj.add(rig);
  const halo = new Ribbons(120, { order: 1, coreW: 0, haloA: 0.5, halo: 0x7446ff, depthTest: false }); rig.add(halo.mesh);
  const rib = new Ribbons(mob ? 900 : 2000, { order: 3, depthTest: false }); rig.add(rib.mesh);
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.05, 16, 10), hotMat()); head.scale.set(1.7, 0.85, 0.85); head.renderOrder = 4; rig.add(head);
  const gl = new Glows(8, { order: 5 }); rig.add(gl.mesh);
  const X = new THREE.Vector3(1, 0, 0); const D0 = (opts.dir ?? new THREE.Vector3(1, 0, 0)).clone();
  function update(t, dt, state = {}) {
    rig.quaternion.setFromUnitVectors(X, localDir(obj, state.dir ?? D0));
    rib.begin(); halo.begin(); gl.begin();
    const Lc = 1.15;
    // 寬的電離尾（帶 alpha，亮背景也看得到紫色）
    halo.line(jag(RNG(1, Math.floor(t * 12)), RNG(2, Math.floor(t * 30)), [0, 0, 0], [-Lc * 0.95, 0, 0], 4, 0.05, 2), 0.1, 0.012, 0.9, 0.0);
    // 白色主光束（幾乎直線，細微抖動）
    rib.line(jag(RNG(3, Math.floor(t * 16)), RNG(4, Math.floor(t * 40)), [0.03, 0, 0], [-Lc * 0.8, 0, 0], 5, 0.1, 2), 0.038, 0.006, 1.9, 0.05);
    // 纏繞的鋸齒電流
    for (let j = 0; j < (mob ? 2 : 4); j++) {
      const rc = RNG(10, j, Math.floor(t * 16 + j * 0.37)), rf = RNG(11, j, Math.floor(t * 40));
      const L = Lc * (0.7 + 0.35 * rc()), ey = (rc() - .5) * 0.36, ez = (rc() - .5) * 0.36;
      strike(rib, rc, rf, [0, 0, 0], [-L, ey, ez], { lv: mob ? 5 : 6, ro: 0.27, w0: 0.026, w1: 0.004, b0: 1.4, b1: 0.05, br: mob ? 1 : 2, sp: 0.9, bl: 0.3 }, 1);
    }
    // 往外甩的電火花
    for (let j = 0; j < (mob ? 6 : 14); j++) {
      const P = 0.22 + 0.15 * H(j, 5), ph0 = t / P + H(j, 6), k = Math.floor(ph0), ph = ph0 - k, rs = RNG(j, k, 7);
      const x0 = -rs() * Lc * 0.7, d = unit(rs); d[0] = d[0] * 0.3 - 0.6; const sp = 0.4 + 0.5 * rs();
      rib.spark(x0 + d[0] * sp * ph, d[1] * sp * ph, d[2] * sp * ph, d[0], d[1], d[2], 0.04, 0.008, (1 - ph) * 1.2);
    }
    const pu = 1 + 0.08 * Math.sin(t * 40);
    gl.add(0, 0, 0, 0.5 * pu, PURP[0] * 0.8, PURP[1] * 0.8, PURP[2] * 0.8, 0.45, 0);
    gl.add(0.01, 0, 0, 0.24 * pu, 0.9, 0.8, 1, 0.65, 1.5);
    rib.end(); halo.end(); gl.end();
    return true;
  }
  return api(obj, update);
}

// ================== 3. 命中爆炸（0.5 秒） ==================
export function createExplosion(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, DUR = opts.dur ?? 0.5, seed = opts.seed ?? 7;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const gl0 = new Glows(2, { order: 0 }); obj.add(gl0.mesh);
  // V0.1.28：拿掉半透明紫色電漿球殼（使用者不喜歡的「電漿燈」）；份量改由立體管狀電弧＋小一點的紫色體積光撐
  const rib = new Ribbons(mob ? 5200 : 11000, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = new Glows(4, { order: 4 }); obj.add(gl.mesh);
  function update(t) {
    const e = clamp(t / DUR, 0, 1); autoNear(obj, opts); rib.begin(); gl.begin(); gl0.begin();
    autoNear(obj, opts);
    burst(rib, gl, seed, t, { n: mob ? 8 : 22, len: 1.25, w: 0.05, dur: DUR, mob, sparks: mob ? 12 : 70 });
    const f = Math.exp(-t * 25);   // 白閃 ≤ 0.1 秒
    gl0.add(0, 0, 0, 1.3 * (0.7 + 0.3 * e), PURP[0], PURP[1], PURP[2], 0.22 * (1 - e), 0);
    gl.add(0, 0, 0, 0.6 * (0.5 + 0.5 * f), 0.85, 0.75, 1, 0.6 * f + 0.08 * (1 - e), 1.2 * f);
    rib.end(); gl.end(); gl0.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 4. 大範圍爆發（1 秒，地面電漿衝擊環） ==================
// 原點＝地面中心；衝擊環沿地面往外擴到半徑約 2.2，環上竄出閃電往外與往下劈到地面
export function createNova(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, DUR = opts.dur ?? 1.0, seed = opts.seed ?? 21, RMAX = 2.2;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const gl0 = new Glows(2, { order: 0 }); obj.add(gl0.mesh);
  const dome = new THREE.Mesh(new THREE.SphereGeometry(1, mob ? 20 : 32, mob ? 8 : 12, 0, Math.PI * 2, 0, Math.PI / 2), plasmaMat({ mobile: mob, fs: 2.6 })); dome.renderOrder = 1; obj.add(dome);
  // V0.1.28：地面的平面電漿環 → 立體環管（torus），側面看也有厚度
  const band = new THREE.Mesh(new THREE.TorusGeometry(0.93, 0.09, mob ? 6 : 8, mob ? 40 : 64), plasmaMat({ mobile: mob, fs: 4.0, mode: 0 })); band.rotation.x = -Math.PI / 2; band.position.y = 0.05; band.renderOrder = 1; obj.add(band);
  const wall = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 1, mob ? 32 : 48, 1, true), plasmaMat({ mobile: mob, fs: 3.2, mode: 0, yf: [-0.5, 1.0, -0.5, 0.06], flow: [0, -1, 0] })); wall.renderOrder = 1; obj.add(wall);
  const rib = new Ribbons(mob ? 6500 : 14000, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = new Glows(4, { order: 4 }); obj.add(gl.mesh);
  function update(t) {
    const e = clamp(t / DUR, 0, 1); autoNear(obj, opts); rib.begin(); gl.begin(); gl0.begin();
    const R = 0.15 + (RMAX - 0.15) * (1 - Math.pow(1 - e, 2.4)), A = sstep(0, 0.05, e) * Math.pow(1 - e, 1.1);
    dome.scale.set(R, R * 0.55, R); dome.material.uniforms.uT.value = t * 2; dome.material.uniforms.uA.value = 0.45 * A;
    const WH = 0.5 * (1 - 0.5 * e); wall.scale.set(R, WH, R); wall.position.y = WH / 2; wall.material.uniforms.uT.value = t * 3; wall.material.uniforms.uA.value = 1.0 * A;
    band.scale.set(R, R, 1 + 0.5 * R); band.material.uniforms.uT.value = t * 3; band.material.uniforms.uA.value = 1.3 * A;
    const k = Math.floor(t * 20), kc = Math.floor(t * 10);
    // 波前的電環（兩三圈不規則的閃電環）
    for (let j = 0; j < (mob ? 1 : 3); j++) rib.ring(RNG(seed, j, kc), RNG(seed, j, k, 1), 0, 0.04 + j * 0.05, 0, R * (1 - j * 0.03), mob ? 16 : 34, mob ? 1 : 2, 0.35, 0.034, 1.4 * A, false, 0.08);
    // 從環往外竄出的閃電（往外＋略往上，再垂到地面）
    const NB = mob ? 9 : 26;
    for (let i = 0; i < NB; i++) {
      const rc = RNG(seed, 100 + i, kc), rf = RNG(seed, 100 + i, k); const a = (i + rc() * 0.8) / NB * 6.2832, L = 0.35 + 0.5 * rc();
      const c = Math.cos(a), s = Math.sin(a), up = 0.1 + rc() * 0.75;
      strike(rib, rc, rf, [c * R, 0.08, s * R], [c * (R + L), up, s * (R + L)], { lv: mob ? 4 : 5, ro: 0.32, w0: 0.03, w1: 0.008, b0: 1.3 * A, b1: 0.3 * A, br: mob ? 1 : 2, sp: 1.0, bl: 0.45 }, 1);
    }
    for (let i = 0; i < (mob ? 10 : 20); i++) {
      const rc = RNG(seed, 200 + i, k >> 1), rf = RNG(seed, 200 + i, k); const a = rc() * 6.2832, h = (0.5 + 0.8 * rc()) * (1 - 0.45 * e);
      const c = Math.cos(a), s = Math.sin(a), lean = (rc() - 0.3) * 0.4;
      strike(rib, rc, rf, [c * R, 0.02, s * R], [c * (R + lean), h, s * (R + lean)], { lv: mob ? 4 : 5, ro: 0.3, w0: 0.026, w1: 0.006, b0: 1.3 * A, b1: 0.2 * A, br: 1, sp: 1.0, bl: 0.4 }, 1);
    }
    // 往內通往中心的放射電流（地面上）＋地面裂痕閃電
    const NC = mob ? 6 : 20;
    for (let i = 0; i < NC; i++) {
      const rc = RNG(seed, 300 + i, kc >> 1), rf = RNG(seed, 300 + i, k); const a = (i + rc()) / NC * 6.2832;
      strike(rib, rc, rf, [0, 0.02, 0], [Math.cos(a) * R * 0.97, 0.02, Math.sin(a) * R * 0.97], { lv: mob ? 4 : 5, ro: 0.3, flat: true, w0: 0.018, w1: 0.026, b0: 0.45 * A, b1: 1.1 * A, br: mob ? 1 : 2, sp: 0.9, bl: 0.3 }, 1);
    }
    // 地面火花（沿地面往外噴）
    for (let i = 0; i < (mob ? 16 : 40); i++) {
      const rs = RNG(seed, 600 + i); const a = rs() * 6.2832, sp = RMAX * (0.8 + 0.6 * rs()), tt = t * (0.7 + 0.5 * rs());
      const r = sp * (1 - Math.exp(-2.6 * tt)) / 2.6 * 2.4, vy = 1.2 * rs(), y = Math.max(0, vy * tt - 2 * tt * tt);
      const b = (1 - e) * 1.3; rib.spark(Math.cos(a) * r, y + 0.02, Math.sin(a) * r, Math.cos(a), vy - 4 * tt, Math.sin(a), 0.08, 0.014, b);
    }
    const f = Math.exp(-t * 7);
    gl0.add(0, 0.2, 0, 2.2 * (0.5 + 0.5 * e), PURP[0], PURP[1], PURP[2], 0.22 * A, 0);
    gl.add(0, 0.12, 0, 1.0 * (0.4 + 0.6 * f), 0.85, 0.75, 1, 0.8 * f + 0.12 * A, 1.5 * f);
    rib.end(); gl.end(); gl0.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 5. 雷柱（2 秒，高約 3） ==================
// 原點＝地面落點。從天而降的粗主閃電＋周圍纏繞的細電弧＋電漿柱體積＋落點電環
export function createPillar(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, DUR = opts.dur ?? 2.0, HT = opts.height ?? 3.0, seed = opts.seed ?? 33;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const gl0 = new Glows(3, { order: 0 }); obj.add(gl0.mesh);
  const col = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.3, HT + 0.4, mob ? 18 : 28, 1, true), plasmaMat({ mobile: mob, mode: 1, fs: 3.4, flow: [0, -2.5, 0], yf: [(HT + 0.4) / 2 - 0.9, 0.9, -(HT + 0.4) / 2, 0.15] }));
  col.position.y = (HT + 0.4) / 2; col.renderOrder = 1; obj.add(col);
  // V0.1.28：落點的平面電漿圓盤 → 壓扁的立體半球（有高度）
  const disk = new THREE.Mesh(new THREE.SphereGeometry(0.9, mob ? 20 : 32, mob ? 5 : 8, 0, Math.PI * 2, 0, Math.PI / 2), plasmaMat({ mobile: mob, mode: 0, fs: 3.0 })); disk.position.y = 0.01; disk.renderOrder = 1; obj.add(disk);
  const rib = new Ribbons(mob ? 7500 : 16000, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = new Glows(4, { order: 4 }); obj.add(gl.mesh);
  function update(t) {
    const A = sstep(0, 0.07, t) * (1 - sstep(DUR - 0.45, DUR, t)); const grow = clamp(t / 0.09, 0, 1);
    autoNear(obj, opts); rib.begin(); gl.begin(); gl0.begin();
    const k = Math.floor(t * 30), kc = Math.floor(t * 9), top = HT + 0.3;
    col.material.uniforms.uT.value = t; col.material.uniforms.uA.value = 0.38 * A * grow;
    disk.material.uniforms.uT.value = t * 2; disk.material.uniforms.uA.value = 0.8 * A; { const k = 0.7 + 0.3 * sstep(0, 0.3, t); disk.scale.set(k, k * 0.28, k); }
    const fl = 0.85 + 0.15 * H(5, Math.floor(t * 20));
    // 主閃電（粗、亮、由上往下長）
    let rc = RNG(seed, 1, kc), rf = RNG(seed, 2, k);
    const tx = (rc() - .5) * 0.3, tz = (rc() - .5) * 0.3;
    strike(rib, rc, rf, [tx, top, tz], [0, 0, 0], { lv: mob ? 6 : 7, ro: 0.12, fa: 0.68, fi: 3, w0: 0.075, w1: 0.1, b0: 2.0 * A * fl, b1: 2.2 * A * fl, br: mob ? 3 : 5, sp: 0.9, bl: 0.18, grow }, 2);
    // 周圍的細閃電（平行往下、各自閃爍）
    const NS = mob ? 5 : 18;
    for (let j = 0; j < NS; j++) {
      const P = 0.18 + 0.1 * H(j, 3), ph0 = t / P + H(j, 4), kk = Math.floor(ph0), ph = ph0 - kk;
      const r2 = RNG(seed, 10 + j, kk), f2 = RNG(seed, 30 + j, k); const a = r2() * 6.28, rr = 0.15 + 0.4 * r2();
      const y0 = top * (0.5 + 0.5 * r2()), y1 = top * 0.15 * r2();
      const b = (ph < 0.6 ? 1 : (1 - ph) / 0.4) * A;
      strike(rib, r2, f2, [Math.cos(a) * rr, y0, Math.sin(a) * rr], [Math.cos(a + 1) * rr * 1.3, y1, Math.sin(a + 1) * rr * 1.3], { lv: mob ? 5 : 6, ro: 0.2, w0: 0.024, w1: 0.012, b0: 1.3 * b, b1: 1.0 * b, br: 3, sp: 1.0, bl: 0.22, grow }, 1);
    }
    // 纏繞主柱的螺旋電弧
    for (let j = 0; j < (mob ? 2 : 3); j++) {
      const r2 = RNG(seed, 50 + j, Math.floor(t * 12)), f2 = RNG(seed, 60 + j, k); const B = [];
      const y0 = (t * 1.2 + j / 3) % 1 * top * 0.7, len = top * (0.35 + 0.2 * H(j, 9));
      for (let m = 0; m <= 10; m++) { const s = m / 10, a = s * 7 + t * 7 + j * 2.1, rr = 0.2 + 0.08 * Math.sin(s * 9 + t * 4); B.push(Math.cos(a) * rr, Math.min(top, y0 + s * len), Math.sin(a) * rr); }
      rib.line(polyJag(r2, f2, B, mob ? 1 : 2, 0.3), 0.018, 0.018, 1.0 * A * grow, 1.0 * A * grow);
    }
    // 落點電環＋地面放射電流
    rib.ring(RNG(seed, 70, kc), RNG(seed, 71, k), 0, 0.03, 0, 0.78 * (0.7 + 0.3 * sstep(0, 0.3, t)), mob ? 20 : 30, 2, 0.3, 0.032, 1.3 * A);
    for (let j = 0; j < (mob ? 5 : 9); j++) {
      const r2 = RNG(seed, 80 + j, kc), f2 = RNG(seed, 90 + j, k); const a = (j + r2()) / (mob ? 5 : 9) * 6.28, L = 0.5 + 0.45 * r2();
      strike(rib, r2, f2, [0, 0.03, 0], [Math.cos(a) * L, 0.03, Math.sin(a) * L], { lv: 4, ro: 0.3, flat: true, w0: 0.024, w1: 0.008, b0: 1.2 * A, b1: 0.3 * A, br: 1, sp: 0.9, bl: 0.35 }, 1);
    }
    // 地面往上噴的電火花
    for (let j = 0; j < (mob ? 14 : 32); j++) {
      const P = 0.4 + 0.3 * H(j, 11), ph0 = t / P + H(j, 12), kk = Math.floor(ph0), ph = ph0 - kk, rs = RNG(j, kk, 13);
      const a = rs() * 6.28, hs = 0.8 + 1.4 * rs(), vy = 1.2 + 2 * rs(), tt = ph * P;
      const x = Math.cos(a) * hs * tt, z = Math.sin(a) * hs * tt, y = vy * tt - 4 * tt * tt; if (y < 0) continue;
      rib.spark(x, y, z, Math.cos(a) * hs, vy - 8 * tt, Math.sin(a) * hs, 0.03, 0.012, (1 - ph) * 1.4 * A);
    }
    gl0.add(0, top * 0.5, 0, top * 0.75, PURP[0] * 0.8, PURP[1] * 0.8, PURP[2] * 0.8, 0.25 * A, 0);
    gl0.add(0, 0.1, 0, 1.6, PURP[0], PURP[1], PURP[2], 0.4 * A, 0);
    const imp = Math.exp(-Math.max(0, t - 0.08) * 6);
    gl.add(0, 0.1, 0, 0.6 + 0.4 * imp, 0.9, 0.8, 1, (0.5 + 0.4 * imp) * A, (0.5 + imp) * A * fl);
    rib.end(); gl.end(); gl0.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 6. 雷之漩渦（2.8 秒） ==================
// 漩渦平面＝本地 XY（面向 +Z），中心往 -Z 凹成漏斗；遊戲可旋轉 obj 改方向
export function createVortex(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, DUR = opts.dur ?? 2.8, RMAX = opts.radius ?? 1.4, seed = opts.seed ?? 51;
  const T1 = DUR - 0.42, T2 = DUR - 0.28, FD = 1.3;   // V0.1.28：漏斗加深（側面看是立體漏斗）     // 開始塌縮、爆開；FD＝漏斗深度
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const gl0 = new Glows(2, { order: 0 }); obj.add(gl0.mesh);
  const dg = new THREE.RingGeometry(0.0, 1, mob ? 40 : 56, mob ? 7 : 10); const pa = dg.attributes.position;
  for (let i = 0; i < pa.count; i++) { const r = Math.hypot(pa.getX(i), pa.getY(i)); pa.setZ(i, -FD * Math.pow(1 - r, 2)); }
  dg.computeVertexNormals();
  const disk = new THREE.Mesh(dg, vortexMat(mob)); disk.renderOrder = 1; obj.add(disk);
  const disk2 = new THREE.Mesh(dg, disk.material); disk2.renderOrder = 1; obj.add(disk2);   // V0.1.28：第二層反向往前凸的漏斗 → 側面、俯視都是雙錐的立體渦
  const rib = new Ribbons(mob ? 7000 : 15000, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = new Glows(30, { order: 4 }); obj.add(gl.mesh);
  function update(t) {
    autoNear(obj, opts); rib.begin(); gl.begin(); gl0.begin();
    const k = Math.floor(t * 30), kc = Math.floor(t * 10);
    const pre = clamp(t / T1, 0, 1), col = clamp((t - T1) / (T2 - T1), 0, 1), post = clamp((t - T2) / (DUR - T2), 0, 1);
    const R = t < T2 ? RMAX * (1 - 0.55 * pre * pre) * (1 - sstep(0, 1, col) * 0.97) : 0.0001;
    const rot = 1.5 * t + 1.3 * t * t, bright = (0.6 + 0.9 * pre) * (t < T2 ? 1 : 0), fadeIn = sstep(0, 0.25, t);
    disk.scale.set(R, R, R); disk2.scale.set(R * 0.72, R * 0.72, -R * 0.55); disk2.rotation.z = 1.1; disk.material.uniforms.uRot.value = rot * 0.6; disk.material.uniforms.uT.value = t; disk.material.uniforms.uA.value = (0.55 + 0.45 * pre) * fadeIn * (t < T2 ? 1 : 0);
    // 螺旋電弧：一圈圈往中心捲
    const ARMS = mob ? 4 : 8;
    for (let j = 0; j < ARMS; j++) {
      const rc = RNG(seed, j, kc), rf = RNG(seed, j, k, 2); const B = []; const N = mob ? 17 : 24;
      const ofs = (rc() - 0.5) * 0.4, r0 = 0.55 + 0.45 * rc(), r1 = 0.04 + 0.1 * rc();
      for (let m = 0; m <= N; m++) {
        const s = m / N, r = lerp(r0, r1, s), a = j / ARMS * 6.2832 + ofs - rot + Math.log(r) * -2.2;
        B.push(Math.cos(a) * r * R, Math.sin(a) * r * R, (j % 2 ? 0.42 : -1) * FD * Math.pow(1 - r, 2) * R + 0.02);
      }
      const b = bright * fadeIn * (0.75 + 0.25 * H(j, Math.floor(t * 20)));
      rib.line(polyJag(rc, rf, B, mob ? 1 : 3, 0.3), 0.042 * (0.6 + 0.4 * R / RMAX), 0.02, 0.9 * b, 1.9 * b);
      // 每條手臂外側甩出一小段分岔
      const i0 = Math.floor(B.length / 3 * 0.3) * 3; strike(rib, rc, rf, [B[i0], B[i0 + 1], B[i0 + 2]], [B[i0] * 1.35, B[i0 + 1] * 1.35, B[i0 + 2] + (rc() - .5) * 0.3], { lv: 4, ro: 0.3, w0: 0.016, w1: 0.005, b0: 0.9 * b, b1: 0.1, br: 1, sp: 0.9, bl: 0.4 }, 1);
    }
    // 被吸進去的電火花
    if (t < T2) for (let j = 0; j < (mob ? 14 : 30); j++) {
      const P = 0.6 + 0.4 * H(j, 3), ph0 = t / P + H(j, 4), kk = Math.floor(ph0), ph = ph0 - kk, rs = RNG(j, kk, 5);
      const a0 = rs() * 6.28, r = R * (1.15 - ph) * (0.8 + 0.3 * rs()), a = a0 - rot - ph * 3; if (r <= 0.02) continue;
      const x = Math.cos(a) * r, y = Math.sin(a) * r, z = -FD * Math.pow(Math.max(0, 1 - r / Math.max(R, 1e-3)), 2) * R;
      rib.spark(x, y, z, -Math.sin(a) * 0.7 + Math.cos(a) * 0.4, Math.cos(a) * 0.7 + Math.sin(a) * 0.4, 0, 0.06, 0.01, ph * 1.3 * fadeIn);
    }
    // 中心越來越亮
    const cg = t < T2 ? (0.2 + 0.5 * pre + 0.6 * col) : 0;
    gl0.add(0, 0, -FD * R * 0.8, RMAX * 1.7 * Math.max(R / RMAX, 0.3), PURP[0], PURP[1], PURP[2], 0.18 * fadeIn * (t < T2 ? 1 : 1 - post), 0);
    if (t < T2) gl.add(0, 0, -FD * R, 0.25 + 0.45 * cg, 0.85, 0.75, 1, 0.6 * cg, 1.2 * cg);
    // 爆開
    if (t >= T2) {
      const tb = t - T2; burst(rib, gl, seed + 9, tb, { n: mob ? 15 : 24, len: 1.6, w: 0.05, dur: DUR - T2 + 0.02, mob, sparks: mob ? 24 : 50 });
      const f = Math.exp(-tb * 25); gl.add(0, 0, 0, 1.1 * (0.6 + 0.4 * f), 0.9, 0.8, 1, 0.9 * f + 0.1, 2 * f);
    }
    rib.end(); gl.end(); gl0.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 7. 天雷：從斜上方直劈而下 ==================
// 原點＝落點（地面）。0~0.38 秒先導閃電一段段往下探，0.38 秒主回擊（最亮）並設定 landed／呼叫 opts.onLand，
// 之後通道殘光閃爍到 0.75 秒結束（回傳 false）。遊戲可在 landed 時接 createExplosion。
export function createMeteor(opts = {}) { CUR_MOB = !!opts.mobile;
  const mob = !!opts.mobile, seed = opts.seed ?? 71, TL = opts.land ?? 0.38, DUR = opts.dur ?? 0.75;
  const S = opts.from ? [opts.from.x, opts.from.y, opts.from.z] : [-1.6, 6.2, 0.8];
  const BK = opts.branchK ?? 1;   // V0.1.29：主幹很長時（從天上劈下來），分岔、鋸齒照原本的絕對長度
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const gl0 = new Glows(3, { order: 0 }); obj.add(gl0.mesh);
  const trail = new Ribbons(400, { order: 1, coreW: 0, haloA: 0.55, halo: 0x7446ff, depthTest: false }); obj.add(trail.mesh);
  const rib = new Ribbons(mob ? 8000 : 17000, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = new Glows(6, { order: 4 }); obj.add(gl.mesh);
  const res = api(obj, update); res.landed = false;
  function update(t) {
    autoNear(obj, opts); rib.begin(); gl.begin(); gl0.begin(); trail.begin();
    const step = Math.floor(t / 0.032) * 0.032, grow = clamp(step / TL, 0, 1) * 0.92 + (t >= TL ? 0.08 : 0);
    const landed = t >= TL; if (landed && !res.landed) { res.landed = true; opts.onLand?.(); }
    const tr = t - TL, k = Math.floor(t * 30);
    const ret = landed ? 2.6 * Math.exp(-tr * 9) + 1.4 * Math.exp(-Math.abs(tr - 0.16) * 30) + 0.5 * (1 - sstep(0, DUR - TL, tr)) : 0;
    const A = landed ? 1 - sstep(DUR - TL - 0.15, DUR - TL, tr) : 1;
    const ldB = landed ? ret : 0.9 + 0.3 * H(1, k);
    const rcMain = RNG(seed, 1, landed ? Math.floor(tr * 5) * 0 : 0), rf = RNG(seed, 2, k);
    const mainW = landed ? 0.13 * (0.6 + 0.4 * Math.min(1, ret)) : 0.05;
    const P = strike(rib, rcMain, rf, S, [0, 0, 0], { lv: mob ? 6 : 8, ro: 0.15 * Math.max(0.4, BK), fa: 0.72, fi: 3, w0: mainW, w1: mainW * 1.1, b0: ldB * A, b1: ldB * A * 1.1, br: mob ? 2 : 9, sp: 1.0, bl: 0.34 * BK, grow }, mob ? 1 : 2);
    // 通道外的寬紫色電離尾
    const n = P.length / 3, cut = Math.max(2, Math.floor((n - 1) * grow) + 1);
    trail.line(P.slice(0, cut * 3), 0.3 * (landed ? 1.2 : 0.8), 0.35, 0.5 * A, (landed ? 1 : 0.8) * A);
    // 先導尖端的亮頭
    if (!landed) { const i = cut - 1; gl.add(P[i * 3], P[i * 3 + 1], P[i * 3 + 2], 0.55, 0.85, 0.75, 1, 0.7, 1.3); }
    // 雲端的光
    gl0.add(S[0], S[1], S[2], 2.0, PURP[0] * 0.8, PURP[1] * 0.8, PURP[2] * 0.8, 0.3 * A, 0);
    if (landed) {
      burst(rib, gl, seed + 3, tr, { n: mob ? 7 : 20, len: 1.1, w: 0.045, dur: DUR - TL, mob, sparks: mob ? 12 : 80, up: true });
      for (let j = 0; j < (mob ? 5 : 9); j++) {
        const r2 = RNG(seed, 80 + j, Math.floor(t * 12)), f2 = RNG(seed, 90 + j, k); const a = (j + r2()) / 9 * 6.28, L = 0.7 + 0.6 * r2();
        strike(rib, r2, f2, [0, 0.03, 0], [Math.cos(a) * L, 0.03, Math.sin(a) * L], { lv: 4, ro: 0.3, flat: true, w0: 0.03, w1: 0.008, b0: 1.3 * A, b1: 0.3 * A, br: 1, sp: 0.9, bl: 0.35 }, 1);
      }
      const f = Math.exp(-tr * 20);   // 白閃 ≤ 0.1 秒
      gl0.add(0, 0.2, 0, 2.6 * (0.6 + 0.4 * f), PURP[0], PURP[1], PURP[2], 0.35 * A, 0);
      gl.add(0, 0.15, 0, 1.0 * (0.5 + 0.5 * f), 0.9, 0.82, 1, 0.9 * f + 0.08 * A, 2.2 * f);
    }
    rib.end(); gl.end(); gl0.end(); trail.end();
    return t < DUR;
  }
  res.update = update;
  return res;
}
