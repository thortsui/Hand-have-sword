// 連機時「手部辨識每秒幾次」量測（V0.3.36，使用者回報：連機時極端卡頓、轉視角順，懷疑手部辨識太慢）
// 用法：node tests/coop-handfps-test.js [port]
//   環境變數：SCN=single,host,client（要跑哪幾個情境，預設全部）　SEC=20（每個情境量幾秒）　WK=1（1＝Worker 優先 ?wkfirst=1；0＝主執行緒 ?nowk）
//             MONS=12（場上幾隻怪）　MATES=7（幾個隊友）　LAG=0（每格另外塞幾毫秒的主執行緒忙碌，模擬慢手機）　OUT=檔名（JSON 存到 docs/experiments/coop_handfps/）
// 做法：不真的連線。COOP.net 換成假的（send 只做 JSON.stringify 計數），隊友的狀態／房主的快照用計時器照真的頻率餵給 coopOnMsg（含 JSON.parse）。
//   single＝單人森林（同樣數量的怪）；host＝連機房主（7 個隊友每人每秒 12 則 st）；client＝連機玩家（房主每秒 10 則 snap：怪＋8 人的手）
//   量：每秒手部辨識次數（detectPhone 回傳結果的次數）、兩次辨識的間隔（中位數／95%／最大）、畫面每秒幾格、每格花在連機邏輯的毫秒數（coopTick／coopOnMsg／coopAvatars 分項）、
//       coopTick 每秒被呼叫幾次（＝隊友人形、送狀態、房主廣播的實際頻率）、Worker 狀態。
// SwiftShader（CPU 模擬顯示卡）很慢：絕對數字不代表手機，只看情境之間的相對差異與分項。一次只開一個瀏覽器分頁。
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8893);
const SCN = (process.env.SCN || 'single,host,client').split(','), SEC = +(process.env.SEC || 20), USE_WK = process.env.WK !== '0', MONS = +(process.env.MONS || 12), MATES = +(process.env.MATES || 7), LAG = +(process.env.LAG || 0);
// V0.3.36 的「辨識優先」調節器（detGov）：GOV=0 關掉（?detgov=0，＝改之前的行為對照）　GOVLV=0～5 固定在某一級（看每一級讓出多少；再加 GOV=1＝先設到那一級、調節器照常運作，用來驗「回頭驗證」）　DETMIN=數字（?detmin=，SwiftShader 一次辨識就要 0.3 秒，到不了每秒 10 次，測試時把門檻調低才看得到升降）
//   GOVMAX=5（?detgovmax=）：打開預設關著的第 4、5 級「畫面隔格畫」（預設最多到第 3 級；給了 GOVLV 會自動帶 5）
const GOV = process.env.GOV !== '0', GOVLV = process.env.GOVLV, DETMIN = process.env.DETMIN, GOVMAX = process.env.GOVMAX || (GOVLV != null ? '5' : '');
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1';

// 在遊戲模組裡執行（__sim.dbg）：裝量測用的包裝、假的網路層
const INSTALL = `(() => {
  const S = window.__cf = { det: [], fr: [], ms: { tick: 0, msg: 0, av: 0 }, n: { tick: 0, msg: 0, av: 0, tx: 0 }, txBytes: 0, lag: ${LAG} };
  const wrap = (f, k) => function () { const t0 = performance.now(); try { return f.apply(this, arguments); } finally { S.ms[k] += performance.now() - t0; S.n[k]++; } };
  const dp0 = detectPhone; detectPhone = function () { if (S.lag) { const e = performance.now() + S.lag; while (performance.now() < e); } const r = dp0(); if (r) S.det.push(performance.now()); return r; };
  coopTick = wrap(coopTick, 'tick'); coopOnMsg = wrap(coopOnMsg, 'msg'); coopAvatars = wrap(coopAvatars, 'av');
  const loop = t => { S.fr.push(t); requestAnimationFrame(loop); }; requestAnimationFrame(loop);
  S.fakeNet = { state: { via: 'direct', path: 'lan', id: 'me' }, send(m) { S.n.tx++; S.txBytes += JSON.stringify({ d: m }).length; return true; }, leave() {} };
  S.hand = side => { const a = []; for (let j = 0; j < 21; j++) a.push(Math.round(side * 18 + Math.sin(j) * 6), Math.round(-20 + Math.cos(j * 1.3) * 7), Math.round(-45 + (j % 4) * 2)); return a; };
  return true; })()`;
