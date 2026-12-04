// 御劍模式測試（V0.1.22）：3D 測試手比劍指 → 飛劍出現；往左揮／往右揮／劍指轉向左 → 飛去打那一側的怪物；往上揮（那邊沒怪物）→ 飛出去再回來
// 用法：node tests/yj-test.js <port>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8961);
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const res = await pg.evaluate(async () => {
    const S = document.getElementById('game').contentWindow.__sim;
    S.phoneLike(true); S.vr(true); S.yj(true); S.dbg('MON.queue = []; MON.breakT = 1e9; MON.list.length = 0;'); S.vrView(0, 0, 0, -0.12);
    const frame = async (pose, o) => { applyPose(POSES[pose], o); const r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); S.dbg('space.scale.setScalar(1 / (k || 1)); vrTick(1/30);'); };
    const mons = () => S.dbg(`(() => { MON.list.length = 0; MON.packing = true; for (const x of [-5, 5]) { const m = monSpawn('slime'); m.w.x = x; m.w.z = -10; m.sp = 0; m.hp = m.maxHp = 1e6; } MON.packing = false; return MON.list.length; })()`);
    const hps = () => S.dbg('MON.list.map(m => Math.round(m.maxHp - m.hp))');
    const out = {};
    const run = async (name, act) => { resetGame(); S.yj(true); S.dbg('YJ.dmax = 0; YJ.last = null;'); mons(); for (let i = 0; i < 14; i++) await frame('sword', { x: 0, y: -0.01 }); const info0 = S.yjInfo();
      await act(); for (let i = 0; i < 90; i++) await frame('sword', out.__end || { x: 0, y: -0.01 }); const info = S.yjInfo(); out[name] = { dmax: info.dmax, last: info.last, summoned: info0.log.some(l => l.startsWith('summon')), log: info.log, dmg: hps(), st: info.st }; out.__end = null; };
    // 往左揮（畫面左＝測試手 x 變大）
    await run('往左揮', async () => { for (let k = 1; k <= 4; k++) await frame('sword', { x: 0.12 * k / 4, y: -0.01 }); out.__end = { x: 0.12, y: -0.01 }; });
    await run('往右揮', async () => { for (let k = 1; k <= 4; k++) await frame('sword', { x: -0.12 * k / 4, y: -0.01 }); out.__end = { x: -0.12, y: -0.01 }; });
    // 劍指轉向左：手不動，平面轉 45°（指尖往畫面左邊倒）
    await run('劍指轉向左', async () => { for (let k = 1; k <= 6; k++) await frame('sword', { x: 0, y: -0.01, rz: -45 * k / 6 }); out.__end = { x: 0, y: -0.01, rz: -45 }; });
    await run('劍指轉向右', async () => { for (let k = 1; k <= 6; k++) await frame('sword', { x: 0, y: -0.01, rz: 45 * k / 6 }); out.__end = { x: 0, y: -0.01, rz: 45 }; });
    await run('往上揮（沒怪物）', async () => { for (let k = 1; k <= 4; k++) await frame('sword', { x: 0, y: -0.01 + 0.1 * k / 4 }); out.__end = { x: 0, y: 0.09 }; });
    // 不動：不該飛出去
    await run('不動', async () => { for (let k = 1; k <= 6; k++) await frame('sword', { x: 0, y: -0.01 }); });
    delete out.__end; return out;
  });
  res.errors = errs.slice(0, 5); console.log(JSON.stringify(res, null, 1)); await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
