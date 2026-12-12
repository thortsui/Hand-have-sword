# 產生 modelsite/index.html（怪物／場景建模方法對照）。資料來源：bench results/*/SCORES.md、methods/*/NOTES.md
# 用法：python -X utf8 build.py
import re,json,os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
B="D:/Documents/ThorWorkSpace/MR Sword game/assets/models/bench/"
def parse(tag):
    t=open(B+"results/"+tag+"/SCORES.md",encoding="utf-8").read(); o={}
    for line in t.splitlines():
        m=re.match(r"\|\s*([a-z0-9-]+)\s*\|\s*([^|]+?)\s*\|\s*\*\*([\d.]+)\*\*",line)
        if m: o[m.group(1)]=(m.group(2),float(m.group(3)))
    return o
BASE=parse("baseline")
GAME=["slime","boss","bat","golem","eboss","icehog","crow","knight","fairy","lizard","mole","mirror","mimic","skeleton","jiangshi"]
SS=["ss-"+x for x in GAME]
SCN=["ss-scene-bakery","ss-scene-cottage","ss-scene-forest","ss-scene-gate","ss-scene-lane","ss-scene-mirror","ss-scene-plaza","ss-scene-shop","ss-scene-tragedy","street-bakery","street-flower","street-lane","street-cottage","street-gate","forest2"]
MON=GAME+SS

# part-axes 每隻解出的軸值（NOTES §5）
pa={}
for line in open(B+"methods/part-axes/NOTES.md",encoding="utf-8"):
    m=re.match(r"- \*\*([a-z0-9-]+)\*\*（\d+ 軸；快速剪影幾何分 [\d.]+→[\d.]+）：(.*)",line.strip())
    if m: pa[m.group(1)]=m.group(2)

