// 同一台電腦：Chrome 網頁版 vs 電腦下載版，量畫面 FPS 與手部辨識每秒次數
//   做法：兩邊都開一樣大的視窗（預設 1280×720）、一樣的假鏡頭（Chromium 內建的測試畫面，沒有手）、一樣的遊戲檔（Chrome 連本機伺服器提供的這份 repo，
//         App 用打包好的 exe），網址加 ?perf=1 打開遊戲自己的效能面板，真的按按鈕進模式，穩定 8 秒後每秒讀一次面板、讀 20 秒，取中位數。
//   項目：森林（低、高）、殭屍（低／中／高／極高）、Boss（低、高）
//   對象：chrome＝Chrome 預設設定（一般人開網頁版的狀況）；chrome-hp＝Chrome 加 --force_high_performance_gpu（看差距是不是來自顯示卡）；
//         app＝下載版（強制獨顯等旗標，顯示設定照自動判斷的等級）；app-g<N>＝下載版指定顯示設定等級 N
//         chrome-igpu＝Chrome 強制用內顯（模擬雙顯卡筆電上瀏覽器跑內顯的情況）；名稱後面加 -un（chrome-un、app-un）＝解除幀率上限，看餘裕
// 用法（在 desktop/ 底下）：node test/fps-bench.cjs [--targets=chrome,app] [--only=zombie-high,forest-low] [--size=1280x720] [--secs=20] [--out=fps-bench]
// 結果：test/out/fps-bench.json（附量測當下的 CPU／GPU 使用率）
// 注意：下載版剛進模式的前幾秒還沒穩定（見 docs/experiments/DESKTOP_APP.md 第 7 節）→ 要比穩定後的數字請用 --secs=20 以上，並看每一筆的 series（每秒的 FPS）。
'use strict';
const path = require('path'), fs = require('fs'), os = require('os'), http = require('http'), cp = require('child_process');
const L = require('./lib.cjs');
const arg = (k, d) => { const a = process.argv.find(x => x.startsWith(`--${k}=`)); return a ? a.slice(k.length + 3) : d; };
const TARGETS = arg('targets', 'chrome,app').split(','), ONLY = arg('only', '').split(',').filter(Boolean);
const SIZE = arg('size', '1280x720').split('x').map(Number), SECS = +arg('secs', 20);
const OUT = path.join(__dirname, 'out'); fs.mkdirSync(OUT, { recursive: true });
const OUTFILE = path.join(OUT, arg('out', 'fps-bench') + '.json');
const CASES = [['forest', 'vrBtn', 'low'], ['forest', 'vrBtn', 'high'], ['zombie', 'zbBtn', 'low'], ['zombie', 'zbBtn', 'mid'], ['zombie', 'zbBtn', 'high'], ['zombie', 'zbBtn', 'ultra'], ['boss', 'bossBtn', 'low'], ['boss', 'bossBtn', 'high']]
  .map(([mode, btn, q]) => ({ id: `${mode}-${q}`, mode, btn, q })).filter(c => !ONLY.length || ONLY.includes(c.id));
const LS = { runeSettings: JSON.stringify({ early: true }), runeQPick: 'skip', runeEasyAsk: 'off', runeTutOff: '1' };   // 不是新玩家：不跳選畫質、不問簡易施法；搶先體驗開（殭屍模式）
const UNCAP = ['--disable-frame-rate-limit', '--disable-gpu-vsync'];   // 解除幀率上限（只有量測用：看顯示卡還剩多少餘裕；正式版不解除）
const CAM = ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream=fps=60'];
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm', '.svg': 'image/svg+xml', '.css': 'text/css', '.m4a': 'audio/mp4', '.mp3': 'audio/mpeg', '.gz': 'application/gzip' };
const median = a => { const s = [...a].sort((x, y) => x - y); return s.length ? s[s.length >> 1] : 0; };

