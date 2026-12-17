// 丟球判斷框（tether）改前 vs 改後：丟出率、誤丟率
// 用法：node tests/throw-ease-test.js [port]
// 流程：tests/hand-rig.html（3D 手模型 → 真的 MediaPipe → 遊戲 ?sim，鏡頭模式）→ 把火球放到手上 → 用 __sim.dbg 切換 TETHER_R／TETHER_TAU（舊 0.156／0.3、新 0.109／0.5）→
//   A. 揮動：往右、往左上，各種速度（每 30 格＝1 秒）移動 → 有沒有丟出去（遊戲裡量到的掌心速度 ÷ 手大小 hs ＝ 換算成真實 m/s）
//   B. 原地晃動：振幅 1／2／3 公分（測試手單位），2～3 Hz，3 秒 → 有沒有誤丟
//   C. 換手勢：張開 → 握拳（0.33 秒，不到引爆的 0.5 秒）／比一／比 V → 張開，各 3 次 → 有沒有誤丟
// 結果：docs/experiments/throw_ease/result.json（框的大小看 swing[].tR：畫面上的圈＝2 × tR，跟判斷用同一個數字）
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8871);
const OUT = path.join(root, 'docs/experiments/throw_ease'); fs.mkdirSync(OUT, { recursive: true });
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.glb': 'model/gltf-binary', '.wasm': 'application/wasm', '.jpg': 'image/jpeg', '.webp': 'image/webp' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
const CFG = [['舊', 0.12 * 1.3, 0.3], ['新', 0.12 * 1.3 * 0.7, 0.5]];
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); setHandShape({});
    S.dbg(`window.__ball = () => { for (let i = 0; i < MAXH; i++) if (vis(lastHands[i])) { const c = C[i], p = palmSpot(i); c.st = 'ball'; c.el = 0; c.age = 1; c.lostT = 0; c.hist.length = 0; c.anc = null; c.multi = 1; c.mix = 0; c.zh = []; c.fistHold = 0; if (p) { c.pos.copy(p); c.tgt.copy(p); } } };
      window.__st = () => { const i = lastHands.findIndex(x => vis(x)); const c = i >= 0 ? C[i] : null, p = i >= 0 ? palmSpot(i) : null; return { i, st: c ? c.st : '-', hs: i >= 0 ? (G[i].scale || 1) * (G[i].vs || 1) : 0, p: p ? p.toArray() : null, tR: c && c.tR, tU: c && c.tU, thr: fireLog.filter(x => x === 'throw' || x === 'grow-throw').length, boom: fireLog.filter(x => String(x).startsWith('boom')).length }; };`); });
  const res = { cfg: {}, errs };
  for (const [nm, R, TAU] of CFG) {
    const r = await pg.evaluate(async ([R, TAU]) => {
      const S = document.getElementById('game').contentWindow.__sim, gw = document.getElementById('game').contentWindow;
      S.dbg(`TETHER_R = ${R}; TETHER_TAU = ${TAU};`);
      const frame = async (pose, x, y) => { applyPose(POSES[pose], { x, y }); S.mpFrame(await detectA(), 640 / 480, 1 / 30, true); return gw.__st(); };
      const start = async (x0, y0) => { resetGame(); for (let i = 0; i < 10; i++) await frame('open', x0, y0); gw.__ball(); S.fireReset(); let s; for (let i = 0; i < 4; i++) s = await frame('open', x0, y0); return s; };
      const out = { swing: [], jitter: [], gesture: [] };
      // A. 揮動：距離 0.25（測試手單位），n 格走完（30 格＝1 秒）
      for (const [dx, dy, dn] of [[1, 0, '往右'], [-0.7, 0.7, '往左上']]) for (const n of [3, 6, 10, 15, 20, 30, 45, 60, 90]) {
        const L = 0.25, x0 = 0.04 - dx * L / 2, y0 = -0.01 - dy * L / 2; const s0 = await start(x0, y0); let s = s0, path = 0, prev = s0.p, k = 0, thrAt = -1, lost = 0;
        for (let i = 1; i <= n + 8; i++) { const u = Math.min(1, i / n); s = await frame('open', x0 + dx * L * u, y0 + dy * L * u); if (!s.p) lost++;
          if (i <= n && s.p && prev) { path += Math.hypot(s.p[0] - prev[0], s.p[1] - prev[1]); k++; } if (s.p) prev = s.p; if (thrAt < 0 && s.thr > 0) thrAt = i; }
        const v = path / Math.max(1, k) * 30 / (s0.hs || 1);   // 掌心在遊戲畫面上的速度 ÷ 手大小 ＝ 換算成真實速度（跟 TETHER_R × hs 同一個尺度）
        out.swing.push({ dir: dn, n, sec: +(n / 30).toFixed(2), v: +v.toFixed(3), dist: +(path / (s0.hs || 1)).toFixed(3), thrown: s.thr > 0, thrAt, lost, tR: s0.tR });
      }
      // B. 原地晃動：x 振幅 A、y 振幅 0.6A，3 秒
      for (const A of [0.01, 0.02, 0.03]) for (const f of [2, 3]) {
        const s0 = await start(0.04, -0.01); let s = s0, mx = 0;
        for (let i = 1; i <= 90; i++) { const t = i / 30; s = await frame('open', 0.04 + A * Math.sin(6.283 * f * t), -0.01 + 0.6 * A * Math.sin(6.283 * f * t * 1.3 + 1)); if (s.tU) mx = Math.max(mx, s.tU); }
        out.jitter.push({ A, f, thrown: s.thr > 0, maxTU: +mx.toFixed(2) });
      }
      // C. 換手勢（停在原地）：張開 → X 停 10 格（0.33 秒）→ 張開 12 格，重複 3 次
      for (const g of ['fist', 'point', 'v']) for (let rep = 0; rep < 3; rep++) {
        const s0 = await start(0.04 + rep * 0.02, -0.01); let s = s0, mx = 0;
        for (let i = 0; i < 10; i++) { s = await frame(g, 0.04 + rep * 0.02, -0.01); if (s.tU) mx = Math.max(mx, s.tU); }
        for (let i = 0; i < 12; i++) { s = await frame('open', 0.04 + rep * 0.02, -0.01); if (s.tU) mx = Math.max(mx, s.tU); }
        out.gesture.push({ g, rep, thrown: s.thr > 0, boom: s.boom > 0, st: s.st, maxTU: +mx.toFixed(2) });
      }
      return out;
    }, [R, TAU]);
    res.cfg[nm] = { R, TAU, vmin: +(R / TAU).toFixed(3), ...r };
    const sw = r.swing, ji = r.jitter, ge = r.gesture;
    console.log(`== ${nm}：R=${R.toFixed(3)} TAU=${TAU}（理論最低速度 ${(R / TAU).toFixed(2)} m/s）`);
    for (const x of sw) console.log(`  揮 ${x.dir} ${x.sec}s v=${x.v} 距離=${x.dist} → ${x.thrown ? '丟出（第' + x.thrAt + '格）' : '沒丟'}${x.lost ? ' 追丟' + x.lost : ''}`);
    console.log(`  晃動誤丟 ${ji.filter(x => x.thrown).length}/${ji.length}（最大出框比 ${Math.max(...ji.map(x => x.maxTU))}）　換手勢誤丟 ${ge.filter(x => x.thrown).length}/${ge.length}（最大出框比 ${Math.max(...ge.map(x => x.maxTU))}）`);
  }
  fs.writeFileSync(path.join(OUT, 'result.json'), JSON.stringify(res, null, 1));
  console.log('errors:', errs.length, errs.slice(0, 3));
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
