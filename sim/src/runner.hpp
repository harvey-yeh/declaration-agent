// Batched games for GPU inference: many DuelEnv slots advance in parallel (OpenMP); Python runs the network
// once per batch of pending decisions. Mirrors rl_duel.rollout.episode for self-play ("self": both seats learn,
// network 0) and versus a past network ("versus": the learner seat uses network 0, the other seat network 1).
//
// 2026-11-07: "hell" games: the learner seat against the C++ port of the frozen old Hell (hell.hpp, training only).
// The Hell's turns are played inside start()/act() on the C++ threads, until the learner must decide again.
#pragma once
#include <memory>
#include <string>
#include <vector>
#include "advice.hpp"
#include "decision.hpp"
#include "hell.hpp"

namespace xz {

struct Row {
    Floats state, actions;
    int n_options = 0, choice = 0;
    float logp = 0, value = 0;
    double potential = 0;
    int64_t version = 0;
    int decision_steps = 0;
    // Runner::opponent_states: the other player's own view at this decision (encode_state, no decision context).
    // Input of the learner's training-only full-information critic (2026-11-07, user-approved); never a policy input.
    Floats opp_state;
    // Runner::advice (player tips, 2026-11-08): options the tips rule out here (PPO's advice loss), every recommended
    // option with its rule (advice.hpp), whether the learner was made to try a recommended play, and the rule of the
    // chosen option when it is a recommended play (forced or chosen freely; 0 otherwise).
    std::vector<int> avoid;
    std::vector<std::pair<int, int>> recommend;
    int forced = 0, rule = 0;
    int big = 0;   // the opponent was bringing a rank 9 or 10 onto the field (AdvicePre::big; parity tests)
};

struct GameSpec {
    long long seed = 0;
    int hp = 10, seat = 0;
    bool versus = false;     // false: self-play
    double shaping = .05;
    int max_decisions = 4000;
    bool hell = false;       // the other seat is the C++ old Hell (Runner::set_hell)
    int opponent_hp = 10;    // the other seat's starting HP (training may give the enemy extra HP, 2026-11-07)
    Value initial_state, initial_memories; // optional local midgame; ordinary seed starts are unchanged
    // 2026-11-17 (user-approved): versus games only - the opponent network plays with the hoarding habit of
    // rl_duel/hoarder.py (advice.hpp hoard_blocked); 0: off, 1..6: the habit's thresholds. Never the learner.
    int hoard = 0;
};

struct Slot {
    GameSpec spec;
    std::unique_ptr<DuelEnv> env;
    Observation obs;
    bool live = false, collected = false;
    std::array<std::vector<Row>, 2> rows;
    std::string failure;     // C++ exception text, if any
    int guess_rejected = 0;
    double seconds = 0;
    std::unique_ptr<hell::Bot> hell;   // spec.hell: the Hell playing seat 1 - spec.seat
    int hell_decisions = 0, hell_rejected = 0;
    double hell_seconds = 0;
    List decision_audit; // compact public decision counters for evaluation reports
    // Runner::advice, for the current decision of a learning actor: avoid / recommend as in Row, and `offer`, the
    // recommended options handed to Python for a guided try (batch()). A rule gets one draw per actor per game:
    // once offered (forced or not) it is not offered again in that game. `follow`: the previous decision was a forced
    // try whose plan is chosen now, so every recommended plan is offered again and Python keeps forcing.
    std::vector<int> avoid;
    std::vector<std::pair<int, int>> recommend, offer;
    std::array<unsigned, 2> offered{{0u, 0u}};
    // Runner::per_turn_rules get one draw per actor per game turn instead: rules offered during the turn `turn_key`.
    std::array<unsigned, 2> turn_offered{{0u, 0u}};
    std::array<int64_t, 2> turn_key{{-1, -1}};
    bool follow = false, big = false;
    // spec.hoard: the habit's state and the options it rules out at the opponent's current decision (batch()
    // hands them to Python, which keeps the opponent network from choosing them).
    HoardState hoard;
    std::vector<int> blocked;
    bool learning(int actor) const { return !(spec.versus || spec.hell) || actor == spec.seat; }
    int network(int actor) const { return learning(actor) ? 0 : 1; }
};

class Runner {
public:
    explicit Runner(int threads) : threads(threads) {}
    int threads;
    std::vector<Slot> slots;
    std::vector<int> pending;    // slot ids awaiting a decision, in the order of the last batch()
    std::shared_ptr<const hell::Knowledge> hell_knowledge;  // set_hell(); needed before starting hell games
    double hell_budget = .5, hell_step = .00089;
    bool hell_wall = false;
    std::shared_ptr<std::atomic_bool> cancelled = std::make_shared<std::atomic_bool>(false);
    bool record_rows = true;
    bool virtual_reveal = false; // deterministic rule clock in parity diagnostics only
    bool opponent_states = false;  // also record Row::opp_state (training-only critic input)
    bool record_trace = false;     // local pilot audit only; never sent through the public game API
    bool advice = false;           // player tips for learning actors' decisions (Row::avoid / recommend, guided tries)
    unsigned offer_rules = ~0u;    // bit r: recommended plays of rule r may be offered for a guided try (all are still recorded)
    unsigned per_turn_rules = 0u;  // bit r: rule r gets a draw every game turn (2026-11-08: 'hold'), not once per game
    std::vector<std::string> hold_bases;  // the measured hold table (tips.hold_wait, 2026-11-17); set between act() calls only

    void start(const std::vector<GameSpec>& specs);                       // add games, compute first observations
    void collect_pending();                                                // refresh `pending` from live slots
    // forced (optional, one per pending decision): 1 where Python made the learner try a recommended play.
    void act(const std::vector<int>& choices, const std::vector<float>& logps, const std::vector<float>& values,
             const std::vector<int>& forced = {});
    void advise(Slot& s);          // the tips for s.obs (cleared unless advice is on and a learning actor decides)
    int active() const;
    void clear();
    void cancel() { cancelled->store(true,std::memory_order_relaxed); }
    void advance_hell(Slot& s);  // play the Hell's turns (rl_duel.rollout.episode's baseline branch) until the learner decides
};

// rollout.blind_named (runner.cpp): a refused blind guess forfeits the decision (pass / end_operation / end).
bool blind_named(const Observation& obs, const Value& choice);

}  // namespace xz
