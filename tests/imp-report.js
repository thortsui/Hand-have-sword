// 合併「不完全姿勢」測試（run-hand-variants.js 用 IMP＋SHAPE＋OUTJSON 跑出來的 JSON）→ markdown 表，附在 tests/hand-variants-results.md
// 用法：node tests/imp-report.js <資料夾A> <名稱A> [<資料夾B> <名稱B>]
const fs = require('fs'), path = require('path');
const sets = []; for (let i = 2; i < process.argv.length; i += 2) { const d = process.argv[i]; sets.push({ name: process.argv[i + 1], R: fs.readdirSync(d).filter(f => f.endsWith('.json')).map(f => JSON.parse(fs.readFileSync(path.join(d, f), 'utf8'))) }); }
const NAME = { open: '張開', fist: '握拳', sword: '火訣（劍指）', point: '比一', four: '四', three: '三', rock: '雷訣（搖滾）', thumb: '風訣（讚）' };
const LV = u => (+u === 0 ? '完整' : `不完全 ${Math.round(u * 100)}%`);
let md = `\n## ${new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10)} 不完全姿勢測試（8 種手形 × 8 個角度 × 8 種手勢）\n\n「不完全 25%」＝伸直的手指往彎的方向偏 25%、握起來的手指只握到 75%、拇指往中間偏 25%；40% 同理（在規則邊緣）。\n\n`;
const agg = R => { const lv = {}, pose = {}, wrong = {}; for (const x of R) for (const r of x.res) { for (const [u, v] of Object.entries(r.imp)) { const a = lv[u] || (lv[u] = { ok: 0, tot: 0, miss: 0 }); a.ok += v.ok; a.tot += v.tot; a.miss += v.miss; }
  for (const [k, v] of Object.entries(r.pose)) { const a = pose[k] || (pose[k] = { ok: 0, tot: 0 }); a.ok += v.ok; a.tot += v.tot; } for (const [k, v] of Object.entries(r.wrong)) wrong[k] = (wrong[k] || 0) + v; } return { lv, pose, wrong }; };
const A = sets.map(s => ({ ...s, ...agg(s.R) }));
const lvs = Object.keys(A[0].lv).sort((a, b) => a - b);
md += `| 姿勢 | ${A.map(a => a.name).join(' | ')} |\n|---|${A.map(() => '---').join('|')}|\n`;
for (const u of lvs) md += `| ${LV(u)} | ${A.map(a => `${a.lv[u].ok}/${a.lv[u].tot}（沒偵測到 ${a.lv[u].miss}）`).join(' | ')} |\n`;
md += `\n各手勢（認對／總數）：\n\n| 手勢 | ${A.flatMap(a => lvs.map(u => `${a.name} ${LV(u)}`)).join(' | ')} |\n|---|${A.flatMap(() => lvs.map(() => '---')).join('|')}|\n`;
for (const p of Object.keys(NAME)) md += `| ${NAME[p]} | ${A.flatMap(a => lvs.map(u => { const v = a.pose[p + '@' + u]; return v ? `${v.ok}/${v.tot}` : '—'; })).join(' | ')} |\n`;
for (const a of A) md += `\n${a.name} 認錯最多的：` + (Object.entries(a.wrong).sort((x, y) => y[1] - x[1]).slice(0, 8).map(([k, v]) => k + '×' + v).join('、') || '—') + '\n';
const f = path.join(__dirname, 'hand-variants-results.md'); fs.appendFileSync(f, md); console.log(md);
