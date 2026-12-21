// 三種殭屍的截圖（2026-12-21）：每個畫質一張「三種並排」（真的在遊戲街道裡、同一個光）＋街景（混在一起追車）
// 用法：node tests/zombie-kinds-shot.js [low,mid,high,ultra] <輸出資料夾>（軟體繪圖，DGX Docker 可跑）
//   輸出 kinds_<畫質>.png（正面走路、斜側面走路另一格、攻擊、炸飛，各三隻）、horde_<畫質>.png、head_<畫質>.png（臉部近拍）；拼圖用 docs/experiments/zombie_3kinds/README.md 寫的指令
const path = require('path'), http = require('http'), fs = require('fs');
const { chromium } = require((() => { try { return require.resolve('playwright'); } catch (e) { return path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'); } })());
const root = path.join(__dirname, '..'), LVS = (process.argv[2] || 'low,mid,high,ultra').split(','), OUT = process.argv[3] || 'shots-kinds'; fs.mkdirSync(OUT, { recursive: true });
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.wasm': 'application/wasm', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp' };
const srv = http.createServer((q, r) => { let f = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep)) f += 'index.html'; fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); });
srv.listen(0, async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  for (const lv of LVS) {
    const ctx = await b.newContext({ viewport: { width: 1200, height: 560 }, serviceWorkers: 'block' }), pg = await ctx.newPage(); pg.on('pageerror', e => console.log('錯誤', e.message));
    await pg.goto(`http://127.0.0.1:${srv.address().port}/index.html?sim&nofps&q=${lv}`, { waitUntil: 'load', timeout: 180000 });
    await pg.waitForFunction(() => window.__sim && window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.dome && !!FOREST2'), null, { timeout: 300000, polling: 500 });
    const D = s => pg.evaluate(x => window.__sim.dbg(x), s), save = (n, u) => fs.writeFileSync(path.join(OUT, `${n}_${lv}.png`), Buffer.from(u.split(',')[1], 'base64'));
    await D(`(async () => { await zbLoad(); await zbModel(); __sim.phoneLike(true); ZB.want = true; try { __sim.vr(true); } finally { ZB.want = false; } ZB.W.setAdaptive(false); MON.hp = 1e6; for (let i = 0; i < 240; i++) { vrTick(1 / 30); __sim.monTick(1 / 30); } return 0; })()`);
    const snap = (w, h, cam) => `(() => { renderer.setPixelRatio(1); renderer.setSize(${w}, ${h}, false); const c = new THREE.PerspectiveCamera(${cam.fov}, ${w} / ${h}, 0.05, 200); c.position.set(${cam.p}); c.lookAt(${cam.t}); if (${cam.k ? 1 : 0}) c.position.z += window.__kz + 6; c.updateMatrixWorld(); renderer.render(VR.scene, c); return renderer.domElement.toDataURL('image/png'); })()`;
    save('horde', await D(snap(1200, 640, { fov: 62, p: '0.9, 2.75, -0.6', t: '0, 0.9, -9' })));
    // 並排：清空，放 12 隻，自己指定種類、位置、動作格
    await D(`(() => { const W = ZB.W, a = W._a; W.setTarget(0); W.reset(); const ob = W.obstacles(); let z = -5; while (z > -40 && ob.some(o => o[0] < 3.6 && o[1] > -3.6 && o[2] < z + 1.6 && o[3] > z - 1.6)) z -= 0.5; window.__kz = z;   /* 找一段沒有廢棄車的路 */ W.crowd(12, 0, z, 0.5); let n = 0; for (let i = 0; i < a.st.length && n < 12; i++) if (a.st[i] === 1) { const g = n >> 2, k = n % 3, q = Math.floor(n / 3);
        a.KD[i] = k; a.TI[i] = 0; a.SC[i] = 1; a.GAIN[i] = 0; a.WK[i] = 0; a.ASP[i] = 1; a.X[i] = (q - 1.5) * 1.95 + (k - 1) * 0.62; a.Z[i] = z; a.AK[i] = q === 2 ? 1 : 0; a.AP[i] = [0.22, 0.7, 0.42, 0.95][q]; n++; }
      W.S.V = 0; W.tick(1e-6, { px: 99, spawnOn: false }); let j = 0; for (let i = 0; i < a.st.length && j < 12; i++) if (a.st[i] === 1) { const q = Math.floor(j / 3); a.AK[i] = q === 2 ? 1 : q === 3 ? 2 : 0; a.AP[i] = [0.22, 0.7, 0.42, 0.3][q]; j++; } W.crowd(0, 0, 0); W.root.getObjectByName('zbTruck').visible = false; W.root.children.forEach(o => { if (o.isMesh && !o.isInstancedMesh && Math.abs(o.position.y - 0.42) < 1e-6) o.visible = false; }); return 0; })()`);   // 並排時把皮卡藏起來
    console.log(lv, '動畫格', JSON.stringify(await D("ZB.W.root.children.filter(o => o.name === 'zbHorde').map(o => [o.userData.kind, Array.from(o.geometry.attributes.zf.array.slice(0, o.count)).map(x => +x.toFixed(1))])")));
    save('kinds', await D(snap(1200, 330, { fov: 13.5, p: '0, 1.9, 3.2', t: '0, 0.87, -6', k: 1 })));
    save('side', await D(snap(1200, 330, { fov: 16, p: '4.4, 2.2, 1.5', t: '0, 0.87, -6', k: 1 })));
    save('back', await D(snap(1200, 330, { fov: 16, p: '2.5, 2.2, -14.5', t: '0, 0.87, -6', k: 1 })));
    save('head', await D(snap(900, 330, { fov: 9.5, p: '-2.6, 2.0, 0', t: '-2.92, 1.5, -6', k: 1 })));
    console.log(lv, '好'); await ctx.close();
  }
  await b.close(); srv.close();
});
