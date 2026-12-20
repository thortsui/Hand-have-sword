# 遊戲配樂

- `bgm_calm.m4a`：平常曲（簫主旋律＋陶笛＋箏）。主題來自使用者 2026-12-18 哼的第一段，第二段是底下小聲的滑音層。
- `bgm_battle.m4a`：Boss／激烈戰鬥曲（低八度＋大鼓）。主題來自使用者哼的第三段。
- `bgm_title.m4a`：開場主選單曲（陶笛主奏＋箏分解和弦，♩＝92、16 小節 41.74 秒無縫循環）。主旋律是使用者 2026-12-20 錄的那段（聽寫的譜在 `docs/experiments/bgm_title/RESULT.md`）。開場／選單播，進模式淡出、退出模式回來再播。

作曲、編曲、算圖腳本與樂譜在 `docs/experiments/bgm_v1/v3_sampled/`（`make_sampled.py`，樂譜 `../v3/score_*.json`）；開場曲在 `docs/experiments/bgm_title/`（`make_title.py`，樂譜 `score_title.json`）。

## 音色與授權

樂器聲音全部來自 Versilian Studios（Sam Gossner）的公開取樣庫，授權都是 **CC0 1.0**（可自由使用、散布，不需署名），2026-12-18 從 GitHub 取得：

- VCSL：https://github.com/sgossner/VCSL
- VSCO 2 Community Edition：https://github.com/sgossner/VSCO-2-CE

| 聲部 | 實際用的取樣 | 備註 |
|---|---|---|
| 簫 | 西洋長笛（VSCO 2 CE） | 替代品：找不到授權清楚的洞簫取樣 |
| 陶笛 | 陶笛（VCSL） | 開場曲的主奏也是這個 |
| 箏 | 越南箏 Đàn Tranh（VCSL，一般撥弦＋輪指） | 替代品：不是中國古箏；開場曲的伴奏也是這個 |
| 戰鼓 | 管弦樂大鼓＋筒鼓（VCSL） | 替代品：不是中國大鼓 |

旋律、編曲與成品音檔屬於本專案。
