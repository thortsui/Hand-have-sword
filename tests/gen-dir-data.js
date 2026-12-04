// 方向小模型的訓練資料：3D 測試手隨機手勢＋隨機手形、角度 → 真的 MediaPipe（gr）→ 遊戲算出的特徵（dirFeat）
// 用法（建議在 DGX 的 Docker 裡跑）：node tests/gen-dir-data.js <port> <筆數> <亂數種子> <輸出檔.jsonl>
// 每行一筆：{ x: 105 個特徵, palm: 真的掌心方向, idx: 真的食指方向（食指根→指尖）, pose, chi, hd, shape, ang }
// 方向都在遊戲畫面座標（x 畫面右、y 上、z 朝鏡頭；畫面跟前鏡頭一樣左右鏡像），標準答案來自 3D 手的骨頭
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8901), N = +(process.argv[3] || 200), SEED = +(process.argv[4] || 1), OUT = process.argv[5] || path.join(__dirname, 'dir-data.jsonl');
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); });
  const out = fs.createWriteStream(OUT, { flags: 'a' }); let ok = 0, miss = 0; const t0 = Date.now();
  for (let i = 0; i < N; i++) {
    const rec = await pg.evaluate(async (seed) => {
      let s = seed; const rnd = () => { s = (s * 16807) % 2147483647; return s / 2147483647; }, U = (a, b) => a + (b - a) * rnd();
      const T = rig.THREE, S = document.getElementById('game').contentWindow.__sim;
      const P = n => { rig.scene.updateMatrixWorld(true); const v = rig.bones[n].getWorldPosition(new T.Vector3()).applyMatrix4(rig.cam.matrixWorldInverse); return new T.Vector3(-v.x, v.y, v.z); };
      const nrm = () => { const w = P('wrist'), ip = P('index-finger-phalanx-proximal'), mp = P('middle-finger-phalanx-proximal'), pp = P('pinky-finger-phalanx-proximal'); const lat = ip.clone().sub(pp).normalize(), fwd = mp.clone().sub(w); fwd.addScaledVector(lat, -fwd.dot(lat)).normalize(); return new T.Vector3().crossVectors(lat, fwd).normalize(); };
      setHandShape({}); applyPose(POSES.open, {}); const sg = nrm().z >= 0 ? 1 : -1;   // 掌心朝鏡頭時掌心方向＝+z
      const r0 = rnd(), pose = r0 < 0.3 ? 'open' : r0 < 0.45 ? 'point' : r0 < 0.6 ? 'gun' : r0 < 0.7 ? 'sword' : Object.keys(POSES)[Math.floor(rnd() * Object.keys(POSES).length)];
      const shape = { finger: U(0.78, 1.28), palmW: U(0.82, 1.28), palmL: U(0.9, 1.1), thumb: U(0.78, 1.15), thick: U(0.85, 1.45), size: U(0.72, 1.28) };
      const back = rnd() < 0.2;
      const ang = { rx: U(-70, 70), ry: back ? 180 + U(-50, 50) : U(-80, 80), rz: U(-150, 150), x: U(-0.07, 0.07), y: U(-0.05, 0.04), z: U(-0.04, 0.06) };
      setHandShape(shape); resetGame();
      for (let k = 0; k < 4; k++) { applyPose(POSES[pose], ang); const r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); }
      applyPose(POSES[pose], ang); const df = S.df(), palm = nrm().multiplyScalar(sg), idx = P('index-finger-tip').sub(P('index-finger-phalanx-proximal')).normalize();
      setHandShape({});
      return df.length ? { x: df[0].x, palm: palm.toArray().map(v => +v.toFixed(4)), idx: idx.toArray().map(v => +v.toFixed(4)), pose, chi: df[0].chi, hd: df[0].hd, shape, ang } : null;
    }, (SEED * 1000003 + i * 7919) % 2147483646 + 1);
    if (rec) { out.write(JSON.stringify(rec) + '\n'); ok++; } else miss++;
    if ((i + 1) % 100 === 0) console.log(`PROGRESS ${i + 1}/${N} ok=${ok} miss=${miss} ${((Date.now() - t0) / (i + 1)).toFixed(0)}ms/筆`);
  }
  out.end(); console.log(`DONE ok=${ok} miss=${miss}`);
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
