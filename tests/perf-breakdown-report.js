// 把 docs/experiments/perf_breakdown/data/*.json 整理成表格（Markdown）→ docs/experiments/perf_breakdown/TABLES.md
// 用法：node tests/perf-breakdown-report.js [low|high]（哪一張顯示卡的資料，預設 low＝內顯）
const fs = require('fs'), path = require('path');
const DIR = path.join(__dirname, '../docs/experiments/perf_breakdown'), DATA = path.join(DIR, 'data'), GPU = process.argv[2] || 'low';
const rd = n => { try { return JSON.parse(fs.readFileSync(path.join(DATA, n + '.json'), 'utf8')); } catch (e) { return null; } };
const f2 = v => (v == null || isNaN(v) ? '—' : (+v).toFixed(v >= 10 ? 1 : 2)), pc = v => (v == null || isNaN(v) ? '—' : (v * 100).toFixed(v < 0.0095 ? 2 : 1) + '%');
// 項目分組：[名稱, 吃什麼資源, 哪些函式的「自己的時間」（不含它呼叫的其他有包的函式）]
const GROUPS = [
  ['手部辨識：主執行緒這一端（送圖 wkSend、收結果、關節轉換、骨骼修正小模型、分左右手）', 'CPU-JS（主執行緒）', ['detectPhone', 'wkSend', 'handsFromResult', 'hfFix', 'assignSlots', 'promotePair', 'detSource', 'detShrink', 'gloveStep', 'roiPass', 'fitOrtho', 'detPause']],
  ['臉部偵測（森林，headTick）', 'CPU-wasm（主執行緒）＋讀回像素', ['headTick', 'headPush']],
  ['手勢判定與平滑（debounce、smoothHands、tickState、classify、tickFire 的狀態機）', 'CPU-JS', ['debounceHands', 'smoothHands', 'tickState', 'classify', 'tickFire']],
  ['3D 手模型（updateVrHands、vrhPose、骨架矩陣 Skeleton.update）', 'CPU-JS', ['updateVrHands', 'vrhPose', 'Skeleton.update']],
  ['骨骼點線（updateDots）', 'CPU-JS', ['updateDots']],
  ['手背遮擋（updateOcc、updatePatch）', 'CPU-JS', ['updateOcc', 'updatePatch']],
  ['森林場景每格更新（vrTick、區域、陀螺儀、魔法書、技能光）', 'CPU-JS', ['vrTick', 'vrAreaTick', 'gyroTick', 'storyTick', 'shadowLights', 'bookTick']],
  ['怪物邏輯與動畫（tickMon、vrMon、血條、AnimationMixer）', 'CPU-JS', ['tickMon', 'vrMon', 'tickMonP', 'monBarTick', 'monBurnTick', 'monHudTick', 'newbieTick', 'sbTick', 'AnimationMixer.update']],
  ['特效更新（animFire：球、飛行、爆炸、粒子、拖尾；tickFx3d）', 'CPU-JS＋記憶體配置', ['animFire', 'tickFx3d', 'trail', 'emit', 'boom', 'tickEnch', 'tickDuo', 'satUpd', 'tetherRing']],
  ['法陣／封印／架式（tickPalmSeals、tickDomes、tickStance）', 'CPU-JS', ['tickPalmSeals', 'tickDomes', 'tickStance']],
  ['光（tickLits、fxLit）', 'CPU-JS', ['tickLits', 'fxLit']],
  ['HUD 文字與介面（hudText、drawHud、hudFollow、pauseUi）', 'CPU-JS＋DOM', ['hudText', 'drawHud', 'hudFollow', 'pauseUi']],
  ['劍、聲音、自動降級、預熱背景、鏡頭框（updateSwordVisual、updateHum、perfTick、fxWarmBg、camFit）', 'CPU-JS', ['updateSwordVisual', 'updateHum', 'perfTick', 'fxWarmBg', 'camFit', 'camFitUndo']],
  ['畫森林場景：three.js 送繪圖指令（render 森林那一次，含剔除、排序、uniform）', 'CPU-JS → GPU 指令', ['render:forest']],
  ['畫手／特效／怪物疊加層：three.js 送繪圖指令（鏡頭模式＝唯一的一次 render）', 'CPU-JS → GPU 指令', ['render:main', 'render:other']],
  ['陰影貼圖（shadowMap.render）', 'CPU-JS → GPU 指令', ['shadowMap.render']],
];
const selfOf = (m, keys) => keys.reduce((a, k) => a + ((m.items[k] && m.items[k].self) || 0), 0);
function stateTable(D, label, thrs) {
  const R = thrs.map(t => D.runs.find(r => r.label === label && r.thr === t)); if (!R[0]) return '';
  const m1 = R[0], det = m1.state.msW * m1.detHz / m1.fps, gpu = m1.gpuTotal.med, all = m1.total.mean + gpu + det;
  let s = `\n#### ${label}（${D.q === 'low' ? '建模低' : '建模高'}／${D.fq === 'low' ? '特效低' : '特效高'}）\n\n`;
  s += `畫面 ${m1.fps.toFixed(1)} fps（每格間隔中位數 ${f2(m1.period.med)} ms、P95 ${f2(m1.period.p95)} ms）｜畫布 ${m1.state.cw}×${m1.state.ch}（pixelRatio ${m1.state.dpr}）｜draw call ${m1.calls}、三角形 ${m1.tris}｜著色器程式 ${m1.state.progs}、貼圖 ${m1.state.tex}、幾何 ${m1.state.geo}｜辨識 ${m1.detHz}/秒、每次 ${f2(m1.state.msW)} ms（其中模型推論 ${f2(m1.state.msR)} ms）\n\n`;
  s += `| 項目 | 每格毫秒（CPU ×1） | ${thrs.length > 1 ? '每格毫秒（主執行緒 CPU ×' + thrs[1] + ' 降速） | ' : ''}佔「每格總成本」 | 主要吃的資源 | 怎麼量 |\n|---|---|${thrs.length > 1 ? '---|' : ''}---|---|---|\n`;
  const row = (n, v1, v2, res, how) => { s += `| ${n} | ${f2(v1)} | ${thrs.length > 1 ? f2(v2) + ' | ' : ''}${pc(v1 / all)} | ${res} | ${how} |\n`; };
  row('**手部辨識：Worker 裡的 MediaPipe（送圖→推論→結果；攤到每格＝每次毫秒 × 每秒次數 ÷ 畫面 fps）**', det, R[1] ? R[1].state.msW * R[1].detHz / R[1].fps : null, 'GPU（推論）＋CPU-wasm（Worker）＋GPU 讀回', '實測：遊戲自己記的 WK.msW、WK.det');
  row('**GPU 畫 3D 畫面（森林＋疊加層全部）**', gpu, R[1] ? R[1].gpuTotal.med : null, 'GPU 繪製', '實測：EXT_disjoint_timer_query_webgl2 包住 renderer.render，中位數');
  let acc = 0; const rows = [];
  for (const [n, res, keys] of GROUPS) { const v = selfOf(m1, keys); acc += v; if (v < 0.002 && !(R[1] && selfOf(R[1], keys) > 0.01)) continue; rows.push([n, v, R[1] ? selfOf(R[1], keys) : null, res]); }
  rows.sort((a, b) => b[1] - a[1]); for (const r of rows) row(r[0], r[1], r[2], r[3], '實測：包函式計時（自己的時間）');
  let acc2 = 0; if (R[1]) for (const [, , keys] of GROUPS) acc2 += selfOf(R[1], keys);
  row('其他（主迴圈裡沒包到的：寫 #phoneHud 文字、各種判斷）', m1.total.mean - acc, R[1] ? R[1].total.mean - acc2 : null, 'CPU-JS＋DOM', '實測：整格 − 上面各項');
  s += `| **主執行緒整格合計** | **${f2(m1.total.mean)}**（P95 ${f2(m1.total.p95)}、最大 ${f2(m1.total.max)}） | ${thrs.length > 1 ? (R[1] ? `**${f2(R[1].total.mean)}**（P95 ${f2(R[1].total.p95)}）` : '—') + ' | ' : ''}${pc(m1.total.mean / all)} | CPU-JS | 實測：pauseUi 開始 → 最後一次 render 結束 |\n`;
  s += `| **每格總成本（主執行緒＋GPU 畫面＋攤到每格的辨識）** | **${f2(all)}** | ${thrs.length > 1 ? '— | ' : ''}100% | | |\n`;
  s += `\n另外（不在主迴圈裡）：版面配置 layout ${f2(m1.cdp.layout)} ms／格（${m1.cdp.layoutCount} 次／格）、樣式重算 ${f2(m1.cdp.style)} ms／格（${m1.cdp.styleCount} 次／格）｜JS 記憶體配置約 ${f2(m1.allocMBps)} MB／秒｜createImageBitmap 每次 ${f2(m1.ib.done)} ms（P95 ${f2(m1.ib.doneP95)}）｜各行程吃的 CPU（一顆核心＝100%）：網頁＋Worker ${m1.proc.renderer}%、顯示卡行程 ${m1.proc.GPU}%、鏡頭擷取 ${m1.proc['video_capture.mojom.VideoCaptureService'] ?? '—'}%\n`;
  return s;
}
function matrixSummary(mode) {
  let s = `| 建模／特效 | 狀態 | 主執行緒整格 ms（×1） | 主執行緒整格 ms（×4） | GPU 畫面 ms（中位／P95） | draw call | 三角形 | 畫面 fps（×1／×4） | 辨識 次／秒 | 辨識 每次 ms | 每格總成本 ms | 辨識佔比 |\n|---|---|---|---|---|---|---|---|---|---|---|---|\n`;
  for (const q of ['low', 'high']) for (const fq of ['low', 'high']) { const D = rd(`matrix_${mode}_${q}-${fq}_${GPU}`); if (!D) continue;
    for (const lb of [...new Set(D.runs.map(r => r.label))]) { const a = D.runs.find(r => r.label === lb && r.thr === 1), b = D.runs.find(r => r.label === lb && r.thr !== 1); if (!a) continue; const det = a.state.msW * a.detHz / a.fps, all = a.total.mean + a.gpuTotal.med + det;
      s += `| ${q === 'low' ? '低' : '高'}／${fq === 'low' ? '低' : '高'} | ${lb} | ${f2(a.total.mean)}（P95 ${f2(a.total.p95)}） | ${b ? f2(b.total.mean) + '（P95 ' + f2(b.total.p95) + '）' : '—'} | ${f2(a.gpuTotal.med)}／${f2(a.gpuTotal.p95)} | ${a.calls} | ${a.tris} | ${a.fps.toFixed(0)}／${b ? b.fps.toFixed(0) : '—'} | ${a.detHz} | ${f2(a.state.msW)} | ${f2(all)} | ${pc(det / all)} |\n`; } }
  return s;
}
function ablTable(mode, q, fq) {
  const D = rd(`ablate_${mode}_${q}-${fq}_${GPU}`); if (!D) return '';
  const base = D.rows.find(r => r.label === 'C 基準（辨識凍結）'), base2 = D.rows.find(r => r.label === 'C 基準（辨識凍結）再量一次');
  let s = `\n#### ${mode === 'cam' ? '鏡頭模式' : '森林模式'}　建模${q === 'low' ? '低' : '高'}／特效${fq === 'low' ? '低' : '高'}（狀態：${mode === 'forest' ? '5 隻怪＋' : ''}手上拿火球；畫布 ${base.cw}×${base.ch}）\n\n`;
  s += `| 條件 | GPU 畫面 ms（中位） | 少了多少 GPU ms | 佔 GPU 畫面 | 主執行緒整格 ms | 少了多少 CPU ms | draw call | 三角形 | 辨識 次／秒、每次 ms | 顯示卡行程 CPU% |\n|---|---|---|---|---|---|---|---|---|---|\n`;
  for (const r of D.rows) { const c = r.label.startsWith('C−'); s += `| ${r.label} | ${f2(r.gpuMed)} | ${c ? f2(base.gpuMed - r.gpuMed) : ''} | ${c ? pc((base.gpuMed - r.gpuMed) / base.gpuMed) : ''} | ${f2(r.total)} | ${c ? f2(base.total - r.total) : ''} | ${r.calls} | ${r.tris} | ${r.detHz}、${f2(r.msW)} | ${r.procGPU} |\n`; }
  if (base2) s += `\n基準前後兩次差：GPU ${f2(Math.abs(base.gpuMed - base2.gpuMed))} ms、主執行緒 ${f2(Math.abs(base.total - base2.total))} ms（小於這個差距的項目＝量不出來）。\n`;
  return s;
}
function startupTable() {
  let s = '';
  for (const f of fs.readdirSync(DATA).filter(n => n.startsWith('startup_') && n.includes('_' + GPU + '_')).sort()) { const D = rd(f.replace('.json', '')); if (!D) continue;
    s += `\n#### ${D.mode === 'cam' ? '鏡頭模式' : '森林模式'}　建模${D.q === 'low' ? '低' : '高'}／特效${D.fq === 'low' ? '低' : '高'}　主執行緒 CPU ×${D.thr}\n\n按下按鈕 → 量測結束共 ${D.總共ms} ms。選單畫面時：辨識器${D.選單時.lm ? '已建好' : '還沒建'}、模型${D.選單時.mp ? '已下載' : '還沒下載'}。\n\n| 階段（從按下按鈕起算） | 毫秒 |\n|---|---|\n`;
    for (const [k, v] of Object.entries(D.階段ms)) s += `| ${k} | ${v} |\n`;
    s += `\n超過 50 ms 的長工作（畫面卡住）：${D.長工作.次數} 次、合計 ${D.長工作.合計ms} ms、最長 ${D.長工作.最長ms} ms。\n\n| 函式 | 呼叫次數 | 同步時間合計 ms（卡主執行緒） | 最長一次 ms | 非同步完成 ms |\n|---|---|---|---|---|\n`;
    for (const [k, v] of Object.entries(D.函式).sort((a, b) => b[1].sync - a[1].sync)) if (v.sync >= 1 || v.done >= 50) s += `| ${k} | ${v.n} | ${v.sync} | ${v.maxSync} | ${v.done || ''} |\n`;
    const W = D.結束時.warm; if (W) s += `\n預熱（fxWarm）：${W.n} 項、${W.obj} 個物件、新編 ${W.prog} 支著色器、遮罩 ${W.ms} ms、背景再 ${W.bg} ms、最長一段 ${W.max} ms（${W.maxAt}）。結束時著色器程式 ${D.結束時.progs} 支、貼圖 ${D.結束時.tex} 張、幾何 ${D.結束時.geo} 個。\n`;
    s += `\n| 下載（本機伺服器，時間不代表網路） | 檔案數 | 合計 KB | 最大的檔 |\n|---|---|---|---|\n`;
    for (const [k, v] of Object.entries(D.下載).sort((a, b) => b[1].kb - a[1].kb)) if (v.kb >= 5) s += `| ${k} | ${v.n} | ${v.kb} | ${v.big}（${v.bigKb} KB） |\n`;
  }
  return s;
}
function mpTable() { let s = ''; for (const f of fs.readdirSync(DATA).filter(n => n.startsWith('mp_')).sort()) { const D = rd(f.replace('.json', ''));
  s += `\n#### ${D.gpu}　主執行緒 CPU ×${D.thr}　每種 ${D.N} 次（假鏡頭 ${D.video.join('×')}）\n\n| 設定 | 每次 ms（中位） | P95 | 最快 | 來源準備 ms | 建立 ms | 第一次 ms（含編譯） |\n|---|---|---|---|---|---|---|\n`;
  for (const r of D.rows) s += r.err ? `| ${r.name} | 失敗：${r.err.slice(0, 60)} | | | | | |\n` : `| ${r.name} | ${r.med} | ${r.p95} | ${r.min} | ${r.來源準備ms ?? ''} | ${r.建立ms ?? ''} | ${r.第一次ms ?? ''} |\n`; } return s; }
