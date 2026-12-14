# 動漫風場景＋特效 參考圖 anime-v1

目的：畫質「低」「中」整個改成動漫風重建（商店街、森林、開場、天空地面、怪物、道具），特效另做「動漫平塗」的快速版。先出 4 種風格讓使用者挑。

- 總覽：`總覽.jpg`（每列一種風格，左商店街、右森林）、`總覽_特效.jpg`
- 生成日期：2026-12-14
- 服務：全部用使用者 Chrome 裡的 **Gemini（Nano Banana 3）** 生成，原尺寸 2720×1530 下載後轉 jpg。Grok 這次沒用到（Gemini 額度沒用完）。
- 參考：每種風格的商店街都上傳 `assets/models/chars/cloth_fit/ingame/low_人物.png`（現有低畫質人物）當比例與配色參考；森林在同一對話接著生，所以同風格兩張一致。特效 A 上傳 `A_forest.jpg`、特效 C 上傳 `C_forest.jpg` 當風格參考。
- 注意：AI 圖的細節（窗框、石磚縫、葉子筆觸）比實際能在手機上做出來的多，建模時以「大形、色塊、光感」為準，不要追細節。

## 檔案

| 檔名 | 內容 |
|---|---|
| `A_street.jpg` / `A_forest.jpg` | A 賽璐璐平塗＋描邊 |
| `B_street.jpg` / `B_forest.jpg` | B 手繪水彩背景 |
| `C_street.jpg` / `C_forest.jpg` | C 低多邊形＋漸層平塗 |
| `D_street.jpg` / `D_forest.jpg` | D 鮮豔動漫 3D（三階色階＋同色系描邊） |
| `fx_A.jpg` | 特效 A：賽璐璐硬邊色塊＋描邊（火／雷／冰／風／治療，每種 3 格：起手、最強、消散） |
| `fx_C.jpg` | 特效 C：低多邊形面片＋平塗色帶，無描邊 |

---

## A　賽璐璐平塗＋清楚描邊

**提示詞（商店街）**
> Generate an image (16:9 landscape). Concept art for a mobile real-time 3D fantasy game, STYLE A = "cel-shaded anime": flat solid color blocks, 2-tone cel shading with hard shadow edges, clean dark outlines on every object (like inverted-hull outlines), no texture noise, no gradients except the sky. Scene: a small European medieval market street at golden dusk, seen from first-person eye height (170 cm) down the cobblestone road: half-timbered shops with simple canopy awnings, wooden crates, barrels, hanging lanterns, a stone fountain, a castle tower far away, warm orange sky. Shapes must be simple, chunky and readable, large color areas, few small details, easy to rebuild with low-poly meshes and a toon shader. The attached image shows the game's characters (stylized low-poly fantasy townsfolk and a dark-armored swordsman); the environment must match their proportions and palette, include 2-3 small townsfolk in the street in the same cel style. No text, no logos, no signs with letters, no existing franchise characters.

**提示詞（森林，同一對話接著）**
> Great. Now generate the matching FOREST scene in exactly the same STYLE A (same cel shading, same outline thickness, same palette and lighting, 16:9): a dusk forest path at first-person eye height, stylized round-crowned trees with clumped foliage shapes, chunky tree trunks, a dirt path with a few stone lanterns glowing warm, simple rocks and grass tufts, distant hills fading to a light hazy color, one or two dark souls-like monsters (a hunched shadow knight and a small fire lizard) standing on the path ahead, cel-shaded with the same outlines. Simple shapes, big color areas, low detail, easy to rebuild in low-poly 3D. No text, no logos.

**建模做法**
- 材質：`MeshToonMaterial`＋2 階漸層貼圖（gradientMap 2×1，NearestFilter），亮面／暗面硬切；貼圖只用小調色盤圖（每格一色，UV 對到色格），不畫細節。
- 描邊：反法線外殼（inverted hull，背面渲染、沿法線外推 1.5～3 cm、深棕色而非純黑），遠景物件關掉描邊省效能。
- 面數預估：一棟店屋 300～800 三角面、道具 50～200、樹 200～500（樹冠用 3～5 個球團），整條街可見範圍約 4～8 萬三角面（描邊外殼會讓面數 ×2）。
- 天空：一張垂直漸層＋幾朵平塗雲片（billboard）。

