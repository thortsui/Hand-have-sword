// 驗證 _k／_uk 跟原檔的幾何、骨架、動畫完全一樣（只換了貼圖）：逐一比對每個 accessor 的數值、節點 TRS、材質數
// 用法：node tools/ktx2/verify_geom.mjs
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
import { NodeIO } from '@gltf-transform/core'; import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
const HERE = path.dirname(fileURLToPath(import.meta.url)), M = path.resolve(HERE, '../../assets/models');
const MAN = JSON.parse(fs.readFileSync(path.join(M, 'lods.json'), 'utf8')).models;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS); let bad = 0;
const eq = (a, b) => { if (!a || !b) return a === b; if (a.length !== b.length) return false; for (let i = 0; i < a.length; i++) if (a[i] !== b[i] && !(a[i] !== a[i] && b[i] !== b[i])) return false; return true; };
for (const [k, e] of Object.entries(MAN)) for (const [a, b] of [['h', 'hk'], ['u', 'uk']]) if (e[b]) {
  const A = (await io.read(path.join(M, e[a][0]))).getRoot(), B = (await io.read(path.join(M, e[b][0]))).getRoot();
  const aa = A.listAccessors(), ba = B.listAccessors(); let diff = aa.length !== ba.length ? 1 : 0;
  // 依「使用者（primitive 屬性名、動畫通道）」配對比較，不靠順序
  const sig = R => { const out = []; for (const m of R.listMeshes()) for (const p of m.listPrimitives()) { for (const s of p.listSemantics()) out.push(p.getAttribute(s).getArray()); if (p.getIndices()) out.push(p.getIndices().getArray()); }
    for (const an of R.listAnimations()) for (const s of an.listSamplers()) { out.push(s.getInput().getArray()); out.push(s.getOutput().getArray()); }
    for (const sk of R.listSkins()) if (sk.getInverseBindMatrices()) out.push(sk.getInverseBindMatrices().getArray());
    for (const n of R.listNodes()) out.push(Float32Array.from([...n.getTranslation(), ...n.getRotation(), ...n.getScale()]));
    return out; };
  const sa = sig(A), sb = sig(B); if (sa.length !== sb.length) diff++; else for (let i = 0; i < sa.length; i++) if (!eq(sa[i], sb[i])) diff++;
  if (A.listMaterials().length !== B.listMaterials().length || A.listTextures().length !== B.listTextures().length) diff++;
  const ktx = B.listTextures().filter(t => t.getMimeType() === 'image/ktx2').length;
  console.log(k, b, diff ? '!! 不同 ' + diff : '幾何／骨架／動畫／節點完全相同', `貼圖 ${ktx}/${B.listTextures().length} 是 KTX2`); bad += diff;
}
console.log(bad ? '有差異' : '全部相同'); process.exit(bad ? 1 : 0);
