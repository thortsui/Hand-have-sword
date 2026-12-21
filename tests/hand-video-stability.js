// v2（12-20 驗收）：PT 可換、每張記 wall（毫秒）。真手照片手勢測試（第四輪，12-20）：HaGRID 真人照片 → 真的 MediaPipe（.task 可換）→ 遊戲 ?sim 的手勢判定（跟 512 題同一套頁面、同一套遊戲規則）
// 用法：node run-photo.js <port> <part> <parts> <輸出 json>；環境變數 TASK＝換成的 .task、FR＝每張照片餵幾張畫面（預設 8）
// 每張照片：先餵 2 張全黑畫面（清掉上一張的追蹤）→ resetGame → 照片等比縮放置中貼到 640×480（黑邊）餵 FR 張 → 讀遊戲認成的手勢
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const port = +process.argv[2], PART = +process.argv[3], PARTS = +process.argv[4], OUT = process.argv[5], FR = +(process.env.FR || 8);
const PT = process.env.PT || "/mhm/data/photo_test2", LIST = JSON.parse(fs.readFileSync(PT + '/list.json'));
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html';
  const f = u.startsWith('/photo/') ? path.join(PT, path.basename(u)) : path.join('/game', decodeURIComponent(u));
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
const NP = +(process.env.NP || 8), SC = +(process.env.SC || 1), STEP = +(process.env.STEP || 1); { const c = {}; const L2 = LIST.filter(x => (c[x.pose] = (c[x.pose] || 0) + 1) <= NP * PARTS && c[x.pose] % PARTS === PART % PARTS); LIST.length = 0; LIST.push(...L2); }
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  if (process.env.TASK) { const body = fs.readFileSync(process.env.TASK); await pg.route('**/gesture_recognizer.task', r => r.fulfill({ body, contentType: 'application/octet-stream', headers: { 'access-control-allow-origin': '*' } })); console.log('TASK 換成 ' + process.env.TASK + ' ' + body.length); }
  // 讓偵測改讀我們的畫布（只改測試頁，不動遊戲）
  await pg.route('**/tests/hand-rig.html*', async r => { const res = await r.fetch(); let t = await res.text(); const A = 'const detIn = () => { ';
    if (!t.includes(A)) throw new Error('hand-rig.html 找不到 detIn'); t = t.replace(A, A + 'if (window.__detSrc) return window.__detSrc; '); r.fulfill({ response: res, body: t }); });
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const ver = await pg.evaluate(() => document.getElementById('game').contentWindow.document.getElementById('ver').textContent.replace('⟳', '').trim());
  await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;');
    const c = document.createElement('canvas'); c.width = 640; c.height = 480; window.__pc = c; const k = document.createElement('canvas'); k.width = 640; k.height = 480; const x = k.getContext('2d'); x.fillStyle = '#000'; x.fillRect(0, 0, 640, 480); window.__blk = k; });
  const res = []; const t0 = Date.now();
  for (const it of LIST) {
    const tw = Date.now(); const r = await pg.evaluate(async ([id, FR, pose, SC, STEP, MASK, bbox]) => {
      const img = new Image(); img.src = '/photo/' + id + '.jpg'; await img.decode();
      const x = __pc.getContext('2d'), S = document.getElementById('game').contentWindow.__sim, s0 = Math.min(640 / img.width, 480 / img.height) * SC;
      window.__nz || (window.__nz = Array.from({ length: 6 }, (_, q) => { const c = document.createElement('canvas'); c.width = 640; c.height = 480; const g = c.getContext('2d'), d = g.createImageData(640, 480); let r = 12345 + q * 777; for (let i = 0; i < d.data.length; i += 4) { r = (r * 1103515245 + 12345) & 0x7fffffff; const v = (r >> 16) & 255; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 16; } g.putImageData(d, 0, 0); return c; }));
      window.__detSrc = __blk; for (let i = 0; i < 2; i++) await detectA();
      resetGame(); window.__detSrc = __pc; const seq = [], pts = [], wz = [], hd = []; let det = 0, n2 = 0;
      for (let i = 0; i < FR; i++) { const T = i * STEP / 30, dx = 30 * Math.sin(T * 2.6), dy = 18 * Math.sin(T * 3.3 + 1), sc = s0 * (1 + 0.05 * Math.sin(T * 2.1 + 2)), an = 0.09 * Math.sin(T * 1.9 + 0.5);
        x.setTransform(1, 0, 0, 1, 0, 0); x.fillStyle = '#444'; x.fillRect(0, 0, 640, 480); x.translate(320 + dx, 240 + dy); x.rotate(an); x.scale(sc, sc); x.filter = `brightness(${(1 + 0.04 * Math.sin(T * 9)).toFixed(3)})`; x.drawImage(img, -img.width / 2, -img.height / 2); if (MASK) { const B = bbox, W = img.width, H = img.height, m = 0.25; x.filter = 'none'; x.fillStyle = '#6b6258'; x.fillRect(-W / 2 + (B[0] - B[2] * m) * W, -H / 2 + (B[1] - B[3] * m) * H, B[2] * (1 + 2 * m) * W, B[3] * (1 + 2 * m) * H); } x.filter = 'none'; x.setTransform(1, 0, 0, 1, 0, 0); x.drawImage(__nz[i % 6], 0, 0);
        const d = await detectA(); const L = (d.landmarks || [])[0]; if (L) det++; if ((d.landmarks || []).length > 1) n2++;
        S.mpFrame(d, 640 / 480, STEP / 30, true);
        seq.push(S.dbg(`(() => { const hi = lastHands.findIndex(x => x && x.visible); return hi < 0 ? 'none' : G[hi].ps; })()`));
        const H = ((d.handedness || d.handednesses || [])[0] || [])[0]; hd.push(H ? H.categoryName[0] : '-');
        if (L) { const c = Math.cos(-an), q = Math.sin(-an); pts.push(L.map(p => { const X = p.x * 640 - 320 - dx, Y = p.y * 480 - 240 - dy; return [(X * c - Y * q) / sc, (X * q + Y * c) / sc]; })); const W = (d.worldLandmarks || [])[0]; wz.push(W ? [4, 8, 12, 16, 20].map(k => W[k].z - W[0].z) : null); } else { pts.push(null); wz.push(null); } }
      // 抖動：去掉已知動作後，相鄰三張的二階差（高頻）÷ √6，除以手掌長
      let j = 0, jn = 0, jt = 0, jtn = 0, z = 0, zn = 0, jump = 0; for (let i = 6; i < FR; i++) { const A = pts[i - 2], B = pts[i - 1], C = pts[i]; if (!A || !B || !C) continue; const pl = Math.hypot(C[9][0] - C[0][0], C[9][1] - C[0][1]) || 1; let mx = 0;
        for (let k = 0; k < 21; k++) { const e = Math.hypot(A[k][0] - 2 * B[k][0] + C[k][0], A[k][1] - 2 * B[k][1] + C[k][1]) / Math.sqrt(6) / pl; j += e * e; jn++; if (k % 4 === 0 && k) { jt += e * e; jtn++; } mx = Math.max(mx, Math.hypot(C[k][0] - B[k][0], C[k][1] - B[k][1]) / pl); }
        if (mx > 0.35) jump++; if (wz[i] && wz[i - 1] && wz[i - 2]) for (let k = 0; k < 5; k++) { const e = (wz[i - 2][k] - 2 * wz[i - 1][k] + wz[i][k]) / Math.sqrt(6); z += e * e; zn++; } }
      const late = seq.slice(Math.ceil(20 / STEP)), lh = hd.filter(q => q !== '-'); let fl = 0; for (let i = 1; i < late.length; i++) if (late[i] !== late[i - 1]) fl++; let hf = 0; for (let i = 1; i < lh.length; i++) if (lh[i] !== lh[i - 1]) hf++;
      return { det, n2, FR, jit: Math.sqrt(j / (jn || 1)) * 100, tip: Math.sqrt(jt / (jtn || 1)) * 100, z: Math.sqrt(z / (zn || 1)) * 1000, jump, flips: fl, lateN: late.length, good: late.filter(q => q === pose).length, hf, seq: late.join(',') }; }, [it.id, FR, it.pose, SC, STEP, !!process.env.MASK, it.bbox]);
    res.push({ id: it.id, cls: it.cls, pose: it.pose, wall: Date.now() - tw, ...r });
    if (res.length % 50 === 0) console.log(res.length + '/' + LIST.length, Math.round((Date.now() - t0) / 1000) + 's', );
  }
  fs.writeFileSync(OUT, JSON.stringify({ ver, task: process.env.TASK || 'orig', FR, ms: await pg.evaluate(() => window.detMs), res }));
  console.log('WROTE ' + OUT); await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
