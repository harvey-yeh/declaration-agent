# 宣戰 AI 訓練程式

卡牌遊戲「宣戰」的 AI 訓練程式。做法參考 ygo-agent：

- 把遊戲規則逐行移植成 C++，跑大量自我對戰。
- 用 PPO 訓練一個以卡牌為單位的注意力網路，帶 LSTM 記憶。

遊戲裡最高難度的電腦對手「地獄」，就是這套訓練產生的模型。

這個儲存庫只放訓練程式和兩份訓練好的權重。遊戲伺服器、網頁、Android、打包發布、訓練產出和玩家資料都不在這裡。

## 現況（2026-12-01）

| 項目 | 狀態 |
|---|---|
| 主訓練 | `ygo04-rules1120`，第 17,768 次更新 |
| 對手 | 遊戲裡現在的地獄（同一套訓練第 11,712 次更新的權重，`models/ema-011712.pt`） |
| 階段 | 對地獄 10 血。最近 10 次正式驗證平均 55.8／96 勝（約 58%），過關要 77／96 且連續 3 次 |
| 規則 | v1.15.0（C++ 引擎和 `prototype/engine.py` 一致） |

**之前的進度：**

- 原本的對手是「舊地獄」，一個規則式搜尋 AI，每步想 4 秒。對它已經過了 10、9、8、7、6 血。
- 2026-11-27 起，對手改成現在的地獄網路，血量從 10 血重新開始往下降。原因是舊地獄已經比不出新模型的強弱。

每次調整的原因和結果都記在 [`sim/HISTORY.md`](sim/HISTORY.md)。

## 目標與驗收

- **目標**：AI 自己只有 5 血、地獄有 10 血，正式驗證勝率仍至少 80%。真人玩家打舊電腦大多做得到，所以這個目標是可以達到的。
- **血量階梯**：10 → 9 → 8 → 7 → 6 → 5 血。
  - 每一級都用新的牌組種子，48 副牌、雙方各先手一次，共 96 局。
  - 同一個模型連續 3 次至少 77 勝（80%），才降一級。
- **不偷看**：網路只讀自己的視角和公開紀錄，不讀對手手牌、蓋牌，也不讀牌庫順序。
  - 唯一例外：訓練時，對手真正的暗牌會拿來當「猜牌」輔助輸出的答案，但不會成為網路的輸入。
- **不做的事**：
  - 不模仿人類打法。
  - 不在對局中強制下某一步。
  - 不用「禁止出某張牌」的規則。

## 訓練流程

```mermaid
flowchart LR
    subgraph games["每次更新 256 局（C++ 引擎多執行緒）"]
        direction TB
        selfplay["自己對自己<br>對過去的自己 35%"]
        hellgames["對地獄 25%<br>地獄網路 u11712"]
        humangames["人類收尾前局面 5%<br>雙方都由模型接手"]
    end
    duo["雙模型對手<br>duo_feed.py，目標 15%"]
    teacher["搜尋老師<br>teacher_feed.py"]
    trainer["PPO 訓練器<br>ygo_trainer.py"]
    valid["正式驗證<br>每 40 次更新，對地獄 96 局"]
    ladder["降一級血量"]
    games -- 訓練資料 --> trainer
    duo -- 訓練資料 --> trainer
    teacher -- 老師建議的步 --> trainer
    trainer -- 最新權重 --> games
    trainer -- 最新權重 --> duo
    trainer -- 最新權重 --> teacher
    trainer -- EMA 權重 --> valid
    valid -- 連續 3 次 ≥ 80% --> ladder
```

### 規則引擎：Python 是標準答案，C++ 負責速度

- `prototype/engine.py`、`cards.py`、`card_controls.py` 是遊戲規則的標準實作，和遊戲伺服器同一份。
  - 這三個檔的內容雜湊是「規則指紋」，牌譜和訓練存檔都靠它確認規則版本。
- `sim/src/` 是逐行移植的 C++ 版，以 pybind11 包成模組 `xz_engine`。內容包括：
  - 合法選項列舉
  - 狀態特徵編碼
  - OpenMP 批次自我對戰：數百局同時推進，每批一次送 GPU 推論
  - 舊地獄搜尋 AI 的移植
