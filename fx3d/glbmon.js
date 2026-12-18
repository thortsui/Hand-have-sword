// V0.1.27 怪物模型改用 Blender 製作（使用者：「全部改用 Blender」）：assets/models/<種類>.glb
// Blender 裡建模（細分＋雕刻位移的高模 → 減面低模 → 烘焙顏色／法線／自發光到一張 UV 圖集）→ 匯出 GLB；零件分開、原點在關節，這裡照零件名稱做程序動畫。
// 介面跟 monsters1.js／monsters2.js 一樣，主程式換模型不用改別的：
//   preload(types, mobile) → Promise；has(type)；createMonster(type, opts) → { obj, update(dt, state), setFlash(k), setTint(el), dispose(), body: { emissive: tint }, tint, bodyMeshes, type }
//   obj：原點在腳底、+z 朝前、單位公尺（Blender 裡 -Y 朝前、Z 朝上，匯出時轉好了）
//   state：{ moving, speed, attack(0~1), special(0~1), hurt(0~1), hop(0~1), flap(相位) }；dt＝0 時動作停住（凍結、時間停止）
import * as THREE from 'three';
import { GLTFLoader } from 'https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/loaders/GLTFLoader.js';
import { mergeGeometries } from 'https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/utils/BufferGeometryUtils.js';

const BASE = new URL('../assets/models/', import.meta.url).href;
// 載入加速：GLB 網址帶跟這個模組一樣的版本號（主程式用 glbmon.js?v=版本 載入）→ 換版後模型也是新網址；Service Worker 才能放心把模型長期存在手機裡（不會卡在舊模型）
const VQ = new URL(import.meta.url).search;
// 載入加速：一次最多同時抓 4 個模型，照 preload 呼叫的先後順序排隊（先呼叫的＝前幾波會出的怪，先到）；以前 15 個同時抓，互相搶頻寬、也跟手勢模型搶
const GLB_PAR = 4, glbQ = []; let glbRun = 0;
const glbSlot = () => new Promise(ok => { const go = () => { glbRun++; ok(); }; if (glbRun < GLB_PAR) go(); else glbQ.push(go); });
const glbDone = () => { glbRun--; const nx = glbQ.shift(); if (nx) nx(); };
// 名額只算「下載」：檔案一到就讓下一個開始抓，解析（主執行緒）另外做——主執行緒正忙（例如進模式時在準備法術特效）也不會拖住後面的下載
// V0.3.10 畫質等級：檔案由 fx3d/lod.js 依「畫質」設定挑（低 _l／中 _m／高 原檔／極高 _u，沒有就退回原檔），從頁面快取讀；lod.js 壞掉就照舊抓原檔
const LODP = import('./lod.js' + VQ).catch(() => null);
// 2026-12-14 動漫風格 C（畫質低／中；assets/models/<種類>_ac_l／_ac_m.glb，make_anime_c.py）：頂點色零件換成 toon 兩階＋平面著色（fx3d/animec.js）。高／極高不載 animec.js、路徑不變
let ANIME = null;
const ACP = LODP.then(L => (L && ['low', 'mid'].includes(L.level()) ? import('./animec.js' + VQ) : null)).then(m => (ANIME = m)).catch(() => null);
const glbFetchLod = t => glbSlot().then(() => LODP).then(L => (L ? L.getGlb(t) : Promise.reject(new Error('lod.js'))).catch(e => { console.warn('怪物模型（畫質等級）載入失敗，改用原檔', t, e); return fetch(BASE + t + '.glb' + VQ).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.arrayBuffer(); }); })).then(b => (glbDone(), b), e => { glbDone(); throw e; });
export const TYPES = ['icehog', 'golem', 'bat', 'knight', 'crow', 'lizard', 'mole', 'mirror', 'mimic', 'fairy', 'slime', 'boss', 'eboss', 'skeleton', 'jiangshi'];   // 已經用 Blender 做好的種類（其他種類還是用 monsters1／monsters2）
const cache = new Map(), loader = new GLTFLoader(), _q = new THREE.Quaternion();
// 2026-12-13 解剖修正（預設開；網址加 ?anat=0 可關回舊公式比較）：使用者規則「所有的人體結構都要按照生物學的骨骼去編輯，避免出現不符合人體工學的姿勢（除非是特殊設計）」。
// anat_rom.py（assets/models/src_monsters/）檢查發現舊公式：knight、skeleton 走路時 shin.rotation.x 用負號＝小腿往「前」擺＝膝蓋反折（過伸 22～40°，上限 10°）；
// skeleton 大腿擺 0.6 rad＝髖伸展 35°（上限 30°）。修正：膝蓋改成往後彎（正號）、skeleton 大腿擺幅 0.6→0.5。只影響這兩種人形怪物，其他怪物完全不變。
const ANAT = (() => { try { return new URLSearchParams(location.search).get('anat') !== '0'; } catch (e) { return true; } })();
const KNEE = ANAT ? 1 : -1;

