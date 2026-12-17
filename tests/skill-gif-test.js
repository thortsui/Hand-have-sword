// V0.3.24（skgif）技能表的手改成真 3D 手的手勢動畫：測試
//   ① 打開技能表（開場「設定」→ 單手技）：#skHands 出現、右手圖片是 blob 網址、載得出來
//   ② 懶載入：只抓目前這一招用到的手勢（終極大招 6 個），不是 17 個全抓
//   ③ 順序：奧義一步一段，畫面上播的手勢照招式 seq（換手勢對應後）；說明列「第 n／N 步」跟著走
//   ④ 換手勢（localStorage runeGestures：火訣→OK、數字 3→只伸小指）：播的是換上去的手勢
//   ⑤ 雙手技：兩隻手都有圖，左手鏡像；⑥ 選畫質下載清單（qpFxUrls）有 17 段動畫；console 錯誤 0
// 用法：node tests/skill-gif-test.js [port] [phone|desktop|both]   截圖存 docs/experiments/skill_gif/（只在 DGX 跑）
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8862), WHICH = process.argv[3] || 'both', SHOT = path.join(ROOT, 'docs/experiments/skill_gif');
fs.mkdirSync(SHOT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const collapse = a => a.filter((x, i) => x && x !== a[i - 1]);
async function run(kind, remap) {
  const b = await pw.chromium.launch({ args: ARGS }), phone = kind === 'phone';
  const ctx = await b.newContext(phone ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true, serviceWorkers: 'block', userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36' }
    : { viewport: { width: 1280, height: 800 }, serviceWorkers: 'block' });
  if (remap) await ctx.addInitScript(m => { try { localStorage.setItem('runeGestures', JSON.stringify(m)); } catch (e) {} }, remap);
  const p = await ctx.newPage(), errs = [], res = { kind: kind + (remap ? '（換手勢）' : ''), ok: [], bad: [] }, gReq = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
  p.on('request', q => { const m = q.url().match(/gesture_anim\/(\w+)\.webp/); if (m) gReq.push(m[1]); });
  const ok = (name, cond, extra) => { (cond ? res.ok : res.bad).push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); };
  const tag = (remap ? 'remap-' : '') + kind;
  const shot = n => p.screenshot({ path: path.join(SHOT, `${tag}-${n}.png`) });
  const dbg = src => p.evaluate(s => window.__sim.dbg(s), src);
  // 右手（或左手）目前顯示的那張圖：手勢、是不是 blob、載好沒有、位置
  const front = side => dbg(`(() => { const L = SKG.L['${side}']; if (!L) return null; const im = L.im.find(x => x.style.opacity === '1'); return im ? { g: im.dataset.g, blob: im.src.startsWith('blob:'), w: im.naturalWidth, tf: im.style.transform, ok: L.ok } : { g: null, ok: L.ok }; })()`);
  await p.goto(`http://127.0.0.1:${PORT}/index.html?sim`, { waitUntil: 'load' });   // ?sim：才有 __sim.dbg 讀內部狀態
  await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 });
  for (let t = 0; t < 40 && await p.evaluate(() => document.getElementById('qPick').hidden); t++) await p.waitForTimeout(250);
  if (!(await p.evaluate(() => document.getElementById('qPick').hidden))) { await p.evaluate(() => document.getElementById('qpSkip').click()); await p.waitForTimeout(300); }
  await p.waitForTimeout(800);
  // ① 開場「設定」→ 單手技（第一招＝終極大招）
  const viaTitle = await p.evaluate(() => { const b = document.getElementById('tSet'), t = document.getElementById('title'); if (b && !t.hidden && b.offsetParent) { b.click(); return true; } window.__sim.dbg("openSkills('set')"); return false; });
  await p.waitForTimeout(400); ok('打開技能表（設定）' + (viaTitle ? '：開場設定鈕' : '：openSkills'), await p.evaluate(() => !document.getElementById('skills').hidden));
  ok('設定分頁：手勢動畫層藏起來', await p.evaluate(() => document.getElementById('skHands').hidden));
  ok('開技能表之前沒抓任何手勢動畫（懶載入）', gReq.length === 0, gReq);
  await p.evaluate(() => document.querySelector('#skTabs [data-t=one]').click());
  await p.waitForFunction(() => window.__sim.dbg("SKG.L.R && SKG.L.R.ok"), null, { timeout: 20000 }).catch(() => {});
  await p.waitForTimeout(600);
  const f1 = await front('R');
  ok('單手技：右手 3D 動畫出現（blob、載好）', f1 && f1.ok && f1.blob && f1.w > 0, f1);
  ok('#skHands 顯示、跟畫布對齊', await p.evaluate(() => { const h = document.getElementById('skHands'), c = document.getElementById('skDemo'), a = h.getBoundingClientRect(), r = c.getBoundingClientRect(); return !h.hidden && Math.abs(a.left - r.left - c.clientLeft) < 2 && Math.abs(a.top - r.top - c.clientTop) < 2 && Math.abs(a.width - c.clientWidth) < 2; }));
  await p.waitForTimeout(2600); await shot('1-ult');
  const uniq = [...new Set(gReq)];
  ok('懶載入：只抓終極大招用到的手勢（≤6 個、不是 17 個）', uniq.length > 0 && uniq.length <= 6, uniq);
  // ③④ 奧義（火）：照 seq 一段一段播
  const ougi = await dbg(`(() => { const sk = SKILLS.find(k => k.kind === 'ougi' && k.el === 0 && !k.ougi2); return { name: sk.name, seq: sk.seq, phys: sk.seq.map(skgPhys) }; })()`);
  const want = collapse(ougi.seq.map(r => remap && remap[r] ? remap[r] : r));
  ok('換手勢對應：skgPhys 跟預期一樣', JSON.stringify(collapse(ougi.phys)) === JSON.stringify(want), { phys: ougi.phys, want });
  await p.evaluate(n => { const b = [...document.querySelectorAll('#skList button')].find(x => x.textContent === n); b.scrollIntoView(); b.click(); }, ougi.name);
  await p.waitForFunction(() => /^第 1／/.test((document.querySelector('#skCap .stp') || {}).textContent || ''), null, { timeout: 5000 }).catch(() => {});
  const seen = [], steps = []; const t0 = Date.now(); let shotDone = false;
  while (Date.now() - t0 < ougi.seq.length * 1500 + 600) {
    const f = await front('R'), cap = await p.evaluate(() => (document.querySelector('#skCap .stp') || {}).textContent || '');
    seen.push(f && f.g); steps.push(cap);
    if (!shotDone && /第 3／/.test(cap) && Date.now() - t0 > 3600) { await p.waitForTimeout(500); await shot('2-ougi-step3'); shotDone = true; }
    await p.waitForTimeout(120);
  }
  const got = collapse(seen);
  ok('奧義：播放順序照招式（換手勢後）', JSON.stringify(got) === JSON.stringify(want), { got, want });
  const stepN = collapse(steps.map(s => (s.match(/第 (\d+)／/) || [])[1])).map(Number);
  ok('說明列「第 n／N 步」照順序', stepN.length === ougi.seq.length && stepN.every((v, i) => v === i + 1), stepN);
  // ⑤ 雙手技：兩隻手都有 3D 圖，左手鏡像
  await p.evaluate(() => document.querySelector('#skTabs [data-t=duo]').click());
  await p.waitForTimeout(3800);
  const fL = await front('L'), fR = await front('R');
  ok('雙手技：左右手都有 3D 動畫', fL && fR && fL.ok && fR.ok && fL.w > 0 && fR.w > 0, { fL, fR });
  ok('雙手技：左手鏡像（scaleX(-1)）', fL && /scaleX\(-1\)/.test(fL.tf || ''), fL && fL.tf);
  await shot('3-duo');
  // 劍＋魔法：握劍的手＝握拳動畫
  await p.evaluate(() => document.querySelector('#skTabs [data-t=sword]').click()); await p.waitForTimeout(2500);
  const fS = await front('L'); ok('劍＋魔法：握劍的手是握拳動畫', fS && fS.g === 'fist', fS); await shot('4-sword');
  // 選劍分頁：手勢動畫層要藏起來（主選單才有選劍分頁）
  // ⑥ 離線／選畫質下載清單
  const qn = await dbg(`qpFxUrls('low', 'low').filter(u => /gesture_anim\\/\\w+\\.webp\\?v=/.test(u)).length`);
  ok('選畫質下載清單有 17 段手勢動畫（帶 ?v=）', qn === 17, qn);
  await p.evaluate(() => document.querySelector('#skTabs [data-t=help]').click()); await p.waitForTimeout(300);
  ok('說明分頁：手勢動畫層藏起來', await p.evaluate(() => document.getElementById('skHands').hidden));
  ok('console 錯誤 0', errs.length === 0, errs.slice(0, 5));
  await b.close(); return res;
}
(async () => {
  const kinds = WHICH === 'both' ? ['desktop', 'phone'] : [WHICH], out = [];
  for (const k of kinds) out.push(await run(k));
  out.push(await run(kinds[kinds.length - 1], { sword: 'ok', three: 'pinky' }));
  let bad = 0; for (const r of out) { console.log(`\n== ${r.kind}：通過 ${r.ok.length}、失敗 ${r.bad.length}`); for (const x of r.ok) console.log('  ✔ ' + x); for (const x of r.bad) console.log('  ✘ ' + x); bad += r.bad.length; }
  fs.writeFileSync(path.join(SHOT, 'result.json'), JSON.stringify(out, null, 1));
  srv.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); srv.close(); process.exit(2); });