- **兩邊必須逐步一致**：同一個種子、同一串選擇下，每一步的合法選項、雙方視角和特徵數值都要完全相同。
  - `sim/tests/diff_*.py` 逐步比對，`sim/golden/` 是參考對局。
  - 只要有一處不同，C++ 版就不能用。
- **規則版本固定**：每次訓練開始時，會把當下的規則檔複製一份，凍結在 `runs/<run>/rules/<雜湊>/`。
  - 每個 C++ 建置都記錄自己實作的規則雜湊。
  - 兩者不同時不用 C++，避免混用兩套規則。

### 網路

程式在 `prototype/rl_duel/network.py`。

- 以卡牌為單位的注意力編碼：寬 256、3 層、8 頭。
- 對當下每個合法動作打分。候選動作的數量每一步都不同，不先篩選、不截斷。
- LSTM 記憶 512 維，訓練時每 32 個決策切成一段。
- 輸入特徵只來自自己的視角和公開記憶（`features.py`）。
- 優勢估計用網路自己的價值輸出（`--critic own`）。驗證和上線都用 EMA 0.99 的權重。

### PPO 主訓練

啟動檔是 `sim/train_ygo.py`，實際的訓練器是 `sim/ygo_trainer.py`。每次更新收集 256 局，對手組成見上圖。另外有兩個外部供料程式：

- **搜尋老師**（`sim/tools/teacher_feed.py`）
  1. 拿最新權重自我對戰。
  2. 在主要決策點，把每個選項都往後打到回合結束。暗牌是從自己視角重新抽出的 8 個可能世界，不讀真正的暗牌。
  3. 找出比網路的選擇更好的步。
  4. 訓練器加一個拉力項（權重 0.2），把這些步的機率往上拉，拉到目標比例就停。最後留下多少，由 PPO 自己的對局結果決定。
- **雙模型對手**（`sim/tools/duo_feed.py`）
  - 對手是「主網路＋老師搜尋」：只在自己的回合往後看一回合。
  - 學習方用最新權重和它對打，用來練習面對會往後看的對手。

另外有少量經過驗證的「鼓勵」，提高特定時機的出牌機率，權重 0.02。例如梅花 6 等對方宣告攻擊時才丟。

### 驗證、量尺與報告

- **正式驗證**：每 40 次更新，用 EMA 權重對地獄打 96 局，協定 `cpp-hellnet-cuda-v1`。結果決定能不能降血量。
- **固定量尺**：每 100 次更新，用同一組 48 副牌再打一次，看長期趨勢。
- **概念測驗**：用題庫逐題檢查特定打法（`prototype/tools/concept_exam*.py`），只觀察，不影響訓練。
- **報告**：`prototype/tools/training_report.py` 產生 HTML 進度頁。

### 研究工具：兩段式與互打

`sim/tools/tactics.py` 把決策拆成兩段：

- 「回合模型」評估盤面：這回合打不打得死對方、下回合會不會被打死、剩下的牌和血量值多少。
- 「策略搜尋」依這些評估選路線。

`selfplay_loop.py`、`selfplay_fit.py`、`selfplay_recheck.py` 嘗試把搜尋的判斷練進一次推論就能出手的網路。目前的結論是：網路還學不到老師「在哪裡換步」。所以現在改用上面兩種方式，把搜尋接進主訓練：老師拉力項和雙模型對手。

## 資料夾

| 位置 | 內容 |
|---|---|
| `sim/src/` | C++ 規則引擎、決策介面、批次自我對戰、舊地獄搜尋的移植 |
| `sim/train_ygo.py`、`sim/ygo_trainer.py` | 主訓練（PPO）的啟動檔和訓練器 |
| `sim/cpp_eval_*.py` | 正式驗證和量尺用的評估程序（C++ 引擎＋GPU 推論） |
| `sim/tools/` | 訓練周邊工具：<br>• 老師與雙模型供料（`teacher_feed.py`、`duo_feed.py`）<br>• 兩段式與互打（`tactics.py`、`selfplay_*.py`）<br>• 規則與對手遷移（`migrate_*.py`）<br>• 成對比較（`paired_eval.py`）<br>• 平日晚上 CPU 上限（`evening_cap.py`）<br>• 其他診斷工具 |
| `sim/tests/`、`sim/golden/` | C++ 對 Python 的逐步一致性測試和參考對局 |
| `sim/hell/` | 舊地獄移植的校正和強度量測 |
| `sim/legacy/` | 早期（ygo01～ygo03）的啟動腳本，只留作紀錄，不能直接執行 |
| `prototype/rl_duel/` | 網路、PPO、特徵、合法動作、存檔格式、規則快照、人類課程等 |
| `prototype/*.py` | 規則引擎（`engine.py`、`cards.py`、`card_controls.py`）和訓練會用到的規則式 AI |
| `prototype/baselines/hell_v1_9_1/` | 凍結的舊地獄，早期正式驗證的對手 |
| `prototype/tools/`、`prototype/tests/` | 訓練報告、看守、概念測驗、匯出等工具和測試 |
| `models/` | 兩份訓練好的權重（見下方） |

