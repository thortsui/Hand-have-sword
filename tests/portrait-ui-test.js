// 手機直拿介面測試（2026-12-20 使用者：「手機直拿的方式，左下角移動鍵還是會跟其他的設定鍵重疊」「暫停裡面也需要有設定加回去」）
// A：三種直式尺寸（390×844、360×800、430×932，含模擬瀏海 safe-area 上 47／下 34）× 各模式（VR 森林、森林練習版、練習版叫 Boss、殭屍、劇情）
//    左下搖桿 #vrStick 跟所有看得到的按鈕／HUD 兩兩不相交、都在畫面內（扣掉 safe-area）、按得到（elementFromPoint 打到自己）。橫式 844×390 也量（不能被改壞）。
// B：暫停「｜｜」→ 暫停框有「設定」→ 打開設定面板 → 改一個設定（即時生效）→ 關掉設定回到暫停框 → 繼續。
// 用法：node tests/portrait-ui-test.js [port] [a|b|both] [模式清單,逗號分隔]   截圖存 docs/experiments/portrait_ui/
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8981), WHICH = process.argv[3] || 'both', SHOT = path.join(ROOT, 'docs/experiments/portrait_ui');
const MODES = (process.argv[4] || 'forest,sandbox,boss,golem,zombie,story').split(',');
const TAG = process.env.SHOT_TAG || 'after';
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm', '.ktx2': 'application/octet-stream', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg' };
// 模擬瀏海：?sa=1 時把 env(safe-area-inset-*) 換成 iPhone 直拿的數字（headless Chromium 沒有 safe-area）
const SA = { top: 47, bottom: 34, left: 0, right: 0 }, SAL = { top: 0, bottom: 21, left: 47, right: 47 };
const srv = http.createServer((q, r) => {
  const [u, qs] = q.url.split('?'); let f = path.join(ROOT, decodeURIComponent(u)); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html');
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; }
    const ext = path.extname(f), ref = q.headers.referer || '';
    const q2 = '&' + (qs || '') + '&' + (ref.split('?')[1] || ''), sa = /&sa=1(&|$)/.test(q2) ? SA : /&sa=L(&|$)/.test(q2) ? SAL : null;
    if (sa && (ext === '.html' || ext === '.js')) d = Buffer.from(d.toString('utf8').replace(/env\(safe-area-inset-(top|bottom|left|right)\)/g, (_, k) => sa[k] + 'px'));
    r.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' }); r.end(d); });
}).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required'];
const UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1';
const phone = (w, h) => ({ viewport: { width: w, height: h }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: UA });