// 進連機森林（role＝'host'／'client'），加 mates 個假的隊友
const COOP_START = (role, mates) => `(() => {
  const S = window.__cf; COOP.net = S.fakeNet; COOP.wired = true; COOP.role = '${role}'; COOP.code = '0000'; COOP.cls = 'mage'; COOP.me = { id: 'me', name: '測試' }; COOP.players.clear();
  coopAddPlayer('${role === 'host' ? 'me' : 'h0'}', '房主', 'mage', true); if ('${role}' === 'client') coopAddPlayer('me', '測試', 'mage');
  for (let i = 0; i < ${mates} - ${role === 'client' ? 1 : 0}; i++) { const p = coopAddPlayer('p' + i, '隊友' + i, ['mage', 'warrior', 'swordmaster', 'villager'][i % 4]); p.ready = true; p.via = 'direct'; }
  COOP.on = true; COOP.inForest = false; $('coopLobby').hidden = true;
  startCamMode(true, true, true).then(() => { if (mode === 'phone' && MON.vr) coopEnterForest(); });
  return true; })()`;
// 開始餵假的網路訊息（真的頻率：st 每人每秒 12 則、snap 每秒 10 則）
const FEED = (role, mons) => `(() => {
  const S = window.__cf, others = [...COOP.players.values()].filter(p => p.id !== 'me');
  MON.breakT = 1e9; MON.queue = []; if ('${role}' !== 'client') for (const m of MON.list.slice()) monKill(m, false);
  if ('${role}' === 'single' || '${role}' === 'host') { for (let i = 0; i < ${mons}; i++) monSpawn(['slime', 'bat', 'skeleton'][i % 3]); }
  if ('${role}' === 'host') { let k = 0; S.iv = setInterval(() => { k++; for (const p of others) { const s = JSON.stringify({ d: { t: 'st', name: p.name, cls: p.cls, x: +(p.slot * 2.5 - 8 + Math.sin(k / 9)).toFixed(2), z: 0.5, yaw: +(Math.sin(k / 20)).toFixed(3), pitch: 0, hands: [S.hand(-1), S.hand(1)], busy: 0, ready: true } }); coopOnMsg(p.id, JSON.parse(s).d); } }, 1000 / 12); }
  if ('${role}' === 'client') { let k = 0; S.iv = setInterval(() => { k++; const s = JSON.stringify({ d: { t: 'snap', wave: 1, wall: 20, wallMax: 20, score: 0, banner: '',
      mons: Array.from({ length: ${mons} }, (_, i) => [i + 1, [0, 1, 13][i % 3], +(i * 1.5 - 8 + Math.sin(k / 15)).toFixed(2), +(-14 + (i % 4) * 2).toFixed(2), 3, 3, -1, -1, 0, 0]),
      pl: [...COOP.players.values()].map(p => [p.id, +(p.slot * 2.5 - 8 + Math.sin(k / 9)).toFixed(2), 0.5, +(Math.sin(k / 20)).toFixed(3), 0, 5, 6, 0, [S.hand(-1), S.hand(1)]]) } }); coopOnMsg('host', JSON.parse(s).d); }, 100); }
  return true; })()`;
const SNAP = `JSON.stringify((() => { const S = window.__cf; return { t: performance.now(), det: S.det.length, fr: S.fr.length, ms: { ...S.ms }, n: { ...S.n }, txBytes: S.txBytes, wk: WK.st, why: WK.why || '', hzW: WK.hzW || 0, msW: Math.round(WK.msW || 0), msM: Math.round(HPS.ms || 0), nh: HP_NH, perfEma: +perfEma.toFixed(1), head: HEADC.st, gov: typeof DG === 'undefined' ? null : { lv: DG.lv, log: DG.log.join(''), hz: +detGovHz(performance.now()).toFixed(1), camHz: +DG.camHz.toFixed(1), rafHz: +DG.rafHz.toFixed(1), skip: DG.skip }, dpr: dprCur, fxq: +FXQ.toFixed(2), mons: MON.list.length, avatars: COOP.avatars.size, coop: COOP.on, programs: renderer.info.programs.length, wklog: fireLog.filter(x => String(x).startsWith('wk:')).join(' ') }; })())`;
const pct = (a, p) => (a.length ? a[Math.min(a.length - 1, Math.floor(a.length * p))] : 0);

