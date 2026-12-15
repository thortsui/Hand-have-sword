// 手指判斷方法研究（V0.3.14 前置，結果寫在 docs/experiments/FINGER_METHODS_V0314.md）——由 tests/finger-state-test.js 改來
// 跟舊版一樣的題目（3D 測試手 32 種五指組合 → 真 MediaPipe gr → 遊戲），多存：
//   raw：最後一張畫面 MediaPipe 的 21 個關節（lm＝畫面 2D x,y（0～1）＋z；wl＝3D 世界座標，公尺）、左右手判斷
//   gj／gc：遊戲裡這隻手的 21 個關節（h.get＝畫面／場景座標；h.cget＝3D 骨架），dors＝遊戲估的手背朝鏡頭程度
//   m：遊戲 classify() 的 f5、trO、tipR、reach、pips、sums、latT
//   每個條件（手形×左右手×角度×距離）先做「開局校正」兩題：cal=open（POSES.open 張開手掌）、cal=fist（POSES.fist 握拳）
// 之後所有方法都用 tests/finger-methods-report.py 在電腦上算，不用重跑瀏覽器。
// 用法、環境變數同 tests/finger-state-test.js（另加 CAL=0 不做校正題）
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8795), OUT = process.argv[3] || path.join(__dirname, 'finger-state2.jsonl');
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
const CAL = process.env.CAL !== '0';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const ver = await pg.evaluate(() => document.getElementById('game').contentWindow.document.getElementById('ver').textContent.replace('⟳', '').trim());
  await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); });
  const out = fs.createWriteStream(OUT, { flags: 'a' }); const t0 = Date.now(); let n = 0, miss = 0;
  const total = SH.length * HANDS.length * ANG.length * DIST.length * IMP.length * COMBOS.length + (CAL && IMP.includes(0) ? SH.length * HANDS.length * ANG.length * DIST.length * 2 : 0);
  console.log(`遊戲 ${ver}；共 ${total} 題，每題 ${FRAMES} 張畫面`);
  for (const si of SH) for (const hand of HANDS) for (const ai of ANG) for (const di of DIST) for (const u of IMP) for (const combo of (CAL && u === 0 ? ['open', 'fist'] : []).concat(COMBOS)) {
    const rec = await pg.evaluate(async ([shape, hand, ao, z, u, combo, FRAMES]) => {
      // 組合 → 3D 手的關節角度（度）。伸直的手指照「張開」稍微分開，彎的照「握拳」；拇指伸直＝往外張，彎＝扣在掌心
      const C = [85, 100, 55, 0], SPREAD = [-10, -3, 3, 10], T_EXT = { abd: -35, cmc: -5, mcp: 0, ip: 0 }, T_IN = { abd: 10, cmc: 45, mcp: 35, ip: 30 };
      const cal = typeof combo === 'string' ? combo : null, bits = cal ? (cal === 'open' ? [1, 1, 1, 1, 1] : [0, 0, 0, 0, 0]) : [16, 8, 4, 2, 1].map(m => (combo & m ? 1 : 0));   // [拇, 食, 中, 無名, 小]
      const f = [1, 2, 3, 4].map(j => (bits[j] ? [C[0] * u, C[1] * u, C[2] * u, SPREAD[j - 1]] : [C[0] * (1 - u), C[1] * (1 - u), C[2] * (1 - u), 0]));
      const tA = bits[0] ? T_EXT : T_IN, tB = bits[0] ? T_IN : T_EXT, t = {}; for (const k of ['abd', 'cmc', 'mcp', 'ip']) t[k] = tA[k] + (tB[k] - tA[k]) * u;
      const fP = cal ? POSES[cal].f : f, tP = cal ? POSES[cal].t : t;
      setHandShape(shape); rig.pivot.scale.set(hand === 'L' ? -1 : 1, 1, 1); resetGame();
      const S = document.getElementById('game').contentWindow.__sim, f5s = [], BN = ['wrist', 'thumb-metacarpal', 'thumb-phalanx-proximal', 'thumb-phalanx-distal', 'thumb-tip'].concat(...['index', 'middle', 'ring', 'pinky'].map(q => ['phalanx-proximal', 'phalanx-intermediate', 'phalanx-distal', 'tip'].map(s => q + '-finger-' + s)));
      let raw = null;
      let last = null;
      for (let i = 0; i < FRAMES; i++) {
        rig.setPose(fP, tP); place({ y: -0.01, z, ...ao }); rig.render(); const r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true);
        if (i === FRAMES - 1) { const lm = (r.landmarks || [])[0], wl = (r.worldLandmarks || [])[0], r4 = v => Math.round(v * 1e4) / 1e4; raw = lm ? { lm: lm.map(p => [r4(p.x), r4(p.y), r4(p.z)]), wl: wl ? wl.map(p => [r4(p.x), r4(p.y), r4(p.z)]) : null, hd: ((((r.handedness || r.handednesses || [])[0]) || [])[0] || {}).categoryName || null } : null; }
        if (i >= FRAMES - 4) { last = S.dbg(`(() => { const k = G.findIndex(g => g && g.raw && g.raw.m && lastHands[G.indexOf(g)] && lastHands[G.indexOf(g)].visible); if (k < 0) return null; const m = G[k].raw.m, h = lastHands[k];
            const NM = ${JSON.stringify(BN)}, r4 = v => Math.round(v * 1e4) / 1e4, pt = P => (P ? [r4(P.x), r4(P.y), r4(P.z)] : null);
            return { f5: m.f5, trO: m.trO, tipR: m.tipR, latT: m.latT, reach: m.reach, pips: m.pips, sums: m.sums, thumbX: m.thumbX, ps: G[k].ps, hd: (h || {}).hd || null, dors: +(G[k].dors || 0).toFixed(3),
              gj: NM.map(n => pt(h.get(n))), gc: h.cget ? NM.map(n => pt(h.cget(n))) : null }; })()`); f5s.push(last ? last.f5 : null); }
      }
      rig.pivot.scale.set(1, 1, 1); setHandShape({});
      return { bits, cal, f5s, last, raw };
    }, [SHAPES[si][1], hand, ANGLES[ai][1], DISTS[di][1], u, combo, FRAMES]);
    n++; if (!rec.last) miss++;
    out.write(JSON.stringify({ ver, shape: SHAPES[si][0], hand, ang: ANGLES[ai][0], dist: DISTS[di][0], imp: u, combo, ...rec }) + '\n');
    if (n % 32 === 0 || n === total) console.log(`PROGRESS ${n}/${total} 沒偵測到=${miss} ${((Date.now() - t0) / n / 1000).toFixed(1)} 秒/題`);
  }
  out.end(); console.log(`DONE ${n} 題，沒偵測到 ${miss}`);
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
