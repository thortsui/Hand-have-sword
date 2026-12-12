// swap-v1 效能：真的按模式按鈕進去（森林 vrBtn／鏡頭打怪 arFlat），預熱＋背景編譯做完後，
//   一次生 15 種怪（每種 2 隻）讓它們照 AI 動 6 秒：每格時間 p50、最慢一格、>50ms 格數、這段期間多編了幾支著色器（newProgs）、draw call／三角形
// 量法照 tests/stack-perf-test.js。用法：node monswap-perf.js <遊戲資料夾> <port> <vrBtn|arFlat>   環境變數 GPU=1
const http = require('http'), fs = require('fs'), path = require('path'); const { chromium } = require('playwright');
const ROOT = process.argv[2], PORT = +(process.argv[3] || 8964), BTN = process.argv[4] || 'vrBtn';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webmanifest': 'application/manifest+json' };
http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/') || f.endsWith(path.sep)) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = (process.env.GPU ? ['--use-angle=vulkan', '--enable-features=Vulkan', '--enable-gpu'] : ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']).concat(['--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream']);
(async () => {
  const b = await chromium.launch({ args: ARGS });
  const ctx = await b.newContext({ viewport: { width: 360, height: 640 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36' });
  const p = await ctx.newPage(), errs = []; p.on('pageerror', e => errs.push('PE ' + e.message)); p.on('console', m => { if (m.type() === 'error') errs.push('CE ' + m.text().slice(0, 160)); });
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim`, { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await p.waitForTimeout(3000);
  if (/^ar(VR|Flat)$/.test(BTN)) { await p.click('#arBtn'); await p.waitForTimeout(300); } await p.click('#' + BTN);
  await p.waitForFunction(() => __sim.dbg('mode') === 'phone', null, { timeout: 300000 });
  await p.waitForFunction(() => !__sim.dbg('WARM.on') && !(__sim.dbg('WARM.bg.length + WARM.cq1.length')), null, { timeout: 900000, polling: 200 });
  await p.waitForFunction(() => __sim.dbg('GLBMON && GLBMON.TYPES.every(t => GLBMON.has(t))'), null, { timeout: 300000, polling: 500 });
  await p.evaluate(() => __sim.dbg('MON.breakT = 1e9; MON.queue.length = 0; monClear(); NEWBIE.on && newbieEnd(false); MON.hp = MON.maxHp = 1e6; 0'));
  await p.waitForTimeout(2500);
  const R = await p.evaluate(async () => { const D = __sim.dbg, fr = [], progs0 = D('renderer.info.programs.length');
    let on = true, lt = performance.now(); const f = () => { const n = performance.now(); fr.push(n - lt); lt = n; if (on) requestAnimationFrame(f); }; requestAnimationFrame(f);
    const W = ms => new Promise(r => setTimeout(r, ms)); await W(800); const base = fr.length;
    const idle = fr.slice(0, base);
    D(`MON.packing = true; for (const t of GLBMON.TYPES) for (let k = 0; k < 2; k++) { try { const m = monSpawn(t); if (m && m.w && MON.vr) { const i = MON.list.length; m.w.x = VR.px + ((i % 10) - 4.5) * 2.2; m.w.z = VR.pz - 9 - Math.floor(i / 10) * 4; } } catch (e) { console.error('spawn ' + t + ' ' + e.message); } } MON.packing = false; 0`);
    const c0 = fr.length; await W(1500); const spawnWin = fr.slice(c0); const s0 = fr.length; await W(6000); on = false;
    const run = fr.slice(s0), all = fr.slice(base), srt = a => a.slice().sort((x, y) => x - y);
    return { n: D('MON.list.length'), idleP50: Math.round(srt(idle)[idle.length >> 1] || 0), spawnMax: Math.round(Math.max(0, ...spawnWin)), p50: Math.round(srt(run)[run.length >> 1]), p90: Math.round(srt(run)[Math.floor(run.length * 0.9)]), max: Math.round(Math.max(0, ...run)), allMax: Math.round(Math.max(0, ...all)), over50: all.filter(x => x > 50).length, frames: run.length, newProgs: D('renderer.info.programs.length') - progs0, calls: D('renderer.info.render.calls'), tris: D('renderer.info.render.triangles') }; });
  console.log(JSON.stringify({ BTN, ...R, errs: errs.slice(0, 8) }));
  await b.close(); process.exit(0);
})();
