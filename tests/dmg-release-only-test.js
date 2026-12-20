// 2026-12-20 規則測試（使用者：「法術單純結印，或者拿著什麼元素球這種的，不要造成任何的傷害；只有丟出去或者捏爆它才會造成傷害。」）
// 平面怪物模式（手機鏡頭）＋森林各跑一次；特效用舊版粒子（?fx2d，粒子最多、最容易誤傷）和新版 3D 特效各跑一次：
//   ① 拿著元素球（五種元素）貼在怪物身上 N 秒 → 不扣血
//   ② 結印中（連招提示的指尖光點貼在怪物身上）→ 不扣血；比出元素球的那一下（castSkill 的出球粒子）＋接著拿著 → 不扣血
//   ③ 環繞球繞手轉（還沒飛出去）→ 不扣血；跟著手的龍捲（還沒推出去）→ 不扣血；結界碰到怪物 → 只擋不扣血
//   ④ 丟出去命中 → 扣血；捏爆（握拳引爆＝boom）→ 扣血；推出去的龍捲（粒子版）→ 扣血
//   對照：同樣位置直接噴會傷害的粒子（不在手上）→ 扣血（證明粒子傷害這條路本身是通的，①～③ 的 0 不是測試沒打到）
// 用法：node tests/dmg-release-only-test.js [port=8996] [秒數=3]
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8996), SEC = +(process.argv[3] || 3);
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.glb': 'model/gltf-binary', '.wasm': 'application/wasm' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);

