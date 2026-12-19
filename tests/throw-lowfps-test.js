// V0.3.39（使用者：效能差時誤丟）丟球判斷在「辨識慢／畫面慢／辨識抖」時的誤丟率、漏丟率
// 用法：node tests/throw-lowfps-test.js [port] [輸出 JSON（選填）] [網址參數（選填，例如 &throwfix=0 對照舊判斷）]　（DGX Docker 裡跑；筆電不要跑瀏覽器）
//   環境變數 QUICK=1：少跑一點（每組 1 個種子、少幾個方向），調參數用；SEEDS＝有抖動時每組幾個種子；DBG＝開始前在遊戲裡執行的一段程式（調參數）
// 做法：?sim 測試模式、不開鏡頭、不跑 MediaPipe（同 tests/hand-lerp-test.js）。程式產生 21 點的手（MediaPipe 格式），手的真正位置是公式算的。
//   虛擬時鐘：畫面每秒 FPS 格（60／30／15）；鏡頭每秒 30 張；一次辨識要 1/HZ 秒（30／15／10／6／4 次／秒），做完才送下一張（跟手機一樣排隊）。
//   有新結果的那一格餵 __sim.hlFrame(結果)（判定：tickState／tickFire，dt＝真的間隔，最多 0.1 秒＝主迴圈同一套），其他格 hlFrame(null)（補間、畫）。
//   掌心抖動 J（0／1／2／4 公分）：每一筆辨識結果整隻手隨機偏移（高斯，平面上的均方根＝J）＋每個點各自 0.3J 的小雜訊。
//   單位：「公分／m/s」都是遊戲的手大小換算（掌心位移 ÷ hs，跟 TETHER_R＝0.109 同一個尺度），開頭先校正。
// 情境：
//   不該丟：靜止 3 秒；慢慢挪手 0.1／0.15／0.2 m/s 連續走 2.4 秒（往右、往左上）；比手勢＋換手勢（張開→握拳 0.33 秒→張開、張開→比一 0.6 秒→張開，手腕順便轉 15°）；
//           掉手重現（消失 0.2／0.4／0.55 秒再出現；手停著、或消失期間慢慢飄 0.15 m/s；出現的位置另外偏 2 公分＝重新抓到手時的偏差）
//   該丟：正常大揮 1.2 m/s 走 30 公分；慢揮 0.3 m/s 走 20 公分；中速 0.6 m/s 走 20 公分；方向 右／左／上／右下
//   該丟的成功＝揮動開始後到揮完 0.6 秒內丟出、方向跟揮的方向夾角 < 60°（V0.3.40 起：揮之前先停 SW_T0＝1.5 秒，V0.3.39 的數字是 0.3 秒）
const path = require('path'), http = require('http'), fs = require('fs');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const root = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8871), OUT = process.argv[3] || '', QS = process.argv[4] || '', QUICK = process.env.QUICK === '1';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm', '.bin': 'application/octet-stream', '.ktx2': 'image/ktx2', '.mp3': 'audio/mpeg' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);