async function run(b, scn) {
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: UA });
  const p = await ctx.newPage(), errs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/favicon|404|Failed to load resource|^INFO: /.test(m.text())) errs.push(m.text().slice(0, 160)); });
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=low&nohead${USE_WK ? '&wkfirst=1' : '&nowk'}${(GOV && GOVLV == null) || process.env.GOV === '1' ? '' : '&detgov=0'}${DETMIN ? '&detmin=' + DETMIN : ''}${GOVMAX ? '&detgovmax=' + GOVMAX : ''}`, { waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 180000 }); await p.waitForTimeout(2000);
  const D = s => p.evaluate(x => __sim.dbg(x), s);
  await D(INSTALL);
  if (scn === 'single') await D(`(startCamMode(true, true, true), true)`); else await D(COOP_START(scn, MATES));
  await p.waitForFunction(() => __sim.dbg('mode') === 'phone', null, { timeout: 600000, polling: 500 });
  await p.waitForFunction(() => !__sim.dbg('WARM.on'), null, { timeout: 900000, polling: 500 });
  if (scn !== 'single') await p.waitForFunction(() => __sim.dbg('COOP.inForest'), null, { timeout: 60000, polling: 500 });
  await D(FEED(scn, MONS));
  if (GOVLV != null && scn !== 'single') await D(`(typeof detGovSet === 'function' && detGovSet(${+GOVLV}), true)`);
  for (let n = 0; n < 180 && JSON.parse(await D(SNAP)).det < 3; n++) await p.waitForTimeout(1000);   // 等辨識真的開始跑
  await p.waitForTimeout(12000);   // 怪物、人形第一次出現要編著色器：這段不算
  const a = JSON.parse(await D(SNAP)); await p.waitForTimeout(SEC * 1000); const z = JSON.parse(await D(SNAP));
  const tl = JSON.parse(await D(`JSON.stringify({ det: window.__cf.det.slice(${a.det}), fr: window.__cf.fr.slice(${a.fr}) })`));
  const gaps = tl.det.slice(1).map((t, i) => t - tl.det[i]).sort((x, y) => x - y), fgaps = tl.fr.slice(1).map((t, i) => t - tl.fr[i]).sort((x, y) => x - y);
  const sec = (z.t - a.t) / 1000, frames = z.fr - a.fr, d = k => z.ms[k] - a.ms[k], c = k => z.n[k] - a.n[k];
  const r = { 情境: scn, 辨識在: z.wk === 'on' ? 'Worker' : '主執行緒', wk: z.wk + (z.why ? ' ' + z.why : ''), wklog: z.wklog, 秒: +sec.toFixed(1),
    每秒辨識: +((z.det - a.det) / sec).toFixed(2), 辨識間隔ms: { 中位數: Math.round(pct(gaps, 0.5)), p95: Math.round(pct(gaps, 0.95)), 最大: Math.round(gaps[gaps.length - 1] || 0) },
    畫面每秒幾格: +(frames / sec).toFixed(1), 畫面間隔ms: { 中位數: Math.round(pct(fgaps, 0.5)), p95: Math.round(pct(fgaps, 0.95)), 最大: Math.round(fgaps[fgaps.length - 1] || 0) },
    連機邏輯每格ms: +((d('tick') + d('msg')) / Math.max(1, frames)).toFixed(3), 分項每秒ms: { coopTick: +(d('tick') / sec).toFixed(2), 其中人形: +(d('av') / sec).toFixed(2), 網路訊息: +(d('msg') / sec).toFixed(2) },
    每秒次數: { coopTick: +(c('tick') / sec).toFixed(1), 人形更新: +(c('av') / sec).toFixed(1), 收到訊息: +(c('msg') / sec).toFixed(1), 送出訊息: +(c('tx') / sec).toFixed(1) }, 每秒送出位元組: Math.round((z.txBytes - a.txBytes) / sec),
    調節器: z.gov, 解析度倍率: z.dpr, 特效量: z.fxq, 單次辨識ms: z.wk === 'on' ? z.msW : z.msM, numHands: z.nh, perfEma: z.perfEma, 怪: z.mons, 人形: z.avatars, 著色器程式: z.programs, 錯誤: errs.slice(0, 4) };
  await ctx.close(); return r;
}

(async () => {
  const b = await pw.chromium.launch({ args: ARGS }), out = { 時間: new Date().toISOString(), 設定: { SEC, WK: USE_WK, MONS, MATES, LAG, GOV, GOVLV, DETMIN }, 結果: [] };
  for (const s of SCN) { const r = await run(b, s); out.結果.push(r); console.log(JSON.stringify(r)); }
  const dir = path.join(ROOT, 'docs/experiments/coop_handfps'); fs.mkdirSync(dir, { recursive: true });
  if (process.env.OUT) fs.writeFileSync(path.join(dir, process.env.OUT), JSON.stringify(out, null, 1));
  console.log('\n情境      辨識/秒  間隔中位/p95/最大(ms)  畫面/秒  coopTick/秒  連機邏輯(ms/格)  調節器級數');
  for (const r of out.結果) console.log(`${r.情境.padEnd(8)}  ${String(r.每秒辨識).padEnd(7)}  ${`${r.辨識間隔ms.中位數}/${r.辨識間隔ms.p95}/${r.辨識間隔ms.最大}`.padEnd(21)}  ${String(r.畫面每秒幾格).padEnd(7)}  ${String(r.每秒次數.coopTick).padEnd(11)}  ${String(r.連機邏輯每格ms).padEnd(14)}  ${r.調節器 ? r.調節器.lv + '（' + r.調節器.log + '）' : '—'}`);
  await b.close(); srv.close(); process.exit(0);
})().catch(e => { console.error(e); srv.close(); process.exit(1); });
