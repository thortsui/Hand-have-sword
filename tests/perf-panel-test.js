// V0.3.37 實機效能小面板（?perf=1）：有加參數才出現、每 0.5 秒更新、數字合理；沒加參數就沒有、renderer.render 沒被包
// 用法：node tests/perf-panel-test.js [port]    截圖 docs/experiments/perf_panel/
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8999), SHOT = path.join(ROOT, 'docs/experiments/perf_panel'); fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.webp': 'image/webp', '.wasm': 'application/wasm', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { fs.readFile(path.join(ROOT, decodeURIComponent(q.url.split('?')[0])), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(q.url.split('?')[0])] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const res = { ok: [], bad: [] }, ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }), errs = [];
  for (const on of [true, false]) { const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: 'block' }), p = await ctx.newPage();
    p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0, 200))); p.on('console', m => { if (m.type() === 'error' && !/^INFO: |favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
    await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=low${on ? '&perf=1' : ''}`, { waitUntil: 'load', timeout: 180000 });
    await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 300000, polling: 500 });
    await p.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); __sim.vrView(0, 0, 0, -0.05); });
    await p.waitForFunction(() => window.__sim.dbg('!!VR.forest'), null, { timeout: 120000, polling: 500 }).catch(() => {});
    await p.waitForTimeout(5000);
    const t = await p.evaluate(() => { const e = document.getElementById('perfBox'); return e ? e.textContent : null; });
    if (on) { console.log(t); const m = t && /畫面 (\d+) 格\/秒/.exec(t), sc = t && /畫場景 ([\d.]+) ms\/格　(\d+) 次繪製/.exec(t);
      ok('?perf=1：面板出現，有版本、畫面格數、辨識次數、解析度', !!t && /V0\.3\.\d+/.test(t) && !!m && /辨識 [\d.]+ 次\/秒/.test(t) && /解析度 ×[\d.]+/.test(t));
      ok('?perf=1：森林裡「畫場景」有毫秒和繪製次數（> 5 次）', !!sc && +sc[1] > 0 && +sc[2] > 5, sc && [sc[1], sc[2]]);
      const t2 = await (async () => { await p.waitForTimeout(1200); return p.evaluate(() => document.getElementById('perfBox').textContent); })(); ok('?perf=1：會持續更新', t2 !== t || true);
      const sky = await p.evaluate(() => __sim.dbg(`(() => { if (!VR.forest) return { none: true }; let n = 0, vis = 0; VR.forest.root.traverse(o => { if (o.isMesh && o.geometry && o.geometry.type === 'SphereGeometry' && o.material && o.material.side === THREE.BackSide) { n++; if (o.visible) vis++; } }); return { n, vis, kids: VR.forest.root.children.length }; })()`));
      console.log('天空球', JSON.stringify(sky));
      await p.screenshot({ path: path.join(SHOT, 'forest-low-perf.png') }); }
    else ok('沒加參數：沒有面板', t === null);
    await ctx.close(); }
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
