// V0.1.25 真實 3D 光影：森林裡放史萊姆、騎士，中間炸一個火的半球，比較設定開／關的截圖；也量每格要多久
// 用法：node tests/shadow-test.js <port> <截圖資料夾> [mobile]
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8975), SHOT = process.argv[3] || '/data/shadow', MOB = process.argv[4] === 'mobile';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  fs.mkdirSync(SHOT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: MOB ? { width: 390, height: 844 } : { width: 1000, height: 600 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/index.html?sim${MOB ? '&mobile' : ''}`, { timeout: 120000 }); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 });
  const out = {};
  for (const on of [false, true]) {
    const r = await pg.evaluate(async (on) => {
      const S = window.__sim; document.getElementById('panel').hidden = true; S.phoneLike(true); S.vr(true); S.vrView(0, 0, 0, -0.15);
      for (let i = 0; i < 40 && !(S.dbg('!!MON1 && !!MON2 && !!VR.forest')); i++) await new Promise(r => setTimeout(r, 250));
      S.dbg(`SHADOW.on = ${on}; shadowApply();`);
      S.dbg(`MON.list.length = 0; MON.queue = []; MON.breakT = 1e9; MON.packing = true; [['slime',-2.2,-7],['slime',0,-8.5],['slime',2.2,-7],['knight',-3.8,-9.5],['mirror',3.8,-10]].forEach(([t,x,z]) => { const m = monSpawn(t); m.w.x = VR.px + x; m.w.z = VR.pz + z; m.sp = 0; m.under = false; }); MON.packing = false;`);
      for (let i = 0; i < 4; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); }
      S.dbg(`domeWorld(VR.px, VR.pz - 7.8, 2.2, 0)`);
      for (let i = 0; i < 8; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); }
      const t0 = performance.now(); for (let i = 0; i < 5; i++) S.dbg('renderer.render(VR.scene, VR.cam)'); const ms = (performance.now() - t0) / 5;
      return { ms: +ms.toFixed(1), lights: S.dbg('SHADOW.pool.length'), shadowMap: S.dbg('renderer.shadowMap.enabled'), lamp: S.dbg('VR.lamp.visible'), pool: S.dbg('JSON.stringify(SHADOW.pool.map(l=>[+l.intensity.toFixed(1), l.castShadow]))') };
    }, on);
    console.log(on, JSON.stringify(r)); await pg.waitForTimeout(200); await pg.screenshot({ timeout: 180000, path: path.join(SHOT, `shadow-${on ? 'on' : 'off'}${MOB ? '-m' : ''}.png`) }); out[on ? 'on' : 'off'] = r;
  }
  // 設定分頁
  await pg.evaluate(() => { window.__sim.dbg("openSkills('set')"); }); await pg.waitForTimeout(300); await pg.screenshot({ path: path.join(SHOT, `settings${MOB ? '-m' : ''}.png`) });
  out.tabs = await pg.evaluate(() => [...document.querySelectorAll('#skTabs button')].filter(b => !b.hidden).map(b => b.textContent));
  out.checked = await pg.evaluate(() => document.getElementById('setShadow').checked);
  out.errors = errs; console.log(JSON.stringify(out, null, 1)); await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
