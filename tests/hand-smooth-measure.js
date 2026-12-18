// V0.3.37（單人 2 隻手／手每格都動／進場不誤降畫質）改前、改後的量測——要真顯示卡，在筆電跑（一次一個瀏覽器，每輪之間留空檔）
// 用法：node tests/hand-smooth-measure.js <entry|pipe> [cam,forest] [old,solo,new] [輸出資料夾，預設 docs/experiments/hand_smooth/data]
//   環境變數 THR=1,4（主執行緒 CPU 放慢幾倍）　HANDS=1,2（假鏡頭影片裡幾隻手；只有 pipe 用）　GPU=low|high　PREP=0|1（entry：1＝跟正式版一樣在選單就先把辨識器建好，0＝按下去才建，跟效能報告同一個量法）
//   old＝?handlerp=0&solo2=0&perfgrace=0&wkearly=0（＝V0.3.36 的行為）　solo＝只開「單人 2 隻手」（?handlerp=0&perfgrace=0&wkearly=0）　new＝V0.3.37 預設
//   entry：按下進入模式之後 32 秒，每 0.1 秒記一次 pixelRatio、特效量、辨識在哪條執行緒、perfGrace 的原因 → 進場有沒有誤降畫質
//   pipe ：穩定之後（辨識已經在 Worker），量 600 格：畫面 fps、每秒辨識幾次、每次辨識幾毫秒、「畫出來的手」每秒更新幾次（updateDots 被呼叫的次數）、主執行緒每格毫秒與手相關各函式的毫秒
// 假鏡頭播 tests/hand-rig.html 的 3D 假手影片，MediaPipe 真的在辨識（沿用 tests/perf-breakdown-lib.js／-session.js，量測方法見 docs/experiments/perf_breakdown/REPORT.md 第 6 節）
const fs = require('fs'), path = require('path');
const L = require('./perf-breakdown-lib.js'), X = require('./perf-breakdown-session.js');
const CMD = process.argv[2] || 'pipe', MODES = (process.argv[3] || 'cam,forest').split(','), VARS = (process.argv[4] || 'old,new').split(','), OUT = process.argv[5] || path.join(L.ROOT, 'docs/experiments/hand_smooth/data');
const THRS = (process.env.THR || (CMD === 'entry' ? '4' : '1,4')).split(',').map(Number), HANDS = (process.env.HANDS || '1,2').split(',').map(Number), GPU = process.env.GPU || 'low', PREP = process.env.PREP === '1';
const Q = { old: 'handlerp=0&solo2=0&perfgrace=0&wkearly=0', solo: 'handlerp=0&perfgrace=0&wkearly=0', new: '' };
fs.mkdirSync(OUT, { recursive: true });
const save = (tag, o) => { fs.writeFileSync(path.join(OUT, tag + '.json'), JSON.stringify(o, null, 1)); console.log('存', tag); };
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function entry() {
  for (const mode of MODES) for (const v of VARS) for (const thr of THRS) {
    const tag = `entry_${mode}_${v}_${PREP ? 'prep' : 'cold'}_${GPU}_x${thr}`; console.log('=====', tag);
    const S = await X.open({ gpu: GPU, q: 'low', fq: 'low', query: Q[v], thr0: thr, menuWait: 2500 }), p = S.p;
    if (PREP) { await S.D(`prepDetector().then(() => { window.__prep = 1; }, () => { window.__prep = -1; }); 1`); await p.waitForFunction(() => window.__prep, null, { timeout: 120000 }); await p.waitForTimeout(8000); }   // 正式版：選單時辨識器就建好了（新版還會接著建 Worker）；使用者看選單 8 秒
    const menu = await S.J('{ lm: !!landmarker, wk: WK.st, nh: HP_NH, roi: HP_ROI, dpr: dprCur, FXQ, DPR_MAX, FXQ0 }');
    await S.D(`window.__ES = []; window.__ES0 = performance.now(); setInterval(() => { window.__ES.push([Math.round(performance.now() - window.__ES0), dprCur, +FXQ.toFixed(2), WK.st, typeof PGR !== 'undefined' ? PGR.why : '', +perfEma.toFixed(1), mode, WARM.on ? 1 : 0, WK.det || 0, WARM.bg.length + WARM.cq1.length]); }, 100); 1`);
    const t0 = Date.now(); await p.evaluate(m => document.getElementById(m === 'cam' ? 'camBtn' : 'vrBtn').click(), mode);
    while (Date.now() - t0 < 32000) await sleep(500);
    const ser = await S.J('window.__ES'), end = await S.J('{ wk: WK.st, why: WK.why, dpr: dprCur, FXQ, hzW: WK.hzW, hzM: WK.hzM, nh: HP_NH, roi: HP_ROI, pgr: typeof PGR !== "undefined" ? { used: PGR.used, log: PGR.log } : null, fire: fireLog.filter(x => /^wk:|detgov/.test(x)) }');
    const ph = ser.filter(r => r[6] === 'phone'), tPhone = ph.length ? ph[0][0] : null, on = ser.find(r => r[3] === 'on'), warmEnd = ph.find(r => !r[7]);
    const sum = { 進入模式ms: tPhone, 預熱遮罩結束ms: warmEnd ? warmEnd[0] : null, 辨識換到Worker_ms: on ? on[0] : null, 最低pixelRatio: Math.min(...ph.map(r => r[1])), 最低特效量: Math.min(...ph.map(r => r[2])), 結束時pixelRatio: end.dpr, 結束時特效量: end.FXQ,
      pixelRatio低於上限的秒數: +(ph.filter(r => r[1] < menu.DPR_MAX - 1e-6).length * 0.1).toFixed(1), 特效量低於預設的秒數: +(ph.filter(r => r[2] < menu.FXQ0 - 1e-6).length * 0.1).toFixed(1) };
    // 每 2 秒一格的時間序列（從按下起算）
    const rows = []; for (let s = 0; s < 32; s += 2) { const w = ser.filter(r => r[0] >= s * 1000 && r[0] < (s + 2) * 1000); if (!w.length) continue; const z = w[w.length - 1]; rows.push({ 秒: s + 2, pixelRatio: z[1], 特效量: z[2], 辨識: z[3], 寬限: z[4], 每格ms: z[5], 模式: z[6], 預熱: z[7], 累計辨識: z[8] }); }
    console.log(JSON.stringify(sum)); for (const r of rows) console.log(' ', JSON.stringify(r));
    save(tag, { tag, mode, v, thr, gpu: GPU, prep: PREP, query: Q[v], date: new Date().toISOString(), menu, sum, rows, end, ser, errs: S.errs.slice(0, 8) });
    await S.close(); await sleep(6000);
  }
}

