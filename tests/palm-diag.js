// 診斷：手掌各種轉法時，左右手標籤、法線、手背判斷各是多少（找掌心判反的原因）
// 用法：node tests/palm-diag.js <port> <手形 0~7>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8970), SI = +(process.argv[3] || 0);
const SHAPES = [{}, { finger: 1.25 }, { finger: 0.8, palmW: 1.2, thick: 1.4 }, { palmW: 1.25 }, { size: 0.75 }, { size: 1.25 }, { finger: 1.2, palmW: 0.85, thick: 0.85 }, { thumb: 0.8 }];
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': u.endsWith('.html') ? 'text/html' : u.endsWith('.js') ? 'text/javascript' : u.endsWith('.json') ? 'application/json' : 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const res = await pg.evaluate(async (shape) => {
    const S = document.getElementById('game').contentWindow.__sim, T = rig.THREE, gw = document.getElementById('game').contentWindow;
    S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); setHandShape(shape);
    S.dbg(`window.__pd = () => { const hi = lastHands.findIndex(x => vis(x)); if (hi < 0) return null; const h = lastHands[hi], pf = palmFrame(h); const cg = n => h.cget(n); const pw = { get: cg }, pfw = palmFrame(pw); const tips = ['index-finger-tip','middle-finger-tip','ring-finger-tip','pinky-finger-tip']; const curl = pf ? tips.reduce((t, n) => t + h.get(n).clone().sub(pf.o).dot(pf.nrm), 0) / 4 / pf.hs : null; const th = pf ? h.get('thumb-tip').clone().sub(pf.o).dot(pf.nrm) / pf.hs : null; const curlW = pfw ? tips.reduce((t, n) => t + cg(n).clone().sub(pfw.o).dot(pfw.nrm), 0) / 4 / pfw.hs : null; const thW = pfw ? cg('thumb-tip').clone().sub(pfw.o).dot(pfw.nrm) / pfw.hs : null; return { curl: curl == null ? null : +curl.toFixed(3), th: th == null ? null : +th.toFixed(3), curlW: curlW == null ? null : +curlW.toFixed(3), thW: thW == null ? null : +thW.toFixed(3), nrmW: pfw ? pfw.nrm.toArray().map(v => +v.toFixed(2)) : null, hi, hd: h.hd, fr: h.fr, dorsal: h.dorsal, dors: +(G[hi].dors||0).toFixed(2), back: !!G[hi].back, nrm: pf ? pf.nrm.toArray().map(v => +v.toFixed(2)) : null }; };`);
    const P = n => { rig.scene.updateMatrixWorld(true); const v = rig.bones[n].getWorldPosition(new T.Vector3()).applyMatrix4(rig.cam.matrixWorldInverse); return new T.Vector3(-v.x, v.y, v.z); };
    const truthNrm = () => { const w = P('wrist'), ip = P('index-finger-phalanx-proximal'), mp = P('middle-finger-phalanx-proximal'), pp = P('pinky-finger-phalanx-proximal'); const lat = ip.clone().sub(pp).normalize(), fwd = mp.clone().sub(w); fwd.addScaledVector(lat, -fwd.dot(lat)).normalize(); return new T.Vector3().crossVectors(lat, fwd).normalize(); };
    applyPose(POSES.open, {}); const sg = truthNrm().z >= 0 ? 1 : -1;
    const PA = [['正對', {}], ['左30', { ry: 30 }], ['左60', { ry: 60 }], ['右30', { ry: -30 }], ['右60', { ry: -60 }], ['前倒30', { rx: 30 }], ['前倒60', { rx: 60 }], ['後仰30', { rx: -30 }], ['後仰60', { rx: -60 }], ['手背', { ry: 180 }], ['手背30', { ry: 150 }], ['混合', { rx: 20, ry: 30, rz: -20 }]];
    const out = [];
    for (const side of [-0.07, 0.07]) for (const [an, o] of PA) {
      resetGame(); const oo = { ...o, x: side, y: -0.01 }; for (let i = 0; i < 12; i++) { applyPose(POSES.open, oo); S.mpFrame(await detectA(), 640 / 480, 1 / 30, true); }
      applyPose(POSES.open, oo); out.push({ side, an, truth: truthNrm().multiplyScalar(sg).toArray().map(v => +v.toFixed(2)), g: gw.__pd() });
    }
    return out;
  }, SHAPES[SI]);
  for (const r of res) console.log(JSON.stringify(r)); await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
