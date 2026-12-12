// 連印疊陣（2026-12-11）測試：3D 測試手 → 真的 MediaPipe → 遊戲。比長連招（冰訣→4→1→3→4→3、冰訣→火訣→4→1），每比完一個手勢看手臂後面疊了幾圈、每圈什麼屬性；張開放出去之後要收掉
// 2026-12-12：疊陣改成一圈套一圈（內圈＝起手屬性，接別的屬性起手式換色，接數字同色）→ 多記每圈的屬性 els
// 用法：node tests/stack-test.js [port] [截圖資料夾]（在 DGX 的 Docker 裡跑）。模式：鏡頭打怪（正交）、森林（VR 視角）
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8932), SHOT = process.argv[3];
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.glb': 'model/gltf-binary' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1600, height: 760 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&game=fm%3D0&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  await pg.evaluate(() => { const f = document.getElementById('game'); f.width = 960; f.height = 540; f.style.left = '640px'; });
  const out = {};
  for (const md of ['flat', 'forest']) {
    await pg.evaluate(md => { const S = document.getElementById('game').contentWindow.__sim, D = document.getElementById('game').contentDocument; D.getElementById('panel').hidden = true; D.getElementById('toast').style.display = 'none';
      S.phoneLike(true); if (md === 'forest') { S.vr(true); S.vrView(0, 0, 0, -0.05); } else { S.vr(false); S.monster(true); } S.dbg('MON.queue = []; MON.breakT = 1e9; monClear(); tutHide(false);'); resetGame(); }, md);
    await pg.waitForTimeout(md === 'forest' ? 2500 : 500);
    const res = [];
    for (const SEQ of [['mr', 'four', 'point', 'three', 'four', 'three'], ['mr', 'sword', 'four', 'point']]) { const rec = [];
    for (let s = 0; s < SEQ.length; s++) {
      const r = await pg.evaluate(async ([ps, md]) => { const S = document.getElementById('game').contentWindow.__sim;
        for (let i = 0; i < 16; i++) { applyPose(POSES[ps], { x: 0.06, y: -0.01 }); const r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); if (md === 'forest') S.dbg('space.scale.setScalar(1 / (k || 1)); vrTick(1/30);'); }
        return S.dbg(`({ ps: G.slice(0, 2).map(g => g.ps), k: C.slice(0, 2).map(c => c.hint && c.hint[0] ? c.hint[0].k : 0), layers: STACK.slots.map(s => (s && s.g.visible ? s.L.filter(l => l.on).length : 0)), els: STACK.slots.map(s => (s && s.g.visible ? s.L.filter(l => l.on).map(l => l.el).join(',') : '')), seq: C.slice(0, 2).map(c => c.seq.map(x => x.p).join('>')) })`); }, [SEQ[s], md]);
      rec.push({ 比: SEQ[s], ...r });
      const n = Math.max(0, ...r.layers);
      if (SHOT && [2, 4, 6].includes(n)) { await pg.waitForTimeout(150); await pg.screenshot({ path: `${SHOT}/stack-${md}-${SEQ[1]}-${n}.png`, clip: { x: 640, y: 0, width: 960, height: 540 } }); }
    }
    // 張開：放出去，0.6 秒後疊陣要收掉
    const after = await pg.evaluate(async md => { const S = document.getElementById('game').contentWindow.__sim;
      for (let i = 0; i < 30; i++) { applyPose(POSES.open, { x: 0.06, y: -0.01 }); const r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); if (md === 'forest') S.dbg('space.scale.setScalar(1 / (k || 1)); vrTick(1/30);'); }
      return S.dbg(`({ layers: STACK.slots.map(s => (s && s.g.visible ? s.L.filter(l => l.on).length : 0)), log: fireLog.filter(x => /^(cast|skill|seq)/.test(x)).slice(-3) })`); }, md);
    res.push({ 連招: SEQ.join('>'), 每一步: rec, 放出去後: after }); }
    out[md] = res;
    // 亮背景：同一個 5 層（直接指定）畫在白色背景上
    if (SHOT) { await pg.evaluate(md => { const S = document.getElementById('game').contentWindow.__sim; S.dbg(`(() => { const p = ${md === 'forest' ? "space.worldToLocal(VR.cam.localToWorld(new V3(0.05, -0.05, -0.7)))" : 'new V3(0.02, 0, 0)'}; const q = ${md === 'forest' ? "space.worldToLocal(VR.cam.localToWorld(new V3(0.17, -0.05, -0.7)))" : 'new V3(0.10, 0, 0)'}; STACK.force = { i: 0, els: [1, 1, 0, 0, 2, 3], p, d: p.distanceTo(q) }; ${md === 'forest' ? '' : 'scene.background = new THREE.Color(0xf4f1ea);'} })()`); for (let i = 0; i < 20; i++) { S.step(1 / 30); if (md === 'forest') S.dbg('vrTick(1/30)'); } }, md);
      await pg.waitForTimeout(200); await pg.screenshot({ path: `${SHOT}/stack-${md}-force6${md === 'forest' ? '' : '-bright'}.png`, clip: { x: 640, y: 0, width: 960, height: 540 } });
      await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.dbg('STACK.force = null; scene.background = null;'); for (let i = 0; i < 20; i++) S.step(1 / 30); }); }
  }
  console.log(JSON.stringify(out, null, 1)); console.log('PAGEERRORS', JSON.stringify(errs.slice(0, 5)));
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