// 黃昏環境貼圖（金屬盔甲、鏡片才有東西可以反射；場景本身沒有 environment）：6 張畫布漸層——上暗藍、地平線橘、下暗褐
let ENV = null;
function envMap() {
  if (ENV) return ENV;
  const S = 64, faces = [];
  for (let f = 0; f < 6; f++) {
    const c = document.createElement('canvas'); c.width = c.height = S; const x = c.getContext('2d');
    if (f === 2) { x.fillStyle = '#1b2236'; x.fillRect(0, 0, S, S); }        // 上
    else if (f === 3) { x.fillStyle = '#17110c'; x.fillRect(0, 0, S, S); }   // 下
    else { const g = x.createLinearGradient(0, 0, 0, S); g.addColorStop(0, '#222b44'); g.addColorStop(0.45, '#6a4a52'); g.addColorStop(0.55, f === 4 ? '#e08a4a' : '#a8664a'); g.addColorStop(0.62, '#3a2a22'); g.addColorStop(1, '#140f0b'); x.fillStyle = g; x.fillRect(0, 0, S, S); }
    faces.push(c);
  }
  ENV = new THREE.CubeTexture(faces); ENV.colorSpace = THREE.SRGBColorSpace; ENV.needsUpdate = true; return ENV;
}
// V0.1.27（批判者 #13 效能）：同一個節點底下、不會單獨動、不發光的葉子零件合併成一個網格（每隻怪從 26～78 個 draw call 降到十幾個）
const KEEP = /^(spikes|orb|core|mound|jelly|inner|eye|iris|glint|mouth|brow|wingm_|mirror_|crys_|runering|seam_|crack)/;
function mergeStatic(root) {
  const groups = [];
  root.traverse(n => {
    const leaves = n.children.filter(c => c.isMesh && !c.children.length && !c.userData.glow && !KEEP.test(c.name) && c.geometry.attributes.color && !c.material.map);
    if (leaves.length >= 2) groups.push([n, leaves, n.name + '_merged']);
    for (const pre of ['crys_', 'crack_']) {   // 同種的發光零件（元素魔像水晶、蜥蜴熔岩縫）也合併；名字保留前綴，上色規則照舊
      const gl = n.children.filter(c => c.isMesh && !c.children.length && c.name.startsWith(pre) && !/visor/.test(c.name) && c.geometry.attributes.color && !c.material.map);
      if (gl.length >= 2) groups.push([n, gl, pre + n.name + '_merged']);
    }
  });
  for (const [n, leaves, nm] of groups) {
    const geos = leaves.map(m => { m.updateMatrix(); const g = m.geometry.clone().applyMatrix4(m.matrix); for (const k of Object.keys(g.attributes)) if (!['position', 'normal', 'color'].includes(k)) g.deleteAttribute(k); return g.index ? g.toNonIndexed() : g; });
    let merged = null; try { merged = mergeGeometries(geos, false); } catch (e) { merged = null; }
    if (!merged) continue;
    const mesh = new THREE.Mesh(merged, leaves[0].material); mesh.name = nm; mesh.userData.glow = leaves[0].userData.glow; mesh.castShadow = mesh.receiveShadow = true;
    for (const m of leaves) { n.remove(m); m.geometry.dispose(); }
    n.add(mesh);
  }
}
export function has(type) { const c = cache.get(type); return !!(c && c.scene); }
export function pending(type) { const c = cache.get(type); return !!(c && !c.scene); }   // 已經在抓（或排隊中）、還沒到；抓失敗的會從 cache 拿掉 → false
export function preload(types = TYPES, mobile = false) {
  return Promise.all(types.filter(t => TYPES.includes(t)).map(t => {
    if (cache.has(t)) return cache.get(t).p;
    const c = { scene: null, p: null }; cache.set(t, c);
    c.p = glbFetchLod(t).then(b => ACP.then(() => loader.parseAsync(b, BASE))).then(g => {
      g.scene.traverse(o => { if (!o.isMesh || !o.material) return; o.castShadow = o.receiveShadow = true; const m = o.material = o.material.clone();   // 每個零件自己一份（發光與否不同）
        if (!m.map && o.geometry.attributes.color) {   // V0.1.27 低多邊形版（委員會標準）：頂點色每面色差、平面著色、不反光；只有 glow 零件（眼、核心、水晶、符文…）發光
          m.vertexColors = true; m.flatShading = true; m.roughness = 0.85; m.metalness = 0; m.envMap = null; m.emissiveMap = null; m.normalMap = null;
          if (o.userData.glow) { const c = o.geometry.attributes.color, avg = new THREE.Color(0, 0, 0); for (let i = 0; i < c.count; i++) avg.r += c.getX(i), avg.g += c.getY(i), avg.b += c.getZ(i); avg.multiplyScalar(1 / Math.max(1, c.count)); m.emissive.copy(avg); m.emissiveIntensity = 1.3; }
          else { m.emissive.setRGB(0, 0, 0); m.emissiveIntensity = 1; }
          m.needsUpdate = true; if (ANIME && !ANIME.HOLD.includes(t)) o.material = ANIME.acMaterial(m, new Map()); return; }   // HOLD＝人形怪物：使用者看圖前不換
        m.envMap = envMap(); m.envMapIntensity = 0.6; if (m.emissiveMap) { m.emissive.setRGB(1, 1, 1); m.emissiveIntensity = 2.2; } if (mobile && m.normalMap) m.normalScale.setScalar(0.8); });
      mergeStatic(g.scene);
      c.scene = g.scene; return true;
    }).catch(e => { console.warn('GLB 模型載入失敗', t, e); cache.delete(t); return false; });
    return c.p;
  }));
}

