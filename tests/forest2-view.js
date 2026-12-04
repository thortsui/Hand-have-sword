// 截圖寫實森林（fx3d/forest2.js）：node tests/forest2-view.js <port> <輸出資料夾> [參數，例如 proc / shadows]
// 桌機 1280×720：往前看、往下看 30°、轉向營火、轉向小屋、回頭、往左看、走近營火、走近小屋；手機 390×844：往前、營火、小屋。印出每張的 draw call / 三角形
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +process.argv[2], OUT = process.argv[3], extra = process.argv[4] || '';
const TYPE = { '.html': 'text/html', '.js': 'text/javascript', '.jpg': 'image/jpeg', '.png': 'image/png' };
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); fs.readFile(path.join(root, u), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': TYPE[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => { fs.mkdirSync(OUT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  for (const mob of [false, true]) {
    const pg = await b.newPage({ viewport: mob ? { width: 390, height: 844 } : { width: 1280, height: 720 } });
    pg.on('pageerror', e => console.log('ERR', e.message)); pg.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.log('CONSOLE', m.text().slice(0, 600)); });
    const qs = [mob ? 'mobile' : '', ...extra.split(',').filter(Boolean)].filter(Boolean).join('&');
    await pg.goto(`http://localhost:${port}/tests/forest2-view.html${qs ? '?' + qs : ''}`); await pg.waitForFunction(() => window.done, null, { timeout: 180000 });
    console.log(mob ? 'mobile' : 'desktop', JSON.stringify(await pg.evaluate(() => window.info)));
    for (const v of mob ? ['fwd', 'camp', 'cabin'] : ['fwd', 'down', 'camp', 'cabin', 'back', 'left', 'campnear', 'cabnear']) {
      const r = await pg.evaluate(n => window.shot(n), v); await pg.screenshot({ path: path.join(OUT, `f2-${v}${mob ? '-m' : ''}.png`) }); console.log('shot', v, JSON.stringify(r)); }
    await pg.close(); }
  await b.close(); srv.close(); console.log('ok'); })();
