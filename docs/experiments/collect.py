# -*- coding: utf-8 -*-
"""
《符文劍》建模方法實驗：重新蒐集數字，更新 MODELING_EXPERIMENTS.md 裡的自動表格。

用法（在專案根目錄，本機 python 即可，只讀 json，不跑任何重任務）：
    python -X utf8 docs/experiments/collect.py            # 更新 MODELING_EXPERIMENTS.md 的兩個自動區段
    python -X utf8 docs/experiments/collect.py --print    # 只印出表格，不寫檔
    python -X utf8 docs/experiments/collect.py --check    # 列出缺 NOTES／缺數字的方法

會改到的只有 MODELING_EXPERIMENTS.md 裡這兩段（標記之間的內容整段重寫，標記外的手寫文字不動）：
    <!-- AUTO:FACE_TABLE START --> ... <!-- AUTO:FACE_TABLE END -->
    <!-- AUTO:BENCH_TABLE START --> ... <!-- AUTO:BENCH_TABLE END -->
找不到標記就停下來、不寫檔。

資料來源：
  臉部：assets/models/chars/face_more/<key>/ 底下各方法的 eval json（含從 DGX 複製回來的 dgx_out/）。
        每種方法的 json 檔與 json 內路徑登記在下面 FACE；讀不到時退回 NOTES 手抄的數字（表上標「手抄」）。
        face_more/ 底下有 NOTES.txt 或 dgx_out/、但還沒登記的新資料夾，會自動找 eval_test*.json 的 summary，
        找不到就列成「未登錄」，提醒把它加進 FACE。
  怪物／場景：assets/models/bench/results/baseline/entries/<id>.json（基準），
        assets/models/bench/methods/<key>/（方法資料夾、NOTES.md），assets/models/bench/results/<tag>/entries/<id>.json（方法分數）。
        <key>→<tag> 登記在下面 BENCH_METHODS（最終版 tag 不一定等於 key，例如 breakline-detail 的最終版是 breakline-detail-final）；
        沒登記的 methods/<key>/ 用 tag＝key。results/ 底下其他 tag（中間版、對照組）只在表下列平均。
        DGX 上的分數要先用 `bash assets/models/bench/dgx.sh pull` 拉回本機。

新增方法時：把一筆加進 FACE（或 bench 方法照規定放 methods/<key>/ 與 results/<key>/），再重跑本程式。
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FM = os.path.join(ROOT, "assets", "models", "chars", "face_more")
CH = os.path.join(ROOT, "assets", "models", "chars")
BENCH = os.path.join(ROOT, "assets", "models", "bench")
DOC = os.path.join(ROOT, "docs", "experiments", "MODELING_EXPERIMENTS.md")

F5 = ("fixed_med", "fixed_p90", "mid_rms", "surf_med", "surf_p90")

# ---------------------------------------------------------------------------
# 臉部方法登記表
#   key, name, rnd（舊／切面／R1／R2／基準）, verdict（有效／部分有效／無效／未完成／基準）
#   src: [(json 相對 face_more 的路徑, [json 內的鍵...], 只取哪些欄位(None=全部))...]，依序合併
#        鍵用 "~文字" 表示「第一個包含這段文字的鍵」
#   manual: 讀不到 json 時用的數字（照 NOTES 抄），順序同 F5，None＝沒有
#   setname: 數字是哪一組（驗收／調整／全部 12 顆…）
#   note: 可比性說明
# ---------------------------------------------------------------------------
FACE = [
    # ---- 比較基準 ----
    dict(key="(中性模型 m00)", name="直接用 ICT 中性臉（不量）", rnd="基準", verdict="基準",
         src=[("krig/eval_test_ba.json", ["summary"], "model")], manual=(1.72, 3.59, 4.10, 2.07, 6.36),
         setname="驗收", note="所有方法要贏的底線"),
    dict(key="(點深度工具 h03)", name="照片點深度工具（主角可用版）", rnd="舊", verdict="部分有效",
         src=[], manual=(1.02, 3.03, 1.96, None, None),
         setname="驗收", note="量法不同：固定點是具名點 ΔY（GT_LOG），不是表面距離；同量法的模型是 1.62/3.96、中線 4.06；點籠臉面 RMS 4.09；bundle-adjust 同情境重跑工具是 0.97/3.07/1.60"),
    # ---- 舊方法（沒有 face_more_gt 標準答案數字）----
    dict(key="sketch (MPFB2 打草稿)", name="打草稿建模法", rnd="舊", verdict="部分有效", src=[], manual=(None,) * 5,
         setname="—", note="沒做標準答案驗證；主角中線剖面 vs 側面照 RMS 1.73 mm（c2a）；遊戲主角目前用這個"),
    dict(key="contour (Gemini 等高線)", name="Gemini 等高線圖雕刻", rnd="舊", verdict="無效", src=[], manual=(None,) * 5,
         setname="—", note="沒做標準答案驗證；等高線換算後臉區 RMS 7.1 mm；鼻唇角變差"),
    dict(key="mono-depth (單眼深度)", name="單眼深度模型（DA2／Depth Pro／Marigold）", rnd="舊", verdict="無效", src=[], manual=(None,) * 5,
         setname="—", note="沒做標準答案驗證；最好的 Depth Pro 剖面 1.94 mm，比原模型 1.84 差"),
    dict(key="trellis (TRELLIS.2)", name="TRELLIS.2 照片轉 3D", rnd="舊", verdict="無效", src=[], manual=(None,) * 5,
         setname="—", note="沒做標準答案驗證；生成網格側面剖面 1.43～1.68 mm（原模型 1.73）"),
    dict(key="wrap (法線包覆)", name="TRELLIS 法線貼合 ±6 mm", rnd="舊", verdict="無效", src=[], manual=(None,) * 5,
         setname="—", note="沒做標準答案驗證；剖面 1.73→1.32 但翻面 15→159、凸度出界"),
    dict(key="nicp (特徵點 NICP)", name="TRELLIS 特徵點非剛性貼合", rnd="舊", verdict="無效", src=[], manual=(None,) * 5,
         setname="—", note="沒做標準答案驗證；定版剖面 1.69 mm（目標 1.3 沒達到）"),
    # ---- 切面法 ----
    dict(key="face_slice", name="切面法（水平切層 loft）", rnd="切面", verdict="部分有效",
         src=[("cube-fusion/src_summary.json", ["test/slice"], None)], manual=(1.76, 5.99, 1.36, 1.56, 4.60),
         setname="驗收", note="這裡是 cube-fusion 用同一套 face_more_gt 重跑的數字；切面法自己的量法（GT_LOG 式）是 1.76/5.99、中線 1.36、剖面 0.97"),
    # ---- 第 1 輪 ----
    dict(key="hull", name="多視角剪影雕刻", rnd="R1", verdict="無效", src=[], manual=(9.0, 17.5, 1.6, 10.6, 28.1),
         setname="驗收", note="凹處全填平；eval_all_ba.json 只有 12 顆合併（7.9/18.0/2.1/10.0/27.1）"),
    dict(key="ict3dmm", name="ICT 3DMM 身分係數擬合", rnd="R1", verdict="有效",
         src=[("ict3dmm/eval_test_ba_g20.json", ["summary"], None)], manual=(0.55, 2.5, 1.4, 1.2, 3.0),
         setname="驗收", note="偏樂觀（ICT 頭在 ICT 空間）；Lee 解出相機偏 ~5 mm；輸出是 ICT 拓樸"),
    dict(key="krig", name="趨勢面＋殘差克利金", rnd="R1", verdict="有效",
         src=[("krig/eval_test_ba.json", ["summary"], None)], manual=(1.3, 3.1, 2.1, 1.6, 4.0),
         setname="驗收", note="直接改主角 MPFB 網格"),
    dict(key="breakline-tin", name="骨架線＋斷裂線約束 TIN", rnd="R1", verdict="部分有效",
         src=[("breakline-tin/gt_test.json", ["summary", "RS-front"], None)], manual=(1.05, 3.25, 2.59, 1.68, 4.69),
         setname="驗收", note="有用的是描線，不是斷裂線約束"),
    dict(key="bundle-adjust", name="光束法平差＋自率定", rnd="R1", verdict="部分有效",
         src=[("bundle-adjust/gt_r2_test.json", ["summary", "base", "fullt"], None)], manual=(1.14, 3.50, 1.69, None, None),
         setname="驗收", note="只出點，沒有面；85 mm 透視算圖上 0.80/2.22 勝點深度工具 1.08/2.66"),
    dict(key="contour-topogrid", name="等高線轉 DEM（水文強化）", rnd="R1", verdict="無效（主角）",
         src=[("contour-topogrid/dgx_out/gt_test.json", ["summary", "g", "topo"], None)], manual=(1.35, 4.91, 1.50, 1.44, 3.11),
         setname="驗收", note="標準答案用的是合成的規則等高線；主角 Gemini 等高線不一致 → ±14 mm"),
    dict(key="featcurve-rubbersheet", name="特徵曲線＋橡皮布變換", rnd="R1", verdict="有效",
         src=[("cube-fusion/src_summary.json", ["test/featcurve"], None)], manual=(1.07, 3.58, 1.68, None, None),
         setname="驗收", note="保留 MPFB 拓樸／UV／骨架；驗收 json 只在 cube-fusion／lines-fairing 重跑裡"),
    dict(key="hachure-gradient", name="暈滃線→坡向場積分", rnd="R1", verdict="無效",
         src=[("hachure-gradient/gt_test_final.json", ["summary"], None)], manual=(0.92, 3.16, 3.35, 1.80, 6.09),
         setname="驗收", note="改善全來自高程點；只用照片線場變差（1.85/4.19）"),
    dict(key="hillshade", name="暈渲比值反推起伏", rnd="R1", verdict="部分有效（只補細節）",
         src=[("hillshade/gt_val_m00.json", ["summary"], None)], manual=(1.44, 3.41, 3.85, 1.78, 6.28),
         setname="驗收", note="從中性 m00 出發；細節 RMS −7%（大形狀修好時 −16%）"),
    dict(key="interp-bench", name="內插法大比較（最佳：殘差＋克利金）", rnd="R1", verdict="部分有效（結論型）",
         src=[("interp-bench/dgx_out/final.json", ["summ", "~v01", "pts+prof|res|ok"], None)], manual=(0.91, 3.35, 3.80, 1.75, 4.28),
         setname="驗收", note="前五名差 <0.15 mm → 瓶頸是測站少"),
    dict(key="leveling", name="差分深度水準網平差", rnd="R1", verdict="部分有效（抓畫錯）",
         src=[("leveling/gt_final_test.json", ["summary"], ("fixed_med", "fixed_p90", "mid_rms")),
              ("leveling/gt_final_test.json", ["mesh"], ("surf_med", "surf_p90"))], manual=(1.11, 3.71, 1.84, 1.61, 4.45),
         setname="驗收", note="點跟點深度工具同級；閉合差抓 10 mm 畫錯 83%"),
    dict(key="mirror-parallax", name="鏡像立體像對視差", rnd="R1", verdict="無效（灰黏土）",
         src=[("mirror-parallax/gt_ba_tex0_test.json", ["summary"], None)], manual=(1.38, 3.50, 5.14, 2.20, 7.19),
         setname="驗收", note="灰黏土正式；有紋理合成 0.91/2.96、中線 3.74；主角破面"),
    dict(key="profile-network", name="縱橫斷面網＋Coons 補面", rnd="R1", verdict="部分有效",
         src=[("profile-network/sweep_finalba_test.json", ["|res", "summary"], None)], manual=(1.05, 3.10, 1.69, 1.75, 4.81),
         setname="驗收", note="±25° 側線無貢獻（相機誤差放大 2.4 倍）"),
    dict(key="shadow-height", name="陰影測高", rnd="R1", verdict="無效", src=[], manual=(1.72, 3.59, 3.65, None, None),
         setname="驗收（物理太陽光算圖）", note="輸入不同：另外用 Cycles 太陽光重算 GT；固定點＝模板；Workbench 算圖完全失敗；AI 柔光量不到"),
    dict(key="vll", name="垂直線軌跡法（物方匹配）", rnd="R1", verdict="無效",
         src=[("vll/gt_final_test.json", ["summary"], None)], manual=(1.43, 4.23, 2.33, 1.81, 4.92),
         setname="驗收", note="改善靠剪影；邊緣匹配只 10～16% 格有信心"),
    dict(key="human-variation", name="人與人差異軸調整", rnd="R1", verdict="有效",
         src=[("human-variation/dgx_out/eval_test.json", ["summary"], None)], manual=(1.22, 3.77, 1.66, 1.13, 3.20),
         setname="驗收", note="偏樂觀（GT 同 ICT 空間）；整臉形狀最好之一"),
    # ---- 第 2 輪 ----
    dict(key="rim-poisson", name="輪廓生成線切平面＋差分 Poisson", rnd="R2", verdict="有效",
         src=[("rim-poisson/eval_test.json", ["summary"], None)], manual=(1.12, 3.28, 1.71, 1.72, 4.87),
         setname="驗收", note="保留模板拓樸；中線勝 krig"),
    dict(key="frontier-points", name="前沿點（加進 krig）", rnd="R2", verdict="無效（幾何退化）",
         src=[("frontier-points/eval_test.json", ["summary"], None)], manual=(1.27, 3.14, 2.08, 1.58, 4.00),
         setname="驗收", note="水平環繞相機 → 0 個前沿點，結果＝krig；需要俯拍／仰拍"),
    dict(key="inner-contours", name="內部遮擋輪廓（加進 rim-poisson）", rnd="R2", verdict="無效",
         src=[("inner-contours/eval_test.json", ["summary"], None)], manual=(1.33, 3.24, 1.73, 1.70, 4.80),
         setname="驗收", note="偵測位移跟真值幾乎不相關"),
    dict(key="conic-lofting", name="Liming 圓錐曲線放樣", rnd="R2", verdict="部分有效",
         src=[("conic-lofting/eval_test_ba.json", ["summary"], None)], manual=(1.78, 3.84, 1.92, 1.70, 4.16),
         setname="驗收", note="中線、臉面同 krig 級；固定點 P90 沒贏模型"),
    dict(key="support-function", name="支撐函數截面", rnd="R2", verdict="部分有效",
         src=[("support-function/eval_test_ba.json", ["summary"], None)], manual=(1.46, 3.87, 2.60, 1.60, 3.85),
         setname="驗收", note="剖面加 σx18 版；純支撐函數 1.67/4.78/1.98/1.77/4.45"),
    dict(key="lines-fairing", name="型線光順（套在 krig）", rnd="R2", verdict="無效（只當檢查工具）",
         src=[("lines-fairing/sweep_final_test.json", ["krig|mu=3,wl_dz=1", "summary"], None)], manual=(1.26, 3.16, 2.08, 1.58, 4.02),
         setname="驗收", note="光順前後差都在 ±0.06 mm"),
    dict(key="nonparallel-contours", name="非平行截面 HRBF 隱函數", rnd="R2", verdict="部分有效",
         src=[("nonparallel-contours/sweep_final_test.json", ["rings=0,lam_c=3e-2", "summary"], None)], manual=(1.05, 3.54, 1.62, 1.69, 4.97),
         setname="驗收", note="改善幾乎全來自中線＋具名點；加水平層反而變差"),
    dict(key="sliding-semilandmarks", name="滑動半標點＋3D TPS", rnd="R2", verdict="部分有效",
         src=[("sliding-semilandmarks/eval_test_ba.json", ["summary"], None)], manual=(1.20, 3.40, 1.84, 1.59, 4.46),
         setname="驗收", note="滑動有用；全域 TPS 外插讓 P90 變差"),
    dict(key="tissue-stiffness", name="軟組織厚度當克利金剛度", rnd="R2", verdict="無效",
         src=[("tissue-stiffness/eval_test_ba.json", ["summary_tissue"], None)], manual=(1.23, 3.22, 2.08, 1.64, 3.98),
         setname="驗收", note="跟均勻核 krig 差 <0.1 mm"),
    dict(key="dental-arch", name="牙弓 Braun β 修口周", rnd="R2", verdict="無效",
         src=[("dental-arch/eval_test_ba.json", ["summary", "arch"], None)], manual=(1.24, 3.18, 2.08, 1.56, 3.97),
         setname="驗收", note="調整組變差 → 判定雜訊"),
    dict(key="ens-assim", name="系集資料同化（EnKF＋Gaspari-Cohn 局地化）", rnd="R2", verdict="部分有效",
         src=[("ens-assim/eval_test_ba_main.json", ["summary"], None)], manual=(0.86, 2.61, 1.33, 1.43, 3.28),
         setname="驗收", note="c60、Ne150；偏樂觀（系集從 ICT 抽）；勝 krig、輸 ict3dmm／gp；局地化在 ICT 和 Lee 都扣分（不局地化 c0 0.62/2.21/1.52/1.34/3.37）"),
    dict(key="gp-posterior", name="高斯過程後驗（ICT PCA＋局部高斯核）", rnd="R2", verdict="有效",
         src=[("gp-posterior/eval_test_ba_main.json", ["summary"], None)], manual=(0.60, 2.55, 1.49, 1.21, 3.00),
         setname="驗收", note="σ1 ℓ40；ICT 上跟 ict3dmm 同級（偏樂觀）；Lee 真相機整臉 RMS 4.73（ict3dmm 7.67）；附每頂點 σ；ICT 拓樸"),
    dict(key="sh-geoid", name="球諧大地水準面式先驗（Kaula 律）", rnd="R2", verdict="無效",
         src=[("sh-geoid/eval_test_ba_main.json", ["summary"], None)], manual=(1.05, 4.43, 2.39, 1.94, 4.35),
         setname="驗收", note="L24；只贏中性模型；各向同性對角先驗沒有人臉相關、只能沿半徑移"),
    dict(key="asaro-planes", name="Asaro 頭像大面", rnd="R2", verdict="無效",
         src=[("asaro-planes/gt_test_m00.json", ["summary"], None)], manual=(1.53, 3.93, 4.17, 1.95, 6.48),
         setname="驗收", note="從中性模板；疊在 krig 上 1.35/3.49/2.12/1.55/3.83"),
    dict(key="terminator-line", name="明暗分界線 n·l=0", rnd="R2", verdict="無效（前提不成立，停止）", src=[], manual=(None,) * 5,
         setname="—", note="GT 算圖上球諧光照已解釋 99%，分界線只多 0.1% → 沒有重建"),
    dict(key="cube-fusion", name="多方法融合（GLS 版）", rnd="R2", verdict="有效（目前最好）",
         src=[("cube-fusion/vfuse_final_test.json", ["sel=gls,sig_s=8", "summary"], None)], manual=(0.76, 2.19, 1.36, 1.11, 2.85),
         setname="驗收", note="CUBE／dem 平均只跟 ict3dmm 打平；Lee 上全部輸模型"),
    dict(key="vce-joint", name="方差分量估計聯合平差", rnd="R2", verdict="部分有效（Lee 最穩）",
         src=[("vce-joint/gt_test_vce=1,sig_sil=15,sig_pri=1,pexp=2,ictb=2_test.json", ["summary"], None)], manual=(1.07, 2.65, 1.82, 1.76, 4.35),
         setname="驗收", note="ICT 上輸人工權重；Lee 正面 RMS 4.89（模型 7.37）"),
    dict(key="harmonic-transfer", name="調和映射拓樸轉移（ICT→MPFB）", rnd="R2", verdict="有效（工具）",
         src=[("harmonic-transfer/eval_test_ba.json", ["summary", "harmonic"], None)], manual=(0.69, 2.87, 1.45, 1.30, 3.35),
         setname="驗收", note="這是把 ict3dmm 結果轉成 MPFB 後的分數；轉換損失中線 +0.06"),
    dict(key="inner-datum", name="自由網平差＋內約束基準（相機）", rnd="R2", verdict="無效（基準不是瓶頸）",
         src=[("inner-datum/eval_test.json", ["summary", "innerrel", "krig"], None)], manual=(1.25, 3.14, 1.98, 1.55, 3.94),
         setname="驗收", note="這是 krig 改用新相機的分數；Lee −5 mm 偏差沒消失"),
]


def _get(obj, path):
    for k in path:
        if not isinstance(obj, dict):
            return None
        if k.startswith("~"):
            hit = [x for x in obj if k[1:] in x]
            if not hit:
                return None
            obj = obj[hit[0]]
        else:
            if k not in obj:
                return None
            obj = obj[k]
    return obj


def _load(rel):
    p = os.path.join(FM, rel)
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def face_values(m):
    vals = {}
    used = []
    for rel, path, which in m["src"]:
        d = _load(rel)
        if d is None:
            continue
        o = _get(d, path)
        if not isinstance(o, dict):
            continue
        if which == "model":
            o = {k: o.get("model_" + k) for k in F5}
            which = None
        for k in (which or F5):
            if o.get(k) is not None and k not in vals:
                vals[k] = float(o[k])
        used.append(rel)
    if vals:
        return [vals.get(k) for k in F5], "json：" + "、".join(sorted(set(used)))
    if any(v is not None for v in m["manual"]):
        return list(m["manual"]), "手抄（NOTES）"
    return [None] * 5, "—"


def discover_unregistered():
    known = {m["key"] for m in FACE}
    out = []
    for d in sorted(os.listdir(FM)):
        p = os.path.join(FM, d)
        if not os.path.isdir(p) or d in known or d == "sections_cache":
            continue
        if not (os.path.exists(os.path.join(p, "NOTES.txt")) or os.path.isdir(os.path.join(p, "dgx_out"))):
            continue
        vals, src = None, "未登錄"
        for f in sorted(glob.glob(os.path.join(p, "eval_test*.json")) + glob.glob(os.path.join(p, "dgx_out", "eval_test*.json"))):
            try:
                o = json.load(open(f, encoding="utf-8")).get("summary")
            except Exception:
                continue
            if isinstance(o, dict) and "fixed_med" in o:
                vals = [o.get(k) for k in F5]
                src = "自動：" + os.path.relpath(f, FM).replace("\\", "/")
                break
        out.append(dict(key=d, name="（未登錄，請補進 collect.py 的 FACE）", rnd="?", verdict="?", setname="?",
                        note="", _vals=vals or [None] * 5, _src=src))
    return out


def fmt(v, nd=2):
    return "—" if v is None else f"{v:.{nd}f}"


def pair(a, b):
    if a is None and b is None:
        return "—"
    return f"{fmt(a)}／{fmt(b)}"


def face_table():
    rows = []
    for m in FACE:
        v, src = face_values(m)
        rows.append((m, v, src))
    for m in discover_unregistered():
        rows.append((m, m["_vals"], m["_src"]))

    def score(v):  # 排序用：固定點 P90＋中線＋正面 P90（缺的不能排，放後面）
        if v[1] is None or v[2] is None or v[4] is None:
            return None
        return v[1] + v[2] + v[4]

    test_rows = [r for r in rows if r[0]["setname"].startswith("驗收") and score(r[1]) is not None]
    test_rows.sort(key=lambda r: score(r[1]))
    rest = [r for r in rows if r not in test_rows]
    lines = [
        "| 排名 | key | 方法 | 輪次 | 判定 | 數字組 | 固定點 中位／P90 | 中線 RMS | 正面深度 中位／P90 | 排序分* | 數字來源 | 備註（可比性） |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for i, (m, v, src) in enumerate(test_rows, 1):
        lines.append(f"| {i} | `{m['key']}` | {m['name']} | {m['rnd']} | {m['verdict']} | {m['setname']} | {pair(v[0], v[1])} | {fmt(v[2])} | "
                     f"{pair(v[3], v[4])} | {score(v):.2f} | {src} | {m['note']} |")
    for m, v, src in rest:
        lines.append(f"| — | `{m['key']}` | {m['name']} | {m['rnd']} | {m['verdict']} | {m['setname']} | {pair(v[0], v[1])} | {fmt(v[2])} | "
                     f"{pair(v[3], v[4])} | — | {src} | {m['note']} |")
    lines.append("")
    lines.append("\\* 排序分＝固定點 P90＋中線 RMS＋正面深度 P90（mm，越小越好），只給「驗收組、三項都有」的方法排名；"
                 "其他（調整組、只有點沒有面、沒做標準答案、量法不同）列在後面不排名。單位 mm；驗收組＝ICT v01～v04，FM_CAM=ba、不用 ICP。")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 怪物／場景
# ---------------------------------------------------------------------------
def load_entries(tag):
    out = {}
    for f in glob.glob(os.path.join(BENCH, "results", tag, "entries", "*.json")):
        try:
            d = json.load(open(f, encoding="utf-8"))
            out[d["id"]] = d
        except Exception:
            pass
    return out


# 怪物／場景方法登記表：key＝methods/<key>/ 資料夾名；tag＝最終分數在 results/<tag>/（照各方法 NOTES）；
# verdict＝判定（手寫，依 NOTES 結論＋「Δ<1 當作沒差、≥3 才算明顯」）。新方法請加一筆。
BENCH_METHODS = [
    dict(key="sil-deform", tag="sil-deform", verdict="有效", face="rim-poisson／featcurve 橡皮布"),
    dict(key="part-axes", tag="part-axes", verdict="有效", face="human-variation 差異軸"),
    dict(key="color-krig", tag="color-krig", verdict="部分有效（只改顏色，幅度小）", face="krig 測站內插"),
    dict(key="breakline-detail", tag="breakline-detail-final", verdict="無效（平均 +0.21，在 1 分雜訊內）", face="breakline-tin"),
    dict(key="skyline-layout", tag="skyline-layout", verdict="部分有效（只有 2 個場景明顯）", face="profile-network／hull 天際線"),
    dict(key="tone-density", tag="tone-density", verdict="有效（只改顏色分佈）", face="gp-posterior／ens-assim 同化＋先驗；inner-datum 前向校正"),
]


def bench_methods():
    """登記表＋methods/ 底下沒登記的資料夾（tag 預設＝資料夾名）。"""
    out = [dict(m) for m in BENCH_METHODS]
    mdir = os.path.join(BENCH, "methods")
    known = {m["key"] for m in out}
    if os.path.isdir(mdir):
        for k in sorted(os.listdir(mdir)):
            if os.path.isdir(os.path.join(mdir, k)) and k not in known:
                out.append(dict(key=k, tag=k, verdict="（未登錄，請補進 BENCH_METHODS）", face="?"))
    return out


def _diffs(ent, base):
    d = [(e["scores"]["total"] - base[i]["scores"]["total"], i) for i, e in ent.items() if i in base]
    d.sort()
    return d


def bench_table():
    base = load_entries("baseline")
    mdir = os.path.join(BENCH, "methods")
    ms = bench_methods()
    lines = ["**方法總覽**（分數 tag＝最終版；Δ＝新總分 − 基準總分）", "",
             "| key | 分數 tag | 判定 | 對應臉部方法 | NOTES.md | 新模型 GLB 數 | 有分數的模型 | 平均 Δ總分 | 進步最多 3 個 | 退步最多 3 個 | 狀態 |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    per = {}
    for m in ms:
        k, tag = m["key"], m["tag"]
        notes = os.path.exists(os.path.join(mdir, k, "NOTES.md"))
        glbs = len(glob.glob(os.path.join(mdir, k, "*.glb")))
        ent = load_entries(tag)
        per[k] = ent
        diffs = _diffs(ent, base)
        if diffs:
            avg = sum(d for d, _ in diffs) / len(diffs)
            best = "、".join(f"{i} {d:+.1f}" for d, i in diffs[::-1][:3])
            worst = "、".join(f"{i} {d:+.1f}" for d, i in diffs[:3])
            state = "完成" if notes else "有分數、缺 NOTES"
        else:
            avg, best, worst = None, "—", "—"
            state = "進行中（還沒有分數）" if not notes else f"有 NOTES、讀不到 results/{tag}/"
        lines.append(f"| `{k}` | `{tag}` | {m['verdict']} | {m['face']} | {'有' if notes else '沒有'} | {glbs} | {len(diffs)} | "
                     f"{fmt(avg, 2) if avg is not None else '—'} | {best} | {worst} | {state} |")
    if not ms:
        lines.append("| （還沒有方法） | | | | | | | | | | |")

    # 中間版／對照組 tag（不是最終版，只列平均給人查）
    used = {m["tag"] for m in ms} | {"baseline", "repeat"}
    rdir = os.path.join(BENCH, "results")
    aux = []
    if os.path.isdir(rdir):
        for t in sorted(os.listdir(rdir)):
            if t not in used and os.path.isdir(os.path.join(rdir, t, "entries")):
                d = _diffs(load_entries(t), base)
                if d:
                    aux.append(f"`{t}` {len(d)} 個 {sum(x for x, _ in d) / len(d):+.2f}")
    if aux:
        lines += ["", "其他 tag（中間版、失敗版、對照組；不是最終版，說明見各方法 NOTES）：" + "；".join(aux) + "。"]

    keys = [m["key"] for m in ms]
    lines += ["", "**每個模型：基準總分 → 各方法新分（差）**（空白＝該方法沒做這個模型或退回時沒輸出；Δ≥3 才算明顯，<1 當作沒差；"
              "「最好」＝Δ 最大的方法，最大 Δ<1 時寫「都沒差」）", ""]
    hdr = "| id | 名稱 | 類別 | 基準 | " + " | ".join(f"`{k}`" for k in keys) + " | 最好 |"
    lines += [hdr, "|" + "---|" * (5 + len(keys))]
    for i in sorted(base, key=lambda x: (base[x].get("kind") != "creature", x)):
        b = base[i]
        cells, cand = [], []
        for k in keys:
            e = per[k].get(i)
            if e is None:
                cells.append("")
                continue
            d = e["scores"]["total"] - b["scores"]["total"]
            cells.append(f"{e['scores']['total']:.1f}（{d:+.1f}）")
            cand.append((d, k))
        if cand:
            d, k = max(cand)
            bestm = f"{k} {d:+.1f}" if d >= 1 else "都沒差"
        else:
            bestm = "—"
        lines.append(f"| {i} | {b.get('name', '')} | {'場景' if b.get('kind') not in ('creature', 'biped', 'char') else '怪物／人物'} | "
                     f"{b['scores']['total']:.1f} | " + " | ".join(cells) + f" | {bestm} |")
    lines.append("")
    lines.append(f"基準：`assets/models/bench/results/baseline/`（{len(base)} 個，評分版本 bench-1）。方法分數從 `results/<tag>/entries/` 讀（tag 見上表）；"
                 "DGX 上的要先 `bash assets/models/bench/dgx.sh pull`。網頁圖：`docs/experiments/scratch_backup/modelsite/img/<key>_<id>.jpg`、`<key>_proc.jpg`。")
    return "\n".join(lines)


def check():
    print("== 臉部：缺 NOTES 或只能手抄的方法")
    for m in FACE:
        k = m["key"]
        if k.startswith("(") or " " in k:
            continue
        nd = os.path.join(FM, k) if k != "face_slice" else os.path.join(CH, "face_slice")
        has_notes = os.path.exists(os.path.join(nd, "NOTES.txt"))
        _, src = face_values(m)
        if not has_notes or not src.startswith("json"):
            print(f"  {k}: NOTES {'有' if has_notes else '沒有'}；數字 {src}")
    for m in discover_unregistered():
        print(f"  {m['key']}: 未登錄（{m['_src']}）")
    print("== 怪物／場景")
    mdir = os.path.join(BENCH, "methods")
    for m in bench_methods():
        k = m["key"]
        n = len(load_entries(m["tag"]))
        print(f"  {k}: NOTES.md {'有' if os.path.exists(os.path.join(mdir, k, 'NOTES.md')) else '沒有'}；"
              f"分數 {n} 個（results/{m['tag']}/）" + ("" if n else "  ← 讀不到分數"))


def replace_block(text, name, body):
    a, b = f"<!-- AUTO:{name} START -->", f"<!-- AUTO:{name} END -->"
    i, j = text.find(a), text.find(b)
    if i < 0 or j < 0 or j < i:
        raise SystemExit(f"找不到標記 {a} / {b}，不寫檔")
    return text[: i + len(a)] + "\n" + body + "\n" + text[j:]


def main():
    if "--check" in sys.argv:
        check()
        return
    ft, bt = face_table(), bench_table()
    if "--print" in sys.argv:
        print(ft)
        print()
        print(bt)
        return
    with open(DOC, encoding="utf-8") as f:
        text = f.read()
    text = replace_block(text, "FACE_TABLE", ft)
    text = replace_block(text, "BENCH_TABLE", bt)
    with open(DOC, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("已更新", os.path.relpath(DOC, ROOT))


if __name__ == "__main__":
    main()
