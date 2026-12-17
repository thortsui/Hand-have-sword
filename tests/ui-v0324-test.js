// V0.3.24 介面測試（三件小 UI）：
//   A. 「連線模式」搬回開場：開始遊戲｜連線模式｜其他模式｜鏡頭模式｜設定；其他模式選單沒有連機；連線大廳返回回開場；
//      五顆按鈕在手機直 390×844、手機橫 844×390、電腦 1280×800 都在畫面內、不互相重疊；uiGuard：連線模式還在浮上來時點不會開
//   B. 劇情「跳過前半段」：第一～三幕右上角有按鈕，按下直接跳到第四幕（森林防守）前；前半段狀態補齊（27 歲、rew 0、森林、門口音樂盒、時鐘收掉）
//   C. 「往下看魔法書 ↓」：低頭真的看到書之後不再出現，存 localStorage（runeBookSeen），重新開頁也不出現
// 用法：node tests/ui-v0324-test.js [port]   截圖存 docs/experiments/ui_v0324/
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8941), SHOT = path.join(ROOT, 'docs/experiments/ui_v0324');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
const res = { ok: [], bad: [] };
const mkOk = tag => (name, cond, extra) => { const s = `[${tag}] ${name}` + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log(cond ? '✓' : '✗', s); };
const visF = p => sel => p.evaluate(s => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); return getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden' && r.width > 0 && r.height > 0 && !e.closest('[hidden]'); }, sel);
const VIEWS = { portrait: { width: 390, height: 844, phone: true }, landscape: { width: 844, height: 390, phone: true }, desktop: { width: 1280, height: 800, phone: false } };
const ctxOpt = v => v.phone ? { viewport: { width: v.width, height: v.height }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, userAgent: UA, serviceWorkers: 'block' } : { viewport: { width: v.width, height: v.height }, permissions: ['camera'], serviceWorkers: 'block' };

