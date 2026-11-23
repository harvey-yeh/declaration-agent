// Explicit import/export of local private midgame snapshots and public memories.
// No rule/feature changes; standard-opening constructors remain unchanged.
#pragma once
#include "decision.hpp"

namespace xz {
Game game_from_state(const Value& state);
Value game_state(const Game& game);
std::array<PublicMemory,2> memories_from_state(const Value& memories);
Value memories_state(const std::array<PublicMemory,2>& memories);
void load_position(DuelEnv& env, const Value& state, const Value& memories);
}
