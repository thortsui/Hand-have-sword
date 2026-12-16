# -*- coding: utf-8 -*-
# 產生 experiments.html（實驗與訓練紀錄總表）。用法：python gen_exp.py <專案根目錄>
import html, os, sys

ROOT = sys.argv[1]
BLOB = 'https://github.com/thortsui/Hand-have-sword/blob/main/'
TREE = 'https://github.com/thortsui/Hand-have-sword/tree/main/'
RAW = 'https://raw.githubusercontent.com/thortsui/Hand-have-sword/main/'
E = html.escape


def L(label, path, kind='blob', frag=''):
    base = {'blob': BLOB, 'tree': TREE, 'raw': RAW}[kind]
    return '<a href="%s%s%s">%s</a>' % (base, path, frag, E(label))


def RL(line, label=None):
    # README 修改紀錄某一行（原始碼檢視）
    return L(label or ('README 第 %d 行' % line), 'README.md', 'blob', '?plain=1#L%d' % line)


def size(path):
    b = os.path.getsize(os.path.join(ROOT, path))
    if b >= 1024 * 1024:
        return '%.1f MB' % (b / 1024 / 1024)
    return '%.0f KB' % (b / 1024) if b >= 1024 else '%d B' % b


def F(label, path, raw=False):
    # 檔案：blob 連結＋大小；大檔另附 raw 下載
    s = '%s <span class="sz">%s</span>' % (L(label, path), size(path))
    if raw:
        s += ' ' + L('下載', path, 'raw').replace('<a ', '<a class="dl" ')
    return s


ST = {
    'y': ('採用', 'ok'),
    'n': ('沒採用', 'no'),
    'r': ('研究', 'rs'),
    't': ('只加測試', 'rs'),
    'p': ('部分採用', 'pt'),
    'w': ('待決定', 'rs'),
}


def S(code, note=''):
    t, c = ST[code]
    return '<span class="tag %s">%s</span>%s' % (c, t, ('<br>' + note) if note else '')


def table(head, rows, cls=''):
    out = ['<div class="tw"><table class="%s"><thead><tr>' % cls]
    out += ['<th>%s</th>' % E(h) for h in head]
    out.append('</tr></thead><tbody>')
    for r in rows:
        out.append('<tr>' + ''.join('<td>%s</td>' % c for c in r) + '</tr>')
    out.append('</tbody></table></div>')
    return ''.join(out)


def br(*links):
    return '<br>'.join(links)

