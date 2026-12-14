// fx3d/scenesoft.js — 背景淡化（地面／牆／植物往霧色收、降飽和、降紋理對比）＋霧先去彩度＋一片一片的草葉（2026-12-14 場景寫實修正）
// 依據：docs/experiments/scene_review/vegetation_ground.md 第 3、5 節；修了什麼、數字見 docs/experiments/scene_review/FIXES_RUNTIME.md
// 用法：
//   import { SOFT, softenMaterial, setAir, bgGroupOf, grassClumpGeo, grassCardTex, grassMaterial } from './scenesoft.js?v=…'
//   SOFT：所有可調數字集中在這裡（改數字後呼叫 refreshSoft() 就會套到已經補丁過的材質）
//   softenMaterial(mat, preset, group)：preset＝'story'（劇情白天街道）／'title'（開始畫面），group＝'ground'｜'wall'｜'plant'；重點物件不要呼叫
//   setAir(preset, color)：空氣色（＝該場景的霧色；劇情換時段時跟著換）
//   霧去彩度：載入這個檔就會改 THREE.ShaderChunk.fog_fragment（先去彩度、再變霧色＝真實空氣透視的順序）；SOFT.fogDesat＝0 就跟原本一樣
// 低畫質（detail 0）規則（使用者 2026-12-14）：程式產生的物件不貼貼圖，用每類材質一個代表色；草葉低畫質只有頂點色漸層、沒有卡片貼圖
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

