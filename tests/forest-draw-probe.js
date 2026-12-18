// 森林「每格到底畫了什麼」探針（2026-12-18，基底 V0.3.35；說明與結果：docs/experiments/forest_draw/REPORT.md）
// 用法：node tests/forest-draw-probe.js <標籤> [q=low] [fq=low] [額外網址參數，例如 farbake=0]
//   環境變數：MONS=5（呼叫 monSpawn 的次數；遊戲一群一群生，5 次實際是 8 隻）　THR=4（主執行緒放慢倍數）　FRAMES=240　PROF=1（要不要 CPU 取樣）　GPU=low|soft（soft＝軟體算繪，DGX 用）
//   產出 docs/experiments/forest_draw/data/<標籤>.json：
//     passes   ＝ 一格裡每一次 renderer.render 的 draw call／三角形數
//     draws    ＝ 那一格每一個 draw call（哪個場景、物件名稱、材質、幾何三角形、instance 數、離鏡頭多遠、分類）
//     sceneStat＝ 兩個場景各有幾個物件、幾個會每格重算矩陣、幾個可見的可畫物件、幾盞燈
//     timing   ＝ 包函式計時（perf-breakdown-session 的 measure）
//     profile  ＝ CDP CPU 取樣：self time 前 60 名＋分類
const fs = require('fs'), path = require('path'), X = require('./perf-breakdown-session.js');
const [, , TAG = 'probe', Q = 'low', FQ = 'low', EXTRA = ''] = process.argv;
const MONS = +(process.env.MONS || 5), THR = +(process.env.THR || 4), FR = +(process.env.FRAMES || 240), PROF = process.env.PROF !== '0', GPU = process.env.GPU || 'low';
const OUT = path.join(__dirname, '../docs/experiments/forest_draw/data'); fs.mkdirSync(OUT, { recursive: true });

// 抓一格的 draw call：包 renderer.renderBufferDirect（three.js 每個 draw call 都經過它）和 renderer.render
const CAPTURE = `(() => { const G = globalThis.__FD = { on: false, draws: [], passes: [], cur: null };
  const rbd = renderer.renderBufferDirect, v = new THREE.Vector3(), cp = new THREE.Vector3();
  const cls = (o, sc) => { let top = o, chain = []; while (top.parent && top.parent !== sc) { chain.push(top.name || top.type); top = top.parent; } let root = top;
    const F = VR.forest && VR.forest.root; let p = o, inF = false; while (p) { if (p === F) inF = true; p = p.parent; }
    let mon = null; for (const m of MON.list) { let q = o; while (q) { if (q === m.g || q === m.sh) { mon = m.type; break; } q = q.parent; } if (mon) break; }
    return { inF, mon, top: (root.name || root.type) + (root.userData && root.userData.kind ? ':' + root.userData.kind : '') }; };
  renderer.renderBufferDirect = function (camera, scene, geometry, material, object, group) {
    if (G.on && G.cur) { const sc = G.cur.scene, c = cls(object, sc); camera.getWorldPosition(cp); v.setFromMatrixPosition(object.matrixWorld);
      const bs = geometry.boundingSphere, n = geometry.index ? geometry.index.count : (geometry.attributes.position ? geometry.attributes.position.count : 0), ic = object.isInstancedMesh ? object.count : (geometry.isInstancedBufferGeometry ? geometry.instanceCount : 1);
      const per = object.isPoints ? 0 : object.isLine ? 0 : n / 3;
      G.draws.push({ pass: G.cur.i, sc: G.cur.name, name: object.name || '', type: object.type, mat: material.type + (material.name ? ':' + material.name : ''), tr: !!material.transparent, tris: Math.round(per * ic), per: Math.round(per), inst: ic, isInst: !!object.isInstancedMesh,
        dist: +cp.distanceTo(v).toFixed(1), r: bs ? +bs.radius.toFixed(1) : null, fc: object.frustumCulled, mau: object.matrixAutoUpdate, ro: object.renderOrder, skin: !!object.isSkinnedMesh, inF: c.inF, mon: c.mon, top: c.top, geo: geometry.type, lights: material.lights === true, fog: material.fog === true, hook: !!(object.onBeforeRender && object.onBeforeRender !== THREE.Object3D.prototype.onBeforeRender), ver: material.version, pver: (renderer.properties.get(material) || {}).__version, lsv: (renderer.properties.get(material) || {}).lightsStateVersion, uid: object.uuid.slice(0, 6), muid: material.uuid.slice(0, 6), guid: geometry.uuid.slice(0, 6) }); }
    return rbd.apply(this, arguments); };
  const r0 = renderer.render;
  renderer.render = function (sc, cam) { if (!G.on) return r0.apply(this, arguments);
    const i = G.passes.length, c0 = renderer.info.render.calls, t0 = renderer.info.render.triangles, name = VR.scene && sc === VR.scene ? 'forest' : sc === scene ? 'main' : 'other', prev = G.cur; G.cur = { i, name, scene: sc };
    const rec = { i, name, nested: !!prev }; G.passes.push(rec); const t = performance.now();
    try { return r0.apply(this, arguments); } finally { rec.ms = +(performance.now() - t).toFixed(2); rec.calls = renderer.info.render.calls - c0; rec.tris = renderer.info.render.triangles - t0; rec.autoReset = renderer.info.autoReset; G.cur = prev; } };
  return 1; })()`;
