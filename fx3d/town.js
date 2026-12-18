// 劇情模式（V0.1.32）的城鎮場景、城門、萬年玄冰、連印法陣、回溯時鐘（three.js r170）
// 匯出：
//   buildTown({ mobile, createAvatar }) → { root, background, fog, spots, fx(name), setTime(t), update(dt), npc, dispose }
//     spots[名稱] = { x, z, yaw, pitch }：每一段劇情鏡頭站的位置（第一人稱的眼睛在 x,z，身高另外算）
//     fx(name)：oven 點火、leaves 掃落葉、step 補石階、musicbox 音樂盒、frost 冰鎮酒瓶、log 劈開枯木、doorbox 門口放音樂盒
//     setTime('day'|'night'|'blue')：白天回憶／深夜火海／尾聲的深藍夜色
//   buildGate({ createAvatar, mobile }) → { root, guard, ice: { grow(), slice(), state }, runes: { add(level), clear() }, update(dt) }
//     放在森林裡玩家背後的城門（門面向 -z＝森林）；ice＝萬年玄冰（分左右兩半，火訣一劃就分開、化成白霧）
//   drawClock(ctx, W, H, t, spin)：黑白灰的巨型古老機械時鐘（spin＝指針逆轉的速度，0～1）
//   musicBoxTune(actx)：音樂盒的旋律（WebAudio）
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
// 2026-12-14 場景寫實修正（docs/experiments/scene_review/FIXES_RUNTIME.md）：背景淡化、霧先去彩度、街道雜草（跟 forest2.js 共用；帶同樣的 ?v= → 同一個模組）
const SS = await import('./scenesoft.js' + new URL(import.meta.url).search);
// 2026-12-14 動漫風格 C（畫質低／中；fx3d/animec.js、assets/models/src_lod/make_anime_c.py）：只在 ANIME 分支用，高／極高不經過
const AC = await import('./animec.js' + new URL(import.meta.url).search);
// V0.3.13 刪看不到的面（docs/experiments/CULL_HIDDEN_V0313.md「程式產生的場景」）：劇情室內、城門建好後把鏡頭到不了的三角形拿掉（四個畫質都做）
const CF = await import('./cullfaces.js' + new URL(import.meta.url).search);
// 劇情鏡頭到得了的範圍（長方體，含 VR 頭部 ±1.5 m、高 0.9～2.2）：街上（劇情站位、開場鏡頭、尾聲第三人稱，assets/models/src_scene/cull_hidden.py make_views）
const REACH_STREET = [[-5, 0.9, -2.6], [163.2, 2.4, 6.2]];
// 劇情室內兩間：深夜慘劇 spot (200, −59.4)、晨光鏡前 (240, −60)（鎖 x,z）±1.5 m。兩間同時都在場景裡、中間沒東西擋（鏡前那間沒有側牆）→ 互相看得到外牆，刪面時三個範圍都要背對
const REACH_ROOMS = [REACH_STREET, [[198.5, 0.9, -60.9], [201.5, 2.2, -57.9]], [[238.5, 0.9, -61.5], [241.5, 2.2, -58.5]]];

const V3 = THREE.Vector3, TAU = Math.PI * 2;
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const ease = u => { u = clamp(u, 0, 1); return u * u * (3 - 2 * u); };
let seed = 7; const rnd = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };

// ---------- 貼圖 ----------
function canvasTex(w, h, draw, rep) {
  const cv = document.createElement('canvas'); cv.width = w; cv.height = h; draw(cv.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  if (rep) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rep[0], rep[1]); }
  return t;
}
const cobbleTex = () => canvasTex(256, 256, (x, w, h) => {   // 石板路：不規則的石塊＋深色縫
  x.fillStyle = '#4a4540'; x.fillRect(0, 0, w, h);
  for (let r = 0; r < 8; r++) for (let c = 0; c < 6; c++) {
    const bw = w / 6, bh = h / 8, ox = (r % 2) * bw / 2, l = 60 + rnd() * 40 | 0;
    x.fillStyle = `rgb(${l + 22},${l + 16},${l + 8})`; x.beginPath(); x.roundRect(c * bw + ox + 2, r * bh + 2, bw - 4, bh - 4, 6); x.fill();
    if (c === 5) { x.beginPath(); x.roundRect(ox - bw + 2, r * bh + 2, bw - 4, bh - 4, 6); x.fill(); }
  }
}, [14, 14]);
// 2026-12-14（使用者：建築與地板材質不要重複，即使都是石頭也不共用同一張貼圖）：石頭分四種、木頭分三種，各自一張程式貼圖；
//   每種都記下「一張圖代表幾公尺」（STONE_M），mesh() 依公尺投影 UV（不再 0～1 拉滿整個面 → 轉角不拉伸，stone.md #9）
const STONE_M = { wall: [1.6, 1.6], gate: [2.4, 2.0], step: [2.0, 1.0], inner: [1.2, 1.2], tile: [1.2, 1.2] };
const stoneTex = (kind = 'wall') => canvasTex(256, 256, (x, w, h) => {
  // wall＝一排排長方石磚（4×8：40×20 cm）；gate＝城門大塊灰石（3×5：80×40 cm）；step＝長條石（2×2：1.0×0.5 m，細鑿紋）；inner＝室內粗石（5×8，石塊大小不一）；tile＝地磚（4×4 方磚）
  const K = { wall: [4, 8, '#5c5650', 120, 50, [0, 8, 18]], gate: [3, 5, '#4a4a4c', 105, 40, [0, 2, 4]], step: [2, 2, '#55524c', 135, 25, [0, 4, 10]], inner: [5, 8, '#3e3832', 95, 45, [0, 10, 22]], tile: [4, 4, '#2e2a26', 120, 30, [0, 14, 30]] }[kind];
  x.fillStyle = K[2]; x.fillRect(0, 0, w, h);
  for (let r = 0; r < K[1]; r++) for (let c = -1; c <= K[0]; c++) {
    const bw = w / K[0], bh = h / K[1], ox = kind === 'tile' ? 0 : (r % 2) * bw / 2, l = K[3] + rnd() * K[4] | 0, jw = kind === 'inner' ? (rnd() - 0.5) * bw * 0.3 : 0;
    x.fillStyle = `rgb(${l - K[5][0]},${l - K[5][1]},${l - K[5][2]})`; x.fillRect(c * bw + ox + 2 + jw, r * bh + 2, bw - 4, bh - 4);
    if (kind === 'step') { x.strokeStyle = 'rgba(0,0,0,.12)'; for (let k = 0; k < 30; k++) { const px = c * bw + ox + rnd() * bw; x.beginPath(); x.moveTo(px, r * bh + 4); x.lineTo(px + 3, r * bh + bh - 4); x.stroke(); } }
  }
}, [1, 1]);
const woodTex = (kind = 'door') => canvasTex(128, 256, (x, w, h) => {   // 木板：door＝門、櫃台（4 條 18 cm 板）；floor＝地板（較深、3 條寬板）；gate＝城門（深色厚板）
  const K = { door: [4, '#6a4528', '#5c3a20', '#71492a'], floor: [3, '#4a3220', '#3e2816', '#553a24'], gate: [4, '#3a2a1c', '#32241a', '#42301f'] }[kind];
  x.fillStyle = K[1]; x.fillRect(0, 0, w, h);
  for (let i = 0; i < K[0]; i++) { x.fillStyle = i % 2 ? K[2] : K[3]; x.fillRect(i * w / K[0] + 1, 0, w / K[0] - 2, h); }
  x.strokeStyle = 'rgba(30,18,8,.35)'; for (let k = 0; k < 40; k++) { const px = rnd() * w; x.beginPath(); x.moveTo(px, 0); x.bezierCurveTo(px + 6, h / 3, px - 6, h * 2 / 3, px, h); x.stroke(); }
}, [1, 1]);
// 低畫質（detail 0，使用者 2026-12-14）：程式物件不貼貼圖，用「貼圖平均色 × 材質色」當代表色（一類材質一個顏色，風格一致）
const _avg = new Map();
function texAvg(key, mk) { if (_avg.has(key)) return _avg.get(key); const t = mk(), cv = t.image, x = cv.getContext('2d'), d = x.getImageData(0, 0, cv.width, cv.height).data; let r = 0, g = 0, b = 0; const n = d.length / 4;
  for (let i = 0; i < d.length; i += 4) { r += d[i]; g += d[i + 1]; b += d[i + 2]; } t.dispose(); const c = new THREE.Color().setRGB(r / n / 255, g / n / 255, b / n / 255, THREE.SRGBColorSpace); _avg.set(key, c); return c; }
// 一個「有貼圖的材質」：low＝true → 代表色、沒貼圖；否則貼圖＋userData（mesh() 依公尺投影 UV）
function TM(low, kind, color, extra = {}) {
  const isWood = kind.startsWith('wood:'), k = kind.split(':')[1] || kind, mk = isWood ? () => woodTex(k) : () => stoneTex(k);
  if (low) return M(Object.assign({ color: texAvg(kind, mk).clone().multiply(new THREE.Color(color)) }, extra));
  return M(Object.assign({ color, map: mk(), userData: isWood ? { woodUV: true } : { stoneUV: STONE_M[k] } }, extra));
}
const glowTex = (inner = 'rgba(255,255,255,1)', outer = 'rgba(255,255,255,0)') => canvasTex(64, 64, (x, w) => {
  const g = x.createRadialGradient(w / 2, w / 2, 0, w / 2, w / 2, w / 2); g.addColorStop(0, inner); g.addColorStop(0.35, inner.replace(/[\d.]+\)$/, '0.45)')); g.addColorStop(1, outer); x.fillStyle = g; x.fillRect(0, 0, w, w);
});
const FONT = '"Noto Serif TC","Songti TC",serif';
// 符文法陣（冰藍細線：內外圈、符文格、六芒刻度）
function runeTex(col = '#bfe8ff', glyph = '') {
  return canvasTex(512, 512, (x, w) => {
    const c = w / 2; x.strokeStyle = col; x.fillStyle = col; x.shadowColor = col; x.shadowBlur = 12; x.lineWidth = 4;
    for (const r of [0.47, 0.41, 0.25]) { x.beginPath(); x.arc(c, c, r * w, 0, TAU); x.stroke(); }
    x.lineWidth = 2.5;
    for (let i = 0; i < 6; i++) { const a = i / 6 * TAU, b = a + TAU / 3; x.beginPath(); x.moveTo(c + Math.cos(a) * 0.41 * w, c + Math.sin(a) * 0.41 * w); x.lineTo(c + Math.cos(b) * 0.41 * w, c + Math.sin(b) * 0.41 * w); x.stroke(); }
    x.font = `bold ${0.045 * w}px ${FONT}`; x.textAlign = 'center'; x.textBaseline = 'middle';
    const R = '冰封凍結霜寒玄靈守護界壁萬年神印';
    for (let i = 0; i < 24; i++) { const a = i / 24 * TAU; x.save(); x.translate(c + Math.cos(a) * 0.44 * w, c + Math.sin(a) * 0.44 * w); x.rotate(a + Math.PI / 2); x.fillText(R[i % R.length], 0, 0); x.restore(); }
    if (glyph) { x.font = `bold ${0.2 * w}px ${FONT}`; x.fillText(glyph, c, c); }
  });
}

