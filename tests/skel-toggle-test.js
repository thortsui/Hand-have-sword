// V0.3.17 設定「鏡頭模式：顯示手部骨骼」開關測試（使用者：「額外增加鏡頭模式可以在設定中選擇是否關閉手部骨骼」）
//   ① 設定分頁有開關（#setCamSkel）、預設開
//   ② 開場「鏡頭模式」（假鏡頭 --use-fake-device-for-media-stream）＋程式產生的 21 點手（MediaPipe 格式，換掉 detectPhone 的辨識那一步，
//      後面照手機同一條路：handsFromResult → 分槽 → 平滑 → 手勢 → updateDots）→ 開：骨骼有畫（程式狀態＋畫面黃色像素）
//   ③ 遊戲中打開設定關掉 → 馬上不畫（程式狀態＋像素），手勢辨識照常（手進出畫面 G.ps 跟著 open／none 變）
//   ④ 重新整理後保持關；再進鏡頭模式也不畫；只作用在鏡頭模式（MON.on＝森林／AR／劇情時 camSkelOn() 仍是 true）
//   ⑤ 再打開 → 馬上畫回來；console 錯誤 0
// 用法：node tests/skel-toggle-test.js [port]   截圖存 docs/experiments/v0317_skel_toggle/
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8977), SHOT = path.join(ROOT, 'docs/experiments/v0317_skel_toggle');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html');
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Content-Length': d.length, 'Cache-Control': 'no-cache' }); r.end(q.method === 'HEAD' ? undefined : d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const URL0 = `http://127.0.0.1:${PORT}/index.html?sim&qpick=0`;
const res = { ok: [], bad: [] }, ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };
// 程式產生的右手（手心朝鏡頭、手指朝上；公尺）：MediaPipe 21 點順序（同 qpick-shots.js / fx-anchor-test.js）
const TPL = [[0, 0, 0], [0.025, 0.02, -0.005], [0.045, 0.045, -0.01], [0.06, 0.07, -0.015], [0.07, 0.09, -0.02],
  [0.025, 0.09, 0], [0.03, 0.13, -0.005], [0.033, 0.155, -0.008], [0.035, 0.175, -0.01],
  [0.003, 0.095, 0], [0.003, 0.14, -0.005], [0.003, 0.168, -0.008], [0.003, 0.19, -0.01],
  [-0.017, 0.09, 0], [-0.02, 0.13, -0.005], [-0.022, 0.155, -0.008], [-0.024, 0.175, -0.01],
  [-0.035, 0.08, 0], [-0.042, 0.11, -0.005], [-0.046, 0.128, -0.008], [-0.05, 0.145, -0.01]];
const S = 0.3 / 0.19, ASP = 640 / 480;
const FAKE = { landmarks: [TPL.map(([x, y, z]) => ({ x: 0.5 + x * S / ASP, y: 0.62 - (y - 0.07) * S, z: z * S }))], worldLandmarks: [TPL.map(([x, y, z]) => ({ x, y: -y, z }))], handedness: [[{ categoryName: 'Right', score: 0.98 }]] };

