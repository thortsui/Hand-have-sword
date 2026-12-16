// V0.3.16 建模記憶體稽核的實測（docs/experiments/MODEL_AUDIT_V0316.md 第 5 節）：驗證 tools/model_audit.py --mode mem 的估算
//   每個情境開一個新的 context（同一個瀏覽器，一次只跑一個）：開場 → 「開始」進劇情 30 秒 → 再直接載 15 種怪物＋6 個人物（劇情走到城門的最壞情況）→ 量
//   量的東西：WebGL 掛勾（texStorage2D／texImage2D／compressedTexImage2D／bufferData／renderbufferStorage 依格式算位元組，delete 時扣掉）、
//            renderer 沒辦法直接拿，所以只看 WebGL 層；JS heap（CDP 先強制 GC 再 Runtime.getHeapUsage）；webglcontextlost 次數
// 用法：node tests/model-mem-v0316.js [port] [情境,…]   情境＝ low｜mid｜high｜ultra｜phone-high｜phone-ultra｜phone-high-nok
//   phone-*＝網址加 &mobile=1&ktx=1（手機路徑：KTX2 版；SwiftShader 支援 ETC2，沒有 ASTC → UASTC 會轉成 ETC2 RGBA，大小跟 ASTC 4x4 一樣 1 B/px）
//   phone-high-nok＝&mobile=1&ktx=0（KTX2 不能用 → 原檔＋lod.js 縮圖）
//   V0.3.16：情境後面加 -noimg＝&imgfree=0（關掉「上傳後放掉解碼副本」，對照用）；每個快照多記 img＝globalThis.__runeImg()（還留著的解碼副本 MB）
//   第 4 個參數＝輸出檔名（預設 docs/experiments/model_audit/mem_measure_v0316.json）
// 一定要經 python docs/experiments/scratch_backup/local_run.py 跑（筆電防閃退）
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8976), CASES = (process.argv[3] || 'low,mid,high,ultra,phone-high,phone-ultra,phone-high-nok').split(','), OUT = process.argv[4] || 'docs/experiments/model_audit/mem_measure_v0316.json';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.bin': 'application/octet-stream', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.wav': 'audio/wav' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--enable-precise-memory-info', '--js-flags=--expose-gc'];

