// 鏡頭模式：手上的球、法陣一定在掌心正中央（使用者 2026-12-23：「法陣以及魔法的中心不在手上、常常亂飄」「法球沒有正常顯示」）
// 用法：node tests/cam-fx-test.js（約 1 分鐘）；OLD=60c5351 用舊版跑（應該要不過）
const L = require('./cam-fx-lib.js'), EN = '火冰雷風土'; let pass = 0, fail = 0; const ok = (n, c, x) => { c ? pass++ : fail++; console.log((c ? '✓ ' : '✗ ') + n, x !== undefined ? JSON.stringify(x) : ''); };
(async () => {
  const g = await L.open({ ver: process.env.VER || 'neo', q: process.env.Q || 'high' });
  // 掌心的真正位置（直接從手的點算）→ 畫的時候（camFit 之後）球、法陣物件的位置差幾個手掌長
  const MEAS = `(()=>{const i=lastHands.findIndex(x=>vis(x));if(i<0||C[i].st!=='ball')return {st:i<0?'none':C[i].st};const h=lastHands[i],w=h.get('wrist'),m=['index','middle','ring','pinky'].reduce((a,q)=>a.add(h.get(q+'-finger-phalanx-proximal')),new V3()).multiplyScalar(.25),pc=space.localToWorld(w.clone().lerp(m,.5)),pl=space.localToWorld(w.clone()).distanceTo(space.localToWorld(m.clone()));
    const cf=camFit(),W=o=>{const v=o.getWorldPosition(new V3());return +(Math.hypot(v.x-pc.x,v.y-pc.y)/pl).toFixed(3)};const q=palmSeals.find(q=>q.i===i&&q.hold),r={st:'ball',ball:W(balls[i]),seal:q?W(q.h.obj):9};camFitUndo(cf);
    const o=[];space.children.forEach(c=>{if(c!==balls[i]&&c.visible&&!handMask.includes(c)){c.visible=false;o.push(c)}});const b=__blob(__px());o.forEach(c=>c.visible=true);const p=pc.clone().project(ortho);r.n=b.n;if(b.n){const H=ortho.top-ortho.bottom,X=(b.cx-(p.x+1)/2)*(ortho.right-ortho.left),Y=(b.cy-(1-p.y)/2)*H;r.pix=+(Math.hypot(X,Y)/pl).toFixed(2);r.size=+(Math.max((b.x1-b.x0)*(ortho.right-ortho.left),(b.y1-b.y0)*H)/pl).toFixed(2)}return r})()`;
  const hold = (e, x = '') => g.D(`(()=>{const i=lastHands.findIndex(x=>vis(x));if(i<0)return;const c=C[i];c.st='ball';c.el=${e};c.age=1;c.mix=false;c.el2=null;c.multi=1;c.anc=null;c.lostT=0;${x};const p=palmSpot(i);c.pos.copy(p);c.tgt.copy(p);c.ancP=null;palmSealSpawn(i,${e},'ball',undefined,()=>true)})()`);
  const start = async (h, e, x) => { await g.D('clearFire();palmSeals.forEach(q=>q.hold=null);0'); await g.frame([], 25); await g.frame([h], 8); await hold(e, x); await g.frame([h], 8); };
  for (const [nm, mk] of [['大手', { s: 1 }], ['中手', { s: .55 }], ['小手', { s: .3 }], ['左手', { s: .55, mir: true }], ['手背', { s: .55, back: true }]]) for (let e = 0; e < 5; e++) { const R = [];
    for (const [cx, cy] of [[.5, .5], [.25, .3], [.75, .3], [.25, .75], [.75, .75], [L.PC[0] / L.ASP, L.PC[1]]]) { await start(L.hand({ ...mk, cx, cy }), e); R.push(await g.D(MEAS)); }
    const v = R.filter(r => r.st === 'ball'), mx = k => Math.max(...v.map(r => r[k] ?? 9)); ok(`${nm} ${EN[e]}：6 個位置，球、法陣中心離掌心 ≤ 0.06 手掌長`, v.length === 6 && mx('ball') <= .06 && mx('seal') <= .06, { 球: mx('ball'), 法陣: mx('seal') });
    if (nm !== '手背') ok(`${nm} ${EN[e]}：畫出來的球在手上、大小正常（重心 ≤ 0.65、外徑 0.6～5 手掌長）`, v.every(r => r.n > 60 && r.pix <= .65 && r.size > .6 && r.size < 5), v.map(r => [r.pix, r.size])); }
  // 雙屬性、三連球
  for (const [a, b] of [[0, 1], [0, 2], [0, 3], [0, 4], [1, 2], [1, 3], [1, 4], [2, 3], [2, 4], [3, 4]]) { await start(L.hand({ s: .55, cx: .7, cy: .35 }), a, `c.mix=true;c.el2=${b}`); const r = await g.D(MEAS); ok(`雙屬性 ${EN[a]}${EN[b]}：在掌心、大小正常`, r.st === 'ball' && r.ball <= .06 && r.n > 60 && r.pix <= .65 && r.size < 5, r); }
  for (let e = 0; e < 5; e++) { await start(L.hand({ s: .55, cx: .7, cy: .35 }), e, 'c.multi=3'); const r = await g.D(MEAS); ok(`三連 ${EN[e]}：主球在掌心`, r.st === 'ball' && r.ball <= .06, r); }
  // 手心朝向猜得很歪、一直抖（單一鏡頭推的深度雜訊）：中心不能亂飄
  { const h = L.hand({ s: .7, cx: .55, cy: .45 }); await start(h, 3); let mx = 0, ms = 0, sd = 7; const rnd = () => (sd = sd * 16807 % 2147483647) / 2147483647 - .5; for (let k = 0; k < 40; k++) { const j = { ...h, wl: h.wl.map(p => ({ ...p, z: p.z + rnd() * .06 })) }; await g.frame([j]); const r = await g.D(MEAS); if (r.st !== 'ball') { mx = 9; break; } mx = Math.max(mx, r.ball); ms = Math.max(ms, r.seal); } ok('深度雜訊 ±3 公分、40 格：球、法陣都不亂飄（≤ 0.1）', mx <= .1 && ms <= .1, [mx, ms]); }
  // 手慢慢移動：跟得上
  { await start(L.hand({ s: .5, cx: .35, cy: .5 }), 1); let mx = 0; for (let k = 0; k < 30; k++) { await g.frame([L.hand({ s: .5, cx: .35 + k * .004, cy: .5 })]); const r = await g.D(MEAS); mx = Math.max(mx, r.st === 'ball' ? Math.max(r.ball, r.seal) : 9); } ok('手慢慢移動：球、法陣跟著手（≤ 0.1）', mx <= .1, mx); }
  // 真的用手勢／雙手：兩手合體的球在兩手中間
  ok('頁面錯誤 0', g.er.length === 0, g.er.slice(0, 3)); console.log(`合計 通過 ${pass}、未過 ${fail}`); await g.close(); process.exit(fail ? 1 : 0);
})().catch(e => { console.log('✗ 執行', e.message.slice(0, 500)); process.exit(1); });
