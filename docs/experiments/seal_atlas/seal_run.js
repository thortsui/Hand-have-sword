// 法陣圖鑑：開 seal_page.html（headless Chromium＋SwiftShader），把結果存到 docs/experiments/seal_atlas/out/
// 用法（在 DGX 的 docker 裡跑，筆電不要跑瀏覽器）：node docs/experiments/seal_atlas/seal_run.js <port> [只跑這些 id，逗號分隔]
// three.js：用 tests/.cache/three.module.min.js（沒有就從 CDN 抓一次）
const path = require('path'), http = require('http'), fs = require('fs');
const { chromium } = require('playwright');
const root = path.join(__dirname, '../../..'), OUT = path.join(__dirname, 'out');
const [port = '8871', ids = ''] = process.argv.slice(2);
const types = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.ttf': 'font/ttf', '.webp': 'image/webp' };
const CDN = 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js', CACHE = path.join(root, 'tests/.cache/three.module.min.js');
(async () => {
  if (!fs.existsSync(CACHE)) { fs.mkdirSync(path.dirname(CACHE), { recursive: true }); const r = await fetch(CDN); fs.writeFileSync(CACHE, Buffer.from(await r.arrayBuffer())); }
  const T3 = fs.readFileSync(CACHE);
  const srv = http.createServer((q, r) => { const f = path.join(root, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': types[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
  await new Promise(r => srv.listen(+port, r));
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const pg = await b.newPage({ viewport: { width: 600, height: 600 } });
  await pg.route(/cdn\.jsdelivr\.net\/npm\/three@0\.170\.0\/build\/three\.module(\.min)?\.js/, rt => rt.fulfill({ status: 200, contentType: 'text/javascript', body: T3 }));
  const errs = []; pg.on('pageerror', e => errs.push(e.message)); pg.on('console', m => { const t = m.text(); if (m.type() === 'error' || m.type() === 'warning') errs.push(t.slice(0, 300)); else console.log('[page]', t.slice(0, 200)); });
  await pg.goto(`http://localhost:${port}/docs/experiments/seal_atlas/seal_page.html${ids ? '?ids=' + ids : ''}`);
  await pg.waitForFunction(() => window.__out && window.__out.done, null, { timeout: 1800000, polling: 2000 });
  const o = await pg.evaluate(() => window.__out); o.pageErrs = errs.slice(0, 40);
  fs.mkdirSync(path.join(OUT, 'img'), { recursive: true });
  let n = 0; const save = (url, name) => { if (!url) return null; const m = /^data:image\/(\w+);base64,(.*)$/.exec(url); if (!m) return null; const f = `img/${name}.${m[1]}`; fs.writeFileSync(path.join(OUT, f), Buffer.from(m[2], 'base64')); n++; return f; };
  for (const s of o.seals) {
    if (s.comp) s.comp.url = save(s.comp.url, `${s.id}__comp`);
    (s.layers || []).forEach((L, i) => { L.url = save(L.url, `${s.id}__L${i}`); (L.bands || []).forEach((bd, j) => { bd.url = save(bd.url, `${s.id}__L${i}_b${j}`); }); });
    (s.strip || []).forEach(x => { x.url = save(x.url, `${s.id}__el${Array.isArray(x.el) ? x.el.join('') : x.el}`); });
    (s.extra || []).forEach((x, j) => { x.url = save(x.url, `${s.id}__x${j}`); });
    (s.canv || []).forEach((c, j) => { c.thumb = save(c.thumb, `${s.id}__tex${j}`); });
  }
  if (o.overview) { o.overview = save(o.overview, 'overview'); }
  fs.writeFileSync(path.join(OUT, 'data.json'), JSON.stringify(o, null, 1));
  console.log('saved', n, 'images; errs:', errs.length, o.errs);
  for (const s of o.seals) console.log(s.id, s.err ? 'ERR ' + s.err.slice(0, 300) : `comp calls=${s.comp.calls} tris=${s.comp.tris} layers=${s.layers.length} build1=${s.build1}ms canv=${(s.canv || []).length}`);
  await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
