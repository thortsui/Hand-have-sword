// 森林模式：手在鏡頭畫面各位置時，森林裡的手跑到螢幕哪裡（V0.1.22「判斷範圍上下左右放寬」）
// 用法：node tests/vr-reach-test.js <port> [遊戲網址參數，例如 vrfull=0]
// 遊戲畫面（iframe）設成直拿手機 390×844 和橫拿 844×390；3D 測試手在鏡頭畫面裡從左到右、從上到下移動，記錄：鏡頭畫面上手的位置（0～1）、遊戲裡手掌中心在螢幕上的位置（-1～1）
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8951), gq = process.argv[3] || '';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1500, height: 900 } });
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr${gq ? '&game=' + encodeURIComponent(gq) : ''}&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const out = {};
  for (const [nm, W, H] of [['直拿 390×844', 390, 844], ['橫拿 844×390', 844, 390]]) {
    await pg.evaluate(([W, H]) => { const f = document.getElementById('game'); f.width = W; f.height = H; }, [W, H]); await pg.waitForTimeout(500); await pg.evaluate(() => document.getElementById('game').contentWindow.__sim.dbg('fitOrtho()'));   // 畫面大小改了：重新排版（真的手機轉向時遊戲也會重排）
    out[nm] = await pg.evaluate(async () => {
      const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.vr(true); S.dbg('MON.queue = []; MON.breakT = 1e9;');
      S.dbg(`window.__scr = () => { const i = lastHands.findIndex(x => vis(x)); if (i < 0) return null; const h = longHand(lastHands[i]), w = h.get('wrist'), m = h.get('middle-finger-phalanx-proximal'); const p = w.clone().add(m).multiplyScalar(0.5); space.localToWorld(p); p.project(VR.cam); return [+p.x.toFixed(2), +p.y.toFixed(2)]; };`);
      const gw = document.getElementById('game').contentWindow, res = [];
      for (const [ax, vals] of [['x', [-0.16, -0.08, 0, 0.08, 0.16]], ['y', [-0.1, -0.01, 0.08]]]) for (const v of vals) {
        resetGame(); let r; const o = ax === 'x' ? { x: v, y: -0.01 } : { x: 0, y: v };
        for (let i = 0; i < 10; i++) { applyPose(POSES.open, o); r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); S.dbg('space.scale.setScalar(1 / (k || 1)); vrTick(1/30);'); }
        const lm = (r.landmarks || [])[0], cam = lm ? [+((lm[0].x + lm[9].x) / 2).toFixed(2), +((lm[0].y + lm[9].y) / 2).toFixed(2)] : null;
        res.push({ ax, v, cam, scr: gw.__scr() });
      }
      return { ortho: S.dbg('[ortho.left, ortho.right, ortho.top, ortho.bottom, VR_FULL, innerWidth, innerHeight, VR.cam.aspect].map(v => typeof v === "number" ? +v.toFixed(3) : v)'), res };
    });
  }
  console.log(JSON.stringify(out)); await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
