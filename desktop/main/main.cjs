// 手出法隨 電腦下載版（Electron）主程式
// - 遊戲檔（game/，打包後在 resources/game/）用自訂安全協定 app://game/ 提供：跟 https 一樣能用鏡頭、ES 模組、Worker、WebAssembly；
//   來源固定（存檔不會因為埠衝突不見）、別的程式連不到。為什麼不用本機伺服器：docs/experiments/DESKTOP_APP.md 第 1 節。
// - 遊戲檔原樣複製、不改寫：外部 CDN（three.js、MediaPipe、字型、連機程式庫）在網路層導到 App 內建的 game/__vendor/…（對照表 map.json）。
//   不在表上的網址照常連外（連機的 PeerJS／MQTT）。
// - 效能：強制獨立顯卡、GPU 光柵化、忽略 GPU 黑名單、計時器不節流…（見下面「效能旗標」）；顯示設定依顯示晶片分級（gfx.cjs）。
// - 鏡頭權限只給自己的頁面；macOS 第一次會跳系統的相機權限詢問（Info.plist 的 NSCameraUsageDescription）。
// - F11 全螢幕（macOS 也可以 Ctrl+Cmd+F）；Esc 留給遊戲用。外部連結用系統瀏覽器開。
// - 有新版：查 GitHub Releases（desktop-v* 標籤），比現在新就請遊戲頁在右上角版本號提示，點了開下載頁（不會自動更新、不會跳去網頁版）。
// 測試用參數（都是 --hhs- 開頭）：
//   --hhs-test         測試模式：視窗不搶焦點、不放最大、不查新版
//   --hhs-size=1280x800 視窗內容大小　--hhs-query="sim&q=low" 加在遊戲網址後面　--hhs-blank 先開空白頁（測試自己導去遊戲頁）
//   --hhs-log          把每個請求印到標準輸出（[GET]／[404]／[EXT]）　--hhs-offline 擋掉所有連外（模擬沒有網路）
//   --hhs-root=<資料夾> （只有開發模式）改從這個資料夾提供遊戲檔，找不到外部檔時不報錯（test/trace-assets.cjs 用）
//   --hhs-focus        （測試模式）視窗照樣搶焦點　--hhs-noperf[=名稱,…] 不加效能旗標（量測對照用）
//   --hhs-devtools     開開發者工具　--hhs-gpuinfo 印出顯示卡資訊　--gfx-level=0～3 指定顯示設定等級
'use strict';
const { app, BrowserWindow, protocol, session, shell, Menu, systemPreferences, ipcMain, net, powerSaveBlocker, screen } = require('electron');
const path = require('node:path');
const fs = require('node:fs');
const { Readable } = require('node:stream');
const GFX = require('./gfx.cjs');

const SCHEME = 'app', HOST = 'game', ORIGIN = `${SCHEME}://${HOST}`;
const WEB_URL = 'https://thortsui.github.io/Hand-have-sword/';
const REPO = 'thortsui/Hand-have-sword';
const RELEASES_URL = `https://github.com/${REPO}/releases`;
const TAG_PREFIX = 'desktop-v';

const has = k => process.argv.includes(`--${k}`);
const argOf = k => { const a = process.argv.find(x => x.startsWith(`--${k}=`)); return a ? a.slice(k.length + 3) : null; };
const TEST = has('hhs-test'), LOG = has('hhs-log'), OFFLINE = has('hhs-offline');
const DEV_ROOT = !app.isPackaged ? argOf('hhs-root') : null;
const GAME = DEV_ROOT ? path.resolve(DEV_ROOT) : app.isPackaged ? path.join(process.resourcesPath, 'game') : path.join(__dirname, '..', 'game');
const VENDOR_DIR = app.isPackaged ? GAME : path.join(__dirname, '..', 'game');   // --hhs-root 時外部檔仍然用建好的 game/__vendor
const MIME = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8', '.json': 'application/json; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.wasm': 'application/wasm', '.glb': 'model/gltf-binary', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
  '.webp': 'image/webp', '.svg': 'image/svg+xml', '.ico': 'image/x-icon', '.webmanifest': 'application/manifest+json', '.task': 'application/octet-stream',
  '.tflite': 'application/octet-stream', '.gz': 'application/gzip', '.mp3': 'audio/mpeg', '.m4a': 'audio/mp4', '.ogg': 'audio/ogg', '.wav': 'audio/wav',
  '.woff2': 'font/woff2', '.txt': 'text/plain; charset=utf-8',
};

