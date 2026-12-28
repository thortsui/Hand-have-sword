// 連機模式的隊友 3D 人形（寫實黑暗奇幻風格：概念圖 assets/concept/shadow-knight-ABC.jpg 的 B 款）three.js r170
// 匯出：
//   createAvatar(opts) → { obj, setPose(p), update(dt), setName(name), dispose() }
//     opts = { name, cls: 'mage'|'warrior'|'swordmaster'|'villager', color: 0xRRGGBB, mobile, label（名牌第二行，預設＝職業名） }
//     obj：THREE.Group，原點＝腳底、y 朝上、-z 是他面向的前方，身高約 1.75 公尺
//     setPose(p) 只記下目標，update(dt) 每格平滑過去（網路每秒只來 10～15 次也看起來順）
//     p = { yaw, pitch, hands: [左手, 右手]（null 或 21 個 [x,y,z]，身體座標：原點＝雙眼中間、x 右、y 上、-z 前，單位公尺）,
//           busy: 0～1（施法發光）, blockHp: 0～1（0＝擋怪值用完 → 變暗、半透明）, pos?: [x,y,z]（選用：父座標的位置，也幫你平滑）}
//   handPoints(shape, side, wrist, euler) → 21 個 [x,y,z]（產生測試用／預設的手；shape：open 張開、relax 放鬆、fist 握拳、sword 劍指、point 食指）
//     side 0 左手 1 右手；wrist 手腕位置（身體座標）；euler [rx, ry, rz]（YXZ 順序，以右手為準，左手自動鏡像）
//     未旋轉時：手指朝上（+y）、手心朝前（-z）、右手拇指在左邊（-x）
//   AVATAR_EYE：雙眼中間在 obj 裡的位置（obj 座標）
//   warmAvatarTextures(mobile)：先把共用貼圖做好（選用；不呼叫的話第一個人形建立時才做）
// 畫法：
//   材質：MeshStandardMaterial＋程式產生的貼圖（布紋、皮革紋、金屬刮痕＋鏽、鎖子甲環、皮膚紋、草編），同時當 bumpMap；
//         貼圖所有人形共用（桌機 512²、手機 256²），dispose 不會釋放共用貼圖
//   身體、頭：照材質分組各合併成一個模型（每組一次畫完）；手臂、腿、靴子、手指＋手掌各一個 InstancedMesh（圓頭的「香腸」形狀，關節自然接起來）
//   皮膚：邊緣透一點紅（菲涅耳）、微光澤
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const V3 = THREE.Vector3;
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const TAU = Math.PI * 2;

// ---------------- 身體比例（obj 座標，公尺）----------------
export const AVATAR_EYE = new V3(0, 1.6, -0.08);   // 雙眼中間：手部資料的原點
const NECK_Y = 1.49;                                // 頭的轉軸（脖子上端）
const SH = { x: 0.195, y: 1.4, z: 0.01 };           // 肩膀
const L_UP = 0.29, L_FORE = 0.27;                   // 上臂、前臂長
const HIP = { x: 0.092, y: 0.9, z: 0.02 }, L_THIGH = 0.43, L_SHIN = 0.41;
const NAME_Y = 2.2;                                 // 名字牌的高度

// 顏色（黑暗奇幻：低彩度、偏暗）
const SKIN = 0xc98d6e, HAIR0 = 0x1c140f, STEEL = 0x6c7077, STEEL_D = 0x484b51, CHAIN = 0x6e7177, LEATHER = 0x5e3a22, LEATHER_D = 0x33231a, WOOD = 0x4a3020, BRASS = 0x8a6a3a;
const CLS = {
  mage: { label: '法師', arm: 'cloth', leg: 'cloth', boot: 'leather', up: 0x2c2832, fore: 'pc', pants: 0x24212a, rArm: 0.05 },
  warrior: { label: '魔法戰士', arm: 'metal', leg: 'metal', boot: 'metal', up: STEEL, fore: STEEL, pants: STEEL, rArm: 0.054 },
  swordmaster: { label: '御劍師', arm: 'cloth', leg: 'cloth', boot: 'leather', up: 0x2e3236, fore: 0x4a3426, pants: 0x25272b, rArm: 0.046 },
  villager: { label: '村民', arm: 'cloth', leg: 'cloth', boot: 'leather', up: 0x8a7756, fore: 'pc', pants: 0x5a4a36, rArm: 0.046 },
};

// MediaPipe 21 點：手指的骨頭（手掌那幾條外框不畫，手掌改用一顆壓扁的圓頭塊）
const FCONN = [[0, 1], [1, 2], [2, 3], [3, 4], [5, 6], [6, 7], [7, 8], [9, 10], [10, 11], [11, 12], [13, 14], [14, 15], [15, 16], [17, 18], [18, 19], [19, 20]];
const FCONN_R = FCONN.map(([i, j]) => i === 0 ? 0.0165 : j <= 4 ? 0.0118 - (j - 2) * 0.0008 : (i % 4 === 1 ? 0.0105 : i % 4 === 2 ? 0.0096 : 0.0088) * (i >= 17 ? 0.88 : 1));
const NFH = FCONN.length + 1;   // 每隻手的 instance 數（手指＋手掌）

// ---------------- 手的樣板（右手；手指朝上、手心朝 -z、拇指在 -x）----------------
const MCP = [[-0.024, 0.09, 0], [-0.003, 0.094, 0], [0.016, 0.089, 0], [0.033, 0.079, 0]];
const PHAL = [[0.04, 0.025, 0.02], [0.045, 0.028, 0.022], [0.042, 0.026, 0.021], [0.032, 0.02, 0.018]];
const SPREAD = [-0.13, -0.02, 0.09, 0.21];
const THUMB = {
  open: [[-0.022, 0.025, -0.005], [-0.048, 0.048, -0.012], [-0.07, 0.068, -0.014], [-0.088, 0.085, -0.014]],
  relax: [[-0.022, 0.025, -0.008], [-0.042, 0.048, -0.022], [-0.054, 0.07, -0.034], [-0.06, 0.09, -0.04]],
  tuck: [[-0.022, 0.025, -0.01], [-0.036, 0.05, -0.03], [-0.022, 0.07, -0.05], [-0.002, 0.078, -0.056]],
};
const CURL = [1.45, 1.6, 0.9], STRAIGHT = [0, 0.03, 0];
const SHAPES = {
  open: { th: 'open', sp: 1, c: [[0.05, 0.05, 0.03], [0.05, 0.05, 0.03], [0.05, 0.05, 0.03], [0.05, 0.05, 0.03]] },
  relax: { th: 'relax', sp: 0.45, c: [[0.3, 0.45, 0.3], [0.35, 0.5, 0.3], [0.4, 0.55, 0.32], [0.45, 0.6, 0.34]] },
  fist: { th: 'tuck', sp: 0.15, c: [CURL, CURL, CURL, CURL] },
  sword: { th: 'tuck', sp: 0, c: [STRAIGHT, STRAIGHT, CURL, CURL] },
  point: { th: 'tuck', sp: 0.3, c: [STRAIGHT, CURL, CURL, CURL] },
};
function handTemplate(shape) {
  const S = SHAPES[shape] || SHAPES.open, out = [new V3(0, 0, 0)];
  for (const p of THUMB[S.th]) out.push(new V3(...p));
  for (let f = 0; f < 4; f++) {
    const s = SPREAD[f] * S.sp, p = new V3(...MCP[f]); out.push(p.clone()); let a = 0;
    for (let j = 0; j < 3; j++) { a += S.c[f][j]; p.add(new V3(Math.sin(s) * Math.cos(a), Math.cos(s) * Math.cos(a), -Math.sin(a)).multiplyScalar(PHAL[f][j])); out.push(p.clone()); }
  }
  return out;
}
export function handPoints(shape = 'open', side = 1, wrist = [0, 0, 0], euler = [0, 0, 0]) {
  const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(euler[0], euler[1], euler[2], 'YXZ'));
  const w = new V3(side ? wrist[0] : -wrist[0], wrist[1], wrist[2]);   // 左手：先當右手做，最後整隻 x 鏡像
  return handTemplate(shape).map(p => { const v = p.applyQuaternion(q).add(w); return [side ? v.x : -v.x, v.y, v.z]; });
}
// 手沒資料時：手臂自然垂下、手心朝身體、拇指朝前
const REST = [handPoints('relax', 0, [-0.23, NECK_Y - 0.64 - AVATAR_EYE.y, 0.07], [0, Math.PI / 2, Math.PI]),
  handPoints('relax', 1, [0.23, NECK_Y - 0.64 - AVATAR_EYE.y, 0.07], [0, Math.PI / 2, Math.PI])];

