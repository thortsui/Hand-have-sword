// fx3d/lod.js — 模型畫質等級（V0.3.10）：低／中／高／極高 → 載哪個模型檔；下載、快取
// 使用者：「開始畫面左下角加畫質設定，畫質越高載入的模型面數越多」「預設＝低；一開始只下載低的模型，選中／高／極高才額外下載那一級，
//   顯示總大小＋進度條，下載完存進快取，下次不用再下載」
// 檔案（assets/models/src_lod/make_lods.py 產生；清單 assets/models/lods.json 含大小和內容雜湊）：
//   低 <name>_l.glb　中 <name>_m.glb　高 <name>.glb（原檔）　極高 <name>_u.glb
//   某一級沒有檔案就退回：低→中→高、中→高、極高→高（一定載得到原檔）
//   人物例外：低／中＝動漫版 <id>_toon_l／_toon_m（make_toon_lod.py；lods.json 直接寫檔名，這裡不用改），高／極高＝寫實
// 快取：頁面自己管的 Cache Storage「rune-lod-v1」（跟手勢模型 rune-mp-v1 同一種做法；Service Worker 不經手，V0.1.39「SW 不中途接手」照舊）。
//   網址帶 ?h=<內容雜湊>：模型換了雜湊就變 → 自動抓新檔；舊檔在 prune() 時刪掉。sw.js 只攔帶 ?v= 的檔，?h= 直接走網路，不會存兩份。
// 匯出：
//   LEVELS、LEVEL_NAME、level()（目前套用的等級：網址 ?q= ＞ SETTINGS.quality ＞ 'low'）
//   ready：清單載好的 Promise（載不到 → 清單空的，一律用原檔名，遊戲照常）
//   getGlb(key[, lv]) → Promise<ArrayBuffer>：key＝相對 assets/models 的路徑、不含副檔名（'chars/01-hero'、'bat'、'street/street'）
//   need(lv) → Promise<{ files, bytes }>：切到這一級還要下載哪些（快取裡已經有的不算）
//   download(lv, onProg(done, total), signal) → Promise：下載到快取（一次 3 個）；中斷／失敗會丟錯，已經下載完的檔留在快取（重試只抓剩下的）
//   prune()：刪掉快取裡不在清單上的舊檔
const BASE = new URL('../assets/models/', import.meta.url).href;
const VQ = new URL(import.meta.url).search;
const CACHE = 'rune-lod-v1';
export const LEVELS = ['low', 'mid', 'high', 'ultra'];
export const LEVEL_NAME = { low: '低', mid: '中', high: '高', ultra: '極高' };
const ORDER = { low: ['l', 'm', 'h'], mid: ['m', 'h'], high: ['h'], ultra: ['u', 'h'] };   // 檔案不存在時往下一個退

export function level() {
  try { const q = new URLSearchParams(location.search).get('q'); if (LEVELS.includes(q)) return q; } catch (e) {}
  const s = globalThis.SETTINGS && globalThis.SETTINGS.quality;
  return LEVELS.includes(s) ? s : 'low';
}

let MAN = {};
export const ready = fetch(BASE + 'lods.json' + VQ).then(r => (r.ok ? r.json() : {})).then(j => { MAN = (j && j.models) || {}; }).catch(e => { console.warn('lods.json 載入失敗，模型一律用原檔', e); MAN = {}; });

// key 在這一級實際要載的檔：{ url, bytes }；清單裡沒有這個模型 → 原檔名（舊行為）
function pick(key, lv) {
  const ent = MAN[key];
  if (ent) for (const k of ORDER[lv] || ORDER.low) if (ent[k]) return { url: BASE + ent[k][0] + '?h=' + ent[k][2], bytes: ent[k][1] };
  return { url: BASE + key + '.glb' + VQ, bytes: 0 };
}
const cacheOpen = () => (globalThis.caches && globalThis.isSecureContext ? caches.open(CACHE).catch(() => null) : Promise.resolve(null));

