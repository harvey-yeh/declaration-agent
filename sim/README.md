# 宣戰高速模擬（sim）

訓練的完整歷史、現況與已確認無效的做法見 [HISTORY.md](HISTORY.md)（接手訓練前先讀）；維運流程見 `prototype/skills/xuanzhan-training/SKILL.md`。本檔記錄 C++ 引擎的設計、量測與逐日工程細節。

目的：用 C++ 重寫遊戲引擎與決策介面，讓「自己對自己／對過去的自己」的訓練局便宜幾十倍，
像 ygo-agent 一樣能大量自我對戰；舊地獄局與正式驗證仍用 `prototype` 的 Python 引擎。

## 不可妥協的條件

- **逐步一致**：C++ 版在同一種子、同一連串選擇下，每個決策點的合法選項（順序與內容）、
  雙方視角快照、`encode_state`／`action_vector` 數值都必須與 Python 版完全相同。
  以 `golden/` 的黃金紀錄逐局比對，任何一處不同就不能啟用。
- **規則版本綁定**：每個 C++ 建置記錄它實作的規則雜湊（`rules_identity.rule_hashes`）。
  訓練時若目前規則雜湊不同，自動退回 Python 引擎，絕不混用。
- **不偷看暗牌**：觀測只來自各自玩家的 `snapshot` 與公開記憶，與 Python 版相同。
- 正式驗證、封存驗收、舊地獄對手一律不經過這裡。

## 量測（2026-11-06，r0031 第 780 次權重，自我對戰 4 局、613 個決策）

| 部分 | 佔時間 |
|---|---|
| 合法選項列舉（card_controls：每個候選 pickle 複製整局再試） | 約 56% |
| 模型推論（每個決定 1 筆、CPU） | 約 15% |
| 引擎本身、卡牌描述、特徵編碼 | 約 25% |

訓練局時間分配（最近 768 局）：舊地獄 65%（每局 17.8 秒，主要是它的搜尋）、教師 15%、過去的自己 11%、自己 8%。

## 階段

0. **準備（不需編譯器）**：本資料夾、量測工具、黃金紀錄產生器 `tools/record_golden.py`。
1. **引擎核心**：`src/engine.*`（Game 狀態、stack、效果、合法性檢查、Python 相容的 MT19937 亂數），
   pybind11 綁定；比對 `golden/` 的快照與合法選項。
2. **決策介面**：catalogue／groups／cost／prompt 選項、PublicMemory、encode_state、action_vector；比對數值。
3. **批次自我對戰**：同時跑 N 局，觀測湊批一次送 GPU；產出與 `rl_duel.rollout.episode` 同格式的
   訓練列（含提示獎懲、勝負潛能、猜牌標籤），用固定策略與 Python 版逐列比對。
4. **接上訓練**：`prototype` 的 rollout 加一個可選後端，只用於 self／historical 對局，規則雜湊不符自動退回。

## 編譯環境

Visual Studio 2022 Community 需加裝「使用 C++ 的桌面開發」工作負載（使用者 2026-11-06 選擇自行安裝），
之後以 pybind11 建置 Python 擴充模組。

## 進度

- 2026-11-06：MSVC 14.37（VS 2022 Community）＋pybind11 可建置擴充模組（`build.ps1`，輸出到 `build/`）。
- 2026-11-06：`src/pyrandom.hpp` 與 CPython random.Random 逐位元一致（`tests/test_pyrandom.py`：220 個種子的 shuffle 與 choice）。
- 黃金紀錄：`golden/v1.10.2/`，200 局隨機策略對局（背景錄製）。
- 2026-11-06：**階段 1 完成**：`src/engine*.cpp`＋`src/controls.cpp`（engine.py＋card_controls.py 逐行移植，動態 Value 型別）。
  `tests/diff_engine.py`：Python DuelEnv 隨機對局，每個引擎指令同步給 C++，每步比對雙方 snapshot、每個決策點比對行動者所有牌的合法控制。
  200 局（種子 7200001 起）約 42,000 個指令 0 處不一致；11 局在截落天機（DJ）把整批牌打入輪迴時停下比對——
  engine.py 以 Python set 的雜湊順序移動（PYTHONHASHSEED 每個程序不同，參考實作本身就不固定），C++ 用卡牌建立順序，牌組相同只是輪迴順序不同。
  踩過的坑：`for (x : v.get(k, []).list())` 會懸空（get 回傳暫存值），一律改用 `get_list()`。
- 2026-11-06：**階段 2 完成**：`src/decision.cpp`（actions.groups／prompt／cost 選項、PublicMemory、encode_state、action_vector、DuelEnv）。
  `tests/diff_decision.py`：兩邊同種子同隨機選擇，每個決策點比對行動者、選項（含內部標記）、context、狀態與每個選項特徵（float32 逐位元）。
  累計 170 局約 2 萬個決策點 0 處不一致（截落天機輪迴順序的局另計）。
- 效能（單核、隨機自我對戰，含引擎＋選項＋特徵）：5.7 → 2.6 ms／決策。做法（結果不變）：
  非出牌類合法性用 dry-run submit（驗證段不改動遊戲、驗證後不會再失敗），出牌驗證先在原局上跑、遇到盲抽／復棺追問才複製（NeedsProbe），
  訓練不需要的介面標籤不產生，發動來源描述延到驗證之後。剩下最大的是 snapshot（每指令雙方各一次，給公開記憶用）。
- 2026-11-06：**階段 3 完成**：`src/runner.cpp`（OpenMP 多執行緒同時推進數百局；Python 每批一次 GPU 推論）。
  `tests/diff_runner.py`：同一權重貪婪出手，C++ 產出的訓練列與 `rl_duel.rollout.episode` 逐列一致（12 局 2,320 列；位置引導分數僅 tanh 末位差 3e-18）。
- 2026-11-06：**階段 4 上線**：`train_ygo.py`，執行中的實驗 `runs/ygo01`（起點 card01 固定量尺最佳的第 660 次權重）。
  每次更新 256 局 C++（約 35% 對過去的自己），背景 4 個程序對舊地獄（每步 0.5 秒，最新權重，非同步收集）；獎勵以勝負為主加 0.05 局面引導，不用提示加減分。
  正式驗證不變（4 秒、96 局、連續 3 次 80% 降血），每 40 次更新一次；固定量尺每 100 次。約 29 秒一次更新、約 4.6 萬局／小時（舊方式約 2,300）。
  報告：`prototype/ai_lab/reporting/focus.json` 的 mode=ygo（舊大輪次設定存在 focus-rounds-card01.json）。停止：`runs/ygo01/stop.request`。
  接續：`python -X utf8 train_ygo.py --name ygo01`（從 latest.pt 續跑）。
- 2026-11-06 晚：`--eval-workers 3`（預設）另開 3 個程序專跑正式驗證／固定量尺／封存驗收（舊地獄 4 秒不變），
  原 4 個程序只跑訓練用舊地獄局，驗證期間不再中斷。C++ 執行緒數 = 總核心×CPU 份額 − 4 − 3。
  驗證與量尺同時到期時排隊（evaluation_queue 存在 progress），不再跳過量尺；啟動時補跑已到期卻沒跑過的量尺。
- 2026-11-07（P0／P1／P2，ygo03 第 683 次更新起；progress 的 recipe_history 有記錄）：
  - 訓練器拆成 `train_ygo.py`（輕量啟動檔：背景程序重新載入主程式時不再載入 CUDA torch 與 C++ 引擎）與 `ygo_trainer.py`。舊單檔版本留在 `runs/ygo03/code-backup-20261107/`。
  - **背景收集**（預設；`--sync` 回舊流程）：C++ 對局在背景執行緒持續進行，學習端每次取最早打完的 256 局；權重每次更新後複製給收集端（平均落後約 0.7 版）。`Runner.collect()` 會釋放已收走的對局（`tests/test_runner_compaction.py`）。
  - **PPO**：`PPO.update_packed`（整批打包一次、統計值留在 GPU、`--amp bf16`），候選注意力改為依候選數分組的 scaled_dot_product_attention（`tests/test_packed_ppo.py` 驗證與原版等價）。實測 4 萬筆：35.1 → 18.7 秒（`tools/bench_ppo.json`）。
  - **舊地獄**：`--baseline-workers-day 8`（平日晚上維持 4）、`--hell-share 0.25 --hell-weight-cap 8`（舊地獄資料在策略梯度加權）；背景程序改用 CPU 版 `.rl-venv`（`--worker-python`，每個約 0.85 GB，原 1.5 GB），驗證程序高於標準優先權。
  - 結果：每次更新約 18 秒（原約 42 秒），GPU 顯存 5.5 → 2.3 GB。
  - P0 診斷 `tools/diag_hell_gap.py`（結果在 `runs/ygo03/diagnostics/`）：第 600 次權重固定出手對 4 秒／0.5 秒地獄 65.6%／66.7%，抽樣 43.8%／44.8%——抽樣少約 22 點，0.5 秒與 4 秒地獄強度相同。
  - 新指標：每次更新記錄價值頭在新對局上的 explained variance（`value_fit`），目前約 0.1～0.25，訓練批次內 value_loss 約 0.10，代表價值頭在記憶批次結果。
  - 第 738 次更新起 decoupled PPO（收集落後的修正，裁切比例回到 0.12）；第 785 次起 P4：entropy 0.01、不再補訓價值頭。
- 2026-11-07：**舊地獄 C++ 移植**（`src/hell_*.cpp`，說明與驗證見 `hell/PORT.md`）：與凍結的 Python 地獄在虛擬時鐘下逐動作相同
  （30 局 1,712 個決策、時鐘讀取次數也相同），強度與真實 0.5 秒地獄相同（64/96 對 64/96）。每個決策約 37 毫秒。
  訓練用的對舊地獄局改由 C++ 跑（`--cpp-hell-threads 8`，取代 8 個 Python 程序）；正式驗證仍用 Python 地獄每步 4 秒。
- 2026-11-07 下午（使用者同意「做 1、2」）：
  - **診斷**：第 800 次更新起停滯（量尺平均約 58～61、驗證約 55～60，相隔百次更新的權重在同一組牌局上 71→49 勝）。
    價值頭在新對局上**過度自信**：預測值標準差 0.7，前四分之一局與勝負幾乎無關，對實際勝負的解釋比例約 −0.16～0.11
    （`tools/critic_probe.py`）；訓練日誌的 value EV 是對「用自己預測回填的回報」算的，偏高。
  - **第 2 項：訓練專用的完整資訊價值網路**（`full_critic.py`，`--critic full`，第 2490 次更新起）：C++ 每筆訓練列另記對手自己的視角
    （`Runner.opponent_states`；`tests/diff_runner_opponent.py` 與 Python 逐位元一致，8 局 1,041 列），價值網路讀策略網路對雙方視角的摘要
    （不回傳梯度、策略網路與輸入不變），從 0 開始、每次更新只擬合 1 輪實際勝負（折扣後），優勢（GAE/UPGO）改用它重算。
    離線重播（`tools/critic_online_sim.py`，1,536 局）：解釋比例約 0.27，原價值頭約 0.11；其中看得到暗牌只多約 0.02，主要改善來自不再死背。
    每次更新多約 5 秒、記憶體多約 2.4 GB。第一版用回填回報當目標效果差（約 0.05），第 2515 次起改用實際勝負。`tests/test_full_critic.py`。
  - 第 2540 次起價值網路改讀**凍結的策略網路副本**的摘要：讀即時網路時，更新後的摘要已透過共用的價值頭記住這批對局的勝負
    （批內 loss 0.14、下一批解釋比例 −0.1）。改後下一批解釋比例約 0.25（原價值頭約 0.10），每次更新多約 2.5 秒。
  - **第 1 項：權重平均**（`tools/average_weights.py`、`tools/paired_eval.py`：同一批 384 局對 C++ 地獄、固定出手、McNemar 成對比較）：
    第 2140～2330 次的 20 份權重平均 245 勝（63.8%），單一權重 203～232 勝（平均 57.4%；對最差者 p=0.0007、對最新者 p=0.047）；
    最近 10 份平均 228 勝。第 2599 次起 `--ema 0.99`（起點為第 2400～2590 次的平均），正式驗證／量尺評 `checkpoints/ema-*.pt`
    （紀錄的 weights 欄位為 ema），訓練、背景對局與過去的自己仍用當下權重；學習率 2e-4 → 1e-4（新價值網路下 KL 中位數 0.016 → 0.057，降後 0.026）。
  - 第 2539 次更新的正式驗證 80/96（83.3%），ygo03 第一次過關（10 血 1/3）。validation-0034 因重啟中斷、沒有結果。
  - 第 3177 次更新：10 血連續 3 次過關（驗證 0043～0045：78、81、80，移動平均權重），降到 9 血。量尺 83/96（第 3246、3318 次）。
  - `rl_duel/training.advance`：驗證失敗時把回報用的連續過關數歸零（之前會停在上一次的數字；過關判定本身一直正確）。
- 2026-11-07 晚（使用者決定）：**訓練改成混合血量，用「敵人加血」**（`--enemy-hp-share 0.3`，第 3349 次更新起）：
  三成訓練對局（自我對戰、過去的自己、C++ 舊地獄）讓敵方起始血量 +1～+(目前血量−4，至少 2)，學習方維持目前這一級的血量；
  其餘七成是正式驗證的條件（敵方 10 血）。正式驗證不變。C++ `DuelEnv`／`Runner.start(opponent_hps=)` 與 Python `DuelEnv(opponent_hp=)`、
  `rollout.episode(case['opponent_hp'])` 新增敵方起始血量（預設 10，原行為不變）；`tests/diff_runner.py` 第 6 個參數可指定，
  敵方 13、15 血共 10 局逐列一致（另 1 局的差異是 Python 參考實作本身隨雜湊種子變動的牌序，固定 PYTHONHASHSEED 後一致）。
  回報的對地獄／過去的自己勝率只算敵方 10 血的對局，加血局另列 `cpp_hell_extra_*`、`versus_extra_*`。
