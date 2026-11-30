async (page) => {
  // 用法：在專案資料夾開 http 伺服器（例如 python -m http.server 8799），再用 Playwright 跑這段
  await page.goto('http://localhost:8799/tests/hand-rig.html?' + Date.now()); await page.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 90000 });
  const out = {};
  // 1. 單一手勢＋隨機轉手（每種 8 次）：只測招式有用到的手勢
  out.static = await page.evaluate(() => {
    const S = document.getElementById('game').contentWindow.__sim, used = new Set(S.skills().flatMap(x => x.seq));
    const o = {}; setSeed(11); let ok = 0, tot = 0;
    for (const n of Object.keys(POSES).filter(n => used.has(n))) { const got = [];
      for (let k = 0; k < 8; k++) { resetGame(); const L = runSeq([n]); const tail = L.slice(-14, -10); const m = {}; tail.forEach(x => m[x] = (m[x] || 0) + 1); got.push(Object.entries(m).sort((a, b) => b[1] - a[1])[0][0]); }
      const g = got.filter(x => x === n).length; ok += g; tot += 8; if (g < 8) o[n] = g + '/8 ' + got.join(' '); }
    o['合計'] = ok + '/' + tot; return o;
  });
  // 2. 每招 2 次：不標準銜接＋亂轉。分組：0~4 各元素單一招、5 終極、6~10 單手多重元素（依第一個起手式分組）
  const groups = {};
  for (let gi = 0; gi < 11; gi++) {
    groups[gi] = await page.evaluate((gi) => {
      const S = document.getElementById('game').contentWindow.__sim; const sk = S.skills(); const o = {};
      const START = sk.filter(x => !x.multiEl && x.kind === 'orb' && x.seq.length === 2).map(x => x.seq[0]);   // 各系「起手式→張開＝球」
      const list = gi < 5 ? sk.filter(x => !x.multiEl && x.kind !== 'ult' && x.seq[0] === START[gi]) : gi === 5 ? sk.filter(x => x.kind === 'ult') : sk.filter(x => x.multiEl && x.seq[0] === START[gi - 6]);
      setSeed(100 + gi);
      for (const s of list) { const key = s.name + '(' + s.seq.join('>') + ')', res = []; for (let k = 0; k < 2; k++) { resetGame(); runSeq(s.seq); const c = casts(); res.push(c.length === 1 && c[0] === s.name ? 'ok' : (c.join('+') || '沒發動')); } o[key] = res; }
      return o;
    }, gi);
  }
  const sum = (G) => { let ok = 0, wrong = 0, miss = 0; const bad = {};
    for (const o of G) for (const [k, v] of Object.entries(o)) { for (const r of v) { if (r === 'ok') ok++; else if (r === '沒發動') miss++; else wrong++; } if (v.some(r => r !== 'ok')) bad[k] = v.join(' | '); }
    return { 成功: ok, 發錯招: wrong, 沒發動: miss, 共: ok + wrong + miss, bad }; };
  out.byEl = [0, 1, 2, 3, 4].map(g => { const r = sum([groups[g]]); return r.成功 + '/' + r.共; }).join(' ');
  out.single = sum([0, 1, 2, 3, 4, 5].map(g => groups[g]));
  out.multi = sum([6, 7, 8, 9, 10].map(g => groups[g]));
  // 3. 只是放鬆、隨便動（不比任何招式）會不會誤觸
  out.idle = await page.evaluate(() => { setSeed(999); let n = 0; const c = [];
    for (let k = 0; k < 6; k++) { resetGame(); runSeq(['open', 'fist', 'open', 'three', 'open', 'point', 'open']); const x = casts(); n += x.length; if (x.length) c.push(x.join('+')); }
    return '隨便動 6 次：誤發動 ' + n + ' 次 ' + c.join(' ; '); });
  return JSON.stringify(out, null, 1);
}
