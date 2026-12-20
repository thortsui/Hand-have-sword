// 2026-12-20 其他模式滾輪的示意動圖：錄遊戲實際畫面（真的按模式按鈕進去、假鏡頭），每個模式錄約 4 秒的畫面＋遊戲時間
//   之後用 tools/make_mode_webp.py 挑成每秒 12 格、縮到 480×360、存成動畫 WebP（assets/ui/modes/<按鈕id>.webp）
//   畫面內容（遊戲內部用 __sim.dbg 安排，不是另外畫的）：
//     vrBtn 森林：怪物從林道迎面走來，丟火球命中爆炸
//     sbBtn 練習版：打開怪物選單 → 點一隻召喚到前方 → 丟火球
//     arBtn AR：假鏡頭影片（室內照片慢慢平移，Poly Haven CC0 lebombo）當現實背景，怪物走來、丟火球
//     yjBtn 御劍：飛劍浮在手前 → 飛去斬怪 → 飛回來 → 再斬另一隻
// 用法：node tests/record-mode-gifs.js [port] [ids=vrBtn,sbBtn,arBtn,yjBtn] [輸出資料夾=rec] [假鏡頭影片 .mjpeg（選填）]
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8993), IDS = (process.argv[3] || 'vrBtn,sbBtn,arBtn,yjBtn').split(','), OUT = path.resolve(process.argv[4] || 'rec'), VID = process.argv[5] || '';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.m4a': 'audio/mp4', '.mp3': 'audio/mpeg', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html');
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Content-Length': d.length }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required', ...(VID ? ['--use-file-for-fake-video-capture=' + VID] : [])];
const LS = { runeQPick: 'skip', runeEasyAsk: 'off', runeTutOff: '1' };
const DUR = +(process.env.DUR || 4.2);

