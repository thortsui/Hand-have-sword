import io,sys
p=r'D:/Documents/ThorWorkSpace/MR Sword game/index.html'
s=io.open(p,encoding='utf-8').read()
def rep(a,b,cnt=1):
    global s
    n=s.count(a)
    if n!=cnt: sys.exit('MISMATCH %d: %s'%(n,a[:80]))
    s=s.replace(a,b)
rep("""const DOME_FS = `uniform vec3 col; uniform float op, time, ortho, grow; varying vec3 vN, vV, vP;""","""const DOME_FS = `uniform vec3 col, hit; uniform float op, time, ortho, grow, hxW; varying vec3 vN, vV, vP;""")
rep("""    float a = (0.025 + hx * 0.5 * smoothstep(0.45, 1.0, r) + rim * 0.6 + wave * hx * 0.45 + f * 0.2 + front * 0.8) * op;   // 六角格只在外圈看得到，中間留給符陣 if (a < 0.004) discard;
    vec3 c = mix(col, vec3(1.0), clamp(rim * 0.5 + front + wave * hx * 0.5, 0.0, 1.0));
    gl_FragColor = vec4(c * a, a * 0.3); }`;""","""    // hxW＝1（光之盾，V0.1.27）：六角格整面都看得到＋暗色描邊（亮背景）、6 秒的掃描流光、怪物撞到的地方一圈六角漣漪
    float hd = hexD(hexCell(vP.xy * 4.5)), dk = hxW * (smoothstep(0.33, 0.4, hd) - smoothstep(0.4, 0.44, hd));
    float scan = hxW * exp(-pow((vP.y + 1.1 - fract(time / 3.0) * 2.4) / 0.1, 2.0));
    float hr = length(vP.xy - hit.xy), rip = hit.z < 1.0 ? exp(-pow((hr - hit.z * 0.9) / 0.07, 2.0)) * (1.0 - hit.z) : 0.0;
    float hxA = hx * mix(0.5 * smoothstep(0.45, 1.0, r), 0.42 + 0.25 * f, hxW);
    float a = (0.025 + hxA + rim * 0.6 + wave * hx * 0.45 + f * 0.2 + front * 0.8 + (scan + rip * 1.6) * hx) * op;   // 一般結界：六角格只在外圈看得到，中間留給符陣
    if (a < 0.004 && dk < 0.004) discard;
    vec3 c = mix(col, vec3(1.0), clamp(rim * 0.4 + front + (wave * 0.5 + scan * 0.4 + rip * 0.4) * hx, 0.0, 0.4 + 0.6 * (1.0 - hxW)));
    gl_FragColor = vec4(c * a, a * 0.3 + dk * 0.4 * op); }`;""")
