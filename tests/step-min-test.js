// 手勢停留時間（SETTINGS.stepMin → STEP_MIN）測試（2026-12-20，V0.3.44）
//   ① 新玩家預設 0.15；設定頁「操作設定 → 施法」有 #setStepMin、選項 0.10～0.40（7 個）、顯示目前值
//   ② cleanSeq：中間閃過 0.17 秒的手勢——0.15 時算一步、0.25 時被拿掉；0.10 時 0.12 秒的手勢也算；整理輪次不會讓實際門檻高於 STEP_MIN
//   ③ 在設定頁改成 0.25 → STEP_MIN 馬上變、localStorage 存了；重新載入後 STEP_MIN、選單都還是 0.25
//   ④ 舊存檔沒有 stepMin → 0.15；亂值 → 0.15
//   截圖：docs/experiments/step_min/settings.png（另存 -small.png，長邊 ≤512）
// 用法：node tests/step-min-test.js [port]（不用 MediaPipe，筆電可跑）
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8873), SHOT = path.join(ROOT, 'docs/experiments/step_min');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const res = { ok: [], bad: [] };
const ok = (name, cond, extra) => { const s = name + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log(cond ? '✓' : '✗', s); };
const URL0 = `http://127.0.0.1:${PORT}/index.html?sim`;
const load = async p => { await p.goto(URL0 + '&t=' + Date.now(), { waitUntil: 'load', timeout: 120000 }); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 180000 }); };
const D = (p, s) => p.evaluate(s => window.__sim.dbg(s), s);
// 劍指 0.5 → 閃過手槍 dt → 劍指 0.5 → 張開 0.5：整理後步驟（看閃過的那步還在不在）
const probe = dt => `(() => { let t = 0; const q = [['sword',0.5],['gun',${dt}],['sword',0.5],['open',0.5]].map(([p,d]) => { const o = { p, t0: t, t1: t + d }; t += d; return o; }); return cleanSeq(q, t).map(x => x.p).join(','); })()`;
(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, serviceWorkers: 'block' }); const p = await ctx.newPage();
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  await load(p);
  // ①
  ok('① 預設 STEP_MIN＝0.15', await D(p, 'STEP_MIN') === 0.15, await D(p, 'STEP_MIN'));
  ok('① 預設整理輪次＝[0.1, 0.15]', await D(p, 'stepPasses().join(",")') === '0.1,0.15', await D(p, 'stepPasses().join(",")'));
  // ②
  const r15 = await D(p, probe(0.17));
  ok('② 0.15：閃過 0.17 秒的手勢算一步', r15 === 'sword,gun,sword,open', r15);
  ok('② 0.15：閃過 0.14 秒的手勢不算（前後劍指接回去）', await D(p, probe(0.14)) === 'sword,open', await D(p, probe(0.14)));
  await D(p, 'STEP_MIN = 0.25; 0');
  ok('② 0.25：閃過 0.17 秒被拿掉', await D(p, probe(0.17)) === 'sword,open', await D(p, probe(0.17)));
  ok('② 0.25：整理輪次＝[0.1, 0.18, 0.25]', await D(p, 'stepPasses().join(",")') === '0.1,0.18,0.25');
  await D(p, 'STEP_MIN = 0.1; 0');
  ok('② 0.10：閃過 0.12 秒的手勢算一步', await D(p, probe(0.12)) === 'sword,gun,sword,open', await D(p, probe(0.12)));
  ok('② 0.10：整理輪次＝[0.1]', await D(p, 'stepPasses().join(",")') === '0.1');
  await D(p, 'STEP_MIN = 0.15; 0');
  // ③
  await p.click('#tSet').catch(() => p.evaluate(() => document.getElementById('tSet').click()));
  await p.waitForFunction(() => !document.getElementById('skSet').hidden, null, { timeout: 10000 });
  const ui = await p.evaluate(() => { const s = document.getElementById('setStepMin'), secs = [...document.querySelectorAll('#skSet h2.setSec, #skSet #setStepMin')].map(e => e.id || e.textContent.trim());
    return { has: !!s, val: s && s.value, opts: s ? [...s.options].map(o => o.value) : [], order: secs }; });
  ok('③ 設定頁有 #setStepMin、顯示 0.15', ui.has && ui.val === '0.15', ui.val);
  ok('③ 選項 0.10～0.40 共 7 個', ui.opts.join(',') === '0.1,0.15,0.2,0.25,0.3,0.35,0.4', ui.opts);
  ok('③ 在「操作設定」區（畫質效能之後、自訂技能之前）', ui.order.indexOf('setStepMin') > ui.order.indexOf('setSecCtl') && ui.order.indexOf('setSecCtl') > ui.order.indexOf('setSecPerf') && (ui.order.indexOf('setSecSkill') < 0 || ui.order.indexOf('setStepMin') < ui.order.indexOf('setSecSkill')), ui.order);
  await p.evaluate(() => document.getElementById('setStepMin').scrollIntoView({ block: 'center' })); await p.waitForTimeout(300);
  await p.screenshot({ path: path.join(SHOT, 'settings.png') });
  await p.selectOption('#setStepMin', '0.25'); await p.waitForTimeout(200);
  ok('③ 改成 0.25 → STEP_MIN 馬上變', await D(p, 'STEP_MIN') === 0.25);
  ok('③ 改完 0.17 秒閃過被拿掉（生效）', await D(p, probe(0.17)) === 'sword,open');
  const ls = await p.evaluate(() => JSON.parse(localStorage.getItem('runeSettings') || '{}').stepMin);
  ok('③ localStorage 存了 0.25', ls === 0.25, ls);
  await load(p);
  ok('③ 重新載入後 STEP_MIN 還是 0.25', await D(p, 'STEP_MIN') === 0.25, await D(p, 'STEP_MIN'));
  await p.evaluate(() => document.getElementById('tSet').click()); await p.waitForFunction(() => !document.getElementById('skSet').hidden, null, { timeout: 10000 });
  ok('③ 重新載入後選單顯示 0.25', await p.evaluate(() => document.getElementById('setStepMin').value) === '0.25');
  // ④
  await p.evaluate(() => { const o = JSON.parse(localStorage.getItem('runeSettings') || '{}'); delete o.stepMin; localStorage.setItem('runeSettings', JSON.stringify(o)); });
  await load(p); ok('④ 舊存檔沒有 stepMin → 0.15', await D(p, 'STEP_MIN') === 0.15);
  await p.evaluate(() => { const o = JSON.parse(localStorage.getItem('runeSettings') || '{}'); o.stepMin = 7; localStorage.setItem('runeSettings', JSON.stringify(o)); });
  await load(p); ok('④ 亂值 7 → 0.15', await D(p, 'STEP_MIN') === 0.15);
  ok('pageerror 0', errs.length === 0, errs.slice(0, 3));
  console.log(`通過 ${res.ok.length}／失敗 ${res.bad.length}`);
  await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); srv.close(); process.exit(1); });
