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

## Python 核心（階段 2）

```python
from lightning_storm import Bets, Session, WheelResult, ResolvedRound, read_session

with Session('saves') as session:
    # 固定案例，不是已核准的隨機生成模型。
    result = ResolvedRound(WheelResult(5, 'StormBonus', 4), 100,
                           {'offers': [100, 50, 40], 'choice': 0})
    record = session.record_round('unique-request-id', Bets.full(), result)
    path = session.path

archive = read_session(path)  # 唯讀；沒有續玩既有存檔的 API。
```

每次 `Session` 都建立時間命名的新檔並從 10,000 分開始。結算以最終 Bonus 倍率乘命中有效注額，不能再乘一次輪盤 boost。
`record_round` 以 request ID 防重複結算；跳過使用 `skipped=True`，零下注不能繞過跳過限制。
金額在 Python 使用整數、SQLite 使用十進位文字保存，避免 64 位元溢位變成額外派彩上限。
已完成回合採 SQLite 交易保存；尚未完成的 Bonus 流程不在此 API 內提交。前端及互動回合控制留待後續整合。
