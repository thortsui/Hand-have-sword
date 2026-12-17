// 手部辨識減量方法的耗時／記憶體量測（任務 handperf，結果整理在 docs/experiments/hand_perf/RESULT.md）
// 用法（DGX 的 Docker 裡）：node tests/hand-perf-bench.js [port]
// 做法：載入 tests/hand-rig.html（3D 手 640×480），在同一頁用 window.__mp 另外建各種設定的辨識器，同一個畫面各辨識 N 次取中位數。
//   場景：hand＝畫面上一隻張開的手；none＝畫面上沒有手
//   記憶體：建立＋暖機前後，所有 Chromium 行程的 RSS 總和差（DGX 是 SwiftShader，GPU 記憶體也算在 RSS 裡；只能看相對大小）
// 注意：DGX 沒有顯示卡，「GPU」＝SwiftShader 用 CPU 模擬，絕對毫秒數不代表手機／筆電，只能比相對大小。
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8881), N = +(process.env.N || 30);
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
// 所有 Chromium 行程的 RSS（MB）；不是 Linux（沒有 /proc）就回 null
const rssMB = () => { try { let kb = 0; for (const d of fs.readdirSync('/proc')) { if (!/^\d+$/.test(d)) continue; try { const c = fs.readFileSync(`/proc/${d}/cmdline`, 'utf8'); if (!/chrom|headless_shell/i.test(c)) continue; const m = /VmRSS:\s+(\d+)/.exec(fs.readFileSync(`/proc/${d}/status`, 'utf8')); if (m) kb += +m[1]; } catch (e) {} } return Math.round(kb / 1024); } catch (e) { return null; } };
// [名稱, 模型, 模式, numHands, delegate, 縮放, 來源]　來源 full＝整張 640×480（× 縮放）、roi＝手附近裁一塊放大成 256×256（遊戲「遠方的手」第二個辨識器那條路）
const CFG = [
  ['gr VIDEO numHands=10（遊戲現在：品質優先）', 'gr', 'VIDEO', 10, 'GPU', 1, 'full'],
  ['gr VIDEO numHands=2', 'gr', 'VIDEO', 2, 'GPU', 1, 'full'],
  ['gr VIDEO numHands=1', 'gr', 'VIDEO', 1, 'GPU', 1, 'full'],
  ['hl VIDEO numHands=10', 'hl', 'VIDEO', 10, 'GPU', 1, 'full'],
  ['hl VIDEO numHands=2', 'hl', 'VIDEO', 2, 'GPU', 1, 'full'],
  ['hl VIDEO numHands=1', 'hl', 'VIDEO', 1, 'GPU', 1, 'full'],
  ['gr VIDEO numHands=2 輸入 ×0.7', 'gr', 'VIDEO', 2, 'GPU', 0.7, 'full'],
  ['gr VIDEO numHands=2 輸入 ×0.5', 'gr', 'VIDEO', 2, 'GPU', 0.5, 'full'],
  ['gr VIDEO numHands=2 輸入 ×0.35', 'gr', 'VIDEO', 2, 'GPU', 0.35, 'full'],
  ['gr IMAGE numHands=2 裁切 256（第二個辨識器每次）', 'gr', 'IMAGE', 2, 'GPU', 1, 'roi'],
  ['gr VIDEO numHands=2 delegate=CPU', 'gr', 'VIDEO', 2, 'CPU', 1, 'full'],
  ['hl VIDEO numHands=2 delegate=CPU', 'hl', 'VIDEO', 2, 'CPU', 1, 'full'],
].filter((c, i) => !process.env.ONLY || process.env.ONLY.split(',').map(Number).includes(i));
// 環境變數 MEM=1：改量「每個選項要同時開著的辨識器」合計吃多少記憶體（每一組開一個新的瀏覽器，辨識器建了不關，各暖機 8 次）
//   品質優先＝完整（numHands 10）＋遠方的手（IMAGE）；平衡＝完整（2）＋遠方的手；省電＝完整（2）＋只追 1 隻手（VIDEO numHands 1）；對照：只有完整（2）
const MEMSETS = [['品質優先：gr×10 ＋ 遠方的手', [['VIDEO', 10], ['IMAGE', 2]]], ['平衡：gr×2 ＋ 遠方的手', [['VIDEO', 2], ['IMAGE', 2]]], ['省電：gr×2 ＋ 只追 1 隻手', [['VIDEO', 2], ['VIDEO', 1]]], ['對照：只有 gr×2', [['VIDEO', 2]]]];
async function memBench() {
  const out = [];
  for (const [name, list] of MEMSETS) {
    const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
    await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=hl&nomgame&t=` + Date.now(), { timeout: 120000 });   // 頁面自己的辨識器用 hl（每一組都一樣，當底）
    await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 }); await pg.waitForTimeout(15000);
    const m0 = rssMB(), steps = [];
    for (const [mode, nh] of list) {
      await pg.evaluate(async ([mode, nh]) => { const { vision, fs, GMODEL } = __mp; const r = await vision.GestureRecognizer.createFromOptions(fs, { baseOptions: { modelAssetPath: GMODEL, delegate: 'GPU' }, runningMode: mode, numHands: nh, minHandDetectionConfidence: 0.5, minHandPresenceConfidence: 0.3, minTrackingConfidence: 0.3, cannedGesturesClassifierOptions: { maxResults: -1, scoreThreshold: 0 } });
        (window.__keep || (window.__keep = [])).push(r); applyPose(POSES.open, { y: -0.01 }); let t = performance.now(); for (let i = 0; i < 8; i++) { t += 33; if (mode === 'IMAGE') r.recognize(rig.canvas); else r.recognizeForVideo(rig.canvas, t); } }, [mode, nh]);
      await pg.waitForTimeout(1500); steps.push(rssMB() - m0);
    }
    out.push({ name, 累計MB: steps }); console.log(name, JSON.stringify(steps)); await b.close();
  }
  fs.mkdirSync(path.join(root, 'docs/experiments/hand_perf'), { recursive: true }); fs.writeFileSync(path.join(root, 'docs/experiments/hand_perf/bench_mem.json'), JSON.stringify({ date: new Date().toISOString(), out }, null, 1)); srv.close();
}
(async () => {
  if (process.env.MEM === '1') return memBench();
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  pg.on('pageerror', e => console.log('pageerror', e.message));
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  await pg.waitForTimeout(8000);   // 等遊戲那邊載完（不然它的載入會干擾計時）
  const sizes = await pg.evaluate(async () => { const o = {}; for (const [k, u] of [['gesture_recognizer.task', __mp.GMODEL], ['hand_landmarker.task', 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task']]) { try { o[k] = +((await (await fetch(u)).arrayBuffer()).byteLength / 1048576).toFixed(2); } catch (e) { o[k] = String(e); } } return o; });
  console.log('模型檔大小（MB）', JSON.stringify(sizes));
  const rows = [];
  for (const [name, model, mode, nh, dl, sc, srcK] of CFG) {
    const m0 = rssMB();
    const made = await pg.evaluate(async ([model, mode, nh, dl]) => { const { vision, fs, GMODEL } = __mp, T = { numHands: nh, minHandDetectionConfidence: 0.5, minHandPresenceConfidence: 0.3, minTrackingConfidence: 0.3 };
      const t0 = performance.now();
      try { window.__b = model === 'gr' ? await vision.GestureRecognizer.createFromOptions(fs, { baseOptions: { modelAssetPath: GMODEL, delegate: dl }, runningMode: mode, ...T, cannedGesturesClassifierOptions: { maxResults: -1, scoreThreshold: 0 } })
        : await vision.HandLandmarker.createFromOptions(fs, { baseOptions: { modelAssetPath: 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task', delegate: dl }, runningMode: mode, ...T }); } catch (e) { return { err: String(e) }; }
      window.__bts = 0; return { ms: Math.round(performance.now() - t0) }; }, [model, mode, nh, dl]);
    if (made.err) { console.log(name, '建立失敗', made.err); rows.push({ name, err: made.err }); continue; }
    const run = (scene, n) => pg.evaluate(([model, mode, sc, srcK, scene, n]) => {
      applyPose(POSES.open, scene === 'hand' ? { y: -0.01 } : { x: 5 });
      let src = rig.canvas;
      if (srcK === 'roi') { const c = window.__bc || (window.__bc = document.createElement('canvas')); c.width = c.height = 256; c.getContext('2d').drawImage(rig.canvas, 160, 80, 320, 320, 0, 0, 256, 256); src = c; }
      else if (sc < 1) { const c = window.__bc2 || (window.__bc2 = document.createElement('canvas')); c.width = Math.round(640 * sc); c.height = Math.round(480 * sc); c.getContext('2d').drawImage(rig.canvas, 0, 0, c.width, c.height); src = c; }
      const ts = [], B = window.__b; let hands = 0;
      for (let i = 0; i < n; i++) { window.__bts += 33; const t0 = performance.now(); const r = mode === 'IMAGE' ? (model === 'gr' ? B.recognize(src) : B.detect(src)) : (model === 'gr' ? B.recognizeForVideo(src, window.__bts) : B.detectForVideo(src, window.__bts)); ts.push(performance.now() - t0); hands = (r.landmarks || []).length; }
      ts.sort((a, c) => a - c); return { med: +ts[ts.length >> 1].toFixed(1), min: +ts[0].toFixed(1), p90: +ts[Math.floor(ts.length * 0.9)].toFixed(1), hands }; }, [model, mode, sc, srcK, scene, n]);
    await run('hand', 6); const m1 = rssMB();   // 暖機（編譯 GPU 程式）
    const hand = await run('hand', N); await run('none', 4); const none = await run('none', N);
    await pg.evaluate(() => { try { window.__b.close(); } catch (e) {} window.__b = null; }); await pg.waitForTimeout(500);
    const row = { name, createMs: made.ms, hand, none, memMB: m0 == null ? null : m1 - m0 };
    rows.push(row); console.log(JSON.stringify(row));
  }
  console.log('\n| 設定 | 有一隻手：每次辨識中位數（ms） | 沒有手：每次辨識（ms） | 建立＋暖機後記憶體增加（MB） | 偵測到幾隻手 |\n|---|---|---|---|---|');
  for (const r of rows) console.log(r.err ? `| ${r.name} | 建立失敗 | | | |` : `| ${r.name} | ${r.hand.med}（最快 ${r.hand.min}） | ${r.none.med} | ${r.memMB == null ? '—' : r.memMB} | ${r.hand.hands}／${r.none.hands} |`);
  fs.mkdirSync(path.join(root, 'docs/experiments/hand_perf'), { recursive: true });
  fs.writeFileSync(path.join(root, 'docs/experiments/hand_perf/bench.json'), JSON.stringify({ date: new Date().toISOString(), N, sizes, rows }, null, 1));
  await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