const CASES = `(() => {
  const SEC = __SEC__, DT = 1 / 30, N = Math.round(SEC / DT), I = MAXH - 1, out = {};
  NEWBIE.on = false; MON.queue = []; MON.breakT = 1e9; MON.hp = MON.maxHp = 1e9;
  let M = null, P = null, simT = 0;
  const fresh = () => { clearFire(); IMPACTS.length = 0;   /* 落點反應的紀錄也清掉（不然上一個元素剛炸過，下一顆球會變成融合） */ for (const c of C) { c.st = 'none'; c.hint = []; c.seq.length = 0; c.em = {}; } parts.length = 0; MON.list.length = 0;
    MON.packing = true; M = MON.vr ? monSpawn('slime') : monSpawn('slime', 0, 0.55); MON.packing = false; if (MON.vr) { M.w.x = VR.px; M.w.z = VR.pz - 3; }
    M.hp = M.maxHp = 1e6; M.T.imm = null; M.inn = null; M.st = null; P = { x: M.x, y: M.y, wx: M.w && M.w.x, wz: M.w && M.w.z }; };
  const pin = () => { M.x = P.x; M.y = P.y; M.kx = M.ky = 0; if (M.w) { M.w.x = P.wx; M.w.z = P.wz; } M.st = null; M.rcd = 9; };   // 怪物釘在原地、不掛屬性（反應不干擾）
  const at = () => { pin(); if (MON.vr) vrTick(0); return monLocal(M).clone(); };
  const tick = (n, each) => { for (let f = 0; f < n; f++) { pin(); if (each) each(f); animFire(DT, simT += DT); tickMon(DT); if (MON.vr) vrTick(DT); } pin(); };
  const dmg = () => +(1e6 - M.hp).toFixed(3);
  const ballAt = (el, p) => { const c = C[I]; c.st = 'ball'; c.el = el; c.el2 = undefined; c.mix = false; c.multi = 1; c.age = 1; c.pos.copy(p); c.tgt.copy(p); c.anc = null; return c; };
  // 對照：在怪物身上直接噴會傷害的粒子（不在手上）
  fresh(); { const p = at(); tick(N, () => { for (let j = 0; j < 6; j++) emit(at(), rv3(0.01), 0.3, 0.02, 'spark', 0, 2); }); out.control_free_particles = dmg(); }
  // ① 拿著球貼在怪物身上
  out.hold = [];
  for (let el = 0; el < 5; el++) { fresh(); const p = at(); SIM_SPOT = p.clone(); SIM_SPOT.dx = 0; ballAt(el, p); tick(N, () => { const q = at(); SIM_SPOT.copy(q); SIM_SPOT.dx = 0; C[I].tgt.copy(q); C[I].st = 'ball'; }); out.hold.push(dmg()); }
  // 對照：同一條拖尾（trail）不在手上的時候會不會傷害（3D 特效下 trail 不噴粒子 → 0 是正常的）
  out.control_trail = [];
  for (let el = 0; el < 5; el++) { fresh(); const em = {}; tick(N, () => trail(em, at(), FB_D, el, DT, fxS(), null, false)); out.control_trail.push(dmg()); }
  // ② 結印中：連招提示的指尖光點
  out.sealing = [];
  for (let el = 0; el < 5; el++) { fresh(); const c = C[I]; tick(N, () => { c.st = 'none'; c.tip = at(); c.hint = [{ sk: { el }, k: 1 }]; }); c.hint = []; out.sealing.push(dmg()); }
  // ② 比出元素球（castSkill）在怪物身上 → 接著拿著
  out.castOrb = [];
  for (let el = 0; el < 5; el++) { fresh(); const p = at(); const sk = SKILLS.find(s => s.kind === 'orb' && s.el === el && !(s.multi > 1) && !s.mix && s.el2 === undefined);
    SIM_SPOT = p.clone(); SIM_SPOT.dx = 0; const fake = { get: n => SIM_SPOT.clone(), visible: true }; const hs2 = Array.from({ length: MAXH }, () => fake); lastHands = hs2;
    castSkill(I, C[I], { ...sk }, hs2); const st0 = C[I].st; tick(N, () => { SIM_SPOT.copy(at()); SIM_SPOT.dx = 0; C[I].tgt.copy(SIM_SPOT); }); out.castOrb.push({ name: sk.name, st: st0, dmg: dmg() }); }
  // ③ 環繞球：繞手轉 3 秒（還沒到 6 秒飛出去）
  { fresh(); const p = at(); SIM_SPOT = p.clone(); SIM_SPOT.dx = 0; castOrbit(I, 0, p, 1); tick(Math.min(N, 150), () => { SIM_SPOT.copy(at()); SIM_SPOT.dx = 0; }); out.orbitHeld = dmg();
    // 時間到飛出去：球從掌心往外飛（怪物在掌心 → 飛離怪物），所以把怪物搬到其中一顆飛出去的球前面
    const n0 = shots.length; let g = 0; while (shots.length === n0 && g++ < 120) tick(1, () => { SIM_SPOT.copy(at()); SIM_SPOT.dx = 0; });
    const s0 = shots[shots.length - 1]; out.orbitShots = shots.length - n0;
    if (s0 && !MON.vr) { const kd = monKd(), q = s0.pos.clone().addScaledVector(s0.dir, 0.03); P.x = q.x / kd; P.y = q.y / kd; }
    const d0 = dmg(); tick(30); out.orbitAfterFlyOut = +(dmg() - d0).toFixed(3); }
  // ③ 跟著手的龍捲（還沒推出去）→ 推出去（原地放開）之後
  { const key = Object.keys(FUSE).find(k2 => FUSE[k2].kind === 'tornado'); fresh(); const p = at(); duoReset(); const e = spawnEnt(FUSE[key], p, 1, I); e.fade = 1;
    tick(N, () => { e.tgt.copy(at()); e.pos.copy(e.tgt); }); out.tornadoHeld = { name: FUSE[key].name, fx3: !!e.fx3, dmg: dmg() };
    const d0 = dmg(); releaseEnt(e, null); tick(N, () => { e.pos.copy(at()); }); out.tornadoReleased = +(dmg() - d0).toFixed(3); for (const q of ents) killEnt(q); ents.length = 0; duoReset(); }
  // ③ 結界碰到怪物：只擋不扣血
  { fresh(); M.wardCd = 0; wardTouch(M, { el: 0 }); out.wardTouch = dmg(); }
  // ④ 丟出去命中（從怪物前面一點點飛向牠）
  out.throwHit = [];
  for (let el = 0; el < 5; el++) { fresh(); const p = at(), o = p.clone().add(MON.vr ? new V3(0, 0, 0.3) : new V3(0, -0.02, 0));
    shots.push({ m: makeOrb(el, 33), el, pos: o, dir: p.clone().sub(o).normalize(), speed: MON.vr ? 3 : 0.5, D: FB_D, age: 0, life: 2, em: {}, no3: true }); tick(30); out.throwHit.push(dmg()); }
  // ④ 捏爆：手上的球握拳引爆（tickFire 裡握拳 0.5 秒就是 boom(c.pos, 1, c.el)）
  out.fistBurst = [];
  for (let el = 0; el < 5; el++) { fresh(); const p = at(); const c = ballAt(el, p); boom(c.pos, 1, c.el); c.st = 'none'; tick(10); out.fistBurst.push(dmg()); }
  SIM_SPOT = null; clearFire(); MON.list.length = 0; parts.length = 0;
  return out;
})()`;