// ==================== 可調數字（全部集中在這裡）====================
export const SOFT = {
  fogDesat: 0.5,   // 霧：遠處先去掉這麼多彩度（× 霧的比例），再混霧色
  // sat＝飽和度倍數、con＝紋理對比倍數（貼圖圍繞平均色縮放）、mix＝往空氣色混的比例、nor＝法線強度倍數、
  // dist＝距離淡化最多再混多少（只給地面）、d0／d1＝距離淡化從幾公尺開始、到幾公尺到頂
  story: {
    ground: { sat: 0.62, con: 0.70, mix: 0.22, nor: 0.6, dist: 0.25, d0: 4, d1: 30 },
    wall:   { sat: 0.75, con: 0.80, mix: 0.15, nor: 0.8, dist: 0, d0: 4, d1: 30 },
    plant:  { sat: 0.70, con: 0.75, mix: 0.15, nor: 0.7, dist: 0, d0: 4, d1: 30 },
    fog: { near: 12, far: 80 },   // 白天霧：原本 18～70
  },
  // 2026-12-14 動漫風格 C（畫質低／中，town.js 的 ANIME 分支）：烘進頂點色的硬邊影子要看得出來（使用者：「陰影也是需要有呈現出來的」）
  //   → 往空氣色混得少很多（story 的 ground mix 0.22＋距離 0.25 會把影子跟受光面的差距壓掉一半）；背景淡化保留：去彩度＋遠處淡化
  anime: {
    ground: { sat: 0.85, con: 1, mix: 0.05, nor: 1, dist: 0.18, d0: 10, d1: 45 },
    wall:   { sat: 0.90, con: 1, mix: 0.04, nor: 1, dist: 0, d0: 4, d1: 30 },
    plant:  { sat: 0.90, con: 1, mix: 0.04, nor: 1, dist: 0, d0: 4, d1: 30 },
  },
  title: {
    ground: { sat: 0.72, con: 0.55, mix: 0.12, nor: 0.6, dist: 0.25, d0: 4, d1: 30 },
    wall:   { sat: 0.80, con: 0.70, mix: 0.12, nor: 0.8, dist: 0, d0: 4, d1: 30 },
    plant:  { sat: 0.70, con: 0.75, mix: 0.12, nor: 0.7, dist: 0, d0: 4, d1: 30 },
  },
  // 防止「淡兩次」：另一位實作者會直接把 street 貼圖的飽和度／對比調低。執行期量貼圖目前的紋理對比、飽和度（32×32 縮圖），
  //   跟 REF（2026-12-14 未淡化的原貼圖量到的值）比：貼圖已經淡了多少，執行期就少淡多少 → 最後的總效果＝上面的 sat／con，不會乘兩次
  adaptive: true,
  REF: {},   // { 貼圖名: [亮度標準差, 平均飽和度] }，見下面 REF_TEX
  forest: {
    groundMul: 1.38, groundGray: 0.25,          // 地面頂點色最後乘數（原 1.3）、往灰混（去彩度）
    groundJit: [0.06, 0.06, 0.06, 0.08],        // 每面明度亂數（原 ±11%），依畫質 低／中／高／極高
    fill: { color: 0xb8c4e0, intensity: 0.55, elev: 0.18 },   // 重點補光：從玩家背後（+z）低角度打過來 → 直立的人物／怪物正面亮、平的地面只亮一點點（森林的問題是重點太暗）
  },
  grass: {
    // 森林草葉：葉片幾何區半徑 R1、卡片區 R1～R2、更遠只留地面顏色；clumps＝叢數、blades＝每叢片數、segs＝每片段數（三角形＝2×segs−1）
    levels: [
      { R1: 10, R2: 0, clumps: 500, blades: 8, segs: 1, kinds: 2, cards: 0, wRoot: 0.022 },
      { R1: 12, R2: 20, clumps: 900, blades: 12, segs: 2, kinds: 4, cards: 200, wRoot: 0.016, tex: 256 },
      { R1: 15, R2: 25, clumps: 1600, blades: 20, segs: 3, kinds: 4, cards: 500, wRoot: 0.015, tex: 512 },
      { R1: 18, R2: 35, clumps: 2600, blades: 30, segs: 4, kinds: 4, cards: 1000, wRoot: 0.014, tex: 512 },
    ],
    rootMul: 0.45, tipMul: 1.15, tipYellow: 0.12, tipFog: 0.15, dry: 0.15, trans: 0.4, wind: 0.06,
    // 街道雜草（牆腳、路緣、石縫）：每級叢數、每叢片數；'auto'＝street.glb 裡已經有草（名稱含 weed／grass／moss）就不加，避免重複
    street: { on: 'auto', clumps: [240, 480, 800, 1200], blades: [4, 6, 7, 8], segs: [1, 2, 2, 2] },
  },
};
// 2026-12-14 原貼圖（git HEAD 的 street.glb）用跟執行期同一個方法量的值：[亮度標準差（sRGB 0～1）, 平均飽和度（HSV S）]
const REF_TEX = { cobble_col: [0.2046, 0.1033], stonewall_col: [0.1794, 0.0983], dirt_col: [0.17, 0.2336], plaster_col: [0.0653, 0.0693], slate_col: [0.1738, 0.0509], brick_col: [0.1774, 0.2875], leaves_col: [0.2124, 0.2157], plank_col: [0.1246, 0.1312], darkwood_col: [0.1439, 0.1956] };
// V0.3.10 整合（street 實作者 docs/experiments/scene_review/FIXES.md 第 3 節）：新 street.glb 換了一批貼圖，加入它們的基準（新貼圖自己量到的值 → 執行期照表淡化，不補償）。
//   stonewall／dirt／plaster 沿用舊名、貼圖本身已經被調淡（新值 0.1069／0.0876／0.0562）：這裡「刻意保留上面 HEAD 原貼圖的值」，
//   執行期量到比基準低 → 自動少淡（adaptive），兩邊疊起來才不會淡兩次；改成新值的話等於當作沒淡過、會再淡一次。
//   cobble_col 新檔已經沒有（換成 setts／flags），留著不影響（沒有這張貼圖就用不到）。
Object.assign(REF_TEX, {
  setts_col: [0.0591, 0.0844], flags_col: [0.0368, 0.1256], granite_col: [0.0100, 0.0127], citywall_col: [0.0485, 0.0377],
  ashlar_col: [0.0286, 0.2048], limestone_col: [0.0069, 0.0977], stepstone_col: [0.0095, 0.0176], claytile_col: [0.0644, 0.6513],
  ovenbrick_col: [0.0980, 0.5168], grain_door_col: [0.0253, 0.3544], grain_furn_col: [0.0397, 0.4008], grain_log_col: [0.0310, 0.4258],
});
Object.assign(SOFT.REF, REF_TEX);