// ================= 程式產生的貼圖（共用）=================
// 可以無縫重複的 value noise
function mkNoise(sd) {
  const P = 256, g = new Float32Array(P * P); let s = sd * 9301 + 49297;
  for (let i = 0; i < P * P; i++) { s = (s * 16807) % 2147483647; g[i] = s / 2147483647; }
  const n = (x, y, per) => {
    const xi = Math.floor(x), yi = Math.floor(y), fx = x - xi, fy = y - yi, ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy);
    const i0 = ((xi % per) + per) % per, i1 = (i0 + 1) % per, j0 = ((yi % per) + per) % per, j1 = (j0 + 1) % per;
    const a = g[j0 * P + i0], b = g[j0 * P + i1], c = g[j1 * P + i0], d = g[j1 * P + i1];
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
  };
  // u,v ∈ [0,1)；fx/fy＝基本頻率（整數才會無縫）
  return (u, v, fx, fy = fx, oct = 4) => { let s2 = 0, amp = 0.5, tot = 0; for (let o = 0; o < oct; o++) { const k = 1 << o; s2 += n(u * fx * k, v * fy * k, Math.min(256, fx * k)) * amp; tot += amp; amp *= 0.5; } return s2 / tot; };
}
const TEXC = new Map();
const TILE = { cloth: 0.3, leather: 0.32, metal: 0.55, chain: 0.3, skin: 0.16, straw: 0.22 };   // 一張貼圖蓋幾公尺
function texFor(kind, mob) {
  const N = mob ? 256 : 512, key = kind + N; if (TEXC.has(key)) return TEXC.get(key);
  const cv = document.createElement('canvas'); cv.width = cv.height = N; const x = cv.getContext('2d'), img = x.createImageData(N, N), D = img.data;
  const nz = mkNoise(kind.length * 7 + 3), R = N / 512;
  const put = (i, r, g, b) => { D[i] = clamp(r, 0, 1) * 255; D[i + 1] = clamp(g, 0, 1) * 255; D[i + 2] = clamp(b, 0, 1) * 255; D[i + 3] = 255; };
  for (let py = 0; py < N; py++) for (let px = 0; px < N; px++) {
    const u = px / N, v = py / N, i = (py * N + px) * 4;
    if (kind === 'cloth') {   // 粗布：經緯線、線的粗細不均、髒污和磨白
      const th = 3 * R, wx = Math.sin(px / th * Math.PI), wy = Math.sin(py / th * Math.PI), over = ((Math.floor(px / (th * 2)) + Math.floor(py / (th * 2))) & 1);
      const weave = over ? 0.5 + 0.5 * Math.abs(wy) : 0.5 + 0.5 * Math.abs(wx);
      const slub = nz(u, v, 3, 90, 2) * 0.5 + nz(u, v, 90, 3, 2) * 0.5, dirt = nz(u, v, 3, 3, 4), wear = nz(u, v, 8, 8, 3);
      let k = 0.72 + weave * 0.12 + (slub - 0.5) * 0.14; k *= 1 - clamp((0.5 - dirt) * 1.2, 0, 0.18); k += clamp((wear - 0.66) * 1.0, 0, 0.08);
      put(i, k, k * 0.98, k * 0.95);
    } else if (kind === 'leather') {   // 皮革：細顆粒、深色皺紋、磨亮的地方
      const base = nz(u, v, 6, 6, 4), grain = nz(u, v, 96, 96, 2), cr = 1 - Math.abs(nz(u, v, 10, 10, 3) * 2 - 1), scuff = nz(u, v, 4, 4, 3);
      let k = 0.6 + (base - 0.5) * 0.35 + (grain - 0.5) * 0.18; if (cr > 0.9) k *= 0.6 + (1 - cr) * 4; k += clamp((scuff - 0.62) * 1.5, 0, 0.18);
      put(i, k, k * 0.96, k * 0.92);
    } else if (kind === 'metal') {   // 鋼：拉絲、凹痕、鏽斑（鏽是橘褐色）、縫隙裡的髒污
      const brush = nz(u, v, 2, 64, 3), dent = nz(u, v, 5, 5, 3), rm = nz(u, v, 4, 4, 5) * 0.75 + nz(u, v, 24, 24, 2) * 0.25;
      let r = 0.8 + (brush - 0.5) * 0.2 + (dent - 0.5) * 0.2, g = r, b = r * 1.02;
      const rust = clamp((rm - 0.66) * 4, 0, 0.85);
      if (rust > 0) { const rk = 0.55 + nz(u, v, 40, 40, 2) * 0.35; r = r * (1 - rust) + 0.62 * rk * rust * 1.25; g = g * (1 - rust) + 0.34 * rk * rust * 1.1; b = b * (1 - rust) + 0.18 * rk * rust; }
      const grime = clamp(1 - Math.abs(rm - 0.63) / 0.06, 0, 1) * 0.16; r *= 1 - grime; g *= 1 - grime; b *= 1 - grime * 1.1;   // 鏽斑外圍淡淡的髒污
      put(i, r, g, b);
    } else if (kind === 'chain') {   // 鎖子甲：一排一排的小環（錯開半格），環中間是暗的
      const cs = 16 * R, row = Math.floor(py / (cs * 0.75)), ox = (row & 1) ? cs / 2 : 0;
      let best = 0;
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
        const rr = row + dy, cx = (Math.floor((px - ((rr & 1) ? cs / 2 : 0)) / cs) + dx + 0.5) * cs + ((rr & 1) ? cs / 2 : 0), cy = (rr + 0.5) * cs * 0.75;
        const d = Math.hypot((px - cx) * 1, (py - cy) * 1.15) / cs, ring = 1 - Math.abs(d - 0.36) / 0.11;
        if (ring > best) best = ring * (0.75 + 0.25 * clamp(((cy - py) + (cx - px)) / cs + 0.5, 0, 1));
      }
      void ox; const k = 0.12 + clamp(best, 0, 1) * 0.85 * (0.85 + nz(u, v, 6, 6, 2) * 0.3), rust = clamp((nz(u, v, 5, 5, 3) - 0.62) * 4, 0, 0.6);
      put(i, k * (1 + rust * 0.4), k * (1 - rust * 0.1), k * (1 - rust * 0.4));
    } else if (kind === 'skin') {   // 皮膚：微微不均的膚色、偏紅的斑、毛孔
      const m = nz(u, v, 4, 4, 4), red = nz(u, v, 7, 7, 3), pore = nz(u, v, 128, 128, 1);
      let k = 0.9 + (m - 0.5) * 0.14; if (pore < 0.22) k *= 0.9;
      put(i, k * (1 + (red - 0.5) * 0.12), k * (1 - (red - 0.5) * 0.08), k * (1 - (red - 0.5) * 0.06));
    } else {   // 草編：斜斜的一條條稻草
      const t = (px + py) / (6 * R), band = 0.5 + 0.5 * Math.sin(t * Math.PI), cross = (Math.floor((px - py) / (24 * R)) & 1) ? 1 : 0.85, n = nz(u, v, 12, 12, 3);
      const k = (0.55 + band * 0.35) * cross * (0.8 + n * 0.35);
      put(i, k * 0.95, k * 0.82, k * 0.55);
    }
  }
  x.putImageData(img, 0, 0);
  if (kind === 'metal' || kind === 'leather') {   // 刮痕：細細的亮線＋暗線
    let s = 77; const r = () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
    for (let k = 0; k < (kind === 'metal' ? 90 : 40); k++) {
      const x0 = r() * N, y0 = r() * N, a = r() * TAU, L = (8 + r() * 50) * R;
      x.strokeStyle = r() < 0.6 ? `rgba(255,255,255,${0.12 + r() * 0.2})` : `rgba(0,0,0,${0.2 + r() * 0.2})`; x.lineWidth = (0.6 + r()) * R;
      x.beginPath(); x.moveTo(x0, y0); x.lineTo(x0 + Math.cos(a) * L, y0 + Math.sin(a) * L); x.stroke();
    }
  }
  const tex = new THREE.CanvasTexture(cv); tex.wrapS = tex.wrapT = THREE.RepeatWrapping; tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  TEXC.set(key, tex); return tex;
}
export function warmAvatarTextures(mobile) { for (const k of Object.keys(TILE)) texFor(k, !!mobile); }

