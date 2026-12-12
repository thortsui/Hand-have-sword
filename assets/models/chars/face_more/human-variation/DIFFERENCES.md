# 人和人之間的臉差在哪裡：差異軸與族群常模

> 用途：遊戲主角 3D 臉部建模，從「平均臉」出發，只沿人與人之間的差異軸調整。
> 軸代號 A01–A23 固定，程式照這些代號讀。
> 數值以**東亞成年男性**為主。找不到東亞數字時，改用 Farkas 北美白人（NAW）常模並註明。
> 標「**估計**」的數字沒有查到可靠的族群平均，是依下面說明的推算方法得出，建議之後用參考照片實測來校正。
> 整理日期：2026-12-12（由 Claude 上網查證整理）

---

## 0. 來源清單（下文用 [S#] 引用）

| 編號 | 來源 | 連結 |
|---|---|---|
| S1 | Du L, Zhuang Z, Guan H, et al. *Head-and-Face Anthropometric Survey of Chinese Workers.* Ann Occup Hyg 2008;52(8):773–782。中國工人 3000 人（男 2026、女 974，18–66 歲），NIOSH 方法量測。表 5 是本文主要數字來源；表 7 轉列 GB 2428-81、GB/T 2428-1998、NIOSH 美國資料 | https://doi.org/10.1093/annhyg/men056 ・ 全文 https://stacks.cdc.gov/view/cdc/189638 |
| S2 | Farkas LG, Katic MJ, Forrest CR, et al. *International anthropometric study of facial morphology in various ethnic groups/races.* J Craniofac Surg 2005;16(4):615–646。華人（新加坡）男女各 30 人，另有 NAW 男 109、女 200 | https://doi.org/10.1097/01.scs.0000171847.58031.9e |
| S3 | Al-Sebaei MO. Head & Face Medicine 2015;11:4。本文表 4 轉列了 S2 的華人與 NAW 數值（n–sn、sn–gn、en–ex、en–en、al–al） | https://doi.org/10.1186/s13005-015-0064-y |
| S4 | Jayaratne YSN, Deutsch CK, Zwahlen RA. *Normative Findings for Periocular Anthropometric Measurements among Chinese Young Adults in Hong Kong.* BioMed Res Int 2013。3D 立體攝影，男 51、女 52，18–35 歲 | https://pmc.ncbi.nlm.nih.gov/articles/PMC3730197/ |
| S5 | Baik HS, Jeon JM, Lee HJ. *Facial soft-tissue analysis of Korean adults with normal occlusion using a 3-dimensional laser scanner.* Am J Orthod Dentofacial Orthop 2007;131:759–766（數值轉引自 S6） | https://doi.org/10.1016/j.ajodo.2005.08.038 |
| S6 | Menéndez López-Mateos ML, et al. BMC Oral Health 2019;19:196（討論段轉列 S5 的韓國數值） | https://pmc.ncbi.nlm.nih.gov/articles/PMC6714104/ |
| S7 | Oh MJ, Kang SJ, Jeon SP, Sun H. *Forehead Inclination in the Lateral Profile in Koreans.* Arch Plast Surg 2016;43(3):293–295。男女各 100 人 | https://pmc.ncbi.nlm.nih.gov/articles/PMC4876163/ |
| S8 | Wu F, et al. *Soft-tissue facial characteristics of attractive Chinese men compared to normal men.* Int J Clin Exp Med 2015;8(5):7977–7982 | https://pmc.ncbi.nlm.nih.gov/articles/PMC4509302/ |
| S9 | Kesterke MJ, et al. *Using the 3D Facial Norms Database to investigate craniofacial sexual dimorphism in healthy children, adolescents, and adults.* Biol Sex Differ 2016;7:23 | https://pmc.ncbi.nlm.nih.gov/articles/PMC4841054/ |
| S10 | Abudarham N, Yovel G. *Reverse engineering the face space: Discovering the critical features for face identification.* J Vis 2016;16(3):40 | https://doi.org/10.1167/16.3.40 ・ PDF https://people.socsci.tau.ac.il/mu/galityovel/files/2024/11/Reverseengineetingthefacespace2016.pdf |
| S11 | Sadr J, Jarudi I, Sinha P. *The role of eyebrows in face recognition.* Perception 2003;32(3):285–293 | https://doi.org/10.1068/p5027 |
| S12 | Toma AM, Zhurov A, Playle R, et al. *The assessment of facial variation in 4747 British school children.* Eur J Orthod 2012 | https://pubmed.ncbi.nlm.nih.gov/21934112/ |
| S13 | Claes P, et al. *Genome-wide mapping of global-to-local genetic effects on human facial shape.* Nat Genet 2018;50(3):414–423 | https://doi.org/10.1038/s41588-018-0057-4 |
| S14 | Le TT, Farkas LG, Ngim RCK, Levin LS, Forrest CR. *Proportionality in Asian and North American Caucasian faces using neoclassical facial canons as criteria.* Aesthetic Plast Surg 2002;26:64–69 | https://doi.org/10.1007/s00266-001-0033-7 |
| S15 | Heathcote JA. *Why do old men have big ears?* BMJ 1995;311:1668 | https://doi.org/10.1136/bmj.311.7021.1668 |
| S16 | Pecora NG, Baccetti T, McNamara JA. *The aging craniofacial complex: a longitudinal cephalometric study from late adolescence to late adulthood.* AJODO 2008 | https://media.dent.umich.edu/labs/mcnamara/files/The%20aging%20craniofacial%20complex-%20A%20longitudinal%20cephalometric%20study%20from%20late%20adolescence%20to%20late%20adulthood.pdf |
| S17 | *Aging of the Upper Lip: Part I: A Retrospective Analysis of Metric Changes in Soft Tissue on MRI.* Plast Reconstr Surg 2019（PubMed 30688885） | https://pubmed.ncbi.nlm.nih.gov/30688885/ |
| S18 | Sforza C, Ferrario VF 等。義大利 3D 唇形隨年齡變化研究。Ital J Anat Embryol 2010;115(1/2) | https://oajournals.fupress.net/index.php/ijae/article/view/1072 |
| S19 | Moon KM, et al. *Nasal Anthropometry on Facial Computed Tomography Scans for Rhinoplasty in Koreans.* Arch Plast Surg 2013;40(5):610–615 | https://doi.org/10.5999/aps.2013.40.5.610 |
| S20 | 亞洲隆鼻解剖回顧（鼻根位置、鼻樑長） | https://pmc.ncbi.nlm.nih.gov/articles/PMC4656173/ |
| S21 | Maurer D, Le Grand R, Mondloch CJ. *The many faces of configural processing.* Trends Cogn Sci 2002;6(6):255–260 | https://doi.org/10.1016/S1364-6613(02)01903-4 |
| S22 | Sinha P, Balas B, Ostrovsky Y, Russell R. *Face recognition by humans: Nineteen results all computer vision researchers should know about.* Proc IEEE 2006;94(11):1948–1962 | https://doi.org/10.1109/JPROC.2006.884093 |
| S23 | Ellis HD, Shepherd JW, Davies GM. *Identification of familiar and unfamiliar faces from internal and external features.* Perception 1979;8(4):431–439 | https://doi.org/10.1068/p080431 |
| S24 | Haig ND. *The effect of feature displacement on face recognition.* Perception 1984;13(5):505–512 | https://doi.org/10.1068/p130505 |
| S25 | Tanaka JW, Farah MJ. *Parts and wholes in face recognition.* Q J Exp Psychol A 1993;46(2):225–245 | https://doi.org/10.1080/14640749308401045 |
| S26 | Mendelson B, Wong CH. *Changes in the facial skeleton with aging.* Aesthetic Plast Surg 2012;36(4):753–760 | https://doi.org/10.1007/s00266-012-9904-3 |
| S27 | Legan HL, Burstone CJ. *Soft tissue cephalometric analysis for orthognathic surgery.* J Oral Surg 1980;38:744–751（軟組織面凸角 G′–Sn–Pg′ = 12°±4°，以 180° 減之約 168°） | https://pubmed.ncbi.nlm.nih.gov/?term=Legan+Burstone+1980+soft+tissue+cephalometric+analysis+orthognathic |
| S28 | Byrd HS, Hobar PC. *Rhinoplasty: a practical guide for surgical planning.* Plast Reconstr Surg 1993;91(4):642–654（鼻根理想高度：角膜平面前 9–14 mm，白人理想值，不是族群平均） | https://pubmed.ncbi.nlm.nih.gov/?term=Byrd+Hobar+1993+rhinoplasty+practical+guide+surgical+planning |
| S29 | 3D 形變模型：BFM（Paysan et al. 2009）https://faces.dmi.unibas.ch/bfm/ ・FLAME（Li et al. 2017, ACM TOG 36(6)）https://flame.is.tue.mpg.de/ ・LSFM（Booth et al. 2016 CVPR / IJCV 2018）https://ibug.doc.ic.ac.uk/resources/lsfm/ ・ICT-FaceKit https://github.com/ICT-VGL/ICT-FaceKit | 見左 |
| S30 | Abudarham N, Shkiller L, Yovel G. *Critical features for face recognition.* Cognition 2019 | https://pubmed.ncbi.nlm.nih.gov/?term=Abudarham+Shkiller+Yovel+critical+features+face+recognition |
| S31 | 韓國 Size Korea 國民人體尺寸（含頭面部） | https://sizekorea.kr |
| S32 | 日本 AIST 人體尺寸／頭部尺寸資料庫（河內・持丸） | https://www.airc.aist.go.jp/dhrt/head/index.html |

