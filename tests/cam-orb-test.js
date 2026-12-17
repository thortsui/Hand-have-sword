// 鏡頭模式（手機、非 VR、非 AR）手上的元素球：真 3D、球心在骨骼掌心稍微浮起、照骨架 3D 前後關係用「方形」模板遮擋
// 用法（在專案資料夾）：node tests/cam-orb-test.js [port] [tag]
//   tag：after（預設，跑全部檢查）／before（只拍截圖、記數字，給改之前對照用）
//   環境變數 QS=low,mid,high（選填）只跑某些畫質；VPS=phone,desktop；FULL=0 不跑 8 手形 × 8 角度（只跑標準手的正面／手背）
// 流程：tests/hand-rig.html（3D 手模型 → 真的 MediaPipe → 遊戲 ?sim）→ 張開手 → 直接把球放到手上 → 量：
//   1. 球是 3D 網格（不是低畫質的三片交叉卡片）
//   2. 球心離「骨骼掌心中心（手腕＋四個指根的中點）」的距離（門檻用手掌長換算）、手心朝鏡頭時球在手前面、手背朝鏡頭時在手後面
//   3. 手背朝鏡頭：模板是方形（每段骨頭一個長方形、手掌一個四邊形），掌心那塊的球像素被擋掉；手心朝鏡頭：不擋
//   4. console 沒有錯誤；phone（390×844）、desktop（1280×720）兩種畫面
// 截圖：docs/experiments/cam_orb_3d/<tag>_<畫面>_<畫質>_<角度>.png（另存 _small.png，長邊 ≤512）
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8793), TAG = process.argv[3] || 'after', BEFORE = TAG === 'before';
const OUT = path.join(root, 'docs/experiments/cam_orb_3d'); fs.mkdirSync(OUT, { recursive: true });
const QS = (process.env.QS || 'low,mid,high').split(','), VPS = (process.env.VPS || 'phone,desktop').split(','), FULL = process.env.FULL !== '0' && !BEFORE;
const VP = { phone: [390, 844], desktop: [1280, 720] };
const SHAPES = [['標準', {}], ['長手指', { finger: 1.25 }], ['短胖手', { finger: 0.8, palmW: 1.2, thick: 1.4 }], ['寬手掌', { palmW: 1.25 }], ['小手', { size: 0.75 }], ['大手', { size: 1.25 }], ['細長手', { finger: 1.2, palmW: 0.85, thick: 0.85 }], ['短拇指', { thumb: 0.8 }]];
const ANGLES = [['正面', {}], ['往前倒30', { rx: 30 }], ['往後倒30', { rx: -30 }], ['左轉45', { ry: 45 }], ['右轉45', { ry: -45 }], ['平面轉30', { rz: 30 }], ['斜著混合', { rx: 20, ry: 30, rz: -20 }], ['手背朝鏡頭', { ry: 180 }]];
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.glb': 'model/gltf-binary', '.wasm': 'application/wasm', '.jpg': 'image/jpeg', '.webp': 'image/webp' };
// 環境變數 OLD=HEAD（選填）：index.html、fx3d/fxq/core.js 改用 git 那一版（拍「改之前」的截圖）
const OLDF = {}; if (process.env.OLD) for (const f of ['index.html', 'fx3d/fxq/core.js']) OLDF['/' + f] = require('child_process').execSync(`git show ${process.env.OLD}:${f}`, { cwd: root, maxBuffer: 1 << 26 });
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; if (OLDF[u]) { r.writeHead(200, { 'content-type': mime[path.extname(u)] }); r.end(OLDF[u]); return; } fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
const res = { tag: TAG, ok: [], bad: [], perf: {}, rows: [] };
const ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); if (!cond) console.log('  ✗ ' + name, extra !== undefined ? JSON.stringify(extra) : ''); };

