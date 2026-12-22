// 上版前檢查：APP_VER、右上版本號、importmap 每個 ?v=、desktop/package.json 都是同一版（V0.3.41～V0.3.50 漏改過 importmap → 改過的特效檔會被手機快取擋住）
// 用法：node tests/ver-check.js
const fs = require('fs'), path = require('path'), R = path.join(__dirname, '..'), h = fs.readFileSync(path.join(R, 'index.html'), 'utf8');
const app = h.match(/const APP_VER = '([^']+)'/)[1], map = h.match(/<script type="importmap">(.*?)<\/script>/s)[1], bad = [];
const lab = h.match(/id="ver"[^>]*>(V[\d.]+)/)[1]; if (lab !== app) bad.push('右上版本號 ' + lab);
const vs = [...map.matchAll(/\?v=([^"]+)"/g)].map(m => m[1]); if (!vs.length || vs.some(v => v !== app)) bad.push('importmap ' + [...new Set(vs)].join('、'));
const d = 'V' + JSON.parse(fs.readFileSync(path.join(R, 'desktop/package.json'), 'utf8')).version; if (d !== app) bad.push('desktop/package.json ' + d);
console.log(bad.length ? `✗ APP_VER ${app}，不一致：${bad.join('；')}` : `✓ 版本號一致：${app}（importmap ${vs.length} 個）`); process.exit(bad.length ? 1 : 0);
