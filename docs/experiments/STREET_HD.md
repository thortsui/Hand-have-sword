# 寫實商店街（畫質高、極高）加新內容：窗戶、木箱 X 木條、相鄰房子不同牆色

2026-12-14。使用者：「高清建模也要記得替換新的」——動漫 C 第二版加的東西（窗戶、X 木條、多色牆），寫實的高、極高也要有。
之後使用者說「直接上版不要吵我」→ 不等看圖，數字合格就好（真懸空 0、新零件沒有共面、遊戲內高／極高 console 錯誤 0）。
另一條使用者規則（同日）：「兩個面只能互相插入或者相交 覆蓋 不能在同一個座標位置疊起來」。

## 工具
- `assets/models/src_lod/make_street_hd.py`（檔頭有完整說明）：
  1. Blender MCP 段：讀改之前的備份 `assets/models/street/old/V0.3.11/street.glb`，用 `anime_c_enhance.py` 同一套擺窗（射線確認整扇窗在同一面牆上、零件插進牆、只做右半邊再鏡像）、木箱 X 條 → `work/street_hd/parts_h／u.npz`。
  2. `write`：把零件寫成新節點 `hd_decor`（每個材質一個 primitive，位置 float32、法線 int8，同位置頂點合併），沿用 street.glb 的寫實材質與貼圖（UV 依公尺投影，密度量原本同材質三角形的中位數，再除以材質的 KHR_texture_transform 縮放）；灰泥依世界 x 每 7 m 一段＋南北錯開換成「原材質 × 色調」的新材質 `plaster_*_t<k>`（貼圖不變，頂點共用、只分索引）。
- 參數：`anime_c_rules.json` 的 `street_hd`（高：百葉 60%、花台 50%；極高：百葉 80%、每扇花台、窗框／窗台／百葉正面倒角 8 mm）。
- 動漫版的來源也改成備份（`anime_c_rules.json` models.street/street.src），不然會從已經加了窗戶的 street.glb 再加一次（第一次重跑動漫版就疊了兩次：窗只放得下 14 扇、底面 16.5 萬）。

## 不共面（使用者規則）
窗戶每個零件的前後面、端面錯開 2～6 mm，相接處插進去：左右框整高、上下框插進左右框 6 mm 且上下緣少 3 mm、前面薄 3 mm；玻璃插進窗框 4 mm、窗格 2 mm；橫窗格比直的前後各薄 3～1 mm；窗台上緣插進窗框 5 mm；所有零件背面在牆裡（−4～−16 mm），牆面在 0。
木箱 X 斜條：背面插進立柱 8／12 mm、第二條前面多 3 mm、短 3 mm。花台伸到 30 cm、花長在窗台前面（不插進窗台）。森林的陰影面片：離地 3 cm、每片高度再錯開 3 mm（坡上插進地面＝相交，可以）。

## 坑
| # | 做法 | 結果 | 改法 |
|---|---|---|---|
| 1 | 窗戶零件照動漫第一版的尺寸（框、玻璃、窗格都從 −1 cm 到 +x，上下框伸到左右框外緣） | 新零件跟別的面共面 1,112 組三角形（玻璃×窗框 728、窗台×花 256、X 條×立柱） | 每個零件前後、端面錯開 2～6 mm、相接處插進去；花台伸到 30 cm、花長在窗台前面；X 條背面插進立柱 8／12 mm |
| 2 | 上下框插進左右框 4 mm＝玻璃也 4 mm | 端面又共面 294 組 | 上下框 6 mm、玻璃 4 mm、窗格 2 mm |
| 3 | hd_decor 位置量化成 int16（整條街 200 m → 一格 3 mm） | 故意錯開的 2～6 mm 被量化吃掉，共面 294 組沒變 | 位置改存 float32（+0.2 MB）；修完新零件共面 0 |
| 4 | 動漫版的來源用 street.glb | 寫實版已經加了窗戶 → 動漫版窗戶疊兩次（只剩 14 扇放得下、底面 16.5 萬） | 動漫版來源改成備份 `street/old/V0.3.11/street.glb` |

## 結果（`assets/concept/anime-v1/ingame/street_高清_對照.jpg`：高 改前／改後、極高 改前／改後）
| | 高 改前 | 高 改後 | 極高 改前（沒有 _u，退回高） | 極高 改後（street_u） |
|---|---:|---:|---:|---:|
| 三角形（glb） | 152,908 | 177,916 | 152,908 | 193,644 |
| 檔案 | 11.67 MB | 13.09 MB | 11.67 MB | 13.94 MB |
| draw call（街頭／廣場／巷口） | 546／477／389 | 587／518／417 | 546／477／389 | 587／518／417 |
| 每格耗時（SwiftShader，3 鏡頭平均；跟懸空檢查同時跑，有雜訊） | 499 ms | 554 ms | 709 ms | 741 ms |
| 真懸空（scene_realism R01） | 0 | 0 | — | 0 |
| 共面三角形對（R20，整個場景） | 22,480 | 22,480（新零件 0） | — | 22,480（新零件 0） |
| 新零件跟場景的共面（同 R20 條件） | — | 0 | — | 0 |
| 遊戲內 console 錯誤 | 0 | 0 | 0 | 0 |

