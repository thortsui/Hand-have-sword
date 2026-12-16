// 把「遊戲裡現在的手」做出來給 Blender 對照用：讀 WebXR generic-hand right.glb，直接跑 index.html 裡的 vrhLowPoly（從原始碼抓出來執行，不是重寫）→ 約 680 面
// 輸出 JSON：pos（每面 3 個頂點，非索引）、ji（每頂點 4 個骨頭編號）、jw（權重）、joints（25 個骨頭名稱）
// 用法：node assets/models/hand/src/old_lowpoly.mjs <輸出.json>
import fs from 'fs'; import path from 'path'; import { fileURLToPath, pathToFileURL } from 'url';
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../..');
const THREE = await import(pathToFileURL(path.join(root, 'app/www/vendor/cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js')).href);
const GLB = path.join(root, 'app/.cache/vendor/cdn.jsdelivr.net/npm/@webxr-input-profiles/assets@1.0/dist/profiles/generic-hand/right.glb');
const b = fs.readFileSync(GLB), jl = b.readUInt32LE(12), J = JSON.parse(b.slice(20, 20 + jl).toString()), bin = b.slice(20 + jl + 8);
const acc = i => { const a = J.accessors[i], bv = J.bufferViews[a.bufferView], n = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 }[a.type], T = { 5126: Float32Array, 5121: Uint8Array, 5123: Uint16Array }[a.componentType];
  const off = bin.byteOffset + (bv.byteOffset || 0) + (a.byteOffset || 0); return new T(bin.buffer.slice(off, off + a.count * n * T.BYTES_PER_ELEMENT)); };
const pr = J.meshes[0].primitives[0], g = new THREE.BufferGeometry();
g.setAttribute('position', new THREE.BufferAttribute(acc(pr.attributes.POSITION), 3)); g.setAttribute('skinIndex', new THREE.BufferAttribute(acc(pr.attributes.JOINTS_0), 4));
g.setAttribute('skinWeight', new THREE.BufferAttribute(acc(pr.attributes.WEIGHTS_0), 4)); g.setIndex(new THREE.BufferAttribute(acc(pr.indices), 1));
const src = fs.readFileSync(path.join(root, 'index.html'), 'utf8'), s0 = src.indexOf('function vrhLowPoly('), s1 = src.indexOf('\n}\n', s0) + 2;
const VRH_SKIN = 0xa48a7a, vrhLowPoly = new Function('THREE', 'VRH_SKIN', src.slice(s0, s1) + '\nreturn vrhLowPoly;')(THREE, VRH_SKIN);
const joints = J.skins[0].joints.map(k => J.nodes[k].name), lp = vrhLowPoly(g, 680, k => joints[k]);
const out = { tris: lp.attributes.position.count / 3, pos: Array.from(lp.attributes.position.array), ji: Array.from(lp.attributes.skinIndex.array), jw: Array.from(lp.attributes.skinWeight.array), joints };
fs.writeFileSync(process.argv[2] || 'old_lowpoly.json', JSON.stringify(out)); console.log('三角形', out.tris);