- 2026-11-08：第 4440 次更新 9 血過關（驗證 0071～0073：82、77、77），降到 8 血。
  - 同牌局配對實驗（`ema-004523`，固定出手，C++ 舊地獄，各 96 局）：8 對 10 贏 75.0%、8 對 12 贏 77.1%、6 對 10 贏 56.2%、
    8 對 14 贏 68.8%、4 對 10 贏 44.8%。同樣的血量差，敵人加血幾乎不影響勝率，自己扣血影響很大（McNemar p≤0.0001）：
    血量也是付代價的資源（紅心 2、黑桃 5、黑桃 K 付 2 血；黑桃 4、梅花 4、方塊 Q、紅心 K、方塊 K 付 1 血），舊地獄自己的判斷也看自身血量。
  - 熵在沒有改設定的情況下，從第 4040 次的約 0.45 掉到第 4300 次後約 0.10；量尺沒有變差（80、80、81），但訓練中的抽樣出手變得幾乎等於最佳出手，
    對局決策數約翻倍，量尺對局裡黑桃 5、黑桃 K、釋放領域、無效紅心 J／Q 從每局 0.05～0.18 次變成 0 次。
- 2026-11-08（使用者：「用你推薦的方法直接執行」）：**玩家提示進入訓練**（第 4588 次更新起，舊模組留為 `build/*.pyd.pre-advice`），報酬不變（仍只看勝負）：
  - 引導嘗試（`--guided-tries 0.5`）：提示推薦的下法（對方召喚 9／10 時釋放領域、無效看得到的紅心 J／Q、敵方回合對方有能攻擊的戰靈時打梅花 6、
    黑桃 5／黑桃 K 能收尾時）每局每條規則第一次出現時，一半機率強制去試，由輸贏評價；強制那步的機率仍記策略自己的機率（不做重要性修正，
    否則學不到）。每次更新記錄各規則強制／自發的次數與平均優勢（`guided`）。
  - 決策當下糾正（`--advice-weight 0.05`，2000 次更新內線性減到 0）：提示禁止的選項（召喚梅花 6、對已最強的戰靈加增益、敵方少於兩隻時震場、
    付代價時丟較強的牌）用 `PPO.update_packed` 的 advice 損失壓低機率（與 `PPO.update` 參數更新一致，差 1e-6）。
  - 熵下限（`--entropy-floor 0.2`）：熵低於 0.2 時探索獎勵每次最多乘 exp(0.03×差距比例)，上限 0.05，回到 0.2 以上就降回 0.01。
  - C++ 移植：`src/advice.cpp`（`tips.before`／`advise`／`recommend` 的移植），`Runner.advice`、`Runner.act(forced=)`、`batch()` 的
    `recommend_*`／`follow`、`collect()` 的 `avoid`／`recommend_*`／`forced`／`rules`。`tests/diff_advice.py`：64 局 8,064 個決策
    與 Python 參考實作完全一致（禁止選項、推薦下法、對方召喚 9／10 的判斷），強制嘗試的記帳正確；`tests/test_guided.py`：抽樣遮罩、強制機率、
    advice 損失、熵下限與糾正權重的排程。
- 2026-11-08：**報告看得出版本差異**（`prototype/tools/training_report.py`，使用者要求）：每張依更新次數畫的圖都有版本虛線（編號＝第幾次設定變更，
  滑鼠移上去看內容）；「這一版和上一版的差異」表（上一版取最後 150 次更新）；玩家提示各規則的判決（強制／自己選的平均優勢、±2 標準誤）、
  禁止下法被選的比例、探索獎勵係數圖；設定區的版本紀錄。版本名稱寫在 `ai_lab/reporting/focus.json` 的 `versions`（每次改設定要補一筆）；
  訓練器下次重啟起也會把每次變更的項目寫進 `status.json` 的 `recipe_history[].changes`。
- 2026-11-08 晚（使用者：「拿掉jq但再加上其他已有的」，第 4702 次更新起）：強制嘗試不再包含「無效紅心 J／Q」（強制 11,292 次，平均優勢 −0.15，
  ±2 標準誤 −0.16～−0.13；模型自己選的仍記錄），改加提示裡原有的兩條：梅花 5 震場能一次清掉兩隻以上時（規則 6），
  把偷來的戰靈（黑桃 4／梅花 4）拿去當祭品或素材（規則 7）。`--guided-rules` 選哪些規則可以強制（C++ `Runner.offer_rules`）。
  `tests/diff_advice.py`：64 局 8,064 個決策一致（新規則：偷來的戰靈 17 次、震場 14 次），遮掉的規則不會被強制；舊模組留為 `build/*.pyd.pre-rules`。
- 2026-11-08 晚（使用者：「做1,2,5，還有一個概念是牌力累積，不要有牌就打」，第 4782 次更新起；概念出自使用者 11-05 的打法說明）：
  - 先量（第 4730 次移動平均，自我對戰 48 局 10 對 10）：難開的牌（SK S5 C5 CK S3 C3 HA DA）每人每局蓋 3.5 次，SK／S5／C5 蓋了卻從沒打出；
    無效每局 0.31 次全打在其他牌，HJ、HQ 各出現約 0.7 次卻從沒被無效；第 2 回合起手牌約 3 張；黑二每局 1.26 次。
  - 禁止規則加「蓋難開的牌」（`tips.HARD_TO_OPEN`，同一個逐漸減弱的糾正）；推薦規則 8 `counter`（對方的 HJ／HQ 在連鎖上時用 H2／紅 K 無效）、
    9 `hold`（自己的回合、場上有戰靈、已經沒有攻擊選項、手上還有牌可出時，結束回合留牌）。原規則 2 只剩無效場上的 HJ／HQ（不強制）。
  - 正式驗證與量尺的每局紀錄新增計數：`sets`／`sets_hard`、`black_twos`、`negations_counter`、`own_turns`／`hand_at_turn_start`；
    報告新增「概念對照表」。`tests/diff_advice.py` 64 局 8,064 個決策一致（對牌 22 次、留牌 1,231 次）。舊模組留為 `build/*.pyd.pre-concepts`。
