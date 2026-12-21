// 手出法隨 電腦下載版：顯示設定分級（「電腦但低階」）
// 網頁版對電腦只有一種設定（反鋸齒開、解析度最高 2 倍、陰影開）；舊 Mac（Intel 內顯＋Retina 2 倍）會很吃力。
// 這裡依「顯示晶片名稱」決定起始等級，再依「遊戲中實測的 FPS」在下次開啟時升降（規則在 init 上面）。
//   等級只決定上限與預設（反鋸齒、解析度上限、陰影預設、特效量、新玩家預設畫質）；遊戲本來的即時自動降級（特效量、解析度最低 0.75 倍）照舊。
//   使用者自己在設定裡選的畫質、光影不會被蓋掉。
// 記錄檔：<設定資料夾>/gfx.json（刪掉＝重新判斷）。手動指定：--gfx-level=0～3。
'use strict';
const fs = require('node:fs');
const path = require('node:path');

const PROFILES = [
  { level: 0, name: '最低', aa: false, dprMax: 1, shadow: false, lowfx: true, quality: 'low' },
  { level: 1, name: '輕量', aa: false, dprMax: 1, shadow: false, lowfx: false, quality: 'low' },
  { level: 2, name: '均衡', aa: true, dprMax: 1.5, shadow: true, lowfx: false, quality: 'mid' },
  { level: 3, name: '全開', aa: true, dprMax: 2, shadow: true, lowfx: false, quality: 'high' },
];
const MAX = PROFILES.length - 1;

// 顯示晶片名稱（WebGL 的 renderer 字串，例如 "ANGLE (NVIDIA, NVIDIA GeForce RTX 4060 Laptop GPU Direct3D11 vs_5_0 ps_5_0, D3D11)"）→ [等級, 理由]
function classify(renderer) {
  const r = String(renderer || '');
  if (!r) return [2, '讀不到顯示晶片名稱'];
  if (/SwiftShader|llvmpipe|Software|Basic Render|WARP|softpipe/i.test(r)) return [0, '軟體繪圖'];
  let m;
  // Apple 晶片
  if ((m = r.match(/Apple M(\d+)( Pro| Max| Ultra)?/i))) return m[2] ? [3, `Apple M${m[1]}${m[2]}`] : [2, `Apple M${m[1]}`];
  if (/Apple (A\d+|GPU)/i.test(r)) return [2, 'Apple 晶片'];
  // NVIDIA
  if (/NVIDIA|GeForce|Quadro|NVS/i.test(r)) {
    if (/RTX|Titan|GTX\s*(1[06]\d\d|9[5-8]0)|Quadro\s*(RTX|P[2-6]\d00|T\d{3,4})|\bA\d{4}\b/i.test(r)) return [3, 'NVIDIA 獨立顯卡'];
    if (/G[TS]X?\s*[2-7]\d0|GT\s*\d{3,4}|\bNVS\b|GeForce\s*\d{3}M|9[46]00M/i.test(r)) return [1, 'NVIDIA 舊獨顯'];
    return [2, 'NVIDIA（入門／較舊）'];
  }
  // AMD／ATI
  if (/AMD|ATI|Radeon|FirePro/i.test(r)) {
    if (/RX\s*(4[6-9]0|5[5-9]0|5[5-9]00|6\d00|7\d00|9\d00|Vega)|Radeon\s*VII|Pro\s*(Vega|W[5-9]\d00|5[5-7]00M|5[3-6]00M)|Vega\s*(56|64)/i.test(r)) return [3, 'AMD 獨立顯卡'];
    if (/Radeon\s*HD|R[5-9]\s*M[23]\d\d|R[5-9]\s*2\d\d|FirePro|Mobility/i.test(r)) return [1, 'AMD 舊顯卡'];
    return [2, 'AMD（內顯／Radeon Pro 4xx～5xx）'];
  }
  // Intel
  if (/Intel/i.test(r)) {
    if (/Arc\(TM\)\s*(A|B)\d{3}|Arc\s*(A|B)\d{3}/i.test(r)) return [3, 'Intel Arc 獨立顯卡'];
    if (/Arc|Iris\(R\)\s*Xe|Iris\s*Xe|Xe\s*(Graphics|MAX)/i.test(r)) return [2, 'Intel 新內顯（Xe／Arc）'];
    if (/HD Graphics\s*(2000|2500|3000|4000|4[2-6]00|5000|5[23]00|6000)\b|Iris(\(TM\))?\s*(Graphics\s*)?(5100|6100)\b|HD Graphics(?!\s*[56P]\d\d)\s*(Direct3D|OpenGL|,|\)|$)|GMA/i.test(r)) return [0, 'Intel 很舊的內顯'];
    return [1, 'Intel 舊內顯（UHD／Iris Plus／HD 5xx～6xx）'];
  }
  return [2, '認不出來的顯示晶片'];
}