// WebGL 掛勾：每個 texture／buffer／renderbuffer 記目前大小
const HOOK = () => {
  const BPP = { 0x8058: 4, 0x8C43: 4, 0x1908: 4, 0x8051: 4, 0x8C41: 4, 0x1907: 4, 0x8229: 1, 0x1903: 1, 0x822B: 2, 0x8D62: 2, 0x881A: 8, 0x8814: 16, 0x822E: 4, 0x8230: 8, 0x88F0: 4, 0x81A6: 4, 0x8CAC: 4, 0x81A5: 2, 0x1902: 4, 0x8C3A: 4, 0x8C3D: 4, 0x1909: 1, 0x190A: 2, 0x1906: 1,
    0x93B0: 1, 0x93D0: 1, 0x9274: 0.5, 0x9275: 0.5, 0x9278: 1, 0x9279: 1, 0x8D64: 0.5, 0x8E8C: 1, 0x8E8D: 1, 0x83F0: 0.5, 0x83F1: 0.5, 0x83F3: 1, 0x8C00: 0.25, 0x8C02: 0.25 };
  const S = globalThis.__glm = { tex: new Map(), buf: new Map(), rb: new Map(), lost: 0, fmts: {} };
  const P = WebGL2RenderingContext.prototype;
  const bound = new WeakMap();   // gl → { unit, tex:{unit:target:tex}, buf:{target:buf}, rb }
  const st = gl => { let s = bound.get(gl); if (!s) { s = { unit: 0, tex: {}, buf: {}, rb: null }; bound.set(gl, s); } return s; };
  const wrap = (name, f) => { const o = P[name]; P[name] = function (...a) { try { f.call(this, a); } catch (e) {} return o.apply(this, a); }; };
  wrap('activeTexture', function (a) { st(this).unit = a[0]; });
  wrap('bindTexture', function (a) { st(this).tex[st(this).unit + ':' + a[0]] = a[1]; });
  const curTex = (gl, target) => { const t = (target >= 0x8515 && target <= 0x851A) ? 0x8513 : target; return st(gl).tex[st(gl).unit + ':' + t]; };
  const setLevel = (gl, tex, level, bytes, fmt) => { if (!tex) return; let e = S.tex.get(tex); if (!e) { e = { lv: {}, gl }; S.tex.set(tex, e); } e.lv[level] = (e.lv[level] || 0) + bytes; e.fmt = fmt; };
  wrap('texStorage2D', function (a) { const [target, levels, ifmt, w, h] = a; const tex = curTex(this, target); let b = 0, W = w, H = h; const bpp = BPP[ifmt] || 4; const blk = bpp < 4 && BPP[ifmt] !== undefined && ifmt > 0x8000 && ![0x8229, 0x822B, 0x8D62, 0x81A5].includes(ifmt);
    for (let i = 0; i < levels; i++) { b += blk ? Math.ceil(W / 4) * Math.ceil(H / 4) * 16 * bpp : W * H * bpp; W = Math.max(1, W >> 1); H = Math.max(1, H >> 1); }
    if (tex) { S.tex.set(tex, { lv: { all: b * (target === 0x8513 ? 6 : 1) }, fmt: ifmt, gl: this }); S.fmts[ifmt] = (S.fmts[ifmt] || 0) + 1; } });
  wrap('texStorage3D', function (a) { const [target, levels, ifmt, w, h, d] = a; const tex = curTex(this, target); let b = 0, W = w, H = h; for (let i = 0; i < levels; i++) { b += W * H * d * (BPP[ifmt] || 4); W = Math.max(1, W >> 1); H = Math.max(1, H >> 1); } if (tex) S.tex.set(tex, { lv: { all: b }, fmt: ifmt, gl: this }); });
  wrap('texImage2D', function (a) { const tex = curTex(this, a[0]); let w, h, ifmt = a[2]; if (a.length >= 8) { w = a[3]; h = a[4]; } else { const s = a[5]; w = s && (s.width || s.videoWidth || s.naturalWidth) || 0; h = s && (s.height || s.videoHeight || s.naturalHeight) || 0; }
    const e = tex && S.tex.get(tex); if (e && e.lv.all) return; setLevel(this, tex, a[1] + ':' + a[0], w * h * (BPP[ifmt] || 4), ifmt); });
  wrap('compressedTexImage2D', function (a) { const tex = curTex(this, a[0]); const d = a[6]; setLevel(this, tex, a[1] + ':' + a[0], d ? d.byteLength : 0, a[2]); S.fmts[a[2]] = (S.fmts[a[2]] || 0) + 1; });
  wrap('deleteTexture', function (a) { S.tex.delete(a[0]); });
  wrap('bindBuffer', function (a) { st(this).buf[a[0]] = a[1]; });
  wrap('bufferData', function (a) { const b = st(this).buf[a[0]]; if (!b) return; const s = a[1]; S.buf.set(b, { n: typeof s === 'number' ? s : (s ? s.byteLength : 0), gl: this }); });
  wrap('deleteBuffer', function (a) { S.buf.delete(a[0]); });
  wrap('bindRenderbuffer', function (a) { st(this).rb = a[1]; });
  wrap('renderbufferStorage', function (a) { const r = st(this).rb; if (r) S.rb.set(r, a[2] * a[3] * (BPP[a[1]] || 4)); });
  wrap('renderbufferStorageMultisample', function (a) { const r = st(this).rb; if (r) S.rb.set(r, a[3] * a[4] * (BPP[a[2]] || 4) * Math.max(1, a[1])); });
  wrap('deleteRenderbuffer', function (a) { S.rb.delete(a[0]); });
  addEventListener('webglcontextlost', () => { S.lost++; }, true);
  // only：'game'＝遊戲的 context、'mine'＝量測自己開的 context（__myGL）
  globalThis.__glmSum = (only) => { const ok = e => !only || (only === 'mine' ? e.gl === globalThis.__myGL : e.gl !== globalThis.__myGL);
    let t = 0, n = 0; for (const e of S.tex.values()) { if (!ok(e)) continue; n++; for (const v of Object.values(e.lv)) t += v; } let b = 0, bn = 0; for (const v of S.buf.values()) { if (!ok(v)) continue; b += v.n; bn++; } let r = 0; for (const v of S.rb.values()) r += v;
    return { texN: n, texMB: +(t / 2 ** 20).toFixed(1), bufN: bn, bufMB: +(b / 2 ** 20).toFixed(1), rbMB: +(r / 2 ** 20).toFixed(1), lost: S.lost, fmts: S.fmts, jsMB: performance.memory ? +(performance.memory.usedJSHeapSize / 2 ** 20).toFixed(1) : null }; };
};