- 2026-11-08 晚（使用者選「第一種」，第 4837 次更新起）：`hold` 改成每個回合第一次碰到時擲骰（`--per-turn-rules hold --rule-rates hold=0.15`；
  C++ `Runner.per_turn_rules`，`batch()['turn_keys']`）。同時修兩件事：
  - 熵調節放緩（`--entropy-max 0.02 --entropy-rate 0.01`）：探索獎勵在熵低於 0.2 時升到 0.031，熵隨後衝到 0.29；同牌局配對評估（8 對 10、C++ 舊地獄、
    192 局，`runs/ygo03/diagnostics/paired-tips-hp8.json`）：ema-004588 74.5%、ema-004700 76.6%、ema-004782 67.7%（對 4700：p = 0.03）。
  - `PPO.update_packed`：KL 與 lag_kl 統計不含強制的步（它們的抽樣機率可到 e^-120，統計值曾到 1e30 甚至 inf）；比值的對數上限 20，避免 float32 溢位讓更新變 NaN
    （超出裁切的列梯度本來就是 0）；`tests/test_guided.py` 5b。舊模組留為 `build/*.pyd.pre-perturn`。
- 2026-11-08 22:44（使用者「123都做」，第 5016 次更新起）：同牌局評估 ema-004980 只有 64.1%（對 4588：p = 0.02，對 4700：p = 0.005），驗證 0087（u5000）54/96。
  用 `tools/rollback_weights.py runs/ygo03 runs/ygo03/checkpoints/ema-004700.pt` 把 latest.pt 的策略權重與 ema.pt 換成 ema-004700（更新次數、進度、Adam 狀態、
  critic.pt 保留；備份 `runs/ygo03/diagnostics/pre-rollback-u005016-*.pt`，紀錄 `rollback-u005016.json`）；`counter` 拿出 `--guided-rules`
  （強制優勢 −0.05 → −0.08 → −0.10，對舊地獄 −0.19，模型自己從不選）。
- 2026-11-09 07:45（第 5236 次更新起）：
  - 梅花 6 改用鼓勵（使用者「梅花6用鼓勵的方式讓他使用禁攻效果」）：`tips.bad_plan` 與 `src/advice.cpp` 拿掉「召喚 C6」（同局機率檢查：能打 C6 時打它的機率
    u4588 0.995 → 4700 0.86 → 4782 0.10 → 4980 0.000，與召喚機率一起歸零）；新增 `--encourage-rules club_six --encourage-weight 0.05 --encourage-fade 2000`：
    行列帶 `recommend`（每個推薦選項與規則），`PPO.update_packed` 加 −log P(鼓勵的選項)（log-sum-exp，機率趨近 0 也有梯度），報告 encourage_loss／encouraged_mass。
    `build_advice5`（舊模組 `build/*.pyd.pre-encourage`），`tests/diff_advice.py` 64 局 8,064 決策一致，`tests/test_guided.py` 新增 5c 與鼓勵權重排程；
    第 4 項門檻改為相對值（每次對局重新抽樣，float32 加總順序就有 2.6e-5～1.1e-4 的差，參數移動 1.4e-2～1.8e-2）。
  - 使用者選「停掉強制嘗試並退回 4700」：第一次退回後又退步（驗證 70、71、70，u5200 49/96；對過去的自己 0.46 → 0.32、對 C++ 舊地獄 0.58 → 0.40，
    每局行數 330 → 135）。懷疑強制的步在對局中間、沒有離策略修正，帶偏整局的優勢。`--guided-tries 0`（不再有 `--per-turn-rules`／`--rule-rates`），
    權重再退回 ema-004700（`diagnostics/rollback-u005236.json`）；禁止（難開的牌不蓋等）與鼓勵照舊。
- 2026-11-11（ygo04-rules1120，v1.12.1，第 8027 次更新起）：
  - 概念測驗在鼓勵歸零（u7236）後約 150 次更新內四題收尾全失（8/11 → 2/11；8 血驗證黑桃 5 每局 0.22 → 0.05），正式勝率未降。使用者決定鼓勵固定不遞減：
    `--encourage-weight 0.02 --encourage-fade 0`（`Trainer.encourage_weight`：fade 0 = 常數；`tests/test_guided.py` 第 6 項加檢查）。`launch.json` 同步改，`resume-history/` 留紀錄。
  - 70 局舊人類牌譜在 v1.12.1 下逐步重播全部於前 20 步內 Snapshot mismatch（v1.12.0 改起手抽牌／窗口順序），pool-v3 與人類概念題無法重建。
    概念測驗改用合成 6 題：`tools/concept_exam.py build --synthetic-only`（`ai_lab/concepts/suite-v2-synthetic.private.json.gz`），觀察器改指這份題庫。
  - `midgame_ppo.py` 參數化：`prepare --source/--pool/--suite/--stage/--share/--arms-prefix/--seed-offset`，plan 記錄 C++ 模組與題庫雜湊，`run` 拒絕其他模組；
    `tests/test_midgame.py`、`tools/rehearse_midgame_mix.py` 讀 `XZ_ENGINE_BUILD`（與 `CONCEPT_SUITE`）；在 `build_rules1121` 上一致性測試通過（323＋200 個決策）。
    `tests/test_midgame_ppo.py` 的 trace 測試改配合新模組（失敗／未完成的局一律帶 trace）。第一次 A/B（ppo-ab-01）結果：A 69、B 66／96，p=0.58。中盤課程等新規則牌譜累積（目前 1 局）。
- 2026-11-12 輸局歸因工具 `tools/loss_attribution.py`（使用者「好開始執行」）：第一階段在 Python 引擎用模型（argmax）對 Python 舊地獄（每步 0.5 秒）
  打標準開局，記錄每個己方決策的盤面（引擎狀態＋雙方公開記憶）、合法選項、價值估計；第二階段對輸局依「估計勝率掉幅」挑前幾步，每個合法選項在
  `rl_duel.midgame.sample_position` 重抽暗牌的多個世界上各打一次（選項在 Python 引擎套用，之後 C++ 引擎用同一模型對 C++ 舊地獄打完），比勝率。
  不訓練、不晉級。輸出 `diagnostics/loss-attribution/<ema>-hp8/`（games／attribution／summary.md）。用途：找轉折點做中盤課程起點與概念題，
  並決定要不要對驗證過的好棋加鼓勵。
