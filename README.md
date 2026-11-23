# 宣戰 AI 訓練程式

卡牌遊戲「宣戰」的 AI 訓練程式：C++ 規則引擎大量自我對戰、PPO 訓練卡牌注意力網路（含 LSTM 記憶），以及之後的兩段式／互打訓練（往後看的老師、把老師的判斷練進一次推論的網路）。

這個儲存庫只有訓練用的程式。遊戲伺服器、網頁、Android 和打包發布不在這裡。

## 資料夾

| 位置 | 內容 |
|---|---|
| `sim/src/` | C++ 規則引擎、決策介面、批次自我對戰（pybind11 擴充模組 `xz_engine`），以及舊地獄搜尋 AI 的 C++ 移植 |
| `sim/ygo_trainer.py`、`sim/train_ygo.py` | 主訓練（PPO）。`train_ygo.py` 是啟動檔 |
| `sim/tools/` | 訓練周邊與研究工具，包括兩段式／互打訓練：`tactics.py`、`mcts_calibrate.py`、`selfplay_loop.py`、`selfplay_fit.py` |
| `sim/tests/`、`sim/golden/` | C++ 對 Python 的逐步一致性測試和參考對局 |
| `sim/hell/` | 舊地獄移植的校正與強度量測 |
| `sim/legacy/` | 早期（ygo01～ygo03）的啟動腳本，留作紀錄，不能直接執行 |
| `prototype/rl_duel/` | 網路（`network.py`）、PPO、存檔格式、收集器等 |
| `prototype/*.py` | 訓練要用到的 Python 規則引擎（`engine.py`、`cards.py`）與規則式 AI。C++ 引擎是從這裡逐行移植，也拿它當一致性測試的標準答案 |
| `prototype/baselines/hell_v1_9_1/` | 凍結的舊地獄（正式驗證的對手） |
| `prototype/tools/`、`prototype/tests/` | 訓練報告、看守、概念測驗等工具和測試 |
| `models/` | 訓練好的權重（EMA）：`ema-013516.pt`（主訓練暫停時）、`ema-011712.pt`（遊戲裡現在的地獄） |

細節：工具用法見 [`sim/README.md`](sim/README.md)，訓練歷史與每次調整的原因見 [`sim/HISTORY.md`](sim/HISTORY.md)。文件裡的 `<repo>` 指這個儲存庫的根目錄。

## 環境與執行（Windows）

1. Python 環境：`prototype/requirements-rl-cuda.txt`（GPU）或 `requirements-rl.txt`（CPU），建在 `prototype/.rl-cuda-venv`。
2. 編譯 C++ 引擎：需要 Visual Studio 2022（MSVC x64）。執行 `sim/build.ps1`，輸出到 `sim/build/`；要用別的建置資料夾時，設環境變數 `XZ_ENGINE_BUILD`。
3. 訓練：在 `sim/` 執行 `python -X utf8 train_ygo.py --name <run>`。訓練資料、存檔、驗證結果寫在 `sim/runs/<run>/`，這個資料夾不在儲存庫裡。

訓練用到的人類牌譜局面池、概念測驗題庫、各次訓練的存檔和紀錄都沒有放進來。
