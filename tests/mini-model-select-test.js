// 任務 mini-hand-select：設定「辨識模型」（新版 Ab_r1／原版 MediaPipe／輕量版 As_r2）測試
// 用法：node tests/mini-model-select-test.js [port]　（真的跑 MediaPipe＋假鏡頭，記憶體吃很多：在 DGX 的 Docker 裡跑，筆電不要跑）
//   ① 預設：沒存過設定 → hmLv()＝mini、設定面板選的是「新版」；進鏡頭模式 → 辨識器用的是新版（模型資料 4,480,384 bytes），只下載新版（沒抓原版的 .gz／Google 那份）、辨識有在跑
//   ② 切原版：在遊戲中把設定改成「原版」→ 不重整頁面就換好（HMS.cur＝orig、模型資料 8.4 MB、有下載原版）、辨識照常在跑
//   ③ 重開保留：重新載入 → 還是原版（設定面板也是）；進鏡頭模式用的就是原版、沒下載新版
//   ④ 再切輕量版（順便驗第三個選項）→ HMS.cur＝lite、模型 3,751,712 bytes、辨識在跑
//   全程：pageerror 0、console 錯誤 0
//   另外存一張設定面板的截圖（長邊 ≤ 512）：docs/experiments/mini_hand_select/setting.png
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8893);
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.gz': 'application/gzip', '.m4a': 'audio/mp4', '.mp3': 'audio/mpeg', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
const SIZE = { mini: 4480384, lite: 3751712 };
const res = { ok: [], bad: [] };
const ok = (name, cond, extra) => { const s = name + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log(cond ? '✓' : '✗', s); };

