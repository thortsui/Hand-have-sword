// 劇情模式（V0.1.32）的城鎮場景、城門、萬年玄冰、連印法陣、回溯時鐘（three.js r170）
// 匯出：
//   buildTown({ mobile, createAvatar }) → { root, background, fog, spots, fx(name), setTime(t), update(dt), npc, dispose }
//     spots[名稱] = { x, z, yaw, pitch }：每一段劇情鏡頭站的位置（第一人稱的眼睛在 x,z，身高另外算）
//     fx(name)：oven 點火、leaves 掃落葉、step 補石階、musicbox 音樂盒、frost 冰鎮酒瓶、log 劈開枯木、doorbox 門口放音樂盒
//     setTime('day'|'night'|'blue')：白天回憶／深夜火海／尾聲的深藍夜色
//   buildGate({ createAvatar, mobile }) → { root, guard, ice: { grow(), slice(), state }, runes: { add(level), clear() }, update(dt) }
//     放在森林裡玩家背後的城門（門面向 -z＝森林）；ice＝萬年玄冰（分左右兩半，火訣一劃就分開、化成白霧）
//   drawClock(ctx, W, H, t, spin)：黑白灰的巨型古老機械時鐘（spin＝指針逆轉的速度，0～1）
//   musicBoxTune(actx)：音樂盒的旋律（WebAudio）
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const V3 = THREE.Vector3, TAU = Math.PI * 2;
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const ease = u => { u = clamp(u, 0, 1); return u * u * (3 - 2 * u); };
let seed = 7; const rnd = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };

// ---------- 貼圖 ----------
function canvasTex(w, h, draw, rep) {
  const cv = document.createElement('canvas'); cv.width = w; cv.height = h; draw(cv.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  if (rep) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rep[0], rep[1]); }
  return t;
}
const cobbleTex = () => canvasTex(256, 256, (x, w, h) => {   // 石板路：不規則的石塊＋深色縫
  x.fillStyle = '#4a4540'; x.fillRect(0, 0, w, h);
  for (let r = 0; r < 8; r++) for (let c = 0; c < 6; c++) {
    const bw = w / 6, bh = h / 8, ox = (r % 2) * bw / 2, l = 60 + rnd() * 40 | 0;
    x.fillStyle = `rgb(${l + 22},${l + 16},${l + 8})`; x.beginPath(); x.roundRect(c * bw + ox + 2, r * bh + 2, bw - 4, bh - 4, 6); x.fill();
    if (c === 5) { x.beginPath(); x.roundRect(ox - bw + 2, r * bh + 2, bw - 4, bh - 4, 6); x.fill(); }
  }
}, [14, 14]);
const stoneTex = () => canvasTex(256, 256, (x, w, h) => {   // 石牆：一排排長方石磚
  x.fillStyle = '#5c5650'; x.fillRect(0, 0, w, h);
  for (let r = 0; r < 8; r++) for (let c = -1; c < 4; c++) {
    const bw = w / 4, bh = h / 8, ox = (r % 2) * bw / 2, l = 120 + rnd() * 50 | 0;
    x.fillStyle = `rgb(${l},${l - 8},${l - 18})`; x.fillRect(c * bw + ox + 2, r * bh + 2, bw - 4, bh - 4);
  }
}, [1, 1]);
const woodTex = () => canvasTex(128, 256, (x, w, h) => {   // 木板
  x.fillStyle = '#6a4528'; x.fillRect(0, 0, w, h);
  for (let i = 0; i < 4; i++) { x.fillStyle = i % 2 ? '#5c3a20' : '#71492a'; x.fillRect(i * w / 4 + 1, 0, w / 4 - 2, h); }
  x.strokeStyle = 'rgba(30,18,8,.35)'; for (let k = 0; k < 40; k++) { const px = rnd() * w; x.beginPath(); x.moveTo(px, 0); x.bezierCurveTo(px + 6, h / 3, px - 6, h * 2 / 3, px, h); x.stroke(); }
}, [1, 1]);
const glowTex = (inner = 'rgba(255,255,255,1)', outer = 'rgba(255,255,255,0)') => canvasTex(64, 64, (x, w) => {
  const g = x.createRadialGradient(w / 2, w / 2, 0, w / 2, w / 2, w / 2); g.addColorStop(0, inner); g.addColorStop(0.35, inner.replace(/[\d.]+\)$/, '0.45)')); g.addColorStop(1, outer); x.fillStyle = g; x.fillRect(0, 0, w, w);
});
const FONT = '"Noto Serif TC","Songti TC",serif';
// 符文法陣（冰藍細線：內外圈、符文格、六芒刻度）
function runeTex(col = '#bfe8ff', glyph = '') {
  return canvasTex(512, 512, (x, w) => {
    const c = w / 2; x.strokeStyle = col; x.fillStyle = col; x.shadowColor = col; x.shadowBlur = 12; x.lineWidth = 4;
    for (const r of [0.47, 0.41, 0.25]) { x.beginPath(); x.arc(c, c, r * w, 0, TAU); x.stroke(); }
    x.lineWidth = 2.5;
    for (let i = 0; i < 6; i++) { const a = i / 6 * TAU, b = a + TAU / 3; x.beginPath(); x.moveTo(c + Math.cos(a) * 0.41 * w, c + Math.sin(a) * 0.41 * w); x.lineTo(c + Math.cos(b) * 0.41 * w, c + Math.sin(b) * 0.41 * w); x.stroke(); }
    x.font = `bold ${0.045 * w}px ${FONT}`; x.textAlign = 'center'; x.textBaseline = 'middle';
    const R = '冰封凍結霜寒玄靈守護界壁萬年神印';
    for (let i = 0; i < 24; i++) { const a = i / 24 * TAU; x.save(); x.translate(c + Math.cos(a) * 0.44 * w, c + Math.sin(a) * 0.44 * w); x.rotate(a + Math.PI / 2); x.fillText(R[i % R.length], 0, 0); x.restore(); }
    if (glyph) { x.font = `bold ${0.2 * w}px ${FONT}`; x.fillText(glyph, c, c); }
  });
}

// ---------- 小積木 ----------
const M = (o) => new THREE.MeshStandardMaterial(Object.assign({ roughness: 0.85, metalness: 0 }, o));
function mesh(geo, mat, p, r, par) { const m = new THREE.Mesh(geo, mat); if (p) m.position.set(p[0], p[1], p[2]); if (r) m.rotation.set(r[0], r[1], r[2]); if (par) par.add(m); return m; }
function roofGeo(w, d, h) {   // 兩坡屋頂（沿 x 的屋脊）
  const s = new THREE.Shape(); s.moveTo(-d / 2 - 0.3, 0); s.lineTo(0, h); s.lineTo(d / 2 + 0.3, 0); s.lineTo(-d / 2 - 0.3, 0);
  const g = new THREE.ExtrudeGeometry(s, { depth: w + 0.5, bevelEnabled: false }); g.translate(0, 0, -(w + 0.5) / 2); g.rotateY(Math.PI / 2); return g;
}
// 石屋：front＝面向哪邊（+z 方向的牆有門窗）。win＝窗戶發光的材質（白天暗、夜裡亮）
function house(par, MAT, x, z, w, d, h, ry = 0, opt = {}) {
  const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = ry; par.add(g);
  mesh(new THREE.BoxGeometry(w, h, d), MAT.stone, [0, h / 2, 0], null, g);
  mesh(new THREE.BoxGeometry(w + 0.08, 0.25, d + 0.08), MAT.stoneD, [0, 0.12, 0], null, g);
  mesh(roofGeo(w, d, 1.4 + d * 0.15), opt.roof || MAT.roof, [0, h, 0], null, g);
  if (opt.door !== false) { mesh(new THREE.BoxGeometry(1.0, 2.0, 0.1), MAT.wood, [opt.doorX ?? -w / 4, 1.0, d / 2 + 0.04], null, g); }
  for (const wx of opt.wins || [w / 4]) { mesh(new THREE.BoxGeometry(0.9, 0.8, 0.06), MAT.win, [wx, 1.6, d / 2 + 0.04], null, g); mesh(new THREE.BoxGeometry(1.05, 0.08, 0.14), MAT.woodD, [wx, 1.18, d / 2 + 0.06], null, g); }
  if (h > 4) for (const wx of opt.wins2 || [-w / 4, w / 4]) mesh(new THREE.BoxGeometry(0.8, 0.8, 0.06), MAT.win, [wx, h - 1.2, d / 2 + 0.04], null, g);
  return g;
}
function tree(par, MAT, x, z, s = 1) {
  mesh(new THREE.CylinderGeometry(0.12 * s, 0.18 * s, 1.6 * s, 7), MAT.bark, [x, 0.8 * s, z], null, par);
  for (let k = 0; k < 3; k++) mesh(new THREE.ConeGeometry((1.3 - k * 0.3) * s, 1.5 * s, 8), MAT.leaf, [x, (1.6 + k * 0.75) * s, z], [0, rnd() * TAU, 0], par);
}
function sprite(tex, col, size, add = true) {
  const m = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, color: col, transparent: true, depthWrite: false, blending: add ? THREE.AdditiveBlending : THREE.NormalBlending }));
  m.scale.setScalar(size); return m;
}


