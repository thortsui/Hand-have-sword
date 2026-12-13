// body-preset 解剖修正：同 monswap-test.js，但網址加 &anat=1（glbmon 解剖修正旗標）。原說明：swap-v1 怪物換新模型：遊戲內實測（森林）。新舊兩份遊戲各跑一次，比較截圖與數字。
// 用法：node monswap-test.js <遊戲資料夾> <port> <輸出資料夾>
//   1) 15 種 GLB 都載得到（GLBMON.has）、沒有 pageerror／console error、glbmon 的 update 沒丟例外（遊戲會吞掉，這裡包一層記下來）
//   2) 每種一張「遊戲路徑」近照：monSpawn 生在鏡頭前、凍結，截圖 → <out>/game-<t>.png（附螢幕框）
//   3) 每種一張動作圖：同一種 4 隻並排，分別是 靜止｜走路｜攻擊（attack 0.5）｜特殊（special 1、hop 0.5）→ <out>/pose-<t>.png；
//      數字：各姿勢相對靜止有轉動／移動的節點數、有沒有 NaN
//   4) 真的讓怪物照遊戲 AI 動 5 秒（含飛行、攻擊）：位置有沒有變、有沒有 NaN、update 例外
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const ROOT = process.argv[2], port = +(process.argv[3] || 8990), OUT = process.argv[4] || '/shots';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.glb': 'model/gltf-binary', '.webmanifest': 'application/manifest+json' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(ROOT, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 900, height: 560 } });
  const errs = []; pg.on('pageerror', e => errs.push('PE ' + e.message)); pg.on('console', m => { if (m.type() === 'error') errs.push('CE ' + m.text().slice(0, 200)); });
  const bad404 = []; pg.on('response', r => { if (r.status() >= 400) bad404.push(r.status() + ' ' + r.url().replace(/^https?:\/\/[^/]+/, '')); });
  await pg.goto(`http://localhost:${port}/index.html?sim&anat=1`, { timeout: 120000 }); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 });
  const res = { types: {} };
  res.load = await pg.evaluate(async () => { const S = window.__sim; document.getElementById('panel').hidden = true; S.phoneLike(true); S.vr(true); S.vrView(0, 0, 0, -0.12);
    for (let i = 0; i < 120 && !S.dbg('!!VR.forest && !!GLBMON && !!MON2'); i++) await new Promise(r => setTimeout(r, 250));
    S.dbg('glbGo()');
    for (let i = 0; i < 240 && !S.dbg('GLBMON.TYPES.every(t => GLBMON.has(t))'); i++) await new Promise(r => setTimeout(r, 250));
    S.dbg('SHADOW.on = false; shadowApply(); MON.list.length = 0; MON.queue = []; MON.breakT = 1e9; window.__mserr = [];');
    return { all: S.dbg('GLBMON.TYPES.every(t => GLBMON.has(t))'), has: S.dbg('JSON.stringify(Object.fromEntries(GLBMON.TYPES.map(t => [t, GLBMON.has(t)])))') }; });
  const TYPES = JSON.parse(res.load.has) && Object.keys(JSON.parse(res.load.has));
  for (const t of TYPES) {
    await pg.evaluate(() => { if (!window.__R0) window.__R0 = Math.random; let s = 12345; Math.random = () => (s = s * 16807 % 2147483647) / 2147483647; window.__sim.dbg('MON.ebForce = 0'); });   // 舊新兩邊同一組亂數：史萊姆顏色、魔像屬性、跳的相位一樣
    // 2) 遊戲路徑近照
    const g = await pg.evaluate(async (t) => { const S = window.__sim;
      S.dbg(`monClear(); MON.list.length = 0; MON.packing = true; { const m = monSpawn('${t}'); m.w.x = VR.px; m.w.z = VR.pz - Math.max(2.6, m.wr * 4.2); m.sp = 0; m.under = false; m.spc = 0; m.ry0 = 0; m.ph = 0; } MON.packing = false;`);
      for (let i = 0; i < 8; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); }
      return S.dbg(`(() => { const m = MON.list[0], md = m.m1 || m.mod, b = new THREE.Box3().setFromObject(m.g), c = VR.cam; c.updateMatrixWorld(); let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
        for (let k = 0; k < 8; k++) { const v = new THREE.Vector3(k & 1 ? b.max.x : b.min.x, k & 2 ? b.max.y : b.min.y, k & 4 ? b.max.z : b.min.z).project(c); const X = (v.x + 1) / 2 * innerWidth, Y = (1 - v.y) / 2 * innerHeight; x0 = Math.min(x0, X); x1 = Math.max(x1, X); y0 = Math.min(y0, Y); y1 = Math.max(y1, Y); }
        return JSON.stringify({ glb: !!(md && md.bodyMeshes && md.tint), box: [b.min.x, b.min.y, b.min.z, b.max.x, b.max.y, b.max.z].map(v => +v.toFixed(3)), rect: [x0, y0, x1, y1].map(Math.round), wr: +m.wr.toFixed(3), wy: +(m.wy || 0).toFixed(3) }); })()`); }, t);
    await pg.waitForTimeout(250); await pg.screenshot({ path: path.join(OUT, `game-${t}.png`) });
    // 3) 四種姿勢
    const p = await pg.evaluate(async (t) => { const S = window.__sim;
      S.dbg(`monClear(); MON.list.length = 0; MON.packing = true; for (let k = 0; k < 4; k++) { const m = monSpawn('${t}'); m.sp = 0; m.under = false; m.spc = 0; } MON.packing = false;
        { const wr = MON.list[0].wr, sp = Math.max(0.9, wr * 2.3), dz = Math.max(3.2, sp * 2.6 + 0.5); MON.list.forEach((m, k) => { m.w.x = VR.px + (k - 1.5) * sp; m.w.z = VR.pz - dz; m.ry0 = 0; }); }`);
      for (let i = 0; i < 6; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); }
      return S.dbg(`(() => { const ST = [{}, { moving: true, speed: 1 }, { attack: 0.5 }, { special: 1, hop: 0.5 }], snap = o => { const a = []; o.traverse(n => { if (n.isMesh) return; a.push([n.name, n.quaternion.toArray(), n.position.toArray(), n.scale.toArray()]); }); return a; };
        const out = { moved: [], nan: false, err: [] };
        MON.list.forEach((m, k) => { const md = m.m1 || m.mod; if (!md) { out.err.push('no glb'); return; }
          try { for (let i = 0; i < 12; i++) md.update(0.1, ST[k]); } catch (e) { out.err.push(e.message); } });
        const s0 = snap((MON.list[0].m1 || MON.list[0].mod).obj);
        for (let k = 1; k < 4; k++) { const s = snap((MON.list[k].m1 || MON.list[k].mod).obj); let n = 0; s.forEach((x, i) => { const y = s0[i]; if (!y) return; const d = x[1].reduce((a, v, j) => a + Math.abs(v - y[1][j]), 0) + x[2].reduce((a, v, j) => a + Math.abs(v - y[2][j]), 0) + x[3].reduce((a, v, j) => a + Math.abs(v - y[3][j]), 0); if (d > 1e-3) n++; if (x.flat(2).some(v => typeof v === 'number' && !isFinite(v))) out.nan = true; }); out.moved.push(n); }
        MON.list.forEach(m => { const b = new THREE.Box3().setFromObject(m.g); if (![b.min.x, b.max.y].every(isFinite)) out.nan = true; });
        return JSON.stringify(out); })()`); }, t);
    await pg.waitForTimeout(250); await pg.screenshot({ path: path.join(OUT, `pose-${t}.png`) });
    // 4) 照遊戲 AI 動 5 秒
    const a = await pg.evaluate(async (t) => { const S = window.__sim;
      S.dbg(`monClear(); MON.list.length = 0; MON.hp = MON.maxHp = 1e6; MON.packing = true; { const m = monSpawn('${t}'); m.w.x = VR.px + 0.5; m.w.z = VR.pz - 9; const md = m.m1 || m.mod; if (md) { const u = md.update; md.update = function (...q) { try { return u.apply(this, q); } catch (e) { window.__mserr.push('${t}: ' + e.message); } }; } } MON.packing = false;`);
      const p0 = S.dbg('JSON.stringify(MON.list[0] ? [MON.list[0].w.x, MON.list[0].w.z, MON.list[0].wy || 0] : null)');
      let atk = 0, spc = 0; for (let i = 0; i < 150; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); const m = S.dbg('MON.list[0] ? [monAtkPose(MON.list[0]), MON.list[0].spc || (MON.list[0].under ? 1 : 0)] : [0, 0]'); atk = Math.max(atk, m[0] || 0); spc = Math.max(spc, m[1] || 0); }
      const p1 = S.dbg('JSON.stringify(MON.list[0] ? [MON.list[0].w.x, MON.list[0].w.z, MON.list[0].wy || 0] : null)');
      const fin = S.dbg('MON.list[0] ? (() => { const b = new THREE.Box3().setFromObject(MON.list[0].g); return [b.min.x, b.min.y, b.max.x, b.max.y].every(isFinite); })() : true');
      return { p0: JSON.parse(p0), p1: JSON.parse(p1), atkMax: +atk.toFixed(2), spcMax: +(+spc).toFixed(2), finite: fin, alive: S.dbg('MON.list.length') }; }, t);
    res.types[t] = { game: JSON.parse(g), pose: JSON.parse(p), ai: a };
    console.log(t, JSON.stringify(res.types[t]));
  }
  res.mserr = await pg.evaluate(() => window.__mserr.slice(0, 20)); res.fx3dErr = await pg.evaluate(() => window.__sim.dbg('fx3dErr.slice(0, 10)'));
  res.errors = errs.filter(e => !/XNNPACK|toNonIndexed/.test(e)); res.http = bad404.slice(0, 20);
  fs.writeFileSync(path.join(OUT, 'monswap.json'), JSON.stringify(res, null, 1));
  console.log('RESULT', JSON.stringify({ all: res.load.all, errors: res.errors, mserr: res.mserr, fx3dErr: res.fx3dErr, http: res.http }));
  await b.close(); srv.close(); process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });
