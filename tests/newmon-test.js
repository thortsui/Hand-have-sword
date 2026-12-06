// V0.1.25 新怪物行為測試（森林）：火焰蜥蜴吐火球、殭屍鼴鼠鑽地再冒出、暗影騎士舉盾格擋、鏡面魔像同元素無效、治療精靈補血、冰晶刺蝟不怕冰／被打射冰刺、寶箱怪掉強化、烏鴉 5 隻一群
// 用法：node tests/newmon-test.js <port> [截圖資料夾]
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8972), SHOT = process.argv[3] || '';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 600 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/index.html?sim`, { timeout: 120000 }); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 });
  const res = await pg.evaluate(async () => {
    const S = window.__sim; document.getElementById('panel').hidden = true; S.phoneLike(true); S.vr(true); S.vrView(0, 0, 0, -0.1);
    for (let i = 0; i < 40 && !S.dbg('!!MON2'); i++) await new Promise(r => setTimeout(r, 250));
    const run = (code) => S.dbg(code);
    run('MON.queue = []; MON.breakT = 1e9; MON.list.length = 0; MON.hp = MON.maxHp = 10;');
    const spawn = (t, x, z) => run(`(() => { MON.packing = true; const m = monSpawn('${t}'); MON.packing = false; m.w.x = ${x}; m.w.z = ${z}; return MON.list.length; })()`);
    const tick = (n) => { for (let i = 0; i < n; i++) { S.monTick(1 / 30); run('vrTick(1/30)'); } };
    const out = { mon2: run('!!MON2'), mon1: run('!!MON1') };
    // 火焰蜥蜴：放在 15 公尺，3～4 秒內吐火球打到玩家
    run('MON.list.length = 0;'); spawn('lizard', 0, -15); const hp0 = run('MON.hp'); tick(150); out.lizard = { fired: run('MONP.length') > 0 || run('MON.hp') < hp0, hpBefore: hp0, hpAfter: +run('MON.hp').toFixed(2), stopped: run('MON.list[0] && MON.list[0].stopT') };
    // 鼴鼠：在 30 公尺出發時在地下，走到 10 公尺內冒出
    run('MON.list.length = 0; MON.hp = 10;'); spawn('mole', 0, -30); const u0 = run('MON.list[0].under'); run(`monHurt(MON.list[0], 1, 0, true)`); const hpUnder = run('+MON.list[0].hp.toFixed(2)'); tick(300); out.mole = { underAtStart: u0, hpAfterHitWhileUnder: hpUnder, emerged: run('MON.list[0] ? !MON.list[0].under : "gone"'), dist: run('MON.list[0] ? +Math.hypot(MON.list[0].w.x - VR.px, MON.list[0].w.z - VR.pz).toFixed(1) : -1') };
    // 騎士：舉盾時傷害 0.15 倍
    run('MON.list.length = 0;'); spawn('knight', 0, -20); run('MON.list[0].spc = 1;'); const k0 = run('MON.list[0].hp'); run('monHurt(MON.list[0], 2, -1, true)'); const k1 = run('MON.list[0].hp'); run('MON.list[0].spc = 0;'); run('monHurt(MON.list[0], 2, -1, true)'); const k2 = run('MON.list[0].hp');
    out.knight = { shieldDmg: +(k0 - k1).toFixed(2), normalDmg: +(k1 - k2).toFixed(2) };
    // 鏡面魔像：第二次同元素無效、換元素有效
    run('MON.list.length = 0;'); spawn('mirror', 0, -20); const m0 = run('MON.list[0].hp'); run('monHurt(MON.list[0], 1, 0, true)'); const m1 = run('MON.list[0].hp'); run('monHurt(MON.list[0], 1, 0, true)'); const m2 = run('MON.list[0].hp'); run('monHurt(MON.list[0], 1, 1, true)'); const m3 = run('MON.list[0].hp');
    out.mirror = { first: +(m0 - m1).toFixed(2), sameAgain: +(m1 - m2).toFixed(2), other: +(m2 - m3).toFixed(2) };
    // 刺蝟：冰無效、被打射冰刺（3 公尺內玩家扣血）
    run('MON.list.length = 0; MON.hp = 10;'); spawn('icehog', 0, -2.8);   // V0.1.27：近戰距離 2.2 m、冰刺射程 3 m → 放在中間只測冰刺反擊
    const i0 = run('MON.list[0].hp'); run('monHurt(MON.list[0], 1, 1, true)'); const i1 = run('MON.list[0].hp'); run('monHurt(MON.list[0], 0.3, 0, true)'); tick(20);   // V0.1.27：冰刺先預兆 0.5 秒才射
    out.icehog = { iceDmg: +(i0 - i1).toFixed(2), playerHp: +run('MON.hp').toFixed(2) };
    // 精靈：受傷的史萊姆在旁邊，3 秒內補血
    run('MON.list.length = 0;'); spawn('slime', 0, -20); spawn('fairy', 1, -21); run('MON.list[0].hp = MON.list[0].maxHp * 0.3; MON.list[0].sp = 0;'); const f0 = run('MON.list[0].hp'); tick(110); out.fairy = { before: +f0.toFixed(2), after: +run('MON.list[0].hp').toFixed(2) };
    // 寶箱怪：被打倒 → 強化
    run('MON.list.length = 0; BUFF.el = -1;'); spawn('mimic', 3, -15); run('monHurt(MON.list[0], 99, -1, true)'); out.mimic = { buff: run('BUFF.el') };
    if (out.mimic.buff >= 0) { run('MON.list.length = 0;'); spawn('slime', 0, -20); const b0 = run('MON.list[0].hp'); run(`monHurt(MON.list[0], 1, ${out.mimic.buff}, true)`); out.mimic.buffDmg = +(b0 - run('MON.list[0] ? MON.list[0].hp : 0')).toFixed(2); }
    // 烏鴉 5 隻一群
    run('MON.list.length = 0;'); run(`monSpawn('crow')`); out.crow = { n: run('MON.list.length'), hpEach: +run('MON.list[0].hp').toFixed(3) };
    // 生怪組合：第 4 波有新怪物
    run('MON.list.length = 0; MON.wave = 3;'); run('monWaveStart()'); out.wave4 = run('MON.queue.slice()');
    // V0.1.28 骷髏士兵：一群 3～4 隻、每隻血＝史萊姆 0.6 倍、速度＝史萊姆 1.4 倍（不分攤）
    run('MON.list.forEach(monFree); MON.list.length = 0; MON.wave = 1;'); run(`monSpawn('skeleton')`);
    out.skeleton = { n: run('MON.list.length'), types: run('[...new Set(MON.list.map(m => m.type))]'), hpEach: +run('MON.list[0].maxHp').toFixed(2), hpVsSlime: +(run('MON.list[0].maxHp / MT.slime.hp')).toFixed(2), spVsSlime: +(run('MON.list[0].T.sp / MT.slime.sp')).toFixed(2) };
    run('MON.list.forEach(monFree); MON.list.length = 0;'); spawn('skeleton', 0, -20); const sz0 = run('MON.list[0].w.z'); tick(30); out.skeleton.moved1s = +(run('MON.list[0].w.z') - sz0).toFixed(2);
    // V0.1.28 中式殭屍：一跳一跳、打 3 下符掉→暴走、火 ×2、第 6 波起才出現
    run('MON.list.forEach(monFree); MON.list.length = 0;'); spawn('jiangshi', 0, -20); const z0 = run('MON.list[0].w.z'); let maxJy = 0, airF = 0;
    for (let i = 0; i < 60; i++) { tick(1); const jy = run('MON.list[0].jy || 0'); maxJy = Math.max(maxJy, jy); if (jy > 0.01) airF++; }
    out.jiangshi = { moved2s: +(run('MON.list[0].w.z') - z0).toFixed(2), maxHopH: +maxJy.toFixed(2), airFrac: +(airF / 60).toFixed(2), hpVsSlime: +(run('MON.list[0].maxHp / MT.slime.hp')).toFixed(2), fuAtStart: run('MON.list[0].fu') };
    run('monHurt(MON.list[0], 0.01, -1, true); monHurt(MON.list[0], 0.01, -1, true);'); out.jiangshi.rageAfter2 = run('!!MON.list[0].rage');
    run('monHurt(MON.list[0], 0.01, -1, true);'); out.jiangshi.rageAfter3 = run('!!MON.list[0].rage'); out.jiangshi.fuAfter3 = run('MON.list[0].fu');
    run('MON.list.forEach(monFree); MON.list.length = 0;'); spawn('jiangshi', 0, -20); const h0 = run('MON.list[0].hp'); run('monHurt(MON.list[0], 1, -1, true)'); const h1 = run('MON.list[0].hp'); run('MON.list[0].st = null; MON.list[0].rcd = 9; monHurt(MON.list[0], 1, 0, true)'); const h2 = run('MON.list[0].hp');
    out.jiangshi.dmgPlain = +(h0 - h1).toFixed(2); out.jiangshi.dmgFire = +(h1 - h2).toFixed(2);
    const waveHas = w => { let n = 0; for (let k = 0; k < 30; k++) { run(`MON.list.length = 0; MON.wave = ${w - 1}; monWaveStart();`); if (run(`MON.queue.some(t => t === 'skeleton' || t === 'jiangshi')`)) n++; } return n; };
    out.newTypesWave = { w5: waveHas(5), w6: waveHas(6), w9: waveHas(9) };   // 30 次裡有幾次出現
    run('MON.queue = []; MON.breakT = 1e9;');
    return out;
  });
  if (SHOT) { await pg.evaluate(() => { const S = window.__sim; S.dbg(`MON.list.length = 0; MON.queue = []; MON.packing = true; const T = ${JSON.stringify(['icehog', 'crow', 'knight', 'fairy', 'lizard', 'mole', 'mirror', 'mimic'])}; T.forEach((t, k) => { const m = monSpawn(t); m.w.x = VR.px - 10.5 + k * 3; m.w.z = VR.pz - 11; m.sp = 0; m.under = false; }); MON.packing = false;`); for (let i = 0; i < 6; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); } }); await pg.waitForTimeout(300); await pg.screenshot({ timeout: 240000, path: path.join(SHOT, 'newmon.png') }); }
  res.errors = errs.slice(0, 5); console.log(JSON.stringify(res, null, 1)); await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
