// Port of f191_combo_book.py and f191_ai_player.Opponent (hell difficulty paths). See hell.hpp.
#include <map>
#include <set>
#include "cards.hpp"
#include "hell_util.hpp"
#include "profile.hpp"

namespace xz::hell {
using namespace py;

// ---------------------------------------------------------------- json.dumps(sort_keys=True) for equality
static void key_into(std::string& out, const Value& v) {
    switch (v.v.index()) {
        case 0: out += "null"; break;
        case 1: out += std::get<bool>(v.v) ? "true" : "false"; break;
        case 2: out += std::to_string(std::get<int64_t>(v.v)); break;
        case 3: { char buffer[40]; std::snprintf(buffer, sizeof buffer, "%.17g", std::get<double>(v.v)); out += buffer; out += 'f'; break; }
        case 4: out += '"'; for (char c : std::get<std::string>(v.v)) { if (c == '"' || c == '\\') out += '\\'; out += c; } out += '"'; break;
        case 5: { out += '['; bool first = true; for (const auto& x : std::get<List>(v.v)) { if (!first) out += ','; first = false; key_into(out, x); } out += ']'; break; }
        default: {
            std::vector<const std::pair<std::string, Value>*> items;
            for (const auto& kv : std::get<Dict>(v.v).items) items.push_back(&kv);
            std::sort(items.begin(), items.end(), [](auto* x, auto* y) { return x->first < y->first; });
            out += '{'; bool first = true;
            for (auto* kv : items) { if (!first) out += ','; first = false; key_into(out, Value(kv->first)); out += ':'; key_into(out, kv->second); }
            out += '}';
        }
    }
}
std::string json_key(const Value& v) { std::string out; key_into(out, v); return out; }

// ---------------------------------------------------------------- f191_combo_book
namespace {
using Group = std::vector<std::string>;
struct Pattern { const char* id; std::vector<Group> groups; double bonus; const char* condition; };

std::vector<std::string> monsters() {
    std::vector<std::string> out;
    for (const char* s : {"S", "H", "C", "D"}) for (int r = 6; r < 11; r++) out.push_back(std::string(s) + std::to_string(r));
    return out;
}
const Group BLACK3{"S3", "C3"}, BLACK2{"S2", "C2"}, EQUIP{"H5", "D5"}, COUNTER{"H2", "HK", "DK"};
Group join(Group a, const Group& b) { a.insert(a.end(), b.begin(), b.end()); return a; }

const std::vector<Pattern>& patterns() {
    static const Group M = monsters();
    static const std::vector<Pattern> all{
        {"define_backrow_split", {{"CQ"}, {"SA", "S2", "S4", "S5", "SQ", "SK", "HA", "H3", "H4", "H5"}, BLACK3}, 7, nullptr},
        {"burst", {{"S5"}, M, M}, 7, nullptr},
        {"spear_sweep", {EQUIP, {"C5"}, M}, 7, nullptr},
        {"spear_break", {EQUIP, M}, 3, nullptr},
        {"fusion_s", {BLACK3, {"S6", "S7", "S8"}, {"S6", "S7", "S8"}}, 6, nullptr},
        {"fusion_h", {BLACK3, {"H6", "H7", "H8"}, {"H6", "H7", "H8"}}, 6, nullptr},
        {"fusion_s10", {BLACK3, {"S6", "S7", "S8", "S9"}, {"S6", "S7", "S8", "S9"}, {"S6", "S7", "S8", "S9"}}, 8, nullptr},
        {"fusion_h10", {BLACK3, {"H6", "H7", "H8", "H9"}, {"H6", "H7", "H8", "H9"}, {"H6", "H7", "H8", "H9"}}, 8, nullptr},
        {"split_reset", {BLACK3}, 7, "used_fusion"},
        {"god_reset", {{"H2"}}, 7, "used_fusion"},
        {"define_split", {{"CQ"}, BLACK3}, 8, "big_front"},
        {"define_diamond", {{"CQ"}}, 5, "ten_front"},
        {"revive_fusion", {{"H4"}}, 5, "grave_fusion"},
        {"recover_fusion", {BLACK2}, 5, "grave_black3"},
        {"recover_counter", {BLACK2}, 5, "grave_god"},
        {"heal_answer", {{"HA", "DA"}, COUNTER}, 5, nullptr},
        {"used_fodder", {{"DA"}}, 4, "spent_assets"},
        {"stash_refill", {{"CA"}, join(join(BLACK2, EQUIP), COUNTER)}, 4, nullptr},
        {"special_exchange", {{"CQ"}, {"SQ"}}, 5, nullptr},
        {"time_burst", {{"SK"}, {"S5"}, M}, 8, nullptr},
        {"ritual", {{"D2"}, {"D6", "D7", "D8", "D9"}, {"D6", "D7", "D8", "D9"}, {"D6", "D7", "D8", "D9"}}, 8, nullptr},
        {"ritual_deploy", {{"D2"}, {"D6", "D7", "D8"}, M}, 5, nullptr},
        {"coffin", {{"DQ"}, M}, 4, nullptr},
        {"domain_conversion", {{"HQ"}, {"CQ"}}, 4, nullptr},
        {"mirror_resources", {{"SA"}, join(BLACK2, {"H3", "D3"})}, 4, nullptr},
    };
    return all;
}

double resource(const Value& base, double fallback = 1.4) {
    static const std::map<std::string, double> table{
        {"H2", 3.8}, {"HK", 2.7}, {"DK", 2.7}, {"S2", 3.2}, {"C2", 3.2}, {"S3", 3.5}, {"C3", 3.5}, {"CQ", 3.8}, {"H4", 3.0},
        {"D4", 2.1}, {"S5", 3.1}, {"SK", 3.5}, {"C6", 3.6}, {"HJ", 3.3}, {"DJ", 2.5}, {"DQ", 2.4}, {"HQ", 2.5}, {"H5", 1.9},
        {"D5", 1.9}, {"C5", 2.4}, {"H3", 2.2}, {"D3", 2.0}, {"CA", 2.0}, {"HA", 2.2}, {"DA", 2.8}, {"SA", 2.8}, {"SQ", 2.5}};
    if (!base.is_str()) return fallback;
    auto it = table.find(base.str());
    return it == table.end() ? fallback : it->second;
}

bool condition_met(const Value& p, const char* name) {
    const Value& front = at(p, "front"); List grave = or_list(get(p, "grave"));
    if (!name) return true;
    std::string n = name;
    if (n == "used_fusion") { for (auto& c : front.list()) if ((T(c.get("fusion")) || T(c.get("ritual"))) && T(c.get("used", 0))) return true; return false; }
    if (n == "big_front") { for (auto& c : front.list()) if (one_of(at(c, "rank"), {"9", "10"})) return true; return false; }
    if (n == "ten_front") { for (auto& c : front.list()) if (is(at(c, "rank"), "10")) return true; return false; }
    if (n == "grave_fusion") { for (auto& c : grave) if (one_of(at(c, "base"), {"S9", "S10", "H9", "H10"})) return true; return false; }
    if (n == "grave_black3") { for (auto& c : grave) if (one_of(at(c, "base"), {"S3", "C3"})) return true; return false; }
    if (n == "grave_god") { for (auto& c : grave) if (is(at(c, "base"), "H2")) return true; return false; }
    if (n == "spent_assets") {
        for (auto& c : front.list()) if (F(c.get("used", 0)) >= F(c.get("attacks", 1))) return true;
        for (auto& c : at(p, "back").list()) if (is(c.get("mode"), "spear") && T(c.get("attacked"))) return true;
        return false;
    }
    return false;
}

int coverage(const Pattern& pattern, const Value& p) {
    std::map<std::string, int64_t> counts;
    for (const char* z : {"hand", "front", "back"})
        for (auto& c : or_list(get(p, z))) if (T(c.get("base"))) counts[at(c, "base").str()]++;
    std::vector<const Group*> groups;
    for (auto& g : pattern.groups) groups.push_back(&g);
    std::stable_sort(groups.begin(), groups.end(), [](const Group* a, const Group* b) { return a->size() < b->size(); });
    int found = 0;
    for (const Group* alternatives : groups) {
        const std::string* code = nullptr;
        for (auto& b : *alternatives) if (counts[b] > 0) { code = &b; break; }
        if (code) { counts[*code]--; found++; }
    }
    return found;
}
}  // namespace

double reserve_value(const Value& v, int64_t player) {
    const Value& p = item(at(v, "players"), player); Value hand = get(p, "hand");
    double hp = F(at(p, "hp"));
    auto price = [&](const Value& c) {
        const Value& b = at(c, "base");
        double factor = one_of(b, {"H2", "S5", "SK"}) && hp <= 2 ? .35 : one_of(b, {"HK", "DK", "S4", "C4", "HQ"}) && hp <= 1 ? .4 : 1;
        return resource(b) * factor;
    };
    double value;
    if (hand.is_none()) value = F(at(p, "hand_count")) * 1.8;
    else { value = 0; for (auto& c : hand.list()) value += price(c); }
    double backs = 0;
    for (auto& c : at(p, "back").list()) {
        if (!T(c.get("base")) || T(c.get("active"))) continue;
        backs += resource(at(c, "base")) * .85 + (T(c.get("ready")) && one_of(c.get("category"), {"trap", "counter"}) ? .8 : 0);
    }
    value += backs;
    double potential = 0;
    for (auto& pattern : patterns()) {
        if (!condition_met(p, pattern.condition)) continue;
        int count = coverage(pattern, p), total = static_cast<int>(pattern.groups.size());
        if (count == total) potential += pattern.bonus;
        else if (total >= 3 && count == total - 1) potential += pattern.bonus * .25;
    }
    value += std::min(18.0, potential) * .55;
    double fronts = 0;
    for (auto& c : at(p, "front").list())
        fronts += T(c.get("fusion")) && is(at(c, "suit"), "S") ? 2.5 : T(c.get("ritual")) ? 1.5 : 0;
    value += fronts;
    return value;
}

double commitment(const Value& p, const Value& card) {
    double total = 0;
    for (auto& pattern : patterns()) {
        if (!condition_met(p, pattern.condition)) continue;
        bool member = false;
        for (auto& group : pattern.groups) {
            const Value& b = at(card, "base");
            if (b.is_str() && std::find(group.begin(), group.end(), b.str()) != group.end()) { member = true; break; }
        }
        if (!member) continue;
        if (coverage(pattern, p) >= std::max<int64_t>(1, static_cast<int64_t>(pattern.groups.size()) - 1)) total += pattern.bonus * .35;
    }
    return std::min(8.0, total);
}

double action_adjustment(const Value& v, const Value& a) {
    int64_t i = at(v, "you").as_int(); const Value& p = item(at(v, "players"), i); const Value& q = item(at(v, "players"), 1 - i);
    CardIndex cards;
    for (const Value* person : {&p, &q})
        for (const char* z : {"hand", "front", "back", "grave"})
            if (const Value* zone = person->dict().find(z)) index_cards(cards, *zone, true);
    static const Value EMPTY{Dict{}};
    const Value& card = lookup(cards, a.get("card"), EMPTY);
    Value base = card.get("base");
    const Value& target = lookup(cards, a.get("target"), EMPTY);
    int64_t ready = 0;
    for (auto& c : at(p, "front").list()) if (!T(c.get("passive")) && F(c.get("used", 0)) < F(c.get("attacks", 1))) ready++;
    if (!is(at(a, "type"), "play")) return 0;
    if (one_of(base, {"H5", "D5"}) && is(a.get("mode", "spear"), "spear")) {
        double threshold = 0; bool any = false;
        for (auto& c : at(q, "front").list()) { double x = F(at(c, "attack")); if (!any || x > threshold) threshold = x; any = true; }
        if (!any) threshold = 0;
        double t_attack = F(target.get("attack", 0));
        if (!T(target) || F(target.get("used", 0)) >= F(target.get("attacks", 1)) || !(t_attack <= threshold && threshold < F(target.get("attack", 0)) + 5)) {
            bool has_da = false;
            for (auto& c : at(p, "hand").list()) if (is(at(c, "base"), "DA")) { has_da = true; break; }
            return has_da && F(at(p, "hp")) <= 3 ? -3 : -14;
        }
    }
    if (is(base, "S5") && ready < 2) return -14;
    if (is(base, "SK")) {
        bool used = false;
        for (auto& c : at(p, "front").list()) if (T(c.get("used"))) { used = true; break; }
        if (!used && !T(at(p, "normal"))) return -22;
    }
    if (one_of(base, {"S4", "C4"}) && F(at(q, "hp")) > 3) return -10;
    if (one_of(base, {"HA", "DA"}) && F(at(p, "hp")) >= 6) return -8;
    if ((is(base, "C5") || is(a.get("mode"), "builtin")) && at(q, "front").len() < 2) return -16;
    return 0;
}

bool purposeful_stash(const Value& p, const Value& card) {
    if (one_of(at(card, "category"), {"trap", "counter"}) || at(p, "hand").len() >= 6) return true;
    for (const char* z : {"hand", "back"})
        for (auto& c : at(p, z).list()) if (one_of(at(c, "base"), {"CA", "CQ", "CK", "SQ"})) return true;
    bool big = false;
    for (auto& c : at(p, "hand").list()) if (is(at(c, "category"), "monster") && one_of(at(c, "rank"), {"9", "10"})) { big = true; break; }
    return big && at(p, "hand").len() <= 5;
}

Value action_token(const Value& v, const Value& a) {
    const Value& own = item(at(v, "players"), at(v, "you").as_int());
    CardIndex known;
    for (auto& person : at(v, "players").list())
        for (const char* z : {"hand", "front", "back", "grave"})
            if (const Value* zone = person.dict().find(z)) index_cards(known, *zone, true);
    static const Value EMPTY{Dict{}};
    const Value& card = lookup(known, a.get("card"), EMPTY);
    const Value& target = lookup(known, a.get("target"), EMPTY);
    Dict token;
    for (const char* k : {"type", "mode", "result", "arrival", "suit", "category"}) if (a.has(k)) token.set(k, at(a, k));
    if (T(card)) token.set("base", at(card, "base"));
    if (T(target)) {
        token.set("target_base", at(target, "base"));
        bool own_target = false;
        for (const char* z : {"hand", "front", "back", "grave"}) {
            const Value* zone = own.dict().find(z);
            if (!zone || !zone->truthy()) continue;
            for (auto& c : zone->list()) if (at(c, "id") == at(target, "id")) { own_target = true; break; }
        }
        token.set("target_own", own_target);
    }
    if (T(a.get("cost"))) token.set("cost_count", static_cast<int64_t>(at(a, "cost").len()));
    return Value(std::move(token));
}

std::string view_key(const Value& v) {
    static const char* fields[] = {"id", "base", "suit", "rank", "category", "attack", "used", "attacks", "active", "ready", "mode", "passive", "no_attack", "hidden", "equip"};
    List people;
    for (auto& p : at(v, "players").list()) {
        Dict entry;
        for (const char* k : {"hp", "normal", "deck", "hand_count", "grave_count"}) entry.set(k, at(p, k));
        for (const char* zone : {"hand", "front", "back", "grave"}) {
            if (get(p, zone).is_none()) { entry.set(zone, Value()); continue; }
            List cards;
            for (auto& c : at(p, zone).list()) {
                Dict fieldsOf;
                for (const char* k : fields) if (c.has(k)) fieldsOf.set(k, at(c, k));
                cards.push_back(Value(std::move(fieldsOf)));
            }
            entry.set(zone, Value(std::move(cards)));
        }
        people.push_back(Value(std::move(entry)));
    }
    const List& log = at(v, "log").list();
    List tail(log.size() > 8 ? log.end() - 8 : log.begin(), log.end());
    return json_key(Value(List{at(v, "turn"), at(v, "round"), Value(std::move(people)), at(v, "effects"), Value(std::move(tail))}));
}

// ---------------------------------------------------------------- f191_ai_player.Opponent
Knowledge knowledge_from(const Value& data) {
    Knowledge k;
    k.cards = at(data, "cards"); k.tactics = at(data, "tactics"); k.profiles = at(data, "profiles"); k.lines = at(data, "lines").list();
    return k;
}

Bot::Bot(const Knowledge& knowledge, const std::string& match_id_, int player_, long long seed, double budget, std::shared_ptr<Clock> clock_)
    : match_id(match_id_), player(player_), cards(knowledge.cards), tactics(knowledge.tactics), learned_lines(knowledge.lines),
      rng(seed), clock(std::move(clock_)) {
    profile = at(knowledge.profiles, "hell");
    profile.dict().set("search_seconds", budget); profile.dict().set("reaction_seconds", budget * .4); profile.dict().set("delay", 0);
    memory = dict({{"known", Value(Dict{})}, {"possible_grave", Value(List{})}, {"previous_front", Value(List{})}, {"log_seen", Value(List{})}, {"decisions", 0}});
    search_stats = Value(Dict{});
}

double Bot::value(const Value& c) const {
    auto lookup = [&](const Value& code) -> double {
        if (code.is_str()) if (const Value* entry = cards.dict().find(code.str())) return F(entry->get("value", 4));
        return 4;
    };
    if (c.is_str()) return lookup(c);
    return lookup(c.get("base")) + (T(c.get("fusion")) || T(c.get("ritual")) ? 2 : 0);
}

// f191_ai_player.code_in: first [SHCD](10|[A2-9JQK]) followed by whitespace (Python \s, Unicode) or the end.
Value code_in_label(const std::string& text) {
    auto space_at = [&](size_t k) -> bool {
        if (k >= text.size()) return true;
        unsigned char c = static_cast<unsigned char>(text[k]);
        if (c == ' ' || (c >= 0x09 && c <= 0x0d) || (c >= 0x1c && c <= 0x1f)) return true;
        auto starts = [&](const char* bytes) { return text.compare(k, std::char_traits<char>::length(bytes), bytes) == 0; };
        if (starts("\xc2\x85") || starts("\xc2\xa0") || starts("\xe1\x9a\x80") || starts("\xe2\x80\xa8") || starts("\xe2\x80\xa9") ||
            starts("\xe2\x80\xaf") || starts("\xe2\x81\x9f") || starts("\xe3\x80\x80")) return true;
        if (k + 2 < text.size() && c == 0xe2 && static_cast<unsigned char>(text[k + 1]) == 0x80) {
            unsigned char d = static_cast<unsigned char>(text[k + 2]);
            if (d >= 0x80 && d <= 0x8a) return true;
        }
        return false;
    };
    for (size_t k = 0; k < text.size(); k++) {
        char s = text[k];
        if (s != 'S' && s != 'H' && s != 'C' && s != 'D') continue;
        if (k + 2 < text.size() + 0 && text.compare(k + 1, 2, "10") == 0 && space_at(k + 3)) return Value(text.substr(k, 3));
        if (k + 1 < text.size()) {
            char r = text[k + 1];
            if ((r == 'A' || (r >= '2' && r <= '9') || r == 'J' || r == 'Q' || r == 'K') && space_at(k + 2)) return Value(text.substr(k, 2));
        }
    }
    return Value();
}

void Bot::observe(const Value& v) {
    int64_t i = at(v, "you").as_int(); const Value& enemy = item(at(v, "players"), 1 - i);
    Dict visible;
    for (auto& person : at(v, "players").list())
        for (const char* zone : {"hand", "front", "back", "grave"})
            for (auto& c : or_list(get(person, zone))) if (T(c.get("base"))) visible.set(at(c, "id").str(), c);
    Value& known = mut(memory, "known");
    for (auto& kv : visible.items) {
        known.dict().set(kv.first, at(kv.second, "base"));
        if (!memory.has("known_owner")) memory.dict().set("known_owner", Value(Dict{}));
        mut(memory, "known_owner").dict().set(kv.first, at(kv.second, "owner"));
    }
    for (auto& frame : at(v, "stack").list())
        for (auto& target : frame.get_list("effect_targets"))
            if (T(target.get("id")) && T(target.get("base"))) {
                const std::string id = at(target, "id").str();
                mut(memory, "known").dict().set(id, at(target, "base"));
                Value owner = get(memory, "known_owner", Value(Dict{})).get(id, at(target, "owner"));
                if (!memory.has("known_owner")) memory.dict().set("known_owner", Value(Dict{}));
                mut(memory, "known_owner").dict().set(id, owner);
            }
    std::set<std::string> own_front;
    for (auto& c : at(item(at(v, "players"), i), "front").list()) own_front.insert(at(c, "id").str());
    // `current` is a Python set: its iteration order (previous_front) depends on string hashing, i.e. on PYTHONHASHSEED.
    // The port (and hell/reference.py) keep the enemy's front order instead; see PORT.md.
    List current;
    for (auto& c : at(enemy, "front").list()) if (!in(current, at(c, "id"))) current.push_back(at(c, "id"));
    std::set<std::string> present_ids;
    for (auto& person : at(v, "players").list())
        for (const char* z : {"front", "hand"})
            for (auto& t : or_list(get(person, z))) present_ids.insert(at(t, "id").str());
    std::set<std::string> publicly_present;
    for (auto& kv : visible.items) if (at(kv.second, "owner") == Value(1 - i) && present_ids.count(at(kv.second, "id").str())) publicly_present.insert(at(kv.second, "base").str());
    List kept;
    for (auto& code : at(memory, "possible_grave").list()) if (!(code.is_str() && publicly_present.count(code.str()))) kept.push_back(code);
    mut(memory, "possible_grave") = Value(std::move(kept));
    const Value previous_front = get(memory, "previous_front", Value(List{}));  // named: a .get() temporary would dangle
    for (auto& uid : previous_front.list()) {
        bool still = false;
        for (auto& x : current) if (x == uid) still = true;
        if (still || (uid.is_str() && own_front.count(uid.str()))) continue;
        Value code = uid.is_str() ? at(memory, "known").get(uid.str()) : Value();
        if (T(code) && !at(memory, "possible_grave").contains(code)) mut(memory, "possible_grave").list().push_back(code);
    }
    mut(memory, "previous_front") = Value(current);
    for (auto& line : v.get_list("log")) {
        if (at(memory, "log_seen").contains(line)) continue;
        mut(memory, "log_seen").list().push_back(line);
        const std::string prefix = at(enemy, "name").str() + " 發動 ";
        if (line.is_str() && line.str().compare(0, prefix.size(), prefix) == 0) {
            Value code = code_in_label(line.str());
            if (T(code) && natural(code.str()) != "monster" && !at(memory, "possible_grave").contains(code)) mut(memory, "possible_grave").list().push_back(code);
        }
    }
    List& seen = mut(memory, "log_seen").list();
    if (seen.size() > 120) seen.erase(seen.begin(), seen.end() - 120);
}

List Bot::cost_cards(const Value& p, const Value& source, int64_t n) const {
    List hand;
    for (auto& c : at(p, "hand").list()) if (at(c, "id") != source) hand.push_back(c);
    double hp = F(at(p, "hp")); bool front = T(at(p, "front")); bool planning = T(profile.get("resource_planning"));
    auto price = [&](const Value& c) {
        double value = this->value(c); const Value& b = at(c, "base");
        if (is(b, "H2") && hp > 2) value += 4;
        if (one_of(b, {"S5", "SK"}) && hp <= 2) value -= 5;
        if (one_of(b, {"H5", "D5"}) && front) value += 3;
        if (is(b, "DA") && hp <= 3) value += 4;
        if (planning) value += commitment(p, c);
        return value;
    };
    List out;
    for (auto& c : sorted(hand, price)) { if (static_cast<int64_t>(out.size()) >= n) break; out.push_back(at(c, "id")); }
    return out;
}

List Bot::candidates(const Value& v, int64_t limit) const {
    ScopeTimer timer_(P_HELL_CANDIDATES);
    int64_t i = at(v, "you").as_int(); const Value& p = item(at(v, "players"), i); const Value& q = item(at(v, "players"), 1 - i);
    const List& hand = at(p, "hand").list(); const List& front = at(p, "front").list();
    Value top = T(at(v, "stack")) ? item(at(v, "stack"), -1) : Value();
    List out; CardIndex known; bool hard = difficulty != "easy";
    for (const char* z : {"hand", "front", "back", "grave"}) index_cards(known, at(p, z), false);
    bool domain = false;
    for (auto& c : at(q, "back").list()) if (is(c.get("base"), "HQ") && T(c.get("active")) && !T(c.get("negated"))) { domain = true; break; }
    auto add = [&](Value a) { if (static_cast<int64_t>(out.size()) < limit) out.push_back(std::move(a)); };
    auto in_front = [&](const Value& c) { return in(front, c); };
    bool my_turn = !T(top) && Value(i) == at(v, "turn");
    if (my_turn) {
        for (auto& c : hand) {
            Value uid = at(c, "id");
            if (is(at(c, "category"), "monster")) {
                if (T(c.get("restricted")) || (domain && to_int(at(c, "rank")) >= 9)) continue;
                bool special = hand.size() == 1 && to_int(at(c, "rank")) >= 9;
                if (!special && T(at(p, "normal"))) continue;
                int64_t n = special || to_int(at(c, "rank")) <= 8 ? 0 : to_int(at(c, "rank")) - 8;
                if (static_cast<int64_t>(front.size()) - n >= 3) continue;
                List low = sorted(front, [&](const Value& x) { return F(at(x, "attack")) + value(x) * .3; });
                if (static_cast<int64_t>(low.size()) >= n) {
                    List materials;
                    for (int64_t k = 0; k < n; k++) materials.push_back(at(low[k], "id"));
                    add(dict({{"type", "summon"}, {"card", uid}, {"materials", Value(materials)}}));
                }
            } else if (at(p, "back").len() < 5) {
                if (T(profile.get("resource_planning")) && !purposeful_stash(p, c)) continue;
                add(dict({{"type", "set"}, {"card", uid}}));
            }
        }
        for (auto& c : front) {
            if (T(c.get("passive")) || T(c.get("no_attack")) || F(at(c, "used")) >= F(at(c, "attacks"))) continue;
            List targets = or_list(at(q, "front"));
            if (targets.empty()) targets.push_back(Value());
            for (auto& t : targets)
                if (!T(t) || F(at(c, "attack")) >= F(at(t, "attack"))) add(dict({{"type", "attack"}, {"card", at(c, "id")}, {"target", T(t) ? at(t, "id") : Value()}}));
        }
        for (auto& c : at(p, "back").list()) if (is(c.get("base"), "HQ") && T(c.get("active"))) add(dict({{"type", "release_domain"}, {"card", at(c, "id")}}));
    }
    for (auto& uidv : at(v, "available").list()) {
        const std::string uid = uidv.str();
        auto found = known.find(uid);
        if (found == known.end()) throw KeyError(uid);   // known[uid]
        const Value& c = *found->second; const std::string base = at(c, "base").str();
        Value a = dict({{"type", "play"}, {"card", uidv}}); double hp = F(at(p, "hp"));
        if (is(at(c, "category"), "monster") && base != "C6") { add(with(a, {{"mode", "builtin"}, {"cost", Value(cost_cards(p, uidv, 1))}})); continue; }
        int hp_cost = one_of(base, {"H2", "S5", "SK"}) ? 2 : one_of(base, {"S4", "C4", "DQ", "HK", "DK"}) ? 1 : 0;
        if (hp_cost >= hp) continue;
        if (one_of(base, {"HK", "DK"}) && T(top) && at(top, "actor") == Value(i)) continue;
        if (one_of(base, {"S2", "C2", "DJ"})) a.dict().set("cost", Value(cost_cards(p, uidv, 2)));
        if (one_of(base, {"HA", "C5"})) a.dict().set("cost", Value(cost_cards(p, uidv, 1)));
        if (one_of(base, {"H5", "D5", "C5"})) {
            List ordered = sorted(front, [&](const Value& x) { return F(at(x, "attack")); }, true);
            for (size_t k = 0; k < ordered.size() && k < 3; k++) {
                if (base != "C5") for (const char* mode : {"spear", "shield"}) add(with(a, {{"target", at(ordered[k], "id")}, {"mode", mode}}));
                else add(with(a, {{"target", at(ordered[k], "id")}, {"mode", ""}}));
            }
            continue;
        }
        if (one_of(base, {"S4", "C4"})) {
            for (auto& t : at(q, "front").list()) if (!(T(t.get("fusion")) && is(at(t, "suit"), "S"))) add(with(a, {{"target", at(t, "id")}}));
            continue;
        }
        if (one_of(base, {"H4", "D4", "S2", "C2"})) {
            bool monster_kind = one_of(base, {"H4", "D4"});
            for (auto& t : at(p, "grave").list()) {
                bool eligible = monster_kind ? is(at(t, "category"), "monster") : !one_of(at(t, "category"), {"monster", "trap", "counter"});
                if (eligible && !(base == "H4" && domain && to_int(at(t, "rank")) >= 9)) add(with(a, {{"target", at(t, "id")}}));
            }
            if (hard) {
                std::set<std::string> present;
                for (const Value* person : {&p, &q}) for (const char* z : {"hand", "front", "back"}) for (auto& x : or_list(get(*person, z))) present.insert(at(x, "id").str());
                List remembered = at(memory, "possible_grave").list();
                Value owners = get(memory, "known_owner", Value(Dict{}));
                for (auto& kv : at(memory, "known").dict().items)
                    if (owners.get(kv.first) == Value(1 - i) && !present.count(kv.first) && !in(remembered, kv.second)) remembered.push_back(kv.second);
                size_t start = remembered.size() > 12 ? remembered.size() - 12 : 0;
                for (size_t k = start; k < remembered.size(); k++) {
                    const std::string code = remembered[k].str(); std::string kind = natural(code);
                    bool eligible = monster_kind ? kind == "monster" : !one_of(kind, {"monster", "trap", "counter"});
                    if (eligible) add(with(a, {{"target_player", 1 - i}, {"target_zone", "grave"}, {"name", code}}));
                }
            }
            continue;
        }
        if (one_of(base, {"H2", "HK", "DK"})) {
            if (T(top) && at(top, "actor") != Value(i)) add(with(a, {{"frame", at(top, "id")}}));
            if (hard) {
                for (auto& t : at(q, "back").list()) if (base == "H2" || T(t.get("active"))) add(with(a, {{"target", at(t, "id")}}));
                if (base == "H2") {
                    for (auto& t : at(q, "front").list()) add(with(a, {{"target", at(t, "id")}}));
                    for (auto& t : front) if ((T(t.get("fusion")) || T(t.get("ritual"))) && T(t.get("used", 0))) add(with(a, {{"target", at(t, "id")}}));
                    for (auto& effect : v.get_list("effects"))
                        if (T(effect.get("source")) && effect.get("actor") == Value(i) && is(at(effect, "kind"), "blocked")) add(with(a, {{"target", at(effect, "source")}}));
                }
            }
            continue;
        }
        if (one_of(base, {"S3", "C3"})) {
            if (T(top) && is(at(top, "kind"), "fusion") && at(top, "actor") != Value(i)) add(with(a, {{"mode", "split"}, {"frame", at(top, "id")}}));
            List both = front; for (auto& t : at(q, "front").list()) both.push_back(t);
            for (auto& t : both) if (T(t.get("fusion"))) add(with(a, {{"mode", "split"}, {"target", at(t, "id")}}));
            if (!domain) {
                List pool;
                for (const List* zone : {&hand, &front}) for (auto& x : *zone) if (is(at(x, "category"), "monster")) pool.push_back(x);
                for (const char* suit : {"S", "H"})
                    for (int n : {2, 3}) {
                        List tribe;
                        for (auto& x : pool) {
                            if (!is(at(x, "suit"), suit)) continue;
                            int64_t r = to_int(at(x, "rank"));
                            if (r == 6 || r == 7 || r == 8 || (n == 3 && r == 9)) tribe.push_back(x);
                        }
                        for (auto& combo : combinations(tribe.size(), n)) {
                            int in_count = 0; std::set<std::string> ranks;
                            for (size_t k : combo) { if (in_front(tribe[k])) in_count++; ranks.insert(at(tribe[k], "rank").str()); }
                            if (in_count == 0 || (n == 3 && ranks.size() < 3)) continue;
                            if (static_cast<int64_t>(front.size()) - in_count >= 3) continue;
                            std::string result = std::string(suit) + (n == 2 ? "9" : "10");
                            List materials; for (size_t k : combo) materials.push_back(at(tribe[k], "id"));
                            if (hard && n == 3) for (const char* arrival : {"front", "back", "hand"}) add(with(a, {{"result", result}, {"materials", Value(materials)}, {"arrival", arrival}}));
                            else add(with(a, {{"result", result}, {"materials", Value(materials)}, {"arrival", "front"}}));
                        }
                    }
            }
            continue;
        }
        if (base == "D2") {
            if (front.size() < 3) {
                for (const char* rank : {"8", "7", "6"}) add(with(a, {{"mode", "deck"}, {"result", std::string("D") + rank}}));
                List diamond;
                for (auto& x : hand) if (is(at(x, "category"), "monster") && is(at(x, "suit"), "D") && !(domain && to_int(at(x, "rank")) >= 9)) diamond.push_back(at(x, "id"));
                if (!diamond.empty()) { diamond.resize(std::min(diamond.size(), 3 - front.size())); add(with(a, {{"mode", "hand"}, {"materials", Value(diamond)}})); }
            }
            List mats;
            for (auto& x : front) if (is(at(x, "suit"), "D") && one_of(at(x, "rank"), {"6", "7", "8", "9"})) mats.push_back(at(x, "id"));
            if (mats.size() == 3 && !domain) add(with(a, {{"mode", "ritual"}, {"materials", Value(mats)}}));
            continue;
        }
        if (base == "DA") {
            List pool = front; for (auto& x : at(p, "back").list()) pool.push_back(x);
            List targets = sorted(pool, [&](const Value& x) {
                return value(x) + (in_front(x) ? F(x.get("attack", 0)) : 0) - (T(x.get("attacked")) && is(x.get("mode"), "spear") ? 9 : 0)
                       - (in_front(x) && F(x.get("used", 0)) >= F(x.get("attacks", 1)) ? 5 : 0);
            });
            List kept; for (auto& x : targets) if (at(x, "id") != uidv) kept.push_back(x);
            targets = kept;
            for (size_t n : {size_t(2), size_t(4)})
                if (targets.size() >= n) { List m; for (size_t k = 0; k < n; k++) m.push_back(at(targets[k], "id")); add(with(a, {{"materials", Value(m)}, {"heal", i}})); }
            if (hard && targets.size() <= 7)
                for (auto& pair : combinations(targets.size(), 2)) {
                    bool spent = false;
                    for (size_t k : pair) { const Value& x = targets[k]; if (T(x.get("attacked")) || (in_front(x) && F(x.get("used", 0)) >= F(x.get("attacks", 1)))) { spent = true; break; } }
                    if (spent) add(with(a, {{"materials", Value(List{at(targets[pair[0]], "id"), at(targets[pair[1]], "id")})}, {"heal", i}}));
                }
            continue;
        }
        if (base == "DQ") {
            if (domain) continue;
            List ordered = sorted(front, [&](const Value& x) { return F(at(x, "attack")); });
            for (size_t k = 0; k < ordered.size() && k < 2; k++)
                for (const char* result : {"C10", "C9", "D9"}) add(with(a, {{"target", at(ordered[k], "id")}, {"result", result}}));
            continue;
        }
        if (base == "CQ") {
            if (!hard) continue;
            bool has_split = false;
            for (const List* zone : {&hand, &at(p, "back").list()}) for (auto& t : *zone) if (one_of(at(t, "base"), {"S3", "C3"})) has_split = true;
            for (auto& t : front) {
                if (one_of(at(t, "rank"), {"9", "10"}) && has_split && !one_of(at(t, "suit"), {"S", "H"}) && hp > 2)
                    add(with(a, {{"target", at(t, "id")}, {"suit", "S"}, {"payment", "hp"}}));
                if (is(at(t, "rank"), "10") && !one_of(at(t, "suit"), {"S", "D"}))
                    add(with(a, {{"target", at(t, "id")}, {"suit", "D"}, {"payment", hp > 4 ? "hp" : "hand"}}));
            }
            for (auto& t : at(q, "front").list()) if (T(t.get("fusion")) && is(at(t, "suit"), "H") && hp > 2) add(with(a, {{"target", at(t, "id")}, {"suit", "C"}, {"payment", "hp"}}));
            for (auto& t : hand) {
                if (at(t, "id") == uidv || !one_of(at(t, "category"), {"spell", "upper"})) continue;
                if (one_of(at(t, "base"), {"H3", "SQ", "SK", "H4", "S3", "C3"})) add(with(a, {{"target", at(t, "id")}, {"category", "special"}, {"payment", hp > 5 ? "hp" : "hand"}}));
            }
            for (auto& t : at(p, "back").list()) {
                if (is(t.get("base"), "HQ") && T(t.get("active")) && front.size() < 3) add(with(a, {{"target", at(t, "id")}, {"category", "monster"}, {"payment", "hand"}}));
                if (is(t.get("base"), "SQ")) add(with(a, {{"target", at(t, "id")}, {"category", "special"}, {"payment", "hand"}}));
            }
            if (T(at(q, "hand_count"))) {
                bool steal = false;
                for (auto& f : at(v, "stack").list()) if (one_of(f.get("base"), {"S4", "C4"}) && at(f, "actor") == Value(i)) { steal = true; break; }
                if (steal) add(with(a, {{"name", "C6"}, {"target_player", 1 - i}, {"target_zone", "hand"}, {"category", "spell"}, {"payment", "hand"}}));
            }
            continue;
        }
        if (base == "HQ") {
            add(a);
            if (hard && hp > 2) {
                List both = at(q, "front").list(); for (auto& t : at(q, "back").list()) both.push_back(t);
                for (auto& t : both) if (T(t.get("active")) || in(at(q, "front").list(), t)) add(with(a, {{"blast", at(t, "id")}}));
            }
            continue;
        }
        if (is(at(c, "category"), "monster") && base != "C6") { a.dict().set("mode", "builtin"); a.dict().set("cost", Value(cost_cards(p, uidv, 1))); }
        if (base == "HA") a.dict().set("heal", i);
        add(a);
    }
    if (my_turn) out.push_back(dict({{"type", "end"}}));
    return out;
}

Value Bot::unit(const std::string& base, const std::string& uid, const Dict& extra) const {
    Value c = describe(dict({{"id", uid}, {"base", base}, {"owner", player}}));
    int64_t rank = is(at(c, "category"), "monster") ? to_int(at(c, "rank")) : 0;
    Value out = with(c, {{"attack", rank + (one_of(base, {"H9", "H10", "D10"}) ? 5 : 0)}, {"used", 0}, {"attacks", 1}});
    return with(out, extra);
}

Value Bot::project(const Value& v, const Value& a) const {
    ScopeTimer timer_(P_HELL_PROJECT);
    Value w = v; int64_t i = at(w, "you").as_int();
    List& players = w.dict().at("players").list();
    Value& p = players.at(static_cast<size_t>(i)); Value& q = players.at(static_cast<size_t>(1 - i));
    Value uid = a.get("card"); Value c;
    for (const char* z : {"hand", "front", "back", "grave"}) {
        bool found = false;
        const Value zone = p.get(z, Value(List{}));   // named: a .get() temporary would dangle in the range-for
        for (auto& x : zone.list()) if (at(x, "id") == uid) { c = x; found = true; break; }
        if (found) break;
    }
    std::string base = T(c) ? at(c, "base").str() : ""; const std::string kind = at(a, "type").str(); Value target = a.get("target");
    if (is(a.get("mode"), "builtin")) base = "C5";
    auto remove = [](Value& person, const Value& u) -> Value {
        for (const char* z : {"hand", "front", "back", "grave"}) {
            Value* zone = person.dict().find(z);
            if (!zone || !zone->truthy()) continue;
            List& cards = zone->list();
            for (size_t k = 0; k < cards.size(); k++)
                if (at(cards[k], "id") == u) {
                    Value found = cards[k];
                    for (size_t m = 0; m < cards.size(); m++) if (cards[m] == found) { cards.erase(cards.begin() + static_cast<long>(m)); break; }
                    return found;
                }
        }
        return Value();
    };
    auto remove_own = [&](const Value& u) { return remove(p, u); };
    auto draw = [](Value& person, int64_t n) {
        mut(person, "hand_count") = Value(at(person, "hand_count").as_int() + n);
        mut(person, "deck") = Value(at(person, "deck").as_int() - n);
    };
    auto add_front = [&](const std::string& code, const Value& entry) -> Value& {
        mut(p, "front").list().push_back(T(entry) ? entry : unit(code));
        return mut(p, "front").list().back();
    };
    auto add_hp = [](Value& person, int64_t n) { mut(person, "hp") = Value(at(person, "hp").as_int() + n); };
    if (kind == "summon" && T(c)) {
        for (auto& m : a.get_list("materials")) remove_own(m);
        remove_own(uid); add_front(base, unit(base, uid.str()));
        mut(p, "normal") = Value(!(at(p, "hand").len() == 0 && to_int(at(c, "rank")) >= 9));
    } else if (kind == "set" && T(c)) {
        remove_own(uid); mut(p, "back").list().push_back(with(c, {{"ready", false}, {"active", false}}));
    } else if (kind == "attack" && T(c)) {
        Value* live = nullptr;   // c['used']+=1 mutates the card inside w (first zone holding it)
        for (const char* z : {"hand", "front", "back", "grave"}) {
            Value* zone = p.dict().find(z);
            if (!zone || zone->is_none()) continue;
            for (auto& x : zone->list()) if (at(x, "id") == uid) { live = &x; break; }
            if (live) break;
        }
        mut(*live, "used") = Value(at(*live, "used").as_int() + 1);
        Value attacker = *live;
        Value* t = nullptr; size_t t_index = 0;
        List& enemy_front = mut(q, "front").list();
        for (size_t k = 0; k < enemy_front.size(); k++) if (at(enemy_front[k], "id") == target) { t = &enemy_front[k]; t_index = k; break; }
        if (t) {
            Value removed = *t;
            for (size_t m = 0; m < enemy_front.size(); m++) if (enemy_front[m] == removed) { enemy_front.erase(enemy_front.begin() + static_cast<long>(m)); break; }
            (void)t_index;
            if (at(attacker, "attack") == at(removed, "attack")) remove_own(uid);
        } else if (enemy_front.empty()) add_hp(q, -1);
    } else if (kind == "play" && T(c)) {
        const Value& original = item(at(v, "players"), i);
        (void)original;
        if (in(at(p, "hand").list(), c) || in(at(p, "back").list(), c)) remove_own(uid);
        for (auto& u : a.get_list("cost")) remove_own(u);
        if (one_of(base, {"H2", "S5", "SK"}) || (base == "CQ" && is(a.get("payment"), "hp"))) add_hp(p, -2);
        else if (one_of(base, {"S4", "C4", "HK", "DK", "DQ"})) add_hp(p, -1);
        if (base == "H3") draw(p, 2);
        else if (base == "D3") draw(p, 1);
        else if (base == "CA") { draw(p, std::max<int64_t>(0, 4 - static_cast<int64_t>(at(p, "hand").len()))); draw(q, std::max<int64_t>(0, 4 - at(q, "hand_count").as_int())); }
        else if (base == "HA") { add_hp(p, 1); draw(q, 1); }
        else if (base == "DA") {
            for (auto& m : at(a, "materials").list()) remove_own(m);
            int64_t n = static_cast<int64_t>(at(a, "materials").len()) / 2; add_hp(p, n);
            if (n >= 2) draw(q, n);
        } else if (one_of(base, {"H5", "D5"})) {
            Value mode = a.get("mode", "spear");
            for (auto& x : mut(p, "front").list())
                if (at(x, "id") == target) {
                    if (!is(mode, "shield") || at(v, "turn") != Value(i)) mut(x, "attack") = Value(at(x, "attack").as_int() + 5);
                    break;
                }
            mut(p, "back").list().push_back(with(c, {{"active", true}, {"mode", mode}}));
        } else if (one_of(base, {"S3", "C3"}) && !is(a.get("mode"), "split")) {
            for (auto& m : a.get_list("materials")) remove_own(m);
            std::string result = at(a, "result").str();
            add_front(result, unit(result, "forecast", Dict{{"fusion", true}})); add_hp(p, 1);
            if (result.size() >= 2 && result.compare(result.size() - 2, 2, "10") == 0) {
                Value arrival = a.get("arrival");
                if (is(arrival, "front")) mut(q, "front") = Value(List{});
                else if (is(arrival, "back")) { List back = at(q, "back").list(); mut(q, "back") = Value(List(back.size() > 2 ? back.begin() + 2 : back.end(), back.end())); }
                else mut(q, "hand_count") = Value(0);
            }
        } else if (one_of(base, {"S3", "C3"}) && T(target)) {
            bool own = false;
            for (auto& x : at(p, "front").list()) if (at(x, "id") == target) own = true;
            Value& person = own ? p : q;
            Value t = remove(person, target);
            if (T(t)) {
                std::vector<int> ranks = is(at(t, "rank"), "9") ? std::vector<int>{6, 6} : std::vector<int>{6, 7, 8};
                std::string tribe = one_of(at(t, "base"), {"S9", "S10", "H9", "H10", "D10"}) ? at(t, "base").str().substr(0, 1) : at(t, "suit").str();
                int64_t room = std::max<int64_t>(0, 3 - static_cast<int64_t>(at(person, "front").len()));
                for (int64_t index = 0; index < static_cast<int64_t>(ranks.size()) && index < room; index++)
                    mut(person, "front").list().push_back(unit(tribe + std::to_string(ranks[index]), "forecast-" + target.str() + "-" + std::to_string(index), Dict{{"virtual", true}}));
            }
        } else if (one_of(base, {"H4", "D4", "S2", "C2"})) {
            Value t;
            for (auto& x : at(p, "grave").list()) if (at(x, "id") == target) { t = x; break; }
            if (T(t)) {
                remove_own(target);
                if (base == "H4") add_front(at(t, "base").str(), unit(at(t, "base").str(), at(t, "id").str(), Dict{{"fusion", one_of(at(t, "base"), {"S9", "S10", "H9", "H10"})}}));
                else mut(p, "hand").list().push_back(t);
            }
        } else if (base == "D2") {
            if (is(a.get("mode"), "ritual")) {
                for (auto& m : at(a, "materials").list()) remove_own(m);
                add_front("D10", unit("D10", "forecast", Dict{{"ritual", true}})); add_hp(p, 1);
                mut(q, "front") = Value(List{}); mut(q, "back") = Value(List{});
            } else if (is(a.get("mode"), "deck")) {
                Value& f = add_front(at(a, "result").str(), Value()); f.dict().set("no_attack", true);
                mut(p, "deck") = Value(at(p, "deck").as_int() - 1);
            } else {
                for (auto& m : a.get_list("materials")) {
                    Value t = remove_own(m);
                    if (T(t)) { Value& f = add_front(at(t, "base").str(), unit(at(t, "base").str(), at(t, "id").str())); f.dict().set("no_attack", true); }
                }
            }
        } else if (one_of(base, {"S4", "C4"})) {
            Value t = remove(q, target);
            if (T(t)) { t.dict().set("used", 0); mut(p, "front").list().push_back(t); }
            draw(q, 2);
        } else if (one_of(base, {"H2", "HK", "DK"}) && T(target)) {
            bool own = false;
            for (const char* z : {"front", "back"}) for (auto& x : at(p, z).list()) if (at(x, "id") == target) own = true;
            Value& person = own ? p : q;
            Value t = remove(person, target);
            if (T(t) && base == "H2" && (T(t.get("fusion")) || T(t.get("ritual")))) {
                std::vector<int> ranks = is(at(t, "rank"), "9") ? std::vector<int>{6, 6} : std::vector<int>{6, 7, 8};
                int64_t room = std::max<int64_t>(0, 3 - static_cast<int64_t>(at(person, "front").len()));
                for (int64_t index = 0; index < static_cast<int64_t>(ranks.size()) && index < room; index++) {
                    std::string tribe = one_of(at(t, "base"), {"S9", "S10", "H9", "H10", "D10"}) ? at(t, "base").str().substr(0, 1) : at(t, "suit").str();
                    Value u = unit(tribe + std::to_string(ranks[index]), "restored-" + target.str() + "-" + std::to_string(index), Dict{{"virtual", true}});
                    int64_t most = 1; bool any = false;
                    for (auto& x : at(person, "front").list()) { int64_t n = at(x, "attacks").as_int(); if (!any || n > most) most = n; any = true; }
                    u.dict().set("attacks", any ? most : 1);
                    mut(person, "front").list().push_back(u);
                }
            }
        } else if (one_of(base, {"SJ", "CJ"})) {
            List kept;
            for (auto& x : at(p, "back").list())
                if (!(T(x.get("active")) && one_of(x.get("base"), {"SJ", "CJ"}) && !is(x.get("category"), "monster"))) kept.push_back(x);
            mut(p, "back") = Value(kept);
            mut(p, "back").list().push_back(with(c, {{"active", true}, {"enemy_turns", 2}}));
        } else if (base == "S5") {
            for (auto& t : mut(p, "front").list()) mut(t, "attacks") = Value(at(t, "attacks").as_int() + 1);
        } else if (base == "SK") {
            for (auto& t : mut(p, "front").list()) mut(t, "used") = Value(0);
            mut(p, "normal") = Value(false); draw(p, 1);
        } else if (base == "HJ") mut(q, "front") = Value(List{});
        else if (base == "HQ") {
            draw(q, 2); mut(p, "back").list().push_back(with(c, {{"active", true}}));
            for (auto& t : mut(q, "front").list()) if (one_of(at(t, "rank"), {"9", "10"})) t.dict().set("passive", true);
            if (T(a.get("blast"))) { remove(q, at(a, "blast")); add_hp(p, -1); draw(q, 2); }
        } else if (base == "CQ") {
            if (is(a.get("payment"), "hand")) {
                List kept; for (auto& t : at(p, "hand").list()) if (at(t, "id") == target) kept.push_back(t);
                mut(p, "hand") = Value(kept);
            }
            Value* t = nullptr;
            for (Value* person : {&p, &q}) {
                for (const char* z : {"front", "hand", "back"}) {
                    Value& zone = mut(*person, z);
                    if (!T(zone)) continue;
                    for (auto& x : zone.list()) if (at(x, "id") == target) { t = &x; break; }
                    if (t) break;
                }
                if (t) break;
            }
            if (t) {
                if (T(a.get("suit"))) {
                    t->dict().set("suit", at(a, "suit"));
                    if (is(at(*t, "category"), "monster") && one_of(at(*t, "rank"), {"9", "10"})) {
                        t->dict().set("fusion", one_of(at(a, "suit"), {"S", "H"}));
                        t->dict().set("attack", to_int(at(*t, "rank")) + (is(at(a, "suit"), "H") ? 5 : 0));
                    }
                }
                if (T(a.get("category"))) t->dict().set("category", at(a, "category"));
            }
        } else if (base == "CK") { draw(p, static_cast<int64_t>(at(p, "hand").len())); draw(q, at(q, "hand_count").as_int()); }
    }
    // Known-card effects do not manufacture the identities of unseen draws.
    bool from_hand = (kind == "play" || kind == "set" || kind == "summon") && T(c) && in(at(item(at(v, "players"), i), "hand").list(), c);
    int64_t counted = at(p, "hand_count").as_int() - (from_hand ? 1 : 0) - static_cast<int64_t>(a.get_list("cost").size());
    mut(p, "hand_count") = Value(std::max<int64_t>(static_cast<int64_t>(at(p, "hand").len()), counted));
    mut(w, "stack") = Value(List{});
    List available;
    for (auto& u : at(v, "available").list()) {
        bool still = false;
        for (const char* z : {"hand", "back", "front"}) for (auto& x : at(p, z).list()) if (at(x, "id") == u) still = true;
        if (still) available.push_back(u);
    }
    mut(w, "available") = Value(available);
    return w;
}

double Bot::position(const Value& v) const {
    int64_t i = at(v, "you").as_int(); const Value& p = item(at(v, "players"), i); const Value& q = item(at(v, "players"), 1 - i);
    const Value& weights = at(profile, "weights");
    if (F(at(p, "hp")) <= 0) return -10000;
    if (F(at(q, "hp")) <= 0) return 10000;
    auto board = [&](const Value& person) {
        double front = 0, back = 0;
        for (auto& c : at(person, "front").list()) front += 3 + F(c.get("attack", 0)) * .35 + value(c) * .15;
        for (auto& c : at(person, "back").list()) if (T(c.get("base"))) back += 1.0 + value(c) * .12;
        return front + back;
    };
    return F(at(weights, "board")) * (board(p) - board(q)) + F(at(weights, "life")) * (F(at(p, "hp")) - F(at(q, "hp"))) * 1.2 +
           F(at(weights, "hand")) * (F(at(p, "hand_count")) - F(at(q, "hand_count"))) * 1.1;
}

double Bot::tactic_weight(const std::string& key) const { return F(at(at(tactics, key), "weight")); }
}  // namespace xz::hell
