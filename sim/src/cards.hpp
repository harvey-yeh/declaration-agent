// Port of cards.py: closed 52-card ruleset; effective properties computed from identity + definition.
#pragma once
#include <string>
#include "value.hpp"

namespace xz {

struct Props { std::string suit; int rank; std::string category; };

bool has_name(const std::string& code);            // code in NAMES
const std::string& card_name(const std::string& code);
bool in_reserve(const std::string& code);           // code in RESERVE
int speed_of(const std::string& category);          // SPEED[category]; KeyError if unknown
bool valid_category(const std::string& category);   // category in SPEED
const std::vector<std::string>& speed_keys();       // SPEED order
std::string natural(const std::string& code);
bool named_nonmonster(const Value& name);
Value parse_spec(const Value& name);   // cards.parse_spec: None, or dict(rank=, suit=, category=[...], highest=)
Props properties(const Value& card);
bool blank_ten(const Value& card);
Value describe(const Value& card);

}  // namespace xz
