// 2026-12-21（使用者：「往前丟常常丟不出去」，手機、電腦、各模式都有；選「任何方向甩都算往前」）往前丟（往鏡頭推／往前上方甩／斜前推）的成功率、誤丟率
// 用法：node tests/throw-fwd-test.js [port] [輸出 JSON（選填）] [網址參數（選填）]　（DGX Docker 裡跑；筆電不要跑瀏覽器）
//   環境變數 QUICK=1：少跑（每組 1 個種子）；SEEDS＝有雜訊時每組幾個種子；DBG＝開始前在遊戲裡執行的一段程式（調參數）；CFG＝只跑某幾組（例如 phone-cam,pc-vr）；HZ＝只跑某幾個辨識頻率（例如 4,8）
//   TRACE＝情境id:設定:hz:雜訊:種子 → 逐筆印出
// 做法：同 tests/throw-lowfps-test.js（?sim、程式產生的 21 點手、虛擬時鐘、不跑 MediaPipe），多了「深度」：
//   手離鏡頭 Z＝Z0 − z（Z0＝0.45 公尺，z＞0＝往鏡頭推），畫面上的手（大小、離中心的位移）× Z0 ÷ Z（透視）；手可以前倒（rx）、左右轉（ry）、平面轉（rz）
//   雜訊：每一筆辨識結果整隻手平移（J，公尺）＋整隻手大小乘上 (1 + σ·高斯)（σ＝相對大小雜訊）＋每個點 0.3J 的小雜訊
//   設定：phone（直拿，鏡頭 480×640，畫面 390×844）／pc（橫的，鏡頭 640×480，畫面 1000×560）× cam（鏡頭模式＋怪物）／vr（森林 VR，__sim.vr）
// 情境（「公尺」是真的手；畫面上的換算開頭先校正）：
//   該丟：往鏡頭推 20 公分（0.3／0.6／1.2 m/s）、往前上方甩（往鏡頭 15＋往上 10 公分）、斜前推（往鏡頭 15＋往右 10 公分）、平面揮（右、上；1.2 m/s 30 公分、0.6／0.3 m/s 20 公分）
//   不該丟：靜止、慢慢挪手 0.15／0.2 m/s（平面）、慢慢往鏡頭靠 0.1 m/s 15 公分／0.2 m/s 20 公分、手轉角度（前倒＋左轉 35° 再轉回來，0.25 秒）、
//           換手勢（握拳 0.33 秒、比一 0.6 秒）、握拳引爆（握 0.8 秒＝要引爆、不能丟）、掉手 0.4 秒又出現
//   成功＝揮動開始後到揮完 0.6 秒內丟出；平面揮另外要方向對（夾角 < 60°）。往鏡頭推在鏡頭模式另外記「方向是不是朝鏡頭」（toCam）
const path = require('path'), http = require('http'), fs = require('fs');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const root = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8871), OUT = process.argv[3] || '', QS = process.argv[4] || '', QUICK = process.env.QUICK === '1';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm', '.bin': 'application/octet-stream', '.ktx2': 'image/ktx2', '.mp3': 'audio/mpeg' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);

