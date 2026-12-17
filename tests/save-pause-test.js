// 存檔＋暫停測試（使用者：「增加儲存功能……下次的開始遊戲會變成繼續遊戲（底下有一顆比較小、半透明的重新開始）；所有模式增加暫停，右上角｜｜，中間顯示遊戲已經暫停」）
//   存檔：開始遊戲（劇情）→ 跳到第三幕 → 重新載入 → 開場「繼續遊戲」＋「重新開始」→ 繼續後回到存檔點（場景、回溯次數、年紀）
//         第四幕倒下 → 存檔清掉；時間逆轉回溯成功 → 重新存（回溯 +1）；再倒下後重新載入 → 開場變回「開始遊戲」
//         重新開始：按一次只變「確定重新開始？」，再按一次才清存檔從頭開始
//   暫停：劇情（含森林防守時怪物）、鏡頭模式、VR 森林、AR、AR＋VR 視角、練習版、御劍：按右上角｜｜ → 遊戲時間不走、怪物不動、辨識停、中間「遊戲已經暫停」；按繼續 → 恢復
//         切到背景（visibilitychange hidden）自動暫停；連機時按｜｜只提示「連線中無法暫停」；暫停鈕不擋到右上角其他東西
//   手機 390×844（觸控）、電腦 1280×800；console 錯誤 0。截圖存 docs/experiments/save_pause/
// 用法：node tests/save-pause-test.js [port] [phone|desktop|both]
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8861), WHICH = process.argv[3] || 'both', SHOT = path.join(ROOT, 'docs/experiments/save_pause');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm', '.task': 'application/octet-stream' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
async function run(kind) {
  const phone = kind === 'phone', res = { kind, ok: [], bad: [] };
  const b = await pw.chromium.launch({ args: ARGS });
  const ctx = await b.newContext(phone ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: UA }
    : { viewport: { width: 1280, height: 800 }, permissions: ['camera'], serviceWorkers: 'block' });
  const p = await ctx.newPage(), errs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  const ok = (name, cond, extra) => { const s = name + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log(`[${kind}]`, cond ? '✓' : '✗', s); };
  const vis = sel => p.evaluate(s => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); return getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden' && r.width > 0 && r.height > 0 && !e.closest('[hidden]'); }, sel);
  const shot = n => p.screenshot({ path: path.join(SHOT, `${kind}-${n}.png`) });
  const ctr = sel => p.evaluate(s => { const r = document.querySelector(s).getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; }, sel);
  const tap = async sel => { const c = await ctr(sel); if (phone) await p.touchscreen.tap(c.x, c.y); else await p.mouse.click(c.x, c.y); };   // 真的點（isTrusted，會經過 uiGuard）
  const pz = () => p.evaluate(() => window.__pause.get());
  const st = () => p.evaluate(() => window.__save.story());
  const raw = () => p.evaluate(() => window.__save.raw());
  const title = async () => {
    await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden && !document.getElementById('title').classList.contains('early'), null, { timeout: 180000 });
    for (let t = 0; t < 20 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
    if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await p.evaluate(() => document.getElementById('qpSkip').click()); await p.waitForTimeout(300); }
    await p.waitForTimeout(2000);   // 按鈕浮上來的轉場跑完
  };
  const inGame = () => p.waitForFunction(() => window.__pause.get().mode === 'phone' && !document.getElementById('phoneCtl').hidden, null, { timeout: 180000 });
  const storyOn = async () => { await p.waitForFunction(() => window.__save.story().on, null, { timeout: 180000 }); await warmDone(); };
  const warmDone = () => p.waitForFunction(() => { const w = document.getElementById('warmBox'); return !w || w.hidden || getComputedStyle(w).display === 'none'; }, null, { timeout: 240000, polling: 500 }).catch(() => {});   // 「準備法術特效」遮罩收掉（它蓋住全畫面，期間按不到劇情按鈕）
  // 暫停鈕和右上角其他看得到的東西不重疊
  const overlap = () => p.evaluate(() => {
    const a = document.getElementById('pauseBtn').getBoundingClientRect(), out = [];
    for (const e of document.querySelectorAll('#ver, #phoneCtl button, #skMini, #stSkip, #stSkipHalf, #tut, #monHud, #phoneHud, #sbBar button, #stTimer, #video.pip')) {
      if (e.closest('[hidden]') || getComputedStyle(e).display === 'none' || getComputedStyle(e).visibility === 'hidden') continue; const r = e.getBoundingClientRect(); if (!r.width) continue;
      if (r.left < a.right && r.right > a.left && r.top < a.bottom && r.bottom > a.top) out.push(e.id || e.textContent.slice(0, 8));
    }
    return out;
  });
  // 按｜｜ → 時間、怪物停；畫面中間「遊戲已經暫停」；按繼續 → 恢復
  async function pauseCheck(name, extra) {
    ok(`${name}：右上角有暫停鈕`, await vis('#pauseBtn'));
    const ov = await overlap(); ok(`${name}：暫停鈕沒擋到其他東西`, ov.length === 0, ov);
    if (await p.evaluate(() => { const s = window.__save.story(); return document.body.classList.contains('monster') && window.__save.mon().n === 0 && (!s.on || s.k === 'battle'); })) {   // 沒有怪物就叫一隻出來（看暫停時怪物有沒有真的停）
      await p.evaluate(() => window.__save.spawn('slime')); const g = (await pz()).gt; try { await p.waitForFunction(g0 => window.__pause.get().gt > g0 + 0.3, g, { timeout: 60000, polling: 300 }); } catch (e) {} }
    const a0 = await pz(), m0 = await p.evaluate(() => window.__save.mon()), s0 = await st();
    await tap('#pauseBtn'); await p.waitForTimeout(400);
    const a1 = await pz(), m1 = await p.evaluate(() => window.__save.mon()), s1 = await st();
    await p.waitForTimeout(1500);
    const a2 = await pz(), m2 = await p.evaluate(() => window.__save.mon()), s2 = await st();
    ok(`${name}：按｜｜ → 暫停`, a1.on && a1.box, { on: a1.on, box: a1.box });
    ok(`${name}：中間顯示「遊戲已經暫停」＋繼續`, await vis('#pauseBox h2') && await vis('#pauseGo') && (await p.evaluate(() => document.querySelector('#pauseBox h2').textContent)) === '遊戲已經暫停');
    ok(`${name}：暫停 1.5 秒遊戲時間不走`, a2.gt === a1.gt, [a1.gt, a2.gt]);
    ok(`${name}：暫停時手部辨識停掉`, a2.det === true);
    if (m2.n === 0) ok(`${name}：（這個模式沒有怪物可比）`, true);
    ok(`${name}：暫停時怪物不動`, JSON.stringify(m1.pos) === JSON.stringify(m2.pos) && m1.breakT === m2.breakT, { n: m2.n, breakT: [m1.breakT, m2.breakT], n1: m1.n, p1: m1.pos.slice(0, 3), p2: m2.pos.slice(0, 3), gt: [a1.gt, a2.gt] });
    if (s1.on) ok(`${name}：暫停時劇情不推進`, s1.i === s2.i && s1.t === s2.t && s1.bt === s2.bt, [s1.t, s2.t, s1.bt, s2.bt]);
    if (extra) await extra();
    await shot(`pause-${name}`);
    // 暫停中點畫面（劇情對話）不推進
    if (s1.on) { const c = phone ? [30, 790] : [40, 760]; /* 不要點到中間的「繼續」 */ if (phone) await p.touchscreen.tap(...c); else await p.mouse.click(...c); await p.waitForTimeout(700); ok(`${name}：暫停中點畫面不推進劇情`, (await st()).i === s1.i); }
    await tap('#pauseGo'); await p.waitForTimeout(300);
    const a3o = await pz();
    try { await p.waitForFunction(g => window.__pause.get().gt > g, a2.gt, { timeout: 30000, polling: 200 }); } catch (e) {}   // 軟體繪圖（swiftshader）場景重時一格可能超過 1 秒
    const a3 = await pz();
    ok(`${name}：按繼續 → 恢復、時間又開始走`, !a3o.on && !a3o.box && a3.gt > a2.gt, { on: a3o.on, box: a3o.box, gt: [a2.gt, a3.gt] });
    // 再按一次｜｜ → 暫停；再按｜｜ → 恢復
    await p.waitForTimeout(400); await tap('#pauseBtn'); await p.waitForTimeout(700); const a4 = await pz();
    await tap('#pauseBtn'); await p.waitForTimeout(700); const a5 = await pz();
    ok(`${name}：｜｜ 可以切換暫停／恢復`, a4.on && !a5.on, { a4: a4.on, a5: a5.on, blk: await p.evaluate(() => window.__ui.block) });
    return { a0, m0, s0 };
  }
  const end = async () => { await p.evaluate(() => document.getElementById('endBtn').click()); await p.waitForTimeout(2000); };

  await p.goto(`http://127.0.0.1:${PORT}/index.html`, { waitUntil: 'load' });
  await p.evaluate(() => localStorage.removeItem('runeStorySave'));
  await title();
  ok('沒有存檔：開始遊戲、沒有重新開始', (await p.evaluate(() => document.getElementById('tStart').textContent)) === '開始遊戲' && !(await vis('#tRestart')));
  // ---------- 存檔 ----------
  await tap('#tStart'); await storyOn(); await p.waitForTimeout(1500);
  ok('開始遊戲 → 劇情開始、已存檔', !!(await raw()), await raw());
  const steps = (await st()).steps, iWin = steps.indexOf('scene:window'), iBattle = steps.indexOf('battle');
  await p.waitForTimeout(1000); await shot('story-start');
  await pauseCheck('劇情對話');
  // V0.3.24 跳過前半段 → 存檔點在第四幕（27 歲、回溯 0 次）；重新載入繼續 → 回到第四幕森林
  if (await vis('#stSkipHalf')) {
    const iHalf = steps.findIndex((x, j) => x === 'title' && steps[j + 1] === 'battle');
    await tap('#stSkipHalf'); await p.waitForTimeout(800);
    const svh = JSON.parse(await raw() || 'null');
    ok('跳過前半段 → 存檔點在第四幕（27 歲）', svh && svh.i >= iHalf && svh.i <= iHalf + 1 && svh.age === 27 && svh.rew === 0, { svh: svh && { i: svh.i, age: svh.age }, iHalf });
    await p.reload({ waitUntil: 'load' }); await title();
    await tap('#tStart'); await storyOn(); await p.waitForTimeout(1500);
    const sh = await st();
    ok('跳過前半段後繼續遊戲 → 回到第四幕森林', sh.i >= iHalf && sh.i <= iHalf + 1 && sh.env === 'forest' && sh.age === 27, { i: sh.i, env: sh.env, age: sh.age });
    await shot('story-continue-half');
  } else ok('（找不到跳過前半段按鈕）', false);
  // 跳到第三幕（窗外告別）之後一句、回溯 0 次但年紀 27（第一次回溯後）
  await p.evaluate(i => { window.__save.set({ rew: 0, age: 27 }); window.__save.go(i); }, iWin + 1);
  await p.waitForTimeout(300);
  const sv1 = JSON.parse(await raw() || 'null');
  ok('跳到第三幕 → 存檔記下步驟', sv1 && sv1.i === iWin + 1 && sv1.age === 27, sv1);
  // 模擬劃掉 App：切背景（存）→ 重新載入
  await p.reload({ waitUntil: 'load' }); await title();
  ok('重新載入 → 開始遊戲變「繼續遊戲」', (await p.evaluate(() => document.getElementById('tStart').textContent)) === '繼續遊戲');
  ok('「繼續遊戲」正下方有「重新開始」', await p.evaluate(() => { const a = document.getElementById('tStart').getBoundingClientRect(), r = document.getElementById('tRestart').getBoundingClientRect(); return !document.getElementById('tRestart').hidden && r.top >= a.bottom - 2 && r.top - a.bottom < 30 && Math.abs((r.left + r.right) / 2 - (a.left + a.right) / 2) < 4 && r.width < a.width && r.height <= a.height; }));
  ok('「重新開始」半透明、按鈕淡入後可以按（uiGuard 不擋）', await p.evaluate(() => { const r = document.getElementById('tRestart'), bg = getComputedStyle(r).backgroundColor; return /rgba\(.*0\.\d+\)/.test(bg) && window.__ui.notReady(r) === ''; }));
  await shot('title-continue');
  await tap('#tStart'); await storyOn(); await p.waitForTimeout(1500);
  const s3 = await st();
  ok('繼續遊戲 → 回到存檔點（第三幕窗外、城鎮、27 歲）', s3.i >= iWin && s3.i <= iWin + 1 && s3.env === 'town' && s3.age === 27 && s3.rew === 0, { i: s3.i, iWin, env: s3.env, age: s3.age });
  await shot('story-continued');
  // 第四幕：倒下 → 存檔清掉；回溯成功 → 重新存
  await p.evaluate(i => window.__save.go(i), iBattle); await p.waitForTimeout(600);
  ok('第四幕開始 → 存檔在森林防守', (JSON.parse(await raw() || 'null') || {}).i === iBattle);
  await p.waitForTimeout(6000);   // 等怪物出來
  await pauseCheck('劇情森林防守');
  await p.evaluate(() => window.__save.die()); await p.waitForTimeout(400);
  ok('倒下（死亡）→ 存檔清掉', (await raw()) === null && (await st()).dead);
  await p.evaluate(() => window.__save.fake('rew')); try { await p.waitForFunction(() => { const s = window.__save.story(); return !s.clock && s.k === 'battle'; }, null, { timeout: 180000, polling: 500 }); } catch (e) {} await p.evaluate(() => window.__save.fake(null)); await p.waitForTimeout(300);   // 回溯時鐘要跑 3.4 秒遊戲時間（軟體繪圖很慢，用等的）
  const s4 = await st(), sv4 = JSON.parse(await raw() || 'null');
  ok('時間逆轉回溯成功 → 又活過來、重新存（回溯 1 次、30 歲）', s4.k === 'battle' && !s4.dead && sv4 && sv4.rew === 1 && sv4.age === 30 && sv4.i === iBattle, sv4);
  await p.evaluate(() => window.__save.die()); await p.waitForTimeout(400);
  await p.reload({ waitUntil: 'load' }); await title();
  ok('倒下後重新載入 → 開場變回「開始遊戲」、沒有重新開始', (await p.evaluate(() => document.getElementById('tStart').textContent)) === '開始遊戲' && !(await vis('#tRestart')));
  // 重新開始：要按兩次
  await p.evaluate(() => localStorage.setItem('runeStorySave', JSON.stringify({ v: 1, sig: JSON.parse('null'), i: 5, rew: 2, age: 33, t: 1 })));
  await p.reload({ waitUntil: 'load' }); await title();
  ok('讀不懂的存檔（劇本簽名不對）→ 忽略', (await p.evaluate(() => document.getElementById('tStart').textContent)) === '開始遊戲');
  // 用正確的簽名做一份存檔：先開劇情存一次再改
  await tap('#tStart'); await storyOn(); await p.waitForTimeout(800);
  await p.evaluate(i => { window.__save.set({ rew: 2, age: 33 }); window.__save.go(i); }, iWin + 1); await p.waitForTimeout(300);
  await p.reload({ waitUntil: 'load' }); await title();
  ok('有存檔 → 繼續遊戲', (await p.evaluate(() => document.getElementById('tStart').textContent)) === '繼續遊戲');
  await tap('#tRestart'); await p.waitForTimeout(400);
  ok('重新開始按一次 → 只問「確定重新開始？」，存檔還在、沒開始', (await p.evaluate(() => document.getElementById('tRestart').textContent)).includes('確定') && !!(await raw()) && !(await st()).on);
  await shot('title-restart-ask');
  await p.waitForTimeout(3400);
  ok('3 秒沒再按 → 變回「重新開始」', (await p.evaluate(() => document.getElementById('tRestart').textContent)) === '重新開始');
  await tap('#tRestart'); await p.waitForTimeout(300); await tap('#tRestart');
  await storyOn(); await p.waitForTimeout(1200);
  const s5 = await st(), sv5 = JSON.parse(await raw() || 'null');
  ok('重新開始按兩次 → 從頭開始、回溯 0 次', s5.i < 6 && s5.rew === 0 && s5.age === 24 && sv5 && sv5.rew === 0 && sv5.i < 6, { i: s5.i, rew: s5.rew, sv5 });
  // 自動暫停：切到背景
  await p.evaluate(() => { Object.defineProperty(document, 'hidden', { value: true, configurable: true }); Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true }); document.dispatchEvent(new Event('visibilitychange')); });
  const vh = await pz();
  await p.evaluate(() => { delete document.hidden; delete document.visibilityState; document.dispatchEvent(new Event('visibilitychange')); });
  ok('切到背景 → 自動暫停', vh.on && vh.why === 'hidden', vh);
  await p.waitForTimeout(500); await shot('pause-auto-hidden');
  await tap('#pauseGo'); await p.waitForTimeout(500);
  await end();
  ok('結束劇情 → 回開場、存檔保留（還活著）', await vis('#tBtns') && !!(await raw()) && (await p.evaluate(() => document.getElementById('tStart').textContent)) === '繼續遊戲');
  await shot('title-after-end');
  // ---------- 各模式暫停 ----------
  await tap('#tCam'); await inGame(); await p.waitForTimeout(2500);
  await pauseCheck('鏡頭模式'); await end();
  const other = async (btn, pre) => { if (!(await vis('#panel'))) { await title(); await tap('#tCoop'); await p.waitForTimeout(1200); }   // 從其他模式選單進的，結束會回其他模式選單
    if (pre) await pre(); else await p.evaluate(s => document.querySelector(s).click(), btn); await inGame(); await p.waitForTimeout(4000); };
  await other('#vrBtn');
  await pauseCheck('VR森林');
  // 連機：按｜｜只提示（同步設定連機旗標、點、還原，中間不跑任何一格；要在沒暫停的時候按）
  const rc = await p.evaluate(() => window.__pause.coopTest());
  ok('連機時按｜｜ → 不暫停、提示「連線中無法暫停」', !rc.on && /連線中無法暫停/.test(rc.toast), rc);
  await p.waitForTimeout(300); await shot('coop-nopause');
  await end();
  await other(null, async () => { await p.evaluate(() => document.getElementById('arBtn').click()); await p.waitForTimeout(600); await p.evaluate(() => document.getElementById('arFlat').click()); });
  await pauseCheck('AR'); await end();
  await other(null, async () => { await p.evaluate(() => document.getElementById('arBtn').click()); await p.waitForTimeout(600); await p.evaluate(() => document.getElementById('arVR').click()); });
  await pauseCheck('AR-VR視角'); await end();
  await other('#sbBtn'); await pauseCheck('練習版'); await end();
  await other('#yjBtn'); await pauseCheck('御劍'); await end();
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 6));
  await b.close(); return res;
}
(async () => { const out = [];
  for (const k of (WHICH === 'both' ? ['phone', 'desktop'] : [WHICH])) { try { out.push(await run(k)); } catch (e) { out.push({ kind: k, ok: [], bad: ['例外：' + (e.message || e).slice(0, 300)] }); } }
  for (const r of out) { console.log(`== ${r.kind}：通過 ${r.ok.length}，失敗 ${r.bad.length}`); r.bad.forEach(x => console.log('  ✗ ' + x)); }
  srv.close(); process.exit(out.some(r => r.bad.length) ? 1 : 0); })();
