// 殭屍模式「塞滿整條街」測試（2026-12-20；使用者：「殭屍離玩家太遠了 距離近一點，而且數量更大，要塞滿整條街道」）
//   每個畫質（預設 low,mid,high）：
//   1 數量：開場一格就鋪滿（≥ 上限 85%）；跑 20 秒維持在目標附近
//   2 距離：開場最前面的殭屍離車尾 ≤ 9 公尺；10 秒後最前面 ≤ 4 公尺、車後 15 公尺內至少 40 隻
//   3 分布：沿整條街（車尾後 3～50 公尺每 5 公尺一格都有殭屍）、橫向蓋到兩側人行道（x < -6 和 x > 6 都有）
//   4 不穿牆、不浮空、不重疊：|x| ≤ 7.7（建築正面 8.0 起）；不在路燈／消防栓／垃圾桶／廢棄車裡（穿進去 > 5 公分的 ≤ 1%）；腳底＝地面高度（路 0、人行道 0.15）；
//      中心距 < 0.25 公尺的對數 ≤ 總數 5%
//   5 補充：炸飛一大群後 3 秒內補回目標的 90%
//   6 被抓：不出手站著，幾秒被追上（血 10 → 0）——只記錄，不判定
//   7 效能（真的顯示卡 ANGLE D3D11；?sw 改用軟體繪圖）：繪製次數、三角形數、殭屍那一層的繪製次數、FPS（requestAnimationFrame 實際格數）、
//      一格成本（殭屍更新＋繪製＋等顯示卡畫完）；再用 CPU 降速 4 倍（模擬手機 CPU）量一次
//   8 頁面錯誤 0
//   截圖：街道塞滿殭屍（每個畫質一張）
// 用法：node tests/zombie-horde-test.js [low,mid,high] [截圖資料夾（選填）] [sw]
const path = require('path'), http = require('http'), fs = require('fs');
const pwPath = (() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const { chromium } = require(pwPath);
const root = path.join(__dirname, '..');
const LVS = (process.argv[2] || 'low,mid,high').split(','), SHOT = process.argv[3] || '', SW = process.argv[4] === 'sw';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm', '.bin': 'application/octet-stream', '.svg': 'image/svg+xml', '.css': 'text/css' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
const ARGS = SW ? ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] : ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist'];