let out = `# 效能分項：數字表（自動產生，資料在 data/；顯示卡＝${GPU === 'low' ? 'Intel Iris Xe 內顯' : 'RTX 4060 獨顯'}）\n\n產生方式：\`node tests/perf-breakdown-report.js ${GPU}\`。說明、結論見 REPORT.md。\n`;
for (const [mode, name, st] of [['cam', '鏡頭模式', ['沒有拿球', '手上拿火球', '飛行的球＋爆炸']], ['forest', '森林模式', ['沒有拿球', '手上拿火球', '5 隻怪、沒有拿球', '5 隻怪＋手上拿火球', '5 隻怪＋飛行的球＋爆炸']]]) {
  out += `\n## ${name}\n\n### 各畫質 × 各狀態總表\n\n` + matrixSummary(mode) + `\n### 分項表\n`;
  for (const [q, fq] of [['low', 'low'], ['low', 'high'], ['high', 'low'], ['high', 'high']]) { const D = rd(`matrix_${mode}_${q}-${fq}_${GPU}`); if (!D) continue; const thrs = [...new Set(D.runs.map(r => r.thr))]; for (const lb of st) out += stateTable(D, lb, thrs); }
  out += `\n### 拿掉法（GPU 分項）\n`; for (const [q, fq] of [['low', 'low'], ['high', 'high'], ['low', 'high'], ['high', 'low']]) out += ablTable(mode, q, fq);
}
out += `\n## 啟動階段\n` + startupTable() + `\n## 手部辨識單獨拆開（MediaPipe）\n` + mpTable();
fs.writeFileSync(path.join(DIR, GPU === 'low' ? 'TABLES.md' : `TABLES_${GPU}.md`), out); console.log('寫好', out.length, '字');
