// engine.py port, part 3: turn end, prompts (choose), available, snapshot, opponent_action, transact.
#include <algorithm>
#include <cmath>
#include <set>
#include "engine.hpp"
#include "profile.hpp"

namespace xz {

namespace {
bool one_of(const std::string& s, std::initializer_list<const char*> options) {
    for (auto* o : options) if (s == o) return true;
    return false;
}
bool vin(const std::vector<std::string>& list, const Value& v) { return v.is_str() && in(list, v.str()); }
int owner_of(const Game& g, const std::string& id) { return static_cast<int>(g.card(id)["owner"].as_int()); }
std::string join(const std::vector<std::string>& items, const std::string& sep) {
    std::string out;
    for (size_t n = 0; n < items.size(); n++) { if (n) out += sep; out += items[n]; }
    return out;
}
Value number(double x) {
    if (std::floor(x) == x && std::fabs(x) < 1e15) return Value(static_cast<int64_t>(x));
    return Value(x);
}
}  // namespace

void Game::finish_skipped_turn(int i) {
    finish_turn_no_draw(i);
    round += 1;
    finish_turn_no_draw(1 - i);
    players[1 - i].turns += 1;
    round += 1;
    stack.clear();
    begin_turn(i);
}

void Game::finish_turn_no_draw(int i) {
    last[i] = history[i];
    List kept;
    for (auto& e : effects) if (e.get("until") != Value(round)) kept.push_back(e);
    effects = std::move(kept);
    size_t count = cards.size();
    for (size_t k = 0; k < count; k++) {
        const std::string uid_ = cards[k].first;
        Value& c = cards[k].second;
        Where w = locate(uid_);
        if (w.owner < 0) continue;
        int owner = w.owner, z = w.zone;
        Value definition = c.get("definition");
        if (definition.truthy() && definition["until"].as_int() <= round) {
            c.dict().pop("definition");
            if ((z == FRONT || z == BACK) && (is_monster(uid_) != (z == FRONT))) {
                int dest = is_monster(uid_) ? FRONT : BACK;
                if (own(owner, dest).size() < static_cast<size_t>(dest == FRONT ? 3 : 5)) {
                    move(uid_, owner, dest);
                    Value suspended = cards[k].second.dict().pop_value("suspended_active", false);
                    if (suspended.truthy()) cards[k].second["active"] = true;
                } else destroy(uid_);
            }
            Where w2 = locate(uid_);
            owner = w2.owner; z = w2.zone;
        }
        if (c.get("restricted").truthy() && z == HAND) {
            move(uid_, owner_of(*this, uid_), GRAVE);
            Where w2 = locate(uid_);
            owner = w2.owner; z = w2.zone;
        }
        if (z == BACK && owner == i) c["ready"] = true;
        if (z == BACK && c.get("active").truthy()) {
            Value mode = c.get("mode");
            std::string m = mode.truthy() ? mode.str() : std::string("spear");
            Value expires = c.get("expires");
            if (one_of(base(uid_), {"H5", "D5"}) && m == "spear") destroy(uid_);
            else if (!expires.is_none() && expires.as_int() <= round) destroy(uid_);
            else if (c.get("enemy_turns").truthy() && owner != i) {
                c["enemy_turns"] = c["enemy_turns"].as_int() - 1;
                if (!c["enemy_turns"].truthy()) destroy(uid_);
            }
        }
        Value borrowed = c.get("borrowed");
        if (borrowed.truthy() && borrowed["until"].as_int() <= round && z == FRONT) {
            int home = static_cast<int>(borrowed["from"].as_int());
            c.dict().pop("borrowed");
            if (own(home, FRONT).size() < 3 && !locked(home, uid_)) move(uid_, home, FRONT);
            else destroy(uid_);
        }
        if (c.get("copy").truthy() && c.get("copy_until", round + 1).as_int() <= round && z != FRONT && z != BACK)
            move(uid_, owner_of(*this, uid_), EXILE);
    }
}

void Game::choose(int i, const Value& a) {
    Value q = prompt;
    need(q.truthy() && q["actor"] == Value(i), "目前沒有你的選擇事項");
    need(a.get("prompt") == q["id"], "選擇事項已更新");
    Value values = a.get("values", List{});
    std::vector<std::string> allowed;
    for (const auto& o : q["options"].list()) allowed.push_back(o["value"].is_str() ? o["value"].str() : o["value"].repr());
    valid_list(values, allowed, q["minimum"].as_int(), q["maximum"].as_int());
    prompt = Value();
    const Value& ctx = q["context"];
    const std::string kind = ctx["kind"].str();
    const List& vals = values.list();
    auto v0 = [&]() -> const Value& { if (vals.empty()) throw IndexError("list index out of range"); return vals[0]; };
    if (kind == "discard") {
        for (const auto& u : vals) if (vin(own(i, HAND), u)) move(u.str(), owner_of(*this, u.str()), GRAVE);
    } else if (kind == "end_discard") {
        for (const auto& u : vals) move(u.str(), owner_of(*this, u.str()), GRAVE);
        finish_turn(ctx.get("next"));
    } else if (kind == "ritual_draw") {
        draw_event(i, std::stoll(v0().str()), "儀式自選抽牌", Dict{{"cost_for", ctx["frame"]}});
    } else if (kind == "recover") {
        Value result = recover(static_cast<int>(ctx["actor"].as_int()), ctx["base"].str(), v0().str(), ctx.get("spell_frame"));
        if (!result.is_none()) spell_result(ctx.get("spell_frame"), result.truthy());
    } else if (kind == "coffin_sacrifice") {
        Value action = ctx["action"];
        action["sacrifice"] = v0();
        prepare_play(i, action);
    } else if (kind == "domain_negate_all") {
        Value source = ctx["source"];
        if (!vals.empty() && (vals[0] == Value("whole_domain") || vals[0] == source) && source_live(source.str())) negate_domain(source.str());
    } else if (kind == "restore") {
        restore(static_cast<int>(ctx["actor"].as_int()), to_ids(values));
    } else if (kind == "kill") {
        for (const auto& u : vals) destroy(u.str());
    } else if (kind == "emergency") {
        if (!vals.empty()) {
            need(emergency_eligible(i) && vin(own(i, DECK), vals[0]), "梅花八須手牌與自己場上皆無怪獸，且仍在前三個專屬回合");
            std::vector<std::string> labels, back_labels;
            for (const auto& u : own(i, HAND)) labels.push_back(label(u));
            for (const auto& u : own(i, BACK)) back_labels.push_back(label(u));
            // 2026-11-15 ruling: the reveal covers the hand and the face-down back row alike.
            say(players[i].name + " 展示手牌：" + (labels.empty() ? std::string("（無）") : join(labels, "、")) + "；後場蓋牌：" + (back_labels.empty() ? std::string("（無）") : join(back_labels, "、")));
            action_notices[i] = Dict{{"id", q["id"]}, {"actor", i}, {"kind", "emergency"}, {"card", vals[0]},
                                     {"public_source", describe(card(vals[0].str()))}, {"params", Dict{}}, {"cancelled", false}};
            move(vals[0].str(), i, HAND);
            added(i, to_ids(values), Dict{{"spell_frame", q["id"]}});
            draw_event(1-i,1,"天降奇兵代價",Dict{{"cost_for",q["id"]}});
        }
    } else if (kind == "domain_exit") {
        if (ctx.get("voluntary").truthy()) release_domain(i, ctx["source"].str(), vals.empty() ? Value() : vals[0]);
    } else if (kind == "domain_enter") {
        if (!vals.empty() && source_live(ctx["source"].str())) domain_blast(i, ctx["source"].str(), vals[0].str());
    } else if (kind == "ritual_save") {
        if (!vals.empty()) {
            move(vals[0].str(), owner_of(*this, vals[0].str()), GRAVE);
            List opts;
            for (const auto& s : card(ctx["target"].str()).get_list("abilities", List{Value("S"), Value("H")}))
                opts.push_back(Dict{{"value", s}, {"label", s == Value("S") ? "放棄黑桃能力" : "放棄紅心能力"}});
            ask(i, "選擇放棄一種儀式體能力", opts, 1, 1, Dict{{"kind", "ritual_ability"}, {"target", ctx["target"]}});
        } else kill_now(ctx["target"].str());
    } else if (kind == "ritual_ability") {
        Value& c = card(ctx["target"].str());
        Value& abilities = c.dict()["abilities"];
        if (abilities.is_none()) abilities = List{Value("S"), Value("H")};
        auto& l = abilities.list();
        auto it = std::find(l.begin(), l.end(), v0());
        if (it == l.end()) throw std::invalid_argument("list.remove(x): x not in list");
        l.erase(it);
        c["saved"] = true;
    } else if (kind == "steal") {
        Value result = steal(static_cast<int>(ctx["actor"].as_int()), v0().str(), ctx.get("source"), ctx.get("spell_frame"));
        if (!result.is_none()) spell_result(ctx.get("spell_frame"), result.truthy());
    } else if (kind == "domain_steal") {
        Value result = v0() == Value("allow") ? complete_steal(static_cast<int>(ctx["actor"].as_int()), ctx["target"].str(), ctx.get("source")) : Value(false);
        spell_result(ctx.get("spell_frame"), result.truthy());
    } else if (kind == "double_definition") {
        Value* first = frame(ctx["first"]);
        Value* second = frame(ctx["second"]);
        if (first && second) {
            if (v0() == Value("agree")) {
                auto second_it = std::find_if(stack.begin(), stack.end(), [&](const Value& f) { return &f == second; });
                auto first_it = std::find_if(stack.begin(), stack.end(), [&](const Value& f) { return &f == first; });
                stack.splice(first_it, stack, second_it);
            } else {
                int actor = static_cast<int>((*first)["actor"].as_int());
                Value params = (*first)["params"];
                List opts;
                for (const auto& entry : cards) {
                    const std::string& u = entry.first;
                    Where w = locate(u);
                    if (w.zone != FRONT && w.zone != BACK && !(w.owner == actor && (w.zone == HAND || w.zone == GRAVE))) continue;
                    try { validate_definition(actor, u, params); } catch (const RuleError&) { continue; }
                    opts.push_back(Dict{{"value", u}, {"label", label(u)}});
                }
                if (!opts.empty())
                    ask(actor, "雙定義：回合方已宣告目標；你可更換目標，但必須發動。", opts, 1, 1, Dict{{"kind", "definition_retarget"}, {"frame", (*first)["id"]}});
            }
        }
    } else if (kind == "definition_retarget") {
        Value* f = frame(ctx["frame"]);
        if (f) {
            Value& params = (*f)["params"];
            Value old = params.get("protected");
            Value u = v0();
            Where w = locate(u.str());
            if (old.truthy() && old != u && locate(old.str()).zone == HAND) move(old.str(), owner_of(*this, old.str()), GRAVE);
            bool own_hand = Value(w.owner) == (*f)["actor"] && w.zone == HAND && params.get("payment", "hand") == Value("hand");
            params["target"] = u;
            params["target_player"] = w.owner < 0 ? Value() : Value(w.owner);
            params["target_zone"] = w.zone < 0 ? Value() : Value(ZONE_NAMES[w.zone]);
            params["protected"] = own_hand ? u : Value();
        }
    } else if (kind == "exchange_first") {
        int actor = static_cast<int>(ctx["actor"].as_int());
        const std::string u = v0().str();
        move(u, actor, HAND);
        added(actor, {u});
        std::vector<std::string> opts;
        for (const auto& v : own(actor, HAND)) if (v != u) opts.push_back(v);
        if (!opts.empty()) ask(1 - actor, "巧取豪奪：選一張，不可取回剛被拿走的牌", options(opts), 1, 1, Dict{{"kind", "exchange_second"}, {"actor", actor}});
        else revealed = false;
    } else if (kind == "exchange_second") {
        int actor = static_cast<int>(ctx["actor"].as_int());
        move(v0().str(), 1 - actor, HAND);
        added(1 - actor, to_ids(values));
        revealed = false;
    }
    Value after = q.get("after", List{});
    for (const auto& follow : after.list()) {
        if (prompt.truthy()) {
            Value& list = prompt.dict()["after"];
            if (list.is_none()) list = List{};
            list.list().push_back(follow);
        } else prompt = follow;
    }
    arm();
}

std::vector<std::string> Game::available(int i) {
    ScopeTimer timer_(P_AVAILABLE);
    std::vector<std::string> out;
    if (!started || !winner.is_none() || prompt.truthy()) return out;
    Player& p = players[i];
    std::vector<std::string> pool = p.z(HAND);
    pool.insert(pool.end(), p.z(BACK).begin(), p.z(BACK).end());
    pool.insert(pool.end(), p.z(FRONT).begin(), p.z(FRONT).end());
    for (const auto& uid_ : pool) {
        bool pending = false;
        for (const auto& f : stack) if (f["kind"] == Value("play") && f.get("card") == Value(uid_)) { pending = true; break; }
        if (pending) continue;
        std::string category = cat(uid_);
        std::string base_ = base(uid_);
        int z = locate(uid_).zone;
        if (!has_name(base_) && !(is_monster(uid_) && loyal(uid_))) continue;
        if (category == "monster" && !one_of(base_, {"C6", "C8"}) && !loyal(uid_)) continue;
        if (category == "monster" && loyal(uid_)) base_ = "builtin";
        const Value& c = card(uid_);
        if ((category == "trap" || category == "counter") && (z != BACK || !c.get("ready").truthy() || c.get("active").truthy())) continue;
        if (c.get("active").truthy() && z == BACK) continue;
        double speed = category == "monster" ? 4 : speed_of(category);
        try { validate_speed(i, speed, base_, "play", category); } catch (const RuleError&) { continue; }
        if (base_ == "SA" && i != turn) continue;
        if (base_ == "C6" && (i == turn || z != HAND)) continue;
        if (base_ == "C8") continue;
        int64_t hand_cost = one_of(base_, {"S2", "C2", "DJ"}) ? 2 : one_of(base_, {"HA", "C5"}) ? 1 : 0;
        int64_t others = 0;
        for (const auto& u : p.z(HAND)) if (u != uid_) others++;
        if (others < hand_cost) continue;
        int64_t hp_cost = one_of(base_, {"H2", "S5", "SK"}) ? 2 : one_of(base_, {"S4", "C4", "DQ", "HK", "DK"}) ? 1 : 0;
        if (hp_cost && p.hp <= hp_cost) continue;
        if (one_of(base_, {"SQ", "CK"}) && round == 0) continue;
        if (base_ == "SA" && (p.mirror || mirror_history(i).empty())) continue;
        if (base_ == "CA" && (static_cast<int64_t>(p.z(HAND).size()) - (in(p.z(HAND), uid_) ? 1 : 0) >= 3 || own(1 - i, HAND).size() >= 4)) continue;
        if (one_of(base_, {"H5", "D5", "C5"}) && p.z(FRONT).empty()) continue;
        if ((base_ == "C5" || (z == FRONT && loyal(uid_))) && (blocked(i) || shielded(1 - i))) continue;
        if (base_ == "C5" && own(1 - i, FRONT).empty()) continue;
        if (one_of(base_, {"S4", "C4"})) {
            bool any_target = false;
            for (const auto& u : own(1 - i, FRONT)) if (!loyal(u)&&!locked(i,u)) { any_target = true; break; }
            if (p.z(FRONT).size() >= 3 || !any_target) continue;
        }
        if (base_ == "DA") {
            int64_t n = 0;
            for (const auto* zone : {&p.z(FRONT), &p.z(BACK)}) for (const auto& u : *zone) if (u != uid_) n++;
            if (n < 2) continue;
        }
        if (one_of(base_, {"H2", "HK", "DK"}) && stack.empty()) {
            bool any_target = false;
            for (const auto& entry : cards) {
                const std::string& u = entry.first;
                if (source_live(u)) { any_target = true; break; }
                if (base_ == "H2") { int zz = locate(u).zone; if (zz == FRONT || zz == BACK) { any_target = true; break; } }
            }
            if (!any_target && !(base_ == "H2" && (!effects.empty()||i==turn))) continue;
        }
        if (base_ == "HJ" && !(!stack.empty() && stack.back()["kind"] == Value("attack") && stack.back()["actor"] != Value(i))) continue;
        if (base_ == "DJ") {
            bool any_event = false;
            for (const auto& f : stack) if (f["kind"] == Value("added") && f["actor"] != Value(i)) { any_event = true; break; }
            if (!any_event) continue;
        }
        if (base_ == "DQ") {
            bool any_event = false;
            for (const auto& f : stack) {
                if (f["kind"] == Value("entered") && f["actor"] != Value(i)) {
                    for (const auto& u : f["cards"].list()) if (vin(own(1 - i, FRONT), u) && !loyal(u.str())) { any_event = true; break; }
                }
                if (any_event) break;
            }
            if (p.z(FRONT).empty() || !any_event) continue;
        }
        out.push_back(uid_);
    }
    return out;
}

Value Game::snapshot(int i) {
    ScopeTimer timer_(P_SNAPSHOT);
    List ps;
    for (int j = 0; j < static_cast<int>(players.size()); j++) {
        const Player& p = players[j];
        Dict item{{"name", p.name}, {"hp", p.hp}, {"normal", p.normal}, {"damage", p.damage}, {"turns", p.turns}};
        if (i == j) item.set("mirror_used", p.mirror);
        item.set("deck", static_cast<int64_t>(p.z(DECK).size()));
        item.set("hand_count", static_cast<int64_t>(p.z(HAND).size()));
        item.set("grave_count", static_cast<int64_t>(p.z(GRAVE).size()));
        List reserve;
        for (const auto& o : options(p.z(RESERVE))) {
            Value entry = o;
            entry["card"] = describe(card(o["value"].str()));
            reserve.push_back(entry);
        }
        item.set("reserve", reserve);
        if (i == j || revealed) { List hand; for (const auto& u : p.z(HAND)) hand.push_back(describe(card(u))); item.set("hand", hand); }
        else item.set("hand", Value());
        double reveal_until=0;for(const auto& e:effects)if(e.get("kind")==Value("grave_reveal")&&e.get("actor")==Value(i)&&e.get("target_player")==Value(j))reveal_until=std::max(reveal_until,e.get("expires",0).as_float());
        item.set("grave_reveal_until",reveal_until>reveal_time()?Value(reveal_until):Value());
        if(!winner.is_none()){List deck;for(const auto& u:p.z(DECK))deck.push_back(describe(card(u)));item.set("deck_cards",deck);}
        if (i == j || reveal_until>reveal_time()) { List grave; for (const auto& u : p.z(GRAVE)) grave.push_back(describe(card(u))); item.set("grave", grave); }
        else item.set("grave", Value());
        List front;
        for (const auto& u : p.z(FRONT)) {
            Value d = describe(card(u));
            const Value& c = card(u);
            d["attack"] = attack(u);
            d["used"] = c["used"];
            d["attacks"] = 1 + bonus(j);
            d["passive"] = locked(j, u);
            d["no_attack"] = blank_ten(c) || c.get("no_attack") == Value(round);
            List equip;
            for (const auto& e : c["equip"].list()) equip.push_back(label(e.str()));
            d["equip"] = equip;
            d["fusion"] = fusion_kind(u);
            d["ritual"] = ritual_kind(u);
            front.push_back(d);
        }
        item.set("front", front);
        List back;
        for (const auto& u : p.z(BACK)) {
            const Value& c = card(u);
            if (i == j || c.get("active").truthy()) {
                Value d = describe(c);
                d["ready"] = c.get("ready", false);
                d["active"] = c.get("active", false);
                d["mode"] = c.get("mode");
                d["attacked"] = c.get("attacked").truthy();
                d["negated"] = c.get("negated").truthy();
                d["enemy_turns"] = c.get("enemy_turns");d["activated_round"] = c.get("activated_round");
                back.push_back(d);
            } else back.push_back(Dict{{"id", u}, {"hidden", true}, {"ready", c.get("ready", false)}});
        }
        item.set("back", back);
        ps.push_back(Value(std::move(item)));
    }
    List public_stack;
    static const std::vector<std::pair<std::string, std::string>> axis_labels = {
        {"S", "黑桃"}, {"H", "紅心"}, {"C", "梅花"}, {"D", "方塊"}, {"monster", "戰靈"}, {"spell", "普通卷軸"},
        {"upper", "上級卷軸"}, {"special", "特級卷軸"}, {"trap", "普通機關"}, {"counter", "反制機關"}};
    for (const auto& f : stack) {
        const std::string& kind = f["kind"].str();
        Value c = f.get("card");
        std::string lab;
        if (c.truthy()) lab = label(c.str());
        else { Value reason = f.get("reason", f["kind"]); lab = reason.is_str() ? reason.str() : reason.repr(); }
        if (kind == "added") lab = "新入手 " + std::to_string(f["cards"].len()) + " 張（打落時機）";
        if (kind == "entered") lab = "新登場 " + std::to_string(f["cards"].len()) + " 隻（復棺時機）";
        List references = kind != "attack" ? effect_references(f, i) : List{};
        if (kind == "domain_blast") lab += " 炸牌";
        if (!references.empty()) {
            std::vector<std::string> labels;
            for (const auto& r : references) labels.push_back(r["label"].str());
            lab += " → " + join(labels, "、");
        }
        if (f.get("base") == Value("CQ")) {
            Value params = f.get("params", Dict{});
            std::string axis = params.get("suit").truthy() ? "花色" : "屬性";
            Value value = params.get("suit");
            if (!value.truthy()) value = params.get("category");
            std::string shown = value.is_str() ? value.str() : (value.is_none() ? "None" : value.repr());
            for (const auto& item : axis_labels) if (value == Value(item.first)) { shown = item.second; break; }
            lab += "（只改" + axis + "：" + shown + "）";
        }
        Dict pub{{"id", f["id"]}, {"kind", f["kind"]}, {"actor", f["actor"]}, {"speed", f["speed"]}, {"cancelled", f["cancelled"]},
                 {"deadline", f["deadline"]}, {"label", lab}, {"base", f.get("base")}, {"card", f.get("card")}, {"immediate", f.get("immediate").truthy()}};
        if (f.get("public_source").truthy()) pub.set("source", f["public_source"]);
        Value materials=f.get("materials");if(!materials.truthy())materials=f.get("params",Dict{}).get("materials");
        if(materials.truthy()){
            std::set<std::string> visible_materials;
            for(const auto& r:references)if(r["kind"]==Value("material")&&r.get("id").is_str())visible_materials.insert(r["id"].str());
            List shown;for(const auto& u:materials.list())if(u.is_str()&&visible_materials.count(u.str()))shown.push_back(describe(card(u.str())));pub.set("materials",shown);
        }
        if(f.get("params",Dict{}).get("result").truthy())pub.set("result",f["params"]["result"]);
        if (!references.empty()) pub.set("effect_targets", references);
        if (!f.get("response_actor").is_none()) pub.set("response_actor", f["response_actor"]);
        if (kind == "attack") {
            std::string target_label;
            if (f["targets"].truthy()) {
                std::vector<std::string> labels;
                for (const auto& u : f["targets"].list()) labels.push_back(label(u.str()));
                target_label = join(labels, "、");
            } else target_label = players[1 - f["actor"].as_int()].name + "（直接攻擊）";
            pub.set("targets", f["targets"]);
            pub.set("power", f["power"]);
            pub.set("target_label", target_label);
            pub.set("label", lab + " → " + target_label);
        }
        if (kind == "draw") { pub.set("count", f["count"]); pub.set("turn_opening", f.get("turn_opening").truthy()); }
        if (kind == "added") { pub.set("count", static_cast<int64_t>(f["cards"].len())); pub.set("turn_opening", f.get("turn_opening").truthy()); }
        if (kind == "entered") pub.set("cards", f["cards"]);
        Value target = f.get("params", Dict{}).get("target");
        if (target.truthy()) {
            Where w = target.is_str() ? locate(target.str()) : Where{};
            if (w.zone == FRONT || w.zone == BACK) pub.set("target", target);
        }
        public_stack.push_back(Value(std::move(pub)));
    }
    Value public_prompt;
    if (prompt.truthy()) {
        Dict qd{{"id", prompt["id"]}, {"actor", prompt["actor"]}, {"text", prompt["text"]}};
        if (prompt["actor"] == Value(i)) { qd.set("options", prompt["options"]); qd.set("minimum", prompt["minimum"]); qd.set("maximum", prompt["maximum"]); }
        public_prompt = Value(std::move(qd));
    }
    List public_effects;
    for (const auto& e : effects) {
        Value source = e.get("source");
        bool known = source.is_str() && has_card(source.str());
        public_effects.push_back(Dict{{"kind", e["kind"]}, {"actor", e.get("actor")}, {"source", source}, {"target", e.get("target")},
                                      {"source_base", known ? Value(base(source.str())) : Value()},
                                      {"source_label", known ? Value(label(source.str())) : Value()}});
    }
    std::vector<std::string> avail = available(i);
    Value targeting, attack_;
    for (auto it = public_stack.rbegin(); it != public_stack.rend(); ++it)
        if (it->get("effect_targets").truthy() && !(*it)["cancelled"].truthy()) { targeting = *it; break; }
    for (auto it = public_stack.rbegin(); it != public_stack.rend(); ++it)
        if ((*it)["kind"] == Value("attack") && !(*it)["cancelled"].truthy()) { attack_ = *it; break; }
    if (attack_.truthy()) {
        bool ready = !prompt.truthy() && winner.is_none() && public_stack.back()["id"] == attack_["id"] &&
                     !(operation.truthy() && operation["actor"] != Value(i));
        Value reflection;
        if (ready && attack_["actor"] != Value(i))
            for (const auto& u : avail) if (base(u) == "HJ") { reflection = Value(u); break; }
        attack_["reflection_card"] = reflection;
    }
    bool opening = false;
    for (const auto& f : stack) if (f["kind"] == Value("draw") && f.get("turn_opening").truthy() && f["actor"] == Value(turn)) { opening = true; break; }
    List log_tail;
    size_t start = log.size() > 60 ? log.size() - 60 : 0;
    for (size_t k = start; k < log.size(); k++) log_tail.push_back(log[k]);
    Dict out{{"players", ps}, {"you", i}, {"turn", turn}, {"round", round}, {"winner", winner}, {"stack", public_stack},
             {"prompt", public_prompt}, {"log", log_tail}, {"available", to_list(avail)}, {"attack", attack_}, {"targeting", targeting},
             {"opponent_action", opponent_action(i)}, {"last_spells",last[1-i]}, {"mirror_spells",mirror_history(i)}, {"turn_phase", opening ? "opening_draw" : "main"}, {"effects", public_effects},
             {"version", version}, {"server_time", clock}, {"started", started}, {"revealed", revealed}, {"operation", operation},
             {"window_seconds", number(window_seconds)}};
    return Value(std::move(out));
}

Value Game::opponent_action(int viewer) const {
    const Value& f = action_notices[1 - viewer];
    if (!f.truthy()) return Value();
    const Value* current = frame(f["id"]);
    const Value& data = current ? *current : f;
    Value spell = f.get("spell_frame");
    bool pending = current != nullptr;
    if (!pending) {
        for (const auto& fr : stack) {
            Value sf = fr.get("spell_frame"), cf = fr.get("cost_for");
            auto in_origins = [&](const Value& v) { return !v.is_none() && (v == f["id"] || (!spell.is_none() && v == spell)); };
            if (in_origins(sf) || in_origins(cf)) { pending = true; break; }
        }
    }
    Dict result{{"id", f["id"]}, {"actor", f["actor"]}, {"kind", f["kind"]}, {"source", f["public_source"]},
                {"cancelled", data.get("cancelled").truthy()}, {"resolved", !pending}, {"label", label(f["card"].str())}};
    if (f["kind"] == Value("attack")) {
        result.set("power", f["power"]);
        List targets;
        std::vector<std::string> labels;
        for (const auto& u : f["targets"].list()) { targets.push_back(Dict{{"id", u}, {"label", label(u.str())}}); labels.push_back(label(u.str())); }
        result.set("targets", targets);
        result.set("label", result.at("label").str() + " → " + (labels.empty() ? std::string("直接攻擊我方") : join(labels, "、")));
    } else {
        List targets = effect_references(f, viewer);
        result.set("targets", targets);
        if (!targets.empty()) {
            std::vector<std::string> labels;
            for (const auto& t : targets) labels.push_back(t["label"].str());
            result.set("label", result.at("label").str() + " → " + join(labels, "、"));
        }
    }
    return Value(std::move(result));
}

void Game::transact(int i, const Value& a) {
    ScopeTimer timer_(P_TRANSACT);
    Game backup = [&] { ScopeTimer copy_(P_GAME_COPY); return Game(*this); }();
    try {
        submit(i, a);
    } catch (const RuleError&) {
        *this = std::move(backup);
        throw;
    } catch (const std::exception&) {
        *this = std::move(backup);
        throw RuleError("操作參數不完整或不合法");
    }
}

}  // namespace xz
