// 手出法隨 App 版的「轉接層」（app/build.mjs 會把它放進 www/app-shim.js，並插在 index.html 最前面，比遊戲任何程式都早跑）
// 網頁版不會載入這個檔，所以網頁版行為完全不變。
// 做的事：
//   1. App 旗標：window.RUNE_APP＝'ios'｜'desktop'｜'web'（用瀏覽器直接開 www/ 測試時），<html data-app="…">
//   2. 不用 Service Worker（App 的檔案本來就在裝置上；WKWebView 的 capacitor:// 也不支援 SW）
//   3. App 只內建低／中畫質模型：assets/ 底下沒有內建的檔（高／極高模型等）→ 改抓線上 GitHub Pages 那份（有 CORS: *）
//   4. 畫質下載的存放（fx3d/lod.js 用 Cache Storage「rune-lod-v1」）→ 換成 App 自己的檔案區：
//      - iPhone：Capacitor Filesystem，Library/Caches/rune-lod-v1/。WKWebView 的 Cache Storage 在 capacitor:// 自訂網址下沒有保證；
//        檔案區是確定可用的做法。讀檔用 Capacitor.convertFileSrc 轉成網址再 fetch。
//      - 電腦版（Electron）：Chromium 的 Cache Storage 不收自訂網址 app://（實測 put 丟「Request scheme 'app' is unsupported」）
//        → 存到 userData/store/rune-lod-v1/（preload 的 RUNE_ELECTRON.store，經 IPC 寫檔），讀的時候走 app://game/__store/…
//      - 兩邊都一樣：內建在 App 裡的檔（低／中模型、特效模組、辨識程式）一律當作「已經有」，不再複製一份
//      - 其他名稱的快取（例如手勢模型的 rune-mp-v1）：App 裡模型本來就內建 → 給一個「什麼都不存」的快取
(function () {
  'use strict';
  var CFG = /*__RUNE_APP_CFG__*/ { remote: 'https://thortsui.github.io/Hand-have-sword/', bundled: [], version: '' };
  var W = window, CAP = W.Capacitor, EL = W.RUNE_ELECTRON;
  var PLATFORM = CAP && CAP.isNativePlatform && CAP.isNativePlatform() ? (CAP.getPlatform ? CAP.getPlatform() : 'ios') : EL ? 'desktop' : 'web';
  W.RUNE_APP = PLATFORM;
  W.RUNE_APP_INFO = { platform: PLATFORM, version: CFG.version, remote: CFG.remote, os: EL ? EL.os : PLATFORM };
  try { document.documentElement.setAttribute('data-app', PLATFORM); } catch (e) {}

  // ---- 2. 不註冊 Service Worker（遊戲裡是用 'serviceWorker' in navigator 判斷）----
  try { delete Navigator.prototype.serviceWorker; } catch (e) {}

  // ---- 3. 沒內建的 assets/ 檔 → 線上那份 ----
  var ORIGIN = location.origin, BUNDLED = {};
  for (var i = 0; i < CFG.bundled.length; i++) BUNDLED[CFG.bundled[i]] = 1;
  function toURL(x) { try { return new URL(typeof x === 'string' ? x : x instanceof URL ? x.href : x.url, location.href); } catch (e) { return null; } }
  function relOf(u) { return decodeURIComponent(u.pathname.replace(/^\/+/, '')); }
  function remoteFor(u) {   // 回傳線上網址；不需要轉（App 裡有、或不是自家檔）→ null
    if (!u || u.origin !== ORIGIN) return null;
    var p = relOf(u);
    if (p.indexOf('assets/') !== 0 || BUNDLED[p]) return null;
    return CFG.remote + p + u.search;
  }
  function isBundled(u) { return !!u && u.origin === ORIGIN && !!BUNDLED[relOf(u) || 'index.html']; }
  function isOwn(u) { return !!u && u.origin === ORIGIN && !remoteFor(u); }   // 自家網址、而且不是要去線上抓的
  var ofetch = W.fetch.bind(W);
  W.fetch = function (input, init) {
    var u = toURL(input), r = remoteFor(u);
    if (r) {
      if (typeof input !== 'string' && !(input instanceof URL)) { try { return ofetch(new Request(r, input), init); } catch (e) {} }
      return ofetch(r, init);
    }
    return ofetch(input, init);
  };
  W.__runeRemoteFor = function (x) { return remoteFor(toURL(x)); };   // 測試用

  // ---- 4. 存放 ----
  // 檔名：網址的路徑＋查詢字串，非英數字元寫成 ~XX（不能用 %：convertFileSrc／app:// 的網址會被解碼，路徑就錯了）
  var enc = function (u) { return (u.pathname.replace(/^\/+/, '') + u.search).replace(/[^A-Za-z0-9._-]/g, function (c) { return '~' + ('0' + c.charCodeAt(0).toString(16).toUpperCase()).slice(-2); }); };
  var dec = function (n) { return ORIGIN + '/' + n.replace(/~([0-9A-F]{2})/g, function (_, h) { return String.fromCharCode(parseInt(h, 16)); }); };
  var GLB = { 'content-type': 'model/gltf-binary' };

  // 後端：has(name, key)→size|0、url(name, key)→可 fetch 的網址、put(name, key, ArrayBuffer)、list(name)→[key]、del(name, key)
  var BE = null;
  if (PLATFORM === 'ios' || PLATFORM === 'android') {
    var FS = null;
    try { FS = CAP.Plugins && CAP.Plugins.Filesystem ? CAP.Plugins.Filesystem : CAP.registerPlugin('Filesystem'); } catch (e) { FS = null; }
    var DIR = 'CACHE';   // Library/Caches：可以重新下載的內容放這裡（App Store 規定不要放進 iCloud 備份）
    var b64 = function (buf) { var a = new Uint8Array(buf), s = '', CH = 0x8000; for (var k = 0; k < a.length; k += CH) s += String.fromCharCode.apply(null, a.subarray(k, k + CH)); return btoa(s); };
    if (FS) BE = {
      has: function (n, k) { return FS.stat({ path: n + '/' + k, directory: DIR }).then(function (st) { return (st && st.size) || 0; }, function () { return 0; }); },
      url: function (n, k) { return FS.getUri({ path: n + '/' + k, directory: DIR }).then(function (g) { return CAP.convertFileSrc(g.uri); }); },
      put: function (n, k, buf) {
        var p = n + '/' + k, tmp = p + '.part';
        return FS.writeFile({ path: tmp, data: b64(buf), directory: DIR, recursive: true })
          .then(function () { return FS.deleteFile({ path: p, directory: DIR }).catch(function () {}); })
          .then(function () { return FS.rename({ from: tmp, to: p, directory: DIR, toDirectory: DIR }); });
      },
      list: function (n) { return FS.readdir({ path: n, directory: DIR }).then(function (r) { return (r.files || []).map(function (f) { return typeof f === 'string' ? f : f.name; }); }, function () { return []; }); },
      del: function (n, k) { return FS.deleteFile({ path: n + '/' + k, directory: DIR }).then(function () { return true; }, function () { return false; }); },
    };
  } else if (PLATFORM === 'desktop' && EL && EL.store) {
    var S = EL.store;
    BE = {
      has: function (n, k) { return S.has(n, k); },
      url: function (n, k) { return Promise.resolve(ORIGIN + '/__store/' + n + '/' + k); },
      put: function (n, k, buf) { return S.put(n, k, buf); },
      list: function (n) { return S.list(n); },
      del: function (n, k) { return S.del(n, k); },
    };
  }
  function storeCache(name) {   // 用後端做的「像 Cache 的東西」（只實作 lod.js 用到的 match／put／keys／delete）
    return {
      match: function (req) {
        var u = toURL(req); if (!u) return Promise.resolve(undefined);
        var k = enc(u);
        return BE.has(name, k).then(function (size) {
          if (!size) return undefined;
          return BE.url(name, k).then(function (x) { return ofetch(x); }).then(function (r) { return r.ok ? new Response(r.body, { headers: { 'content-type': GLB['content-type'], 'content-length': String(size) } }) : undefined; });
        }).catch(function () { return undefined; });
      },
      put: function (req, resp) { var u = toURL(req); if (!u) return Promise.resolve(); return resp.arrayBuffer().then(function (buf) { return BE.put(name, enc(u), buf); }); },
      keys: function () { return BE.list(name).then(function (ks) { return ks.filter(function (n) { return !/\.part$/.test(n); }).map(function (n) { return new Request(dec(n)); }); }); },
      'delete': function (req) { var u = toURL(req); return u ? BE.del(name, enc(u)) : Promise.resolve(false); },
    };
  }
  var NONE = { match: function () { return Promise.resolve(undefined); }, put: function () { return Promise.resolve(); }, keys: function () { return Promise.resolve([]); }, 'delete': function () { return Promise.resolve(false); } };
  // 包一層：App 內建的檔＝已經有（直接讀 App 裡那份）、不重複存；不是內建的自家檔（例如沒帶的 gesture_recognizer.task 原檔）＝沒有、不存
  function wrap(inner) {
    return {
      match: function (req, o) { var u = toURL(req); if (isBundled(u)) return ofetch(u.href).then(function (r) { return r.ok ? r : undefined; }, function () { return undefined; }); if (isOwn(u)) return Promise.resolve(undefined); return inner.match(req, o); },
      put: function (req, resp) { var u = toURL(req); if (isOwn(u)) return Promise.resolve(); return inner.put(req, resp); },
      keys: function () { return inner.keys(); },
      'delete': function (req) { return inner['delete'](req); },
      add: function (req) { var self = this; return fetch(req).then(function (r) { return self.put(req, r); }); },
      addAll: function (reqs) { var self = this; return Promise.all(reqs.map(function (q) { return self.add(q); })).then(function () {}); },
    };
  }
  var LOD = BE ? wrap(storeCache('rune-lod-v1')) : null;
  if (PLATFORM !== 'web') {
    var facade = {
      open: function (name) { return Promise.resolve(name === 'rune-lod-v1' && LOD ? LOD : wrap(NONE)); },
      match: function (req, o) { return (LOD || wrap(NONE)).match(req, o); },
      has: function (n) { return Promise.resolve(n === 'rune-lod-v1' && !!LOD); },
      keys: function () { return Promise.resolve(LOD ? ['rune-lod-v1'] : []); },
      'delete': function () { return Promise.resolve(false); },
    };
    try { Object.defineProperty(W, 'caches', { value: facade, configurable: true, writable: true }); } catch (e) {}
    if (!W.isSecureContext) { try { Object.defineProperty(W, 'isSecureContext', { value: true, configurable: true }); } catch (e) {} }
  }
})();