// ================= 材質 =================
const MATP = {
  cloth: { roughness: 0.95, metalness: 0, bump: 0.7 },
  leather: { roughness: 0.6, metalness: 0, bump: 2.0 },
  metal: { roughness: 0.42, metalness: 0.4, bump: 1.0 },
  chain: { roughness: 0.45, metalness: 0.6, bump: 4.0 },
  skin: { roughness: 0.52, metalness: 0, bump: 0.7 },
  straw: { roughness: 0.9, metalness: 0, bump: 2.5 },
};
function mkMat(kind, mob, col) {
  if (kind === 'gem') return new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.8, roughness: 0.15, metalness: 0.1 });
  const P = MATP[kind], tex = texFor(kind, mob);
  const m = new THREE.MeshStandardMaterial({ vertexColors: true, map: tex, roughness: P.roughness, metalness: P.metalness });
  if (!mob) { m.bumpMap = tex; m.bumpScale = P.bump; }
  if (kind === 'skin') {   // 皮膚：邊緣透一點紅（像光從皮膚邊緣透出來）
    m.onBeforeCompile = sh => { sh.fragmentShader = sh.fragmentShader.replace('#include <emissivemap_fragment>',
      '#include <emissivemap_fragment>\n{ float fr = pow(1.0 - clamp(abs(dot(normal, normalize(vViewPosition))), 0.0, 1.0), 2.2); totalEmissiveRadiance += vec3(0.42, 0.07, 0.03) * fr * 0.55 * diffuseColor.rgb; }'); };
    m.customProgramCacheKey = () => 'avatar-skin-rim';
  }
  return m;
}

// ================= 合併模型的小工具 =================
let seed = 1;
const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
const hash = n => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
const tmpC = new THREE.Color();
// 一個零件：加上 kind（材質）、顏色（每個零件明暗差一點點）、貼圖座標照大小縮放（每公尺的紋路一樣密）
// t = { pre, s, r, ro, p, rag（下緣破爛的長度）, jit }
function part(B, kind, geo, hex, t = {}) {
  const isBox = geo.type === 'BoxGeometry';
  let g = geo.index ? geo.toNonIndexed() : geo; if (g !== geo) geo.dispose();
  if (t.rag) {   // 下緣破爛：最下面一圈的點隨機往上縮（用角度算，接縫兩邊一樣）
    const pa = g.attributes.position; let y0 = Infinity; for (let i = 0; i < pa.count; i++) y0 = Math.min(y0, pa.getY(i));
    for (let i = 0; i < pa.count; i++) if (pa.getY(i) < y0 + 1e-4) { const a = Math.round((Math.atan2(pa.getZ(i), pa.getX(i)) + Math.PI) * 40 + pa.getX(i) * 300 * (isBox ? 1 : 0)); pa.setY(i, y0 + hash(a + seed) * t.rag); }
  }
  if (t.pre) g.translate(...t.pre);
  if (t.s) g.scale(...t.s);
  g.computeBoundingBox(); const bb = g.boundingBox, w = bb.max.x - bb.min.x, h = bb.max.y - bb.min.y, d = bb.max.z - bb.min.z, T = TILE[kind] || 0.3;
  const uv = g.attributes.uv; if (uv) { const su = isBox ? Math.max(w, d) / T : Math.PI * (w + d) / 2 / T, sv = h / T, o = rnd(); for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * su + o, uv.getY(i) * sv + o); }
  if (t.r) g.applyMatrix4(new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(t.r[0], t.r[1], t.r[2], t.ro || 'XYZ')));
  if (t.p) g.translate(...t.p);
  const n = g.attributes.position.count, c = new Float32Array(n * 3); tmpC.set(hex); const k = 1 + (rnd() * 2 - 1) * (t.jit ?? 0.05);
  for (let i = 0; i < n; i++) { c[i * 3] = tmpC.r * k; c[i * 3 + 1] = tmpC.g * k; c[i * 3 + 2] = tmpC.b * k; }
  g.setAttribute('color', new THREE.BufferAttribute(c, 3));
  (B[kind] ||= []).push(g);
}
function join(ps) {
  let n = 0; for (const g of ps) n += g.attributes.position.count;
  const P = new Float32Array(n * 3), N = new Float32Array(n * 3), C = new Float32Array(n * 3), U = new Float32Array(n * 2); let o = 0;
  for (const g of ps) { const c = g.attributes.position.count; P.set(g.attributes.position.array, o * 3); N.set(g.attributes.normal.array, o * 3); C.set(g.attributes.color.array, o * 3);
    if (g.attributes.uv) U.set(g.attributes.uv.array, o * 2); o += c; g.dispose(); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(N, 3));
  g.setAttribute('color', new THREE.BufferAttribute(C, 3)); g.setAttribute('uv', new THREE.BufferAttribute(U, 2)); g.computeBoundingSphere(); return g;
}
const V2 = (r, y) => new THREE.Vector2(r, y);
const lathe = (pts, n) => new THREE.LatheGeometry(pts.map(([r, y]) => V2(r, y)), n);
const cyl = (rt, rb, h, n, open, t0, tl) => new THREE.CylinderGeometry(rt, rb, h, n, 1, !!open, t0, tl);
const box = (x, y, z, sx = 1, sy = 1, sz = 1) => new THREE.BoxGeometry(x, y, z, sx, sy, sz);
const sph = (r, ws, hs, p0, pl, t0, tl) => new THREE.SphereGeometry(r, ws, hs, p0, pl, t0, tl);
const mixc = (a, b, t) => new THREE.Color(a).lerp(new THREE.Color(b), t).getHex();
const mulc = (hex, k) => new THREE.Color(hex).multiplyScalar(k).getHex();
// 圓頭香腸（沿 y 從 0 到 1；底半徑 1、頂半徑 taper；兩端是半圓）：手臂、腿、手指、手掌都用這個
function sausage(rad, prof, taper, cap) {
  const pts = [V2(0, 0)];
  for (let i = 1; i <= prof; i++) { const a = i / prof * Math.PI / 2; pts.push(V2(Math.sin(a), cap * (1 - Math.cos(a)))); }
  for (let i = prof; i >= 1; i--) { const a = i / prof * Math.PI / 2; pts.push(V2(Math.sin(a) * taper, 1 - cap * (1 - Math.cos(a)))); }
  pts.push(V2(0, 1));
  const g = new THREE.LatheGeometry(pts, rad); g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(g.attributes.position.count * 3).fill(1), 3)); return g;
}

