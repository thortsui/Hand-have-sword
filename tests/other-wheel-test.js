// 2026-12-20 其他模式＝太鼓達人選歌式滾輪 測試
//   ① 該有的在、不該有的不在：滾輪＝AR、VR 森林、練習版、御劍（照 DOM 順序）；沒有鏡頭、劇情、連機、多人共享；原本的模式按鈕看不到、元素還在
//   ② 動態收集：加一顆假 button.mode → 出現在滾輪；把它 hidden → 消失
//   ③ 切換：方向鍵上下、滑鼠滾輪、拖曳（滑鼠、手機觸控）、點上下格；放手吸附到整數格；循環（最後一格往下＝第一格）
//   ④ 示意動圖跟著中間格換（有檔＝圖、沒檔＝說明文字）
//   ⑤ uiGuard：滾輪淡入完成前真的按「開始」會被擋、不會進模式；好了之後按「開始」＝觸發原按鈕（AR → 跳出 AR 選擇；練習版 → 真的進練習版），記住上次（重開選單停在上次的模式）
//   ⑥ 版面：手機直式、橫式（844×390、667×375）、電腦——不溢出、按鈕不重疊不太小、預覽圖和滾輪都在畫面內；各截一張（停在不同模式）
//   ⑦ ?notitle 舊主選單照舊（沒有滾輪、鏡頭／劇情按鈕在）
// 用法：node tests/other-wheel-test.js [port] [part=all|basic|layout|start|notitle]   截圖存 docs/experiments/other_wheel/
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8994), PART = process.argv[3] || 'all', SHOT = path.join(ROOT, 'docs/experiments/other_wheel');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.gz': 'application/gzip', '.m4a': 'audio/mp4', '.mp3': 'audio/mpeg', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html');
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Content-Length': d.length, 'Cache-Control': 'no-cache' }); r.end(q.method === 'HEAD' ? undefined : d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
const VIEW = { portrait: [390, 844], landscape: [844, 390], se: [667, 375], desktop: [1280, 800] };
const URL0 = `http://127.0.0.1:${PORT}/index.html`;
const res = { ok: [], bad: [] };
const ok = (name, cond, extra) => { const s = name + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log(cond ? '✓' : '✗', s); };
const OLD = { runeQPick: 'skip', runeEasyAsk: 'off', runeTutOff: '1' };
const WANT = ['arBtn', 'vrBtn', 'sbBtn', 'yjBtn', 'bossBtn'];   // 2026-12-20 加 Boss 戰（正式模式，不是搶先體驗）
async function ctxOf(b, kind, ls) {
  const V = VIEW[kind], mob = kind !== 'desktop';
  const ctx = await b.newContext({ viewport: { width: V[0], height: V[1] }, deviceScaleFactor: 1, permissions: ['camera'], serviceWorkers: 'block', ...(mob ? { hasTouch: true, isMobile: true, userAgent: UA } : {}) });
  if (ls) await ctx.addInitScript(o => { if (!sessionStorage.getItem('__lsDone')) { for (const [k, v] of Object.entries(o)) localStorage.setItem(k, v); sessionStorage.setItem('__lsDone', '1'); } }, ls);
  const p = await ctx.newPage(), errs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: |Failed to load resource|favicon/.test(m.text())) errs.push('console: ' + m.text().slice(0, 160)); });
  return { ctx, p, errs };
}
const waitBtns = p => p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').classList.contains('early') && !document.getElementById('title').hidden, null, { timeout: 150000, polling: 200 });
const settle = p => p.waitForFunction(() => window.__ui && !window.__ui.notReady(document.getElementById('tCoop')), null, { timeout: 20000, polling: 100 });
const shot = (p, name) => p.screenshot({ path: path.join(SHOT, name + '.png') });
const cur = p => p.evaluate(() => { const M = window.__mw; const b = M.list[M.idx]; return { id: b && b.id, pos: M.pos, tgt: M.tgt, n: M.items.length }; });
const settled = p => p.waitForFunction(() => { const M = window.__mw; return Math.abs(M.pos - M.tgt) < 1e-6 && !(M.drag); }, null, { timeout: 5000, polling: 50 }).catch(() => {});
const ready = p => p.waitForFunction(() => !window.__ui.notReady(document.getElementById('mwGo')), null, { timeout: 8000, polling: 50 }).catch(async e => { throw new Error('mwGo 一直不能按：' + await p.evaluate(() => window.__ui.notReady(document.getElementById('mwGo')))); });
async function openWheel(p) {
  await p.evaluate(() => document.getElementById('tCoop').click());   // 開場按鈕一直在漂浮，用程式點（uiGuard 不擋程式點的）
  await p.waitForFunction(() => !document.getElementById('panel').hidden && document.getElementById('panel').classList.contains('wheel'), null, { timeout: 10000 });
}
const centerOf = (p, sel) => p.evaluate(s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, r.height]; }, sel);
// CDP 觸控拖曳（手機）
async function touchDrag(p, x, y0, y1, steps = 8, ms = 16) {
  const c = await p.context().newCDPSession(p);
  await c.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y: y0 }] });
  for (let i = 1; i <= steps; i++) { await c.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x, y: y0 + (y1 - y0) * i / steps }] }); await p.waitForTimeout(ms); }
  await c.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] }); await c.detach();
}
// 版面檢查（跟 settings-ui-test 同一套的精簡版）：水平溢出、按鈕超出畫面、太小、重疊、字被切
const audit = (p, scope) => p.evaluate(sc => {
  const vw = innerWidth, vh = innerHeight, root = document.querySelector(sc);
  const nm = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.split(' ')[0] : '')) + (e.textContent ? ':' + e.textContent.trim().slice(0, 8) : '');
  const visEl = e => { if (e.closest('[hidden]') || e.getAttribute('aria-hidden') === 'true') return false; for (let x = e; x && x.nodeType === 1; x = x.parentElement) { const cs = getComputedStyle(x); if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity < 0.05) return false; } const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const clipR = e => { const r = e.getBoundingClientRect(); let L = r.left, T = r.top, R = r.right, B = r.bottom; for (let x = e.parentElement; x && x !== document.body; x = x.parentElement) { const cs = getComputedStyle(x); if (/(auto|scroll|hidden)/.test(cs.overflowY)) { const c = x.getBoundingClientRect(); T = Math.max(T, c.top); B = Math.min(B, c.bottom); L = Math.max(L, c.left); R = Math.min(R, c.right); } } return { left: L, top: T, right: R, bottom: B, h: B - T }; };
  const out = { hScroll: document.documentElement.scrollWidth > vw + 1, vScroll: root.scrollHeight > root.clientHeight + 1, hOver: [], small: [], overlap: [], clip: [], off: [] };
  const btns = [...root.querySelectorAll('button')].filter(visEl).filter(b => clipR(b).h > 1);
  for (const b of btns) { const r = b.getBoundingClientRect(); if (r.right > vw + 1 || r.left < -1) out.hOver.push(nm(b)); const c = clipR(b); if (!b.classList.contains('mwItem') && r.height < 40) out.small.push(nm(b) + ':' + Math.round(r.height)); if (b.classList.contains('mwItem') && b.classList.contains('on') && r.height < 40) out.small.push(nm(b) + ':' + Math.round(r.height)); if (c.bottom > vh + 1 || c.top < -1) out.off.push(nm(b)); }
  for (let i = 0; i < btns.length; i++) for (let j = i + 1; j < btns.length; j++) { const a = clipR(btns[i]), c = clipR(btns[j]); const w = Math.min(a.right, c.right) - Math.max(a.left, c.left), h = Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top); if (w > 3 && h > 3) out.overlap.push(nm(btns[i]) + ' × ' + nm(btns[j])); }
  for (const e of root.querySelectorAll('b, small, p, h1')) { if (!visEl(e)) continue; const cs = getComputedStyle(e); if (/(hidden|clip)/.test(cs.overflowX) && e.scrollWidth > e.clientWidth + 2) out.clip.push(nm(e) + `:${e.scrollWidth}>${e.clientWidth}`); }
  for (const s of ['.mwPrev', '#mwView', '#mwGo', '.links']) { const e = root.querySelector(s); if (!e) continue; const r = e.getBoundingClientRect(); if (r.top < -1 || r.bottom > vh + 1 || r.left < -1 || r.right > vw + 1) out.off.push(s + `@${Math.round(r.top)}..${Math.round(r.bottom)}`); }
  const pv = root.querySelector('.mwPrev').getBoundingClientRect(), vv = root.querySelector('#mwView').getBoundingClientRect();
  out.prev = [Math.round(pv.width), Math.round(pv.height)]; out.view = [Math.round(vv.width), Math.round(vv.height)];
  if (Math.min(pv.right, vv.right) - Math.max(pv.left, vv.left) > 3 && Math.min(pv.bottom, vv.bottom) - Math.max(pv.top, vv.top) > 3) out.overlap.push('預覽 × 滾輪');
  return out;
}, scope);
const auditOk = a => !a.hScroll && !a.vScroll && !a.hOver.length && !a.small.length && !a.overlap.length && !a.clip.length && !a.off.length && a.prev[1] >= 120;

