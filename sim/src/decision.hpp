// Port of rl_duel/actions.py, rl_duel/features.py and rl_duel/environment.py (DuelEnv):
// hierarchical legal options, public memory, encode_state / action_vector, decision driver.
// Feature arithmetic mirrors numpy: Python-double expressions are cast to float32; += accumulations stay float32.
#pragma once
#include <deque>
#include <set>
#include <string>
#include <tuple>
#include <vector>
#include "engine.hpp"

namespace xz {

constexpr int N_CODES = 53;
constexpr int CARD_DIM = N_CODES + 4 + 6 + 14;                         // 77
constexpr int N_OPS = 14, N_MODES = 10, N_FRAMES = 13, N_EFFECTS = 8, N_PHASES = 4, N_PROMPTS = 18, N_CHOICES = 16;
constexpr int ACTION_DIM = N_OPS + 3 * CARD_DIM + N_MODES + N_CODES + 6 + 4 + 8 + 2 * N_CODES + 14 + 11 + N_CHOICES + 2 * (N_CODES + 1);  // 581
constexpr int FRAME_DIM = N_CODES + N_FRAMES + 5;                      // 71
constexpr int EFFECT_RECORD_DIM = N_CODES + N_EFFECTS + 3 + 16;        // 80
constexpr int HISTORY = 12;
constexpr int STATE_DIM = 32 + N_PHASES + N_PROMPTS + 8 * N_CODES + 16 * CARD_DIM + 2 * N_CODES + 3 * N_EFFECTS + 16 * EFFECT_RECORD_DIM +
                          16 * (N_CODES + 1) + 8 * FRAME_DIM + HISTORY * (FRAME_DIM + 6) + ACTION_DIM + N_CODES;  // 6110

using Floats = std::vector<float>;

const std::vector<std::string>& codes();                 // features.CODES (52 codes)
int code_index(const Value& code);                       // CODE_INDEX.get(code, 52)
Value label_card(const std::string& label);              // features.label_card
Value strip_meta(const Value& action);                   // drop "_" keys
List groups(Game& game, int actor);                      // actions.groups
List prompt_options(const Value& prompt, const List& selected);
List cost_options(const Game& game, int actor, const Value& action, const List& selected);

struct PublicMemory {
    Dict seen;                                           // id -> card dict (latest public sighting)
    std::deque<Floats> history;                          // maxlen HISTORY
    Value version;                                       // None until first update
    Floats previous;                                     // empty == None
    Dict fusion_materials;                               // id -> list of codes
    Value pending_fusion;
    std::set<std::string> previous_front;
    void own_action(const Value& view, const Value& action);
    void update(const Value& view);
};

Floats action_vector(const Value& view, const Value& action);
Floats frame_vector(const Value& view, const Value& frame);
Floats encode_state(const Value& view, const PublicMemory& memory, const Value& context);

struct Observation {
    int actor = -1;
    Floats state;            // STATE_DIM
    Floats actions;          // options.size() * ACTION_DIM, row major
    List options;
    Value view;
    Value context;
};

class DuelEnv {
public:
    // opponent_hp: the other seat's starting HP (rollout.episode: 10; training may give the enemy extra HP, 2026-11-07).
    DuelEnv(long long seed, int hp, int seat, int max_decisions = 4000, int max_engine_actions = 2000, int opponent_hp = 10);
    Game game;
    long long seed;
    int seat, start_hp, opponent_start_hp = 10;
    std::array<PublicMemory, 2> memories;
    Value pending;
    std::set<std::tuple<int64_t, std::string, int>> declined;
    std::vector<std::pair<std::pair<int64_t, int>, List>> cache;  // (version, actor) -> groups
    int decisions = 0, engine_actions = 0, max_decisions, max_engine_actions;
    bool truncated = false;
    std::string error;     // "" == None
    List trace;

    void observe_all();
    bool done() const { return !game.winner.is_none() || truncated; }
    const List& catalogue(int actor);
    int next_actor();       // -1 == None
    bool observation(Observation& out);   // false == None
    void execute(int actor, const Value& action);
    void plan(int actor, const Value& action);
    bool step(int index, Observation& obs, Observation& next);  // returns observation() of the new state
    bool external_step(int actor, const Value& action, Observation& next);
    double potential(int actor, double weight = .05);
    Value result() const;
};

}  // namespace xz
