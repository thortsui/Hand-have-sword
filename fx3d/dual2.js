// fx3d/dual2.js — V0.3.18 雙手雙屬性合成大招 精美版（高、極高畫質；快速版在 fx3d/fxq/core.js createDual2）
// 編排（每一格畫什麼）在 fx3d/dual2plan.js，兩版共用；這裡只負責「怎麼畫」：
//   細絲／光柱、閃電、圓環＝朝鏡頭展開的細帶（白熱芯＋元素色＋墨色描邊；premultiplied：亮背景靠墨邊讀得出來，不用糊光）
//   碎片＝真的立體低多邊形（固定光源＋邊緣高光，不透明）；地上法陣＝程序著色器（同心圓、扇區、刻度、符紋，墨邊打底）
// 配色：一律讀 fx3d/fxpalette.js（PALS[玩家選的精美風格]：STORM c1 主色／c2 亮芯／dk 墨色，EL 碎片四色）
// 圖層：全部 transparent／照深度測試、不清畫面不蓋色，renderOrder 0～4 由主程式 fx3dOrder 搬到特效圖層
// 介面：createDual2({ els, motifs, enh, mobile, seed, T }) → { obj, update(t) → false＝播完, dispose() }
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { PALS } from './fxpalette.js';
import { dual2Plan } from './dual2plan.js';

const STYLE = (() => { const g = globalThis.__fxStyle; if (PALS[g]) return g; try { const v = localStorage.getItem('runeFxVer'); if (PALS[v]) return v; } catch (e) {} return 'classic'; })();
const PP = PALS[STYLE];
const col = v => new THREE.Color().setRGB(v[0], v[1], v[2]);
const SC = PP.STORM.map(e => ({ c1: col(e.c1), c2: col(e.c2), dk: col(e.dk) }));
const EC = PP.EL.map(e => [col(e.main), col(e.sub), col(e.hi), col(e.dk)]);
const PREMUL = { blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor };
let VH = 900; export function setViewportHeight(h) { VH = h || VH; } export function setCamera() {}

// ───────── 細帶（細絲／光柱／閃電／圓環共用同一支片段著色器）─────────
// 橫切面：中間 28% 白熱芯 → 元素色 → 外緣 25% 墨色（只遮不亮）；兩端收尖
const RIB_FS = /* glsl */`varying float vX; varying vec3 vC; varying vec3 vK; varying vec3 vI; varying float vA;
void main(){ float d=abs(vX); float core=1.-smoothstep(.18,.34,d), body=1.-smoothstep(.62,.74,d), ink=1.-smoothstep(.9,1.,d);
  vec3 c=mix(vC,vK,core)*body; float a=max(body,ink*.8); c+=vI*(ink-body)*.6*step(0.,ink-body);
  if(a<.01) discard; gl_FragColor=vec4(c*vA,a*vA); }`;
// 細絲：一條「四邊形帶」沿本地 y（0～1）；x＝±1 寬度方向，z＝兩端收尖係數。每個實例：起點、向量（方向×長度）、寬／透明、顏色
const BEAM_VS = /* glsl */`attribute vec3 iA; attribute vec3 iB; attribute vec2 iW; attribute vec3 iC; attribute vec3 iK; attribute vec3 iI; uniform float uPx;
varying float vX; varying vec3 vC; varying vec3 vK; varying vec3 vI; varying float vA;
void main(){ vec4 wp=modelMatrix*vec4(iA+iB*position.y,1.); vec3 ax=normalize(mat3(modelMatrix)*iB+1e-6);
  vec3 vd=projectionMatrix[2][3]==0.?normalize(-vec3(viewMatrix[0][2],viewMatrix[1][2],viewMatrix[2][2])):normalize(wp.xyz-cameraPosition);
  vec3 sd=normalize(cross(ax,vd)+1e-6); float sc=length(modelMatrix[0].xyz);
  vec4 cp=projectionMatrix*viewMatrix*wp; float wpx=uPx*cp.w/projectionMatrix[1][1];   // 最小線寬：至少 ~1.5 px（遠處細絲不會斷掉；正交鏡頭 cp.w＝1）
  float w=max(iW.x*sc*position.z, wpx*step(.01,iW.x)*position.z);
  wp.xyz+=sd*position.x*w*.5; vX=position.x; vC=iC; vK=iK; vI=iI; vA=iW.y; gl_Position=projectionMatrix*viewMatrix*wp; }`;