const SCENESTAT = `(() => { const st = sc => { const o = { objects: 0, autoUpd: 0, visibleDrawable: 0, drawable: 0, lights: {}, groups: 0, skinned: 0, bones: 0, frustumOff: 0, sprites: 0 };
    const walk = (x, vis) => { o.objects++; if (x.matrixAutoUpdate) o.autoUpd++; vis = vis && x.visible; if (x.isBone) o.bones++; if (x.isLight) o.lights[x.type] = (o.lights[x.type] || 0) + (vis ? 1 : 0); if (x.isGroup) o.groups++;
      if (x.isMesh || x.isPoints || x.isLine || x.isSprite) { o.drawable++; if (vis) o.visibleDrawable++; if (x.frustumCulled === false) o.frustumOff++; if (x.isSkinnedMesh) o.skinned++; if (x.isSprite) o.sprites++; } for (const c of x.children) walk(c, vis); };
    walk(sc, true); return o; };
  const top = sc => sc.children.map(c => { let n = 0, d = 0; c.traverse(x => { n++; if (x.isMesh || x.isPoints || x.isLine || x.isSprite) d++; }); return { name: c.name || c.type, vis: c.visible, objs: n, drawable: d }; }).filter(x => x.objs > 3).sort((a, b) => b.objs - a.objs).slice(0, 30);
  return JSON.stringify({ forest: st(VR.scene), main: st(scene), topForest: top(VR.scene), topMain: top(scene), fog: !!VR.scene.fog, bg: !!VR.scene.background, sort: renderer.sortObjects, shadow: renderer.shadowMap.enabled, progs: renderer.info.programs.length, cam: [VR.px, VR.pz, VR.yaw], QLV: typeof QLV !== 'undefined' ? QLV : null, farbake: globalThis.__farbake || null, mwau: [VR.scene.matrixWorldAutoUpdate, scene.matrixWorldAutoUpdate] }); })()`;