- 2026-11-12 學習訊號的隔離對照（使用者「第 1 點做隔離對照試驗，確認有效再進主訓練」；8 血階段約 2000 次更新沒有變強）：
  - 第一階段 `tools/critic_study.py`（離線，1792 局新對局，第 9747 次更新；`diagnostics/critic-study/20261112/study.md`）：
    加大／加深估計網路、多練幾遍、重用舊批次都沒有幫助（多練反而過擬合），重新凍結編碼器只多約 0.02；
    現行完整資訊估計的解釋變異約 0.22，練到收斂的上限相同——低分主要來自勝負本身難預測（開局 0.01、終局 0.59），估計值校準良好。
    lambda 0.99 → 0.95 讓優勢的變異降為約 1/3.6（含 UPGO 約 1/2.6）。
    對舊地獄的局，共用估計平均低估結果 0.27～0.44：自我對戰裡血少的一方常輸，對舊地獄同樣局面卻常贏，估計網路分不出對手；
    單一旗標輸入五批內學不動，給舊地獄局獨立的估計網路（從共用的複製）一批內把偏差降到約 0.05、保留局 MSE 0.73 → 0.55。
  - `ygo_trainer.py --critic-hell separate`（預設 shared；`full_critic.CriticStep(separate=...)`）：舊地獄局的列由獨立的完整資訊估計網路評分與擬合，
    存在 critic.pt 的 `hell_model`／`hell_optimizer`；只在使用時寫進 recipe。`tests/test_full_critic.py` 第 6 段。主訓練未啟用。
  - 第二階段 `critic_ab.py`（`prepare`／`start`／`run`／`status`／`stop`）：兩組從主訓練同一代快照（策略、Adam、EMA、估計網路、過去自己）出發，
    每次更新打完全相同的 256＋64（舊地獄）局標準開局（同步收集），只差 `overrides`（`args`、`gae_lambda`、`critic_file`）；每 50 次更新兩組的 EMA
    各打同一批 800 局對 C++ 舊地獄（固定出手、虛擬時鐘，McNemar 成對比較），最後另以 4 秒預算打 400 局。分段輪流、低優先權、GPU 35%、RAM 低於 8 GiB 暫停；
    平日晚上（CPU 限制）與主訓練被使用者暫停時自動等待（config.json 的 `run_in_evenings` 可改）。不晉級、不動主訓練。
    ab01（`diagnostics/critic-ab/ab01`，arms `runs/critic-ab01-A/B`，自第 9797 次更新）：A 現行；B lambda 0.95＋舊地獄獨立估計網路，各 200 次更新。
    起點評估 610/800。2026-11-12 17:13 使用者「暫停主訓練跑」：主訓練以 pause.request 停在第 9839 次更新（無進行中的驗證；`user-pause.json`，
    要使用者明說才重啟），試驗的 config.json 設 `run_while_main_paused`、`run_in_evenings`、`threads` 18（晚上自動減半，主訓練停著所以仍在 50% 內）。
    收集改成一個主執行器（4/9 執行緒）＋數個各 2 執行緒的舊地獄執行器並行：同一個執行器裡每一步都要等最慢的舊地獄搜尋
    （單一執行器 155 秒／次）；主執行器拆兩個反而變慢（每次推論呼叫固定約 40 毫秒，呼叫數加倍塞滿唯一的 Python 執行緒）。
    現在每次更新約 130 秒（共用機器時 320～390 秒），瓶頸是單一 Python 執行緒；update 檔的 `timing` 有分項。
    **ab01 結果（2026-11-13 10:00）：沒有證實有效，不放進主訓練。** 固定出手對 0.5 秒舊地獄（800 局，成對）：起點 610；第 50／100／150／200 次
    A 614／614／608／595、B 634／612／631／620（第 200 次 A 獨贏 100、B 獨贏 125，p=0.11）；對 4 秒（虛擬時鐘）舊地獄 400 局 A 327、B 313（p=0.21）。
    訓練中對舊地獄標準局 A 71.8%、B 74.0%（各 8,996 局），但 B 的熵較低（0.21 對 0.226），取樣勝率較高不代表固定出手較強。
    機制照設計運作：舊地獄列的估計偏差 A 約 +0.32、B 約 0，PPO 的 value_loss 0.15 → 0.06。兩組都沒有比起點強，
    所以優勢的雜訊與這個偏差不是 8 血階段停滯的主因。結論寫在資料夾的 `conclusion.txt`（報告會顯示）。主訓練仍暫停在第 9839 次更新，等使用者決定。
  - 報告：`training_report.py` 的「輸局檢討」「對照試驗」兩段（白話），刪除「對舊地獄（訓練預算 0.5 秒）的累計戰績」。
- 2026-11-13 LSTM 記憶（使用者「加上LSTM」；ygo-agent 的作法）：
  - `rl_duel/network.py` `CardNet(memory=N)`：決策摘要（summary）經 `nn.LSTMCell(width, N)`，讀出 `recall`（N→width，**零初始化**）加回摘要，
    再進候選 logits 與價值頭；特徵網路、候選注意力、`features()`（完整資訊估計網路用）維持無狀態。LSTM 在 bf16 autocast 下強制 float32。
    `forward(..., memory=(h,c))` 回傳 `(logits, values, (h',c'))`；訓練序列用 `forward(..., memory=(h0,c0), lengths=[...])`（`sequence()` 逐步跑）。
    無狀態 checkpoint 載入記憶網路：`checkpoint.ADDED_HEADS` 允許缺 `lstm.`／`recall.`；`ygo_trainer.with_memory(checkpoint, N)` 轉換，
    因讀出為零，起手與原模型**完全相同**（不用蒸餾）。config 多一個 `memory` 鍵（無狀態網路的 config 不變）。
  - `ygo_trainer.MemoryBank`：以 `(network, seed, actor)` 保存各局各座位的 (h,c)（C++ `batch()` 新增 `seeds`，slot id 在 collect 後會變）；
    `infer_batch(..., bank=)` 取用／存回，並為網路 0 記錄每個決策**之前**的記憶；`bank.finish(runner.collect())` 把 `seat['memories']` 交給
    `game_trajectories` → `row['memory']`、`row['first']`。無狀態網路不佔項目；混合（記憶學習者對無狀態過去自己）可行。
    已接：`Collector.loop`／`hell_loop`、同步 `Trainer.update`、`critic_ab.collect`、`tools/paired_eval.play`。
    **未接**（記憶模型會直接拒絕執行，不會默默當成零記憶）：`cpp_eval_worker.py`（正式驗證）、概念測驗、`loss_attribution`、`midgame_ppo`、網站。
  - `rl_duel/ppo.py`：`PackedRows(rows, segment)` 於 `row['first']` 與每 `segment` 個決策切段；`minibatches()`／`minibatch_segments()`
    以段為單位抽小批次，`memory`=(h0,c0) 為段首記憶（取樣時的網路所存，R2D2 式 stored state、不 burn-in）；`update_packed`／`proximal_logp`
    走 `forward_minibatch`。`--memory-segment`（預設 32）。缺記憶的列：`Trainer.learn` 丟掉並印出數量。
  - 引擎：`src/bind_engine.cpp` `batch()` 多 `seeds`；建到 `build_lstm`（`build_fast.py build_lstm`，v1.12.2）；`diff_runner.py` 4 局一致、
    `test_runner_compaction.py` 通過（`diff_runner_hell.py` 參數格式已過時，未跑）。`tests/test_memory.py` 全過（零讀出等價、記錄可重放、
    序列前向＝逐步前向、PPO 更新會動 LSTM 權重、拒絕無記憶列、混合網路、舊地獄局）。
  - 對照：`critic_ab.py` overrides `{"model": {"memory": 512}}` 把該組的 latest.pt／ema.pt 轉成記憶網路（Adam 狀態補齊）；`--build build_lstm`。
    小規模試跑抓到兩個問題並修正：完整資訊估計網路的凍結編碼器以 `restore` 載入（舊存檔沒有 LSTM 權重）；評估用的 `MemoryBank(record=False)`
    只帶記憶不記錄。**ab02**（2026-11-13 11:34 起，`diagnostics/critic-ab/ab02`，自第 9839 次更新，seed offset 1000）：A 無狀態 vs B memory 512，
    各 200 次更新；config 同 ab01（主訓練暫停中照跑、晚上執行緒減半）。**11:40 使用者改為「LSTM 直接接入主訓練並恢復」，ab02 停止。**
  - 接入主訓練前補齊的支援（都以「記憶模型沒有記憶就拒絕執行」為原則）：
    `cpp_eval_worker.Greedy` 以 (seed, actor) 各自保存 GPU 與 CPU 參考模型的 (h,c)（`finish()` 清掉）；
    `CardNet` 單局循序模式 `begin_session()`／`act()` 推進、`distribution()` 只讀（搜尋式探測不推進）；`rollout.episode` 每個座位一份 session；
    `tools/concept_exam.py` 記憶模型用 `distribution(advance=True)`，每題 `begin_session()`，並改用 checkpoint 所屬 run 的規則快照
    （`XUANZHAN_RULES_DIR`）與 `rl_duel.midgame_pool.active_rule_hashes()`——因為 2026-11-13 11:04 起線上 engine.py 已經和 v1.12.2 快照不同
    （另一個代理修測試者回報；主訓練仍用快照），`MidgamePool` 也改成比對作用中的規則，否則人類中盤課程會拒絕啟動。
    `tools/add_memory_to_run.py`：暫停中的 run 就地轉成記憶網路（備份 `diagnostics/pre-memory-u*-{latest,ema}.pt`、寫 `memory-added-u*.json`）；
    `--clone` 先做乾跑（`runs/ygo04-memdry`：非同步收集、舊地獄執行緒、人類中盤課程、完整資訊估計網路）。
    12:04 主訓練以記憶模型恢復；第一次驗證（第 9840 次，流程確認）75/96，第 9880 次 72/96。