// ---------- 小積木 ----------
const M = (o) => new THREE.MeshStandardMaterial(Object.assign({ roughness: 0.85, metalness: 0 }, o));
// V0.3.9 木紋修正（docs/experiments/WOOD_AUDIT.md）：BoxGeometry／PlaneGeometry 預設每個面 UV 都是 0～1，
//   整張 woodTex（橫向 4 條木板、木紋直向）被拉滿整個面 → 7 m 寬的地板一條板 1.75 m 寬、2.2 m 的城門一條板 0.55 m 寬，
//   桌面（1.5×1.0）的木紋沿短邊、8 公分厚的桌緣整張圖被壓扁 12 倍。改成依實際公尺投影：
//   木紋（貼圖直向）沿「這塊木頭不跟法線同向的最長軸」，一條木板 0.18 m 寬（真實木板 10～30 cm），貼圖直向長度＝寬的 2 倍（128×256）。
//   材質 userData.woodUV＝true 的才套用（MAT.wood、城門的 wd）；woodD／bark 沒有貼圖，不用改。
const PLANK_W = 0.18, WOOD_TEX_W = PLANK_W * 4, WOOD_TEX_H = WOOD_TEX_W * 2;
function woodUV(geo) {
  const p = geo.attributes.position, n = geo.attributes.normal, uv = geo.attributes.uv; if (!p || !n || !uv) return geo;
  geo.computeBoundingBox(); const s = new THREE.Vector3(); geo.boundingBox.getSize(s); const ext = [s.x, s.y, s.z];
  const order = [0, 1, 2].sort((a, b) => ext[b] - ext[a]);   // 長軸優先
  for (let i = 0; i < p.count; i++) {
    const an = [Math.abs(n.getX(i)), Math.abs(n.getY(i)), Math.abs(n.getZ(i))], na = an.indexOf(Math.max(...an));   // 這個面的法線軸
    const g = order.find(a => a !== na), c = [0, 1, 2].find(a => a !== na && a !== g), P = [p.getX(i), p.getY(i), p.getZ(i)];   // g＝木紋軸、c＝跨紋軸
    uv.setXY(i, P[c] / WOOD_TEX_W, P[g] / WOOD_TEX_H);
  }
  uv.needsUpdate = true; return geo;
}
// 2026-12-14 石頭 UV 依公尺（stone.md #9：原本 BoxGeometry 每面 0～1 拉滿，石層高從 7.5 cm 到 1 m 差 13 倍）：
//   方塊的四個側面沿周長展開（U 在轉角連續，不拉伸），上下面用 x／z；圓柱用弧長；加上物件位置 → 相鄰石塊的石層對齊
function stoneUV(geo, tw, th, off) {
  const p = geo.attributes.position, n = geo.attributes.normal, uv = geo.attributes.uv; if (!p || !n || !uv) return geo;
  geo.computeBoundingBox(); const b = geo.boundingBox, W = b.max.x - b.min.x, D = b.max.z - b.min.z, o = off || [0, 0, 0], cyl = geo.type === 'CylinderGeometry';
  for (let i = 0; i < p.count; i++) { const nx = n.getX(i), ny = n.getY(i), nz = n.getZ(i), x = p.getX(i), y = p.getY(i), z = p.getZ(i); let U, V = y + o[1];
    if (Math.abs(ny) > 0.7) { U = x + o[0]; V = z + o[2]; }
    else if (cyl) U = uv.getX(i) * TAU * Math.max(geo.parameters.radiusTop, geo.parameters.radiusBottom);
    else if (Math.abs(nz) >= Math.abs(nx)) U = nz > 0 ? x - b.min.x : W + D + (b.max.x - x);
    else U = nx > 0 ? W + (b.max.z - z) : 2 * W + D + (z - b.min.z);
    if (Math.abs(ny) <= 0.7 && !cyl) U += o[0] + o[2];
    uv.setXY(i, U / tw, V / th); }
  uv.needsUpdate = true; return geo;
}
function mesh(geo, mat, p, r, par) { if (mat && mat.userData && mat.userData.woodUV) woodUV(geo); if (mat && mat.userData && mat.userData.stoneUV) stoneUV(geo, mat.userData.stoneUV[0], mat.userData.stoneUV[1], p); const m = new THREE.Mesh(geo, mat); if (p) m.position.set(p[0], p[1], p[2]); if (r) m.rotation.set(r[0], r[1], r[2]); if (par) par.add(m); return m; }
// 幾何合併（位置＋法線，轉成非索引）：彩旗繩、鐵鉤一次畫完
function mergeGeos(list) { let nv = 0; list = list.map(g => { const h = g.index ? g.toNonIndexed() : g; nv += h.attributes.position.count; return h; });
  const P = new Float32Array(nv * 3), N = new Float32Array(nv * 3); let o = 0; for (const g of list) { P.set(g.attributes.position.array, o * 3); N.set(g.attributes.normal.array, o * 3); o += g.attributes.position.count; g.dispose(); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(N, 3)); g.computeBoundingSphere(); return g; }
function roofGeo(w, d, h) {   // 兩坡屋頂（沿 x 的屋脊）
  const s = new THREE.Shape(); s.moveTo(-d / 2 - 0.3, 0); s.lineTo(0, h); s.lineTo(d / 2 + 0.3, 0); s.lineTo(-d / 2 - 0.3, 0);
  const g = new THREE.ExtrudeGeometry(s, { depth: w + 0.5, bevelEnabled: false }); g.translate(0, 0, -(w + 0.5) / 2); g.rotateY(Math.PI / 2); return g;
}
// 石屋：front＝面向哪邊（+z 方向的牆有門窗）。win＝窗戶發光的材質（白天暗、夜裡亮）
function house(par, MAT, x, z, w, d, h, ry = 0, opt = {}) {
  const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = ry; par.add(g);
  mesh(new THREE.BoxGeometry(w, h, d), MAT.stone, [0, h / 2, 0], null, g);
  mesh(new THREE.BoxGeometry(w + 0.08, 0.25, d + 0.08), MAT.stoneD, [0, 0.12, 0], null, g);
  mesh(roofGeo(w, d, 1.4 + d * 0.15), opt.roof || MAT.roof, [0, h, 0], null, g);
  if (opt.door !== false) { mesh(new THREE.BoxGeometry(1.0, 2.0, 0.1), MAT.wood, [opt.doorX ?? -w / 4, 1.0, d / 2 + 0.04], null, g); }
  for (const wx of opt.wins || [w / 4]) { mesh(new THREE.BoxGeometry(0.9, 0.8, 0.06), MAT.win, [wx, 1.6, d / 2 + 0.04], null, g); mesh(new THREE.BoxGeometry(1.05, 0.08, 0.14), MAT.woodD, [wx, 1.18, d / 2 + 0.06], null, g); }
  if (h > 4) for (const wx of opt.wins2 || [-w / 4, w / 4]) mesh(new THREE.BoxGeometry(0.8, 0.8, 0.06), MAT.win, [wx, h - 1.2, d / 2 + 0.04], null, g);
  return g;
}
function tree(par, MAT, x, z, s = 1) {
  mesh(new THREE.CylinderGeometry(0.12 * s, 0.18 * s, 1.6 * s, 7), MAT.bark, [x, 0.8 * s, z], null, par);
  for (let k = 0; k < 3; k++) mesh(new THREE.ConeGeometry((1.3 - k * 0.3) * s, 1.5 * s, 8), MAT.leaf, [x, (1.6 + k * 0.75) * s, z], [0, rnd() * TAU, 0], par);
}
function sprite(tex, col, size, add = true) {
  const m = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, color: col, transparent: true, depthWrite: false, blending: add ? THREE.AdditiveBlending : THREE.NormalBlending }));
  m.scale.setScalar(size); return m;
}


// ---------- V0.3.2 寫實人物（assets/models/chars/NN-*.glb，fx3d/chars.js 的 loadChar）----------
// 舊的人形照樣建立、照樣被劇情移動／轉向／放倒；寫實模型載好後「跟著舊人形走」：每格複製位置與旋轉、舊人形的網格藏起來
//   （userData.keep 的子物件不藏，例如她手上的音樂盒）。有在移動＝播 walk，停下＝idle；也可以外部呼叫 act(key, 動作)
// V0.3.14 分批載入（使用者：「高畫質的想辦法壓縮一下 或者分批載入」）：寫實人物不再一建好城鎮就全部一起載
//   ① 一次只載一個（前一個載好才開始下一個）→ 解碼、上傳顯示卡的尖峰不會疊在一起
//   ② 有給「鏡頭位置」（update(dt, focus)）時，離鏡頭 NEAR 公尺內的人物才載；遠的先用舊人形，走近了才換（開場只會載麵包店老闆）
//      沒給 focus 的舊呼叫方式＝照順序一個一個全部載
//   ③ 城門（buildGate）的守衛：城門藏著時 update 不會被呼叫 → 到城門那一幕才載
//   限制：人物模型的快取在 fx3d/chars.js（同一個人物只解析一次、不釋放）→ 這裡沒辦法在離開時釋放；要釋放得改 chars.js（這次不動）
const NEAR = 45;
function charSwapper(loadChar, mobile) {
  const list = [], wait = []; let dead = false, busy = false; const tmp = new V3(), wp = new V3();
  function add(key, a, id) {
    if (!loadChar || !a) return;
    wait.push({ key, a, id });
  }
  function pump(focus) {
    if (busy || dead || !wait.length) return;
    let i = 0;
    if (focus) { i = -1; let bd = NEAR; wait.forEach((w, k) => { const d = w.a.obj.getWorldPosition(wp).distanceTo(focus); if (d < bd) { bd = d; i = k; } }); if (i < 0) return; }
    const [{ key, a, id }] = wait.splice(i, 1);
    busy = true;
    loadChar(id, { mobile }).then(c => {
      busy = false;
      if (dead) { c.dispose(); return; }
      (a.obj.parent || a.obj).add(c.obj);
      const hide = o => { if (o.userData.keep) return; if (o.isMesh || o.isSprite) o.visible = false; for (const k of o.children) hide(k); };
      hide(a.obj);
      list.push({ key, a, c, last: a.obj.position.clone(), mv: 0, force: null });
      if (pend[key]) { const [n, sec] = pend[key]; delete pend[key]; act(key, n, sec); }
    }).catch(e => { busy = false; console.warn('char', id, e); });
  }
  const pend = {};   // 人物還沒載好時收到的 act（之後補上）
  function update(dt, focus) {
    pump(focus);
    for (const e of list) {
      const { a, c } = e;
      c.obj.position.copy(a.obj.position); c.obj.quaternion.copy(a.obj.quaternion); c.obj.visible = a.obj.visible;
      const sp = dt > 0 ? tmp.subVectors(a.obj.position, e.last).setY(0).length() / dt : 0; e.last.copy(a.obj.position);
      e.mv += ((sp > 0.25 ? 1 : 0) - e.mv) * Math.min(1, dt * 6);
      const want = e.force || (e.mv > 0.5 ? 'walk' : 'idle');
      if (c.current !== want) c.play(want, { fade: 0.3, loop: want !== 'wave' });
      if (want === 'walk' && c.actions.walk) c.actions.walk.timeScale = Math.max(0.5, Math.min(1.6, sp / 1.3));
      c.update(dt);
    }
  }
  function act(key, name, sec) { let hit = false; for (const e of list) if (e.key === key) { hit = true; e.force = name; if (sec) setTimeout(() => { if (e.force === name) e.force = null; }, sec * 1000); } if (!hit && wait.some(w => w.key === key)) pend[key] = [name, sec]; }
  function dispose() { dead = true; wait.length = 0; for (const e of list) e.c.dispose(); list.length = 0; }
  return { add, update, act, dispose, list };
}
// V0.3.10：NPC 站位＝assets/models/street/anchors.json 的 npc_baker／npc_florist／npc_crafter／npc_fiancee（腳底 x, y, z），glb 載好後才套（見 afterGlb 第 6 步）
const NPC_AT = { baker: [-0.4, 0.0, -3.4], flower: [38.6, 0.0, -3.1], crafter: [80.7, 0.15, -5.6], fiancee: [162.0, 0.39, -7.6] };
const CHAR_OF = { baker: '04-baker', flower: '05-flower-girl', crafter: '06-crafter', fiancee: '03-fiancee', victim: '03-fiancee' };

