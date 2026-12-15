// fx3d/cullfaces.js — 程式產生的場景：建好之後把「鏡頭到不了、永遠看不到」的三角形從幾何拿掉（V0.3.13，2026-12-15）
// 使用者：「去壓縮掉看不到的面 例如房子的背面不需要有之類的（所有畫質都要」。紀錄：docs/experiments/CULL_HIDDEN_V0313.md「程式產生的場景」。
// 哪些面看不到是在 DGX 用射線從「鏡頭到得了的每個位置」算出來的（assets/models/src_scene/cull_proc.py）；這裡只用三條保守的幾何規則，
//   規則刪掉的每一個三角形都必須落在射線算出來的「看不到」裡（tests/cull-dump.js 匯出後由 cull_proc.py check 比對，0 個例外才算過）：
//   1. back：單面材質、三角形的正面背對整個可到範圍（範圍是長方體，8 個角都在三角形平面後面 → 從範圍裡哪裡看都是背面，背面剔除本來就不畫）
//   2. ground：三個頂點都在地面（ground(x, z)）下面超過 eps（埋進土裡、地板裡）
//   3. solids：三個頂點＋重心都在另一個不透明方塊裡面（含表面；例：牆腳插進地板、上下疊的石塊、角石包住的牆角）。
//      鏡頭伸得進去的方塊（外框碰到可到範圍 reach＋0.1 m 近平面）不算：VR 頭伸進牆裡就看得到裡面（射線檢查抓到：洗臉台、塔、木屋木板）
// 用法：cullHidden(root, { region: [[x0,y0,z0],[x1,y1,z1]]（或好幾個長方體的陣列）, ground, solids: collectSolids(root, …), skip: o => bool }) → { before, after }
//   solids 的每一項：{ o（這個方塊自己的網格，不拿來擋自己）, inv（世界→方塊本地）, h（半邊長）}；合併幾何裡的方塊另外給 g＋t0～t1（自己的三角形範圍）。
//   一般 Mesh 跟 InstancedMesh 都可以；同一個幾何被好幾個網格／實例共用時，要每個都看不到才刪。會動的零件（門片）、透明的、雙面的用 skip 排除。
//   只改 index／屬性（刪三角形、非索引幾何把屬性一起壓縮），材質、位置、名稱都不動。
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _c = new THREE.Vector3(), _n = new THREE.Vector3(), _e1 = new THREE.Vector3(), _e2 = new THREE.Vector3(), _p = new THREE.Vector3(), _m = new THREE.Matrix4();

// 不透明、單一材質、會寫深度（擋得住視線）
export const opaqueMat = m => !!m && !Array.isArray(m) && !m.transparent && m.depthWrite !== false && !(m.alphaTest > 0) && m.colorWrite !== false && m.visible !== false;

// 收集「實心方塊」：BoxGeometry（還沒被換成別的幾何之前呼叫）→ 世界座標的反矩陣＋半邊長；pad＝往內縮（抖動過的方塊用）
const shown = o => { for (let p = o; p; p = p.parent) if (!p.visible) return false; return true; };
export function collectSolids(root, filter = () => true, pad = 0) {
  root.updateMatrixWorld(true); const out = [];
  root.traverse(o => { if (!o.isMesh || !shown(o) || o.isInstancedMesh || !o.geometry || o.geometry.type !== 'BoxGeometry' || !opaqueMat(o.material) || !filter(o)) return;
    const P = o.geometry.parameters; out.push({ o, inv: o.matrixWorld.clone().invert(), h: [P.width / 2 - pad, P.height / 2 - pad, P.depth / 2 - pad] }); });
  return out;
}
const inSolid = (S, p, eps) => { _p.copy(p).applyMatrix4(S.inv); return Math.abs(_p.x) <= S.h[0] + eps && Math.abs(_p.y) <= S.h[1] + eps && Math.abs(_p.z) <= S.h[2] + eps; };

