// 找出 WebKit 招式掃描卡在哪一招：平面／森林各掃一次，每 10 招回報一次進度。用法：node tests/wk-scan.js <port> [chromium|webkit]
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8994), BR = process.argv[3] || 'webkit';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  const b = await pw[BR].launch(BR === 'chromium' ? { args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] } : {}); const pg = await b.newPage(); const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/index.html?sim`, { timeout: 120000 }); await pg.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await pg.waitForTimeout(1500);
  const N = await pg.evaluate(() => { window.__sim.phoneLike(true); return window.__sim.skills().slice(0, 400).length; });
  for (const vr of [false, true]) {
    await pg.evaluate(vr => window.__sim.vr(vr), vr);
    for (let a = 0; a < N; a += 10) {
      const t0 = Date.now();
      const r = await Promise.race([pg.evaluate(([a, vr]) => { const S = window.__sim, names = S.skills().slice(a, a + 10), bad = []; for (const n of names) { try { S.castName(n.name || n); for (let i = 0; i < 6; i++) S.step(0.05); } catch (e) { bad.push((n.name || n) + ': ' + e.message); } } return { names: names.map(n => n.name || n).join(','), bad }; }, [a, vr]), new Promise(r => setTimeout(() => r('TIMEOUT'), 60000))]);
      if (r === 'TIMEOUT') { console.log(`${vr ? '森林' : '平面'} 第 ${a}～${a + 9} 招卡住超過 60 秒`); const names = await Promise.race([pg.evaluate(a => window.__sim.skills().slice(a, a + 10).map(n => n.name || n).join(','), a), new Promise(r => setTimeout(() => r('(頁面沒回應)'), 5000))]); console.log(names); await b.close(); srv.close(); process.exit(2); }
      if (r.bad.length || Date.now() - t0 > 5000) console.log(`${vr ? '森林' : '平面'} ${a}: ${Date.now() - t0} ms ${r.bad.join(' | ')}`);
    }
    await pg.evaluate(() => window.__sim.clearAll && window.__sim.clearAll()); console.log((vr ? '森林' : '平面') + ' 完成');
  }
  console.log('errors', JSON.stringify(errs.slice(0, 5))); await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
