// V0.3.37「手每格都動（補間）」測試：兩次辨識結果之間，畫出來的手每一格都更新；手勢判定、丟球速度不受影響
// 用法：node tests/hand-lerp-test.js [port] [輸出 JSON 檔（選填）]　（在 DGX 的 Docker 裡跑；筆電不要跑瀏覽器）
//   環境變數 SWEEP=1（選填）：多跑幾組參數（推的比例 gain、上限 capK）比較，選預設值用
// 做法：?sim 測試模式、不開鏡頭、不跑 MediaPipe。用程式產生 21 點的手（MediaPipe 格式，跟 tests/fx-anchor-test.js 同一隻），手的真正位置是公式算的（真值）。
//   模擬手機那條路的時間：畫面每秒 60 格（虛擬時鐘）；鏡頭每秒 30 張；一次辨識要 lat 毫秒（66 → 每秒約 15 次、50 → 每秒約 20 次），
//   辨識結果＝「送出那一張鏡頭畫面當時」手的位置，過 lat 毫秒才回來；回來的那一格餵 __sim.hlFrame(結果)，其他格餵 __sim.hlFrame(null)（跟主迴圈同一個順序：判定 → 補間 → 畫）。
//   每一格讀「畫出來的手」（補間開：HL.out；關：lastHands，＝以前的行為）的掌心，投影到 640×480，跟同一時刻的真值比。
// 量：
//   A. 更新率：手在動的時候，畫出來的手每秒動幾次（關：＝辨識次數；開：應該接近 60）
//   B. 等速移動：跟真值的差（像素、手長倍數）、落後幾毫秒；每一格移動量的均勻程度（最大一步 ÷ 平均一步；關的時候是「停 3 格、跳一大步」）
//   C. 急停：停下來之後衝過頭多少（像素、佔「一次辨識走的距離」的比例）、多久回到位（±1 像素）
//   D. 來回揮（正弦）：差的平均／最大；折返點衝過頭
//   E. 手不動＋辨識雜訊：畫出來的手抖動（每格位移的均方根）不能比關的時候大太多
//   F. 辨識中斷（結果不再回來）：畫出來的手最多再走 capK 個辨識間隔（≤ 0.1 秒）就停；手消失（結果裡沒有手）→ 不補、照原本流程消失
//   G. 判定不受影響：同一段輸入（移動、手上有球、快速往鏡頭推）補間開／關各跑一次，每一筆辨識結果當下的 手勢／施法狀態／手的速度（丟球用）／事件紀錄 完全一樣；深度 z 跟真的那一筆一樣
//   H. 錨點：手上的球離「畫出來的掌心」≤ 0.25 手長（移動中）；握劍時劍柄＝握點＋畫出來的手的位移，辨識那一格判定前有還原（不累積飄移）
//   I. 兩隻手：各自補各自的（不會互相影響）；多人共享模式（4 隻手）也有補
//   J. 森林：3D 手每格更新；手指關節範圍（vrlLimit）補間之後仍然在範圍內（再夾一次＝不用修）
//   K. ?handlerp=0：補間關掉（HL.on＝false、沒有更新次數、畫出來的手＝真的辨識結果）
//   L. 每格多花多少主執行緒時間（hlShow＋多出來的 updateDots／updateVrHands…；相對值）
//   全部：console 錯誤 0
const path = require('path'), http = require('http'), fs = require('fs');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const root = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8871), OUT = process.argv[3] || '', SWEEP = process.env.SWEEP === '1';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm', '.bin': 'application/octet-stream', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const res = { ok: [], bad: [], data: {} }, ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };

// ---- 下面這一段在頁面裡跑（window.__HLT）----
const PAGE = () => {
  const D = s => window.__sim.dbg(s), ASP = 640 / 480;
  // 程式產生的手（右手、手心朝鏡頭、手指朝上；公尺）：MediaPipe 21 點順序（同 tests/fx-anchor-test.js）
  const TPL = [[0, 0, 0], [0.025, 0.02, -0.005], [0.045, 0.045, -0.01], [0.06, 0.07, -0.015], [0.07, 0.09, -0.02], [0.025, 0.09, 0], [0.03, 0.13, -0.005], [0.033, 0.155, -0.008], [0.035, 0.175, -0.01],
    [0.003, 0.095, 0], [0.003, 0.14, -0.005], [0.003, 0.168, -0.008], [0.003, 0.19, -0.01], [-0.017, 0.09, 0], [-0.02, 0.13, -0.005], [-0.022, 0.155, -0.008], [-0.024, 0.175, -0.01], [-0.035, 0.08, 0], [-0.042, 0.11, -0.005], [-0.046, 0.128, -0.008], [-0.05, 0.145, -0.01]];
  const PC = [0.003, 0.07, 0];
  // 反折的手指（測手指關節範圍）：食指、中指整根往手背折
  const BENT = TPL.map((p, j) => (j >= 6 && j <= 8 ? [p[0], 0.09 + (p[1] - 0.09) * 0.3, 0.02 + (j - 5) * 0.03] : j >= 10 && j <= 12 ? [p[0], 0.095 + (p[1] - 0.095) * 0.2, 0.03 + (j - 9) * 0.03] : p));
  let seed = 12345; const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; }, gauss = () => { let u = 0; for (let i = 0; i < 6; i++) u += rnd(); return (u - 3) / 0.7071; };
  function pts(h) { const T = h.bent ? BENT : TPL, rz = h.rz || 0, ry = h.ry || 0, cz = Math.cos(rz), sz = Math.sin(rz), cy = Math.cos(ry), sy = Math.sin(ry), sc = h.sc || 1;
    return T.map(([x0, y0, z0]) => { let x = (h.mir ? -x0 : x0) - (h.mir ? -PC[0] : PC[0]), y = y0 - PC[1], z = z0; [x, y] = [x * cz - y * sz, x * sz + y * cz]; [x, z] = [x * cy + z * sy, -x * sy + z * cy]; return [x * sc, y * sc, z * sc]; }); }
  function mpResult(hands, noise) { const S = 0.3 / 0.19, r = { landmarks: [], worldLandmarks: [], handedness: [] };
    for (const h of hands) { const P = pts(h), n = () => (noise ? gauss() * noise : 0);
      r.landmarks.push(P.map(([x, y, z]) => ({ x: h.cx + x * S / ASP + n(), y: h.cy - y * S + n(), z: z * S }))); r.worldLandmarks.push(P.map(([x, y, z]) => ({ x, y: -y, z }))); r.handedness.push([{ categoryName: h.mir ? 'Left' : 'Right', score: 0.98 }]); }
    return r; }
  // 讀「畫出來的手」：槽 i 的掌心、手腕、中指尖（640×480 像素）＋ z
  D(`window.__hlRead = (i) => { const cam = MON.vr && VR.cam ? VR.cam : MON.on ? monCam() : camera; scene.updateMatrixWorld(true); cam.updateMatrixWorld(true);
      const pj = v => { const w = v.clone().applyMatrix4(space.matrixWorld).project(cam); return [(w.x + 1) / 2 * 640, (1 - w.y) / 2 * 480]; };
      if (i < 0) i = lastHands.findIndex(x => x && x.visible); if (i < 0) return null;   /* -1＝畫面上第一隻看得到的手（單手的測試：手在畫面哪一半就分到哪個槽） */
      const h = HL.on ? HL.out[i] : lastHands[i], r = lastHands[i]; if (!h || !h.visible) return null;
      const P = ['wrist', 'index-finger-phalanx-proximal', 'middle-finger-phalanx-proximal', 'pinky-finger-phalanx-proximal'].map(n => h.get(n)); if (P.some(p => !p)) return null;
      const c = P.reduce((a, b) => a.clone().add(b), new THREE.Vector3()).multiplyScalar(0.25), w = pj(P[0]), t = pj(h.get('middle-finger-tip')), ft = pj(h.get('index-finger-tip'));
      const zd = JOINTS.reduce((m, n) => { const a = h.get(n), b = r && r.get(n); return a && b ? Math.max(m, Math.abs(a.z - b.z)) : m; }, 0);
      return { c: pj(c), w, L: Math.hypot(w[0] - t[0], w[1] - t[1]), ft, zd }; }; 0`);
  const post = () => D(`space.scale.setScalar(1 / (k || 1)); if (MON.vr) vrTick(1 / 60); 0`);
  const reset = (on, opt) => { D(`clearFire(); clearLfx(); resetState(); SHARE.on && shareSet(false); if (!MON.vr) { k = 0.45; space.scale.setScalar(1 / k); } for (const f of filt) f.clear(); HBASE.length = 0; lastRaw.fill(null); gateN.fill(0); handAge.length = 0; handGone.length = 0; 0`); window.__sim.resetSlots(); window.__sim.fireReset(); window.__sim.hl({ on, reset: true, gain: 1, gainL: 0.5, capK: 1, dec: 1, teK: 0.5, eMax: 0.15, ...(opt || {}) }); seed = 12345; };
  // 跑一段：traj(t) → 這個時刻每隻手的真值 [{cx, cy, ...}]（null＝沒有手）；lat＝一次辨識幾秒；dur＝秒；stopDet＝這個時間之後辨識結果不再回來；jit＝回來的時間多抖幾格（0／1）
  // 回傳每一格：t、有沒有新結果、每隻手畫出來的位置
  function run(traj, { lat = 0.066, dur = 3, noise = 0, stopDet = 1e9, jit = 0, slots = [-1], each, warm = 0.8, trace = false } = {}) {
    const F = 1 / 60, CAM = 1 / 30, out = []; let fly = null, t = 0, lastCap = -1;   // fly＝正在辨識的那一張 { cap, arr }
    const t0 = D('simT');
    for (let n = 0; n < Math.round((dur + warm) / F); n++) { t = (n + 1) * F; const tt = t - warm;   // tt＝這一段的時間（前 warm 秒手停在起點，讓平滑、防誤判穩定）
      let r = null;
      if (fly && fly.arr <= t + 1e-9) { r = fly.r; r.capT = fly.cap; fly = null; }
      if (!fly && t < stopDet + warm) { const cap = Math.floor(t / CAM + 1e-9) * CAM; if (cap > lastCap + 1e-9) { lastCap = cap; const hs = traj(Math.max(0, cap - warm)); fly = { cap, arr: t + lat - 1e-6 + (jit ? Math.floor(rnd() * (jit + 1)) * F : 0), r: mpResult(hs || [], noise) }; } }   // 上一張辨識完、鏡頭有新的一張 → 這一格送出最新的那一張，lat 秒後回來
      window.__sim.hlFrame(r, ASP, F, true); post();
      if (each) each(tt, !!r);
      if (tt >= 0) out.push({ t: tt, det: !!r, h: slots.map(i => window.__hlRead(i)), tr: trace ? D(`(() => { const i = lastHands.findIndex(x => x && x.visible); if (i < 0) return null; const s = HL.S[i], h = lastHands[i]; return [i, +s.g.toFixed(2), +s.spd.toFixed(3), +s.cap.toFixed(3), h.gated ? 1 : 0, +HL.off[i].length().toFixed(4), s.n, +s.iv.toFixed(3), +(G[i].scale || 0).toFixed(3)]; })()`) : undefined });
    }
    return out;
  }
  window.__HLT = { D, run, reset, mpResult, post, ASP };
};

// ---- 分析（Node 這邊）----
const med = a => { const s = a.slice().sort((x, y) => x - y); return s.length ? s[s.length >> 1] : NaN; }, mean = a => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN), p95 = a => { const s = a.slice().sort((x, y) => x - y); return s.length ? s[Math.min(s.length - 1, Math.floor(s.length * 0.95))] : NaN; };
const r1 = v => (v == null || isNaN(v) ? null : Math.round(v * 10) / 10), r2 = v => (v == null || isNaN(v) ? null : Math.round(v * 100) / 100);

(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const open = async (q) => { const pg = await b.newPage({ viewport: { width: 640, height: 480 } }), errs = []; pg.on('pageerror', e => errs.push(e.message.slice(0, 300))); pg.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text()) && !/Failed to load resource/.test(m.text())) errs.push('console: ' + m.text().slice(0, 300)); });
    await pg.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=low&easy=0${q || ''}`, { waitUntil: 'load', timeout: 180000 });
    await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.storm && !!FX3X.fuse && !!FX3X.seal'), null, { timeout: 300000, polling: 500 });
    await pg.evaluate(PAGE); return { pg, errs }; };
  const { pg, errs } = await open('');
  await pg.evaluate(() => { __sim.phoneLike(true); __sim.monster(true); __sim.dbg(`MON.queue = []; MON.breakT = 1e9; if (typeof monClear === 'function') monClear(); window.__tether0 = tether; tether = () => null; 0`); });

  // 真值 → 像素：手停在兩個位置各量一次，線性換算（掌心）
  const cal = await pg.evaluate(() => { const T = window.__HLT, at = (cx, cy) => { T.reset(false); const o = T.run(() => [{ cx, cy }], { dur: 0.5 }); return o[o.length - 1].h[0]; };
    const a = at(0.35, 0.45), c = at(0.65, 0.65); return { a, c }; });
  ok('校正：手停住時有畫出來', !!(cal.a && cal.c), cal.a && { L: r1(cal.a.L) });
  const kx = (cal.c.c[0] - cal.a.c[0]) / 0.3, bx = cal.a.c[0] - kx * 0.35, ky = (cal.c.c[1] - cal.a.c[1]) / 0.2, by = cal.a.c[1] - ky * 0.45, HL_L = cal.a.L;
  const truth = (cx, cy) => [kx * cx + bx, ky * cy + by];
  res.data.cal = { kx: r1(kx), ky: r1(ky), handLenPx: r1(HL_L) };

  // 一段的統計：traj＝單手的 (t) → {cx, cy}
  const TR = {
    lin: v => `t => [{ cx: 0.25 + ${v} * Math.min(t, 1.6), cy: 0.55 }]`,                       // 等速 v（畫面寬／秒）走 1.6 秒
    stop: v => `t => [{ cx: 0.25 + ${v} * Math.min(t, 1.0), cy: 0.55 }]`,                      // 等速走 1 秒後急停（瞬間停住：最壞情況，真人做不到）
    ease: v => `t => [{ cx: 0.25 + ${v} * (t < 0.85 ? t : t < 1.0 ? 0.85 + (t - 0.85) - (t - 0.85) ** 2 / 0.3 : 0.925), cy: 0.55 }]`,   // 等速走 0.85 秒，再用 0.15 秒減速到停（t＝1.0 停住；比較像真人）
    sine: (a, f) => `t => [{ cx: 0.5 + ${a} * Math.sin(2 * Math.PI * ${f} * t), cy: 0.55 + ${a / 3} * Math.sin(2 * Math.PI * ${f * 0.73} * t) }]`,
    still: () => `t => [{ cx: 0.5, cy: 0.55 }]`,
  };
  const trajFn = src => eval('(' + src + ')');
  async function seg(src, opt, on, hlOpt) { return pg.evaluate(({ src, opt, on, hlOpt }) => { const T = window.__HLT; T.reset(on, hlOpt); return T.run(eval('(' + src + ')'), opt); }, { src, opt, on, hlOpt }); }
  function stats(rows, src, t0, t1) {   // t0～t1 之間：差、更新率、步伐
    const f = trajFn(src), R = rows.filter(r => r.t >= t0 && r.t <= t1 && r.h[0]); const err = [], steps = []; let moved = 0, prev = null;
    for (const r of R) { const q = f(r.t)[0], g = truth(q.cx, q.cy), c = r.h[0].c; err.push(Math.hypot(c[0] - g[0], c[1] - g[1])); if (prev) { const d = Math.hypot(c[0] - prev[0], c[1] - prev[1]); steps.push(d); if (d > 0.05) moved++; } prev = c; }
    const ms = mean(steps);
    return { n: R.length, errMean: r1(mean(err)), errP95: r1(p95(err)), errMax: r1(Math.max(...err)), errHand: r2(mean(err) / HL_L), upd: r1(moved / (t1 - t0)), det: r1(R.filter(r => r.det).length / (t1 - t0)), stepMax: r1(Math.max(...steps)), stepMean: r2(ms), stepRatio: r1(Math.max(...steps) / (ms || 1)), stepSd: r2(Math.sqrt(mean(steps.map(s => (s - ms) ** 2)))) };
  }
  const lagMs = (rows, src, v, t0, t1) => { const f = trajFn(src), R = rows.filter(r => r.t >= t0 && r.t <= t1 && r.h[0]); return r1(mean(R.map(r => (truth(f(r.t)[0].cx, 0)[0] - r.h[0].c[0]) / (kx * v))) * 1000); };   // 等速段：沿移動方向落後幾毫秒（kx 可能是負的：前鏡頭左右鏡像，除掉就好）
  function overshoot(rows, src, v, lat) {   // 急停：真值停在 t＝1.0
    const f = trajFn(src), end = truth(f(5)[0].cx, f(5)[0].cy), sgn = Math.sign(kx * v), R = rows.filter(r => r.t >= 1.0 && r.h[0]);
    const over = R.map(r => (r.h[0].c[0] - end[0]) * sgn), mx = Math.max(0, ...over), stepPx = Math.abs(kx * v) * (Math.ceil(lat * 30 - 1e-6) / 30);   // 一次辨識走的距離
    let settle = null; for (let i = R.length - 1; i >= 0; i--) if (Math.abs(R[i].h[0].c[0] - end[0]) > 1) { settle = R[Math.min(R.length - 1, i + 1)].t - 1.0; break; }
    return { overPx: r1(mx), overOfStep: r2(mx / stepPx), overHand: r2(mx / HL_L), stepPx: r1(stepPx), settleMs: settle == null ? 0 : Math.round(settle * 1000) };
  }

  // ===== A～E：兩種辨識速度 × 補間 關／開 =====
  const table = [];
  for (const lat of [0.066, 0.05]) for (const on of [false, true]) {
    const tag = `辨識 ${Math.round(lat * 1000)} 毫秒／補間${on ? '開' : '關'}`, row = { lat, on };
    for (const v of [0.25, 0.6]) { const src = TR.lin(v), rows = await seg(src, { lat, dur: 1.6 }, on); row['lin' + v] = { ...stats(rows, src, 0.5, 1.5), lagMs: lagMs(rows, src, v, 0.5, 1.5) }; }
    for (const v of [0.25, 0.6]) { const src = TR.stop(v), rows = await seg(src, { lat, dur: 2 }, on); row['stop' + v] = overshoot(rows, src, v, lat); }
    for (const v of [0.25, 0.6]) { const src = TR.ease(v), rows = await seg(src, { lat, dur: 2 }, on); row['ease' + v] = overshoot(rows, src, v, lat); }
    { const src = TR.sine(0.15, 1.5), rows = await seg(src, { lat, dur: 3 }, on); row.sine = stats(rows, src, 0.5, 3); }
    { const src = TR.sine(0.1, 0.5), rows = await seg(src, { lat, dur: 3 }, on); row.sineSlow = stats(rows, src, 0.5, 3); }
    { const src = TR.lin(0.4), rows = await seg(src, { lat, dur: 1.6, jit: 1 }, on); row.linJit = { ...stats(rows, src, 0.5, 1.5), lagMs: lagMs(rows, src, 0.4, 0.5, 1.5) }; }   // 結果回來的時間隨機多抖 0～1 格
    { const src = TR.still(), rows = await seg(src, { lat, dur: 3, noise: 0.0015 }, on); const R = rows.filter(r => r.t > 1 && r.h[0]), st = []; for (let i = 1; i < R.length; i++) st.push(Math.hypot(R[i].h[0].c[0] - R[i - 1].h[0].c[0], R[i].h[0].c[1] - R[i - 1].h[0].c[1])); const g = truth(0.5, 0.55);
      row.noise = { jitterRms: r2(Math.sqrt(mean(st.map(x => x * x)))), posRms: r2(Math.sqrt(mean(R.map(r => (r.h[0].c[0] - g[0]) ** 2 + (r.h[0].c[1] - g[1]) ** 2)))) }; }
    table.push(row); console.log(tag, JSON.stringify(row));
  }
  res.data.table = table;
  const T = (lat, on) => table.find(r => r.lat === lat && r.on === on);
  for (const lat of [0.066, 0.05]) { const a = T(lat, false), c = T(lat, true), ms = Math.round(lat * 1000);
    ok(`A 更新率（辨識 ${ms} 毫秒，等速）：補間關＝辨識次數、開 ≥ 57 次／秒`, c['lin0.25'].upd >= 57 && a['lin0.25'].upd <= a['lin0.25'].det + 1, { 關: a['lin0.25'].upd, 開: c['lin0.25'].upd, 辨識: c['lin0.25'].det });
    ok(`B 等速（${ms} 毫秒）：跟真值的差沒有變大、落後的時間沒有變長`, c['lin0.25'].errMean <= a['lin0.25'].errMean + 0.5 && c['lin0.6'].errMean <= a['lin0.6'].errMean + 0.5 && c['lin0.6'].lagMs <= a['lin0.6'].lagMs + 2, { 差px: [a['lin0.25'].errMean, c['lin0.25'].errMean, a['lin0.6'].errMean, c['lin0.6'].errMean], 落後ms: [a['lin0.25'].lagMs, c['lin0.25'].lagMs, a['lin0.6'].lagMs, c['lin0.6'].lagMs] });
    ok(`B 等速（${ms} 毫秒）：每格步伐變均勻（最大一步 ÷ 平均一步 ≤ 1.6；關的時候 ≥ 2.5）`, c['lin0.6'].stepRatio <= 1.6 && a['lin0.6'].stepRatio >= 2.5, { 關: a['lin0.6'].stepRatio, 開: c['lin0.6'].stepRatio });
    ok(`C 瞬間急停（${ms} 毫秒，最壞情況）：衝過頭 ≤ 一次辨識走的距離的 1.1 倍、≤ 0.25 手長，回到位的時間不比關的時候多 0.1 秒以上`, c['stop0.25'].overOfStep <= 1.1 && c['stop0.6'].overOfStep <= 1.1 && c['stop0.6'].overHand <= 0.25 && c['stop0.6'].settleMs <= a['stop0.6'].settleMs + 100, { 慢: c['stop0.25'], 快: c['stop0.6'], 關_快: a['stop0.6'] });
    ok(`C 緩停（${ms} 毫秒，0.15 秒減速到停）：衝過頭 ≤ 一次辨識走的距離的 0.5 倍`, c['ease0.25'].overOfStep <= 0.5 && c['ease0.6'].overOfStep <= 0.5, { 慢: c['ease0.25'], 快: c['ease0.6'], 關_快: a['ease0.6'] });
    ok(`D 來回揮（${ms} 毫秒）：差的平均沒有變大（+1 像素內）`, c.sine.errMean <= a.sine.errMean + 1 && c.sineSlow.errMean <= a.sineSlow.errMean + 1, { 快: [a.sine.errMean, c.sine.errMean], 慢: [a.sineSlow.errMean, c.sineSlow.errMean], 最大: [a.sine.errMax, c.sine.errMax], 快_步伐比: [a.sine.stepRatio, c.sine.stepRatio] });
    ok(`E 手不動＋雜訊（${ms} 毫秒）：位置誤差沒有變大（×1.3 內）、每格抖動 ≤ 0.5 像素`, c.noise.posRms <= a.noise.posRms * 1.3 + 0.1 && c.noise.jitterRms <= 0.5, { 關: a.noise, 開: c.noise });
    ok(`B′ 結果回來的時間會抖（${ms} 毫秒）：差沒有變大`, c.linJit.errMean <= a.linJit.errMean + 0.5, { 關: a.linJit.errMean, 開: c.linJit.errMean, 步伐比: [a.linJit.stepRatio, c.linJit.stepRatio] });
  }
  if (process.env.TRACE) { const src = TR.sine(0.15, 1.5), rows = await seg(src, { lat: 0.066, dur: 1.5, trace: true }, true), f = trajFn(src);
    for (const r of rows.filter(r => r.t > 0.4)) console.log('TRACE', r.t.toFixed(3), r.det ? 'D' : ' ', '真', r1(truth(f(r.t)[0].cx, 0)[0]), '畫', r.h[0] ? r1(r.h[0].c[0]) : null, JSON.stringify(r.tr)); await b.close(); srv.close(); return; }
  if (SWEEP) { const sw = [];
    for (const hlOpt of [{ gain: 0.5 }, { gain: 0.75 }, { gain: 0.85 }, { gain: 1 }, { gain: 1, eMax: 0.1 }, { gain: 1, eMax: 0.2 }, { gain: 1, eMax: 0.5 }, { gain: 1, eMax: 1.5 }, { gain: 1, dec: 0 }, { gain: 1, teK: 0.01 }, { gain: 1, teK: 1 }, { gain: 1, capK: 0.5 }, { gain: 1, gainL: 1 }, { gain: 1, gainL: 0 }, { gain: 1.25 }]) { const lat = 0.066, row = { hlOpt };
      { const src = TR.lin(0.6), rows = await seg(src, { lat, dur: 1.6 }, true, hlOpt); row.lin = { ...stats(rows, src, 0.5, 1.5), lagMs: lagMs(rows, src, 0.6, 0.5, 1.5) }; }
      { const src = TR.stop(0.6), rows = await seg(src, { lat, dur: 2 }, true, hlOpt); row.stop = overshoot(rows, src, 0.6, lat); }
      { const src = TR.ease(0.6), rows = await seg(src, { lat, dur: 2 }, true, hlOpt); row.ease = overshoot(rows, src, 0.6, lat); }
      { const src = TR.sine(0.1, 0.5), rows = await seg(src, { lat, dur: 3 }, true, hlOpt); row.sineSlow = stats(rows, src, 0.5, 3); }
      { const src = TR.sine(0.15, 1.5), rows = await seg(src, { lat, dur: 3 }, true, hlOpt); row.sine = stats(rows, src, 0.5, 3); }
      { const src = TR.still(), rows = await seg(src, { lat, dur: 3, noise: 0.0015 }, true, hlOpt); const R = rows.filter(r => r.t > 1 && r.h[0]), st = []; for (let i = 1; i < R.length; i++) st.push(Math.hypot(R[i].h[0].c[0] - R[i - 1].h[0].c[0], R[i].h[0].c[1] - R[i - 1].h[0].c[1])); row.jitterRms = r2(Math.sqrt(mean(st.map(x => x * x)))); }
      sw.push(row); console.log('SWEEP', JSON.stringify(row)); }
    res.data.sweep = sw; }

  // ===== F：辨識中斷／手消失 =====
  { const src = TR.lin(0.6), rows = await seg(src, { lat: 0.066, dur: 2, stopDet: 0.8 }, true), R = rows.filter(r => r.h[0]), lastDet = rows.filter(r => r.det).pop().t;
    const at = R.find(r => r.t >= lastDet), end = R[R.length - 1], travel = Math.abs(end.h[0].c[0] - at.h[0].c[0]), lim = Math.abs(kx * 0.6) * 0.1 * 1.05;
    const after = R.filter(r => r.t > lastDet + 0.2), still = Math.max(...after.map(r => Math.abs(r.h[0].c[0] - end.h[0].c[0])));
    ok('F 辨識中斷：最後一筆之後最多再走 0.1 秒的距離就停住', travel <= lim && still < 0.01, { 再走px: r1(travel), 上限px: r1(lim), 之後還在動px: r2(still) }); }
  { const gone = await pg.evaluate(() => { const T = window.__HLT; T.reset(true); const o = T.run(t => (t < 1 ? [{ cx: 0.3 + 0.4 * t, cy: 0.55 }] : null), { lat: 0.066, dur: 2 }); const lastSeen = o.filter(r => r.h[0]).pop(); return { lastSeen: lastSeen ? lastSeen.t : null, endVis: !!o[o.length - 1].h[0], shown: window.__sim.hl().shown.slice(0, 2) }; });
    ok('F 手消失：不補（最後不再畫）', !gone.endVis && gone.lastSeen < 1.4 && !gone.shown[0] && !gone.shown[1], gone); }

  // ===== G：判定不受影響 =====
  const judge = async (on) => pg.evaluate((on) => { const T = window.__HLT, D = T.D; T.reset(on); const log = [];
    // 0～1 秒慢慢左右移動；1 秒時把一顆球放到手上；1.6 秒起快速往旁邊揮（0.25 秒走 0.3 個畫面寬＝丟出去）；之後再慢慢移動。手勢標籤固定成張開（SIM_PSF；程式產生的手沒有模型的手勢分數）
    D(`if (window.__tether0) tether = window.__tether0; SIM_PSF = () => 'open'; 0`);
    const traj = t => [{ cx: 0.4 + 0.04 * Math.sin(2 * Math.PI * 0.4 * Math.min(t, 1.6)) + 0.3 * Math.min(1, Math.max(0, (t - 1.6) / 0.25)), cy: 0.55 + 0.02 * Math.sin(2 * Math.PI * 0.5 * t) }]; let put = false;
    T.run(traj, { lat: 0.066, dur: 3, each: (tt, det) => { if (!put && tt >= 1.0 && det) { put = true; D(`(() => { const i = lastHands.findIndex(h => h && h.visible); const sp = palmSpot(i); C[i].st = 'ball'; C[i].el = 0; C[i].mix = false; C[i].el2 = null; C[i].age = 1; C[i].multi = 1; C[i].pos.copy(sp); C[i].tgt.copy(sp); })(); 0`); }
      if (det) log.push(D(`JSON.stringify({ ps: G.slice(0, 2).map(g => g.ps), fist: G.slice(0, 2).map(g => [g.fist, g.sword, +(g.fE || 0).toFixed(6)]), st: C.slice(0, 2).map(c => c.st), spd: C.slice(0, 2).map(c => +(c.spd || 0).toFixed(6)), hp: C.slice(0, 2).map(c => c.hp ? c.hp.toArray().map(v => +v.toFixed(6)) : null), Z: C.slice(0, 2).map(c => +(c.Z || 0).toFixed(6)), tgt: C.slice(0, 2).map(c => c.tgt.toArray().map(v => +v.toFixed(6))), w: lastHands.slice(0, 2).map(h => h && h.visible ? h.get('wrist').toArray().map(v => +v.toFixed(6)) : null), zd: [0, 1].map(i => { const r = lastHands[i] && lastHands[i].visible ? window.__hlRead(i) : null; return r ? r.zd : 0; }), nlog: fireLog.length })`)); } });
    const out = { log, fire: D('JSON.stringify(fireLog)'), lt: D('JSON.stringify(lastThrow, (k, v) => (typeof v === "number" ? +v.toFixed(5) : v))'), upd: window.__sim.hl().st };
    D(`tether = () => null; SIM_PSF = null; 0`); return out; }, on);
  { const a = await judge(false), c = await judge(true); let diff = -1; for (let i = 0; i < Math.max(a.log.length, c.log.length); i++) if (a.log[i] !== c.log[i]) { diff = i; break; }
    ok('G 判定不受影響：每筆辨識結果當下的手勢／狀態／手的速度／目標 補間開關完全一樣', diff < 0 && a.log.length === c.log.length && a.log.length > 20, { 筆數: a.log.length, 第一個不同: diff, 關: diff >= 0 ? a.log[diff] : undefined, 開: diff >= 0 ? c.log[diff] : undefined });
    ok('G 事件紀錄（丟球等）一樣', a.fire === c.fire, { fire: c.fire.slice(0, 200), 關: a.fire === c.fire ? undefined : a.fire.slice(0, 200) });
    ok('G 這一段真的有丟出去（事件紀錄裡有 throw）', /"throw"/.test(c.fire) && /"throw"/.test(a.fire), { fire: c.fire.slice(0, 200) });
    ok('G 丟球的數字（lastThrow：方向、距離、花多久）一樣', a.lt === c.lt && a.lt !== 'null', { lt: c.lt && c.lt.slice(0, 300), 關: a.lt === c.lt ? undefined : a.lt });
    ok('G 深度 z：畫出來的＝真的那一筆（差 0）', c.log.every(s => JSON.parse(s).zd.every(z => z === 0)));
    ok('G 補間關：更新次數 0；開：有更新', a.upd.upd === 0 && c.upd.upd > 100, { 關: a.upd, 開: c.upd }); res.data.judge = { n: a.log.length, fire: c.fire, lt: c.lt }; }

  // ===== H：錨點 =====
  { const h = await pg.evaluate(() => { const T = window.__HLT, D = T.D; T.reset(true); const d = [], sw = []; let put = false;
      T.run(t => [{ cx: 0.5 + 0.15 * Math.sin(2 * Math.PI * 1.5 * t), cy: 0.55 + 0.05 * Math.sin(2 * Math.PI * 1.1 * t) }], { lat: 0.066, dur: 3, each: (tt, det) => { if (!put && tt >= 0.2 && det) { put = true; D(`(() => { const i = lastHands.findIndex(h => h && h.visible); const sp = palmSpot(i); C[i].st = 'ball'; C[i].el = 0; C[i].mix = false; C[i].el2 = null; C[i].age = 1; C[i].multi = 1; C[i].pos.copy(sp); C[i].tgt.copy(sp); })(); 0`); }
        if (put && tt > 0.5) d.push(D(`(() => { const i = C.findIndex(c => c.st === 'ball'); if (i < 0) return null; hlVisOn(); const sp = palmSpot(i); hlVisOff(); const r = window.__hlRead(i); const cam = monCam(), pj = v => { const w = v.clone().applyMatrix4(space.matrixWorld).project(cam); return [(w.x + 1) / 2 * 640, (1 - w.y) / 2 * 480]; }; const a = pj(C[i].pos), b = pj(sp), bo = balls[i] && balls[i].isObject3D ? pj(balls[i].position) : a; return [Math.hypot(a[0] - b[0], a[1] - b[1]) / r.L, Math.hypot(bo[0] - b[0], bo[1] - b[1]) / r.L, Math.hypot(b[0] - r.c[0], b[1] - r.c[1]) / r.L]; })()`)); } });
      // 握劍
      T.reset(true); let held = false; const drift = [];
      T.run(t => [{ cx: 0.5 + 0.15 * Math.sin(2 * Math.PI * 1.2 * t), cy: 0.55 }], { lat: 0.066, dur: 3, each: (tt, det) => { if (!held && tt >= 0.2 && det) { held = true; D(`(() => { const i = lastHands.findIndex(h => h && h.visible), hs = G[i].scale || 1; F = i; S = 1 - i; kind = 'slide'; st = 'held'; reveal = 1; opacity = 1; flip = false; lockN = 0; doneFired = true; fitSword(G[i].pose ? G[i].pose.span : 0.08, hs); swordSc0 = sc; swordHs0 = G[i].scale || 1; sword.visible = true; followPose(heldPose(), true); })(); 0`); }
        if (held) { D(`if (F >= 0) G[F].notFistT = 0; 0`); if (tt > 0.5) sw.push(D(`(() => { if (F < 0 || st !== 'held') return null; const hp = heldPose(); if (!hp) return null; const e = sword.position.clone().sub(hp.pos).sub(HL.off[F]).length(), o = HL.off[F].length(); return [e, o, HL.swApp.clone().sub(HL.off[F]).length()]; })()`)); } } });
      // 手心法印（用手掌座標系 pf.o 定位的特效）：每格跟著畫出來的手
      T.reset(true); let sealOn = false; const seal = [];
      T.run(t => [{ cx: 0.5 + 0.12 * Math.sin(2 * Math.PI * 1.0 * t), cy: 0.55 }], { lat: 0.066, dur: 3, each: (tt, det) => { if (!sealOn && tt >= 0.2 && det) { sealOn = true; D(`(() => { const i = lastHands.findIndex(h => h && h.visible); palmSealSpawn(i, 1, 'cast', undefined, () => true); })(); 0`); }
        if (sealOn && tt > 0.6) seal.push(D(`(() => { const q = palmSeals[0]; if (!q) return null; const r = window.__hlRead(q.i); if (!r) return null; const cam = monCam(), w = q.h.obj.position.clone().applyMatrix4(space.matrixWorld).project(cam); return [(w.x + 1) / 2 * 640, (1 - w.y) / 2 * 480, r.c[0], r.c[1], r.L]; })()`)); } });
      D(`for (const q of palmSeals.splice(0)) { space.remove(q.h.obj); } 0`);
      return { d: d.filter(Boolean), sw: sw.filter(Boolean), seal: seal.filter(Boolean) }; });
    { const S = h.seal; let mv = 0; for (let j = 1; j < S.length; j++) if (Math.abs(S[j][0] - S[j - 1][0]) > 0.05) mv++; const dist = S.map(x => Math.hypot(x[0] - x[2], x[1] - x[3]) / x[4]), rel = S.map(x => x[0] - x[2]), relSd = Math.sqrt(mean(rel.map(v => (v - mean(rel)) ** 2)));
      ok('H 手心法印（用手掌座標系定位）：每格跟著畫出來的手動（每秒 ≥ 50 次）、相對掌心的位置穩定（左右晃動的標準差 ≤ 0.05 手長）', S.length > 100 && mv / S.length * 60 >= 50 && relSd / S[0][4] <= 0.05, { 格數: S.length, 每秒: r1(mv / Math.max(1, S.length) * 60), 離掌心_手長: [r2(Math.min(...dist)), r2(Math.max(...dist))], 相對位置標準差_手長: r2(relSd / (S[0] ? S[0][4] : 1)) }); }
    const dm = Math.max(...h.d.map(x => x[0])), dbo = Math.max(...h.d.map(x => x[1])), dpc = mean(h.d.map(x => x[2]));
    ok('H 手上的球離「畫出來的掌心」≤ 0.25 手長（快速來回揮）', h.d.length > 100 && dm <= 0.25 && dbo <= 0.25, { 格數: h.d.length, 最大_球狀態: r2(dm), 最大_球物件: r2(dbo), 平均: r2(mean(h.d.map(x => x[0]))) });
    ok('H 握劍：劍柄＝握點＋畫出來的手的位移（差 < 1e-6，沒有累積飄移）、位移真的有在變', h.sw.length > 100 && Math.max(...h.sw.map(x => x[0])) < 1e-6 && Math.max(...h.sw.map(x => x[1])) > 1e-4, { 格數: h.sw.length, 最大差: Math.max(...h.sw.map(x => x[0])), 最大位移: r2(Math.max(...h.sw.map(x => x[1])) * 1000) / 1000 }); res.data.anchor = { ballMax: r2(dm), ballObjMax: r2(dbo), n: h.d.length }; }

  // ===== I：兩隻手／多人共享 =====
  { const two = await pg.evaluate(() => { const T = window.__HLT; T.reset(true); const o = T.run(t => [{ cx: 0.3 + 0.08 * Math.sin(2 * Math.PI * 1.2 * t), cy: 0.5 }, { cx: 0.7, cy: 0.6 + 0.08 * Math.sin(2 * Math.PI * 1.0 * t), mir: true }], { lat: 0.066, dur: 3, slots: [0, 1] }); return o; });
    const R = two.filter(r => r.t > 0.6 && r.h[0] && r.h[1]), dur = R[R.length - 1].t - R[0].t;
    // 一隻手只有左右動、另一隻只有上下動：每一槽看 x、y 各自的活動範圍和每秒動幾次 → 各自只在自己的方向動、而且每格都動
    const per = [0, 1].map(i => [0, 1].map(ax => { let m = 0, lo = 1e9, hi = -1e9; for (let j = 0; j < R.length; j++) { const v = R[j].h[i].c[ax]; lo = Math.min(lo, v); hi = Math.max(hi, v); if (j && Math.abs(v - R[j - 1].h[i].c[ax]) > 0.05) m++; } return { hz: r1(m / dur), range: r1(hi - lo) }; }));
    const mvAx = per.map(q => (q[0].range > q[1].range ? 0 : 1));
    ok('I 兩隻手：兩隻都每格更新、各補各的（左右動的那隻沒有上下動、反之亦然）', R.length > 100 && mvAx[0] !== mvAx[1] && per.every((q, i) => q[mvAx[i]].hz >= 50 && q[mvAx[i]].range > 30 && q[1 - mvAx[i]].range < 1.5), { 槽0: per[0], 槽1: per[1] }); }
  { const sh = await pg.evaluate(() => { const T = window.__HLT, D = T.D; T.reset(true); window.__sim.share(true);
      const o = T.run(t => [0.15, 0.38, 0.62, 0.85].map((cx, j) => ({ cx: cx + 0.03 * Math.sin(2 * Math.PI * 1.0 * t + j), cy: 0.5, sc: 0.6, mir: j % 2 === 1 })), { lat: 0.066, dur: 2.5, slots: [0, 1, 2, 3, 4, 5] });
      const st = window.__sim.share(); window.__sim.share(false); return { o, nh: st.nh, on: st.on }; });
    const R = sh.o.filter(r => r.t > 1); const mv = [0, 1, 2, 3, 4, 5].map(i => { let m = 0, n = 0; for (let j = 1; j < R.length; j++) if (R[j].h[i] && R[j - 1].h[i]) { n++; if (Math.abs(R[j].h[i].c[0] - R[j - 1].h[i].c[0]) > 0.02) m++; } return n ? Math.round(m / n * 60) : null; }).filter(x => x != null);
    ok('I 多人共享（4 隻手）：每隻手都每格更新', mv.length === 4 && mv.every(x => x >= 50), { 每秒: mv, nh: sh.nh }); }

  // ===== J：森林（3D 手、手指關節範圍）=====
  { await pg.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); __sim.vrView(0, 0, 0, -0.05); }); await pg.waitForTimeout(2500);
    await pg.evaluate(() => __sim.dbg(`MON.queue = []; MON.breakT = 1e9; if (typeof monClear === 'function') monClear(); 0`));
    const vr = await pg.evaluate(() => { const T = window.__HLT, D = T.D; T.reset(true); const lim = [], root = []; let prevW = null, mv = 0, n = 0;
      T.run(t => [{ cx: 0.5 + 0.12 * Math.sin(2 * Math.PI * 1.2 * t), cy: 0.55, bent: true, rz: 0.4 * Math.sin(2 * Math.PI * 0.9 * t) }], { lat: 0.066, dur: 3, each: (tt, det) => { if (tt < 0.8) return;
        const q = D(`(() => { const i = HL.out.findIndex(h => h && h.visible); if (i < 0) return null; const a = longHand(HL.out[i], i), n1 = VRL.n, o = {}; for (const n of JOINTS) { const p = a.get(n); if (p) o[n] = p.clone(); } vrlLimit(o, i); const H = VRH.pool[i]; return { n1, again: VRL.max, ok: !!(H && H.ok && H.root.visible), w: H && H.ok ? H.root.position.toArray() : null, hl: !!HL.out[i].hl }; })()`);
        if (!q) return; lim.push([q.n1, q.again]); if (q.w) { n++; if (prevW && Math.hypot(q.w[0] - prevW[0], q.w[1] - prevW[1]) > 1e-5) mv++; prevW = q.w; } root.push(q.ok); } });
      return { lim, mv, n, okN: root.filter(Boolean).length, st: window.__sim.hl().st }; });
    await pg.evaluate(() => { __sim.vr(false); __sim.monster(true); });
    ok('J 森林：3D 手模型每格更新（手腕位置每秒動 ≥ 50 次）', vr.n > 100 && vr.mv / vr.n * 60 >= 50, { 格數: vr.n, 每秒: r1(vr.mv / vr.n * 60), 模型有畫: vr.okN });
    ok('J 森林：反折的手指補間之後有被夾（vrlLimit 有修）、再夾一次不用再修（< 0.5°）＝畫出來的手在範圍內', vr.lim.length > 100 && vr.lim.every(x => x[0] > 0) && Math.max(...vr.lim.map(x => x[1])) < 0.5, { 每格夾幾節: [Math.min(...vr.lim.map(x => x[0])), Math.max(...vr.lim.map(x => x[0]))], 再夾最大度: r2(Math.max(...vr.lim.map(x => x[1]))) }); res.data.vr = { hz: r1(vr.mv / vr.n * 60), n: vr.n }; }

  // ===== L：每格多花的時間（相對值；同一頁、同一段輸入，補間關／開各跑 3 次取中位）=====
  for (const mode of ['cam', 'forest']) {
    if (mode === 'forest') { await pg.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); __sim.vrView(0, 0, 0, -0.05); }); await pg.waitForTimeout(800); }
    const cost = await pg.evaluate(() => { const T = window.__HLT, D = T.D, one = (on) => { T.reset(on); D(`window.__hlC = { show: 0, n: 0 }; if (!window.__hlShow0) { window.__hlShow0 = hlShow; hlShow = function (t) { const a = performance.now(); window.__hlShow0(t); window.__hlC.show += performance.now() - a; window.__hlC.n++; }; } 0`);
        const t0 = performance.now(); let nf = 0; T.run(t => [{ cx: 0.5 + 0.12 * Math.sin(2 * Math.PI * 1.2 * t), cy: 0.55 }, { cx: 0.25, cy: 0.5 + 0.08 * Math.sin(2 * Math.PI * 1.0 * t), mir: true }], { lat: 0.066, dur: 4, warm: 0.5, each: () => { nf++; } }); const tot = performance.now() - t0, c = D('window.__hlC'); return { perFrame: tot / nf, show: c.n ? c.show / c.n : 0, nf }; };
      const offs = [], ons = []; for (let i = 0; i < 3; i++) { offs.push(one(false)); ons.push(one(true)); } return { offs, ons }; });
    const mo = med(cost.offs.map(x => x.perFrame)), mn = med(cost.ons.map(x => x.perFrame)), sh = med(cost.ons.map(x => x.show));
    res.data['cost_' + mode] = { offMsPerFrame: r2(mo), onMsPerFrame: r2(mn), extra: r2(mn - mo), hlShowMs: Math.round(sh * 1000) / 1000 };
    ok(`L 每格多花的主執行緒時間（${mode === 'cam' ? '鏡頭模式' : '森林'}，兩隻手都在動；軟體算繪的機器，看相對值）：hlShow 每格 < 1.5 毫秒`, sh < 1.5, res.data['cost_' + mode]);
    if (mode === 'forest') await pg.evaluate(() => { __sim.vr(false); __sim.monster(true); });
  }
  ok('console 錯誤 0（補間開）', errs.length === 0, errs.slice(0, 5));
  await pg.close();

  // ===== K：?handlerp=0 =====
  { const { pg: p0, errs: e0 } = await open('&handlerp=0');
    await p0.evaluate(() => { __sim.phoneLike(true); __sim.monster(true); __sim.dbg(`MON.queue = []; MON.breakT = 1e9; if (typeof monClear === 'function') monClear(); 0`); });
    const k = await p0.evaluate(() => { const T = window.__HLT, D = T.D; D(`clearFire(); clearLfx(); resetState(); 0`); const o = T.run(t => [{ cx: 0.3 + 0.25 * Math.min(t, 1.6), cy: 0.55 }], { lat: 0.066, dur: 1.6 }); const R = o.filter(r => r.t > 0.5 && r.t < 1.5 && r.h[0]); let mv = 0, det = 0; for (let i = 1; i < R.length; i++) { if (Math.abs(R[i].h[0].c[0] - R[i - 1].h[0].c[0]) > 0.05) mv++; if (R[i].det) det++; }
      return { hl: window.__sim.hl(), mv, det, dots: D('dots[0].visible || dots[1].visible'), outNull: D('HL.out.every(x => x == null)') }; });
    ok('K ?handlerp=0：補間關掉（HL.on＝false、更新次數 0、畫出來的手只在辨識那一格動）', k.hl.on === false && k.hl.st.upd === 0 && k.mv > 5 && k.mv <= k.det + 1 && k.outNull, { on: k.hl.on, st: k.hl.st, 動幾次: k.mv, 辨識幾次: k.det, dots: k.dots, outNull: k.outNull });
    ok('K console 錯誤 0（補間關）', e0.length === 0, e0.slice(0, 5)); await p0.close(); }

  console.log(`\n結果：${res.ok.length} 過、${res.bad.length} 不過`); if (res.bad.length) console.log('不過的：\n  ' + res.bad.join('\n  '));
  if (OUT) fs.writeFileSync(OUT, JSON.stringify(res, null, 1));
  await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
