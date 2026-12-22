// 快速版特效（fx3d/fxq/）遊戲內對照測試（2026-12-14）：同一串招式，精美版（?fxq=0）跟快速版（?fxq=1）打到怪的「命中／傷害事件」必須一模一樣
// 做法：?sim 測試模式＋怪物模式，固定位置放 4 隻怪；每一招用 __sim.castName 放出去，再用固定步長（1/60 秒）推 4 秒，
//   把 monHurt 包一層記下每一次（第幾格、哪隻怪、傷害、元素、是否直擊）；兩版的紀錄逐筆比對。
//   亂數：遊戲用的 Math.random 換成固定種子；特效模組（呼叫堆疊裡有 /fx3d/ 的）用另一條亂數 → 特效換了也不會打亂遊戲的亂數
//   另外記：特效模組有沒有出錯（fx3dErr）、每一招放完場上還留幾個 3D 特效、模組實際載入的路徑
// VS=neo：改成比「原本風格」跟「新版」（特效畫質都是高），兩邊的命中／傷害必須一樣
// 用法：node tests/fxq-game-test.js [每招推幾格，預設 240] [最多幾招，預設 60]（FXQ_GAME_OUT＝結果 JSON 路徑；V0.3.14 起快速版那一邊是 q=low＝低畫質卡片球）
const path = require('path'), http = require('http'), fs = require('fs');
const pwPath = (() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })();
const { chromium } = require(pwPath);
const root = path.join(__dirname, '..'), STEPS = +(process.argv[2] || 240), MAXN = +(process.argv[3] || 60);
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webmanifest': 'application/manifest+json', '.wasm': 'application/wasm' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
const SEED = `(() => { const mk = s => () => { s = (s * 16807) % 2147483647; return s / 2147483647; }; let g = mk(12345), f = mk(777); const p0 = performance.now.bind(performance), d0 = Date.now; performance.now = () => window.__VT ?? p0(); Date.now = () => window.__VT != null ? 1.7e12 + __VT : d0();   /* 測試開始後時鐘固定、每一招重設亂數：不受載入快慢影響 */ window.__reseed = () => { g = mk(12345); f = mk(777); };
  Math.random = () => (new Error().stack.includes('/fx3d/') ? f() : g()); })();`;