// 身體（不會動的部分）
function buildBody(cls, pc, mob, o = {}) {   // o.robe（劇情模式）：法師長袍換成這個顏色、不破、加金色滾邊，背上不揹法杖
  const B = {}, R = (hi, lo) => mob ? lo : hi, n12 = R(12, 8), n14 = R(14, 9);
  // 軀幹（腰細、胸寬、肩膀往脖子收）＋骨盆
  part(B, 'cloth', lathe([[0.15, 0.86], [0.145, 0.95], [0.138, 1.03], [0.15, 1.12], [0.172, 1.24], [0.182, 1.33], [0.172, 1.41], [0.115, 1.46], [0.055, 1.48]], n12), o.robe && cls === 'mage' ? o.robe : CLS[cls].up, { s: [1, 1, 0.62] });
  part(B, CLS[cls].leg, lathe([[0.04, 0.8], [0.13, 0.82], [0.158, 0.88], [0.152, 0.96]], n12), CLS[cls].pants, { s: [1, 1, 0.72], p: [0, 0, 0.02] });
  part(B, 'skin', cyl(0.05, 0.057, 0.1, R(9, 6), true), SKIN, { p: [0, 1.49, 0.01] });
  if (cls === 'mage') {   // 破舊長袍（下緣破爛）、玩家色的披肩、繩腰帶＋小皮袋、背上的法杖（頂端寶石）
    part(B, 'cloth', lathe([[0.168, 1.4], [0.186, 1.3], [0.168, 1.12], [0.158, 1.0], [0.196, 0.8], [0.245, 0.5], [0.285, 0.2], [0.3, 0.07]], n14), o.robe ?? 0x2a2630, { s: [1, 1, 0.72], rag: o.robe ? 0 : 0.09 });
    if (o.robe) { const GOLD = 0xc9a24a;   // 金色符文滾邊：下襬兩道、前襟一條、腰帶上下、袖口在手臂那邊另外上色
      part(B, 'metal', lathe([[0.288, 0.2], [0.302, 0.07]], n14), GOLD, { s: [1.012, 1, 0.73] });
      part(B, 'metal', lathe([[0.262, 0.4], [0.27, 0.34]], n14), GOLD, { s: [1.012, 1, 0.73] });
      part(B, 'metal', box(0.03, 1.32, 0.012), GOLD, { p: [0, 0.74, -0.205], r: [-0.13, 0, 0] });
      part(B, 'metal', lathe([[0.12, 1.47], [0.175, 1.43]], n14), GOLD, { s: [1, 1, 0.8] }); }
    part(B, 'cloth', lathe([[0.07, 1.5], [0.15, 1.47], [0.225, 1.41], [0.245, 1.32], [0.24, 1.2]], n14), pc, { s: [1, 1, 0.78], rag: 0.06 });
    part(B, 'leather', cyl(0.164, 0.164, 0.03, n12, true), 0x8a7048, { s: [1, 1, 0.68], p: [0, 1.0, 0.015] });
    part(B, 'leather', box(0.07, 0.09, 0.04), LEATHER, { p: [0.12, 0.93, -0.085], r: [0, 0.5, 0] });
    if (!o.robe) { part(B, 'leather', cyl(0.015, 0.018, 1.55, R(7, 5)), WOOD, { r: [0, 0, 0.32], p: [0.03, 1.08, 0.165] });
    part(B, 'metal', cyl(0.028, 0.02, 0.06, R(8, 6)), BRASS, { r: [0, 0, 0.32], p: [-0.2, 1.82, 0.165] }); }
    if (!o.robe) part(B, 'gem', new THREE.OctahedronGeometry(0.04, 0), pc, { s: [1, 1.5, 1], r: [0, 0, 0.32], p: [-0.215, 1.87, 0.165] });
  } else if (cls === 'warrior') {   // 板甲胸甲、護喉、分層肩甲、鎖子甲裙、腰甲、皮帶（腰＋斜背）、玩家色的短披風和前面的布條
    part(B, 'metal', lathe([[0.158, 0.99], [0.164, 1.08], [0.186, 1.22], [0.198, 1.32], [0.188, 1.4], [0.13, 1.46], [0.07, 1.475]], n12), STEEL, { s: [1, 1, 0.7] });
    part(B, 'metal', box(0.012, 0.36, 0.02), STEEL_D, { p: [0, 1.23, -0.138] });   // 胸前的稜線
    part(B, 'metal', cyl(0.072, 0.105, 0.075, n12, true), STEEL_D, { s: [1, 1, 0.9], p: [0, 1.475, 0.01] });
    for (const sd of [-1, 1]) for (let k = 0; k < 3; k++) {
      const r = 0.125 - k * 0.012;
      part(B, 'metal', sph(r, R(10, 7), R(5, 3), 0, TAU, 0, Math.PI * 0.5), k ? STEEL_D : STEEL, { s: [1.05, 0.75, 1], r: [0, 0, -sd * (0.55 + k * 0.12)], p: [sd * (0.215 + k * 0.022), 1.45 - k * 0.055, 0.01] });
    }
    part(B, 'chain', lathe([[0.158, 1.0], [0.18, 0.86], [0.2, 0.66]], n14), CHAIN, { s: [1, 1, 0.8], rag: 0.06 });
    part(B, 'metal', lathe([[0.168, 1.03], [0.178, 0.96], [0.19, 0.9]], n12), STEEL_D, { s: [1, 1, 0.76] });
    part(B, 'leather', cyl(0.172, 0.174, 0.045, n12, true), LEATHER, { s: [1, 1, 0.74], p: [0, 1.0, 0.015] });
    part(B, 'metal', box(0.05, 0.045, 0.012), BRASS, { p: [0, 1.0, -0.13] });
    part(B, 'leather', box(0.045, 0.62, 0.012), LEATHER, { r: [0, 0, 0.62], p: [0, 1.22, -0.142] });
    part(B, 'leather', box(0.045, 0.62, 0.012), LEATHER, { r: [0, 0, -0.62], p: [0, 1.22, 0.15] });
    part(B, 'cloth', cyl(0.2, 0.3, 0.98, R(10, 7), true, -1.25, 2.5), pc, { p: [0, 0.97, 0.03], rag: 0.12 });   // 背後的披風
    part(B, 'cloth', box(0.15, 0.4, 0.01, 1, 3, 1), pc, { p: [0, 0.78, -0.152], rag: 0.06 });                    // 前面的布條
  } else if (cls === 'swordmaster') {   // 束腰長衣（到小腿）、交領、玩家色寬腰帶＋垂下的帶子、皮帶、背上的劍鞘
    part(B, 'cloth', lathe([[0.176, 1.42], [0.188, 1.32], [0.168, 1.15], [0.152, 1.02], [0.176, 0.86], [0.215, 0.62], [0.235, 0.46]], n14), 0x2e3236, { s: [1, 1, 0.72], rag: 0.04 });
    for (const sd of [-1, 1]) part(B, 'cloth', box(0.055, 0.32, 0.012), 0x4a4e52, { r: [0, 0, sd * 0.5], p: [-sd * 0.045, 1.33, -0.12] });
    part(B, 'cloth', cyl(0.165, 0.17, 0.11, n14, true), pc, { s: [1, 1, 0.72], p: [0, 1.0, 0.012] });
    part(B, 'cloth', box(0.05, 0.36, 0.01), pc, { r: [0, 0, 0.12], p: [-0.08, 0.8, -0.13], rag: 0.04 });
    part(B, 'cloth', box(0.045, 0.3, 0.01), pc, { r: [0, 0, 0.22], p: [-0.04, 0.82, -0.132], rag: 0.04 });
    part(B, 'leather', cyl(0.172, 0.172, 0.025, n12, true), LEATHER_D, { s: [1, 1, 0.74], p: [0, 0.94, 0.012] });
    const sw = [['leather', box(0.058, 0.78, 0.032), LEATHER_D, [0, -0.03, 0]], ['metal', box(0.064, 0.08, 0.036), BRASS, [0, -0.4, 0]], ['metal', box(0.064, 0.05, 0.036), BRASS, [0, 0.33, 0]],
      ['metal', box(0.16, 0.022, 0.04), STEEL_D, [0, 0.38, 0]], ['leather', cyl(0.015, 0.015, 0.17, R(7, 5)), 0x2a1a12, [0, 0.475, 0]], ['metal', sph(0.022, 7, 5), STEEL_D, [0, 0.57, 0]]];
    for (const [k, g, c, p] of sw) part(B, k, g, c, { pre: p, r: [0, 0, -0.6], p: [0.02, 1.16, 0.155] });
  } else {   // 村民：粗布衣（到大腿）、皮圍裙＋頸帶、繩腰帶、玩家色的領巾
    part(B, 'cloth', lathe([[0.176, 1.42], [0.188, 1.3], [0.172, 1.12], [0.162, 1.0], [0.186, 0.8], [0.198, 0.7]], n14), 0x8a7756, { s: [1, 1, 0.66], rag: 0.04 });
    part(B, 'leather', box(0.3, 0.6, 0.012, 2, 3, 1), 0x6e4a2e, { p: [0, 0.86, -0.122], rag: 0.03 });
    part(B, 'leather', box(0.2, 0.22, 0.012), 0x6e4a2e, { p: [0, 1.25, -0.117] });
    for (const sd of [-1, 1]) part(B, 'leather', box(0.02, 0.2, 0.01), 0x5a3a22, { r: [0, 0, sd * 0.35], p: [sd * 0.08, 1.42, -0.1] });
    part(B, 'leather', cyl(0.168, 0.168, 0.025, n12, true), 0x9a7a4a, { s: [1, 1, 0.7], p: [0, 1.0, 0.01] });
    part(B, 'cloth', lathe([[0.065, 1.49], [0.1, 1.46], [0.13, 1.42], [0.125, 1.39]], n12), pc, { s: [1, 1, 0.8] });
    part(B, 'cloth', new THREE.ConeGeometry(0.07, 0.12, 3), pc, { r: [Math.PI, 0, 0], s: [1, 1, 0.3], p: [0, 1.36, -0.105] });
  }
  return B;
}
// 頭（會跟著 pitch 轉；原點＝脖子上端）
function buildHead(cls, pc, mob, o = {}) {   // o（劇情模式加的，選用）：hair 髮色、hood false＝法師不戴兜帽、hat false＝村民不戴草帽、longHair 長髮、beard 0～1 鬍渣
  const B = {}, R = (hi, lo) => mob ? lo : hi, HAIR = o.hair ?? HAIR0;
  const face = () => {
    part(B, 'skin', sph(0.11, R(12, 9), R(10, 7)), SKIN, { s: [0.9, 1.08, 1.0], p: [0, 0.105, 0] });
    part(B, 'skin', box(0.022, 0.042, 0.03), mulc(SKIN, 0.95), { r: [-0.35, 0, 0], p: [0, 0.088, -0.107] });       // 鼻子
    part(B, 'skin', box(0.085, 0.014, 0.02), mulc(SKIN, 0.92), { p: [0, 0.128, -0.096] });                          // 眉骨
    for (const sd of [-1, 1]) {
      part(B, 'skin', box(0.03, 0.016, 0.01), mulc(SKIN, 0.55), { p: [sd * 0.036, 0.113, -0.097] }, );                // 眼窩（陰影）
      part(B, 'skin', sph(0.0075, 6, 4), 0x1a120e, { p: [sd * 0.036, 0.112, -0.1] });                               // 眼睛
      part(B, 'cloth', box(0.034, 0.008, 0.012), HAIR, { r: [0, 0, sd * -0.12], p: [sd * 0.037, 0.131, -0.103] });     // 眉毛
      part(B, 'skin', sph(0.022, 6, 5), SKIN, { s: [0.45, 1, 0.8], p: [sd * 0.098, 0.1, 0.005] });                  // 耳朵
    }
    part(B, 'skin', box(0.04, 0.007, 0.008), 0x6a3a2e, { p: [0, 0.05, -0.1] });                                     // 嘴
    if (o.beard > 0) { const bc = mixc(SKIN, HAIR, 0.35 + 0.5 * Math.min(1, o.beard));   // 鬍渣／鬍子：下巴、兩頰一層深色
      part(B, 'skin', sph(0.1, R(12, 9), R(6, 5), Math.PI * 0.62, Math.PI * 0.76, Math.PI * 0.52, Math.PI * 0.36), bc, { s: [0.92, 1.1, 1.04], p: [0, 0.103, -0.002] });
      if (o.beard > 0.6) part(B, 'cloth', box(0.07, 0.05 + 0.05 * o.beard, 0.03), HAIR, { r: [0.25, 0, 0], p: [0, 0.015, -0.09] }); }
    if (o.longHair) part(B, 'cloth', box(0.2, 0.3, 0.07), HAIR, { p: [0, -0.02, 0.07], rag: 0.02 });                   // 長髮（垂到肩膀後面）
  };
  const hair = () => part(B, 'cloth', sph(0.117, R(12, 9), R(6, 5), 0, TAU, 0, Math.PI * 0.55), HAIR, { r: [0.28, 0, 0], p: [0, 0.112, 0.004] });
  if (cls === 'mage' && o.hood === false) { face(); hair(); part(B, 'cloth', sph(0.118, R(12, 9), R(8, 6), 0, TAU, Math.PI * 0.35, Math.PI * 0.45), HAIR, { r: [0.1, 0, 0], p: [0, 0.1, 0.012] }); }   // 不戴兜帽：短髮（後腦也有頭髮）
  else if (cls === 'mage') {   // 兜帽（玩家色，前面開口、後面垂下來）
    face(); hair();
    part(B, 'cloth', sph(0.142, R(14, 9), R(8, 5), Math.PI * 1.5 + 0.95, TAU - 1.9, 0, Math.PI * 0.68), pc, { s: [1, 1.06, 1.05], p: [0, 0.108, 0.012] });
    part(B, 'cloth', new THREE.ConeGeometry(0.08, 0.16, R(8, 5)), pc, { r: [1.9, 0, 0], p: [0, 0.16, 0.16] });
    part(B, 'cloth', cyl(0.1, 0.15, 0.12, R(12, 8), true), mulc(pc, 0.85), { s: [1, 1, 0.9], p: [0, -0.02, 0.02], rag: 0.03 });
  } else if (cls === 'warrior') {   // 全罩頭盔：視縫、呼吸孔、頂上的稜
    part(B, 'metal', lathe([[0.0, 0.275], [0.065, 0.268], [0.112, 0.235], [0.134, 0.17], [0.136, 0.06], [0.13, -0.02], [0.112, -0.055]], R(14, 9)), STEEL, { s: [1, 1, 1.1] });
    part(B, 'metal', box(0.17, 0.016, 0.03), 0x0c0c0e, { p: [0, 0.122, -0.144] });
    part(B, 'metal', box(0.014, 0.25, 0.022), STEEL_D, { p: [0, 0.11, -0.146] });
    for (let k = 0; k < 3; k++) part(B, 'metal', box(0.012, 0.012, 0.02), 0x0c0c0e, { p: [0.05, 0.06 - k * 0.022, -0.139] });
    part(B, 'metal', box(0.016, 0.028, 0.27), STEEL_D, { p: [0, 0.272, 0.0] });
  } else if (cls === 'swordmaster') {   // 頭髮往後梳、髮髻、玩家色頭帶＋後面兩條帶子
    face(); hair();
    part(B, 'cloth', sph(0.045, 8, 6), HAIR, { s: [1, 0.9, 1], p: [0, 0.235, 0.05] });
    part(B, 'cloth', cyl(0.118, 0.118, 0.026, R(14, 9), true), pc, { s: [0.92, 1, 1.02], p: [0, 0.155, 0.002] });
    for (const sd of [-1, 1]) part(B, 'cloth', box(0.028, 0.2, 0.006), pc, { r: [0.3, 0, sd * 0.2], p: [sd * 0.025, 0.06, 0.13], rag: 0.03 });
  } else if (o.hat === false) { face(); hair(); part(B, 'cloth', sph(0.118, R(12, 9), R(8, 6), 0, TAU, Math.PI * 0.35, Math.PI * 0.45), HAIR, { r: [0.1, 0, 0], p: [0, 0.1, 0.012] });
  } else {   // 村民：草帽（寬帽沿、帽沿邊緣有點破）＋玩家色帽帶
    face(); hair();
    part(B, 'straw', lathe([[0.31, 0.175], [0.22, 0.19], [0.125, 0.205]], R(16, 10)), 0xc9a560, {});
    part(B, 'straw', lathe([[0.125, 0.2], [0.12, 0.28], [0.08, 0.31], [0.0, 0.318]], R(14, 9)), 0xc9a560, {});
    part(B, 'cloth', cyl(0.124, 0.126, 0.03, R(14, 9), true), pc, { p: [0, 0.22, 0] });
  }
  return B;
}