async function partBasic(b) {
  const { ctx, p, errs } = await ctxOf(b, 'desktop', { ...OLD, runeLastMode: 'vrBtn' });
  await p.goto(URL0, { waitUntil: 'load' }); await waitBtns(p); await settle(p);
  await p.addStyleTag({ content: '#mWheel.in { animation-duration: 2.5s !important; }' });   // 測試：淡入拉長到 2.5 秒（DGX 上一來一回就要幾百毫秒，0.35 秒的淡入來不及在中途按）
  await openWheel(p);
  // ⑤ 淡入完成前按「開始」：被擋
  const early = await p.evaluate(() => ({ why: window.__ui.notReady(document.getElementById('mwGo')), n: window.__ui.block.n }));
  const [gx, gy] = await centerOf(p, '#mwGo'); await p.mouse.click(gx, gy);
  const after = await p.evaluate(() => ({ n: window.__ui.block.n, last: window.__ui.block.last, panel: !document.getElementById('panel').hidden, ar: !document.getElementById('arPick').hidden }));
  ok('⑤ 滾輪淡入完成前：開始鈕還不能按（uiGuard 擋下、沒有進模式）', early.why !== '' && after.n > early.n && after.last && after.last.id === 'mwGo' && after.panel && !(await p.evaluate(() => document.getElementById('mwGo').disabled)), { early, after });
  await ready(p); await settled(p);
  // ①
  const list = await p.evaluate(() => ({ items: [...document.querySelectorAll('#mwView .mwItem')].map(e => e.dataset.for), vis: ['camBtn', 'storyBtn', 'coopBtn', 'shareBtn', 'arBtn', 'vrBtn', 'sbBtn', 'yjBtn'].filter(i => { const e = document.getElementById(i); const r = e.getBoundingClientRect(); return r.width > 0 && getComputedStyle(e).display !== 'none'; }),
    exist: ['camBtn', 'storyBtn', 'coopBtn', 'shareBtn'].every(i => !!document.getElementById(i)), wheel: getComputedStyle(document.getElementById('mWheel')).display, links: ['armBtn', 'howBtn', 'panelBack'].filter(i => !document.getElementById(i).hidden && document.getElementById(i).getBoundingClientRect().width > 0) }));
  ok('① 滾輪裡＝AR、VR 森林、練習版、御劍（依序）', list.items.join() === WANT.join(), list.items);
  ok('① 沒有外面已經有的（鏡頭、劇情、連機、多人共享）；原本的模式按鈕看不到、元素還在', !list.items.some(i => ['camBtn', 'storyBtn', 'coopBtn', 'shareBtn'].includes(i)) && !list.vis.length && list.exist, list.vis);
  ok('① 底下「選劍・技能表」「怎麼玩」「返回」都在', list.links.join() === 'armBtn,howBtn,panelBack', list.links);
  ok('⑤ 記住上次：開啟時停在上次的模式（runeLastMode=vrBtn）', (await cur(p)).id === 'vrBtn', await cur(p));
  // ④ 動圖
  const img = async () => p.evaluate(() => ({ src: document.getElementById('mwImg').getAttribute('src') || '', imgHid: document.getElementById('mwImg').hidden, alt: document.getElementById('mwAlt').textContent, altHid: document.getElementById('mwAlt').hidden }));
  const hasFile = id => fs.existsSync(path.join(ROOT, 'assets/ui/modes', id + '.webp'));
  const imgOk = async id => { await p.waitForFunction(i => { const M = window.__mw; const r = M.img[i]; return r && r.done; }, id, { timeout: 15000 }).catch(() => {}); await p.waitForTimeout(80); const s = await img(); return hasFile(id) ? (s.src.split('?')[0].endsWith(id + '.webp') && !s.imgHid && s.altHid) : (s.imgHid && !s.altHid && s.alt.length > 4); };
  // ③ 鍵盤
  await p.keyboard.press('ArrowDown'); await settled(p); const k1 = await cur(p);
  ok('③ 方向鍵↓ → 下一格（練習版）', k1.id === 'sbBtn' && Number.isInteger(k1.pos), k1);
  ok('④ 動圖跟著換（練習版）', await imgOk('sbBtn'), await img());
  await p.keyboard.press('ArrowUp'); await p.keyboard.press('ArrowUp'); await settled(p); const k2 = await cur(p);
  ok('③ 方向鍵↑↑ → AR', k2.id === 'arBtn', k2);
  await p.keyboard.press('ArrowUp'); await settled(p); const k3 = await cur(p);
  ok('③ 循環：第一格再往上＝最後一格（' + WANT[WANT.length - 1] + '）', k3.id === WANT[WANT.length - 1], k3);
  ok('④ 動圖跟著換（最後一格 ' + WANT[WANT.length - 1] + '）', await imgOk(WANT[WANT.length - 1]), await img());
  // 滑鼠滾輪
  const [vx, vy, vh] = await centerOf(p, '#mwView'); await p.mouse.move(vx, vy);
  await p.mouse.wheel(0, 100); await settled(p); const w1 = await cur(p);
  ok('③ 滑鼠滾輪往下一格 → AR（循環）', w1.id === 'arBtn', w1);
  await p.mouse.wheel(0, -100); await settled(p); const w2 = await cur(p);
  ok('③ 滑鼠滾輪往上一格 → 最後一格', w2.id === WANT[WANT.length - 1], w2);
  // 拖曳（滑鼠）：往上拖 1.3 格 → 吸附到 +1
  const P = await p.evaluate(() => { const it = window.__mw.items[0]; return it.offsetHeight + 8; });
  await p.mouse.move(vx, vy); await p.mouse.down(); for (let i = 1; i <= 10; i++) { await p.mouse.move(vx, vy - P * 1.3 * i / 10); await p.waitForTimeout(30); } await p.waitForTimeout(200); await p.mouse.up();
  await settled(p); const d1 = await cur(p);
  ok('③ 滑鼠拖曳（往上 1.3 格，停一下才放）→ 吸附到下一格（AR）、位置是整數', d1.id === 'arBtn' && Number.isInteger(d1.pos), { ...d1, pitch: P });
  // 拖一點點（0.3 格）放開 → 回原格
  await p.mouse.move(vx, vy); await p.mouse.down(); for (let i = 1; i <= 5; i++) { await p.mouse.move(vx, vy - P * 0.3 * i / 5); await p.waitForTimeout(30); } await p.waitForTimeout(200); await p.mouse.up();
  await settled(p); const d2 = await cur(p);
  ok('③ 拖不到半格放開 → 吸附回原格', d2.id === 'arBtn' && Number.isInteger(d2.pos), d2);
  // 點下面那格 → 切過去
  const lower = await p.evaluate(() => { const v = document.getElementById('mwView').getBoundingClientRect(); return [v.left + v.width / 2, v.bottom - 12]; });
  await p.mouse.click(lower[0], lower[1]); await settled(p); const t1 = await cur(p);
  ok('③ 點下面那格 → 切到下一格（VR 森林）', t1.id === 'vrBtn', t1);
  const upper = await p.evaluate(() => { const v = document.getElementById('mwView').getBoundingClientRect(); return [v.left + v.width / 2, v.top + 12]; });
  await p.mouse.click(upper[0], upper[1]); await settled(p); const t2 = await cur(p);
  ok('③ 點上面那格 → 切到上一格（AR）', t2.id === 'arBtn', t2);
  ok('③ 中間格只有一格是亮的', await p.evaluate(() => document.querySelectorAll('#mwView .mwItem.on').length === 1));
  // ② 動態加一顆
  await p.evaluate(() => { const b = document.createElement('button'); b.id = 'fakeBtn'; b.className = 'mode'; b.innerHTML = '<b>測試模式</b><small>假的模式，用來確認新按鈕會自動出現</small>'; window.__fakeN = 0; b.onclick = () => window.__fakeN++; document.querySelector('#panel .btns.modes').appendChild(b); });
  await p.waitForTimeout(100);
  const f1 = await p.evaluate(() => [...document.querySelectorAll('#mwView .mwItem')].map(e => e.dataset.for));
  ok('② 動態加一顆 button.mode → 出現在滾輪最後', f1.join() === [...WANT, 'fakeBtn'].join() && (await cur(p)).id === 'arBtn', f1);
  for (let i = 0; i < 4 && (await cur(p)).id !== 'fakeBtn'; i++) { await p.keyboard.press('ArrowUp'); await settled(p); }
  ok('④ 沒有動圖檔的模式 → 顯示說明文字', (await cur(p)).id === 'fakeBtn' && await imgOk('fakeBtn'), await img());
  await p.mouse.click(gx, gy); await p.waitForTimeout(150);
  ok('⑤ 開始＝觸發那顆原按鈕的 click（假按鈕被按 1 次）', await p.evaluate(() => window.__fakeN) === 1);
  await p.evaluate(() => { document.getElementById('fakeBtn').hidden = true; }); await p.waitForTimeout(100);
  const f2 = await p.evaluate(() => [...document.querySelectorAll('#mwView .mwItem')].map(e => e.dataset.for));
  ok('② 假按鈕 hidden → 從滾輪消失', f2.join() === WANT.join(), f2);
  await p.evaluate(() => document.getElementById('fakeBtn').remove());
  // ⑤ AR：開始 → 跳出 AR 選擇（跟原按鈕一樣）
  while ((await cur(p)).id !== 'arBtn') { await p.keyboard.press('ArrowDown'); await settled(p); }
  await p.mouse.click(gx, gy); await p.waitForTimeout(300);
  ok('⑤ 停在 AR 按開始 → 出現 AR 選擇（一般 AR／VR 視角）', await p.evaluate(() => !document.getElementById('arPick').hidden && document.getElementById('panel').hidden));
  await p.evaluate(() => document.getElementById('arCancel').click()); await p.waitForTimeout(300);
  ok('⑤ AR 選擇按取消 → 回滾輪選單、還停在 AR', await p.evaluate(() => !document.getElementById('panel').hidden) && (await cur(p)).id === 'arBtn');
  ok('[basic] 沒有 console 錯誤', !errs.length, errs.slice(0, 4));
  await ctx.close();
}

