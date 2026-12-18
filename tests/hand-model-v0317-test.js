// V0.3.17 新手部模型接進遊戲的檢查（docs/experiments/HAND_MODEL_V0317.md「整合」一節）
//   每個建模畫質（低／中／高／極高）：?sim&q=<lv> → VR（森林）→ 劇情開場商店街第一人稱 → 程式產生的 21 點手（MediaPipe 格式，__sim.mpFrame）
//   ① 載入的是哪個 glb（低中＝hand_anime、高極高＝hand_real；網路請求、材質名稱）、沒有去抓 generic-hand
//   ② 三角形數（新模型不降面：動漫 2,294、寫實 5,900）、材質顏色白色、有貼圖、不是平面著色、VRH_LONG＝1
//   ③ 左右手：右手（標籤 Right）、左手（標籤 Left、鏡像）同時出現 → 兩隻都畫、左手 root.scale.x < 0
//   ④ 手心朝鏡頭（G.back＝false）→ 畫出來的手心背對玩家（看到手背）；手背朝鏡頭（舊的假手座標）→ 看到手心
//   ⑤ 握拳（指尖深度估進掌心）→ vrhClamp 有推（H.clN > 0）、推完全部在手掌外（再跑一次＝0）；手勢判定用的原始點沒變
//   ⑥ console 錯誤 0、HTTP 失敗 0
//   截圖（第一人稱商店街；手心朝鏡頭、手背朝鏡頭、握拳、劍指）存 docs/experiments/v0317_hand_ingame/<lv>-<pose>.png（SHOTS 指定畫質）
// 用法：node tests/hand-model-v0317-test.js [port] [low,mid,high,ultra] [截圖的畫質，預設 low,high,ultra]
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8979), SHOT = path.join(ROOT, 'docs/experiments/v0317_hand_ingame');
const LVS = (process.argv[3] || 'low,mid,high,ultra').split(','), SHOTS = (process.argv[4] || 'low,high,ultra').split(',');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html');
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Content-Length': d.length, 'Cache-Control': 'no-cache' }); r.end(q.method === 'HEAD' ? undefined : d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const res = { ok: [], bad: [] }, ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };

// 手（公尺，x＝拇指那側、y＝手指方向、z 負＝往鏡頭）：MediaPipe 21 點順序。OPEN＝tests/qpick-shots.js 的 TPL
const OPEN = [[0, 0, 0], [0.025, 0.02, -0.005], [0.045, 0.045, -0.01], [0.06, 0.07, -0.015], [0.07, 0.09, -0.02],
  [0.025, 0.09, 0], [0.03, 0.13, -0.005], [0.033, 0.155, -0.008], [0.035, 0.175, -0.01],
  [0.003, 0.095, 0], [0.003, 0.14, -0.005], [0.003, 0.168, -0.008], [0.003, 0.19, -0.01],
  [-0.017, 0.09, 0], [-0.02, 0.13, -0.005], [-0.022, 0.155, -0.008], [-0.024, 0.175, -0.01],
  [-0.035, 0.08, 0], [-0.042, 0.11, -0.005], [-0.046, 0.128, -0.008], [-0.05, 0.145, -0.01]];
// 握拳：四指 PIP 往鏡頭、指尖彎回掌心；指尖深度故意估得太淺（-0.01 左右，像 MediaPipe 把指尖估進掌心肉裡）→ 要被 vrhClamp 推出來
const curl = (x, y0, d) => [[x, y0, 0], [x * 1.05, y0 + 0.024, -0.026], [x * 1.08, y0 + 0.008, -0.044], [x * 1.1, y0 - 0.008, -0.012 + d]];
const FIST = [[0, 0, 0], [0.025, 0.02, -0.008], [0.04, 0.045, -0.022], [0.03, 0.065, -0.042], [0.012, 0.072, -0.05],
  ...curl(0.025, 0.09, 0), ...curl(0.003, 0.095, -0.001), ...curl(-0.017, 0.09, 0), ...curl(-0.035, 0.08, 0.002)];
