// 森林（V0.1.23）：怪物出現距離 45～55 公尺、小怪 3 隻一群（每隻 1/3 血）；丟出去的球落地 → 地上半球（停約 0.8 秒）；截圖
// 用法：node tests/forest-pack-test.js <port> [截圖資料夾]
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8971), SHOT = process.argv[3] || '';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 600 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/index.html?sim`, { timeout: 120000 });
  await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 });
  const res = await pg.evaluate(async () => {
    const S = window.__sim; document.getElementById('panel').hidden = true; S.phoneLike(true); S.vr(true); S.vrView(0, 0, 0, -0.1);
    for (let i = 0; i < 60 && !S.dbg('!!(FX3X.dome && FX3X.dome.createDome)'); i++) await new Promise(r => setTimeout(r, 200));
    const out = { domeLoaded: S.dbg('!!(FX3X.dome && FX3X.dome.createDome)') };
    // 1. 一波怪物全部生出來：數量、距離、血量
    S.dbg('MON.list.length = 0; MON.wave = 1; MON.queue = ["slime", "bat", "slime", "golem"]; MON.breakT = 0;');
    const one = S.dbg(`(() => { const L0 = MON.list.length; const T = MON.queue.slice(); const res = []; for (const t of T) { const before = MON.list.length; monSpawn(t); res.push({ type: t, made: MON.list.length - before }); } MON.queue.length = 0;
      return { res, mons: MON.list.map(m => ({ type: m.type, d: +Math.hypot(m.w.x - VR.px, m.w.z - VR.pz).toFixed(1), hp: +m.hp.toFixed(2), pk: m.pk || 1 })) }; })()`);
    out.wave = one;
    // 2. 球落地 → 半球：在前方 12 公尺的地上爆炸
    S.dbg('MON.list.length = 0;');
    const d0 = S.dbg(`(() => { const w = new V3(VR.px, 0.05, VR.pz - 12); const p = space.worldToLocal(w.clone()); domeAt(p, 0.25 * fxS() * 1.4 * FX_K, 0); return vrDomes.length; })()`);
    const life = []; for (let i = 0; i < 60; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30); tickFx3d(1/30);'); life.push(S.dbg('vrDomes.length')); if (i === 8) out.domeR = S.dbg('vrDomes[0] ? +vrDomes[0].h.obj.scale.x.toFixed(2) : null'); }
    out.dome = { made: d0, aliveFrames: life.filter(Boolean).length, err: S.dbg('fx3dErr.slice(0, 3)'), why: S.dbg('[MON.vr, !!VR.scene, !!FX3X.dome, typeof (FX3X.dome && FX3X.dome.createDome)]') };
    return out;
  });
  if (SHOT) {   // 史萊姆新顏色：前方排 6 隻
    await pg.evaluate(() => { const S = window.__sim; S.dbg(`MON.list.length = 0; MON.packing = true; for (let k = 0; k < 6; k++) { const m = monSpawn('slime'); m.w.x = VR.px - 6 + k * 2.4; m.w.z = VR.pz - 9; m.sp = 0; } MON.packing = false;`); for (let i = 0; i < 5; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); } });
    await pg.waitForTimeout(300); await pg.screenshot({ path: path.join(SHOT, 'slimes.png') }); await pg.evaluate(() => window.__sim.dbg('for (const m of MON.list.slice()) monKill(m, false)'));
   // 截圖：6 種元素各一個半球排在前方地上
    await pg.evaluate(() => { const S = window.__sim; S.dbg(`for (let e = 0; e < 6; e++) { const w = new V3(VR.px - 7.5 + e * 3, 0.05, VR.pz - 11); domeAt(space.worldToLocal(w.clone()), 0.25 * fxS() * 1.4 * FX_K, e); }`); for (let i = 0; i < 10; i++) S.dbg('vrTick(1/30); tickFx3d(1/30);'); });
    await pg.waitForTimeout(300); await pg.screenshot({ path: path.join(SHOT, 'forest-dome.png') });
  }
  res.errors = errs.slice(0, 5); console.log(JSON.stringify(res, null, 1)); await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
