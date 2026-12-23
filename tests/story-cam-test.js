// 劇情模式第一／第三人稱切換：鏡頭連續、有明顯往後拉（2026-12-23）
// 用法：node tests/story-cam-test.js [輸出.jpg]　OLD=<commit> 跑舊版對照（只印數字）
const http = require('http'), fs = require('fs'), path = require('path'), cp = require('child_process');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const R = path.join(__dirname, '..'), OUT = process.argv[2], OLD = process.env.OLD, M = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm' };
const oldH = OLD && cp.execSync(`git show ${OLD}:index.html`, { cwd: R, maxBuffer: 1 << 27 });
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); if (oldH && u === '/index.html') { r.writeHead(200, { 'Content-Type': 'text/html' }); return r.end(oldH); } fs.readFile(path.join(R, u), (e, d) => { r.writeHead(e ? 404 : 200, { 'Content-Type': M[path.extname(u)] || 'application/octet-stream' }); r.end(e ? '' : d); }); });
let bad = 0; const ok = (n, c, x) => { if (!c) bad++; console.log(c ? '✓' : '✗', n, x === undefined ? '' : JSON.stringify(x)); };
(async () => { await new Promise(r => srv.listen(0, r)); const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] }), er = [];
  const p = await (await b.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: 'block' })).newPage(); p.on('pageerror', e => er.push(e.message.slice(0, 200)));
  const D = s => p.evaluate(s => window.__sim.dbg(s), s);
  await p.goto(`http://127.0.0.1:${srv.address().port}/index.html?sim&qpick=0&q=low`); await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 120000 });
  await p.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); __sim.story('start'); }); await p.waitForFunction(() => window.__sim.dbg('!!(STORY.on && STORY.town && STORY.gate)'), null, { timeout: 90000 }); await p.waitForTimeout(3000);
  const shots = [], idx = k => D(`STORY.steps.findIndex(s=>s.k==='${k}')`);
  // 一格一格推，量鏡頭每格移動多少、轉多少；every 格拍一張
  // 一段在同一次呼叫裡推完（分開呼叫的話，遊戲自己的主迴圈會插進來多推）
  let last = null; const run = async (go, nm, sec, every) => { const r = await D(`(()=>{const o=[],S=[],row=()=>{const c=VR.cam,e=new THREE.Euler().setFromQuaternion(c.quaternion,'YXZ'),m=STORY.me&&STORY.me.obj;return [...c.position.toArray(),e.y,e.x,e.z,m&&m.visible?1:0,m?Math.hypot(c.position.x-m.position.x,c.position.z-m.position.z):-1,scene.visible?1:0,STORY.cm?1:0,m?new V3(m.position.x,1.2,m.position.z).project(VR.cam).x:9]};
      vrTick(1/30);const bf=row();${go};for(let n=0;n<${Math.round(sec * 30)};n++){vrTick(1/30);o.push(row());if(${OUT && nm ? 1 : 0}&&n%${every}===0){const f=renderer.autoClear;renderer.autoClear=true;renderer.render(VR.scene,VR.cam);renderer.autoClear=f;S.push([n,renderer.domElement.toDataURL('image/webp',.7)])}}return {o,S,bf}})()`);
    for (const [n, u] of r.S) shots.push([nm + ' ' + (n / 30).toFixed(1) + 's', u]); last = r.bf; return r.o; };
  const jump = (o, from = 0) => { let d = 0, a = 0; for (let n = from + 1; n < o.length; n++) { d = Math.max(d, Math.hypot(o[n][0] - o[n - 1][0], o[n][1] - o[n - 1][1], o[n][2] - o[n - 1][2])); for (const j of [3, 4]) { const x = o[n][j] - o[n - 1][j]; a = Math.max(a, Math.abs(Math.atan2(Math.sin(x), Math.cos(x)))); } } return [+d.toFixed(3), +(a * 57.3).toFixed(1)]; };
  const chk = (nm, o, before) => { const all = before ? [before, ...o] : o, j = jump(all); ok(`${nm}：鏡頭連續（每格移動 ≤ 0.2 公尺、轉 ≤ 7 度）、不歪`, j[0] <= .2 && j[1] <= 7 && o.every(q => Math.abs(q[5]) < 1e-3), j); };
  // ① 城門口：第一 → 第三
  let o = await run(`stGo(${await idx('gate')})`, '城門', 3.4, 12); chk('① 城門口 第一→第三人稱', o); ok('① 從眼睛開始（0.1 公尺內）、往後拉 ≥ 3 公尺', o[0][7] < .1 && o.at(-1)[7] >= 3, [o[0][7], o.at(-1)[7]].map(x => +x.toFixed(2)));
  ok('① 往後拉的過程距離一直變大', o.every((q, n) => !n || q[7] >= o[n - 1][7] - 1e-3)); ok('① 主角：在頭裡不畫、拉開後看得到', !o[0][6] && o.at(-1)[6] === 1);
  // ② 連印：第三 → 第一
  o = await run(`stGo(${await idx('chain')})`, '連印', 3.8, 13); chk('② 封城門 第三→第一人稱', o, last); ok('② 結束後是第一人稱：手看得到、主角藏起來、站在 z＝-7', o.at(-1)[8] === 1 && !o.at(-1)[6] && Math.abs(o.at(-1)[2] + 7) < .01 && !o.at(-1)[9]);
  // ③ 第五幕：戰鬥中隨便一個位置 → 第三
  o = await run(`stGo(${await idx('battle')});VR.px=4;VR.pz=-9;VR.yaw=.7;vrTick(1/30);const b0=row();stGo(${await idx('back')});o.push(b0)`, '第五幕', 7.6, 13); chk('③ 第五幕 第一→第三人稱', o);
  const mx = Math.max(...o.slice(60, 135).map(q => q[7])); ok('③ 往後拉 ≥ 3 公尺', mx >= 3, +mx.toFixed(2)); ok('③ 跟在主角後面，沒有穿過他（≥ 1.5 公尺）', o.slice(125).every(q => q[7] >= 1.5), +Math.min(...o.slice(125).map(q => q[7])).toFixed(2));
  ok('③ 拉開之後主角一直在畫面裡（直式手機）', o.slice(125).every(q => Math.abs(q[10]) < .8), +Math.max(...o.slice(125).map(q => Math.abs(q[10]))).toFixed(2));
  // ④ 結局：第三 → 第三（轉到正面）
  await run('STORY.gate.ice.slice()', '', 4.8, 1e9);   // 照真的流程：先劃開冰牆
  o = await run(`stGo(${await idx('ending')})`, '結局', 2.8, 10); chk('④ 結局 繞到正面', o, last); ok('④ 沒有穿過主角（≥ 1.5 公尺）', o.every(q => q[7] >= 1.5), +Math.min(...o.map(q => q[7])).toFixed(2));
  // ⑤ 中途跳過、離開
  await run(`stGo(${await idx('gate')})`, '', .5, 1e9); o = await run(`stGo(${await idx('battle')})`, '', .1, 1e9); ok('⑤ 中途跳到別段：鏡頭移動取消、手看得到', !o.at(-1)[9] && o.at(-1)[8] === 1);
  await run(`stGo(${await idx('gate')})`, '', .5, 1e9); o = await run('storyStop()', '', .1, 1e9); ok('⑤ 中途離開劇情：恢復正常', !o.at(-1)[9] && o.at(-1)[8] === 1);
  ok('頁面錯誤 0', !er.length, er.slice(0, 3));
  if (OUT) { await p.setContent('<canvas id=k></canvas>'); const d = await p.evaluate(async A => { const N = 9, W = 170, H = 368, k = document.getElementById('k'); k.width = W * N; k.height = H * Math.ceil(A.length / N); const x = k.getContext('2d'); x.font = '14px "Microsoft JhengHei"'; for (let n = 0; n < A.length; n++) { const im = new Image(); im.src = A[n][1]; await im.decode(); const X = n % N * W, Y = (n / N | 0) * H; x.drawImage(im, X, Y, W - 2, H - 2); x.fillStyle = '#000a'; x.fillRect(X, Y, W - 2, 20); x.fillStyle = '#fff'; x.fillText(A[n][0], X + 4, Y + 15); } return k.toDataURL('image/jpeg', .85); }, shots); fs.writeFileSync(OUT, Buffer.from(d.split(',')[1], 'base64')); }
  console.log(bad ? `未過 ${bad}` : '全部通過'); await b.close(); srv.close(); process.exit(bad ? 1 : 0); })().catch(e => { console.log('ERR', e.message.slice(0, 600)); process.exit(1); });