// 劍指：食指、中指伸直併攏，無名指、小指握起，拇指壓在無名指上
const SWORD = [[0, 0, 0], [0.025, 0.02, -0.008], [0.035, 0.045, -0.025], [0.012, 0.07, -0.045], [-0.008, 0.078, -0.05],
  [0.02, 0.09, 0], [0.018, 0.13, -0.004], [0.017, 0.155, -0.006], [0.016, 0.175, -0.008],
  [0.002, 0.095, 0], [0.002, 0.14, -0.004], [0.002, 0.168, -0.006], [0.002, 0.19, -0.008],
  ...curl(-0.017, 0.09, -0.02), ...curl(-0.035, 0.08, -0.016)];
const ASP = 640 / 480;
// one：{ P, cx, cy, sc, mir（左手）, back（手背朝鏡頭＝舊的假手座標）}
function mp(hands) {
  const r = { landmarks: [], worldLandmarks: [], handedness: [] };
  for (const h of hands) { const S = (h.sc || 1) * 0.3 / 0.19, sg = h.back ? -1 : 1, P = h.P.map(([x, y, z]) => [h.mir ? -x : x, y, z]);
    r.landmarks.push(P.map(([x, y, z]) => ({ x: h.cx + sg * x * S / ASP, y: h.cy - (y - 0.07) * S, z: z * S })));   // 手心朝鏡頭＝拇指在原始畫面右邊（HAND_MODEL_V0317.md 第一節）
    r.worldLandmarks.push(P.map(([x, y, z]) => ({ x, y: -y, z: sg * z })));
    r.handedness.push([{ categoryName: h.mir ? 'Left' : 'Right', score: 0.98 }]); }
  return r;
}
const D = (p, src) => p.evaluate(s => window.__sim.dbg(s), src);
// 頁面裡：第 i 隻畫出來的手，手心法線（模型 N＝L×V，左手鏡像要乘 -1）跟「手腕 → 鏡頭」的點積（< 0＝玩家看到手背）
const PALM_DOT = `(i => { const H = VRH.pool[i]; if (!H || !H.ok || !H.root.visible) return null; H.root.updateMatrixWorld(true);
  const wp = n => H.bones[n].getWorldPosition(new THREE.Vector3()), w = wp('wrist'), I = wp('index-finger-phalanx-proximal'), P = wp('pinky-finger-phalanx-proximal'), M = wp('middle-finger-phalanx-proximal');
  const Y = M.clone().sub(w).normalize(), X = I.clone().sub(P); X.addScaledVector(Y, -X.dot(Y)).normalize(); const N = new THREE.Vector3().crossVectors(X, Y).multiplyScalar(Math.sign(H.root.scale.x));
  return +N.dot(VR.cam.getWorldPosition(new THREE.Vector3()).sub(w).normalize()).toFixed(3); })`;

(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  for (const lv of LVS) {
    const real = lv === 'high' || lv === 'ultra', want = real ? { file: 'hand_real.glb', mat: 'hand_real_skin', tri: 5900 } : { file: 'hand_anime.glb', mat: 'hand_anime_skin', tri: 2294 };
    const ctx = await b.newContext({ viewport: { width: 640, height: 480 }, deviceScaleFactor: 1, serviceWorkers: 'block' });
    const p = await ctx.newPage(), errs = [], httpBad = [], handReq = [];
    p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0, 200))); p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
    p.on('response', r => { if (r.status() >= 400) httpBad.push(r.status() + ' ' + r.url().slice(0, 160)); }); p.on('requestfailed', r => httpBad.push('failed ' + r.url().slice(0, 160)));
    p.on('request', r => { const u = r.url(); if (/assets\/models\/hand\/|generic-hand/.test(u)) handReq.push(u.replace(/^https?:\/\/[^/]+\//, '')); });
    await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=${lv}`, { waitUntil: 'load', timeout: 180000 });
    await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 300000, polling: 500 });
    await p.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); __sim.vrView(0, 0, 0, -0.05); });
    await p.waitForFunction(() => window.__sim.dbg('VRH.st >= 2 && (VRH.st === 3 || (VRH.pool[0] && VRH.pool[0].ok && VRH.pool[1] && VRH.pool[1].ok))'), null, { timeout: 120000, polling: 500 }).catch(() => {});
    // 劇情開場商店街第一人稱（跟 tests/qpick-shots.js 一樣）
    await p.evaluate(() => __sim.story('start'));
    for (let k = 0; k < 240; k++) { if (await D(p, '!!(STORY.on && STORY.town && STORY.town.ready !== false)')) break; await p.waitForTimeout(500); }
    await D(p, `(() => { const i = STORY.steps.findIndex(s => s.k === 'task' && !s.third); stGo(i < 0 ? 0 : i); return i; })()`);
    await p.waitForTimeout(3000);
    for (let k = 0; k < 60; k++) { if (await D(p, `(() => { let n = 0; STORY.town.root.traverse(o => { if (o.isMesh) n++; }); return n > 50; })()`)) break; await p.waitForTimeout(500); }
    await p.waitForTimeout(1500);
    await D(p, 'tether = () => null; 0');
    const feed = async (hands, n = 16) => { for (let k = 0; k < n; k++) await p.evaluate(r => { __sim.mpFrame(r, 640 / 480, 1 / 30, true); __sim.dbg('space.scale.setScalar(1 / (k || 1)); vrTick(1 / 30); 0'); }, mp(hands)); };
    const slots = () => D(p, `lastHands.map((h, i) => h && vis(h) ? { i, back: !!G[i].back, ps: G[i].ps, fist: !!G[i].fist, right: VRH.pool[i] && VRH.pool[i].ok ? Math.sign(VRH.pool[i].root.scale.x) : 0, vis: !!(VRH.pool[i] && VRH.pool[i].ok && VRH.pool[i].root.visible), dot: (${PALM_DOT})(i) } : null).filter(Boolean)`);

    // ①② 模型、材質、三角形
    const m = await D(p, `(() => { const out = { neo: VRH.neo, st: VRH.st, long: [VRH_LONG, VRH_LONG_T], hands: [] }; for (const H of VRH.pool.slice(0, 2)) { if (!H || !H.ok) { out.hands.push(null); continue; } let mesh = null; H.root.traverse(o => { if (o.isSkinnedMesh) mesh = o; });
      const g = mesh.geometry, c = H.mat.color; out.hands.push({ mat: H.mat.name, tri: (g.index ? g.index.count : g.attributes.position.count) / 3, same: mesh.material === H.mat, col: [c.r, c.g, c.b].map(v => +v.toFixed(3)), map: !!H.mat.map, flat: !!H.mat.flatShading, vc: !!H.mat.vertexColors, cl: !!H.cl, lp: g === VRH.lp }); }
      out.shared = VRH.pool[0] && VRH.pool[1] && VRH.pool[0].mat !== VRH.pool[1].mat; return out; })()`);
    ok(`[${lv}] ① 載入新模型 ${want.file}（VRH.neo、材質 ${want.mat}）`, m.neo === true && m.st === 2 && m.hands.every(h => h && h.mat === want.mat), { neo: m.neo, st: m.st, mats: m.hands.map(h => h && h.mat) });
    ok(`[${lv}] ① 網路只抓 ${want.file}、沒有抓 generic-hand`, handReq.some(u => u.includes(want.file)) && !handReq.some(u => /generic-hand|hand_(real|anime)\.glb/.test(u) && !u.includes(want.file)), handReq);
    ok(`[${lv}] ② 三角形 ${want.tri}（沒降面）`, m.hands.every(h => h && h.tri === want.tri && !h.lp), m.hands.map(h => h && h.tri));
    ok(`[${lv}] ② 材質白色、有貼圖、不是平面著色、每隻手各一份材質`, m.hands.every(h => h && h.same && h.col.every(v => v === 1) && h.map && !h.flat && !h.vc) && m.shared, m.hands);
    ok(`[${lv}] ② VRH_LONG＝1、VRH_LONG_T＝1；推出手掌資料有建好`, m.long[0] === 1 && m.long[1] === 1 && m.hands.every(h => h && h.cl), m.long);

    // ③④ 左右手、手心朝鏡頭 → 看到手背
    await feed([{ P: OPEN, cx: 0.66, cy: 0.72 }, { P: OPEN, cx: 0.3, cy: 0.72, mir: true }], 20);
    const two = await slots();
    const R = two.find(s => s.right > 0), L = two.find(s => s.right < 0);
    ok(`[${lv}] ③ 左右手同時：兩隻都畫、右手 scale.x > 0、左手 < 0`, two.length === 2 && !!R && !!L && two.every(s => s.vis), two);
    ok(`[${lv}] ④ 手心朝鏡頭：判成手心朝鏡頭（G.back＝false）、兩隻手都看到手背（點積 < 0）`, two.length === 2 && two.every(s => !s.back && s.dot < -0.3), two.map(s => ({ back: s.back, dot: s.dot })));
    await feed([], 8);
    await feed([{ P: OPEN, cx: 0.55, cy: 0.72, back: true }], 20);
    const bk = await slots();
    ok(`[${lv}] ④ 手背朝鏡頭：G.back＝true、看到手心（點積 > 0）`, bk.length === 1 && bk[0].back && bk[0].dot > 0.3 && bk[0].right > 0, bk);
    await feed([], 8);

    // ⑤ 握拳：推出手掌；手勢判定的原始點不變
    await feed([{ P: FIST, cx: 0.55, cy: 0.72 }], 20);
    const cl = await D(p, `(() => { const i = lastHands.findIndex(h => h && vis(h)); if (i < 0) return null; const H = VRH.pool[i], tip = 'middle-finger-tip', h = lastHands[i];
      const before = h.get(tip).clone(); const n1 = H.clN; updateVrHands(lastHands); const n2 = H.clN, again = vrhClamp(H.cl, H.loc), after = h.get(tip);
      longHand(h, i); return { i, n1, n2, again, lim: VRL.n, same: before.distanceTo(after) === 0, fist: !!G[i].fist, ps: G[i].ps, back: !!G[i].back, dot: (${PALM_DOT})(i) }; })()`);
    ok(`[${lv}] ⑤ 握拳：指尖有推出手掌（clN > 0；2026-12-18 起關節範圍先把彎過頭的指尖夾回 90° 也算，VRL.n > 0）、推完再檢查＝0`, !!cl && (cl.n2 > 0 || cl.lim > 0) && cl.again === 0, cl);
    ok(`[${lv}] ⑤ 推出手掌不影響手勢判定用的點（lastHands 不變）`, !!cl && cl.same, cl);
    await feed([], 8);

    // 截圖：手心朝鏡頭、手背朝鏡頭、握拳、劍指（一隻右手，畫面中間偏右）
    if (SHOTS.includes(lv)) {
      await p.evaluate(() => { for (const e of document.body.children) if (e.id !== 'c' && e.tagName !== 'SCRIPT') e.style.visibility = 'hidden'; });
      const info = {};
      for (const [pose, h] of [['palm', { P: OPEN }], ['back', { P: OPEN, back: true }], ['fist', { P: FIST }], ['sword', { P: SWORD }]]) {
        await feed([{ ...h, cx: 0.58, cy: 0.66, sc: 1.25 }], 24); await p.waitForTimeout(300);
        await p.screenshot({ path: path.join(SHOT, `${lv}-${pose}.png`), timeout: 240000 });
        info[pose] = (await slots()).map(s => ({ back: s.back, ps: s.ps, dot: s.dot }));
        await feed([], 6);
      }
      fs.writeFileSync(path.join(SHOT, `${lv}-info.json`), JSON.stringify(info, null, 1));
      console.log('截圖', lv, JSON.stringify(info));
    }
    ok(`[${lv}] ⑥ console 錯誤 0`, errs.length === 0, errs.slice(0, 5));
    ok(`[${lv}] ⑥ HTTP 失敗 0`, httpBad.length === 0, httpBad.slice(0, 5));
    await ctx.close();
  }
  await b.close(); srv.close();
  console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); if (res.bad.length) console.log(res.bad.join('\n'));
  process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
