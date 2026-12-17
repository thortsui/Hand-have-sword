// V0.3.20 練習場「森林模式（練習版）」＋怪物速度 ×0.5、生成距離 ×0.75 測試
//   使用者：「目前發現怪物都太遠但是移動得太快，移動速度減半，距離要是目前的 0.75 倍。在練習場中增加可以按生成怪物的模式（森林模式（練習版）），
//   所有的怪物有一個選單，按下去後就可以手動進行召喚。底下的快速鍵也額外增加：怪物是否移動、怪物是否無敵，以及怪物的位置（預設生成在玩家腳下），
//   但是也可以去按讓他生成在原位或者近、中、遠的距離。」
//   ① 一般森林模式：生成距離（程式狀態，200 次）＝改前 45～55 的 0.75 倍；移動速度（vrMon 一步的位移）＝改前 m.sp×2.2 的 0.5 倍；蜥蜴停下距離 13.5
//   ② 練習場有入口；進去不自動刷怪（沒有波次、沒有新手教學）
//   ③ 怪物選單列出全部怪物（MT 全部＋元素魔像五屬性），每一隻都召喚得出來（類型、屬性對）
//   ④ 五種生成位置的實際距離（腳下／近／中／遠／原位），腳下在鏡頭看得到的地方
//   ⑤ 移動開關（關＝位置不變、被土擊退也不動、會轉向玩家；開＝會走過來、走到面前停住）
//   ⑥ 無敵開關（開＝打不死、血回滿、頭上浮傷害數字；關＝打得死）；清除全部
//   ⑦ 設定（移動、無敵、位置）重新整理後保留
//   ⑧ 版面：390×844／360×640／844×390／1280×800 快速鍵、選單都在畫面內、≥44px、不擋 phoneCtl／左上血條、選單收起時畫面中間淨空；開技能表時被蓋住
//   console 錯誤 0。截圖存 docs/experiments/v0320_forest_practice/
// V0.3.22：練習場按鈕刪除 → 入口改成開場 tCoop「其他模式」→ #panel 的 #sbBtn（練習版）／#vrBtn（一般森林），結束回 #panel（不是 #prPick）
// 用法：node tests/forest-practice-test.js [port]
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8979), SHOT = path.join(ROOT, 'docs/experiments/v0320_forest_practice');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html');
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Content-Length': d.length, 'Cache-Control': 'no-cache' }); r.end(q.method === 'HEAD' ? undefined : d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const URL0 = `http://127.0.0.1:${PORT}/index.html?sim&qpick=0`;
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
const res = { ok: [], bad: [] }, ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };
const vis = (p, sel) => p.evaluate(s => { const e = document.querySelector(s); return !!e && !e.closest('[hidden]') && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0; }, sel);
const click = (p, sel) => p.evaluate(s => document.querySelector(s).click(), sel);
const D = (p, src) => p.evaluate(s => __sim.dbg(s), src);
const near = (a, b, e) => Math.abs(a - b) <= e;
async function boot(p) {
  await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 180000, polling: 500 });
  await p.waitForFunction(() => document.getElementById('title').classList.contains('btns'), null, { timeout: 60000 }).catch(() => {});
  await p.waitForFunction(() => !document.getElementById('title').classList.contains('early'), null, { timeout: 120000, polling: 500 }).catch(() => {});   // V0.3.22 建模好了 tCoop 才出現
  await p.waitForTimeout(800);
}
async function calm(p) {   // 預熱（WARM）、辨識暫停（DETP）都結束、連續 3 秒
  for (let c = 0, t = 0; c < 3 && t < 900; t++) { c = (await D(p, '!WARM.on && !DETP.on')) ? c + 1 : 0; await p.waitForTimeout(1000); }
}
async function enter(p, btn) {
  if (!(await vis(p, '#panel'))) { await click(p, '#tCoop'); await p.waitForTimeout(700); }   // V0.3.22 其他模式選單
  await click(p, btn);
  await p.waitForFunction(() => !document.getElementById('phoneCtl').hidden && document.body.classList.contains('vr'), null, { timeout: 300000, polling: 500 });
  await calm(p);
}
async function leave(p) { await click(p, '#endBtn'); await p.waitForTimeout(1200); await click(p, '#panelBack').catch(() => {}); await p.waitForTimeout(1200); await p.waitForFunction(() => document.getElementById('title').classList.contains('btns'), null, { timeout: 60000 }).catch(() => {}); await p.waitForTimeout(600); }
// 等召喚出來（模型可能還在下載）：回傳新生的那隻的資料
async function summon(p, idx, tmo = 90000) {
  const n0 = await D(p, 'SANDBOX.n');
  await p.evaluate(i => document.querySelector(`#sbList button[data-i="${i}"]`).click(), idx);
  const t0 = Date.now(); while (Date.now() - t0 < tmo) { if ((await D(p, 'SANDBOX.n')) > n0) break; await p.waitForTimeout(250); }
  await p.waitForTimeout(150);
  return D(p, `(() => { const m = MON.list[MON.list.length - 1]; if (!m || SANDBOX.n <= ${n0}) return null; const fw = [-Math.sin(VR.yaw), -Math.cos(VR.yaw)], dx = m.w.x - VR.px, dz = m.w.z - VR.pz, d = Math.hypot(dx, dz);
    return { t: m.type, inn: m.inn ?? null, name: m.name || m.T.name, d, fwd: (dx * fw[0] + dz * fw[1]) / (d || 1), x: m.w.x, z: m.w.z, hp: m.hp, max: m.maxHp, n: MON.list.length, under: !!m.under, mod: !!(m.mod || m.m1) }; })()`);
}
async function setPos(p, want) { for (let i = 0; i < 6 && (await D(p, 'SETTINGS.sbPos')) !== want; i++) await click(p, '#sbPos'); return D(p, 'SETTINGS.sbPos'); }
async function setFlag(p, sel, key, want) { if ((await D(p, 'SETTINGS.' + key)) !== want) await click(p, sel); return D(p, 'SETTINGS.' + key); }
async function clearAll(p) { await click(p, '#sbClear'); await p.waitForTimeout(300); }
// 版面檢查（可見的元素都在畫面內、互不重疊、≥44px）
const layout = p => p.evaluate(() => {
  const R = e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height }; };
  const shown = e => e && !e.closest('[hidden]') && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0;
  const ov = (a, b) => a.l < b.r - 0.5 && b.l < a.r - 0.5 && a.t < b.b - 0.5 && b.t < a.b - 0.5;
  const W = innerWidth, H = innerHeight, inV = r => r.l >= -0.5 && r.t >= -0.5 && r.r <= W + 0.5 && r.b <= H + 0.5;
  const bar = [...document.querySelectorAll('#sbBar button')].filter(shown).map(R), ctl = [...document.querySelectorAll('#phoneCtl button')].filter(shown).map(R);
  const list = shown(document.getElementById('sbList')) ? R(document.getElementById('sbList')) : null, hud = shown(document.getElementById('monHud')) ? R(document.getElementById('monHud')) : null;
  const items = [...document.querySelectorAll('#sbList button')].map(R);
  const stick = shown(document.getElementById('vrStick')) ? R(document.getElementById('vrStick')) : null;
  const center = { l: W * 0.3, r: W * 0.7, t: H * 0.3, b: H * 0.62 };
  return { W, H, nBar: bar.length, barIn: bar.every(inV), barMinH: Math.min(...bar.map(r => r.h)), barOvCtl: bar.some(a => ctl.some(c => ov(a, c))), barOvHud: !!hud && bar.some(a => ov(a, hud)), barOvCenter: bar.some(a => ov(a, center)),
    barOvStick: !!stick && bar.some(a => ov(a, stick)),
    list: !!list, listIn: !list || inV(list), listOvCtl: !!list && ctl.some(c => ov(list, c)), listOvBar: !!list && bar.some(a => ov(list, a)), listOvHud: !!list && !!hud && ov(list, hud), listOvStick: !!list && !!stick && ov(list, stick),
    itemMinH: items.length ? Math.min(...items.map(r => r.h)) : 0, listScroll: !!list && document.getElementById('sbList').scrollHeight > document.getElementById('sbList').clientHeight,
    hScroll: document.documentElement.scrollWidth > W + 1 };
});
async function layoutCheck(p, tag) {
  await p.waitForTimeout(1200);
  if (await vis(p, '#sbList')) await click(p, '#sbMenu');
  await p.waitForTimeout(300); const a = await layout(p); await p.screenshot({ path: path.join(SHOT, `layout-${tag}-closed.png`) });
  ok(`⑧ ${tag} 選單收起：5 個快速鍵都在畫面內、≥44px、不擋底部按鈕／左上血條／搖桿、畫面中間淨空、沒有水平捲動`, a.nBar === 5 && a.barIn && a.barMinH >= 43.5 && !a.barOvCtl && !a.barOvHud && !a.barOvStick && !a.barOvCenter && !a.hScroll, a);
  await click(p, '#sbMenu'); await p.waitForTimeout(400); const b = await layout(p); await p.screenshot({ path: path.join(SHOT, `layout-${tag}-menu.png`) });
  ok(`⑧ ${tag} 選單打開：在畫面內、可捲動、項目 ≥44px、不擋底部按鈕／快速鍵／血條／搖桿`, b.list && b.listIn && b.itemMinH >= 43.5 && !b.listOvCtl && !b.listOvBar && !b.listOvHud && !b.listOvStick && !b.hScroll, b);
  // 技能表打開時整個蓋住（快速鍵點不到）
  await click(p, '#skBtn2'); await p.waitForTimeout(700);
  const cov = await p.evaluate(() => { const e = document.getElementById('sbPos'), r = e.getBoundingClientRect(); const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!h && !e.contains(h) && !!h.closest('#skills'); });
  ok(`⑧ ${tag} 開技能表時快速鍵被技能表蓋住（不擋技能表）`, cov);
  await click(p, '#skClose'); await p.waitForTimeout(500);
  await click(p, '#sbMenu'); await p.waitForTimeout(200);
}
(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  const mk = (w, h, mob) => b.newContext(mob ? { viewport: { width: w, height: h }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, userAgent: UA } : { viewport: { width: w, height: h }, deviceScaleFactor: 1, permissions: ['camera'] });
  const ctx = await mk(390, 844, true);
  const p = await ctx.newPage(), errs = [];
  const hook = pg => { pg.on('pageerror', e => errs.push('pageerror: ' + e.message)); pg.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); }); };
  hook(p);
  await p.goto(URL0, { waitUntil: 'load' }); await boot(p);
  await p.evaluate(() => { try { localStorage.removeItem('runeSettings'); } catch (e) {} });
  await p.reload({ waitUntil: 'load' }); await boot(p);
  ok('預設：移動開、無敵關、位置腳下', JSON.stringify(await D(p, '[SETTINGS.sbMove, SETTINGS.sbInv, SETTINGS.sbPos]')) === JSON.stringify([true, false, 'feet']));

  // ① 一般森林模式：速度、距離（程式狀態量）
  await enter(p, '#vrBtn');
  ok('① 一般森林：不是練習版、沒有練習版快速鍵', (await D(p, 'SANDBOX.on')) === false && !(await vis(p, '#sbBar')));
  ok('① 常數 MON_SPD_K＝0.5、MON_DIST_K＝0.75', JSON.stringify(await D(p, '[MON_SPD_K, MON_DIST_K, VR_SPAWN_D]')) === '[0.5,0.75,45]');
  const dist = await D(p, `(() => { const pk = MON.packing, px = VR.px, pz = VR.pz, out = []; MON.packing = true; try { for (let i = 0; i < 200; i++) { const m = monSpawn('slime'); out.push(Math.hypot(m.w.x - VR.px * 0.5, m.w.z - VR.pz)); const j = MON.list.indexOf(m); MON.list.splice(j, 1); m.hp = 0; monFree(m); } } finally { MON.packing = pk; } return { min: Math.min(...out), max: Math.max(...out), avg: out.reduce((a, b) => a + b, 0) / out.length }; })()`);
  ok('① 生成距離 33.75～41.25 公尺（改前 45～55 的 0.75 倍；平均約 37.5）', dist.min >= 33.75 - 0.01 && dist.max <= 41.25 + 0.01 && near(dist.avg, 37.5, 1.2) && near(dist.avg / 50, 0.75, 0.03), dist);
  const spd = await D(p, `(() => { const r = {}; for (const t of ['golem', 'knight', 'skeleton']) { const pk = MON.packing; MON.packing = true; let m; try { m = monSpawn(t); } finally { MON.packing = pk; } m.entT = 0; m.stun = 0; m.st = null; m.kx = m.ky = 0; m.age = 0;
      const x0 = m.w.x, z0 = m.w.z, dt = 0.1; vrMon(m, dt, monU()); const mv = Math.hypot(m.w.x - x0, m.w.z - z0) / dt, old = m.sp * 2.2;   /* 改前：m.sp×2.2 公尺／秒 */
      r[t] = { mv: +mv.toFixed(4), old: +old.toFixed(4), ratio: +(mv / old).toFixed(4), sp: m.sp, Tsp: m.T.sp }; const j = MON.list.indexOf(m); MON.list.splice(j, 1); m.hp = 0; monFree(m); } return r; })()`);
  ok('① 移動速度＝改前的 0.5 倍（石像、騎士、骷髏 vrMon 一步的位移）', Object.values(spd).every(o => near(o.ratio, 0.5, 0.01)), spd);
  ok('① 怪物本身速度值沒動（m.sp＝T.sp×0.75 前 5 波）', Object.values(spd).every(o => near(o.sp, o.Tsp * 0.75, 1e-6)), spd);
  const liz = await D(p, `(() => { const pk = MON.packing; MON.packing = true; let m; try { m = monSpawn('lizard'); } finally { MON.packing = pk; } const st = []; for (const d of [14, 13]) { m.w.x = VR.px; m.w.z = VR.pz - d; m.stopT = 0; monSpecial(m, 0.016); st.push(m.stopT); } const j = MON.list.indexOf(m); MON.list.splice(j, 1); m.hp = 0; monFree(m); return st; })()`);
  ok('① 火焰蜥蜴停下吐火距離 18 → 13.5 公尺（14 公尺還在走、13 公尺停下）', JSON.stringify(liz) === '[0,1]', liz);
  // 波次照常（一般模式會自己出怪）
  await p.waitForFunction(() => __sim.dbg('MON.wave >= 1 && MON.list.length > 0'), null, { timeout: 120000, polling: 500 }).catch(() => {});
  const w1 = await D(p, '({ wave: MON.wave, n: MON.list.length })'); ok('① 一般森林照常自動出怪', w1.wave >= 1 && w1.n > 0, w1);
  await p.screenshot({ path: path.join(SHOT, 'forest-normal.png') });
  await leave(p);

  // ② 入口（V0.3.22：其他模式選單）
  await click(p, '#tCoop'); await p.waitForTimeout(700);
  const ent = await p.evaluate(() => { const e = document.getElementById('sbBtn'), f = document.getElementById('vrBtn'); return e && { txt: e.querySelector('b').textContent, cls: e.className, sameStyle: e.classList.contains('mode') && f.classList.contains('mode'), h: e.getBoundingClientRect().height }; });
  ok('② V0.3.22 其他模式選單有「森林模式（練習版）」（同樣的模式卡片、≥44px）', !!ent && ent.txt === '森林模式（練習版）' && ent.sameStyle && ent.h >= 44 && await vis(p, '#sbBtn') && await vis(p, '#vrBtn') && !(await vis(p, '#prPick')), ent);
  await p.screenshot({ path: path.join(SHOT, 'practice-pick.png') });
  await click(p, '#sbBtn');
  await p.waitForFunction(() => !document.getElementById('phoneCtl').hidden && document.body.classList.contains('vr'), null, { timeout: 300000, polling: 500 });
  await calm(p); await p.waitForTimeout(8000);
  const s0 = await D(p, '({ sb: SANDBOX.on, n: MON.list.length, q: MON.queue.length, wave: MON.wave, nb: NEWBIE.on, kind: PRACTICE.kind })');
  ok('② 進去不自動刷怪（8 秒後 0 隻、沒有波次、沒有教學）', s0.sb && s0.n === 0 && s0.q === 0 && s0.wave === 0 && !s0.nb, s0);
  ok('② 快速鍵出現、選單預設收起、AR 切換鈕也在', await vis(p, '#sbBar') && !(await vis(p, '#sbList')) && await vis(p, '#arTglBtn'));
  const lbl = await p.evaluate(() => [...document.querySelectorAll('#sbBar button')].map(b => b.textContent));
  ok('② 快速鍵文字', JSON.stringify(lbl) === JSON.stringify(['怪物選單', '怪物移動：開', '怪物無敵：關', '位置：腳下', '清除全部']), lbl);
  await p.screenshot({ path: path.join(SHOT, 'sandbox-empty.png') });

  // ③ 選單列出全部怪物，每一隻都召喚得出來
  await click(p, '#sbMenu'); await p.waitForTimeout(300);
  const menu = await p.evaluate(() => [...document.querySelectorAll('#sbList button')].map(b => b.textContent));
  const want = await D(p, 'Object.keys(MT).filter(t => t !== "eboss").map(t => MT[t].name).concat(EB_NAME)');
  ok(`③ 選單列出全部怪物（${want.length} 項：MT 全部＋元素魔像五屬性）`, JSON.stringify(menu) === JSON.stringify(want), { menu });
  await p.screenshot({ path: path.join(SHOT, 'sandbox-menu.png') });
  await setFlag(p, '#sbMove', 'sbMove', false);   // 召喚測試時不動（位置好量）
  const got = [], badS = [];
  const list = await D(p, 'SB_LIST.map(o => ({ t: o.t, inn: o.inn ?? null, name: o.name }))');
  const e0 = errs.length;
  for (let i = 0; i < list.length; i++) {
    const r = await summon(p, i);
    if (!r || r.t !== list[i].t || (list[i].inn != null && r.inn !== list[i].inn)) badS.push({ i, want: list[i], got: r }); else got.push(r.name);
    if (i % 5 === 4 || i === list.length - 1) { await p.waitForTimeout(600); await p.screenshot({ path: path.join(SHOT, `summon-${String(i).padStart(2, '0')}.png`) }); await clearAll(p); }
  }
  ok(`③ 每一隻都召喚得出來（${got.length}／${list.length}），召喚過程 0 錯誤`, badS.length === 0 && got.length === list.length && errs.length === e0, { badS, errs: errs.slice(e0, e0 + 3) });

  // ④ 五種生成位置
  const POS = await D(p, '({ near: SB_POS_D.near, mid: SB_POS_D.mid, far: SB_POS_D.far })');
  const golemI = list.findIndex(o => o.t === 'golem'), slimeI = list.findIndex(o => o.t === 'slime'), bossI = list.findIndex(o => o.t === 'boss');
  const posRes = {};
  for (const pos of ['feet', 'near', 'mid', 'far', 'orig']) {
    await setPos(p, pos); const r = await summon(p, golemI); await p.waitForTimeout(500);
    const onScr = await D(p, `(() => { const m = MON.list[MON.list.length - 1]; return m.x !== 9e3 && Math.abs(m.x) < 5 && Number.isFinite(m.r); })()`);
    posRes[pos] = { d: +r.d.toFixed(3), fwd: +r.fwd.toFixed(3), onScr };
    await p.screenshot({ path: path.join(SHOT, `pos-${pos}.png`) }); await clearAll(p);
  }
  const feetD = await D(p, 'sbDist("golem", "feet")');
  ok('④ 腳下：玩家正前方、半徑＋1.2 公尺（石像 2.14）、鏡頭看得到', near(posRes.feet.d, feetD, 0.02) && posRes.feet.fwd > 0.99 && posRes.feet.onScr && near(feetD, 1.45 * 0.65 + 1.2, 0.01), posRes.feet);
  ok(`④ 近／中／遠：${POS.near}／${POS.mid}／${POS.far} 公尺、在前方`, near(posRes.near.d, POS.near, 0.02) && near(posRes.mid.d, POS.mid, 0.02) && near(posRes.far.d, POS.far, 0.02) && posRes.near.fwd > 0.97 && posRes.mid.fwd > 0.97 && posRes.far.fwd > 0.97, posRes);
  ok('④ 原位：森林模式本來的生成方式（33.75～41.25 公尺）', posRes.orig.d >= 33.7 && posRes.orig.d <= 41.3, posRes.orig);
  await setPos(p, 'feet');
  const r0 = await summon(p, slimeI), rb = await summon(p, bossI);
  const fb = await D(p, `(() => MON.list.map(m => ({ t: m.type, d: Math.hypot(m.w.x - VR.px, m.w.z - VR.pz), wr: m.wr, zc: m.x !== 9e3 })))()`);
  ok('④ 腳下不卡進身體／鏡頭（史萊姆 ≥1.6、史萊姆王＝半徑＋1.2；都畫得出來）', fb.length === 2 && fb.every(o => o.d - o.wr >= 1.0 - 1e-6 && o.d >= 1.6 - 1e-6 && o.zc), fb);
  await p.screenshot({ path: path.join(SHOT, 'pos-feet-slime-boss.png') }); await clearAll(p);
  // 轉身後「腳下」跟著面向
  await D(p, 'VR.yaw = 1.2; 1'); await p.waitForTimeout(300); const ry = await summon(p, golemI);
  ok('④ 轉向後腳下仍在玩家面前（不會被夾回路的前方）', ry && ry.fwd > 0.99 && near(ry.d, feetD, 0.02), ry); await p.waitForTimeout(1500);
  const ry2 = await D(p, '(() => { const m = MON.list[MON.list.length - 1]; return { d: Math.hypot(m.w.x - VR.px, m.w.z - VR.pz), fwd: ((m.w.x - VR.px) * -Math.sin(VR.yaw) + (m.w.z - VR.pz) * -Math.cos(VR.yaw)) / Math.hypot(m.w.x - VR.px, m.w.z - VR.pz) }; })()');
  ok('④ 轉向後 1.5 秒還在原處', near(ry2.d, feetD, 0.02) && ry2.fwd > 0.99, ry2);
  await clearAll(p); await D(p, 'VR.yaw = 0; 1'); await p.waitForTimeout(300);

  // ⑤ 移動開關
  await setPos(p, 'near'); await setFlag(p, '#sbMove', 'sbMove', false);
  const a0 = await summon(p, slimeI); await p.waitForTimeout(3000);
  const a1 = await D(p, '(() => { const m = MON.list[0]; return { x: m.w.x, z: m.w.z, yaw: m.yaw }; })()');
  ok('⑤ 移動關：3 秒後位置完全不變', a1.x === a0.x && a1.z === a0.z, { a0: [a0.x, a0.z], a1 });
  await D(p, '(() => { const m = MON.list[0]; monHurt(m, 0.5, 4, true); return 1; })()'); await p.waitForTimeout(1200);
  const a2 = await D(p, '(() => { const m = MON.list[0]; return { x: m.w.x, z: m.w.z, flash: m.flashT }; })()');
  ok('⑤ 移動關：被土擊退也不動（受擊反應照有）', a2.x === a0.x && a2.z === a0.z, a2);
  await D(p, 'VR.px = 3; 1'); await p.waitForTimeout(1500);
  let a3; for (let t = 0; t < 30; t++) { a3 = await D(p, '(() => { const m = MON.list[0]; const want = Math.atan2(VR.px - m.w.x, VR.pz - m.w.z); return { yaw: m.yaw, want, x: m.w.x, z: m.w.z, t: ' + t + ' }; })()'); if (Math.abs(Math.atan2(Math.sin(a3.yaw - a3.want), Math.cos(a3.yaw - a3.want))) <= 0.05) break; await p.waitForTimeout(150); }   // V0.3.22：轉向是逐格追（每秒 5 倍），無頭 swiftshader 掉格時 1.5 秒不一定轉完 → 最多再等 4.5 秒
  ok('⑤ 移動關：玩家走開會轉向玩家、位置不變', near(Math.atan2(Math.sin(a3.yaw - a3.want), Math.cos(a3.yaw - a3.want)), 0, 0.05) && a3.x === a0.x && a3.z === a0.z, a3);
  await D(p, 'VR.px = 0; 1'); await clearAll(p);
  await setFlag(p, '#sbMove', 'sbMove', true); await setPos(p, 'far');
  const g0 = await summon(p, golemI); await p.waitForTimeout(5000);
  const g1 = await D(p, '(() => { const m = MON.list[0]; return Math.hypot(m.w.x - VR.px, m.w.z - VR.pz); })()');
  ok('⑤ 移動開：會走過來（5 秒內距離變近）', g1 < g0.d - 0.3, { d0: g0.d, d1: g1 });
  await clearAll(p); await setPos(p, 'near'); await summon(p, slimeI); await p.waitForTimeout(9000);
  const g2 = await D(p, '(() => { const m = MON.list[0]; return { d: Math.hypot(m.w.x - VR.px, m.w.z - VR.pz), atk: !!m.atk, n: MON.list.length, hp: MON.hp, max: MON.maxHp }; })()');
  ok('⑤ 移動開：走到面前停住（≥2.2 公尺、不出手、還在、玩家不扣血）', g2.n === 1 && g2.d >= 2.0 && !g2.atk && g2.hp === g2.max, g2);
  await p.screenshot({ path: path.join(SHOT, 'move-on-stop.png') }); await clearAll(p);

  // ⑥ 無敵、清除
  await setFlag(p, '#sbMove', 'sbMove', false); await setPos(p, 'near'); await setFlag(p, '#sbInv', 'sbInv', true);
  await summon(p, golemI); const lb0 = await D(p, 'MON.lbl.length');
  const iv = await D(p, '(() => { const m = MON.list[0]; for (let i = 0; i < 5; i++) monHurt(m, 50, 0, true); return { n: MON.list.length, hp: m.hp, max: m.maxHp, tot: m.sbTot }; })()');
  let lb1 = 0; for (let t = 0; t < 15 && !lb1; t++) { await p.waitForTimeout(200); lb1 = await D(p, 'MON.lbl.filter(o => o.el && /^[0-9]+([.][0-9])?$/.test(o.el.textContent)).length'); }
  ok('⑥ 無敵開：打 5×50 也打不死、血回滿、累計傷害有記', iv.n === 1 && iv.hp > 0 && iv.tot >= 250, iv);
  ok('⑥ 無敵開：頭上浮傷害數字', lb1 >= 1, { lb0, lb1 });
  await p.screenshot({ path: path.join(SHOT, 'invincible.png') });
  await setFlag(p, '#sbInv', 'sbInv', false);
  const iv2 = await D(p, '(() => { const m = MON.list[0]; monHurt(m, 1e3, 0, true); return MON.list.length; })()');
  ok('⑥ 無敵關：打得死', iv2 === 0, iv2);
  for (let i = 0; i < 3; i++) await summon(p, slimeI);
  const c0 = await D(p, 'MON.list.length'); await click(p, '#sbClear'); await p.waitForTimeout(400); const c1 = await D(p, 'MON.list.length + SANDBOX.q.length');
  ok('⑥ 清除全部', c0 === 3 && c1 === 0, { c0, c1 });

  // ⑦ 設定保留
  await setFlag(p, '#sbMove', 'sbMove', false); await setFlag(p, '#sbInv', 'sbInv', true); await setPos(p, 'mid');
  const ls = await p.evaluate(() => { const o = JSON.parse(localStorage.getItem('runeSettings') || '{}'); return [o.sbMove, o.sbInv, o.sbPos]; });
  ok('⑦ 存進 localStorage（runeSettings）', JSON.stringify(ls) === '[false,true,"mid"]', ls);
  // ⑧ 版面（手機直 390×844）——在練習版裡面量
  await layoutCheck(p, '390x844');
  await p.setViewportSize({ width: 360, height: 640 }); await layoutCheck(p, '360x640');
  await p.setViewportSize({ width: 844, height: 390 }); await p.waitForTimeout(2500); await layoutCheck(p, '844x390');
  await p.setViewportSize({ width: 390, height: 844 }); await p.waitForTimeout(2500);
  await click(p, '#endBtn'); await p.waitForTimeout(1200);
  ok('V0.3.22 結束回其他模式選單、快速鍵收起、練習版關掉', await vis(p, '#panel') && !(await vis(p, '#prPick')) && !(await vis(p, '#sbBar')) && !(await vis(p, '#sbList')) && (await D(p, 'SANDBOX.on')) === false);
  await p.reload({ waitUntil: 'load' }); await boot(p);
  ok('⑦ 重新整理後保留（移動關、無敵開、位置中）', JSON.stringify(await D(p, '[SETTINGS.sbMove, SETTINGS.sbInv, SETTINGS.sbPos]')) === '[false,true,"mid"]');
  await enter(p, '#sbBtn');
  const lbl2 = await p.evaluate(() => [...document.querySelectorAll('#sbBar button')].map(b => b.textContent));
  ok('⑦ 再進練習版：快速鍵顯示保留的設定', JSON.stringify(lbl2) === JSON.stringify(['怪物選單', '怪物移動：關', '怪物無敵：開', '位置：中', '清除全部']), lbl2);
  await click(p, '#endBtn'); await p.waitForTimeout(1200);
  // 練習版之後進一般森林：不會帶著練習版
  await click(p, '#vrBtn');
  await p.waitForFunction(() => !document.getElementById('phoneCtl').hidden && document.body.classList.contains('vr'), null, { timeout: 300000, polling: 500 }); await p.waitForTimeout(1500);
  ok('練習版之後進一般森林：沒有練習版（SANDBOX 關、沒有快速鍵）', (await D(p, 'SANDBOX.on')) === false && !(await vis(p, '#sbBar')));
  await click(p, '#endBtn'); await p.waitForTimeout(1000);
  await p.close();

  // ⑧ 電腦 1280×800
  const ctx2 = await mk(1280, 800, false); const p2 = await ctx2.newPage(); hook(p2);
  await p2.goto(URL0, { waitUntil: 'load' }); await boot(p2);
  await enter(p2, '#sbBtn');
  await setPos(p2, 'feet');
  await click(p2, '#sbMenu'); await p2.waitForTimeout(300);
  const lst2 = await D(p2, 'SB_LIST.map(o => o.t)');
  await summon(p2, lst2.indexOf('knight')); await setPos(p2, 'near'); await summon(p2, lst2.indexOf('golem')); await click(p2, '#sbMenu'); await p2.waitForTimeout(300);
  await layoutCheck(p2, '1280x800');
  await p2.close();

  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 6));
  await b.close(); srv.close();
  console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); if (res.bad.length) console.log(res.bad.join('\n'));
  process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
