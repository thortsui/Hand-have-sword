// V0.3.16 記憶體修正的驗證（docs/experiments/MODEL_AUDIT_V0316.md「修正」一節）
//   pix-<情境>：同一個人物畫面，imgfree=0（舊行為）和 1（上傳後放掉解碼副本）各畫一次，逐像素比對；
//              imgfree=1 再測「WebGL 畫面遺失 → 恢復」「同一張圖換取樣設定（clone＋wrapS）」都要畫得跟原本一樣
//   desk-android／desk-iphone／desk-pc：模擬手機開「電腦版網站」（UA 變桌機、有觸控、手機螢幕）→ lod.js 要當成手機（載 _k KTX2 版）；一般電腦不能被誤判
//   ktx-fail：手機高畫質，擋掉 basis_transcoder（KTX2 解碼器載不到＝真的不能用）→ 要退回原檔＋縮圖，console 有說明，量記憶體
//   shot-<情境>：開場 8 秒的遊戲截圖（縮到長邊 480，給人眼看畫面沒變）
// 用法：node tests/model-mem-fix-v0316.js [port] [項目,…]；一定要經 python docs/experiments/scratch_backup/local_run.py 跑（筆電防閃退）
const http = require('http'), fs = require('fs'), path = require('path');
let pw, sharp; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
try { sharp = require('sharp'); } catch (e) { sharp = require(path.join(process.env.APPDATA || '', 'npm/node_modules/sharp')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8977);
const ITEMS = (process.argv[3] || 'pix-high,pix-phone-nok,desk-android,desk-iphone,desk-pc,ktx-fail,shot-high,shot-high-noimg,shot-low,shot-low-noimg').split(',');
const OUTD = path.join(ROOT, 'docs/experiments/model_audit/fix_v0316'); fs.mkdirSync(OUTD, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.bin': 'application/octet-stream', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.wav': 'audio/wav' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--enable-precise-memory-info', '--js-flags=--expose-gc'];
const UA_ANDROID_DESK = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const UA_IPHONE_DESK = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15';
const UA_PC = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';

// 自己開一個 renderer 畫主角＋未婚妻（固定鏡頭、不播動畫），回傳 PNG dataURL；imgfree=1 時再測「畫面遺失→恢復」「clone 換 wrapS」
const PIX = async (deep) => {
  const r = {}; const v = '?v=' + (document.querySelector('script[type=importmap]').textContent.match(/\?v=([^"]+)"/) || [0, ''])[1];
  const THREE = await import('three');
  const cv = document.createElement('canvas'); cv.width = 384; cv.height = 384;
  const rd = new THREE.WebGLRenderer({ canvas: cv, preserveDrawingBuffer: true }); rd.setPixelRatio(1);
  const sc = new THREE.Scene(), cam = new THREE.PerspectiveCamera(30, 1, 0.1, 50); cam.position.set(0, 1.45, 2.6); cam.lookAt(0, 1.3, 0);
  sc.add(new THREE.HemisphereLight(0xffffff, 0x404040, 1.5)); const dl = new THREE.DirectionalLight(0xffffff, 2); dl.position.set(1, 2, 3); sc.add(dl);
  const c = await import('/fx3d/chars.js' + v);
  const a = await c.loadChar('01-hero'), b = await c.loadChar('03-fiancee');
  a.obj.position.set(-0.35, 0, 0); b.obj.position.set(0.35, 0, 0); sc.add(a.obj, b.obj);
  const sleep = ms => new Promise(ok => setTimeout(ok, ms));
  const draw = async () => { rd.render(sc, cam); await sleep(800); rd.render(sc, cam); await sleep(200); rd.render(sc, cam); return cv.toDataURL('image/png'); };
  r.first = await draw(); await sleep(3000);
  r.img0 = globalThis.__runeImg ? globalThis.__runeImg() : null;
  if (deep) {
    // ① 畫面遺失 → 恢復：three 重建所有 GL 物件、重新上傳貼圖（解碼副本已經放掉 → 要從 Blob 重解）
    const ext = rd.getContext().getExtension('WEBGL_lose_context');
    const lost = new Promise(ok => cv.addEventListener('webglcontextlost', ok, { once: true })), back = new Promise(ok => cv.addEventListener('webglcontextrestored', ok, { once: true }));
    ext.loseContext(); await lost; await sleep(300); ext.restoreContext(); await back; await sleep(100);
    r.restored = await draw(); await sleep(1500); r.restored2 = await draw();
    r.img1 = globalThis.__runeImg();
    // ② clone 換取樣設定：同一個 Source、不同 cacheKey → three 要用另一個 GL 貼圖重新上傳
    let swapped = 0; a.obj.traverse(o => { if (o.isMesh && o.material && o.material.map && swapped < 4) { const t = o.material.map.clone(); t.anisotropy = 2; o.material = o.material.clone(); o.material.map = t; swapped++; } });
    r.swapped = swapped; r.cloned = await draw(); await sleep(1500); r.cloned2 = await draw();
    r.img2 = globalThis.__runeImg();
  }
  rd.dispose(); return r;
};
async function pngDiff(u1, u2) {   // 兩張 dataURL：最大通道差、差 > 8 的像素比例
  const raw = async u => sharp(Buffer.from(u.split(',')[1], 'base64')).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  const A = await raw(u1), B = await raw(u2); let mx = 0, n = 0; const N = A.info.width * A.info.height;
  for (let i = 0; i < N; i++) { let d = 0; for (let k = 0; k < 3; k++) d = Math.max(d, Math.abs(A.data[i * 4 + k] - B.data[i * 4 + k])); mx = Math.max(mx, d); if (d > 8) n++; }
  return { maxDiff: mx, pctOver8: +(100 * n / N).toFixed(3) };
}
const savePng = async (u, name) => { await sharp(Buffer.from(u.split(',')[1], 'base64')).png().toFile(path.join(OUTD, name)); };

(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  const out = {}; const keep = {};
  for (const it of ITEMS) {
    const t0 = Date.now(); const rec = { item: it };
    let ctxOpt = { viewport: { width: 1280, height: 800 }, permissions: ['camera'], serviceWorkers: 'block' }, q = '';
    if (it.startsWith('pix-')) q = it === 'pix-high' ? '?q=high' : '?q=high&mobile=1&ktx=0';
    if (it === 'desk-android') { q = '?q=high'; Object.assign(ctxOpt, { userAgent: UA_ANDROID_DESK, hasTouch: true, isMobile: false, viewport: { width: 980, height: 1740 }, screen: { width: 412, height: 915 }, deviceScaleFactor: 2.625 }); }
    if (it === 'desk-iphone') { q = '?q=high'; Object.assign(ctxOpt, { userAgent: UA_IPHONE_DESK, hasTouch: true, isMobile: false, viewport: { width: 980, height: 1800 }, screen: { width: 390, height: 844 }, deviceScaleFactor: 3 }); }
    if (it === 'desk-pc') { q = '?q=high'; Object.assign(ctxOpt, { userAgent: UA_PC }); }
    if (it === 'ktx-fail') { q = '?q=high&mobile=1'; ctxOpt.viewport = { width: 844, height: 390 }; }
    if (it.startsWith('shot-')) { const lv = it.replace(/^shot-/, '').replace(/-noimg$/, ''); q = `?q=${lv}` + (it.endsWith('-noimg') ? '&imgfree=0' : ''); }
    const ctx = await b.newContext(ctxOpt);
    const p = await ctx.newPage(), errs = [], warns = [], glbs = new Set(); let crashed = false;
    p.on('pageerror', e => errs.push(e.message.slice(0, 200)));
    p.on('console', m => { const t = m.text(); if (m.type() === 'error' && !/^INFO: /.test(t)) errs.push(t.slice(0, 200)); if (/\[畫質\]|KTX2|貼圖|no image data|detached|GL_INVALID|WebGL:/.test(t)) warns.push(m.type() + ': ' + t.slice(0, 220)); });
    p.on('crash', () => { crashed = true; });
    p.on('response', r => { const u = r.url(); if (/\.glb(\?|$)/.test(u)) { const k = u.split('/assets/models/')[1]; if (k) glbs.add(k.split('?')[0]); } });
    if (it === 'ktx-fail') await p.route(/basis_transcoder/, r => r.abort());
    const cdp = await ctx.newCDPSession(p);
    try {
      await p.goto(`http://127.0.0.1:${PORT}/index.html${q}`, { waitUntil: 'load' });
      await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 240000 });
      const lodInfo = () => p.evaluate(async () => { const v = '?v=' + (document.querySelector('script[type=importmap]').textContent.match(/\?v=([^"]+)"/) || [0, ''])[1]; const L = await import('/fx3d/lod.js' + v);
        return { PHONE: L.PHONE, why: L.PHONE_WHY, ktx: L.ktxOn(), texCapHero: L.texCap('chars/01-hero', 'high'), texCapNpc: L.texCap('chars/03-fiancee', 'high'), texCapStreet: L.texCap('street/street', 'high'), fallback: globalThis.__runeKtxFallback || null, img: globalThis.__runeImg ? globalThis.__runeImg() : null, maxTouch: navigator.maxTouchPoints, coarse: matchMedia('(pointer:coarse)').matches, fine: matchMedia('(any-pointer:fine)').matches, scr: [screen.width, screen.height], plat: navigator.platform, mem: navigator.deviceMemory }; });
      if (it.startsWith('pix-')) {
        await p.waitForTimeout(4000);
        for (const f of ['0', '1']) {
          // 同一個 context 不能切 imgfree（模組只讀一次網址）→ 每個設定開新分頁
          const p2 = f === '0' ? await ctx.newPage() : p;
          if (f === '0') { await p2.goto(`http://127.0.0.1:${PORT}/index.html${q}&imgfree=0`, { waitUntil: 'load' }); await p2.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns'), null, { timeout: 240000 }); await p2.waitForTimeout(4000); }
          const r = await p2.evaluate(PIX, f === '1');
          rec['f' + f] = { img0: r.img0, img1: r.img1, img2: r.img2, swapped: r.swapped };
          keep[it + f] = r; await savePng(r.first, `${it}_imgfree${f}.png`);
          if (f === '0') await p2.close();
        }
        const A = keep[it + '0'], B = keep[it + '1'];
        rec.diff_free_vs_old = await pngDiff(A.first, B.first);
        rec.diff_restore = await pngDiff(B.first, B.restored2); rec.diff_restore_firstFrame = await pngDiff(B.first, B.restored);
        rec.diff_clone = await pngDiff(B.first, B.cloned2);
        await savePng(B.restored2, `${it}_restored.png`); await savePng(B.cloned2, `${it}_cloned.png`);
        rec.lod = await lodInfo();
      } else if (it.startsWith('desk-') || it === 'ktx-fail') {
        await p.waitForTimeout(8000);
        rec.lod = await lodInfo();
        if (it === 'ktx-fail') { await p.evaluate(() => document.getElementById('tStart').click()); await p.waitForTimeout(25000); rec.lod2 = await lodInfo(); }
      } else if (it.startsWith('shot-')) {
        await p.waitForTimeout(8000);
        const buf = await p.screenshot(); await sharp(buf).resize({ width: 480 }).png().toFile(path.join(OUTD, it + '.png'));
        rec.lod = await lodInfo();
      }
    } catch (e) { rec.err = e.message.slice(0, 300); }
    rec.crashed = crashed; rec.errs = errs.slice(0, 6); rec.warns = warns.slice(0, 8); rec.glb = [...glbs].sort(); rec.sec = Math.round((Date.now() - t0) / 1000);
    console.log(JSON.stringify(rec)); out[it] = rec;
    await ctx.close();
  }
  await b.close(); srv.close();
  fs.writeFileSync(path.join(OUTD, 'result.json'), JSON.stringify(out, null, 1));
})().catch(e => { console.error(e); srv.close(); process.exit(2); });
