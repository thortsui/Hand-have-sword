// 手部辨識（MediaPipe）單獨拆開量：在遊戲頁（主選單，畫面負擔很輕）用遊戲自己載好的函式庫和模型另外建各種設定的辨識器，
// 餵「假鏡頭播的 3D 假手影片」，每種設定辨識 N 次取中位數。真顯示卡（不是 SwiftShader）。
// 用法：node tests/perf-breakdown-mp.js            （GPU=low 內顯｜high 獨顯；N=60；THR=1 主執行緒 CPU 降速倍數）
// 結果：docs/experiments/perf_breakdown/data/mp_<gpu>_thr<k>.json
const fs = require('fs'), path = require('path'), X = require('./perf-breakdown-session.js');
const GPU = process.env.GPU || 'low', N = +(process.env.N || 60), THR = +(process.env.THR || 1), OUT = path.join(__dirname, '../docs/experiments/perf_breakdown/data');
// [名稱, 種類 gr|hl, 模式, numHands, delegate, 來源 canvas|video|bitmap|blank|crop256]
const CFG = [
  ['gr numHands=8，有一隻手（遊戲預設「品質優先」，手機 MAXH=8）', 'gr', 'VIDEO', 8, 'GPU', 'canvas'],
  ['gr numHands=8，畫面上沒有手（只跑「找手掌」）', 'gr', 'VIDEO', 8, 'GPU', 'blank'],
  ['gr numHands=2，有一隻手（平衡／省電：還是每張找手掌）', 'gr', 'VIDEO', 2, 'GPU', 'canvas'],
  ['gr numHands=1，有一隻手（追蹤中的手＝numHands → 不跑找手掌）', 'gr', 'VIDEO', 1, 'GPU', 'canvas'],
  ['hl numHands=8，有一隻手（只有關節、沒有手勢分類）', 'hl', 'VIDEO', 8, 'GPU', 'canvas'],
  ['hl numHands=1，有一隻手', 'hl', 'VIDEO', 1, 'GPU', 'canvas'],
  ['gr numHands=8，來源＝video 元素 960×1280 直接送', 'gr', 'VIDEO', 8, 'GPU', 'video'],
  ['gr numHands=8，來源＝ImageBitmap 420×560（Worker 那條路的格式）', 'gr', 'VIDEO', 8, 'GPU', 'bitmap'],
  ['gr IMAGE numHands=2，裁切放大 256×256（「遠方的手」第二個辨識器，每呼叫一次）', 'gr', 'IMAGE', 2, 'GPU', 'crop256'],
  ['gr numHands=8，delegate=CPU（XNNPACK wasm）', 'gr', 'VIDEO', 8, 'CPU', 'canvas'],
  ['gr numHands=1，delegate=CPU', 'gr', 'VIDEO', 1, 'CPU', 'canvas'],
  ['gr numHands=8，delegate=CPU，沒有手', 'gr', 'VIDEO', 8, 'CPU', 'blank'],
];
(async () => {
  const S = await X.open({ gpu: GPU, q: 'low', fq: 'low', menuWait: 4000 });
  const p = S.p; if (THR > 1) await S.thr(THR);
  const gpuName = await p.evaluate(() => { const gl = document.createElement('canvas').getContext('webgl2'), e = gl.getExtension('WEBGL_debug_renderer_info'); return gl.getParameter(e.UNMASKED_RENDERER_WEBGL); });
  console.log('顯示卡', gpuName, 'CPU 降速', THR);
  // 等遊戲把函式庫和模型抓好（mpLib），自己開鏡頭（假鏡頭）
  await p.evaluate(async () => { await __sim.dbg('prepDetector()'); for (let k = 0; k < 600 && !__sim.dbg('!!(mpLib && mpLib.buf)'); k++) await new Promise(r => setTimeout(r, 100));
    const st = await navigator.mediaDevices.getUserMedia({ video: true }), v = document.createElement('video'); v.muted = true; v.playsInline = true; v.srcObject = st; await v.play(); window.__v = v;
    const c = document.createElement('canvas'); c.width = 420; c.height = 560; window.__c = c; window.__cx = c.getContext('2d', { willReadFrequently: false });
    const b = document.createElement('canvas'); b.width = 420; b.height = 560; const bx = b.getContext('2d'); bx.fillStyle = '#7d8590'; bx.fillRect(0, 0, 420, 560); window.__blank = b;
    const k = document.createElement('canvas'); k.width = k.height = 256; window.__k = k; window.__kx = k.getContext('2d'); });
  const vsz = await p.evaluate(() => [__v.videoWidth, __v.videoHeight]); console.log('假鏡頭', vsz.join('×'));
  const rows = [];
  for (const [name, kind, mode, nh, dl, src] of CFG) {
    const r = await p.evaluate(async ([kind, mode, nh, dl, src, N]) => {
      const { vision, fs, buf } = __sim.dbg('mpLib'), T = { numHands: nh, minHandDetectionConfidence: 0.5, minHandPresenceConfidence: 0.3, minTrackingConfidence: 0.3 }, t00 = performance.now(); let rec;
      try { rec = kind === 'gr' ? await vision.GestureRecognizer.createFromOptions(fs, { baseOptions: { modelAssetBuffer: buf.slice(), delegate: dl }, runningMode: mode, ...T, cannedGesturesClassifierOptions: { maxResults: -1, scoreThreshold: 0 } })
        : await vision.HandLandmarker.createFromOptions(fs, { baseOptions: { modelAssetPath: 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task', delegate: dl }, runningMode: mode, ...T }); } catch (e) { return { err: String(e) }; }
      const make = performance.now() - t00, raf = () => new Promise(r => requestAnimationFrame(r)), ms = [], prep = []; let ts = performance.now(), hands = 0, first = 0;
      for (let i = 0; i < N + 8; i++) { await raf(); await raf(); ts = Math.max(ts + 1, performance.now()); let s, t0p = performance.now();
        if (src === 'canvas') { __cx.drawImage(__v, 0, 0, 420, 560); s = __c; } else if (src === 'blank') s = __blank; else if (src === 'video') s = __v;
        else if (src === 'bitmap') s = await createImageBitmap(__v, { resizeWidth: 420, resizeHeight: 560, resizeQuality: 'medium' });
        else { __kx.drawImage(__v, 240, 320, 480, 480, 0, 0, 256, 256); s = __k; }
        const t0 = performance.now(); const out = mode === 'IMAGE' ? (kind === 'gr' ? rec.recognize(s) : rec.detect(s)) : (kind === 'gr' ? rec.recognizeForVideo(s, ts) : rec.detectForVideo(s, ts)); const d = performance.now() - t0;
        if (src === 'bitmap') s.close(); if (i === 0) first = d; if (i >= 8) { ms.push(d); prep.push(t0 - t0p); hands += (out.landmarks || []).length; } }
      rec.close(); const so = [...ms].sort((a, b) => a - b), q = f => +so[Math.min(so.length - 1, Math.floor(so.length * f))].toFixed(2);
      return { med: q(0.5), p95: q(0.95), min: q(0), 建立ms: Math.round(make), 第一次ms: Math.round(first), 來源準備ms: +(prep.reduce((a, b) => a + b, 0) / prep.length).toFixed(2), 平均手數: +(hands / ms.length).toFixed(2) };
    }, [kind, mode, nh, dl, src, N]);
    rows.push({ name, kind, mode, nh, delegate: dl, src, ...r }); console.log(name, JSON.stringify(r));
  }
  // 臉部偵測（森林模式 headTick 用的：FaceDetector、CPU、單張影像、來源＝video 元素；index.html headLoad）
  for (const src of ['video', 'canvas']) {
    const r = await p.evaluate(async ([src, N]) => { const { vision, fs } = __sim.dbg('mpLib'), url = __sim.dbg('HEAD_URL'); let det; try { det = await vision.FaceDetector.createFromOptions(fs, { baseOptions: { modelAssetPath: url, delegate: 'CPU' }, runningMode: 'IMAGE', minDetectionConfidence: 0.6 }); } catch (e) { return { err: String(e) }; }
      const raf = () => new Promise(r => requestAnimationFrame(r)), ms = []; for (let i = 0; i < N + 5; i++) { await raf(); await raf(); let s = __v; if (src === 'canvas') { __cx.drawImage(__v, 0, 0, 420, 560); s = __c; } const t0 = performance.now(); det.detect(s); if (i >= 5) ms.push(performance.now() - t0); }
      det.close(); const so = [...ms].sort((a, b) => a - b), q = f => +so[Math.min(so.length - 1, Math.floor(so.length * f))].toFixed(2); return { med: q(0.5), p95: q(0.95), min: q(0) }; }, [src, N]);
    const name = `臉部偵測 FaceDetector CPU，來源＝${src === 'video' ? 'video 元素 960×1280（遊戲現在的做法）' : '畫布 420×560'}`; rows.push({ name, kind: 'face', delegate: 'CPU', src, ...r }); console.log(name, JSON.stringify(r));
  }
  fs.mkdirSync(OUT, { recursive: true }); fs.writeFileSync(path.join(OUT, `mp_${GPU}_thr${THR}.json`), JSON.stringify({ date: new Date().toISOString(), gpu: gpuName, thr: THR, N, video: vsz, rows }, null, 1));
  await S.close();
})().catch(e => { console.error(e); process.exit(1); });
