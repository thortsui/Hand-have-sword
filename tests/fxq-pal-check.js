// 色表重構驗收（2026-12-14）：精美版改成讀 fx3d/fxpalette.js 之後，每一招的畫面要跟改之前「逐像素一模一樣」
// 用法：node tests/fxq-pal-check.js save   → 存基準（改之前跑一次）到 docs/experiments/fxq_bench/pal_base_<set>.json
//       node tests/fxq-pal-check.js check  → 跟基準比，列出不一樣的招式（全部一樣＝OK）
// set 預設 classic（精美版預設風格；seal／dome／stance 是三種風格共用的，也一起比到）；環境變數 FXQ_SET=fx1 可換
const path = require('path'), http = require('http'), fs = require('fs');
const pwPath = (() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const { chromium } = require(pwPath);
const root = path.join(__dirname, '..'), SET = process.env.FXQ_SET || 'classic', F = path.join(root, `docs/experiments/fxq_bench/pal_base_${SET}.json`);
const CF = path.join(__dirname, '.cache/three.module.min.js'); let T3 = null;   // three.js 本機快取（tests/fxq-bench.js 第一次跑會建；沒有就現在下載）
const types = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json' };
const srv0 = async () => { if (!fs.existsSync(CF)) { fs.mkdirSync(path.dirname(CF), { recursive: true }); fs.writeFileSync(CF, Buffer.from(await (await fetch('https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js')).arrayBuffer())); } T3 = fs.readFileSync(CF); };
const srv = http.createServer((q, r) => { const f = path.join(root, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': types[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(0, async () => { await srv0();
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const pg = await b.newPage({ viewport: { width: 200, height: 200 } });
  await pg.route(/cdn\.jsdelivr\.net\/npm\/three@0\.170\.0\/build\/three\.module(\.min)?\.js/, rt => rt.fulfill({ status: 200, contentType: 'text/javascript', body: T3 }));
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${srv.address().port}/tests/fxq-bench.html?set=${SET}&mode=hash&w=200&h=200`);
  await pg.waitForFunction(() => window.__ready, null, { timeout: 900000 });
  const o = await pg.evaluate(() => window.__out); await b.close(); srv.close();
  if (errs.length) console.log('頁面錯誤：', errs.slice(0, 5));
  if (process.argv[2] === 'save') { fs.mkdirSync(path.dirname(F), { recursive: true }); fs.writeFileSync(F, JSON.stringify(o.cases, null, 1)); console.log('基準已存：', o.cases.length, '招'); return; }
  const base = Object.fromEntries(JSON.parse(fs.readFileSync(F, 'utf8')).map(c => [c.id, c]));
  let bad = 0; for (const c of o.cases) { const b0 = base[c.id]; if (!b0 || JSON.stringify(b0.h) !== JSON.stringify(c.h) || c.err) { bad++; console.log('不一樣：', c.id, b0 && b0.h, c.h, c.err || ''); } }
  console.log(bad ? `有 ${bad} 招畫面不一樣` : `OK：${o.cases.length} 招 × 3 個時間點，逐像素一模一樣`);
});
