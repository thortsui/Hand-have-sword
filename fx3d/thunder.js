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
// V0.1.27 PX2：鋸齒折線（ref-vfx-sheet 雷欄位）：n 段直線、轉角左右交錯偏移 → 每個轉角 ≥ 35°；
// 不再用中點位移＋每幀細抖動（那樣看起來是彎曲的麵條／觸手）。形狀由 rc（每 0.05～0.1 秒換一次的種子）決定
function zig(rc, a, b, n, amp = 0.75, flat = false) {
  const dx = b[0] - a[0], dy = b[1] - a[1], dz = b[2] - a[2], L = Math.hypot(dx, dy, dz) || 1e-6, d = [dx / L, dy / L, dz / L];
  let u = Math.abs(d[1]) < 0.9 ? [d[2], 0, -d[0]] : [0, -d[2], d[1]]; u = norm(u); const v = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]];
  const th0 = rc() * 6.2832, P = [a[0], a[1], a[2]]; let side = rc() < 0.5 ? 1 : -1;
  for (let i = 1; i < n; i++) {
    const t = (i + (rc() - 0.5) * 0.45) / n, off = side * (0.22 + 0.26 * rc()) * L / n * amp, th = th0 + (rc() - 0.5) * 1.1;
    let ox = u[0] * Math.cos(th) + v[0] * Math.sin(th), oy = u[1] * Math.cos(th) + v[1] * Math.sin(th), oz = u[2] * Math.cos(th) + v[2] * Math.sin(th);
    if (flat) { oy = 0; const l = Math.hypot(ox, oz) || 1; ox /= l; oz /= l; }
    P.push(a[0] + dx * t + ox * off, a[1] + dy * t + oy * off, a[2] + dz * t + oz * off); side = -side;
  }
  P.push(b[0], b[1], b[2]); return P;
}
// 一道會分岔的閃電。o: lv rough fine w0 w1 b0 b1 br(分岔數) sp(分岔張開) bl(分岔長度比) grow(0..1 由起點長出去) flat
//   o.jag＝true 用舊的中點位移（射擊子彈，使用者認可的樣子）；其餘一律鋸齒折線 zig（o.n 段，預設 6～10）
function strike(rib, rc, rf, a, b, o, depth) {
  let P = o.jag ? jag(rc, rf, a, b, o.lv, o.ro, o.fi ?? 2, o.flat, o.fa ?? 0.56) : zig(rc, a, b, o.n ?? (6 + Math.floor(rc() * 5)), o.amp ?? 1, o.flat);
  const n = P.length / 3; const g = o.grow ?? 1; const cut = g >= 1 ? n : Math.floor((n - 1) * g) + 1;
  if (cut >= 2) { const f = (cut - 1) / (n - 1); rib.line(cut < n ? P.slice(0, cut * 3) : P, o.w0, lerp(o.w0, o.w1, f), o.b0, lerp(o.b0, o.b1, f)); }
  if (depth > 0 && o.br > 0) {
    const d = norm([b[0] - a[0], b[1] - a[1], b[2] - a[2]]), L = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
    for (let k = 0; k < o.br; k++) {
      const f = 0.12 + 0.68 * rc(), i = Math.max(1, Math.min(n - 2, Math.round(f * (n - 1)))); const r = unit(rc); if (o.flat) r[1] = 0;
      const bd = norm([d[0] + r[0] * o.sp, d[1] + r[1] * o.sp, d[2] + r[2] * o.sp]); const bl = L * o.bl * (0.5 + 0.7 * rc());
      const s = [P[i * 3], P[i * 3 + 1], P[i * 3 + 2]]; const e = [s[0] + bd[0] * bl, s[1] + bd[1] * bl, s[2] + bd[2] * bl];
      const u = i / (n - 1);
      strike(rib, rc, rf, s, e, { ...o, n: 3 + Math.floor(rc() * 2), lv: Math.max(2, o.lv - 1), ro: Math.max(o.ro, 0.28), fa: 0.6, w0: lerp(o.w0, o.w1, u) * 0.62, w1: o.w1 * 0.5, b0: lerp(o.b0, o.b1, u) * 0.85, b1: o.b1 * 0.4, br: Math.max(1, o.br - 1), grow: g >= 1 ? 1 : clamp((g - f) / Math.max(0.05, 1 - f) * 1.3, 0, 1) }, depth - 1);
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
const RIB_VS = `attribute vec3 tang; attribute vec4 aw; uniform float uVH; uniform float uWM; varying float vS; varying float vB; varying float vK;
void main(){ vec4 mv=modelViewMatrix*vec4(position,1.); vec3 tv=(modelViewMatrix*vec4(tang,0.)).xyz;
 vec3 e=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):normalize(-mv.xyz); vec3 sd=cross(tv,e); float l=length(sd);
 sd = l>1e-7 ? sd/l : vec3(1.,0.,0.); float sc=length(modelViewMatrix[0].xyz);
 vec4 c0=projectionMatrix*mv; float px=2.*c0.w/(projectionMatrix[1][1]*uVH);
 float hw=aw.y*sc*uWM, hm=max(hw,px*(uWM>1.5?3.:2.2));   // 舊版 1.6 倍；新版細絲 1.15 倍
 mv.xyz+=sd*aw.x*hm; gl_Position=projectionMatrix*mv; vS=aw.x; vK=hw/hm; vB=aw.z*mix(.6,1.,vK); }`;
const RIB_FS = `uniform vec3 uCore; uniform vec3 uHalo; uniform float uCoreW; uniform float uHaloA; uniform vec3 uInk; uniform float uInkA; varying float vS; varying float vB; varying float vK;
// 橫切面漸層：中心白熱 → 中段亮色 → 邊緣飽和的元素色（紫／橘），一眼看得出「中間白、邊邊有顏色」
void main(){ float d=abs(vS); float cw=mix(.85,max(uCoreW,.5),smoothstep(.25,1.,vK)); float core=uCoreW>0.?smoothstep(cw,cw*.55,d):0.;
 float mid=smoothstep(1.,.3,d), h=pow(max(1.-d*d,0.),1.5);
 float b=clamp(vB,0.,4.); vec3 c=(uHalo*(h*.75+mid*.55)+mix(uHalo,uCore,.5)*mid*core*.4+uCore*core*1.1)*b;
 float a=clamp((core+(h*.6+mid*.5)*uHaloA*1.5)*min(b,1.2),0.,1.);
 float ink=smoothstep(.55,.85,d)*smoothstep(1.,.9,d)*uInkA*min(b,1.);   // V0.1.27 PX2：外緣深紫一般混色（亮背景讀得到）
 gl_FragColor=vec4(c*(1.-ink)+uInk*ink,max(a,ink)); }`;
// V0.1.27 PX2（預設）：俐落三段橫切面＝白芯（≤ 帶寬 22%）→ 雷紫 #9B7BFF → 暗邊 #2A1660（一般混色），邊界硬切、沒有柔光
const RIB_FS3 = `uniform vec3 uCore; uniform vec3 uHalo; uniform vec3 uInk; uniform float uInkA; varying float vS; varying float vB; varying float vK;
void main(){ float d=abs(vS); float aa=clamp(fwidth(vS)*.9,.02,.3);
 float b=clamp(vB,0.,3.), bm=min(b,1.);
 float core=1.-smoothstep(.25-aa,.25+aa,d), mid=1.-smoothstep(.62-aa,.62+aa,d), edge=1.-smoothstep(1.-aa,1.,d);
 vec3 cc=mix(uHalo,uCore,smoothstep(.2,.85,b));
 vec3 c=(cc*core+uHalo*(mid-core)*(.8+.3*min(b,1.6)))*bm;
 float aI=(edge-mid)*uInkA*sqrt(bm);
 gl_FragColor=vec4(c+uInk*aI,clamp(mid*bm+aI,0.,1.)); }`;
// 舊的細絲版（保留參考）
const RIB_FS2 = `uniform vec3 uCore; uniform vec3 uHalo; uniform vec3 uInk; uniform float uCoreW; uniform float uHaloA; uniform float uInkA; varying float vS; varying float vB; varying float vK;
void main(){ float d=abs(vS); float cw=mix(.6,max(uCoreW,.3),smoothstep(.25,1.,vK)); float core=uCoreW>0.?smoothstep(cw,cw*.25,d):0.;
 float h=exp(-d*d*6.)*(1.-d*d); float ink=smoothstep(cw*.8,cw*1.8,d)*smoothstep(1.,.75,d)*mix(.35,1.,smoothstep(.2,.8,vK));
 float b=clamp(vB,0.,3.), bm=min(b,1.);
 vec3 cc=mix(uHalo,uCore,.85*smoothstep(.12,.75,b))*core*(.8+.35*min(b,1.6));   // 變暗時芯轉紫，不會在亮背景剩白線
 vec3 hc=uHalo*h*(.5+.3*min(b,2.));
 float aI=ink*uInkA*sqrt(bm)*(1.-.5*h), aH=h*uHaloA*1.4*bm;
 float a=clamp(core*bm+aH*(1.-core)+aI,0.,1.);
 gl_FragColor=vec4(cc+hc*(1.-core)+uInk*aI,a); }`;
class Ribbons {
  constructor(maxV, o = {}) {
    this.maxV = maxV; const g = this.geo = new THREE.BufferGeometry();
    this.pos = new Float32Array(maxV * 3); this.tan = new Float32Array(maxV * 3); this.aw = new Float32Array(maxV * 4); this.idx = new Uint16Array(maxV * 3);
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(D)); g.setAttribute('tang', new THREE.BufferAttribute(this.tan, 3).setUsage(D));
    g.setAttribute('aw', new THREE.BufferAttribute(this.aw, 4).setUsage(D)); g.setIndex(new THREE.BufferAttribute(this.idx, 1).setUsage(D));
    // o.legacy：舊的粗帶（射擊子彈用，使用者認可的樣子不動）；其餘用俐落細絲版
    const lg = !!o.legacy;
    this.mat = new THREE.ShaderMaterial({ uniforms: { uCore: { value: new THREE.Color(o.core ?? 0xf4eeff) }, uHalo: { value: new THREE.Color(o.halo ?? (lg ? 0x9a5cff : 0x9b7bff)) }, uInk: { value: new THREE.Color(o.ink ?? 0x2a1660) }, uCoreW: { value: o.coreW ?? 0.3 }, uHaloA: { value: o.haloA ?? 0.55 }, uInkA: { value: o.inkA ?? (lg ? 0.5 : 0.65) }, uWM: { value: lg ? 1.6 : (o.wm ?? 1.0) }, uVH: VH }, vertexShader: RIB_VS, fragmentShader: lg ? RIB_FS : RIB_FS3, ...PM, depthTest: o.depthTest ?? true, side: THREE.DoubleSide });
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

// 光暈／火花點：instanced billboard
const GL_VS = `attribute vec3 iPos; attribute vec4 iCol; attribute vec2 iSK; varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ vec4 mv=modelViewMatrix*vec4(iPos,1.); float sc=length(modelViewMatrix[0].xyz); mv.xy+=position.xy*iSK.x*sc;
 vec4 m3=mv; m3.z+=position.z*iSK.x*sc; gl_Position=projectionMatrix*m3; vUv=position.xy; vC=iCol; vK=iSK.y; }`;
const GL_FS = `varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ float r2=dot(vUv,vUv); if(r2>1.) discard; float g=(exp(-r2*3.2)-.0408)/.9592; g=g*(.35+.65*g);
 float k=exp(-r2*26.)*vK; vec3 c=vC.rgb*g+vec3(1.,.97,1.)*k; float a=clamp(g*vC.a+k*.9,0.,1.); gl_FragColor=vec4(c,a); }`;
// 新版光暈：衰減在多邊形外框（半徑約 .9）之前就歸零（不會看到八角形）；色調壓縮 c/(1+max(c))，不會疊成整片白
const GL_FS2 = `varying vec2 vUv; varying vec4 vC; varying float vK;
void main(){ float r2=dot(vUv,vUv); if(r2>.8) discard; float g=max((exp(-r2*4.)-.0408)/.9592,0.)*smoothstep(.8,.45,r2); g*=(.3+.7*g);
 float k=exp(-r2*30.)*vK; vec3 c=vC.rgb*g*vC.a*1.4+vec3(1.,.96,1.)*k; c=c*1.35/(1.+max(c.r,max(c.g,c.b)));
 float a=clamp(g*vC.a*.55+k*.7,0.,.85); gl_FragColor=vec4(c,a); }`;
class Glows {
  constructor(max, o = {}) {
    const g = this.geo = new THREE.InstancedBufferGeometry(); const q = new THREE.IcosahedronGeometry(1, 1);   /* 立體：球，不是平面方片 */
    g.index = q.index; g.setAttribute('position', q.attributes.position);
    this.p = new Float32Array(max * 3); this.c = new Float32Array(max * 4); this.s = new Float32Array(max * 2); this.max = max;
    const D = THREE.DynamicDrawUsage;
    g.setAttribute('iPos', new THREE.InstancedBufferAttribute(this.p, 3).setUsage(D)); g.setAttribute('iCol', new THREE.InstancedBufferAttribute(this.c, 4).setUsage(D)); g.setAttribute('iSK', new THREE.InstancedBufferAttribute(this.s, 2).setUsage(D));
    this.lg = !!o.legacy; this.coreMax = this.lg ? 99 : 0.6;
    this.mat = new THREE.ShaderMaterial({ vertexShader: GL_VS, fragmentShader: this.lg ? GL_FS : GL_FS2, ...PM, depthTest: o.depthTest ?? false });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = o.order ?? 4; this.n = 0;
  }
  begin() { this.n = 0; }
  add(x, y, z, size, r, g, b, a, core = 0) {
    if (this.n >= this.max || size <= 0) return; const i = this.n++;
    this.p.set([x, y, z], i * 3); this.c.set([r, g, b, a], i * 4); this.s.set([size, Math.min(core, this.coreMax)], i * 2);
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
uniform float uCut; uniform vec4 uYF; uniform vec2 uRing; uniform float uFres; varying vec3 vN; varying vec3 vE; varying vec3 vP; ${NOISE}
float fil(vec3 q){ vec3 w=q+.85*vec3(vn(q*1.1+uT*.6),vn(q*1.1+5.2-uT*.5),vn(q*1.1+9.1+uT*.4)); float s=0.,a=1.;
 for(int i=0;i<3;i++){ if(float(i)>=uOct) break; float n=vn(w); float rd=1.-abs(n*2.-1.); s+=a*(pow(rd,22.)+.25*pow(rd,5.)); w=w*2.1+vec3(1.3,7.1,4.2); a*=.62; } return s; }
void main(){ if(vP.y<uCut) discard; vec3 N=normalize(vN),E=normalize(vE); float ndv=abs(dot(N,E));
 float f=fil(vP*uFS+uFlow*uT);
 float w = uMode<.5 ? pow(1.-ndv,2.) : pow(ndv,1.6);
 float yf = mix(1.,clamp(1.-(vP.y-uYF.x)/uYF.y,0.,1.)*clamp((vP.y-uYF.z)/uYF.w,0.,1.),step(.001,uYF.y));
 if(uRing.y>0.){ float rr=length(vP.xy); yf*=pow(clamp(1.-abs(rr-uRing.x)/uRing.y,0.,1.),1.5); }
 float a=uA*yf*clamp(w*.75+f*(.22+.9*w),0.,1.);
 vec3 c=uA*yf*(uC*w*.85+mix(uC,vec3(1.,.97,1.),.65)*f*(.25+1.1*w));
 if(uFres>.5){ float fe=uMode<.5?smoothstep(0.,.35,ndv)*(1.-.55*smoothstep(.55,1.,ndv)):1.; a*=fe; c*=fe;   // 菲涅耳：輪廓邊緣淡出（沒有硬邊、多邊形折角）＋中心淡出
   c=c*1.3/(1.+max(c.r,max(c.g,c.b))); a=min(a,.5); }
 gl_FragColor=vec4(c,a); }`;
function plasmaMat(o = {}) {
  return new THREE.ShaderMaterial({
    uniforms: { uT: { value: 0 }, uA: { value: 1 }, uMode: { value: o.mode ?? 0 }, uOct: { value: o.mobile ? 2 : 3 }, uFS: { value: o.fs ?? 2.2 }, uC: { value: new THREE.Color(o.color ?? 0x8a52ff) }, uFlow: { value: new THREE.Vector3(...(o.flow ?? [0, 0, 0])) }, uCut: { value: o.cut ?? -1e9 }, uYF: { value: new THREE.Vector4(...(o.yf ?? [0, 0, 0, 1])) }, uRing: { value: new THREE.Vector2(...(o.ring ?? [0, 0])) }, uFres: { value: o.fres ?? 1 } },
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

// 漩渦盤材質（shader VX_FS 在第 6 節）
function vortexMat(mobile) { return new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uA: { value: 1 }, uRot: { value: 0 }, uOct: { value: mobile ? 2 : 3 } }, vertexShader: MT_VS, fragmentShader: VX_FS, ...PM, depthTest: false, side: THREE.DoubleSide }); }

function disposeAll(o) { o.traverse(m => { if (m.geometry) m.geometry.dispose(); if (m.material) m.material.dispose(); }); }
const _q = new THREE.Quaternion(), _v = new THREE.Vector3();
function localDir(obj, d) { obj.updateWorldMatrix(true, false); obj.getWorldQuaternion(_q).invert(); return _v.copy(d).applyQuaternion(_q).normalize(); }
function api(obj, update) { return { obj, update, dispose() { obj.removeFromParent(); disposeAll(obj); } }; }
const PURP = [0.55, 0.3, 1.0];

// 由原點往外的放射閃電＋火花（爆炸、漩渦收尾、天雷落點共用）
// V0.1.27 PX2：一律鋸齒折線、數量砍半（以前 22 道＋兩層殘影疊成一團觸手），形狀每 0.07 秒換一次
function burst(rib, gl, seed, t, o) {
  const { n, len, w, dur, mob } = o; const e = clamp(t / dur, 0, 1); if (e >= 1) return;
  const k = Math.floor(t * 14), fall = Math.pow(1 - e, 1.3), bm = o.bm ?? 1;
  const back = o.retract ? 1 - 0.92 * sstep(o.retract, 0.95, e) : 1;
  for (let i = 0; i < n; i++) {
    const rs = RNG(seed, i); const d = unit(rs); if (o.up) d[1] = Math.abs(d[1]) * 0.6 + 0.1;
    const L = len * (0.6 + 0.55 * rs()) * (0.55 + 0.45 * sstep(0, 0.12, e) + 0.15 * e) * back;
    const rc = RNG(seed, i, k);
    strike(rib, rc, rc, [d[0] * 0.05, d[1] * 0.05, d[2] * 0.05], [d[0] * L, d[1] * L, d[2] * L], { n: 5 + Math.floor(rc() * 3), w0: w, w1: w * 0.4, b0: 1.5 * fall * bm, b1: 0.5 * fall * bm, br: o.br ?? 1, sp: 1.0, bl: 0.35, grow: sstep(0, 0.09, e) }, 1);
  }
  const ns = o.sparks || 0;
  for (let i = 0; i < ns; i++) {
    const rs = RNG(seed, 500 + i); const d = unit(rs); const sp = (1.2 + 2.4 * rs()) * len; const kk = 3;
    const tt = t * (0.8 + 0.4 * rs()); const s = (1 - Math.exp(-kk * tt)) / kk;
    const x = d[0] * sp * s, y = d[1] * sp * s - 0.6 * tt * tt, z = d[2] * sp * s; const ve = Math.exp(-kk * tt);
    const b = (1 - e) * (0.7 + 0.6 * rs()); if (b <= 0.02) continue;
    rib.spark(x, y, z, d[0] * ve, d[1] * ve - 1.2 * tt, d[2] * ve, 0.08 * len, 0.012 * len, b * 1.4);
  }
}

// V0.1.27 PX2：深紫低多邊形半球電籠（ref-vfx-sheet 雷欄位落地）：暗底切面（一般混色，亮背景讀得到）＋沿經線的亮鋸齒電弧
// 取代以前的半透明紫色「電漿燈球罩」（plasmaMat 殼）
const CAGE_VS = `varying vec3 vN; varying vec3 vW; void main(){ vec4 w=modelMatrix*vec4(position,1.); vW=w.xyz; vN=normalize(mat3(modelMatrix)*normal); gl_Position=projectionMatrix*viewMatrix*w; }`;
const CAGE_FS = `uniform float uA; varying vec3 vN; varying vec3 vW;
void main(){ vec3 V=isOrthographic?vec3(viewMatrix[0][2],viewMatrix[1][2],viewMatrix[2][2]):normalize(cameraPosition-vW); vec3 N=normalize(vN); if(!gl_FrontFacing) N=-N;
 float l=.5+.5*dot(N,normalize(vec3(-.3,.9,.4))); float q=floor(l*3.)/2.; float rim=step(.62,1.-abs(dot(N,V)));
 vec3 c=mix(vec3(.07,.03,.17),vec3(.2,.11,.42),q)+vec3(.16,.09,.34)*rim;
 float a=(.38+.18*rim)*uA*(gl_FrontFacing?1.:.5); gl_FragColor=vec4(c*a,a); }`;
class Cage {
  constructor(parent, mob, order = 1) {
    const seg = mob ? 7 : 9; this.seg = seg;
    const g = new THREE.SphereGeometry(1, seg, 3, 0, Math.PI * 2, 0, Math.PI / 2).toNonIndexed(); g.computeVertexNormals();
    this.mat = new THREE.ShaderMaterial({ uniforms: { uA: { value: 0 } }, vertexShader: CAGE_VS, fragmentShader: CAGE_FS, ...PM, depthTest: true, side: THREE.DoubleSide });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.renderOrder = order; this.mesh.frustumCulled = false; parent.add(this.mesh);
  }
  // R：半徑；A：不透明；rib：畫亮電弧的 Ribbons；k：換形的時間格
  draw(rib, seed, k, R, A, w, hk = 0.75) {
    this.mesh.scale.set(R, R * hk, R); this.mat.uniforms.uA.value = A; if (A <= 0.01) return;
    const n = this.seg, ph = H(seed, 7) * 6.28;
    for (let i = 0; i < n; i++) {   // 經線：從頂往地面（每次只亮一部分）
      const rc = RNG(seed, i, k); if (rc() < 0.35) continue; const a = ph + i / n * 6.2832;
      strike(rib, rc, rc, [0, R * hk, 0], [Math.cos(a) * R, 0.02, Math.sin(a) * R], { n: 4 + Math.floor(rc() * 2), amp: 0.45, w0: w, w1: w * 0.8, b0: 1.3 * A, b1: 1.0 * A, br: 0 }, 0);
    }
    const rc = RNG(seed, 99, k), B = [];   // 赤道一圈鋸齒
    for (let i = 0; i <= n * 2; i++) { const a = ph + i / (n * 2) * 6.2832, rr = R * (i % 2 ? 0.93 : 1.0); B.push(Math.cos(a) * rr, 0.03 + (i % 2) * 0.06 * R * (rc() - 0.3), Math.sin(a) * rr); }
    rib.line(B, w * 0.8, w * 0.8, 1.0 * A, 1.0 * A);
  }
}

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

// ================== 1. 元素物件：雷電漿球 ==================
// V0.1.27 PX2：手上＝一個小小的白紫核心＋6～9 道往外竄的鋸齒電弧（ref-vfx-sheet 雷欄位第一列），每 0.06 秒換形；
// 拿掉外圍紫色大光暈與電離紫霧（X1）。電弧都有深紫暗邊，亮背景（鏡頭模式）也看得到。飛行時往 -dir 拖兩道鋸齒電流。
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
export function createOrb(opts = {}) {
  const mob = !!opts.mobile;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const rig = new THREE.Group(); rig.scale.setScalar(0.8); obj.add(rig);
  const CR = 0.07;
  const coreMat = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uJ: { value: 0 }, uA: { value: 1 }, uOct: { value: mob ? 2 : 3 } }, vertexShader: CORE_VS, fragmentShader: CORE_FS, ...PM, depthTest: false });
  const core = new THREE.Mesh(new THREE.SphereGeometry(1, mob ? 16 : 24, mob ? 12 : 16), coreMat); core.renderOrder = 2; rig.add(core);
  const hull = orbHull(0x2a1660, CR * 1.7, 1); rig.add(hull);   // S7：深紫 #2A1660 硬邊外殼
  const rib = new Ribbons(mob ? 900 : 1600, { order: 3, depthTest: false, inkA: 0.85 }); rig.add(rib.mesh);
  const fr = new Glows(4, { order: 4 }); rig.add(fr.mesh);
  const UP = new THREE.Vector3(0, 1, 0);
  function update(t, dt, state = {}) {
    const fly = !!state.flying, heat = state.heat ?? 0.3;
    if (fly && state.dir) rig.quaternion.setFromUnitVectors(UP, localDir(obj, state.dir)); else rig.quaternion.identity();
    rib.begin(); fr.begin();
    const kj = Math.floor(t * 16);                                     // 每 0.06 秒換形（B：0.05～0.1 秒閃一次）
    const flick = 0.85 + 0.15 * H(1, kj), jit = 1 + 0.06 * (H(2, kj) - 0.5);
    core.scale.setScalar(CR * jit); coreMat.uniforms.uT.value = t; coreMat.uniforms.uJ.value = kj * 0.37;
    const NA = Math.round((mob ? 6 : 8) * (0.85 + 0.3 * heat)), bri = (0.95 + 0.3 * heat) * flick;
    for (let i = 0; i < NA; i++) {
      const rc = RNG(i, kj, 3);
      let d = unit(rc); if (fly) d = norm([d[0] * 0.8, d[1] * 0.8 - 1.1, d[2] * 0.8]); else d[1] = Math.abs(d[1]) * 0.8 + 0.25;   // 手上：往上、往外竄（像 ref 第一列）
      const len = (rc() < 0.45 ? 0.42 + 0.28 * rc() : 0.22 + 0.16 * rc()) * (fly ? 1.4 : 1) * (0.9 + 0.3 * heat);
      const st = [d[0] * CR * 0.6, d[1] * CR * 0.6, d[2] * CR * 0.6], R0 = CR + len, en = [d[0] * R0, d[1] * R0, d[2] * R0];
      const b = bri * (0.75 + 0.25 * rc());
      strike(rib, rc, rc, st, en, { n: 4 + Math.floor(rc() * 3), w0: 0.034, w1: 0.016, b0: 1.6 * b, b1: 0.8 * b, br: mob ? 0 : 1, sp: 1.2, bl: 0.45 }, 1);
    }
    if (fly) for (let j = 0; j < 2; j++) {
      const rc = RNG(90, j, kj); const L = 0.8 + 0.5 * rc();
      strike(rib, rc, rc, [0, -CR * 0.5, 0], [(rc() - .5) * 0.3, -L, (rc() - .5) * 0.3], { n: 7, w0: 0.03, w1: 0.01, b0: 1.4, b1: 0.3, br: 1, sp: 0.8, bl: 0.35 }, 1);
    }
    fr.add(0, 0, 0, CR * 1.25 * jit, 0.6, 0.45, 1, 0.22 * flick, 0.45 * flick);   // 核心小亮點（半徑 ≤ 1.3 倍核心）
    rib.end(); fr.end();
    return true;
  }
  return api(obj, update);
}

// ================== 2. 子彈：雷射電光彈 ==================
export function createBolt(opts = {}) {
  const mob = !!opts.mobile;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1); const rig = new THREE.Group(); obj.add(rig);
  const halo = new Ribbons(120, { order: 1, coreW: 0, haloA: 0.5, halo: 0x7446ff, depthTest: false, legacy: true }); rig.add(halo.mesh);
  const rib = new Ribbons(mob ? 900 : 2000, { order: 3, depthTest: false, legacy: true }); rig.add(rib.mesh);
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.05, 16, 10), hotMat()); head.scale.set(1.7, 0.85, 0.85); head.renderOrder = 4; rig.add(head);
  const gl = new Glows(8, { order: 5, legacy: true }); rig.add(gl.mesh);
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
      strike(rib, rc, rf, [0, 0, 0], [-L, ey, ez], { lv: mob ? 5 : 6, ro: 0.27, w0: 0.026, w1: 0.004, b0: 1.4, b1: 0.05, br: mob ? 1 : 2, sp: 0.9, bl: 0.3, jag: true }, 1);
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
// V0.1.27 PX2：拿掉紫色電漿球殼與大光暈；6～8 道鋸齒電弧從中心竄出再縮回＋少量火花＋0.08 秒小白點
export function createExplosion(opts = {}) {
  const mob = !!opts.mobile, DUR = opts.dur ?? 0.5, seed = opts.seed ?? 7;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const rib = new Ribbons(mob ? 1400 : 2600, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = new Glows(2, { order: 4 }); obj.add(gl.mesh);
  function update(t) {
    const e = clamp(t / DUR, 0, 1); rib.begin(); gl.begin();
    burst(rib, gl, seed, t, { n: mob ? 5 : 6, len: 0.75, w: 0.04, dur: DUR, mob, br: 1, retract: 0.45, sparks: mob ? 10 : 18 });
    const f = Math.exp(-t * 25);
    gl.add(0, 0, 0, 0.22 * (0.6 + 0.4 * f), 0.8, 0.7, 1, 0.5 * f, 0.6 * f);
    rib.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 4. 大範圍爆發（1 秒） ==================
// V0.1.27 PX2：深紫半球電籠往外撐開（ref 雷欄位落地）＋籠面亮鋸齒電弧＋6～8 道地面裂痕電流＋少量往外竄的電弧；
// 拿掉電漿半球殼、地面電漿環帶與牆（以前網子鋪滿整個地面）
export function createNova(opts = {}) {
  const mob = !!opts.mobile, DUR = opts.dur ?? 1.0, seed = opts.seed ?? 21, RMAX = 1.9;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const cage = new Cage(obj, mob, 1);
  const rib = new Ribbons(mob ? 2600 : 4200, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = new Glows(2, { order: 4 }); obj.add(gl.mesh);
  function update(t) {
    const e = clamp(t / DUR, 0, 1); rib.begin(); gl.begin();
    const R = 0.2 + (RMAX - 0.2) * (1 - Math.pow(1 - e, 2.6)), A = sstep(0, 0.06, e) * (1 - sstep(0.55, 1, e));
    const kc = Math.floor(t * 12);
    cage.draw(rib, seed, kc, R, A, 0.03, 0.7 - 0.2 * e);
    // 地面裂痕電流（從中心往外，貼地）
    const NC = mob ? 6 : 8;
    for (let i = 0; i < NC; i++) {
      const rc = RNG(seed, 300 + i, kc >> 1); const a = (i + rc() * 0.7) / NC * 6.2832, L = R * (0.9 + 0.25 * rc());
      strike(rib, rc, rc, [0, 0.02, 0], [Math.cos(a) * L, 0.02, Math.sin(a) * L], { n: 6, flat: true, w0: 0.02, w1: 0.03, b0: 0.6 * A, b1: 1.2 * A, br: 1, sp: 0.8, bl: 0.3 }, 1);
    }
    // 籠外往外竄的幾道電弧（往外＋略往上）
    for (let i = 0; i < (mob ? 4 : 6); i++) {
      const rc = RNG(seed, 100 + i, kc); const a = (i + rc() * 0.8) / (mob ? 4 : 6) * 6.2832, L = 0.3 + 0.4 * rc(), c = Math.cos(a), s = Math.sin(a), up = 0.1 + rc() * 0.5;
      strike(rib, rc, rc, [c * R * 0.95, 0.15 * R, s * R * 0.95], [c * (R + L), up, s * (R + L)], { n: 4, w0: 0.022, w1: 0.01, b0: 1.3 * A, b1: 0.4 * A, br: 0 }, 0);
    }
    for (let i = 0; i < (mob ? 8 : 16); i++) {
      const rs = RNG(seed, 600 + i); const a = rs() * 6.2832, sp = RMAX * (0.8 + 0.6 * rs()), tt = t * (0.7 + 0.5 * rs());
      const r = sp * (1 - Math.exp(-2.6 * tt)) / 2.6 * 2.4, vy = 1.2 * rs(), y = Math.max(0, vy * tt - 2 * tt * tt);
      rib.spark(Math.cos(a) * r, y + 0.02, Math.sin(a) * r, Math.cos(a), vy - 4 * tt, Math.sin(a), 0.08, 0.014, (1 - e) * 1.2);
    }
    const f = Math.exp(-t * 20);
    gl.add(0, 0.1, 0, 0.3 * (0.5 + 0.5 * f), 0.8, 0.7, 1, 0.45 * f, 0.5 * f);
    rib.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 5. 雷柱（2 秒，高約 3） ==================
// V0.1.27 PX2：一道粗鋸齒主閃電從天劈到地（每 0.08 秒換形）＋3～5 道細側電弧＋落點小電籠與地面裂痕；
// 拿掉電漿柱體、地面電漿圓盤、纏繞的螺旋電弧（麵條感）與大光暈
export function createPillar(opts = {}) {
  const mob = !!opts.mobile, DUR = opts.dur ?? 2.0, HT = opts.height ?? 3.0, seed = opts.seed ?? 33;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const cage = new Cage(obj, mob, 1);
  const rib = new Ribbons(mob ? 2400 : 4000, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = new Glows(2, { order: 4 }); obj.add(gl.mesh);
  function update(t) {
    const A = sstep(0, 0.07, t) * (1 - sstep(DUR - 0.45, DUR, t)); const grow = clamp(t / 0.09, 0, 1);
    rib.begin(); gl.begin();
    const kc = Math.floor(t * 12), top = HT + 0.3, fl = 0.85 + 0.15 * H(5, kc);
    let rc = RNG(seed, 1, kc);
    const tx = (rc() - .5) * 0.3, tz = (rc() - .5) * 0.3;
    strike(rib, rc, rc, [tx, top, tz], [0, 0, 0], { n: 9 + Math.floor(rc() * 2), amp: 0.65, w0: 0.08, w1: 0.095, b0: 1.8 * A * fl, b1: 2.0 * A * fl, br: mob ? 2 : 3, sp: 0.9, bl: 0.2, grow }, 1);
    const NS = mob ? 3 : 5;
    for (let j = 0; j < NS; j++) {
      const P = 0.22 + 0.12 * H(j, 3), ph0 = t / P + H(j, 4), kk = Math.floor(ph0), ph = ph0 - kk;
      const r2 = RNG(seed, 10 + j, kk); const a = r2() * 6.28, rr = 0.25 + 0.35 * r2();
      const y0 = top * (0.45 + 0.5 * r2()), y1 = top * 0.1 * r2(), b = (ph < 0.5 ? 1 : (1 - ph) / 0.5) * A;
      strike(rib, r2, r2, [Math.cos(a) * rr, y0, Math.sin(a) * rr], [Math.cos(a + 0.8) * rr * 1.3, y1, Math.sin(a + 0.8) * rr * 1.3], { n: 6, w0: 0.02, w1: 0.012, b0: 1.2 * b, b1: 0.8 * b, br: 1, sp: 1.0, bl: 0.25, grow }, 1);
    }
    cage.draw(rib, seed, kc, 0.55 * (0.7 + 0.3 * sstep(0, 0.3, t)), A * 0.9, 0.026, 0.8);
    for (let j = 0; j < (mob ? 4 : 6); j++) {
      const r2 = RNG(seed, 80 + j, kc >> 1); const a = (j + r2()) / (mob ? 4 : 6) * 6.28, L = 0.55 + 0.4 * r2();
      strike(rib, r2, r2, [0, 0.03, 0], [Math.cos(a) * L, 0.03, Math.sin(a) * L], { n: 5, flat: true, w0: 0.024, w1: 0.012, b0: 1.1 * A, b1: 0.4 * A, br: 1, sp: 0.9, bl: 0.35 }, 1);
    }
    for (let j = 0; j < (mob ? 8 : 16); j++) {
      const P = 0.4 + 0.3 * H(j, 11), ph0 = t / P + H(j, 12), kk = Math.floor(ph0), ph = ph0 - kk, rs = RNG(j, kk, 13);
      const a = rs() * 6.28, hs = 0.8 + 1.4 * rs(), vy = 1.2 + 2 * rs(), tt = ph * P;
      const x = Math.cos(a) * hs * tt, z = Math.sin(a) * hs * tt, y = vy * tt - 4 * tt * tt; if (y < 0) continue;
      rib.spark(x, y, z, Math.cos(a) * hs, vy - 8 * tt, Math.sin(a) * hs, 0.03, 0.012, (1 - ph) * 1.2 * A);
    }
    const imp = Math.exp(-Math.max(0, t - 0.08) * 14);
    gl.add(0, 0.1, 0, 0.25 + 0.12 * imp, 0.8, 0.7, 1, 0.4 * imp * A, 0.5 * imp * A);
    rib.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 6. 雷之漩渦（2.8 秒） ==================
// 漩渦平面＝本地 XY（面向 +Z），中心往 -Z 凹成漏斗；遊戲可旋轉 obj 改方向
// V0.1.27 PX2：漩渦盤加深紫暗底（亮背景讀得到）、中心不再發白光；手臂改鋸齒螺旋；收尾爆開不再有電漿球殼
const VX_FS = `uniform float uT; uniform float uA; uniform float uRot; uniform float uOct; varying vec3 vN; varying vec3 vE; varying vec3 vP; varying vec3 vUp; ${NOISE}
void main(){ float r=length(vP.xy); float an=atan(vP.y,vP.x);
 float s=an*3./6.2832+log(max(r,.02))*1.35-uRot; float st=1.-abs(fract(s)*2.-1.);
 float band=step(.55,st)*(.6+.4*step(.5,vn(vec3(cos(an-uRot)*r*3.,sin(an-uRot)*r*3.,uT*.4))));
 float rim=smoothstep(1.,.9,r)*smoothstep(.0,.12,r);
 vec3 c=mix(vec3(.07,.03,.17),vec3(.36,.24,.78),band);
 float a=(.3+.32*band)*rim*uA; gl_FragColor=vec4(c*a,a); }`;
export function createVortex(opts = {}) {
  const mob = !!opts.mobile, DUR = opts.dur ?? 2.8, RMAX = opts.radius ?? 1.4, seed = opts.seed ?? 51;
  const T1 = DUR - 0.42, T2 = DUR - 0.28, FD = 0.35;
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const dg = new THREE.RingGeometry(0.0, 1, mob ? 28 : 40, mob ? 5 : 7); const pa = dg.attributes.position;
  for (let i = 0; i < pa.count; i++) { const r = Math.hypot(pa.getX(i), pa.getY(i)); pa.setZ(i, -FD * Math.pow(1 - r, 2)); }
  dg.computeVertexNormals();
  const disk = new THREE.Mesh(dg, vortexMat(mob)); disk.renderOrder = 1; obj.add(disk);
  const rib = new Ribbons(mob ? 2600 : 4200, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = new Glows(3, { order: 4 }); obj.add(gl.mesh);
  function update(t) {
    rib.begin(); gl.begin();
    const kc = Math.floor(t * 12);
    const pre = clamp(t / T1, 0, 1), col = clamp((t - T1) / (T2 - T1), 0, 1);
    const R = t < T2 ? RMAX * (1 - 0.55 * pre * pre) * (1 - sstep(0, 1, col) * 0.97) : 0.0001;
    const rot = 1.5 * t + 1.3 * t * t, bright = (0.7 + 0.6 * pre) * (t < T2 ? 1 : 0), fadeIn = sstep(0, 0.25, t);
    disk.scale.set(R, R, R); disk.material.uniforms.uRot.value = rot * 0.6; disk.material.uniforms.uT.value = t; disk.material.uniforms.uA.value = fadeIn * (t < T2 ? 1 : 0);
    // 鋸齒螺旋電弧：沿螺旋取 7～9 個點，左右交錯偏移 → 直線段折線
    const ARMS = mob ? 4 : 6;
    if (t < T2) for (let j = 0; j < ARMS; j++) {
      const rc = RNG(seed, j, kc); const B = []; const N = 8;
      const r0 = 0.6 + 0.4 * rc(), r1 = 0.06 + 0.08 * rc();
      for (let m = 0; m <= N; m++) {
        const s = m / N, r = lerp(r0, r1, s) * (1 + (m % 2 ? 0.14 : -0.06) * (m > 0 && m < N ? 1 : 0)), a = j / ARMS * 6.2832 - rot + Math.log(r) * -2.2 + (rc() - 0.5) * 0.25;
        B.push(Math.cos(a) * r * R, Math.sin(a) * r * R, -FD * Math.pow(1 - r, 2) * R + 0.02);
      }
      const b = bright * fadeIn * (0.8 + 0.2 * H(j, kc));
      rib.line(B, 0.034 * (0.6 + 0.4 * R / RMAX), 0.018, 1.0 * b, 1.6 * b);
    }
    if (t < T2) for (let j = 0; j < (mob ? 8 : 14); j++) {
      const P = 0.6 + 0.4 * H(j, 3), ph0 = t / P + H(j, 4), kk = Math.floor(ph0), ph = ph0 - kk, rs = RNG(j, kk, 5);
      const a0 = rs() * 6.28, r = R * (1.15 - ph) * (0.8 + 0.3 * rs()), a = a0 - rot - ph * 3; if (r <= 0.02) continue;
      const x = Math.cos(a) * r, y = Math.sin(a) * r, z = -FD * Math.pow(Math.max(0, 1 - r / Math.max(R, 1e-3)), 2) * R;
      rib.spark(x, y, z, -Math.sin(a) * 0.7 + Math.cos(a) * 0.4, Math.cos(a) * 0.7 + Math.sin(a) * 0.4, 0, 0.06, 0.01, ph * 1.2 * fadeIn);
    }
    const cg = t < T2 ? (0.2 + 0.4 * pre + 0.5 * col) : 0;
    if (t < T2) gl.add(0, 0, -FD * R, 0.08 + 0.1 * cg, 0.8, 0.7, 1, 0.4 * cg, 0.5 * cg);
    if (t >= T2) {
      const tb = t - T2; burst(rib, gl, seed + 9, tb, { n: mob ? 7 : 9, len: 1.3, w: 0.04, dur: DUR - T2 + 0.02, mob, br: 1, sparks: mob ? 12 : 20 });
      const f = Math.exp(-tb * 25); gl.add(0, 0, 0, 0.25 * (0.6 + 0.4 * f), 0.8, 0.7, 1, 0.5 * f, 0.6 * f);
    }
    rib.end(); gl.end();
    return t < DUR;
  }
  return api(obj, update);
}

// ================== 7. 天雷：從斜上方直劈而下 ==================
// 原點＝落點（地面）。0~0.38 秒先導閃電一段段往下探，0.38 秒主回擊（最亮）並設定 landed／呼叫 opts.onLand，
// 之後通道殘光閃爍到 0.75 秒結束（回傳 false）。遊戲可在 landed 時接 createExplosion。
// V0.1.27 PX2：主通道＝9～11 段鋸齒折線（白芯細、紫邊、暗邊）；拿掉通道外的寬紫色柔光尾與雲端光暈；落地＝小深紫電籠＋地面裂痕
export function createMeteor(opts = {}) {
  const mob = !!opts.mobile, seed = opts.seed ?? 71, TL = opts.land ?? 0.38, DUR = opts.dur ?? 0.75;
  const S = opts.from ? [opts.from.x, opts.from.y, opts.from.z] : [-1.6, 6.2, 0.8];
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const cage = new Cage(obj, mob, 1);
  const rib = new Ribbons(mob ? 2400 : 4000, { order: 3, depthTest: false }); obj.add(rib.mesh);
  const gl = new Glows(3, { order: 4 }); obj.add(gl.mesh);
  const res = api(obj, update); res.landed = false;
  function update(t) {
    rib.begin(); gl.begin();
    const step = Math.floor(t / 0.032) * 0.032, grow = clamp(step / TL, 0, 1) * 0.92 + (t >= TL ? 0.08 : 0);
    const landed = t >= TL; if (landed && !res.landed) { res.landed = true; opts.onLand?.(); }
    const tr = t - TL, k = Math.floor(t * 14);
    const ret = landed ? 1.8 * Math.exp(-tr * 9) + 0.9 * Math.exp(-Math.abs(tr - 0.16) * 30) + 0.5 * (1 - sstep(0, DUR - TL, tr)) : 0;
    const A = landed ? 1 - sstep(DUR - TL - 0.15, DUR - TL, tr) : 1;
    const ldB = landed ? Math.min(ret, 1.8) : 0.9 + 0.3 * H(1, k);
    const rcMain = RNG(seed, 1, 0);
    const mainW = landed ? 0.1 * (0.7 + 0.3 * Math.min(1, ret)) : 0.05;
    const P = strike(rib, rcMain, rcMain, S, [0, 0, 0], { n: 10, amp: 0.6, w0: mainW, w1: mainW * 1.15, b0: ldB * A, b1: ldB * A * 1.1, br: 2, sp: 0.8, bl: 0.22, grow }, 1);
    const n = P.length / 3, cut = Math.max(2, Math.floor((n - 1) * grow) + 1);
    if (!landed) { const i = cut - 1; gl.add(P[i * 3], P[i * 3 + 1], P[i * 3 + 2], 0.16, 0.8, 0.7, 1, 0.5, 0.8); }
    if (landed) {
      const ca = (1 - sstep(0.1, DUR - TL, tr)) * A;
      cage.draw(rib, seed + 5, Math.floor(t * 12), 0.45 + 0.35 * sstep(0, 0.15, tr), ca, 0.024, 0.75);
      burst(rib, gl, seed + 3, tr, { n: mob ? 4 : 6, len: 0.8, w: 0.032, dur: DUR - TL, mob, br: 1, sparks: mob ? 12 : 24, up: true });
      for (let j = 0; j < 4; j++) {
        const r2 = RNG(seed, 80 + j, Math.floor(t * 12)); const a = (j + r2()) / 4 * 6.28, L = 0.4 + 0.3 * r2();
        strike(rib, r2, r2, [0, 0.03, 0], [Math.cos(a) * L, 0.03, Math.sin(a) * L], { n: 5, flat: true, w0: 0.026, w1: 0.012, b0: 1.2 * A, b1: 0.4 * A, br: 1, sp: 0.9, bl: 0.35 }, 1);
      }
      const f = Math.exp(-tr * 25);
      gl.add(0, 0.12, 0, 0.16 * (0.5 + 0.5 * f), 0.8, 0.7, 1, 0.4 * f, 0.4 * f);
    }
    rib.end(); gl.end();
    return t < DUR;
  }
  res.update = update;
  return res;
}
