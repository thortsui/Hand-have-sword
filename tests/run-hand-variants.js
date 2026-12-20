// 手形 × 角度 × 手勢 的整批測試（每次改到手部偵測、骨骼、平滑、手勢判定都要跑）
// 用法（在專案資料夾）：node tests/run-hand-variants.js [port] [model]
//   model: gr (default), hl, mp-full, mp-lite, tf-full, tf-lite (see tests/hand-rig.html)
//   第 3 個參數（選填）：傳給遊戲的網址參數，例如 fm=1（打開手指小模型，要先把 finger-model.json 放在遊戲根目錄）、fm=1&fmmix=0.5
//   環境變數 IMP=0,0.25,0.4（選填）：加測「不完全的姿勢」——伸直的手指往彎的方向偏 25%／40%、握起來的手指只握到 75%／60%、拇指也往中間偏（V0.1.22 使用者要求，在規則邊緣的手勢）
//   環境變數 BG=clutter（選填）：3D 手後面換成雜亂背景（每一題換一張）
//   環境變數 SHAPE=0~7（選填）：只跑一種手形；OUTJSON=檔名（選填）：結果寫成 JSON、不寫 md（DGX 上 8 個手形同時跑再合併）
//   需要 Node 和 Playwright（找不到 playwright 時會用全域安裝的位置）。會開一個本機伺服器，載入 tests/hand-rig.html（3D 手模型 → 真的 MediaPipe → 遊戲 ?sim）。
//   環境變數 NH=10（選填）：MediaPipe 的 numHands（預設 2；遊戲「品質優先」實際用 8～10）；SKIP=2（選填）：每 2 張畫面才辨識一次（模擬降低辨識頻率，遊戲拿到的 dt 也變 2 倍）——handperf 研究用
//   環境變數 TASK=檔名（選填）：換掉手勢模型檔（見下面 newPage 那裡）
//   環境變數 PURE=1（選填）：打開遊戲的 pureFinger（手勢只看五指伸／收組合，不混原本的規則）
// 量的東西（標準答案＝測試用 3D 手模型真正的關節位置，投影到鏡頭畫面上）：
//   手勢：在遊戲裡認成的手勢對不對（每種手勢 × 每個角度）
//   MediaPipe 誤差：MediaPipe 偵測到的關節 vs 真正的關節（像素，鏡頭畫面 640×480）
//   遊戲骨骼誤差：遊戲畫出來的骨骼（經過平滑、換算）vs 真正的關節＝玩家看到的「骨骼跟畫面裡的手差多少」
//   移動中：手左右揮動時遊戲骨骼的誤差
// 結果寫到 tests/hand-variants-results.md（附日期和遊戲版本）
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8791), model = process.argv[3] || 'gr', gameQ = process.argv[4] || '';
const SHAPES = [
  ['標準', {}], ['長手指', { finger: 1.25 }], ['短胖手', { finger: 0.8, palmW: 1.2, thick: 1.4 }], ['寬手掌', { palmW: 1.25 }],
  ['小手', { size: 0.75 }], ['大手', { size: 1.25 }], ['細長手', { finger: 1.2, palmW: 0.85, thick: 0.85 }], ['短拇指', { thumb: 0.8 }],
];
const ANGLES = [['正面', {}], ['往前倒 30°', { rx: 30 }], ['往後倒 30°', { rx: -30 }], ['左轉 45°', { ry: 45 }], ['右轉 45°', { ry: -45 }], ['平面轉 30°', { rz: 30 }], ['斜著混合', { rx: 20, ry: 30, rz: -20 }], ['手背朝鏡頭', { ry: 180 }]];
const POSES = ['open', 'fist', 'sword', 'point', 'four', 'three', 'rock', 'thumb'];
const NH = +(process.env.NH || 0), SKIP = Math.max(1, +(process.env.SKIP || 1)), DUAL = +(process.env.DUAL || 0);   // DUAL=6：只有一隻手時改用 numHands 1 的辨識器，每 6 張用完整的看一次（遊戲「省電」）
const IMP = (process.env.IMP || '0').split(',').map(Number), ONE = process.env.SHAPE != null ? +process.env.SHAPE : null, OUTJSON = process.env.OUTJSON || '';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  // 環境變數 TASK＝.task 檔路徑（選填）：把測試頁下載的手勢模型（gesture_recognizer.task）換成這個檔——比較遊戲「辨識模型」的新版／省電版用（任務 mini-hand-select），例如 TASK=assets/mp/gesture_recognizer_mini-Ab_r1-op.task（.gz 也可以）
  if (process.env.TASK) { let body = fs.readFileSync(process.env.TASK); if (body[0] === 0x1f && body[1] === 0x8b) body = require('zlib').gunzipSync(body); await pg.route('**/gesture_recognizer.task', r => r.fulfill({ body, contentType: 'application/octet-stream', headers: { 'access-control-allow-origin': '*' } })); console.log('TASK 換成 ' + process.env.TASK + ' ' + body.length); }
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=${model}${process.env.BG ? '&bg=' + process.env.BG : ''}${NH ? '&nh=' + NH : ''}${DUAL ? '&dual=' + DUAL : ''}${gameQ ? '&game=' + encodeURIComponent(gameQ) : ''}&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const ver = await pg.evaluate(() => document.getElementById('game').contentWindow.document.getElementById('ver').textContent.replace('⟳', '').trim());
  await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); });
  if (process.env.PURE === '1') { await pg.evaluate(() => document.getElementById('game').contentWindow.__sim.pureFinger(true)); console.log('pureFinger 開（只看手指組合）'); }   // V0.3.14 研究：環境變數 PURE=1
  // 頁面裡用的量測工具：真正關節（投影到 640×480）、MediaPipe 關節、遊戲骨骼（投回鏡頭畫面平面）
  await pg.evaluate(() => {
    const T = rig.THREE, BN = ['wrist', 'thumb-metacarpal', 'thumb-phalanx-proximal', 'thumb-phalanx-distal', 'thumb-tip'].concat(...['index', 'middle', 'ring', 'pinky'].map(f => ['phalanx-proximal', 'phalanx-intermediate', 'phalanx-distal', 'tip'].map(s => f + '-finger-' + s)));
    window.__gt = () => { rig.scene.updateMatrixWorld(true); return BN.map(n => { const v = rig.bones[n].getWorldPosition(new T.Vector3()).project(rig.cam); return [(v.x + 1) / 2 * 640, (1 - v.y) / 2 * 480]; }); };
    window.__measure = (r) => { const S = document.getElementById('game').contentWindow.__sim, gt = __gt(), lm = (r.landmarks || [])[0]; if (!lm) return null;
      const mp = lm.map(p => [p.x * 640, p.y * 480]);
      const game = S.dbg(`(() => { const hi = lastHands.findIndex(x => x && x.visible), h = lastHands[hi]; if (!h) return null; const cam = monCam(), kk = 1, asp = 640 / 480;
        const names = ${JSON.stringify(BN)}; return { ps: G[hi].ps, pts: names.map(n => { const P = h.get(n); if (!P) return null; const v = P.clone().applyMatrix4(space.matrixWorld);
          let X = v.x, Y = v.y; if (cam.isPerspectiveCamera) { const f = cam.position.z / (cam.position.z - v.z); X = cam.position.x + (v.x - cam.position.x) * f; Y = cam.position.y + (v.y - cam.position.y) * f; }
          return [(0.5 - X / asp) * 640, (0.5 - Y) * 480]; }) }; })()`);
      const err = (a, b) => a.map((p, j) => (p && b[j] ? Math.hypot(p[0] - b[j][0], p[1] - b[j][1]) : null)).filter(x => x != null);
      return { mpErr: err(mp, gt), gameErr: game ? err(game.pts, gt) : null, ps: game ? game.ps : 'none' }; };
  });
  const med = a => { const s = a.slice().sort((x, y) => x - y); return s.length ? s[s.length >> 1] : NaN; }, mx = a => (a.length ? Math.max(...a) : NaN);
  const rows = [], angleAgg = {};
  const allRes = [];
  for (const [sn, shape] of SHAPES.filter((_, k) => ONE == null || k === ONE)) {
    const res = await pg.evaluate(async ([shape, ANGLES, POSES, IMP, SKIP]) => {
      const CURL = [85, 100, 55, 0], TMID = { abd: -10, cmc: 20, mcp: 15, ip: 12 };
      const imp = (P, u) => (!u ? P : { ...P, f: P.f.map(x => (x[0] + x[1] + x[2] > 90 ? x.map((v, k) => (k < 3 ? v * (1 - u) : v)) : x.map((v, k) => (k < 3 ? v + CURL[k] * u : v)))),
        t: Object.fromEntries([...new Set([...Object.keys(P.t), ...Object.keys(TMID)])].map(k => [k, (P.t[k] || 0) + ((TMID[k] || 0) - (P.t[k] || 0)) * u])) });
      const POSES_LIB = window.POSES; setHandShape(shape); const S = document.getElementById('game').contentWindow.__sim; const out = { ok: 0, tot: 0, miss: 0, mp: [], game: [], wrong: {}, angle: {}, imp: {}, pose: {} };
      for (const [an, ao] of ANGLES) { const A = out.angle[an] = { ok: 0, tot: 0, miss: 0, game: [] };
        for (const p of POSES) for (const u of IMP) { resetGame(); if (window.clutterBg && /bg=clutter/.test(location.search)) clutterBg(out.tot * 31 + 7); let r, m = null; const PP = imp(POSES_LIB[p], u), I = out.imp[u] || (out.imp[u] = { ok: 0, tot: 0, miss: 0 }), Q = out.pose[p + '@' + u] || (out.pose[p + '@' + u] = { ok: 0, tot: 0 });
          for (let i = 0; i < 12; i++) { applyPose(PP, { y: -0.01, ...ao }); if (i % SKIP !== SKIP - 1) continue; r = await detectA(); S.mpFrame(r, 640 / 480, SKIP / 30, true); }
          m = __measure(r); out.tot++; A.tot++; I.tot++; Q.tot++;
          if (!m) { out.miss++; A.miss++; I.miss++; continue; }
          if (m.ps === p) { out.ok++; A.ok++; I.ok++; Q.ok++; } else out.wrong[p + (u ? '(' + u + ')' : '') + '→' + m.ps] = (out.wrong[p + (u ? '(' + u + ')' : '') + '→' + m.ps] || 0) + 1;
          out.mp.push(Math.max(...m.mpErr)); if (m.gameErr) { out.game.push(Math.max(...m.gameErr)); A.game.push(Math.max(...m.gameErr)); } } }
      // 移動中：張開手左右揮（中速）
      resetGame(); const mv = []; for (let i = 0; i < 40; i++) { const t = i / 30; applyPose(POSES_LIB.open, { x: 0.08 * Math.sin(t * 6), y: 0.03 * Math.cos(t * 4), ry: 15 * Math.sin(t * 3) }); if (i % SKIP !== SKIP - 1) continue; const r = await detectA(); S.mpFrame(r, 640 / 480, SKIP / 30, true); if (i >= 8) { const m = __measure(r); if (m && m.gameErr) mv.push(Math.max(...m.gameErr)); } }
      out.move = mv; setHandShape({}); return out; }, [shape, ANGLES, POSES, IMP, SKIP]);
    allRes.push({ shape: sn, ...res });
    rows.push([sn, JSON.stringify(shape), `${res.ok}/${res.tot}`, res.miss, `${Math.round(med(res.mp))}／${Math.round(mx(res.mp))}`, `${Math.round(med(res.game))}／${Math.round(mx(res.game))}`, `${Math.round(med(res.move))}／${Math.round(mx(res.move))}`, Object.entries(res.wrong).sort((a, b) => b[1] - a[1]).slice(0, 4).map(([k, v]) => k + '×' + v).join('、') || '—']);
    for (const [an, A] of Object.entries(res.angle)) { const g = angleAgg[an] || (angleAgg[an] = { ok: 0, tot: 0, miss: 0, game: [] }); g.ok += A.ok; g.tot += A.tot; g.miss += A.miss; g.game.push(...A.game); }
    console.log(rows[rows.length - 1].join(' | '));
  }
  if (OUTJSON) { fs.writeFileSync(OUTJSON, JSON.stringify({ ver, model, gameQ, IMP, res: allRes })); console.log('WROTE ' + OUTJSON); await b.close(); srv.close(); return; }
  const ms = await pg.evaluate(() => window.detMs), dlg = await pg.evaluate(() => window.delegate || '?');
  const date = new Date().toISOString().slice(0, 10);
  let md = `\n## ${date}（遊戲 ${ver}，模型 ${model}${gameQ ? '，遊戲參數 ' + gameQ : ''}${NH ? '，numHands ' + NH : ''}${SKIP > 1 ? '，每 ' + SKIP + ' 張辨識一次' : ''}${DUAL ? '，單手輪替 ' + DUAL : ''}，${dlg}，平均每次偵測 ${ms ? ms.toFixed(1) : '?'} 毫秒）\n\n手形 × ${ANGLES.length} 個角度 × ${POSES.length} 種手勢（${POSES.join('、')}）。像素＝鏡頭畫面 640×480；「中位／最差」。\n\n| 手形 | 參數 | 手勢認對 | 沒偵測到 | MediaPipe 誤差 | 遊戲骨骼誤差（靜止） | 遊戲骨骼誤差（移動中） | 認錯最多的 |\n|---|---|---|---|---|---|---|---|\n`;
  md += rows.map(r => '| ' + r.join(' | ') + ' |').join('\n') + '\n\n各角度（所有手形合計）：\n\n| 角度 | 手勢認對 | 沒偵測到 | 遊戲骨骼誤差 中位／最差 |\n|---|---|---|---|\n';
  md += Object.entries(angleAgg).map(([an, g]) => `| ${an} | ${g.ok}/${g.tot} | ${g.miss} | ${Math.round(med(g.game))}／${Math.round(mx(g.game))} |`).join('\n') + '\n';
  const f = path.join(__dirname, 'hand-variants-results.md'); if (!fs.existsSync(f)) fs.writeFileSync(f, '# 手形 × 角度測試結果\n\n用 `node tests/run-hand-variants.js` 產生，每跑一次在下面加一段。\n');
  fs.appendFileSync(f, md); console.log(md);
  const all = rows.map(r => r[2].split('/').map(Number)); const okA = all.reduce((t, x) => t + x[0], 0), totA = all.reduce((t, x) => t + x[1], 0);
  console.log('SUMMARY ' + JSON.stringify({ model, gameQ, NH, SKIP, DUAL, dualUse: await pg.evaluate(() => window.dualUse), ms, okA, totA, miss: rows.reduce((t, r) => t + r[3], 0), mp: rows.map(r => r[4]), game: rows.map(r => r[5]), move: rows.map(r => r[6]) }));
  await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
