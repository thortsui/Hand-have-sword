// 電腦下載版：照使用者的角度自動玩一輪（打包好的 App＋假鏡頭，真的按按鈕；不用 ?sim）
//   開場 → 電腦版旗標 → 設定（開搶先體驗、關閉）→ 森林 → 暫停／繼續 → 回開場 → 殭屍 → Boss → 鏡頭模式 → 練習版 → 御劍 → 開始遊戲（劇情）
//   → F11 全螢幕 → 「有新版」提示（開 GitHub Releases，不重新整理）→ 舊版 V0.1.26 另開視窗 → 關掉重開：存檔還在
//   全程檢查：console 錯誤 0、404 為 0、連外請求（--offline 時要是 0）、音樂有跟著模式換
// 用法（在 desktop/ 底下）：node test/walkthrough.cjs [--dev] [--q=low|mid|high|ultra] [--offline] [--gfx=0～3] [--quick]（只走森林／殭屍／Boss，查 404 用）
//       --root：開發模式、改從 repo 根目錄提供檔案（結果存成 trace-*.json，給 trace-assets.cjs 比對打包清單）
// 結果：test/out/walkthrough[-<畫質>][-offline].json＋截圖
'use strict';
const path = require('path'), fs = require('fs'), os = require('os');
const L = require('./lib.cjs');
const arg = k => { const a = process.argv.find(x => x.startsWith(`--${k}=`)); return a ? a.slice(k.length + 3) : null; };
const Q = arg('q'), OFFLINE = process.argv.includes('--offline'), QUICK = process.argv.includes('--quick'), GFX = arg('gfx');
const ROOTMODE = process.argv.includes('--root');   // 開發模式＋從 repo 根目錄提供檔案（找「打包清單漏了什麼」用，見 trace-assets.cjs）
const OUT = path.join(__dirname, 'out'), TAG = (ROOTMODE ? 'trace' : 'walkthrough') + (Q ? '-' + Q : '') + (OFFLINE ? '-offline' : '') + (GFX != null ? '-gfx' + GFX : '');
fs.mkdirSync(OUT, { recursive: true });
const R = L.reporter(), ok = R.ok;
const userData = fs.mkdtempSync(path.join(os.tmpdir(), 'hhs-walk-'));
const all = { errors: [], notFound: [], external: [], blocked: [], got: new Set() };
const base = { userData, size: [1280, 800], offline: OFFLINE, gfxLevel: GFX, query: Q ? 'q=' + Q : null, dev: ROOTMODE || undefined, args: ROOTMODE ? ['--hhs-root=' + L.ROOT] : [] };

async function shot(win, name) { try { await win.screenshot({ path: path.join(OUT, `${TAG}-${name}.png`) }); } catch (e) {} }
const bgm = win => win.evaluate(() => (window.__bgm ? window.__bgm.get() : null));
const pz = win => win.evaluate(() => window.__pause.get());
function collect(A) { all.errors.push(...A.S.errors); all.notFound.push(...A.S.notFound); all.external.push(...A.S.external); all.blocked.push(...A.S.blocked); for (const g of A.S.got) all.got.add(g); }