// 每種怪物的程序動畫：照零件名稱
// 火焰：模型裡名字是 flame_* 的空物件，在這裡長出會動的火（三片交叉面＋雜訊火舌，邊緣俐落、不是一團光；一般混色，亮背景也看得到）
const FLAME_COL = { knight: [0x2a0a55, 0x8a3cff, 0xe9d2ff], lizard: [0x5a1200, 0xff5a10, 0xfff0a0] };
const FLAME_VS = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const FLAME_FS = `uniform float uT; uniform vec3 uA, uB, uC; varying vec2 vUv;
  float h(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
  void main(){ vec2 p = vUv; float y = p.y, x = (p.x - 0.5) * 2.0;
    float f = n(vec2(x * 3.0, y * 4.0 - uT * 3.2)) * 0.6 + n(vec2(x * 7.0, y * 9.0 - uT * 6.0)) * 0.4;
    float w = (1.0 - y) * (0.75 + 0.5 * f) - abs(x) * (0.9 + y);   // 火舌形狀：下寬上尖、邊緣被雜訊切碎
    float a = smoothstep(0.0, 0.06, w); if (a < 0.02) discard;
    float k = smoothstep(0.0, 0.5, w); vec3 c = mix(uA, uB, smoothstep(0.0, 0.18, w)); c = mix(c, uC, smoothstep(0.25, 0.55, w));
    gl_FragColor = vec4(c * (1.2 + 0.8 * k), a); }`;
