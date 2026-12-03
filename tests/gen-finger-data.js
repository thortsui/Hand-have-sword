// 手指小模型的訓練資料：3D 測試手隨機擺「每根手指 伸直／半彎／全彎」＋隨機手形、角度 → 真的 MediaPipe（gr）→ 遊戲算出的特徵（fingerFeat）
// 用法（在專案資料夾，建議在 DGX 的 Docker 裡跑，見 dgx:~/projects/hand-variants-test）：
//   node tests/gen-finger-data.js <port> <筆數> <亂數種子> <輸出檔.jsonl>
// 每行一筆：{ x: 特徵陣列, y: [拇, 食, 中, 無名, 小]（0 伸直、1 半彎、2 全彎）, combo: 'known:手勢名' 或 'rand', shape, ang }
// 標準答案來自 3D 手的關節角度（每種狀態取不重疊的角度範圍），不是 MediaPipe。
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8901), N = +(process.argv[3] || 200), SEED = +(process.argv[4] || 1), OUT = process.argv[5] || path.join(__dirname, 'finger-data.jsonl');
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&game=fm%3D0&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); });
  const out = fs.createWriteStream(OUT, { flags: 'a' }); let ok = 0, miss = 0; const t0 = Date.now();
  for (let i = 0; i < N; i++) {
    const rec = await pg.evaluate(async (seed) => {
      let s = seed; const rnd = () => { s = (s * 16807) % 2147483647; return s / 2147483647; }, U = (a, b) => a + (b - a) * rnd(), pick = a => a[Math.floor(rnd() * a.length)];
      // 手指狀態（0 伸直、1 半彎、2 全彎）→ 三個關節角度（度）：範圍互不重疊，標準答案才清楚
      const FIN = [() => [U(-5, 12), U(0, 12), U(0, 8)], () => [U(25, 50), U(40, 65), U(15, 35)], () => [U(72, 95), U(90, 110), U(45, 68)]];
      const THU = [() => (rnd() < 0.5 ? { abd: U(-45, -25), cmc: U(-12, 2), mcp: U(0, 10), ip: U(0, 10) } : { abd: U(-18, -2), cmc: U(-15, -2), mcp: U(0, 10), ip: U(0, 10) }),
        () => ({ abd: U(-8, 8), cmc: U(15, 28), mcp: U(18, 32), ip: U(15, 30) }),
        () => ({ abd: U(8, 22), cmc: U(38, 58), mcp: U(28, 45), ip: U(22, 40) })];
      // 遊戲用到的手勢（拇、食、中、無名、小）；-1 = 隨機
      const KNOWN = { open: [0, 0, 0, 0, 0], fist: [2, 2, 2, 2, 2], sword: [2, 0, 0, 2, 2], point: [2, 0, 2, 2, 2], gun: [0, 0, 2, 2, 2], v: [2, 0, 0, 2, 2], thumb: [0, 2, 2, 2, 2],
        rock: [-1, 0, 2, 2, 0], three: [2, 0, 0, 0, 2], four: [2, 0, 0, 0, 0], call: [0, 2, 2, 2, 0], ok: [1, 1, 0, 0, 0], pinky: [2, 2, 2, 2, 0], ring: [2, 2, 2, 0, 0], mr: [2, 2, 0, 0, 1], relax: [1, 1, 1, 1, 1] };
      let y, combo;
      if (rnd() < 0.6) { const k = pick(Object.keys(KNOWN)); combo = 'known:' + k; y = KNOWN[k].map(v => (v < 0 ? Math.floor(rnd() * 3) : v)); if (rnd() < 0.25) { const j = Math.floor(rnd() * 5); y[j] = Math.floor(rnd() * 3); } }
      else { combo = 'rand'; y = [0, 1, 2, 3, 4].map(() => Math.floor(rnd() * 3)); }
      const f = [1, 2, 3, 4].map(j => { const a = FIN[y[j]](); return [...a, y[j] === 0 ? U(-12, 12) : U(-5, 5)]; }), t = { ...THU[y[0]](), twist: U(-15, 15) };
      const shape = { finger: U(0.78, 1.28), palmW: U(0.82, 1.28), palmL: U(0.9, 1.1), thumb: U(0.78, 1.15), thick: U(0.85, 1.45), size: U(0.72, 1.28) };
      const back = rnd() < 0.15, flip = rnd() < 0.1;
      const ang = { rx: U(-45, 45), ry: back ? 180 + U(-35, 35) : U(-65, 65), rz: U(-60, 60) + (flip ? 180 : 0), x: U(-0.05, 0.05), y: U(-0.04, 0.03), z: U(-0.04, 0.06) };
      setHandShape(shape); resetGame(); const S = document.getElementById('game').contentWindow.__sim;
      for (let k = 0; k < 4; k++) { rig.setPose(f, t); place(ang); rig.render(); const r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); }
      const ff = S.ff(); setHandShape({});
      return ff.length ? { x: ff[0].map(v => +v.toFixed(4)), y, combo, shape, ang } : null;
    }, (SEED * 1000003 + i * 7919) % 2147483646 + 1);
    if (rec) { out.write(JSON.stringify(rec) + '\n'); ok++; } else miss++;
    if ((i + 1) % 100 === 0) console.log(`PROGRESS ${i + 1}/${N} ok=${ok} miss=${miss} ${((Date.now() - t0) / (i + 1)).toFixed(0)}ms/筆`);
  }
  out.end(); console.log(`DONE ok=${ok} miss=${miss}`);
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
