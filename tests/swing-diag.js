// 診斷：拿著球用不同速度揮 0.3 公尺時，每一格有沒有偵測到手、分到哪個槽、球的狀態（找「某些速度追丟」的原因）
// 用法：node tests/swing-diag.js <port> <手形 0~7>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8990), SI = +(process.argv[3] || 0);
const SHAPES = [{}, { finger: 1.25 }, { finger: 0.8, palmW: 1.2, thick: 1.4 }, { palmW: 1.25 }, { size: 0.75 }, { size: 1.25 }, { finger: 1.2, palmW: 0.85, thick: 0.85 }, { thumb: 0.8 }];
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': u.endsWith('.html') ? 'text/html' : u.endsWith('.js') ? 'text/javascript' : u.endsWith('.json') ? 'application/json' : 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const res = await pg.evaluate(async (shape) => {
    const S = document.getElementById('game').contentWindow.__sim, gw = document.getElementById('game').contentWindow;
    S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); setHandShape(shape);
    S.dbg(`window.__ball = () => { for (let i = 0; i < MAXH; i++) if (vis(lastHands[i])) { const c = C[i], p = palmSpot(i); c.st = 'ball'; c.el = 0; c.age = 1; c.lostT = 0; c.hist.length = 0; c.anc = null; c.multi = 1; c.mix = 0; c.zh = []; if (p) { c.pos.copy(p); c.tgt.copy(p); } } };
      window.__st = () => ({ vis: lastHands.slice(0, 4).map(x => vis(x) ? 1 : 0).join(''), st: C.slice(0, 2).map(c => c.st[0]).join(''), lost: C.slice(0, 2).map(c => +c.lostT.toFixed(2)), tU: C.slice(0, 2).map(c => c.tU != null ? +c.tU.toFixed(2) : null), log: fireLog.slice() });`);
    const out = [];
    for (const [dx, dy, nm] of [[-1, 0, '左'], [0, 1, '上'], [0.7, -0.7, '右下']]) for (const n of [2, 3, 4, 6]) {
      const L = 0.3, x0 = 0.05 - dx * L / 2, y0 = -0.01 - dy * L / 2, fr = [];
      const frame = async (x, y) => { applyPose(POSES.open, { x, y }); const r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); return (r.landmarks || []).length; };
      resetGame(); for (let i = 0; i < 10; i++) await frame(x0, y0); gw.__ball(); S.fireReset(); for (let i = 0; i < 4; i++) await frame(x0, y0);
      for (let i = 1; i <= n; i++) { const d = await frame(x0 + dx * L * i / n, y0 + dy * L * i / n); fr.push({ det: d, ...gw.__st() }); }
      for (let i = 0; i < 6; i++) { const d = await frame(x0 + dx * L, y0 + dy * L); fr.push({ det: d, ...gw.__st() }); }
      out.push({ dir: nm, n, frames: fr });
    }
    return out;
  }, SHAPES[SI]);
  for (const r of res) console.log(JSON.stringify(r)); await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