- 2026-11-13 人類回合計畫 vs 模型 `tools/turn_plan_eval.py`（使用者「按照建議執行」：比較單位從一步提升到一個回合）：
  對每個人類回合，在人類該回合第一個自由決策（起手抽牌後，手牌已知）的局面重抽對手暗牌與雙方牌庫 `--worlds` 次；
  人類計畫＝牌譜裡該回合的動作在 Python 引擎逐一執行（回應窗口一律「不插入」，因為牌譜裡窗口是倒數結束、不是動作；
  對手在窗口內的反應用 Python 舊地獄 `--budget` 秒；動作不再合法就停，模型接手），之後與「模型從回合開頭自己打」都交給 C++ 舊地獄打完，
  差距＝人類計畫勝率－模型勝率。輸出 `diagnostics/turn-plan/<日期>/summary.md`（只有 token，沒有暗牌）。
  注意：**規則快照必須先於 prototype 進 sys.path 並先 import engine／cards／card_controls**（ygo_trainer 會把 prototype 插到最前面；線上 engine.py 自
  11-13 11:04 起已與 v1.12.2 不同，否則重播全部對不上）；`loss_attribution.py` 同樣修正。`--list` 只重播不評估：31 局中 30 局可重播（1 局牌譜本身在第 21 幀對不上）。
  結果（`diagnostics/turn-plan/20261113/conclusion.md`，u9950）：276 回合×12 世界，人類計畫 0.879 對模型 0.868，z=1.25，沒差別；七條人類主線沒有一條通過，
  不做鼓勵規則。唯一模型全輸的回合 caa2454fa9c4 R34（多卡斬殺）做成概念考題。
  11-13 晚上加 `--only a,b,c`（多個 id 前綴）、`--mode multi`（人對人牌譜，`--seats 0,1` 兩個座位都當「人類」評估；`sample_position` 與 C++ `start_positions`
  本來就支援座位 1）、`--opponent hell|model`（另一座位由 C++／Python 舊地獄或模型自己擔任；model 時 C++ 端 network 1 也是同一個模型、記憶從零，
  Python 端回合內窗口用 `model.distribution(advance=True)`）。multi 輸出檔名含 `-s<座位>`，summary 多「座位」欄與每座位平均。
  結果（u10350）：新 6 局人對地獄（`20261113b-new`）50 回合 0.838 對 0.832；人對人 4 局兩座位 78 回合（`20261113c-multi-model` 對手＝模型 0.497 對 0.515、
  `20261113d-multi-hell` 對手＝舊地獄 0.785 對 0.792），對模型時差距最大的兩回合換舊地獄就消失 → 三輪都沒差別，沒有新考題候選。
- 2026-11-13 概念考題題庫 v4（使用者「導入適合的概念考題」）：`prototype/tools/build_compound_suite.py` 加 `--rules <run>/rules/<hash>`（先於 import 把規則快照
  放進 sys.path，並把 `replay_journal.rule_hashes` 指到快照，否則牌譜重播會報「Private journal rules differ」）與 `--human-cases <json>`
  （`[{source, name, title, start_frame|frame}]`，start_frame＝turn_plan_eval 的回合起始幀，取其後人類第一個動作的 before 狀態）。
  稽核改用 `prototype/tools/audit_under_rules.py --rules ... --output ai_lab/human-strategy-review/20261113-rules1122`（快照下 v1.12.2 通過 39 局）。
  `rl_duel/compound_cases.ReferencePolicy`：自己的攻擊還在堆疊上且下一步沒有 frame_base 時先 pass 讓它結算（否則形之重組＋合體會把攻擊中的戰靈當素材，
  少 1 點傷害，人類參考線驗證不過）。保留名單 `ai_lab/human/current-rules-20261113-concept-v4/source-plan.json`（batch02 不變＋ea80578c558d=concept，
  是看過模型結果後選的診斷題，不是 holdout）。
