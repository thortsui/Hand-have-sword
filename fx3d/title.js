// V0.3.0 開場動畫（使用者：一打開先播主角法師開開心心走在慶典街上，四周都是彩帶；2～3 秒後才飄出「開始遊戲／連線模式／測試場」；
//   按開始遊戲 → 主角走進麵包店，接著劇情第一幕）three.js r170
// 匯出：
//   buildTitle({ town, createAvatar, handPoints, mobile }) → { scene, cam, update(dt, aspect), start(onDone), reset(), fade, dispose() }
//     town：fx3d/town.js 的 buildTown() 結果（整條商店街）；這裡只借用它的 root、keepers（老闆探頭點）、背景與霧
//     fade：0～1，外面用一層白色遮罩照這個數字淡入淡出（轉場）
//     start(onDone)：主角走進麵包店，走到門口時呼叫 onDone()
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
// 2026-12-14 背景淡化：開始畫面用自己一組數字（scenesoft.js 的 SOFT.title：地面紋理對比 ×0.55、往粉色霧混 12%）
const SS = await import('./scenesoft.js' + new URL(import.meta.url).search);

const V3 = THREE.Vector3, TAU = Math.PI * 2;
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const ease = u => { u = clamp(u, 0, 1); return u * u * (3 - 2 * u); };
let seed = 3; const rnd = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };
const FONT = '"Noto Serif TC","Songti TC","PingFang TC",serif';

// 老闆探頭時說的話（對話泡泡）
const NPC_OF = { bakery: 'baker', flower: 'flower', crafter: 'crafter' };
const CALLS = ['法師大人！早安！', '慶典快樂！', '法師大人，等等來幫個忙！', '今天的新貨，進來看看！', '法師大人，我這邊也拜託您！', '祝您今晚愉快！'];

function bubbleTex(text) {
  const cv = document.createElement('canvas'), x = cv.getContext('2d'), fs = 40;
  x.font = `bold ${fs}px ${FONT}`; const w = Math.ceil(x.measureText(text).width) + 56, h = fs + 44;
  cv.width = w; cv.height = h + 18; x.font = `bold ${fs}px ${FONT}`;
  x.fillStyle = 'rgba(255,250,238,.96)'; x.strokeStyle = 'rgba(90,60,30,.85)'; x.lineWidth = 4;
  x.beginPath(); x.roundRect(3, 3, w - 6, h - 6, 22); x.fill(); x.stroke();
  x.beginPath(); x.moveTo(w / 2 - 14, h - 5); x.lineTo(w / 2, h + 14); x.lineTo(w / 2 + 14, h - 5); x.closePath(); x.fill();
  x.fillStyle = '#3a2614'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(text, w / 2, h / 2);
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; return { t, a: cv.width / cv.height };
}


