// 用法：node repro.js <root> <fq,..> <q> <outdir> [tag]
const http = require('http'), fs = require('fs'), path = require('path');
const pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'));
const ROOT = process.argv[2], FQS = (process.argv[3] || 'low,mid,high').split(','), Q = process.argv[4] || 'low', OUT = process.argv[5], TAG = process.argv[6] || 'r', PORT = 8931;
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.wasm': 'application/wasm', '.ktx2': 'image/ktx2' };
const OLDF = {}; if (process.env.OLD) for (const f of ['index.html', 'fx3d/classic/fire.js', 'fx3d/fire.js', 'fx3d/fx1/fire.js']) OLDF['/' + f] = require('child_process').execSync(`git show HEAD:${f}`, { cwd: ROOT, maxBuffer: 1 << 27 });
const srv = http.createServer((q, r) => { const u0 = q.url.split('?')[0]; if (OLDF[u0]) { r.writeHead(200, { 'Content-Type': MIME[path.extname(u0)] }); r.end(OLDF[u0]); return; } let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep)) f = path.join(f, 'index.html');
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Cache-Control': 'no-cache' }); r.end(d); }); }).listen(PORT);
const OPEN = [[0, 0, 0], [0.025, 0.02, -0.005], [0.045, 0.045, -0.01], [0.06, 0.07, -0.015], [0.07, 0.09, -0.02],
  [0.025, 0.09, 0], [0.03, 0.13, -0.005], [0.033, 0.155, -0.008], [0.035, 0.175, -0.01],
  [0.003, 0.095, 0], [0.003, 0.14, -0.005], [0.003, 0.168, -0.008], [0.003, 0.19, -0.01],
  [-0.017, 0.09, 0], [-0.02, 0.13, -0.005], [-0.022, 0.155, -0.008], [-0.024, 0.175, -0.01],
  [-0.035, 0.08, 0], [-0.042, 0.11, -0.005], [-0.046, 0.128, -0.008], [-0.05, 0.145, -0.01]];
const ASP = 640 / 480;
function mp(hands) { const r = { landmarks: [], worldLandmarks: [], handedness: [] };
  for (const h of hands) { const S = (h.sc || 1) * 0.3 / 0.19, sg = h.back ? -1 : 1, P = h.P.map(([x, y, z]) => [h.mir ? -x : x, y, z]);
    r.landmarks.push(P.map(([x, y, z]) => ({ x: h.cx + sg * x * S / ASP, y: h.cy - (y - 0.07) * S, z: z * S })));
    r.worldLandmarks.push(P.map(([x, y, z]) => ({ x, y: -y, z: sg * z }))); r.handedness.push([{ categoryName: h.mir ? 'Left' : 'Right', score: 0.98 }]); }
  return r; }
const D = (p, src) => p.evaluate(s => window.__sim.dbg(s), src);
(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  for (const fq of FQS) {
    const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, serviceWorkers: 'block' }), p = await ctx.newPage(), errs = [];
    p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0, 300))); p.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') errs.push(m.type() + ': ' + m.text().slice(0, 300)); });
    await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&qpick=0&q=${Q}&fq=${fq}`, { waitUntil: 'load', timeout: 180000 });
    await p.waitForFunction(() => window.__runeOK && window.__sim, null, { timeout: 300000, polling: 500 });
    await p.evaluate(() => { __sim.phoneLike(true); __sim.vr(true); __sim.vrView(0, 0, 0, -0.05); });
    await p.waitForFunction(() => window.__sim.dbg('VRH.st >= 2 && (VRH.st === 3 || (VRH.pool[0] && VRH.pool[0].ok))'), null, { timeout: 120000, polling: 500 }).catch(() => {});
    await p.waitForFunction(() => window.__sim.dbg('!!(FX3D[0])'), null, { timeout: 120000, polling: 500 }).catch(() => errs.push('FX3D[0] 沒載到'));
    await D(p, 'tether = () => null; 0');
    const feed = async (hands, n = 16) => { for (let k = 0; k < n; k++) await p.evaluate(r => { __sim.mpFrame(r, 640 / 480, 1 / 30, true); __sim.dbg('vrTick(1 / 30); 0'); }, mp(hands)); };
    const H = [{ P: OPEN, cx: 0.5, cy: 0.6, sc: 1 }];
    if (process.env.HEAD) await p.evaluate(e => __sim.headFeed(e, 7), +process.env.HEAD);
    await feed(H, 20);
    const got = await D(p, `(() => { const i = lastHands.findIndex(x => vis(x)); if (i < 0) return -1; const c = C[i]; c.st = 'ball'; c.el = 0; c.age = 1; c.mix = false; c.anc = null; c.lostT = 0; const p = palmSpot(i); if (p) { c.pos.copy(p); c.tgt.copy(p); } c.ancP = null; return i; })()`);
    if (process.env.BIG) await D(p, `(() => { const b = ballOrb(${got}, 0), u0 = b.userData.upd; b.userData.upd = (pos, D, ...r) => u0(pos, D * ${+process.env.BIG || 1}, ...r); return 0; })()`);
    await feed(H, 30); await p.waitForTimeout(500); await feed(H, 4);
    const info = await D(p, `(() => { const i = ${got}; const b = balls[i]; if (!b) return { noBall: true, st: C[i] && C[i].st };
      const ms = []; b.traverse(o => { if (o.isMesh || o.isPoints) { const m = [].concat(o.material)[0]; ms.push({ t: o.type, vis: o.visible, cnt: o.count, mat: m.type, col: m.color ? m.color.getHexString() : null, map: !!m.map, vc: !!m.vertexColors, un: m.uniforms ? Object.keys(m.uniforms).slice(0, 30).join(',') : '' }); } });
      const cam = VR.cam; scene.updateMatrixWorld(true); const v = space.localToWorld(b.position.clone()).project(cam); const cw = canvas.clientWidth, ch = canvas.clientHeight;
      const us = []; b.traverse(o => { const m = o.material; if (m && m.uniforms && m.uniforms.uCov) us.push([+m.uniforms.uCov.value.toFixed(2), m.uniforms.uDS ? m.uniforms.uDS.value : null]); }); return { us, is3d: !!b.userData.is3d, fb3: !!b.userData.fb3, solid: !!b.userData.solid, style: FX_STYLE, fxq: FXQ_ON, card: globalThis.__fxqCard, vis: b.visible, sc: b.scale.x, scr: [(v.x + 1) / 2 * cw, (1 - v.y) / 2 * ch], dist: lastHands[i].vrDist, tone: renderer.toneMapping }; })()`);
    console.log(fq, JSON.stringify(info), errs.slice(0, 8));
    await p.evaluate(() => { for (const e of document.body.children) if (e.id !== 'c' && e.tagName !== 'SCRIPT') e.style.visibility = 'hidden'; }); await p.waitForTimeout(200);
    await p.screenshot({ path: path.join(OUT, `${TAG}_${Q}_${fq}.png`) });
    await ctx.close();
  }
  await b.close(); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