# ---------------------------------------------------------------- 1 手部辨識與 AI 訓練
H1 = ['項目（日期／版本）', '測了／訓練了什麼', '資料量', '方法', '結果數字（照紀錄）', '用進遊戲？', '紀錄']
R1 = [
    ['<b>手部辨識模型六選一</b><br>2026-12-03／V0.1.13、V0.1.18',
     '比較 6 個現成的手部辨識模型，哪一個認手勢最準',
     '每個模型 512 題（8 種手形 × 8 個角度 × 8 種手勢）',
     '3D 測試手 → 各模型 → 遊戲手勢判斷（<code>tests/run-hand-variants.js</code>）',
     'gr（GestureRecognizer）<b>480/512（93.8%）</b>、hl 475、mp-lite 388、mp-full 386、tf-lite 327、tf-full 305（沒偵測到 87 次）',
     S('y', '繼續用 gr'),
     br(L('hand-variants-results.md', 'tests/hand-variants-results.md'), RL(1129))],
    ['<b>手指小模型</b><br>2026-12-04／V0.1.19',
     'MediaPipe 後面接一個小神經網路，判斷每根手指伸直／半彎／全彎',
     '7,544 筆（驗證 1,257 筆）',
     '71 個特徵 → 64 → 64 → 5 指 × 3 類',
     '驗證：每指三類 79～84%、「伸直 vs 不是伸直」86～94%。<br>遊戲 512 題：原本門檻 481、小模型取代 473、各一半 477',
     S('n', '沒有比原本好；預設關閉（網址 <code>?fm=1</code> 才開）'),
     br(L('hand-variants-results.md', 'tests/hand-variants-results.md'), L('資料集說明', 'datasets/hand/finger_model_v0119/README.md'), L('train.py', 'tests/train-finger/train.py'), L('gen-finger-data.js', 'tests/gen-finger-data.js'))],
    ['<b>方向小模型（dir-model）</b><br>2026-12-04／V0.1.20',
     '從手部關節估「掌心朝哪」「食指指哪」（含往鏡頭前後，補 MediaPipe 深度不準）',
     '上線版 4,548 筆（訓練 3,790、驗證 758）；全部收了 13,266 筆',
     '105 個特徵 → 128 → 128 → 6（兩個 3D 單位向量）；另加規則修正（記住左右手、手槍方向沿用）',
     '驗證：掌心誤差中位 9.17°、食指 7.5°。<br>遊戲實驗（8 種手形）：掌心整個反掉 47/224 → 2/224；比一畫面方向 58/96 → 81/96；手指往鏡頭前後倒 16/64 → 38/64；揮 0.3 公尺 11/24 → 24/24；紀錄寫「沒有一項變差」',
     S('y', 'V0.1.20 起使用（<code>?dm=0</code> 關閉）；13,266 筆版沒有上線'),
     br(L('direction-results.md', 'tests/direction-results.md'), L('資料集說明', 'datasets/hand/dir_model_v0120/README.md'), L('train.py', 'tests/train-dir/train.py'), F('dir-model.json', 'dir-model.json'), RL(1145))],
    ['<b>不完全姿勢測試</b><br>2026-12-04／V0.1.21、V0.1.22',
     '手指沒伸直、沒握緊時，手勢還認不認得到',
     '512 題 × 3 種程度（完整、不完全 25%、40%）',
     '3D 手的手指只伸直／握到 75%、60%',
     'V0.1.22：完整 470/512、不完全 25% 411/512、40% 149/512（多半判成沒有手勢）',
     S('t', '門檻沒調'),
     br(L('hand-variants-results.md', 'tests/hand-variants-results.md'), L('imp-report.js', 'tests/imp-report.js'), RL(1170))],
    ['<b>手部辨識流程效能</b><br>2026-12-07／V0.1.36',
     '每次辨識的程式成本、記憶體配置、每秒辨識次數',
     '紀錄沒寫',
     '辨識結果一回來就送下一張；減少配置',
     '1 隻手 623 → 120 µs（−81%）、2 隻手 1195 → 195 µs（−84%）；每次配置 475 → 43 KB；辨識 36 ms 時每秒 15 → 25.9 次',
     S('y'),
     RL(1288)],
    ['<b>骨骼修正模型（handfix）</b><br>2026-12-07／V0.1.36',
     '修正 MediaPipe 給的 21 個關節位置（懷疑骨骼標不準、手指太短）',
     '訓練約 16 萬筆（由公開真手資料集 FreiHAND 產生）；官方測試 6,300 張',
     '輸入 MediaPipe 21 關節 → 輸出修正量；訓練加模糊、雜亂背景',
     '真手測試：平均誤差 12.9 → 10.6 px、手掌 14.6 → 8.9 px、指尖 14.1 → 13.5 px；四指長度比例 1.077 → 0.996；雜亂背景 12.6 → 10.2 px。<br>量到 MediaPipe 手長比例 1.008，<b>並沒有把手指算短</b>。<br>但遊戲 512 題：一般 473 → 464、雜亂背景 470 → 465',
     S('n', '手勢門檻是照 MediaPipe 原本輸出調的，開了反而變差；預設不開不下載（<code>?hf=1</code>）'),
     br(RL(1294), L('train.py', 'tests/train-handfix/train.py'), L('gen.js', 'tests/train-handfix/gen.js'), F('handfix-model.json', 'handfix-model.json'))],
    ['<b>每指伸直／彎曲可靠度</b>（自訂手勢前置）<br>2026-12-14／V0.3.11',
     '遊戲能不能可靠分辨每一根手指的狀態（決定要不要開放玩家自訂手勢）',
     'A 完整 4,608 題（偵測到 4,321）＋B 半彎 1,024 題',
     '32 種五指組合 × 3 手形 × 左右手 × 8 角度 × 3 距離；事先訂門檻：每指 ≥ 97%、組合全對 ≥ 90%',
     '每指：拇 92.0／食 87.1／中 80.8／無名 78.5／小 91.5%；32 種組合全對 <b>53.9%</b>、真人可做 24 種 64.7%；半彎 25% 全對 58.6%、40% 23.8%',
     S('n', '沒達標 → 改做「從現有手勢重新指定」'),
     br(L('FINGER_STATE.md', 'docs/experiments/FINGER_STATE.md'), L('report-A.md', 'docs/experiments/finger_state/report-A.md'), L('report-B.md', 'docs/experiments/finger_state/report-B.md'), L('混淆矩陣 csv', 'docs/experiments/finger_state/confusion_full.csv'))],
    ['<b>換手勢（重新指定）實測</b><br>2026-12-14／V0.3.12',
     '把冰訣換成別的手勢後，能不能正確放招、原手勢會不會誤放',
     '每種換法 4 次',
     '<code>tests/gesture-remap-test.js</code>（換手勢途中手指各自延遲、手一直轉）',
     'OK、倒讚：4/4；只伸小指 2/4（會提醒）；YA、無名指＋小指被認成火訣 → 不給選；原手勢一律不再放冰。整批 512 題 473 → 480',
     S('y', '設定 → 手勢：9 個角色可換成 14 種現有手勢'),
     br(L('FINGER_STATE.md', 'docs/experiments/FINGER_STATE.md'), L('gesture-remap-test.js', 'tests/gesture-remap-test.js'))],
    ['<b>每指判斷新方法 第一輪</b><br>2026-12-15（V0.3.14 前置）',
     '指尖到手心距離、三關節加總、開局張開手掌校正、指尖朝向、手背門檻等（2D／3D 各試）',
     'finger_state2：4,896 題＋半彎 1,024 題',
     '分半驗證：右手找門檻 → 左手算，反過來再一次',
     '五指全對：現在做法 53.8%；開局校正 2D 57.8%；全部特徵邏輯迴歸 61.1%；手背朝鏡頭 44 → 66%。<br>拿掉手勢專門規則：512 題 477 → 432',
     S('r', '沒採用；規則不能拿掉'),
     br(L('FINGER_METHODS_V0314.md', 'docs/experiments/FINGER_METHODS_V0314.md'), L('完整報表', 'docs/experiments/finger_state2/methods1_report_full.md'), L('finger-methods-report.py', 'tests/finger-methods-report.py'))],
    ['<b>每指判斷新方法 第二輪</b><br>2026-12-15',
     '手掌座標正規化、決策樹、隨機森林、梯度提升、小 MLP、依角度切換等',
     '同上（A 偵測到手 4,549 題、B 1,024 題）',
     '4 種驗證：左右手分半、留一手形、留一角度（最嚴）、半彎（從沒進訓練）',
     '最好可放網頁：5l 小梯度提升 <b>70.9%（+17.1）</b>，留一手形 76.0、留一角度 69.7；模型 37.7 KB、推論 0.011 ms。大版 5g 72.3%（約 370 KB）。<br>失敗：彎曲平面角度 42.5／48.1%、相鄰手指差 25%、依角度切換、小 MLP、時間多數決 +0.1；樹模型半彎 40% 只有 14%（現在 24%）',
     S('r', '沒採用；現有手勢辨識器不換'),
     br(L('FINGER_METHODS2_V0314.md', 'docs/experiments/FINGER_METHODS2_V0314.md'), L('完整報表', 'docs/experiments/finger_state2/methods2_report_full.md'), L('小模型報表', 'docs/experiments/finger_state2/methods2_report_small_gbm.md'), L('finger-methods2.py', 'tests/finger-methods2.py'), L('速度測試 js', 'tests/finger-methods2-bench.js'))],
    ['<b>每指判斷 第三輪：補半彎重訓</b><br>2026-12-16',
     '第二輪的模型半彎會變差 → 補大量半彎資料重新訓練',
     '新 H 訓練池 8,000 題＋T 半彎測試 1,600 題（從沒進訓練）＋第二批',
     '梯度提升 m0～m8、邏輯迴歸；403 個輸入；5 種驗證',
     'm1（38 KB）：完整 70.4%、新半彎 T 59.1%（現在做法 41.1、第二輪 33.7）；舊半彎 40%：14.3 → 47.7。最好 m4（145 KB）72.3%／63.3%。<br>仍沒到每指 97%、組合 90%；時間平均 4 張只 +0～1.2',
     S('r', '沒放進遊戲；建議先用真人錄影驗'),
     br(L('FINGER_METHODS3_V0314.md', 'docs/experiments/FINGER_METHODS3_V0314.md'), L('報表', 'docs/experiments/finger_state3/methods3_report.md'), L('補充報表', 'docs/experiments/finger_state3/methods3_report_extra.md'), L('methods3.json', 'docs/experiments/finger_state3/methods3.json'), L('finger-methods3.py', 'tests/finger-methods3.py'))],
    ['<b>辨識畫面隨畫質縮小</b><br>2026-12-15／V0.3.14',
     '送進 MediaPipe 的畫面縮成 0.85 倍、0.7 倍，手勢準度會不會掉',
     '每級 512 題',
     '事先訂門檻：比同輪基準少不超過 2 題才開',
     '×1：474/512（每次辨識 240.3 ms）；×0.85：479（240.0 ms）；×0.7：473（239.7 ms）',
     S('y', '低畫質 ×0.7、中畫質 ×0.85'),
     br(L('V0314_QUALITY_UI.md', 'docs/experiments/V0314_QUALITY_UI.md'), RL(1582))],
]

