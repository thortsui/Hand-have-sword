// 截圖寫實怪物（fx3d/monsters1.js）：node tests/monsters1-view.js <port> <輸出資料夾> [mobile]
// 正面、側面、遠景（8 公尺）、五屬性元素魔像、跳躍壓扁、閃白、亮背景、近看
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +process.argv[2], OUT = process.argv[3], mob = process.argv[4] === 'mobile';
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); fs.readFile(path.join(root, u), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': u.endsWith('.html') ? 'text/html' : 'text/javascript' }); r.end(d); } }); }).listen(port);
const SHOTS = (process.env.SHOTS || 'a,b,sideA,sideB,far,eb5,hop,flash,lightA,lightB,closeSlime,closeBat,closeGolem,closeEboss').split(',');
(async () => { fs.mkdirSync(OUT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1500, height: 900 } });
  pg.on('pageerror', e => console.log('ERR', e.message)); pg.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.log('CONSOLE', m.text().slice(0, 1500)); });
  await pg.goto(`http://localhost:${port}/tests/monsters1-view.html${mob ? '?mobile' : ''}`); await pg.waitForFunction(() => window.done, null, { timeout: 120000 });
  console.log('info', JSON.stringify(await pg.evaluate(() => window.info)));
  for (const name of SHOTS) { await pg.evaluate(m => window.showAt(m), name); await pg.screenshot({ path: path.join(OUT, `m1-${name}${mob ? '-m' : ''}.png`) }); console.log('shot', name); }
  await b.close(); srv.close(); console.log('ok'); })();
