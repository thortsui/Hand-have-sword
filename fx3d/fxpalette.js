// fx3d/fxpalette.js — 招式特效共用色表（2026-12-14）
// 使用者：「特效也需要有獨立的（為了能快速玩）」「要和精美版動畫是同一個配色」
// 這張表的每一個顏色都是「從精美版特效原本寫死的數值」原封不動抽出來的（來源寫在每一列後面），沒有另外訂顏色。
// 精美版（fx3d/classic/*、fx3d/seal.js、dome.js、stance.js）改成讀這張表，數值一樣 → 畫面一模一樣（tests/fxq-pal-check.js 逐像素比對）；
// 快速版（fx3d/fxq/）也只讀這張表。要改某一招的顏色 → 改這裡，兩版一起變。
// 顏色格式：[r, g, b]（0～1，線性值，跟原本著色器裡的 vec3 一樣）或 0xRRGGBB（原本就用 16 進位寫的地方）
// 每個元素都有：main 主色、sub 副色、hi 高光（亮芯）、dk 暗色（亮背景上的遮擋／描邊）

// ── 元素招式（球、彈、爆炸、衝擊環、光柱、漩渦、隕石）：各元素模組自己的主體色 ──
export const EL = [
  // 0 火：classic/fire.js 火焰溫度色帶 flameRamp（暗紅 → 橘紅 → 金黃 → 白熱）
  { main: [.93, .3, .04], sub: [1, .64, .18], hi: [1, .94, .74], dk: [.42, .05, .01] },
  // 1 冰：classic/ice.js 冰晶本體（深藍 → 冰藍 → 淺藍 → 冰白）
  { main: [.34, .68, .9], sub: [.55, .82, .96], hi: [.92, .97, 1], dk: [.03, .15, .3] },
  // 2 雷：classic/thunder.js 雷團（電紫 → 深紫 → 白芯 → 暗紫）
  { main: [.55, .32, 1], sub: [.26, .1, .6], hi: [1, .96, 1], dk: [.07, .02, .2] },
  // 3 風：classic/wind.js WCOL、WDEEP（亮背景遮擋色）、核心色。2026-12-14 使用者決定改綠（照概念圖 fx_C；原本淡藍 main .62,.82,1／sub .86,.95,1／dk .3,.42,.55）
  { main: [.42, .78, .55], sub: [.75, .95, .8], hi: [.95, 1, .96], dk: [.14, .32, .22] },
  // 4 土：classic/earth.js 岩石底色 base、碎土 grit、揚塵 uColA、大岩石 base；hot＝熔岩色帶 lava() 的中段
  { main: [0.4, 0.4, 0.395], sub: [0.36, 0.27, 0.18], hi: [0.86, 0.83, 0.78], dk: [0.22, 0.21, 0.2], hot: [1, .3, .03], hot2: [1, .68, .2] },
];

// ── 元素風暴、雙手砲、終焉、附屬特效：classic/storm.js 的 EL 表（c1 主色、c2 亮芯、dk 遮擋色）──
export const STORM = [
  { c1: [1.0, 0.40, 0.05], c2: [1.0, 0.86, 0.5], dk: [0.42, 0.07, 0.01] },
  { c1: [0.42, 0.80, 1.0], c2: [0.9, 0.98, 1.0], dk: [0.06, 0.26, 0.5] },
  { c1: [0.62, 0.36, 1.0], c2: [0.96, 0.9, 1.0], dk: [0.2, 0.06, 0.46] },
  { c1: [0.55, 0.96, 0.80], c2: [0.93, 1.0, 0.97], dk: [0.12, 0.38, 0.32] },
  { c1: [0.86, 0.60, 0.24], c2: [1.0, 0.9, 0.6], dk: [0.34, 0.2, 0.07] },
];

// ── 沙暴、龍捲風的漏斗殼：classic/storm.js buildAirFunnel 的 col（lo 暗面、hi 亮面、dk 遮擋）──
export const FUNNEL = {
  sand: { lo: [.50, .38, .22], hi: [.95, .83, .60], dk: [.36, .26, .14] },
  wind: { lo: [.36, .62, .46], hi: [.85, .98, .88], dk: [.16, .34, .24] },   // 2026-12-14 改綠系（跟風系招式協調；原本灰白 lo .62,.66,.72／hi .98,.99,1／dk .4,.45,.53）
};

