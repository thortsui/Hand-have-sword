// 連機模式整合測試（V0.1.24）：2 個瀏覽器分頁（房主＋玩家），用假鏡頭進森林，測：開房／加入、進森林、怪物同步、玩家打怪傷害送到房主、怪物死掉兩邊都消失、
//   牆被打扣血兩邊一致、玩家丟球別人看得到、看得到隊友的人形、職業倍率。用法：node tests/coop-test.js <port> [direct|relay]
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8981), MODE = process.argv[3] || 'direct';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.task': 'application/octet-stream' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] });
  const ctx = await b.newContext({ viewport: { width: 900, height: 600 }, permissions: ['camera'] });
  const q = MODE === 'relay' ? '?sim&net=relay' : '?sim';
  const H = await ctx.newPage(), P = await ctx.newPage(); const errs = { host: [], cl: [] };
  H.on('pageerror', e => errs.host.push(e.message)); P.on('pageerror', e => errs.cl.push(e.message));
  for (const pg of [H, P]) { await pg.goto(`http://localhost:${port}/index.html${q}`, { timeout: 120000 }); await pg.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); }
  const out = { mode: MODE };
  // 房主開房
  await H.evaluate(() => { document.getElementById('coopBtn').click(); document.getElementById('coopName').value = '房主'; document.querySelector('#coopCls [data-c="mage"]').click(); document.getElementById('coopHost').click(); });
  await H.waitForFunction(() => window.__sim.dbg('COOP.code'), null, { timeout: 60000 });
  const code = await H.evaluate(() => window.__sim.dbg('COOP.code')); out.code = code;
  // 玩家加入
  await P.evaluate(c => { document.getElementById('coopBtn').click(); document.getElementById('coopName').value = '阿強'; document.querySelector('#coopCls [data-c="warrior"]').click(); document.getElementById('coopCode').value = c; document.getElementById('coopJoin').click(); }, code);
  await P.waitForFunction(() => window.__sim.dbg('COOP.role === "client" && COOP.players.size >= 2'), null, { timeout: 60000 });
  out.join = { hostSees: await H.evaluate(() => window.__sim.dbg('COOP.players.size')), via: await P.evaluate(() => window.__sim.dbg('COOP.net.state.via')), qr: await H.evaluate(() => !document.getElementById('coopQR').hidden) };
  // 兩邊進森林（玩家先進、房主後進＝開始）
  await P.evaluate(() => document.getElementById('coopGo').click()); await P.waitForFunction(() => window.__sim.dbg('COOP.inForest'), null, { timeout: 90000 });
  await H.evaluate(() => document.getElementById('coopGo').click()); await H.waitForFunction(() => window.__sim.dbg('COOP.inForest'), null, { timeout: 90000 });
  await H.evaluate(() => window.__sim.dbg('MON.breakT = 0.1'));
  await sleep(3000); await H.evaluate(() => window.__sim.dbg("for (let i = 0; i < 3; i++) monSpawn('slime')")); await sleep(6000);   // 容器裡很慢：直接生怪
  const st = pg => pg.evaluate(() => window.__sim.dbg(`({ wave: MON.wave, wall: MON.hp, mons: MON.list.filter(m => m.nid).map(m => [m.nid, +m.w.x.toFixed(1), +m.w.z.toFixed(1), +m.hp.toFixed(2)]), avatars: COOP.avatars.size, block: COOP.block, px: +VR.px.toFixed(2), pz: +VR.pz.toFixed(2), started: COOP.started, wait: !document.getElementById('coopWait').hidden })`));
  out.dbgHost = await H.evaluate(() => window.__sim.dbg(`({ list: MON.list.length, q: MON.queue.length, breakT: +MON.breakT.toFixed(2), spawnT: +(MON.spawnT || 0).toFixed(2), over: MON.over, skills: !document.getElementById('skills').hidden, avMod: !!COOP.avMod, mode, vr: MON.vr, players: [...COOP.players.values()].map(p => [p.id, p.ready, +p.x.toFixed(1)]), fx3dErr: fx3dErr.slice(0, 3) })`));
  const h1 = await st(H), p1 = await st(P);
  out.sync = { host: { wave: h1.wave, n: h1.mons.length, avatars: h1.avatars, px: h1.px }, cl: { wave: p1.wave, n: p1.mons.length, avatars: p1.avatars, px: p1.px, wait: p1.wait, block: p1.block } };
  const hm = new Map(h1.mons.map(m => [m[0], m])); let dmax = 0, matched = 0; for (const m of p1.mons) { const o = hm.get(m[0]); if (o) { matched++; dmax = Math.max(dmax, Math.hypot(o[1] - m[1], o[2] - m[2])); } }
  out.sync.matched = matched; out.sync.maxPosDiff = +dmax.toFixed(2);
  // 玩家打一隻怪（魔法戰士：魔法 0.5 倍）→ 房主那隻扣血
  const tgt = p1.mons[0] && p1.mons[0][0];
  if (tgt) {
    const before = (await st(H)).mons.find(m => m[0] === tgt);
    out.pendBefore = await P.evaluate(n => window.__sim.dbg(`(() => { const s0 = COOP.net.send; if (!COOP.sent) { COOP.sent = {}; COOP.net = { ...COOP.net, send: (m, to) => { COOP.sent[m.t] = (COOP.sent[m.t] || 0) + 1; return s0(m, to); } }; } const m = COOP.byNid.get(${n}); if (!m) return 'gone'; monHurt(m, 0.4, 0, true); return [COOP.pend.size, m.hp, m.nid]; })()`), tgt); await sleep(5000);
    out.sentCl = await P.evaluate(() => window.__sim.dbg('COOP.sent')); out.rxHost = await H.evaluate(() => window.__sim.dbg('COOP.rx'));
    const after = (await st(H)).mons.find(m => m[0] === tgt);
    out.hit = { nid: tgt, before: before && before[3], after: after && after[3], expectDrop: 0.2 };
    // 打死它 → 兩邊都消失
    await P.evaluate(n => window.__sim.dbg(`(() => { const m = COOP.byNid.get(${n}); if (m) monHurt(m, 999, -1, true); })()`), tgt); await sleep(5000);
    out.kill = { hostHas: (await st(H)).mons.some(m => m[0] === tgt), clHas: (await st(P)).mons.some(m => m[0] === tgt) };
  }
  // 牆：房主把一隻怪搬到牆邊 → 牆扣血，玩家那邊也一樣
  await H.evaluate(() => window.__sim.dbg(`(() => { const m = MON.list.find(m => m.nid); if (m) { m.w.x = 15; m.w.z = WALL_Z - 0.3; } })()`)); await sleep(5000);   // 離玩家遠一點（不然會被擋下來）
  out.wall = { host: (await st(H)).wall, cl: (await st(P)).wall };
  // 玩家丟球 → 房主看到飛行中的球
  await P.evaluate(() => window.__sim.dbg(`coopFx({ k: 'orb', p: [VR.px, 1.4, VR.pz - 0.5], v: [0, 3, -14], el: 0, big: 1 })`)); await H.waitForFunction(() => window.__sim.dbg('(COOP.rx && COOP.rx.fx) || 0') > 0, null, { timeout: 15000 }).catch(() => {});
  out.fx = { rxFx: await H.evaluate(() => window.__sim.dbg('(COOP.rx && COOP.rx.fx) || 0')), hostFlies: await H.evaluate(() => window.__sim.dbg('COOP.flies.length + vrDomes.length')) };
  // 擋怪：房主把一隻怪放到玩家面前 → 玩家的擋怪值下降
  const pp = await st(P);
  await H.evaluate(([x, z]) => window.__sim.dbg(`(() => { const m = MON.list.find(m => m.nid); if (m) { m.w.x = ${x}; m.w.z = ${z} - 0.9; } })()`), [pp.px, pp.pz]); await sleep(3000);
  out.block = { before: pp.block, after: (await st(P)).block, hostView: await H.evaluate(() => window.__sim.dbg('[...COOP.players.values()].filter(p => !p.host).map(p => +p.block.toFixed(2))')) };
  await H.screenshot({ timeout: 240000, path: '/data/coop-host.png' }); await P.screenshot({ timeout: 240000, path: '/data/coop-cl.png' });
  out.clState = await P.evaluate(() => window.__sim.dbg('({ on: COOP.on, inForest: COOP.inForest, started: COOP.started, role: COOP.role, mode, vr: MON.vr, list: MON.list.length, byNid: COOP.byNid.size, rejoin: COOP.rejoinN || 0 })'));
  out.rx = { host: await H.evaluate(() => window.__sim.dbg('COOP.rx')), cl: await P.evaluate(() => window.__sim.dbg('COOP.rx')), clVia: await P.evaluate(() => window.__sim.dbg('COOP.net.state.via')) };
  out.errors = { host: errs.host.slice(0, 3), cl: errs.cl.slice(0, 3) };
  console.log(JSON.stringify(out, null, 1));
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
