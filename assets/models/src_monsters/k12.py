import io,sys
p=r'D:/Documents/ThorWorkSpace/MR Sword game/index.html'
s=io.open(p,encoding='utf-8').read()
def rep(a,b,cnt=1):
    global s
    n=s.count(a)
    if n!=cnt: sys.exit('MISMATCH %d: %s'%(n,a[:80]))
    s=s.replace(a,b)
rep("""(sk.els || []).includes(BUFF.el)) ? 1 : 0);   // 寶箱怪的強化：數量 +1 c.mix = !!sk.mix; c.age = 0;""","""(sk.els || []).includes(BUFF.el)) ? 1 : 0); /* 寶箱怪的強化：數量 +1（V0.1.27 修正：後面這幾句以前被寫進註解裡，雙屬性球、重設位置都沒執行） */ c.mix = !!sk.mix; c.age = 0;""")
rep("""function ballOrb(i, el) { let b = balls[i]; if (!b || b.userData.el !== el) {""","""function ballOrb(i, el) { let b = balls[i]; if (!b || b.userData.el !== el || b.userData.mixKey) {""")
rep("""      ballOrb(i, c.el).userData.upd(c.pos, D, t + i * 7, WUP, dt, 1 + 0.08 * Math.sin(t * 13));""","""      const mk = c.mix && c.el2 != null && c.el2 !== c.el ? c.el + ',' + c.el2 : null;   // V0.1.27：雙屬性的球拿在手上＝兩種元素合在一顆（以前只看得到第一種）
      let bo; if (mk) { bo = balls[i]; if (!bo || bo.userData.mixKey !== mk) { if (bo) bo.userData.kill(); bo = balls[i] = makeDuoOrb(c.el, c.el2); bo.userData.mixKey = mk; } } else bo = ballOrb(i, c.el);
      bo.userData.upd(c.pos, D, t + i * 7, WUP, dt, 1 + 0.08 * Math.sin(t * 13)); if (bo.isObject3D) bo.visible = true;
      satUpd(i, c, D, t, dt);""")
rep("""      if (balls[i]) balls[i].visible = false; tetherRing(i, null);""","""      if (balls[i]) balls[i].visible = false; tetherRing(i, null); satUpd(i, null);""")
rep("""function ballOrb(i, el) {""","""// V0.1.27：三連（或更多）的球拿在手上：主球旁邊繞著 2～4 顆 0.45 倍的小球（手機 2 顆），看得出是「三連」
const sats = Array.from({ length: 10 }, () => []);
function satUpd(i, c, D, t, dt) {
  const L = sats[i], n = c && c.multi > 1 ? Math.min(MOBILE ? 2 : 4, c.multi - 1) : 0;
  const want = j => (c.mix && c.el2 != null && j % 2 === 0 ? c.el2 : c.el);
  for (let j = L.length - 1; j >= 0; j--) if (j >= n || L[j].userData.el !== want(j)) { L[j].userData.kill(); L.splice(j, 1); }
  if (!n) return;
  while (L.length < n) L.push(makeOrb(want(L.length), 33));
  const ph = phoneLike();
  L.forEach((m, j) => { const a = t * 4.2 + j * 6.283 / n, r = D * 1.05, p = c.pos.clone().add(ph ? new V3(Math.cos(a) * r, Math.sin(a) * r * 0.8, 0) : new V3(Math.cos(a) * r, Math.sin(a * 0.7) * r * 0.35, Math.sin(a) * r));
    m.userData.upd(p, D * 0.45, t + j * 2.3, WUP, dt, 1); });
}
function ballOrb(i, el) {""")
# N2 ring / cross / barrage
rep("""  else if (kind === 'ring') { for (let r = 0; r < 2; r++) for (let j = 0; j < 7; j++) ev.push([r * 0.45 + j * 0.035, () => boom(C.clone().add(fOff(j / 7 * 6.283 + r * 0.45, (0.9 + r * 0.9) * R)), 0.75 + 0.25 * r, el)]); shake(0.5); tline('ring', 1.3, ev); }
  else if (kind === 'cross') { ev.push([0, () => novaAt(C, el, hs, 0.8)]); for (let st = 1; st <= 2; st++) for (let j = 0; j < 4; j++) ev.push([0.15 + st * 0.16, () => boom(C.clone().add(fOff(j * 1.5708 + 0.7854, st * 0.85 * R)), 0.7 + 0.25 * st, el)]); shake(0.6); tline('cross', 1.1, ev); }""","""  // V0.1.27：環陣、十字：每顆爆炸縮小（0.6）、間距拉大，地上先畫出環／十字的導引紋，讀得出形狀（以前炸成一團）
  else if (kind === 'ring') { guideMarks(el, [1.25, 2.4].map(r0 => Array.from({ length: 41 }, (_, q) => C.clone().add(fOff(q / 40 * 6.283, r0 * R)))), 1.4);
    for (let r = 0; r < 2; r++) for (let j = 0; j < 7; j++) ev.push([0.18 + r * 0.45 + j * 0.035, () => boom(C.clone().add(fOff(j / 7 * 6.283 + r * 0.45, (1.25 + r * 1.15) * R)), (0.75 + 0.25 * r) * 0.6, el)]); shake(0.5); tline('ring', 1.5, ev); }
  else if (kind === 'cross') { guideMarks(el, [0, 1].map(q => [C.clone().add(fOff(0.7854 + q * 1.5708, 2.5 * R)), C.clone().add(fOff(0.7854 + q * 1.5708 + 3.1416, 2.5 * R))]), 1.2);
    ev.push([0.12, () => novaAt(C, el, hs, 0.6)]); for (let st = 1; st <= 2; st++) for (let j = 0; j < 4; j++) ev.push([0.25 + st * 0.16, () => boom(C.clone().add(fOff(j * 1.5708 + 0.7854, st * 1.1 * R)), (0.7 + 0.25 * st) * 0.6, el)]); shake(0.6); tline('cross', 1.2, ev); }""")