// ---------- A. 開場 ----------
async function runTitle(kind) {
  const V = VIEWS[kind], ok = mkOk(kind), b = await pw.chromium.launch({ args: ARGS }), ctx = await b.newContext(ctxOpt(V)), p = await ctx.newPage(), errs = [], vis = visF(p);
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  const tap = async sel => { const c = await p.evaluate(s => { const e = document.querySelector(s); e.scrollIntoView({ block: "center" }); const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; }, sel); if (V.phone) await p.touchscreen.tap(c.x, c.y); else await p.mouse.click(c.x, c.y); };
  await p.goto(`http://127.0.0.1:${PORT}/index.html`, { waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 120000 });
  for (let t = 0; t < 40 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
  if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await p.evaluate(() => document.getElementById('qpSkip').click()); await p.waitForTimeout(300); }
  await p.waitForFunction(() => !document.getElementById('title').classList.contains('early') && !window.__ui.notReady(document.getElementById('tNet')), null, { timeout: 120000, polling: 100 }).catch(() => {});
  await p.waitForTimeout(800);
  const order = await p.evaluate(() => [...document.querySelectorAll('#tBtns button:not([hidden])')].map(x => x.id + ':' + x.textContent));
  ok('開場按鈕：開始遊戲｜連線模式｜其他模式｜鏡頭模式｜設定', order.join() === 'tStart:開始遊戲,tNet:連線模式,tCoop:其他模式,tCam:鏡頭模式,tSet:設定', order);
  const lay = await p.evaluate(() => { const ids = ['tStart', 'tNet', 'tCoop', 'tCam', 'tSet'], R = ids.map(i => document.getElementById(i).getBoundingClientRect()), h1 = document.querySelector('#title h1').getBoundingClientRect(), q = document.getElementById('tQual'), qr = q && !q.hidden ? q.getBoundingClientRect() : null;
    const inside = R.every(r => r.left >= 0 && r.top >= 0 && r.right <= innerWidth + 0.5 && r.bottom <= innerHeight + 0.5 && r.width > 0);
    const ov = (a, c) => a.left < c.right - 1 && c.left < a.right - 1 && a.top < c.bottom - 1 && c.top < a.bottom - 1; let pairs = [];
    for (let i = 0; i < R.length; i++) { for (let j = i + 1; j < R.length; j++) if (ov(R[i], R[j])) pairs.push(ids[i] + '/' + ids[j]); if (ov(R[i], h1)) pairs.push(ids[i] + '/h1'); if (qr && ov(R[i], qr)) pairs.push(ids[i] + '/tQual'); }
    return { inside, pairs, minH: Math.round(Math.min(...R.map(r => r.height))), rects: R.map(r => [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)]) }; });
  ok('五顆按鈕都在畫面內、不重疊（含標題、畫質鈕）、高 ≥44', lay.inside && !lay.pairs.length && lay.minH >= 44, lay);
  await p.screenshot({ path: path.join(SHOT, `${kind}-1-title.png`) });
  // uiGuard：重播浮上來，第 0 毫秒真的點「連線模式」→ 不開大廳
  await p.evaluate(() => document.getElementById('title').classList.remove('btns'));
  await p.waitForFunction(() => +getComputedStyle(document.getElementById('tNet')).opacity < 0.01, null, { timeout: 10000, polling: 100 });
  await p.evaluate(() => document.getElementById('title').classList.add('btns'));
  const why = await p.evaluate(() => window.__ui.notReady(document.getElementById('tNet'))); await tap('#tNet'); await p.waitForTimeout(200);
  ok('uiGuard：連線模式還在浮上來時點 → 不開大廳', !!why && !(await vis('#coopLobby')), { why });
  await p.waitForFunction(() => !window.__ui.notReady(document.getElementById('tNet')), null, { timeout: 10000, polling: 100 });
  await tap('#tNet'); await p.waitForTimeout(800);
  ok('開場「連線模式」→ 連機大廳（開場收起）', (await vis('#coopLobby')) && !(await vis('#tBtns')) && !(await vis('#panel')));
  await p.screenshot({ path: path.join(SHOT, `${kind}-2-lobby.png`) });
  await tap('#coopBack'); await p.waitForTimeout(1500);
  ok('連機大廳「返回」→ 回開場（不是其他模式選單）', (await vis('#tBtns')) && !(await vis('#coopLobby')) && !(await vis('#panel')));
  await p.waitForFunction(() => !window.__ui.notReady(document.getElementById('tCoop')), null, { timeout: 10000, polling: 100 }).catch(() => {});
  await tap('#tCoop'); await p.waitForTimeout(800);
  ok('其他模式選單出現、裡面沒有連機', (await vis('#panel')) && !(await vis('#coopBtn')) && (await vis('#storyBtn')));
  await p.screenshot({ path: path.join(SHOT, `${kind}-3-other.png`) });
  await tap('#panelBack'); await p.waitForTimeout(1200);
  ok('其他模式返回 → 開場', await vis('#tBtns'));
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await b.close();
}
// 沒有開場（?notitle）：舊主選單還是要有連機
async function runNoTitle() {
  const ok = mkOk('notitle'), b = await pw.chromium.launch({ args: ARGS }), p = await (await b.newContext(ctxOpt(VIEWS.desktop))).newPage(), vis = visF(p);
  await p.goto(`http://127.0.0.1:${PORT}/index.html?notitle`, { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK, null, { timeout: 120000 });
  await p.waitForTimeout(1500); if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await p.evaluate(() => document.getElementById('qpSkip').click()); await p.waitForTimeout(300); }
  ok('?notitle 主選單還有連機模式', await vis('#coopBtn'));
  await b.close();
}