// 遊戲裡量的東西（字串給 __sim.dbg eval；在遊戲模組裡跑，拿得到內部變數）
const MEASURE = `(() => {
  const i = lastHands.findIndex(x => vis(x)); if (i < 0) return null; const h = lastHands[i], b = balls[i]; if (!b || !b.isObject3D) return { i, noBall: true };
  const g = n => h.get(n), w = g('wrist'), mc = ['index', 'middle', 'ring', 'pinky'].map(f => g(f + '-finger-phalanx-proximal'));
  const mcp = mc.reduce((v, p) => v.add(p), new V3()).multiplyScalar(0.25), pc = w.clone().lerp(mcp, 0.5), palmLen = w.distanceTo(mcp);
  let card = false, meshes = 0, mapped = 0; b.traverse(o => { if ((o.isMesh || o.isPoints) && o.visible && (o.count == null || o.count > 0)) { meshes++; if (o.userData && o.userData.card) card = true; const m = [].concat(o.material)[0]; if (m && m.map && m.alphaTest >= 0.4) card = true; } });
  const bp = b.position.clone(), d3 = bp.distanceTo(pc), dxy = Math.hypot(bp.x - pc.x, bp.y - pc.y);
  const cam = MON.on ? monCam() : camera; scene.updateMatrixWorld(true);
  const cw = canvas.clientWidth, ch = canvas.clientHeight, bw = renderer.domElement.width, bh = renderer.domElement.height;
  const scr = p => { const v = space.localToWorld(p.clone()).project(cam); return [(v.x + 1) / 2 * cw, (1 - v.y) / 2 * ch]; };
  const m = handMask[i], polys = (m.userData && m.userData.polys) || null;
  // 掌心那一塊（手腕～指根中點附近，邊長 0.25 個手掌長）的球像素：有模板 vs 模板關掉
  const gl = renderer.getContext(), c0 = scr(pc), r0 = Math.max(3, Math.abs(scr(pc.clone().add(new V3(palmLen * 0.12, 0, 0)))[0] - c0[0]));
  // 讀兩次：有模板、模板關掉 → blk＝差很多的像素比例（被手擋掉的球）；covOff＝模板關掉時球有畫到的比例（光暈不在球的物件裡，不算）
  const grab = () => { renderer.render(scene, cam); const sx = bw / cw, x0 = Math.round((c0[0] - r0) * sx), y0 = Math.round(bh - (c0[1] + r0) * sx), n = Math.max(2, Math.round(2 * r0 * sx)); const px = new Uint8Array(n * n * 4); gl.readPixels(x0, y0, n, n, gl.RGBA, gl.UNSIGNED_BYTE, px); return px; };
  const pOn = grab(); const mv = m.visible, sk = b.userData.stKey; m.visible = false; ballStencil(i, 0); const pOff = grab(); m.visible = mv; ballStencil(i, sk || 0);
  let dif = 0, cv2 = 0; const NP = pOn.length / 4; for (let j = 0; j < pOn.length; j += 4) { if (Math.max(Math.abs(pOn[j] - pOff[j]), Math.abs(pOn[j + 1] - pOff[j + 1]), Math.abs(pOn[j + 2] - pOff[j + 2]), Math.abs(pOn[j + 3] - pOff[j + 3])) > 40) dif++; if (pOff[j + 3] > 100) cv2++; }
  const covOn = +(dif / NP).toFixed(3), covOff = +(cv2 / NP).toFixed(3);
  // 效能：有球 vs 球藏起來（renderer.info：這一次 render 的 draw call、三角形）
  renderer.render(scene, cam); const on = { calls: renderer.info.render.calls, tris: renderer.info.render.triangles }; const bv = b.visible; b.visible = false; const mvv = m.visible; m.visible = false; renderer.render(scene, cam); const off = { calls: renderer.info.render.calls, tris: renderer.info.render.triangles }; b.visible = bv; m.visible = mvv;
  renderer.render(scene, cam); const maskInfo = { calls: m.visible ? 1 : 0, tris: m.visible ? (m.isInstancedMesh ? m.count * m.geometry.index.count / 3 : (m.geometry.drawRange.count || 0) / 3) : 0 };
  const img = canvas.toDataURL('image/png');
  const lm = []; const N = Object.entries(JMAP).filter(([n]) => !/-finger-metacarpal$/.test(n)); for (const [n, j] of N) lm[j] = scr(g(n));
  return { i, card, meshes, ball: bp.toArray().map(v => +v.toFixed(4)), pc: pc.toArray().map(v => +v.toFixed(4)), palmLen: +palmLen.toFixed(4), d3: +d3.toFixed(4), dxy: +dxy.toFixed(4), dz: +(bp.z - pc.z).toFixed(4), back: !!G[i].back,
    polys, maskVis: m.visible, covOn, covOff, perf: { ballCalls: on.calls - off.calls, ballTris: on.tris - off.tris, mask: maskInfo }, img, lm, cw, ch, c0, pr: Math.abs(scr(pc.clone().add(new V3(palmLen, 0, 0)))[0] - c0[0]) };
})()`;

