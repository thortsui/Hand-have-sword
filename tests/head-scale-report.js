// 頭的大小 → 手離頭多遠：分析 tests/head-scale-test.js 存的 data_v<vfov>.json（只用 node，不開瀏覽器）
// 用法：node tests/head-scale-report.js [data_v60.json …]   → 印出表格，另存 docs/experiments/head_scale/summary.json
const fs = require('fs'), path = require('path');
const DIR = path.join(__dirname, '../docs/experiments/head_scale');
const files = process.argv.slice(2).length ? process.argv.slice(2) : fs.readdirSync(DIR).filter(f => /^data_v\d+\.json$/.test(f)).map(f => path.join(DIR, f));
// ---- 標準值（遊戲裡要用的同一組）----
const IPD = 0.063;     // 成人瞳距平均 63 mm（Dodgson 2004：平均 63.4 mm、標準差 3.8 mm）
const IRIS = 0.0117;   // 虹膜（黑眼珠）直徑 11.7 mm（MediaPipe Iris 論文用的值；成人 ±0.5 mm）
const PALM = 0.0952;   // 手腕→中指根 9.5 cm（遊戲 VR_PALM＝身高 170 × 0.056）
const VR_BODY = 1.7, NEAR = VR_BODY * 0.15, REACH = VR_BODY * 0.38, EXT0 = 0.35, D0 = 0.45, ARM = 0.4;   // 遊戲現在的森林換算（index.html VR_*）
const ASSUME_VFOV = 62;   // 遊戲假設的鏡頭上下視角（VR_TAN）
const dist2 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const handL = lm => Math.max(dist2(lm[0], lm[9]), 1.6 * dist2(lm[5], lm[17]));   // 跟遊戲一樣：手掌長、寬 × 1.6 取大的
const st = a => { if (!a.length) return { n: 0 }; const s = a.slice().sort((x, y) => x - y), m = a.reduce((x, y) => x + y, 0) / a.length; const ab = a.map(Math.abs).sort((x, y) => x - y);
  return { n: a.length, mean: +m.toFixed(4), mae: +(ab.reduce((x, y) => x + y, 0) / ab.length).toFixed(4), p90: +ab[Math.floor(ab.length * 0.9)].toFixed(4), max: +ab[ab.length - 1].toFixed(4), med: +s[s.length >> 1].toFixed(4) }; };
