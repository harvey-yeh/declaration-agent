# 宣戰 AI（Declaration Agent）

宣戰 AI 是用深度強化學習學會卡牌遊戲「宣戰」的專案。做法參考 [ygo-agent](https://github.com/sbl1996/ygo-agent)：把遊戲規則逐行移植成 C++ 高速環境，大量自我對戰，再用 PPO 訓練一個以卡牌為單位的注意力網路（含 LSTM 記憶）。遊戲裡最高難度的電腦對手「地獄」，就是這套訓練產生的模型。

這個儲存庫只放訓練程式和兩份訓練好的權重。遊戲伺服器、網頁、Android 和打包發布不在這裡。

## 最新消息🔥

- 2026.12.1 - 主訓練到第 17,947 次更新。對現在的地獄 10 血，最近 10 次正式驗證平均 56.4／96 勝（約 59%），過關要 77／96 且連續 3 次。
- 2026.11.29 - 加入[雙模型對手](#雙模型對手)：主網路加上搜尋，在自己的回合往後看一回合。
- 2026.11.27 - 正式驗證、固定量尺和訓練裡的地獄局，都換成現在的地獄網路（[`models/ema-011712.pt`](#取得訓練好的模型)），血量從 10 血重新往下降。對原本的舊地獄已經過了 10 到 6 血。
- 2026.11.25 - [搜尋老師](#搜尋老師)接進主訓練。
- 2026.11.15 - 遊戲 v1.15.1 起，「地獄」難度改用 `ema-011712`。
- 2026.11.6 - C++ 引擎上線，開始大量自我對戰。

## 目錄

- [子專案](#子專案)
  - [xz_engine](#xz_engine)
  - [rl_duel](#rl_duel)
  - [tactics](#tactics)
- [安裝](#安裝)
  - [快速開始](#快速開始)
  - [常見問題](#常見問題)
- [評估](#評估)
  - [取得訓練好的模型](#取得訓練好的模型)
  - [和模型對戰](#和模型對戰)
  - [比較兩個模型](#比較兩個模型)
- [訓練](#訓練)
  - [單機訓練](#單機訓練)
  - [訓練流程](#訓練流程)
  - [目前進度](#目前進度)
- [路線圖](#路線圖)
- [相關專案](#相關專案)

## 子專案

### xz_engine

`xz_engine` 是宣戰的高效能遊戲環境（`sim/src/`）。它從 Python 規則引擎（`prototype/engine.py`、`cards.py`、`card_controls.py`）逐行移植成 C++，用 pybind11 包成 Python 模組，提供：

- 合法選項列舉和狀態特徵編碼
- OpenMP 批次自我對戰：數百局同時推進，每批一次送 GPU 推論
- 舊地獄（規則式搜尋 AI）的移植

Python 版是標準答案。同一個種子、同一串選擇下，兩邊每一步的合法選項、雙方視角和特徵數值都必須完全相同。`sim/tests/diff_*.py` 會逐步比對，`sim/golden/` 是參考對局；只要有一處不同，C++ 版就不能用。

### rl_duel

`rl_duel`（`prototype/rl_duel/`）是網路、PPO、特徵、合法動作和存檔格式，主訓練是 `sim/ygo_trainer.py`。

- 網路以卡牌為單位做注意力編碼（寬 256、3 層、8 頭），LSTM 記憶 512 維。
- 對當下每個合法動作打分，不先篩選、不截斷。
- **不偷看**：輸入只來自自己的視角和公開紀錄，不讀對手手牌、蓋牌，也不讀牌庫順序。唯一例外是訓練時拿對手真正的暗牌當「猜牌」輔助輸出的答案，但不會成為網路的輸入。

### tactics

`tactics`（`sim/tools/tactics.py`）是決策時的往後搜尋。它從自己的視角重新抽出幾個可能的暗牌世界，把每個選項都打到回合結束再比較，從頭到尾不讀真正的暗牌。主訓練透過兩個供料程式使用它：[搜尋老師](#搜尋老師)（`teacher_feed.py`）和[雙模型對手](#雙模型對手)（`duo_feed.py`）。

## 安裝

### 快速開始

目前只支援 Windows，需要 NVIDIA 顯示卡。沒有預先編譯好的引擎，要自己編譯一次。

1. 安裝 Python 3.10，以及 Visual Studio 2022 Community 的「使用 C++ 的桌面開發」。

2. 建立兩個 Python 環境：`.rl-cuda-venv` 給訓練和 GPU 推論用，`.rl-venv`（CPU 版）給背景工作程序用。

```powershell
git clone https://github.com/harvey-yeh/declaration-agent.git
cd declaration-agent\prototype
python -m venv .rl-cuda-venv
.rl-cuda-venv\Scripts\pip install -r requirements-rl-cuda.txt
.rl-cuda-venv\Scripts\pip install pybind11
python -m venv .rl-venv
.rl-venv\Scripts\pip install -r requirements-rl.txt
```

`requirements-rl*.lock.txt` 列出實際用過的完整版本。

3. 編譯 C++ 引擎，輸出到 `sim\build\`：

```powershell
cd ..\sim
powershell -ExecutionPolicy Bypass -File build.ps1
```

開發時可以改用增量建置 `python build_fast.py <輸出資料夾>`。訓練時用環境變數 `XZ_ENGINE_BUILD` 指定要載入哪個建置資料夾。

4. 確認 C++ 和 Python 兩邊一致。在 `sim` 底下執行：

```powershell
..\prototype\.rl-cuda-venv\Scripts\python.exe -X utf8 tests\diff_engine.py ..\prototype ..\prototype 3
```

應該看到 `failures=0`：

```
ok   seed=7100001 steps=201 winner=0 error=None
ok   seed=7100003 steps=71 winner=0 error=None
ok   seed=7100005 steps=167 winner=1 error=None
games=3 failures=0 commands={'action': 331, 'timer': 355, 'pass': 16} minutes=0.2
```

### 常見問題

#### 找不到 vcvars64.bat

`build.ps1` 和 `build_fast.py` 寫死了 Visual Studio 2022 Community 的路徑。用 Professional 或其他版本時，改這兩個檔裡 `vcvars64.bat` 的位置。

#### 訓練很慢，好像沒用到 C++

每個 C++ 建置都記錄它實作的規則雜湊。訓練開始時會把規則檔複製一份凍結在 `runs\<run>\rules\<雜湊>\`，兩邊雜湊不同時，訓練會自動退回 Python 引擎，避免混用兩套規則。改過 `prototype` 的規則檔後，要重新編譯並跑一致性測試。

#### 遊戲已經是 v1.16.0，為什麼規則檔是 v1.15.0

遊戲 v1.15.4 修正了幾項時點規則，但訓練還沒遷移。這裡的規則檔維持訓練在用的 v1.15.0，和 C++ 引擎一致。

#### 找不到人類局面池、概念題庫或 S-v2.npz

這些資料沒有放進來，`sim\runs\` 裡各次訓練的存檔與紀錄也沒有。用到它們的功能（人類收尾前課程、概念測驗、搜尋老師的回合評估模型）在這個儲存庫裡不能直接執行。

#### 背景執行時一直跳出終端機視窗

用 `subprocess` 開背景程式時，旗標用 `CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP`，不要用 `DETACHED_PROCESS`。後者的子程式（工作程序、編譯器）每個都會開一個新的終端機視窗。

#### 自己寫的腳本讓訓練當掉

不要把腳本取名成 Python 標準模組的名字（例如 `queue.py`）。腳本所在資料夾排在 `sys.path` 最前面，torch 匯入標準模組時會載到你的檔案。

## 評估

### 取得訓練好的模型

`models/` 裡有兩份 EMA 權重。存檔名稱是 `ema-<更新次數>.pt`；訓練中另外會存未平均的 `policy-<更新次數>.pt`。

| 檔案 | 說明 |
|---|---|
| `models/ema-011712.pt` | 第 11,712 次更新（v1.15.0 規則，當時對舊地獄在 6 血階段）。遊戲 v1.15.1 起的「地獄」就是它，現在也是主訓練的對手 |
| `models/ema-013516.pt` | 第 13,516 次更新（2026-11-17 主訓練暫停時，同樣在 6 血階段） |

存檔格式見 `prototype/rl_duel/checkpoint.py`。

### 和模型對戰

在遊戲裡選「地獄」難度，對手就是 `ema-011712`。遊戲本體不在這個儲存庫。

遊戲讀的是只含出牌部分的 numpy 檔。要把自己訓練的存檔放進遊戲，先匯出：

```powershell
prototype\.rl-venv\Scripts\python.exe -X utf8 prototype\tools\export_neural.py <checkpoint.pt> <out.npz>
```

### 比較兩個模型

`paired_eval.py` 讓每個模型對同一個對手（C++ 舊地獄，虛擬時鐘、結果固定）、用同一組牌各打一輪，再只看兩邊結果不同的局，用 McNemar 檢定判斷差別是否顯著。比起各自打 96 局，這樣用少很多局就分得出強弱。在 `sim` 底下執行：

```powershell
..\prototype\.rl-cuda-venv\Scripts\python.exe -X utf8 tools\paired_eval.py --out paired.json --seeds 8 ..\models\ema-011712.pt ..\models\ema-013516.pt
```

```
ema-011712: 13/16 (81.2%) errors 0, 1.1 min
ema-013516: 16/16 (100.0%) errors 0, 1.1 min
ema-011712 vs ema-013516: 0 vs 3 discordant of 16, difference -18.8%, p=0.25
```

上面是 8 副牌、16 局的示範，局數太少，p=0.25 不顯著。預設 `--seeds 192`（384 局）。這是診斷工具，不算正式驗證。

## 訓練

### 單機訓練

最低需求是一張 NVIDIA 顯示卡。新的訓練一定要給起點權重 `--init-from`。在 `sim` 底下執行：

```powershell
..\prototype\.rl-cuda-venv\Scripts\python.exe -X utf8 train_ygo.py --name demo --device cuda --init-from ..\models\ema-013516.pt
```

存檔、驗證結果、`status.json` 和 `launch.json`（完整啟動參數）都寫在 `sim\runs\<run>\`。

現行主訓練的主要參數（節錄）：

```powershell
python -X utf8 train_ygo.py --name ygo04-rules1120 --device cuda `
  --worker-python ..\prototype\.rl-venv\Scripts\python.exe `
  --games-per-update 256 --concurrent 192 --versus-share 0.35 `
  --hell-share 0.25 --hell-net ..\models\ema-011712.pt `
  --eval-backend cpp-cuda --eval-opponent ..\models\ema-011712.pt --eval-every 40 --eval-seeds 48 --ruler-every 100 `
  --learning-rate 0.0001 --entropy 0.01 --clip 0.2 --epochs 2 --minibatch 256 --amp bf16 `
  --critic own --ema 0.99 --memory-segment 32 `
  --human-share 0.05 --encourage-weight 0.02 `
  --teacher-feed runs\<run>\teacher --teacher-weight 0.2 `
  --duo-feed runs\<run>\duo --duo-share 0.15 --duo-weight-cap 16
```

訓練紀錄（`train.log`）長這樣：

```
[2026-12-01 07:59:10] update 17945: 256 c++ games (7949/h), 0 hell games, 74 c++ hell games, rows 94238, 115.9s (wait 14.0s, learn 101.3s, lag 0.75, value EV 0.5368, tries 0, entropy bonus 0.01, teacher 512 rows P 0.398/0.283, duo 5 games 860 rows x16.0)
[2026-12-01 08:01:11] update 17946: 256 c++ games (7612/h), 0 hell games, 62 c++ hell games, rows 95607, 121.1s (wait 15.3s, learn 105.1s, lag 0.75, value EV 0.4365, tries 0, entropy bonus 0.01, teacher 512 rows P 0.413/0.292, duo 4 games 781 rows x16.0)
```

每次更新：

- 在 C++ 引擎上打 256 局自我對戰，另外收 60～75 局對地獄網路的對局（`c++ hell games`）。
- 約 9 萬列訓練資料，花 2 分鐘左右，大部分時間在學習（`learn`）。
- `value EV` 是價值估計能解釋多少結果的變異。
- 另外收 512 列搜尋老師的資料，以及幾局雙模型對手的對局（`x16.0` 是這些局的加權倍數，上限 16）。

要暫停或停止，在 `runs\<run>\` 建立 `pause.request` 或 `stop.request`。

#### 血量階梯

目標是 AI 自己只有 5 血、地獄有 10 血，正式驗證勝率仍至少 80%。真人玩家打舊電腦大多做得到，所以這個目標是可以達到的。

- 血量依序是 10 → 9 → 8 → 7 → 6 → 5。
- 每 40 次更新，用 EMA 權重對地獄打 96 局：48 副新牌，雙方各先手一次。
- 同一個模型連續 3 次至少 77 勝（80%），才降一級。
- 另外每 100 次更新用同一組牌打一次「固定量尺」，看長期趨勢。

#### 對手組成

| 對手 | 份量 | 說明 |
|---|---|---|
| 自己、過去的自己 | 每次 256 局，35% 對過去的自己 | C++ 引擎多執行緒 |
| 人類收尾前局面 | 5% 的局 | 從人類牌譜裡快要分出勝負的局面開局，暗牌重抽，雙方都由模型接手 |
| 地獄 | 每次最多 96 局，訓練權重拉到 25% | 地獄網路 `ema-011712`，每次出最高分的步；另外的執行緒對打，每列最多加權 8 倍 |
| 雙模型對手 | 每次最多 8 局，訓練權重目標 15% | 見下方；局數少，每列最多加權 16 倍，目前實際約 6% |

#### 搜尋老師

`tools/teacher_feed.py` 拿主訓練最新的權重自我對戰，流程是：

1. 在主要決策點，把每個選項都在 8 個從自己視角重抽的世界裡打到回合結束。
2. 找出比網路的選擇更好的步。
3. 訓練器加一個拉力項（權重 0.2），把這些步的機率往上拉，拉到目標比例就停。

最後留下多少，由 PPO 自己的對局結果決定。

#### 雙模型對手

`tools/duo_feed.py` 的對手是「主網路＋搜尋」：只在自己的回合往後看一回合。學習方用最新的權重和它對打，練習面對會往後看的對手。

#### 鼓勵

少量經過驗證的「鼓勵」，提高特定時機的出牌機率，權重 0.02。例如梅花 6 等對方宣告攻擊時才丟。

訓練裡刻意不做三件事：不模仿人類、不在對局中強制下某一步、不用「禁止出某張牌」的規則。這三種做法試過都會帶偏，原因記在 [`sim/HISTORY.md`](sim/HISTORY.md) 的「已確認無效或踩過的坑」。

### 訓練流程

```mermaid
flowchart LR
    subgraph games["C++ 引擎多執行緒對局"]
        direction TB
        selfplay["自我對戰 256 局<br>35% 對過去的自己<br>5% 從人類收尾前局面開局"]
        hellgames["對地獄網路 u11712<br>最多 96 局，權重 25%"]
    end
    duo["雙模型對手<br>duo_feed.py，權重目標 15%"]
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

### 目前進度

| 對手 | 血量 | 結果 |
|---|---|---|
| 舊地獄（規則式搜尋，每步 4 秒） | 10、9、8、7、6 血 | 都過關（6 血那次事後判斷有驗證運氣的成分） |
| 舊地獄 | 5 血 | 沒過關：有 3 次到 77 勝以上（最高 78／96），但都沒有連續 |
| 現在的地獄（`ema-011712`） | 10 血 | 進行中，最近 10 次平均 56.4／96 |

每次調整的原因和結果都記在 [`sim/HISTORY.md`](sim/HISTORY.md)；C++ 引擎的設計和量測記在 [`sim/README.md`](sim/README.md)。

## 路線圖

### 訓練

- 對現在的地獄從 10 血降到 5 血
- 確認搜尋老師和雙模型對手有沒有讓驗證成績上升（目前還看不出來）
- 把搜尋的判斷練進一次推論就能出手的網路

### 環境

- C++ 引擎和訓練規則移植到 v1.15.4

### 對手

- 會囤牌的對手（要先有能從囤牌局面收尾的網路）

## 相關專案

- [ygo-agent](https://github.com/sbl1996/ygo-agent)：遊戲王的 AI，本專案的整體做法參考它
- [pybind11](https://github.com/pybind/pybind11)
- [PyTorch](https://github.com/pytorch/pytorch)
