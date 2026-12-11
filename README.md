# SinglePlayerLightningStorm

本地單機 Lightning Storm，首版以 Python 原始碼交付。已有歷史研究、下注存檔核心、五種 Bonus 近似生成模型及 pywebview 可玩介面。

Windows 桌面版建議 Python 3.13；核心也在 Python 3.14 驗證。研究與核心只使用標準庫。

## 桌面遊戲

Windows 需要 Edge WebView2 Runtime。從專案根目錄執行：

也可直接雙擊 **`StartGame.bat`**。首次會建立 Python 3.13 虛擬環境並安裝缺少的桌面依賴；之後直接啟動，發生錯誤時保留視窗方便查看。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m lightning_storm
```

點擊右上角生成的地球儀圖示，可在彈窗選擇簡中、繁中、英文或西班牙文，涵蓋操作、Bonus、提示與統計。語言偏好保存在存檔目錄的 `preferences.json`，重新啟動後沿用；原始回合 JSON 保留機器欄位名稱。

啟動即自動建立新存檔，可直接下注；預設籌碼面額 10，所有號碼與 Chaser 均未下注；開始新遊戲也會清空全部投注。籌碼只有 10／50／250／1000 四款，由同一生成模板製作，並以綠／藍／紫／紅區分。點擊面額開啟籌碼彈窗，選定面額即關閉；點擊號碼或 Chaser 疊加目前面額，更換面額不改動已有投注。「全包」只在 1–20 各增加一枚目前面額，保留原注及手動 Chaser；不會自動下注 Chaser。另可用所有奇數／偶數、清空，以及各投注右上角紅色 × 移除整筆。籌碼按鈕不再顯示下箭頭；兩個 Chaser 同行等大，僅顯示名稱／圖示及底部注額。
每局下注鎖定後，先花 0.5 秒重排 Bonus 位置與號碼，Storm 格高亮並逐漸恢復；停 0.2 秒，再用 0.5 秒配置 boost 並高亮獲得倍率的格位。其後以每圈 0.4 秒轉動 3–4 圈，停在後端保存的格位；重排不扣分。右上角持續顯示本次餘額。
Bonus 盤面覆蓋轉盤，演出完成前不能進入下一回合。Hot Spot 選格後會先建立全遮罩盤面，初始 DOM 不插入任何最終值或雙倍框，再由低至高每 0.3 秒揭示，最後一組停留 1 秒再顯示金框九格 ×2；盤面上下／左右相通，數值由藍到紅線性變色。Lightning Storm 按 1→2→3 逐道演出：先確認單一 ×2／×3／×5（或不啟用），再路過五個各 0.3 秒的結果，第六個才是實際結果；道與道之間額外停 0.5 秒。盤面頂格未加倍為 400，其餘七格依使用者指定為 30、50、200、15、20、100、10，詳見 [Storm 核對報告](docs/STORM_REVIEW.md)。Monster 虛擬捲軸條帶三軸同轉，每 0.3 秒停一軸；Fireball 每次投球先花 2 秒展示十個路過畫面，不顯示過程文字，真正落點以橙色圓圈標示；Double 後停 0.5 秒再重投；Battery 每顆花 0.5 秒旋轉八格輪盤（兩綠、六紅；最後一顆自動得獎，不轉盤）決定結果，停止至下一次開始之間停 0.2 秒，電池兩行各五顆、不顯示編號，數值置中，黃色圓圈標示當前電池，不顯示底部文字日誌。Leaf 使用你提供的 EvoLeaf.png，機率不變，不能下注；未觸發 Bonus 時，只在右側顯示結果，轉盤下方不再重複顯示結果卡。轉盤上限放大為 560px，並依可用寬高縮放。
各 Bonus 採固定高度，隨視窗大小設定但不隨演出階段改變；五種盤面都不需內部捲動。底部 10% 為結算列，左側 70% 為置中文字、右側 30% 為關閉按鈕，顯示最終倍率與派彩；未參與時顯示「您未參與」，Hot Spot／Storm 改顯示最終範圍，左上角也以紅字提示。輪盤 boost 大於 1 時右上角顯示依 boost 分級配色的 X 倍率。完成後可按結算列右側的關閉按鈕或空格鍵返回轉盤。右側結果不再顯示原始明細和玩法／結算段落；原始資料仍可在統計回顧查看。右側結果面板固定 620px 高，兩個正方形開始／跳過按鈕位於面板外的下方。一般遊玩時按未搭配修飾鍵的 Space／Enter 可開始回合；Space 在完成的 Bonus 上會先關閉視窗，再按一次開始下一局。輸入框、選單、語言／籌碼彈窗及演出期間不觸發開局，長按不重複下單。
中央僅保留最近 10 回合與轉盤。卡片由新到舊、左到右排列，固定高度，背景依 Bonus 分色、BadBeat 為灰色；圖示右上顯示當局 boost。頂部盈虧不帶 PTS，下方倍率為「派彩 ÷ 命中格有效注額」，包含號碼原注和兩種 Chaser 的臨時下注，不再用固定 20 分作分母。Hot Spot／Storm 只顯示括號內斜體均值，不再顯示「均值」標籤行。跳過以黃色文字取代上方盈虧，倍率為灰色；BadBeat 的跳過標記放在圖片上方，使用綠色粗體。BadBeat 不顯示倍率或「未參與」；其他未覆蓋命中格的付費回合，在框下紅字標示「未參與」。觀察 Hot Spot／Storm 時隨機選取一個結果展示，保存後不重抽且不派彩。
開始回合成功鎖定下注後，可用餘額立即扣除本局下注；演出完畢只增加派彩，重試不重複扣款，跳過不扣款。帳本仍在最終結算時以單一交易保存完整回合，正常關閉會將待結算回合完成一次。
關閉視窗時，如正在等待選擇，後端以事前隨機選定的備用選項結算並保存。已完成回合採 SQLite 交易寫入；強制終止程序時尚未完成的選擇不會提交。
所有介面資產均保存在本地，包含五款生成的 Bonus PNG 與使用者提供的 EvoLeaf.png；[素材與最終提示詞](docs/ASSET_PROMPTS.json)記錄來源。沒有遠端字型、CDN 或即時資料連線。

可附加 `--seed 42` 重現模型抽樣，或用 `--save-dir D:/my-saves` 指定存檔目錄。

本次尚無完成回合時不能進入統計；新遊戲會將回顧的選擇重設為當前存檔。
「統計與回顧」提供本次及舊 session 的累計下注、派彩、淨損益、實際支付率、跳過數、最大回撤、落點及 boost 頻數。
餘額圖 Y 軸固定從 0 開始，上限只依目前可見曲線的最高餘額 ×1.05 和最低 12,000 計算，再向上取整到易讀刻度；間距採整千、整萬等 1／2／3／5 × 10 的冪次，標籤不顯示小數分。未勾選的最佳／均值／最差不參與上限計算。金色實線為實際餘額，最佳／均值／最差有三個獨立複選框，預設只開啟均值。綠／藍／紅虛線為所有 Hot Spot／Storm 分別採最佳／均值／最差結果的假想時間線；其他結果、下注、Chaser 及跳過均與實際一致。均值完整精度累算、餘額四捨五入至兩位；假想餘額不足仍沿用原下注，負值完整顯示並以白線標示零餘額，標籤避讓且實際餘額優先錨定交點。
明細按 20 局分頁，可篩選 Bonus／下注／跳過，點選回合查看下注配置、全盤、選擇、加乘過程與完整記錄。
所有舊存檔以 SQLite `mode=ro` 開啟，沒有續玩或寫入舊 session 的入口；損壞檔案在清單顯示警示，不影響其他存檔。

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
    # 明確指定結果的固定案例。
    result = ResolvedRound(WheelResult(5, 'StormBonus', 4), 100,
                           {'offers': [100, 50, 40], 'choice': 0})
    record = session.record_round('unique-request-id', Bets.full(), result)
    path = session.path

archive = read_session(path)  # 唯讀；沒有續玩既有存檔的 API。
```