// ── 雙屬性融合大招：classic/fusion.js 各招寫死的顏色（core 亮芯、halo 外光、ink 暗描邊、hotA／hotB 熔岩、flash 閃光、glow 光團）──
export const FUSE = {
  steam: { body: [0.8, 0.82, 0.86], hot: [1, 0.38, 0.08], cold: [0.35, 0.78, 1], sparkCore: 0xfff0c0, sparkHalo: 0xff6a12 },   // 蒸氣爆炸：白蒸氣、冰火兩色
  plasma: { core: 0xfdfbff, halo: 0x6a3cff, coreB: 0xf6fcff, haloB: 0x2a6cff, inkB: 0x14247e },                             // 電漿爆：紫電＋藍電
  iceStorm: { flash: 0xb8a8ff, core: 0xfcfaff, halo: 0x6a5cff },                                                          // 冰晶雷暴
  magnet: { core: 0xfcfaff, halo: 0x7a48ff },                                                                               // 磁暴岩
  lava: { trailCore: 0xffd890, trailHalo: 0xff4a08, hotA: 0xd8280a, hotB: 0xffd27a, chunkB: 0xffc060, sparkHalo: 0xff5a10 }, // 熔岩爆
  glacier: { flash: 0xffffff, glow: 0xf4fbff },                                                                             // 冰岩崩
  quake: { core: 0xfff2d0, halo: 0xff6410, ink: 0x3a1404, glow: 0xfff0d8 },                                                // 巨岩爆
  blizzard: { core: 0xe2fbec, ground: 0x9cc8c4, wind: 0x7fdca8, snow: 0x6c9c9a, ink: 0x1e4a44, mist: [0.6, 0.78, 0.72], mistShade: [0.6, 0.78, 0.74] },   // 暴風雪：2026-12-14 使用者要「加一點綠」（冰藍＋風綠混合）→ 風帶改風綠（原 0xb8cde4）、地面霜偏青綠（原 0xa8bcd4）、描邊偏青（原 0x1e4a6a）；雪霧 mist／mistShade 偏青綠（原 0.66,0.72,0.82／0.66,0.72,0.84）、雪片外光偏青（原 0x6f86a8）、雪絲核心 core 帶一點風綠（原 0xffffff 純白）；冰片維持冰藍
};

// ── 手心法印、連印疊陣、結界法陣：fx3d/seal.js COL（0 火 1 冰 2 雷 3 風 4 土 5 金／陣）──
export const SEAL = [0xff6a1a, 0x8fd8ff, 0x9b7bff, 0x9ef0d8, 0xe6b04a, 0xc8a860];
// ── 落地半球：fx3d/dome.js COL（火、冰、雷、風、土、金）──
export const DOME = [0xff7a26, 0x7cc8ff, 0x9a6cff, 0x3ef0b4, 0xe8a24e, 0xffc850];
// ── 劍氣：fx3d/stance.js EL_COL（edge 刃緣亮色、main 主色、deep 深色、dark 暗描邊）──
export const STANCE = [
  { edge: [1, 0.86, 0.55], main: [1, 0.45, 0.1], deep: [0.55, 0.08, 0.02], dark: 0x2a0800 },   // 火
  { edge: [0.82, 0.97, 1], main: [0.36, 0.82, 1], deep: [0.1, 0.38, 0.72], dark: 0x06182c },   // 冰（偏青藍）
  { edge: [0.9, 0.8, 1], main: [0.66, 0.38, 1], deep: [0.34, 0.1, 0.75], dark: 0x16062c },      // 雷（偏紫）
  { edge: [0.95, 1, 0.97], main: [0.55, 0.95, 0.8], deep: [0.2, 0.55, 0.5], dark: 0x08241c },   // 風
  { edge: [1, 0.9, 0.62], main: [0.9, 0.62, 0.28], deep: [0.4, 0.27, 0.14], dark: 0x1c1208 },   // 土
];
// ── 六七衝鋒的金色：fx3d/stance.js GOLD_FS 的 gold、光軌暗描邊 dark ──
export const GOLD = { main: [1, .7, .2], dark: 0x2a1600 };

// 小工具：著色器字串用（[r,g,b] → "vec3(r,g,b)"），數值跟原本寫死的一樣
export const glsl3 = c => `vec3(${c.map(v => { const s = String(+v); return s.includes('.') ? s : s + '.'; }).join(',')})`;

