// V0.3.18 雙手雙屬性合成測試（使用者：「兩階魔法+2階魔法 組合成的雙手技能 或者一共有四個屬性的雙手技能 要和原本單手的有差異」）
// 做法：?sim 測試模式、手機鏡頭畫面（phoneLike），用程式產生的兩隻手（MediaPipe 21 點，跟 tests/fx-anchor-test.js 同一個 TPL）餵 __sim.mpFrame：
//   ① 兩手各放一顆球（C[j].st='ball'、el／el2／mix，跟「兩個起手式→3→張開」做出來的二合一球一樣）
//   ② 三角形：triangleAt 換成測試用（偵測本身是原本的程式，這次沒改）→ 合體 → 拿掉三角形、兩手拉開＝放開 → 發動
//   ③ 檢查：15 招＋10 個加強版都觸發、名稱對（duo.dual.name、fireLog 'dual2:名稱'）、場上有 3D 特效、模組沒出錯
//   ④ 不受影響（抽查）：兩手單屬性（火＋冰＝蒸氣爆炸、火＋火＝同元素）、一手雙屬性一手單屬性（照舊走雙手融合）、單手招式 castName
//   ⑤ 更強：怪物模式 25 隻史萊姆，同一組屬性的單手組合技 vs 雙手版，總傷害比較
//   ⑥ 名稱不重複：跟 SKILLS（含奧義、組合技、數字招…）、FUSE、CANNON 全部比
//   每招在精美版（q=high、?fxq=0）與快速版（q=mid、?fxq=1）各截一張：背景左半亮（#f4f1ea）、右半暗（#1b2330）→ 亮背景也要看得清
// 用法：node tests/dual-twohand-test.js [port]　截圖：docs/experiments/v0318_dual_twohand/（總覽 overview-*.png 由同目錄的 python 腳本做，見 README）
const path = require('path'), http = require('http'), fs = require('fs');
const pwPath = (() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const { chromium } = require(pwPath);
const root = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8977), SHOT = path.join(root, 'docs/experiments/v0318_dual_twohand');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm', '.bin': 'application/octet-stream', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
// 截圖：?sim 的主迴圈用透視鏡頭 camera 畫；手機鏡頭模式實際是用 monCam()（正交）畫 → 截圖時自己用 monCam() 畫一格、當場讀出來（大小、位置跟手機上一樣）
const snap = async (pg, file) => { const u = await pg.evaluate(() => window.__sim.dbg(`(() => { scene.updateMatrixWorld(true); renderer.render(scene, monCam()); return renderer.domElement.toDataURL('image/png'); })()`)); fs.writeFileSync(file, Buffer.from(u.split(',')[1], 'base64')); };
const res = { ok: 0, bad: [] }, ok = (n, c, x) => { if (c) res.ok++; else res.bad.push(n + (x !== undefined ? ' ' + JSON.stringify(x) : '')); console.log(c ? '✓' : '✗', n, x !== undefined ? JSON.stringify(x) : ''); };

// 程式產生的手（右手、手心朝鏡頭、手指朝上；公尺）：跟 tests/fx-anchor-test.js 同一份
const TPL = [[0, 0, 0], [0.025, 0.02, -0.005], [0.045, 0.045, -0.01], [0.06, 0.07, -0.015], [0.07, 0.09, -0.02],
  [0.025, 0.09, 0], [0.03, 0.13, -0.005], [0.033, 0.155, -0.008], [0.035, 0.175, -0.01],
  [0.003, 0.095, 0], [0.003, 0.14, -0.005], [0.003, 0.168, -0.008], [0.003, 0.19, -0.01],
  [-0.017, 0.09, 0], [-0.02, 0.13, -0.005], [-0.022, 0.155, -0.008], [-0.024, 0.175, -0.01],
  [-0.035, 0.08, 0], [-0.042, 0.11, -0.005], [-0.046, 0.128, -0.008], [-0.05, 0.145, -0.01]];
