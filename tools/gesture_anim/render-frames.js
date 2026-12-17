// 技能表手勢動畫（skgif）：用 headless Chromium 打開 tools/gesture_anim/render.html，逐格存透明 PNG，之後 build_webp.py 合成 animated WebP。
// 用法（DGX docker 內）：node tools/gesture_anim/render-frames.js <port> [frames 數，預設 18] [只渲染這幾個手勢，逗號分隔]
//   輸出：tools/gesture_anim/out/<手勢>/000.png…、tools/gesture_anim/out/anchors.json（手勢完成時手心／指尖位置）
// 只能在 DGX 跑（筆電不跑瀏覽器）。
const http = require('http'), fs = require('fs'), path = require('path');
const pw = require('playwright');
const ROOT = path.join(__dirname, '..', '..'), PORT = +(process.argv[2] || 8861), NF = +(process.argv[3] || 18), ONLY = process.argv[4] ? process.argv[4].split(',') : null;
const OUT = path.join(__dirname, 'out');
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.png': 'image/png' };
const srv = http.createServer((q, r) => { const f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const G = ['open', 'fist', 'sword', 'mr', 'rock', 'thumb', 'call', 'point', 'three', 'four', 'gun', 'ok', 'pinky', 'thumbdown', 'v', 'ring', 'tri'];
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 600, height: 600 } }); const errs = [];
  p.on('pageerror', e => errs.push(e.message)); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  await p.goto(`http://127.0.0.1:${PORT}/tools/gesture_anim/render.html`); await p.waitForFunction(() => window.ready, null, { timeout: 120000 });
  const anchors = {};
  for (const g of G) { if (ONLY && !ONLY.includes(g)) continue;
    const dir = path.join(OUT, g); fs.mkdirSync(dir, { recursive: true });
    for (let i = 0; i <= NF; i++) { const url = await p.evaluate(([g, u]) => frameAt(g, u), [g, NF ? i / NF : 1]); fs.writeFileSync(path.join(dir, String(i).padStart(3, '0') + '.png'), Buffer.from(url.split(',')[1], 'base64')); }
    anchors[g] = await p.evaluate(g => anchors(g), g); console.log(g, 'ok'); }
  fs.writeFileSync(path.join(OUT, 'anchors.json'), JSON.stringify(anchors));
  console.log('errors', errs.length, errs.slice(0, 5).join(' | '));
  await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
