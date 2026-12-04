// WebKit：逐隻建立 monsters1／monsters2 的怪物，找出哪一隻讓頁面卡死（建之前先印出名字）。用法：node tests/wk-mon.js <port>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8996);
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  const b = await pw.webkit.launch(); const pg = await b.newPage(); pg.on('pageerror', e => console.log('pageerror', e.message)); pg.on('console', m => console.log(m.text().slice(0, 200)));
  await pg.goto(`http://localhost:${port}/index.html?fx2d`).catch(e => console.log('goto', e.message));
  await new Promise(r => setTimeout(r, 4000));
  const job = pg.evaluate(async () => {
    const T0 = performance.now();
    for (const [file, mob] of [['monsters1', false], ['monsters2', false], ['monsters1', true], ['monsters2', true]]) {
      const M = await import(`/fx3d/${file}.js?x=${Math.random()}`); console.log(`載入 ${file} mobile=${mob}`);
      if (M.preload) { console.log(`→ ${file}.preload`); const t = performance.now(); M.preload(mob); console.log(`  ok ${Math.round(performance.now() - t)}ms`); }
      for (const t of M.TYPES) { console.log(`→ ${file} ${t}`); const t0 = performance.now(); const m = M.createMonster(t, { mobile: mob, seed: 1 }); m.update && m.update(0.016, { moving: true }); m.dispose(); console.log(`  ok ${Math.round(performance.now() - t0)}ms`); }
    }
    const A = await import(`/fx3d/avatar.js?x=${Math.random()}`);
    for (const mob of [false, true]) for (const cls of ['mage', 'warrior', 'swordmaster', 'villager']) { console.log(`→ avatar ${cls} mobile=${mob}`); const t0 = performance.now(); const a = A.createAvatar({ name: '測試', cls, color: 0x44aaff, mobile: mob }); a.dispose(); console.log(`  ok ${Math.round(performance.now() - t0)}ms`); }
    return Math.round(performance.now() - T0); });
  const r = await Promise.race([job, new Promise(r => setTimeout(() => r('卡住（120 秒）'), 120000))]);
  console.log('結果', r); await b.close(); srv.close(); process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });
