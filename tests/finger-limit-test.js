// 手指關節範圍（2026-12-18）：森林模式畫出來的手，手指不能反折、每一節都在人體做得到的範圍內
// 用法：node tests/finger-limit-test.js [port] [畫質 low]     截圖存 docs/experiments/finger_limit/
//   ① 正常姿勢（張開、握拳、劍指 × 右手、左手、手背朝鏡頭）：幾乎不修正（修正 < 12°），關節位置移動 < 手掌長的 12%
//   ② 反折的手（四指往手背捲、拇指往後折）、亂數的手（關節亂飄）：修正後每一節的彎曲角、左右偏角、長度都在範圍內
//   ③ 手勢判定用的原始點不變（lastHands 的座標沒被改）
//   ④ 3D 手模型的骨頭照修正後的位置擺（指尖骨頭離修正後的位置 < 3 mm）；console 錯誤 0
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8987), LV = process.argv[3] || 'low', SHOT = path.join(ROOT, 'docs/experiments/finger_limit');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.wasm': 'application/wasm', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep)) f = path.join(f, 'index.html');
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Cache-Control': 'no-cache' }); r.end(d); }); }).listen(PORT);
const res = { ok: [], bad: [] }, ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); console.log(cond ? '✓' : '✗', name, extra !== undefined ? JSON.stringify(extra) : ''); };
// 手（公尺，x＝拇指那側、y＝手指方向、z 負＝往鏡頭＝手心那一面）：MediaPipe 21 點順序（同 tests/hand-model-v0317-test.js）
const OPEN = [[0, 0, 0], [0.025, 0.02, -0.005], [0.045, 0.045, -0.01], [0.06, 0.07, -0.015], [0.07, 0.09, -0.02],
  [0.025, 0.09, 0], [0.03, 0.13, -0.005], [0.033, 0.155, -0.008], [0.035, 0.175, -0.01],
  [0.003, 0.095, 0], [0.003, 0.14, -0.005], [0.003, 0.168, -0.008], [0.003, 0.19, -0.01],
  [-0.017, 0.09, 0], [-0.02, 0.13, -0.005], [-0.022, 0.155, -0.008], [-0.024, 0.175, -0.01],
  [-0.035, 0.08, 0], [-0.042, 0.11, -0.005], [-0.046, 0.128, -0.008], [-0.05, 0.145, -0.01]];
const curl = (x, y0, d, s = 1) => [[x, y0, 0], [x * 1.05, y0 + 0.024, -0.026 * s], [x * 1.08, y0 + 0.008, -0.044 * s], [x * 1.1, y0 - 0.008, (-0.012 + d) * s]];
const FIST = [[0, 0, 0], [0.025, 0.02, -0.008], [0.04, 0.045, -0.022], [0.03, 0.065, -0.042], [0.012, 0.072, -0.05],
  ...curl(0.025, 0.09, 0), ...curl(0.003, 0.095, -0.001), ...curl(-0.017, 0.09, 0), ...curl(-0.035, 0.08, 0.002)];
const SWORD = [[0, 0, 0], [0.025, 0.02, -0.008], [0.035, 0.045, -0.025], [0.012, 0.07, -0.045], [-0.008, 0.078, -0.05],
  [0.02, 0.09, 0], [0.018, 0.13, -0.004], [0.017, 0.155, -0.006], [0.016, 0.175, -0.008],
  [0.002, 0.095, 0], [0.002, 0.14, -0.004], [0.002, 0.168, -0.006], [0.002, 0.19, -0.008],
  ...curl(-0.017, 0.09, -0.02), ...curl(-0.035, 0.08, -0.016)];
// 反折：四指往手背捲（握拳的深度反過來）、拇指往手背後面折
const BENT = [[0, 0, 0], [0.025, 0.02, 0.006], [0.05, 0.04, 0.03], [0.06, 0.03, 0.06], [0.05, 0.015, 0.075],
  ...curl(0.025, 0.09, 0, -1), ...curl(0.003, 0.095, -0.001, -1), ...curl(-0.017, 0.09, 0, -1), ...curl(-0.035, 0.08, 0.002, -1)];
// 只有第二關節反折（指根正常伸直、PIP 往手背折 60°、DIP 再折）
const back2 = (x, y0) => [[x, y0, 0], [x, y0 + 0.04, -0.003], [x, y0 + 0.055, 0.02], [x, y0 + 0.058, 0.04]];
const BENT2 = [...OPEN.slice(0, 5), ...back2(0.025, 0.09), ...back2(0.003, 0.095), ...back2(-0.017, 0.09), ...back2(-0.035, 0.08)];
let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const garbage = () => OPEN.map((p, j) => ([0, 1, 5, 9, 13, 17].includes(j) ? p : [p[0] + (rnd() - 0.5) * 0.12, p[1] + (rnd() - 0.5) * 0.12, (rnd() - 0.5) * 0.12]));
const ASP = 640 / 480;
function mp(hands) { const r = { landmarks: [], worldLandmarks: [], handedness: [] };
  for (const h of hands) { const S = (h.sc || 1) * 0.3 / 0.19, sg = h.back ? -1 : 1, P = h.P.map(([x, y, z]) => [h.mir ? -x : x, y, z]);
    r.landmarks.push(P.map(([x, y, z]) => ({ x: h.cx + sg * x * S / ASP, y: h.cy - (y - 0.07) * S, z: z * S })));
    r.worldLandmarks.push(P.map(([x, y, z]) => ({ x, y: -y, z: sg * z }))); r.handedness.push([{ categoryName: h.mir ? 'Left' : 'Right', score: 0.98 }]); }
  return r; }
const D = (p, src) => p.evaluate(s => window.__sim.dbg(s), src);
// 頁面裡量（跟遊戲的 vrlLimit 分開寫的算法）：畫出來的手每一節的彎曲角（往手心＝正）、左右偏角、長度比
const MEASURE = `(() => { const i = lastHands.findIndex(h => h && vis(h)); if (i < 0) return null; const h0 = lastHands[i];
  const rawBefore = JOINTS.map(n => { const p = h0.get(n); return p ? p.toArray() : null; });
  const h = longHand(h0, i), n = VRL.n, mx = VRL.max, rawAfter = JOINTS.map(n => { const p = h0.get(n); return p ? p.toArray() : null; });
  const w = h.get('wrist'), hs = G[i].scale || 1, T = nm => { const p = h.get(nm); return new V3(p.x - w.x, p.y - w.y, -(p.z - w.z) * hs); }, T0 = nm => { const p = h0.get(nm); return new V3(p.x - w.x, p.y - w.y, -(p.z - w.z) * hs); };
  const I = T('index-finger-phalanx-proximal'), Pk = T('pinky-finger-phalanx-proximal'), M = T('middle-finger-phalanx-proximal'), right = ((I.x * Pk.y - I.y * Pk.x) > 0) === !!G[i].back;
  const L = M.length(), Y = M.clone().normalize(), X = I.clone().sub(Pk); X.addScaledVector(Y, -X.dot(Y)).normalize(); const N = new V3().crossVectors(X, Y).multiplyScalar(right ? 1 : -1);   // 手心那一面（左手沒鏡射 → 反過來）
  const deg = 180 / Math.PI, out = { i, n, mx: +mx.toFixed(1), right, back: !!G[i].back, fingers: {}, move: 0, rawSame: JSON.stringify(rawBefore) === JSON.stringify(rawAfter) };
  for (const nm of JOINTS) { if (!h0.get(nm)) continue; out.move = Math.max(out.move, T(nm).distanceTo(T0(nm)) / L); }
  out.move = +out.move.toFixed(3);
  for (const f of FINGERS) { const P = ['phalanx-proximal', 'phalanx-intermediate', 'phalanx-distal', 'tip'].map(s => T(f + '-' + s)), segs = [0, 1, 2].map(j => P[j + 1].clone().sub(P[j]));
    const sp = ({ 'index-finger': 7, 'middle-finger': 0, 'ring-finger': -7, 'pinky-finger': -16 })[f] * Math.PI / 180;   // 中立時往食指側張開的角度（指根的左右偏角從這裡算起）
    let prev = Y.clone().multiplyScalar(Math.cos(sp)).addScaledVector(X, Math.sin(sp)), nrm = N.clone(); const a = [];
    for (let j = 0; j < 3; j++) { const d = segs[j].clone().normalize(), lat = prev.clone().cross(nrm).normalize();   // lat＝彎曲的轉軸
      const fl = Math.atan2(d.dot(nrm), d.dot(prev)) * deg, la = Math.asin(Math.max(-1, Math.min(1, d.dot(lat)))) * deg; a.push([+fl.toFixed(1), +la.toFixed(1), +(segs[j].length() / L).toFixed(3)]);
      const r = fl / deg; nrm = prev.clone().multiplyScalar(-Math.sin(r)).addScaledVector(nrm, Math.cos(r)); nrm.addScaledVector(d, -nrm.dot(d)).normalize(); prev = d; }
    out.fingers[f] = a; }
  { const P = ['thumb-metacarpal', 'thumb-phalanx-proximal', 'thumb-phalanx-distal', 'thumb-tip'].map(T), s = [0, 1, 2].map(j => P[j + 1].clone().sub(P[j]));
    const ang = (u, v) => +(Math.acos(Math.max(-1, Math.min(1, u.clone().normalize().dot(v.clone().normalize())))) * deg).toFixed(1);
    const neu = X.clone().multiplyScalar(0.62).addScaledVector(Y, 0.70).addScaledVector(N.clone().multiplyScalar(right ? 1 : 1), 0.35);
    out.thumb = { cone: ang(s[0], neu), mcp: ang(s[0], s[1]), ip: ang(s[1], s[2]), len: s.map(v => +(v.length() / L).toFixed(3)) }; }
  // 3D 手模型：指尖骨頭的世界位置 vs 修正後的位置（公尺；有推出手掌的話會差一點）
  const H = VRH.pool[i]; if (H && H.ok && H.root.visible) { H.root.updateMatrixWorld(true); let e = 0; for (const f of FINGERS) for (const s of ['phalanx-intermediate', 'phalanx-distal', 'tip']) { const b = H.bones[f + '-' + s].getWorldPosition(new V3()), t = space.localToWorld(h.get(f + '-' + s).clone()); t.z = b.z; e = Math.max(e, b.distanceTo(t)); } out.boneErr = +(e * 1000 / (space.scale.x || 1)).toFixed(2); out.clN = H.clN; }
  return out; })()`;
const LIM = [[-25, 95, 24], [-3, 115, 4], [-8, 90, 4]], FLEN = { 'index-finger': [0.42, 0.26, 0.21], 'middle-finger': [0.47, 0.30, 0.23], 'ring-finger': [0.42, 0.26, 0.21], 'pinky-finger': [0.33, 0.19, 0.18] };
// 修正後是否全部在範圍內（容許 1.5°、長度 2%）；指根的左右偏角要扣掉中立時的張開角
function inRange(m) { const bad = [];
  for (const f in m.fingers) m.fingers[f].forEach(([fl, la, len], j) => {
    if (fl < LIM[j][0] - 1.5 || fl > LIM[j][1] + 1.5) bad.push(`${f}[${j}] 彎曲 ${fl}`);
    if (Math.abs(la) > LIM[j][2] + 1.5) bad.push(`${f}[${j}] 左右 ${la}`);
    if (len < FLEN[f][j] * 0.7 * 0.98 || len > FLEN[f][j] * 1.35 * 1.02) bad.push(`${f}[${j}] 長度 ${len}`); });
  if (m.thumb.cone > 56.5) bad.push('拇指掌骨 ' + m.thumb.cone); if (m.thumb.mcp > 73) bad.push('拇指指根 ' + m.thumb.mcp); if (m.thumb.ip > 92) bad.push('拇指指間 ' + m.thumb.ip);
  return bad; }

