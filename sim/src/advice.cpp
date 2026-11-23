#include "advice.hpp"
#include <algorithm>
#include <stdexcept>

namespace xz {

namespace {

// str(x) for the values a fusion frame's params.result can hold.
std::string py_str(const Value& v) {
    if (v.is_str()) return v.str();
    if (v.is_none()) return "None";
    if (v.is_bool()) return v.truthy() ? "True" : "False";
    if (v.is_int()) return std::to_string(v.as_int());
    return v.repr();
}

// tips.big_summon: the opponent is bringing a rank 9 or 10 onto the field right now (on the response stack).
bool big_summon(const Game& game, int opponent) {
    for (const auto& f : game.stack) {
        if (f.get("actor") != Value(opponent) || f.get("cancelled").truthy()) continue;
        const std::string& kind = f["kind"].str();
        List cards;
        if (kind == "summon") cards.push_back(f.get("card"));
        else if (kind == "entered" || kind == "arrival") {
            Value many = f.get("cards");
            if (many.truthy()) cards = many.list();
            else cards.push_back(f.get("card"));
        }
        for (const auto& u : cards) {
            if (!u.is_str() || !game.has_card(u.str())) continue;
            int r = game.rank(u.str());
            if (r == 9 || r == 10) return true;
        }
        if (kind == "fusion") {
            Value params = f.get("params");
            std::string result = py_str(params.truthy() ? params.get("result", Value("")) : Value(""));
            std::string tail = result.size() > 1 ? result.substr(1) : std::string();
            if (tail == "9" || tail == "10") return true;
        }
    }
    return false;
}

// tips.TIERS: the player's card-power tiers (2026-11-05), 0 strongest; -1: not listed.
int tier_of(const std::string& base) {
    static const std::vector<std::vector<std::string>> tiers = {
        {"H2", "HQ", "HJ", "HK", "DK"},
        {"DJ", "DQ", "CQ", "S2", "C2", "SA", "CA", "SJ", "CJ", "D4", "H4"},
        {"D2", "H5", "D5", "C4", "S4", "CK", "H3", "D3", "DA", "HA", "S3", "C3"},
        {"SK", "S5", "C5"}};
    for (size_t t = 0; t < tiers.size(); t++)
        if (std::find(tiers[t].begin(), tiers[t].end(), base) != tiers[t].end()) return static_cast<int>(t);
    return -1;
}

std::string card_base(const Game& game, const Value& card) {
    return card.is_str() && game.has_card(card.str()) ? game.base(card.str()) : std::string();
}

// tips.HARD_TO_OPEN: cards most strategies never set face down.
bool hard_to_open(const std::string& base) {
    static const char* cards[] = {"SK", "S5", "C5", "CK", "S3", "C3", "HA", "DA"};
    for (const char* c : cards) if (base == c) return true;
    return false;
}

// Tips.bad_plan: setting a hard-to-open card, a buff on an already-strongest monster, a shake on fewer than two enemies.
// (The C6 summon left the list on 2026-11-09: the attack ban is encouraged instead, see tips.py.)
bool bad_plan(const Game& game, const Value& plan, const AdvicePre& pre) {
    std::string base = card_base(game, plan.get("card"));
    Value kind = plan.get("type");
    if (kind == Value("set") && hard_to_open(base)) return true;
    if (kind == Value("play") && (base == "H5" || base == "D5")) {
        Value target = plan.get("target");
        if (target.is_str()) {
            for (const auto& entry : pre.attack)
                if (entry.first == target.str()) return !pre.has_enemy || entry.second > pre.enemy_max;
        }
    }
    if (kind == Value("play") && base == "C5" && plan.get("mode") != Value("builtin")) return pre.enemy_count < 2;
    return false;
}

// tips.attacks_left: attack rights a front line (view dicts) has left this turn, with `extra` more for every monster.
int64_t attacks_left(const Value& front, int64_t extra) {
    int64_t total = 0;
    if (!front.truthy()) return 0;
    for (const auto& c : front.list()) {
        if (c.get("passive").truthy() || c.get("no_attack").truthy()) continue;
        Value attacks = c.get("attacks"), used = c.get("used");
        int64_t left = (attacks.truthy() ? attacks.as_int() : 1) + extra - (used.truthy() ? used.as_int() : 0);
        total += std::max<int64_t>(0, left);
    }
    return total;
}

// tips.finisher: S5 / SK can finish the opponent.
bool finisher(const Game& game, int actor, const Value& view, const std::string& base) {
    const Value& own = view["players"].list()[actor];
    const Value& enemy = view["players"].list()[1 - actor];
    if (game.turn != actor || game.round <= 0 || own["hp"].as_int() <= 2 || enemy["front"].truthy() || game.blocked(actor) ||
        game.shielded(1 - actor))
        return false;
    int64_t hp = enemy["hp"].as_int(), now = attacks_left(own["front"], 0);
    if (base == "S5") return now < hp && hp <= attacks_left(own["front"], 1);
    int64_t monsters = 0;
    for (const auto& c : own["front"].list()) if (!c.get("passive").truthy()) monsters++;
    return now == 0 && 0 < hp && hp <= monsters;
}

// tips.enemy_can_attack: the opponent has a monster that may still attack this round.
bool enemy_can_attack(const Game& game, int actor, const Value& view) {
    if (game.round <= 0 || game.blocked(1 - actor) || game.shielded(actor)) return false;
    return attacks_left(view["players"].list()[1 - actor]["front"], 0) > 0;
}

// tips.enemy_attacking (2026-11-16): the opponent's attack declaration is the frame waiting to resolve.
bool enemy_attacking(const Game& game, int actor) {
    if (game.stack.empty()) return false;
    const auto& top = game.stack.back();
    return top.get("kind") == Value("attack") && top.get("actor") == Value(1 - actor);
}

// tips.shake_hits: enemy monsters a shake (C5) on own monster `target` would destroy.
int64_t shake_hits(const Game& game, int actor, const Value& view, const AdvicePre& pre, const Value& target) {
    if (!target.is_str()) return 0;
    const std::pair<std::string, int64_t>* own = nullptr;
    for (const auto& entry : pre.attack) if (entry.first == target.str()) { own = &entry; break; }
    if (!own) return 0;
    if (game.turn != actor || game.round <= 0 || game.blocked(actor) || game.shielded(1 - actor)) return 0;
    const Value* card = nullptr;
    for (const auto& c : view["players"].list()[actor]["front"].list()) if (c.get("id") == target) { card = &c; break; }
    if (!card || card->get("passive").truthy() || card->get("no_attack").truthy()) return 0;
    Value used = card->get("used"), attacks = card->get("attacks");
    if ((used.truthy() ? used.as_int() : 0) >= (attacks.truthy() ? attacks.as_int() : 1)) return 0;
    int64_t hits = 0;
    for (int64_t a : pre.enemy_attacks) if (a <= own->second) hits++;
    return hits;
}

// tips.hold_moment: own turn, root decision, may end the turn, nothing can attack, a monster of its own on the field,
// and a hand card that could still be played, set or summoned.
bool hold_moment(const Game& game, const Observation& obs, const AdvicePre& pre) {
    const int actor = obs.actor;
    if (obs.context.get("phase") != Value("root") || game.turn != actor || game.own(actor, FRONT).empty()) return false;
    bool can_end = false, can_attack = false, can_spend = false;
    for (const auto& o : obs.options) {
        Value kind = o.get("type"), card = o.get("card");
        if (kind == Value("end")) can_end = true;
        else if (kind == Value("attack")) can_attack = true;
        else if ((kind == Value("play") || kind == Value("set") || kind == Value("summon")) && card.is_str() &&
                 std::find(pre.hand.begin(), pre.hand.end(), card.str()) != pre.hand.end())
            can_spend = true;
    }
    return can_end && !can_attack && can_spend;
}

// tips.recommended: rule id of a recommended play, else 0.
int recommended(const Game& game, int actor, const Value& view, const AdvicePre& pre, const Value& plan, bool hold) {
    Value kind = plan.get("type");
    std::string base = card_base(game, plan.get("card"));
    if (kind == Value("release_domain")) return pre.big ? RULE_DOMAIN : 0;
    // A stolen monster should never go back: sacrifice it or use it as material.
    Value materials = plan.get("materials");
    if ((kind == Value("play") || kind == Value("summon")) && !pre.stolen.empty() && materials.is_list())
        for (const auto& u : materials.list())
            if (u.is_str() && std::find(pre.stolen.begin(), pre.stolen.end(), u.str()) != pre.stolen.end()) return RULE_STEAL;
    if (kind == Value("end")) return hold ? RULE_HOLD : 0;
    if (kind != Value("play")) return 0;
    if (base == "H2" || base == "HK" || base == "DK") {
        Value aimed;
        const AdviceFrame* aimed_frame = nullptr;
        Value target = plan.get("target"), frame = plan.get("frame");
        if (target.truthy()) {
            if (target.is_str()) {
                auto it = pre.visible.find(target.str());
                if (it != pre.visible.end()) aimed = it->second;
            }
        } else if (frame.truthy()) {
            for (const auto& f : pre.frames) if (f.id == frame) { aimed_frame = &f; aimed = f.base; break; }
        } else if (!pre.frames.empty()) { aimed_frame = &pre.frames.back(); aimed = aimed_frame->base; }
        if (!(aimed == Value("HJ") || aimed == Value("HQ"))) return 0;
        return aimed_frame && aimed_frame->actor == Value(1 - actor) ? RULE_COUNTER : RULE_NEGATION;
    }
    if (base == "C6") return game.turn != actor && enemy_attacking(game, actor) ? RULE_CLUB_SIX : 0;
    if ((base == "S5" || base == "SK") && finisher(game, actor, view, base)) return base == "S5" ? RULE_DOUBLE_ATTACK : RULE_SKIP;
    if (base == "C5" && plan.get("mode") != Value("builtin") && shake_hits(game, actor, view, pre, plan.get("target")) >= 2) return RULE_SHAKE;
    return 0;
}

// tips.six_discard: the option discards a club six from the hand for its attack ban.
bool six_discard(const Game& game, const Value& option, const AdvicePre& pre) {
    Value card = option.get("card");
    if (option.get("type") != Value("play") || !card.is_str()) return false;
    if (std::find(pre.hand.begin(), pre.hand.end(), card.str()) == pre.hand.end()) return false;
    return card_base(game, card) == "C6";
}

// tips.club_six_wait (2026-11-17): a root decision on the enemy turn where the club six could be discarded and nothing
// on the response stack calls for it (no enemy attack declaration, no newly added cards of its own, no enemy SQ / CK).
bool club_six_wait(const Game& game, const Observation& obs, const AdvicePre& pre) {
    const int actor = obs.actor;
    if (obs.context.get("phase") != Value("root") || game.turn == actor) return false;
    for (const auto& f : game.stack) {
        if (f.get("cancelled").truthy()) continue;
        Value kind = f.get("kind");
        const bool mine = f.get("actor") == Value(actor);
        if ((kind == Value("attack") && !mine) || (kind == Value("added") && mine)) return false;
        if (kind == Value("play") && !mine) {
            Value base = f.get("base");
            std::string code = base.truthy() && base.is_str() ? base.str() : card_base(game, f.get("card"));
            if (code == "SQ" || code == "CK") return false;
        }
    }
    for (const auto& option : obs.options) if (six_discard(game, option, pre)) return true;
    return false;
}

bool in_list(const std::vector<std::string>& items, const std::string& x) { return std::find(items.begin(), items.end(), x) != items.end(); }

// tips.passive_window (2026-11-17): the enemy's turn with nothing on the response stack that calls for an answer.
bool passive_window(const Game& game, int actor) {
    if (game.turn == actor) return false;
    for (const auto& f : game.stack) {
        if (f.get("cancelled").truthy()) continue;
        const bool mine = f.get("actor") == Value(actor), added = f.get("kind") == Value("added");
        if ((mine && added) || (!mine && !added)) return false;
    }
    return true;
}

// tips.held_play: the option plays a card of a held base from the actor's own hand or back row.
bool held_play(const Game& game, const Value& option, const AdvicePre& pre, const std::vector<std::string>& bases) {
    Value card = option.get("card");
    if (option.get("type") != Value("play") || !card.is_str()) return false;
    if (!in_list(pre.hand, card.str()) && !in_list(pre.back, card.str())) return false;
    if (!game.has_card(card.str())) return false;
    return in_list(bases, game.base(card.str()));
}

// tips.hold_wait: a root decision in a passive window where a card of a held base could be played.
bool hold_wait(const Game& game, const Observation& obs, const AdvicePre& pre, const std::vector<std::string>& bases) {
    if (bases.empty() || obs.context.get("phase") != Value("root") || !passive_window(game, obs.actor)) return false;
    for (const auto& option : obs.options) if (held_play(game, option, pre, bases)) return true;
    return false;
}

// hoarder.six_window: an enemy attack to answer, own new cards, or the hand about to be taken (SQ / CK).
bool six_window(const Game& game, int actor) {
    for (const auto& f : game.stack) {
        if (f.get("cancelled").truthy()) continue;
        Value kind = f.get("kind");
        const bool mine = f.get("actor") == Value(actor);
        if ((kind == Value("attack") && !mine) || (kind == Value("added") && mine)) return true;
        if (kind == Value("play") && !mine) {
            Value base = f.get("base");
            std::string code = base.truthy() && base.is_str() ? base.str() : card_base(game, f.get("card"));
            if (code == "SQ" || code == "CK") return true;
        }
    }
    return false;
}

// hoarder.WAVE (version 3): the cards stacked in one wave.
bool wave_card(const std::string& base) {
    static const char* cards[] = {"S5", "SK", "H4", "S4", "C4", "C5"};
    for (const char* c : cards) if (base == c) return true;
    return false;
}

// hoarder.wave_reach: a rough count of the direct hits the wave cards in hand (`bases`) could add up to this turn.
int64_t wave_reach(const Game& game, int actor, const Value& view, const std::vector<std::string>& bases) {
    if (game.round <= 0 || game.blocked(actor) || game.shielded(1 - actor)) return 0;
    int64_t steal = 0, revive = 0;
    bool doubled = false, skip = false, shake = false;
    for (const auto& b : bases) {
        if (b == "S4" || b == "C4") steal++;
        else if (b == "H4") revive++;
        else if (b == "S5") doubled = true;
        else if (b == "SK") skip = true;
        else if (b == "C5") shake = true;
    }
    int64_t attacks = attacks_left(view["players"].list()[actor]["front"], 0) + steal + revive;
    int64_t blockers = std::max<int64_t>(0, static_cast<int64_t>(game.own(1 - actor, FRONT).size()) - steal);
    if (doubled) attacks *= 2;
    if (skip) attacks += static_cast<int64_t>(game.own(actor, FRONT).size()) + revive;   // the extra turn: own monsters again
    if (shake && blockers) blockers = 1;
    return std::max<int64_t>(0, attacks - blockers);
}

}  // namespace

HoardState hoard_state(int code) {
    if (code < 1 || code > 6) throw std::invalid_argument("hoarder code must be 1..6");
    HoardState state;
    state.need = 3 + (code - 1) / 3;
    state.margin = (code - 1) % 3;
    return state;
}

std::vector<int> hoard_blocked(const Game& game, const Observation& obs, int actor, HoardState& state) {
    std::vector<int> out;
    if (obs.actor != actor) return out;
    const auto& hand = game.own(actor, HAND);
    if (game.turn != actor) state.mode = 0;
    else if (state.mode != 2) {
        std::vector<std::string> bases;
        for (const auto& u : hand) { std::string b = game.base(u); if (wave_card(b)) bases.push_back(b); }
        const int64_t enemy_hp = game.players[1 - actor].hp;
        if (!bases.empty() && wave_reach(game, actor, obs.view, bases) >= enemy_hp - state.margin) state.mode = 2;
        else if (static_cast<int>(bases.size()) >= state.need || hand.size() >= 6 || game.players[actor].hp <= 3 || enemy_hp <= 2) state.mode = 1;
    }
    if (obs.context.get("phase") != Value("root")) return out;
    std::vector<int> cards, attacks, skips;
    const bool many = game.own(1 - actor, FRONT).size() >= 2;
    for (size_t n = 0; n < obs.options.size(); n++) {
        const Value& option = obs.options[n];
        Value card = option.get("card"), kind = option.get("type");
        if (kind == Value("attack")) attacks.push_back(static_cast<int>(n));
        if (!card.is_str() || !in_list(hand, card.str()) || !game.has_card(card.str())) continue;
        const std::string base = game.base(card.str());
        const bool wave = wave_card(base);
        if (wave && (kind == Value("play") || kind == Value("set")) && state.mode == 0) out.push_back(static_cast<int>(n));
        else if (base == "C6" && kind == Value("play") && !six_window(game, actor)) out.push_back(static_cast<int>(n));
        else if (wave && kind == Value("play")) {
            if (base == "SK") skips.push_back(static_cast<int>(n));
            else if (base != "C5" || many) cards.push_back(static_cast<int>(n));
        }
    }
    // The wave: wave cards first (the turn skip last), then every attack, then the skip - whenever nothing is pending.
    if (state.mode == 2 && game.stack.empty()) {
        const std::vector<int>& forced = !cards.empty() ? cards : !attacks.empty() ? attacks : skips;
        if (!forced.empty()) {
            out.clear();
            for (size_t n = 0; n < obs.options.size(); n++)
                if (std::find(forced.begin(), forced.end(), static_cast<int>(n)) == forced.end()) out.push_back(static_cast<int>(n));
        }
    }
    if (out.size() >= obs.options.size()) out.clear();
    return out;
}

AdvicePre advice_before(const Game& game, int actor, const Value& view) {
    AdvicePre pre;
    pre.big = big_summon(game, 1 - actor);
    for (const auto& f : game.stack) {
        Value base = f.get("base");
        if (!base.truthy()) {
            Value c = f.get("card");
            base = c.is_str() && game.has_card(c.str()) ? Value(game.base(c.str())) : Value();
        }
        pre.frames.push_back(AdviceFrame{f.get("id"), base, f.get("actor")});
    }
    pre.hand = game.own(actor, HAND);
    pre.back = game.own(actor, BACK);
    for (const auto& u : game.own(actor, FRONT)) pre.attack.emplace_back(u, game.attack(u));
    for (const auto& u : game.own(1 - actor, FRONT)) {
        int64_t a = game.attack(u);
        pre.enemy_max = pre.has_enemy ? std::max(pre.enemy_max, a) : a;
        pre.has_enemy = true;
        pre.enemy_count++;
        pre.enemy_attacks.push_back(a);
    }
    for (const auto& u : game.own(actor, FRONT)) {
        Value borrowed = game.card(u).get("borrowed");
        if (borrowed.truthy() && borrowed.get("from") == Value(1 - actor)) pre.stolen.push_back(u);
    }
    static const char* zones[] = {"hand", "front", "back", "grave"};
    for (const auto& person : view["players"].list()) {
        for (const char* zone : zones) {
            Value cards = person.get(zone);
            if (!cards.truthy()) continue;
            for (const auto& c : cards.list()) {
                Value id = c.get("id");
                if (id.truthy()) pre.visible[id.str()] = c.get("base");
            }
        }
    }
    return pre;
}

std::vector<int> advice_avoid(const Game& game, const Observation& obs, const AdvicePre& pre) {
    std::vector<int> bad;
    const List& options = obs.options;
    if (obs.context["phase"] == Value("cost")) {
        std::unordered_map<std::string, Value> bases;
        const Value& me = obs.view["players"].list()[obs.view["you"].as_int()];
        Value hand = me.get("hand");
        if (hand.truthy())
            for (const auto& c : hand.list()) {
                Value id = c.get("id");
                if (id.truthy()) bases[id.str()] = c.get("base");
            }
        std::vector<int> tiers(options.size(), -1);
        int weakest = -1;
        for (size_t n = 0; n < options.size(); n++) {
            Value value = options[n].get("value");
            if (!value.is_str()) continue;
            auto it = bases.find(value.str());
            if (it == bases.end() || !it->second.is_str()) continue;
            tiers[n] = tier_of(it->second.str());
            weakest = std::max(weakest, tiers[n]);
        }
        for (size_t n = 0; n < options.size(); n++) if (weakest >= 0 && tiers[n] >= 0 && tiers[n] < weakest) bad.push_back(static_cast<int>(n));
    } else {
        for (size_t n = 0; n < options.size(); n++) {
            const Value& option = options[n];
            Value plans = option.get("_plans");
            bool all_bad = true;
            if (plans.truthy()) {
                for (const auto& plan : plans.list()) if (!bad_plan(game, plan, pre)) { all_bad = false; break; }
            } else all_bad = bad_plan(game, option, pre);
            if (all_bad) bad.push_back(static_cast<int>(n));
        }
    }
    if (bad.size() >= options.size()) bad.clear();
    return bad;
}

std::vector<std::pair<int, int>> advice_recommend(const Game& game, const Observation& obs, const AdvicePre& pre,
                                                  const std::vector<std::string>& hold_bases) {
    std::vector<std::pair<int, int>> out;
    Value phase = obs.context.get("phase");
    if (!(phase == Value("root") || phase == Value("plan"))) return out;
    const bool hold = hold_moment(game, obs, pre);
    const bool wait = club_six_wait(game, obs, pre);
    const bool held = hold_wait(game, obs, pre, hold_bases);
    for (size_t n = 0; n < obs.options.size(); n++) {
        const Value& option = obs.options[n];
        Value plans = option.get("_plans");
        int rule = 0;
        if (plans.truthy()) {
            for (const auto& plan : plans.list()) {
                rule = recommended(game, obs.actor, obs.view, pre, plan, hold);
                if (rule) break;
            }
        } else rule = recommended(game, obs.actor, obs.view, pre, option, hold);
        // Keep the club six for the attack / a held card until the opponent acts: every other option without a rule
        // of its own is recommended (neither rule marks the other's kept play).
        if (!rule && (wait || held)) {
            const bool kept = (wait && six_discard(game, option, pre)) || (held && held_play(game, option, pre, hold_bases));
            if (!kept) rule = wait ? RULE_CLUB_SIX_WAIT : RULE_HOLD_WAIT;
        }
        if (rule) out.emplace_back(static_cast<int>(n), rule);
    }
    return out;
}

}  // namespace xz
