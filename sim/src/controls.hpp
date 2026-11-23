// Port of card_controls.py: legal card controls derived from the authoritative validator.
#pragma once
#include "engine.hpp"

namespace xz {
// with_labels: also build the UI labels (card_controls.py always does; the decision layer never reads them).
Value controls(const Game& g, int i, const std::string& uid, bool play_only = false, bool with_labels = false);
}
