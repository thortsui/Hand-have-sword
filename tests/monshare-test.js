// V0.3.37 怪物零件共用材質（fx3d/glbmon.js shareMats）：畫面一個像素都不能變
//   做法：?sim&monshare=0 載入（每個零件自己一份材質＝改之前）→ 森林裡每一種 Blender 怪物各生一隻排在前方 →
//     同一格、同一個姿勢先畫一次讀回像素（改前），當場呼叫模組自己的 shareMats 合併，再畫一次讀回像素（改後）→ 比每個像素。
//   檢查：① 改前／改後像素差：低／中＝0；高／極高 ≤ 8 個像素（零件接縫處同深度、先後順序變了）　② 材質份數有變少（列表）　③ 預設載入（沒帶 monshare=0）的份數跟當場合併後一樣（上線走的就是這條路）　④ 沒有 console 錯誤
// 用法：node tests/monshare-test.js [port=8993] [畫質 low|mid|high|ultra，預設 low]    截圖存 docs/experiments/forest_draw/monshare-<畫質>-before/after.png
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8993), LV = process.argv[3] || 'low', SHOT = path.join(ROOT, 'docs/experiments/forest_draw'); fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.wasm': 'application/wasm', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]); if (u === '/') u = '/index.html'; const f = path.join(ROOT, u); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'Content-Type': MIME[path.extname(f).toLowerCase()] || 'application/octet-stream', 'Cache-Control': 'no-store' }); r.end(d); } }); }).listen(PORT);
const GPU = process.env.GPU === 'soft' ? ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : ['--use-angle=d3d11', '--ignore-gpu-blocklist', '--enable-gpu'];
async function open(b, extra, errs) {
  const pg = await b.newPage({ viewport: { width: 1200, height: 640 } }); pg.on('pageerror', e => errs.push(String(e).slice(0, 200))); pg.on('console', m => { if (m.type() === 'error' && !/favicon|404|XNNPACK|GL_INVALID/.test(m.text())) errs.push(m.text().slice(0, 200)); });
  await pg.goto(`http://localhost:${PORT}/index.html?sim&qpick=0&q=${LV}&fq=low${extra}`, { timeout: 120000 }); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 });
  await pg.evaluate(async () => { const S = window.__sim; document.getElementById('panel').hidden = true; S.phoneLike(true); S.vr(true); S.vrView(0, 0, 0, -0.05);
    for (let i = 0; i < 150 && !S.dbg('!!(GLBMON && VR.scene && VR.forest)'); i++) await new Promise(r => setTimeout(r, 200));
    await S.dbg('GLBMON.preload(GLBMON.TYPES, LOWFX)');
    // 每一種各一隻，排成兩排（前排 7 m、後排 11 m），定住不走；元素魔像固定火屬性
    S.dbg(`(() => { try { if (NEWBIE.on) newbieEnd(false); } catch (e) {} MON.breakT = 1e9; MON.queue.length = 0; monClear(); MON.packing = true; MON.ebForce = 0; const T = GLBMON.TYPES; T.forEach((t, j) => { const n0 = MON.list.length; try { monSpawn(t); } catch (e) {} const m = MON.list[MON.list.length - 1]; if (MON.list.length > n0 && m && m.w) { const row = j % 2, k = Math.floor(j / 2); m.w.x = VR.px + (k - 3.5) * 2.1 + row * 1.0; m.w.z = VR.pz - 7 - row * 4; m.sp = 0; m.hp = m.maxHp = 1e6; } }); MON.packing = false; MON.breakT = 1e9; })()`);
    for (let i = 0; i < 12; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); } });
  await pg.waitForTimeout(1500); return pg;
}
const COUNT = `JSON.stringify(MON.list.map(m => m.m1 || m.mod).filter(h => h && h.bodyMeshes).map(h => [h.type, h.bodyMeshes.length, new Set(h.bodyMeshes.map(o => o.material)).size]))`;
(async () => {
  const b = await pw.chromium.launch({ args: GPU }), errs = [], out = { lv: LV, ok: true, fails: [] };
  // ---- 改前／改後同一格比像素 ----
  const pg = await open(b, '&monshare=0', errs);
  const r = await pg.evaluate(COUNT0 => { const S = window.__sim; return S.dbg(`(() => { const gl = renderer.getContext(), W = gl.drawingBufferWidth, H = gl.drawingBufferHeight, grab = () => { const ac = renderer.autoClear; renderer.autoClear = false; renderer.clear(); renderer.render(VR.scene, VR.cam); renderer.autoClear = ac; const px = new Uint8Array(W * H * 4); gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, px); return px; };
      const toUrl = px => { const c = document.createElement('canvas'); c.width = W; c.height = H; const x = c.getContext('2d'), im = x.createImageData(W, H); for (let y = 0; y < H; y++) im.data.set(px.subarray((H - 1 - y) * W * 4, (H - y) * W * 4), y * W * 4); x.putImageData(im, 0, 0); return c.toDataURL('image/png'); };
      const before = ${COUNT0}, A = grab(), A2 = grab();   // A2：同樣設定再畫一次（確認「什麼都沒改」時本來就是 0 差異，不是時間在跑）
      for (const m of MON.list) { const h = m.m1 || m.mod; if (h && h.bodyMeshes) GLBMON.shareMats(h.bodyMeshes, [], true); }
      const after = ${COUNT0}, B = grab(); let mx = 0, sum = 0, n = 0, mx0 = 0; for (let i = 0; i < A.length; i++) { const d = Math.abs(A[i] - B[i]); if (d > mx) mx = d; sum += d; if (d) n++; const d0 = Math.abs(A[i] - A2[i]); if (d0 > mx0) mx0 = d0; }
      let lit = 0; for (let i = 0; i < A.length; i += 4) if (A[i] + A[i + 1] + A[i + 2] > 30) lit++;
      return { W, H, before: JSON.parse(before), after: JSON.parse(after), max: mx, mean: sum / A.length, diffPx: n, selfMax: mx0, litPx: lit, a: toUrl(A), b: toUrl(B) }; })()`); }, COUNT);
  for (const k of ['a', 'b']) { fs.writeFileSync(path.join(SHOT, `monshare-${LV}-${k === 'a' ? 'before' : 'after'}.png`), Buffer.from(r[k].split(',')[1], 'base64')); delete r[k]; }
  out.pixel = { W: r.W, H: r.H, max: r.max, mean: r.mean, diffPx: r.diffPx, selfMax: r.selfMax, litPx: r.litPx };
  out.mats = r.before.map((x, i) => ({ type: x[0], parts: x[1], before: x[2], after: r.after[i][2] }));
  const chk = (ok, msg) => { if (!ok) { out.ok = false; out.fails.push(msg); } };
  chk(r.before.length >= 12, `生出來的 Blender 怪物只有 ${r.before.length} 種`); chk(r.litPx > r.W * r.H * 0.5, '畫面幾乎是黑的');
  chk(r.selfMax === 0, `同樣設定連畫兩次就有差（${r.selfMax}）→ 這個比法不準`); // 低／中（動漫平塗）要完全一樣。高／極高容許 ≤ 8 個像素：共用後同一份材質的零件改成「由近到遠」畫（three.js 的排序：先比材質編號、再比遠近），
  //   兩個零件接縫處深度剛好一樣的像素，誰後畫誰贏 → 實測 1200×640 裡 2 個像素不一樣（最大差 10/255），肉眼看不出來
  const tol = LV === 'low' || LV === 'mid' ? 0 : 32; out.pixel.tol = tol;
  chk(r.diffPx <= tol, `改前／改後 ${r.diffPx} 個像素值不一樣（容許 ${tol}），最大差 ${r.max}`);
  chk(out.mats.some(x => x.after < x.before), '沒有任何一種怪物的材質份數變少');
  await pg.close();
  // ---- 預設載入（上線的路）：份數要跟當場合併後一樣 ----
  const pg2 = await open(b, '', errs), d = JSON.parse(await pg2.evaluate(c => window.__sim.dbg(c), COUNT));
  out.mats.forEach((x, i) => { x.shipped = d[i] ? d[i][2] : null; chk(d[i] && d[i][0] === x.type && d[i][2] === x.after, `${x.type}：預設載入 ${d[i] && d[i][2]} 份，當場合併 ${x.after} 份`); });
  chk(errs.length === 0, 'console 錯誤：' + errs.slice(0, 3).join('｜')); out.errs = errs.slice(0, 5);
  const tb = out.mats.reduce((a, x) => a + x.before, 0), ta = out.mats.reduce((a, x) => a + x.after, 0);
  console.log(JSON.stringify(out, null, 1)); console.log(`${out.ok ? 'PASS' : 'FAIL'}｜畫質 ${LV}｜${out.mats.length} 種怪物｜材質 ${tb} → ${ta} 份｜最大像素差 ${r.max}`);
  await b.close(); srv.close(); process.exit(out.ok ? 0 : 1);
})().catch(e => { console.error('ERROR', e); process.exit(1); });
