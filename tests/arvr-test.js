// V0.1.25：AR 模式先問要不要開 VR 視角；開了＝森林模式的 3D 世界但不畫森林（背景是鏡頭畫面）；第 1～3 波怪物數量；連機職業說明
// 用法：node tests/arvr-test.js <port> <截圖資料夾>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8977), SHOT = process.argv[3] || '/data/arvr';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  fs.mkdirSync(SHOT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 600 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/index.html?sim`, { timeout: 120000 }); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 });
  const out = {};
  // AR 按鈕 → 選單
  await pg.evaluate(() => document.getElementById('arBtn').click()); await pg.waitForTimeout(200);
  out.pickShown = await pg.evaluate(() => !document.getElementById('arPick').hidden); await pg.screenshot({ path: path.join(SHOT, 'arpick.png') });
  await pg.evaluate(() => document.getElementById('arCancel').click());
  out.pickHidden = await pg.evaluate(() => document.getElementById('arPick').hidden && !document.getElementById('panel').hidden);
  // 職業說明
  out.cls = await pg.evaluate(() => [...document.querySelectorAll('#coopCls button')].map(x => x.innerText.replace(/\n/g, '：')));
  // AR＋VR 視角（sim：直接開 VR，加 arPass）
  Object.assign(out, await pg.evaluate(async () => {
    const S = window.__sim; document.getElementById('panel').hidden = true; S.dbg('VR.arPass = true'); S.phoneLike(true); S.vr(true); S.vrView(0, 0, 0, -0.1);
    for (let i = 0; i < 40 && !S.dbg('!!VR.forest && !!MON1'); i++) await new Promise(r => setTimeout(r, 250));
    S.dbg('vrArPass(true)');
    const r = { arpassClass: document.body.classList.contains('arpass'), bg: S.dbg('VR.scene.background === null'), fog: S.dbg('VR.scene.fog === null'), shown: S.dbg('VR.forest.root.children.filter(o => o.visible).map(o => o.type).join(",")') };
    S.dbg(`MON.list.length = 0; MON.queue = []; MON.breakT = 1e9; MON.packing = true; [['slime',-2,-8],['knight',2,-9]].forEach(([t,x,z]) => { const m = monSpawn(t); m.w.x = VR.px + x; m.w.z = VR.pz + z; m.sp = 0; }); MON.packing = false;`);
    for (let i = 0; i < 6; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); }
    const y0 = S.dbg('VR.yaw'); S.dbg('VR.drag = { id: 7, x: 500, y: 300 }'); window.dispatchEvent(new PointerEvent('pointermove', { pointerId: 7, clientX: 400, clientY: 300 })); r.dragYaw = +(S.dbg('VR.yaw') - y0).toFixed(3); S.dbg('VR.drag = null');
    return r; }));
  await pg.evaluate(() => { document.body.style.background = 'repeating-linear-gradient(45deg,#68a,#68a 20px,#8ac 20px,#8ac 40px)'; }); await pg.waitForTimeout(200); await pg.screenshot({ path: path.join(SHOT, 'arvr.png') });
  // 關掉 arPass 回到森林
  out.back = await pg.evaluate(() => { const S = window.__sim; S.dbg('VR.arPass = false; vrArPass(false)'); return { bg: S.dbg('VR.scene.background !== null'), allVis: S.dbg('VR.forest.root.children.every(o => o.visible)') }; });
  // 前 3 波數量（森林）
  out.waves = await pg.evaluate(() => { const S = window.__sim; const res = []; S.dbg('MON.wave = 0'); for (let w = 1; w <= 6; w++) { S.dbg('MON.list.length = 0; monWaveStart(); MON.spawnT = 0;'); let n = 0; S.dbg('MON.breakT = 0'); for (const t of S.dbg('MON.queue.slice()')) { S.dbg(`MON.list.length = 0; monSpawn('${t}')`); n += S.dbg('MON.list.length'); } res.push(n); } S.dbg('MON.list.length = 0'); return res; });
  out.errors = errs; console.log(JSON.stringify(out, null, 1)); await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
