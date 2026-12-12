# 模型評分基準：目前分數（基準 baseline）

產生時間 2026-12-12 22:30，評分程式版本 `bench-1`。怎麼跑、分數怎麼解讀見 [README.md](README.md)。對照圖在 `img/`。

## 怪物／人物：最差 5 個／最好 5 個

| 排名 | 最差 | 分數 | 最好 | 分數 |
|---|---|---|---|---|
| 1 | fairy 治療精靈 | 40.8 | ss-char-hero-teen 劇情主角少年 | 77.7 |
| 2 | crow 骷髏烏鴉 | 45.8 | ss-char-hero-old 劇情主角老年 | 77.5 |
| 3 | mimic 寶箱怪 | 48.6 | ss-char-hero-young 劇情主角青年 | 76.2 |
| 4 | lizard 火焰蜥蜴 | 49.3 | ss-char-flower-girl 劇情花店女孩 | 75.4 |
| 5 | bat 蝙蝠 | 49.4 | ss-char-hero-middle 劇情主角中年 | 75.2 |

## 場景：最差 5 個／最好 5 個

| 排名 | 最差 | 分數 | 最好 | 分數 |
|---|---|---|---|---|
| 1 | street-cottage 商店街・她的家窗戶 | 28.6 | ss-scene-plaza 劇情場景・廣場 | 72.5 |
| 2 | ss-scene-forest 劇情場景・森林 | 39.2 | ss-scene-tragedy 劇情場景・悲劇現場 | 70.9 |
| 3 | street-flower 商店街・花店石階 | 47.9 | ss-scene-bakery 劇情場景・麵包店 | 69.3 |
| 4 | street-lane 商店街・林蔭段枯木 | 48.1 | ss-scene-lane 劇情場景・林蔭小路 | 67.9 |
| 5 | forest2 遊戲森林（forest2.js） | 52.7 | ss-scene-shop 劇情場景・工藝品店 | 65.0 |

## 分數表：怪物／人物（總分 0～100，越高越像概念圖）

