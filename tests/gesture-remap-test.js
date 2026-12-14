// V0.3.12 換手勢的實際效果：3D 測試手 → 真的 MediaPipe → 遊戲。比較「預設」和「冰訣換成 YA」兩種設定：
//   每個手勢連續比 N 次（runSeq：換手勢途中手指各自延遲、手一直轉），看認成哪個角色、放出什麼招
// 用法：node tests/gesture-remap-test.js [port] [每組次數]
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8797), N = +(process.argv[3] || 6);
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
const CASES = (process.env.CASES || 'sword,mr,v,rock,ok,thumbdown,pinky').split(',').map(p => [p, 'open']);
async function one(b, gest) {
  const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  await pg.addInitScript(g => { try { if (g) localStorage.setItem('runeGestures', g); else localStorage.removeItem('runeGestures'); } catch (e) {} }, gest);
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); setSeed(7); });
  const out = {};
  for (const seq of CASES) { const k = seq.join('→'), o = out[k] = { casts: {}, poses: {} };
    for (let i = 0; i < N; i++) { const r = await pg.evaluate(seq => { resetGame(); const lab = runSeq(seq); return { c: casts(), first: lab.slice(8, 40).filter(x => x !== '-') }; }, seq);
      const c = r.c.length ? r.c.join('+') : '（沒放招）'; o.casts[c] = (o.casts[c] || 0) + 1;
      const fp = r.first.length ? [...new Set(r.first)].join('/') : '-'; o.poses[fp] = (o.poses[fp] || 0) + 1; } }
  await pg.close(); return out;
}
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  for (const [name, g] of [['預設', null], ...(process.env.MAPS || 'v,ok,thumbdown,pinky').split(',').map(p => ['冰訣換成 ' + p, JSON.stringify({ mr: p })])]) { const r = await one(b, g); console.log('== ' + name); for (const [k, v] of Object.entries(r)) console.log(`  ${k}：放招 ${JSON.stringify(v.casts)}；認成 ${JSON.stringify(v.poses)}`); }
  await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
