# 宣戰 AI（Declaration Agent）

本 repository 為自製卡牌遊戲「宣戰」之深度強化學習訓練系統。系統將 Python 規則引擎逐行移植為 C++ 高速環境以進行大規模自我對戰，並以 PPO 訓練以卡牌為單位之注意力策略網路（含 LSTM 記憶）；訓練所得模型部署為遊戲最高難度「地獄」之電腦對手。整體做法參考 [ygo-agent](https://github.com/sbl1996/ygo-agent)。

本 repository 僅含訓練系統與兩份模型權重；遊戲伺服器、網頁、Android 版本與發布流程不在此。各次訓練之調整原因與實驗結果記錄於 [`sim/HISTORY.md`](sim/HISTORY.md)，C++ 引擎之設計與量測記錄於 [`sim/README.md`](sim/README.md)。

## 目錄

1. [遊戲與問題設定](#1-遊戲與問題設定)
2. [系統架構](#2-系統架構)
3. [高速對局環境 xz_engine](#3-高速對局環境-xz_engine)
4. [策略網路](#4-策略網路)
5. [訓練流程](#5-訓練流程)
6. [評估](#6-評估)
7. [部署至遊戲](#7-部署至遊戲)
8. [硬體資源](#8-硬體資源)
9. [安裝與使用](#9-安裝與使用)
10. [相關專案](#10-相關專案)

---

## 1. 遊戲與問題設定

「宣戰」為二人對戰卡牌遊戲，以 52 張撲克牌構成封閉規則集，每張牌各具效果（例如黑桃 A「鏡像祕術」、紅心 3「慾望之泉」）。雙方起始生命值為 10，生命值先歸零者落敗。牌可作為卷軸發動、召喚為戰靈、覆蓋於場上，或於對手回合自手牌發動以回應對手；效果依序進入結算堆疊。

就學習方法而言，此遊戲具有三項特性：

- **不完全資訊**：對手手牌、覆蓋牌與牌庫順序均不可見。
- **動作空間大且隨局面變動**：合法動作由規則引擎於每個決策點即時列舉，涵蓋出牌、召喚、合體、攻擊、支付代價與回應選擇，單一決策點之候選可達五百個以上。
- **長序列決策**：一局通常包含上百個決策點，勝負於終局方揭曉。

## 2. 系統架構

Python 規則引擎為權威實作；C++ 引擎 xz_engine 為其逐行移植，經逐步一致性測試確認相同後，負責訓練所需之大量對局。主訓練器以 PPO 更新策略網路，搜尋供料程式另以決策時搜尋產生訓練資料；權重存檔供正式評估使用，並匯出至遊戲端推論。

```mermaid
flowchart TB
    subgraph PY["prototype/（Python）"]
        RULES["規則引擎（權威實作）<br/>engine.py・cards.py・card_controls.py"]
        ENV["決策介面<br/>合法動作列舉・視角特徵編碼"]
        LIB["rl_duel<br/>策略網路・PPO・存檔格式"]
        EXPORT["遊戲端推論<br/>export_neural.py → neural_policy.py"]
    end
    subgraph CPP["sim/src/（C++ xz_engine）"]
        CENG["規則引擎與決策介面<br/>逐行移植"]
        RUN["Runner<br/>OpenMP 批次對局"]
        CHELL["舊地獄 AI 移植"]
    end
    TEST["一致性測試<br/>sim/tests/diff_*.py＋golden/"]
    TRAIN["主訓練器<br/>sim/ygo_trainer.py"]
    FEEDS["搜尋供料<br/>teacher_feed.py・duo_feed.py"]
    EVAL["正式評估程序<br/>cpp_eval_worker.py"]
    CKPT[("權重存檔<br/>policy-*.pt・ema-*.pt")]
    GAME["遊戲「地獄」難度"]
    RULES --> ENV
    RULES -.->|"逐行移植"| CENG
    ENV -.->|"逐步比對"| TEST
    CENG -.->|"逐步比對"| TEST
    CENG --> RUN
    CHELL --> RUN
    RUN <-->|"批次觀測 ⇄ GPU 推論"| TRAIN
    LIB --> TRAIN
    FEEDS -->|"訓練資料"| TRAIN
    TRAIN -->|"存檔"| CKPT
    CKPT --> EVAL
    CKPT --> FEEDS
    CKPT --> EXPORT
    EXPORT --> GAME
```

| 路徑 | 內容 |
|---|---|
| `prototype/` | Python 規則引擎（`engine.py`、`cards.py`、`card_controls.py`）、舊地獄 AI（`hell_ai.py`，以抽樣暗牌世界進行之規則式搜尋）、遊戲端 NumPy 推論（`neural_policy.py`） |
| `prototype/rl_duel/` | 強化學習核心：決策介面（`environment.py`、`actions.py`）、視角特徵（`features.py`）、策略網路（`network.py`）、PPO（`ppo.py`）、對局收集（`rollout.py`）、血量課程（`training.py`）、存檔格式（`checkpoint.py`） |
| `sim/src/` | C++ 引擎 xz_engine：規則（`engine*.cpp`、`controls.cpp`）、決策介面（`decision.cpp`）、批次對局（`runner.cpp`）、舊地獄移植（`hell_*.cpp`）、pybind11 綁定（`bind_engine.cpp`） |
| `sim/tests/`、`sim/golden/` | C++ 與 Python 之逐步一致性測試及參考對局 |
| `sim/ygo_trainer.py` | 主訓練器（啟動檔為 `train_ygo.py`） |
| `sim/full_critic.py` | 訓練專用之完整資訊價值網路（選用） |
| `sim/cpp_eval_worker.py` | 正式評估程序 |
| `sim/tools/` | 決策時搜尋（`tactics.py`）、搜尋老師（`teacher_feed.py`）、雙模型對手（`duo_feed.py`）、配對評估（`paired_eval.py`）等工具 |
| `models/` | 兩份訓練完成之 EMA 權重 |

## 3. 高速對局環境 xz_engine

Python 規則引擎於每個決策點須複製整局以試探各候選是否合法，速度不足以支撐大規模自我對戰。xz_engine 將其逐行移植為 C++，以 pybind11 封裝為 Python 模組，並遵守三項條件：

- **逐步一致**：同一亂數種子與同一連串選擇下，每個決策點之合法選項（順序與內容）、雙方視角快照與特徵數值均須與 Python 版完全相同（float32 逐位元比對）。`sim/tests/diff_*.py` 以 `sim/golden/` 之參考對局逐步比對，任一處不同即不得啟用；亂數產生器亦重新實作為與 CPython `random.Random` 逐位元一致（`pyrandom.hpp`）。
- **規則版本綁定**：每個建置記錄其實作之規則雜湊；訓練啟動時將規則檔凍結於 `runs/<run>/rules/<雜湊>/`，雜湊不符即自動退回 Python 引擎，不混用兩套規則。
- **不讀取暗牌**：觀測僅來自各玩家自身視角之快照與公開紀錄。

`Runner`（`runner.cpp`）以 OpenMP 同時推進數百局，將待決策之觀測湊成一批，由 Python 端一次送 GPU 推論後再將動作送回。其產出之訓練資料與 Python 版 `rl_duel.rollout.episode` 逐列一致（`tests/diff_runner.py`）。

## 4. 策略網路

`rl_duel/network.py` 之 `CardNet` 對每個決策點之全部合法動作逐一評分，不預先篩選、不截斷：

- **狀態編碼**：將自身視角之狀態切分為 65 個 token，包括全域數值、當前決策脈絡、各區域之牌、已見之牌、場上牌及其合體素材、持續效果、結算堆疊與最近 12 步歷史；經共用之卡牌編碼器嵌入後，以 Transformer 編碼器建立卡牌間之關係，再彙整為決策摘要。
- **記憶**：LSTM 於同一局中逐決策傳遞狀態，其輸出加回決策摘要，使網路得以保留對局歷史中之資訊。
- **動作評分**：每個合法動作依其操作類型及所涉及之卡牌（最多三張，依角色區分）編碼，再以注意力讀取狀態 token；結合決策摘要與同一決策點全部候選之平均後輸出一個分數，全部候選取 softmax 即為策略。
- **輸出頭**：策略、價值，以及訓練用之「猜牌」輔助頭。猜牌頭以對手真實之手牌與覆蓋牌為監督目標，僅作為輔助損失，從不作為網路之輸入。
- **規模**：現行模型寬 256、3 層、8 頭，LSTM 記憶 512 維。

```mermaid
flowchart LR
    TOK["狀態 token × 65<br/>全域・區域・場上牌・效果・堆疊・歷史<br/>（僅自身視角＋公開紀錄）"] --> ENC["Transformer 編碼器"]
    ENC --> SUM["決策摘要"]
    SUM --> MEM["LSTM 記憶<br/>跨決策傳遞"]
    ACT["合法動作 1…N<br/>操作類型＋涉及之卡牌"] --> AENC["動作編碼"]
    AENC --> ATT["注意力<br/>讀取狀態 token"]
    ENC --> ATT
    ATT --> SCORE["逐一評分<br/>動作・摘要・候選平均"]
    MEM --> SCORE
    SCORE --> PI["softmax → 策略"]
    MEM --> V["價值頭"]
    SUM -.-> B["猜牌輔助頭<br/>（僅訓練）"]
```

此外，`sim/full_critic.py` 提供訓練專用之完整資訊價值網路（`--critic full`）：讀取凍結策略網路對雙方視角之摘要以估計勝負，僅用於計算 PPO 之優勢；策略網路本身仍只接收自身視角。

## 5. 訓練流程

主訓練器（`sim/ygo_trainer.py`）之對局收集於背景執行緒持續進行，學習端每次取最早完成之對局進行 PPO 更新，各列保留取樣時之對數機率，由 PPO 之比率修正約一版之策略落後。獎勵以勝負為主，另加小幅之局面引導（potential shaping）。

```mermaid
flowchart LR
    subgraph games["C++ 引擎多執行緒對局"]
        direction TB
        selfplay["自我對戰<br/>含過去的自己・人類收尾前局面"]
        hellgames["對地獄網路"]
    end
    duo["雙模型對手<br/>duo_feed.py"]
    teacher["搜尋老師<br/>teacher_feed.py"]
    trainer["PPO 訓練器<br/>ygo_trainer.py"]
    valid["正式驗證<br/>對地獄 96 局"]
    ladder["學習方血量降一級"]
    games -- 訓練資料 --> trainer
    duo -- 訓練資料 --> trainer
    teacher -- 搜尋建議之動作 --> trainer
    trainer -- 最新權重 --> games
    trainer -- 最新權重 --> duo
    trainer -- 最新權重 --> teacher
    trainer -- EMA 權重 --> valid
    valid -- 連續 3 次 ≥ 80% --> ladder
```

### 對手組成

| 對手 | 說明 |
|---|---|
| 自己、過去的自己 | 每次更新 256 局，其中 35% 對過去的自己 |
| 人類收尾前局面 | 5% 之對局自人類牌譜中接近分出勝負之局面開局，暗牌重抽，雙方均由模型接手 |
| 地獄網路 | 已部署之地獄模型（`ema-011712`），固定選擇最高分之動作；於策略梯度中之權重為 25% |
| 雙模型對手 | 主網路加上決策時搜尋，於自身回合往後看一回合；權重目標為 15% |

### 決策時搜尋

`sim/tools/tactics.py` 自決策方之視角重新抽樣數個可能之暗牌世界，將每個候選動作模擬至回合結束後比較，全程不讀取真實暗牌。主訓練以兩種方式使用之：

- **搜尋老師**（`teacher_feed.py`）：以主訓練最新之權重自我對戰，於主要決策點在 8 個抽樣世界中比較各候選，找出優於網路選擇之動作；訓練器加入一項拉力項（權重 0.2），將這些動作之機率提高至目標比例即停止，最終保留與否仍由 PPO 之對局結果決定。
- **雙模型對手**（`duo_feed.py`）：以「主網路＋搜尋」作為對手，使學習方練習面對會預判之對手。

### 血量課程

學習方之起始生命值依 10 → 9 → 8 → 7 → 6 → 5 逐級下降，對手維持 10；晉級條件見第 6 節。

### 設計取捨

訓練中刻意不採用三種做法：模仿人類、於對局中強制特定動作、以規則禁止打出特定牌。三者經嘗試均會使策略偏移，原因記錄於 [`sim/HISTORY.md`](sim/HISTORY.md) 之「已確認無效或踩過的坑」。

## 6. 評估

- **正式驗證**：每 40 次更新，以 EMA 權重對地獄打 96 局（48 副新牌，雙方各先手一次），固定選擇最高分之動作；同一模型須連續 3 次達 77 勝（80%）方可晉級下一級血量。由獨立程序 `cpp_eval_worker.py` 執行，GPU 之每個選擇均以 CPU 單點推論複核，兩者不一致時以 CPU 為準。
- **固定量尺**：每 100 次更新以同一組牌對局一次，追蹤長期趨勢。
- **配對比較**（`sim/tools/paired_eval.py`）：兩個模型以同一組牌對同一對手各打一輪，僅取結果不同之局以 McNemar 檢定判斷差異是否顯著，所需局數遠少於各自獨立評估。

## 7. 部署至遊戲

`prototype/tools/export_neural.py` 將存檔之策略部分匯出為 NumPy 檔；遊戲端以 `prototype/neural_policy.py` 進行推論，其前向計算與 PyTorch 之 `CardNet` 相同（`prototype/tests/neural_policy_equivalence.py` 以實際決策點比對兩者輸出），但不需安裝 PyTorch。遊戲之「地獄」難度即使用 `models/ema-011712.pt`。

## 8. 硬體資源

全部訓練、搜尋供料與評估均於單一桌上型電腦執行：

| 項目 | 規格 |
|---|---|
| CPU | Intel Core Ultra 7 265KF（20 核心） |
| 記憶體 | 64 GB |
| GPU | NVIDIA GeForce RTX 3060 Ti（8 GB） |
| 作業系統 | Windows 11 |

資源分配如下：

- **GPU**：主訓練器之 PPO 更新（bf16 混合精度），以及 C++ 對局之批次推論。
- **CPU**：C++ 引擎之 OpenMP 對局執行緒、對地獄網路之對局、搜尋供料程式（`teacher_feed.py`、`duo_feed.py`），以及正式評估程序之 CPU 複核。正式評估進行期間，搜尋供料程式暫停，以免影響評估。
- **使用時段**：平日晚上 18:00～02:00 限制訓練相關程序最多使用 10 顆核心（`--evening-*` 參數），保留電腦之日常使用。

受限於 8 GB 顯示卡記憶體與單機算力，本專案以 C++ 引擎提高對局吞吐量、以批次推論提高 GPU 使用率，並以 bf16 混合精度降低訓練之記憶體用量。

## 9. 安裝與使用

### 環境需求

目前僅支援 Windows，並需 NVIDIA 顯示卡；未提供預先編譯之引擎，須自行編譯一次。

1. 安裝 Python 3.10，以及 Visual Studio 2022 Community 之「使用 C++ 的桌面開發」。
2. 建立兩個 Python 環境：`.rl-cuda-venv` 供訓練與 GPU 推論使用，`.rl-venv`（CPU 版）供背景工作程序使用。

```powershell
git clone https://github.com/harvey-yeh/declaration-agent.git
cd declaration-agent\prototype
python -m venv .rl-cuda-venv
.rl-cuda-venv\Scripts\pip install -r requirements-rl-cuda.txt
.rl-cuda-venv\Scripts\pip install pybind11
python -m venv .rl-venv
.rl-venv\Scripts\pip install -r requirements-rl.txt
```

`requirements-rl*.lock.txt` 列出實際使用之完整版本。

3. 編譯 C++ 引擎，輸出至 `sim\build\`：

```powershell
cd ..\sim
powershell -ExecutionPolicy Bypass -File build.ps1
```

開發時可改用增量建置 `python build_fast.py <輸出資料夾>`，並以環境變數 `XZ_ENGINE_BUILD` 指定訓練時載入之建置資料夾。

4. 確認 C++ 與 Python 兩邊一致（於 `sim` 下執行），應顯示 `failures=0`：

```powershell
..\prototype\.rl-cuda-venv\Scripts\python.exe -X utf8 tests\diff_engine.py ..\prototype ..\prototype 3
```

### 模型

| 檔案 | 說明 |
|---|---|
| `models/ema-011712.pt` | 第 11,712 次更新之 EMA 權重（v1.15.0 規則）；遊戲 v1.15.1 起之「地獄」難度，亦為主訓練之對手 |
| `models/ema-013516.pt` | 第 13,516 次更新之 EMA 權重 |

存檔格式見 `prototype/rl_duel/checkpoint.py`。匯出供遊戲使用之 NumPy 檔：

```powershell
prototype\.rl-venv\Scripts\python.exe -X utf8 prototype\tools\export_neural.py <checkpoint.pt> <out.npz>
```

### 比較兩個模型

於 `sim` 下執行（預設 `--seeds 192`，即 384 局）：

```powershell
..\prototype\.rl-cuda-venv\Scripts\python.exe -X utf8 tools\paired_eval.py --out paired.json ..\models\ema-011712.pt ..\models\ema-013516.pt
```

### 訓練

新訓練須以 `--init-from` 指定起點權重。於 `sim` 下執行：

```powershell
..\prototype\.rl-cuda-venv\Scripts\python.exe -X utf8 train_ygo.py --name demo --device cuda --init-from ..\models\ema-013516.pt
```

存檔、驗證結果、`status.json` 與 `launch.json`（完整啟動參數）均寫入 `sim\runs\<run>\`；於該資料夾建立 `pause.request` 或 `stop.request` 即可暫停或停止。

### 常見問題

- **找不到 vcvars64.bat**：`build.ps1` 與 `build_fast.py` 寫定 Visual Studio 2022 Community 之路徑；使用其他版本時，須修改兩檔中 `vcvars64.bat` 之位置。
- **訓練未使用 C++ 引擎**：修改 `prototype` 之規則檔後規則雜湊即改變，訓練會自動退回 Python 引擎；須重新編譯並執行一致性測試。
- **規則檔版本為 v1.15.0**：遊戲 v1.15.4 修正數項時點規則，惟訓練尚未遷移，故規則檔維持與 C++ 引擎一致之 v1.15.0。
- **缺少人類局面池、概念題庫或 `S-v2.npz`**：上述資料及 `sim\runs\` 之訓練紀錄未納入本 repository，相關功能（人類收尾前局面、概念測驗、搜尋老師之回合評估模型）無法直接執行。

## 10. 相關專案

- [ygo-agent](https://github.com/sbl1996/ygo-agent)：遊戲王之強化學習 AI，本專案之整體做法參考之
- [pybind11](https://github.com/pybind/pybind11)
- [PyTorch](https://github.com/pytorch/pytorch)
