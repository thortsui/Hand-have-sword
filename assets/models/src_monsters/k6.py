import io,sys
p=r'D:/Documents/ThorWorkSpace/MR Sword game/index.html'
s=io.open(p,encoding='utf-8').read()
def rep(a,b,cnt=1):
    global s
    n=s.count(a)
    if n!=cnt: sys.exit('MISMATCH %d: %s'%(n,a[:80]))
    s=s.replace(a,b)
rep("""function startEnch(el) {
  endEnch(); ench.el = el; ench.t = ENCH_T; ench.cd = 0.3; ench.hist.length = 0;
  ench.aura = makeBolts(3, 10, ENCH_COL[el], space, 37, 0.02 * fxS());
  const { b0, b1 } = bladePts(); for (let i = 0; i < 40; i++) emit(b0.clone().lerp(b1, rf()), rv3(0.6 * fxS()), 0.3 + rf() * 0.3, 0.03 * fxS(), PK_EL[el], 2, el);
  flash(b0.clone().lerp(b1, 0.5), 0.5 * fxS(), 0.25, EL[el].glow); sfx(SND_EL[el]); fireLog.push('ench:' + el);
}
function endEnch() { if (ench.aura) { space.remove(ench.aura); ench.aura.geometry.dispose(); ench.aura.material.dispose(); ench.aura = null; } if (ench.el >= 0) fireLog.push('ench-end'); ench.el = -1; }""","""// V0.1.27（K）：暗色的線（一般混色、壓暗後面）：加法的光線底下墊一層，亮背景（白天鏡頭）也看得到輪廓
const BOLT_DARK_FS = `uniform vec3 col; uniform float op; varying vec2 vS; varying float vL;
  void main(){ float d = length(vec2(max(0.0, max(-vS.x, vS.x - vL)), vS.y)), a = smoothstep(1.0, 0.35, d) * op; if (a < 0.004) discard; gl_FragColor = vec4(col * a, a); }`;
function makeDarkBolts(nB, nSeg, color, order, W) { const l = makeBolts(nB, nSeg, color, space, order, W); const m0 = l.material; l.material = new THREE.ShaderMaterial({ uniforms: m0.uniforms, vertexShader: BOLT_VS, fragmentShader: BOLT_DARK_FS, ...PREMUL }); m0.dispose(); return l; }
const swordX = () => new V3(1, 0, 0).applyQuaternion(sword.quaternion);   // 劍身的寬度方向（刃口朝外）
let enchIceGeo = null;
function enchFree(o) { if (!o) return; space.remove(o); o.geometry !== enchIceGeo && o.geometry.dispose(); o.material !== iceMatShard && o.material.dispose(); }
function startEnch(el) {
  endEnch(); ench.el = el; ench.t = ENCH_T; ench.cd = 0.3; ench.hist.length = 0; ench.age = 0;
  const S = fxS(), { b0, b1 } = bladePts(), L = b0.distanceTo(b1) || 0.5;
  ench.aura = makeBolts(3, 10, ENCH_COL[el], space, 37, (el === 2 ? 0.02 : el === 4 ? 0.014 : 0.008) * S);   // 劍身的光：雷是亂跳的閃電；其他只剩很細的一條（主角是各元素自己的東西）
  ench.dark = makeDarkBolts(1, 1, el === 4 ? 0x1a0e04 : el === 2 ? 0x0c0620 : 0x080a10, 35, (el === 2 || el === 4 ? 0.03 : 0.018) * S);   // 劍身後面的暗底
  if (el === 3) ench.helix = makeBolts(3, 26, 0x9ffff0, space, 37, 0.006 * S);   // 風：繞著劍身轉的螺旋細絲
  if (el === 1) {   // 冰：沿著兩邊刃口長出一排實心冰晶
    if (!enchIceGeo) enchIceGeo = hexCrystal(0.17, 0.44, 0.24);
    const n = MOBILE ? 8 : 14, im = new THREE.InstancedMesh(enchIceGeo, iceMatShard, n); im.frustumCulled = false; im.renderOrder = 34; space.add(im);
    ench.ice = { im, n, sd: Array.from({ length: n }, (_, j) => ({ v: 0.12 + 0.84 * (j + rf() * 0.6) / n, side: j % 2 ? 1 : -1, s: 0.6 + rf() * 0.6, tl: 0.35 + rf() * 0.5, d: rf() * 0.12 })) };
  }
  // 起手：一道亮帶從護手掃到劍尖（0.15 秒），沿路往兩側噴細火花線（以前是一大顆硬邊圓光）
  const sweep = makeBolts(1, 1, ENCH_COL[el], space, 38, 0.02 * S), sDark = makeDarkBolts(1, 1, 0x05060a, 36, 0.03 * S);
  addLfx({ name: 'enchSweep', dur: 0.2, upd(f, dt) {
    if (!swordReady()) return; const { b0, b1 } = bladePts(), u = Math.min(1, f.t / 0.15), X = swordX(), hd = b0.clone().lerp(b1, u), tl = b0.clone().lerp(b1, Math.max(0, u - 0.3));
    setPaths(sweep, [[tl, hd]]); setPaths(sDark, [[tl, hd]]); const fo = f.t < 0.15 ? 1 : Math.max(0, 1 - (f.t - 0.15) / 0.05); sweep.material.uniforms.op.value = fo; sDark.material.uniforms.op.value = 0.5 * fo;
    if (f.t < 0.15) rate(f.em, 's', 260, dt, () => { const sd = rf() < 0.5 ? -1 : 1; emit(hd.clone(), X.clone().multiplyScalar(sd * (2.2 + rf() * 2.2) * S).add(rv3(0.4 * S)), 0.12 + rf() * 0.12, 0.008 * S, 'ember', 6, el, el === 3 ? { col: [0.85, 1, 0.97] } : null); });
  }, kill() { for (const l of [sweep, sDark]) { space.remove(l); l.geometry.dispose(); l.material.dispose(); } } });
  void L; sfx(SND_EL[el]); fireLog.push('ench:' + el);
}
function endEnch() { if (ench.aura) { space.remove(ench.aura); ench.aura.geometry.dispose(); ench.aura.material.dispose(); ench.aura = null; }
  for (const k2 of ['dark', 'helix']) if (ench[k2]) { space.remove(ench[k2]); ench[k2].geometry.dispose(); ench[k2].material.dispose(); ench[k2] = null; }
  if (ench.ice) { space.remove(ench.ice.im); ench.ice.im.dispose(); ench.ice = null; }
  if (ench.el >= 0) fireLog.push('ench-end'); ench.el = -1; }""")