rep("""uniforms: { col: { value: new THREE.Color(colHex) }, op: { value: 0 }, time: { value: 0 }, ortho: { value: 0 }, grow: { value: 0 } }, vertexShader: BUBBLE_VS, fragmentShader: DOME_FS""","""uniforms: { col: { value: new THREE.Color(colHex) }, op: { value: 0 }, time: { value: 0 }, ortho: { value: 0 }, grow: { value: 0 }, hxW: { value: 0 }, hit: { value: new V3(0, 0, 9) } }, vertexShader: BUBBLE_VS, fragmentShader: DOME_FS""")
# shield
rep("""function castShield() {
  const u = FXU(), ph = phoneLike(), R0 = u * (ph ? 0.32 : 0.28);
  sfx('arm'); sfx('done'); if (MON.on) { MON.shieldT = 6; $('monFrame').classList.add('shield'); }
  for (let i = 0; i < 2; i++) { const seal = makeSeal(5, 33), p0 = palmSpot(i) || stanceMid();
    addLfx({ name: 'shield', dur: 6, pos: p0.clone(), R: R0, em: {}, upd(f, dt, t) {
      const sp = palmSpot(i), k2 = 1 - Math.exp(-dt / 0.06); if (sp) f.pos.lerp(sp, k2);
      const fade = Math.min(1, f.t / 0.15, (f.dur - f.t) / 0.6), nrm = ph ? null : f.pos.clone().sub(camLocal()), R = f.R * (0.92 + 0.08 * Math.sin(t * 5 + i * 2));   // MR：盾面朝前、符陣正對玩家
      seal.upd(f.pos, R, nrm && nrm.lengthSq() > 1e-6 ? nrm : null, t + i * 1.7, f.t, fade, dt);""","""const shieldHits = [];   // 光之盾被怪物撞到的位置（特效座標）→ 盾面上一圈六角漣漪
function castShield() {
  const u = FXU(), ph = phoneLike(), R0 = u * (ph ? 0.32 : 0.28) * 2.4;   // V0.1.27：以前只有掌心大小（像金幣）→ 約 2.4 倍
  sfx('arm'); sfx('done'); if (MON.on) { MON.shieldT = 6; $('monFrame').classList.add('shield'); }
  shieldHits.length = 0;
  for (let i = 0; i < 2; i++) { const seal = makeSeal(5, 33), p0 = palmSpot(i) || stanceMid(); if (seal.dm) seal.dm.material.uniforms.hxW.value = 1;
    const side = i === 0 ? -1 : 1, tiltN = new V3(side * 0.32, 0.18, 1).normalize();   // 手機：圓頂朝鏡頭稍微往外側傾斜，靠邊緣的光看得出是曲面
    addLfx({ name: 'shield', dur: 6, pos: p0.clone(), R: R0, em: {}, upd(f, dt, t) {
      const sp = palmSpot(i), k2 = 1 - Math.exp(-dt / 0.06); if (sp) f.pos.lerp(sp, k2);
      const fade = Math.min(1, f.t / 0.15, (f.dur - f.t) / 0.6), nrm = ph ? tiltN : f.pos.clone().sub(camLocal()), R = f.R * (0.96 + 0.04 * Math.sin(t * 5 + i * 2));   // MR：盾面朝前、符陣正對玩家
      seal.upd(f.pos, R, nrm && nrm.lengthSq() > 1e-6 ? nrm : null, t + i * 1.7, f.t, fade, dt);
      if (seal.dm) { const H = seal.dm.material.uniforms.hit.value; H.z += dt / 0.6;   // 漣漪：0.6 秒擴散完
        for (let n = shieldHits.length - 1; n >= 0; n--) { const q = shieldHits[n]; if (q.p.distanceTo(f.pos) < R * 1.6 || q.near === i) { const lp = seal.dm.worldToLocal(space.localToWorld(q.p.clone())); H.set(clamp(lp.x, -1, 1), clamp(lp.y, -1, 1), 0); q.used = (q.used || 0) | (1 << i); } if (q.used === 3 || fxT - q.t > 0.1) shieldHits.splice(n, 1); } }""")
# hook in flash: monster bounce flash color 0xffd86a
rep("""function flash(pos, size, dur, col = 0xffa040) { if (ANC) size *= 0.4;   /* 森林的落點：放大之後閃光會變成一大顆白球，縮小 */""","""function flash(pos, size, dur, col = 0xffa040) { if (ANC) size *= 0.4;   /* 森林的落點：放大之後閃光會變成一大顆白球，縮小 */
  if (col === 0xffd86a && typeof shieldHits !== 'undefined' && MON.shieldT > 0) { let near = 0, bd = 1e9; for (let i = 0; i < 2; i++) { const s2 = palmSpot(i); if (s2 && s2.distanceTo(pos) < bd) { bd = s2.distanceTo(pos); near = i; } } shieldHits.push({ p: pos.clone(), t: fxT, near }); }   // 怪物被光之盾彈開（那一下的閃光是這個顏色）→ 盾面漣漪""")
# six7: no box man when 3D 67 available
rep("""function castSixSeven() {
  const ph = phoneLike(), g = new THREE.Group(), mats = [];""","""function castSixSeven() {
  const ph = phoneLike(), g = new THREE.Group(), mats = [], has3d = FX3D_ON && !!FX3X.stance;   // V0.1.27：有立體 67 就只留 67（拿掉黑色方塊人、後面的白色橢圓光暈）""")
rep("""  const glow = new THREE.Mesh(glowGeo, spriteMat(0xffffff, 0.22)); glow.renderOrder = 40; glow.position.set(0, 1.0, -0.1); glow.scale.set(1.5, 2.2, 1); g.add(glow);
  space.add(g);""","""  const glow = new THREE.Mesh(glowGeo, spriteMat(0xffffff, 0.22)); glow.renderOrder = 40; glow.position.set(0, 1.0, -0.1); glow.scale.set(1.5, 2.2, 1); g.add(glow);
  if (!has3d) space.add(g);""")
rep("""lit: [1.4, { col: 0xffd060, a: 0.3, dim: 0.2 }] }); }   // 頭上閃亮的立體「67」""","""lit: [1.4, { col: 0xffd060, a: MON.vr ? 0.3 : 0.15 }] }); }   // 頭上閃亮的立體「67」""")
io.open(p,'w',encoding='utf-8',newline='').write(s)
print('ok')
