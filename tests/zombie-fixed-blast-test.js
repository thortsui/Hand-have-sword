// 殭屍模式「爆炸範圍固定」＋「殭屍、車速變慢」測試（2026-12-21，V0.3.46）
//   使用者：「殭屍模式的攻擊範圍要固定，以及殭屍的速度慢一點，目前距離不錯」→ 選了「法術爆炸範圍固定」「慢 30%」；
//     追加：「殭屍和車速的速度在以上的減速後再砍一半」→ 殭屍追趕速度 ×0.35、車速 4.5 → 2.25
//   F1～F4 爆炸圈：手邊爆（球還在手邊 → 沿相機→球找第一隻殭屍）／街上爆（丟到街上）× 近（10 公尺）／遠（35 公尺）
//      → 炸飛的＝離落點 ZB_BLAST_R（3.5 公尺）內的全部、圈外一隻都沒有；四種情況半徑一樣；招式大小 r 不同（0.3 倍～3 倍）半徑也一樣
//   F5 手邊爆沒瞄到殭屍：落在那條線碰到地面的點
//   F6 範圍招式（落點 ANC）：固定 ZB_AREA_R（5 公尺）
//   F7 結印／拿著的球（DMG_HELD）：不炸飛
//   F8 光束（手那一層）近／遠寬度都固定 ZB_BEAM_R（1 公尺）；劍 ZB_SWORD_R（0.6 公尺）、只砍 6 公尺內
//   S1～S5 速度：車速 2.25、新生殭屍追趕速度 0.805～1.295、時間久了上限 2.275；遠處殭屍在車子座標裡每秒靠近 ≈ 自己的追趕速度；
//      走路動畫步頻＝真正的地面速度（S.V＋GAIN×近車減速）× WALK_K（不滑步）；跑 60 秒後被抓判定照舊（站著不動會被抓、扣血）
//   S7 遠處人少就多補：站著 60 秒，每 10 秒車尾後 3～53 公尺每 5 公尺都有殭屍，在追的不超過目標
//   頁面錯誤 0
// 用法：node tests/zombie-fixed-blast-test.js [low]
const path = require('path'), http = require('http'), fs = require('fs');
const pwPath = (() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const { chromium } = require(pwPath);
const root = path.join(__dirname, '..');
const LV = process.argv[2] || 'low';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm', '.bin': 'application/octet-stream', '.svg': 'image/svg+xml', '.css': 'text/css' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];

srv.listen(0, async () => {
  const port = srv.address().port, b = await chromium.launch({ args: ARGS });
  const rows = [];
  const ok = (name, cond, extra) => { rows.push({ name, ok: !!cond }); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };
  const ctx = await b.newContext({ viewport: { width: 900, height: 506 }, serviceWorkers: 'block' });
  const pg = await ctx.newPage(), errs = []; pg.on('pageerror', e => errs.push(e.message.slice(0, 200)));
  await pg.goto(`http://127.0.0.1:${port}/index.html?sim&q=${LV}`, { waitUntil: 'load', timeout: 180000 });
  await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.dome && !!FOREST2'), null, { timeout: 300000, polling: 500 });
  const D = s => pg.evaluate(x => window.__sim.dbg(x), s);
  await D(`(async () => { await zbLoad(); await zbModel(); __sim.phoneLike(true); ZB.want = true; try { __sim.vr(true); } finally { ZB.want = false; } vrTick(1e-4); return 0; })()`);
  // 共用：在頁面裡定義小工具（擺一群殭屍、算「圈內有誰」、比對炸飛的）
  await D(`(() => { window.__fb = {
    put(cx, cz) { ZB.W.reset(); ZB.W.setTarget(0); ZB.kills = 0; MON.hp = 1e6; MON.over = false; ZB.W.crowd(70, cx, cz, 4.5); ZB.W.crowd(70, cx, cz, 4.5); return 0; },
    walk() { const a = ZB.W._a, s = []; for (let i = 0; i < a.st.length; i++) if (a.st[i] === 1) s.push(i); return s; },
    cmp(before, c, R) { const a = ZB.W._a; let inside = 0, hitIn = 0, hitOut = 0, maxD = 0, minMiss = 99;
      for (const i of before) { const d = Math.hypot(a.X[i] - c.x, Math.max(0, Math.abs(a.Y[i] + a.SC[i] - c.y) - 0.55), a.Z[i] - c.z), hit = a.st[i] === 2;
        if (d < R) { inside++; if (hit) hitIn++; else minMiss = Math.min(minMiss, d); } else if (hit) hitOut++; if (hit) maxD = Math.max(maxD, d); }
      return { inside, hitIn, hitOut, maxD: +maxD.toFixed(2), minMiss: minMiss === 99 ? null : +minMiss.toFixed(2) }; },
    ballToward(x, y, z, k = 0.9) { const c = new THREE.Vector3().setFromMatrixPosition(VR.cam.matrixWorld), d = new THREE.Vector3(x, y, z).sub(c).normalize(); return space.worldToLocal(c.addScaledVector(d, k)); },
  }; return 0; })()`);
  const R0 = await D(`({ b: ZB_BLAST_R, a: ZB_AREA_R, beam: ZB_BEAM_R, sw: ZB_SWORD_R })`);
  ok('常數：一般 3.5、範圍 5、光束 1、劍 0.6 公尺', R0.b === 3.5 && R0.a === 5 && R0.beam === 1 && R0.sw === 0.6, R0);
  const blast = (mode, cz, rk) => D(`(() => { __fb.put(0, ${cz}); const before = __fb.walk();
    const p = ${mode === 'hand' ? `__fb.ballToward(0, 1, ${cz})` : `space.worldToLocal(new THREE.Vector3(0, 1, ${cz}))`};
    monBlast(p, ${rk} * vrConv, 4, 0); const c = ZB.last; return { last: c, ...__fb.cmp(before, c, c.R), n: before.length }; })()`);
  const res = {};
  for (const [mode, nm] of [['hand', '手邊爆'], ['street', '街上爆']]) for (const [cz, dn] of [[-10, '近 10 公尺'], [-35, '遠 35 公尺']]) for (const rk of [0.3, 3]) {
    const r = await blast(mode, cz, rk); res[mode + cz + '_' + rk] = r;
    ok(`F ${nm}・${dn}・招式大小 ×${rk}：圈內（3.5 公尺）全炸飛、圈外 0`, r.last.R === 3.5 && r.last.deep === (mode === 'street') && r.inside >= 5 && r.hitIn === r.inside && r.hitOut === 0, { how: r.last.how, c: [r.last.x, r.last.y, r.last.z], oldR: r.last.oldR, inside: r.inside, hitIn: r.hitIn, hitOut: r.hitOut, maxD: r.maxD, n: r.n });
  }
  const hn = res['hand-10_3'], hf = res['hand-35_3'];
  ok('F 手邊爆落點＝線上第一隻殭屍（近：落點在人群前緣、不會穿到後面；遠：在 35 公尺那群）', hn.last.how === 'zombie' && hf.last.how === 'zombie' && hn.last.z > -10 && hn.last.z < -5 && hf.last.z > -35 && hf.last.z < -29, { near: hn.last, far: hf.last });
  // F5 手邊爆、線上沒殭屍 → 地面點
  const g5 = await D(`(() => { __fb.put(4, -40); const c0 = new THREE.Vector3().setFromMatrixPosition(VR.cam.matrixWorld), gx = -3, gz = -12; const p = __fb.ballToward(gx, 0, gz); monBlast(p, vrConv, 4, 0); return { last: ZB.last, kills: ZB.kills }; })()`);
  ok('F5 手邊爆沒瞄到殭屍：落在地面點（x≈-3、z≈-12，高度拉到 1 公尺）', g5.last.how === 'ground' && Math.abs(g5.last.x + 3) < 0.05 && Math.abs(g5.last.z + 12) < 0.05 && g5.last.y === 1 && g5.kills === 0, g5);
  // F6 範圍招式（ANC 落點）
  const a6 = await D(`(() => { __fb.put(0, -14); const before = __fb.walk(), p = space.worldToLocal(new THREE.Vector3(0, 1, -14)); ANC = { g: { matrix: new THREE.Matrix4() }, G: 1, minR: 0 }; try { monBlast(p, 0.5 * vrConv, 4, 0); } finally { ANC = null; } const c = ZB.last; return { last: c, ...__fb.cmp(before, c, c.R) }; })()`).catch(e => ({ err: String(e) }));
  ok('F6 範圍招式（落點）：固定 5 公尺、圈內全炸飛、圈外 0', a6.last && a6.last.R === 5 && a6.last.area && a6.hitIn === a6.inside && a6.inside > 5 && a6.hitOut === 0, a6);
  // F7 DMG_HELD
  const h7 = await D(`(() => { __fb.put(0, -10); heldFx(() => monBlast(__fb.ballToward(0, 1, -10), vrConv, 4, 0)); heldFx(() => monBlast(space.worldToLocal(new THREE.Vector3(0, 1, -10)), vrConv, 4, 0)); return { kills: ZB.kills, fly: ZB.W.stats().fly }; })()`);
  ok('F7 結印／拿在手上（DMG_HELD）：手邊、街上都不炸飛', h7.kills === 0 && h7.fly === 0, h7);
  // F8 光束：手那一層的線段（從手往前）掃過近／遠兩群：被打到的都在線 1 公尺內、線 0.6 公尺內的都有被打到
  const beam = (cz, sword) => D(`(() => { __fb.put(0, ${cz}); const before = __fb.walk(), a = ZB.W._a, c = new THREE.Vector3().setFromMatrixPosition(VR.cam.matrixWorld);
    const A = __fb.ballToward(0, 1, ${cz}, 0.5), B = __fb.ballToward(0, 1, ${cz}, 1.2); ${sword ? 'DMG_SWORD = true;' : ''} try { monSeg(A, B, 0.05 * vrConv, 30, 0, 1 / 60); } finally { DMG_SWORD = false; }
    const T = new THREE.Vector3(0, 1, ${cz}), dir = T.clone().sub(c).normalize(); let hit = 0, maxD = 0, inMiss = 0, inN = 0;
    for (const i of before) { const p = new THREE.Vector3(a.X[i], a.Y[i] + a.SC[i], a.Z[i]), t = p.clone().sub(c).dot(dir), q = c.clone().addScaledVector(dir, t), d = Math.hypot(p.x - q.x, p.z - q.z, Math.max(0, Math.abs(p.y - q.y) - 0.55)); const h = a.st[i] === 2;
      if (h) { hit++; maxD = Math.max(maxD, d); } if (d < ${sword ? 0.3 : 0.6}) { inN++; if (!h) inMiss++; } }
    return { seg: ZB.lastSeg, hit, maxD: +maxD.toFixed(2), inN, inMiss }; })()`);
  const bn = await beam(-10, false), bf = await beam(-35, false);
  ok('F8 光束近（10 公尺）：寬度固定 1 公尺（打到的都在 1.05 公尺內、線附近的全打到）', bn.seg.R === 1 && bn.hit > 0 && bn.maxD <= 1.05 && bn.inMiss === 0, bn);
  ok('F8 光束遠（35 公尺）：寬度一樣 1 公尺（以前畫面角度固定，遠處變好幾公尺寬）', bf.seg.R === 1 && bf.hit > 0 && bf.maxD <= 1.05 && bf.inMiss === 0, bf);
  const sw = await beam(-4, true), swf = await beam(-10, true);
  ok('F8 劍：寬 0.6 公尺、6 公尺外不砍', sw.seg.R === 0.6 && sw.seg.sword && sw.maxD <= 0.65 && swf.hit === 0, { near: sw, far10: { hit: swf.hit } });
  // S1～S5 速度
  const s1 = await D(`(() => { ZB.W.reset(); ZB.W.setTarget(1e9); MON.hp = 1e6; MON.over = false; const d0 = ZB.W.S.dist; vrTick(1 / 30); __sim.monTick(1 / 30); const a = ZB.W._a; let lo = 9, hi = 0;
    for (let i = 0; i < a.st.length; i++) if (a.st[i] === 1) { lo = Math.min(lo, a.GAIN[i]); hi = Math.max(hi, a.GAIN[i]); }
    for (let k = 0; k < 29; k++) { vrTick(1 / 30); __sim.monTick(1 / 30); } return { V: ZB.W.S.V, lo: +lo.toFixed(3), hi: +hi.toFixed(3), dist1s: +(ZB.W.S.dist - d0).toFixed(3) }; })()`);
  ok('S1 車速 2.25（舊 4.5 的一半）：1 秒走 2.25 公尺', s1.V === 2.25 && Math.abs(s1.dist1s - 2.25) < 0.02, s1);
  ok('S2 開場殭屍追趕速度 0.805～1.295（舊 2.3～3.7 ×0.35）', s1.lo >= 0.8049 && s1.hi <= 1.2951 && s1.hi - s1.lo > 0.3, s1);
  const s3 = await D(`(() => { ZB.W.reset(); ZB.W.S.t = 600; ZB.W.setTarget(1e9); vrTick(1 / 30); __sim.monTick(1 / 30); const a = ZB.W._a; let lo = 9, hi = 0; for (let i = 0; i < a.st.length; i++) if (a.st[i] === 1) { lo = Math.min(lo, a.GAIN[i]); hi = Math.max(hi, a.GAIN[i]); } return { lo: +lo.toFixed(3), hi: +hi.toFixed(3) }; })()`);
  ok('S3 玩很久（10 分鐘）追趕速度上限 2.275（舊 6.5 ×0.35）', Math.abs(s3.hi - 2.275) < 1e-3 && s3.lo >= 2.27, s3);
  const s4 = await D(`(() => { ZB.W.reset(); ZB.W.setTarget(1e9); vrTick(1 / 30); __sim.monTick(1 / 30); const a = ZB.W._a, gz = ZB.W.tailZ - 0.25, far = []; for (let i = 0; i < a.st.length; i++) if (a.st[i] === 1 && gz - a.Z[i] > 30) far.push([i, a.Z[i], a.AP[i]]);
    for (let k = 0; k < 30; k++) { vrTick(1 / 30); __sim.monTick(1 / 30); } let n = 0, errs = [], apErr = 0, apN = 0; const md = !!ZB.W.model;
    for (const [i, z0] of far) if (a.st[i] === 1) { n++; errs.push(Math.abs((a.Z[i] - z0) - a.GAIN[i]) / a.GAIN[i]); } errs.sort((x, y) => x - y); const err = errs[errs.length >> 1] || 9;
    // 步頻：遠處（f＝1）每格 AP 增加 (S.V＋GAIN)×WK×dt
    const ap0 = far.map(([i]) => a.AP[i]); vrTick(1 / 30); __sim.monTick(1 / 30); far.forEach(([i], k) => { if (a.st[i] !== 1 || !md) return; const dAP = a.AP[i] - ap0[k], want = (2.25 + a.GAIN[i]) * a.WK[i] / 30; apN++; apErr = Math.max(apErr, Math.abs(dAP - want) / want); });
    return { n, err: +err.toFixed(3), md, apN, apErr: +apErr.toFixed(3) }; })()`);
  ok('S4 遠處殭屍 1 秒靠近 ≈ 自己的追趕速度（中位數誤差 < 10%；個別會被推擠）', s4.n > 20 && s4.err < 0.1, s4);
  ok('S5 走路步頻＝地面速度×這一隻的步幅係數 WK（2026-12-21 起＝0.33×種類×隨機 ±15%；誤差標準不變 2%；有新模型才量）', !s4.md || (s4.apN > 20 && s4.apErr < 0.02), s4);
  const s6 = await D(`(() => { ZB.W.reset(); ZB.W.setTarget(1e9); MON.hp = MON.maxHp; MON.over = false; let t = 0, first = -1; const h0 = MON.hp; for (; t < 120 && !MON.over; t += 1 / 30) { vrTick(1 / 30); __sim.monTick(1 / 30); if (first < 0 && MON.hp < h0) first = t; } return { firstGrab: +first.toFixed(1), overAt: MON.over ? +t.toFixed(1) : null, grabs: ZB.W.S.grabs, dist: +ZB.W.S.dist.toFixed(1) }; })()`);
  ok('S6 站著不動：還是會被追上扣血（記錄第一次被抓、倒下的秒數）', s6.firstGrab > 0, s6);
  // S7 遠處人少就多補（2026-12-21 使用者選）：站著不出手 60 秒，每 10 秒看車尾後 3～53 公尺每 5 公尺一格都有殭屍；「在追的」從不超過目標
  const s7 = await D(`(() => { ZB.W.reset(); ZB.W.setTarget(1e9); ZB.W.setAdaptive(false); MON.hp = 1e6; MON.over = false; const a = ZB.W._a, gz = ZB.W.tailZ - 0.25, out = []; let over = 0;
    for (let k = 1; k <= 1800; k++) { vrTick(1 / 30); __sim.monTick(1 / 30); if (ZB.W.S.walk > ZB.W.S.target) over++;
      if (k % 300 === 0) { const bins = new Array(10).fill(0); for (let i = 0; i < a.st.length; i++) if (a.st[i] === 1) { const b = Math.floor((gz - a.Z[i] - 3) / 5); if (b >= 0 && b < 10) bins[b]++; } out.push(bins); } }
    MON.hp = MON.maxHp; ZB.W.setAdaptive(true); return { out, over, target: ZB.W.S.target }; })()`);
  ok('S7 站著 60 秒：每 10 秒 3～53 公尺每格都有殭屍、在追的從不超過目標', s7.out.every(b => b.every(n => n > 0)) && s7.over === 0, s7);
  ok('頁面錯誤 0', errs.length === 0, errs.slice(0, 5));
  await ctx.close(); await b.close(); srv.close();
  const bad = rows.filter(r => !r.ok); console.log(`\n合計 ${rows.length} 項：通過 ${rows.length - bad.length}、未過 ${bad.length}`);
  process.exit(bad.length ? 1 : 0);
});
