// V0.3.22 載入順序測試：招式特效模組全部下載完，才開始抓任何建模（.glb、forest2／avatar／town／chars 模組）。
// 用法：node tests/load-order-v0322-test.js [port] [phone|desktop|both]
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8973), WHICH = process.argv[3] || 'both', SHOT = path.join(ROOT, 'docs/experiments/ui_v0322');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
async function run(kind) {
  const b = await pw.chromium.launch({ args: ARGS });
  const phone = kind === 'phone';
  const ctx = await b.newContext(phone ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36' }
    : { viewport: { width: 1280, height: 800 }, permissions: ['camera'], serviceWorkers: 'block' });
  const p = await ctx.newPage(), errs = [], res = { kind, ok: [], bad: [] };
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  const ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); };
  const t0 = Date.now(), FX = /fx3d\/(fxq\/|fx1\/|fx2\/|classic\/)?(fire|ice|thunder|wind|earth|fusion|storm|stance|seal|dome|dual2)\.js/, MODEL = /\.glb(\?|$)|fx3d\/(forest2|avatar|town|chars)\.js/;
  const fxDone = [], modelReq = [];
  p.on('requestfinished', r => { const u = r.url(); if (FX.test(u)) fxDone.push([Date.now() - t0, u.split('/').slice(-2).join('/').split('?')[0]]); });
  p.on('requestfailed', r => { const u = r.url(); if (FX.test(u)) fxDone.push([Date.now() - t0, 'FAIL ' + u]); });
  p.on('request', r => { const u = r.url(); if (MODEL.test(u)) modelReq.push([Date.now() - t0, u.split('/').slice(-2).join('/').split('?')[0]]); });
  await p.goto(`http://127.0.0.1:${PORT}/index.html`, { waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 120000 });
  await p.waitForTimeout(3000);
  // 用頁面自己的 Performance 紀錄（Playwright 的網路事件回報有延遲，不準）
  const pf = await p.evaluate(() => { const E = performance.getEntriesByType('resource'), fx = E.filter(e => /fx3d\/fxq\/(fire|ice|thunder|wind|earth|fusion|storm|stance|seal|dome|dual2)\.js/.test(e.name)), md = E.filter(e => /\.glb(\?|$)|fx3d\/(forest2|avatar|town|chars)\.js/.test(e.name));
    const nm = e => e.name.split('/').slice(-2).join('/').split('?')[0];
    return { ready: globalThis.__fxReadyT, fxEnd: Math.round(Math.max(...fx.map(e => e.responseEnd))), fxN: fx.length, mStart: Math.round(Math.min(...md.map(e => e.startTime))), first: md.sort((a, b) => a.startTime - b.startTime).slice(0, 4).map(e => Math.round(e.startTime) + ' ' + nm(e)) }; });
  ok('特效模組（目前畫質那一套）載到', pf.fxN >= 11, pf.fxN);
  ok('第一個建模請求在特效全部載完之後', pf.mStart >= pf.fxEnd && pf.mStart >= pf.ready, pf);
  ok('開場出現', await p.evaluate(() => document.getElementById('title').classList.contains('btns')));
  // 先玩鏡頭模式：把開場建模（town.js）拖慢 8 秒 → 特效載完應該先只出「鏡頭模式」「設定」，按鏡頭模式能玩；開場好了其他按鈕再出來
  await p.close();
  const p2 = await ctx.newPage(); p2.on('pageerror', e => errs.push('p2 pageerror: ' + e.message));
  await p2.route(/fx3d\/town\.js/, async r => { await new Promise(z => setTimeout(z, 8000)); r.continue(); });
  const vis2 = sel => p2.evaluate(s => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); return getComputedStyle(e).display !== 'none' && r.width > 0 && r.height > 0 && !e.closest('[hidden]'); }, sel);
  await p2.addInitScript(() => { window.__cls = []; addEventListener('DOMContentLoaded', () => { const t = document.getElementById('title'); new MutationObserver(() => window.__cls.push(Math.round(performance.now()) + ' ' + t.className + (t.hidden ? ' H' : ''))).observe(t, { attributes: true }); }); });
  await p2.goto(`http://127.0.0.1:${PORT}/index.html`, { waitUntil: 'load' });
  await p2.waitForFunction(() => document.getElementById('title').classList.contains('btns'), null, { timeout: 60000 });
  if (!(await p2.evaluate(() => document.getElementById('qPick').hidden))) { await p2.evaluate(() => document.getElementById('qpSkip').click()); await p2.waitForTimeout(300); }
  const tEarly = await p2.evaluate(() => Math.round(performance.now()));
  ok('開場建模還沒好：只出鏡頭模式＋設定', (await vis2('#tCam')) && (await vis2('#tSet')) && !(await vis2('#tStart')) && !(await vis2('#tNet')) && !(await vis2('#tCoop')), { t: tEarly, cls: await p2.evaluate(() => window.__cls), ready: await p2.evaluate(() => globalThis.__fxReadyT) });
  await p2.screenshot({ path: path.join(SHOT, `${kind}-5-early.png`) });
  await p2.waitForTimeout(1200); await p2.locator('#tCam').click({ force: true });
  try { await p2.waitForFunction(() => !document.getElementById('phoneCtl').hidden, null, { timeout: 120000 }); ok('建模還在載也能進鏡頭模式', true); } catch (e) { ok('建模還在載也能進鏡頭模式', false, await p2.evaluate(() => document.getElementById('tMsg').textContent + '|' + document.getElementById('msg').textContent)); }
  await p2.waitForTimeout(1500); await p2.screenshot({ path: path.join(SHOT, `${kind}-6-cam.png`) });
  await p2.evaluate(() => document.getElementById('endBtn').click());
  await p2.waitForFunction(() => !document.getElementById('title').hidden, null, { timeout: 20000 }).catch(() => {});
  try { await p2.waitForFunction(() => { const e = document.getElementById('tStart'); return getComputedStyle(e).display !== 'none' && !document.getElementById('title').hidden; }, null, { timeout: 60000 }); ok('開場好了 → 開始遊戲、連線模式、其他模式出現', (await vis2('#tCoop')) && (await vis2('#tNet'))); } catch (e) { ok('開場好了 → 開始遊戲、其他模式出現', false); }
  await p2.waitForTimeout(1500); await p2.screenshot({ path: path.join(SHOT, `${kind}-7-late.png`) });
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await b.close(); return res;
}
(async () => { const out = [];
  for (const k of (WHICH === 'both' ? ['phone', 'desktop'] : [WHICH])) out.push(await run(k));
  for (const r of out) { console.log(`== ${r.kind}：通過 ${r.ok.length}，失敗 ${r.bad.length}`); r.bad.forEach(x => console.log('  ✗ ' + x)); r.ok.forEach(x => console.log('  ✓ ' + x)); }
  srv.close(); process.exit(out.some(r => r.bad.length) ? 1 : 0); })();