async function fetchBuf(url, onBytes, signal) {
  const r = await fetch(url, { signal });
  if (!r.ok) throw new Error('HTTP ' + r.status + ' ' + url);
  if (!onBytes || !r.body || !r.body.getReader) { const b = await r.arrayBuffer(); if (onBytes) onBytes(b.byteLength); return b; }
  const rd = r.body.getReader(), parts = []; let n = 0;
  for (;;) { const { done, value } = await rd.read(); if (done) break; parts.push(value); n += value.byteLength; onBytes(value.byteLength); }
  const out = new Uint8Array(n); let o = 0; for (const p of parts) { out.set(p, o); o += p.byteLength; }
  return out.buffer;
}
async function store(c, url, buf) { if (c) try { await c.put(url, new Response(buf, { headers: { 'content-type': 'model/gltf-binary' } })); } catch (e) {} }

// ---------- V0.3.14 手機貼圖上限（修「切到高／極高畫質後直接當掉」）----------
// 原因（docs/experiments/QUALITY_SWITCH_CRASH.md）：高／極高的寫實人物每個有 17～21 張貼圖、主角 9 張 2048²，
//   開場就載商店街＋6 個人物＝187.5 百萬像素 → 顯示卡貼圖 750 MB（不含 mipmap，實測），瀏覽器還另外留一份解碼後的圖；
//   iPhone Safari 一個分頁大約 1～1.5 GB 就會被系統砍掉（畫面閃一下重新載入／當掉）。低＝22 MB、中＝126 MB 所以沒事。
// 做法：手機（iPhone／Android／iPad）在高／極高時，模型裡太大的貼圖先縮小再交給 three.js：主角最長邊 1024、其他（NPC、街道、怪物）512
//   → 開場貼圖 750 → 約 230 MB。縮好的 .glb 存進同一個快取（網址後面加 &tc=<上限>），下次直接讀，不用再縮。
//   一次只縮一張（解碼後馬上釋放），不會因為縮圖本身吃爆記憶體；有透明度的 PNG（頭髮片、睫毛）不縮，避免邊緣發黑。
//   電腦不縮（記憶體夠）。網址 ?texcap=0 關掉、?texcap=1024 指定上限（測試用）。
const UA = (globalThis.navigator && navigator.userAgent) || '';
const QS = (() => { try { return new URLSearchParams(location.search); } catch (e) { return new URLSearchParams(); } })();
export const PHONE = QS.has('mobile') || /Android|iPhone|iPad|iPod|Mobile/i.test(UA) || (/Macintosh/.test(UA) && (globalThis.navigator && navigator.maxTouchPoints > 1));
export function texCap(key, lv = level()) {
  const q = QS.get('texcap');
  if (q !== null) { const n = +q; return n > 0 ? n : 0; }
  if (!PHONE || (lv !== 'high' && lv !== 'ultra')) return 0;
  return key === 'chars/01-hero' ? 1024 : 512;
}
function imgInfo(d, mime) {   // 從檔頭讀寬高（不用解碼）；alpha＝PNG 有透明通道
  try {
    if (d[0] === 0x89 && d[1] === 0x50) { const v = new DataView(d.buffer, d.byteOffset, d.byteLength); return { w: v.getUint32(16), h: v.getUint32(20), alpha: d[25] === 4 || d[25] === 6, png: true }; }
    if (d[0] === 0xff && d[1] === 0xd8) { let i = 2; while (i + 9 < d.length) { if (d[i] !== 0xff) { i++; continue; } const m = d[i + 1], L = (d[i + 2] << 8) | d[i + 3]; if (m >= 0xc0 && m <= 0xc3) return { h: (d[i + 5] << 8) | d[i + 6], w: (d[i + 7] << 8) | d[i + 8], alpha: false, png: false }; i += 2 + L; } }
  } catch (e) {}
  return null;   // webp 等：不動
}
function mkCanvas(w, h) { if (globalThis.OffscreenCanvas) return new OffscreenCanvas(w, h); const c = document.createElement('canvas'); c.width = w; c.height = h; return c; }
const toBlob = (cv, type, q) => (cv.convertToBlob ? cv.convertToBlob({ type, quality: q }) : new Promise((ok, no) => cv.toBlob(b => (b ? ok(b) : no(new Error('toBlob'))), type, q)));
async function shrinkImg(bytes, mime, info, cap) {
  let bmp = await createImageBitmap(new Blob([bytes], { type: mime }), { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
  let w = info.w, h = info.h, src = bmp;
  const tw = Math.max(1, Math.round(w * cap / Math.max(w, h))), th = Math.max(1, Math.round(h * cap / Math.max(w, h)));
  let cv = null;
  while (w > tw || h > th) {   // 每次最多縮一半（一次縮 4 倍會有鋸齒）
    const nw = Math.max(tw, Math.ceil(w / 2)), nh = Math.max(th, Math.ceil(h / 2));
    const c2 = mkCanvas(nw, nh), g = c2.getContext('2d'); g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high'; g.drawImage(src, 0, 0, nw, nh);
    if (src.close) src.close(); else if (src.width) { src.width = src.height = 0; }
    src = cv = c2; w = nw; h = nh;
  }
  const out = await toBlob(cv, info.png ? 'image/png' : 'image/jpeg', 0.9);
  if (cv.width && !cv.convertToBlob) cv.width = cv.height = 0;
  return { bytes: new Uint8Array(await out.arrayBuffer()), mime: info.png ? 'image/png' : 'image/jpeg' };
}
// 改寫 .glb：太大的內嵌貼圖換成縮小版，其他 bufferView 原樣照抄（4 位元組對齊）；格式不認得就原樣回傳
async function capGlb(buf, cap) {
  const dv = new DataView(buf); if (dv.getUint32(0, true) !== 0x46546c67) return buf;
  const jl = dv.getUint32(12, true); if (dv.getUint32(16, true) !== 0x4e4f534a) return buf;
  const J = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 20, jl)));
  const bo = 20 + jl; if (bo + 8 > buf.byteLength || dv.getUint32(bo + 4, true) !== 0x004e4942) return buf;
  const bin = new Uint8Array(buf, bo + 8, dv.getUint32(bo, true));
  if (!J.images || !J.bufferViews || (J.buffers || []).length !== 1) return buf;
  const repl = new Map(); let n = 0;
  for (const im of J.images) {
    if (im.bufferView === undefined || repl.has(im.bufferView)) continue;
    const v = J.bufferViews[im.bufferView], d = bin.subarray(v.byteOffset || 0, (v.byteOffset || 0) + v.byteLength), info = imgInfo(d, im.mimeType);
    if (!info || info.alpha || Math.max(info.w, info.h) <= cap) continue;
    const r = await shrinkImg(d, im.mimeType || (info.png ? 'image/png' : 'image/jpeg'), info, cap);
    if (r.bytes.byteLength >= d.byteLength && r.mime === im.mimeType) { /* 縮完反而變大（很少見）：還是用縮小版，省的是顯示卡記憶體不是檔案大小 */ }
    repl.set(im.bufferView, r); im.mimeType = r.mime; n++;
  }
  if (!n) return buf;
  const parts = []; let off = 0;
  J.bufferViews.forEach((v, i) => { const d = repl.has(i) ? repl.get(i).bytes : bin.subarray(v.byteOffset || 0, (v.byteOffset || 0) + v.byteLength); off = (off + 3) & ~3; parts.push([off, d]); v.byteOffset = off; v.byteLength = d.byteLength; off += d.byteLength; });
  const binLen = (off + 3) & ~3; J.buffers[0].byteLength = binLen;
  let js = new TextEncoder().encode(JSON.stringify(J)); const jsLen = (js.byteLength + 3) & ~3;
  const out = new Uint8Array(12 + 8 + jsLen + 8 + binLen), odv = new DataView(out.buffer);
  odv.setUint32(0, 0x46546c67, true); odv.setUint32(4, 2, true); odv.setUint32(8, out.byteLength, true);
  odv.setUint32(12, jsLen, true); odv.setUint32(16, 0x4e4f534a, true); out.set(js, 20); for (let i = 20 + js.byteLength; i < 20 + jsLen; i++) out[i] = 0x20;
  const b0 = 20 + jsLen; odv.setUint32(b0, binLen, true); odv.setUint32(b0 + 4, 0x004e4942, true);
  for (const [o, d] of parts) out.set(d, b0 + 8 + o);
  return out.buffer;
}
let capQ = Promise.resolve();   // 縮圖排隊：一次只處理一個模型（同時 7 個人物＋街道一起縮會把記憶體尖峰疊起來）
const capOnce = (buf, cap) => { const p = capQ.then(() => capGlb(buf, cap)); capQ = p.catch(() => {}); return p; };

