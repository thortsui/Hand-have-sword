// V0.3.16 調查：模型以外的 GPU 緩衝區（「低」也有 150～160 MB、開場 2,181 個）是誰建的（MODEL_AUDIT_V0316.md「修正」一節 #4）
//   WebGL 掛勾（bufferData 依 context 分開算）＋抓遊戲 renderer 正在畫的 scene → 走訪所有 geometry：依「上層物件名稱」「geometry 類型」分組加總，
//   找「同樣參數重複建立」的 geometry（BoxGeometry(1,1,1) 建了 300 個這種）。
// 用法：node tests/gpu-buf-audit-v0316.js [port] [q=low] [輸出檔] [story]；經 local_run.py 跑（story＝再按「開始」進劇情 30 秒）
//   注意：three r170 的 render 是在建構子裡掛的（不在 prototype），所以「場景 geometry」那一段抓不到遊戲的場景（scenes=0）；看 perCtx 就夠了
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8978), Q = process.argv[3] || 'low', OUT = process.argv[4] || `docs/experiments/model_audit/gpu_buf_${Q}_v0316.json`;
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.bin': 'application/octet-stream', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.wav': 'audio/wav', '.webmanifest': 'application/manifest+json' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const HOOK = () => {
  const P = WebGL2RenderingContext.prototype, bound = new WeakMap(), S = globalThis.__gb = { buf: new Map(), ctx: new Map() };
  const st = gl => { let s = bound.get(gl); if (!s) { s = {}; bound.set(gl, s); } return s; };
  const w = (n, f) => { const o = P[n]; P[n] = function (...a) { try { f.call(this, a); } catch (e) {} return o.apply(this, a); }; };
  w('bindBuffer', function (a) { st(this)[a[0]] = a[1]; });
  w('bufferData', function (a) { const b = st(this)[a[0]]; if (!b) return; const s = a[1]; if (!S.ctx.has(this)) S.ctx.set(this, (this.canvas && (this.canvas.id || (this.canvas.width + 'x' + this.canvas.height))) + '#' + S.ctx.size);
    S.buf.set(b, { n: typeof s === 'number' ? s : (s ? s.byteLength : 0), gl: this, tgt: a[0] }); });
  w('deleteBuffer', function (a) { S.buf.delete(a[0]); });
};
(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  const ctx = await b.newContext({ viewport: { width: 1280, height: 800 }, permissions: ['camera'], serviceWorkers: 'block' });
  await ctx.addInitScript(HOOK);
  const p = await ctx.newPage();
  await p.goto(`http://127.0.0.1:${PORT}/index.html?q=${Q}`, { waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 240000 });
  await p.waitForTimeout(8000);
  const ctxAt = () => p.evaluate(() => { const o = {}; for (const v of globalThis.__gb.buf.values()) { const k = globalThis.__gb.ctx.get(v.gl) || '?'; o[k] = o[k] || { n: 0, MB: 0, big: [] }; o[k].n++; o[k].MB = +(o[k].MB + v.n / 2 ** 20).toFixed(1); if (v.n > 2 ** 20) o[k].big.push(+(v.n / 2 ** 20).toFixed(1) + ' MB tgt0x' + v.tgt.toString(16)); } return o; });
  const story = process.argv[5] === 'story'; let perCtxTitle = null;
  if (story) { perCtxTitle = await ctxAt(); await p.evaluate(() => document.getElementById('tStart').click()); await p.waitForTimeout(30000); }
  const res0 = { perCtxTitle, perCtxNow: await ctxAt() };
  const res = await p.evaluate(async () => {
    const THREE = await import('three');
    const scenes = new Set(), R = THREE.WebGLRenderer.prototype, o = R.render; let rd = null;
    R.render = function (s, c) { scenes.add(s); rd = rd || this; return o.call(this, s, c); };
    await new Promise(ok => setTimeout(ok, 1500)); R.render = o;
    // GL 緩衝區：依 context 分
    const perCtx = {}; for (const v of globalThis.__gb.buf.values()) { const k = globalThis.__gb.ctx.get(v.gl) || '?'; perCtx[k] = perCtx[k] || { n: 0, MB: 0 }; perCtx[k].n++; perCtx[k].MB += v.n / 2 ** 20; }
    for (const k in perCtx) perCtx[k].MB = +perCtx[k].MB.toFixed(1);
    // 場景裡的 geometry
    const geoBytes = g => { let n = 0; const seen = new Set(); for (const a of Object.values(g.attributes)) { const arr = a.isInterleavedBufferAttribute ? a.data.array : a.array; if (arr && !seen.has(arr)) { seen.add(arr); n += arr.byteLength; } }
      for (const list of Object.values(g.morphAttributes || {})) for (const a of list) if (a.array && !seen.has(a.array)) { seen.add(a.array); n += a.array.byteLength; }
      if (g.index && !seen.has(g.index.array)) n += g.index.array.byteLength; return n; };
    const geos = new Map(), byTop = {}, byType = {}, byDup = {}, objs = { total: 0, visible: 0, inst: 0, instMB: 0 };
    const topName = obj => { const chain = []; let x = obj; while (x && x.parent && !x.parent.isScene) x = x.parent; for (let y = obj; y && !y.isScene; y = y.parent) chain.unshift(y.name || y.type); return (x && (x.name || x.type)) + ' › ' + (chain[1] || ''); };
    for (const s of scenes) s.traverse(obj => {
      if (!obj.geometry) return; objs.total++; if (obj.visible) objs.visible++;
      if (obj.isInstancedMesh) { objs.inst++; objs.instMB += obj.instanceMatrix.array.byteLength / 2 ** 20 + (obj.instanceColor ? obj.instanceColor.array.byteLength / 2 ** 20 : 0); }
      const g = obj.geometry; if (geos.has(g)) return; const n = geoBytes(g); geos.set(g, n);
      const t = topName(obj); byTop[t] = byTop[t] || { n: 0, MB: 0 }; byTop[t].n++; byTop[t].MB += n / 2 ** 20;
      const gt = g.type + (obj.isInstancedMesh ? '(inst)' : obj.isPoints ? '(points)' : obj.isLine ? '(line)' : ''); byType[gt] = byType[gt] || { n: 0, MB: 0 }; byType[gt].n++; byType[gt].MB += n / 2 ** 20;
      if (g.parameters) { const k = g.type + JSON.stringify(g.parameters); byDup[k] = byDup[k] || { n: 0, MB: 0 }; byDup[k].n++; byDup[k].MB += n / 2 ** 20; }
    });
    // 內容一樣的 geometry（不同物件）：長度＋前後 64 個值當指紋
    const fp = {}; for (const [g, n] of geos) { const a = g.attributes.position; if (!a || a.isInterleavedBufferAttribute) continue; const arr = a.array, L = arr.length; let h = L + ':' + n; for (let i = 0; i < Math.min(64, L); i++) h += ',' + arr[i].toFixed(4); for (let i = Math.max(0, L - 32); i < L; i++) h += ',' + arr[i].toFixed(4); fp[h] = fp[h] || { n: 0, MB: 0, type: g.type }; fp[h].n++; fp[h].MB += n / 2 ** 20; }
    const top = (o, k = 25) => Object.entries(o).map(([name, v]) => ({ name, n: v.n, MB: +v.MB.toFixed(2), type: v.type })).sort((a, b) => b.MB - a.MB).slice(0, k);
    let total = 0; for (const n of geos.values()) total += n;
    return { scenes: scenes.size, rdInfo: rd ? { geometries: rd.info.memory.geometries, textures: rd.info.memory.textures, programs: rd.info.programs.length, calls: rd.info.render.calls, tris: rd.info.render.triangles } : null,
      perCtx, glBufMB: +([...globalThis.__gb.buf.values()].reduce((s, v) => s + v.n, 0) / 2 ** 20).toFixed(1), glBufN: globalThis.__gb.buf.size,
      sceneGeoN: geos.size, sceneGeoMB: +(total / 2 ** 20).toFixed(1), objs, byTop: top(byTop, 30), byType: top(byType, 20), dupParams: top(Object.fromEntries(Object.entries(byDup).filter(([, v]) => v.n > 1)), 20), dupContent: top(Object.fromEntries(Object.entries(fp).filter(([, v]) => v.n > 1).map(([k, v]) => [v.type + ' ' + k.slice(0, 40), v])), 20) };
  });
  Object.assign(res, res0); console.log(JSON.stringify(res, null, 1));
  fs.writeFileSync(path.join(ROOT, OUT), JSON.stringify(res, null, 1));
  await b.close(); srv.close();
})().catch(e => { console.error(e); srv.close(); process.exit(2); });