async function run(b, port, fxq) {
  const ctx = await b.newContext({ viewport: { width: 360, height: 640 }, serviceWorkers: 'block' });
  await ctx.addInitScript(SEED);
  const p = await ctx.newPage(), errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(`http://127.0.0.1:${port}/index.html?sim&${process.env.VS ? `fxq=0&q=high&fxver=${fxq ? process.env.VS : 'classic'}` : `fxq=${fxq}&q=${fxq ? 'low' : 'high'}`}`, { waitUntil: 'load', timeout: 180000 });
  await p.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.storm && !!FX3X.fuse && !!FX3X.seal && !!FX3X.stance && !!FX3X.dome'), null, { timeout: 300000, polling: 500 });
  const out = await p.evaluate(({ STEPS, MAXN }) => {
    const D = __sim.dbg, info = { fxq: D('FXQ_ON'), path: D('fxPath("fire") + " " + fxPath("seal")') };
    window.__VT = 1e5; __reseed(); __sim.monster(true); __sim.set([]);
    D(`window.__LOG = []; window.__F = 0; monHurt = (o => function (m, dmg, el, hit, nc) { __LOG.push([__F, MON.list.indexOf(m), +(+dmg).toFixed(5), el, hit ? 1 : 0]); return o.apply(this, arguments); })(monHurt); 0`);
    // 挑招：每一種（kind, el, 多屬性與否）取第一招，最多 MAXN 招
    const seen = new Set(), list = [];
    const ELOF = n => D(`(SKILLS.find(q => q.name === ${JSON.stringify(n)}) || {}).el`);
    for (const s of __sim.skills()) { const k = s.kind + '|' + ELOF(s.name) + '|' + (s.multiEl ? 'm' : '') + '|' + Math.min(3, s.seq.length); if (seen.has(k)) continue; seen.add(k); list.push(s.name); if (list.length >= MAXN) break; }
    // 另外直接呼叫遊戲的施放函式（不用手勢）：元素爆發、漩渦、丟法陣、八種融合大招、飛行彈、劍氣
    const FUS = ['蒸氣爆炸', '電漿爆', '冰晶雷暴', '熔岩爆', '冰岩崩', '磁暴岩', '巨岩爆', '暴風雪'];
    for (let el = 0; el < 5; el++) for (const k of ['nova', 'vortex', 'sealthrow']) list.push({ n: k + el, f: () => __sim.cast(k, el, 0, 0) });
    for (const n of FUS) list.push({ n: '融合:' + n, f: () => __sim.fuse(n, 0, 0) });
    for (let el = 0; el < 5; el++) list.push({ n: 'shoot' + el, f: () => { __sim.shoot3(-0.5, 0, 0, 1, 0, 0, el); __sim.shoot3(0, -0.5, 0, 0, 1, 0, el); } });
    for (let el = 0; el < 5; el++) for (const th of [false, true]) list.push({ n: 'wave' + el + (th ? 't' : ''), f: () => __sim.waveAt(el, -0.3, 0, th) });
    const res = [];
    for (const name of list) {
      D('monClear(); MON.queue.length = 0; MON.breakT = 1e9; 0');
      const [L0, R0, B0, T0] = D('[ortho.left, ortho.right, ortho.bottom, ortho.top]');   // 怪物鋪滿畫面（5×5），不管招式打哪裡都打得到
      for (let i = 0; i < 5; i++) for (let j = 0; j < 5; j++) __sim.monSpawn('slime', L0 + (R0 - L0) * (0.1 + 0.2 * i), B0 + (T0 - B0) * (0.1 + 0.2 * j));
      D('for (const m of MON.list) { m.hp = 99; } 0');
      __LOG.length = 0; window.__F = 0; __reseed();
      let r; try { r = typeof name === 'string' ? __sim.castName(name, 0, 0) : (name.f(), 'ok'); } catch (e) { r = 'err:' + e.message; }
      for (let i = 0; i < STEPS; i++) { window.__F = i; window.__VT += 1000 / 60; __sim.step(1 / 60); }   // step＝跟遊戲一樣：tickFire（飛行中的球、射擊）＋特效時間軸＋怪物
      res.push({ name: typeof name === 'string' ? name : name.n, r, log: __LOG.slice(), live: D('fx3dLive.length'), hp: D('MON.list.map(m => +m.hp.toFixed(4))') });
      D('for (const e of fx3dLive.slice()) fx3dKill(e); 0');
    }
    info.fx3dErr = D('fx3dErr.slice()');
    return { info, res };
  }, { STEPS, MAXN });
  out.errs = errs.slice(0, 10); await ctx.close(); return out;
}
srv.listen(0, async () => {
  const port = srv.address().port, b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const A = await run(b, port, 0), B = await run(b, port, 1), A2 = process.env.TWICE ? await run(b, port, 0) : null;
  await b.close(); srv.close();
  console.log('精美版：', JSON.stringify(A.info), A.errs); console.log('快速版：', JSON.stringify(B.info), B.errs);
  const cmp = (X, Y, lab) => { let bad = 0, ev = 0; for (let i = 0; i < X.res.length; i++) { const a = X.res[i], c = Y.res[i]; ev += a.log.length; const same = JSON.stringify(a.log) === JSON.stringify(c.log) && JSON.stringify(a.hp) === JSON.stringify(c.hp);
      if (!same) { bad++; console.log(`  ✗ ${a.name}：${lab[0]} ${a.log.length} 筆、${lab[1]} ${c.log.length} 筆；第一筆不同：`, a.log.find((x, k) => JSON.stringify(x) !== JSON.stringify(c.log[k])), c.log.find((x, k) => JSON.stringify(x) !== JSON.stringify(a.log[k]))); } }
    return { bad, ev }; };
  if (A2) { const r = cmp(A, A2, ['第一次', '第二次']); console.log(`精美版自己跑兩次：${A.res.length} 招，不一樣 ${r.bad} 招（確認測試本身可重現）`); }
  const r = cmp(A, B, ['精美版', '快速版']);
  console.log(`\n${A.res.length} 招、共 ${r.ev} 筆命中事件；精美版 vs 快速版 不一樣的招數：${r.bad}`);
  console.log('招式：', A.res.map(x => `${x.name}(${x.log.length})`).join('、'));
  fs.writeFileSync(process.env.FXQ_GAME_OUT || path.join(root, 'docs/experiments/fxq_bench/game_test.json'), JSON.stringify({ A: A.info, B: B.info, res: A.res.map((a, i) => ({ name: a.name, r: a.r, n: a.log.length, same: JSON.stringify(a.log) === JSON.stringify(B.res[i].log), liveA: a.live, liveB: B.res[i].live })) }, null, 1));
});