> 說明：S27、S28、S30 的連結是 PubMed 搜尋頁，因為我這次沒有直接打開原文核對 DOI，引用的數字是教科書常見值，使用前建議再核對一次。S31、S32 是資料庫入口，本次**沒有**從裡面取數字（需要登入或付費下載）。
> 「NIOSH 美國」數字（Zhuang & Bradtmiller 2005）沒有另外查原文，是轉引自 S1 表 7。

---

## 1. 逐軸說明

符號：M = 男、F = 女；CN = 中國／華人、KR = 韓國、NAW = 北美白人。數字是平均 ± 標準差。

### A01 臉寬 zy–zy（顴骨間寬）
- 定義：左右顴弓最外側點（zygion, zy）之間的直線距離，代表臉最寬的地方。
- 量法：正面，取兩側 zy，量水平直線距離。NIOSH 稱為 face width（bizygomatic breadth）。
- 數值：
  - CN-M **147.5 ± 4.7 mm**；CN-F 139.9 ± 6.3 [S1]
  - GB/T 2428-1998 CN-M 143.0 ± 3.9；GB 2428-81 CN-M 144.5（無 SD）[S1 表 7]
  - NIOSH 美國 M 143.5 ± 6.9、F 135.1 ± 6.5 [S1 表 7 轉引]
- 備註：S1 指出中國人比美國人「臉更寬、更短」。