// ---------- 動漫風（使用者：開場走路的畫面要高飽和、夢幻、像動漫，跟後面寫實的劇情有強烈對比）----------
// 只改開場這一份城鎮／人形的材質（劇情另外建一份寫實的，不受影響）：MeshToonMaterial 三階明暗＋顏色提高飽和度、稍微提亮
let toonGrad = null;
function gradMap() {
  if (toonGrad) return toonGrad;
  const d = new Uint8Array([90, 175, 255]); toonGrad = new THREE.DataTexture(d, 3, 1, THREE.RedFormat);
  toonGrad.minFilter = toonGrad.magFilter = THREE.NearestFilter; toonGrad.needsUpdate = true; return toonGrad;
}
const _hsl = {};
function vivid(c) { if (!c) return c; const o = c.clone(); o.getHSL(_hsl); o.setHSL(_hsl.h, Math.min(1, _hsl.s * 1.6 + 0.08), Math.min(0.92, _hsl.l * 1.08 + 0.04)); return o; }
const flatGeo = new WeakMap();   // 補法線後的幾何（同一個來源幾何只做一次）
function animeify(root, made) {
  root.traverse(o => {
    if (!(o.isMesh || o.isInstancedMesh) || !o.material || o.userData.toon) return;
    const one = m => {
      if (!m || !m.isMeshStandardMaterial) return m;
      if (made.has(m)) return made.get(m);
      const c = m.map ? m.color.clone().multiply(new THREE.Color(0xf6ecff)) : vivid(m.color);   // 有貼圖的（地面、牆）：貼圖本身有顏色，只偏一點粉紫；純色的才加飽和
      const t = new THREE.MeshToonMaterial({ color: c, map: m.map || null, gradientMap: gradMap(), emissive: m.emissive ? m.emissive.clone() : 0, emissiveIntensity: m.emissiveIntensity ?? 1,
        emissiveMap: m.emissiveMap || null, side: m.side, transparent: m.transparent, opacity: m.opacity, vertexColors: m.vertexColors, alphaTest: m.alphaTest || 0, depthWrite: m.depthWrite, fog: m.fog });
      t.name = m.name; made.set(m, t);
      if (m.userData && m.userData.charLay) { t.onBeforeCompile = m.onBeforeCompile; t.customProgramCacheKey = m.customProgramCacheKey; }   // 主角的衣服圖層（chars.js layerFix）跟著換過去，外層才蓋得住內層
      if (m.userData && m.userData.bgGroup) SS.softenMaterial(t, 'title', m.userData.bgGroup);   // 地面／牆／植物：Toon 版也套淡化（換材質時補丁不會跟過來，要重套）
      return t;
    };
    // V0.3.10 整合修正：中／低畫質街道（street_m／street_l）平面著色的網格不存法線（GLTFLoader 用 Standard 材質的 flatShading 補），
    //   MeshToonMaterial 沒有 flatShading → 沒法線 → 開場街道全黑（DGX 截圖抓到）。換材質前先拆成不共用頂點、算每面法線（＝平面著色，外觀同劇情版）
    const g0 = o.geometry;
    if (g0 && !g0.attributes.normal && g0.attributes.position) { let g = flatGeo.get(g0); if (!g) { g = g0.index ? g0.toNonIndexed() : g0.clone(); g.computeVertexNormals(); flatGeo.set(g0, g); } o.geometry = g; }
    o.material = Array.isArray(o.material) ? o.material.map(one) : one(o.material); o.userData.toon = 1;
  });
}
function skyTex() {   // 夢幻天空：上淡紫 → 粉 → 地平線蜜桃色
  const cv = document.createElement('canvas'); cv.width = 4; cv.height = 256; const x = cv.getContext('2d');
  const g = x.createLinearGradient(0, 0, 0, 256); g.addColorStop(0, '#8fb8ff'); g.addColorStop(0.45, '#d9b8ff'); g.addColorStop(0.75, '#ffc4dc'); g.addColorStop(1, '#ffe2c4');
  x.fillStyle = g; x.fillRect(0, 0, 4, 256); const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; return t;
}

