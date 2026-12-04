// V0.1.27 Blender 模型（assets/models/*.glb）在遊戲森林裡的近照：node tests/glb-view.js <port> <截圖資料夾> [種類,種類]
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8979), SHOT = process.argv[3] || '/data/glb', TYPES = (process.argv[4] || 'icehog').split(',');
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.glb': 'model/gltf-binary' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  fs.mkdirSync(SHOT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 900, height: 560 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message)); pg.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') errs.push(m.type() + ': ' + m.text().slice(0, 160)); });
  await pg.goto(`http://localhost:${port}/index.html?sim`, { timeout: 120000 }); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 });
  const out = {};
  for (const t of TYPES) {
    out[t] = await pg.evaluate(async (t) => { const S = window.__sim; document.getElementById('panel').hidden = true; S.phoneLike(true); S.vr(true); S.vrView(0, 0, 0, -0.18);
      for (let i = 0; i < 60 && !S.dbg('!!VR.forest && !!GLBMON && !!MON2'); i++) await new Promise(r => setTimeout(r, 250));
      S.dbg(`SHADOW.on = false; shadowApply(); MON.list.length = 0; MON.queue = []; MON.breakT = 1e9; MON.packing = true; [[-0.9, -2.6, 0.6], [0.9, -3.4, -0.7]].forEach(([x, z, ry]) => { const m = monSpawn('${t}'); m.w.x = VR.px + x; m.w.z = VR.pz + z; m.sp = 0; m.under = false; m.ry0 = ry; }); MON.packing = false;`);
      for (let i = 0; i < 8; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); }
      return { bbox: S.dbg('MON.list.map(m => { const b = new THREE.Box3().setFromObject(m.g); return [b.min.x, b.min.y, b.min.z, b.max.x, b.max.y, b.max.z].map(v => +v.toFixed(2)).join(",") + " vis:" + m.g.visible + " wy:" + (m.wy||0).toFixed(2); }).join(" | ")'), cam: S.dbg('[VR.cam.position.x, VR.cam.position.y, VR.cam.position.z].map(v=>+v.toFixed(2)).join(",")'), glb: S.dbg('GLBMON ? GLBMON.has("' + t + '") : false'), modType: S.dbg('MON.list.map(m => m.mod ? (m.mod.bodyMeshes && m.mod.tint && !m.mod.radius ? "glb" : "proc") : "none").join(",")') }; }, t);
    await pg.waitForTimeout(300); await pg.screenshot({ timeout: 240000, path: path.join(SHOT, `glb-${t}.png`) });
  }
  out.errors = errs.filter(e => !/XNNPACK|toNonIndexed/.test(e)); console.log(JSON.stringify(out, null, 1)); await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