### A02 下顎角寬 go–go
- 定義：左右下顎角點（gonion, go）之間的距離。
- 量法：正面量直線距離。軟組織的 go 要用手摸才找得到，3D 掃描很難定位，所以**不同研究差很多**（見下）。
- 數值：
  - CN-M **119.0 ± 8.5 mm**；CN-F 114.2 ± 10.6 [S1，人工觸診]
  - KR-M 127.38 ± 7.43；KR-F 118.01 ± 7.41 [S5，3D 雷射，轉引自 S6]
  - CN-M 97.8 ± 4.1（一般男性對照組，定義不同）[S8]
  - NIOSH 美國 M 120.4 ± 10.4、F 110.1 ± 8.9 [S1 表 7]
- 備註：程式建議用 S1 的值，並記得這條軸的 SD 很大，主要來自定義誤差。

### A03 形態臉高 n–gn
- 定義：鼻根點（nasion, n）到頦下點（gnathion, gn）。
- 數值：
  - KR-M **121.42 ± 6.03 mm**；KR-F 114.41 ± 5.89 [S5→S6，N–Me]
  - CN-M 117.3 ± 5.6；CN-F 110.3 ± 7.2 [S1，sellion–menton「face length」，起點是鼻樑最凹點，所以比 n–gn 短一點]
  - CN-M 依 S2 估：n–sn 53.5 + sn–gn 72.7 ≈ 126.2（同一樣本兩段相加，SD 不可直接相加）[S2→S3]
  - NIOSH 美國 M 122.7 ± 7.0、F 113.4 ± 6.1 [S1 表 7]
- 程式採用值：**121.4 ± 6.0**（S5，定義最接近）。

### A04 上臉高 n–sto
- 定義：n 到口裂中點（stomion, sto）。
- 數值：**估計** CN-M ≈ 74.5 ± 4（= A05 53.5 + A14 估計 21）。
- 估計依據：沒查到直接量 n–sto 的東亞資料，用 S2 的 n–sn 加 A14 估計值推算。

### A05 鼻高 n–sn
- 定義：n 到鼻下點（subnasale, sn）。
- 數值：
  - CN-M **53.5 ± 2.8 mm**；CN-F 51.7 ± 3.3 [S2→S3]
  - NAW-M 54.8 ± 3.3；NAW-F 50.6 ± 3.1 [S2→S3]
  - KR-M 53.26 ± 3.46；KR-F 48.4 ± 4.52 [S5→S6]
  - CN-M 50.7 ± 2.9（sellion–subnasale）[S1]
- 備註：S9 指出鼻高在成人男女間**沒有顯著差異**。

### A06 下臉高 sn–gn
- 數值：CN-M **72.7 ± 5.2 mm**；CN-F 66.4 ± 5.6；NAW-M 72.6 ± 4.5；NAW-F 64.3 ± 4.0 [S2→S3]

### A07 內眥間距 en–en
- 定義：兩眼內眼角點（endocanthion, en）之間的距離。
- 數值：
  - CN-M **37.9 ± 3.3 mm**；CN-F 36.5 ± 3.2 [S2→S3]
  - NAW-M 33.3 ± 2.7；NAW-F 31.8 ± 2.3 [S2→S3]
  - 香港 CN-M 40.61 ± 4.91；CN-F 38.27 ± 2.61 [S4，3D]
- 備註：東亞人內眥距比白人寬約 4–5 mm，是族群差異最明顯的軸之一 [S2, S14]。

### A08 外眥寬 ex–ex
- 數值：香港 CN-M **93.00 ± 5.56 mm**；CN-F 88.39 ± 3.74 [S4]
- 眼裂長 en–ex：CN-M 29.4 ± 1.2、CN-F 28.5 ± 1.8；NAW-M 31.3 ± 1.2、NAW-F 30.7 ± 1.2 [S2→S3]；香港 CN-M 右 27.64 ± 1.67 [S4]
- 備註：S4 指出東亞人眼裂較短，但外眥寬和其他族群差不多（因為內眥距較寬）。

### A09 眼裂高 ps–pi
- 定義：上眼瞼緣最高點（palpebrale superius, ps）到下眼瞼緣最低點（palpebrale inferius, pi）。
- 數值：香港 CN-M **11.6 ± 1.4 mm**（右 11.55 ± 1.05、左 11.64 ± 1.71）；CN-F 右 11.94 ± 1.23 [S4]
- 眼高／眼長比：CN-M 41.8–43.1%，CN-F 約 45.9%，女性眼睛相對較圓 [S4]
- 備註：3D 立體攝影量到的值偏大，傳統卡尺通常是 8–10 mm。建模時建議用比例（眼高 ≈ 眼長的 42%）。

### A10 鼻寬 al–al
- 定義：兩側鼻翼最外點（alare, al）之間的距離。
- 數值：
  - CN-M **39.2 ± 2.9 mm**；CN-F 37.2 ± 2.1 [S2→S3]
  - CN-M 39.2 ± 2.4；CN-F 36.1 ± 3.1 [S1，nose breadth]
  - NAW-M 34.9 ± 2.1；NAW-F 31.4 ± 2.0 [S2→S3]
- 備註：東亞人鼻子明顯較寬（約大 4 mm）[S2, S14]。

### A11 鼻尖突出 sn–prn（水平深度）
- 定義：鼻下點到鼻尖點（pronasale, prn）的前後深度。
- 數值：
  - CN-M **18.9 ± 1.9 mm**；CN-F 17.7 ± 2.4 [S1，nose protrusion]
  - GB/T 2428-1998 CN-M 20.0 ± 1.1；GB 2428-81 CN-M 18.1 [S1 表 7]
  - NIOSH 美國 M 21.1 ± 2.7、F 19.8 ± 2.7 [S1 表 7]