**優點**：最像動畫、輪廓清楚，怪物和人物在畫面上很好辨認；跟現有低畫質人物最容易搭（人物也加描邊就統一）。
**缺點**：描邊外殼讓繪製次數／面數加倍；圖中石磚與木紋其實畫得比「純平塗」多，要刻意簡化；描邊在 MR/AR 鏡頭疊在真實畫面上可能有點突兀。

## B　手繪水彩背景

**提示詞（商店街）**
> Generate an image (16:9 landscape). Concept art for a mobile real-time 3D fantasy game, STYLE B = "hand-painted watercolor anime background": soft painterly watercolor washes, gentle brush texture inside big flat shapes, warm nostalgic atmosphere, airy light, soft cumulus clouds, no hard black outlines (only thin darker color edges), shadows in cool violet-blue. Original design, do not copy any existing film's characters, layouts or logos. Scene: a small European medieval market street at golden dusk, seen from first-person eye height (170 cm) down the cobblestone road: half-timbered shops with cloth awnings, crates, barrels, flower pots, hanging lanterns, a stone fountain, a castle tower far away. Shapes simple and readable, large color areas, few small details, buildings as simple boxes with painted facades so it can be rebuilt with low-poly meshes plus hand-painted textures. The attached image shows the game's characters; match their proportions and include 2-3 small townsfolk in the street in the same painterly style. No text, no letters, no logos.

**提示詞（森林）**
> Great. Now generate the matching FOREST scene in exactly the same STYLE B (same watercolor washes, same soft color edges, same palette and dusk lighting, 16:9): a dusk forest path at first-person eye height, big soft-shaped trees with clumped foliage masses, mossy trunks, a dirt path with a few warm glowing stone lanterns, simple rocks, grass tufts and ferns, distant blue hills fading into haze, one or two dark souls-like monsters (a hunched shadow knight and a small fire lizard) on the path ahead painted in the same style. Simple shapes, big color areas, low detail, rebuildable in low-poly 3D with painted textures. No text, no logos.

**建模做法**
- 材質：`MeshLambertMaterial`／unlit＋手繪貼圖（牆面、屋頂、地面各一張 512～1024 的水彩感貼圖，可用這兩張圖切出來當起點），烘焙光（陰影直接畫在貼圖裡）。
- 描邊：不用；靠貼圖邊緣深色筆觸。
- 面數預估：店屋 150～400（方盒＋屋頂楔形，細節都在貼圖）、樹 150～300＋樹冠卡片，整條街約 3～5 萬三角面；但貼圖數量多，記憶體約 8～20 MB。
- 天空：一張手繪天空球貼圖。

**優點**：氣氛最溫暖、最漂亮，幾何最簡單；遠景可以直接用畫的背景板。
**缺點**：品質全靠手繪貼圖，產量慢、貼圖記憶體大；即時光影（陰影會動）跟畫死的陰影會打架；手機近看貼圖會糊。

## C　低多邊形＋漸層平塗

**提示詞（商店街）**
> Generate an image (16:9 landscape). Concept art for a mobile real-time 3D fantasy game, STYLE C = "anime low-poly with gradient flat shading": clearly faceted low-polygon geometry (visible flat triangles/facets), each facet a flat color, smooth two-color vertical gradients on large surfaces (sky, walls, ground), soft anime pastel-warm dusk palette, no textures at all, no outlines, crisp silhouettes, simple fake rim-light. Extremely cheap to render on phones. Scene: a small European medieval market street at golden dusk, first-person eye height (170 cm) down the road: blocky half-timbered shops built from simple boxes and wedges, triangular awnings, crate and barrel props as few-sided shapes, lanterns glowing, a faceted stone fountain, a castle tower far away fading into a peach-orange haze. The attached image shows the game's low-poly characters; match their proportions and include 2-3 small townsfolk in the same faceted style. No text, no letters, no logos.

