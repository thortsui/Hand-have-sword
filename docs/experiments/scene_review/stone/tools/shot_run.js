// 無頭瀏覽器：用遊戲的 town.js / forest2.js 建場景，匯出三角形 JSON；也可依 shots.json 拍近照
// node scene_dump.js <port> <scene> <out.json> [shots.json outdir]
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const ROOT = 'D:/Documents/ThorWorkSpace/MR Sword game', HERE = __dirname;
const [port, scene, out, shotsFile, outdir] = [+process.argv[2], process.argv[3], process.argv[4], process.argv[5], process.argv[6]];
const TYPE = { '.html': 'text/html', '.js': 'text/javascript', '.jpg': 'image/jpeg', '.png': 'image/png', '.glb': 'model/gltf-binary', '.json': 'application/json' };
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); const f = u === '/__dump.html' ? path.join(HERE, 'shot.html') : path.join(ROOT, u);
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': TYPE[path.extname(f)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const pg = await b.newPage({ viewport: { width: 1000, height: 750 } });
  pg.on('pageerror', e => console.log('ERR', e.message)); pg.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.log('CONSOLE', m.text().slice(0, 300)); });
  await pg.goto(`http://localhost:${port}/__dump.html?scene=${scene}`); await pg.waitForFunction(() => window.ready, null, { timeout: 300000 });
  console.log('glbOk', await pg.evaluate(() => window.glbOk));
  if (out && out !== '-') { const s = await pg.evaluate(() => '{"meshes":[],"extras":[]}'); fs.writeFileSync(out, s); const j = JSON.parse(s); console.log('meshes', j.meshes.length, 'extras', j.extras.length, 'skipped', JSON.stringify(j.extras.filter(e => e.type === 'skipped-large'))); }
  if (shotsFile) { fs.mkdirSync(outdir, { recursive: true }); for (const s of JSON.parse(fs.readFileSync(shotsFile, 'utf8'))) { await pg.evaluate(a => window.shotLook(...a), s.cam); await pg.screenshot({ path: path.join(outdir, s.name + '.jpg'), type: 'jpeg', quality: 85 }); if (s.mask) { await pg.evaluate(() => window.mask(true)); await pg.evaluate(a => window.shotLook(...a), s.cam); await pg.screenshot({ path: path.join(outdir, s.name + '_mask.png'), type: 'png' }); await pg.evaluate(() => window.mask(false)); } console.log('shot', s.name); } }
  await b.close(); srv.close();
})();