| id | 名稱 | 總分 | 剪影 IoU | 邊界距離 中位／P90（%） | 比例誤差 | 主色 ΔE | 色塊 ΔE | 直方圖交集 | 細節比 | 三角形 |
|---|---|---|---|---|---|---|---|---|---|---|
| slime | 史萊姆 | **68.1** | 0.904 | 1.6／6.2 | 0.061 | 6.1 | 9.0 | 0.02 | 0.21 | 200 |
| boss | 史萊姆王 | **57.8** | 0.825 | 2.7／10.0 | 0.061 | 21.8 | 33.9 | 0.08 | 1.44 | 1654 |
| bat | 蝙蝠 | **49.4** | 0.552 | 4.7／17.8 | 0.200 | 6.2 | 6.2 | 0.90 | 0.45 | 1262 |
| golem | 岩石魔像 | **58.4** | 0.643 | 3.6／12.2 | 0.109 | 4.9 | 5.4 | 0.72 | 0.15 | 2052 |
| eboss | 元素魔像 | **52.2** | 0.631 | 2.6／9.4 | 0.188 | 9.5 | 11.7 | 0.28 | 0.32 | 3716 |
| icehog | 冰晶刺蝟 | **60.5** | 0.699 | 2.5／8.2 | 0.084 | 8.2 | 9.3 | 0.25 | 0.24 | 526 |
| crow | 骷髏烏鴉 | **45.8** | 0.544 | 3.2／13.5 | 0.220 | 5.7 | 10.5 | 0.13 | 0.50 | 1290 |
| knight | 暗影騎士 | **54.4** | 0.558 | 3.3／10.2 | 0.193 | 2.4 | 3.2 | 0.38 | 0.40 | 2338 |
| fairy | 治療精靈 | **40.8** | 0.347 | 4.3／15.6 | 0.182 | 7.1 | 13.5 | 0.37 | 0.51 | 1110 |
| lizard | 火焰蜥蜴 | **49.3** | 0.632 | 4.5／15.6 | 0.176 | 5.4 | 6.1 | 0.19 | 0.42 | 1498 |
| mole | 殭屍鼴鼠 | **68.6** | 0.735 | 3.1／10.2 | 0.093 | 7.8 | 8.0 | 0.66 | 0.81 | 1520 |
| mirror | 鏡面魔像 | **57.8** | 0.516 | 2.0／6.3 | 0.104 | 5.8 | 8.1 | 0.23 | 0.35 | 476 |
| mimic | 寶箱怪 | **48.6** | 0.814 | 2.7／16.4 | 0.210 | 5.8 | 8.5 | 0.28 | 0.04 | 1422 |
| skeleton | 骷髏士兵（借用） | **54.0** | 0.434 | 2.3／10.0 | 0.141 | 5.1 | 9.7 | 0.68 | 0.42 | 713 |
| jiangshi | 殭屍（借用） | **62.6** | 0.704 | 1.6／5.9 | 0.121 | 9.0 | 8.6 | 0.35 | 0.31 | 634 |
| ss-slime | 劇情史萊姆 | **66.7** | 0.904 | 1.6／4.8 | 0.102 | 6.0 | 7.3 | 0.12 | 0.00 | 3054 |
| ss-boss | 劇情史萊姆王 | **67.0** | 0.859 | 1.6／6.4 | 0.108 | 6.0 | 5.4 | 0.42 | 0.06 | 4212 |
| ss-bat | 劇情蝙蝠 | **54.2** | 0.618 | 3.1／12.9 | 0.183 | 4.1 | 3.7 | 0.65 | 0.25 | 2608 |
| ss-golem | 劇情岩石魔像 | **69.0** | 0.700 | 2.3／6.2 | 0.099 | 4.7 | 3.2 | 0.65 | 0.41 | 3652 |
| ss-eboss | 劇情元素魔像 | **68.9** | 0.686 | 1.7／5.6 | 0.108 | 4.5 | 3.3 | 0.65 | 0.42 | 5946 |
| ss-icehog | 劇情冰晶刺蝟 | **69.3** | 0.779 | 2.0／5.3 | 0.037 | 7.2 | 13.3 | 0.26 | 0.40 | 2694 |
| ss-crow | 劇情骷髏烏鴉 | **59.2** | 0.581 | 1.7／11.3 | 0.082 | 4.3 | 5.9 | 0.34 | 0.51 | 3468 |
| ss-knight | 劇情暗影騎士 | **63.7** | 0.687 | 2.1／6.8 | 0.127 | 3.5 | 7.9 | 0.46 | 0.34 | 3128 |
| ss-fairy | 劇情治療精靈 | **60.5** | 0.561 | 1.2／6.3 | 0.105 | 6.9 | 8.9 | 0.30 | 0.48 | 5572 |
| ss-lizard | 劇情火焰蜥蜴 | **63.9** | 0.641 | 2.6／9.4 | 0.090 | 5.8 | 8.1 | 0.64 | 0.48 | 4336 |
| ss-mole | 劇情殭屍鼴鼠 | **61.4** | 0.724 | 4.3／12.9 | 0.104 | 3.7 | 8.7 | 0.60 | 0.40 | 4786 |
| ss-mirror | 劇情鏡面魔像 | **59.3** | 0.652 | 2.3／7.9 | 0.094 | 6.5 | 11.3 | 0.27 | 0.25 | 5376 |
| ss-mimic | 劇情寶箱怪 | **63.2** | 0.784 | 2.4／10.2 | 0.089 | 4.9 | 6.9 | 0.59 | 0.05 | 5772 |
| ss-skeleton | 劇情骷髏士兵 | **54.6** | 0.470 | 3.6／12.1 | 0.108 | 4.6 | 6.9 | 0.59 | 0.41 | 5804 |
| ss-jiangshi | 劇情殭屍 | **71.1** | 0.768 | 1.2／4.2 | 0.153 | 3.5 | 3.1 | 0.65 | 0.44 | 4622 |
| ss-char-hero-teen | 劇情主角少年 | **77.7** | 0.863 | 0.4／2.1 | 0.106 | 6.7 | 4.1 | 0.56 | 0.56 | 5154 |
| ss-char-hero-young | 劇情主角青年 | **76.2** | 0.857 | 0.8／2.7 | 0.108 | 5.8 | 4.3 | 0.59 | 0.46 | 5198 |
| ss-char-hero-middle | 劇情主角中年 | **75.2** | 0.862 | 0.6／3.1 | 0.092 | 5.5 | 5.9 | 0.55 | 0.35 | 5082 |
| ss-char-hero-old | 劇情主角老年 | **77.5** | 0.837 | 0.9／3.3 | 0.077 | 5.7 | 4.7 | 0.60 | 0.54 | 5558 |
| ss-char-baker | 劇情麵包師 | **58.5** | 0.691 | 1.6／6.9 | 0.185 | 7.4 | 6.0 | 0.46 | 0.17 | 3528 |
| ss-char-flower-girl | 劇情花店女孩 | **75.4** | 0.813 | 1.2／3.5 | 0.038 | 6.9 | 11.0 | 0.53 | 0.45 | 5388 |
| ss-char-crafter | 劇情工藝匠 | **63.7** | 0.721 | 1.6／4.7 | 0.163 | 6.6 | 5.6 | 0.56 | 0.15 | 3508 |
| ss-char-fiancee | 劇情未婚妻 | **71.7** | 0.823 | 1.1／4.8 | 0.098 | 6.2 | 6.2 | 0.48 | 0.41 | 3716 |
| ss-char-guard | 劇情衛兵 | **67.7** | 0.634 | 1.2／3.9 | 0.086 | 7.1 | 5.4 | 0.50 | 0.42 | 5930 |

