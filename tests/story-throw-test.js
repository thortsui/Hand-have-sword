// 劇情第一幕「丟屬性球」測試（V0.1.37）：每個任務先丟錯屬性（不能過、要有提示）、再往旁邊丟（沒中、要有提示）、最後丟對屬性往前丟（要過）
// 用法：node tests/story-throw-test.js [遊戲資料夾] [port]
const http = require('http'), fs = require('fs'), path = require('path'); const { chromium } = require('playwright');
const ROOT = process.argv[2] || path.join(__dirname, '..'), PORT = +(process.argv[3] || 8950);
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png' };
http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html'; fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--ignore-gpu-blocklist'] }); const p = await b.newPage({ viewport: { width: 360, height: 640 } }); const errs = [];
  p.on('pageerror', e => errs.push('PE ' + e.message));
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim`, { waitUntil: 'load' }); await p.waitForTimeout(5000);
  await p.evaluate(() => { __sim.vr(true); __sim.step(); document.getElementById('panel').hidden = true; }); await p.waitForTimeout(1500);
  await p.evaluate(() => { const R = __sim.dbg('renderer'); R.render = () => {}; R.compile = () => {}; }); await p.evaluate(() => __sim.story('start'));
  for (let k = 0; k < 60; k++) { const s = await p.evaluate(() => __sim.story()); if (s.on) break; await p.waitForTimeout(250); }
  const st = () => p.evaluate(() => __sim.dbg('(() => { const s = STORY.steps[STORY.i] || {}; return { i: STORY.i, k: s.k, fx: s.fx, el: s.el, third: !!s.third, done: !!STORY.done, tgt: !!STORY.tgt, hint: ST_UI.hint.hidden ? "" : ST_UI.hint.textContent, yaw: +VR.yaw.toFixed(2), yawTo: STORY.yawTo, t: STORY.t }; })()'));
  const shoot = (el, dx) => p.evaluate(([el, dx]) => { __sim.shoot(0, 0, dx, 1, el); for (let i = 0; i < 180; i++) __sim.step(1 / 60); }, [el, dx]);   // 測試模式：球要手動推進畫格才會飛（3 秒）
  const res = []; let tasks = 0;
  for (let n = 0; n < 400 && tasks < 5; n++) {
    const s = await st();
    if (s.k === 'task' && !s.third) {
      for (let w = 0; w < 60 && (await st()).t < 1.5; w++) await p.waitForTimeout(250);   // 等劇情開始計時、鏡頭轉向
      const s0 = await st();
      const r = { fx: s.fx, tgt: s0.tgt, yaw: s0.yaw, hint0: s0.hint };
      await shoot((s.el + 1) % 5, 0); await p.waitForTimeout(300); let q = await st(); r.wrongDone = q.done; r.wrongHint = q.hint;
      await p.evaluate(() => __sim.dbg('VR.yaw += 2.5; STORY.yawTo = null')); await p.waitForTimeout(600); /* 等鏡頭真的轉過去 */ await shoot(s.el, 0); await p.evaluate(() => __sim.dbg('VR.yaw -= 2.5')); await p.waitForTimeout(300); q = await st(); r.missDone = q.done; r.missHint = q.hint;   // 轉身背對目標丟：沒丟中
      await shoot(s.el, 0); await p.waitForTimeout(300); q = await st(); r.rightDone = q.done || q.i !== s.i;
      res.push(r); tasks++;
      for (let w = 0; w < 20 && (await st()).i === s.i; w++) await p.waitForTimeout(300);
      continue;
    }
    if (s.k === 'draw') { await p.evaluate(() => __sim.story({ fake: 'draw' })); await p.waitForTimeout(500); await p.evaluate(() => __sim.story({ fake: null })); }
    await p.mouse.click(180, 320); await p.waitForTimeout(120);
  }
  const ok = res.length === 5 && res.every(r => r.tgt && !r.wrongDone && /要用/.test(r.wrongHint) && !r.missDone && /差一點/.test(r.missHint) && r.rightDone);
  console.log(JSON.stringify(res, null, 1)); console.log('ERRS', JSON.stringify(errs.slice(0, 10))); console.log(ok && !errs.length ? 'PASS' : 'FAIL');
  await b.close(); process.exit(0);
})();
