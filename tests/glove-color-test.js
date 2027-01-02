// 手套換色測試（V0.3.62）：3D 手（tests/hand-rig.html）換膚色／手套顏色，走遊戲真的 Worker 程式（時間是模擬的，每張 33 毫秒）
//   三種背景（中、暗、亮），手張開、輕輕晃動。每一題：畫面先空一段（長度不一樣，碰到換色循環的不同位置）→ 手出現 60 張。量：幾張才看到、看到的比例。空畫面那段量假手。
//   最後一組「戴過手套再換沒戴的手」：固定在手套顏色時，沒戴手套的手進來多久看到
// 用法：node tests/glove-color-test.js <port>；環境變數 GAME 遊戲資料夾（拿舊版對照）、HP（quality／balance／eco／max）、SHARE=1 多人共用、L 長邊、SIZE 手的畫面寬、ARGS
let pw; for (const m of ['playwright', 'playwright-core', require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')]) try { pw = require(m); break; } catch (e) {}
const http = require('http'), fs = require('fs'), path = require('path'), E = process.env, port = +process.argv[2] || 8960, GAME = E.GAME || path.join(__dirname, '..');
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.css': 'text/css', '.png': 'image/png', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]); if (u === '/') u = '/index.html'; fs.readFile(path.join(GAME, u), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
(async () => {
  const b = await pw.chromium.launch({ args: (E.ARGS || '--use-angle=d3d11 --enable-gpu --ignore-gpu-blocklist').split(' ') }), p = await b.newPage({ viewport: { width: 1000, height: 500 } });
  await p.goto(`http://localhost:${port}/tests/hand-rig.html?nomp&game=${encodeURIComponent('hp=' + (E.HP || 'quality'))}`, { timeout: 120000 });
  await p.waitForFunction(() => window.ready && document.getElementById('game').contentWindow.__sim, null, { timeout: 180000 });
  const R = await p.evaluate(async ([L, SIZE, SHARE]) => {
    const S = document.getElementById('game').contentWindow.__sim; S.phoneLike(true); if (SHARE) S.share(true); const buf = await S.dbg('fetchModel(GMODEL)'), cfg = S.dbg('hpCfg()');
    const src = 'self.__t = 1;' + S.dbg('wkSrc()').replaceAll('performance.now()', '(self.__t += 0.001)') + ';const __om = self.onmessage; self.onmessage = e => { if (e.data.now) self.__t = e.data.now; return __om(e); };';
    rig.setColor = c => rig.scene.traverse(o => { if (o.isMesh || o.isSkinnedMesh) o.material.color.set(c); });
    const cv = document.createElement('canvas'); cv.width = 1280; cv.height = 720; const x = cv.getContext('2d'); let w, T;
    const wait = t => new Promise((ok, no) => { w.onmessage = e => { if (e.data.t === 'err') no(new Error(e.data.m)); else if (e.data.t === t) ok(e.data); }; });
    const make = async () => { if (w) w.terminate(); w = new Worker(URL.createObjectURL(new Blob([src], { type: 'text/javascript' }))); T = 1000; let q = wait('ready'); w.postMessage({ t: 'init', buf: new Uint8Array(buf).slice(), nh: cfg.nh, roi: cfg.roi, far: SHARE ? 1 : 0, max: !!cfg.max }); await q; if (cfg.roi) { q = wait('roiok'); w.postMessage({ t: 'roi' }); await q; } };
    const frame = async (on, bg) => { T += 33.3; x.fillStyle = bg; x.fillRect(0, 0, 1280, 720); if (on) { x.drawImage(rig.canvas, 640 - SIZE / 2, 360 - SIZE * 0.375, SIZE, SIZE * 0.75); } const q = wait('res'), bmp = await createImageBitmap(cv, { resizeWidth: L, resizeHeight: Math.round(L * 9 / 16), resizeQuality: 'medium' }); w.postMessage({ t: 'frame', bmp, full: true, now: T }, [bmp]); return (await q).r.landmarks.length; };
    const COL = { 沒戴手套: 0xd9a07a, 深膚色: 0x7a4a30, 藍手套: 0x2b62c4, 深藍: 0x1c2f66, 綠手套: 0x2f9a4a, 黑手套: 0x17181a, 灰手套: 0x8a8c90 }, md = a => { a = [...a].sort((p, q) => p - q); return a[a.length >> 1]; }, q9 = a => [...a].sort((p, q) => p - q)[Math.floor(a.length * 0.9)], out = {};
    const A = ['#6f7780', '#23272d', '#d9dcdf'].map(bg => [POSES.open, {}, bg]);
    await make(); let fk = 0, fn = 0;
    for (const [nm, c] of Object.entries(COL)) { rig.setColor(c); const f = [], sn = []; let k = 0; for (const [po, an, bg] of A) for (const gap of [3, 14, 21, 28, 35, 44]) { rig.scene.background = new rig.THREE.Color(bg); applyPose(po, { y: -0.01, ...an }); for (let i = 0; i < gap; i++) { const n = await frame(false, bg); if (i > 2) { fn++; fk += n; } } let a = 99, s = 0; for (let i = 1; i <= 60; i++) { applyPose(po, { y: -0.01, rx: 8 * Math.sin(i / 6), ry: 14 * Math.sin(i / 9), rz: 8 * Math.sin(i / 7 + gap) }); if (await frame(true, bg)) { s++; if (a === 99) a = i; } } f.push(a); sn.push(s / 60); k++; for (let i = 0; i < 20; i++) await frame(false, bg); }
      out[nm] = { 中位張: md(f), 九成張: q9(f), 沒看到: f.filter(v => v === 99).length + '/' + f.length, '看得到%': +(100 * sn.reduce((p, q) => p + q, 0) / sn.length).toFixed(1) }; }
    const sw = []; rig.scene.background = new rig.THREE.Color('#6f7780'); for (const c of [COL.藍手套, COL.綠手套, COL.黑手套]) { await make(); applyPose(POSES.open, { y: -0.01 }); rig.setColor(c); for (let i = 0; i < 80; i++) await frame(true, '#8a8f96'); rig.setColor(COL.沒戴手套); let a = 99; for (let i = 1; i <= 90; i++) if (await frame(true, '#8a8f96')) { a = i; break; } sw.push(a); }
    out.手套換成沒戴 = sw; out.空畫面假手 = fk + '/' + fn; return out; }, [+(E.L || 560), +(E.SIZE || 900), !!E.SHARE]);
  console.log(E.HP || 'quality', E.SHARE ? '多人' : '單人'); for (const [k, v] of Object.entries(R)) console.log(k, JSON.stringify(v)); await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