export function buildTitle({ town, createAvatar, handPoints, loadChar, mobile = false } = {}) {
  seed = 3;
  const scene = new THREE.Scene(); scene.name = 'title';
  scene.add(town.root);
  town.setTime && town.setTime('day');
  const sky = skyTex(); scene.background = sky; scene.fog = new THREE.Fog(0xffd6e8, 22, 95);   // 動漫風：粉色霧、漸層天空
  const made = new Map(), toonAll = () => animeify(scene, made);
  const fill = new THREE.HemisphereLight(0xfff0ff, 0xffd0a0, 0.9); scene.add(fill);   // 補光：陰影不要太黑
  if (town.glbReady) town.glbReady.then(ok => { if (ok) toonAll(); });
  const cam = new THREE.PerspectiveCamera(50, 1, 0.1, 400), focusP = new V3();

  // ---------- 主角 ----------
  const me = createAvatar({ mobile, noTag: true, cls: 'mage', robe: 0x1b2a55, color: 0x2a4a9a, hood: false });
  scene.add(me.obj);
  // V0.3.1 寫實主角（assets/models/chars/01-hero.glb，fx3d/chars.js）：載好就換掉舊的人形；載不到就繼續用舊的
  let hero = null, heroAct = '', waveT = 0;
  if (loadChar) loadChar('01-hero', { mobile }).then(h => { if (disposed) { h.dispose(); return; } hero = h; scene.add(h.obj); me.obj.visible = false; animeify(h.obj, made); }).catch(e => console.warn('hero glb', e));
  let disposed = false, toonT = 1;
  const P0 = new V3(44, 0, 1.2), IDLE_X = 7.5, SPEED = 1.15;
  const st = { pos: P0.clone(), yaw: Math.PI / 2, t: 0, phase: 'walk', path: null, done: null, fade: 0, wave: 0, look: 0 };
  const handsBuf = [null, null];
  function handsFor(t, walking, wave) {   // 身體座標：原點＝雙眼中間、x 右、y 上、-z 前
    if (!handPoints) return null;
    for (let s = 0; s < 2; s++) {
      const sd = s ? 1 : -1, sw = walking ? Math.sin(t * 5.2 + (s ? Math.PI : 0)) : 0;
      if (s === 1 && wave > 0.01) {   // 右手舉高揮手
        const k = ease(wave); handsBuf[s] = handPoints('open', s, [0.32, -0.75 + 0.95 * k, -0.08 - 0.1 * k], [0, 0, Math.sin(t * 9) * 0.45 * k]);
      } else handsBuf[s] = handPoints('relax', s, [sd * 0.27, -0.83, -0.04 - sw * 0.2], [-1.35 - sw * 0.3, 0, sd * 0.1]);
    }
    return handsBuf;
  }

  // ---------- 探頭的老闆（3 個人形輪流用，跟著主角往前移）----------
  const KCOL = [0xd8c8a8, 0x8a5a3a, 0x5a7a4a, 0xc87a5a, 0x6a6aa0];
  const pool = [];
  for (let i = 0; i < (mobile ? 2 : 3); i++) {
    const a = createAvatar({ mobile, noTag: true, cls: 'villager', color: KCOL[i], hat: false, longHair: i === 1, hair: i === 2 ? 0xb8b2aa : 0x3a2414, beard: i === 2 ? 1 : 0 });
    a.obj.visible = false; scene.add(a.obj);
    const bub = new THREE.Sprite(new THREE.SpriteMaterial({ transparent: true, depthWrite: false, fog: false })); bub.visible = false; bub.renderOrder = 10; scene.add(bub);
    pool.push({ a, bub, k: null, t: 0, life: 0, tex: null });
  }
  const used = new Set(); let callN = 0;
  function keeperTick(dt) {
    const ks = town.keepers || [];
    for (const p of pool) {
      if (p.k) {
        p.t += dt; const out = p.t < 0.6 ? ease(p.t / 0.6) : p.t > p.life - 0.6 ? ease((p.life - p.t) / 0.6) : 1;
        const n = p.k.side < 0 ? 1 : -1;   // 往街上的方向（z）
        const base = p.k.p, z = base.z - n * 0.55 + n * 0.7 * out;
        p.a.setPose({ pos: [base.x, base.y - 1.6, z], yaw: p.k.yaw + Math.sin(p.t * 1.3) * 0.25, pitch: -0.1, busy: 0, blockHp: 1, hands: handPoints ? [handPoints('relax', 0, [-0.25, -0.8, 0], [-1.3, 0, -0.1]), handPoints('open', 1, [0.3, 0.05 + 0.15 * out, -0.2], [0, 0, Math.sin(p.t * 8) * 0.5])] : null });
        if (p.t < 0.05) p.a.update(1);   // 第一格直接到位（不要從上一個位置滑過來）
        p.a.obj.visible = true;
        p.bub.visible = p.t > 0.5 && p.t < p.life - 0.4; p.bub.position.set(base.x, base.y + 0.55, base.z + n * 0.4); p.bub.material.opacity = out;
        if (p.t >= p.life || Math.abs(base.x - st.pos.x) > 26) { p.k = null; p.a.obj.visible = false; p.bub.visible = false; }
        continue;
      }
      // 找主角前方 3～12 m、還沒探過頭的店
      const dir = st.phase === 'walk' || st.phase === 'idle' ? -1 : 0;
      const cand = ks.filter(k => !used.has(k.id) && !pool.some(q => q.k === k) && (dir ? (st.pos.x - k.p.x) > 2 && (st.pos.x - k.p.x) < 12 : Math.abs(k.p.x - st.pos.x) < 8));
      if (!cand.length) continue;
      const k = cand[0]; used.add(k.id); if (used.size > 40) used.clear();
      const nk = NPC_OF[k.id];   // V0.3.2：這間店的老闆是城鎮裡的寫實人物（麵包師、賣花少女、老工匠）→ 叫他揮手，不另外放探頭的人
      if (nk && town.chars && town.chars.list.some(e => e.key === nk)) { town.chars.act(nk, 'wave', 2.2); continue; }
      p.k = k; p.t = 0; p.life = 4.5 + rnd() * 1.5;
      const line = k.id === 'bakery' && st.phase !== 'walk' ? '歡迎光臨！' : CALLS[callN++ % CALLS.length];
      if (p.tex) p.tex.dispose(); const b = bubbleTex(line); p.tex = b.t; p.bub.material.map = b.t; p.bub.material.needsUpdate = true; p.bub.scale.set(0.42 * b.a, 0.42, 1);
    }
  }

  // ---------- 彩帶、紙花（從天上飄下來，一直圍著主角）----------
  const N = mobile ? 260 : 620;
  const conf = new THREE.InstancedMesh(new THREE.PlaneGeometry(0.06, 0.035), new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, fog: false }), N);
  conf.frustumCulled = false; scene.add(conf);
  const NR = mobile ? 26 : 60;   // 長條彩帶（捲著轉）
  const rib = new THREE.InstancedMesh(new THREE.PlaneGeometry(0.03, 0.55, 1, 6), new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, fog: false }), NR);
  rib.frustumCulled = false; scene.add(rib);
  { const g = rib.geometry, p = g.attributes.position; for (let i = 0; i < p.count; i++) { const y = p.getY(i); p.setX(i, p.getX(i) + Math.sin(y * 9) * 0.04); p.setZ(i, Math.cos(y * 9) * 0.04); } p.needsUpdate = true; }
  const CC = [0xff4a5a, 0xffc830, 0x3aa0ff, 0x4ad07a, 0xff8ad0, 0xffffff, 0xb070ff, 0xffa040].map(c => new THREE.Color(c));
  const parts = [];
  const spawn = (o, burst) => {
    o.p = new V3(st.pos.x + (rnd() - 0.5) * 16, burst ? 5 + rnd() * 2 : 2 + rnd() * 7, (rnd() - 0.5) * 9 + 0.6);
    o.v = burst ? new V3((rnd() - 0.5) * 3, 2 + rnd() * 3, (rnd() - 0.5) * 3) : new V3((rnd() - 0.5) * 0.3, -(0.5 + rnd() * 0.5), (rnd() - 0.5) * 0.3);
    o.r = new V3(rnd() * TAU, rnd() * TAU, rnd() * TAU); o.w = new V3((rnd() - 0.5) * 8, (rnd() - 0.5) * 8, (rnd() - 0.5) * 8); o.ph = rnd() * TAU;
  };
  for (let i = 0; i < N + NR; i++) { const o = {}; spawn(o); o.p.y = rnd() * 9; parts.push(o); const c = CC[i % CC.length]; if (i < N) conf.setColorAt(i, c); else rib.setColorAt(i - N, c); }
  conf.instanceColor.needsUpdate = rib.instanceColor.needsUpdate = true;
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), eu = new THREE.Euler(), one = new V3(1, 1, 1);
  let burstT = 1.2;
  function confTick(dt) {
    burstT -= dt; const burst = burstT <= 0; if (burst) burstT = 2.5 + rnd() * 2.5;   // 偶爾從屋頂噴一陣紙花
    let nb = burst ? (mobile ? 40 : 90) : 0;
    for (let i = 0; i < parts.length; i++) {
      const o = parts[i];
      if (o.v.y > -0.5) o.v.y -= 4 * dt; else o.v.y = Math.max(o.v.y - 0.3 * dt, -1.1);
      o.v.x *= 1 - dt * 0.6; o.v.z *= 1 - dt * 0.6;
      o.p.addScaledVector(o.v, dt); o.p.x += Math.sin(st.t * 1.7 + o.ph) * 0.25 * dt; o.p.z += Math.cos(st.t * 1.3 + o.ph) * 0.2 * dt;
      o.r.x += o.w.x * dt; o.r.y += o.w.y * dt; o.r.z += o.w.z * dt;
      if (o.p.y < 0.02 || Math.abs(o.p.x - st.pos.x) > 11) spawn(o, false);
      if (nb > 0 && i % 3 === 0) { spawn(o, true); nb--; }
      eu.set(o.r.x, o.r.y, o.r.z); q.setFromEuler(eu); m4.compose(o.p, q, one);
      if (i < N) conf.setMatrixAt(i, m4); else rib.setMatrixAt(i - N, m4);
    }
    conf.instanceMatrix.needsUpdate = rib.instanceMatrix.needsUpdate = true;
  }

  // 夢幻光點（加法混色的小亮點，慢慢往上飄）
  const NM = mobile ? 40 : 90, mcv = document.createElement('canvas'); mcv.width = mcv.height = 32;
  { const x = mcv.getContext('2d'), g = x.createRadialGradient(16, 16, 0, 16, 16, 16); g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.3, 'rgba(255,230,250,.6)'); g.addColorStop(1, 'rgba(255,220,250,0)'); x.fillStyle = g; x.fillRect(0, 0, 32, 32); }
  const mTex = new THREE.CanvasTexture(mcv), motes = new THREE.Points(new THREE.BufferGeometry(), new THREE.PointsMaterial({ map: mTex, size: 0.16, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, color: 0xfff0c8, fog: false }));
  const mp = new Float32Array(NM * 3); for (let i = 0; i < NM; i++) mp.set([(rnd() - 0.5) * 20, rnd() * 5, (rnd() - 0.5) * 9], i * 3);
  motes.geometry.setAttribute('position', new THREE.BufferAttribute(mp, 3)); motes.frustumCulled = false; scene.add(motes);
  function moteTick(dt) { motes.position.x = st.pos.x; for (let i = 0; i < NM; i++) { let y = mp[i * 3 + 1] + dt * (0.15 + (i % 5) * 0.05); if (y > 5) y = 0.2; mp[i * 3 + 1] = y; mp[i * 3] += Math.sin(st.t + i) * 0.1 * dt; } motes.geometry.attributes.position.needsUpdate = true; motes.material.opacity = 0.6 + 0.4 * Math.sin(st.t * 2); }

  // ---------- 鏡頭 ----------
  const camP = new V3(), camL = new V3(), tmpP = new V3(), tmpL = new V3(); let camInit = false;
  function camTick(dt, aspect) {
    const port = aspect < 0.85, far = port ? 6.4 : 4.3;
    if (st.phase === 'walk' || st.phase === 'idle') {   // 主角前方偏街心、稍低：拍到他、兩側店面、頭上的彩旗
      const sway = Math.sin(st.t * 0.25) * 0.5;
      tmpP.set(st.pos.x - far, port ? 2.1 : 1.75, st.pos.z + 1.9 + sway);   // 看向主角腳邊偏下：主角在畫面上半，下面留給按鈕
      tmpL.set(st.pos.x + 0.6, port ? 0.55 : 0.75, st.pos.z - 0.6);
    } else {   // 走進麵包店：站在街上看店門
      tmpP.set(3.6, 1.75, port ? 4.6 : 3.4); tmpL.set(-1.2, 1.4, -3.8);
    }
    const k = camInit ? 1 - Math.exp(-dt * (st.phase === 'enter' ? 2.5 : 3)) : 1; camInit = true;
    camP.lerp(tmpP, k); camL.lerp(tmpL, k);
    cam.position.copy(camP); cam.lookAt(camL);
    if (cam.aspect !== aspect) { cam.aspect = aspect; cam.fov = port ? 62 : 50; cam.updateProjectionMatrix(); }
  }

  // ---------- 主迴圈 ----------
  function update(dt, aspect = 1) {
    st.t += dt; let walking = false, spd = SPEED;
    if (st.phase === 'walk') {
      st.pos.x -= SPEED * dt; st.yaw = Math.PI / 2; walking = true;
      st.pos.z = 1.2 + Math.sin(st.t * 0.35) * 0.5;
      if (st.pos.x <= IDLE_X) { st.phase = 'idle'; st.look = 0; }
      st.wave = clamp(st.wave + ((st.t % 9) > 6.5 ? dt : -dt) * 2.5, 0, 1);   // 走一走偶爾舉手跟大家打招呼
    } else if (st.phase === 'idle') {   // 走到麵包店前停下來，轉頭看看四周的彩帶
      st.look += dt; st.yaw = Math.PI / 2 + Math.sin(st.look * 0.6) * 0.9; st.wave = clamp(st.wave + ((st.look % 6) > 4 ? dt : -dt) * 2.5, 0, 1);
    } else if (st.phase === 'jump') {   // 主角離麵包店太遠：白光一閃直接到店門前
      st.fade = Math.min(1, st.fade + dt / 0.35);
      if (st.fade >= 1) { st.pos.set(0.4, 0, -0.3); st.phase = 'enter'; camInit = false; me.setPose({ pos: [st.pos.x, 0, st.pos.z], yaw: st.yaw, pitch: 0, busy: 0, blockHp: 1 }); me.update(1); }
    } else if (st.phase === 'enter' || st.phase === 'in') {
      if (st.phase === 'enter') st.fade = Math.max(0, st.fade - dt / 0.4);
      const tgt = st.path[0]; spd = 2.0;
      if (tgt) {
        const dx = tgt.x - st.pos.x, dz = tgt.z - st.pos.z, d = Math.hypot(dx, dz);
        st.yaw = Math.atan2(-dx, -dz); walking = true; st.wave = Math.max(0, st.wave - dt * 3);
        if (d < spd * dt + 0.02) { st.pos.x = tgt.x; st.pos.z = tgt.z; st.path.shift(); } else { st.pos.x += dx / d * spd * dt; st.pos.z += dz / d * spd * dt; }
        if (st.path.length === 1 && st.pos.z < -3.2) st.phase = 'in';
      }
      if (st.phase === 'in') { st.fade = Math.min(1, st.fade + dt / 0.6); if (st.fade >= 1 && st.done) { const f = st.done; st.done = null; f(); } }
    }
    const bob = walking ? Math.abs(Math.sin(st.t * 5.2)) * 0.035 : 0;   // 開心的小跳步
    me.setPose({ pos: [st.pos.x, bob, st.pos.z], yaw: st.yaw, pitch: walking ? 0.05 : -0.05, busy: 0, blockHp: 1, hands: handsFor(st.t, walking, st.wave) });
    me.update(dt);
    if (hero) {   // 寫實主角：位置、方向照舊的邏輯；動作依狀態切換（走路動畫是原地踏步，速度用 timeScale 對上實際移動）
      hero.obj.position.set(st.pos.x, 0, st.pos.z); hero.obj.rotation.y = st.yaw;
      let want = walking ? 'walk_happy' : 'idle', spdK = walking ? (st.phase === 'walk' ? SPEED : spd) / 1.3 : 1;
      if (!walking && st.wave > 0.5) want = 'wave';
      if (walking && st.phase !== 'walk') want = 'walk';
      if (want !== heroAct) { hero.play(want, { fade: 0.3, loop: want !== 'wave', speed: spdK }); heroAct = want; }
      else if (hero.actions[want]) hero.actions[want].timeScale = spdK;
      hero.update(dt);
    }
    keeperTick(dt); for (const p of pool) p.a.update(dt);
    confTick(dt); moteTick(dt);
    if (town.bunting) town.bunting.position.y = Math.sin(st.t * 1.1) * 0.03;
    if (town.update) town.update(dt, cam.getWorldPosition(focusP));   // V0.3.14：離鏡頭近的寫實人物才載（town.js charSwapper）
    toonT -= dt; if (toonT <= 0) { toonT = 1; toonAll(); }   // 寫實人物是陸續載進來的：每秒補一次動漫風材質（已轉過的會跳過）
    camTick(dt, aspect);
    api.fade = st.fade;
  }
  function start(onDone) {
    if (st.phase === 'enter' || st.phase === 'in' || st.phase === 'jump') return;
    st.done = onDone; st.path = [new V3(-2, 0, -1.0), new V3(-2, 0, -4.6)];
    if (st.pos.x > 9) st.phase = 'jump'; else { st.phase = 'enter'; }
  }
  function reset() {   // 回到選單：主角從花店那邊重新走過來
    st.pos.copy(P0); st.phase = 'walk'; st.t = 0; st.fade = 0; st.done = null; st.path = null; camInit = false; used.clear();
    for (const p of pool) { p.k = null; p.a.obj.visible = false; p.bub.visible = false; }
    me.setPose({ pos: [st.pos.x, 0, st.pos.z], yaw: st.yaw, pitch: 0, busy: 0, blockHp: 1 }); me.update(1);
  }
  function dispose() {
    disposed = true; if (hero) hero.dispose(); me.dispose(); for (const p of pool) { p.a.dispose(); p.bub.material.dispose(); p.tex && p.tex.dispose(); }
    for (const m of [conf, rib]) { m.geometry.dispose(); m.material.dispose(); m.dispose(); m.removeFromParent(); }
    for (const m of made.values()) m.dispose(); sky.dispose(); mTex.dispose(); motes.geometry.dispose(); motes.material.dispose();
    town.root.removeFromParent();
  }
  const api = { scene, cam, update, start, reset, dispose, fade: 0, me, get phase() { return st.phase; } };
  reset(); toonAll();
  return api;
}