// ================= 城鎮 =================
export function buildTown({ mobile = false, createAvatar, glbUrl = null, loadChar = null, detail } = {}) {
  const DL = Math.max(0, Math.min(3, detail ?? (mobile ? 1 : 2))), low = DL === 0;   // 2026-12-14 畫質（0 低～3 極高）：低＝程式物件不貼貼圖、雜草最少
  // 2026-12-14 使用者：「最低的 動漫風格的場景要整個按照動漫風格重建」→ 低、中＝動漫風格 C（頂點色平塗＋平面著色＋漸層天空），高、極高維持寫實
  const ANIME = DL <= 1, acMade = new Map();
  let disposed = false; const winMats = [], lampMats = [];
  seed = 11;
  const root = new THREE.Group(); root.name = 'town';
  const tw = [], anims = [];   // anims：{ t, dur, f(u, dt) }
  const play = (dur, f) => anims.push({ t: 0, dur, f });
  const MAT = {
    stone: TM(low, 'wall', 0xcfc4b4), stoneD: M({ color: 0x7a7066 }), roof: M({ color: 0x8a3e2a }), roof2: M({ color: 0x4a4e5a }),
    // 2026-12-14：台階、室內牆、室內木地板、鏡前地磚各自一張貼圖（使用者：材質不要重複）；收邊用的深色石 trim
    step: TM(low, 'step', 0xd8d0c4), inner: TM(low, 'inner', 0xd8cfc2), floor: TM(low, 'wood:floor', 0xffffff), tile: TM(low, 'tile', 0xc8c0b4), trim: M({ color: 0x5a524a, roughness: 0.8 }),
    // V0.3.9：wood 的 userData.woodUV＝mesh() 依公尺重算木紋 UV（見上面 woodUV）
    wood: TM(low, 'wood:door', 0xffffff), woodD: M({ color: 0x3c2616 }), bark: M({ color: 0x4a3322 }), leaf: M({ color: 0x4f6a34, flatShading: true }),
    win: M({ color: 0x2a2a30, emissive: 0xffb45a, emissiveIntensity: 0.05 }), brick: M({ color: 0x9a5236 }), brass: M({ color: 0xc9a24a, metalness: 0.7, roughness: 0.35 }),
    water: M({ color: 0x5aa0c8, emissive: 0x1a4a6a, roughness: 0.2, metalness: 0.2 }), cloth: M({ color: 0xe8dcc0 }), red: M({ color: 0x8a1a12, roughness: 0.3 }),
  };
  // 地面
  const ground = mesh(new THREE.PlaneGeometry(420, 150), M(low ? { color: texAvg('cobble', cobbleTex), roughness: 0.95 } : { color: 0xffffff, map: cobbleTex(), roughness: 0.95 }), [100, 0, -45], [-Math.PI / 2, 0, 0], root);
  ground.receiveShadow = true;
  // 光
  const hemi = new THREE.HemisphereLight(0xfff1d8, 0x5a4a3a, 2.2), sun = new THREE.DirectionalLight(0xffdca8, 2.0);
  sun.position.set(30, 40, 20); root.add(hemi, sun, sun.target); sun.target.position.set(90, 0, -10);
  const glow = glowTex(), gW = glowTex('rgba(255,255,255,1)');
  const npc = {};
  const mkNpc = (key, o, x, z, yaw) => { if (!createAvatar) return null; const a = createAvatar(Object.assign({ mobile, noTag: true }, o)); a.setPose({ pos: [x, 0, z], yaw, pitch: 0, busy: 0, blockHp: 1 }); a.update(0.016); root.add(a.obj); npc[key] = a; return a; };

  // V0.3.0（使用者：整個城鎮只有一條街，最開頭麵包店、最尾端城門，每間都是獨立商店）：街道沿 +x，北側店面在 z=-4.5 面向 +z、南側在 z=+5.4 面向 -z
  //   佈局規格見 assets/models/street/LAYOUT.md；寫實模型 street.glb 載好後把 proc（程式做的替代房子）藏起來
  const proc = new THREE.Group(); proc.name = 'procStreet'; root.add(proc);
  const spots = {};
  // --- A 麵包店（x≈0）---
  spots.bakery = { x: 0, z: 0, yaw: 0, pitch: -0.12 };
  house(proc, MAT, 0, -6.5, 7, 4, 4.5, 0, { wins: [2], doorX: -2 });
  mesh(new THREE.BoxGeometry(7.2, 0.15, 1.6), M({ color: 0xa83a2a }), [0, 2.9, -3.9], [0.35, 0, 0], proc);   // 店門口的遮陽棚
  const oven = new THREE.Group(); oven.position.set(0.9, 0, -3.3); root.add(oven);
  mesh(new THREE.BoxGeometry(1.4, 0.8, 1.2), MAT.brick, [0, 0.4, 0], null, oven);
  mesh(new THREE.SphereGeometry(0.65, 14, 8, 0, TAU, 0, Math.PI / 2), MAT.brick, [0, 0.8, 0], null, oven);
  mesh(new THREE.CircleGeometry(0.28, 14, 0, Math.PI), M({ color: 0x080606 }), [0, 0.82, 0.64], null, oven);
  const ovenFire = new THREE.Group(); ovenFire.visible = false; oven.add(ovenFire);
  const ovenL = new THREE.PointLight(0xff8a3a, 0, 6, 1.6); ovenL.position.set(0, 0.95, 0.9); oven.add(ovenL);
  for (let i = 0; i < 6; i++) { const s = sprite(glow, 0xff8a30, 0.3); s.position.set((i - 2.5) * 0.07, 0.9, 0.6); s.userData.k = i; ovenFire.add(s); }
  // V0.3.9（使用者看了木頭檢查的對照圖，選「修」）：麵包攤木塊＋麵包、花攤木塊＋花球是程式替代版，glb 有自己的窗台麵包、flower_stall
  //   → 收進 glbHide，street.glb 載好就藏起來（跟 crate 一樣）；glb 沒載到時照舊顯示當備援
  const glbHide = { bakery: [], stall: [] };
  for (let i = 0; i < 5; i++) glbHide.bakery.push(mesh(new THREE.SphereGeometry(0.12, 8, 6), M({ color: 0xc9893a }), [-1.6 + i * 0.3, 1.02, -3.6], null, root));   // 窗台上的麵包
  glbHide.bakery.push(mesh(new THREE.BoxGeometry(1.8, 1.0, 0.6), MAT.wood, [-1.3, 0.5, -3.6], null, root));
  mkNpc('baker', { cls: 'villager', color: 0xd8c8a8, hat: false }, -0.4, -3.4, Math.PI);

  // --- B 中央噴水池廣場（x≈40）---
  spots.plaza = { x: 40, z: 0.5, yaw: 0, pitch: -0.22 };   // 花店門口（石階和落葉都在路上）
  house(proc, MAT, 40, -7.5, 8, 6, 5.5, 0, { wins: [-2.5, 2.5], doorX: 0 });
  const stairsP = new THREE.Group(); stairsP.name = 'stairsP'; proc.add(stairsP);
  for (let k = 0; k < 3; k++) mesh(new THREE.BoxGeometry(3.2, 0.12 * (k + 1), 0.55), MAT.step, [41.5, 0.06 * (k + 1), -2.4 - k * 0.55], null, stairsP);
  const jets = [];
  // 花攤
  glbHide.stall.push(mesh(new THREE.BoxGeometry(1.6, 0.9, 0.8), MAT.wood, [37.3, 0.45, -3.2], null, root));
  const FC = [0xe85a7a, 0xf0c040, 0xf6f0f0, 0xb05ad0, 0xff8a4a];
  for (let i = 0; i < 14; i++) glbHide.stall.push(mesh(new THREE.SphereGeometry(0.07, 6, 5), M({ color: FC[i % 5], emissive: FC[i % 5], emissiveIntensity: 0.15 }), [36.7 + (i % 7) * 0.2, 0.98, -3.0 - (i > 6 ? 0.3 : 0)], null, root));
  mkNpc('flower', { cls: 'villager', color: 0xd86a8a, hat: false, longHair: true, hair: 0x5a3018 }, 38.3, -3.0, Math.PI);
  // 被風吹亂的花瓣和落葉（之後被風捲成一堆）
  const leafMat = [0xe85a7a, 0xc98a3a, 0x8a6a2a, 0xf0c040].map(c => new THREE.MeshStandardMaterial({ color: c, side: THREE.DoubleSide, roughness: 0.9, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));   // 2026-12-14：貼地（y 0.004＋polygonOffset，原本 2 cm 懸空）
  const leaves = []; for (let i = 0; i < (mobile ? 40 : 70); i++) { const m = mesh(new THREE.PlaneGeometry(0.12, 0.08), leafMat[i % 4], [37.5 + rnd() * 6, 0.004, 0.6 - rnd() * 2.6], [-Math.PI / 2, 0, rnd() * TAU], root); m.userData.p0 = m.position.clone(); leaves.push(m); }
  // 塌掉一角的石階（花壇邊緣）
  const stepBroken = mesh(new THREE.BoxGeometry(0.9, 0.25, 0.7), MAT.step, [43.4, 0.06, -2.85], [0.2, 0.3, -0.35], root);
  const stepFix = { p: new V3(43.55, 0.12, -3.0) };

  // --- C 工藝品店（x≈80，室內）---
  spots.shop = { x: 80, z: -0.6, yaw: 0, pitch: -0.24 };   // 工藝品店：正面整個打開，櫃台在門口
  { const g = proc;
    mesh(new THREE.BoxGeometry(8, 4.5, 0.3), MAT.stone, [80, 2.25, -9.5], null, g); mesh(new THREE.BoxGeometry(0.3, 4.5, 5), MAT.stone, [76, 2.25, -7], null, g); mesh(new THREE.BoxGeometry(0.3, 4.5, 5), MAT.stone, [84, 2.25, -7], null, g);
    mesh(new THREE.BoxGeometry(8.4, 0.3, 5.4), MAT.woodD, [80, 4.5, -7], null, g); mesh(roofGeo(8, 5.4, 2), MAT.roof2, [80, 4.6, -7], null, g);
    mesh(new THREE.PlaneGeometry(7.7, 5), MAT.wood, [80, 0.01, -7], [-Math.PI / 2, 0, 0], g);
    for (let r = 0; r < 3; r++) { mesh(new THREE.BoxGeometry(6, 0.06, 0.4), MAT.woodD, [80, 1.4 + r * 0.7, -9.1], null, g); for (let k = 0; k < 8; k++) mesh(new THREE.BoxGeometry(0.2 + rnd() * 0.2, 0.25 + rnd() * 0.2, 0.2), k % 3 ? MAT.brass : MAT.wood, [77.4 + k * 0.72, 1.58 + r * 0.7, -9.1], null, g); }
    mesh(new THREE.BoxGeometry(3.4, 1.0, 0.9), MAT.wood, [80, 0.5, -4.45], null, g);
  }
  const shopL = new THREE.PointLight(0xffc888, 3, 9, 1.5); shopL.position.set(80, 3.3, -5.5); root.add(shopL);
  const mbox = new THREE.Group(); mbox.position.set(80, 1.0, -4.2); root.add(mbox);
  mesh(new THREE.BoxGeometry(0.22, 0.11, 0.15), MAT.brass, [0, 0.055, 0], null, mbox);
  const lid = new THREE.Group(); lid.position.set(0, 0.11, -0.075); mbox.add(lid); mesh(new THREE.BoxGeometry(0.22, 0.02, 0.15), MAT.brass, [0, 0.01, 0.075], null, lid);
  const mGlow = sprite(glow, 0xbfe0ff, 0.01); mGlow.position.set(0, 0.16, 0); mbox.add(mGlow);
  mkNpc('crafter', { cls: 'villager', color: 0x7a6a50, hat: false, hair: 0xb8b2aa, beard: 1 }, 80.7, -5.6, Math.PI);

  // --- D 回家的林蔭小巷（x≈120）---
  spots.lane = { x: 113.5, z: 0.4, yaw: -Math.PI / 2, pitch: -0.18 };   // 林蔭段：看向街尾，枯樹幹橫倒在路中間
  for (let k = 0; k < 7; k++) { tree(proc, MAT, 108 + k * 4, -4.8, 1 + rnd() * 0.4); tree(proc, MAT, 110 + k * 4, 5.8, 1 + rnd() * 0.4); }
  const log = new THREE.Group(); log.position.set(120, 0.3, 0.4); root.add(log);   // 沿 z 橫躺擋住路面：L＝z 小的那半
  const logL = mesh(new THREE.CylinderGeometry(0.28, 0.32, 1.8, 10), MAT.bark, [0, 0, -0.9], [Math.PI / 2, 0, 0], log), logR = mesh(new THREE.CylinderGeometry(0.3, 0.26, 1.8, 10), MAT.bark, [0, 0, 0.9], [Math.PI / 2, 0, 0], log);
  const crate = mesh(new THREE.BoxGeometry(0.6, 0.6, 0.6), MAT.wood, [116.5, 0.3, -2.6], null, root);
  // V0.3.35（使用者：「酒瓶要真的放在木箱上，我要看到酒瓶，而且大概要七個」）：以前「root.add(bottle)」被寫進同一行的註解裡 → 酒瓶從來沒有加進場景。
  //   七瓶：中間一瓶、外圈六瓶（瓶底半徑 8 cm、外圈半徑 19 cm → 都站在 60 cm 見方的箱頂裡面，瓶跟瓶之間留 3 cm）；高矮、顏色各差一點；瓶底插進箱頂 1 cm（不懸空、不共面）
  const bottle = new THREE.Group(); bottle.position.set(116.5, 0.57, -2.6); root.add(bottle);
  const bMats = [0x5a1a2a, 0x2f5a2a, 0x6a3a14].map(c => new THREE.MeshStandardMaterial({ color: c, roughness: 0.15, metalness: 0.1, emissive: 0x000000 }));
  const corkM = M({ color: 0xc9a875 }), frostM = new THREE.MeshStandardMaterial({ color: 0xdff2ff, emissive: 0x4a90c0, emissiveIntensity: 0.5, roughness: 0.2, transparent: true, opacity: 0.9, flatShading: true });
  const frostBits = [];   // 冰鎮時從箱頂往上長的小冰晶（平常藏著）
  for (let k = 0; k < 7; k++) { const a = k * TAU / 6 + 0.3, r = k ? 0.19 : 0, bx = Math.cos(a) * r, bz = Math.sin(a) * r, hh = [1.1, 1, 0.9, 1.05, 0.95, 1, 0.88][k], mt = bMats[k % 3], b1 = new THREE.Group(); b1.position.set(bx, 0, bz); b1.scale.set(1, hh, 1); bottle.add(b1);
    mesh(new THREE.CylinderGeometry(0.07, 0.08, 0.26, 10), mt, [0, 0.13, 0], null, b1); mesh(new THREE.CylinderGeometry(0.025, 0.066, 0.1, 10), mt, [0, 0.305, 0], null, b1);   // 瓶身、瓶肩
    mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.1, 8), mt, [0, 0.40, 0], null, b1); mesh(new THREE.CylinderGeometry(0.021, 0.021, 0.04, 8), corkM, [0, 0.462, 0], null, b1); b1.children.slice(0, 3).forEach(o => (o.userData.glass = 1));   // 瓶頸、軟木塞（插進瓶口 1 cm）
    const fb = mesh(new THREE.ConeGeometry(0.035, 0.16, 5), frostM, [bx + Math.cos(a + 0.9) * 0.095, 0.07, bz + Math.sin(a + 0.9) * 0.095], [0, 0, (k % 2 ? 0.25 : -0.25)], bottle); fb.scale.setScalar(0.001); fb.visible = false; frostBits.push(fb); }
  const slashL = sprite(gW, 0x7fd8ff, 0.01); slashL.position.set(120, 0.6, 0.4); root.add(slashL);

  // --- E 未婚妻的木屋（x≈160，屋外看窗戶；尾聲也用這裡）---
  spots.window = { x: 160.2, z: -1.0, yaw: 0, pitch: -0.05 };
  spots.corner = { x: 154.5, z: 3.5, yaw: -0.5, pitch: -0.05 };   // 尾聲：遠處街角
  { const g = new THREE.Group(); g.position.set(160, 0, -6); proc.add(g);   // 正面牆中間留一扇窗洞（看得到屋裡）
    const W = 7, H = 3.6, wx = 0.8, wy = 1.5, ww = 1.4, wh = 1.1, st = MAT.stone;
    mesh(new THREE.BoxGeometry(W, wy - wh / 2, 0.3), st, [0, (wy - wh / 2) / 2, 0], null, g);
    mesh(new THREE.BoxGeometry(W, H - wy - wh / 2, 0.3), st, [0, (H + wy + wh / 2) / 2, 0], null, g);
    mesh(new THREE.BoxGeometry(W / 2 + wx - ww / 2, wh, 0.3), st, [(-W / 2 + wx - ww / 2) / 2, wy, 0], null, g);
    mesh(new THREE.BoxGeometry(W / 2 - wx - ww / 2, wh, 0.3), st, [(W / 2 + wx + ww / 2) / 2, wy, 0], null, g);
    mesh(new THREE.BoxGeometry(ww + 0.2, 0.1, 0.4), MAT.woodD, [wx, wy - wh / 2, 0.05], null, g); mesh(new THREE.BoxGeometry(0.06, wh, 0.32), MAT.woodD, [wx, wy, 0], null, g);
    mesh(new THREE.BoxGeometry(1.0, 2.0, 0.1), MAT.wood, [-1.6, 1.0, 0.18], null, g);
    mesh(roofGeo(W, 4.6, 2.0), MAT.roof, [0, H, -2.1], null, g);
    mesh(new THREE.BoxGeometry(W, H, 0.3), st, [0, H / 2, -4.3], null, g); mesh(new THREE.BoxGeometry(0.3, H, 4.3), st, [-W / 2, H / 2, -2.15], null, g); mesh(new THREE.BoxGeometry(0.3, H, 4.3), st, [W / 2, H / 2, -2.15], null, g);
    mesh(new THREE.BoxGeometry(W, 0.1, 4.3), MAT.woodD, [0, H - 0.05, -2.15], null, g);
    mesh(new THREE.BoxGeometry(1.4, 0.75, 0.9), MAT.wood, [1.4, 0.38, -1.6], null, g); mesh(new THREE.BoxGeometry(1.5, 0.03, 1.0), MAT.cloth, [1.4, 0.77, -1.6], null, g);
    for (let i = 0; i < 6; i++) mesh(new THREE.SphereGeometry(0.06, 6, 5), M({ color: FC[i % 5] }), [1.2 + (i % 3) * 0.1, 0.95, -1.6 + (i > 2 ? 0.1 : 0)], null, g);
    const candle = sprite(glow, 0xffb860, 0.35); candle.position.set(1.8, 0.95, -1.5); g.add(candle);
    const inL = new THREE.PointLight(0xffb060, 14, 9, 1.4); inL.position.set(1.2, 2.2, -1.5); g.add(inL); tw.push({ inL, candle });
    tree(proc, MAT, 156, -4.9, 1.2); tree(proc, MAT, 165, -4.9, 1.1);
  }
  const fiancee = mkNpc('fiancee', { cls: 'villager', color: 0xc85a6a, hat: false, longHair: true, hair: 0x2a1a12 }, 160.6, -7.0, Math.PI);
  const doorBox = new THREE.Group(); doorBox.visible = false; doorBox.position.set(158.4, 0, -5.5);   // y：glb 載好後往下找台階頂面（furniture F23：原本埋進石階 8 cm） root.add(doorBox);
  mesh(new THREE.BoxGeometry(0.22, 0.11, 0.15), MAT.brass, [0, 0.055, 0], null, doorBox);
  const handBox = new THREE.Group(); handBox.visible = false; handBox.position.set(0.12, 1.15, -0.32); if (fiancee) fiancee.obj.add(handBox);   // 尾聲：她手上發光的音樂盒
  mesh(new THREE.BoxGeometry(0.2, 0.1, 0.14), MAT.brass, [0, 0, 0], null, handBox); { const s = sprite(glow, 0xffd9a0, 0.45); handBox.add(s); }
  // 路燈（尾聲亮暖黃色）
  const lamps = []; for (const lx of [152, 163, 171]) { mesh(new THREE.CylinderGeometry(0.05, 0.07, 3, 6), MAT.woodD, [lx, 1.5, -3.9], null, proc); const s = sprite(glow, 0xffc070, 0.9); s.position.set(lx, 3.1, -3.9); root.add(s); const L = new THREE.PointLight(0xffb060, 0, 9, 1.6); L.position.set(lx, 3.0, -3.6); root.add(L); lamps.push({ s, L }); }

  // --- F 深夜慘劇（x≈200，屋內）---
  spots.tragedy = { x: 200, z: -59.4, yaw: 0, pitch: -0.42 };
  { const g = new THREE.Group(); g.name = 'tragedyRoom'; g.position.set(200, 0, -60); root.add(g);   // 室內場景放在街道後面（z-60），街上看不到
    // 2026-12-14：室內牆用室內粗石、地板用地板木紋（不跟街上共用）；地板改成 13 cm 厚的板（頂面 0.01、往下插過街道地面 −0.03）→ 整間不再離地 3 cm；
    //   牆角加深色角石收邊（使用者：轉折處要收邊）
    mesh(new THREE.BoxGeometry(7, 3.4, 0.3), MAT.inner, [0, 1.7, -4.6], null, g); mesh(new THREE.BoxGeometry(0.3, 3.4, 5), MAT.inner, [-3.5, 1.7, -2.1], null, g); mesh(new THREE.BoxGeometry(0.3, 3.4, 5), MAT.inner, [3.5, 1.7, -2.1], null, g);
    for (const sx of [-1, 1]) mesh(new THREE.BoxGeometry(0.36, 3.4, 0.36), MAT.trim, [sx * 3.35, 1.7, -4.45], null, g);   // 角石
    mesh(new THREE.BoxGeometry(7, 0.1, 5), MAT.woodD, [0, 3.4, -2.1], null, g); mesh(new THREE.BoxGeometry(7, 0.13, 5), MAT.floor, [0, -0.055, -2.1], null, g);
    mesh(new THREE.BoxGeometry(1.4, 1.1, 0.06), M({ color: 0x200804, emissive: 0xff5a1a, emissiveIntensity: 1.2 }), [1.6, 1.8, -4.44], null, g);   // 窗外的火光
    // 翻倒的桌子（2026-12-14，furniture.md F1／timber A27：原本只有桌面＋一根離桌面 32 cm 的腳）：完整的桌子（桌面＋封邊＋4 腳）做成一組，
    //   整組側翻（桌面直立、腳朝外橫著）、用實際包圍盒貼到地板上；斷掉的一根腳躺在地上
    { const tg = new THREE.Group(); tg.name = 'tippedTable'; mesh(new THREE.BoxGeometry(1.5, 0.05, 1.0), MAT.wood, [0, 0.725, 0], null, tg);
      for (const [w, d, x, z] of [[1.54, 0.04, 0, 0.52], [1.54, 0.04, 0, -0.52], [0.04, 1.0, 0.77, 0], [0.04, 1.0, -0.77, 0]]) mesh(new THREE.BoxGeometry(w, 0.07, d), MAT.woodD, [x, 0.715, z], null, tg);   // 桌面封邊
      for (const [x, z] of [[0.66, 0.4], [-0.66, 0.4], [0.66, -0.4]]) mesh(new THREE.BoxGeometry(0.07, 0.72, 0.07), MAT.woodD, [x, 0.36, z], null, tg);
      mesh(new THREE.BoxGeometry(0.07, 0.3, 0.07), MAT.woodD, [-0.66, 0.56, -0.4], null, tg);   // 斷掉的那根只剩上半截
      tg.rotation.order = 'YXZ'; tg.rotation.set(-(Math.PI / 2 - 0.08), 0.5, 0); tg.position.set(1.2, 0, -2.8); g.add(tg); g.updateMatrixWorld(true);   // 沿長邊側翻：桌面直立、桌底和腳朝房間
      const bb = new THREE.Box3().setFromObject(tg, true); tg.position.y += (0.01 - 0.004) - (bb.min.y - g.position.y);   // 最低點插進地板 4 mm
      mesh(new THREE.BoxGeometry(0.07, 0.42, 0.07), MAT.woodD, [0.4, 0.04, -1.9], [Math.PI / 2, 0.9, 0], g); }   // 斷腳躺在地上（半徑 3.5 cm → 底 0.005，插進地板頂 0.01）
    mesh(new THREE.BoxGeometry(1.5, 0.02, 1.1), MAT.cloth, [1.0, 0.018, -2.1], [0, 0.4, 0], g);   // 桌巾掉在地上（底 0.008，貼地板）
    for (let i = 0; i < 9; i++) mesh(new THREE.SphereGeometry(0.06, 6, 5), M({ color: FC[i % 5] }), [-0.5 + rnd() * 2.4, 0.05, -1.4 - rnd() * 2], null, g);
    mesh(new THREE.CircleGeometry(0.75, 20), M({ color: 0x3a0606, roughness: 0.25, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }), [-0.4, 0.012, -2.6], [-Math.PI / 2, 0, 0], g);
    const L1 = new THREE.PointLight(0xff5a20, 18, 12, 1.3); L1.position.set(1.6, 2, -3.8); g.add(L1); tw.push({ fire: L1 });
    const L2 = new THREE.PointLight(0xff8a50, 12, 9, 1.4); L2.position.set(-1.5, 2.6, -0.5); g.add(L2);
  }
  if (createAvatar) { const a = mkNpc('victim', { cls: 'villager', color: 0xc85a6a, hat: false, longHair: true, hair: 0x2a1a12 }, 199.6, -62.6, 0.4); if (a) { a.obj.rotation.order = 'YXZ'; a.obj.rotation.x = -Math.PI / 2 + 0.04; a.obj.position.y = 0.16; } }
  const bloodBox = new THREE.Group(); bloodBox.position.set(199.2, 0.06, -61.9); root.add(bloodBox); mesh(new THREE.BoxGeometry(0.22, 0.11, 0.15), MAT.brass, [0, 0, 0], [0, 0.6, 0.3], bloodBox);
  // V0.3.13 刪看不到的面：鏡頭鎖在 spot（200, −59.4）、VR 頭部 ±1.5 m、高 0.9～2.2 → 背對這個範圍（也背對街上、鏡前那間）的面（外牆背面、牆頂、地板底）、
  //   插進地板／牆／角石裡的面、埋在街道地面（−0.03）下的面不建（cull_proc.py 射線驗證；高／低畫質幾何一樣）
  { const tg = root.getObjectByName('tragedyRoom'), S = CF.collectSolids(tg);
    CF.cullHidden(tg, { region: REACH_ROOMS, ground: () => -0.03, solids: S }); CF.cullHidden(bloodBox, { region: REACH_ROOMS, ground: () => -0.03, solids: S }); }
  // 火星、餘燼（深夜場景）
  const embers = []; { const g = new THREE.Group(); g.position.set(200, 0, -62); root.add(g); for (let i = 0; i < (mobile ? 30 : 60); i++) { const s = sprite(glow, 0xff7a2a, 0.06 + rnd() * 0.06); s.position.set((rnd() - 0.5) * 6, rnd() * 3, (rnd() - 0.5) * 4); s.userData.v = 0.3 + rnd() * 0.6; g.add(s); embers.push(s); } }

  // --- G 晨光鏡前（x≈240）---
  spots.mirror = { x: 240, z: -60, yaw: 0, pitch: -0.04 };
  { const g = new THREE.Group(); g.name = 'mirrorRoom'; g.position.set(240, 0, -60); root.add(g);
    mesh(new THREE.BoxGeometry(5, 3.4, 0.3), MAT.stone, [0, 1.7, -1.6], null, g);   // （藏起來的整面牆，下面用四塊補）
    // 鏡子：牆上開一個框，框後面是「鏡中的房間」（暗一點），鏡中人站在裡面面向你
    mesh(new THREE.BoxGeometry(1.2, 1.5, 0.05), M({ color: 0x0c0d10, metalness: 0.6, roughness: 0.1 }), [0, 1.5, -1.47], null, g).visible = false;
    for (const [w, h, x, y] of [[1.4, 0.1, 0, 2.3], [1.4, 0.1, 0, 0.7], [0.1, 1.6, -0.65, 1.5], [0.1, 1.6, 0.65, 1.5]]) mesh(new THREE.BoxGeometry(w, h, 0.16), MAT.brass, [x, y, -1.42], null, g);
    mesh(new THREE.BoxGeometry(1.1, 0.12, 0.5), MAT.stoneD, [0, 0.9, -1.2], null, g);   // 洗臉台
    // 2026-12-14（timber 3.1 #9：洗臉台沒腳、離牆 5 cm 懸空）：加石台座（頂 0.85 插進台面、底插進地板）＋兩個貼牆的鐵托架；地上鋪地磚板（頂 0.01、插過街道地面）
    mesh(new THREE.BoxGeometry(0.42, 0.86, 0.34), MAT.trim, [0, 0.42, -1.25], null, g);
    for (const sx of [-0.45, 0.45]) mesh(new THREE.BoxGeometry(0.04, 0.2, 0.3), MAT.brass, [sx, 0.76, -1.3], null, g);
    mesh(new THREE.BoxGeometry(5.2, 0.13, 6.0), MAT.tile, [0, -0.055, -1.4], null, g);
    mesh(new THREE.BoxGeometry(5, 3.4, 0.2), M({ color: 0x6a6258 }), [0, 1.7, -4.2], null, g);
    const L = new THREE.PointLight(0xfff0d0, 2.5, 6, 1.5); L.position.set(0, 2.2, -2.6); g.add(L);
    // 鏡框外面的牆要擋住鏡中房間：牆中間的洞用四塊補起來
    g.children[0].visible = false;
    mesh(new THREE.BoxGeometry(5, 0.76, 0.3), MAT.stone, [0, 0.375, -1.6], null, g); mesh(new THREE.BoxGeometry(5, 1.05, 0.3), MAT.stone, [0, 2.87, -1.6], null, g);
    mesh(new THREE.BoxGeometry(1.9, 1.6, 0.3), MAT.stone, [-1.55, 1.55, -1.6], null, g); mesh(new THREE.BoxGeometry(1.9, 1.6, 0.3), MAT.stone, [1.55, 1.55, -1.6], null, g);
    // V0.3.13 刪看不到的面：鏡頭鎖在 spot（240, −60）±1.5 m、高 0.9～2.2（也要背對街上、慘劇那間；藏起來的整面牆、鏡面不算遮擋，也不動）
    CF.cullHidden(g, { region: REACH_ROOMS, ground: () => -0.03, solids: CF.collectSolids(g) });
  }
  const mirrorMe = createAvatar ? (() => { const a = createAvatar({ mobile, noTag: true, cls: 'mage', robe: 0x1b2a55, color: 0x2a4a9a, hood: false }); a.setPose({ pos: [240, 0, -63.0], yaw: Math.PI, pitch: 0.05, busy: 0, blockHp: 1 }); a.update(0.016); root.add(a.obj); return a; })() : null;


  // ---------- 整條街的其他商店（程式替代版；寫實模型載好就藏起來）＋城門＋慶典彩旗 ----------
  // [id, 中心 x, 北(-1)/南(+1), 寬, 高, 牆色]；探頭點：門口上方的二樓窗（keeper）
  const SHOPS = [['bakery', 0, -1, 7, 4.5], ['tailor', 12, -1, 6, 6, 0xe8d8b0], ['books', 22, -1, 6, 7, 0xc8c0b8], ['flower', 40, -1, 8, 5.5], ['blacksmith', 54, -1, 7, 5, 0x9a8a7a], ['herbs', 64, -1, 6, 6, 0xd8e0c0],
    ['crafter', 80, -1, 8, 4.5], ['tavern', 98, -1, 9, 7, 0xd8b890], ['clock', 140, -1, 6, 6.5, 0xc8d0d8], ['house_n1', 150, -1, 5, 5, 0xe8d0c8], ['house_n2', 170, -1, 5, 5.5, 0xd8d0b8], ['house_n3', 180, -1, 6, 6, 0xe0d8c8],
    ['fruit', -6, 1, 6, 5, 0xf0e0b0], ['cheese', 6, 1, 6, 6, 0xf0d8a0], ['candle', 18, 1, 6, 5.5, 0xe8d8e8], ['toys', 30, 1, 7, 6, 0xc8d8e8], ['cafe', 46, 1, 8, 6.5, 0xf0e8d8], ['fabric', 58, 1, 6, 5, 0xe8c8b8],
    ['potion', 70, 1, 6, 6, 0xb8c8d8], ['inn', 86, 1, 9, 8, 0xe8dcc0], ['armor', 100, 1, 7, 5.5, 0xa8a8a0], ['hat', 142, 1, 6, 5, 0xe8d0d8], ['bakery2', 154, 1, 6, 6, 0xf0e0d0], ['music', 166, 1, 6, 5.5, 0xd8c8b0], ['house_s1', 178, 1, 6, 6, 0xe0d8d0]];
  const SPECIAL = new Set(['bakery', 'flower', 'crafter']);
  const keepers = [];
  for (const [id, x, side, w, h, col] of SHOPS) {
    const fz = side < 0 ? -4.5 : 5.4, d = 5.5, cz = fz + side * d / 2;
    if (!SPECIAL.has(id)) { const g = house(proc, col ? Object.assign({}, MAT, { stone: low ? M({ color: MAT.stone.color.clone().multiply(new THREE.Color(col)).multiplyScalar(1 / 0.75) }) : M({ color: col, map: MAT.stone.map, userData: MAT.stone.userData }) }) : MAT, x, cz, w, d, h, side < 0 ? 0 : Math.PI, { wins: [w / 4], doorX: -w / 4, roof: (x | 0) % 3 ? MAT.roof : MAT.roof2 }); g.name = 'shop_' + id; }
    const kx = id === 'crafter' ? 80.7 : x + (id === 'bakery' ? -2 : w / 4), ky = id === 'crafter' ? 1.45 : id === 'bakery' ? 1.45 : Math.min(h - 1.3, 3.2);
    keepers.push({ id, p: new V3(kx, ky, fz - side * 0.15), yaw: side < 0 ? Math.PI : 0, side });
  }
  // 城門（街尾 x=190，城牆沿 z 橫擋）
  { const g = new THREE.Group(); g.position.set(190, 0, 0); proc.add(g);
    mesh(new THREE.BoxGeometry(3, 9, 12), MAT.stone, [0, 4.5, -8.5], null, g); mesh(new THREE.BoxGeometry(3, 9, 12), MAT.stone, [0, 4.5, 8.5 + 0.5], null, g);
    mesh(new THREE.BoxGeometry(3, 3, 5.2), MAT.stone, [0, 7.5, 0.25], null, g);
    for (const sz of [-1, 1]) mesh(new THREE.BoxGeometry(1.2, 6, 2.5), MAT.wood, [0.3, 3, 0.25 + sz * 1.25], null, g);
    for (const sz of [-3.6, 4.1]) mesh(new THREE.CylinderGeometry(2.2, 2.4, 12, 10), MAT.stone, [0, 6, sz], null, g);
  }
  // 慶典彩旗：每 8 m 一條橫過街道的三角旗串（一個 InstancedMesh）
  // 2026-12-14（timber 3.1 #6：繩是 1 像素的線、繩端 40／50 個沒綁到牆、旗子離繩 3 cm）：
  //   繩改成 ⌀1.5 cm 的管；兩端往牆打射線，只在打得到牆的 x（左右最多挪 1.6 m）掛，牆上釘一根 15 cm 鐵鉤、繩綁在鉤尖；
  //   旗子頂邊中點就在繩的中心線上（插進繩管）。glb 載好後用寫實模型的牆重建一次（程式替代房子時用替代房子的牆）
  const bunting = new THREE.Group(); bunting.name = 'bunting'; root.add(bunting);
  const NOWALL = /win|glow|linen|foliage|hedge|flower|glass|lamp|bread|fruit|cheese|potion|paper|cloth/i;
  function makeBunting(hitRoot) {
    for (const c of bunting.children.slice()) { bunting.remove(c); c.geometry && c.geometry.dispose(); }
    const FL = [0xe84a4a, 0xf0c030, 0x3a8ad8, 0x4ab86a, 0xf08ac0, 0xffffff, 0xa060d0], xs = []; for (let x = -10; x <= 182; x += 8) xs.push(x);
    const meshes = []; root.updateMatrixWorld(true); hitRoot.traverse(o => { if (o.isMesh && !o.isInstancedMesh && o.visible && !NOWALL.test([].concat(o.material).map(m => m && m.name).join(' '))) meshes.push(o); });
    const ray = new THREE.Raycaster(), nrm = new V3();
    const wallAt = (x, y, dir) => { ray.set(new V3(x, y, 0.45), new V3(0, 0, dir)); ray.far = 7; const h = ray.intersectObjects(meshes, false)[0]; if (!h || !h.face) return null;
      nrm.copy(h.face.normal).transformDirection(h.object.matrixWorld); if (nrm.z * dir > -0.5) return null; return { p: h.point.clone(), n: nrm.clone() }; };
    const per = 16, tri = new THREE.BufferGeometry(); tri.setAttribute('position', new THREE.Float32BufferAttribute([-0.16, 0, 0, 0.16, 0, 0, 0, -0.38, 0], 3)); tri.computeVertexNormals();
    const im = new THREE.InstancedMesh(tri, new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 0.8 }), xs.length * per); im.name = 'flags';
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), c = new THREE.Color(); let n = 0; const parts = [];
    for (const [j, x0] of xs.entries()) { const y0 = 5.2 + (j % 2) * 0.3, xb = x0 + (j % 2 ? 0.5 : 0); let A = null, B = null;
      for (const dx of [0, 0.4, -0.4, 0.8, -0.8, 1.2, -1.2, 1.6, -1.6]) { if (!A) A = wallAt(xb + dx, y0, -1); if (!B) B = wallAt(xb + dx, y0, 1); }
      if (!A || !B) continue;   // 這一段兩邊沒有牆（院牆、空地）→ 不掛，免得繩頭懸空
      const ends = [A, B].map(E => { const tip = E.p.clone().addScaledVector(E.n, 0.12);   // 鐵鉤：從牆裡 3 cm 伸出 12 cm
        const hk = new THREE.CylinderGeometry(0.012, 0.012, 0.15, 6).translate(0, 0.075, 0); hk.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new V3(0, 1, 0), E.n)); hk.translate(E.p.x - E.n.x * 0.03, E.p.y - E.n.y * 0.03, E.p.z - E.n.z * 0.03); parts.push(hk); return tip; });
      const pts = []; for (let k = 0; k <= 24; k++) { const u = k / 24; pts.push(ends[0].clone().lerp(ends[1], u).add(new V3(0, -Math.sin(u * Math.PI) * 1.1, 0))); }
      const curve = new THREE.CatmullRomCurve3(pts); parts.push(new THREE.TubeGeometry(curve, 40, 0.0075, 4, false));
      for (let k = 0; k < per; k++) { const u = (k + 0.5) / per, P = curve.getPoint(0.04 + u * 0.92); q.setFromAxisAngle(new V3(0, 1, 0), Math.PI / 2 + (rnd() - 0.5) * 0.3);
        m4.compose(P.add(new V3(0, 0.003, 0)), q, new V3(1, 1, 1)); im.setMatrixAt(n, m4); im.setColorAt(n, c.set(FL[(n + j) % FL.length])); n++; } }
    im.count = n; im.instanceMatrix.needsUpdate = true; if (im.instanceColor) im.instanceColor.needsUpdate = true; bunting.add(im);
    if (parts.length) { const rope = new THREE.Mesh(mergeGeos(parts), new THREE.MeshStandardMaterial({ color: 0x3a2a1a, roughness: 0.9 })); rope.name = 'ropes'; bunting.add(rope); }
  }
  makeBunting(proc);

  // ---------- 寫實模型（assets/models/street/street.glb）：載好就換掉程式做的房子 ----------
  let glbRoot = null;
  const glbReady = !glbUrl ? Promise.resolve(false) : (async () => {
    try {
      const { GLTFLoader } = await import('https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/loaders/GLTFLoader.js');
      // V0.3.10 畫質等級：glbUrl 可以是函式（回傳 ArrayBuffer 的 Promise，主程式用 fx3d/lod.js 依畫質挑檔、走頁面快取），或照舊是網址字串
      const gl = typeof glbUrl === 'function' ? await new GLTFLoader().parseAsync(await glbUrl(), '') : await new GLTFLoader().loadAsync(glbUrl); if (disposed) return false;
      glbRoot = gl.scene; glbRoot.name = 'streetGLB';
      if (ANIME) AC.toonize(glbRoot, { made: acMade });   // 動漫風格 C：先換材質，下面收集 win／lamp_glow 才會收到新材質
      const byName = n => glbRoot.getObjectByName(n);
      glbRoot.traverse(o => { if (o.isMesh) { o.receiveShadow = true; const ms = Array.isArray(o.material) ? o.material : [o.material]; for (const m of ms) { if (m.name === 'win') winMats.push(m); if (m.name === 'lamp_glow') lampMats.push(m); } } });
      // 會動的東西：用模型的零件換掉程式做的（位置規格一樣）
      const swap = (name, procObj, keepKids) => { const o = byName(name); if (!o || !procObj) return null; if (keepKids) procObj.traverse(c => { if (c.isMesh && !keepKids.includes(c)) c.visible = false; }); else procObj.visible = false; return o; };
      swap('oven', oven, ovenFire.children.slice());
      const sb = byName('step_broken'); if (sb) { stepBroken.visible = false; stepBroken.userData.glb = sb; }
      const lL = byName('log_L'), lR = byName('log_R'); if (lL && lR) { logL.visible = logR.visible = false; logL.userData.glb = lL; logR.userData.glb = lR; for (const o of [lL, lR]) o.userData.p0 = o.position.clone(), o.userData.r0 = o.rotation.clone(); }
      if (byName('crate')) crate.visible = false;
      if (byName('flower_stall')) for (const o of glbHide.stall) o.visible = false;   // V0.3.9：花攤木塊＋花球（glb 的 flower_stall 有自己的檯面和花）
      if (byName('oven')) for (const o of glbHide.bakery) o.visible = false;          // V0.3.9：麵包攤木塊＋麵包（glb 的麵包店有窗台擱板＋麵包；oven 在就代表麵包店那段有載到）
      for (const k of keepers) { const e = byName('keeper_' + k.id); if (e) { e.updateWorldMatrix(true, false); e.getWorldPosition(k.p); } }
      proc.visible = false; ground.position.y = -0.03; root.add(glbRoot);   // 程式的地面壓到模型路面下面（不然兩個疊在一起會閃）
      afterGlb(); setTime(time); return true;
    } catch (e) { console.warn('street.glb', e); return false; }
  })();

  // ---------- 2026-12-14 動漫風格 C：程式做的物件（地面、烤爐、酒瓶、彩旗…）也換成平塗；人物（NPC 舊人形、鏡中人）不動 ----------
  function acProc() {
    const ppl = new Set([...Object.values(npc).map(a => a && a.obj), mirrorMe && mirrorMe.obj].filter(Boolean));
    ground.userData.acPastel = 0.3;
    return AC.toonize(root, { made: acMade, skip: o => ppl.has(o) || o === acSky || o.userData.toon });
  }
  // ---------- 2026-12-14 場景寫實修正（glb 載好之後）----------
  let weeds = null;
  function afterGlb() {
    root.updateMatrixWorld(true);
    // 1) 背景淡化：地面／牆屋頂木頭／植物三類材質加著色器補丁（重點物件不動）；數字在 scenesoft.js 的 SOFT.story
    const seen = new Set(); glbRoot.traverse(o => { if (!o.isMesh) return; for (const m of [].concat(o.material)) { if (!m || seen.has(m)) continue; seen.add(m); SS.softenMaterial(m, ANIME ? 'anime' : 'story', SS.bgGroupOf(m.name), ANIME && m.vertexColors ? { after: 'color' } : undefined); } });
    // 2) 彩旗改掛在寫實模型的牆上
    makeBunting(glbRoot);
    // 3) 工藝品店吊燈（timber 3.3：發光盒被鐵燈罩六面封住看不到）：發光盒往下移 15 cm，上緣還插在燈罩裡 8 cm（不懸空），燈泡露出燈罩下面。
    //    只在燈還被封住時才移（street.glb 之後自己修好了就不動）
    glbRoot.traverse(o => { if (!o.isMesh || !o.material || o.material.name !== 'warm_glow') return; const P = o.geometry.attributes.position, e = o.matrixWorld.elements; if (Math.abs(e[12]) + Math.abs(e[13]) + Math.abs(e[14]) > 1e-6) return; let moved = 0;
      for (const cx of [78.2, 81.8]) { const idx = []; let lo = 9; for (let i = 0; i < P.count; i++) { const x = P.getX(i), y = P.getY(i), z = P.getZ(i); if (Math.abs(x - cx) < 0.15 && y > 2.1 && y < 2.5 && Math.abs(z + 5.89) < 0.15) { idx.push(i); lo = Math.min(lo, y); } }
        if (idx.length && lo > 2.14) { for (const i of idx) P.setY(i, P.getY(i) - 0.15); moved++; } }
      if (moved) { P.needsUpdate = true; o.geometry.computeBoundingBox(); o.geometry.computeBoundingSphere(); } });
    // 4) 門口的音樂盒放在台階頂面上（往下射線找）
    { const r = new THREE.Raycaster(new V3(158.4, 1.0, -5.5), new V3(0, -1, 0), 0, 2), h = r.intersectObject(glbRoot, true).filter(h => !NOWALL.test(h.object.material && h.object.material.name))[0]; if (h) doorBox.position.y = h.point.y - 0.002; }
    // 5) 街道雜草（vegetation_ground.md G8）：牆腳、路緣兩側、石縫；SOFT.grass.street.on＝'auto' 時，glb 裡已經有草（名稱含 weed／grass／moss）就不加
    const SG = SS.SOFT.grass.street; let glbHasWeeds = false; glbRoot.traverse(o => { if (/weed|grass|moss/i.test(o.name + ' ' + [].concat(o.material || []).map(m => m.name).join(' '))) glbHasWeeds = true; });
    if (!ANIME && (SG.on === true || (SG.on === 'auto' && !glbHasWeeds))) weeds = streetWeeds();   // 動漫風格 C 不加寫實雜草（參考圖的街道沒有草）
    // 6) V0.3.10 NPC 站位（timber_floating.md 3.4：花店女孩站進花桶、工藝師陷進地板 15 cm、未婚妻站在椅子上）：
    //    改用新 street.glb 的站位錨點（assets/models/street/anchors.json 的 npc_*，腳底位置；遊戲執行期不讀 anchors.json → 數字抄在 NPC_AT，改 glb 時一起改）。
    //    只在 glb 載好後才搬：程式做的備用場景（glb 載不到）地面都是 0，工藝師 0.15／未婚妻 0.39 的地板高度只有 glb 有。
    //    朝向照舊用 mkNpc 的 Math.PI（anchors 的 yaw 欄位兩種寫法混用，不採用）。劇情腳本之後沒有再 setPose 這四位（只有 victim／守衛／鏡中人另外擺）。
    for (const [k, p] of Object.entries(NPC_AT)) { const a = npc[k]; if (!a) continue; a.setPose({ pos: p, yaw: Math.PI, pitch: 0, busy: 0, blockHp: 1 }); a.obj.position.set(p[0], p[1], p[2]); a.update(0.016); }
    if (ANIME) acProc();   // 動漫風格 C：afterGlb 新做的彩旗等程式物件也換平塗
  }
  function streetWeeds() {
    const SG = SS.SOFT.grass.street;
    const GROUND = /^(pave|curb|cobble|ground|stone_step)$/, gm = []; glbRoot.traverse(o => { if (o.isMesh && GROUND.test(o.material && o.material.name)) gm.push(o); });
    if (!gm.length) return null;
    // 路緣的 z：curb 材質的包圍盒（北、南各一條）
    const cz = []; for (const o of gm) if (o.material.name === 'curb') { const b = new THREE.Box3().setFromObject(o); if (b.max.z - b.min.z < 1.5) cz.push((b.min.z + b.max.z) / 2); }
    const curbN = cz.filter(z => z < 0.5), curbS = cz.filter(z => z > 0.5), mid = a => a.length ? a.reduce((p, v) => p + v, 0) / a.length : null, cN = mid(curbN) ?? -3.3, cS = mid(curbS) ?? 4.2;
    const bands = [[-4.44, -4.2, 1], [5.14, 5.34, 1], [cN - 0.18, cN + 0.18, 0.7], [cS - 0.18, cS + 0.18, 0.7]];   // 北牆腳、南牆腳、北路緣、南路緣（牆腳＞路緣，路中間不長）
    const ray = new THREE.Raycaster(), down = new V3(0, -1, 0), list = [], cols = [], R = () => rnd(), m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), col = new THREE.Color();
    const N = SG.clumps[DL], gen = mobile ? 0.5 : 1;
    for (let t = 0; t < N * 6 && list.length < N * gen; t++) { const B = bands[(R() * bands.length) | 0]; if (R() > B[2]) continue; const x = -14 + R() * 200, z = B[0] + R() * (B[1] - B[0]);
      ray.set(new V3(x, 0.6, z), down); ray.far = 1.2; const h = ray.intersectObjects(gm, false)[0]; if (!h || h.point.y > 0.3) continue;
      // 整叢底下都要是平的同一塊地（叢半徑 6 cm 四個點高度差 ≤ 6 mm）：不然跨在路緣、人行道邊上的葉片會懸空
      let flat = true; for (const [ox, oz] of [[0.06, 0], [-0.06, 0], [0, 0.06], [0, -0.06]]) { ray.set(new V3(x + ox, 0.6, z + oz), down); const h2 = ray.intersectObjects(gm, false)[0]; if (!h2 || Math.abs(h2.point.y - h.point.y) > 0.006) { flat = false; break; } } if (!flat) continue;
      const s = 0.7 + R() * 0.6; m4.compose(new V3(x, h.point.y, z), q.setFromAxisAngle(new V3(0, 1, 0), R() * TAU), new V3(s, s, s)); list.push(m4.clone()); const v = 0.85 + R() * 0.3; cols.push(col.setRGB(v, v * (0.95 + R() * 0.1), v * 0.9).clone()); }
    if (!list.length) return null;
    const geo = SS.grassClumpGeo(R, { blades: SG.blades[DL], segs: SG.segs[DL], hMin: 0.03, hMax: 0.09, rMax: 0.04, wRoot: 0.006, leanMax: 0.7, dry: 0.2, base: new THREE.Color(0x4a6a2e), dryCol: new THREE.Color(0x8a7a4a), fog: new THREE.Color(0xf4e6c8) });
    const mat = new THREE.MeshStandardMaterial({ vertexColors: true, side: THREE.DoubleSide, roughness: 0.95 });
    const im = new THREE.InstancedMesh(geo, mat, list.length); list.forEach((m, i) => { im.setMatrixAt(i, m); im.setColorAt(i, cols[i]); }); im.count = list.length; im.computeBoundingSphere(); im.name = 'streetWeeds'; im.receiveShadow = true; root.add(im);
    return im;
  }

  // ---------- 時段 ----------
  let time = 'day';
  const acSky = ANIME ? AC.skyDome('day') : null; if (acSky) root.add(acSky);
  const bgDay = new THREE.Color(0xf4e6c8), bgNight = new THREE.Color(0x0a0505), bgBlue = new THREE.Color(0x0b1430);
  const fog = new THREE.Fog(0xf4e6c8, SS.SOFT.story.fog.near, SS.SOFT.story.fog.far), background = bgDay.clone();   // 2026-12-14：白天霧 18～70 → 12～80（近處一點點空氣感，遠處不要太早糊掉）
  function setTime(t) {
    time = t;
    if (t === 'day') { hemi.color.set(0xfff1d8); hemi.groundColor.set(0x5a4a3a); hemi.intensity = 2.2; sun.color.set(0xffdca8); sun.intensity = 2.0; background.copy(bgDay); fog.color.copy(bgDay); fog.near = SS.SOFT.story.fog.near; fog.far = SS.SOFT.story.fog.far; MAT.win.emissiveIntensity = 0.05; }
    else if (t === 'night') { hemi.color.set(0x3a1a14); hemi.groundColor.set(0x0a0404); hemi.intensity = 0.8; sun.color.set(0xff4a1a); sun.intensity = 0.4; background.copy(bgNight); fog.color.set(0x1a0603); fog.near = 6; fog.far = 30; MAT.win.emissiveIntensity = 1.0; }
    else { hemi.color.set(0x2a3a6a); hemi.groundColor.set(0x05070f); hemi.intensity = 0.9; sun.color.set(0x5a7ad0); sun.intensity = 0.35; background.copy(bgBlue); fog.color.copy(bgBlue); fog.near = 10; fog.far = 45; MAT.win.emissiveIntensity = 1.4; }
    if (ANIME) { const S = acSky.setTime(t); background.set(S.hor); fog.color.set(S.fog); fog.near = S.near; fog.far = S.far;   // 動漫風格 C：漸層天空＋粉桃色霧
      if (S.light) { hemi.color.set(S.light.sky); hemi.groundColor.set(S.light.gnd); hemi.intensity = S.light.hemi; sun.color.set(S.light.sun); sun.intensity = S.light.sunI;
        if (S.light.dir) sun.position.copy(sun.target.position).addScaledVector(new V3(...S.light.dir).normalize(), 60); } }   // toon 平塗吃光比 Standard 亮 → 用 animec.js 的燈光（暖橘主光、紫色陰影）
    SS.setAir('story', fog.color);   // 背景淡化的空氣色＝這個時段的霧色
    if (ANIME) SS.setAir('anime', fog.color);
    for (const l of lamps) l.L.intensity = t === 'blue' ? 14 : 0, l.s.visible = t === 'blue';
    for (const e of embers) e.visible = t === 'night';
    handBox.visible = t === 'blue'; doorBox.visible = doorBox.visible && t !== 'blue';
    for (const m of winMats) { m.emissive.set(0xffb45a); m.emissiveIntensity = MAT.win.emissiveIntensity * 2; }   // 寫實模型的窗戶、街燈跟著時段
    for (const m of lampMats) { m.emissive.set(0xffc070); m.emissiveIntensity = t === 'day' ? 0.15 : 2.5; }
  }
  setTime('day');

  // ---------- 劇情特效 ----------
  const SEQ_FX = {
    oven() { ovenFire.visible = true; play(1.2, u => { ovenL.intensity = 4 * ease(u); }); },
    leaves() { play(1.6, (u) => { const k = ease(u); for (const m of leaves) { const p0 = m.userData.p0; m.position.set(p0.x + (39.2 - p0.x) * k + Math.sin(u * 9 + p0.z) * 0.3 * (1 - k), 0.004 + Math.sin(u * Math.PI) * 0.8 * (0.5 + (p0.x % 1)), p0.z + (-1.9 - p0.z) * k); m.rotation.z += 0.2; } }); },
    step() { const sb = stepBroken.userData.glb || stepBroken, p0 = sb.position.clone(), r0 = sb.rotation.clone(); play(1.2, u => { const k = ease(u); sb.position.lerpVectors(p0, stepFix.p, k); sb.position.y += Math.sin(u * Math.PI) * 0.4; sb.rotation.set(r0.x * (1 - k), r0.y * (1 - k), r0.z * (1 - k)); }); },
    musicbox() { play(2.0, u => { lid.rotation.x = -1.4 * ease(u * 2); mGlow.scale.setScalar(0.6 * Math.sin(u * Math.PI) + 0.01); }); },
    frost() { const ICY = new THREE.Color(0xcfe8f8), gm = new Map(); bottle.traverse(o => { if (o.isMesh && o.userData.glass && !gm.has(o.material)) gm.set(o.material, o.material.color.clone()); });   // 動漫版會把材質換掉 → 用酒瓶身上現在的材質
      for (const f of frostBits) f.visible = true; play(1.0, u => { gm.forEach((c0, m) => { m.color.lerpColors(c0, ICY, ease(u) * 0.6); if (m.emissive) m.emissive.setRGB(0.1 * u, 0.25 * u, 0.4 * u); }); frostBits.forEach((f, k) => f.scale.setScalar(Math.max(0.001, ease(clamp(u * 1.6 - k * 0.08, 0, 1))))); }); },
    log() { play(0.9, u => { slashL.scale.set(3.2 * Math.sin(u * Math.PI), 0.12, 1); }); play(1.4, u => { const k = ease(u); logL.position.z = -0.9 - 0.6 * k; logR.position.z = 0.9 + 0.6 * k; logL.rotation.y = 0.5 * k; logR.rotation.y = -0.5 * k;
      for (const [o, sd] of [[logL.userData.glb, -1], [logR.userData.glb, 1]]) if (o) { o.position.copy(o.userData.p0); o.position.z += sd * 0.6 * k; o.rotation.copy(o.userData.r0); o.rotateOnWorldAxis(new V3(0, 1, 0), -sd * 0.5 * k); } }); },
    doorbox() { doorBox.visible = true; },
  };
  function fx(name) { const f = SEQ_FX[name]; if (f) f(); }
  let T = 0;
  function update(dt, focus) {   // focus＝鏡頭的世界座標（選填；有給才會依距離分批載寫實人物）
    T += dt;
    for (let i = anims.length - 1; i >= 0; i--) { const a = anims[i]; a.t += dt; a.f(Math.min(1, a.t / a.dur), dt); if (a.t >= a.dur) anims.splice(i, 1); }
    if (ovenFire.visible) for (const s of ovenFire.children) { const k = s.userData.k; s.position.y = 0.88 + ((T * 0.8 + k * 0.17) % 0.3); s.scale.setScalar(0.2 + 0.12 * Math.sin(T * 13 + k)); }
    jets.forEach((s, i) => { const u = (T * 0.7 + i / jets.length) % 1, a = i / jets.length * TAU; s.position.set(Math.cos(a) * 1.6 * u, 2.4 + 1.2 * u - 3.2 * u * u, Math.sin(a) * 1.6 * u); s.material.opacity = 1 - u; });
    for (const e of tw) { if (e.fire) e.fire.intensity = 17 + Math.sin(T * 11) * 4 + Math.sin(T * 23) * 3; if (e.candle) e.candle.scale.setScalar(0.32 + 0.04 * Math.sin(T * 9)); }
    if (time === 'night') for (const e of embers) { e.position.y += e.userData.v * dt; e.position.x += Math.sin(T * 2 + e.userData.v * 9) * 0.2 * dt; if (e.position.y > 3.3) e.position.y = 0; }
    for (const a of Object.values(npc)) if (a) a.update(dt);
    if (mirrorMe) mirrorMe.update(dt);
    chars.update(dt, focus);
  }
  function dispose() { disposed = true; chars.dispose(); root.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.isMesh && glbRoot && o.material && o.material.map) for (const m of [].concat(o.material)) for (const k of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap']) m[k] && m[k].dispose(); }); for (const a of Object.values(npc)) a && a.dispose && a.dispose(); mirrorMe && mirrorMe.dispose(); root.removeFromParent(); }
  // V0.1.37（使用者：第一幕的教學要把對應的屬性球丟過去）：每個任務要丟中的東西（城鎮座標，root 在原點）
  const targets = { oven: new V3(0.9, 0.95, -3.0), leaves: new V3(40.6, 0.3, -1.2), step: new V3(43.4, 0.25, -2.85), musicbox: new V3(80, 1.08, -4.2), frost: new V3(116.5, 0.8, -2.6) };
  // 寫實人物：舊人形都建好之後才換（她手上的音樂盒 handBox 不藏）
  handBox.userData.keep = true;
  const chars = charSwapper(loadChar, mobile);
  for (const [k, id] of Object.entries(CHAR_OF)) chars.add(k, npc[k], id);
  if (ANIME) acProc();
  return { root, background, fog, spots, targets, fx, setTime, update, npc, mirrorMe, dispose, keepers, glbReady, bunting, MAT, chars, get weeds() { return weeds; } };
}

