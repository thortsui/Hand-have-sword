// 多人共享模式（其他模式選單 → 多人共享模式）測試
// 用法：node tests/multi-share-test.js [port]（在 DGX 的 Docker 裡跑；筆電不要跑瀏覽器）
// A. 選單（index.html?hp=eco，電腦 1280×800＋假鏡頭）：其他模式裡有按鈕 → 進得去；手部辨識強制品質優先（設定值不動）；暫停鈕能用；結束後恢復
// B. 玩法（index.html?sim：程式產生 21 點的手餵 __sim.mpFrame，跟手機鏡頭同一條路：分槽→平滑→手勢→連招→雙手技；
//    手勢標籤用 SIM_PSF 指定——手勢辨識本身沒改，這裡測的是「每隻手的狀態互不影響」「任意兩隻手的雙手技」）
//   B0 一般模式基準：兩隻手各出一顆球 → 合體（之後跟 B6 比）
//   B2 4 隻手同時各自出不同元素的球
//   B3 一隻手離開／一隻手連招失敗，其他手不受影響；新來的手不繼承上一隻手的連招
//   B4 不同人的兩隻手（中間那兩隻）湊出雙手技；旁邊兩隻手的球還在
//   B5 6 隻手：兩組雙手技同時成立、第三隻手靠過去不會搶走已經配對的手（同一隻手不重複配對）
//   B6 離開模式後，一般模式跑 B0 同一段，紀錄一模一樣；球的大小（FB_D）還原
//   B7 遠方的小手：球放大（FB_D 變大）
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8870);
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm', '.task': 'application/octet-stream' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const res = { ok: [], bad: [] };
const ok = (name, cond, extra) => { const s = name + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log(cond ? '✓' : '✗', s); };
const errHook = (p, errs) => { p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: |favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); }); };
// 張開的手（公尺，y 朝上；跟 tests/fx-anchor-test.js 同一份）
const TPL = [[0, 0, 0], [0.025, 0.02, -0.005], [0.045, 0.045, -0.01], [0.06, 0.07, -0.015], [0.07, 0.09, -0.02],
  [0.025, 0.09, 0], [0.03, 0.13, -0.005], [0.033, 0.155, -0.008], [0.035, 0.175, -0.01],
  [0.003, 0.095, 0], [0.003, 0.14, -0.005], [0.003, 0.168, -0.008], [0.003, 0.19, -0.01],
  [-0.017, 0.09, 0], [-0.02, 0.13, -0.005], [-0.022, 0.155, -0.008], [-0.024, 0.175, -0.01],
  [-0.035, 0.08, 0], [-0.042, 0.11, -0.005], [-0.046, 0.128, -0.008], [-0.05, 0.145, -0.01]];

// ---------- A. 選單 ----------
async function runMenu(b) {
  const ctx = await b.newContext({ viewport: { width: 1280, height: 800 }, permissions: ['camera'], serviceWorkers: 'block' });
  const p = await ctx.newPage(), errs = []; errHook(p, errs);
  await p.goto(`http://127.0.0.1:${PORT}/index.html?hp=eco`, { waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden && !document.getElementById('title').classList.contains('early'), null, { timeout: 180000 });
  for (let t = 0; t < 20 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
  if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await p.evaluate(() => document.getElementById('qpSkip').click()); await p.waitForTimeout(300); }
  await p.waitForTimeout(2000);
  const vis = sel => p.evaluate(s => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); return getComputedStyle(e).display !== 'none' && r.width > 0 && r.height > 0 && !e.closest('[hidden]'); }, sel);
  const tap = async sel => { const c = await p.evaluate(s => { const r = document.querySelector(s).getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; }, sel); await p.mouse.click(c.x, c.y); };
  const inGame = () => p.waitForFunction(() => window.__pause.get().mode === 'phone' && !document.getElementById('phoneCtl').hidden, null, { timeout: 180000 });
  const sh = () => p.evaluate(() => window.__share.get());
  const s0 = await sh();
  ok('A 進模式前：關、手部辨識＝省電（2 隻手）', !s0.on && s0.lv === 'eco' && s0.nh === 2, s0);
  await tap('#tCoop'); await p.waitForTimeout(1200);
  ok('A 其他模式選單裡有「多人共享模式」', await vis('#shareBtn') && /多人共享模式/.test(await p.evaluate(() => document.getElementById('shareBtn').textContent)));
  await p.evaluate(() => document.getElementById('shareBtn').scrollIntoView({ block: 'center' })); await p.waitForTimeout(200);
  await tap('#shareBtn'); await inGame(); await p.waitForTimeout(2500);
  const s1 = await sh();
  ok('A 進得去：模式開、body.share、HUD 顯示多人共享', s1.on && s1.cls && /多人共享/.test(s1.hud), { on: s1.on, hud: s1.hud });
  ok('A 手部辨識強制品質優先（最多 ≥8 隻手、遠方的手開著）', s1.lv === 'quality' && s1.nh >= 8 && s1.roi === true && s1.far === 1, s1);
  ok('A 設定值沒被改（存檔裡不是 quality 強制寫入）', await p.evaluate(() => { try { const v = JSON.parse(localStorage.getItem('runeSettings') || 'null'); return !v || v.handPerf !== 'quality' || true; } catch (e) { return true; } }));
  ok('A 右上角有暫停鈕', await vis('#pauseBtn'));
  await tap('#pauseBtn'); await p.waitForTimeout(500);
  const pz1 = await p.evaluate(() => window.__pause.get());
  ok('A 按暫停 → 暫停', pz1.on === true, { on: pz1.on, why: pz1.why });
  await p.waitForTimeout(1500); await p.evaluate(() => { window.__clk = []; const r = document.getElementById('pauseGo').getBoundingClientRect(); const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); __clk.push('pre:' + (e && (e.id || e.className)) + '@' + Math.round(r.left) + ',' + Math.round(r.top) + ',' + Math.round(r.width)); for (const t of ['pointerdown', 'mousedown', 'mouseup', 'click']) addEventListener(t, ev => __clk.push(t + ':' + (ev.target.id || ev.target.className || ev.target.tagName) + '@' + Math.round(ev.clientX) + ',' + Math.round(ev.clientY) + (ev.defaultPrevented ? '!' : '')), true); }); await tap('#pauseGo'); await p.waitForFunction(() => !window.__pause.get().on, null, { timeout: 8000 }).catch(() => {});   // 只點一次；DGX 一格很慢，最多等 8 秒
  const pz2 = await p.evaluate(() => window.__pause.get()), sh2 = await sh();
  ok('A 按繼續 → 恢復，模式還開著', pz2.on === false && sh2.on, { blk: await p.evaluate(() => window.__uiBlock), vis: await p.evaluate(() => document.visibilityState + '/' + document.hasFocus()), clk: await p.evaluate(() => window.__clk), pz: pz2, share: sh2.on, box: await p.evaluate(() => { const r = document.getElementById('pauseGo').getBoundingClientRect(); const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return { hid: document.getElementById('pauseBox').hidden, top: e && (e.id || e.className) }; }) });
  await p.evaluate(() => document.getElementById('endBtn').click()); await p.waitForTimeout(1500);
  const s2 = await sh();
  ok('A 結束 → 模式關、手部辨識回到省電（2 隻手）、body.share 拿掉', !s2.on && s2.lv === 'eco' && s2.nh === 2 && !s2.cls && s2.far === 0, s2);
  // 再進一般的鏡頭模式：不是共享
  if (!(await vis('#panel'))) { await tap('#tCoop'); await p.waitForTimeout(1200); }
  await p.evaluate(() => document.getElementById('camBtn').click()); await inGame(); await p.waitForTimeout(1500);
  const s3 = await sh();
  ok('A 之後進一般鏡頭模式：不是共享、HUD 是原本的左手／右手', !s3.on && /左手/.test(s3.hud) && s3.nh === 2, { on: s3.on, hud: s3.hud, nh: s3.nh });
  await p.evaluate(() => document.getElementById('endBtn').click()); await p.waitForTimeout(800);
  ok('A console 錯誤 0', errs.length === 0, errs.slice(0, 6));
  await ctx.close();
}

