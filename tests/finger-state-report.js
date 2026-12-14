// 讀 tests/finger-state-test.js 的結果（一個或多個 .jsonl），算每根手指正確率、32 種組合的混淆矩陣、各角度／距離／左右手／手形分開的成績
// 用法：node tests/finger-state-report.js 結果1.jsonl [結果2.jsonl …] [--csv 混淆矩陣.csv]
// 判斷規則（跟遊戲一樣）：F5 ≥ 0.5 算伸直。另外算「不確定就不判」：F5 落在 0.3～0.7 之間的手指當作不確定（那一題不算手勢），看剩下的準不準。
const fs = require('fs');
const args = process.argv.slice(2), csvAt = args.indexOf('--csv'), CSV = csvAt >= 0 ? args[csvAt + 1] : null;
const files = args.filter((a, i) => csvAt < 0 || (i !== csvAt && i !== csvAt + 1));
const R = []; for (const f of files) for (const l of fs.readFileSync(f, 'utf8').split('\n')) if (l.trim()) R.push(JSON.parse(l));
const FN = ['拇指', '食指', '中指', '無名指', '小指'], pct = (a, b) => (b ? (100 * a / b).toFixed(1) + '%' : '—');
const code = bits => bits.map(b => (b ? '1' : '0')).join(''), toBits = f5 => f5.map(v => (v >= 0.5 ? 1 : 0));
const LO = 0.3, HI = 0.7;
function stats(rows) {
  const s = { n: rows.length, det: 0, fin: [0, 0, 0, 0, 0], finTP: [0, 0, 0, 0, 0], finTN: [0, 0, 0, 0, 0], finP: [0, 0, 0, 0, 0], finN: [0, 0, 0, 0, 0], combo: 0, stable: 0, sure: 0, sureOk: 0 };
  for (const r of rows) {
    if (!r.last || !r.last.f5) continue; s.det++;
    const p = toBits(r.last.f5);
    p.forEach((v, j) => { const t = r.bits[j]; if (v === t) s.fin[j]++; if (t) { s.finP[j]++; if (v) s.finTP[j]++; } else { s.finN[j]++; if (!v) s.finTN[j]++; } });
    if (code(p) === code(r.bits)) s.combo++;
    if (r.f5s.every(f => f && code(toBits(f)) === code(r.bits))) s.stable++;
    if (r.last.f5.every(v => v <= LO || v >= HI)) { s.sure++; if (code(p) === code(r.bits)) s.sureOk++; }
  }
  return s;
}
const s = stats(R);
let md = `資料：${R.length} 題（${files.length} 個檔），遊戲版本 ${[...new Set(R.map(r => r.ver))].join('、')}。偵測到手 ${s.det}/${s.n}（${pct(s.det, s.n)}）；以下正確率都只算偵測到手的。\n\n`;
md += '### 每根手指（F5 ≥ 0.5 算伸直）\n\n| 手指 | 正確率 | 伸直認成伸直 | 彎曲認成彎曲 |\n|---|---|---|---|\n';
FN.forEach((n, j) => { md += `| ${n} | ${pct(s.fin[j], s.det)} | ${pct(s.finTP[j], s.finP[j])} | ${pct(s.finTN[j], s.finN[j])} |\n`; });
md += `\n### 五指組合（32 種）\n\n- 五根全對：${s.combo}/${s.det}（${pct(s.combo, s.det)}）\n- 最後 4 張畫面都全對（穩定）：${s.stable}/${s.det}（${pct(s.stable, s.det)}）\n- 「不確定就不判」（任何一指 F5 在 ${LO}～${HI}）：有判 ${s.sure}/${s.det}（${pct(s.sure, s.det)}），有判的裡面全對 ${pct(s.sureOk, s.sure)}\n\n`;
const by = (key, title) => {
  const g = {}; for (const r of R) (g[r[key]] = g[r[key]] || []).push(r);
  if (Object.keys(g).length < 2) return '';
  let t = `### 依${title}\n\n| ${title} | 題數 | 偵測到 | ${FN.join(' | ')} | 組合全對 | 穩定 |\n|${'---|'.repeat(FN.length + 5)}\n`;
  for (const [k, rows] of Object.entries(g)) { const q = stats(rows); t += `| ${k} | ${q.n} | ${pct(q.det, q.n)} | ${q.fin.map(v => pct(v, q.det)).join(' | ')} | ${pct(q.combo, q.det)} | ${pct(q.stable, q.det)} |\n`; }
  return t + '\n';
};
md += by('imp', '不完全程度（0＝完整）') + by('hand', '左右手（R 右、L 左）') + by('ang', '角度') + by('dist', '距離') + by('shape', '手形');
// 每種組合（只算完整姿勢 imp=0）：對幾題、最常認成什麼
const full = R.filter(r => !r.imp && r.last && r.last.f5), M = {};
for (const r of full) { const t = code(r.bits), p = code(toBits(r.last.f5)); (M[t] = M[t] || {})[p] = (M[t][p] || 0) + 1; }
md += '### 32 種組合（完整姿勢；順序 拇食中無小，1＝伸直）\n\n| 組合 | 全對 | 認錯最多的（認成 × 次數） |\n|---|---|---|\n';
const keys = [...Array(32).keys()].map(k => [16, 8, 4, 2, 1].map(m => (k & m ? '1' : '0')).join(''));
const comboAcc = [];
for (const k of keys) { const row = M[k]; if (!row) continue; const tot = Object.values(row).reduce((a, b) => a + b, 0), ok = row[k] || 0; comboAcc.push([k, ok / tot]);
  md += `| ${k} | ${ok}/${tot}（${pct(ok, tot)}） | ${Object.entries(row).filter(([p]) => p !== k).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([p, c]) => p + '×' + c).join('、') || '—'} |\n`; }
