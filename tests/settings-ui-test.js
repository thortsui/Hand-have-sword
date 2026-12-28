// 2026-12-20 設定介面整理＋加載頁＋開場設定鈕左下角＋多人共用改設定＋高畫質不先載低畫質 測試
//   ① 加載頁：開頁就出現（新玩家時在選畫質面板下面、面板照樣能按）；開場按鈕浮出來後 ≤ 1.5 秒收掉；?sim 沒有加載頁
//   ② 設定三區順序：畫質效能 → 操作設定 → 自訂技能；各設定列在對的區；設定頁沒有水平溢出
//   ③ bookSpellFirst：新玩家預設開；舊存檔（bookSpellFirst:false）保留
//   ④ 多人共用：設定開關存讀（重新整理還在）；開啟後進鏡頭、森林、練習版 SHARE.on＝真；關掉時進鏡頭 SHARE.on＝假
//   ⑤ 其他模式選單沒有「多人共享模式」
//   ⑥ 開場「設定」在左下角、不跟按鈕列／標題／版本號重疊（手機直、手機橫 844×390、小手機橫 667×375、電腦）
//   ⑦ 選高畫質：網路請求沒有 _l／street_l／_toon_l 的 glb（對照：低畫質有）
//   ⑧ 頁面檢查（手機直、橫、電腦）：開場、其他模式、設定、技能表、選畫質、暫停、連線大廳——水平溢出、按鈕太小、按鈕重疊、字被切
//   console／pageerror 錯誤記錄
// 用法：node tests/settings-ui-test.js [port] [part=all|load|set|share|title|lod|audit]   截圖存 docs/experiments/settings_ui/（原尺寸，之後縮到長邊 ≤ 900）
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8991), PART = process.argv[3] || 'all', SHOT = path.join(ROOT, 'docs/experiments/settings_ui');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.gz': 'application/gzip', '.m4a': 'audio/mp4', '.mp3': 'audio/mpeg', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html');
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Content-Length': d.length, 'Cache-Control': 'no-cache' }); r.end(q.method === 'HEAD' ? undefined : d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
const VIEW = { portrait: [390, 844], landscape: [844, 390], se: [667, 375], desktop: [1280, 800] };
const URL0 = `http://127.0.0.1:${PORT}/index.html`;
const res = { ok: [], bad: [], info: [] };
const ok = (name, cond, extra) => { const s = name + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log(cond ? '✓' : '✗', s); };
const info = (name, v) => { const s = name + ' ' + JSON.stringify(v); res.info.push(s); console.log('·', s); };
// ls：預先放進 localStorage 的東西（null＝新玩家，什麼都不放）
async function ctxOf(b, kind, ls) {
  const V = VIEW[kind], mob = kind !== 'desktop';
  const ctx = await b.newContext({ viewport: { width: V[0], height: V[1] }, deviceScaleFactor: 1, permissions: ['camera'], serviceWorkers: 'block', ...(mob ? { hasTouch: true, isMobile: true, userAgent: UA } : {}) });
  if (ls) await ctx.addInitScript(o => { if (!sessionStorage.getItem('__lsDone')) { for (const [k, v] of Object.entries(o)) localStorage.setItem(k, v); sessionStorage.setItem('__lsDone', '1'); } }, ls);
  const p = await ctx.newPage(), errs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: |Failed to load resource|favicon/.test(m.text())) errs.push('console: ' + m.text().slice(0, 160)); });
  return { ctx, p, errs };
}
const jsClick = (p, sel) => p.evaluate(s => document.querySelector(s).click(), sel);   // 開場按鈕一直在漂浮（tFloat），Playwright 的 click 等不到「穩定」→ 用程式點
const OLD = { runeQPick: 'skip', runeEasyAsk: 'off', runeTutOff: '1' };   // 不是新玩家：不跳選畫質、不問簡易施法
const waitBtns = p => p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').classList.contains('early') && !document.getElementById('title').hidden, null, { timeout: 150000, polling: 200 });
const settle = p => p.waitForFunction(() => window.__ui && !window.__ui.notReady(document.getElementById('tCam')) && !window.__ui.notReady(document.getElementById('tSet')), null, { timeout: 20000, polling: 100 });
const shot = (p, name) => p.screenshot({ path: path.join(SHOT, name + '.png') });

