// 簡易施法（設定 SETTINGS.easyCast，預設關）測試：握拳 → 張開＝隨機一顆基礎元素球
// 用法：node tests/easy-cast-test.js [port]（在 DGX 的 Docker 裡跑；筆電不要跑瀏覽器）
// A. 手勢（tests/hand-rig.html：3D 測試手 → 真的 MediaPipe → 遊戲 ?sim）
//   1. 開關關：握拳→張開不出球
//   2. 開關開：握拳→張開出球（c.st＝ball、招式＝五種基礎元素球之一）、連做 N 次不連續重複
//   3. 原本的招式不受影響：火訣→張開＝火球、火訣→握拳→張開＝爆炎、冰訣→握拳→張開（開／關結果一樣，而且不是簡易施法）
//   4. 手上有球時握拳＝引爆，放開後不會再冒一顆球
//   5. 持劍的手（握拳）張開＝收劍，不出球；easyCastPick 的時間條件（c.busyT、前面有停夠久的別的手勢）直接餵資料檢查
// B. 設定面板（index.html?sim，手機 390×844／電腦 1280×800）：有開關、預設關、勾了存 localStorage、重新載入還在、說明頁那一行開啟時才顯示
//   截圖：docs/experiments/easy_cast/settings-<phone|desktop>.png（另存 -small.png，長邊 ≤512）
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8861), SHOT = path.join(ROOT, 'docs/experiments/easy_cast');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
const res = { ok: [], bad: [] };
const ok = (name, cond, extra) => { const s = name + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log(cond ? '✓' : '✗', s); };
const errHook = (p, errs) => { p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: |favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); }); };

