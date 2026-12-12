import io,sys
p=r'D:/Documents/ThorWorkSpace/MR Sword game/index.html'
s=io.open(p,encoding='utf-8').read()
def rep(a,b,cnt=1):
    global s
    n=s.count(a)
    if n!=cnt: sys.exit('MISMATCH %d: %s'%(n,a[:80]))
    s=s.replace(a,b)
# fxLit: no dark discs
rep("""  if (!LIT_ON || !tgt || lits.length > 40) return null;
  const col""","""  if (!LIT_ON || !tgt || lits.length > 40) return null;
  if (o.dark) return null;   // V0.1.27（K）：壓暗的圓盤在真實鏡頭畫面上變成一圈灰霧、還會殘留 → 不畫（森林本來就不用它）
  const col""")
rep("""  lits.push({ m, tgt, col, dark: !!o.dark, orb: !!o.orb, k: k * LIT_K, a: Math.min(0.9, (o.a ?? (o.dark ? 0.5 : 0.3)) * (o.dark ? LIT_DARK : LIT_GAIN)), age: 0, out: 0, flash: !!o.flash, ph: Math.random() * 6.28 });
  if (o.dim && !o.dark) fxLit(tgt, k * 2.2, { dark: true, a: o.dim === true ? 0.26 : o.dim, flash: o.flash, orb: o.orb });
  return m;""","""  lits.push({ m, tgt, col, dark: !!o.dark, orb: !!o.orb, k: k * LIT_K, a: Math.min(0.9, (o.a ?? (o.dark ? 0.5 : 0.3)) * (o.dark ? LIT_DARK : LIT_GAIN)), age: 0, out: 0, flash: !!o.flash, fast: !!o.fast, capK: o.capK || 0, late: o.late || 0, ph: Math.random() * 6.28 });
  return m;   // （o.dim 外圈加暗：不再畫，理由同上）""")
rep("""    const L = lits[n], gone = !L.tgt.parent; L.age += dt; if (gone) L.out += dt / 0.3;
    if (L.out >= 1)""","""    const L = lits[n], gone = !L.tgt.parent; L.age += dt; if (gone) L.out += L.orb ? 1 : dt / 0.15;   // 手上／飛行的球一消失光就馬上收掉（以前停在原地淡出 0.3 秒 → 撞擊瞬間旁邊多一團光斑）
    if (L.out >= 1)""")
