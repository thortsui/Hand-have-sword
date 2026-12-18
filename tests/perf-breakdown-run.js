// 效能分項量測主程式（2026-12-18，V0.3.35）。只量、不改遊戲。說明與結果：docs/experiments/perf_breakdown/REPORT.md
// 用法：node tests/perf-breakdown-run.js <matrix|ablate|startup> [cam|forest|both] [組合，例如 low-low,high-high]
//   環境變數：GPU=low（內顯，預設）｜high（獨顯）　FRAMES=300　THRS=1,4（主執行緒 CPU 降速倍數）
//   matrix ：建模畫質 × 特效畫質 四種組合 × 各種狀態，每格各函式耗時（包函式計時）＋GPU 時間（計時查詢）
//   ablate ：拿掉法：一次關一個項目，看 GPU 時間／整格時間／辨識速度差多少
//   startup：從按下按鈕到可以玩，各階段時間、下載了什麼
const fs = require('fs'), path = require('path'), X = require('./perf-breakdown-session.js');
const [, , CMD = 'matrix', MODES = 'both', COMBOS = 'low-low,low-high,high-low,high-high'] = process.argv;
const GPU = process.env.GPU || 'low', FR = +(process.env.FRAMES || 300), THRS = (process.env.THRS || '1,4').split(',').map(Number);
const OUT = path.join(__dirname, '../docs/experiments/perf_breakdown/data'), SHOTS = process.env.SHOTS || '';
fs.mkdirSync(OUT, { recursive: true });
const modes = MODES === 'both' ? ['cam', 'forest'] : MODES.split(','), combos = COMBOS.split(',').map(s => s.split('-'));
const save = (name, o) => fs.writeFileSync(path.join(OUT, name + '.json'), JSON.stringify(o, null, 1));
const brief = m => `${m.label}｜x${m.thr}｜整格 ${m.total.mean}ms（P95 ${m.total.p95}）｜${m.fps}fps｜GPU ${m.gpuTotal.med}/${m.gpuTotal.mean}ms｜draw ${m.calls} 三角形 ${m.tris}｜辨識 ${m.detHz}/s ${m.state.msW ? m.state.msW.toFixed(1) : '-'}ms｜球${m.state.ball} 怪${m.state.mon}`;
// 飛行的球＋爆炸：每 0.4 秒從手上射一顆火球、在旁邊炸一次（用遊戲自己的 makeOrb／shots／boom）
const FXLOOP = `(() => { const i = lastHands.findIndex(h => vis(h)), p = (i >= 0 && palmSpot(i)) || new V3(0, 0, 0); if (shots.length < 4) shots.push({ m: makeOrb(0, 33), el: 0, pos: p.clone(), dir: (MON.vr ? new V3(0.25, 0.35, -0.9) : new V3(0.5, 0.7, 0)).normalize(), speed: MON.vr ? 8 : 1.6, D: FB_D, age: 0, life: 1.4, em: {} }); boom(p.clone().add(MON.vr ? new V3(0.3, 0.3, -1.5) : new V3(-0.2, 0.25, 0)), 1, 0); return shots.length; })()`;
const FXOPT = { each: FXLOOP, every: 12 };

async function matrix() {
  for (const mode of modes) for (const [q, fq] of combos) {
    const tag = `matrix_${mode}_${q}-${fq}_${GPU}`; console.log('=====', tag);
    const S = await X.open({ gpu: GPU, mode, q, fq }), res = { tag, mode, q, fq, gpu: GPU, date: new Date().toISOString(), T: S.T, st0: S.st0, runs: [] };
    res.inst = await S.install(); res.lock = await S.lock(); console.log(JSON.stringify(S.st0), res.lock, '包不到：' + res.inst.fail.join(','));
    if (mode === 'forest') { await S.mons(0); } await S.p.waitForTimeout(2500);
    const run = async (label, o) => { for (const k of THRS) { await S.thr(k); await S.p.waitForTimeout(800); const m = await S.measure(label, FR, { ...(o || {}), max: 90000 }); res.runs.push(m); console.log(brief(m)); } await S.thr(1); if (SHOTS) await S.shot(path.join(SHOTS, `${tag}_${label}.jpg`)); };
    await run('沒有拿球');
    console.log('球', await S.ball()); await S.p.waitForTimeout(1500); await run('手上拿火球');
    await S.clearFx(); await S.p.waitForTimeout(500); await run('飛行的球＋爆炸', FXOPT); await S.clearFx(); await S.p.waitForTimeout(1500);
    if (mode === 'forest') {
      console.log('怪', await S.mons(5)); await S.p.waitForTimeout(2500); await run('5 隻怪、沒有拿球');
      console.log('球', await S.ball()); await S.p.waitForTimeout(1500); await run('5 隻怪＋手上拿火球');
      await S.clearFx(); await run('5 隻怪＋飛行的球＋爆炸', FXOPT);
    }
    res.errs = S.errs.slice(0, 10); save(tag, res); await S.close();
  }
}

// ---------- 拿掉法 ----------
// 每一項：[名稱, 關掉的 JS, 還原的 JS]。都在量測頁的記憶體裡做，不動檔案。
const hideSet = (name, pick) => [name, `(() => { const a = []; ${pick}; __PB.hid = a.filter(o => o.visible); for (const o of __PB.hid) o.visible = false; return __PB.hid.length; })()`, `(() => { for (const o of __PB.hid || []) o.visible = true; __PB.hid = null; })()`];
const ABL_COMMON = [
  ['解析度 pixelRatio 1.5 → 1.0', 'dprSet(1); PERF.hold = 1e9; canvas.width + "x" + canvas.height', 'dprSet(DPR_MAX); PERF.hold = 1e9; 1'],
  ['解析度 pixelRatio 1.5 → 0.75', 'dprSet(0.75); PERF.hold = 1e9; canvas.width + "x" + canvas.height', 'dprSet(DPR_MAX); PERF.hold = 1e9; 1'],
  hideSet('3D 手模型（vrh，含 skinning）', 'space.traverse(o => { if (o.isSkinnedMesh) { let g = o; while (g.parent && g.parent !== space) g = g.parent; if (!a.includes(g)) a.push(g); } })'),
  hideSet('骨骼點線（關節點 InstancedMesh＋骨架線）', 'for (const o of space.children) if ((o.isInstancedMesh && o.count > 1) || o.isLineSegments) a.push(o)'),
  hideSet('手上／飛行的特效全部（space 裡 renderOrder ≥ 30 的東西）', 'space.traverse(o => { if ((o.isMesh || o.isPoints || o.isLine || o.isSprite) && o.renderOrder >= 30) a.push(o); })'),
  ['鏡頭畫面 <video> 不顯示（只量合成成本；辨識照常）', 'video.style.visibility = "hidden"; 1', 'video.style.visibility = ""; 1'],
  ['HUD／DOM 全部隱藏（#phoneHud、#phoneCtl、怪物 HUD）', '__PB.hud = [...document.querySelectorAll("body > *")].filter(e => e !== canvas && e.tagName !== "VIDEO" && e.tagName !== "SCRIPT" && getComputedStyle(e).display !== "none"); for (const e of __PB.hud) e.style.visibility = "hidden"; __PB.hud.length', 'for (const e of __PB.hud) e.style.visibility = ""; 1'],
];
const ABL_FOREST = [
  hideSet('森林場景整個不畫（forest2 root）', 'a.push(VR.forest.root)'),
  hideSet('怪物全部不畫', 'for (const m of MON.list) { a.push(m.g); if (m.sh) a.push(m.sh); }'),
  ['霧關掉（scene.fog）', '__PB.fog = VR.scene.fog; VR.scene.fog = null; VR.scene.traverse(o => { if (o.material) [].concat(o.material).forEach(m => { m.needsUpdate = true; }); }); 1', 'VR.scene.fog = __PB.fog; VR.scene.traverse(o => { if (o.material) [].concat(o.material).forEach(m => { m.needsUpdate = true; }); }); 1'],
  ['陰影打開（SHADOW.on，手機預設是關的）', 'SHADOW.on = true; shadowApply(); for (const m of MON.list) monShadow(m); 1', 'SHADOW.on = false; shadowApply(); for (const m of MON.list) monShadow(m); 1'],
  ['怪物 5 → 10 隻', `(() => { const ty = ['lizard', 'mole', 'knight', 'skeleton', 'jiangshi']; __PB.m0 = MON.list.length; for (let j = 0; j < 5; j++) { monSpawn(ty[j]); const m = MON.list[MON.list.length - 1]; if (m && m.w) { m.w.x = VR.px + (j - 2) * 1.7; m.w.z = VR.pz - 13 - (j % 2) * 2; m.sp = 0; m.hp = m.maxHp = 1e6; } } MON.breakT = 1e9; return MON.list.length; })()`, `(() => { while (MON.list.length > __PB.m0) { const m = MON.list.pop(); m.hp = 0; monFree(m); } return MON.list.length; })()`],
];
async function ablate() {
  for (const mode of modes) for (const [q, fq] of combos) {
    const tag = `ablate_${mode}_${q}-${fq}_${GPU}`; console.log('=====', tag);
    const S = await X.open({ gpu: GPU, mode, q, fq }), res = { tag, mode, q, fq, gpu: GPU, date: new Date().toISOString(), st0: S.st0, rows: [] };
    await S.install(); res.lock = await S.lock();
    if (mode === 'forest') await S.mons(5); await S.p.waitForTimeout(2500); console.log('球', await S.ball()); await S.p.waitForTimeout(1500);
    const pick = (label, m) => ({ label, total: m.total.mean, totalP95: m.total.p95, period: m.period.mean, fps: m.fps, gpuMed: m.gpuTotal.med, gpuMean: m.gpuTotal.mean, gpuP95: m.gpuTotal.p95, gpuBy: m.gpu, renderCpu: +Object.entries(m.items).filter(([k]) => k.startsWith('render:')).reduce((a, [, v]) => a + v.incl, 0).toFixed(3), calls: m.calls, tris: m.tris, detHz: m.detHz, msW: m.state.msW && +m.state.msW.toFixed(1), msR: m.state.msR && +m.state.msR.toFixed(1), procGPU: m.proc.GPU, procRenderer: m.proc.renderer, ball: m.state.ball, hands: m.state.hands, mon: m.state.mon, cw: m.state.cw, ch: m.state.ch });
    const M = async (label, o) => { const r = pick(label, await S.measure(label, FR, o)); res.rows.push(r); console.log(`${label}｜整格 ${r.total}｜GPU 中位 ${r.gpuMed} 平均 ${r.gpuMean}｜畫 CPU ${r.renderCpu}｜draw ${r.calls}｜辨識 ${r.detHz}/s ${r.msW}ms｜GPU 行程 ${r.procGPU}%｜球${r.ball} 手${r.hands}`); return r; };
    // A. 辨識照常跑（真實情況）：基準
    await M('A 基準（辨識照常）');
    // B. 把畫面整個不畫：看辨識少了「跟畫面搶顯示卡」之後快多少
    await S.D(`scene.visible = false; if (VR.scene) VR.scene.visible = false; 1`); await S.p.waitForTimeout(3000); await M('B 完全不畫 3D 畫面（場景整個隱藏，只剩清畫面；辨識照常）'); await S.D(`scene.visible = true; if (VR.scene) VR.scene.visible = true; 1`); await S.p.waitForTimeout(1000);
    // B2／B3：畫面只畫一半的格數（30 fps）、解析度降到 1.0／0.75：辨識能快多少（＝把顯示卡讓給辨識的效果）
    await S.D(`__PB.r1 = renderer.render; __PB.sk = 0; renderer.render = function (a, b) { if (MON.vr ? ((a === VR.scene ? ++__PB.sk : __PB.sk) % 2) : (++__PB.sk % 2)) return; return __PB.r1.call(renderer, a, b); }; 1`); await S.p.waitForTimeout(3000); await M('B2 3D 畫面隔一格才畫（30 fps，辨識照常）'); await S.D(`renderer.render = __PB.r1; 1`); await S.p.waitForTimeout(1000);
    await S.D('dprSet(1); PERF.hold = 1e9; 1'); await S.p.waitForTimeout(3000); await M('B3 pixelRatio 1.0（辨識照常）'); await S.D('dprSet(0.75); PERF.hold = 1e9; 1'); await S.p.waitForTimeout(3000); await M('B4 pixelRatio 0.75（辨識照常）'); await S.D('dprSet(DPR_MAX); PERF.hold = 1e9; 1'); await S.p.waitForTimeout(1500);
    // B5：設定「手部辨識」改成平衡／省電（遊戲現有的設定，走設定選單同一個函式）
    for (const lv of ['balance', 'eco']) { await S.D(`SETTINGS.handPerf = '${lv}'; hpApply(); 1`); await S.p.waitForTimeout(6000); await M(`B5 設定「手部辨識」＝${lv === 'balance' ? '平衡' : '省電'}（畫面上一隻手）`); }
    await S.D(`SETTINGS.handPerf = 'quality'; hpApply(); 1`); await S.p.waitForTimeout(6000); await M('A 基準（辨識照常）切回品質優先後');
    // C. 辨識凍結（每格重複用最後一次的結果、不再送圖）：顯示卡只剩畫面在用，GPU 時間才乾淨，下面的拿掉法都在這個狀態做
    await S.D(`detectPhone = (f => function () { if (__PB.freeze) return __PB.lastDet || null; const r = f.apply(this, arguments); if (r) __PB.lastDet = r; return r; })(detectPhone); 1`); await S.p.waitForTimeout(600);
    await S.D('__PB.freeze = true; 1'); await S.p.waitForTimeout(2500);
    const base = await M('C 基準（辨識凍結）');
    const list = [...(mode === 'forest' ? ABL_FOREST : []), ...ABL_COMMON];
    for (const [name, off, on] of list) { const r0 = await S.D(off); await S.p.waitForTimeout(1500); const r = await M('C−' + name); r.off = String(r0).slice(0, 60); r.dGpu = +(base.gpuMed - r.gpuMed).toFixed(3); r.dCpu = +(base.total - r.total).toFixed(3); await S.D(on); await S.p.waitForTimeout(1200); }
    if (mode === 'forest') {   // 森林場景裡每一個直接子物件各關一次
      const kids = await S.J(`VR.forest.root.children.map((o, j) => { let t = 0, n = 0; o.traverse(x => { if (x.isMesh) { n++; const g = x.geometry, c = g.index ? g.index.count : (g.attributes.position ? g.attributes.position.count : 0); t += (c / 3) * (x.isInstancedMesh ? x.count : 1); } }); const m = o.material && [].concat(o.material)[0]; return { j, vis: o.visible, name: o.name || '', type: o.type, geo: o.geometry ? o.geometry.type : '', mat: m ? m.type : '', tr: m ? !!m.transparent : null, at: m ? m.alphaTest : null, side: m ? m.side : null, map: m && m.map ? (m.map.image ? (m.map.image.width + 'x' + m.map.image.height) : 'y') : '', inst: o.isInstancedMesh ? o.count : 0, meshes: n, tris: Math.round(t), ro: o.renderOrder }; })`);
      res.kids = kids;
      for (const kd of kids) { if (!kd.vis || (!kd.meshes)) continue; const name = `森林子物件 #${kd.j} ${kd.name || kd.geo}／${kd.mat}／${kd.tris} 三角形${kd.inst ? '／' + kd.inst + ' 份' : ''}${kd.tr ? '／透明' : ''}`;
        await S.D(`VR.forest.root.children[${kd.j}].visible = false; 1`); await S.p.waitForTimeout(500); const r = await M('C−' + name, { max: 30000 }); r.dGpu = +(base.gpuMed - r.gpuMed).toFixed(3); r.dCpu = +(base.total - r.total).toFixed(3); r.kid = kd; await S.D(`VR.forest.root.children[${kd.j}].visible = true; 1`); }
    }
    await M('C 基準（辨識凍結）再量一次');
    await S.D('__PB.freeze = false; 1'); await S.p.waitForTimeout(2500); await M('A 基準（辨識照常）再量一次');
    res.errs = S.errs.slice(0, 10); save(tag, res); await S.close();
  }
}

// ---------- 啟動階段 ----------
const SU_INIT = () => { window.__lt = []; try { new PerformanceObserver(l => { for (const e of l.getEntries()) window.__lt.push([Math.round(e.startTime), Math.round(e.duration)]); }).observe({ entryTypes: ['longtask'] }); } catch (e) {} };
const SU_NAMES = ['startCamMode', 'startCam', 'startCamAR', 'camWide', 'camMax', 'playCam', 'ensureLandmarker', 'prepDetector', 'mainDetMake', 'wkStart', 'roiMake', 'vrSetup', 'vrBuild', 'monSetup', 'fxWarmStart', 'fxWarmTick', 'fxWarmBg', 'fxWarmList', 'glbGo', 'prStart', 'fitOrtho', 'headPrefetch', 'shadowApply', 'fx3dLoad', 'fx3dInit', 'gyroAsk', 'newbieStart', 'bookOpen', 'bookBuild'];
async function startup() {
  for (const mode of modes) for (const [q, fq] of combos) for (const thr of THRS) {
    const tag = `startup_${mode}_${q}-${fq}_${GPU}_x${thr}`; console.log('=====', tag);
    const S = await X.open({ gpu: GPU, q, fq, init: SU_INIT, thr0: thr, menuWait: 4000 }), p = S.p;
    const menu = await S.J('{ lm: !!landmarker, wk: WK.st, mp: !!(mpLib && mpLib.buf), mpProg }');
    // 包起來記時間：同步的部分（卡住畫面的時間）＋非同步到完成的時間
    await S.D(`globalThis.__SU = { ev: [], t0: 0 }; 1`); const ok = [];
    for (const n of SU_NAMES) { const v = await S.D(`(() => { try { if (typeof ${n} !== 'function') return 'none'; ${n} = (f => function () { const t = performance.now(), r = f.apply(this, arguments), s = performance.now() - t, e = { n: '${n}', at: Math.round(t), sync: +s.toFixed(1) }; __SU.ev.push(e); if (r && typeof r.then === 'function') r.then(() => { e.done = Math.round(performance.now() - t); }, () => { e.done = -1; }); return r; })(${n}); return 'ok'; } catch (e) { return 'fail'; } })()`); if (v === 'ok') ok.push(n); }
    const r0 = await p.evaluate(() => performance.getEntriesByType('resource').length), tClick = await p.evaluate(() => performance.now());
    const seen = await S.enter(mode), tEnd = await p.evaluate(() => performance.now());
    const ev = await S.J(`(() => { const m = {}; for (const e of __SU.ev) { const o = m[e.n] || (m[e.n] = { n: 0, sync: 0, maxSync: 0, first: e.at, done: 0 }); o.n++; o.sync += e.sync; o.maxSync = Math.max(o.maxSync, e.sync); if (e.done > o.done) o.done = e.done; } for (const k in m) m[k].sync = +m[k].sync.toFixed(1); return m; })()`);
    const net = await p.evaluate(r0 => { const by = {}; const all = performance.getEntriesByType('resource'); const f = (list, key) => { for (const e of list) { const ext = (e.name.split('?')[0].match(/\.([a-z0-9]+)$/i) || [0, '其他'])[1].toLowerCase(), o = by[key + ext] || (by[key + ext] = { n: 0, kb: 0, ms: 0, big: '' , bigKb: 0 }); o.n++; const kb = (e.encodedBodySize || e.transferSize || 0) / 1024; o.kb += kb; o.ms += e.duration; if (kb > o.bigKb) { o.bigKb = kb; o.big = e.name.split('/').slice(-2).join('/').slice(0, 60); } } }; f(all.slice(0, r0), '選單前｜'); f(all.slice(r0), '進模式後｜'); for (const k in by) { by[k].kb = Math.round(by[k].kb); by[k].ms = Math.round(by[k].ms); by[k].bigKb = Math.round(by[k].bigKb); } return by; }, r0);
    const lt = await p.evaluate(tc => window.__lt.filter(x => x[0] >= tc - 50), tClick);
    const st = await S.J('{ warm: WARM.stat || null, progs: renderer.info.programs.length, tex: renderer.info.memory.textures, geo: renderer.info.memory.geometries, wk: WK.st, why: WK.why, hzM: WK.hzM, hzW: WK.hzW, msW: WK.msW, hps: HPS.ms, dpr: dprCur, FXQ }');
    const res = { tag, mode, q, fq, thr, gpu: GPU, date: new Date().toISOString(), 選單時: menu, T: S.T, 階段ms: seen, 總共ms: Math.round(tEnd - tClick), 長工作: { 次數: lt.length, 合計ms: lt.reduce((a, b) => a + b[1], 0), 最長ms: Math.max(0, ...lt.map(x => x[1])), 清單: lt.map(x => [Math.round(x[0] - tClick), x[1]]) }, 函式: ev, 下載: net, 結束時: st, st0: S.st0, errs: S.errs.slice(0, 8) };
    console.log(JSON.stringify(seen)); console.log('長工作', res.長工作.次數, res.長工作.合計ms, res.長工作.最長ms, '｜', Object.entries(ev).filter(([, v]) => v.sync > 20 || v.done > 200).map(([k, v]) => `${k} 同步${v.sync}/完成${v.done}`).join('　'));
    save(tag, res); await S.close();
  }
}
// ---------- GPU 分項（拿掉法，放大版）----------
// 內顯畫這個遊戲只要 2～3 毫秒，一個一個關掉的差距比量測的抖動還小。所以這裡把解析度拉到 pixelRatio 3（1179×2556＝iPhone 螢幕的實際像素數，是遊戲平常的 4 倍），
// 讓「跟像素數成正比」的成本放大；辨識凍結（顯示卡只剩畫面在用）；每一項都「基準 → 關掉 → 還原」各量一次，用緊鄰的基準相減（避免顯示卡頻率飄移）。
// 這張表只能看「GPU 畫面時間裡各項的比例」，毫秒數是 4 倍像素下的，不是遊戲平常的。
async function gpu() {
  const DPR = +(process.env.DPR || 3), N = +(process.env.FRAMES || 200);
  for (const mode of modes) for (const [q, fq] of combos) {
    const tag = `gpu_${mode}_${q}-${fq}_${GPU}_dpr${DPR}`; console.log('=====', tag);
    const S = await X.open({ gpu: GPU, mode, q, fq }), res = { tag, mode, q, fq, gpu: GPU, dpr: DPR, date: new Date().toISOString(), st0: S.st0, rows: [] };
    await S.install(); await S.lock();
    if (mode === 'forest') console.log('怪', await S.mons(5)); await S.p.waitForTimeout(2500); console.log('球', await S.ball()); await S.p.waitForTimeout(1500);
    await S.D(`detectPhone = (f => function () { if (__PB.freeze) return __PB.lastDet || null; const r = f.apply(this, arguments); if (r) __PB.lastDet = r; return r; })(detectPhone); 1`); await S.p.waitForTimeout(600);
    await S.D('__PB.freeze = true; 1'); res.canvas = await S.D(`dprSet(${DPR}); PERF.hold = 1e9; canvas.width + 'x' + canvas.height`); await S.p.waitForTimeout(3000);
    const G = async label => { const m = await S.measure(label, N, { max: 40000 }); return { gpu: m.gpuTotal.med, gpuMean: m.gpuTotal.mean, by: Object.fromEntries(Object.entries(m.gpu).map(([k, v]) => [k, v.med])), cpu: m.total.mean, calls: m.calls, tris: m.tris, fps: +m.fps.toFixed(1), ball: m.state.ball, mon: m.state.mon, hands: m.state.hands }; };
    const list = [...(mode === 'forest' ? ABL_FOREST.filter(x => !/陰影|10 隻/.test(x[0])) : []), ...ABL_COMMON.filter(x => !/pixelRatio|video|HUD/.test(x[0]))];
    if (mode === 'forest') { const kids = await S.J(`VR.forest.root.children.map((o, j) => { let t = 0, n = 0; o.traverse(x => { if (x.isMesh) { n++; const g = x.geometry, c = g.index ? g.index.count : (g.attributes.position ? g.attributes.position.count : 0); t += (c / 3) * (x.isInstancedMesh ? x.count : 1); } }); const m = o.material && [].concat(o.material)[0]; return { j, vis: o.visible, name: o.name || '', geo: o.geometry ? o.geometry.type : o.type, mat: m ? m.type : '', tr: m ? !!m.transparent : false, inst: o.isInstancedMesh ? o.count : 0, meshes: n, tris: Math.round(t) }; })`); res.kids = kids;
      for (const kd of kids) if (kd.vis && kd.meshes) list.push([`森林子物件 #${kd.j} ${kd.name || kd.geo}／${kd.mat}／${kd.tris} 三角形${kd.inst ? '／' + kd.inst + ' 份' : ''}${kd.tr ? '／透明' : ''}`, `VR.forest.root.children[${kd.j}].visible = false; 1`, `VR.forest.root.children[${kd.j}].visible = true; 1`]); }
    for (const [name, off, on] of list) { const b = await G('基準'); const r0 = await S.D(off); await S.p.waitForTimeout(700); const r = await G(name); await S.D(on); await S.p.waitForTimeout(500);
      const row = { name, base: b.gpu, off: r.gpu, d: +(b.gpu - r.gpu).toFixed(3), share: +((b.gpu - r.gpu) / b.gpu).toFixed(4), dCpu: +(b.cpu - r.cpu).toFixed(3), baseCpu: b.cpu, calls: [b.calls, r.calls], tris: [b.tris, r.tris], fps: b.fps, ball: b.ball, mon: b.mon, hands: b.hands, hid: String(r0).slice(0, 20) }; res.rows.push(row);
      console.log(`${name}｜基準 ${b.gpu} → ${r.gpu}｜差 ${row.d}（${(row.share * 100).toFixed(1)}%）｜draw ${b.calls}→${r.calls}｜CPU 差 ${row.dCpu}｜球${b.ball} 怪${b.mon} ${b.fps}fps`); }
    res.errs = S.errs.slice(0, 10); save(tag, res); await S.close();
  }
}

({ matrix, ablate, startup, gpu }[CMD] || matrix)().catch(e => { console.error(e); process.exit(1); });
