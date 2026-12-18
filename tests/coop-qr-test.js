// V0.3.36 連機 QR：大廳的 QR 放大＋點一下全螢幕、加入的人也看得到、森林裡按「｜｜」跳出 QR（不暫停）
// 用法：node tests/coop-qr-test.js [port]    截圖存 docs/experiments/coop_qr/。不真的連線：直接設房號、叫大廳的顯示函式（開房／加入的連線流程由 tests/coop-test.js 測）
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8995), SHOT = path.join(ROOT, 'docs/experiments/coop_qr'); fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.webp': 'image/webp', '.wasm': 'application/wasm', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => { fs.readFile(path.join(ROOT, decodeURIComponent(q.url.split('?')[0])), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(q.url.split('?')[0])] || 'application/octet-stream', 'Cache-Control': 'no-cache' }); r.end(d); }); }).listen(PORT);
const res = { ok: [], bad: [] }, ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }), errs = [];
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, serviceWorkers: 'block' }), p = await ctx.newPage();
  p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0, 200))); p.on('console', m => { if (m.type() === 'error' && !/^INFO: |favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=low`, { waitUntil: 'load', timeout: 180000 });
  await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 300000, polling: 500 });
  const D = src => p.evaluate(s => window.__sim.dbg(s), src);
  const img = id => p.evaluate(id => { const e = document.getElementById(id), r = e.getBoundingClientRect(); return { hidden: e.hidden || e.closest('[hidden]') !== null, w: Math.round(r.width), h: Math.round(r.height), nat: e.naturalWidth, src: (e.getAttribute('src') || '').slice(0, 22) }; }, id);
  for (const role of ['host', 'client']) {
    // 大廳：房間畫面（不連線，直接擺成開房／加入之後的樣子）
    await D(`$('coopLobby').hidden = false; $('coopStep1').hidden = true; $('coopRoom').hidden = false; $('coopQR').hidden = true; COOP.role = '${role}'; COOP.code = '4827'; $('coopInfo').innerHTML = '房號 <b style="font-size:26px;letter-spacing:.2em">4827</b>'; coopQrLobby(); 0`);
    await p.waitForFunction(() => { const e = document.getElementById('coopQR'); return !e.hidden && e.naturalWidth > 0; }, null, { timeout: 30000 }).catch(() => {});
    const q = await img('coopQR');
    ok(`[${role === 'host' ? '房主' : '加入的人'}] 大廳看得到 QR（約 200 px、圖有載到）`, !q.hidden && q.nat > 100 && q.w >= 190 && q.w <= 210 && q.w === q.h, q);
    await p.screenshot({ path: path.join(SHOT, `lobby-${role}.png`) });
    await p.click('#coopQR'); await p.waitForFunction(() => document.getElementById('coopQRBigImg').naturalWidth > 0, null, { timeout: 30000 }).catch(() => {});
    const big = await img('coopQRBigImg'), txt = await p.evaluate(() => ({ code: document.getElementById('coopQRBigCode').textContent, link: document.getElementById('coopQRBigLink').textContent, hidden: document.getElementById('coopQRBig').hidden }));
    ok(`[${role === 'host' ? '房主' : '加入的人'}] 點 QR → 全螢幕大圖（寬 ≥ 300 px）、有房號、連結是 ?room=4827`, !txt.hidden && big.nat > 300 && big.w >= 300 && txt.code === '4827' && /\/index\.html\?room=4827$/.test(txt.link), { big, txt });
    if (role === 'host') await p.screenshot({ path: path.join(SHOT, 'big.png') });
    await p.click('#coopQRBig', { position: { x: 20, y: 20 } }); ok(`[${role === 'host' ? '房主' : '加入的人'}] 點一下關閉`, await p.evaluate(() => document.getElementById('coopQRBig').hidden));
  }
  // QR 的內容：用同一個函式庫的資料比對（同樣的字串產生同樣的圖）
  const same = await p.evaluate(async () => { const N = await import('./net.js?v=' + __sim.dbg('APP_VER')), u = await N.qrDataURL(location.origin + location.pathname + '?room=4827', 720); return u === document.getElementById('coopQRBigImg').src; });
  ok('QR 圖的內容＝加入連結（跟用連結直接產生的圖一樣）', same);
  // 森林裡：連機中按「｜｜」→ 跳出 QR、沒有暫停
  await D(`$('coopLobby').hidden = true; 0`); await p.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); });
  const r = await D(`(() => { const was = COOP.on, m0 = mode; COOP.on = true; mode = 'phone'; pauseSet(true, 'btn'); const o = { paused: PAUSE.on, big: !$('coopQRBig').hidden, title: $('coopQRBigT').textContent }; COOP.on = was; mode = m0; return o; })()`);
  ok('連機中按「｜｜」：跳出加入房間的 QR、遊戲沒有暫停', r.big && !r.paused && /無法暫停/.test(r.title), r);
  await p.waitForFunction(() => document.getElementById('coopQRBigImg').naturalWidth > 0, null, { timeout: 30000 }).catch(() => {}); await p.screenshot({ path: path.join(SHOT, 'ingame.png') });
  const r2 = await D(`(() => { $('coopQRBig').hidden = true; const was = COOP.on, m0 = mode, c = COOP.code; COOP.on = true; COOP.code = ''; mode = 'phone'; pauseSet(true, 'btn'); const o = { paused: PAUSE.on, big: !$('coopQRBig').hidden, toast: $('toast').textContent }; COOP.on = was; COOP.code = c; mode = m0; return o; })()`);
  ok('沒有房號時（保險）：照舊只提示無法暫停', !r2.big && !r2.paused && /無法暫停/.test(r2.toast), r2);
  const r3 = await D(`(() => { coopQrBig(); const a = !$('coopQRBig').hidden; coopQuit(false); return { a, after: $('coopQRBig').hidden, code: COOP.code }; })()`).catch(e => ({ err: String(e).slice(0, 120) }));
  ok('離開房間：全螢幕 QR 自動關掉', r3.a && r3.after, r3);
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  fs.writeFileSync(path.join(SHOT, 'result.json'), JSON.stringify({ when: new Date().toISOString(), ok: res.ok.length, bad: res.bad }, null, 1));
  console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
