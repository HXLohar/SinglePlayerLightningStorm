# Windows 原始碼版交付

驗收日期：2026-12-10（Asia/Taipei）。六個 sprint 已實作；本版以簡化畫面完成單機玩法和回顧，數值使用明確標記的近似模型。

## 啟動

需求：Windows、Python 3.13、Microsoft Edge WebView2 Runtime。首次安裝 Python 依賴需要網路；安裝後正常遊玩不連接外部服務。

在專案根目錄使用 PowerShell：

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

1. 按「新遊戲」。建立全新的時間命名 SQLite 存檔，餘額 10,000 分。
2. 選 base bet，調整號碼／Chaser 份數。可用加減鍵或直接輸入非負整數。預設為 20、全包配置，各號與兩種 Chaser 各一份，共 610 分。
3. 按「開始回合」。後端驗證餘額及下注，再鎖定結果。所有算式只使用後端數值。
4. Hot Spot 選一格；Storm 選一道閃電。選擇前隱藏最終答案，選定後同時顯示全部最終值。
5. 查看本回合派彩、相對 base bet／總下注的支付倍率、淨損益、倍率範圍及均值。
6. 「跳過」同樣生成完整結果，不扣款、不派彩；最多連跳五局，任意二十局最多十次。

顯示以系統符號和本地繪圖為主：Battery 十顆初始電池與紅綠路徑；Monster 三個已解碼捲軸；Fireball 149 格和 Double／落點路徑；Hot Spot 12×9 盤面與九格雙倍區；Storm 三道加乘分解。差評以 👎 取代 Leaf，仍佔 19/39，無下注按鈕。

所有指定 base bet 都可選。全包成本為 30.5 個 base bet；有效注額合併號碼、Storm Chaser 與 X Chaser 的適用份數。派彩只有有效注額乘最終倍率，沒有額外本金退回。沒有金額派彩上限；保留 Bonus 倍率上限。

## 存檔回顧

「統計與回顧」可切換本次與舊存檔，查看總下注、派彩、淨損益、實際支付率、最大回撤、回合／下注／跳過數，以及落點／開中格 boost 頻數。

餘額曲線包含每個完成回合，跳過回合保持餘額不變；游標顯示精確分數。逐局清單可篩選結果及已下注／跳過，按五十局翻頁。點選回合即可查看下注配置、盤面、選擇、計算過程及完整明細。

舊檔以 SQLite `mode=ro` 讀取，沒有恢復遊玩或追加回合的入口。正常關閉視窗時，如果有尚未完成的選擇，會使用回合開始時預選的隨機備用選項完成結算，並標記 `automatic_choice_on_close`。

## 驗收

| 項目 | 結果 |
| --- | --- |
| Python 核心、規則、模型、互動控制器、統計 | 53 項測試在 Python 3.13／3.14 通過 |
| 真實 Windows EdgeChromium 桌面整合 | 30 項檢查通過，結果見 [DESKTOP_CHECK.json](DESKTOP_CHECK.json) |
| 下注精度 | 超過 JavaScript 安全整數的份數仍精確計算，餘額不足不生成／不扣款；核心含超過 SQLite 64-bit 金額測試 |
| 回合防重複 | 並行呼叫與相同請求重試不重抽或重複派彩；等待選擇禁止重開與下注 |
| Bonus 顯示 | 五種結果、Hot Spot 108 格／九格 ×2、Storm 三道與 Chaser 合併均驗證 |
| 跳過限制 | 連五、任意二十內十次、最舊回合離開視窗的邊界均驗證 |
| 唯讀回顧 | 翻頁／篩選、曲線重算、損壞檔隔離與檔案 SHA-256 讀前讀後不變 |
| 本地資產及視窗 | 沒有遠端資源；1050×740 最小視窗無水平溢出，內容可捲動 |
| 模型研究重現 | 每類 10,000 局無 boost、50,000 個完整輪盤回合；擬合與保留日期分開 |

重現：

```powershell
.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v
py -3.14 -W error::ResourceWarning -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m tools.check_desktop
.\.venv\Scripts\python.exe -m tools.calibrate_model
```

桌面整合工具短暫開啟專用測試視窗，所有假資料存於臨時目錄，不會碰玩家存檔。JS 語法另外使用 `node --check lightning_storm/ui/app.js` 檢查；Node 僅為開發驗證工具，遊玩不依賴它。

## 已知限制

- 近似生成模型無法視為官方數學模型。現有無 boost 的條件 EV 與保留樣本相容，但整輪回報率仍有偏差；50,000 局全包模擬約 88.94%，不宣稱已達官方 RTP。詳見 [MODEL_VALIDATION.md](MODEL_VALIDATION.md)。
- Hot Spot 使用參考模板；Fireball 的 Double 數量先驗和 2-D 物理混合比例未經多盤影片識別。Storm 的八格分解及 Global 聯合命中、整輪 boost 配置仍有假設。Battery 使用整組歷史初始配置重抽，無法涵蓋未觀測盤面。
- Monster Special 使用來源中已解碼的數值，沒有復原官方變形動畫。其他 Bonus 也是簡化畫面，Fireball 顯示計算過程及落點，沒有重製官方 3-D 動畫。
- 已完成回合以 SQLite 交易保存；強制終止程序、斷電或作業系統崩潰時，仍在等待玩家選擇的未完成回合不會提交。此版不支援恢復未完成遊戲。唯讀回顧仍能查看先前已提交的回合。
- 桌面版已在本機 Windows + Python 3.13 + pywebview 6.2.1／EdgeChromium 驗證；Python 3.14 僅驗證核心測試。尚未測試 macOS／Linux、全新離線 Windows 安裝、EXE 打包。

## 資料與素材

研究資料來源、授權歸屬與 SHA-256 見 [RESEARCH.md](RESEARCH.md) 及 `data/raw/manifest.json`。原始快照、模型配置、參考盤面與物理先驗均隨專案保存。

介面使用本地 HTML／CSS／Canvas、系統字型與符號，沒有生成的 bitmap 素材，也沒有拷貝官方品牌圖片或影片。使用者提供的圖片／影片只供數值與幾何研究參照，原始影片未加入 Git。
