// 2026-12-20 開場曲 bgm_title（陶笛）＋「模式退出之後音樂要停止」
//   開場（第一次點畫面後）播開場曲 → 進模式淡出、換模式配樂 → 退出（結束鈕、暫停中按 Esc）模式配樂停、開場曲回來 → 設定關音樂全停
// 用法：node tests/bgm-title-test.js [port]
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 9017);
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.webp': 'image/webp', '.wasm': 'application/wasm', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.m4a': 'audio/mp4', '.mp3': 'audio/mpeg' };
const srv = http.createServer((q, r) => { fs.readFile(path.join(ROOT, decodeURIComponent(q.url.split('?')[0])), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(q.url.split('?')[0])] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const res = { ok: [], bad: [] }, ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--autoplay-policy=no-user-gesture-required'] }), errs = [];
  const p = await (await b.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: 'block' })).newPage();
  p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0, 200))); p.on('console', m => { if (m.type() === 'error' && !/^INFO: |favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=low`, { waitUntil: 'load', timeout: 180000 });
  await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 300000, polling: 500 });
  const D = src => p.evaluate(s => window.__sim.dbg(s), src), G = () => p.evaluate(() => window.__bgm.get());
  // 測試頁 mode 是 'sim'（主迴圈不走選單那條）→ 換成 'preview'＝開場／選單，主迴圈每格叫 bgmTick（跟真的開場一樣）
  await D(`tickMon = () => {}; drawHud = () => {}; mode = 'preview'; 0`);
  await p.waitForTimeout(600);
  let g = await G(), ac = await D(`actx ? actx.state : 'none'`);
  ok('還沒點畫面：AudioContext 還沒開、沒有音樂（瀏覽器自動播放限制）', ac === 'none' && g.cur === '' && g.ts === 0, { ac, g });
  await p.mouse.click(200, 760);   // 使用者第一次點畫面
  await p.waitForFunction(() => window.__bgm.get().ts >= 2, null, { timeout: 60000 }).catch(() => {});
  await p.waitForTimeout(2600); g = await G(); ac = await D(`actx ? actx.state : 'none'`);
  ok('點一下之後：開場曲載到（約 41.7 秒）、淡入播放；模式配樂還沒下載', ac === 'running' && g.ts === 2 && Math.abs(g.dur.title - 41.74) < 0.2 && g.cur === 'title' && g.vol.title > 0.95 && g.st === 0, { ac, g });
  ok('開場曲是循環播放', await D(`!!(BGM.src.title && BGM.src.title.loop)`));
  // 進模式（森林）
  await p.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); });
  await D(`mode = 'phone'; MON.over = false; MON.list.length = 0; globalThis.__bt = setInterval(bgmTick, 50); globalThis.__tg = BGM.g.title; 0`);
  await p.waitForTimeout(900); const m1 = await G(), tg1 = await D(`__tg.gain.value`);
  ok('進模式：開場曲開始淡出（不是硬切）', m1.cur !== 'title' && tg1 > 0.02 && tg1 < 0.98, { m1, tg1 });
  await p.waitForFunction(() => window.__bgm.get().cur === 'calm', null, { timeout: 60000 }).catch(() => {});
  await p.waitForTimeout(2600); g = await G(); const tg2 = await D(`__tg.gain.value`);
  ok('進模式後：換成平常曲、開場曲完全收掉', g.cur === 'calm' && g.vol.calm > 0.95 && g.vol.title === null && tg2 < 0.01, { g, tg2 });
  // 退出路徑 1：右上角「結束」
  await D(`globalThis.__cg = BGM.g.calm; globalThis.__cs = BGM.src.calm; clearInterval(__bt); 0`);
  await p.evaluate(() => document.getElementById('endBtn').click());
  await p.waitForTimeout(700); const e1 = await G(), cg1 = await D(`__cg.gain.value`);
  ok('按結束回開場：模式配樂開始淡出、開場曲開始淡入', e1.cur === 'title' && cg1 < 0.98 && e1.vol.calm === null, { e1, cg1 });
  await p.waitForTimeout(2200); g = await G(); const cg2 = await D(`__cg.gain.value`), md = await D(`mode`);
  ok('退出 2 秒後：模式配樂完全停（音量 0、來源已停），開場曲在播', md === 'preview' && cg2 < 0.01 && g.cur === 'title' && g.vol.title > 0.95, { md, cg2, g });
  // 退出路徑 2：暫停中按 Esc（AudioContext 暫停中）
  await p.evaluate(() => { __sim.vr(true); });
  await D(`mode = 'phone'; MON.over = false; MON.list.length = 0; globalThis.__bt = setInterval(bgmTick, 50); 0`);
  await p.waitForFunction(() => window.__bgm.get().cur === 'calm', null, { timeout: 30000 }).catch(() => {});
  await p.waitForTimeout(2200);
  await D(`MON.list.push({ type: 'boss', hp: 10 }); 0`); await p.waitForTimeout(2200); g = await G(); ok('（再進一次）Boss 出現換戰鬥曲', g.cur === 'battle', g);
  const ps = await D(`pauseSet(true, 'btn')`); await p.waitForTimeout(300); ac = await D(`actx.state`);
  ok('暫停：AudioContext 暫停', ps === true && ac === 'suspended', { ps, ac });
  await D(`globalThis.__bg = BGM.g.battle; clearInterval(__bt); MON.list.length = 0; 0`);
  const sk = await D(`$('skills').hidden`); if (!sk) await D(`$('skills').hidden = true; 0`);   // 測試頁一開始技能表是開著的（Esc 會先關技能表）
  await p.keyboard.press('Escape');
  await p.waitForTimeout(4000); g = await G(); ac = await D(`actx.state`); const bg = await D(`__bg.gain.value`), pz = await D(`PAUSE.on`);
  ok('暫停中按 Esc 退出：暫停解除、戰鬥曲停掉、開場曲回來', !pz && ac === 'running' && bg < 0.01 && g.cur === 'title' && g.vol.title > 0.9 && g.vol.battle === null, { pz, ac, bg, g });
  // 設定關音樂（在開場）
  await D(`SETTINGS.music = false; 0`); await p.waitForTimeout(2400); g = await G(); ok('開場時設定關掉音樂：開場曲淡出、不播', g.cur === '' && g.want === '', g);
  await D(`SETTINGS.music = true; 0`); await p.waitForTimeout(2400); g = await G(); ok('再打開：開場曲回來', g.cur === 'title', g);
  const log = await D(`fireLog.filter(x => /^bgm:/.test(x))`); console.log('切換紀錄', JSON.stringify(log));
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
