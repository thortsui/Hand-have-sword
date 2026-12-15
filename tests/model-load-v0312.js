// V0.3.12 建模稽核的遊戲載入測試：畫質 低／中／高／極高 各跑一次 開場（主選單背景街道）→ 按「開始」（假鏡頭）進劇情＝商店街＋森林（VR 場景），
//   另外在頁面裡直接載 15 種怪物（fx3d/glbmon.js createMonster）和 6 個人物（fx3d/chars.js loadChar），確認每個模型檔都載得到、建得出來。
// 驗收看數字：console 錯誤（pageerror＋console.error）數、HTTP 失敗的 .glb、實際抓的 .glb 清單（跟 lods.json 該級一致）、怪物／人物的網格數。不看截圖。
// 用法：node tests/model-load-v0312.js [port] [low,mid,high,ultra]   → 印每一級一行 JSON；全部通過最後印「全部通過」
// V0.3.14 混搭：每一項可以寫「建模+特效」，例如 low+high（建模低＋特效高）、ultra+low → 網址 ?q=<建模>&fq=<特效>；另外檢查抓的特效模組（快速版 fx3d/fxq／精美版）和卡片球旗標對不對
const http = require('http'), fs = require('fs'), path = require('path');
let pw; try { pw = require('playwright'); } catch (e) { pw = require(path.join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const ROOT = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8975), LVS = (process.argv[3] || 'low,mid,high,ultra').split(',');
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.css': 'text/css', '.wasm': 'application/wasm', '.task': 'application/octet-stream', '.bin': 'application/octet-stream', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.wav': 'audio/wav' };
const srv = http.createServer((q, r) => { let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (f.endsWith(path.sep) || f.endsWith('/')) f = path.join(f, 'index.html'); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); r.end(d); }); }).listen(PORT);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
const MAN = JSON.parse(fs.readFileSync(path.join(ROOT, 'assets/models/lods.json'), 'utf8')).models;
const ORDER = { low: ['l', 'm', 'h'], mid: ['m', 'h'], high: ['h'], ultra: ['u', 'h'] };
(async () => {
  const b = await pw.chromium.launch({ args: ARGS });
  let allOk = true;
  for (const item of LVS) {
    const [lv, fq0] = item.split('+'), fq = fq0 || { low: 'low', mid: 'mid', high: 'high', ultra: 'high' }[lv];
    const ctx = await b.newContext({ viewport: { width: 1280, height: 800 }, permissions: ['camera'], serviceWorkers: 'block' });
    const p = await ctx.newPage(), errs = [], glbs = new Set(), bad = [], fxm = new Set();
    p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0, 200)));
    p.on('console', m => { if (m.type() === 'error' && !/^INFO: /.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
    p.on('response', r => { const u = r.url(); if (/\.glb(\?|$)/.test(u)) { const k = u.split('/assets/models/')[1]; if (k) glbs.add(k.split('?')[0]); if (r.status() >= 400) bad.push(r.status() + ' ' + u); } const fm = u.match(/\/fx3d\/(?:(fxq|classic|fx1|fx2|lowpoly)\/)?(fire|ice|thunder|wind|earth|fusion|storm|stance|seal|dome)\.js/); if (fm) fxm.add((fm[1] || '') + '/' + fm[2]); });
    await p.goto(`http://127.0.0.1:${PORT}/index.html?q=${lv}${fq0 ? '&fq=' + fq : ''}`, { waitUntil: 'load' });
    await p.waitForFunction(() => window.__runeOK && document.getElementById('title').classList.contains('btns') && !document.getElementById('title').hidden, null, { timeout: 180000 });
    await p.waitForTimeout(4000);
    // 開始 → 劇情（商店街）＋VR 場景（森林）
    await p.evaluate(() => document.getElementById('tStart').click());
    await p.waitForTimeout(30000);
    // 直接載全部怪物、人物
    const mods = await p.evaluate(async () => {
      const out = { mon: {}, chars: {} };
      try { const m = await import('/fx3d/glbmon.js'); await m.preload(m.TYPES, false);
        for (const t of m.TYPES) { try { const o = m.createMonster(t); let n = 0; (o.root || o.group || o.obj || o).traverse && (o.root || o.group || o.obj || o).traverse(x => { if (x.isMesh) n++; }); out.mon[t] = m.has(t) ? n : 'fallback'; } catch (e) { out.mon[t] = 'ERR ' + e.message; } } } catch (e) { out.mon.err = e.message; }
      try { const c = await import('/fx3d/chars.js');
        for (const id of ['01-hero', '03-fiancee', '04-baker', '05-flower-girl', '06-crafter', '13-guard']) { try { const g = await c.loadChar(id); let n = 0; const r = g && (g.obj || g.root || g.scene || g); r && r.traverse && r.traverse(x => { if (x.isMesh || x.isSkinnedMesh) n++; }); out.chars[id] = n; } catch (e) { out.chars[id] = 'ERR ' + e.message; } } } catch (e) { out.chars.err = e.message; }
      return out;
    });
    await p.waitForTimeout(2000);
    const fxi = await p.evaluate(() => ({ card: !!globalThis.__fxqCard }));
    const fxList = [...fxm], fxqN = fxList.filter(x => x.startsWith('fxq/')).length, fineN = fxList.filter(x => !x.startsWith('fxq/')).length;
    const fxOk = fq === 'high' ? fxqN === 0 && fineN > 0 && !fxi.card : fxqN > 0 && fineN === 0 && fxi.card === (fq === 'low');
    // 該級應該抓的檔（lods.json）
    const want = new Set(Object.values(MAN).map(e => { for (const k of ORDER[lv]) if (e[k]) return e[k][0]; return null; }).filter(Boolean));
    const got = [...glbs].filter(g => !/^bench\//.test(g));
    const allLod = new Set(Object.values(MAN).flatMap(e => Object.values(e).map(x => x[0])));
    const wrong = got.filter(g => allLod.has(g) && !want.has(g));   // 載到 lods.json 裡別一級的檔＝畫質對應錯
    const monBad = Object.entries(mods.mon).filter(([k, v]) => typeof v !== 'number' || v === 0);
    const chBad = Object.entries(mods.chars).filter(([k, v]) => typeof v !== 'number' || v === 0);
    const ok = fxOk && errs.length === 0 && bad.length === 0 && monBad.length === 0 && chBad.length === 0 && wrong.length === 0;
    allOk = allOk && ok;
    console.log(JSON.stringify({ lv, fq, ok, fx_ok: fxOk, fx_card: fxi.card, fx_mods: fxList.sort().join(','), errors: errs.length, errs: errs.slice(0, 6), http_bad: bad, glb_count: got.length, wrong_level_files: wrong, mon: mods.mon, chars: mods.chars }));
    await ctx.close();
  }
  await b.close(); srv.close();
  console.log(allOk ? '全部通過' : '有失敗');
  process.exit(allOk ? 0 : 1);
})().catch(e => { console.error(e); srv.close(); process.exit(2); });