**提示詞（森林）**
> Great. Now generate the matching FOREST scene in exactly the same STYLE C (same faceted low-poly look, flat-colored facets, same smooth gradients, same palette and dusk lighting, no outlines, 16:9): a dusk forest path at first-person eye height, trees made of stacked faceted cones and icosphere-like crowns, angular trunks, a dirt path with a few glowing stone lanterns, faceted rocks, simple triangular grass clumps, distant layered hills fading into peach-violet haze, one or two dark souls-like monsters (a hunched shadow knight and a small fire lizard) on the path ahead in the same faceted style. No text, no logos.

**建模做法**
- 材質：`flatShading: true` 的 Lambert，顏色用**頂點色**（大面上下兩色做漸層），完全不用貼圖；所有物件可合併成少數幾個 draw call。
- 描邊：不用；邊緣靠面的明暗區分＋假邊光（簡單 fresnel）。
- 面數預估：店屋 80～250、道具 12～60、樹 40～120（錐體＋二十面體），整條街約 1～2.5 萬三角面，4 種裡最省。
- 天空：頂點色漸層半球＋霧。

**優點**：最省效能、Blender 用 bpy 程式產生最快；跟現有低多邊形怪物、低畫質人物最一致；特效也能用同樣面片做。
**缺點**：「動漫感」比 A／D 弱，比較像 low-poly 獨立遊戲；街道近看石磚、招牌類細節幾乎都要捨棄。

## D　鮮豔動漫 3D（三階色階＋同色系細描邊）

**提示詞（商店街）**
> Generate an image (16:9 landscape). Concept art for a mobile real-time 3D fantasy game, STYLE D = "bright anime toon-3D (modern mobile action RPG look)": 3-step toon ramp shading, thin COLORED outlines (darker shade of each object's own color, not black), simple hand-painted gradient textures (top lighter, bottom darker) with no fine noise, vivid saturated colors, big stylized anime cumulus clouds with crisp edges, soft blue ambient shadows, a crisp rim light. Looks like real-time 3D, not a painting. Scene: a small European medieval market street at golden dusk, first-person eye height (170 cm) down the cobblestone road: half-timbered shops with colorful cloth awnings, crates, barrels, flower boxes, hanging lanterns, a stone fountain, castle tower in the distance. Simple chunky shapes, big color areas, few small details, easy to rebuild with low-poly meshes. The attached image shows the game's characters; match proportions and include 2-3 small townsfolk in the same toon style. No text, no letters, no logos, no existing franchise characters.

**提示詞（森林）**
> Great. Now generate the matching FOREST scene in exactly the same STYLE D (same 3-step toon ramp, same thin colored outlines, same gradient textures, same vivid palette, dusk lighting and anime clouds, 16:9): a dusk forest path at first-person eye height, stylized trees with big clumped toon foliage, chunky trunks, a dirt path with a few warm glowing stone lanterns, rounded rocks, grass tufts and flowers, distant hills fading into light blue haze, one or two dark souls-like monsters (a hunched shadow knight and a small fire lizard) on the path ahead in the same toon style. Simple shapes, low detail, rebuildable in low-poly 3D. No text, no logos.

**建模做法**
- 材質：`MeshToonMaterial`＋3 階 gradientMap；每個物件一張小的上亮下暗漸層貼圖（或頂點色漸層）＋假邊光。
- 描邊：反法線外殼但顏色＝本體色調暗 40%，線寬比 A 細；只給近景主要物件。
- 面數預估：店屋 300～700、樹 250～500，整條街約 4～7 萬三角面（含描邊外殼）。
- 天空：漸層天空球＋大朵平塗雲（billboard）。

**優點**：最接近現在手機動作 RPG 的「動漫 3D」，顏色鮮明、人物和怪物最跳；同色系描邊比 A 的黑線柔和，放在 AR/MR 也比較不突兀。
**缺點**：要調色階、描邊、邊光三樣才會像，調校時間最多；效能介於 A 和 C 之間；顏色太鮮豔時跟魂系黑暗怪物的氣氛有點衝突。

---

## 特效

### fx_A（配場景 A）
> Generate an image (16:9 landscape). A VFX style sheet for a mobile real-time 3D game, drawn in the SAME cel-shaded anime style as the attached scene (match its palette and outline weight). Classic 2D anime effects animation look ("sakuga" style FX): hard-edged flat color shapes, 2-3 tone bands per effect (core / mid / edge), bold dark or colored outlines on effect shapes, very few particles (a handful of sharp chunky sparks), no soft glow blobs, no blur. Arrange 5 magic spells in a clean row on a plain muted mid-grey-blue background, each shown as a small 3-frame progression (start, peak, dissipate) stacked vertically: 1) FIREBALL with flame tongues as layered teardrop shapes, 2) LIGHTNING bolt with zig-zag flat white/yellow core and purple edge, 3) ICE spike burst of faceted crystal shards in pale cyan, 4) WIND slash/vortex as crescent swoosh ribbons in mint green, 5) HEALING light as a gentle column of rising petal/diamond shapes in soft gold-green. Shapes must be easy to recreate as flat-shaded billboards/sprite flipbooks and simple meshes in a game engine. No text, no labels, no letters, no logos.

