// fx3d/boss.js — Boss 模式「魔紋石巨人」（2026-12-20，外觀 v6 定案：assets/models/rune_golem*.glb，建模 assets/models/src_monsters/export_rune_golem.py）
// 這個檔只管畫面與 Boss 本身的規則（模型、魔紋流動、法陣、丟球、雙球大招、反應、碎岩粉塵、場地、浮字）；
// 進入方式、命中判定的座標換算（space → 世界）、玩家血量、結算畫面在 index.html（搜「Boss 模式」）。
//
// 座標：VR 森林同一套（VR.scene 的公尺，y 朝上）。玩家站在原點的石平台上（平台頂 PLAT_Y）、面向 -z；巨人在 (0, 0, -DIST)、面向 +z（朝玩家）。
// 規則（使用者確認的規格，docs/experiments/boss_golem/GAME.md）：
//   - 兩臂 6 處法陣（肩、肘、手背；錨點＝GLB 的空物件 rc_shoulder/rc_elbow/rc_hand_L/R，法線＝空物件的 +Y）。
//     每輪隨機亮 1～多個、可同色、五元素（火冰雷風地，顏色 fxpalette DOME）。對應屬性打中＝破陣＋扣血；錯屬性＝「無效」。
//     全破 → 硬直跪下 → 下一輪。血越低：每輪法陣越多、丟球越快。
//   - 只有「丟出去的球」和「捏爆」算命中（使用者規則，全遊戲一樣）：index.html 只在這兩個地方把 rel 旗標打開才呼叫 blast()；
//     手上拿著的球、結印、劍、光束不會進來。
//   - 三種反應：
//     (1) 巨人的球打到玩家 → 玩家身上掛那個屬性（6 秒）；再被別屬性的球打中 → 起反應（多扣血、反應名稱浮字）。
//     (2) 玩家的招式打掉來球 → 兩個屬性不同就在空中起反應（爆開＋反應名稱）；同屬性＝抵銷。
//     (3) 雙球大招：巨人雙手各捧一顆不同屬性的球 → 兩球慢慢飛向玩家前方的交會點，中間有連線、玩家腳下有地面圈（預兆）；
//         兩球相撞＝反應大招（打玩家 3 點）；打掉其中一顆＝破解。
//   - 身上碎岩繞圈（肩、前臂）＋粉塵；魔紋從心口往四肢流（emi 貼圖 G/B＝相位），血越少流越快、越亮。
// 效能：巨人 1 個材質（13 個零件＝13 次繪製）、碎岩 4 個 InstancedMesh、粉塵／火花共用 1 個 Points、法陣 6 片平面；低畫質數量減半。
// 特效風格：俐落有力、不要糊光——法陣是細線（canvas 畫的符文環，加法混色、不疊光暈），破陣＝碎片＋一圈細衝擊環；renderOrder 30 以上，不清畫面。
import * as THREE from 'three';
import { GLTFLoader } from 'https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/loaders/GLTFLoader.js';
import { DOME } from './fxpalette.js';

const VQ = new URL(import.meta.url).search;
const BASE = new URL('../assets/models/', import.meta.url).href;
export const DIST = 10, PLAT_Y = 3.6;   // 2026-12-22 使用者：「Boss 要靠著玩家的平台」→ 22 改 10 公尺（胸口貼著平台前緣），球速照距離換算（飛到你面前的時間不變）。2026-12-22（使用者：玩家在 Boss 的腰部處跟他對戰）：平台頂 1.0 → 3.6，眼睛約 5.2 公尺＝巨人的腰帶上緣（全身 12 公尺）
export const EL_NAME = ['火', '冰', '雷', '風', '地'];
// 反應名稱：跟 index.html 的 RX 表同一套（怪物身上的元素反應）
export const RX_NAME = { '0,1': '融化', '0,2': '超載', '0,3': '火旋風', '0,4': '熔岩', '1,2': '碎冰', '1,3': '暴風雪', '1,4': '凍土', '2,3': '雷暴', '2,4': '落雷', '3,4': '沙暴' };
export const rxName = (a, b) => RX_NAME[Math.min(a, b) + ',' + Math.max(a, b)] || '反應';
const CIRCLES = ['rc_shoulder_L', 'rc_elbow_L', 'rc_hand_L', 'rc_shoulder_R', 'rc_elbow_R', 'rc_hand_R'];
const CIRCLE_NAME = { rc_shoulder_L: '左肩', rc_elbow_L: '左肘', rc_hand_L: '左手', rc_shoulder_R: '右肩', rc_elbow_R: '右肘', rc_hand_R: '右手' };
export const MAX_HP = 100, CIRCLE_DMG = 7, KNEEL_DMG = 3;
const col3 = el => new THREE.Color(DOME[el]);

// ---------- 載入（依畫質：fx3d/lod.js 挑 _l／_m／原檔／_u）----------
const LOADS = {};
export function loadGolem() {
  return (LOADS.p || (LOADS.p = (async () => {
    const L = await import('./lod.js' + VQ); const lv = L.level();
    const temple = await import('./skytemple.js' + VQ);   // 場地：雲海上的浮空神殿（程式生成）
    const buf = await L.getGlb('rune_golem', lv); const bytes = buf.byteLength;
    const g = await new GLTFLoader().parseAsync(buf, BASE);
    return { gltf: g, lv, bytes, temple };
  })().catch(e => { LOADS.p = null; throw e; })));
}

// ---------- 共用貼圖：法陣符文環（白色，材質再上色）、圓點 ----------
let _runeTex = null, _dotTex = null;
function runeTex() {
  if (_runeTex) return _runeTex;
  const N = 256, cv = document.createElement('canvas'); cv.width = cv.height = N; const g = cv.getContext('2d'), c = N / 2;
  g.strokeStyle = '#fff'; g.lineCap = 'round';
  const ring = (r, w) => { g.lineWidth = w; g.beginPath(); g.arc(c, c, r, 0, Math.PI * 2); g.stroke(); };
  ring(120, 8); ring(106, 3); ring(70, 5); ring(58, 2);
  for (let i = 0; i < 24; i++) {   // 外圈符文刻痕（直線組合，不用文字）
    const a = i / 24 * Math.PI * 2, r0 = 86, r1 = 106, s = Math.sin(a), co = Math.cos(a), t = (i * 7) % 4;
    g.lineWidth = 5; g.beginPath(); g.moveTo(c + co * r0, c + s * r0); g.lineTo(c + co * r1, c + s * r1);
    if (t === 1) { const a2 = a + 0.08; g.lineTo(c + Math.cos(a2) * r1, c + Math.sin(a2) * r1); }
    if (t === 2) { const a2 = a - 0.07; g.moveTo(c + co * 96, c + s * 96); g.lineTo(c + Math.cos(a2) * 96, c + Math.sin(a2) * 96); }
    if (t === 3) { g.moveTo(c + co * 92, c + s * 92); g.lineTo(c + Math.cos(a + 0.06) * 100, c + Math.sin(a + 0.06) * 100); }
    g.stroke();
  }
  g.lineWidth = 4; g.beginPath();   // 內部六芒星（兩個三角形）
  for (let k = 0; k < 2; k++) for (let i = 0; i <= 3; i++) { const a = (i / 3 + k / 6) * Math.PI * 2 - Math.PI / 2, x = c + Math.cos(a) * 58, y = c + Math.sin(a) * 58; if (i === 0) g.moveTo(x, y); else g.lineTo(x, y); }
  g.stroke(); ring(18, 6);
  _runeTex = new THREE.CanvasTexture(cv); _runeTex.colorSpace = THREE.SRGBColorSpace; _runeTex.anisotropy = 4; return _runeTex;
}
function dotTex() {
  if (_dotTex) return _dotTex;
  const N = 64, cv = document.createElement('canvas'); cv.width = cv.height = N; const g = cv.getContext('2d');
  const gr = g.createRadialGradient(N / 2, N / 2, 0, N / 2, N / 2, N / 2); gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.35, 'rgba(255,255,255,0.85)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = gr; g.fillRect(0, 0, N, N); _dotTex = new THREE.CanvasTexture(cv); return _dotTex;
}
function rng(seed) { let s = seed >>> 0; return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296; }

