// 符文劍：加入主畫面（PWA）用的離線快取
// - 遊戲頁：每次先抓新版（3 秒抓不到、或沒網路，就用手機裡存的那份）→ 更新照樣會進來
// - three.js、MediaPipe 辨識程式（cdn.jsdelivr.net，網址有版本號、內容不會變）：存一次之後直接從手機讀
// - 手勢模型（8.4 MB）由遊戲頁自己存在 Cache Storage（rune-mp-v1），這裡不重複存
const VER = 'rune-app-v1';
const CORE = ['./', './manifest.webmanifest', './icon-192.png', './icon-512.png', './apple-touch-icon.png'];
// 第一次打開時 Service Worker 還沒接手，遊戲已經載入的檔案不會經過這裡 → 安裝時先把它們存好（一個失敗不影響其他）
const CDN = ['https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js', 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14',
  'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm/vision_wasm_internal.js', 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm/vision_wasm_internal.wasm'];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(VER).then(c => Promise.all([...CORE, ...CDN].map(u => c.match(u).then(h => h || c.add(u)).catch(() => {})))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('rune-app-') && k !== VER).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
const isPage = (req, url) => req.mode === 'navigate' || (url.origin === location.origin && /\/(index\.html)?$/.test(url.pathname));
async function pageFirst(req) {
  const c = await caches.open(VER);
  try {
    const net = await Promise.race([fetch(req), new Promise((_, rj) => setTimeout(() => rj(new Error('timeout')), 3000))]);
    if (net && net.ok) c.put('./', net.clone());
    return net;
  } catch (e) {
    return (await c.match('./')) || (await c.match(req, { ignoreSearch: true })) || Response.error();
  }
}
async function cacheFirst(req) {
  const c = await caches.open(VER), hit = await c.match(req);
  if (hit) return hit;
  const net = await fetch(req);
  if (net && (net.ok || net.type === 'opaque')) c.put(req, net.clone()).catch(() => {});
  return net;
}
async function netFirst(req) {
  const c = await caches.open(VER);
  try {
    const net = await Promise.race([fetch(req), new Promise((_, rj) => setTimeout(() => rj(new Error('timeout')), 3000))]);
    if (net && net.ok) c.put(req, net.clone()).catch(() => {});
    return net;
  } catch (e) { return (await c.match(req, { ignoreSearch: true })) || Response.error(); }
}
self.addEventListener('fetch', e => {
  const req = e.request; if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.searchParams.has('sim')) return;   // 測試模式不經過快取
  if (isPage(req, url)) { e.respondWith(pageFirst(req)); return; }
  if (url.hostname === 'cdn.jsdelivr.net' && /@\d/.test(url.pathname)) { e.respondWith(cacheFirst(req)); return; }
  if (url.origin === location.origin && /\.(png|webmanifest)$/.test(url.pathname)) { e.respondWith(cacheFirst(req)); return; }
  if (url.origin === location.origin && /\/fx3d\/[\w-]+\.js$/.test(url.pathname)) { e.respondWith(netFirst(req)); return; }   // 3D 特效模組：有網路抓新版，沒網路用存的
});