rep("""  ench.aura.material.uniforms.op.value = fade * (el === 2 ? 0.75 + 0.25 * rf() : 0.85 + 0.15 * Math.sin(t * 12));
  const kd = ['fire', 'spark', 'spark', 'streak', 'rock'][el];
  rate(ench.em, 'a', (el === 0 ? 70 : 45) * fade, dt, () => { const p = b0.clone().lerp(b1, rf()); emit(p, el === 0 ? new V3(rnd(0.05), 0.35, rnd(0.05)).multiplyScalar(S) : rv3(0.15 * S), 0.3 + rf() * 0.3, (el === 0 ? 0.04 + rf() * 0.03 : 0.02) * S, kd, 1, el, el === 3 ? { col: [0.8, 1, 0.95] } : null); });
  if (el === 1) rate(ench.em, 'm', 12 * fade, dt, () => emit(b0.clone().lerp(b1, rf()), new V3(0, -0.05, 0), 1, 0.05 * S, 'smoke', 0.5, 1));
  void L;
}""","""  ench.age = (ench.age || 0) + dt;
  ench.aura.material.uniforms.op.value = fade * (el === 2 ? 0.75 + 0.25 * rf() : el === 4 ? 0.6 : 0.45) * (0.9 + 0.1 * Math.sin(t * 12));
  if (ench.dark) { setPaths(ench.dark, [[b0, b1]]); ench.dark.material.uniforms.op.value = fade * (el === 2 || el === 4 ? 0.55 : 0.35); }
  const X = swordX(), ax = b1.clone().sub(b0).normalize();
  if (el === 0) {   // 火：順著上升速度拉長的火舌細絲＋小火星＋暗色煙縷（以前是一顆顆圓火團疊成一串）
    rate(ench.em, 'a', 95 * fade, dt, () => { const p = b0.clone().lerp(b1, rf()).addScaledVector(X, rnd(0.012) * L); emit(p, new V3(rnd(0.12), 0.55 + rf() * 0.45, rnd(0.12)).multiplyScalar(S), 0.22 + rf() * 0.2, (0.006 + rf() * 0.006) * S, 'flame', 2.5, 0, rf() < 0.3 ? { hot: true } : null); });
    rate(ench.em, 'e', 22 * fade, dt, () => emit(b0.clone().lerp(b1, rf()), new V3(rnd(0.3), 0.5 + rf() * 0.6, rnd(0.3)).multiplyScalar(S), 0.4 + rf() * 0.3, 0.006 * S, 'ember', 1.5, 0));
    rate(ench.em, 'k', 6 * fade, dt, () => emit(b0.clone().lerp(b1, 0.3 + rf() * 0.7), new V3(rnd(0.05), 0.18, rnd(0.05)).multiplyScalar(S), 0.9, 0.03 * S, 'smoke', 0.8, 0));
  } else if (el === 1) {   // 冰：刃口一排冰晶（慢慢長出來）＋細霜粒
    const I = ench.ice; if (I) { const M4 = new THREE.Matrix4(), q = new THREE.Quaternion(), sv = new V3(), grow = Math.min(1, ench.age / 0.3);
      I.sd.forEach((d, j) => { const dir = X.clone().multiplyScalar(d.side).addScaledVector(ax, d.tl).normalize(), base = b0.clone().lerp(b1, d.v).addScaledVector(X, d.side * L * (0.022 + d.d * 0.1)), sz = L * 0.075 * d.s * grow * fade * (d.v > 0.85 ? 0.6 : 1);
        q.setFromUnitVectors(UP, dir); base.addScaledVector(dir, sz * 0.4); M4.compose(base, q, sv.set(sz, sz, sz)); I.im.setMatrixAt(j, M4); }); I.im.instanceMatrix.needsUpdate = true; }
    rate(ench.em, 'a', 28 * fade, dt, () => emit(b0.clone().lerp(b1, rf()), rv3(0.08 * S).add(new V3(0, -0.04 * S, 0)), 0.6 + rf() * 0.4, 0.007 * S, 'snow', 1, 1));
    rate(ench.em, 'm', 5 * fade, dt, () => emit(b0.clone().lerp(b1, rf()), new V3(0, -0.05, 0), 1, 0.04 * S, 'smoke', 0.5, 1));
  } else if (el === 3) {   // 風：三條螺旋細絲繞著劍身轉
    if (ench.helix) { const Y = new V3().crossVectors(ax, X).normalize(), paths = [];
      for (let h = 0; h < 3; h++) { const pts = []; for (let j = 0; j <= 26; j++) { const v = j / 26, a = v * 9.5 - t * 11 + h * 2.094, r = L * (0.03 + 0.035 * Math.sin(v * 3.14)) ; pts.push(b0.clone().lerp(b1, v).addScaledVector(X, Math.cos(a) * r).addScaledVector(Y, Math.sin(a) * r)); } paths.push(pts); }
      setPaths(ench.helix, paths); ench.helix.material.uniforms.op.value = fade * 0.8; }
    rate(ench.em, 'a', 18 * fade, dt, () => { const p = b0.clone().lerp(b1, rf()); emit(p, X.clone().multiplyScalar(rnd(0.6) * S).add(rv3(0.1 * S)), 0.25 + rf() * 0.2, 0.012 * S, 'streak', 1, 3, { col: [0.8, 1, 0.95] }); });
  } else {   // 雷、土：照舊（加了暗底）
    const kd = el === 2 ? 'spark' : 'rock';
    rate(ench.em, 'a', 45 * fade, dt, () => { const p = b0.clone().lerp(b1, rf()); emit(p, rv3(0.15 * S), 0.3 + rf() * 0.3, 0.02 * S, kd, 1, el); });
  }
}""")
io.open(p,'w',encoding='utf-8',newline='').write(s)
print('ok')
