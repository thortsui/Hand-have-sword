// 手上法陣測試（V0.1.20）：放招之後，招式特效還在時法陣要留著、特效結束才淡掉；手一直比著最後一個手勢時也要留著；截圖看亮度、粗細
// 用法：node tests/seal-test.js <port> <截圖資料夾>
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8930), SHOT = process.argv[3] || __dirname;
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const out = {};
  for (const kind of ['nova', 'cloud', 'bolt', 'cannon', 'orb']) {
    const r = await pg.evaluate(async (kind) => {
      const S = document.getElementById('game').contentWindow.__sim;
      S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9;');
      const frame = async (pose) => { applyPose(POSES[pose], { x: 0.05, y: -0.01 }); S.mpFrame(await detectA(), 640 / 480, 1 / 30, true); };
      resetGame(); for (let i = 0; i < 10; i++) await frame('open');
      const sk = S.dbg(`(() => { const hi = lastHands.findIndex(x => vis(x)); const sk = SKILLS.find(q => q.kind === '${kind}' && !q.rep); if (hi < 0 || !sk) return null; castSkill(hi, C[hi], { ...sk }, lastHands); return { name: sk.name, last: sk.seq[sk.seq.length - 1], hi }; })()`);
      if (!sk) return { skip: true };
      const tl = []; let t = 0, shotAt = null;
      for (let i = 0; i < 150; i++) { await frame('open'); t += 1 / 30;   // 手張開（不是最後一個手勢，除非最後一個就是張開）
        const s = S.dbg(`({ n: palmSeals.length, fade: palmSeals.length ? +palmSeals[palmSeals.length - 1].fade.toFixed(2) : 0, alive: C.some(c => c.sealTag && tagAlive(c.sealTag)), st: C.map(c => c.st[0]).join('') })`);
        tl.push(s); if (i === 8) shotAt = true;
        if (s.n === 0 && !s.alive && i > 20) break; }
      const firstDeadFx = tl.findIndex(s => !s.alive), sealGone = tl.findIndex(s => s.n === 0);
      return { ...sk, frames: tl.length, fxEndF: firstDeadFx, sealGoneF: sealGone, keptWhileFx: tl.slice(0, Math.max(0, firstDeadFx)).every(s => s.n > 0 && s.fade >= 1), sample: tl.filter((_, j) => j % 10 === 0).map(s => `${s.n}/${s.fade}/${s.alive ? 1 : 0}/${s.st}`).join(' ') };
    }, kind);
    out[kind] = r; console.log(kind, JSON.stringify(r));
  }
  // 比著最後一個手勢不動 → 法陣要留著（用握拳結尾的招式；特效結束後手還握著拳）
  // 截圖：放一招後第 6 格
  await pg.evaluate(async () => { const S = document.getElementById('game').contentWindow.__sim; const frame = async () => { applyPose(POSES.open, { x: 0.05, y: -0.01 }); S.mpFrame(await detectA(), 640 / 480, 1 / 30, true); };
    resetGame(); for (let i = 0; i < 10; i++) await frame(); S.dbg(`(() => { const hi = lastHands.findIndex(x => vis(x)); const sk = SKILLS.find(q => q.kind === 'nova'); castSkill(hi, C[hi], { ...sk }, lastHands); })()`); for (let i = 0; i < 12; i++) await frame(); });
  await pg.screenshot({ path: path.join(SHOT, 'seal-v0120.png') });
  out.errors = errs.slice(0, 5); console.log('ERRORS', JSON.stringify(out.errors)); await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