async function partStart(b) {   // 真的進練習版、結束回選單、重開停在練習版
  const { ctx, p, errs } = await ctxOf(b, 'desktop', OLD);
  await p.goto(URL0, { waitUntil: 'load' }); await waitBtns(p); await settle(p); await openWheel(p); await ready(p); await settled(p);
  while ((await cur(p)).id !== 'sbBtn') { await p.keyboard.press('ArrowDown'); await settled(p); }
  const [gx, gy] = await centerOf(p, '#mwGo'); await p.mouse.click(gx, gy);
  await p.waitForTimeout(400);
  const ld = await p.evaluate(() => ({ go: document.getElementById('mwGo').textContent, dis: document.getElementById('mwGo').disabled }));
  ok('⑤ 按開始 → 練習版開始載入（開始鈕跟著變「載入中…」、不能再按）', (/載入中/.test(ld.go) && ld.dis) || await p.evaluate(() => !document.getElementById('sbBar').hidden), ld);
  let inMode = false; try { await p.waitForFunction(() => { const e = document.getElementById('sbBar'); return e && !e.hidden; }, null, { timeout: 150000 }); inMode = true; } catch (e) {}
  ok('⑤ 真的進到練習版（練習版工具列出現）', inMode, await p.evaluate(() => document.getElementById('msg').textContent));
  ok('⑤ 記住上次：runeLastMode＝sbBtn', await p.evaluate(() => localStorage.getItem('runeLastMode')) === 'sbBtn');
  await p.waitForTimeout(1500); await p.evaluate(() => document.getElementById('endBtn').click()); await p.waitForTimeout(2000);
  const back = await p.evaluate(() => ({ panel: !document.getElementById('panel').hidden, wheel: document.getElementById('panel').classList.contains('wheel'), go: document.getElementById('mwGo').textContent, dis: document.getElementById('mwGo').disabled, id: window.__mw.list[window.__mw.idx].id, sb: document.getElementById('sbBtn').textContent }));
  ok('⑤ 結束 → 回滾輪選單、停在練習版、開始鈕還原', back.panel && back.wheel && back.id === 'sbBtn' && back.go === '開始' && !back.dis && /練習版/.test(back.sb), back);
  ok('[start] 沒有 console 錯誤', !errs.length, errs.slice(0, 4));
  await ctx.close();
}