// 圓環：水平（XZ）的環帶；position＝(cosθ, 帶內位置 -1～1, sinθ)。實例：中心、(半徑, 寬, 透明)
const RING_VS = /* glsl */`attribute vec3 iA; attribute vec3 iR; attribute vec3 iC; attribute vec3 iK; attribute vec3 iI;
varying float vX; varying vec3 vC; varying vec3 vK; varying vec3 vI; varying float vA;
void main(){ float rr=iR.x+position.y*iR.y*.5; vec3 p=iA+vec3(position.x*rr,0.,position.z*rr); vX=position.y; vC=iC; vK=iK; vI=iI; vA=iR.z;
  gl_Position=projectionMatrix*viewMatrix*modelMatrix*vec4(p,1.); }`;
const ribMat = vs => new THREE.ShaderMaterial({ vertexShader: vs, fragmentShader: RIB_FS, uniforms: { uPx: { value: 0.002 } }, transparent: true, depthWrite: false, depthTest: true, side: THREE.DoubleSide, ...PREMUL });
const BEAM_GEO = (() => { const P = [], ys = [0, 0.1, 0.9, 1], tp = [0.25, 1, 1, 0.25], I = [];
  for (let j = 0; j < 4; j++) for (const x of [-1, 1]) P.push(x, ys[j], tp[j]);
  for (let j = 0; j < 3; j++) { const a = j * 2; I.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setIndex(I); return g; })();
const RING_GEO = (() => { const P = [], I = [], S = 64; for (let i = 0; i <= S; i++) { const a = i / S * Math.PI * 2; for (const u of [-1, 1]) P.push(Math.cos(a), u, Math.sin(a)); }
  for (let i = 0; i < S; i++) { const a = i * 2; I.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setIndex(I); return g; })();
function ribLayer(geo, vs, cap, attrs, ro) {   // InstancedBufferGeometry：每個實例的資料自己放
  const g = new THREE.InstancedBufferGeometry(); g.setIndex(geo.index.clone()); g.setAttribute('position', geo.attributes.position.clone());   // 每招自己一份（釋放時不會刪到別招正在用的緩衝）
  const A = {}; for (const [n, k] of attrs) { A[n] = new THREE.InstancedBufferAttribute(new Float32Array(cap * k), k).setUsage(THREE.DynamicDrawUsage); g.setAttribute(n, A[n]); }
  g.instanceCount = 0; const m = new THREE.Mesh(g, ribMat(vs)); m.frustumCulled = false; m.renderOrder = ro;
  return { m, A, cap, n: 0, set(n, ...v) { let o = 0; for (const [nm, k] of attrs) { const a = A[nm].array; for (let j = 0; j < k; j++) a[n * k + j] = v[o++]; } } };
}
const BEAM_AT = [['iA', 3], ['iB', 3], ['iW', 2], ['iC', 3], ['iK', 3], ['iI', 3]], RING_AT = [['iA', 3], ['iR', 3], ['iC', 3], ['iK', 3], ['iI', 3]];

// ───────── 碎片：低多邊形立體（面法線＝稜角分明），固定光源＋邊緣高光，不透明 ─────────
const PIECE_VS = /* glsl */`varying vec3 vN; varying vec3 vC; varying vec3 vV;
void main(){ mat4 m=modelMatrix*instanceMatrix; vec4 wp=m*vec4(position,1.); vN=normalize(mat3(m)*normal); vC=instanceColor; vV=normalize(cameraPosition-wp.xyz); gl_Position=projectionMatrix*viewMatrix*wp; }`;
const PIECE_FS = /* glsl */`uniform vec3 uHi; uniform vec3 uInk; varying vec3 vN; varying vec3 vC; varying vec3 vV;
void main(){ vec3 n=normalize(vN); float l=.42+.58*max(dot(n,normalize(vec3(.35,.85,.4))),0.); float f=1.-abs(dot(n,normalize(vV)));
  vec3 c=vC*l+uHi*pow(f,3.)*.9; c=mix(c,uInk,smoothstep(.82,.97,f)*.7); gl_FragColor=vec4(c,1.); }`;
const facet = g => { if (g.index) g = g.toNonIndexed(); g.computeVertexNormals(); return g; };
const PGEO = [
  facet(new THREE.OctahedronGeometry(1, 0).scale(0.34, 1, 0.34).translate(0, 1, 0)),                          // 火舌：菱形（底在 0、長 2）
  new THREE.CylinderGeometry(1, 1, 0.7, 6).translate(0, 0.35, 0).toNonIndexed(),   // 冰晶：六角柱（下面再補尖）
  facet(new THREE.OctahedronGeometry(1, 0).scale(0.22, 1, 0.22).translate(0, 1, 0)),                          // 雷晶：細長菱形
  facet(new THREE.TetrahedronGeometry(1, 0).scale(0.5, 1, 0.12).translate(0, 0.7, 0)),                        // 風刃：扁薄的刃片
  (() => { const d = new THREE.DodecahedronGeometry(1, 0), p = d.attributes.position; for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), h = Math.sin(x * 12.9 + y * 78.2 + z * 37.7) * 43758.5, k = 0.8 + 0.32 * (h - Math.floor(h)); p.setXYZ(i, x * k, y * k * 0.85, z * k); } return facet(d); })(),   // 岩塊
];
{ const tip = new THREE.ConeGeometry(1, 0.3, 6).translate(0, 0.85, 0).toNonIndexed(), body = PGEO[1], a = body.attributes.position.array, b = tip.attributes.position.array, P = new Float32Array(a.length + b.length); P.set(a); P.set(b, a.length);
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); PGEO[1] = facet(g); }   // 冰晶：六角柱＋尖頂（底在 0、高 1）
const pieceMat = el => new THREE.ShaderMaterial({ vertexShader: PIECE_VS, fragmentShader: PIECE_FS, uniforms: { uHi: { value: EC[el][2].clone() }, uInk: { value: EC[el][3].clone() } }, transparent: true, depthWrite: true });

