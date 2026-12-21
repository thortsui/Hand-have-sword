// 殭屍模式（原型，2026-12-20）測試
//   A（?sim）：進入、殭屍生成並朝車移動、爆炸命中一群被炸飛＋計分、範圍招式／丟球也炸得飛、追上扣血、血沒了結束畫面、重來、
//             街道區段循環 60 秒不累積物件（物件數、幾何數不變）、離開還原森林、沒有頁面錯誤；截圖（一般、擠成一團、炸飛瞬間、結束畫面）
//   B（真的按按鈕、假鏡頭）：從「其他模式」選單按「殭屍模式」進得去；?perf=1 效能面板數字（殭屍模式 vs VR 森林，同一台機器比相對值）
// 用法：node tests/zombie-mode-test.js [low,high] [截圖資料夾（選填）] [skipB]
const path = require('path'), http = require('http'), fs = require('fs');
const pwPath = (() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const { chromium } = require(pwPath);
const root = path.join(__dirname, '..');
const LVS = (process.argv[2] || 'low,high').split(','), SHOT = process.argv[3] || '', SKIPB = process.argv[4] === 'skipB';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm', '.bin': 'application/octet-stream', '.svg': 'image/svg+xml', '.css': 'text/css' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const PHONE = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36' };

srv.listen(0, async () => {
  const port = srv.address().port, b = await chromium.launch({ args: ARGS });
  const rows = [];
  const ok = (lv, name, cond, extra) => { rows.push({ lv, name, ok: !!cond, extra }); console.log(cond ? '✓' : '✗', lv, name, extra !== undefined ? JSON.stringify(extra) : ''); };
  for (const lv of LVS) {
    const ctx = await b.newContext({ viewport: { width: 900, height: 506 }, serviceWorkers: 'block' });
    const pg = await ctx.newPage(), errs = []; pg.on('pageerror', e => errs.push(e.message.slice(0, 200)));
    await pg.goto(`http://127.0.0.1:${port}/index.html?sim&q=${lv}`, { waitUntil: 'load', timeout: 180000 });
    await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.dome && !!FOREST2'), null, { timeout: 300000, polling: 500 });
    const D = s => pg.evaluate(x => window.__sim.dbg(x), s);
    const tick = (n, dt = 1 / 30) => D(`(() => { for (let i = 0; i < ${n}; i++) { vrTick(${dt}); __sim.monTick(${dt}); } return __zb.st(); })()`);
    const shot = async name => { if (!SHOT) return; fs.mkdirSync(SHOT, { recursive: true }); await pg.addStyleTag({ content: '#title, #panel, #toast, #fpsHud { display: none !important; }' }); await pg.waitForTimeout(200); await pg.screenshot({ path: path.join(SHOT, `zb_${lv}_${name}.png`) }); };
    // A1 進入（跟按鈕同一條路：ZB.want＋monSetup(true)）
    const en = await D(`(async () => { await zbLoad(); __sim.phoneLike(true); ZB.want = true; try { __sim.vr(true); } finally { ZB.want = false; } vrTick(1e-4);
      return { on: ZB.on, root: ZB.W.root.visible, forest: VR.forest ? VR.forest.root.visible : null, eye: +VR.cam.position.y.toFixed(2), lim: VR.lim, hud: $('hudWave').parentNode.textContent, fog: VR.scene.fog === ZB.W.fog }; })()`);
    ok(lv, 'A1 進入：殭屍模式開、城市顯示、森林藏起來、站在後斗（眼睛 2.48 公尺）', en.on && en.root && en.forest === false && Math.abs(en.eye - 2.48) < 0.02 && en.lim === 0.6 && en.fog, en);
    // A2 生成＋朝車移動
    let s0 = await tick(90);
    const mv = await D(`(() => { const a = ZB.W._a, z0 = []; for (let i = 0; i < a.st.length; i++) if (a.st[i] === 1) z0.push([i, a.Z[i]]); for (let k = 0; k < 30; k++) { vrTick(1 / 30); __sim.monTick(1 / 30); } let n = 0, fw = 0; for (const [i, z] of z0) if (a.st[i] === 1) { n++; if (a.Z[i] > z + 0.5) fw++; } return { n, fw }; })()`);
    ok(lv, 'A2 殭屍會生成、1 秒內朝車子靠近（z 變大 > 0.5 公尺）', s0.alive > 3 && mv.n > 0 && mv.fw / mv.n > 0.9, { alive: s0.alive, ...mv });
    // A3 爆炸命中一群（直接 monBlast：前方 12 公尺、半徑 1 公尺）
    await D(`ZB.W.reset(); ZB.kills = 0; MON.hp = MON.maxHp; 0`);
    const b3 = await D(`(() => { ZB.W.crowd(40, 0, -12, 2.2); __sim.monTick(1 / 60); const k0 = ZB.kills, s0 = MON.score; monBlast(space.worldToLocal(new THREE.Vector3(0, 0.5, -12)), 1 * vrConv, 4, 0); return { k: ZB.kills - k0, fly: ZB.W.stats().fly, sc: (__sim.monTick(1 / 60), MON.score) - s0 }; })()`);
    ok(lv, 'A3 爆炸命中：一群（≥ 20 隻）被炸飛、算分', b3.k >= 20 && b3.fly >= 20 && b3.sc >= b3.k * 10, b3);
    const fl = await D(`(() => { const a = ZB.W._a; let maxY = 0; for (let k = 0; k < 15; k++) { vrTick(1 / 30); __sim.monTick(1 / 30); for (let i = 0; i < a.st.length; i++) if (a.st[i] === 2) maxY = Math.max(maxY, a.Y[i]); } return { maxY: +maxY.toFixed(2), st: __zb.st() }; })()`);
    ok(lv, 'A3b 被炸飛的真的飛起來（最高 > 1.5 公尺）', fl.maxY > 1.5, fl.maxY);
    await D(`(() => { const a = ZB.W._a; window.__zbFly = []; for (let i = 0; i < a.st.length; i++) if (a.st[i] === 2) __zbFly.push(i); return 0; })()`);
    const dn = await tick(120), dn2 = await D(`(() => { const a = ZB.W._a; return __zbFly.filter(i => a.st[i] === 2 && a.Y[i] > 0.01).length; })()`);   // 只看這次炸飛的那幾隻（之後追到車尾被甩下車的不算）
    ok(lv, 'A3c 4 秒後落地消失（這次炸飛的沒有卡在空中）', dn2 === 0, { stuck: dn2, fly: dn.fly, down: dn.down });
    // A4 範圍招式（爆裂 nova）：落點挑最近的殭屍、炸飛一群
    await D(`ZB.W.reset(); ZB.kills = 0; clearFire(); 0`);
    const a4 = await D(`(() => { ZB.W.crowd(30, 1, -10, 2); const nm = SKILLS.find(s => s.kind === 'nova' && s.el === 0).name, r = __sim.castName(nm, 0, 0); for (let i = 0; i < 20; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } return { nm, r, k: ZB.kills, log: fireLog.filter(x => /area3d/.test(x)).slice(-1) }; })()`);
    ok(lv, 'A4 範圍招式（' + a4.nm + '）炸飛一群（≥ 10）', a4.k >= 10, a4);
    // A5 丟球：從手的位置丟向一群
    await D(`ZB.W.reset(); ZB.kills = 0; clearFire(); 0`);
    const a5 = await D(`(() => { ZB.W.crowd(30, 0, -9, 1.8); const c = VR.cam, S = space.worldToLocal(new THREE.Vector3(c.position.x + 0.15, c.position.y - 0.35, c.position.z - 0.9)), T = space.worldToLocal(new THREE.Vector3(0, 1, -9)), d = T.sub(S).normalize(); __sim.shoot3(S.x, S.y, S.z, d.x, d.y, d.z, 0); let n = 0; for (; n < 150 && (shots.length || n < 5); n++) { vrTick(1 / 30); __sim.monTick(1 / 30); } for (let i = 0; i < 5; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } return { k: ZB.kills, frames: n, left: shots.length }; })()`);
    ok(lv, 'A5 丟火球打中一群：炸飛 ≥ 5', a5.k >= 5, a5);
    // 截圖：一般視角（自然跑 25 秒，數量變多）
    await D(`ZB.W.reset(); ZB.kills = 0; clearFire(); MON.hp = 1e6; 0`);
    const g = await tick(750);
    await D(`MON.hp = MON.maxHp; __sim.monTick(1e-4); vrTick(1e-4); $('monBanner').hidden = true; 0`); await shot('1_normal');
    ok(lv, '跑 25 秒：同時有上百隻（或到上限）', g.alive >= Math.min(100, g.cap * 0.6), { alive: g.alive, cap: g.cap, dist: g.dist });
    // 擠成一團
    await D(`ZB.W.reset(); ZB.W.crowd(${lv === 'low' ? 100 : 160}, 0, -11, 3.2); 0`); const cr = await tick(20);
    const sep = await D(`(() => { const a = ZB.W._a, P = []; for (let i = 0; i < a.st.length; i++) if (a.st[i] === 1) P.push([a.X[i], a.Z[i]]); let ov = 0; for (let i = 0; i < P.length; i++) for (let j = i + 1; j < P.length; j++) if (Math.hypot(P[i][0] - P[j][0], P[i][1] - P[j][1]) < 0.25) ov++; return { n: P.length, ov }; })()`);
    await D(`$('monBanner').hidden = true; 0`); await shot('2_crowd');
    ok(lv, '擠成一團：推擠後幾乎沒有重疊（中心距 < 0.25 公尺的對數 ≤ 5%）', sep.ov <= sep.n * 0.05, sep);
    // 炸飛瞬間
    await D(`(() => { const nm = SKILLS.find(s => s.kind === 'nova' && s.el === 0).name; __sim.castName(nm, 0, 0); return 0; })()`); await tick(14); await shot('3_blast');
    // A6 追上扣血
    await D(`ZB.W.reset(); MON.hp = MON.maxHp; MON.over = false; 0`);
    const a6 = await D(`(() => { ZB.W.crowd(4, 0, -2.2, 0.4); for (let i = 0; i < 40; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } return { hp: MON.hp, grabs: ZB.W.S.grabs }; })()`);
    ok(lv, 'A6 殭屍追上車尾：扣血', a6.hp < 10 && a6.grabs > 0, a6);
    // A7 血沒了：結束畫面
    const a7 = await D(`(() => { MON.hp = 1; ZB.W.crowd(3, 0, -1.8, 0.3); for (let i = 0; i < 40 && !MON.over; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } return { over: MON.over, vis: !$('monOver').hidden, t: $('monOverT').textContent, res: $('monRes').textContent }; })()`);
    await shot('4_over');
    ok(lv, 'A7 血沒了：結束畫面（標題、炸飛／公尺／分數／最高）', a7.over && a7.vis && a7.t === '被殭屍追上了' && /炸飛/.test(a7.res) && /公尺/.test(a7.res), a7);
    // A8 重來
    const a8 = await D(`(() => { $('monAgain').click(); const s = __zb.st(); return { over: MON.over, hp: MON.hp, kills: ZB.kills, alive: s.alive, vis: !$('monOver').hidden, on: ZB.on }; })()`);
    const a8b = await tick(60);
    ok(lv, 'A8 再戰一次：血滿、清空、重新出殭屍', !a8.over && a8.hp === 10 && a8.kills === 0 && a8.alive === 0 && !a8.vis && a8.on && a8b.alive > 0, { a8, alive2: a8b.alive });
    // A9 街道區段循環：90 秒（2026-12-21 車速 4.5 → 2.25：以前 60 秒開 270 公尺，現在 90 秒開約 200 公尺，仍 > 一圈 168 公尺）物件數、幾何數不變
    const m0 = await D(`(() => { MON.hp = 1e6; renderer.render(VR.scene, VR.cam); return { objs: ZB.W.stats().objs, kids: VR.scene.children.length, geo: renderer.info.memory.geometries }; })()`);
    const lp = await tick(2700);
    const m1 = await D(`(() => { renderer.render(VR.scene, VR.cam); const s = ZB.W.stats(); MON.hp = MON.maxHp; return { objs: s.objs, kids: VR.scene.children.length, geo: renderer.info.memory.geometries, segZ: s.segZ, dist: s.dist }; })()`);
    const zs = m1.segZ.slice().sort((a, b) => a - b), gaps = zs.slice(1).map((z, i) => +(z - zs[i]).toFixed(2));
    ok(lv, 'A9 街道循環 90 秒：場景物件數、幾何數不變；區段間距都是 24 公尺', m0.objs === m1.objs && m0.kids === m1.kids && m1.geo <= m0.geo + 2 && gaps.every(x => Math.abs(x - 24) < 0.01) && m1.dist > 168, { m0, m1: { objs: m1.objs, kids: m1.kids, geo: m1.geo, dist: m1.dist }, gaps });
    // 效能參考（軟體繪圖，只看相對值）：畫一格的時間、繪製次數、三角形數
    const pf = await D(`(() => { MON.hp = 1e6; const t0 = performance.now(); let calls = 0, tris = 0; for (let i = 0; i < 20; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); renderer.render(VR.scene, VR.cam); calls = renderer.info.render.calls; tris = renderer.info.render.triangles; } const ms = (performance.now() - t0) / 20; const t1 = performance.now(); for (let i = 0; i < 60; i++) ZB.W.tick(1 / 30, { px: 0 }); MON.hp = MON.maxHp; return { msFrame: +ms.toFixed(1), msZbTick: +((performance.now() - t1) / 60).toFixed(2), calls, tris, alive: __zb.st().alive }; })()`);
    ok(lv, '效能參考（殭屍模式一格）', true, pf);
    // A10 離開：還原森林
    const a10 = await D(`(() => { __sim.vr(false); return { on: ZB.on, forest: VR.forest ? VR.forest.root.visible : null, root: ZB.W.root.visible, lim: VR.lim, eyeUp: VR.eyeUp, hud: $('hudWave').parentNode.textContent }; })()`);
    ok(lv, 'A10 離開：森林還原、城市藏起來、視角高度還原', !a10.on && a10.forest === true && !a10.root && a10.lim === 85 && !a10.eyeUp && /波/.test(a10.hud), a10);
    // 森林照舊（回歸）：再進一般 VR 森林，殭屍模式不會出現
    const a11 = await D(`(() => { __sim.vr(true); vrTick(1e-4); const r = { on: ZB.on, forest: VR.forest ? VR.forest.root.visible : null, eye: +VR.cam.position.y.toFixed(2) }; __sim.vr(false); return r; })()`);
    ok(lv, 'A11 之後進一般森林：沒有殭屍、森林照舊', !a11.on && a11.forest === true && Math.abs(a11.eye - 1.58) < 0.02, a11);
    ok(lv, '頁面錯誤 0', errs.length === 0, errs.slice(0, 5));
    await ctx.close();
  }
  // B 真的按按鈕進去（假鏡頭）＋效能面板
  if (!SKIPB) for (const lv of LVS) {
    const perf = {};
    for (const which of ['zbBtn', 'vrBtn']) {
      const ctx = await b.newContext(PHONE), p = await ctx.newPage(), errs = []; p.on('pageerror', e => errs.push('pageerror: ' + e.message));
      await ctx.addInitScript(() => { if (!localStorage.getItem('runeSettings')) localStorage.setItem('runeSettings', JSON.stringify({ early: true })); });   // 2026-12-20 殭屍模式改成搶先體驗模式：要先在設定打開搶先體驗
      await p.goto(`http://127.0.0.1:${port}/index.html?perf=1&q=${lv}`, { waitUntil: 'load', timeout: 180000 });
      await p.waitForFunction(() => window.__runeOK && !document.getElementById('title').hidden, null, { timeout: 120000 });
      for (let t = 0; t < 40 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
      if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await p.evaluate(() => document.getElementById('qpSkip').click()); await p.waitForTimeout(300); }
      await p.waitForTimeout(1200);
      await p.evaluate(() => document.getElementById('tCoop').click()); await p.waitForTimeout(1200);
      if (which === 'zbBtn') await p.waitForFunction(() => window.__ea && window.__ea.st.zbBtn === 'ok', null, { timeout: 30000 }).catch(() => {});   // 搶先體驗：進選單才下載，好了才能按
      const seen = await p.evaluate(id => { const e = document.getElementById(id); return !!e && !e.closest('[hidden]'); }, which);
      await p.evaluate(id => document.getElementById(id).click(), which);   // V0.3.42 其他模式是滾輪選單，原本的按鈕藏在後面（display:none）→ 用程式按（跟滾輪的「開始」同一條路）
      let entered = true; try { await p.waitForFunction(() => document.getElementById('panel').hidden && !document.getElementById('phoneCtl').hidden, null, { timeout: 180000 }); } catch (e) { entered = false; }
      try { await p.waitForFunction(() => { const w = document.getElementById('warmBox'); return !w || w.hidden; }, null, { timeout: 300000 }); } catch (e) {}
      await p.waitForTimeout(9000);
      const st = await p.evaluate(() => (window.__zb ? window.__zb.st() : null));
      const box = await p.evaluate(() => { const e = document.getElementById('perfBox'); return e ? e.textContent : ''; });
      perf[which] = box.split('\n').slice(1, 5).join(' / ');
      if (which === 'zbBtn') { ok(lv, 'B 從選單按「殭屍模式」進得去（假鏡頭）', seen && entered && st && st.on && st.alive > 0, { seen, entered, on: st && st.on, alive: st && st.alive, msg: await p.evaluate(() => document.getElementById('msg').textContent) });
        if (SHOT) await p.screenshot({ path: path.join(SHOT, `zb_${lv}_phone_real.png`) }); }
      ok(lv, `B ${which} 沒有頁面錯誤`, errs.length === 0, errs.slice(0, 3));
      await ctx.close();
    }
    ok(lv, 'B 效能面板（軟體繪圖，相對值）', true, perf);
  }
  await b.close(); srv.close();
  const bad = rows.filter(r => !r.ok); console.log(`\n合計 ${rows.length} 項：通過 ${rows.length - bad.length}、未過 ${bad.length}`);
  process.exit(bad.length ? 1 : 0);
});