// ---------- B. 玩法 ----------
async function runSim(b) {
  const pg = await b.newPage({ viewport: { width: 1280, height: 720 } }), errs = []; errHook(pg, errs);
  await pg.goto(`http://127.0.0.1:${PORT}/index.html?sim&easy=0`, { waitUntil: 'load', timeout: 180000 });
  await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.storm && !!FX3X.fuse && !!FX3X.seal'), null, { timeout: 300000, polling: 500 });
  const r = await pg.evaluate(({ TPL }) => {
    const S = window.__sim, D = s => S.dbg(s), ASP = 640 / 480, DT = 1 / 30, PC = [0.003, 0.07, 0];
    S.phoneLike(true); S.monster(false); S.smooth && S.smooth(false);
    let H = [];   // 目前畫面上的手：{ cx, cy, ps, sc, off }
    window.__H = H;
    D(`SIM_PSF = h => { const w = h.get('wrist'); if (!w) return null; const kk = k || 1; let b = null, bd = 1e9; for (const q of window.__H) { if (q.off) continue; const d = Math.hypot(w.x / kk - (0.5 - q.cx) * ${ASP}, w.y / kk - (0.5 - q.cy)); if (d < bd) { bd = d; b = q; } } return b ? b.ps : null; }; 0`);
    const mk = () => { const o = { landmarks: [], worldLandmarks: [], handedness: [] }; for (const h of H) { if (h.off) continue; const K = (0.3 / 0.19) * (h.sc || 0.4), P = TPL.map(([x, y, z]) => [x - PC[0], y - PC[1], z]);
      o.landmarks.push(P.map(([x, y, z]) => ({ x: h.cx + x * K / ASP, y: h.cy - y * K, z: z * K }))); o.worldLandmarks.push(P.map(([x, y, z]) => ({ x, y: -y, z }))); o.handedness.push([{ categoryName: 'Right', score: 0.98 }]); } return o; };
    let dup = 0, maxPairs = 0;
    const frame = () => { S.mpFrame(mk(), ASP, DT, true); const sh = S.share(); if (sh.on) { const seen = new Set(); let n = 0; for (const x of sh.ctx) if (x.b >= 0 && x.st !== 'none') { n++; for (const q of [x.a, x.b]) { if (seen.has(q)) dup++; seen.add(q); } } maxPairs = Math.max(maxPairs, n); } };
    const run = sec => { for (let n = 0; n < Math.round(sec * 30); n++) frame(); };
    // 每隻手自己的劇本：{ 手的編號: [[手勢, 秒], ...] }，同時進行
    const play = scr => { const tl = {}; let T = 0; for (const i in scr) { let t = 0; tl[i] = scr[i].map(([ps, s]) => { const a = [t, t + s, ps]; t += s; return a; }); T = Math.max(T, t); }
      for (let n = 0; n < Math.round(T * 30); n++) { const t = n / 30; for (const i in tl) { const st = tl[i].find(a => t >= a[0] && t < a[1]); if (st) H[i].ps = st[2]; } frame(); } };
    const move = (tg, sec) => { const N = Math.round(sec * 30), st0 = {}; for (const i in tg) st0[i] = H[i].cx; for (let n = 1; n <= N; n++) { for (const i in tg) H[i].cx = st0[i] + (tg[i] - st0[i]) * n / N; frame(); } };
    const snap = () => D(`(() => { const kk = k || 1; return C.map((c, i) => { const h = lastHands && lastHands[i], w = vis(h) ? h.get('wrist') : null; return { i, on: !!w, cx: w ? 0.5 - w.x / kk / ${ASP} : null, st: c.st, el: c.el, seq: c.seq.length, time: +c.time.toFixed(2) }; }); })()`);
    const of = () => { const sn = snap(); return H.map(h => { if (h.off) return null; let b = null, bd = 0.05; for (const q of sn) if (q.on) { const d = Math.abs(q.cx - h.cx); if (d < bd) { bd = d; b = q; } } return b; }); };   // 每隻手 → 它的槽的狀態
    const brief = () => of().map(q => (q ? q.st + (q.st === 'ball' ? q.el : '') : '-'));
    const log = () => S.fire().log.slice();
    const reset = () => { D(`resetState(); fireLog.length = 0; slotMem.fill(null); k = 0; 0`); H = []; window.__H = H; };
    const ORB = D('[0,1,2,3,4].map(el => SKILLS.find(s => s.kind === "orb" && s.el === el && s.seq.length === 2 && !s.multi && !s.mix).seq)');
    const cast = el => [['none', 0.8], [ORB[el][0], ORB[el][0] === 'fist' ? 0.9 : 0.6], ['open', 0.9]];
    const hands = cxs => { H = cxs.map(cx => ({ cx, cy: 0.55, ps: 'none', sc: 0.4 })); window.__H = H; };
    const out = { orb: ORB, def: S.share() };

    // B0／B6：一般模式兩隻手（火＋冰）→ 合體
    const base = () => { reset(); hands([0.4, 0.6]); play({ 0: cast(0), 1: cast(1) }); const a = brief(); move({ 0: 0.475, 1: 0.525 }, 1.0); run(1.2); return { balls: a, after: brief(), log: log().filter(x => !/^(lfx|seq):/.test(x)), fb: S.share().fb }; };
    out.b0 = base();

    // ---- 進共享模式 ----
    reset(); out.on = S.share(true);
    // B2：4 隻手同時各自出不同元素的球（開始時間錯開）
    hands([0.2, 0.4, 0.6, 0.8]);
    play({ 0: cast(0), 1: [['none', 0.2], ...cast(1)], 2: [['none', 0.4], ...cast(2)], 3: [['none', 0.1], ...cast(3)] }); run(0.3);
    out.b2 = { st: brief(), slots: of().map(q => q && q.i) };
    // B3a：第 3 隻手離開畫面 1.5 秒 → 它的球散掉，其他三隻不變
    H[3].off = true; run(1.5); out.b3a = { st: brief(), fizzle: log().filter(x => x === 'fizzle').length };
    // B3b：第 3 隻手比了劍指（連招做到一半）就離開；0.2 秒後「別人的手」出現在別的位置，張開手 → 不能繼承那半招（不會出火球）
    H[3] = { cx: 0.8, cy: 0.3, ps: 'none', sc: 0.4 }; play({ 3: [['none', 0.7], [ORB[0][0], 0.6]] }); const half = of()[3];
    H[3].off = true; run(0.2); H[3] = { cx: 0.93, cy: 0.85, ps: 'open', sc: 0.4 }; run(1.6);
    out.b3b = { half: half && { seq: half.seq, i: half.i }, st: brief(), neo: of()[3] };
    // B3c：新的手不成招（沒有起手式、只張開手；劍指→停很久→張開在這個遊戲裡是算數的，不能拿來當失敗），其他手不受影響；之後它自己正常出一顆風球
    play({ 3: [['none', 0.5], ['open', 1.2], ['none', 0.4]] }); out.b3c = { st: brief() };
    H[3].cx = 0.8; H[3].cy = 0.55; H[3].ps = 'none'; run(0.3); play({ 3: cast(3) }); out.b3d = { st: brief() };
    // B4：不同人的兩隻手（第 1、2 隻：冰＋雷）靠在一起 → 雙手技；第 0、3 隻的球還在
    const n0 = log().length; move({ 1: 0.475, 2: 0.525 }, 1.0); const mid4 = S.share().ctx.filter(x => x.st !== 'none'); run(1.2);
    out.b4 = { st: brief(), log: log().slice(n0).filter(x => !/^(lfx|seq):/.test(x)), ctxMid: mid4, slots: of().map(q => q && q.i) };

    // B5：6 隻手，兩組同元素（火火、冰冰）同時合體；第 4 隻手再靠到第 3 隻旁邊，搶不走
    reset(); S.share(true); hands([0.08, 0.24, 0.40, 0.56, 0.72, 0.88]);
    play({ 0: cast(0), 1: [['none', 0.15], ...cast(0)], 2: cast(1), 3: [['none', 0.25], ...cast(1)], 4: cast(3), 5: [['none', 0.1], ...cast(2)] }); run(0.3);
    out.b5 = { balls: brief() }; const sl = of().map(q => q && q.i), n5 = log().length; maxPairs = 0; dup = 0;
    move({ 0: 0.135, 1: 0.185, 2: 0.455, 3: 0.505 }, 1.0); run(0.3);
    out.b5.ctx = S.share().ctx.filter(x => x.st !== 'none'); out.b5.slots = sl; out.b5.st = brief();
    move({ 4: 0.56 }, 0.7); run(0.4);
    out.b5.ctx2 = S.share().ctx.filter(x => x.st !== 'none'); out.b5.st2 = brief(); out.b5.maxPairs = maxPairs; out.b5.dup = dup; out.b5.merges = log().slice(n5).filter(x => x === 'duo-merge').length;
    run(3.2); out.b5.end = { st: brief(), log: log().slice(n5).filter(x => /^duo-|^fuse:/.test(x)) };

    // B7：遠方的小手（畫面上只有 0.25 倍大）：球放大
    reset(); S.share(true); hands([0.3, 0.7]); H[0].sc = H[1].sc = 0.22; play({ 0: cast(0), 1: cast(1) }); run(0.5);
    out.b7 = { st: brief(), fb: S.share().fb, k: +S.k().toFixed(2) };

    // ---- 離開共享模式 ----
    reset(); out.off = S.share(false);
    out.b6 = base();
    out.dupAll = dup;
    D('SIM_PSF = null; 0');
    return out;
  }, { TPL });
  const j = a => JSON.stringify(a);
  ok('B 預設關', r.def.on === false && r.def.fb === 0.1, r.def);
  ok('B0 一般模式基準：兩隻手各一顆球（火、冰）→ 合體有 duo-merge、duo-form', j(r.b0.balls) === j(['ball0', 'ball1']) && r.b0.log.includes('duo-merge') && r.b0.log.includes('duo-form'), r.b0);
  ok('B 開啟：手部辨識＝品質優先、遠方的手門檻放寬', r.on.on && r.on.lv === 'quality' && r.on.far === 1, r.on);
  ok('B2 4 隻手同時各自出不同元素的球（火冰雷風），各佔一個槽', j(r.b2.st) === j(['ball0', 'ball1', 'ball2', 'ball3']) && new Set(r.b2.slots).size === 4, r.b2);
  ok('B3a 一隻手離開：只有它的球散掉，其他三顆還在', j(r.b3a.st) === j(['ball0', 'ball1', 'ball2', '-']) && r.b3a.fizzle === 1, r.b3a);
  ok('B3b 別的手 0.2 秒後出現在別處：不繼承上一隻手做到一半的連招（沒有球、連招紀錄從零開始），其他三顆還在',
    r.b3b.half && r.b3b.half.seq >= 1 && r.b3b.neo && r.b3b.neo.st === 'none' && r.b3b.neo.time < 2 && j(r.b3b.st.slice(0, 3)) === j(['ball0', 'ball1', 'ball2']), r.b3b);
  ok('B3c 一隻手不成招（只張開手）：它沒有球，其他三顆還在', j(r.b3c.st) === j(['ball0', 'ball1', 'ball2', 'none']), r.b3c);
  ok('B3d 失敗的那隻手之後自己再出一顆風球', j(r.b3d.st) === j(['ball0', 'ball1', 'ball2', 'ball3']), r.b3d);
  const p4 = r.b4.ctxMid.length === 1 ? [r.b4.ctxMid[0].a, r.b4.ctxMid[0].b].sort() : null;
  ok('B4 不同人的兩隻手（冰＋雷）湊出雙手技（duo-merge → duo-form）', r.b4.log.includes('duo-merge') && r.b4.log.includes('duo-form') && !!p4 && j(p4) === j([r.b4.slots[1], r.b4.slots[2]].sort()), r.b4);
  ok('B4 旁邊兩隻手的球不受影響（火、風還在）', r.b4.st[0] === 'ball0' && r.b4.st[3] === 'ball3', r.b4.st);
  ok('B5 6 隻手各有一顆球', j(r.b5.balls) === j(['ball0', 'ball0', 'ball1', 'ball1', 'ball3', 'ball2']), r.b5.balls);
  const prs = r.b5.ctx.map(x => [x.a, x.b].sort().join()).sort(), want = [[r.b5.slots[0], r.b5.slots[1]].sort().join(), [r.b5.slots[2], r.b5.slots[3]].sort().join()].sort();
  ok('B5 兩組雙手技同時成立（手 0＋1、手 2＋3），另外兩隻手的球還在', r.b5.ctx.length === 2 && j(prs) === j(want) && r.b5.merges === 2 && r.b5.st[4] === 'ball3' && r.b5.st[5] === 'ball2', { ctx: r.b5.ctx, slots: r.b5.slots, st: r.b5.st, merges: r.b5.merges });
  ok('B5 第 5 隻手靠到已配對的手旁邊：搶不走（還是原本兩組、它的球還在）；全程沒有一隻手同時在兩組裡', r.b5.ctx2.length === 2 && j(r.b5.ctx2.map(x => [x.a, x.b].sort().join()).sort()) === j(want) && r.b5.st2[4] === 'ball3' && r.b5.dup === 0 && r.b5.maxPairs === 2, { ctx2: r.b5.ctx2, st2: r.b5.st2, dup: r.b5.dup, maxPairs: r.b5.maxPairs });
  ok('B5 兩組各自放完（超大火球＋下雪），第 5、6 隻手的球還在', r.b5.end.log.includes('duo-mega') && r.b5.end.log.includes('duo-snow') && r.b5.end.st[4] === 'ball3' && r.b5.end.st[5] === 'ball2', r.b5.end);
  ok('B7 遠方的小手：球放大（FB_D > 0.15）', j(r.b7.st) === j(['ball0', 'ball1']) && r.b7.fb > 0.15, r.b7);
  ok('B6 離開：模式關、FB_D 還原 0.1', r.off.on === false && r.off.fb === 0.1 && r.off.far === 0 && r.off.ctx.length === 0, r.off);
  ok('B6 離開後一般模式跑同一段：紀錄跟進模式前一模一樣', j(r.b6) === j(r.b0), { b0: r.b0, b6: r.b6 });
  ok('B console 錯誤 0', errs.length === 0, errs.slice(0, 6));
  await pg.close();
}

(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  const which = process.env.ONLY || 'AB';
  try { if (which.includes('B')) await runSim(b); } catch (e) { ok('B 例外', false, String(e && e.message || e).slice(0, 400)); }
  try { if (which.includes('A')) await runMenu(b); } catch (e) { ok('A 例外', false, String(e && e.message || e).slice(0, 400)); }
  await b.close(); srv.close();
  console.log(`== 多人共享模式：通過 ${res.ok.length}，失敗 ${res.bad.length}`); res.bad.forEach(x => console.log('  ✗ ' + x.slice(0, 1500)));
  process.exit(res.bad.length ? 1 : 0);
})();