// ---------- 效能旗標（要在 app ready 之前設）----------
// 量測用：--hhs-noperf 全部不加；--hhs-noperf=zero-copy,gpu-raster 只拿掉指定的（名稱＝下面第一個參數）。test/fps-bench.cjs 用來確認每一個旗標沒有反效果。
{
  const sw = app.commandLine, off = has('hhs-noperf') ? ['all'] : (argOf('hhs-noperf') || '').split(',');
  const on = (name, k, v) => { if (off.includes('all') || off.includes(name)) return; v == null ? sw.appendSwitch(k) : sw.appendSwitch(k, v); };
  on('hp-gpu', 'force_high_performance_gpu');            // 雙顯卡：用獨立顯卡（Chrome 在筆電上預設常跑內顯）
  on('blocklist', 'ignore-gpu-blocklist');               // 舊顯卡／舊驅動不要退回軟體繪圖
  on('gpu-raster', 'enable-gpu-rasterization');          // 介面（HTML／CSS）也用 GPU 畫
  on('zero-copy', 'enable-zero-copy');
  on('webgpu', 'enable-unsafe-webgpu');                  // WebGPU（之後升級用；現在遊戲是 WebGL2）
  on('timer', 'disable-background-timer-throttling');    // 視窗不在最前面時計時器不放慢（連機房主切視窗也照常送資料）
  on('renderer-bg', 'disable-renderer-backgrounding');   // 不降低渲染程序的優先權
  on('occluded', 'disable-backgrounding-occluded-windows');   // 被別的視窗蓋住不算「隱藏」（最小化仍然算，遊戲的「切到背景自動暫停」照舊）
  const feat = sw.getSwitchValue('disable-features');
  on('occlusion', 'disable-features', (feat ? feat + ',' : '') + 'CalculateNativeWinOcclusion');
  // 垂直同步維持開啟、不解除幀率上限：上限＝螢幕更新率。解除只會多燒顯示卡、搶走手部辨識的 GPU 時間。
}

protocol.registerSchemesAsPrivileged([{ scheme: SCHEME, privileges: { standard: true, secure: true, supportFetchAPI: true, corsEnabled: true, stream: true, codeCache: true } }]);

// 設定資料夾固定用英文名稱（之後遊戲再改名，存檔也還在同一個地方）。測試可以用 --user-data-dir 換掉。
if (!argOf('user-data-dir')) app.setPath('userData', path.join(app.getPath('appData'), 'HandHaveSword'));

const HHS = globalThis.__hhs = { got: [], notFound: [], ioRetry: [], ioFail: [], external: [], blocked: [], gpu: null, gfx: null, update: null };   // 測試從這裡讀（app.evaluate）
const logLine = (tag, s) => { if (LOG) console.log(`[${tag}] ${s}`); };