// ---------------- 名字牌 ----------------
function drawTag(cv, name, label, col, hp) {
  const x = cv.getContext('2d'), W = cv.width, H = cv.height, u = W / 256;
  x.clearRect(0, 0, W, H);
  const r = 10 * u; x.fillStyle = 'rgba(10,9,12,0.7)'; x.beginPath(); x.roundRect(2 * u, 2 * u, W - 4 * u, H - 4 * u, r); x.fill();
  x.strokeStyle = 'rgba(190,170,130,0.45)'; x.lineWidth = 1.5 * u; x.beginPath(); x.roundRect(5 * u, 5 * u, W - 10 * u, H - 10 * u, r * 0.7); x.stroke();
  x.fillStyle = '#' + new THREE.Color(col).getHexString(); x.beginPath(); x.roundRect(12 * u, 14 * u, 6 * u, 46 * u, 3 * u); x.fill();
  x.textBaseline = 'middle'; x.textAlign = 'left';
  const F = '"Noto Serif TC","Noto Serif CJK TC","PMingLiU","Songti TC",serif';
  x.font = `bold ${30 * u}px ${F}`; x.lineWidth = 4 * u; x.strokeStyle = 'rgba(0,0,0,0.7)'; x.strokeText(name, 26 * u, 27 * u, W - 38 * u); x.fillStyle = '#efe6d6'; x.fillText(name, 26 * u, 27 * u, W - 38 * u);
  x.font = `bold ${19 * u}px ${F}`; x.fillStyle = '#b9ad98'; x.fillText(label, 26 * u, 54 * u, W - 38 * u);
  const bx = 14 * u, by = 72 * u, bw = W - 28 * u, bh = 10 * u;   // 擋怪值條
  x.fillStyle = 'rgba(0,0,0,0.75)'; x.beginPath(); x.roundRect(bx - 2 * u, by - 2 * u, bw + 4 * u, bh + 4 * u, 4 * u); x.fill();
  if (hp > 0) { x.fillStyle = hp > 0.5 ? '#7fc95a' : hp > 0.25 ? '#d9b13a' : '#c9452e'; x.beginPath(); x.roundRect(bx, by, Math.max(bh, bw * hp), bh, 3 * u); x.fill(); }
}