## 分數表：場景

| id | 名稱 | 總分 | 遠中近景 mIoU | 深度順序 ρ | 結構相似 | 色塊 ΔE | 直方圖交集 | 亮度差 ΔL | 冷暖差 Δb | 細節比 | 三角形 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ss-scene-bakery | 劇情場景・麵包店 | **69.3** | 0.594 | 0.80 | 0.896 | 9.4 | 0.50 | -10.0 | -2.9 | 0.71 | 57175 |
| ss-scene-cottage | 劇情場景・她的家 | **64.4** | 0.533 | 0.76 | 0.900 | 6.7 | 0.23 | +1.7 | +4.1 | 0.82 | 37682 |
| ss-scene-forest | 劇情場景・森林 | **39.2** | 0.289 | 0.55 | 0.811 | 7.2 | 0.28 | +1.0 | -6.0 | 0.03 | 8328 |
| ss-scene-gate | 劇情場景・城門 | **56.4** | 0.640 | 0.69 | 0.854 | 12.2 | 0.24 | -14.3 | -2.5 | 0.09 | 20714 |
| ss-scene-lane | 劇情場景・林蔭小路 | **67.9** | 0.536 | 0.81 | 0.920 | 7.9 | 0.59 | -10.2 | -6.4 | 0.49 | 39178 |
| ss-scene-mirror | 劇情場景・鏡子房 | **62.7** | 0.552 | 0.77 | 0.894 | 16.1 | 0.24 | -20.4 | -2.7 | 0.93 | 11680 |
| ss-scene-plaza | 劇情場景・廣場 | **72.5** | 0.683 | 0.91 | 0.860 | 7.5 | 0.41 | -2.7 | -3.7 | 0.73 | 59738 |
| ss-scene-shop | 劇情場景・工藝品店 | **65.0** | 0.630 | 0.87 | 0.893 | 12.0 | 0.44 | -15.3 | -7.0 | 0.23 | 17158 |
| ss-scene-tragedy | 劇情場景・悲劇現場 | **70.9** | 0.721 | 0.89 | 0.901 | 9.8 | 0.44 | -13.4 | -5.2 | 0.28 | 7784 |
| street-bakery | 商店街・麵包店（借用） | **57.1** | 0.410 | 0.41 | 0.897 | 13.2 | 0.52 | +5.6 | +0.4 | 1.05 | 76959 |
| street-flower | 商店街・花店石階（借用） | **47.9** | 0.328 | 0.54 | 0.860 | 16.8 | 0.40 | +14.7 | +3.4 | 1.46 | 76959 |
| street-lane | 商店街・林蔭段枯木（借用） | **48.1** | 0.456 | 0.65 | 0.877 | 26.3 | 0.30 | +27.0 | +3.6 | 2.35 | 76959 |
| street-cottage | 商店街・她的家窗戶（借用） | **28.6** | 0.128 | -0.50 | 0.835 | 18.0 | 0.34 | +2.5 | +15.8 | 2.95 | 76959 |
| street-gate | 商店街・城門（借用） | **53.7** | 0.377 | 0.52 | 0.835 | 8.6 | 0.42 | +6.1 | +1.8 | 0.87 | 76959 |
| forest2 | 遊戲森林（forest2.js） | **52.7** | 0.489 | 0.76 | 0.766 | 11.8 | 0.42 | +5.9 | -1.5 | 0.40 | 97975 |

## 沒有專屬概念圖的模型

沒有自己生圖；下面這些暫時借用最接近的概念圖評分，分數只供同一模型不同方法之間比較，不適合跟其他模型比：

