// Inclusive wall-clock accumulators for a few hot paths (cheap; read with xz_engine.profile()).
#pragma once
#include <chrono>

namespace xz {

enum ProfileSlot { P_SNAPSHOT, P_GROUPS, P_CONTROLS, P_GAME_COPY, P_ENCODE, P_ACTION_VECTOR, P_MEMORY, P_TRANSACT, P_DESCRIBE,
                   P_AVAILABLE, P_LOCATE, P_HELL_SEARCH, P_HELL_BELIEF, P_HELL_PROPOSALS, P_HELL_CANDIDATES, P_HELL_ASSESS, P_HELL_PROJECT,
                   P_HELL_SETTLE, P_HELL_EVALUATE, P_HELL_RECIPES, P_HELL_MODEL, P_COUNT };
inline const char* PROFILE_NAMES[P_COUNT] = {"snapshot", "groups", "controls", "game_copy", "encode_state", "action_vector",
                                              "memory_update", "transact", "describe", "available", "locate", "hell_search",
                                              "hell_belief", "hell_proposals", "hell_candidates", "hell_assess", "hell_project",
                                              "hell_settle", "hell_evaluate", "hell_recipes", "hell_model"};
struct ProfileTotals { double seconds[P_COUNT] = {}; long long calls[P_COUNT] = {}; };
inline ProfileTotals& profile_totals() { thread_local ProfileTotals t; return t; }  // per thread (runner threads run in parallel)

struct ScopeTimer {
    ProfileSlot slot;
    std::chrono::steady_clock::time_point start;
    explicit ScopeTimer(ProfileSlot s) : slot(s), start(std::chrono::steady_clock::now()) {}
    ~ScopeTimer() {
        auto& t = profile_totals();
        t.seconds[slot] += std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        t.calls[slot] += 1;
    }
};

}  // namespace xz