// ================= 城門＋萬年玄冰＋連印法陣（放在森林裡，玩家背後）=================
export function buildGate({ createAvatar, mobile = false, z = 3, loadChar = null, detail } = {}) {
  const low = Math.max(0, Math.min(3, detail ?? (mobile ? 1 : 2))) === 0;
  seed = 23;
  const root = new THREE.Group(); root.name = 'storyGate'; root.position.set(0, 0, z);
  const st = TM(low, 'gate', 0xb8b0a4), dk = M({ color: 0x6a625a }), wd = TM(low, 'wood:gate', 0xffffff),   // 2026-12-14：城門自己一張大塊石、一張深色厚木板（不跟城鎮共用）；石頭 UV 依公尺
    iron = M({ color: 0x2a2a2e, metalness: 0.6, roughness: 0.5 });
  for (const sx of [-1, 1]) { mesh(new THREE.BoxGeometry(2.4, 8, 2.6), st, [sx * 3.4, 4, 0.4], null, root); for (let k = -1; k <= 1; k++) mesh(new THREE.BoxGeometry(0.6, 0.6, 0.6), st, [sx * 3.4 + k * 0.85, 8.28, -0.6], null, root); }   // V0.3.12 共面：城垛底面原本剛好坐在塔頂 y=8（同一個平面）→ 往下插進塔頂 2 cm
  mesh(new THREE.BoxGeometry(4.6, 2.2, 2.4), st, [0, 6.6, 0.4], null, root);
  { const a = new THREE.Mesh(new THREE.TorusGeometry(2.25, 0.32, 6, 16, Math.PI), dk); a.position.set(0, 5.0, -0.85); root.add(a); }
  const doorL = new THREE.Group(), doorR = new THREE.Group(); doorL.position.set(-2.2, 0, -0.5); doorR.position.set(2.2, 0, -0.5); root.add(doorL, doorR);
  // 2026-12-14（doors.md M9：門高 5.0、上方石塊底在 5.5 → 4.4 m 寬 × 0.5 m 高的透空縫）：門片改 5.5 高頂到石塊；門洞加深色石門框（兩側門柱＋門楣）收邊
  for (const [g, sd] of [[doorL, 1], [doorR, -1]]) { mesh(new THREE.BoxGeometry(2.18, 5.52, 0.25), wd, [sd * 1.1, 2.76, 0], null, g); for (const y of [0.8, 2.75, 4.7]) mesh(new THREE.BoxGeometry(2.16, 0.14, 0.32), iron, [sd * 1.1, y, 0], null, g); }
  // V0.3.12 共面（使用者：兩個面不能疊在同一個座標）：門片原本寬 2.2＝兩側面剛好貼塔面、中間兩片門對貼、頂面貼門洞上方石塊 → 寬 2.18（兩邊各留 1 cm 門縫）、高 5.52（頂端插進石塊 2 cm）；
  //   鐵條原本跟門片一樣寬（端面同平面）→ 2.16，兩端比門片邊緣內縮 1 cm
  for (const sx of [-1, 1]) mesh(new THREE.BoxGeometry(0.3, 5.8, 0.25), dk, [sx * 2.36, 2.9, -0.95], null, root);   // 門柱：凸出塔面 15 cm、插進塔裡（不擋門片開關）
  mesh(new THREE.BoxGeometry(5.06, 0.35, 0.29), dk, [0, 5.6, -0.95], null, root);   // 門楣：架在兩根門柱上（V0.3.12：寬 5.02 時兩端跟門柱外側面同平面 → 5.06，兩端各凸出 2 cm；頂面 5.795 跟門柱頂 5.8 只差 0.5 mm → y 5.62→5.6，門柱頂高出 2.5 cm；深度 0.25→0.29：前後面原本跟門柱前後面同平面）
  const guard = createAvatar ? createAvatar({ mobile, noTag: true, cls: 'warrior', color: 0x8a2a20 }) : null;
  if (guard) { guard.setPose({ pos: [-1.3, 0, -0.9], yaw: 0.25, pitch: 0, busy: 0, blockHp: 1 }); guard.update(0.016); root.add(guard.obj); }
  // 長戟
  if (guard) { const h = new THREE.Group(); mesh(new THREE.CylinderGeometry(0.025, 0.025, 2.6, 6), M({ color: 0x4a3020 }), [0, 1.3, 0], null, h); mesh(new THREE.ConeGeometry(0.07, 0.4, 6), iron, [0, 2.75, 0], null, h); h.position.set(0.35, 0, -0.15); guard.obj.add(h); }

  // 萬年玄冰：左右兩半（各一堆冰晶＋冰錐），從地面長出來；火訣一劃就往兩邊裂開、化成白霧
  const iceMat = new THREE.MeshStandardMaterial({ color: 0x86c8f2 /* V0.3.35：0xbfe6ff 在動漫平塗下幾乎是白的，看不出是冰 → 加深成冰藍 */, emissive: 0x1d5f9c, emissiveIntensity: 0.55, roughness: 0.12, metalness: 0.15, transparent: true, opacity: 0.88, flatShading: true });
  const ice = new THREE.Group(); ice.position.set(0, 0, -1.3); ice.visible = false; root.add(ice);
  const halves = [new THREE.Group(), new THREE.Group()]; ice.add(...halves);
  // V0.3.35（使用者：「門需要有明確被冰封——冰要從底下往上爬，而且要很誇張的大塊冰塊塞在門上的感覺」）：
  //   以前＝一堆小冰晶整堆等比例長高（1.4 秒）。現在分四層，照高度由下往上一塊一塊冒出來（每塊彈出、最底下最先）：
  //   ① 冰封面：蓋住整扇門的厚冰板，結冰線從門檻往上爬到門楣（插進門片正面 2.5 cm，不共面）
  //   ② 地上的大冰岩（半徑 1.1～1.7 m，一半埋在地裡）③ 斜插出來、朝玩家這邊刺的大冰柱（長 3～5.2 m，根部插在冰岩裡）④ 塞滿門洞上半到城牆的大冰塊＋最上面的冰錐（都嵌進城牆正面）
  //   ICE_CH：每一塊 { m, s 最後的大小, d 幾秒後開始冒 }；冰板另外用 slabs（從底部往上長）
  const ICE_CH = [], slabs = [], ICE_T = 2.6;
  halves.forEach((h, s) => {
    const sd = s ? 1 : -1, add = (m, y) => { ICE_CH.push({ m, s: m.scale.clone(), d: clamp(y / 8, 0, 1) * 1.7 + rnd() * 0.12 }); return m; };
    { const g = new THREE.Group(); g.position.set(sd * 1.17, 0, 0.56); h.add(g); mesh(new THREE.BoxGeometry(2.34, 5.75, 0.34), iceMat, [0, 2.875, 0], null, g); slabs.push(g); }   // ① 半扇門一片（火訣劃開時跟著那一半走）
    for (let i = 0; i < (mobile ? 4 : 5); i++) { const r = 1.1 + rnd() * 0.6, m = mesh(new THREE.IcosahedronGeometry(r, 0), iceMat, [sd * (0.5 + i * 0.95 + rnd() * 0.3), r * 0.35, -0.2 + rnd() * 0.6], [rnd() * 3, rnd() * 3, rnd() * 3], h); m.scale.set(1, 1.15, 0.85); add(m, 0); }   // ②
    for (let i = 0; i < (mobile ? 5 : 7); i++) { const L = 3 + rnd() * 2.2, y0 = 0.3 + rnd() * 2.6, tx = -(0.35 + rnd() * 0.6), tz = -sd * (rnd() - 0.25) * 0.7;   // ③ tx：往玩家（−z）倒、tz：往外側倒
      const m = mesh(new THREE.ConeGeometry(0.55 + rnd() * 0.4, L, 5), iceMat, [sd * (0.3 + rnd() * 3.6), y0, -0.1 + rnd() * 0.4], [tx, rnd() * 3, tz], h); m.geometry.translate(0, L / 2, 0); add(m, y0 + 0.6); }   // 圓錐的原點移到底部：從根部往外刺
    for (let i = 0; i < (mobile ? 5 : 8); i++) { const r = 0.9 + rnd() * 0.6, y = 3.4 + rnd() * 3.4, m = mesh(new THREE.IcosahedronGeometry(r, 0), iceMat, [sd * (0.3 + rnd() * 3.9), y, 0.1 + rnd() * 0.5], [rnd() * 3, rnd() * 3, rnd() * 3], h); m.scale.set(1.1, 1.25, 0.8); add(m, y); }   // ④ 大冰塊
    for (let i = 0; i < 5; i++) { const L = 1.8 + rnd() * 2.2, m = mesh(new THREE.ConeGeometry(0.35 + rnd() * 0.3, L, 5), iceMat, [sd * (0.4 + i * 0.85 + rnd() * 0.2), 6.4 + rnd() * 0.8, 0.2 + rnd() * 0.4], [-(rnd() * 0.25), 0, -sd * (rnd() - 0.3) * 0.35], h); m.geometry.translate(0, L / 2, 0); add(m, 7); }   // ④ 冰錐
  });
  const iceShow = t => {   // t：開始結冰後幾秒（≥ ICE_T＝全部長好）
    for (const g of slabs) g.scale.set(1, Math.max(0.001, ease(clamp(t / 1.8, 0, 1))), 1);
    for (const c of ICE_CH) { const u = clamp((t - c.d) / 0.4, 0, 1), k = u >= 1 ? 1 : u <= 0 ? 0.001 : 1 + 2.2 * Math.pow(u - 1, 3) + 1.2 * Math.pow(u - 1, 2); c.m.visible = u > 0; c.m.scale.copy(c.s).multiplyScalar(Math.max(0.001, k)); }   // 彈出：衝過頭一點再縮回來
  };
  const beam = sprite(glowTex(), 0xff4a1a, 0.01); beam.position.set(0, 3.6, -2.3); root.add(beam);
  const steam = []; for (let i = 0; i < (mobile ? 14 : 26); i++) { const s = sprite(glowTex(), 0xffffff, 1, false); s.visible = false; s.position.set((rnd() - 0.5) * 7, rnd() * 7, -1.6 + rnd()); s.userData.v = 0.4 + rnd() * 0.8; root.add(s); steam.push(s); }
  const ICE = { state: 'none', t: 0 };
  // 連印法陣：一層層擋在玩家和城門中間（面向玩家），越後面越大、越亮
  const runes = new THREE.Group(); root.add(runes);
  const RL = ['一', '二', '三', '四', '神'];
  function runeAdd(level) {
    const i = clamp(level, 0, 4), gold = i === 4, tex = runeTex(gold ? '#fff2c8' : '#bfe8ff', RL[i]);
    const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, color: gold ? 0xffe8b0 : 0x9fd8ff }));
    m.position.set(0, 2.4 + i * 0.25, -1.9 - i * 0.06); m.userData = { t: 0, s: 2.2 + i * 0.9, sp: (i % 2 ? -1 : 1) * (0.4 + i * 0.15) }; runes.add(m); return m;
  }
  function runeClear(fadeOut = true) { for (const m of runes.children) m.userData.out = fadeOut ? 0.001 : 1; }
  let T = 0;
  function update(dt, focus) {
    T += dt;
    for (let i = runes.children.length - 1; i >= 0; i--) { const m = runes.children[i], d = m.userData; d.t += dt; m.rotation.z += d.sp * dt; const k = ease(d.t / 0.5); m.scale.setScalar(d.s * (0.3 + 0.7 * k));
      m.material.opacity = d.out ? Math.max(0, 1 - (d.out += dt) / 0.8) : 0.75 + 0.25 * Math.sin(T * 5 + i); if (d.out && d.out > 0.8) { runes.remove(m); m.geometry.dispose(); m.material.map.dispose(); m.material.dispose(); } }
    if (ICE.state === 'grow') { ICE.t += dt; iceShow(ICE.t); if (ICE.t >= ICE_T) ICE.state = 'on'; }
    if (ICE.state === 'slice') { ICE.t += dt; const t = ICE.t;
      beam.scale.set(t < 0.5 ? 10 * ease(t / 0.5) : 10 * Math.max(0, 1 - (t - 0.5) / 0.6), 0.35, 1); beam.position.x = (ease(t / 0.5) - 0.5) * 6;
      if (t > 0.5) { const u = ease((t - 0.5) / 2.2); halves[0].position.x = -3.5 * u; halves[1].position.x = 3.5 * u; iceOp(0.88 * (1 - u)); halves[0].position.y = halves[1].position.y = -1.5 * u;
        for (const s of steam) { s.visible = true; s.position.y += s.userData.v * dt; s.scale.setScalar(1.5 + (t - 0.5) * 2); s.material.opacity = 0.55 * Math.max(0, 1 - (t - 0.5) / 4); } }
      if (t > 0.9) { const u = ease((t - 0.9) / 2); doorL.rotation.y = 1.3 * u; doorR.rotation.y = -1.3 * u; }
      if (t > 4.5) { ice.visible = false; for (const s of steam) s.visible = false; ICE.state = 'gone'; } }
    if (guard) guard.update(dt);
    gchars.update(dt, focus);
  }
  const iceOp = v => { ice.traverse(o => { if (o.isMesh) o.material.opacity = v; }); };   // 動漫版會把材質換掉 → 直接改冰塊身上現在的材質
  const iceApi = {
    get growT() { return ICE_T; },
    get state() { return ICE.state; },
    grow() { ice.visible = true; ice.scale.set(1, 1, 1); iceShow(0); halves[0].position.set(0, 0, 0); halves[1].position.set(0, 0, 0); iceOp(0.88); doorL.rotation.y = doorR.rotation.y = 0; ICE.state = 'grow'; ICE.t = 0; },
    set() { ice.visible = true; ice.scale.set(1, 1, 1); iceShow(99); halves[0].position.set(0, 0, 0); halves[1].position.set(0, 0, 0); iceOp(0.88); doorL.rotation.y = doorR.rotation.y = 0; ICE.state = 'on'; },
    slice() { ICE.state = 'slice'; ICE.t = 0; },
    reset() { ice.visible = false; ICE.state = 'none'; doorL.rotation.y = doorR.rotation.y = 0; for (const s of steam) s.visible = false; },
  };
  function dispose() { gchars.dispose(); root.traverse(o => { if (o.geometry) o.geometry.dispose(); }); guard && guard.dispose(); root.removeFromParent(); }
  const gchars = charSwapper(loadChar, mobile); gchars.add('guard', guard, '13-guard');   // 寫實守衛（長槍背在背上：舊人形手上的長槍一起藏）
  // V0.3.13 刪看不到的面（實心方塊先記下來：動漫版 patternize 會把方塊換成細分的幾何）；門片會轉開 → 不當遮擋也不刪
  const inDoor = o => { for (let p = o; p; p = p.parent) if (p === doorL || p === doorR || (guard && p === guard.obj)) return true; return false; };
  const SOL = CF.collectSolids(root, o => !inDoor(o));
  // 2026-12-14 動漫風格 C（畫質低／中）：石頭切石塊、木門切直條（頂點色色差，不用貼圖）→ 全部換 toon 兩階平塗；守衛（人）不動
  if (Math.max(0, Math.min(3, detail ?? (mobile ? 1 : 2))) <= 1) {
    root.traverse(o => { if (!o.isMesh) return; if (o.material === st || o.material === dk) AC.patternize(o, 'block', 0.7); else if (o.material === wd) AC.patternize(o, 'plank', 0.3, [1, 0.84, 1.05, 0.92]); });
    AC.toonize(root, { skip: o => guard && o === guard.obj });
  }
  // V0.3.13 刪看不到的面：城門只在劇情森林出現（index.html stEnv），鏡頭最遠到第四幕 stBattleTick 的 x∈[−9,9]、z∈[−14,1.2]（其他幕鎖在這範圍裡，
  //   第三人稱鏡頭也在裡面）＋VR 頭部 ±1.5 m、高 0.9～2.2 → 城門背面（+z）、塔頂、城垛頂、底面、插進塔裡的面不建。門片（會打開）、冰、法陣、守衛不動
  if (root.position.z === 3) CF.cullHidden(root, { region: [[-10.5, 0.9, -15.5], [10.5, 2.2, 2.7]], solids: SOL, skip: o => inDoor(o) || o === ice || o === runes });
  return { root, guard, chars: gchars, doors: [doorL, doorR], ice: iceApi, runes: { add: runeAdd, clear: runeClear }, update, dispose };
}

