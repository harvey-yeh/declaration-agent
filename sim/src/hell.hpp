// Line-by-line port of the frozen old Hell (prototype/baselines/hell_v1_9_1, 2026-11-07): f191_ai_player.Opponent
// (difficulty 'hell'), f191_hell_ai, f191_combo_book, f191_combo_plans, and rl_duel.rollout's adapter
// (legacy_action / legacy_legal_choice / replace). Training opponent only: formal validation keeps the Python Hell.
// The search reads a virtual clock (Clock) where Python reads time.perf_counter(), so a decision depends only on the
// position, the bot's memory and the clock's step (see sim/hell/PORT.md and sim/hell/reference.py).
#pragma once
#include <memory>
#include <atomic>
#include <chrono>
#include <optional>
#include <stdexcept>
#include <string>
#include <vector>
#include "decision.hpp"
#include "engine.hpp"

namespace xz {
struct ValueError : std::runtime_error { using std::runtime_error::runtime_error; };
}

namespace xz::hell {

// Every read advances the clock by `step` seconds: perf_counter() == ticks * step after the read.
struct Clock {
    double step = .00089;
    int64_t ticks = 0;
    bool wall = false;
    std::shared_ptr<std::atomic_bool> cancel;
    double perf_counter() {
        ticks++;
        if(cancel && cancel->load(std::memory_order_relaxed))return 1e50;
        if(wall)return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
        return static_cast<double>(ticks) * step;
    }
};

struct Knowledge { Value cards, tactics, profiles; List lines; };
Knowledge knowledge_from(const Value& data);          // {"cards","tactics","profiles","lines"} as in knowledge.json

struct Scored { double score = 0; Value action; std::string reason; };

class Bot {
public:
    // rollout.episode: Opponent('hell', LabStore(knowledge), f'paired-seed-{seed}', player=1-seat, seed=seed*2+1-seat)
    // with profile search_seconds=budget, reaction_seconds=budget*.4, delay=0.
    Bot(const Knowledge& knowledge, const std::string& match_id, int player, long long seed, double budget, std::shared_ptr<Clock> clock);
    Bot(const Bot&) = default;

    std::string difficulty = "hell", match_id;
    int player = 1;
    Value cards, tactics, profile;   // knowledge (shared by copy), profile is this bot's own dict
    List learned_lines;
    PyRandom rng;
    Value memory;                    // dict(known, possible_grave, previous_front, log_seen, decisions, ...)
    Value turn_key;                  // None or [round, turn]
    int64_t turn_actions = 0;
    Value last_action;
    Value search_stats;              // dict
    std::shared_ptr<Clock> clock;

    double value(const Value& c) const;                              // card dict or code
    void observe(const Value& v);
    List cost_cards(const Value& p, const Value& source, int64_t n) const;
    List candidates(const Value& v, int64_t limit = 120) const;
    Value unit(const std::string& base, const std::string& uid = "forecast", const Dict& extra = {}) const;
    Value project(const Value& v, const Value& a) const;
    double position(const Value& v) const;
    double tactic_weight(const std::string& key) const;
    double assess(const Value& v, const Value& a) const;             // KeyError / ValueError / TypeError as Python
    List choose_prompt(const Value& v) const;
    std::optional<Scored> select(Game& g, const Value& v);
};

// f191_combo_book / f191_combo_plans
double reserve_value(const Value& v, int64_t player);
double commitment(const Value& p, const Value& card);
double action_adjustment(const Value& v, const Value& a);
bool purposeful_stash(const Value& p, const Value& card);
Value action_token(const Value& v, const Value& a);
std::string view_key(const Value& v);
std::string json_key(const Value& v);                                // json.dumps(sort_keys=True), for equality only

// f191_hell_ai
std::optional<Scored> search(Bot& bot, Game& g, const Value& v);
std::optional<Scored> cached_combination(Bot& bot, Game& g, const Value& v);
double evaluate(const Bot& bot, Game& g);

// rl_duel.rollout adapter: one Hell decision in a DuelEnv (obs is the Hell seat's observation) -> external action.
Value legacy_action(DuelEnv& env, Bot& bot, const Observation& obs);
// After env.external_step(actor, action): the episode's bookkeeping (decisions, last_action, turn_actions).
void after_action(Bot& bot, const Value& action, bool rejected);

}  // namespace xz::hell
