// 電腦版（Electron）實機測試：直接開打包好的 dist/win-unpacked/RuneSword.exe（或 --dev：用 node_modules 的 electron 開 app/）
//   ① 開場：主程式跑起來（__runeOK）、RUNE_APP＝desktop、標題畫面出現、console 錯誤 0
//   ② 斷網（擋掉所有 http／https）：低畫質開得起來、手勢辨識器（MediaPipe）載得起來、模型全部從 App 裡讀（沒有 404、沒有連外）
//   ③ 鏡頭：getUserMedia 拿得到筆電鏡頭、enumerateDevices 有名稱（遊戲的「選鏡頭」清單要用）
//   ④ 斷網＋中畫質：切畫質（設定裡的下拉選單）→ 重新載入不當掉、中的模型載得到
//   ⑤ 有網路：「選畫質下載」下載「高」（從 GitHub Pages）→ 自動重新載入套用高 → 再斷網重新開：高的模型從快取讀得到
// 用法（在 app/ 底下）：node test/desktop-test.cjs [--dev] [--skip-high]
// 結果：app/test/out/desktop-test.json＋截圖（不進 git）
'use strict';
const path = require('path'), fs = require('fs');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const APP = path.join(__dirname, '..'), OUT = path.join(__dirname, 'out');
const DEV = process.argv.includes('--dev'), SKIP_HIGH = process.argv.includes('--skip-high');
fs.mkdirSync(OUT, { recursive: true });
const USERDATA = path.join(OUT, 'userdata');   // 測試用的獨立設定資料夾（不動使用者真的存檔）
fs.rmSync(USERDATA, { recursive: true, force: true });

const res = { when: new Date().toISOString(), checks: [], errors: [], notFound: [], external: [] };
let GOT = [];   // 這一段 App 實際讀了哪些 .glb（main.cjs 在 RUNE_LOG 時印 [GET]）
const ok = (name, pass, info) => { res.checks.push({ name, pass: !!pass, info }); console.log((pass ? '✔ ' : '✘ ') + name + (info !== undefined ? '　' + JSON.stringify(info) : '')); };

async function launch(query) {
  const args = [`--user-data-dir=${USERDATA}`, '--use-fake-ui-for-media-stream'];
  if (query) args.push(`--rune-query=${query}`);
  const opt = DEV ? { args: [APP, ...args] } : { executablePath: path.join(APP, 'dist/win-unpacked/RuneSword.exe'), args };
  const app = await pw._electron.launch({ ...opt, env: { ...process.env, RUNE_LOG: '1' }, timeout: 60000 });
  app.process().stdout.on('data', d => { for (const l of String(d).split('\n')) if (l.startsWith('[404]')) res.notFound.push(l.slice(6).trim()); else if (l.startsWith('[GET]')) GOT.push(l.slice(6).trim()); });
  const win = await app.firstWindow();
  win.on('console', m => { if (m.type() === 'error' && !/^INFO: Created TensorFlow Lite/.test(m.text())) res.errors.push(m.text().slice(0, 300)); });   // MediaPipe 用 console.error 印的 INFO 不算錯誤（網頁版一樣）
  win.on('pageerror', e => res.errors.push('pageerror: ' + String(e.message || e).slice(0, 300)));
  return { app, win };
}
async function offline(app, on) {   // 擋掉所有 http／https（app:// 不受影響）＝沒有網路
  await app.evaluate(({ session }, on) => {
    const s = session.defaultSession;
    if (on) s.webRequest.onBeforeRequest({ urls: ['http://*/*', 'https://*/*', 'ws://*/*', 'wss://*/*'] }, (d, cb) => { (globalThis.__ext = globalThis.__ext || []).push(d.url); cb({ cancel: true }); });
    else s.webRequest.onBeforeRequest(null);
  }, on);
}
const extList = app => app.evaluate(() => (globalThis.__ext || []).splice(0));
async function waitReady(win, ms = 90000) {
  await win.waitForFunction(() => window.__runeOK, null, { timeout: ms });
  return win.waitForFunction(() => window.__loadT && window.__loadT.create != null, null, { timeout: ms }).then(() => true, () => false);
}
const glbs = () => { const g = GOT; GOT = []; return g; };   // performance 的資源清單不含自訂網址 app:// → 改看 main 的紀錄

(async () => {
  let A = null;
  try {
    // ① ② 斷網＋低（預設）
    A = await launch('qpick=0');
    await offline(A.app, true);
    await A.win.reload();
    const det = await waitReady(A.win);
    const info = await A.win.evaluate(() => ({ app: window.RUNE_APP, info: window.RUNE_APP_INFO, ver: (document.getElementById('ver') || {}).textContent, sw: 'serviceWorker' in navigator, secure: isSecureContext, title: !document.getElementById('title').hidden, loadT: window.__loadT }));
    ok('開場：主程式載入、標題畫面出現', info.title, info.ver && info.ver.trim());
    ok('App 旗標 RUNE_APP＝desktop', info.app === 'desktop', info.info);
    ok('不用 Service Worker、安全網址（相機可用）', !info.sw && info.secure);
    ok('斷網：手勢辨識器（MediaPipe）從 App 內建檔建好', det, info.loadT);
    await A.win.waitForTimeout(8000);
    const g1 = glbs();
    ok('斷網＋低：模型從 App 讀（' + g1.length + ' 個 .glb）', g1.length > 0 && g1.every(n => n.startsWith('/assets/models/')), g1.slice(0, 4));
    await A.win.screenshot({ path: path.join(OUT, '1-title-offline-low.png') });
    // ③ 鏡頭
    const cam = await A.win.evaluate(async () => {
      try { const st = await navigator.mediaDevices.getUserMedia({ video: true }); const t = st.getVideoTracks()[0], lab = t.label, s = t.getSettings(); st.getTracks().forEach(x => x.stop());
        const list = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'videoinput').map(d => d.label);
        return { ok: true, label: lab, w: s.width, h: s.height, list };
      } catch (e) { return { ok: false, err: String(e && e.name) + ': ' + (e && e.message) }; }
    });
    ok('鏡頭：拿得到筆電鏡頭、清單有名稱', cam.ok && cam.list.length > 0 && cam.list.every(Boolean), cam);
    // ④ 切畫質：設定的下拉選單改成「中」→ 遊戲重新載入
    const before = await A.win.evaluate(() => JSON.parse(localStorage.getItem('runeSettings') || '{}').quality || 'low');
    const sel = await A.win.evaluate(() => { const s = document.querySelector('#tQual select'); if (!s) return null; return [...s.options].map(o => o.value); });
    if (sel && sel.includes('mid')) {
      const nav = A.win.waitForNavigation({ timeout: 30000 }).catch(() => null);
      await A.win.evaluate(() => { const s = document.querySelector('#tQual select'); s.value = 'mid'; s.dispatchEvent(new Event('change', { bubbles: true })); s.dispatchEvent(new Event('input', { bubbles: true })); });
      await nav;
    } else {   // 下拉選單的結構不同：直接改設定再重新載入
      await A.win.evaluate(() => { const s = JSON.parse(localStorage.getItem('runeSettings') || '{}'); s.quality = 'mid'; localStorage.setItem('runeSettings', JSON.stringify(s)); });
      await A.win.reload();
    }
    await waitReady(A.win);
    await A.win.waitForTimeout(8000);
    const q2 = await A.win.evaluate(() => JSON.parse(localStorage.getItem('runeSettings') || '{}').quality || 'low');
    const g2 = glbs();
    ok('斷網：切到「中」不當掉、中的模型從 App 讀', q2 === 'mid' && g2.length > 0 && g2.some(n => /_m\.glb/.test(n)) && g2.every(n => n.startsWith('/assets/models/')), { before, after: q2, sel, n: g2.length, sample: g2.slice(0, 3) });
    await A.win.screenshot({ path: path.join(OUT, '2-title-offline-mid.png') });
    res.external.push(...(await extList(A.app)));
    await A.app.close(); A = null;

    // ⑤ 下載高（有網路）→ 斷網再開
    if (!SKIP_HIGH) {
      A = await launch('qpick=1');
      await A.win.waitForFunction(() => window.__runeOK && !document.getElementById('qPick').hidden, null, { timeout: 90000 });
      await A.win.waitForFunction(() => document.querySelector('#qPick .qpLv button[data-lv="high"] small').textContent !== '…', null, { timeout: 60000 }).catch(() => {});
      const sizes = await A.win.evaluate(() => Object.fromEntries([...document.querySelectorAll('#qPick .qpLv button')].map(b => [b.dataset.lv, b.querySelector('small').textContent])));
      ok('選畫質畫面：低／中顯示「已下載」（App 內建）、高有大小', /已下載|目前/.test(sizes.low) && /已下載|目前/.test(sizes.mid) && /MB/.test(sizes.high), sizes);
      await A.win.click('#qPick .qpLv button[data-lv="high"]');
      const t0 = Date.now();
      const nav = A.win.waitForNavigation({ timeout: 600000 }).catch(e => e);
      await A.win.click('#qpGo');
      const nv = await nav;
      const dl = await A.win.evaluate(() => ({ q: JSON.parse(localStorage.getItem('runeSettings') || '{}').quality, msg: (document.getElementById('qpMsg') || {}).textContent })).catch(e => ({ err: String(e) }));
      ok('下載「高」（GitHub Pages）完成並套用', !(nv instanceof Error) && dl.q === 'high', { sec: Math.round((Date.now() - t0) / 1000), ...dl });
      await waitReady(A.win);
      await A.win.waitForTimeout(10000);
      const cacheN = await A.win.evaluate(async () => { const c = await caches.open('rune-lod-v1'); return (await c.keys()).length; });
      ok('高的模型存進 App 的檔案區（userData/store/rune-lod-v1）', cacheN > 0, cacheN);
      await A.app.close(); A = null;
      A = await launch('qpick=0');
      await offline(A.app, true);
      await A.win.reload();
      await waitReady(A.win);
      await A.win.waitForTimeout(12000);
      const g3 = glbs();
      const st = await A.win.evaluate(() => ({ q: JSON.parse(localStorage.getItem('runeSettings') || '{}').quality, chars: document.querySelectorAll('canvas').length }));
      ext = await extList(A.app);
      ok('斷網＋高：開得起來、高的模型從 App 檔案區讀（沒有連外）', st.q === 'high' && g3.some(n => n.startsWith('/__store/')) && !ext.some(u => /\.glb/.test(u)), { ...st, glbFetched: g3.length, fromStore: g3.filter(n => n.startsWith('/__store/')).length, blocked: ext.slice(0, 5) });
      await A.win.screenshot({ path: path.join(OUT, '3-title-offline-high.png') });
      res.external.push(...ext);
      await A.app.close(); A = null;
    }
  } catch (e) { ok('測試流程', false, String(e && e.stack || e).slice(0, 600)); }
  finally { if (A) await A.app.close().catch(() => {}); }
  ok('console 錯誤 0', res.errors.length === 0, res.errors.slice(0, 8));
  ok('沒有 404（所有檔案都在 App 裡）', res.notFound.length === 0, res.notFound.slice(0, 8));
  fs.writeFileSync(path.join(OUT, 'desktop-test.json'), JSON.stringify(res, null, 2));
  const fail = res.checks.filter(c => !c.pass).length;
  console.log(fail ? `失敗 ${fail} 項` : '全部通過');
  process.exit(fail ? 1 : 0);
})();
let ext = [];