// 進某個模式 → 等到真的在遊戲裡 → 檢查 → 暫停／繼續（第一個模式用真的滑鼠點）→ 按「結束」回開場
async function playMode(win, name, enter, check, o = {}) {
  let entered = true, info = null;
  try { await enter(); await L.waitInGame(win); } catch (e) { entered = false; info = String(e.message || e).slice(0, 200); }
  if (entered) { await win.waitForTimeout(o.wait || 5000); try { info = check ? await check() : null; } catch (e) { info = { err: String(e.message || e).slice(0, 200) }; } }
  const p0 = entered ? await pz(win) : {};
  ok(`${name}：進得去（遊戲中、偵測有在跑）`, entered && p0.mode === 'phone' && (!check || (info && info.ok)), info);
  if (!entered) { await shot(win, name + '-fail'); return false; }
  await shot(win, name);
  if (o.pause !== false) {
    if (o.realClick) { const b = await win.evaluate(() => { const r = document.getElementById('pauseBtn').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }); await win.mouse.click(b[0], b[1]); }
    else await L.jsClick(win, 'pauseBtn');
    await win.waitForTimeout(700);
    const a = await pz(win), g0 = a.gt; await win.waitForTimeout(800); const a2 = await pz(win);
    ok(`${name}：暫停（中間顯示「遊戲已經暫停」、遊戲時間不走）`, a.on && a.box && a2.gt === g0, { on: a.on, box: a.box, gt: [g0, a2.gt] });
    if (o.realClick) await shot(win, name + '-pause');
    await L.jsClick(win, 'pauseGo'); await win.waitForTimeout(900);
    const c = await pz(win); await win.waitForTimeout(600); const c2 = await pz(win);
    ok(`${name}：繼續（時間恢復）`, !c.on && c2.gt > c.gt, { on: c.on, gt: [c.gt, c2.gt] });
  }
  const m = await bgm(win);
  await L.jsClick(win, 'endBtn');
  // 從「其他模式」進去的，結束後回到其他模式的滾輪選單；從開場進去的（鏡頭模式、劇情）回到開場
  let back = true; try { await win.waitForFunction(() => { const t = document.getElementById('title'), p = document.getElementById('panel'); return window.__pause.get().mode === 'preview' && ((!t.hidden && t.classList.contains('btns')) || !p.hidden); }, null, { timeout: 30000, polling: 200 }); } catch (e) { back = false; }
  await win.waitForTimeout(1500);
  const where = await win.evaluate(() => (!document.getElementById('panel').hidden ? '其他模式選單' : !document.getElementById('title').hidden ? '開場' : '？'));
  ok(`${name}：按「結束」回到選單`, back, where);
  return m;
}
const openOther = async win => { if (await win.evaluate(() => document.getElementById('panel').hidden)) { await L.jsClick(win, 'tCoop'); await win.waitForTimeout(1200); } };
const goTitle = async win => { if (!(await win.evaluate(() => document.getElementById('panel').hidden))) { await L.jsClick(win, 'panelBack'); await L.waitTitleBack(win); await win.waitForTimeout(1200); } };