做法：火、治療用 4～8 格的序列圖（flipbook）billboard，每格是硬邊色塊＋描邊；雷用 2D 鋸齒帶狀網格＋3 色帶；冰用幾何水晶（6～8 面柱）＋描邊外殼；風用彎月形帶狀網格繞軸轉。粒子每招 ≤ 10～20 片。

### fx_C（配場景 C）
> Generate an image (16:9 landscape). A VFX style sheet for a mobile real-time 3D game, matching the attached faceted low-poly anime scene (same palette, no outlines). Effects are built from FLAT-SHADED LOW-POLY GEOMETRY plus flat anime color bands: hard-edged faceted shapes, each facet one flat color, 2-3 tone bands per effect (white-hot core / main color / dark edge), smooth simple gradients only on large ribbons, very few particles (a handful of sharp triangular shards), no soft glow blobs, no blur, no bloom haze. Arrange 5 magic spells in a clean row on a plain muted dusk-violet background, each shown as a small 3-frame progression (start, peak, dissipate) stacked vertically: 1) FIREBALL as a faceted icosphere core with angular flame-petal shells, 2) LIGHTNING as a flat zig-zag ribbon bolt white/yellow with violet edge and triangle sparks, 3) ICE as a burst of faceted crystal prisms in pale cyan, 4) WIND as twisting crescent ribbon strips in mint green spiraling, 5) HEALING as a column of rising faceted diamonds and a flat ring on the ground in soft gold-green. Shapes must be easy to build as simple meshes with unlit flat colors in a game engine. No text, no labels, no letters, no logos.

做法：全部是 unlit 平塗網格（二十面體火球核心＋外層尖角花瓣殼、帶狀雷、稜柱冰晶、螺旋帶風、八角地環＋菱形治療），不用貼圖、不用 additive 光暈；消散＝碎成三角片往外飛再縮小。最省效能，也符合「不要糊糊光團」的特效規則。

---

## 建議比較（給使用者挑時參考）

| | 動漫感 | 效能 | 製作速度 | 配現有人物 |
|---|---|---|---|---|
| A 賽璐璐 | 高 | 中 | 中 | 好（人物加描邊即可） |
| B 水彩 | 高（氣氛） | 中（貼圖大） | 慢 | 普通 |
| C 低多邊形 | 中 | 最好 | 最快 | 很好 |
| D 鮮豔動漫 3D | 最高 | 中偏低 | 中 | 好 |

也可以混搭：近景用 A 或 D 的色階＋描邊，遠景用 C 的低多邊形頂點色，特效用 fx_C 的做法。