export function cullHidden(root, opt = {}) {
  const { region = null, ground = null, gEps = 0.005, solids: solids0 = [], sEps = 0.001, skip = () => false } = opt;
  if (globalThis.__cullOff) return { before: 0, after: 0 };   // 測試用（tests/cull-proc-shot.html ?cull=0）：拍「刪之前」對照
  root.updateMatrixWorld(true);
  for (const S of solids0) if (!S.box) { const W = S.inv.clone().invert(); S.box = new THREE.Box3();
    for (let i = 0; i < 8; i++) S.box.expandByPoint(_p.set(i & 1 ? S.h[0] : -S.h[0], i & 2 ? S.h[1] : -S.h[1], i & 4 ? S.h[2] : -S.h[2]).applyMatrix4(W)); S.box.expandByScalar(sEps + 1e-6); }
  const boxes = !region ? [] : typeof region[0][0] === 'number' ? [region] : region;   // 一個長方體 [[x0,y0,z0],[x1,y1,z1]] 或好幾個（要背對每一個）
  // 鏡頭進得去的方塊不算實心（VR 頭可以伸進牆裡、近平面 0.1 m 也會切開表面）：外框碰到可到範圍（reach，預設＝region；往外加 0.1 m）的不用
  const reach = (opt.reach ? (typeof opt.reach[0][0] === 'number' ? [opt.reach] : opt.reach) : boxes).map(B => new THREE.Box3(new THREE.Vector3(...B[0]), new THREE.Vector3(...B[1])).expandByScalar(0.1));
  const solids = solids0.filter(S => !reach.some(B => B.intersectsBox(S.box)));
  const corners = boxes.length ? boxes.flatMap(B => [0, 1, 2, 3, 4, 5, 6, 7].map(i => new THREE.Vector3(B[i & 1][0], B[(i >> 1) & 1][1], B[(i >> 2) & 1][2]))) : null;
  const users = new Map();   // geometry → [{ o, M（世界矩陣）}]
  root.traverse(o => {
    if (!o.isMesh || !o.visible || o.isSkinnedMesh || !o.geometry || !o.geometry.attributes.position || o.geometry.isInstancedBufferGeometry || !opaqueMat(o.material) || skip(o)) return;
    for (let p = o; p; p = p.parent) if (skip(p)) return;
    let L = users.get(o.geometry); if (!L) users.set(o.geometry, L = []);
    if (o.isInstancedMesh) for (let k = 0; k < o.count; k++) { o.getMatrixAt(k, _m); L.push({ o, M: new THREE.Matrix4().multiplyMatrices(o.matrixWorld, _m) }); }
    else L.push({ o, M: o.matrixWorld.clone() });
  });
  // 幾何也被不在 root 裡（或被 skip）的網格用到 → 不動
  const shared = new Map(); root.traverse(o => { if (o.geometry) shared.set(o.geometry, (shared.get(o.geometry) || 0) + 1); });
  let before = 0, after = 0;
  for (const [g, L] of users) {
    const P = g.attributes.position, I = g.index ? g.index.array : null, nt = I ? I.length / 3 : P.count / 3;
    before += nt * L.length;
    const nOwners = new Set(L.map(u => u.o)).size;
    if (shared.get(g) !== nOwners) { after += nt * L.length; continue; }
    const hid = new Uint8Array(nt).fill(1);
    for (const { o, M } of L) {
      const flip = M.determinant() < 0, front = o.material.side === THREE.FrontSide, mine = solids.filter(S => S.o !== o);
      for (let t = 0; t < nt; t++) {
        if (!hid[t]) continue;
        const i0 = I ? I[t * 3] : t * 3, i1 = I ? I[t * 3 + 1] : t * 3 + 1, i2 = I ? I[t * 3 + 2] : t * 3 + 2;
        _a.fromBufferAttribute(P, i0).applyMatrix4(M); _b.fromBufferAttribute(P, i1).applyMatrix4(M); _c.fromBufferAttribute(P, i2).applyMatrix4(M);
        let h = false;
        if (corners && front) { _n.crossVectors(_e1.subVectors(_b, _a), _e2.subVectors(_c, _a)); if (flip) _n.negate(); const ln = _n.length();
          if (ln > 1e-12) { h = true; for (const c of corners) if (_n.dot(_p.subVectors(c, _a)) > -1e-4 * ln) { h = false; break; } } }
        if (!h && ground) h = _a.y < ground(_a.x, _a.z) - gEps && _b.y < ground(_b.x, _b.z) - gEps && _c.y < ground(_c.x, _c.z) - gEps;
        if (!h && mine.length) { const cx = (_a.x + _b.x + _c.x) / 3, cy = (_a.y + _b.y + _c.y) / 3, cz = (_a.z + _b.z + _c.z) / 3;
          for (const S of mine) { if (S.g === g && t >= S.t0 && t < S.t1) continue;   // 合併幾何裡同一個方塊自己的面
            const B = S.box; if (cx < B.min.x || cx > B.max.x || cy < B.min.y || cy > B.max.y || cz < B.min.z || cz > B.max.z) continue;
            if (inSolid(S, _a, sEps) && inSolid(S, _b, sEps) && inSolid(S, _c, sEps) && inSolid(S, _n.set(cx, cy, cz), sEps)) { h = true; break; } } }
        if (!h) hid[t] = 0;
      }
    }
    let keep = 0; for (let t = 0; t < nt; t++) if (!hid[t]) keep++;
    after += keep * L.length;
    if (keep === nt) continue;
    const LOG = globalThis.__cullLog;   // 測試（tests/cull-dump.html ?log=1）：刪掉的三角形（世界座標，每個實例一份）→ cull_proc.py check 比對射線結果
    if (LOG) for (const { M } of L) for (let t = 0; t < nt; t++) if (hid[t]) { const i0 = I ? I[t * 3] : t * 3, i1 = I ? I[t * 3 + 1] : t * 3 + 1, i2 = I ? I[t * 3 + 2] : t * 3 + 2;
      for (const i of [i0, i1, i2]) { _a.fromBufferAttribute(P, i).applyMatrix4(M); LOG.push(_a.x, _a.y, _a.z); } }
    if (I) { const J = new (I.constructor)(keep * 3); let k = 0; for (let t = 0; t < nt; t++) if (!hid[t]) { J[k++] = I[t * 3]; J[k++] = I[t * 3 + 1]; J[k++] = I[t * 3 + 2]; } g.setIndex(new THREE.BufferAttribute(J, 1)); }
    else for (const name of Object.keys(g.attributes)) { const A = g.attributes[name], s = A.itemSize, src = A.array, dst = new (src.constructor)(keep * 3 * s); let k = 0;
      for (let t = 0; t < nt; t++) if (!hid[t]) { dst.set(src.subarray(t * 3 * s, (t + 1) * 3 * s), k); k += 3 * s; }
      g.setAttribute(name, new THREE.BufferAttribute(dst, s, A.normalized)); }
    g.clearGroups(); g.userData.culled = (g.userData.culled || 0) + (nt - keep); g.computeBoundingBox(); g.computeBoundingSphere();
  }
  return { before, after };
}