// ---- 頁面裡跑 ----
const PAGE = () => {
  const D = s => window.__sim.dbg(s), ASP = 640 / 480;
  // 張開的手（同 tests/hand-lerp-test.js）
  const OPEN = [[0, 0, 0], [0.025, 0.02, -0.005], [0.045, 0.045, -0.01], [0.06, 0.07, -0.015], [0.07, 0.09, -0.02], [0.025, 0.09, 0], [0.03, 0.13, -0.005], [0.033, 0.155, -0.008], [0.035, 0.175, -0.01],
    [0.003, 0.095, 0], [0.003, 0.14, -0.005], [0.003, 0.168, -0.008], [0.003, 0.19, -0.01], [-0.017, 0.09, 0], [-0.02, 0.13, -0.005], [-0.022, 0.155, -0.008], [-0.024, 0.175, -0.01], [-0.035, 0.08, 0], [-0.042, 0.11, -0.005], [-0.046, 0.128, -0.008], [-0.05, 0.145, -0.01]];
  const PC = [0.003, 0.07, 0];
  // 握拳：四指從指根往掌心捲（第二節朝鏡頭、指尖回到掌心前面），拇指壓在前面
  const curl = (T, f) => { const o = T.map(p => p.slice()), m = T[f]; o[f + 1] = [m[0], m[1] + 0.012, m[2] - 0.03]; o[f + 2] = [m[0], m[1] - 0.012, m[2] - 0.04]; o[f + 3] = [m[0], m[1] - 0.03, m[2] - 0.025]; return o; };
  let FIST = OPEN; for (const f of [5, 9, 13, 17]) FIST = curl(FIST, f); FIST = FIST.map((p, j) => (j === 3 ? [0.04, 0.06, -0.04] : j === 4 ? [0.015, 0.075, -0.045] : p));
  let POINT = OPEN; for (const f of [9, 13, 17]) POINT = curl(POINT, f); POINT = POINT.map((p, j) => (j === 3 ? [0.035, 0.06, -0.04] : j === 4 ? [0.01, 0.08, -0.045] : p));
  const SH = { open: OPEN, fist: FIST, point: POINT };
  let seed = 1; const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; }, gauss = () => { let u = 0; for (let i = 0; i < 6; i++) u += rnd(); return (u - 3) / 0.7071; };
  function pts(h) { const T = SH[h.sh || 'open'], rz = h.rz || 0, cz = Math.cos(rz), sz = Math.sin(rz);
    return T.map(([x0, y0, z]) => { let x = x0 - PC[0], y = y0 - PC[1]; [x, y] = [x * cz - y * sz, x * sz + y * cz]; return [x, y, z]; }); }
  const S = 0.3 / 0.19;
  // J：整隻手偏移（遊戲公尺 → 畫面座標要再乘 cal）；h.cx、h.cy 已經是畫面座標
  function mpResult(hands, J, cal) { const r = { landmarks: [], worldLandmarks: [], handedness: [] };
    for (const h of hands) { const P = pts(h), ox = J ? gauss() * J / Math.SQRT2 / cal.kx : 0, oy = J ? gauss() * J / Math.SQRT2 / cal.ky : 0, n = () => (J ? gauss() * 0.3 * J / Math.SQRT2 / cal.ky : 0);
      r.landmarks.push(P.map(([x, y, z]) => ({ x: h.cx + ox + x * S / ASP + n(), y: h.cy + oy - y * S + n(), z: z * S }))); r.worldLandmarks.push(P.map(([x, y, z]) => ({ x, y: -y, z }))); r.handedness.push([{ categoryName: 'Right', score: 0.98 }]); }
    return r; }
  D(`window.__tl = () => { const i = lastHands.findIndex(x => vis(x)); const c = i >= 0 ? C[i] : null, p = i >= 0 ? palmSpot(i) : null;
      return { i, st: c ? c.st : '-', hs: i >= 0 ? (G[i].scale || 1) * (G[i].vs || 1) : 0, p: p ? [p.x, p.y] : null, tU: c ? c.tU || 0 : 0, ps: i >= 0 ? G[i].ps : '-',
        thr: fireLog.filter(x => x === 'throw' || x === 'grow-throw').length, jr: c ? c.tJr || 0 : 0, tr: c && c.tR ? c.tR / ((G[i].scale || 1) * (G[i].vs || 1)) : 0, boom: fireLog.filter(x => String(x).startsWith('boom')).length, lt: lastThrow && lastThrow.dir }; };
    window.__tlBall = () => { for (let i = 0; i < MAXH; i++) if (vis(lastHands[i])) { const c = C[i], p = palmSpot(i); c.st = 'ball'; c.el = 0; c.age = 1; c.lostT = 0; c.hist.length = 0; c.anc = null; c.multi = 1; c.mix = 0; c.zh = []; c.fistHold = 0; if (p) { c.pos.copy(p); c.tgt.copy(p); } } }; 0`);
  const post = () => D(`space.scale.setScalar(1 / (k || 1)); 0`);
  const reset = () => { D(`clearFire(); clearLfx(); resetState(); SHARE.on && shareSet(false); k = 0.45; space.scale.setScalar(1 / k); for (const f of filt) f.clear(); HBASE.length = 0; lastRaw.fill(null); gateN.fill(0); handAge.length = 0; handGone.length = 0; 0`); window.__sim.resetSlots(); window.__sim.fireReset(); window.__sim.hl({ reset: true }); };
  // 跑一段：traj(t) → 手的真值 {cx, cy, sh, rz}（遊戲公尺，相對起點）或 null＝畫面上沒有手；fps、hz、J；先在起點停 warm 秒（等防誤判 0.5 秒、平滑穩定）→ 放球 → 跑 dur 秒
  //   回傳：第一次丟出的時間、方向、球的最後狀態、最大出框比
  function run(traj, { fps = 60, hz = 30, J = 0, dur = 3, sd = 1, cal, x0 = 0.5, y0 = 0.55, trace = false }) {
    reset(); seed = sd * 7919 + 13; const F = 1 / fps, CAM = 1 / 30, lat = 1 / hz;
    const warm = 0.8 + 6 / hz;   // 至少 6 筆辨識結果（防誤判 0.5 秒＋平滑）
    let fly = null, lastCap = -1, ballOn = false, thrAt = -1, dir = null, mxU = 0, nDet = 0, jr = 0, tR = 0; const tr = [];
    const toScr = q => (q ? [{ cx: x0 + q.x / cal.kx, cy: y0 + q.y / cal.ky, sh: q.sh, rz: q.rz }] : []);
    for (let n = 0; n < Math.round((dur + warm) / F); n++) { const t = (n + 1) * F, tt = t - warm;
      if (!ballOn && tt >= 0) { window.__tlBall(); window.__sim.fireReset(); ballOn = true; }
      let r = null;
      if (fly && fly.arr <= t + 1e-9) { r = fly.r; r.capT = fly.cap; fly = null; }
      if (!fly) { const cap = Math.floor(t / CAM + 1e-9) * CAM; if (cap > lastCap + 1e-9) { lastCap = cap; fly = { cap, arr: t + lat - 1e-6, r: mpResult(toScr(traj(Math.max(0, cap - warm))), J, cal) }; } }
      window.__sim.hlFrame(r, ASP, F, true); post(); if (r) nDet++;
      if (ballOn && r) { const s = window.__tl(); if (trace) { const q = traj(Math.max(0, r.capT - warm)); tr.push([+tt.toFixed(3), q && +q.x.toFixed(3), q && +q.y.toFixed(3), s.p && +(s.p[0] / s.hs).toFixed(3), s.p && +(s.p[1] / s.hs).toFixed(3), +s.tU.toFixed(2), s.st, D(`(() => { const i = lastHands.findIndex(x => vis(x)); return i >= 0 && lastHands[i].gated ? 1 : 0; })()`)]); } if (s.st === 'ball') { mxU = Math.max(mxU, s.tU); jr = s.jr; tR = s.tr; } if (thrAt < 0 && s.thr > 0) { thrAt = tt; dir = s.lt; } }
    }
    const s = window.__tl();
    return { thrAt, dir, mxU: Math.round(mxU * 100) / 100, jr: +(jr * 1000).toFixed(1), tR: +(tR * 1000).toFixed(0), st: s.st, boom: s.boom, nDet, tr: trace ? tr : undefined };
  }
  // 校正：畫面座標 → 遊戲公尺（掌心位移 ÷ hs）
  function calib() { const at = (cx, cy) => { reset(); const F = 1 / 30; let o; for (let n = 0; n < 40; n++) { window.__sim.hlFrame(mpResult([{ cx, cy }], 0, { kx: 1, ky: 1 }), ASP, F, true); post(); } o = window.__tl(); return o; };
    const a = at(0.45, 0.5), b = at(0.55, 0.6); return { kx: (b.p[0] - a.p[0]) / a.hs / 0.1, ky: (b.p[1] - a.p[1]) / a.hs / 0.1, hs: a.hs }; }
  window.__TL = { run, calib, D };
};