const PAGE = (ASP) => {
  const D = s => window.__sim.dbg(s), Z0 = 0.45;
  const OPEN = [[0, 0, 0], [0.025, 0.02, -0.005], [0.045, 0.045, -0.01], [0.06, 0.07, -0.015], [0.07, 0.09, -0.02], [0.025, 0.09, 0], [0.03, 0.13, -0.005], [0.033, 0.155, -0.008], [0.035, 0.175, -0.01],
    [0.003, 0.095, 0], [0.003, 0.14, -0.005], [0.003, 0.168, -0.008], [0.003, 0.19, -0.01], [-0.017, 0.09, 0], [-0.02, 0.13, -0.005], [-0.022, 0.155, -0.008], [-0.024, 0.175, -0.01], [-0.035, 0.08, 0], [-0.042, 0.11, -0.005], [-0.046, 0.128, -0.008], [-0.05, 0.145, -0.01]];
  const PC = [0.003, 0.07, 0];
  const curl = (T, f) => { const o = T.map(p => p.slice()), m = T[f]; o[f + 1] = [m[0], m[1] + 0.012, m[2] - 0.03]; o[f + 2] = [m[0], m[1] - 0.012, m[2] - 0.04]; o[f + 3] = [m[0], m[1] - 0.03, m[2] - 0.025]; return o; };
  let FIST = OPEN; for (const f of [5, 9, 13, 17]) FIST = curl(FIST, f); FIST = FIST.map((p, j) => (j === 3 ? [0.04, 0.06, -0.04] : j === 4 ? [0.015, 0.075, -0.045] : p));
  let POINT = OPEN; for (const f of [9, 13, 17]) POINT = curl(POINT, f); POINT = POINT.map((p, j) => (j === 3 ? [0.035, 0.06, -0.04] : j === 4 ? [0.01, 0.08, -0.045] : p));
  const SH = { open: OPEN, fist: FIST, point: POINT };
  let seed = 1; const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; }, gauss = () => { let u = 0; for (let i = 0; i < 6; i++) u += rnd(); return (u - 3) / 0.7071; };
  function pts(h) { const T = SH[h.sh || 'open'], rz = h.rz || 0, rx = h.rx || 0, ry = h.ry || 0, cz = Math.cos(rz), sz = Math.sin(rz), cx = Math.cos(rx), sx = Math.sin(rx), cy = Math.cos(ry), sy = Math.sin(ry);
    return T.map(([x0, y0, z0]) => { let x = x0 - PC[0], y = y0 - PC[1], z = z0; [x, y] = [x * cz - y * sz, x * sz + y * cz]; [y, z] = [y * cx - z * sx, y * sx + z * cx]; [x, z] = [x * cy + z * sy, -x * sy + z * cy]; return [x, y, z]; }); }
  const S = 0.3 / 0.19;
  // h：{cx, cy（畫面座標，已含透視）, f（透視倍率 Z0/Z）, sh, rx, ry, rz}；J：平移雜訊（公尺）；SZ：相對大小雜訊
  function mpResult(hands, J, SZ, cal) { const r = { landmarks: [], worldLandmarks: [], handedness: [] };
    for (const h of hands) { const P = pts(h), ox = J ? gauss() * J / Math.SQRT2 / cal.kx : 0, oy = J ? gauss() * J / Math.SQRT2 / cal.ky : 0, n = () => (J ? gauss() * 0.3 * J / Math.SQRT2 / cal.ky : 0), f = (h.f || 1) * (SZ ? 1 + gauss() * SZ : 1);
      r.landmarks.push(P.map(([x, y, z]) => ({ x: h.cx + ox + x * S * f / ASP + n(), y: h.cy + oy - y * S * f + n(), z: z * S * f }))); r.worldLandmarks.push(P.map(([x, y, z]) => ({ x, y: -y, z }))); r.handedness.push([{ categoryName: h.hd || 'Right', score: 0.98 }]); }
    return r; }
  D(`window.__tf = () => { const i = lastHands.findIndex(x => vis(x)); const c = i >= 0 ? C[i] : null, p = i >= 0 ? palmSpot(i) : null;
      return { du: [duo.st, +(duo.tU || 0).toFixed(2), +(duo.age || 0).toFixed(2), +(duo.lostT || 0).toFixed(2), lastHands.filter(x => vis(x)).length], i, st: c ? c.st : '-', hs: i >= 0 ? (G[i].scale || 1) * (G[i].vs || 1) : 0, p: p ? [p.x, p.y] : null, tU: c ? c.tU || 0 : 0, ps: i >= 0 ? G[i].ps : '-',
        thr: fireLog.filter(x => x === 'throw' || x === 'grow-throw' || x === 'duo-throw').length, grow: fireLog.filter(x => x === 'grow-throw').length, boom: fireLog.filter(x => String(x).startsWith('boom')).length, lt: lastThrow && lastThrow.dir, kz: i >= 0 ? +(-Math.log(lastHands[i].kzr || lastHands[i].kz || 1)).toFixed(3) : 0, fz: c && c.fz ? [+c.fz.a.toFixed(3), +c.fz.ws.toFixed(3), +(c.fzU || 0).toFixed(2)] : null }; };
    window.__tfBall = () => { for (let i = 0; i < MAXH; i++) if (vis(lastHands[i])) { const c = C[i], p = palmSpot(i); c.st = 'ball'; c.el = 0; c.age = 1; c.lostT = 0; c.hist.length = 0; c.anc = null; c.multi = 1; c.mix = 0; c.zh = []; c.fistHold = 0; c.fz = null; c.fw = null; if (p) { c.pos.copy(p); c.tgt.copy(p); } } }; 0`);
  const post = () => D(`space.scale.setScalar(1 / (k || 1)); 0`);
  const reset = () => { D(`clearFire(); clearLfx(); resetState(); SHARE.on && shareSet(false); k = 0.45; space.scale.setScalar(1 / k); for (const f of filt) f.clear(); HBASE.length = 0; lastRaw.fill(null); gateN.fill(0); handAge.length = 0; handGone.length = 0; MON.queue = []; 0`); window.__sim.resetSlots(); window.__sim.fireReset(); window.__sim.hl({ reset: true }); };
  // traj(t) → {x, y, z（公尺；z＞0＝往鏡頭）, sh, rx, ry, rz} 或 null
  function run(traj, { fps = 30, hz = 30, J = 0, SZ = 0, dur = 3, sd = 1, cal, x0 = 0.5, y0 = 0.55, trace = false, mega = false }) {
    reset(); seed = sd * 7919 + 13; const F = 1 / fps, CAM = 1 / 30, lat = 1 / hz;
    const warm = 0.8 + 6 / hz;
    let fly = null, lastCap = -1, ballOn = false, thrAt = -1, dir = null, grow = 0, mxU = 0, boom = 0; const tr = [];
    const toScr = q => { if (!q) return []; const f = Z0 / Math.max(0.12, Z0 - (q.z || 0)); if (q.sep != null) return [-1, 1].map(sg => ({ cx: x0 + (q.x + sg * q.sep) * f / cal.kx, cy: y0 + q.y * f / cal.ky, f, sh: q.sh, rx: q.rx, ry: q.ry, rz: q.rz, hd: sg < 0 ? 'Left' : 'Right' }));   // DUO：兩隻手
      return [{ cx: x0 + q.x * f / cal.kx, cy: y0 + q.y * f / cal.ky, f, sh: q.sh, rx: q.rx, ry: q.ry, rz: q.rz }]; };
    for (let n = 0; n < Math.round((dur + warm) / F); n++) { const t = (n + 1) * F, tt = t - warm;
      if (!ballOn && tt >= 0) { window.__tfBall(); window.__sim.fireReset(); if (mega) D(`duo.anc = null; duo.fz = null; duo.fw = null; startMega(G[0].scale || 1); 0`); ballOn = true; }   // mega：兩手合成超大火球（雙手球）
      let r = null;
      if (fly && fly.arr <= t + 1e-9) { r = fly.r; r.capT = fly.cap; fly = null; }
      if (!fly) { const cap = Math.floor(t / CAM + 1e-9) * CAM; if (cap > lastCap + 1e-9) { lastCap = cap; fly = { cap, arr: t + lat - 1e-6, r: mpResult(toScr(traj(Math.max(0, cap - warm))), J, SZ, cal) }; } }
      window.__sim.hlFrame(r, ASP, F, true); post();
      if (ballOn && r) { const s = window.__tf(); if (trace) tr.push([+tt.toFixed(3), +s.tU.toFixed(2), s.st, s.ps, +s.hs.toFixed(3), s.kz, JSON.stringify(s.fz), JSON.stringify(s.du)]); if (s.st === 'ball') mxU = Math.max(mxU, s.tU); if (thrAt < 0 && s.thr > 0) { thrAt = tt; dir = s.lt; grow = s.grow; } boom = s.boom; }
    }
    return { thrAt, dir, grow, mxU: Math.round(mxU * 100) / 100, boom, tr: trace ? tr : undefined };
  }
  function calib() { const at = (cx, cy) => { reset(); const F = 1 / 30; for (let n = 0; n < 40; n++) { window.__sim.hlFrame(mpResult([{ cx, cy }], 0, 0, { kx: 1, ky: 1 }), ASP, F, true); post(); } return window.__tf(); };
    const a = at(0.45, 0.5), b = at(0.55, 0.6); return { kx: (b.p[0] - a.p[0]) / a.hs / 0.1, ky: (b.p[1] - a.p[1]) / a.hs / 0.1, hs: a.hs }; }
  window.__TF = { run, calib, D };
};

