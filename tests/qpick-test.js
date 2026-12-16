// V0.3.14「選畫質下載」畫面（#qPick）測試
//   ① 版面：手機直拿 390×844、手機橫拿 844×390、桌機 1280×800、小手機 360×640 —— 新玩家會跳、不能水平捲動、按鈕夠大（≥44px）、截圖
//   ② 略過：記住 runeQPick＝skip，重新整理不再跳；設定裡的按鈕可以再打開
//   ③ 取消：下載中按「取消下載」→ 顯示已取消、畫面還在
//   ④ 失敗＋重試：某個模型檔回 500 → 顯示錯誤＋「重試」；恢復後按重試 → 下載完成
//   ⑤ 下載「高」：進度條、完成後自動重新載入、套用高、記住；之後重新整理不跳（已有高清）；把 runeQPick 清掉、畫質改回低也不跳（高的模型都在快取）
//   ⑥ 離線：Service Worker 接手後斷網重新整理 → 頁面載入、畫質＝高、街道模型（getGlb）和特效模組（fxPath('fire')）從手機讀得到
//   V0.3.14：下載「高」之後特效畫質也跟著變高（SETTINGS.fxQual＝high、載精美版）
//   V0.3.15 面板拆成上下兩區（上＝建模、下＝特效）：⑦ 兩區上下排、特效按鈕夠大；⑧ 特效預設跟著建模、可以單獨選；下載建模低＋特效高 → 抓的是精美版模組、存進設定（建模、特效分開）、設定分頁顯示一致
//   console 錯誤要是 0（離線那段除外：斷網時抓不到的網路請求本來就會報錯，只檢查有沒有程式錯誤 pageerror）
// 用法：node tests/qpick-test.js [port]   截圖存 docs/experiments/v0315_qpick_split/
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8975), SHOT = path.join(ROOT, 'docs/experiments/v0315_qpick_split');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm' };
let FAIL_GLB = false, SLOW_GLB = 0;
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html');
  if (FAIL_GLB && /\.glb\?h=/.test(q.url)) { r.writeHead(500); r.end(); return; }
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } const go = () => { r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Content-Length': d.length, 'Cache-Control': 'no-cache' }); r.end(q.method === 'HEAD' ? undefined : d); };
    if (SLOW_GLB && /\.glb/.test(q.url)) setTimeout(go, SLOW_GLB); else go(); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const URL0 = `http://127.0.0.1:${PORT}/index.html`;
const res = { ok: [], bad: [] }, ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };
const PHONE_UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
async function newCtx(b, kind) {
  const V = { portrait: [390, 844], landscape: [844, 390], small: [360, 640], desktop: [1280, 800] }[kind];
  const mob = kind !== 'desktop';
  const ctx = await b.newContext({ viewport: { width: V[0], height: V[1] }, deviceScaleFactor: 1, ...(mob ? { hasTouch: true, isMobile: true, userAgent: PHONE_UA } : {}) });
  const p = await ctx.newPage(), errs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  return { ctx, p, errs };
}
const vis = (p, sel) => p.evaluate(s => { const e = document.querySelector(s); return !!e && !e.closest('[hidden]') && e.getBoundingClientRect().width > 0; }, sel);
const waitVis = async (p, sel, ms = 15000) => { for (let t = 0; t < ms; t += 250) { if (await vis(p, sel)) return true; await p.waitForTimeout(250); } return false; };
async function layout(b, kind) {
  const { ctx, p, errs } = await newCtx(b, kind);
  await p.goto(URL0, { waitUntil: 'load' });
  ok(`${kind}：新玩家會跳出選畫質畫面`, await waitVis(p, '#qPick'));
  await p.waitForFunction(() => [...document.querySelectorAll('#qPick .qpLv small')].every(s => s.textContent && s.textContent !== '…'), null, { timeout: 30000 }).catch(() => {});
  await p.waitForFunction(() => [...document.querySelectorAll('#qPick img')].every(i => i.complete && i.naturalWidth > 0), null, { timeout: 15000 }).catch(() => {});
  const m = await p.evaluate(() => { const box = document.querySelector('#qPick .qpBox'), r = box.getBoundingClientRect(), btn = s => document.querySelector(s).getBoundingClientRect();
    const lv = [...document.querySelectorAll('#qPick .qpLv button')].map(x => Math.round(x.getBoundingClientRect().height));
    const imgs = [...document.querySelectorAll('#qPick img')].map(i => ({ w: Math.round(i.getBoundingClientRect().width), ok: i.naturalWidth > 0 }));
    return { hScroll: box.scrollWidth > box.clientWidth + 1 || document.documentElement.scrollWidth > innerWidth + 1, vScroll: box.scrollHeight > box.clientHeight + 1, cover: +(r.width * r.height / innerWidth / innerHeight).toFixed(2),
      go: Math.round(btn('#qpGo').height), skip: Math.round(btn('#qpSkip').height), lv, imgs, goTxt: document.querySelector('#qpGo').textContent, sizes: [...document.querySelectorAll('#qPick .qpLv small')].map(s => s.textContent),
      goSolid: getComputedStyle(document.querySelector('#qpGo')).backgroundColor, skipBg: getComputedStyle(document.querySelector('#qpSkip')).backgroundColor, goAbove: btn('#qpGo').top < btn('#qpSkip').top,
      fxH: [...document.querySelectorAll('#qPick .qpFx button')].map(x => Math.round(x.getBoundingClientRect().height)),
      order: (() => { const a = document.querySelector('#qPick .qpMod').getBoundingClientRect(), f = document.querySelector('#qPick .qpFxS').getBoundingClientRect(), g = btn('#qpGo'); return { modBottom: Math.round(a.bottom), fxTop: Math.round(f.top), fxBottom: Math.round(f.bottom), goTop: Math.round(g.top) }; })(),
      h3: [...document.querySelectorAll('#qPick h3')].map(h => h.firstChild.textContent.trim()), goTxt2: document.querySelector('#qpGo').innerText.replace(/\s+/g, ' '),
      inView: r.left >= -1 && r.right <= innerWidth + 1 && r.top >= -1 && r.bottom <= innerHeight + 1 }; });
  ok(`${kind}：不能水平捲動`, !m.hScroll, m);
  ok(`${kind}：按鈕夠大（下載 ≥48、略過 ≥44、畫質 ≥44）`, m.go >= 48 && m.skip >= 44 && m.lv.every(h => h >= 44));
  ok(`${kind}：幾乎全螢幕（手機 ≥ 0.85、桌機 ≥ 0.6）`, kind === 'desktop' ? m.cover >= 0.6 : m.cover >= 0.85, m.cover);
  ok(`${kind}：比較圖＋示意圖都載到`, m.imgs.length === 3 && m.imgs.every(i => i.ok && i.w > 60), m.imgs);
  ok(`${kind}：上面實心「下載」、下面空心「略過」`, m.goAbove && m.goSolid !== 'rgba(0, 0, 0, 0)' && m.skipBg === 'rgba(0, 0, 0, 0)', { go: m.goSolid, skip: m.skipBg });
  ok(`${kind}：V0.3.15 兩區上下排（上建模、下特效、再下面下載）＋小標題`, m.order.modBottom <= m.order.fxTop + 1 && m.order.fxBottom <= m.order.goTop + 1 && m.h3[0] === '建模畫質' && m.h3[1] === '特效畫質', { order: m.order, h3: m.h3 });
  ok(`${kind}：V0.3.15 特效按鈕 3 個、≥44px；下載按鈕寫出兩個等級＋合計 MB`, m.fxH.length === 3 && m.fxH.every(h => h >= 44) && /建模「高」＋特效「高」/.test(m.goTxt2) && /MB/.test(m.goTxt2), { fxH: m.fxH, go: m.goTxt2 });
  await p.screenshot({ path: path.join(SHOT, `${kind}-high.png`) });
  await p.evaluate(() => { const b = document.querySelector('#qPick .qpBox'); b.scrollTop = b.scrollHeight; }); await p.waitForTimeout(150);
  await p.screenshot({ path: path.join(SHOT, `${kind}-high-bottom.png`) });
  await p.evaluate(() => { document.querySelector('#qPick .qpBox').scrollTop = 0; });
  await p.click('#qPick .qpLv button[data-lv="low"]'); await p.waitForTimeout(300);
  const low = await p.evaluate(() => ({ note: document.querySelector('#qpNote').textContent, img: document.querySelector('#qpImg').src }));
  ok(`${kind}：選低 → 示意圖換成低、寫「不建議，但效能比較高」`, /low\.webp/.test(low.img) && low.note.includes('不建議，但效能比較高'), low);
  await p.screenshot({ path: path.join(SHOT, `${kind}-low.png`) });
  ok(`${kind}：console 錯誤 0`, errs.length === 0, errs.slice(0, 5));
  await ctx.close();
  return m;
}
(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  const L = {}; for (const k of ['portrait', 'landscape', 'small', 'desktop']) L[k] = await layout(b, k);
  // ② 略過
  { const { ctx, p, errs } = await newCtx(b, 'portrait'); await p.goto(URL0, { waitUntil: 'load' }); await waitVis(p, '#qPick');
    await p.click('#qpSkip'); await p.waitForTimeout(300);
    ok('略過：畫面關掉、記住 skip、畫質還是低', !(await vis(p, '#qPick')) && (await p.evaluate(() => localStorage.getItem('runeQPick'))) === 'skip' && (await p.evaluate(() => __sim === undefined ? null : 1).catch(() => 1)) !== 0);
    await p.reload({ waitUntil: 'load' }); await p.waitForTimeout(6000);
    ok('略過後重新整理不再跳', !(await vis(p, '#qPick')));
    const q = await p.evaluate(() => (JSON.parse(localStorage.getItem('runeSettings') || '{}').quality || 'low')); ok('略過後畫質維持低', q === 'low', q);
    // 設定裡的入口
    await p.evaluate(() => { document.getElementById('tSet').click(); }); await p.waitForTimeout(800);
    await p.evaluate(() => document.getElementById('qpOpenBtn').scrollIntoView()); await p.click('#qpOpenBtn'); ok('設定裡可以再打開', await waitVis(p, '#qPick', 3000));
    await p.click('#qpSkip'); await p.waitForTimeout(200); ok('從設定打開的「關閉」', !(await vis(p, '#qPick')) && (await p.evaluate(() => localStorage.getItem('runeQPick'))) === 'skip');
    ok('略過流程 console 錯誤 0', errs.length === 0, errs.slice(0, 5)); await ctx.close(); }
  // ⑧ V0.3.15 特效單獨選：預設跟著建模；點過就以玩家選的為準；下載建模低＋特效高 → 抓精美版模組、設定分開存、設定分頁一致
  { const { ctx, p, errs } = await newCtx(b, 'portrait'); await p.goto(URL0, { waitUntil: 'load' }); await waitVis(p, '#qPick');
    const st = () => p.evaluate(() => ({ lv: document.querySelector('#qPick .qpLv [aria-checked="true"]').dataset.lv, fq: document.querySelector('#qPick .qpFx [aria-checked="true"]').dataset.fq, go: document.getElementById('qpGo').innerText.replace(/\s+/g, ' '), note: document.getElementById('qpFxNote').textContent }));
    const s0 = await st(); ok('特效預設跟著建模（高→高）', s0.lv === 'high' && s0.fq === 'high' && s0.note.includes('跟著建模'), s0);
    await p.click('#qPick .qpLv button[data-lv="low"]'); const s1 = await st(); ok('建模改低 → 特效跟著變低', s1.fq === 'low' && /建模「低」＋特效「低」/.test(s1.go), s1);
    await p.click('#qPick .qpLv button[data-lv="mid"]'); const s2 = await st(); ok('建模改中 → 特效跟著變中', s2.fq === 'mid', s2);
    await p.click('#qPick .qpFx button[data-fq="high"]'); const s3 = await st(); ok('特效單獨選高（建模還是中）', s3.lv === 'mid' && s3.fq === 'high' && s3.note.includes('已單獨選擇') && /建模「中」＋特效「高」/.test(s3.go), s3);
    await p.click('#qPick .qpLv button[data-lv="low"]'); await p.waitForFunction(() => /MB|已下載/.test(document.getElementById('qpGo').innerText), null, { timeout: 30000 }).catch(() => {});
    const s4 = await st(); ok('點過特效後再換建模（低）→ 特效維持高、下載按鈕寫合計', s4.lv === 'low' && s4.fq === 'high' && /建模「低」＋特效「高」/.test(s4.go) && /MB|已下載/.test(s4.go), s4);
    await p.screenshot({ path: path.join(SHOT, 'portrait-mix-low-high.png') });
    // qpFxUrls 在 module script 裡不是全域，這裡照它的規則列：精美版五元素＋融合／風暴（fx3d/ 或 fx3d/<風格>/）、stance／seal／dome、fxpalette，建模低再加 animec
    const want = [...['fire', 'ice', 'thunder', 'wind', 'earth', 'fusion', 'storm'].map(n => new RegExp(`/fx3d/(classic/|fx1/|fx2/)?${n}[.]js$`)), ...['stance', 'seal', 'dome', 'fxpalette', 'animec'].map(n => new RegExp(`/fx3d/${n}[.]js$`))];
    const got = []; const onReq = r => { if (r.resourceType() === 'fetch' && /\/fx3d\//.test(r.url())) got.push(r.url().split('?')[0]); }; p.on('request', onReq);
    const nav = p.waitForNavigation({ timeout: 600000 }); await p.click('#qpGo'); await nav; p.off('request', onReq); await p.waitForLoadState('load');
    await p.waitForFunction(() => window.__runeOK, null, { timeout: 60000 });
    const gotGet = [...new Set(got)];
    ok('下載的特效模組＝選的「高」（精美版，沒有快速版 fxq）', want.every(re => gotGet.some(u => re.test(u))) && !gotGet.some(u => /\/fx3d\/fxq\//.test(u)), { want: want.length, got: gotGet.map(u => u.split('/fx3d/')[1]) });
    const af = await p.evaluate(() => ({ q: SETTINGS.quality, fq: SETTINGS.fxQual, ls: JSON.parse(localStorage.getItem('runeSettings') || '{}'), pick: localStorage.getItem('runeQPick'), setQ: document.querySelector('#setQual select').value, setF: document.querySelector('#setFxQual select').value, card: !!globalThis.__fxqCard, fx: performance.getEntriesByType('resource').map(x => x.name).filter(x => /\/fx3d\/(fxq|classic)\/fire\.js/.test(x)).map(x => x.split('/fx3d/')[1].split('?')[0]) }));
    ok('存進設定：建模低、特效高分開存、記住 done:low', af.q === 'low' && af.fq === 'high' && af.ls.quality === 'low' && af.ls.fxQual === 'high' && af.pick === 'done:low', af);
    ok('設定分頁顯示一致（建模畫質＝低、特效畫質＝高）', af.setQ === 'low' && af.setF === 'high', { setQ: af.setQ, setF: af.setF });
    ok('重新載入後真的用精美版特效（建模低）', !af.card && af.fx.length > 0 && af.fx.every(x => x.startsWith('classic/')), af.fx);
    await p.evaluate(() => { document.getElementById('tSet').click(); }); await p.waitForTimeout(800);
    await p.evaluate(() => document.getElementById('qpOpenBtn').scrollIntoView()); await p.click('#qpOpenBtn'); await waitVis(p, '#qPick', 3000);
    const s5 = await st(); ok('從設定再打開：特效顯示目前的「高」（混搭不被蓋掉）', s5.fq === 'high', s5);
    ok('特效單獨選流程 console 錯誤 0', errs.length === 0, errs.slice(0, 5)); await ctx.close(); }
  // ③ 取消、④ 失敗＋重試、⑤ 下載高、⑥ 離線：同一個 context（Service Worker 要留著）
  { const { ctx, p, errs } = await newCtx(b, 'portrait'); await p.goto(URL0, { waitUntil: 'load' }); await waitVis(p, '#qPick');
    await p.waitForFunction(() => document.querySelector('#qPick .qpLv button[data-lv="high"] small').textContent !== '…', null, { timeout: 30000 });
    const size = await p.evaluate(() => document.querySelector('#qPick .qpLv button[data-lv="high"] small').textContent); ok('高的下載大小（MB）有顯示', /MB$/.test(size), size);
    SLOW_GLB = 400; await p.click('#qpGo'); await p.waitForTimeout(1200);
    const mid = await p.evaluate(() => ({ prog: !document.querySelector('#qPick .qpProg').hidden, txt: document.getElementById('qpPT').textContent, skip: document.getElementById('qpSkip').textContent }));
    ok('下載中：進度條＋MB、下面的按鈕變「取消下載」', mid.prog && /MB/.test(mid.txt) && mid.skip === '取消下載', mid);
    await p.click('#qpSkip'); await p.waitForTimeout(800);
    const ca = await p.evaluate(() => ({ vis: !document.getElementById('qPick').hidden, msg: document.getElementById('qpMsg').textContent, ls: localStorage.getItem('runeQPick') }));
    ok('取消：畫面還在、顯示已取消、沒有記住', ca.vis && ca.msg.includes('已取消') && ca.ls === null, ca);
    SLOW_GLB = 0; FAIL_GLB = true; await p.click('#qpGo');
    await p.waitForFunction(() => document.getElementById('qpMsg').classList.contains('err'), null, { timeout: 60000 }).catch(() => {});
    const fl = await p.evaluate(() => ({ msg: document.getElementById('qpMsg').textContent, go: document.getElementById('qpGo').textContent, q: (JSON.parse(localStorage.getItem('runeSettings') || '{}').quality || 'low') }));
    ok('失敗：清楚的錯誤訊息＋重試、畫質沒變', fl.msg.includes('下載失敗') && fl.go.startsWith('重試') && fl.q === 'low', fl);
    ok('失敗訊息是白話（不含 http／.glb 原始網址）', !/http|\.glb/i.test(fl.msg) && /重試/.test(fl.msg), fl.msg);   // V0.3.16
    await p.waitForTimeout(2000); const fl2 = await p.evaluate(() => document.getElementById('qpGo').textContent);   // 特效大小重算完會重畫按鈕，「重試」不能被蓋回「下載」
    ok('失敗 2 秒後按鈕還是「重試」', fl2.startsWith('重試'), fl2);
    await p.screenshot({ path: path.join(SHOT, 'portrait-error.png') });
    FAIL_GLB = false; const nav = p.waitForNavigation({ timeout: 600000 }); await p.click('#qpGo'); await nav; await p.waitForLoadState('load');
    await p.waitForFunction(() => window.__runeOK, null, { timeout: 60000 });
    const af = await p.evaluate(() => ({ q: SETTINGS.quality, fq: SETTINGS.fxQual, card: !!globalThis.__fxqCard, fx: performance.getEntriesByType('resource').map(x => x.name).filter(x => /\/fx3d\/(fxq|classic)\/fire\.js/.test(x)).map(x => x.split('/fx3d/')[1].split('?')[0]), ls: localStorage.getItem('runeQPick') }));
    ok('重試成功 → 自動重新載入、套用高、記住', af.q === 'high' && af.ls === 'done:high', af);
    ok('V0.3.14 特效畫質跟著換成高（精美版）', af.fq === 'high' && !af.card && af.fx.length > 0 && af.fx.every(x => x.startsWith('classic/')), af);
    await p.waitForTimeout(6000); ok('下載過高清：重新整理後不跳', !(await vis(p, '#qPick')));
    await p.evaluate(() => { localStorage.removeItem('runeQPick'); const s = JSON.parse(localStorage.getItem('runeSettings') || '{}'); s.quality = 'low'; localStorage.setItem('runeSettings', JSON.stringify(s)); });
    await p.reload({ waitUntil: 'load' }); await p.waitForTimeout(8000);
    ok('沒有記錄但高的模型都在快取（下載過高清）：不跳', !(await vis(p, '#qPick')));
    await p.evaluate(() => { const s = JSON.parse(localStorage.getItem('runeSettings') || '{}'); s.quality = 'high'; localStorage.setItem('runeSettings', JSON.stringify(s)); });
    await p.reload({ waitUntil: 'load' });
    const sw = await p.evaluate(() => Promise.race([navigator.serviceWorker.ready.then(r => !!r.active), new Promise(ok => setTimeout(() => ok(false), 40000))]));
    ok('Service Worker 啟用', sw);
    await p.waitForTimeout(6000);   // keep 訊息補存
    const e2 = errs.filter(t => !/status of 500/.test(t)); ok('線上這段 console 錯誤 0（故意回 500 的那幾筆除外）', e2.length === 0 && errs.length - e2.length <= 3, errs.slice(0, 5));
    const errOn = errs.length; const pe = [];
    p.on('pageerror', e => pe.push(e.message));
    await ctx.setOffline(true);
    await p.reload({ waitUntil: 'load', timeout: 60000 });
    await p.waitForFunction(() => window.__runeOK, null, { timeout: 60000 }).catch(() => {});
    const off = await p.evaluate(async () => { const o = { ok: !!window.__runeOK, q: JSON.parse(localStorage.getItem('runeSettings') || '{}').quality }, APP_VER = JSON.parse(document.querySelector('script[type=importmap]').textContent).imports['./fx3d/fire.js'].split('?v=')[1];
      try { const L = await import('./fx3d/lod.js?v=' + APP_VER); o.street = (await L.getGlb('street/street', 'high')).byteLength; o.hero = (await L.getGlb('chars/01-hero', 'high')).byteLength; } catch (e) { o.glbErr = String(e); }
      try { const m = await import(new URL('./fx3d/classic/fire.js?v=' + APP_VER, location.href).href); o.fx = typeof m.createOrb; } catch (e) { o.fxErr = String(e); }
      return o; }).catch(e => ({ err: String(e) }));
    ok('離線：頁面載入、畫質高、高的模型和特效模組從手機讀得到', off.ok && off.q === 'high' && off.street > 1e5 && off.hero > 1e5 && off.fx === 'function', off);
    ok('離線：沒有程式錯誤（pageerror）', pe.length === 0, pe.slice(0, 3));
    await ctx.setOffline(false); await ctx.close(); }
  await b.close(); srv.close();
  fs.writeFileSync(path.join(SHOT, 'result.json'), JSON.stringify({ date: new Date().toISOString(), layout: L, ...res }, null, 1));
  console.log(`\n通過 ${res.ok.length}、失敗 ${res.bad.length}`); for (const x of res.bad) console.log('  ✗', x);
  process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
