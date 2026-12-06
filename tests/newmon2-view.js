// V0.1.28 新怪物近照（骷髏士兵、中式殭屍：有符／跳起來／暴走）：node tests/newmon2-view.js <port> <輸出資料夾>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8991), OUT = process.argv[3] || '/data/newmon2';
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': u.endsWith('.js') ? 'text/javascript' : u.endsWith('.html') ? 'text/html' : 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1200, height: 640 } }); const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/index.html?sim`, { timeout: 120000 }); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 });
  for (const BRIGHT of [false, true]) {
    const info = await pg.evaluate(async (BRIGHT) => { const S = window.__sim; document.getElementById('panel').hidden = true; S.phoneLike(true); S.vr(true); S.vrView(0, 0, 0, -0.1);
      for (let i = 0; i < 80 && !S.dbg('!!VR.forest && !!GLBMON && GLBMON.has("skeleton") && GLBMON.has("jiangshi")'); i++) await new Promise(r => setTimeout(r, 250));
      S.dbg('MON.list.forEach(monFree); MON.list.length = 0; MON.queue = []; MON.breakT = 1e9; MON.packing = true;');
      const L = [['skeleton', -3.2, -4.2], ['skeleton', -2.0, -5.0], ['skeleton', -0.9, -4.4], ['jiangshi', 0.8, -4.6], ['jiangshi', 2.2, -4.6], ['jiangshi', 3.6, -4.6]];
      L.forEach(([t, x, z]) => S.dbg(`(() => { const m = monSpawn('${t}'); m.w.x = VR.px + ${x}; m.w.z = VR.pz + ${z}; m.sp = 0; })()`));
      S.dbg('MON.packing = false;');
      if (BRIGHT) S.dbg('VR.forest.root.children.forEach(o => { if (!o.isLight) o.visible = false; }); VR.scene.background = new THREE.Color(0xd8d4cc); VR.scene.fog = null;');
      S.dbg('(() => { const j = MON.list.filter(m => m.type === "jiangshi"); const r = j[2]; for (let k = 0; k < 3; k++) monHurt(r, 0.2, -1, true); })()');
      for (let i = 0; i < 14; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); }
      return S.dbg('JSON.stringify(MON.list.map(m => [m.type, m.mod ? "mod" : m.m1 ? "m1" : "old", !!m.rage, +(m.w.y || 0).toFixed(2)]))'); }, BRIGHT);
    await pg.waitForTimeout(400); await pg.screenshot({ timeout: 240000, path: path.join(OUT, BRIGHT ? 'nm-bright.png' : 'nm.png') }); console.log(info);
  }
  console.log(JSON.stringify({ errors: errs })); await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