async function partLayout(b) {
  const plan = [['portrait', 'vrBtn'], ['landscape', 'yjBtn'], ['se', 'arBtn'], ['desktop', 'sbBtn']];
  for (const [kind, id] of plan) {
    const { ctx, p, errs } = await ctxOf(b, kind, { ...OLD, runeLastMode: id });
    await p.goto(URL0, { waitUntil: 'load' }); await waitBtns(p); await settle(p); await openWheel(p); await ready(p); await settled(p);
    await p.waitForFunction(i => { const r = window.__mw.img[i]; return r && r.done; }, id, { timeout: 15000 }).catch(() => {}); await p.waitForTimeout(400);
    const a = await audit(p, '#panel');
    ok(`⑥ [${kind}] 版面（不溢出、不捲動、按鈕不重疊不太小、預覽和滾輪都在畫面內）`, auditOk(a), a);
    ok(`⑥ [${kind}] 停在 ${id}`, (await cur(p)).id === id, await cur(p));
    await shot(p, `wheel-${kind}-${id}`);
    if (kind !== 'desktop') {   // 觸控拖曳：往上拖 1.4 格
      const [vx, vy] = await centerOf(p, '#mwView'); const P = await p.evaluate(() => window.__mw.items[0].offsetHeight + 8);
      const i0 = WANT.indexOf(id); await touchDrag(p, vx, vy, vy - P * 1.2, 10, 45); await p.waitForTimeout(250); await settled(p); const c = await cur(p);
      ok(`③ [${kind}] 手指往上慢慢拖 1.2 格 → 下一格、吸附到整數`, c.id === WANT[(i0 + 1) % WANT.length] && Number.isInteger(c.pos), c);
      await touchDrag(p, vx, vy, vy + P * 1.2, 10, 45); await p.waitForTimeout(250); await settled(p);
      ok(`③ [${kind}] 手指往下慢慢拖 1.2 格 → 回到原本那格`, (await cur(p)).id === id, await cur(p));
      // 快速甩：在頁面裡用計時器送指標事件（DGX 上 CDP 一來一回太慢，量不到「快」）
      await p.evaluate(([x, y, P]) => new Promise(res => { const v = document.getElementById('mwView'), ev = (t, yy) => v.dispatchEvent(new PointerEvent(t, { clientX: x, clientY: yy, pointerId: 7, pointerType: 'touch', bubbles: true }));
        ev('pointerdown', y); let i = 0; const f = () => { i++; ev('pointermove', y - P * i / 4); if (i < 4) setTimeout(f, 16); else setTimeout(() => { ev('pointerup', y - P); res(); }, 5); }; setTimeout(f, 16); }), [vx, vy, P]);
      await p.waitForTimeout(250); await settled(p); const c2 = await cur(p);
      ok(`③ [${kind}] 手指快速甩（約 0.07 秒拖 1 格）→ 多走一格（慣性）、吸附到整數`, c2.id === WANT[(i0 + 2) % WANT.length] && Number.isInteger(c2.pos), c2);
    }
    ok(`[${kind}] 沒有 console 錯誤`, !errs.length, errs.slice(0, 4));
    await ctx.close();
  }
}

