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

// 遊戲載模型都走這裡：快取有就直接用；沒有就下載、順手存起來（低那一級第一次載入後也不用再下載）
export async function getGlb(key, lv = level()) {
  await ready;
  const { url } = pick(key, lv), c = await cacheOpen();
  if (c) try { const h = await c.match(url); if (h) return await h.arrayBuffer(); } catch (e) {}
  const buf = await fetchBuf(url);
  if (c && url.includes('?h=')) store(c, url, buf.slice(0));
  return buf;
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
  try { for (const r of await c.keys()) if (!ok.has(r.url)) await c.delete(r); } catch (e) {}
}
