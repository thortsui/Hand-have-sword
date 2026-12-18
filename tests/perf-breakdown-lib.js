// 效能分項量測共用工具（2026-12-18，基底 V0.3.35）。只量、不改遊戲程式。
// 用法見 docs/experiments/perf_breakdown/REPORT.md。
//   - serve()：把專案資料夾開成本機 http 伺服器
//   - handVideo()：用 tests/hand-rig.html 的 3D 假手畫出一段「張開的手慢慢晃」的直式影片（MJPEG），給 Chrome 的假鏡頭用
//   - launch()：開「真顯示卡」的 Chromium（不是 SwiftShader）；gpu='low' 用內顯、'high' 用獨顯
const path = require('path'), fs = require('fs'), http = require('http'), os = require('os');
const pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright'));
const ROOT = path.resolve(__dirname, '..');
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.glb': 'model/gltf-binary', '.ktx2': 'image/ktx2', '.task': 'application/octet-stream', '.css': 'text/css', '.svg': 'image/svg+xml', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.webmanifest': 'application/manifest+json' };
function serve(port = 0) {
  return new Promise(ok => {
    const s = http.createServer((q, r) => {
      let p = decodeURIComponent(q.url.split('?')[0]); if (p.endsWith('/')) p += 'index.html';
      const f = path.join(ROOT, p); if (!f.startsWith(ROOT)) { r.writeHead(403); r.end(); return; }
      fs.stat(f, (e, st) => { if (e || !st.isFile()) { r.writeHead(404); r.end('404'); return; }
        const h = { 'Content-Type': MIME[path.extname(f).toLowerCase()] || 'application/octet-stream', 'Content-Length': st.size, 'Cache-Control': 'no-store' };
        const rg = /bytes=(\d+)-(\d*)/.exec(q.headers.range || '');
        if (rg) { const a = +rg[1], b = rg[2] ? +rg[2] : st.size - 1; h['Content-Range'] = `bytes ${a}-${b}/${st.size}`; h['Content-Length'] = b - a + 1; r.writeHead(206, h); fs.createReadStream(f, { start: a, end: b }).pipe(r); }
        else { r.writeHead(200, h); fs.createReadStream(f).pipe(r); } });
    });
    s.listen(port, '127.0.0.1', () => ok({ port: s.address().port, close: () => s.close() }));
  });
}
const GPU_ARGS = { low: ['--use-angle=d3d11', '--ignore-gpu-blocklist', '--enable-gpu'], high: ['--use-angle=d3d11', '--ignore-gpu-blocklist', '--enable-gpu', '--force_high_performance_gpu'], soft: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] };
async function launch(o = {}) {
  const args = [...GPU_ARGS[o.gpu || 'low'], '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', '--autoplay-policy=no-user-gesture-required', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows', '--enable-precise-memory-info'];
  if (o.video) args.push('--use-file-for-fake-video-capture=' + o.video);
  if (o.novsync) args.push('--disable-gpu-vsync', '--disable-frame-rate-limit');
  return pw.chromium.launch({ headless: o.headless !== false, args });
}
// iPhone 15 的畫面大小（393×852 @3x；遊戲把 pixelRatio 上限壓在 1.5）＋iOS 18 Safari 的 UA（讓遊戲走 MOBILE／LOWFX 那條路）
const IPHONE = { viewport: { width: 393, height: 852 }, deviceScaleFactor: 3, hasTouch: true, isMobile: true, permissions: ['camera'], serviceWorkers: 'block',
  userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1' };
async function handVideo(port, o = {}) {
  const W = o.w || 960, H = o.h || 1280, N = o.n || 90, out = o.out || path.join(os.tmpdir(), `perf-breakdown-hand-${W}x${H}${o.two ? '-2' : ''}.mjpeg`);
  if (fs.existsSync(out) && fs.statSync(out).size > 1e5 && !o.force) return out;
  const b = await pw.chromium.launch({ headless: true, args: GPU_ARGS.low }), p = await b.newPage({ viewport: { width: 1000, height: 1300 } });
  await p.goto(`http://127.0.0.1:${port}/tests/hand-rig.html?nomp&bg=clutter`, { timeout: 120000 }); await p.waitForFunction(() => window.ready, null, { timeout: 120000 });
  await p.evaluate(([W, H]) => { rig.R.setSize(W, H); rig.cam.aspect = W / H; rig.cam.updateProjectionMatrix(); }, [W, H]);
  const chunks = [];
  for (let i = 0; i < N; i++) {
    const u = (i / N) * Math.PI * 2;
    const d = await p.evaluate(([u, two, W, H]) => {
      if (!two) { applyPose(POSES.open, { x: 0.035 * Math.cos(u), y: -0.02 + 0.03 * Math.sin(u), z: -0.12, rz: 8 * Math.sin(u), ry: 10 * Math.cos(u), rx: 6 * Math.sin(2 * u) }); return rig.canvas.toDataURL('image/jpeg', 0.85); }
      // 兩隻手：右半邊畫一隻，左半邊放鏡像（看起來是另一隻手）
      applyPose(POSES.open, { x: 0.1 + 0.015 * Math.cos(u), y: -0.02 + 0.03 * Math.sin(u), z: -0.2, rz: 6 * Math.sin(u), ry: 8 * Math.cos(u) });
      const c = window.__two || (window.__two = Object.assign(document.createElement('canvas'), { width: W, height: H })), x = c.getContext('2d'); x.drawImage(rig.canvas, 0, 0, W, H); x.save(); x.translate(W / 2, 0); x.scale(-1, 1); x.drawImage(rig.canvas, W / 2, 0, W / 2, H, 0, 0, W / 2, H); x.restore(); return c.toDataURL('image/jpeg', 0.85); }, [u, !!o.two, W, H]);
    chunks.push(Buffer.from(d.split(',')[1], 'base64'));
  }
  await b.close(); fs.writeFileSync(out, Buffer.concat(chunks)); return out;
}
const med = a => { if (!a.length) return 0; const s = [...a].sort((x, y) => x - y); return s[s.length >> 1]; };
const pct = (a, q) => { if (!a.length) return 0; const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(s.length * q))]; };
module.exports = { pw, ROOT, serve, launch, IPHONE, handVideo, med, pct, GPU_ARGS };