function addFlames(obj, type, list) {
  const col = FLAME_COL[type] || FLAME_COL.knight;
  obj.traverse(o => { if (!/^flame/.test(o.name) || o.isMesh) return;
    const mat = new THREE.ShaderMaterial({ uniforms: { uT: { value: Math.random() * 10 }, uA: { value: new THREE.Color(col[0]) }, uB: { value: new THREE.Color(col[1]) }, uC: { value: new THREE.Color(col[2]) } }, vertexShader: FLAME_VS, fragmentShader: FLAME_FS, transparent: true, side: THREE.DoubleSide, depthWrite: false });
    const g = new THREE.Group(), pl = new THREE.PlaneGeometry(0.22, 0.34).translate(0, 0.17, 0);
    for (let i = 0; i < 3; i++) { const m = new THREE.Mesh(pl, mat); m.rotation.y = i * Math.PI / 3; m.renderOrder = 3; g.add(m); }
    if (/mouth/.test(o.name)) { g.rotation.x = Math.PI / 2; g.visible = false; }   // 嘴裡的火往前噴（平常藏著）
    o.add(g); list.push({ mat, g, o, up: !/mouth/.test(o.name) }); });
}
const EL_TINT = [0xff5a1a, 0x5ad2ff, 0xb06bff, 0x3ef0b4, 0xd8a24a];   // 鏡面魔像被同元素打時，鏡片染成那個元素色（火用偏橘的紅，不要粉）
// 史萊姆的果凍：半透明、清漆反光、斜看的邊緣比較不透明（菲涅耳）；顏色每隻不同（opts.sc＝[身體, 核心, 其他]）
function jellyMat(col, opacity, tint) {
  const m = new THREE.MeshPhysicalMaterial({ color: col, roughness: 0.3, metalness: 0, transparent: true, opacity, clearcoat: 0.3, clearcoatRoughness: 0.3, envMap: envMap(), envMapIntensity: 0.5, depthWrite: false, flatShading: true });   // 低多邊形：多面寶石狀切面果凍
  m.onBeforeCompile = sh => { sh.uniforms.uTint = { value: tint };
    sh.fragmentShader = 'uniform vec3 uTint;\n' + sh.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n  totalEmissiveRadiance += uTint;')
      .replace('#include <opaque_fragment>', '{ float fr = pow(1.0 - clamp(abs(dot(normalize(normal), normalize(vViewPosition))), 0.0, 1.0), 2.0); diffuseColor.a = mix(diffuseColor.a, 1.0, fr * 0.8); }\n#include <opaque_fragment>'); };
  m.customProgramCacheKey = () => 'glbmon-jelly'; return m;
}
const ANIM = {
  eboss(P, s, t, dt) {   // 浮在符文圈上方：上下飄、手臂（浮空岩石）慢慢繞、碎片繞身轉、符文圈反向轉
    if (P.body) { P.body.position.y = P.body0.y + Math.sin(t * 1.6) * 0.06; P.body.rotation.y = Math.sin(t * 0.5) * 0.1; }
    if (P.armL) { P.armL.position.y = Math.sin(t * 2.1) * 0.05; P.armL.rotation.x = Math.sin(t * 1.2) * 0.15 - (s.attack || 0) * 0.8; }
    if (P.armR) { P.armR.position.y = Math.sin(t * 2.1 + 1.5) * 0.05; P.armR.rotation.x = Math.sin(t * 1.2 + 1) * 0.15 - (s.attack || 0) * 0.8; }
    if (P.orbit) P.orbit.rotation.y += dt * 1.4;
    if (P.ring) P.ring.rotation.y -= dt * 0.5;
    if (P.coreG) P.coreG.rotation.y += dt * 0.8;
  },
  slime(P, s, t, dt) {   // 跳：拉長→落地壓扁再回彈；眨眼；裡面的核心慢慢轉
    const h = s.hop || 0, land = P.land = Math.max(0, (P.land || 0) - dt * 4, (P.h0 > 0.15 && h < 0.08) ? 1 : 0); P.h0 = h;
    const sy = 1 + 0.28 * h - 0.22 * land * Math.cos(land * 8) * land, sxz = 1 - 0.12 * h + 0.16 * land * land;
    if (P.body) { P.body.scale.set(sxz, sy, sxz); P.body.position.y = P.body0.y - (1 - sy) * 0.77; }
    if (P.core) { P.core.rotation.y += dt * 0.6; P.core.rotation.x += dt * 0.25; }
    P.blinkT = (P.blinkT ?? 2 + Math.random() * 3) - dt; const bl = P.blinkT < 0.15 ? 0.1 : 1 - land * 0.5; if (P.blinkT < 0) P.blinkT = 2 + Math.random() * 3;
    for (const e of P.eyes) e.scale.y = e.userData.sy0 * bl;
  },
  boss(P, s, t, dt) { ANIM.slime(P, s, t, dt); if (P.crown) P.crown.rotation.z = Math.sin(t * 1.3) * 0.05; },
  fairy(P, s, t, dt) {   // 浮在空中上下飄、翅膀高速振動（前後翅錯開）；attack＝法杖往前一指；special＝法杖高舉、光球變大
    const sp = P.cast = (P.cast || 0) + ((s.special || 0) - (P.cast || 0)) * Math.min(1, dt * 8), a = s.attack || 0;
    if (P.body) { P.body.position.y = P.body0.y + Math.sin(t * 2.2) * 0.05; P.body.rotation.z = Math.sin(t * 1.3) * 0.06; }
    const f = Math.sin(t * 38);
    if (P.wfL) P.wfL.rotation.y = f * 0.45; if (P.wfR) P.wfR.rotation.y = -f * 0.45;
    if (P.wbL) P.wbL.rotation.y = -f * 0.4; if (P.wbR) P.wbR.rotation.y = f * 0.4;
    if (P.armR) P.armR.rotation.x = -sp * 2.2 - Math.sin(a * Math.PI) * 1.2;
    if (P.orb) P.orb.scale.setScalar(1 + sp * 1.2 + Math.sin(t * 5) * 0.08);
    if (P.head) P.head.rotation.y = Math.sin(t * 0.9) * 0.25;
  },
  mimic(P, s, t, dt) {   // 不動時裝成普通寶箱（腳縮起來、蓋子關著，偶爾掀一條縫偷看）；special＝張嘴程度；moving＝伸腳快跑（逃）；attack＝咬一下
    const run = P.run = (P.run || 0) + ((s.moving || s.attack || s.special ? 1 : 0) - (P.run || 0)) * Math.min(1, dt * 5);
    const peek = s.moving || s.special || s.attack ? 0 : Math.max(0, Math.sin(t * 0.7) - 0.85) * 2.5;
    const open = Math.max(s.special || 0, Math.sin((s.attack || 0) * Math.PI), peek * 0.4, s.moving ? 0.25 + 0.15 * Math.sin(t * 9) : 0);
    if (P.lid) P.lid.rotation.x = -open * 1.0;
    if (P.tongue) { P.tongue.rotation.x = -open * 0.5 + Math.sin(t * 6) * 0.08 * open; P.tongue.scale.y = 0.6 + open * 0.8; }
    P.leg.forEach((l, i) => { l.scale.setScalar(0.05 + 0.95 * run); l.rotation.x = s.moving ? Math.sin(t * 16 + i * 1.6) * 0.6 : 0; });
    if (P.body) { P.body.position.y = P.body0.y - 0.17 * (1 - run) + (s.moving ? Math.abs(Math.sin(t * 16)) * 0.03 : 0); P.body.rotation.z = s.moving ? Math.sin(t * 16) * 0.06 : 0; }
  },
  mirror(P, s, t, dt) {   // 沉重步伐；attack＝右拳重擊；special＝雙臂交叉護在身前（鏡片朝前）
    const w = s.moving ? Math.sin(t * 3.6) : 0, a = s.attack || 0, sp = P.guard = (P.guard || 0) + ((s.special || 0) - (P.guard || 0)) * Math.min(1, dt * 8);
    if (P.legL) P.legL.rotation.x = w * 0.3; if (P.legR) P.legR.rotation.x = -w * 0.3;
    if (P.armL) { P.armL.rotation.x = -w * 0.2 - sp * 1.3; P.armL.rotation.y = sp * 0.7; }
    if (P.armR) { P.armR.rotation.x = w * 0.2 - sp * 1.3 - (a > 0 ? Math.sin(a * Math.PI) * 1.6 : 0); P.armR.rotation.y = -sp * 0.7; }
    if (P.body) { P.body.rotation.y = w * 0.05 - a * 0.25; P.body.position.y = P.body0.y + Math.abs(w) * 0.03; }
    if (P.head) P.head.rotation.y = Math.sin(t * 0.6) * 0.2;
  },
  mole(P, s, t, dt) {   // 搖搖晃晃地走；attack＝兩隻爪往下撓；special＝鑽地（往下沉、往前傾，土堆冒出來；≥0.97 只剩土堆）
    const w = s.moving ? Math.sin(t * 7) : 0, a = s.attack || 0, sp = s.special || 0;
    if (P.legL) P.legL.rotation.x = w * 0.4; if (P.legR) P.legR.rotation.x = -w * 0.4;
    if (P.armL) P.armL.rotation.x = -w * 0.3 - Math.sin(a * Math.PI) * 1.1; if (P.armR) P.armR.rotation.x = w * 0.3 - Math.sin(a * Math.PI) * 1.1;
    if (P.body) { P.body.rotation.z = w * 0.08; P.body.rotation.x = sp * 0.5; P.body.position.y = P.body0.y - sp * 1.05; P.body.visible = sp < 0.97; }
    if (P.jaw) P.jaw.rotation.x = Math.max(0, Math.sin(t * 2.1)) * 0.15 + a * 0.3;
    if (P.mound) { P.mound.visible = sp > 0.05; P.mound.scale.setScalar(0.4 + 0.6 * Math.min(1, sp * 1.5)); P.mound.rotation.y = t * 0.3; }
  },
  lizard(P, s, t, dt, F) {   // 爬行（對角腳一起動、身體扭）；尾巴一節節甩；attack＝撲咬張嘴；special＝張嘴吐火（火從嘴裡噴出、長度跟 special）
    const w = s.moving ? Math.sin(t * 8) : 0, a = s.attack || 0, sp = s.special || 0;
    P.leg.forEach((l, i) => { l.rotation.x = (i === 0 || i === 3 ? 1 : -1) * w * 0.5; });
    if (P.body) { P.body.rotation.y = w * 0.12; P.body.position.z = P.body0.z + Math.sin(a * Math.PI) * 0.25; }
    P.tails.forEach((tl, i) => { tl.rotation.y = Math.sin(t * 3 - i * 0.7) * (0.12 + 0.03 * i) - w * 0.08; });
    if (P.neck) P.neck.rotation.x = -Math.sin(a * Math.PI) * 0.2 - sp * 0.15;
    if (P.jaw) P.jaw.rotation.x = Math.max(Math.sin(a * Math.PI), sp) * 0.6;
    for (const f of F) if (/mouth/.test(f.o.name)) { const k = sp; f.g.visible = k > 0.05; f.g.scale.set(1 + k, 1 + 3.5 * k, 1 + k); }
  },
  crow(P, s, t, dt) {   // 拍翅＋滑翔交替；special＝俯衝（收翅、頭朝下、往下掉）；attack＝爪子往前抓
    const sp = P.dive = (P.dive || 0) + ((s.special || 0) - (P.dive || 0)) * Math.min(1, dt * 8), glide = 0.5 + 0.5 * Math.sin(t * 0.9);
    const f = Math.sin(t * 11) * (1 - sp) * (glide > 0.75 ? 0.25 : 1), g = Math.sin(t * 11 - 0.8) * (1 - sp);
    if (P.wingL) P.wingL.rotation.z = -f * 0.7 - sp * 0.9; if (P.wingR) P.wingR.rotation.z = f * 0.7 + sp * 0.9;
    if (P.tipL) P.tipL.rotation.z = -g * 0.5 - sp * 0.8; if (P.tipR) P.tipR.rotation.z = g * 0.5 + sp * 0.8;
    if (P.body) { P.body.rotation.x = sp * 0.9 - (s.attack || 0) * 0.4; P.body.position.y = P.body0.y - f * 0.04 - sp * 0.8; }
    if (P.head) P.head.rotation.x = Math.sin(t * 2.7) * 0.15;
    if (P.tail) P.tail.rotation.x = Math.sin(t * 3.1) * 0.15;
  },
  knight(P, s, t, dt) {   // 走路擺手腳；attack＝右手舉劍砍下；special＝左手舉盾擋在胸前
    const w = s.moving ? Math.sin(t * 6) : 0, a = s.attack || 0, sp = s.special || 0;
    if (P.legL) P.legL.rotation.x = w * 0.45; if (P.legR) P.legR.rotation.x = -w * 0.45;
    if (P.shinL) P.shinL.rotation.x = KNEE * Math.max(0, -w) * 0.5; if (P.shinR) P.shinR.rotation.x = KNEE * Math.max(0, w) * 0.5;   // 解剖修正：膝往後彎（?anat=0＝舊公式）
    if (P.armR) P.armR.rotation.x = -w * 0.25 + (a > 0 ? (a < 0.4 ? -2.4 * a / 0.4 : -2.4 + 3.2 * (a - 0.4) / 0.6) : 0);
    if (P.armL) { const k = P.shieldK = (P.shieldK || 0) + (sp - (P.shieldK || 0)) * Math.min(1, dt * 10); P.armL.rotation.x = w * 0.25 - k * 1.2; P.armL.rotation.z = k * 0.5; }
    if (P.body) { P.body.rotation.y = Math.sin(t * 6) * (s.moving ? 0.06 : 0) - a * 0.3; P.body.position.y = P.body0.y + Math.abs(w) * 0.02; }
    if (P.head) P.head.rotation.y = Math.sin(t * 0.8) * 0.12;
  },
  skeleton(P, s, t, dt) {   // V0.1.28 骷髏士兵：骨頭鬆鬆的快步（手腳擺幅大、頭晃）；attack＝右手舉劍砍下
    const w = s.moving ? Math.sin(t * 9) : 0, a = s.attack || 0;
    const la = ANAT ? 0.5 : 0.6;   // 解剖修正：髖伸展 ≤30°（?anat=0＝舊的 0.6）
    if (P.legL) P.legL.rotation.x = w * la; if (P.legR) P.legR.rotation.x = -w * la;
    if (P.shinL) P.shinL.rotation.x = KNEE * Math.max(0, -w) * 0.7; if (P.shinR) P.shinR.rotation.x = KNEE * Math.max(0, w) * 0.7;   // 解剖修正：膝往後彎（?anat=0＝舊公式）
    if (P.armR) P.armR.rotation.x = -w * 0.4 + (a > 0 ? (a < 0.4 ? -2.2 * a / 0.4 : -2.2 + 3.0 * (a - 0.4) / 0.6) : 0);
    if (P.armL) P.armL.rotation.x = w * 0.4;
    if (P.body) { P.body.rotation.y = w * 0.1 - a * 0.3; P.body.rotation.z = Math.sin(t * 4.5) * 0.04; P.body.position.y = P.body0.y + Math.abs(w) * 0.025; }
    if (P.head) { P.head.rotation.y = Math.sin(t * 1.7) * 0.2; P.head.rotation.z = Math.sin(t * 5.3) * 0.06; }
  },
  jiangshi(P, s, t, dt) {   // V0.1.28 中式殭屍：雙手平舉不擺；hop（0～1 跳躍相位）＝起跳前蹲、空中伸直；rage（符被打掉）＝符消失、身體發抖、頭亂甩；attack＝雙手往下抓
    const h = s.hop || 0, a = s.attack || 0, r = s.rage ? 1 : 0, up = Math.sin(h * Math.PI);
    if (P.talisman) P.talisman.visible = !r;
    if (P.talisman && !r) P.talisman.rotation.x = -0.1 + up * 0.5 + Math.sin(t * 2.3) * 0.04;   // 跳的時候符紙被風掀起
    if (P.body) { P.body.position.y = P.body0.y - (h > 0 && h < 0.15 ? 0.04 : 0) + (r ? Math.sin(t * 40) * 0.006 : 0); P.body.rotation.x = -up * 0.08 + a * 0.25; P.body.rotation.z = r ? Math.sin(t * 17) * 0.03 : 0; }
    if (P.armL) P.armL.rotation.x = -up * 0.15 - Math.sin(a * Math.PI) * 0.7; if (P.armR) P.armR.rotation.x = -up * 0.15 - Math.sin(a * Math.PI) * 0.7;
    if (P.head) { P.head.rotation.z = r ? Math.sin(t * 9) * 0.18 : Math.sin(t * 0.9) * 0.04; P.head.rotation.x = r ? Math.sin(t * 13) * 0.08 : 0; }
  },
  bat(P, s, t) {   // 拍翅：內段先動、翼尖晚一拍；往下拍時身體被抬起
    const ph = s.flap != null ? s.flap : t * 14, f = Math.sin(ph), g = Math.sin(ph - 0.7);
    if (P.wingL) P.wingL.rotation.z = -f * 0.75; if (P.wingR) P.wingR.rotation.z = f * 0.75;
    if (P.tipL) P.tipL.rotation.z = -g * 0.55 - 0.1; if (P.tipR) P.tipR.rotation.z = g * 0.55 + 0.1;
    if (P.body) P.body.position.y = P.body0.y - f * 0.06;
    if (P.head) P.head.rotation.x = Math.sin(t * 2.3) * 0.08;
  },
  golem(P, s, t, dt) {   // 沉重的步伐：左右腳交替、手臂反向擺、身體左右晃；發光的眼睛、符文在 tint 之外由貼圖自發光
    const w = s.moving ? Math.sin(t * 4.2) : 0;
    if (P.legL) P.legL.rotation.x = w * 0.35; if (P.legR) P.legR.rotation.x = -w * 0.35;
    if (P.armL) P.armL.rotation.x = -w * 0.3 + Math.sin(t * 1.3) * 0.04; if (P.armR) P.armR.rotation.x = w * 0.3 + Math.sin(t * 1.3 + 1) * 0.04;
    if (P.body) { P.body.rotation.z = w * 0.05; P.body.position.y = P.body0.y + Math.abs(w) * 0.03; P.body.rotation.x = Math.sin(t * 1.1) * 0.02; }
    if (P.head) P.head.rotation.y = Math.sin(t * 0.7) * 0.15;
  },
  icehog(P, s, t, dt) {   // 小碎步、頭點點、被打或發怒時冰刺豎起
    const w = s.moving ? Math.sin(t * 14 * Math.max(0.6, s.speed || 1)) : 0;
    P.leg.forEach((l, i) => { l.rotation.x = (i === 0 || i === 3 ? 1 : -1) * w * 0.55; });   // 對角的兩隻腳一起動
    if (P.head) { P.head.rotation.x = Math.sin(t * 3) * 0.06 + (s.attack || 0) * 0.35; P.head.position.y = P.head0.y + Math.abs(w) * 0.004; }
    if (P.body) { P.body.position.y = P.body0.y + Math.abs(w) * 0.008 + Math.sin(t * 2.2) * 0.002; P.body.position.z = P.body0.z + (s.attack || 0) * 0.06; }
    if (P.spikes) { const k = 1 + 0.35 * Math.max(s.special || 0, s.hurt || 0); P.spikes.scale.setScalar(P.spikes.scale.x + (k - P.spikes.scale.x) * Math.min(1, dt * 12)); }
  },
};