rep("""cap = litMax() * (L.orb ? 1 : 3) /* 手上的元素球：光不超過丟球的圈；大招：最多 3 倍 */; L.R = Math.min(want, cap);""","""cap = Math.min(litMax() * (L.orb ? 1 : 3) /* 手上的元素球：光不超過丟球的圈；大招：最多 3 倍 */, L.capK ? L.tgt.scale.x * L.capK : 1e9 /* 爆炸的光：最多 capK 倍爆炸大小 */); L.R = Math.min(want, cap);""")
rep("""    const env = L.flash ? (0.15 + 0.85 * Math.exp(-L.age * 2.6)) * Math.min(1, L.age / 0.05) : Math.min(1, L.age / 0.25), fl""","""    const env = (L.flash ? Math.exp(-L.age * (L.fast ? 8 : 2.6)) * Math.min(1, L.age / 0.05) : Math.min(1, L.age / 0.25)) * (L.late ? clamp((L.age - L.late) / 0.3 + 1, 0, 1) * clamp((L.late - L.age) / 0.3 + 1, 0, 1) : 1), fl""")
rep("""    const op = L.vis ? L.a * env * (1 - L.out) * fl * (L.cut || 1) : 0; L.m.visible = op > 0.004 && L.R > 0 && !MON.vr;
    if (MON.vr && op > 0.004 && !L.dark) { L.m.getWorldPosition(ancTmp); litP.addScaledVector(ancTmp, op); litList.push({ x: ancTmp.x, y: ancTmp.y, z: ancTmp.z, col: L.col, e: op * (L.orb ? 1 : 2.2) }); litE += op * (L.orb ? 1 : 2.2); litC.r += L.col.r * op; litC.g += L.col.g * op; litC.b += L.col.b * op; litW += op; } L.m.material.uniforms.uA.value = op; L.m.scale.setScalar(Math.max(1e-4, L.R * (1 + 0.25 * L.out)));
  }
}""","""    const op = L.vis ? L.a * env * (1 - L.out) * fl * (L.cut || 1) : 0; L.m.visible = op > 0.004 && L.R > 0 && !MON.vr; L.op = op;
    if (MON.vr && op > 0.004 && !L.dark) { L.m.getWorldPosition(ancTmp); litP.addScaledVector(ancTmp, op); litList.push({ x: ancTmp.x, y: ancTmp.y, z: ancTmp.z, col: L.col, e: op * (L.orb ? 1 : 2.2) }); litE += op * (L.orb ? 1 : 2.2); litC.r += L.col.r * op; litC.g += L.col.g * op; litC.b += L.col.b * op; litW += op; } L.m.material.uniforms.uA.value = op; L.m.scale.setScalar(Math.max(1e-4, L.R * (1 + 0.25 * L.out)));
  }
  // 同一格內所有光累加有上限（好幾顆爆炸疊在一起時，鏡頭畫面不會整片洗白）
  let sum = 0; for (const L of lits) if (L.m.visible) sum += L.op; if (sum > LIT_SUM) { const f = LIT_SUM / sum; for (const L of lits) L.m.material.uniforms.uA.value = L.op * f; }
  if (litE > 1.2) { const f = 1.2 / litE; litE = 1.2; for (const q of litList) q.e *= f; }
}
const LIT_SUM = 0.9;""")
# flash shader
rep("""const flashes = [];
function flash(pos, size, dur, col = 0xffa040) { if (ANC) size *= 0.4;   /* 森林的落點：放大之後閃光會變成一大顆白球，縮小 */
  const sp = new THREE.Mesh(glowGeo, spriteMat(col, 1)); sp.renderOrder = 35; sp.position.copy(pos); space.add(sp); flashes.push({ sp, age: 0, dur, size }); }""","""const flashes = [];
// V0.1.27（K）：閃光改成朝鏡頭的方形面片：邊緣平滑漸弱的小圓＋5 條細長星芒（以前是多邊形光球 → 撞擊瞬間一塊硬邊白圓盤）
const flashGeo = new THREE.PlaneGeometry(2, 2);
const FLASH_VS = `varying vec2 vP; void main(){ vP = position.xy; vec4 mv = modelViewMatrix * vec4(0., 0., 0., 1.); float s = length(modelMatrix[0].xyz);
  if (projectionMatrix[2][3] != 0.) { s = length((modelViewMatrix * vec4(1., 0., 0., 0.)).xyz); }
  mv.xy += position.xy * s; gl_Position = projectionMatrix * mv; }`;
const FLASH_FS = `precision highp float; uniform vec3 uCol; uniform float uOp, uRot, uN; varying vec2 vP;
void main(){ float r = length(vP); if (r >= 1.) discard; float a = atan(vP.y, vP.x) + uRot;
  float core = exp(-r * r * 22.) + 0.35 * exp(-r * r * 6.);
  float ray = pow(abs(cos(a * uN * 0.5)), 90.) * pow(1. - r, 1.6) * 0.9;
  float f = (core + ray) * smoothstep(1., 0.6, r);
  vec3 c = mix(uCol, vec3(1.), clamp(core * 0.4, 0., 0.4));
  gl_FragColor = vec4(c * f * uOp, 0.); }`;
const flashMat = col => { const c = new THREE.Color(col), u = { uCol: { value: c }, uOp: { value: 1 }, uRot: { value: Math.random() * 6.28 }, uN: { value: 4 + Math.floor(Math.random() * 3) } };
  const m = new THREE.ShaderMaterial({ uniforms: u, vertexShader: FLASH_VS, fragmentShader: FLASH_FS, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false });
  m.color = c; Object.defineProperty(m, 'opacity', { get: () => u.uOp.value, set: v => { u.uOp.value = v; } }); return m; };
function flash(pos, size, dur, col = 0xffa040) { if (ANC) size *= 0.4;   /* 森林的落點：放大之後閃光會變成一大顆白球，縮小 */
  const sp = new THREE.Mesh(flashGeo, flashMat(col)); sp.frustumCulled = false; sp.renderOrder = 35; sp.position.copy(pos); space.add(sp); flashes.push({ sp, age: 0, dur, size }); }""")