### A12 鼻根高度（nasion 比內眼角前多少）
- 定義：軟組織 n 在前後方向上，比內眼角 en 往前突出多少（mm）。
- 數值：**估計** CN-M ≈ 11 ± 3 mm（可信度低）。
- 估計依據：
  - S28 白人理想鼻根高度為「角膜平面前 9–14 mm」，而內眼角大約在角膜頂點後方幾 mm；東亞人鼻根普遍較低 [S20：亞洲人理想鼻根約在雙眼皮摺線高度，鼻樑 n–prn 約 45–50 mm、比白人短]。
  - 韓國 CT：鼻根到鼻骨尖直線長 M 21.28 mm、F 18.02 mm；鼻額角 M 約 131°、F 約 141° [S19]（不是本軸，但可做為鼻根低平程度的參考）。
- 建議：用主角參考圖側面實測校正。

### A13 口寬 ch–ch
- 定義：兩側口角點（cheilion, ch）的距離。
- 數值：CN-M **52.2 ± 3.4 mm**；CN-F 49.8 ± 4.6 [S1，lip length]；GB/T 2428-1998 CN-M 48.0 ± 1.2；NIOSH 美國 M 51.1 ± 4.2 [S1 表 7]
- 備註：S2、S14 指出東亞人口寬相對較小；但 S1 工人樣本反而比美國人寬。兩邊方法不同，以 S1 為準。

### A14 人中長／上唇高 sn–sto
- 數值：**估計** CN-M ≈ 21 ± 2 mm。
- 估計依據：沒查到可直接引用的東亞男性 sn–sto 平均（2013 年 BJOMS 香港口唇 3D 研究 https://pubmed.ncbi.nlm.nih.gov/24094549/ 有量，但這次打不開全文）。依古典比例「上唇高 ≈ 下臉高 sn–gn 的 1/3」，72.7 / 3 ≈ 24；3D 研究常見亞洲男性 19–23 mm，因此取 21。
- 年齡：上唇隨年齡變長，65–80 歲男性比 20–30 歲長約 18% [S17]。

### A15 唇紅厚 ls–li（上下唇紅高合計）
- 定義：上唇紅最高點（labiale superius, ls）到下唇紅最低點（labiale inferius, li），閉口時量。
- 數值：**估計** CN-M ≈ 17 ± 3 mm（上唇紅約 7–8、下唇紅約 9–10）。
- 估計依據：沒查到可直接引用的數字。2023 年中國 3D 研究指出男女唇紅高度相近、隨年齡變薄；S9 也顯示白人成人唇紅高度幾乎沒有性別差異（d = 0.05）。
- 這條軸**對辨識非常重要**（S10 感知敏感度第一名）。

### A16 下巴高 sto–gn
- 數值：**估計** CN-M ≈ 51.7 ± 4.5 mm（= A06 72.7 − A14 估計 21）。
- 參考：韓國研究指出韓國人 pogonion–menton（下巴本體）比西方人短（Korean J Oral Maxillofac Surg 2000，https://koreascience.kr/article/JAKO200003534121566.pdf）。

### A17 下巴突出（軟組織面凸角 g–sn–pg）
- 定義：軟組織眉間點 g、sn、軟組織頦前點 pg 三點的夾角。180° 是直線，數字越小臉越凸、下巴越後縮。
- 數值：
  - 白人常模約 **168° ± 4°**（凸度 12° ± 4°）[S27]
  - **估計** CN-M ≈ 166° ± 5°：東亞人常見雙顎前突、下巴較後縮，所以略凸。
  - 參考：中國一般男性 n–prn–pg 角 159.3 ± 5.0°，帥哥組 150.2 ± 5.2°（定義不同，含鼻）[S8]

### A18 眉骨突出（g 比 n 前多少）
- 數值：**估計** CN-M ≈ 6 ± 2 mm（白人男性更大）。
- 估計依據：沒查到東亞量化數據。S9 顯示白人成人前額、眉骨區是性別差異最大的區域之一；東亞人眉骨普遍較平。建議用參考圖側面校正。

### A19 額頭斜度
- 定義：髮際點（trichion）到眉間點（glabella）的連線，相對於法蘭克福水平面垂線的角度；負值表示往後倒。
- 數值：KR-M **−15.9°**（95% CI −16.81 ～ −14.92）；KR-F −12.47° [S7]
- SD：原文只給 95% 信賴區間；由 n = 100 反推 SD ≈ 4.8°（**推算值**）。
- 年齡：KR-M 20 多歲 −13.0°，40 多歲 −18.5° [S7]。
- 白人：Farkas 1985 依古畫測得約 −5.5°（轉引自 S7）。

### A20 顴骨突出（malar 前突）
- 數值：**未查到，估計**。以 z 分數處理（0 = 平均）。
- 估計依據：東亞人顴骨普遍較寬且前外側較突（S1 的臉寬比美國人大是間接證據）。沒找到可靠 mm 常模。

### A21 眉眼距（眉下緣到上眼瞼 ps）
- 數值：**估計** CN-M ≈ 16 ± 3 mm。
- 估計依據：沒查到東亞常模。眉毛位置與粗細是辨識的重要線索（S11：把眉毛拿掉比把眼睛拿掉更難認出名人；S10：眉毛粗細屬於高敏感度特徵）。

### A22 耳垂高度／耳長 sa–sba
- 定義：耳長 = 耳上點（superaurale, sa）到耳下點（subaurale, sba）；耳垂高度 = sba 相對 sn 的高低差（正值表示耳垂比鼻下點低）。
- 數值：
  - 耳長：**估計** CN-M ≈ 63 ± 4 mm。依據：中國 3D 耳廓研究指出男性耳長顯著大於女性，但沒取得數字；一篇小耳症研究健側耳長 58.88 ± 4.77（男女混合）。新古典比例「耳長 ≈ 鼻高 n–sn（53–55）」在多數人身上不成立，真實耳朵通常更長。
  - 耳垂高度：**估計** 0 ± 5 mm（耳垂大約與鼻下點同高）。