// 通用版面檢查：水平溢出、按鈕超出畫面、按鈕太小（< 40px 高）、看得到的按鈕互相重疊、字被切（overflow hidden／ellipsis 而內容比框寬）
const audit = (p, scope) => p.evaluate(sc => {
  const vw = innerWidth, vh = innerHeight, root = sc ? document.querySelector(sc) : document.body;
  const nm = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.split(' ')[0] : '')) + (e.textContent ? ':' + e.textContent.trim().slice(0, 10) : '');
  const visEl = e => { if (e.closest('[hidden]')) return false; for (let x = e; x && x.nodeType === 1; x = x.parentElement) { const cs = getComputedStyle(x); if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity < 0.05) return false; } const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  // 在捲動容器裡、目前捲出可視範圍的元素不算重疊（它們本來就被裁掉）
  const inView = e => { const r = e.getBoundingClientRect(); if (r.bottom <= 0 || r.top >= vh) return false; for (let x = e.parentElement; x && x !== document.body; x = x.parentElement) { const cs = getComputedStyle(x); if (/(auto|scroll|hidden)/.test(cs.overflowY)) { const c = x.getBoundingClientRect(); if (r.bottom <= c.top + 1 || r.top >= c.bottom - 1) return false; } } return true; };
  const out = { hScroll: document.documentElement.scrollWidth > vw + 1, hOver: [], small: [], overlap: [], clip: [] };
  const btns = [...root.querySelectorAll('button, select, a[href]')].filter(visEl);
  for (const b of btns) { const r = b.getBoundingClientRect(); if (r.right > vw + 1 || r.left < -1) out.hOver.push(nm(b) + `@${Math.round(r.left)}..${Math.round(r.right)}`); if (inView(b) && b.tagName !== 'A' && r.height < 40) out.small.push(nm(b) + ':' + Math.round(r.height)); }
  // 看得到的部分（被捲動容器裁掉的不算）
  const clipR = e => { const r = e.getBoundingClientRect(); let L = r.left, T = r.top, R = r.right, B = r.bottom; for (let x = e.parentElement; x && x !== document.body; x = x.parentElement) { const cs = getComputedStyle(x); if (/(auto|scroll|hidden)/.test(cs.overflowY)) { const c = x.getBoundingClientRect(); T = Math.max(T, c.top); B = Math.min(B, c.bottom); L = Math.max(L, c.left); R = Math.min(R, c.right); } } return { left: L, top: T, right: R, bottom: B }; };
  const vb = btns.filter(inView);
  for (let i = 0; i < vb.length; i++) for (let j = i + 1; j < vb.length; j++) { const a = clipR(vb[i]), c = clipR(vb[j]); if (vb[i].contains(vb[j]) || vb[j].contains(vb[i])) continue;
    const w = Math.min(a.right, c.right) - Math.max(a.left, c.left), h = Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top); if (w > 3 && h > 3) out.overlap.push(nm(vb[i]) + ' × ' + nm(vb[j])); }
  for (const e of root.querySelectorAll('button, h1, h2, h3, label, b, small, p, span, div')) { if (!visEl(e) || !inView(e)) continue; const cs = getComputedStyle(e); if (!/(hidden|clip)/.test(cs.overflowX) && cs.textOverflow !== 'ellipsis') continue; if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue; if (e.scrollWidth > e.clientWidth + 2 && e.children.length < 3) out.clip.push(nm(e) + `:${e.scrollWidth}>${e.clientWidth}`); }
  for (const e of root.querySelectorAll('*')) { if (!visEl(e)) continue; const r = e.getBoundingClientRect(); if (r.width > 0 && (r.right > vw + 1 || r.left < -1) && !e.closest('canvas') && e.tagName !== 'CANVAS' && e.tagName !== 'VIDEO' && getComputedStyle(e).position !== 'fixed' && !(e.parentElement && e.parentElement.closest('*') && (() => { for (let x = e.parentElement; x && x !== document.body; x = x.parentElement) { const cs = getComputedStyle(x); if (cs.overflowX !== 'visible') { const c = x.getBoundingClientRect(); if (c.right <= vw + 1 && c.left >= -1) return true; } } return false; })())) {   // 被裁切的容器（例如技能表示範手 #skHands）裡超出的部分看不到，不算
 out.hOver.push('elem ' + nm(e) + `@${Math.round(r.left)}..${Math.round(r.right)}`); if (out.hOver.length > 12) break; } }
  return out;
}, scope || null);
const auditOk = a => !a.hScroll && !a.hOver.length && !a.small.length && !a.overlap.length && !a.clip.length;