rep("""f.sp.scale.setScalar(f.size * 1.3 * (0.3 + 0.7 * Math.sqrt(u))); f.sp.material.opacity = Math.pow(1 - u, 1.2);""","""f.sp.scale.setScalar(f.size * 0.75 * (0.5 + 0.5 * Math.sqrt(u))); f.sp.material.opacity = Math.pow(1 - u, 1.5);""")
# boom flash + lit
rep("""  shake(Math.min(1, 0.35 * big)); flash(pos, 0.6 * S, 0.08, 0xffffff);   // 先一道很短的白光（太大太久會整片洗白）""","""  shake(Math.min(1, 0.35 * big)); flash(pos, Math.min(0.35 * S, 0.35 * fxS() * FX_K * 2.4), 0.05, el === 4 ? 0xffd8a8 : EL[el].glow);   // 先一道很短的星芒閃光（V0.1.27：0.05 秒、≤0.35·S，不再是白圓盤）""")
rep("""lit: [3.4, el === 4 ? { dark: true, a: 0.4, flash: true } : { el, a: 0.4, flash: true, dim: true }] });""","""lit: el === 4 && !MON.vr ? null : [3.4, { el, a: MON.vr ? 0.4 : 0.2 /* 鏡頭畫面（亮背景）減半 */, flash: true, fast: true, capK: 1.2 }] });""")
rep("""else { const bg = Math.max(0.7, D / f.D) * (f.big || 1); boom(f.pos, bg, f.el); if (f.big) flash(f.pos, D * 4, 0.3, EL[f.el].glow);""","""else { const bg = Math.max(0.7, D / f.D) * (f.big || 1); boom(f.pos, bg, f.el); if (f.big) flash(f.pos, D * 1.6, 0.12, EL[f.el].glow);""")
# fuseInstant lit
rep("""lit: [4.6, name === '巨岩爆' || name === '冰岩崩' || name === '磁暴岩' ? { dark: true, a: 0.4 } : { el: els[0], a: 0.5, dim: 0.26 }] });""","""lit: name === '巨岩爆' || name === '冰岩崩' || name === '磁暴岩' ? null : [4.6, { el: els[0], a: MON.vr ? 0.5 : 0.25, tint: 0.6, capK: 1.2 }] });   // V0.1.27：不再加外圈灰褐霧；鏡頭畫面減半""")
# vr lamp
rep("""  const lp = VR.lamp, want = Math.min(26, litE * 22); lp.intensity += (want - lp.intensity) * Math.min(1, dt * 14); if (litW > 0) lp.color.setRGB(litC.r / litW, litC.g / litW, litC.b / litW);""","""  const lp = VR.lamp, want = Math.min(9, litE * 12); lp.intensity += (want - lp.intensity) * Math.min(1, dt * (want > lp.intensity ? 14 : 12)); if (litW > 0) lp.color.setRGB(0.5 + 0.5 * litC.r / litW, 0.5 + 0.5 * litC.g / litW, 0.5 + 0.5 * litC.b / litW);   // V0.1.27：上限 9、顏色往白混 50%、約 0.25 秒退掉（雷系以前整片森林染紫）""")
io.open(p,'w',encoding='utf-8',newline='').write(s)
print('ok')
