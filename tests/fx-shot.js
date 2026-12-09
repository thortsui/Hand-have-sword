// 特效截圖（V0.3.1）：同一個特效在幾個時間點各截一張，拼成一張橫條圖，給人看效果用
// 用法：node tests/fx-shot.js <set> <mod> <fn> <輸出.png> [時間點逗號分隔，預設 0.2,0.5,0.9,1.4] [bg] [args JSON] [寬x高，預設 480x360]
//   例：node tests/fx-shot.js fx1 fire createExplosion out.png 0.1,0.3,0.6,1.0 forest '{"el":0}'
// 只開一個無頭 Chromium（SwiftShader，筆電不會太熱）；印出每一張的 tris／draws／programs／ms
const path = require('path'), http = require('http'), fs = require('fs');
const pwPath = (() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const { chromium } = require(pwPath);
const root = path.join(__dirname, '..');
const [set, mod, fn, out, ts = '0.2,0.5,0.9,1.4', bg = 'forest', args = '{}', size = '480x360'] = process.argv.slice(2);
const [W, H] = size.split('x').map(Number);
const types = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.glb': 'model/gltf-binary' };
const srv = http.createServer((q, r) => { const f = path.join(root, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': types[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(0, async () => {
  const port = srv.address().port, b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const pg = await b.newPage({ viewport: { width: W, height: H } }); const errs = []; pg.on('pageerror', e => errs.push(e.message)); pg.on('console', m => { if (m.type() === 'error') errs.push(m.text().slice(0, 200)); });
  const shots = [];
  for (const t of ts.split(',')) {
    await pg.goto(`http://localhost:${port}/tests/fx-view.html?set=${set}&mod=${mod}&fn=${fn}&t=${t}&bg=${bg}&args=${encodeURIComponent(args)}`);
    await pg.waitForFunction(() => window.__ready, null, { timeout: 20000 }).catch(() => {});
    const info = await pg.evaluate(() => window.__info); console.log(`t=${t}`, JSON.stringify(info));
    shots.push(await pg.screenshot());
  }
  // 拼成一條：用頁面 canvas 把幾張併起來
  const strip = await pg.evaluate(async (bufs) => {
    const imgs = await Promise.all(bufs.map(b64 => new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = 'data:image/png;base64,' + b64; })));
    const c = document.createElement('canvas'); c.width = imgs.reduce((s, i) => s + i.width, 0); c.height = imgs[0].height; const x = c.getContext('2d'); let ox = 0; for (const i of imgs) { x.drawImage(i, ox, 0); ox += i.width; } return c.toDataURL('image/png').split(',')[1];
  }, shots.map(s => s.toString('base64')));
  fs.writeFileSync(out, Buffer.from(strip, 'base64'));
  if (errs.length) console.log('ERRORS', errs.slice(0, 5).join(' | '));
  await b.close(); srv.close();
});
