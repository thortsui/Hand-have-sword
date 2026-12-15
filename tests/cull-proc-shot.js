// 刪看不到的面（CULL_HIDDEN_V0313.md「程式產生的場景」）：森林、城門、劇情室內 四個畫質「刪之前／刪之後」同鏡頭截圖＋三角形數＋每格時間
// 用法：node tests/cull-proc-shot.js <輸出資料夾> [story,gate,forest] [0,1,2,3] [sh]
//   截圖存 <輸出>/<場景><畫質>[s]_前_nnn.png（刪之前，?cull=0）／_後_nnn.png；數字存 result.json；比對：python -X utf8 tests/cull-diff.py <輸出> story0,gate2,…
//   第 4 個參數 sh：森林另外開「真實 3D 光影」（夕陽陰影）拍一輪，名稱多一個 s（看刪面有沒有漏光）
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = 8978, OUT = process.argv[2], SC = (process.argv[3] || 'story,gate,forest').split(','), DS = (process.argv[4] || '0,1,2,3').split(',').map(Number), SH = process.argv[5] === 'sh';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp' };
const srv = http.createServer((q, r) => { const f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
(async () => { fs.mkdirSync(OUT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const rf = path.join(OUT, 'result.json'), all = fs.existsSync(rf) ? JSON.parse(fs.readFileSync(rf, 'utf8')) : {};
  const jobs = []; for (const s of SC) for (const d of DS) { jobs.push([s, d, 0]); if (SH && s !== 'story' && d >= 2) jobs.push([s, d, 1]); }
  for (const [s, d, sh] of jobs) for (const cull of [0, 1]) {
    const p = await b.newPage(), errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => { if (m.type() === 'error') errs.push(m.text().slice(0, 200)); });
    await p.goto(`http://localhost:${PORT}/tests/cull-proc-shot.html?s=${s}&d=${d}&cull=${cull}&sh=${sh}`); await p.waitForFunction(() => window.done, null, { timeout: 600000 });
    const R = await p.evaluate(() => window.result), tag = `${s}${d}${sh ? 's' : ''}`;
    R.shots.forEach((u, i) => fs.writeFileSync(path.join(OUT, `${tag}_${cull ? '後' : '前'}_${String(i).padStart(3, '0')}.png`), Buffer.from(u.split(',')[1], 'base64')));
    delete R.shots; R.errs = errs; (all[tag] = all[tag] || {})[cull ? 'after' : 'before'] = R;
    console.log(tag, cull ? '後' : '前', '三角形', R.tris, '建置', R.buildMs.toFixed(0), 'ms／每格', R.frameMs.toFixed(1), 'ms／draw', R.calls, '鏡頭', R.cams.length, errs.length ? 'ERR ' + errs.join(' | ') : '');
    await p.close(); }
  fs.writeFileSync(rf, JSON.stringify(all, null, 1)); await b.close(); srv.close(); })();
