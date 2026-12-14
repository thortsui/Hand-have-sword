// 每根手指「伸直／彎曲」判斷可靠度測試（V0.3.12 自訂手勢前置實驗，結果寫在 docs/experiments/FINGER_STATE.md）
// 做法：3D 測試手（tests/hand-rig.html）擺出 32 種五指組合（拇、食、中、無名、小 各 伸直／彎曲）
//   × 角度 × 距離 × 左右手（左手＝把右手模型左右鏡像）× 手形 × 不完全程度 → 真的 MediaPipe（gr）→ 遊戲 classify() 算出的每指伸直度 F5（0～1）
// 標準答案＝3D 手真正擺的姿勢（不是 MediaPipe）。每一筆存成一行 JSON，之後用 tests/finger-state-report.js 算正確率和混淆矩陣。
// 用法（在專案資料夾）：node tests/finger-state-test.js [port] [輸出檔.jsonl]
// 環境變數（都可不填）：
//   ANG=0,1,2…   只跑這些角度（索引見 ANGLES）；預設全部 8 個
//   DIST=0,1,2   距離：0 近（約 37 公分）、1 中（45 公分）、2 遠（80 公分）；預設全部
//   HANDS=R,L    右手／左手；預設兩隻
//   SHAPES=0,2…  手形（索引見 SHAPES，跟 run-hand-variants.js 一樣）；預設只有 0 標準
//   IMP=0,0.25   不完全程度：伸直的手指往彎的方向偏、彎的手指沒握緊（0＝完整）；預設 0
//   COMBOS=0-31  只跑這些組合（位元：拇=16 食=8 中=4 無名=2 小=1，1＝伸直）；預設全部 32 種
//   FRAMES=8     每一題餵幾張畫面給遊戲（遊戲有平滑）；最後 4 張的 F5 都記下來（看穩不穩）
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8795), OUT = process.argv[3] || path.join(__dirname, 'finger-state.jsonl');
const SHAPES = [
  ['標準', {}], ['長手指', { finger: 1.25 }], ['短胖手', { finger: 0.8, palmW: 1.2, thick: 1.4 }], ['寬手掌', { palmW: 1.25 }],
  ['小手', { size: 0.75 }], ['大手', { size: 1.25 }], ['細長手', { finger: 1.2, palmW: 0.85, thick: 0.85 }], ['短拇指', { thumb: 0.8 }],
];
const ANGLES = [['正面', {}], ['往前倒 30°', { rx: 30 }], ['往後倒 30°', { rx: -30 }], ['左轉 45°', { ry: 45 }], ['右轉 45°', { ry: -45 }], ['平面轉 30°', { rz: 30 }], ['斜著混合', { rx: 20, ry: 30, rz: -20 }], ['手背朝鏡頭', { ry: 180 }]];
const DISTS = [['近', 0.08], ['中', 0], ['遠', -0.35]];
const list = (v, def) => (v == null || v === '' ? def : v.split(',').map(s => s.trim()));
const idx = (v, n) => list(v, null) ? list(v).map(Number) : [...Array(n).keys()];
const ANG = idx(process.env.ANG, ANGLES.length), DIST = idx(process.env.DIST, DISTS.length), HANDS = list(process.env.HANDS, ['R', 'L']);
const SH = idx(process.env.SHAPES || '0', SHAPES.length), IMP = list(process.env.IMP, ['0']).map(Number), FRAMES = +(process.env.FRAMES || 8);
let COMBOS = [...Array(32).keys()];
if (process.env.COMBOS) { COMBOS = []; for (const part of process.env.COMBOS.split(',')) { const [a, b] = part.split('-').map(Number); for (let k = a; k <= (b == null ? a : b); k++) COMBOS.push(k); } }
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const ver = await pg.evaluate(() => document.getElementById('game').contentWindow.document.getElementById('ver').textContent.replace('⟳', '').trim());
  await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); });
  const out = fs.createWriteStream(OUT, { flags: 'a' }); const t0 = Date.now(); let n = 0, miss = 0;
  const total = SH.length * HANDS.length * ANG.length * DIST.length * IMP.length * COMBOS.length;
  console.log(`遊戲 ${ver}；共 ${total} 題，每題 ${FRAMES} 張畫面`);
  for (const si of SH) for (const hand of HANDS) for (const ai of ANG) for (const di of DIST) for (const u of IMP) for (const combo of COMBOS) {
    const rec = await pg.evaluate(async ([shape, hand, ao, z, u, combo, FRAMES]) => {
      // 組合 → 3D 手的關節角度（度）。伸直的手指照「張開」稍微分開，彎的照「握拳」；拇指伸直＝往外張，彎＝扣在掌心
      const C = [85, 100, 55, 0], SPREAD = [-10, -3, 3, 10], T_EXT = { abd: -35, cmc: -5, mcp: 0, ip: 0 }, T_IN = { abd: 10, cmc: 45, mcp: 35, ip: 30 };
      const bits = [16, 8, 4, 2, 1].map(m => (combo & m ? 1 : 0));   // [拇, 食, 中, 無名, 小]
      const f = [1, 2, 3, 4].map(j => (bits[j] ? [C[0] * u, C[1] * u, C[2] * u, SPREAD[j - 1]] : [C[0] * (1 - u), C[1] * (1 - u), C[2] * (1 - u), 0]));
      const tA = bits[0] ? T_EXT : T_IN, tB = bits[0] ? T_IN : T_EXT, t = {}; for (const k of ['abd', 'cmc', 'mcp', 'ip']) t[k] = tA[k] + (tB[k] - tA[k]) * u;
      setHandShape(shape); rig.pivot.scale.set(hand === 'L' ? -1 : 1, 1, 1); resetGame();
      const S = document.getElementById('game').contentWindow.__sim, f5s = [];
      let last = null;
      for (let i = 0; i < FRAMES; i++) {
        rig.setPose(f, t); place({ y: -0.01, z, ...ao }); rig.render(); const r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true);
        if (i >= FRAMES - 4) { last = S.dbg(`(() => { const k = G.findIndex(g => g && g.raw && g.raw.m && lastHands[G.indexOf(g)] && lastHands[G.indexOf(g)].visible); if (k < 0) return null; const m = G[k].raw.m; return { f5: m.f5, trO: m.trO, latT: m.latT, reach: m.reach, pips: m.pips, thumbX: m.thumbX, ps: G[k].ps, hd: (lastHands[k] || {}).hd || null }; })()`); f5s.push(last ? last.f5 : null); }
      }
      rig.pivot.scale.set(1, 1, 1); setHandShape({});
      return { bits, f5s, last };
    }, [SHAPES[si][1], hand, ANGLES[ai][1], DISTS[di][1], u, combo, FRAMES]);
    n++; if (!rec.last) miss++;
    out.write(JSON.stringify({ ver, shape: SHAPES[si][0], hand, ang: ANGLES[ai][0], dist: DISTS[di][0], imp: u, combo, ...rec }) + '\n');
    if (n % 32 === 0 || n === total) console.log(`PROGRESS ${n}/${total} 沒偵測到=${miss} ${((Date.now() - t0) / n / 1000).toFixed(1)} 秒/題`);
  }
  out.end(); console.log(`DONE ${n} 題，沒偵測到 ${miss}`);
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
