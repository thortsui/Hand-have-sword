// 把 tests/direction-test.js 的 8 個手形結果（dir-0..7.json）整理成表，append 到 tests/direction-results.md
// 用法：node tests/direction-report.js <放 json 的資料夾> [遊戲版本]
const fs = require('fs'), path = require('path');
const dir = process.argv[2] || __dirname, ver = process.argv[3] || '?';
const R = [0, 1, 2, 3, 4, 5, 6, 7].map(i => path.join(dir, `dir-${i}.json`)).filter(f => fs.existsSync(f)).map(f => JSON.parse(fs.readFileSync(f, 'utf8')));
const med = a => { const s = a.filter(v => v != null).sort((x, y) => x - y); return s.length ? s[s.length >> 1] : '—'; }, mx = a => { const s = a.filter(v => v != null); return s.length ? Math.max(...s) : '—'; };
const group = (rows, key) => { const m = new Map(); for (const r of rows) { const k = key(r); if (!m.has(k)) m.set(k, []); m.get(k).push(r); } return m; };
const topWrong = (rows, f) => { const c = {}; for (const r of rows) { const w = f(r); if (w) c[w] = (c[w] || 0) + 1; } return Object.entries(c).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k, v]) => k + '×' + v).join('、') || '—'; };
let md = `\n## ${new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10)}（遊戲 ${ver}）方向判斷實驗：${R.length} 種手形\n\n標準答案＝3D 測試手真正的骨頭方向，換到遊戲畫面的座標（畫面右、上、朝鏡頭；畫面跟前鏡頭一樣左右鏡像）。「主要方向」＝右／左／上／下／朝鏡頭／遠離鏡頭裡最大的那個；「畫面 8 方向」只看畫面上的方向（45° 一格）。角度誤差＝中位／最差（度）。\n`;
// 1. 指向
const P = R.flatMap(r => r.point.map(x => ({ ...x, shape: r.shape })));
md += `\n### 1. 手指指的方向（射擊用：食指根 → 指尖）\n\n| 手勢 | 主要方向認對 | 畫面 8 方向認對 | 3D 角度誤差 | 畫面上角度誤差 | 沒偵測到 |\n|---|---|---|---|---|---|\n`;
for (const [pose, rows] of group(P, r => r.pose)) { const ok = rows.filter(r => r.game === r.truth).length, ok2 = rows.filter(r => r.g2 === r.t2).length, miss = rows.filter(r => r.err3 == null).length;
  md += `| ${pose} | ${ok}/${rows.length} | ${ok2}/${rows.length} | ${med(rows.map(r => r.err3))}／${mx(rows.map(r => r.err3))} | ${med(rows.map(r => r.err2))}／${mx(rows.map(r => r.err2))} | ${miss} |\n`; }
md += `\n各方向（3 種手勢 × ${R.length} 種手形合計）：\n\n| 手指方向 | 真的主要方向 | 主要方向認對 | 畫面 8 方向認對 | 3D 誤差 | 畫面誤差 | 認錯成 |\n|---|---|---|---|---|---|---|\n`;
for (const [an, rows] of group(P, r => r.an)) { const ok = rows.filter(r => r.game === r.truth).length, ok2 = rows.filter(r => r.g2 === r.t2).length;
  md += `| ${an} | ${topWrong(rows, r => r.truth).replace(/×\d+/g, '')} | ${ok}/${rows.length} | ${ok2}/${rows.length} | ${med(rows.map(r => r.err3))}／${mx(rows.map(r => r.err3))} | ${med(rows.map(r => r.err2))}／${mx(rows.map(r => r.err2))} | ${topWrong(rows, r => (r.game !== r.truth ? r.game : null))} |\n`; }