文件和程式註解裡的 `<repo>` 指這個儲存庫的根目錄。

## 模型檔

| 檔案 | 說明 |
|---|---|
| `models/ema-011712.pt` | 主訓練第 11,712 次更新的 EMA 權重（v1.15.0 規則，當時對舊地獄在 6 血階段）。<br>遊戲 v1.15.1 起的「地獄」就是它，現在也是主訓練的對手。 |
| `models/ema-013516.pt` | 第 13,516 次更新的 EMA 權重（2026-11-17 主訓練暫停時，同樣在 6 血階段）。 |

- 存檔格式見 `prototype/rl_duel/checkpoint.py`。
- 匯出成遊戲用的 numpy 檔：`python -X utf8 prototype/tools/export_neural.py <checkpoint.pt> <out.npz>`。

## 環境與執行（Windows）

1. **Python 3.10 環境**（都建在 `prototype/` 底下）：
   - `.rl-cuda-venv`：照 `requirements-rl-cuda.txt` 安裝（torch 2.7.1＋CUDA 12.8），另外裝 `pybind11`。訓練和 GPU 推論用這個。
   - `.rl-venv`：照 `requirements-rl.txt` 安裝（CPU 版）。給背景工作程序用。
   - 兩個環境都有 `.lock.txt` 檔，列出當時實際安裝的版本。
2. **編譯 C++ 引擎**：需要 Visual Studio 2022，並安裝「使用 C++ 的桌面開發」。
   - 正式建置：`powershell -File sim\build.ps1`，輸出到 `sim\build\`。
   - 開發時的增量建置：`python sim\build_fast.py <輸出資料夾>`。
   - 訓練時用環境變數 `XZ_ENGINE_BUILD` 指定要載入哪個建置資料夾。
3. **一致性測試**：改過 C++ 或規則後，先跑 `sim\tests\` 的比對。例如：
   ```powershell
   python -X utf8 sim\tests\diff_engine.py <prototype 資料夾> <規則快照資料夾> [局數] [起始種子]
   ```
4. **開始訓練**：
   ```powershell
   cd sim
   ..\prototype\.rl-cuda-venv\Scripts\python.exe -X utf8 train_ygo.py --name <run> --device cuda
   ```
   - 存檔、驗證結果、`status.json` 和 `launch.json`（完整啟動參數）都寫在 `sim\runs\<run>\`。
   - 要暫停或停止，在該資料夾建立 `pause.request` 或 `stop.request`。
   - 現行主訓練的參數很多（地獄網路、老師、雙模型、人類課程等），各參數的由來見 `sim/HISTORY.md` 的「現況」和時間線。

## 規則版本

遊戲本身已經更新到 v1.16.0，其中 v1.15.4 修正了幾項時點規則。訓練還沒有遷移到新規則，所以這裡的規則檔維持訓練在用的 v1.15.0，和 C++ 引擎一致。

## 沒有放進來的東西

- 遊戲伺服器、網頁、Android、打包發布
- `sim/runs/`：各次訓練的存檔、驗證紀錄、診斷輸出
- 人類牌譜與局面池、概念測驗題庫、玩家資料

用到這些資料的功能（人類課程、概念測驗等）在這個儲存庫裡不能直接執行。

## 延伸閱讀

- [`sim/HISTORY.md`](sim/HISTORY.md)：完整的訓練歷史、每次調整的原因和結果、現況，以及「已確認無效或踩過的坑」。
- [`sim/README.md`](sim/README.md)：C++ 引擎的設計、量測和逐日工程紀錄。