// V0.3.37 效能（docs/experiments/forest_draw/REPORT.md）：同一隻怪物裡「設定完全一樣」的零件共用同一份材質。
//   為什麼：每個零件原本各自 clone 一份材質（一隻怪 7～27 份）。three.js 每換一份材質就要把整組資料重送給顯示卡（5 盞燈、霧、顏色、漸層圖…），
//     森林 8～11 隻怪就是 50～115 次，佔「畫森林那一輪」CPU 時間的一半以上；同一份材質連續畫的時候只需要送每個零件自己的位置矩陣。
//   怎麼做：上面所有個別調整（鏡片、翅膜、水晶、史萊姆的核心／眉毛／果凍…）都做完之後，把材質的每一個設定值串成一個字串來比，一模一樣的才合併成一份，
//     多出來的 dispose。發光的零件（眼睛、核心、符文）設定不一樣 → 照舊各自一份。15 種怪物合計 198 份 → 55～65 份。
//   畫面：tests/monshare-test.js 同一格改前／改後比像素——低／中畫質 0 差異；高／極高 1200×640 裡 2 個像素不一樣
//     （同一份材質的零件改成由近到遠畫，接縫處深度剛好一樣的像素換了誰蓋誰），肉眼看不出來。
//   限制：合併之後，改某一個零件的 material 會連同設定一樣的其他零件一起變（setFlash／setTint 本來就是整隻一起改，不受影響）。
//     以後要單獨改某個零件，請先 o.material = o.material.clone()。網址加 ?monshare=0 可以關掉（對照用）。
const MON_SHARE = (() => { try { return new URLSearchParams(location.search).get('monshare') !== '0'; } catch (e) { return true; } })();
export const matSig = m => { const a = [m.type, typeof m.customProgramCacheKey === 'function' ? m.customProgramCacheKey() : ''];   // 著色器改寫（受擊染色／果凍）不一樣的也不能合併
  for (const k in m) { if (k === 'uuid' || k === 'name' || k === 'version' || k === 'userData') continue; const v = m[k];
    if (typeof v === 'function') continue;
    if (v === null || typeof v !== 'object') a.push(k + '=' + v);
    else if (v.isColor) a.push(k + '=c' + v.r + ',' + v.g + ',' + v.b);
    else if (v.isTexture) a.push(k + '=t' + v.uuid);
    else if (v.isVector2) a.push(k + '=v' + v.x + ',' + v.y);
    else if (v.isEuler) a.push(k + '=e' + v.x + ',' + v.y + ',' + v.z);
    else { let j; try { j = JSON.stringify(v); } catch (e) { j = null; } if (j == null) return null; a.push(k + '=' + j); } }   // 看不懂的設定值 → 這份材質不參加合併（保守）
  return a.join('|'); };
