// body-preset：載入時間＋記憶體（森林模式；從 monswap-test.js 的載入段改）。用法：node hb-load.js <遊戲資料夾> <port>
// 量：頁面開到 __runeOK 的時間、按 glbGo() 到 15 種 GLB 全部載入（GLBMON.has）的時間、每種生 2 隻跑 3 秒後的 JS heap（Chromium performance.memory）、renderer.info
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const ROOT = process.argv[2], port = +(process.argv[3] || 8990);
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.glb': 'model/gltf-binary', '.webmanifest': 'application/manifest+json' };
http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(ROOT, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--enable-precise-memory-info'] }); const pg = await b.newPage({ viewport: { width: 900, height: 560 } });
  const errs = []; pg.on('pageerror', e => errs.push('PE ' + e.message));
  const t0 = Date.now(); await pg.goto('http://localhost:' + port + '/index.html?sim', { timeout: 120000 }); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 }); const tPage = Date.now() - t0;
  const r = await pg.evaluate(async () => { const S = window.__sim; document.getElementById('panel').hidden = true; S.phoneLike(true); S.vr(true); S.vrView(0, 0, 0, -0.12);
    for (let i = 0; i < 240 && !S.dbg('!!VR.forest && !!GLBMON && !!MON2'); i++) await new Promise(r => setTimeout(r, 100));
    const h0 = performance.memory.usedJSHeapSize; const t1 = performance.now(); S.dbg('glbGo()');
    for (let i = 0; i < 2400 && !S.dbg('GLBMON.TYPES.every(t => GLBMON.has(t))'); i++) await new Promise(r => setTimeout(r, 25));
    const tGlb = performance.now() - t1; const h1 = performance.memory.usedJSHeapSize;
    S.dbg('MON.list.length = 0; MON.queue = []; MON.breakT = 1e9; MON.hp = MON.maxHp = 1e6; MON.packing = true; for (const t of GLBMON.TYPES) for (let k = 0; k < 2; k++) { const m = monSpawn(t); m.w.x = VR.px + (Math.random() - 0.5) * 8; m.w.z = VR.pz - 6 - Math.random() * 6; } MON.packing = false;');
    for (let i = 0; i < 90; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); }
    const h2 = performance.memory.usedJSHeapSize; const info = S.dbg('JSON.stringify(VR.renderer ? { geo: VR.renderer.info.memory.geometries, tex: VR.renderer.info.memory.textures } : null)');
    return { tGlb: Math.round(tGlb), heapBeforeMB: +(h0 / 1048576).toFixed(1), heapAfterGlbMB: +(h1 / 1048576).toFixed(1), heapAfterSpawnMB: +(h2 / 1048576).toFixed(1), info }; });
  console.log('LOAD ' + JSON.stringify({ tPage, ...r, errs })); await b.close(); process.exit(0);
})().catch(e => { console.log('FAIL ' + e.message); process.exit(1); });