METHODS=[
dict(key="sil-deform",tag="sil-deform",zh="剪影驅動變形",scope="怪物 30 隻",ids=MON,kind="改形狀",
 face="rim-poisson（剪影生成線）、特徵曲線＋橡皮布",
 how=["在 bench 的參考視角把模型投影成剪影，跟概念圖剪影比，沿每個邊界點的法線找概念圖的邊界，算出「該往哪裡推」。",
      "用薄板樣條把邊界位移平滑成一整張 2D「橡皮布」位移場；離邊界很遠的內部放錨點不動，變形只集中在輪廓附近。",
      "加上限防止硬拉：搜尋範圍 12% 身高（概念圖有、模型沒有的部位不硬長出來）、累積位移 ≤ 10%、Jacobian 行列式下限（不摺疊），最多 5 輪。",
      "用原本的相機深度反投影回 3D；視線方向沒有觀測，用「畫面上變寬幾倍、厚度也變幾倍」推估。",
      "只改頂點位置和法線，拓樸、UV、材質、節點名字、樞紐、頂點色全部不動。",
      "從參考視角以外的 2 個角度（3/4 背面、側面）檢查翻面、拉扯、尺寸；不合格用保守參數重做，還不行就退回原模型。"],
 concl="最有效：30 隻平均 +6.1 分（採用的 26 隻 +7.0），21 隻進步 ≥ 3 分。怪物跟概念圖的差距本來就主要在剪影和比例（四肢粗細、身體寬窄、頭大小），剪影又是概念圖裡最可靠的資訊。劇情版（2048 px 專屬概念圖）比遊戲版（總表小圖）進步多。限制：只看一個視角；劍刃、地台、翅膜這種幾乎正對視線的薄片容易翻面，是退回的主因，下一版要先把薄片標成剛體。",
 fail=["TPS 平滑係數太小（2）時位移場很皺，步長被縮到幾乎走不動，最後用 3000。","只限單步不限累積 Jacobian 時，蝙蝠翅膜翻面 0.55%，加了累積下限 0.30。","golem 第一版 +11.8 分，但側面看腿被拉長、石塊拉扯 → 分數高但形體壞掉，退回。"]),
dict(key="part-axes",tag="part-axes",zh="部位比例差異軸",scope="怪物 30 隻",ids=MON,kind="改比例",
 face="human-variation（人與人差異軸調整法）",
 how=["依節點名稱把每隻怪物拆成部位群（腿、翅膀、頭、尾巴…），每個物種定 5～11 條有名字的比例軸：腿長、翼展、頭大小、軀幹高度、尾長、上窄下寬…",
      "每條軸只做簡單的整塊操作：沿某方向縮放（從接點那端長出去，相連部位跟著接點走）、整群移動、左右張開、上下漸變。",
      "軸值範圍大多 ×0.8～×1.25（細長部位 ×0.7～×1.5），用座標下降搜尋，目標＝bench 的幾何分（剪影＋邊界＋比例）減掉「偏離原設計」的懲罰。",
      "沒幫助的軸會留在原值；最後一定用 bench 原本的完整對齊重算，沒變好就把軸值縮半或退回。",
      "只改頂點數值，節點、材質、UV、三角形全部不動；解出的倍率可以直接乘回建模腳本的尺寸參數。"],
 concl="有效、最安全：30 隻平均 +3.8 分，沒有任何一隻退步，18 隻 ≥ 3 分。進步大的是「某個部位比例明顯跟畫不同」的（蝙蝠翼展、元素魔像軀幹太矮、精靈翅膀太小、鼴鼠身體太高）；比例本來就對、差在姿勢的（暗影騎士、劇情冰晶刺蝟）幫不上。因為只沿有名字的軸整塊縮放，不會破面，也容易用人話說明。有幾條軸碰到或接近範圍上限，要看圖決定（見「待你決定」）。",
 fail=["搜尋時用的快速對齊會卡在錯的峰：knight 估 +1.4，完整對齊反而 −0.9 → 加「退讓」機制；重搜後只 +0.1。","只在剪影內部的軸（史萊姆眼睛大小、嘴巴寬度、精靈尖耳）完全不影響分數，全部留在原值：這個方法只能修看得到輪廓的比例。"]),
dict(key="color-krig",tag="color-krig",zh="概念圖色塊轉移（克利金）",scope="怪物 30 隻（處理 26 隻）",ids=MON,kind="改顏色",
 face="krig（趨勢面＋殘差克利金）",
 how=["在參考視角把每個看得到的三角形對到概念圖，算「概念圖要的顏色 − 目前算圖的顏色」（CIELAB 差），每個三角形當一個測站。",
      "每個部位先算一次趨勢面（往同材質的平均收縮），殘差再用「沿網格表面的測地距離」做克利金，內插到背面、被遮住的面。",
      "離測站越遠越回到原本的顏色；ΔL* ±35、Δa*b* ±15 的上限，變暗的地方保留面與面的明暗差（不壓扁低多邊形風格）。",
      "只改既有的頂點色（COLOR_0），幾何、材質、名字、節點、貼圖全部不動；遊戲讀取方式不變，不會多出新的著色器變體。",
      "發光零件、遊戲程式自己上色的部位（果凍、鏡面、晶石、眼睛…）不改。"],
 concl="有效但幅度有限：處理的 26 隻平均 +1.6 分（30 隻全部算 +1.4），顏色分項全部持平或進步，7 隻 ≥ 3 分（多半是原本太暗、色塊位置不對的劇情版）。形狀一點都沒動，所以最適合疊在改形狀的方法後面當最後一步。Lab 加法比 RGB 乘法好（+1.60 vs +0.93）、有克利金比只有趨勢面好（+1.66 vs +1.12）。風險：很暗的零件每個通道分開截倍率時色相會跑掉（兩隻魔像因此退回）。",
 fail=["RGB 乘法版（+0.93）：暗部把面與面的明暗差壓扁，骷髏烏鴉細節比 0.50→0.23。","只用趨勢面、不做克利金（+1.12）：劇情蝙蝠 −3.9、劇情元素魔像 −2.9，部位內的色塊位置做不出來。","骷髏烏鴉、骷髏士兵：顏色變像了，但部位之間明暗差被拉近，細節分項掉得比顏色升得多。"]),
dict(key="breakline-detail",tag="breakline-detail-final",zh="斷線細節雕刻",scope="怪物 30 隻",ids=MON,kind="加細節",
 face="breakline-tin（山脊線／谷線約束三角網）",
 how=["概念圖剪影內部抽強邊緣（Canny），扣掉模型算圖已經有的邊緣，只留模型缺的細節線；中心比兩側亮的當凸稜，其他當刻溝。",
      "用 bench 的參考相機把線射到模型表面，左右鏡射一份（兩面一樣多，避免只刻看得到的那面）。",
      "沿每條線切三道平行切面，中線壓下（溝）或推出（稜），溝底頂點色變暗、稜線變亮，刻到的面用硬邊。",
      "三角形最多 1.45 倍（規定上限 1.5 倍）；節點、材質、頂點屬性、包圍盒都檢查過。",
      "總分或細節比沒同時變好、或看圖不對的，退回原模型。"],
 concl="有效但效果很小：最終平均 +0.21 分，細節比平均只 +0.016，只有劇情治療精靈 +2.55 算有感。原因：三角形上限是瓶頸（大部分模型只刻完 10～40% 的線）；bench 的細節門檻高、燈光柔和，淺溝的明暗差過不了門檻；概念圖姿勢跟模型不同時線會投錯地方。跟臉部結論一樣：畫上去的墨線很難變成幾何，比較適合改做成貼圖或法線貼圖。",
 fail=["沒有先焊接就切：只切到一邊的三角形，產生 T 形接點、裂縫（非流形邊 0→454），改成先標銳邊再焊接。","折痕模式（三角形用完後只壓頂點）：大面被壓斜、整片變暗，史萊姆 −2.3 → 不採用。","加強對比（溝更深、更暗）：暗影騎士細節比最高，但比例誤差變差、總分 −0.4。"]),
dict(key="skyline-layout",tag="skyline-layout",zh="天際線剖面配置",scope="場景 15 個視角",ids=SCN,kind="改擺放",
 face="profile-network（縱橫斷面網）",
 how=["在參考視角把概念圖（Depth Anything 深度）和模型都切成近、中、遠三層，每一欄畫「近景最高點」「近＋中景最高點」兩條天際線剖面，兩邊的差＝要改的地方。",
      "把場景拆成可以動的單元（房子、樹、路燈…）；地面、路、遊戲或劇情要用的道具、懸空的東西固定不動。",
      "動作只有：前後左右移動、等比縮放（貼地）、複製已有的物件；房子、路燈、木桶的縮放範圍特別收緊。",
      "每個動作都檢查：鏡頭前走道、路面、水窪台階保護區不能壓、不能跟其他物件重疊、底下地面要平、三角形 ≤ 1.4 倍。",
      "貪婪法每輪挑進步最多的動作。商店街 5 個視角一起最佳化同一個模型；forest2 是程式生成，改成搜尋 forest2.js 的樹木參數，三個亂數種子都變好才採用。"],
 concl="平均 +1.19 分，明顯進步只有 2 個：劇情森林 +10.9（原模型是素材排成一排，放大兩側的樹後近景樹幹出來了）、forest2 +3.7（樹群往路靠近、遠處林牆拉近；但大部分分數來自細節比）。沒效的原因：城門、鏡子房、悲劇現場、商店街的房子是一大塊合併網格，沒有能安全移動的單元；構圖本來就對的場景只剩 1 分左右空間。複製從來沒被選上。",
 fail=["v1 把麵包店的雨棚當一般物件移走，雨棚浮在半空，分數反而 +2.4 → 加「懸空就固定」判斷。","商店街路燈被放大到 1.32 倍、房子放大到 1.4 倍換分數 → 路燈 ±10%、房子 0.9～1.15。","forest2 單改一個參數（樹變高、樹群變多）大多變差；有的組合讓一棵樹剛好長在鏡頭正前方，分數崩掉。"]),
dict(key="tone-density",tag="tone-density",zh="分層設色、空氣透視、密度",scope="場景 15 個視角",ids=SCN,kind="改顏色＋密度",
 face="gp-posterior／ens-assim（觀測空間同化＋先驗），f 校正對應 inner-datum",
 how=["在參考視角逐像素記下打到哪個材質，每個材質 4 個調色參數：明度、冷暖、綠洋紅、飽和度。",
      "用 bench 同一套場景分數加上「參數不要偏太多」的懲罰，搜尋每個材質的最佳參數。",
      "第二輪做 f 校正：實際算圖後量每個材質「改底色真的會改到多少亮度」（大多只有 2～4 成，其餘是反射和環境光），再重新搜尋。",
      "直接改 glTF：有貼圖的另存調色後的貼圖，沒有貼圖的改底色；名字、節點、原點、尺寸不變。",
      "密度：只複製場景裡已有的樹、樹樁、石頭，用 Poisson 圓盤撒在整個地面（不只參考視角），避開鏡頭前的路和既有物件，三角形 ≤ 1.45 倍。",
      "forest2 只提供 forest2.js 的 patch 建議；霧和燈只給建議，不改。"],
 concl="有效：15 個視角平均 +2.8 分，沒有任何一個退步；廣場 +8.0、商店街花店石階 +5.6、劇情麵包店 +4.7。進步主要在色彩分佈（直方圖、色塊），構圖分數幾乎不變。f 校正是關鍵：沒校正時預測是實際的兩倍。暗場景（鏡子房、工藝品店、城門）底色調到上限還是太暗，那是燈的問題。密度效果很小（三角形上限只夠森林多 1 棵樹）。商店街是往借用的暗色概念圖靠，要不要採用請看圖。",
 fail=["第一版調色範圍太寬：城門的木門被漂成灰綠色去配石頭城堡色調，預測 +14.8 但門已經不像木頭。","霧色自由搜尋找出綠霧、黑霧：拿霧色冒充天空色衝分數 → 改成霧色固定用概念圖遠景層的顏色。","第一輪沒有 f 校正：城門預測 +9.6、實際 +2.1。"]),
]

