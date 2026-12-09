// 森林模式魔法書的透明判定框（V0.1.19）測試：3D 測試手 → 真的 MediaPipe → 遊戲（VR 森林、看著書）
// 用法：node tests/book-box-test.js [port]（建議在 DGX 的 Docker 裡跑）
// 量的東西：
//   1. 手在鏡頭畫面不同位置時，遊戲裡的手掌落在書的哪裡（書的座標，框＝左右 ±0.62、上下 ±0.45、離書頁 -0.35～0.55）
//   2. 手從右邊 1/3 移到中間 → 有沒有翻下一頁；從左邊 1/3 移到中間 → 有沒有翻上一頁
//   用法加環境變數 BOOKSPELL=1：測設定「施法優先・張開手翻書」開啟（預設 0＝原本的翻書優先）
//   3. 設定開啟時施法優先：拿著元素球的手伸進框裡照樣能丟；握拳（沒張開）在框裡滑過去不能翻頁
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8930);
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&game=fm%3D0%26bookspell%3D${process.env.BOOKSPELL === '1' ? 1 : 0}&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const res = await pg.evaluate(async () => {
    const S = document.getElementById('game').contentWindow.__sim, gw = document.getElementById('game').contentWindow;
    S.phoneLike(true); S.vr(true); S.dbg('MON.queue = []; MON.breakT = 1e9; tutShow(true);');
    const look = p => S.dbg(`VR.pitch = ${p}; VR.yaw = 0;`);
    const frame = async (pose, o) => { applyPose(POSES[pose], o); const r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); S.dbg('space.scale.setScalar(1 / (k || 1)); vrTick(1/30);'); };
    const probe = () => S.dbg(`(() => { const out = []; for (let i = 0; i < MAXH; i++) { const h = lastHands[i]; if (!vis(h)) continue; const hh = longHand(h), w = hh.get('wrist'), m = hh.get('middle-finger-phalanx-proximal');
      const p = w.clone().add(m).multiplyScalar(0.5); space.localToWorld(p); BOOK.body.worldToLocal(p); out.push({ i, x: +p.x.toFixed(2), y: +p.y.toFixed(2), z: +p.z.toFixed(2), inBox: bookIn(i), bx: bookBoxX(hh) == null ? null : +bookBoxX(hh).toFixed(2) }); } return { hands: out, page: BOOK.page, flip: !!BOOK.flip }; })()`);
    const out = {};
    // 1. 看著書（往下約 45°）時，手在鏡頭畫面各位置 → 書的座標
    S.dbg('VR.pitch = -Math.atan2(VR_EYE - BOOK_VR.h, BOOK_VR.fwd); VR.yaw = 0;'); resetGame();   // 低頭看著書（書往下幾度就低頭幾度） for (let i = 0; i < 6; i++) await frame('open', { x: 0, y: -0.01 });
    out.grid = [];
    for (const y of [0.03, -0.03]) for (const x of [-0.24, -0.18, -0.12, -0.06, 0, 0.06, 0.12, 0.18, 0.24]) { for (let i = 0; i < 6; i++) await frame('open', { x, y }); const p = probe(), hh = p.hands[0] || {}; out.grid.push({ rx: x, ry: y, bx: hh.bx, by: hh.y, bz: hh.z, inBox: hh.inBox }); }
    // 2. 翻頁：右 1/3 → 中間、左 1/3 → 中間（先找出框裡右邊、左邊、中間各是鏡頭畫面的哪個 x）
    const inside = out.grid.filter(g => g.inBox); out.inside = inside.length;
    const pickX = want => { const c = inside.filter(g => (want === 'R' ? g.bx > 0.28 : want === 'L' ? g.bx < -0.28 : Math.abs(g.bx) < 0.1)).sort((p, q) => (want === 'R' ? q.bx - p.bx : want === 'L' ? p.bx - q.bx : Math.abs(p.bx) - Math.abs(q.bx))); return c.length ? { x: c[0].rx, y: c[0].ry, bx: c[0].bx } : null; };   // 框裡最右／最左／最中間（V0.1.21 起是「指尖撥過書寬 1/4」，要撥得夠遠）
    const R = pickX('R'), L = pickX('L'), M = pickX('M'); out.pick = { R, L, M };
    const move = async (a, bb, n = 8, ps = 'open') => { for (let i = 0; i <= n; i++) { const u = i / n; await frame(ps, { x: a.x + (bb.x - a.x) * u, y: a.y + (bb.y - a.y) * u }); } for (let i = 0; i < 18; i++) await frame(ps, { x: bb.x, y: bb.y }); };
    if (R && M && L) {
      S.dbg('BOOK.page = 1; bookRedraw && bookRedraw();');
      const away = () => { resetGame(); S.dbg('space.scale.setScalar(1 / (k || 1)); vrTick(1/30);'); };   // 手先離開鏡頭（不然從上一個位置跳過來也算移動）
      away(); for (let i = 0; i < 6; i++) await frame('open', { x: R.x, y: R.y }); const p0 = probe().page; await move(R, M); const p1 = probe().page;
      away(); for (let i = 0; i < 6; i++) await frame('open', { x: L.x, y: L.y }); const p2 = probe().page; await move(L, M); const p3 = probe().page;
      away(); for (let i = 0; i < 6; i++) await frame('open', { x: M.x, y: M.y }); await move(M, R); const p4 = probe().page;
      // V0.1.21：只看食指指尖撥過約書寬 1/4。手腕位置不動、只轉手（指尖撥過去）→ 也要能翻；往左撥＝下一頁、往右＝上一頁
      const flick = async (P, a0, a1, n = 6) => { for (let i = 0; i < 8; i++) await frame('open', { x: P.x, y: P.y, rz: a0 }); for (let i = 0; i <= n; i++) await frame('open', { x: P.x, y: P.y, rz: a0 + (a1 - a0) * i / n }); for (let i = 0; i < 18; i++) await frame('open', { x: P.x, y: P.y, rz: a1 }); };
      S.dbg('BOOK.page = 5; bookRedraw && bookRedraw();');
      const tipX = () => S.dbg(`(() => { const h = lastHands.find(x => vis(x)); return h ? bookTipX(longHand(h), bookBoxX(longHand(h)) != null) : null; })()`);
      away(); await flick(M, 35, 35, 1); const f0 = probe().page, tA = tipX(); await flick(M, 35, -35); const f1 = probe().page, tB = tipX();
      away(); await flick(M, -35, -35, 1); const f2 = probe().page; await flick(M, -35, 35); const f3 = probe().page;
      // V0.1.22 冷卻 1 秒：往左撥翻頁後馬上撥回來（手回原位），不能翻回去
      away(); await flick(M, 35, 35, 1); const c0 = probe().page; for (let i = 0; i <= 6; i++) await frame('open', { x: M.x, y: M.y, rz: 35 - 70 * i / 6 }); for (let i = 0; i < 15; i++) await frame('open', { x: M.x, y: M.y, rz: -35 }); const c1 = probe().page;   // 等翻頁動畫結束（約 0.5 秒）
      for (let i = 0; i <= 6; i++) await frame('open', { x: M.x, y: M.y, rz: -35 + 70 * i / 6 }); for (let i = 0; i < 18; i++) await frame('open', { x: M.x, y: M.y, rz: 35 }); const c2 = probe().page;   // 翻頁後不到 1 秒就撥回來
      out.cool = { start: c0, afterLeft: c1, afterQuickBack: c2 };
      out.flip = { start: p0, afterRtoM: p1, beforeL: p2, afterLtoM: p3, afterMtoR: p4, flick: { start: f0, tipFrom: tA, tipTo: tB, afterFlickA: f1, beforeB: f2, afterFlickB: f3 } };
      // V0.2.2：握拳（或其他非張開手勢）從右滑到中間 → 不翻頁
      S.dbg('BOOK.page = 3; bookRedraw && bookRedraw();'); away(); for (let i = 0; i < 12; i++) await frame('fist', { x: R.x, y: R.y }); const q0 = probe().page; await move(R, M, 8, 'fist'); const q1 = probe().page;
      away(); for (let i = 0; i < 12; i++) await frame('point', { x: R.x, y: R.y }); await move(R, M, 8, 'point'); const q2 = probe().page;
      out.notOpen = { start: q0, afterFist: q1, afterPoint: q2 };
      out.flipInfo = S.dbg(`({ pages: BOOK_PAGES.length, log: fireLog.filter(x => x.startsWith('book')) })`);
      out.pass = p1 === p0 + 1 && p3 === p2 - 1 && p4 === p3 - 1 && f1 !== f0 && f3 !== f2 && f1 - f0 === -(f3 - f2) && c1 === c0 + 1 && c2 === c1 && (!gw.SETTINGS.bookSpellFirst || (q1 === q0 && q2 === q0));   // 冷卻：撥回來不翻回去   // 右→中＝下一頁、左→中＝上一頁、中→右（往右撥）＝上一頁；轉手撥指尖兩個方向各翻一頁、方向相反
      // 3. 框裡的手：V0.2.2 起照樣可以放招（canCast 不再因為書框擋掉）
      out.block = S.dbg(`({ inBox: bookIn(0) || bookIn(1), canCast0: canCast(0, lastHands), canCast1: canCast(1, lastHands) })`);
    }
    // 4. 拿著元素球的手在框裡往前推 → V0.2.2 起要丟得出去（施法優先）；對照：往前看（不在框裡）同樣揮 → 會丟
    const ballSwing = async (pitch) => { look(pitch); resetGame(); for (let i = 0; i < 8; i++) await frame('open', { x: 0.1, y: 0 }); S.fireReset();
      S.dbg(`(() => { for (let i = 0; i < MAXH; i++) if (vis(lastHands[i])) { const c = C[i], p = palmSpot(i); c.st = 'ball'; c.el = 0; c.age = 1; c.lostT = 0; c.hist.length = 0; c.anc = null; c.multi = 1; c.mix = 0; if (p) { c.pos.copy(p); c.tgt.copy(p); } } })()`);
      for (let i = 0; i < 4; i++) await frame('open', { x: 0.1, y: 0 }); for (let i = 0; i <= 8; i++) await frame('open', { x: 0.1, y: 0, z: 0.025 * i }); for (let i = 0; i < 8; i++) await frame('open', { x: 0.1, y: 0, z: 0.2 });   // 手往鏡頭推（森林模式丟球的方式）
      return S.dbg(`({ throws: fireLog.filter(x => x === 'throw' || x === 'grow-throw').length, log: fireLog.slice(-6), st: C.slice(0, 2).map(c => c.st), inBox: [bookIn(0), bookIn(1)], vis: lastHands.slice(0, 2).map(h => vis(h)) })`); };
    out.ballInBox = await ballSwing(-0.75); out.ballOutside = await ballSwing(-0.12);
    // 對照：往前看（書在畫面下緣外）時，手在畫面中間不應該在框裡
    look(-0.12); for (let i = 0; i < 8; i++) await frame('open', { x: 0, y: 0 }); out.lookFwd = probe();
    return out;
  });
  res.bookSpellFirst = await pg.evaluate(() => !!document.getElementById('game').contentWindow.SETTINGS.bookSpellFirst); console.log(JSON.stringify(res, null, 1)); if (errs.length) console.log('PAGEERRORS', errs.slice(0, 5));
  if (process.argv[3]) { await pg.evaluate(async () => { const S = document.getElementById('game').contentWindow.__sim; S.dbg('VR.pitch = -Math.atan2(VR_EYE - BOOK_VR.h, BOOK_VR.fwd); VR.yaw = 0;'); resetGame(); for (let i = 0; i < 8; i++) { applyPose(POSES.open, { x: 0.12, y: 0.01 }); S.mpFrame(await detectA(), 640 / 480, 1 / 30, true); S.dbg('space.scale.setScalar(1 / (k || 1)); vrTick(1/30);'); } }); await pg.screenshot({ path: require('path').join(process.argv[3], 'book-box.png') }); }
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
