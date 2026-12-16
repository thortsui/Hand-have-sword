// 特效錨點測試（V0.3.13，使用者：「要確保所有的特效都在手上（避免偏移」）
// 量「應該跟著手的特效」在畫面上的位置，跟它設計上該在的手部位置（同一格、同一套手部骨骼算出來的掌心／握點／兩手中點…）差幾像素、幾倍手長。
//   不算 MediaPipe 本身的延遲：參考點用「遊戲這一格的手部骨骼」（跟畫骨骼、判定用的是同一份）算。另外附「骨骼平滑落後原始偵測多少」當參考（不列入標準）。
// 做法：?sim 測試模式，不開鏡頭、不跑 MediaPipe：
//   手機鏡頭模式／森林（VR）：用程式產生 21 點手（MediaPipe 格式）餵 __sim.mpFrame（跟手機同一條路：分左右手→平滑→手勢→特效），每格 1/30 秒
//   MR（3D 手）：直接給 3D 關節 __sim.set＋step（開平滑），每格 1/60 秒
//   每個特效 × 四種動作：停住、慢移、快移、轉動（平面轉＋左右轉）；畫質 low／mid（快速版特效 fx3d/fxq）、high／ultra（精美版）
//   為了只量位置：測試期間把「丟出去」（tether）關掉、握劍的手當成一直握著（notFistT=0），其他照遊戲原樣
// 標準：停住 ≤ 0.1 手長、移動中 ≤ 0.25 手長（手長＝畫面上手腕到中指尖的長度；640×480 基準）
// V0.3.14 加 cam 模式（鏡頭模式：手機鏡頭、沒有怪物；使用者：「鏡頭模式防止特效在畫面外」「丟到畫面邊緣相當於一個實體會爆炸」）：
//   ① 手放在 中間／左／右／上／下 邊，每個跟手的特效 → 遊戲畫之前的 camFit() 推完之後，量「看得到的部分」外框（Box3 逐頂點、只算看得到的）
//      有沒有超出鏡頭畫面（camBox：畫布 ∩ 鏡頭影像），超出幾 px（標準 ≤ 1 px）；手在中間時錨在手上的特效（掌心、握點）camFit 不能推（偏移 ≤ 停住標準 0.1 手長，實際應該 0）
//   ② 四個邊各丟一次（五元素×四邊＋融合彈＋丟法陣）：爆炸位置在邊上（≤ 2 px）、撞邊爆炸的 3D 特效推完在畫面內（≤ 1 px）
// 用法：node tests/fx-anchor-test.js [low,mid,high,ultra] [phone,forest,mr,cam] [輸出 JSON 檔（選填）]
//   建議經過記憶體閘門：python docs/experiments/scratch_backup/local_run.py node tests/fx-anchor-test.js
const path = require('path'), http = require('http'), fs = require('fs');
const pwPath = (() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const { chromium } = require(pwPath);
const root = path.join(__dirname, '..');
const LVS = (process.argv[2] || 'low,mid,high,ultra').split(','), MODES = (process.argv[3] || 'phone,forest,mr,cam').split(','), OUT = process.argv[4] || '';
const ONLY = process.env.FX ? process.env.FX.split(',') : null;
const LIM = { still: 0.1, slow: 0.25, fast: 0.25, rotate: 0.25 };
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm', '.bin': 'application/octet-stream' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });

// 特效清單：name、幾隻手、怎麼放（在頁面裡、遊戲內部執行的程式字串；i＝施法的手、sp＝掌心、hs＝手的大小）
const FX = [
  ...[0, 1, 2, 3, 4].map(el => ({ name: `元素球${el}`, hands: 1, spawn: `C[i].st='ball'; C[i].el=${el}; C[i].mix=false; C[i].el2=null; C[i].age=1; C[i].multi=1; C[i].pos.copy(sp); C[i].tgt.copy(sp);` })),
  { name: '二合一球(火冰)', hands: 1, spawn: `C[i].st='ball'; C[i].el=0; C[i].mix=true; C[i].el2=1; C[i].age=1; C[i].multi=1; C[i].pos.copy(sp); C[i].tgt.copy(sp);` },
  { name: '三連球(雷)', hands: 1, spawn: `C[i].st='ball'; C[i].el=2; C[i].mix=false; C[i].el2=null; C[i].age=1; C[i].multi=3; C[i].pos.copy(sp); C[i].tgt.copy(sp);` },
  { name: '手心法印', hands: 1, spawn: `palmSealSpawn(i, 1, 'cast', undefined, () => true);` },
  { name: '疊陣', hands: 1, spawn: `STACK.force = { i, n: 4, el: 1 };` },
  { name: '彈匣(手槍上膛)', hands: 1, spawn: `C[i].mag = [0, 1, 2, 3, 4, 0];` },
  { name: '環繞球', hands: 1, spawn: `castOrbit(i, 0, sp, hs);` },
  { name: '結界(掌前)', hands: 1, spawn: `castWard(i, 1, sp, hs);` },
  { name: '融合砲(掌心光束)', hands: 1, spawn: `castCannon(i, { name: 'T', el: 0, el2: 3 }, sp);` },
  { name: '握劍', hands: 1, sword: true, spawn: `F = i; S = 1 - i; kind = 'slide'; st = 'held'; reveal = 1; opacity = 1; flip = false; lockN = 0; doneFired = true; fitSword(G[i].pose ? G[i].pose.span : 0.08, hs); swordSc0 = sc; swordHs0 = G[i].scale || 1; sword.visible = true; followPose(heldPose(), true);` },
  { name: '超大火球(雙手)', hands: 2, spawn: `for (const j of [0, 1]) { const p = palmSpot(j); C[j].st = 'ball'; C[j].el = 0; C[j].age = 1; C[j].pos.copy(p); C[j].tgt.copy(p); } startMega(hs);` },
  { name: '融合球(雙手蒸氣)', hands: 2, spawn: `duo.key = '0,1'; startFused(FUSE['0,1'], palmSpot(0).clone().add(palmSpot(1)).multiplyScalar(0.5), hs);` },
  { name: '火龍捲(雙手)', hands: 2, spawn: `duo.key = '0,3'; spawnEnt(FUSE['0,3'], palmSpot(0).clone().add(palmSpot(1)).multiplyScalar(0.5), hs);` },
  { name: '雷雲(雙手)', hands: 2, spawn: `duo.key = '2,3'; spawnEnt(FUSE['2,3'], palmSpot(0).clone().add(palmSpot(1)).multiplyScalar(0.5), hs);` },
  { name: '光之盾(雙手)', hands: 2, spawn: `castShield();` },
].filter(f => !ONLY || ONLY.some(o => f.name.includes(o)));

// 頁面裡（遊戲模組內部）用的量測工具：回傳每一格 [特效點, 參考點]（space 座標）→ 投影到 640×480
const PAGE_TOOLS = `window.__FXA = (() => {
  const V = THREE.Vector3;
  const cam = () => (MON.vr && VR.cam ? VR.cam : MON.on ? monCam() : camera);
  const pj = v => { const w = v.clone().applyMatrix4(space.matrixWorld).project(cam()); return [(w.x + 1) / 2 * 640, (1 - w.y) / 2 * 480]; };
  const palmC = (get) => { const n = ['wrist', 'index-finger-phalanx-proximal', 'middle-finger-phalanx-proximal', 'pinky-finger-phalanx-proximal'].map(get); return n.every(Boolean) ? n.reduce((a, b) => a.clone().add(b), new V()).multiplyScalar(0.25) : null; };
  const lf = n => lfx.filter(f => f.name === n);
  function pairs(name, i) {   // 這個特效的 [特效點, 參考點] 列表
    const out = [], add = (a, b) => { if (a && b) out.push([a.clone(), b.clone()]); };
    const sp = palmSpot(i);
    if (name.startsWith('元素球') || name.startsWith('二合一球') || name.startsWith('三連球')) { const b = balls[i]; if (b && b.isObject3D) add(b.position, sp); }
    else if (name === '手心法印') { const q = palmSeals.find(q => q.i === i), g = G[i], pf = g && g.pose && g.pose.pf; if (q && pf && sp) { const nrm = (palmNrm(i) || new V(0, 0, 1)).clone(); if (phoneLike() && nrm.z < 0) nrm.negate(); const c = pf.o.clone(); if (phoneLike()) c.z = sp.z; add(q.h.obj.position, c.addScaledVector(nrm.normalize(), pf.hs * 0.85 * 0.06)); } }
    else if (name === '疊陣') { const S = STACK.slots[i], g = G[i], pf = g && g.pose && g.pose.pf; if (S && S.g.visible && pf && sp) add(S.L[0].m.position, STACK.force ? sp : sp.clone().lerp(pf.o, 0.5)); }   // 設計：平常在手腕跟手心中間；強制顯示（測試用 STACK.force）時在手心
    else if (name.startsWith('彈匣')) { const S = C[i].magS || []; if (S.length) add(S.reduce((a, x) => a.add(x.position), new V()).multiplyScalar(1 / S.length), sp); }
    else if (name === '環繞球') for (const f of lf('orbit')) add(f.pos, sp);
    else if (name.startsWith('結界')) for (const f of lf('ward')) { const far = !!MON.vr, R = MON.vr ? (far ? WARD_RW_G : WARD_RW) * vrConv : phoneLike() ? hhK() * 0.3 : WARD_RW; if (sp) add(f.pos, wardSpot(i, sp, R, far).pos); }
    else if (name.startsWith('融合砲')) for (const f of lf('cannon')) add(f.o, sp);
    else if (name === '握劍') { if (F >= 0 && st !== 'idle') { const hp = heldPose(); if (hp) add(sword.position, hp.pos); } }
    else if (name.startsWith('超大火球') || name.startsWith('融合球')) { if (duo.st === 'mega' && duo.tgt) add(duo.pos, duo.tgt); }
    else if (name.startsWith('火龍捲') || name.startsWith('雷雲')) { for (const e of ents) if (e.follow) { const r = e.tgt.clone();
      if (phoneLike() && !e.anc && !MON.vr) { const kd = k || 1, hh = (ortho.top - ortho.bottom) / 2 * kd, hw = ortho.right * kd, yT = ortho.top * kd, yB = ortho.bottom * kd, es = (phoneLike() ? 0.7 : 1.2) * (e.boost || 1);   // 手機畫面：設計上雲貼畫面上方、龍捲從畫面底部長上來（只有左右跟著手）→ 參考點照同樣夾
        if (e.kind === 'cloud') { r.x = clamp(r.x, -hw + 0.4 * es, hw - 0.4 * es); r.y = clamp(r.y, yT - hh * 1.2, yT - 0.6 * es); } else { r.x = clamp(r.x, -hw + 0.5 * es, hw - 0.5 * es); r.y = clamp(r.y, yB + 0.05, yT - 1.15 * es); } }
      add(e.pos, r); } }
    else if (name.startsWith('光之盾')) lf('shield').forEach((f, j) => { const s = palmSpot(j); if (s) add(f.pos, s); });
    return out;
  }
  return {
    measure(name, i) {
      scene.updateMatrixWorld(true); if (MON.vr && VR.scene) VR.scene.updateMatrixWorld(true); const c = cam(); c.updateMatrixWorld(true);
      const h = lastHands[i]; if (!h || !h.visible) return { miss: 'nohand' };
      const w = h.get('wrist'), t = h.get('middle-finger-tip'); const L = w && t ? Math.hypot(...pj(w).map((v, k) => v - pj(t)[k])) : 0;
      const pr = pairs(name, i); if (!pr.length) return { miss: 'nofx', L };
      const d = pr.map(([a, b]) => { const A = pj(a), B = pj(b); return Math.hypot(A[0] - B[0], A[1] - B[1]); });
      const pc = palmC(h.get), rc = h.rawGet ? palmC(h.rawGet) : null;
      const skel = pc && rc ? Math.hypot(...pj(pc).map((v, k) => v - pj(rc)[k])) : null;
      return { L, d: Math.max(...d), skel, pt: pj(pr[0][0]).map(Math.round), ref: pj(pr[0][1]).map(Math.round), hand: pc ? pj(pc).map(Math.round) : null };
    },
    bbox(name, i) {   // 停住時：特效物件「看得到的外框中心」離物件原點多遠（手長倍數）→ 看模組內部有沒有偏（快速版 vs 精美版）
      const b = name.startsWith('元素球') || name.startsWith('二合一球') || name.startsWith('三連球') ? balls[i] : name.startsWith('超大火球') || name.startsWith('融合球') ? duo.m : null;
      if (!b || !b.isObject3D) return null; scene.updateMatrixWorld(true);
      const bx = new THREE.Box3(), tb = new THREE.Box3(), vis = o => { for (let q = o; q; q = q.parent) { if (!q.visible) return false; if (q === b) return true; } return true; };
      b.traverse(o => { if (!(o.isMesh || o.isPoints || o.isLine) || !vis(o)) return; const m = Array.isArray(o.material) ? o.material[0] : o.material; if (m && m.opacity === 0) return; if (o.isInstancedMesh && o.count === 0) return; tb.setFromObject(o); if (!tb.isEmpty() && isFinite(tb.min.x)) bx.union(tb); });   // 只算看得到的部分
      if (bx.isEmpty()) return null; const c = bx.getCenter(new V()); const o = b.getWorldPosition(new V());
      const A = c.clone().project(cam()), B = o.clone().project(cam()); return Math.hypot((A.x - B.x) * 320, (A.y - B.y) * 240);
    },
  };
})(); 0`;

// 程式產生的手（右手、手心朝鏡頭、手指朝上；公尺）：MediaPipe 21 點順序
const TPL = [[0, 0, 0], [0.025, 0.02, -0.005], [0.045, 0.045, -0.01], [0.06, 0.07, -0.015], [0.07, 0.09, -0.02],
  [0.025, 0.09, 0], [0.03, 0.13, -0.005], [0.033, 0.155, -0.008], [0.035, 0.175, -0.01],
  [0.003, 0.095, 0], [0.003, 0.14, -0.005], [0.003, 0.168, -0.008], [0.003, 0.19, -0.01],
  [-0.017, 0.09, 0], [-0.02, 0.13, -0.005], [-0.022, 0.155, -0.008], [-0.024, 0.175, -0.01],
  [-0.035, 0.08, 0], [-0.042, 0.11, -0.005], [-0.046, 0.128, -0.008], [-0.05, 0.145, -0.01]];
const MP_NAMES = ['wrist', 'thumb-metacarpal', 'thumb-phalanx-proximal', 'thumb-phalanx-distal', 'thumb-tip'].concat(...['index', 'middle', 'ring', 'pinky'].map(f => ['phalanx-proximal', 'phalanx-intermediate', 'phalanx-distal', 'tip'].map(s => `${f}-finger-${s}`)));
const PC = [0.003, 0.07, 0];   // 轉動中心：手掌中間
function handPts(mir, rz, ry) {   // 轉好的 3D 點（公尺，y 朝上）
  const cz = Math.cos(rz), sz = Math.sin(rz), cy = Math.cos(ry), sy = Math.sin(ry);
  return TPL.map(([x0, y0, z0]) => { let x = (mir ? -x0 : x0) - (mir ? -PC[0] : PC[0]), y = y0 - PC[1], z = z0;
    [x, y] = [x * cz - y * sz, x * sz + y * cz]; [x, z] = [x * cy + z * sy, -x * sy + z * cy]; return [x, y, z]; });
}
// 動作：回傳第 n 格（dt 秒）手的偏移（畫面高度單位或公尺）與角度
const PROF = {
  still: (t) => ({ dx: 0, dy: 0, rz: 0, ry: 0 }),
  slow: (t) => ({ dx: 0.1 * Math.sin(2 * Math.PI * 0.3 * t), dy: 0.04 * Math.sin(2 * Math.PI * 0.2 * t), rz: 0, ry: 0 }),
  fast: (t) => ({ dx: 0.15 * Math.sin(2 * Math.PI * 1.5 * t), dy: 0.05 * Math.sin(2 * Math.PI * 1.1 * t), rz: 0, ry: 0 }),
  rotate: (t) => ({ dx: 0, dy: 0, rz: (60 * Math.PI / 180) * Math.sin(2 * Math.PI * 1.0 * t), ry: (40 * Math.PI / 180) * Math.sin(2 * Math.PI * 0.7 * t) }),
};
function mpResult(hands) {   // hands: [{cx, cy, mir, rz, ry}]（cx, cy：影像 0～1）
  const S = 0.3 / 0.19, asp = 640 / 480, r = { landmarks: [], worldLandmarks: [], handedness: [] };
  for (const h of hands) { const P = handPts(h.mir, h.rz, h.ry);
    r.landmarks.push(P.map(([x, y, z]) => ({ x: h.cx + x * S / asp, y: h.cy - y * S, z: z * S })));   // 前鏡頭：畫面左右鏡像（遊戲裡 0.5 − x）；V0.3.17 改 +x、世界 +z：拇指在原始畫面右邊、指尖往鏡頭彎＝手心朝鏡頭（以前寫成手背朝鏡頭，docs/experiments/HAND_MODEL_V0317.md 第一節）
    r.worldLandmarks.push(P.map(([x, y, z]) => ({ x: x, y: -y, z: z })));
    r.handedness.push([{ categoryName: h.mir ? 'Left' : 'Right', score: 0.98 }]); }
  return r;
}
function mrJoints(h) {   // MR：space 座標（公尺）；手在鏡頭前 0.6 m
  const P = handPts(h.mir, h.rz, h.ry), J = {}; MP_NAMES.forEach((n, j) => { J[n] = [h.x + P[j][0], h.y + P[j][1], h.z + P[j][2]]; });
  return { joints: J, handedness: h.mir ? 'left' : 'right' };
}

async function runMode(pg, mode, lv) {
  const S = (src) => pg.evaluate(s => window.__sim.dbg(s), src);
  const res = [];
  if (mode === 'phone') await pg.evaluate(() => { __sim.phoneLike(true); __sim.monster(true); });
  else if (mode === 'forest') { await pg.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); __sim.vrView(0, 0, 0, -0.05); }); await pg.waitForTimeout(1500); }
  else { await pg.evaluate(() => { __sim.vr(false); __sim.monster(false); __sim.phoneLike(false); __sim.smooth(true); }); await S(`space.scale.setScalar(1); k = 0; 0`); }   // MR：space 跟世界 1:1（跟頭盔模式一樣）
  await S(`MON.queue = []; MON.breakT = 1e9; if (typeof monClear === 'function') monClear(); tether = () => null; 0`);
  await S(PAGE_TOOLS);
  const isMR = mode === 'mr', dt = isMR ? 1 / 60 : 1 / 30, N = isMR ? 60 : 30;
  for (const fx of FX) for (const pn of Object.keys(PROF)) {
    const r = await pg.evaluate(async ({ dbgx, fx, pn, isMR, dt, N, mode, PROFsrc, TPL, MP_NAMES, PCsrc, fns }) => {
      const D = __sim.dbg, PROF = eval('(' + PROFsrc + ')'), PC = PCsrc;
      const handPts = eval('(' + fns.handPts + ')'), mpResult = eval('(' + fns.mpResult + ')'), mrJoints = eval('(' + fns.mrJoints + ')');
      D(`clearFire(); clearLfx(); resetState(); for (const q of palmSeals.splice(0)) { space.remove(q.h.obj); } STACK.force = null; for (const e of ents) killEnt(e); ents.length = 0; 0`);
      const base = fx.hands === 2 ? [{ cx: 0.62, cy: 0.55, mir: false }, { cx: 0.38, cy: 0.55, mir: true }] : [{ cx: 0.55, cy: 0.55, mir: false }];
      const frame = (p) => {
        if (fx.sword) D(`if (F >= 0) G[F].notFistT = 0; 0`);
        if (isMR) { const hs = base.map((b, j) => mrJoints({ mir: b.mir, rz: p.rz, ry: p.ry, x: (b.mir ? -0.09 : 0.09) * (fx.hands === 2 ? 1 : 0) + p.dx * 0.5, y: 0.3 + p.dy * 0.5, z: 1.3 }));
          __sim.set(fx.hands === 2 ? [hs[1], hs[0]] : [hs[0], null]); __sim.step(dt); }
        else { __sim.mpFrame(mpResult(base.map(b => ({ ...b, cx: b.cx + p.dx * 480 / 640, cy: b.cy - p.dy, rz: p.rz, ry: p.ry }))), 640 / 480, dt, true);
          D(mode === 'forest' ? `space.scale.setScalar(1 / (k || 1)); vrTick(${dt}); 0` : `space.scale.setScalar(1 / (k || 1)); 0`); }
      };
      for (let n = 0; n < 14; n++) frame(PROF.still(0));   // 手先穩定出現（平滑、手勢、左右手）
      const hi = D(`lastHands.findIndex(h => h && h.visible)`); if (hi < 0) return { err: 'nohand' };
      const palmBack = isMR ? null : D(`G.filter((g, i) => lastHands[i] && lastHands[i].visible).map(g => !!g.back)`);   // V0.3.17：假手要判成手心朝鏡頭（全部 false）
      const sp0 = D(`(() => { const i = ${hi}, sp = palmSpot(i), hs = G[i].scale || 1; ${fx.spawn.replace(/`/g, '')} ; return 1; })()`);
      for (let n = 0; n < 20; n++) frame(PROF.still(0));   // 特效出場動畫（例如大火球升到手上方）跑完再量
      const rows = []; let bb = null;
      for (let n = 0; n < N; n++) { frame(PROF[pn]((n + 1) * dt)); const m = D(`__FXA.measure(${JSON.stringify(fx.name)}, ${hi})`); if (m && m.d != null) rows.push(m); else if (n === N - 1 && !rows.length) return { err: (m && m.miss) || 'none' }; }
      if (pn === 'still') bb = D(`__FXA.bbox(${JSON.stringify(fx.name)}, ${hi})`);
      const L = rows.reduce((a, r) => a + r.L, 0) / rows.length, mx = Math.max(...rows.map(r => r.d)), sk = rows.filter(r => r.skel != null).map(r => r.skel);
      const last = rows[rows.length - 1]; return { dbg: dbgx ? D(dbgx) : undefined, palmBack, pt: last.pt, ref: last.ref, hand: last.hand, n: rows.length, L: +L.toFixed(1), px: +mx.toFixed(1), hl: +(mx / L).toFixed(3), skel: sk.length ? +Math.max(...sk).toFixed(1) : null, bbox: bb != null ? +(bb / L).toFixed(3) : null };
    }, { dbgx: process.env.DBGX || '', fx, pn, isMR, dt, N, mode, PROFsrc: '{' + Object.entries(PROF).map(([k, f]) => k + ':' + f.toString()).join(',') + '}', TPL, MP_NAMES, PCsrc: PC,
      fns: { handPts: handPts.toString().replace('TPL.map', JSON.stringify(TPL) + '.map').replace(/PC\[/g, `${JSON.stringify(PC)}[`), mpResult: mpResult.toString(), mrJoints: mrJoints.toString().replace('MP_NAMES.forEach', JSON.stringify(MP_NAMES) + '.forEach') } });
    const ok = r.err ? null : r.hl <= LIM[pn] + 1e-9;
    res.push({ lv, mode, fx: fx.name, prof: pn, ...r, ok });
    console.log(`${lv}\t${mode}\t${fx.name}\t${pn}\t` + (r.dbg !== undefined ? JSON.stringify(r.dbg) + '	' : '') + (r.err ? '略過：' + r.err : (process.env.PTS ? `特效${r.pt} 參考${r.ref} 手${r.hand}	` : '') + `${r.px}px\t${r.hl} 手長\t${ok ? '✓' : '✗'}\t骨骼平滑落後 ${r.skel}px${r.bbox != null ? '\t外框中心偏 ' + r.bbox : ''}`));
  }
  return res;
}

// ---------- V0.3.14 鏡頭模式：手上的特效在畫面內、丟出去撞邊爆炸 ----------
const CAM_TOOLS = `window.__CAMT = (() => {
  const V = THREE.Vector3, tb = new THREE.Box3();
  function visBox(objs) {   // 跟遊戲的 cfBox 分開寫：Box3 逐頂點（precise），InstancedMesh 重算外框；只算看得到的、不透明度不是 0 的
    const out = new THREE.Box3();
    for (const r of objs) r.traverseVisible(o => { if (!(o.isMesh || o.isPoints || o.isLine || o.isSprite)) return; const m = Array.isArray(o.material) ? o.material[0] : o.material; if (m && m.opacity === 0) return;
      if (o.isInstancedMesh) {   // 實例：縮成 0 的（藏起來的）不算；其他照實例矩陣
        o.updateWorldMatrix(true, false); o.geometry.computeBoundingBox(); const M = new THREE.Matrix4();
        for (let j = 0; j < o.count; j++) { o.getMatrixAt(j, M); if (Math.abs(M.determinant()) < 1e-12) continue; tb.copy(o.geometry.boundingBox).applyMatrix4(M.premultiply(o.matrixWorld)); out.union(tb); } return; }
      tb.makeEmpty(); tb.expandByObject(o, true); if (!tb.isEmpty() && isFinite(tb.min.x) && isFinite(tb.max.x)) out.union(tb); });
    return out;
  }
  function hl() { const h = lastHands.find(h => h && h.visible); if (!h) return 0; const w = h.get('wrist').clone().applyMatrix4(space.matrixWorld), t = h.get('middle-finger-tip').clone().applyMatrix4(space.matrixWorld); return Math.hypot(w.x - t.x, w.y - t.y) * vhPx; }
  return {
    hand() {   // 手上的特效：camFit 推完 → 外框超出鏡頭畫面幾 px；還原
      const sv = camFit(), last = CF.last.slice(), B = camBox(true); scene.updateMatrixWorld(true);
      const gs = cfGroups(), objs = gs.flatMap(g => g.objs), bx = visBox(objs); camFitUndo(sv);
      if (bx.isEmpty()) return { miss: 'nofx', groups: gs.length };
      const over = Math.max(0, B.x0 - bx.min.x, bx.max.x - B.x1, B.y0 - bx.min.y, bx.max.y - B.y1) * vhPx;
      const sh = last.reduce((a, q) => Math.max(a, Math.hypot(q.dx, q.dy)), 0) * vhPx, L = hl(), shH = last.filter(q => q.kind === 'hand' || q.kind === 'sword').reduce((a, q) => Math.max(a, Math.hypot(q.dx, q.dy)), 0) * vhPx;
      return { cf: last, over: +over.toFixed(2), push: last.length, s: last.length ? Math.min(...last.map(q => q.s)) : 1, shift: +sh.toFixed(1), shiftHL: L ? +(sh / L).toFixed(3) : null, handShiftHL: L ? +(shH / L).toFixed(3) : null, L: +L.toFixed(1), box: [bx.min.x, bx.max.x, bx.min.y, bx.max.y].map(v => +(v * vhPx).toFixed(0)), cam: [B.x0, B.x1, B.y0, B.y1].map(v => +(v * vhPx).toFixed(0)) };
    },
    edge() {   // 撞邊爆炸的特效：推完之後的外框
      const sv = camFit(), B = camBox(true); scene.updateMatrixWorld(true); const objs = fx3dLive.filter(e => e.edge).map(e => e.h.obj), bx = visBox(objs); camFitUndo(sv);
      if (!objs.length || bx.isEmpty()) return { n: objs.length, over: null };
      return { n: objs.length, over: +(Math.max(0, B.x0 - bx.min.x, bx.max.x - B.x1, B.y0 - bx.min.y, bx.max.y - B.y1) * vhPx).toFixed(2) };
    },
  };
})(); 0`;
async function runCam(pg, lv) {
  const S = (src) => pg.evaluate(s => window.__sim.dbg(s), src), res = [];
  await pg.evaluate(() => { __sim.vr(false); __sim.monster(false); __sim.phoneLike(true); __sim.smooth(false); });
  await S(`MON.queue = []; tether = () => null; 0`); await S(PAGE_TOOLS); await S(CAM_TOOLS);
  const on = await S(`camOn()`); console.log(lv, 'cam 模式 camOn =', on);
  const POS = { 中間: [[0.55, 0.55], [0.62, 0.55, 0.38, 0.55]], 左邊: [[0.04, 0.55], [0.2, 0.55, 0.05, 0.55]], 右邊: [[0.96, 0.55], [0.95, 0.55, 0.8, 0.55]], 上邊: [[0.55, 0.33], [0.62, 0.33, 0.38, 0.33]], 下邊: [[0.55, 0.985], [0.62, 0.985, 0.38, 0.985]] };
  for (const fx of FX) for (const [pn, P] of Object.entries(POS)) {
    const r = await pg.evaluate(async ({ fx, P, fns }) => {
      const D = __sim.dbg, mpResult = eval('(' + fns.mpResult + ')'), handPts = eval('(' + fns.handPts + ')');
      D(`clearFire(); clearLfx(); resetState(); for (const q of palmSeals.splice(0)) { space.remove(q.h.obj); } STACK.force = null; for (const e of ents) killEnt(e); ents.length = 0; for (const e of fx3dLive.slice()) fx3dKill(e); 0`);
      const p2 = fx.hands === 2 ? P[1] : P[0], base = fx.hands === 2 ? [{ cx: p2[0], cy: p2[1], mir: false }, { cx: p2[2], cy: p2[3], mir: true }] : [{ cx: p2[0], cy: p2[1], mir: false }];
      const frame = () => { if (fx.sword) D(`if (F >= 0) G[F].notFistT = 0; 0`); __sim.mpFrame(mpResult(base.map(b => ({ ...b, rz: 0, ry: 0 }))), 640 / 480, 1 / 30, true); D(`space.scale.setScalar(1 / (k || 1)); 0`); };
      for (let n = 0; n < 14; n++) frame();
      const hi = D(`lastHands.findIndex(h => h && h.visible)`); if (hi < 0) return { err: 'nohand' };
      D(`(() => { const i = ${hi}, sp = palmSpot(i), hs = G[i].scale || 1; ${fx.spawn.replace(/`/g, '')} ; return 1; })()`);
      for (let n = 0; n < 20; n++) frame();
      return D(`__CAMT.hand()`);
    }, { fx, P, fns: { handPts: handPts.toString().replace('TPL.map', JSON.stringify(TPL) + '.map').replace(/PC\[/g, `${JSON.stringify(PC)}[`), mpResult: mpResult.toString().replace('handPts(', '(' + handPts.toString().replace('TPL.map', JSON.stringify(TPL) + '.map').replace(/PC\[/g, `${JSON.stringify(PC)}[`) + ')(') } });
    const ok = r.err || r.miss ? null : r.over <= 1 && (pn !== '中間' || (r.handShiftHL ?? 0) <= LIM.still);   // 手在中間：錨在手上的（掌心／握點）不能推；超大火球（球心設計在兩手上方、比畫面大）、龍捲／雷雲（設計上貼畫面下／上緣）的錨點本來就不在手上，只列數字
    res.push({ lv, mode: 'cam', fx: fx.name, prof: pn, ...r, ok, kind: 'hand' });
    console.log(`${lv}\tcam\t${fx.name}\t${pn}\t` + (r.err || r.miss ? '略過：' + (r.err || r.miss) : `超出 ${r.over}px\t推了 ${r.push} 組（縮 ${r.s}、移 ${r.shift}px＝${r.shiftHL} 手長；錨在手上的移 ${r.handShiftHL}）\t${ok ? '✓' : '✗'}\t外框 ${r.box} 畫面 ${r.cam}`));
  }
  // 丟出去撞邊爆炸
  const THROWS = [];
  for (const [en, d] of [['右', [1, 0.1]], ['左', [-1, -0.1]], ['上', [0.1, 1]], ['下', [-0.1, -1]]]) for (let el = 0; el < 5; el++) THROWS.push({ name: `球${el}→${en}邊`, src: `__sim.shoot(0, 0, ${d[0]}, ${d[1]}, ${el})`, side: en });
  THROWS.push({ name: '融合彈(火冰)→右邊', src: `__sim.shootFused(0, 1, 0, 0, 1, 0.05, 2.5)`, side: '右' }, { name: '丟法陣(冰)→右邊', src: `__sim.cast('sealthrow', 1, 0, 0)`, side: '右' });
  for (const t of THROWS) {
    const r = await pg.evaluate(async (t) => {
      const D = __sim.dbg; D(`clearFire(); clearLfx(); resetState(); for (const e of fx3dLive.slice()) fx3dKill(e); for (const e of ents) killEnt(e); ents.length = 0; fireLog.length = 0; 0`);
      eval(t.src); let hit = null;
      for (let n = 0; n < 120 && !hit; n++) { __sim.monTick(1 / 30); hit = D(`fireLog.find(x => x.startsWith('edge:')) || null`); }
      if (!hit) return { err: 'noedge' };
      const [x, y] = hit.slice(5).split(',').map(Number), B = D(`camBox()`), kd = D(`k || 1`), vh = D(`vhPx`);
      const dEdge = { 右: Math.abs(x - B.x1), 左: Math.abs(x - B.x0), 上: Math.abs(y - B.y1), 下: Math.abs(y - B.y0) }[t.side] / kd * vh;
      let worst = 0, n3 = 0; for (let n = 0; n < 12; n++) { __sim.monTick(1 / 30); const e = D(`__CAMT.edge()`); if (e.over != null) { worst = Math.max(worst, e.over); n3 = Math.max(n3, e.n); } }
      return { at: [+(x / kd * vh).toFixed(0), +(y / kd * vh).toFixed(0)], dEdge: +dEdge.toFixed(2), fx3: n3, over: +worst.toFixed(2), boom: D(`fireLog.filter(x => x === 'boom' || x.startsWith('fuse:')).length`) };
    }, t);
    const ok = r.err ? false : r.dEdge <= 2 && r.over <= 1 && r.fx3 > 0;   // fx3＝撞邊產生的爆炸 3D 特效（boom＝fireLog 裡的 boom 筆數，冰／風的爆炸走別條路不記，只列參考）
    res.push({ lv, mode: 'cam', fx: t.name, prof: 'throw', ...r, ok, kind: 'throw' });
    console.log(`${lv}\tcam\t${t.name}\t` + (r.err ? '✗ ' + r.err : `爆在 ${r.at}px（離邊 ${r.dEdge}px）\t3D 特效 ${r.fx3} 個、推完超出 ${r.over}px\t爆炸 ${r.boom}\t${ok ? '✓' : '✗'}`));
  }
  return res;
}

srv.listen(0, async () => {
  const port = srv.address().port, b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const all = [], errsAll = {};
  for (const lv of LVS) {
    const ctx = await b.newContext({ viewport: { width: 640, height: 480 }, serviceWorkers: 'block' });
    const pg = await ctx.newPage(), errs = []; pg.on('pageerror', e => errs.push(e.message.slice(0, 200))); pg.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
    await pg.goto(`http://127.0.0.1:${port}/index.html?sim&q=${lv}`, { waitUntil: 'load', timeout: 180000 });
    await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.storm && !!FX3X.fuse && !!FX3X.seal && !!FX3X.stance && !!FX3X.dome && typeof FLYSWORD !== "undefined" && !!FLYSWORD'), null, { timeout: 300000, polling: 500 });
    const info = await pg.evaluate(() => __sim.dbg('({ FXQ_ON, QUAL, fire: fxPath("fire") })')); console.log(lv, JSON.stringify(info));
    for (const md of MODES) all.push(...(md === 'cam' ? await runCam(pg, lv) : await runMode(pg, md, lv)));
    errsAll[lv] = errs.slice(0, 20); if (errs.length) console.log(lv, '頁面錯誤：', errs.slice(0, 5));
    await ctx.close();
  }
  await b.close(); srv.close();
  const bad = all.filter(r => r.ok === false), skip = all.filter(r => r.ok == null);
  console.log(`\n合計 ${all.length} 項：通過 ${all.filter(r => r.ok).length}、超標 ${bad.length}、略過 ${skip.length}`);
  const pb = all.filter(r => Array.isArray(r.palmBack)); console.log(`V0.3.17 假手手心朝鏡頭：${pb.filter(r => r.palmBack.length && r.palmBack.every(v => !v)).length}／${pb.length} 項判成手心朝鏡頭（G.back 全 false）`);
  for (const r of bad) console.log(r.mode === 'cam' ? `  ✗ ${r.lv} cam ${r.fx} ${r.prof}：${JSON.stringify(r)}` : `  ✗ ${r.lv} ${r.mode} ${r.fx} ${r.prof}：${r.px}px（${r.hl} 手長，標準 ${LIM[r.prof]}）`);
  if (OUT) fs.writeFileSync(OUT, JSON.stringify({ date: new Date().toISOString(), LIM, rows: all, errs: errsAll }, null, 1));
  process.exit(bad.length ? 1 : 0);
});