// ---------- V0.3.2 寫實人物（assets/models/chars/NN-*.glb，fx3d/chars.js 的 loadChar）----------
// 舊的人形照樣建立、照樣被劇情移動／轉向／放倒；寫實模型載好後「跟著舊人形走」：每格複製位置與旋轉、舊人形的網格藏起來
//   （userData.keep 的子物件不藏，例如她手上的音樂盒）。有在移動＝播 walk，停下＝idle；也可以外部呼叫 act(key, 動作)
function charSwapper(loadChar, mobile) {
  const list = []; let dead = false; const tmp = new V3();
  function add(key, a, id) {
    if (!loadChar || !a) return;
    loadChar(id, { mobile }).then(c => {
      if (dead) { c.dispose(); return; }
      (a.obj.parent || a.obj).add(c.obj);
      const hide = o => { if (o.userData.keep) return; if (o.isMesh || o.isSprite) o.visible = false; for (const k of o.children) hide(k); };
      hide(a.obj);
      list.push({ key, a, c, last: a.obj.position.clone(), mv: 0, force: null });
    }).catch(e => console.warn('char', id, e));
  }
  function update(dt) {
    for (const e of list) {
      const { a, c } = e;
      c.obj.position.copy(a.obj.position); c.obj.quaternion.copy(a.obj.quaternion); c.obj.visible = a.obj.visible;
      const sp = dt > 0 ? tmp.subVectors(a.obj.position, e.last).setY(0).length() / dt : 0; e.last.copy(a.obj.position);
      e.mv += ((sp > 0.25 ? 1 : 0) - e.mv) * Math.min(1, dt * 6);
      const want = e.force || (e.mv > 0.5 ? 'walk' : 'idle');
      if (c.current !== want) c.play(want, { fade: 0.3, loop: want !== 'wave' });
      if (want === 'walk' && c.actions.walk) c.actions.walk.timeScale = Math.max(0.5, Math.min(1.6, sp / 1.3));
      c.update(dt);
    }
  }
  function act(key, name, sec) { for (const e of list) if (e.key === key) { e.force = name; if (sec) setTimeout(() => { if (e.force === name) e.force = null; }, sec * 1000); } }
  function dispose() { dead = true; for (const e of list) e.c.dispose(); list.length = 0; }
  return { add, update, act, dispose, list };
}
const CHAR_OF = { baker: '04-baker', flower: '05-flower-girl', crafter: '06-crafter', fiancee: '03-fiancee', victim: '03-fiancee' };

