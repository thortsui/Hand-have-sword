// V0.3.13 刪看不到的面（CULL_HIDDEN_V0313.md）：商店街四級「刪之前／刪之後」同鏡頭截圖＋每格時間（headless Chromium，SwiftShader）
// 用法：node tests/cull-shot.js <輸出資料夾> [l,m,h,u] [shots|perf|both]
//   改前＝old/V0.3.13-pre-cull/assets/models/street/<檔>，改後＝assets/models/street/<檔>（環境變數 AFTER=work → assets/models/src_lod/work/cull_hidden/<檔>）
//   ONLY_AFTER=1：只拍改後（改前的截圖已經有了）
//   NOISE=1：改前跑兩次（量雜訊底線：人物動畫、非同步載入造成的差）
//   截圖存 <輸出>/<級>_<前|後>_<nn>.png，鏡頭清單存 cams.json；比對用 tests/cull-diff.py
// 鏡頭（遊戲裡到得了的位置，cull_views.json 的範圍內）：劇情第一人稱站位（中心 8 方向＋抬頭／低頭、頭部範圍邊角 ±1.5 m／高 0.9、2.2 各 4 方向）、
//   開場動畫鏡頭（橫式／直式、走進麵包店）、尾聲第三人稱、測試鏡頭
const http = require('http'), fs = require('fs'), path = require('path');
let chromium; try { ({ chromium } = require('playwright')); } catch (e) { ({ chromium } = require(process.env.APPDATA + '/npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = 8983, OUT = process.argv[2] || path.join(ROOT, 'assets/models/src_lod/work/cull_hidden/shots');
const LVS = (process.argv[3] || 'l,m,h,u').split(','), MODE = process.argv[4] || 'both';
fs.mkdirSync(OUT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp' };
const srv = http.createServer((q, r) => { const f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const FILE = { l: 'street_ac_l.glb', m: 'street_ac_m.glb', h: 'street.glb', u: 'street_u.glb' }, DQ = { l: [0, 'low'], m: [1, 'mid'], h: [2, 'high'], u: [3, 'ultra'] };
const AFTER = process.env.AFTER === 'work' ? 'src_lod/work/cull_hidden/' : 'street/';
// 鏡頭：[px,py,pz, lx,ly,lz, fov]
const CAMS = [], EYE = 1.58;
const look = (x, y, z, yaw, pitch, fov = 62) => [x, y, z, x - Math.sin(yaw) * Math.cos(pitch) * 10, y + Math.sin(pitch) * 10, z - Math.cos(yaw) * Math.cos(pitch) * 10, fov];
const SPOTS = { bakery: [0, 0], plaza: [40, 0.5], shop: [80, -0.6], lane: [113.5, 0.4], window: [160.2, -1.0], corner: [154.5, 3.5] };
for (const [x, z] of Object.values(SPOTS)) {
  for (let k = 0; k < 8; k++) CAMS.push(look(x, EYE, z, k * Math.PI / 4, -0.12));
  CAMS.push(look(x, EYE, z, 0, 0.7), look(x, EYE, z, Math.PI, -0.7));
  for (const [dx, y, dz] of [[1.5, 2.2, 1.5], [-1.5, 0.9, -1.5], [1.5, 0.9, -1.5], [-1.5, 2.2, 1.5]]) for (let k = 0; k < 4; k++) CAMS.push(look(x + dx, y, z + dz, k * Math.PI / 2 + Math.PI / 4, -0.12));
}
for (const [x, z] of [[200, -59.4], [240, -60]]) for (let k = 0; k < 4; k++) CAMS.push(look(x, EYE, z, k * Math.PI / 2, -0.1));
for (const px of [44, 32, 20, 10, 7.5]) { const pz = 1.2; CAMS.push([px - 4.3, 1.75, pz + 1.9, px + 0.6, 0.75, pz - 0.6, 50], [px - 6.4, 2.1, pz + 2.4, px + 0.6, 0.55, pz - 0.6, 62]); }
CAMS.push([3.6, 1.75, 3.4, -1.2, 1.4, -3.8, 50], [3.6, 1.75, 4.6, -1.2, 1.4, -3.8, 62]);
CAMS.push([161.5, 1.9, 1.5, 159.5, 1.3, -6, 62], [153.2, 1.8, 4.6, 159, 1.6, -6, 62]);
for (let k = 0; k < 4; k++) CAMS.push(look(161.5, 1.9, 1.5, k * Math.PI / 2 + 0.3, -0.1), look(153.2, 1.8, 4.6, k * Math.PI / 2 + 0.3, -0.1));
CAMS.push([-3.2, 1.6, 1.0, 30, 1.5, -0.6, 62], [40, 1.6, 0.5, 80, 1.5, 0, 62], [113.5, 1.6, 0.4, 150, 1.5, 0, 62]);
const PERF_CAMS = [[-3.2, 1.6, 1.0, 30, 1.5, -0.6, 62], [40, 1.6, 0.5, 80, 1.5, 0, 62], [113.5, 1.6, 0.4, 150, 1.5, 0, 62]];   // 跟 anime-c-shot.js 一樣（街頭、廣場、巷口）
fs.writeFileSync(path.join(OUT, 'cams.json'), JSON.stringify(CAMS));
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
  const all = fs.existsSync(path.join(OUT, 'result.json')) ? JSON.parse(fs.readFileSync(path.join(OUT, 'result.json'), 'utf8')) : {};
  const jobs = [];
  for (const lv of LVS) {
    const before = '../../old/V0.3.13-pre-cull/assets/models/street/' + FILE[lv], after = AFTER + FILE[lv];
    if (MODE !== 'perf') { if (!process.env.ONLY_AFTER) jobs.push([lv, '前', before, 'shots']); if (process.env.NOISE) jobs.push([lv, '前2', before, 'shots']); jobs.push([lv, '後', after, 'shots']); }
    if (MODE !== 'shots') for (const k of [1, 2]) { jobs.push([lv, '前', before, 'perf' + k]); jobs.push([lv, '後', after, 'perf' + k]); }
  }
  for (const [lv, tag, glb, what] of jobs) {
    const [d, q] = DQ[lv], p = await b.newPage({ viewport: { width: 1280, height: 720 } }), errs = [];
    p.on('pageerror', e => errs.push('PE ' + e.message)); p.on('console', m => { if (m.type() === 'error') errs.push('C ' + m.text().slice(0, 200)); });
    await p.goto(`http://127.0.0.1:${PORT}/tests/anime-c-shot.html?s=street&d=${d}&q=${q}&glb=${glb}&w=1280&h=720`);
    try { await p.waitForFunction('window.ready', null, { timeout: 300000 }); } catch (e) { console.log('沒載完', lv, tag, errs.slice(0, 5)); await p.close(); continue; }
    const key = `${lv}_${tag}_${what}`, t0 = Date.now();
    if (what === 'shots') {
      for (let i = 0; i < CAMS.length; i++) {
        await p.evaluate(c => window.place(...c), CAMS[i]); await p.evaluate(() => window.shot());
        await p.screenshot({ path: path.join(OUT, `${lv}_${tag}_${String(i).padStart(3, '0')}.png`) });
      }
      all[key] = { glbOk: await p.evaluate(() => window.glbOk), n: CAMS.length, errs, sec: (Date.now() - t0) / 1000 };
    } else {
      const r = []; for (const c of PERF_CAMS) { await p.evaluate(c => window.place(...c), c); r.push(await p.evaluate(() => window.perf(15))); }
      all[key] = { perf: r, ms: +(r.reduce((s, x) => s + x.ms, 0) / r.length).toFixed(1), errs };
    }
    console.log(key, JSON.stringify(all[key]));
    fs.writeFileSync(path.join(OUT, 'result.json'), JSON.stringify(all, null, 1));
    await p.close();
  }
  await b.close(); srv.close(); process.exit(0);
})();
