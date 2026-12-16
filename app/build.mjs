// 手出法隨 App 版建置：從 repo 根目錄複製遊戲檔 → app/www（iPhone 的 Capacitor 和電腦版的 Electron 共用這一份）
// 用法（在 app/ 底下）：node build.mjs            → 建 www/
// 原則：
//   - 網頁版本身（根目錄的 index.html、fx3d/…）一個字都不改；App 需要的差異全部在這裡「複製時改寫」
//   - 只帶低／中畫質模型（assets/models/lods.json 的 l／m 兩級）；高／極高在 App 裡用「選畫質下載」畫面從線上下載
//   - 外部 CDN（three.js、MediaPipe、手勢模型、連機用的 peerjs／mqtt／qrcode）全部下載一份放進 App（www/vendor/<網域>/<路徑>），離線也能玩
//   - 下載過的外部檔存在 app/.cache/vendor/（不進 git），之後建置不用再下載
import { promises as fs, existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const APP = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(APP, '..');
const WWW = path.join(APP, 'www');
const VCACHE = path.join(APP, '.cache', 'vendor');
const REMOTE = process.env.RUNE_REMOTE || 'https://thortsui.github.io/Hand-have-sword/';   // 沒內建的檔（高／極高模型）從這裡抓

// 外部檔：網址 → 存成 www/vendor/<網域>/<路徑>（as：網址本身是資料夾、要存成哪個檔名）
const VENDOR = [
  { url: 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js' },
  { url: 'https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/loaders/GLTFLoader.js' },
  { url: 'https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/utils/BufferGeometryUtils.js' },
  { url: 'https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/utils/SkeletonUtils.js' },
  { url: 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs' },
  { url: 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm/vision_wasm_internal.js' },
  { url: 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm/vision_wasm_internal.wasm' },
  // 不帶 vision_wasm_nosimd_internal.*（9.5 MB）：只有不支援 WebAssembly SIMD 的環境才用；遊戲本來就要求 iOS 16.4+（支援 SIMD），Electron 也支援
  // 手勢辨識模型：遊戲先讀 assets/mp/gesture_recognizer.task.gz（已內建）；只有 GestureRecognizer 建不起來時才用 HandLandmarker（這個檔）
  { url: 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task' },
  { url: 'https://cdn.jsdelivr.net/npm/@webxr-input-profiles/assets@1.0/dist/profiles/generic-hand/right.glb' },
  { url: 'https://unpkg.com/peerjs@1.5.4/dist/peerjs.min.js' },
  { url: 'https://unpkg.com/mqtt@5.10.1/dist/mqtt.min.js' },
  { url: 'https://unpkg.com/qrcode-generator@1.4.4/qrcode.js' },
];
const vendorRel = u => 'vendor/' + u.replace(/^https:\/\//, '');

// 根目錄要帶的檔
const ROOT_FILES = ['index.html', 'net.js', 'privacy.html', 'manifest.webmanifest', 'dir-model.json', 'handfix-model.json',
  'apple-touch-icon.png', 'icon-192.png', 'icon-512.png', 'icon-maskable-192.png', 'icon-maskable-512.png'];
const ROOT_DIRS = ['fx3d', 'assets/forest', 'assets/ui', 'assets/mp'];
const SKIP = /(^|\/)(__pycache__|\.DS_Store|Thumbs\.db)$|\.(py|md|blend|blend1)$/i;

const sizes = {};
const add = (k, n) => { sizes[k] = (sizes[k] || 0) + n; };
const MB = n => (n / 1e6).toFixed(1) + ' MB';

async function walk(dir, out = []) {
  for (const e of await fs.readdir(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (SKIP.test(p.replace(/\\/g, '/'))) continue;
    if (e.isDirectory()) await walk(p, out); else out.push(p);
  }
  return out;
}
async function put(rel, data, cat) {
  const dst = path.join(WWW, rel);
  await fs.mkdir(path.dirname(dst), { recursive: true });
  await fs.writeFile(dst, data);
  add(cat, data.length);
}
async function copy(rel, cat) {
  const src = path.join(ROOT, rel);
  const dst = path.join(WWW, rel);
  await fs.mkdir(path.dirname(dst), { recursive: true });
  if (/\.(js|mjs|html)$/i.test(rel)) { const t = rewriteText(await fs.readFile(src, 'utf8'), rel); await fs.writeFile(dst, t); add(cat, Buffer.byteLength(t)); return; }
  await fs.copyFile(src, dst);
  add(cat, (await fs.stat(dst)).size);
}

// 所有複製的 .js／.html：外部 CDN 網址 → App 裡的 /vendor/…（根目錄絕對路徑：Electron 的 app://game/、iPhone 的 capacitor://localhost/ 都通）
function rewriteText(t, rel) {
  return t.replace(/https:\/\/(cdn\.jsdelivr\.net|unpkg\.com|storage\.googleapis\.com)\//g, '/vendor/$1/');
}
// index.html 額外的改寫（每一條都要剛好找到指定次數，找不到＝遊戲程式改過了 → 建置失敗，提醒來這裡更新）
function patchIndex(t, shimTag) {
  const rules = [
    // 轉接層要最先跑
    [/<meta charset="utf-8">/, m => m + '\n' + shimTag, 1],
    // Google 字型（標題用的 Noto Serif TC）：App 不連外，用系統內建的襯線字（CSS 裡已經有 Songti TC 等備用字）；預先連線的 link 也拿掉
    [/<link rel="preconnect" href="https:\/\/fonts\.googleapis\.com">/, '', 1],
    [/<link rel="preconnect" href="https:\/\/fonts\.gstatic\.com" crossorigin>/, '', 1],
    [/<link rel="stylesheet" href="https:\/\/fonts\.googleapis\.com\/css2[^>]*>/, '', 1],
    [/<link rel="preconnect" href="https:\/\/cdn\.jsdelivr\.net" crossorigin>/, '', 1],
    [/<link rel="preconnect" href="https:\/\/storage\.googleapis\.com" crossorigin>/, '', 1],
    // 辨識程式、模型網址要是完整網址（Worker 是 blob: 網址，相對路徑在裡面解析不了）
    [/const MP = '\/vendor\//, "const MP = location.origin + '/vendor/", 1],
    [/const MODEL = '\/vendor\//, "const MODEL = location.origin + '/vendor/", 1],
    [/const GMODEL = '\/vendor\//, "const GMODEL = location.origin + '/vendor/", 1],
    // MP 是套件資料夾（CDN 會自動給主檔）；本地要指名檔案
    [/import\(MP\)/g, "import(MP + '/vision_bundle.mjs')", 2],
  ];
  for (const [re, to, n] of rules) {
    const hits = (t.match(new RegExp(re.source, 'g')) || []).length;
    if (hits !== n) throw new Error(`index.html 改寫規則 ${re} 找到 ${hits} 次（應該 ${n} 次）：index.html 改過了，請更新 app/build.mjs`);
    t = t.replace(re, to);
  }
  const left = t.match(/https:\/\/(cdn\.jsdelivr\.net|unpkg\.com|storage\.googleapis\.com|fonts\.googleapis\.com)[^'"\s)]*/g);
  if (left) throw new Error('index.html 還有外部網址沒處理：' + [...new Set(left)].join(', '));
  return t;
}

async function fetchVendor() {
  for (const v of VENDOR) {
    const rel = vendorRel(v.url), file = path.join(VCACHE, rel.replace(/^vendor\//, ''));
    if (!existsSync(file)) {
      process.stdout.write('下載 ' + v.url + ' … ');
      const r = await fetch(v.url);
      if (!r.ok) throw new Error('下載失敗 HTTP ' + r.status + ' ' + v.url);
      const b = Buffer.from(await r.arrayBuffer());
      if (b.length < 100) throw new Error('下載的檔太小：' + v.url);
      await fs.mkdir(path.dirname(file), { recursive: true });
      await fs.writeFile(file, b);
      console.log(MB(b.length));
    }
    let data = await fs.readFile(file);
    if (/\.(m?js)$/.test(rel)) data = Buffer.from(rewriteText(data.toString('utf8'), rel).replace(/\n\/\/# sourceMappingURL=\S+\s*$/, '\n'));
    await put(rel, data, 'vendor：' + (rel.includes('mediapipe') || rel.endsWith('.task') ? 'MediaPipe 辨識程式＋模型' : rel.includes('three@') ? 'three.js' : '其他（連機、VR 手）'));
  }
}

async function main() {
  const t0 = Date.now();
  await fs.rm(WWW, { recursive: true, force: true });
  await fs.mkdir(WWW, { recursive: true });

  // 1. 模型：lods.json 的低／中兩級
  const lods = JSON.parse(await fs.readFile(path.join(ROOT, 'assets/models/lods.json'), 'utf8'));
  const models = new Set();
  for (const ent of Object.values(lods.models)) for (const k of ['l', 'm']) if (ent[k]) models.add('assets/models/' + ent[k][0]);
  await copy('assets/models/lods.json', '模型（低＋中）');
  for (const m of models) {
    if (!existsSync(path.join(ROOT, m))) throw new Error('lods.json 列的檔不存在：' + m);
    await copy(m, '模型（低＋中）');
  }
  // 2. 程式、貼圖、手勢模型
  for (const d of ROOT_DIRS) for (const f of await walk(path.join(ROOT, d))) { const rel = path.relative(ROOT, f).replace(/\\/g, '/'); await copy(rel, d.startsWith('fx3d') ? '遊戲程式（fx3d）' : d === 'assets/mp' ? 'MediaPipe 辨識程式＋模型' : '貼圖／介面圖'); }
  for (const f of ROOT_FILES) { if (f === 'index.html') continue; if (existsSync(path.join(ROOT, f))) await copy(f, /\.png$/.test(f) ? '圖示' : '遊戲程式（其他）'); }
  // 3. 外部檔
  await fetchVendor();
  // 4. 內建了哪些 assets/ 檔（轉接層用：不在清單上的 assets/ 檔 → 線上抓）
  //    （整個 www/：清單上的檔＝App 裡已經有，快取不用再存一份）
  const bundled = [...(await walk(WWW)).map(f => path.relative(WWW, f).replace(/\\/g, '/')), 'index.html', 'app-shim.js'].sort();
  const index = await fs.readFile(path.join(ROOT, 'index.html'), 'utf8');
  const ver = (index.match(/const APP_VER = '([^']+)'/) || [])[1] || '';
  const cfg = { remote: REMOTE, version: ver, bundled };
  const shim = (await fs.readFile(path.join(APP, 'src/app-shim.js'), 'utf8')).replace(/\/\*__RUNE_APP_CFG__\*\/ \{[^\n]*\};/, () => JSON.stringify(cfg) + ';');
  if (!shim.includes(JSON.stringify(cfg))) throw new Error('app-shim.js 找不到設定的位置');
  await put('app-shim.js', Buffer.from(shim), '遊戲程式（其他）');
  // 5. index.html
  const html = patchIndex(rewriteText(index, 'index.html'), '<script src="app-shim.js?v=' + ver + '"></script>');
  await put('index.html', Buffer.from(html), '遊戲程式（其他）');
  // 6. 給 electron-builder 的圖示
  await fs.mkdir(path.join(APP, 'build-res'), { recursive: true });
  await fs.copyFile(path.join(ROOT, 'icon-512.png'), path.join(APP, 'build-res', 'icon.png'));
  // 7. 版本號同步到 package.json（App 的版本＝遊戲版本 V0.3.13 → 0.3.13）
  const pkgF = path.join(APP, 'package.json'), pkg = JSON.parse(await fs.readFile(pkgF, 'utf8')), sem = ver.replace(/^V/, '');
  if (/^\d+\.\d+\.\d+$/.test(sem) && pkg.version !== sem) { pkg.version = sem; await fs.writeFile(pkgF, JSON.stringify(pkg, null, 2) + '\n'); }
  //    iOS 專案的 MARKETING_VERSION（App Store 顯示的版本）也跟著改；組建號 CURRENT_PROJECT_VERSION 由 GitHub Actions 帶（每次上傳要比上次大）
  const pbx = path.join(APP, 'ios/App/App.xcodeproj/project.pbxproj');
  if (/^\d+\.\d+\.\d+$/.test(sem) && existsSync(pbx)) { const s = await fs.readFile(pbx, 'utf8'), s2 = s.replace(/MARKETING_VERSION = [^;]+;/g, `MARKETING_VERSION = ${sem};`); if (s2 !== s) await fs.writeFile(pbx, s2); }

  const total = Object.values(sizes).reduce((a, b) => a + b, 0);
  const rep = { version: ver, built: new Date().toISOString(), totalBytes: total, models: models.size, categories: Object.fromEntries(Object.entries(sizes).sort((a, b) => b[1] - a[1])) };
  await fs.writeFile(path.join(APP, 'www-size.json'), JSON.stringify(rep, null, 2) + '\n');
  console.log(`www/ 建好：${ver}，共 ${MB(total)}（低＋中模型 ${models.size} 個），${((Date.now() - t0) / 1000).toFixed(1)} 秒`);
  for (const [k, v] of Object.entries(rep.categories)) console.log('  ' + k.padEnd(28) + MB(v));
}
main().catch(e => { console.error('建置失敗：' + (e && e.message || e)); process.exit(1); });
