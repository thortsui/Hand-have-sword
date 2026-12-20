// 遊戲內 FPS 小字測試：開場看不到；進森林（手機直式）／鏡頭模式（電腦）後左上角看得到、數字 > 0、不遮按鈕與 HUD；?nofps、?perf=1 不出現。
// 用法：node tests/fps-hud-test.js [port] [phone|desktop|both]   截圖存 docs/experiments/fps_hud/（原尺寸，之後縮到長邊 ≤ 900）
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8973), WHICH = process.argv[3] || 'both', SHOT = path.join(ROOT, 'docs/experiments/fps_hud');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const PHONE = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36' };
const DESK = { viewport: { width: 1280, height: 800 }, permissions: ['camera'], serviceWorkers: 'block' };

async function open(b, kind, qs = '') {
  const ctx = await b.newContext(kind === 'phone' ? PHONE : DESK), p = await ctx.newPage(), errs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message));
  await p.goto(`http://127.0.0.1:${PORT}/index.html${qs}`, { waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 120000 });
  for (let t = 0; t < 40 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
  if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await p.evaluate(() => document.getElementById('qpSkip').click()); await p.waitForTimeout(300); }
  await p.waitForTimeout(1500);
  return { ctx, p, errs };
}
// FPS 元素狀態：看不看得到、框、文字、跟哪些看得到的按鈕／HUD 重疊
const probe = p => p.evaluate(() => {
  const e = document.getElementById('fpsHud'); if (!e) return { exists: false };
  const r = e.getBoundingClientRect(), vis = !e.hidden && r.width > 0 && r.height > 0;
  const hit = (a, b) => a.left < b.right - 0.5 && a.right > b.left + 0.5 && a.top < b.bottom - 0.5 && a.bottom > b.top + 0.5;
  const others = [...document.querySelectorAll('button, #monHud, #phoneHud, #sbList, #skMini, #tut, #ver, #stTimer, #bossBar, #toast')].filter(x => x !== e && !x.closest('[hidden]') && getComputedStyle(x).visibility !== 'hidden');
  const over = vis ? others.filter(x => { const b = x.getBoundingClientRect(); return b.width > 0 && b.height > 0 && hit(r, b); }).map(x => x.id || x.tagName + ':' + x.textContent.slice(0, 8)) : [];
  return { exists: true, vis, text: e.textContent, x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height), vw: innerWidth, vh: innerHeight, over, mode: typeof mode !== 'undefined' ? mode : '?' };
});

async function run(kind) {
  const b = await pw.chromium.launch({ args: ARGS }), res = { kind, ok: [], bad: [], info: [] };
  const ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); };
  try {
    const { ctx, p, errs } = await open(b, kind);
    let s = await probe(p); ok('開場：FPS 看不到', s.exists && !s.vis, s);
    await p.evaluate(() => document.getElementById('tCoop').click()); await p.waitForTimeout(1200);
    s = await probe(p); ok('模式選單：FPS 看不到', !s.vis, s);
    const btn = kind === 'phone' ? '#vrBtn' : '#camBtn';
    await p.evaluate(sel => document.querySelector(sel).click(), btn);   // V0.3.42 其他模式改滾輪，原本的按鈕藏在後面 → 用程式按
    try { await p.waitForFunction(() => document.getElementById('panel').hidden && !document.getElementById('phoneCtl').hidden, null, { timeout: 120000 }); } catch (e) { ok('進遊戲', false, await p.evaluate(() => document.getElementById('msg').textContent)); }
    try { await p.waitForFunction(() => { const w = document.getElementById('warmBox'); return !w || w.hidden; }, null, { timeout: 240000 }); } catch (e) { res.info.push('準備法術特效遮罩 240 秒內沒收起'); }   // 預熱遮罩收起才取樣、截圖（遮罩底下 FPS 被蓋住）
    await p.waitForTimeout(3000);
    const samples = [];
    for (let i = 0; i < 6; i++) { s = await probe(p); samples.push(s); await p.waitForTimeout(700); }
    res.info.push(samples.map(x => `${x.text}@(${x.x},${x.y}) ${x.w}x${x.h}`).join(' | '));
    const last = samples[samples.length - 1], n = parseInt(last.text, 10);
    ok('遊戲中：FPS 看得到', last.vis, last);
    ok('文字格式「N FPS」且 N > 0', /^\d+ FPS$/.test(last.text) && n > 0 && n < 400, last.text);
    ok('在左上（x < 寬的一半、y < 120）', last.x < last.vw / 2 && last.y < 120, [last.x, last.y]);
    ok('六次取樣都不遮按鈕／HUD', samples.every(x => x.over.length === 0), samples.map(x => x.over).filter(x => x.length));
    ok('字小（高 ≤ 20px）', last.h <= 20, last.h);
    ok('pointer-events:none', await p.evaluate(() => getComputedStyle(document.getElementById('fpsHud')).pointerEvents === 'none'));
    await p.screenshot({ path: path.join(SHOT, kind === 'phone' ? 'phone-forest.png' : 'desktop-cam.png') });
    await p.evaluate(() => document.getElementById('endBtn').click()); await p.waitForTimeout(2500);
    s = await probe(p); ok('結束遊戲回選單：FPS 收起', !s.vis, s);
    ok('沒有頁面錯誤', errs.length === 0, errs.slice(0, 3));
    await ctx.close();
    // ?nofps、?perf=1：不出現 FPS 小字
    for (const qs of ['?nofps', '?perf=1']) { const o = await open(b, kind, qs); const ex = await o.p.evaluate(() => !!document.getElementById('fpsHud')); ok(qs + '：沒有 FPS 元素', !ex); await o.ctx.close(); }
  } catch (e) { ok('例外', false, String(e).slice(0, 300)); }
  await b.close(); return res;
}
(async () => {
  const kinds = WHICH === 'both' ? ['phone', 'desktop'] : [WHICH]; let bad = 0;
  for (const k of kinds) { const r = await run(k); bad += r.bad.length;
    console.log(`== ${k}：通過 ${r.ok.length}、失敗 ${r.bad.length}`); r.info.forEach(x => console.log('  i', x)); r.ok.forEach(x => console.log('  ✓', x)); r.bad.forEach(x => console.log('  ✗', x)); }
  srv.close(); process.exit(bad ? 1 : 0);
})();
