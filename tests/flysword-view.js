// 截圖御劍飛劍（上＝暗綠黃昏森林、下＝亮灰背景）：node tests/flysword-view.js <port> <輸出資料夾> [mobile]
// 懸停 6 把、劍柄近看、沿弧線飛（軌跡）、停下後軌跡收掉、玩家視角往前飛
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +process.argv[2], OUT = process.argv[3], mob = process.argv[4] === 'mobile';
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); fs.readFile(path.join(root, u), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': u.endsWith('.html') ? 'text/html' : 'text/javascript' }); r.end(d); } }); }).listen(port);
const SHOTS = [['1-hover', 'hover', 1.0], ['2-hover-pulse', 'hover', 2.2], ['3-near', 'near', 1.0], ['4-fly', 'fly', 0.32], ['5-fly-late', 'fly', 0.6], ['6-stop', 'stop', 0.5], ['9-flynear', 'flynear', 0.3], ['10-flynear-late', 'flynear', 0.55], ['7-pov', 'pov', 0.22], ['8-pov-far', 'pov', 0.4]];
(async () => { fs.mkdirSync(OUT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1500, height: 900 } });
  pg.on('pageerror', e => console.log('ERR', e.message)); pg.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.log('CONSOLE', m.text().slice(0, 1500)); });
  await pg.goto(`http://localhost:${port}/tests/flysword-view.html${mob ? '?mobile' : ''}`); await pg.waitForFunction(() => window.done, null, { timeout: 60000 });
  console.log('info', JSON.stringify(await pg.evaluate(() => window.info)));
  for (const [name, mode, t] of SHOTS) { await pg.evaluate(([m, tt]) => window.showAt(m, tt), [mode, t]); await pg.screenshot({ path: path.join(OUT, `fs-${name}${mob ? '-m' : ''}.png`) }); console.log('shot', name); }
  await b.close(); srv.close(); console.log('ok'); })();
