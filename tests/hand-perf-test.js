// 設定「手部辨識」（品質優先／平衡／省電，SETTINGS.handPerf）測試——任務 handperf
// 用法：node tests/hand-perf-test.js [port]　環境變數 PARTS=A,B,C（選填，只跑某幾段）
//   A. 設定：選單有三個選項、預設品質優先、改了會存（localStorage runeSettings）、重新載入還在；hpGap（兩次辨識最少隔多久）的數字
//   B. 三個選項都能辨識基本手勢：tests/hand-rig.html（3D 手 → 真的 MediaPipe，numHands／辨識頻率照該選項）→ 遊戲 ?sim&hp=…，標準手 × 正面、平面轉 30° × 8 種手勢
//   C. 真的走鏡頭那條路（假鏡頭）：進鏡頭模式後辨識有在跑，玩到一半切換三個選項（setOptions／第二個辨識器收掉、建回來）辨識不中斷
//   全部：console 錯誤 0
// DGX 是 SwiftShader（CPU 模擬），一次辨識約 0.2 秒，比任何降頻的間隔都長，所以「降頻省多少」這裡量不出來，只驗邏輯（hpGap）和不出錯。
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8881), PARTS = (process.env.PARTS || 'A,B,C').split(',');
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
const res = { ok: [], bad: [], info: {} };
const mkOk = tag => (name, cond, extra) => { const s = `[${tag}] ${name}` + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log(cond ? '✓' : '✗', s); };
const watch = (p, errs) => { p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/favicon|404|Failed to load resource|^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); }); };
const LV = ['quality', 'balance', 'eco'];