- 年齡：耳長成年後仍持續變長，每年約 +0.22 mm [S15]。

### A23 臉深 t–sn
- 定義：耳屏點（tragion, t）到 sn 的前後距離（或直線距離）。
- 數值：**估計** CN-M 直線距離 ≈ 120 ± 6 mm。
- 估計依據：S1 的 bitragion–subnasale 弧長 CN-M 302.5 ± 10.4（半弧 ≈ 151）；弧線比直線長，取約 0.8 倍。S9 顯示「中臉深度」是白人成人性別差異最大的量測之一（d = 1.76）。

### 頭型指數（頭寬／頭長 × 100）— 未使用（被頭髮擋住）
- CN-M 頭寬 157.2 ± 5.3、頭長 185.7 ± 5.8 → 指數 ≈ **84.7**（短頭型）；CN-F 150.5 ± 7.1 / 176.7 ± 7.5 → ≈ 85.2 [S1]
- 分級（Martin–Saller）：長頭 < 76、中頭 76–80.9、短頭 81–85.4、超短頭 ≥ 85.5。

### 文獻上重要但我們量不到或沒採用的軸（未使用）
| 項目 | 為什麼重要 | 來源 |
|---|---|---|
| 眉毛粗細、濃淡 | 高辨識敏感度（0.71 / 0.63）；把眉毛拿掉會大幅降低名人辨識率 | S10, S11 |
| 眼睛顏色 | 高敏感度（0.75 / 0.73）；東亞人變化小 | S10 |
| 髮色、髮長、髮際線（額頭高） | 髮色 0.77 / 0.71；額頭高 0.65 / 0.69；陌生人臉很依賴外輪廓和髮型 | S10, S23 |
| 膚色、膚質 | 中等敏感度 | S10 |
| 耳朵外張 | 敏感度 0.71 / 0.60 | S10 |
| 雙眼皮／內眥贅皮 | 東亞人眼形的關鍵差異 | （未查到量化常模） |
| 鼻額角 | KR-M 約 131°、KR-F 約 141° | S19 |
| 臉頰豐滿度（凹陷↔飽滿） | 中等敏感度 0.41 / 0.57 | S10 |

---

## 2. 臉部形狀 PCA：前幾個主成分通常代表什麼

| 研究／模型 | 前幾個主成分 | 來源 |
|---|---|---|
| Toma 2012（英國 15.5 歲青少年 4747 人，21 個 3D 特徵點，先做 Procrustes 對齊） | 14 個主成分解釋 82% 變異；**前 3 個（46%）＝臉高、臉寬、鼻子突出**；男女結果相似 | S12 |
| Claes 2018（歐裔 2329 人，密集 3D 網格） | 不用單一 PCA，而是把臉依相關性分層切塊（全臉→分區→局部，共 5 層），每塊各自做 PCA；全臉層主要是整體比例，局部層是鼻、唇、下巴、眼周 | S13 |
| BFM / FLAME / LSFM / ICT-FaceKit | 這些模型都是用大量 3D 掃描做 PCA。依官方展示圖和使用經驗：前幾個形狀成分通常是**整體大小與長寬比**，接著是**下顎／下巴前後與寬窄**、**鼻子大小與突出**、**男女化**（眉骨、下巴、臉寬）以及族群相關成分（LSFM 有年齡、族群的分布圖）。各模型的排序不同，論文沒有正式逐一說明每個成分的含義。 | S29 |
| Kesterke 2016 | 男性在所有區域都比較大；性別差異主要表現在**大小**，形狀差異集中在前額／眉骨、鼻子、下巴 | S9 |

> 「Hu 2017」：沒查到可以明確對應的臉形 PCA 文獻，這次不引用，避免編造。

對我們的啟示：
- 第 1 個成分幾乎都是「整體大小」，建模時先固定頭身比例，不要讓大小吃掉其他軸的效果。
- 接下來是長寬比（A01 / A03）、鼻子（A10 / A11 / A12）、下顎和下巴（A02 / A16 / A17）。這幾條也正好是 S12 的前 3 個成分。

---

## 3. 臉型分類：形態臉指數

形態臉指數 = n–gn ÷ zy–zy × 100（Martin–Saller 分級，Farkas 1994 沿用）：

| 分級 | 中文 | 指數（男） |
|---|---|---|
| hypereuryprosopic | 超闊臉 | ≤ 79.9 |
| euryprosopic | 闊臉 | 80.0–84.9 |
| mesoprosopic | 中臉 | 85.0–89.9 |
| leptoprosopic | 狹臉 | 90.0–94.9 |
| hyperleptoprosopic | 超狹臉 | ≥ 95.0 |

（分級界線是人類學教科書的常見值，出處是 Martin R, Saller K. *Lehrbuch der Anthropologie*, 1957，本次沒有線上原文連結。）

東亞男性推算：
- 用 S5 臉高 121.4 ÷ S1 臉寬 147.5 ≈ **82.3 → 闊臉**
- 用 S1 自己的 117.3 ÷ 147.5 ≈ 79.5 → 超闊臉邊界（sellion–menton 比 n–gn 短，所以偏低）
- S1、S14 都指出東亞人臉比白人寬、短。

---

## 4. 性別差異與年齡差異

### 4.1 男 vs 女
**白人成人（22–25 歲），Cohen's d，正值 = 男大** [S9]：