(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  const ctx = await b.newContext({ viewport: { width: 360, height: 640 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: UA });
  const p = await ctx.newPage(), errs = [], pageErr = [], reqs = [];
  p.on('pageerror', e => pageErr.push(e.message));
  p.on('console', m => { if (m.type() === 'error' && !/favicon|404|Failed to load resource|^INFO: /.test(m.text())) errs.push(m.text().slice(0, 200)); });
  p.on('request', q => { const u = q.url(); if (/gesture_recognizer/.test(u)) reqs.push(u.replace(/^https?:\/\/[^/]+/, '')); });
  const D = s => p.evaluate(x => __sim.dbg(x), s);
  const load = async () => { await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&hmsel=1`, { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await p.waitForTimeout(1500); };
  const snap = async () => JSON.parse(await D(`JSON.stringify({ lv: hmLv(), cur: HMS.cur, busy: HMS.busy, fell: HMS.fell, n: HMS.n, len: mpLib && mpLib.buf ? mpLib.buf.length : 0, det: WK.det || 0, wk: WK.st, lm: !!landmarker, set: SETTINGS.handModel, sel: document.getElementById('setHandModel').value, mode })`));
  const running = async sec => { const a = await snap(); await p.waitForTimeout(sec * 1000); const z = await snap(); return { 次數: z.det - a.det, ...z }; };
  const enterCam = async () => { await p.evaluate(() => document.getElementById('camBtn').click()); await p.waitForFunction(() => __sim.dbg('mode') === 'phone', null, { timeout: 600000 });
    await p.waitForFunction(() => !__sim.dbg('WARM.on'), null, { timeout: 900000, polling: 500 }); for (let n = 0; n < 180 && (await snap()).det < 2; n++) await p.waitForTimeout(1000); };
  const openSet = async () => { await p.evaluate(() => document.getElementById('tSet').click()); await p.waitForTimeout(600); };
  const pick = async v => p.evaluate(v => { const s = document.getElementById('setHandModel'); s.value = v; s.dispatchEvent(new Event('change')); }, v);
  const waitCur = async lv => { await p.waitForFunction(lv => window.__hm.cur === lv && !window.__hm.busy, lv, { timeout: 600000, polling: 500 }); for (let n = 0; n < 180 && !(await D('!!landmarker || WK.st === "on"')); n++) await p.waitForTimeout(1000); };
  const gotGz = (r, f) => r.some(u => u.includes(f));

  // ① 預設
  await load(); await openSet();   // 選單的值是打開設定面板時才填（跟其他設定一樣）
  let s = await snap(); ok('① 沒存過設定：預設＝原版（hmLv orig、SETTINGS.handModel orig、選單顯示原版）', s.lv === 'orig' && s.set === 'orig' && s.sel === 'orig', s);
  const optTxt = await p.evaluate(() => [...document.getElementById('setHandModel').options].map(o => o.value + '=' + o.textContent));
  ok('① 選項：原版（預設）／新版（較快）／輕量版', optTxt.join('|') === 'orig=原版（預設）|mini=新版（較快）|lite=輕量版', optTxt);
  await p.evaluate(() => document.getElementById('setHandModel').scrollIntoView({ block: 'center' })); await p.waitForTimeout(300);
  const shotDir = path.join(ROOT, 'docs/experiments/mini_hand_select'); fs.mkdirSync(shotDir, { recursive: true });
  await p.screenshot({ path: path.join(shotDir, 'setting.png') });   // 360×640：長邊 640，之後縮到 ≤512
  await p.evaluate(() => document.getElementById('skClose') && document.getElementById('skClose').click()); await p.keyboard.press('Escape').catch(() => {});
  await p.waitForTimeout(500);
  reqs.length = 0;
  await enterCam(); let r = await running(6);
  ok('① 進鏡頭模式：辨識器用原版（模型 > 8 MB）', r.cur === 'orig' && r.len > 8e6 && !r.fell, { cur: r.cur, len: r.len, fell: r.fell });
  ok('① 沒有下載新版、輕量版', !gotGz(reqs, 'mini-'), reqs);
  ok('① 辨識有在跑（6 秒內 ≥ 3 次）', r.次數 >= 3, { 次數: r.次數, wk: r.wk });

  // ② 遊戲中切原版
  reqs.length = 0; const n0 = r.n;
  await pick('mini'); await waitCur('mini'); await p.waitForTimeout(3000);
  r = await running(6);
  ok('② 切新版：不重整頁面就換好（HMS.cur mini、模型 4,480,384 bytes、重建了一次）', r.cur === 'mini' && r.len === SIZE.mini && r.n === n0 + 1 && r.mode === 'phone', { cur: r.cur, len: r.len, n: r.n, mode: r.mode });
  ok('② 有下載新版（mini-Ab_r1-op.task.gz）', gotGz(reqs, 'mini-Ab_r1-op.task.gz'), reqs);
  ok('② 換完辨識照常在跑（6 秒內 ≥ 3 次）', r.次數 >= 3, { 次數: r.次數, wk: r.wk, lm: r.lm });
  ok('② 設定存進 localStorage', await p.evaluate(() => JSON.parse(localStorage.getItem('runeSettings') || '{}').handModel === 'mini'));

  // ③ 重開保留
  reqs.length = 0; await load(); await openSet();
  s = await snap(); ok('③ 重新載入：自己選的新版有保留（hmLv、選單）', s.lv === 'mini' && s.sel === 'mini', s);
  await p.evaluate(() => document.getElementById('skClose') && document.getElementById('skClose').click()); await p.waitForTimeout(500);
  await enterCam(); r = await running(6);
  ok('③ 進鏡頭模式用的是新版、沒重新下載（已存進 rune-mp-v1，這次直接讀）', r.cur === 'mini' && r.len === SIZE.mini && !gotGz(reqs, 'mini-'), { cur: r.cur, len: r.len, reqs });
  ok('③ 辨識有在跑', r.次數 >= 3, { 次數: r.次數 });

  // ④ 切輕量版
  await pick('lite'); await waitCur('lite'); await p.waitForTimeout(3000); r = await running(6);
  ok('④ 切輕量版：HMS.cur lite、模型 3,751,712 bytes、辨識在跑', r.cur === 'lite' && r.len === SIZE.lite && r.次數 >= 3, { cur: r.cur, len: r.len, 次數: r.次數 });
  await pick('orig'); await waitCur('orig'); r = await running(4);
  ok('④ 切回原版（設定改回預設）', r.cur === 'orig' && r.len > 8e6 && r.次數 >= 2, { cur: r.cur, len: r.len, 次數: r.次數 });
  // ⑤ 舊設定：V0.3.47～49 存過設定的人都連 'mini' 一起存（沒有 handModelV）→ 換回原版一次
  await p.evaluate(() => localStorage.setItem('runeSettings', JSON.stringify({ handModel: 'mini', shake: false }))); await load(); s = await snap(); ok('⑤ 舊設定裡的 mini 換回原版一次，其他設定保留', s.lv === 'orig' && await p.evaluate(() => window.SETTINGS.shake === false), s);

  // ⑥ 玩家看到的（沒有 ?hmsel=1）：選單藏起來、就算設定存了 mini 也一律原版
  await p.evaluate(() => localStorage.setItem('runeSettings', JSON.stringify({ handModel: 'mini', handModelV: 2 }))); await p.goto(`http://127.0.0.1:${PORT}/index.html?sim`, { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); s = await snap(); ok('⑥ 玩家一律用原版、設定裡看不到選單', s.lv === 'orig' && await p.evaluate(() => document.getElementById('hmRow').hidden), s);
  ok('全程 pageerror 0', pageErr.length === 0, pageErr.slice(0, 5));
  ok('全程 console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await b.close(); srv.close();
  console.log(`\n通過 ${res.ok.length}／${res.ok.length + res.bad.length}`); if (res.bad.length) { console.log('沒過：\n' + res.bad.join('\n')); process.exitCode = 1; }
})().catch(e => { console.error(e); process.exit(2); });
