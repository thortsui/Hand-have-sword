# 殭屍模式新殭屍「魔紋石污染的石化殭屍」（第二階段，2026-12-20，分支 zombie-horde）

使用者選了概念圖 B（concept/B_runestone_petrified.png）。

## 建模（本機 Blender 4.3.2＋MCP）

- 產生：`assets/models/src_monsters/rune_zombie_build.py`（在 MCP 裡 `G={'LOD':'l'|'m'|'h'|'u', '__file__':...}; exec(...)`）
  → 呼叫既有的 `humanoid_from_body.py`（MPFB2 人體＋game_engine 骨架 → 擺姿勢 → 切成 11 個剛體零件）
  → 設定 `humanoid_cfg/rune_zombie.json`、配件 `humanoid_cfg/rune_zombie_acc.py`（石塊＋符文裂縫）。
- 對稱：身體用 MPFB 左右對稱的人體。**刻意不對稱（有標明）**：石化集中在右半身——右前臂整段石殼＋石拳、右上臂、右肩／胸／背、右臉、右小腿；左大腿一塊。設定檔 `special` 有寫原因。
- 姿勢：前傾 14°、頭往前 8°、雙臂往前伸（殭屍姿勢），都在真實關節範圍內。
- 符文裂縫：沿石塊稜線、身體表面的細長條（寬 1～2 公分），自發光紫色；遊戲裡只用自發光，不加光暈（「不要糊光」）。
- 動畫（24 格／秒，存在根節點 extras.clips）：走路 0～24（循環）、攻擊撲抓 25～45、被炸飛亂揮 46～58（循環）。

| 等級 | 人體來源 | 三角形 | 檔案大小 | 風格 |
|---|---|---:|---:|---|
| 低 `rune_zombie_l.glb` | proxy741 減面 ×0.5 | 921 | 148,508 B（0.15 MB） | 動漫 C：頂點色、toon、平面著色 |
| 中 `rune_zombie_m.glb` | proxy741 | 1,924 | 269,276 B（0.27 MB） | 動漫 C |
| 高 `rune_zombie.glb` | male1591（臉 500、前臂 300 面上限） | 4,560 | 386,076 B（0.39 MB） | 寫實：MeshStandardMaterial、平滑法線 |
| 極高 `rune_zombie_u.glb` | male_generic（各部位上限） | 10,022 | 698,868 B（0.70 MB） | 寫實 |

失敗／調整紀錄：
- 極高第一次沒限制面數＝31,710 面、1.23 MB，1100 隻＝3,500 萬面；第二次限制到 12,164 面時 CPU 降速 4 倍只剩 34.6 FPS；第三次 10,022 面 → 52.5 FPS。
- 高第一次 5,538 面（male1591 的臉 944 面）→ 限制臉 500、前臂 300 → 4,560。
- 石拳一開始太小（看起來像手套），放大 0.085 → 0.115 公尺。

## 遊戲裡（fx3d/zombie.js）

- `loadZombieModel(lv)`：用 lod.js `getGlb('zombie/rune_zombie', lv)` 下載這一級的檔 → 把全部零件合成一個幾何（頂點帶 `zpart` 零件編號、`zglow` 是不是裂縫）。
- **剛體零件的烘焙動畫貼圖（VAT）**：動畫每一格 × 11 個零件的「動畫矩陣 × 靜止矩陣反矩陣」存成一張 33×59 的浮點貼圖；頂點著色器用 `texelFetch` 取前後兩格內插。每隻殭屍只有一個實例屬性 `zf`（第幾格）。
- 整群仍是 **1 個 InstancedMesh（2 次繪製：殭屍＋腳下影子）**，沒有 SkinnedMesh。
- 動作：一般走路（步頻跟地面速度）；離車尾 2.6 公尺內換撲抓；被炸飛時亂揮；落地換回走路。
- 空格清單改成「永遠補最小的編號」，InstancedMesh 的 count 不會被零星的高編號撐大。
- 下載時機：lods.json 的 `zombie/rune_zombie` 有 `lazy: 1`，切畫質時的整批下載跳過它；按殭屍模式才下載（index.html `zbModel()`）。下載失敗就用舊的方塊殭屍。

## 效能（筆電 RTX 4060，ANGLE D3D11，1280×720；`node tests/zombie-horde-test.js low,mid,high,ultra docs/experiments/zombie_model/game`）

| 等級 | 數量 | 一隻面數 | 整群面數 | 繪製次數（全場／殭屍） | FPS | GPU ms | CPU ms／格 | CPU×4 FPS | CPU×4 ms | 殭屍更新 ms |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| 低 | 300 | 921 | 36.2 萬 | 12／2 | 60.3 | 1.51 | 0.29 | 60.3 | 1.82 | 0.07 |
| 中 | 500 | 1,924 | 129.0 萬 | 12／2 | 60.3 | 2.05 | 0.29 | 60.3 | 2.05 | 0.09 |
| 高 | 800 | 4,560 | 472.8 萬 | 12／2 | 60.3 | 3.26 | 0.37 | 60.3 | 2.69 | 0.20 |
| 極高 | 1,100 | 10,022 | 1,436.7 萬 | 12／2 | 60.3 | 9.62 | 0.51 | 52.5 | 3.15 | 0.28 |

（原始數字：game/horde_perf.json。手機上限 ×0.8，另有自動降量：真實 FPS 連續 2.5 秒低於 40 → 目標 ×0.85，最少一半。）
低階手機沒有實機數字；低級一隻 921 面、手機 240 隻＝約 22 萬面，比第一階段方塊殭屍（每隻約 300 面）多 3 倍，靠自動降量保底。

## 截圖（長邊 512）

game/rune_zombie_low.jpg、rune_zombie_mid.jpg、rune_zombie_high.jpg、rune_zombie_ultra.jpg

## 測試

- tests/zombie-horde-test.js：四級 48／48 通過（新增：0 模型載入、1 用的是新模型、3b 動畫貼圖走路／攻擊段）。
- tests/zombie-mode-test.js low：21／21。
- tests/early-access-test.js：20／20。
