// 手出法隨（原名符文劍）電腦版（Electron）主程式
// - 遊戲檔放在 App 裡（www/，打包後在 app.asar 裡），用自訂網址 app://game/ 提供：
//   註冊成「安全、標準」網址 → 跟 https 一樣能用相機（getUserMedia）、Cache Storage、ES 模組、Worker、WebAssembly
//   （file:// 不行：模組和 fetch 會被擋、也不是安全網址）
// - 相機權限：只允許自己的頁面（app://game）；macOS 第一次會跳系統的相機權限詢問（Info.plist 的 NSCameraUsageDescription）
// - 全螢幕：F11（macOS 也可以 Ctrl+Cmd+F）切換；Esc 留給遊戲用
// - 外部連結（GitHub、隱私權政策）用系統瀏覽器開，不在遊戲視窗裡換頁
'use strict';
const { app, BrowserWindow, protocol, session, shell, Menu, systemPreferences, ipcMain } = require('electron');
const path = require('node:path');
const fs = require('node:fs');
const { Readable } = require('node:stream');

const SCHEME = 'app', HOST = 'game', ORIGIN = `${SCHEME}://${HOST}`;
const WWW = path.join(__dirname, '..', 'www');
let STORE = '';   // app.getPath('userData')/store（ready 之後才知道）
const MIME = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8', '.json': 'application/json; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.wasm': 'application/wasm', '.glb': 'model/gltf-binary', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
  '.webp': 'image/webp', '.svg': 'image/svg+xml', '.ico': 'image/x-icon', '.webmanifest': 'application/manifest+json', '.task': 'application/octet-stream',
  '.gz': 'application/gzip', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.wav': 'audio/wav', '.txt': 'text/plain; charset=utf-8',
};

protocol.registerSchemesAsPrivileged([{ scheme: SCHEME, privileges: { standard: true, secure: true, supportFetchAPI: true, corsEnabled: true, stream: true, codeCache: true } }]);

// 改名（符文劍 → 手出法隨）：productName 變了，userData 預設會換到新資料夾，舊的設定、存檔、下載的模型就讀不到 → 固定用舊名稱的資料夾（要在單一視窗鎖之前設）
app.setPath('userData', path.join(app.getPath('appData'), '符文劍'));

