// 頭的大小 → 手離頭多遠：實驗（tests/head-scale.html：3D 人物臉＋3D 手，真的 MediaPipe 臉部／手部模型）
// 用法：node tests/head-scale-test.js [port] [exp|game]
//   exp （預設）：跑實驗，存 docs/experiments/head_scale/data_<vfov>.json（每一張的真值＋偵測量到的大小）＋幾張截圖；分析用 tests/head-scale-report.js
//   環境變數 VFOV＝鏡頭上下視角（度，預設 60）、CHARS＝人物（逗號分隔，預設 5 個）、QUICK=1 只跑少量
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8851), MODE = process.argv[3] || 'exp';
const OUT = path.join(root, 'docs/experiments/head_scale'); fs.mkdirSync(OUT, { recursive: true });
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.glb': 'model/gltf-binary', '.wasm': 'application/wasm', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
const VFOV = +(process.env.VFOV || 60), QUICK = process.env.QUICK === '1';
const CHARS = (process.env.CHARS || '01-hero_m,03-fiancee_m,04-baker_m,05-flower-girl_m,06-crafter_m').split(',');
// game：接進遊戲後的檢查（tests/hand-rig.html → 遊戲 ?sim 森林模式）：
//   1. 沒有臉 → 照舊方法（vrHE 沒有、vrExt 跟舊的一樣）  2. 有臉 → vrHE＝頭距離 − 手距離，手往鏡頭推 vrExt 變大
//   3. 畫質低 → 'once'、高 → 'cont'（自動適配）  4. console 沒有錯誤
async function gameTest() {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }), res = { ok: [], bad: [], rows: [] };
  const ok = (n, c, x) => { (c ? res.ok : res.bad).push(n + (x !== undefined ? ' ' + JSON.stringify(x) : '')); console.log((c ? '  ✓ ' : '  ✗ ') + n, x !== undefined ? JSON.stringify(x) : ''); };
  for (const q of ['low', 'high']) {
    const pg = await b.newPage({ viewport: { width: 1000, height: 500 } }), errs = []; pg.on('pageerror', e => errs.push(String(e))); pg.on('console', m => { if (m.type() === 'error' && !/^INFO:/.test(m.text())) errs.push(m.text()); });   // MediaPipe 的 INFO（XNNPACK）會用 error 印，不算
    pg.on('frameattached', f => {}); await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&game=${encodeURIComponent('q=' + q)}&t=` + Date.now(), { timeout: 120000 });
    await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 }); await pg.waitForTimeout(2000);
    const r = await pg.evaluate(async () => {
      const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.vr(true); S.dbg('MON.queue = []; MON.breakT = 1e9;');
      const one = async (z, eyes) => { resetGame(); S.headFeed(0); if (eyes) S.headFeed(eyes); let r; for (let i = 0; i < 10; i++) { applyPose(POSES.open, { y: -0.01, z }); r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); }
        return S.dbg(`(() => { const h = lastHands.find(x => vis(x)); return h ? { he: h.vrHE ?? null, old: h.vrExtOld ?? null, dist: h.vrDist } : null; })()`); };
      const out = { info: S.headInfo() };
      // 兩眼距離 0.1（畫面高度）＝頭離鏡頭 0.063/(2·tan31°·0.1)≈0.52 m
      out.noFace = [await one(0, 0), await one(0.1, 0)]; out.face = [await one(-0.1, 0.1), await one(0, 0.1), await one(0.1, 0.1)];
      out.dh = S.headFeed(0.1); out.info2 = S.headInfo(); S.headFeed(0); out.after = S.headInfo();
      return out; });
    res.rows.push({ q, r, errs });
    ok(`${q}：自動適配模式`, r.info.want[0] === (q === 'low' ? 'once' : 'cont'), r.info.want);
    ok(`${q}：沒有臉 → 舊方法（沒有 vrHE）`, r.noFace.every(x => x && x.he === null), r.noFace);
    ok(`${q}：有臉 → 有 vrHE`, r.face.every(x => x && typeof x.he === 'number'), r.face.map(x => x && x.he));
    ok(`${q}：手往鏡頭推 → 手離眼睛變遠`, r.face[0] && r.face[2] && r.face[2].he > r.face[1].he && r.face[1].he > r.face[0].he, r.face.map(x => x && +x.he.toFixed(3)));
    ok(`${q}：頭距離換算`, Math.abs(r.dh - 0.063 / (2 * Math.tan(31 * Math.PI / 180) * 0.1)) < 0.01, r.dh);
    ok(`${q}：清掉後不用`, r.after.dist === 0, r.after);
    ok(`${q}：console 沒有錯誤`, errs.length === 0, errs.slice(0, 3));
    await pg.close();
  }
  fs.writeFileSync(path.join(OUT, 'game_test.json'), JSON.stringify(res, null, 1));
  console.log(`通過 ${res.ok.length}、失敗 ${res.bad.length}`); await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
}
if (MODE === 'game') gameTest().catch(e => { console.error(e); process.exit(1); });
else (async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const pg = await b.newPage({ viewport: { width: 640, height: 480 } }); const errs = []; pg.on('pageerror', e => errs.push(String(e)));
  await pg.goto(`http://localhost:${port}/tests/head-scale.html?vfov=${VFOV}&t=${Date.now()}`, { timeout: 120000 });
  await pg.waitForFunction(() => window.ready, null, { timeout: 300000 });
  const dele = await pg.evaluate(() => window.delegates); console.log('delegates', JSON.stringify(dele));
  const DH = QUICK ? [0.45, 0.65] : [0.35, 0.45, 0.55, 0.65, 0.8], YAW = QUICK ? [0] : [0, 20], KS = QUICK ? [1] : [0.88, 1, 1.12], DHE = [0.12, 0.2, 0.28, 0.36, 0.44, 0.52];
  const rows = []; let n = 0, shots = 0; const t0 = Date.now();
  for (const ch of (QUICK ? CHARS.slice(0, 2) : CHARS)) for (const Dh of DH) for (const yaw of YAW) for (const ks of KS) for (const dhe of DHE) {
    const Dk = +(Dh - dhe).toFixed(3); if (Dk < 0.16) continue;
    const o = { ch, Dh, hx: -0.3, hy: 0.25, yaw, hs: 1, Dk, kx: 0.45, ky: -0.3, ks, kry: 0 };
    const r = await pg.evaluate(o => window.shot(o), o); rows.push({ o, ...r }); n++;
    if ((ks === 1 && yaw === 0 && (dhe === 0.2 || dhe === 0.44) && (Dh === 0.45 || Dh === 0.8)) || (QUICK && shots < 4)) { shots++; await pg.screenshot({ path: path.join(OUT, `shot_v${VFOV}_${ch}_${Dh}_${dhe}.png`) }); }
  }
  // 臉轉更多／只有臉（量臉部偵測本身）
  const tm = await pg.evaluate(() => window.timeIt(30));
  fs.writeFileSync(path.join(OUT, `data_v${VFOV}.json`), JSON.stringify({ vfov: VFOV, delegates: dele, timeMs: tm, errs, rows }));
  console.log(`shots ${n}  ${((Date.now() - t0) / 1000).toFixed(0)}s  time(ms) ${JSON.stringify(tm)}  errs ${errs.length}`);
  const fdOk = rows.filter(r => r.det && r.det.fd).length, flOk = rows.filter(r => r.det && r.det.fl).length, hOk = rows.filter(r => r.det && r.det.hand).length;
  console.log(`face(FD) ${fdOk}/${n}  face(FL) ${flOk}/${n}  hand ${hOk}/${n}`);
  await b.close(); srv.close(); process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });
