// 截圖比較手上法陣新舊版（左＝舊、右＝新；上＝暗背景、下＝亮背景）：node tests/seal-view.js <port> <資料夾含 seal-view.html、seal-old.js> <輸出.png>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +process.argv[2], extra = process.argv[3], OUT = process.argv[4];
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; const f = fs.existsSync(path.join(extra, u)) ? path.join(extra, u) : path.join(root, u); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': u.endsWith('.html') ? 'text/html' : 'text/javascript' }); r.end(d); } }); }).listen(port);
(async () => { const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1200, height: 600 } });
  pg.on('pageerror', e => console.log('ERR', e.message)); await pg.goto(`http://localhost:${port}/seal-view.html`); await pg.waitForFunction(() => window.done, null, { timeout: 60000 }); await pg.screenshot({ path: OUT }); await b.close(); srv.close(); console.log('ok'); })();
