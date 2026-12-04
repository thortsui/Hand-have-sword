// 找 GLB 怪物哪個節點出現 NaN：node tests/glb-nan.js <port> <種類>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8980), T = process.argv[3] || 'crow';
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': u.endsWith('.js') ? 'text/javascript' : u.endsWith('.html') ? 'text/html' : 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader'] }); const pg = await b.newPage();
  await pg.goto(`http://localhost:${port}/index.html?sim`); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 });
  const r = await pg.evaluate(async (t) => { const S = window.__sim; for (let i = 0; i < 60 && !S.dbg('!!GLBMON'); i++) await new Promise(r => setTimeout(r, 250));
    S.phoneLike(true); S.vr(true); for (let i = 0; i < 60 && !S.dbg('!!VR.forest'); i++) await new Promise(r => setTimeout(r, 250));
    S.dbg(`MON.list.length = 0; MON.queue = []; MON.breakT = 1e9; MON.packing = true; const mm = monSpawn('${t}'); mm.w.x = VR.px; mm.w.z = VR.pz - 3; mm.sp = 0; MON.packing = false;`);
    for (let i = 0; i < 3; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); }
    const g = S.dbg(`(() => { const out = []; const m = MON.list[0]; m.g.updateMatrixWorld(true); m.g.traverse(o => { if (o.matrixWorld.elements.some(Number.isNaN)) out.push(o.name + '|' + o.type + ' pos:' + o.position.toArray() + ' sc:' + o.scale.toArray() + ' q:' + o.quaternion.toArray()); }); return JSON.stringify({ g: [m.g.position.toArray(), m.g.scale.toArray()], wr: m.wr, out: out.slice(0, 6) }); })()`);
    return g; const _x = S.dbg(`(() => { const m = GLBMON.createMonster('${t}', {}); const out = []; const chk = () => { m.obj.updateMatrixWorld(true); m.obj.traverse(o => { if (o.matrixWorld.elements.some(Number.isNaN)) out.push(o.name + ' pos:' + o.position.toArray().map(v=>v.toFixed?v.toFixed(2):v) + ' rot:' + [o.rotation.x,o.rotation.y,o.rotation.z].join(',') + ' sc:' + o.scale.toArray()); }); };
      chk(); const before = out.length; m.update(1/30, { moving: true, speed: 1, attack: 0, special: 0, hurt: 0 }); chk();
      const names = []; m.obj.traverse(o => names.push(o.name)); return JSON.stringify({ before, nan: out.slice(0, 8), names: names.slice(0, 30) }); })()`); }, T);
  console.log(r); await b.close(); srv.close();
})();