| 量測 | d |
|---|---|
| 下臉深度（下巴到耳的前後深） | 2.10 |
| 鼻翼長 | 2.00 |
| 頭顱最大長 | 1.84 |
| 中臉深度（A23 相關） | 1.76 |
| 顱底寬 | 1.74 |
| 上臉深度 | 1.62 |
| 形態臉高 n–gn（A03） | 1.58 |
| 鼻寬 al–al（A10） | 1.57 |
| 內眥距 en–en（A07） | 0.61 |
| 鼻突出（A11） | 0.62 |
| 眼裂長 | 0.46（不顯著） |
| 上／下唇紅高（A15） | 0.05 |
| 鼻高 n–sn（A05） | 各年齡都不顯著 |

**中國工人（由 S1 表 5 推算，d ≈ 差值 ÷ 合併 SD）**：
| 軸 | 男 − 女（mm） | d（約） |
|---|---|---|
| 頭長 | 9.0 | 1.4 |
| 臉寬 A01 | 7.6 | 1.4 |
| 臉長（約 A03） | 7.0 | 1.1 |
| 鼻寬 A10 | 3.1 | 1.2 |
| 口寬 A13 | 2.4 | 0.6 |
| 鼻突出 A11 | 1.2 | 0.6 |
| 下顎角寬 A02 | 4.8 | 0.5 |

香港 3D：ex–ex 男大 4.6 mm（d ≈ 1.0）、en–en 男大 2.3 mm（d ≈ 0.6），眼裂高沒有差異；女性眼高／眼長比較大（眼睛較圓）[S4]。韓國：額頭男性較後傾（−15.9° vs −12.5°）[S7]。

**重點**：男女差異主要在**整體大小、臉深、臉高、鼻寬、眉骨／額頭、下顎**；唇紅厚、眼裂高、鼻高幾乎沒有性別差異。

### 4.2 年齡（成年以後）
| 變化 | 方向 | 來源 |
|---|---|---|
| 耳長 | 每年約 +0.22 mm，終生持續 | S15 |
| 上唇（sn–sto） | 變長、變薄：65–80 歲比 20–30 歲長約 18%，厚度減少約 33%（男） | S17 |
| 唇紅高、唇紅體積 | 變小、變薄 | S18 |
| 鼻子 | 鼻尖、鼻小柱下垂，鼻子看起來變長 | S16 |
| 額頭 | KR-M 往後傾 20 多歲 −13° → 40 多歲 −18.5° | S7 |
| 骨骼 | 眼眶變大、上頜後縮、梨狀孔變寬、下顎角變鈍，中臉支撐變少 | S26 |
| S1 的迴歸分析 | 成年工人臉部尺寸隨年齡的變化 < 1 mm（線性尺寸本身變化不大，主要是軟組織下垂和體積流失） | S1 |

---

## 5. 人類辨識人臉最依賴哪些特徵

1. **眼睛區域與眉毛**：Sadr 2003 把名人照片的眉毛修掉，辨識率下降的幅度比把眼睛修掉還大 [S11]。S22 整理的 19 條人類辨識結果也指出眉毛和眼周最重要。
2. **高感知敏感度（critical features）**：Abudarham & Yovel 2016 建了 20 個特徵的臉空間，測量人對每個特徵差異的敏感度（兩個實驗的評分一致性）[S10]：
   - 高：唇厚 0.80 / 0.75、髮色 0.77 / 0.71、眼睛顏色 0.75 / 0.73、眼形 0.72 / 0.61、眉毛粗細 0.71 / 0.63、耳朵外張 0.71 / 0.60、額頭高 0.65 / 0.69、眼睛大小 0.65 / 0.68
   - 中：下顎寬 0.58 / 0.54、眉形 0.58 / 0.47、鼻子大小 0.49 / 0.60、臉部比例 0.53 / 0.38
   - 低：下巴形狀 0.54 / 0.12、**眼距 0.37 / 0.27、口寬 0.34 / 0.21**
   - 只改高敏感度特徵，人就會覺得「換了一個人」；只改低敏感度特徵，人還是認為是同一個人。這些特徵在不同頭部角度下也一樣有效 [S10, S30]。
3. **外輪廓 vs 內部特徵**：認陌生人時很依賴外輪廓（臉形、髮型）；認熟人時主要靠內部特徵（眼、鼻、嘴）[S23]。
4. **配置／二階關係（configural processing）**：人看臉是看整體，特徵之間的間距（例如眼睛的高低、眼口距離）有影響 [S21, S25]；眼睛和嘴巴上下移動一點點就看得出來，比左右移動更敏感 [S24]。
   - 註：S10 顯示「眼距」本身的敏感度低。合理的解讀是：人對**垂直方向**的配置（眼睛高低、眉眼距、人中長）比對眼距更敏感（S24）。

對建模的啟示：要做出「這個人」的感覺，優先調**唇厚、眼形（眼高／眼長）、眉毛位置與粗細、臉寬和下顎**；眼距和口寬改了也不太會讓人覺得像或不像。

---

## 6. 總表

權重 1–5 代表這條軸對「像不像」的影響，依據：
- (a) S10 的感知敏感度
- (b) S11、S22 的眼眉區域重要性
- (c) S23 的外輪廓（遊戲角色常在遠處和側面出現，外輪廓佔比高）
- (d) S12 的 PCA 前幾個成分（臉高、臉寬、鼻突出）
- (e) 側面能不能看出來（3D 角色會被從各角度看）