const CFGS = [
  { id: 'phone-cam', vw: 390, vh: 844, asp: 480 / 640, vr: false },
  { id: 'phone-vr', vw: 390, vh: 844, asp: 480 / 640, vr: true },
  { id: 'pc-cam', vw: 1000, vh: 560, asp: 640 / 480, vr: false },
  { id: 'pc-vr', vw: 1000, vh: 560, asp: 640 / 480, vr: true },
].filter(c => !process.env.CFG || process.env.CFG.split(',').includes(c.id));
const NOISE = [{ id: 'n0', J: 0, SZ: 0 }, { id: 'n1', J: 0.01, SZ: 0.02 }, { id: 'n2', J: 0.02, SZ: 0.04 }];
const HZ = (process.env.HZ || '30,15,8,4').split(',').map(Number);

// 情境
const S = [], T0 = 1.5;   // 揮之前先拿著球停 1.5 秒（同 throw-lowfps-test）
const seg = (dx, dy, dz, v, t0 = T0) => { const L = Math.hypot(dx, dy, dz), T = L / v; return `t => { const u = Math.max(0, Math.min(t - ${t0}, ${T})) / ${T}; return { x: ${dx} * (u - 0.5), y: ${dy} * (u - 0.5), z: ${dz} * u }; }`; };
for (const v of [0.3, 0.6, 1.2]) {
  S.push({ id: `push${v}`, kind: 'yes', grp: 'push', name: `往鏡頭推 ${v}`, src: seg(0, 0, 0.2, v), t0: T0, end: T0 + 0.2 / v + 0.6, dur: T0 + 0.2 / v + 0.8, fwd: true });
  S.push({ id: `fwdup${v}`, kind: 'yes', grp: 'fwdup', name: `往前上方甩 ${v}`, src: seg(0, 0.1, 0.15, v), t0: T0, end: T0 + 0.18 / v + 0.6, dur: T0 + 0.18 / v + 0.8, fwd: true });
  S.push({ id: `diag${v}`, kind: 'yes', grp: 'diag', name: `斜前推 ${v}`, src: seg(0.1, 0, 0.15, v), t0: T0, end: T0 + 0.18 / v + 0.6, dur: T0 + 0.18 / v + 0.8, fwd: true });
}
for (const [v, L, nm] of [[1.2, 0.3, '大揮'], [0.6, 0.2, '中速'], [0.3, 0.2, '慢揮']]) for (const [vx, vy, dn] of [[1, 0, '右'], [0, 1, '上']])
  S.push({ id: `sw${v}-${dn}`, kind: 'yes', grp: 'swing', name: `${nm}`, dir: [vx, vy], src: seg(vx * L, vy * L, 0, v), t0: T0, end: T0 + L / v + 0.6, dur: T0 + L / v + 0.8 });
