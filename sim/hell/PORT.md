# 舊地獄（hell_v1_9_1）C++ 移植

目的：讓訓練用的舊地獄對局在 C++ Runner 裡跑（目前 Python 版每局 16～30 秒，C++ 預期快數十倍），
大幅提高「對舊地獄」資料的比例。**正式驗證、封存驗收仍用 Python 版舊地獄每步 4 秒，不經過這裡。**

## 範圍（凍結版實際用到的）

| Python（baselines/hell_v1_9_1） | 內容 | C++ |
|---|---|---|
| f191_ai_player.py `Opponent` | value、observe、cost_cards、candidates、unit、project、position、assess、choose_prompt、select（hell 分支） | `src/hell.cpp` `Bot` |
| f191_hell_ai.py | belief_game、model、threat_world、proposals、settle、evaluate、enemy_turn_value、cached_combination、budget_fallback、recipe_rows、search | `src/hell.cpp` |
| f191_combo_book.py | PATTERNS、RESOURCE、condition_met、coverage、reserve_value、commitment、action_adjustment、purposeful_stash、action_token、view_key | `src/hell.cpp` |
| f191_combo_plans.py | recipes、expand | `src/hell.cpp` |
| rl_duel/rollout.py | legacy_action、legacy_legal_choice、replace；episode 的地獄回合簿記 | `src/hell.cpp` |
| knowledge.json | cards、tactics、profiles（hell）、lines（128 條組合） | 執行時讀 JSON（`src/json.hpp`） |

不需要：combo_evidence.py／combo_references.py（凍結版沒有引用）、record_combination（只寫入不被讀取的 memory 欄位）、
理由字串（轉接層只用動作）、非 hell 難度的分支。

## 可重現：虛擬時鐘

凍結版用 `time.perf_counter()` 截斷搜尋，同一局面兩次結果可能不同。參考版（`hell/reference.py`）把 f191_hell_ai 的
time 換成 `VirtualClock(step)`：每讀一次前進 step 秒（ticks*step，不累加誤差），每個地獄 bot 從 0 開始；
C++ 在**完全相同的位置**讀時鐘（hell_ai 只有 5 處：stopped、search 開頭、enemy_turn 的 horizon、0.55 預算檢查、stats）。
`model()` 複製出的 own/enemy 共用同一個時鐘。

校準（`hell/calibrate_clock.py`，第 780 次權重、0.5 秒、8 局 511 次搜尋）：真實地獄每秒讀時鐘約 1,126 次，
step = 0.00089 秒；搜尋讀取次數中位數 175，約 52% 的搜尋用完預算。強度確認：`hell/strength_virtual.py`。

## Python 語意注意

- 例外：assess／project 等可能丟 KeyError、ValueError、TypeError，由呼叫端捕捉；C++ 在相同位置要丟（`at()`／`int()`）。
- 排序：`sorted(key, reverse=True)` 是穩定的（相等時保持原順序）→ `std::stable_sort` 加 `>`。
- `max`/`min` 取第一個極值；`dict` 依插入順序；`dict(a, **k)` 既有鍵保留位置。
- `json.dumps(sort_keys=True)` 只拿來判斷相等（去重、局面鍵），C++ 用 `Value::repr()`。
- 浮點：照 Python 的運算順序（`sum` 從 0 左到右）。
- `random.Random(str)`：SHA-512 種子（pyrandom.hpp `seed_text`）；`randrange(2**63)` → `randbelow64`。

## 唯一刻意的差異

`Opponent.observe` 把 `previous_front` 存成 `list(set)`，順序取決於 Python 每個程序隨機的字串雜湊（PYTHONHASHSEED），
決定「離場的敵方牌」加入 possible_grave 的先後。所以真實的 Python 地獄在這點本來就是隨機的；
C++ 與參考版都改用敵方前場的順序（`reference.install_ordered_observe()`）。

## 驗證（2026-11-07，全部通過）

| 測試 | 內容 | 結果 |
|---|---|---|
| `tests/test_pyrandom.py` | 字串種子、randrange(2**63)、重新播種 | 220 個整數種子＋69 個字串種子一致 |
| `tests/diff_hell_view.py` | 真實對局局面上 candidates（各種 limit）、assess（含例外類別）、project、position、choose_prompt、cost_cards、action_token、action_adjustment、reserve_value、observe 後的 memory | 20 局：5,074 個局面、35,518 份候選、13,964 次評分、195 次強制選擇，0 不一致 |
| `tests/diff_hell.py` | Python／C++ 兩套引擎同種子整局，地獄各自決策 | 30 局、1,712 個地獄決策：動作與時鐘讀取次數全部相同 |
| `tests/diff_runner_hell.py` | C++ Runner 的地獄局 vs `rollout.episode`（貪婪學習方） | 訓練資料逐列相同（含 10／8／6／5 血） |
| `hell/strength_virtual.py` | 虛擬時鐘地獄的強度 | 第 600 次權重固定出手 64/96，真實 0.5 秒地獄同為 64/96、4 秒 63/96 |

## 效能與整合

- 每個地獄決策約 37 毫秒（訓練同時在跑時量測；Python 版約 0.2～0.5 秒），一局地獄思考約 1～6 秒。
  熱點：assess、proposals、settle、snapshot（牌帶完整說明文字）。已把 `known` 索引改為指標（assess 124→53 微秒）。
- `Runner`：`GameSpec.hell`；`set_hell(knowledge, budget, step)`；地獄的回合在 `start()`／`act()` 內、C++ 執行緒上走完。
  收局多回傳 `hell`、`hell_decisions`、`hell_seconds`、`hell_rejected`。
- 訓練器：`--cpp-hell-threads N`（平日晚上 CPU 減半時自動減半）、`--cpp-hell-concurrent`、`--cpp-hell-budget`、`--cpp-hell-step`；
  收集端第二條執行緒、獨立 Runner，打完的局每次更新全部併入，當作舊地獄資料（`--hell-share` 加權）。
- 開發建置：`python build_fast.py build_next`（增量、平行、不鎖住訓練中的 `build/`）；正式：`setup.py`（build.ps1）。
