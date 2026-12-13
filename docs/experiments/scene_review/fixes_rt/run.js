// 用法：node run.js <jobs.json>   （一次只開一個無頭瀏覽器）
// job：{ q, title?, shots?: [{ n, cam? }], dump?: 檔名, perf?: true, eval?: '…' }
// 伺服器：/sp/ → 本資料夾；/B/fx3d/{town,forest2,title}.js → before/（git HEAD）；其他 /B/fx3d/* → 專案 fx3d；其餘 → 專案根目錄
const http = require('http'), fs = require('fs'), path = require('path'); const { chromium } = require(process.env.APPDATA + '/npm/node_modules/playwright');
const ROOT = 'D:/Documents/ThorWorkSpace/MR Sword game', SP = __dirname, PORT = 8977;
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png' };
http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]), f;
  if (u.startsWith('/sp/')) f = path.join(SP, u.slice(4));
  else if (u.startsWith('/B/fx3d/')) { const b = path.join(SP, 'before/fx3d', u.slice(8)); f = fs.existsSync(b) ? b : path.join(ROOT, 'fx3d', u.slice(8)); }
  else f = path.join(ROOT, u);
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const JOBS = JSON.parse(fs.readFileSync(path.join(SP, process.argv[2]), 'utf8')); const OUT = path.join(SP, 'out'); fs.mkdirSync(OUT, { recursive: true });
const results = {};
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
  for (const job of JOBS) {
    const p = await b.newPage({ viewport: { width: 960, height: 540 } });
    p.on('pageerror', e => console.log('PE', job.q, e.message)); p.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.log('C', m.type(), m.text().slice(0, 300)); });
    const t0 = Date.now();
    await p.goto(`http://127.0.0.1:${PORT}/sp/rt.html?${job.q}`); await p.waitForFunction('window.ready', null, { timeout: 600000 });
    const R = results[job.id || job.q] = { buildSec: (Date.now() - t0) / 1000 };
    if (job.title) await p.evaluate(s => window.titleStep(s), job.title);
    for (const s of job.shots || []) { if (s.cam) await p.evaluate(c => window.place(...c), s.cam); await p.evaluate(() => window.shot()); await p.screenshot({ path: path.join(OUT, s.n + '.jpg'), type: 'jpeg', quality: 85 }); if (s.perf) R['perf_' + s.n] = await p.evaluate(() => window.perf(10)); console.log('shot', s.n); }
    if (job.perf) { if (job.perfCam) await p.evaluate(c => window.place(...c), job.perfCam); R.perf = await p.evaluate(() => window.perf(10)); }
    if (job.eval) R.eval = await p.evaluate(job.eval);
    if (job.dump) { const s = await p.evaluate(() => window.dump()); fs.writeFileSync(path.join(OUT, job.dump), s); R.dumpMeshes = JSON.parse(s).meshes.length; }
    console.log(job.id || job.q, JSON.stringify(R).slice(0, 600));
    await p.close();
  }
  await b.close(); fs.writeFileSync(path.join(OUT, 'results_' + path.basename(process.argv[2])), JSON.stringify(results, null, 1)); process.exit(0);
})();
