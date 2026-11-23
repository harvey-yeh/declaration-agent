# Continuous ygo03 (no daily window; user asked 2026-11-06 to train until told to stop). Pause with pause_ygo03.ps1.
# 2026-11-07 (P1/P2, user approved): asynchronous C++ collection (default), PPO update in bfloat16, decoupled PPO
# (default; corrects the collection lag), old-Hell rows carry 25% of the policy-gradient weight (capped at 8x per row),
# evaluation workers above normal priority on the CPU-only venv. Formal validation is unchanged (Python Hell 4 s,
# 96 games, 80%, 3 in a row).
# P4 (user approved): entropy 0.02 -> 0.01, no critic-only refit pass (value_epochs 0).
# C++ old Hell (user approved, sim/hell/PORT.md): training games against the old Hell run in C++ (bit-identical to the
# frozen Hell on a virtual clock, same strength as the real 0.5 s Hell) on 8 threads (4 on weekday evenings), replacing
# the Python old-Hell training workers. 160 concurrent games (64 left the Hell threads ~75% idle waiting for the slowest search of each step).
# 2026-11-07 (user approved item 2): --critic full: advantages from a training-only critic that also reads the other player's own view
# (full_critic.py). It starts at 0 and fits one epoch per update on fresh rows; offline it explained ~0.27 of the outcome variance of
# fresh games vs ~0.11 for the own-view value head (overconfident early in games). The policy network and its inputs are unchanged.
# Its features come from a frozen copy of the policy network (live summaries leaked the batch's outcomes through the own-view head).
# 2026-11-07 (user approved item 1): --ema 0.99: formal evaluations judge a moving average of the weights (~last 200 updates; the
# average of 20 checkpoints beat its members by ~5 points in a paired C++-Hell evaluation, tools/paired_eval.py), starting from
# the average of the last 20 checkpoints; --learning-rate 1e-4 (was 2e-4): with the better critic the policy moved ~3x more per
# update (KL median 0.016 -> 0.05) and swung.
# 2026-11-07 evening (user decision): --enemy-hp-share 0.3: 30% of training games (self-play, past self, C++ old Hell) give the enemy
# 1..(current HP - 4, at least 2) extra starting HP while the learner keeps the ladder HP; the rest are the ladder condition (enemy 10).
# Reported win rates count the ladder-condition games only. Formal evaluations never change (enemy 10 HP).
# 2026-11-08 (user: "用你推薦的方法直接執行", after the entropy fell from ~0.45 to ~0.10 between u4040 and u4300):
# --guided-tries 0.5: the first chance in a game to carry out a play the player's tips recommend (domain release on a
# 9/10 summon, negating a visible HJ/HQ, the C6 attack ban, S5/SK when they finish the opponent; rl_duel/tips.py, C++ port
# src/advice.cpp) is forced half the time and only the game result judges it (no reward for doing it).
# --advice-weight 0.05 --advice-fade 2000: a loss against the options the tips rule out (C6 summon, needless buff, shake on
# fewer than two enemies, discarding a stronger tier), fading to 0 over 2000 updates.
# --entropy-floor 0.2: while the policy entropy is below 0.2 the entropy bonus rises from 0.01 (up to 0.05), and falls back above it.
# 2026-11-08 evening (user: "拿掉jq但再加上其他已有的"): negating HJ/HQ is no longer forced (11,292 forced tries, mean advantage
# -0.15, clearly worse than expected; the model's own negations are still recorded); the other existing tips join the tries:
# shake (C5) when it takes out two or more enemy monsters, and using a stolen monster (S4/C4) as a sacrifice or material.
# 2026-11-08 night (user: "做1,2,5，還有一個概念是牌力累積，不要有牌就打", strategy notes of 2026-11-05): setting the hard-to-open
# cards (SK S5 C5 CK S3 C3 HA DA) joins the ruled-out options; new tries 'counter' (negate the opponent's HJ/HQ while it is being
# activated, H2 and the red kings trade against them) and 'hold' (once nothing can attack, end the turn instead of spending more
# hand cards: build up card power). Self-play probe before: 3.5 hard-to-open sets per player-game (SK/S5/C5 set, never played),
# 0 negations on HJ/HQ although each appears ~0.7 times a game.
# --per-turn-rules hold --rule-rates hold=0.15 (user chose option 1): the hold try gets a draw at its first chance in every turn at
# 0.15 instead of once per game at 0.5 (once per game it nearly always fell on the opening turns).
# --entropy-max 0.02 --entropy-rate 0.01 (was 0.05 / 0.03): the floor controller overshot - the bonus climbed to 0.031 while the entropy
# lagged below 0.2 (u4580-4700), then the entropy shot to 0.29 (u4700-4780) and a paired C++-Hell evaluation at 8 v 10 HP fell from
# 76.6% (ema-004700) to 67.7% (ema-004782), p = 0.03. The floor stays 0.2.
# 2026-11-08 22:40 (user: "123都做"): 'counter' leaves the forced tries - its forced advantage kept falling (-0.05, -0.08, -0.10
# per version vs self-play, -0.19 vs the Hell) and the model never chose it itself (free picks still recorded); training resumed
# from the ema-004700 weights (paired C++-Hell eval at 8 v 10: ema-004700 76.6%, ema-004980 64.1%, p = 0.005), see
# runs/ygo03/diagnostics/rollback-u*.json.
# 2026-11-09 (user: "梅花6用鼓勵的方式讓他使用禁攻效果"): the C6 summon left the ruled-out options (tips.bad_plan, src/advice.cpp) -
# P(play C6 when legal) fell 0.995 (u4588) -> 0.86 (4700) -> 0.10 (4782) -> 0.000 (4980) while that prohibition pushed the summon
# to 0, i.e. it took the whole card down - and --encourage-rules club_six adds -log P(C6 attack-ban options) wherever the tips
# recommend the ban (enemy turn, an enemy monster can still attack), weight 0.05 fading over 2000 updates. Reward unchanged.
# 2026-11-09 02:40 (user chose "停掉強制嘗試並退回 4700"): guided tries OFF (--guided-tries 0, no --per-turn-rules/--rule-rates;
# Runner.advice stays on for the prohibitions, the encouragement and the free-pick records). After the first rollback the run
# declined again: validations 70, 71, 70 then 49/96 at u5200, sampled win rate vs the past self 0.46 -> 0.32 and vs the C++ Hell
# 0.58 -> 0.40. Suspected cause: forced moves sit inside the trajectories without an off-policy correction, which biases the
# advantages of every other step of those games; the advice/encouragement losses only reshape probabilities. Weights rolled
# back to ema-004700 again (tools/rollback_weights.py).
# 2026-11-09 08:10 (user: "一樣都用鼓勵的方式"): the S5 / SK finishers (double_attack, skip) join the encouragement. In rulers they
# fell from 0.1-0.3 a game (u400-2400) to ~0 from u4219 on (the entropy collapse of u4040-4300) and never came back, although
# their forced tries judged well (+0.33 / +0.16). Same weight and schedule as club_six (progress['encourage_start'] = 5236).
$python='<repo>\prototype\.rl-cuda-venv\Scripts\python.exe'
$workers='<repo>\prototype\.rl-venv\Scripts\python.exe'
$sim='<repo>\sim'
Set-Location $sim
$new=@()
if (-not (Test-Path "$sim\runs\ygo03\latest.pt")) { $new=@('--init-from',"$sim\runs\ygo01\latest.pt",'--width','256','--layers','3','--heads','8') }
& $python -X utf8 "$sim\train_ygo.py" --name ygo03 @new --learning-rate 1e-4 --minibatch 256 --entropy 0.01 --value-epochs 0 --amp bf16 --hell-share 0.25 --hell-weight-cap 8 --baseline-workers 0 --baseline-workers-day 0 --cpp-hell-threads 8 --cpp-hell-concurrent 160 --critic full --enemy-hp-share 0.3 --guided-tries 0 --advice-weight 0.05 --advice-fade 2000 --encourage-rules club_six,double_attack,skip --encourage-weight 0.05 --encourage-fade 2000 --entropy-floor 0.2 --entropy-max 0.02 --entropy-rate 0.01 --ema 0.99 --ema-init "$sim\runs\ygo03\diagnostics\ema-init.pt" --worker-python $workers --log "$sim\runs\ygo03.log"