// 遊戲載模型都走這裡：快取有就直接用；沒有就下載、順手存起來（低那一級第一次載入後也不用再下載）
//   V0.3.14 手機的高／極高：先找縮好貼圖的版本（&tc=）；沒有就拿原檔縮一次、存起來
export async function getGlb(key, lv = level()) {
  await ready;
  const { url } = pick(key, lv), c = await cacheOpen(), cap = texCap(key, lv), curl = cap ? url + (url.includes('?') ? '&' : '?') + 'tc=' + cap : url;
  if (c && cap) try { const h = await c.match(curl); if (h) return await h.arrayBuffer(); } catch (e) {}
  let buf = null;
  if (c) try { const h = await c.match(url); if (h) buf = await h.arrayBuffer(); } catch (e) {}
  if (!buf) { buf = await fetchBuf(url); if (c && url.includes('?h=')) store(c, url, buf.slice(0)); }
  if (!cap) return buf;
  try { const out = await capOnce(buf, cap); if (out !== buf && c && url.includes('?h=')) store(c, curl, out.slice(0)); return out; }
  catch (e) { console.warn('貼圖縮小失敗，改用原檔', key, e); return buf; }
}

export async function need(lv) {
  await ready;
  const c = await cacheOpen(), files = [];
  const seen = new Set();
  for (const key of Object.keys(MAN)) {
    const f = pick(key, lv); if (seen.has(f.url)) continue; seen.add(f.url);
    if (c) { try { if (await c.match(f.url)) continue; } catch (e) {} }
    files.push(f);
  }
  return { files, bytes: files.reduce((s, f) => s + f.bytes, 0) };
}

