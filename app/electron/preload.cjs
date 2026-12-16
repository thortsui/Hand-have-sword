// 手出法隨 電腦版：讓遊戲頁知道自己在電腦版 App 裡（app-shim.js 讀 window.RUNE_ELECTRON → window.RUNE_APP = 'desktop'）
'use strict';
const { contextBridge, ipcRenderer } = require('electron');
const st = (op, n, k, d) => ipcRenderer.invoke('rune-store', op, n, k, d);
contextBridge.exposeInMainWorld('RUNE_ELECTRON', { os: process.platform === 'darwin' ? 'mac' : process.platform === 'win32' ? 'windows' : process.platform, arch: process.arch,
  // 下載的高／極高模型存放（Chromium 的 Cache Storage 不收 app:// 網址）：存在 userData/store/<名稱>/，讀的時候走 app://game/__store/<名稱>/<檔名>
  store: { has: (n, k) => st('has', n, k), put: (n, k, buf) => st('put', n, k, buf), list: n => st('list', n), del: (n, k) => st('del', n, k) },
});
