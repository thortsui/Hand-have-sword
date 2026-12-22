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

// ---------- 衣服圖層（2026-12-22 使用者：「先修全部人的破洞」）----------
// 破洞＝內層（襯衫、頭髮、胸甲）在動作和布料擺動時穿出外層（外套、披肩、披風）。模型不改：外層布料畫的時候深度往鏡頭拉近幾公分（畫面位置不變），
// 幾公分內的穿出一律被外層蓋住。朝鏡頭的面才拉，披風、圍裙、裙子（cape）看的是「離身體中軸往外的方向」，從另一側看到內側時不拉，才不會蓋到手臂。
// [名稱（物件或材質）, 公尺, 是不是披風類]；由上往下比，先中先贏。只有寫實版（高／極高）有這些名稱，動漫版（M_toon）不受影響
const LAYERS = {
  '01-hero': [[/brooch/, .10], [/_cape/, .075, 1], [/_tails/, .045, 1], [/_belt|_book|_scabbard|_sword/, .06], [/_cuffs/, .05], [/_robe/, .035]],
  // 名稱帶 2 的（M_cloth2_NN、M_p2_…）＝2026-12-22 重建的版本；後面是舊版（手機 _m、_k 檔還在用）
  '03-fiancee': [[/_necklace/, .03], [/_hair.*M_hair2/, .065], [/_shawl.*M_(cloth2|p2)/, .045, 1], [/_(belt|pouch).*M_(cloth2|p2)/, .035], [/_dress.*M_(cloth2|p2)/, .015], [/_shawl/, .11, 1], [/_belt|_pouch/, .035], [/_bodice/, .015]],
  '04-baker': [[/_kerchief.*M_cloth2/, .075], [/_apron_tie.*M_cloth2/, .08], [/_vest.*M_(cloth2|p2)/, .06], [/_apron.*M_cloth2/, .05, 1], [/_pants.*M_cloth2/, .015], [/M_kerchief/, .05], [/M_apron/, .10, 1], [/M_button/, .045], [/M_vest/, .035], [/M_pants/, .015]],
  '05-flower-girl': [[/_necklace/, .03], [/_hair.*M_hair2/, .09], [/_(sash|tie).*(M_cloth2|vcol)/, .085], [/_basket.*M_/, .08], [/_apron.*M_(cloth2|p2)/, .07, 1], [/_dress.*M_cloth2/, .05, 1], [/M_hair/, .09], [/M_sash|M_gold|M_gem/, .085], [/_basket/, .08], [/M_apron/, .07, 1], [/M_dress/, .055, 1]],
  '06-crafter': [[/_glasses/, 0], [/_(straps|toolbelt).*M_(cloth2|p2)/, .105], [/_apron.*M_cloth2/, .09, 1], [/_vest.*M_cloth2/, .035], [/_pants.*M_cloth2/, .015], [/_glasses/, 0], [/M_strap|M_brass|M_steel|M_wood/, .105], [/M_apron/, .09, 1], [/M_button/, .045], [/M_vest/, .035], [/M_pants/, .015]],
  '13-guard': [[/_pauldron.*M_(cloth2|p2)/, .115], [/_(baldric|belt|sword).*M_(cloth2|p2)/, .04], [/_spear/, .13], [/_cloak.*M_p2_brass/, .125], [/_cloak/, .10, 1], [/_clasps/, .11]],
};
const LAYM = new WeakMap();   // 原材質 → { 'k|cape': 換好的材質 }（同一個人物的多個分身共用）
function layerMat(m, k, cape) {
  let c = LAYM.get(m); if (!c) LAYM.set(m, c = {}); const key = k + '|' + cape; if (c[key]) return c[key];
  const n = m.clone(), u = { value: k }; n.name = m.name;
  n.onBeforeCompile = sh => { sh.uniforms.uLay = u;
    sh.vertexShader = 'uniform float uLay;\n' + sh.vertexShader.replace('#include <project_vertex>', `#include <project_vertex>
  { vec3 lV = normalize(-mvPosition.xyz); ${cape ? `vec3 lR = normalize(vec3(position.x, .0, position.z) + vec3(0., .02, 0.));
    #ifdef USE_SKINNING
      lR = (skinMatrix * vec4(lR, 0.)).xyz;   // three 的 skinnormal_vertex 已經把 bindMatrix 乘進 skinMatrix；再乘一次的話，人物一轉身方向就錯
    #endif
    vec3 lN = normalize(normalMatrix * lR);` : 'vec3 lN = normalize(transformedNormal);'} float lk = uLay * smoothstep(-.05, .25, dot(lN, lV));
    vec4 lp = projectionMatrix * vec4(mvPosition.xyz + lV * lk, 1.); gl_Position.z = lp.z / lp.w * gl_Position.w; }`);
    // 披風類有少數面的法線方向相反（守衛約 9%）→ 打光變成一塊淺色：背對鏡頭的法線翻正
    if (cape) sh.fragmentShader = sh.fragmentShader.replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\n  if (dot(normal, normalize(vViewPosition)) < 0.) normal = -normal;'); };
  n.customProgramCacheKey = () => 'charLay' + (cape ? 1 : 0); n.userData.charLay = 1; return c[key] = n;
}
// ---------- 兩層皮膚（2026-12-22 使用者：「裡面一層暗紅色的，外面這一層皮膚膚色」）----------
// 血色分布已畫進貼圖；這裡做打光的部分：紅光在皮膚裡走得比綠、藍光遠 → 明暗交界往暗面多延伸一點紅。只套名稱 M_skin2 開頭的材質，沒有多的貼圖或畫面傳遞
const SKINM = new WeakMap();
function skinMat(m) {
  if (!m || !/^M_skin2/.test(m.name) || !m.isMeshStandardMaterial) return m;
  if (SKINM.has(m)) return SKINM.get(m);
  const n = m.clone(), src = THREE.ShaderChunk.lights_physical_pars_fragment, from = 'vec3 irradiance = dotNL * directLight.color;'; n.name = m.name;
  if (!src.includes(from)) return m;
  const chunk = src.replace(from, 'vec3 skW = vec3(.34, .10, .05); vec3 irradiance = saturate((dot(geometryNormal, directLight.direction) + skW) / (1. + skW)) * directLight.color;');
  n.onBeforeCompile = sh => { sh.fragmentShader = sh.fragmentShader.replace('#include <lights_physical_pars_fragment>', chunk); };
  n.customProgramCacheKey = () => 'charSkin2'; SKINM.set(m, n); return n;
}
// ---------- 頭髮柔邊（2026-12-22 使用者：「讓他的髮型更過度的自然一些」）----------
// 同一份髮片畫兩次：原本那次只畫實心部分（鏤空、寫深度），再補一次半透明的髮尾與細毛（不寫深度），不用排序也不會有硬邊。只套名稱 M_hair2 的材質
const HAIRM = new WeakMap();
function hairSoft(root) {
  const L = []; root.traverse(o => { if (o.isMesh && o.material && o.material.name === 'M_hair2' && !o.userData.hairSoft) L.push(o); });
  for (const o of L) {
    let m = HAIRM.get(o.material);
    if (!m) { m = o.material.clone(); m.name = 'M_hair2_soft'; m.transparent = true; m.alphaTest = .03; m.depthWrite = false; HAIRM.set(o.material, m); }
    const s = o.clone(false); s.name = o.name + '_soft'; s.material = m; s.castShadow = false; s.frustumCulled = false; s.renderOrder = o.renderOrder + 1; s.userData.hairSoft = 1;
    if (o.isSkinnedMesh) s.bind(o.skeleton, o.bindMatrix);
    o.parent.add(s);
  }
}
export function layerFix(root, id) {
  hairSoft(root);
  root.traverse(o => { if (o.isMesh) o.material = Array.isArray(o.material) ? o.material.map(skinMat) : skinMat(o.material); });
  const L = LAYERS[id]; if (!L) return;
  root.traverse(o => { if (!o.isMesh) return; const pn = o.parent ? o.parent.name : '';
    const f = m => { if (!m || m.name === 'M_toon' || m.transparent) return m; const s = o.name + ' ' + pn + ' ' + m.name, h = L.find(x => x[0].test(s)); return h ? layerMat(m, h[1], !!h[2]) : m; };
    o.material = Array.isArray(o.material) ? o.material.map(f) : f(o.material); });
}

export async function loadChar(id, { mobile = false } = {}) {
  const gl = await loadGltf(id, mobile);
  const obj = SkeletonUtils.clone(gl.scene); obj.name = 'char-' + id;
  obj.traverse(o => { if (o.isMesh) { o.castShadow = true; o.frustumCulled = false; o.material = Array.isArray(o.material) ? o.material.map(toonMat) : toonMat(o.material); } });
  layerFix(obj, id);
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
