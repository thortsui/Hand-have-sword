// 連線對戰測試（2026-12-28）：兩個分頁（房主＋玩家）用假鏡頭進對戰。
//   測：開房與加入、第三人被拒、倒數打不出傷害、雙向傷害與血量一致、走開閃得掉、護罩擋住、球對撞、劍、勝負、再來一場、對手離線、之後單人森林正常；
//       招式傷害公式（全部招式在範圍內、越複雜越高、自訂手勢不影響、多段命中不超過總額、不認得的代號不算）。
//   用法：node tests/coop-duel-test.js [截圖資料夾]；CALIB=1＝量每一類招式站著不動會中幾下（DUEL_FULL 的來源）；NET=relay＝走伺服器轉傳；W、H＝視窗大小
const http = require('http'), fs = require('fs'), path = require('path'); let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const root = path.join(__dirname, '..'), OUT = process.argv[2] || '', T = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm', '.svg': 'image/svg+xml', '.glb': 'model/gltf-binary' };
const srv = http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]); if (u === '/') u = '/index.html'; fs.readFile(path.join(root, u), (e, d) => { r.writeHead(e ? 404 : 200, { 'content-type': T[path.extname(u)] || 'application/octet-stream' }); r.end(e ? '' : d); }); });
const sleep = ms => new Promise(r => setTimeout(r, ms)), res = []; const ok = (n, c, x = '') => { res.push([n, !!c]); console.log((c ? 'PASS ' : 'FAIL ') + n + (x !== '' ? '　' + (typeof x === 'string' ? x : JSON.stringify(x)) : '')); };
const HELP = `window.__D = {
  at: (a, r) => { VR.px = DUEL_A.x + a; VR.pz = DUEL_A.z + r; },
  spot: (dx = 0) => { const s = Math.sin(VR.yaw), c = Math.cos(VR.yaw); return space.worldToLocal(new V3(VR.px - s * 0.7 + c * dx, 1.35, VR.pz - c * 0.7 - s * dx)); },
  ball: (code, el, dx = 0) => { CAST_TAG = duelTag({ i: 0 }, code); const tg = CAST_TAG; shots.push({ m: makeOrb(el, 33), el, pos: __D.spot(dx), dir: new V3(0, 0, -1), speed: 5, D: FB_D, age: 0, life: 1.6, em: {} }); CAST_TAG = null; return tg.cid; },
  face: () => { const p = duelFoeP(); VR.yaw = Math.atan2(-(p.x - VR.px), -(p.z - VR.pz)); VR.pitch = -0.05; },
  clear: () => { __D.sn = 0; snowT = blizT = 0; for (const f of lfx) f.t = f.dur; for (const e of ents) e.dead = true; for (const f of shots.splice(0)) f.m.userData.kill(); },
};0`;
(async () => {
  await new Promise(f => srv.listen(0, f)); const base = `http://127.0.0.1:${srv.address().port}/index.html`, W = +(process.env.W || 900), Hh = +(process.env.H || 600);
  const b = await pw.chromium.launch({ args: ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows'] });
  const ctx = await b.newContext({ viewport: { width: W, height: Hh }, permissions: ['camera'], serviceWorkers: 'block' }), errs = [];
  const open = async (n, x = '') => { const p = await ctx.newPage(); p.on('pageerror', e => errs.push(n + '：' + e.message.slice(0, 200))); p.on('console', m => { if (m.type() === 'warning' && /出錯|coop msg/.test(m.text())) errs.push(n + '：' + m.text().slice(0, 200)); }); await p.goto(`${base}?sim&q=low&fq=low${process.env.NET === 'relay' ? '&net=relay' : ''}${x}`); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 90000 }); return p; };
  const D = (p, s) => p.evaluate(x => window.__sim.dbg(x), s), wait = (p, s, ms = 60000) => p.waitForFunction(x => window.__sim.dbg(x), s, { timeout: ms, polling: 50 });
  const shot = async (p, n) => { if (OUT) await p.screenshot({ path: path.join(OUT, n + '.png') }); };
  // 進場：假鏡頭在第二個分頁偶爾會「找不到鏡頭」（V0.3.59 也會，跟遊戲無關）→ 回到大廳就再按一次
  const enter = async p => { for (let i = 0; i < 6; i++) { await p.evaluate(() => { document.getElementById('msg').textContent = ''; document.getElementById('coopGo').click(); }); await wait(p, `COOP.inForest || (!COOP.on && !$('coopLobby').hidden && $('msg').textContent)`, 90000); if (await D(p, 'COOP.inForest')) return; console.log('（假鏡頭沒開成，再按一次：' + await D(p, `$('msg').textContent`) + '）'); await sleep(1000); } throw Error('進不了場'); };
  const H = await open('房主'), P = await open('玩家');
  await H.evaluate(() => { document.getElementById('coopBtn').click(); document.getElementById('coopName').value = '房主'; }); await shot(H, 'lobby-coop');
  await H.evaluate(() => document.querySelector('#coopMode [data-m=duel]').click()); await sleep(200); await shot(H, 'lobby-duel');
  ok('選對戰時藏起職業', await H.evaluate(() => getComputedStyle(document.getElementById('coopCls')).display === 'none'));
  await H.evaluate(() => document.getElementById('coopHost').click()); await wait(H, 'COOP.code'); const code = await D(H, 'COOP.code');
  const join = async (p, n) => p.evaluate(([c, n]) => { document.getElementById('coopBtn').click(); document.getElementById('coopName').value = n; document.getElementById('coopCode').value = c; document.getElementById('coopJoin').click(); }, [code, n]);
  await join(P, '阿強'); await wait(P, 'COOP.duel && COOP.players.size === 2'); await sleep(600); await shot(H, 'room');
  ok('加入的人自動跟著對戰模式', await D(P, `COOP.duel && $('coopGo').textContent === '進入對戰' && COOP.cls === 'duel'`), await P.evaluate(() => document.getElementById('coopMsg').textContent));
  if (!process.env.CALIB) { const X = await open('第三人'); await join(X, '第三人'); await X.waitForFunction(() => /失敗/.test(document.getElementById('coopMsg').textContent), null, { timeout: 60000 }); const t = await X.evaluate(() => document.getElementById('coopMsg').textContent); ok('第三人被拒、有說明', /已滿.*兩個人/.test(t), t); await X.close(); }
  for (const p of [P, H]) { await enter(p); await D(p, HELP); if (p === P) { await sleep(1500); ok('對手沒進場時不開始', await D(P, `DUEL.ph === 'wait' && !$('coopWait').hidden`), await P.evaluate(() => document.getElementById('coopWait').textContent)); } }
  await Promise.all([H, P].map(p => wait(p, `DUEL.ph === 'count'`, 90000)));
  await D(H, `for (let i = 0; i < 3; i++) __D.ball('sword,open', 0, i * 0.1); 0`); await shot(H, 'count');
  await Promise.all([H, P].map(p => wait(p, `DUEL.ph === 'fight'`, 20000))); await sleep(1500);
  const st = async () => { const f = p => D(p, `({ hp: +DUEL.hp.toFixed(1), foe: +DUEL.foeHp.toFixed(1), ph: DUEL.ph, rn: DUEL.rn, x: VR.px, z: VR.pz, res: DUEL.res, cl: DUEL.stat.clash, blk: DUEL.stat.blocked })`); return { h: await f(H), p: await f(P) }; };
  let s = await st(); ok('倒數時丟的打不出傷害', s.h.hp === 100 && s.p.hp === 100, s.p.hp); ok('面對面相隔約 12 公尺', Math.abs(Math.hypot(s.h.x - s.p.x, s.h.z - s.p.z) - 12) < 0.3);
  const reset = () => Promise.all([H, P].map(p => D(p, `__D.clear(); DUEL.log = []; DUEL.cast.clear(); DUEL.last = {}; DUEL.hp = 100; DUEL.foeHp = 100; duelPlace(); 0`))).then(() => sleep(700)).then(() => Promise.all([H, P].map(p => D(p, `DUEL.hp = DUEL.foeHp = 100; DUEL.log = []; 0`)))).then(() => sleep(400));
  if (process.env.CALIB) {   // 每一類招式放一次，量對手站著不動中幾下、多少持續傷害
    await D(P, `{ const t0 = duelTake; } DUEL_WIN[0] = 1e9; 0`);
    await D(H, `const Q0 = COOP.net; COOP.net = { ...Q0, get state() { return Q0.state; }, send(m, to) { if (m.t === 'dh') for (const h of m.h) { const L = window.__hits || (window.__hits = []); L.push([h[1], h[3], h[5], h[7]]); } return Q0.send(m, to); } }; 0`);
    const list = await D(H, `(() => { const seen = {}, out = []; for (const sk of SKILLS) { const k = sk.kind + (sk.kind === 'combo' ? sk.style : '') + (sk.numSk ? (sk.el2 != null ? 'D' : 'N') : '') + (sk.ougi2 ? '2' : ''); const n = (seen[k] = (seen[k] || 0) + 1); if ([1, 4].includes(n)) out.push([k, sk.name, sk.seq0.join(','), sk.rep || 1, sk.multi || 1]); } return out; })()`);
    for (const [k, name, q, rep, multi] of list) { if (/^orb/.test(k)) continue; await reset(); await D(H, `window.__hits = []; __D.face(); __sim.castName(${JSON.stringify(q.split(','))}, 0, 0); 0`); await sleep(7000);
      const r = await D(H, `(() => { const o = {}; for (const [c, d, h, code] of window.__hits) { const q = o[code + '#' + c] = o[code + '#' + c] || { n: 0, raw: 0 }; if (h) q.n += d; else q.raw += d; } return o; })()`), hp = await D(P, 'DUEL.hp'), dmg = await D(H, `duelInfo(${JSON.stringify(q)})`);
      console.log(k, name, 'rep' + rep, JSON.stringify(dmg), '扣', (100 - hp).toFixed(1), Object.values(r).map(v => `${v.n}下/${v.raw.toFixed(1)}`).join(' '), Object.keys(r).length > 1 ? '多個編號' : ''); }
    console.log('錯誤', errs.slice(0, 5)); await b.close(); srv.close(); return;
  }
  // 傷害公式
  const F = await D(H, `(() => { const L = SKILLS.map(sk => ({ n: sk.name, q: sk.seq0, d: duelInfo(sk.seq0.join(',')).dmg })), A = [...L.map(x => x.d)], by = {}; for (const x of L) (by[x.q.length] = by[x.q.length] || []).push(x.d); let bad = 0, chk = 0; const M = new Map(L.map(x => [x.q.join(','), x.d]));
    for (const x of L) for (let j = 1; j < x.q.length - 1; j++) { const q = x.q.slice(); q.splice(j, 1); const d = M.get(q.join(',')); if (d != null) { chk++; if (!(x.d > d)) bad++; } }
    const big = duelInfo([0, 1, 2, 3, 4].map(e => START[e]).join(',') + ',point,three,four,point,three,four,point,three,four,point,three,open'), du = duelInfo('duo:mr,rock,three,open|rock,call,three,open');
    return { n: L.length, min: Math.min(...A), max: Math.max(...A), easy: duelInfo('fist,open').dmg, big: big && big.dmg, duo: du.dmg, avg: Object.entries(by).map(([k, v]) => [k, +(v.reduce((a, b) => a + b, 0) / v.length).toFixed(1)]), bad, chk, junk: [duelInfo('open,open'), duelInfo('sword,sword,open'), duelInfo('x'), duelInfo('duo:sword,open'), duelInfo(5)] }; })()`);
  ok('全部招式傷害在 8～45', F.min >= 8 && F.max <= 45 && F.big <= 45 && F.duo <= 45, { 招數: F.n, 最低: F.min, 最高: F.max, 握拳張開: F.easy, 十七步: F.big, 雙手雙屬性: F.duo }); ok('握拳→張開最低（8）', F.easy === 8 && F.min > 8);
  ok('越長越高（各長度平均）', F.avg.every((x, i) => !i || x[1] > F.avg[i - 1][1]), F.avg); ok('同一招多一個手勢一定更痛', F.bad === 0 && F.chk > 100, `${F.chk} 對`); ok('不認得的代號不算', F.junk.every(x => x === null));
  ok('自訂手勢不影響傷害', await D(H, `(() => { const sk = SKILLS.find(s => s.kind === 'ougi'), k = sk.seq0.join(','), a = duelInfo(duelCodeOf(sk)).dmg; SKSEQ[k] = ['sword', 'open']; sk.seq = ['sword', 'open']; const b = duelInfo(duelCodeOf({ ...sk })).dmg; delete SKSEQ[k]; sk.seq = sk.seq0; return a === b && a > 25; })()`));
  // 雙向傷害
  const near = (a, b) => Math.abs(a - b) < 0.6; const orb = await D(H, `duelInfo('sword,open').dmg`);
  for (const [A, B, n] of [[H, P, '房主打玩家'], [P, H, '玩家打房主']]) { await reset(); await D(A, `__D.face(); __D.ball('sword,open', 0); 0`); await sleep(2600); s = await st(); const [v, f] = A === H ? [s.p.hp, s.h.foe] : [s.h.hp, s.p.foe]; ok(n + '：一顆火球', near(100 - v, orb) && v === f, `扣 ${(100 - v).toFixed(1)}（表 ${orb}），對方看到 ${f}`); }
  await shot(P, 'fight');
  // 走開閃得掉
  await reset(); await D(H, `__D.face(); __D.ball('sword,open', 0); 0`); await sleep(150); for (let i = 0; i < 14; i++) { await D(P, `VR.px += 0.24; 0`); await sleep(70); } await sleep(1800); s = await st(); ok('橫著走 3.4 公尺閃得掉', s.p.hp === 100, s.p.hp);
  // 護罩：正面擋、背後不擋
  for (const [front, n] of [[true, '結界在正面：擋住'], [false, '結界在背後：擋不住']]) { await reset(); await D(P, `window.__w = { el: 1, alive: true, W: new V3(VR.px - Math.sin(VR.yaw) * ${front ? 1 : -1}, 1.3, VR.pz - Math.cos(VR.yaw) * ${front ? 1 : -1}), n: new V3() , Rw: 0.6 }; WARDS.push(__w); 0`); await sleep(300); await D(H, `__D.face(); __D.ball('sword,open', 0); 0`); await sleep(900); if (front) await shot(H, 'ward'); await sleep(1700); s = await st(); await D(P, `WARDS.splice(WARDS.indexOf(__w), 1); 0`); ok(n, front ? s.p.hp === 100 && s.p.blk > 0 : s.p.hp < 100, s.p.hp); }
  // 球對撞
  await reset(); const c0 = (await st()).h.cl; await Promise.all([D(H, `__D.face(); __D.ball('sword,open', 0); 0`), D(P, `__D.face(); __D.ball('mr,open', 1); 0`)]); await sleep(420); await shot(H, 'clash'); await sleep(2400); s = await st(); ok('兩顆球空中相撞，雙方都不扣血', s.h.cl === c0 + 1 && s.p.cl === s.h.cl && s.h.hp === 100 && s.p.hp === 100, s); ok('撞完兩邊都沒有殘留的球', (await D(H, 'shots.length')) + (await D(P, 'shots.length')) === 0);
  // 多段命中不超過總額
  await reset(); const q3 = 'sword,fist,three,fist,four,point,open', d3 = await D(H, `duelInfo('${q3}').dmg`); await D(H, `(() => { const tg = duelTag({ i: 0 }, '${q3}'); duelWith(tg, () => { for (let i = 0; i < 40; i++) monHurt(DUEL.foe, 9, 0, true); for (let i = 0; i < 20; i++) monHurt(DUEL.foe, 5, 0, false); }); })()`); await sleep(900); s = await st(); ok('同一招打 40 下＋持續傷害，合計不超過總額', near(100 - s.p.hp, d3), `扣 ${(100 - s.p.hp).toFixed(1)}，總額 ${d3}`);
  await reset(); await D(P, `duelTake({ t: 'dh', rn: DUEL.rn, x: 0, z: 0, h: [[9e6, 9e6, 0, 9999, 0, 1, 'd', 'open,open'], [9e6 + 1, 9e6 + 1, 0, NaN, 0, 1, 'd', 'sword,open'], [9e6 + 2, 9e6 + 2, 0, 1, 99, 1, 'd', 'sword,open'], 'x', null] }); duelTake({ t: 'dh', rn: DUEL.rn, h: 5 }); duelTake({ t: 'dh', rn: 999, x: 0, z: 0, h: [[9e6 + 3, 9e6 + 3, 0, 1, 0, 1, 'd', 'sword,open']] }); 0`); await sleep(400); s = await st(); ok('亂送的資料不扣血', s.p.hp === 100);
  // 範圍招、劍
  await reset(); await D(H, `__D.face(); __sim.castName(['sword', 'fist', 'open'], 0, 0); 0`); await sleep(3500); s = await st(); ok('範圍招（爆炎）打得到', s.p.hp < 95, `扣 ${(100 - s.p.hp).toFixed(1)}`);
  await reset(); await D(H, `(() => { const p = duelFoeP(); VR.px = p.x; VR.pz = p.z + 1.4; VR.yaw = 0; })()`); await sleep(700);
  await D(H, `DUEL.tipV = 0; DMG_SWORD = true; try { monSeg(monLocal(DUEL.foe), monLocal(DUEL.foe), 0.025, 30, -1, 0.03); monHurt(DUEL.foe, 1, -1, false); } finally { DMG_SWORD = false; } 0`); await sleep(500); s = await st(); ok('劍舉著不動不算', s.p.hp === 100, s.p.hp);
  const sw = await D(H, `(() => { const m = DUEL.foe, kd = monKd(), a = new V3((m.x - 0.05) * kd, m.y * kd, 0), b = new V3((m.x + 0.05) * kd, m.y * kd, 0); for (let i = 0; i < 6; i++) { DUEL.tipV = 3; DMG_SWORD = true; try { monSeg(a, b, 0.025, 30, -1, 0.03); } finally { DMG_SWORD = false; } } return [m.x, m.r]; })()`); await sleep(600); s = await st(); ok('劍砍到：一刀 6', near(100 - s.p.hp, 6), { 扣: +(100 - s.p.hp).toFixed(1), sw });
  await reset(); await D(H, `__D.face(); (() => { const o = __D.spot(), t = DUEL.foe.l3.clone(), d = t.clone().sub(o).normalize(); ench.code = 'sword,open'; const w0 = waveFwd; swingWave(0, o, new V3(1, 0, 0), d, 0.6 * vrConv); const w = waves[waves.length - 1]; w.vel = d.multiplyScalar(14 * vrConv); })(); 0`); await sleep(2200); s = await st(); const wd = await D(H, `duelInfo('wave:sword,open').dmg`); ok('附魔劍氣照手勢算', near(100 - s.p.hp, wd), `扣 ${(100 - s.p.hp).toFixed(1)}（表 ${wd}）`);
  // 雙手技：融合球（丟）、龍捲、下雪都帶兩手的代號、各自不超過總額
  for (const [n, a, b, run] of [['超大火球', 'sword,open', 'sword,open', `shots.push({ m: makeOrb(0, 33), el: 0, big: 3.2, pos: __D.spot(), dir: new V3(0, 0, -1), speed: 5, D: FB_D * 3, age: 0, life: 2, em: {} })`], ['融合球', 'sword,open', 'mr,open', `shots.push({ m: makeOrb(0, 33), el: 0, fuse: '0,1' in FUSE ? FUSE['0,1'].name : '', pos: __D.spot(), dir: new V3(0, 0, -1), speed: 5, D: FB_D * 2, age: 0, life: 2, em: {} })`], ['龍捲', 'sword,open', 'thumb,open', `freeEnt(Object.values(FUSE).find(f => f.kind === 'tornado'), DUEL.foe.l3.clone())`], ['下雪', 'mr,open', 'mr,open', `DUEL.snow = CAST_TAG; snowT = 8`]]) {
    await reset(); const c = await D(H, `(() => { __D.face(); C[0].sealTag = { code: '${a}' }; C[1].sealTag = { code: '${b}' }; const tg = duelDuoTag(); duelWith(tg, () => { ${run}; }); return [tg.code, duelInfo(tg.code).dmg]; })()`); await sleep(5500); s = await st(); ok('雙手技・' + n, near(100 - s.p.hp, c[1]) || (100 - s.p.hp > c[1] * 0.45 && 100 - s.p.hp <= c[1] + 0.1), `扣 ${(100 - s.p.hp).toFixed(1)}（總額 ${c[1]}）`); }
  // 場地：走不出去、走不進樹
  ok('走不出場地、走不進樹', await D(H, `(() => { VR.px = 40; VR.pz = 40; duelWalk(); const a = Math.hypot(VR.px - DUEL_A.x, VR.pz - DUEL_A.z) <= DUEL_A.R + 1e-6; const [x, z, r] = DUEL_OB[1]; VR.px = x + 0.1; VR.pz = z; duelWalk(); return a && Math.hypot(VR.px - x, VR.pz - z) >= r; })()`));
  // 勝負
  await reset(); await D(P, `DUEL.hp = 5; 0`); await sleep(500); await D(H, `__D.face(); __D.ball('sword,open', 0); 0`); await Promise.all([H, P].map(p => wait(p, `DUEL.ph === 'over'`, 15000))); await sleep(500);
  ok('勝負兩邊一致', (await H.evaluate(() => document.getElementById('monOverT').textContent)) === '你贏了' && (await P.evaluate(() => document.getElementById('monOverT').textContent)) === '你輸了'); await shot(H, 'win'); await shot(P, 'lose');
  await H.evaluate(() => document.getElementById('monAgain').click()); await sleep(1200); ok('只有一個人按：不開始', await D(H, `DUEL.ph === 'over' && $('monAgain').disabled`), await P.evaluate(() => document.getElementById('monAgain').textContent));
  await P.evaluate(() => document.getElementById('monAgain').click()); await Promise.all([H, P].map(p => wait(p, `DUEL.ph === 'fight'`, 20000))); s = await st(); ok('再來一場：血量、位置重置', s.h.rn === 2 && s.p.rn === 2 && s.h.hp === 100 && s.p.hp === 100 && Math.abs(Math.hypot(s.h.x - s.p.x, s.h.z - s.p.z) - 12) < 0.3 && await D(P, `$('monOver').hidden`), s);
  await Promise.all([H, P].map(p => D(p, `DUEL.hp = 0; 0`))); await Promise.all([H, P].map(p => wait(p, `DUEL.ph === 'over'`, 15000))); ok('同時倒地＝平手', (await st()).h.res === 'draw' && (await st()).p.res === 'draw');
  // 離線
  await P.evaluate(() => document.getElementById('monQuit').click()); await wait(H, `DUEL.ph === 'left'`, 20000); await sleep(400); await shot(H, 'left'); ok('對手離開：房主看到說明', (await H.evaluate(() => document.getElementById('monOverT').textContent)) === '對手離線了');
  ok('離開後狀態乾淨', await D(P, `!COOP.duel && !COOP.on && COOP.cls === 'villager' && !document.body.classList.contains('duel') && DUEL.foe === null && !MON.list.some(m => m.duel) && MON.maxHp === DUEL.saveMax && $('monAgain').textContent === '再戰一次'`));
  // 再加入 → 自動開新的一局；房主離開 → 玩家結束
  await join(P, '阿強'); await wait(P, 'COOP.duel && COOP.players.size === 2'); await enter(P); await Promise.all([H, P].map(p => wait(p, `DUEL.ph === 'fight'`, 60000))); ok('對手重新加入自動開新的一局', true);
  await H.evaluate(() => document.getElementById('endBtn').click()); await wait(P, '!COOP.on', 30000); ok('房主離開：玩家結束並看到原因', /房主離開/.test(await P.evaluate(() => document.getElementById('coopMsg').textContent)));
  // 單人森林
  await P.evaluate(() => { document.getElementById('coopBack').click(); }); for (let i = 0; i < 4; i++) {   // 假鏡頭偶爾開不起來（V0.3.59 也會）：印出原因再試
    await D(P, `startCamMode(true, true, true).then(() => 0); 0`); if (await wait(P, `mode === 'phone' && MON.vr && !WARM.on`, 40000).then(() => 1, () => 0)) break;
    console.log('（單人森林沒進成，再試：' + await P.evaluate(() => [...document.querySelectorAll('#toast,#msg,#err')].map(e => e.textContent).join('｜')) + '　' + JSON.stringify(await D(P, `[mode, MON.on, MON.vr, WARM.on, COOP.on, COOP.duel, camStarting]`)) + '）'); } await D(P, `MON.breakT = 0.1; 0`); await wait(P, 'MON.list.length > 0', 30000).catch(() => {});
  ok('之後單人森林正常出怪、傷害照舊', await D(P, `(() => { const m = MON.list[0]; if (!m || m.duel) return false; const a = m.hp; monHurt(m, 0.1, -1, true); return Math.abs(a - m.hp - 0.1) < 1e-6 && MON.maxHp === 10; })()`), await D(P, '[MON.list.length, MON.maxHp, MON.wave]'));
  ok('沒有錯誤', !errs.length, errs.slice(0, 4)); const bad = res.filter(r => !r[1]); console.log(`\n${res.length - bad.length}／${res.length} 過` + (bad.length ? '　沒過：' + bad.map(r => r[0]).join('、') : '')); await b.close(); srv.close(); process.exit(bad.length ? 1 : 0);
})().catch(e => { console.error('ERROR', e.message); process.exit(1); });
