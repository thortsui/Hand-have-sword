// 13 種怪物在森林裡排成兩排截圖（低多邊形改造對照用）：node tests/lineup.js <port> <輸出資料夾> [bright]
const pw = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8985), OUT = process.argv[3] || '/data/lineup', BRIGHT = process.argv[4] === 'bright';
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.glb': 'model/gltf-binary' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); }); }).listen(port);
(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const pg = await b.newPage({ viewport: { width: 1400, height: 700 } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/index.html?sim`, { timeout: 120000 }); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 120000 });
  const info = await pg.evaluate(async (BRIGHT) => { const S = window.__sim; document.getElementById('panel').hidden = true; S.phoneLike(true); S.vr(true); S.vrView(0, 0, 0, -0.12);
    const ALL = ['slime', 'boss', 'bat', 'golem', 'eboss', 'icehog', 'crow', 'knight', 'fairy', 'lizard', 'mole', 'mirror', 'mimic', 'skeleton', 'jiangshi'];
    for (let i = 0; i < 80 && !S.dbg('!!VR.forest && !!GLBMON && ' + JSON.stringify(ALL) + '.every(t => GLBMON.has(t))'); i++) await new Promise(r => setTimeout(r, 250));
    S.dbg('MON.list.forEach(monFree); MON.list.length = 0; MON.queue = []; MON.breakT = 1e9; MON.packing = true;');
    const pos = [[-5.5, -7], [-3.2, -8.5], [-1.2, -6.5], [1.2, -8.5], [4.2, -9.5], [6.2, -7], [-6.5, -12], [-3.5, -13.5], [-1, -12], [1.6, -13], [4.2, -13.5], [7.5, -14], [0.2, -5], [-2.6, -4.6], [2.8, -4.8]];
    ALL.forEach((t, k) => S.dbg(`(() => { const m = monSpawn('${t}'); m.w.x = VR.px + ${pos[k][0]}; m.w.z = VR.pz + ${pos[k][1]}; m.sp = 0; m.under = false; })()`));
    S.dbg('MON.packing = false;');
    if (BRIGHT) S.dbg('VR.forest.root.children.forEach(o => { if (!o.isLight) o.visible = false; }); VR.scene.background = new THREE.Color(0xd8d4cc); VR.scene.fog = null;');
    for (let i = 0; i < 10; i++) { S.monTick(1 / 30); S.dbg('vrTick(1/30)'); }
    return S.dbg('MON.list.map(m => m.type + ":" + (m.m1 ? "m1" : m.mod ? "mod" : "old")).join(",")'); }, BRIGHT);
  await pg.waitForTimeout(400); await pg.screenshot({ timeout: 240000, path: path.join(OUT, BRIGHT ? 'lineup-bright.png' : 'lineup.png') });
  console.log(JSON.stringify({ info, errors: errs })); await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
