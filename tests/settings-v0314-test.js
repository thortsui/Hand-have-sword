// V0.3.14 設定：建模畫質／特效畫質分開（SETTINGS.quality／SETTINGS.fxQual）
//   ① 舊存檔轉換：只有 quality 的 runeSettings → 開頁後補上 fxQual（低→低、中→中、高→高、極高→高）、寫回 localStorage（不多存別的欄位）
//   ② 混搭：存檔 quality／fxQual 各自生效 —— 載的特效模組（快速版 fx3d/fxq／精美版 fx3d/classic）、卡片球旗標 __fxqCard
//   ③ 設定分頁「特效畫質」：切換 → 顯示下載大小 → 下載 → 存 fxQual（建模不變）→「立即重新整理」
//   ④ 選畫質下載（qPick）的特效跟著規則 qpFxFor：特效還是預設對應 → 跟著換；混搭過 → 不動
//   console 錯誤要是 0
// 用法：node tests/settings-v0314-test.js [port]
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8983);
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.bin': 'application/octet-stream', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream', 'content-length': d.length }); r.end(q.method === 'HEAD' ? undefined : d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const res = { ok: [], bad: [] }, ok = (n, c, x) => { (c ? res.ok : res.bad).push(n + (x !== undefined ? ' ' + JSON.stringify(x) : '')); console.log((c ? '✓ ' : '✗ ') + n + (x !== undefined ? ' ' + JSON.stringify(x) : '')); };
const info = p => p.evaluate(() => ({ q: SETTINGS.quality, fq: SETTINGS.fxQual, ls: JSON.parse(localStorage.getItem('runeSettings') || 'null'), card: !!globalThis.__fxqCard,
  fx: [...new Set(performance.getEntriesByType('resource').map(x => x.name).map(x => (x.match(/\/fx3d\/(?:(fxq|classic)\/)?(fire|seal)\.js/) || [])).filter(m => m[0]).map(m => (m[1] || '') + '/' + m[2]))].sort() }));
(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: 'block' }), p = await ctx.newPage(), errs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0, 200))); p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  const open = async (saved, qs = '?sim') => {
    await p.goto(`http://127.0.0.1:${PORT}/index.html?sim`, { waitUntil: 'load' });
    await p.evaluate(s => { localStorage.clear(); if (s) localStorage.setItem('runeSettings', JSON.stringify(s)); localStorage.setItem('runeQPick', 'skip'); }, saved);
    await p.goto(`http://127.0.0.1:${PORT}/index.html${qs}`, { waitUntil: 'load' });
    await p.waitForFunction(() => window.__runeOK && window.__sim ? window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.seal') : !!window.__runeOK, null, { timeout: 180000, polling: 500 });
    await p.waitForTimeout(1500); return info(p);
  };
  // ① 舊存檔轉換
  for (const [q, want] of [['low', 'low'], ['mid', 'mid'], ['high', 'high'], ['ultra', 'high']]) {
    const r = await open({ quality: q, shake: false });
    const fine = want === 'high', fxOk = fine ? r.fx.includes('classic/fire') && !r.fx.some(x => x.startsWith('fxq/')) : r.fx.includes('fxq/fire') && !r.fx.includes('classic/fire');
    ok(`舊存檔 quality=${q} → fxQual=${want}、寫回存檔、其他欄位不變、特效模組對`, r.fq === want && r.ls && r.ls.fxQual === want && r.ls.quality === q && r.ls.shake === false && Object.keys(r.ls).length === 3 && fxOk && r.card === (want === 'low'), r);
  }
  const r0 = await open(null); ok('新玩家（沒存檔）：fxQual＝低、不寫存檔', r0.fq === 'low' && r0.ls === null && r0.card && r0.fx.includes('fxq/fire'), r0);
  // ② 混搭
  for (const [q, fq] of [['low', 'high'], ['low', 'mid'], ['high', 'low'], ['ultra', 'mid'], ['mid', 'high']]) {
    const r = await open({ quality: q, fxQual: fq });
    const qlv = await p.evaluate(() => __sim.dbg('QUAL'));
    const fxOk = fq === 'high' ? r.fx.includes('classic/fire') && !r.fx.some(x => x.startsWith('fxq/')) : r.fx.includes('fxq/fire') && !r.fx.includes('classic/fire');
    ok(`混搭 建模${q}＋特效${fq}：建模等級、特效模組、卡片球都對`, qlv === q && r.fq === fq && fxOk && r.card === (fq === 'low'), { qlv, ...r });
  }
  // ④ qpFxFor
  { await open({ quality: 'low', fxQual: 'low' }); const a = await p.evaluate(() => ['low', 'mid', 'high', 'ultra'].map(l => __sim.dbg(`qpFxFor('${l}')`)));
    ok('qPick：特效是預設對應 → 跟著建模換（低中高高）', a.join() === 'low,mid,high,high', a);
    await open({ quality: 'low', fxQual: 'high' }); const c = await p.evaluate(() => ['low', 'mid', 'high', 'ultra'].map(l => __sim.dbg(`qpFxFor('${l}')`)));
    ok('qPick：混搭過（建模低＋特效高）→ 特效不動', c.join() === 'high,high,high,high', c);
    const u = await p.evaluate(() => __sim.dbg(`[qpFxUrls('high', 'low').map(x => x.split('/fx3d/')[1].split('?')[0]), qpFxUrls('low', 'high').map(x => x.split('/fx3d/')[1].split('?')[0])]`));
    ok('qPick 下載清單：特效高＝精美版＋建模低的動漫平塗；特效低＝快速版、建模高不帶 animec', u[0].includes('classic/fire.js') && !u[0].some(x => x.startsWith('fxq/')) && u[0].includes('animec.js') && u[1].includes('fxq/fire.js') && u[1].includes('fxq/core.js') && !u[1].includes('animec.js'), u); }
  // ③ 設定分頁切換（正常開場，不用 ?sim）
  { await open({ quality: 'low', fxQual: 'low' }, '');
    await p.waitForFunction(() => document.getElementById('title').classList.contains('btns'), null, { timeout: 120000 });
    await p.evaluate(() => document.getElementById('tSet').click()); await p.waitForTimeout(500);
    await p.evaluate(() => { const s = document.querySelector('#setFxQual select'); s.value = 'high'; s.dispatchEvent(new Event('change')); });
    await p.waitForFunction(() => /要下載/.test(document.querySelector('#setFxQual .qMsg').textContent), null, { timeout: 30000 }).catch(() => {});
    const m1 = await p.evaluate(() => ({ msg: document.querySelector('#setFxQual .qMsg').textContent, btn: [...document.querySelectorAll('#setFxQual .qBtns button')].map(b => b.textContent) }));
    ok('設定：選特效高 → 顯示下載大小＋下載／取消', /要下載 [\d.]+ MB/.test(m1.msg) && m1.btn.join() === '下載,取消', m1);
    await p.evaluate(() => document.querySelector('#setFxQual .qBtns button').click());
    await p.waitForFunction(() => /重新整理後生效/.test(document.querySelector('#setFxQual .qMsg').textContent), null, { timeout: 60000 }).catch(() => {});
    const m2 = await p.evaluate(() => ({ msg: document.querySelector('#setFxQual .qMsg').textContent, ls: JSON.parse(localStorage.getItem('runeSettings')), btn: [...document.querySelectorAll('#setFxQual .qBtns button')].map(b => b.textContent) }));
    ok('設定：下載完 → 存 fxQual=high、建模還是低、有「立即重新整理」', m2.ls.fxQual === 'high' && m2.ls.quality === 'low' && m2.btn[0] === '立即重新整理', m2);
    const nav = p.waitForNavigation({ timeout: 120000 }); await p.evaluate(() => document.querySelector('#setFxQual .qBtns button').click()); await nav;
    await p.waitForFunction(() => window.__runeOK, null, { timeout: 120000 }); await p.waitForTimeout(6000);
    const r = await info(p); ok('重新整理後：建模低＋特效高（精美版、沒有卡片球）', r.q === 'low' && r.fq === 'high' && !r.card && r.fx.includes('classic/fire'), r);
    const sel = await p.evaluate(() => [document.querySelector('#setFxQual select').value, document.querySelector('#setQual select').value]); ok('設定兩排顯示目前值', sel.join() === 'high,low', sel); }
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await b.close(); srv.close();
  console.log(`\n通過 ${res.ok.length}、失敗 ${res.bad.length}`); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); srv.close(); process.exit(2); });
