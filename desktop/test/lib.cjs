// 電腦下載版測試共用：啟動 App（打包好的 exe，或 --dev 用 node_modules 的 electron 開 desktop/）、收集請求紀錄與 console 錯誤
'use strict';
const path = require('path'), fs = require('fs'), os = require('os');
const DESKTOP = path.join(__dirname, '..'), ROOT = path.join(DESKTOP, '..');
function loadPw() {   // desktop 自己裝的 playwright-core；沒有就用全域的 playwright（跟 tests/ 底下的測試一樣）
  try { return require('playwright-core'); } catch (e) {}
  try { return require('playwright'); } catch (e) {}
  return require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'));
}
const pw = loadPw();
// 要測哪一個 App：環境變數 HHS_EXE（例如安裝後的路徑）＞ dist/win-unpacked（或 mac 的 .app）
function exePath() {
  if (process.env.HHS_EXE) return process.env.HHS_EXE;
  if (process.platform === 'darwin') { for (const d of [process.arch === 'arm64' ? 'mac-arm64' : 'mac', 'mac-arm64', 'mac', 'mac-universal']) { const p = path.join(DESKTOP, 'dist', d, 'HandHaveSword.app/Contents/MacOS/HandHaveSword'); if (fs.existsSync(p)) return p; } }
  return path.join(DESKTOP, 'dist/win-unpacked/HandHaveSword.exe');
}
const NOISE = /^INFO: Created TensorFlow Lite|Electron Security Warning/;   // MediaPipe 用 console.error 印的 INFO（網頁版也有）、開發模式的安全提醒

// o：{ dev, userData（不給就開新的暫存資料夾，關閉時刪掉）, size:[w,h], query, blank, offline, gfxLevel, args:[…], camera:true（假鏡頭）, scale（裝置像素比，預設不指定） }
async function launchApp(o = {}) {
  const tmp = !o.userData, userData = o.userData || fs.mkdtempSync(path.join(os.tmpdir(), 'hhs-test-'));
  const args = [`--user-data-dir=${userData}`, '--hhs-test', '--hhs-log'];
  if (o.size) args.push(`--hhs-size=${o.size[0]}x${o.size[1]}`);
  if (o.query) args.push(`--hhs-query=${o.query}`);
  if (o.blank) args.push('--hhs-blank');
  if (o.offline) args.push('--hhs-offline');
  if (o.gfxLevel != null) args.push(`--gfx-level=${o.gfxLevel}`);
  if (o.scale) args.push(`--force-device-scale-factor=${o.scale}`);
  if (o.camera !== false) args.push('--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream');
  if (o.args) args.push(...o.args);
  const dev = o.dev || process.argv.includes('--dev');
  const opt = dev ? { args: [DESKTOP, ...args] } : { executablePath: exePath(), args };
  const app = await pw._electron.launch({ ...opt, timeout: 90000 });
  const S = { got: [], notFound: [], external: [], blocked: [], errors: [], gfx: [], io: [], out: [] };
  let rest = '';
  app.process().stdout.on('data', d => { const ls = (rest + String(d)).split(/\r?\n/); rest = ls.pop();
    for (const l of ls) { const m = /^\[(GET|404|EXT|BLOCK|GFX|RETRY|GPU[^\]]*)\] (.*)$/.exec(l); if (!m) { if (l.trim()) S.out.push(l); continue; }
      (m[1] === 'GET' ? S.got : m[1] === '404' ? S.notFound : m[1] === 'EXT' ? S.external : m[1] === 'BLOCK' ? S.blocked : m[1] === 'GFX' ? S.gfx : m[1] === 'RETRY' ? S.io : S.out).push(m[1].startsWith('GPU') ? l : m[2]); } });
  app.process().stderr.on('data', d => { for (const l of String(d).split(/\r?\n/)) if (l.startsWith('[讀檔失敗]')) S.io.push(l); });
  const win = await app.firstWindow();
  const watch = page => {
    page.on('console', m => { if (m.type() === 'error' && !NOISE.test(m.text())) S.errors.push('console: ' + m.text().slice(0, 300)); });
    page.on('pageerror', e => S.errors.push('pageerror: ' + String(e.message || e).slice(0, 300)));
  };
  watch(win);
  let closed = false;
  const close = async () => { if (closed) return; closed = true; try { await app.close(); } catch (e) {} if (tmp) { await new Promise(ok => setTimeout(ok, 400)); try { fs.rmSync(userData, { recursive: true, force: true }); } catch (e) {} } };
  return { app, win, S, userData, close, watch, dev };
}

// 開場畫面準備好（按鈕浮上來）；有跳「選畫質」就按略過
async function waitTitle(win, ms = 180000) {
  await win.waitForFunction(() => window.__runeOK, null, { timeout: ms });
  for (let t = 0; t < 12 && await win.evaluate(() => document.getElementById('qPick').hidden); t++) await win.waitForTimeout(250);
  const qp = !(await win.evaluate(() => document.getElementById('qPick').hidden));
  if (qp) { await win.evaluate(() => document.getElementById('qpSkip').click()); await win.waitForTimeout(300); }
  await win.waitForFunction(() => { const t = document.getElementById('title'); return t.classList.contains('btns') && !t.hidden && !t.classList.contains('early'); }, null, { timeout: ms, polling: 200 });
  await win.waitForFunction(() => window.__ui && !window.__ui.notReady(document.getElementById('tCam')) && !window.__ui.notReady(document.getElementById('tSet')), null, { timeout: 30000, polling: 100 }).catch(() => {});
  return { qpickShown: qp };
}
const jsClick = (win, id) => win.evaluate(i => document.getElementById(i).click(), id);
const visible = (win, id) => win.evaluate(i => { const e = document.getElementById(i); if (!e || e.closest('[hidden]')) return false; const cs = getComputedStyle(e), r = e.getBoundingClientRect(); return cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 0 && r.height > 0; }, id);
// 進到遊戲裡（選單收起、遊戲中的按鈕列出現、「準備法術特效」遮罩收掉）
async function waitInGame(win, ms = 240000) {
  await win.waitForFunction(() => document.getElementById('panel').hidden && !document.getElementById('phoneCtl').hidden, null, { timeout: ms, polling: 200 });
  await win.waitForFunction(() => { const w = document.getElementById('warmBox'); return !w || w.hidden || getComputedStyle(w).display === 'none'; }, null, { timeout: ms, polling: 300 }).catch(() => {});
}
const waitTitleBack = (win, ms = 60000) => win.waitForFunction(() => { const t = document.getElementById('title'); return !t.hidden && t.classList.contains('btns'); }, null, { timeout: ms, polling: 200 });

function reporter() {
  const rows = [];
  const ok = (name, pass, info) => { rows.push({ name, pass: !!pass, info }); console.log((pass ? '✔ ' : '✘ ') + name + (info !== undefined ? '　' + JSON.stringify(info).slice(0, 600) : '')); return !!pass; };
  return { rows, ok, bad: () => rows.filter(r => !r.pass) };
}
module.exports = { pw, DESKTOP, ROOT, exePath, launchApp, waitTitle, waitInGame, waitTitleBack, jsClick, visible, reporter, NOISE };
