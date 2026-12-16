// 手指判斷第三批：大量「半彎」＋補角度（V0.3.14 研究，結果寫在 docs/experiments/FINGER_METHODS3_V0314.md）——由 tests/finger-state-test2.js 改來
// 3D 測試手（tests/hand-rig.html）→ 真的 MediaPipe gr → 遊戲 classify()，跟第二批同一條路。不同的地方：
//   題目是「隨機抽」（固定種子，可重現）：手形 8 種、左右手、8 個基本角度＋小抖動（左轉／右轉 45° 抽兩倍）、距離連續、32 種組合，
//   每根手指的彎曲量 bend（0＝伸直、1＝握緊）有多個等級：0、0.2、0.3、0.4 ｜ 0.6、0.7、0.8、1（避開 0.5，伸直／彎曲的答案才明確）
//   每題存：bend（連續）、bits（bend < 0.5 ＝ 1 伸直）、cls（0 伸直／1 半彎／2 全彎）、
//          seq：最後 4 張畫面每張的 MediaPipe 21 點（lm、wl）＋內建手勢分數（gest）＋遊戲 f5；raw／last 跟第二批同格式（最後一張）
// 用法：SET=H SEED=3001 N=8000 FROM=0 TO=1000 node tests/finger-state-test3.js <port> <輸出.jsonl>
//   內建手勢分數 gest：網頁版 tasks-vision 0.10.14 每隻手只回第一名（maxResults 改 8 也一樣，試過），所以存的是 {第一名: 分數}
//   PH＝每題「有半彎」的機率（預設 0.75；其餘題目全部手指完整伸直／握緊）；PF＝有半彎的題目裡每根手指半彎的機率（預設 0.7）；FRAMES 預設 6
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8795), OUT = process.argv[3] || path.join(__dirname, 'finger-state3.jsonl');
const SHAPES = [
  ['標準', {}], ['長手指', { finger: 1.25 }], ['短胖手', { finger: 0.8, palmW: 1.2, thick: 1.4 }], ['寬手掌', { palmW: 1.25 }],
  ['小手', { size: 0.75 }], ['大手', { size: 1.25 }], ['細長手', { finger: 1.2, palmW: 0.85, thick: 0.85 }], ['短拇指', { thumb: 0.8 }],
];
const ANGLES = [['正面', {}], ['往前倒 30°', { rx: 30 }], ['往後倒 30°', { rx: -30 }], ['左轉 45°', { ry: 45 }], ['右轉 45°', { ry: -45 }], ['平面轉 30°', { rz: 30 }], ['斜著混合', { rx: 20, ry: 30, rz: -20 }], ['手背朝鏡頭', { ry: 180 }]];
const AW = [1, 1, 1, 2, 2, 1, 1, 1.2];   // 角度抽中的權重：手轉 45°（第二批最弱）抽兩倍
const DISTS = [['近', 0.08], ['中', 0], ['遠', -0.35]];
const SET = process.env.SET || 'H', SEED = +(process.env.SEED || 3001), N = +(process.env.N || 100), FROM = +(process.env.FROM || 0), TO = Math.min(N, +(process.env.TO || N));
const PH = +(process.env.PH || 0.75), PF = +(process.env.PF || 0.7), FRAMES = +(process.env.FRAMES || 6);
const SH = process.env.SHAPES ? process.env.SHAPES.split(',').map(Number) : [...SHAPES.keys()];
// ---------- 題目（固定種子；先全部抽完再切 FROM～TO，所以分幾份跑結果都一樣） ----------
function mulberry(a) { return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const rnd = mulberry(SEED), U = a => (rnd() * 2 - 1) * a, pick = a => a[Math.floor(rnd() * a.length)];
const wpick = w => { let s = w.reduce((a, b) => a + b), x = rnd() * s; for (let i = 0; i < w.length; i++) { x -= w[i]; if (x < 0) return i; } return w.length - 1; };
const r3 = v => Math.round(v * 1000) / 1000;
const Q = [];
for (let q = 0; q < N; q++) {
  const si = pick(SH), hand = rnd() < 0.5 ? 'R' : 'L', ai = wpick(AW), combo = Math.floor(rnd() * 32);
  const a0 = ANGLES[ai][1], av = { rx: r3((a0.rx || 0) + U(8)), ry: r3((a0.ry || 0) + U(8)), rz: r3((a0.rz || 0) + U(10)) };
  const z = r3(-0.35 + rnd() * 0.43), di = z > 0.04 ? 0 : z > -0.17 ? 1 : 2;
  const bits = [16, 8, 4, 2, 1].map(m => (combo & m ? 1 : 0)), half = rnd() < PH;
  const bend = bits.map(b => (half && rnd() < PF ? (b ? pick([0.2, 0.3, 0.4]) : pick([0.6, 0.7, 0.8])) : (b ? 0 : 1)));
  const jit = [0, 1, 2, 3, 4].map(() => [1 + U(0.15), 1 + U(0.15), 1 + U(0.15), U(3)]);   // 每節彎曲比例小抖動（真人每節不會照固定比例彎）
  Q.push({ qid: `${SET}${q}`, si, hand, ai, av, z, di, combo, bits, bend, cls: bend.map(b => (b === 0 ? 0 : b === 1 ? 2 : 1)), half, jit: jit.map(j => j.map(r3)) });
}
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const ver = await pg.evaluate(() => document.getElementById('game').contentWindow.document.getElementById('ver').textContent.replace('⟳', '').trim());
  await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); });
  const out = fs.createWriteStream(OUT, { flags: 'a' }); const t0 = Date.now(); let n = 0, miss = 0; const total = TO - FROM;
  console.log(`遊戲 ${ver}；${SET} 第 ${FROM}～${TO - 1} 題（共 ${total}），每題 ${FRAMES} 張畫面`);
  for (let qi = FROM; qi < TO; qi++) {
    const q = Q[qi];
    const rec = await pg.evaluate(async ([shape, hand, ao, z, bend, jit, FRAMES]) => {
      // 彎曲量 → 3D 手的關節角度（度）。伸直時照「張開」稍微分開；拇指在「往外張」和「扣在掌心」之間內插（跟第二批同一組端點）
      const C = [85, 100, 55], SPREAD = [-10, -3, 3, 10], T_EXT = { abd: -35, cmc: -5, mcp: 0, ip: 0 }, T_IN = { abd: 10, cmc: 45, mcp: 35, ip: 30 };
      const f = [1, 2, 3, 4].map(j => { const u = bend[j], k = jit[j]; return [C[0] * u * k[0], C[1] * u * k[1], C[2] * u * k[2], SPREAD[j - 1] * (1 - u) + k[3] * (1 - u)]; });
      const t = {}; for (const k of ['abd', 'cmc', 'mcp', 'ip']) t[k] = T_EXT[k] + (T_IN[k] - T_EXT[k]) * Math.min(1, Math.max(0, bend[0] * (k === 'abd' ? 1 : jit[0][['cmc', 'mcp', 'ip'].indexOf(k)] || 1)));
      setHandShape(shape); rig.pivot.scale.set(hand === 'L' ? -1 : 1, 1, 1); resetGame();
      const S = document.getElementById('game').contentWindow.__sim, f5s = [], seq = [], BN = ['wrist', 'thumb-metacarpal', 'thumb-phalanx-proximal', 'thumb-phalanx-distal', 'thumb-tip'].concat(...['index', 'middle', 'ring', 'pinky'].map(q => ['phalanx-proximal', 'phalanx-intermediate', 'phalanx-distal', 'tip'].map(s => q + '-finger-' + s)));
      const r4 = v => Math.round(v * 1e4) / 1e4;
      let raw = null, last = null;
      for (let i = 0; i < FRAMES; i++) {
        rig.setPose(f, t); place({ y: -0.01, z, ...ao }); rig.render(); const r = await detectA(); S.mpFrame({ ...r, gestures: (r.gestures || []).map(g => (g || []).slice(0, 1)) }, 640 / 480, 1 / 30, true);   // 遊戲照舊只拿第一名手勢；全部分數另外存
        if (i >= FRAMES - 4) {
          const lm = (r.landmarks || [])[0], wl = (r.worldLandmarks || [])[0], hd = ((((r.handedness || r.handednesses || [])[0]) || [])[0] || {});
          const gest = {}; for (const g of ((r.gestures || [])[0] || [])) gest[g.categoryName] = r4(g.score);
          const fr = lm ? { lm: lm.map(p => [r4(p.x), r4(p.y), r4(p.z)]), wl: wl ? wl.map(p => [r4(p.x), r4(p.y), r4(p.z)]) : null, hd: hd.categoryName || null, hds: hd.score != null ? r4(hd.score) : null, gest } : null;
          last = S.dbg(`(() => { const k = G.findIndex(g => g && g.raw && g.raw.m && lastHands[G.indexOf(g)] && lastHands[G.indexOf(g)].visible); if (k < 0) return null; const m = G[k].raw.m, h = lastHands[k];
            const NM = ${JSON.stringify(BN)}, r4 = v => Math.round(v * 1e4) / 1e4, pt = P => (P ? [r4(P.x), r4(P.y), r4(P.z)] : null);
            return { f5: m.f5, trO: m.trO, tipR: m.tipR, latT: m.latT, reach: m.reach, pips: m.pips, sums: m.sums, thumbX: m.thumbX, ps: G[k].ps, hd: (h || {}).hd || null, dors: +(G[k].dors || 0).toFixed(3),
              gj: NM.map(n => pt(h.get(n))), gc: h.cget ? NM.map(n => pt(h.cget(n))) : null }; })()`);
          f5s.push(last ? last.f5 : null);
          seq.push(fr ? { ...fr, f5: last ? last.f5 : null, ps: last ? last.ps : null } : null);
          if (i === FRAMES - 1) raw = fr;
        }
      }
      rig.pivot.scale.set(1, 1, 1); setHandShape({});
      return { f5s, last, raw, seq };
    }, [SHAPES[q.si][1], q.hand, q.av, q.z, q.bend, q.jit, FRAMES]);
    n++; if (!rec.last) miss++;
    out.write(JSON.stringify({ ver, set: SET, qid: q.qid, shape: SHAPES[q.si][0], hand: q.hand, ang: ANGLES[q.ai][0], angv: q.av, dist: DISTS[q.di][0], z: q.z, imp: Math.max(...q.bend.map(v => Math.min(v, 1 - v))), combo: q.combo,
      bits: q.bend.map(v => (v < 0.5 ? 1 : 0)), bend: q.bend, cls: q.cls, jit: q.jit, cal: null, ...rec }) + '\n');
    if (n % 25 === 0 || n === total) console.log(`PROGRESS ${n}/${total} 沒偵測到=${miss} ${((Date.now() - t0) / n / 1000).toFixed(2)} 秒/題`);
  }
  out.end(); console.log(`DONE ${n} 題，沒偵測到 ${miss}`);
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
