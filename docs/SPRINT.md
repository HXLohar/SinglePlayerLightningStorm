# 前三階段疾跑狀態

## 階段 1 已完成

Commit：`19a13e6`。

- 凍結 5,600 個鏡像回合，以及 3,066 個唯一上游回合 ID，交叉比對但不重複加入統計。
- 提供 SHA-256、資料品質檢查、日期保留驗證、公式核對及未核准的候選參數。
- 報告：[RESEARCH.md](RESEARCH.md)。未找到可驗證的 50,000 回合免費一次回填路徑。

## 階段 2 已完成

Commit：`c41f945`。

- 精確整數下注與 Chaser 疊加、無金額封頂、request ID 防重複結算。
- 連跳最多 5、任意 20 回合最多 10 次跳過，並正確計算最舊回合移出視窗的情況。
- 每次遊玩建立新 SQLite 存檔，初始 10,000；舊檔唯讀，完成回合可重算餘額。
- 並行呼叫序列化；測試包含超過 SQLite 64 位元整數的派彩，金額仍精確保存。

## 階段 3 已完成規則及可驗證的近似生成模型

- 已有五種 Bonus 的完整確定性算式、事件流程、選擇和存檔整合。
- `py -3.13 -m lightning_storm --demo` 執行五種固定案例；`--sample 20 --seed 42` 執行近似生成模型並建立新存檔。
- Hot Spot 明確保存 108 格及九格雙倍區域；Storm 保存三道加乘分解；其他三種保存各步結果。
- 使用者提供圖片／影片並授權自擬演算法；已加入每輪變動的 Fireball、整組 Battery 初始配置、Storm 多 Global 乘算與直向 Hot Spot 九格翻倍。
- 使用者後續指定小樣本個人觀察與歷史衝突時以歷史為準，因此不限制 Battery Double 必在前五顆。
- 研究候選的 `approved_for_generation=false` 保留為未識別官方參數的記錄；近似模型另存在 `data/approximate_model.json`，不修改歷史事實。
- 報告：[MODEL_VALIDATION.md](MODEL_VALIDATION.md)。每類 10,000 局無 boost 模擬、50,000 整輪診斷；擬合與保留日期分開。Hot Spot 缺完整盤面，EV 只有模板估計。
- Monster Special 使用已解碼值；物理、盤面及 boost 假設全部明列，尚不能聲稱官方 RTP 或完整數學模型已還原。

## 本次研究補充

- 符號依使用者要求改用固定 19/6/5/4/4/1 數量抽樣，Storm 恆為 1/39；不使用實測比例重新擬合。
- 補上開中格 boost 倍率分布；每輪 boost 個數分布仍無法從現有資料識別，保留未知。
- 補上各 Bonus 無輪盤 boost 的條件派彩 EV、回合層級 bootstrap 區間及同路徑去 boost 的補充估計；Hot Spot 缺完整盤面，僅提供界限。
- TrackerSino 公開頁不列價格。已整理方案歷史範圍、試用說明及需要索取的原始欄位，未購買或聯絡供應商。

前三階段補充提交：`38d3701`。使用者後續授權完成第四至六階段，各完成後 commit。

## Sprint 4：可玩桌面介面已完成

- pywebview + Windows EdgeChromium；本地 HTML／CSS／Canvas，無 Flask／Node 執行服務或 CDN。
- 新遊戲、全包／清空、所有 base bet、自由號碼與 Chaser 多份下注、跳過與結果顯示。
- 序列化互動控制器，驗證後才生成；等待選擇期間禁止重新下注及重開；請求重試不再生成一次。
- Hot Spot／Storm 在選擇前隱藏最終答案，選擇後保留全盤／三道與加乘明細。
- 五種 Bonus 簡化畫面，Fireball 完整 149 格與落點、Battery 紅綠路徑、Monster 已解碼捲軸。Leaf 顯示「👎 差評」。
- 金額以 BigInt／十進位字串跨橋接傳輸，避免 JavaScript 精度造成派彩封頂。
- Windows 實際啟動、新遊戲、全包、回合與 610 分扣款已操作驗證；50 項 Python 測試通過，JS 語法檢查通過。
- 強制終止時未完成選擇尚不提交；正常關閉會以事前備用選項完成並保存。
