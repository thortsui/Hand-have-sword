// 2026-12-20 其他模式滾輪的示意動圖：錄遊戲實際畫面（真的按模式按鈕進去、假鏡頭），每個模式錄約 4 秒的畫面＋遊戲時間
//   之後用 tools/make_mode_webp.py 挑成每秒 12 格、縮到 480×360、存成動畫 WebP（assets/ui/modes/<按鈕id>.webp）
//   畫面內容（遊戲內部用 __sim.dbg 安排，不是另外畫的）：
//     vrBtn 森林：怪物從林道迎面走來，丟火球命中爆炸
//     sbBtn 練習版：打開怪物選單 → 點一隻召喚到前方 → 丟火球
//     arBtn AR：假鏡頭影片（室內照片慢慢平移，Poly Haven CC0 lebombo）當現實背景，怪物走來、丟火球
//     yjBtn 御劍：飛劍浮在手前 → 飛去斬怪 → 飛回來 → 再斬另一隻
//   2026-12-21（使用者：動圖要更好、不能是舊版）：全部重錄；VR 視角加上玩家的雙手（MediaPipe 格式的假手 → 遊戲自己的手部模型），甩手丟球、範圍招式；
//     新增 bossBtn（巨人丟球、打破法陣）、zbBtn（殭屍群、炸飛）。鏡頭節奏參考使用者 2026-12-10 的 VR／AR 影片（雙手入鏡 → 天雷 → 丟火球）
//     換版本外觀有改時重跑這支，不要用舊影片
// 用法：node tests/record-mode-gifs.js [port] [ids=vrBtn,sbBtn,arBtn,yjBtn] [輸出資料夾=rec] [假鏡頭影片 .mjpeg（選填）]
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8993), IDS = (process.argv[3] || 'vrBtn,sbBtn,arBtn,yjBtn').split(','), OUT = path.resolve(process.argv[4] || 'rec'), VID = process.argv[5] || '';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.m4a': 'audio/mp4', '.mp3': 'audio/mpeg', '.ktx2': 'image/ktx2' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html');
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream', 'Content-Length': d.length }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required', ...(VID ? ['--use-file-for-fake-video-capture=' + VID] : [])];
const LS = { runeSettings: JSON.stringify({ early: true }) /* 殭屍在搶先體驗裡 */, runeQPick: 'skip', runeEasyAsk: 'off', runeTutOff: '1' };
const DUR = +(process.env.DUR || 4.2);

