// 2026-12-21 往前丟：真的 MediaPipe 版（tests/hand-rig.html 3D 測試手 → MediaPipe → 遊戲 ?sim），補 tests/throw-fwd-test.js（程式產生的手）看不到的雜訊（手轉角度、手指開合時 MediaPipe 量到的大小變化）
// 用法：node tests/throw-fwd-rig-test.js [port] [輸出 JSON（選填）]　（DGX Docker 裡跑）
// 測試手離鏡頭 0.45 公尺（hand-rig 的鏡頭在 z＝0.45），z＞0＝往鏡頭。畫面每秒 60 格、每秒 HZ 次辨識（4／8／15／30），只有辨識那一格跑 MediaPipe，其他格 hlFrame(null)
// 模式：鏡頭模式（__sim.monster）／VR 森林（__sim.vr）
//   該丟：往鏡頭推 20 公分（0.3／0.6 m/s）、往前上方甩（往鏡頭 15＋往上 10 公分，0.6 m/s）、斜前推（往鏡頭 15＋往右 10 公分，0.6 m/s）、平面揮右 20 公分 0.6 m/s
//   不該丟：靜止 2 秒、慢慢往鏡頭靠 0.2 m/s 20 公分、手轉角度（前倒＋左轉 35° 再轉回來）、換手勢（握拳／比一／比 V 0.33 秒）
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8871), OUT = process.argv[3] || '';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.glb': 'model/gltf-binary', '.wasm': 'application/wasm', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.tflite': 'application/octet-stream', '.task': 'application/octet-stream', '.bin': 'application/octet-stream' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
const HZ = (process.env.HZ || '30,15,8,4').split(',').map(Number), MODES = (process.env.MODES || 'cam,vr').split(',');
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const rows = [];
  for (const md of MODES) {
    await pg.evaluate(md => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); if (md === 'vr') S.vr(true); else S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); setHandShape({});
      S.dbg(`window.__ball = () => { for (let i = 0; i < MAXH; i++) if (vis(lastHands[i])) { const c = C[i], p = palmSpot(i); c.st = 'ball'; c.el = 0; c.age = 1; c.lostT = 0; c.hist.length = 0; c.anc = null; c.multi = 1; c.mix = 0; c.zh = []; c.fz = null; c.fw = null; c.fistHold = 0; if (p) { c.pos.copy(p); c.tgt.copy(p); } } };
        window.__st = () => { const i = lastHands.findIndex(x => vis(x)); const c = i >= 0 ? C[i] : null; return { st: c ? c.st : '-', tU: c ? c.tU || 0 : 0, thr: fireLog.filter(x => x === 'throw').length, grow: fireLog.filter(x => x === 'grow-throw').length, dir: lastThrow && lastThrow.dir }; }; 0`); }, md);
    for (const hz of HZ) {
      const r = await pg.evaluate(async hz => {
        const S = document.getElementById('game').contentWindow.__sim, gw = document.getElementById('game').contentWindow, F = 1 / 60, X0 = 0.04, Y0 = -0.01;
        // traj(t) → { x, y, z, rx, ry, pose }（t＝球放上去之後的秒數）；先停 1.5 秒
        const run = async (traj, dur) => { S.hl({ reset: true }); resetGame(); S.dbg('HBASE.length = 0; 0'); let t = -0.8, next = -0.8, ball = false, thrAt = -1, dir = null, grow = 0, mx = 0;
          for (; t < dur; t += F) { if (!ball && t >= 0) { gw.__ball(); S.fireReset(); ball = true; }
            let res = null; if (t >= next - 1e-9) { next += 1 / hz; const q = traj(Math.max(0, t)); applyPose(POSES[q.pose || 'open'], { x: X0 + (q.x || 0), y: Y0 + (q.y || 0), z: q.z || 0, rx: q.rx || 0, ry: q.ry || 0 }); res = await detectA(); }
            S.hlFrame(res, 640 / 480, F, true);
            if (ball && res) { const s = gw.__st(); if (s.st === 'ball') mx = Math.max(mx, s.tU); if (thrAt < 0 && s.thr > 0) { thrAt = t; dir = s.dir; grow = s.grow; } } }
          return { thrAt: thrAt < 0 ? -1 : +thrAt.toFixed(3), dir, grow, mx: +mx.toFixed(2) }; };
        const T0 = 1.5, lin = (dx, dy, dz, v) => { const T = Math.hypot(dx, dy, dz) / v; return t => { const u = Math.max(0, Math.min(t - T0, T)) / T; return { x: dx * (u - 0.5), y: dy * (u - 0.5), z: dz * u }; }; };
        const out = [];
        const yes = [['push0.3', 0, 0, 0.2, 0.3], ['push0.6', 0, 0, 0.2, 0.6], ['fwdup0.6', 0, 0.1, 0.15, 0.6], ['diag0.6', 0.1, 0, 0.15, 0.6], ['sw0.6', 0.2, 0, 0, 0.6]];
        for (const [id, dx, dy, dz, v] of yes) { const T = Math.hypot(dx, dy, dz) / v, r = await run(lin(dx, dy, dz, v), T0 + T + 0.8); out.push({ id, kind: 'yes', ok: r.thrAt >= T0 && r.thrAt <= T0 + T + 0.6, ...r }); }
        out.push({ id: 'still', kind: 'no', ...(await run(() => ({}), 2)) });
        out.push({ id: 'slowz0.2', kind: 'no', ...(await run(t => ({ z: Math.min(0.2, Math.max(0, t - 0.3) * 0.2) }), 1.8)) });
        out.push({ id: 'turn', kind: 'no', ...(await run(t => { const w = t < 1 ? Math.max(0, Math.min(1, (t - 0.3) / 0.25)) : Math.max(0, Math.min(1, 1 - (t - 1) / 0.25)); return { rx: 35 * w, ry: 35 * w }; }, 2)) });
        for (const g of ['fist', 'point', 'v']) out.push({ id: 'gest-' + g, kind: 'no', ...(await run(t => ({ pose: t >= 0.4 && t < 0.73 ? g : 'open' }), 1.6)) });
        for (const o of out) if (o.kind === 'no') o.ok = o.thrAt < 0;
        return out; }, hz);
      for (const x of r) rows.push({ md, hz, ...x });
      console.log(`${md} ${hz}Hz：` + r.map(x => `${x.id} ${x.ok ? 'O' : 'X'}${x.thrAt >= 0 ? '(' + x.thrAt + (x.grow ? ' 朝鏡頭' : '') + ')' : ''} u${x.mx}`).join('　'));
    }
  }
  const sm = (f) => { const s = rows.filter(f); return `${s.filter(x => x.ok).length}/${s.length}`; };
  console.log('\n== 往前丟（推＋往前上方甩＋斜前推）成功：' + HZ.map(hz => `${hz}Hz ${sm(x => x.hz === hz && x.kind === 'yes' && x.id !== 'sw0.6')}`).join('　'));
  console.log('== 平面揮成功：' + HZ.map(hz => `${hz}Hz ${sm(x => x.hz === hz && x.id === 'sw0.6')}`).join('　'));
  console.log('== 不該丟沒丟：' + HZ.map(hz => `${hz}Hz ${sm(x => x.hz === hz && x.kind === 'no')}`).join('　'));
  console.log('errors:', errs.length, errs.slice(0, 3));
  if (OUT) fs.writeFileSync(OUT, JSON.stringify(rows));
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
