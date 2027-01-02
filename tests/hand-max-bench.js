// 手部辨識「極限」多手穩定度測試（V0.3.62）：真人照片（HaGRID，每張只有一隻手）拼成 1920×1080、最多 8 個人的模擬鏡頭影片
//   → 遊戲「真的 Worker 程式」（wkSrc()）→ 遊戲 ?sim 的分槽、平滑、手勢判定（多人共用打開）。時間是模擬的（每張 33 毫秒），電腦快慢不影響結果。
// 用法：node tests/hand-max-bench.js <port> <輸出.json>
//   環境變數：GAME 遊戲資料夾、PT 照片資料夾（<id>.jpg）、LIST 照片清單（id、pose、bbox）、HP 網址 ?hp=（quality／max）、L 送辨識的長邊、Q 其他網址參數、
//     SOLO=1 單人規則（2 隻手，只看沒有手那幾段的假手）、SC 幾段、FR 每段幾張、SEED、ARGS 瀏覽器參數（空白分隔）、SHOT 存一張畫面、MJPEG 把第 0 段存成影片（給 tests/hand-max-game-test.js 當假鏡頭）、REP 試參數用（換掉 Worker 原始碼裡的字，例如 "MX_OK = 3=>>MX_OK = 2"，;; 分隔）
// 每段 8 格（4×2）：第 0、3、6… 段 8 隻手；1、4… 段 4 隻手（另外 4 格的手用色塊蓋掉）；2、5… 段 0 隻手（全部蓋掉，量假手）。
//   每隻手有慢速移動＋縮放＋轉動＋亮度變化＋雜訊；中間兩次快速揮動（動態模糊）；後段手收起來 15 張再出現（量殘影、重新抓到要多久）
// 分析：node tests/hand-max-sum.js <json…>
let pw; for (const m of ['playwright', 'playwright-core', require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')]) try { pw = require(m); break; } catch (e) {}
const http = require('http'), fs = require('fs'), path = require('path');
const port = +process.argv[2] || 8890, OUT = process.argv[3] || 'hand-max.json', E = process.env;
const GAME = E.GAME || path.join(__dirname, '..'), PT = E.PT, HP = E.HP || 'quality', L = +(E.L || 800), SC = +(E.SC || 9), FR = +(E.FR || 120), SEED = +(E.SEED || 1);
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.css': 'text/css' };
const srv = http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]); if (u === '/') u = '/index.html'; const f = u.startsWith('/photo/') ? path.join(PT, path.basename(u)) : path.join(GAME, u);
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
let sd = SEED * 7919 + 13; const rnd = () => (sd = (sd * 16807) % 2147483647) / 2147483647;
const LIST = JSON.parse(fs.readFileSync(E.LIST)).filter(x => x.bbox[3] > 0.1 && x.bbox[3] < 0.3);
for (let i = LIST.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [LIST[i], LIST[j]] = [LIST[j], LIST[i]]; }
(async () => {
  const b = await pw.chromium.launch({ executablePath: E.CHROME || undefined, args: (E.ARGS || '--use-angle=d3d11 --enable-gpu --ignore-gpu-blocklist').split(' ') });
  const p = await b.newPage({ viewport: { width: 1000, height: 600 } }), errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(`http://localhost:${port}/index.html?sim&hp=${HP}${E.Q ? '&' + E.Q : ''}`, { timeout: 120000 });
  await p.waitForFunction(() => window.__sim, null, { timeout: 180000 });
  const info = await p.evaluate(async ([L, REP, SOLO]) => {
    const S = __sim, c = document.createElement('canvas'), g = c.getContext('webgl2'), x = g.getExtension('WEBGL_debug_renderer_info');
    S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); S.share(!SOLO);
    const buf = await S.dbg('fetchModel(GMODEL)'), cfg = S.dbg('hpCfg()');
    // 遊戲的 Worker 原始碼，只把時鐘換成模擬的時間
    let ws = S.dbg('wkSrc()'); for (const q of REP.split(';;').filter(Boolean)) { const [a, b] = q.split('=>>'); if (!ws.includes(a)) throw new Error('REP 找不到 ' + a); ws = ws.replaceAll(a, b); }
    const src = 'self.__t = 1;' + ws.replaceAll('performance.now()', '(self.__t += 0.001)') + ';const __om = self.onmessage; self.onmessage = e => { if (e.data.now) self.__t = e.data.now; return __om(e); };';
    const w = window.__w = new Worker(URL.createObjectURL(new Blob([src], { type: 'text/javascript' }))), wait = t => new Promise((ok, no) => { w.onmessage = e => { if (e.data.t === 'err') no(new Error(e.data.at + ':' + e.data.m)); else if (e.data.t === t) ok(e.data); }; w.onerror = e => no(new Error(e.message)); });
    window.__wait = wait; let q = wait('ready'); w.postMessage({ t: 'init', buf: buf.slice(), nh: cfg.nh, roi: cfg.roi, far: SOLO ? 0 : 1, max: !!cfg.max }); await q; if (cfg.roi) { q = wait('roiok'); w.postMessage({ t: 'roi' }); await q; }
    window.__T = 1000; const cv = window.__cv = document.createElement('canvas'); cv.width = 1920; cv.height = 1080; window.__L = L;
    window.__nz = Array.from({ length: 5 }, (_, q) => { const c = document.createElement('canvas'); c.width = 1920; c.height = 1080; const g = c.getContext('2d'), d = g.createImageData(1920, 1080); let r = 12345 + q * 777; for (let i = 0; i < d.data.length; i += 4) { r = (r * 1103515245 + 12345) & 0x7fffffff; const v = (r >> 16) & 255; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 14; } g.putImageData(d, 0, 0); return c; });
    return { gpu: x ? g.getParameter(x.UNMASKED_RENDERER_WEBGL) : '', cfg, ver: S.dbg('APP_VER') };
  }, [L, E.REP || '', !!E.SOLO]);
  console.log(JSON.stringify(info)); const res = []; let n = 0;
  for (let s = 0; s < SC; s++) {
    const ppl = LIST.slice(n, n += 8).map((x, i) => ({ ...x, on: s % 3 === 0 ? true : s % 3 === 1 ? i % 2 === (i > 3 ? 1 : 0) : false, sw: [25 + Math.floor(rnd() * 15), 50 + Math.floor(rnd() * 15)], hide: 78 + Math.floor(rnd() * 10), ph: rnd() * 6, dir: rnd() * 6.28 }));
    const r = await p.evaluate(async ([ppl, FR, shot]) => {
      const S = __sim, x = __cv.getContext('2d'), im = await Promise.all(ppl.map(async q => { const i = new Image(); i.src = '/photo/' + q.id + '.jpg'; await i.decode(); return i; }));
      const step = async r => { S.mpFrame(r, 1920 / 1080, 1 / 30, true); };
      for (let i = 0; i < 40; i++) { __T += 33.3; x.fillStyle = '#333'; x.fillRect(0, 0, 1920, 1080); if (i < 12 || i > 36) { const q = __wait('res'); const bmp = await createImageBitmap(__cv, { resizeWidth: __L, resizeHeight: Math.round(__L * 9 / 16) }); __w.postMessage({ t: 'frame', bmp, full: true, now: __T }, [bmp]); await step((await q).r); } else await step({ landmarks: [], worldLandmarks: [], gestures: [] }); }
      S.slotReset(); const out = []; let png = null, ms = 0;
      for (let f = 0; f < FR; f++) { __T += 33.3; const T = f / 30, gt = [];
        x.setTransform(1, 0, 0, 1, 0, 0); x.globalAlpha = 1; x.fillStyle = '#39404a'; x.fillRect(0, 0, 1920, 1080);
        ppl.forEach((q, i) => { const I = im[i], TX = (i % 4) * 480, TY = i < 4 ? 0 : 540, B = q.bbox, s0 = Math.max(480 / I.width, 540 / I.height), hx = (B[0] + B[2] / 2) * I.width, hy = (B[1] + B[3] / 2) * I.height;
          // 揮動：8 張來回 170 像素，每張疊 6 層做動態模糊
          const off = t => { let o = [22 * Math.sin(t * 2.6 + q.ph), 14 * Math.sin(t * 3.3 + q.ph + 1)]; for (const a of q.sw) { const u = (t * 30 - a) / 8; if (u > 0 && u < 1) { const m = 170 * Math.sin(u * Math.PI); o[0] += m * Math.cos(q.dir); o[1] += m * 0.6 * Math.sin(q.dir); } } return o; };
          const swing = q.sw.some(a => f > a && f < a + 8), hid = q.on && f >= q.hide && f < q.hide + 15, sc = s0 * (1 + 0.05 * Math.sin(T * 2.1 + q.ph)), an = 0.09 * Math.sin(T * 1.9 + q.ph), N = swing ? 6 : 1; 
          x.save(); x.beginPath(); x.rect(TX, TY, 480, 540); x.clip(); x.filter = `brightness(${(1 + 0.05 * Math.sin(T * 9 + q.ph)).toFixed(3)})`;
          const cx0 = TX + Math.min(Math.max(hx * s0 + (480 - I.width * s0) / 2, 110), 370), cy0 = TY + Math.min(Math.max(hy * s0 + (540 - I.height * s0) / 2, 110), 430);
          for (let k = 0; k < N; k++) { const o = off(T + (k / N - 0.5) * 0.5 / 30 * (N > 1 ? 1 : 0)); x.save(); x.globalAlpha = 1 / (k + 1); x.translate(cx0 + o[0], cy0 + o[1]); x.rotate(an); x.scale(sc, sc); x.drawImage(I, -hx, -hy);
            if (!q.on || hid) { x.filter = 'none'; x.fillStyle = '#6b7078'; const w = B[2] * I.width, h = B[3] * I.height; x.fillRect(-w * 0.65, -h * 0.65, w * 1.3, h * 1.3); } x.restore(); }
          x.restore(); const o = off(T); gt.push({ i, x: cx0 + o[0], y: cy0 + o[1], s: Math.max(B[2] * I.width, B[3] * I.height) * sc, on: q.on && !hid, sw: swing }); });
        x.drawImage(__nz[f % 5], 0, 0); if (shot && (f === 10 || shot > 1)) (png = png || []).push(__cv.toDataURL('image/jpeg', 0.8));
        const q = __wait('res'), bmp = await createImageBitmap(__cv, { resizeWidth: __L, resizeHeight: Math.round(__L * 9 / 16), resizeQuality: 'medium' }), t0 = performance.now(); __w.postMessage({ t: 'frame', bmp, full: true, now: __T }, [bmp]); const d = await q; ms += performance.now() - t0;
        if (d.mxErr) window.__mxErr = d.mxErr; await step(d.r); const sl = S.dbg('lastHands.map((h, i) => h && h.visible ? [i, h.sx, h.sy, G[i].ps] : null).filter(Boolean)');
        out.push({ gt: gt.map(g => [Math.round(g.x), Math.round(g.y), Math.round(g.s), g.on ? 1 : 0, g.sw ? 1 : 0]), raw: d.r.landmarks.map(l => [Math.round((l[0].x + l[9].x) / 2 * 1920), Math.round((l[0].y + l[9].y) / 2 * 1080)]), sl: sl.map(q => [q[0], Math.round((0.5 - q[1] / (16 / 9)) * 1920), Math.round((0.5 - q[2]) * 1080), q[3]]) }); }
      return { out, png, ms: ms / FR }; }, [ppl, FR, s ? 0 : E.MJPEG ? 2 : E.SHOT ? 1 : 0]);
    if (r.png) fs.writeFileSync(E.MJPEG || E.SHOT, Buffer.concat(r.png.map(q => Buffer.from(q.split(',')[1], 'base64'))));
    res.push({ ppl: ppl.map(q => ({ id: q.id, pose: q.pose, on: q.on, hide: q.hide })), fr: r.out, ms: r.ms }); console.log(s + 1 + '/' + SC, r.ms.toFixed(1) + 'ms', (await p.evaluate(() => window.__mxErr)) || '');
  }
  fs.writeFileSync(OUT, JSON.stringify({ info, HP, L, Q: E.Q || '', SEED, errs, res })); if (errs.length) console.log('頁面錯誤', errs); await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
