// 臉形候選在「遊戲開場」裡的樣子（2026-12-14，src/face_shape_adjust.py 的配套）：
//   用遊戲本身（index.html，開場動畫＝主選單背景，主角被轉成動漫風 MeshToonMaterial）載入候選 GLB，鏡頭改成主角臉部近拍，每個候選拍一張。
//   做法：本機伺服器把 assets/models/chars/01-hero.glb（?q=high 載的就是它）換成候選檔；等主角載好、動畫跑 2.5 秒後把開場的 update 凍結（dt＝0），
//   鏡頭放在兩眼中心正前方 0.9 m（方向＝眼球中心 → 睫毛中心，水平），視角 16°。
// 用法（需要全域 playwright）：
//   NODE_PATH="$(npm root -g)" node tests/face-shape-title.js <輸出資料夾> <後綴1,後綴2,...>   （空字串＝原主角，例 ",_fsA,_fsB"）
//   → <輸出資料夾>/title_<後綴或 orig>.png（正面）、title_<…>_q34.png（3/4，往主角右邊轉 35°）
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), OUT = process.argv[2] || '.', SUF = (process.argv[3] ?? ",_fsA").split(',');
const PORT = +(process.env.PORT || 8971);
const types = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.png': 'image/png', '.jpg': 'image/jpeg', '.css': 'text/css', '.wasm': 'application/wasm', '.task': 'application/octet-stream' };
let cur = '';
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]); if (u.endsWith('/')) u += 'index.html';
  const m = u.match(/\/assets\/models\/chars\/01-hero(_m)?\.glb$/);
  if (m && cur) u = `/assets/models/chars/01-hero${cur}${m[1] || ''}.glb`;     // 主角換成候選（手機版 _m 也換）
  fs.readFile(path.join(root, u), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': types[path.extname(u)] || 'application/octet-stream' }); r.end(d); } });
}).listen(PORT);
(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  for (const s of SUF) {
    cur = s;
    const ctx = await b.newContext({ viewport: { width: 900, height: 900 }, serviceWorkers: 'block' });
    const pg = await ctx.newPage();
    pg.on('pageerror', e => console.log('ERR', e.message.slice(0, 200)));
    await pg.goto(`http://localhost:${PORT}/index.html?q=high`, { waitUntil: 'load' });
    // 等開場與主角（hero01_eyes）載好
    await pg.waitForFunction(() => { const T = window.__title; if (!T || !T.api) return false; let ok = false; T.api.scene.traverse(o => { if (/hero01_eyes/.test(o.name)) ok = true; }); return ok; }, null, { timeout: 240000, polling: 1000 });
    await pg.waitForTimeout(2500);
    const info = await pg.evaluate(() => {
      const A = window.__title.api, cam = A.cam, orig = A.update.bind(A); let eyes = null, lash = null;
      A.scene.traverse(o => { if (/hero01_eyes/.test(o.name)) eyes = o; if (/hero01_eyelashes/.test(o.name)) lash = o; });
      const V = cam.position.constructor;
      const center = (m) => { const v = new V(), s = new V(); const n = m.geometry.attributes.position.count; for (let i = 0; i < n; i += 3) { m.getVertexPosition(i, v); m.localToWorld(v); s.add(v); } return s.multiplyScalar(1 / Math.ceil(n / 3)); };
      window.__fsAng = 0;
      A.update = (dt, a) => {
        orig(window.__fsFreeze ? 0 : dt, a);
        const c = center(eyes), f = center(lash).sub(c); f.y = 0; f.normalize();
        const up = new V(0, 1, 0), side = new V().crossVectors(up, f), ang = window.__fsAng;
        const dir = f.clone().multiplyScalar(Math.cos(ang)).addScaledVector(side, Math.sin(ang));
        const tgt = c.clone().add(new V(0, -0.055, 0));
        cam.position.copy(tgt).addScaledVector(dir, 0.9).add(new V(0, 0.01, 0)); cam.lookAt(tgt); cam.fov = 16; cam.updateProjectionMatrix();
      };
      window.__fsFreeze = true;
      // 選單、按鈕等 DOM 蓋在畫布上 → 除了畫布和它的祖先，全部藏起來
      const cv = [...document.querySelectorAll('canvas')].sort((x, y) => y.width * y.height - x.width * x.height)[0];
      for (const el of document.body.querySelectorAll('*')) if (el !== cv && !el.contains(cv) && !cv.contains(el)) el.style.visibility = 'hidden';
      return { eyes: eyes.name, lash: lash && lash.name };
    });
    for (const [ang, tag] of [[0, ''], [-35 * Math.PI / 180, '_q34']]) {
      await pg.evaluate(v => { window.__fsAng = v; }, ang);
      await pg.waitForTimeout(1200);
      const f = path.join(OUT, `title_${s ? s.replace(/^_/, '') : 'orig'}${tag}.png`);
      await pg.screenshot({ path: f });
      console.log('存', f, JSON.stringify(info));
    }
    await ctx.close();
  }
  await b.close(); srv.close();
})();
