// 方向判斷實驗：遊戲知不知道手「指向哪裡」「往哪裡揮」「手掌朝哪裡」
// 用法：node tests/direction-test.js <port> <手形編號 0~7> <輸出.json>   （建議在 DGX 的 Docker 裡同時跑 8 個手形）
// 標準答案＝3D 測試手真正的骨頭方向（換到遊戲畫面的座標：x 畫面右、y 上、z 朝鏡頭；畫面跟前鏡頭一樣左右鏡像）
//   1. 指向：比一／手槍／劍指，手轉到各方向 → 遊戲的「食指根→指尖」（射擊方向）跟真的差幾度、上下左右有沒有認對
//   2. 手掌朝向：張開手各種轉法、放在畫面左邊和右邊 → 遊戲的 palmNrm（盾、法陣用）跟真的掌心方向差幾度
//   3. 揮動：拿著元素球往 8 個方向揮、往鏡頭推，手掌 4 種擺法 → 遊戲丟出去的方向（lastThrow）對不對
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8960), SI = +(process.argv[3] || 0), OUT = process.argv[4] || path.join(__dirname, `dir-${SI}.json`);
const SHAPES = [['標準', {}], ['長手指', { finger: 1.25 }], ['短胖手', { finger: 0.8, palmW: 1.2, thick: 1.4 }], ['寬手掌', { palmW: 1.25 }],
  ['小手', { size: 0.75 }], ['大手', { size: 1.25 }], ['細長手', { finger: 1.2, palmW: 0.85, thick: 0.85 }], ['短拇指', { thumb: 0.8 }]];
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const res = await pg.evaluate(async ([shape, name]) => {
    const S = document.getElementById('game').contentWindow.__sim, T = rig.THREE;
    S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); setHandShape(shape);
    // 遊戲裡量方向的小工具（在遊戲模組裡跑）
    S.dbg(`window.__dp = () => { const hi = lastHands.findIndex(x => vis(x)); if (hi < 0) return null; const h = lastHands[hi];
      const a = h.get('index-finger-phalanx-proximal'), t = h.get('index-finger-tip'), pf = palmFrame(h), pn = palmNrm(hi), sp = palmSpot(hi);
      const ad = typeof aimDir === 'function' ? aimDir(hi, h) : (a && t ? t.clone().sub(a).normalize() : null); const ph = typeof palmDir === 'function' ? palmDir(hi) : pf ? pf.nrm.clone().multiplyScalar((pf.nrm.z >= 0 ? 1 : -1) * (G[hi].back ? -1 : 1)) : null;   // 手機模式掌心那一面（palmSpot 的算法）
      return { hi, ps: G[hi].ps, back: !!G[hi].back, point: ad ? ad.toArray() : null, raw: a && t ? t.clone().sub(a).normalize().toArray() : null, nrm: pf ? pf.nrm.toArray() : null, palm: ph ? ph.toArray() : null, palmMR: pn ? pn.toArray() : null, spot: sp ? sp.toArray() : null }; };
      window.__ball = () => { for (let i = 0; i < MAXH; i++) if (vis(lastHands[i])) { const c = C[i], p = palmSpot(i); c.st = 'ball'; c.el = 0; c.age = 1; c.lostT = 0; c.hist.length = 0; c.anc = null; c.multi = 1; c.mix = 0; c.zh = []; if (p) { c.pos.copy(p); c.tgt.copy(p); } } };
      window.__mag = () => { for (const c of C) { c.mag = [-1]; c.gcd = 0; } };
      window.__thr = () => ({ log: fireLog.filter(x => x === 'throw' || x === 'grow-throw'), dir: lastThrow ? lastThrow.dir : null, st: C.slice(0, 3).map(c => c.st) });`);
    const gw = document.getElementById('game').contentWindow;
    // 標準答案：骨頭位置 → 鏡頭座標 → 遊戲畫面座標（x 鏡像）
    const P = n => { rig.scene.updateMatrixWorld(true); const v = rig.bones[n].getWorldPosition(new T.Vector3()).applyMatrix4(rig.cam.matrixWorldInverse); return new T.Vector3(-v.x, v.y, v.z); };
    const truthPoint = () => P('index-finger-tip').sub(P('index-finger-phalanx-proximal')).normalize();
    const truthNrm = () => { const w = P('wrist'), ip = P('index-finger-phalanx-proximal'), mp = P('middle-finger-phalanx-proximal'), pp = P('pinky-finger-phalanx-proximal'); const lat = ip.clone().sub(pp).normalize(), fwd = mp.clone().sub(w); fwd.addScaledVector(lat, -fwd.dot(lat)).normalize(); return new T.Vector3().crossVectors(lat, fwd).normalize(); };
    const palmC = () => P('wrist').add(P('middle-finger-phalanx-proximal')).multiplyScalar(0.5);
    const ang = (a, b) => (a && b ? Math.acos(Math.max(-1, Math.min(1, a.clone().normalize().dot(b.clone().normalize())))) * 180 / Math.PI : null);
    const V = a => (a ? new T.Vector3(...a) : null);
    const lab3 = v => { const ax = [['畫面右', v.x], ['畫面左', -v.x], ['上', v.y], ['下', -v.y], ['朝鏡頭', v.z], ['遠離鏡頭', -v.z]].sort((p, q) => q[1] - p[1]); return ax[0][0]; };
    const lab2 = v => { const a = Math.atan2(v.y, v.x) * 180 / Math.PI; return ['右', '右上', '上', '左上', '左', '左下', '下', '右下'][((Math.round(a / 45) % 8) + 8) % 8]; };
    const hold = async (pose, o, n = 12) => { for (let i = 0; i < n; i++) { applyPose(POSES[pose], o); S.mpFrame(await detectA(), 640 / 480, 1 / 30, true); } };
    const out = { shape: name, point: [], palm: [], swing: [] };
    // 拇指掌心正負號：0 度（掌心朝鏡頭）時真的掌心方向要朝鏡頭（+z）
    applyPose(POSES.open, {}); const nrmSign = truthNrm().z >= 0 ? 1 : -1;
    // ---- 1. 指向 ----
    const PO = [['往上', {}], ['右上 45°', { rz: -45 }], ['往右', { rz: -90 }], ['右下 135°', { rz: -135 }], ['往下', { rz: 180 }], ['左下 135°', { rz: 135 }], ['往左', { rz: 90 }], ['左上 45°', { rz: 45 }],
      ['往上＋前傾 50°', { rx: 50 }], ['往上＋後仰 50°', { rx: -50 }], ['往右＋轉 40°', { rz: -90, ry: 40 }], ['往左＋手背朝鏡頭', { rz: 90, ry: 180 }]];
    // 開槍（遊戲真正的射擊）：手槍拿 10 格 → 拇指收下去變比一 → 看射出去的方向
    for (const [an, o] of PO) {
      resetGame(); const oo = { ...o, x: 0.04, y: -0.01 }; await hold('gun', oo, 10); gw.__mag(); S.fireReset(); await hold('gun', oo, 3); await hold('point', oo, 6); applyPose(POSES.point, oo);
      const tv = truthPoint(), th = gw.__thr(); const gv = th.dir ? V(th.dir) : null;
      out.point.push({ pose: '開槍（手槍→比一）', an, ps: gv ? 'shot' : 'none', truth: lab3(tv), game: gv ? lab3(gv) : '沒開槍', err3: gv ? Math.round(ang(tv, gv)) : null,
        err2: gv ? Math.round(ang(new T.Vector3(tv.x, tv.y, 0), new T.Vector3(gv.x, gv.y, 0))) : null, t2: lab2(tv), g2: gv ? lab2(gv) : '-', tz: +tv.z.toFixed(2), gz: gv ? +gv.z.toFixed(2) : null });
    }
    for (const pose of ['point', 'gun', 'sword']) for (const [an, o] of PO) {
      resetGame(); const oo = { ...o, x: 0.04, y: -0.01 }; await hold(pose, oo); applyPose(POSES[pose], oo);
      const tv = truthPoint(), g = gw.__dp(); const gv = g && V(g.point);
      out.point.push({ pose, an, ps: g ? g.ps : 'none', truth: lab3(tv), game: gv ? lab3(gv) : '沒偵測到', err3: gv ? Math.round(ang(tv, gv)) : null,
        err2: gv ? Math.round(ang(new T.Vector3(tv.x, tv.y, 0), new T.Vector3(gv.x, gv.y, 0))) : null, t2: lab2(tv), g2: gv ? lab2(gv) : '-', tz: +tv.z.toFixed(2), gz: gv ? +gv.z.toFixed(2) : null });
    }
    // ---- 2. 手掌朝向（畫面左邊、右邊各一次）----
    const PA = [['正對鏡頭', {}], ['左轉 30°', { ry: 30 }], ['左轉 60°', { ry: 60 }], ['右轉 30°', { ry: -30 }], ['右轉 60°', { ry: -60 }], ['前倒 30°', { rx: 30 }], ['前倒 60°', { rx: 60 }],
      ['後仰 30°', { rx: -30 }], ['後仰 60°', { rx: -60 }], ['平面轉 45°', { rz: 45 }], ['平面轉 90°', { rz: 90 }], ['手背朝鏡頭', { ry: 180 }], ['手背＋轉 30°', { ry: 150 }], ['斜著混合', { rx: 20, ry: 30, rz: -20 }]];
    // 兩種出現方式：直接以這個角度出現（最難）、先正對鏡頭再慢慢轉過去（玩的時候比較常見）
    const lerpO = (o, t) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, k === 'x' || k === 'y' ? v : v * t]));
    for (const entry of ['直接出現', '從正對轉過去']) for (const side of [-0.07, 0.07]) for (const [an, o] of PA) {
      resetGame(); const oo = { ...o, x: side, y: -0.01 };
      if (entry === '從正對轉過去') { await hold('open', { x: side, y: -0.01 }, 10); for (let k = 1; k <= 10; k++) await hold('open', lerpO(oo, k / 10), 1); await hold('open', oo, 6); } else await hold('open', oo);
      applyPose(POSES.open, oo);
      const tv = truthNrm().multiplyScalar(nrmSign), g = gw.__dp(); const gv = g && V(g.palm);
      out.palm.push({ entry, side: side < 0 ? '畫面右' : '畫面左', an, slot: g ? g.hi : -1, back: g ? g.back : null, tBack: tv.z < 0, truth: lab3(tv), game: gv ? lab3(gv) : '沒偵測到', err3: gv ? Math.round(ang(tv, gv)) : null, tv: tv.toArray().map(v => +v.toFixed(2)), gv: gv ? gv.toArray().map(v => +v.toFixed(2)) : null });
    }
    // ---- 3. 揮動（拿著元素球）----
    const OR = [['掌心朝鏡頭', {}], ['斜 30°', { rx: 25, rz: 20 }], ['手背朝鏡頭', { ry: 180 }], ['側面', { ry: 70 }]];
    const DIRS = [['右', 0], ['右上', 45], ['上', 90], ['左上', 135], ['左', 180], ['左下', 225], ['下', 270], ['右下', 315]];
    const swing = async (o, deg, L, n) => {   // 拿著球，從「中心往反方向退 L/2」揮到「中心往前 L/2」，n 格（每秒 30 格）
      const r = deg * Math.PI / 180, dx = -Math.cos(r) * L, dy = Math.sin(r) * L, x0 = -dx / 2, y0 = -0.01 - dy / 2;   // 鏡頭座標的 x 跟畫面相反（鏡像）
      resetGame(); const base = { ...o, x: x0, y: y0 }; await hold('open', base, 10); gw.__ball(); S.fireReset(); await hold('open', base, 4);
      const c0 = palmC();
      for (let i = 1; i <= n; i++) { const u = i / n; applyPose(POSES.open, { ...o, x: x0 + dx * u, y: y0 + dy * u }); S.mpFrame(await detectA(), 640 / 480, 1 / 30, true); }
      const c1 = palmC(); for (let i = 0; i < 6; i++) { applyPose(POSES.open, { ...o, x: x0 + dx, y: y0 + dy }); S.mpFrame(await detectA(), 640 / 480, 1 / 30, true); }
      const tv = c1.clone().sub(c0); tv.z = 0; const th = gw.__thr(), gv = th.dir ? V(th.dir) : null; if (gv) gv.z = 0;
      return { truth: lab2(tv), thrown: th.log.length, game: gv ? lab2(gv) : '沒丟出去', err2: gv ? Math.round(ang(tv, gv)) : null };
    };
    for (const [on, o] of OR) {
      for (const [dn, deg] of DIRS) out.swing.push({ orient: on, dir: dn, ...(await swing(o, deg, 0.3, 6)) });
      // 往鏡頭推
      resetGame(); const base = { ...o, x: 0, y: -0.01 }; await hold('open', base, 10); gw.__ball(); S.fireReset(); await hold('open', base, 4);
      for (let i = 0; i <= 8; i++) { applyPose(POSES.open, { ...o, x: 0, y: -0.01, z: 0.025 * i }); S.mpFrame(await detectA(), 640 / 480, 1 / 30, true); }
      for (let i = 0; i < 8; i++) { applyPose(POSES.open, { ...o, x: 0, y: -0.01, z: 0.2 }); S.mpFrame(await detectA(), 640 / 480, 1 / 30, true); }
      const th = gw.__thr(); out.swing.push({ orient: on, dir: '往鏡頭推', truth: '朝鏡頭', thrown: th.log.length, game: th.log.includes('grow-throw') ? '朝鏡頭' : th.dir ? '其他方向 ' + lab2(V(th.dir)) : '沒丟出去', err2: null });
    }
    // 揮多遠、多快才會丟（掌心朝鏡頭，往左、往上、往右下）
    out.speed = [];
    for (const [L, n] of [[0.12, 6], [0.2, 6], [0.25, 6], [0.3, 6], [0.3, 4], [0.3, 3], [0.3, 2]]) for (const [dn, deg] of [['左', 180], ['上', 90], ['右下', 315]]) out.speed.push({ L, n, dir: dn, ...(await swing({}, deg, L, n)) });
    setHandShape({}); return out;
  }, [SHAPES[SI][1], SHAPES[SI][0]]);
  res.errors = errs.slice(0, 5); fs.writeFileSync(OUT, JSON.stringify(res)); console.log('DONE', SHAPES[SI][0], res.point.length, res.palm.length, res.swing.length, errs.length ? errs[0] : '');
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