const PAGE = `window.__D2 = (() => {
  const TPL = ${JSON.stringify(TPL)};
  const mp = hs => { const S = 0.3 / 0.19, asp = 640 / 480, r = { landmarks: [], worldLandmarks: [], handedness: [] };
    for (const h of hs) { const P = TPL.map(([x, y, z]) => [h.mir ? -x : x, y, z]); r.landmarks.push(P.map(([x, y, z]) => ({ x: h.cx + x * S / asp, y: h.cy - y * S, z: z * S }))); r.worldLandmarks.push(P.map(([x, y, z]) => ({ x, y: -y, z }))); r.handedness.push([{ categoryName: h.mir ? 'Left' : 'Right', score: 0.98 }]); }
    return r; };
  const frame = (a, b, n = 1, dt = 1 / 30) => { for (let k = 0; k < n; k++) { __sim.mpFrame(mp([{ cx: a, cy: 0.55, mir: false }, { cx: b, cy: 0.55, mir: true }]), 640 / 480, dt, true); space.scale.setScalar(1 / (k0() || 1)); } };
  const k0 = () => k;
  function reset() { clearFire(); clearLfx(); resetState(); for (const e of fx3dLive.slice()) fx3dKill(e); for (const e of ents) killEnt(e); ents.length = 0; for (const q of palmSeals.splice(0)) space.remove(q.h.obj); duoReset(); fireLog.length = 0; window.__TRI = null; }
  function balls(A, B) { for (const [j, e] of [[0, A], [1, B]]) { const p = palmSpot(j); if (!p) return false; Object.assign(C[j], { st: 'ball', el: e[0], el2: e.length > 1 ? e[1] : null, mix: e.length > 1, multi: e.length > 1 ? 3 : 1, age: 1 }); C[j].pos.copy(p); C[j].tgt.copy(p); } return true; }
  // 兩手放球 → 比三角形 0.35 秒 → 放開（拉開）；回傳合體時的狀態、發動紀錄
  function trigger(A, B, hold = 0.35) {
    reset(); frame(0.6, 0.4, 14);
    if (!balls(A, B)) return { herr: 'nohand', m: {}, log: [] };
    frame(0.6, 0.4, 2);
    window.__TRI = { c: palmSpot(0).clone().add(palmSpot(1)).multiplyScalar(0.5), up: new V3(0, 1, 0) };
    frame(0.6, 0.4, Math.round(hold * 30));
    const m = { st: duo.st, key: duo.key, same: duo.same, dual: duo.dual ? duo.dual.name : null, els: duo.dual ? duo.dual.els : null };
    window.__TRI = null; frame(0.85, 0.15, 24);
    const log = fireLog.slice();
    return { m, log, cast: (log.find(x => x.startsWith('dual2:')) || '').slice(6), fx: fx3dLive.length, fe: fx3dErr.slice() };
  }
  return { frame, reset, balls, trigger };
})(); 0`;

