// 效能分項量測：開一個「像 iPhone 的頁面」→ 真的按按鈕進鏡頭模式／森林模式（假鏡頭播 3D 假手影片，MediaPipe 真的在辨識）→ 把主迴圈的函式包起來計時。
// 只量、不改遊戲程式：所有的包裝都是量測時用 __sim.dbg（遊戲模組裡的 eval）在記憶體裡換掉的，關掉頁面就沒了。
const L = require('./perf-breakdown-lib.js');

// 主迴圈（index.html 9709 行起）直接呼叫的函式＋它們裡面比較重的子函式。能不能包要看它是不是 function 宣告（const 箭頭函式換不掉，會列在 fail）
const NAMES = ['pauseUi', 'detPause', 'detectPhone', 'headTick', 'debounceHands', 'smoothHands', 'tickState', 'tickFire', 'updateDots', 'updateOcc', 'updatePatch', 'updateVrHands', 'hudText', 'vrTick', 'updateHum', 'perfTick', 'animFire', 'tickMon', 'updateSwordVisual', 'fxWarmBg', 'camFit', 'camFitUndo',
  'handsFromResult', 'assignSlots', 'promotePair', 'wkSend', 'gloveStep', 'roiPass', 'fitOrtho', 'hfFix', 'detSource', 'detShrink', 'classify', 'vrhPose', 'tickLits', 'tickFx3d', 'tickDomes', 'tickPalmSeals', 'tickEnch', 'tickDuo', 'tickStance', 'trail', 'emit', 'bookTick', 'shadowLights', 'vrMon', 'vrAreaTick', 'storyTick', 'gyroTick', 'tickMonP', 'monBarTick', 'monBurnTick', 'drawHud', 'fxLit', 'headPush', 'satUpd', 'tetherRing', 'boom', 'hudFollow', 'newbieTick', 'monHudTick', 'vrHudTick', 'sbTick'];