- 2026-11-14 概念考題框架擴充＋題庫 v5 候選（使用者「把你的建議都執行」的「回饋到訓練 1」；**尚未啟用**，`ai_lab/concepts/config.json` 仍指向 v4，
  等各題的實測勝率查核後才決定最終組成）：
  - `rl_duel/concepts.py` 新目標 `keep_card`／`board_target`（`board_passed`、`board_stop`）：題目帶 `board={own_front:[牌碼…], own_grave_absent:[…],
    enemy_front_absent:[…], enemy_hp_max:n, own_hp_min:n}` 與 `stop=stack_settled|enemy_turn_ended|own_turn_ended`，只看停止點的公開盤面，
    不要求固定走法；直接獲勝也算通過。`keep_card` 必須有 `own_front`。舊目標與舊題庫的判定不變。
  - 題目可從**敵方回合的反應窗口**起手（world 帶未結算的堆疊，`run_case` 本來就支援；`defense_C6` 即是），也可以由牌譜的**座位 1** 當考生（`actor=1`）。
  - `tools/build_compound_suite.py --human-cases` 每題可加 `seat`、`goal`、`board`、`stop`、`until_frame`（參考線錄到哪一幀）、`opponent`、
    `reference_steps`（明寫的參考解，用在「比人類實際下法更好的答案」）；同一局可出多題；人類的選牌提示（choose）記成上一步的 `prompt_codes`；
    `--cases a,b` 只建其中幾題。`compound_cases.matches` 認得 `sacrifice_base`／`new_monster_base`（棺典復降），`ReferencePolicy` 的提示選牌改認 `pick_prompt`。
  - 候選題（`ai_lab/human/current-rules-20261114-concept-v5/human-cases.json`，來源 0116d1b3208d＝牌譜 3d1ca561e5c4、0f31ef387dd8＝牌譜 22607b047613，
    兩局都列為 concept、不進中盤池）：`human_borrow_sacrifice_exit`、`human_counter_reflect_keep`（座位 1）、`human_coffin_keep_high`（座位 1、敵方回合）、
    `human_c6_keep_monster`（敵方回合）、`human_mirror_resummon_rebuild`。稽核 `ai_lab/human-strategy-review/20261114-rules1122`（快照下通過 41 局）。
    候選題庫 `ai_lab/concepts/suite-v5-rules1122-human.private.json.gz`（v4 的 15 題＋5 題，14 條參考解全部驗證通過；v4 的 15 題與 v4 題庫只差時間戳與集合順序）。
    第 10370 次 EMA 基準 12/20：新題通過 `human_c6_keep_monster`、`human_counter_reflect_keep`，其餘三題未過。測試 `tests/test_board_goals.py`。
  - 只建部分題目（題庫不可覆寫，換新檔名）：`.rl-venv\Scripts\python.exe -X utf8 tools\build_compound_suite.py --rules <run>\rules\4374e314ffd47f1a
    --audit ai_lab\human-strategy-review\20261114-rules1122\audit.json --directory <repo>\牌譜 --plan ai_lab\human\current-rules-20261114-concept-v5\source-plan.json
    --human-cases ai_lab\human\current-rules-20261114-concept-v5\human-cases.json --cases human_reshape_fusion_lethal_4,<要保留的題名…> --output ai_lab\concepts\<新檔名>.private.json.gz`
    （`--cases` 要包含 v4 的 `human_reshape_fusion_lethal_4`，否則會少掉那一題）。
- 2026-11-14（使用者「把你的建議都執行」）**任一步的實測勝率**：`tools/position_eval.py`（`Evaluator` 把 turn_plan_eval 的機制抽成可重用的類別；
  每個位置的各條線**共用同一批重抽世界**，結果附成對符號檢定）。
  - `measure --game <id 或檔名前綴> --frame <步數-1> --seat <0|1> [--actual turn|window|next|auto] [--alt-file x.json] [--worlds 24]`：
    模型從該步接手的勝率；`--actual` 加上「照原局」那條線；`--alt-file` 加上改走法（JSON 動作或動作列表，可用牌碼寫：`base`、`sacrifice_base`、
    `new_monster_base`、`target_base`、`frame_base`，沒寫的代價／選牌由模型補）。`options` 列出該步的合法走法，`show` 列出一段牌譜事件。
  - `reactions --mode multi|solo|both`：**敵方回合反應版比較**。掃描每個人類可以反制的窗口（待結算的對方動作），人類的應對（或放過）對模型自己的選擇
    （「開始操作」只是暫停計時，會追到模型真正的答案）；相同就跳過，不同才把兩條線打完；同一回合裡模型想出同一張牌、人類持續放過的重複分歧只打第一個
    （`--every` 全打）。放過那條線會在 Python 裡把窗口走到關閉才交給 C++，模型不能對同一個窗口再答一次。結果 `diagnostics/reactions/<日期>-<模式>`。
  - `tools/replay_review.py --game <id> [--worlds 12] [--notes]`：**一個指令的整局實測檢討**：每個回合起點（照原局這回合 vs 模型）＋每個分歧的反應窗口，
    輸出 `diagnostics/replay-review/<id>/review.{json,md,html}`（圖上細線＝回放畫面的估計、圓點＝實測）；`--notes` 把達門檻（差 ≥25 個百分點且 p≤0.1）的
    結論寫成該牌譜的回合註解（作者「系統實測」，編輯識別存 `prototype/data/review_editor.key`，重跑會更新自己的註解）。
  - **題庫 v5 的收錄查核**（`diagnostics/exam-vetting/20261114`，各 48 個成對世界、對手＝模型、u10370）：奇策封鎖反制聖反 37/48 對放過 18/48（收錄）；
    棺典復降祭 H8 40/48 對原局祭 C10 34/48（p=0.07，收錄）；偃息旗鼓 20/48 對放過 14/48（p=0.07，收錄）；惑心接神恩 23/48 對模型 24/48、
    鏡像後反覆特召 29/48 對 29/48（都沒有比模型好，不收錄）。正式題庫 `ai_lab/concepts/suite-v5-rules1122-human-vetted.private.json.gz`（18 題，
    sha256 7071a899…；`suite-v5-rules1122-human` 是 20 題的候選檔，沒有被引用），看守設定 2026-11-14 05:10 起指向它（命名空間 `rules1122-human-v5`），
    u10400 為 11/18。`human-cases.json` 每題多了 `vetting` 欄記錄收錄依據。
  - 遊戲端（尚未發行，見「文件/版本說明/牌譜分析改進說明.md」）：`prototype/replay_measure.py` 讓主機的回放畫面呼叫 `position_eval.py measure|options`
    （另一個低優先程序，一次一個；外網與打包版沒有訓練環境時自動隱藏）。
  - **分析專用估計頭 replay-value-v2**（`tools/fit_replay_value.py collect|fit|export`，`diagnostics/replay-value-v2/20261114/summary.md`）：
    第 9839 次、加記憶前 EMA 的主幹凍結，用 3,800 局新對局（3,000 自我對戰＋800 對 C++ 舊地獄）的**實際勝負**擬合單方視角與雙方視角兩個頭並做 Platt 校準
    （整局分組；人類牌譜只驗證）。保留局 Brier 0.224→0.203／0.196；人對人 5 局實際勝負沒有變準（0.237）；與重抽實測的相關 0.58→0.69／0.72；
    單步跳動 >0.2 每局 8.5→2.0／1.2 次。`prototype/neural_policy.py`：`replay_version`、`replay_summary`、`replay_from_summaries`、`replay_estimates`；
    `prototype/replay_analysis.py` 協定 `replay-value-v2`（有 v2 檔就用，否則退回 v1；每一步都算、`low`＝驗證 AUC<0.60 的四分之一段、`full`＝雙方視角合併）。
    估計頭仍不知道對手是誰（對舊地獄低估 0.2～0.3）；`shards/`（約 1.2 GB）可刪。

