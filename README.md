# SinglePlayerLightningStorm

本地單機 Lightning Storm，首版以 Python 原始碼交付。現正執行階段 1–3；桌面介面與統計頁尚未開發。

使用 Python 3.13 或以上。研究與核心只使用標準庫。

## 歷史資料研究

```powershell
py -3.13 tools/research.py
py -3.13 -m unittest discover -s tests -v
```

研究報告見 [docs/RESEARCH.md](docs/RESEARCH.md)，原始快照、來源及校驗碼見 `data/raw/`。
首次下載可執行 `powershell -File tools/fetch_data.ps1`；更新既有快照需明確加 `-Refresh`。
資料為第三方觀測記錄，未能識別的官方參數需先審閱，不能直接視為官方數學模型。