- `skeleton` 骷髏士兵：沒有遊戲版專屬概念圖（V0.1.28 才加，ref-monster-lineup 裡沒有）；暫時借用劇情黑魂版 mon-skeleton.jpeg，分數只供參考
- `jiangshi` 殭屍：沒有遊戲版專屬概念圖（V0.1.28 才加，ref-monster-lineup 裡沒有）；暫時借用劇情黑魂版 mon-jiangshi.jpeg，分數只供參考
- `street-bakery` 商店街・麵包店：商店街沒有專屬概念圖：借用劇情黑魂場景圖 scene-bakery（街道是白天慶典風，色調分數只供參考）；概念圖畫的不是這條街，所以不搜尋視角，固定用建模時的預覽相機（build_street 的 check_street.py）
- `street-flower` 商店街・花店石階：商店街沒有專屬概念圖：借用劇情黑魂場景圖 scene-plaza（街道是白天慶典風，色調分數只供參考）；概念圖畫的不是這條街，所以不搜尋視角，固定用建模時的預覽相機（build_street 的 check_street.py）
- `street-lane` 商店街・林蔭段枯木：商店街沒有專屬概念圖：借用劇情黑魂場景圖 scene-lane（街道是白天慶典風，色調分數只供參考）；概念圖畫的不是這條街，所以不搜尋視角，固定用建模時的預覽相機（build_street 的 check_street.py）
- `street-cottage` 商店街・她的家窗戶：商店街沒有專屬概念圖：借用劇情黑魂場景圖 scene-cottage（街道是白天慶典風，色調分數只供參考）；概念圖畫的不是這條街，所以不搜尋視角，固定用建模時的預覽相機（build_street 的 check_street.py）
- `street-gate` 商店街・城門：商店街沒有專屬概念圖：借用劇情黑魂場景圖 scene-gate（街道是白天慶典風，色調分數只供參考）；概念圖畫的不是這條街，所以不搜尋視角，固定用建模時的預覽相機（build_street 的 check_street.py）

## 已知限制（看分數前先讀）

- 遊戲版 13 隻怪物（V0.1.27 低多邊形）的建模腳本 `all_lowpoly.py`、`build_*.py`、`bmon.py` 只存在舊的 Temp 資料夾（`C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/`），沒進專案；清暫存或重開機可能會不見，要保留請搬進專案。
- 遊戲版 `slime`、`boss` 的模型本身是灰色，顏色和半透明果凍由遊戲程式上，所以顏色分數偏低是正常的（slime 直方圖交集 0.02、boss 色塊 ΔE 34）。
- 遊戲版怪物的概念圖是 `ref-monster-lineup.jpg` 總表裡的小圖（每隻約 150～500 px），細節少；劇情版是每隻一張 2048 px 的圖。兩組分數不要互相比。
- 劇情人物 9 個不在原本「怪物＋場景」範圍，順便一起打分（概念圖是兩張多人合照裁切）。`assets/models/chars/` 的 MPFB 寫實人物沒有列入。
- 商店街 5 個視角：沒有專屬概念圖，借用劇情場景圖，而且視角固定用建模時的預覽相機（不搜尋），分數只看同一視角不同方法的進步。`street-cottage` 是窗戶特寫，跟借用的全景圖差最多。
- `ss-scene-forest` 搜尋到的視角前面被樹幹擋住一大半（模型只有約 8 千三角形、樹很少，跟畫的密林不像），遠中近景分數低主要反映模型本身。
- 遊戲森林 `forest2`：天空球、火焰、餘燼這些著色器效果沒匯出，用固定天空色＋遊戲的線性霧（10～88 m）代替。
- 怪物視角限制在 yaw −70°～+70°、仰角 −10°～30°；姿勢跟概念圖不同的模型（例如翅膀張開 vs 收起的 `crow`）剪影分數會偏低，這是模型和畫不一樣，不是對位錯。

## 盤點：模型、建模腳本、概念圖、三角形數

