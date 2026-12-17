// V0.3.12 介面測試：開場「練習場」（實心）＋「設定」、畫質收進設定、設定裡的手勢（衝突提醒／儲存／讀回／一鍵還原）、
//   練習場兩種模式（鏡頭模式右上角技能表可開關並記住、森林模式可切換 AR）。手機直式和桌機各跑一次，console 錯誤要是 0。
// V0.3.14：開場多了「鏡頭模式」（順序 開始遊戲｜連線模式｜鏡頭模式｜練習場｜設定），鏡頭模式從開場進、結束回開場；練習場只剩森林（＋其他模式）；設定多一排「特效畫質」
// V0.3.22：練習場按鈕刪除，開場＝開始遊戲｜其他模式｜鏡頭模式｜設定；森林模式改從 tCoop →「其他模式」選單（#panel）的 #vrBtn 進，結束回 #panel（不再是 #prPick／#prMore）
// 用法：node tests/ui-v0312-test.js [port] [phone|desktop|both]   截圖存 docs/experiments/ui_v0312/
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8971), WHICH = process.argv[3] || 'both', SHOT = path.join(ROOT, 'docs/experiments/ui_v0312');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
async function run(kind) {
  const b = await pw.chromium.launch({ args: ARGS });
  const phone = kind === 'phone';
  const ctx = await b.newContext(phone ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36' }
    : { viewport: { width: 1280, height: 800 }, permissions: ['camera'], serviceWorkers: 'block' });
  const p = await ctx.newPage(), errs = [], res = { kind, ok: [], bad: [] };
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  const ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); };
  const vis = sel => p.evaluate(s => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); return !!(e.offsetParent || getComputedStyle(e).position === 'fixed') && getComputedStyle(e).display !== 'none' && r.width > 0 && r.height > 0 && !e.closest('[hidden]'); }, sel);
  const shot = n => p.screenshot({ path: path.join(SHOT, `${kind}-${n}.png`) });
  const click = sel => p.evaluate(s => document.querySelector(s).click(), sel);
  await p.goto(`http://127.0.0.1:${PORT}/index.html`, { waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 120000 });
  // V0.3.14：新玩家會先跳「選畫質下載」畫面（#qPick）→ 先按「略過」再測原本的介面
  for (let t = 0; t < 40 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
  ok('V0.3.14 新玩家跳出選畫質畫面', !(await p.evaluate(() => document.getElementById('qPick').hidden)));
  await click('#qpSkip'); await p.waitForTimeout(300); ok('V0.3.14 略過後關掉', await p.evaluate(() => document.getElementById('qPick').hidden));
  await p.waitForTimeout(1500);
  // 1. 開場按鈕
  const tb = await p.evaluate(() => { const t = document.getElementById('tCoop'), s = document.getElementById('tSet'), cs = getComputedStyle(t); return { txt: t.textContent, sub: t.classList.contains('sub'), bg: cs.backgroundColor, setTxt: s && s.textContent, noTest: !document.getElementById('tTest'), order: [...document.getElementById('tBtns').querySelectorAll('button')].map(x => x.id) }; });
  ok('V0.3.22 其他模式按鈕文字', tb.txt === '其他模式', tb.txt); ok('其他模式是實心（沒有 sub）', !tb.sub, tb.bg); ok('V0.3.22 練習場按鈕已刪除', tb.noTest); ok('V0.3.22 開場按鈕順序', tb.order.join() === 'tStart,tCoop,tCam,tSet', tb.order);
  const fit = async () => p.evaluate(() => { const bs = [...document.querySelectorAll('#tBtns button')].map(b => b.getBoundingClientRect()); return { inView: bs.every(r => r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth), hScroll: document.documentElement.scrollWidth > innerWidth, minH: Math.round(Math.min(...bs.map(r => r.height))), overlap: bs.some((a, i) => bs.some((b, j) => j > i && a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom)) }; });
  const f0 = await fit(); ok('開場按鈕都在畫面內、沒有水平捲動、不重疊', f0.inView && !f0.hScroll && !f0.overlap && f0.minH >= 44, f0);
  if (phone) { await p.setViewportSize({ width: 844, height: 390 }); await p.waitForTimeout(500); const f1 = await fit(); ok('手機橫拿：開場按鈕都在畫面內（兩欄）', f1.inView && !f1.hScroll && !f1.overlap && f1.minH >= 44, f1); await shot('1b-title-landscape'); await p.setViewportSize({ width: 390, height: 844 }); await p.waitForTimeout(500); }
  ok('左下畫質選單收起來', !(await vis('#tQual')));
  await shot('1-title');
  // 2. 設定：畫質、特效、手勢
  await click('#tSet'); await p.waitForTimeout(500);
  ok('設定打開', await vis('#skSet')); ok('設定裡有畫質', await vis('#setQual select'));
  const fq = await p.evaluate(() => { const s = document.querySelector('#setFxQual select'); return s && { n: s.options.length, v: s.value, lbl: document.querySelector('#setQual label').textContent.trim().slice(0, 4) }; });
  ok('V0.3.14 設定裡有特效畫質（三級、預設跟建模低＝低）', await vis('#setFxQual select') && fq.n === 3 && fq.v === 'low' && fq.lbl === '建模畫質', fq); ok('設定裡有特效風格', await vis('#setFxStyle'));
  const nG = await p.evaluate(() => document.querySelectorAll('#gestList select').length); ok('手勢 9 個角色', nG === 9, nG);
  await shot('2-settings');
  await p.evaluate(() => document.getElementById('gestList').scrollIntoView()); await shot('3-gestures');
  const setSel = (r, v) => p.evaluate(([r, v]) => { const s = document.querySelector(`#gestList select[data-r="${r}"]`); s.value = v; s.dispatchEvent(new Event('change')); }, [r, v]);
  await setSel('mr', 'sword');
  const c1 = await p.evaluate(() => ({ msg: document.getElementById('gestMsg').textContent, dis: document.getElementById('gestSave').disabled }));
  ok('衝突提醒（冰訣也用火訣手勢）', /衝突/.test(c1.msg) && c1.dis, c1);
  await p.evaluate(() => document.getElementById('gestMsg').scrollIntoView()); await shot('4-gesture-conflict');
  await setSel('mr', 'thumbdown');
  const c2 = await p.evaluate(() => ({ msg: document.getElementById('gestMsg').textContent, dis: document.getElementById('gestSave').disabled }));
  ok('換成倒讚：沒衝突、有「很像」提醒', !/衝突/.test(c2.msg) && /提醒/.test(c2.msg) && !c2.dis, c2);
  await click('#gestSave'); await p.waitForTimeout(200);
  const st = await p.evaluate(() => localStorage.getItem('runeGestures')); ok('儲存到 localStorage', st === '{"mr":"thumbdown"}', st);
  await click('#skClose'); await p.waitForTimeout(800); ok('關閉設定回開場', await vis('#tBtns'));
  // 重新整理後讀回
  await p.reload({ waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns'), null, { timeout: 120000 });
  await click('#tSet'); await p.waitForTimeout(400);
  const back = await p.evaluate(() => document.querySelector('#gestList select[data-r="mr"]').value); ok('重新整理後讀回', back === 'thumbdown', back);
  await click('#gestReset'); await p.waitForTimeout(200);
  const rs = await p.evaluate(() => ({ ls: localStorage.getItem('runeGestures'), v: document.querySelector('#gestList select[data-r="mr"]').value, msg: document.getElementById('gestMsg').textContent }));
  ok('一鍵還原', rs.ls === null && rs.v === 'mr', rs);
  await click('#skClose'); await p.waitForTimeout(800);
  // 3. 其他模式 → 完整模式選單（V0.3.22：取代練習場；森林＝vrBtn、練習版＝sbBtn）
  await p.waitForFunction(() => !document.getElementById('title').classList.contains('early'), null, { timeout: 120000 }).catch(() => {}); await click('#tCoop'); await p.waitForTimeout(600);
  ok('V0.3.22 其他模式選單', await vis('#panel')); ok('練習場選單沒跳出來', !(await vis('#prPick'))); ok('選單有森林／練習版', await vis('#vrBtn') && await vis('#sbBtn'));
  await shot('5-other-pick');
  await click('#panelBack'); await p.waitForTimeout(800); ok('其他模式返回開場', await vis('#tBtns'));
  // 4. 鏡頭模式（V0.3.14：開場按鈕）
  await click('#tCam');
  await p.waitForFunction(() => !document.getElementById('phoneCtl').hidden, null, { timeout: 240000 }); await p.waitForTimeout(1500);
  ok('鏡頭模式：右上技能表顯示', await vis('#skMini')); const sk = await p.evaluate(() => { const r = document.getElementById('skMini').getBoundingClientRect(); return { right: Math.round(innerWidth - r.right), top: Math.round(r.top), txt: document.getElementById('skMini').textContent.slice(0, 40) }; });
  ok('技能表在右上角', sk.right < 40 && sk.top < 80, sk); ok('技能表開關鈕', await vis('#skMiniBtn')); ok('鏡頭模式沒有 AR 鈕', !(await vis('#arTglBtn')));
  await shot('6-cam-skill-on');
  await click('#skMiniBtn'); await p.waitForTimeout(200);
  ok('關掉技能表', !(await vis('#skMini')) && (await p.evaluate(() => localStorage.getItem('runeSkMini'))) === '0');
  await shot('7-cam-skill-off');
  await click('#endBtn'); await p.waitForTimeout(800);
  ok('V0.3.14 鏡頭模式結束回開場', await vis('#tBtns') && !(await vis('#prPick')) && !(await vis('#panel')));
  await p.waitForFunction(() => document.getElementById('title').classList.contains('btns'), null, { timeout: 30000 }).catch(() => {});
  await click('#tCam'); await p.waitForFunction(() => !document.getElementById('phoneCtl').hidden, null, { timeout: 240000 }); await p.waitForTimeout(800);
  ok('記住關閉狀態', !(await vis('#skMini')) && (await p.evaluate(() => document.getElementById('skMiniBtn').textContent)) === '右上技能表：關');
  await click('#skMiniBtn'); await p.waitForTimeout(200); ok('再打開', await vis('#skMini'));
  await click('#endBtn'); await p.waitForTimeout(800); ok('再結束也回開場', await vis('#tBtns'));
  // 5. 森林模式 ⇄ AR（V0.3.22：其他模式 → vrBtn）
  await p.waitForFunction(() => document.getElementById('title').classList.contains('btns'), null, { timeout: 30000 }).catch(() => {});
  await p.waitForFunction(() => !document.getElementById('title').classList.contains('early'), null, { timeout: 120000 }).catch(() => {}); await click('#tCoop'); await p.waitForTimeout(600);
  await click('#vrBtn');
  await p.waitForFunction(() => !document.getElementById('phoneCtl').hidden && document.body.classList.contains('vr'), null, { timeout: 300000 }); await p.waitForTimeout(2500);
  ok('森林模式：AR 鈕', await vis('#arTglBtn'), await p.evaluate(() => document.getElementById('arTglBtn').textContent)); ok('森林不顯示右上技能表', !(await vis('#skMini')));
  await shot('8-forest');
  await click('#arTglBtn');
  await p.waitForFunction(() => !document.getElementById('phoneCtl').hidden && document.body.classList.contains('arpass'), null, { timeout: 300000 }); await p.waitForTimeout(2000);
  ok('切換成 AR', (await p.evaluate(() => document.getElementById('arTglBtn').textContent)) === 'AR：開' && !(await vis('#prPick')) && !(await vis('#panel')));
  await shot('9-forest-ar');
  await click('#arTglBtn');
  await p.waitForFunction(() => !document.getElementById('phoneCtl').hidden && document.body.classList.contains('vr') && !document.body.classList.contains('arpass'), null, { timeout: 300000 }); await p.waitForTimeout(1000);
  ok('切回森林', (await p.evaluate(() => document.getElementById('arTglBtn').textContent)) === 'AR：關');
  await click('#endBtn'); await p.waitForTimeout(800);
  ok('V0.3.22 結束回其他模式選單（森林）', await vis('#panel') && await vis('#camBtn') && !(await vis('#prPick'))); ok('AR 鈕收起', !(await vis('#arTglBtn')));
  await click('#panelBack'); await p.waitForTimeout(800); ok('返回開場', await vis('#tBtns'));
  res.errors = errs; ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await b.close(); return res;
}
(async () => {
  const kinds = WHICH === 'both' ? ['phone', 'desktop'] : [WHICH]; let fail = 0;
  for (const k of kinds) { const r = await run(k).catch(e => ({ kind: k, ok: [], bad: ['例外：' + e.message.split('\n')[0]] })); fail += r.bad.length; console.log(`== ${k}：通過 ${r.ok.length}，失敗 ${r.bad.length}`); for (const x of r.bad) console.log('  失敗 ' + x); }
  console.log(fail ? 'RESULT FAIL' : 'RESULT PASS'); srv.close(); process.exit(fail ? 1 : 0);
})();