每次 `Session` 都建立時間命名的新檔並從 10,000 分開始。結算以最終 Bonus 倍率乘命中有效注額，不能再乘一次輪盤 boost。
`record_round` 以 request ID 防重複結算；跳過使用 `skipped=True`，零下注不能繞過跳過限制。
金額在 Python 使用整數、SQLite 使用十進位文字保存，避免 64 位元溢位變成額外派彩上限。
已完成回合採 SQLite 交易保存；互動控制器以鎖序列化橋接呼叫，防止重複生成、扣款或結算。等待選擇時會鎖住下注。

## 五種 Bonus 規則與近似模型（階段 3）

```powershell
py -3.13 -m lightning_storm --demo
py -3.13 -m lightning_storm --sample 20 --seed 42
```

`--demo` 執行五種固定案例。`--sample` 使用明確標記的近似模型，採二十號加兩種 Chaser 各一份的參考下注與事前等機率選擇，每次建立新 SQLite 存檔，餘額不足時停止。
輸出包含最終倍率範圍／均值、派彩／base bet、派彩／總下注與餘額；存檔保存完整盤面、過程與模型配置。省略 `--demo`／`--sample` 即啟動桌面遊戲。

`lightning_storm.bonuses` 接受明確提供的盤面及事件路徑：

- `hot_spot`：108 格、指定九格雙倍區域、輪盤 boost；記錄完整最終盤面與範圍／均值。
- `lightning_storm`：八個 Regular、三個 Global、三道不同 Regular 命中索引；新模型每道至多一個 Global，明確傳入的舊多 Global 記錄仍可重現。
- `monster_mash`：三個 Regular／Global／Special 捲軸；Regular 相加，Global 與 Special 相乘，最多兩個 Special。
- `battery_charger`：十顆電池與紅綠路徑，包含 Global 加倍、最後一顆自動結算。
- `fireball`：149 格及落點路徑，包含 Double 重投及全滿 10,000 後替換 Double。

