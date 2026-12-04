// 每種 GLB 怪物建立後有幾個 mesh（合併效果檢查）：node tests/glb-count.js <port>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8988);
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': u.endsWith('.js') ? 'text/javascript' : u.endsWith('.html') ? 'text/html' : 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader'] }); const pg = await b.newPage(); const errs = []; pg.on('pageerror', e => errs.push(e.message)); pg.on('console', m => { if (m.type() === 'warning' || m.type() === 'error') errs.push(m.text().slice(0, 200)); });
  await pg.goto(`http://localhost:${port}/index.html?sim`); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 });
  const r = await pg.evaluate(async () => { const S = window.__sim; for (let i = 0; i < 80 && !S.dbg('!!GLBMON && GLBMON.TYPES.every(t => GLBMON.has(t))'); i++) await new Promise(r => setTimeout(r, 250));
    return S.dbg('JSON.stringify(Object.fromEntries(GLBMON.TYPES.map(t => { const m = GLBMON.createMonster(t, {}); let n = 0, mg = 0; m.obj.traverse(o => { if (o.isMesh) { n++; if (/_merged$/.test(o.name)) mg++; } }); m.dispose(); return [t, n + "/" + mg]; })))'); });
  console.log(r, JSON.stringify(errs.slice(0, 5))); await b.close(); srv.close();
})();
