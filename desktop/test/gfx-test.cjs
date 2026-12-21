// 顯示設定分級（main/gfx.cjs）的單元測試：顯示晶片名稱 → 等級、依實測 FPS 升降的規則。用法：node test/gfx-test.cjs
const G = require('../main/gfx.cjs'), fs = require('fs'), os = require('os'), path = require('path');
const f = path.join(os.tmpdir(), 'gfxtest-' + Date.now() + '.json'); let n = 0, bad = 0;
const ok = (name, c, x) => { n++; if (!c) bad++; console.log(c ? '✔' : '✘', name, x !== undefined ? JSON.stringify(x) : ''); };
const R = 'ANGLE (Intel, Intel(R) Iris(R) Xe Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)';
const sess = (fps, count = 70, force = null) => { const g = G.init(f, R, force); const lv = g.profile.level; for (let i = 0; i < count; i += 14) g.report(Array(14).fill(fps), 60); g.done(); return lv; };
// 分級表
const C = [['ANGLE (NVIDIA, NVIDIA GeForce RTX 4060 Laptop GPU Direct3D11 vs_5_0 ps_5_0, D3D11)', 3], ['ANGLE (Apple, ANGLE Metal Renderer: Apple M1, Unspecified Version)', 2], ['ANGLE (Apple, ANGLE Metal Renderer: Apple M2 Pro, Unspecified Version)', 3],
  ['ANGLE (Intel Inc., Intel(R) Iris(TM) Plus Graphics 640, OpenGL 4.1)', 1], ['ANGLE (Intel Inc., Intel(R) HD Graphics 4000, OpenGL 4.1)', 0], ['ANGLE (Intel Inc., Intel(R) Iris(TM) Graphics 6100, OpenGL 4.1)', 0], ['ANGLE (Intel Inc., Intel(R) UHD Graphics 630, OpenGL 4.1)', 1],
  ['ANGLE (Intel Inc., Intel(R) HD Graphics 530, OpenGL 4.1)', 1], ['ANGLE (Intel, Intel(R) HD Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)', 0], ['ANGLE (AMD, AMD Radeon Pro 5500M OpenGL Engine, OpenGL 4.1)', 3], ['ANGLE (AMD, AMD Radeon Pro 560X OpenGL Engine, OpenGL 4.1)', 2],
  ['ANGLE (ATI Technologies Inc., AMD Radeon HD 6750M OpenGL Engine, OpenGL 4.1)', 1], ['ANGLE (NVIDIA Corporation, NVIDIA GeForce GT 750M OpenGL Engine, OpenGL 4.1)', 1], ['ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero)), SwiftShader driver)', 0],
  ['ANGLE (Intel, Intel(R) Arc(TM) A770 Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)', 3], ['ANGLE (Intel, Intel(R) Arc(TM) Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)', 2], ['ANGLE (AMD, AMD Radeon(TM) Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)', 2], [R, 2], ['', 2],
  ['ANGLE (NVIDIA, NVIDIA GeForce GTX 1050 Ti Direct3D11 vs_5_0 ps_5_0, D3D11)', 3], ['ANGLE (AMD, Radeon RX 580 Series Direct3D11 vs_5_0 ps_5_0, D3D11)', 3], ['ANGLE (NVIDIA, NVIDIA GeForce MX150 Direct3D11 vs_5_0 ps_5_0, D3D11)', 2]];
for (const [r, want] of C) { const [lv, why] = G.classify(r); ok('分級 ' + (r.replace(/ANGLE \(|, D3D11\)|Direct3D11.*|, OpenGL.*|, Unspecified.*/g, '').slice(0, 60) || '（空）') + ' → ' + lv + '（' + why + '）', lv === want, want); }
// 升降
ok('第一次：Iris Xe 從 2 開始', sess(60, 0) === 2);
ok('短場（不到 1 分鐘）不判斷', (sess(20, 28), sess(60, 0)) === 2);
ok('一場慢 → 下次降到 1', (sess(30), sess(60, 0)) === 1);
const st1 = JSON.parse(fs.readFileSync(f)); ok('降下來後 cap＝1、fails＝1', st1.cap === 1 && st1.fails === 1, { cap: st1.cap, fails: st1.fails });
ok('在 cap 順 2 場：還是 1', (sess(60), sess(60), sess(60, 0)) === 1);
ok('順第 3 場 → 下次試 2', (sess(60), sess(60, 0)) === 2);
ok('試 2 又慢 → 回 1', (sess(30), sess(60, 0)) === 1);
const st2 = JSON.parse(fs.readFileSync(f)); ok('第二次被降：fails＝2（要連續順 6 場才再試）', st2.fails === 2 && st2.cap === 1, { cap: st2.cap, fails: st2.fails });
for (let i = 0; i < 5; i++) sess(60); ok('順 5 場：還是 1', sess(60, 0) === 1);
ok('順第 6 場 → 下次試 2', (sess(60), sess(60, 0)) === 2);
ok('這次 2 很順 → 再下一次 3（cap 已放寬到 2，所以停在 2）', (sess(60), sess(60, 0)) === 2);
ok('一場裡先慢後順（中位數順）不降', (() => { const g = G.init(f, R, null); g.report(Array(14).fill(20), 60); g.report(Array(14).fill(20), 60); g.report(Array(14).fill(20), 60); for (let i = 0; i < 6; i++) g.report(Array(14).fill(60), 60); g.done(); return sess(60, 0); })() === 2);
ok('最低一級還是慢：留在 0、不出錯', (() => { fs.unlinkSync(f); const R0 = 'ANGLE (Intel Inc., Intel(R) HD Graphics 4000, OpenGL 4.1)'; let g = G.init(f, R0, null); g.report(Array(40).fill(15), 60); g.done(); g = G.init(f, R0, null); return g.profile.level; })() === 0);
ok('手動指定不寫記錄', (() => { fs.unlinkSync(f); sess(60, 0); const g = G.init(f, R, 0); const r = g.report(Array(40).fill(10), 60); g.done(); return r === null && g.profile.level === 0 && sess(60, 0) === 2; })());
ok('quality 預設只決定一次', (() => { fs.unlinkSync(f); sess(30); sess(30); const g = G.init(f, R, null); return g.profile.level === 0 && g.profile.quality === 'mid'; })());
ok('換顯示晶片重新判斷', G.init(f, C[0][0], null).profile.level === 3);
try { fs.unlinkSync(f); } catch (e) {}
console.log(`\ngfx：${n} 項，通過 ${n - bad}、未過 ${bad}`); process.exit(bad ? 1 : 0);