// ───────── 地上大法陣：同心圓＋N 個扇區（每種屬性一色）＋刻度＋反轉的符紋帶＋輻條；墨邊打底（亮地面也看得清）─────────
const RUNE_VS = /* glsl */`varying vec2 vP; void main(){ vP=position.xz; gl_Position=projectionMatrix*viewMatrix*modelMatrix*vec4(position,1.); }`;
const RUNE_FS = /* glsl */`uniform float uA,uSpin,uRv,uN; uniform vec3 uC[4]; uniform vec3 uK; varying vec2 vP;
float ln(float r,float r0,float w,float px){ return 1.-smoothstep(w,w+px,abs(r-r0)); }
void main(){ float r=length(vP)/max(uRv,.001); if(r>1.12) discard; float px=fwidth(r)*1.2; float a=atan(vP.y,vP.x);
  float sa=fract((a+uSpin)/6.2831853), sb=fract((a-uSpin*1.6)/6.2831853); int k=int(floor(fract(a/6.2831853+.25)*uN)); vec3 ec=uC[0]; if(k==1) ec=uC[1]; if(k==2) ec=uC[2]; if(k==3) ec=uC[3];
  float L=ln(r,1.,.012,px)+ln(r,.93,.006,px)+ln(r,.62,.008,px)+ln(r,.3,.006,px);
  float band=step(.94,r)*step(r,.99), tick=band*(1.-smoothstep(.05,.05+fwidth(sa*48.)*1.5,abs(fract(sa*48.)-.5)));
  float gb=step(.7,r)*step(r,.86), gl=gb*step(fract(sb*uN*4.),.55)*(1.-smoothstep(.025,.025+px,min(abs(r-.74),abs(r-.82))));
  float sk=step(.3,r)*step(r,.62)*(1.-smoothstep(.01,.01+px,abs(fract(fract(a/6.2831853+.25)*uN+.5)-.5)/uN*6.2831853*r));
  float lit=clamp(L+tick+gl+sk,0.,1.), ink=clamp(ln(r,1.,.03,px)+ln(r,.62,.024,px)+gb*.35+ln(r,.93,.02,px),0.,1.);
  vec3 c=mix(ec,uK,ln(r,1.,.004,px)*.8)*lit; float al=max(lit,ink*.55)*uA; if(al<.01) discard; gl_FragColor=vec4(c*uA,al); }`;
