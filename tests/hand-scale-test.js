// 手的大小／手指長短量測（V0.1.36，使用者：骨骼標不對——整隻手大小、手指太短）
// 用法：node tests/hand-scale-test.js [port] [遊戲網址參數，例如 hf=1]
// 3D 測試手（8 種手形：標準、長手指、短胖、寬掌、小手、大手、細長、短拇指）× 手勢（張開、比一、劍指、四）× 角度，
// 比「畫面上的長度 ÷ 真正的長度」（1＝剛好）：
//   手掌長（手腕→中指根）、手指長（中指根→中指尖、食指根→食指尖）、整隻手（手腕→中指尖）
//   分別量 MediaPipe 原始結果、遊戲鏡頭模式畫出來的骨骼；森林模式另外量「手指 ÷ 手掌」的比例（森林的手大小是照距離換算的，只比形狀）
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8793), gameQ = process.argv[3] || '';
const SHAPES = [['標準', {}], ['長手指', { finger: 1.25 }], ['短胖手', { finger: 0.8, palmW: 1.2, thick: 1.4 }], ['寬手掌', { palmW: 1.25 }], ['小手', { size: 0.75 }], ['大手', { size: 1.25 }], ['細長手', { finger: 1.2, palmW: 0.85, thick: 0.85 }], ['短拇指', { thumb: 0.8 }]];
const ANGLES = [{}, { rx: 25 }, { rx: -25 }, { ry: 35 }, { ry: -35 }, { rz: 30 }, { z: -0.12 }, { z: 0.1 }];   // 最後兩個＝手離鏡頭遠一點／近一點
const POSES = ['open', 'point', 'sword', 'four'];
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1000, height: 500 } });
  await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr${process.env.BG ? '&bg=' + process.env.BG : ''}${gameQ ? '&game=' + encodeURIComponent(gameQ) : ''}&t=` + Date.now(), { timeout: 120000 });
  await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  await pg.waitForTimeout(3000);
  const res = {};
  for (const mode of ['cam', 'vr']) {
    await pg.evaluate((mode) => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); if (mode === 'vr') { S.vr(true); S.dbg('MON.queue = []; MON.breakT = 1e9;'); } }, mode);   // cam＝純手機鏡頭模式（不開怪物／森林：那兩個會把手照距離重新縮放）
    res[mode] = await pg.evaluate(async ([SHAPES, ANGLES, POSES, mode]) => {
      const T = rig.THREE, S = document.getElementById('game').contentWindow.__sim, N = ['wrist', 'middle-finger-phalanx-proximal', 'middle-finger-tip', 'index-finger-phalanx-proximal', 'index-finger-tip'], IDX = [0, 9, 12, 5, 8];
      const gt = () => { rig.scene.updateMatrixWorld(true); return N.map(n => { const v = rig.bones[n].getWorldPosition(new T.Vector3()).project(rig.cam); return [(v.x + 1) / 2 * 640, (1 - v.y) / 2 * 480]; }); };
      const d = (P, a, b) => Math.hypot(P[a][0] - P[b][0], P[a][1] - P[b][1]), m4 = P => [d(P, 0, 1), d(P, 1, 2), d(P, 3, 4), d(P, 0, 2)];
      const out = [];
      for (const [sn, shape] of SHAPES) { setHandShape(shape); const row = { sn, mp: [], game: [], shp: [], hf: !!S.dbg('typeof HF !== "undefined" && !!HF.w') };
        for (const ao of ANGLES) for (const p of POSES) { resetGame(); let r;
          for (let i = 0; i < 12; i++) { applyPose(window.POSES[p], { y: -0.01, ...ao }); r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); }
          const lm = (r.landmarks || [])[0]; if (!lm) continue; const G = m4(gt()), M = m4(IDX.map(j => [lm[j].x * 640, lm[j].y * 480]));
          row.mp.push(M.map((v, k) => v / G[k]));
          const gp = S.dbg(`(() => { window.__mv = MON.vr + '/' + MON.on; const hi = lastHands.findIndex(x => x && x.visible), h0 = lastHands[hi]; if (!h0) return null; const h = MON.vr ? longHand(h0) : h0; return ${JSON.stringify(N)}.map(n => { const P = h.get(n); return P ? [P.x, P.y] : null; }); })()`);
          if (!gp || gp.some(x => !x)) continue; const Q = m4(gp);
          if (mode === 'cam') row.game.push(Q.map((v, k) => v * 480 / G[k]));   // 鏡頭模式：畫面單位 1＝畫面高 480 像素
          row.shp.push([(Q[1] / Q[0]) / (G[1] / G[0]), (M[1] / M[0]) / (G[1] / G[0])]);   // 手指 ÷ 手掌 的比例（遊戲、MediaPipe）÷ 真正的比例
        }
        out.push(row); }
      return out; }, [SHAPES, ANGLES, POSES, mode]);
  }
  const med = a => { const s = a.filter(x => isFinite(x)).sort((x, y) => x - y); return s.length ? s[s.length >> 1] : NaN; }, col = (A, k) => med(A.map(x => x[k])).toFixed(2);
  let md = `\n## 手的大小／手指長短（${new Date().toISOString().slice(0, 10)}，網址參數 ${gameQ || '無'}${process.env.BG ? '，背景 ' + process.env.BG : ''}，修正模型 ${res.cam[0].hf ? '開' : '關'}）\n\n畫面上的長度 ÷ 真正的長度（中間值，1＝剛好）\n\n手形 | MediaPipe 手掌 | MediaPipe 中指 | MediaPipe 整隻手 | 遊戲（鏡頭）手掌 | 遊戲 中指 | 遊戲 食指 | 遊戲 整隻手 | 森林 手指÷手掌 | 森林時 MediaPipe 手指÷手掌\n---|---|---|---|---|---|---|---|---|---\n`;
  const all = { mp: [], game: [], shp: [] };
  res.cam.forEach((r, i) => { const v = res.vr[i]; all.mp.push(...r.mp); all.game.push(...r.game); all.shp.push(...v.shp);
    md += `${r.sn} | ${col(r.mp, 0)} | ${col(r.mp, 1)} | ${col(r.mp, 3)} | ${col(r.game, 0)} | ${col(r.game, 1)} | ${col(r.game, 2)} | ${col(r.game, 3)} | ${col(v.shp, 0)} | ${col(v.shp, 1)}\n`; });
  md += `**全部** | ${col(all.mp, 0)} | ${col(all.mp, 1)} | ${col(all.mp, 3)} | ${col(all.game, 0)} | ${col(all.game, 1)} | ${col(all.game, 2)} | ${col(all.game, 3)} | ${col(all.shp, 0)} | ${col(all.shp, 1)}\n`;
  console.log(md); if (process.env.OUTMD) fs.appendFileSync(process.env.OUTMD, md);
  await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