(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  const out = [];
  for (const cs of CASES) {
    const noimg = cs.endsWith('-noimg'), c0 = cs.replace(/-noimg$/, ''), phone = c0.startsWith('phone-'), lv = c0.replace(/^phone-/, '').replace(/-nok$/, ''), nok = c0.endsWith('-nok');
    const q = `?q=${lv}` + (phone ? `&mobile=1&ktx=${nok ? 0 : 1}` : '') + (noimg ? '&imgfree=0' : '');
    const ctx = await b.newContext({ viewport: phone ? { width: 844, height: 390 } : { width: 1280, height: 800 }, permissions: ['camera'], serviceWorkers: 'block' });
    await ctx.addInitScript(HOOK);
    const p = await ctx.newPage(), errs = [], glbs = new Set(); let crashed = false;
    p.on('pageerror', e => errs.push(e.message.slice(0, 160)));
    p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push(m.text().slice(0, 160)); });
    p.on('crash', () => { crashed = true; });
    p.on('response', r => { const u = r.url(); if (/\.glb(\?|$)/.test(u)) { const k = u.split('/assets/models/')[1]; if (k) glbs.add(k.split('?')[0]); } });
    const cdp = await ctx.newCDPSession(p); await cdp.send('HeapProfiler.enable');
    const heap = async () => { try { await cdp.send('HeapProfiler.collectGarbage'); const h = await cdp.send('Runtime.getHeapUsage'); return +(h.usedSize / 2 ** 20).toFixed(1); } catch (e) { return null; } };
    const snap = async (tag, only = 'game') => ({ tag, ...(await p.evaluate(o => globalThis.__glmSum(o), only)), img: await p.evaluate(l => (globalThis.__runeImg ? globalThis.__runeImg(l) : null), !!process.env.IMGLIST), heapMB: await heap() });
    const t0 = Date.now(); const rec = { case: cs, url: q, snaps: [] };
    try {
      await p.goto(`http://127.0.0.1:${PORT}/index.html${q}`, { waitUntil: 'load' });
      await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 240000 });
      await p.waitForTimeout(8000); rec.snaps.push(await snap('開場'));
      await p.evaluate(() => document.getElementById('tStart').click());
      await p.waitForTimeout(30000); rec.snaps.push(await snap('劇情 30 秒'));
      // 遊戲的模組沒有全域變數 → 自己開一個 WebGLRenderer（同樣掛勾、分開計），把 15 種怪物＋6 個人物（跟遊戲共用同一份快取）放進去畫一次＝模型本身的顯示卡用量
      rec.load = await p.evaluate(async () => {
        const r = {}; const v = '?v=' + (document.querySelector('script[type=importmap]').textContent.match(/\?v=([^"]+)"/) || [0, ''])[1];
        const THREE = await import('three');
        const cv = document.createElement('canvas'); cv.width = 64; cv.height = 64;
        const rd = new THREE.WebGLRenderer({ canvas: cv }); globalThis.__myGL = rd.getContext();
        const sc = new THREE.Scene(), cam = new THREE.PerspectiveCamera(60, 1, 0.1, 100); cam.position.set(0, 1.5, 12); sc.add(new THREE.DirectionalLight(0xffffff, 2));
        try { const m = await import('/fx3d/glbmon.js' + v); await m.preload(m.TYPES, false); r.mon = m.TYPES.filter(t => m.has(t)).length; m.TYPES.forEach((t, i) => { try { const o = m.createMonster(t); o.obj.position.set((i % 5) * 2 - 4, 0, -Math.floor(i / 5) * 2); sc.add(o.obj); } catch (e) {} }); } catch (e) { r.mon = 'ERR ' + e.message; }
        try { const c = await import('/fx3d/chars.js' + v); let i = 0; for (const id of ['01-hero', '03-fiancee', '04-baker', '05-flower-girl', '06-crafter', '13-guard']) { const g = await c.loadChar(id); g.obj.position.set(i++ - 2.5, 0, 3); sc.add(g.obj); } r.chars = i; } catch (e) { r.chars = 'ERR ' + e.message; }
        rd.render(sc, cam); await new Promise(ok => setTimeout(ok, 1500)); rd.render(sc, cam); r.prog = rd.info.programs ? rd.info.programs.length : null; r.mem = { ...rd.info.memory };
        return r;
      });
      await p.waitForTimeout(3000); rec.snaps.push(await snap('模型（自己的 context）', 'mine')); rec.snaps.push(await snap('遊戲（同時）'));
      // V0.3.16：再等 35 秒（「上傳完 2 秒放」「沒上傳過 30 秒放」都到期）＝穩定後還留著多少解碼副本
      await p.waitForTimeout(35000); rec.snaps.push(await snap('35 秒後（穩定）'));
    } catch (e) { rec.err = e.message.slice(0, 200); }
    rec.crashed = crashed; rec.errs = errs.slice(0, 5); rec.glb = [...glbs].sort(); rec.sec = Math.round((Date.now() - t0) / 1000);
    console.log(JSON.stringify(rec)); out.push(rec);
    await ctx.close();
  }
  await b.close(); srv.close();
  fs.writeFileSync(path.resolve(ROOT, OUT), JSON.stringify(out, null, 1));
})().catch(e => { console.error(e); srv.close(); process.exit(2); });