async function partNotitle(b) {
  const { ctx, p, errs } = await ctxOf(b, 'desktop', OLD);
  await p.goto(URL0 + '?notitle', { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK && !document.getElementById('panel').hidden, null, { timeout: 150000 }); await p.waitForTimeout(800);
  const o = await p.evaluate(() => ({ wheel: document.getElementById('panel').classList.contains('wheel'), mw: getComputedStyle(document.getElementById('mWheel')).display, vis: ['camBtn', 'storyBtn', 'arBtn', 'vrBtn', 'sbBtn', 'yjBtn', 'coopBtn'].filter(i => { const e = document.getElementById(i); return e.getBoundingClientRect().width > 0 && getComputedStyle(e).display !== 'none'; }) }));
  ok('⑦ ?notitle 舊主選單照舊：沒有滾輪；鏡頭、劇情、連機等按鈕都在', !o.wheel && o.mw === 'none' && o.vis.join() === 'camBtn,storyBtn,arBtn,vrBtn,sbBtn,yjBtn,coopBtn', o);
  ok('[notitle] 沒有 console 錯誤', !errs.length, errs.slice(0, 4));
  await ctx.close();
}

(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  try {
    if (PART === 'all' || PART === 'basic') await partBasic(b);
    if (PART === 'all' || PART === 'layout') await partLayout(b);
    if (PART === 'all' || PART === 'notitle') await partNotitle(b);
    if (PART === 'all' || PART === 'start') await partStart(b);
  } catch (e) { ok('執行沒有例外', false, String(e && e.stack || e).slice(0, 400)); }
  console.log(`\n合計 ${res.ok.length + res.bad.length} 項：通過 ${res.ok.length}、未過 ${res.bad.length}`); res.bad.forEach(x => console.log('  ✗ ' + x));
  await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})();
