#include "decision.hpp"
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <unordered_map>
#include "controls.hpp"
#include "profile.hpp"

namespace xz {

namespace {
const std::vector<std::string> OPS = {"play", "summon", "set", "attack", "release_domain", "discard_equip", "revert", "end",
                                      "start_operation", "end_operation", "pass", "select_cost", "pick_prompt", "confirm_prompt"};
const std::vector<std::string> MODES = {"", "fusion", "split", "ritual", "deck", "hand", "spear", "shield", "builtin", "other"};
const std::vector<std::string> FRAMES = {"draw", "added", "summon", "entered", "fusion", "arrival", "play", "attack", "end",
                                         "release_domain", "domain_blast", "defined_cleanup", "other"};
const std::vector<std::string> EFFECTS = {"extra", "blocked", "borrow", "sweep", "definition", "shield", "domain", "other"};
const std::vector<std::string> PHASES = {"root", "plan", "cost", "prompt"};
const std::vector<std::string> PROMPTS = {"回合結束", "餽贈取捨", "儀式代價", "天降奇兵", "復棺", "域離場", "出場炸牌", "域對惑心", "免於破壞",
                                          "放棄一種", "同意對手", "雙定義", "重新指定", "解除合體", "合體十", "輪迴持有者", "巧取豪奪", "other"};
const std::vector<std::string> CHOICES = {"blast_only", "whole_domain", "block", "allow", "agree", "oppose", "S", "H", "C", "D",
                                          "0", "1", "2", "3", "4", "5"};
const std::vector<std::string> SUITS = {"S", "H", "C", "D"};
const std::vector<std::string> ZONES = {"hand", "front", "back", "grave"};
const std::vector<std::string> COORD_ZONES = {"hand", "front", "back", "grave", "unknown"};
const std::vector<std::string>& categories() { return speed_keys(); }

void onehot(Floats& out, const Value& value, const std::vector<std::string>& values) {
    size_t base = out.size();
    out.resize(base + values.size(), 0.f);
    if (!value.is_str()) return;
    for (size_t n = 0; n < values.size(); n++) if (values[n] == value.str()) { out[base + n] = 1.f; return; }
}
void code_vector(Floats& out, const Value& code, float scale = 1.f) {
    size_t base = out.size();
    out.resize(base + N_CODES, 0.f);
    out[base + code_index(code)] = scale;
}
void push(Floats& out, double x) { out.push_back(static_cast<float>(x)); }
double num(const Value& v, double fallback = 0) { return v.is_none() ? fallback : v.as_float(); }

using Known = std::unordered_map<std::string, const Value*>;
Known cards_in(const Value& view) {
    Known known;
    for (const auto& person : view["players"].list())
        for (const auto& zone : ZONES) {
            Value cards = person.get(zone);
            if (!cards.is_list()) continue;
            for (const auto& c : person[zone].list()) {
                Value id = c.get("id");
                if (id.truthy()) known[id.str()] = &c;
            }
        }
    return known;
}
const Value* known_get(const Known& known, const Value& id) {
    if (!id.is_str()) return nullptr;
    auto it = known.find(id.str());
    return it == known.end() ? nullptr : it->second;
}
struct Location { Value owner; std::string zone = "unknown"; int64_t index = 0; };
Location location(const Value& view, const Value& uid) {
    const auto& players = view["players"].list();
    for (size_t owner = 0; owner < players.size(); owner++)
        for (const auto& zone : ZONES) {
            Value cards = players[owner].get(zone);
            if (!cards.is_list()) continue;
            const auto& l = players[owner][zone].list();
            for (size_t n = 0; n < l.size(); n++)
                if (l[n].get("id") == uid) return {Value(static_cast<int64_t>(owner)), zone, static_cast<int64_t>(n)};
        }
    return {};
}

void card_vector(Floats& out, const Value* card, int actor) {
    if (!card || !card->truthy()) { out.resize(out.size() + CARD_DIM, 0.f); return; }
    const Value& c = *card;
    Value rank = c.get("rank", "0");
    int r = 0;
    std::string rs = rank.is_str() ? rank.str() : rank.repr();
    if (!rs.empty() && std::all_of(rs.begin(), rs.end(), [](char ch) { return ch >= '0' && ch <= '9'; })) r = std::stoi(rs);
    code_vector(out, c.get("base"));
    onehot(out, c.get("suit"), SUITS);
    onehot(out, c.get("category"), categories());
    Value mode = c.get("mode");
    push(out, r / 10.0);
    push(out, num(c.get("attack", 0)) / 20.0);
    push(out, num(c.get("used", 0)) / 4.0);
    push(out, num(c.get("attacks", 0)) / 4.0);
    push(out, c.get("passive").truthy());
    push(out, c.get("no_attack").truthy());
    push(out, c.get("ready").truthy());
    push(out, c.get("active").truthy());
    push(out, mode == Value("spear"));
    push(out, mode == Value("shield"));
    push(out, c.get("defined").truthy());
    push(out, c.get("virtual").truthy());
    push(out, c.get("owner") == Value(actor));
    push(out, 1.0);
}

void materials_vector(Floats& out, const Value& view, const Value& uid) {
    size_t base = out.size();
    out.resize(base + N_CODES + 1, 0.f);
    Value km = view.get("known_materials", Dict{});
    Value materials = uid.is_str() ? km.get(uid.str()) : Value();
    if (materials.is_none()) return;
    out[base + N_CODES] = 1.f;
    for (const auto& code : materials.list()) out[base + code_index(code)] += 1.f / 3.f;
}

std::string canonical(const Value& action) {
    Dict kept;
    for (const auto& item : action.dict().items) if (item.first.empty() || item.first[0] != '_') kept.set(item.first, item.second);
    return Value(std::move(kept)).repr();
}
}  // namespace

const std::vector<std::string>& codes() {
    static const std::vector<std::string> all = [] {
        std::vector<std::string> out;
        for (char s : std::string("SHCD"))
            for (const char* r : {"A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"}) out.push_back(std::string(1, s) + r);
        return out;
    }();
    return all;
}

int code_index(const Value& code) {
    static const std::unordered_map<std::string, int> index = [] {
        std::unordered_map<std::string, int> out;
        for (size_t n = 0; n < codes().size(); n++) out[codes()[n]] = static_cast<int>(n);
        return out;
    }();
    if (!code.is_str()) return 52;
    auto it = index.find(code.str());
    return it == index.end() ? 52 : it->second;
}

Value label_card(const std::string& label) {
    // re.search(r'([SHCD](?:10|[A2-9JQK]))(?:\s|$)', label)
    auto ws_at = [&](size_t pos) {
        if (pos >= label.size()) return true;
        unsigned char ch = static_cast<unsigned char>(label[pos]);
        if (ch == ' ' || (ch >= 9 && ch <= 13) || ch == 0x1c || ch == 0x1d || ch == 0x1e || ch == 0x1f) return true;
        if (label.compare(pos, 2, "\xc2\x85") == 0 || label.compare(pos, 2, "\xc2\xa0") == 0) return true;
        if (label.compare(pos, 3, "\xe3\x80\x80") == 0) return true;  // ideographic space
        if (static_cast<unsigned char>(label[pos]) == 0xe2 && pos + 2 < label.size()) {
            unsigned char b1 = label[pos + 1], b2 = label[pos + 2];
            if (b1 == 0x80 && (b2 <= 0x8a || b2 == 0xa8 || b2 == 0xa9 || b2 == 0xaf)) return true;
            if (b1 == 0x81 && b2 == 0x9f) return true;
        }
        if (label.compare(pos, 3, "\xe1\x9a\x80") == 0) return true;
        return false;
    };
    for (size_t pos = 0; pos < label.size(); pos++) {
        char s = label[pos];
        if (s != 'S' && s != 'H' && s != 'C' && s != 'D') continue;
        std::string code;
        if (label.compare(pos + 1, 2, "10") == 0 && ws_at(pos + 3)) code = label.substr(pos, 3);
        else if (pos + 1 < label.size() && std::string("A23456789JQK").find(label[pos + 1]) != std::string::npos && ws_at(pos + 2)) code = label.substr(pos, 2);
        if (code.empty()) continue;
        return Dict{{"base", code}, {"suit", code.substr(0, 1)}, {"rank", code.substr(1)}, {"category", natural(code)},
                    {"virtual", label.find("虛擬") != std::string::npos}};
    }
    return Dict{};
}

Value strip_meta(const Value& action) {
    Dict out;
    for (const auto& item : action.dict().items) if (item.first.empty() || item.first[0] != '_') out.set(item.first, item.second);
    return Value(std::move(out));
}

List groups(Game& game, int actor) {
    ScopeTimer timer_(P_GROUPS);
    List result;
    const Player& person = game.players[actor];
    std::vector<std::string> pool = person.z(HAND);
    pool.insert(pool.end(), person.z(FRONT).begin(), person.z(FRONT).end());
    pool.insert(pool.end(), person.z(BACK).begin(), person.z(BACK).end());
    for (const auto& uid : pool) {
        Value menu = controls(game, actor, uid);
        for (const auto& kind_plans : menu["actions"].dict().items) {
            const std::string& kind = kind_plans.first;
            List choices;
            std::set<std::string> seen;
            auto offer = [&](const Value& action) {
                std::string key = canonical(action) + (action.get("_guess_codes").truthy() ? "|guess" : "");
                if (seen.insert(key).second) choices.push_back(action);
            };
            for (const auto& params : kind_plans.second.list()) {
                Dict a{{"type", kind}, {"card", uid}};
                for (const auto& item : params.dict().items) {
                    if (a.contains(item.first)) throw TypeError("got multiple values for keyword argument " + item.first);
                    a.set(item.first, item.second);
                }
                if (kind == "play") a.set("_cost_count", menu["cost_count"]);
                Value action(a);
                Value zone = params.get("target_zone");
                bool concealed = params.get("_blind").truthy() && (zone == Value("hand") || zone == Value("grave") || zone == Value("back"));
                if (kind == "play" && concealed && game.base(uid) == "CQ") {
                    Value guess = action;
                    List guesses;for(const auto& code:codes())if(!action.get("suit").truthy()||natural(code)=="monster")guesses.emplace_back(code);
                    guess["_guess_codes"] = guesses;
                    guess["_guess_random"] = true;
                    offer(guess);
                    continue;
                }
                offer(action);
                const std::string& b = game.base(uid);
                if (kind == "play" && params.get("_blind").truthy() && zone == Value("grave") && (b == "S2" || b == "C2" || b == "H4" || b == "D4")) {
                    bool monster = b == "H4" || b == "D4";
                    List guesses;
                    for (const auto& code : codes()) {
                        std::string nat = natural(code);
                        if ((nat == "monster") == monster && (monster || (nat != "trap" && nat != "counter"))) guesses.push_back(code);
                    }
                    Value guess = action;
                    guess["_guess_codes"] = guesses;
                    offer(guess);
                }
            }
            if (!choices.empty()) result.push_back(Dict{{"type", kind}, {"card", uid}, {"_plans", choices}});
        }
    }
    if (game.stack.empty() && actor == game.turn)
        result.push_back(Dict{{"type", "end"}, {"_plans", List{Dict{{"type", "end"}}}}});
    if (game.operation.truthy()) {
        if (game.operation["actor"] == Value(actor))
            result.push_back(Dict{{"type", "end_operation"}, {"_plans", List{Dict{{"type", "end_operation"}}}}});
    } else if (!game.stack.empty()) {
        bool any_play = false;
        for (const auto& g : result) if (g["type"] == Value("play")) { any_play = true; break; }
        if (!game.stack.back().get("immediate").truthy() && any_play)
            result.push_back(Dict{{"type", "start_operation"}, {"_plans", List{Dict{{"type", "start_operation"}}}}});
        result.push_back(Dict{{"type", "pass"}, {"_plans", List{Dict{{"type", "pass"}}}}});
    }
    return result;
}

List prompt_options(const Value& prompt, const List& selected) {
    int64_t minimum = prompt["minimum"].as_int(), maximum = prompt["maximum"].as_int();
    const List& options = prompt["options"].list();
    int64_t n_selected = static_cast<int64_t>(selected.size());
    List out;
    if (minimum <= n_selected && n_selected <= maximum) out.push_back(Dict{{"type", "confirm_prompt"}});
    if (n_selected < maximum) {
        int64_t start = selected.empty() ? 0 : selected.back().as_int() + 1;
        int64_t total = static_cast<int64_t>(options.size());
        for (int64_t index = start; index < total; index++) {
            if (n_selected + 1 + total - index - 1 < minimum) continue;
            const Value& option = options[index];
            out.push_back(Dict{{"type", "pick_prompt"}, {"value", option["value"]}, {"_index", index},
                               {"_option_card", label_card(option["label"].str())}});
        }
    }
    return out;
}

List cost_options(const Game& game, int actor, const Value& action, const List& selected) {
    std::vector<std::string> pool;
    Value card = action.get("card");
    for (const auto& u : game.players[actor].z(HAND)) if (Value(u) != card) pool.push_back(u);
    int64_t required = action["_cost_count"].as_int();
    int64_t start = 0;
    if (!selected.empty()) {
        auto it = std::find(pool.begin(), pool.end(), selected.back().str());
        if (it == pool.end()) throw std::invalid_argument("x not in list");
        start = (it - pool.begin()) + 1;
    }
    List out;
    int64_t n_selected = static_cast<int64_t>(selected.size()), total = static_cast<int64_t>(pool.size());
    for (int64_t index = 0; index < total; index++)
        if (index >= start && n_selected + 1 + total - index - 1 >= required) out.push_back(Dict{{"type", "select_cost"}, {"value", pool[index]}});
    return out;
}

void PublicMemory::own_action(const Value& view, const Value& action) {
    Known known = cards_in(view);
    const Value* source = known_get(known, action.get("card"));
    Value base = source ? source->get("base") : Value();
    if ((base == Value("S3") || base == Value("C3") || base == Value("D2")) && action.get("materials").truthy() && action.get("mode") != Value("split")) {
        Value result = action.get("result");
        if (result.is_str() && (result.str() == "S9" || result.str() == "S10" || result.str() == "H9" || result.str() == "H10" || result.str() == "D10")) {
            List material_codes;
            for (const auto& u : action["materials"].list()) {
                const Value* c = known_get(known, u);
                if (!c) throw KeyError(u.repr());
                material_codes.push_back((*c)["base"]);
            }
            pending_fusion = Dict{{"source", action["card"]}, {"result", result}, {"codes", material_codes}};
        }
    }
}

void PublicMemory::update(const Value& view) {
    ScopeTimer timer_(P_MEMORY);
    int you = static_cast<int>(view["you"].as_int());
    const List& own = view["players"].list()[you]["front"].list();
    if (pending_fusion.truthy()) {
        for (const auto& card : own) {
            if (!previous_front.count(card["id"].str()) && card.get("base") == pending_fusion["result"]) {
                fusion_materials.set(card["id"].str(), pending_fusion["codes"]);
                pending_fusion = Value();
                break;
            }
        }
        if (pending_fusion.truthy()) {
            bool live = false;
            for (const auto& f : view["stack"].list()) if (f.get("card") == pending_fusion["source"]) { live = true; break; }
            if (!live) pending_fusion = Value();
        }
    }
    previous_front.clear();
    for (const auto& c : own) previous_front.insert(c["id"].str());
    for (const auto& person : view["players"].list())
        for (const auto& zone : ZONES) {
            Value cards = person.get(zone);
            if (!cards.is_list()) continue;
            for (const auto& card : person[zone].list()) if (card.get("base").truthy()) seen.set(card["id"].str(), card);
        }
    for (const auto& frame : view["stack"].list())
        for (const auto& card : frame.get_list("effect_targets"))
            if (card.get("id").truthy() && card.get("base").truthy()) seen.set(card["id"].str(), card);
    if (version == view["version"]) return;
    const auto& players = view["players"].list();
    int order[2] = {you, 1 - you};
    Floats summary;
    for (const char* key : {"hp", "hand_count"}) for (int i : order) summary.push_back(static_cast<float>(players[i][key].as_float()));
    for (int i : order) summary.push_back(static_cast<float>(players[i]["front"].len()));
    Floats delta(6, 0.f);
    if (!previous.empty()) for (int n = 0; n < 6; n++) delta[n] = (summary[n] - previous[n]) / 12.f;
    const List& stack = view["stack"].list();
    Floats entry = frame_vector(view, stack.empty() ? Value() : stack.back());
    entry.insert(entry.end(), delta.begin(), delta.end());
    history.push_back(entry);
    if (history.size() > HISTORY) history.pop_front();
    previous = summary;
    version = view["version"];
}

Floats frame_vector(const Value& view, const Value& frame) {
    Floats out;
    if (!frame.truthy()) { out.assign(FRAME_DIM, 0.f); return out; }
    Value kind = frame.get("kind", "other");
    if (!kind.is_str() || std::find(FRAMES.begin(), FRAMES.end(), kind.str()) == FRAMES.end()) kind = Value("other");
    Value base = frame.get("base");
    if (!base.truthy()) base = frame.get("source", Dict{}).get("base");
    code_vector(out, base);
    onehot(out, kind, FRAMES);
    push(out, frame.get("actor") == view["you"]);
    push(out, num(frame.get("speed", 0)) / 8.0);
    push(out, frame.get("cancelled").truthy());
    push(out, frame.get_list("targets").size() / 3.0);
    push(out, num(frame.get("count", 0)) / 12.0);
    return out;
}

Floats action_vector(const Value& view, const Value& action) {
    ScopeTimer timer_(P_ACTION_VECTOR);
    Floats out;
    out.reserve(ACTION_DIM);
    int actor = static_cast<int>(view["you"].as_int());
    Known known = cards_in(view);
    const Value* source = known_get(known, action.get("card"));
    Value target_id = action.get("target");
    if (!target_id.truthy()) target_id = action.get("value");
    const Value* target = known_get(known, target_id);
    Value option_card;
    if (!target || !target->truthy()) {
        option_card = action.get("_option_card", Dict{});
        target = &option_card;
    }
    Value named;
    if (!target->truthy()) {
        Value name = action.get("name");
        if (name.is_str() && code_index(name) < 52) { named = label_card(name.str() + " "); target = &named; }
    }
    const Value* blast = known_get(known, action.get("blast"));
    Location s = location(view, action.get("card"));
    Location t = location(view, target_id);
    Value tp = action.get("target_player");
    if (t.owner.is_none() && (tp == Value(0) || tp == Value(1))) {
        t.owner = tp;
        Value tz = action.get("target_zone", "unknown");
        t.zone = tz.is_str() ? tz.str() : std::string("\x01");
    }
    onehot(out, action.get("type"), OPS);
    card_vector(out, source, actor);
    card_vector(out, target, actor);
    card_vector(out, blast, actor);
    Value mode=action.get("mode", "");
    for(const auto& pair:std::vector<std::pair<std::string,std::string>>{{"normal",""},{"special","hand"},{"copy","other"},{"damage_draw","shield"},{"opening_draw","spear"}})if(mode==Value(pair.first)){mode=pair.second;break;}
    onehot(out, action.get("_guess_codes").truthy() ? Value("other") : mode, MODES);
    code_vector(out, action.get("result"));
    onehot(out, action.get("category"), categories());
    onehot(out, action.get("suit"), SUITS);
    size_t frames_at = out.size();
    out.resize(frames_at + 8, 0.f);
    const List& stack = view["stack"].list();
    size_t from = stack.size() > 8 ? stack.size() - 8 : 0;
    Value fref = action.get("frame"), eref = action.get("event");
    for (size_t k = 0; k < stack.size() - from; k++) {
        const Value& frame = stack[stack.size() - 1 - k];
        if (frame["id"] == fref || frame["id"] == eref) out[frames_at + k] = 1.f;
    }
    size_t costs_at = out.size();
    out.resize(costs_at + 2 * N_CODES, 0.f);
    for (const auto& uid : action.get_list("cost")) {
        const Value* c = known_get(known, uid);
        out[costs_at + code_index(c ? c->get("base") : Value())] += 0.25f;
    }
    for (const auto& uid : action.get_list("materials")) {
        const Value* c = known_get(known, uid);
        out[costs_at + N_CODES + code_index(c ? c->get("base") : Value())] += 0.25f;
    }
    onehot(out, Value(s.zone), COORD_ZONES);
    onehot(out, Value(t.zone), COORD_ZONES);
    push(out, s.owner.is_none() ? -1.0 : (s.owner == Value(actor) ? 1.0 : 0.0));
    push(out, s.index / 20.0);
    push(out, t.owner.is_none() ? -1.0 : (t.owner == Value(actor) ? 1.0 : 0.0));
    push(out, t.index / 20.0);
    Value heal = action.get("heal"), arrival = action.get("arrival"), payment = action.get("payment");
    push(out, action.get("_blind").truthy() || action.get("blind").truthy());
    push(out, action.get_list("materials").size() / 8.0);
    push(out, action.get_list("cost").size() / 12.0);
    push(out, heal == Value(actor));
    push(out, heal == Value(1 - actor));
    push(out, arrival == Value("front"));
    push(out, arrival == Value("back"));
    push(out, arrival == Value("hand"));
    push(out, payment == Value("hp"));
    push(out, payment == Value("hand"));
    push(out, num(action.get("_cost_count", 0)) / 4.0);
    Value value = action.get("value", "");
    std::string value_str = value.is_str() ? value.str() : value.is_none() ? "None" : value.repr();
    onehot(out, Value(value_str), CHOICES);
    materials_vector(out, view, action.get("card"));
    materials_vector(out, view, action.get("target"));
    if (out.size() != ACTION_DIM) throw std::logic_error("action_vector size " + std::to_string(out.size()));
    return out;
}

Floats encode_state(const Value& view, const PublicMemory& memory, const Value& context) {
    ScopeTimer timer_(P_ENCODE);
    Floats out;
    out.reserve(STATE_DIM);
    int actor = static_cast<int>(view["you"].as_int());
    int order[2] = {actor, 1 - actor};
    const List& players = view["players"].list();
    for (int i : order) {
        const Value& p = players[i];
        push(out, p["hp"].as_float() / 20.0);
        push(out, p["deck"].as_float() / 52.0);
        push(out, p["hand_count"].as_float() / 12.0);
        push(out, p["grave_count"].as_float() / 52.0);
        push(out, p["normal"].truthy());
        push(out, num(p.get("damage", 0)) / 6.0);
        push(out, num(p.get("turns", 0)) / 50.0);
        push(out, p["front"].len() / 3.0);
        push(out, p["back"].len() / 5.0);
        push(out, p.get("mirror_used").truthy());
        push(out, !p.get("hand").is_none());
    }
    Value prompt = view.get("prompt");
    if (!prompt.truthy()) prompt = Dict{};
    Value operation = view.get("operation");
    if (!operation.truthy()) operation = Dict{};
    push(out, view["turn"] == Value(actor));
    push(out, view["round"].as_float() / 100.0);
    push(out, view["stack"].len() / 8.0);
    push(out, view.get("turn_phase") == Value("opening_draw"));
    push(out, operation.truthy());
    push(out, operation.get("actor") == Value(actor));
    push(out, num(prompt.get("minimum", 0)) / 12.0);
    push(out, num(prompt.get("maximum", 0)) / 12.0);
    push(out, view.get("started").truthy());
    push(out, view.get_list("available").size() / 16.0);
    onehot(out, context.get("phase", "root"), PHASES);
    Value text = prompt.get("text", "");
    std::string prompt_kind = "other";
    if (text.is_str())
        for (size_t k = 0; k + 1 < PROMPTS.size(); k++) if (text.str().find(PROMPTS[k]) != std::string::npos) { prompt_kind = PROMPTS[k]; break; }
    onehot(out, Value(prompt_kind), PROMPTS);
    for (int i : order) {
        const Value& person = players[i];
        for (const auto& zone : ZONES) {
            size_t at = out.size();
            out.resize(at + N_CODES, 0.f);
            Value cards = person.get(zone);
            if (cards.is_none()) out[at + 52] = static_cast<float>(num(person.get(zone == "hand" ? "hand_count" : "grave_count", 0)) / 12.0);
            else for (const auto& card : cards.list()) out[at + code_index(card.get("base"))] += 1.f / 12.f;
        }
    }
    for (int i : order)
        for (auto zone_size : {std::make_pair("front", 3), std::make_pair("back", 5)}) {
            const List& cards = players[i][zone_size.first].list();
            for (int n = 0; n < zone_size.second; n++) card_vector(out, n < static_cast<int>(cards.size()) ? &cards[n] : nullptr, actor);
        }
    for (int i : order) {
        size_t at = out.size();
        out.resize(at + N_CODES, 0.f);
        for (const auto& item : memory.seen.items) if (item.second.get("owner") == Value(i)) out[at + code_index(item.second.get("base"))] += 1.f / 12.f;
    }
    float effects[N_EFFECTS][3] = {};
    const List& view_effects = view["effects"].list();
    for (const auto& effect : view_effects) {
        Value kind = effect["kind"];
        int k = N_EFFECTS - 1;
        for (int n = 0; n < N_EFFECTS; n++) if (kind == Value(EFFECTS[n])) { k = n; break; }
        Value owner = effect.get("actor");
        effects[k][owner == Value(actor) ? 0 : owner == Value(1 - actor) ? 1 : 2] += .25f;
    }
    for (auto& row : effects) for (float x : row) out.push_back(x);
    std::vector<const Value*> field;
    for (int i : order) for (const char* zone : {"front", "back"}) for (const auto& c : players[i][zone].list()) field.push_back(&c);
    size_t first = view_effects.size() > 16 ? view_effects.size() - 16 : 0;
    int records = 0;
    for (size_t e = first; e < view_effects.size(); e++, records++) {
        const Value& effect = view_effects[e];
        Value kind = effect["kind"];
        bool known_kind = std::find(EFFECTS.begin(), EFFECTS.end(), kind.is_str() ? kind.str() : std::string("\x01")) != EFFECTS.end();
        Value owner = effect.get("actor");
        code_vector(out, effect.get("source_base"));
        onehot(out, known_kind ? kind : Value("other"), EFFECTS);
        push(out, owner == Value(actor));
        push(out, owner == Value(1 - actor));
        push(out, owner.is_none());
        size_t at = out.size();
        out.resize(at + 16, 0.f);
        Value target = effect.get("target");
        for (size_t n = 0; n < field.size() && n < 16; n++) if ((*field[n])["id"] == target) out[at + n] = 1.f;
    }
    for (; records < 16; records++) out.resize(out.size() + EFFECT_RECORD_DIM, 0.f);
    for (int i : order)
        for (auto zone_size : {std::make_pair("front", 3), std::make_pair("back", 5)}) {
            const List& cards = players[i][zone_size.first].list();
            for (int n = 0; n < zone_size.second; n++) materials_vector(out, view, n < static_cast<int>(cards.size()) ? cards[n]["id"] : Value());
        }
    const List& stack = view["stack"].list();
    size_t from = stack.size() > 8 ? stack.size() - 8 : 0;
    std::vector<const Value*> frames;
    for (size_t k = stack.size(); k > from; k--) frames.push_back(&stack[k - 1]);
    for (size_t n = 0; n < 8; n++) {
        Floats f = n < frames.size() ? frame_vector(view, *frames[n]) : Floats(FRAME_DIM, 0.f);
        out.insert(out.end(), f.begin(), f.end());
    }
    for (size_t n = 0; n < HISTORY; n++) {
        if (n < memory.history.size()) out.insert(out.end(), memory.history[n].begin(), memory.history[n].end());
        else out.resize(out.size() + FRAME_DIM + 6, 0.f);
    }
    Floats av = action_vector(view, context.get("action", Dict{}));
    out.insert(out.end(), av.begin(), av.end());
    size_t at = out.size();
    out.resize(at + N_CODES, 0.f);
    for (const auto& code : context.get_list("selected_codes")) out[at + code_index(code)] += 1.f / 12.f;
    if (out.size() != STATE_DIM) throw std::logic_error("encode_state size " + std::to_string(out.size()));
    for (float x : out) if (!std::isfinite(x)) throw std::invalid_argument("Non-finite observation");
    return out;
}

DuelEnv::DuelEnv(long long seed_, int hp, int seat_, int max_decisions_, int max_engine_actions_, int opponent_hp)
    : game(seed_), seed(seed_), seat(seat_), start_hp(hp), opponent_start_hp(opponent_hp), max_decisions(max_decisions_), max_engine_actions(max_engine_actions_) {
    game.realtime_reveal=true;
    game.add_player("A", "rl-simulation-a");
    game.add_player("B", "rl-simulation-b");
    game.players[seat].hp = hp;
    game.players[1 - seat].hp = opponent_hp;
    observe_all();
}

void DuelEnv::observe_all() {
    for (int actor : {0, 1}) memories[actor].update(game.snapshot(actor));
    cache.clear();
}

const List& DuelEnv::catalogue(int actor) {
    std::pair<int64_t, int> key{game.version, actor};
    for (const auto& entry : cache) if (entry.first == key) return entry.second;
    cache.emplace_back(key, groups(game, actor));
    return cache.back().second;
}

int DuelEnv::next_actor() {
    for (int k = 0; k < 200; k++) {
        if (done()) return -1;
        if (pending.truthy()) return static_cast<int>(pending["actor"].as_int());
        if (game.prompt.truthy()) {
            pending = Dict{{"actor", game.prompt["actor"]}, {"phase", "prompt"}, {"selected", List{}}};
            return static_cast<int>(game.prompt["actor"].as_int());
        }
        if (game.operation.truthy()) return static_cast<int>(game.operation["actor"].as_int());
        if (game.stack.empty()) return game.turn;
        const Value& top = game.stack.back();
        if (!top.get("immediate").truthy()) {
            std::vector<int> actors;
            if (top.has("response_actor")) actors.push_back(static_cast<int>(top["response_actor"].as_int()));
            else { int a = static_cast<int>(top["actor"].as_int()); actors = {1 - a, a}; }
            std::string top_id = top["id"].str();
            for (int actor : actors) {
                auto key = std::make_tuple(game.version, top_id, actor);
                if (declined.count(key)) continue;
                const List& choices = catalogue(actor);
                bool any = false;
                for (const auto& option : choices) if (option["type"] != Value("pass")) { any = true; break; }
                if (any) return actor;
                declined.insert(std::make_tuple(game.version, top_id, actor));
            }
        }
        Value frame_id = game.stack.back()["id"];
        game.timer(game.stack.back()["deadline"].as_float() + .001);
        trace.push_back(Dict{{"type", "timer"}, {"frame", frame_id}});
        observe_all();
    }
    truncated = true;
    error = "engine_resolution_limit";
    return -1;
}

bool DuelEnv::observation(Observation& out) {
    int actor = next_actor();
    if (actor < 0) return false;
    Value view = game.snapshot(actor);
    view["known_materials"] = Value(memories[actor].fusion_materials);
    Dict context{{"phase", "root"}};
    List options;
    if (pending.truthy()) {
        std::string phase = pending["phase"].str();
        context.set("phase", phase);
        if (phase == "plan") {
            context.set("action", pending["group"]);
            options = pending["plans"].list();
        } else if (phase == "cost") {
            const Value& action = pending["action"];
            context.set("action", action);
            Known known = cards_in(view);
            List selected_codes;
            for (const auto& u : pending["selected"].list()) {
                const Value* c = known_get(known, u);
                if (!c) throw KeyError(u.repr());
                selected_codes.push_back(c->get("base"));
            }
            context.set("selected_codes", selected_codes);
            options = cost_options(game, actor, action, pending["selected"].list());
        } else {
            const Value& prompt = view["prompt"];
            options = prompt_options(prompt, pending["selected"].list());
            Known known = cards_in(view);
            List selected_codes;
            for (const auto& n : pending["selected"].list()) {
                const Value& option = prompt["options"].list()[n.as_int()];
                const Value* c = known_get(known, option["value"]);
                Value card = (c && c->truthy()) ? *c : label_card(option["label"].str());
                selected_codes.push_back(card.get("base"));
            }
            context.set("selected_codes", selected_codes);
        }
    } else options = catalogue(actor);
    if (options.empty()) throw std::runtime_error("No legal decision options");
    out.actor = actor;
    out.context = Value(std::move(context));
    out.state = encode_state(view, memories[actor], out.context);
    out.actions.clear();
    out.actions.reserve(options.size() * ACTION_DIM);
    for (const auto& option : options) {
        Floats row = action_vector(view, option);
        out.actions.insert(out.actions.end(), row.begin(), row.end());
    }
    out.options = std::move(options);
    out.view = std::move(view);
    return true;
}

void DuelEnv::execute(int actor, const Value& action) {
    pending = Value();
    if (action["type"] == Value("pass")) {
        if (game.stack.empty()) throw RuleError("Cannot pass outside a response window");
        Value frame_id = game.stack.back()["id"];
        declined.insert(std::make_tuple(game.version, frame_id.str(), actor));
        trace.push_back(Dict{{"actor", actor}, {"type", "pass"}, {"frame", frame_id}});
        return;
    }
    Value before = game.snapshot(actor);
    game.transact(actor, strip_meta(action));
    memories[actor].own_action(before, action);
    engine_actions += 1;
    trace.push_back(Dict{{"actor", actor}, {"type", "action"}, {"action", strip_meta(action)}});
    observe_all();
}

void DuelEnv::plan(int actor, const Value& action) {
    if (action.get("_guess_codes").truthy()) {
        Dict base;
        for (const auto& item : action.dict().items) if (item.first != "_guess_codes" && item.first != "_guess_random") base.set(item.first, item.second);
        List options;
        for (const auto& code : action["_guess_codes"].list()) { Dict o = base; o.set("name", code); options.push_back(Value(std::move(o))); }
        if (action.get("_guess_random").truthy()) { Dict o = base; o.set("blind", true); options.push_back(Value(std::move(o))); }
        pending = Dict{{"actor", actor}, {"phase", "plan"}, {"group", action}, {"plans", options}};
    } else if (action.get("_cost_count").truthy()) {
        pending = Dict{{"actor", actor}, {"phase", "cost"}, {"action", action}, {"selected", List{}}};
    } else execute(actor, action);
}

bool DuelEnv::step(int index, Observation& obs, Observation& next) {
    if (index < 0 || index >= static_cast<int>(obs.options.size())) throw std::out_of_range("Action index is outside legal candidates");
    int actor = obs.actor;
    Value choice = obs.options[index];
    decisions += 1;
    try {
        std::string phase = obs.context["phase"].str();
        if (phase == "root") {
            const List& plans = choice["_plans"].list();
            if (plans.size() == 1) plan(actor, plans[0]);
            else pending = Dict{{"actor", actor}, {"phase", "plan"}, {"group", strip_meta(choice)}, {"plans", plans}};
        } else if (phase == "plan") plan(actor, choice);
        else if (phase == "cost") {
            pending["selected"].list().push_back(choice["value"]);
            if (static_cast<int64_t>(pending["selected"].len()) == pending["action"]["_cost_count"].as_int()) {
                Value action = pending["action"];
                action["cost"] = pending["selected"];
                execute(actor, action);
            }
        } else if (choice["type"] == Value("pick_prompt")) pending["selected"].list().push_back(choice["_index"]);
        else {
            const Value prompt = game.prompt;
            List values;
            for (const auto& n : pending["selected"].list()) values.push_back(prompt["options"].list()[n.as_int()]["value"]);
            execute(actor, Dict{{"type", "choose"}, {"prompt", prompt["id"]}, {"values", values}});
        }
    } catch (const RuleError& exc) {
        truncated = true;
        error = std::string("rejected_action: ") + exc.what();
        trace.push_back(Dict{{"actor", actor}, {"type", "rejected"}, {"action", strip_meta(choice)}, {"reason", exc.what()}});
    }
    if (!done() && (decisions >= max_decisions || engine_actions >= max_engine_actions)) { truncated = true; error = "episode_limit"; }
    return observation(next);
}

bool DuelEnv::external_step(int actor, const Value& action, Observation& next) {
    pending = Value();
    decisions += 1;
    try { execute(actor, action); } catch (const RuleError& exc) { truncated = true; error = std::string("baseline_rejected_action: ") + exc.what(); }
    if (!done() && (decisions >= max_decisions || engine_actions >= max_engine_actions)) { truncated = true; error = "episode_limit"; }
    return observation(next);
}

double DuelEnv::potential(int actor, double weight) {
    Value view = game.snapshot(actor);
    const Value& own = view["players"].list()[actor];
    const Value& enemy = view["players"].list()[1 - actor];
    auto power = [](const Value& p) {
        double total = 0;
        for (const auto& c : p["front"].list()) if (!c.get("passive").truthy()) total += c["attack"].as_float() * .25 + 2;
        return total;
    };
    double x = (own["hp"].as_float() - enemy["hp"].as_float()) / 20 + (own["hand_count"].as_float() - enemy["hand_count"].as_float()) / 20 +
               (power(own) - power(enemy)) / 50;
    return weight * std::tanh(x);
}

Value DuelEnv::result() const {
    List hp;
    for (const auto& p : game.players) hp.push_back(p.hp);
    return Dict{{"seed", seed}, {"learner_seat", seat}, {"start_hp", start_hp}, {"opponent_start_hp", opponent_start_hp}, {"winner", game.winner},
                {"learner_win", game.winner == Value(seat)}, {"unfinished", game.winner.is_none()}, {"truncated", truncated},
                {"error", error.empty() ? Value() : Value(error)}, {"turns", game.round + 1}, {"decisions", decisions},
                {"engine_actions", engine_actions}, {"hp", hp}};
}

}  // namespace xz
