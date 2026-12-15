// 高／極高畫質 .glb 的貼圖轉成 KTX2（Basis Universal），給手機用（顯示卡直接吃壓縮格式：iPhone＝ASTC／ETC2，Android＝ETC2／ASTC）
// 使用者（2026-12-15）：「高畫質的想辦法壓縮一下 或者分批載入」；主 session 指定：臉、皮膚用 UASTC，其他 ETC1S，解析度維持原本（2048）
//   原 .glb 保留不動，輸出新檔：高 <name>_k.glb、極高 <name>_uk.glb；只換貼圖，幾何、材質、動畫一律不動：
//   直接改 GLB 的 JSON＋BIN（只換圖片的 bufferView、貼圖加 KHR_texture_basisu），其他位元組原樣照抄（gltf-transform 寫回會把 0.9999999 的縮放存成 1，所以不用它寫檔）
// 分類（看貼圖接在材質的哪個欄位＋圖片名稱）：
//   UASTC（品質高、檔案大）：名稱含 face／skin 的貼圖、所有法線貼圖（normalTexture／clearcoatNormalTexture；ETC1S 壓法線會有色塊）
//   ETC1S（檔案最小）：其他顏色貼圖、ORM／金屬粗糙度等資料貼圖
//   顏色貼圖（baseColor／emissive／sheenColor／specularColor）＝sRGB；其他＝線性
// 編碼器：npm ktx2-encoder 0.6.0（Basis Universal 的 WASM 版，不用裝 KTX-Software；KTX-Software 安裝程式要系統管理員權限，這台筆電裝不了）
// 快取：同一張圖（內容雜湊＋參數）只編一次（高和極高共用同一批貼圖）→ tools/ktx2/cache/
// 用法：node tools/ktx2/make_ktx2.mjs [模型 key 篩選，例如 chars/01-hero]   → 印每個檔的大小、張數、花的時間
import fs from 'node:fs'; import path from 'node:path'; import crypto from 'node:crypto'; import { fileURLToPath } from 'node:url';
import { encodeToKTX2 } from 'ktx2-encoder';
import sharp from 'sharp';

const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '../..'), MODELS = path.join(ROOT, 'assets/models');
const CACHE = path.join(HERE, 'cache'); fs.mkdirSync(CACHE, { recursive: true });
const MAN = JSON.parse(fs.readFileSync(path.join(MODELS, 'lods.json'), 'utf8')).models;
const FILTER = process.argv[2] || '';
const COLOR_SLOTS = new Set(['baseColorTexture', 'emissiveTexture', 'sheenColorTexture', 'specularColorTexture', 'diffuseTexture']);
const NORMAL_SLOTS = new Set(['normalTexture', 'clearcoatNormalTexture']);
const VER = 'k1';   // 參數改了就換，快取自動失效

const imageDecoder = async buf => { const { data, info } = await sharp(buf).ensureAlpha().raw().toBuffer({ resolveWithObject: true }); return { data: new Uint8Array(data), width: info.width, height: info.height }; };
function plan(slots, name) {
  const normal = slots.some(s => NORMAL_SLOTS.has(s)), color = slots.some(s => COLOR_SLOTS.has(s));
  const uastc = normal || /face|skin/i.test(name);
  const o = { isUASTC: uastc, generateMipmap: true, isKTX2File: true, isPerceptual: color, isSetKTX2SRGBTransferFunc: color, imageDecoder };
  if (uastc) Object.assign(o, { uastcLDRQualityLevel: 2, needSupercompression: true, isNormalMap: normal });
  else Object.assign(o, { qualityLevel: 192, compressionLevel: 2, isNormalMap: false });
  return { o, kind: uastc ? 'UASTC' : 'ETC1S', normal, color };
}
async function encodeCached(img, p) {
  const { imageDecoder: _, ...rest } = p.o;
  const h = crypto.createHash('sha1').update(img).update(JSON.stringify(rest) + VER).digest('hex');
  const f = path.join(CACHE, h + '.ktx2');
  if (fs.existsSync(f)) return { data: new Uint8Array(fs.readFileSync(f)), hit: true };
  const data = await encodeToKTX2(img, p.o);
  fs.writeFileSync(f, data); return { data, hit: false };
}

