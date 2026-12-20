// V0.3.24 起：「連線模式」搬回開場（開始遊戲｜連線模式｜其他模式｜鏡頭模式｜設定），其他模式選單沒有連機；連線大廳返回回開場。
// V0.3.22 介面測試：開場「連線模式」改名「其他模式」，按下去開完整模式選單（連機和所有模式都在裡面）；連機返回回這個選單、返回回開場；V0.3.22 練習場按鈕刪除（練習版搬到其他模式選單）。
// 用法：node tests/ui-v0322-test.js [port] [phone|desktop|both]   截圖存 docs/experiments/ui_v0322/
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8972), WHICH = process.argv[3] || 'both', SHOT = path.join(ROOT, 'docs/experiments/ui_v0322');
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
  const vis = sel => p.evaluate(s => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); return getComputedStyle(e).display !== 'none' && r.width > 0 && r.height > 0 && !e.closest('[hidden]'); }, sel);
  const shot = n => p.screenshot({ path: path.join(SHOT, `${kind}-${n}.png`) });
  const click = sel => p.evaluate(s => document.querySelector(s).click(), sel);
  const pick = async id => { await p.evaluate(i => { const M = window.__mw; M.step(M.list.findIndex(b => b.id === i) - M.idx); }, id); await p.waitForTimeout(800); await p.locator('#mwGo').click({ force: true }); };   // 滾輪轉到那一格、按「開始」
  await p.goto(`http://127.0.0.1:${PORT}/index.html`, { waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 120000 });
  for (let t = 0; t < 40 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
  if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await click('#qpSkip'); await p.waitForTimeout(300); }
  await p.waitForTimeout(1500);
  const order = await p.evaluate(() => [...document.querySelectorAll('#tBtns button:not([hidden])')].map(x => x.id + ':' + x.textContent));
  ok('開場按鈕順序與文字（2026-12-20：設定移到左下角，不在按鈕列）', order.join() === 'tStart:開始遊戲,tNet:連線模式,tCoop:其他模式,tCam:鏡頭模式' && (await p.evaluate(() => !document.getElementById('tSet').closest('#tBtns') && /設定/.test(document.getElementById('tSet').textContent))), order);
  await shot('1-title');
  await p.locator('#tCoop').click({ force: true }); await p.waitForTimeout(1200);
  ok('按其他模式 → 開場收起', !(await vis('#tBtns')));
  ok('完整模式選單出現', await vis('#panel'));
  // 2026-12-20 其他模式改成滾輪：外面已經有的（鏡頭、劇情）不放進來；格子是 #mwView .mwItem（data-for＝原按鈕 id）
  const wheel = await p.evaluate(() => [...document.querySelectorAll('#mwView .mwItem')].map(e => e.dataset.for));
  for (const i of ['arBtn', 'vrBtn', 'sbBtn', 'yjBtn']) ok('滾輪裡有 ' + i, wheel.includes(i));
  for (const i of ['camBtn', 'storyBtn']) ok('滾輪裡沒有 ' + i + '（開場外面已經有）', !wheel.includes(i));
  ok('選單裡有 panelBack', await vis('#panelBack'));
  ok('其他模式選單裡沒有連機', !(await vis('#coopBtn')));
  ok('練習場選單沒跳出來', !(await vis('#prPick')));
  await shot('2-other');
  await p.locator('#panelBack').click({ force: true }); await p.waitForTimeout(1500);
  ok('返回 → 回開場', await vis('#tBtns') && !(await vis('#panel')));
  await p.waitForTimeout(1500); await p.locator('#tNet').click({ force: true }); await p.waitForTimeout(800);
  ok('開場連線模式 → 連機大廳出現', await vis('#coopLobby') && !(await vis('#tBtns'))); await shot('3-coop');
  await p.locator('#coopBack').click({ force: true }); await p.waitForTimeout(1500);
  ok('連機返回 → 回開場', await vis('#tBtns') && !(await vis('#coopLobby')) && !(await vis('#panel')));
  await p.waitForTimeout(1500);
  ok('開場沒有練習場按鈕', !(await p.evaluate(() => !!document.getElementById('tTest'))));
  // 練習版：從其他模式選單開（假鏡頭），要進森林、練習版 UI 出現；結束回其他模式選單
  await p.locator('#tCoop').click({ force: true }); await p.waitForTimeout(1200);
  await pick('sbBtn');
  try { await p.waitForFunction(() => { const b = document.getElementById('sbBar'); return b && !b.hidden; }, null, { timeout: 120000 }); ok('練習版進森林（練習版工具列出現）', true); } catch (e) { ok('練習版進森林（練習版工具列出現）', false, await p.evaluate(() => document.getElementById('msg').textContent)); }
  await p.waitForTimeout(2500); await shot('4-sandbox');
  ok('選單按鈕文字還原', (await p.evaluate(() => document.getElementById('sbBtn').textContent)).includes('練習版'));
  await click('#endBtn'); await p.waitForTimeout(2000);
  ok('結束練習版 → 回其他模式選單', await vis('#panel') && !(await vis('#prPick')) && !(await vis('#tBtns')));
  ok('練習版工具列收起', !(await vis('#sbBar')));
  const st = await p.evaluate(() => ['panel','prPick','title','coopLobby','phoneCtl','sbBar','skPanel'].map(i => { const e = document.getElementById(i); return i + ':' + (e ? (e.hidden ? 'h' : 'v') : '-'); }).join(' ')); ok('（狀態）' + st, true);
  if (!(await vis('#mWheel'))) { await b.close(); return res; }
  // 之後按 VR 森林模式不能變成練習版
  await pick('vrBtn');
  try { await p.waitForFunction(() => document.getElementById('panel').hidden && !document.getElementById('phoneCtl').hidden, null, { timeout: 120000 }); await p.waitForTimeout(2500); ok('VR 森林模式不是練習版（沒有練習版工具列）', !(await vis('#sbBar'))); } catch (e) { ok('VR 森林模式開得起來', false); }
  await click('#endBtn'); await p.waitForTimeout(1500);
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await b.close(); return res;
}
(async () => { const out = [];
  for (const k of (WHICH === 'both' ? ['phone', 'desktop'] : [WHICH])) out.push(await run(k));
  for (const r of out) { console.log(`== ${r.kind}：通過 ${r.ok.length}，失敗 ${r.bad.length}`); r.bad.forEach(x => console.log('  ✗ ' + x)); r.ok.filter(x => x.startsWith('（狀態）')).forEach(x => console.log('  ' + x)); }
  srv.close(); process.exit(out.some(r => r.bad.length) ? 1 : 0); })();