// ================= 施法光環的 shader =================
// kind 'ring'：腳底法陣（平面 1.3 公尺見方）——內外兩圈細線、中間一圈刻出來的符文（慢慢轉）、內圈虛線反轉、六道短刻度
// kind 'helix'：開口圓筒（uv.x 繞一圈、uv.y 由下往上）上畫 3～4 條螺旋細絲，一段段亮光沿著絲往上爬
// dark＝一般混色的暗色描邊（墊在底下、比亮線粗一點），否則＝加法混色的亮線（芯 mix(玩家色, 白, 0.35)）
function auraMat(kind, dark, U, mob) {
  const K = mob ? 3 : 4, NR = mob ? 18 : 24;
  const common = `uniform vec3 uCol; uniform float uA, uT; varying vec2 vUv;
    float hs(float n) { return fract(sin(n * 127.1 + 311.7) * 43758.5453); }
    float ln(float x, float w, float aa) { return 1.0 - smoothstep(w, w + aa, abs(x)); }`;
  const ring = `
    void main() { vec2 p = (vUv - 0.5) * 1.3; float r = length(p), aa = max(fwidth(r), 1e-4) * 1.2, ang = atan(p.y, p.x);
      float W = ${dark ? '0.010' : '0.0032'};
      float m = ln(r - 0.405, W, aa) + ln(r - 0.468, W * 1.2, aa);
      // 符文：沿著圈分成 ${NR} 格，每格用雜湊挑 2～3 筆（直、橫、斜），整圈慢慢轉
      float a1 = ang + uT * 0.45, cs = a1 / 6.2831853 * ${NR.toFixed(1)}, ci = floor(cs), sm = (fract(cs) - 0.5) * (6.2831853 * 0.436 / ${NR.toFixed(1)}), tm = r - 0.4365;
      float h1 = hs(ci), h2 = hs(ci + 17.3), h3 = hs(ci + 41.9), box = step(abs(sm), 0.034) * step(abs(tm), 0.019);
      float g = ln(sm - (h1 - 0.5) * 0.04, W, aa) * step(0.25, h2);
      g = max(g, ln(tm - sign(h3 - 0.5) * 0.008, W, aa) * step(abs(sm), 0.012 + h1 * 0.02));
      g = max(g, ln(sm * 0.5 - tm * (h2 > 0.6 ? 1.0 : -1.0), W * 0.8, aa) * step(0.45, h3));
      g = max(g, ln(length(vec2(sm, tm) - vec2((h3 - 0.5) * 0.04, (h1 - 0.5) * 0.02)) - 0.006, W * 0.7, aa) * step(0.8, h2));
      m = max(m, g * box);
      // 內圈虛線（反方向轉）＋六道刻度
      float a2 = ang - uT * 0.8; m = max(m, ln(r - 0.33, W * 0.8, aa) * step(0.35, fract(a2 / 6.2831853 * 36.0)));
      float sp = abs(fract((ang + uT * 0.45) / 6.2831853 * 6.0) - 0.5) * 6.2831853 / 6.0 * r; m = max(m, ln(sp, W, aa) * step(0.335, r) * step(r, 0.395));
      ${dark ? `gl_FragColor = vec4(uCol * 0.025, clamp(m, 0.0, 1.0) * 0.85 * min(uA * 1.6, 1.0));`
             : `float fill = smoothstep(0.39, 0.41, r) * (1.0 - smoothstep(0.465, 0.48, r)) * 0.18;   // 兩線之間一層淡淡的底光（不是空心的）
                vec3 c = mix(uCol, vec3(1.0), 0.35) * m + uCol * fill; gl_FragColor = vec4(c * uA * 1.3, 1.0);`}
      #include <colorspace_fragment>
    }`;
  const helix = `
    void main() { float ph = vUv.x * ${K.toFixed(1)} - vUv.y * 1.35 - uT * 0.32, f = fract(ph) - 0.5, si = mod(floor(ph), ${K.toFixed(1)});
      float cw = 6.2831853 * 0.37 / ${K.toFixed(1)}, w = ${dark ? '0.011' : '0.0028'} / cw, aa = max(fwidth(ph), 1e-5), we = max(w, aa * 0.5);
      float l = (1.0 - smoothstep(we, we + aa, abs(f))) * (w / we);
      float dp = fract(vUv.y * 2.2 - uT * 0.9 + si * 0.37), dash = smoothstep(0.0, 0.12, dp) * (1.0 - smoothstep(0.45, 0.9, dp));
      float vf = smoothstep(0.0, 0.14, vUv.y) * (1.0 - smoothstep(0.62, 1.0, vUv.y));
      ${dark ? `gl_FragColor = vec4(uCol * 0.025, l * vf * 0.75 * min(uA * 1.6, 1.0));`
             : `vec3 c = mix(uCol, vec3(1.0), 0.3 * dash); gl_FragColor = vec4(c * l * vf * (0.35 + 0.95 * dash) * uA * 1.4, 1.0);`}
      #include <colorspace_fragment>
    }`;
  return new THREE.ShaderMaterial({ uniforms: U, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: dark ? THREE.NormalBlending : THREE.AdditiveBlending,
    polygonOffset: kind === 'ring', polygonOffsetFactor: -2, polygonOffsetUnits: -2,
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: common + (kind === 'ring' ? ring : helix) });
}

