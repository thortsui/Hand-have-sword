// 符文劍：加入主畫面（PWA）用的離線快取
// - 遊戲頁：每次先抓新版（3 秒抓不到、或沒網路，就用手機裡存的那份）→ 更新照樣會進來
// - 版本檢查（網址帶 ?check=）：完全不攔、不存。遊戲頁只讀到版本號就中斷下載；以前這裡會在背景把整頁（約 360 KB）抓完存起來，開頁 5 秒一次、之後每 2 分鐘一次
// - three.js、MediaPipe 辨識程式（cdn.jsdelivr.net，網址有版本號、內容不會變）：存一次之後直接從手機讀
// - 網址帶版本號（?v=版本）的自家檔案——特效模組（含 fx3d/classic/）、怪物模型 GLB、方向模型 JSON、連機模組、技能表手勢動畫 WebP：存一次之後直接從手機讀，不再每次問伺服器；
//   換版＝新網址，自然抓新檔，同一個檔案的舊版本順手刪掉。保險：存進來滿 15 分鐘後的下一次使用，會在背景跟伺服器再確認一次（只做這一次），
//   避免「剛上版那幾分鐘 CDN 還在給舊檔」的內容被當成新版一直留著
// - 沒帶版本號的特效模組（舊版特效 old/…、模組互相引用）：有網路抓新版，沒網路用存的
// - 手勢模型（8.4 MB）由遊戲頁自己存在 Cache Storage（rune-mp-v1），這裡不重複存
const VER = 'rune-app-v3';   // 快取格式有改就加號：舊的（rune-app-v1）在 activate 時整個刪掉
const CORE = ['./', './manifest.webmanifest', './icon-192.png', './icon-512.png', './icon-maskable-192.png', './icon-maskable-512.png', './apple-touch-icon.png'];   // V0.2.1 換新圖示：圖示和 manifest 是「存過就直接用」，所以快取名稱加號（v2 → v3），舊的那批才會換掉
// 第一次打開時 Service Worker 還沒接手，遊戲已經載入的檔案不會經過這裡 → 安裝時先把它們存好（一個失敗不影響其他）
const CDN = ['https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js', 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14',
  'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm/vision_wasm_internal.js', 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm/vision_wasm_internal.wasm'];
// V0.1.39：已經有舊版在運作時不中途接手（不 skipWaiting）。V0.1.38 換版時 iPhone 上舊版正在幫頁面下載的檔案被中斷，跳出「檔案載入失敗」；
//   現在等用到舊版的頁面都關掉，新版才啟用。遊戲頁本身每次都先抓網路上的新版，不受影響。第一次安裝（沒有舊版）照舊馬上啟用
self.addEventListener('install', e => {
  e.waitUntil(caches.open(VER).then(c => Promise.all([...CORE, ...CDN].map(u => c.match(u).then(h => h || c.add(u)).catch(() => {})))).then(() => (self.registration.active ? null : self.skipWaiting())));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('rune-app-') && k !== VER).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
const isPage = (req, url) => req.mode === 'navigate' || (url.origin === location.origin && /\/(index\.html)?$/.test(url.pathname));
async function pageFirst(req) {
  const c = await caches.open(VER), key = new URL(req.url); key.search = ''; key.hash = '';   // 每一頁各存各的（主頁、old/V0.1.26/ 舊版頁不會互相蓋掉）；網址參數不算
  // 一律跟伺服器確認是不是最新（不吃瀏覽器的舊快取）；抓回來一律存起來。3 秒還沒回來才先用存的那份（新版仍會在背景存好）
  const net = fetch(req.url, { cache: 'no-cache' }).then(r => { if (r && r.ok) c.put(key.href, r.clone()).catch(() => {}); return r; });
  net.catch(() => {});
  try {
    const first = await Promise.race([net, new Promise(ok => setTimeout(() => ok(null), 3000))]);
    if (first && first.ok) return first;
  } catch (e) {}
  const hit = (await c.match(key.href)) || (await c.match(req, { ignoreSearch: true }));
  if (hit) return hit;
  try { return await net; } catch (e) { return Response.error(); }
}
async function cacheFirst(req) {
  const c = await caches.open(VER), hit = await c.match(req);
  if (hit) return hit;
  const net = await fetch(req);
  if (net && (net.ok || net.type === 'opaque')) c.put(req, net.clone()).catch(() => {});
  return net;
}
// 帶版本號的自家檔案：有存就直接用。存的時候記下時間（x-rune-t）；「跟伺服器確認過」的記 x-rune-ok
const CONFIRM_MS = 15 * 60000;
async function verStore(c, url, r, ok) {
  const h = new Headers(r.headers); h.delete('content-encoding'); h.delete('content-length'); h.delete('x-rune-ok'); h.set('x-rune-t', String(Date.now())); if (ok) h.set('x-rune-ok', '1');
  await c.put(url, new Response(await r.arrayBuffer(), { status: 200, headers: h }));
  const u = new URL(url); for (const k of await c.keys()) { const q = new URL(k.url); if (q.origin === u.origin && q.pathname === u.pathname && q.search !== u.search && q.searchParams.has('v')) c.delete(k); }   // 同一個檔案的舊版本
}
async function verFirst(e, req) {
  const c = await caches.open(VER), url = req.url, hit = await c.match(url);
  if (hit) {
    if (!hit.headers.get('x-rune-ok') && Date.now() - (+hit.headers.get('x-rune-t') || 0) > CONFIRM_MS)
      e.waitUntil(fetch(url, { cache: 'no-cache' }).then(r => (r && r.ok ? verStore(c, url, r, true) : null)).catch(() => {}));
    return hit;
  }
  try {
    const net = await fetch(req);
    if (net && net.ok) e.waitUntil(verStore(c, url, net.clone(), false).catch(() => {}));
    return net;
  } catch (er) { return (await c.match(req, { ignoreSearch: true })) || Response.error(); }   // 沒網路又沒存過這一版：退而求其次用存著的舊版
}
async function netFirst(req) {
  const c = await caches.open(VER);
  // 抓新版（不吃瀏覽器的舊快取）；抓回來一律存起來。3 秒還沒回來：有存過就先用存的（新版仍會在背景存好，下次就是新的）；沒存過就繼續等網路
  const net = fetch(req, { cache: 'no-cache' }).then(r => { if (r && r.ok) c.put(req, r.clone()).catch(() => {}); return r; });
  net.catch(() => {});
  try {
    const first = await Promise.race([net, new Promise(ok => setTimeout(() => ok(null), 3000))]);
    if (first && first.ok) return first;
  } catch (e) {}
  const hit = (await c.match(req)) || (await c.match(req, { ignoreSearch: true }));   // 先找同一版；沒有才退而求其次用舊版
  if (hit) return hit;
  try { return await net; } catch (e) { return Response.error(); }
}
const isVer = url => url.origin === location.origin && url.searchParams.has('v') && /\.(js|json|glb|webp|m4a|mp3)$/.test(url.pathname);   // V0.3.24：加 webp（技能表的 3D 手勢動畫 assets/ui/gesture_anim/）
self.addEventListener('fetch', e => {
  const req = e.request; if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.searchParams.has('sim')) return;   // 測試模式不經過快取
  if (url.searchParams.has('check')) return;   // 版本檢查：直接走網路、不存（遊戲頁讀到版本號就中斷）
  if (isPage(req, url)) { e.respondWith(pageFirst(req)); return; }
  if (url.hostname === 'cdn.jsdelivr.net' && /@\d/.test(url.pathname)) { e.respondWith(cacheFirst(req)); return; }
  if (url.origin === location.origin && /\.(png|webmanifest)$/.test(url.pathname)) { e.respondWith(cacheFirst(req)); return; }
  if (isVer(url)) { e.respondWith(verFirst(e, req)); return; }   // 帶版本號的模組、模型：存過就直接用
  if (url.origin === location.origin && /\/fx3d\/(?:[\w.-]+\/)*[\w.-]+\.js$/.test(url.pathname)) { e.respondWith(netFirst(req)); return; }   // 沒帶版本號的 3D 特效模組（含子資料夾）：有網路抓新版，沒網路用存的
});
// 第一次打開時這裡還沒接手，遊戲已經載入的模組、怪物模型沒經過上面 → 遊戲頁把它載入過的帶版本號網址傳過來，這裡補存（剛載過，多半直接從瀏覽器快取拿，不用再下載）
self.addEventListener('message', e => {
  const d = e.data; if (!d || d.t !== 'keep' || !Array.isArray(d.urls)) return;
  e.waitUntil(caches.open(VER).then(async c => { for (const u of d.urls.slice(0, 200)) { try { const url = new URL(u); if (!isVer(url) || (await c.match(u))) continue; const r = await fetch(u); if (r && r.ok) await verStore(c, u, r, false); } catch (er) {} } }));
});