export function shareMats(meshes, mats, force) {
  if (!MON_SHARE && !force) return;   // force：tests/monshare-test.js 用（?monshare=0 載入後再手動合併，同一格前後比像素）
  const first = new Map(), drop = new Set();
  for (const o of meshes) { const m = o.material; if (!m || Array.isArray(m)) continue; const s = matSig(m); if (s == null) continue; const f = first.get(s);
    if (!f) first.set(s, m); else if (f !== m) { o.material = f; drop.add(m); } }
  for (const o of meshes) drop.delete(o.material);   // 還有零件在用的不能丟
  for (const m of drop) { m.dispose(); const i = mats.indexOf(m); if (i >= 0) mats.splice(i, 1); }
}

export function createMonster(type, opts = {}) {
  const c = cache.get(type); if (!c || !c.scene) throw new Error('GLB 還沒載入：' + type);
  const obj = c.scene.clone(true), tint = new THREE.Color(0, 0, 0), mats = [], bodyMeshes = [];
  const flash = { value: 0 };
  obj.traverse(o => {
    if (!o.isMesh) return;
    o.material = o.material.clone(); mats.push(o.material); bodyMeshes.push(o);
    if (/^mirror_/.test(o.name)) { if (o.material.isMeshToonMaterial) { const t = o.material; o.material = new THREE.MeshStandardMaterial({ color: t.color, vertexColors: t.vertexColors, emissive: t.emissive, emissiveIntensity: t.emissiveIntensity }); o.material.flatShading = true; mats[mats.length - 1] = o.material; }   /* 動漫 C：鏡片要反射（toon 沒有 envMap，會讓 three.js 報錯）→ 鏡片維持 Standard */
      o.material.envMap = envMap(); o.material.metalness = 1; o.material.roughness = 0.12; o.material.envMapIntensity = 1.4; o.userData.mirror = true; }
    if (/^seam_/.test(o.name)) o.userData.seam = true;
    if (/^wingm_/.test(o.name)) { const m = o.material; m.transparent = true; m.opacity = 0.45; m.side = THREE.DoubleSide; m.depthWrite = false; m.metalness = 0.3; m.roughness = 0.15; m.envMapIntensity = 1.6; o.renderOrder = 2; }
    o.material.onBeforeCompile = sh => { sh.uniforms.uTint = { value: tint }; sh.fragmentShader = 'uniform vec3 uTint;\n' + sh.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n  totalEmissiveRadiance += uTint;\n  { float rim = pow(1.0 - clamp(abs(dot(normalize(normal), normalize(vViewPosition))), 0.0, 1.0), 2.5); float far = smoothstep(4.0, 15.0, length(vViewPosition)); totalEmissiveRadiance += vec3(0.20, 0.14, 0.11) * rim * (1.0 + 1.6 * far) + vec3(0.025, 0.022, 0.03) * far; }'); };   // 黃昏逆光的淡邊緣光：暗怪在暗地面也分得出剪影（委員會 A §5-S2；不是白色描邊）
    o.material.customProgramCacheKey = () => 'glbmon-tint-rim';
  });
  // Blender 物件名稱全域唯一 → 第二隻怪物的 body 會變 body.001（three.js 讀進來變 body001）；去掉結尾 3 位數再比對
  const byName = new Map(); obj.traverse(o => { const k = o.name.replace(/\d{3}$/, ''); if (!byName.has(k)) byName.set(k, o); });
  const find = n => byName.get(n) || null;
  const P = { orbit: find('orbit'), ring: find('runering'), coreG: type === 'eboss' ? find('core') : null, core: find('core'), crown: find('crown'), eyes: [], wfL: find('wingf_l'), wfR: find('wingf_r'), wbL: find('wingb_l'), wbR: find('wingb_r'), orb: find('orb'), lid: find('lid'), tongue: find('tongue'), mound: find('mound'), tails: [0, 1, 2, 3, 4, 5].map(i => find('tail' + i)).filter(Boolean), neck: find('neck'), jaw: find('jaw'), tail: find('tail'), body: find('body'), head: find('head'), spikes: find('spikes'), leg: [0, 1, 2, 3].map(i => find('leg_' + i)).filter(Boolean), legL: find('leg_l'), legR: find('leg_r'), armL: find('arm_l'), armR: find('arm_r'), shinL: find('shin_l'), shinR: find('shin_r'), wingL: find('wing_l'), wingR: find('wing_r'), tipL: find('wingtip_l'), tipR: find('wingtip_r'), talisman: find('talisman') };
  if (P.body) P.body0 = P.body.position.clone(); if (P.head) P.head0 = P.head.position.clone();
  if (type === 'eboss') {   // 水晶、符文圈：依屬性上色、發光（烘焙的是白色）
    const ec = new THREE.Color(opts.col ?? 0xff5a1a);
    obj.traverse(o => { if (!o.isMesh) return; const n = o.name.replace(/\d{3}$/, '');
      if (/^crys_/.test(n)) { o.material.color.copy(ec).multiplyScalar(0.8); o.material.emissive.copy(ec); o.material.emissiveIntensity = 1.4; o.material.roughness = 0.12; o.material.metalness = 0.2; }
      if (n === 'runering') { o.material.color.copy(ec); o.material.emissive.copy(ec); o.material.emissiveIntensity = 1.6; o.material.transparent = true; o.material.opacity = 0.85; o.material.depthWrite = false; o.material.side = THREE.DoubleSide; }
    });
  }
  if (type === 'slime' || type === 'boss') {   // 果凍材質（依顏色）、眼睛（眨眼用）
    const sc = opts.sc || (type === 'boss' ? [0x6e0f1c, 0xff3a2a, 0xf2f2f4] : [0x1c1b22, 0xff8a1e, 0xf0f0f0]), body = new THREE.Color(sc[0]);
    obj.traverse(o => { if (!o.isMesh) return; const n = o.name.replace(/\d{3}$/, '');
      if (n === 'jelly') { o.material.dispose(); o.material = jellyMat(body, 0.8, tint); mats.push(o.material); o.renderOrder = 4; }
      else if (n === 'inner') { o.material.dispose(); o.material = jellyMat(body.clone().multiplyScalar(0.55), 0.85, tint); mats.push(o.material); o.renderOrder = 3; }
      else if (/^brow/.test(n)) { o.material.color.copy(body).multiplyScalar(0.45); o.material.map = null; }
      else if (n === 'core') { o.material.vertexColors = false; o.material.color.set(sc[1]); o.material.emissive.set(sc[1]); o.material.emissiveMap = null; o.material.emissiveIntensity = sc[0] === 0x1c1b22 || type === 'boss' ? 1.2 : 0.25; }
      else if (/^(eye|iris|glint)_/.test(n)) { o.userData.sy0 = o.scale.y; P.eyes.push(o); }
      else if (n === 'mouth') o.material.emissiveIntensity = type === 'boss' ? 0.5 : 0.2;   // 嘴裡只微微透紅，不要整片發亮
    });
  }
  shareMats(bodyMeshes, mats);
  obj.scale.setScalar(opts.scale || 1);
  const flames = []; addFlames(obj, type, flames);
  let t = Math.random() * 10, shake = 0; const base = obj.position.clone();
  const anim = ANIM[type] || (() => {});
  return {
    obj, type, tint, body: { emissive: tint }, bodyMeshes,
    update(dt, s = {}) {
      dt = Math.min(dt || 0, 0.1); t += dt; anim(P, s, t, dt, flames);
      for (const f of flames) { f.mat.uniforms.uT.value += dt; if (f.up) { f.o.getWorldQuaternion(_q); f.g.quaternion.copy(_q.invert()); } }   // 火一直朝上（不跟著身體歪）
      shake = Math.max(0, shake - dt * 6, s.hurt || 0); obj.position.x = base.x + (shake > 0 ? Math.sin(t * 80) * 0.012 * shake : 0);
    },
    setFlash(k) { tint.setScalar(Math.max(0, Math.min(1, k)) * 0.9); },
    setTint(el) {   // 鏡面魔像：鏡片、板縫染成元素色（-1 恢復）
      for (const o of bodyMeshes) {
        if (o.userData.mirror) { o.material.color.set(el >= 0 ? EL_TINT[el] : 0xffffff); o.material.emissive.set(el >= 0 ? EL_TINT[el] : 0x000000); o.material.emissiveIntensity = el >= 0 ? 0.35 : 0; }
        if (o.userData.seam) o.material.emissive.set(el >= 0 ? EL_TINT[el] : 0xffffff);
      } },
    dispose() { for (const m of mats) m.dispose(); for (const f of flames) f.mat.dispose(); },
  };
}
