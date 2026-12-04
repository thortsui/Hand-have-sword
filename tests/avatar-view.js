// 截圖連機隊友人形（四種職業一排、兩手擺姿勢）：node tests/avatar-view.js <port> <輸出資料夾> [mobile]
// 鏡頭：正面、側面、背後稍高、隊友第一人稱、左右兩組手的特寫；另外印出每個人形的三角形數與 draw call 數
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +process.argv[2], OUT = process.argv[3], mob = process.argv[4] === 'mobile';
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); fs.readFile(path.join(root, u), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': u.endsWith('.html') ? 'text/html' : 'text/javascript' }); r.end(d); } }); }).listen(port);
const SHOTS = ['front', 'side', 'back', 'fp', 'handsL', 'handsR'];
(async () => { fs.mkdirSync(OUT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1280, height: 720 } });
  pg.on('pageerror', e => console.log('ERR', e.message)); pg.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.log('CONSOLE', m.text().slice(0, 600)); });
  await pg.goto(`http://localhost:${port}/tests/avatar-view.html${mob ? '?mobile' : ''}`); await pg.waitForFunction(() => window.done, null, { timeout: 60000 });
  console.log('info', JSON.stringify(await pg.evaluate(() => [window.info, window.texMs])));
  for (const n of SHOTS) { await pg.evaluate(v => window.view(v), n); await pg.screenshot({ path: path.join(OUT, `avatar-${n}${mob ? '-m' : ''}.png`) }); console.log('shot', n); }
  await pg.evaluate(() => window.bright(true)); for (const n of ['front', 'handsL']) { await pg.evaluate(v => window.view(v), n); await pg.screenshot({ path: path.join(OUT, `avatar-${n}-bright${mob ? '-m' : ''}.png`) }); }
  await b.close(); srv.close(); console.log('ok'); })();
