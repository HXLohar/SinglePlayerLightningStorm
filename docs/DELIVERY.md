# Windows 原始碼版交付

驗收日期：2026-12-10（Asia/Taipei）。六個 sprint 已實作；本版以簡化畫面完成單機玩法和回顧，數值使用明確標記的近似模型。

## 啟動

需求：Windows、Python 3.13、Microsoft Edge WebView2 Runtime。首次安裝 Python 依賴需要網路；安裝後正常遊玩不連接外部服務。

在專案根目錄使用 PowerShell：

或直接雙擊專案根目錄的 `StartGame.bat`。首次需要 Python 3.13，會建立 `.venv` 並安裝缺少的依賴；正常遊玩不需要連網。也可從命令列執行 `StartGame.bat --save-dir D:/LightningStormSaves`；啟動檔自動切換至專案目錄。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m lightning_storm
```

不需要啟用 PowerShell venv 腳本，不需要 Node、Flask、API key 或真錢帳號。pywebview 使用隨機本機 loopback 埠提供打包在原始碼中的介面資產；這不是遠端服務。

如提示找不到 `webview`，請確認使用上述 `.venv\Scripts\python.exe` 並重新執行依賴安裝。若 EdgeChromium 無法初始化，安裝／修復 Microsoft WebView2 Runtime 後再啟動；不會退回舊版 IE 引擎。

預設存檔在工作目錄的 `saves/`，也可指定：

```powershell
.\.venv\Scripts\python.exe -m lightning_storm --save-dir D:/LightningStormSaves
```

## 遊玩

1. 點擊右上角地球儀，在彈窗選擇簡中／繁中／英文／西班牙文；語言偏好保存在存檔目錄的 `preferences.json`，重新啟動沿用。按「新遊戲」。建立全新的時間命名 SQLite 存檔，餘額 10,000 分。
2. 點擊「籌碼面額」打開彈窗，選一個面額後自動關閉。點擊號碼／Chaser 放一枚目前面額的籌碼，可混合面額累加；已投注的右上角有紅色 ×，可移除該格全部投注。預設面額 20、全包配置，共 610 分。「所有奇數／偶數」各加一枚目前面額；「全包」將二十號與兩種 Chaser 設為各一枚。
3. 按「開始回合」。後端驗證餘額及下注，再鎖定結果；可用餘額立即扣除本局總下注，演出完成後只加派彩，不重複扣款。跳過不扣款。每局下注鎖定後，先用 0.5 秒重排 Bonus 位置與號碼、Storm 格高亮漸退；停 0.2 秒，再用 0.5 秒放置 boost 並高亮，無額外費用，再以每圈 0.4 秒轉動 3–4 圈，停在與存檔一致的格位。動畫期間鎖定操作，右上角標籤顯示本次餘額。
4. Hot Spot 選一格；Storm 選一道閃電。選擇前隱藏最終答案，選定後由動畫逐步揭示最終值；整個 Bonus 過程完成後才結算並解鎖下一回合。
5. 查看本回合派彩、相對 20 分計算單位／總下注的支付倍率、淨損益、倍率範圍及均值。
6. 「跳過」同樣生成完整結果，不扣款、不派彩；最多連跳五局，任意二十局最多十次。

五種 Bonus 使用生成 PNG 圖示，盤面由本地 Canvas／HTML 繪製並覆蓋轉盤：Battery 十顆初始電池與紅綠路徑；Monster 三個已解碼捲軸；Fireball 149 格和 Double／落點路徑；Hot Spot 12×9 盤面與九格雙倍區；Storm 三道加乘分解。Leaf 使用使用者提供的 EvoLeaf.png，仍佔 19/39，無下注按鈕。

所有原指定面額都可選。相同面額全包成本為 30.5 個籌碼面額；有效注額合併號碼、Storm Chaser 與 X Chaser 的適用金額。每枚 Storm Chaser 成本為面額 ×2.7，X Chaser 為面額 ×7.8；畫面上的 Chaser 數值是中獎時增加的有效注額。派彩只有有效注額乘最終倍率，沒有額外本金退回。沒有金額派彩上限；保留 Bonus 倍率上限。

帳本以 20 分為最小計算單位保存混合籌碼，所以更換面額不會重新估價已下的注。舊存檔仍按該回合原有的 base bet 解讀。

Storm Chaser 支付 2.7 倍費用後，在當局 Storm 號碼臨時加一份有效注額；X Chaser 支付 7.8 倍費用後，在當局每個 boost 號碼各加一份。原注、兩種 Chaser 可在同一號碼重疊。完整明細的 `chaser_coverage`／`temporary_number_stakes` 保存實際代投範圍與合併金額；跳過不代投。

Hot Spot 依初始倍率由低至高、每種間隔 0.3 秒揭示，最後一組停留 1 秒再顯示九格 ×2 金框。數值最低為藍、最高為紅、其間線性插值；盤面上下及左右相通。Monster 三個虛擬捲軸條帶同時旋轉，每隔 0.3 秒停止一軸；Regular 為綠色，× 倍數為金色，例 `(12+4)×2=32`。Fireball 每次投球先以 2 秒展示十個路過格，只顯示結果倍率，不指出真正落入哪一格；Double 後重複流程。Battery 每顆 0.5 秒旋轉八格輪盤（兩綠、六紅），停止至下一次開始之間額外停 0.2 秒；每顆數值與序號橫向置中，黃色圓圈標示當前電池；不顯示底部文字日誌。

Lightning Storm 的盤面頂格橫跨兩欄，未加倍為 400；中間三排各兩格，底部左側是 ×2／×3／×5、右側是第八個 Regular。按第 1／2／3 道順序，每道先用 0.3 秒顯示啟用的單一 Global（或不啟用），再顯示五個各 0.3 秒的路過結果，第六個才是真正結果；道與道之間額外停 0.5 秒。路過結果只作演出，不改變派彩或 RNG。來源核對與剩餘近似見 [STORM_REVIEW.md](STORM_REVIEW.md)。

各 Bonus 依內容展開視窗，必要時整體縮放到目前視窗內；盤面和結算區均不需內部捲動。下方 25% 為結算區：已參與顯示「倍率：您得到 X,XXX PTS」，未參與顯示「倍率：您未參與」；未參與的 Hot Spot／Storm 改顯示最終倍率範圍。左上角紅字標示未參與，輪盤 boost 大於 1 時右上角有大型金色 X 倍率。關閉按鈕在底部置中，也可按空格鍵；演出與等待選擇時不能提前關閉。

兩種 Chaser 同行等大，不顯示提示文字，金額放在各按鈕底部；籌碼按鈕移除下箭頭。右側結果區移除原始明細與玩法段落，結果下方放兩個正方形開始／跳過按鈕。一般遊玩時 Space／Enter 開始回合；Space 優先關閉已完成 Bonus，再按一次才開始。輸入框、選單、彈窗、演出中、按住重複、修飾鍵組合及輸入法組字確認均不會誤觸開局。所有盈虧數值不再帶 PTS，原始資料仍於統計與回顧保留。

中央隱藏左上標題與右上回合編號，頂部最近 12 回合由新到舊、左到右排列。卡片沒有 PTS 或回合編號，跳過以黃色顯示、框外下方標示「已跳過」。先顯示盈虧，再顯示實際派彩相對該回合 base bet 的倍率（桌面下注目前以 20 分保存）；Hot Spot／Storm 額外顯示全部選項的最終均值。跳過仍保存一格，盈虧與實際派彩均為零。

可用餘額先扣除鎖定下注，完整帳本在最終結算時原子保存；正常關閉仍將待結算回合完成一次，不額外扣款。強制終止時未提交回合的限制維持。

未觸發 Bonus 時只保留右側結果，中央轉盤下方不再顯示重複的 Leaf 結果卡、歡迎面板或圖例；Bonus 覆蓋演出與歷史明細仍保留完整畫面。中央轉盤上限為 560px，依可用視窗寬高縮放。

## 存檔回顧

本次還沒有完成任何回合時，統計入口停用；新遊戲會將回顧選擇切回當前存檔，完成首局後開放。

「統計與回顧」可切換本次與舊存檔，查看總下注、派彩、淨損益、實際支付率、最大回撤、回合／下注／跳過數，以及落點／開中格 boost 頻數。

餘額曲線包含每個完成回合，跳過回合保持餘額不變；游標顯示精確分數。逐局清單可篩選結果及已下注／跳過，按五十局翻頁。點選回合即可查看下注配置、盤面、選擇、計算過程及完整明細。

Y 軸下限固定 0，上限為 `max(12000, 圖中所有時間線的歷史最高餘額 ×1.05)`，向上保留至分。最佳／均值／最差由三個獨立複選框控制，預設只開啟均值；切換不修改帳本，Y 軸上限仍按所有時間線計算。金色實線為實際；綠色、藍色、紅色三條虛線分別以所有 Hot Spot／Storm 的最佳、均值、最差最終結果重算。每一局都沿用實際總下注、有效注額（含 Chaser）、輪盤 boost、其他 Bonus 派彩與跳過決定，不會修改真實餘額。

均值以有理數完整精度累算，只有顯示餘額時才四捨五入至兩位小數，避免逐局捨入誤差。假想時間線即使餘額不足仍沿用原下注；負值在 0 以下裁切，但游標顯示完整值。若舊回合缺完整最終選項，該回合沿用實際派彩並顯示資料缺漏提示。

舊檔以 SQLite `mode=ro` 讀取，沒有恢復遊玩或追加回合的入口。正常關閉視窗時，尚未完成的回合會自動結算並保存：已選定的選項保持不變；尚未選擇時使用回合開始時預選的隨機備用選項，並標記 `automatic_choice_on_close`。

## 驗收

| 項目 | 結果 |
| --- | --- |
| Python 核心、規則、模型、互動控制器、統計 | 74 項測試在 Python 3.13／3.14 通過 |
| 真實 Windows EdgeChromium 桌面整合 | 161 項檢查通過，結果見 [DESKTOP_CHECK.json](DESKTOP_CHECK.json) |
| 下注精度 | 超過 JavaScript 安全整數的份數仍精確計算，餘額不足不生成／不扣款；核心含超過 SQLite 64-bit 金額測試 |
| 回合防重複 | 並行呼叫與相同請求重試不重抽或重複派彩；轉盤、選擇及 Bonus 演出期間禁止重開與下注 |
| Bonus 顯示 | 五種結果、Hot Spot 108 格／九格 ×2、Storm 三道與 Chaser 合併均驗證 |
| 跳過限制 | 連五、任意二十內十次、最舊回合離開視窗的邊界均驗證 |
| 唯讀回顧 | 翻頁／篩選、曲線重算、損壞檔隔離與檔案 SHA-256 讀前讀後不變 |
| 語言與演出 | 四語操作／Bonus／統計切換、849 項翻譯表、占位符及快捷鍵安全檢查、紅綠輪盤、虛擬條帶、結算區與空格鍵 |
| 本地資產及視窗 | 沒有遠端資源；1050×740 最小視窗無水平溢出，各 Bonus 完整顯示且無內部捲動 |
| 籌碼與轉盤 | 彈窗選用即關閉、混合面額、奇／偶快捷、整筆移除、逐局重排 Bonus 與號碼、0.5 秒／0.2 秒／0.5 秒分階段配置、不額外扣費、0.4 秒／圈與結果格位一致 |
| 假想曲線 | 三條有色虛線、Y 軸從零起、12,000 最低上限、峰值 ×1.05、跨局均值精度、Chaser／跳過與負餘額均驗證 |
| 模型研究重現 | 每類 10,000 局無 boost、1,000,000 個完整輪盤回合；解析 RTP 校準與獨立抽樣驗證分開 |

重現：

```powershell
.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v
py -3.14 -W error::ResourceWarning -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m tools.check_desktop
.\.venv\Scripts\python.exe -m tools.calibrate_model
```

桌面整合工具短暫開啟專用測試視窗，所有假資料存於臨時目錄，不會碰玩家存檔。JS 語法另外使用 `node --check lightning_storm/ui/app.js` 、`node --check lightning_storm/ui/presentations.js`、`node --check lightning_storm/ui/i18n.js` 與 `node tools/check_ui.js` 檢查；Node 僅為開發驗證工具，遊玩不依賴它。

## 已知限制

- 本機模型已調整 boost 分布，解析理論 RTP 為號碼 95.13%、Storm Chaser 95.12%、X Chaser 95.13%、全包 95.1291%；更新後 100 萬回合獨立模擬全包 94.86%（95% 近似區間 93.78%–95.94%）。這是本機模型在事前隨機選格／閃電口徑下的期望，並非還原官方數學模型；玩家選擇策略及短期波動仍影響實際 session 支付率。詳見 [MODEL_VALIDATION.md](MODEL_VALIDATION.md)。
- Hot Spot 使用參考模板；Fireball 的 Double 數量先驗和 2-D 物理混合比例未經多盤影片識別。Storm 頂格固定 400，其餘七格及命中子集仍為構造；單一 Global 支持集來自觀測、整輪 boost 配置仍有假設。Battery 使用整組歷史初始配置重抽，無法涵蓋未觀測盤面。
- Monster Special 依使用者規則乘算 Regular 總和，最多兩個；來源原始 Special 語意與已解碼派彩不同，因此重擬配置權重以保留訓練 EV，不能聲稱已識別官方捲軸。其他 Bonus 也是簡化畫面，Fireball 保留過程倍率，畫面不指出落點格號，沒有重製官方 3-D 動畫。
- 已完成回合以 SQLite 交易保存；強制終止程序、斷電或作業系統崩潰時，仍在轉盤、等待選擇或 Bonus 演出的未完成回合不會提交。此版不支援恢復未完成遊戲。唯讀回顧仍能查看先前已提交的回合。
- 桌面版已在本機 Windows + Python 3.13 + pywebview 6.2.1／EdgeChromium 驗證；Python 3.14 僅驗證核心測試。尚未測試 macOS／Linux、全新離線 Windows 安裝、EXE 打包。

## 資料與素材

研究資料來源、授權歸屬與 SHA-256 見 [RESEARCH.md](RESEARCH.md) 及 `data/raw/manifest.json`。原始快照、模型配置、參考盤面與物理先驗均隨專案保存。

介面使用本地 HTML／CSS／Canvas、系統字型及 PNG。五款 Bonus 圖示以內建 image_gen 生成，EvoLeaf.png 為使用者指定的原圖；最終提示詞與檔案來源見 [ASSET_PROMPTS.json](ASSET_PROMPTS.json)。原始研究影片未加入 Git。