const RUNE_GEO = new THREE.PlaneGeometry(2.3, 2.3).rotateX(-Math.PI / 2);

export function createDual2(opts = {}) {
  const mob = !!opts.mobile, plan = dual2Plan(opts), els = plan.els, N = els.length;
  const obj = new THREE.Group(), inner = new THREE.Group(); obj.add(inner); obj.scale.setScalar(opts.scale ?? 1);
  const rune = new THREE.Mesh(RUNE_GEO, new THREE.ShaderMaterial({ vertexShader: RUNE_VS, fragmentShader: RUNE_FS, transparent: true, depthWrite: false, side: THREE.DoubleSide, ...PREMUL,
    uniforms: { uA: { value: 0 }, uSpin: { value: 0 }, uRv: { value: 1 }, uN: { value: N }, uC: { value: [0, 1, 2, 3].map(j => SC[els[j % N]].c1.clone()) }, uK: { value: SC[els[0]].c2.clone() } } }));
  rune.renderOrder = 0; rune.position.y = 0.01; rune.frustumCulled = false; inner.add(rune);
  const beams = ribLayer(BEAM_GEO, BEAM_VS, mob ? 160 : 240, BEAM_AT, 3), rings = ribLayer(RING_GEO, RING_VS, 24, RING_AT, 1); inner.add(beams.m, rings.m);
  const pcs = {}; for (const e of els) { const m = new THREE.InstancedMesh(PGEO[e], pieceMat(e), mob ? 36 : 56); m.instanceMatrix.setUsage(THREE.DynamicDrawUsage); m.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(m.count * 3), 3).setUsage(THREE.DynamicDrawUsage); m.count = 0; m.frustumCulled = false; m.renderOrder = 2; pcs[e] = { m, cap: m.instanceMatrix.count, n: 0 }; inner.add(m); }
  const _m = new THREE.Matrix4(), _q = new THREE.Quaternion(), _p = new THREE.Vector3(), _s = new THREE.Vector3(), _d = new THREE.Vector3(), UP = new THREE.Vector3(0, 1, 0);
  let zseed = 0, curT = 0;
  const putBeam = (x, y, z, dx, dy, dz, w, a, el, tone) => { if (beams.n >= beams.cap) return; const S = SC[el], hot = tone === 2;
    beams.set(beams.n++, x, y, z, dx, dy, dz, w, a, hot ? S.c2.r : S.c1.r, hot ? S.c2.g : S.c1.g, hot ? S.c2.b : S.c1.b, 1, 1, 1, S.dk.r, S.dk.g, S.dk.b); };
  const P = {
    rune(a, spin, rv) { const u = rune.material.uniforms; u.uA.value = a; u.uSpin.value = spin; u.uRv.value = Math.max(0.02, rv); rune.visible = a > 0.01; },
    piece(x, y, z, ax, ay, az, w, h, el, tone) { const q = pcs[el]; if (!q || q.n >= q.cap || h < 0.004) return; _d.set(ax, ay, az); if (_d.lengthSq() < 1e-8) _d.set(0, 1, 0); _d.normalize();
      _q.setFromUnitVectors(UP, _d); _p.set(x, y, z);
      if (el === 4) { const s = h * 0.7 + w * 0.5; _p.addScaledVector(_d, h * 0.6); _s.set(s, s, s); } else if (el === 1) _s.set(w, 2 * h, w); else if (el === 3) _s.set(w * 2, h * 1.4, w * 2); else _s.set(w / 0.34, h, w / 0.34);
      _m.compose(_p, _q, _s); q.m.setMatrixAt(q.n, _m); const c = EC[el][tone | 0]; q.m.instanceColor.setXYZ(q.n, c.r, c.g, c.b); q.n++; },
    beam(x, y, z, dx, dy, dz, len, w, el, tone, a = 1) { if (len < 1e-3 || a < 0.02 || w < 0.002) return; const l = Math.hypot(dx, dy, dz) || 1, k = len / l; putBeam(x, y, z, dx * k, dy * k, dz * k, w, a, el, tone); },
    ring(x, y, z, r, w, el, a = 1) { if (a < 0.02 || r < 0.01 || rings.n >= rings.cap) return; const S = SC[el];
      rings.set(rings.n++, x, y, z, r, w, a, S.c1.r, S.c1.g, S.c1.b, S.c2.r, S.c2.g, S.c2.b, S.dk.r, S.dk.g, S.dk.b); },
    zig(ax, ay, az, bx, by, bz, el, w, a = 1) { if (a < 0.02 || w < 0.003) return;   // 閃電：拆成 5 段折線（每 0.05 秒換一次形狀）＋一條分岔，用同一種細絲畫
      const dx = bx - ax, dy = by - ay, dz = bz - az, L = Math.hypot(dx, dy, dz); if (L < 1e-3) return; const st = (zseed++ * 7 + Math.floor(curT / 0.05) * 3) | 0, J = L * 0.12;
      const h = i => { const v = Math.sin((st * 13.7 + i * 91.3) * 1.618) * 43758.5; return v - Math.floor(v) - 0.5; };
      let px = ax, py = ay, pz = az;
      for (let i = 1; i <= 5; i++) { const u = i / 5, e = i === 5 ? 0 : 1, nx = ax + dx * u + h(i) * J * e, ny = ay + dy * u + h(i + 9) * J * e, nz = az + dz * u + h(i + 17) * J * e;
        putBeam(px, py, pz, nx - px, ny - py, nz - pz, w, a, el, i % 2 ? 2 : 0); if (i === 2) putBeam(nx, ny, nz, h(30) * L * 0.4, h(31) * L * 0.4, h(32) * L * 0.4, w * 0.6, a, el, 2); px = nx; py = ny; pz = nz; } },
  };
  let dead = false;
  return {
    obj,
    update(t) {
      if (dead) return false;
      beams.n = rings.n = 0; zseed = 0; curT = t; for (const e in pcs) pcs[e].n = 0;
      beams.m.material.uniforms.uPx.value = 3 / VH;
      const ok = plan.frame(t, P);
      for (const L of [beams, rings]) { L.m.geometry.instanceCount = L.n; for (const n in L.A) L.A[n].needsUpdate = true; L.m.visible = L.n > 0; }
      for (const e in pcs) { const q = pcs[e]; q.m.count = q.n; q.m.visible = q.n > 0; q.m.instanceMatrix.needsUpdate = true; q.m.instanceColor.needsUpdate = true; }
      if (!ok) rune.visible = false;
      return ok;
    },
    dispose() { if (dead) return; dead = true; obj.removeFromParent(); rune.material.dispose(); beams.m.material.dispose(); rings.m.material.dispose(); beams.m.geometry.dispose(); rings.m.geometry.dispose(); for (const e in pcs) { pcs[e].m.material.dispose(); pcs[e].m.dispose(); } },
  };
}
export const RUNE_KIT = { RUNE_GEO, RUNE_VS, RUNE_FS, SC, PREMUL };   // 地上大法陣給新版（fx3d/fuse5）共用