// ---------- B／C. 劇情（?sim） ----------
async function storyPage(ctx) {
  const p = await ctx.newPage(), errs = []; p.on('pageerror', e => errs.push('pageerror: ' + e.message));
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim`, { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await p.waitForTimeout(3000);
  await p.evaluate(() => { __sim.vr(true); __sim.step(); document.getElementById('panel').hidden = true; }); await p.waitForTimeout(1500);
  await p.evaluate(() => __sim.story('start'));
  for (let k = 0; k < 120; k++) { if ((await p.evaluate(() => __sim.story())).on) break; await p.waitForTimeout(250); }
  return { p, errs };
}
async function runSkip() {
  const ok = mkOk('story-skip'), b = await pw.chromium.launch({ args: ARGS }), ctx = await b.newContext(ctxOpt(VIEWS.portrait));
  const { p, errs } = await storyPage(ctx), vis = visF(p), D = s => p.evaluate(x => __sim.dbg(x), s);
  ok('劇情開始', (await p.evaluate(() => __sim.story())).on);
  const j = await D('stHalfEnd()'), jt = await D('STORY.steps[stHalfEnd()].t');
  ok('前半段終點＝第四幕標題（下一步是 battle）', /^第四幕/.test(jt) && (await D(`STORY.steps[${j} + 1].k`)) === 'battle', { j, jt });
  await p.waitForTimeout(1500);
  ok('第一幕：右上角有「跳過前半段」、也有「跳過這段」', (await vis('#stSkipHalf')) && (await vis('#stSkip')));
  const r = await p.evaluate(() => { const a = document.getElementById('stSkipHalf').getBoundingClientRect(), c = document.getElementById('stSkip').getBoundingClientRect(), s = document.getElementById('stSay').getBoundingClientRect();
    const ov = (x, y) => x.left < y.right && y.left < x.right && x.top < y.bottom && y.top < x.bottom; return { inV: a.right <= innerWidth && a.top >= 0, ovSkip: ov(a, c), ovSay: ov(a, s), topRight: a.left > innerWidth / 2 && a.bottom < innerHeight * 0.2, h: Math.round(a.height) }; });
  ok('按鈕在右上、不蓋到「跳過這段」和對話框', r.inV && !r.ovSkip && !r.ovSay && r.topRight, r);
  await p.screenshot({ path: path.join(SHOT, 'story-1-act1.png') });
  // 前半段中間（回溯時鐘）按
  const ck = await D("STORY.steps.findIndex(x => x.k === 'clock')"); await p.evaluate(n => __sim.story({ go: n }), ck); await p.waitForTimeout(800);
  ok('（到回溯時鐘）時鐘出現', (await p.evaluate(() => __sim.story())).clock);
  await p.screenshot({ path: path.join(SHOT, 'story-2-clock.png') });
  await p.locator('#stSkipHalf').click(); await p.waitForTimeout(300);
  const s = await D('({ i: STORY.i, age: STORY.age, rew: STORY.rew, env: STORY.env, clock: !!STORY.clock, clockH: ST_UI.clock.hidden, third: !!STORY.third, door: !!STORY.town, gate: STORY.gate && STORY.gate.root.visible, guard: !(STORY.gate.guard && STORY.gate.guard.obj.visible), half: ST_UI.skipHalf.hidden, book: BOOK.on, skipped: STORY.skipped })');
  ok('按下 → 跳到第四幕前、狀態補齊（27 歲、rew 0、森林、城門、時鐘收掉、守衛不在、按鈕收起）', s.i === j && s.age === 27 && s.rew === 0 && s.env === 'forest' && !s.clock && s.clockH && !s.third && s.gate && s.guard && s.half, s);
  for (let k = 0; k < 40 && (await p.evaluate(() => __sim.story())).k !== 'battle'; k++) await p.waitForTimeout(250);
  await p.waitForTimeout(1500);
  const bt = await p.evaluate(() => __sim.story());
  ok('接著進入森林防守（battle、冰牆、計時器）', bt.k === 'battle' && bt.bt > 0 && (await vis('#stTimer')), bt);
  ok('第四幕之後沒有「跳過前半段」', !(await vis('#stSkipHalf')));
  await p.screenshot({ path: path.join(SHOT, 'story-3-battle.png') });
  // 從最開頭按也一樣
  await p.evaluate(() => __sim.story({ go: 0 })); await p.waitForTimeout(500); await p.locator('#stSkipHalf').click(); await p.waitForTimeout(300);
  ok('從第一幕開頭按 → 也到第四幕前', (await D('STORY.i')) === j && (await D('STORY.age')) === 27);
  ok('console／頁面錯誤 0', errs.length === 0, errs.slice(0, 5));
  await b.close();
}
async function runLook() {
  const ok = mkOk('story-look'), b = await pw.chromium.launch({ args: ARGS }), ctx = await b.newContext(ctxOpt(VIEWS.portrait));
  let { p, errs } = await storyPage(ctx); let vis = visF(p); const D = s => p.evaluate(x => __sim.dbg(x), s);
  ok('一開始 localStorage 沒有 runeBookSeen', (await p.evaluate(() => localStorage.getItem('runeBookSeen'))) === null);
  const ti = await D("STORY.steps.findIndex(x => x.k === 'task')"); await p.evaluate(n => __sim.story({ go: n }), ti);
  const up = () => D('STORY.yawTo = null; VR.pitch = 0.35; 1'), down = () => D('STORY.yawTo = null; VR.pitch = -1.25; 1');
  await up(); await p.waitForTimeout(1200); await up(); await p.waitForTimeout(300);
  ok('抬頭（書不在畫面）→ 中間出現「往下看魔法書 ↓」', await vis('#stLook'));
  await p.screenshot({ path: path.join(SHOT, 'look-1-arrow.png') });
  for (let k = 0; k < 8; k++) { await down(); await p.waitForTimeout(250); }
  ok('低頭看到書 → 記到 localStorage', (await p.evaluate(() => localStorage.getItem('runeBookSeen'))) === '1' && !(await vis('#stLook')));
  await p.screenshot({ path: path.join(SHOT, 'look-2-book.png') });
  await up(); await p.waitForTimeout(1000); await up(); await p.waitForTimeout(300);
  ok('看過之後再抬頭 → 箭頭不再出現', !(await vis('#stLook')));
  const ti2 = await D("STORY.steps.findIndex((x, i) => i > " + ti + " && x.k === 'task')"); await p.evaluate(n => __sim.story({ go: n }), ti2); await up(); await p.waitForTimeout(1000); await up(); await p.waitForTimeout(300);
  ok('下一個任務（新的書頁）抬頭也不出現', !(await vis('#stLook')));
  const e1 = errs.length; await p.close();
  ({ p, errs } = await storyPage(ctx)); vis = visF(p);
  const D2 = s => p.evaluate(x => __sim.dbg(x), s);
  await p.evaluate(n => __sim.story({ go: n }), ti); await D2('STORY.yawTo = null; VR.pitch = 0.35; 1'); await p.waitForTimeout(1500); await D2('VR.pitch = 0.35; 1'); await p.waitForTimeout(300);
  ok('重新開頁（localStorage 還在）：抬頭也不出現箭頭', !(await vis('#stLook')) && (await D2('BOOK_SEEN.on')) === true);
  await p.screenshot({ path: path.join(SHOT, 'look-3-reload.png') });
  ok('console／頁面錯誤 0', e1 + errs.length === 0, errs.slice(0, 5));
  await b.close();
}
(async () => {
  const jobs = [['portrait', () => runTitle('portrait')], ['landscape', () => runTitle('landscape')], ['desktop', () => runTitle('desktop')], ['notitle', runNoTitle], ['skip', runSkip], ['look', runLook]];
  for (const [k, f] of jobs) await f().catch(e => { res.bad.push(`[${k}] 例外：` + e.message.split('\n')[0]); console.log('✗ 例外', k, e.message.split('\n')[0]); });
  srv.close(); console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); if (res.bad.length) console.log(res.bad.join('\n'));
  process.exit(res.bad.length ? 1 : 0);
})();