// ================= 人形 =================
export function createAvatar(opts = {}) {
  const cls = CLS[opts.cls] ? opts.cls : 'villager', C = CLS[cls], col = opts.color ?? 0x4a8cff, mob = !!opts.mobile;
  const pc = mixc(col, 0x1a1816, 0.28);   // 布料上的玩家色：稍微壓暗，跟黑暗奇幻的色調搭
  let name = String(opts.name ?? '');
  seed = 1 + Math.floor(Math.abs(col) % 9973);
  const obj = new THREE.Group(); obj.name = 'avatar';

  const MATS = {}, mat = k => (MATS[k] ||= mkMat(k, mob, col));
  const MATI = {}, matI = k => (MATI[k] ||= mkMat(k, mob, col));   // 效能：InstancedMesh（手、手臂、腿、靴子）用自己的一份材質——跟一般 Mesh 共用同一個材質時，three.js 每畫一次就要重新比對著色器（每格好幾次）；設定完全一樣，畫面不變
  const GEOS = [], meshFrom = (B, par) => { for (const k of Object.keys(B)) { const g = join(B[k]); GEOS.push(g); const m = new THREE.Mesh(g, mat(k)); par.add(m); } };
  meshFrom(buildBody(cls, pc, mob, opts), obj);
  const headPivot = new THREE.Group(); headPivot.position.set(0, NECK_Y, 0.01); obj.add(headPivot);
  meshFrom(buildHead(cls, pc, mob, opts), headPivot);
  const stoop = clamp(opts.age ?? 0, 0, 1); obj.rotation.order = 'YXZ'; obj.rotation.x = -0.16 * stoop; obj.scale.y = 1 - 0.05 * stoop;   // 劇情模式：老了駝背（整個人往前傾、矮一點，頭再往下）

  // 會動的部分：手指＋手掌、手臂、腿、靴子
  const fingGeo = sausage(mob ? 4 : 6, 1, 0.82, 0.22); fingGeo.scale(1, 1, 1);
  { const uv = fingGeo.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * 0.4, uv.getY(i) * 0.3); }
  const limbGeo = sausage(mob ? 7 : 10, 2, 0.8, 0.14);
  { const uv = limbGeo.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * 1.0, uv.getY(i) * 1.1); }
  const bootGeo = sph(1, mob ? 7 : 10, mob ? 4 : 5, 0, TAU, 0, Math.PI * 0.5); bootGeo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(bootGeo.attributes.position.count * 3).fill(1), 3));
  GEOS.push(fingGeo, limbGeo, bootGeo);
  const hand = new THREE.InstancedMesh(fingGeo, matI('skin'), NFH * 2);
  const arms = new THREE.InstancedMesh(limbGeo, matI(C.arm), 4), legs = new THREE.InstancedMesh(limbGeo, matI(C.leg), 4), boots = new THREE.InstancedMesh(bootGeo, matI(C.boot), 2);
  for (const m of [hand, arms, legs, boots]) { m.frustumCulled = false; obj.add(m); }
  for (let i = 0; i < NFH * 2; i++) hand.setColorAt(i, tmpC.set(SKIN));
  const foreC = C.fore === 'pc' ? pc : C.fore, bootC = C.boot === 'metal' ? STEEL_D : LEATHER_D;
  for (let s = 0; s < 2; s++) { arms.setColorAt(s * 2, tmpC.set(opts.robe && cls === 'mage' ? opts.robe : C.up)); arms.setColorAt(s * 2 + 1, tmpC.set(foreC)); legs.setColorAt(s * 2, tmpC.set(C.pants)); legs.setColorAt(s * 2 + 1, tmpC.set(cls === 'warrior' ? STEEL : cls === 'mage' ? LEATHER_D : mulc(C.pants, 0.9))); boots.setColorAt(s, tmpC.set(bootC)); }
  for (const m of [hand, arms, legs, boots]) m.instanceColor.needsUpdate = true;

  // 施法光環（V0.1.27）：腳底刻著符文的法陣圈＋3～4 條繞著身體往上轉的細絲；每樣都先墊一層一般混色的暗色描邊（亮背景也看得到），再疊加法混色的亮線
  const AU = { uCol: { value: new THREE.Color(col) }, uA: { value: 0 }, uT: { value: 0 } };
  const ringGeo = new THREE.PlaneGeometry(1.3, 1.3); ringGeo.rotateX(-Math.PI / 2);
  const helixGeo = new THREE.CylinderGeometry(0.4, 0.33, 1.85, mob ? 18 : 32, mob ? 6 : 12, true); helixGeo.translate(0, 0.95, 0); GEOS.push(ringGeo, helixGeo);
  const AURA = [auraMat('ring', true, AU, mob), auraMat('ring', false, AU, mob), auraMat('helix', true, AU, mob), auraMat('helix', false, AU, mob)];
  const ring = new THREE.Group(); ring.visible = false; obj.add(ring);
  AURA.forEach((m, i) => { const me = new THREE.Mesh(i < 2 ? ringGeo : helixGeo, m); me.renderOrder = 3 + (i & 1); if (i < 2) me.position.y = 0.02; me.frustumCulled = false; ring.add(me); });

  // 名字牌
  const cv = document.createElement('canvas'); cv.width = mob ? 192 : 256; cv.height = cv.width * 92 / 256;
  const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace; tex.minFilter = THREE.LinearFilter; tex.generateMipmaps = false;
  const tagMat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false, depthWrite: false });
  const tag = new THREE.Sprite(tagMat); tag.position.set(0, NAME_Y, 0); tag.renderOrder = 50;
  const TAG_W = 0.72, TAG_H = TAG_W * 92 / 256; tag.scale.set(TAG_W, TAG_H, 1); obj.add(tag); if (opts.noTag) tag.visible = false;
  const _wp = new V3(), _cp = new V3();
  tag.onBeforeRender = (r, s, cam) => {   // 名字牌大小跟距離走：近的不會擋臉、遠的不會小到看不見
    tag.getWorldPosition(_wp); cam.getWorldPosition(_cp); const k = Math.max(0.55, Math.pow(_wp.distanceTo(_cp) / 6, 0.85));
    tag.scale.set(TAG_W * k, TAG_H * k, 1); tag.updateMatrixWorld();
  };
  let tagHp = -1;
  const redrawTag = hp => { const q = Math.round(clamp(hp, 0, 1) * 40); if (q === tagHp) return; tagHp = q; drawTag(cv, name, opts.label ?? C.label, col, q / 40); tex.needsUpdate = true; };

  // ---- 目標與目前狀態 ----
  const tgt = new Float32Array(126), cur = new Float32Array(126);
  const loadRest = (arr, h) => { for (let i = 0; i < 21; i++) for (let k = 0; k < 3; k++) arr[(h * 21 + i) * 3 + k] = REST[h][i][k]; };
  loadRest(tgt, 0); loadRest(tgt, 1); cur.set(tgt);
  const st = { yaw: 0, pitch: 0, busy: 0, hp: 1, tYaw: 0, tPitch: 0, tBusy: 0, tHp: 1, dim: 0, t: 0, walk: 0, phase: 0, tPos: null, last: null, first: true };

  function setPose(p = {}) {
    if (Number.isFinite(p.yaw)) st.tYaw = p.yaw;
    if (Number.isFinite(p.pitch)) st.tPitch = clamp(p.pitch, -1.2, 1.2);
    if (Number.isFinite(p.busy)) st.tBusy = clamp(p.busy, 0, 1);
    if (Number.isFinite(p.blockHp)) st.tHp = clamp(p.blockHp, 0, 1);
    if (p.pos && Number.isFinite(p.pos[0])) st.tPos = (st.tPos || new V3()).set(p.pos[0], p.pos[1], p.pos[2]);
    if ('hands' in p) for (let h = 0; h < 2; h++) {
      const H = p.hands && p.hands[h];
      let ok = Array.isArray(H) && H.length >= 21;
      if (ok) for (let i = 0; i < 21 && ok; i++) { const q = H[i]; ok = !!q && Number.isFinite(q[0]) && Number.isFinite(q[1]) && Number.isFinite(q[2]); }
      if (ok) for (let i = 0; i < 21; i++) for (let k = 0; k < 3; k++) tgt[(h * 21 + i) * 3 + k] = H[i][k];
      else loadRest(tgt, h);
    }
    if (st.first) {   // 第一次：直接到位，不要從預設姿勢滑過去
      st.first = false; st.yaw = st.tYaw; st.pitch = st.tPitch; st.busy = st.tBusy; st.hp = st.tHp; st.dim = st.tHp <= 0.001 ? 1 : 0; cur.set(tgt);
      if (st.tPos) obj.position.copy(st.tPos);
    }
  }

  // ---- 每格更新 ----
  const m4 = new THREE.Matrix4(), q4 = new THREE.Quaternion(), sv = new V3(), UP = new V3(0, 1, 0);
  const a = new V3(), d = new V3(), e0 = new V3(), P = Array.from({ length: 42 }, () => new V3());
  const ax = new V3(), ay = new V3(), az = new V3(), S = new V3(), W = new V3(), E = new V3(), pole = new V3(), perp = new V3(), hipP = new V3(), knee = new V3(), ank = new V3();
  // 一段香腸：從 p0 到 p1，兩端各多伸出 ext（讓關節接起來）
  function seg(mesh, i, p0, p1, r, ext = 0) {
    d.subVectors(p1, p0); const len = d.length();
    if (len < 1e-5) { m4.makeScale(0, 0, 0); mesh.setMatrixAt(i, m4); return; }
    d.divideScalar(len); e0.copy(p0).addScaledVector(d, -ext); q4.setFromUnitVectors(UP, d); sv.set(r, len + ext * 2, r);
    m4.compose(e0, q4, sv); mesh.setMatrixAt(i, m4);
  }
  const wrap = x => Math.atan2(Math.sin(x), Math.cos(x));

  function update(dt = 1 / 60) {
    dt = clamp(dt, 0, 0.1); st.t += dt;
    const kH = 1 - Math.exp(-dt * 14), kY = 1 - Math.exp(-dt * 10), kS = 1 - Math.exp(-dt * 6);
    for (let i = 0; i < 126; i++) cur[i] += (tgt[i] - cur[i]) * kH;
    st.yaw += wrap(st.tYaw - st.yaw) * kY; st.pitch += (st.tPitch - st.pitch) * kY;
    st.busy += (st.tBusy - st.busy) * kS; st.hp += (st.tHp - st.hp) * kS;
    st.dim += ((st.tHp <= 0.001 ? 1 : 0) - st.dim) * kS;
    // 位置（有給 pos 才管）＋走路擺腿
    const before = st.last || obj.position.clone();
    if (st.tPos) obj.position.lerp(st.tPos, 1 - Math.exp(-dt * 10));
    const sp = dt > 0 ? Math.hypot(obj.position.x - before.x, obj.position.z - before.z) / dt : 0;
    st.last = (st.last || new V3()).copy(obj.position);
    st.walk += (clamp(sp / 1.4, 0, 1) - st.walk) * (1 - Math.exp(-dt * 5));
    st.phase += dt * (2 + sp * 4.5);

    obj.rotation.y = st.yaw; headPivot.rotation.x = st.pitch - 0.3 * stoop;

    for (let i = 0; i < 42; i++) P[i].set(cur[i * 3], cur[i * 3 + 1], cur[i * 3 + 2]).add(AVATAR_EYE);
    for (let h = 0; h < 2; h++) {
      const o = h * 21, io = h * NFH;
      for (let c = 0; c < FCONN.length; c++) seg(hand, io + c, P[o + FCONN[c][0]], P[o + FCONN[c][1]], FCONN_R[c], FCONN_R[c] * 0.55);
      // 手掌：從指根那一排（稍微往外）到手腕，壓扁；寬的那一端在指根
      ay.copy(P[o + 5]).add(P[o + 9]).add(P[o + 13]).add(P[o + 17]).multiplyScalar(0.25);   // 指根中心
      a.subVectors(ay, P[o]); const pl = a.length(); ax.subVectors(P[o + 17], P[o + 5]); const pw = ax.length();
      if (pl > 1e-4 && pw > 1e-4) {
        a.divideScalar(pl); const y = az.copy(a).negate();   // y 軸：指根 → 手腕
        ax.addScaledVector(y, -ax.dot(y)).normalize(); const z = d.crossVectors(ax, y);
        q4.setFromRotationMatrix(m4.makeBasis(ax, y, z)); e0.copy(ay).addScaledVector(a, 0.012);
        sv.set(pw * 0.5 + 0.011, pl + 0.012, 0.0145); m4.compose(e0, q4, sv); hand.setMatrixAt(io + NFH - 1, m4);
      } else { m4.makeScale(0, 0, 0); hand.setMatrixAt(io + NFH - 1, m4); }
      // 手臂：兩段 IK，手肘往下、往外、稍微往後
      const sd = h ? 1 : -1; S.set(sd * SH.x, SH.y, SH.z); W.copy(P[o]);
      d.subVectors(W, S); let dist = Math.max(d.length(), 0.05); d.normalize();
      const Lsum = L_UP + L_FORE;
      if (dist >= Lsum * 0.999) E.copy(S).addScaledVector(d, dist * L_UP / Lsum);   // 伸直（太遠就拉長）
      else {
        dist = Math.max(dist, Math.abs(L_UP - L_FORE) + 0.01);
        const x = (L_UP * L_UP - L_FORE * L_FORE + dist * dist) / (2 * dist), hh = Math.sqrt(Math.max(0, L_UP * L_UP - x * x));
        pole.set(sd * 0.5, -1, 0.35); perp.copy(pole).addScaledVector(d, -pole.dot(d));
        if (perp.lengthSq() < 1e-6) { perp.set(sd, 0, 0.3); perp.addScaledVector(d, -d.dot(perp)); }
        perp.normalize(); E.copy(S).addScaledVector(d, x).addScaledVector(perp, hh);
      }
      seg(arms, h * 2, S, E, C.rArm, C.rArm * 0.45); seg(arms, h * 2 + 1, E, W, C.rArm * 0.86, C.rArm * 0.3);
      // 腿：走路時前後擺、膝蓋往後彎
      const ph = st.phase + (h ? Math.PI : 0), sw = Math.sin(ph) * 0.42 * st.walk, bend = (0.08 + Math.max(0, Math.sin(ph + 1.3)) * 0.7) * st.walk + 0.04;
      hipP.set(sd * HIP.x, HIP.y, HIP.z);
      knee.set(sd * (HIP.x + 0.005), HIP.y - Math.cos(sw) * L_THIGH, HIP.z - Math.sin(sw) * L_THIGH);
      ank.set(sd * (HIP.x + 0.01), knee.y - Math.cos(sw - bend) * L_SHIN, knee.z - Math.sin(sw - bend) * L_SHIN);
      const lift = Math.max(0, 0.075 - ank.y); ank.y += lift; knee.y += lift * 0.5;
      seg(legs, h * 2, hipP, knee, 0.072, 0.03); seg(legs, h * 2 + 1, knee, ank, 0.056, 0.025);
      q4.setFromAxisAngle(UP, 0); a.set(ank.x, Math.max(0, ank.y - 0.075), ank.z - 0.035); sv.set(0.052, 0.085, 0.125); m4.compose(a, q4, sv); boots.setMatrixAt(h, m4);
    }
    for (const m of [hand, arms, legs, boots]) m.instanceMatrix.needsUpdate = true;

    // 施法發光：布料和手微微發出玩家色的光、法杖寶石變亮、腳底光圈
    const pulse = 0.82 + 0.18 * Math.sin(st.t * 9), bz = st.busy * pulse;
    for (const MM of [MATS, MATI]) for (const k in MM) { const m = MM[k]; if (k === 'gem') m.emissiveIntensity = 0.6 + bz * 2.2; else m.emissive.set(col).multiplyScalar(bz * (k === 'skin' ? 0.14 : k === 'cloth' ? 0.035 : 0.025)); }
    ring.visible = st.busy > 0.02; AU.uA.value = st.busy * pulse * (1 - st.dim * 0.6); AU.uT.value = st.t;
    // 擋怪值用完：變暗＋半透明
    const dim = st.dim, op = 1 - 0.45 * dim, shade = 1 - 0.5 * dim, tr = dim > 0.01;
    for (const MM of [MATS, MATI]) for (const k in MM) { const m = MM[k]; if (k !== 'gem') m.color.setScalar(shade); m.opacity = op; if (m.transparent !== tr) { m.transparent = tr; m.needsUpdate = true; } }
    tagMat.opacity = 1 - 0.35 * dim;
    redrawTag(st.hp);
  }

  function setName(n) { name = String(n ?? ''); tagHp = -1; redrawTag(st.hp); }

  function dispose() {   // 共用貼圖（布紋、皮革…）不釋放，其他都釋放
    obj.removeFromParent();
    for (const g of GEOS) g.dispose();
    for (const k in MATS) MATS[k].dispose(); for (const k in MATI) MATI[k].dispose();
    for (const m of AURA) m.dispose(); tagMat.dispose(); tex.dispose();
    for (const m of [hand, arms, legs, boots]) m.dispose();
  }

  update(0);
  return { obj, setPose, update, setName, dispose };
}