(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  for (const q of QS) {
    const pg = await b.newPage({ viewport: { width: 2000, height: 900 } }), errs = [];
    pg.on('pageerror', e => errs.push('pageerror: ' + e.message)); pg.on('console', m => { if (m.type() === 'error' && !/favicon|404|Failed to load resource|INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
    await pg.goto(`http://localhost:${port}/tests/hand-rig.html?model=gr&game=${encodeURIComponent('fq=' + q)}&t=` + Date.now(), { timeout: 120000 });
    await pg.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
    await pg.waitForFunction(() => { const S = document.getElementById('game').contentWindow.__sim; return S.dbg('!!(FX3D[0] && FX3D[1] && FX3D[2] && FX3D[3] && FX3D[4])'); }, null, { timeout: 120000 });
    for (const vp of VPS) {
      await pg.evaluate(([w, h]) => { const f = document.getElementById('game'); f.width = w; f.height = h; f.style.width = w + 'px'; f.style.height = h + 'px'; }, VP[vp]);
      await pg.waitForTimeout(800);
      await pg.evaluate(() => { const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); S.monster(true); S.dbg('MON.queue = []; MON.breakT = 1e9; dispatchEvent(new Event("resize"));'); });
      await pg.waitForTimeout(500);
      const cases = [];
      for (const [sn, shape] of (FULL && q === 'mid' && vp === 'phone' ? SHAPES : SHAPES.slice(0, 1)))
        for (const [an, ao] of (FULL && q === 'mid' && vp === 'phone' ? ANGLES : ANGLES.filter(a => a[0] === '正面' || a[0] === '手背朝鏡頭'))) cases.push([sn, shape, an, ao]);
      for (const [sn, shape, an, ao] of cases) {
        const back = an === '手背朝鏡頭', el = { low: 0, mid: 0, high: 0 }[q];
        const m = await pg.evaluate(async ([shape, ao, back, el, MEASURE, BEFORE]) => {
          const S = document.getElementById('game').contentWindow.__sim; resetGame(); setHandShape(shape);
          if (S.occ3) S.occ3(true); else S.patchTest(back);   // 改之前：只有 patchTest（手背遮罩）
          let r; for (let k = 0; k < 14; k++) { applyPose(POSES.open, { y: -0.01, ...ao }); r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); }
          const got = S.dbg(`(() => { const i = lastHands.findIndex(x => vis(x)); if (i < 0) return -1; const c = C[i]; c.st = 'ball'; c.el = ${el}; c.age = 1; c.mix = false; c.anc = null; c.lostT = 0; const p = palmSpot(i); if (p) { c.pos.copy(p); c.tgt.copy(p); } c.ancP = null; return i; })()`);
          if (got < 0) return { miss: true };
          for (let k = 0; k < 10; k++) { applyPose(POSES.open, { y: -0.01, ...ao }); r = await detectA(); S.mpFrame(r, 640 / 480, 1 / 30, true); }
          const st = S.fire().st; const out = S.dbg(MEASURE); if (!out) return { miss: true }; out.st = st[out.i];
          // 對照圖：3D 手的畫面照遊戲骨架的位置（最小平方：X＝a·u＋b、Y＝c·v＋d）墊在遊戲畫面下面
          const lm = (r.landmarks || [])[0]; if (lm && out.lm && out.img) {
            const fit = (U, X) => { const n = U.length, mu = U.reduce((a, b) => a + b) / n, mx = X.reduce((a, b) => a + b) / n; let sxy = 0, sxx = 0; for (let k = 0; k < n; k++) { sxy += (U[k] - mu) * (X[k] - mx); sxx += (U[k] - mu) ** 2; } const a = sxy / sxx; return [a, mx - a * mu]; };
            const idx = out.lm.map((p, k) => (p ? k : -1)).filter(k => k >= 0), [ax, bx] = fit(idx.map(k => lm[k].x * 640), idx.map(k => out.lm[k][0])), [ay, by] = fit(idx.map(k => lm[k].y * 480), idx.map(k => out.lm[k][1]));
            const cv = document.createElement('canvas'); cv.width = out.cw; cv.height = out.ch; const x = cv.getContext('2d'); x.fillStyle = '#7d8590'; x.fillRect(0, 0, cv.width, cv.height);
            x.save(); x.setTransform(ax, 0, 0, ay, bx, by); x.drawImage(rig.canvas, 0, 0); x.restore();
            const im = new Image(); im.src = out.img; await im.decode(); x.drawImage(im, 0, 0, cv.width, cv.height);
            out.shot = cv.toDataURL('image/png'); const s = 512 / Math.max(cv.width, cv.height), c2 = document.createElement('canvas'); c2.width = Math.round(cv.width * s); c2.height = Math.round(cv.height * s); c2.getContext('2d').drawImage(cv, 0, 0, c2.width, c2.height); out.small = c2.toDataURL('image/png');
            const cs = Math.max(40, out.pr * 4.5), c3 = document.createElement('canvas'); c3.width = c3.height = 512; c3.getContext('2d').drawImage(cv, out.c0[0] - cs / 2, out.c0[1] - cs / 2, cs, cs, 0, 0, 512, 512); out.crop = c3.toDataURL('image/png'); }
          delete out.img; delete out.lm; return out;
        }, [shape, ao, back, el, MEASURE, BEFORE]);
        const key = `${vp}_${q}_${sn}_${an}`;
        if (m.miss) { ok(`${key} 偵測到手、有球`, false); continue; }
        if (m.shot && sn === '標準') { const f = path.join(OUT, `${TAG}_${vp}_${q}_${back ? 'back' : 'palm'}`); fs.writeFileSync(f + '.png', Buffer.from(m.shot.split(',')[1], 'base64')); fs.writeFileSync(f + '_small.png', Buffer.from(m.small.split(',')[1], 'base64')); if (m.crop) fs.writeFileSync(f + '_crop_small.png', Buffer.from(m.crop.split(',')[1], 'base64')); }
        delete m.shot; delete m.small; delete m.crop;
        const row = { key, st: m.st, blk: m.covOn, card: m.card, meshes: m.meshes, palmLen: m.palmLen, d3: m.d3, dxy: m.dxy, dz: m.dz, back: m.back, polys: m.polys, covOn: m.covOn, covOff: m.covOff, perf: m.perf };
        res.rows.push(row); console.log(JSON.stringify(row));
        if (sn === '標準' && an === '正面') res.perf[`${vp}_${q}`] = m.perf;
        if (BEFORE) continue;
        const L = m.palmLen;
        ok(`${key} 球還在手上`, m.st === 'ball', m.st);
        ok(`${key} 球是 3D 網格（不是卡片）`, !m.card && m.meshes > 0, { card: m.card, meshes: m.meshes });
        ok(`${key} 球心在骨骼掌心附近（3D 距離 ≤ 0.85 手掌長）`, m.d3 <= 0.85 * L, { d3: m.d3, L });
        if (an === '正面') { ok(`${key} 手心朝鏡頭：球心在畫面上貼著掌心（≤ 0.35 手掌長）`, m.dxy <= 0.35 * L, { dxy: m.dxy, L }); ok(`${key} 手心朝鏡頭：球在手前面`, m.dz > 0, m.dz); }
        if (back) ok(`${key} 手背朝鏡頭：球在手後面`, m.dz < 0, m.dz);
        const polys = m.polys || [];
        ok(`${key} 模板全部是方形／多邊形（沒有圓片）`, Array.isArray(m.polys), m.polys ? polys.length : null);
        if (back) {
          const palm = polys.find(p => p.k === 'palm'), bones = polys.filter(p => p.k === 'bone');
          ok(`${key} 手背：手掌是四邊形`, !!palm && palm.n === 4, palm);
          ok(`${key} 手背：骨頭長方形 ≥ 12 段、每個 4 個角`, bones.length >= 12 && bones.every(p => p.n === 4), { n: bones.length, ns: [...new Set(bones.map(p => p.n))] });
          ok(`${key} 手背：掌心的球被手擋住（模板開／關差異 ≥ 0.5、關掉時球有畫到 ≥ 0.3）`, m.covOn >= 0.5 && m.covOff >= 0.3, { blk: m.covOn, off: m.covOff });
        }
        if (an === '正面') {
          ok(`${key} 手心：手掌不遮（沒有手掌四邊形）`, !polys.some(p => p.k === 'palm'), polys.length);
          ok(`${key} 手心：掌心的球照常畫出來（被擋 ≤ 0.05、球有畫到 ≥ 0.3）`, m.covOn <= 0.05 && m.covOff >= 0.3, { blk: m.covOn, off: m.covOff });
        }
      }
    }
    ok(`畫質 ${q}：console 沒有錯誤`, errs.length === 0, errs.slice(0, 5));
    await pg.close();
  }
  fs.writeFileSync(path.join(OUT, `results_${TAG}.json`), JSON.stringify(res, null, 1));
  console.log(`\nPERF ${JSON.stringify(res.perf)}`);
  console.log(`RESULT ${TAG}: 通過 ${res.ok.length}、失敗 ${res.bad.length}`); if (res.bad.length) console.log(res.bad.slice(0, 40).join('\n'));
  await b.close(); srv.close(); process.exit(res.bad.length && !BEFORE ? 1 : 0);
})().catch(e => { console.error(e); srv.close(); process.exit(1); });
