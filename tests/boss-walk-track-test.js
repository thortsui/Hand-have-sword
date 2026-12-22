// Boss 模式：① 平台上哪裡都能走（柱子、欄杆、前緣會擋）② 巨人的球、雙球合擊會追玩家（2026-12-22 使用者）
// 用法：node tests/boss-walk-track-test.js [截圖資料夾]
const http = require('http'), fs = require('fs'), path = require('path'); let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), SHOT = process.argv[2] || ''; const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm', '.glb': 'model/gltf-binary', '.webp': 'image/webp', '.png': 'image/png', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => fs.readFile(path.join(ROOT, decodeURIComponent(q.url.split('?')[0])), (e, d) => { r.writeHead(e ? 404 : 200, { 'content-type': MIME[path.extname(q.url.split('?')[0])] || 'application/octet-stream' }); r.end(e ? '' : d); }));
let bad = 0; const ok = (n, c, x) => { if (!c) bad++; console.log(c ? '✓' : '✗', n, x === undefined ? '' : JSON.stringify(x)); };
srv.listen(0, async () => { const b = await pw.chromium.launch({ args: ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] }); try {
  const p = await b.newPage({ viewport: { width: 1280, height: 720 } }), er = []; p.on('pageerror', e => er.push(e.message.slice(0, 200))); p.on('console', m => { if (m.type() === 'error' && !/^INFO|favicon|Failed to load/.test(m.text())) er.push(m.text().slice(0, 250)); });
  const D = s => p.evaluate(s => window.__sim.dbg(s), s);
  await p.goto(`http://127.0.0.1:${srv.address().port}/index.html?sim&q=${process.argv[3] || 'low'}`); await p.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.dome && !!FOREST2'), null, { timeout: 40000, polling: 300 });
  await D(`(async () => { await bossLoad(); __sim.phoneLike(true); BOSS.want = true; try { __sim.vr(true); } finally { BOSS.want = false; } vrTick(1e-4); return BOSS.on; })()`);
  const go = (keys, n) => p.evaluate(([k, n]) => { const V = window.__sim.dbg('VR'); for (const q of k) V.keys[q] = true; for (let i = 0; i < n; i++) window.__sim.dbg('vrTick(1/30);0'); for (const q of k) V.keys[q] = false; return [+V.px.toFixed(2), +V.pz.toFixed(2)]; }, [keys, n]);
  const put = (x, z) => D(`VR.px=${x};VR.pz=${z};VR.yaw=0;vrTick(0);0`);
  // ① 走動
  await put(0, 0); const f = await go(['w'], 200); ok('往前走到平台前緣（停在巨人身體前）', Math.abs(f[1] + 4.2) < .05, f);
  await put(0, 0); const k = await go(['s'], 300); ok('往後走到平台後緣', k[1] > 14, k);
  await put(0, 11); const r = await go(['d'], 200), l = await go(['a'], 400); ok('左右走到欄杆', r[0] > 8.2 && l[0] < -8.2, [r, l]);
  await put(5, -2); const c1 = await go(['d'], 1); await put(5, -3.1); const c = await go(['d'], 150); ok('門樓柱子會擋住', c[0] < 7.4, c);
  // ② 追蹤：丟球的同時一直橫向／往後跑，量球離玩家的距離
  const chase = (cmd, dir, sec) => p.evaluate(([cmd, dir, sec]) => { const d = window.__sim.dbg; d('MON.hp=MON.maxHp;VR.px=' + -7 * dir[0] + ';VR.pz=' + (dir[1] ? -4 : 6) + ';BOSS.W.S.hold=true;0'); d(cmd); const h0 = d('BOSS.W.S.hitsTaken'); let t = 0, min = 99, spd = 0, M0 = null, M1 = null; const V = d('VR');
    for (; t < sec; t += 1 / 30) { V.px += dir[0] * 3.4 / 30; V.pz += dir[1] * 3.4 / 30; d('vrTick(1/30);__sim.monTick(1/30);0'); for (const o of d('BOSS.W.dbg.orbs()')) if (!o.held) min = Math.min(min, Math.hypot(o.P[0] - V.px, o.P[2] - V.pz)); const M = d('BOSS.W.S.comboOn?BOSS.W.S.comboM.toArray():null'); if (M) { M0 = M0 || M; M1 = M; } if (d('BOSS.W.S.hitsTaken') > h0) break; }
    return { 打中: d('BOSS.W.S.hitsTaken') > h0, 秒: +t.toFixed(1), 最近: +min.toFixed(2), 玩家: [+V.px.toFixed(1), +V.pz.toFixed(1)], 會合點移動: M0 && +Math.hypot(M1[0] - M0[0], M1[2] - M0[2]).toFixed(1) }; }, [cmd, dir, sec]);
  let q = await chase("BOSS.W.dbg.throwOrb(0,'R');0", [1, 0], 9); ok('橫向一直跑：球追上打中', q.打中, q);
  q = await chase("BOSS.W.dbg.throwOrb(1,'L');0", [0, 1], 9); ok('往後一直跑（18 公尺）：球追上打中', q.打中, q);
  q = await chase('BOSS.W.dbg.combo(1,2);0', [1, 0], 9); ok('雙球合擊：會合點跟著玩家走', q.打中 && q.會合點移動 > 4, q);
  // ③ 手機直拿：平台和巨人往後移 11 公尺，走動範圍要跟著移
  await p.setViewportSize({ width: 390, height: 844 }); await put(0, 0); await p.evaluate(() => { for (let i = 0; i < 5; i++) window.__sim.dbg('vrTick(1/30);__sim.monTick(1/30);0'); });
  const n1 = await go(['w'], 300), n2 = await go(['s'], 400); ok('直拿：前後走得到整個平台', n1[1] < -14 && n2[1] - n1[1] > 17, [n1, n2]); await p.setViewportSize({ width: 1280, height: 720 }); await p.evaluate(() => window.__sim.dbg('vrTick(1/30);__sim.monTick(1/30);0'));
  if (SHOT) { fs.mkdirSync(SHOT, { recursive: true }); for (const [n, x, z, yaw, pit, cmd, fr] of [['front', 0, -4.2, 0, .25, '0', 40], ['arm', 3, -4.2, 0, .2, 'BOSS.W.dbg.combo(0,1);0', 40], ['side', 7, 5, .4, .2, "BOSS.W.dbg.throwOrb(0,'R');0", 75], ['back', -5, 13, -.25, .1, "BOSS.W.dbg.throwOrb(2,'L');0", 75]]) { await D(`BOSS.W.S.aura=null;VR.px=${x};VR.pz=${z};VR.yaw=${yaw};VR.pitch=${pit};${cmd}`); await p.evaluate(n => { for (let i = 0; i < n; i++) window.__sim.dbg('vrTick(1/30);__sim.monTick(1/30);0'); }, fr); await p.addStyleTag({ content: '#title,#panel,#toast,#fpsHud,#monBanner{display:none!important}' }); await D(`renderer.autoClear=false;renderer.clear();renderer.render(VR.scene,VR.cam);renderer.render(scene,VR.cam);0`); await p.waitForTimeout(150); await p.screenshot({ path: SHOT + '/' + n + '.png' }); } }
  ok('頁面錯誤 0', !er.length, er.slice(0, 4)); console.log(bad ? '失敗 ' + bad : '全部通過');
} catch (e) { console.log('ERR', e.message.slice(0, 400)); bad++; } finally { await b.close(); srv.close(); process.exit(bad ? 1 : 0); } });