srv.listen(0, async () => {
  const port = srv.address().port, b = await chromium.launch({ args: ARGS.concat(['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream']) });
  const rows = [], perf = [];
  const ok = (lv, name, cond, extra) => { rows.push({ lv, name, ok: !!cond, extra }); console.log(cond ? '✓' : '✗', lv, name, extra !== undefined ? JSON.stringify(extra) : ''); };
  for (const lv of LVS) {
    const ctx = await b.newContext({ viewport: { width: 1280, height: 720 }, serviceWorkers: 'block' });
    const pg = await ctx.newPage(), errs = []; pg.on('pageerror', e => errs.push(e.message.slice(0, 200)));
    await pg.goto(`http://127.0.0.1:${port}/index.html?sim&nofps&q=${lv}`, { waitUntil: 'load', timeout: 180000 });
    await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.dome && !!FOREST2'), null, { timeout: 300000, polling: 500 });
    const D = s => pg.evaluate(x => window.__sim.dbg(x), s);
    const tick = (n, dt = 1 / 30) => D(`(() => { for (let i = 0; i < ${n}; i++) { vrTick(${dt}); __sim.monTick(${dt}); } return __zb.st(); })()`);
    const gpu = await pg.evaluate(() => { const g = document.createElement('canvas').getContext('webgl2'), e = g && g.getExtension('WEBGL_debug_renderer_info'); return e ? g.getParameter(e.UNMASKED_RENDERER_WEBGL) : '?'; });
    // 進入（跟按鈕同一條路：ZB.want＋monSetup(true)）；測試期間關掉自動降量（量的是上限本身）
    const t0m = Date.now(), md = await D(`(async () => { await zbLoad(); const m = await zbModel(); return m ? { lv: m.lv, tris: m.tris, real: m.real, rows: m.rows } : null; })()`), loadMs = Date.now() - t0m;
    ok(lv, '0 新殭屍模型（魔紋石化殭屍）載入：這一級畫質的檔', md && md.lv === lv && md.tris > 300 && md.rows >= 59, { ...md, loadMs });
    const en = await D(`(async () => { await zbLoad(); __sim.phoneLike(true); ZB.want = true; try { __sim.vr(true); } finally { ZB.want = false; } ZB.W.setAdaptive(false); MON.hp = 1e6; vrTick(1e-4); __sim.monTick(1 / 30); return __zb.st(); })()`);
    ok(lv, '1 開場一格就鋪滿整條街（≥ 上限 85%），用的是新模型', en.on && en.alive >= en.cap * 0.85 && en.model && en.model.lv === lv, { alive: en.alive, cap: en.cap, model: en.model });
    ok(lv, '2a 開場最前面離車尾 ≤ 9 公尺', en.near !== null && en.near <= 9, { near: en.near, far: en.far });
    // 跑 10 秒
    const s10 = await tick(300);
    const dist = await D(`(() => { const a = ZB.W._a, gz = ZB.W.tailZ - 0.25, bins = new Array(10).fill(0); let near15 = 0, sideL = 0, sideR = 0;
      for (let i = 0; i < a.st.length; i++) if (a.st[i] === 1) { const d = gz - a.Z[i]; if (d < 15) near15++; const b = Math.floor((d - 3) / 5); if (b >= 0 && b < 10) bins[b]++; if (a.X[i] < -6) sideL++; if (a.X[i] > 6) sideR++; }
      return { bins, near15, sideL, sideR }; })()`);
    ok(lv, '2b 10 秒後：最前面 ≤ 4 公尺、車後 15 公尺內 ≥ 40 隻', s10.near <= 4 && dist.near15 >= 40, { near: s10.near, near15: dist.near15, alive: s10.alive });
    const an = await D(`(() => { const W = ZB.W, a = W._a; let atk = 0, near = 0; for (let i = 0; i < a.st.length; i++) if (a.st[i] === 1 && W.tailZ - 0.25 - a.Z[i] < 2.0 && Math.abs(a.X[i]) < 1.5) near++; const im = W.root.getObjectByName('zbHorde'), zf = im.geometry.attributes.zf; if (!zf) return { vat: false }; let walkF = 0, atkF = 0; for (let i = 0; i < im.count; i++) { if (!a.st[i]) continue; const f = zf.array[i]; if (f >= 0 && f < 24) walkF++; else if (f >= 25 && f < 45) atkF++; } return { vat: true, near, walkF, atkF }; })()`);
    ok(lv, '3b 動畫（烘焙貼圖）：大部分在走路那段、車尾邊的在攻擊那段', an.vat && an.walkF > 50 && (an.near === 0 || an.atkF > 0), an);
    ok(lv, '3 沿整條街分布（車尾後 3～53 公尺每 5 公尺都有）、兩側人行道都有', dist.bins.every(n => n > 0) && dist.sideL > 5 && dist.sideR > 5, dist);
    // 4 不穿牆、不浮空、不重疊
    const geo = await D(`(() => { const W = ZB.W, a = W._a, ob = W.obstacles(), P = []; let wall = 0, inObs = 0, flo = 0, n = 0;
      for (let i = 0; i < a.st.length; i++) if (a.st[i] === 1) { n++; const x = a.X[i], z = a.Z[i]; P.push([x, z]);
        if (Math.abs(x) > 7.7 + 1e-3) wall++; if (Math.abs(a.Y[i] - W.ground(x)) > 1e-3) flo++;
        for (const o of ob) if (x > o[0] + 0.05 && x < o[1] - 0.05 && z > o[2] + 0.05 && z < o[3] - 0.05) { inObs++; break; } }
      let ov = 0; for (let i = 0; i < P.length; i++) for (let j = i + 1; j < P.length; j++) { const dx = P[i][0] - P[j][0], dz = P[i][1] - P[j][1]; if (dx * dx + dz * dz < 0.0625) ov++; }
      return { n, wall, inObs, flo, ov, obs: ob.length }; })()`);
    ok(lv, '4 不穿牆（|x| ≤ 7.7）、不在障礙物裡（≤ 1%）、腳底貼地、重疊對數 ≤ 5%', geo.wall === 0 && geo.inObs <= geo.n * 0.01 && geo.flo === 0 && geo.ov <= geo.n * 0.05, geo);
    // 截圖：街道塞滿殭屍（車尾往後看）
    if (SHOT) { fs.mkdirSync(SHOT, { recursive: true }); await D(`(() => { VR.pitch = -0.12; MON.hp = MON.maxHp; vrTick(1e-4); __sim.monTick(1e-4); $('monBanner').hidden = true; return 0; })()`);
      await pg.addStyleTag({ content: '#title, #panel, #toast, #fpsHud, #monBanner { display: none !important; }' }); await pg.waitForTimeout(300); await pg.screenshot({ path: path.join(SHOT, `horde_${lv}.png`) }); }
    // 1b 跑到 20 秒：數量維持
    const s20 = await tick(300);
    ok(lv, '1b 20 秒：數量維持在目標 85% 以上', s20.alive >= s20.target * 0.85, { alive: s20.alive, target: s20.target, walk: s20.walk });
    // 5 炸飛一大群 → 3 秒內補回
    const bl = await D(`(() => { const n = ZB.W.hit((x, y, z) => (z > -25 ? 1 : 0)); return n; })()`);
    const s23 = await tick(90);
    ok(lv, '5 炸飛一大群後 3 秒內補回目標 90%', bl > 20 && s23.walk >= s23.target * 0.9, { blasted: bl, walk: s23.walk, alive: s23.alive, target: s23.target });
    // 7 效能：自己跑 rAF 迴圈（殭屍更新＋畫場景），數 4 秒的格數；另量一格成本（含等顯示卡畫完）
    // 量法：自己跑 rAF 迴圈 5 秒（前 1 秒暖機不算）：每格＝遊戲更新（vrTick＋monTick，含殭屍）＋畫場景；
    //   fps＝實際格數（上限是螢幕更新率 60）；cpuMs＝更新＋送繪圖指令的主執行緒時間；gpuMs＝顯示卡畫這一格的時間（EXT_disjoint_timer_query_webgl2，有才量）
    const measure = () => pg.evaluate(() => new Promise(res => { const D = s => window.__sim.dbg(s);
      D('(() => { MON.hp = 1e6; return 0; })()'); const gl = D('renderer.getContext()'), tq = gl.getExtension('EXT_disjoint_timer_query_webgl2'), qs = [], gpu = [];
      let t0 = 0, tw = 0, f = 0, cpu = 0;
      const step = now => { if (!tw) tw = now; const warm = now - tw < 1000; if (!warm && !t0) t0 = now;
        let q = null; if (tq && !warm) { q = gl.createQuery(); gl.beginQuery(tq.TIME_ELAPSED_EXT, q); }
        const c0 = performance.now(); D('(() => { vrTick(1 / 60); __sim.monTick(1 / 60); renderer.render(VR.scene, VR.cam); return 0; })()'); const c1 = performance.now();
        if (q) { gl.endQuery(tq.TIME_ELAPSED_EXT); qs.push(q); }
        for (let k = qs.length - 1; k >= 0; k--) { const qq = qs[k]; if (gl.getQueryParameter(qq, gl.QUERY_RESULT_AVAILABLE) && !gl.getParameter(tq.GPU_DISJOINT_EXT)) { gpu.push(gl.getQueryParameter(qq, gl.QUERY_RESULT) / 1e6); gl.deleteQuery(qq); qs.splice(k, 1); } }
        if (!warm) { cpu += c1 - c0; f++; }
        if (warm || now - t0 < 4000) { requestAnimationFrame(step); return; }
        const r = D('(() => { const s = __zb.st(); renderer.render(VR.scene, VR.cam); const i = renderer.info.render, im = ZB.W.root.children.filter(o => o.isInstancedMesh); return { calls: i.calls, tris: i.triangles, hordeCalls: im.length, hordeTris: Math.round(im.reduce((n, o) => n + o.geometry.attributes.position.count / 3 * o.count, 0)), alive: s.alive }; })()');
        gpu.sort((a, b) => a - b);
        res(Object.assign({ fps: +(f * 1000 / (now - t0)).toFixed(1), cpuMs: +(cpu / f).toFixed(2), gpuMs: gpu.length ? +gpu[gpu.length >> 1].toFixed(2) : null }, r)); };
      requestAnimationFrame(step); }));
    const p1 = await measure();
    const cdp = await ctx.newCDPSession(pg); await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
    const p4 = await measure(); await cdp.send('Emulation.setCPUThrottlingRate', { rate: 1 });
    const zb0 = await D(`(() => { ZB.W.setTarget(0); ZB.W.reset(); return 0; })()`); const p0 = await measure(); await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 }); const p04 = await measure(); await cdp.send('Emulation.setCPUThrottlingRate', { rate: 1 });   // 對照：同一個街道、0 隻殭屍
    await D(`(() => { ZB.W.setTarget(1e9); ZB.W.reset(); for (let i = 0; i < 30; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } return 0; })()`);
    const zt = await D(`(() => { const t = performance.now(); for (let i = 0; i < 60; i++) ZB.W.tick(1 / 60, { px: 0 }); return +((performance.now() - t) / 60).toFixed(3); })()`);
    perf.push({ lv, modelTris: md && md.tris, alive: p1.alive, calls: p1.calls, tris: p1.tris, hordeTris: p1.hordeTris, fps: p1.fps, cpuMs: p1.cpuMs, gpuMs: p1.gpuMs, cpu4_fps: p4.fps, cpu4_cpuMs: p4.cpuMs, zbTickMs: zt, b_calls: p0.calls, b_tris: p0.tris, b_fps: p0.fps, b_cpuMs: p0.cpuMs, b_gpuMs: p0.gpuMs, b_cpu4_fps: p04.fps, b_cpu4_cpuMs: p04.cpuMs });
    ok(lv, '7 效能（殭屍整群 2 次繪製）', p1.hordeCalls === 2, { gpu, ...p1, cpu4: { fps: p4.fps, cpuMs: p4.cpuMs }, zbTickMs: zt, base0: { calls: p0.calls, tris: p0.tris, fps: p0.fps, cpuMs: p0.cpuMs, gpuMs: p0.gpuMs, cpu4fps: p04.fps, cpu4cpuMs: p04.cpuMs } });
    // 6 不出手站著：多久被追上
    const sv = await D(`(() => { ZB.W.reset(); MON.hp = MON.maxHp; MON.over = false; let t = 0; for (; t < 180 && !MON.over; t += 1 / 30) { vrTick(1 / 30); __sim.monTick(1 / 30); } return { sec: +t.toFixed(1), over: MON.over, grabs: ZB.W.S.grabs }; })()`);
    ok(lv, '6 不出手站著被追上（記錄）', true, sv);
    ok(lv, '8 頁面錯誤 0', errs.length === 0, errs.slice(0, 5));
    await ctx.close();
  }
  await b.close(); srv.close();
  console.log('\n效能表'); console.table(perf); fs.writeFileSync(path.join(SHOT || require('os').tmpdir(), 'horde_perf.json'), JSON.stringify(perf, null, 1));
  const bad = rows.filter(r => !r.ok); console.log(`\n合計 ${rows.length} 項：通過 ${rows.length - bad.length}、未過 ${bad.length}`);
  process.exit(bad.length ? 1 : 0);
});