rep("""      shots.push({ m: fx3dHas(el, 'createBolt') ? makeBolt3d(el) : makeOrb(el, 33), el, pos: p0.clone(), dir: d, speed: (phoneLike() ? 3 : 12) * sp, D: FB_D * hs * 0.55 * (el === 1 || el === 2 ? 1.5 : 1), age: 0, life: 1.2, em: {} }); sfx(el === 2 ? 'zap' : 'throw'); }]);""","""      shots.push({ m: fx3dHas(el, 'createBolt') ? makeBolt3d(el) : makeOrb(el, 33), el, pos: p0.clone(), dir: d, speed: (phoneLike() ? 3 : 12) * sp, D: FB_D * hs * 0.55 * (el === 1 || el === 2 ? 1.5 : 1) * 2, age: 0, life: 1.2, em: {}, rib: true }); sfx(el === 2 ? 'zap' : 'throw'); }]);   // V0.1.27：連射大 2 倍＋帶狀拖尾（森林裡以前小到看不見）""")
rep("""function castN2(i, kind, el, spot, hs) {""","""// 地上的導引紋：一條條細線（元素色＋暗色描邊），0.2 秒畫出來、停一下、淡掉
function guideMarks(el, paths, dur) {
  const nB = paths.length, nS = Math.max(...paths.map(p => p.length)) - 1, W = fR0() * 0.035, l = makeBolts(nB, nS, ENCH_COL[el], space, 30, W), d = makeDarkBolts(nB, nS, 0x06070a, 29, W * 2.2);
  addLfx({ name: 'guide', dur, upd(f) { const u = Math.min(1, f.t / 0.2), fo = Math.min(1, (f.dur - f.t) / 0.4), ps = paths.map(p => p.slice(0, Math.max(2, Math.ceil(p.length * u))));
    setPaths(l, ps); setPaths(d, ps); l.material.uniforms.op.value = 0.85 * fo; d.material.uniforms.op.value = 0.45 * fo; },
    kill() { for (const x of [l, d]) { space.remove(x); x.geometry.dispose(); x.material.dispose(); } } });
}
function castN2(i, kind, el, spot, hs) {""")
# shot ribbon for rib flag
rep("""    if (f.el !== 4 && !f.m.userData.is3d) { const ud = f.m.userData; if (!ud.rib)""","""    if (f.el !== 4 && (!f.m.userData.is3d || f.rib)) { const ud = f.m.userData; if (!ud.rib)""")
# ult
rep("""      for (let el = 0; el < 5; el++) boom(c0.clone().add(rv3(u * 0.3)), 3.4, el);""","""      for (let el = 0; el < 5; el++) boom(c0.clone().add(rv3(u * 0.3)), [3.0, 2.0, 2.0, 2.6, 2.6][el], el);   // V0.1.27：五元素平衡（冰、雷以前佔滿畫面）""")
rep("""      flash(c0, u * 9, 0.9, 0xffffff); pillar.visible = true;""","""      flash(c0, u * 2.6, 0.3, 0xffffff); pillar.visible = true;""")
rep("""fx3dAdd(FX3X.storm.createUltimate({ mobile: MOBILE }), c0, u * 0.9, { rot: fx3dFace(c0), max: 4.5, lit: [3.5, { a: 0.5, flash: true, dim: 0.4 }] }); } });""","""fx3dAdd(FX3X.storm.createUltimate({ mobile: MOBILE }), c0, u * 1.25, { rot: fx3dFace(c0), max: 4.5, lit: [3.5, { a: MON.vr ? 0.5 : 0.25, flash: true }] }); } });   // V0.1.27：彩色光柱當主體（放大）""")
# fuseN offsets
rep("""    if (prs.length > 1) addLfx({ name: 'fuseN', dur: 0.6 * prs.length, k: 1, upd(f) { while (f.k < prs.length && f.t >= f.k * 0.6) { const q = prs[f.k]; withBoost(sk.boost || 1, () => one(q[0], q[1], palmSpot(i) || spot)); f.k++; } } });""","""    // V0.1.27：第 2、3…招往前／兩側錯開、縮成 0.8（以前三招疊在同一點）
    const offK = k2 => fOff(k2 === 1 ? 1.5708 : k2 % 2 ? 0.35 : 2.79, fR0() * 0.9);
    if (prs.length > 1) addLfx({ name: 'fuseN', dur: 0.6 * prs.length, k: 1, upd(f) { while (f.k < prs.length && f.t >= f.k * 0.6) { const q = prs[f.k], k2 = f.k; withBoost((sk.boost || 1) * 0.8, () => one(q[0], q[1], (palmSpot(i) || spot).clone().add(offK(k2)))); f.k++; } } });""")
# combo crumble boom smaller
rep("""    ev.push([0, () => castVortex(i, els[0], C, hs)]); els.forEach((e, j) => ev.push([1.2 + j * 0.25, () => boom(C.clone().add(fOff(j * 6.283 / n, 0.25 * R)), 1.6, e)]));""","""    ev.push([0, () => castVortex(i, els[0], C, hs)]); els.forEach((e, j) => ev.push([1.2 + j * 0.25, () => boom(C.clone().add(fOff(j * 6.283 / n, 0.45 * R)), 1.1, e)]));   // V0.1.27：縮小、散開一點（以前白雲擋住整個畫面）""")
io.open(p,'w',encoding='utf-8',newline='').write(s)
print('ok')
