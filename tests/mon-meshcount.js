// 森林（手機參數）每種怪物在遊戲裡實際有幾個可見 mesh（含警示環、影子等附加物）：node tests/mon-meshcount.js <port>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8989);
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': u.endsWith('.js') ? 'text/javascript' : u.endsWith('.html') ? 'text/html' : 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 390, height: 844 } }); const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/index.html?sim&mobile`, { timeout: 120000 }); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 });
  const r = await pg.evaluate(async () => {
    const S = window.__sim; document.getElementById('panel').hidden = true; S.phoneLike(true); S.vr(true);
    for (let i = 0; i < 80 && !S.dbg('!!GLBMON && GLBMON.TYPES.every(t => GLBMON.has(t)) && !GLB_WAIT'); i++) await new Promise(r => setTimeout(r, 250));
    S.dbg('MON.queue = []; MON.breakT = 1e9; MON.list.forEach(monFree); MON.list.length = 0;');
    const cnt = () => S.dbg('(() => { let n = 0; VR.scene.traverse(o => { if (o.isMesh || o.isPoints || o.isLine || o.isSprite) { let v = true, p = o; while (p) { if (!p.visible) { v = false; break; } p = p.parent; } if (v) n++; } }); return n; })()');
    const out = {};
    for (const t of ['knight', 'crow', 'icehog', 'slime', 'bat', 'golem', 'lizard', 'boss']) {
      const n0 = cnt(); S.dbg(`(() => { MON.packing = true; const m = monSpawn('${t}'); MON.packing = false; m.w.x = 0; m.w.z = -8; })()`); for (let i = 0; i < 10; i++) S.monTick(1 / 30);
      const names = S.dbg(`(() => { const m = MON.list[MON.list.length - 1]; const a = {}; (m.g || m.obj || m.grp).traverse(o => { if (o.isMesh) { const k = (o.name || o.material?.type || '?').replace(/[0-9]+$/, ''); a[k] = (a[k] || 0) + 1; } }); return JSON.stringify(a).slice(0, 300); })()`);
      out[t] = { scene: cnt() - n0, n: S.dbg('MON.list.length'), names };
      S.dbg('MON.list.forEach(monFree); MON.list.length = 0;');
    }
    return out;
  });
  console.log(JSON.stringify(r, null, 1), JSON.stringify(errs.slice(0, 3))); await b.close(); srv.close();
})();