// 每個模式的導演（在遊戲模組裡 eval；t＝開錄後的遊戲時間（秒）、dt＝這一格的遊戲時間差）
const COMMON = `
  const V = THREE.Vector3;
  const spawnAt = (type, x, z, sp) => { const pk = MON.packing; MON.packing = true; let m; try { m = monSpawn(type); } finally { MON.packing = pk; } if (m && m.w) { m.w.x = VR.px + x; m.w.z = VR.pz + z; if (sp != null) m.sp = sp; } return m; };
  const nearest = () => { let b = null, bd = 1e9; for (const m of MON.list) { if (m.hp <= 0) continue; const d = m.w ? Math.hypot(m.w.x - VR.px, m.w.z - VR.pz) : 1; if (d < bd) { bd = d; b = m; } } return b; };
  const throwAt = (m, el = 0, sp = 5) => { if (!m) return false; const c = VR.cam, S = MON.vr ? space.worldToLocal(new V(c.position.x + 0.12, c.position.y - 0.3, c.position.z - 0.7)) : new V(0.06, -0.12, 0.25);
    const T = m.l3 ? m.l3.clone() : new V(m.x, m.y, 0); const d = T.sub(S).normalize(); __sim.shoot3(S.x, S.y, S.z, d.x, d.y, d.z, el, sp); return true; };
  MON.queue = []; MON.breakT = 1e9;
`;
const DIR = {
  vrBtn: `(() => { ${COMMON}
    for (const m of MON.list.slice()) { m.hp = 0; }
    VR.yaw = 0; VR.pitch = -0.04;
    const ms = [spawnAt('slime', -1.6, -6.5), spawnAt('lizard', 1.9, -8.5), spawnAt('skeleton', -0.4, -11), spawnAt('knight', 2.8, -14)];
    for (const m of ms) if (m) m.hp = m.maxHp = m.maxHp * 2;
    const sh = [0.3, 1.2, 2.1, 3.0]; let k = 0;
    return (t, dt) => { if (k < sh.length && t >= sh[k]) { throwAt(nearest(), k === 2 ? 2 : 0); k++; } };
  })()`,
  arBtn: `(() => { ${COMMON}
    for (const m of MON.list.slice()) m.hp = 0;
    const H = ortho.top - ortho.bottom, Y = f => ortho.bottom + H * f;
    const put = (type, fx, fy) => { const pk = MON.packing; MON.packing = true; try { const m = monSpawn(type, ortho.right * fx, Y(fy)); m.ar0 = Y(0.66); return m; } finally { MON.packing = pk; } };   // ar0：當作從地平線走過來的（變大一點、看得清楚）
    put('knight', -0.4, 0.3); put('slime', 0.45, 0.25); put('lizard', 0.05, 0.4);
    const sh = [0.5, 1.6, 2.8]; let k = 0;
    return (t, dt) => { if (k < sh.length && t >= sh[k]) { throwAt(nearest(), k === 1 ? 2 : 0); k++; } };
  })()`,
  sbBtn: `(() => { ${COMMON}
    SETTINGS.sbPos = 'mid'; SETTINGS.sbMove = false; sbUI(); let st = 0;
    return (t, dt) => {
      if (st === 0 && t >= 0.15) { st = 1; if (!SANDBOX.open) $('sbMenu').click(); }
      if (st === 1 && t >= 0.9) { st = 2; const bs = [...$('sbList').querySelectorAll('button[data-i]')]; const pick = bs.find(x => /火焰蜥蜴/.test(x.textContent)) || bs[0]; pick && pick.click(); }
      if (st === 2 && t >= 1.4) { st = 2.5; const bs = [...$('sbList').querySelectorAll('button[data-i]')]; const pick = bs.find(x => /^史萊姆$/.test(x.textContent.trim())) || bs[0]; pick && pick.click(); }
      if (st === 2.5 && t >= 1.9) { st = 3; if (SANDBOX.open) $('sbMenu').click(); }
      if (st === 3 && t >= 2.3) { st = 4; throwAt(nearest(), 0); }
      if (st === 4 && t >= 3.2) { st = 5; throwAt(nearest(), 2); }
    };
  })()`,
  yjBtn: `(() => { ${COMMON}
    for (const m of MON.list.slice()) { m.hp = 0; }
    VR.yaw = 0; VR.pitch = -0.06; MON.yj = false;   // 錄影：飛劍由這裡直接開（沒有真的手），遊戲的 yjTick 先停
    const ms = [spawnAt('lizard', -0.6, -5.5, 0.1), spawnAt('knight', 2.4, -8, 0.1)];
    for (const m of ms) if (m) m.hp = m.maxHp = 1e6;
    const y = { st: 'mine', t: 0, hold: 0, off: 0, hist: [], cd: 0, keep: true, el: -1 }; YJ[0] = y; yjMake(y);
    const anc = () => VR.cam.position.clone().add(new V(0.3, -0.16, -1.25)); y.pos = anc(); y.m.position.copy(y.pos);
    const UP = new V(0, 1, 0), q = new THREE.Quaternion(), u = new V(); let T = 0, k = 0; const go = [0.4, 1.9, 3.3];
    return (t, dt) => { T += dt;
      if (y.st === 'mine') { const a = anc(); a.y += Math.sin(T * 2.2) * 0.025 + 0.04; y.pos.lerp(a, Math.min(1, dt * 10)); q.setFromEuler(new THREE.Euler(0, Math.sin(T * 1.3) * 0.38, Math.sin(T * 0.9 + 1) * 0.12)); y.m.quaternion.slerp(q, Math.min(1, dt * 8));
        if (k < go.length && t >= go[k]) { y.tgt = ms[k % 2]; y.st = 'fly'; y.ft = 0; sfx('whoosh'); k++; } }
      else if (y.st === 'fly') { const m = y.tgt, to = new V(m.w.x, m.wy || 1, m.w.z); u.subVectors(to, y.pos); const d = u.length();
        if (d < (m.wr || 0.6) + 0.25) { monHurt(m, YJ_DMG * FX_BOOST, -1, true); sfx('iai'); shake(0.2); y.st = 'pause'; y.pt = 0; y.pv = u.clone().normalize().multiplyScalar(YJ_SPD); }
        else { y.pos.addScaledVector(u.normalize(), Math.min(YJ_SPD * dt, d)); q.setFromUnitVectors(UP, u); y.m.quaternion.slerp(q, Math.min(1, dt * 20)); } }
      else if (y.st === 'pause') { y.pt += dt; y.pv.multiplyScalar(Math.exp(-dt * 4)); y.pos.addScaledVector(y.pv, dt); if (y.pt > 0.45) y.st = 'back'; }
      else if (y.st === 'back') { const a = anc(); u.subVectors(a, y.pos); const d = u.length(); if (d < YJ_BACK * dt + 0.05) { y.pos.copy(a); y.st = 'mine'; } else { y.pos.addScaledVector(u.normalize(), YJ_BACK * dt); q.setFromUnitVectors(UP, u.clone().negate()); y.m.quaternion.slerp(q, Math.min(1, dt * 20)); } }
      y.m.position.copy(y.pos); if (y.fs) { try { y.fs.update(T, dt, { flying: y.st !== 'mine', speed: y.st === 'fly' ? YJ_SPD : y.st === 'back' ? YJ_BACK : y.st === 'pause' ? y.pv.length() : 0 }); } catch (e) {} }
    };
  })()`,
};

