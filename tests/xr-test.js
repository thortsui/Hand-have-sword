// V0.1.25：Quest 3（WebXR 手部追蹤）手勢判斷測試。用 3D 測試手（WebXR generic-hand，骨頭名稱＝WebXR 25 個關節）的骨頭世界座標，
// 走遊戲的 MR 路徑（xrHands → xrIface → slotHands → smoothHands → debounceHands → tickState／tickFire），跟手機鏡頭（MediaPipe）路徑是同一套判斷。
// 兩種朝向：掌心朝頭盔、手背朝頭盔（戴頭盔看自己的手）。用法：node tests/xr-test.js <port>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8990);
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.glb': 'model/gltf-binary' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message)); pg.on('frameattached', f => {});
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?nomp`, { timeout: 180000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim && document.getElementById('game').contentWindow.__runeOK, null, { timeout: 180000 });
  // 遊戲切到 MR 模式（不開真的 XR session）：關掉遊戲自己的迴圈，每格由測試餵關節
  await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim;
    S.dbg(`renderer.setAnimationLoop(null); mode = 'xr'; resetState(); window.__xt = 0;
      window.__xrFeed = (J, dt) => { const h = xrHands[0]; h.userData.handedness = 'right'; if (!h.joints || !h.joints.__fake) h.joints = { __fake: true }; for (const n in J) { const j = h.joints[n] || (h.joints[n] = { visible: true, position: new V3() }); j.position.fromArray(J[n]); j.visible = true; } xrHands[1].joints = {};
        const hands = debounceHands(smoothHands(slotHands(xrHands.map(xrIface)), dt), dt); window.__xt += dt; tickState(dt, hands); tickFire(dt, hands); animFire(dt, window.__xt); return { ps: G.map(g => g.ps) }; };
      window.__xrClear = () => { xrHands[0].joints = {}; xrHands[1].joints = {}; for (let i = 0; i < 20; i++) { const hs = debounceHands(smoothHands(slotHands(xrHands.map(xrIface)), 1 / 30), 1 / 30); tickState(1 / 30, hs); tickFire(1 / 30, hs); } fireLog.length = 0; C.forEach(c => { c.seq.length = 0; c.st = 'none'; c.lastPs = 'none'; }); };`); });
  const out = { errors: errs };
  for (const [tag, ry0] of [['掌心朝頭盔', 0], ['手背朝頭盔', 180]]) {
    const r = await pg.evaluate(({ ry0 }) => {
      const GW = document.getElementById('game').contentWindow, S = GW.__sim, feed = dt => GW.__xrFeed(xrJoints(), dt), reset = () => GW.__xrClear();
      const used = new Set(S.skills().flatMap(x => x.seq)); const st = {}; let ok = 0, tot = 0; setSeed(11 + ry0);
      for (const n of Object.keys(POSES).filter(n => used.has(n))) { const got = [];
        for (let k = 0; k < 6; k++) { reset(); const L = runSeq([n], { feed, ry0 }); const tail = L.slice(-14, -10); const m = {}; tail.forEach(x => m[x] = (m[x] || 0) + 1); got.push(Object.entries(m).sort((a, b) => b[1] - a[1])[0][0]); }
        const g = got.filter(x => x === n).length; ok += g; tot += 6; st[n] = g + '/6' + (g < 6 ? ' ' + got.join(' ') : ''); }
      // 招式：每個元素的 起手式→張開、起手式→數字→張開、劍指射擊等（每招 1 次）
      const sk = S.skills(), list = sk.filter(x => !x.multiEl && x.kind !== 'ult' && x.seq.length <= 3); setSeed(300 + ry0); let sok = 0; const bad = {};
      for (const s of list) { reset(); runSeq(s.seq, { feed, ry0 }); const c = casts(); if (c.length === 1 && c[0] === s.name) sok++; else bad[s.name + '(' + s.seq.join('>') + ')'] = c.join(',') || '沒發動'; }
      return { 手勢: ok + '/' + tot, 各手勢: st, 招式: sok + '/' + list.length, 失敗: bad };
    }, { ry0 });
    out[tag] = r; console.log(tag, JSON.stringify(r));
  }
  console.log(JSON.stringify(out, null, 1)); await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
