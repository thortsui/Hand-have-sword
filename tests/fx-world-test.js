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

    // A 直接爆炸（每個元素）
    const ONLYB = +(process.env.ONLYB || 0);   // 除錯：只跑丟球 N 次（看命中率）
    for (const el of ONLYB ? [] : [0, 1, 2, 3, 4]) {
      await reset(); await D(`__FW.mark(); __FW.markParts(); 0`);
      const r = await D(`(() => { const c = VR.cam, T = new THREE.Vector3(c.position.x - Math.sin(VR.yaw) * 8, 1, c.position.z - Math.cos(VR.yaw) * 8), L = space.worldToLocal(T.clone()); __FW.ctl(L); boom(L, 1.5, ${el}); for (let i = 0; i < 3; i++) animFire(1 / 30, 1 + i / 30); const p = __FW.fx3dLast(); return { T: T.toArray(), p, d: p ? Math.hypot(p[0] - T.x, p[1] - T.y, p[2] - T.z) : null }; })()`);
      const s1 = await D(`__FW.snap()`); await turn(); const s2 = await D(`__FW.snap()`); const c = cmp(s1, s2);
      ok(lv, `A 爆炸 el${el}：3D 爆炸在目標點`, r.d != null && r.d <= LIM_BOOM, { d: r.d == null ? null : +r.d.toFixed(3) });
      ok(lv, `A 爆炸 el${el}：轉頭後世界座標不變`, c.n > 0 && c.worst <= LIM_MOVE && c.wp <= LIM_MOVE && c.cam === 0, c);
    }
    // B 丟球打怪
    for (const el of ONLYB ? Array.from({ length: ONLYB }, (_, i) => i % 5) : [0, 2]) {
      await reset(); await D(`__FW.mark(); __FW.markParts(); 0`);
      const setup = await D(`(() => { const pk = MON.packing; MON.packing = true; let m; try { m = monSpawn('slime'); } finally { MON.packing = pk; } m.w.x = 0; m.w.z = -8; m.sp = 0; m.entT = 0; window.__FWm = m; for (let i = 0; i < 20; i++) { tickMon(1 / 30); m.w.x = 0; m.w.z = -8; } return { l3: !!m.l3, hp: m.hp }; })()`);
      if (!setup.l3) { ok(lv, `B 丟球 el${el}`, false, { err: '怪物沒有 l3', setup }); continue; }
      await D(`(() => { const m = __FWm, c = VR.cam, S = space.worldToLocal(new THREE.Vector3(c.position.x + 0.15, c.position.y - 0.35, c.position.z - 0.9)), d = m.l3.clone().sub(S).normalize(); __sim.shoot3(S.x, S.y, S.z, d.x, d.y, d.z, ${el}); return 0; })()`);
      for (let n = 0; n < 6; n++) await D(`(() => { __sim.monTick(1 / 30); const m = __FWm; m.w.x = 0; m.w.z = -8; return 0; })()`);
      const fl = await D(`(() => { const f = shots[shots.length - 1]; if (!f) return null; const w = () => { scene.updateMatrixWorld(true); return f.m.getWorldPosition(new THREE.Vector3()); }; __sim.monTick(1e-4); const a = w(); VR.yaw += 0.35; vrTick(1e-4); __sim.monTick(1e-4); const b2 = w(); VR.yaw -= 0.35; vrTick(1e-4); __sim.monTick(1e-4); const c = w(); return { d: a.distanceTo(b2), back: a.distanceTo(c), v3: !!f.v3 }; })()`);
      ok(lv, `B 丟球 el${el}：飛行中轉頭，球的世界座標不變`, fl && fl.v3 && fl.d <= LIM_MOVE * 3, fl && { d: +fl.d.toFixed(3), back: +fl.back.toFixed(3) });
      let hit = null; for (let n = 0; n < 150 && !hit; n++) hit = await D(`(() => { const f = shots[shots.length - 1]; if (f) { scene.updateMatrixWorld(true); window.__FWlast = f.m.getWorldPosition(new THREE.Vector3()); } __sim.monTick(1 / 30); const m = __FWm; m.w.x = 0; m.w.z = -8; return shots.length ? null : 1; })()`);
      for (let i = 0; i < 3; i++) await D(`animFire(1 / 30, 5 + ${i} / 30); 0`);
      const r = await D(`(() => { const m = __FWm, p = __FW.fx3dLast(), W = __FWlast.toArray(); return { W: W.map(v => +v.toFixed(2)), p: p && p.map(v => +v.toFixed(2)), mon: m.hp < m.maxHp, log: fireLog.filter(x => /boom|react|fuse/.test(x)).slice(-3), d: p ? Math.hypot(p[0] - W[0], p[1] - W[1], p[2] - W[2]) : null }; })()`);
      ok(lv, `B 丟球 el${el}：命中爆炸在球最後的位置（撞到怪物或地面）`, hit && r.d != null && r.d <= LIM_HIT, { d: r.d == null ? null : +r.d.toFixed(2), 球: r.W, 爆炸: r.p, 打到怪: r.mon, log: r.log });
      if (el === 0) await shot('B_hit');
      const s1 = await D(`__FW.snap()`); await D(`VR.yaw += 0.35; vrTick(1e-4); 0`); if (el === 0) await shot('B_hit_turned'); await D(`VR.yaw -= 0.35; vrTick(1e-4); 0`);
      await turn(); const s2 = await D(`__FW.snap()`); const c = cmp(s1, s2);
      ok(lv, `B 丟球 el${el}：轉頭後世界座標不變`, c.n > 0 && c.worst <= LIM_MOVE && c.wp <= LIM_MOVE && c.cam === 0, c);
      await D(`(() => { const m = __FWm; const j = MON.list.indexOf(m); if (j >= 0) MON.list.splice(j, 1); m.hp = 0; monFree(m); return 0; })()`);
    }
    // C 範圍招式（落點）
    for (const el of ONLYB ? [] : [0, 1, 4]) {
      await reset(); await D(`__FW.mark(); __FW.markParts(); 0`);
      await D(`(() => { const pk = MON.packing; MON.packing = true; let m; try { m = monSpawn('slime'); } finally { MON.packing = pk; } m.w.x = 2; m.w.z = -10; m.sp = 0; window.__FWm = m; for (let i = 0; i < 10; i++) { tickMon(1 / 30); m.w.x = 2; m.w.z = -10; } return 0; })()`);
      const nm = await D(`SKILLS.find(s => s.kind === 'nova' && s.el === ${el}).name`);
      const cr = await D(`__sim.castName(${JSON.stringify(nm)}, 0, 0)`);
      for (let i = 0; i < 12; i++) await D(`(() => { __sim.monTick(1 / 30); const m = __FWm; m.w.x = 2; m.w.z = -10; return 0; })()`);
      const r = await D(`(() => { const a = ancs[ancs.length - 1]; if (!a) return null; scene.updateMatrixWorld(true); const g = a.g, ground = new THREE.Vector3(0, a.gy, 0); const spotW = a.spot.clone().setY(a.gy).applyMatrix4(g.matrixWorld); const m = __FWm; return { spotW: spotW.toArray(), m: [m.w.x, m.w.z], dh: Math.hypot(spotW.x - m.w.x, spotW.z - m.w.z), y: spotW.y, kids: g.children.length }; })()`);
      ok(lv, `C 範圍 ${nm}：落點在怪物那裡、貼地`, r && r.dh <= LIM_AREA && Math.abs(r.y) <= 0.3, r && { cast: cr, dh: +r.dh.toFixed(2), y: +r.y.toFixed(2), kids: r.kids });
      if (el === 0) await shot('C_area');
      const s1 = await D(`__FW.snap()`); await D(`VR.yaw += 0.35; vrTick(1e-4); 0`); if (el === 0) await shot('C_area_turned'); await D(`VR.yaw -= 0.35; vrTick(1e-4); 0`);
      await turn(); const s2 = await D(`__FW.snap()`); const c = cmp(s1, s2);
      ok(lv, `C 範圍 ${nm}：轉頭後世界座標不變`, c.n > 0 && c.worst <= LIM_MOVE && c.wp <= LIM_MOVE && c.cam === 0, c);
      await D(`(() => { const m = __FWm; const j = MON.list.indexOf(m); if (j >= 0) MON.list.splice(j, 1); m.hp = 0; monFree(m); return 0; })()`);
    }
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