// 每個模式的導演（在遊戲模組裡 eval；t＝開錄後的遊戲時間（秒）、dt＝這一格的遊戲時間差）
const HANDS = `
  const _OP = [[0,0,0],[0.025,0.02,-0.005],[0.045,0.045,-0.01],[0.06,0.07,-0.015],[0.07,0.09,-0.02],[0.025,0.09,0],[0.03,0.13,-0.005],[0.033,0.155,-0.008],[0.035,0.175,-0.01],[0.003,0.095,0],[0.003,0.14,-0.005],[0.003,0.168,-0.008],[0.003,0.19,-0.01],[-0.017,0.09,0],[-0.02,0.13,-0.005],[-0.022,0.155,-0.008],[-0.024,0.175,-0.01],[-0.035,0.08,0],[-0.042,0.11,-0.005],[-0.046,0.128,-0.008],[-0.05,0.145,-0.01]];
  const HK = { t: 0, push: [-9, -9], up: 0 };   // push：左／右手上次甩出去的時間；up：雙手一起舉高（放大招）
  const _uvh = window.__uvh0 || (window.__uvh0 = updateVrHands);
  const handsNow = () => { const r = { landmarks: [], worldLandmarks: [], handedness: [] }, T = HK.t, A = innerWidth / innerHeight;
    [[1, 0.2], [0, 0.8]].forEach(([mir, cx], i) => { const u = T - HK.push[i], f = u >= 0 && u < 0.5 ? Math.sin(Math.min(1, u / 0.5) * Math.PI) : 0, S = 0.26 / 0.19 * (1 + 0.25 * f), cy = 0.9 - 0.2 * f - 0.16 * HK.up + Math.sin(T * 1.9 + i * 1.7) * 0.012, x0 = cx + (0.5 - cx) * (0.35 * f + 0.15 * HK.up);
      const P = _OP.map(([x, y, z]) => [mir ? -x : x, y, z]); r.landmarks.push(P.map(([x, y, z]) => ({ x: x0 + x * S / A, y: cy - (y - 0.07) * S, z: z * S }))); r.worldLandmarks.push(P.map(([x, y, z]) => ({ x, y: -y, z }))); r.handedness.push([{ categoryName: mir ? 'Left' : 'Right', score: 0.98 }]); });
    return handsFromResult(r, A, true); };
  updateVrHands = () => { try { _uvh(assignSlots(handsNow(), performance.now() / 1000)); } catch (e) { window.__rec && (window.__rec.herr = String(e && e.stack || e).slice(0, 300)); } };
  const handW = i => VR.cam.localToWorld(new THREE.Vector3(i ? 0.22 : -0.22, -0.16, -0.75));
  const flick = (i, el = 0, dir) => { HK.push[i] = HK.t; const S = space.worldToLocal(handW(i)); __sim.shoot3(S.x, S.y, S.z, dir ? dir[0] : 0, dir ? dir[1] : 0.2, -1, el, 5); };
  const area = (kind, el, name) => { const sp = space.worldToLocal(handW(1)), sk = SKILLS.find(q => q.name === name) || SKILLS.find(q => q.kind === kind && q.el === el) || { kind, el, name: 'x' }; const p0 = palmSpot; palmSpot = () => sp.clone(); try { castSkill(0, C[0], sk, [null, null]); } finally { palmSpot = p0; } };
`;
const COMMON = HANDS + `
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
    const ms = [spawnAt('slime', 0.5, -7), spawnAt('golem', -1.4, -9.5), spawnAt('skeleton', 1.7, -10), spawnAt('knight', -0.2, -13)];
    for (const m of ms) if (m) m.hp = m.maxHp = m.maxHp * 5;
    let k = 0; const ev = [[0.35, () => flick(1, 1)], [1.1, () => flick(0, 0)], [1.8, () => area('ougi', 2)], [3.1, () => flick(1, 0)]];
    return (t, dt) => { HK.t = t; HK.up = Math.max(0, 1 - Math.abs(t - 2.0) / 0.5); while (k < ev.length && t >= ev[k][0]) ev[k++][1](); };
  })()`,
  arBtn: `(() => { ${COMMON}
    for (const m of MON.list.slice()) m.hp = 0;
    VR.yaw = 0; VR.pitch = -0.06;
    const ms = [spawnAt('skeleton', 0.3, -7), spawnAt('slime', -1.4, -8.5), spawnAt('knight', 1.6, -10)]; for (const m of ms) if (m) m.hp = m.maxHp = m.maxHp * 5;
    let k = 0; const ev = [[0.4, () => flick(1, 0)], [1.2, () => area('ougi', 0)], [2.6, () => flick(0, 2)], [3.3, () => flick(1, 0)]];
    return (t, dt) => { HK.t = t; HK.up = Math.max(0, 1 - Math.abs(t - 1.4) / 0.5); while (k < ev.length && t >= ev[k][0]) ev[k++][1](); };
  })()`,
  bossBtn: `(() => { ${HANDS}
    const W = BOSS.W; VR.yaw = 0; VR.pitch = 0.22; W.dbg.light([[0, 0], [1, 1], [2, 2]]); W.dbg.aura(-1); let k = 0;
    const ev = [[0.3, () => flick(1, 0)], [1.2, () => W.dbg.throwOrb(4, 'R')], [1.7, () => flick(0, 1)], [2.8, () => flick(1, 2)]];
    return (t, dt) => { HK.t = t; while (k < ev.length && t >= ev[k][0]) ev[k++][1](); };
  })()`,
  zbBtn: `(() => { ${HANDS}
    VR.yaw = 0; VR.pitch = -0.2; ZB.W.crowd(60, 0, -14, 5); ZB.W.crowd(40, 0, -24, 6); let k = 0;
    const ev = [[0.4, () => flick(1, 0)], [1.3, () => flick(0, 1)], [1.9, () => area('ougi', 2)], [3.2, () => flick(1, 0)]];
    return (t, dt) => { HK.t = t; HK.up = Math.max(0, 1 - Math.abs(t - 2.1) / 0.5); while (k < ev.length && t >= ev[k][0]) ev[k++][1](); };
  })()`,
  sbBtn: `(() => { ${COMMON}
    SETTINGS.sbPos = 'mid'; SETTINGS.sbMove = false; sbUI(); let st = 0;
    return (t, dt) => { HK.t = t;
      if (st === 0 && t >= 0.15) { st = 1; if (!SANDBOX.open) $('sbMenu').click(); }
      if (st === 1 && t >= 0.9) { st = 2; const bs = [...$('sbList').querySelectorAll('button[data-i]')]; const pick = bs.find(x => /火焰蜥蜴/.test(x.textContent)) || bs[0]; pick && pick.click(); }
      if (st === 2 && t >= 1.4) { st = 2.5; const bs = [...$('sbList').querySelectorAll('button[data-i]')]; const pick = bs.find(x => /^史萊姆$/.test(x.textContent.trim())) || bs[0]; pick && pick.click(); }
      if (st === 2.5 && t >= 1.9) { st = 3; if (SANDBOX.open) $('sbMenu').click(); }
      if (st === 3 && t >= 2.3) { st = 4; flick(1, 1); }
      if (st === 4 && t >= 3.2) { st = 5; flick(0, 2); }
    };
  })()`,
  yjBtn: `(() => { ${COMMON}
    for (const m of MON.list.slice()) { m.hp = 0; }
    VR.yaw = 0; VR.pitch = -0.06; MON.yj = false;   // 錄影：飛劍由這裡直接開（沒有真的手），遊戲的 yjTick 先停
    const ms = [spawnAt('lizard', -0.9, -6, 0.1), spawnAt('knight', 1.3, -7.5, 0.1)];
    for (const m of ms) if (m) m.hp = m.maxHp = 1e6;
    const y = { st: 'mine', t: 0, hold: 0, off: 0, hist: [], cd: 0, keep: true, el: -1 }; YJ[0] = y; yjMake(y);
    const anc = () => VR.cam.position.clone().add(new V(0.3, -0.16, -1.25)); y.pos = anc(); y.m.position.copy(y.pos);
    const UP = new V(0, 1, 0), q = new THREE.Quaternion(), u = new V(); let T = 0, k = 0; const go = [0.4, 1.9, 3.3];
    return (t, dt) => { T += dt; HK.t = t;
      if (y.st === 'mine') { const a = anc(); a.y += Math.sin(T * 2.2) * 0.025 + 0.04; y.pos.lerp(a, Math.min(1, dt * 10)); q.setFromEuler(new THREE.Euler(0, Math.sin(T * 1.3) * 0.38, Math.sin(T * 0.9 + 1) * 0.12)); y.m.quaternion.slerp(q, Math.min(1, dt * 8));
        if (k < go.length && t >= go[k]) { y.tgt = ms[k % 2]; y.st = 'fly'; y.ft = 0; HK.push[1] = t; sfx('whoosh'); k++; } }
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
    await p.goto(`http://127.0.0.1:${PORT}/index.html?sim&nofps&q=${process.env.Q || 'high'}`, { waitUntil: 'load', timeout: 180000 });
    await p.waitForFunction(() => window.__runeOK && window.__sim && !document.getElementById('panel').hidden, null, { timeout: 240000, polling: 300 });
    log('選單好了');
    if (id === 'zbBtn') { await p.evaluate(() => { document.getElementById('zbBtn').click(); }); await p.waitForFunction(() => window.__sim.dbg(`!!ZB.mod && EA.st.zbBtn === 'ok'`), null, { timeout: 60000, polling: 300 }); }   // 搶先體驗：第一下只是開始下載
    await p.evaluate(i => { const x = document.getElementById(i); x.hidden = false; x.click(); }, id);
    if (id === 'arBtn') { await p.waitForTimeout(500); await p.evaluate(() => document.getElementById('arVR').click()); }
    await p.waitForFunction(() => window.__sim.dbg(`mode === 'phone' && MON.on`) && document.getElementById('panel').hidden, null, { timeout: 300000, polling: 500 });
    log('進模式了');
    await p.addStyleTag({ content: '#toast, #tutBox, #newbieBox, #skMini, #skMiniBtn, #phoneCtl, #phoneHud, #hurtVig, #bossBar, #pauseBtn { display: none !important; } body:not(.arpass) #video { opacity: 0 !important; }' });
    await p.waitForFunction(() => !window.__sim.dbg('WARM.on'), null, { timeout: 300000, polling: 500 });   // 「準備法術特效」的遮罩收掉
    log('特效預熱完');
    await p.waitForTimeout(+(process.env.WARM || 3000));
    await p.evaluate(src => { const f = window.__sim.dbg(src); const g = window.__sim.dbg('PAUSE'); window.__rec = { t0: g.gt, f, last: g.gt }; const loop = () => { const t = g.gt - window.__rec.t0, dt = g.gt - window.__rec.last; window.__rec.last = g.gt; if (dt > 0) { try { f(t, dt); } catch (e) { window.__rec.err = String(e); } } window.__rec.t = t; if (!window.__rec.stop) requestAnimationFrame(loop); }; requestAnimationFrame(loop); }, DIR[id]);
    const dir = path.join(OUT, id); fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(dir, { recursive: true });
    const times = []; let n = 0;
    await p.evaluate(() => window.__vt.hold(true));
    while (true) { await p.evaluate(() => window.__vt.frame()); const t = await p.evaluate(() => window.__rec.t || 0); if (t > DUR) break; const buf = await p.screenshot({ type: 'jpeg', quality: 88 }); fs.writeFileSync(path.join(dir, String(n).padStart(3, '0') + '.jpg'), buf); times.push(+t.toFixed(3)); n++; if (n > 400) break; }
    await p.evaluate(() => window.__vt.hold(false));
    const info = await p.evaluate(() => ({ err: window.__rec.err || null, herr: window.__rec.herr || null, mons: window.__sim.dbg('MON.list.length'), q: window.__sim.dbg('typeof QUAL !== "undefined" ? QUAL : null') }));
    fs.writeFileSync(path.join(dir, 'times.json'), JSON.stringify(times));
    sum[id] = { frames: n, fps: +(n / DUR).toFixed(1), ...info, errs: errs.slice(0, 3) }; log(JSON.stringify(sum[id]));
    await ctx.close();
  }
  console.log(JSON.stringify(sum)); await b.close(); srv.close();
})().catch(e => { console.error('ERROR', e); srv.close(); process.exit(1); });
