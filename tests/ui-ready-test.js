// V0.3.21 UI 就緒閘門測試（使用者：「要避免 UI 顯示前就能按他」；全部的 UI 都檢查）
//   用「真的」滑鼠點擊／觸控點擊／鍵盤（Playwright 的 mouse.click(x,y)、touchscreen.tap、keyboard.press，isTrusted＝true，不等元素可見）：
//   ① 開場按鈕列：按鈕還沒浮出來（opacity 0、.btns 之前）每 100 毫秒點一次「設定」→ 不會打開；Enter 也不會
//   ② .btns 剛加上的第 0～N 毫秒（還在浮上來的轉場）點 → 不會觸發；轉場跑完點 → 會觸發（記下從出現到能按的毫秒數）
//   ③ 關閉中（#title.go）、被白色轉場遮罩（#tFade）蓋住時點 → 不會觸發
//   ④ 程式控制的 .uiwait → 不能按，拿掉 → 馬上能按
//   ⑤ 通用：臨時放一顆 0.6 秒淡入的按鈕，第 0／100／250／400 毫秒點、Enter → 都不觸發；淡入完成點 → 觸發；淡出中點 → 不觸發
//   ⑥ 沒有動畫的 UI（其他模式選單、選畫質面板的「略過」）一出現馬上點就有反應（正常操作沒有變慢）
//   手機 390×844（觸控）、電腦 1280×800（滑鼠）各跑一次；console 錯誤 0。截圖存 docs/experiments/v0321_ui_ready/
// V0.3.22：練習場按鈕（tTest）刪除 → ② 的「兩顆都能按」改量 tSet＋tCam（tCoop 建模好前是隱藏的，不適合量轉場）；
//   ④⑥-b 改成開場 tCoop → 其他模式選單（#panel，沒有動畫）：#panelBack 加 .uiwait 點了沒反應、拿掉馬上能按（回開場）
// 用法：node tests/ui-ready-test.js [port]
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8983), SHOT = path.join(ROOT, 'docs/experiments/v0321_ui_ready');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html');
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Content-Length': d.length, 'Cache-Control': 'no-cache' }); r.end(q.method === 'HEAD' ? undefined : d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
const res = { ok: [], bad: [] };
const vis = (p, sel) => p.evaluate(s => { const e = document.querySelector(s); return !!e && !e.closest('[hidden]') && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0; }, sel);
async function run(kind) {
  const phone = kind === 'phone', tag = phone ? '390x844' : '1280x800';
  const ok = (name, cond, extra) => { const s = `[${tag}] ${name}` + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log(cond ? '✓' : '✗', s); };
  const b = await pw.chromium.launch({ args: ARGS });
  const ctx = await b.newContext(phone ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, userAgent: UA, serviceWorkers: 'block' } : { viewport: { width: 1280, height: 800 }, permissions: ['camera'], serviceWorkers: 'block' });
  const p = await ctx.newPage(), errs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  const ctr = sel => p.evaluate(s => { const r = document.querySelector(s).getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height }; }, sel);
  const tap = async sel => { const c = await ctr(sel); if (phone) await p.touchscreen.tap(c.x, c.y); else await p.mouse.click(c.x, c.y); return c; };
  const blocked = () => p.evaluate(() => window.__ui ? window.__ui.block.n : -1);
  const skOpen = () => p.evaluate(() => !document.getElementById('skills').hidden);

  // ⑥-a 選畫質面板（新玩家一開就跳）：沒有動畫，一出現馬上點「略過」就要有反應
  await p.goto(`http://127.0.0.1:${PORT}/index.html`, { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__runeOK && window.__ui && !document.getElementById('qPick').hidden, null, { timeout: 120000, polling: 50 });
  await tap('#qpSkip'); await p.waitForTimeout(150);
  ok('⑥ 選畫質面板一出現馬上點「略過」→ 有反應（沒有動畫的 UI 不延遲）', await p.evaluate(() => document.getElementById('qPick').hidden));

  // ① 按鈕還沒浮出來（.btns 之前）：每 100 毫秒點「設定」、按 Enter
  let pre = 0, opened = false, triedKey = false; const n0 = await blocked();
  for (let t = 0; t < 300; t++) {
    const st = await p.evaluate(() => { const T = document.getElementById('title'); return { btns: T.classList.contains('btns'), hidden: T.hidden }; });
    if (st.btns || st.hidden) break;
    const c = await ctr('#tSet'); if (c.w > 0) { if (phone) await p.touchscreen.tap(c.x, c.y); else await p.mouse.click(c.x, c.y); pre++; }
    if (!triedKey && c.w > 0) { await p.evaluate(() => document.getElementById('tSet').focus()); await p.keyboard.press('Enter'); await p.keyboard.press(' '); triedKey = true; }
    if (await skOpen()) { opened = true; break; }
    await p.waitForTimeout(100);
  }
  if (pre === 0) await p.screenshot({ path: path.join(SHOT, `${kind}-0-noclick.png`) });
  ok('① 開場按鈕浮出來之前點「設定」（含 Enter、空白鍵）→ 不會打開', !opened, { pre, opened, triedKey, blocked: (await blocked()) - n0 });
  await p.screenshot({ path: path.join(SHOT, `${kind}-1-before.png`) });

  // ② 重播一次「按鈕浮出來」（跟開場一樣：拿掉 .btns 等按鈕消失，再加回 .btns），第 0／150／300／500 毫秒點 → 不觸發；轉場跑完點 → 觸發
  await p.waitForFunction(() => document.getElementById('title').classList.contains('btns'), null, { timeout: 60000, polling: 200 });
  await p.evaluate(() => document.getElementById('title').classList.remove('btns'));
  await p.waitForFunction(() => +getComputedStyle(document.getElementById('tSet')).opacity < 0.01, null, { timeout: 10000, polling: 100 });
  const g0 = await blocked(); await tap('#tSet'); await p.waitForTimeout(150);
  ok('① 按鈕收起來（看不到）時點「設定」→ 不會打開', !(await skOpen()) && (await blocked()) > g0, await p.evaluate(() => window.__ui.block.last));
  await p.evaluate(() => { document.getElementById('title').classList.add('btns'); const t0 = window.__btnsT = performance.now(); window.__btnsReady = 0; const f = () => { if (!window.__ui.notReady(document.getElementById('tSet')) && !window.__ui.notReady(document.getElementById('tCam'))) window.__btnsReady = performance.now() - t0; else requestAnimationFrame(f); }; requestAnimationFrame(f); });   // 頁面裡每一格量一次：第一次兩顆都能按的時間
  let early = 0, earlyOpen = false; const early0 = await blocked(), ew = [];
  for (const ms of [0, 150, 300, 500]) { await p.waitForFunction(m => performance.now() - window.__btnsT >= m, ms, { polling: 'raf' }); const why = await p.evaluate(() => window.__ui.notReady(document.getElementById('tSet'))); ew.push([await p.evaluate(() => Math.round(performance.now() - window.__btnsT)), why]); if (!why) break; await tap('#tSet'); early++; if (await skOpen()) { earlyOpen = true; break; } }
  await p.screenshot({ path: path.join(SHOT, `${kind}-2-floating.png`) });
  ok('② 按鈕剛浮出來（轉場中）點「設定」→ 不會打開', early >= 2 && !earlyOpen && (await blocked()) - early0 >= early, { early, earlyOpen, ew });
  await p.waitForFunction(() => !window.__ui.notReady(document.getElementById('tSet')) && !window.__ui.notReady(document.getElementById('tCam')), null, { timeout: 10000, polling: 'raf' });
  const readyMs = await p.evaluate(() => Math.round(window.__btnsReady));
  const frameMs = await p.evaluate(() => new Promise(r => { let n = 0; const t0 = performance.now(); const f = () => { if (++n >= 10) r((performance.now() - t0) / 10); else requestAnimationFrame(f); }; requestAnimationFrame(f); }));   // 無頭 swiftshader 每一格多久（轉場進度每格才更新一次）
  const opR = await p.evaluate(() => +getComputedStyle(document.getElementById('tSet')).opacity);
  ok('② 轉場跑完就開放（不另外加長：≤ 延遲 0.66＋轉場 0.9 秒＋3 格畫面的誤差；開放時不透明度 ≥ 0.9）', readyMs <= 1560 + 3 * frameMs + 150 && opR >= 0.9, { readyMs, frameMs: Math.round(frameMs), opR });
  await p.screenshot({ path: path.join(SHOT, `${kind}-3-ready.png`) });
  // ③ 遮罩蓋住、關閉中
  await p.evaluate(() => { const f = document.getElementById('stFade'); f.style.transition = 'none'; f.style.opacity = 1; });   // 劇情的白色轉場遮罩（z 9）；開場的 #tFade 每一格都被開場動畫重設，測試改用這一層，判斷是同一段程式
  const covWhy = await p.evaluate(() => window.__ui.notReady(document.getElementById('tSet')));
  await tap('#tSet'); await p.waitForTimeout(150); const cov = await skOpen();
  await p.evaluate(() => { const f = document.getElementById('stFade'); f.style.opacity = 0; void f.offsetWidth; f.style.transition = ''; });
  ok('③ 白色轉場遮罩蓋住時點 → 不會打開', !cov, { covWhy, last: await p.evaluate(() => window.__ui.block.last) });
  if (cov) { await p.evaluate(() => document.getElementById('skClose').click()); await p.waitForTimeout(800); }
  await p.evaluate(() => document.getElementById('title').classList.add('go'));
  const tsetC = await ctr('#tSet'); if (phone) await p.touchscreen.tap(tsetC.x, tsetC.y); else await p.mouse.click(tsetC.x, tsetC.y); await p.waitForTimeout(150); const goOpen = await skOpen();
  await p.evaluate(() => document.getElementById('title').classList.remove('go'));
  ok('③ 關閉中（#title.go）點 → 不會打開', !goOpen);
  // ② 準備好之後點 → 會打開；鍵盤也可以
  await tap('#tSet'); await p.waitForTimeout(400);
  ok('② 轉場完成後點「設定」→ 打開', await skOpen());
  await tap('#skClose'); await p.waitForTimeout(800);
  await p.waitForFunction(() => !window.__ui.notReady(document.getElementById('tSet')), null, { timeout: 10000, polling: 100 }).catch(() => {});
  await p.evaluate(() => document.getElementById('tSet').focus()); await p.keyboard.press('Enter'); await p.waitForTimeout(400);
  ok('② 準備好之後鍵盤 Enter 也能按', await skOpen());
  await p.evaluate(() => document.getElementById('skClose').click()); await p.waitForTimeout(800);

  // ⑥-b 其他模式選單（V0.3.22 取代練習場）：沒有動畫的選單，一出現馬上點就有反應；④ .uiwait
  await p.waitForFunction(() => !document.getElementById('title').classList.contains('early') && !window.__ui.notReady(document.getElementById('tCoop')), null, { timeout: 120000, polling: 100 }).catch(() => {});
  await tap('#tCoop');
  await p.waitForFunction(() => !document.getElementById('panel').hidden, null, { timeout: 5000, polling: 'raf' });
  await p.evaluate(() => document.getElementById('panelBack').classList.add('uiwait'));
  await tap('#panelBack'); await p.waitForTimeout(200);
  ok('④ .uiwait（程式控制「還不能按」）→ 點了沒反應', await vis(p, '#panel') && !(await vis(p, '#tBtns')));
  await p.evaluate(() => document.getElementById('panelBack').classList.remove('uiwait'));
  await tap('#panelBack'); await p.waitForTimeout(50);
  ok('④⑥ 拿掉 .uiwait 馬上能按（其他模式選單沒有動畫，不延遲；回開場）', !(await vis(p, '#panel')) && !(await p.evaluate(() => document.getElementById('title').hidden)));
  await p.waitForTimeout(800);

  // ⑤ 通用：0.6 秒淡入的臨時按鈕
  await p.evaluate(() => { const bt = document.createElement('button'); bt.id = 'uiProbe'; bt.textContent = '測試按鈕'; bt.style.cssText = 'position:fixed;left:50%;top:40%;transform:translate(-50%,0);z-index:60;min-height:60px;width:200px;opacity:0;transition:opacity 2s linear'; bt.onclick = () => { window.__probe = (window.__probe || 0) + 1; }; document.body.appendChild(bt); window.__probe = 0; void bt.offsetWidth; bt.style.opacity = 1; window.__probeT = performance.now(); });
  const hits = [];
  for (const ms of [0, 100, 250, 400]) { await p.waitForFunction(m => performance.now() - window.__probeT >= m, ms, { polling: 'raf' }); const t = await p.evaluate(() => performance.now() - window.__probeT); const why = await p.evaluate(() => window.__ui.notReady(document.getElementById('uiProbe'))); if (!why) break; const h0 = await p.evaluate(() => window.__probe); await tap('#uiProbe'); hits.push([Math.round(t), why, (await p.evaluate(() => window.__probe)) - h0]); }
  ok('⑤ 淡入中的按鈕（2 秒淡入）：第 0／100／250／400 毫秒點 → 都不觸發', hits.length >= 4 && hits.every(h => h[2] === 0), { hits });
  await p.evaluate(() => { const bt = document.getElementById('uiProbe'); bt.style.transition = 'none'; bt.style.opacity = 0; void bt.offsetWidth; bt.style.transition = 'opacity 2s linear'; bt.style.opacity = 1; window.__probeT = performance.now(); bt.focus(); });
  const kWhy = await p.evaluate(() => window.__ui.notReady(document.getElementById('uiProbe'))); const k0 = await p.evaluate(() => window.__probe); await p.keyboard.press('Enter');
  const kHit = (await p.evaluate(() => window.__probe)) - k0;
  ok('⑤ 淡入中的按鈕按 Enter → 不觸發', !!kWhy && kHit === 0, { kWhy, kHit });
  await p.waitForFunction(() => !window.__ui.notReady(document.getElementById('uiProbe')), null, { timeout: 3000, polling: 'raf' });
  const rdy = await p.evaluate(() => Math.round(performance.now() - window.__probeT));
  await p.evaluate(() => { window.__probe = 0; }); await tap('#uiProbe'); await p.waitForTimeout(100);
  const pAfter = await p.evaluate(() => window.__probe);
  ok('⑤ 淡入完成後點 → 觸發（2 秒線性淡入：不透明度到 0.9＝1.8 秒就開放，≤ 2.3 秒或 1.8 秒＋3 格）', pAfter === 1 && rdy <= Math.max(2300, 1800 + 3 * frameMs + 150), { rdy, pAfter, frameMs: Math.round(frameMs) });   // V0.3.22：無頭 swiftshader 一格可能 160ms，跟 ② 一樣容許 3 格誤差
  const before = await p.evaluate(() => { const bt = document.getElementById('uiProbe'); bt.style.transition = 'opacity .8s'; bt.style.opacity = 0; return window.__probe; });
  await p.waitForTimeout(120); await tap('#uiProbe'); await p.waitForTimeout(100);
  ok('⑤ 淡出中（關閉中）點 → 不觸發', (await p.evaluate(() => window.__probe)) === before);
  await p.evaluate(() => document.getElementById('uiProbe').remove());
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await b.close();
}
(async () => {
  for (const k of ['phone', 'desktop']) await run(k).catch(e => { res.bad.push(`[${k}] 例外：` + e.message.split('\n')[0]); console.log('✗ 例外', e.message); });
  srv.close(); console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); if (res.bad.length) console.log(res.bad.join('\n'));
  process.exit(res.bad.length ? 1 : 0);
})();