(async () => {
  // THREE_SRC＝沒壓縮的 three.module.js 路徑：CPU 取樣才看得到函式名稱（壓縮版全是一兩個字母）。只換檔案內容，網址不變
  const ctxInit = undefined, SRC = process.env.THREE_SRC && fs.existsSync(process.env.THREE_SRC) ? fs.readFileSync(process.env.THREE_SRC) : null;
  const S = await X.open({ gpu: GPU, mode: null, q: Q, fq: FQ, query: EXTRA, route: SRC ? [/three\.module\.min\.js/, r => r.fulfill({ status: 200, contentType: 'text/javascript', headers: { 'access-control-allow-origin': '*' }, body: SRC })] : null }); await S.enter('forest'); const res = { tag: TAG, q: Q, fq: FQ, extra: EXTRA, mons: MONS, thr: THR, date: new Date().toISOString(), st0: S.st0 };
  try {
    await S.install(); res.lock = await S.lock(); console.log(JSON.stringify(S.st0));
    console.log('怪', await S.mons(MONS)); await S.p.waitForTimeout(3000); console.log('球', await S.ball()); await S.p.waitForTimeout(2000);
    // 怪物釘在固定位置（玩家前方 6～11 m 排開、不走），每次量之前都重擺一次 → 每次畫到的怪物一樣多
    const PIN = `(() => { let j = 0; const n = MON.list.length; for (const m of MON.list) { if (m.w) { m.w.x = VR.px + (j - (n - 1) / 2) * 1.3; m.w.z = VR.pz - 6 - (j % 3) * 2.5; m.sp = 0; m.hp = m.maxHp = 1e6; } j++; } MON.breakT = 1e9; MON.queue.length = 0; VR.yaw = 0; return n; })()`;
    res.monN = await S.D(PIN); await S.p.waitForTimeout(600);
    // 1. 計時（放慢 THR 倍）
    // 先量不放慢的（x1），再量放慢 THR 倍的。注意：Chrome 的「放慢 4 倍」對畫圖指令實際是放慢約 8～10 倍（見 REPORT.md），x1 才是這台電腦真正的數字
    { await S.thr(1); await S.p.waitForTimeout(800); const m1 = await S.measure(TAG + '_x1', FR, { max: 60000 }), r1 = k => (m1.items[k] ? m1.items[k].incl : 0); res.timing1 = m1; await S.D(PIN);
      console.log(`不放慢：整格 ${m1.total.mean}ms｜${m1.fps}fps｜draw ${m1.calls}｜三角形 ${m1.tris}｜畫森林 ${r1('render:forest')}ms｜畫手特效 ${r1('render:main')}ms｜顯示卡 ${m1.gpuTotal.med}ms`); }
    await S.thr(THR); await S.p.waitForTimeout(1000); const m = await S.measure(TAG, FR, { max: 90000 }); res.timing = m;
    const rI = k => (m.items[k] ? m.items[k].incl : 0); console.log(`整格 ${m.total.mean}ms｜${m.fps}fps｜draw ${m.calls}｜三角形 ${m.tris}｜畫森林 ${rI('render:forest')}ms｜畫手特效 ${rI('render:main')}ms｜vrTick ${rI('vrTick')}｜tickMon ${rI('tickMon')}`);
    // 2. CPU 取樣
    if (PROF) { await S.cdp.send('Profiler.enable'); await S.cdp.send('Profiler.setSamplingInterval', { interval: 200 }); await S.cdp.send('Profiler.start'); await S.p.waitForTimeout(6000); const { profile } = await S.cdp.send('Profiler.stop');
      const self = new Map(), dt = profile.timeDeltas, byId = new Map(profile.nodes.map(n => [n.id, n])); let tot = 0;
      for (let i = 0; i < profile.samples.length; i++) { const n = byId.get(profile.samples[i]), d = dt[i] / 1000, cf = n.callFrame, k = `${cf.functionName || '(anonymous)'}｜${(cf.url || '').split('/').pop().split('?')[0]}:${cf.lineNumber + 1}`; self.set(k, (self.get(k) || 0) + d); tot += d; }
      // 含子函式的時間（inclusive）：由下往上加
      const parent = new Map(); for (const n of profile.nodes) for (const c of n.children || []) parent.set(c, n.id);
      const incl = new Map(); for (let i = 0; i < profile.samples.length; i++) { const seen = new Set(); let id = profile.samples[i]; const d = dt[i] / 1000; while (id != null) { const cf = byId.get(id).callFrame, k = cf.functionName || '(anonymous)'; if (!seen.has(k)) { seen.add(k); incl.set(k, (incl.get(k) || 0) + d); } id = parent.get(id); } }
      const frames = await S.J('__PB.fi'); const top = [...self.entries()].sort((a, b) => b[1] - a[1]).slice(0, 70).map(([k, v]) => [k, +v.toFixed(1), +(v / tot * 100).toFixed(2)]);
      const WANT = ['render', 'projectObject', 'renderObjects', 'renderObject', 'renderBufferDirect', 'setProgram', 'updateMatrixWorld', 'updateWorldMatrix', 'intersectsObject', 'intersectsSprite', 'sort', 'renderScene', 'setupLights', 'update', 'vrTick', 'tickMon', 'onBeforeRender', 'getProgram', 'setValue', 'upload', 'refreshMaterialUniforms', 'refreshFogUniforms', 'setupVertexAttributes', 'setup', 'markUniformsLightsNeedsUpdate', 'computeBoundingSphere', 'intersectsSphere', 'applyMatrix4', 'multiplyMatrices', 'compose', 'traverse', 'traverseVisible', 'setMaterial', 'drawArrays', 'drawElements', 'drawArraysInstanced', 'drawElementsInstanced', 'uniformMatrix4fv', 'uniform3f', 'uniform1f', 'useProgram', 'bindBuffer', 'bindVertexArray', 'updateMatrix', 'getParameters', 'getProgramCacheKey', 'vrMon', 'monBarTick', 'bookTick', 'vrAreaTick', 'updateVrHands', 'animFire', '(garbage collector)', '(idle)', '(program)'];
      res.profile = { totalMs: +tot.toFixed(0), idleMs: +(self.get('(idle)｜:1') || 0).toFixed(0), top, incl: Object.fromEntries(WANT.filter(k => incl.has(k)).map(k => [k, +incl.get(k).toFixed(1)])), framesAfter: frames };
      console.log('取樣總時間', res.profile.totalMs, 'ms'); for (const t of top.slice(0, 30)) console.log('  ', t[2] + '%', t[1] + 'ms', t[0]); }
    // 2b. 拿掉法（ABL=1）：一次藏一類，看「畫森林那一輪」少幾毫秒
    if (process.env.ABL) { const hide = (pick) => `(() => { const a = []; ${pick}; __PB.hid = a.filter(o => o && o.parent).map(o => [o, o.parent]); for (const [o, p] of __PB.hid) p.remove(o); return __PB.hid.length; })()`, show = `(() => { for (const [o, p] of __PB.hid || []) p.add(o); __PB.hid = null; })()`;
      const L = [['基準', '0'], ['怪物全部不畫', hide('for (const m of MON.list) { a.push(m.g); if (m.sh) a.push(m.sh); }')], ['森林的網格不畫（燈留著）', hide('for (const o of VR.forest.root.children) if (!o.isLight) a.push(o)')], ['魔法書不畫', hide('if (typeof BOOK !== "undefined" && BOOK.g) a.push(BOOK.g)')], ['怪物＋森林＋魔法書都不畫', hide('for (const m of MON.list) { a.push(m.g); if (m.sh) a.push(m.sh); } for (const o of VR.forest.root.children) if (!o.isLight) a.push(o); if (BOOK.g) a.push(BOOK.g)')], ['手／特效那一層（space）不畫', hide('a.push(space)')], ['基準（再一次）', '0']];
      res.ablate = []; for (const [name, js] of L) { await S.D(PIN); const n = await S.D(js); await S.p.waitForTimeout(800); const a = await S.measure(name, Math.min(FR, 180), { max: 60000 }); const it = k => (a.items[k] ? a.items[k].incl : 0);
        const row = { name, hid: n, total: a.total.mean, forest: it('render:forest'), main: it('render:main'), calls: a.calls, tris: a.tris, fps: a.fps, tickMon: it('tickMon'), vrTick: it('vrTick') }; res.ablate.push(row); console.log(JSON.stringify(row)); await S.D(show); } }
    // 2c. 連畫法（BENCH=1）：同一格的場景連續畫 40 次 × 7 批取中位數（不跑遊戲邏輯、不受手部辨識干擾）→ 「送繪圖指令」的 CPU 時間，誤差比整格計時小很多
    if (process.env.BENCH) { await S.D(PIN); await S.p.waitForTimeout(500);
      await S.D(`globalThis.__bench = (sc, n) => { const R = renderer.render.__pb0 || renderer.render, a = []; const ac = renderer.autoClear; renderer.autoClear = false; for (let b = 0; b < 7; b++) { const t = performance.now(); for (let i = 0; i < n; i++) { renderer.clear(); renderer.render(sc, VR.cam); } a.push((performance.now() - t) / n); } renderer.autoClear = ac; a.sort((x, y) => x - y); renderer.info.reset(); renderer.render(sc, VR.cam); return [+a[3].toFixed(3), +a[0].toFixed(3), renderer.info.render.calls, renderer.info.render.triangles]; }; 1`);
      const rm = pick => `(() => { const a = []; ${pick}; const h = a.filter(o => o && o.parent).map(o => [o, o.parent]); for (const [o, p] of h) p.remove(o); const r = __bench(VR.scene, 40); for (const [o, p] of h) p.add(o); return JSON.stringify([...r, h.length]); })()`;
      const kids = await S.J(`VR.forest.root.children.map((o, j) => { let t = 0; o.traverse(x => { if (x.isMesh) { const g = x.geometry, c = g.index ? g.index.count : g.attributes.position.count; t += (c / 3) * (x.isInstancedMesh ? x.count : (g.isInstancedBufferGeometry ? g.instanceCount : 1)); } }); const m = o.material; return { j, light: !!o.isLight, vis: o.visible, name: o.name || '', type: o.type, mat: m ? m.type : '', tr: !!(m && m.transparent), tris: Math.round(t), inst: o.isInstancedMesh ? o.count : 0, nkids: o.children.length, fc: o.frustumCulled }; })`);
      const L = [['全部', '0'], ['拿掉怪物', 'for (const m of MON.list) { a.push(m.g); if (m.sh) a.push(m.sh); }'], ['拿掉森林的網格（燈留著）', 'for (const o of VR.forest.root.children) if (!o.isLight) a.push(o)'], ['拿掉魔法書', 'if (BOOK.g) a.push(BOOK.g)'], ['拿掉怪物＋森林網格＋魔法書', 'for (const m of MON.list) { a.push(m.g); if (m.sh) a.push(m.sh); } for (const o of VR.forest.root.children) if (!o.isLight) a.push(o); if (BOOK.g) a.push(BOOK.g)'], ['全部（再一次）', '0']];
      if (process.env.KIDS) for (const k of kids) if (!k.light && k.vis) L.push([`森林子物件 #${k.j} ${k.name || k.type}／${k.mat}${k.tr ? '／透明' : ''}／${k.tris} 三角形${k.inst ? '／' + k.inst + ' 份' : ''}`, `a.push(VR.forest.root.children[${k.j}])`]);
      L.push(['全部（第三次）', '0']);
      res.bench = { kids, rows: [] }; let base = null;
      for (const [name, pick] of L) { const r = JSON.parse(await S.D(rm(pick))); if (base == null || /^全部/.test(name)) base = r[0]; const row = { name, ms: r[0], min: r[1], calls: r[2], tris: r[3], removed: r[4], d: +(base - r[0]).toFixed(3) }; res.bench.rows.push(row); console.log(`${row.ms}ms（少 ${row.d}）｜draw ${row.calls}｜三角形 ${row.tris}｜${name}`); await S.p.waitForTimeout(250); }
      const rm2 = await S.D(`JSON.stringify(__bench(scene, 40))`); res.bench.main = JSON.parse(rm2); console.log('手／特效那一層連畫', rm2); }
    await S.thr(1); await S.p.waitForTimeout(500);
    // 3. 抓一格的 draw call
    await S.D(PIN); await S.p.waitForTimeout(500); await S.D(CAPTURE); await S.D('__FD.on = true; 1'); await S.p.waitForTimeout(400); await S.D('__FD.on = false; 1');
    const raw = await S.J('{ draws: __FD.draws, passes: __FD.passes }');
    // 只留完整的最後一格（最後一對 forest＋main）
    const P = raw.passes; let lastMain = -1; for (let i = P.length - 1; i >= 0; i--) if (P[i].name === 'main' && !P[i].nested) { lastMain = i; break; }
    let firstOfFrame = lastMain; while (firstOfFrame > 0 && !(P[firstOfFrame - 1].name === 'main' && !P[firstOfFrame - 1].nested)) firstOfFrame--;
    // 每格有幾個材質「要重新比對著色器」（getProgram：材質被標 needsUpdate、或場景的光源數變了）：同一個材質前後兩格的版本號不一樣就算一次
    { const seen = new Map(), per = {}; for (const d of raw.draws) { const k = d.muid, prev = seen.get(k), cur = d.pver + '/' + d.lsv + '/' + d.ver; if (prev != null && prev !== cur) per[d.pass] = (per[d.pass] || 0) + 1; seen.set(k, cur); } res.progChurn = { passes: P.length, changedPerPass: per, stale: raw.draws.filter(d => d.pver !== d.ver).length }; console.log('著色器重新比對', JSON.stringify(res.progChurn)); }
    res.passes = P.slice(firstOfFrame, lastMain + 1); res.draws = raw.draws.filter(d => d.pass >= firstOfFrame && d.pass <= lastMain);
    try { res.sceneStat = JSON.parse(await S.D(SCENESTAT)); } catch (e) { res.sceneStat = { err: String(e) }; }
    console.log('一格的 render 次數', res.passes.length, res.passes.map(p => `${p.name}:${p.calls} 次/${p.tris} 三角形`).join('　'));
    console.log('場景物件', JSON.stringify(res.sceneStat.forest), JSON.stringify(res.sceneStat.main));
    if (process.env.SHOT) await S.shot(process.env.SHOT);
    res.errs = S.errs.slice(0, 10);
  } finally { fs.writeFileSync(path.join(OUT, TAG + '.json'), JSON.stringify(res, null, 1)); await S.close(); }
})().catch(e => { console.error(e); process.exit(1); });
