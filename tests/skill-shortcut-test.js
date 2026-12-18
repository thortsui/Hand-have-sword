// V0.3.24 快速鍵設置測試（使用者：「製作新的功能 快速鍵設置 可以讓玩家自訂手勢去施放魔法（可以修改手勢）」）
//   ① 設定頁用點選方式把火球改成「比一→張開」→ 存 → 重新整理還在 → ?sim 用連招真流程（comboStep）餵新順序放得出火球、舊順序不再是火球
//   ② 衝突：把冰球設成爆炎的順序 → 不能存（儲存鈕停用、訊息寫出跟哪一招撞）
//   ③ 換握拳／張開：跳確認視窗（取消＝不換、確定＝換）→ 存；?sim 檢查拔劍／引爆看的原始判定（gestBase）和連招都改看新手勢；
//      再用 3D 測試手 → 真的 MediaPipe → 遊戲（hand-rig）實際比一次（RIG=0 可略過）
//   ④ 全部還原（確認後招式順序、手勢都回預設）
//   ⑤ 錄製：?sim 用手勢流（含一閃而過的雜訊步驟）錄一次；在設定頁（不是鏡頭模式）錄製鈕要隱藏
//   手機 390×844、電腦 1280×800 截圖存 docs/experiments/skill_shortcut/；console 錯誤 0
// 用法：node tests/skill-shortcut-test.js [port] [phone|desktop|both|rig]（rig＝只跑真手；RIG=0 不跑真手）
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8991), WHICH = process.argv[3] || 'both', SHOT = path.join(ROOT, 'docs/experiments/skill_shortcut');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36';
const URL0 = `http://127.0.0.1:${PORT}`;

async function openSettings(p) {
  await p.goto(URL0 + '/index.html', { waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 180000 });
  for (let t = 0; t < 40 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
  if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await p.evaluate(() => document.getElementById('qpSkip').click()); await p.waitForTimeout(300); }
  await p.waitForTimeout(1500);
  await p.locator('#tSet').click({ force: true }); await p.waitForTimeout(800);
}
const pickSkill = (p, name) => p.evaluate(n => { const q = document.getElementById('kbQ'); q.value = n; q.dispatchEvent(new Event('input')); const b = [...document.querySelectorAll('#kbList button')].find(x => x.firstChild.textContent === n); if (b) b.click(); return !!b; }, name);
const pal = (p, roles) => p.evaluate(rs => { for (const r of rs) document.querySelector(`#kbPal button[data-p="${r}"]`).click(); }, roles);

