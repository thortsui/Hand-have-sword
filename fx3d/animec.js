// fx3d/animec.js — 畫質「低」「中」的動漫風格 C（低多邊形＋漸層平塗）執行期（2026-12-14）
// 使用者：「最低的 動漫風格的場景要整個按照動漫風格重建」，選 C（assets/concept/anime-v1/C_street.jpg）：三角面看得出來、不用貼圖、不用描邊、頂點色。
// 模型由 assets/models/src_lod/make_anime_c.py 產生（<名稱>_ac_l／_ac_m.glb：沒有法線、沒有 UV、顏色在 COLOR_0；材質 ac_ground／ac_wall／ac_plant／ac_main(_ds)）。
// 這裡做三件事（只在低／中呼叫；高／極高完全不經過這個檔）：
//   toonize(root, opt)：Standard 材質 → MeshToonMaterial＋頂點色＋平面著色（每個三角形一個平面光影＝看得出三角面）。
//     色階跟人物 M_toon 同一種做法（fx3d/chars.js：三階 90/175/255），場景用柔一點的 110/185/255，人物站在街上不會比背景還平。
//     MeshToonMaterial 文件上沒有 flatShading，但 three.js 編著色器時讀的是 material.flatShading（WebGLPrograms），toon 的片段著色器有
//     normal_fragment_begin（FLAT_SHADED 用 dFdx/dFdy 算面法線）→ 直接設 flatShading = true 就有效；_ac_ 模型沒有法線也不會黑（開場 V0.3.10 全黑的坑）。
//   skyDome(time)：頂點色漸層天空半球（上淡紫 → 粉 → 地平線蜜桃，C_street.jpg 取色），跟著鏡頭、半徑＝鏡頭遠平面 0.9 倍、不吃霧。
//     scene.background 是 null（AR／MR 穿透）時不畫（colorWrite 關），不會蓋掉相機畫面。
//   SKY[time]：天空、霧的顏色（白天＝動漫黃昏、night＝火海、blue＝尾聲深藍）。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

// 2026-12-14 第二版（使用者：「陰影多一點，但是不需要有細微的光影」）：兩階（背光／受光）硬切，不要中間調；
//   物體投下的影子烘在頂點色裡（make_anime_c.py shadow），執行期不開陰影貼圖（每格 0 成本）
export const GRAD = [70, 255];
// 人形怪物（使用者規定：人、人形外觀改動先看圖）：動漫版還沒給使用者看過前，執行期不換材質；看過後把名字拿掉
//   （另外 make_anime_c.py 把它們的 _ac_ 檔輸出到 assets/models/src_lod/work/anime_c/preview/，lods.json 不會挑到）
export const HOLD = [];   // 2026-12-14 使用者看過人形怪物對照圖、選「接進遊戲」→ 清空（原本 knight、skeleton、jiangshi、golem、mirror、eboss、fairy）
export const SKY = {
  // light：toon 的燈光（C_street.jpg 黃昏：暖橘主光、偏紫的陰影）；數字對照參考圖區域平均色調（docs/experiments/ANIME_C.md）
  //   dir＝太陽方向（跟 anime_c_rules.json shadow.sun_dir 一樣，烘的影子才對得上）；背光面靠偏紫的半球光（跟烘的影子色 tint 接近）
  day: { top: 0xa9a4dc, mid: 0xe6b4c4, hor: 0xf8d4aa, fog: 0xf2d2b4, near: 14, far: 85, light: { sky: 0xd8c8f0, gnd: 0x6a5878, hemi: 1.25, sun: 0xffd0a0, sunI: 2.1, dir: [0.4, 0.85, 0.35] } },
  // 森林（C_forest.jpg：淡紫天、蜜桃地平線、紫灰霧）；shadow＝陰影面片的顏色；太陽方向照 forest2 的夕陽（不改，路燈、營火的佈局是照它設計的）
  forest: { top: 0x7d74a8, mid: 0xc49aae, hor: 0xe8b896, fog: 0xcfb0b8, near: 12, far: 72, shadow: 0x2c2240, light: { sky: 0xc8b8e8, gnd: 0x4a3e58, hemi: 1.35, sun: 0xffc890, sunI: 1.8 } },
  night: { top: 0x12081c, mid: 0x3a1010, hor: 0x6a2410, fog: 0x2a0a06, near: 6, far: 32 },
  blue: { top: 0x070c24, mid: 0x14204a, hor: 0x2a3c6e, fog: 0x14204a, near: 10, far: 48 },
};
let _grad = null;
export function gradMap() {
  if (_grad) return _grad;
  _grad = new THREE.DataTexture(new Uint8Array(GRAD), GRAD.length, 1, THREE.RedFormat);
  _grad.minFilter = _grad.magFilter = THREE.NearestFilter; _grad.needsUpdate = true; return _grad;
}
export const isAcRoot = root => { let y = false; root.traverse(o => { if (o.isMesh) for (const m of [].concat(o.material)) if (m && /^ac_/.test(m.name || '')) y = true; }); return y; };

// 粉彩化（跟 make_anime_c.py 同一個公式：往白色 screen）：程式做的物件（地面、烤爐、酒瓶…）沒有經過工具，在這裡補
const pastel = (c, p) => { const s = c.clone().convertLinearToSRGB(); s.r = 1 - (1 - s.r) * (1 - p); s.g = 1 - (1 - s.g) * (1 - p); s.b = 1 - (1 - s.b) * (1 - p); return s.convertSRGBToLinear(); };