async function pipe() {
  for (const mode of MODES) for (const hands of HANDS) for (const v of VARS) {
    const tag = `pipe_${mode}_${hands}hand_${v}_${GPU}`; console.log('=====', tag);
    const S = await X.open({ gpu: GPU, mode, q: 'low', fq: 'low', query: Q[v], two: hands === 2 }), res = { tag, mode, hands, v, gpu: GPU, query: Q[v], date: new Date().toISOString(), st0: S.st0, enter: S.T.enter, runs: [] };
    await S.install(); await S.D(`(() => { try { if (typeof hlShow === 'function' && !hlShow.__pb) hlShow = __PB.W('hlShow', hlShow); return 'ok'; } catch (e) { return 'fail'; } })()`);
    await S.lock(); if (mode === 'forest') await S.mons(0); await S.p.waitForTimeout(3000);
    for (const thr of THRS) { await S.thr(thr); await S.p.waitForTimeout(2500);
      const h0 = await S.J('{ t: performance.now(), hl: typeof HL !== "undefined" ? { ...HL.st } : null }');
      const m = await S.measure(`x${thr}`, 600, { max: 40000 });
      const h1 = await S.J('{ t: performance.now(), hl: typeof HL !== "undefined" ? { ...HL.st } : null, wk: WK.st, nh: HP_NH, roi: HP_ROI, msW: WK.msW, msR: WK.msR, rt: WK.rt, hands: lastHands.filter(vis).length }');
      const it = n => (m.items[n] ? { 每格ms: m.items[n].incl, 每格呼叫: m.items[n].calls } : null), sec = (h1.t - h0.t) / 1000;
      const row = { thr, 畫面fps: m.fps, 每秒辨識: m.detHz, 每次辨識ms: +(h1.msW || 0).toFixed(1), 推論ms: +(h1.msR || 0).toFixed(1), 看到幾隻手: h1.hands, numHands: h1.nh, 第二個辨識器: h1.roi, 辨識在: h1.wk,
        畫出來的手每秒更新: +(((m.items.updateDots || {}).calls || 0) * m.fps).toFixed(1), 補間有動的格每秒: h1.hl && h0.hl ? +((h1.hl.upd - h0.hl.upd) / sec).toFixed(1) : null,
        主執行緒每格ms: m.total.mean, 每格P95: m.total.p95, hlShow: it('hlShow'), updateDots: it('updateDots'), updateVrHands: it('updateVrHands'), updateOcc: it('updateOcc'), updatePatch: it('updatePatch'), smoothHands: it('smoothHands'), tickState: it('tickState'), tickFire: it('tickFire'), detectPhone: it('detectPhone'), animFire: it('animFire') };
      row.手相關每格ms = +['hlShow', 'updateDots', 'updateVrHands', 'updateOcc', 'updatePatch'].reduce((a, n) => a + (m.items[n] ? m.items[n].self : 0), 0).toFixed(3);
      console.log(JSON.stringify(row)); res.runs.push({ row, m });
    }
    res.errs = S.errs.slice(0, 8); save(tag, res); await S.close(); await sleep(6000);
  }
}
({ entry, pipe }[CMD] || pipe)().catch(e => { console.error(e); process.exit(1); });
