// V0.3.14「選畫質下載」畫面的示意圖：每個畫質截一張實際遊戲畫面（同一個商店街鏡頭、右手掌心拿著火球）
// 做法：?sim&q=<畫質>（不開鏡頭）→ 森林（VR）模式 → 劇情開場（商店街）→ 跳到第一個「任務」步驟（第一人稱、站在街上）
//   → 程式產生的右手（跟 tests/fx-anchor-test.js 同一套 21 點）餵 __sim.mpFrame → 手上放火球（低畫質＝V0.3.14 三片交叉卡片火球）
//   → 把畫面上的介面（字幕、提示、按鈕）藏起來 → 截 640×480 → 轉 WebP（sharp 有裝就用；沒有就存 JPEG）
// 輸出：assets/ui/quality/<low|mid|high|ultra>.webp（檔案大小：低 ≤ 40 KB、中 ≤ 60 KB、高／極高 ≤ 90 KB → 照畫質調品質、尺寸）
// 用法：node tests/qpick-shots.js [low,mid,high,ultra]   建議經過記憶體閘門 python docs/experiments/scratch_backup/local_run.py node tests/qpick-shots.js
const path = require('path'), http = require('http'), fs = require('fs');
const pwPath = (() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const { chromium } = require(pwPath);
const root = path.join(__dirname, '..'), OUT = path.join(root, 'assets/ui/quality'), RAW = path.join(root, 'docs/experiments/v0314_bench/qpick_raw');
const LVS = (process.argv[2] || 'low,mid,high,ultra').split(',');
// 每一級：輸出寬（4:3）、WebP 品質、上限 KB（超過就降品質重壓）
const SPEC = { low: { w: 480, q: 60, kb: 40 }, mid: { w: 520, q: 66, kb: 60 }, high: { w: 600, q: 72, kb: 90 }, ultra: { w: 600, q: 74, kb: 90 } };
fs.mkdirSync(OUT, { recursive: true }); fs.mkdirSync(RAW, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm', '.bin': 'application/octet-stream' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
// 程式產生的右手（手心朝鏡頭、手指朝上；公尺）：MediaPipe 21 點順序（同 fx-anchor-test.js）。V0.3.17：mpResult 改 +x、世界 +z（以前其實是手背朝鏡頭，HAND_MODEL_V0317.md 第一節）
const TPL = [[0, 0, 0], [0.025, 0.02, -0.005], [0.045, 0.045, -0.01], [0.06, 0.07, -0.015], [0.07, 0.09, -0.02],
  [0.025, 0.09, 0], [0.03, 0.13, -0.005], [0.033, 0.155, -0.008], [0.035, 0.175, -0.01],
  [0.003, 0.095, 0], [0.003, 0.14, -0.005], [0.003, 0.168, -0.008], [0.003, 0.19, -0.01],
  [-0.017, 0.09, 0], [-0.02, 0.13, -0.005], [-0.022, 0.155, -0.008], [-0.024, 0.175, -0.01],
  [-0.035, 0.08, 0], [-0.042, 0.11, -0.005], [-0.046, 0.128, -0.008], [-0.05, 0.145, -0.01]];
function mpResult(cx, cy) { const S = 0.6 * 0.3 / 0.19, asp = 640 / 480;   // 0.6：手比 fx-anchor-test 小一點（離鏡頭遠一點，看得到街）
  return { landmarks: [TPL.map(([x, y, z]) => ({ x: cx + x * S / asp, y: cy - (y - 0.07) * S, z: z * S }))], worldLandmarks: [TPL.map(([x, y, z]) => ({ x, y: -y, z }))], handedness: [[{ categoryName: 'Right', score: 0.98 }]] }; }
async function webp(png, spec) {
  let sharp = null; try { sharp = require('sharp'); } catch (e) { try { sharp = require(path.join(process.env.APPDATA || '', 'npm/node_modules/sharp')); } catch (e2) {} }
  if (!sharp) return null;
  for (let q = spec.q; q >= 30; q -= 6) { const b = await sharp(png).resize(spec.w, Math.round(spec.w * 3 / 4)).webp({ quality: q, effort: 6 }).toBuffer(); if (b.length <= spec.kb * 1024 || q - 6 < 30) return { buf: b, q }; }
}
srv.listen(0, async () => {
  const port = srv.address().port, b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const info = {};
  for (const lv of LVS) {
    const ctx = await b.newContext({ viewport: { width: 640, height: 480 }, serviceWorkers: 'block' });
    const pg = await ctx.newPage(), errs = []; pg.on('pageerror', e => errs.push(e.message.slice(0, 200))); pg.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
    await pg.goto(`http://127.0.0.1:${port}/index.html?sim&q=${lv}`, { waitUntil: 'load', timeout: 180000 });
    await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.fuse && !!FX3X.seal'), null, { timeout: 300000, polling: 500 });
    const S = src => pg.evaluate(s => window.__sim.dbg(s), src);
    await pg.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); __sim.vrView(0, 0, 0, -0.05); }); await pg.waitForTimeout(1500);
    await pg.evaluate(() => __sim.story('start'));
    for (let k = 0; k < 240; k++) { if (await S('!!(STORY.on && STORY.town && STORY.town.ready !== false)')) break; await pg.waitForTimeout(500); }
    // 跳到第一個「任務」步驟（第一人稱、站在街上）
    await S(`(() => { const i = STORY.steps.findIndex(s => s.k === 'task' && !s.third); stGo(i < 0 ? 0 : i); return i; })()`);
    await pg.waitForTimeout(3000);   // 街道模型（getGlb）、人物載完
    for (let k = 0; k < 60; k++) { if (await S(`(() => { let n = 0; STORY.town.root.traverse(o => { if (o.isMesh) n++; }); return n > 50; })()`)) break; await pg.waitForTimeout(500); }
    await pg.waitForTimeout(2500);
    // 手＋火球
    const frame = () => pg.evaluate(r => { __sim.mpFrame(r, 640 / 480, 1 / 30, true); __sim.dbg('space.scale.setScalar(1 / (k || 1)); vrTick(1 / 30); 0'); }, mpResult(0.42, 0.8));   // 前鏡頭鏡像：0.42＝畫面中間偏右；V0.3.17 手心朝鏡頭後火球在手的右邊（以前 0.3：手背朝鏡頭、火球在手的左邊）
    await S('tether = () => null; 0');   // 丟球前的範圍圈不要入鏡
    for (let n = 0; n < 14; n++) await frame();
    await S(`(() => { const i = lastHands.findIndex(h => h && h.visible); if (i < 0) return -1; const sp = palmSpot(i); C[i].st = 'ball'; C[i].el = 0; C[i].mix = false; C[i].el2 = null; C[i].age = 1; C[i].multi = 1; C[i].pos.copy(sp); C[i].tgt.copy(sp); return i; })()`);
    for (let n = 0; n < 24; n++) await frame();
    await pg.evaluate(() => { for (const e of document.body.children) if (e.id !== 'c' && e.tagName !== 'SCRIPT') e.style.visibility = 'hidden'; });
    await pg.waitForTimeout(400);
    const png = await pg.screenshot({ type: 'png', timeout: 240000 }); fs.writeFileSync(path.join(RAW, lv + '.png'), png);   // timeout：極高＋swiftshader 一張要 30 秒以上
    const st = await S(`({ QUAL, FXQ_ON, card: !!globalThis.__fxqCard, step: STORY.i, calls: renderer.info.render.calls })`);
    const w = await webp(png, SPEC[lv]);
    if (w) { fs.writeFileSync(path.join(OUT, lv + '.webp'), w.buf); info[lv] = { ...st, kb: +(w.buf.length / 1024).toFixed(1), webpQ: w.q, errs: errs.slice(0, 5) }; }
    else { const j = await pg.screenshot({ type: 'jpeg', quality: SPEC[lv].q }); fs.writeFileSync(path.join(OUT, lv + '.jpg'), j); info[lv] = { ...st, kb: +(j.length / 1024).toFixed(1), jpeg: true, errs: errs.slice(0, 5) }; }
    console.log(lv, JSON.stringify(info[lv]));
    await ctx.close();
  }
  fs.writeFileSync(path.join(RAW, 'info.json'), JSON.stringify(info, null, 1));
  await b.close(); srv.close();
});
