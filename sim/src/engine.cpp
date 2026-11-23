// engine.py port, part 1: state, zones, properties, frames, prompts, submit / validation.
#include "engine.hpp"
#include <algorithm>
#include <cmath>
#include <set>
#include "controls.hpp"
#include "profile.hpp"
#include "pyjson.hpp"
#include "sha256.hpp"

namespace xz {

const char* ZONE_NAMES[NZONES] = {"deck", "hand", "grave", "front", "back", "reserve", "exile", "staging"};

int zone_index(const std::string& name) {
    for (int z = 0; z < NZONES; z++) if (name == ZONE_NAMES[z]) return z;
    return -1;
}

namespace {
bool one_of(const std::string& s, std::initializer_list<const char*> options) {
    for (auto* o : options) if (s == o) return true;
    return false;
}
bool vin(const std::vector<std::string>& list, const Value& v) { return v.is_str() && in(list, v.str()); }
Value speed_value(double speed) {
    if (std::floor(speed) == speed) return Value(static_cast<int64_t>(speed));
    return Value(speed);
}
std::vector<std::string> concat(std::initializer_list<const std::vector<std::string>*> parts) {
    std::vector<std::string> out;
    for (auto* p : parts) out.insert(out.end(), p->begin(), p->end());
    return out;
}
std::string join(const std::vector<std::string>& items, const std::string& sep) {
    std::string out;
    for (size_t n = 0; n < items.size(); n++) { if (n) out += sep; out += items[n]; }
    return out;
}
}  // namespace

Game::Game(long long seed) : rng(seed) {}

std::string Game::uid(const std::string& prefix) {
    serial += 1;
    return prefix + std::to_string(serial);
}

std::string Game::add_card(int owner, const std::string& code, bool virtual_, Dict extra) {
    std::string id = uid("c");
    Dict c{{"id", id}, {"base", code}, {"owner", owner}, {"virtual", virtual_}, {"used", 0}, {"equip", List{}}};
    for (auto& item : extra.items) c.set(item.first, item.second);
    card_pos[id] = cards.size();
    cards.emplace_back(id, Value(std::move(c)));
    return id;
}

void Game::add_player(const std::string& name, const std::string& token) {
    need(players.size() < 2, "房間已滿");
    int i = static_cast<int>(players.size());
    Player p;
    p.name = name.empty() ? std::string("玩家") : name.substr(0, std::min<size_t>(name.size(), 60));
    p.token = token;
    players.push_back(p);
    for (char suit : std::string("SHCD")) {
        for (const char* rank : {"A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"}) {
            std::string code = std::string(1, suit) + rank;
            std::string id = add_card(i, code);
            players[i].z(in_reserve(code) ? RESERVE : DECK).push_back(id);
        }
    }
    rng.shuffle(players[i].z(DECK));
    if (i == 1) {
        started = true;
        for (int j : {0, 1}) raw_draw(j, 5);
        begin_turn(0);
    }
    version += 1;
}

Where Game::locate(const std::string& id) const {
    ScopeTimer timer_(P_LOCATE);
    for (int i = 0; i < static_cast<int>(players.size()); i++)
        for (int z = 0; z < NZONES; z++)
            for (const auto& u : players[i].zones[z]) if (u == id) return {i, z};
    return {};
}

Value& Game::card(const std::string& id) {
    auto it = card_pos.find(id);
    if (it == card_pos.end()) throw KeyError(id);
    return cards[it->second].second;
}
const Value& Game::card(const std::string& id) const {
    auto it = card_pos.find(id);
    if (it == card_pos.end()) throw KeyError(id);
    return cards[it->second].second;
}
Props Game::prop(const std::string& id) const { return properties(card(id)); }
const std::string& Game::base(const std::string& id) const { return card(id)["base"].str(); }

void Game::ensure_fusion_catalog() {
    for (int i = 0; i < static_cast<int>(players.size()); i++) {
        for (const char* code : {"S9", "S10", "H9", "H10"}) {
            bool present = false;
            for (const auto& u : players[i].z(RESERVE)) if (base(u) == code) { present = true; break; }
            if (!present) {
                std::string id = add_card(i, code, true, Dict{{"reserve_template", true}});
                players[i].z(RESERVE).push_back(id);
            }
        }
    }
}

bool Game::source_live(const std::string& id) const {
    return locate(id).zone == BACK && card(id).get("active", false).truthy();
}

std::vector<std::string> Game::domains(int against) const {
    std::vector<std::string> out;
    for (const auto& u : own(1 - against, BACK))
        if (source_live(u) && !card(u).get("negated").truthy() && base(u) == "HQ" && cat(u) != "monster") out.push_back(u);
    return out;
}

bool Game::locked(int i, const std::string& id) const {
    if (domains(i).empty()) return false;
    int r = rank(id);
    return r == 9 || r == 10;
}

bool Game::fusion_kind(const std::string& id) const {
    const Value& c = card(id);
    Props p = prop(id);
    if (blank_ten(c)) return false;
    const std::string& b = c["base"].str();
    bool native = c.get("fusion").truthy() || one_of(b, {"S9", "S10", "H9", "H10"});
    return p.category == "monster" && (p.rank == 9 || p.rank == 10) &&
           (native || (c.get("definition").truthy() && (p.suit == "S" || p.suit == "H")));
}

bool Game::ritual_kind(const std::string& id) const {
    Props p = prop(id);
    const Value& c = card(id);
    if (blank_ten(c)) return false;
    return p.category == "monster" && (c.get("ritual").truthy() || (c.get("definition").truthy() && p.suit == "D" && p.rank == 10));
}

std::string Game::tribe_abilities(const std::string& id) const {
    if (ritual_kind(id)) {
        std::string out;
        Value abilities = card(id).get("abilities", List{Value("S"), Value("H")});
        for (const auto& a : abilities.list()) if (out.find(a.str()) == std::string::npos) out += a.str();
        return out;
    }
    return fusion_kind(id) ? prop(id).suit : std::string();
}

bool Game::loyal(const std::string& id) const { return tribe_abilities(id).find('S') != std::string::npos; }

int64_t Game::attack(const std::string& id) const {
    const Value& c = card(id);
    Props p = prop(id);
    if (p.category != "monster") return 0;
    int64_t bonus_ = tribe_abilities(id).find('H') != std::string::npos ? 5 : 0;
    Where w = locate(id);
    Value equip = c.get("equip", List{});
    for (const auto& e : equip.list()) {
        const std::string& eq = e.str();
        if (source_live(eq) && cat(eq) != "monster" && (card(eq).get("mode") != Value("shield") || w.owner < 0 || turn != w.owner)) bonus_ += 5;
    }
    return p.rank + bonus_;
}

int64_t Game::bonus(int i) const {
    int64_t n = 0;
    for (const auto& e : effects) if (e["kind"] == Value("extra") && e["actor"] == Value(i)) n++;
    return n;
}

List Game::mirror_history(int i) const {
    List out;
    for (const auto& h : last[1 - i])
        if (h["base"] != Value("SA") && (h["success"].truthy() || h["base"] == Value("H2"))) out.push_back(h);
    return out;
}

void Game::spell_result(const Value& frame_, bool success) {
    Value origin;
    if (frame_.is_dict()) {
        origin = frame_.get("spell_frame");
        if (!origin.truthy()) origin = frame_.get("id");
    } else origin = frame_;
    if (!origin.truthy()) return;
    for (int part = 0; part < 2; part++) {
        for (int j = 0; j < 2; j++) {
            List& records = part == 0 ? history[j] : last[j];
            for (auto& item : records) {
                if (item.get("frame") == origin) {
                    item.dict().set("success", success);
                    item.dict().set("result", success ? "succeeded" : "failed");
                }
            }
        }
    }
}

bool Game::blocked(int i) const {
    for (const auto& e : effects) if (e["kind"] == Value("blocked") && e.get("actor") == Value(i)) return true;
    return false;
}

bool Game::shielded(int i) const {
    for (const auto& u : own(i, BACK))
        if (source_live(u) && one_of(base(u), {"SJ", "CJ"}) && cat(u) != "monster") return true;
    return false;
}

void Game::move(const std::string& id, int i, int zone) {
    Where w = locate(id);
    Value& c = card(id);
    if (w) remove_first(players[w.owner].z(w.zone), id);
    if ((w.zone == FRONT || w.zone == BACK) && ((zone != FRONT && zone != BACK) || zone != w.zone)) {
        List equip = c.get("equip", List{}).list();
        for (const auto& eq : equip) destroy(eq.str(), false);
        c.dict().set("equip", List{});
        if (w.zone == BACK) {
            for (auto& entry : cards) {
                Value& m = entry.second;
                Value* eqs = m.dict().find("equip");
                if (eqs && eqs->is_list() && in(eqs->list(), Value(id))) {
                    auto& l = eqs->list();
                    for (auto it = l.begin(); it != l.end(); ++it) if (*it == Value(id)) { l.erase(it); break; }
                }
            }
        }
        if (c.get("active").truthy()) {
            c.dict().set("active", false);
            List kept;
            for (auto& e : effects) if (e.get("source") != Value(id)) kept.push_back(e);
            effects = std::move(kept);
        }
        c.dict().pop("borrowed");
    }
    if (zone == GRAVE) {
        i = static_cast<int>(c["owner"].as_int());
        c.dict().pop("definition");
        c.dict().pop("restricted");
        if (c.get("ritual").truthy()) zone = EXILE;
        c.dict().pop("fusion");
        c.dict().pop("ritual");
        c.dict().pop("abilities");
        c.dict().set("used", 0);
        c.dict().pop("no_attack");
    }
    if (zone == FRONT) c.dict().set("used", 0);
    players[i].z(zone).push_back(id);
}

void Game::kill_now(const std::string& id) {
    Where w = locate(id);
    if (!w) return;
    // Destruction/negation is never a voluntary release of the domain (v1.13.0).
    move(id, static_cast<int>(card(id)["owner"].as_int()), GRAVE);
}

void Game::destroy(const std::string& id, bool nonphysical) {
    Where w = locate(id);
    if (!w) return;
    const Value& c = card(id);
    if (nonphysical && w.zone == FRONT && ritual_kind(id) && !c.get("saved").truthy() && !own(w.owner, HAND).empty()) {
        ask(w.owner, "儀式體免於破壞：可捨一手牌並放棄一種能力；不選則破壞。", options(own(w.owner, HAND)), 0, 1, Dict{{"kind", "ritual_save"}, {"target", id}});
    } else kill_now(id);
}

void Game::pay_hp(int i, int64_t n) {
    need(players[i].hp > n, "支付代價後須至少保留一點血量");
    players[i].hp -= n;
    check_hp();
}

void Game::check_hp() {
    bool d0 = players.size() > 0 && players[0].hp <= 0, d1 = players.size() > 1 && players[1].hp <= 0;
    if (players.size() == 2 && (d0 || d1)) winner = (d0 && d1) ? Value("draw") : Value(static_cast<int64_t>(d0 ? 1 : 0));
    if (!winner.is_none()) { stack.clear(); prompt = Value(); operation = Value(); }
}

std::vector<std::string> Game::raw_draw(int i, int64_t n) {
    Player& p = players[i];
    std::vector<std::string> got;
    int64_t count = std::min<int64_t>(n, static_cast<int64_t>(p.z(DECK).size()));
    for (int64_t k = 0; k < count; k++) {
        std::string u = p.z(DECK).back();
        p.z(DECK).pop_back();
        p.z(HAND).push_back(u);
        got.push_back(u);
        // lineage = list(set(old lineage + resolving lineage)); set order is irrelevant (membership only)
        Value& c = card(u);
        List merged = c.get("lineage", List{}).list();
        for (const auto& x : resolving_lineage) if (!in(merged, x)) merged.push_back(x);
        List unique;
        for (const auto& x : merged) if (!in(unique, x)) unique.push_back(x);
        c.dict().set("lineage", unique);
    }
    if (static_cast<int64_t>(got.size()) < n) winner = Value(static_cast<int64_t>(1 - i));
    return got;
}

List Game::raw_batch(const List& counts) {
    std::array<bool, 2> failed{};
    for (int j = 0; j < 2; j++) failed[j] = counts[j].as_int() > static_cast<int64_t>(players[j].z(DECK).size());
    if (failed[0] && failed[1]) {
        int64_t h0 = players[0].hp, h1 = players[1].hp;
        winner = h0 == h1 ? Value("draw") : Value(static_cast<int64_t>(h1 > h0 ? 1 : 0));
        return {};
    }
    List events;
    for (int j = 0; j < 2; j++) {
        int64_t n = counts[j].as_int();
        if (n) {
            auto got = raw_draw(j, n);
            if (!got.empty()) events.push_back(Dict{{"actor", j}, {"cards", to_list(got)}});
        }
    }
    return events;
}

Value* Game::push(const std::string& kind, int actor, double speed, Dict data) {
    if (!winner.is_none()) return nullptr;
    // An exclusive hand-off belongs to that quiet window only (v1.13.0).
    for (auto& pending : stack) pending.dict().pop("response_actor");
    Dict f{{"id", uid()}, {"kind", kind}, {"actor", actor}, {"speed", speed_value(speed)}, {"cancelled", false},
           {"lineage", resolving_lineage}, {"immediate", resolving_immediate}};
    for (auto& item : data.items) {
        if (f.contains(item.first)) throw TypeError("got multiple values for keyword argument " + item.first);
        f.set(item.first, item.second);
    }
    if (kind != "attack") {
        Value params = f.get("params", Dict{});
        List targets{params.get("target"), params.get("blast"), params.get("enemy_card"), f.get("target"), f.get("blast")};
        Value extra = params.get("targets");
        if (extra.truthy()) for (const auto& x : extra.list()) targets.push_back(x);
        List origins;
        std::vector<std::string> seen;
        for (const auto& v : targets) {
            if (!v.is_str() || !has_card(v.str()) || in(seen, v.str())) continue;
            seen.push_back(v.str());
            const std::string& u = v.str();
            Where w = locate(u);
            if (w.owner < 0) continue;
            bool visible = w.zone == FRONT || (w.zone == BACK && card(u).get("active").truthy()) || (w.owner==actor && one_of(f.get("base", "").str(), {"H4","D4","CQ"}));
            if (!visible) for (const auto& e : effects) if (e.get("source") == Value(u)) { visible = true; break; }
            if (!visible) for (const auto& pending : stack) if (pending.get("card") == Value(u)) { visible = true; break; }
            const auto& zone_list = own(w.owner, w.zone);
            int64_t index = std::find(zone_list.begin(), zone_list.end(), u) - zone_list.begin() + 1;
            origins.push_back(Dict{{"id", u}, {"owner", w.owner}, {"zone", ZONE_NAMES[w.zone]}, {"index", index},
                                   {"public_label", visible ? Value(label(u)) : Value()}});
        }
        f.set("target_origins", origins);
    }
    if (one_of(kind, {"play", "attack", "summon", "arrival", "fusion", "domain_blast", "release_domain"})) {
        Value c = f.get("card");
        if (c.is_str() && has_card(c.str())) {
            if (!f.contains("public_source")) f.set("public_source", describe(card(c.str())));
            action_notices[actor] = Value(f);
        }
    }
    stack.push_back(Value(std::move(f)));
    Value* frame_ = &stack.back();
    if ((*frame_)["immediate"].truthy() && (can_respond(0) || can_respond(1))) {
        (*frame_)["immediate"] = false;
    }
    arm();
    return frame_;
}

void Game::arm() {
    if (!stack.empty()) {
        Value& top = stack.back();
        top["deadline"] = clock + (top.get("immediate").truthy() ? 0.0 : window_seconds);
        top["passes"] = List{};
    }
}

List Game::effect_references(const Value& f, int viewer) const {
    List refs;
    Value params = f.get("params", Dict{});
    if(f.get("base")==Value("H2")&&(params.get("mode")==Value("damage_draw")||params.get("mode")==Value("opening_draw")))return List{Dict{{"kind","effect"},{"frame",Value()},{"id",Value()},{"base",Value()},{"owner",1-static_cast<int>(f["actor"].as_int())},{"zone",Value()},{"hidden",false},{"label",std::string("對方下次起手的")+(params["mode"]==Value("damage_draw")?"累傷補抽":"一般抽牌")}}};
    Dict material_origins;
    for (const auto& o : f.get_list("material_origins")) if (o.get("id").is_str()) material_origins.set(o["id"].str(), o);
    Value material_values=params.get("materials",List{});if(!material_values.truthy())material_values=f.get("materials",List{});
    for(const auto& value:material_values.list())if(value.is_str()&&has_card(value.str())){
        Value origin = material_origins.get(value.str());
        if (origin.truthy() && !origin.get("public").truthy() && Value(viewer) != origin.get("owner")) continue;
        auto w=locate(value.str());
        std::string side = viewer < 0 ? std::string() : ((origin.truthy() ? origin.get("owner", w.owner) : Value(w.owner)) == Value(viewer) ? "我方 " : "敵方 ");
        refs.push_back(Dict{{"kind","material"},{"id",value},{"base",base(value.str())},{"owner",w.owner},{"zone",w.zone<0?Value():Value(ZONE_NAMES[w.zone])},{"hidden",false},{"label",side+"素材："+label(value.str())}});}
    if(params.get("result").truthy())refs.push_back(Dict{{"kind","result"},{"id",Value()},{"base",params["result"]},{"owner",f["actor"]},{"zone",Value()},{"hidden",false},{"label","召喚目標："+params["result"].str()}});
    Value origins = f.get("target_origins");
    if (origins.is_none()) {
        List computed;
        std::vector<std::string> seen;
        for (const Value& x : {params.get("target"), params.get("blast"), f.get("target")}) {
            if (!x.is_str() || !has_card(x.str()) || in(seen, x.str())) continue;
            seen.push_back(x.str());
            const std::string& u = x.str();
            Where w = locate(u);
            if (w.owner < 0) continue;
            const auto& zone_list = own(w.owner, w.zone);
            int64_t index = std::find(zone_list.begin(), zone_list.end(), u) - zone_list.begin() + 1;
            bool visible = w.zone == FRONT || (w.zone == BACK && card(u).get("active").truthy());
            computed.push_back(Dict{{"id", u}, {"owner", w.owner}, {"zone", ZONE_NAMES[w.zone]}, {"index", index},
                                    {"public_label", visible ? Value(label(u)) : Value()}});
        }
        origins = computed;
    }
    auto side_of = [&](int owner) -> std::string {
        if (viewer < 0) return players[owner].name;
        return owner == viewer ? "己方" : "對方";
    };
    for (const auto& origin : origins.list()) {
        const std::string& u = origin["id"].str();
        int owner = static_cast<int>(origin["owner"].as_int());
        const std::string& zone = origin["zone"].str();
        std::string side = viewer < 0 ? players[owner].name : (owner == viewer ? "我方" : "敵方");
        bool known = origin.get("public_label").truthy() || owner == viewer || (revealed && zone == "hand");
        std::string lab;
        if (origin.get("public_label").truthy()) lab = origin["public_label"].str();
        else if (known) lab = label(u);
        else {
            std::string region = zone == "hand" ? "手牌" : zone == "grave" ? "輪迴" : zone == "back" ? "後場蓋牌" : "牌";
            lab = region + "第 " + std::to_string(origin["index"].as_int()) + " 張";
        }
        refs.push_back(Dict{{"kind", "card"}, {"id", (known || zone == "front" || zone == "back") ? Value(u) : Value()},
                            {"base", known ? Value(base(u)) : Value()}, {"owner", owner}, {"zone", zone},
                            {"hidden", !known}, {"label", side + " " + lab}});
    }
    Value fid = params.get("frame");
    if (!fid.truthy()) fid = refs.empty() ? params.get("event") : Value();
    const Value* target = fid.truthy() ? frame(fid) : nullptr;
    if (target) {
        int actor = static_cast<int>((*target)["actor"].as_int());
        std::string side = side_of(actor);
        const std::string& kind = (*target)["kind"].str();
        std::string lab;
        if (kind == "draw") lab = "抽 " + std::to_string((*target)["count"].as_int()) + " 張的效果";
        else if (kind == "batch_draw") lab = "雙方抽牌效果";
        else if (kind == "added") lab = "新入手 " + std::to_string((*target)["cards"].len()) + " 張的事件";
        else if (kind == "entered") {
            for (const auto& u : (*target)["cards"].list())
                refs.push_back(Dict{{"kind", "effect"}, {"frame", fid}, {"id", u}, {"base", base(u.str())}, {"owner", actor},
                                    {"zone", "front"}, {"hidden", false}, {"label", side + " " + label(u.str()) + " 的登場召喚"}});
            return refs;
        } else if (kind == "fusion") {
            Value result = target->get("params", Dict{}).get("result", "");
            lab = "合體召喚 " + (result.is_str() ? result.str() : result.repr());
        } else {
            Value c = target->get("card");
            lab = (c.truthy() ? label(c.str()) : kind) +
                  (kind == "domain_blast" ? "的炸牌效果" : kind == "summon" ? "的召喚宣告" : kind == "arrival" ? "的出場效果" : "的效果");
        }
        refs.push_back(Dict{{"kind", "effect"}, {"frame", fid}, {"id", target->get("card")}, {"base", target->get("base")},
                            {"owner", actor}, {"zone", Value()}, {"hidden", false}, {"label", side + " " + lab}});
    }
    if (refs.empty() && !params.get("target_player").is_none()) {
        int owner = static_cast<int>(params["target_player"].as_int());
        std::string zone = params.get("target_zone", "grave").str();
        std::string side = side_of(owner);
        std::string region = zone == "hand" ? "手牌" : zone == "grave" ? "輪迴" : zone == "back" ? "後場" : zone;
        Value named = one_of(f.get("base", "").is_str() ? f.get("base", "").str() : std::string(), {"S2", "C2", "H4", "D4"}) ? params.get("name") : Value();
        std::string generic = (named.truthy() && parse_spec(named).truthy()) ? "（籠統指定：" + (named.is_str() ? named.str() : named.repr()) + "）" : "（盲指名）";
        refs.push_back(Dict{{"kind", "region"}, {"id", Value()}, {"owner", owner}, {"zone", zone}, {"hidden", true},
                            {"label", side + " " + region + generic}});
    }
    return refs;
}

Value* Game::draw_event(int i, int64_t n, const std::string& reason, Dict data) {
    Value cost_for = data.get("cost_for");
    Dict full{{"count", n}, {"reason", reason}};
    for (auto& item : data.items) full.set(item.first, item.second);
    Value* f = push("draw", i, cost_for.truthy() ? 8 : resolving_speed, std::move(full));
    Value* parent = frame(cost_for);
    if (f && parent) (*f)["lineage"] = parent->get("lineage", List{});
    return f;
}

void Game::added(int i, const std::vector<std::string>& cards_, Dict data) {
    if (cards_.empty()) return;
    bool opening = data.get("turn_opening").truthy();
    Dict full{{"cards", to_list(cards_)}};
    for (auto& item : data.items) full.set(item.first, item.second);
    Value* event = push("added", i, 2.5, std::move(full));
    if (event && opening) { (*event)["immediate"] = false; arm(); }
}

List Game::options(const std::vector<std::string>& uids) const {
    List out;
    for (const auto& u : uids) out.push_back(Dict{{"value", u}, {"label", label(u)}});
    return out;
}

std::string Game::label(const std::string& id) const {
    if (!has_card(id)) return id;
    Value c = describe(card(id));
    return c["suit"].str() + c["rank"].str() + " " + c["name"].str() + (c["virtual"].truthy() ? "（虛擬）" : "");
}

std::string Game::choice_label(const std::string& id, int viewer, bool known) const {
    Where w = locate(id);
    std::string side = w.owner == viewer ? "我方" : "敵方";
    if (known) return side + " " + label(id);
    const auto& zone_list = own(w.owner, w.zone);
    int64_t index = std::find(zone_list.begin(), zone_list.end(), id) - zone_list.begin() + 1;
    std::string region = w.zone == BACK ? "後場蓋牌" : w.zone == HAND ? "手牌" : w.zone == GRAVE ? "輪迴" : "牌";
    return side + " " + region + " " + std::to_string(index);
}

List Game::field_options(int viewer) const {
    List out;
    for (int i = 0; i < static_cast<int>(players.size()); i++)
        for (int z : {FRONT, BACK}) {
            const auto& zone = players[i].z(z);
            for (size_t j = 0; j < zone.size(); j++) {
                const std::string& u = zone[j];
                bool open = z == FRONT || card(u).get("active").truthy();
                std::string shown = viewer >= 0 ? choice_label(u, viewer, open || i == viewer)
                                                : "玩家" + std::to_string(i + 1) + " · " + (open ? label(u) : "蓋伏牌 " + std::to_string(j + 1));
                out.push_back(Dict{{"value", u}, {"label", shown}});
            }
        }
    return out;
}

void Game::ask(int i, const std::string& text, List opts, int64_t minimum, int64_t maximum, Dict context) {
    for (auto& option : opts) {
        Value uidv = option.get("value");
        if (!uidv.is_str() || !has_card(uidv.str())) continue;
        Where w = locate(uidv.str());
        bool known = w.owner == i || w.zone == FRONT || (w.zone == BACK && card(uidv.str()).get("active").truthy()) || revealed;
        option["label"] = choice_label(uidv.str(), i, known);
    }
    Dict q{{"id", uid("q")}, {"actor", i}, {"text", text}, {"options", std::move(opts)}, {"minimum", minimum},
           {"maximum", maximum}, {"context", std::move(context)}, {"immediate", resolving_immediate}};
    if (prompt.truthy()) {
        Value& after = prompt.dict()["after"];
        if (after.is_none()) after = List{};
        after.list().push_back(Value(std::move(q)));
    } else prompt = Value(std::move(q));
}

bool Game::emergency_eligible(int i) const {
    const Player& p = players[i];
    if (!(1 <= p.turns && p.turns <= 3)) return false;
    for (auto* zone : {&p.z(HAND), &p.z(FRONT), &p.z(BACK)})
        for (const auto& u : *zone) if (is_monster(u)) return false;
    for (const auto& u : p.z(DECK)) if (base(u) == "C8") return true;
    return false;
}

void Game::begin_turn(int i) {
    bool previous = resolving_immediate;
    resolving_immediate = false;
    try { open_turn(i); } catch (...) { resolving_immediate = previous; throw; }
    resolving_immediate = previous;
}

void Game::open_turn(int i) {
    if(prompt.truthy()&&prompt.get("context",Dict{}).get("kind")==Value("emergency"))prompt=Value();
    turn = i;
    Player& p = players[i];
    p.turns += 1; p.normal = false; p.mirror = false;
    for (const auto& u : p.z(FRONT)) card(u)["used"] = 0;
    history[i] = List{};
    int64_t base_count = 1, domain_count=static_cast<int64_t>(domains(i).size()), damage=p.damage;
    p.damage = 0;
    List kept;
    for(const auto& e:effects) {
        if(e.get("actor")==Value(i) && e.get("kind")==Value("damage_draw_ban")) damage=0;
        else if(e.get("actor")==Value(i) && e.get("kind")==Value("opening_draw_ban")) base_count=0;
        else kept.push_back(e);
    }
    effects=std::move(kept);
    auto got=raw_draw(i,base_count+domain_count+damage);
    say(p.name+" 回合起手抽牌：一般 "+std::to_string(base_count)+" 張、域補抽 "+std::to_string(domain_count)+" 張、累傷補抽 "+std::to_string(damage)+" 張");
    if(winner.is_none()) {
        announce_turn_start(i);
        if(!got.empty()) added(i,got,Dict{{"turn_opening",true},{"draw_sources",Dict{{"opening",base_count},{"domain",domain_count},{"damage",damage}}}});
        else offer_emergency(i);
    }
}

void Game::announce_turn_start(int i, bool cancelled) {
    const Player& p = players[i];
    say(p.name + " 的第 " + std::to_string(p.turns) + " 回合開始（" + (cancelled ? "抽牌步驟結束，抽牌效果已被無效" : "起手抽牌已完成") + "）");
}

void Game::offer_emergency(int i) {
    if (winner.is_none() && turn == i && emergency_eligible(i)) {
        for (const auto& u : players[i].z(DECK)) {
            if (base(u) == "C8") {
                ask(i, "回合抽牌已完成，手牌與自己場上皆無怪獸：是否展示手牌並取得梅花八（天降奇兵）？",
                    List{Dict{{"value", u}, {"label", "展示手牌並取得梅花八"}}}, 0, 1, Dict{{"kind", "emergency"}});
                return;
            }
        }
    }
}

std::vector<std::string> Game::response_cards(int i, bool first_only) {
    std::vector<std::string> out;
    for (const auto& u : available(i)) {
        Value menu = controls(*this, i, u, true);
        if (menu["actions"].get("play").truthy()) {
            out.push_back(u);
            if (first_only) break;
        }
    }
    return out;
}

void Game::close_turn(bool skip_hand, Value next_player) {
    int i = turn;
    Player& p = players[i];
    if (!skip_hand && p.z(HAND).size() > 6) {
        int64_t n = static_cast<int64_t>(p.z(HAND).size()) - 6;
        ask(i, "回合結束：須捨棄 " + std::to_string(n) + " 張手牌", options(p.z(HAND)), n, n, Dict{{"kind", "end_discard"}, {"next", next_player}});
        return;
    }
    finish_turn(next_player);
}

void Game::finish_turn(Value next_player) {
    int i = turn;
    finish_turn_no_draw(i);
    round += 1;
    begin_turn(next_player.is_none() ? 1 - i : static_cast<int>(next_player.as_int()));
}

std::string Game::response_signature(int i, const Value* stop) {
    Game probe(*this);
    probe.operation = Value();
    probe.prompt = Value();
    if (stop) {
        std::list<Value> kept;
        for (auto& f : probe.stack) { kept.push_back(f); if (f["id"] == (*stop)["id"]) break; }
        probe.stack = std::move(kept);
    }
    if (!probe.stack.empty()) probe.stack.back().dict().pop("response_actor");
    List choices;
    for (const auto& u : probe.available(i)) {
        Value menu = controls(probe, i, u, true);
        if (menu["actions"].get("play").truthy()) choices.push_back(List{Value(u), menu["actions"]["play"], menu["cost_cards"]});
    }
    Value view = probe.snapshot(i);
    List pub;
    for (const auto& p : view["players"].list())
        pub.push_back(Dict{{"hp", p["hp"]}, {"hand_count", p["hand_count"]}, {"front", p["front"]}, {"back", p["back"]}, {"normal", p["normal"]}, {"damage", p["damage"]}});
    Value raw = Dict{{"choices", choices}, {"players", pub}, {"effects", view["effects"]}, {"turn", turn}, {"round", round}};
    return sha256_hex(python_json(raw));
}

bool Game::completed_response(const Value& frame, int i) {
    if (!in(frame.get("operation_done", List{}).list(), Value(i))) return false;
    Value consents = frame.get("operation_consents");
    return consents.is_dict() && consents.get(std::to_string(i)) == Value(response_signature(i));
}

std::vector<int> Game::pending_responders(const Value& top) {
    std::vector<int> out;
    for (int j = 0; j < 2; j++)
        if (!in(top.get("passes", List{}).list(), Value(j)) && can_respond(j) && !completed_response(top, j)) out.push_back(j);
    return out;
}

bool Game::timer(std::optional<double> now) {
    if (!winner.is_none() || prompt.truthy() || operation.truthy() || stack.empty()) return false;
    double t = now ? *now : clock;
    if (t < stack.back()["deadline"].as_float()) return false;
    {
        // engine.py (2026-11-15): an immediate frame whose consents went stale reopens its window instead of resolving.
        Value& top = stack.back();
        if (top.get("immediate").truthy() && top.get("response_actor").is_none() && !pending_responders(top).empty()) {
            top["immediate"] = false;
            arm();
            version += 1;
            return true;
        }
    }
    Value f = std::move(stack.back());
    stack.pop_back();
    if (!f.get("response_actor").is_none()) f["immediate"] = true;
    resolve(f);
    arm();
    version += 1;
    return true;
}

void Game::drain_immediate() {
    for (int k = 0; k < 200; k++) {
        if (!winner.is_none() || prompt.truthy() || operation.truthy() || stack.empty() || !stack.back().get("immediate").truthy()) break;
        stack.back().dict().pop("response_actor");
        if(!pending_responders(stack.back()).empty()){stack.back()["immediate"]=false;stack.back().dict().pop("response_actor");arm();break;}
        timer();
    }
}

void Game::resolve_paused_recovery() {
    if (!operation.truthy() || !operation.has("recovery_stop")) return;
    for (int k = 0; k < 200; k++) {
        if (!winner.is_none() || !operation.truthy() || prompt.truthy()) return;
        Value stop = operation["recovery_stop"];
        if (stack.empty() || stack.back()["id"] == stop) { operation.dict().pop("recovery_stop"); return; }
        if(stack.back()["kind"]==Value("added")){operation.dict().pop("recovery_stop");return;}
        Value f = std::move(stack.back());
        stack.pop_back();
        resolve(f);
        arm();
    }
}

std::tuple<std::string, int, std::string> Game::lookup_target(int actor, const Value& a) {
    Value target = a.get("target");
    std::string id;
    int owner;
    std::string zone;
    if (target.truthy()) {
        need(target.is_str() && has_card(target.str()), "目標不存在");
        id = target.str();
        Where w = locate(id);
        need(w.owner >= 0, "目標已離開遊戲");
        need(w.owner == actor || w.zone == FRONT || w.zone == BACK || revealed, "隱藏區域不能以內部識別碼指定；請盲指名或盲選");
        owner = w.owner;
        zone = ZONE_NAMES[w.zone];
    } else {
        owner = static_cast<int>(a.get("target_player", 1 - actor).as_int());
        Value zv = a.get("target_zone", "grave");
        zone = zv.is_str() ? zv.str() : std::string();
        need((owner == 0 || owner == 1) && zv.is_str() && one_of(zone, {"hand", "grave", "front", "back"}), "目標區域不合法");
        std::vector<std::string> candidates = own(owner, zone_index(zone));
        if (a.get("blind").truthy()) {
            if (probe_readonly && !candidates.empty()) throw NeedsProbe();
            id = candidates.empty() ? std::string() : rng.choice(candidates);
        } else if (a.get("name").truthy()) {
            Value name = a["name"];
            std::vector<std::vector<std::string>> families={{"H5","D5","紅五","攻守兼備"},{"S4","C4","黑四","惑心之術"},{"S2","C2","黑二","秘術復蘇"},{"S3","C3","黑三"},{"SJ","CJ","黑J","光輝屏障"},{"HK","DK","紅K","奇策封鎖"}};
            std::vector<std::string> pair={name.str()};
            for(const auto& family:families) if(in(family,name.str())){pair={family[0],family[1]};break;}
            for (const auto& u : candidates)
                if (in(pair,base(u)) || Value(label(u)) == name) { id = u; break; }
        } else return {std::string(), owner, zone};
    }
    return {id, owner, zone};
}

void Game::validate_speed(int i, double speed, const std::string& base_, const std::string& action, const std::string& category) {
    if (category == "spell") {
        need(i == turn, "普通卷軸只能己方回合發動");
        bool attacking = false;
        for (const auto& f : stack) if (f["kind"] == Value("attack")) { attacking = true; break; }
        need(!attacking, "攻擊宣告與戰鬥結算期間不可發動普通卷軸；請等待攻擊完成");
        bool summoning = false;
        for (const auto& f : stack) {
            const std::string& k = f["kind"].str();
            Value params = f.get("params", Dict{});
            if (one_of(k, {"summon", "fusion", "entered"}) || (k == "arrival" && (params.get("fusion").truthy() || params.get("ritual").truthy()))) { summoning = true; break; }
        }
        need(!summoning, "召喚與登場結算期間不可發動普通卷軸；請等待召喚完成");
    }
    if (!stack.empty()) {
        const Value& top = stack.back();
        need(top.get("response_actor", i) == Value(i), "請等候對方完成操作或反應窗口");
        const std::string& kind = top["kind"].str();
        Value topbase = top.get("base");
        bool special = base_ == "H2" || (one_of(base_, {"HK", "DK"}) && (topbase == Value("HK") || topbase == Value("DK"))) ||
                       (base_ == "DJ" && kind == "added") || (base_ == "HJ" && kind == "attack") || (base_ == "DQ" && kind == "entered") ||
                       (base_ == "HQ" && action == "play");
        double top_speed = top["speed"].as_float();
        bool same_turn_priority = speed == top_speed && i == turn && top["actor"] != Value(i);
        need(special || speed > top_speed || same_turn_priority, "速度不足以插入；須等目前效果結算。");
    }
    if (one_of(action, {"summon", "set", "attack", "end"})) need(i == turn && stack.empty(), "此動作須在己方可自由行動時進行");
}

void Game::submit(int i, const Value& a, bool dry) {
    need(started && players.size() == 2, "等待另一位玩家");
    need(winner.is_none(), "對局已結束");
    need(a.is_dict(), "無效操作格式");
    Value kindv = a.get("type");
    std::string kind = kindv.is_str() ? kindv.str() : std::string("\x01");
    if (dry && (kind == "start_operation" || kind == "end_operation" || kind == "choose" || kind == "pass" || kind == "play"))
        throw std::logic_error("dry submit covers summon/set/attack/end/discard_equip/release_domain/revert only");
    if (kind == "start_operation") {
        need(operation.is_none(), "已有玩家正在操作");
        need(!stack.empty() && prompt.is_none(), "只能在插入等待窗口開始操作");
        need(!stack.back().get("immediate").truthy(), "目前正在結算");
        need(can_respond(i), "目前沒有符合發動時機的牌可操作");
        operation = Dict{{"actor", i}, {"frame", stack.back()["id"]}, {"remaining", std::max(0.0, stack.back()["deadline"].as_float() - clock)}};
        say(players[i].name + " 開始操作，倒數暫停");
        version += 1;
        return;
    }
    if (kind == "end_operation") {
        need(operation.truthy() && operation["actor"] == Value(i), "只有開始操作的玩家能結束操作");
        operation = Value();
        for (auto& pending : stack) {
            pending["immediate"] = true;
            pending.dict().pop("response_actor");
            Value& done = pending.dict()["operation_done"];
            if (done.is_none()) done = List{};
            if (!in(done.list(), Value(i))) done.list().push_back(Value(i));
        }
        for (auto& pending : stack) {
            std::string signature = response_signature(i, &pending);
            Value& consents = pending.dict()["operation_consents"];
            if (consents.is_none()) consents = Dict{};
            consents.dict().set(std::to_string(i), signature);
        }
        if (!stack.empty() && can_respond(1 - i) && !completed_response(stack.back(), 1 - i)) {
            stack.back()["immediate"] = false;
            stack.back()["response_actor"] = 1 - i;
        }
        if (prompt.truthy()) {
            prompt["immediate"] = true;
            Value* after = prompt.dict().find("after");
            if (after) for (auto& follow : after->list()) follow["immediate"] = true;
        }
        arm();
        bool handed = !stack.empty() && !stack.back().get("response_actor").is_none();
        say(players[i].name + " 操作結束" + (handed ? "，交由對方反應" : "，繼續結算"));
        drain_immediate();
        version += 1;
        return;
    }
    if (kind == "choose") {
        bool immediate = prompt.truthy() && prompt.get("immediate").truthy();
        resolving_immediate = immediate;
        try { choose(i, a); } catch (...) { resolving_immediate = false; throw; }
        resolving_immediate = false;
        resolve_paused_recovery();
        drain_immediate();
        version += 1;
        return;
    }
    need(operation.is_none() || operation["actor"] == Value(i), "對方正在操作，請等候操作結束");
    need(prompt.is_none(), "請先完成待選擇事項");
    Player& p = players[i];
    if (kind == "pass") {
        need(!stack.empty(), "目前沒有插入窗口");
        Value& top = stack.back();
        if (!in(top["passes"].list(), Value(i))) top["passes"].list().push_back(Value(i));
        bool passed=true;for(int j=0;j<2;j++)if(!in(top["passes"].list(),Value(j))&&!completed_response(top,j))passed=false;
        if(passed){top["immediate"]=true;top["deadline"]=clock;drain_immediate();}
        version += 1;
        return;
    }
    if (kind == "play") {
        bool paused_recovery = false;
        if (operation.truthy()) {
            Value c = a.get("card");
            if (c.is_str() && has_card(c.str())) paused_recovery = one_of(base(c.str()), {"S2", "C2"});
            else if (!c.is_str() && !c.is_none() && !c.is_number() && !c.is_bool()) throw TypeError("unhashable type");
        }
        Value stop = stack.empty() ? Value() : stack.back()["id"];
        prepare_play(i, a);
        if (paused_recovery && operation.truthy()) { operation["recovery_stop"] = stop; resolve_paused_recovery(); }
    } else if (kind == "summon") {
        validate_speed(i, 1, "", kind, "monster");
        Value c = a.get("card");
        need(vin(p.z(HAND), c) && is_monster(c.str()), "請選手牌戰靈");
        std::string id = c.str();
        need(!card(id).get("restricted").truthy()&&!card(id).get("definition",Dict{}).get("hand_origin").truthy(), "此定義手牌只能以快於普通卷軸之方式使用");
        bool eligible_special = p.z(HAND).size() == 1 && rank(id) >= 9;
        std::string summon_mode=a.get("mode",eligible_special?"special":"normal").str();
        need(one_of(summon_mode,{"normal","special"}),"請選通常召喚或特殊召喚");
        bool special=summon_mode=="special";need(!special||eligible_special,"單張特殊召喚須手牌僅剩一張九／十");
        need(special || !p.normal, "本回合通常召喚已使用");
        Value sacrifices = a.get("materials", List{});
        int64_t n = (special || rank(id) <= 8) ? 0 : rank(id) - 8;
        valid_list(sacrifices, p.z(FRONT), n, n);
        need(static_cast<int64_t>(p.z(FRONT).size()) - n < 3, "前場已滿");
        if (dry) return;
        bool domain_blocked = locked(i, id);
        bool normal_before = p.normal;
        if (!domain_blocked) {
            for (const auto& s : sacrifices.list()) move(s.str(), static_cast<int>(card(s.str())["owner"].as_int()), GRAVE);
            move(id, i, STAGING);
            if (!special) p.normal = true;
        }
        push("summon", i, 1, Dict{{"card", id}, {"materials", sacrifices}, {"special", special}, {"paid", !domain_blocked}, {"normal_before", normal_before}});
    } else if (kind == "set") {
        validate_speed(i, 0, "", kind, "monster");
        Value c = a.get("card");
        need(vin(p.z(HAND), c) && !is_monster(c.str()), "只能蓋伏手牌卷軸、機關");
        std::string id = c.str();
        need(!card(id).get("restricted").truthy()&&!card(id).get("definition",Dict{}).get("hand_origin").truthy(), "此定義手牌不可蓋伏");
        need(p.z(BACK).size() < 5, "後場已滿");
        if (dry) return;
        move(id, i, BACK);
        card(id)["ready"] = false;
        card(id)["active"] = false;
        say(p.name + " 蓋伏一張牌");
    } else if (kind == "attack") {
        prepare_attack(i, a, dry);
        if (dry) return;
    } else if (kind == "end") {
        validate_speed(i, 3, "", kind, "monster");
        if (dry) return;
        push("end", i, 3);
    } else if (kind == "discard_equip") {
        if(a.get("mode")==Value("copy")) {
            Value u=a.get("card");
            for(const auto& f:stack)need(f.get("card")!=u,"已發動等待結算的虛擬卷軸不可放棄");
            need((vin(p.z(HAND),u)||vin(p.z(BACK),u))&&card(u.str()).get("copy").truthy(),"只能放棄自己持有的鏡像虛擬卷軸");
            // 2026-11-15 ruling: an activated copy may still be given up during the turn it was obtained.
            if(source_live(u.str()))need(i==turn&&card(u.str()).get("copy_until")==Value(round),"已發動的虛擬卷軸只能在取得它的那個回合放棄");
            if(dry)return;move(u.str(),static_cast<int>(card(u.str())["owner"].as_int()),EXILE);say("放棄鏡像虛擬卷軸："+label(u.str()));version++;return;
        }
        Value c = a.get("card");
        need(vin(p.z(BACK), c) && source_live(c.str()), "請選已發動裝備");
        const Value& cd = card(c.str());
        need(cd.get("mode") == Value("spear") && cd.get("attacked").truthy(), "矛攻擊後才可捨棄");
        if (dry) return;
        destroy(c.str());
    } else if (kind == "release_domain") {
        Value c = a.get("card");
        need(vin(p.z(BACK), c) && source_live(c.str()) && base(c.str()) == "HQ", "請選己方域");
        Value target = a.get("blast");
        if (target.truthy()) {
            Where bw = target.is_str() && has_card(target.str()) ? locate(target.str()) : Where{};
            need(target != c && (bw.zone == FRONT || bw.zone == BACK), "請選離場後仍在場上的炸牌目標");
            need(p.hp > 1, "域炸後須保留一血");
        }
        validate_speed(i, 6, "HQ", "release_domain", "trap");
        if (dry) return;
        push("release_domain", i, 6, Dict{{"card", c}, {"blast", target}, {"release_chosen", a.has("blast")}});
    } else if (kind == "revert") {
        Value c = a.get("card");
        need(vin(p.z(HAND), c) && card(c.str()).get("definition", Dict{}).get("portable").truthy(), "僅從輪迴帶出的定義牌可自行還原");
        if (dry) return;
        card(c.str()).dict().pop("definition");
    } else if (kind == "restore_materials") {
        throw RuleError("請使用合體解除");
    } else {
        throw RuleError("未知操作");
    }
    version += 1;
}

void Game::valid_list(const Value& values, const std::vector<std::string>& allowed, int64_t minimum, int64_t maximum) const {
    bool ok = values.is_list();
    if (ok) {
        const auto& l = values.list();
        for (const auto& x : l) if (x.is_list() || x.is_dict()) throw TypeError("unhashable type");
        for (size_t a = 0; a < l.size() && ok; a++)
            for (size_t b = a + 1; b < l.size(); b++) if (l[a] == l[b]) { ok = false; break; }
    }
    need(ok, "請勿重複選牌");
    const auto& l = values.list();
    bool fits = minimum <= static_cast<int64_t>(l.size()) && static_cast<int64_t>(l.size()) <= maximum;
    for (const auto& u : l) if (!vin(allowed, u)) { fits = false; break; }
    need(fits, "選取數量或牌的位置不符");
}

void Game::discard_cost(int i, const Value& values, int64_t n, const std::string& source) {
    std::vector<std::string> pool;
    for (const auto& u : own(i, HAND)) if (source.empty() || u != source) pool.push_back(u);
    valid_list(values, pool, n, n);
    for (const auto& u : values.list()) move(u.str(), i, GRAVE);
}

void Game::prepare_attack(int i, const Value& a, bool dry) {
    validate_speed(i, 0, "", "attack", "monster");
    Player& p = players[i];
    int enemy = 1 - i;
    need(round > 0, "先攻首回合不可攻擊");
    need(!blocked(i) && !shielded(enemy), "目前有禁攻效果");
    Value c = a.get("card");
    need(vin(p.z(FRONT), c), "請選己方戰靈");
    std::string id = c.str();
    const Value& cd = card(id);
    need(is_monster(id) && !blank_ten(cd) && !locked(i, id) && cd.get("no_attack") != Value(round), "此戰靈目前不可攻擊");
    need(cd["used"].as_int() < 1 + bonus(i), "攻擊權已耗盡");
    bool sweep = false;
    for (const auto& e : effects) if (e["kind"] == Value("sweep") && e["target"] == Value(id)) { sweep = true; break; }
    List targets;
    if (sweep) targets = to_list(own(enemy, FRONT));
    else if (a.get("target").truthy()) targets.push_back(a["target"]);
    if (!own(enemy, FRONT).empty()) {
        bool ok = !targets.empty();
        for (const auto& u : targets) if (!(vin(own(enemy, FRONT), u) && attack(id) >= attack(u.str()))) { ok = false; break; }
        need(ok, "不可越過前場直攻，亦不可下打上");
    } else need(targets.empty(), "對手前場為空，請直接攻擊");
    if (dry) return;
    Dict target_power;
    for (const auto& u : targets) target_power.set(u.str(), attack(u.str()));
    push("attack", i, 0, Dict{{"card", id}, {"targets", targets}, {"power", attack(id)}, {"target_power", target_power}});
    std::vector<std::string> names;
    for (const auto& u : targets) names.push_back(label(u.str()));
    say(p.name + " 宣告以 " + label(id) + " 攻擊 → " + (targets.empty() ? players[enemy].name + "（直接攻擊）" : join(names, "、")));
}

}  // namespace xz