## 2026-11-14：優勢估計改用策略網路自己的估計；KL 極端值診斷

- **主訓練自第 10,988 次更新起 `--critic own`**（使用者：「優勢估計直接改成用最強的估計器」）。加入 LSTM 記憶後，策略網路自己的勝負估計
  對新對局勝負的解釋比例高於建在加記憶前凍結特徵上的完整資訊估計網路（第 10,800～10,950 次平均 0.28 對 0.235）。
  `launch.json` 只改這一項並拿掉 `--critic-*` 參數；原檔是 `launch-before-own-critic-u010988.json`，最後的估計網路在
  `diagnostics/pre-own-critic-u010988-critic.pt`。`critic.pt` 自此不再更新：要改回 `--critic full`，先決定是沿用那份舊估計網路還是重新開始
  （`--critic-init fresh`），不要直接讓訓練讀到過期的 `critic.pt` 而不自知。換了之後每次更新約 50 秒（原本約 65 秒），
  紀錄不再有 `full_critic` 欄位，日誌的 `value EV` 仍是取樣時的估計對 lambda 回報。
- **`tools/kl_spike_probe.py`**（唯讀）：複製主訓練的 `latest.pt`（與 `--lag N` 時 N 次更新前的 actor），照收集器的方式打新對局，
  比較「同一份權重下學習端的重算」與取樣時的對數機率，並在副本上重演 PPO 更新、記錄每個樣本的最大 log ratio，
  列出最不穩定的樣本（出的牌、對象、第幾步、候選數）。`--critic full` 的訓練還會順便比較兩個估計器。
- **KL 統計量（`rl_duel/ppo.py` `update_packed`，使用者「按照你的建議做」）**：decoupled 更新裡，重要性權重（proximal／sampling）低於
  `PPO.KL_MIN_IMPORTANCE`（0.1）的樣本照舊進目標函數（權重就是那個很小的重要性，再經裁剪），但像強制嘗試一樣不計入 `approx_kl`；
  另外記錄 `approx_kl_median`（小批次中位數）與 `kl_rows_excluded`。只改統計量，不改學習：`prototype/tests/test_ppo_kl_stats.py`
  驗證門檻開關前後權重逐位元相同。主訓練在 u11,0xx 重啟後生效。`diagnostics/kl-spikes/rerun-at-u11500.ps1`（已啟動、獨立程序）
  會在第 11,500 次更新後自動重跑 `kl_spike_probe.py --lag 3`，輸出到 `diagnostics/kl-spikes/20261114-after-own-critic`。
  2026-11-14 的結果在 `runs/ygo04-rules1120/diagnostics/kl-spikes/20261114/conclusion.md`：報告的 KL 極端值是單一樣本撞到
  log ratio 上限 20（一個樣本約讓整次更新的平均多 3,900），來源是取樣落後一到數次更新的樣本中，機率在相鄰更新之間大幅擺動的
  少數決策，集中在打黑桃 5、黑桃 K 與攻擊；同權重重算與取樣一致，不是記憶分段的錯誤。

- 2026-11-15（使用者「跟上主訓練」「直接開始繼續訓練」）：**C++ 引擎同步到 v1.15.0 規則，主訓練在第 11,071 次更新換規則快照**。
  - 範圍不只當天的五項裁定（反制鏈後攻擊時點重開、直攻中止不耗攻擊權、虛擬卷軸當回合可放棄、籠統指定、天降奇兵展示後場），還有
    v1.13.0 之後所有 engine.py／cards.py／card_controls.py 的差異（29＋3＋3 處）：域出場獨立結算（`domain_entry`）、主動離場預選炸牌、
    `response_signature`／`completed_response`（操作同意只對當時盤面有效；`src/pyjson.hpp` 逐位元重現 `json.dumps(sort_keys=True)`，
    `src/sha256.hpp`，所以從 Python 狀態載入的同意雜湊也能驗證）、`timer()` 對已標記直接結算但同意失效的效果重開窗口、空開限制、
    神恩獻祭暗素材、我方／敵方標示、`release_domain` 帶 `blast`、`controls` 的 HQ 發動不帶 `blast`。`cards_data.inc`／`rules_manifest.inc` 重生。
  - 建置 `build_rules1150`（`build_fast.py`，與 build_lstm 同法）。一致性全部零差異：`tests/test_rules1150_parity.py`（14 個規則套件逐指令
    1,055 個指令）、`diff_engine.py` 60 局 13,848 個指令、`diff_decision.py` 20 局 2,701 個決策、`diff_hell.py` 6 局 466 個決策、
    `diff_runner.py` 4 局 868 列、`diff_runner_hell.py` 3 局 254 列、`test_midgame.py` 742 個決策（紀錄 `build_rules1150/*.log`）。
    `test_memory.py` 的記憶重播在新舊建置都差 float16 一個最小單位（既有容差問題）；`test_runner_compaction.py` 新建置 16 局有 1 局
    忙碌／單獨列不同（舊建置 0），重跑確認中。測試用的 checkpoint 要先以現行規則雜湊重標（`build_rules1150/tmp-ckpt/`，不用於訓練）。
  - 遷移：`tools/migrate_rules1150.py prepare`（規則快照 `runs/ygo04-rules1120/rules/e9ca1ebffb1be785`，原檔與舊規則驗證／量尺紀錄歸檔在
    `repairs/rules1150-20261115/`，模型／Adam／EMA／亂數指紋前後相同，`sim/RULES.json` → v1.15.0）→ `preflight`（CUDA 上建構 Trainer 核對）
    → `tools/restart_rules1150.py`（啟動、等第一次更新、重開 guardian 與概念測驗看守）。`--human-share 0.05 → 0`：pool-v6 屬 v1.12.2 規則，
    `MidgamePool` 依設計拒絕；要在新規則下重建題庫才能恢復。新規則的驗證、量尺、連過紀錄從頭算，不與第 11,040 次之前比較；7 血階段保留。
    概念題庫 v5 是舊規則驗證的題目，新規則下的結果先當題庫待重驗。
  - 後記：`test_runner_compaction.py` 那 1 局（種子 9100000015）兩種配置各自確定，指令軌跡在第 193 個指令分岔：模型對域主動離場的炸牌選了對方後場
    兩張蓋牌的不同一張（c13／c14）。蓋牌對發動方隱藏，兩個候選的動作向量相同、logit 精確平手，argmax 平手判定隨批次大小的浮點捨入而異；不是引擎差異。
