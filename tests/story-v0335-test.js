// V0.3.35 劇情：① 全程沒有要玩家拔劍的步驟 ② 冰鎮酒瓶那一段看得到木箱上的七瓶酒 ③ 城門冰封由下往上長、長完是塞滿門的大冰塊
// 用法：node tests/story-v0335-test.js [port] [畫質 low]    截圖存 docs/experiments/story_v0335/<畫質>-*.png；環境變數 OLD=1 用 git HEAD 的版本拍對照（不檢查）
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8991), LV = process.argv[3] || 'low', SHOT = path.join(ROOT, 'docs/experiments/story_v0335'), OLD = !!process.env.OLD, TAG = (OLD ? 'before-' : '') + LV;
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.wasm': 'application/wasm', '.ktx2': 'image/ktx2' };
const OLDF = {}; if (OLD) for (const f of ['index.html', 'fx3d/town.js']) OLDF['/' + f] = require('child_process').execSync('git show HEAD:' + f, { cwd: ROOT, maxBuffer: 1 << 27 });
const srv = http.createServer((q, r) => { const u = q.url.split('?')[0]; if (OLDF[u]) { r.writeHead(200, { 'Content-Type': MIME[path.extname(u)] }); r.end(OLDF[u]); return; } fs.readFile(path.join(ROOT, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(u)] || 'application/octet-stream', 'Cache-Control': 'no-cache' }); r.end(d); }); }).listen(PORT);
const res = { ok: [], bad: [] }, ok = (name, cond, extra) => { if (OLD) return; (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };
const D = (p, src) => p.evaluate(s => window.__sim.dbg(s), src);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] }), errs = [];
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, serviceWorkers: 'block' }), p = await ctx.newPage();
  p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0, 200))); p.on('console', m => { if (m.type() === 'error' && !/^INFO: |favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=${LV}`, { waitUntil: 'load', timeout: 180000 });
  await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 300000, polling: 500 });
  await p.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); });
  await p.evaluate(() => __sim.story('start'));
  for (let k = 0; k < 240; k++) { if (await D(p, '!!(STORY.on && STORY.town && STORY.town.ready !== false)')) break; await p.waitForTimeout(500); }
  // ① 步驟表
  const steps = await D(p, 'STORY.steps.map(s => ({ k: s.k, fx: s.fx || s.f || "", t: s.t || "" }))');
  ok('① 劇情步驟裡沒有拔劍（k＝draw）', !steps.some(s => s.k === 'draw'), steps.filter(s => s.k === 'draw'));
  ok('① 步驟總數跟以前一樣 57（存檔的進度編號不會跑掉）', steps.length === 57, steps.length);
  ok('① 枯木還是會被劈開（fx log）、第三幕有轉身面向森林（turn）', steps.some(s => s.k === 'fx' && s.fx === 'log') && steps.some(s => s.k === 'turn'));
  ok('① 台詞、提示沒有要玩家拿劍的字眼', !steps.some(s => /拔劍|一劍|收起符文劍|拿著劍/.test(s.t)), steps.filter(s => /劍/.test(s.t)).map(s => s.t.slice(0, 30)));
  const hide = () => p.evaluate(() => { for (const e of document.body.children) if (e.id !== 'c' && e.tagName !== 'SCRIPT') e.style.visibility = 'hidden'; });
  const tick = async (n, dt = 1 / 30) => { for (let k = 0; k < n; k++) await p.evaluate(dt => { __sim.step(dt); __sim.dbg(`vrTick(${dt}); 0`); }, dt); };
  const waitGlb = async () => { for (let k = 0; k < 80; k++) { if (await D(p, `(() => { let n = 0; STORY.town.root.traverse(o => { if (o.isMesh) n++; }); return n > 50; })()`)) break; await p.waitForTimeout(500); } await p.waitForTimeout(2500); };
  // ② 冰鎮酒瓶
  const iF = steps.findIndex(s => s.k === 'task' && s.fx === 'frost'); await D(p, `stRestore({ i: ${iF}, rew: 0, age: 24 }); if (STORY.i !== ${iF}) stGo(${iF}); 0`); await waitGlb(); await tick(90); await hide();
  const bot = await D(p, `(() => { const T = STORY.town.root; T.updateMatrixWorld(true); let grp = null; T.traverse(o => { if (!grp && o.isGroup && Math.abs(o.position.x - 116.5) < 0.01 && Math.abs(o.position.z + 2.6) < 0.01 && o.children.length >= 7) grp = o; });
    if (!grp) return { found: false }; const bs = grp.children.filter(c => c.isGroup), cam = VR.cam; cam.updateMatrixWorld(true);
    const scr = bs.map(c => { const v = c.getWorldPosition(new THREE.Vector3()); v.y += 0.2; v.project(cam); return [+v.x.toFixed(2), +v.y.toFixed(2), v.z < 1]; });
    // 箱頂高度：往下射線（木箱可能是 glb 的或程式的）
    const r = new THREE.Raycaster(new THREE.Vector3(116.5, 2, -2.6).applyMatrix4(T.matrixWorld), new THREE.Vector3(0, -1, 0), 0, 3); r.camera = cam; const hits = r.intersectObject(T, true).filter(h => { let q = h.object; for (; q; q = q.parent) if (q === grp) return false; return h.object.visible; });
    const top = hits[0] ? hits[0].point.y : null, by = grp.getWorldPosition(new THREE.Vector3()).y;
    return { found: true, n: bs.length, inScene: !!grp.parent, vis: grp.visible, scr, top: top != null ? +top.toFixed(3) : null, by: +by.toFixed(3) }; })()`);
  ok('② 木箱上有七瓶酒、有加進場景', bot.found && bot.n === 7 && bot.inScene && bot.vis, bot);
  if (bot.found) { ok('② 七瓶都在畫面裡（鏡頭轉向酒瓶之後）', bot.scr.every(s => s[2] && Math.abs(s[0]) < 0.95 && Math.abs(s[1]) < 0.95), bot.scr);
    if (bot.top > 0.3) ok('② 瓶底站在箱頂上（插進 0～3 cm，不懸空）', bot.top - bot.by >= -0.001 && bot.top - bot.by < 0.03, { 箱頂: bot.top, 瓶底: bot.by }); else console.log('  （箱頂高度射線量不到，以截圖為準）', bot.top, bot.by); }
  await p.screenshot({ path: path.join(SHOT, `${TAG}-bottles.png`) });
  if (!OLD) { await D(p, 'STORY.town.fx("frost"); 0'); await tick(45); await p.waitForTimeout(1300); await tick(5); await p.screenshot({ path: path.join(SHOT, `${TAG}-bottles-frost.png`) }); }
  // ③ 城門冰封
  const iC = steps.findIndex(s => s.k === 'chain'); await D(p, `stRestore({ i: ${iC}, rew: 0, age: 24 }); if (STORY.i !== ${iC}) stGo(${iC}); 0`);
  for (let k = 0; k < 120; k++) { if (await D(p, '!!(STORY.gate && STORY.gate.ice)')) break; await p.waitForTimeout(500); } await p.waitForTimeout(2500); await tick(30); await hide();
  await D(p, 'BOOK.on = false; if (BOOK.g) BOOK.g.visible = false; 0');
  const iceInfo = `(() => { const G = STORY.gate.root; G.updateMatrixWorld(true); let ice = null; G.traverse(o => { if (!ice && o.isGroup && o.children.length === 2 && o.children.every(c => c.isGroup && c.children.length > 10)) ice = o; });
    if (!ice) return null; let n = 0, top = 0, big = 0; const bx = new THREE.Box3(), v = new THREE.Vector3();
    ice.traverse(o => { if (!o.isMesh || !o.visible) return; let p = o, vis = true; for (; p && p !== ice; p = p.parent) if (!p.visible) vis = false; if (!vis) return; bx.setFromObject(o); const sz = bx.getSize(v); if (Math.max(sz.x, sz.y, sz.z) < 0.05) return; n++; top = Math.max(top, bx.max.y); if (Math.max(sz.x, sz.y, sz.z) > 2) big++; });
    return { st: STORY.gate.ice.state, n, top: +top.toFixed(2), big }; })()`;
  await p.screenshot({ path: path.join(SHOT, `${TAG}-gate-0.png`) });
  await D(p, 'globalThis.__gu = STORY.gate.update; STORY.gate.update = () => {}; STORY.gate.ice.grow(); 0');   // 遊戲自己的每格更新先停掉，測試自己一格一格推（時間才準）
  const seq = [];
  for (const [t, nm] of [[0.5, '1'], [0.7, '2'], [0.8, '3'], [1.0, '4']])   /* 累計 0.5、1.2、2.0、3.0 秒 */ { await p.evaluate(t => { for (let k = 0; k < Math.round(t * 30); k++) __sim.dbg('__gu(1 / 30, null); 0'); }, t); await p.waitForTimeout(400); seq.push(await D(p, iceInfo)); await p.screenshot({ path: path.join(SHOT, `${TAG}-gate-${nm}.png`) }); }
  console.log('冰封過程', JSON.stringify(seq));
  if (seq[0]) { ok('③ 冰由下往上：每一張看得到的冰塊變多、最高點變高', seq[0].n < seq[1].n && seq[1].n < seq[3].n && seq[0].top < seq[1].top && seq[1].top <= seq[2].top + 0.01, seq.map(s => [s.n, s.top]));
    ok('③ 0.5 秒時冰還在下半部（最高 < 5 m）', seq[0].top < 5, seq[0].top);
    ok('③ 長完：狀態 on、冰頂超過門楣（> 7 m）、超過 2 m 的大冰塊 ≥ 20 塊', seq[3].st === 'on' && seq[3].top > 7 && seq[3].big >= 20, seq[3]); }
  else ok('③ 找得到冰', false);
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  fs.writeFileSync(path.join(SHOT, `result-${TAG}.json`), JSON.stringify({ when: new Date().toISOString(), lv: LV, bot, seq, ok: res.ok.length, bad: res.bad }, null, 1));
  console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
