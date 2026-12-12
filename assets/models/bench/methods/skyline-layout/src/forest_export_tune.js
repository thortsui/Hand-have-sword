// skyline-layout 版：用 src/forest2_tuned.js（forest2.js 加上 opts.tune 調參）匯出；環境變數 FOREST_TUNE（JSON）、FOREST_OUT（相對專案根目錄的輸出路徑）。
// 原說明：把遊戲森林 fx3d/forest2.js（three.js 執行時程式生成）匯出成 assets/models/bench/gen/forest2.glb，給評分基準用 Blender 算圖。
// 只讀遊戲程式，不改它。在 headless Chromium 裡真的跑 buildForest（桌機版、seed 12345、跟遊戲預設一樣），
// 把所有一般材質的網格（含 InstancedMesh 每一棵）烘成世界座標三角形＋頂點色（頂點色 × 材質色 × 實例色，three 的線性色）。
// 天空球、火焰、餘燼這些 ShaderMaterial／Points 不匯出（評分時用 bench_refs.json 的 world_color／fog 代替）。
// MeshBasicMaterial（燈籠、窗戶的發光）另外放一組 KHR_materials_unlit 材質。
// 用法（DGX）：docker compose --profile web run --rm -T web node assets/models/bench/tools/forest_export.js
const http = require('http'), fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const ROOT = path.resolve(__dirname, '../../../../../..');
const OUT = path.join(ROOT, process.env.FOREST_OUT || 'assets/models/bench/methods/skyline-layout/forest/forest2.glb');
const TUNE = process.env.FOREST_TUNE || '{}';
const MIME = { '.js': 'text/javascript', '.html': 'text/html', '.json': 'application/json' };
const PAGE = () => `<!doctype html><meta charset="utf-8"><script type="module">
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { buildForest } from '/assets/models/bench/methods/skyline-layout/src/forest2_tuned.js';
const scene = new THREE.Scene();
const F = buildForest(scene, { mobile: false, seed: __SEED__, shadows: false, tune: __TUNE__ });
scene.updateMatrixWorld(true);
const out = { lit: { p: [], c: [] }, glow: { p: [], c: [] } }, v = new THREE.Vector3(), M = new THREE.Matrix4(), T = new THREE.Matrix4(), ic = new THREE.Color();
let skipped = 0;
scene.traverseVisible(o => {
  if (!o.isMesh) return;
  const m = o.material;
  if (!m || Array.isArray(m) || m.isShaderMaterial || m.transparent && m.opacity < 0.3) { skipped++; return; }
  const dst = m.isMeshBasicMaterial ? out.glow : out.lit;
  const g = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry, P = g.attributes.position, C = m.vertexColors ? g.attributes.color : null;
  const base = m.color || new THREE.Color(1, 1, 1);
  const n = o.isInstancedMesh ? o.count : 1;
  for (let i = 0; i < n; i++) {
    if (o.isInstancedMesh) { o.getMatrixAt(i, T); M.multiplyMatrices(o.matrixWorld, T); if (o.instanceColor) o.getColorAt(i, ic); else ic.setRGB(1, 1, 1); }
    else { M.copy(o.matrixWorld); ic.setRGB(1, 1, 1); }
    for (let k = 0; k < P.count; k++) {
      v.fromBufferAttribute(P, k).applyMatrix4(M); dst.p.push(v.x, v.y, v.z);
      const r = C ? C.getX(k) : 1, gg = C ? C.getY(k) : 1, b = C ? C.getZ(k) : 1;
      dst.c.push(r * base.r * ic.r, gg * base.g * ic.g, b * base.b * ic.b);
    }
  }
});
const b64 = a => { const u = new Uint8Array(new Float32Array(a).buffer); let s = ''; for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(s); };
window.__OUT = { lit: { p: b64(out.lit.p), c: b64(out.lit.c) }, glow: { p: b64(out.glow.p), c: b64(out.glow.c) }, skipped,
  fog: F.fog ? { color: F.fog.color.getHex(), near: F.fog.near, far: F.fog.far } : null };
</script>`;
const srv = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split('?')[0]);
  if (u === '/__bench.html') { res.writeHead(200, { 'Content-Type': 'text/html' }); return res.end(PAGE().replace('__TUNE__', TUNE).replace('__SEED__', process.env.FOREST_SEED || '12345')); }
  const f = path.join(ROOT, u);
  if (!f.startsWith(ROOT) || !fs.existsSync(f)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(res);
});
function glb(parts) {   // parts: [{p: Float32Array, c: Float32Array, unlit}]
  const views = [], accs = [], prims = [], bufs = [];
  let off = 0;
  const addView = (arr) => { const b = Buffer.from(arr.buffer, arr.byteOffset, arr.byteLength); views.push({ buffer: 0, byteOffset: off, byteLength: b.length }); bufs.push(b); off += b.length; return views.length - 1; };
  parts.forEach((pt, i) => {
    const n = pt.p.length / 3; if (!n) return;
    const nor = new Float32Array(pt.p.length);
    for (let t = 0; t < n; t += 3) {
      const a = t * 3, ux = pt.p[a + 3] - pt.p[a], uy = pt.p[a + 4] - pt.p[a + 1], uz = pt.p[a + 5] - pt.p[a + 2], wx = pt.p[a + 6] - pt.p[a], wy = pt.p[a + 7] - pt.p[a + 1], wz = pt.p[a + 8] - pt.p[a + 2];
      let nx = uy * wz - uz * wy, ny = uz * wx - ux * wz, nz = ux * wy - uy * wx; const l = Math.hypot(nx, ny, nz) || 1; nx /= l; ny /= l; nz /= l;
      for (let k = 0; k < 3; k++) { nor[a + k * 3] = nx; nor[a + k * 3 + 1] = ny; nor[a + k * 3 + 2] = nz; }
    }
    const mn = [1e9, 1e9, 1e9], mx = [-1e9, -1e9, -1e9];
    for (let k = 0; k < pt.p.length; k++) { const j = k % 3; if (pt.p[k] < mn[j]) mn[j] = pt.p[k]; if (pt.p[k] > mx[j]) mx[j] = pt.p[k]; }
    const col = new Float32Array(n * 4); for (let k = 0; k < n; k++) { col[k * 4] = pt.c[k * 3]; col[k * 4 + 1] = pt.c[k * 3 + 1]; col[k * 4 + 2] = pt.c[k * 3 + 2]; col[k * 4 + 3] = 1; }
    accs.push({ bufferView: addView(pt.p), componentType: 5126, count: n, type: 'VEC3', min: mn, max: mx });
    accs.push({ bufferView: addView(nor), componentType: 5126, count: n, type: 'VEC3' });
    accs.push({ bufferView: addView(col), componentType: 5126, count: n, type: 'VEC4' });
    prims.push({ attributes: { POSITION: accs.length - 3, NORMAL: accs.length - 2, COLOR_0: accs.length - 1 }, material: i });
  });
  const json = { asset: { version: '2.0', generator: 'sword-bench forest_export.js' }, scene: 0, scenes: [{ nodes: [0] }], nodes: [{ name: 'forest2', mesh: 0 }],
    meshes: [{ name: 'forest2', primitives: prims }], extensionsUsed: ['KHR_materials_unlit'],
    materials: [{ name: 'forest_lit', pbrMetallicRoughness: { baseColorFactor: [1, 1, 1, 1], metallicFactor: 0, roughnessFactor: 0.92 } },
                { name: 'forest_glow', pbrMetallicRoughness: { baseColorFactor: [1, 1, 1, 1], metallicFactor: 0 }, extensions: { KHR_materials_unlit: {} } }],
    accessors: accs, bufferViews: views, buffers: [{ byteLength: off }] };
  let js = Buffer.from(JSON.stringify(json)); js = Buffer.concat([js, Buffer.alloc((4 - js.length % 4) % 4, 0x20)]);
  let bin = Buffer.concat(bufs); bin = Buffer.concat([bin, Buffer.alloc((4 - bin.length % 4) % 4)]);
  const h = Buffer.alloc(12); h.writeUInt32LE(0x46546C67, 0); h.writeUInt32LE(2, 4); h.writeUInt32LE(12 + 8 + js.length + 8 + bin.length, 8);
  const ch = (len, type) => { const b = Buffer.alloc(8); b.writeUInt32LE(len, 0); b.writeUInt32LE(type, 4); return b; };
  return Buffer.concat([h, ch(js.length, 0x4E4F534A), js, ch(bin.length, 0x004E4942), bin]);
}
(async () => {
  await new Promise(r => srv.listen(0, '127.0.0.1', r));
  const port = srv.address().port;
  const browser = await chromium.launch({ args: ['--no-sandbox'] });
  const page = await browser.newPage();
  page.on('console', m => console.log('[page]', m.text())); page.on('pageerror', e => console.log('[page error]', e.message));
  await page.goto(`http://127.0.0.1:${port}/__bench.html`);
  await page.waitForFunction(() => window.__OUT, null, { timeout: 120000 });
  const o = await page.evaluate(() => window.__OUT);
  await browser.close(); srv.close();
  const f32 = s => { const b = Buffer.from(s, 'base64'); return new Float32Array(b.buffer, b.byteOffset, b.length / 4); };
  const parts = [{ p: f32(o.lit.p), c: f32(o.lit.c) }, { p: f32(o.glow.p), c: f32(o.glow.c) }];
  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, glb(parts));
  fs.writeFileSync(OUT.replace(/\.glb$/, '.json'), JSON.stringify({ tris_lit: parts[0].p.length / 9, tris_glow: parts[1].p.length / 9, skipped_shader_meshes: o.skipped, fog: o.fog, seed: 12345, mobile: false }, null, 1));
  console.log('寫出', OUT, '三角形', parts[0].p.length / 9 + parts[1].p.length / 9, '略過', o.skipped, 'fog', JSON.stringify(o.fog));
})().catch(e => { console.error(e); process.exit(1); });