function sysLoad() {   // 量測條件：CPU 使用率（1 秒平均）、NVIDIA 顯示卡使用率
  const snap = () => os.cpus().map(c => c.times);
  return new Promise(ok => { const a = snap(); setTimeout(() => { const b = snap(); let idle = 0, tot = 0; for (let i = 0; i < a.length; i++) { for (const k in a[i]) tot += b[i][k] - a[i][k]; idle += b[i].idle - a[i].idle; }
    let gpu = null; try { gpu = cp.execSync('nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader,nounits', { timeout: 5000 }).toString().trim(); } catch (e) {}
    ok({ cpuPct: +(100 * (1 - idle / tot)).toFixed(0), nvidia: gpu }); }, 1000); });
}
async function measure(page, c, front) {
  await page.waitForFunction(() => window.__runeOK && !document.getElementById('title').hidden && document.getElementById('title').classList.contains('btns'), null, { timeout: 240000, polling: 300 });
  await page.waitForTimeout(1500);
  await page.evaluate(() => document.getElementById('tCoop').click()); await page.waitForTimeout(1200);
  if (c.btn === 'zbBtn') await page.waitForFunction(() => window.__ea && window.__ea.st.zbBtn === 'ok', null, { timeout: 180000 });
  await page.evaluate(id => document.getElementById(id).click(), c.btn);
  await page.waitForFunction(() => document.getElementById('panel').hidden && !document.getElementById('phoneCtl').hidden, null, { timeout: 240000, polling: 300 });
  await page.waitForFunction(() => { const w = document.getElementById('warmBox'); return !w || w.hidden || getComputedStyle(w).display === 'none'; }, null, { timeout: 300000, polling: 300 }).catch(() => {});
  await page.waitForTimeout(6000);
  if (front) await front().catch(() => {});   // 把視窗叫到最前面（Windows 會降低非前景視窗的優先權，FPS 會少一半）
  await page.waitForTimeout(2500);
  const fps = [], hz = [], worst = [], foc = []; let last = '';
  for (let i = 0; i < SECS; i++) { await page.waitForTimeout(1000); last = await page.evaluate(() => (document.getElementById('perfBox') || {}).textContent || '');
    const f = /畫面 (\d+) 格\/秒　最慢一格 (\d+) ms/.exec(last), h = /辨識 ([\d.]+) 次\/秒/.exec(last); const fo = await page.evaluate(() => document.hasFocus()); if (f) { fps.push(+f[1]); worst.push(+f[2]); foc.push(fo); } if (h) hz.push(+h[1]);
    if (!fo && front) await front().catch(() => {}); }
  const fF = fps.filter((v, i) => foc[i]);   // 只算視窗在前景的那幾秒
  const extra = await page.evaluate(() => { const gl = document.getElementById('c').getContext('webgl2'), d = gl.getExtension('WEBGL_debug_renderer_info');
    return { gpu: d ? gl.getParameter(d.UNMASKED_RENDERER_WEBGL) : '', aa: gl.getContextAttributes().antialias, dpr: devicePixelRatio, inner: [innerWidth, innerHeight], hzScreen: null }; });
  const thread = /(另一條執行緒|主執行緒)（([^）]*)）/.exec(last), res = /解析度 ×([\d.]+)　(\d+)×(\d+)　特效量 ([\d.]+)/.exec(last);
  return { fpsFront: fF.length ? median(fF) : null, frontN: fF.length, series: fps,
    fps: median(fps), fpsMin: Math.min(...fps), fpsMax: Math.max(...fps), worstMs: median(worst), hz: +median(hz).toFixed(1), n: fps.length, thread: thread ? thread[1] + '（' + thread[2] + '）' : '', res: res ? `×${res[1]} ${res[2]}×${res[3]} 特效量 ${res[4]}` : '', ...extra };
}