async function run(kind) {
  const phone = kind === 'phone', res = { kind, ok: [], bad: [] };
  const ok = (name, cond, extra) => { const s = name + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log((cond ? '✓ ' : '✗ ') + `[${kind}] ` + s); };
  const b = await pw.chromium.launch({ args: ARGS });
  const ctx = await b.newContext(phone ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, userAgent: UA, serviceWorkers: 'block' }
    : { viewport: { width: 1280, height: 800 }, permissions: ['camera'], serviceWorkers: 'block' });
  const p = await ctx.newPage(), errs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  const shot = n => p.screenshot({ path: path.join(SHOT, `${kind}-${n}.png`) });
  const vis = sel => p.evaluate(s => { const e = document.querySelector(s); return !!e && !e.closest('[hidden]') && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0; }, sel);
  const ls = k => p.evaluate(k => localStorage.getItem(k), k);
  await openSettings(p);
  await p.evaluate(() => { localStorage.removeItem('runeSkillSeq'); localStorage.removeItem('runeGestures'); });
  ok('設定頁有「快速鍵設置」', await vis('#kbList') && await vis('#kbCat'));
  ok('分類有 7 種', (await p.evaluate(() => [...document.querySelectorAll('#kbCat option')].map(o => o.value).join())) === '單屬性,融合,數字招式,奧義,組合技,已自訂,全部');
  // ① 點選改火球
  ok('找到火球', await pickSkill(p, '火球'));
  ok('編輯區出現', await vis('#kbEdit'));
  ok('不在鏡頭模式：錄製鈕隱藏、顯示說明', !(await vis('#kbRecBtn')) && await vis('#kbRecNo'));
  await p.evaluate(() => document.getElementById('kbClear').click());
  ok('清空後不能存', await p.evaluate(() => document.getElementById('kbSave').disabled));
  await pal(p, ['point']);
  ok('沒有放招收尾 → 不能存', await p.evaluate(() => document.getElementById('kbSave').disabled && /放招/.test(document.getElementById('kbMsg').textContent)));
  await pal(p, ['open']);
  ok('新順序顯示 比一→張開', (await p.evaluate(() => [...document.querySelectorAll('#kbSeq span')].map(x => x.textContent).join('→'))) === '比一→張開');
  await p.evaluate(() => document.getElementById('kbEdit').scrollIntoView({ block: 'center' })); await p.waitForTimeout(200); await shot('1-edit');
  ok('可以存', !(await p.evaluate(() => document.getElementById('kbSave').disabled)));
  await p.evaluate(() => document.getElementById('kbSave').click());
  ok('存進 localStorage', (await ls('runeSkillSeq')) === JSON.stringify({ 'sword,open': ['point', 'open'] }), await ls('runeSkillSeq'));
  // 插在收尾前：火球已經是 比一→張開，再點「三」應該插在張開前面
  await pal(p, ['three']); ok('點手勢會插在放招前面', (await p.evaluate(() => [...document.querySelectorAll('#kbSeq span')].map(x => x.textContent).join('→'))) === '比一→三→張開');
  await p.evaluate(() => document.getElementById('kbBack').click());
  // ② 衝突：冰球 → 火訣→握拳→張開（＝爆炎）
  ok('找到冰球', await pickSkill(p, '冰球'));
  await p.evaluate(() => document.getElementById('kbClear').click()); await pal(p, ['sword', 'fist', 'open']);
  const cf = await p.evaluate(() => ({ dis: document.getElementById('kbSave').disabled, msg: document.getElementById('kbMsg').textContent }));
  ok('跟爆炎同順序 → 不能存、說明撞到爆炎', cf.dis && /爆炎/.test(cf.msg), cf);
  await p.evaluate(() => document.getElementById('kbEdit').scrollIntoView({ block: 'center' })); await p.waitForTimeout(200); await shot('2-conflict');
  // 長連招衝突：冰球 → 火訣→冰訣→雷訣→比一→張開（三屬性長連招，表裡沒有）
  await p.evaluate(() => document.getElementById('kbClear').click()); await pal(p, ['sword', 'mr', 'rock', 'point', 'three', 'four', 'point', 'open']);
  const cg = await p.evaluate(() => ({ dis: document.getElementById('kbSave').disabled, msg: document.getElementById('kbMsg').textContent }));
  ok('跟動態長連招同順序 → 不能存', cg.dis && /長連招/.test(cg.msg), cg);
  // 前綴提醒：冰球 → 火訣→握拳→比一→張開 是「火訣→握拳→比一→…」（連環爆炎？）的開頭 → 看有沒有提醒；這裡用 火訣→握拳→三 → 是奧義的開頭
  await p.evaluate(() => document.getElementById('kbClear').click()); await pal(p, ['sword', 'fist', 'three', 'open']);
  const pf = await p.evaluate(() => ({ dis: document.getElementById('kbSave').disabled, msg: document.getElementById('kbMsg').textContent }));
  ok('是別招的開頭 → 提醒但可以存', !pf.dis && /開頭/.test(pf.msg), pf);
  // ③ 換握拳／張開：確認視窗
  const selFist = '#gestList select[data-r="fist"]', selOpen = '#gestList select[data-r="open"]';
  ok('手勢清單有張開、握拳', await p.evaluate(([a, b2]) => !!document.querySelector(a) && !!document.querySelector(b2), [selFist, selOpen]));
  await p.locator(selFist).scrollIntoViewIfNeeded(); await p.selectOption(selFist, 'thumbdown');
  ok('換握拳 → 跳確認視窗，說明拔劍', await vis('#kbConfirm') && /拔劍/.test(await p.evaluate(() => document.getElementById('kbCfTxt').textContent)));
  await p.waitForTimeout(200); await shot('3-confirm');
  await p.evaluate(() => document.getElementById('kbCfNo').click());
  ok('取消 → 選單回到握拳', !(await vis('#kbConfirm')) && (await p.inputValue(selFist)) === 'fist');
  await p.selectOption(selFist, 'thumbdown'); await p.evaluate(() => document.getElementById('kbCfOk').click());
  await p.selectOption(selOpen, 'ok');
  ok('換張開 → 跳確認視窗，說明放招', await vis('#kbConfirm') && /放招/.test(await p.evaluate(() => document.getElementById('kbCfTxt').textContent)));
  await p.evaluate(() => document.getElementById('kbCfOk').click());
  ok('儲存手勢可以按', !(await p.evaluate(() => document.getElementById('gestSave').disabled)), await p.evaluate(() => document.getElementById('gestMsg').textContent));
  await p.evaluate(() => document.getElementById('gestSave').click());
  ok('手勢存進 localStorage', (g => g.open === 'ok' && g.fist === 'thumbdown' && Object.keys(g).length === 2)(JSON.parse((await ls('runeGestures')) || '{}')), await ls('runeGestures'));
  // 重新整理後還在
  await openSettings(p);
  ok('重新整理後：火球還是 比一→張開（OK）', await pickSkill(p, '火球') && /^比一→張開/.test(await p.evaluate(() => [...document.querySelectorAll('#kbSeq span')].map(x => x.textContent).join('→'))), await p.evaluate(() => document.getElementById('kbSeq').textContent));
  ok('重新整理後：握拳、張開選單保留', (await p.inputValue(selFist)) === 'thumbdown' && (await p.inputValue(selOpen)) === 'ok');
  await p.evaluate(() => { document.getElementById('kbCat').value = '已自訂'; document.getElementById('kbCat').dispatchEvent(new Event('change')); });
  ok('「已自訂」分類只有火球', (await p.evaluate(() => [...document.querySelectorAll('#kbList button')].map(x => x.firstChild.textContent).join())) === '火球');
  await p.evaluate(() => document.getElementById('kbList').scrollIntoView({ block: 'start' })); await p.waitForTimeout(200); await shot('4-custom-list');
  // ?sim：連招真流程
  await p.goto(URL0 + '/index.html?sim', { waitUntil: 'load' }); await p.waitForFunction(() => window.__sim, null, { timeout: 180000 });
  const sim = await p.evaluate(() => { const S = window.__sim, D = s => S.dbg(s);
    const fb = D("SKILLS.find(s => s.name === '火球').seq.join()");
    const nNew = [0, 1, 2].map(() => S.feedSeq(['point', 'open'])), nOld = [0, 1, 2].map(() => S.feedSeq(['sword', 'open']));
    const nova = S.feedSeq(['sword', 'fist', 'open']), mp = S.matchPoses(['point', 'open']), mpOld = S.matchPoses(['sword', 'open']);
    const gb = { td: S.gestBase({ thumbdown: 0.9, fist: 0.1 }, false, false), fist: S.gestBase({ fist: 0.9 }, true, false), ok: S.gestBase({ ok: 0.85 }, false, false), open: S.gestBase({ open: 0.9 }, false, true) };
    const on = D("[...POSE_ON].join()"), name = D("POSE_NAME.open + '/' + POSE_NAME.fist");
    S.rec(true); const r1 = S.feedSeq(['gun@0.15', 'mr', 'point', 'thumb@0.12', 'three', 'open']), rec = S.rec(false);
    return { fb, nNew, nOld, nova, mp: mp && mp.name, mpOld: mpOld && mpOld.name, gb, on, name, r1, rec };
  });
  ok('?sim：火球的順序是 point,open', sim.fb === 'point,open', sim.fb);
  ok('?sim：餵 比一→張開 → 放出火球（3/3）', sim.nNew.every(x => x === '火球'), sim.nNew);
  ok('?sim：餵舊順序 火訣→張開 → 不是火球（3/3）', sim.nOld.every(x => x !== '火球'), sim.nOld);
  ok('?sim：matchPoses 也一樣', sim.mp === '火球' && sim.mpOld !== '火球', [sim.mp, sim.mpOld]);
  ok('?sim：其他招不受影響（火訣→握拳→張開＝爆炎）', sim.nova === '爆炎', sim.nova);
  ok('?sim：倒讚 → 拔劍／引爆的握拳判定成立、連招角色是握拳', sim.gb.td.fist === true && sim.gb.td.fistE > 0.9 && sim.gb.td.pe.fist === 0.9, sim.gb.td);
  ok('?sim：原本的握拳不再算握拳', sim.gb.fist.fist === false && !(sim.gb.fist.pe.fist > 0), sim.gb.fist);
  ok('?sim：OK → 放招的張開判定成立', sim.gb.ok.open === true && sim.gb.ok.pe.open === 0.85, sim.gb.ok);
  ok('?sim：原本的張開不再算張開', sim.gb.open.open === false && !(sim.gb.open.pe.open > 0), sim.gb.open);
  ok('?sim：OK、倒讚有打開辨識', /(^|,)ok(,|$)/.test(sim.on) && /thumbdown/.test(sim.on));
  ok('?sim：名稱顯示換過的手勢', sim.name === '張開（OK）/握拳（倒讚）', sim.name);
  ok('?sim 錄製：雜訊步驟濾掉、錄完不放招', sim.r1 === null && sim.rec.last && sim.rec.last.join() === 'mr,point,three,open', sim);
  // ④ 全部還原
  await openSettings(p);
  await p.evaluate(() => document.getElementById('kbAll').scrollIntoView({ block: 'center' }));
  await p.evaluate(() => document.getElementById('kbAll').click());
  ok('全部還原 → 跳確認視窗', await vis('#kbConfirm'));
  await p.evaluate(() => document.getElementById('kbCfOk').click()); await p.waitForTimeout(200);
  ok('全部還原 → localStorage 兩個都清掉', (await ls('runeSkillSeq')) === null && (await ls('runeGestures')) === null, [await ls('runeSkillSeq'), await ls('runeGestures')]);
  ok('全部還原 → 選單回預設', (await p.inputValue(selFist)) === 'fist' && (await p.inputValue(selOpen)) === 'open');
  await p.evaluate(() => document.getElementById('gestList').scrollIntoView({ block: 'start' })); await p.waitForTimeout(200); await shot('5-reset');
  await p.goto(URL0 + '/index.html?sim', { waitUntil: 'load' }); await p.waitForFunction(() => window.__sim, null, { timeout: 180000 });
  const back = await p.evaluate(() => [window.__sim.feedSeq(['sword', 'open']), window.__sim.feedSeq(['point', 'open'])]);
  ok('還原後：火訣→張開＝火球、比一→張開 不是火球', back[0] === '火球' && back[1] !== '火球', back);
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await b.close();
  return res;
}
// ③ 真的手：3D 測試手 → MediaPipe → 遊戲。握拳換成倒讚、張開換成 OK
async function rig() {
  const res = { kind: 'rig', ok: [], bad: [] }, N = +(process.env.RIG_N || 4);
  const ok = (name, cond, extra) => { const s = name + (extra !== undefined ? ' ' + JSON.stringify(extra) : ''); (cond ? res.ok : res.bad).push(s); console.log((cond ? '✓ ' : '✗ ') + '[rig] ' + s); };
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  await pg.addInitScript(() => { try { localStorage.setItem('runeGestures', JSON.stringify({ fist: 'thumbdown', open: 'ok' })); localStorage.removeItem('runeSkillSeq'); } catch (e) {} });
  await pg.goto(`${URL0}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 240000 });
  await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); setSeed(7); });
  const cnt = async (seq, want) => { let n = 0; const all = []; for (let i = 0; i < N; i++) { const c = await pg.evaluate(seq => { resetGame(); runSeq(seq); return casts(); }, seq); all.push(c.join('+') || '-'); if (c.includes(want)) n++; } return { n, all }; };
  const a = await cnt(['sword', 'ok'], '火球'); ok(`火訣→OK（新的張開）放出火球 ${a.n}/${N}`, a.n >= Math.ceil(N / 2), a.all);
  const c2 = await cnt(['sword', 'open'], '火球'); ok(`火訣→張開手掌（舊的）不放火球 ${N - c2.n}/${N}`, c2.n === 0, c2.all);
  const d = await cnt(['sword', 'thumbdown', 'ok'], '爆炎'); ok(`火訣→倒讚（新的握拳）→OK 放出爆炎 ${d.n}/${N}`, d.n >= Math.ceil(N / 2), d.all);
  const fistNow = async pose => pg.evaluate(p => { resetGame(); runSeq([p]); const S = document.getElementById('game').contentWindow.__sim; return S.state().fist.some(Boolean); }, pose);
  const fa = [], fb = []; for (let i = 0; i < N; i++) { fa.push(await fistNow('thumbdown')); fb.push(await fistNow('fist')); }
  ok(`拔劍用的握拳判定：比倒讚成立 ${fa.filter(Boolean).length}/${N}`, fa.filter(Boolean).length >= Math.ceil(N / 2), fa);
  ok(`拔劍用的握拳判定：比原本的握拳不成立 ${fb.filter(x => !x).length}/${N}`, fb.every(x => !x), fb);
  await b.close(); return res;
}
(async () => { const out = [];
  for (const k of (WHICH === 'both' ? ['desktop', 'phone'] : WHICH === 'rig' ? [] : [WHICH])) out.push(await run(k));
  if (process.env.RIG !== '0') out.push(await rig());
  for (const r of out) { console.log(`== ${r.kind}：通過 ${r.ok.length}，失敗 ${r.bad.length}`); r.bad.forEach(x => console.log('  ✗ ' + x)); }
  srv.close(); process.exit(out.some(r => r.bad.length) ? 1 : 0); })().catch(e => { console.error(e); srv.close(); process.exit(1); });
