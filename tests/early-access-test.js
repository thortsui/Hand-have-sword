// 2026-12-20 搶先體驗模式測試
//   ① 預設關：設定沒存過 early → 其他模式選單看不到殭屍；開場＋進選單＋等 4 秒，網路請求完全沒有 zombie.js
//   ② 設定最下面「搶先體驗」摺疊區：沒展開時看不到開關；展開、打開開關 → 才出現 zombie.js 請求、發出 modes-changed 事件
//   ③ 開了以後其他模式選單：殭屍按鈕出現、有「搶先」標籤、下載好可以按（aria-disabled＝false）
//   ④ 關掉：按鈕又藏起來、再發一次 modes-changed
//   ⑤ 重新整理（開關存著是開的）：開場不下載（等 4 秒沒有請求）；進其他模式選單才下載
//   ⑥ 下載失敗（攔掉 zombie.js）：按鈕顯示白話訊息「下載失敗…點這裡重試」、按了不會進模式；恢復網路再點 → 下載好
//   ⑦ 真的從選單按「殭屍模式」進得去（假鏡頭）
//   頁面錯誤記錄；截圖存 docs/experiments/early_access/（原尺寸，之後縮到長邊 ≤ 900）
// 用法：node tests/early-access-test.js [port] [skipEnter]
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8993), SKIP_ENTER = process.argv[3] === 'skipEnter', SHOT = path.join(ROOT, 'docs/experiments/early_access');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.gz': 'application/gzip', '.m4a': 'audio/mp4', '.mp3': 'audio/mpeg', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html');
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Content-Length': d.length, 'Cache-Control': 'no-cache' }); r.end(q.method === 'HEAD' ? undefined : d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
const URL0 = `http://127.0.0.1:${PORT}/index.html`;
const res = { ok: [], bad: [] };
const ok = (name, cond, extra) => { const s = name + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log(cond ? '✓' : '✗', s); };
const OLD = { runeQPick: 'skip', runeEasyAsk: 'off', runeTutOff: '1' };
const isZb = u => /\/fx3d\/zombie\.js/.test(u);
async function ctxOf(b, ls) {
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, permissions: ['camera'], serviceWorkers: 'block', hasTouch: true, isMobile: true, userAgent: UA });
  await ctx.addInitScript(o => { if (!sessionStorage.getItem('__lsDone')) { for (const [k, v] of Object.entries(o)) localStorage.setItem(k, v); sessionStorage.setItem('__lsDone', '1'); } window.__mc = 0; addEventListener('modes-changed', () => { window.__mc++; }); }, ls);
  const p = await ctx.newPage(), errs = [], reqs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: |Failed to load resource|favicon|搶先體驗下載/.test(m.text())) errs.push('console: ' + m.text().slice(0, 160)); });
  p.on('request', r => { if (isZb(r.url())) reqs.push({ t: Date.now(), u: r.url() }); });
  return { ctx, p, errs, reqs };
}
const waitBtns = p => p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 150000, polling: 200 });
const jsClick = (p, sel) => p.evaluate(s => document.querySelector(s).click(), sel);
const shot = (p, name) => p.screenshot({ path: path.join(SHOT, name + '.png') });
const zbInfo = p => p.evaluate(() => { const b = document.getElementById('zbBtn'); const vis = [...document.querySelectorAll('#panel .btns.modes > button.mode')].filter(e => !e.hidden).map(e => e.id);
  return { hidden: b.hidden, shown: !b.closest('[hidden]'), tag: !!b.querySelector('.eaTag'), aria: b.getAttribute('aria-disabled'), small: (b.querySelector('small') || {}).textContent, st: window.__ea.st.zbBtn, dis: b.disabled, vis, mc: window.__mc, early: SETTINGS.early }; });
const wheelGo = p => p.evaluate(async () => { const M = window.__mw; if (!M || !document.getElementById('panel').classList.contains('wheel')) return { wheel: false }; const i = M.list.findIndex(b => b.id === 'zbBtn'); if (i < 0) return { wheel: true, inWheel: false, items: M.list.map(b => b.id) };
  M.tgt = i; M.step(0); await new Promise(r => setTimeout(r, 900)); const g = document.getElementById('mwGo'); return { wheel: true, inWheel: true, go: g.textContent, goDis: g.disabled }; });   // V0.3.42 滾輪選單：轉到殭屍，看「開始」鈕