(async () => {
  const b = await pw.chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const all = {}; let bad = [];
  for (const [label, q, vr] of [['平面怪物・舊版粒子（?fx2d）', 'sim&fx2d', false], ['平面怪物・3D 特效', 'sim', false], ['森林・舊版粒子（?fx2d）', 'sim&fx2d', true], ['森林・3D 特效', 'sim', true]]) {
    const pg = await b.newPage({ viewport: { width: 1000, height: 600 } }); const errs = []; pg.on('pageerror', e => errs.push(e.message));
    await pg.goto(`http://localhost:${port}/index.html?${q}&t=` + Date.now(), { timeout: 180000 }); await pg.waitForFunction(() => window.__sim && window.__runeOK, null, { timeout: 180000 });
    if (q.includes('fx2d')) {} else await pg.waitForFunction(() => window.__sim.dbg('typeof FX3D !== "undefined" && !!FX3D[0]'), null, { timeout: 60000 }).catch(() => {});
    const r = await pg.evaluate(async ([vr, code]) => { const S = window.__sim; document.getElementById('panel').hidden = true;
      if (vr) { S.phoneLike(true); S.vr(true); S.vrView(0, 0, 0, -0.1); } else S.monster(true);
      for (let i = 0; i < 40 && !S.dbg('!!MON2'); i++) await new Promise(r2 => setTimeout(r2, 250));
      return S.dbg(code); }, [vr, CASES.replace('__SEC__', SEC)]);
    r.errors = errs; all[label] = r; await pg.close();
    const z = (n, v) => { if (v !== 0) bad.push(`${label}：${n} 應該是 0，實際 ${v}`); }, pos = (n, v) => { if (!(v > 0)) bad.push(`${label}：${n} 應該 > 0，實際 ${v}`); };
    if (!r || typeof r !== 'object') { bad.push(label + '：測試沒有跑完 ' + JSON.stringify(r)); continue; }
    pos('對照（直接噴粒子）', r.control_free_particles);
    r.hold.forEach((v, el) => z('拿著球 元素' + el, v)); r.sealing.forEach((v, el) => z('結印中指尖光點 元素' + el, v));
    r.castOrb.forEach((o, el) => { z('比出元素球＋拿著 ' + o.name, o.dmg); if (o.st !== 'ball') bad.push(`${label}：${o.name} 沒有變成拿在手上（${o.st}）`); });
    z('環繞球繞手轉', r.orbitHeld); z('跟著手的龍捲', r.tornadoHeld.dmg); z('結界碰到怪物', r.wardTouch);
    if (!vr) pos('環繞球時間到飛出去', r.orbitAfterFlyOut); if (!(r.orbitShots >= 5)) bad.push(`${label}：環繞球時間到應該飛出 5 顆，實際 ${r.orbitShots}`);
    if (!r.tornadoHeld.fx3) pos('推出去的龍捲（粒子版）', r.tornadoReleased);
    r.throwHit.forEach((v, el) => pos('丟出去命中 元素' + el, v)); r.fistBurst.forEach((v, el) => pos('捏爆 元素' + el, v));
    if (errs.length) bad.push(label + '：頁面錯誤 ' + errs.join(' | '));
  }
  console.log(JSON.stringify(all, null, 1));
  console.log(bad.length ? '失敗：\n' + bad.join('\n') : '全部通過');
  await b.close(); srv.close(); process.exit(bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
