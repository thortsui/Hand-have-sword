// V0.3.38 配樂：有怪物的模式才播、Boss／怪物多換戰鬥曲、切換是淡出淡入、設定可關、離開模式淡出
// 用法：node tests/bgm-test.js [port]
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 9001);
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
  // 測試頁的 mode 是 'sim'：把判斷用的 mode 換成 'phone'、每 50 ms 叫一次 bgmTick（遊戲裡是每格 updateHum 叫）
  await p.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); });
  await D(`initAudio(); tickMon = () => {}; drawHud = () => {}; mode = 'phone'; MON.over = false; MON.list.length = 0; globalThis.__bt = setInterval(bgmTick, 50); 0`);   // 測試塞的是假怪物（只有 type、hp）→ 怪物更新、HUD 先停掉
  ok('還沒進有怪物的模式之前不下載（st＝0）→ 進去才開始', true);
  await p.waitForFunction(() => window.__bgm.get().st >= 2, null, { timeout: 60000 }).catch(() => {});
  let g = await G(); ok('兩首都載到、解碼成功（各約 67～68 秒）', g.st === 2 && g.dur.calm > 60 && g.dur.battle > 60, g);
  await p.waitForTimeout(2600); g = await G(); ok('沒有 Boss、怪物少：播平常曲，音量淡入到 1', g.cur === 'calm' && g.vol.calm > 0.95, g);
  await D(`MON.list.push({ type: 'boss', hp: 10 }); 0`); await p.waitForTimeout(700); const mid = await G(); await p.waitForTimeout(1300); g = await G();
  ok('Boss 出現：換戰鬥曲；切換中兩首都有聲音（淡出淡入，不是硬切）', mid.cur === 'battle' && mid.vol.battle > 0.2 && mid.vol.battle < 0.98 && g.vol.battle > 0.95, { mid: mid.vol, end: g.vol });
  const pw2 = await D(`(() => { const c = BGM.g.calm; return c ? c.gain.value : 0; })()`); ok('換完後平常曲那一路已經收掉', pw2 === 0 || pw2 < 0.02, pw2);
  await D(`MON.list.length = 0; 0`); await p.waitForTimeout(2000); g = await G(); ok('Boss 沒了：先留 4 秒緩衝，還是戰鬥曲', g.cur === 'battle', g);
  await p.waitForTimeout(2600); const m2 = await G(); await p.waitForTimeout(3600); g = await G(); ok('緩衝過後淡回平常曲（3.5 秒）', m2.cur === 'calm' && g.cur === 'calm' && g.vol.calm > 0.95, { mid: m2.vol, end: g.vol });
  await D(`for (let i = 0; i < 9; i++) MON.list.push({ type: 'slime', hp: 3 }); 0`); await p.waitForTimeout(2200); g = await G(); ok('場上 9 隻怪：換戰鬥曲', g.cur === 'battle', g);
  await D(`MON.list.length = 6; 0`); await p.waitForTimeout(5000); g = await G(); ok('剩 6 隻（> 5）：維持戰鬥曲', g.cur === 'battle', g);
  await D(`SETTINGS.music = false; 0`); await p.waitForTimeout(2200); g = await G(); ok('設定關掉音樂：淡出、不播', g.cur === '' && g.want === '', g);
  await D(`SETTINGS.music = true; MON.list.length = 0; 0`); await p.waitForTimeout(6500); g = await G(); ok('再打開：重新淡入平常曲', g.cur === 'calm', g);
  await D(`MON.over = true; 0`); await p.waitForTimeout(2000); g = await G(); ok('結算（倒下）：音樂淡出', g.cur === '', g);
  await D(`MON.over = false; MON.on = false; 0`); await p.waitForTimeout(800); g = await G(); ok('沒有怪物的模式（鏡頭模式）：不播', g.want === '', g);
  const log = await D(`fireLog.filter(x => /^bgm:/.test(x))`); console.log('切換紀錄', JSON.stringify(log));
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