md += `\n各手形：` + [...group(P, r => r.shape)].map(([s, rows]) => `${s} ${rows.filter(r => r.game === r.truth).length}/${rows.length}`).join('、') + '\n';
// 2. 手掌
const A = R.flatMap(r => r.palm.map(x => ({ ...x, shape: r.shape })));
md += `\n### 2. 手掌朝向（手機模式：法線朝鏡頭那一側，判成手背就反過來；元素球浮在掌心這一面）\n\n| 手掌擺法 | 真的掌心朝 | 畫面左：主要方向認對 | 畫面左：誤差 | 畫面右：主要方向認對 | 畫面右：誤差 | 認錯成 |\n|---|---|---|---|---|---|---|\n`;
for (const [an, rows] of group(A, r => (r.entry ? r.entry + '：' : '') + r.an)) { const L = rows.filter(r => r.side === '畫面左'), Rr = rows.filter(r => r.side === '畫面右');
  md += `| ${an} | ${topWrong(rows, r => r.truth).replace(/×\d+/g, '')} | ${L.filter(r => r.game === r.truth).length}/${L.length} | ${med(L.map(r => r.err3))}／${mx(L.map(r => r.err3))} | ${Rr.filter(r => r.game === r.truth).length}/${Rr.length} | ${med(Rr.map(r => r.err3))}／${mx(Rr.map(r => r.err3))} | ${topWrong(rows, r => (r.game !== r.truth ? r.side + '→' + r.game : null))} |\n`; }
const slots = topWrong(A, r => r.side + '→槽' + r.slot); md += `\n手被分到的槽（槽 0＝當成左手、槽 1＝當成右手；測試手是右手）：${slots}\n`;
// 3. 揮動
const W = R.flatMap(r => r.swing.map(x => ({ ...x, shape: r.shape })));
md += `\n### 3. 揮動方向（拿著元素球揮出去：手機模式只看畫面上的方向；往鏡頭推另外判斷）\n\n| 手掌擺法 | 8 方向：有丟出去 | 方向認對（8 方向） | 畫面上角度誤差 | 往鏡頭推：認成朝鏡頭 | 認錯成 |\n|---|---|---|---|---|---|\n`;
for (const [on, rows] of group(W, r => r.orient)) { const sw = rows.filter(r => r.dir !== '往鏡頭推'), pu = rows.filter(r => r.dir === '往鏡頭推');
  md += `| ${on} | ${sw.filter(r => r.thrown).length}/${sw.length} | ${sw.filter(r => r.game === r.truth).length}/${sw.length} | ${med(sw.map(r => r.err2))}／${mx(sw.map(r => r.err2))} | ${pu.filter(r => r.game === '朝鏡頭').length}/${pu.length} | ${topWrong(rows, r => (r.game !== r.truth ? r.truth + '→' + r.game : null))} |\n`; }
md += `\n各揮動方向（4 種擺法 × ${R.length} 種手形）：` + [...group(W.filter(r => r.dir !== '往鏡頭推'), r => r.dir)].map(([d, rows]) => `${d} ${rows.filter(r => r.game === r.truth).length}/${rows.length}`).join('、') + '\n';
const SP = R.flatMap(r => (r.speed || []).map(x => ({ ...x, shape: r.shape })));
if (SP.length) { md += `
揮多遠、多快才會丟（掌心朝鏡頭；往左、往上、往右下 × ${R.length} 種手形；距離＝3D 測試手移動幾公尺，標準手長約 0.19）：

| 距離 | 幾格揮完（每秒 30 格） | 速度約 | 有丟出去 | 方向認對 | 畫面角度誤差 |
|---|---|---|---|---|---|
`;
  for (const [k, rows] of group(SP, r => r.L + '|' + r.n)) { const [L, n] = k.split('|').map(Number); md += `| ${L} 公尺 | ${n} 格 | ${(L / (n / 30)).toFixed(1)} 公尺／秒 | ${rows.filter(r => r.thrown).length}/${rows.length} | ${rows.filter(r => r.game === r.truth).length}/${rows.length} | ${med(rows.map(r => r.err2))}／${mx(rows.map(r => r.err2))} |
`; } }
const errs = R.flatMap(r => r.errors || []); if (errs.length) md += `\n頁面錯誤：${errs.slice(0, 3).join(' | ')}\n`;
const f = path.join(__dirname, 'direction-results.md'); if (!fs.existsSync(f)) fs.writeFileSync(f, '# 方向判斷實驗結果\n\n用 `node tests/direction-test.js`（每個手形一個）跑完後 `node tests/direction-report.js <資料夾>` 產生，每次加一段。\n');
fs.appendFileSync(f, md); console.log(md);
