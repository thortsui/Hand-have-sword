// Boss 模式「魔紋石巨人」測試（2026-12-20）
//   A（?sim）：進場（森林藏起來、站上石平台、載到這個畫質的模型檔）、法陣亮起、正確屬性破陣扣血（丟出去的球）、錯誤屬性「無效」、
//             拿著球／結印（BOSS.rel＝0）碰法陣不扣血、捏爆（手邊爆炸、畫面重疊）破陣、全破跪下 → 下一輪、
//             三種反應（掛屬性後被別屬性打、打掉來球、雙球合擊相撞＋打掉一顆破解）、失敗、再戰一次、勝利、離開還原森林、沒有頁面錯誤；截圖
//   B（真的按按鈕、假鏡頭）：從「其他模式」按「Boss 戰」進得去、按「結束」回開場
// 用法：node tests/boss-test.js [full 等級：low,high] [只測載入的等級：mid,ultra] [截圖資料夾（選填）] [skipB]
const path = require('path'), http = require('http'), fs = require('fs');
const pwPath = (() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const { chromium } = require(pwPath);
const root = path.join(__dirname, '..');
const FULL = (process.argv[2] || 'low,high').split(',').filter(Boolean), LOADONLY = (process.argv[3] || 'mid,ultra').split(',').filter(Boolean), SHOT = process.argv[4] || '', SKIPB = process.argv[5] === 'skipB';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm', '.bin': 'application/octet-stream', '.svg': 'image/svg+xml', '.css': 'text/css', '.m4a': 'audio/mp4', '.mp3': 'audio/mpeg' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const PHONE = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36' };
const MAN = JSON.parse(fs.readFileSync(path.join(root, 'assets/models/lods.json'), 'utf8')).models.rune_golem;
const LVK = { low: 'l', mid: 'm', high: 'h', ultra: 'u' };

