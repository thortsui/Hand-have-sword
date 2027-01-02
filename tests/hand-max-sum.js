// tests/hand-max-bench.js 的結果整理：node tests/hand-max-sum.js <json…>（同一個設定的不同種子用逗號接起來）
const fs = require('fs'); const rows = [];
for (const a of process.argv.slice(2)) { const m = { n: 0, det: 0, good: 0, miss: 0, flip: 0, fl: 0, gap: 0, swN: 0, swD: 0, idsw: 0, ex: 0, exF: 0, fr: 0, ex0: 0, fr0: 0, ghost: [], re: [], first: [], ms: [] };
  for (const f of a.split(',')) { const J = JSON.parse(fs.readFileSync(f)); for (const s of J.res) { m.ms.push(s.ms); const P = s.ppl.map(() => ({ sl: -1, ps: null, in: false, first: -1, gone: -1, back: -1 })), none = s.ppl.every(q => !q.on);
    s.fr.forEach((F, t) => { const used = new Set(), prs = []; F.gt.forEach((g, i) => F.sl.forEach((h, j) => { const d = Math.hypot(h[1] - g[0], h[2] - g[1]); if (d < g[2] * 1.1 + (g[4] ? 60 : 0)) prs.push([d, i, j]); })); prs.sort((a, b) => a[0] - b[0]); const hit = {}; for (const [, i, j] of prs) if (!(i in hit) && !used.has(j) && s.ppl[i].on) { hit[i] = F.sl[j]; used.add(j); }
      if (t >= 12) { m.fr++; if (none) m.fr0++; }
      s.ppl.forEach((q, i) => { if (!q.on) return; const g = F.gt[i], h = hit[i], p = P[i];
        if (!g[3]) { if (h) p.gone = t - q.hide + 1; return; }   // 手收起來了還看得到＝殘影（不算在多手裡）
        if (h && p.first < 0) p.first = t; if (t >= q.hide + 15 && h && p.back < 0) p.back = t - q.hide - 15;
        if (t < 12 || (t >= q.hide && t < q.hide + 25)) { if (h) { p.sl = h[0]; p.ps = h[3]; } p.in = !!h; return; }
        m.n++; if (g[4]) m.swN++; if (h) { m.det++; if (g[4]) m.swD++; if (h[3] === q.pose) m.good++; if (p.ps != null) { m.fl++; if (h[3] !== p.ps) m.flip++; } if (p.sl >= 0 && p.sl !== h[0]) m.idsw++; p.sl = h[0]; p.ps = h[3]; } else if (p.in) m.gap++; p.in = !!h; });
      if (t >= 12) { const e = F.sl.length - used.size; m.ex += e; if (e) m.exF++; if (none) m.ex0 += e; } });
    s.ppl.forEach((q, i) => { if (q.on) { const p = P[i]; m.ghost.push(Math.max(0, p.gone)); m.first.push(p.first < 0 ? 999 : p.first); m.re.push(p.back < 0 ? 999 : p.back); } }); } }
  const md = a => a.slice().sort((x, y) => x - y)[a.length >> 1], pc = (a, b) => +(100 * a / (b || 1)).toFixed(2), q9 = a => a.slice().sort((x, y) => x - y)[Math.floor(a.length * 0.9)];
  rows.push({ 檔: a.split(',')[0].replace(/.*\//, '').replace('.json', ''), 手格數: m.n, '看得到%': pc(m.det, m.n), '揮動時%': pc(m.swD, m.swN), '斷掉次/百格': pc(m.gap, m.n), '認對%(全)': pc(m.good, m.n), '認對%(有手)': pc(m.good, m.det), '切換/百格': pc(m.flip, m.fl), 換槽: m.idsw, '假手/格': +(m.ex / m.fr).toFixed(3), '有假手%': pc(m.exF, m.fr), '0手段假手/格': +(m.ex0 / m.fr0).toFixed(3), 殘影格: md(m.ghost) + '/' + q9(m.ghost), 重現格: md(m.re) + '/' + q9(m.re), 初現格: md(m.first) + '/' + q9(m.first), ms: +md(m.ms).toFixed(1) }); }
console.table ? rows.forEach(r => console.log(JSON.stringify(r))) : 0;