// ==================== 霧：先去彩度、再變霧色 ====================
THREE.ShaderChunk.fog_fragment = `#ifdef USE_FOG
	#ifdef FOG_EXP2
		float fogFactor = 1.0 - exp( - fogDensity * fogDensity * vFogDepth * vFogDepth );
	#else
		float fogFactor = smoothstep( fogNear, fogFar, vFogDepth );
	#endif
	gl_FragColor.rgb = mix( gl_FragColor.rgb, vec3( dot( gl_FragColor.rgb, vec3( 0.2126, 0.7152, 0.0722 ) ) ), fogFactor * ${SOFT.fogDesat.toFixed(3)} );   // 場景寫實修正：遠處先去彩度
	gl_FragColor.rgb = mix( gl_FragColor.rgb, fogColor, fogFactor );
#endif`;

// ==================== 材質分類（street.glb 的材質名稱）====================
// 重點（門 shut_*／linen_* 遮陽棚／招牌 paint_*／gilt／flower_*／lamp_glow／麵包水果／花攤…）一律不動
export function bgGroupOf(name) {
  name = name || '';
  // 2026-12-14 動漫風格 C（低／中，make_anime_c.py）：材質依類別合併成 ac_ground／ac_wall／ac_plant（_ds＝雙面版）；ac_main＝重點道具不淡化
  { const a = /^ac_(ground|wall|plant)(_ds)?$/.exec(name); if (a) return a[1]; }
  if (/^(cobble|pave|curb|ground)$/.test(name)) return 'ground';
  // V0.3.10：新 street.glb 的背景材質沿用前綴（stone_step／stone_sill…）＋新增 oven_brick、chink（圓木填縫）、wood_dark、*_shell（FIXES.md 第 3 節）
  if (/^(stone|stone_\w+|brick|oven_brick|beam|beam_end|wood|wood_end|wood_dark|roof_\w+|plaster_\w+|logwood|chink|soot)$/.test(name)) return 'wall';
  if (/^(foliage2?|hedge|foliage_shell|hedge_shell)$/.test(name)) return 'plant';
  return null;
}

// ==================== 貼圖量測（縮成 32×32：亮度標準差、平均飽和度、平均色）====================
const _meas = new Map();
function measureTex(tex) {
  const img = tex && tex.image; if (!img) return null;
  const key = tex.uuid; if (_meas.has(key)) return _meas.get(key);
  let r = null;
  try {
    const S = 32, cv = document.createElement('canvas'); cv.width = cv.height = S; const x = cv.getContext('2d', { willReadFrequently: true });
    x.drawImage(img, 0, 0, S, S); const d = x.getImageData(0, 0, S, S).data;
    let sl = 0, sl2 = 0, ss = 0, lr = 0, lg = 0, lb = 0; const n = S * S, lin = v => (v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4));
    for (let i = 0; i < n; i++) { const R = d[i * 4] / 255, G = d[i * 4 + 1] / 255, B = d[i * 4 + 2] / 255, L = 0.2126 * R + 0.7152 * G + 0.0722 * B, mx = Math.max(R, G, B), mn = Math.min(R, G, B);
      sl += L; sl2 += L * L; ss += mx > 0 ? (mx - mn) / mx : 0; lr += lin(R); lg += lin(G); lb += lin(B); }
    const m = sl / n; r = { std: Math.sqrt(Math.max(0, sl2 / n - m * m)), sat: ss / n, mean: new THREE.Color(lr / n, lg / n, lb / n) };
  } catch (e) { r = null; }
  _meas.set(key, r); return r;
}
const texName = t => (t && (t.name || (t.image && t.image.name) || (t.userData && t.userData.name))) || '';

