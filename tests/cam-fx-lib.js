// 鏡頭模式（直拿手機、沒有怪物）的特效測試共用：假的手部辨識結果 → 遊戲真的手勢、球、法陣 → 跟實機同一條畫面流程（camFit → 正交鏡頭 → 還原）
// 以前的測試是用森林（有遠近感的鏡頭）、而且模擬模式沒有跑 camFit，所以 2026-12-23 使用者實機看到的「法陣和球不在手上、球變成碎片」都沒測到
const http = require('http'), fs = require('fs'), path = require('path'); let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const root = path.join(__dirname, '..'), M = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm', '.svg': 'image/svg+xml', '.glb': 'model/gltf-binary' };
const OLD = process.env.OLD, cache = {};   // OLD=<commit>：程式改用那一版（重現舊問題）
const old = u => { if (!OLD || !/index\.html$|^\/fx3d\/.*\.js$/.test(u)) return null; if (!(u in cache)) { try { cache[u] = require('child_process').execSync(`git show ${OLD}:.${u}`.replace(':./', ':'), { cwd: root, maxBuffer: 1 << 26, stdio: ['ignore', 'pipe', 'ignore'] }); } catch (e) { cache[u] = null; } } return cache[u]; };
// 使用者截圖裡的 21 個點（截圖寬 921 時的像素；鏡頭畫面 x 0～921、y 322～1548）→ 手的形狀
const P = [[717, 908], [578, 903], [456, 838], [349, 785], [264, 780], [484, 658], [424, 555], [388, 478], [366, 421], [554, 621], [500, 507], [477, 431], [460, 365], [626, 611], [618, 494], [606, 411], [601, 348], [707, 621], [762, 527], [795, 456], [816, 396]].map(([x, y]) => [x / 1226, (y - 322) / 1226]);   // 單位：鏡頭畫面的高
const PC = [(P[0][0] + (P[5][0] + P[9][0] + P[13][0] + P[17][0]) / 4) / 2, (P[0][1] + (P[5][1] + P[9][1] + P[13][1] + P[17][1]) / 4) / 2], ASP = 0.75;
// cx、cy：掌心在鏡頭畫面的哪裡（0～1）；s：大小倍數（1＝截圖那麼近）；back：手背朝鏡頭；mir：左手
function hand({ cx = PC[0] / ASP, cy = PC[1], s = 1, mir = false, back = false, fist = false } = {}) {
  const pts = P.map(([x, y], j) => { let dx = (x - PC[0]) * s * (mir ? -1 : 1), dy = (y - PC[1]) * s; if (fist && j > 4 && (j - 5) % 4) { const b = P[j - (j - 5) % 4]; const f = [0, .35, .15, -.05][(j - 5) % 4]; dx = (b[0] - PC[0] + (x - b[0]) * f) * s * (mir ? -1 : 1); dy = (b[1] - PC[1] + (y - b[1]) * f) * s; } return [cx * ASP + dx, cy + dy]; });
  const L = Math.hypot(pts[9][0] - pts[0][0], pts[9][1] - pts[0][1]), k = .095 / L, lm = pts.map(([x, y]) => ({ x: 1 - x / ASP, y, z: 0 })), wl = pts.map(([x, y], j) => ({ x: -(x - cx * ASP) * k, y: (y - cy) * k, z: j > 4 && (j - 5) % 4 ? -.004 * ((j - 5) % 4) : 0 }));
  const cs = (lm[5].x - lm[0].x) * (lm[17].y - lm[0].y) - (lm[5].y - lm[0].y) * (lm[17].x - lm[0].x); return { lm, wl, hd: (cs > 0) !== back ? 'Left' : 'Right', px: [cx, cy] };
}
const res = hs => ({ landmarks: hs.map(h => h.lm), worldLandmarks: hs.map(h => h.wl), gestures: hs.map(() => []), handedness: hs.map(h => [{ categoryName: h.hd, score: .98 }]) });
async function open({ ver = 'neo', q = 'high', w = 440, h = 956 } = {}) {
  const srv = http.createServer((rq, r) => { const u = decodeURIComponent(rq.url.split('?')[0]), o = process.env.INDEX && /index.html$/.test(u) ? fs.readFileSync(process.env.INDEX) : old(u), end = (e, d) => { r.writeHead(e ? 404 : 200, { 'content-type': M[path.extname(u)] || 'application/octet-stream' }); r.end(e ? '' : d); }; if (o) end(null, o); else fs.readFile(path.join(root, u), end); }); await new Promise(f => srv.listen(0, f));
  const b = await pw.chromium.launch({ args: ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist'] }), c = await b.newContext({ viewport: { width: w, height: h }, serviceWorkers: 'block' }), p = await c.newPage(), er = [];
  p.on('pageerror', e => er.push(e.message.slice(0, 250))); p.on('console', m => { if (/error|warning/.test(m.type()) && !/404|X4000|GPU stall|Failed to load/.test(m.text())) er.push(m.text().slice(0, 250)); });
  await p.goto(`http://127.0.0.1:${srv.address().port}/index.html?sim&q=${q}&fq=${q}&fxver=${ver}`);
  await p.waitForFunction(() => window.__sim && __sim.dbg('FX3D.every(Boolean)&&!!FX3X.fuse&&!!FX3X.dual2&&!!FX3X.storm&&!!FX3X.seal&&!!FX3X.dome&&!!FX3X.stance'), null, { timeout: 60000, polling: 200 });
  const D = s => p.evaluate(x => __sim.dbg(x), s);
  await p.evaluate(r => { __sim.phoneLike(true); __sim.occ3 && __sim.occ3(true); __sim.mpFrame(r, .75, 1 / 30, true); }, { landmarks: [], worldLandmarks: [], gestures: [] });
  // 鏡頭畫面 3:4 直的（跟 iPhone 一樣）；畫一格＝camFit → 正交鏡頭 → 還原
  await D(`Object.defineProperty(video,'videoWidth',{configurable:true,get:()=>480});Object.defineProperty(video,'videoHeight',{configurable:true,get:()=>640});renderer.setAnimationLoop(null);renderer.setPixelRatio(1);renderer.setSize(innerWidth,innerHeight,false);scene.background=null;renderer.setClearColor(0,0);fitOrtho();
    window.__draw=()=>{const cf=camFit();renderer.setRenderTarget(null);renderer.autoClear=true;renderer.render(scene,monCam());camFitUndo(cf)};
    window.__px=()=>{__draw();const gl=renderer.getContext(),W=gl.drawingBufferWidth,H=gl.drawingBufferHeight,d=new Uint8Array(W*H*4);gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,d);return {W,H,d}};
    window.__blob=(A,B)=>{const {W,H,d}=A;let n=0,sx=0,sy=0,sw=0,x0=1e9,x1=-1,y0=1e9,y1=-1;for(let y=0;y<H;y+=2)for(let x=0;x<W;x+=2){const o=(y*W+x)*4,v=Math.max(Math.abs(d[o]-(B?B.d[o]:0)),Math.abs(d[o+1]-(B?B.d[o+1]:0)),Math.abs(d[o+2]-(B?B.d[o+2]:0)));if(v<40)continue;const X=x,Y=H-y;n++;sw+=v;sx+=X*v;sy+=Y*v;x0=Math.min(x0,X);x1=Math.max(x1,X);y0=Math.min(y0,Y);y1=Math.max(y1,Y)}return n?{n:n*4,cx:sx/sw/W,cy:sy/sw/H,x0:x0/W,x1:x1/W,y0:y0/H,y1:y1/H}:{n:0}};
    window.__scr=v=>{const q=space.localToWorld(v.clone()).project(ortho);return [(q.x+1)/2,(1-q.y)/2]};0`);
  return { p, D, er, close: async () => { await b.close(); srv.close(); }, frame: (hs, n = 1) => p.evaluate(([r, n]) => { for (let i = 0; i < n; i++) { __sim.mpFrame(r, .75, 1 / 30, true); __sim.dbg('space.scale.setScalar(1/(k||1));0'); } }, [res(hs), n]) };
}
module.exports = { hand, res, open, PC, ASP };
