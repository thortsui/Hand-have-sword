// 快速版特效量測（2026-12-14）：精美版（classic）vs 快速版（fxq），每一招的 draw call、三角形、每格耗時、第一次施放卡頓
// 用法：node tests/fxq-bench.js [life|hitch|sheet|all] [CPU 降速倍數，預設 4] [只量這些 id，逗號分隔]
//   life ：每招整段播完（1/60 秒一格），記壽命、最多 draw call／三角形、平均每格耗時
//   hitch：每招開全新頁面，量第一次施放（含編著色器）跟第二次施放的毫秒數
//   sheet：對照圖 assets/concept/anime-v1/ingame/fx_對照.jpg
// 結果寫到 docs/experiments/fxq_bench/<模式>_<set>.json，並印出 Markdown 表格
// 無頭 Chromium＋SwiftShader（軟體算圖，筆電不會太熱）；CPU 降速用 DevTools 的 Emulation.setCPUThrottlingRate 模擬手機
// three.js 從 CDN 抓一次後存在 tests/.cache/（之後每一頁都用本機那份，不重複下載）
const path = require('path'), http = require('http'), fs = require('fs');
const pwPath = (() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const { chromium } = require(pwPath);
const root = path.join(__dirname, '..'), OUT = path.join(root, 'docs/experiments/fxq_bench');
const [mode = 'all', thr = '4', only = ''] = process.argv.slice(2);
const SETS = (process.env.FXQ_SETS || 'classic,fxq').split(',');
fs.mkdirSync(OUT, { recursive: true });
const types = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.glb': 'model/gltf-binary' };
const CDN = 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js', CACHE = path.join(__dirname, '.cache/three.module.min.js');
async function three() { if (!fs.existsSync(CACHE)) { fs.mkdirSync(path.dirname(CACHE), { recursive: true }); const r = await fetch(CDN); fs.writeFileSync(CACHE, Buffer.from(await r.arrayBuffer())); } return fs.readFileSync(CACHE); }
const srv = http.createServer((q, r) => { const f = path.join(root, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': types[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
const caseIds = () => { const src = fs.readFileSync(path.join(__dirname, 'fxq-cases.js'), 'utf8'); return src; };
(async () => {
  const T3 = await three();
  await new Promise(r => srv.listen(0, r)); const port = srv.address().port;
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  async function open(url, w = 360, h = 640) {
    const pg = await b.newPage({ viewport: { width: w, height: h } });
    await pg.route(/cdn\.jsdelivr\.net\/npm\/three@0\.170\.0\/build\/three\.module(\.min)?\.js/, rt => rt.fulfill({ status: 200, contentType: 'text/javascript', body: T3 }));
    const errs = []; pg.on('pageerror', e => errs.push(e.message)); pg.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') errs.push(m.text().slice(0, 300)); });
    const cdp = await pg.context().newCDPSession(pg); if (+thr > 1) await cdp.send('Emulation.setCPUThrottlingRate', { rate: +thr });
    await pg.goto(`http://localhost:${port}/tests/fxq-bench.html?${url}${/sty=/.test(url) ? '' : '&sty=' + (process.env.FXQ_STY || 'classic')}`);   // FXQ_STY：快速版配色用哪一種精美風格
    await pg.waitForFunction(() => window.__ready, null, { timeout: 900000 });
    const o = await pg.evaluate(() => window.__out); o.errs = errs.slice(0, 20); await pg.close(); return o;
  }
  const res = {};
  if (mode === 'life' || mode === 'all') {
    for (const s of SETS) { const o = await open(`set=${s}&mode=life${only ? '&ids=' + only : ''}${process.env.FXQ_WARM ? '&warm=1' : ''}${process.env.FXQ_Q ? '&' + process.env.FXQ_Q : ''}`); res['life_' + s] = o; fs.writeFileSync(path.join(process.env.FXQ_OUT || OUT, `life_${s}.json`), JSON.stringify(o, null, 1)); console.log('life', s, 'programs', o.programs, o.err || '', o.errs.length ? o.errs.slice(0, 3) : ''); }
  }
  if (mode === 'hitch' || mode === 'all') {
    const { CASES } = await import('file:///' + path.join(__dirname, 'fxq-cases.js').replace(/\\/g, '/'));
    const ids = only ? only.split(',') : CASES.map(c => c.id);
    for (const s of SETS) { const arr = []; for (const id of ids) { const o = await open(`set=${s}&mode=hitch&id=${id}`); arr.push(o.cases[0] || { id, err: o.err }); if (o.err) console.log('hitch err', s, id, o.err); }
      res['hitch_' + s] = arr; fs.writeFileSync(path.join(process.env.FXQ_OUT || OUT, `hitch_${s}.json`), JSON.stringify(arr, null, 1)); console.log('hitch', s, 'done'); }
  }
  if (mode === 'cover') {   // 大小對照（調快速版尺寸用）：同一招兩版畫面上占多大
    let lives = {}; try { lives = Object.fromEntries(JSON.parse(fs.readFileSync(path.join(OUT, 'life_classic.json'), 'utf8')).cases.map(c => [c.id, c.life])); } catch (e) {}
    const R = {}; for (const s of SETS) { const o = await open(`set=${s}&mode=cover&w=240&h=320&lives=${encodeURIComponent(JSON.stringify(lives))}${only ? '&ids=' + only : ''}`, 240, 320); R[s] = Object.fromEntries(o.cases.map(c => [c.id, c])); if (o.err) console.log(o.err); }
    fs.writeFileSync(path.join(OUT, 'cover.json'), JSON.stringify(R, null, 1));
    const m = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : 0;
    console.log('招式 | 寬 精/快 | 高 精/快 | 面積 精/快 | 寬比 高比');
    for (const id of Object.keys(R.classic || {})) { const a = R.classic[id], f = (R.fxq || {})[id] || { w: [], h: [], a: [] };
      console.log(`${id} | ${m(a.w).toFixed(2)}/${m(f.w).toFixed(2)} | ${m(a.h).toFixed(2)}/${m(f.h).toFixed(2)} | ${m(a.a).toFixed(3)}/${m(f.a).toFixed(3)} | ${(m(f.w) / Math.max(1e-3, m(a.w))).toFixed(2)} ${(m(f.h) / Math.max(1e-3, m(a.h))).toFixed(2)}`); }
  }
  if (mode === 'sheet') {
    const { CASES } = await import('file:///' + path.join(__dirname, 'fxq-cases.js').replace(/\\/g, '/'));
    const pick = only ? only.split(',') : CASES.map(c => c.id);
    const tat = {}; for (const c of CASES) tat[c.id] = /orb|bolt/.test(c.id) || c.up === 'seal' || c.up === 'ward' || c.up === 'ring' ? 0.6 : /meteor/.test(c.id) ? 0.9 : c.mod === 'dome' ? 0.5 : /Blizzard|Tornado|Cloud|Sandstorm/.test(c.fn) ? 1.5 : /IceStorm|Glacier|MagnetRocks/.test(c.fn) ? 2.4 : /Ultimate/.test(c.fn) ? 2.5 : /Quake/.test(c.fn) ? 1.1 : /wave/.test(c.id) ? 0.2 : /pillar|vortex/.test(c.id) ? 0.8 : 0.35;
    if (process.env.FXQ_T) for (const k in tat) tat[k] = +process.env.FXQ_T;   // 全部改在同一個時間點畫
    const cols = +(process.env.FXQ_COLS || 8), TW = 170, TH = 200, NS = (process.env.FXQ_SHEET_SETS || 'classic,fxq').split(',').length;
    const o = await open(`mode=sheet&sets=${process.env.FXQ_SHEET_SETS || 'classic,fxq'}&sty=${process.env.FXQ_STY || 'classic'}${process.env.FXQ_LABELS ? '&labels=' + encodeURIComponent(process.env.FXQ_LABELS) : ''}&ids=${pick.join(',')}&cols=${cols}&tw=${TW}&th=${TH}&tat=${encodeURIComponent(JSON.stringify(tat))}`, cols * TW * NS, 800);
    if (o.err) console.log('sheet err', o.err);
    const dir = path.join(root, 'assets/concept/anime-v1/ingame'); fs.mkdirSync(dir, { recursive: true });
    const f = path.join(dir, process.env.FXQ_SHEET || 'fx_對照.jpg'); fs.writeFileSync(f, Buffer.from(o.url.split(',')[1], 'base64')); console.log('寫入', f, o.errs.length ? o.errs.slice(0, 5) : '');
  }
  await b.close(); srv.close();
  // 表格
  if (res.life_classic && res.life_fxq) {
    const H = {}; for (const s of SETS) for (const r of (res['hitch_' + s] || [])) (H[r.id] ??= {})[s] = r;
    const F = Object.fromEntries(res.life_fxq.cases.map(r => [r.id, r]));
    console.log('\n| 招式 | 壽命 精/快 (s) | draw call 精/快 | 三角形 精/快 | 每格 ms 精/快 | 第一次施放 ms 精/快 | 第二次 ms 精/快 |\n|---|---|---|---|---|---|---|');
    for (const a of res.life_classic.cases) { const f = F[a.id] || {}, h = H[a.id] || {}; const hc = h.classic || {}, hf = h.fxq || {};
      console.log(`| ${a.id} | ${a.life ?? '—'} / ${f.life ?? '—'} | ${a.draws} / ${f.draws} | ${a.tris} / ${f.tris} | ${a.frameMs} / ${f.frameMs} | ${hc.first ?? ''} / ${hf.first ?? ''} | ${hc.second ?? ''} / ${hf.second ?? ''} |${a.err || f.err ? ' 錯誤：' + (a.err || '') + ' ' + (f.err || '') : ''}`); }
  }
})().catch(e => { console.error(e); process.exit(1); });