S.push({ id: 'still', kind: 'no', name: '靜止', src: `t => ({ x: 0, y: 0, z: 0 })`, dur: 3 });
for (const v of [0.15, 0.2]) S.push({ id: `slow${v}`, kind: 'no', name: `慢慢挪手 ${v}`, src: seg(v * 2.4, 0, 0, v, 0.3), dur: 2.9 });
S.push({ id: 'slowz0.1', kind: 'no', name: '慢慢往鏡頭靠 0.1', src: seg(0, 0, 0.15, 0.1, 0.3), dur: 2.2 });
S.push({ id: 'slowz0.2', kind: 'no', name: '慢慢往鏡頭靠 0.2', src: seg(0, 0, 0.2, 0.2, 0.3), dur: 1.6 });
S.push({ id: 'turn', kind: 'no', name: '手轉角度', dur: 2.4, src: `t => { const a = (u) => Math.max(0, Math.min(1, u)); const w = t < 1.0 ? a((t - 0.3) / 0.25) : a(1 - (t - 1.0) / 0.25); return { x: 0, y: 0, z: 0, rx: 0.61 * w, ry: 0.61 * w }; }` });
S.push({ id: 'gest', kind: 'no', name: '換手勢', dur: 3.2, src: `t => { const g = (a, b) => t >= a && t < b; const sh = g(0.3, 0.63) || g(1.8, 2.13) ? 'fist' : g(1.0, 1.6) || g(2.5, 3.1) ? 'point' : 'open', rz = sh === 'open' ? 0 : 0.26; return { x: 0, y: 0, z: 0, sh, rz }; }` });
S.push({ id: 'fist', kind: 'no', name: '握拳引爆', dur: 2.0, boom: true, src: `t => ({ x: 0, y: 0, z: 0, sh: t >= 0.3 && t < 1.4 ? 'fist' : 'open' })` });
S.push({ id: 'drop', kind: 'no', name: '掉手 0.4s', dur: 2.2, src: `t => { if (t >= 0.5 && t < 0.9) return null; return t >= 0.9 ? { x: 0.014, y: 0.014, z: 0.01 } : { x: 0, y: 0, z: 0 }; }` });
// DUO=1：兩隻手（相隔 2×SEP），① mega＝雙手球（startMega，超大火球）往鏡頭推／往前上方甩／斜前推／平面揮、不該丟（靜止、往上舉集氣、慢慢往鏡頭靠、手轉角度）；
//   ② pair＝兩手各拿一顆球：一起往鏡頭推（該丟）、兩手準備融合（往中間靠＋一點點往鏡頭，不該丟）
if (process.env.DUO === '1') { S.length = 0; const SEP = 0.08;
  const sg2 = (dx, dy, dz, v, t0 = T0) => { const L = Math.hypot(dx, dy, dz), T = L / v; return `t => { const u = Math.max(0, Math.min(t - ${t0}, ${T})) / ${T}; return { x: ${dx} * (u - 0.5), y: ${dy} * (u - 0.5), z: ${dz} * u, sep: ${SEP} }; }`; };
  for (const v of [0.3, 0.6, 1.2]) {
    S.push({ id: `dpush${v}`, kind: 'yes', grp: 'push', mega: true, src: sg2(0, 0, 0.2, v), t0: T0, end: T0 + 0.2 / v + 0.6, dur: T0 + 0.2 / v + 0.8, fwd: true });
    S.push({ id: `dfwdup${v}`, kind: 'yes', grp: 'fwdup', mega: true, src: sg2(0, 0.1, 0.15, v), t0: T0, end: T0 + 0.18 / v + 0.6, dur: T0 + 0.18 / v + 0.8, fwd: true });
    S.push({ id: `ddiag${v}`, kind: 'yes', grp: 'diag', mega: true, src: sg2(0.1, 0, 0.15, v), t0: T0, end: T0 + 0.18 / v + 0.6, dur: T0 + 0.18 / v + 0.8, fwd: true });
    S.push({ id: `ppush${v}`, kind: 'yes', grp: 'ppush', src: sg2(0, 0, 0.2, v).replace('sep: 0.08', 'sep: 0.15'), t0: T0, end: T0 + 0.2 / v + 0.6, dur: T0 + 0.2 / v + 0.8, fwd: true });
  }
  for (const v of [1.2, 0.6]) S.push({ id: `dsw${v}-右`, kind: 'yes', grp: 'swing', mega: true, dir: [1, 0], src: sg2(0.3, 0, 0, v), t0: T0, end: T0 + 0.3 / v + 0.6, dur: T0 + 0.3 / v + 0.8 });
  S.push({ id: 'dstill', kind: 'no', name: '雙手球 靜止', mega: true, src: `t => ({ x: 0, y: 0, z: 0, sep: ${SEP} })`, dur: 3 });
  S.push({ id: 'draise', kind: 'no', name: '雙手球 往上舉集氣 0.2', mega: true, src: sg2(0, 0.15, 0.03, 0.2, 0.3).replace('y: 0.15 * (u - 0.5)', 'y: 0.15 * u'), dur: 2.2 });
  S.push({ id: 'dslowz0.2', kind: 'no', name: '雙手球 慢慢往鏡頭靠 0.2', mega: true, src: sg2(0, 0, 0.2, 0.2, 0.3), dur: 1.9 });
  S.push({ id: 'dslowz0.1', kind: 'no', name: '雙手球 慢慢往鏡頭靠 0.1', mega: true, src: sg2(0, 0, 0.15, 0.1, 0.3), dur: 2.2 });
  S.push({ id: 'dturn', kind: 'no', name: '雙手球 手轉角度', mega: true, dur: 2.4, src: `t => { const a = (u) => Math.max(0, Math.min(1, u)); const w = t < 1.0 ? a((t - 0.3) / 0.25) : a(1 - (t - 1.0) / 0.25); return { x: 0, y: 0, z: 0, rx: 0.61 * w, ry: 0.61 * w, sep: ${SEP} }; }` });
  S.push({ id: 'pmerge', kind: 'no', name: '兩手準備融合（往中間靠 0.3＋往鏡頭 5 公分）', dur: 2.0, src: `t => { const u = Math.max(0, Math.min(1, (t - 0.3) / 0.37)); return { x: 0, y: 0, z: 0.05 * u, sep: 0.15 - 0.11 * u }; }` });
  S.push({ id: 'pmerge2', kind: 'no', name: '兩手準備融合（往中間靠 0.6、不往鏡頭）', dur: 2.0, src: `t => { const u = Math.max(0, Math.min(1, (t - 0.3) / 0.18)); return { x: 0, y: 0, z: 0, sep: 0.15 - 0.11 * u }; }` });
}

