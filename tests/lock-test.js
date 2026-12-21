// V0.3.48 尋敵測試：火球、範圍招式＝鏡頭畫面內（含低頭、抬頭）離手最近的怪物；火球直接飛過去
// 用法：node tests/lock-test.js　（DGX Docker；?lock=0 舊規則當對照，只列數字）
const path = require('path'), http = require('http'), fs = require('fs');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const root = path.join(__dirname, '..');
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm', '.webp': 'image/webp', '.png': 'image/png', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => { const f = path.join(root, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
let bad = 0; const ok = (n, c, x) => { if (!c) bad++; console.log(c ? '✓' : '✗', n, x === undefined ? '' : JSON.stringify(x)); };
// 頁面裡的小工具：固定位置的怪物、從手的位置往某方向丟一顆，看打到誰
const HELP = `window.__LK = {
  view(yaw, pitch) { VR.px = VR.pz = 0; VR.yaw = yaw; VR.pitch = pitch; vrTick(1e-4); VR.cam.updateMatrixWorld(); },
  put(ps) { try { if (NEWBIE.on) newbieEnd(false); } catch (e) {} MON.breakT = 1e9; MON.queue.length = 0; monClear(); const pk = MON.packing; MON.packing = true; this.ms = []; try { for (const p of ps) { const m = monSpawn('slime'); m.sp = 0; m.entT = 0; m.hp = m.maxHp = 1e5; m.p0 = p; this.ms.push(m); } } finally { MON.packing = pk; } this.pin(); __sim.monTick(1e-3); this.pin(); __sim.monTick(1e-3); this.pin(); },
  pin() { for (const m of this.ms) { m.w.x = m.p0[0]; m.w.z = m.p0[1]; } },
  calm() { shots.length = 0; for (let i = 0; i < 180; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } },   // 等上一顆的火燒完（不然殘留的火會算到下一次）
  hand(r, u, f) { return VR.cam.localToWorld(new THREE.Vector3(r, u, -f)); },   // 手在鏡頭前（右、上、前，公尺）
  thr(h, d, fps = 30, move) { const S = space.worldToLocal(h.clone()), hp = this.ms.map(m => m.hp); shots.length = 0; __sim.shoot3(S.x, S.y, S.z, d[0], d[1], d[2], 0); const f = shots[0]; let n = 0, last = null; for (; n < fps * 5 && shots.length; n++) { if (move) move(n / fps); vrTick(1 / fps); __sim.monTick(1 / fps); this.pin(); if (f.wP) last = f.wP.toArray().map(v => +v.toFixed(1)); } for (let i = 0; i < 6; i++) { vrTick(1 / fps); __sim.monTick(1 / fps); this.pin(); } return { hit: this.ms.map((m, i) => m.hp < hp[i] - 0.01), last, n }; },
  area(h) { let at = null; const s = space.worldToLocal(h.clone()); vrArea(s, { kind: 'nova', el: 0 }, () => { at = [ANC.W.elements[12], ANC.W.elements[14]]; }); const g = ancs[ancs.length - 1].g, w = space.localToWorld(g.position.clone().add(ancs[ancs.length - 1].spot.clone().multiplyScalar(ancs[ancs.length - 1].G).applyQuaternion(g.quaternion))); return [+w.x.toFixed(1), +w.z.toFixed(1)]; },
}; 0`;
srv.listen(0, async () => {
  const port = srv.address().port, b = await pw.chromium.launch({ args: ARGS });
  const run = async (q, neu) => {
    const pg = await (await b.newContext({ viewport: { width: 900, height: 506 }, serviceWorkers: 'block' })).newPage(), errs = []; pg.on('pageerror', e => errs.push(e.message.slice(0, 200))); pg.on('console', m => { if (/飛行球出錯/.test(m.text())) errs.push(m.text().slice(0, 200)); });
    await pg.goto(`http://127.0.0.1:${port}/index.html?sim&q=low${q}`, { waitUntil: 'load', timeout: 180000 });
    await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.dome && !!FOREST2'), null, { timeout: 300000, polling: 500 });
    const D = s => pg.evaluate(x => window.__sim.dbg(x), s), T = (n, c, x) => (neu ? ok(n, c, x) : console.log('  〔舊規則〕', n, c ? '符合' : '不符合', JSON.stringify(x)));
    await D(HELP); await D(`__sim.phoneLike(true); __sim.vr(true); 0`);
    const J = (a, e) => JSON.stringify(a) === JSON.stringify(e), near = (a, x, z, r = 0.8) => Math.hypot(a[0] - x, a[1] - z) < r;
    let r;
    r = await D(`(() => { __LK.view(0, -0.12); __LK.put([[0, -20], [2, -9]]); return __LK.thr(__LK.hand(0, -0.2, 0.6), [0, 0, -1]); })()`); T('F1 手在中間往前丟：打近的（9 公尺），不是正前方遠的', J(r.hit, [false, true]), r);
    r = await D(`(() => { __LK.put([[-4, -11], [4, -11]]); return [0.35, -0.35].map(x => { __LK.calm(); __LK.put([[-4, -11], [4, -11]]); return __LK.thr(__LK.hand(x, -0.2, 0.6), [0, 0, -1]).hit; }); })()`); T('F2 左右各一隻一樣遠：手在右打右、手在左打左', J(r, [[false, true], [true, false]]), r);
    r = await D(`(() => { __LK.put([[0, -12]]); return [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]].map(d => __LK.thr(__LK.hand(0, -0.2, 0.6), d).hit[0]); })()`); T('F3 往左、右、上、下甩都打得到', r.every(Boolean), r);
    r = await D(`(() => { __LK.put([[0, -12]]); return [10, 15, 60].map(f => __LK.thr(__LK.hand(0, -0.2, 0.6), [1, 0, 0], f).hit[0]); })()`); T('F4 10／15／60 FPS 都打得到', r.every(Boolean), r);
    r = await D(`(() => { __LK.put([[-5, -16]]); return __LK.thr(__LK.hand(0, -0.2, 0.6), [0, 0, -1], 30, t => { __LK.ms[0].p0 = [-5 + 4 * t, -16]; }); })()`); T('F5 怪物橫著走（每秒 4 公尺）也追得到', r.hit[0], r);
    r = await D(`(() => { __LK.put([[0, 6], [3, -18]]); return __LK.thr(__LK.hand(0, -0.2, 0.6), [0, 0, -1]); })()`); T('F6 背後比較近的不會被選（看不到），打前面看得到的', J(r.hit, [false, true]), r);
    r = await D(`(() => { __LK.put([[0, -10], [1.5, -20]]); const f = () => { if (shots[0] && shots[0].age > 0.2 && __LK.ms[0].hp > 0) { __LK.ms[0].hp = 0; } }; __LK.ms[0].hp = 1; const h = __LK.hand(0, -0.2, 0.6), S = space.worldToLocal(h.clone()), h0 = __LK.ms[1].hp, m1 = __LK.ms[1]; shots.length = 0; __sim.shoot3(S.x, S.y, S.z, 0, 0, -1, 0); for (let n = 0; n < 150 && shots.length; n++) { vrTick(1 / 30); __sim.monTick(1 / 30); m1.w.x = 1.5; m1.w.z = -20; f(); } return { hit2: m1.hp < h0 }; })()`); T('F7 飛行中目標先死 → 改追前方下一隻', r.hit2, r);
    // 低頭、抬頭
    r = await D(`(() => { __LK.put([[0, -14], [0, -3]]); const o = {}; for (const [k, p] of [['平視', -0.05], ['低頭', -0.8]]) { __LK.view(0, p); o[k] = __LK.area(__LK.hand(0, -0.2, 0.6)); } return o; })()`); T('S1 腳邊 3 公尺＋遠處 14 公尺：低頭 → 招式放在腳邊那隻', near(r['低頭'], 0, -3), r);
    r = await D(`(() => { __LK.put([[0, -25]]); __LK.view(0, -0.9); return { at: __LK.area(__LK.hand(0, -0.2, 0.6)), eye: +VR.cam.position.y.toFixed(2) }; })()`); T('S2 低頭看地上、畫面裡沒有怪物 → 招式放在看的那塊地（3～10 公尺內），不會跑去遠處的怪物', near(r.at, 0, -3, 1.2), r);
    r = await D(`(() => { __LK.view(0, -0.1); __LK.put([[6, -14], [0, -18]]); return [__LK.area(__LK.hand(0, -0.2, 0.6)), (__LK.view(1.2, -0.1), __LK.area(__LK.hand(0, -0.2, 0.6)))]; })()`); T('S3 招式放在最近的那隻；轉頭看別處沒怪 → 正前方 10 公尺', near(r[0], 6, -14) && near(r[1], -9.3, -3.6, 1), r);
    // 殭屍
    await D(`(async () => { __sim.vr(false); await zbLoad(); ZB.want = true; try { __sim.vr(true); } finally { ZB.want = false; } vrTick(1e-4); return 0; })()`);
    r = await D(`(() => { const o = []; for (const d of [[0, 0, -1], [1, 0, 0], [0, 1, 0]]) { ZB.W.reset(); MON.hp = MON.maxHp; ZB.W.crowd(12, 2, -9, 0.8); vrTick(1e-4); VR.cam.updateMatrixWorld(); const h = __LK.hand(0, -0.2, 0.6), S = space.worldToLocal(h), k0 = ZB.kills; shots.length = 0; __sim.shoot3(S.x, S.y, S.z, ...d, 0); for (let n = 0; n < 120 && shots.length; n++) { vrTick(1 / 30); __sim.monTick(1 / 30); } for (let i = 0; i < 5; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } o.push(ZB.kills - k0); } return o; })()`); T('Z1 殭屍：往前、往右、往上甩都炸得到（各 ≥ 3 隻）', r.every(n => n >= 3), r);
    // Boss
    await D(`(async () => { __sim.vr(false); await bossLoad(); BOSS.want = true; try { __sim.vr(true); } finally { BOSS.want = false; } for (let i = 0; i < 10; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } return 0; })()`);
    r = await D(`(() => { const o = []; for (const el of [0, 1, 2]) { __LK.calm(); BOSS.W.reset(); MON.hp = MON.maxHp; BOSS.W.dbg.light([[0, 0], [1, 1], [2, 2]]); BOSS.W.dbg.hold(); vrTick(1e-3); __sim.monTick(1e-3); VR.cam.updateMatrixWorld(); const S = space.worldToLocal(__LK.hand(0, -0.2, 0.6)); shots.length = 0; __sim.shoot3(S.x, S.y, S.z, 1, 0, 0, el); const at = [0, 1, 2].map(i => lockSeen(...BOSS.W.dbg.circle(i).P)); for (let n = 0; n < 120 && shots.length; n++) { vrTick(1 / 30); __sim.monTick(1 / 30); } for (let i = 0; i < 3; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } o.push({ el, seen: at, lit: BOSS.W.stats().lit.map(c => c.el), wrong: BOSS.W.stats().wrong }); } return o; })()`);
    T('B1 Boss：火／冰／雷球（橫著甩）各自破掉對應屬性的法陣', r.every(x => !x.lit.includes(x.el)), r)   // wrong：爆炸範圍掃到隔壁法陣的「無效」（舊規則也有）;
    ok((neu ? '' : '〔舊規則〕') + '沒有頁面錯誤', errs.length === 0, errs); await pg.close();
  };
  await Promise.all([run('', true), run('&lock=0', false)]);
  console.log('\n未過 ' + bad); await b.close(); process.exit(bad ? 1 : 0);
});