const toMenu = async p => { await jsClick(p, '#tCoop'); await p.waitForFunction(() => !document.getElementById('panel').hidden, null, { timeout: 10000 }); await p.waitForTimeout(400); };

(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  // ①～④ 新玩家（開關預設關）
  { const { ctx, p, errs, reqs } = await ctxOf(b, OLD);
    await p.goto(URL0, { waitUntil: 'load' }); await waitBtns(p); await p.waitForTimeout(4000);
    ok('① 預設 SETTINGS.early＝false', await p.evaluate(() => SETTINGS.early === false));
    ok('① 開場（4 秒）沒有 zombie.js 請求', reqs.length === 0, reqs.length);
    await toMenu(p); await p.waitForTimeout(3000);
    const z0 = await zbInfo(p);
    ok('① 其他模式選單沒有殭屍（按鈕 hidden、不在可見清單、滾輪裡沒有）', z0.hidden && !z0.vis.includes('zbBtn') && !(await p.evaluate(() => (window.__mw ? window.__mw.list : []).some(b => b.id === 'zbBtn'))), z0);
    ok('① 進選單 3 秒後仍沒有 zombie.js 請求', reqs.length === 0, reqs.length);
    await shot(p, 'menu-off');
    await jsClick(p, '#panelBack'); await waitBtns(p); await p.waitForTimeout(600);
    // ② 設定頁
    await jsClick(p, '#tSet');
    await p.waitForFunction(() => !document.getElementById('skSet').hidden, null, { timeout: 5000 });
    const s0 = await p.evaluate(() => { const d = document.getElementById('eaBox'), c = document.getElementById('setEarly'); return { last: d.parentElement.lastElementChild === d, open: d.open, chkVis: c.checkVisibility(), chk: c.checked, sum: d.querySelector('summary').textContent.trim() }; });
    ok('② 搶先體驗摺疊區在設定最下面、預設收起、看不到開關、沒打勾', s0.last && !s0.open && !s0.chkVis && !s0.chk, s0);
    await p.evaluate(() => document.getElementById('eaBox').scrollIntoView({ block: 'end' })); await p.waitForTimeout(300); await shot(p, 'settings-closed');
    await p.click('#eaBox > summary'); await p.waitForTimeout(300);
    const s1 = await p.evaluate(() => { const d = document.getElementById('eaBox'), c = document.getElementById('setEarly'), r = c.getBoundingClientRect(); return { open: d.open, vis: c.checkVisibility(), r: [r.x, r.y, r.width, r.height].map(Math.round), disp: getComputedStyle(c).display, vh: innerHeight, blk: window.__ui.block.last, why: window.__ui.notReady(d.querySelector('summary')) }; });
    ok('② 點「搶先體驗」展開 → 看得到開關', s1.open && s1.vis, s1);
    await p.evaluate(() => document.getElementById('eaBox').scrollIntoView({ block: 'end' })); await p.waitForTimeout(300); await shot(p, 'settings-off');
    const n0 = reqs.length, t0 = Date.now(); await p.click('#setEarly');
    await p.waitForFunction(() => window.__ea.st.zbBtn === 'ok' || window.__ea.st.zbBtn === 'fail', null, { timeout: 30000 }).catch(() => {});
    const z1 = await zbInfo(p);
    ok('② 打開開關 → 才出現 zombie.js 請求、下載完成', n0 === 0 && reqs.length >= 1 && z1.st === 'ok', { before: n0, after: reqs.length, ms: reqs.length ? reqs[0].t - t0 : null, st: z1.st });
    ok('② 打開開關發出 modes-changed（1 次）、設定有存', z1.mc === 1 && await p.evaluate(() => JSON.parse(localStorage.getItem('runeSettings')).early === true), z1.mc);
    await p.waitForTimeout(2200); await shot(p, 'settings-on');
    await jsClick(p, '#skClose'); await waitBtns(p); await p.waitForTimeout(600);
    // ③ 選單
    await toMenu(p);
    const z2 = await zbInfo(p);
    ok('③ 選單出現殭屍、有「搶先」標籤、可以按', !z2.hidden && !z2.dis && z2.tag && z2.aria === 'false' && z2.vis.includes('zbBtn') && !/下載/.test(z2.small), z2);
    const w2 = await wheelGo(p); ok('③ 滾輪選單轉得到殭屍、「開始」可以按', !w2.wheel || (w2.inWheel && w2.go === '開始' && !w2.goDis), w2);
    await p.waitForTimeout(500); await shot(p, 'menu-on');
    // ④ 關掉
    await p.evaluate(() => { const c = document.getElementById('setEarly'); c.checked = false; c.dispatchEvent(new Event('change')); });
    const z3 = await zbInfo(p);
    ok('④ 關掉 → 按鈕藏起來、modes-changed 第 2 次', z3.hidden && !z3.vis.includes('zbBtn') && z3.mc === 2 && !z3.early && !(await p.evaluate(() => (window.__mw ? window.__mw.list : []).some(b => b.id === 'zbBtn'))), z3);
    ok('①～④ 頁面錯誤 0', errs.length === 0, errs.slice(0, 5));
    await ctx.close(); }
  // ⑤⑥⑦ 開關已經存成開的
  { const { ctx, p, errs, reqs } = await ctxOf(b, Object.assign({ runeSettings: JSON.stringify({ early: true }) }, OLD));
    let block = true; await ctx.route(/\/fx3d\/zombie\.js/, r => (block ? r.abort('internetdisconnected') : r.continue()));
    block = false;
    await p.goto(URL0, { waitUntil: 'load' }); await waitBtns(p); await p.waitForTimeout(4000);
    const z0 = await zbInfo(p);
    ok('⑤ 重新整理後開關還是開的；開場 4 秒沒有 zombie.js 請求', z0.early && reqs.length === 0 && z0.st === undefined, { early: z0.early, reqs: reqs.length, st: z0.st });
    // ⑥ 先讓下載失敗
    block = true; await toMenu(p);
    await p.waitForFunction(() => window.__ea.st.zbBtn === 'fail', null, { timeout: 20000 }).catch(() => {});
    const z1 = await zbInfo(p);
    ok('⑤ 進其他模式選單才開始下載（有請求）', reqs.length >= 1, reqs.length);
    ok('⑥ 下載失敗：按鈕顯示白話訊息可重試', z1.st === 'fail' && /下載失敗.*重試/.test(z1.small) && !z1.hidden && !z1.dis, z1);
    const w1 = await wheelGo(p); ok('⑥ 滾輪選單：失敗時「開始」變「重試下載」', !w1.wheel || (w1.inWheel && w1.go === '重試下載' && !w1.goDis), w1); await shot(p, 'menu-fail');
    block = false; await jsClick(p, '#zbBtn'); await p.waitForTimeout(300);   // 網路恢復後按＝重試
    const st1 = await p.evaluate(() => ({ panel: document.getElementById('panel').hidden, on: window.__zb.st().on, btnTxt: document.getElementById('zbBtn').textContent }));
    await p.waitForFunction(() => window.__ea.st.zbBtn === 'ok', null, { timeout: 20000 }).catch(() => {});
    const z2 = await zbInfo(p);
    ok('⑥ 失敗時按按鈕＝重試（不會進模式）；網路恢復後重試成功', !st1.panel && !st1.on && !/載入中/.test(st1.btnTxt) && z2.st === 'ok' && z2.aria === 'false' && !/下載/.test(z2.small), { st1, z2 });
    ok('⑤⑥ modes-changed 沒有亂發（0 次）', z2.mc === 0, z2.mc);
    // ⑦ 真的進殭屍模式
    if (!SKIP_ENTER) {
      await jsClick(p, '#zbBtn');
      let entered = true; try { await p.waitForFunction(() => document.getElementById('panel').hidden && !document.getElementById('phoneCtl').hidden, null, { timeout: 180000 }); } catch (e) { entered = false; }
      try { await p.waitForFunction(() => { const w = document.getElementById('warmBox'); return !w || w.hidden; }, null, { timeout: 300000 }); } catch (e) {}
      await p.waitForTimeout(6000);
      const st = await p.evaluate(() => window.__zb.st());
      ok('⑦ 從選單按殭屍模式進得去（假鏡頭）', entered && st.on && st.alive > 0, { entered, on: st.on, alive: st.alive });
    }
    ok('⑤～⑦ 頁面錯誤 0', errs.length === 0, errs.slice(0, 5));
    await ctx.close(); }
  await b.close(); srv.close();
  console.log(`\n結果：通過 ${res.ok.length}、失敗 ${res.bad.length}`); if (res.bad.length) { console.log(res.bad.join('\n')); process.exitCode = 1; }
})().catch(e => { console.error(e); srv.close(); process.exit(2); });
