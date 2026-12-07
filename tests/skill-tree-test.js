// 招式樹對照測試（V0.1.36）：新做法（走樹）跟舊做法（整張表掃一遍）找到的招式、提示必須完全一樣，並量速度
// 用法：node tests/skill-tree-test.js [port] [組數=20000]
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8795), N = +(process.argv[3] || 20000);
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage();
  await pg.goto(`http://localhost:${port}/index.html?sim&t=` + Date.now(), { timeout: 120000 }); await pg.waitForFunction(() => window.__sim, null, { timeout: 180000 });
  const out = await pg.evaluate((N) => window.__sim.dbg(`(() => {
    let sd = 12345; const rnd = () => { sd = (sd * 16807) % 2147483647; return sd / 2147483647; };
    const GS = [...new Set(SKILLS.flatMap(s => s.seq))];
    // 舊的提示做法（V0.1.35 原樣）
    const hintOld = seq => { const o = []; for (const sk of SKILLS) for (let k = Math.min(seq.length, sk.seq.length - 1); k >= 1; k--) { if (sk.seq.slice(0, k).every((p, j) => seq[seq.length - k + j].p === p)) { o.push({ next: sk.seq[k], sk, k }); break; } } return o.sort((x, y) => y.k - x.k || x.sk.seq.length - y.sk.seq.length); };
    const mkSeq = () => { const q = [], r = rnd(); let t = 0;
      if (r < 0.6) { const sk = SKILLS[(rnd() * SKILLS.length) | 0], cut = rnd() < 0.3 ? 1 + ((rnd() * sk.seq.length) | 0) : sk.seq.length;   // 真的招式（或做到一半）＋雜訊
        for (let k = (rnd() * 3) | 0; k > 0; k--) q.push(GS[(rnd() * GS.length) | 0]);
        for (let k = 0; k < cut; k++) { if (rnd() < 0.25) q.push('~' + GS[(rnd() * GS.length) | 0]); q.push(sk.seq[k]); } }
      else for (let k = 1 + ((rnd() * 9) | 0); k > 0; k--) q.push((rnd() < 0.3 ? '~' : '') + GS[(rnd() * GS.length) | 0]);
      return q.map(p => { const sh = p[0] === '~', d = sh ? 0.05 + rnd() * 0.4 : 0.3 + rnd() * 0.6, o = { p: sh ? p.slice(1) : p, t0: t, t1: t + d }; t += d; return o; }); };
    const seqs = []; for (let i = 0; i < ${N}; i++) seqs.push(mkSeq());
    let diff = 0, hit = 0, hdiff = 0; const ex = [];
    for (const q of seqs) { const a = matchSkill(q, 999), b = matchSkill(q, 999, true); if (a) hit++; const ky = s => (s ? s.name + "|" + s.seq.join(",") + "|" + s.kind : ""); if (ky(a) !== ky(b)) { diff++; if (ex.length < 5) ex.push(q.map(x => x.p + '@' + (x.t1 - x.t0).toFixed(2)).join(' ') + ' → 新 ' + (a && a.name) + '｜舊 ' + (b && b.name)); }
      const c = cleanSeq(q, 999); if (c.length) { const h1 = comboHint(c), h0 = hintOld(c); if (h1.length !== h0.length || h1.some((e, k) => e.sk !== h0[k].sk || e.next !== h0[k].next || e.k !== h0[k].k)) hdiff++; } }
    const tm = f => { const t0 = performance.now(); for (let r = 0; r < 3; r++) for (const q of seqs) f(q); return (performance.now() - t0) / 3 / seqs.length * 1000; };
    const cs = seqs.map(q => cleanSeq(q, 999)).filter(c => c.length);
    const tmh = f => { const t0 = performance.now(); for (const q of cs) f(q); return (performance.now() - t0) / cs.length * 1000; };
    const T = skTree(); let nodes = 0; const cnt = n => { nodes++; for (const c of n.kids.values()) cnt(c); }; cnt(T.fwd); const nf = nodes; nodes = 0; cnt(T.rev);
    const mNew = tm(q => matchSkill(q, 999)), mOld = tm(q => matchSkill(q, 999, true)); T.memo.clear(); const hNew = tmh(c => comboHint(c)), hOld = tmh(c => hintOld(c));
    return { n: seqs.length, skills: SKILLS.length, nodesFwd: nf, nodesRev: nodes, start: [...T.fwd.kids.keys()], hit, diff, hdiff, ex, mNew, mOld, hNew, hOld };
  })()`), N);
  console.log(JSON.stringify(out, null, 1)); await b.close(); srv.close(); process.exit(out.diff || out.hdiff ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