| 軸 | 中文名 | 東亞男 平均 | SD | 單位 | 來源 | 權重 | 權重依據 |
|---|---|---|---|---|---|---|---|
| A01 | 臉寬 zy–zy | 147.5 | 4.7 | mm | S1 | 4 | 外輪廓、PCA 第 2 個成分、臉部比例 |
| A02 | 下顎角寬 go–go | 119.0 | 8.5 | mm | S1 | 4 | 下顎寬敏感度中等；決定臉形（方臉／瓜子臉） |
| A03 | 形態臉高 n–gn | 121.4 | 6.0 | mm | S5 | 4 | PCA 第 1 個成分；外輪廓 |
| A04 | 上臉高 n–sto | 74.5 | 4.0 | mm | 估計（S2＋A14） | 2 | 和 A05、A14 重複 |
| A05 | 鼻高 n–sn | 53.5 | 2.8 | mm | S2 | 3 | 垂直配置（S24） |
| A06 | 下臉高 sn–gn | 72.7 | 5.2 | mm | S2 | 3 | 外輪廓、下巴長短 |
| A07 | 內眥間距 en–en | 37.9 | 3.3 | mm | S2 | 2 | 眼距敏感度低（S10） |
| A08 | 外眥寬 ex–ex | 93.0 | 5.6 | mm | S4 | 2 | 同上；會帶動眼長 |
| A09 | 眼裂高 ps–pi | 11.6 | 1.4 | mm | S4 | 5 | 眼形、眼睛大小敏感度高；眼眉區最重要 |
| A10 | 鼻寬 al–al | 39.2 | 2.9 | mm | S2 | 3 | 鼻子大小中等；正面明顯 |
| A11 | 鼻尖突出 sn–prn | 18.9 | 1.9 | mm | S1 | 3 | PCA 第 3 個成分；側面明顯 |
| A12 | 鼻根高度 | 11 | 3 | mm | 估計 | 4 | 側面／45° 輪廓的關鍵；東西方臉差最大的地方之一 |
| A13 | 口寬 ch–ch | 52.2 | 3.4 | mm | S1 | 2 | 口寬敏感度最低（S10） |
| A14 | 人中長 sn–sto | 21 | 2 | mm | 估計 | 3 | 垂直配置敏感；年齡感 |
| A15 | 唇紅厚 ls–li | 17 | 3 | mm | 估計 | 5 | 敏感度第一名（唇厚 0.80） |
| A16 | 下巴高 sto–gn | 51.7 | 4.5 | mm | 估計（S2−A14） | 3 | 外輪廓 |
| A17 | 面凸角 g–sn–pg | 166 | 5 | 度 | 估計（S27 白人 168±4） | 4 | 側面最大的輪廓特徵；下巴形狀在正面敏感度低，在側面明顯 |
| A18 | 眉骨突出 g−n | 6 | 2 | mm | 估計 | 3 | 性別差異大；影響眼窩陰影 |
| A19 | 額頭斜度 | −15.9 | 4.8 | 度 | S7（SD 推算） | 2 | 被瀏海擋住時影響小；額頭高敏感度屬於髮際線 |
| A20 | 顴骨突出 | 0 | 1 | z 分數 | 未查到 | 3 | 臉頰形狀中等敏感度 |
| A21 | 眉眼距 | 16 | 3 | mm | 估計 | 4 | 眉毛最重要（S11）；垂直配置 |
| A22 | 耳長 sa–sba（耳垂高度另計 0 ± 5） | 63 | 4 | mm | 估計 | 1 | 常被頭髮擋住；耳朵外張才是高敏感度特徵 |
| A23 | 臉深 t–sn | 120 | 6 | mm | 估計（S1 弧長） | 2 | 只有側面看得出；性別差異大 |
| — | 頭型指數（未使用） | 84.7 | — | % | S1 推算 | — | 被頭髮擋住 |

### 最重要的 10 條軸（依權重，同分時以感知證據強弱排序）
1. **A15 唇紅厚**：S10 敏感度第一
2. **A09 眼裂高（眼形）**：S10 眼形、眼睛大小都高；S22 眼眉區最重要
3. **A21 眉眼距**：S11 眉毛的重要性；S24 垂直配置敏感
4. **A03 形態臉高**：PCA 第 1 個成分＋外輪廓
5. **A01 臉寬**：PCA 前幾個成分＋外輪廓
6. **A02 下顎角寬**：S10 下顎寬中等敏感度；臉形分類主要靠它
7. **A17 下巴突出（面凸角）**：側面輪廓
8. **A12 鼻根高度**：側面和 45° 角的鼻樑輪廓
9. **A11 鼻尖突出**：S12 PCA 第 3 個成分
10. **A10 鼻寬**：正面鼻子大小

（A14 人中長、A18 眉骨並列第 11）

---

## 7. 待補／限制
- A04、A12、A14、A15、A16、A17（東亞）、A18、A20、A21、A22、A23 都是估計值，最可能取得實測數字的地方：香港 3D 口唇研究（BJOMS 2013，PubMed 24094549）、中國 3D 唇形研究（Aesthet Surg J 2023）、Size Korea、AIST 頭部資料庫、GB/T 2428-1998 原文。
- go–go（A02）在不同研究差到 30 mm，主要是軟組織 gonion 的定義不同，程式建議只拿它的「相對變化」用。
- S1 是 18–66 歲工人，S2、S4、S5 是年輕成人，混用時平均年齡不同；成人線性尺寸隨年齡變化 < 1 mm（S1），影響不大。

---