// ================= 城鎮 =================
export function buildTown({ mobile = false, createAvatar, glbUrl = null, loadChar = null } = {}) {
  let disposed = false; const winMats = [], lampMats = [];
  seed = 11;
  const root = new THREE.Group(); root.name = 'town';
  const tw = [], anims = [];   // anims：{ t, dur, f(u, dt) }
  const play = (dur, f) => anims.push({ t: 0, dur, f });
  const MAT = {
    stone: M({ color: 0xcfc4b4, map: stoneTex() }), stoneD: M({ color: 0x7a7066 }), roof: M({ color: 0x8a3e2a }), roof2: M({ color: 0x4a4e5a }),
    wood: M({ color: 0xffffff, map: woodTex() }), woodD: M({ color: 0x3c2616 }), bark: M({ color: 0x4a3322 }), leaf: M({ color: 0x4f6a34, flatShading: true }),
    win: M({ color: 0x2a2a30, emissive: 0xffb45a, emissiveIntensity: 0.05 }), brick: M({ color: 0x9a5236 }), brass: M({ color: 0xc9a24a, metalness: 0.7, roughness: 0.35 }),
    water: M({ color: 0x5aa0c8, emissive: 0x1a4a6a, roughness: 0.2, metalness: 0.2 }), cloth: M({ color: 0xe8dcc0 }), red: M({ color: 0x8a1a12, roughness: 0.3 }),
  };
  // 地面
  const ground = mesh(new THREE.PlaneGeometry(420, 150), M({ color: 0xffffff, map: cobbleTex(), roughness: 0.95 }), [100, 0, -45], [-Math.PI / 2, 0, 0], root);
  ground.receiveShadow = true;
  // 光
  const hemi = new THREE.HemisphereLight(0xfff1d8, 0x5a4a3a, 2.2), sun = new THREE.DirectionalLight(0xffdca8, 2.0);
  sun.position.set(30, 40, 20); root.add(hemi, sun, sun.target); sun.target.position.set(90, 0, -10);
  const glow = glowTex(), gW = glowTex('rgba(255,255,255,1)');
  const npc = {};
  const mkNpc = (key, o, x, z, yaw) => { if (!createAvatar) return null; const a = createAvatar(Object.assign({ mobile, noTag: true }, o)); a.setPose({ pos: [x, 0, z], yaw, pitch: 0, busy: 0, blockHp: 1 }); a.update(0.016); root.add(a.obj); npc[key] = a; return a; };

  // V0.3.0（使用者：整個城鎮只有一條街，最開頭麵包店、最尾端城門，每間都是獨立商店）：街道沿 +x，北側店面在 z=-4.5 面向 +z、南側在 z=+5.4 面向 -z
  //   佈局規格見 assets/models/street/LAYOUT.md；寫實模型 street.glb 載好後把 proc（程式做的替代房子）藏起來
  const proc = new THREE.Group(); proc.name = 'procStreet'; root.add(proc);
  const spots = {};
  // --- A 麵包店（x≈0）---
  spots.bakery = { x: 0, z: 0, yaw: 0, pitch: -0.12 };
  house(proc, MAT, 0, -6.5, 7, 4, 4.5, 0, { wins: [2], doorX: -2 });
  mesh(new THREE.BoxGeometry(7.2, 0.15, 1.6), M({ color: 0xa83a2a }), [0, 2.9, -3.9], [0.35, 0, 0], proc);   // 店門口的遮陽棚
  const oven = new THREE.Group(); oven.position.set(0.9, 0, -3.3); root.add(oven);
  mesh(new THREE.BoxGeometry(1.4, 0.8, 1.2), MAT.brick, [0, 0.4, 0], null, oven);
  mesh(new THREE.SphereGeometry(0.65, 14, 8, 0, TAU, 0, Math.PI / 2), MAT.brick, [0, 0.8, 0], null, oven);
  mesh(new THREE.CircleGeometry(0.28, 14, 0, Math.PI), M({ color: 0x080606 }), [0, 0.82, 0.64], null, oven);
  const ovenFire = new THREE.Group(); ovenFire.visible = false; oven.add(ovenFire);
  const ovenL = new THREE.PointLight(0xff8a3a, 0, 6, 1.6); ovenL.position.set(0, 0.95, 0.9); oven.add(ovenL);
  for (let i = 0; i < 6; i++) { const s = sprite(glow, 0xff8a30, 0.3); s.position.set((i - 2.5) * 0.07, 0.9, 0.6); s.userData.k = i; ovenFire.add(s); }
  for (let i = 0; i < 5; i++) mesh(new THREE.SphereGeometry(0.12, 8, 6), M({ color: 0xc9893a }), [-1.6 + i * 0.3, 1.02, -3.6], null, root);   // 窗台上的麵包
  mesh(new THREE.BoxGeometry(1.8, 1.0, 0.6), MAT.wood, [-1.3, 0.5, -3.6], null, root);
  mkNpc('baker', { cls: 'villager', color: 0xd8c8a8, hat: false }, -0.4, -3.4, Math.PI);

  // --- B 中央噴水池廣場（x≈40）---
  spots.plaza = { x: 40, z: 0.5, yaw: 0, pitch: -0.22 };   // 花店門口（石階和落葉都在路上）
  house(proc, MAT, 40, -7.5, 8, 6, 5.5, 0, { wins: [-2.5, 2.5], doorX: 0 });
  const stairsP = new THREE.Group(); stairsP.name = 'stairsP'; proc.add(stairsP);
  for (let k = 0; k < 3; k++) mesh(new THREE.BoxGeometry(3.2, 0.12 * (k + 1), 0.55), MAT.stone, [41.5, 0.06 * (k + 1), -2.4 - k * 0.55], null, stairsP);
  const jets = [];
  // 花攤
  mesh(new THREE.BoxGeometry(1.6, 0.9, 0.8), MAT.wood, [37.3, 0.45, -3.2], null, root);
  const FC = [0xe85a7a, 0xf0c040, 0xf6f0f0, 0xb05ad0, 0xff8a4a];
  for (let i = 0; i < 14; i++) mesh(new THREE.SphereGeometry(0.07, 6, 5), M({ color: FC[i % 5], emissive: FC[i % 5], emissiveIntensity: 0.15 }), [36.7 + (i % 7) * 0.2, 0.98, -3.0 - (i > 6 ? 0.3 : 0)], null, root);
  mkNpc('flower', { cls: 'villager', color: 0xd86a8a, hat: false, longHair: true, hair: 0x5a3018 }, 38.3, -3.0, Math.PI);
  // 被風吹亂的花瓣和落葉（之後被風捲成一堆）
  const leafMat = [0xe85a7a, 0xc98a3a, 0x8a6a2a, 0xf0c040].map(c => new THREE.MeshStandardMaterial({ color: c, side: THREE.DoubleSide, roughness: 0.9 }));
  const leaves = []; for (let i = 0; i < (mobile ? 40 : 70); i++) { const m = mesh(new THREE.PlaneGeometry(0.12, 0.08), leafMat[i % 4], [37.5 + rnd() * 6, 0.02, 0.6 - rnd() * 2.6], [-Math.PI / 2, 0, rnd() * TAU], root); m.userData.p0 = m.position.clone(); leaves.push(m); }
  // 塌掉一角的石階（花壇邊緣）
  const stepBroken = mesh(new THREE.BoxGeometry(0.9, 0.25, 0.7), MAT.stone, [43.4, 0.06, -2.85], [0.2, 0.3, -0.35], root);
  const stepFix = { p: new V3(43.55, 0.12, -3.0) };

  // --- C 工藝品店（x≈80，室內）---
  spots.shop = { x: 80, z: -0.6, yaw: 0, pitch: -0.24 };   // 工藝品店：正面整個打開，櫃台在門口
  { const g = proc;
    mesh(new THREE.BoxGeometry(8, 4.5, 0.3), MAT.stone, [80, 2.25, -9.5], null, g); mesh(new THREE.BoxGeometry(0.3, 4.5, 5), MAT.stone, [76, 2.25, -7], null, g); mesh(new THREE.BoxGeometry(0.3, 4.5, 5), MAT.stone, [84, 2.25, -7], null, g);
    mesh(new THREE.BoxGeometry(8.4, 0.3, 5.4), MAT.woodD, [80, 4.5, -7], null, g); mesh(roofGeo(8, 5.4, 2), MAT.roof2, [80, 4.6, -7], null, g);
    mesh(new THREE.PlaneGeometry(7.7, 5), MAT.wood, [80, 0.01, -7], [-Math.PI / 2, 0, 0], g);
    for (let r = 0; r < 3; r++) { mesh(new THREE.BoxGeometry(6, 0.06, 0.4), MAT.woodD, [80, 1.4 + r * 0.7, -9.1], null, g); for (let k = 0; k < 8; k++) mesh(new THREE.BoxGeometry(0.2 + rnd() * 0.2, 0.25 + rnd() * 0.2, 0.2), k % 3 ? MAT.brass : MAT.wood, [77.4 + k * 0.72, 1.58 + r * 0.7, -9.1], null, g); }
    mesh(new THREE.BoxGeometry(3.4, 1.0, 0.9), MAT.wood, [80, 0.5, -4.45], null, g);
  }
  const shopL = new THREE.PointLight(0xffc888, 3, 9, 1.5); shopL.position.set(80, 3.3, -5.5); root.add(shopL);
  const mbox = new THREE.Group(); mbox.position.set(80, 1.0, -4.2); root.add(mbox);
  mesh(new THREE.BoxGeometry(0.22, 0.11, 0.15), MAT.brass, [0, 0.055, 0], null, mbox);
  const lid = new THREE.Group(); lid.position.set(0, 0.11, -0.075); mbox.add(lid); mesh(new THREE.BoxGeometry(0.22, 0.02, 0.15), MAT.brass, [0, 0.01, 0.075], null, lid);
  const mGlow = sprite(glow, 0xbfe0ff, 0.01); mGlow.position.set(0, 0.16, 0); mbox.add(mGlow);
  mkNpc('crafter', { cls: 'villager', color: 0x7a6a50, hat: false, hair: 0xb8b2aa, beard: 1 }, 80.7, -5.6, Math.PI);

  // --- D 回家的林蔭小巷（x≈120）---
  spots.lane = { x: 113.5, z: 0.4, yaw: -Math.PI / 2, pitch: -0.18 };   // 林蔭段：看向街尾，枯樹幹橫倒在路中間
  for (let k = 0; k < 7; k++) { tree(proc, MAT, 108 + k * 4, -4.8, 1 + rnd() * 0.4); tree(proc, MAT, 110 + k * 4, 5.8, 1 + rnd() * 0.4); }
  const log = new THREE.Group(); log.position.set(120, 0.3, 0.4); root.add(log);   // 沿 z 橫躺擋住路面：L＝z 小的那半
  const logL = mesh(new THREE.CylinderGeometry(0.28, 0.32, 1.8, 10), MAT.bark, [0, 0, -0.9], [Math.PI / 2, 0, 0], log), logR = mesh(new THREE.CylinderGeometry(0.3, 0.26, 1.8, 10), MAT.bark, [0, 0, 0.9], [Math.PI / 2, 0, 0], log);
  const crate = mesh(new THREE.BoxGeometry(0.6, 0.6, 0.6), MAT.wood, [116.5, 0.3, -2.6], null, root);
  const bottle = new THREE.Group(); bottle.position.set(116.5, 0.6, -2.6); root.add(bottle);
  const bMat = new THREE.MeshStandardMaterial({ color: 0x5a1a2a, roughness: 0.15, metalness: 0.1, emissive: 0x000000 });
  mesh(new THREE.CylinderGeometry(0.07, 0.08, 0.26, 10), bMat, [0, 0.13, 0], null, bottle); mesh(new THREE.CylinderGeometry(0.025, 0.05, 0.12, 8), bMat, [0, 0.32, 0], null, bottle);
  const slashL = sprite(gW, 0x7fd8ff, 0.01); slashL.position.set(120, 0.6, 0.4); root.add(slashL);

  // --- E 未婚妻的木屋（x≈160，屋外看窗戶；尾聲也用這裡）---
  spots.window = { x: 160.2, z: -1.0, yaw: 0, pitch: -0.05 };
  spots.corner = { x: 154.5, z: 3.5, yaw: -0.5, pitch: -0.05 };   // 尾聲：遠處街角
  { const g = new THREE.Group(); g.position.set(160, 0, -6); proc.add(g);   // 正面牆中間留一扇窗洞（看得到屋裡）
    const W = 7, H = 3.6, wx = 0.8, wy = 1.5, ww = 1.4, wh = 1.1, st = MAT.stone;
    mesh(new THREE.BoxGeometry(W, wy - wh / 2, 0.3), st, [0, (wy - wh / 2) / 2, 0], null, g);
    mesh(new THREE.BoxGeometry(W, H - wy - wh / 2, 0.3), st, [0, (H + wy + wh / 2) / 2, 0], null, g);
    mesh(new THREE.BoxGeometry(W / 2 + wx - ww / 2, wh, 0.3), st, [(-W / 2 + wx - ww / 2) / 2, wy, 0], null, g);
    mesh(new THREE.BoxGeometry(W / 2 - wx - ww / 2, wh, 0.3), st, [(W / 2 + wx + ww / 2) / 2, wy, 0], null, g);
    mesh(new THREE.BoxGeometry(ww + 0.2, 0.1, 0.4), MAT.woodD, [wx, wy - wh / 2, 0.05], null, g); mesh(new THREE.BoxGeometry(0.06, wh, 0.32), MAT.woodD, [wx, wy, 0], null, g);
    mesh(new THREE.BoxGeometry(1.0, 2.0, 0.1), MAT.wood, [-1.6, 1.0, 0.18], null, g);
    mesh(roofGeo(W, 4.6, 2.0), MAT.roof, [0, H, -2.1], null, g);
    mesh(new THREE.BoxGeometry(W, H, 0.3), st, [0, H / 2, -4.3], null, g); mesh(new THREE.BoxGeometry(0.3, H, 4.3), st, [-W / 2, H / 2, -2.15], null, g); mesh(new THREE.BoxGeometry(0.3, H, 4.3), st, [W / 2, H / 2, -2.15], null, g);
    mesh(new THREE.BoxGeometry(W, 0.1, 4.3), MAT.woodD, [0, H - 0.05, -2.15], null, g);
    mesh(new THREE.BoxGeometry(1.4, 0.75, 0.9), MAT.wood, [1.4, 0.38, -1.6], null, g); mesh(new THREE.BoxGeometry(1.5, 0.03, 1.0), MAT.cloth, [1.4, 0.77, -1.6], null, g);
    for (let i = 0; i < 6; i++) mesh(new THREE.SphereGeometry(0.06, 6, 5), M({ color: FC[i % 5] }), [1.2 + (i % 3) * 0.1, 0.95, -1.6 + (i > 2 ? 0.1 : 0)], null, g);
    const candle = sprite(glow, 0xffb860, 0.35); candle.position.set(1.8, 0.95, -1.5); g.add(candle);
    const inL = new THREE.PointLight(0xffb060, 14, 9, 1.4); inL.position.set(1.2, 2.2, -1.5); g.add(inL); tw.push({ inL, candle });
    tree(proc, MAT, 156, -4.9, 1.2); tree(proc, MAT, 165, -4.9, 1.1);
  }
  const fiancee = mkNpc('fiancee', { cls: 'villager', color: 0xc85a6a, hat: false, longHair: true, hair: 0x2a1a12 }, 160.6, -7.0, Math.PI);
  const doorBox = new THREE.Group(); doorBox.visible = false; doorBox.position.set(158.4, 0, -5.5); root.add(doorBox);
  mesh(new THREE.BoxGeometry(0.22, 0.11, 0.15), MAT.brass, [0, 0.055, 0], null, doorBox);
  const handBox = new THREE.Group(); handBox.visible = false; handBox.position.set(0.12, 1.15, -0.32); if (fiancee) fiancee.obj.add(handBox);   // 尾聲：她手上發光的音樂盒
  mesh(new THREE.BoxGeometry(0.2, 0.1, 0.14), MAT.brass, [0, 0, 0], null, handBox); { const s = sprite(glow, 0xffd9a0, 0.45); handBox.add(s); }
  // 路燈（尾聲亮暖黃色）
  const lamps = []; for (const lx of [152, 163, 171]) { mesh(new THREE.CylinderGeometry(0.05, 0.07, 3, 6), MAT.woodD, [lx, 1.5, -3.9], null, proc); const s = sprite(glow, 0xffc070, 0.9); s.position.set(lx, 3.1, -3.9); root.add(s); const L = new THREE.PointLight(0xffb060, 0, 9, 1.6); L.position.set(lx, 3.0, -3.6); root.add(L); lamps.push({ s, L }); }

  // --- F 深夜慘劇（x≈200，屋內）---
  spots.tragedy = { x: 200, z: -59.4, yaw: 0, pitch: -0.42 };
  { const g = new THREE.Group(); g.position.set(200, 0, -60); root.add(g);   // 室內場景放在街道後面（z-60），街上看不到
    mesh(new THREE.BoxGeometry(7, 3.4, 0.3), MAT.stone, [0, 1.7, -4.6], null, g); mesh(new THREE.BoxGeometry(0.3, 3.4, 5), MAT.stone, [-3.5, 1.7, -2.1], null, g); mesh(new THREE.BoxGeometry(0.3, 3.4, 5), MAT.stone, [3.5, 1.7, -2.1], null, g);
    mesh(new THREE.BoxGeometry(7, 0.1, 5), MAT.woodD, [0, 3.4, -2.1], null, g); mesh(new THREE.PlaneGeometry(7, 5), MAT.wood, [0, 0.01, -2.1], [-Math.PI / 2, 0, 0], g);
    mesh(new THREE.BoxGeometry(1.4, 1.1, 0.06), M({ color: 0x200804, emissive: 0xff5a1a, emissiveIntensity: 1.2 }), [1.6, 1.8, -4.44], null, g);   // 窗外的火光
    const tb = mesh(new THREE.BoxGeometry(1.5, 0.08, 1.0), MAT.wood, [1.2, 0.5, -2.8], [1.2, 0.3, 0.2], g); mesh(new THREE.BoxGeometry(0.08, 0.7, 0.08), MAT.woodD, [0.6, 0.6, -2.4], [0.2, 0, 1.3], g);
    tb.material = MAT.wood; mesh(new THREE.BoxGeometry(1.5, 0.02, 1.1), MAT.cloth, [1.0, 0.03, -2.1], [0, 0.4, 0], g);
    for (let i = 0; i < 9; i++) mesh(new THREE.SphereGeometry(0.06, 6, 5), M({ color: FC[i % 5] }), [-0.5 + rnd() * 2.4, 0.05, -1.4 - rnd() * 2], null, g);
    mesh(new THREE.CircleGeometry(0.75, 20), M({ color: 0x3a0606, roughness: 0.25 }), [-0.4, 0.015, -2.6], [-Math.PI / 2, 0, 0], g);
    const L1 = new THREE.PointLight(0xff5a20, 18, 12, 1.3); L1.position.set(1.6, 2, -3.8); g.add(L1); tw.push({ fire: L1 });
    const L2 = new THREE.PointLight(0xff8a50, 12, 9, 1.4); L2.position.set(-1.5, 2.6, -0.5); g.add(L2);
  }
  if (createAvatar) { const a = mkNpc('victim', { cls: 'villager', color: 0xc85a6a, hat: false, longHair: true, hair: 0x2a1a12 }, 199.6, -62.6, 0.4); if (a) { a.obj.rotation.order = 'YXZ'; a.obj.rotation.x = -Math.PI / 2 + 0.04; a.obj.position.y = 0.16; } }
  const bloodBox = new THREE.Group(); bloodBox.position.set(199.2, 0.06, -61.9); root.add(bloodBox); mesh(new THREE.BoxGeometry(0.22, 0.11, 0.15), MAT.brass, [0, 0, 0], [0, 0.6, 0.3], bloodBox);
  // 火星、餘燼（深夜場景）
  const embers = []; { const g = new THREE.Group(); g.position.set(200, 0, -62); root.add(g); for (let i = 0; i < (mobile ? 30 : 60); i++) { const s = sprite(glow, 0xff7a2a, 0.06 + rnd() * 0.06); s.position.set((rnd() - 0.5) * 6, rnd() * 3, (rnd() - 0.5) * 4); s.userData.v = 0.3 + rnd() * 0.6; g.add(s); embers.push(s); } }

  // --- G 晨光鏡前（x≈240）---
  spots.mirror = { x: 240, z: -60, yaw: 0, pitch: -0.04 };
  { const g = new THREE.Group(); g.position.set(240, 0, -60); root.add(g);
    mesh(new THREE.BoxGeometry(5, 3.4, 0.3), MAT.stone, [0, 1.7, -1.6], null, g);
    // 鏡子：牆上開一個框，框後面是「鏡中的房間」（暗一點），鏡中人站在裡面面向你
    mesh(new THREE.BoxGeometry(1.2, 1.5, 0.05), M({ color: 0x0c0d10, metalness: 0.6, roughness: 0.1 }), [0, 1.5, -1.47], null, g).visible = false;
    for (const [w, h, x, y] of [[1.4, 0.1, 0, 2.3], [1.4, 0.1, 0, 0.7], [0.1, 1.6, -0.65, 1.5], [0.1, 1.6, 0.65, 1.5]]) mesh(new THREE.BoxGeometry(w, h, 0.16), MAT.brass, [x, y, -1.42], null, g);
    mesh(new THREE.BoxGeometry(1.1, 0.12, 0.5), MAT.stoneD, [0, 0.9, -1.2], null, g);   // 洗臉台
    mesh(new THREE.BoxGeometry(5, 3.4, 0.2), M({ color: 0x6a6258 }), [0, 1.7, -4.2], null, g);
    const L = new THREE.PointLight(0xfff0d0, 2.5, 6, 1.5); L.position.set(0, 2.2, -2.6); g.add(L);
    // 鏡框外面的牆要擋住鏡中房間：牆中間的洞用四塊補起來
    g.children[0].visible = false;
    mesh(new THREE.BoxGeometry(5, 0.75, 0.3), MAT.stone, [0, 0.37, -1.6], null, g); mesh(new THREE.BoxGeometry(5, 1.05, 0.3), MAT.stone, [0, 2.87, -1.6], null, g);
    mesh(new THREE.BoxGeometry(1.9, 1.6, 0.3), MAT.stone, [-1.55, 1.55, -1.6], null, g); mesh(new THREE.BoxGeometry(1.9, 1.6, 0.3), MAT.stone, [1.55, 1.55, -1.6], null, g);
  }
  const mirrorMe = createAvatar ? (() => { const a = createAvatar({ mobile, noTag: true, cls: 'mage', robe: 0x1b2a55, color: 0x2a4a9a, hood: false }); a.setPose({ pos: [240, 0, -63.0], yaw: Math.PI, pitch: 0.05, busy: 0, blockHp: 1 }); a.update(0.016); root.add(a.obj); return a; })() : null;


  // ---------- 整條街的其他商店（程式替代版；寫實模型載好就藏起來）＋城門＋慶典彩旗 ----------
  // [id, 中心 x, 北(-1)/南(+1), 寬, 高, 牆色]；探頭點：門口上方的二樓窗（keeper）
  const SHOPS = [['bakery', 0, -1, 7, 4.5], ['tailor', 12, -1, 6, 6, 0xe8d8b0], ['books', 22, -1, 6, 7, 0xc8c0b8], ['flower', 40, -1, 8, 5.5], ['blacksmith', 54, -1, 7, 5, 0x9a8a7a], ['herbs', 64, -1, 6, 6, 0xd8e0c0],
    ['crafter', 80, -1, 8, 4.5], ['tavern', 98, -1, 9, 7, 0xd8b890], ['clock', 140, -1, 6, 6.5, 0xc8d0d8], ['house_n1', 150, -1, 5, 5, 0xe8d0c8], ['house_n2', 170, -1, 5, 5.5, 0xd8d0b8], ['house_n3', 180, -1, 6, 6, 0xe0d8c8],
    ['fruit', -6, 1, 6, 5, 0xf0e0b0], ['cheese', 6, 1, 6, 6, 0xf0d8a0], ['candle', 18, 1, 6, 5.5, 0xe8d8e8], ['toys', 30, 1, 7, 6, 0xc8d8e8], ['cafe', 46, 1, 8, 6.5, 0xf0e8d8], ['fabric', 58, 1, 6, 5, 0xe8c8b8],
    ['potion', 70, 1, 6, 6, 0xb8c8d8], ['inn', 86, 1, 9, 8, 0xe8dcc0], ['armor', 100, 1, 7, 5.5, 0xa8a8a0], ['hat', 142, 1, 6, 5, 0xe8d0d8], ['bakery2', 154, 1, 6, 6, 0xf0e0d0], ['music', 166, 1, 6, 5.5, 0xd8c8b0], ['house_s1', 178, 1, 6, 6, 0xe0d8d0]];
  const SPECIAL = new Set(['bakery', 'flower', 'crafter']);
  const keepers = [];
  for (const [id, x, side, w, h, col] of SHOPS) {
    const fz = side < 0 ? -4.5 : 5.4, d = 5.5, cz = fz + side * d / 2;
    if (!SPECIAL.has(id)) { const g = house(proc, col ? Object.assign({}, MAT, { stone: M({ color: col, map: MAT.stone.map }) }) : MAT, x, cz, w, d, h, side < 0 ? 0 : Math.PI, { wins: [w / 4], doorX: -w / 4, roof: (x | 0) % 3 ? MAT.roof : MAT.roof2 }); g.name = 'shop_' + id; }
    const kx = id === 'crafter' ? 80.7 : x + (id === 'bakery' ? -2 : w / 4), ky = id === 'crafter' ? 1.45 : id === 'bakery' ? 1.45 : Math.min(h - 1.3, 3.2);
    keepers.push({ id, p: new V3(kx, ky, fz - side * 0.15), yaw: side < 0 ? Math.PI : 0, side });
  }
  // 城門（街尾 x=190，城牆沿 z 橫擋）
  { const g = new THREE.Group(); g.position.set(190, 0, 0); proc.add(g);
    mesh(new THREE.BoxGeometry(3, 9, 12), MAT.stone, [0, 4.5, -8.5], null, g); mesh(new THREE.BoxGeometry(3, 9, 12), MAT.stone, [0, 4.5, 8.5 + 0.5], null, g);
    mesh(new THREE.BoxGeometry(3, 3, 5.2), MAT.stone, [0, 7.5, 0.25], null, g);
    for (const sz of [-1, 1]) mesh(new THREE.BoxGeometry(1.2, 6, 2.5), MAT.wood, [0.3, 3, 0.25 + sz * 1.25], null, g);
    for (const sz of [-3.6, 4.1]) mesh(new THREE.CylinderGeometry(2.2, 2.4, 12, 10), MAT.stone, [0, 6, sz], null, g);
  }
  // 慶典彩旗：每 8 m 一條橫過街道的三角旗串（一個 InstancedMesh）
  const bunting = new THREE.Group(); bunting.name = 'bunting'; root.add(bunting);
  { const FL = [0xe84a4a, 0xf0c030, 0x3a8ad8, 0x4ab86a, 0xf08ac0, 0xffffff, 0xa060d0], xs = []; for (let x = -10; x <= 182; x += 8) xs.push(x);
    const per = 16, tri = new THREE.BufferGeometry(); tri.setAttribute('position', new THREE.Float32BufferAttribute([-0.16, 0, 0, 0.16, 0, 0, 0, -0.38, 0], 3)); tri.computeVertexNormals();
    const im = new THREE.InstancedMesh(tri, new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 0.8 }), xs.length * per); im.name = 'flags';
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), c = new THREE.Color(); let n = 0;
    const ropeM = new THREE.LineBasicMaterial({ color: 0x3a2a1a });
    for (const [j, x] of xs.entries()) { const pts = [];
      for (let k = 0; k <= per; k++) { const u = k / per, z = -4.4 + u * 9.7, y = 5.2 - Math.sin(u * Math.PI) * 1.1 + (j % 2) * 0.3; pts.push(new V3(x + (j % 2 ? 0.5 : 0), y, z));
        if (k < per) { q.setFromAxisAngle(new V3(0, 1, 0), Math.PI / 2 + (rnd() - 0.5) * 0.3); m4.compose(new V3(x + (j % 2 ? 0.5 : 0), y - 0.03, z + 9.7 / per / 2), q, new V3(1, 1, 1)); im.setMatrixAt(n, m4); im.setColorAt(n, c.set(FL[(n + j) % FL.length])); n++; } }
      bunting.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), ropeM)); }
    im.count = n; im.instanceMatrix.needsUpdate = true; im.instanceColor.needsUpdate = true; bunting.add(im);
  }

  // ---------- 寫實模型（assets/models/street/street.glb）：載好就換掉程式做的房子 ----------
  let glbRoot = null;
  const glbReady = !glbUrl ? Promise.resolve(false) : (async () => {
    try {
      const { GLTFLoader } = await import('https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/loaders/GLTFLoader.js');
      const gl = await new GLTFLoader().loadAsync(glbUrl); if (disposed) return false;
      glbRoot = gl.scene; glbRoot.name = 'streetGLB';
      const byName = n => glbRoot.getObjectByName(n);
      glbRoot.traverse(o => { if (o.isMesh) { o.receiveShadow = true; const ms = Array.isArray(o.material) ? o.material : [o.material]; for (const m of ms) { if (m.name === 'win') winMats.push(m); if (m.name === 'lamp_glow') lampMats.push(m); } } });
      // 會動的東西：用模型的零件換掉程式做的（位置規格一樣）
      const swap = (name, procObj, keepKids) => { const o = byName(name); if (!o || !procObj) return null; if (keepKids) procObj.traverse(c => { if (c.isMesh && !keepKids.includes(c)) c.visible = false; }); else procObj.visible = false; return o; };
      swap('oven', oven, ovenFire.children.slice());
      const sb = byName('step_broken'); if (sb) { stepBroken.visible = false; stepBroken.userData.glb = sb; }
      const lL = byName('log_L'), lR = byName('log_R'); if (lL && lR) { logL.visible = logR.visible = false; logL.userData.glb = lL; logR.userData.glb = lR; for (const o of [lL, lR]) o.userData.p0 = o.position.clone(), o.userData.r0 = o.rotation.clone(); }
      if (byName('crate')) crate.visible = false;
      for (const k of keepers) { const e = byName('keeper_' + k.id); if (e) { e.updateWorldMatrix(true, false); e.getWorldPosition(k.p); } }
      proc.visible = false; ground.position.y = -0.03; root.add(glbRoot); setTime(time); return true;   // 程式的地面壓到模型路面下面（不然兩個疊在一起會閃）
    } catch (e) { console.warn('street.glb', e); return false; }
  })();

  // ---------- 時段 ----------
  let time = 'day';
  const bgDay = new THREE.Color(0xf4e6c8), bgNight = new THREE.Color(0x0a0505), bgBlue = new THREE.Color(0x0b1430);
  const fog = new THREE.Fog(0xf4e6c8, 18, 70), background = bgDay.clone();
  function setTime(t) {
    time = t;
    if (t === 'day') { hemi.color.set(0xfff1d8); hemi.groundColor.set(0x5a4a3a); hemi.intensity = 2.2; sun.color.set(0xffdca8); sun.intensity = 2.0; background.copy(bgDay); fog.color.copy(bgDay); fog.near = 18; fog.far = 70; MAT.win.emissiveIntensity = 0.05; }
    else if (t === 'night') { hemi.color.set(0x3a1a14); hemi.groundColor.set(0x0a0404); hemi.intensity = 0.8; sun.color.set(0xff4a1a); sun.intensity = 0.4; background.copy(bgNight); fog.color.set(0x1a0603); fog.near = 6; fog.far = 30; MAT.win.emissiveIntensity = 1.0; }
    else { hemi.color.set(0x2a3a6a); hemi.groundColor.set(0x05070f); hemi.intensity = 0.9; sun.color.set(0x5a7ad0); sun.intensity = 0.35; background.copy(bgBlue); fog.color.copy(bgBlue); fog.near = 10; fog.far = 45; MAT.win.emissiveIntensity = 1.4; }
    for (const l of lamps) l.L.intensity = t === 'blue' ? 14 : 0, l.s.visible = t === 'blue';
    for (const e of embers) e.visible = t === 'night';
    handBox.visible = t === 'blue'; doorBox.visible = doorBox.visible && t !== 'blue';
    for (const m of winMats) { m.emissive.set(0xffb45a); m.emissiveIntensity = MAT.win.emissiveIntensity * 2; }   // 寫實模型的窗戶、街燈跟著時段
    for (const m of lampMats) { m.emissive.set(0xffc070); m.emissiveIntensity = t === 'day' ? 0.15 : 2.5; }
  }
  setTime('day');

  // ---------- 劇情特效 ----------
  const SEQ_FX = {
    oven() { ovenFire.visible = true; play(1.2, u => { ovenL.intensity = 4 * ease(u); }); },
    leaves() { play(1.6, (u) => { const k = ease(u); for (const m of leaves) { const p0 = m.userData.p0; m.position.set(p0.x + (39.2 - p0.x) * k + Math.sin(u * 9 + p0.z) * 0.3 * (1 - k), 0.02 + Math.sin(u * Math.PI) * 0.8 * (0.5 + (p0.x % 1)), p0.z + (-1.9 - p0.z) * k); m.rotation.z += 0.2; } }); },
    step() { const sb = stepBroken.userData.glb || stepBroken, p0 = sb.position.clone(), r0 = sb.rotation.clone(); play(1.2, u => { const k = ease(u); sb.position.lerpVectors(p0, stepFix.p, k); sb.position.y += Math.sin(u * Math.PI) * 0.4; sb.rotation.set(r0.x * (1 - k), r0.y * (1 - k), r0.z * (1 - k)); }); },
    musicbox() { play(2.0, u => { lid.rotation.x = -1.4 * ease(u * 2); mGlow.scale.setScalar(0.6 * Math.sin(u * Math.PI) + 0.01); }); },
    frost() { play(1.0, u => { bMat.color.lerpColors(new THREE.Color(0x5a1a2a), new THREE.Color(0xcfe8f8), ease(u) * 0.7); bMat.emissive.setRGB(0.1 * u, 0.25 * u, 0.4 * u); }); },
    log() { play(0.9, u => { slashL.scale.set(3.2 * Math.sin(u * Math.PI), 0.12, 1); }); play(1.4, u => { const k = ease(u); logL.position.z = -0.9 - 0.6 * k; logR.position.z = 0.9 + 0.6 * k; logL.rotation.y = 0.5 * k; logR.rotation.y = -0.5 * k;
      for (const [o, sd] of [[logL.userData.glb, -1], [logR.userData.glb, 1]]) if (o) { o.position.copy(o.userData.p0); o.position.z += sd * 0.6 * k; o.rotation.copy(o.userData.r0); o.rotateOnWorldAxis(new V3(0, 1, 0), -sd * 0.5 * k); } }); },
    doorbox() { doorBox.visible = true; },
  };
  function fx(name) { const f = SEQ_FX[name]; if (f) f(); }
  let T = 0;
  function update(dt) {
    T += dt;
    for (let i = anims.length - 1; i >= 0; i--) { const a = anims[i]; a.t += dt; a.f(Math.min(1, a.t / a.dur), dt); if (a.t >= a.dur) anims.splice(i, 1); }
    if (ovenFire.visible) for (const s of ovenFire.children) { const k = s.userData.k; s.position.y = 0.88 + ((T * 0.8 + k * 0.17) % 0.3); s.scale.setScalar(0.2 + 0.12 * Math.sin(T * 13 + k)); }
    jets.forEach((s, i) => { const u = (T * 0.7 + i / jets.length) % 1, a = i / jets.length * TAU; s.position.set(Math.cos(a) * 1.6 * u, 2.4 + 1.2 * u - 3.2 * u * u, Math.sin(a) * 1.6 * u); s.material.opacity = 1 - u; });
    for (const e of tw) { if (e.fire) e.fire.intensity = 17 + Math.sin(T * 11) * 4 + Math.sin(T * 23) * 3; if (e.candle) e.candle.scale.setScalar(0.32 + 0.04 * Math.sin(T * 9)); }
    if (time === 'night') for (const e of embers) { e.position.y += e.userData.v * dt; e.position.x += Math.sin(T * 2 + e.userData.v * 9) * 0.2 * dt; if (e.position.y > 3.3) e.position.y = 0; }
    for (const a of Object.values(npc)) if (a) a.update(dt);
    if (mirrorMe) mirrorMe.update(dt);
    chars.update(dt);
  }
  function dispose() { disposed = true; chars.dispose(); root.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.isMesh && glbRoot && o.material && o.material.map) for (const m of [].concat(o.material)) for (const k of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap']) m[k] && m[k].dispose(); }); for (const a of Object.values(npc)) a && a.dispose && a.dispose(); mirrorMe && mirrorMe.dispose(); root.removeFromParent(); }
  // V0.1.37（使用者：第一幕的教學要把對應的屬性球丟過去）：每個任務要丟中的東西（城鎮座標，root 在原點）
  const targets = { oven: new V3(0.9, 0.95, -3.0), leaves: new V3(40.6, 0.3, -1.2), step: new V3(43.4, 0.25, -2.85), musicbox: new V3(80, 1.08, -4.2), frost: new V3(116.5, 0.8, -2.6) };
  // 寫實人物：舊人形都建好之後才換（她手上的音樂盒 handBox 不藏）
  handBox.userData.keep = true;
  const chars = charSwapper(loadChar, mobile);
  for (const [k, id] of Object.entries(CHAR_OF)) chars.add(k, npc[k], id);
  return { root, background, fog, spots, targets, fx, setTime, update, npc, mirrorMe, dispose, keepers, glbReady, bunting, MAT, chars };
}