const INSTALL = `(() => {
  if (globalThis.__PB) return 'already';
  const PB = globalThis.__PB = { frames: [], cur: null, stack: [], gpuPend: [], fi: 0, on: false, depth: 0, ib: [], lastEnd: 0 };
  const now = () => performance.now();
  PB.W = (name, fn) => { const w = function () { const c = PB.cur; if (!c) return fn.apply(this, arguments); const st = PB.stack, rec = { c: 0 }; st.push(rec); const t = now(); try { return fn.apply(this, arguments); } finally { const d = now() - t; st.pop(); c.i[name] = (c.i[name] || 0) + d; c.s[name] = (c.s[name] || 0) + d - rec.c; c.n[name] = (c.n[name] || 0) + 1; if (st.length) st[st.length - 1].c += d; } }; w.__pb = fn; return w; };
  const gl = renderer.getContext(), ext = gl.getExtension('EXT_disjoint_timer_query_webgl2'); PB.tq = !!ext; PB.gl = gl;
  const dbgInfo = gl.getExtension('WEBGL_debug_renderer_info'); PB.gpuName = dbgInfo ? gl.getParameter(dbgInfo.UNMASKED_RENDERER_WEBGL) : '?';
  renderer.info.autoReset = false;
  // 每格的開頭：主迴圈第一個呼叫的是 pauseUi()
  const pu0 = pauseUi;
  PB.begin = () => { const t = now(), c = PB.cur;
    if (c) { c.total = PB.lastEnd - c.t0; c.period = t - c.t0; c.calls = renderer.info.render.calls; c.tris = renderer.info.render.triangles; if (PB.on && c.total > 0) PB.frames.push(c); }
    renderer.info.reset();
    if (ext && PB.gpuPend.length) { const dj = gl.getParameter(ext.GPU_DISJOINT_EXT); for (let k = 0; k < PB.gpuPend.length; k++) { const p = PB.gpuPend[k]; if (gl.getQueryParameter(p.q, gl.QUERY_RESULT_AVAILABLE)) { const ns = gl.getQueryParameter(p.q, gl.QUERY_RESULT); if (!dj) { p.c.g[p.name] = (p.c.g[p.name] || 0) + ns / 1e6; p.c.gd = 1; } gl.deleteQuery(p.q); PB.gpuPend.splice(k--, 1); } else if (PB.fi - p.f > 30) { gl.deleteQuery(p.q); PB.gpuPend.splice(k--, 1); } } }
    PB.fi++; PB.cur = { t0: t, i: {}, s: {}, n: {}, g: {}, heap: performance.memory ? performance.memory.usedJSHeapSize : 0 }; PB.stack.length = 0; };
  const r0 = renderer.render.bind(renderer);
  renderer.render = function (sc, cam) { const c = PB.cur; if (!c) return r0(sc, cam);
    const name = 'render:' + (typeof VR !== 'undefined' && VR.scene && sc === VR.scene ? 'forest' : sc === scene ? 'main' : 'other');
    const top = PB.depth === 0; PB.depth++; let q = null;
    if (top && ext && PB.gq !== false) { q = gl.createQuery(); gl.beginQuery(ext.TIME_ELAPSED_EXT, q); }
    const st = PB.stack, rec = { c: 0 }; st.push(rec); const t = now();
    try { return r0(sc, cam); } finally { if (PB.finish) gl.finish(); const d = now() - t; st.pop(); c.i[name] = (c.i[name] || 0) + d; c.s[name] = (c.s[name] || 0) + d - rec.c; c.n[name] = (c.n[name] || 0) + 1; if (st.length) st[st.length - 1].c += d;
      if (q) { gl.endQuery(ext.TIME_ELAPSED_EXT); PB.gpuPend.push({ q, name, c, f: PB.fi }); } PB.depth--; if (top) PB.lastEnd = now(); } };
  try { renderer.shadowMap.render = PB.W('shadowMap.render', renderer.shadowMap.render); } catch (e) {}
  try { THREE.AnimationMixer.prototype.update = PB.W('AnimationMixer.update', THREE.AnimationMixer.prototype.update); } catch (e) {}
  try { THREE.Skeleton.prototype.update = PB.W('Skeleton.update', THREE.Skeleton.prototype.update); } catch (e) {}
  // createImageBitmap（送圖給 Worker 前，把鏡頭畫面抓成一張點陣圖）：同步呼叫的時間＋等它做完的時間
  const cib0 = globalThis.createImageBitmap;
  globalThis.createImageBitmap = function () { const t = now(), p = cib0.apply(this, arguments), t1 = now(); p.then(() => { if (PB.on) PB.ib.push([t1 - t, now() - t]); }, () => {}); return p; };
  return JSON.stringify({ tq: PB.tq, gpu: PB.gpuName });
})()`;
const SUMMARY = `(() => { const PB = globalThis.__PB, F = PB.frames, n = F.length, keys = new Set(); for (const f of F) for (const k in f.i) keys.add(k);
  const med = a => { const s = [...a].sort((x, y) => x - y); return s.length ? s[s.length >> 1] : 0; }, p95 = a => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.min(s.length - 1, Math.floor(s.length * 0.95))] : 0; }, mean = a => a.reduce((x, y) => x + y, 0) / (a.length || 1), r = v => +v.toFixed(3);
  const items = {}; for (const k of keys) { const inc = F.map(f => f.i[k] || 0), self = F.map(f => f.s[k] || 0), cnt = F.map(f => f.n[k] || 0); items[k] = { incl: r(mean(inc)), self: r(mean(self)), inclMed: r(med(inc)), inclP95: r(p95(inc)), max: r(Math.max(...inc)), calls: r(mean(cnt)) }; }
  const gk = new Set(); for (const f of F) for (const k in f.g) gk.add(k); const gpu = {}; let gsum = [];
  const GF = F.filter(f => f.gd); for (const k of gk) { const a = GF.map(f => f.g[k] || 0); gpu[k] = { mean: r(mean(a)), med: r(med(a)), p95: r(p95(a)) }; }
  gsum = GF.map(f => Object.values(f.g).reduce((x, y) => x + y, 0));
  const tot = F.map(f => f.total), per = F.map(f => f.period); let alloc = 0; for (let j = 1; j < n; j++) { const d = F[j].heap - F[j - 1].heap; if (d > 0) alloc += d; }
  const ib = PB.ib;
  return JSON.stringify({ n, total: { mean: r(mean(tot)), med: r(med(tot)), p95: r(p95(tot)), max: r(Math.max(...tot)) }, period: { mean: r(mean(per)), med: r(med(per)), p95: r(p95(per)), max: r(Math.max(...per)) }, fps: r(1000 / mean(per)), over20: per.filter(x => x > 20).length, over34: per.filter(x => x > 34).length,
    gpuN: GF.length, gpuTotal: { mean: r(mean(gsum)), med: r(med(gsum)), p95: r(p95(gsum)) }, gpu, calls: r(med(F.map(f => f.calls))), tris: r(med(F.map(f => f.tris))), allocMBps: r(alloc / 1048576 / ((F[n - 1].t0 - F[0].t0) / 1000 || 1)), heapMB: r((F[n - 1].heap || 0) / 1048576),
    ib: { n: ib.length, sync: r(mean(ib.map(x => x[0]))), done: r(mean(ib.map(x => x[1]))), doneP95: r(p95(ib.map(x => x[1]))) }, items }); })()`;

async function open(o = {}) {
  const S = { o }, srv = o.srv || (S.ownSrv = await L.serve()), port = srv.port;
  const vid = o.video === false ? null : await L.handVideo(port, { w: 960, h: 1280, two: o.two });
  const b = S.b = await L.launch({ gpu: o.gpu || 'low', video: vid, headless: o.headless });
  const ctx = S.ctx = await b.newContext({ ...L.IPHONE, ...(o.ctx || {}) });
  if (o.route) await ctx.route(o.route[0], o.route[1]);   // forest-draw-probe 用：把壓縮版 three.js 換成沒壓縮的（取樣看得到函式名稱）
  // 假鏡頭：照 iPhone 直拿的樣子給 960×1280（遊戲要的是「原生 4:3 全幅，直拿時手機自己轉成直的」；Chrome 的假鏡頭不會自己轉，這裡在量測端指定）
  await ctx.addInitScript(() => { const md = navigator.mediaDevices, g0 = md.getUserMedia.bind(md); md.getUserMedia = c => g0(c && c.video ? { ...c, video: { width: { exact: 960 }, height: { exact: 1280 } } } : c).catch(() => g0(c)); });
  if (o.init) await ctx.addInitScript(o.init);
  const p = S.p = await ctx.newPage(); S.errs = [];
  p.on('console', m => { if (m.type() === 'error' && !/XNNPACK|GL_INVALID|favicon/.test(m.text())) S.errs.push(m.text().slice(0, 200)); }); p.on('pageerror', e => S.errs.push('pageerror ' + String(e).slice(0, 300)));
  S.cdp = await ctx.newCDPSession(p); await S.cdp.send('Performance.enable'); S.bcdp = await b.newBrowserCDPSession();
  S.D = x => p.evaluate(x => { try { return __sim.dbg(x); } catch (e) { return 'ERR ' + e.message; } }, x);
  S.J = async x => { const v = await S.D(`JSON.stringify(${x})`); try { return JSON.parse(v); } catch (e) { return v; } };
  S.thr = async k => { await S.cdp.send('Emulation.setCPUThrottlingRate', { rate: k }); S.rate = k; };
  if (o.thr0) await S.thr(o.thr0);
  const q = `sim&qpick=0&q=${o.q || 'low'}&fq=${o.fq || 'low'}${o.query ? '&' + o.query : ''}`;
  const T = S.T = { t0: Date.now() }; const el = () => Date.now() - T.t0;
  await p.goto(`http://127.0.0.1:${port}/index.html?${q}`, { waitUntil: 'load' }); T.load = el();
  await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 180000 }); T.ready = el();
  await p.waitForTimeout(o.menuWait ?? 2500);
  if (o.mode) await S.enter(o.mode);
  return S;
}
function attach(S) {
  const p = S.p;
  S.close = async () => { try { await S.b.close(); } catch (e) {} if (S.ownSrv) S.ownSrv.close(); };
  // 進模式：真的按主選單的按鈕（cam＝手機鏡頭模式、forest＝VR 森林模式），記下每個階段的時間
  S.enter = async mode => { const T = S.T, c0 = Date.now(); T.click = c0 - T.t0; const el = () => Date.now() - c0;
    await p.evaluate(m => document.getElementById(m === 'cam' ? 'camBtn' : 'vrBtn').click(), mode);
    const seen = {}, mark = (k, v) => { if (v && seen[k] == null) seen[k] = el(); };
    for (let n = 0; n < 6000; n++) { const s = await S.J('{ mode, warm: WARM.on, lm: !!landmarker, wk: WK.st, det: WK.det || 0, hands: lastHands.filter(vis).length, vr: !!(MON.vr && VR.scene), glb: typeof GLB_WAIT !== "undefined" ? GLB_WAIT : null, bg: WARM.bg.length + WARM.cq1.length, v: video.readyState }');
      if (typeof s !== 'object') { await p.waitForTimeout(100); continue; }
      mark('模式切到 phone（鏡頭開好、辨識器建好）', s.mode === 'phone'); mark('預熱遮罩開始', s.warm); if (seen['預熱遮罩開始'] != null) mark('預熱遮罩結束（可以玩）', !s.warm && s.mode === 'phone'); mark('第一次辨識有結果', s.det > 0); mark('看到手', s.hands > 0); mark('Worker 開始比對', s.wk === 'check' || s.wk === 'roi' || s.wk === 'on'); mark('辨識換到 Worker', s.wk === 'on'); mark('背景著色器編完', s.mode === 'phone' && !s.warm && s.det > 0 && s.bg === 0); mark('Worker 不能用', s.wk === 'dead');
      if (s.mode === 'phone' && !s.warm && s.det > 3 && (s.wk === 'on' || s.wk === 'dead') && s.bg === 0) break; if (el() > (S.o.enterMax || 150000)) break; await p.waitForTimeout(50); }
    T.enter = seen; S.st0 = await S.J('{ mode, wk: WK.st, why: WK.why, vw: video.videoWidth, vh: video.videoHeight, bw: WK.bw, bh: WK.bh, MOBILE, LOWFX, QUAL, FXQUAL, FXQ_ON, FX_STYLE, card: !!globalThis.__fxqCard, MAXH, nh: HP_NH, roi: HP_ROI, hp: hpLv(), DET_K, warm: WARM.stat || null, shadow: SHADOW.on, vr: !!MON.vr, ar: !!MON.ar }');
    return seen; };
  S.install = async () => { const r = await S.D(INSTALL); const ok = [], fail = [];
    for (const n of NAMES) { const v = await S.D(`(() => { try { if (typeof ${n} !== 'function') return 'none'; if (${n}.__pb) return 'ok'; ${n} = __PB.W('${n}', ${n}); return 'ok'; } catch (e) { return 'fail'; } })()`); (v === 'ok' ? ok : fail).push(n + (v === 'ok' ? '' : ':' + v)); }
    await S.D(`pauseUi = (f => function () { __PB.begin(); return f.apply(this, arguments); })(pauseUi); 1`);
    S.inst = { info: r, ok, fail }; return S.inst; };
  // 鎖住自動降級（不然量到一半解析度、特效量自己變）；dpr 給數字就固定在那個值
  S.lock = async (dpr) => S.D(`PERF.hold = 1e9; fxqSet(FXQ0); ${dpr ? `dprSet(${dpr})` : 'dprSet(DPR_MAX)'}; PERF.hold = 1e9; JSON.stringify({ dpr: dprCur, FXQ, cw: canvas.width, ch: canvas.height })`);
  S.proc = async () => { try { const r = await S.bcdp.send('SystemInfo.getProcessInfo'); const o = {}; for (const x of r.processInfo) o[x.type] = (o[x.type] || 0) + x.cpuTime; return o; } catch (e) { return {}; } };
  S.metrics = async () => { const m = await S.cdp.send('Performance.getMetrics'); return Object.fromEntries(m.metrics.map(x => [x.name, x.value])); };
  // 量 n 格：回傳每格平均（毫秒）。each：每格要在頁面裡跑的 JS（放特效用），every：每幾格跑一次
  S.measure = async (label, n = 300, o = {}) => {
    await S.D(`__PB.frames = []; __PB.ib = []; __PB.finish = ${!!o.finish}; __PB.gq = ${o.gq !== false}; __PB.on = true; 1`);
    const d0 = await S.J('{ det: WK.det || 0, t: performance.now(), n: WK.n || 0 }'), m0 = await S.metrics(), pr0 = await S.proc(), w0 = Date.now();
    for (let k = 0; k < 4000; k++) { if (o.each && k % (o.every || 1) === 0) await S.D(o.each); const c = await S.D('__PB.frames.length'); if (c >= n || Date.now() - w0 > (o.max || 60000)) break; await p.waitForTimeout(o.each ? 30 : 100); }
    await S.D('__PB.on = false; 1');
    const d1 = await S.J('{ det: WK.det || 0, t: performance.now(), msW: WK.msW, msR: WK.msR, rt: WK.rt, hps: HPS.ms, wk: WK.st, why: WK.why, hands: lastHands.filter(vis).length, ball: C.filter(c => c.st === "ball").length, shots: shots.length, lfx: lfx.length, parts: parts.length, fx3d: fx3dLive.length, mon: MON.list.length, dpr: dprCur, FXQ, cw: canvas.width, ch: canvas.height, progs: renderer.info.programs.length, tex: renderer.info.memory.textures, geo: renderer.info.memory.geometries, skip: HPS.skip }'), m1 = await S.metrics(), pr1 = await S.proc();
    const sum = JSON.parse(await S.D(SUMMARY)), sec = (d1.t - d0.t) / 1000;
    sum.label = label; sum.thr = S.rate || 1; sum.sec = +sec.toFixed(2); sum.detHz = +((d1.det - d0.det) / sec).toFixed(2); sum.state = d1;
    sum.cdp = { script: +((m1.ScriptDuration - m0.ScriptDuration) * 1000 / sum.n).toFixed(3), layout: +((m1.LayoutDuration - m0.LayoutDuration) * 1000 / sum.n).toFixed(3), style: +((m1.RecalcStyleDuration - m0.RecalcStyleDuration) * 1000 / sum.n).toFixed(3), task: +((m1.TaskDuration - m0.TaskDuration) * 1000 / sum.n).toFixed(3), layoutCount: +((m1.LayoutCount - m0.LayoutCount) / sum.n).toFixed(2), styleCount: +((m1.RecalcStyleCount - m0.RecalcStyleCount) / sum.n).toFixed(2), nodes: m1.Nodes, heapMB: +(m1.JSHeapUsedSize / 1048576).toFixed(1) };
    sum.proc = {}; for (const k in pr1) sum.proc[k] = +(((pr1[k] - (pr0[k] || 0)) / sec) * 100).toFixed(1);   // 每個行程吃掉幾 % 的一顆 CPU 核心（renderer＝網頁＋Worker，gpu＝顯示卡行程）
    return sum; };
  S.shot = async f => { try { await p.screenshot({ path: f, type: 'jpeg', quality: 60 }); } catch (e) {} };
  // 手上拿火球：用遊戲自己的 castSkill（跟比出「火訣→張開」之後走的是同一個函式），放在目前偵測到的那隻手上
  S.ball = async () => S.D(`(() => { const i = lastHands.findIndex(h => vis(h)); if (i < 0) return 'nohand'; if (C[i].st === 'ball') return 'ball'; const sk = SKILLS.find(s => s.kind === 'orb' && !s.multiEl && s.el === 0 && s.seq.length === 2); if (!sk) return 'nosk'; castSkill(i, C[i], { ...sk }, lastHands); return C[i].st + ':' + sk.name; })()`);
  S.clearFx = async () => S.D(`(() => { try { clearFire(); } catch (e) {} for (const c of C) { if (c.st === 'ball') c.st = 'none'; } return shots.length + '/' + lfx.length; })()`);
  // 森林的怪物：停掉自動出怪，清空後放「正好 n 隻」不同種的在前方 6～12 公尺，定住不走（遊戲一次會生一群，多的馬上收掉）
  S.mons = async n => S.D(`(() => { try { if (NEWBIE.on) newbieEnd(false); } catch (e) {} MON.breakT = 1e9; MON.queue.length = 0; monClear(); const ty = ['slime', 'bat', 'golem', 'icehog', 'crow', 'lizard', 'mole', 'knight', 'skeleton', 'jiangshi']; for (let j = 0; j < ${n}; j++) { monSpawn(ty[j % ty.length]); while (MON.list.length > j + 1) { const x = MON.list.pop(); x.hp = 0; monFree(x); } const m = MON.list[j]; if (m && m.w) { m.w.x = VR.px + (j - (${n} - 1) / 2) * 1.6; m.w.z = VR.pz - 6 - (j % 3) * 2.5; m.sp = 0; m.hp = m.maxHp = 1e6; } } MON.breakT = 1e9; return MON.list.map(m => m.type).join(','); })()`);
  return S;
}
module.exports = { open: async o => { const mode = o.mode; const S0 = {}; const S = await (async () => { const s = await open({ ...o, mode: null }); return attach(s); })(); if (mode) await S.enter(mode); return S; }, NAMES };