(async () => {
  const srv = http.createServer((q, r) => { let f = path.join(L.ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
  await new Promise(ok => srv.listen(0, '127.0.0.1', ok));
  const port = srv.address().port, rows = [], cond = { start: await sysLoad(), size: SIZE, secs: SECS, when: new Date().toISOString(), camera: '假鏡頭（Chromium 測試畫面，60 格/秒，畫面裡沒有手）' };
  console.log('量測前系統負載：' + JSON.stringify(cond.start));
  for (const c of CASES) for (const t of TARGETS) {
    let r = null; const load = await sysLoad();
    try {
      if (t.startsWith('chrome')) {
        const ud = fs.mkdtempSync(path.join(os.tmpdir(), 'hhs-chrome-'));
        const ctx = await L.pw.chromium.launchPersistentContext(ud, { channel: 'chrome', headless: false, viewport: { width: SIZE[0], height: SIZE[1] }, permissions: ['camera'], serviceWorkers: 'block',
          args: [...CAM, '--window-position=40,40', ...(t === 'chrome-hp' ? ['--force_high_performance_gpu'] : t === 'chrome-igpu' ? ['--force_low_power_gpu'] : []), ...(/-un$/.test(t) ? UNCAP : [])] });
        try { await ctx.addInitScript(o => { if (!sessionStorage.getItem('__ls')) { for (const [k, v] of Object.entries(o)) localStorage.setItem(k, v); sessionStorage.setItem('__ls', '1'); } }, LS);
          const page = ctx.pages()[0] || await ctx.newPage(); await page.goto(`http://127.0.0.1:${port}/index.html?perf=1&q=${c.q}`, { waitUntil: 'load', timeout: 180000 }); r = await measure(page, c, () => page.bringToFront()); }
        finally { await ctx.close().catch(() => {}); try { fs.rmSync(ud, { recursive: true, force: true }); } catch (e) {} }
      } else {
        const lvl = /^app-g(\d)/.exec(t);
        const A = await L.launchApp({ size: SIZE, blank: true, gfxLevel: lvl ? lvl[1] : null, camera: false, scale: 1, args: [...CAM, ...(/-un(@|$)/.test(t) ? UNCAP : []), ...((t.split('@')[1] || '').split('+').filter(Boolean).map(x => '--hhs-' + x))] });   // app-un@focus+noperf=zero-copy → 多帶 --hhs-focus --hhs-noperf=zero-copy   // 縮放固定 1：Playwright 開的 Chrome 也是 1（不然 App 會照系統縮放多畫很多像素，比不準）
        try { await A.win.evaluate(o => { for (const [k, v] of Object.entries(o)) localStorage.setItem(k, v); }, LS);
          await A.win.goto(`app://game/index.html?perf=1&q=${c.q}`, { waitUntil: 'load', timeout: 180000 }); r = await measure(A.win, c, () => A.app.evaluate(({ BrowserWindow }) => { const w = BrowserWindow.getAllWindows()[0]; w.setAlwaysOnTop(true); w.show(); w.focus(); w.moveTop(); w.setAlwaysOnTop(false); }));
          r.gfx = await A.win.evaluate(() => window.DESKTOP_APP.gfx.level + ' ' + window.DESKTOP_APP.gfx.name); }
        finally { await A.close(); }
      }
    } catch (e) { r = { err: String(e && e.message || e).slice(0, 300) }; }
    rows.push({ case: c.id, target: t, load, ...r });
    console.log(`${c.id.padEnd(13)} ${t.padEnd(10)} ` + (r.err ? '失敗 ' + r.err : `畫面 ${r.fps} 格/秒（${r.fpsMin}～${r.fpsMax}；在前景的 ${r.frontN}/${r.n} 秒：${r.fpsFront}）　辨識 ${r.hz} 次/秒　最慢一格 ${r.worstMs} ms　${r.res}　${r.thread}　${(r.gpu || '').replace(/ANGLE \(|, D3D11.*|Direct3D11.*/g, '').slice(0, 50)}　CPU ${load.cpuPct}%`));
    fs.writeFileSync(OUTFILE, JSON.stringify({ cond, rows }, null, 1));
  }
  srv.close();
  cond.end = await sysLoad(); fs.writeFileSync(OUTFILE, JSON.stringify({ cond, rows }, null, 1));
  console.log('量測後系統負載：' + JSON.stringify(cond.end));
  process.exit(0);
})();
