// Player tips at decision time: port of rl_duel/tips.py (Tips.before, Tips.bad_plan, Tips.advise) and of the guided-try
// rules (tips.recommended / tips.recommend, user 2026-11-08). Only the actor's own view and public state are read.
// tests/diff_advice.py checks every decision against the Python reference on the same games.
#pragma once
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>
#include "decision.hpp"

namespace xz {

// Tips.before: what a decision is judged against, taken before it executes.
struct AdviceFrame { Value id, base, actor; };              // a stack frame: id, base (None if unknown) and actor

struct AdvicePre {
    bool big = false;                                        // the opponent is bringing a rank 9 or 10 onto the field
    std::vector<AdviceFrame> frames;                         // stack frames bottom to top
    std::vector<std::string> hand;                           // own hand
    std::vector<std::string> back;                           // own back row (with the hand: tips' pre['own'])
    std::vector<std::pair<std::string, int64_t>> attack;     // own front monster -> attack
    bool has_enemy = false;                                  // enemy_max is not None
    int64_t enemy_max = 0;
    int64_t enemy_count = 0;
    std::vector<int64_t> enemy_attacks;                      // enemy front monsters' attack, in front order
    std::vector<std::string> stolen;                         // own front monsters borrowed from the opponent (S4/C4)
    std::unordered_map<std::string, Value> visible;          // card id -> base (None: hidden) in the actor's view
};

// Rule ids of the recommended plays (tips.RECOMMEND_RULES, from 1).
enum AdviceRule { RULE_DOMAIN = 1, RULE_NEGATION = 2, RULE_CLUB_SIX = 3, RULE_DOUBLE_ATTACK = 4, RULE_SKIP = 5, RULE_SHAKE = 6, RULE_STEAL = 7,
                  RULE_COUNTER = 8, RULE_HOLD = 9, RULE_CLUB_SIX_WAIT = 10, RULE_HOLD_WAIT = 11, N_RULES = 11 };

AdvicePre advice_before(const Game& game, int actor, const Value& view);
// Tips.advise: options the player's rules rule out at this decision (never all of them).
std::vector<int> advice_avoid(const Game& game, const Observation& obs, const AdvicePre& pre);
// tips.recommend: (option index, rule id) of the options that carry out a recommended play. hold_bases: the measured
// hold table (tips.hold_wait, 2026-11-17); empty: the hold_wait rule never applies.
std::vector<std::pair<int, int>> advice_recommend(const Game& game, const Observation& obs, const AdvicePre& pre,
                                                  const std::vector<std::string>& hold_bases = {});

// rl_duel/hoarder.py (2026-11-17): the hoarding habit of a training opponent. The opponent network still chooses; the
// habit rules out a few of its options. Reads its own hand and public state only.
// need: wave cards that are released freely; margin: HP the rough kill count may fall short by; mode: 0 holding,
// 1 free release, 2 carrying out the wave (hoarder.HOLDING / RELEASE / WAVING).
struct HoardState { int need = 3, margin = 0, mode = 0; };
HoardState hoard_state(int code);                            // hoarder.thresholds: code 1..6
// Hoarder.blocked: option indices ruled out at this decision of `actor` (never all); updates the burst state.
std::vector<int> hoard_blocked(const Game& game, const Observation& obs, int actor, HoardState& state);

}  // namespace xz
