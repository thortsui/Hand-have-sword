// 翻書判定弱化（2026-12-11）測試：3D 測試手 → 真的 MediaPipe → 遊戲（VR 森林、低頭看著書）
// 用法：node tests/book-weak-test.js [port] [輸出 json]（在 DGX 的 Docker 裡跑）
// 每一種手型 × 每一種角度，做三種動作，看書有沒有翻頁：
//   框內撥：手在書的右側 → 移到中間（框裡）       框內轉：手停在書中間，手腕轉、指尖從右撥到左
//   框外揮：手在書上方（不在框裡）從畫面右邊揮到左邊（舊版「書在畫面裡就整個畫面右→左」那條路）
// 張開手（open）應該在框裡能翻；其他手型、框外都不應該翻
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8931), OUT = process.argv[3];
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&game=fm%3D0&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const res = await pg.evaluate(async () => {
    const S = document.getElementById('game').contentWindow.__sim;
    S.phoneLike(true); S.vr(true); S.dbg('MON.queue = []; MON.breakT = 1e9; tutShow(true);');
    S.dbg('VR.pitch = -Math.atan2(VR_EYE - BOOK_VR.h, BOOK_VR.fwd); VR.yaw = 0;');
    const frame = async (pose, o) => { applyPose(POSES[pose], o); const r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); S.dbg('space.scale.setScalar(1 / (k || 1)); vrTick(1/30);'); };
    const probe = () => S.dbg(`(() => { const out = []; for (let i = 0; i < MAXH; i++) { const h = lastHands[i]; if (!vis(h)) continue; const hh = longHand(h); out.push({ i, ps: G[i].ps, inBox: bookIn(i), bx: bookBoxX(hh) == null ? null : +bookBoxX(hh).toFixed(2) }); } return { hands: out, page: BOOK.page }; })()`);
    const fresh = () => { resetGame(); S.dbg('BOOK.page = 5; BOOK.flip = null; BOOK.cool = 0; BOOK.cd = 0; BOOK.tx = {}; BOOK.side = {}; BOOK.pv.visible = false; for (const c of C) { c.st = "none"; c.seq.length = 0; c.hint = []; }'); S.dbg('space.scale.setScalar(1 / (k || 1)); vrTick(1/30);'); };
    // 找框裡的右側、中間（張開手、正面）
    const grid = [];
    for (const y of [0.03, -0.03]) for (const x of [-0.18, -0.12, -0.06, 0, 0.06, 0.12, 0.18]) { fresh(); for (let i = 0; i < 6; i++) await frame('open', { x, y }); const h = probe().hands[0] || {}; grid.push({ x, y, bx: h.bx, inBox: !!h.inBox }); }
    const ins = grid.filter(g => g.inBox && g.bx != null);
    const R = ins.filter(g => g.bx > 0.2).sort((p, q) => q.bx - p.bx)[0], M = ins.slice().sort((p, q) => Math.abs(p.bx) - Math.abs(q.bx))[0];
    // 框外（書上方）：y 往上找一個不在框裡、但看得到手的位置
    let OUTY = null; for (const y of [0.08, 0.11, 0.14]) { fresh(); for (let i = 0; i < 6; i++) await frame('open', { x: 0, y }); const h = probe().hands[0]; if (h && !h.inBox) { OUTY = y; break; } }
    const out = { grid: ins.length + '/' + grid.length + ' 在框裡', R, M, OUTY, rows: [] };
    if (!R || !M) return out;
    const POSE_L = ['open', 'point', 'fist', 'ok', 'sword', 'v', 'thumb', 'three', 'four', 'gun', 'call', 'mr', 'rock'];
    const ANG = [['正面', {}], ['前倒', { rx: 25 }], ['後倒', { rx: -25 }], ['左轉', { ry: 30 }], ['右轉', { ry: -30 }], ['斜', { rz: 20 }]];
    for (const ps of POSE_L) { const row = { ps, 框內撥: 0, 框內轉: 0, 框外揮: 0, n: 0, 認成: {} };
      for (const [an, A] of ANG) { row.n++;
        // 框內撥：右側 → 中間
        fresh(); for (let i = 0; i < 10; i++) await frame(ps, { ...A, x: R.x, y: R.y }); const p0 = probe(); for (let i = 0; i <= 8; i++) await frame(ps, { ...A, x: R.x + (M.x - R.x) * i / 8, y: R.y }); for (let i = 0; i < 16; i++) await frame(ps, { ...A, x: M.x, y: M.y });
        const p1 = probe(); if (p1.page !== p0.page) row.框內撥++; const g0 = (p0.hands[0] || {}).ps || '—'; row.認成[g0] = (row.認成[g0] || 0) + 1;
        // 框內轉：手腕轉 +35° → -35°（指尖從右撥到左）
        fresh(); for (let i = 0; i < 10; i++) await frame(ps, { ...A, x: M.x, y: M.y, rz: (A.rz || 0) + 35 }); const q0 = probe(); for (let i = 0; i <= 6; i++) await frame(ps, { ...A, x: M.x, y: M.y, rz: (A.rz || 0) + 35 - 70 * i / 6 }); for (let i = 0; i < 16; i++) await frame(ps, { ...A, x: M.x, y: M.y, rz: (A.rz || 0) - 35 });
        if (probe().page !== q0.page) row.框內轉++;
        // 框外揮：書上方，畫面右 → 左
        if (OUTY != null) { fresh(); for (let i = 0; i < 10; i++) await frame(ps, { ...A, x: 0.2, y: OUTY }); const o0 = probe(); for (let i = 0; i <= 10; i++) await frame(ps, { ...A, x: 0.2 - 0.4 * i / 10, y: OUTY }); for (let i = 0; i < 16; i++) await frame(ps, { ...A, x: -0.2, y: OUTY }); if (probe().page !== o0.page) row.框外揮++; }
      }
      out.rows.push(row); }
    out.box = S.dbg('typeof BOOK_BOX === "object" ? BOOK_BOX : null');
    return out;
  });
  console.log(JSON.stringify(res, null, 1)); if (errs.length) console.log('PAGEERRORS', errs.slice(0, 5));
  const op = (res.rows || []).find(r => r.ps === 'open'), others = (res.rows || []).filter(r => r.ps !== 'open');
  console.log('SUMMARY 張開手 框內撥', op ? op.框內撥 + '/' + op.n : '-', '框內轉', op ? op.框內轉 + '/' + op.n : '-', '框外揮', op ? op.框外揮 + '/' + op.n : '-', '｜其他手型誤翻 框內撥', others.reduce((s, r) => s + r.框內撥, 0), '框內轉', others.reduce((s, r) => s + r.框內轉, 0), '框外揮', others.reduce((s, r) => s + r.框外揮, 0), '（共', others.reduce((s, r) => s + r.n, 0), '次×3 動作）');
  if (OUT) fs.writeFileSync(OUT, JSON.stringify(res));
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