// ==================== 背景淡化補丁 ====================
const AIR = { story: { value: new THREE.Color(0xf4e6c8) }, title: { value: new THREE.Color(0xffd6e8) }, anime: { value: new THREE.Color(0xf2d2b4) } };
export function setAir(preset, color) { if (AIR[preset]) AIR[preset].value.set(color); }
const patched = [];   // [mat, preset, group, U]
function calcU(mat, preset, group, U) {
  const P = SOFT[preset][group], m = mat.map ? measureTex(mat.map) : null, ref = mat.map ? SOFT.REF[texName(mat.map)] : null;
  let sat = P.sat, con = P.con;
  if (SOFT.adaptive && m && ref) {   // 貼圖已經被淡化過多少，執行期就少淡多少（誤差 8% 內當作沒動）
    const ks = m.std / ref[0], kc = m.sat / ref[1];
    if (ks < 0.92) con = Math.min(1, P.con / ks);
    if (kc < 0.92) sat = Math.min(1, P.sat / kc);
  }
  U.bgSat.value = sat; U.bgCon.value = mat.map ? con : 1; U.bgMix.value = P.mix; U.bgDist.value = P.dist; U.bgD.value.set(P.d0, P.d1);
  U.bgMean.value.copy(m ? m.mean : new THREE.Color(1, 1, 1)).multiply(mat.color || new THREE.Color(1, 1, 1));
  if (mat.normalScale) { if (!mat.userData.bgNor0) mat.userData.bgNor0 = mat.normalScale.clone(); mat.normalScale.copy(mat.userData.bgNor0).multiplyScalar(P.nor); }
  mat.userData.bgUsed = { preset, group, sat: +sat.toFixed(3), con: +U.bgCon.value.toFixed(3), mix: P.mix, nor: P.nor, measured: m ? [+m.std.toFixed(4), +m.sat.toFixed(4)] : null };
}
// opt.after＝'color'：補丁改插在 color_fragment 後面（動漫風格 C 的顏色在頂點色，map_fragment 之後才乘上去；不傳＝原本的位置，高／極高不變）
export function softenMaterial(mat, preset, group, opt) {
  if (!mat || !group || !SOFT[preset] || !SOFT[preset][group] || mat.userData.bgSoft) return mat;
  const U = { bgSat: { value: 1 }, bgCon: { value: 1 }, bgMix: { value: 0 }, bgDist: { value: 0 }, bgD: { value: new THREE.Vector2(4, 30) }, bgMean: { value: new THREE.Color() }, bgAir: AIR[preset] };
  calcU(mat, preset, group, U);
  const prev = mat.onBeforeCompile;
  const CH = opt && opt.after === 'color' ? '#include <color_fragment>' : '#include <map_fragment>';
  mat.onBeforeCompile = (sh, r) => { if (prev) prev(sh, r); Object.assign(sh.uniforms, U);
    sh.fragmentShader = 'uniform float bgSat, bgCon, bgMix, bgDist; uniform vec2 bgD; uniform vec3 bgMean, bgAir;\n' + sh.fragmentShader.replace(CH, `${CH}
      { // 背景淡化（fx3d/scenesoft.js）：降飽和 → 降紋理對比（圍繞平均色）→ 往空氣色混（地面再加距離淡化）
        vec3 bgW = vec3(0.2126, 0.7152, 0.0722); float bgL = dot(diffuseColor.rgb, bgW);
        diffuseColor.rgb = mix(vec3(bgL), diffuseColor.rgb, bgSat);
        vec3 bgM = mix(vec3(dot(bgMean, bgW)), bgMean, bgSat);
        diffuseColor.rgb = mix(bgM, diffuseColor.rgb, bgCon);
        float bgK = bgMix + bgDist * smoothstep(bgD.x, bgD.y, length(vViewPosition));
        diffuseColor.rgb = mix(diffuseColor.rgb, bgAir, bgK); }`); };
  const pk = mat.customProgramCacheKey ? mat.customProgramCacheKey.bind(mat) : null;
  mat.customProgramCacheKey = () => (pk ? pk() : '') + '|bgsoft1' + (CH.includes('color') ? 'c' : '');
  mat.userData.bgSoft = 1; mat.userData.bgGroup = group; mat.needsUpdate = true; patched.push([mat, preset, group, U]); return mat;
}
export function refreshSoft() { for (const [m, p, g, U] of patched) calcU(m, p, g, U); }
export function softReport() { return patched.map(([m]) => Object.assign({ name: m.name, tex: texName(m.map) }, m.userData.bgUsed)); }

