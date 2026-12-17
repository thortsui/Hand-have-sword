// 法陣圖鑑渲染（2026-12-18）：建出遊戲裡每一種法陣，畫合成圖＋每一層單獨的圖（同樣大小、深色背景），量每一層的
//   draw call、三角形、混色方式、貼圖解析度、畫面覆蓋率；並量 canvas 貼圖第一次產生的耗時、上傳 GPU 耗時、第二次（快取／物件池）耗時。
// 只 import 遊戲的 fx3d 模組（不改任何遊戲程式）。結果放在 window.__out，由 seal_run.js 存檔。
const out = { seals: [], errs: [], env: {} };
window.__out = out;
const log = (...a) => { console.log(...a); };
try {
// ── canvas 產生計時：攔 document.createElement('canvas')，記下每張 canvas 建立的時間點（畫圖是同步的：到下一張建立或工廠函式回傳為止）──
let CUR = null;
const _ce = document.createElement.bind(document);
// canvas 強制用 CPU 畫（willReadFrequently）：GPU 加速的 canvas 只是先記指令、等上傳時才真的畫，計時會量不到
const _gc = HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext = function (t, o) { if (t === '2d' && CUR) o = Object.assign({}, o, { willReadFrequently: true }); return _gc.call(this, t, o); };
document.createElement = function (tag, o) { const el = _ce(tag, o); if (CUR && String(tag).toLowerCase() === 'canvas') CUR.push({ cv: el, t: performance.now() }); return el; };
function timed(fn) {
  CUR = []; const t0 = performance.now(); let r, err = null; try { r = fn(); } catch (e) { err = e; } const t1 = performance.now(); const cs = CUR; CUR = null;
  if (err) throw err;
  return { r, ms: t1 - t0, canv: cs.map((c, i) => ({ cv: c.cv, w: c.cv.width, h: c.cv.height, ms: (i + 1 < cs.length ? cs[i + 1].t : t1) - c.t })) };
}
await document.fonts.load('bold 40px "Noto Serif TC"', '臨兵鬥者皆陣列在前火冰雷風土陣急如律令');
const THREE = await import('https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js');
const B = '../../../fx3d/';
const Seal = await import(B + 'seal.js');
const Q = await import(B + 'fxq/core.js');
const D2 = await import(B + 'dual2.js');
const AV = await import(B + 'avatar.js');
const F1S = await import(B + 'fx1/storm.js');
const F2S = await import(B + 'fx2/storm.js');
const F2F = await import(B + 'fx2/fire.js');
const F2I = await import(B + 'fx2/ice.js');

const S = 512, BG = 0x0d0f14;
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1); renderer.setSize(S, S); renderer.setClearColor(BG, 1); renderer.info.autoReset = false; document.body.appendChild(renderer.domElement);
const gl = renderer.getContext();
out.env = { ua: navigator.userAgent, gl: gl.getParameter(gl.VERSION), renderer: (() => { const e = gl.getExtension('WEBGL_debug_renderer_info'); return e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : '?'; })() };
for (const M of [D2, F1S, F2S, F2F, F2I]) { try { M.setViewportHeight && M.setViewportHeight(S); } catch (e) {} }
const finish = () => { const p = new Uint8Array(4); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, p); };

function mkCam(c) {
  const E = c.E ?? 0.6;
  if (c.kind === 'front') { const k = new THREE.OrthographicCamera(-E, E, E, -E, 0.01, 100); k.position.set(0, 0, 20); k.lookAt(0, 0, 0); return k; }
  if (c.kind === 'top') { const k = new THREE.OrthographicCamera(-E, E, E, -E, 0.01, 100); k.position.set(0, 20, 0); k.up.set(0, 0, -1); k.lookAt(0, 0, 0); return k; }
  const k = new THREE.PerspectiveCamera(35, 1, 0.01, 100), d = E * 3.4; k.position.set(0, (c.ty ?? 0) + d * 0.6, d * 0.8); k.lookAt(0, (c.ty ?? 0) + E * 0.1, 0); return k;
}
for (const M of [D2, F1S, F2S, F2F, F2I]) { try { M.setCamera && M.setCamera(mkCam({ kind: 'front' })); } catch (e) {} }