// ---------- A. 手勢 ----------
async function runGesture(b) {
  const pg = await b.newPage({ viewport: { width: 1000, height: 500 } }), errs = []; errHook(pg, errs);
  await pg.goto(`http://localhost:${PORT}/tests/hand-rig.html?model=gr&game=${encodeURIComponent('fm=0&easy=0')}&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const N = +(process.env.N || 14);
  const r = await pg.evaluate(async N => {
    const S = document.getElementById('game').contentWindow.__sim, D = s => S.dbg(s);
    S.phoneLike(true); S.monster(true); D('MON.queue = []; MON.breakT = 1e9; 0');
    const easy = on => D(`SETTINGS.easyCast = ${!!on}; 0`);
    const log = () => S.fire().log.slice(), st = () => S.fire().st.slice(0, 2), ballEl = () => { const f = S.fire(), i = f.st.indexOf('ball'); return i < 0 ? -1 : f.el[i]; };
    const hold = async (pose, sec, each) => { for (let k = 0; k < Math.round(sec * 30); k++) { applyPose(POSES[pose], { y: -0.01 }); const rr = await detectA(); if (each) each(); S.mpFrame(rr, 640 / 480, 1 / 30, true); } };
    const seq = (names, seed) => { resetGame(); setSeed(seed); const lab = runSeq(names, { rot: 0.4, sloppy: 4 }); return { casts: casts(), log: log(), st: st(), el: ballEl(), lab: [...new Set(lab)].join(' ') }; };
    const out = { base: D('[0,1,2,3,4].map(el => SKILLS.find(s => s.kind === "orb" && s.el === el && s.seq.length === 2 && !s.multi).name)'), def: D('SETTINGS.easyCast') };
    // 1. 關：握拳→張開不出球
    easy(false); out.off = []; for (let k = 0; k < 4; k++) out.off.push(seq(['fist', 'open'], 100 + k));
    // 2. 開：握拳→張開出球
    easy(true); out.on = []; for (let k = 0; k < N; k++) out.on.push(seq(['fist', 'open'], 200 + k));
    // 3. 原本的招式：開／關各跑一次（同一個亂數種子）
    out.old = []; for (const [names, sd] of [[['sword', 'open'], 301], [['sword', 'fist', 'open'], 302], [['mr', 'fist', 'open'], 303], [['sword', 'point', 'open'], 304], [['rock', 'open'], 305]]) {
      easy(false); const a = seq(names, sd); easy(true); const c = seq(names, sd); out.old.push({ names: names.join('→'), off: a.casts, on: c.casts, easy: c.log.filter(x => x.startsWith('easy:')).length }); }
    // 4. 手上有球：握拳＝引爆，再張開不會多一顆
    easy(true); resetGame(); await hold('fist', 1.0); await hold('open', 0.8); const s4a = st(), e4a = log().filter(x => x.startsWith('easy:')).length;
    await hold('fist', 1.4); const s4b = st(); await hold('open', 0.9); out.deto = { afterCast: s4a, easy1: e4a, afterFist: s4b, afterOpen: st(), easy2: log().filter(x => x.startsWith('easy:')).length };
    // 之後正常再握拳→張開：又有球（busyT 不會卡死）
    await hold('fist', 1.0); await hold('open', 0.8); out.deto.again = st(); out.deto.easy3 = log().filter(x => x.startsWith('easy:')).length;
    // 5. 持劍的手張開＝收劍，不出球（開／關一樣）
    out.sword = [];
    for (const on of [false, true]) { easy(on); resetGame(); await hold('fist', 0.6);
      const i = D('lastHands.findIndex(x => vis(x))');
      D(`(() => { const i = ${i}, hs = G[i].scale || 1; F = i; S = 1 - i; kind = 'slide'; st = 'held'; reveal = 1; opacity = 1; flip = false; lockN = 0; doneFired = true; fitSword(G[i].pose ? G[i].pose.span : 0.08, hs); swordSc0 = sc; swordHs0 = hs; sword.visible = true; followPose(heldPose(), true); return 0; })()`);
      await hold('fist', 0.8); const s0 = S.state().state; await hold('open', 1.2);
      out.sword.push({ on, held: s0, after: S.state().state, st: st(), easy: log().filter(x => x.startsWith('easy:')).length, spawn: log().filter(x => x === 'spawn').length });
      D(`st = 'idle'; sword.visible = false; F = -1; S = -1; 0`); }
    // easyCastPick 的時間條件（直接餵紀錄）
    easy(true);
    out.unit = D(`(() => { const mk = (steps, busyT) => { let t = 0; const seq = steps.map(([p, d, gap]) => { t += gap || 0; const x = { p, t0: t, t1: t + d }; t += d; return x; }); seq[seq.length - 1].t1 = null; return [{ seq, busyT }, t + 0.01]; };
      const run = (steps, busyT) => { const [c, now] = mk(steps, busyT); const sk = easyCastPick(c, now); return sk ? sk.kind + sk.seq.length : null; };
      return { plain: run([['fist', 0.8], ['open', 0.4]]), shortFist: run([['fist', 0.3], ['open', 0.4]]), busy: run([['fist', 0.8], ['open', 0.4]], 0.3), busyBefore: run([['fist', 0.8, 1.0], ['open', 0.4]], 0.4),
        blip: run([['fist', 0.8], ['point', 0.15], ['open', 0.4]]), strongBefore: run([['three', 0.6], ['fist', 0.8, 0.3], ['open', 0.4]]), oldBefore: run([['three', 0.6], ['fist', 0.8, 2.0], ['open', 0.4]]), noFist: run([['point', 0.6], ['open', 0.4]]), strongBetween: run([['fist', 0.8], ['four', 0.6], ['open', 0.4]]) }; })()`);
    return out;
  }, N);
  ok('A0 預設關（?easy=0）', r.def === false);
  const offBalls = r.off.filter(x => x.st.includes('ball') || x.log.includes('spawn')).length;
  ok('A1 關：握拳→張開 4 次都不出球', offBalls === 0, r.off.map(x => x.lab));
  const got = r.on.filter(x => x.st.includes('ball') && x.log.some(l => l.startsWith('easy:')) && x.casts.length === 1 && r.base.includes(x.casts[0]));
  const els = got.map(x => x.el), inRange = els.every(e => e >= 0 && e <= 4), rep = els.filter((e, i) => i && e === els[i - 1]).length;
  ok(`A2 開：握拳→張開出球（${got.length}/${r.on.length}，要 ≥ ${Math.ceil(r.on.length * 0.85)}）`, got.length >= Math.ceil(r.on.length * 0.85), r.on.filter(x => !got.includes(x)).map(x => ({ lab: x.lab, casts: x.casts, st: x.st })));
  ok('A2 元素都在五種之內、招式是基礎元素球', inRange && got.every(x => r.base[x.el] === x.casts[0]), els);
  ok('A2 不連續兩次同一種元素', rep === 0, els);
  ok('A2 有隨機（≥3 種元素）', new Set(els).size >= 3, [...new Set(els)]);
  for (const o of r.old) ok(`A3 原本招式 ${o.names}：開／關結果一樣、不是簡易施法`, o.off.length === 1 && o.off.join() === o.on.join() && o.easy === 0, o);
  ok('A3 火訣→握拳→張開＝爆炎類（不是元素球）', r.old[1].on.length === 1 && !r.base.includes(r.old[1].on[0]), r.old[1].on);
  const d = r.deto;
  ok('A4 握拳→張開先拿到球', d.afterCast.includes('ball') && d.easy1 === 1, d);
  ok('A4 拿著球握拳＝引爆（球沒了），放開不會再冒一顆', !d.afterFist.includes('ball') && !d.afterOpen.includes('ball') && d.easy2 === 1, d);
  ok('A4 之後再握拳→張開照樣出球', d.again.includes('ball') && d.easy3 === 2, d);
  ok('A5 持劍的手張開：開／關結果一樣、沒有出球', r.sword[0].held === 'held' && r.sword[1].held === 'held' && r.sword[0].after === r.sword[1].after && r.sword[1].after !== 'held' && r.sword.every(s => !s.easy && !s.spawn && !s.st.includes('ball')), r.sword);
  const u = r.unit;
  ok('A5 easyCastPick 條件：一般成立／握太短／忙碌中的握拳／前面有連招手勢／中間夾停夠久的手勢／沒握拳', u.plain === 'orb2' && u.shortFist === null && u.busy === null && u.busyBefore === 'orb2' && u.blip === 'orb2' && u.strongBefore === null && u.oldBefore === 'orb2' && u.noFist === null && u.strongBetween === null, u);
  ok('A console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await pg.close();
}

// ---------- B. 設定面板 ----------
async function runSettings(b, kind) {
  const V = kind === 'phone' ? { width: 390, height: 844 } : { width: 1280, height: 800 };
  const ctx = await b.newContext(kind === 'phone' ? { viewport: V, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, userAgent: UA, serviceWorkers: 'block' } : { viewport: V, permissions: ['camera'], serviceWorkers: 'block' });
  const p = await ctx.newPage(), errs = []; errHook(p, errs);
  const click = sel => p.evaluate(s => document.querySelector(s).click(), sel);
  const boot = async () => {
    await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0`, { waitUntil: 'load' });
    await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 180000, polling: 500 });
    await p.waitForFunction(() => document.getElementById('title').classList.contains('btns'), null, { timeout: 60000 }).catch(() => {});
    for (let t = 0; t < 20 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
    if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await click('#qpSkip'); await p.waitForTimeout(300); }
    await p.waitForFunction(() => !document.getElementById('title').classList.contains('early') && !(window.__ui && window.__ui.notReady(document.getElementById('tSet'))), null, { timeout: 120000, polling: 100 }).catch(() => {});
    await p.waitForTimeout(800); await click('#tSet'); await p.waitForTimeout(700);
  };
  const info = () => p.evaluate(() => { const e = document.getElementById('setEasy'), l = e && e.closest('label'), r = l && l.getBoundingClientRect(), tip = document.getElementById('skEasyTip');
    return e && { vis: !e.closest('[hidden]') && r.width > 0, checked: e.checked, b: l.querySelector('b').textContent, small: l.querySelector('small').textContent, inX: r.left >= 0 && r.right <= innerWidth + 0.5, h: Math.round(r.height), set: window.__sim.dbg('SETTINGS.easyCast'), ls: JSON.parse(localStorage.getItem('runeSettings') || '{}').easyCast, tipHidden: tip ? tip.hidden : null }; });
  await boot();
  const a = await info();
  ok(`B ${kind} 設定面板有「簡易施法」開關＋一行說明、不超出畫面`, !!a && a.vis && a.b === '簡易施法' && a.small === '握拳再張開，隨機出現一顆元素球。' && a.inX && a.h >= 44, a);
  ok(`B ${kind} 預設關（沒勾、SETTINGS.easyCast＝false、說明頁那行藏著）`, !!a && !a.checked && a.set === false && a.tipHidden === true, a);
  await click('#setEasy'); await p.waitForTimeout(300);
  const c = await info();
  ok(`B ${kind} 勾選後：SETTINGS＝true、存進 localStorage、說明頁那行出現`, c.checked && c.set === true && c.ls === true && c.tipHidden === false, c);
  await p.evaluate(() => document.getElementById('setEasy').closest('label').scrollIntoView({ block: 'center' })); await p.waitForTimeout(1800);   // 等提示訊息（toast）消失再拍
  const buf = await p.screenshot({ path: path.join(SHOT, `settings-${kind}.png`) });
  const small = await p.evaluate(async b64 => { const im = new Image(); im.src = 'data:image/png;base64,' + b64; await im.decode(); const s = 512 / Math.max(im.width, im.height), cv = document.createElement('canvas'); cv.width = Math.round(im.width * s); cv.height = Math.round(im.height * s); cv.getContext('2d').drawImage(im, 0, 0, cv.width, cv.height); return cv.toDataURL('image/png').split(',')[1]; }, buf.toString('base64'));
  fs.writeFileSync(path.join(SHOT, `settings-${kind}-small.png`), Buffer.from(small, 'base64'));
  await boot();
  const d = await info();
  ok(`B ${kind} 重新載入後還是開的`, d.checked && d.set === true && d.ls === true && d.tipHidden === false, d);
  await click('#skTabs button[data-t="help"]'); await p.waitForTimeout(400);
  const tipVis = await p.evaluate(() => { const e = document.getElementById('skEasyTip'), r = e.getBoundingClientRect(); return !e.closest('[hidden]') && r.width > 0 && e.textContent.includes('簡易施法'); });
  ok(`B ${kind} 說明頁「施法三步」有簡易施法那一行`, tipVis);
  await click('#skTabs button[data-t="set"]'); await p.waitForTimeout(300); await click('#setEasy'); await p.waitForTimeout(300);
  const e = await info();
  ok(`B ${kind} 再關掉：SETTINGS＝false、存檔、說明那行藏回去`, !e.checked && e.set === false && e.ls === false && e.tipHidden === true, e);
  ok(`B ${kind} console 錯誤 0`, errs.length === 0, errs.slice(0, 5));
  await ctx.close();
}

(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  try { await runGesture(b); await runSettings(b, 'phone'); await runSettings(b, 'desktop'); }
  catch (e) { res.bad.push('例外：' + (e.stack || e.message)); console.log('✗ 例外', e.stack || e.message); }
  await b.close(); srv.close();
  console.log(`\n結果：通過 ${res.ok.length}、失敗 ${res.bad.length}`); if (res.bad.length) console.log(res.bad.join('\n'));
  fs.writeFileSync(path.join(SHOT, 'result.json'), JSON.stringify(res, null, 1));
  process.exit(res.bad.length ? 1 : 0);
})();