const vis = (p, sel) => p.evaluate(s => { const e = document.querySelector(s); return !!e && !e.closest('[hidden]') && e.getBoundingClientRect().width > 0; }, sel);
const click = (p, sel) => p.evaluate(s => document.querySelector(s).click(), sel);
const D = (p, src) => p.evaluate(s => __sim.dbg(s), src);
async function boot(p) {
  await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 180000, polling: 500 });
  await p.waitForFunction(() => document.getElementById('title').classList.contains('btns'), null, { timeout: 60000 }).catch(() => {});
  await p.waitForTimeout(800);
}
async function enterCam(p) {
  await click(p, '#tCam');
  await p.waitForFunction(() => !document.getElementById('phoneCtl').hidden, null, { timeout: 300000, polling: 500 });
  // 預熱（WARM）可能晚一點才開始：要連續 3 秒都不在預熱、辨識沒停（DETP）才算準備好
  for (let calm = 0, t = 0; calm < 3 && t < 900; t++) { calm = (await D(p, '!WARM.on && !DETP.on')) ? calm + 1 : 0; await p.waitForTimeout(1000); }
  // 換掉「辨識」那一步：window.__fakeR 有值就當作 MediaPipe 這一格的結果（沒有手＝空結果），之後照手機同一條路
  await D(p, `detectPhone = function () { const r = window.__fakeR || { landmarks: [], worldLandmarks: [], handedness: [] }; if ([innerWidth, innerHeight, video.videoWidth, video.videoHeight, MON.on, MON.ar, vidKey()].join() !== fitKey) fitOrtho();
    const list = handsFromResult(r, (video.videoWidth / video.videoHeight) || 4 / 3, facing === 'user'); space.scale.setScalar(1 / (k || 1)); const out = assignSlots(list, performance.now() / 1000); promotePair(out); return out; }; 1`);
}
const rec = s => s.ps.some(x => x && x !== 'none');   // 有認出手勢（這隻假手通常是 open）
const st = p => D(p, `({ cam: mode === 'phone' && !MON.on, set: SETTINGS.camSkel, dots: dots.filter(d => d.visible).length, skel: skel.filter(l => l.visible).length, ps: G.slice(0, 2).map(g => g.ps), hands: (lastHands || []).filter(h => vis(h)).length, back: G.filter((g, i) => lastHands && lastHands[i] && vis(lastHands[i])).map(g => !!g.back), warm: WARM.on, detp: DETP.on })`);
// 畫面上骨骼顏色（0xffd27a、半透明疊在鏡頭畫面上）的像素數：截圖丟回頁面用 canvas 解
async function yellow(p, name) {
  const buf = await p.screenshot({ path: path.join(SHOT, name + '.png') });
  return p.evaluate(async b64 => { const im = new Image(); im.src = 'data:image/png;base64,' + b64; await im.decode(); const c = document.createElement('canvas'); c.width = im.width; c.height = im.height; const x = c.getContext('2d'); x.drawImage(im, 0, 0);
    const d = x.getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) { const r = d[i], g = d[i + 1], bl = d[i + 2]; if (r > 200 && g > 160 && g < 235 && bl > 70 && bl < 170 && r - bl > 70) n++; } return n; }, buf.toString('base64'));
}
async function setToggle(p, on) {   // 遊戲中打開技能表 → 設定分頁 → 點開關 → 關閉
  await click(p, '#skBtn2'); await p.waitForTimeout(400); await click(p, '#skTabs button[data-t="set"]'); await p.waitForTimeout(400);
  const before = await p.evaluate(() => document.getElementById('setCamSkel').checked);
  if (before !== on) await click(p, '#setCamSkel');
  await p.waitForTimeout(200); const after = await p.evaluate(() => document.getElementById('setCamSkel').checked);
  await click(p, '#skClose'); await p.waitForTimeout(300); return after;
}
(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  const ctx = await b.newContext({ viewport: { width: 960, height: 720 }, deviceScaleFactor: 1, permissions: ['camera'] });
  const p = await ctx.newPage(), errs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  await p.goto(URL0, { waitUntil: 'load' }); await boot(p);
  // ① 設定分頁
  await click(p, '#tSet'); await p.waitForTimeout(600);
  const s1 = await p.evaluate(() => { const e = document.getElementById('setCamSkel'); return e && { vis: !e.closest('[hidden]') && e.getBoundingClientRect().width > 0, checked: e.checked, txt: e.closest('label').querySelector('b').textContent, h3: e.closest('label').previousElementSibling && e.closest('#skSet') ? [...e.closest('#skSet').querySelectorAll('h3')].map(h => h.textContent) : null }; });
  ok('① 設定分頁有「鏡頭模式：顯示手部骨骼」開關', !!s1 && s1.vis && s1.txt === '鏡頭模式：顯示手部骨骼', s1);
  ok('① 預設開（勾選、SETTINGS.camSkel＝true）', !!s1 && s1.checked && (await D(p, 'SETTINGS.camSkel')) === true);
  await p.screenshot({ path: path.join(SHOT, 'settings.png') });
  await click(p, '#skClose'); await p.waitForTimeout(800);
  // ② 鏡頭模式＋假手 → 有畫骨骼
  await enterCam(p);
  await p.evaluate(f => { window.__fakeR = f; }, FAKE); await p.waitForTimeout(2500);
  const a = await st(p);
  ok('② 鏡頭模式：手被辨識（有手勢）', a.cam && a.hands >= 1 && rec(a), a);
  ok('② 開：骨骼線、關節點有畫', a.dots >= 1 && a.skel >= 1, a);
  ok('② 假手判成手心朝鏡頭（G.back＝false，V0.3.17 修正假手座標）', a.back.length >= 1 && a.back.every(v => !v), a.back);
  const yOn = await yellow(p, 'cam-skel-on');
  // ③ 遊戲中關掉
  const chk = await setToggle(p, false);
  const b0 = await st(p);
  ok('③ 關掉：設定存起來、馬上不畫', !chk && b0.set === false && b0.dots === 0 && b0.skel === 0 && (await p.evaluate(() => JSON.parse(localStorage.getItem('runeSettings')).camSkel)) === false, b0);
  await p.waitForTimeout(1500);
  const b1 = await st(p);
  ok('③ 關掉後手勢辨識照常（手還在、有手勢）', b1.hands >= 1 && rec(b1) && b1.dots === 0 && b1.skel === 0, b1);
  const yOff = await yellow(p, 'cam-skel-off');
  ok('③ 畫面黃色骨骼像素：開 ≫ 關', yOn > 40 && yOff * 4 < yOn, { yOn, yOff });
  await p.evaluate(() => { window.__fakeR = null; }); await p.waitForTimeout(1500); const b2 = await st(p);
  await p.evaluate(f => { window.__fakeR = f; }, FAKE); await p.waitForTimeout(2000); const b3 = await st(p);
  ok('③ 辨識還在跑：手離開 → none、回來 → 有手勢（都不畫骨骼）', !rec(b2) && rec(b3) && b3.dots === 0, { out: b2.ps, back: b3.ps });
  ok('④ 只作用在鏡頭模式：怪物模式（森林／AR／劇情）camSkelOn() 仍 true', (await D(p, `(() => { const o = MON.on; MON.on = true; const r = camSkelOn(); MON.on = o; return r; })()`)) === true && (await D(p, 'camSkelOn()')) === false);
  // ④ 重新整理後保持
  await p.reload({ waitUntil: 'load' }); await boot(p);
  await click(p, '#tSet'); await p.waitForTimeout(600);
  const r1 = await p.evaluate(() => document.getElementById('setCamSkel').checked);
  ok('④ 重新整理後保持關（開關沒勾、SETTINGS.camSkel＝false）', r1 === false && (await D(p, 'SETTINGS.camSkel')) === false);
  await click(p, '#skClose'); await p.waitForTimeout(800);
  await enterCam(p); await p.evaluate(f => { window.__fakeR = f; }, FAKE); await p.waitForTimeout(2500);
  const c = await st(p);
  ok('④ 重新整理後進鏡頭模式：辨識到手、不畫骨骼', c.hands >= 1 && rec(c) && c.dots === 0 && c.skel === 0, c);
  // ⑤ 再打開 → 馬上畫回來
  const chk2 = await setToggle(p, true); await p.waitForTimeout(1200);
  const d = await st(p);
  ok('⑤ 再打開：馬上畫回來', chk2 && d.set === true && d.dots >= 1 && d.skel >= 1, d);
  const yOn2 = await yellow(p, 'cam-skel-on-again');
  ok('⑤ 畫面黃色骨骼像素回來', yOn2 > 40, yOn2);
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await b.close(); srv.close();
  console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); if (res.bad.length) console.log(res.bad.join('\n'));
  process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
