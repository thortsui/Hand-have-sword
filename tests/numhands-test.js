// V0.3.37「單人只找 2 隻手」測試：單人模式辨識器只找 2 隻手、不建第二個辨識器；多人共享模式維持原本的多隻手；切換模式時兩條路（主執行緒、Worker）都有換
// 用法：node tests/numhands-test.js [port]　環境變數 PARTS=A,B,C（選填）　（在 DGX 的 Docker 裡跑；筆電不要跑瀏覽器）
//   A. 設定（index.html?sim，不開鏡頭）：三個選項（品質優先／平衡／省電）在單人都是 numHands 2、第二個辨識器關，降頻規則照該選項（品質優先＝不降頻）；
//      開多人共享（shareSet）→ MAXH 隻手＋第二個辨識器開，關掉 → 回到 2；手的槽數 MAXH 和照它配置的陣列沒有變；網址 ?solo2=0＝改之前的行為
//   B. 真的走鏡頭那條路（假鏡頭，手機 UA，主執行緒辨識 → 比對後換 Worker）：
//      鏡頭模式（單人）→ 多人共享 → 結束 → 森林（單人），每一段看：遊戲記的 numHands／第二個辨識器、實際送給辨識器的設定（包住 landmarker.setOptions、Worker.postMessage 記下來）、辨識有在跑
//   C. 同 B，Worker 優先（?wkfirst=1：辨識器一開始就建在 Worker 裡）
//   全部：console 錯誤 0
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8873), PARTS = (process.env.PARTS || 'A,B,C').split(',');
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
const res = { ok: [], bad: [], info: {} };
const mkOk = tag => (name, cond, extra) => { const s = `[${tag}] ${name}` + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log(cond ? '✓' : '✗', s); };
const watch = (p, errs) => { p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/favicon|404|Failed to load resource|^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); }); };

// ---------- A. 設定 ----------
async function partA(b) {
  const ok = mkOk('設定');
  for (const [name, opt, maxh] of [['電腦', { viewport: { width: 1280, height: 800 } }, 10], ['手機', { viewport: { width: 360, height: 640 }, hasTouch: true, isMobile: true, userAgent: UA }, 8]]) {
    const ctx = await b.newContext({ ...opt, serviceWorkers: 'block' }), p = await ctx.newPage(), errs = []; watch(p, errs);
    const load = async q => { await p.goto(`http://127.0.0.1:${PORT}/index.html?sim${q || ''}`, { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await p.waitForTimeout(800); };
    const D = s => p.evaluate(x => __sim.dbg(x), s);
    for (const lv of ['quality', 'balance', 'eco']) { await load('&hp=' + lv);
      const s0 = JSON.parse(await D(`JSON.stringify({ lv: hpLv(), nh: HP_NH, roi: HP_ROI, cfg: hpCfg(), raw: HP_CFG[hpLv()], maxh: MAXH, arr: [G.length, C.length, dots.length, skel.length, handMask.length, HL.S.length], track: TRACK.numHands, hold: hpHold(performance.now()) })`));
      ok(`${name}／${lv}：單人 numHands 2、第二個辨識器關`, s0.lv === lv && s0.nh === 2 && s0.roi === false && s0.cfg.nh === 2 && s0.cfg.roi === false, { nh: s0.nh, roi: s0.roi });
      ok(`${name}／${lv}：降頻規則照該選項（品質優先＝不降頻）`, s0.cfg.maxHz === s0.raw.maxHz && s0.cfg.duty === s0.raw.duty && s0.cfg.idleMs === s0.raw.idleMs && (lv !== 'quality' || (!s0.cfg.maxHz && !s0.cfg.duty && !s0.cfg.idleMs && s0.hold === false)), { cfg: s0.cfg });
      ok(`${name}／${lv}：手的槽數沒變（MAXH＝${maxh}，各陣列照舊）`, s0.maxh === maxh && s0.arr.every(n => n === maxh) && s0.track === maxh, { maxh: s0.maxh, arr: s0.arr });
      const s1 = await p.evaluate(() => __sim.share(true));
      ok(`${name}／${lv}：開多人共享 → 品質優先、numHands＝MAXH、第二個辨識器開`, s1.on && s1.lv === 'quality' && s1.nh === maxh && s1.cfgNh === maxh && s1.roi === true && s1.cfgRoi === true && s1.far === 1, { nh: s1.nh, roi: s1.roi, lv: s1.lv });
      const s2 = await p.evaluate(() => __sim.share(false));
      ok(`${name}／${lv}：關多人共享 → 回到 2 隻手、第二個辨識器關、設定值不動`, !s2.on && s2.lv === lv && s2.nh === 2 && s2.roi === false && s2.far === 0, { nh: s2.nh, roi: s2.roi, lv: s2.lv });
    }
    await load('&solo2=0');
    const o = JSON.parse(await D(`JSON.stringify({ nh: HP_NH, roi: HP_ROI, maxh: MAXH })`));
    ok(`${name}：網址 ?solo2=0＝改之前的行為（品質優先 numHands＝MAXH、第二個辨識器開）`, o.nh === maxh && o.roi === true, o);
    await load('&solo2=0&hp=balance'); const o2 = JSON.parse(await D(`JSON.stringify({ nh: HP_NH, roi: HP_ROI })`));
    ok(`${name}：?solo2=0 的平衡＝2 隻手、第二個辨識器開（原本的）`, o2.nh === 2 && o2.roi === true, o2);
    ok(`${name}：console 錯誤 0`, errs.length === 0, errs.slice(0, 5));
    await ctx.close();
  }
}

// ---------- B／C. 真的鏡頭那條路 ----------
async function partCam(b, wkFirst) {
  const tag = wkFirst ? '鏡頭（Worker 優先）' : '鏡頭（主執行緒 → Worker）', ok = mkOk(tag);
  const ctx = await b.newContext({ viewport: { width: 360, height: 640 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: UA });
  // 記下實際送給 Worker 的設定（init／hp／roi）
  await ctx.addInitScript(() => { window.__wkMsg = []; const pm = Worker.prototype.postMessage; Worker.prototype.postMessage = function (m, tr) { try { if (m && (m.t === 'init' || m.t === 'hp' || m.t === 'roi' || m.t === 'far')) window.__wkMsg.push({ t: m.t, nh: m.nh, roi: m.roi, far: m.far, v: m.v, at: Math.round(performance.now()) }); } catch (e) {} return pm.call(this, m, tr); }; });
  const p = await ctx.newPage(), errs = []; watch(p, errs);
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim${wkFirst ? '&wkfirst=1' : ''}`, { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await p.waitForTimeout(3000);
  const D = s => p.evaluate(x => __sim.dbg(x), s), MAXH = await D('MAXH');
  const snap = async () => JSON.parse(await D(`JSON.stringify({ det: WK.det || 0, wk: WK.st, why: WK.why || '', nh: HP_NH, roi: HP_ROI, roiMain: !!roiRec, lm: !!landmarker, share: SHARE.on, vr: !!MON.vr, mode, setOpt: window.__setOpt || [], t: Math.round(performance.now()) })`));
  const hookMain = () => D(`if (landmarker && !landmarker.__hk) { landmarker.__hk = 1; window.__setOpt = window.__setOpt || []; const so = landmarker.setOptions.bind(landmarker); landmarker.setOptions = o => { window.__setOpt.push(o && o.numHands); return so(o); }; } 0`);
  const enter = async (btn) => { await p.evaluate(id => document.getElementById(id).click(), btn); await p.waitForFunction(() => __sim.dbg('mode') === 'phone', null, { timeout: 300000 }); await hookMain(); await p.waitForFunction(() => !__sim.dbg('WARM.on'), null, { timeout: 900000, polling: 500 }); };
  const leave = async () => { await p.evaluate(() => document.getElementById('endBtn').click()); await p.waitForFunction(() => __sim.dbg('mode') !== 'phone', null, { timeout: 60000 }); await p.waitForTimeout(1500); };
  const settle = async () => { for (let n = 0; n < 60 && (await D('!!WK.hpPend || (WK.st === "on" && !!WK.roiPend)')); n++) await p.waitForTimeout(500); };
  const running = async (sec) => { const a = await snap(); await p.waitForTimeout(sec * 1000); const z = await snap(); return { 次數: z.det - a.det, ...z }; };
  const msgs = async () => p.evaluate(() => window.__wkMsg.slice());

  // ① 鏡頭模式（單人）
  await enter('camBtn'); for (let n = 0; n < 120 && (await snap()).det < 2; n++) await p.waitForTimeout(1000);
  await p.waitForTimeout(wkFirst ? 2000 : 7000); await settle();   // 等過「進場 4 秒後建第二個辨識器」的時間：單人不能建
  let r = await running(6), m = await msgs(); res.info[tag + ' ① 鏡頭'] = { r, m };
  ok('① 鏡頭模式（單人）：numHands 2、第二個辨識器沒有建（主執行緒也沒有）', r.nh === 2 && r.roi === false && !r.roiMain && !r.share, { nh: r.nh, roi: r.roi, roiMain: r.roiMain, wk: r.wk });
  ok('① 辨識有在跑（6 秒內 ≥ 3 次）', r.次數 >= 3, { 次數: r.次數, wk: r.wk, why: r.why });
  const init = m.find(x => x.t === 'init');
  ok('① 送給 Worker 的建立設定：nh 2、roi false' + (wkFirst ? '' : '（Worker 有建的話）'), wkFirst ? !!init && init.nh === 2 && init.roi === false : !init || (init.nh === 2 && init.roi === false), init || 'Worker 還沒建');
  if (wkFirst) ok('① Worker 優先：辨識在 Worker 裡', r.wk === 'on', { wk: r.wk, why: r.why });
  await leave();

  // ② 多人共享
  const m0 = (await msgs()).length, so0 = (await snap()).setOpt.length;
  await enter('shareBtn'); await p.waitForTimeout(3000); await settle();
  r = await running(8); m = (await msgs()).slice(m0); res.info[tag + ' ② 多人共享'] = { r, m };
  ok('② 多人共享：numHands＝MAXH、第二個辨識器開', r.share && r.nh === MAXH && r.roi === true, { nh: r.nh, roi: r.roi, share: r.share, wk: r.wk });
  ok('② 辨識器真的有換：主執行緒 setOptions(numHands MAXH) 或送給 Worker 的 hp（nh MAXH、roi true）', (r.lm ? r.setOpt.slice(so0).includes(MAXH) : true) && (r.wk === 'dead' || r.wk === 'off' || !m.some(x => x.t === 'init' || x.t === 'hp') ? r.lm && r.setOpt.slice(so0).includes(MAXH) : m.some(x => (x.t === 'hp' || x.t === 'init') && x.nh === MAXH && x.roi === true)), { setOpt: r.setOpt.slice(so0), wkMsg: m, wk: r.wk });
  ok('② 第二個辨識器（遠方的手）有建：主執行緒有 roiRec，或 Worker 收到 roi', r.roiMain || m.some(x => x.t === 'roi') || (r.wk === 'on' && (await msgs()).some(x => x.t === 'roi' && x.at > 0)), { roiMain: r.roiMain, wk: r.wk, roiMsg: m.filter(x => x.t === 'roi').length });
  ok('② 辨識有在跑（8 秒內 ≥ 3 次）', r.次數 >= 3, { 次數: r.次數, wk: r.wk, why: r.why });
  if (wkFirst) ok('② Worker 優先：切到多人共享後辨識還在 Worker 裡', r.wk === 'on', { wk: r.wk, why: r.why });
  await leave();
  const s3 = await snap(), m3 = await msgs();
  ok('② 結束 → 回到 2 隻手、第二個辨識器收掉', s3.nh === 2 && s3.roi === false && !s3.roiMain && !s3.share && (s3.lm ? s3.setOpt[s3.setOpt.length - 1] === 2 : true) && (m3.some(x => x.t === 'hp') ? m3.filter(x => x.t === 'hp').pop().nh === 2 && m3.filter(x => x.t === 'hp').pop().roi === false : true), { nh: s3.nh, roi: s3.roi, roiMain: s3.roiMain, setOpt: s3.setOpt, hp: m3.filter(x => x.t === 'hp') });

  // ③ 森林（單人）
  await enter('vrBtn'); await p.waitForTimeout(6000); await settle();
  r = await running(8); res.info[tag + ' ③ 森林'] = { r };
  ok('③ 森林（單人）：numHands 2、第二個辨識器沒有建', r.vr && r.nh === 2 && r.roi === false && !r.roiMain && !r.share, { nh: r.nh, roi: r.roi, roiMain: r.roiMain, wk: r.wk, vr: r.vr });
  ok('③ 辨識有在跑（8 秒內 ≥ 2 次）', r.次數 >= 2, { 次數: r.次數, wk: r.wk, why: r.why });
  await leave();
  res.info[tag + ' Worker 訊息'] = await msgs();
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await ctx.close();
}

(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  if (PARTS.includes('A')) await partA(b);
  if (PARTS.includes('B')) await partCam(b, false);
  if (PARTS.includes('C')) await partCam(b, true);
  console.log(`\nRESULT numhands-test: 通過 ${res.ok.length}、失敗 ${res.bad.length}`); if (res.bad.length) console.log(res.bad.join('\n'));
  if (process.env.OUTJSON) fs.writeFileSync(process.env.OUTJSON, JSON.stringify(res, null, 1));
  await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); srv.close(); process.exit(1); });
