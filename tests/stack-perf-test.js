// 連印疊陣（2026-12-11）效能：真的按森林模式（假鏡頭），預熱＋背景編譯做完後，第一次「疊 1→5 層法陣、再放神階招」那幾秒的最長單格時間
//   舊版沒有疊陣（STACK 不存在）：只放同一招，當對照
// 用法：node tests/stack-perf-test.js [遊戲資料夾] [port] [vrBtn|arFlat]   環境變數 GPU=1
const http = require('http'), fs = require('fs'), path = require('path'); const { chromium } = require('playwright');
const ROOT = process.argv[2] || path.join(__dirname, '..'), PORT = +(process.argv[3] || 8964), BTN = process.argv[4] || 'vrBtn';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webmanifest': 'application/manifest+json' };
http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/') || f.endsWith(path.sep)) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = (process.env.GPU ? ['--use-angle=vulkan', '--enable-features=Vulkan', '--enable-gpu'] : ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']).concat(['--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream']);
(async () => {
  const b = await chromium.launch({ args: ARGS });
  const ctx = await b.newContext({ viewport: { width: 360, height: 640 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36' });
  const p = await ctx.newPage(), errs = []; p.on('pageerror', e => errs.push('PE ' + e.message));
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim`, { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await p.waitForTimeout(3000);
  if (/^ar(VR|Flat)$/.test(BTN)) { await p.click('#arBtn'); await p.waitForTimeout(300); } await p.click('#' + BTN);
  await p.waitForFunction(() => __sim.dbg('mode') === 'phone', null, { timeout: 300000 });
  await p.waitForFunction(() => !__sim.dbg('WARM.on') && !(__sim.dbg('WARM.bg.length + WARM.cq1.length')), null, { timeout: 900000, polling: 200 });
  await p.evaluate(() => __sim.dbg('MON.breakT = 1e9; MON.queue.length = 0; monClear(); NEWBIE.on && newbieEnd(false); 0'));
  await p.waitForTimeout(2500);
  const R = await p.evaluate(async () => { const D = __sim.dbg, fr = [], has = D('typeof STACK === "object"'), progs0 = D('renderer.info.programs.length');
    let on = true, lt = performance.now(); const f = () => { const n = performance.now(); fr.push(n - lt); lt = n; if (on) requestAnimationFrame(f); }; requestAnimationFrame(f);
    const W = ms => new Promise(r => setTimeout(r, ms)); await W(600); const base = fr.length;
    const name = D('(SKILLS.find(s => s.el === 1 && /神/.test(s.name) && s.kind === "pillar") || SKILLS.find(s => /神/.test(s.name))).name');
    if (has) for (let n = 1; n <= 5; n++) { D(`(() => { const p = MON.vr && VR.cam ? space.worldToLocal(VR.cam.localToWorld(new V3(0.05, -0.05, -0.7))) : new V3(0.02, 0, 0), q = MON.vr && VR.cam ? space.worldToLocal(VR.cam.localToWorld(new V3(0.17, -0.05, -0.7))) : new V3(0.1, 0, 0); STACK.force = { i: 0, el: 1, n: ${n}, p, d: p.distanceTo(q) }; })()`); await W(300); }
    else await W(1500);
    const before = fr.slice(base); const c0 = fr.length; if (has) D('STACK.force = null');
    const r = __sim.castName(name, 0, 0); await W(2500); on = false;
    const cast = fr.slice(c0), all = fr.slice(base);
    return { has, name, r, layersMax: Math.round(Math.max(0, ...before)), castMax: Math.round(Math.max(0, ...cast)), allMax: Math.round(Math.max(0, ...all)), over50: all.filter(x => x > 50).length, frames: all.length, p50: Math.round(all.slice().sort((a, b) => a - b)[all.length >> 1]), newProgs: D('renderer.info.programs.length') - progs0 }; });
  console.log(JSON.stringify({ BTN, ...R, errs: errs.slice(0, 5) }, null, 1));
  await b.close(); process.exit(0);
})();
