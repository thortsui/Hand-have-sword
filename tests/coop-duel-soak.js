// 對戰壓力測試（2026-12-28）：兩個分頁每 1.5 秒各放一招，每分鐘印模型、貼圖、記憶體數量，查分頁當掉與累積。鏡頭用畫布影像代替（假鏡頭會消失）。
//   用法：node tests/coop-duel-soak.js；MIN＝分鐘數（預設 10）；Q＝low／high（預設 high）。當掉時印 CRASH、結束碼 9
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
(async () => { const T0 = Date.now();
  await new Promise(f => srv.listen(0, f)); const base = `http://127.0.0.1:${srv.address().port}/index.html`, W = +(process.env.W || 900), Hh = +(process.env.H || 600);
  const b = await pw.chromium.launch({ args: ['--enable-precise-memory-info', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows'] });
  const ctx = await b.newContext({ viewport: { width: W, height: Hh }, permissions: ['camera'], serviceWorkers: 'block' }), errs = [];
  const open = async (n, x = '') => { const p = await ctx.newPage(); await p.addInitScript(() => { navigator.mediaDevices.getUserMedia = async () => { const c = document.createElement('canvas'); c.width = 640; c.height = 480; const g = c.getContext('2d'); let i = 0; setInterval(() => { g.fillStyle = `hsl(${i++ % 360},40%,40%)`; g.fillRect(0, 0, 640, 480); }, 33); return c.captureStream(30); }; }); p.on('pageerror', e => errs.push(n + '：' + e.message.slice(0, 200))); p.on('console', m => { if (m.type() === 'warning' && /出錯|coop msg/.test(m.text())) errs.push(n + '：' + m.text().slice(0, 200)); }); p.on('crash', () => { console.log('CRASH', n, new Date().toISOString()); process.exitCode = 9; setTimeout(() => process.exit(9), 1500); }); await p.goto(`${base}?sim&q=${process.env.Q || 'high'}&fq=${process.env.Q || 'high'}${process.env.NET === 'relay' ? '&net=relay' : ''}${x}`); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 90000 }); return p; };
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
  const MIN = +(process.env.MIN || 10), stat = async p => D(p, `({ geo: renderer.info.memory.geometries, tex: renderer.info.memory.textures, prog: renderer.info.programs.length, heap: performance.memory ? Math.round(performance.memory.usedJSHeapSize/1048576) : 0, ents: ents.length, shots: shots.length, lfx: lfx.length, ph: DUEL.ph, lost: renderer.getContext().isContextLost() })`);
  const N = await D(H, 'SKILLS.length'); let n = 0, last = 0; const t1 = Date.now();
  while (Date.now() - t1 < MIN * 60000) {
    for (const p of [H, P]) { const k = (n * 37 + (p === P ? 911 : 0)) % N; await D(p, `DUEL.hp = 100; __D.face(); __sim.castName(SKILLS[${k}].seq0, 0, 0); 0`); }
    n++; await sleep(1500);
    if (Date.now() - last > 60000) { last = Date.now(); console.log(((last - t1) / 60000).toFixed(1) + '分', n * 2 + '招', 'H', JSON.stringify(await stat(H)), 'P', JSON.stringify(await stat(P)), '錯誤', errs.length); }
  }
  await sleep(15000); console.log('停手15秒後', JSON.stringify(await stat(H)), JSON.stringify(await stat(P))); console.log('錯誤', errs.length, errs.slice(0, 5)); await b.close(); srv.close(); process.exit(0);
})().catch(e => { console.error('ERROR', e.message); process.exit(1); });