# ---------------------------------------------------------------- 2 訓練資料集
H2 = ['資料集（日期／版本）', '怎麼產生', '筆數', '檔案（點檔名看，大檔按「下載」）', '用途／用在哪']
DS = 'datasets/hand/'
R2 = [
    ['<b>' + L('finger_model_v0119', DS + 'finger_model_v0119', 'tree') + '</b><br>2026-12-04／V0.1.19',
     '60% 照遊戲 16 種手勢（其中 25% 再隨機改一根手指）、40% 五指完全隨機；每指伸直／半彎／全彎各有不重疊的關節角度範圍；隨機手形（手指長、手掌寬長、拇指、粗細、大小 6 個倍率）、隨機角度與位置；每個姿勢餵 4 張畫面',
     '7,544 筆',
     br(F('fd.jsonl.gz', DS + 'finger_model_v0119/fd.jsonl.gz', True), F('README.md', DS + 'finger_model_v0119/README.md')),
     '手指小模型訓練（71 個特徵＋5 指標籤）→ 沒上線'],
    ['<b>' + L('dir_model_v0120', DS + 'dir_model_v0120', 'tree') + '</b><br>2026-12-04／V0.1.20',
     '手勢 30% 張開、15% 比一、15% 手槍、10% 劍指，其餘隨機；隨機手形；角度 rx ±70°、ry ±80°（20% 手背朝鏡頭）、rz ±150°；標準答案＝3D 手骨頭的真實方向',
     '5,449＋8,718 筆',
     br(F('dd.jsonl.gz（第一批）', DS + 'dir_model_v0120/dd.jsonl.gz', True), F('dd2.jsonl.gz（第二批）', DS + 'dir_model_v0120/dd2.jsonl.gz', True), F('README.md', DS + 'dir_model_v0120/README.md')),
     '方向小模型訓練（105 個特徵＋掌心／食指 3D 方向）；上線的 dir-model.json 用第一批前 4,548 筆'],
    ['<b>' + L('finger_state_v0312', DS + 'finger_state_v0312', 'tree') + '</b><br>2026-12-14／V0.3.11',
     '32 種五指組合 × 3 種手形（標準、短胖手、小手）× 左右手 × 8 個角度 × 3 個距離（約 37／45／80 公分）；B 另加半彎 25%、40%；每題 6 張畫面',
     '4,608＋1,024 題',
     br(F('A-full.jsonl.gz', DS + 'finger_state_v0312/A-full.jsonl.gz', True), F('B-half.jsonl.gz', DS + 'finger_state_v0312/B-half.jsonl.gz', True), F('README.md', DS + 'finger_state_v0312/README.md'), F('gen/run.sh', DS + 'finger_state_v0312/gen/run.sh'),
        '未壓縮原檔：' + F('A-full.jsonl', 'docs/experiments/finger_state/A-full.jsonl', True), F('B-half.jsonl', 'docs/experiments/finger_state/B-half.jsonl', True)),
     '量遊戲每指伸直度準不準（自訂手勢前置實驗）；也可當每指分類器的測試集'],
    ['<b>' + L('finger_state2_v0314', DS + 'finger_state2_v0314', 'tree') + '</b><br>2026-12-15／V0.3.13',
     '題目跟上一份一樣，另加每個條件 2 題「開局校正」（張開、握拳）；多存 MediaPipe 21 關節原始座標、遊戲 21 關節',
     '4,896＋1,024 題',
     br(F('A-full.jsonl.gz', DS + 'finger_state2_v0314/A-full.jsonl.gz', True), F('B-half.jsonl.gz', DS + 'finger_state2_v0314/B-half.jsonl.gz', True), F('README.md', DS + 'finger_state2_v0314/README.md'), F('gen/finger-state-test2.js', DS + 'finger_state2_v0314/gen/finger-state-test2.js'), F('gen/run.sh', DS + 'finger_state2_v0314/gen/run.sh')),
     '每指判斷方法研究第一、二輪（離線算，不用重跑瀏覽器）'],
    ['<b>' + L('finger_state3_v0316', DS + 'finger_state3_v0316', 'tree') + '</b><br>2026-12-16／V0.3.13 判斷程式',
     '隨機抽題（固定種子）：<b>8 種手形</b>、左右手、8 個角度＋隨機抖動（手轉 45° 抽兩倍）、距離連續；每指連續彎曲量 0／0.2～0.4／0.6～0.8／1；每張畫面都存 21 點與內建手勢分數',
     'H 8,000 題＋T 1,600 題',
     br(F('H-train.jsonl.gz', DS + 'finger_state3_v0316/H-train.jsonl.gz', True), F('T-test.jsonl.gz', DS + 'finger_state3_v0316/T-test.jsonl.gz', True), F('README.md', DS + 'finger_state3_v0316/README.md'), F('gen/finger-state-test3.js', DS + 'finger_state3_v0316/gen/finger-state-test3.js'), F('gen/run.sh', DS + 'finger_state3_v0316/gen/run.sh'), F('gen/go.sh', DS + 'finger_state3_v0316/gen/go.sh')),
     '每指判斷第三輪：補半彎重訓（H 訓練、T 只拿來測）'],
    ['骨骼修正模型（handfix）訓練資料<br>2026-12-07／V0.1.36',
     '用公開真手照片資料集 FreiHAND 產生（照片上的 MediaPipe 關節 vs 資料集標註的真關節）',
     '約 16 萬筆（92 MB）',
     '<span class="muted">沒放進 repo：來源是真人照片、授權只限非商用研究</span>',
     '骨骼修正模型 → 沒採用'],
]

