// 手出法隨 電腦下載版：遊戲頁載入前先跑的程式（preload）
// 這裡做的事都是「電腦版跟網頁版不一樣的地方」，遊戲檔本身原樣沿用：
//   1. window.DESKTOP_APP：讓遊戲知道自己在電腦下載版（index.html／fx3d/lod.js／net.js 裡用這個旗標包住的幾行才會生效；網頁版沒有這個變數）
//   2. 不用 Service Worker（檔案本來就在電腦裡）
//   3. 假的 caches：所有模型、特效模組、辨識模型都內建 →「選畫質」四級都算已下載，不會再把檔案複製一份到快取
//      （Chromium 的 Cache Storage 也不收 app:// 自訂網址，真的 put 會丟錯）
//   4. 陀螺儀：電腦用鍵盤滑鼠，按鈕藏起來、清掉記住的「陀螺儀：開」
//   5. 有新版：右上角版本號改成「有新版本 Vx · 點我下載」，點了開 GitHub Releases（不重新整理、不跳去網頁版）
//   6. 遊戲中左上角的 FPS 每 2 秒讀一次回報主程序（下次開啟用來升降顯示設定等級，見 gfx.cjs）
'use strict';
const { contextBridge, ipcRenderer, webFrame } = require('electron');

// ---- 在遊戲頁的「主世界」執行（會被轉成文字送過去，所以不能用到外面的變數）----
function mainWorldShim(cfg) {
  'use strict';
  var W = window, ORIGIN = location.origin, DA = W.DESKTOP_APP;
  // 2. 不用 Service Worker（遊戲用 'serviceWorker' in navigator 判斷）
  try { delete Navigator.prototype.serviceWorker; } catch (e) {}
  // 4. 陀螺儀
  try { localStorage.removeItem('runeGyro'); } catch (e) {}
  // 3. 假的 caches
  var VEND = new Set(cfg.vendor || []);
  function toURL(x) { try { return new URL(typeof x === 'string' ? x : x instanceof URL ? x.href : x.url, location.href); } catch (e) { return null; } }
  function bundled(u) { return !!u && (u.origin === ORIGIN || VEND.has(u.href)); }   // 自家檔，或有內建的外部檔
  function lazy(url, headers) {   // 內容等到真的有人讀才去拿（很多地方只是問「有沒有」）
    var rd = null;
    var body = new ReadableStream({
      pull: function (c) {
        var p = rd ? Promise.resolve() : fetch(url).then(function (r) { if (!r.ok || !r.body) throw new Error('HTTP ' + r.status); rd = r.body.getReader(); });
        return p.then(function () { return rd.read(); }).then(function (x) { if (x.done) c.close(); else c.enqueue(x.value); }).catch(function (e) { c.error(e); });
      },
      cancel: function (why) { if (rd) rd.cancel(why).catch(function () {}); },
    }, { highWaterMark: 0 });
    return new Response(body, { status: 200, headers: headers });
  }
  var seen = new Map();   // 網址 → 有沒有（HEAD 問過一次就記住；App 裡的檔不會變）
  function match(req) {
    var u = toURL(req);
    if (!bundled(u)) return Promise.resolve(undefined);
    var k = u.href, hit = seen.get(k);
    var ask = hit || fetch(k, { method: 'HEAD' }).then(function (r) { return r.ok ? { type: r.headers.get('content-type') || 'application/octet-stream', len: r.headers.get('content-length') } : null; }, function () { return null; });
    if (!hit) seen.set(k, ask);
    return ask.then(function (h) { if (!h) return undefined; var hd = { 'content-type': h.type }; if (h.len) hd['content-length'] = h.len; return lazy(k, hd); });
  }
  var none = function () { return Promise.resolve(); };
  var cache = { match: match, matchAll: function (r) { return match(r).then(function (x) { return x ? [x] : []; }); }, put: none, add: none, addAll: none,
    keys: function () { return Promise.resolve([]); }, 'delete': function () { return Promise.resolve(false); } };
  var facade = { open: function () { return Promise.resolve(cache); }, match: match, has: function () { return Promise.resolve(true); },
    keys: function () { return Promise.resolve([]); }, 'delete': function () { return Promise.resolve(false); } };
  try { Object.defineProperty(W, 'caches', { value: facade, configurable: true, writable: true }); } catch (e) {}
  // 6. FPS 回報
  var buf = [];
  function flush() { if (buf.length && DA && DA.reportFps) { try { DA.reportFps(buf.splice(0)); } catch (e) {} } }
  setInterval(function () {
    var el = document.getElementById('fpsHud');
    if (!el || el.hidden || document.visibilityState !== 'visible') return;
    try { var p = W.__pause && W.__pause.get && W.__pause.get(); if (p && p.on) return; } catch (e) {}
    var n = parseInt(el.textContent, 10); if (n > 0) buf.push(n);
    if (buf.length >= 15) flush();
  }, 2000);
  addEventListener('pagehide', flush);
}

// 5. 有新版（主程序查到之後叫這個）
function showUpdate(info) {
  var W = window, el = document.getElementById('ver');
  if (!el || !info || !info.version) return;
  W.__desktopUpdate = info.version;
  el.textContent = '有新版本 ' + info.version + ' · 點我下載';
  el.classList.add('new');
  el.title = '到 GitHub 下載新的電腦版';
  if (W.__desktopUpdateHooked) return; W.__desktopUpdateHooked = true;
  document.addEventListener('click', function (e) {   // 搶在遊戲原本的「點一下重新整理」之前
    var t = e.target && e.target.closest ? e.target.closest('#ver') : null; if (!t || !W.__desktopUpdate) return;
    e.preventDefault(); e.stopImmediatePropagation();
    try { W.DESKTOP_APP.openReleases(); } catch (er) {}
  }, true);
}

if (location.protocol === 'app:' && process.isMainFrame !== false) {
  const BOOT = ipcRenderer.sendSync('hhs-boot');
  if (BOOT) {
    contextBridge.exposeInMainWorld('DESKTOP_APP', {
      version: BOOT.version, os: BOOT.os, arch: BOOT.arch, electron: BOOT.electron, chrome: BOOT.chrome,
      webUrl: BOOT.webUrl, releasesUrl: BOOT.releasesUrl, gfx: BOOT.gfx, test: BOOT.test,
      openReleases: () => ipcRenderer.send('hhs-open-releases'),
      reportFps: a => { if (Array.isArray(a)) ipcRenderer.send('hhs-fps', a.slice(0, 200).map(Number)); },
    });
    contextBridge.executeInMainWorld({ func: mainWorldShim, args: [{ vendor: BOOT.vendor }] });
    try { webFrame.insertCSS('#gyroBtn{display:none!important}'); } catch (e) {}
    ipcRenderer.on('hhs-update', (e, info) => { try { contextBridge.executeInMainWorld({ func: showUpdate, args: [info] }); } catch (er) {} });
    window.addEventListener('DOMContentLoaded', () => ipcRenderer.send('hhs-update-ask'));
  }
}
