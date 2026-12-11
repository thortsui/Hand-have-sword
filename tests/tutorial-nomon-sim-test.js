// 回歸測試：開局教學不出怪（使用者第三次提：V0.1.11、V0.1.25、2026-12-11）。測試模式（?sim）就能跑，不用鏡頭
// 用法：node tests/tutorial-nomon-sim-test.js [遊戲資料夾] [port]
// 檢查：
//   A 新手教學開著時，就算波次倒數被別的地方改成 0、待出場排了怪（以前預熱收尾、連機房主進森林都會這樣），5 秒內也一隻都不能出
//   B 劇情模式還沒到森林防守（任務、對話）時，同上
//   C 預熱途中劇情把新手教學關掉 → 預熱收尾不能把它還原成開著（以前會，劇情第一次丟球就開始出怪）
//   D 教學結束（丟出第一顆／按略過）後照原本節奏出怪（2 秒後第 1 波）
const http = require('http'), fs = require('fs'), path = require('path'); const { chromium } = require('playwright');
const ROOT = process.argv[2] || path.join(__dirname, '..'), PORT = +(process.argv[3] || 8965);
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png' };
http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith('/')) f += 'index.html'; fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] }); const p = await b.newPage({ viewport: { width: 360, height: 640 } }); const errs = [];
  p.on('pageerror', e => errs.push('PE ' + e.message));
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim`, { waitUntil: 'load' }); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 }); await p.waitForTimeout(4000);
  const r = await p.evaluate(async () => { const S = __sim, D = S.dbg, res = {}; document.getElementById('panel').hidden = true;
    S.phoneLike(true); S.vr(true); S.step();
    const tick = sec => { let mx = 0; for (let i = 0; i < sec * 20; i++) { S.monTick(0.05); mx = Math.max(mx, D('MON.list.length')); } return mx; };
    // A
    D('monClear(); MON.wave = 0; newbieStart(); MON.breakT = 0; MON.queue = ["slime", "bat"]; MON.spawnT = 0;'); res.A_新手教學中_怪物最多 = tick(5); res.A_波 = D('MON.wave');
    // D（接著 A）：丟出第一顆
    D('MON.queue = []; lastThrow = { dir: [0, 0, -1], n: 1 };'); S.monTick(0.05); res.D_教學結束 = !D('NEWBIE.on'); res.D_丟球後3秒波 = (tick(3), D('MON.wave')); res.D_丟球後5秒怪物或待出場 = (tick(2), D('MON.list.length + MON.queue.length'));
    // B：劇情（還沒到 battle）
    D('monClear(); NEWBIE.on = false; MON.wave = 0;'); D('storyStart()'); for (let n = 0; n < 60 && !D('STORY.on'); n++) await new Promise(r => setTimeout(r, 250));
    res.B_劇情開始 = D('STORY.on'); D('MON.breakT = 0; MON.queue = ["slime"]; MON.spawnT = 0;'); res.B_劇情任務中_怪物最多 = tick(5); res.B_步驟 = D('(STORY.steps[STORY.i] || {}).k');
    D('storyStop(); MON.breakT = 1e9; MON.queue = []; monClear();');
    // C：預熱途中把新手教學關掉（劇情開始時 storyStart 做的事），預熱收尾後還要是關的
    D('newbieStart(); fxWarmStart(true); NEWBIE.on = false; newbieBox.hidden = true;'); S.warm(); for (let k = 0; k < 40 && D('WARM.on'); k++) S.warm();
    res.C_預熱收尾後新手教學 = D('NEWBIE.on'); res.C_預熱已結束 = !D('WARM.on');
    return res; });
  const ok = r.A_新手教學中_怪物最多 === 0 && r.A_波 === 0 && r.D_教學結束 && r.D_丟球後3秒波 >= 1 && r.D_丟球後5秒怪物或待出場 > 0 && r.B_劇情開始 && r.B_劇情任務中_怪物最多 === 0 && r.C_預熱已結束 && r.C_預熱收尾後新手教學 === false;
  console.log(JSON.stringify({ ...r, errs: errs.slice(0, 5) }, null, 1)); console.log(ok && !errs.length ? 'PASS' : 'FAIL');
  await b.close(); process.exit(0);
})();