所有索引從 0 開始；Hot Spot 為 12 列 × 9 欄。`BonusResult.resolved(wheel, choice)` 用於選擇後產生可結算結果；多選 Bonus 不傳 choice 時只觀察，不能作為有中獎下注的結算。
Monster 依使用者確認的規則：`+12 ×4 +4 = (12+4)×4 = 64×`。原始樣本的 Special 與已解碼派彩語意不同，配置權重重新校準以保留訓練 EV；舊存檔保留原始結果。

`lightning_storm.model.ApproximateModel(seed=42)` 提供五種 Bonus 與整輪生成。依使用者授權採自擬演算法，並以歷史訓練資料擬合、保留日期驗證。
Fireball 每輪重建數值和 Double 個數；Battery 重抽整組歷史初始配置，以樣本優先，沒有強制 Double 在前半段。模型限制與 EV／分布驗證見 [docs/MODEL_VALIDATION.md](docs/MODEL_VALIDATION.md)。
Hot Spot 母盤、Fireball 物理係數、Storm 子集及 boost 個數仍含假設，不能聲稱已還原官方生成分布。

目前 `approx-v10-fireball500` 模型已按 [LiveCasinoData](https://livecasinodata.com/games/lightning-storm/rtp) 與[公開規則](https://assets.lotoquebec.com/ressources/assets/v3/assets/blt8296e79a7001648c/bltbfd23ddc1131401b/681e39145c0fad54d95dac98/Lightning_Storm_EN.pdf)的理論 RTP 約束校準：每個號碼 95.13%、Storm Chaser 95.12%、X Chaser 95.13%、二十號加兩種 Chaser 的參考策略 95.1291%。依據是本機模型的解析期望，並非還原官方生成演算法；Hot Spot／Storm 假設事前隨機選擇。更新後 100 萬回合獨立模擬全包約 95.12%（95% 近似區間 93.99%–96.25%），短期 session 支付率會波動。
校準僅調整 boost 個數及各 Bonus 的 boost 倍率權重，沒有餘額／下注回饋或補發派彩。每局重新配號讓單號事前 RTP 相同；Chaser 自動代投當局對應的所有號碼，與原注合併。四種 Bonus 仍上限 10,000×、Storm 20,000×，無金額上限。重新開啟遊戲後使用新模型，舊存檔保留原模型版本與結果。

```powershell
py -3.13 -m tools.build_physics --trials 5000
py -3.13 -m tools.calibrate_model
```

`data/approximate_model.json` 為可檢視的近似配置；`data/model_candidates.json` 為保留未知欄位的原始研究候選，未將近似假設冒充觀測數據。

符號已改為固定數量：Leaf 19、Battery 6、Monster 5、Fireball 4、Hot Spot 4、Storm 1。
`symbol_layout()` 只打散編號格的固定符號；`spin_wheel()` 驗證配置並從 39 個物理格等機率抽樣，Storm 固定 1/39。
Boost 的真實每輪個數與分配尚待全輪資料，近似模型在 2–5 的假設支持範圍內匹配實測均值；現有統計只包含開中格的倍率。
無輪盤 boost 的各 Bonus EV、抽樣區間與限制見研究報告；[資料需求與 TrackerSino 詢價文本](docs/DATA_REQUIREMENTS.md)列出購買前需要確認的欄位。

## 驗證與交付

```powershell
.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m tools.check_desktop
```

另可用 `node tools/check_ui.js` 檢查四語翻譯完整性及變數占位符，`node --check lightning_storm/ui/app.js`、`node --check lightning_storm/ui/presentations.js`、`node --check lightning_storm/ui/i18n.js` 檢查語法。Node 僅為開發驗證工具。

第二個命令會暫時開啟獨立的 WebView2 測試視窗，使用臨時存檔自動檢查五種 Bonus 與主要操作，再關閉。它不使用或修改玩家既有存檔。
驗收項目、操作指南與已知限制見 [docs/DELIVERY.md](docs/DELIVERY.md)，整合檢查結果在 `docs/DESKTOP_CHECK.json`。首版只交付原始碼，不含 EXE。

2026-12-11 介面更新：頂部導覽／語言／餘額固定顯示；火球盤面按可用高度放大。熱區與 Storm 選擇階段左側提供生成骰子圖示「機選」。Storm 路過結果可命中多格，固定盤面為頂部 400，以下依序 30／50、200／15、20／100、Global 指示燈／10。歷史列以十欄完整排入，空白時居中顯示「尚未進行回合」；BadBeat 不顯示倍率或未參與，跳過時在圖片上方以綠色粗體提示。其他跳過卡以上方黃色「已跳過」取代盈虧；未參與紅字顯示於框外下方。Boost 使用綠（2–4）、藍（5–9）、紫（10–20）、金（25+）標籤。

2026-12-11 後續修正：圖表引線統一置於標籤框底層；同額標籤從上到下依最佳、均值、實際、最差排列，實際餘額仍錨定交點。歷史列固定分十欄，即使只有兩三局也不拉寬；籌碼圖片置中且完整放入按鈕。S 鍵跳過，輸入框與對話框內不觸發。骰子按鈕只顯示圖示；Storm 在選擇前展示盤面，三個選擇按鈕位於其下。Fireball 不保留路過位置的痕跡；Monster 結算後的上下緩衝符號沿用動畫條帶。

每次輪盤停在 Bonus 後先停 500ms，開啟 Bonus 圖示介紹 750ms，才進入選擇／演出；介紹與演出期間均鎖定下一回合。輪盤 boost 標籤沿用歷史卡片的綠／藍／紫／金分級。

餘額按鈕只顯示金額與 PTS。在五秒內點七次會彈出確認，確認後為當前存檔啟用退化模式（Degenerate mode），允許下注後的餘額最低達 −30,000 PTS。下注驗證與結算均強制此界線，負債時仍能依既有跳過限制跳過；模式及啟用時間保存在存檔，新遊戲恢復普通模式。舊檔保持唯讀，缺少新欄位時按普通模式解讀。


2026-12-11 數值、統計與成就更新：Monster 新生成的普通符號為 1–50，金色為 ×4／×5／×6，依新支持集重新校準 EV／RTP。Fireball 初始普通格只允許 5、10、15、20、30、40、50、60、75、100、125、150、200、500；500 暫定每個普通格 0.05%，這是本地近似參數。若 boost／Double 令所有普通格達 10,000，Double 也改為 10,000。舊回合的顯示及通用歷史算術保留原值。

落點統計在圖片下顯示擊中次數（帶 boost 次數）；兩者包含跳過回合。最大贏得倍率及金額僅取未跳過且實際參與的回合，分別取峰值。新增八組回合支付分佈，以每回合總獎金／總成本計算次數與百分比，不含跳過。假想最佳／均值／最差曲線，各自從首次與實際餘額不同的前一點開始畫；始終相同時不重畫該虛線。

所有快捷鍵以按鈕右上角的標籤顯示：開始 Space／Enter、跳過 S、機選 R、關閉已完成 Bonus 為 Space。R 僅在待選階段有效，並把機選來源寫入回合；手選、機選與關閉時的自動選擇分別保存。左上及旋轉中的右側符號採深藍生成 Logo，Storm Chaser 使用閃電風暴圖片，X Chaser 為傾斜 x。

頂部獎盃按鈕開啟 31 項全域成就。定義、難度及四語文字在 `lightning_storm/achievements.csv`；同一存檔目錄的進度在 `saves/achievements.csv`（自訂 `--save-dir` 時跟隨該目錄），內含翻譯、解鎖時間、來源存檔與回合。CSV 以程序間鎖定及原子替換更新，避免多視窗互相覆蓋。啟動時核對既有已提交帳本，可回補可判定的成就或恢復 CSV 中斷寫入；舊回合缺選擇來源時，不推定手選／機選成就。

成就獎金門檻採命中格最終倍率，門檻為至少 X 倍；兩項同名「雙喜臨門」使用不同 ID。連續條件限同一存檔，任意中間回合會打斷；新遊戲保留已解鎖成就。除「預言家」指定的五次跳過外，跳過不解鎖；啟用退化模式是獨立模式事件。資金挑戰判定達標結算當時未啟用退化模式；超級退化判定結算餘額 −30,000。「三連」難度為 4★。圖示、統計及成就均支援四語。


2026-12-11 後續調整：轉盤中央也使用現有深藍 Logo；成就入口顯示文字，Bonus 關閉鈕為淺藍，移除頁尾兩段文字。Storm 只保留盤面與數字結果，去除解釋提示，選項支援主鍵盤及數字鍵盤 1／2／3（限待選階段）；Monster 移除符號種類提示。Fireball 每次實際擊中 Double，於 boost 標籤下方追加黃色 ×2 圓圈，結算與回顧可重建全部命中數量。

統計頁的首個內容區塊為餘額走勢。總下注下方新增黃色 ×2 按鈕，將號碼與兩種 Chaser 的全部已下注有效金額翻倍，費用一併按 2.7／7.8 倍計算；若新總成本超過當前顯示餘額，所有注碼保持不變，即使已啟用退化模式也不借用額外信用額度。畫面及成就四語文案統一使用 BadBeat，既有成就 CSV 的文案在啟動時同步更新，保留解鎖資訊。


2026-12-11 導覽與存檔保留：遊玩、統計、成就及設定共用 tab 樣式；設定入口為文字＋地球儀，內含四語選擇及新遊戲。成就與設定均切換至獨立整頁，四個分頁互斥顯示並高亮目前頁面；選擇語言後留在設定頁，新遊戲則返回遊玩。右上角不再顯示獨立新遊戲按鈕。遊玩頁按視窗高度排版，最小視窗的下注與操作按鈕完整可見，沒有頁面縱向捲動；統計頁維持可捲動。

新遊戲的 SQLite 一開始標示為暫存。完成至少 10 回合（含跳過），或實際結算餘額曾達到 20,000 PTS，才永久保留；達標後即使餘額下跌仍保留。未達標的暫存會在新遊戲或正常關閉後移除，成就仍保留在全域 CSV。若成就 CSV 暫時無法寫入，先保留已關閉暫存，待下次啟動回補成就後清理；不會刪除其他執行中視窗的暫存。強制終止可能留下 active 暫存，這些不會列為其他存檔；舊版沒有暫存標記的既有存檔維持保留。研究／展示模式的固定樣本檔不受遊戲 UI 的暫存規則影響。
