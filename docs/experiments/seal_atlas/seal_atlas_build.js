// 法陣圖鑑：把 out/data.json＋out/img/*（DGX 渲染結果）組成單一檔案 seal_atlas.html（圖片 base64 內嵌）。
// 用法：node docs/experiments/seal_atlas/seal_atlas_build.js   （只讀檔、寫檔，不開瀏覽器）
const fs = require('fs'), path = require('path');
const DIR = __dirname, OUT = path.join(DIR, 'out');
const D = JSON.parse(fs.readFileSync(path.join(OUT, 'data.json'), 'utf8'));
const b64 = f => { if (!f) return ''; const p = path.join(OUT, f); if (!fs.existsSync(p)) return ''; const ext = path.extname(p).slice(1); return `data:image/${ext};base64,${fs.readFileSync(p).toString('base64')}`; };
const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const KIND = { outer: ['外環', '#ff8a3d'], inner: ['內環', '#3fd0ff'], mid: ['中層', '#ffd24a'], center: ['中心字', '#c58bff'], pattern: ['招式／元素圖樣', '#7dff9a'], aura: ['靈氣環', '#ff6fb0'], fx: ['元素特效（非圓環）', '#8892a0'], fill: ['底面', '#8892a0'], all: ['整張（單一著色器）', '#e8e2d2'], ring: ['疊陣的一圈', '#ff8a3d'] };
const EN = ['火', '冰', '雷', '風', '土', '金'];
const META = require('./seal_meta.js');
const kb = n => n < 0 ? '?' : n >= 1048576 ? (n / 1048576).toFixed(2) + ' MB' : (n / 1024).toFixed(1) + ' KB';

let html = '';
const sealsById = Object.fromEntries(D.seals.map(s => [s.id, s]));
// ── 總表（內環／外環簡表）──
let sum = '<table class="t"><tr><th>#</th><th>法陣</th><th>出現在哪</th><th>特效畫質</th><th>外環</th><th>內環</th><th>其他層</th><th>draw call（電腦／手機）</th><th>三角形</th></tr>';
META.order.forEach((id, i) => { const m = META.seals[id], s = sealsById[id]; if (!m) return;
  sum += `<tr><td>${i + 1}</td><td><a href="#${id}">${esc(m.name)}</a></td><td>${esc(m.where)}</td><td>${esc(m.q)}</td><td class="o">${esc(m.outer)}</td><td class="i">${esc(m.inner)}</td><td>${esc(m.other)}</td><td>${s && s.comp ? s.comp.calls : '—'}／${s && s.mob ? s.mob.calls : '—'}</td><td>${s && s.comp ? s.comp.tris.toLocaleString() : '—'}</td></tr>`; });
sum += '</table>';