# 每隻的狀態與說明
ST={}  # (method,id) -> (status, note)
def s(m,i,st,note=""): ST[(m,i)]=(st,note)
for i in ["golem"]: s("sil-deform",i,"退回","第一版 +11.8 分，但側面和 3/4 背面看得到腿被拉長、石塊拉扯（翻面 1.41%、高度 +17%）；保守參數重做仍翻面 0.83%，退回原模型。")
s("sil-deform","ss-skeleton","退回","第一版 +12.8 分，盾牌在參考視角被壓扁、肋骨翻面；保守參數重做後盾牌（剛體道具）仍變形，人工退回。")
s("sil-deform","ss-knight","退回","第一版 +8.5 分，劍刃幾乎正對視線方向而翻面；保守參數重做仍看得到，人工退回。")
s("sil-deform","ss-mole","退回","第一版 +6.1 分，底座地台（水平薄片、幾乎平視）翻面，保守參數仍翻面 0.17%，退回。")
s("sil-deform","bat","採用（保守參數）","第一版翅膜翻面 0.63%，用保守參數重做後通過。")
s("sil-deform","ss-bat","採用（保守參數）","第一版翅膜翻面，用保守參數重做後通過。")
s("sil-deform","ss-jiangshi","採用（保守參數）","第一版 +9.2 分，但袍子下擺鼓成花瓶狀，改用保守參數（+8.0，鼓得少很多）。")
s("sil-deform","fairy","採用","−0.4 分＝沒差：概念圖姿勢跟模型不同，不會長出缺的部位。")
LIM={"ss-mole":"前爪 +25%、身體高 −20% 碰到上限","bat":"翼展 +22% 碰到上限","fairy":"翅膀 +22% 碰到上限","ss-fairy":"翅膀 +22% 碰到上限","lizard":"頭 +22% 碰到上限","eboss":"環繞晶石半徑 −20% 碰到上限","ss-bat":"翼展 −18% 接近上限（概念圖翅膀半收）"}
for i in MON:
    st="軸碰上限，請看圖" if i in LIM else "採用"
    note=("⚠ "+LIM[i]+"。" if i in LIM else "")+"解出的軸："+pa.get(i,"")
    if i=="knight": st="等於原模型"; note="第 1 次搜尋被退讓機制退回，第 2 次每步完整對齊重搜也只 +0.1（披風 +6%、裙甲 +12%、肩距 +1.2%），等於維持原模型。"
    s("part-axes",i,st,note)