// ================= 回溯時鐘（2D 畫布，黑白灰白）=================
export function drawClock(x, W, H, t, spin) {
  const c = { x: W / 2, y: H * 0.4 }, R = Math.min(Math.max(W, H) * 0.46, H * 0.5);   // 偏上：下面留給魔法書
  x.clearRect(0, 0, W, H); x.fillStyle = 'rgba(6,6,6,0.62)'; x.fillRect(0, 0, W, H);
  // 背後的大小齒輪（慢慢轉）
  const gear = (gx, gy, r, n, a, col) => { x.save(); x.translate(gx, gy); x.rotate(a); x.fillStyle = col; x.beginPath();
    for (let i = 0; i < n * 2; i++) { const rr = i % 2 ? r : r * 1.1, a0 = i / (n * 2) * TAU, a1 = (i + 1) / (n * 2) * TAU; x.arc(0, 0, rr, a0, a1); }
    x.closePath(); x.fill(); x.globalCompositeOperation = 'destination-out'; x.beginPath(); x.arc(0, 0, r * 0.55, 0, TAU); x.fill(); x.globalCompositeOperation = 'source-over';
    x.strokeStyle = col; x.lineWidth = r * 0.06; for (let k = 0; k < 6; k++) { x.beginPath(); x.moveTo(0, 0); x.lineTo(Math.cos(k / 6 * TAU) * r * 0.58, Math.sin(k / 6 * TAU) * r * 0.58); x.stroke(); } x.restore(); };
  gear(c.x - R * 0.95, c.y - R * 0.6, R * 0.45, 18, -t * 0.3 * (1 + spin * 6), '#1a1a1a');
  gear(c.x + R * 1.0, c.y + R * 0.55, R * 0.55, 22, t * 0.25 * (1 + spin * 6), '#161616');
  gear(c.x + R * 0.75, c.y - R * 0.85, R * 0.3, 12, -t * 0.5 * (1 + spin * 6), '#202020');
  // 錶盤
  const gr = x.createRadialGradient(c.x, c.y, R * 0.1, c.x, c.y, R); gr.addColorStop(0, '#2a2a2a'); gr.addColorStop(1, '#0e0e0e');
  x.fillStyle = gr; x.beginPath(); x.arc(c.x, c.y, R, 0, TAU); x.fill();
  x.strokeStyle = '#c8ccd2'; x.shadowColor = '#e8f0ff'; x.shadowBlur = 18; x.lineWidth = R * 0.02; x.beginPath(); x.arc(c.x, c.y, R * 0.98, 0, TAU); x.stroke();
  x.lineWidth = R * 0.006; x.beginPath(); x.arc(c.x, c.y, R * 0.9, 0, TAU); x.stroke(); x.beginPath(); x.arc(c.x, c.y, R * 0.62, 0, TAU); x.stroke();
  // 符文圈（逆轉）
  x.font = `${R * 0.045}px ${FONT}`; x.fillStyle = '#d8dde6'; x.textAlign = 'center'; x.textBaseline = 'middle';
  const RU = '時逆流轉歸返溯源刻印命運回環', ra = -t * (0.2 + spin * 3);
  for (let i = 0; i < 48; i++) { const a = ra + i / 48 * TAU; x.save(); x.translate(c.x + Math.cos(a) * R * 0.94, c.y + Math.sin(a) * R * 0.94); x.rotate(a + Math.PI / 2); x.fillText(RU[i % RU.length], 0, 0); x.restore(); }
  // 羅馬數字＋刻度
  const NUM = ['XII', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI'];
  x.font = `bold ${R * 0.09}px ${FONT}`; x.fillStyle = '#eef0f4';
  for (let i = 0; i < 12; i++) { const a = i / 12 * TAU - Math.PI / 2; x.fillText(NUM[i], c.x + Math.cos(a) * R * 0.76, c.y + Math.sin(a) * R * 0.76); }
  x.lineWidth = R * 0.008; for (let i = 0; i < 60; i++) { const a = i / 60 * TAU, r0 = i % 5 ? R * 0.86 : R * 0.83; x.beginPath(); x.moveTo(c.x + Math.cos(a) * r0, c.y + Math.sin(a) * r0); x.lineTo(c.x + Math.cos(a) * R * 0.89, c.y + Math.sin(a) * R * 0.89); x.stroke(); }
  // 指針（逆轉）
  const hand = (a, len, w) => { x.save(); x.translate(c.x, c.y); x.rotate(a); x.fillStyle = '#f4f6fa'; x.beginPath(); x.moveTo(-w, R * 0.08); x.lineTo(0, -len); x.lineTo(w, R * 0.08); x.closePath(); x.fill(); x.restore(); };
  const base = -t * (0.15 + spin * 9);
  hand(base * 12, R * 0.78, R * 0.012); hand(base, R * 0.52, R * 0.025);
  x.beginPath(); x.fillStyle = '#f4f6fa'; x.arc(c.x, c.y, R * 0.035, 0, TAU); x.fill();
  x.shadowBlur = 0;
}

// 音樂盒的旋律（小小的鐵琴聲）
export function musicBoxTune(ac, vol = 0.18) {
  if (!ac) return; const N = [76, 79, 84, 83, 79, 76, 74, 76, 79, 81, 79, 76, 72, 74, 76];
  const t0 = ac.currentTime + 0.05;
  N.forEach((n, i) => { const f = 440 * Math.pow(2, (n - 69) / 12), o = ac.createOscillator(), g = ac.createGain(), o2 = ac.createOscillator(), g2 = ac.createGain();
    o.type = 'sine'; o.frequency.value = f; o2.type = 'sine'; o2.frequency.value = f * 3.01; const t = t0 + i * 0.32;
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(vol, t + 0.005); g.gain.exponentialRampToValueAtTime(0.001, t + 1.2);
    g2.gain.setValueAtTime(0, t); g2.gain.linearRampToValueAtTime(vol * 0.25, t + 0.005); g2.gain.exponentialRampToValueAtTime(0.001, t + 0.4);
    o.connect(g).connect(ac.destination); o2.connect(g2).connect(ac.destination); o.start(t); o2.start(t); o.stop(t + 1.3); o2.stop(t + 0.5); });
}
// 鐘聲（回溯時的三聲重響）
export function bell(ac, t = 0, vol = 0.35) {
  if (!ac) return; const t0 = ac.currentTime + t;
  for (const [m, a, d] of [[1, 1, 4], [2.76, 0.5, 2.5], [5.4, 0.25, 1.5], [0.5, 0.6, 5]]) { const o = ac.createOscillator(), g = ac.createGain(); o.frequency.value = 110 * m; g.gain.setValueAtTime(0, t0); g.gain.linearRampToValueAtTime(vol * a, t0 + 0.01); g.gain.exponentialRampToValueAtTime(0.0008, t0 + d); o.connect(g).connect(ac.destination); o.start(t0); o.stop(t0 + d + 0.1); }
}
