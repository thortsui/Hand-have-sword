// 手部辨識在遊戲裡的實際速度：畫面上一隻手／兩隻手 × 設定「手部辨識」品質優先／平衡／省電 × 鏡頭模式／森林模式（建模低／特效低）
// 用法：node tests/perf-breakdown-hands.js   → docs/experiments/perf_breakdown/data/hands_<gpu>.json
const fs = require('fs'), path = require('path'), X = require('./perf-breakdown-session.js');
const GPU = process.env.GPU || 'low', FR = +(process.env.FRAMES || 300), OUT = path.join(__dirname, '../docs/experiments/perf_breakdown/data');
(async () => {
  const rows = [];
  for (const mode of ['cam', 'forest']) for (const two of [false, true]) {
    const S = await X.open({ gpu: GPU, mode, q: 'low', fq: 'low', two }); await S.install(); await S.lock(); if (mode === 'forest') await S.mons(0); await S.p.waitForTimeout(2500);
    for (const lv of ['quality', 'balance', 'eco']) {
      await S.D(`SETTINGS.handPerf = '${lv}'; hpApply(); 1`); await S.p.waitForTimeout(7000);
      const m = await S.measure(lv, FR), r = { 模式: mode === 'cam' ? '鏡頭' : '森林', 影片裡的手: two ? 2 : 1, 設定: { quality: '品質優先', balance: '平衡', eco: '省電' }[lv], 看到幾隻手: m.state.hands, numHands: await S.D('HP_NH'), 第二個辨識器: await S.D('HP_ROI'), 每秒辨識: m.detHz, 每次ms: +m.state.msW.toFixed(1), 推論ms: +m.state.msR.toFixed(1), 來回ms: +m.state.rt.toFixed(1), 跳過張數: m.state.skip, 畫面fps: +m.fps.toFixed(1), 主執行緒整格ms: m.total.mean, GPU畫面ms: m.gpuTotal.med, 顯示卡行程CPU: m.proc.GPU, 網頁行程CPU: m.proc.renderer, wk: m.state.wk };
      rows.push(r); console.log(JSON.stringify(r));
    }
    await S.close();
  }
  fs.mkdirSync(OUT, { recursive: true }); fs.writeFileSync(path.join(OUT, `hands_${GPU}.json`), JSON.stringify({ date: new Date().toISOString(), gpu: GPU, rows }, null, 1));
})().catch(e => { console.error(e); process.exit(1); });