async function open(b, w, h, qs) {
  const ctx = await b.newContext(phone(w, h)), p = await ctx.newPage(), errs = [];
  await ctx.addInitScript(() => { if (!localStorage.getItem('runeSettings')) localStorage.setItem('runeSettings', JSON.stringify({ early: true })); localStorage.setItem('runeEasyAsked', '1'); });
  p.on('pageerror', e => errs.push('pageerror: ' + e.message));
  await p.goto(`http://127.0.0.1:${PORT}/index.html${qs}`, { waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 180000 });
  for (let t = 0; t < 40 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
  if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await p.evaluate(() => document.getElementById('qpSkip').click()); await p.waitForTimeout(300); }
  await p.waitForTimeout(800);
  return { ctx, p, errs };
}
const BTN = { forest: 'vrBtn', sandbox: 'sbBtn', boss: 'sbBtn', golem: 'bossBtn', zombie: 'zbBtn', story: 'storyBtn' };   // boss＝練習版的 Boss 怪；golem＝2026-12-20 Boss 模式「魔紋石巨人」
async function enter(p, m) {
  await p.evaluate(() => document.getElementById('tCoop').click()); await p.waitForTimeout(1200);
  if (m === 'zombie') await p.waitForFunction(() => window.__ea && window.__ea.st.zbBtn === 'ok', null, { timeout: 60000 }).catch(() => {});
  await p.evaluate(id => document.getElementById(id).click(), BTN[m]);
  await p.waitForFunction(() => document.getElementById('panel').hidden && !document.getElementById('phoneCtl').hidden, null, { timeout: 180000 });
  await p.waitForFunction(() => { const w = document.getElementById('warmBox'); return !w || w.hidden; }, null, { timeout: 240000 }).catch(() => {});
  // 第一次進模式可能問簡易施法 → 關掉
  await p.evaluate(() => { const e = document.getElementById('easyAsk'); if (e && !e.hidden) { const b = e.querySelector('button'); if (b) b.click(); } });
  if (m === 'boss') {   // 練習版：開怪物選單、點最後一隻（Boss）
    await p.evaluate(() => { const o = document.getElementById('sbMon') || document.querySelector('#sbBar button'); if (o) o.click(); });
    await p.waitForTimeout(600);
    await p.evaluate(() => { const bs = [...document.querySelectorAll('#sbList button')]; const b = bs.find(x => /boss|魔王|王/i.test(x.textContent)) || bs[bs.length - 1]; if (b) b.click(); });
  }
  await p.waitForTimeout(2500);
}
// 量：搖桿跟其他看得到的元素
const probe = (p, sa) => p.evaluate(sa => {
  const st = document.getElementById('vrStick'), vis = e => { if (!e || e.closest('[hidden]')) return false; const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity < 0.05) return false; const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1; };
  const R0 = e => { const r = e.getBoundingClientRect(); return { l: Math.round(r.left), t: Math.round(r.top), r: Math.round(r.right), b: Math.round(r.bottom) }; };
  const R = e => { const a = R0(e), sc = e.parentElement && e.parentElement.closest('#sbList, #kbList'); if (!sc) return a; const c = R0(sc); return { l: Math.max(a.l, c.l), t: Math.max(a.t, c.t), r: Math.min(a.r, c.r), b: Math.min(a.b, c.b) }; };   // 可捲動清單裡的按鈕：只算露出來的部分
  const hit = (a, b) => a.l < b.r - 0.5 && a.r > b.l + 0.5 && a.t < b.b - 0.5 && a.b > b.t + 0.5;
  const name = x => x.id || (x.tagName + ':' + (x.textContent || '').trim().slice(0, 8));
  const sel = 'button, select, input, #vrStick, #sbList, #bossBar, #phoneHud, #monHud, #skMini, #tut, #ver, #stTimer, #newbie, #fpsHud, #toast, #stSay';
  const all = [...document.querySelectorAll(sel)].filter(vis).filter(x => { const r = R(x); return r.r - r.l > 1 && r.b - r.t > 1; }).filter(x => !x.closest('#panel, #title, #setBox, #settings, #pauseBox') || x.id === 'vrStick');
  const ctl = all.filter(x => x.matches('button, select, input, #vrStick'));
  const out = { vw: innerWidth, vh: innerHeight, stick: null, items: all.map(x => ({ n: name(x), ...R(x) })), over: [], off: [], blocked: [], dlg: [] };
  const say = document.getElementById('stSay'), sayOn = vis(say);   // 劇情對話框（點一下才往下）＝暫時蓋住整個下方的全寬對話框，跟它重疊另外記（dlg），不算在按鈕互相重疊
  if (vis(st)) out.stick = R(st);
  // 兩兩：搖桿 vs 全部；按鈕 vs 按鈕
  for (let i = 0; i < all.length; i++) for (let j = i + 1; j < all.length; j++) {
    const a = all[i], b = all[j]; if (a.contains(b) || b.contains(a)) continue;
    const isSt = a === st || b === st, bothCtl = ctl.includes(a) && ctl.includes(b);
    if (!isSt && !bothCtl) continue;
    if (hit(R(a), R(b))) ((a === say || b === say || say && (say.contains(a) || say.contains(b))) ? out.dlg : out.over).push(name(a) + '×' + name(b));
  }
  // 2026-12-21：Boss 血條（#bossBar，上面寫「魔紋石巨人」）跟 HUD 文字（#phoneHud＝「左手／右手：未偵測」那行、#monHud 等）不能重疊——以前只量按鈕／搖桿，量不到這種
  const bb = document.getElementById('bossBar'); out.boss = vis(bb) ? R(bb) : null; out.hudOver = [];
  if (out.boss) for (const id of ['phoneHud', 'monHud', 'skMini', 'tut', 'newbie', 'stTimer', 'monBanner']) { const e = document.getElementById(id); if (vis(e) && hit(out.boss, R(e))) out.hudOver.push('bossBar×' + id + JSON.stringify({ boss: out.boss, [id]: R(e) })); }
  for (const x of ctl) { const r = R(x); if (r.l < sa.left - 0.5 || r.t < sa.top - 0.5 || r.r > innerWidth - sa.right + 0.5 || r.b > innerHeight - sa.bottom + 0.5) out.off.push(name(x) + JSON.stringify(r));
    const cx = (r.l + r.r) / 2, cy = (r.t + r.b) / 2, e = document.elementFromPoint(Math.min(innerWidth - 1, Math.max(0, cx)), Math.min(innerHeight - 1, Math.max(0, cy)));
    if (e && e !== x && !x.contains(e) && !e.contains(x) && getComputedStyle(x).pointerEvents !== 'none') (sayOn && say.contains(e) ? out.dlg : out.blocked).push(name(x) + '←' + name(e)); }
  return out;
}, sa);