async function partLoad(b) {
  // ① 新玩家（手機）：加載頁開頁就在；選畫質面板蓋在它上面、能按略過；略過後開場按鈕浮出來 → 加載頁收掉
  { const { ctx, p, errs } = await ctxOf(b, 'portrait', null);
    await ctx.addInitScript(() => { const t = setInterval(() => { const T = document.getElementById('title'); if (T && T.classList.contains('btns') && !window.__btnsAt) { window.__btnsAt = performance.now(); clearInterval(t); } }, 20); });
    await p.goto(URL0, { waitUntil: 'commit' });
    await p.waitForFunction(() => document.getElementById('boot'), null, { timeout: 30000, polling: 20 });
    const b0 = await p.evaluate(() => { const e = document.getElementById('boot'); return { hidden: e.hidden, out: e.classList.contains('out'), op: +getComputedStyle(e).opacity, txt: e.textContent.trim() }; });
    ok('① 開頁就有加載頁「加載中…」', !b0.hidden && !b0.out && b0.op > 0.9 && /加載中/.test(b0.txt), b0);
    await p.waitForFunction(() => window.__runeOK && !document.getElementById('qPick').hidden, null, { timeout: 120000, polling: 50 });
    const top = await p.evaluate(() => { const r = document.getElementById('qpSkip').getBoundingClientRect(); const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return { onSkip: !!(e && e.closest('#qpSkip')), boot: !document.getElementById('boot').hidden }; });
    ok('① 新玩家：選畫質面板在加載頁上面，「略過」按得到', top.onSkip, top);
    await p.evaluate(() => { const r = document.getElementById('qpSkip').getBoundingClientRect(); window.__skipXY = [r.left + r.width / 2, r.top + r.height / 2]; });
    const xy = await p.evaluate(() => window.__skipXY); await p.touchscreen.tap(xy[0], xy[1]); await p.waitForTimeout(200);
    ok('① 略過有反應', await p.evaluate(() => document.getElementById('qPick').hidden));
    await p.waitForFunction(() => document.getElementById('title').classList.contains('btns'), null, { timeout: 150000, polling: 50 });
    await p.waitForFunction(() => document.getElementById('boot').hidden, null, { timeout: 5000, polling: 50 }).catch(() => {});
    const t = await p.evaluate(() => ({ hid: document.getElementById('boot').hidden, btnsAt: Math.round(window.__btnsAt), doneAt: Math.round(window.__boot.tEnd) }));
    ok('① 開場按鈕浮出來時加載頁已經在收（收的時間 ≤ 按鈕出現後 1.5 秒）', t.hid && t.doneAt > 0 && t.doneAt - t.btnsAt <= 1500, t);
    ok('① 新玩家沒有 console 錯誤', !errs.length, errs.slice(0, 4)); await ctx.close(); }
  // 加載頁截圖（老玩家，沒有選畫質面板）：開頁 0.3 秒
  { const { ctx, p } = await ctxOf(b, 'portrait', OLD);
    await p.route(/fx3d\/.*\.js/, async r => { await new Promise(z => setTimeout(z, 2500)); await r.continue(); });   // 特效模組慢 2.5 秒（像手機第一次開），加載頁才看得到
    await p.goto(URL0, { waitUntil: 'commit' }); await p.waitForFunction(() => document.getElementById('bootBar'), null, { timeout: 30000, polling: 20 }); await p.waitForTimeout(1500);
    await shot(p, 'boot-phone'); const bv = await p.evaluate(() => ({ vis: !document.getElementById('boot').hidden, w: document.getElementById('bootBar').style.width }));
    ok('① 老玩家（特效模組慢）：1.5 秒時加載頁還在、進度條有往前', bv.vis && parseFloat(bv.w) > 6, bv);
    await waitBtns(p); await p.waitForTimeout(1200);
    ok('① 老玩家：開場好了加載頁收掉', await p.evaluate(() => document.getElementById('boot').hidden)); await ctx.close(); }
  // ?sim：沒有開場 → 沒有加載頁
  { const { ctx, p } = await ctxOf(b, 'desktop', OLD);
    await p.goto(URL0 + '?sim', { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK, null, { timeout: 120000 }); await p.waitForTimeout(1000);
    ok('① ?sim：加載頁收掉、主選單按得到', await p.evaluate(() => document.getElementById('boot').hidden && !document.getElementById('panel').hidden)); await ctx.close(); }
}

async function partSet(b) {
  for (const kind of ['portrait', 'desktop']) {
    const { ctx, p, errs } = await ctxOf(b, kind, OLD);
    await p.goto(URL0, { waitUntil: 'load' }); await waitBtns(p); await settle(p);
    ok(`③ [${kind}] 新玩家（沒存過 bookSpellFirst）預設：施法優先＝開、多人共用＝關`, await p.evaluate(() => SETTINGS.bookSpellFirst === true && SETTINGS.share === false));
    await p.click('#tSet'); await p.waitForFunction(() => !document.getElementById('skSet').hidden, null, { timeout: 5000 });
    const o = await p.evaluate(() => {
      const kids = [...document.getElementById('skSet').querySelectorAll('h2.setSec, [id]')];
      const ix = id => kids.findIndex(e => e.id === id);
      const sec = [...document.querySelectorAll('#skSet h2.setSec')].map(e => e.textContent.trim());
      const s = { perf: ix('setSecPerf'), ctl: ix('setSecCtl'), skill: ix('setSecSkill') };
      const inSec = (id, a, z) => { const i = ix(id); return i > a && (z < 0 || i < z); };
      const perfIds = ['setQual', 'setFxQual', 'setFxStyle', 'setLight', 'setShadow', 'setHandPerf'], ctlIds = ['setBookSpell', 'setEasy', 'setShare', 'setHint', 'setCamSkel', 'setCamWin', 'setShake', 'setFlash', 'setCb', 'setMusic'], skIds = ['kbList', 'gestList', 'gestSave', 'kbAll'];
      return { sec, perf: perfIds.filter(i => !inSec(i, s.perf, s.ctl)), ctl: ctlIds.filter(i => !inSec(i, s.ctl, s.skill)), sk: skIds.filter(i => !inSec(i, s.skill, -1)), chk: document.getElementById('setBookSpell').checked, sh: document.getElementById('setShare').checked,
        hs: document.getElementById('skSet').scrollWidth > document.getElementById('skSet').clientWidth + 1 };
    });
    ok(`② [${kind}] 設定分三區、順序＝畫質效能→操作設定→自訂技能`, o.sec.join('|') === '畫質效能|操作設定|自訂技能', o.sec);
    ok(`② [${kind}] 每一列都在對的區（列出放錯的）`, !o.perf.length && !o.ctl.length && !o.sk.length, { perf: o.perf, ctl: o.ctl, sk: o.sk });
    ok(`② [${kind}] 設定頁打勾狀態：施法優先打勾、多人共用沒勾；沒有水平捲動`, o.chk && !o.sh && !o.hs, o);
    await p.evaluate(() => { document.getElementById('skSet').scrollTop = 0; }); await p.waitForTimeout(300);
    await shot(p, `settings-${kind}`);
    const a = await audit(p, '#skills'); ok(`⑧ [${kind}] 設定頁版面（溢出／太小／重疊／字被切）`, auditOk(a), a);
    // 中段（操作設定）也截一張（手機）
    if (kind === 'portrait') { await p.evaluate(() => document.getElementById('setSecCtl').scrollIntoView({ block: 'start' })); await p.waitForTimeout(300); await shot(p, 'settings-portrait-ctl'); const a2 = await audit(p, '#skills'); ok('⑧ [portrait] 設定頁中段版面', auditOk(a2), a2);
      await p.evaluate(() => document.getElementById('setSecSkill').scrollIntoView({ block: 'start' })); await p.waitForTimeout(300); await shot(p, 'settings-portrait-skill'); const a3 = await audit(p, '#skills'); ok('⑧ [portrait] 設定頁下段版面', auditOk(a3), a3); }
    // ④ 多人共用開關：點 → 存進 localStorage → 重新整理還在
    if (kind === 'portrait') {
      await p.evaluate(() => document.getElementById('setShare').scrollIntoView({ block: 'center' })); await p.waitForTimeout(200);
      await p.tap('#setShare'); await p.waitForTimeout(300);
      const s1 = await p.evaluate(() => ({ mem: SETTINGS.share, ls: JSON.parse(localStorage.getItem('runeSettings') || '{}').share }));
      ok('④ 點「多人共用」→ SETTINGS.share＝真、存進 runeSettings', s1.mem === true && s1.ls === true, s1);
      await p.reload({ waitUntil: 'load' }); await waitBtns(p); await settle(p); await p.click('#tSet'); await p.waitForTimeout(400);
      const s2 = await p.evaluate(() => ({ mem: SETTINGS.share, chk: document.getElementById('setShare').checked, book: SETTINGS.bookSpellFirst }));
      ok('④ 重新整理後多人共用還是開、打勾', s2.mem && s2.chk, s2);
    }
    ok(`[${kind}] 設定段沒有 console 錯誤`, !errs.length, errs.slice(0, 4)); await ctx.close();
  }
  // ③ 舊存檔（bookSpellFirst:false）保留
  { const { ctx, p } = await ctxOf(b, 'desktop', { ...OLD, runeSettings: JSON.stringify({ bookSpellFirst: false, music: true, quality: 'low', fxQual: 'low' }) });
    await p.goto(URL0 + '?sim', { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK, null, { timeout: 120000 });
    ok('③ 舊存檔 bookSpellFirst:false → 保留關', await p.evaluate(() => SETTINGS.bookSpellFirst === false)); await ctx.close(); }
  { const { ctx, p } = await ctxOf(b, 'desktop', { ...OLD, runeSettings: JSON.stringify({ bookSpellFirst: true }) });
    await p.goto(URL0 + '?sim', { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK, null, { timeout: 120000 });
    ok('③ 舊存檔 bookSpellFirst:true → 照舊開', await p.evaluate(() => SETTINGS.bookSpellFirst === true)); await ctx.close(); }
}

// ④ 開了多人共用 → 進各模式 SHARE.on；關著 → 假
async function partShare(b) {
  const go = async (share, how) => {
    const { ctx, p, errs } = await ctxOf(b, 'desktop', { ...OLD, runeSettings: JSON.stringify({ share, quality: 'low', fxQual: 'low' }) });
    await p.goto(URL0, { waitUntil: 'load' }); await waitBtns(p); await settle(p);
    if (how === 'cam') await jsClick(p, '#tCam');
    else { await jsClick(p, '#tCoop'); await p.waitForFunction(() => !document.getElementById('panel').hidden, null, { timeout: 5000 });
      if (how === 'menu') { const v = await p.evaluate(() => { const e = document.getElementById('shareBtn'); return { exists: !!e, vis: !!e && !e.hidden && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0, txt: [...document.querySelectorAll('#panel button')].filter(x => !x.hidden && x.getBoundingClientRect().width > 0).map(x => x.textContent.trim().slice(0, 8)) }; }); await ctx.close(); return v; }
      await jsClick(p, how === 'forest' ? '#vrBtn' : '#sbBtn'); }
    await p.waitForFunction(() => !document.getElementById('phoneHud').hidden, null, { timeout: 120000, polling: 200 }).catch(() => {});   // 主程式是 module，mode／MON 拿不到 → 用「遊戲中 HUD 出現」判斷
    await p.waitForTimeout(2500);
    const s = await p.evaluate(() => ({ mode: document.getElementById('phoneHud').hidden ? 'menu' : 'phone', sh: window.__share.get(), vr: document.body.classList.contains('vr') }));
    await ctx.close(); return { on: s.sh.on, cls: s.sh.cls, mode: s.mode, vr: s.vr, nh: s.sh.nh, errs: errs.slice(0, 3) };
  };
  const m = await go(true, 'menu'); ok('⑤ 其他模式選單沒有「多人共享模式」（#shareBtn 還在、藏起來）', m.exists && !m.vis && !m.txt.some(t => /多人共享/.test(t)), m);
  for (const how of ['cam', 'forest', 'sandbox']) { const r = await go(true, how); ok(`④ 多人共用開 → 進${{ cam: '鏡頭', forest: '森林', sandbox: '練習版' }[how]}：SHARE.on＝真、body.share、沒有錯誤`, r.mode === 'phone' && r.on && r.cls && !r.errs.length, r); }
  const off = await go(false, 'cam'); ok('④ 多人共用關 → 進鏡頭：SHARE.on＝假', off.mode === 'phone' && !off.on && !off.cls, off);
}

// ⑥ 開場「設定」左下角、不重疊
async function partTitle(b) {
  for (const kind of ['portrait', 'landscape', 'se', 'desktop']) {
    const { ctx, p, errs } = await ctxOf(b, kind, OLD);
    await p.goto(URL0, { waitUntil: 'load' }); await waitBtns(p); await settle(p); await p.waitForTimeout(1200);
    const g = await p.evaluate(() => {
      const r = e => { const b = e.getBoundingClientRect(); return { l: Math.round(b.left), t: Math.round(b.top), r: Math.round(b.right), b: Math.round(b.bottom) }; };
      const set = document.getElementById('tSet'), sr = r(set), vw = innerWidth, vh = innerHeight;
      const others = [...document.querySelectorAll('#tBtns button, #title h1, #ver, #tQual')].filter(e => !e.hidden && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0);
      const hit = others.filter(e => { const o = r(e); return o.l < sr.r && o.r > sr.l && o.t < sr.b && o.b > sr.t; }).map(e => e.id || e.tagName);
      return { set: sr, vw, vh, inTBtns: !!set.closest('#tBtns'), hit, h: Math.round(set.getBoundingClientRect().height) };
    });
    ok(`⑥ [${kind}] 開場「設定」在左下角（不在按鈕列）、不跟按鈕列／標題／版本號重疊、高 ≥ 44`, !g.inTBtns && g.set.l < g.vw * 0.25 && g.set.b > g.vh - 70 && g.set.b <= g.vh && !g.hit.length && g.h >= 44, g);
    const a = await audit(p, '#title'); ok(`⑧ [${kind}] 開場版面`, auditOk(a), a);
    if (kind !== 'se') await shot(p, `title-${kind}`);
    await p.click('#tSet'); await p.waitForTimeout(400); ok(`⑥ [${kind}] 左下角設定按得開`, await p.evaluate(() => !document.getElementById('skSet').hidden));
    ok(`[${kind}] 開場段沒有 console 錯誤`, !errs.length, errs.slice(0, 4)); await ctx.close();
  }
}

// ⑦ 選高畫質：不載低畫質模型
async function partLod(b) {
  const run = async (q, kind) => {
    const { ctx, p, errs } = await ctxOf(b, kind, { ...OLD, runeSettings: JSON.stringify({ quality: q, fxQual: q === 'low' ? 'low' : 'high' }) });
    const glb = []; p.on('request', r => { const u = r.url(); if (/\.glb(\?|$)/.test(u)) glb.push(u.replace(/^.*assets\/models\//, '').replace(/\?.*$/, '')); });
    await p.goto(URL0, { waitUntil: 'load' }); await waitBtns(p);
    await p.waitForFunction(() => window.__title && window.__title.api, null, { timeout: 150000, polling: 300 }).catch(() => {});
    await p.waitForTimeout(6000);
    const lvl = await p.evaluate(() => SETTINGS.quality);
    await ctx.close(); return { lvl, glb, low: glb.filter(u => /(_l|_toon_l|street_l)\.glb$/.test(u)), errs: errs.slice(0, 3) };
  };
  const hi = await run('high', 'desktop'); info('⑦ 高畫質（電腦）載入的 glb', hi.glb);
  ok('⑦ 選高畫質（電腦）：沒有載 _l／_toon_l／street_l 的 glb，而且有載到模型', hi.lvl === 'high' && hi.glb.length > 0 && !hi.low.length, { n: hi.glb.length, low: hi.low });
  const hp = await run('high', 'portrait'); info('⑦ 高畫質（手機）載入的 glb', hp.glb);
  ok('⑦ 選高畫質（手機，KTX2 版）：沒有載低畫質 glb', hp.glb.length > 0 && !hp.low.length, { n: hp.glb.length, low: hp.low });
  const md = await run('mid', 'desktop'); ok('⑦ 選中畫質：沒有載低畫質 glb', md.glb.length > 0 && !md.low.length, { n: md.glb.length, low: md.low });
  const lo = await run('low', 'desktop'); ok('⑦ 對照：低畫質照舊載 _l／_toon_l', lo.low.length > 0, { n: lo.glb.length, low: lo.low.length });
}

// ⑧ 頁面檢查：其他模式、技能表、選畫質、暫停、連線大廳（開場、設定在上面）
async function partAudit(b) {
  for (const kind of ['portrait', 'landscape', 'desktop']) {
    const { ctx, p, errs } = await ctxOf(b, kind, OLD);
    await p.goto(URL0, { waitUntil: 'load' }); await waitBtns(p); await settle(p);
    const tag = `[${kind}]`;
    await jsClick(p, '#tCoop'); await p.waitForTimeout(500); let a = await audit(p, '#panel'); ok(`⑧ ${tag} 其他模式選單`, auditOk(a), a); await shot(p, `audit-${kind}-modes`);
    await p.evaluate(() => document.getElementById('armBtn').click()); await p.waitForTimeout(800);
    for (const t of ['one', 'help']) { await p.evaluate(tt => { const x = document.querySelector(`#skTabs [data-t=${tt}]`); if (x) x.click(); }, t); await p.waitForTimeout(500); a = await audit(p, '#skills'); ok(`⑧ ${tag} 技能表分頁 ${t}`, auditOk(a), a); await shot(p, `audit-${kind}-sk-${t}`); }
    await p.evaluate(() => document.getElementById('skClose').click()); await p.waitForTimeout(600);
    await p.evaluate(() => document.getElementById('panelBack').click()); await p.waitForTimeout(800);
    await p.evaluate(() => document.getElementById('tSet').click()); await p.waitForTimeout(500);
    await p.evaluate(() => document.getElementById('qpOpenBtn').click()); await p.waitForTimeout(800);
    a = await audit(p, '#qPick'); ok(`⑧ ${tag} 選畫質面板`, auditOk(a), a); await shot(p, `audit-${kind}-qpick`);
    await p.evaluate(() => document.getElementById('qpSkip').click()); await p.waitForTimeout(400);
    await p.evaluate(() => document.getElementById('skClose').click()); await p.waitForTimeout(800);
    await settle(p).catch(() => {});
    await p.evaluate(() => document.getElementById('tNet').click()); await p.waitForTimeout(800);
    a = await audit(p, '#coopLobby'); ok(`⑧ ${tag} 連線大廳`, auditOk(a), a); await shot(p, `audit-${kind}-lobby`);
    ok(`${tag} 頁面檢查沒有 console 錯誤`, !errs.length, errs.slice(0, 4)); await ctx.close();
    // 暫停：進鏡頭模式
    { const { ctx, p, errs } = await ctxOf(b, kind, OLD);
      await p.goto(URL0, { waitUntil: 'load' }); await waitBtns(p); await settle(p);
      await jsClick(p, '#tCam'); await p.waitForFunction(() => !document.getElementById('phoneHud').hidden && !document.getElementById('pauseBtn').hidden, null, { timeout: 120000, polling: 200 }).catch(() => {});
      await p.waitForTimeout(1500); a = await audit(p, null); ok(`⑧ ${tag} 鏡頭模式畫面`, auditOk(a), a); await shot(p, `audit-${kind}-cam`);
      await p.evaluate(() => document.getElementById('pauseBtn').click()); await p.waitForTimeout(600);
      a = await audit(p, '#pauseBox'); ok(`⑧ ${tag} 暫停`, auditOk(a), a); await shot(p, `audit-${kind}-pause`);
      ok(`${tag} 鏡頭／暫停沒有 console 錯誤`, !errs.length, errs.slice(0, 4)); await ctx.close(); }
  }
}

(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  const parts = { load: partLoad, set: partSet, share: partShare, title: partTitle, lod: partLod, audit: partAudit };
  try { for (const [k, f] of Object.entries(parts)) if (PART === 'all' || PART.split(',').includes(k)) { console.log('== ' + k); try { await f(b); } catch (e) { ok(k + ' 跑完沒有例外', false, String(e && e.stack || e).slice(0, 400)); } } }
  finally { await b.close(); srv.close(); }
  console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); if (res.bad.length) console.log('失敗：\n' + res.bad.join('\n'));
  fs.writeFileSync(path.join(SHOT, `result-${PART.replace(/,/g, '_')}.json`), JSON.stringify(res, null, 1));
  process.exit(res.bad.length ? 1 : 0);
})();