## 8. 程式實際怎麼用這些軸（src/face_more_human_variation.py，2026-12-12 補）
- 程式多加兩條軸：**A24 下巴寬**（正面剪影，me 上 15～30 mm）、**A25 上唇前突**（ls 比 sn 前多少）。A24 在 ICT 標準答案頭上被脖子剪影污染、主角照片也量不到 → 只量不調。
- 程式的 A01、A20 不是 zy–zy，而是 3/4 照片遠側臉頰輪廓（眼角下 5～20 mm、鼻翼高），只能跟 ICT 人群比 z；A17 量的是 pg 比 sn 前後差（mm），不是面凸角；A19 量的是 g 上 25 mm 的側面輪廓後退量（mm）。這幾條沒有文獻常模可比。
- A23 拿掉文獻比較：文獻 t–sn 是 3D 直線距離，程式量前後深度；而且 ICT 沒有耳屏點，用 iBUG 0（下顎輪廓起點）代替，主角照片標的是真的耳屏 → 主角這軸 z＝+5.6 主要是定義不合，調整時被截到 +3 SD。
- 文獻常模（東亞男）整理在 norms.json；z 有兩種：**ICT 人群 z**（照片量到 − 平均頭）/ ICT 人群標準差）、**文獻 z**（照片量到 − 東亞男平均）/ SD）。照片的 mm 尺度來自點深度工具的相機（以 MPFB 主角模型為尺），絕對值只能當參考。

## 9. 主角的結果（照片量到，2026-12-12）
| 軸 | 名稱 | 照片 mm | 平均頭 mm | 調整後 mm | ICT 人群 SD | z（ICT 人群） | z（文獻東亞男） | 調整後 z | 拿來調 |
|---|---|---|---|---|---|---|---|---|---|
| A01 | 臉寬（3/4 輪廓） | 95.9 | 101.0 | 97.0 | 6.5 | −0.78 | — | −0.61 | 是 |
| A02 | 下顎寬（正面剪影） | 116.8 | 117.3 | 115.2 | 7.9 | −0.06 | −0.26 | −0.26 | 是 |
| A03 | 形態臉高 n–gn | 114.5 | 113.4 | 114.3 | 6.8 | +0.16 | −1.15 | +0.13 | 是 |
| A04 | 上臉高 n–sto | 72.8 | 73.0 | 73.0 | 4.6 | −0.03 | −0.42 | 0.00 | 是 |
| A05 | 鼻高 n–sn | 49.7 | 51.9 | 50.5 | 3.2 | −0.70 | −1.37 | −0.44 | 是 |
| A06 | 下臉高 sn–gn | 64.8 | 61.5 | 63.8 | 5.0 | +0.68 | −1.51 | +0.46 | 是 |
| A07 | 內眥間距 | 36.9 | 38.3 | 37.7 | 3.6 | −0.39 | −0.30 | −0.17 | 是 |
| A08 | 外眥寬 | 99.1 | 92.6 | 96.2 | 5.2 | +1.26 | +1.10 | +0.70 | 是 |
| A09 | 眼裂高 | 8.8 | 8.0 | 8.8 | 1.2 | +0.59 | −2.01 | +0.58 | 是 |
| A10 | 鼻寬（鼻翼基部） | 35.9 | 26.0 | 29.0 | 2.8 | +3.52 | −1.14 | +1.06 | 是 |
| A11 | 鼻尖突出 | 12.9 | 19.1 | 16.1 | 2.7 | −2.26 | −3.17 | −1.07 | 是 |
| A12 | 鼻根高度 | 11.9 | 16.7 | 13.7 | 4.0 | −1.20 | +0.30 | −0.76 | 是 |
| A13 | 口寬 | 47.4 | 52.6 | 50.6 | 4.0 | −1.31 | −1.43 | −0.50 | 是 |
| A14 | 人中／上唇高 | 23.2 | 21.1 | 22.5 | 2.6 | +0.82 | +1.09 | +0.55 | 是 |
| A15 | 唇紅厚 | 15.0 | 18.4 | 18.8 | 3.9 | −0.88 | −0.68 | +0.09 | 是 |
| A16 | 下巴高 | 41.7 | 40.4 | 41.3 | 3.6 | +0.35 | −2.23 | +0.25 | 是 |
| A17 | 下巴突出（pg−sn） | −14.9 | −20.1 | −15.7 | 5.0 | +1.02 | — | +0.86 | 是 |
| A18 | 眉骨突出 | 6.6 | 4.5 | 8.3 | 2.0 | +1.02 | +0.29 | +1.87 | 是 |
| A19 | 額頭斜度 | — | — | — | 2.3 | +3.95 | — | +1.58 | 是 |
| A20 | 頰前突（3/4 輪廓） | 84.9 | 87.4 | 83.9 | 7.1 | −0.35 | — | −0.50 | 是 |
| A21 | 眉眼距 | 16.6 | 21.3 | 19.2 | 1.9 | −2.43 | +0.21 | −1.09 | 是 |
| A22 | 耳垂高度 | 14.3 | 18.3 | 16.8 | 5.5 | −0.73 | +2.87 | −0.28 | 是 |
| A23 | 臉深（耳屏→sn） | 90.8 | 68.3 | 70.5 | 4.0 | +5.59（定義不合） | — | +0.55 | 是（截到 ±3） |
| A24 | 下巴寬 | 量不到 | 93.9 | 90.9 | — | — | — | — | 否 |
| A25 | 上唇前突 | −2.0 | −0.4 | 0.9 | 3.0 | −0.55 | — | +0.39 | 是 |

（A19 的 mm 是相機座標，絕對值無意義，只看 z。）
- 主角跟 ICT 平均頭差最多（|z|≥1）：鼻翼寬（+3.5）、額頭後斜（+4.0）、眉眼距小（−2.4）、鼻尖不突（−2.3）、口小（−1.3）、外眥寬（+1.3）、鼻根低（−1.2）、下巴前突、眉骨突（+1.0）。
- 跟文獻東亞男比：鼻尖突出 −3.2、下巴高 −2.2、眼裂高 −2.0、耳垂高 +2.9（這幾條常模多為估計值、眼裂用的是粗標眼瞼點，σ 大）。