// 只允許單一視窗（重複開啟 → 把原本的視窗叫到前面）
if (!app.requestSingleInstanceLock()) { app.quit(); }
else {
  let win = null;
  app.on('second-instance', () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });

  // 測試用參數：--rune-query="q=mid&sim"（加在網址後面）、--rune-devtools（開開發者工具）
  const argOf = k => { const a = process.argv.find(x => x.startsWith(`--${k}=`)); return a ? a.slice(k.length + 3) : null; };

  async function serve(req) {
    const u = new URL(req.url);
    if (u.host !== HOST) return new Response('not found', { status: 404 });
    let rel = decodeURIComponent(u.pathname);
    if (rel.endsWith('/')) rel += 'index.html';
    // /__store/<名稱>/<檔名>：玩家下載的高／極高模型（存在 userData/store/，見下面的 store IPC）
    const sm = rel.match(/^\/__store\/([A-Za-z0-9._-]+)\/([A-Za-z0-9._~-]+)$/);
    const base = sm ? STORE : WWW;
    const file = sm ? path.join(STORE, sm[1], sm[2]) : path.normalize(path.join(WWW, rel));
    if (file !== base && !file.startsWith(base + path.sep)) return new Response('forbidden', { status: 403 });
    if (process.env.RUNE_LOG && (/\.glb$/.test(rel) || sm)) console.log('[GET] ' + rel);
    let st;
    try { st = await fs.promises.stat(file); } catch (e) { if (process.env.RUNE_LOG) console.log('[404] ' + rel); return new Response('not found', { status: 404, headers: { 'content-type': 'text/plain' } }); }
    if (!st.isFile()) return new Response('not found', { status: 404 });
    const headers = { 'content-type': MIME[path.extname(file).toLowerCase()] || 'application/octet-stream', 'content-length': String(st.size), 'cache-control': 'no-cache' };
    if (req.method === 'HEAD') return new Response(null, { status: 200, headers });
    return new Response(Readable.toWeb(fs.createReadStream(file)), { status: 200, headers });
  }

  function createWindow() {
    win = new BrowserWindow({
      width: 1280, height: 800, minWidth: 640, minHeight: 400, show: false, backgroundColor: '#100d0a', title: '手出法隨', autoHideMenuBar: true,
      icon: path.join(__dirname, '..', 'build-res', 'icon.png'),
      webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, sandbox: true, nodeIntegration: false, backgroundThrottling: false, spellcheck: false },
    });
    win.once('ready-to-show', () => { win.maximize(); win.show(); });
    const q = argOf('rune-query');
    win.loadURL(`${ORIGIN}/index.html${q ? '?' + q : ''}`);
    if (process.argv.includes('--rune-devtools')) win.webContents.openDevTools({ mode: 'detach' });
    // 外部連結 → 系統瀏覽器；遊戲頁本身不跳到別的網站
    win.webContents.setWindowOpenHandler(({ url }) => { if (/^https?:\/\//.test(url)) shell.openExternal(url); return { action: 'deny' }; });
    win.webContents.on('will-navigate', (e, url) => { if (!url.startsWith(ORIGIN + '/')) { e.preventDefault(); if (/^https?:\/\//.test(url)) shell.openExternal(url); } });
    win.webContents.on('before-input-event', (e, input) => {
      if (input.type !== 'keyDown') return;
      const fsKey = input.key === 'F11' || (process.platform === 'darwin' && input.key.toLowerCase() === 'f' && input.control && input.meta);
      if (fsKey) { e.preventDefault(); win.setFullScreen(!win.isFullScreen()); }
      else if (input.key === 'F12' && input.control && input.shift) { e.preventDefault(); win.webContents.toggleDevTools(); }
    });
    win.on('closed', () => { win = null; });
  }

  app.whenReady().then(async () => {
    STORE = path.join(app.getPath('userData'), 'store');
    protocol.handle(SCHEME, serve);
    // 下載的模型存放（Chromium 的 Cache Storage 不收 app:// 網址 → 自己存檔）。名稱、檔名只允許安全字元（轉接層已經編碼過）
    const SAFE_N = /^[A-Za-z0-9._-]{1,64}$/, SAFE_K = /^[A-Za-z0-9._~-]{1,400}$/;
    const fileOf = (e, n, k) => { if (!ORIGIN || !e.senderFrame || !String(e.senderFrame.url).startsWith(ORIGIN + '/')) throw new Error('forbidden'); if (!SAFE_N.test(n) || (k != null && !SAFE_K.test(k))) throw new Error('bad name'); return k == null ? path.join(STORE, n) : path.join(STORE, n, k); };
    ipcMain.handle('rune-store', async (e, op, n, k, data) => {
      if (op === 'has') { try { return (await fs.promises.stat(fileOf(e, n, k))).size; } catch (er) { return 0; } }
      if (op === 'put') { const f = fileOf(e, n, k), tmp = f + '.part'; await fs.promises.mkdir(path.dirname(f), { recursive: true }); await fs.promises.writeFile(tmp, Buffer.from(data)); await fs.promises.rename(tmp, f); return true; }
      if (op === 'list') { try { return (await fs.promises.readdir(fileOf(e, n))).filter(x => !x.endsWith('.part')); } catch (er) { return []; } }
      if (op === 'del') { try { await fs.promises.unlink(fileOf(e, n, k)); return true; } catch (er) { return false; } }
      throw new Error('bad op');
    });
    const ses = session.defaultSession;
    const ok = (wc, origin) => { try { return new URL(origin || (wc && wc.getURL()) || '').origin === ORIGIN; } catch (e) { return false; } };
    const ALLOW = new Set(['media', 'fullscreen', 'pointerLock', 'clipboard-sanitized-write', 'speaker-selection']);
    ses.setPermissionRequestHandler((wc, perm, cb, details) => cb(ALLOW.has(perm) && ok(wc, details && details.requestingUrl)));
    ses.setPermissionCheckHandler((wc, perm, origin) => ALLOW.has(perm) && ok(wc, origin));
    ses.setDevicePermissionHandler(() => false);
    if (process.platform === 'darwin') {
      try { if (systemPreferences.getMediaAccessStatus('camera') !== 'granted') await systemPreferences.askForMediaAccess('camera'); } catch (e) {}
      Menu.setApplicationMenu(Menu.buildFromTemplate([{ role: 'appMenu' }, { role: 'editMenu' }, { label: '顯示', submenu: [{ role: 'togglefullscreen', label: '全螢幕' }, { role: 'reload', label: '重新載入' }] }, { role: 'windowMenu' }]));
    } else Menu.setApplicationMenu(null);
    createWindow();
    app.on('activate', () => { if (!BrowserWindow.getAllWindows().length) createWindow(); });
  });
  app.on('window-all-closed', () => app.quit());
}
