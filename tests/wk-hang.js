// 找 WebKit 卡死：載入頁面後每隔一段時間問一次頁面有沒有回應。用法：node tests/wk-hang.js <port> <網址參數>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8995), Q = process.argv[3] || 'sim';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; console.log('GET', u); fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); }); }).listen(port);
const ping = (pg, ms) => Promise.race([pg.evaluate(() => ({ ok: !!window.__runeOK, sim: !!window.__sim, MON1: window.__sim ? window.__sim.dbg('!!MON1') : null, MON2: window.__sim ? window.__sim.dbg('!!MON2') : null, F2: window.__sim ? window.__sim.dbg('!!FOREST2') : null })), new Promise(r => setTimeout(() => r('沒回應'), ms))]);
(async () => {
  const b = await pw.webkit.launch(); const pg = await b.newPage(); pg.on('pageerror', e => console.log('pageerror', e.message)); pg.on('console', m => console.log('console', m.type(), m.text().slice(0, 150)));
  pg.goto(`http://localhost:${port}/index.html?${Q}`).catch(e => console.log('goto', e.message));
  for (const t of [1, 2, 3, 5, 8, 12, 20, 30]) { await new Promise(r => setTimeout(r, 1000 * (t - (t > 1 ? [1, 2, 3, 5, 8, 12, 20, 30][[1, 2, 3, 5, 8, 12, 20, 30].indexOf(t) - 1] : 0)))); const r = await ping(pg, 15000); console.log(`[${Q}] ${t}s`, JSON.stringify(r)); if (r === '沒回應') break; }
  await b.close(); srv.close(); process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });
