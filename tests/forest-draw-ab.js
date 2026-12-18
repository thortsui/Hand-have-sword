// 森林連畫 A/B（2026-12-18；docs/experiments/forest_draw/REPORT.md）：同一個頁面裡兩種設定交替連畫（VR.scene 連畫 30 次 × 9 批，取中位數和最小值），
//   量「送繪圖指令」的 CPU 時間差多少。同一頁交替量 → 不受「這次開瀏覽器剛好比較慢」影響（分開兩次開瀏覽器量，誤差有 ±30%）。
// 用法：node tests/forest-draw-ab.js <share|static> [q=low] [額外網址參數]
//   share ：A＝怪物每個零件自己一份材質、B＝設定一樣的共用（glbmon.js shareMats 做的事；這裡用 ?monshare=0 載入再在頁面裡切換）
//   static：A＝森林靜態物件每格重算矩陣（原本）、B＝matrixAutoUpdate=false
const X = require('./perf-breakdown-session.js');
const [, , WHAT = 'share', Q = 'low', EXTRA = ''] = process.argv, THR = +(process.env.THR || 4);
const PIN = `(() => { let j = 0; const n = MON.list.length; for (const m of MON.list) { if (m.w) { m.w.x = VR.px + (j - (n - 1) / 2) * 1.3; m.w.z = VR.pz - 6 - (j % 3) * 2.5; m.sp = 0; m.hp = m.maxHp = 1e6; } j++; } MON.breakT = 1e9; MON.queue.length = 0; VR.yaw = 0; return n; })()`;
const BENCH = `globalThis.__bench = (n) => { const a = [], ac = renderer.autoClear; renderer.autoClear = false; for (let b = 0; b < 9; b++) { const t = performance.now(); for (let i = 0; i < n; i++) { renderer.clear(); renderer.render(VR.scene, VR.cam); if (globalThis.__fin) renderer.getContext().finish(); } a.push((performance.now() - t) / n); } renderer.autoClear = ac; a.sort((x, y) => x - y); renderer.info.reset(); renderer.render(VR.scene, VR.cam); return [+a[4].toFixed(3), +a[0].toFixed(3), renderer.info.render.calls]; }; 1`;
const SETUP = {
  share: `(() => { const sig = m => { const a = [m.type]; for (const k in m) { if (k === 'uuid' || k === 'name' || k === 'version' || k === 'userData') continue; const v = m[k]; if (typeof v === 'function') continue; if (v === null || typeof v !== 'object') a.push(k + '=' + v); else if (v.isColor) a.push(k + '=c' + v.r + ',' + v.g + ',' + v.b); else if (v.isTexture) a.push(k + '=t' + v.uuid); else if (v.isVector2) a.push(k + '=v' + v.x + ',' + v.y); else a.push(k + '=' + JSON.stringify(v)); } return a.join('|'); };
      const L = []; for (const m of MON.list) { const h = m.m1 || m.mod; if (!h || !h.bodyMeshes) continue; const first = new Map(); for (const o of h.bodyMeshes) { const s = sig(o.material); if (!first.has(s)) first.set(s, o.material); L.push([o, o.material, first.get(s)]); } }
      globalThis.__set = b => { for (const [o, a, s] of L) o.material = b ? s : a; }; return L.length + ' 個零件，共用後 ' + new Set(L.map(x => x[2])).size + ' 份材質'; })()`,
  // far：遠景烘成一張圖「最多」能省多少——B＝把離玩家 FAR 公尺（預設 40）以外的樹／石頭／草…全部拿掉（InstancedMesh 把近的排前面、count 改小），不補任何東西（真的烘圖還要多畫一張環景）
  far: `(() => { const D = ${+(process.env.FAR || 40)}, L = [], m4 = new THREE.Matrix4(), c = new THREE.Color(); let far = 0, all = 0, ft = 0, at = 0;
      VR.forest.root.traverse(o => { if (!o.isInstancedMesh) return; const n = o.count, idx = [...Array(n).keys()], d = idx.map(i => { o.getMatrixAt(i, m4); return Math.hypot(m4.elements[12] - VR.px, m4.elements[14] - VR.pz); });
        const near = idx.filter(i => d[i] <= D), order = [...near, ...idx.filter(i => d[i] > D)], M0 = o.instanceMatrix.array.slice(), C0 = o.instanceColor ? o.instanceColor.array.slice() : null, M1 = M0.slice(), C1 = C0 ? C0.slice() : null;
        order.forEach((src, dst) => { M1.set(M0.subarray(src * 16, src * 16 + 16), dst * 16); if (C0) C1.set(C0.subarray(src * 3, src * 3 + 3), dst * 3); });
        const g = o.geometry, per = (g.index ? g.index.count : g.attributes.position.count) / 3; far += n - near.length; all += n; ft += (n - near.length) * per; at += n * per; L.push({ o, n, k: near.length, M0, M1, C0, C1 }); });
      globalThis.__set = b => { for (const x of L) { x.o.instanceMatrix.array.set(b ? x.M1 : x.M0); x.o.instanceMatrix.needsUpdate = true; if (x.C0) { x.o.instanceColor.array.set(b ? x.C1 : x.C0); x.o.instanceColor.needsUpdate = true; } x.o.count = b ? x.k : x.n; x.o.visible = !b || x.k > 0; } };
      return L.length + ' 個 InstancedMesh：' + all + ' 份裡有 ' + far + ' 份在 ' + D + ' m 以外（' + Math.round(ft) + ' / ' + Math.round(at) + ' 個三角形）；整組都在遠處、可以少一個 draw call 的有 ' + L.filter(x => x.k === 0).length + ' 個'; })()`,
  // sky：低／中畫質（動漫）時，舊的黃昏著色器天空（forest2.js skyMesh，renderOrder 1000）其實還在畫、蓋在動漫漸層天空上面（index.html vrArPass(false) 把森林所有子物件 visible 設回 true）
  //   A＝現況（兩個天空都畫）、B＝舊天空藏起來（forest2.js 原本的意思）。SHOT=資料夾 → 各拍一張
  sky: `(() => { const k = VR.forest.root.children.filter(o => o.isMesh && o.renderOrder === 1000 && o.material.isShaderMaterial), ac = VR.forest.root.children.filter(o => o.name === 'acSky'); globalThis.__set = b => { for (const o of k) o.visible = !b; }; return '舊天空 ' + k.length + ' 個（現在 visible＝' + k.map(o => o.visible) + '）、動漫天空 ' + ac.length + ' 個（visible＝' + ac.map(o => o.visible) + '）'; })()`,
  static: `(() => { const L = []; VR.forest.root.traverse(o => { if (o !== VR.forest.root && !o.isLight) L.push(o); }); globalThis.__set = b => { for (const o of L) { o.matrixAutoUpdate = !b; } }; return L.length + ' 個森林物件'; })()`,
};
(async () => {
  const S = await X.open({ gpu: process.env.GPU || 'low', mode: null, q: Q, fq: 'low', query: (WHAT === 'share' ? 'monshare=0' : '') + (EXTRA ? '&' + EXTRA : '') }); await S.enter('forest');
  try { await S.install(); await S.lock(); console.log('怪', await S.mons(+(process.env.MONS || 5))); await S.p.waitForTimeout(3000); console.log('場上', await S.D(PIN), '隻'); await S.p.waitForTimeout(800);
    await S.D(BENCH);
    if (WHAT === 'thr') {   // 「CPU 放慢 N 倍」到底放慢幾倍：純 JS 運算（矩陣相乘 20 萬次）和連畫森林各量一次
      await S.D(`globalThis.__js = () => { const a = new THREE.Matrix4().makeRotationX(0.3), b = new THREE.Matrix4().makeRotationY(0.2), c = new THREE.Matrix4(), r = []; for (let k = 0; k < 9; k++) { const t = performance.now(); for (let i = 0; i < 200000; i++) c.multiplyMatrices(a, b); r.push(performance.now() - t); } r.sort((x, y) => x - y); return +r[4].toFixed(3); }; 1`);
      let j1 = 0, r1 = 0; for (const k of [1, 2, 4, 6, 1]) { await S.thr(k); await S.p.waitForTimeout(600); const js = +(await S.D('__js()')), rv = JSON.parse(await S.D('JSON.stringify(__bench(40))')); if (!j1) { j1 = js; r1 = rv[0]; } console.log(`放慢 ${k} 倍：純 JS ${js} ms（實際 ${(js / j1).toFixed(2)} 倍）｜連畫森林 ${rv[0]} ms（實際 ${(rv[0] / r1).toFixed(2)} 倍；最小 ${rv[1]}）｜draw ${rv[2]}`); }
      return; }
    await S.thr(THR); console.log(await S.D(SETUP[WHAT]));
    if (process.env.SHOT) { const fs = require('fs'), path = require('path'); fs.mkdirSync(process.env.SHOT, { recursive: true }); await S.thr(1); await S.D('monClear(); MON.breakT = 1e9; 1');
      for (const [yaw, nm] of [[0, 'front'], [Math.PI / 2, 'left'], [-Math.PI / 2, 'right'], [Math.PI, 'back']]) for (const b of [0, 1]) { await S.D(`__set(${b}); VR.yaw = ${yaw}; VR.pitch = 0.12; 1`); await S.p.waitForTimeout(500); await S.p.screenshot({ path: path.join(process.env.SHOT, `${WHAT}-${Q}-${nm}-${b ? 'B' : 'A'}.png`) }); }
      await S.D('VR.yaw = 0; VR.pitch = 0; 1'); console.log('怪', await S.mons(+(process.env.MONS || 5))); await S.p.waitForTimeout(2500); await S.D(PIN); await S.thr(THR); }
    if (process.env.FIN) await S.D('globalThis.__fin = 1');   // FIN=1：每畫一次就等顯示卡畫完（量到的是 CPU＋顯示卡）
    const acc = [[], []];
    for (let r = 0; r < 5; r++) for (const b of [0, 1]) { await S.D(`__set(${b}); renderer.render(VR.scene, VR.cam); 1`); const v = JSON.parse(await S.D(`JSON.stringify(__bench(${process.env.N || 30}))`)); acc[b].push(v); console.log(b ? 'B' : 'A', `中位 ${v[0]} ms｜最小 ${v[1]} ms｜draw ${v[2]}`); await S.p.waitForTimeout(300); }
    const med = a => { const s = [...a].sort((x, y) => x - y); return s[s.length >> 1]; };
    const A = med(acc[0].map(v => v[0])), B = med(acc[1].map(v => v[0])), A0 = Math.min(...acc[0].map(v => v[1])), B0 = Math.min(...acc[1].map(v => v[1]));
    console.log(`結果（CPU 放慢 ${THR} 倍）：A 中位 ${A} ms、B 中位 ${B} ms（少 ${(A - B).toFixed(3)} ms，${((1 - B / A) * 100).toFixed(1)}%）｜最小值 A ${A0}、B ${B0}（少 ${((1 - B0 / A0) * 100).toFixed(1)}%）`);
    // INGAME=1：遊戲照常跑（手部辨識也在跑），A／B 各量 2 輪 × 150 格：畫森林那一輪的 CPU 毫秒、顯示卡時間（計時查詢，中位數）、整格
    if (process.env.INGAME) { await S.D('globalThis.__fin = 0'); for (let r = 0; r < 2; r++) for (const b of [0, 1]) { await S.D(`__set(${b}); 1`); await S.D(PIN); await S.p.waitForTimeout(700); const m = await S.measure('ingame', 150, { max: 40000 }), it = k => (m.items[k] ? m.items[k].incl : 0);
      console.log(b ? 'B' : 'A', `遊戲中：畫森林 CPU ${it('render:forest')} ms｜顯示卡（畫森林那一輪）中位 ${m.gpu['render:forest'] ? m.gpu['render:forest'].med : '-'} ms｜整格 ${m.total.mean} ms｜${m.fps} fps｜draw ${m.calls}｜三角形 ${m.tris}`); } }
  } finally { await S.close(); }
})().catch(e => { console.error(e); process.exit(1); });
