// 截圖半球攻擊範圍特效（上＝暗綠黃昏地面、下＝亮灰地面；火冰雷風土金並排）：node tests/dome-view.js <port> <輸出資料夾> [mobile]
// 每個時間點各一張：剛撐開、停留中、淡出中
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +process.argv[2], OUT = process.argv[3], mob = process.argv[4] === 'mobile';
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); fs.readFile(path.join(root, u), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': u.endsWith('.html') ? 'text/html' : 'text/javascript' }); r.end(d); } }); }).listen(port);
const SHOTS = [['1-grow', 0.15], ['2-linger', 0.55], ['3-fade', 1.04], ['4-near-grow', 0.15, 1], ['5-near-linger', 0.55, 1], ['6-near-fade', 1.04, 1]];
(async () => { fs.mkdirSync(OUT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1500, height: 900 } });
  pg.on('pageerror', e => console.log('ERR', e.message)); pg.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.log('CONSOLE', m.text().slice(0, 600)); });
  await pg.goto(`http://localhost:${port}/tests/dome-view.html?t=0.01${mob ? '&mobile' : ''}`); await pg.waitForFunction(() => window.done, null, { timeout: 60000 });
  for (const [name, t, near] of SHOTS) { await pg.evaluate(([tt, n]) => window.showAt(tt, n), [t, !!near]); await pg.screenshot({ path: path.join(OUT, `dome-${name}${mob ? '-m' : ''}.png`) }); console.log('shot', name, t); }
  await b.close(); srv.close(); console.log('ok'); })();