// ---------- A. 設定 ----------
async function partA(b) {
  const ok = mkOk('設定'), ctx = await b.newContext({ viewport: { width: 1280, height: 800 }, serviceWorkers: 'block' }), p = await ctx.newPage(), errs = []; watch(p, errs);
  const load = async q => { await p.goto(`http://127.0.0.1:${PORT}/index.html?sim${q || ''}`, { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await p.waitForTimeout(1500); };
  const D = s => p.evaluate(x => __sim.dbg(x), s);
  await load();
  const opts = await p.evaluate(() => [...document.getElementById('setHandPerf').options].map(o => o.value + ':' + o.textContent));
  ok('選單四個選項：極限（V0.3.62）／品質優先（預設）／平衡／省電', opts.join() === 'max:極限（高階顯示卡）,quality:品質優先（預設）,balance:平衡,eco:省電', opts);
  ok('預設＝品質優先（沒存過設定）', (await D('hpLv()')) === 'quality' && (await D('SETTINGS.handPerf')) === 'quality');
  ok('品質優先：不降頻；V0.3.37 單人只找 2 隻手、不建第二個辨識器（多人共享才是 MAXH＋第二個辨識器，見 tests/numhands-test.js）', await D('HP_NH === 2 && HP_ROI === false && HP_CFG.quality.nh === MAXH && hpGap(HP_CFG.quality, 40, true) === 0 && TRACK.numHands === MAXH'));
  const g = JSON.parse(await D(`JSON.stringify({ b10: hpGap(HP_CFG.balance, 10, false), b40: hpGap(HP_CFG.balance, 40, false), b200: hpGap(HP_CFG.balance, 200, false), bIdle: hpGap(HP_CFG.balance, 10, true), e5: hpGap(HP_CFG.eco, 5, false), e200: hpGap(HP_CFG.eco, 200, false), eIdle: hpGap(HP_CFG.eco, 5, true) })`));
  const near = (a, c) => Math.abs(a - c) < 0.2;
  ok('平衡：辨識 10 ms → 隔 20 ms（鏡頭每 33 ms 一張，等於不降）；40 ms／200 ms → 最多隔 66.7 ms（每秒 15 次）；沒有手 → 100 ms', near(g.b10, 20) && near(g.b40, 66.7) && near(g.b200, 66.7) && near(g.bIdle, 100), g);
  ok('省電：固定隔 66.7 ms（每秒 15 次），再慢的裝置也不會隔更久；沒有手 → 200 ms', near(g.e5, 66.7) && near(g.e200, 66.7) && near(g.eIdle, 200), g);
  for (const lv of ['balance', 'eco']) {
    await p.evaluate(v => { const s = document.getElementById('setHandPerf'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }, lv); await p.waitForTimeout(300);
    const st = await p.evaluate(() => JSON.parse(localStorage.getItem('runeSettings') || '{}').handPerf);
    ok(`選「${lv}」→ 馬上生效（numHands 2）＋存檔`, st === lv && (await D('hpLv()')) === lv && (await D('HP_NH')) === 2 && (await D('HP_ROI')) === false /* V0.3.37：單人都不建第二個辨識器 */, { st });
    await load();
    ok(`重新載入後還是「${lv}」（選單、建辨識器用的 numHands）`, (await D('hpLv()')) === lv && (await D('HP_NH')) === 2 && (await p.evaluate(() => JSON.parse(localStorage.getItem('runeSettings')).handPerf)) === lv);
  }
  await load('&hp=quality');
  ok('網址 ?hp=quality 蓋過存檔（測試用，不存）', (await D('hpLv()')) === 'quality' && (await D('HP_NH === 2')) /* V0.3.37 */ && (await p.evaluate(() => JSON.parse(localStorage.getItem('runeSettings')).handPerf)) === 'eco');
  await p.evaluate(() => { const s = document.getElementById('setHandPerf'); s.value = 'quality'; s.dispatchEvent(new Event('change', { bubbles: true })); }); await p.waitForTimeout(200);
  ok('改回品質優先 → 存檔', (await p.evaluate(() => JSON.parse(localStorage.getItem('runeSettings')).handPerf)) === 'quality');
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await ctx.close();
}

// ---------- B. 三個選項都能辨識基本手勢 ----------
async function partB(b) {
  const POSES = ['open', 'fist', 'sword', 'point', 'four', 'three', 'rock', 'thumb'], ANG = [['正面', {}], ['平面轉 30°', { rz: 30 }]];
  // [選項, rig 的 numHands, 每幾張辨識一次]：平衡的自動降頻兩種情況都測（不降、隔一張）
  for (const [lv, nh, skip, dual] of [['quality', 2, 1, 0], ['balance', 2, 1, 0], ['balance', 2, 2, 0], ['eco', 2, 2, 0]]) {   // V0.3.37：品質優先在單人也是 numHands 2（以前 10）
    const tag = `手勢 ${lv}${skip > 1 ? '（隔一張）' : ''}`, ok = mkOk(tag), pg = await b.newPage({ viewport: { width: 1000, height: 500 } }), errs = []; watch(pg, errs);
    await pg.goto(`http://127.0.0.1:${PORT}/tests/hand-rig.html?model=gr&nh=${nh}${dual ? '&dual=' + dual : ''}&game=${encodeURIComponent('hp=' + lv)}&t=` + Date.now(), { timeout: 120000 });
    await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
    await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); });
    const cfg = await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; return { lv: S.dbg('hpLv()'), nh: S.dbg('HP_NH'), maxh: S.dbg('MAXH'), rigNh: window.NH, rigDual: window.DUAL }; });
    ok('遊戲和 3D 手測試頁用同一組設定', cfg.lv === lv && cfg.rigNh === nh && cfg.rigDual === dual && cfg.nh === 2, cfg);
    const out = await pg.evaluate(async ([POSES, ANG, skip]) => { const S = document.getElementById('game').contentWindow.__sim, wrong = []; let okN = 0, tot = 0;
      for (const [an, ao] of ANG) for (const p of POSES) { resetGame(); let r;
        for (let i = 0; i < 12; i++) { applyPose(window.POSES[p], { y: -0.01, ...ao }); if (i % skip !== skip - 1) continue; r = await detectA(); S.mpFrame(r, 640 / 480, skip / 30, true); }
        const ps = S.dbg('(() => { const hi = lastHands.findIndex(x => x && x.visible); return hi < 0 ? "none" : G[hi].ps; })()'); tot++; if (ps === p) okN++; else wrong.push(`${an} ${p}→${ps}`); }
      return { okN, tot, wrong, ms: window.detMs, dualUse: window.dualUse }; }, [POSES, ANG, skip]);
    ok(`8 種手勢 × 2 個角度認對 ≥ 15/16`, out.okN >= 15, out);
    ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
    res.info[tag] = out; await pg.close();
  }
}