// 真人做得到的組合：無名指跟中指、小指被肌腱連著，「無名指跟中指、小指都不一樣」（只伸無名指、無名指單獨彎）一般人很難做 → 另外算
const feas = k => !(k[3] !== k[2] && k[3] !== k[4]);
{ const fr = full.filter(r => feas(code(r.bits))), q = stats(fr); md += `
真人做得到的 ${keys.filter(feas).length} 種組合（去掉無名指單獨伸／單獨彎）：五指全對 ${pct(q.combo, q.det)}、穩定 ${pct(q.stable, q.det)}；每根手指 ${FN.map((n, j) => n + ' ' + pct(q.fin[j], q.det)).join('、')}
`; }
const good = comboAcc.filter(([, a]) => a >= 0.9).map(([k]) => k);
md += `\n組合正確率 ≥ 90% 的有 ${good.length} 種：${good.join('、') || '無'}\n`;
// 門檻掃描（看換門檻能不能變好；同一批資料上調，偏樂觀）
md += '\n### 換門檻能不能更好（每根手指自己找最好的 F5 門檻；同一批資料上找，數字偏樂觀）\n\n| 手指 | 0.5 的正確率 | 最好的門檻 | 最好的正確率 |\n|---|---|---|---|\n';
const det = R.filter(r => r.last && r.last.f5);
FN.forEach((n, j) => { let best = [0.5, 0]; for (let th = 0.05; th < 1; th += 0.05) { const ok = det.filter(r => (r.last.f5[j] >= th ? 1 : 0) === r.bits[j]).length; if (ok > best[1]) best = [th, ok]; }
  md += `| ${n} | ${pct(s.fin[j], s.det)} | ${best[0].toFixed(2)} | ${pct(best[1], det.length)} |\n`; });
console.log(md);
if (CSV) { let c = '真實\\認成,' + keys.join(',') + '\n'; for (const k of keys) c += k + ',' + keys.map(p => (M[k] && M[k][p]) || 0).join(',') + '\n'; fs.writeFileSync(CSV, '﻿' + c); console.log('WROTE ' + CSV); }
