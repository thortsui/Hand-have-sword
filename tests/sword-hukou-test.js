// V0.3.34 鏡頭模式的劍：① 大小跟著畫面上骨骼的大小（劍全長 ÷ 骨骼手掌長 固定）② 朝向一定朝虎口（小指根 → 食指根方向 15° 內）
// 用法：node tests/sword-hukou-test.js [port]     截圖存 docs/experiments/sword_hukou/；環境變數 OLD=1 用 git HEAD 的 index.html（只拍對照、不檢查）
//   手＝程式產生的 21 點握拳（MediaPipe 格式，__sim.mpFrame），手機鏡頭模式（不是森林）
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8989), SHOT = path.join(ROOT, 'docs/experiments/sword_hukou'), OLD = !!process.env.OLD;
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.wasm': 'application/wasm' };
const OLDHTML = OLD ? require('child_process').execSync('git show ' + (process.env.OLD === '1' ? 'HEAD' : process.env.OLD) + ':index.html', { cwd: ROOT, maxBuffer: 1 << 27 }) : null;   // OLD=1（或 commit）：index.html 用 git 那一版（拍改之前的對照）
const srv = http.createServer((q, r) => { if (OLDHTML && q.url.split('?')[0] === '/index.html') { r.writeHead(200, { 'Content-Type': 'text/html' }); r.end(OLDHTML); return; } const f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Cache-Control': 'no-cache' }); r.end(d); }); }).listen(PORT);
const res = { ok: [], bad: [] }, ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };
const curl = (x, y0, d) => [[x, y0, 0], [x * 1.05, y0 + 0.024, -0.026], [x * 1.08, y0 + 0.008, -0.044], [x * 1.1, y0 - 0.008, -0.012 + d]];
const FIST = [[0, 0, 0], [0.025, 0.02, -0.008], [0.04, 0.045, -0.022], [0.03, 0.065, -0.042], [0.012, 0.072, -0.05], ...curl(0.025, 0.09, 0), ...curl(0.003, 0.095, -0.001), ...curl(-0.017, 0.09, 0), ...curl(-0.035, 0.08, 0.002)];
const SWORD = [[0, 0, 0], [0.025, 0.02, -0.008], [0.035, 0.045, -0.025], [0.012, 0.07, -0.045], [-0.008, 0.078, -0.05], [0.02, 0.09, 0], [0.018, 0.13, -0.004], [0.017, 0.155, -0.006], [0.016, 0.175, -0.008], [0.002, 0.095, 0], [0.002, 0.14, -0.004], [0.002, 0.168, -0.006], [0.002, 0.19, -0.008], ...curl(-0.017, 0.09, -0.02), ...curl(-0.035, 0.08, -0.016)];
const ASP = 640 / 480;
// h：{ P, cx, cy, sc, rz（畫面內轉幾度）, mir }
function mp(hands) { const r = { landmarks: [], worldLandmarks: [], handedness: [] };
  for (const h of hands) { const S = (h.sc || 1) * 0.3 / 0.19, a = (h.rz || 0) * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
    const P = h.P.map(([x, y, z]) => { const X = h.mir ? -x : x, Y = y - 0.05; return [X * c - Y * s, X * s + Y * c, z]; });
    r.landmarks.push(P.map(([x, y, z]) => ({ x: h.cx + x * S / ASP, y: h.cy - y * S, z: z * S }))); r.worldLandmarks.push(P.map(([x, y, z]) => ({ x, y: -y, z }))); r.handedness.push([{ categoryName: h.mir ? 'Left' : 'Right', score: 0.98 }]); }
  return r; }
const D = (p, src) => p.evaluate(s => window.__sim.dbg(s), src);
// 劍的狀態：方向在手掌座標裡的 x（＝跟虎口方向的 cos）、畫面上劍全長 ÷ 骨骼手掌長
const INFO = `(() => { if (F < 0 || !G[F].pose) return null; const p = G[F].pose, ax = UP.clone().applyQuaternion(sword.quaternion), l = dirLocal(p.pf, ax), h = lastHands[F];
  const palm = h.get('wrist').distanceTo(h.get('middle-finger-phalanx-proximal')), len = (bladeY + bladeL) * sc;
  return { st, F, flip, hk: +(Math.acos(Math.max(-1, Math.min(1, l.x))) * 180 / Math.PI).toFixed(1), len: +len.toFixed(4), palm: +palm.toFixed(4), ratio: +(len / palm).toFixed(2), sc: +sc.toFixed(4), vs: +(G[F].vs || 0).toFixed(3), scale: +(G[F].scale || 0).toFixed(3), reveal: +reveal.toFixed(2) }; })()`;
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] }), errs = [];
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, serviceWorkers: 'block' }), p = await ctx.newPage();
  p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0, 200))); p.on('console', m => { if (m.type() === 'error' && !/^INFO: |favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=low`, { waitUntil: 'load', timeout: 180000 });
  await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 300000, polling: 500 });
  await p.evaluate(() => { __sim.phoneLike(true); for (const e of document.body.children) if (e.id !== 'c' && e.tagName !== 'SCRIPT') e.style.visibility = 'hidden'; });
  const feed = async (hands, n = 12) => { for (let k = 0; k < n; k++) await p.evaluate(r => __sim.mpFrame(r, 640 / 480, 1 / 30, true), mp(hands)); };
  const reset = async () => { await feed([], 6); await D(p, 'resetState(); k = 0; 0'); };
  const tag = OLD ? 'before' : 'after';
  // ── ① 大小：握拳 → 召喚出劍 → 手變大／變小（靠近／遠離鏡頭）
  await reset(); const H = sc => [{ P: FIST, cx: 0.5, cy: 0.6, sc }];
  await feed(H(1), 20);
  await D(p, `(() => { const i = lastHands.findIndex(x => vis(x)); startSword(i, 'summon', false); return i; })()`);
  await feed(H(1), 40); const s1 = await D(p, INFO); await p.screenshot({ path: path.join(SHOT, `${tag}-size-1.0.png`) });
  const sizes = { 1: s1 };
  for (const sc of [1.6, 0.6, 1]) { await feed(H(sc), 50); sizes[sc] = await D(p, INFO); if (sc !== 1) await p.screenshot({ path: path.join(SHOT, `${tag}-size-${sc.toFixed(1)}.png`) }); }
  console.log(JSON.stringify(sizes));
  if (!OLD) {
    ok('① 拔出來時握著（held／extending）', !!s1 && s1.reveal > 0.9, s1 && { st: s1.st, reveal: s1.reveal });
    const r0 = s1.ratio; for (const sc of [1.6, 0.6]) { const s = sizes[sc]; ok(`① 手變 ${sc} 倍：骨骼手掌長跟著變（${(s.palm / s1.palm).toFixed(2)} 倍），劍全長 ÷ 手掌長不變（差 < 8%）`, Math.abs(s.palm / s1.palm - sc) < 0.12 * sc && Math.abs(s.ratio / r0 - 1) < 0.08, { ratio0: r0, ratio: s.ratio, len: s.len, palm: s.palm, vs: s.vs }); }
    ok('① 劍全長大約是骨骼手掌長的 12 倍（10～14）', r0 > 10 && r0 < 14, r0);
  }
  // ── ② 朝向：握拳的手轉各種角度，召喚出劍 → 劍的方向在虎口 15° 內
  for (const [nm, h] of [['右手正', {}], ['右手轉 60°', { rz: 60 }], ['右手轉 −90°', { rz: -90 }], ['右手轉 150°', { rz: 150 }], ['左手正', { mir: true }], ['左手轉 −70°', { mir: true, rz: -70 }]]) {
    await reset(); const HH = [{ P: FIST, cx: 0.5, cy: 0.55, sc: 1, ...h }]; await feed(HH, 20);
    await D(p, `(() => { const i = lastHands.findIndex(x => vis(x)); startSword(i, 'summon', false); return i; })()`); await feed(HH, 40);
    const s = await D(p, INFO); if (!OLD) ok(`② 召喚／${nm}：劍朝虎口（偏 ≤ 16°）、不是反手`, !!s && s.hk <= 16 && !s.flip, s && { hk: s.hk, st: s.st });
  }
  // ── ③ 劍指抹劍：另一隻手的劍指指尖在各個方向（虎口側、小指側、手指方向、手腕方向）滑開 → 劍還是從虎口出去
  const shots = [];
  for (const [nm, dx, dy] of [['虎口側', 1, 0], ['小指側', -1, 0], ['手指方向（上）', 0, 1], ['手腕方向（下）', 0, -1], ['斜向小指側上方', -0.7, 0.7]]) {
    await reset(); const fx = 0.42, fy = 0.6, fist = { P: FIST, cx: fx, cy: fy, sc: 1 };
    // 劍指的指尖位置：從拳頭中心往 (dx,dy) 方向滑出去 d（畫面比例）；劍指那隻手整個平移，讓食指尖落在那個點
    const sw = d => { const S = 0.3 / 0.19, tx = fx + 0.012 * S / ASP * 0 + dx * d / ASP, ty = fy - 0.04 * S - dy * d; return { P: SWORD, mir: true, cx: tx + 0.016 * S / ASP, cy: ty + (0.175 - 0.05) * S, sc: 1 }; };
    await feed([fist, sw(0.02)], 20);
    const started = await D(p, `(() => { if (st !== 'idle') return st; const f = lastHands.findIndex((x, i) => vis(x) && G[i].fist); if (f < 0) return 'nofist'; startSword(f, 'slide', false); return 'forced'; })()`);
    for (let d = 0.02; d <= 0.5; d += 0.02) await feed([fist, sw(d)], 2);
    const mid = await D(p, INFO); await feed([fist], 30); const s = await D(p, INFO);
    console.log('  ', nm, started, JSON.stringify({ mid, end: s }));
    if (!OLD) { ok(`③ 抹劍／指尖往${nm}：拉的過程劍朝虎口（偏 ≤ 16°）`, !mid || mid.hk <= 16, mid && { hk: mid.hk, st: mid.st, reveal: mid.reveal });
      ok(`③ 抹劍／指尖往${nm}：放開後還握著時也朝虎口`, !s || s.st === 'idle' || s.hk <= 16, s && { hk: s.hk, st: s.st, reveal: s.reveal }); }
    if (shots.length < 5) { await feed([fist, sw(0.3)], 1); const f = `${tag}-slide-${shots.length}.png`; await p.screenshot({ path: path.join(SHOT, f) }); shots.push([nm, f]); }
  }
  if (!OLD) ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  fs.writeFileSync(path.join(SHOT, `result-${tag}.json`), JSON.stringify({ when: new Date().toISOString(), sizes, ok: res.ok.length, bad: res.bad, shots }, null, 1));
  console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
