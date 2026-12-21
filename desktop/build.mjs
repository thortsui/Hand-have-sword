// 手出法隨 電腦下載版建置：repo 根目錄的遊戲檔 → desktop/game/（electron-builder 再把它放進安裝檔的 resources/game/）
// 用法（在 desktop/ 底下）：node build.mjs            → 建 game/
//                          node build.mjs --check    → 只檢查清單（不複製、不下載），印出大小
// 原則：
//   - 遊戲檔「原樣複製」，一個字都不改寫（跟 app/build.mjs 的做法不同：那邊是複製時用正規表示式改寫網址）。
//     外部 CDN 的檔下載一份放在 game/__vendor/<網域>/<路徑>，由主程序在網路層把請求導過去（main/main.cjs 的 webRequest）。
//   - 四級畫質的模型全部內建（assets/models/lods.json 的 l／m／h／u）；手機才用的 KTX2 版（hk／uk）不帶。
//   - 只帶遊戲真的會讀的檔：概念圖、建模原始檔（src_*）、實驗模型（bench）、預覽圖都不帶。
//     清單有沒有漏，用 test/trace-assets.cjs 實際跑過所有模式 × 四級畫質來驗證。
//   - 下載過的外部檔存在 desktop/.cache/vendor/（不進 git），之後建置不用再下載。
import { promises as fs, existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { gunzipSync } from 'node:zlib';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
const OUT = path.join(HERE, 'game');
const VCACHE = path.join(HERE, '.cache', 'vendor');
const CHECK = process.argv.includes('--check');
const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36';   // Google 字型要看到新瀏覽器才給 woff2＋分片

// ---------- 遊戲檔 ----------
const ROOT_FILES = ['index.html', 'net.js', 'privacy.html', 'manifest.webmanifest', 'dir-model.json', 'handfix-model.json',
  'apple-touch-icon.png', 'icon-192.png', 'icon-512.png', 'icon-maskable-192.png', 'icon-maskable-512.png'];
// 整個資料夾（照 KEEP 過濾）
const ROOT_DIRS = [
  ['fx3d', '遊戲程式（fx3d）'],
  ['assets/forest', '貼圖／介面圖'],       // 連機城牆的石材貼圖
  ['assets/ui', '貼圖／介面圖'],           // 選畫質示意圖、模式示意圖、手勢動圖
  ['assets/music', '音樂'],
  ['old/V0.1.26', '舊版 V0.1.26（設定裡可以切回舊特效、開舊版）'],
];
// 其他單獨的檔（不在 lods.json 上、遊戲會讀的）
const EXTRA_FILES = ['assets/models/lods.json'];
// 設定「辨識模型」的新版／輕量版（V0.3.47）：index.html HM_FILE。遊戲先問快取有沒有 .task → 解壓後放進去，假的 caches 直接回這一份
const GZ_MODELS = ['assets/mp/gesture_recognizer_mini-Ab_r1-op.task', 'assets/mp/gesture_recognizer_mini-As_r2-op.task'];
const KEEP = /\.(js|mjs|json|html|css|wasm|glb|png|jpg|jpeg|webp|svg|m4a|mp3|ogg|wav|webmanifest|task|gz|tflite|woff2|ico)$/i;
const SKIP = /(^|\/)(__pycache__|\.DS_Store|Thumbs\.db|node_modules)(\/|$)/i;

// ---------- 外部檔：網址 → game/__vendor/<網域>/<路徑>（as：網址本身是資料夾時存成哪個檔名）----------
const VENDOR = [
  { url: 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js', cat: 'three.js' },
  { url: 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js', cat: 'three.js' },   // 舊版 V0.1.26 直接用這個（新版的 importmap 把它對到 min）
  { url: 'https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/loaders/GLTFLoader.js', cat: 'three.js' },
  { url: 'https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/utils/BufferGeometryUtils.js', cat: 'three.js' },
  { url: 'https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/utils/SkeletonUtils.js', cat: 'three.js' },
  // MediaPipe：套件網址本身是資料夾（CDN 會回主檔）→ 存成 __index.mjs
  { url: 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14', as: '__index.mjs', from: 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs', cat: 'MediaPipe 辨識程式＋模型' },
  { url: 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm/vision_wasm_internal.js', cat: 'MediaPipe 辨識程式＋模型' },
  { url: 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm/vision_wasm_internal.wasm', cat: 'MediaPipe 辨識程式＋模型' },
  // 不帶 vision_wasm_nosimd_internal.*（9.5 MB）：不支援 WebAssembly SIMD 才用，Electron 一定支援
  // 手勢模型原檔（8.4 MB）：遊戲先問「快取裡有沒有」→ 電腦版直接回這一份（不用再解壓 assets/mp/ 的 gzip 版，所以那一份不帶）
  { url: 'https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task', cat: 'MediaPipe 辨識程式＋模型' },
  // 手部模型：只有手勢辨識器建不起來時才用（備用）
  { url: 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task', cat: 'MediaPipe 辨識程式＋模型' },
  // 臉部偵測（用頭的大小推算手的距離）
  { url: 'https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite', cat: 'MediaPipe 辨識程式＋模型' },
  { url: 'https://cdn.jsdelivr.net/npm/@webxr-input-profiles/assets@1.0/dist/profiles/generic-hand/right.glb', cat: '其他（連機、備用手模型）' },
  { url: 'https://unpkg.com/peerjs@1.5.4/dist/peerjs.min.js', cat: '其他（連機、備用手模型）' },
  { url: 'https://unpkg.com/mqtt@5.10.1/dist/mqtt.min.js', cat: '其他（連機、備用手模型）' },
  { url: 'https://unpkg.com/qrcode-generator@1.4.4/qrcode.js', cat: '其他（連機、備用手模型）' },
];
// Google 字型（標題用的 Noto Serif TC）：CSS 原樣存，裡面每一個 woff2 分片也下載、各自對到本機檔（CSS 內容不用改）
const FONT_CSS = 'https://fonts.googleapis.com/css2?family=Noto+Serif+TC:wght@600;700&display=swap';

// 網址 → game/ 底下的相對路徑。查詢字串換成雜湊放進檔名：
//   Google 字型的分片網址只差在查詢字串裡一個字母的大小寫（…V5RaA／…V5Raa），Windows 和 macOS 的檔案系統預設不分大小寫，
//   直接拿查詢字串當檔名會互相蓋掉（第一版 108 個分片只剩 84 個，有些字會拿到別的分片 → 用系統字型顯示）。
function vendorRel(url, as) {
  const u = new URL(url);
  let p = '__vendor/' + u.host + u.pathname.replace(/\/+$/, '');
  if (as) p += '/' + as;
  if (u.search) p += '__' + createHash('sha1').update(u.search).digest('hex').slice(0, 16) + (u.host === 'fonts.googleapis.com' ? '.css' : u.host === 'fonts.gstatic.com' ? '.woff2' : '');
  return p;
}

const sizes = {}, files = new Map();   // rel → 位元組
const lower = new Map();   // 不分大小寫的檔名 → 原檔名（兩個檔只差大小寫＝在 Windows／macOS 會互蓋 → 建置失敗）
const add = (cat, rel, n) => { const k = rel.toLowerCase(), o = lower.get(k); if (o && o !== rel) throw new Error(`檔名只差大小寫，會互相蓋掉：${o} ／ ${rel}`); lower.set(k, rel);
  sizes[cat] = (sizes[cat] || 0) + n; files.set(rel, n); };
const MB = n => (n / 1e6).toFixed(1) + ' MB';

async function walk(dir, out = []) {
  for (const e of await fs.readdir(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name), rel = path.relative(ROOT, p).replace(/\\/g, '/');
    if (SKIP.test(rel)) continue;
    if (e.isDirectory()) await walk(p, out); else if (KEEP.test(e.name)) out.push(rel);
  }
  return out;
}
async function copy(rel, cat) {
  const src = path.join(ROOT, rel), st = await fs.stat(src);
  if (!CHECK) { const dst = path.join(OUT, rel); await fs.mkdir(path.dirname(dst), { recursive: true }); await fs.copyFile(src, dst); }
  add(cat, rel, st.size);
}
async function download(url, headers) {
  const key = vendorRel(url).replace(/^__vendor\//, ''), file = path.join(VCACHE, key);
  if (!existsSync(file)) {
    process.stdout.write('下載 ' + url.slice(0, 110) + ' … ');
    let b = null, err = null;
    for (let i = 0; i < 4 && !b; i++) {
      try { const r = await fetch(url, { headers }); if (!r.ok) throw new Error('HTTP ' + r.status); b = Buffer.from(await r.arrayBuffer()); if (b.length < 100) throw new Error('檔太小'); }
      catch (e) { err = e; b = null; await new Promise(ok => setTimeout(ok, 1500 * (i + 1))); }
    }
    if (!b) throw new Error('下載失敗 ' + url + '：' + (err && err.message));
    await fs.mkdir(path.dirname(file), { recursive: true });
    await fs.writeFile(file, b);
    console.log(MB(b.length));
  }
  return fs.readFile(file);
}
async function putVendor(map, url, data, cat, as) {
  const rel = vendorRel(url, as);
  if (!CHECK) { const dst = path.join(OUT, rel); await fs.mkdir(path.dirname(dst), { recursive: true }); await fs.writeFile(dst, data); }
  map[new URL(url).href] = rel;
  add(cat, rel, data.length);
}

async function main() {
  const t0 = Date.now();
  const index = await fs.readFile(path.join(ROOT, 'index.html'), 'utf8');
  const ver = (index.match(/const APP_VER = '([^']+)'/) || [])[1] || '';
  if (!/^V\d+\.\d+\.\d+/.test(ver)) throw new Error('index.html 找不到 APP_VER');
  if (!CHECK) { await fs.rm(OUT, { recursive: true, force: true }); await fs.mkdir(OUT, { recursive: true }); }

  // 1. 模型：lods.json 的低／中／高／極高
  const lods = JSON.parse(await fs.readFile(path.join(ROOT, 'assets/models/lods.json'), 'utf8'));
  const models = new Map();
  for (const ent of Object.values(lods.models)) for (const [k, cat] of [['l', '模型：低'], ['m', '模型：中'], ['h', '模型：高'], ['u', '模型：極高']]) if (ent[k] && !models.has(ent[k][0])) models.set(ent[k][0], cat);
  for (const [m, cat] of models) {
    if (!existsSync(path.join(ROOT, 'assets/models', m))) throw new Error('lods.json 列的檔不存在：' + m);
    await copy('assets/models/' + m, cat);
  }
  // 2. 程式、貼圖、音樂、舊版
  for (const [d, cat] of ROOT_DIRS) for (const rel of await walk(path.join(ROOT, d))) await copy(rel, cat);
  for (const f of ROOT_FILES) await copy(f, /\.png$/.test(f) ? '圖示' : '遊戲程式（其他）');
  for (const f of EXTRA_FILES) if (!files.has(f)) await copy(f, '遊戲程式（其他）');
  for (const f of GZ_MODELS) { const d = gunzipSync(await fs.readFile(path.join(ROOT, f + '.gz'))); if (!CHECK) { const dst = path.join(OUT, f); await fs.mkdir(path.dirname(dst), { recursive: true }); await fs.writeFile(dst, d); } add('MediaPipe 辨識程式＋模型', f, d.length); }
  const hm = [...index.matchAll(/'\.\/(assets\/mp\/[^']+\.task)'/g)].map(m => m[1]).filter(f => !GZ_MODELS.includes(f));
  if (hm.length) throw new Error('index.html 用到的辨識模型沒有打包（請加進 GZ_MODELS）：' + hm.join('、'));
  // 3. 外部檔
  const map = {};
  for (const v of VENDOR) {
    let data = await download(v.from || v.url);
    if (/\.m?js$/.test(v.as || v.url)) data = Buffer.from(data.toString('utf8').replace(/\n\/\/# sourceMappingURL=\S+\s*$/, '\n'));   // 不帶 source map（不然開發者工具會去連外找）
    await putVendor(map, v.url, data, v.cat, v.as);
  }
  const css = await download(FONT_CSS, { 'user-agent': UA });
  const fonts = [...new Set(css.toString('utf8').match(/https:\/\/fonts\.gstatic\.com\/[^)'"\s]+/g) || [])];
  if (fonts.length < 20) throw new Error('Google 字型 CSS 不對（只有 ' + fonts.length + ' 個字型檔）：可能被當成舊瀏覽器');
  await putVendor(map, FONT_CSS, css, '標題字型（Noto Serif TC）');
  for (const f of fonts) await putVendor(map, f, await download(f, { 'user-agent': UA }), '標題字型（Noto Serif TC）');
  const mapBuf = Buffer.from(JSON.stringify(map, null, 1));
  if (!CHECK) await fs.writeFile(path.join(OUT, '__vendor', 'map.json'), mapBuf);
  add('遊戲程式（其他）', '__vendor/map.json', mapBuf.length);

  // 4. 檢查：index.html／fx3d／net.js 裡寫死的外部網址都有對到（沒對到的會在執行時連外 → 離線就壞）
  const want = new Set();
  const scan = async rel => { const t = await fs.readFile(path.join(ROOT, rel), 'utf8'); for (const m of t.matchAll(/https:\/\/(?:cdn\.jsdelivr\.net|unpkg\.com|storage\.googleapis\.com|fonts\.googleapis\.com)\/[^'"`\s)<>]+/g)) want.add(m[0]); };
  await scan('index.html'); await scan('net.js'); for (const rel of await walk(path.join(ROOT, 'fx3d'))) if (/\.js$/.test(rel) && !rel.startsWith('fx3d/libs/')) await scan(rel);
  const miss = [...want].filter(u => { try { return !map[new URL(u.replace(/&amp;/g, '&')).href]; } catch (e) { return true; } });
  if (miss.length) throw new Error('遊戲程式裡有外部網址沒有內建（請加進 desktop/build.mjs 的 VENDOR）：\n  ' + miss.join('\n  '));

  // 5. 版本號同步到 package.json（V0.3.46 → 0.3.46）、圖示
  const sem = ver.replace(/^V/, '');
  if (!CHECK) {
    const pkgF = path.join(HERE, 'package.json'), pkg = JSON.parse(await fs.readFile(pkgF, 'utf8'));
    if (/^\d+\.\d+\.\d+$/.test(sem) && pkg.version !== sem) { pkg.version = sem; await fs.writeFile(pkgF, JSON.stringify(pkg, null, 2) + '\n'); console.log('package.json 版本 → ' + sem); }
    await fs.mkdir(path.join(HERE, 'build-res'), { recursive: true });
    await fs.copyFile(path.join(ROOT, 'icon-512.png'), path.join(HERE, 'build-res', 'icon.png'));
  }

  const total = [...files.values()].reduce((a, b) => a + b, 0);
  const rep = { version: ver, built: new Date().toISOString(), totalBytes: total, files: files.size, models: models.size, categories: Object.fromEntries(Object.entries(sizes).sort((a, b) => b[1] - a[1])) };
  if (!CHECK) {
    await fs.writeFile(path.join(OUT, '__files.json'), JSON.stringify({ version: ver, files: [...files.keys()].sort() }));   // 測試用：打包清單
    await fs.writeFile(path.join(HERE, 'game-size.json'), JSON.stringify(rep, null, 2) + '\n');
  }
  if (!CHECK) {   // 寫出去的檔數要跟清單一樣（檔名相撞、被蓋掉會在這裡被抓到）
    const walk = async d => (await Promise.all((await fs.readdir(d, { withFileTypes: true })).map(e => e.isDirectory() ? walk(path.join(d, e.name)) : [1]))).flat();
    const onDisk = (await walk(OUT)).length;
    if (onDisk !== files.size + 1) throw new Error(`game/ 實際有 ${onDisk} 個檔，清單是 ${files.size}＋1（__files.json）：有檔案被蓋掉或沒寫出去`);
  }
  console.log(`${CHECK ? '清單' : 'game/ 建好'}：${ver}，${files.size} 個檔、共 ${MB(total)}（模型 ${models.size} 個），${((Date.now() - t0) / 1000).toFixed(1)} 秒`);
  for (const [k, v] of Object.entries(rep.categories)) console.log('  ' + k.padEnd(30) + MB(v));
}
main().catch(e => { console.error('建置失敗：' + (e && e.message || e)); process.exit(1); });