// ================= 城門＋萬年玄冰＋連印法陣（放在森林裡，玩家背後）=================
export function buildGate({ createAvatar, mobile = false, z = 3, loadChar = null } = {}) {
  seed = 23;
  const root = new THREE.Group(); root.name = 'storyGate'; root.position.set(0, 0, z);
  const st = M({ color: 0xb8b0a4, map: stoneTex() }), dk = M({ color: 0x6a625a }), wd = M({ color: 0xffffff, map: woodTex() }), iron = M({ color: 0x2a2a2e, metalness: 0.6, roughness: 0.5 });
  for (const sx of [-1, 1]) { mesh(new THREE.BoxGeometry(2.4, 8, 2.6), st, [sx * 3.4, 4, 0.4], null, root); for (let k = -1; k <= 1; k++) mesh(new THREE.BoxGeometry(0.6, 0.6, 0.6), st, [sx * 3.4 + k * 0.85, 8.3, -0.6], null, root); }
  mesh(new THREE.BoxGeometry(4.6, 2.2, 2.4), st, [0, 6.6, 0.4], null, root);
  { const a = new THREE.Mesh(new THREE.TorusGeometry(2.25, 0.32, 6, 16, Math.PI), dk); a.position.set(0, 5.0, -0.85); root.add(a); }
  const doorL = new THREE.Group(), doorR = new THREE.Group(); doorL.position.set(-2.2, 0, -0.5); doorR.position.set(2.2, 0, -0.5); root.add(doorL, doorR);
  for (const [g, sd] of [[doorL, 1], [doorR, -1]]) { mesh(new THREE.BoxGeometry(2.2, 5.0, 0.25), wd, [sd * 1.1, 2.5, 0], null, g); for (const y of [0.8, 2.5, 4.2]) mesh(new THREE.BoxGeometry(2.2, 0.14, 0.32), iron, [sd * 1.1, y, 0], null, g); }
  const guard = createAvatar ? createAvatar({ mobile, noTag: true, cls: 'warrior', color: 0x8a2a20 }) : null;
  if (guard) { guard.setPose({ pos: [-1.3, 0, -0.9], yaw: 0.25, pitch: 0, busy: 0, blockHp: 1 }); guard.update(0.016); root.add(guard.obj); }
  // 長戟
  if (guard) { const h = new THREE.Group(); mesh(new THREE.CylinderGeometry(0.025, 0.025, 2.6, 6), M({ color: 0x4a3020 }), [0, 1.3, 0], null, h); mesh(new THREE.ConeGeometry(0.07, 0.4, 6), iron, [0, 2.75, 0], null, h); h.position.set(0.35, 0, -0.15); guard.obj.add(h); }

  // 萬年玄冰：左右兩半（各一堆冰晶＋冰錐），從地面長出來；火訣一劃就往兩邊裂開、化成白霧
  const iceMat = new THREE.MeshStandardMaterial({ color: 0xbfe6ff, emissive: 0x2a6aa0, emissiveIntensity: 0.55, roughness: 0.12, metalness: 0.15, transparent: true, opacity: 0.88, flatShading: true });
  const ice = new THREE.Group(); ice.position.set(0, 0, -1.3); ice.visible = false; root.add(ice);
  const halves = [new THREE.Group(), new THREE.Group()]; ice.add(...halves);
  halves.forEach((h, s) => {
    const sd = s ? 1 : -1;
    for (let i = 0; i < (mobile ? 16 : 26); i++) { const r = 0.9 + rnd() * 1.3, m = mesh(new THREE.IcosahedronGeometry(r, 0), iceMat, [sd * (0.2 + rnd() * 4.2), r * 0.7 + rnd() * 5.6, (rnd() - 0.5) * 1.4], [rnd() * 3, rnd() * 3, rnd() * 3], h); m.scale.set(1, 1.3, 0.7); }
    for (let i = 0; i < 7; i++) mesh(new THREE.ConeGeometry(0.35 + rnd() * 0.3, 2 + rnd() * 2.5, 5), iceMat, [sd * (0.3 + rnd() * 4), 6.6 + rnd() * 1.4, (rnd() - 0.5) * 0.8], [0, 0, (rnd() - 0.5) * 0.4], h);
  });
  const beam = sprite(glowTex(), 0xff4a1a, 0.01); beam.position.set(0, 3.6, -2.3); root.add(beam);
  const steam = []; for (let i = 0; i < (mobile ? 14 : 26); i++) { const s = sprite(glowTex(), 0xffffff, 1, false); s.visible = false; s.position.set((rnd() - 0.5) * 7, rnd() * 7, -1.6 + rnd()); s.userData.v = 0.4 + rnd() * 0.8; root.add(s); steam.push(s); }
  const ICE = { state: 'none', t: 0 };
  // 連印法陣：一層層擋在玩家和城門中間（面向玩家），越後面越大、越亮
  const runes = new THREE.Group(); root.add(runes);
  const RL = ['一', '二', '三', '四', '神'];
  function runeAdd(level) {
    const i = clamp(level, 0, 4), gold = i === 4, tex = runeTex(gold ? '#fff2c8' : '#bfe8ff', RL[i]);
    const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, color: gold ? 0xffe8b0 : 0x9fd8ff }));
    m.position.set(0, 2.4 + i * 0.25, -1.9 - i * 0.06); m.userData = { t: 0, s: 2.2 + i * 0.9, sp: (i % 2 ? -1 : 1) * (0.4 + i * 0.15) }; runes.add(m); return m;
  }
  function runeClear(fadeOut = true) { for (const m of runes.children) m.userData.out = fadeOut ? 0.001 : 1; }
  let T = 0;
  function update(dt) {
    T += dt;
    for (let i = runes.children.length - 1; i >= 0; i--) { const m = runes.children[i], d = m.userData; d.t += dt; m.rotation.z += d.sp * dt; const k = ease(d.t / 0.5); m.scale.setScalar(d.s * (0.3 + 0.7 * k));
      m.material.opacity = d.out ? Math.max(0, 1 - (d.out += dt) / 0.8) : 0.75 + 0.25 * Math.sin(T * 5 + i); if (d.out && d.out > 0.8) { runes.remove(m); m.geometry.dispose(); m.material.map.dispose(); m.material.dispose(); } }
    if (ICE.state === 'grow') { ICE.t += dt; const u = ease(ICE.t / 1.4); ice.scale.set(0.6 + 0.4 * u, Math.max(0.01, u), 1); if (ICE.t >= 1.4) ICE.state = 'on'; }
    if (ICE.state === 'slice') { ICE.t += dt; const t = ICE.t;
      beam.scale.set(t < 0.5 ? 10 * ease(t / 0.5) : 10 * Math.max(0, 1 - (t - 0.5) / 0.6), 0.35, 1); beam.position.x = (ease(t / 0.5) - 0.5) * 6;
      if (t > 0.5) { const u = ease((t - 0.5) / 2.2); halves[0].position.x = -3.5 * u; halves[1].position.x = 3.5 * u; iceMat.opacity = 0.88 * (1 - u); halves[0].position.y = halves[1].position.y = -1.5 * u;
        for (const s of steam) { s.visible = true; s.position.y += s.userData.v * dt; s.scale.setScalar(1.5 + (t - 0.5) * 2); s.material.opacity = 0.55 * Math.max(0, 1 - (t - 0.5) / 4); } }
      if (t > 0.9) { const u = ease((t - 0.9) / 2); doorL.rotation.y = 1.3 * u; doorR.rotation.y = -1.3 * u; }
      if (t > 4.5) { ice.visible = false; for (const s of steam) s.visible = false; ICE.state = 'gone'; } }
    if (guard) guard.update(dt);
    gchars.update(dt);
  }
  const iceApi = {
    get state() { return ICE.state; },
    grow() { ice.visible = true; ice.scale.set(0.6, 0.01, 1); halves[0].position.set(0, 0, 0); halves[1].position.set(0, 0, 0); iceMat.opacity = 0.88; doorL.rotation.y = doorR.rotation.y = 0; ICE.state = 'grow'; ICE.t = 0; },
    set() { ice.visible = true; ice.scale.set(1, 1, 1); halves[0].position.set(0, 0, 0); halves[1].position.set(0, 0, 0); iceMat.opacity = 0.88; doorL.rotation.y = doorR.rotation.y = 0; ICE.state = 'on'; },
    slice() { ICE.state = 'slice'; ICE.t = 0; },
    reset() { ice.visible = false; ICE.state = 'none'; doorL.rotation.y = doorR.rotation.y = 0; for (const s of steam) s.visible = false; },
  };
  function dispose() { gchars.dispose(); root.traverse(o => { if (o.geometry) o.geometry.dispose(); }); guard && guard.dispose(); root.removeFromParent(); }
  const gchars = charSwapper(loadChar, mobile); gchars.add('guard', guard, '13-guard');   // 寫實守衛（長槍背在背上：舊人形手上的長槍一起藏）
  return { root, guard, chars: gchars, doors: [doorL, doorR], ice: iceApi, runes: { add: runeAdd, clear: runeClear }, update, dispose };
}

