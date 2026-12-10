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

## 五種 Bonus 規則（階段 3 的可驗證部分）

```powershell
py -3.13 -m lightning_storm --demo
```

此命令執行五種明確標記的固定案例，顯示最終倍率、派彩／base bet、派彩／總下注與餘額，並產生一個可回顧的 SQLite 存檔。
它不是已校準的隨機遊戲；桌面畫面在階段 4。

`lightning_storm.bonuses` 接受明確提供的盤面及事件路徑：

- `hot_spot`：108 格、指定九格雙倍區域、輪盤 boost；記錄完整最終盤面與範圍／均值。
- `lightning_storm`：八個 Regular、三個 Global、三道不同 Regular 命中索引與可選單個 Global；記錄加乘分解。
- `monster_mash`：三個已解碼的 Regular／Global 捲軸；Regular 相加、Global 相乘。
- `battery_charger`：十顆電池與紅綠路徑，包含 Global 加倍、最後一顆自動結算。
- `fireball`：149 格及落點路徑，包含 Double 重投及全滿 10,000 後替換 Double。

所有索引從 0 開始；Hot Spot 為 9 列 × 12 欄。`BonusResult.resolved(wheel, choice)` 用於選擇後產生可結算結果；多選 Bonus 不傳 choice 時只觀察，不能作為有中獎下注的結算。
這些規則不自行猜測 Hot Spot 母盤、來源 offset 映射、Storm 命中機率或 Monster `Special` 編碼；未解碼的 `Special` 會明確拒絕。
**完整的第三階段隨機生成模型仍等待研究報告審閱，`data/model_candidates.json` 保持未核准狀態。**

符號已改為固定數量：Leaf 19、Battery 6、Monster 5、Fireball 4、Hot Spot 4、Storm 1。
`symbol_layout()` 只打散編號格的固定符號；`spin_wheel()` 驗證配置並從 39 個物理格等機率抽樣，Storm 固定 1/39。
Boost 的每輪個數與分配尚待全輪資料，現有統計只包含開中格的倍率。
無輪盤 boost 的各 Bonus EV、抽樣區間與限制見研究報告；[資料需求與 TrackerSino 詢價文本](docs/DATA_REQUIREMENTS.md)列出購買前需要確認的欄位。