# ---------------------------------------------------------------- 3 建模與效能實驗
H3 = ['項目（日期／版本）', '做了什麼', '重點數字（照紀錄）', '用進遊戲？', '紀錄']
BM = 'assets/models/bench/'
R3 = [
    ['<b>建模方法 50 種總實驗</b><br>2026-12-10～12-14',
     '臉部 44 種（舊方法、切面法、地理／測量、其他領域）＋怪物／場景 6 種；臉部用標準答案頭量誤差（mm）',
     '有效 12、部分有效 17、無效 21。臉部最準：多方法融合 cube-fusion 固定點 0.76／2.19 mm（直接用中性模型 1.72／3.59）',
     S('r', '臉部方法都沒換進遊戲；主角仍用「打草稿建模法」'),
     br(L('MODELING_EXPERIMENTS.md', 'docs/experiments/MODELING_EXPERIMENTS.md'), L('TOOLS.md（好／不好的工具）', 'docs/experiments/TOOLS.md'))],
    ['<b>建模評分基準 bench-1</b><br>2026-12-12',
     '概念圖 vs 3D 算圖，固定視角、燈光，比剪影、比例、顏色、細節（場景另比構圖）',
     '54 個模型／視角',
     S('y', '之後所有建模方法都用這套打分'),
     br(L('bench README', BM + 'README.md'), L('BASELINE.md', BM + 'BASELINE.md'))],
    ['<b>sil-deform</b>（剪影變形）', '照概念圖剪影推形狀', '怪物 30 隻平均 +6.07（最多 ss-golem +12.8）；20 隻是各方法最好；退回 4 隻', S('y', '經 swap-v1 換進遊戲'),
     br(L('NOTES', BM + 'methods/sil-deform/NOTES.md'), L('SCORES', BM + 'results/sil-deform/SCORES.md'))],
    ['<b>part-axes</b>（部位比例軸）', '依部位調比例（頭、翼展、腿長…）', '怪物 30 隻平均 +3.78（bat +8.1、ss-bat +10.1）；沒有退回', S('y', '經 swap-v1 換進遊戲'),
     br(L('NOTES', BM + 'methods/part-axes/NOTES.md'), L('SCORES', BM + 'results/part-axes/SCORES.md'))],
    ['<b>color-krig</b>（顏色內插）', '只改頂點色', '26 隻平均 +1.61；退回 golem、ss-golem', S('p', '疊在形狀方法上'),
     br(L('NOTES', BM + 'methods/color-krig/NOTES.md'), L('SCORES', BM + 'results/color-krig/SCORES.md'))],
    ['<b>breakline-detail</b>（斷線細節）', '加稜線細節', '平均 +0.21（在 1 分雜訊內）；退回 12 隻', S('n', '無效'),
     br(L('NOTES', BM + 'methods/breakline-detail/NOTES.md'), L('SCORES', BM + 'results/breakline-detail-final/SCORES.md'))],
    ['<b>skyline-layout</b>（場景天際線配置）', '移動場景物件配置', '場景平均 +1.19；只有 ss-scene-forest +10.9、forest2 +3.7 明顯；合併網格的場景動不了', S('w', '紀錄寫 patch 沒套、待決定'),
     br(L('NOTES', BM + 'methods/skyline-layout/NOTES.md'), L('SCORES', BM + 'results/skyline-layout/SCORES.md'))],
    ['<b>tone-density</b>（場景色調）', '調場景顏色分佈', '場景平均 +2.83（plaza +8.0）；暗場景問題在燈光不在材質', S('w', '紀錄寫待決定'),
     br(L('NOTES', BM + 'methods/tone-density/NOTES.md'), L('SCORES', BM + 'results/tone-density/SCORES.md'))],
    ['<b>怪物換新模型 swap-v1</b><br>2026-12-13／V0.3.7',
     '每隻從原模型與各方法組合挑分數最高、通過檢查（翻面、部位被埋、對稱）的版本',
     '15 隻全換，bench 平均 55.2 → 60.7（+5.5）；效能 p50 16～17 ms 新舊一樣、新著色器 0',
     S('y'),
     br(L('swap-v1 NOTES', BM + 'methods/swap-v1/NOTES.md'), L('VERSIONS.md', 'docs/VERSIONS.md'))],
    ['<b>人形怪物用預設身體＋解剖關節範圍</b><br>2026-12-13／V0.3.9',
     '人形怪物改用主角身體，照真實關節範圍修姿勢',
     '關節範圍違規 24 → 0',
     S('y'),
     L('SUMMARY.md', BM + 'methods/body-preset/SUMMARY.md')],
    ['<b>SolidCraft 參數化建模試用</b><br>2026-12-14／V0.3.11',
     '用 CAD 工具做守衛肩甲，再進 Blender 做 UV、減面、綁骨',
     '一次重建約 3 秒；預設精度會切出 22 萬面、沒有 UV → 一定要再處理',
     S('y', '守衛新肩甲'),
     L('SOLIDCRAFT_TRIAL.md', 'docs/experiments/SOLIDCRAFT_TRIAL.md')],
    ['<b>衣服布料貼合</b><br>2026-12-14／V0.3.11',
     'Blender 布料模擬讓衣服貼身後烘成固定網格；權重從身體就近複製',
     '8 個人物 × 4 個版本，三角形數不變；主角：Root 骨頂點 167 → 0、動畫合計穿進身體 1432 → 612',
     S('y', '執行時不加布料物理'),
     L('CLOTH_FIT.md', 'docs/experiments/CLOTH_FIT.md')],
    ['<b>場景木頭尺寸＋木紋方向</b><br>2026-12-13',
     '檢查木頭物件尺寸是否合真實、木紋是否沿長邊',
     '木紋錯的面 3,441 → 0；頂點座標、貼圖不變',
     S('y'),
     L('WOOD_AUDIT.md', 'docs/experiments/WOOD_AUDIT.md')],
    ['<b>動漫風格 C 場景</b><br>2026-12-14／V0.3.12',
     '低／中畫質改成低多邊形＋頂點色、不用貼圖',
     '商店街低：三角形 169,640 → 132,877（−22%）、primitive 404 → 121、檔案 2.71 → 2.34 MB；中：178,830 → 136,986（−23%）',
     S('y'),
     L('ANIME_C.md', 'docs/experiments/ANIME_C.md')],
    ['<b>快速版特效</b><br>2026-12-14／V0.3.12',
     '低／中畫質用一套只有一支著色器的平塗特效，跟精美版同配色',
     '92 招平均：draw call 6.9 → 2.9、三角形 2,714 → 404、每格 7.3 → 1.2 ms、第一次施放 344 → 62 ms；著色器程式 220 支 → 1 支',
     S('y'),
     br(L('FX_QUICK.md', 'docs/experiments/FX_QUICK.md'), L('量測 JSON', 'docs/experiments/fxq_bench', 'tree'))],
    ['<b>低畫質卡片球</b><br>2026-12-15／V0.3.14',
     '元素球改成三片交叉＋換圖的偽 3D',
     '球類 draw call 3 → 1、三角形 92～356 → 48',
     S('y'),
     L('V0314_QUALITY_UI.md', 'docs/experiments/V0314_QUALITY_UI.md')],
    ['<b>全建模共面／懸空重檢</b><br>2026-12-14／V0.3.12',
     '所有模型找「兩面疊在同一位置」和「懸空」並修正',
     '怪物 88 檔：共面 672 → 0、懸空 409 → 0；人物共面 37,965 → 0；商店街 20,507～32,631 → 0；暗影騎士盔甲靜止穿透 34.0% → 0.0%',
     S('y'),
     L('MODEL_AUDIT_V0312.md', 'docs/experiments/MODEL_AUDIT_V0312.md')],
    ['<b>刪掉看不到的面</b><br>2026-12-15／V0.3.13',
     '從鏡頭到得了的 3,171 個位置算可見性，刪掉永遠看不到的三角形',
     '商店街四級三角形 −34.3～−41.1%、每格時間 −15～−20%、高畫質檔案 15.81 → 11.94 MB；程式場景：劇情室內 −24～25%、城門 −4～18%、森林 −0.6～1.5%',
     S('y'),
     L('CULL_HIDDEN_V0313.md', 'docs/experiments/CULL_HIDDEN_V0313.md')],
    ['<b>特效錨點</b><br>2026-12-15／V0.3.13',
     '跟著手的特效為什麼會偏移',
     '原因：特效層多做一次延遲跟隨，落後 0.3～0.6 手長；修後 912 項全過、最大 0.086 手長',
     S('y'),
     L('FX_ANCHOR_V0313.md', 'docs/experiments/FX_ANCHOR_V0313.md')],
    ['<b>畫質切換閃退</b><br>2026-12-15／V0.3.13.1',
     '手機切到高／極高就當掉的原因',
     '高畫質開場顯示卡貼圖 747.5 MB（低 21.6、中 126.4）；iPhone 分頁約 1～1.5 GB 就被系統關掉；不是記憶體洩漏',
     S('y', '緊急修正'),
     L('QUALITY_SWITCH_CRASH.md', 'docs/experiments/QUALITY_SWITCH_CRASH.md')],
    ['<b>KTX2 壓縮貼圖＋分批載入</b><br>2026-12-15／V0.3.14',
     '手機高／極高改用 GPU 壓縮貼圖、人物分批載入',
     '劇情貼圖 789.1 → 145.4 MB（目標 ≤ 250 MB 達成）；換到高畫質完成 15.8 s（縮圖版）→ 8.8 s',
     S('y'),
     L('QUALITY_SWITCH_CRASH.md', 'docs/experiments/QUALITY_SWITCH_CRASH.md')],
    ['<b>建模全面重檢＋記憶體預算</b><br>2026-12-16',
     '遊戲會載入的 108 個 glb：完整性、共面、懸空、各畫質記憶體',
     '完整性 0 問題、共面 0；最壞情況模型記憶體：手機低 25 MB、中 238 MB、高／極高（KTX2）201／242 MB、KTX2 不能用時 540／582 MB；估算 vs 實測誤差 ≤ 2%',
     S('r', '只量測，沒改 glb'),
     br(L('MODEL_AUDIT_V0316.md', 'docs/experiments/MODEL_AUDIT_V0316.md'), L('量測檔', 'docs/experiments/model_audit', 'tree'))],
    ['<b>防閃退記憶體修正</b><br>2026-12-16／V0.3.15',
     '放掉貼圖解碼副本、KTX2 不能用時再縮、中畫質人物貼圖 1024',
     '解碼副本：電腦高 781 MB → 0；手機 KTX2 不能用的模型 540 → 約 250 MB；電腦高 1.7 → 約 1.0 GB；中 238 → 70 MB；畫面逐像素差 0',
     S('y'),
     L('MODEL_AUDIT_V0316.md', 'docs/experiments/MODEL_AUDIT_V0316.md')],
    ['<b>人物蒙皮權重全面檢查</b><br>2026-12-16／V0.3.15',
     '6 個人物 × 7 個畫質（42 檔、224 個檔×動作）檢查動畫時每個點是否被正確骨頭牽動',
     '找到 11 類問題、修 7 類；守衛壞邊 8,445 → 3,926、未婚妻 8,107 → 5,980；主角頭髮 193 點掛在 neutral_bone（不跟頭動）已修',
     S('y'),
     br(L('SKIN_AUDIT_V0316.md', 'docs/experiments/SKIN_AUDIT_V0316.md'), L('TABLES.md', 'docs/experiments/skin_audit/TABLES.md'))],
    ['<b>效能大修</b><br>2026-12-07／V0.1.36',
     '每幀 CPU、載入時間、下載量',
     '森林 12 隻怪每幀 2.07 → 1.47 ms；連續放招 7.81 → 5.73 ms；按劇情到開始 32.4 → 19.6 s；下載量 13.7 → 11.3 MB；第一次畫出畫面 440 → 476 ms（慢了 36 ms）',
     S('y'),
     RL(1289)],
]