function load(file) { try { return JSON.parse(fs.readFileSync(file, 'utf8')) || {}; } catch (e) { return {}; } }
function save(file, data) { try { fs.mkdirSync(path.dirname(file), { recursive: true }); fs.writeFileSync(file + '.tmp', JSON.stringify(data, null, 1)); fs.renameSync(file + '.tmp', file); } catch (e) {} }
const median = a => { const s = [...a].sort((x, y) => x - y); return s.length ? s[s.length >> 1] : 0; };

// 開啟時呼叫：renderer＝顯示晶片名稱；force＝--gfx-level 指定的等級（沒有就 null）
//   回傳 { profile（給遊戲頁的設定）, state（記錄檔內容）, report(samples, refresh)（遊戲中的 FPS 回報）, done()（關閉時記到 history） }
// 升降規則（都是「下次開啟」才套用，因為反鋸齒要重建畫面才能換）：
//   - 一場累積 30 筆（每 2 秒一筆＝遊戲中 1 分鐘）以上才判斷，用整場的中位數；目標＝螢幕更新率（最高看 60）
//   - 中位數 < 目標 75% → 降一級，並記住「這一級不夠順」（cap＝降下去的那一級，不再自動升過去）
//   - 中位數 ≥ 目標 92% 且 60 筆以上、還沒到 cap → 升一級
//   - cap 不是永久的：可能只是那天電腦剛好在忙。在 cap 那一級連續順 3 場 → cap 放寬一級再試一次；
//     再被降回來的話，下次要連續順 6 場、12 場…才再試（真的跑不動的電腦不會一直被拉上去卡一場）
function init(file, renderer, force) {
  const st = load(file);
  const [auto, why] = classify(renderer);
  if (st.gpu !== renderer || typeof st.level !== 'number') {   // 第一次、或換了顯示晶片（外接顯卡、換電腦）：重新判斷
    st.gpu = renderer; st.auto = auto; st.why = why; st.level = auto; st.cap = MAX; st.quality = PROFILES[auto].quality; st.history = []; st.streak = 0; st.fails = 0; delete st.next;
  } else if (typeof st.next === 'number') {   // 上一場實測後決定的等級
    const next = Math.max(0, Math.min(MAX, st.next));
    if (next < st.level) { st.cap = Math.min(st.cap == null ? MAX : st.cap, next); st.fails = (st.fails || 0) + 1; st.streak = 0; }
    st.level = next;
  }
  delete st.next;
  if (st.cap == null) st.cap = MAX;
  if (!st.quality) st.quality = PROFILES[st.level].quality;   // 新玩家的預設畫質只決定一次（之後等級變動不會讓畫風自己換）
  save(file, st);
  const lv = force != null && force >= 0 && force <= MAX ? force : st.level;
  const p = PROFILES[lv];
  const profile = { level: lv, name: p.name, aa: p.aa, dprMax: p.dprMax, shadow: p.shadow, lowfx: p.lowfx, quality: force != null ? p.quality : st.quality, gpu: renderer, why: force != null ? '手動指定' : st.why };
  const all = [];
  let verdict = '';   // 這一場到目前為止的判斷：''（還不夠久）／slow／smooth／ok
  function report(samples, refresh) {
    if (force != null || !Array.isArray(samples)) return null;
    for (const v of samples) if (v > 0 && v < 1000) all.push(+v);
    if (all.length < 30) return null;
    const target = Math.min(refresh > 0 ? refresh : 60, 60), med = median(all);
    let next = st.level, note = '維持';
    if (med < target * 0.75) { verdict = 'slow'; if (st.level > 0) { next = st.level - 1; note = '太慢，下次降一級'; } else note = '太慢，但已經是最低';
    } else if (med >= target * 0.92 && all.length >= 60) { verdict = 'smooth'; if (st.level < st.cap) { next = st.level + 1; note = '很順，下次升一級'; }
    } else verdict = 'ok';
    st.next = next; st.last = { median: med, n: all.length, target, note, at: new Date().toISOString() };
    save(file, st);
    return st.last;
  }
  function done() {
    if (!st.last || force != null) return;
    if (verdict === 'smooth' && st.level >= st.cap && st.cap < MAX) {   // 在 cap 那一級很順：累積場數，夠了就放寬一級再試
      st.streak = (st.streak || 0) + 1;
      if (st.streak >= 3 * Math.pow(2, Math.max(0, (st.fails || 1) - 1))) { st.cap = Math.min(MAX, st.cap + 1); st.streak = 0; st.next = st.level + 1; st.last.note = '連續很順，下次再試高一級'; }
    } else if (verdict === 'slow' || verdict === 'ok') st.streak = 0;
    st.history = [...(st.history || []), { level: st.level, ...st.last }].slice(-10); save(file, st);
  }
  return { profile, state: st, report, done };
}

module.exports = { PROFILES, classify, init };