async function runA(b) {
  const res = { ok: [], bad: [], info: [] }, ok = (n, c, x) => (c ? res.ok : res.bad).push(n + (x !== undefined ? ' ' + JSON.stringify(x) : ''));
  const SIZES = [[390, 844, '?sa=1', SA], [360, 800, '', { top: 0, bottom: 0, left: 0, right: 0 }], [430, 932, '?sa=1', SA], [844, 390, '?sa=L', SAL]];
  for (const m of MODES) for (const [w, h, qs, sa] of SIZES) {
    const tag = `${m} ${w}x${h}${qs ? ' 瀏海' : ''}`;
    let o; try {
      o = await open(b, w, h, qs); await enter(o.p, m);
      const s = await probe(o.p, sa);
      res.info.push(`${tag} 搖桿=${JSON.stringify(s.stick)} 元素=${s.items.map(x => `${x.n}[${x.l},${x.t},${x.r},${x.b}]`).join(' ')}`);
      ok(`${tag}：搖桿看得到`, !!s.stick);
      ok(`${tag}：不重疊`, s.over.length === 0, s.over);
      if (s.boss) ok(`${tag}：Boss 血條不蓋住 HUD 文字（左手／右手那行等）`, s.hudOver.length === 0, s.hudOver);
      ok(`${tag}：都在畫面內（扣 safe-area）`, s.off.length === 0, s.off);
      ok(`${tag}：按得到（中心點打到自己）`, s.blocked.length === 0, s.blocked);
      await o.p.screenshot({ path: path.join(SHOT, `${TAG}-${m}-${w}x${h}.png`) });
      if (s.dlg.length) res.info.push(`${tag} 劇情對話框蓋住：${s.dlg.join(' ')}`);
      ok(`${tag}：沒有頁面錯誤`, o.errs.length === 0, o.errs.slice(0, 2));
    } catch (e) { ok(`${tag}：例外`, false, String(e).slice(0, 240)); }
    if (o) await o.ctx.close();
  }
  return res;
}
async function runB(b) {
  const res = { ok: [], bad: [], info: [] }, ok = (n, c, x) => (c ? res.ok : res.bad).push(n + (x !== undefined ? ' ' + JSON.stringify(x) : ''));
  let o; try {
    o = await open(b, 390, 844, '?sa=1'); const p = o.p; await enter(p, 'forest');
    await p.locator('#pauseBtn').tap(); await p.waitForTimeout(500);
    let g = await p.evaluate(() => window.__pause.get()); ok('按｜｜：暫停', g.on && g.box, g);
    const has = await p.evaluate(() => { const e = document.getElementById('pauseSet'); return !!e && !e.closest('[hidden]'); }); ok('暫停框有「設定」', has);
    await p.screenshot({ path: path.join(SHOT, `${TAG}-pause-box.png`) });
    if (has) {
      await p.locator('#pauseSet').tap(); await p.waitForTimeout(700);
      const st = await p.evaluate(() => ({ set: !document.getElementById('skills').hidden && !document.getElementById('skSet').hidden, pz: !document.getElementById('pauseBox').hidden, paused: window.__pause.get().on, pzBtn: !document.getElementById('pauseBtn').hidden, block: window.__uiBlock.n }));
      ok('按設定：設定面板（設定分頁）打開、遊戲仍暫停、｜｜藏起來', st.set && st.paused && !st.pzBtn, st);
      const cover = await p.evaluate(() => { const r = document.getElementById('skClose').getBoundingClientRect(), out = []; for (const id of ['newbie', 'toast', 'monHud', 'phoneHud', 'vrStick', 'fpsHud']) { const e = document.getElementById(id); if (!e || e.hidden || getComputedStyle(e).display === 'none') continue; if ((+getComputedStyle(e).zIndex || 0) > 6) out.push(id); } return out; });
      ok('設定面板上面沒有遊戲 HUD 浮在上面（新手教學框等）', cover.length === 0, cover);
      await p.screenshot({ path: path.join(SHOT, `${TAG}-pause-settings.png`) });
      // 即時生效：點「畫面震動」→ SETTINGS.shake 馬上變、存進 localStorage
      const b0 = await p.evaluate(() => SETTINGS.shake);
      await p.locator('#setShake').scrollIntoViewIfNeeded(); await p.locator('#setShake').tap(); await p.waitForTimeout(300);
      const b1 = await p.evaluate(() => ({ v: SETTINGS.shake, ls: JSON.parse(localStorage.getItem('runeSettings') || '{}').shake }));
      ok('設定改動即時生效（畫面震動切換、已存）', b1.v === !b0 && b1.ls === !b0, { b0, b1 });
      await p.locator('#setShake').tap(); await p.waitForTimeout(200);   // 改回來
      // 關掉設定 → 回到暫停框（真的點，走 uiGuard）
      const n0 = await p.evaluate(() => window.__uiBlock.n);
      await p.locator('#skClose').scrollIntoViewIfNeeded(); await p.locator('#skClose').tap(); await p.waitForTimeout(600);
      const back = await p.evaluate(() => ({ set: !document.getElementById('skills').hidden, pz: !document.getElementById('pauseBox').hidden, paused: window.__pause.get().on, title: !document.getElementById('title').hidden, panel: !document.getElementById('panel').hidden, pzBtn: !document.getElementById('pauseBtn').hidden, mode: window.__pause.get().mode, block: window.__uiBlock.n }));
      ok('關設定：回到暫停框、仍暫停、｜｜回來、沒跑回開場／選單', !back.set && back.pz && back.paused && !back.title && !back.panel && back.pzBtn && back.mode === 'phone', back);
      ok('過程沒有被 UI 閘門擋', back.block === n0 && st.block === n0, { n0, st: st.block, back: back.block });
      // 再進一次設定、改用｜｜以外的路：Esc 關（電腦鍵盤）也回暫停框
      await p.locator('#pauseSet').tap(); await p.waitForTimeout(500); await p.keyboard.press('Escape'); await p.waitForTimeout(400);
      const esc = await p.evaluate(() => ({ set: !document.getElementById('skills').hidden, pz: !document.getElementById('pauseBox').hidden, paused: window.__pause.get().on, mode: window.__pause.get().mode }));
      ok('Esc 關設定：也回到暫停框', !esc.set && esc.pz && esc.paused && esc.mode === 'phone', esc);
      await p.locator('#pauseGo').tap(); await p.waitForTimeout(500);
      g = await p.evaluate(() => window.__pause.get()); ok('按繼續：恢復', !g.on && !g.box, g);
      // 沒暫停時從技能表開設定、關掉：不會冒出暫停框（舊路不受影響）
      await p.evaluate(() => document.getElementById('skBtn2').click()); await p.waitForTimeout(400); await p.locator('#skClose').tap(); await p.waitForTimeout(400);
      g = await p.evaluate(() => window.__pause.get()); ok('遊戲中技能表開關：不會變成暫停', !g.on && !g.box, g);
    }
    ok('沒有頁面錯誤', o.errs.length === 0, o.errs.slice(0, 2));
  } catch (e) { ok('例外', false, String(e).slice(0, 300)); }
  if (o) await o.ctx.close();
  return res;
}
(async () => {
  const b = await pw.chromium.launch({ args: ARGS }); let bad = 0;
  for (const [k, f] of [['a', runA], ['b', runB]]) { if (WHICH !== 'both' && WHICH !== k) continue; const r = await f(b); bad += r.bad.length;
    console.log(`== ${k.toUpperCase()}：通過 ${r.ok.length}、失敗 ${r.bad.length}`); r.info.forEach(x => console.log('  i', x)); r.ok.forEach(x => console.log('  ✓', x)); r.bad.forEach(x => console.log('  ✗', x)); }
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