# ---------------------------------------------------------------- 4 遊戲測試
H4 = ['測試', '測什麼', '規模', '最近一次結果（照紀錄）', '版本／日期', '腳本與紀錄']
R4 = [
    ['<b>手形 × 角度手勢</b>', '3D 測試手做手勢 → 真的 MediaPipe → 遊戲判斷，認對幾題', '8 手形 × 8 角度 × 8 手勢＝512 題', '474/512（每次跑有 ±幾題的起伏）', 'V0.3.14／2026-12-15（DGX）',
     br(L('run-hand-variants.js', 'tests/run-hand-variants.js'), L('hand-rig.html（3D 測試手）', 'tests/hand-rig.html'), L('hand-variants-results.md', 'tests/hand-variants-results.md'), RL(1611))],
    ['<b>手勢（雜亂背景）</b>', '同上，背景換成雜亂畫面', '512 題', '465/512（同機基準 467）', 'V0.2.0／2026-12-08', RL(1372)],
    ['<b>方向判斷</b>', '手指方向、掌心朝向、揮動方向', '8 種手形', '見第 1 區「方向小模型」', 'V0.1.20／2026-12-04',
     br(L('direction-test.js', 'tests/direction-test.js'), L('direction-report.js', 'tests/direction-report.js'), L('direction-results.md', 'tests/direction-results.md'))],
    ['<b>完整回歸（DGX）</b>', '選單、招式、劇情、教學等（Chromium＋WebKit）', '28 項', '28 項全過', 'V0.3.16／2026-12-16', '<span class="muted">腳本在測試主機上，不在 repo</span><br>' + RL(1620)],
    ['<b>開場回歸</b>', '選畫質畫面、按鈕順序、鏡頭模式進出、沒鏡頭時的錯誤', '三種瀏覽器', '全過', 'V0.3.14／2026-12-15', '<span class="muted">腳本不在 repo</span><br>' + RL(1611)],
    ['<b>選畫質下載畫面</b>', '版面（直／橫／小手機／桌機）、按鈕、下載與失敗重試、訊息白話', '71 項', '通過 71、失敗 0', 'V0.3.16／2026-12-16',
     br(L('qpick-test.js', 'tests/qpick-test.js'), L('qpick-shots.js', 'tests/qpick-shots.js'), RL(1620))],
    ['<b>模型載入</b>', '各畫質載入的檔案跟 lods.json 一致、console 錯誤、HTTP 失敗', '低／中／高／極高＋混搭 2 種＝6 項', '6 項全過（錯誤 0、HTTP 失敗 0）', 'V0.3.16／2026-12-16',
     br(L('model-load-v0312.js', 'tests/model-load-v0312.js'), RL(1620))],
    ['<b>記憶體／防閃退</b>', '估算 vs 實測貼圖記憶體；放掉解碼副本、畫面遺失恢復', '10 個情境', '10 個情境都沒當機；畫面逐像素差 0', 'V0.3.15／2026-12-16',
     br(L('model-mem-v0316.js', 'tests/model-mem-v0316.js'), L('model-mem-fix-v0316.js', 'tests/model-mem-fix-v0316.js'), L('gpu-buf-audit-v0316.js', 'tests/gpu-buf-audit-v0316.js'), RL(1619))],
    ['<b>特效貼手</b>', '跟著手的特效在停住／移動／轉動時離手多遠', '19 種特效 × 4 種動作 × 3 種模式 × 4 個畫質＝912 項；鏡頭模式 4 × 112 項', '912 項全過（最大 0.086 手長）；鏡頭模式全過', 'V0.3.13、V0.3.14／2026-12-15',
     br(L('fx-anchor-test.js', 'tests/fx-anchor-test.js'), L('FX_ANCHOR_V0313.md', 'docs/experiments/FX_ANCHOR_V0313.md'))],
    ['<b>快速版特效命中</b>', '快速版與精美版的命中、傷害是否完全一樣', '98 招', '21,406 筆命中事件跟精美版完全一樣', 'V0.3.12／2026-12-14',
     br(L('fxq-game-test.js', 'tests/fxq-game-test.js'), L('fxq-pal-check.js', 'tests/fxq-pal-check.js'), L('game_test.json', 'docs/experiments/fxq_bench/game_test.json'))],
    ['<b>特效效能量測</b>', 'draw call、三角形、每格時間、第一次施放', '92 招', '見第 3 區「快速版特效」', 'V0.3.12',
     br(L('fxq-bench.js', 'tests/fxq-bench.js'), L('fxq-cases.js', 'tests/fxq-cases.js'))],
    ['<b>介面</b>', '練習場、設定等介面（手機、桌機）', '33 項 × 2', '手機 33／33、桌機 33／33', 'V0.3.12／2026-12-14',
     br(L('ui-v0312-test.js', 'tests/ui-v0312-test.js'), RL(1544))],
    ['<b>刪面截圖比對</b>', '刪掉看不到的面後畫面有沒有變', '每級 189 個鏡頭', '真的「被刪又看得到」的三角形只有 6 個、各 1～2 像素', 'V0.3.13／2026-12-15',
     br(L('cull-shot.js', 'tests/cull-shot.js'), L('cull-diff.py', 'tests/cull-diff.py'), L('CULL_HIDDEN_V0313.md', 'docs/experiments/CULL_HIDDEN_V0313.md'))],
    ['<b>魔法書翻頁</b>', '非張開手會不會誤翻', '13 種手型 × 6 個角度', '誤翻 69/72 → 0/72；張開手 5/6 會翻', 'V0.3.5／2026-12-11',
     br(L('book-box-test.js', 'tests/book-box-test.js'), RL(1465))],
    ['<b>連機</b>', '開房、加入、怪物同步、打怪扣血', '2 個瀏覽器分頁；直連、轉傳各一次', '都通過；怪物同步 9/9 隻、位置差 0.3～0.5 公尺', 'V0.1.24／2026-12-04',
     br(L('coop-test.js', 'tests/coop-test.js'), L('net-test-results.json', 'tests/net-test-results.json'), RL(1191))],
    ['<b>App 版（電腦）</b>', '斷網開啟、內建 MediaPipe、下載畫質後離線重開', '13 項', '13 項全過', 'V0.3.13／2026-12-15',
     br(L('desktop-test.cjs', 'app/test/desktop-test.cjs'), L('APP_BUILD.md', 'docs/experiments/APP_BUILD.md'))],
]