if (!app.requestSingleInstanceLock()) { app.quit(); }
else {
  let win = null, VMAP = {}, BOOT = null, gfx = null;
  app.on('second-instance', () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });

  // ---------- 提供遊戲檔 ----------
  const CORS = { 'access-control-allow-origin': '*', 'cross-origin-resource-policy': 'cross-origin', 'timing-allow-origin': '*' };
  const notFound = rel => { HHS.notFound.push(rel); logLine('404', rel); return new Response('not found', { status: 404, headers: { 'content-type': 'text/plain', ...CORS } }); };
  // 檔案明明在、卻暫時讀不到（防毒軟體正在掃剛裝好的檔、同步軟體鎖住…）：等一下再試，最多 4 次（共約 0.8 秒）。「真的沒有這個檔」不重試。
  const GONE = new Set(['ENOENT', 'ENOTDIR', 'EISDIR', 'ENAMETOOLONG']);
  async function retry(fn, rel) { for (let i = 0; ; i++) { try { return await fn(); } catch (e) { if (GONE.has(e.code) || i >= 3) throw e; HHS.ioRetry.push(`${e.code} ${rel}`); logLine('RETRY', `${e.code} ${rel}`); await new Promise(ok => setTimeout(ok, 60 * 3 ** i)); } } }
  const ioFail = (rel, e) => { if (GONE.has(e.code)) return notFound(rel); HHS.ioFail.push(`${e.code} ${rel}`); console.error(`[讀檔失敗] ${e.code} ${rel}`); return new Response('read error', { status: 503, headers: { 'content-type': 'text/plain', 'retry-after': '1', ...CORS } }); };
  async function serve(req) {
    let u; try { u = new URL(req.url); } catch (e) { return new Response('bad url', { status: 400 }); }
    if (u.host !== HOST) return new Response('not found', { status: 404 });
    let rel; try { rel = decodeURIComponent(u.pathname); } catch (e) { return new Response('bad url', { status: 400 }); }
    if (rel === '/__desktop/blank.html') return new Response('<!doctype html><meta charset="utf-8"><title>手出法隨</title><body style="background:#100d0a">', { headers: { 'content-type': MIME['.html'] } });
    if (rel.endsWith('/')) rel += 'index.html';
    const base = rel.startsWith('/__vendor/') ? VENDOR_DIR : GAME;
    const file = path.normalize(path.join(base, rel));
    if (!file.startsWith(base + path.sep)) return new Response('forbidden', { status: 403 });
    let st; try { st = await retry(() => fs.promises.stat(file), rel); } catch (e) { return ioFail(rel, e); }
    if (st.isDirectory()) { try { st = await fs.promises.stat(path.join(file, 'index.html')); return Response.redirect(ORIGIN + rel + '/' + u.search, 302); } catch (e) { return notFound(rel); } }
    if (!st.isFile()) return notFound(rel);
    if (LOG || TEST) { HHS.got.push(rel); logLine('GET', rel); }
    const headers = { 'content-type': MIME[path.extname(file).toLowerCase()] || 'application/octet-stream', 'accept-ranges': 'bytes', 'cache-control': 'no-cache', ...CORS };
    if (req.method === 'HEAD') return new Response(null, { status: 200, headers: { ...headers, 'content-length': String(st.size) } });
    // Range（<audio>／<video> 會用；遊戲的音樂是 fetch 整個檔，不過保險起見支援）
    const rg = /^bytes=(\d*)-(\d*)$/.exec(req.headers.get('range') || '');
    if (rg && (rg[1] || rg[2])) {
      let a = rg[1] ? +rg[1] : Math.max(0, st.size - +rg[2]), b = rg[1] && rg[2] ? Math.min(+rg[2], st.size - 1) : st.size - 1;
      if (a > b || a >= st.size) return new Response(null, { status: 416, headers: { 'content-range': `bytes */${st.size}`, ...CORS } });
      return new Response(Readable.toWeb(fs.createReadStream(file, { start: a, end: b, highWaterMark: 1 << 20 })), { status: 206, headers: { ...headers, 'content-range': `bytes ${a}-${b}/${st.size}`, 'content-length': String(b - a + 1) } });
    }
    headers['content-length'] = String(st.size);
    if (st.size <= 4 << 20) { let buf; try { buf = await retry(() => fs.promises.readFile(file), rel); } catch (e) { return ioFail(rel, e); } return new Response(buf, { status: 200, headers }); }   // 小檔一次讀完（比串流少很多次來回）
    return new Response(Readable.toWeb(fs.createReadStream(file, { highWaterMark: 1 << 20 })), { status: 200, headers });
  }

  // ---------- 顯示卡 ----------
  async function gpuRenderer(stateFile) {
    let basic = null; try { basic = await app.getGPUInfo('basic'); } catch (e) {}
    const devs = (basic && basic.gpuDevice) || [], act = devs.find(d => d.active) || devs[0] || {};
    const key = devs.map(d => `${d.vendorId}:${d.deviceId}${d.active ? '*' : ''}`).join(',') + '|' + process.versions.electron;
    let cached = null; try { cached = JSON.parse(fs.readFileSync(stateFile, 'utf8')); } catch (e) {}
    if (cached && cached.gpuKey === key && cached.gpu) return { key, renderer: cached.gpu, devs };
    // 第一次（或換了顯示卡）：問完整資訊拿名稱，最多等 5 秒；拿不到就用廠商代號猜
    let renderer = '';
    try { const full = await Promise.race([app.getGPUInfo('complete'), new Promise(ok => setTimeout(() => ok(null), 5000))]); renderer = (full && full.auxAttributes && full.auxAttributes.glRenderer) || ''; } catch (e) {}
    if (!renderer) renderer = { 0x10de: 'NVIDIA（只知道廠商）', 0x8086: 'Intel（只知道廠商）', 0x1002: 'AMD（只知道廠商）', 0x106b: 'Apple GPU（只知道廠商）' }[act.vendorId] || '';
    return { key, renderer, devs };
  }

  // ---------- 有新版（GitHub Releases 的 desktop-v* 標籤）----------
  const verNum = v => String(v).replace(/^[^\d]*/, '').split('.').map(n => parseInt(n, 10) || 0);
  const newer = (a, b) => { const x = verNum(a), y = verNum(b); for (let i = 0; i < Math.max(x.length, y.length); i++) { if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0); } return false; };
  async function checkUpdate() {
    try {
      const r = await net.fetch(`https://api.github.com/repos/${REPO}/releases?per_page=30`, { headers: { accept: 'application/vnd.github+json', 'user-agent': 'HandHaveSword-desktop' } });
      if (!r.ok) return;
      let best = null;
      for (const rel of await r.json()) { if (rel.draft || rel.prerelease || !String(rel.tag_name).startsWith(TAG_PREFIX)) continue; const v = rel.tag_name.slice(TAG_PREFIX.length); if (!best || newer(v, best.version)) best = { version: v, url: rel.html_url }; }
      if (best && newer(best.version, app.getVersion())) { HHS.update = best; if (win && !win.isDestroyed()) win.webContents.send('hhs-update', { version: 'V' + best.version }); }
    } catch (e) { /* 沒有網路就算了 */ }
  }

  function createWindow() {
    const size = (argOf('hhs-size') || '').split('x').map(Number);
    win = new BrowserWindow({
      width: 1280, height: 800, minWidth: 640, minHeight: 400, useContentSize: true, show: false, backgroundColor: '#100d0a', title: '手出法隨', autoHideMenuBar: true,
      icon: path.join(__dirname, '..', 'build-res', 'icon.png'),
      webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, sandbox: true, nodeIntegration: false, spellcheck: false, ...(has('hhs-nothrottle') ? { backgroundThrottling: false } : {}) },
      // backgroundThrottling 維持預設（開）：最小化時畫面停、Page Visibility 變 hidden，遊戲會照網頁版一樣自動暫停。視窗只是不在最前面／被蓋住時不受影響（見效能旗標）。
    });
    if (size.length === 2 && size[0] > 0 && size[1] > 0) win.setContentSize(size[0], size[1]);
    win.once('ready-to-show', () => { if (TEST && has('hhs-focus')) { win.show(); win.focus(); } else if (TEST) win.showInactive(); else { if (!(size.length === 2 && size[0] > 0)) win.maximize(); win.show(); } });
    win.on('page-title-updated', e => e.preventDefault());   // 標題固定「手出法隨」
    const q = argOf('hhs-query');
    win.loadURL(has('hhs-blank') ? `${ORIGIN}/__desktop/blank.html` : `${ORIGIN}/index.html${q ? '?' + q : ''}`);
    if (has('hhs-devtools')) win.webContents.openDevTools({ mode: 'detach' });
    // 外部連結 → 系統瀏覽器；自家網址（設定裡的「舊版 V0.1.26」、隱私權政策）→ 另開一個遊戲視窗
    win.webContents.setWindowOpenHandler(({ url }) => {
      if (url.startsWith(ORIGIN + '/')) return { action: 'allow', overrideBrowserWindowOptions: { width: 1100, height: 720, backgroundColor: '#100d0a', autoHideMenuBar: true, title: '手出法隨', webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, sandbox: true, nodeIntegration: false, spellcheck: false } } };
      if (/^https?:\/\//.test(url)) shell.openExternal(url);
      return { action: 'deny' };
    });
    win.webContents.on('will-navigate', (e, url) => { if (!url.startsWith(ORIGIN + '/')) { e.preventDefault(); if (/^https?:\/\//.test(url)) shell.openExternal(url); } });
    win.webContents.on('before-input-event', (e, input) => {
      if (input.type !== 'keyDown') return;
      const fsKey = input.key === 'F11' || (process.platform === 'darwin' && input.key.toLowerCase() === 'f' && input.control && input.meta);
      if (fsKey) { e.preventDefault(); win.setFullScreen(!win.isFullScreen()); }
      else if (input.key === 'F12' && input.control && input.shift) { e.preventDefault(); win.webContents.toggleDevTools(); }
    });
    let crashed = 0;
    win.webContents.on('render-process-gone', (e, d) => { console.error('[渲染程序結束] ' + d.reason); if (d.reason !== 'clean-exit' && crashed++ < 2 && win && !win.isDestroyed()) setTimeout(() => { try { win.reload(); } catch (er) {} }, 500); });
    win.on('closed', () => { win = null; });
  }

  app.whenReady().then(async () => {
    try { VMAP = JSON.parse(fs.readFileSync(path.join(VENDOR_DIR, '__vendor', 'map.json'), 'utf8')); } catch (e) { console.error('讀不到外部檔對照表 __vendor/map.json：請先執行 node build.mjs'); VMAP = {}; }
    protocol.handle(SCHEME, serve);
    const ses = session.defaultSession;

    // 外部 CDN → App 內建檔。只攔對照表上有的網域（其他請求完全不經過這裡）；測試（記錄／斷網）時才攔全部
    const hosts = [...new Set(Object.keys(VMAP).map(u => new URL(u).origin + '/*'))];
    const watchAll = LOG || OFFLINE || TEST;
    if (hosts.length || watchAll) ses.webRequest.onBeforeRequest({ urls: watchAll ? ['http://*/*', 'https://*/*', 'ws://*/*', 'wss://*/*'] : hosts }, (d, cb) => {
      const rel = VMAP[d.url];
      if (rel) return cb({ redirectURL: `${ORIGIN}/${rel}` });
      if (/^devtools:|^chrome/.test(d.url)) return cb({});
      if (OFFLINE) { HHS.blocked.push(d.url); logLine('BLOCK', d.url); return cb({ cancel: true }); }
      if (watchAll) { HHS.external.push(d.url); logLine('EXT', d.url); }
      cb({});
    });

    // 權限：鏡頭、全螢幕等只給自己的頁面
    const ok = (wc, origin) => { try { return new URL(origin || (wc && wc.getURL()) || '').origin === ORIGIN; } catch (e) { return false; } };
    const ALLOW = new Set(['media', 'fullscreen', 'pointerLock', 'clipboard-sanitized-write', 'speaker-selection', 'screen-wake-lock']);
    ses.setPermissionRequestHandler((wc, perm, cb, details) => cb(ALLOW.has(perm) && ok(wc, details && details.requestingUrl)));
    ses.setPermissionCheckHandler((wc, perm, origin) => ALLOW.has(perm) && ok(wc, origin));
    ses.setDevicePermissionHandler(() => false);

    // 顯示設定等級
    const gfxFile = path.join(app.getPath('userData'), 'gfx.json');
    const G = await gpuRenderer(gfxFile);
    const force = argOf('gfx-level') != null && argOf('gfx-level') !== '' ? +argOf('gfx-level') : null;
    gfx = GFX.init(gfxFile, G.renderer, Number.isInteger(force) ? force : null);
    gfx.state.gpuKey = G.key; try { fs.writeFileSync(gfxFile, JSON.stringify(gfx.state, null, 1)); } catch (e) {}
    HHS.gpu = G; HHS.gfx = gfx.profile;
    if (has('hhs-gpuinfo')) { console.log('[GPU] ' + JSON.stringify({ renderer: G.renderer, devs: G.devs, profile: gfx.profile })); app.getGPUFeatureStatus && console.log('[GPU 功能] ' + JSON.stringify(app.getGPUFeatureStatus())); }

    BOOT = { version: 'V' + app.getVersion(), os: process.platform === 'darwin' ? 'mac' : process.platform === 'win32' ? 'windows' : process.platform, arch: process.arch,
      electron: process.versions.electron, chrome: process.versions.chrome, webUrl: WEB_URL, releasesUrl: RELEASES_URL, gfx: gfx.profile, vendor: Object.keys(VMAP), test: TEST };
    const mine = e => { try { return !!e.senderFrame && String(e.senderFrame.url).startsWith(ORIGIN + '/'); } catch (er) { return false; } };
    ipcMain.on('hhs-boot', e => { e.returnValue = mine(e) ? BOOT : null; });
    ipcMain.on('hhs-open-releases', e => { if (mine(e)) shell.openExternal((HHS.update && HHS.update.url) || RELEASES_URL); });
    ipcMain.on('hhs-fps', (e, samples) => { if (!mine(e)) return; let hz = 60; try { hz = screen.getPrimaryDisplay().displayFrequency || 60; } catch (er) {} const r = gfx.report(samples, hz); if (r) logLine('GFX', JSON.stringify(r)); });
    ipcMain.on('hhs-update-ask', e => { if (mine(e) && HHS.update) e.sender.send('hhs-update', { version: 'V' + HHS.update.version }); });   // 頁面重新載入後再問一次

    if (process.platform === 'darwin') {
      try { if (systemPreferences.getMediaAccessStatus('camera') !== 'granted') await systemPreferences.askForMediaAccess('camera'); } catch (e) {}
      Menu.setApplicationMenu(Menu.buildFromTemplate([{ role: 'appMenu' }, { role: 'editMenu' }, { label: '顯示', submenu: [{ role: 'togglefullscreen', label: '全螢幕' }, { role: 'reload', label: '重新載入' }] }, { role: 'windowMenu' }]));
    } else Menu.setApplicationMenu(null);
    createWindow();
    // 用手勢玩的時候沒有碰鍵盤滑鼠：不要讓螢幕自己關掉
    try { powerSaveBlocker.start('prevent-display-sleep'); } catch (e) {}
    if (!TEST && !OFFLINE) { setTimeout(checkUpdate, 8000); setInterval(checkUpdate, 6 * 3600 * 1000); }
    app.on('activate', () => { if (!BrowserWindow.getAllWindows().length) createWindow(); });
  });
  app.on('window-all-closed', () => { try { gfx && gfx.done(); } catch (e) {} app.quit(); });
}
