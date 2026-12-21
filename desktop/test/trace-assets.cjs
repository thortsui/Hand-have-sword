// 打包清單有沒有漏：比對「遊戲實際讀過的檔」和「desktop/game/ 裡有的檔」
//   先跑（每一級畫質各一次；--root＝開發模式、從 repo 根目錄提供檔案，所以清單漏掉的檔也讀得到、流程不會中斷）：
//     node test/walkthrough.cjs --root --q=low    （mid／high／ultra 同樣各跑一次；第一次不加 --quick 把所有模式走完）
//   再跑：node test/trace-assets.cjs
//   印出：① 讀過但沒有打包的檔（＝漏包，要補進 build.mjs）② 打包了但這幾輪沒讀到的檔（分類統計，參考用：備用檔、沒走到的招式特效模組等）
'use strict';
const fs = require('fs'), path = require('path');
const OUT = path.join(__dirname, 'out'), GAME = path.join(__dirname, '..', 'game');
const bundled = new Set(JSON.parse(fs.readFileSync(path.join(GAME, '__files.json'), 'utf8')).files);
const got = new Set(), runs = [];
for (const f of fs.readdirSync(OUT)) { if (!/^(trace|walkthrough).*\.json$/.test(f)) continue; const j = JSON.parse(fs.readFileSync(path.join(OUT, f), 'utf8')); if (!Array.isArray(j.got)) continue; runs.push(`${f}（${j.got.length} 個檔）`); for (const g of j.got) got.add(g.replace(/^\/+/, '')); }
if (!runs.length) { console.error('test/out/ 裡沒有 trace-*.json／walkthrough-*.json：請先跑 walkthrough.cjs'); process.exit(2); }
const missing = [...got].filter(g => !bundled.has(g) && !g.startsWith('__desktop/')).sort();
const unused = [...bundled].filter(b => !got.has(b) && b !== '__vendor/map.json');
const by = {}; for (const u of unused) { const k = u.startsWith('__vendor/fonts') ? '標題字型分片（用到哪些字才載哪些）' : u.startsWith('__vendor/') ? '外部檔（備用）' : u.startsWith('fx3d/') ? 'fx3d 特效模組（沒走到的風格／招式）' : u.startsWith('old/') ? '舊版 V0.1.26' : u.startsWith('assets/models/') ? '模型' : u.startsWith('assets/ui/') ? '介面圖' : u.startsWith('assets/') ? '其他 assets' : '其他'; (by[k] = by[k] || []).push(u); }
console.log('依據：' + runs.join('、'));
console.log(`遊戲讀過 ${got.size} 個檔；打包了 ${bundled.size} 個檔`);
console.log(`① 讀過但沒有打包：${missing.length} 個` + (missing.length ? '\n   ' + missing.join('\n   ') : ''));
console.log(`② 打包了但沒讀到：${unused.length} 個`); for (const [k, v] of Object.entries(by)) console.log(`   ${k}：${v.length} 個` + (k === '模型' || k === '其他 assets' || k === '其他' ? '　' + v.slice(0, 40).join(', ') : ''));
process.exit(missing.length ? 1 : 0);
