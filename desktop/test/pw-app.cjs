// 讓 tests/ 底下現有的測試「一個字都不改」就對著電腦下載版 App 跑。
// 用法（在 repo 根目錄）：node -r ./desktop/test/pw-app.cjs tests/boss-test.js low,high mid,ultra "" skipB
//   原理：現有測試都是 chromium.launch() → newContext() → newPage() → goto('http://127.0.0.1:<埠>/index.html?sim…')。
//   這個檔在測試載入前先把 Playwright 的 chromium.launch 換掉：
//     newContext() ＝ 開一個新的 App（各自獨立的設定資料夾，等於全新的瀏覽器情境；視窗大小照 viewport）
//     page.goto(本機伺服器網址) ＝ 導到 App 裡的 app://game/ 同一個路徑（測試自己開的本機伺服器不會被用到）
//   手機情境（isMobile／hasTouch）不適用電腦版 → 照原樣用瀏覽器連測試自己的本機伺服器跑（等於沒換；結束時會印出有幾個情境是這樣跑的，那些不算 App 的結果）。
//   結束時印出 App 這邊看到的 404／連外請求數。
// 環境變數：HHS_EXE（要測的執行檔，預設 desktop/dist/win-unpacked/HandHaveSword.exe）、HHS_DEV=1（改用開發模式）、HHS_GFX（顯示設定等級）
'use strict';
const path = require('path'), fs = require('fs'), os = require('os');
const DESKTOP = path.join(__dirname, '..'), ROOT = path.join(DESKTOP, '..');
// 要換掉的是「測試會載入的那一份」Playwright（tests/ 用的是全域安裝的）
const pwPath = (() => { try { return require.resolve('playwright', { paths: [path.join(ROOT, 'tests'), ROOT] }); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const pw = require(pwPath);
const EXE = process.env.HHS_EXE || path.join(DESKTOP, 'dist/win-unpacked/HandHaveSword.exe');
const DEV = process.env.HHS_DEV === '1';
const ORIGIN = 'app://game';
const mapUrl = u => String(u).replace(/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?/, ORIGIN);
const stat = { apps: 0, web: 0, relaunch: 0, notFound: [], ioErr: [], external: [], gets: 0 };
const launch0 = pw.chromium.launch.bind(pw.chromium);

async function newContext(copts = {}) {
  const vp = copts.viewport || { width: 1280, height: 720 };
  const userData = fs.mkdtempSync(path.join(os.tmpdir(), 'hhs-pw-'));
  const args = [`--user-data-dir=${userData}`, '--hhs-test', '--hhs-blank', '--hhs-log', `--hhs-size=${vp.width}x${vp.height}`, `--force-device-scale-factor=${copts.deviceScaleFactor || 1}`,
    '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'];
  if (process.env.HHS_GFX) args.push(`--gfx-level=${process.env.HHS_GFX}`);
  const lopt = DEV ? { args: [DESKTOP, ...args], timeout: 90000 } : { executablePath: EXE, args, timeout: 90000 };
  let app; try { app = await pw._electron.launch(lopt); } catch (e) { stat.relaunch++; console.log('[pw-app] App 沒開起來，2 秒後再試一次：' + String(e.message).split('\n')[0]); await new Promise(ok => setTimeout(ok, 2000)); app = await pw._electron.launch(lopt); }
  stat.apps++;
  let rest = '';
  app.process().stdout.on('data', d => { const ls = (rest + String(d)).split(/\r?\n/); rest = ls.pop(); for (const l of ls) { if (l.startsWith('[404] ')) stat.notFound.push(l.slice(6)); else if (l.startsWith('[EXT] ')) stat.external.push(l.slice(6)); else if (l.startsWith('[GET] ')) stat.gets++; else if (l.startsWith('[RETRY] ')) stat.ioErr.push(l); } });
  app.process().stderr.on('data', d => { for (const l of String(d).split(/\r?\n/)) if (l.startsWith('[讀檔失敗]')) stat.ioErr.push(l); });
  const page = await app.firstWindow();
  await page.waitForURL(/__desktop\/blank\.html/, { timeout: 30000 }).catch(() => {}); await page.waitForLoadState('load').catch(() => {});   // 等空白頁載完，測試的 goto 才不會被它打斷
  const goto0 = page.goto.bind(page);
  page.goto = (url, o) => goto0(mapUrl(url), o);
  const real = app.context();
  let closed = false;
  const ctx = {
    newPage: async () => page,
    pages: () => [page],
    addInitScript: (...a) => real.addInitScript(...a),
    grantPermissions: async () => {}, clearPermissions: async () => {},
    route: (...a) => real.route(...a), unroute: (...a) => real.unroute(...a),
    setOffline: v => real.setOffline(v),
    on: (...a) => real.on(...a),
    close: async () => { if (closed) return; closed = true; try { await app.close(); } catch (e) {} await new Promise(ok => setTimeout(ok, 300)); try { fs.rmSync(userData, { recursive: true, force: true }); } catch (e) {} },
    __app: app,
  };
  // （不要換掉 page.context()：Playwright 內部的 goto 會用到真的 context）
  return ctx;
}

pw.chromium.launch = async lopts => {
  const ctxs = []; let web = null;
  const browser = {
    newContext: async (o = {}) => {
      if (o.isMobile || o.hasTouch) { stat.web++; if (!web) web = await launch0(lopts); return web.newContext(o); }   // 手機情境：照原樣用瀏覽器
      const c = await newContext(o); ctxs.push(c); return c; },
    newPage: async o => (await browser.newContext(o)).newPage(),
    contexts: () => ctxs,
    close: async () => { for (const c of ctxs) await c.close(); if (web) await web.close().catch(() => {}); },
    version: () => 'HandHaveSword desktop app',
  };
  return browser;
};
process.on('exit', () => {
  const nf = [...new Set(stat.notFound)], ext = [...new Set(stat.external.map(u => u.replace(/\?.*$/, '')))];
  console.log(`\n[pw-app] 對著電腦下載版跑：${DEV ? '開發模式' : EXE}　開了 ${stat.apps} 次 App、讀了 ${stat.gets} 個檔、404 ${nf.length} 個、連外 ${ext.length} 個` + (stat.web ? `；另有 ${stat.web} 個手機情境照原樣用瀏覽器跑（不算 App 的結果）` : ''));
  if (nf.length) console.log('[pw-app] 404：' + nf.slice(0, 20).join(', '));
  if (stat.ioErr.length || stat.relaunch) console.log(`[pw-app] 讀檔重試／失敗 ${stat.ioErr.length} 次、App 重開 ${stat.relaunch} 次：` + stat.ioErr.slice(0, 12).join(' ｜ '));
  if (ext.length) console.log('[pw-app] 連外：' + ext.slice(0, 20).join(', '));
});
console.log('[pw-app] Playwright 的 chromium.launch 已換成「開電腦下載版 App」：' + (DEV ? '開發模式' : EXE));
