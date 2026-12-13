const http = require('http'), fs = require('fs'), path = require('path'); const { chromium } = require(process.env.APPDATA + '/npm/node_modules/playwright');
const ROOT = 'D:/Documents/ThorWorkSpace/MR Sword game', PORT = 8972;
http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': f.endsWith('.js') ? 'text/javascript' : 'text/html' }); r.end(d); }); }).listen(PORT);
(async () => { const b = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }); const p = await b.newPage();
  await p.goto(`http://127.0.0.1:${PORT}/tests/forest2-view.html`); await p.waitForTimeout(500);
  const r = await p.evaluate(async () => { const THREE = await import('https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js'); const { buildForest } = await import('/fx3d/forest2.js'); const out = [];
    for (const d of [0, 1, 2, 3]) { const sc = new THREE.Scene(); const F = buildForest(sc, { detail: d, seed: 12345 }); const o = { d, grassClumps: 0, grassTris: 0, treeInst: 0, treeTris: 0, groundTris: 0, allTris: 0 };
      sc.traverse(m => { if (!m.isMesh) return; const g = m.geometry, n = (g.index ? g.index.count : g.attributes.position.count) / 3, k = m.isInstancedMesh ? m.count : 1; o.allTris += n * k;
        if (m.isInstancedMesh && m.material.side === THREE.DoubleSide) { o.grassClumps += k; o.grassTris += n * k; }
        else if (m.isInstancedMesh) { g.computeBoundingBox(); if (g.boundingBox.max.y - g.boundingBox.min.y > 4) { o.treeInst += k; o.treeTris += n * k; o.treeTrisEach = (o.treeTrisEach || []).concat(n); } }
        else if (m.frustumCulled === false && g.attributes.position.count > 20000) o.groundTris = n; });
      out.push(o); F.dispose(); } return out; });
  console.log(JSON.stringify(r)); await b.close(); process.exit(0); })();
