// 程式場景（森林、城門）各畫質的三角形匯出 → parts.json，給 tools/scene_dump_audit.py 跑共面（R20）、懸空（R01）
// 用法：node tests/scene-dump-v0312.js <輸出資料夾> [forest,gate] [0,1,2,3]
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = 8976, OUT = process.argv[2], SC = (process.argv[3] || 'forest,gate').split(','), DS = (process.argv[4] || '0,1,2,3').split(',').map(Number);
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp' };
const srv = http.createServer((q, r) => { const f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
(async () => { fs.mkdirSync(OUT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  for (const s of SC) for (const d of DS) {
    const p = await b.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
    await p.goto(`http://localhost:${PORT}/tests/scene-dump-v0312.html?s=${s}&d=${d}`); await p.waitForFunction(() => window.done, null, { timeout: 180000 });
    const js = await p.evaluate(() => JSON.stringify(window.dump));
    const f = path.join(OUT, `${s}_d${d}.parts.json`); fs.writeFileSync(f, js); console.log(f, (js.length / 1e6).toFixed(1) + ' MB', errs.length ? 'ERR ' + errs.join('|') : '');
    await p.close(); }
  await b.close(); srv.close(); })();
