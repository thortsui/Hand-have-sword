// V0.3.41 特效在地圖上（使用者：「目前特效都是在螢幕上而不是 3D 的，特效的攻擊要在地圖上而不是畫面上，要修改，所有模式都是」
//   具體：「爆炸／範圍招式像貼在畫面前」——不會落在地上或怪物身上，轉頭時跟著畫面走）
// 測什麼（森林 VR 模式，?sim、不開鏡頭）：
//   A 直接爆炸：在鏡頭前 8 公尺、離地 1 公尺的世界座標點 boom() → 3D 爆炸物件的世界座標離這個點多遠
//   B 丟球打怪：前方 8 公尺放一隻史萊姆（不會走），從手的位置丟一顆球 → 命中爆炸的世界座標離球最後的位置多遠（≤ 一格飛行距離）；
//     史萊姆會跳，跳低時球從頭上飛過、落在 22 公尺外地上（改前改後都一樣，跟這次無關）→ 那就量地上那一點；連續丟同位置會觸發融合反應（也是在命中點）
//   C 範圍招式（落點，爆裂・nova）：特效群組在怪物那裡（水平距離）、貼地
//   每一項之後「轉頭 40°＋抬頭 10°＋往旁邊走 1 公尺」→ 這一次產生的特效物件（3D 模組、閃光、粒子）世界座標要不變（≤ 2 公分），而且都不是鏡頭（VR.cam）的子物件
//   對照：同一個位置放一個「掛在 space（手那一層）」的空物件 → 它轉頭後會移多少（＝改前爆炸跟著畫面走的距離）
// 改前（origin/main）也能跑：沒有 wlks 就照舊收集新出現的物件，數字會顯示「轉頭後跟著移了幾公尺」
// 用法：node tests/fx-world-test.js [low,high] [輸出截圖資料夾（選填）]
const path = require('path'), http = require('http'), fs = require('fs');
const pwPath = (() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const { chromium } = require(pwPath);
const root = path.join(__dirname, '..');
const LVS = (process.argv[2] || 'low,high').split(','), SHOT = process.argv[3] || '', TAG = process.env.TAG || 'after';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm', '.bin': 'application/octet-stream', '.svg': 'image/svg+xml' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
const LIM_MOVE = 0.02, LIM_BOOM = 0.3, LIM_HIT = 0.8, LIM_AREA = 2.5;   // 公尺

// 頁面裡的量測工具（遊戲模組內部 eval）
const TOOLS = `window.__FW = (() => {
  const V = THREE.Vector3;
  const camChild = o => { for (let q = o; q; q = q.parent) if (q === VR.cam) return true; return false; };
  const all = () => { const s = new Set(); scene.traverse(o => s.add(o)); return s; };
  let base = null, ctl = null;
  return {
    mark() { base = all(); },
    // 這次新出現的、看得到的物件（Mesh／Points／Line／Sprite）＋這次的粒子
    snap() {
      scene.updateMatrixWorld(true);
      const objs = []; scene.traverse(o => { if (base.has(o) || !(o.isMesh || o.isPoints || o.isLine || o.isSprite)) return; objs.push(o); });
      const hand = new Set(); for (const q of palmSeals) q.h.obj.traverse(o => hand.add(o));   // 手心法印：本來就跟著手（不算）
      const grp = o => { for (let q = o; q; q = q.parent) { if (typeof wlks !== 'undefined' && wlks.some(a => a.g === q)) return 'wl'; if (ancs.some(a => a.g === q)) return 'anc'; if (q.parent === space) return 'space:' + (q.name || q.type); } return 'other'; };
      const out = objs.filter(o => !hand.has(o)).map(o => ({ id: o.uuid, p: o.getWorldPosition(new V()).toArray(), cam: camChild(o), g: grp(o), nm: o.name || o.type }));
      const parts3 = []; for (const q of parts) { if (q.__fwBase) continue; const p = q.p.clone(); if (q.a3) p.applyMatrix4(q.a3.g.matrix); p.applyMatrix4(space.matrixWorld); parts3.push({ id: q.__fwId || (q.__fwId = Math.random().toString(36).slice(2)), p: p.toArray() }); }
      const c = ctl ? ctl.getWorldPosition(new V()).toArray() : null;
      return { out, parts: parts3, ctl: c };
    },
    markParts() { for (const q of parts) q.__fwBase = true; },
    ctl(localPos) { if (ctl) space.remove(ctl); ctl = new THREE.Object3D(); ctl.position.copy(localPos); (space.add0 || space.add).call(space, ctl); },
    fx3dLast() { const e = fx3dLive[fx3dLive.length - 1]; return e ? e.h.obj.getWorldPosition(new V()).toArray() : null; },
  };
})(); 0`;

srv.listen(0, async () => {
  const port = srv.address().port, b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const rows = [];
  const ok = (lv, name, cond, extra) => { rows.push({ lv, name, ok: !!cond, extra }); console.log(cond ? '✓' : '✗', lv, name, extra !== undefined ? JSON.stringify(extra) : ''); };
  for (const lv of LVS) {
    const ctx = await b.newContext({ viewport: { width: 900, height: 506 }, serviceWorkers: 'block' });
    const pg = await ctx.newPage(), errs = []; pg.on('pageerror', e => errs.push(e.message.slice(0, 200)));
    await pg.goto(`http://127.0.0.1:${port}/index.html?sim&q=${lv}`, { waitUntil: 'load', timeout: 180000 });
    await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.dome'), null, { timeout: 300000, polling: 500 });
    const D = s => pg.evaluate(x => window.__sim.dbg(x), s);
    await pg.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); __sim.vrView(0, 0, 0, -0.05); });
    await pg.waitForTimeout(2500);
    await D(`MON.queue = []; MON.breakT = 1e9; if (typeof monClear === 'function') monClear(); 0`);
    await D(TOOLS);
    const isNew = await D(`typeof wlks !== 'undefined'`); console.log(lv, '世界錨（改後）=', isNew);
    const reset = () => D(`clearFire(); clearLfx(); for (const e of fx3dLive.slice()) fx3dKill(e); for (const e of ents) killEnt(e); ents.length = 0; fireLog.length = 0; VR.yaw = 0; VR.pitch = -0.05; VR.px = 0; VR.pz = 0; vrTick(1e-4); 0`);
    const turn = () => D(`VR.yaw += 0.7; VR.pitch += 0.17; VR.px += 1; vrTick(1e-4); 0`);
    const cmp = (s1, s2) => { const m2 = new Map(s2.out.map(o => [o.id, o])), p2 = new Map(s2.parts.map(o => [o.id, o])); let worst = 0, n = 0, cam = 0;
      let who = null; const gs = {}; for (const o of s1.out) { const q = m2.get(o.id); if (!q) continue; n++; gs[o.g] = (gs[o.g] || 0) + 1; if (q.cam || o.cam) cam++; const d = Math.hypot(...o.p.map((v, i) => v - q.p[i])); if (d > worst) { worst = d; who = o.g + '/' + o.nm; } }
      let wp = 0, np = 0; for (const o of s1.parts) { const q = p2.get(o.id); if (!q) continue; np++; wp = Math.max(wp, Math.hypot(...o.p.map((v, i) => v - q.p[i]))); }
      const ctl = s1.ctl && s2.ctl ? Math.hypot(...s1.ctl.map((v, i) => v - s2.ctl[i])) : null;
      return { n, worst: +worst.toFixed(4), who, gs, np, wp: +wp.toFixed(4), cam, ctl: ctl == null ? null : +ctl.toFixed(2) }; };
    const shot = async name => { if (!SHOT) return; fs.mkdirSync(SHOT, { recursive: true }); await pg.addStyleTag({ content: '#title, #panel, #toast { display: none !important; }' }); await pg.waitForTimeout(150); await pg.screenshot({ path: path.join(SHOT, `${TAG}_${lv}_${name}.png`) }); };

    // 龍捲、雷雲、引爆、終焉、雙掌砲：轉頭 40°、抬頭 10°、走 1 公尺 → 每個 3D 物件的世界矩陣（位置＋朝向＋大小）不變
    await D(`window.__MW = () => { scene.updateMatrixWorld(true); const r = []; fx3dLive.forEach((e, i) => { let cam = false; for (let q = e.h.obj; q; q = q.parent) if (q === VR.cam) cam = true; e.h.obj.traverse(o => { if (o.isMesh && o.visible) r.push({ i, cam, m: o.matrixWorld.toArray() }); }); }); return r; }; 0`);
    const mid = 'space.worldToLocal(new THREE.Vector3(0, 1, -9))';
    const CASES = [
      ...['0,3', '3,4', '3,3', '2,3'].map(k => ['組合 ' + k, `vrArea(${mid}, { kind: 'fuse', el: ${k[0]} }, () => freeEnt(FUSE['${k}'], ${mid}))`, 40]),
      ...['fire', 'thunder', 'sand', 'wind'].map(k => ['引爆 ' + k, `vrArea(${mid}, { kind: 'fuse', el: 0 }, () => fx3dAdd(FX3X.storm.createBurst('${k}', { mobile: LOWFX }), ${mid}, entScale() * .5, { max: 3 }))`, 8]),
      ['終焉', `__sim.castName(ULT_NAME, 0, 0)`, 75],
      ...[[0, 0], [1, 1], [2, 2], [3, 3], [4, 4], [0, 1], [2, 4]].map(([a, c]) => [`雙掌砲 ${a},${c}（手離開鏡頭）`, `(() => { const o = space.worldToLocal(VR.cam.localToWorld(new THREE.Vector3(.25, -.35, -1.2))), d = ${mid}.sub(o).normalize(); beam(${a}, ${c}, o, d, () => null); })()`, 25]),
    ];
    for (const [nm, code, n] of CASES) {
      await reset(); await D(`${code}; 0`);
      await D(`(() => { for (let i = 0; i < ${n}; i++) { __sim.monTick(1 / 30); } return 0; })()`);
      const a = await D(`__MW()`); if (/2,3$/.test(nm)) await shot('D_' + nm.replace(/[ ,]/g, '')); await turn(); await D(`__sim.monTick(1e-4); 0`); const c = await D(`__MW()`); if (/2,3$/.test(nm)) await shot('D_' + nm.replace(/[ ,]/g, '') + '_turned');
      let mv = 0, ro = 0; const same = a.length === c.length; a.forEach((x, i) => { const y = c[i]; if (!y) return; mv = Math.max(mv, Math.hypot(...[12, 13, 14].map(k => x.m[k] - y.m[k]))); const sc = Math.hypot(x.m[0], x.m[1], x.m[2]) || 1; for (const k of [0, 1, 2, 4, 5, 6, 8, 9, 10]) ro = Math.max(ro, Math.abs(x.m[k] - y.m[k]) / sc); });
      ok(lv, `${nm}：轉頭、走動後位置與朝向不變`, a.length > 0 && same && mv <= LIM_MOVE && ro <= .02 && !a.some(x => x.cam), { 物件: a.length, 移動公尺: +mv.toFixed(3), 朝向差: +ro.toFixed(3) });
    }
    // 雙掌砲：手還在鏡頭裡（手跟著畫面走）→ 起點是掌心，但方向要留在世界裡；手自己移動時方向要跟著改
    for (const [a, c] of [[0, 0], [2, 4]]) {
      await reset();
      const r = await D(`(() => { const o = space.worldToLocal(VR.cam.localToWorld(new THREE.Vector3(.25, -.35, -1.2))), d = new THREE.Vector3(.1, .15, -1).normalize(); window.__hd = d.clone(); beam(${a}, ${c}, o.clone(), d.clone(), () => ({ c: o.clone(), d: __hd.clone() }));
        const dir = () => { const f = lfx.find(q => q.name === 'cannon'); space.updateWorldMatrix(true, false); return f.d.clone().transformDirection(space.matrixWorld); }, run = n => { for (let i = 0; i < n; i++) __sim.monTick(1 / 30); };
        run(15); const w0 = dir(); VR.yaw += .7; VR.pitch += .17; VR.px += 1; vrTick(1e-4); run(20); const w1 = dir(); __hd.applyAxisAngle(new THREE.Vector3(0, 1, 0), .3); run(30); const w2 = dir(); return { 轉頭: +(w0.angleTo(w1) * 57.3).toFixed(2), 移手: +(w1.angleTo(w2) * 57.3).toFixed(2) }; })()`);
      ok(lv, `雙掌砲 ${a},${c}（手在鏡頭裡）：轉頭 40° 方向不變、手轉 17° 會跟`, r.轉頭 <= 1 && r.移手 > 10 && r.移手 < 22, r);
    }
    // 丟出去的球（散射、連發、隕石…）：每種基本招式丟出後轉頭，球的世界座標不變
    { const names = await D(`[...new Set(SKILLS.map(s => s.name.split('・')[0]))]`), bad = []; let n = 0;
      for (const nm of names) { await reset(); const r = await D(`(() => { const s = SKILLS.find(q => q.name.split('・')[0] === ${JSON.stringify(nm)}); __sim.castName(s.name, 0, 0); for (let i = 0; i < 8; i++) __sim.monTick(1 / 30); const w = () => { scene.updateMatrixWorld(true); return new Map(shots.filter(f => f.m && f.m.parent).map(f => [f, f.m.getWorldPosition(new THREE.Vector3())])); }; const a = w(); VR.yaw += .7; VR.pitch += .17; VR.px += 1; vrTick(1e-4); __sim.monTick(1e-4); const b = w(); let d = 0, k = 0; for (const [f, p] of a) if (b.has(f)) { k++; d = Math.max(d, p.distanceTo(b.get(f))); } return { d, k }; })()`); n += r.k; if (r.d > .05) bad.push(nm + ' ' + r.d.toFixed(2)); }
      ok(lv, '丟出去的球：轉頭後世界座標不變', n > 0 && !bad.length, { 招: names.length, 球: n, 跟著畫面走: bad }); }
    // 劍氣、突刺：飛出去後轉頭，畫面跟命中判定的位置都要留在原地
    for (const th of [false, true]) { await reset(); const r = await D(`(() => { waves.length = 0; const V = THREE.Vector3, o = space.worldToLocal(VR.cam.localToWorld(new V(-.1, -.25, -1.1))); swingWave(0, o, new V(1, .2, 0).normalize(), new V(0, 0, -1), .35 * (vrConv || 1), ${th}); for (let i = 0; i < 9; i++) __sim.monTick(1 / 30); const w = waves[0], g = () => { scene.updateMatrixWorld(true); const m = w.fx.h.obj.children[0]; return [w.m.getWorldPosition(new V()), m.getWorldPosition(new V()), w.vel.clone().transformDirection(space.matrixWorld), new V(0, 0, 1).transformDirection(m.matrixWorld)]; }; const a = g(); VR.yaw += .7; VR.pitch += .17; VR.px += 1; vrTick(1e-4); __sim.monTick(1e-4); const b = g(); return a.map((x, i) => +x.distanceTo(b[i]).toFixed(3)); })()`);
      ok(lv, `${th ? '突刺' : '劍氣'}：轉頭後判定位置、畫面位置、飛行方向、朝向不變`, r.every(x => x <= .02), r); }
    // 其他所有招式掃一遍（ALL=1）：放出去之後轉頭，會跟著畫面走的列出來
    if (process.env.ALL) { const names = await D(`[...new Set(SKILLS.map(s => s.name))]`), bad = [], none = []; for (const nm of names) { await reset(); await D(`__sim.castName(${JSON.stringify(nm)}, 0, 0); for (let i = 0; i < 20; i++) __sim.monTick(1 / 30); 0`); const a = await D(`__MW()`); await turn(); await D(`__sim.monTick(1e-4); 0`); const c = await D(`__MW()`); if (!a.length) { none.push(nm); continue; } let mv = 0; if (a.length === c.length) a.forEach((x, i) => { mv = Math.max(mv, Math.hypot(...[12, 13, 14].map(k => x.m[k] - c[i].m[k]))); }); if (mv > .05) bad.push(nm + ' ' + mv.toFixed(2)); }
      console.log('掃過', names.length, '招；跟著畫面走：', bad.join('、') || '無', '；這個時間點沒有 3D 模組：', none.join('、') || '無'); }
    // 效能參考：世界錨群組數、這一輪之後會不會收乾淨
    await reset(); for (let i = 0; i < 90; i++) await D(`__sim.monTick(1 / 30); vrTick(1 / 30); 0`);
    const left = await D(`({ wl: typeof wlks !== 'undefined' ? wlks.length : null, anc: ancs.length })`);
    ok(lv, '收乾淨：3 秒後世界錨、落點群組都收掉', !isNew || (left.wl === 0 && left.anc === 0), left);
    ok(lv, '頁面錯誤 0', errs.length === 0, errs.slice(0, 5));
    await ctx.close();
  }
  await b.close(); srv.close();
  const bad = rows.filter(r => !r.ok); console.log(`\n合計 ${rows.length} 項：通過 ${rows.length - bad.length}、未過 ${bad.length}`);
  process.exit(bad.length ? 1 : 0);
});
