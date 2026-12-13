// V0.3.1 寫實人物（MPFB2 人體＋獨立布料衣服，assets/models/chars/NN-<代號>.glb）的載入、動畫、布料彈簧骨頭 three.js r170
// 使用者：「法師的人的建模要換一個更好的，要是一個完整的建模，並且對上骨骼後才製建模以及動畫」「衣服要另外的製作，衣服要用布料的柔軟度那些的」
// 匯出：
//   loadChar(id, { mobile }) → Promise<{ obj, play(name, { fade, loop, speed, once }), update(dt), actions, spring, dispose() }>
//     id：'01-hero' 這類檔名（不含 .glb）；V0.3.10 起載哪個檔由畫質設定決定（fx3d/lod.js），mobile 只在 lod.js 失敗時用來選舊檔
//     obj：THREE.Group，原點＝腳底、面向 -Z、單位公尺
//     play('walk')：切換動作（預設淡入 0.25 秒、循環）；once:true＝播一次停在最後一格
//     update(dt)：動畫＋布料彈簧（cloth_* 骨頭鏈）
//   hasChar(id)：檔案是否載入過（快取）
// 布料彈簧：每條 cloth_<部位>_<n> 骨頭鏈當成「垂下的布」——每節記住動畫給的方向，
//   用彈簧＋阻尼讓尾端跟不上身體的移動（走路、轉身時布會往後飄、再晃回來），加一點重力讓它往下垂；
//   只轉骨頭（不改長度），所以布不會被拉長；動畫本身的擺動照樣保留（物理是疊上去的）
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { GLTFLoader } from 'https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/loaders/GLTFLoader.js';
import * as SkeletonUtils from 'https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/utils/SkeletonUtils.js';

const BASE = new URL('../assets/models/chars/', import.meta.url).href;
const VQ = new URL(import.meta.url).search;
const cache = new Map(), loader = new GLTFLoader();
const V3 = THREE.Vector3, Q = THREE.Quaternion;

export function hasChar(id) { return cache.has(id); }

// V0.3.10 畫質等級：檔案由 fx3d/lod.js 依「畫質」設定挑（低 _l／中 _m／高 原檔／極高 _u，沒有就退回），從頁面快取讀；mobile 參數不再決定檔案
//   lod.js 載不到（離線又沒快取等）→ 退回舊做法（手機 _m、電腦原檔）
const LODP = import('./lod.js' + VQ).catch(() => null);
function loadGltf(id, mobile) {
  const key = id;
  if (!cache.has(key)) cache.set(key, LODP.then(L => (L ? L.getGlb('chars/' + id).then(b => loader.parseAsync(b, BASE)) : Promise.reject(new Error('lod.js')))).catch(e => {
    console.warn('人物模型（畫質等級）載入失敗，改用舊檔', id, e);
    return loader.loadAsync(BASE + id + (mobile ? '_m' : '') + '.glb' + VQ).catch(e2 => { if (mobile) return loader.loadAsync(BASE + id + '.glb' + VQ); throw e2; });
  }));
  return cache.get(key);
}

// ---------- 布料彈簧 ----------
// 參數：stiff＝回到動畫姿勢的力、damp＝阻尼、grav＝往下垂、drag＝身體移動時的拖曳量
const SPRING = { stiff: 140, damp: 14, grav: 1.2, drag: 1.0, maxAng: 0.6 };   // maxAng：每節最多偏離動畫姿勢的角度（弧度，約 35°），布才不會整片飛起來
function makeSpring(root) {
  const chains = new Map();   // 鏈名稱 → [骨頭…]（由上到下）
  root.traverse(o => { if (!o.isBone) return; const m = /^cloth_(.+)_(\d+)$/.exec(o.name); if (!m) return; if (!chains.has(m[1])) chains.set(m[1], []); chains.get(m[1])[+m[2]] = o; });
  const joints = [];
  for (const [, arr] of chains) {
    const list = arr.filter(Boolean);
    let lastLen = 0.08;
    for (const b of list) {
      const child = b.children.find(c => c.isBone) || null;
      const len = child ? child.position.length() : lastLen; lastLen = len;
      // 骨頭方向：有子骨頭＝指向子骨頭；最後一節沒有子骨頭＝沿本地 +Y（glTF／Blender 骨頭的長軸）。以前預設往 -Y，尾端整節被翻上去
      joints.push({ b, child, len, tip: new V3(), vel: new V3(), wPrev: new V3(), wVel: new V3(), init: false, restDir: child ? child.position.clone().normalize() : new V3(0, 1, 0) });
    }
  }
  const wp = new V3(), want = new V3(), d = new V3(), qP = new Q(), qW = new Q(), qInv = new Q(), tmp = new V3();
  function update(dt) {
    if (!joints.length || dt <= 0) return;
    dt = Math.min(dt, 1 / 30);
    root.updateMatrixWorld(true);
    for (const j of joints) {
      const b = j.b; b.getWorldPosition(wp);
      // 動畫給的尾端位置（世界座標）
      b.getWorldQuaternion(qW); want.copy(j.restDir).applyQuaternion(qW).multiplyScalar(j.len).add(wp);
      if (!j.init) { j.tip.copy(want); j.vel.set(0, 0, 0); j.wPrev.copy(want); j.init = true; continue; }
      j.wVel.subVectors(want, j.wPrev).divideScalar(dt); j.wPrev.copy(want);   // 動畫給的尾端本身的速度（身體在走、在轉）
      if (j.wVel.lengthSq() > 64) { j.tip.copy(want); j.vel.set(0, 0, 0); j.wVel.set(0, 0, 0); continue; }   // 每秒超過 8 m＝瞬間移動（換場景、白光跳位）：布直接歸位，不要整片甩出去
      // 彈簧：往動畫位置拉、往下垂、阻尼；之後把尾端拉回骨頭長度
      d.subVectors(want, j.tip).multiplyScalar(SPRING.stiff);
      d.y -= SPRING.grav;
      j.vel.addScaledVector(d, dt);
      j.vel.sub(j.wVel).multiplyScalar(Math.exp(-SPRING.damp * dt)).add(j.wVel);   // 阻尼是「相對於身體」：等速走路時布跟著走，只有加速、轉身、停下時才會晃（以前相對於地面，一直在走布就一直往後飛）
      j.tip.addScaledVector(j.vel, dt * SPRING.drag);
      tmp.subVectors(j.tip, wp); const L = tmp.length() || 1e-6; j.tip.copy(wp).addScaledVector(tmp, j.len / L);
      // 把骨頭轉到朝向新的尾端：在世界座標算「動畫方向 → 物理方向」的旋轉，再換回父骨頭座標
      const from = want.sub(wp).normalize(), to = tmp.normalize();
      const ang = from.angleTo(to);
      if (ang > SPRING.maxAng) { to.lerp(from, 1 - SPRING.maxAng / ang).normalize(); j.tip.copy(wp).addScaledVector(to, j.len); j.vel.multiplyScalar(0.5); }   // 偏太多：拉回上限內、速度減半
      qP.setFromUnitVectors(from, to);
      qW.premultiply(qP);
      b.parent.getWorldQuaternion(qInv); qInv.invert();
      b.quaternion.copy(qInv.multiply(qW));
      b.updateMatrixWorld(true);
    }
  }
  return { update, joints, reset() { for (const j of joints) j.init = false; }, params: SPRING };
}