CSS = r'''
:root{--bg:#f1efea;--panel:#fbfaf7;--fg:#1d1c1a;--muted:#6b6862;--line:#dcd8d0;--acc:#7a4b1e;--accbg:#efe3d2;
--ok:#2f6b3a;--okbg:#e1efdf;--no:#9a3324;--nobg:#f6e0da;--rs:#5b5a55;--rsbg:#e7e4de;--pt:#7a5a10;--ptbg:#f3e8c8}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#141311;--panel:#1d1c19;--fg:#ece8e1;--muted:#a19c93;--line:#35322d;--acc:#e0b57f;--accbg:#3a2e20;
--ok:#9fd4a6;--okbg:#1f3322;--no:#f0a597;--nobg:#3d2019;--rs:#c9c4bb;--rsbg:#2c2a26;--pt:#e6c97a;--ptbg:#3a3118;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#141311;--panel:#1d1c19;--fg:#ece8e1;--muted:#a19c93;--line:#35322d;--acc:#e0b57f;--accbg:#3a2e20;
--ok:#9fd4a6;--okbg:#1f3322;--no:#f0a597;--nobg:#3d2019;--rs:#c9c4bb;--rsbg:#2c2a26;--pt:#e6c97a;--ptbg:#3a3118;color-scheme:dark}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--fg);font-family:"Noto Sans TC","PingFang TC","Microsoft JhengHei",system-ui,sans-serif;line-height:1.6}
.wrap{max-width:1280px;margin:0 auto;padding:24px 16px 48px}
h1{font-size:1.5rem;margin:0 0 4px}
h2{font-size:1.15rem;margin:36px 0 6px;padding-top:8px;border-top:1px solid var(--line)}
.sub{color:var(--muted);font-size:.9rem;margin:0 0 14px}
.intro{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 16px;font-size:.92rem}
.intro p{margin:.3em 0}
nav{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0 0}
nav a{border:1px solid var(--line);background:var(--panel);color:var(--fg);text-decoration:none;font-size:.85rem;padding:5px 12px;border-radius:999px}
nav a:hover{background:var(--accbg);color:var(--acc)}
.note{color:var(--muted);font-size:.85rem;margin:0 0 10px}
.tw{overflow-x:auto;-webkit-overflow-scrolling:touch;border:1px solid var(--line);border-radius:10px;background:var(--panel)}
table{border-collapse:collapse;width:100%;min-width:980px;font-size:.84rem;font-variant-numeric:tabular-nums}
table.ds{min-width:900px}
th,td{text-align:left;vertical-align:top;padding:8px 10px;border-bottom:1px solid var(--line)}
th{background:var(--accbg);color:var(--acc);font-weight:700;white-space:nowrap;position:sticky;top:0}
tr:last-child td{border-bottom:0}
td:first-child{min-width:150px}
a{color:var(--acc)}
a.dl{font-size:.78rem;border:1px solid var(--line);border-radius:6px;padding:0 6px;text-decoration:none}
.sz{color:var(--muted);font-size:.78rem}
.muted{color:var(--muted)}
code{font-size:.82em;background:var(--accbg);padding:0 4px;border-radius:4px}
.tag{display:inline-block;font-size:.78rem;font-weight:700;padding:1px 8px;border-radius:999px;white-space:nowrap}
.tag.ok{color:var(--ok);background:var(--okbg)}.tag.no{color:var(--no);background:var(--nobg)}
.tag.rs{color:var(--rs);background:var(--rsbg)}.tag.pt{color:var(--pt);background:var(--ptbg)}
footer{margin-top:36px;color:var(--muted);font-size:.82rem}
'''