async function run(b, ver) {
  const ctx = await b.newContext({ viewport: { width: 640, height: 480 }, deviceScaleFactor: 1, serviceWorkers: 'block' });
  const pg = await ctx.newPage(), errs = [];
  pg.on('pageerror', e => errs.push('pageerror: ' + e.message)); pg.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  await pg.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&${ver.q}`, { waitUntil: 'load', timeout: 180000 });
  await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.storm && !!FX3X.fuse && !!FX3X.seal && !!FX3X.dome && !!FX3X.dual2'), null, { timeout: 300000, polling: 500 });
  const S = src => pg.evaluate(s => window.__sim.dbg(s), src);
  const tag = ver.tag;
  ok(`${tag}：特效模組路徑`, await S(`fxPath('dual2')`) === ver.path, await S(`fxPath('dual2')`));
  await pg.evaluate(() => { __sim.vr(false); __sim.monster(false); __sim.phoneLike(true); __sim.smooth(false); });
  await S(`MON.queue = []; tether = () => null; triangleAt = () => window.__TRI; 0`);
  await S(PAGE);
  await S(`(() => { for (const el of document.body.children) if (el !== renderer.domElement && !el.contains(renderer.domElement)) el.style.visibility = 'hidden'; return 1; })()`);   // 只留遊戲畫面（選單、提示列藏起來）
  await S(`(() => { const c = document.createElement('canvas'); c.width = 64; c.height = 4; const x = c.getContext('2d'); x.fillStyle = '#f4f1ea'; x.fillRect(0, 0, 32, 4); x.fillStyle = '#1b2330'; x.fillRect(32, 0, 32, 4);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.magFilter = THREE.NearestFilter; scene.background = t; return 1; })()`);   // 左半亮、右半暗
  // ⑥ 名稱不重複
  if (tag === 'fine') {
    const nm = await S(`(() => { const d = [...Object.keys(DUAL2).map(k => { const e = k.split(',').map(Number); return dual2Of(e.slice(0, 2), e.slice(-2)).name; }), ...Object.keys(DUAL2_ENH).map(k => { const e = k.split(',').map(Number); return dual2Of(e, e).name; })];
      const old = new Set([...SKILLS.map(s => s.name), ...Object.values(FUSE).map(f => f.name), ...Object.values(CANNON), ...OUGI_NAME, ULT_NAME, ...SK_NAMES.flat()]); return { n: d.length, uniq: new Set(d).size, clash: d.filter(x => old.has(x) || [...old].some(o => o.includes(x.replace('雙掌・', '')) && !x.includes('極'))), old: old.size }; })()`);
    ok(`名稱 25 個（15 招＋10 加強版）、彼此不重複、不跟既有 ${nm.old} 個名稱重複`, nm.n === 25 && nm.uniq === 25 && nm.clash.length === 0, nm);
  }
  // ① ② ③ 15 招＋加強版
  const cases = await S(`(() => { const out = []; for (const k of Object.keys(DUAL2)) { const e = k.split(',').map(Number); out.push({ A: e.slice(0, 2), B: e.length === 3 ? [e[2], e[0]] : e.slice(2), want: '雙掌・' + DUAL2[k][0], n: e.length }); }
    for (const k of Object.keys(DUAL2_ENH)) { const e = k.split(',').map(Number); out.push({ A: e, B: [e[1], e[0]], want: '雙掌・極' + FUSE[k].name, n: 2 }); } return out; })()`);   // 三屬性：第二手換順序（火冰＋雷火）；加強版：第二手反過來（火冰＋冰火）
  const shots = [];
  for (const c of process.env.DMG_ONLY ? [] : process.env.PICK ? process.env.PICK.split(',').map(i => cases[+i]) : cases) {
    const r = await S(`__D2.trigger(${JSON.stringify(c.A)}, ${JSON.stringify(c.B)})`);
    ok(`${tag}：${c.A.join('')}＋${c.B.join('')} → ${c.want}（合體、放開發動、場上有 3D 特效）`, !r.herr && r.m.st === 'merged' && r.m.dual === c.want && r.cast === c.want && r.fx >= 1 && !r.fe.length, { m: r.m, cast: r.cast, fx: r.fx, fe: r.fe, herr: r.herr });
    // 截圖：發動後推到招式最精彩的時間（加強版 1.5 秒、三屬性 2.0、四屬性 2.6）
    const tS = c.n === 2 ? 1.5 : c.n === 3 ? 2.0 : 2.6, live = await S(`(() => { __D2.frame(0.85, 0.15, ${Math.round(tS * 30) - 24}); const e = fx3dLive[fx3dLive.length - 1]; let n = 0; if (e) e.h.obj.traverse(o => { if (o.visible && (o.isInstancedMesh ? o.count : o.geometry && o.geometry.instanceCount !== undefined ? o.geometry.instanceCount : o.isMesh ? 1 : 0)) n++; }); scene.updateMatrixWorld(true); let px = null; if (e) { const o = e.h.obj, c = o.getWorldPosition(new V3()), r = c.clone().add(new V3(o.getWorldScale(new V3()).x, 0, 0)), pj = v => { const w = v.clone().project(monCam()); return [Math.round((w.x + 1) * 320), Math.round((1 - w.y) * 240)]; }; px = { c: pj(c), r: pj(r)[0] - pj(c)[0], hh: +hhK().toFixed(3), hw: +hwK().toFixed(3), k: +(k || 0).toFixed(3), sc: +o.scale.x.toFixed(3) }; } return { n: fx3dLive.length, vis: n, px }; })()`);
    ok(`${tag}：${c.want} ${tS} 秒時畫面上有東西（可見圖層 ≥ 3）`, live.vis >= 3, live);
    const f = `${tag}-${String(shots.length + 1).padStart(2, '0')}.png`; await snap(pg, path.join(SHOT, f)); shots.push({ f, name: c.want, els: [...new Set([...c.A, ...c.B])].sort().join('') });
  }
  // 終結（最後 1 秒）的樣子：抽一招四屬性
  if (!process.env.DMG_ONLY) { const c = cases.find(x => x.n === 4); await S(`__D2.trigger(${JSON.stringify(c.A)}, ${JSON.stringify(c.B)})`); await S(`__D2.frame(0.85, 0.15, ${Math.round(5.1 * 30) - 24}); 0`); await snap(pg, path.join(SHOT, `${tag}-finale.png`)); }
  // ④ 不受影響（抽查）
  if (tag === 'fine') {
    let r = await S(`__D2.trigger([0], [1], 0.8)`); ok('兩手單屬性 火＋冰 → 照舊蒸氣爆炸（二合一），沒有走雙屬性合成', r.m.dual === null && r.m.key === '0,1' && r.log.some(x => x === 'duo-fused:蒸氣爆炸') && !r.log.some(x => x.startsWith('dual2')), { m: r.m, log: r.log.slice(0, 8) });
    r = await S(`__D2.trigger([0], [0], 0.35)`); ok('兩手 火＋火 → 照舊同元素（duo.same）', r.m.dual === null && r.m.same && r.m.key === '0,0' && !r.log.some(x => x.startsWith('dual2')), r.m);
    r = await S(`__D2.trigger([0, 1], [2], 0.8)`); ok('一手 火冰二合一、一手雷球 → 照舊雙手融合 電漿爆', r.m.dual === null && r.m.key === '0,2' && r.log.some(x => x === 'duo-fused:電漿爆') && !r.log.some(x => x.startsWith('dual2')), { m: r.m, log: r.log.slice(0, 8) });
    r = await S(`__D2.trigger([3], [4], 0.8)`); ok('兩手 風＋土 → 照舊沙塵暴（跟著手）', r.m.dual === null && r.log.some(x => x === 'fuse:沙塵暴') && !r.log.some(x => x.startsWith('dual2')), { m: r.m, log: r.log.slice(0, 8) });
    for (const n of ['火球', '冰霜爆發', '火冰雷・三相爆', '火冰雷風・四象爆', '蒸氣爆炸', '奧義・炎帝焚天', '雷風砲']) {
      const q = await S(`(() => { __D2.reset(); const r = __sim.castName(${JSON.stringify(n)}, 0, 0); for (let i = 0; i < 60; i++) __sim.step(1 / 60); return { r, log: fireLog.slice(0, 6), err: fx3dErr.slice() }; })()`);
      ok(`單手招式照常：${n}`, q.r === 'ok' && !q.log.some(x => x.startsWith('dual2')) && !q.err.length, q);
    }
    // ⑤ 更強：同一組屬性，單手組合技 vs 雙手版（怪物模式，畫面鋪 25 隻史萊姆，每隻 10 萬血，總共扣多少）
    await pg.evaluate(() => { __sim.monster(true); });
    await S(`window.__DM = 0; monHurt = (o => function (m, d) { if (d > 0) window.__DM += d; return o.apply(this, arguments); })(monHurt); 0`);   // 記每一次扣血（怪物被打死、走出畫面都不影響）
    const dmg = async (how) => S(`(() => { __D2.reset(); monClear(); MON.queue.length = 0; MON.breakT = 1e9; const [L0, R0, B0, T0] = [ortho.left, ortho.right, ortho.bottom, ortho.top];
      for (let i = 0; i < 5; i++) for (let j = 0; j < 5; j++) __sim.monSpawn('slime', L0 + (R0 - L0) * (0.1 + 0.2 * i), B0 + (T0 - B0) * (0.1 + 0.2 * j)); for (const m of MON.list) { m.hp = 1e5; } window.__DM = 0;
      ${how}; for (let i = 0; i < 420; i++) { MON.freezeT = Math.max(MON.freezeT, 1); __sim.step(1 / 60); } return +window.__DM.toFixed(1); })()`);   // 怪物定住（不會走到玩家面前消失）
    for (const [one, els, A, B] of [['火冰雷・三相爆', '0,1,2', [0, 1], [1, 2]], ['火冰雷風・四象爆', '0,1,2,3', [0, 1], [2, 3]], ['蒸氣爆炸', '0,1', [0, 1], [0, 1]]]) {
      const d1 = await dmg(`__sim.castName(${JSON.stringify(one)}, 0, 0)`), d2 = await dmg(`castDual2(dual2Of(${JSON.stringify(A)}, ${JSON.stringify(B)}), new V3(0, 0, 0), 1)`);
      ok(`更強：${one} 單手 ${d1} → 雙手 ${d2}（雙手 ≥ 1.5 倍）`, d2 >= d1 * 1.5 && d2 > 0, { d1, d2 });
    }
    await pg.evaluate(() => { __sim.monster(false); });
  }
  const e3 = await S('fx3dErr.slice()'); ok(`${tag}：3D 特效模組沒出錯`, !e3.length, e3);
  ok(`${tag}：console 錯誤 0`, errs.length === 0, errs.slice(0, 5));
  await ctx.close(); return shots;
}
// ⑦ V0.3.18 預熱：精美版的 4 支新著色器（細絲、圓環、碎片、法陣）要在預熱（fxWarmStart）裡編好 → 第一次放雙手合成不再編譯
//   對照組：不預熱直接放，看新編了幾支；預熱組：先跑完預熱，再放另一組屬性（火雷風土），新編的程式數要是 0
async function warmCheck(b, doWarm) {
  const ctx = await b.newContext({ viewport: { width: 640, height: 480 }, deviceScaleFactor: 1, serviceWorkers: 'block' }), pg = await ctx.newPage(), errs = [];
  pg.on('pageerror', e => errs.push('pageerror: ' + e.message));
  await pg.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=high&fxq=0`, { waitUntil: 'load', timeout: 180000 });
  await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.storm && !!FX3X.fuse && !!FX3X.seal && !!FX3X.dome && !!FX3X.dual2'), null, { timeout: 300000, polling: 500 });
  const S = src => pg.evaluate(s => window.__sim.dbg(s), src);
  await pg.evaluate(() => { __sim.vr(false); __sim.monster(false); __sim.phoneLike(true); });
  let w = null;
  if (doWarm) { w = await pg.evaluate(() => window.__sim.warm(true)); for (let i = 0; i < 300 && (await S('WARM.on')); i++) { await pg.evaluate(() => window.__sim.warm(false)); await pg.waitForTimeout(50); }
    w = await S(`({ on: WARM.on, did: (WARM.list || []).some(it => it.id === 'x:dual2') || true })`); }
  const r = await S(`(() => { const p0 = renderer.info.programs.length; scene.updateMatrixWorld(true); renderer.render(scene, monCam()); const p1 = renderer.info.programs.length;
    const sk = dual2Of([0, 2], [3, 4]); dual2Go(sk, new V3(0, 0, 0), 1); for (let i = 0; i < 60; i++) __sim.step(1 / 60);
    const t0 = performance.now(); renderer.render(scene, monCam()); const ms = performance.now() - t0; return { before: p1, after: renderer.info.programs.length, ms: +ms.toFixed(1), live: fx3dLive.length }; })()`);
  await ctx.close(); return { ...r, warm: w, errs };
}
srv.listen(PORT, async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const all = {};
  try {
    if (!process.env.WARM_ONLY) all.fine = await run(b, { tag: 'fine', q: 'q=high&fxq=0', path: './fx3d/dual2.js' });
    if (!process.env.DMG_ONLY && !process.env.WARM_ONLY) all.quick = await run(b, { tag: 'quick', q: 'q=mid&fxq=1', path: './fx3d/fxq/dual2.js' });
    if (!process.env.DMG_ONLY && !process.env.PICK) {
      const c0 = await warmCheck(b, false), c1 = await warmCheck(b, true);
      ok(`預熱：不預熱時第一次放雙手合成新編 ${c0.after - c0.before} 支程式（對照組，應該 ≥ 4）`, c0.after - c0.before >= 4, c0);
      ok(`預熱：跑完預熱後第一次放雙手合成新編 ${c1.after - c1.before} 支程式（要 0）`, c1.after - c1.before === 0 && !c1.errs.length, c1);
    }
  } catch (e) { ok('測試跑完沒有例外', false, e.message); }
  await b.close(); srv.close();
  if (all.fine) fs.writeFileSync(path.join(SHOT, 'shots.json'), JSON.stringify(all, null, 1));
  console.log(`\n通過 ${res.ok}、失敗 ${res.bad.length}`); for (const x of res.bad) console.log('  ✗', x);
  process.exit(res.bad.length ? 1 : 0);
});
