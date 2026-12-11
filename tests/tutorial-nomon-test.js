// 開局教學不出怪＋對話框期間停掉鏡頭辨識（2026-12-11）
// 真的按模式按鈕（假鏡頭），新手教學照正式版那樣開（?sim 平常不開教學，這裡把 monSetup 包一層補開）。每 0.25 秒記一次：
//   預熱遮罩、教學框、劇情對話框、技能表開著沒有；鏡頭辨識次數（WK.det）；怪物數、波次、待出場數
// 用法：node tests/tutorial-nomon-test.js [遊戲資料夾] [port] [camBtn|vrBtn|arFlat|arVR|yjBtn|storyBtn]   環境變數 GPU=1：用顯示卡（vulkan）
const http = require('http'), fs = require('fs'), path = require('path'); const { chromium } = require('playwright');
const ROOT = process.argv[2] || path.join(__dirname, '..'), PORT = +(process.argv[3] || 8960), BTN = process.argv[4] || 'camBtn';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webmanifest': 'application/manifest+json' };
http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/') || f.endsWith(path.sep)) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = (process.env.GPU ? ['--use-angle=vulkan', '--enable-features=Vulkan', '--enable-gpu'] : ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
  .concat(['--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream']);
(async () => {
  const b = await chromium.launch({ args: ARGS });
  const ctx = await b.newContext({ viewport: { width: 360, height: 640 }, deviceScaleFactor: 1, permissions: ['camera'], hasTouch: true, isMobile: true, serviceWorkers: 'block',
    userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36' });
  const p = await ctx.newPage(), errs = []; p.on('pageerror', e => errs.push('PE ' + e.message));
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim`, { waitUntil: 'load' });
  await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await p.waitForTimeout(3000);
  const D = s => p.evaluate(s2 => __sim.dbg(s2), s);
  await D(`monSetup = (f => function (on) { f(on); if (on && !NEWBIE.on) newbieStart(); })(monSetup); 0`);   // 正式版（沒有 ?sim）進模式就開新手教學
  // 取樣
  await p.evaluate(() => { window.__S = []; const t0 = performance.now(); window.__t0 = t0; setInterval(() => { try { const d = window.__sim.dbg;
    __S.push({ t: Math.round(performance.now() - t0), mode: d('mode'), warm: !!d('WARM.on'), nb: !!d('NEWBIE.on'), nbBox: !d('newbieBox.hidden'), say: !d('ST_UI.say.hidden'), story: !!d('STORY.on'), sk: d('(STORY.steps[STORY.i] || {}).k || ""'),
      skills: !d("$('skills').hidden"), det: d('WK.det || 0'), wk: d('WK.st'), mon: d('MON.list.length'), warmMon: d('WARM.mons ? WARM.mons.length : 0'), wave: d('MON.wave'), q: d('MON.queue.length'), bt: +(+d('MON.breakT')).toFixed(1), detp: d('typeof DETP === "undefined" ? null : DETP.on') }); } catch (e) {} }, 250); });
  const t0 = Date.now(); if (/^ar(VR|Flat)$/.test(BTN)) { await p.click('#arBtn'); await p.waitForTimeout(300); } await p.click('#' + BTN);
  // 等遮罩出現再收掉
  await p.waitForFunction(() => __sim.dbg('mode') === 'phone', null, { timeout: 300000 });
  await p.waitForFunction(() => !__sim.dbg('WARM.on'), null, { timeout: 900000, polling: 200 });
  const warmMs = Date.now() - t0; const res = { BTN, warmMs };
  const now = () => p.evaluate(() => Math.round(performance.now() - window.__t0));
  if (BTN === 'storyBtn') {
    await p.waitForFunction(() => __sim.dbg('STORY.on'), null, { timeout: 120000 });
    res.預熱後新手教學開著 = await D('NEWBIE.on');
    // 對話期間（不點，停 4 秒）
    for (let n = 0; n < 60 && !(await D('!ST_UI.say.hidden')); n++) { await D('stClick(); 0'); await p.waitForTimeout(200); }   // 點到第一個對話框
    const a0 = await now(); await p.waitForTimeout(4000); res.對話段 = [a0, await now()];
    await D('ST_UI.skip.click(); 0'); await p.waitForTimeout(300);   // 「跳過這段」：對話框收起來（辨識要恢復）
    const c0 = await now(); await p.waitForTimeout(3000); res.跳過後段 = [c0, await now()];
    // 一路點到第一個任務（丟屬性球）
    for (let n = 0; n < 200; n++) { const k = await D('(STORY.steps[STORY.i] || {}).k'); if (k === 'task') break; await D('stClick(); 0'); await p.waitForTimeout(150); }
    res.任務 = await D('(STORY.steps[STORY.i] || {}).name');
    // 劇情第一個任務：玩家丟出第一顆球（以前這一下會被新手教學當成「教學完成」→ 開始出怪）
    const b0 = await now(); await D('lastThrow = { dir: [0, 0, -1], n: 1 }; 0'); await p.waitForTimeout(6000); res.丟球後段 = [b0, await now()];
    res.丟球後 = { 怪物: await D('MON.list.length'), 波: await D('MON.wave'), 待出場: await D('MON.queue.length'), 新手教學: await D('NEWBIE.on') };
  } else {
    // 教學期間（不丟球）等 10 秒
    const a0 = await now(); await p.waitForTimeout(10000); res.教學段 = [a0, await now()];
    // 技能表開 3 秒、關 3 秒
    const s0 = await now(); await D("openSkills('one'); 0"); await p.waitForTimeout(3000); const s1 = await now(); await D("$('skClose').click(); 0"); await p.waitForTimeout(3000); res.技能表段 = [s0, s1, await now()];
    // 丟出第一顆：教學完成，照原本節奏出怪
    const b0 = await now(); await D('lastThrow = { dir: [0, 0, -1], n: 1 }; 0'); await p.waitForTimeout(8000); res.丟球後段 = [b0, await now()];
  }
  const S = await p.evaluate(() => window.__S);
  const seg = (a, z, f = () => true) => { const L = S.filter(x => x.t >= a && x.t <= z && f(x)); if (L.length < 2) return null; const dt = (L[L.length - 1].t - L[0].t) / 1000; return { 秒: +dt.toFixed(1), 每秒辨識: +((L[L.length - 1].det - L[0].det) / dt).toFixed(1), 怪物最多: Math.max(...L.map(x => x.mon)), 待出場最多: Math.max(...L.map(x => x.q)), 波: L[L.length - 1].wave }; };
  // 預熱遮罩期間（mode=phone 之後）
  const W = S.filter(x => x.mode === 'phone' && x.warm); res.遮罩期間 = W.length > 1 ? { 秒: +((W[W.length - 1].t - W[0].t) / 1000).toFixed(1), 每秒辨識: +((W[W.length - 1].det - W[0].det) / ((W[W.length - 1].t - W[0].t) / 1000)).toFixed(1), 預演怪物最多: Math.max(...W.map(x => x.warmMon)), 遮罩外的怪物最多: Math.max(...W.map(x => x.mon - x.warmMon)) } : null;
  const NB = S.filter(x => x.mode === 'phone' && !x.warm && x.nb); res.教學中_遮罩後 = NB.length ? { 取樣: NB.length, 怪物最多: Math.max(...NB.map(x => x.mon)), 待出場最多: Math.max(...NB.map(x => x.q)), 波最多: Math.max(...NB.map(x => x.wave)) } : null;
  if (res.教學段) res.教學段 = seg(...res.教學段);
  if (res.對話段) res.對話段 = { ...seg(...res.對話段), 對話框開著: S.filter(x => x.t >= res.對話段[0] && x.t <= res.對話段[1]).every(x => x.say) };
  if (res.跳過後段) res.跳過後段 = { ...seg(...res.跳過後段), 步驟: S.filter(x => x.t >= res.跳過後段[0]).slice(-1)[0].sk };
  if (res.技能表段) { const [s0, s1, s2] = res.技能表段; res.技能表段 = { 開著: seg(s0 + 300, s1), 關掉後: seg(s1 + 600, s2) }; }
  if (res.丟球後段) res.丟球後段 = seg(...res.丟球後段);
  res.辨識執行緒 = S.length ? S[S.length - 1].wk : null;
  res.errors = errs.slice(0, 10);
  // 判定（2026-12-11 的規則）：遮罩、對話框、技能表開著時不辨識；關掉恢復；教學中一隻怪都不出；教學結束照常出怪（有怪物的模式）
  const F = [], chk = (c, m) => { if (!c) F.push(m); };
  if (res.遮罩期間) chk(res.遮罩期間.每秒辨識 === 0 && res.遮罩期間.遮罩外的怪物最多 === 0, '遮罩期間');
  if (res.教學中_遮罩後) chk(res.教學中_遮罩後.怪物最多 === 0 && res.教學中_遮罩後.待出場最多 === 0 && res.教學中_遮罩後.波最多 === 0, '教學中出怪');
  if (res.教學段) chk(res.教學段.怪物最多 === 0 && res.教學段.每秒辨識 > 0, '教學段');
  if (res.技能表段) chk(res.技能表段.開著.每秒辨識 === 0 && res.技能表段.關掉後.每秒辨識 > 0, '技能表');
  if (res.對話段) chk(res.對話段.對話框開著 && res.對話段.每秒辨識 === 0, '劇情對話框');
  if (res.跳過後段) chk(res.跳過後段.每秒辨識 > 0, '對話框關掉後恢復');
  if (BTN === 'storyBtn') chk(res.預熱後新手教學開著 === false && res.丟球後 && res.丟球後.怪物 === 0 && res.丟球後.波 === 0, '劇情丟球後出怪');
  else if (BTN !== 'camBtn') chk(res.丟球後段 && res.丟球後段.波 >= 1, '教學結束後沒照常出怪');
  res.PASS = !F.length && !errs.length; res.FAIL = F;
  console.log(JSON.stringify(res, null, 1));
  if (process.env.DUMP) fs.writeFileSync(process.env.DUMP, JSON.stringify(S));
  await b.close(); process.exit(0);
})();