// ==================== 草葉（一片一片）====================
const C = h => new THREE.Color(h);
// 一叢草：n 片窄長條葉，每片 segs 段（三角形＝2×segs−1）；根暗尖亮、尖端往黃＋往霧色、部分枯葉；法線＝mix(上, 葉面, 0.3)
//   o：{ blades, segs, hMin, hMax, rMax, wRoot, leanMax, dry, base:Color, dryCol:Color, fog:Color, outer }
export function grassClumpGeo(R, o) {
  const G = SOFT.grass, P = [], N = [], Col = [], I = []; let v = 0;
  const up = new THREE.Vector3(0, 1, 0), t0 = new THREE.Vector3(), sd = new THREE.Vector3(), fn = new THREE.Vector3(), nn = new THREE.Vector3();
  const yellow = C(0x8a8a3a);   // three r170：Color(hex) 自動轉成線性
  for (let b = 0; b < o.blades; b++) {
    const a = R() * Math.PI * 2, rr = o.rMax * Math.sqrt(R()), bx = Math.cos(a) * rr, bz = Math.sin(a) * rr, outer = rr / o.rMax;
    const L = o.hMin + (o.hMax - o.hMin) * R(), lean = (0.05 + 0.95 * outer) * o.leanMax * (0.6 + 0.4 * R()), bend = 0.15 + 0.5 * R() * outer, la = a + (R() - 0.5) * 0.8;
    const dx = Math.cos(la), dz = Math.sin(la); sd.set(-dz, 0, dx); const w = o.wRoot * (0.75 + 0.5 * R());
    const dry = R() < o.dry, k = 1 + (R() * 2 - 1) * 0.08, base = (dry ? o.dryCol : o.base).clone().multiplyScalar(k);
    const root = base.clone().multiplyScalar(dry ? 0.7 : G.rootMul), tip = base.clone().multiplyScalar(G.tipMul).lerp(yellow, dry ? 0 : G.tipYellow).lerp(o.fog, G.tipFog);
    const pt = t => { const h = L * (Math.sin(lean) * t + bend * t * t * 0.6), y = L * t * Math.cos(lean) * (1 - 0.3 * bend * t); return [bx + dx * h, y, bz + dz * h]; };
    const colAt = t => t < 0.5 ? root.clone().lerp(base, t * 2) : base.clone().lerp(tip, (t - 0.5) * 2);
    const n0 = v, S = o.segs;
    for (let i = 0; i <= S; i++) { const t = i / S, p = pt(t), p2 = pt(Math.min(1, t + 0.05)), p1 = pt(Math.max(0, t - 0.05)); t0.set(p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]).normalize();
      fn.crossVectors(sd, t0).normalize(); nn.copy(up).lerp(fn, 0.3).normalize(); const c = colAt(t);
      if (i < S) { const ww = w * Math.pow(1 - t, 0.9); for (const s of [-1, 1]) { P.push(p[0] + sd.x * ww * s, p[1], p[2] + sd.z * ww * s); N.push(nn.x, nn.y, nn.z); Col.push(c.r, c.g, c.b); v++; } }
      else { P.push(p[0], p[1], p[2]); N.push(nn.x, nn.y, nn.z); Col.push(c.r, c.g, c.b); v++; } }
    for (let i = 0; i < S - 1; i++) { const a0 = n0 + i * 2; I.push(a0, a0 + 1, a0 + 3, a0, a0 + 3, a0 + 2); }
    const last = n0 + (S - 1) * 2; I.push(last, last + 1, last + 2);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(Col, 3)); g.setIndex(I);
  g.translate(0, -0.02, 0);   // 根部插進地面 2 cm（不能懸空）
  g.computeBoundingSphere(); return g;
}
// 中景草卡片用的貼圖：執行期用畫布畫（不用下載）：一張裡 20 片葉，根暗尖亮
export function grassCardTex(S = 512, base = '#4a4b3c', tipC = '#6e6c4c') {
  const cv = document.createElement('canvas'); cv.width = S; cv.height = S / 2; const x = cv.getContext('2d'), H = S / 2;
  let s = 99; const r = () => { s = (s * 16807) % 2147483647; return (s - 1) / 2147483646; };
  for (let i = 0; i < 22; i++) { const bx = S * (0.1 + 0.8 * r()), h = H * (0.45 + 0.5 * r()), lean = (r() - 0.5) * S * 0.25, w = S * (0.008 + 0.01 * r());
    const g = x.createLinearGradient(0, H, 0, H - h); g.addColorStop(0, '#1c1e16'); g.addColorStop(0.5, base); g.addColorStop(1, r() < 0.15 ? '#7a6a44' : tipC);
    x.fillStyle = g; x.beginPath(); x.moveTo(bx - w, H); x.quadraticCurveTo(bx + lean * 0.3, H - h * 0.6, bx + lean, H - h); x.quadraticCurveTo(bx + lean * 0.3 + w * 0.4, H - h * 0.6, bx + w, H); x.closePath(); x.fill(); }
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; return t;
}
// 十字卡片幾何（2 張交叉，4 三角形），底部插地 2 cm
export function grassCardGeo(w = 0.7, h = 0.38) {
  const a = new THREE.PlaneGeometry(w, h).translate(0, h / 2 - 0.02, 0), b = a.clone().rotateY(Math.PI / 2), P = [], U = [], N = [], I = []; let o = 0;
  for (const g of [a, b]) { P.push(...g.attributes.position.array); U.push(...g.attributes.uv.array); for (let i = 0; i < g.attributes.position.count; i++) N.push(0, 1, 0); I.push(...Array.from(g.index.array, k => k + o)); o += g.attributes.position.count; }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2)); g.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3)); g.setIndex(I); return g;
}
// 草的材質補丁：風（根不動、尖動最多＝高度平方）＋逆光透光＋雙面不翻法線
//   U：{ value: 時間 }；sunW：世界座標的太陽方向；sunC：太陽顏色；hRef：多高算「頂」（公尺）
export function grassMaterial(mat, U, sunW, sunC, hRef = 0.45, amp = SOFT.grass.wind, trans = SOFT.grass.trans) {
  const UU = { uTime: U, uSunW: { value: sunW.clone().normalize() }, uSunC: { value: new THREE.Color(sunC) }, uTrans: { value: trans } };
  mat.onBeforeCompile = sh => { Object.assign(sh.uniforms, UU);
    sh.vertexShader = 'uniform float uTime; varying float vGH;\n' + sh.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
      { vec3 ip = vec3(0.0);
      #ifdef USE_INSTANCING
        ip = instanceMatrix[3].xyz;
      #endif
      float gh = clamp(position.y / ${hRef.toFixed(3)}, 0.0, 1.0); vGH = gh; float wk = gh * gh, ph = ip.x * 0.37 + ip.z * 0.23;
      transformed.x += (sin(uTime * 1.6 + ph) * 0.7 + sin(uTime * 3.7 + ph * 2.1) * 0.3) * ${amp.toFixed(3)} * wk;
      transformed.z += cos(uTime * 1.3 + ph * 1.3) * ${(amp * 0.6).toFixed(3)} * wk; }`);
    sh.fragmentShader = 'uniform vec3 uSunW, uSunC; uniform float uTrans; varying float vGH;\n' + sh.fragmentShader
      .replace('#include <normal_fragment_begin>', THREE.ShaderChunk.normal_fragment_begin.replace(/normal \*= faceDirection;/g, '').replace(/normal = normal \* faceDirection;/g, ''))
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
      { vec3 Lv = normalize((viewMatrix * vec4(uSunW, 0.0)).xyz); float tr = pow(max(dot(-normalize(vViewPosition), Lv), 0.0), 4.0) * uTrans * vGH;   // 逆光：葉片透光
        totalEmissiveRadiance += diffuseColor.rgb * uSunC * tr; }`); };
  mat.customProgramCacheKey = () => `grassblade${hRef}${amp}`; return mat;
}