// ---------- 世界 ----------
export function createBossWorld(scene, opt = {}) {
  const { gltf, lv = 'low' } = opt;
  const LOW = lv === 'low' || !!opt.mobile && lv !== 'ultra';
  const root = new THREE.Group(); root.name = 'bossWorld'; scene.add(root);
  const R = rng(20261220);
  // ---- 場地：雲海上的浮空神殿（skytemple.js，2026-12-22 使用者給的參考圖，整體偏灰）----
  const arena = opt.temple.buildSkyTemple({ low: LOW, py: PLAT_Y, dist: DIST }); root.add(arena.root); const background = arena.background, fog = arena.fog, SEA = opt.temple.SEA;
  const hemi = new THREE.HemisphereLight(0xc9d2de, 0x6f6a62, 1.5); root.add(hemi);
  const sun = new THREE.DirectionalLight(0xffeccb, 2.6); sun.position.set(-26, 30, 4); root.add(sun); root.add(sun.target); sun.target.position.set(0, 0, -DIST);
  const rim = new THREE.DirectionalLight(0xffe2b0, 1.3); rim.position.set(-24, 18, -60); root.add(rim); rim.target.position.set(0, 6, -DIST); root.add(rim.target);
  const rockGeo = new THREE.IcosahedronGeometry(1, 0), _m = new THREE.Matrix4(), _q = new THREE.Quaternion(), _s = new THREE.Vector3(), _p = new THREE.Vector3(), _e = new THREE.Euler();
  // ---- 巨人 ----
  const golem = gltf.scene; golem.position.set(0, 0, -DIST); root.add(golem);
  const N = {}; golem.traverse(o => { N[o.name] = o; });
  const parts = ['pelvis', 'torso', 'head', 'upperarm_L', 'forearm_L', 'hand_L', 'upperarm_R', 'forearm_R', 'hand_R', 'thigh_L', 'shin_L', 'thigh_R', 'shin_R'];
  const REST = {}; for (const p of parts) if (N[p]) REST[p] = { pos: N[p].position.clone(), rot: N[p].rotation.clone() };
  // 2026-12-22 使用者：「手臂和身體的距離拓寬一點，看起來有點亂；手臂大部分用手肘微開、手往中間的姿勢」
  //   ARM_GAP＝兩臂往外移（公尺）；ARM＝平常的姿勢（弧度）：上臂往外張、前臂往內收再往前彎，兩手停在身體前方偏中間
  const ARM_GAP = 0.95, ARM = { upZ: 0.42, upX: -0.2, foZ: -1.5, foX: -0.95 };
  let nar = 0;   // 畫面窄（手機直拿）0～1：巨人連同平台前緣退後 11 公尺、手臂少張一點，手肘的法陣才不會跑出畫面
  const REST_X = {}; for (const p of ['upperarm_L', 'upperarm_R']) if (REST[p]) REST_X[p] = REST[p].pos.x;
  function setNarrow(k) { nar = k; golem.position.z = -DIST - 11 * k; arena.shift(-11 * k); for (const p in REST_X) { REST[p].pos.x = REST_X[p] + ARM_GAP * (1 - 0.8 * k) * Math.sign(REST_X[p]); if (N[p]) N[p].position.x = REST[p].pos.x; } }
  setNarrow(0);
  const flowU = { uTime: { value: 0 }, uSpeed: { value: 0.35 }, uInt: { value: 1.4 }, uGold: { value: new THREE.Color(1.0, 0.66, 0.2) }, uTeal: { value: new THREE.Color(0.1, 0.92, 0.86) }, uHit: { value: 0 }, uHeart: { value: new THREE.Vector3(0, 7.75, 3.25) } };
  const bodyS = [];
  // 使用者：「讓每一塊石頭都有一定的色差」→ 模型裡每塊岩石是獨立的一塊網格：用共用的頂點位置把它們分出來，一塊一個明暗＋一點冷暖／青苔色偏（頂點色，不多一次繪製）
  function tintRocks(geo) {
    const P = geo.attributes.position, n = P.count, id = new Int32Array(n), par = [], key = new Map(), col = new Float32Array(n * 3), tint = new Map(), I = geo.index;
    for (let i = 0; i < n; i++) { const k = (Math.round(P.getX(i) * 2000) + 40000) * 1e10 + (Math.round(P.getY(i) * 2000) + 40000) * 1e5 + Math.round(P.getZ(i) * 2000) + 40000; let w = key.get(k); if (w === undefined) { w = par.length; par.push(w); key.set(k, w); } id[i] = w; }
    const find = x => { while (par[x] !== x) { par[x] = par[par[x]]; x = par[x]; } return x; };
    for (let i = 0, m = I ? I.count : n; i < m; i += 3) { const a = find(id[I ? I.getX(i) : i]); for (let k = 1; k < 3; k++) par[find(id[I ? I.getX(i + k) : i + k])] = a; }
    for (let i = 0; i < n; i++) { const r = find(id[i]); let c = tint.get(r); if (!c) { const v = 0.62 + R() * 0.72, h = R(); c = h < 0.3 ? [v * 1.07, v, v * 0.88] : h < 0.55 ? [v * 0.92, v * 0.98, v * 1.09] : h < 0.7 ? [v * 0.93, v * 1.04, v * 0.88] : [v, v * 0.99, v * 0.96]; tint.set(r, c); } col[i * 3] = c[0]; col[i * 3 + 1] = c[1]; col[i * 3 + 2] = c[2]; }
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  }
  golem.updateMatrixWorld(true); const gInv = golem.matrixWorld.clone().invert();
  golem.traverse(o => {
    if (!o.isMesh) return; o.renderOrder = 2; o.frustumCulled = true;
    o.geometry.computeBoundingSphere(); const bsp = o.geometry.boundingSphere; bodyS.push({ o, c: bsp.center.clone(), r: bsp.radius * 0.72 });
    // 魔紋流動（METHOD.md v3 規格）：emi 貼圖（UV1）＝金紋遮罩；流動相位＝「靜止姿勢裡離胸口心核的距離 / 3 公尺」，
    //   每個零件自己的「零件 → 巨人」靜止矩陣（uRest），所以手臂動起來紋路照樣從心口往手腳跑。每個零件一份材質（本來就是一個零件一次繪製，不多花）
    if (!o.geometry.attributes.color) tintRocks(o.geometry);
    const m = o.material.clone(); o.material = m; m.vertexColors = true; const uRest = { value: gInv.clone().multiply(o.matrixWorld) };
    if (m.emissiveMap) { m.emissiveMap.colorSpace = THREE.NoColorSpace; m.emissiveMap.needsUpdate = true; }
    m.emissive = new THREE.Color(1, 1, 1); m.flatShading = true; m.side = THREE.FrontSide;
    m.onBeforeCompile = sh => {
      Object.assign(sh.uniforms, flowU, { uRest });
      sh.vertexShader = 'uniform mat4 uRest; varying vec3 vRest;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n  vRest = ( uRest * vec4( position, 1.0 ) ).xyz;');
      sh.fragmentShader = 'uniform float uTime, uSpeed, uInt, uHit; uniform vec3 uGold, uTeal, uHeart; varying vec3 vRest;\n' + sh.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
  { float l = dot( diffuseColor.rgb, vec3( 0.3, 0.59, 0.11 ) ); vec3 g = vec3( 1.0, 0.985, 0.955 ) * ( 0.17 + 0.95 * pow( l, 0.6 ) ); diffuseColor.rgb = mix( diffuseColor.rgb, g, 0.9 ); }   // 使用者：整體顏色更偏灰（原本黑石頭 → 灰石頭，留一點原本岩種的色差）`).replace('#include <emissivemap_fragment>', `
#ifdef USE_EMISSIVEMAP
  float vein = smoothstep( 0.12, 0.55, texture2D( emissiveMap, vEmissiveMapUv ).r );
  float ph = length( vRest - uHeart ) / 3.0 + 0.12 * sin( vRest.x * 1.3 + vRest.y * 0.7 ) * sin( vRest.z * 1.1 - vRest.y * 0.5 );
  float pp = fract( ph - uTime * uSpeed );
  float band = smoothstep( 0.0, 0.12, pp ) * ( 1.0 - smoothstep( 0.12, 0.38, pp ) );
  float au = step( 3.1, abs( vRest.x ) ) * smoothstep( 0.18, 0.3, sin( vRest.y * 1.15 + sign( vRest.x ) * 1.4 ) - 0.45 );
  totalEmissiveRadiance = mix( uTeal, uGold, au ) * vein * ( ( 0.75 + 2.2 * band ) * uInt + 3.0 * uHit );   // 被破陣：只有魔紋閃一下（不要整隻變白＝糊光）
#endif`);
    };
    m.customProgramCacheKey = () => 'runeGolemFlow2'; m.needsUpdate = true;
  });
  // ---- 法陣（6 片）：平面＋符文環貼圖；法線＝錨點 +Y 往玩家偏一點（肘的平面朝外側，正面看會變成一條線）----
  const plateGeo = new THREE.CircleGeometry(1.5, 40);
  const circles = CIRCLES.map((name, i) => {
    const a = N[name]; const mat = new THREE.MeshBasicMaterial({ map: runeTex(), color: 0xffffff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -4 });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(3.2, 3.2), mat); mesh.renderOrder = 34; mesh.visible = false; root.add(mesh);
    // 2026-12-21（使用者：光暈髒髒的）：以前底是半透明白色用加法疊在石頭上 → 石紋透出來變成咖啡色。改成先蓋一片同色系的深色底板，亮線畫在乾淨的底上
    const plate = new THREE.Mesh(plateGeo, new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2 })); plate.renderOrder = 33; plate.position.z = -0.03; mesh.add(plate); mat.plate = plate.material;
    return { i, name, label: CIRCLE_NAME[name], a, mesh, mat, el: -1, lit: false, t: 0, flash: 0, brk: 0, inv: 0, P: new THREE.Vector3(), n: new THREE.Vector3() };
  });
  // ---- 碎岩繞圈（肩、前臂各一圈；掛在零件底下跟著動）----
  const debrisMat = new THREE.MeshStandardMaterial({ color: 0x8a8780, roughness: 0.92, flatShading: true });
  const rings = [];
  for (const [part, n0, rad, y0, dir] of [['upperarm_L', 5, 2.5, -0.8, 1], ['upperarm_R', 5, 2.5, -0.8, -1], ['forearm_L', 4, 1.9, -1.2, -1], ['forearm_R', 4, 1.9, -1.2, 1]]) {
    if (!N[part]) continue; const n = LOW ? Math.ceil(n0 * 0.6) : n0;
    const piv = new THREE.Object3D(); piv.position.y = y0; N[part].add(piv);
    const im = new THREE.InstancedMesh(rockGeo, debrisMat, n); im.frustumCulled = false; piv.add(im); { const c = new THREE.Color(); for (let k = 0; k < n; k++) { const v = 0.6 + R() * 0.7; im.setColorAt(k, c.setRGB(v * (0.95 + R() * 0.1), v, v * (0.9 + R() * 0.16))); } }
    const it = []; for (let k = 0; k < n; k++) it.push({ a: k / n * Math.PI * 2 + R() * 0.4, r: rad * (0.85 + R() * 0.3), y: (R() - 0.5) * 1.2, s: 0.2 + R() * 0.3, sp: R() * 6, ax: new THREE.Vector3(R() - 0.5, R() - 0.5, R() - 0.5).normalize() });
    rings.push({ piv, im, it, dir });
  }
  // ---- 胸口的青色晶石（參考圖）：上大下小兩顆菱形，嵌在胸前，跟著上身動 ----
  const gemM = new THREE.MeshBasicMaterial({ vertexColors: true, fog: false });
  if (N.torso) { const p = [], cl = [], o1 = new THREE.OctahedronGeometry(1, 0).toNonIndexed(), P = o1.attributes.position; for (const [y, sx, sy, sz] of [[8.35, 0.62, 1.15, 0.5], [6.75, 0.4, 0.72, 0.4]]) for (let i = 0; i < P.count; i += 3) { const v = [0.95, 0.5, 0.72, 0.36][(i / 3) % 4]; for (let k = 0; k < 3; k++) { p.push(P.getX(i + k) * sx, y + P.getY(i + k) * sy, 4.15 + P.getZ(i + k) * sz); cl.push(0.12 + 0.62 * v * v, 0.42 + 0.58 * v, 0.44 + 0.54 * v); } }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(cl, 3)); const m = new THREE.Mesh(g, gemM); m.name = 'heartGem'; m.renderOrder = 2; root.add(m); m.position.z = -DIST; m.updateMatrixWorld(true); N.torso.attach(m); }
  // ---- 能量絲（參考圖：手臂、肩上飄的青色能量）：扁帶子繞著零件，亮段沿著帶子跑；一個零件一次繪製 ----
  const wispU = { t: { value: 0 }, k: { value: 1 } }, wispM = new THREE.ShaderMaterial({ uniforms: wispU, transparent: true, depthWrite: false, side: THREE.DoubleSide, vertexShader: 'attribute float sd; varying vec2 u; varying float s; void main(){ u = uv; s = sd; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `uniform float t, k; varying vec2 u; varying float s; void main(){ float p = fract(u.x - t * (0.16 + 0.05 * s) + s * 0.37), w = smoothstep(0.0, 0.3, p) * smoothstep(0.62, 0.34, p) * smoothstep(0.0, 0.12, u.x) * smoothstep(1.0, 0.8, u.x); float y = abs(u.y * 2.0 - 1.0), a = w * smoothstep(1.0, 0.15, y); if (a < 0.01) discard; vec3 c = mix(vec3(0.05, 0.62, 0.64), vec3(0.72, 1.0, 0.97), smoothstep(0.45, 0.0, y) * w); gl_FragColor = vec4(c, a * 0.85 * k);\n#include <colorspace_fragment>\n}` });
  for (const [part, rad, y0, y1, n0] of [['upperarm_L', 2.5, 2.4, -1.6, 3], ['upperarm_R', 2.5, 2.4, -1.6, 3], ['forearm_L', 1.9, 0.6, -3.2, 3], ['forearm_R', 1.9, 0.6, -3.2, 3]]) {
    if (!N[part]) continue; const n = LOW ? 2 : n0, SEGS = LOW ? 22 : 40, p = [], u = [], sd = [], idx = [];
    for (let k = 0; k < n; k++) { const a0 = R() * 6.28, turn = (R() < 0.5 ? -1 : 1) * (3.2 + R() * 2.4), b0 = p.length / 3, wd = 0.1 + R() * 0.12, r0 = rad * (0.95 + R() * 0.25), sk = R() * 1.2 - 0.6;
      for (let i = 0; i <= SEGS; i++) { const v = i / SEGS, a = a0 + v * turn, r = r0 * (1 + 0.18 * Math.sin(v * 7 + k * 2) + 0.35 * v * v), y = y0 + (y1 - y0) * v + sk * Math.sin(v * 5 + k); for (const e of [-1, 1]) { p.push(Math.cos(a) * r, y + e * wd * (1 + v), Math.sin(a) * r); u.push(v, (e + 1) / 2); sd.push(k); } if (i < SEGS) { const q = b0 + i * 2; idx.push(q, q + 1, q + 2, q + 1, q + 3, q + 2); } } }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(u, 2)); g.setAttribute('sd', new THREE.Float32BufferAttribute(sd, 1)); g.setIndex(idx);
    const m = new THREE.Mesh(g, wispM); m.renderOrder = 30; m.name = 'wisp'; N[part].add(m);
  }
  // ---- 粒子（粉塵、火花、碎片共用一個 Points，加法混色的另一個給火花）----
  const PN = LOW ? 260 : 600;
  function makePts(additive) {
    const g = new THREE.BufferGeometry(), pos = new Float32Array(PN * 3), col = new Float32Array(PN * 3), sz = new Float32Array(PN);
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.BufferAttribute(col, 3)); g.setAttribute('size', new THREE.BufferAttribute(sz, 1));
    const m = new THREE.ShaderMaterial({ uniforms: { map: { value: dotTex() }, uScale: { value: 600 } }, vertexColors: true, transparent: true, depthWrite: false, blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending,
      vertexShader: 'attribute float size; varying vec3 vC; void main(){ vC = color; vec4 mv = modelViewMatrix * vec4(position,1.0); gl_PointSize = size * 600.0 / max(0.5, -mv.z); gl_Position = projectionMatrix * mv; }',
      fragmentShader: `uniform sampler2D map; varying vec3 vC; void main(){ vec4 t = texture2D(map, gl_PointCoord); ${additive ? 'gl_FragColor = vec4(vC * t.a, t.a);' : 'gl_FragColor = vec4(vC, t.a * 0.55);'} }` });
    const pts = new THREE.Points(g, m); pts.frustumCulled = false; pts.renderOrder = additive ? 36 : 31; root.add(pts);
    return { pts, g, pos, col, sz, life: new Float32Array(PN), vel: new Float32Array(PN * 3), grav: new Float32Array(PN), n0: 0 };
  }
  const dust = makePts(false), spark = makePts(true);
  function emitP(P, x, y, z, vx, vy, vz, life, size, r, g, b, grav = 0) {
    const i = P.n0; P.n0 = (P.n0 + 1) % PN;
    P.pos.set([x, y, z], i * 3); P.vel.set([vx, vy, vz], i * 3); P.col.set([r, g, b], i * 3); P.sz[i] = size; P.life[i] = life; P.grav[i] = grav;
  }
  function tickPts(P, dt) {
    for (let i = 0; i < PN; i++) {
      if (P.life[i] <= 0) { if (P.sz[i]) P.sz[i] = 0; continue; }
      P.life[i] -= dt; const j = i * 3; P.vel[j + 1] -= P.grav[i] * dt;
      P.pos[j] += P.vel[j] * dt; P.pos[j + 1] += P.vel[j + 1] * dt; P.pos[j + 2] += P.vel[j + 2] * dt;
      if (P.life[i] < 0.3) P.sz[i] *= 0.9;
      if (P.life[i] <= 0) P.sz[i] = 0;
    }
    P.g.attributes.position.needsUpdate = P.g.attributes.color.needsUpdate = P.g.attributes.size.needsUpdate = true;
  }
  // ---- 衝擊環（細線環，往外擴散變淡）----
  const shocks = [];
  const ringGeo = new THREE.RingGeometry(0.92, 1, 48);
  function shock(P, n, col, r0, r1, life, ground) {
    const m = new THREE.Mesh(ringGeo, new THREE.MeshBasicMaterial({ color: col, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }));
    m.position.copy(P); if (ground) m.rotation.x = -Math.PI / 2; else if (n) m.quaternion.setFromUnitVectors(_Z, n); m.renderOrder = 35; root.add(m);
    shocks.push({ m, r0, r1, life, t: 0 });
  }
  const _Z = new THREE.Vector3(0, 0, 1), _Y = new THREE.Vector3(0, 1, 0);
  function burst(P, el, n, spd, el2 = -1) {
    const c1 = col3(el), c2 = el2 >= 0 ? col3(el2) : c1;
    for (let k = 0; k < n; k++) { const c = k % 2 ? c2 : c1, d = new THREE.Vector3(R() - 0.5, R() - 0.5, R() - 0.5).normalize().multiplyScalar(spd * (0.4 + R() * 0.8));
      emitP(spark, P.x, P.y, P.z, d.x, d.y, d.z, 0.5 + R() * 0.5, 0.18 + R() * 0.25, c.r, c.g, c.b, 6); }
  }
  // ---- 浮字（canvas 精靈，不擋深度）----
  const labels = [];
  function label(text, P, col = '#ffffff', size = 1.4, life = 1.3) {
    const cv = document.createElement('canvas'); cv.width = 256; cv.height = 72; const g = cv.getContext('2d');
    g.font = 'bold 44px "Noto Sans TC","Microsoft JhengHei",sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.lineWidth = 7; g.strokeStyle = 'rgba(0,0,0,0.85)'; g.strokeText(text, 128, 38); g.fillStyle = col; g.fillText(text, 128, 38);
    const tx = new THREE.CanvasTexture(cv); tx.colorSpace = THREE.SRGBColorSpace;
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tx, transparent: true, depthTest: false, depthWrite: false }));
    sp.scale.set(size * 3.55, size, 1); sp.position.copy(P); sp.renderOrder = 70; root.add(sp); labels.push({ sp, t: 0, life, vy: 0.8 });
    S.lastLabel = text; S.labels.push(text); if (S.labels.length > 40) S.labels.shift();
  }
  // ---- 來球（巨人丟的球）----
  const orbs = [];
  // 2026-12-21（使用者：光暈髒髒的）：以前芯是一塊平的粉色多邊形、光暈是大範圍半透明加法（黑石頭的紋理透出來變咖啡色）。
  //   改成：芯＝圓球，中間白熱、邊緣飽和的元素色，表面有流動的亮紋；光暈＝一般混色、範圍小、貼著球，蓋得住後面的石頭
  const orbCore = new THREE.IcosahedronGeometry(0.5, LOW ? 3 : 4), haloGeo = new THREE.PlaneGeometry(1, 1);
  const ORB_VS = 'varying vec3 vN, vP; varying vec2 vUv2; void main(){ vN = normalize(normalMatrix * normal); vP = position; vUv2 = uv; vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mv; }';
  function makeOrb(el) {
    const fx = opt.fxOrb && opt.fxOrb(el); if (fx) { root.add(fx.obj); return { g: fx.obj, fx }; }   // 使用者：Boss 的特效跟玩家丟出去的攻擊一樣；特效模組沒載到才用下面自己畫的
    const g = new THREE.Group(), c = col3(el), deep = c.clone().multiplyScalar(0.95), uT = { value: 0 };
    const core = new THREE.Mesh(orbCore, new THREE.ShaderMaterial({ uniforms: { uC: { value: c }, uD: { value: deep }, uT }, vertexShader: ORB_VS,
      fragmentShader: `uniform vec3 uC, uD; uniform float uT; varying vec3 vN, vP; void main(){ float f = clamp(normalize(vN).z, 0.0, 1.0);
        vec3 q = vP * 7.0; float w = sin(q.x + 1.7 * sin(q.y * 1.1 + uT * 2.0) + uT * 1.6) * sin(q.y - uT * 2.3 + 1.3 * sin(q.z * 1.4));
        float hot = smoothstep(0.45, 0.98, f + 0.16 * w); vec3 col = mix(uD, uC * 1.25, smoothstep(0.0, 0.55, f)); col = mix(col, vec3(1.0, 0.98, 0.94), hot * 0.92); gl_FragColor = vec4(col, 1.0); #include <colorspace_fragment>
      }`.replace(' #include <colorspace_fragment>', '\n#include <colorspace_fragment>\n') })); g.add(core);
    const shell = new THREE.Mesh(haloGeo, new THREE.ShaderMaterial({ uniforms: { uC: { value: c } }, vertexShader: ORB_VS, transparent: true, depthWrite: false,
      fragmentShader: `uniform vec3 uC; varying vec2 vUv2; void main(){ float r = length(vUv2 - 0.5) * 2.0, a = pow(clamp(1.0 - (r - 0.48) / 0.52, 0.0, 1.0), 2.2); gl_FragColor = vec4(uC * (0.75 + 0.5 * a), a * 0.92);\n#include <colorspace_fragment>\n}` })); shell.scale.setScalar(1.95); g.add(shell);
    const ring = new THREE.Mesh(ringGeo, new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: 0.9, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide })); ring.scale.setScalar(0.85); g.add(ring);
    core.renderOrder = 33; shell.renderOrder = 32; ring.renderOrder = 34; root.add(g); return { g, core, shell, ring, uT };
  }
  // ---- 紅色預警（2026-12-22 使用者：「丟下的法球的攻擊點需要有紅色的預警」）----
  //   地上：圓形攻擊範圍（外框＋斜紋，裡面的紅色由中心往外填，填滿＝打到）＋一條從巨人那邊指向玩家的路線（箭頭往玩家跑）；
  //   空中：來球外面一圈紅色準星（越近縮得越小），看著巨人不用低頭也知道有球要來。一般混色，淺色地磚上也清楚
  const zoneGeo = (() => { const g = new THREE.PlaneGeometry(9, 26); g.rotateX(-Math.PI / 2); g.translate(0, 0, -8.5); return g; })(), retGeo = new THREE.PlaneGeometry(1, 1), ZVS = 'varying vec3 q, w; void main(){ q = position; w = (modelMatrix * vec4(position, 1.0)).xyz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }';
  function redZone(rad) {
    const U = { p: { value: 0 }, t: { value: 0 }, r: { value: rad }, zf: { value: new THREE.Vector3(-6, 15, 9) } };   // zf：平台前緣、後緣（世界 z）、半寬
    const m = new THREE.Mesh(zoneGeo, new THREE.ShaderMaterial({ uniforms: U, transparent: true, depthWrite: false, side: THREE.DoubleSide, vertexShader: ZVS, fragmentShader: `uniform float p, t, r; uniform vec3 zf; varying vec3 q, w; void main(){
      if (w.z < zf.x || w.z > zf.y || abs(w.x) > zf.z) discard; float d = length(q.xz), a = 0.0; vec3 c = vec3(0.9, 0.05, 0.03);
      if (d < r) { float fill = step(d, r * p); a = 0.24 + 0.34 * fill + 0.12 * step(0.5, fract((q.x + q.z) * 1.6)); if (abs(d - r * p) < 0.06) { a = 0.95; c = vec3(1.0, 0.42, 0.3); } }
      if (d < r && d > r - 0.13) a = 0.95;
      if (d >= r && q.z < 0.0 && abs(q.x) < 0.62) { float ch = fract((q.z - abs(q.x) * 0.9) * 0.75 - t * 1.6); a = 0.2 + 0.5 * step(0.62, ch); if (abs(q.x) > 0.55) a = 0.85; }
      a *= 0.78 + 0.22 * sin(t * (8.0 + 10.0 * p)); if (a < 0.02) discard; gl_FragColor = vec4(c, a); }` })); m.renderOrder = 29; m.frustumCulled = false; m.name = 'redZone';
    const ret = new THREE.Mesh(retGeo, new THREE.ShaderMaterial({ uniforms: U, transparent: true, depthWrite: false, depthTest: false, vertexShader: ZVS, fragmentShader: `uniform float p, t; varying vec3 q; void main(){ float d = length(q.xy) * 2.0, g = atan(q.y, q.x) + t * 1.2, a = 0.0;
      if (d > 0.86 && d < 0.96 && fract(g / 6.28318 * 4.0) < 0.72) a = 0.95; if (abs(d - 0.74) < 0.022) a = 0.7; float n = min(abs(q.x), abs(q.y)); if (d > 0.8 && d < 1.0 && n < 0.018) a = 1.0;
      if (a < 0.02) discard; gl_FragColor = vec4(0.96, 0.07, 0.04, a * (0.75 + 0.25 * sin(t * 16.0))); }` })); ret.renderOrder = 38; ret.visible = false; ret.name = 'redReticle';
    root.add(m, ret); return { m, ret, set(pr, t) { U.p.value = pr; U.t.value = t; U.zf.value.set(arena.front(), arena.back(), arena.halfX); m.position.set(playerHead.x, PLAT_Y + 0.035, playerHead.z); }, aim(P, k) { m.rotation.y = Math.atan2(playerHead.x - P.x, playerHead.z - P.z);   /* 箭頭帶指向球飛來的方向 */ ret.visible = true; ret.position.copy(P); ret.lookAt(playerHead); ret.scale.setScalar(k); }, kill() { root.remove(m, ret); m.material.dispose(); ret.material.dispose(); } };
  }
  // 進場預熱用（index.html fxWarmList）：先把紅圈、準星拿出來編好著色器，巨人第一次出手才不會頓一下。回傳收掉的函式
  function warmZone() { const z = redZone(2.3); z.ret.visible = true; return () => { root.remove(z.m, z.ret); z.m.material.dispose(); z.ret.material.dispose(); }; }
  const tether = (() => {   // 雙球大招的連線
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(6), 3));
    const l = new THREE.Line(g, new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false })); l.renderOrder = 33; l.frustumCulled = false; l.visible = false; root.add(l); return l;
  })();
  let comboZone = null;   // 雙球合擊：大一圈的紅色範圍
  // ---- 狀態 ----
  const S = { hp: MAX_HP, maxHp: MAX_HP, round: 0, phase: 'intro', pt: 0, t: 0, throwT: 3, comboT: 0, act: null, aura: null, kneels: 0, broken: 0, wrong: 0,
    rx: { aura: 0, intercept: 0, combo: 0, comboBreak: 0 }, thrown: 0, hitsTaken: 0, labels: [], lastLabel: '', won: false, lv, bytes: opt.bytes || 0, outcome: '' };
  const frac = () => S.hp / S.maxHp;
  function startRound() {
    S.round++; const f = frac(); let n = f > 0.7 ? 1 + (R() < 0.5 ? 1 : 0) : f > 0.4 ? 2 + (R() < 0.5 ? 1 : 0) : 3 + Math.floor(R() * 4);
    n = Math.min(6, n); const idx = [0, 1, 2, 3, 4, 5].sort(() => R() - 0.5).slice(0, n);
    for (const c of circles) { c.lit = false; c.mesh.visible = false; }
    for (const i of idx) { const c = circles[i]; c.lit = true; c.el = Math.floor(R() * 5); c.t = 0; c.brk = 0; c.mesh.visible = true; c.mat.color.copy(col3(c.el)); }
    S.phase = 'fight'; S.pt = 0; S.throwT = 2.2;
    opt.onRound && opt.onRound(S.round, n);
  }
  // 依血量：丟球間隔（秒）、球速（m/s）
  const throwGap = () => 5.2 - 2.6 * (1 - frac());
  const orbSpeed = o => (8 + 5 * (1 - frac())) * (o.g.position.distanceTo(playerHead) - 1.15) / 28.2;   // 照「這顆球實際要飛的距離」換算（扣掉打中半徑；28.2＝原本 22 公尺版量到的飛行距離）：巨人靠多近，飛到你面前的時間都一樣
  const playerHead = new THREE.Vector3();
  // ---- 動作 ----
  function act(kind, side) { S.act = { kind, side, t: 0, done: false, orb: null, orb2: null }; }
  function spawnHeld(side, el) {   // 蓄力時球在掌心（跟著手動）
    const o = makeOrb(el); o.el = el; o.side = side; o.held = true; o.t = 0; o.vel = new THREE.Vector3(); o.alive = true; o.combo = false; orbs.push(o); return o;
  }
  function orbWorld(side, out) { const n = N['orb_' + side]; return n ? n.getWorldPosition(out) : out.set(side === 'L' ? 4 : -4, 3, -DIST + 1.5); }
  // 雙球合擊的會合點：玩家和巨人之間、離玩家 4.5 公尺（玩家貼近前緣時縮短，不會跑進巨人身體裡）、高 2.6 公尺；飛行中一直跟著玩家
  function comboAt(out) { const gx = golem.position.x - playerHead.x, gz = golem.position.z - playerHead.z, d = Math.hypot(gx, gz) || 1, k = Math.min(4.5, Math.max(1.8, d - 5)); return out.set(playerHead.x + gx / d * k, PLAT_Y + 2.6, playerHead.z + gz / d * k); }
  function release(o, target, speed) {
    o.held = false; o.t = 0; o.vel.copy(target).sub(o.g.position).normalize().multiplyScalar(speed);
    o.d0 = Math.max(1, o.g.position.distanceTo(playerHead)); o.sp = speed; o.T = Math.max(1, o.d0 / Math.max(0.5, speed));   // T：預定飛行時間（站著不動時打到的時間）
    S.thrown++;
  }
  function killOrb(o, fx = true) {
    if (!o.alive) return; o.alive = false; root.remove(o.g); if (o.fx) o.fx.dispose(); else o.g.traverse(x => { if (x.material) x.material.dispose(); });
    if (o.warn) { o.warn.kill(); o.warn = null; }
    if (fx) burst(o.g.position, o.el, LOW ? 10 : 20, 5);
  }
  // 姿勢：目標旋轉（相對靜止姿勢），每格往目標插值
  const TGT = {}; for (const p of parts) TGT[p] = { x: 0, y: 0, z: 0, dy: 0 };
  function setPose(t) {
    for (const p of parts) { const q = TGT[p]; q.x = q.y = q.z = q.dy = 0; }
    const br = Math.sin(t * 0.9) * 0.025;   // 呼吸、晃動
    TGT.torso.x = 0.04 + br; TGT.head.y = Math.sin(t * 0.37) * 0.12; for (const [q, g] of [['L', 1], ['R', -1]]) { const b2 = Math.sin(t * 0.9 + (g > 0 ? 0 : 0.8)) * 0.03; TGT['upperarm_' + q].z = (ARM.upZ - 0.3 * nar + b2) * g; TGT['upperarm_' + q].x = ARM.upX; TGT['forearm_' + q].z = (ARM.foZ + 0.45 * nar - b2) * g; TGT['forearm_' + q].x = ARM.foX + b2; TGT['hand_' + q].z = 0.2 * g; }
    const A = S.act;
    if (S.phase === 'kneel' || S.phase === 'dead') {
      const k = S.phase === 'dead' ? 1 : Math.min(1, S.pt / 0.5);
      TGT.pelvis.dy = -1.55 * k; TGT.thigh_L.x = -1.05 * k; TGT.shin_L.x = 1.5 * k; TGT.thigh_R.x = -0.2 * k; TGT.shin_R.x = 1.6 * k;
      TGT.torso.x = 0.45 * k; TGT.head.x = 0.25 * k; TGT.upperarm_L.x = -0.35 * k; TGT.upperarm_R.x = -0.55 * k; TGT.forearm_R.x = -0.4 * k; TGT.upperarm_L.z = 0.3; TGT.upperarm_R.z = -0.34; TGT.forearm_L.z = -0.45; TGT.forearm_R.z = 0.4;
      if (S.phase === 'dead') { TGT.torso.x = 0.75; TGT.head.x = 0.5; TGT.upperarm_L.x = -0.9; TGT.upperarm_R.x = -0.9; }
    } else if (A && A.kind === 'throw') {
      const s = A.side, u = A.t / 1.4, up = 'upperarm_' + s, fa = 'forearm_' + s, sg = s === 'L' ? 1 : -1;
      if (u < 0.62) { const k = Math.min(1, u / 0.5); TGT[up].x = 2.5 * k; TGT[up].z = (ARM.upZ - 0.12 * k) * sg; TGT[fa].z = ARM.foZ * (1 - 0.8 * k) * sg; TGT[fa].x = -0.6 * k; TGT.torso.y = 0.25 * sg * k; }   // 舉過頭往後、上身扭
      else { const k = Math.min(1, (u - 0.62) / 0.15); TGT[up].x = 2.5 - 3.4 * k; TGT[up].z = 0.3 * sg; TGT[fa].z = (-0.2 - 0.35 * k) * sg; TGT[fa].x = -0.6 + 0.4 * k; TGT.torso.y = 0.25 * sg * (1 - 1.6 * k); TGT.torso.x = 0.04 + 0.18 * k; }   // 往前揮下
    } else if (A && A.kind === 'combo') {
      const k = Math.min(1, A.t / 0.8);
      for (const s of ['L', 'R']) { const sg = s === 'L' ? 1 : -1; TGT['upperarm_' + s].x = -0.95 * k; TGT['upperarm_' + s].z = (ARM.upZ - 0.5 * k) * sg; TGT['forearm_' + s].z = ARM.foZ * (1 - 0.65 * k) * sg; TGT['forearm_' + s].x = -0.5 * k; }
      TGT.torso.x = -0.08 * k; TGT.head.x = -0.15 * k;
    }
  }
  function applyPose(dt) {
    const a = 1 - Math.exp(-dt * (S.phase === 'dead' ? 2.5 : 7));
    for (const p of parts) {
      const o = N[p]; if (!o) continue; const r0 = REST[p], q = TGT[p];
      o.rotation.x += (r0.rot.x + q.x - o.rotation.x) * a; o.rotation.y += (r0.rot.y + q.y - o.rotation.y) * a; o.rotation.z += (r0.rot.z + q.z - o.rotation.z) * a;
      o.position.y += (r0.pos.y + q.dy - o.position.y) * a;
    }
  }
  // ---- 打擊判定（index.html 呼叫；座標都是 VR.scene 世界公尺）----
  const _v = new THREE.Vector3(), _w = new THREE.Vector3();
  // 法陣、來球的世界位置每格算好
  function updAnchors() {
    golem.updateMatrixWorld(true);
    for (const c of circles) {
      c.a.getWorldPosition(c.P); if (c.name[3] === 'e') { c.P.x += (c.name.endsWith('L') ? 1 : -1) * (0.35 - 0.95 * nar); c.P.y += 0.7 + 0.5 * nar; }   /* 手肘彎起來之後離手太近、兩片法陣會疊到 → 手肘那片往外上移（畫面和判定一起移） */
      c.n.set(0, 1, 0).applyQuaternion(c.a.getWorldQuaternion(_q));
      _v.copy(playerHead).sub(c.P).normalize(); c.n.lerp(_v, 0.55).normalize();   // 往玩家偏（肘的平面朝外側，正面看會變一條線）
      c.mesh.position.copy(c.P).addScaledVector(c.n, 0.12).addScaledVector(_v, 2.3);   /* 往玩家推 2.3 公尺：不會被肩膀、手臂的石頭切掉半片（只動畫面，命中判定的 c.P 不變） */ c.mesh.quaternion.setFromUnitVectors(_Z, c.n);
    }
  }
  function hitCircle(c, el, P) {
    if (!c.lit) return 'none';
    if (el !== c.el) {
      if (c.inv <= 0) { label('無效', c.P.clone().add(_v.set(0, 1.6, 0)), '#c8c8c8', 1.3); c.inv = 0.45; c.flash = 0.25; S.wrong++; opt.onWrong && opt.onWrong(c); }
      return 'wrong';
    }
    c.lit = false; c.brk = 0.001; S.broken++;
    burst(c.P, c.el, LOW ? 22 : 44, 9); shock(c.P, c.n, DOME[c.el], 0.6, 4.5, 0.45);
    label('破陣', c.P.clone().add(_v.set(0, 1.8, 0)), '#' + col3(c.el).getHexString(), 1.6);
    hurt(CIRCLE_DMG);
    opt.onBreak && opt.onBreak(c);
    if (S.phase === 'fight' && !circles.some(x => x.lit)) kneel();
    return 'break';
  }
  function hurt(d) {
    if (S.phase === 'dead') return; S.hp = Math.max(0, S.hp - d); flowU.uHit.value = 1;
    if (S.hp <= 0) die();
  }
  function kneel() {
    S.phase = 'kneel'; S.pt = 0; S.kneels++; hurt(KNEEL_DMG); if (S.phase === 'dead') return;
    if (S.act) { for (const o of [S.act.orb, S.act.orb2]) if (o && o.held) killOrb(o); S.act = null; }
    label('硬直', golem.position.clone().add(_v.set(0, 9, 0)), '#ffd27a', 2.2, 1.8);
    for (let k = 0; k < (LOW ? 30 : 70); k++) emitP(dust, (R() - 0.5) * 9, SEA + 0.4, -DIST + (R() - 0.5) * 6, (R() - 0.5) * 4, 1 + R() * 2, (R() - 0.5) * 4, 2 + R() * 1.5, 0.9 + R() * 1.2, 0.66, 0.65, 0.63, 0.6);
    opt.onKneel && opt.onKneel(S.kneels);
  }
  function die() {
    S.phase = 'dead'; S.pt = 0; S.won = true; S.outcome = 'win';
    for (const c of circles) { c.lit = false; c.mesh.visible = false; }
    for (const o of orbs.slice()) killOrb(o); clearCombo();
    label('魔紋石巨人　倒下', golem.position.clone().add(_v.set(0, 10, 0)), '#ffd27a', 2.6, 3);
  }
  function clearCombo() { tether.visible = false; if (comboZone) { comboZone.kill(); comboZone = null; } S.comboOn = false; }
  // 世界座標的爆炸（球飛進場地、炸開）：半徑 r（公尺）
  function blastWorld(P, r, el) {
    if (S.phase === 'dead') return { broke: 0, wrong: 0, orbs: 0 };
    updAnchors(); const res = { broke: 0, wrong: 0, orbs: 0 };
    for (const o of orbs) if (o.alive && !o.held && o.g.position.distanceTo(P) < r + 1.1) { interceptOrb(o, el); res.orbs++; }
    let best = null, bd = 1e9;
    for (const c of circles) { const d = c.P.distanceTo(P); if (c.lit && d < r + 1.6) { const h = hitCircle(c, el, P); if (h === 'break') res.broke++; else if (h === 'wrong') res.wrong++; } else if (d < bd) { bd = d; best = c; } }
    return res;
  }
  // 手那一層的爆炸（捏爆、還沒飛出去）：畫面上重疊就算；fn(x,y,z) > 0＝重疊（index.html 的 zbScreen）
  function blastScreen(fn, el) {
    if (S.phase === 'dead') return { broke: 0, wrong: 0, orbs: 0 };
    updAnchors(); const res = { broke: 0, wrong: 0, orbs: 0 };
    for (const o of orbs) if (o.alive && !o.held) { const p = o.g.position; if (fn(p.x, p.y, p.z) > 0) { interceptOrb(o, el); res.orbs++; } }
    for (const c of circles) if (c.lit && fn(c.P.x, c.P.y, c.P.z) > 0) { const h = hitCircle(c, el, c.P); if (h === 'break') res.broke++; else if (h === 'wrong') res.wrong++; }
    return res;
  }
  // 飛行中的球碰到東西了嗎（巨人身體、亮著的法陣、來球）→ index.html 結束這顆球、在碰到的地方爆
  function touch(P, r) {
    if (S.phase === 'dead') return false;
    for (const o of orbs) if (o.alive && !o.held && o.g.position.distanceTo(P) < r + 1.0) return true;
    for (const c of circles) if (c.lit && c.P.distanceTo(P) < r + 1.3) return true;
    for (const o of orbs) if (o.alive && !o.held && o.g.position.distanceTo(P) < 9) return false;   // 巨人貼近後，剛出手的球還在肩膀旁邊：附近有來球時身體不擋，才打得掉
    for (const b of bodyS) { b.o.localToWorld(_w.copy(b.c)); if (_w.distanceTo(P) < r + b.r) return true; }
    return false;
  }
  // 玩家可以走到平台前緣（2026-12-22）：手臂掃過鏡頭時，離鏡頭 1.4～2.6 公尺的石塊用點狀挖空漸漸消失，才不會整個畫面塞滿石頭
  { const seen = new Set(); golem.traverse(o => { if (!o.isMesh) return; for (const m of Array.isArray(o.material) ? o.material : [o.material]) { if (!m || seen.has(m) || !m.isMeshStandardMaterial) continue; seen.add(m); const prev = m.onBeforeCompile, key = m.customProgramCacheKey();
    m.onBeforeCompile = function (sh, r) { if (prev) prev.call(this, sh, r); sh.fragmentShader = sh.fragmentShader.replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
  { float nd = length(vViewPosition); if (nd < 2.6 && (nd - 1.4) / 1.2 < fract(52.9829189 * fract(dot(floor(gl_FragCoord.xy), vec2(0.06711056, 0.00583715))))) discard; }`); };
    m.customProgramCacheKey = () => key + 'near'; m.needsUpdate = true; } }); }
  // 丟球輔助瞄準（index.html 的 vrShot3 在 Boss 模式呼叫）：森林的丟球是「瞄前方 22 公尺的地面」，打不到 10 公尺高的肩膀法陣；
  //   這裡從「丟的水平方向」左右 28° 內挑一個目標（亮著的法陣、飛過來的球；手往上丟＝偏好高的），回傳要瞄的世界座標（來球有預判提前量）。
  //   from：出手點、dirH：水平方向（單位向量）、latY：手往上／下丟的量（-1～1）、SP：球速（公尺／秒）
  function pickAim(from, dirH, latY, SP) {
    updAnchors(); let best = null, bs = 1e9; const pref = 0.15 + 0.4 * Math.max(-1, Math.min(1, latY));
    const cand = []; for (const c of circles) if (c.lit) cand.push({ P: c.P, v: null, w: 1 }); for (const o of orbs) if (o.alive && !o.held) cand.push({ P: o.g.position, v: o.combo ? null : o.vel, w: 0.6 });
    for (const t of cand) {
      const dx = t.P.x - from.x, dz = t.P.z - from.z, dh = Math.hypot(dx, dz) || 1, ha = Math.acos(Math.max(-1, Math.min(1, (dx * dirH.x + dz * dirH.z) / dh)));
      if (ha > 0.49) continue; const el = Math.atan2(t.P.y - from.y, dh), sc = (ha + 0.5 * Math.abs(el - pref)) * t.w;
      if (sc < bs) { bs = sc; best = t; }
    }
    if (!best) return null; const P = best.P.clone();
    if (best.v) { const T = P.distanceTo(from) / SP; P.addScaledVector(best.v, T * 0.85); }
    return P;
  }
  // 丟出去的球稍微轉向：亮著的法陣、飛過來的球
  function aimTargets() { const out = []; for (const c of circles) if (c.lit) out.push(c.P.clone()); for (const o of orbs) if (o.alive && !o.held) out.push(o.g.position.clone()); return out; }
  // V0.3.48 尋敵的候選：亮著的法陣（el＝要的屬性）、飛過來的球（el null＝什麼屬性都能打）；at()：現在的位置，熄了／沒了 → null
  function lockList() { updAnchors(); const out = []; for (const c of circles) if (c.lit) out.push({ el: c.el, at: () => (c.lit ? c.P : null) }); for (const o of orbs) if (o.alive && !o.held) out.push({ el: null, at: () => (o.alive && !o.held ? o.g.position : null) }); return out; }
  function interceptOrb(o, el) {   // 反應 (2)：玩家打掉來球
    const P = o.g.position.clone();
    if (o.combo) { S.rx.comboBreak++; label('破解', P.clone().add(_v.set(0, 1.2, 0)), '#ffe9a8', 1.8, 1.6); clearCombo(); for (const x of orbs) if (x.combo && x !== o) killOrb(x); }
    if (el >= 0 && el !== o.el) { S.rx.intercept++; const nm = rxName(el, o.el); label(nm, P.clone().add(_v.set(0, o.combo ? 2.4 : 1.2, 0)), '#' + col3(el).lerp(col3(o.el), 0.5).getHexString(), 1.6); burst(P, el, LOW ? 24 : 48, 10, o.el); shock(P, null, DOME[o.el], 0.4, 3.2, 0.4, false); opt.onReact && opt.onReact('intercept', nm, el, o.el); }
    else if (!o.combo) label('抵銷', P.clone().add(_v.set(0, 1.2, 0)), '#dddddd', 1.2);
    killOrb(o);
  }
  // ---- 每格 ----
  // ctx：{ head: Vector3（玩家眼睛世界座標）, onHit(dmg, el, rxName|null, kind) }
  function tick(dt, ctx) {
    S.t += dt; S.pt += dt; playerHead.copy(ctx.head); { const k = ctx.aspect ? Math.max(0, Math.min(1, (1.1 - ctx.aspect) / 0.6)) : 0; if (Math.abs(k - nar) > 0.02) setNarrow(k); } arena.tick(S.t); wispU.t.value = S.t; wispU.k.value = S.phase === 'dead' ? Math.max(0, 1 - S.pt) : S.phase === 'kneel' ? 0.35 : 1;
    const f = frac();
    flowU.uTime.value = S.t; flowU.uSpeed.value = 0.35 + 0.9 * (1 - f); flowU.uInt.value = (S.phase === 'dead' ? Math.max(0, 1.4 - S.pt * 0.6) : 1.4 + 1.0 * (1 - f)); flowU.uHit.value = Math.max(0, flowU.uHit.value - dt * 4);
    if (S.aura && (S.aura.t -= dt) <= 0) S.aura = null;
    // 階段
    if (S.phase === 'intro') { if (S.pt > 1.6) startRound(); }
    else if (S.phase === 'kneel') { if (S.pt > 3.6) startRound(); }
    else if (S.phase === 'dead') { if (S.pt > 0.8) golem.position.y = -Math.min(3.5, (S.pt - 0.8) * 1.1); if (S.pt > 0.8 && S.pt < 3.5 && R() < 0.6) emitP(dust, (R() - 0.5) * 10, SEA + 0.4, -DIST + (R() - 0.5) * 7, (R() - 0.5) * 3, 1.5 + R() * 2, (R() - 0.5) * 3, 2.5, 1.2 + R(), 0.42, 0.4, 0.37, 0.3); if (S.pt > 3.2 && !S.winSent) { S.winSent = true; opt.onWin && opt.onWin(); } }
    else if (S.phase === 'fight' && !S.act && !S.comboOn) {
      S.throwT -= dt;
      if (S.throwT <= 0) {
        const doCombo = S.round >= 2 && R() < (f < 0.5 ? 0.42 : 0.28);
        if (doCombo) { act('combo'); const e1 = Math.floor(R() * 5); let e2 = Math.floor(R() * 4); if (e2 >= e1) e2++; S.act.orb = spawnHeld('L', e1); S.act.orb2 = spawnHeld('R', e2); S.act.orb.combo = S.act.orb2.combo = true; }
        else { const side = R() < 0.5 ? 'L' : 'R'; act('throw', side); S.act.orb = spawnHeld(side, Math.floor(R() * 5)); }
      }
    }
    // 動作進行
    const A = S.act;
    if (A) {
      A.t += dt;
      if (A.kind === 'throw') {
        if (A.t >= 1.4 * 0.7 && A.orb && A.orb.held) release(A.orb, playerHead, orbSpeed(A.orb));
        if (A.t >= 1.4) { S.act = null; S.throwT = S.hold ? 1e9 : throwGap(); }
      } else if (A.kind === 'combo') {
        if (A.t >= 1.6 && A.orb && A.orb.held) {   // 兩顆一起丟向交會點（玩家前方 4.5 公尺、高 2.6 公尺）
          const M = S.comboM = comboAt(new THREE.Vector3());
          release(A.orb, M, 0); release(A.orb2, M, 0); S.comboOn = true; S.comboT = 0; S.comboDur = 3.2 - 0.8 * (1 - f);
          A.orb.from = A.orb.g.position.clone(); A.orb2.from = A.orb2.g.position.clone();
          tether.visible = true; if (!comboZone) comboZone = redZone(3.6);
          label('雙球合擊', M.clone().add(_v.set(0, 2.2, 0)), '#ff9a7a', 0.9, 1.4);
        }
        if (A.t >= 1.8) { S.act = null; S.throwT = S.hold ? 1e9 : throwGap() + 1; }
      }
    }
    if (S.phase === 'fight') { const a = Math.max(-0.35, Math.min(0.35, Math.atan2(playerHead.x - golem.position.x, playerHead.z - golem.position.z))); golem.rotation.y += (a - golem.rotation.y) * (1 - Math.exp(-dt * 1.5)); }   // 巨人慢慢轉身面向玩家（上限 20°，手臂才不會掃進平台）
    setPose(S.t); applyPose(dt); updAnchors();
    // 法陣外觀
    for (const c of circles) {
      c.inv -= dt; c.flash = Math.max(0, c.flash - dt);
      if (c.lit) { c.t += dt; const pulse = 0.75 + 0.25 * Math.sin(c.t * 5); c.mat.opacity = Math.min(1, c.t * 3) * pulse; c.mesh.scale.setScalar((0.72 + 0.28 * nar) * (1 + 0.04 * Math.sin(c.t * 5))); c.mesh.rotateZ(c.t * 0.6);
        if (c.flash > 0) c.mat.color.setRGB(1, 1, 1); else c.mat.color.copy(col3(c.el)); c.mat.plate.color.copy(col3(c.el)).multiplyScalar(0.1); c.mat.plate.opacity = 0.72 * Math.min(1, c.t * 3); }
      else if (c.brk > 0) { c.brk += dt; const u = c.brk / 0.35; c.mesh.scale.setScalar((0.72 + 0.28 * nar) * (1 + u * 0.8)); c.mat.opacity = Math.max(0, 1 - u); c.mat.plate.opacity = 0.72 * Math.max(0, 1 - u * 2); if (u >= 1) { c.brk = 0; c.mesh.visible = false; } }
    }
    // 來球
    for (const o of orbs) {
      if (!o.alive) continue; o.t += dt;
      if (o.fx) o.fx.update(S.t, dt, o.held ? null : o.vel, o.held ? 0.3 + 0.7 * Math.min(1, o.t / 0.6) : o.combo ? 1.25 : 1); else { o.core.rotation.y += dt * 1.2; o.uT.value = o.t; o.shell.lookAt(ctx.camPos || playerHead); o.ring.lookAt(ctx.camPos || playerHead); o.ring.scale.setScalar(0.85 + 0.12 * Math.sin(o.t * 12)); }
      if (!o.warn && !o.combo) o.warn = redZone(2.3);   // 蓄力時就開始預警
      if (o.held) { orbWorld(o.side, o.g.position); if (!o.fx) o.g.scale.setScalar(0.3 + 0.9 * Math.min(1, o.t / 0.6)); if (o.warn) { o.warn.set(0.3 * Math.min(1, o.t / 0.98), S.t); o.warn.aim(o.g.position, 3.4); } continue; }
      if (o.combo) {
        const u = Math.min(1, S.comboT / S.comboDur), e = u * u * (3 - 2 * u); o.g.position.lerpVectors(o.from, S.comboM, e); o.g.position.y += Math.sin(u * Math.PI) * 0.8;
      } else {
        {   // 2026-12-22 使用者：「boss 的攻擊並不會去追蹤玩家」→ 一直朝玩家現在的位置轉；玩家跑遠時加速，預定時間到了還沒打到就越追越快（只能打掉，走開躲不掉）
          const d = o.g.position.distanceTo(playerHead), sp = Math.min(14, Math.max(o.sp, d / Math.max(0.5, o.T - o.t)));
          _v.copy(playerHead).sub(o.g.position).normalize(); o.dir = o.dir || o.vel.clone().normalize(); o.dir.lerp(_v, 1 - Math.exp(-dt * 5)).normalize(); o.vsp = (o.vsp || o.sp) + (sp - (o.vsp || o.sp)) * (1 - Math.exp(-dt * 4)); o.vel.copy(o.dir).multiplyScalar(o.vsp);
        }
        o.g.position.addScaledVector(o.vel, dt);
        if (o.warn) { const u = Math.max(0, Math.min(1, 1 - (o.g.position.distanceTo(playerHead) - 1.15) / o.d0)); o.warn.set(0.3 + 0.7 * u, S.t); o.warn.aim(o.g.position, 3.4 - 1.5 * u); }
        if (o.g.position.distanceTo(playerHead) < 1.15) { playerHit(o, ctx); killOrb(o, true); continue; }
        if (o.t > 12 || o.g.position.y < 0) killOrb(o, true);
      }
      if (R() < (LOW ? 0.35 : 0.8)) { const c = col3(o.el); emitP(spark, o.g.position.x, o.g.position.y, o.g.position.z, (R() - 0.5), (R() - 0.5), (R() - 0.5), 0.35, 0.25, c.r, c.g, c.b); }
    }
    // 雙球大招：連線＋地面圈；相撞＝反應大招
    if (S.comboOn) {
      S.comboT += dt; S.comboM.lerp(comboAt(_v), 1 - Math.exp(-dt * 3)); const cs = orbs.filter(o => o.alive && o.combo);
      if (cs.length === 2) {
        const p = tether.geometry.attributes.position; p.setXYZ(0, ...cs[0].g.position.toArray()); p.setXYZ(1, ...cs[1].g.position.toArray()); p.needsUpdate = true;
        tether.material.opacity = 0.5 + 0.5 * Math.sin(S.comboT * 18); tether.material.color.copy(col3(cs[0].el)).lerp(col3(cs[1].el), 0.5);
        const u = Math.min(1, S.comboT / S.comboDur); if (comboZone) { comboZone.set(u, S.t); comboZone.aim(S.comboM, 6 - 2.6 * u); }
        if (S.comboT >= S.comboDur) {   // 相撞
          const nm = rxName(cs[0].el, cs[1].el); S.rx.combo++;
          burst(S.comboM, cs[0].el, LOW ? 40 : 90, 14, cs[1].el); if (opt.fxBoom) { opt.fxBoom(cs[0].el, S.comboM, 5); opt.fxBoom(cs[1].el, S.comboM, 4); } shock(S.comboM, null, DOME[cs[0].el], 0.5, 9, 0.6, false); shock(new THREE.Vector3(playerHead.x, PLAT_Y + 0.05, playerHead.z), null, DOME[cs[1].el], 0.5, 7, 0.6, true);
          label(nm + '・合擊', S.comboM.clone().add(_v.set(0, 2.2, 0)), '#ff9a7a', 2, 1.8);
          for (const o of cs) killOrb(o, false); clearCombo();
          S.hitsTaken++; ctx.onHit && ctx.onHit(3, cs[0].el, nm, 'combo');
          opt.onReact && opt.onReact('combo', nm, cs[0].el, cs[1].el);
        }
      } else clearCombo();
    }
    for (let n = orbs.length - 1; n >= 0; n--) if (!orbs[n].alive) orbs.splice(n, 1);
    // 碎岩繞圈（血越少越快）
    const spd = 1.4 + 2.2 * (1 - f);
    for (const rg of rings) {
      for (let k = 0; k < rg.it.length; k++) { const it = rg.it[k], a = it.a + S.t * spd * 0.5 * rg.dir;
        _p.set(Math.cos(a) * it.r, it.y + Math.sin(S.t * 1.3 + k) * 0.15, Math.sin(a) * it.r); _q.setFromAxisAngle(it.ax, S.t * 1.5 + it.sp); _s.setScalar(it.s);
        rg.im.setMatrixAt(k, _m.compose(_p, _q, _s)); }
      rg.im.instanceMatrix.needsUpdate = true;
    }
    // 粉塵：肩、背、前臂往下飄
    if (S.phase !== 'dead' && R() < (LOW ? 0.5 : 1)) for (const nm of ['upperarm_L', 'upperarm_R', 'torso', 'forearm_L', 'forearm_R']) if (N[nm] && R() < 0.35) {
      N[nm].getWorldPosition(_w); emitP(dust, _w.x + (R() - 0.5) * 2.5, _w.y + (R() - 0.3) * 2, _w.z + (R() - 0.5) * 2.5, (R() - 0.5) * 0.3, -0.2 - R() * 0.4, (R() - 0.5) * 0.3, 2.5 + R() * 1.5, 0.3 + R() * 0.4, 0.6, 0.59, 0.56, 0.05);
    }
    tickPts(dust, dt); tickPts(spark, dt);
    for (let n = shocks.length - 1; n >= 0; n--) { const s = shocks[n]; s.t += dt; const u = s.t / s.life; if (u >= 1) { root.remove(s.m); s.m.material.dispose(); shocks.splice(n, 1); continue; } s.m.scale.setScalar(s.r0 + (s.r1 - s.r0) * (1 - Math.pow(1 - u, 3))); s.m.material.opacity = 1 - u; }
    for (let n = labels.length - 1; n >= 0; n--) { const l = labels[n]; l.t += dt; l.sp.position.y += l.vy * dt; l.sp.material.opacity = Math.min(1, (l.life - l.t) / 0.3); if (l.t >= l.life) { root.remove(l.sp); l.sp.material.map.dispose(); l.sp.material.dispose(); labels.splice(n, 1); } }
  }
  function playerHit(o, ctx) {   // 反應 (1)：玩家身上掛屬性 → 被別屬性打中起反應
    S.hitsTaken++; let dmg = 1, nm = null;
    if (S.aura && S.aura.el !== o.el) { nm = rxName(S.aura.el, o.el); dmg = 2; S.rx.aura++; S.aura = null; label(nm, playerHead.clone().add(_v.set(0, 0.6, -2.5)), '#ff8a6a', 1.1); opt.onReact && opt.onReact('aura', nm, o.el); }
    else S.aura = { el: o.el, t: 6 };
    ctx.onHit && ctx.onHit(dmg, o.el, nm, 'orb');
  }
  function reset() {
    S.hp = MAX_HP; S.round = 0; S.phase = 'intro'; S.pt = 0; S.t = 0; S.act = null; S.aura = null; S.kneels = 0; S.broken = 0; S.wrong = 0; S.thrown = 0; S.hitsTaken = 0; S.won = false; S.winSent = false; S.outcome = ''; S.hold = false;
    S.rx = { aura: 0, intercept: 0, combo: 0, comboBreak: 0 }; S.labels.length = 0;
    for (const o of orbs.slice()) killOrb(o, false); orbs.length = 0; clearCombo();
    for (const c of circles) { c.lit = false; c.mesh.visible = false; c.brk = 0; }
    golem.position.y = 0; golem.rotation.y = 0; for (const p of parts) { const o = N[p]; if (o) { o.rotation.copy(REST[p].rot); o.position.copy(REST[p].pos); } }
  }
  function stats() {
    return { phase: S.phase, t: +S.t.toFixed(2), hp: S.hp, maxHp: S.maxHp, round: S.round, lit: circles.filter(c => c.lit).map(c => ({ name: c.name, el: c.el })), broken: S.broken, wrong: S.wrong, kneels: S.kneels,
      orbs: orbs.filter(o => o.alive).map(o => ({ el: o.el, held: !!o.held, combo: !!o.combo })), comboOn: !!S.comboOn, aura: S.aura ? S.aura.el : -1, rx: Object.assign({}, S.rx), thrown: S.thrown, hitsTaken: S.hitsTaken,
      won: S.won, lv: S.lv, bytes: S.bytes, lastLabel: S.lastLabel, labels: S.labels.slice(-8), act: S.act ? S.act.kind : '' };
  }
  // 測試／除錯：強制動作
  const dbg = {
    light(spec) { for (const c of circles) { c.lit = false; c.mesh.visible = false; } for (const [i, el] of spec) { const c = circles[i]; c.lit = true; c.el = el; c.t = 0; c.mesh.visible = true; c.mat.color.copy(col3(el)); } S.phase = 'fight'; S.act = null; S.throwT = 99; updAnchors(); },
    circle(i) { updAnchors(); const c = circles[i]; return { P: c.P.toArray(), el: c.el, lit: c.lit }; },
    throwOrb(el, side = 'R') { S.phase = 'fight'; S.hold = true; act('throw', side); S.act.orb = spawnHeld(side, el); S.throwT = 99; },
    combo(e1, e2) { S.phase = 'fight'; S.hold = true; act('combo'); S.act.orb = spawnHeld('L', e1); S.act.orb2 = spawnHeld('R', e2); S.act.orb.combo = S.act.orb2.combo = true; S.throwT = 99; },
    orbs() { return orbs.filter(o => o.alive).map(o => ({ P: o.g.position.toArray(), el: o.el, held: !!o.held, combo: !!o.combo })); },
    hold() { S.throwT = 1e9; S.hold = true; },
    setHp(h) { S.hp = h; if (h <= 0) die(); },
    aura(el) { S.aura = el >= 0 ? { el, t: 6 } : null; },
  };
  function dispose() {
    scene.remove(root);
    root.traverse(o => { if (o.geometry && o.geometry !== orbCore && o.geometry !== ringGeo && o.geometry !== rockGeo && o.geometry !== zoneGeo && o.geometry !== retGeo) o.geometry.dispose(); });
  }
  updAnchors();
  return { root, background, fog, S, warmZone, tick, reset, blastWorld, blastScreen, touch, aimTargets, lockList, pickAim, stats, dbg, dispose, golem, circles, eyeUp: PLAT_Y, walk: arena.walk };
}