// ── 每個法陣一區 ──
let secs = '';
for (const id of META.order) {
  const m = META.seals[id], s = sealsById[id]; if (!m) continue;
  secs += `<section id="${id}"><h2>${esc(m.name)}</h2><p class="meta"><b>出現在：</b>${esc(m.where)}<br><b>特效畫質：</b>${esc(m.q)}　<b>程式：</b><code>${esc(m.code)}</code><br><b>動畫：</b>${esc(m.anim)}<br><b>手機版：</b>${esc(m.mobile)}</p>`;
  if (m.note) secs += `<p class="note">${m.note}</p>`;
  if (!s || s.err || !s.comp) { secs += `<p class="err">渲染失敗：${esc(s && s.err || '沒有資料')}</p></section>`; continue; }
  secs += `<div class="row"><figure class="comp"><img src="${b64(s.comp.url)}"><figcaption><b>合成完成圖</b>（電腦版）draw call ${s.comp.calls}・三角形 ${s.comp.tris.toLocaleString()}・畫面覆蓋 ${(s.comp.cov * 100).toFixed(1)}%</figcaption></figure>`;
  for (const x of s.extra || []) if (x.url) secs += `<figure class="comp"><img src="${b64(x.url)}"><figcaption>${esc(x.name)}・draw call ${x.calls}</figcaption></figure>`;
  secs += '</div>';
  // 各層
  secs += '<h3>各層分解（同樣大小、深色背景；框的顏色＝種類）</h3><div class="grid">';
  s.layers.forEach((L, i) => { const lm = (m.layers || [])[i] || ['網格 ' + i, 'fx'], k = KIND[lm[1]] || KIND.fx;
    const tex = (L.tex || []).map(t => `${t.w}×${t.h}`).join('、') || '無（程序著色器／幾何）';
    const cap = `<b style="color:${k[1]}">【${k[0]}】</b>${esc(lm[0])}<br>貼圖 ${tex}・draw call ${L.calls ?? (L.visible ? '?' : 0)}・三角形 ${(L.tris ?? 0).toLocaleString()}${L.inst > 1 ? `（${L.triPer}×${L.inst} 實例）` : ''}<br>混色：${esc(L.blend)}${L.visible ? '' : '・<b>這個狀態不畫</b>'}`;
    if (L.url) secs += `<figure class="ly" style="border-color:${k[1]}"><img src="${b64(L.url)}"><figcaption>${cap}</figcaption></figure>`;
    else secs += `<figure class="ly noimg" style="border-color:${k[1]}"><div class="ph">${L.visible ? '（跟第一圈一樣，只列數字）' : '（不畫）'}</div><figcaption>${cap}</figcaption></figure>`;
    for (const bd of L.bands || []) { const kk = KIND[bd.kind] || KIND.fx;
      secs += `<figure class="ly band" style="border-color:${kk[1]}"><img src="${b64(bd.url)}"><figcaption><b style="color:${kk[1]}">【${kk[0]}】</b>${esc(bd.name)}<br><i>↑ 從上一張（同一個 draw call）照半徑 ${bd.r0}～${bd.r1} 切出來看，不是獨立的層</i></figcaption></figure>`; }
  });
  secs += '</div>';
  // canvas 貼圖
  if ((s.canv || []).length) {
    secs += `<h3>這個法陣用到的 canvas 貼圖（第一次建立時當場畫）</h3><div class="grid tex">`;
    s.canv.forEach((c, j) => { secs += `<figure class="tx"><img src="${b64(c.thumb)}"><figcaption>${c.w}×${c.h}・畫 ${c.ms} ms・記憶體 ${kb(c.w * c.h * 4)}（GPU 含 mipmap ${kb(c.w * c.h * 4 * 4 / 3)}）<br>存成檔：PNG ${kb(c.png)}／WebP q90 ${kb(c.webp)}</figcaption></figure>`; });
    secs += '</div><p class="small">貼圖是三通道資料（R＝線芯、G＝暗描邊、B＝柔光），著色器再上元素色；所以縮圖看起來是紅綠藍。</p>';
  }
  // 效能表
  const g = s.gpu || {};
  secs += `<h3>效能數字</h3><table class="t"><tr><th>層</th><th>種類</th><th>物件</th><th>幾何</th><th>三角形</th><th>實例</th><th>貼圖</th><th>混色</th><th>深度測試／寫入</th><th>著色器特徵</th><th>draw call</th><th>畫面覆蓋</th><th>手機版</th></tr>`;
  s.layers.forEach((L, i) => { const lm = (m.layers || [])[i] || ['網格 ' + i, 'fx'], k = KIND[lm[1]] || KIND.fx; const ML = s.mob && s.mob.layers[i];
    const feat = [L.fbm ? '雜訊（fbm／noise）' : '', L.loops ? `迴圈 ×${L.loops}` : '', L.fwidth ? 'fwidth 細線' : '', L.discard ? 'discard' : '', L.mat === 'ShaderMaterial' ? `自訂（${L.fsLen} 字）` : L.mat].filter(Boolean).join('、');
    const mob = ML ? `${(ML.tex || []).map(t => t.w + '²').join('、') || '—'}・${ML.triPer}×${ML.inst}${ML.visible ? '' : '（不畫）'}` : '—';
    secs += `<tr><td>${esc(lm[0])}</td><td style="color:${k[1]}">${k[0]}</td><td>${L.obj}</td><td>${L.geo}</td><td>${(L.tris ?? L.triPer * L.inst).toLocaleString()}</td><td>${L.inst}</td><td>${(L.tex || []).map(t => `${t.w}×${t.h}`).join('、') || '—'}</td><td>${esc(L.blend)}</td><td>${L.depthTest ? '測' : '不測'}／${L.depthWrite ? '寫' : '不寫'}</td><td>${esc(feat)}</td><td>${L.calls ?? '—'}</td><td>${L.cov != null ? (L.cov * 100).toFixed(1) + '%' : '—'}</td><td>${mob}</td></tr>`; });
  secs += `</table><p class="small">合計（電腦）：draw call ${s.comp.calls}、三角形 ${s.comp.tris.toLocaleString()}；手機版：draw call ${s.mob ? s.mob.calls : '?'}、三角形 ${s.mob ? s.mob.tris.toLocaleString() : '?'}。
    第一次建立 ${s.build1} ms（其中 canvas ${(s.canv || []).reduce((a, c) => a + c.ms, 0).toFixed(1)} ms，${(s.canv || []).length} 張）；第二次（物件池／快取）${s.build2} ms、新畫 canvas ${s.canv2 ?? 0} 張。
    第一次畫：貼圖上傳 ${g.upload} ms（${g.nTex} 張）＋編著色器 ${g.compile} ms＋畫 ${g.render1} ms；之後每次畫 ${g.render2} ms。手機版第一次建立 ${s.mob ? s.mob.build1 : '?'} ms（canvas ${s.mob ? s.mob.canv.length : '?'} 張：${s.mob ? s.mob.canv.map(c => c.w + '²').join('、') : ''}）。
    <i>（DGX CPU＋SwiftShader 軟體算圖量的；手機實機的 canvas 耗時約要乘 3～6，GPU 部分不能直接對照）</i></p>`;
  // 其他元素
  if ((s.strip || []).length) {
    secs += `<h3>其他元素（${m.stripNote || '只換顏色的就只放合成縮圖'}）</h3><div class="strip">`;
    for (const x of s.strip) { const nm = Array.isArray(x.el) ? x.el.map(e => EN[e]).join('＋') + '（融合）' : EN[x.el]; secs += x.url ? `<figure><img src="${b64(x.url)}"><figcaption>${nm}・dc ${x.calls}・新 canvas ${x.canv.length} 張 ${x.canv.reduce((a, c) => a + c.ms, 0).toFixed(0)} ms</figcaption></figure>` : `<figure><figcaption>${nm}：${esc(x.err)}</figcaption></figure>`; }
    secs += '</div>';
  }
  secs += '</section>';
}