// ---------- C. 真的鏡頭那條路（假鏡頭），玩到一半切換 ----------
async function partC(b, start, wkFirst) {   // wkFirst：網址加 ?wkfirst=1，辨識一開始就在 Worker 裡跑（驗 Worker 那邊的 'hp'／'roi' 訊息）
  const ok = mkOk(`鏡頭${wkFirst ? '（Worker 優先）' : ''} 起始=${start}`), ctx = await b.newContext({ viewport: { width: 360, height: 640 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: UA });
  await ctx.addInitScript(v => { try { if (!sessionStorage.getItem('hpInit')) { sessionStorage.setItem('hpInit', '1'); localStorage.setItem('runeSettings', JSON.stringify({ handPerf: v })); } } catch (e) {} }, start);
  const p = await ctx.newPage(), errs = []; watch(p, errs);
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim${wkFirst ? '&wkfirst=1' : ''}`, { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await p.waitForTimeout(3000);
  const D = s => p.evaluate(x => __sim.dbg(x), s);
  ok('存檔的選項有讀進來', (await D('hpLv()')) === start);
  await p.click('#camBtn');
  await p.waitForFunction(() => __sim.dbg('mode') === 'phone', null, { timeout: 300000 });
  await p.waitForFunction(() => !__sim.dbg('WARM.on'), null, { timeout: 900000, polling: 500 });
  const snap = async () => JSON.parse(await D(`JSON.stringify({ det: WK.det || 0, wk: WK.st, why: WK.why || '', hpPend: !!WK.hpPend, nh: HP_NH, roi: HP_ROI, roiMain: !!roiRec, lm: !!landmarker, skip: HPS.skip, ms: Math.round(HPS.ms), msW: Math.round(WK.msW || 0), t: Math.round(performance.now()) })`));
  const rate = async (sec) => { const a = await snap(); await p.waitForTimeout(sec * 1000); const z = await snap(); return { 每秒辨識: +((z.det - a.det) / ((z.t - a.t) / 1000)).toFixed(2), 次數: z.det - a.det, ...z }; };
  // 等辨識真的開始跑（第一次辨識要編譯 GPU 程式）
  for (let n = 0; n < 120 && (await snap()).det < 2; n++) await p.waitForTimeout(1000);
  const seq = start === 'quality' ? ['quality', 'eco', 'balance', 'quality'] : ['eco', 'quality', 'eco'];
  for (let k = 0; k < seq.length; k++) { const lv = seq[k];
    if (k > 0) { await p.evaluate(v => { const s = document.getElementById('setHandPerf'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }, lv); await p.waitForTimeout(4000); for (let n = 0; n < 40 && (await D('!!WK.hpPend || (WK.st === "on" && !!WK.roiPend)')); n++) await p.waitForTimeout(500); }   // 等 setOptions／第二個辨識器收掉或建回來（Worker 那邊做完會回報）
    const r = await rate(8); res.info[`鏡頭${wkFirst ? '（Worker 優先）' : ''} ${start} → 第 ${k + 1} 段 ${lv}`] = r;
    ok(`${k ? '切到' : '起始'}「${lv}」：辨識有在跑（8 秒內 ≥ 3 次）`, r.次數 >= 3, r);
    ok(`「${lv}」numHands／第二個辨識器的開關正確（V0.3.37：單人一律 2 隻手、不建第二個辨識器）`, r.nh === 2 && r.roi === false && !r.roiMain, { nh: r.nh, roi: r.roi, roiMain: r.roiMain, wk: r.wk });
  }
  if (wkFirst) { const w = await snap(); ok('切換三個選項之後辨識還在 Worker 裡（沒有被當成卡住換回主執行緒）', w.wk === 'on', { wk: w.wk, why: w.why, msW: w.msW }); }
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await ctx.close();
}

(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  if (PARTS.includes('A')) await partA(b);
  if (PARTS.includes('B')) await partB(b);
  if (PARTS.includes('C')) { await partC(b, 'quality'); await partC(b, 'eco'); await partC(b, 'quality', true); }
  fs.mkdirSync(path.join(ROOT, 'docs/experiments/hand_perf'), { recursive: true });
  fs.writeFileSync(path.join(ROOT, 'docs/experiments/hand_perf/test_results.json'), JSON.stringify(res, null, 1));
  console.log(`\nRESULT hand-perf-test: 通過 ${res.ok.length}、失敗 ${res.bad.length}`); if (res.bad.length) console.log(res.bad.join('\n'));
  await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); srv.close(); process.exit(1); });