| id | 名稱 | 分類 | 模型檔 | 三角形 | 建模腳本 | 概念圖 | 概念圖狀態 | 參考視角 |
|---|---|---|---|---|---|---|---|---|
| slime | 史萊姆 | 怪物（遊戲用） | `assets/models/slime.glb` | 200 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_slime2.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [200, 660, 400, 860] | 怪物總表裁切 | yaw -51° 仰角 30° 50mm |
| boss | 史萊姆王 | 怪物（遊戲用） | `assets/models/boss.glb` | 1654 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_slime2.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [560, 450, 915, 850] | 怪物總表裁切 | yaw 41° 仰角 21° 50mm |
| bat | 蝙蝠 | 怪物（遊戲用） | `assets/models/bat.glb` | 1262 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_bat.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [790, 466, 1275, 790] | 怪物總表裁切 | yaw -70° 仰角 -1° 80mm |
| golem | 岩石魔像 | 怪物（遊戲用） | `assets/models/golem.glb` | 2052 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_golem.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [1200, 266, 1645, 850] | 怪物總表裁切 | yaw -49° 仰角 -5° 50mm |
| eboss | 元素魔像 | 怪物（遊戲用） | `assets/models/eboss.glb` | 3716 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_eboss.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [1630, 176, 2166, 845] | 怪物總表裁切 | yaw 25° 仰角 0° 50mm |
| icehog | 冰晶刺蝟 | 怪物（遊戲用） | `assets/models/icehog.glb` | 526 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_icehog.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [2150, 530, 2515, 855]；其他：`assets/concept/ice-hedgehog.jpg`、`assets/concept/monsters-v0125-lowpoly.jpg` | 怪物總表裁切 | yaw 31° 仰角 -10° 50mm |
| crow | 骷髏烏鴉 | 怪物（遊戲用） | `assets/models/crow.glb` | 1290 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_crow.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [2498, 552, 2712, 850]；其他：`assets/concept/skeleton-crow.jpg`、`assets/concept/monsters-v0125-lowpoly.jpg` | 怪物總表裁切 | yaw 70° 仰角 30° 50mm |
| knight | 暗影騎士 | 怪物（遊戲用） | `assets/models/knight.glb` | 2338 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_knight.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [268, 884, 730, 1425]；其他：`assets/concept/shadow-knight.jpg`、`assets/concept/shadow-knight-ABC.jpg`、`assets/concept/monsters-v0125-lowpoly.jpg` | 怪物總表裁切 | yaw -4° 仰角 29° 50mm |
| fairy | 治療精靈 | 怪物（遊戲用） | `assets/models/fairy.glb` | 1110 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_fairy.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [750, 1086, 1012, 1350]；其他：`assets/concept/heal-fairy.jpg`、`assets/concept/monsters-v0125-lowpoly.jpg` | 怪物總表裁切 | yaw 11° 仰角 -10° 50mm |
| lizard | 火焰蜥蜴 | 怪物（遊戲用） | `assets/models/lizard.glb` | 1498 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_lizard.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [978, 1094, 1542, 1410]；其他：`assets/concept/fire-lizard.jpg`、`assets/concept/monsters-v0125-lowpoly.jpg` | 怪物總表裁切 | yaw 55° 仰角 26° 50mm |
| mole | 殭屍鼴鼠 | 怪物（遊戲用） | `assets/models/mole.glb` | 1520 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_mole.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [1518, 1094, 1962, 1422]；其他：`assets/concept/zombie-mole.jpg`、`assets/concept/monsters-v0125-lowpoly.jpg` | 怪物總表裁切 | yaw -2° 仰角 -10° 80mm |
| mirror | 鏡面魔像 | 怪物（遊戲用） | `assets/models/mirror.glb` | 476 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_mirror2.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [1906, 830, 2282, 1422]；其他：`assets/concept/mirror-golem.jpg`、`assets/concept/monsters-v0125-lowpoly.jpg` | 怪物總表裁切 | yaw 1° 仰角 -10° 30mm |
| mimic | 寶箱怪 | 怪物（遊戲用） | `assets/models/mimic.glb` | 1422 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/all_lowpoly.py → build_mimic.py（＋bmon.py、bmon_rock.py）` | `assets/concept/ref-monster-lineup.jpg` 框 [2246, 1034, 2730, 1418]；其他：`assets/concept/mimic-chest.jpg`、`assets/concept/monsters-v0125-lowpoly.jpg` | 怪物總表裁切 | yaw -70° 仰角 16° 50mm |
| skeleton | 骷髏士兵 | 怪物（遊戲用） | `assets/models/skeleton.glb` | 713 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/build_skeleton.py（＋bmon.py）` | `assets/concept/story-souls/mon-skeleton.jpeg` | **沒有專屬概念圖（借用）** | yaw -15° 仰角 30° 50mm |
| jiangshi | 殭屍 | 怪物（遊戲用） | `assets/models/jiangshi.glb` | 634 | `C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/build_jiangshi.py（＋bmon.py）` | `assets/concept/story-souls/mon-jiangshi.jpeg` | **沒有專屬概念圖（借用）** | yaw 41° 仰角 15° 50mm |
| ss-slime | 劇情史萊姆 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/slime_tex.gltf` | 3054 | `assets/models/story-souls/src/slime.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-slime.jpeg` | 專屬概念圖 | yaw 55° 仰角 8° 50mm |
| ss-boss | 劇情史萊姆王 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/boss_tex.gltf` | 4212 | `assets/models/story-souls/src/boss.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-boss.jpeg` | 專屬概念圖 | yaw -16° 仰角 8° 50mm |
| ss-bat | 劇情蝙蝠 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/bat_tex.gltf` | 2608 | `assets/models/story-souls/src/bat.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-bat.jpeg` | 專屬概念圖 | yaw 0° 仰角 15° 50mm |
| ss-golem | 劇情岩石魔像 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/golem_tex.gltf` | 3652 | `assets/models/story-souls/src/golem.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-golem.jpeg` | 專屬概念圖 | yaw 30° 仰角 -4° 50mm |
| ss-eboss | 劇情元素魔像 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/eboss_tex.gltf` | 5946 | `assets/models/story-souls/src/eboss.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-eboss.jpeg` | 專屬概念圖 | yaw 14° 仰角 -10° 50mm |
| ss-icehog | 劇情冰晶刺蝟 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/icehog_tex.gltf` | 2694 | `assets/models/story-souls/src/icehog.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-icehog.jpeg` | 專屬概念圖 | yaw 38° 仰角 -10° 50mm |
| ss-crow | 劇情骷髏烏鴉 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/crow_tex.gltf` | 3468 | `assets/models/story-souls/src/crow.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-crow.jpeg` | 專屬概念圖 | yaw 65° 仰角 2° 50mm |
| ss-knight | 劇情暗影騎士 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/knight_tex.gltf` | 3128 | `assets/models/story-souls/src/knight.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-knight.jpeg` | 專屬概念圖 | yaw -15° 仰角 -10° 50mm |
| ss-fairy | 劇情治療精靈 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/fairy_tex.gltf` | 5572 | `assets/models/story-souls/src/fairy.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-fairy.jpeg` | 專屬概念圖 | yaw 15° 仰角 30° 30mm |
| ss-lizard | 劇情火焰蜥蜴 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/lizard_tex.gltf` | 4336 | `assets/models/story-souls/src/lizard.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-lizard.jpeg` | 專屬概念圖 | yaw 40° 仰角 2° 50mm |
| ss-mole | 劇情殭屍鼴鼠 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/mole_tex.gltf` | 4786 | `assets/models/story-souls/src/mole.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-mole.jpeg` | 專屬概念圖 | yaw -6° 仰角 -10° 50mm |
| ss-mirror | 劇情鏡面魔像 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/mirror_tex.gltf` | 5376 | `assets/models/story-souls/src/mirror.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-mirror.jpeg` | 專屬概念圖 | yaw -1° 仰角 -10° 50mm |
| ss-mimic | 劇情寶箱怪 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/mimic_tex.gltf` | 5772 | `assets/models/story-souls/src/mimic.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-mimic.jpeg` | 專屬概念圖 | yaw -70° 仰角 8° 50mm |
| ss-skeleton | 劇情骷髏士兵 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/skeleton_tex.gltf` | 5804 | `assets/models/story-souls/src/skeleton.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-skeleton.jpeg` | 專屬概念圖 | yaw -32° 仰角 30° 50mm |
| ss-jiangshi | 劇情殭屍 | 怪物（劇情黑魂版） | `assets/models/story-souls/monsters/jiangshi_tex.gltf` | 4622 | `assets/models/story-souls/src/jiangshi.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/mon-jiangshi.jpeg` | 專屬概念圖 | yaw 32° 仰角 -8° 50mm |
| ss-char-hero-teen | 劇情主角少年 | 人物（劇情黑魂版，附帶） | `assets/models/story-souls/characters/hero_teen_tex.gltf` | 5154 | `assets/models/story-souls/src/hero_teen.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/char-hero-ages.jpeg` 框 [60, 200, 690, 1460] | 多人合照裁切 | yaw 2° 仰角 1° 50mm |
| ss-char-hero-young | 劇情主角青年 | 人物（劇情黑魂版，附帶） | `assets/models/story-souls/characters/hero_young_tex.gltf` | 5198 | `assets/models/story-souls/src/hero_young.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/char-hero-ages.jpeg` 框 [700, 120, 1350, 1460] | 多人合照裁切 | yaw 2° 仰角 1° 50mm |
| ss-char-hero-middle | 劇情主角中年 | 人物（劇情黑魂版，附帶） | `assets/models/story-souls/characters/hero_middle_tex.gltf` | 5082 | `assets/models/story-souls/src/hero_middle.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/char-hero-ages.jpeg` 框 [1360, 150, 2020, 1460] | 多人合照裁切 | yaw 0° 仰角 19° 50mm |
| ss-char-hero-old | 劇情主角老年 | 人物（劇情黑魂版，附帶） | `assets/models/story-souls/characters/hero_old_tex.gltf` | 5558 | `assets/models/story-souls/src/hero_old.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/char-hero-ages.jpeg` 框 [2030, 250, 2700, 1460] | 多人合照裁切 | yaw -2° 仰角 -2° 50mm |
| ss-char-baker | 劇情麵包師 | 人物（劇情黑魂版，附帶） | `assets/models/story-souls/characters/baker_tex.gltf` | 3528 | `assets/models/story-souls/src/baker.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/char-villagers-guard.jpeg` 框 [90, 40, 680, 1530] | 多人合照裁切 | yaw -32° 仰角 2° 50mm |
| ss-char-flower-girl | 劇情花店女孩 | 人物（劇情黑魂版，附帶） | `assets/models/story-souls/characters/flower_girl_tex.gltf` | 5388 | `assets/models/story-souls/src/flower_girl.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/char-villagers-guard.jpeg` 框 [670, 40, 1110, 1530] | 多人合照裁切 | yaw -46° 仰角 22° 50mm |
| ss-char-crafter | 劇情工藝匠 | 人物（劇情黑魂版，附帶） | `assets/models/story-souls/characters/crafter_tex.gltf` | 3508 | `assets/models/story-souls/src/crafter.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/char-villagers-guard.jpeg` 框 [1120, 40, 1630, 1530] | 多人合照裁切 | yaw 25° 仰角 -10° 50mm |
| ss-char-fiancee | 劇情未婚妻 | 人物（劇情黑魂版，附帶） | `assets/models/story-souls/characters/fiancee_tex.gltf` | 3716 | `assets/models/story-souls/src/fiancee.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/char-villagers-guard.jpeg` 框 [1640, 40, 2070, 1530] | 多人合照裁切 | yaw -40° 仰角 -10° 50mm |
| ss-char-guard | 劇情衛兵 | 人物（劇情黑魂版，附帶） | `assets/models/story-souls/characters/guard_tex.gltf` | 5930 | `assets/models/story-souls/src/guard.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/char-villagers-guard.jpeg` 框 [2010, 40, 2700, 1530] | 多人合照裁切 | yaw 35° 仰角 0° 50mm |
| ss-scene-bakery | 劇情場景・麵包店 | 場景（劇情黑魂版） | `assets/models/story-souls/scenes/bakery_tex.gltf` | 57175 | `assets/models/story-souls/src/bakery.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/scene-bakery.jpeg` | 專屬概念圖 | (0.0, -4.5, 2.1) yaw 0° pitch 2° 24mm |
| ss-scene-cottage | 劇情場景・她的家 | 場景（劇情黑魂版） | `assets/models/story-souls/scenes/cottage_tex.gltf` | 37682 | `assets/models/story-souls/src/scene_cottage.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/scene-cottage.jpeg` | 專屬概念圖 | (-5.1, -7.5, 1.6) yaw -20° pitch 0° 20mm |
| ss-scene-forest | 劇情場景・森林 | 場景（劇情黑魂版） | `assets/models/story-souls/scenes/forest_tex.gltf` | 8328 | `assets/models/story-souls/src/scene_forest.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/scene-forest.jpeg` | 專屬概念圖 | (3.2, -4.5, 1.3) yaw 5° pitch 9° 18mm |
| ss-scene-gate | 劇情場景・城門 | 場景（劇情黑魂版） | `assets/models/story-souls/scenes/gate_tex.gltf` | 20714 | `assets/models/story-souls/src/scene_gate.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/scene-gate.jpeg` | 專屬概念圖 | (-0.2, -4.5, 1.0) yaw -2° pitch 3° 26mm |
| ss-scene-lane | 劇情場景・林蔭小路 | 場景（劇情黑魂版） | `assets/models/story-souls/scenes/lane_tex.gltf` | 39178 | `assets/models/story-souls/src/lane.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/scene-lane.jpeg` | 專屬概念圖 | (0.2, -0.5, 2.0) yaw 1° pitch -8° 20mm |
| ss-scene-mirror | 劇情場景・鏡子房 | 場景（劇情黑魂版） | `assets/models/story-souls/scenes/mirror_tex.gltf` | 11680 | `assets/models/story-souls/src/scene_mirror.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/scene-mirror.jpeg` | 專屬概念圖 | (0.4, -1.7, 1.8) yaw 22° pitch -11° 18mm |
| ss-scene-plaza | 劇情場景・廣場 | 場景（劇情黑魂版） | `assets/models/story-souls/scenes/plaza_tex.gltf` | 59738 | `assets/models/story-souls/src/plaza.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/scene-plaza.jpeg` | 專屬概念圖 | (-3.2, -5.0, 1.8) yaw -10° pitch 1° 19mm |
| ss-scene-shop | 劇情場景・工藝品店 | 場景（劇情黑魂版） | `assets/models/story-souls/scenes/shop_tex.gltf` | 17158 | `assets/models/story-souls/src/shop.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/scene-shop.jpeg` | 專屬概念圖 | (-0.2, -4.5, 1.8) yaw 0° pitch -1° 26mm |
| ss-scene-tragedy | 劇情場景・悲劇現場 | 場景（劇情黑魂版） | `assets/models/story-souls/scenes/tragedy_tex.gltf` | 7784 | `assets/models/story-souls/src/scene_tragedy.py（貼圖 src/apply_tex.py）` | `assets/concept/story-souls/scene-tragedy.jpeg` | 專屬概念圖 | (-2.1, -1.2, 2.7) yaw -25° pitch -20° 18mm |
| street-bakery | 商店街・麵包店 | 場景（商店街 street.glb） | `assets/models/street/street.glb` | 76959 | `assets/models/street/src/build_street.py` | `assets/concept/story-souls/scene-bakery.jpeg` | **沒有專屬概念圖（借用）** | (0.5, -4.0, 1.7) yaw 3° pitch 6° 22mm |
| street-flower | 商店街・花店石階 | 場景（商店街 street.glb） | `assets/models/street/street.glb` | 76959 | `assets/models/street/src/build_street.py` | `assets/concept/story-souls/scene-plaza.jpeg` | **沒有專屬概念圖（借用）** | (41.0, -2.6, 1.8) yaw 2° pitch -8° 22mm |
| street-lane | 商店街・林蔭段枯木 | 場景（商店街 street.glb） | `assets/models/street/street.glb` | 76959 | `assets/models/street/src/build_street.py` | `assets/concept/story-souls/scene-lane.jpeg` | **沒有專屬概念圖（借用）** | (112.5, -3.6, 1.8) yaw -67° pitch -8° 26mm |
| street-cottage | 商店街・她的家窗戶 | 場景（商店街 street.glb） | `assets/models/street/street.glb` | 76959 | `assets/models/street/src/build_street.py` | `assets/concept/story-souls/scene-cottage.jpeg` | **沒有專屬概念圖（借用）** | (160.9, 3.0, 1.6) yaw 1° pitch -3° 28mm |
| street-gate | 商店街・城門 | 場景（商店街 street.glb） | `assets/models/street/street.glb` | 76959 | `assets/models/street/src/build_street.py` | `assets/concept/story-souls/scene-gate.jpeg` | **沒有專屬概念圖（借用）** | (170.0, -0.4, 2.0) yaw -90° pitch 9° 24mm |
| forest2 | 遊戲森林（forest2.js） | 場景（遊戲森林，程式生成） | `assets/models/bench/gen/forest2.glb` | 97975 | `fx3d/forest2.js（three.js 執行時程式生成；評分用 tools/forest_export.js 匯出成 gen/forest2.glb）` | `assets/concept/ref-lowpoly-souls-scene.jpg` | 專屬概念圖 | (-4.8, -2.0, 3.0) yaw 20° pitch -5° 16mm |

## 重複性驗證

同樣的模型、同樣的指令在 DGX 再跑一次（`run <id> --tag repeat`）的總分：

| id | 第 1 次 | 第 2 次 | 差 |
|---|---|---|---|
| forest2 | 52.67 | 52.67 | +0.00 |
| lizard | 49.32 | 49.32 | +0.00 |
| ss-char-guard | 67.71 | 67.71 | +0.00 |
| ss-golem | 69.02 | 69.02 | +0.00 |
| ss-scene-plaza | 72.46 | 72.46 | +0.00 |
| ss-skeleton | 54.59 | 54.59 | +0.00 |
