// 2026-12-11 截圖：① 比讚圖示（魔法書右頁示範、技能表示範、五種起手式那一頁的畫法；新舊並排） ② 魔法書翻頁判定框（舊框紅、新框青）
// 用法：node tests/shot-1211.js [遊戲資料夾] [port] [截圖資料夾]
const http = require('http'), fs = require('fs'), path = require('path'); const { chromium } = require('playwright');
const ROOT = process.argv[2] || path.join(__dirname, '..'), PORT = +(process.argv[3] || 8963), OUT = process.argv[4] || '.';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png' };
http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html'; fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] }); const p = await b.newPage({ viewport: { width: 900, height: 640 } }); const errs = [];
  p.on('pageerror', e => errs.push('PE ' + e.message));
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim`, { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await p.waitForTimeout(3000);
  // ① 圖示：用遊戲自己的 drawHand 畫在一張畫布上（上排：比讚新畫法 右手／左手、讚→張開過渡一半、倒讚（沒改）；下排：魔法書右頁「風訣」示範）
  const png = await p.evaluate(() => __sim.dbg(`(() => {
    const cv = document.createElement('canvas'); cv.width = 1200; cv.height = 520; const x = cv.getContext('2d'); x.fillStyle = '#20150a'; x.fillRect(0, 0, 1200, 520);
    x.font = 'bold 22px sans-serif'; x.fillStyle = '#f7e3b0'; x.textAlign = 'center';
    const old = { ...HP.thumb, tu: 0 }, items = [['舊：讚', old, 1], ['新：讚（右手）', HP.thumb, 1], ['新：讚（左手）', HP.thumb, -1], ['讚→張開 一半', lerpP(HP.thumb, HP.open, 0.5), 1], ['火訣（對照）', HP.sword, 1]];
    items.forEach(([t, P, mx], i) => { const cx = 120 + i * 240; drawHand(x, { P, x: cx, y: 260, s: 1.6, mx, rot: 0 }); x.fillStyle = '#f7e3b0'; x.fillText(t, cx, 480); });
    return cv.toDataURL('image/png'); })()`));
  fs.writeFileSync(path.join(OUT, 'icon-thumb.png'), Buffer.from(png.split(',')[1], 'base64'));
  // 魔法書（森林）：劇情第一幕「風訣」那一頁
  await p.evaluate(() => { __sim.vr(true); __sim.step(); document.getElementById('panel').hidden = true; document.getElementById('toast').style.display = 'none';
    __sim.dbg(`MON.breakT = 1e9; MON.queue.length = 0; monClear(); stBook('風訣', ['風訣：比讚', '', '比出手勢停一下，再張開手＝風球。'], [{ seq: ['thumb', 'open'], el: 3, name: '風球' }]); VR.pitch = -Math.atan2(VR_EYE - BOOK_VR.h, BOOK_VR.fwd); VR.yaw = 0;`); });
  for (let i = 0; i < 6; i++) await p.evaluate(() => { __sim.dbg('BOOK.t = 0.3; bookRedraw(); vrTick(1/60)'); __sim.step(1 / 60); });
  await p.waitForTimeout(300); await p.screenshot({ path: path.join(OUT, 'book-thumb.png') });
  // ② 判定框：舊（紅）、新（青）畫在書上
  await p.evaluate(() => __sim.dbg(`(() => { const mk = (b, col) => { const L = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(2 * b.x, 2 * b.y, b.z1 - b.z0)), new THREE.LineBasicMaterial({ color: col, depthTest: false })); L.renderOrder = 99; L.position.z = (b.z0 + b.z1) / 2; BOOK.body.add(L); };
    mk({ x: 0.62, y: 0.45, z0: -0.35, z1: 0.55 }, 0xff3030); mk(BOOK_BOX, 0x40ffd0); VR.pitch = -Math.atan2(VR_EYE - BOOK_VR.h, BOOK_VR.fwd) + 0.12; })()`));
  for (let i = 0; i < 4; i++) await p.evaluate(() => { __sim.dbg('vrTick(1/60)'); __sim.step(1 / 60); });
  await p.waitForTimeout(300); await p.screenshot({ path: path.join(OUT, 'book-box.png') });
  // 技能表：風系起手（比讚）的示範
  await p.evaluate(() => { __sim.vr(false); __sim.dbg("openSkills('one')"); });
  await p.waitForTimeout(500);
  const clicked = await p.evaluate(() => { const bt = [...document.querySelectorAll('#skills button')].find(x => /風/.test(x.textContent) && /球/.test(x.textContent)); if (bt) { bt.click(); return bt.textContent; } return null; });
  await p.waitForTimeout(400); await p.evaluate(() => __sim.dbg('demo.t = 0.2'));
  await p.waitForTimeout(150); await p.screenshot({ path: path.join(OUT, 'skills-thumb.png') });
  console.log(JSON.stringify({ clicked, box: await p.evaluate(() => __sim.dbg('BOOK_BOX')), errs }, null, 1));
  await b.close(); process.exit(0);
})();