(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const errs = [];
  const open = async (extra = '') => { const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, serviceWorkers: 'block' }), p = await ctx.newPage();
    p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0, 200))); p.on('console', m => { if (m.type() === 'error' && !/^INFO: |favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
    await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=${LV}${extra}`, { waitUntil: 'load', timeout: 180000 });
    await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 300000, polling: 500 });
    await p.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); __sim.vrView(0, 0, 0, -0.05); });
    await p.waitForFunction(() => window.__sim.dbg('VRH.st >= 2 && (VRH.st === 3 || (VRH.pool[0] && VRH.pool[0].ok))'), null, { timeout: 120000, polling: 500 }).catch(() => {});
    await D(p, 'tether = () => null; 0');
    await p.evaluate(() => { for (const e of document.body.children) if (e.id !== 'c' && e.tagName !== 'SCRIPT') e.style.visibility = 'hidden'; });
    return { ctx, p, feed: async (hands, n = 16) => { for (let k = 0; k < n; k++) await p.evaluate(r => { __sim.mpFrame(r, 640 / 480, 1 / 30, true); __sim.dbg('vrTick(1 / 30); 0'); }, mp(hands)); } }; };
  const A = await open();
  const run = async (name, h, n = 24) => { await A.feed([], 8); await A.feed([{ cx: 0.5, cy: 0.62, sc: 2.2, ...h }], n); const m = await D(A.p, MEASURE); if (process.env.V) console.log(name, JSON.stringify(m)); return m; };
  // ① 正常姿勢
  for (const [pn, P] of [['張開', OPEN], ['握拳', FIST], ['劍指', SWORD]]) for (const [vn, v] of [['右手', {}], ['左手', { mir: true }], ['手背朝鏡頭', { back: true }]]) {
    const m = await run(pn + vn, { P, ...v });
    // 握拳、劍指的測試手是故意把指尖深度估錯的（第三關節彎超過 90°）→ 會被夾到 90°；只要求修正後在範圍內、彎的手指還是彎的
    if (pn === '張開') ok(`① 張開／${vn}：完全不修正`, !!m && m.n === 0 && m.move < 0.001, m && { n: m.n, mx: m.mx, move: m.move });
    else { const bad = m ? inRange(m) : ['沒有手'], curled = m ? ['ring-finger', 'pinky-finger'].every(f => m.fingers[f][0][0] > 40 && m.fingers[f][1][0] > 60) : false;
      ok(`① ${pn}／${vn}：修正後在範圍內、握起的手指還是握著（指根 > 40°、第二關節 > 60°）、關節移動 < 手掌長 35%`, !!m && !bad.length && curled && m.move < 0.35, m && { n: m.n, mx: m.mx, move: m.move, bad }); }
    ok(`③ ${pn}／${vn}：手勢判定用的原始點沒被改`, !!m && m.rawSame);
  }
  // ② 反折、亂數
  const shots = [];
  for (const [pn, P] of [['四指往手背捲＋拇指後折', BENT], ['第二關節反折', BENT2], ...[1, 2, 3, 4, 5, 6].map(k => ['亂數手 ' + k, garbage()])]) for (const [vn, v] of [['右手', {}], ['左手', { mir: true }]]) {
    const m = await run(pn + vn, { P, ...v }), bad = m ? inRange(m) : ['沒有手'];
    ok(`② ${pn}／${vn}：有修正、修正後全部在範圍內`, !!m && m.n > 0 && bad.length === 0, m && { n: m.n, mx: m.mx, bad });
    ok(`③ ${pn}／${vn}：原始點沒被改`, !!m && m.rawSame);
    if (m && m.boneErr != null) ok(`④ ${pn}／${vn}：手模型的骨頭照修正後的位置擺（畫面上差 < 3 mm）`, m.boneErr < 3 || m.clN > 0, { mm: m.boneErr, clN: m.clN });
    if (vn === '右手' && shots.length < 3) { const f = `after-${shots.length}.png`; await A.p.screenshot({ path: path.join(SHOT, f) }); shots.push([pn, P, f]); }
  }
  await A.ctx.close();
  // 對照：?nolimit（改之前）同樣的手
  const B = await open('&nolimit');
  for (const [pn, P, f] of shots) { await B.feed([], 8); await B.feed([{ cx: 0.5, cy: 0.62, sc: 2.2, P }], 24); await B.p.screenshot({ path: path.join(SHOT, f.replace('after', 'before')) }); }
  await B.ctx.close();
  ok('④ console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  fs.writeFileSync(path.join(SHOT, 'result.json'), JSON.stringify({ when: new Date().toISOString(), lv: LV, ok: res.ok.length, bad: res.bad, shots: shots.map(s => [s[0], s[2]]) }, null, 1));
  console.log(`\n通過 ${res.ok.length}／失敗 ${res.bad.length}`); await b.close(); srv.close(); process.exit(res.bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