s("color-krig","slime","不處理","顏色和果凍材質由遊戲程式上（jellyMat），模型本身是灰色，整隻不改。")
s("color-krig","boss","不處理","顏色和果凍材質由遊戲程式上，整隻不改。")
s("color-krig","golem","退回","做出來 59.3（+0.9），但核心附近幾塊石頭整塊變成淺青色，背面、側面看像色斑。推測是很暗的頂點每個通道分開截倍率，色相跑掉。")
s("color-krig","ss-golem","退回","做出來 72.8（+3.8），但右拳整塊被推成粉紅色，背面、側面都很明顯；加了往材質平均收縮也沒消掉。")
s("color-krig","ss-slime","採用","幾乎都是果凍（遊戲上色，不能改），只剩小零件且測站太少，顏色完全沒變。")
for i in ["ss-crow","skeleton","crow"]: s("color-krig",i,"採用","顏色分項有進步，但部位之間明暗差被拉近，細節分項掉得更多。")
BLD={"lizard":"刻線版 48.6（−0.73）：邊界 P90 15.6→16.3%，推測剪影邊上的刻線改了輪廓。",
 "skeleton":"刻線版 53.4（−0.65）：邊界 P90 10.0→10.5%。",
 "ss-slime":"刻線版 66.5（−0.21）：半透明果凍材質，刻線在算圖上幾乎看不到。",
 "bat":"刻線版 49.2（−0.17）：模型很暗，溝的明暗差過不了 bench 門檻。",
 "ss-mirror":"刻線版 59.2（−0.12）：色塊 ΔE 變差。",
 "slime":"刻線版 68.0（−0.05）：只有 200 個三角形，上限只夠刻 3 段。",
 "ss-crow":"刻線版 +0.06，但細節比 0.51→0.49 變少。",
 "ss-jiangshi":"刻線版 +0.08，但細節比 0.44→0.41；開口邊頂點被壓下，一併退回。",
 "ss-icehog":"刻線版 +0.18，但細節子分 −0.006。",
 "fairy":"刻線版 +0.16，但細節比 −0.002。",
 "mirror":"刻線版 +0.05，但細節比 −0.002。",
 "mimic":"刻線版 +1.03，但看圖不行：概念圖是張嘴、蓋子掀起，模型蓋子闔上，線投到蓋子頂面變成一團皺摺。"}