// ── 預烘圖檔的節省估算 ──
let bake = '<table class="t"><tr><th>法陣</th><th>每一套 canvas</th><th>幾套（元素）</th><th>第一次畫 canvas（一套）</th><th>每格重畫？</th><th>改 WebP：解碼（一套）</th><th>上傳 GPU：canvas／WebP（一套）</th><th>記憶體（全部套數，RGBA＋mipmap）</th><th>WebP 檔案（全部套數）</th><th>KTX2（UASTC→ASTC）GPU 記憶體</th></tr>';
for (const id of META.order) { const s = sealsById[id], m = META.seals[id]; if (!s || !(s.canv || []).length || m.noBake) continue;
  const one = s.canv, sets = 1 + (s.strip || []).filter(x => x.canv && x.canv.length).length;
  const sum = f => one.reduce((a, c) => a + (c[f] > 0 ? c[f] : 0), 0);
  const px = one.reduce((a, c) => a + c.w * c.h, 0);
  bake += `<tr><td>${esc(m.name)}</td><td>${one.length} 張（${one.map(c => c.w + '²').join('、')}）</td><td>${sets}</td><td>${sum('ms').toFixed(1)} ms</td><td>否：畫一次後依「層＋元素＋解析度」快取</td><td>${sum('dec').toFixed(1)} ms</td><td>${sum('upC').toFixed(1)}／${sum('upW').toFixed(1)} ms</td><td>${kb(px * 4 * 4 / 3 * sets)}</td><td>${kb(sum('webp') * sets)}</td><td>${kb(px * 4 / 3 * sets)}</td></tr>`; }
bake += '</table>';

const tpl = fs.readFileSync(path.join(DIR, 'seal_atlas_tpl.html'), 'utf8');
const ov = b64(D.overview);
const page = tpl.replace('%%SUMMARY%%', sum).replace('%%SECTIONS%%', secs).replace('%%BAKE%%', bake).replace('%%OVERVIEW%%', ov)
  .replace('%%ENV%%', esc(`${D.env.renderer}／${D.env.gl}`)).replace(/%%(\w+)%%/g, (a, k) => (META.text && META.text[k]) || '');
fs.writeFileSync(path.join(DIR, 'seal_atlas.html'), page);
if (D.overview) fs.copyFileSync(path.join(OUT, D.overview), path.join(DIR, 'seal_atlas_overview.png'));
console.log('seal_atlas.html', (page.length / 1048576).toFixed(2), 'MB');
