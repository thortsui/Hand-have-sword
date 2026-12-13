// 用法：node shoot.js  → 在 veg/ 底下存 <名稱>.png 與 <名稱>_mask.png
const http = require('http'), fs = require('fs'), path = require('path'); const { chromium } = require(process.env.APPDATA + '/npm/node_modules/playwright');
const ROOT = 'D:/Documents/ThorWorkSpace/MR Sword game', SP = __dirname, PORT = 8971;
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.bin': 'application/octet-stream' };
http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]); let f = u.startsWith('/sp/') ? path.join(SP, u.slice(4)) : path.join(ROOT, u); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const JOBS = JSON.parse(fs.readFileSync(path.join(SP, process.argv[2] || 'jobs.json'), 'utf8'));
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
  for (const job of JOBS) {
    const p = await b.newPage({ viewport: { width: job.w || 960, height: job.h || 540 } }); const errs = [];
    p.on('pageerror', e => console.log('PE', e.message)); p.on('console', m => console.log('C', m.type(), m.text().slice(0, 200)));
    await p.goto(`http://127.0.0.1:${PORT}/sp/view.html?${job.q}`); await p.waitForFunction('window.ready', null, { timeout: 300000 });
    if (job.title) { await p.evaluate(s => window.titleStep(s), job.title); }
    for (const s of job.shots) {
      if (s.cam) await p.evaluate(c => window.place(...c), s.cam);
      const r = await p.evaluate(() => window.shot());
      for (const [k, v] of [['', r.img], ['_mask', r.mask]]) fs.writeFileSync(path.join(SP, s.n + k + '.png'), Buffer.from(v.split(',')[1], 'base64'));
      console.log('shot', s.n);
    }
    if (errs.length) console.log(job.q, 'ERRS', errs.slice(0, 5));
    await p.close();
  }
  await b.close(); process.exit(0);
})();
