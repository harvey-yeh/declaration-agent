// Port of f191_ai_player.Opponent.assess and choose_prompt. See hell.hpp.
#include <map>
#include "cards.hpp"
#include "hell_util.hpp"
#include "profile.hpp"

namespace xz::hell {
using namespace py;

Value code_in_label(const std::string& text);   // hell_bot.cpp code_in (exported below)

double Bot::assess(const Value& v, const Value& a) const {
    ScopeTimer timer_(P_HELL_ASSESS);
    int64_t i = at(v, "you").as_int(); const Value& p = item(at(v, "players"), i); const Value& q = item(at(v, "players"), 1 - i);
    Value top = T(at(v, "stack")) ? item(at(v, "stack"), -1) : Value();
    CardIndex known;
    for (const Value* person : {&p, &q})
        for (const char* z : {"hand", "front", "back", "grave"})
            if (const Value* zone = person->dict().find(z)) index_cards(known, *zone, true);
    static const Value EMPTY{Dict{}};
    auto lookup_id = [&](const Value& id) -> const Value& { return py::lookup(known, id, EMPTY); };
    const Value& c = lookup_id(a.get("card"));
    std::string base = c.get("base", "").str(); const std::string kind = at(a, "type").str();
    const Value& target = lookup_id(a.get("target"));
    if (is(a.get("mode"), "builtin")) base = "C5";
    double score = position(project(v, a)) - position(v);
    const Value& weight = at(profile, "weights");
    if (kind == "end") return .1;
    auto value_of = [&](const Value& id) { return value(*known.at(id.str())); };
    auto known_has = [&](const Value& id) { return id.is_str() && known.count(id.str()) > 0; };
    if (kind == "set") {
        score = one_of(at(c, "category"), {"trap", "counter"}) ? 2.5 : -.8;
        score -= std::max<int64_t>(0, static_cast<int64_t>(at(p, "back").len()) - 2) * 2;
        if (at(p, "hand").len() > 6) score += 2;
        bool refill = false;
        for (auto& t : at(p, "hand").list()) if (is(at(t, "base"), "CA")) { refill = true; break; }
        if (!one_of(at(c, "category"), {"trap", "counter"}) && refill && at(p, "hand").len() <= 5 && at(p, "back").len() < 4)
            score += tactic_weight("stash_before_refill") * .6;
    } else if (kind == "summon") {
        score += 2;
        double spent = 0;
        for (auto& u : a.get_list("materials")) if (known_has(u)) spent += value_of(u) * .5;
        score -= spent;
        bool split = false, partner = false;
        for (auto& t : at(p, "hand").list()) if (one_of(at(t, "base"), {"S3", "C3"})) { split = true; break; }
        if (split)
            for (auto& t : at(p, "hand").list())
                if (at(t, "suit") == at(c, "suit") && is(at(t, "category"), "monster") && at(t, "id") != at(c, "id")) { partner = true; break; }
        if (split && partner) score += tactic_weight("fusion_setup") * F(at(weight, "combo")) * .35;
        if (T(at(q, "front"))) {
            bool ready = false;
            for (auto& t : at(q, "back").list()) if (T(t.get("ready"))) { ready = true; break; }
            if (ready) score -= tactic_weight("coffin_starvation") * .35;
        }
    } else if (kind == "attack") {
        if (!T(target)) {
            score += 3;
            if (F(at(q, "hp")) == 1) score += tactic_weight("direct_lethal");
        } else {
            score += 2;
            if (at(q, "front").len() == 1) score += tactic_weight("clear_before_direct") * .4;
            if (at(q, "front").len() == 1) {
                bool ready = false, monster = false;
                for (auto& t : at(q, "back").list()) if (T(t.get("ready"))) { ready = true; break; }
                if (ready) for (auto& t : at(p, "hand").list()) if (is(at(t, "category"), "monster")) { monster = true; break; }
                if (ready && monster) score += tactic_weight("coffin_starvation") * .4;
            }
            if (c.get("attack") == target.get("attack")) score -= value(c) * .25;
        }
        for (auto& t : at(q, "back").list())
            if (T(t.get("ready")) && !T(t.get("active"))) { score += tactic_weight("avoid_reflect") * F(at(weight, "risk")); break; }
    } else if (kind == "release_domain") {
        bool big = false;
        for (auto& t : at(q, "front").list()) if (one_of(at(t, "rank"), {"9", "10"})) { big = true; break; }
        score = big ? -8 : -1;
    } else if (kind == "play") {
        double spent = 0;
        for (auto& u : a.get_list("cost")) if (known_has(u)) spent += value_of(u) * .35;
        score -= spent;
        if (one_of(base, {"H2", "HK", "DK"})) {
            if (T(top) && at(top, "actor") == Value(i) && !T(a.get("target"))) return -1000;
            if (T(a.get("target"))) {
                bool own_target = false;
                for (const char* z : {"front", "back"}) for (auto& t : at(p, z).list()) if (at(t, "id") == at(a, "target")) own_target = true;
                if (own_target) {
                    if (base == "H2" && T(target.get("used")) && (T(target.get("fusion")) || T(target.get("ritual")))) return score + 18;
                    return -1000;
                }
                score += T(target.get("hidden")) ? 8 : 0;
            }
            double threat = 8;
            if (T(top)) {
                static const std::map<std::string, double> by_kind{{"attack", 3}, {"arrival", 24}, {"fusion", 20}, {"summon", 8}, {"draw", 6}, {"play", 10}};
                const Value& k = at(top, "kind"); threat = 5;
                if (k.is_str()) { auto it = by_kind.find(k.str()); if (it != by_kind.end()) threat = it->second; }
            }
            if (T(top) && one_of(top.get("base"), {"HJ", "HK", "DK", "H2", "S4", "C4", "S5", "SK"})) threat += 10;
            if (T(top) && is(at(top, "kind"), "attack") && F(at(p, "hp")) == 1) threat += 100;
            if (T(top) && one_of(top.get("base"), {"HK", "DK", "H2"})) {
                const List& stack = at(v, "stack").list(); bool own_play = false;
                for (size_t k = 0; k + 1 < stack.size(); k++)
                    if (at(stack[k], "actor") == Value(i) && one_of(at(stack[k], "kind"), {"play", "arrival", "fusion"})) { own_play = true; break; }
                if (own_play) threat += 10;
            }
            score += threat * tactic_weight("counter_threat") / 18;
        } else if (base == "C6") {
            if (!T(top) || !is(at(top, "kind"), "attack")) return -20;
            score += 5 + static_cast<double>(at(q, "front").len()) * 2 + (F(at(p, "hp")) == 1 ? 100 : 0);
        } else if (base == "HJ") score += static_cast<double>(at(q, "front").len()) * 3 + 5;
        else if (base == "DJ") {
            double n = T(top) ? F(top.get("count", 2)) : 2;
            score += n * 4 - 3;
        } else if (base == "DQ") score += 14 - value(target) * .5;
        else if (base == "H3") score += F(at(p, "deck")) >= 2 ? 3 : -1000;
        else if (base == "D3") score += F(at(p, "deck")) >= 3 ? 2 : -1000;
        else if (base == "CA") score += static_cast<double>(std::max<int64_t>(0, 4 - static_cast<int64_t>(at(p, "hand").len()) + 1) - std::max<int64_t>(0, 4 - at(q, "hand_count").as_int()));
        else if (base == "HA") score += F(at(p, "hp")) <= 3 ? 5 : -3;
        else if (base == "DA") {
            score += F(at(p, "hp")) <= 3 ? 5 : -5;
            bool used = false;
            for (auto& u : a.get_list("materials")) if (T(lookup_id(u).get("attacked"))) { used = true; break; }
            if (used) score += tactic_weight("used_equipment_heal") * .4;
        } else if (base == "S5") {
            int64_t immediate = 0;
            for (auto& t : at(p, "front").list()) if (!T(t.get("no_attack")) && !T(t.get("passive"))) immediate++;
            if (!immediate) return -30;
            score += static_cast<double>(immediate) * 4 - 2;
        } else if (base == "SK") score += static_cast<double>(at(p, "front").len()) * 3 - 4;
        else if (one_of(base, {"S3", "C3"})) {
            if (is(a.get("mode"), "split")) {
                if (in(at(p, "front").list(), target)) score += F(target.get("used", 0)) > 0 ? 7 : -8;
                else {
                    bool recover = false;
                    for (const char* z : {"hand", "back"}) for (auto& t : at(p, z).list()) if (one_of(at(t, "base"), {"H4", "S2", "C2"})) recover = true;
                    if (recover && one_of(target.get("base"), {"S9", "S10"})) score += tactic_weight("revive_enemy_fusion") * .6;
                    else score -= 10;
                }
            } else {
                score += tactic_weight("fusion_arrival") * .4;
                const List& stack = at(v, "stack").list(); Value incoming;
                for (auto it = stack.rbegin(); it != stack.rend(); ++it)
                    if (one_of(it->get("base"), {"S4", "C4"}) && at(*it, "actor") != Value(i)) { incoming = *it; break; }
                Value result = a.get("result", "");
                if (T(incoming) && in(a.get_list("materials"), incoming.get("target")) && result.str().compare(0, 1, "S") == 0)
                    score += tactic_weight("fusion_escape_steal");
            }
        } else if (base == "D2") score += is(a.get("mode"), "ritual") ? 10 : 3;
        else if (one_of(base, {"H5", "D5"})) {
            double enemy_max = 0; bool any = false;
            for (auto& t : at(q, "front").list()) { double x = F(at(t, "attack")); if (!any || x > enemy_max) enemy_max = x; any = true; }
            if (!any) enemy_max = 0;
            if (is(a.get("mode"), "shield") && at(v, "turn") == Value(i)) score += T(target) && enemy_max >= F(target.get("attack", 0)) ? 1 : -2;
            else score += T(target) && F(target.get("attack", 0)) <= enemy_max && enemy_max < F(target.get("attack", 0)) + 5 ? 5 : -1;
        } else if (base == "C5" || is(a.get("mode"), "builtin")) score += static_cast<double>(at(q, "front").len()) * 4 - 2;
        else if (one_of(base, {"H4", "D4", "S2", "C2"})) {
            if (T(a.get("name"))) {
                const std::string guessed = at(a, "name").str();
                score += value(Value(guessed)) * .8 - 2;
                if (base == "H4" && natural(guessed) == "monster") score += static_cast<double>(to_int(Value(guessed.substr(1)))) * .6 + 3;
            }
            if (is(target.get("base"), "C6") && base == "D4") score += 4;
            if (one_of(base, {"S2", "C2"}) && is(target.get("base"), "CQ")) {
                bool steal = false, domain = false;
                for (auto& f : at(v, "stack").list()) if (one_of(f.get("base"), {"S4", "C4"}) && at(f, "actor") != Value(i)) { steal = true; break; }
                if (steal) for (auto& t : at(p, "back").list()) if (is(t.get("base"), "HQ") && T(t.get("active"))) { domain = true; break; }
                if (steal && domain) score += tactic_weight("covered_recovery");
            }
        } else if (one_of(base, {"SJ", "CJ"})) score += T(at(q, "front")) ? 3 : 0;
        else if (base == "HQ") {
            int64_t big = 0;
            for (auto& t : at(q, "front").list()) if (one_of(at(t, "rank"), {"9", "10"})) big++;
            score += static_cast<double>(big) * 5 - 3;
        } else if (base == "CQ") {
            score += T(a.get("suit")) ? tactic_weight("definition_fission") * .25 : -2;
            if (is(a.get("category"), "monster") && is(target.get("base"), "HQ")) score += tactic_weight("covered_recovery");
        } else if (base == "SQ") score += 3;
        else if (base == "SA") score += 5;
        else if (base == "CK")
            score += F(at(q, "hand_count")) > F(at(q, "deck")) && F(at(p, "hand").len()) - 1 <= F(at(p, "deck")) ? 15 : -4;
    }
    // No difficulty knowingly spends its final life point or draws past its own deck.
    Value forecast = project(v, a);
    const Value& mine = item(at(forecast, "players"), i);
    if (F(at(mine, "hp")) <= 0 || F(at(mine, "deck")) < 0) score = -10000;
    if (T(profile.get("resource_planning")) && score > -1000) {
        score += action_adjustment(v, a);
        Value token = action_token(v, a);
        std::map<std::string, int64_t> pool;
        for (const char* z : {"hand", "front", "back", "grave"})
            if (const Value* zone = p.dict().find(z); zone && zone->truthy())
                for (auto& x : zone->list()) if (T(x.get("base"))) pool[at(x, "base").str()]++;
        for (auto& line : learned_lines) {
            const Value& first = item(at(line, "steps"), 0);
            bool same = true;
            for (const char* k : {"type", "base", "mode", "result"}) if (!same_field(token, first, k)) { same = false; break; }
            if (!same) continue;
            bool enough = true;
            for (auto& req : at(line, "requirements").dict().items) {
                auto it = pool.find(req.first);
                if ((it == pool.end() ? 0 : it->second) < req.second.as_int()) { enough = false; break; }
            }
            if (!enough) continue;
            score += std::min(2.0, F(at(line, "wins")) / std::max(1.0, F(at(line, "uses"))) * 2);
            break;
        }
    }
    return score;
}

List Bot::choose_prompt(const Value& v) const {
    const Value& q = at(v, "prompt"); const List& opts = at(q, "options").list();
    int64_t minimum = at(q, "minimum").as_int(); const std::string& text = at(q, "text").str();
    auto has = [&](const char* needle) { return text.find(needle) != std::string::npos; };
    for (auto& o : opts) if (is(at(o, "value"), "whole_domain")) return List{Value("whole_domain")};
    Dict by_id;
    for (auto& person : at(v, "players").list())
        for (const char* z : {"hand", "front", "back", "grave"})
            for (auto& c : or_list(get(person, z))) if (T(c.get("base"))) by_id.set(at(c, "id").str(), c);
    auto value_of = [&](const Value& o) {
        Value fallback = code_in_label(at(o, "label").str());
        if (!T(fallback)) fallback = Value("");
        const Value& key = at(o, "value");
        Value card = key.is_str() ? by_id.get(key.str(), fallback) : fallback;
        return value(card);
    };
    if (has("儀式代價")) {
        const Value& p = item(at(v, "players"), at(v, "you").as_int());
        int64_t n = std::min<int64_t>(2, std::max<int64_t>(0, at(p, "deck").as_int() - 5));
        return List{Value(std::to_string(n))};
    }
    if (has("天降奇兵")) return opts.empty() ? List{} : List{at(opts[0], "value")};
    if (has("同意對手")) return List{Value(difficulty != "easy" ? "oppose" : "agree")};
    if (has("是否令域") || has("是否連域整張")) return List{at(item(at(q, "options"), 0), "value")};
    if (has("域離場")) return List{};
    if (has("域對惑心")) return List{Value("block")};
    if (has("免於破壞")) {
        if (difficulty == "easy" || opts.empty()) return List{};
        size_t best = 0; double low = value_of(opts[0]);
        for (size_t k = 1; k < opts.size(); k++) { double x = value_of(opts[k]); if (x < low) { low = x; best = k; } }
        return List{at(opts[best], "value")};
    }
    if (has("放棄一種")) {
        for (auto& o : opts) if (is(at(o, "value"), "H")) return List{Value("H")};
        return List{at(item(at(q, "options"), 0), "value")};
    }
    if (minimum == 0) return List{};
    bool low = has("捨棄") || has("捨二") || has("輪迴持有者");
    List ranked = sorted(opts, value_of, !low);
    List out;
    for (int64_t k = 0; k < minimum && k < static_cast<int64_t>(ranked.size()); k++) out.push_back(at(ranked[k], "value"));
    return out;
}

}  // namespace xz::hell