// ---------- 動漫版（畫質 低／中）----------
// 2026-12-14 使用者：「大部分改成低面數的模型配上一張貼圖，人臉從 3D 寫實改成類似動漫的風格」→ 低、中＝動漫，高、極高＝寫實。
// 低／中 的檔（<id>_toon_l／_toon_m，assets/models/src_lod/make_toon_lod.py 產生）只有一個材質「M_toon」＋一張合成貼圖（五官畫在貼圖上）。
// 這裡把它換成 MeshToonMaterial（三階色，跟開場 title.js 的 gradMap 一樣 90/175/255，風格一致），保留貼圖、髮片的鏤空（alphaTest）、雙面。
// 名稱不是 M_toon 的（寫實的 高／極高）原樣不動。
// 同一個來源材質只換一次（SkeletonUtils.clone 的人物共用材質）。
const TOON = new WeakMap(); let toonGrad = null;
function toonMat(m) {
  if (!m || m.name !== 'M_toon') return m;
  if (TOON.has(m)) return TOON.get(m);
  if (!toonGrad) {
    toonGrad = new THREE.DataTexture(new Uint8Array([90, 175, 255]), 3, 1, THREE.RedFormat);
    toonGrad.minFilter = toonGrad.magFilter = THREE.NearestFilter; toonGrad.needsUpdate = true;
  }
  const t = new THREE.MeshToonMaterial({ map: m.map || null, color: m.color ? m.color.clone() : 0xffffff, gradientMap: toonGrad, side: m.side, alphaTest: m.alphaTest || 0, transparent: false });
  t.name = 'M_toon'; TOON.set(m, t); return t;
}

export async function loadChar(id, { mobile = false } = {}) {
  const gl = await loadGltf(id, mobile);
  const obj = SkeletonUtils.clone(gl.scene); obj.name = 'char-' + id;
  obj.traverse(o => { if (o.isMesh) { o.castShadow = true; o.frustumCulled = false; o.material = Array.isArray(o.material) ? o.material.map(toonMat) : toonMat(o.material); } });
  const mixer = new THREE.AnimationMixer(obj), actions = {};
  for (const c of gl.animations) actions[c.name] = mixer.clipAction(c);
  const spring = makeSpring(obj);
  let cur = null;
  function play(name, { fade = 0.25, loop = true, speed = 1, once = false } = {}) {
    const a = actions[name]; if (!a) return false;
    if (cur === a) { a.timeScale = speed; return true; }
    a.reset(); a.timeScale = speed; a.setLoop(once || !loop ? THREE.LoopOnce : THREE.LoopRepeat, Infinity); a.clampWhenFinished = once || !loop;
    a.enabled = true; a.setEffectiveWeight(1);
    if (cur) cur.crossFadeTo(a, fade, false); a.play(); cur = a; return true;
  }
  function update(dt) { mixer.update(dt); spring.update(dt); }
  function dispose() { mixer.stopAllAction(); obj.removeFromParent(); }   // 幾何、材質、貼圖是快取共用的（同一個人物可以建很多個），不釋放
  if (actions.idle) play('idle', { fade: 0 });
  return { obj, play, update, actions, spring, mixer, dispose, get current() { return cur ? cur.getClip().name : null; } };
}
