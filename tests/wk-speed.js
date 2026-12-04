// WebKit 森林裡施放招式的速度：真實 3D 光影開／關（回歸測試的招式掃描用）。用法：node tests/wk-speed.js <port>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8993);
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  const b = await pw.webkit.launch(); const pg = await b.newPage(); const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/index.html?sim`, { timeout: 120000 }); await pg.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await pg.waitForTimeout(1500);
  const r = await pg.evaluate(async () => { const S = window.__sim, out = {}; S.phoneLike(true); S.vr(true);
    for (let i = 0; i < 40 && !S.dbg('!!VR.forest'); i++) await new Promise(r => setTimeout(r, 250));
    const names = S.skills().slice(0, 15);
    for (const on of [false, true]) { S.dbg(`SHADOW.on = ${on}; shadowApply();`); const t0 = performance.now();
      for (const n of names) { S.castName(n.name || n); for (let i = 0; i < 6; i++) S.step(0.05); } S.clearAll && S.clearAll(); out[on ? 'on' : 'off'] = Math.round((performance.now() - t0) / names.length) + ' ms/招'; }
    return out; });
  console.log(JSON.stringify({ ...r, errors: errs })); await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