const out = {};
for (const f of files) {
  const D = JSON.parse(fs.readFileSync(f, 'utf8')), tanA = Math.tan(ASSUME_VFOV * Math.PI / 360), tanT = Math.tan(D.vfov * Math.PI / 360);
  // 手的偵測抓到別的手（人物自己身上的手）：這一組測試手一定在畫面右下（x > 0.6）→ 其他的不算（測試素材的問題，不是方法的問題）
  const rows = D.rows.filter(r => r.det && (!r.det.hand || r.det.hand[0][0] > 0.6));
  // 每一張：臉的距離（幾種量法）、手的距離
  for (const r of rows) { const d = r.det, e = {};
    if (d.fd) e.fd = IPD / (2 * tanA * dist2(d.fd.kp[0], d.fd.kp[1]));
    if (d.fl) { e.flI = IPD / (2 * tanA * dist2(d.fl.iris[0], d.fl.iris[1])); e.flR = IRIS / (2 * tanA * (d.fl.irisD[0] + d.fl.irisD[1]) / 2); }
    if (d.hand) { r.L = handL(d.hand); e.hand = PALM / (2 * tanA * r.L); }
    r.e = e; }
  const res = { vfov: D.vfov, n: rows.length, timeMs: D.timeMs, delegates: D.delegates,
    detect: { fd: rows.filter(r => r.e.fd).length, fl: rows.filter(r => r.e.flI).length, hand: rows.filter(r => r.e.hand).length } };
  // 1. 頭離鏡頭的距離（相對誤差）：用模型自己的瞳距換算掉「這個人瞳距不是 63」的部分 → 只看偵測誤差；另外看包含個人差異的總誤差
  const rel = (k, own) => st(rows.filter(r => r.e[k]).map(r => (own && k !== 'flR' ? r.e[k] * (r.gt.ipd3 / IPD) * (tanA / tanT) : r.e[k] * (tanA / tanT)) / r.gt.eyeMidZ - 1));
  res.head = { fd: rel('fd'), fl_ipd: rel('flI'), fl_iris: rel('flR'), fd_ownIPD: rel('fd', 1), fl_ipd_ownIPD: rel('flI', 1) };
  res.head_assumedFov = { fd: st(rows.filter(r => r.e.fd).map(r => r.e.fd / r.gt.eyeMidZ - 1)), fl_ipd: st(rows.filter(r => r.e.flI).map(r => r.e.flI / r.gt.eyeMidZ - 1)) };
  res.ipd3 = [...new Set(rows.map(r => r.o.ch))].map(c => [c, +rows.find(r => r.o.ch === c).gt.ipd3.toFixed(4)]);
  // 2. 手離鏡頭的距離
  res.hand = st(rows.filter(r => r.e.hand).map(r => r.e.hand * (tanA / tanT) / r.gt.palmZ - 1));
  res.handOwnPalm = st(rows.filter(r => r.e.hand).map(r => r.e.hand * (r.gt.palm3 / PALM) * (tanA / tanT) / r.gt.palmZ - 1));
  // 3. 手離頭（眼睛）多遠（公尺）：新方法＝頭距離 − 手距離；現在的方法＝跟「手剛出現時的大小」比（每一組的每個位置都輪流當剛出現的位置）
  const grp = new Map(); for (const r of rows) { const k = [r.o.ch, r.o.Dh, r.o.yaw, r.o.ks].join('|'); if (!grp.has(k)) grp.set(k, []); grp.get(k).push(r); }
  const errNew = { fd: [], fl: [] }, errCur = [], errCurFix = [], extNew = { fd: [], fl: [] }, extCur = [];
  const ext = d => Math.min(1, Math.max(0, (d - NEAR) / (REACH - NEAR)));
  for (const g of grp.values()) for (const t of g) { if (!t.e.hand) continue; const tru = t.gt.eyeMidZ - t.gt.palmZ;
    for (const k of ['fd', 'fl']) { const hd = k === 'fd' ? t.e.fd : t.e.flI; if (hd) { errNew[k].push(hd - t.e.hand - tru); extNew[k].push(ext(hd - t.e.hand) - ext(tru)); } }
    for (const s of g) { if (!s.e.hand) continue; const x = EXT0 + (D0 / ARM) * (1 - s.L / t.L), cur = NEAR + (REACH - NEAR) * x; errCur.push(cur - tru); extCur.push(Math.min(1, Math.max(0, x)) - ext(tru));
      if (s === t) errCurFix.push(cur - tru); } }
  res.handHead = { new_fd: st(errNew.fd), new_fl: st(errNew.fl), cur_allStarts: st(errCur), cur_sameStart: st(errCurFix) };
  res.ext = { new_fd: st(extNew.fd), new_fl: st(extNew.fl), cur_allStarts: st(extCur) };
  // 依頭的距離分開看（新方法 FD）
  res.byDh = {}; for (const Dh of [...new Set(rows.map(r => r.o.Dh))]) { const a = [], c = []; for (const g of grp.values()) for (const t of g) { if (t.o.Dh !== Dh || !t.e.hand) continue; const tru = t.gt.eyeMidZ - t.gt.palmZ; if (t.e.fd) a.push(t.e.fd - t.e.hand - tru); for (const s of g) if (s.e.hand) c.push(NEAR + (REACH - NEAR) * (EXT0 + (D0 / ARM) * (1 - s.L / t.L)) - tru); }
    res.byDh[Dh] = { new_fd_mae: st(a).mae, cur_mae: st(c).mae }; }
  res.byYaw = {}; for (const y of [...new Set(rows.map(r => r.o.yaw))]) res.byYaw[y] = { fd: st(rows.filter(r => r.o.yaw === y && r.e.fd).map(r => r.e.fd * (tanA / tanT) / r.gt.eyeMidZ - 1)), fl: st(rows.filter(r => r.o.yaw === y && r.e.flI).map(r => r.e.flI * (tanA / tanT) / r.gt.eyeMidZ - 1)) };
  out[path.basename(f)] = res;
  console.log('\n===== ' + path.basename(f) + '  vfov ' + D.vfov + '  張數 ' + rows.length + '  偵測到：臉FD ' + res.detect.fd + '、臉FL ' + res.detect.fl + '、手 ' + res.detect.hand);
  console.log('耗時(ms)', JSON.stringify(D.timeMs), '執行', JSON.stringify(D.delegates));
  console.log('頭距離 相對誤差（視角已知）', JSON.stringify(res.head));
  console.log('頭距離 相對誤差（假設 62°）', JSON.stringify(res.head_assumedFov));
  console.log('手距離 相對誤差', JSON.stringify(res.hand), ' 用真手掌長', JSON.stringify(res.handOwnPalm));
  console.log('手離眼睛 誤差（公尺）', JSON.stringify(res.handHead));
  console.log('伸直程度 0～1 誤差', JSON.stringify(res.ext));
  console.log('依頭距離', JSON.stringify(res.byDh)); console.log('依轉頭', JSON.stringify(res.byYaw)); console.log('人物瞳距', JSON.stringify(res.ipd3));
}
fs.writeFileSync(path.join(DIR, 'summary.json'), JSON.stringify(out, null, 1));