const meshesOf = root => { const a = []; root.traverse(o => { if (o.isMesh || o.isPoints || o.isLine || o.isSprite) a.push(o); }); return a; };
function blendName(m) {
  if (m.blending === THREE.AdditiveBlending) return '加法（additive）';
  if (m.blending === THREE.NormalBlending) return '一般（normal alpha）';
  if (m.blending === THREE.CustomBlending) return m.blendSrc === THREE.OneFactor && m.blendDst === THREE.OneMinusSrcAlphaFactor ? '預乘（one, 1−srcA）≈ 暗處加法' : '自訂';
  return String(m.blending);
}
function meshInfo(m) {
  const mat = m.material, g = m.geometry;
  const triPer = g.index ? g.index.count / 3 : (g.attributes.position ? g.attributes.position.count / 3 : 0);
  const inst = m.isInstancedMesh ? m.count : (g.isInstancedBufferGeometry ? (g.instanceCount === Infinity ? 1 : g.instanceCount) : 1);
  const tex = []; const seen = new Set();
  const addT = (k, v) => { if (v && v.isTexture && v.image && !seen.has(v)) { seen.add(v); tex.push({ k, w: v.image.width, h: v.image.height, canvas: v.image instanceof HTMLCanvasElement }); } };
  if (mat.uniforms) for (const k in mat.uniforms) addT(k, mat.uniforms[k].value); addT('map', mat.map);
  const fs = mat.fragmentShader || '';
  return { obj: m.isInstancedMesh ? 'InstancedMesh' : m.isMesh ? 'Mesh' : m.type, geo: g.type, triPer: Math.round(triPer), inst, mat: mat.type, blend: blendName(mat),
    depthTest: mat.depthTest, depthWrite: mat.depthWrite, side: mat.side === THREE.DoubleSide ? '雙面' : '單面', ro: m.renderOrder, tex,
    fsLen: fs.length, fbm: /fbm|vorE|vn\(/.test(fs), loops: (fs.match(/for\s*\(/g) || []).length, discard: /discard/.test(fs), fwidth: /fwidth/.test(fs) };
}
function shot(scene, cam, only) {
  const all = meshesOf(scene);
  const v0 = all.map(m => m.visible);
  for (const m of all) { const v = m.visible && !m.__hide; m.visible = only ? (only.has(m) && v) : v; }
  renderer.info.reset(); renderer.render(scene, cam);
  const calls = renderer.info.render.calls, tris = renderer.info.render.triangles;
  const px = new Uint8Array(S * S * 4); gl.readPixels(0, 0, S, S, gl.RGBA, gl.UNSIGNED_BYTE, px);
  let cov = 0; for (let i = 0; i < px.length; i += 4) if (px[i] + px[i + 1] + px[i + 2] > 80) cov++;
  const url = renderer.domElement.toDataURL('image/webp', 0.86);
  all.forEach((m, i) => { m.visible = v0[i]; });
  return { calls, tris, cov: +(cov / (S * S)).toFixed(4), url };
}
// 單一 draw call 的層（著色器一次畫完好幾圈）→ 照半徑切出圓環（只是「看」用的分解，實際上還是 1 個 draw call）
async function band(url, E, r0, r1) {
  const img = new Image(); img.src = url; await img.decode();
  const c = _ce('canvas'); c.width = c.height = S; const x = c.getContext('2d');
  x.fillStyle = '#0d0f14'; x.fillRect(0, 0, S, S);
  const k = S / 2 / E; x.save(); x.beginPath(); x.arc(S / 2, S / 2, r1 * k, 0, Math.PI * 2); x.arc(S / 2, S / 2, Math.max(0, r0) * k, 0, Math.PI * 2, true); x.clip(); x.drawImage(img, 0, 0); x.restore();
  x.strokeStyle = 'rgba(255,255,255,0.18)'; x.setLineDash([4, 6]); for (const r of [r0, r1]) if (r > 0) { x.beginPath(); x.arc(S / 2, S / 2, r * k, 0, Math.PI * 2); x.stroke(); }
  const d = x.getImageData(0, 0, S, S).data; let cov = 0; for (let i = 0; i < d.length; i += 4) if (d[i] + d[i + 1] + d[i + 2] > 80) cov++;
  return { url: c.toDataURL('image/webp', 0.86), cov: +(cov / (S * S)).toFixed(4) };
}
const blobOf = (cv, type, q) => new Promise(res => { try { cv.toBlob(b => res(b), type, q); } catch (e) { res(null); } });
async function canvInfo(list) {
  const o = [];
  for (const c of list) {
    const pb = await blobOf(c.cv, 'image/png'), wb = await blobOf(c.cv, 'image/webp', 0.9), png = pb ? pb.size : -1, webp = wb ? wb.size : -1;
    let dec = -1, up = -1; if (wb) { const t0 = performance.now(); const bm = await createImageBitmap(wb); dec = performance.now() - t0;
      const tx = new THREE.Texture(bm); tx.generateMipmaps = true; tx.minFilter = THREE.LinearMipmapLinearFilter; tx.needsUpdate = true; finish(); const t1 = performance.now(); renderer.initTexture(tx); finish(); up = performance.now() - t1; tx.dispose(); bm.close(); }
    const ct = new THREE.CanvasTexture(c.cv); ct.generateMipmaps = true; ct.minFilter = THREE.LinearMipmapLinearFilter; finish(); const t2 = performance.now(); renderer.initTexture(ct); finish(); const upc = performance.now() - t2; ct.dispose();
    let thumb = null; try { const t = _ce('canvas'); t.width = t.height = 192; const x = t.getContext('2d'); x.drawImage(c.cv, 0, 0, 192, 192); thumb = t.toDataURL('image/webp', 0.85); } catch (e) {}
    o.push({ w: c.w, h: c.h, ms: +c.ms.toFixed(2), png, webp, thumb, dec: +dec.toFixed(2), upW: +up.toFixed(2), upC: +upc.toFixed(2) });
  }
  return o;
}
function gpuCost(scene, cam) {   // 第一次畫：貼圖上傳（含 mipmap）＋編著色器＋畫；第二次畫
  const texs = new Set(); for (const m of meshesOf(scene)) { const mat = m.material; if (mat.uniforms) for (const k in mat.uniforms) { const v = mat.uniforms[k].value; if (v && v.isTexture) texs.add(v); } if (mat.map) texs.add(mat.map); }
  finish(); let t0 = performance.now(); for (const t of texs) renderer.initTexture(t); finish(); const up = performance.now() - t0;
  t0 = performance.now(); renderer.compile(scene, cam); finish(); const comp = performance.now() - t0;
  t0 = performance.now(); renderer.render(scene, cam); finish(); const r1 = performance.now() - t0;
  t0 = performance.now(); renderer.render(scene, cam); finish(); const r2 = performance.now() - t0;
  return { upload: +up.toFixed(2), compile: +comp.toFixed(2), render1: +r1.toFixed(2), render2: +r2.toFixed(2), nTex: texs.size };
}

// ── 每個法陣的定義：build(mobile, el) → { root（放進場景的物件）, h（給 dispose 用）}；layers 依 traverse 的網格順序 ──
const W = (h, fn) => ({ root: h.obj, h, upd: fn });
const ext = (mesh, set) => { const m = new THREE.Mesh(mesh.geometry, mesh.material); m.frustumCulled = false; const u = mesh.material.uniforms; for (const k in set) if (u[k]) { if (u[k].value && u[k].value.set && Array.isArray(set[k])) u[k].value.set(...set[k]); else u[k].value = set[k]; } return m; };
const findFS = (root, s) => { let f = null; root.traverse(o => { if (!f && o.isMesh && o.material && (o.material.fragmentShader || '').includes(s)) f = o; }); return f; };
const stackEls = [1, 1, 1, 0, 0, 0, 2, 4];
const SEALS = [
  { id: 'hi_palm', cam: { kind: 'front', E: 0.55 }, els: [1, 2, 3, 4, 5, [0, 1]],
    build: (mob, el = 0) => { const [a, b] = Array.isArray(el) ? el : [el, el]; const h = Seal.createPalmSeal({ el: a, el2: b, mobile: mob }); h.update(1.0, 1 / 60, { fade: 1 }); return { root: h.obj, h }; },
    layers: [{ bands: null }, {}, { bands: [['內環（小符文環＋8 小符字）', 'inner', 0.1, 0.19], ['中心元素篆字', 'center', 0, 0.1]] }, {}, {}] },
  { id: 'hi_ward', cam: { kind: 'front', E: 0.6 }, els: [1, 2, 3, 4, 5],
    build: (mob, el = 0, def = false) => { const h = Seal.createWardSeal(def ? { el, mobile: mob } : { el, mobile: mob, sigLo: 1 }); h.update(1.3, 1.3, 1, 1 / 60); return { root: h.obj, h }; },
    extra: [['遊戲中 0.6 秒後的樣子（符紋淡到 15%，金色光之盾除外）', (mob) => { const h = Seal.createWardSeal({ el: 0, mobile: mob }); h.update(1.3, 1.3, 1, 1 / 60); return { root: h.obj, h }; }]],
    layers: [{}, {}, { bands: [['內環刻度圈（36 刻度）', 'inner', 0.155, 0.195], ['元素圖樣（火苗 ×6）', 'pattern', 0.07, 0.155], ['中心元素篆字', 'center', 0, 0.07]] }, {}, {}, {}] },
  { id: 'hi_ward_ground', cam: { kind: 'obl', E: 0.62 }, els: [1, 2, 3, 4],
    build: (mob, el = 0) => { const h = Seal.createWardSeal({ el, mobile: mob, ground: true, arc: true, sigLo: 1 }); h.update(1.3, 1.3, 1, 1 / 60); const g = new THREE.Group(); g.rotation.x = -Math.PI / 2; g.add(h.obj); return { root: g, h }; },
    layers: [] },
  { id: 'hi_stack', cam: { kind: 'front', E: 1.55 },
    build: (mob) => { const g = new THREE.Group(); stackEls.forEach((e, j) => { const r = Seal.createStackRing({ el: e, mobile: mob }); r.obj.scale.setScalar(Math.pow(1.175, j)); r.obj.renderOrder = 24 + (j & 1); r.set(e, 1, 1.0); g.add(r.obj); }); return { root: g, h: null }; },
    layers: stackEls.map((e, j) => ({ img: j === 0 || j === 7 })) },
  { id: 'hi_fancy', cam: { kind: 'front', E: 0.85 }, els: [1, 2, 3, 4],
    build: (mob, el = 0) => { const h = Seal.createPalmSealFancy({ el, kind: 'orb', mobile: mob }); h.update(1.0, 1.0, { fade: 1 }); return { root: h.obj, h }; },
    layers: [] },
  { id: 'hi_dual2', cam: { kind: 'top', E: 1.2 }, only: [0],
    build: (mob) => { const h = D2.createDual2({ els: [0, 1, 2], mobile: mob, seed: 3 }); for (let t = 0; t <= 1.0; t += 1 / 30) h.update(t); return { root: h.obj, h }; },
    layers: [{ bands: [['外環（雙圈＋48 刻度）', 'outer', 0.91, 1.03], ['符紋帶（反轉）', 'mid', 0.69, 0.87], ['扇區輻條＋內圈', 'inner', 0.27, 0.64]] }] },
  { id: 'avatar_ring', cam: { kind: 'obl', E: 1.0, ty: 0.55 },
    build: (mob) => { const a = AV.createAvatar({ color: 0x4a8cff, mobile: mob, noTag: true }); const ring = a.obj.children.find(c => c.isGroup && c.children.length === 4 && c.children[0].material && c.children[0].material.uniforms && c.children[0].material.uniforms.uA);
      ring.removeFromParent(); ring.visible = true; const u = ring.children[0].material.uniforms; u.uA.value = 1; u.uT.value = 1.2; return { root: ring, h: a }; },
    layers: [] },
  { id: 'vr_ring', cam: { kind: 'top', E: 1.1 },
    build: () => { const pos = [], rgba = [], idx = []; let base = 0;
      for (const [geo, op] of [[new THREE.RingGeometry(0.955, 1, 72), 0.95], [new THREE.RingGeometry(0.8, 0.82, 72), 0.5], [new THREE.CircleGeometry(1, 48), 0.13]]) { geo.rotateX(-Math.PI / 2); const p = geo.attributes.position, ix = geo.index.array;
        for (let i = 0; i < p.count; i++) { pos.push(p.getX(i), p.getY(i), p.getZ(i)); rgba.push(1, 1, 1, op); } for (let i = 0; i < ix.length; i++) idx.push(ix[i] + base); base += p.count; }
      const G = new THREE.BufferGeometry(); G.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); G.setAttribute('color', new THREE.Float32BufferAttribute(rgba, 4)); G.setIndex(idx);
      const m = new THREE.Mesh(G, new THREE.MeshBasicMaterial({ color: 0xff6a1a, vertexColors: true, transparent: true, opacity: 1, depthWrite: false, side: THREE.DoubleSide, forceSinglePass: true }));
      const g = new THREE.Group(); g.add(m); return { root: g, h: null }; },
    layers: [{ bands: [['外環（0.955～1）', 'outer', 0.95, 1.02], ['內環（0.80～0.82）', 'inner', 0.78, 0.84], ['淡淡的圓面', 'fill', 0, 0.78]] }] },
  { id: 'fx1_ult', cam: { kind: 'front', E: 1.08 },
    build: (mob) => { const h = F1S.createUltimate({ mobile: mob }); try { h.update(1.0, 1 / 60, {}); } catch (e) {} const d = findFS(h.obj, 'band(r,an'); const m = ext(d, { uI: 1, uOn: 1, uT: 1.0, uC: 0, uB: 0 }); const g = new THREE.Group(); g.add(m); return { root: g, h }; },
    layers: [{ bands: [['外環（雙圈＋120 刻度＋64 格符文帶）', 'outer', 0.77, 1.03], ['五芒星頂點印記＋0.66 圈', 'mid', 0.53, 0.77], ['內環符文帶（36 格）', 'inner', 0.37, 0.53], ['中心六芒星', 'center', 0, 0.17]] }] },
  { id: 'fx2_storm_rune', cam: { kind: 'front', E: 1.08 },
    build: (mob) => { const h = F2S.createFireTornado({ mobile: mob }); try { h.update(0.8, 1 / 60, { fade: 1, pos: new THREE.Vector3() }); } catch (e) {} const d = findFS(h.obj, 'uSkip'); const m = ext(d, { uCtr: [0, 0, 0], uNrm: [0, 0, 1], uRad: 1, uRA: 1, uRev: 1, uT: 1.0 }); const g = new THREE.Group(); g.add(m); return { root: g, h }; },
    layers: [{ bands: [['外環（雙圈＋28 格符文字）', 'outer', 0.86, 1.01], ['刻度環（48 刻度，反轉）', 'mid', 0.56, 0.66], ['內環（雙圈）', 'inner', 0.22, 0.32]] }] },
  { id: 'fx2_fire_rune', cam: { kind: 'front', E: 0.85 },
    build: (mob) => { const h = F2F.createNova({ mobile: mob }); try { h.update(0.3, 0.3, {}); } catch (e) {} const d = findFS(h.obj, 'uScorch'); const m = ext(d, { uUp: [0, 0, 1], uR: 1, uLift: 0, uA: 1, uRev: 1, uInner: 0, uNearOn: 0, uScorch: 0, uGlow: 0, uT: 1.0, uHB: 1 }); const g = new THREE.Group(); g.add(m); return { root: g, h }; },
    layers: [{ bands: [['外環（雙圈＋34 格符文字）', 'outer', 0.67, 0.81], ['七芒星', 'mid', 0.35, 0.67], ['內環（雙圈＋42 刻度）', 'inner', 0.25, 0.35]] }] },
  { id: 'fx2_ice_rune', cam: { kind: 'top', E: 1.08 },
    build: (mob) => { const h = F2I.createNova({ mobile: mob }); try { h.update(0.3, 0.3, {}); } catch (e) {} const d = findFS(h.obj, 'uMode, uSpin'); const m = ext(d, { uOp: 1, uR: 1.1, uMode: 0, uT: 1.0 }); const g = new THREE.Group(); g.add(m); return { root: g, h }; },
    layers: [{ bands: [['外環（雙圈＋28 格符文字＋雙圈）', 'outer', 0.64, 1.03], ['八芒星（兩個正方形）＋16 條放射線', 'mid', 0.25, 0.64], ['內環（兩個小圈）', 'inner', 0, 0.25]] }] },
  { id: 'q_palm', cam: { kind: 'front', E: 0.55 }, els: [1, 2, 3, 4, 5],
    build: (mob, el = 0) => { const h = Q.createPalmSeal({ el, mobile: mob }); h.update(1.0, 1 / 60, { fade: 1 }); return { root: h.obj, h }; },
    layers: [{}, { bands: [['中環（八角，r 0.36）', 'mid', 0.3, 0.37], ['內環（八角，r 0.2）', 'inner', 0.165, 0.21]] }, {}] },
  { id: 'q_ward', cam: { kind: 'front', E: 0.55 }, els: [1, 2, 3, 4, 5],
    build: (mob, el = 0) => { const h = Q.createWardSeal({ el, mobile: mob }); h.update(1.3, 1.3, 1, 1 / 60); return { root: h.obj, h }; },
    extra: [['森林地面矮牆版（arc）', (mob) => { const h = Q.createWardSeal({ el: 0, mobile: mob, ground: true, arc: true }); h.update(1.3, 1.3, 1, 1 / 60); const g = new THREE.Group(); g.rotation.x = -Math.PI / 2; g.add(h.obj); return { root: g, h, cam: { kind: 'obl', E: 0.62 } }; }]],
    layers: [{}, {}, {}, {}] },
  { id: 'q_stack', cam: { kind: 'front', E: 1.55 },
    build: (mob) => { const g = new THREE.Group(); stackEls.forEach((e, j) => { const r = Q.createStackRing({ el: e, mobile: mob }); r.obj.scale.multiplyScalar(Math.pow(1.175, j)); r.set(e, 1, 1.0); g.add(r.obj); }); return { root: g, h: null }; },
    layers: stackEls.map((e, j) => ({ img: j === 0 || j === 7 })) },
  { id: 'q_dual2', cam: { kind: 'top', E: 1.2 }, only: [0, 1, 2],
    build: (mob) => { const h = Q.createDual2({ els: [0, 1, 2], mobile: mob, seed: 3 }); for (let t = 0; t <= 1.0; t += 1 / 30) h.update(t, 1 / 30); return { root: h.obj, h }; },
    layers: [{ bands: [['外環（細環＋8 菱形刻度）', 'outer', 0.88, 1.02], ['第二圈（×0.62）', 'mid', 0.45, 0.63]] }, {}, {}] },
];

const want = new URLSearchParams(location.search).get('ids');
for (const sd of SEALS) {
  if (want && !want.split(',').includes(sd.id)) continue;
  const rec = { id: sd.id, layers: [], strip: [], extra: [], err: null };
  out.seals.push(rec); log('seal', sd.id);
  try {
    // 1) 電腦版：建（第一次，含 canvas 產生）
    const b1 = timed(() => sd.build(false)); const { root, h } = b1.r;
    const scene = new THREE.Scene(); scene.add(root); const cam = mkCam(sd.cam);
    rec.build1 = +b1.ms.toFixed(2); rec.canv = await canvInfo(b1.canv);
    scene.updateMatrixWorld(true);
    rec.gpu = gpuCost(scene, cam);
    let ms = meshesOf(scene); for (const m of ms) m.__hide = false;
    if (sd.only) { ms.forEach((m, i) => { if (!sd.only.includes(i)) m.__hide = true; }); ms = ms.filter((m, i) => sd.only.includes(i)); }
    const comp = shot(scene, cam, null); rec.comp = comp;
    for (let i = 0; i < ms.length; i++) {
      const m = ms[i], L = (sd.layers && sd.layers[i]) || {};
      const info = meshInfo(m); info.visible = m.visible; info.i = i;
      if (m.visible && L.img !== false) { const s = shot(scene, cam, new Set([m])); info.calls = s.calls; info.tris = s.tris; info.cov = s.cov; info.url = s.url;
        if (L.bands && sd.cam.kind !== 'obl') { info.bands = []; for (const [name, kind, r0, r1] of L.bands) { const bb = await band(s.url, sd.cam.E, r0, r1); info.bands.push({ name, kind, r0, r1, url: bb.url, cov: bb.cov }); } } }
      else if (m.visible) { const s = shot(scene, cam, new Set([m])); info.calls = s.calls; info.tris = s.tris; info.cov = s.cov; }
      rec.layers.push(info);
    }
    // 2) 第二次建同一種（物件池／貼圖快取）
    if (h && h.dispose) { h.dispose(); const b2 = timed(() => sd.build(false)); rec.build2 = +b2.ms.toFixed(2); rec.canv2 = b2.canv.length; if (b2.r.h && b2.r.h.dispose) b2.r.h.dispose(); }
    else { const b2 = timed(() => sd.build(false)); rec.build2 = +b2.ms.toFixed(2); rec.canv2 = b2.canv.length; }
    scene.remove(root);
    // 3) 手機版（mobile:true）：只量數字
    try { const bm = timed(() => sd.build(true)); const sc2 = new THREE.Scene(); sc2.add(bm.r.root); sc2.updateMatrixWorld(true);
      let mm = meshesOf(sc2); if (sd.only) { mm.forEach((m, i) => { if (!sd.only.includes(i)) m.visible = false; }); mm = mm.filter((m, i) => sd.only.includes(i)); }
      rec.mob = { build1: +bm.ms.toFixed(2), canv: bm.canv.map(c => ({ w: c.w, h: c.h, ms: +c.ms.toFixed(2) })), layers: mm.map(m => { const x = meshInfo(m); x.visible = m.visible; return x; }) };
      renderer.info.reset(); renderer.render(sc2, cam); rec.mob.calls = renderer.info.render.calls; rec.mob.tris = renderer.info.render.triangles;
      if (bm.r.h && bm.r.h.dispose) bm.r.h.dispose(); } catch (e) { rec.mobErr = String(e && e.message || e); }
    // 4) 其他元素（只要合成圖＋canvas 數）
    for (const el of sd.els || []) {
      try { const bx = timed(() => sd.build(false, el)); const sc3 = new THREE.Scene(); sc3.add(bx.r.root); meshesOf(sc3).forEach((m, i) => { m.__hide = !!sd.only && !sd.only.includes(i); });
        const s = shot(sc3, cam, null); rec.strip.push({ el, url: s.url, calls: s.calls, tris: s.tris, build1: +bx.ms.toFixed(2), canv: bx.canv.map(c => ({ w: c.w, h: c.h, ms: +c.ms.toFixed(2) })) });
        if (bx.r.h && bx.r.h.dispose) bx.r.h.dispose(); } catch (e) { rec.strip.push({ el, err: String(e && e.message || e) }); }
    }
    for (const [name, fn] of sd.extra || []) {
      try { const bx = fn(false); const sc3 = new THREE.Scene(); sc3.add(bx.root); meshesOf(sc3).forEach(m => { m.__hide = false; }); const s = shot(sc3, bx.cam ? mkCam(bx.cam) : cam, null); rec.extra.push({ name, url: s.url, calls: s.calls, tris: s.tris }); if (bx.h && bx.h.dispose) bx.h.dispose(); }
      catch (e) { rec.extra.push({ name, err: String(e && e.message || e) }); }
    }
  } catch (e) { rec.err = String(e && e.stack || e); log('ERR', sd.id, rec.err); }
}

// ── 縮小總覽圖（長邊 2000）：每個法陣的合成圖＋名字 ──
const NAMES = { hi_palm: '手心法印（高）', hi_ward: '結界／光之盾（高）', hi_ward_ground: '森林地面結界（高）', hi_stack: '連印疊陣 8 圈（高）', hi_fancy: '舊版大法陣（未使用）', hi_dual2: '雙手合成地上大法陣（高）',
  avatar_ring: '隊友腳底法陣（連機）', vr_ring: '森林落點範圍圈', fx1_ult: '1 號風格・終焉金陣', fx2_storm_rune: '2 號風格・風暴符文陣', fx2_fire_rune: '2 號風格・火符文陣', fx2_ice_rune: '2 號風格・冰符文陣',
  q_palm: '手心法印（低／中）', q_ward: '結界（低／中）', q_stack: '連印疊陣（低／中）', q_dual2: '雙手合成法陣（低／中）' };
{ const list = out.seals.filter(s => s.comp), cols = 4, cw = 470, ch = 490, rows = Math.ceil(list.length / cols);
  const c = _ce('canvas'); c.width = cols * cw; c.height = rows * ch + 60; const x = c.getContext('2d'); x.fillStyle = '#08090c'; x.fillRect(0, 0, c.width, c.height);
  x.fillStyle = '#e8e2d2'; x.font = 'bold 34px "Noto Serif TC"'; x.fillText('《手出法隨》法陣圖鑑 總覽（合成圖；層數＝draw call）', 20, 44);
  for (let i = 0; i < list.length; i++) { const s = list[i], img = new Image(); img.src = s.comp.url; await img.decode(); const X = (i % cols) * cw + 10, Y = 60 + Math.floor(i / cols) * ch;
    x.drawImage(img, X + 10, Y, 430, 430); x.fillStyle = '#e8e2d2'; x.font = 'bold 24px "Noto Serif TC"'; x.fillText(NAMES[s.id] || s.id, X + 4, Y + 458);
    x.font = '18px "Noto Serif TC"'; x.fillStyle = '#9aa4b2'; x.fillText(`draw call ${s.comp.calls}・三角形 ${s.comp.tris}`, X + 4, Y + 482); }
  out.overview = c.toDataURL('image/png'); }
} catch (e) { out.errs.push(String(e && e.stack || e)); }
out.done = true;
