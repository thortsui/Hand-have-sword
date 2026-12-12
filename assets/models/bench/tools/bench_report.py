# 由 results/<tag>/entries/*.json 產生 BASELINE.md（tag=baseline）或 results/<tag>/REPORT.md：盤點表＋分數表＋最好／最差＋沒有概念圖的清單。
# 由 bench_score.py report [--tag 名稱] 呼叫（純 python，不用 Blender）。
import os, json, glob, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUS = {"own": "專屬概念圖", "lineup": "怪物總表裁切", "sheet": "多人合照裁切", "borrowed": "**沒有專屬概念圖（借用）**"}


def main(tag="baseline"):
    import importlib.util
    sp = importlib.util.spec_from_file_location("bs", os.path.join(HERE, "bench_score.py")); bs = importlib.util.module_from_spec(sp); sp.loader.exec_module(bs)
    refs = bs.load_refs(); recs = bs.load_tag(tag); views = bs.load_views()
    rep = {}
    R2 = bs.load_tag("repeat")   # 同一份模型再跑一次（--tag repeat）→ 重複性
    if tag == "baseline" and R2:
        rep = dict(note="同樣的模型、同樣的指令在 DGX 再跑一次（`run <id> --tag repeat`）的總分：",
                   pairs={k: (recs[k]["scores"]["total"], v["scores"]["total"]) for k, v in R2.items() if k in recs})
    L = ["# 模型評分基準：目前分數（%s）" % ("基準 baseline" if tag == "baseline" else tag), "",
         "產生時間 %s，評分程式版本 `%s`。怎麼跑、分數怎麼解讀見 [README.md](README.md)。對照圖在 `%s`。" % (
             time.strftime("%Y-%m-%d %H:%M"), bs.BENCH_VERSION, "img/" if tag == "baseline" else "results/%s/img/" % tag), ""]
    # 最好／最差
    for kind, title in (("creature", "怪物／人物"), ("scene", "場景")):
        rs = sorted([(recs[e["id"]]["scores"]["total"], e) for e in refs if e["kind"] == kind and e["id"] in recs], key=lambda x: x[0])
        if not rs: continue
        L += ["## %s：最差 5 個／最好 5 個" % title, "", "| 排名 | 最差 | 分數 | 最好 | 分數 |", "|---|---|---|---|---|"]
        for i in range(min(5, len(rs))):
            w, b = rs[i], rs[-1 - i]
            L.append("| %d | %s %s | %.1f | %s %s | %.1f |" % (i + 1, w[1]["id"], w[1]["name"], w[0], b[1]["id"], b[1]["name"], b[0]))
        L.append("")
    L += ["## 分數表：怪物／人物（總分 0～100，越高越像概念圖）", ""] + bs.HDR_C + bs.table_rows(recs, refs, "creature")
    L += ["", "## 分數表：場景", ""] + bs.HDR_S + bs.table_rows(recs, refs, "scene") + [""]
    miss = [e for e in refs if e.get("concept_status") == "borrowed"]
    L += ["## 沒有專屬概念圖的模型", "", "沒有自己生圖；下面這些暫時借用最接近的概念圖評分，分數只供同一模型不同方法之間比較，不適合跟其他模型比：", ""]
    for e in miss: L.append("- `%s` %s：%s" % (e["id"], e["name"], e["concept_note"]))
    L += ["", "## 已知限制（看分數前先讀）", "",
          "- 遊戲版 13 隻怪物（V0.1.27 低多邊形）的建模腳本 `all_lowpoly.py`、`build_*.py`、`bmon.py` 只存在舊的 Temp 資料夾（`C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/`），沒進專案；清暫存或重開機可能會不見，要保留請搬進專案。",
          "- 遊戲版 `slime`、`boss` 的模型本身是灰色，顏色和半透明果凍由遊戲程式上，所以顏色分數偏低是正常的（slime 直方圖交集 0.02、boss 色塊 ΔE 34）。",
          "- 遊戲版怪物的概念圖是 `ref-monster-lineup.jpg` 總表裡的小圖（每隻約 150～500 px），細節少；劇情版是每隻一張 2048 px 的圖。兩組分數不要互相比。",
          "- 劇情人物 9 個不在原本「怪物＋場景」範圍，順便一起打分（概念圖是兩張多人合照裁切）。`assets/models/chars/` 的 MPFB 寫實人物沒有列入。",
          "- 商店街 5 個視角：沒有專屬概念圖，借用劇情場景圖，而且視角固定用建模時的預覽相機（不搜尋），分數只看同一視角不同方法的進步。`street-cottage` 是窗戶特寫，跟借用的全景圖差最多。",
          "- `ss-scene-forest` 搜尋到的視角前面被樹幹擋住一大半（模型只有約 8 千三角形、樹很少，跟畫的密林不像），遠中近景分數低主要反映模型本身。",
          "- 遊戲森林 `forest2`：天空球、火焰、餘燼這些著色器效果沒匯出，用固定天空色＋遊戲的線性霧（10～88 m）代替。",
          "- 怪物視角限制在 yaw −70°～+70°、仰角 −10°～30°；姿勢跟概念圖不同的模型（例如翅膀張開 vs 收起的 `crow`）剪影分數會偏低，這是模型和畫不一樣，不是對位錯。",
          ""]
    L += ["## 盤點：模型、建模腳本、概念圖、三角形數", "",
          "| id | 名稱 | 分類 | 模型檔 | 三角形 | 建模腳本 | 概念圖 | 概念圖狀態 | 參考視角 |", "|---|---|---|---|---|---|---|---|---|"]
    for e in refs:
        r = recs.get(e["id"]); v = views.get(e["id"], {})
        vs = ("yaw %.0f° 仰角 %.0f° %dmm" % (v["yaw"], v["elev"], v["lens"])) if "elev" in v else (
            "(%.1f, %.1f, %.1f) yaw %.0f° pitch %.0f° %.0fmm" % (*v["loc"], v["yaw"], v["pitch"], v["lens"]) if v else "—")
        con = "`%s`" % e["concept"] + (" 框 %s" % e["crop"] if e.get("crop") else "")
        if e.get("alt_concepts"): con += "；其他：" + "、".join("`%s`" % a for a in e["alt_concepts"])
        L.append("| %s | %s | %s | `%s` | %s | `%s` | %s | %s | %s |" % (e["id"], e["name"], e["group"], e["model"], r["tris"] if r else "—",
                                                                    e["script"], con, STATUS.get(e.get("concept_status"), ""), vs))
    if rep:
        L += ["", "## 重複性驗證", "", rep.get("note", ""), "", "| id | 第 1 次 | 第 2 次 | 差 |", "|---|---|---|---|"]
        for k, (a, b) in sorted(rep.get("pairs", {}).items()): L.append("| %s | %.2f | %.2f | %+.2f |" % (k, a, b, b - a))
    out = os.path.join(HERE, "BASELINE.md") if tag == "baseline" else os.path.join(HERE, "results", tag, "REPORT.md")
    open(out, "w", encoding="utf8").write("\n".join(L) + "\n"); print("寫出", out)