(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const rows = [], t0 = Date.now(), errs = [];
  for (const cf of CFGS) {
    const pg = await b.newPage({ viewport: { width: cf.vw, height: cf.vh } });
    pg.on('pageerror', e => errs.push(e.message.slice(0, 300)));
    await pg.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=low&easy=0${QS}`, { waitUntil: 'load', timeout: 180000 });
    await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean)'), null, { timeout: 300000, polling: 500 });
    await pg.evaluate(PAGE, cf.asp);
    await pg.evaluate(vr => { __sim.phoneLike(true); if (vr) __sim.vr(true); else __sim.monster(true); __sim.dbg(`MON.queue = []; MON.breakT = 1e9; if (typeof monClear === 'function') monClear(); 0`); }, cf.vr);
    if (process.env.DBG) console.log('DBG', process.env.DBG, '→', await pg.evaluate(src => __sim.dbg(src), process.env.DBG));
    const cal = await pg.evaluate(() => window.__TF.calib());
    console.log(`== ${cf.id} 校正`, JSON.stringify(cal));
    if (process.env.TRACE) { const [id, cid, hz, nz, sd] = process.env.TRACE.split(':'); if (cid !== cf.id) { await pg.close(); continue; }
      const sc = S.find(x => x.id === id), N = NOISE.find(x => x.id === nz);
      const r = await pg.evaluate(({ sc, hz, N, sd, cal }) => window.__TF.run(eval('(' + sc.src + ')'), { hz, J: N.J, SZ: N.SZ, dur: sc.dur, sd, cal, trace: true, mega: !!sc.mega }), { sc, hz: +hz, N, sd: +sd, cal });
      console.log(JSON.stringify({ thrAt: r.thrAt, dir: r.dir, grow: r.grow, mxU: r.mxU })); for (const x of r.tr) console.log(JSON.stringify(x)); await pg.close(); continue; }
    for (const hz of HZ) for (const N of NOISE) {
      const seeds = N.J === 0 ? [1] : Array.from({ length: +(process.env.SEEDS || (QUICK ? 1 : 2)) }, (_, i) => i + 1);
      const out = await pg.evaluate(({ S, hz, N, seeds, cal }) => { const R = [];
        for (const sc of S) for (const sd of seeds) { const r = window.__TF.run(eval('(' + sc.src + ')'), { hz, J: N.J, SZ: N.SZ, dur: sc.dur, sd, cal, mega: !!sc.mega }); R.push({ id: sc.id, sd, ...r }); }
        return R; }, { S, hz, N, seeds, cal });
      for (const r of out) { const sc = S.find(x => x.id === r.id); let ok, toCam = null;
        if (sc.kind === 'no') ok = r.thrAt < 0;   // 握拳引爆：只算有沒有誤丟（有沒有引爆另外記 boomOk；每秒 4～8 次時握 1.1 秒常常還不夠引爆，是原本就有的、跟丟無關）
        else { ok = r.thrAt >= sc.t0 && r.thrAt <= sc.end && !!r.dir;
          if (ok && sc.dir) { ok = (r.dir[0] * sc.dir[0] + r.dir[1] * sc.dir[1]) / Math.hypot(r.dir[0], r.dir[1], 1e-9) > 0.5; }
          if (ok && sc.fwd && !cf.vr) toCam = r.dir[2] < -0.5; }
        rows.push({ cfg: cf.id, hz, nz: N.id, id: r.id, boomOk: sc.boom ? r.boom > 0 : undefined, grp: sc.grp || sc.id, kind: sc.kind, sd: r.sd, ok, toCam, thrAt: r.thrAt, grow: r.grow, mxU: r.mxU }); }
      const sub = rows.filter(x => x.cfg === cf.id && x.hz === hz && x.nz === N.id), no = sub.filter(x => x.kind === 'no'), yes = sub.filter(x => x.kind === 'yes');
      console.log(`${cf.id} HZ ${hz} ${N.id}：誤丟 ${no.filter(x => !x.ok).length}/${no.length}（${no.filter(x => !x.ok).map(x => x.id).join(',')}）　漏丟 ${yes.filter(x => !x.ok).length}/${yes.length}（${yes.filter(x => !x.ok).map(x => x.id).join(',')}）　${((Date.now() - t0) / 1000).toFixed(0)}s`);
    }
    await pg.close();
  }
  if (process.env.TRACE) { await b.close(); srv.close(); return; }
  const pct = (a, n) => (n ? Math.round(a / n * 1000) / 10 : null), fail = s => pct(s.filter(x => !x.ok).length, s.length);
  const GR = [['push', '往鏡頭推'], ['fwdup', '往前上方甩'], ['diag', '斜前推'], ['swing', '平面揮'], ...(process.env.DUO === '1' ? [['ppush', '兩手各拿球一起往鏡頭推']] : [])];
  console.log('\n== 該丟：成功率％（各辨識頻率；所有設定、雜訊合計）');
  for (const [g, nm] of GR) console.log(`  ${nm}：` + HZ.map(hz => `${hz}Hz ${(100 - fail(rows.filter(x => x.grp === g && x.hz === hz))).toFixed(1)}`).join('　'));
  console.log('== 往鏡頭推＋往前上方甩＋斜前推：成功率％（設定 × 頻率）');
  for (const cf of CFGS) console.log(`  ${cf.id}：` + HZ.map(hz => `${hz}Hz ${(100 - fail(rows.filter(x => x.cfg === cf.id && x.hz === hz && ['push', 'fwdup', 'diag'].includes(x.grp)))).toFixed(1)}`).join('　'));
  console.log('== 往前丟（三種）各速度成功率％（各頻率）');
  for (const v of [0.3, 0.6, 1.2]) console.log(`  ${v} m/s：` + HZ.map(hz => `${hz}Hz ${(100 - fail(rows.filter(x => x.hz === hz && ['push', 'fwdup', 'diag'].includes(x.grp) && x.id.endsWith(String(v))))).toFixed(1)}`).join('　'));
  console.log('== 往前丟（三種）雜訊 × 頻率 成功率％'); for (const N of NOISE) console.log(`  ${N.id}：` + HZ.map(hz => `${hz}Hz ${(100 - fail(rows.filter(x => x.hz === hz && x.nz === N.id && ['push', 'fwdup', 'diag'].includes(x.grp)))).toFixed(1)}`).join('　'));
  console.log('== 鏡頭模式往前丟：方向朝鏡頭的比例％（丟出的裡面）'); for (const hz of HZ) { const s = rows.filter(x => x.hz === hz && x.toCam !== null); console.log(`  ${hz}Hz ${pct(s.filter(x => x.toCam).length, s.length)}（${s.length} 次）`); }
  console.log('== 不該丟：誤丟％（情境 × 頻率）');
  for (const id of [...new Set(S.filter(x => x.kind === 'no').map(x => x.id))]) console.log(`  ${S.find(x => x.id === id).name}：` + HZ.map(hz => `${hz}Hz ${fail(rows.filter(x => x.id === id && x.hz === hz))}`).join('　'));
  console.log('== 握拳引爆：有引爆％　' + HZ.map(hz => { const s = rows.filter(x => x.hz === hz && x.boomOk !== undefined); return `${hz}Hz ${pct(s.filter(x => x.boomOk).length, s.length)}`; }).join('　'));
  console.log('== 總計（各頻率）：誤丟％／往前丟成功％／平面揮成功％');
  for (const hz of HZ) { const s = rows.filter(x => x.hz === hz); console.log(`  ${hz}Hz：誤丟 ${fail(s.filter(x => x.kind === 'no'))}　往前丟成功 ${(100 - fail(s.filter(x => ['push', 'fwdup', 'diag'].includes(x.grp)))).toFixed(1)}　平面揮成功 ${(100 - fail(s.filter(x => x.grp === 'swing'))).toFixed(1)}`); }
  console.log('errors:', errs.length, errs.slice(0, 3));
  if (OUT) fs.writeFileSync(OUT, JSON.stringify({ qs: QS, rows }, null, 0));
  await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); process.exit(1); });