(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const pg = await b.newPage({ viewport: { width: 640, height: 480 } }), errs = [];
  pg.on('pageerror', e => errs.push(e.message.slice(0, 300)));
  await pg.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=low&easy=0${QS}`, { waitUntil: 'load', timeout: 180000 });
  await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean)'), null, { timeout: 300000, polling: 500 });
  await pg.evaluate(PAGE);
  await pg.evaluate(() => { __sim.phoneLike(true); __sim.monster(true); __sim.dbg(`MON.queue = []; MON.breakT = 1e9; if (typeof monClear === 'function') monClear(); 0`); });
  if (process.env.DBG) console.log('DBG', process.env.DBG, '→', await pg.evaluate(src => __sim.dbg(src), process.env.DBG));   // 調參數用（例如 TETHER_LAGK = 0.25）
  const cal = await pg.evaluate(() => window.__TL.calib());
  console.log('校正（畫面座標 1 ＝ 遊戲公尺）', JSON.stringify(cal));

  // 情境（遊戲公尺；y 往上為正——畫面座標 y 往下，cal.ky 是負的就自動反過來）
  const S = [];
  const lin = (vx, vy, v, L, t0 = 0.3) => `t => { const T = ${L / v}, u = Math.max(0, Math.min(t - ${t0}, T)) * ${v} - ${L / 2}; return { x: ${vx} * u, y: ${vy} * u }; }`;   // 以畫面中間為中點，從 −L/2 走到 +L/2
  const SW_T0 = +(process.env.SW_T0 || 1.5);   // V0.3.40：揮之前先拿著球停 1.5 秒（玩的時候通常會停一下；抖動估計要約 1 秒才穩，以前 0.3 秒）
  const D2 = [[1, 0, '右'], [-1, 0, '左'], [0, 1, '上'], [0.707, -0.707, '右下']], DIRS = QUICK ? [D2[0], D2[2]] : D2;
  S.push({ id: 'still', kind: 'no', name: '靜止', src: `t => ({ x: 0, y: 0 })`, dur: 3 });
  for (const v of [0.1, 0.15, 0.2]) for (const [vx, vy, nm] of [[1, 0, '右'], [-0.707, 0.707, '左上']]) S.push({ id: `slow${v}-${nm}`, kind: 'no', name: `慢慢挪手 ${v} m/s`, src: lin(vx, vy, v, v * 2.4, 0.3), dur: 2.9 });   // 連續挪 2.4 秒
  S.push({ id: 'gest', kind: 'no', name: '換手勢', dur: 3.2, src: `t => { const g = (a, b) => t >= a && t < b; const sh = g(0.3, 0.63) || g(1.8, 2.13) ? 'fist' : g(1.0, 1.6) || g(2.5, 3.1) ? 'point' : 'open', rz = sh === 'open' ? 0 : 0.26; return { x: 0, y: 0, sh, rz }; }` });
  for (const gone of QUICK ? [0.4] : [0.2, 0.4, 0.55]) for (const drift of [0, 0.15]) S.push({ id: `drop${gone}-${drift}`, kind: 'no', name: `掉手 ${gone}s${drift ? '＋飄' : ''}`, dur: 2.2,
    src: `t => { if (t >= 0.5 && t < ${0.5 + gone}) return null; const u = Math.max(0, Math.min(t, ${0.5 + gone}) - 0.5) * ${drift}; return t >= ${0.5 + gone} ? { x: u + 0.014, y: 0.014 } : { x: 0, y: 0 }; }` });
  for (const [v, L, nm] of [[1.2, 0.3, '大揮'], [0.6, 0.2, '中速'], [0.3, 0.2, '慢揮']]) for (const [vx, vy, dn] of DIRS) S.push({ id: `sw${v}-${dn}`, kind: 'yes', name: nm, v, L, dir: [vx, vy], t0: SW_T0, src: lin(vx, vy, v, L, SW_T0), dur: SW_T0 + L / v + 0.8, end: SW_T0 + L / v + 0.6 });

  if (process.env.TRACE) {   // 單一情境逐筆印出：TRACE=情境id:hz:fps:J(公尺):種子（例如 sw0.6-右:6:60:0.04:2）；每筆＝[時間, 真值 x, y, 遊戲掌心 x, y（÷hs）, 出框比, 球狀態, 這一筆被防誤判擋住]
    const [id, hz, fps, J, sd] = process.env.TRACE.split(':'), sc = S.find(x => x.id === id);
    const r = await pg.evaluate(({ sc, hz, fps, J, sd, cal }) => window.__TL.run(eval('(' + sc.src + ')'), { fps, hz, J, dur: sc.dur, sd, cal, trace: true }), { sc, hz: +hz, fps: +fps, J: +J, sd: +sd, cal });
    console.log(JSON.stringify({ thrAt: r.thrAt, dir: r.dir, mxU: r.mxU })); for (const x of r.tr) console.log(JSON.stringify(x)); await b.close(); srv.close(); return; }
  const HZ = [30, 15, 10, 6, 4], FPS = [60, 30, 15], JS = [0, 0.01, 0.02, 0.04];
  const rows = [], t0 = Date.now();
  for (const hz of HZ) for (const fps of FPS) for (const J of JS) {
    const seeds = J === 0 ? [1] : Array.from({ length: +(process.env.SEEDS || (QUICK ? 1 : 3)) }, (_, i) => i + 1);
    const out = await pg.evaluate(({ S, hz, fps, J, seeds, cal }) => { const R = [];
      for (const sc of S) for (const sd of seeds) { const r = window.__TL.run(eval('(' + sc.src + ')'), { fps, hz, J, dur: sc.dur, sd, cal }); R.push({ id: sc.id, sd, ...r }); }
      return R; }, { S, hz, fps, J, seeds, cal });
    for (const r of out) { const sc = S.find(x => x.id === r.id); let ok;
      if (sc.kind === 'no') ok = r.thrAt < 0;
      else { const gy = cal.ky < 0 ? -1 : 1; ok = r.thrAt >= sc.t0 && r.thrAt <= sc.end && !!r.dir && (r.dir[0] * sc.dir[0] + r.dir[1] * sc.dir[1]) / Math.hypot(r.dir[0], r.dir[1]) > 0.5; }
      rows.push({ hz, fps, J, id: r.id, kind: sc.kind, name: sc.name, sd: r.sd, ok, thrAt: r.thrAt, mxU: r.mxU, jr: r.jr, tR: r.tR, st: r.st }); }
    const sub = rows.filter(x => x.hz === hz && x.fps === fps && x.J === J), no = sub.filter(x => x.kind === 'no'), yes = sub.filter(x => x.kind === 'yes');
    console.log(`HZ ${hz} FPS ${fps} J ${J * 100}cm：誤丟 ${no.filter(x => !x.ok).length}/${no.length}（${no.filter(x => !x.ok).map(x => x.id).join(',')}）　漏丟 ${yes.filter(x => !x.ok).length}/${yes.length}（${yes.filter(x => !x.ok).map(x => x.id).join(',')}）　${((Date.now() - t0) / 1000).toFixed(0)}s`);
  }
  // 總表
  const pct = (a, n) => (n ? Math.round(a / n * 1000) / 10 : null);
  const tab = { byHz: {}, byHzJ: {}, byHzFps: {}, byScene: {} };
  for (const hz of HZ) { const s = rows.filter(x => x.hz === hz), no = s.filter(x => x.kind === 'no'), yes = s.filter(x => x.kind === 'yes');
    tab.byHz[hz] = { mis: pct(no.filter(x => !x.ok).length, no.length), miss: pct(yes.filter(x => !x.ok).length, yes.length), missSlow: pct(yes.filter(x => !x.ok && x.name === '慢揮').length, yes.filter(x => x.name === '慢揮').length) };
    for (const J of JS) { const s2 = s.filter(x => x.J === J), n2 = s2.filter(x => x.kind === 'no'), y2 = s2.filter(x => x.kind === 'yes'); tab.byHzJ[hz + '/' + J * 100] = { mis: pct(n2.filter(x => !x.ok).length, n2.length), miss: pct(y2.filter(x => !x.ok).length, y2.length) }; }
    for (const fps of FPS) { const s2 = s.filter(x => x.fps === fps), n2 = s2.filter(x => x.kind === 'no'), y2 = s2.filter(x => x.kind === 'yes'); tab.byHzFps[hz + '/' + fps] = { mis: pct(n2.filter(x => !x.ok).length, n2.length), miss: pct(y2.filter(x => !x.ok).length, y2.length) }; }
    for (const g of [...new Set(S.map(x => x.name))]) { const s2 = s.filter(x => x.name === g); (tab.byScene[g] = tab.byScene[g] || {})[hz] = pct(s2.filter(x => !x.ok).length, s2.length); } }
  console.log('\n== 各辨識頻率（誤丟％／漏丟％／慢揮漏丟％）');
  for (const hz of HZ) console.log(`  ${hz} Hz：誤丟 ${tab.byHz[hz].mis}%　漏丟 ${tab.byHz[hz].miss}%　慢揮漏丟 ${tab.byHz[hz].missSlow}%`);
  console.log('== 頻率 × 抖動（誤丟％／漏丟％）'); for (const hz of HZ) console.log(`  ${hz} Hz：` + JS.map(J => `${J * 100}cm ${tab.byHzJ[hz + '/' + J * 100].mis}/${tab.byHzJ[hz + '/' + J * 100].miss}`).join('　'));
  console.log('== 頻率 × 畫面 FPS（誤丟％／漏丟％）'); for (const hz of HZ) console.log(`  ${hz} Hz：` + FPS.map(f => `${f}fps ${tab.byHzFps[hz + '/' + f].mis}/${tab.byHzFps[hz + '/' + f].miss}`).join('　'));
  console.log('== 情境 × 頻率（失敗％：不該丟＝誤丟、該丟＝漏丟）'); for (const g in tab.byScene) console.log(`  ${g}：` + HZ.map(h => `${h}Hz ${tab.byScene[g][h]}`).join('　'));
  // V0.3.40：量到的掌心抖動（jr，毫米，最後一筆）、框半徑（毫米）：靜止＋慢慢挪手的平均
  console.log('== 量到的抖動 jr／框半徑 tR（毫米，靜止＋慢慢挪手）'); for (const hz of HZ) console.log(`  ${hz} Hz：` + JS.map(J => { const s2 = rows.filter(x => x.hz === hz && x.J === J && (x.id === 'still' || x.id.startsWith('slow'))); const m = k => (s2.length ? (s2.reduce((a, x) => a + x[k], 0) / s2.length).toFixed(1) : '-'); return `${J * 100}cm ${m('jr')}/${m('tR')}`; }).join('　'));
  console.log('errors:', errs.length, errs.slice(0, 3));
  if (OUT) fs.writeFileSync(OUT, JSON.stringify({ qs: QS, cal, tab, rows }, null, 0));
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