(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  const sum = {};
  for (const id of IDS) {
    const ctx = await b.newContext({ viewport: { width: 640, height: 480 }, deviceScaleFactor: 1, permissions: ['camera'], serviceWorkers: 'block' });
    await ctx.addInitScript(o => { for (const [k, v] of Object.entries(o)) localStorage.setItem(k, v); }, LS);
    // 虛擬時鐘：遊戲的每一格固定往前 1/30 秒（DGX 的軟體繪圖一秒只畫幾格；不這樣做，錄到的畫面會跳格）。錄影時每格停住：推一格 → 截圖 → 再推一格
    await ctx.addInitScript(() => { const R = window.requestAnimationFrame.bind(window); let q = [], vt = performance.now(), hold = false, sch = false, want = 0, wait = [], id = 0; const dead = new Set();
      const run = () => { const cbs = q; q = []; vt += 1000 / 30; for (const [i, f] of cbs) { if (dead.has(i)) { dead.delete(i); continue; } try { f(vt); } catch (e) { setTimeout(() => { throw e; }); } } };
      const pump = () => { if (sch) return; sch = true; R(() => { sch = false; if (!hold) { run(); if (q.length) pump(); } else if (want > 0) { want--; run(); const w = wait.shift(); R(() => R(w)); if (want > 0) pump(); } }); };
      window.requestAnimationFrame = f => { q.push([++id, f]); pump(); return id; }; window.cancelAnimationFrame = i => dead.add(i);
      window.__vt = { hold(on) { hold = on; if (!on) pump(); }, frame() { return new Promise(r => { want++; wait.push(r); pump(); }); } }; });
    const p = await ctx.newPage(), errs = []; p.on('pageerror', e => errs.push(e.message.slice(0, 200)));
    const t0 = Date.now(); const log = s => console.log(`[${id} ${((Date.now() - t0) / 1000).toFixed(0)}s] ${s}`);
    await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&nofps`, { waitUntil: 'load', timeout: 180000 });
    await p.waitForFunction(() => window.__runeOK && window.__sim && !document.getElementById('panel').hidden, null, { timeout: 240000, polling: 300 });
    log('選單好了');
    await p.evaluate(i => document.getElementById(i).click(), id);
    if (id === 'arBtn') { await p.waitForTimeout(500); await p.evaluate(() => document.getElementById('arFlat').click()); }
    await p.waitForFunction(() => window.__sim.dbg(`mode === 'phone' && MON.on`) && document.getElementById('panel').hidden, null, { timeout: 300000, polling: 500 });
    log('進模式了');
    await p.addStyleTag({ content: '#toast, #tutBox, #newbieBox { display: none !important; }' });
    await p.waitForFunction(() => !window.__sim.dbg('WARM.on'), null, { timeout: 300000, polling: 500 });   // 「準備法術特效」的遮罩收掉
    log('特效預熱完');
    await p.waitForTimeout(+(process.env.WARM || 3000));
    await p.evaluate(src => { const f = window.__sim.dbg(src); const g = window.__sim.dbg('PAUSE'); window.__rec = { t0: g.gt, f, last: g.gt }; const loop = () => { const t = g.gt - window.__rec.t0, dt = g.gt - window.__rec.last; window.__rec.last = g.gt; if (dt > 0) { try { f(t, dt); } catch (e) { window.__rec.err = String(e); } } window.__rec.t = t; if (!window.__rec.stop) requestAnimationFrame(loop); }; requestAnimationFrame(loop); }, DIR[id]);
    const dir = path.join(OUT, id); fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(dir, { recursive: true });
    const times = []; let n = 0;
    await p.evaluate(() => window.__vt.hold(true));
    while (true) { await p.evaluate(() => window.__vt.frame()); const t = await p.evaluate(() => window.__rec.t || 0); if (t > DUR) break; const buf = await p.screenshot({ type: 'jpeg', quality: 88 }); fs.writeFileSync(path.join(dir, String(n).padStart(3, '0') + '.jpg'), buf); times.push(+t.toFixed(3)); n++; if (n > 400) break; }
    await p.evaluate(() => window.__vt.hold(false));
    const info = await p.evaluate(() => ({ err: window.__rec.err || null, mons: window.__sim.dbg('MON.list.length'), q: window.__sim.dbg('typeof QUAL !== "undefined" ? QUAL : null') }));
    fs.writeFileSync(path.join(dir, 'times.json'), JSON.stringify(times));
    sum[id] = { frames: n, fps: +(n / DUR).toFixed(1), ...info, errs: errs.slice(0, 3) }; log(JSON.stringify(sum[id]));
    await ctx.close();
  }
  console.log(JSON.stringify(sum)); await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); srv.close(); process.exit(1); });