srv.listen(0, async () => {
  const port = srv.address().port, b = await chromium.launch({ args: ARGS });
  const rows = [];
  const ok = (lv, name, cond, extra) => { rows.push({ lv, name, ok: !!cond, extra }); console.log(cond ? '✓' : '✗', lv, name, extra !== undefined ? JSON.stringify(extra) : ''); };
  for (const lv of (process.env.ONLYB ? [] : [...FULL, ...LOADONLY])) {
    const full = FULL.includes(lv);
    const ctx = await b.newContext({ viewport: { width: 900, height: 506 }, serviceWorkers: 'block' });
    const pg = await ctx.newPage(), errs = []; pg.on('pageerror', e => errs.push(e.message.slice(0, 200)));
    await pg.goto(`http://127.0.0.1:${port}/index.html?sim&q=${lv}`, { waitUntil: 'load', timeout: 180000 });
    await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.dome && !!FOREST2'), null, { timeout: 300000, polling: 500 });
    const D = s => pg.evaluate(x => window.__sim.dbg(x), s);
    const tick = (n, dt = 1 / 30) => D(`(() => { for (let i = 0; i < ${n}; i++) { vrTick(${dt}); __sim.monTick(${dt}); } return __boss.st(); })()`);
    const shot = async name => { if (!SHOT) return; fs.mkdirSync(SHOT, { recursive: true }); await pg.addStyleTag({ content: '#title, #panel, #toast, #fpsHud { display: none !important; }' }); await D(`(() => { renderer.autoClear = false; renderer.clear(); renderer.render(VR.scene, VR.cam); renderer.render(scene, VR.cam); return 0; })()`); await pg.waitForTimeout(150); await pg.screenshot({ path: path.join(SHOT, `boss_${lv}_${name}.png`) }); };
    // 丟球：從手的位置（眼睛右下前方）朝世界座標 T 丟（森林的立體飛行球，跟玩家丟出去一樣走 shots → monTouch → boom → monBlast）
    const throwAt = (T, el, maxF = 150) => D(`(() => { const c = VR.cam.getWorldPosition(new THREE.Vector3()), T = new THREE.Vector3(${T}), S0 = new THREE.Vector3(c.x + 0.15, c.y - 0.35, c.z - 0.9), S = space.worldToLocal(S0.clone()), dW = T.clone().sub(S0); dW.y += dW.length() * 0.06; const tL = space.worldToLocal(S0.clone().add(dW)); const d = tL.sub(S).normalize();
      __sim.shoot3(S.x, S.y, S.z, d.x, d.y, d.z, ${el}); const f = shots[shots.length - 1]; let n = 0, minO = 1e9, last = null; for (; n < ${maxF} && (shots.length || n < 3); n++) { vrTick(1 / 30); __sim.monTick(1 / 30);
        if (f.wP && shots.includes(f)) { last = f.wP.toArray().map(v => +v.toFixed(2)); for (const o of BOSS.W.dbg.orbs()) if (!o.held) minO = Math.min(minO, f.wP.distanceTo(new THREE.Vector3(...o.P))); } }
      return Object.assign(__boss.st(), { frames: n, left: shots.length, end: last, minO: +minO.toFixed(2), age: +f.age.toFixed(2) }); })()`);
    // A1 進場（跟按鈕同一條路：BOSS.want＋monSetup(true)）
    const en = await D(`(async () => { await bossLoad(); __sim.phoneLike(true); BOSS.want = true; try { __sim.vr(true); } finally { BOSS.want = false; } vrTick(1e-4);
      return { on: BOSS.on, root: BOSS.W.root.visible, forest: VR.forest ? VR.forest.root.visible : null, eye: +VR.cam.position.y.toFixed(2), lim: VR.lim, fog: VR.scene.fog === BOSS.W.fog, lv: BOSS.data.lv, bytes: BOSS.data.bytes, hud: $('hudWave').parentNode.textContent, music: bgmWant() }; })()`);
    ok(lv, `A1 進場：Boss 場地顯示、森林藏起來、站上石平台、載到 ${MAN[LVK[lv]][0]}（${MAN[LVK[lv]][1]} 位元組）`, en.on && en.root && en.forest === false && en.eye > 2.4 && en.fog && en.lv === lv && en.bytes === MAN[LVK[lv]][1] && /輪/.test(en.hud), en);
    if (!full) { ok(lv, '頁面錯誤 0', errs.length === 0, errs.slice(0, 5)); await ctx.close(); continue; }
    ok(lv, 'A1b 戰鬥曲（Boss 模式一直是 battle）', en.music === 'battle' || en.music === '', en.music);
    // A2 法陣亮起（開場 1.6 秒後第一輪）
    let s = await tick(60);
    ok(lv, 'A2 法陣亮起：第 1 輪、1～6 個、五元素之一', s.round === 1 && s.lit.length >= 1 && s.lit.length <= 6 && s.lit.every(c => c.el >= 0 && c.el <= 4) && s.phase === 'fight', s.lit);
    await D(`$('monBanner').hidden = true; 0`); await shot('1_far');
    // 法陣亮起特寫截圖用：亮 4 個不同顏色
    await D(`(() => { const W = BOSS.W; W.dbg.light([[0, 0], [1, 1], [2, 2], [5, 3]]); return 0; })()`); s = await tick(15); await shot('2_circles');
    // A3 正確屬性（丟出去的火球打左手的火法陣）→ 破陣扣血；只亮這一個 → 全破 → 跪下
    await D(`(() => { BOSS.W.reset(); MON.hp = MON.maxHp; BOSS.W.dbg.light([[2, 0]]); BOSS.W.dbg.hold(); return 0; })()`);
    const c2 = await D(`BOSS.W.dbg.circle(2)`);
    s = await throwAt(c2.P.join(','), 0);
    ok(lv, 'A3 丟出去的火球打中火法陣：破陣、扣血（7＋跪下 3）', s.broken === 1 && s.hp === 90 && s.labels.includes('破陣'), { broken: s.broken, hp: s.hp, frames: s.frames, labels: s.labels });
    ok(lv, 'A4 全破 → 硬直跪下', s.phase === 'kneel' && s.kneels === 1, { phase: s.phase, kneels: s.kneels });
    s = await tick(8); await D(`$('monBanner').hidden = true; 0`); await shot('4_kneel');
    const r0 = s.round; s = await tick(120);
    ok(lv, 'A4b 跪下 3.6 秒後進下一輪（輪數 +1、法陣重新亮）', s.round === r0 + 1 && s.phase === 'fight' && s.lit.length >= 1, { r0, round: s.round, phase: s.phase, lit: s.lit.length });
    // A5 錯誤屬性：冰法陣被火球打 →「無效」、不扣血
    await D(`(() => { BOSS.W.dbg.light([[0, 1]]); BOSS.W.dbg.hold(); return 0; })()`);
    const hp5 = (await D(`__boss.st()`)).hp, c0 = await D(`BOSS.W.dbg.circle(0)`);
    s = await throwAt(c0.P.join(','), 0);
    ok(lv, 'A5 錯誤屬性（火打冰法陣）：顯示「無效」、不扣血、法陣還亮著', s.wrong >= 1 && s.hp === hp5 && s.lit.length === 1 && s.labels.includes('無效'), { wrong: s.wrong, hp: s.hp, hp5, lit: s.lit, labels: s.labels });
    // A6 拿著球／結印不算：BOSS.rel＝0 的爆炸（例：手上拿著的球、結印的粒子）直接打在法陣上也不扣血；拿著球 2 秒也不扣
    const a6 = await D(`(() => { const W = BOSS.W; W.dbg.light([[0, 0]]); W.dbg.hold(); const P = W.dbg.circle(0).P, L = space.worldToLocal(new THREE.Vector3(...P)), h0 = W.S.hp;
      BOSS.rel = 0; monBlast(L, 3 * vrConv, 4, 0); const h1 = W.S.hp; __sim.heldOrb(0, 0, 0); for (let i = 0; i < 60; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } const held = __sim.fire().st; return { h0, h1, h2: W.S.hp, lit: W.stats().lit.length, held }; })()`);
    ok(lv, 'A6 拿著球碰法陣不扣血（rel＝0 的爆炸、拿著火球 2 秒）', a6.h0 === a6.h1 && a6.h1 === a6.h2 && a6.lit === 1, a6);
    // A6b 捏爆：球在手邊炸開（還沒飛出去）、畫面上跟法陣重疊 → 算（BOSS.rel＝1，跟握拳引爆同一條路）
    const a6b = await D(`(() => { const W = BOSS.W, P = new THREE.Vector3(...W.dbg.circle(0).P), c = VR.cam.getWorldPosition(new THREE.Vector3()), H = c.clone().add(P.clone().sub(c).normalize().multiplyScalar(0.8)), L = space.worldToLocal(H), h0 = W.S.hp;
      BOSS.rel = 1; try { boom(L, 1, 0); } finally { BOSS.rel = 0; } return { deep: vrDeep(L), h0, h1: W.S.hp, broken: W.S.broken }; })()`);
    ok(lv, 'A6b 捏爆（手邊爆炸、畫面重疊法陣）→ 破陣', !a6b.deep && a6b.h1 < a6b.h0, a6b);
    await D(`clearFire(); 0`); s = await tick(130);
    // A7 反應 (1)：被火球打中 → 掛火；再被冰球打中 → 起反應（融化，多扣）
    await D(`(() => { MON.hp = MON.maxHp; BOSS.W.dbg.light([[3, 4]]); BOSS.W.dbg.aura(-1); BOSS.W.dbg.throwOrb(0, 'R'); return 0; })()`);
    s = await tick(150);
    const hpA = (await D(`MON.hp`));
    ok(lv, 'A7 巨人的火球打到玩家：扣 1、玩家身上掛火', s.hitsTaken >= 1 && s.aura === 0 && hpA === 9, { hits: s.hitsTaken, aura: s.aura, hp: hpA, thrown: s.thrown });
    await D(`(() => { BOSS.W.dbg.throwOrb(1, 'L'); return 0; })()`); s = await tick(150);
    const hpB = await D(`MON.hp`);
    ok(lv, 'A7b 再被冰球打中：起反應「融化」、多扣（共扣 2）', s.rx.aura === 1 && hpB === 7 && s.labels.includes('融化') && s.aura === -1, { rx: s.rx, hp: hpB, labels: s.labels });
    // A8 反應 (2)：打掉來球（雷球，用火球打）→ 超載
    await D(`(() => { MON.hp = MON.maxHp; BOSS.W.dbg.throwOrb(2, 'R'); for (let i = 0; i < 46; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } return 0; })()`);
    const ob = await D(`BOSS.W.dbg.orbs()`);
    s = ob.length ? await throwAt(ob[0].P.join(','), 0, 60) : await D(`__boss.st()`);
    await tick(5);
    const hpC = await D(`MON.hp`);
    ok(lv, 'A8 打掉來球（火打雷球）：空中起反應「超載」、玩家不扣血', s.rx.intercept >= 1 && hpC === 10 && s.labels.includes('超載'), { rx: s.rx, hp: hpC, orb: ob, labels: s.labels, frames: s.frames, end: s.end, minO: s.minO, age: s.age });
    // A9 反應 (3)：雙球合擊——預兆（連線、地面圈）→ 相撞 → 合擊（扣 3）
    await D(`(() => { MON.hp = MON.maxHp; BOSS.W.dbg.combo(1, 2); return 0; })()`);
    s = await tick(52);
    const pre = await D(`(() => { const W = BOSS.W; let tv = false, rg = false; W.root.traverse(o => { if (o.isLine && o.visible) tv = true; if (o.isMesh && o.rotation.x < -1.5 && o.visible && o.geometry.type === 'RingGeometry') rg = true; }); return { tv, rg, comboOn: W.S.comboOn }; })()`);
    ok(lv, 'A9 雙球大招預兆：連線＋玩家腳下地面圈', pre.comboOn && pre.tv && pre.rg, pre);
    await D(`$('monBanner').hidden = true; 0`); s = await tick(25); await shot('5_combo');
    s = await tick(120); const hpD = await D(`MON.hp`);
    ok(lv, 'A9b 兩球相撞：反應大招（碎冰・合擊）、扣 3', s.rx.combo === 1 && hpD === 7 && s.labels.some(t => /合擊/.test(t)), { rx: s.rx, hp: hpD, labels: s.labels });
    // A9c 打掉其中一顆 → 破解（不扣血）
    await D(`(() => { MON.hp = MON.maxHp; BOSS.W.dbg.combo(0, 3); for (let i = 0; i < 60; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } return 0; })()`);
    const ob2 = await D(`BOSS.W.dbg.orbs()`);
    s = ob2.length ? await throwAt(ob2[0].P.join(','), 1, 60) : await D(`__boss.st()`);
    s = await tick(130); const hpE = await D(`MON.hp`);
    ok(lv, 'A9c 打掉其中一顆：破解、不扣血', s.rx.comboBreak >= 1 && hpE === 10 && s.labels.includes('破解') && !s.comboOn, { rx: s.rx, hp: hpE, labels: s.labels, orbs: ob2 });
    // 破陣瞬間截圖
    await D(`(() => { clearFire(); BOSS.W.dbg.light([[0, 4], [3, 2]]); BOSS.W.dbg.hold(); return 0; })()`);
    const c0b = await D(`BOSS.W.dbg.circle(0)`); await throwAt(c0b.P.join(','), 4); await tick(2); await D(`$('monBanner').hidden = true; 0`); await shot('3_break');
    // A10 失敗：血剩 1、被球打中 → 你倒下了
    await D(`(() => { MON.hp = 1; BOSS.W.dbg.throwOrb(3, 'L'); return 0; })()`); s = await tick(150);
    const a10 = await D(`({ over: MON.over, vis: !$('monOver').hidden, t: $('monOverT').textContent, lost: $('monOver').classList.contains('lost'), res: $('monRes').textContent })`);
    ok(lv, 'A10 失敗：結算「你倒下了」（輪／破陣／反應／用時）', a10.over && a10.vis && a10.t === '你倒下了' && a10.lost && /破陣/.test(a10.res), a10);
    // A11 再戰一次
    const a11 = await D(`(() => { $('monAgain').click(); const s = __boss.st(); return { over: MON.over, hp: MON.hp, bhp: s.hp, round: s.round, vis: !$('monOver').hidden, on: BOSS.on }; })()`);
    ok(lv, 'A11 再戰一次：玩家血滿、巨人血滿、從第 0 輪開始', !a11.over && a11.hp === 10 && a11.bhp === 100 && a11.round === 0 && !a11.vis && a11.on, a11);
    // A12 勝利：巨人剩 7 血、破最後一個法陣 → 倒下 → 結算
    await tick(60);
    await D(`(() => { BOSS.W.dbg.light([[1, 2]]); BOSS.W.dbg.hold(); BOSS.W.dbg.setHp(7); return 0; })()`);
    const c1 = await D(`BOSS.W.dbg.circle(1)`); s = await throwAt(c1.P.join(','), 2);
    s = await tick(130);
    const a12 = await D(`({ over: MON.over, vis: !$('monOver').hidden, t: $('monOverT').textContent, lost: $('monOver').classList.contains('lost'), res: $('monRes').textContent })`);
    ok(lv, 'A12 勝利：巨人倒下、結算「魔紋石巨人倒下了」', s.won && s.phase === 'dead' && a12.over && a12.vis && a12.t === '魔紋石巨人倒下了' && !a12.lost, { phase: s.phase, won: s.won, ...a12 });
    // 效能參考（軟體繪圖，只看相對值）
    await D(`$('monAgain').click(); 0`); await tick(60);
    const pf = await D(`(() => { MON.hp = 1e6; const t0 = performance.now(); let calls = 0, tris = 0; for (let i = 0; i < 20; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); renderer.info.reset(); renderer.autoClear = false; renderer.clear(); renderer.render(VR.scene, VR.cam); calls = renderer.info.render.calls; tris = renderer.info.render.triangles; } MON.hp = MON.maxHp; return { msFrame: +((performance.now() - t0) / 20).toFixed(1), calls, tris }; })()`);
    ok(lv, '效能參考（Boss 場景一格）', true, pf);
    // A13 離開：森林還原
    const a13 = await D(`(() => { __sim.vr(false); return { on: BOSS.on, forest: VR.forest ? VR.forest.root.visible : null, root: BOSS.W.root.visible, eyeUp: VR.eyeUp, hud: $('hudWave').parentNode.textContent }; })()`);
    ok(lv, 'A13 離開：森林還原、Boss 場地藏起來、視角高度還原', !a13.on && a13.forest === true && !a13.root && !a13.eyeUp && /波/.test(a13.hud), a13);
    const a14 = await D(`(() => { __sim.vr(true); vrTick(1e-4); const r = { on: BOSS.on, forest: VR.forest ? VR.forest.root.visible : null }; __sim.vr(false); return r; })()`);
    ok(lv, 'A14 之後進一般森林：沒有巨人、森林照舊', !a14.on && a14.forest === true, a14);
    ok(lv, '頁面錯誤 0', errs.length === 0, errs.slice(0, 5));
    await ctx.close();
  }
  // B 真的按按鈕進去（假鏡頭）→ 按「結束」回開場
  if (!SKIPB) for (const lv of FULL.slice(0, 1)) {
    const ctx = await b.newContext(PHONE), p = await ctx.newPage(), errs = [], warns = []; p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'warning' || m.type() === 'error') warns.push(m.text().slice(0, 160)); });
    await p.goto(`http://127.0.0.1:${port}/index.html?q=${lv}`, { waitUntil: 'load', timeout: 180000 });
    await p.waitForFunction(() => window.__runeOK && !document.getElementById('title').hidden, null, { timeout: 120000 });
    for (let t = 0; t < 40 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
    if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await p.evaluate(() => document.getElementById('qpSkip').click()); await p.waitForTimeout(300); }
    await p.waitForTimeout(1200);
    await p.evaluate(() => document.getElementById('tCoop').click()); await p.waitForTimeout(1200);
    const seen = await p.evaluate(() => [...document.querySelectorAll('#mwView .mwItem')].map(e => e.dataset.for).includes('bossBtn'));   // 其他模式滾輪裡有 Boss 戰
    await p.evaluate(() => document.getElementById('bossBtn').click());
    let entered = true; try { await p.waitForFunction(() => document.getElementById('panel').hidden && !document.getElementById('phoneCtl').hidden, null, { timeout: 240000 }); } catch (e) { entered = false; }
    try { await p.waitForFunction(() => { const w = document.getElementById('warmBox'); return !w || w.hidden; }, null, { timeout: 300000 }); } catch (e) {}
    await p.waitForFunction(() => window.__boss && window.__boss.st().round >= 1, null, { timeout: 90000 }).catch(() => {});   // 軟體繪圖＋手部辨識很慢（一秒只有幾格），等到第一輪
    const st = await p.evaluate(() => (window.__boss ? window.__boss.st() : null));
    ok(lv, 'B 從其他模式按「Boss 戰」進得去（假鏡頭），法陣亮起', seen && entered && st && st.on && st.round >= 1, { seen, entered, on: st && st.on, round: st && st.round, lit: st && st.lit, phase: st && st.phase, warm: st && st.warm, skills: st && st.skills, monOn: st && st.monOn, mode: st && st.mode, over: st && st.over, t: st && st.t, warns: warns.slice(-6) });
    if (SHOT) await p.screenshot({ path: path.join(SHOT, `boss_${lv}_phone_real.png`) });
    await p.evaluate(() => document.getElementById('endBtn').click()); await p.waitForTimeout(2500);
    const back = await p.evaluate(() => ({ title: !document.getElementById('title').hidden, panel: !document.getElementById('panel').hidden, on: window.__boss.st().on }));
    ok(lv, 'B 按「結束」：回選單（從其他模式進去的回其他模式選單、跟其他模式一樣）、Boss 模式關閉', (back.title || back.panel) && !back.on, back);
    ok(lv, 'B 沒有頁面錯誤', errs.length === 0, errs.slice(0, 3));
    await ctx.close();
  }
  await b.close(); srv.close();
  const bad = rows.filter(r => !r.ok); console.log(`\n合計 ${rows.length} 項：通過 ${rows.length - bad.length}、未過 ${bad.length}`);
  process.exit(bad.length ? 1 : 0);
});