for i,n in BLD.items(): s("breakline-detail",i,"退回",n)
s("breakline-detail","boss","不用刻","細節比已經 1.44 > 1，不需要加細節，輸出是原樣轉存。")
s("breakline-detail","ss-fairy","保留","細節比 0.48→0.70，唯一有感的一隻。")
SKY={"ss-scene-forest":("採用","tree_1 放大 ×1.25 並往右前移 0.47 m、tree_2 放大 ×1.12。原模型是素材排成一排，放大兩側的樹讓近景高樹幹出來；遠中近景 mIoU 0.29→0.46。"),
 "ss-scene-bakery":("採用","左側房子往左 0.34 m、往後 0.35 m，近景剖面對齊概念圖。"),
 "ss-scene-lane":("採用","兩棵樹往右 0.3 m、兩棵樹 ×0.89／×1.05，微調林蔭道兩側樹冠剖面。"),
 "ss-scene-shop":("採用","兩小群箱子移 0.2～0.4 m，幾乎沒差。"),
 "ss-scene-plaza":("不建議採用","左房子 ×1.12、右房子 ×0.95；目標函數進步，但 bench 總分 −0.2（結構、細節比小退）。"),
 "ss-scene-cottage":("不建議採用","右房子移約 1 m 並 ×0.95、路燈、樹微調；三層 mIoU 0.533→0.559，但結構、細節比退，總分 −0.1。"),
 "ss-scene-gate":("沒有動作","整個城牆幾乎是一個合併網格，能動的小群都黏在牆上或懸空，等同原模型。"),
 "ss-scene-mirror":("沒有動作","整個房間是一個合併網格，沒有合法的單元，等同原模型。"),
 "ss-scene-tragedy":("沒有動作","整個場景是一個合併網格，沒有合法的單元，等同原模型。"),
 "forest2":("參數 patch，待你決定","forest2.js 參數：樹群中心半徑 7＋r^0.8×52 → 5＋r^0.8×40（樹群離路近一點），遠處林牆 58＋R×45 → 50＋R×40（在霧內看得到）；數量、大小、不擋路規則都不動。三個亂數種子都比原本好。+3.7 大部分來自細節比。")}
