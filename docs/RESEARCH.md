# Lightning Storm 歷史回合研究

樣本：**5,600 個去重回合**，UTC 2026-12-05T00:46:47+00:00 至 2026-12-10T09:58:44+00:00。

這是已觀測結果的統計，並非官方內部機率表。尚未採用未識別參數作為遊戲預設模型。

## 資料品質與驗證切分

- 移除完全相同重複記錄：0；鏡像不含 round ID，使用單一桌台的整秒結算時間作去重代理。
- 回合間隔中位數 76 秒，最大 2653 秒；超過 300 秒的間隔 21 處。間隔可能是停台或漏錄，不能宣稱完整涵蓋。
- UTC 2026-12-09T00:00:00+00:00 前 4220 回合作訓練，之後 1380 回合保留驗證；同局三道不拆為獨立樣本。
- 上游原始資料 3066 個唯一 round ID，其中 3044 個以時間、結果和號碼對應到鏡像；不重複加入統計。

## 結果出現率

Wilson 95% 區間只表示此樣本的抽樣不確定性，不涵蓋漏錄、來源錯誤或版本偏差。

| 結果 | 回合 | 比例 | 95% 區間 | 訓練比例 | 保留驗證比例 |
| --- | ---: | ---: | --- | ---: | ---: |
| Leaf | 2752 | 49.14% | 47.83%–50.45% | 49.31% | 48.62% |
| BatteryCharger | 819 | 14.62% | 13.72%–15.57% | 14.91% | 13.77% |
| MonsterMash | 709 | 12.66% | 11.82%–13.56% | 12.91% | 11.88% |
| Fireball | 622 | 11.11% | 10.31%–11.96% | 10.55% | 12.83% |
| HotSpot | 561 | 10.02% | 9.26%–10.83% | 9.83% | 10.58% |
| StormBonus | 137 | 2.45% | 2.07%–2.88% | 2.49% | 2.32% |

## 公式交叉核對與候選模型

| 可核對的欄位算式 | 匹配 / 可核對樣本 |
| --- | ---: |
| Monster 已解碼 Regular 總和 × Global 乘積 × 輪盤 boost，上限 10,000 | 393 / 393 |
| Storm initial × extra（缺省 1）× 輪盤 boost，上限 20,000 | 228 / 228 道 |
| Fireball 最後 Regular 的 value 已是最終值，不能再乘 boost | 356 / 356 |
| Battery 唯一綠色 Regular 的 finalValue | 444 / 444 |

Monster 有 53 回合帶 Special 類型；其已解碼 Regular 值能重現最終結果，但 Special 自身如何改變原始捲軸值仍未識別。以上是資料表示的核對，不是各中間事件的完整反推。

候選模型採訓練日期的 Bonus 條件次數與每類 boost 聯合次數作權重；輪盤維持公開的 19/39 Leaf。參數保存在 `data/model_candidates.json`，**approved_for_generation=false**。沒有把驗證日期拿來擬合，也沒有默認各種 Bonus 與 boost 獨立。

## Hot Spot 與 Storm 的可識別範圍

- Hot Spot：561 回合有 Bonus 摘要，161 回合有 grid offset，561 回合有 double offset；沒有 108 格陣列。無法直接算全盤均值、重建母盤或確定 offset 對九格的映射。
- Storm：137 回合有三道起始與最終結果。可以估計三道的聯合結果，但沒有命中的 Regular 清單，不能由總和唯一還原組成。
- Storm 每局最高值的平均為 172.9197x；同局三道等機率選擇的平均為 96.1314x。以前者代替隨機選擇的結果會高估約 1.799 倍。此比較是 Bonus 內部的條件平均，**不是玩家 RTP**。

## 建模結論與待審閱選擇

1. 輪盤依公開的 19 Leaf + 20 編號格建模；禁止下注 Leaf 不改變輪盤機率。
2. 可觀測的 Bonus 類型、獲勝格 boost 與 Bonus 外顯結果，可提出經保留資料驗證的經驗分布。尚不能反推其餘未開出號碼的完整分配。
3. Hot Spot 母盤、Storm 命中聯合權重及未記錄中間事件仍不可識別。應先補來源／回放證據，或經使用者同意後採明確標記的近似。
4. 5,600 級樣本符合 5k 起點；50k 免費歷史回填尚未證實。CasinoScores 少量測試約只提供 72 小時；TrackerSino 需 key，未購買或登入。
5. 公開規則的加乘順序可以做獨立規則引擎與固定案例；**未經審閱，不啟用自動隨機 Bonus 生成模型**。
6. Bonus 派彩暫以有效下注 × 最終倍率解讀，不另加一次本金；公開 PDF 未明文說明本金另退，需有下注前後餘額的結算樣本確認。此項在核心中明確固定並以測試記錄，避免混淆派彩與淨利。

## 重現與來源

- 分析：`py -3.13 tools/research.py`（不連網，使用已凍結快照）。
- 更新快照：`powershell -File tools/fetch_data.ps1 -Refresh`；會改變研究輸入，需重新分析及審閱。
- [CasinoDrop](https://casinodrop.com/tracker/lightningstorm/)；鏡像資料按其聲明採 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，來源歸屬 CasinoDrop / 上游 CasinoScores。
- [CasinoScores](https://www.casino.org/casinoscores/lightning-storm/)、[Evolution 規則](https://games.evolution.com/live-casino/game-shows/lightning-storm/)。
- `data/raw/manifest.json` 保存下載時間、來源 URL 及 SHA-256；`data/research_metrics.json` 保存完整統計，包括最高值分位數，這些不是玩家 RTP。
