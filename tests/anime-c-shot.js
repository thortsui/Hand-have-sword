// 動漫風格 C（畫質低／中）商店街遊戲內截圖＋量測（headless Chromium，SwiftShader）
// 用法：node tests/anime-c-shot.js [輸出資料夾]   → <輸出>/street_ac_l.jpg、street_ac_m.jpg、stats.json
// 鏡頭：街頭（麵包店旁，眼高 1.6 m）往街道深處看，跟 assets/concept/anime-v1/C_street.jpg 同一種構圖（第一人稱、街道往遠方延伸）
// 驗收看數字（ac_ 材質網格數、toon 材質數、全黑比例、天空／路面平均色），不靠看截圖
const http = require('http'), fs = require('fs'), path = require('path');
let chromium; try { ({ chromium } = require('playwright')); } catch (e) { ({ chromium } = require(process.env.APPDATA + '/npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = 8981, OUT = process.argv[2] || path.join(ROOT, 'assets/models/src_lod/work/anime_c/shots');
fs.mkdirSync(OUT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp' };
// /B/… ＝改之前（git HEAD）的檔：assets/models/src_lod/work/anime_c/before/ 裡有就用那份（fx3d/*.js、lods.json），沒有就用專案的（模型檔一樣）
const BEFORE = path.join(ROOT, 'assets/models/src_lod/work/anime_c/before');
const srv = http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]), f;
  if (u.startsWith('/B/')) { const b = path.join(BEFORE, u.slice(3)); f = fs.existsSync(b) ? b : path.join(ROOT, u.slice(3)); } else f = path.join(ROOT, u); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
// node tests/anime-c-shot.js [輸出] perf → 另外量效能對照：寫實低／中（d=2 走寫實材質路徑＋street_l／_m，近似上線版的低／中）、動漫第一版、動漫第二版（目前檔）
const PERF = process.argv.includes('perf');
const CAM = [-3.2, 1.6, 1.0, 30, 1.5, -0.6, 62];
const PERF_CAMS0 = [CAM, [40, 1.6, 0.5, 80, 1.5, 0, 62], [113.5, 1.6, 0.4, 150, 1.5, 0, 62]];
const FCAMS = [[0, 1.6, 2, 0, 1.3, -20, 62], [0, 1.6, -30, 0, 1.3, -60, 62], [4, 1.6, -4, 13.5, 1.5, -14, 62]];   // 森林：起點、路中段、營火小木屋
const MCAMS = [[0, 2.2, 1.5, 0, 0.6, -8, 55]];
const JOBS = PERF ? ['l', 'm'].flatMap(lv => { const d = lv === 'l' ? 0 : 1, qq = lv === 'l' ? 'low' : 'mid', old = lv === 'l' ? 'street/street_l.glb' : 'street/street_m.glb'; return [
  // 改前＝git HEAD 的程式（/B/）＋HEAD 的 lods.json；改後＝目前的程式＋動漫檔
  { n: `perf_街道_改前${lv}`, q: `s=street&B=1&d=${d}&q=${qq}&glb=${old}` }, { n: `perf_街道_改後${lv}`, q: `s=street&d=${d}&q=${qq}&glb=street/street_ac_${lv}.glb` },
  { n: `perf_森林_改前${lv}`, q: `s=forest&B=1&d=${d}&q=${qq}`, cams: FCAMS }, { n: `perf_森林_改後${lv}`, q: `s=forest&d=${d}&q=${qq}`, cams: FCAMS },
  { n: `perf_開場_改前${lv}`, q: `s=title&B=1&d=${d}&q=${qq}&glb=${old}`, cams: [CAM] }, { n: `perf_開場_改後${lv}`, q: `s=title&d=${d}&q=${qq}&glb=street/street_ac_${lv}.glb`, cams: [CAM] },
  { n: `perf_怪物_改前${lv}`, q: `s=mon&B=1&d=${d}&q=${qq}`, cams: MCAMS }, { n: `perf_怪物_改後${lv}`, q: `s=mon&d=${d}&q=${qq}`, cams: MCAMS }]; })
 : process.argv.includes('trim') ? [
  // V0.3.13 商店街造型細節（STREET_TRIM_V0313.md）：四級 改前（old/V0.3.12 備份）／改後，截圖＋效能；低、中跑兩輪交錯（前後前後）減少雜訊
  ...[1, 2].flatMap(k => ['l', 'm'].flatMap(lv => { const d = lv === 'l' ? 0 : 1, qq = lv === 'l' ? 'low' : 'mid'; return [
    { n: `trim${k}_改前_${lv}`, q: `s=street&d=${d}&q=${qq}&glb=../../old/V0.3.12/assets/models/street/street_ac_${lv}.glb`, cams: PERF_CAMS0 },
    { n: `trim${k}_改後_${lv}`, q: `s=street&d=${d}&q=${qq}&glb=street/street_ac_${lv}.glb`, cams: PERF_CAMS0 }]; })),
  { n: 'trim1_改前_h', q: 's=street&d=2&q=high&glb=../../old/V0.3.12/assets/models/street/street.glb', cams: PERF_CAMS0 }, { n: 'trim1_改後_h', q: 's=street&d=2&q=high&glb=street/street.glb', cams: PERF_CAMS0 },
  { n: 'trim1_改前_u', q: 's=street&d=3&q=ultra&glb=../../old/V0.3.12/assets/models/street/street_u.glb', cams: PERF_CAMS0 }, { n: 'trim1_改後_u', q: 's=street&d=3&q=ultra&glb=street/street_u.glb', cams: PERF_CAMS0 },
] : process.argv.includes('hd') ? [
  // 寫實商店街（高、極高）改前（street/old/V0.3.11/street.glb）／改後（street.glb、street_u.glb）：截圖＋效能
  { n: 'hd_改前_高', q: 's=street&d=2&q=high&glb=street/old/V0.3.11/street.glb', cams: PERF_CAMS0 }, { n: 'hd_改後_高', q: 's=street&d=2&q=high&glb=street/street.glb', cams: PERF_CAMS0 },
  { n: 'hd_改前_極高', q: 's=street&d=3&q=ultra&glb=street/old/V0.3.11/street.glb', cams: PERF_CAMS0 }, { n: 'hd_改後_極高', q: 's=street&d=3&q=ultra&glb=street/street_u.glb', cams: PERF_CAMS0 },
] : process.argv.includes('all') ? [
  // 全部場景（總覽對照圖用）：每個場景低、中各一張；cam＝那個場景的鏡頭
  ...['l', 'm'].flatMap(lv => { const d = lv === 'l' ? 0 : 1, qq = lv === 'l' ? 'low' : 'mid'; return [
    { n: 'street_' + lv, q: `s=street&d=${d}&q=${qq}&glb=street/street_ac_${lv}.glb` },
    { n: 'forest_' + lv, q: `s=forest&d=${d}&q=${qq}`, cam: [0, 1.6, 2, 0, 1.3, -20, 62] },
    { n: 'gate_' + lv, q: `s=forest&d=${d}&q=${qq}`, cam: [0, 1.7, -6, 0, 2.5, 3, 62] },
    { n: 'title_' + lv, q: `s=title&d=${d}&q=${qq}&glb=street/street_ac_${lv}.glb` },
    { n: 'mon_' + lv, q: `s=mon&d=${d}&q=${qq}`, cam: [0, 2.2, 1.5, 0, 0.6, -8, 55] },
    { n: 'hum_' + lv, q: `s=hum&d=${d}&q=${qq}`, cam: [0, 1.9, 0.5, 0, 0.8, -8, 58] }]; }),
  // 改前（git HEAD 的程式＋lods.json，畫質低）
  { n: 'forest_old_l', q: 's=forest&B=1&d=0&q=low', cam: [0, 1.6, 2, 0, 1.3, -20, 62] }, { n: 'gate_old_l', q: 's=forest&B=1&d=0&q=low', cam: [0, 1.7, -6, 0, 2.5, 3, 62] }, { n: 'title_old_l', q: 's=title&B=1&d=0&q=low&glb=street/street_l.glb' },
  { n: 'mon_old_l', q: 's=mon&B=1&d=0&q=low', cam: [0, 2.2, 1.5, 0, 0.6, -8, 55] },
] : [{ n: 'street_ac_l', q: 'd=0&q=low&glb=street/street_ac_l.glb' }, { n: 'street_ac_m', q: 'd=1&q=mid&glb=street/street_ac_m.glb' }];
if (process.env.ONLY) { const keep = process.env.ONLY.split(','); for (let i = JOBS.length - 1; i >= 0; i--) if (!keep.includes(JOBS[i].n)) JOBS.splice(i, 1); }   // ONLY=forest_l,mon_l 只跑這幾個
const PERF_CAMS = [CAM, [40, 1.6, 0.5, 80, 1.5, 0, 62], [113.5, 1.6, 0.4, 150, 1.5, 0, 62]];   // 街頭、廣場、巷口（劇情鏡頭位置）
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
  const all = {};
  for (const j of JOBS) {
    const p = await b.newPage({ viewport: { width: 1280, height: 720 } }); const errs = [];
    p.on('pageerror', e => errs.push('PE ' + e.message)); p.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') errs.push('C ' + m.text().slice(0, 200)); });
    await p.goto(`http://127.0.0.1:${PORT}/tests/anime-c-shot.html?${j.q}&w=1280&h=720`); try { await p.waitForFunction('window.ready', null, { timeout: +(process.env.WAIT || 300000) }); } catch (e) { console.log('沒載完', j.n, JSON.stringify(errs.slice(0, 8))); await p.close(); continue; }
    await p.evaluate(c => window.place(...c), j.cam || CAM); await p.evaluate(() => window.shot());
    if (process.argv.includes('hd') || process.argv.includes('trim')) { if (process.env.SHOTCAM) { await p.evaluate(c => window.place(...c), JSON.parse(process.env.SHOTCAM)); await p.evaluate(() => window.shot()); } await p.screenshot({ path: path.join(OUT, j.n + '.jpg'), type: 'jpeg', quality: 90 }); const st = await p.evaluate(() => window.stats()); const r = []; for (const c of j.cams) { await p.evaluate(c => window.place(...c), c); r.push(await p.evaluate(n => window.perf(n), process.argv.includes('trim') ? 15 : 10)); }
      all[j.n] = { calls: st.calls, tris: st.tris, glbOk: st.glbOk, black: st.blackFrac, perf: r, errs }; console.log(j.n, JSON.stringify(all[j.n])); await p.close(); continue; }
    if (PERF) { const r = []; for (const c of (j.cams || PERF_CAMS)) { await p.evaluate(c => window.place(...c), c); r.push(await p.evaluate(() => window.perf(15))); } all[j.n] = { perf: r, errs }; console.log(j.n, JSON.stringify(all[j.n])); await p.close(); continue; }
    await p.screenshot({ path: path.join(OUT, j.n + '.jpg'), type: 'jpeg', quality: 90 });
    all[j.n] = Object.assign(await p.evaluate(() => window.stats()), { errs });
    console.log(j.n, JSON.stringify(all[j.n]));
    await p.close();
  }
  fs.writeFileSync(path.join(OUT, PERF ? 'perf.json' : process.argv.includes('trim') ? 'trim.json' : 'stats.json'), JSON.stringify(all, null, 1));
  await b.close(); srv.close(); process.exit(0);
})();