parts = ['''<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>手出法隨 實驗紀錄總表</title>
<link rel="icon" href="icon-192.png">
<!-- 實驗與訓練紀錄總表：由實驗紀錄整理，數字照原文，每列附紀錄檔連結（GitHub）。 -->
<style>''' + CSS + '''</style>
</head>
<body>
<div class="wrap">
<h1>《手出法隨》實驗與訓練紀錄總表</h1>
<p class="sub">最後更新：2026-12-16　｜　<a href="./">開啟遊戲</a>　｜　<a href="models.html">建模總覽</a>　｜　<a href="https://github.com/thortsui/Hand-have-sword">GitHub 原始碼</a></p>
<div class="intro">
<p>這頁整理《手出法隨》（原名《符文劍》）開發過程做過的<b>手部辨識測試、AI 小模型訓練、訓練資料集、建模與效能實驗、遊戲自動測試</b>。每一列的數字都照原始實驗紀錄抄錄，最右欄可以點進 GitHub 看完整紀錄；紀錄裡沒寫的寫「紀錄沒寫」。</p>
<p>手部資料全部由 <b>3D 測試手</b>（程式擺出的虛擬手，最多 8 種手形，加上各種角度、距離）畫成畫面，再交給遊戲實際使用的 MediaPipe 辨識；標準答案來自 3D 手本身，<b>沒有真人照片、沒有個人資料</b>。</p>
<p>沒有效果、最後沒採用的實驗也一起列出（標<span class="tag no">沒採用</span>或<span class="tag rs">研究</span>），並寫原因。</p>
</div>
<nav><a href="#hand">1. 手部辨識與 AI 訓練</a><a href="#data">2. 訓練資料集</a><a href="#model">3. 建模與效能實驗</a><a href="#test">4. 遊戲測試</a></nav>
''']
parts.append('<h2 id="hand">1. 手部辨識與 AI 訓練（%d 項）</h2>' % len(R1))
parts.append('<p class="note">「512 題」＝8 種手形 × 8 個角度 × 8 種手勢的整批手勢測試；「五指全對」＝五根手指的伸直／彎曲都判對。表格可以左右滑動。</p>')
parts.append(table(H1, R1))
parts.append('<h2 id="data">2. 訓練資料集（%d 份）</h2>' % len(R2))
parts.append('<p class="note">全部在 ' + L('datasets/hand/', 'datasets/hand', 'tree') + '（總說明 ' + L('README.md', 'datasets/hand/README.md') + '）。資料檔是 gzip 壓縮的 JSON Lines（一行一筆），GitHub 不能直接預覽，按「下載」取得原檔。</p>')
parts.append(table(H2, R2, 'ds'))
parts.append('<h2 id="model">3. 建模與效能實驗（%d 項）</h2>' % len(R3))
parts.append('<p class="note">bench 分數＝概念圖 vs 算圖的評分（滿分 100）；「Δ」＝新分數 − 原本分數。</p>')
parts.append(table(H3, R3))
parts.append('<h2 id="test">4. 遊戲測試（%d 項）</h2>' % len(R4))
parts.append('<p class="note">大部分在測試主機的無頭瀏覽器裡自動跑；每次上版前重跑。這裡列每項「最近一次有紀錄」的結果。</p>')
parts.append(table(H4, R4))
parts.append('<footer>完整的版本紀錄見 ' + L('docs/VERSIONS.md', 'docs/VERSIONS.md') + ' 與 ' + L('README.md 修改紀錄', 'README.md') + '。</footer>\n</div>\n</body>\n</html>\n')

out = os.path.join(ROOT, 'experiments.html')
with open(out, 'w', encoding='utf-8', newline='\n') as f:
    f.write(''.join(parts))
print('rows', len(R1), len(R2), len(R3), len(R4))