// ══════════════ 三種精美風格各一張表（2026-12-14 使用者：「1 號、2 號也抽成色表，快速版跟著玩家選的風格配色」）══════════════
// classic＝上面那幾張；fx1、fx2 的數值一樣是從各自的模組原封不動抽出（fx1/fx2 的風系維持原本的顏色，沒有改綠）
// 快速版（fx3d/fxq/core.js）依遊戲設定的風格（globalThis.__fxStyle，index.html 設；沒有就看 localStorage runeFxVer）挑一張
const cp = o => JSON.parse(JSON.stringify(o));
// fx1、fx2 的暴風雪維持原色（沒有改綠）
const FX1_FUSE = cp(FUSE); FX1_FUSE.blizzard = { core: 0xffffff, ground: 0xa8bcd4, wind: 0xb8cde4, snow: 0x6f86a8, ink: 0x1e4a6a }; Object.assign(FX1_FUSE.iceStorm, { flash: 0xa8c0ff, core: 0xf8fbff, halo: 0x6a86ff, ink: 0x18245e }); Object.assign(FX1_FUSE.magnet, { core: 0xfbf6ff, halo: 0x9a5cff, ink: 0x2a0e5e });
const FX2_FUSE = cp(FUSE); FX2_FUSE.blizzard = { core: 0xffffff, ground: 0xa8bcd4, wind: 0xb8cde4, snow: 0x6f86a8, ink: 0x1e4a6a }; Object.assign(FX2_FUSE.magnet, { hotA: 0x5a22ff, hotB: 0xe6dcff }); Object.assign(FX2_FUSE.quake, { halo: 0xff7a18, ink: 0x2a1004 }); Object.assign(FX2_FUSE.blizzard, { wind: 0x7cc0e8, snow: 0x8ab8d8 });
FX2_FUSE.elem = [   // fx2/fusion.js：融合招的元素細絲色（core 亮芯、halo 外光、ink 墨色描邊）
  { core: 0xfff0c8, halo: 0xff5a10, ink: 0x3a0e02 }, { core: 0xf2fdff, halo: 0x4cc4ff, ink: 0x0a2a46 }, { core: 0xfbf6ff, halo: 0x7a50ff, ink: 0x2a0c6e },
  { core: 0xffffff, halo: 0xa8c4e4, ink: 0x1c2836 }, { core: 0xfff0cc, halo: 0xff9a32, ink: 0x2e1404 }];
export const PALS = {
  classic: { EL, STORM, FUNNEL, FUSE },
  fx1: {   // 1 號：精緻寫實版
    EL: [
      { main: [.98, .37, .05], sub: [1, .66, .2], hi: [1, .9, .66], dk: [.2, .035, .012], mid: [.7, .13, .02] },   // fx1/fire.js ramp（五段）
      { main: [.34, .68, .9], sub: [.55, .82, .96], hi: [.92, .97, 1], dk: [.03, .15, .3] },                         // fx1/ice.js（跟 classic 一樣）
      { main: [.42, .38, 1], sub: [.16, .12, .5], hi: [1, .96, 1], dk: [.04, .03, .14] },                            // fx1/thunder.js 雷團
      { main: [.72, .87, .84], sub: [.9, .97, .95], hi: [1, 1, 1], dk: [.22, .29, .28] },                            // fx1/wind.js WCOL 銀綠、WDEEP、核心
      { main: [0.25, 0.228, 0.21], sub: [0.36, 0.27, 0.18], hi: [0.74, 0.65, 0.52], dk: [0.36, 0.3, 0.23], hot: [1, .3, .03], hot2: [1, .68, .2] },   // fx1/earth.js 深色岩、碎土、黃褐塵土 uColA／uColB、熔岩
    ],
    STORM: cp(STORM),   // fx1/storm.js EL（數值跟 classic 一樣，各自一份）
    FUNNEL: { sand: { lo: [.36, .26, .15], hi: [.88, .74, .52], dk: [.24, .17, .1] }, wind: { lo: [.42, .45, .5], hi: [.95, .97, 1], dk: [.24, .27, .32] } },   // fx1/storm.js buildAirFunnel
    FUSE: FX1_FUSE,
  },
  fx2: {   // 2 號：暗黑符文版
    EL: [
      { main: [1, .4, .07], sub: [.5, .05, .01], hi: [1, .78, .42], dk: [.03, .027, .03] },                          // fx2/fire.js 黑曜石刃＋熔岩細縫
      { main: [.16, .42, .6], sub: [.55, .92, 1], hi: [.75, .97, 1], dk: [.01, .035, .06] },                         // fx2/ice.js 深冰＋裂紋光
      { main: [.5, .3, 1], sub: [.62, .5, 1], hi: [.88, .84, 1], dk: [.028, .024, .038] },                           // fx2/thunder.js EMB、邊光、HOT、黑岩
      { main: [.70, .93, .84], sub: [.86, .95, 1], hi: [1, 1, 1], dk: [.03, .045, .045] },                           // fx2/wind.js WCOL 冷薄荷白、WDEEP 墨黑
      { main: [0.4, 0.4, 0.395], sub: [0.36, 0.34, 0.32], hi: [0.86, 0.83, 0.78], dk: [.03, .018, .01], hot: [1, .48, .1], hot2: [1, .76, .38] },   // fx2/earth.js 岩、灰燼 ASH_A、塵土、裂縫墨色、琥珀熔光
    ],
    STORM: cp(STORM),
    FUNNEL: { sand: { lo: [0.9, 0.68, 0.32], hi: [1, 0.9, 0.62], dk: [.3, .22, .12] }, wind: { lo: [0.35, 0.92, 0.62], hi: [0.82, 1, 0.9], dk: [.03, .035, .035] } },   // fx2/storm.js 漏斗符文 col／col2、粒子暗色
    FUSE: FX2_FUSE,
  },
};