export async function download(lv, onProg, signal) {
  const { files, bytes } = await need(lv);
  const c = await cacheOpen();
  if (!c) throw new Error('這個瀏覽器不能存快取（請用 https 開啟）');
  let done = 0, i = 0, dead = false;
  // V0.3.10 整合修正：一個檔失敗後 Promise.all 立刻丟錯（畫面顯示「下載失敗／重試」），但另外兩條還在下載的會繼續回報進度，
  //   把失敗訊息蓋回「下載中 49.3 / 55.2 MB」（DGX 測試抓到）→ 失敗後不再回報進度、不再開新檔；已經在下載的照樣下完存進快取（重試只抓剩下的）
  const prog = (d, t) => { if (!dead && onProg) onProg(d, t); };
  prog(0, bytes);
  const worker = async () => {
    while (!dead && i < files.length) {
      const f = files[i++];
      let got = 0;
      try {
        const buf = await fetchBuf(f.url, n => { got += n; done += n; prog(Math.min(done, bytes), bytes); }, signal);
        await c.put(f.url, new Response(buf, { headers: { 'content-type': 'model/gltf-binary' } }));
      } catch (e) { done -= got; dead = true; throw e; }
    }
  };
  await Promise.all([worker(), worker(), worker()]);
  prog(bytes, bytes);
}

export async function prune() {
  await ready;
  const c = await cacheOpen(); if (!c || !Object.keys(MAN).length) return;
  const ok = new Set();
  for (const ent of Object.values(MAN)) for (const k of Object.keys(ent)) ok.add(BASE + ent[k][0] + '?h=' + ent[k][2]);
  try { for (const r of await c.keys()) if (!ok.has(r.url.replace(/&tc=\d+$/, ''))) await c.delete(r); } catch (e) {}   // &tc＝手機縮好貼圖的版本，原檔還在清單上就留著
}
