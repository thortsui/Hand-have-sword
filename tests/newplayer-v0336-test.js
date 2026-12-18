// V0.3.36 新玩家：① 選畫質畫面馬上出現，選完之前不載手部辨識器／特效模組／開場街景（不凍住）；按「略過」才開始載 ② 第一次進遊戲問一次要不要開簡易施法
// 用法：node tests/newplayer-v0336-test.js [port]    截圖存 docs/experiments/newplayer_v0336/
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8997), SHOT = path.join(ROOT, 'docs/experiments/newplayer_v0336'); fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.webp': 'image/webp', '.wasm': 'application/wasm', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.webmanifest': 'application/manifest+json', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(ROOT, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(u)] || 'application/octet-stream', 'Cache-Control': 'no-cache' }); r.end(d); }); }).listen(PORT);
const res = { ok: [], bad: [] }, ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };
const HEAVY = /hand_landmarker|gesture_recognizer|vision_wasm|tasks-vision|fx3d\/(fxq\/|fire|ice|thunder|wind|earth|fusion|storm|stance|seal|dome|dual2|title|town|avatar|chars)|\.glb/;
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] }), errs = [];
  const mk = async () => { const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, hasTouch: true, isMobile: true, serviceWorkers: 'block' }), p = await ctx.newPage(), reqs = [];
    p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0, 200))); p.on('console', m => { if (m.type() === 'error' && !/INFO: |favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
    p.on('request', r => { if (HEAVY.test(r.url())) reqs.push(r.url().replace(/^https?:\/\/[^/]+\//, '').slice(0, 60)); });
    await p.addInitScript(() => { window.__lt = []; try { new PerformanceObserver(l => { for (const e of l.getEntries()) window.__lt.push([Math.round(e.startTime), Math.round(e.duration)]); }).observe({ entryTypes: ['longtask'] }); } catch (e) {}
      window.__qp = -1; const iv = setInterval(() => { const q = document.getElementById('qPick'); if (q && !q.hidden) { window.__qp = Math.round(performance.now()); clearInterval(iv); } }, 20); });
    return { ctx, p, reqs }; };
  // ① 新玩家
  { const { ctx, p, reqs } = await mk(); await p.goto(`http://127.0.0.1:${PORT}/`, { waitUntil: 'load', timeout: 120000 });
    await p.waitForFunction(() => window.__qp > 0, null, { timeout: 30000 }).catch(() => {});
    await p.waitForTimeout(6000);   // 玩家看畫面、考慮的這段時間
    const a = await p.evaluate(() => ({ qp: window.__qp, open: !document.getElementById('qPick').hidden, lt: window.__lt.filter(x => x[0] > window.__qp && x[1] >= 100), sizes: [...document.querySelectorAll('#qPick .qpLv button small')].map(s => s.textContent) }));
    ok('① 選畫質畫面馬上出現（開頁後 2 秒內）', a.qp > 0 && a.qp < 2000 && a.open, a.qp);
    // 辨識器的 wasm／模型檔、法陣模組有「先抓進快取」的預先下載（只是網路，不佔主執行緒）→ 不算；看的是會在主執行緒上跑很久的：五個元素的特效模組、開場街景／人物模組、模型檔
    const early = reqs.filter(u => /fx3d\/(fxq\/core|fxq\/fire|fire|ice|thunder|wind|earth|title|town|avatar|chars)\.js|\.glb/.test(u));
    ok('① 選完之前沒有去載元素特效模組、開場街景／人物模組、模型檔', early.length === 0, early.slice(0, 6));
    ok('① 畫面出現後 6 秒內沒有 ≥ 100 ms 的長工作（不凍住）', a.lt.length === 0, a.lt);
    ok('① 各畫質的下載大小有填上（不是「…」）', a.sizes.length === 4 && a.sizes.every(s => s && s !== '…'), a.sizes);
    await p.tap('#qPick .qpLv button[data-lv="mid"]'); await p.waitForTimeout(200);
    ok('① 點得動：選「中」', await p.evaluate(() => document.querySelector('#qPick .qpLv button[data-lv="mid"]').getAttribute('aria-checked') === 'true'));
    await p.screenshot({ path: path.join(SHOT, 'qpick.png') });
    await p.tap('#qpSkip'); await p.waitForTimeout(6000);
    const c = await p.evaluate(() => ({ open: !document.getElementById('qPick').hidden, key: localStorage.getItem('runeQPick') }));
    ok('① 按「略過」：畫面關掉、記住選擇、開始載辨識器和特效', !c.open && c.key === 'skip' && reqs.some(u => /tasks-vision|vision_wasm|hand_landmarker|gesture_recognizer/.test(u)) && reqs.some(u => /fx3d\//.test(u)), { key: c.key, n: reqs.length, first: reqs.slice(0, 4) });
    await p.reload({ waitUntil: 'load' }); await p.waitForTimeout(3500);
    ok('① 重新整理後不再跳選畫質（不是新玩家了）', await p.evaluate(() => document.getElementById('qPick').hidden));
    await ctx.close(); }
  // ② 簡易施法：第一次進遊戲問一次
  for (const pick of ['on', 'off']) { const { ctx, p } = await mk(); await p.goto(`http://127.0.0.1:${PORT}/?qpick=0&easyask=1`, { waitUntil: 'load', timeout: 120000 });
    await p.waitForFunction(() => window.__runeOK, null, { timeout: 120000 }); await p.waitForTimeout(500);
    const call = () => p.evaluate(() => { window.__sc = 0; return 0; });
    await call(); await p.evaluate(() => { document.getElementById('camBtn') ? 0 : 0; }); 
    // 直接叫進入鏡頭模式的那顆按鈕（程式呼叫的 click 不受就緒閘門影響；按鈕可能還藏在開場選單後面）
    await p.evaluate(() => { const b = [...document.querySelectorAll('button')].find(x => x.id === 'camBtn') || document.querySelector('#panel button'); b.click(); });
    await p.waitForTimeout(400);
    const d = await p.evaluate(() => ({ open: !document.getElementById('kbConfirm').hidden, txt: document.getElementById('kbCfTxt').textContent.slice(0, 14), okT: document.getElementById('kbCfOk').textContent, noT: document.getElementById('kbCfNo').textContent }));
    ok(`② [選${pick === 'on' ? '開啟' : '不用'}] 第一次進模式：跳出「要開啟簡易施法嗎」`, d.open && /簡易施法/.test(d.txt) && /開啟/.test(d.okT) && d.noT === '不用', d);
    if (pick === 'on') await p.screenshot({ path: path.join(SHOT, 'easy-ask.png') });
    await p.evaluate(id => document.getElementById(id).click(), pick === 'on' ? 'kbCfOk' : 'kbCfNo'); await p.waitForTimeout(300);
    const e = await p.evaluate(() => ({ open: !document.getElementById('kbConfirm').hidden, ask: localStorage.getItem('runeEasyAsk'), set: JSON.parse(localStorage.getItem('runeSettings') || '{}').easyCast, okT: document.getElementById('kbCfOk').textContent }));
    ok(`② [選${pick === 'on' ? '開啟' : '不用'}] 視窗關掉、設定存成 ${pick === 'on'}、記住問過、按鈕文字還原`, !e.open && e.ask === pick && e.set === (pick === 'on') && e.okT === '確定', e);
    await p.reload({ waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK, null, { timeout: 120000 }); await p.waitForTimeout(500);
    await p.evaluate(() => { const b = [...document.querySelectorAll('button')].find(x => x.id === 'camBtn') || document.querySelector('#panel button'); b.click(); }); await p.waitForTimeout(400);
    ok(`② [選${pick === 'on' ? '開啟' : '不用'}] 重新整理後再進模式：不再問`, await p.evaluate(() => document.getElementById('kbConfirm').hidden));
    await ctx.close(); }
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  fs.writeFileSync(path.join(SHOT, 'result.json'), JSON.stringify({ when: new Date().toISOString(), ok: res.ok.length, bad: res.bad }, null, 1));
  console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