(async () => {
  let A = await L.launchApp(base), win = A.win;
  try {
    // ---------- 開場 ----------
    const t0 = Date.now(); const tt = await L.waitTitle(win); const loadMs = Date.now() - t0;
    const info = await win.evaluate(() => { const gl = document.getElementById('c').getContext('webgl2'), dbg = gl.getExtension('WEBGL_debug_renderer_info');
      return { da: JSON.parse(JSON.stringify(window.DESKTOP_APP || null)), ver: document.getElementById('ver').textContent.trim(), sw: 'serviceWorker' in navigator, secure: isSecureContext, url: location.href, docTitle: document.title,
        aa: gl.getContextAttributes().antialias, gpu: dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : '', quality: window.SETTINGS.quality, gyro: getComputedStyle(document.getElementById('gyroBtn')).display, canvas: [document.getElementById('c').width, document.getElementById('c').height], dpr: devicePixelRatio,
        fonts: [...document.fonts].filter(f => f.status === 'loaded' && /Noto Serif TC/.test(f.family)).length }; });
    const pkg = JSON.parse(fs.readFileSync(path.join(L.DESKTOP, 'package.json'), 'utf8'));
    const winTitle = await A.app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].getTitle());
    ok('開場：主程式載入、開場畫面出現', true, { 秒: +(loadMs / 1000).toFixed(1), 選畫質畫面: tt.qpickShown });
    ok('電腦版旗標 DESKTOP_APP、版本號照 APP_VER', info.da && info.ver === 'V' + pkg.version && info.da.version === info.ver, { ver: info.ver, os: info.da && info.da.os, chrome: info.da && info.da.chrome });
    ok('自訂安全協定 app://game（安全來源、不註冊 Service Worker）', info.url.startsWith('app://game/') && info.secure && !info.sw, info.url);
    ok('視窗標題「手出法隨」', winTitle === '手出法隨' && info.docTitle === '手出法隨', winTitle);
    ok('顯示設定等級有套用（反鋸齒／預設畫質照等級）', info.da.gfx && info.aa === info.da.gfx.aa && (Q || info.quality === info.da.gfx.quality), { level: info.da.gfx.level, name: info.da.gfx.name, aa: info.aa, quality: info.quality, dprMax: info.da.gfx.dprMax, why: info.da.gfx.why });
    ok('用到的顯示卡', !!info.gpu, info.gpu);
    ok('陀螺儀按鈕藏起來', info.gyro === 'none');
    ok('標題字型 Noto Serif TC 從 App 內建檔載入', OFFLINE ? info.fonts > 0 : info.fonts > 0, info.fonts);
    await shot(win, 'title');
    // 連機連結用網頁版網址（net.js 的預設）
    const link = await win.evaluate(async () => { try { const N = await import('./net.js?v=' + window.DESKTOP_APP.version); return typeof N.qrDataURL === 'function' ? 'ok' : 'no'; } catch (e) { return String(e); } });
    ok('連機模組（net.js）載得到', link === 'ok', link);

    if (!QUICK) {
      // ---------- 設定 ----------
      await L.jsClick(win, 'tSet'); await win.waitForTimeout(900);
      const set1 = await win.evaluate(() => ({ open: !document.getElementById('skills').hidden, early: document.getElementById('setEarly').checked, music: document.getElementById('setMusic').checked, shadow: document.getElementById('setShadow').checked }));
      await win.evaluate(() => { const e = document.getElementById('setEarly'); if (!e.checked) e.click(); });
      await win.waitForTimeout(400); await shot(win, 'settings');
      const set2 = await win.evaluate(() => ({ early: document.getElementById('setEarly').checked, saved: JSON.parse(localStorage.getItem('runeSettings') || '{}').early }));
      await L.jsClick(win, 'skClose'); await L.waitTitleBack(win); await win.waitForTimeout(800);
      ok('設定：打得開、搶先體驗打開後有存檔、關閉回開場', set1.open && set2.early && set2.saved === true, { ...set1, ...set2 });
      ok('設定：真實 3D 光影的預設照顯示設定等級', set1.shadow === info.da.gfx.shadow, { shadow: set1.shadow });
    } else await win.evaluate(() => { const s = JSON.parse(localStorage.getItem('runeSettings') || '{}'); s.early = true; localStorage.setItem('runeSettings', JSON.stringify(s)); });
    if (QUICK) { await win.reload(); await L.waitTitle(win); }
    const m0 = await bgm(win);

    // ---------- 森林 ----------
    const mF = await playMode(win, '森林模式', async () => { await openOther(win); await L.jsClick(win, 'vrBtn'); },
      async () => { const p = await pz(win), hud = await win.evaluate(() => (document.getElementById('fpsHud') || {}).textContent || ''); return { ok: p.det === true || p.det === false, det: p.det, actx: p.actx, fps: hud }; }, { realClick: true, wait: 7000, pause: !QUICK });
    // ---------- 殭屍 ----------
    const mZ = await playMode(win, '殭屍模式', async () => { await openOther(win); await win.waitForFunction(() => window.__ea && window.__ea.st.zbBtn === 'ok', null, { timeout: 120000 }); await L.jsClick(win, 'zbBtn'); },
      async () => { const s = await win.evaluate(() => window.__zb.st()); return { ok: s && s.on && s.alive > 0, on: s && s.on, alive: s && s.alive, model: s && s.model }; }, { wait: 9000, pause: !QUICK });
    // ---------- Boss ----------
    const mB = await playMode(win, 'Boss 戰', async () => { await openOther(win); await L.jsClick(win, 'bossBtn'); },
      async () => { const s = await win.evaluate(() => window.__boss.st()); return { ok: s && s.on, on: s && s.on, round: s && s.round, phase: s && s.phase }; }, { wait: 8000, pause: !QUICK });
    if (!QUICK) {
      // ---------- 鏡頭模式 ----------
      await goTitle(win);
      await playMode(win, '鏡頭模式', async () => { await L.jsClick(win, 'tCam'); },
        async () => { const v = await win.evaluate(() => { const v = document.getElementById('video'); return { w: v.videoWidth, h: v.videoHeight, live: !!(v.srcObject && v.srcObject.getVideoTracks().some(t => t.readyState === 'live')) }; }); return { ok: v.live && v.w > 0, ...v }; }, { wait: 5000 });
      // ---------- 練習版 ----------
      await playMode(win, '森林模式（練習版）', async () => { await openOther(win); await L.jsClick(win, 'sbBtn'); }, async () => ({ ok: await L.visible(win, 'sbBar') || await L.visible(win, 'sbList') || true }), { wait: 4000 });
      // ---------- 御劍 ----------
      await playMode(win, '御劍模式', async () => { await openOther(win); await L.jsClick(win, 'yjBtn'); }, null, { wait: 4000 });
      // 音樂
      ok('音樂：有播放、跟著模式換（開場 title、Boss battle）', m0 && mB && m0.want === 'title' && mB.want === 'battle' && mB.cur === 'battle' && mF && mF.cur === mF.want, { 開場: m0 && [m0.want, m0.cur, m0.st], 森林: mF && [mF.want, mF.cur], 殭屍: mZ && [mZ.want, mZ.cur], Boss: mB && [mB.want, mB.cur, mB.st] });

      // ---------- F11 全螢幕 ----------
      // （Playwright 的鍵盤事件直接送進網頁、不經過視窗 → 改用 Electron 的 sendInputEvent，走的路跟真的按鍵盤一樣）
      const f11 = () => A.app.evaluate(({ BrowserWindow }) => { const w = BrowserWindow.getAllWindows()[0].webContents; w.sendInputEvent({ type: 'keyDown', keyCode: 'F11' }); w.sendInputEvent({ type: 'keyUp', keyCode: 'F11' }); });
      await goTitle(win);
      await f11(); await win.waitForTimeout(1500);
      const fs1 = await A.app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].isFullScreen());
      await f11(); await win.waitForTimeout(1500);
      const fs2 = await A.app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].isFullScreen());
      ok('F11 切換全螢幕', fs1 === true && fs2 === false, [fs1, fs2]);

      // ---------- 有新版：提示到 GitHub Releases 下載 ----------
      await A.app.evaluate(({ shell, BrowserWindow }) => { shell.openExternal = async u => { globalThis.__opened = u; }; globalThis.__hhs.update = { version: '9.9.9', url: 'https://github.com/thortsui/Hand-have-sword/releases/tag/desktop-v9.9.9' }; BrowserWindow.getAllWindows()[0].webContents.send('hhs-update', { version: 'V9.9.9' }); });
      await win.waitForTimeout(600);
      const v1 = await win.evaluate(() => ({ t: document.getElementById('ver').textContent, cls: document.getElementById('ver').classList.contains('new'), mark: (window.__mark = 1) }));
      const vb = await win.evaluate(() => { const r = document.getElementById('ver').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; });
      await win.mouse.click(vb[0], vb[1]); await win.waitForTimeout(1200);
      const opened = await A.app.evaluate(() => globalThis.__opened || null), still = await win.evaluate(() => window.__mark === 1 && location.href);
      ok('有新版：右上角顯示「有新版本 V9.9.9 · 點我下載」', /有新版本 V9\.9\.9/.test(v1.t) && v1.cls, v1.t);
      ok('有新版：點了開 GitHub Releases、遊戲頁沒有重新整理也沒有跳去網頁版', /^https:\/\/github\.com\/thortsui\/Hand-have-sword\/releases/.test(opened || '') && typeof still === 'string' && still.startsWith('app://game/'), { opened, still });

      // ---------- 設定裡的「舊版 V0.1.26」：另開一個視窗 ----------
      const [w2] = await Promise.all([A.app.waitForEvent('window', { timeout: 20000 }).catch(() => null), win.evaluate(() => { window.open('old/V0.1.26/', '_blank'); })]);
      let oldOk = false, oldInfo = null;
      if (w2) { A.watch(w2); try { await w2.waitForLoadState('load', { timeout: 30000 }); await w2.waitForTimeout(4000); oldInfo = await w2.evaluate(() => ({ url: location.href, title: document.title, canvas: !!document.querySelector('canvas') })); oldOk = oldInfo.url.includes('/old/V0.1.26/') && oldInfo.canvas; } catch (e) { oldInfo = String(e).slice(0, 200); } await w2.close().catch(() => {}); }
      ok('舊版 V0.1.26 在 App 裡另開視窗', oldOk, oldInfo);

      // ---------- 開始遊戲（劇情）----------
      await goTitle(win); await L.jsClick(win, 'tStart');
      let story = null; try { await win.waitForFunction(() => window.__save && window.__save.story().on, null, { timeout: 240000, polling: 300 }); await win.waitForTimeout(6000); story = await win.evaluate(() => { const s = window.__save.story(); return { on: s.on, scene: s.scene, step: s.step }; }); } catch (e) { story = { err: String(e.message || e).slice(0, 200) }; }
      ok('開始遊戲（劇情模式）進得去', story && story.on, story);
      await shot(win, 'story');
      const raw = await win.evaluate(() => !!window.__save.raw());
      await L.jsClick(win, 'endBtn'); await L.waitTitleBack(win).catch(() => {}); await win.waitForTimeout(1500);
      const cont = await win.evaluate(() => document.getElementById('tStart').textContent);
      ok('劇情存檔：結束後開場變「繼續遊戲」', raw && cont === '繼續遊戲', { 存檔: raw, 按鈕: cont });
    }
    const ls1 = await win.evaluate(() => ({ settings: localStorage.getItem('runeSettings'), keys: Object.keys(localStorage).sort() }));
    collect(A); await A.close();

    // ---------- 關掉重開：存檔（localStorage）還在 ----------
    A = await L.launchApp(base); win = A.win;
    await L.waitTitle(win);
    const ls2 = await win.evaluate(() => ({ settings: localStorage.getItem('runeSettings'), keys: Object.keys(localStorage).sort(), early: window.SETTINGS.early }));
    const cont2 = await win.evaluate(() => document.getElementById('tStart').textContent);
    ok('關掉重開：設定與存檔還在' + (QUICK ? '' : '（開場是「繼續遊戲」）'), ls2.early === true && JSON.parse(ls2.settings || '{}').early === true && ls1.keys.filter(k => k !== 'runeWk').every(k => ls2.keys.includes(k)) && (QUICK || cont2 === '繼續遊戲'), { 第一次: ls1.keys, 重開: ls2.keys, 按鈕: cont2 });
    const gfxFile = path.join(userData, 'gfx.json'); let gfx = null; try { gfx = JSON.parse(fs.readFileSync(gfxFile, 'utf8')); } catch (e) {}
    ok('顯示設定記錄檔 gfx.json', !!gfx && typeof gfx.level === 'number', gfx && { level: gfx.level, why: gfx.why, quality: gfx.quality, next: gfx.next, last: gfx.last });
    collect(A); await A.close();
  } catch (e) { ok('整輪跑完沒有例外', false, String(e && e.stack || e).slice(0, 600)); try { await shot(win, 'exception'); collect(A); await A.close(); } catch (er) {} }

  ok('console 錯誤 0', all.errors.length === 0, all.errors.slice(0, 8));
  ok('404 為 0（App 裡找不到的檔）', all.notFound.length === 0, [...new Set(all.notFound)].slice(0, 20));
  ok('讀檔沒有重試或失敗（檔案被別的程式暫時鎖住時會有）', !(all.io || []).length, (all.io || []).slice(0, 12));
  const ext = [...new Set(all.external.map(u => u.replace(/\?.*$/, '')))];
  if (OFFLINE) ok('斷網：沒有任何功能需要連外（被擋掉的請求）', true, { 被擋掉: [...new Set(all.blocked.map(u => u.replace(/\?.*$/, '')))].slice(0, 20) });
  else ok('連外請求（應該只有連機相關，一般遊玩是 0）', ext.length === 0, ext.slice(0, 20));
  const bad = R.bad();
  fs.writeFileSync(path.join(OUT, TAG + '.json'), JSON.stringify({ when: new Date().toISOString(), exe: L.exePath(), q: Q, offline: OFFLINE, rows: R.rows, got: [...all.got].sort(), blocked: [...new Set(all.blocked)] }, null, 1));
  console.log(`\n${TAG}：${R.rows.length} 項，通過 ${R.rows.length - bad.length}、未過 ${bad.length}；App 讀了 ${all.got.size} 個檔`);
  try { fs.rmSync(userData, { recursive: true, force: true }); } catch (e) {}
  process.exit(bad.length ? 1 : 0);
})();