for i in SCN:
    if i.startswith("street-"): SKY[i]=("採用","5 個視角共用 street.glb：林蔭段樹縮 ×0.8 並移 0.68 m、麵包店那側的樹往前 1.7 m、路燈 ×1.05；只有林蔭段視角有感，其他視角看到的房子是合併網格不能動。")
for i,(st,n) in SKY.items(): s("skyline-layout",i,st,n)
TD={"ss-scene-bakery":"第 2 輪調色（f 校正）。","ss-scene-gate":"第 2 輪調色。暗場景：底色調到上限亮度還是不夠，是燈的問題。","ss-scene-lane":"第 2 輪調色（加密度版 −0.2，不採用）。",
 "ss-scene-mirror":"第 2 輪調色。最暗的場景（ΔL −20），底色調到上限也救不起來。","ss-scene-plaza":"第 2 輪調色：石牆 v +0.375、灰泥 v +0.30 偏冷、深色木頭 v −0.30。直方圖交集 0.41→0.76。",
 "ss-scene-tragedy":"第 2 輪調色。","ss-scene-cottage":"第 2 輪調色＋密度（三角形 ×1.42，新加的樹在房子旁空地、有貼地）。",
 "ss-scene-forest":"第 2 輪調色＋密度（三角形 ×1.45）；只調色 +0.2，加密度後 +2.0，主要來自結構分數。","ss-scene-shop":"第 1 輪調色（第 2 輪 −0.3，比第 1 輪低）。暗場景。",
 "forest2":"forest2.js 頂點色 patch 建議（只拿來評分）。總分 +1.5，但亮度差反而變大（ΔL +5.9→+9.3，比概念圖更亮），明度、冷暖都頂到上限，分數主要來自細節比。建議在遊戲裡看過再決定。"}
for i in SCN:
    if i.startswith("street-"): s("tone-density",i,"待你決定","商店街 5 個視角共用 street.glb，第 1 輪調色：往借用的暗色概念圖靠，稍微壓暗、去黃。白天慶典風還看得出來，但牆面偏米灰。")
    else: s("tone-density",i,"待你決定" if i=="forest2" else "採用",TD.get(i,""))

GROUPS=[("遊戲版怪物",GAME),("劇情版怪物",SS),("場景",SCN)]
models={i:{"zh":BASE[i][0],"base":BASE[i][1]} for i in MON+SCN}
data=[]
for M in METHODS:
    S=parse(M["tag"]); items=[]
    for i in M["ids"]:
        b=BASE[i][1]; st,note=ST.get((M["key"],i),("採用",""))
        new=S[i][1] if i in S else None
        img=f"{M['key']}_{i}.jpg"; has=os.path.exists("img/"+img)
        items.append(dict(id=i,new=new,d=None if new is None else round(new-b,1),st=st,note=note,img=img if has else ""))
    diffs=[(x["d"] or 0) for x in items]
    proc=[x for x in items if x["new"] is not None]
    M2={k:v for k,v in M.items() if k not in("ids","tag")}
    M2.update(items=items,avg=round(sum(diffs)/len(diffs),2),avgp=round(sum(x["d"] for x in proc)/len(proc),2),n=len(items),np=len(proc),
              big=sum(1 for d in diffs if d>=3),worse=sum(1 for d in diffs if d<=-1),
              rev=sum(1 for x in items if x["st"] in("退回","不處理")),proc=f"{M['key']}_proc.jpg")
    data.append(M2)
DATA=json.dumps(dict(methods=data,models=models,groups=[[g,ids] for g,ids in GROUPS]),ensure_ascii=False)
tpl=open("template.html",encoding="utf-8").read()
open("index.html","w",encoding="utf-8").write(tpl.replace("/*DATA*/null",DATA))
imgs=[m["proc"] for m in data]+[x["img"] for m in data for x in m["items"] if x["img"]]
miss=[x for x in imgs if not os.path.exists("img/"+x)]
nomg=[(m["key"],x["id"]) for m in data for x in m["items"] if not x["img"]]
print("圖",len(imgs),"缺",miss,"沒有對照圖的",nomg)
for m in data: print(m["key"],m["avg"],m["avgp"],m["n"],m["np"],m["big"],m["worse"],m["rev"])
