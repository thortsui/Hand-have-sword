// 骨骼修正模型：用公開真手資料集 FreiHAND 產生「MediaPipe 偵測的關節 vs 真正的關節」配對資料（V0.1.36）
// 用法（DGX test 容器）：node tests/train-handfix/gen.js <port> <split: training|evaluation> <起始> <筆數> <種子> <輸出 jsonl> [資料夾=/data/freihand]
// 做法：FreiHAND 的照片是 224×224 的手部特寫，貼到 640×480 的畫面（跟遊戲鏡頭一樣大）裡，隨機縮放（手在畫面上 ~100～330 像素高）、
//   隨機位置、隨機轉 ±25°、一半左右翻轉（變成左手）；背景用同一張照片放大模糊鋪滿，邊緣才不會太突兀。
//   用遊戲同一版 MediaPipe（tasks-vision 0.10.14、GestureRecognizer float16）偵測，記錄 21 個關節（像素）、3D 關節、左右手、手勢。
//   標準答案＝資料集的 3D 關節用相機內參投影到照片上，再做同樣的縮放／旋轉／翻轉。
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const [port, split, start, count, seed0, out, dir0] = process.argv.slice(2);
const DIR = dir0 || '/data/freihand', P = +port || 8811, S0 = +start || 0, N = +count || 100;
const K = JSON.parse(fs.readFileSync(path.join(DIR, split + '_K.json'))), XYZ = JSON.parse(fs.readFileSync(path.join(DIR, split + '_xyz.json')));
const NU = K.length;   // training：32560 組（照片有 4 種背景版本，共 130240 張）；evaluation：3960
let seed = (+seed0 || 1) % 2147483647; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
const proj = (k, p) => [(k[0][0] * p[0] + k[0][1] * p[1] + k[0][2] * p[2]) / p[2], (k[1][0] * p[0] + k[1][1] * p[1] + k[1][2] * p[2]) / p[2]];
const PAGE = `<!doctype html><meta charset="utf-8"><body><script type="module">
const MP = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14';
const vision = await import(MP); const fs = await vision.FilesetResolver.forVisionTasks(MP + '/wasm');
const GMODEL = 'https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task';
let rec = null; for (const d of ['GPU', 'CPU']) { try { rec = await vision.GestureRecognizer.createFromOptions(fs, { baseOptions: { modelAssetPath: GMODEL, delegate: d }, runningMode: 'IMAGE', numHands: 2, minHandDetectionConfidence: 0.5, minHandPresenceConfidence: 0.3, minTrackingConfidence: 0.3, cannedGesturesClassifierOptions: { maxResults: -1, scoreThreshold: 0 } }); break; } catch (e) { window.err = String(e); } }
const cv = document.createElement('canvas'); cv.width = 640; cv.height = 480; const c = cv.getContext('2d');
window.run = async (items) => { const res = [];
  for (const it of items) { const img = new Image(); img.src = it.url; await img.decode();
    c.setTransform(1, 0, 0, 1, 0, 0);
    if (!it.bg) { c.filter = 'blur(24px) brightness(0.8)'; c.drawImage(img, -40, -40, 720, 560); c.filter = 'none'; }
    else {   // 雜亂背景：別張照片的碎片（可能有別人的手）＋隨機色塊、線條
      c.fillStyle = it.bg.col; c.fillRect(0, 0, 640, 480);
      for (const q of it.bg.patch) { const im2 = new Image(); im2.src = q.url; try { await im2.decode(); } catch (e) { continue; }
        c.setTransform(q.m[0], q.m[1], q.m[2], q.m[3], q.m[4], q.m[5]); c.drawImage(im2, q.sx, q.sy, q.sw, q.sh, 0, 0, q.sw, q.sh); }
      c.setTransform(1, 0, 0, 1, 0, 0);
      for (const g of it.bg.shape) { c.fillStyle = c.strokeStyle = g.col; c.globalAlpha = g.a; c.lineWidth = g.lw;
        if (g.t === 0) c.fillRect(g.x, g.y, g.w, g.h); else { c.beginPath(); c.moveTo(g.x, g.y); c.lineTo(g.x + g.w, g.y + g.h); c.stroke(); } }
      c.globalAlpha = 1; }
    c.setTransform(it.m[0], it.m[1], it.m[2], it.m[3], it.m[4], it.m[5]); c.drawImage(img, 0, 0); c.setTransform(1, 0, 0, 1, 0, 0);
    const r = rec.recognize(cv);
    res.push({ lm: (r.landmarks || []).map(h => h.map(p => [p.x * 640, p.y * 480, p.z * 640])), wl: (r.worldLandmarks || []).map(h => h.map(p => [p.x, p.y, p.z])),
      hd: (r.handedness || r.handednesses || []).map(h => h[0] ? [h[0].categoryName, h[0].score] : null), ge: (r.gestures || []).map(g => g[0] ? g[0].categoryName : null) }); }
  return res; };
window.ready = !!rec;
</script>`;
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]);
  if (u === '/') { r.writeHead(200, { 'content-type': 'text/html' }); return r.end(PAGE); }
  fs.readFile(path.join(DIR, u), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': 'image/jpeg' }); r.end(d); } }); }).listen(P);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage();
  await pg.goto(`http://localhost:${P}/`); await pg.waitForFunction(() => window.ready !== undefined, null, { timeout: 180000 });
  if (!(await pg.evaluate(() => window.ready))) { console.log('MediaPipe 載入失敗', await pg.evaluate(() => window.err)); process.exit(1); }
  const fo = fs.createWriteStream(out, { flags: 'a' }); let done = 0, hit = 0; const t0 = Date.now();
  for (let a = S0; a < S0 + N; a += 40) {
    const items = [];
    for (let i = a; i < Math.min(S0 + N, a + 40); i++) {
      const u = i % NU, ver = split === 'training' ? Math.floor(rnd() * 4) : 0, idx = u + ver * NU;   // training：4 種背景版本隨機挑一個
      const sc = 0.9 + rnd() * 1.2, rot = (rnd() * 2 - 1) * 25 * Math.PI / 180, flip = rnd() < 0.5;
      const side = 224 * sc, ox = rnd() * (640 - side) + side / 2, oy = rnd() * Math.max(0, 480 - side) + side / 2;   // 照片中心放的位置
      // 照片座標 (u,v) → 畫面：先移到中心、（翻轉）、縮放、旋轉、移到 (ox,oy)
      const fx = flip ? -1 : 1, cs = Math.cos(rot) * sc, sn = Math.sin(rot) * sc;
      const m = [cs * fx, sn * fx, -sn, cs, 0, 0]; m[4] = ox - (m[0] * 112 + m[2] * 112); m[5] = oy - (m[1] * 112 + m[3] * 112);
      const gt = XYZ[u].map(p => { const [x, y] = proj(K[u], p); return [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]]; });
      // 背景：環境變數 BG＝blur（模糊同一張，預設）／clutter（雜亂）／mix（各一半）
      const BGM = process.env.BG || 'blur', clut = BGM === 'clutter' || (BGM === 'mix' && rnd() < 0.5); let bgd = null;
      if (clut) { const col = () => `hsl(${(rnd() * 360) | 0},${(rnd() * 80) | 0}%,${(15 + rnd() * 70) | 0}%)`, NI = split === 'training' ? NU * 4 : NU;
        bgd = { col: col(), patch: [], shape: [] };
        for (let k = 0, n = 6 + (rnd() * 8 | 0); k < n; k++) { const sw = 60 + rnd() * 164, sh = 60 + rnd() * 164, s2 = 0.6 + rnd() * 1.6, r2 = rnd() * 6.283, c2 = Math.cos(r2) * s2, n2 = Math.sin(r2) * s2;
          const j = (rnd() * NI) | 0; bgd.patch.push({ url: `/${split}/rgb/${String(j).padStart(8, '0')}.jpg`, sx: rnd() * (224 - sw), sy: rnd() * (224 - sh), sw, sh, m: [c2, n2, -n2, c2, rnd() * 640 - sw * s2 / 2, rnd() * 480 - sh * s2 / 2] }); }
        for (let k = 0, n = 4 + (rnd() * 10 | 0); k < n; k++) bgd.shape.push({ t: rnd() < 0.5 ? 0 : 1, col: col(), a: 0.4 + rnd() * 0.6, lw: 2 + rnd() * 14, x: rnd() * 640, y: rnd() * 480, w: (rnd() * 2 - 1) * 260, h: (rnd() * 2 - 1) * 260 }); }
      items.push({ bgd, i: idx, u, url: `/${split}/rgb/${String(idx).padStart(8, '0')}.jpg`, m, sc, rot, flip, gt, z: XYZ[u].map(p => p[2]) });
    }
    const rs = await pg.evaluate(it => window.run(it), items.map(x => ({ url: x.url, m: x.m, bg: x.bgd })));
    for (let k = 0; k < items.length; k++) { const it = items[k], r = rs[k]; done++;
      // 畫面裡可能偵測到兩隻手（模糊背景）：挑手腕～中指根中心最接近標準答案的那隻
      let best = -1, bd = 1e9; const gc = [(it.gt[0][0] + it.gt[9][0]) / 2, (it.gt[0][1] + it.gt[9][1]) / 2];
      r.lm.forEach((h, j) => { const d = Math.hypot((h[0][0] + h[9][0]) / 2 - gc[0], (h[0][1] + h[9][1]) / 2 - gc[1]); if (d < bd) { bd = d; best = j; } });
      const rec = { bg: it.bgd ? 'clutter' : 'blur', split, i: it.i, u: it.u, sc: it.sc, rot: it.rot, flip: it.flip, gt: it.gt.map(p => p.map(v => +v.toFixed(2))), gz: it.z.map(v => +v.toFixed(4)) };
      if (best >= 0) { hit++; Object.assign(rec, { mp: r.lm[best].map(p => p.map(v => +v.toFixed(2))), wl: r.wl[best].map(p => p.map(v => +v.toFixed(4))), hd: r.hd[best], ge: r.ge[best], nh: r.lm.length }); }
      fo.write(JSON.stringify(rec) + '\n');
    }
    if ((done / 40) % 10 === 0) console.log(`${done}/${N} 偵測到 ${hit}  ${((Date.now() - t0) / done).toFixed(0)} ms/張`);
  }
  fo.end(); console.log(`完成 ${done} 張，偵測到 ${hit}`); await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
