async (page) => {
  await page.goto('http://localhost:8799/tests/hand-rig.html?' + Date.now()); await page.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 90000 });
  const out = {};
  // 1. 單一手勢＋隨機轉手（每種 8 次）＋放鬆的手不該被認成起手式
  out.static = await page.evaluate(() => {
    const o = {}; setSeed(11); let ok = 0, tot = 0;
    for (const n of Object.keys(POSES)) { const got = [];
      for (let k = 0; k < 8; k++) { resetGame(); const L = runSeq([n]); const tail = L.slice(-14, -10); const m = {}; tail.forEach(x => m[x] = (m[x] || 0) + 1); got.push(Object.entries(m).sort((a, b) => b[1] - a[1])[0][0]); }
      const g = got.filter(x => x === n).length; ok += g; tot += 8; if (g < 8) o[n] = g + '/8 ' + got.join(' '); }
    o['合計'] = ok + '/' + tot; return o;
  });
  // 2. 每招 2 次：不標準銜接＋亂轉
  const all = {};
  for (let el = 0; el < 6; el++) {
    Object.assign(all, await page.evaluate((el) => {
      const S = document.getElementById('game').contentWindow.__sim; const sk = S.skills(); const o = {};
      const START = ['sword', 'mr', 'rock', 'ring', 'pinky'];
      const list = el < 5 ? sk.filter(x => x.seq[0] === START[el] && x.seq.length < 6) : sk.filter(x => x.seq.length >= 6 || x.seq[0] === 'ok');
      setSeed(100 + el);
      for (const s of list) { const res = []; for (let k = 0; k < 2; k++) { resetGame(); runSeq(s.seq); const c = casts(); res.push(c.length === 1 && c[0] === s.name ? 'ok' : (c.join('+') || '沒發動')); } o[s.name] = res; }
      return o;
    }, el));
  }
  let ok = 0, wrong = 0, miss = 0; const bad = {};
  for (const [k, v] of Object.entries(all)) { for (const r of v) { if (r === 'ok') ok++; else if (r === '沒發動') miss++; else wrong++; } if (v.some(r => r !== 'ok')) bad[k] = v.join(' | '); }
  out.skills = { 成功: ok, 發錯招: wrong, 沒發動: miss, 共: ok + wrong + miss, bad };
  // 3. 只是放鬆、隨便動（不比任何招式）會不會誤觸
  out.idle = await page.evaluate(() => { setSeed(999); let n = 0; const c = [];
    for (let k = 0; k < 6; k++) { resetGame(); runSeq(['open', 'fist', 'open', 'three', 'open', 'point', 'open']); const x = casts(); n += x.length; if (x.length) c.push(x.join('+')); }
    return '隨便動 6 次：誤發動 ' + n + ' 次 ' + c.join(' ; '); });
  return JSON.stringify(out, null, 1);
}
