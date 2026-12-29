// 移動鍵（左下搖桿）卡住測試（V0.3.61）：真的遊戲頁面、直式手機、森林模式，用 CDP 送真的觸控事件；「漏訊號」＝在最前面把放開的事件攔掉。
// 用法：node tests/stick-stuck-test.js [port] [old]   old＝改拿舊版 index.html（1f6c155，V0.3.60）當對照，預期會失敗
const http = require('http'), fs = require('fs'), path = require('path'), cp = require('child_process');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8991), OLD = process.argv[3] === 'old';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.svg': 'image/svg+xml', '.wasm': 'application/wasm', '.png': 'image/png', '.jpg': 'image/jpeg' };
let html = OLD ? cp.execSync('git show 1f6c155:index.html', { cwd: ROOT, maxBuffer: 1e8 }).toString() : fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
if (!html.includes('const VR = {')) throw new Error('找不到 VR');
html = html.replace('const VR = {', 'window.__fn = { over: () => monOver(), pause: v => pauseSet(v, "test"), skills: () => openSkills(), preview: () => $("endBtn").click() }; const VR = window.__VR = {');   // 只在測試伺服器露出內部狀態
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); if (u === '/index.html') { r.writeHead(200, { 'Content-Type': 'text/html' }); r.end(html); return; }
  const f = path.join(ROOT, u); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required'];
const UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1';
let bad = 0; const ok = (c, n, x = '') => { if (!c) bad++; console.log((c ? '✓ ' : '✗ ') + n + (x !== '' ? '　' + JSON.stringify(x) : '')); };
(async () => {
  const b = await pw.chromium.launch({ args: ARGS }), ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: UA }), p = await ctx.newPage(), errs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error') errs.push(m.text().slice(0, 160)); });
  await ctx.addInitScript(() => {
    if (!localStorage.getItem('runeSettings')) localStorage.setItem('runeSettings', JSON.stringify({ early: true })); localStorage.setItem('runeEasyAsked', '1');
    window.__eat = ''; const P = ['pointerup', 'pointercancel', 'lostpointercapture'], T = ['touchend', 'touchcancel'];
    for (const ty of [...P, ...T]) addEventListener(ty, e => { if (window.__eat === 'all' || (window.__eat === 'pointer' && P.includes(ty))) e.stopImmediatePropagation(); }, true);
  });
  await p.goto(`http://127.0.0.1:${PORT}/index.html`, { waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 180000 });
  for (let t = 0; t < 40 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
  if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await p.evaluate(() => document.getElementById('qpSkip').click()); await p.waitForTimeout(300); }
  await p.waitForTimeout(800);
  await p.evaluate(() => document.getElementById('tCoop').click()); await p.waitForTimeout(1200);
  await p.evaluate(() => document.getElementById('vrBtn').click());
  await p.waitForFunction(() => document.getElementById('panel').hidden && !document.getElementById('phoneCtl').hidden, null, { timeout: 180000 });
  await p.waitForFunction(() => { const w = document.getElementById('warmBox'); return !w || w.hidden; }, null, { timeout: 240000 }).catch(() => {});
  await p.waitForTimeout(2500);
  const cdp = await ctx.newCDPSession(p), fin = new Map();
  const send = async (type, pts) => { await cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map(([id, q]) => ({ id, x: q[0], y: q[1] })) }); await p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(r, 0))))); };   // 移動事件會等到下一格才送出：等兩格
  const dn = async (i, x, y) => { fin.set(i, [x, y]); await send('touchStart', [...fin]); }, mv = async (i, x, y) => { fin.set(i, [x, y]); await send('touchMove', [...fin]); };
  const up = async i => { const q = fin.get(i); fin.delete(i); await send('touchEnd', fin.size ? [[i, q]] : []); };   // 還有別的手指時，touchEnd 要列出「放開的那根」
  const eat = v => p.evaluate(v => { window.__eat = v; }, v);
  const S = () => p.evaluate(() => { const v = window.__VR; return { jx: +v.jx.toFixed(2), jy: +v.jy.toFixed(2), kn: document.querySelector('#vrStick i').style.transform, drag: !!v.drag, yaw: +v.yaw.toFixed(3), px: v.px, pz: v.pz }; });
  const zero = s => s.jx === 0 && s.jy === 0 && s.kn === '';
  const R = await p.evaluate(() => { const r = document.getElementById('vrStick').getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; }), X = R.x, Y = R.y, U = Y - 50, CX = 200, CY = 380;
  const clean = async () => { await eat(''); fin.clear(); await cdp.send('Input.dispatchTouchEvent', { type: 'touchCancel', touchPoints: [] }).catch(() => {}); await p.evaluate(() => { window.__fn.pause(false); }); await dn(9, X, Y); await up(9); };
  let s, q;
  await dn(1, X, Y); await mv(1, X, U); s = await S(); ok(s.jy < -0.8, '推上：往前', s); await p.waitForTimeout(500); q = await S(); ok(q.jy < -0.8, '按住不動：不會被放掉'); ok(Math.hypot(q.px - s.px, q.pz - s.pz) > 0.02, '真的有走動', +Math.hypot(q.px - s.px, q.pz - s.pz).toFixed(2));
  await mv(1, X + 160, U - 200); s = await S(); ok(s.jx > 0.3, '手指滑出搖桿區：還是跟著', s); await up(1); ok(zero(await S()), '滑出去再放開：歸零');
  await clean(); await dn(1, X, Y); await mv(1, X, U); await eat('pointer'); await up(1); ok(zero(await S()), '漏掉 pointerup：馬上歸零', await S());
  await clean(); await dn(1, X, Y); await mv(1, X, U); await eat('all'); await up(1); await eat(''); await dn(2, CX, CY); ok(zero(await S()), '放開訊號全漏：碰畫面任何地方就停', await S()); await up(2);
  await clean(); await dn(1, X, Y); await mv(1, X, U); await eat('all'); await up(1); await eat(''); await dn(2, X, Y); await mv(2, X + 50, Y); s = await S(); ok(s.jx > 0.8 && Math.abs(s.jy) < 0.1, '放開訊號全漏：再按搖桿就能用', s); await up(2); ok(zero(await S()), '　放開後歸零');
  await clean(); await dn(1, X, Y); await mv(1, X, U); await dn(2, X + 40, Y); s = await S(); ok(s.jy < -0.8, '第二根手指按搖桿：不會搶走', s); await up(2); ok((await S()).jy < -0.8, '　第二根放開：第一根還有效'); await up(1); ok(zero(await S()), '　全放開：歸零');
  await clean(); await dn(1, X, Y); await mv(1, X, U); await dn(2, X + 40, Y); await up(1); ok(zero(await S()), '兩指交錯：第一根先放開歸零'); await mv(2, X + 50, Y); ok((await S()).jx > 0.8, '　剩下那根一動就接手', await S()); await up(2); ok(zero(await S()), '　放開歸零');
  await clean(); await dn(1, X, Y); await mv(1, X, U); await dn(2, CX, CY); await mv(2, CX + 60, CY); q = await S(); ok(q.drag && q.jy < -0.8, '一手走、一手轉視角', q); await up(2); s = await S(); ok(!s.drag && s.jy < -0.8, '　放開視角，搖桿不受影響', s); await up(1);
  await clean(); await dn(1, CX, CY); await mv(1, CX + 20, CY); await eat('pointer'); await up(1); ok(!(await S()).drag, '轉視角漏掉 pointerup：放掉'); await eat(''); q = await S(); await dn(2, CX, CY); await mv(2, CX + 50, CY); ok(Math.abs((await S()).yaw - q.yaw) > 0.1, '　再拖還能轉'); await up(2);
  await clean(); await dn(1, CX, CY); await mv(1, CX + 20, CY); await dn(2, CX, CY - 120); q = await S(); await mv(1, CX + 60, CY); ok(Math.abs((await S()).yaw - q.yaw) > 0.1, '第二根手指碰畫面：不會搶走視角'); await up(2); await up(1);
  for (const [n, f] of [['失去焦點 blur', () => dispatchEvent(new Event('blur'))], ['pagehide', () => dispatchEvent(new Event('pagehide'))], ['切到背景', () => { Object.defineProperty(document, 'hidden', { value: true, configurable: true }); document.dispatchEvent(new Event('visibilitychange')); delete document.hidden; }], ['暫停', () => window.__fn.pause(true)], ['打開技能表', () => window.__fn.skills()]]) {
    await clean(); await dn(1, X, Y); await mv(1, X, U); await p.evaluate(f); ok(zero(await S()), n + '：歸零', await S());
    await p.evaluate(() => { window.__fn.pause(false); if (!document.getElementById('skills').hidden) document.getElementById('skClose').click(); }); await p.waitForTimeout(150); await mv(1, X + 50, Y); ok((await S()).jx > 0.8, '　手指沒放開，回來一動就能走'); await up(1); ok(zero(await S()), '　放開歸零'); }
  await clean(); await dn(1, X, Y); await mv(1, X, U); await p.evaluate(() => window.__fn.over()); ok(zero(await S()), '倒下：歸零', await S()); await up(1);
  await p.waitForTimeout(600); await p.evaluate(() => { const o = document.getElementById('monOver'), b = [...o.querySelectorAll('button')].find(x => /再/.test(x.textContent)) || o.querySelector('button'); b.click(); }); await p.waitForTimeout(800);
  await dn(1, X, Y); await mv(1, X, U); ok((await S()).jy < -0.8, '重來之後搖桿能用', await S());
  await p.evaluate(() => window.__fn.preview()); ok(zero(await S()), '離開模式：歸零', await S()); await up(1);
  console.log('主控台錯誤', errs.length, JSON.stringify([...new Set(errs)]));
  console.log(bad ? `✗ ${bad} 項沒過` : '全部通過'); await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