// ================= 回溯時鐘（2D 畫布，黑白灰白）=================
export function drawClock(x, W, H, t, spin) {
  const c = { x: W / 2, y: H * 0.4 }, R = Math.min(Math.max(W, H) * 0.46, H * 0.5);   // 偏上：下面留給魔法書
  x.clearRect(0, 0, W, H); x.fillStyle = 'rgba(6,6,6,0.62)'; x.fillRect(0, 0, W, H);
  // 背後的大小齒輪（慢慢轉）
  const gear = (gx, gy, r, n, a, col) => { x.save(); x.translate(gx, gy); x.rotate(a); x.fillStyle = col; x.beginPath();
    for (let i = 0; i < n * 2; i++) { const rr = i % 2 ? r : r * 1.1, a0 = i / (n * 2) * TAU, a1 = (i + 1) / (n * 2) * TAU; x.arc(0, 0, rr, a0, a1); }
    x.closePath(); x.fill(); x.globalCompositeOperation = 'destination-out'; x.beginPath(); x.arc(0, 0, r * 0.55, 0, TAU); x.fill(); x.globalCompositeOperation = 'source-over';
    x.strokeStyle = col; x.lineWidth = r * 0.06; for (let k = 0; k < 6; k++) { x.beginPath(); x.moveTo(0, 0); x.lineTo(Math.cos(k / 6 * TAU) * r * 0.58, Math.sin(k / 6 * TAU) * r * 0.58); x.stroke(); } x.restore(); };
  gear(c.x - R * 0.95, c.y - R * 0.6, R * 0.45, 18, -t * 0.3 * (1 + spin * 6), '#1a1a1a');
  gear(c.x + R * 1.0, c.y + R * 0.55, R * 0.55, 22, t * 0.25 * (1 + spin * 6), '#161616');
  gear(c.x + R * 0.75, c.y - R * 0.85, R * 0.3, 12, -t * 0.5 * (1 + spin * 6), '#202020');
  // 錶盤
  const gr = x.createRadialGradient(c.x, c.y, R * 0.1, c.x, c.y, R); gr.addColorStop(0, '#2a2a2a'); gr.addColorStop(1, '#0e0e0e');
  x.fillStyle = gr; x.beginPath(); x.arc(c.x, c.y, R, 0, TAU); x.fill();
  x.strokeStyle = '#c8ccd2'; x.shadowColor = '#e8f0ff'; x.shadowBlur = 18; x.lineWidth = R * 0.02; x.beginPath(); x.arc(c.x, c.y, R * 0.98, 0, TAU); x.stroke();
  x.lineWidth = R * 0.006; x.beginPath(); x.arc(c.x, c.y, R * 0.9, 0, TAU); x.stroke(); x.beginPath(); x.arc(c.x, c.y, R * 0.62, 0, TAU); x.stroke();
  // 符文圈（逆轉）
  x.font = `${R * 0.045}px ${FONT}`; x.fillStyle = '#d8dde6'; x.textAlign = 'center'; x.textBaseline = 'middle';
  const RU = '時逆流轉歸返溯源刻印命運回環', ra = -t * (0.2 + spin * 3);
  for (let i = 0; i < 48; i++) { const a = ra + i / 48 * TAU; x.save(); x.translate(c.x + Math.cos(a) * R * 0.94, c.y + Math.sin(a) * R * 0.94); x.rotate(a + Math.PI / 2); x.fillText(RU[i % RU.length], 0, 0); x.restore(); }
  // 羅馬數字＋刻度
  const NUM = ['XII', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI'];
  x.font = `bold ${R * 0.09}px ${FONT}`; x.fillStyle = '#eef0f4';
  for (let i = 0; i < 12; i++) { const a = i / 12 * TAU - Math.PI / 2; x.fillText(NUM[i], c.x + Math.cos(a) * R * 0.76, c.y + Math.sin(a) * R * 0.76); }
  x.lineWidth = R * 0.008; for (let i = 0; i < 60; i++) { const a = i / 60 * TAU, r0 = i % 5 ? R * 0.86 : R * 0.83; x.beginPath(); x.moveTo(c.x + Math.cos(a) * r0, c.y + Math.sin(a) * r0); x.lineTo(c.x + Math.cos(a) * R * 0.89, c.y + Math.sin(a) * R * 0.89); x.stroke(); }
  // 指針（逆轉）
  const hand = (a, len, w) => { x.save(); x.translate(c.x, c.y); x.rotate(a); x.fillStyle = '#f4f6fa'; x.beginPath(); x.moveTo(-w, R * 0.08); x.lineTo(0, -len); x.lineTo(w, R * 0.08); x.closePath(); x.fill(); x.restore(); };
  const base = -t * (0.15 + spin * 9);
  hand(base * 12, R * 0.78, R * 0.012); hand(base, R * 0.52, R * 0.025);
  x.beginPath(); x.fillStyle = '#f4f6fa'; x.arc(c.x, c.y, R * 0.035, 0, TAU); x.fill();
  x.shadowBlur = 0;
}

// 音樂盒的旋律（小小的鐵琴聲）
export function musicBoxTune(ac, vol = 0.18) {
  if (!ac) return; const N = [76, 79, 84, 83, 79, 76, 74, 76, 79, 81, 79, 76, 72, 74, 76];
  const t0 = ac.currentTime + 0.05;
  N.forEach((n, i) => { const f = 440 * Math.pow(2, (n - 69) / 12), o = ac.createOscillator(), g = ac.createGain(), o2 = ac.createOscillator(), g2 = ac.createGain();
    o.type = 'sine'; o.frequency.value = f; o2.type = 'sine'; o2.frequency.value = f * 3.01; const t = t0 + i * 0.32;
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(vol, t + 0.005); g.gain.exponentialRampToValueAtTime(0.001, t + 1.2);
    g2.gain.setValueAtTime(0, t); g2.gain.linearRampToValueAtTime(vol * 0.25, t + 0.005); g2.gain.exponentialRampToValueAtTime(0.001, t + 0.4);
    o.connect(g).connect(ac.destination); o2.connect(g2).connect(ac.destination); o.start(t); o2.start(t); o.stop(t + 1.3); o2.stop(t + 0.5); });
}
// 鐘聲（回溯時的三聲重響）
export function bell(ac, t = 0, vol = 0.35) {
  if (!ac) return; const t0 = ac.currentTime + t;
  for (const [m, a, d] of [[1, 1, 4], [2.76, 0.5, 2.5], [5.4, 0.25, 1.5], [0.5, 0.6, 5]]) { const o = ac.createOscillator(), g = ac.createGain(); o.frequency.value = 110 * m; g.gain.setValueAtTime(0, t0); g.gain.linearRampToValueAtTime(vol * a, t0 + 0.01); g.gain.exponentialRampToValueAtTime(0.0008, t0 + d); o.connect(g).connect(ac.destination); o.start(t0); o.stop(t0 + d + 0.1); }
}