// m → 動漫材質（同一個來源材質只換一次）
export function acMaterial(m, made, opt = {}) {
  if (!m || !(m.isMeshStandardMaterial || m.isMeshLambertMaterial || m.isMeshPhongMaterial)) return m;
  if (made.has(m)) return made.get(m);
  const vc = !!m.vertexColors, ac = /^ac_/.test(m.name || '');
  const t = new THREE.MeshToonMaterial({
    color: vc ? m.color.clone() : pastel(m.color, opt.pastel ?? 0.12), vertexColors: vc, gradientMap: gradMap(),
    emissive: m.emissive ? m.emissive.clone() : 0, emissiveIntensity: m.emissiveIntensity ?? 1,
    side: m.side, transparent: m.transparent, opacity: m.opacity, alphaTest: m.alphaTest || 0, fog: m.fog,
    map: ac ? null : (opt.keepMap ? m.map : null),
  });
  t.flatShading = true;   // 見檔頭：toon 也吃 FLAT_SHADED
  t.name = m.name; t.userData = Object.assign({}, m.userData, { animeC: 1 });
  made.set(m, t); return t;
}

// root 底下的網格全部換成動漫材質；skip(o) 回傳 true 的物件（含子孫）不動（人物：已經是 M_toon 動漫版）
export function toonize(root, opt = {}) {
  const made = opt.made || new Map(); let n = 0;
  const walk = o => {
    if (opt.skip && opt.skip(o)) return;
    if ((o.isMesh || o.isInstancedMesh) && !o.isSkinnedMesh && o.material) {
      const before = o.material;
      const op = o.userData.acPastel != null ? Object.assign({}, opt, { pastel: o.userData.acPastel }) : opt;   // 物件自己指定粉彩程度（地面 0.3）
      o.material = Array.isArray(o.material) ? o.material.map(m => acMaterial(m, made, op)) : acMaterial(o.material, made, op);
      if (o.material !== before) n++;
    }
    for (const c of o.children) walk(c);
  };
  walk(root); return n;
}

// 天空半球：單位球（頂點色漸層），每次畫之前搬到鏡頭位置、放大到遠平面 0.9 倍
export function skyDome(time = 'day') {
  const g = new THREE.SphereGeometry(1, 24, 14), P = g.attributes.position, col = new Float32Array(P.count * 3);
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  const mat = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide, fog: false, depthWrite: false, depthTest: false });
  const dome = new THREE.Mesh(g, mat); dome.name = 'acSky'; dome.frustumCulled = false; dome.renderOrder = -1000;
  const a = new THREE.Color();
  dome.setTime = t => {
    const S = SKY[t] || SKY.day, top = new THREE.Color(S.top), mid = new THREE.Color(S.mid), hor = new THREE.Color(S.hor);
    for (let i = 0; i < P.count; i++) {
      const y = P.getY(i);   // -1～1：地平線以下＝地平線色（地面會擋住）
      if (y <= 0) a.copy(hor); else if (y < 0.35) a.copy(hor).lerp(mid, y / 0.35); else a.copy(mid).lerp(top, Math.min(1, (y - 0.35) / 0.55));
      col[i * 3] = a.r; col[i * 3 + 1] = a.g; col[i * 3 + 2] = a.b;
    }
    g.attributes.color.needsUpdate = true; return S;
  };
  dome.onBeforeRender = (r, scene, cam) => {
    mat.colorWrite = !!scene.background;   // AR／MR 穿透（background＝null）不畫
    dome.position.setFromMatrixPosition(cam.matrixWorld); dome.scale.setScalar((cam.far || 100) * 0.9); dome.updateMatrixWorld();   // 天空掛在 town.root（原點、不旋轉）底下
  };
  dome.setTime(time);
  return dome;
}

// 程式做的方塊（BoxGeometry）加紋路：照 size 細分、每一格一個色差（錯縫），存成頂點色（不用貼圖）。
//   kind：'block'＝石塊（列＝高度，錯縫）、'plank'＝直向木板（只切水平方向）。只換幾何、材質改用頂點色；高／極高不呼叫
export function patternize(mesh, kind = 'block', size = 0.6, tones = [1, 0.88, 1.06]) {
  const g0 = mesh.geometry, P0 = g0.parameters; if (!P0 || g0.type !== 'BoxGeometry') return false;
  const sx = Math.max(1, Math.round(P0.width / size)), sy = kind === 'plank' ? 1 : Math.max(1, Math.round(P0.height / (size * 0.6))), sz = Math.max(1, Math.round(P0.depth / size));
  const g = new THREE.BoxGeometry(P0.width, P0.height, P0.depth, sx, sy, sz).toNonIndexed(), P = g.attributes.position, C = new Float32Array(P.count * 3), wp = new THREE.Vector3();
  mesh.updateMatrixWorld(true);
  for (let f = 0; f < P.count; f += 3) {
    wp.set(0, 0, 0); for (let k = 0; k < 3; k++) wp.x += P.getX(f + k) / 3, wp.y += P.getY(f + k) / 3, wp.z += P.getZ(f + k) / 3;
    wp.applyMatrix4(mesh.matrixWorld);
    const row = Math.floor(wp.y / (size * 0.6)), sh = kind === 'block' && row % 2 ? size / 2 : 0, col = Math.floor((wp.x + wp.z + sh) / size);
    const h = Math.abs(Math.sin((kind === 'plank' ? col : row * 31 + col) * 12.9898) * 43758.5453) % 1, t = tones[Math.floor(h * tones.length) % tones.length];
    for (let k = 0; k < 3; k++) C[(f + k) * 3] = C[(f + k) * 3 + 1] = C[(f + k) * 3 + 2] = t;
  }
  g.setAttribute('color', new THREE.BufferAttribute(C, 3)); mesh.geometry = g; g0.dispose();
  const m = mesh.material; if (m && !Array.isArray(m)) { mesh.material = m.clone(); mesh.material.vertexColors = true; mesh.material.map = null; mesh.material.needsUpdate = true; }
  return true;
}
