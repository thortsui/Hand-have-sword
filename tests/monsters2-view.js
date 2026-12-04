// 截圖 8 種新怪物（fx3d/monsters2.js）：node tests/monsters2-view.js <port> <輸出資料夾>
// 正面一排、三分之二側面、8 公尺外玩家視角、8 格近照（待機／走路／攻擊／特殊動作／手機版）、每隻特殊動作單張
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +process.argv[2], OUT = process.argv[3];
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); fs.readFile(path.join(root, u), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': u.endsWith('.html') ? 'text/html' : 'text/javascript' }); r.end(d); } }); }).listen(port);
const TYPES = ['icehog', 'crow', 'knight', 'fairy', 'lizard', 'mole', 'mirror', 'mimic'];
const SHOTS = [['front', 'front', {}], ['three', 'three', {}], ['far', 'far', {}], ['grid', 'grid', {}], ['grid-walk', 'grid', { walk: true, t: 1.3 }], ['grid-atk', 'grid', { attack: 0.5 }],
  ['grid-special', 'grid', { special: true }], ['grid-mobile', 'grid', { mobile: true }], ['three-special', 'three', { special: true }],
  ...TYPES.map((k, i) => [`sp-${k}`, 'single', { idx: i, special: true }]), ['mirror-fire', 'single', { idx: 6, tint: 0 }], ['knight-front', 'single', { idx: 2, yaw: 0.15 }]];
const only = process.argv[4] ? process.argv[4].split(',') : null;
(async () => { fs.mkdirSync(OUT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1600, height: 900 } });
  pg.on('pageerror', e => console.log('ERR', e.message)); pg.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.log('CONSOLE', m.text().slice(0, 1500)); });
  await pg.goto(`http://localhost:${port}/tests/monsters2-view.html`); await pg.waitForFunction(() => window.done, null, { timeout: 120000 });
  console.log('info', JSON.stringify(await pg.evaluate(() => window.info)));
  for (const [name, view, o] of SHOTS) { if (only && !only.includes(name)) continue; await pg.evaluate(([v, oo]) => window.showAt(v, oo), [view, o]); await pg.screenshot({ path: path.join(OUT, `m2-${name}.png`) }); console.log('shot', name); }
  await b.close(); srv.close(); console.log('ok'); })();