// 每張圖片被接在哪些材質欄位（遞迴找 *Texture: { index }）
function imageSlots(J) {
  const out = new Map();
  const walk = (o, key) => { if (!o || typeof o !== 'object') return; if (key && /Texture$/.test(key) && typeof o.index === 'number') { const t = J.textures[o.index]; const src = t && t.source; if (src !== undefined) { if (!out.has(src)) out.set(src, new Set()); out.get(src).add(key); } return; } for (const [k, v] of Object.entries(o)) walk(v, k); };
  for (const m of J.materials || []) walk(m, null);
  return out;
}
function readGlb(buf) {
  const jl = buf.readUInt32LE(12); const J = JSON.parse(buf.slice(20, 20 + jl).toString('utf8'));
  const bo = 20 + jl, bl = buf.readUInt32LE(bo); return { J, bin: buf.subarray(bo + 8, bo + 8 + bl) };
}
function writeGlb(J, views) {   // views[i] = 第 i 個 bufferView 的位元組（4 位元組對齊重排）
  const parts = []; let off = 0;
  J.bufferViews.forEach((v, i) => { const d = views[i]; off = (off + 3) & ~3; parts.push([off, d]); v.byteOffset = off; v.byteLength = d.byteLength; off += d.byteLength; });
  const binLen = (off + 3) & ~3; J.buffers[0].byteLength = binLen;
  const js = Buffer.from(JSON.stringify(J), 'utf8'), jsLen = (js.length + 3) & ~3;
  const out = Buffer.alloc(12 + 8 + jsLen + 8 + binLen);
  out.writeUInt32LE(0x46546c67, 0); out.writeUInt32LE(2, 4); out.writeUInt32LE(out.length, 8);
  out.writeUInt32LE(jsLen, 12); out.writeUInt32LE(0x4e4f534a, 16); js.copy(out, 20); out.fill(0x20, 20 + js.length, 20 + jsLen);
  const b0 = 20 + jsLen; out.writeUInt32LE(binLen, b0); out.writeUInt32LE(0x004e4942, b0 + 4);
  for (const [o, d] of parts) Buffer.from(d.buffer, d.byteOffset, d.byteLength).copy(out, b0 + 8 + o);
  return out;
}
const jobs = [];
for (const [key, ent] of Object.entries(MAN)) for (const [lv, out] of [['h', '_k'], ['u', '_uk']]) {
  if (!ent[lv] || (FILTER && !key.includes(FILTER))) continue;
  const src = path.join(MODELS, ent[lv][0]);
  const { J } = readGlb(fs.readFileSync(src));
  if (!(J.images || []).length || (J.buffers || []).length !== 1) continue;
  // 輸出檔名：<key 的基本名稱><_k|_uk>.glb，放在原檔旁邊（01-hero.glb／01-hero_u.glb → 01-hero_k.glb／01-hero_uk.glb）
  jobs.push({ key, lv, src, dst: path.join(MODELS, key + out + '.glb') });
}
const stats = [];
for (const j of jobs) {
  const t0 = Date.now(); const raw = fs.readFileSync(j.src); const { J, bin } = readGlb(raw);
  const slots = imageSlots(J); let nU = 0, nE = 0, hits = 0, skipped = 0;
  const views = J.bufferViews.map(v => bin.subarray(v.byteOffset || 0, (v.byteOffset || 0) + v.byteLength));
  const ktxImg = new Set();
  let i = 0; const worker = async () => { while (i < J.images.length) { const ii = i++, im = J.images[ii];
    if (im.bufferView === undefined || !['image/png', 'image/jpeg', 'image/webp'].includes(im.mimeType)) { skipped++; continue; }
    const p = plan([...(slots.get(ii) || [])], im.name || ''); const r = await encodeCached(new Uint8Array(views[im.bufferView]), p);
    views[im.bufferView] = r.data; im.mimeType = 'image/ktx2'; ktxImg.add(ii); if (p.kind === 'UASTC') nU++; else nE++; if (r.hit) hits++;
  } };
  await Promise.all([worker(), worker()]);   // 兩張同時編（WASM 單執行緒；筆電記憶體有限，不開更多）
  for (const t of J.textures || []) if (ktxImg.has(t.source)) { t.extensions = { ...(t.extensions || {}), KHR_texture_basisu: { source: t.source } }; delete t.source; }
  for (const k of ['extensionsUsed', 'extensionsRequired']) { J[k] = J[k] || []; if (!J[k].includes('KHR_texture_basisu')) J[k].push('KHR_texture_basisu'); }
  fs.writeFileSync(j.dst, writeGlb(J, views));
  const a = raw.length, b = fs.statSync(j.dst).size;
  const rel = f => path.relative(MODELS, f).split(path.sep).join('/');
  const row = { file: rel(j.dst), from: rel(j.src), MB: +(b / 1e6).toFixed(2), srcMB: +(a / 1e6).toFixed(2), uastc: nU, etc1s: nE, cacheHits: hits, skipped, sec: Math.round((Date.now() - t0) / 1000) };
  stats.push(row); console.log(JSON.stringify(row));
}
fs.writeFileSync(path.join(HERE, 'last_run.json'), JSON.stringify(stats, null, 1));
