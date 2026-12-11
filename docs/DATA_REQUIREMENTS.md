# 建模資料需求與 TrackerSino 詢價

查核日期：2026-12-10。沒有購買 key 或聯絡供應商。

## 目前已知與未知

符號按使用者選定的固定數量：19 Leaf、6 Battery、5 Monster、4 Fireball、4 Hot Spot、1 Storm，編號格每輪隨機打散。Storm 機率固定 1/39。[CasinoScores 說明](https://www.casino.org/casinoscores/es/lightning-storm/predictions/)

現有 5,600 回合只保留開中號碼的 boost。這可估計倍率樣本分布與平均 boost 個數，無法識別每輪有 2、3、4、5 個 boost 的比例；後者需要全輪資料。詳細統計與無 boost EV 見 [RESEARCH.md](RESEARCH.md)。

## TrackerSino 價格與方案

[官方價格頁](https://trackersino.com/data/pricing)不公開金額，採個別報價；無法確認可靠的美元或台幣成本區間。

| 方案 | 公開歷史範圍 | 對本案的意義 |
| --- | --- | --- |
| Starter | 6 小時 | 不足一次回填 5k–50k 回合。 |
| Pro | 30 天 | 按現有樣本每天約千回合粗估為三萬級；實際筆數與缺漏須確認。 |
| Enterprise | Full history | 全歷史仍需確認起訖日與完整度；價格頁列年約。 |

價格頁列免費短效試用 key，通常 15–30 分鐘，最多幾小時。建議先索取原始樣本，按欄位判斷價值，再詢問「單一遊戲、一次性 50,000 回合匯出、私人離線研究」的報價，未必需要長期訂閱。

[Lightning Storm API 文件](https://trackersino.com/de/data/docs/guides/lightningstorm)說明 raw.wheel_result 保留上游結果，但展示的是 Leaf 範例，並未證明包含完整輪盤與完整 Bonus 盤面。若只是相同 CasinoScores 結果的轉存，更多筆數仍不能補出缺失欄位。

## 購買前索取的樣本欄位

- 每回合 round ID、結算時間、資料版本，以及 **20 個號碼各自的符號與輪盤 boost**，包含未開中的號碼。
- Hot Spot：108 格原始值／最終值、雙倍覆蓋的九格索引，以及 offset 的座標定義。
- Storm：八個 Regular、三個 Global、三道各自命中的 Regular 索引與單個 Global、加乘前後數值。
- Monster：三捲軸原始值與最終值、Regular／Global／Special 類型、Special 的定義與處理時序。
- Battery：十顆電池初始配置、每次紅／綠、Global 生效及最後自動結算。
- Fireball：149 格配置、各次落點、Double／重投過程。
- 保留、離線使用歷史資料及本地模型的權限；同時確認回填筆數、缺漏與原始 JSON 格式。

## 可自行發送的詢價文本

> I need Lightning Storm data for a private offline simulator, with no live-feed redistribution. Please quote a one-off export of 50,000 settled rounds, or your smallest suitable plan. Before purchase, please provide raw JSON examples with all 20 numbered wheel assignments and boosts, Hot Spot's 108 cells and nine doubled cells, and Storm's per-strike hit details. Do these fields exist in your stored history? What dates, missing-field rates, retention rights and trial access are available?

需要取得供應商回覆才能確認價格及這些欄位是否存在；目前未將付費資料視為已解決方案。