- 窗：高 182 扇、極高 185 扇；木箱 X 條 6 個；灰泥分色多出 59 個 primitive（同一份頂點、只分索引）。
- 整級下載量（lods.json）：高 55.1 → 56.5 MB、極高 75.9 → 78.1 MB。
- 舊檔備份：`assets/models/street/old/V0.3.11/street.glb`（同時是寫實與動漫版的來源）。
- 整條街原本就有的共面（改前 7,113 組零件對；梁×灰泥、窗板、鐵件…）不是這次造成的，沒有動；要修是另一個工作。

## 高、極高讀的檔核對（lods.json＋lod.js 實際路徑，2026-12-14）
| 模型 | 高 讀的檔 | 修改時間 | 極高 讀的檔 | 修改時間 | 同名較新的候選（沒換進去） |
| chars/01-hero | chars/01-hero.glb | 12-14 13:46 | chars/01-hero_u.glb | 12-14 14:11 | — |
| chars/03-fiancee | chars/03-fiancee.glb | 12-14 12:54 | chars/03-fiancee_u.glb | 12-14 14:11 | — |
| chars/04-baker | chars/04-baker.glb | 12-14 12:54 | chars/04-baker_u.glb | 12-14 14:11 | — |
| chars/05-flower-girl | chars/05-flower-girl.glb | 12-14 12:54 | chars/05-flower-girl_u.glb | 12-14 14:11 | — |
| chars/06-crafter | chars/06-crafter.glb | 12-14 12:54 | chars/06-crafter_u.glb | 12-14 14:11 | — |
| chars/13-guard | chars/13-guard.glb | 12-14 15:02 | chars/13-guard_u.glb | 12-14 15:02 | — |
| icehog | icehog.glb | 12-14 22:02 | icehog_u.glb | 12-14 22:02 | — |
| golem | golem.glb | 12-14 22:02 | golem_u.glb | 12-14 22:02 | — |
| bat | bat.glb | 12-14 22:02 | bat_u.glb | 12-14 22:03 | — |
| knight | knight.glb | 12-14 22:03 | knight_u.glb | 12-14 22:03 | — |
| crow | crow.glb | 12-14 22:03 | crow_u.glb | 12-14 22:04 | — |
| lizard | lizard.glb | 12-14 22:04 | lizard_u.glb | 12-14 22:05 | — |
| mole | mole.glb | 12-14 22:06 | mole_u.glb | 12-14 22:06 | — |
| mirror | mirror.glb | 12-14 22:06 | mirror_u.glb | 12-14 22:06 | — |
| mimic | mimic.glb | 12-14 22:07 | mimic_u.glb | 12-14 22:07 | — |
| fairy | fairy.glb | 12-14 22:07 | fairy_u.glb | 12-14 22:07 | — |
| slime | slime.glb | 12-14 22:08 | slime_u.glb | 12-14 22:08 | — |
| boss | boss.glb | 12-14 22:08 | boss_u.glb | 12-14 22:08 | — |
| eboss | eboss.glb | 12-14 22:08 | eboss_u.glb | 12-14 22:08 | — |
| skeleton | skeleton.glb | 12-14 22:08 | skeleton_u.glb | 12-14 22:09 | — |
| jiangshi | jiangshi.glb | 12-14 22:09 | jiangshi_u.glb | 12-14 22:09 | — |
| street/street | street/street.glb | 12-14 22:10 | street/street_u.glb | 12-14 22:10 | — |

- 人物：高＝最新版（01 主角＝`01-hero_new_cloth`（新臉＋布料貼合，內容相同）；03／04／05／06＝`*_c2fh_cloth`；13 守衛＝`13-guard_scpauldron`（新肩甲））；極高 `_u` 都是高之後才重產（時間較新）。
- 怪物：表上時間 22:02～22:09 是另一個 agent（全建模檢查）正在改怪物的寫實檔＋重產 _l／_m／_u／_ac_（22:15 還在寫 bat）——等它做完要再跑一次 `make_lods.py stats` 跟 `make_anime_c.py check`；這次核對時（它開始之前）高＝原檔 12-13、極高 `_u` 12-14 較新；bench 的改良版沒有比遊戲用的新。**沒換進去的候選**：`knight_armor.glb`（12-14 02:32，盔甲貼合工具的輸出，等使用者看圖）、`chars/13-guard_armor.glb`（已被 scpauldron 取代）。
- `make_lods.py check` 另外抓到（不是這次造成的）：04-baker、06-crafter 的極高檔（_u）有「重複 primitive（同材質、同幾何）」6 處（圍裙、背心、工具腰帶）——會共面閃爍，回報給負責人物的 agent。
