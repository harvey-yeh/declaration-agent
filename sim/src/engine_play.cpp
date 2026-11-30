// engine.py port, part 2: prepare_play, validate_definition, frame resolution and card effects.
#include <algorithm>
#include <cmath>
#include <set>
#include "engine.hpp"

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
void add_lineage(List& lineage, const Value& item) { if (!in(lineage, item)) lineage.push_back(item); }
bool str_contains(const std::string& haystack, const Value& needle) {
    if (!needle.is_str()) throw TypeError("'in <string>' requires string as left operand");
    return haystack.find(needle.str()) != std::string::npos;
}
}  // namespace

void Game::prepare_play(int i, const Value& a, bool validate_only) {
    Player& p = players[i];
    int enemy = 1 - i;
    Value uidv = a.get("card");
    need(uidv.is_str() && has_card(uidv.str()), "請選擇要發動的牌");
    const std::string uid_ = uidv.str();
    Where w = locate(uid_);
    need(w.owner == i && (w.zone == HAND || w.zone == BACK || w.zone == FRONT), "只能使用自己手牌或場上牌");
    const int zone = w.zone;
    for (const auto& f : stack) need(!(f["kind"] == Value("play") && f.get("card") == uidv), "此牌正在等待結算，不能重複發動");
    std::string base_ = base(uid_);
    std::string category = cat(uid_);
    double speed = speed_of(category);
    if(zone==HAND&&(card(uid_).get("restricted").truthy()||card(uid_).get("definition",Dict{}).get("hand_origin").truthy()))need(speed>2,"被定義手牌只能以快於普通卷軸的方式使用");
    Value mode_v = a.get("mode");
    need(has_name(base_) || mode_v == Value("builtin"), "此牌沒有可發動的文字效果");
    bool is_effect = (one_of(base_, {"C6", "C8"}) && category == "monster") || mode_v == Value("builtin");
    if (is_effect) speed = 4;
    const std::string printed_base = base_;
    if (mode_v == Value("builtin")) base_ = "builtin";
    need(category != "monster" || is_effect, "此戰靈沒有可主動發動的效果");
    validate_speed(i, speed, base_, "play", is_effect ? std::string("monster") : category);
    Value competing_definition;
    if (base_ == "CQ" && !stack.empty() && stack.back().get("base") == Value("CQ") && stack.back()["actor"] != Value(i) && i == turn)
        competing_definition = stack.back()["id"];
    if (base_ == "SA") need(i == turn, "鏡像祕術絕不可於對手回合發動");
    const Value& cd = card(uid_);
    if (category == "trap" || category == "counter")
        need(zone == BACK && cd.get("ready").truthy() && !cd.get("active").truthy(), "機關須已蓋滿一回合；已發動牌不能重複發動");
    else if (zone == BACK) need(!cd.get("active").truthy(), "已發動的留場牌不可重複發動");
    if (zone == HAND && !is_effect) need(p.z(BACK).size() < 5, "從手牌發動須一個後場空格");
    List lineage{Value(uid_)};
    for (const auto& x : cd.get_list("lineage")) add_lineage(lineage, x);
    Value costs = a.get("cost", List{});
    for (const auto& cost_uid : costs.list()) {
        if (cost_uid.is_str() && has_card(cost_uid.str())) {
            add_lineage(lineage, cost_uid);
            for (const auto& x : card(cost_uid.str()).get_list("lineage")) add_lineage(lineage, x);
        }
    }
    Value params = a;
    params.dict().pop("type");
    params.dict().pop("card");
    std::string mode = mode_v.is_none() ? std::string() : (mode_v.is_str() ? mode_v.str() : std::string("\x01"));
    Value target = a.get("target");
    std::vector<std::string> hand_others;
    for (const auto& u : p.z(HAND)) if (u != uid_) hand_others.push_back(u);
    if (one_of(base_, {"S2", "C2", "DJ"})) valid_list(costs, hand_others, 2, 2);
    if (one_of(base_, {"HA", "C5"}) || mode == "builtin") valid_list(costs, hand_others, 1, 1);
    int64_t hp_cost = (one_of(base_, {"H2", "S5", "SK"}) || (base_ == "CQ" && a.get("payment", "hand") == Value("hp"))) ? 2
                      : one_of(base_, {"S4", "C4", "DQ", "HK", "DK"}) ? 1 : 0;
    if (hp_cost) need(p.hp > hp_cost, "支付代價後須至少保留一點血量");
    if (one_of(base_, {"SQ", "CK"})) need(round > 0, "先攻首回合禁用此牌");
    if (one_of(base_, {"SQ", "CK"}))
        need(static_cast<int64_t>(p.z(HAND).size()) - (in(p.z(HAND), uid_) ? 1 : 0) + static_cast<int64_t>(own(enemy, HAND).size()) > 0, "雙方沒有可處理的手牌，不能空開");
    if (base_ == "CA")
        need(static_cast<int64_t>(p.z(HAND).size()) - (in(p.z(HAND), uid_) ? 1 : 0) < 3 && own(enemy, HAND).size() < 4, "須己手少於三且敵手少於四");
    if (base_ == "DA") {
        Value selected = a.get("materials", List{});
        std::vector<std::string> field = p.z(FRONT);
        field.insert(field.end(), p.z(BACK).begin(), p.z(BACK).end());
        valid_list(selected, field, 2, static_cast<int64_t>(field.size()));
        need(selected.len() % 2 == 0 && !in(selected.list(), Value(uid_)), "須選偶數張其他己方場上牌");
    }
    if (base_ == "SA") need(!p.mirror && !mirror_history(i).empty(), "鏡像無可複製卷軸（黑桃A不計）或本回合已成功");
    if (one_of(base_, {"SJ","CJ"})) {
        for(const auto& u:p.z(BACK))need(u==uid_||!source_live(u)||!one_of(base(u),{"SJ","CJ"})||card(u).get("activated_round")!=Value(round),"光封刷新至少須隔一回合");
        for(const auto& pending:stack)need(pending.get("actor")!=Value(i)||!one_of(pending.get("base", "").str(),{"SJ","CJ"})||pending.get("cancelled").truthy(),"不能同時發動兩張光封");
    }
    if (one_of(base_, {"H5", "D5"})) {
        need(vin(p.z(FRONT), target), "裝備須指定己方戰靈");
        Value m = a.get("mode", "spear");
        need(m == Value("spear") || m == Value("shield"), "裝備形式須為矛或盾");
    }
    if (base_ == "C5" || mode == "builtin") {
        if (mode == "builtin") {
            target = Value(uid_);
            params["target"] = uid_;
            need(loyal(uid_), "此戰靈無內建震盪");
        }
        need(!blocked(i) && !shielded(enemy), "目前有禁攻／黑J屏障，震盪不能空開");
        bool ok = vin(p.z(FRONT), target) && !own(enemy, FRONT).empty();
        if (ok) {
            int64_t best = 0;
            bool first = true;
            for (const auto& u : own(enemy, FRONT)) { int64_t v = attack(u); if (first || v > best) best = v; first = false; }
            ok = attack(target.str()) > best;
        }
        need(ok, "震盪須己方戰靈攻擊力高於敵全場，敵場不可空");
    }
    if (one_of(base_, {"S4", "C4"})) {
        need(vin(own(enemy, FRONT), target), "請選敵方戰靈");
        need(p.z(FRONT).size() < 3, "前場已滿");
        need(!loyal(target.str()), "敵黑桃合體戰靈具絕對忠誠");
        need(!locked(i,target.str()),"對方的域已生效，惑心九／十不能空開");
    }
    if (one_of(base_, {"S2", "C2", "H4", "D4"})) {
        auto [t, who, where] = lookup_target(i, a);
        need(where == "grave", "須指定輪迴");
        params["target"] = t.empty() ? Value() : Value(t);
        params["target_player"] = who;
        params["target_zone"] = where;
        target = params["target"];
        if (who == i && one_of(base_, {"H4", "D4"})) {
            bool any = false;
            for (const auto& u : p.z(GRAVE)) if (is_monster(u)) { any = true; break; }
            need(any, "己方輪迴沒有戰靈，不能空開");
        }
        if (who != i) need(!own(who, GRAVE).empty(), "對方輪迴為空，不能空開");
        if (!t.empty()) {
            bool ok = one_of(base_, {"H4", "D4"}) ? is_monster(t) : !one_of(cat(t), {"monster", "trap", "counter"});
            need(ok, "回收目標牌種不符");
        }
        if (base_ == "H4") need(p.z(FRONT).size() < 3, "前場已滿");
    }
    if (one_of(base_, {"S3", "C3"})) {
        if (mode == "split") {
            if (a.get("frame").truthy()) {
                const Value* f = frame(a["frame"]);
                need(f && (*f)["kind"] == Value("fusion"), "須指定合體召喚");
            } else {
                std::vector<std::string> fronts = own(0, FRONT);
                fronts.insert(fronts.end(), own(1, FRONT).begin(), own(1, FRONT).end());
                need(vin(fronts, target) && fusion_kind(target.str()), "須指定場上合體戰靈或經定義之九十");
            }
        } else {
            Value result = a.get("result");
            need(result.is_str() && one_of(result.str(), {"S9", "S10", "H9", "H10"}), "請選備用區合體目標");
            const std::string& res = result.str();
            Value selected = a.get("materials", List{});
            int64_t n = res.substr(1) == "9" ? 2 : 3;
            std::vector<std::string> pool = p.z(HAND);
            pool.insert(pool.end(), p.z(FRONT).begin(), p.z(FRONT).end());
            valid_list(selected, pool, n, n);
            bool any_front = false;
            for (const auto& u : selected.list()) if (vin(p.z(FRONT), u)) { any_front = true; break; }
            need(any_front, "至少一素材須在己方場上");
            bool fits = true;
            for (const auto& u : selected.list()) {
                const std::string& id = u.str();
                int r = rank(id);
                bool ranks_ok = n == 2 ? (r == 6 || r == 7 || r == 8) : (r >= 6 && r <= 9);
                if (!(is_monster(id) && prop(id).suit == res.substr(0, 1) && ranks_ok)) { fits = false; break; }
            }
            need(fits, "合體素材種族或點數不符");
            if (n != 2) {
                std::set<int> ranks;
                for (const auto& u : selected.list()) ranks.insert(rank(u.str()));
                need(ranks.size() == 3, "合體十素材點數須互不相同");
            }
            int64_t on_front = 0;
            for (const auto& u : selected.list()) if (vin(p.z(FRONT), u)) on_front++;
            need(static_cast<int64_t>(p.z(FRONT).size()) - on_front < 3, "前場已滿");
            params["result"] = res;
            if (res.size() >= 2 && res.substr(res.size() - 2) == "10") {
                Value arrival = a.get("arrival", "front");
                need(arrival == Value("front") || arrival == Value("back") || arrival == Value("hand"), "請選合體十出場效果");
            }
            if (round == 0) need(a.get("arrival") != Value("hand"), "先攻首回合不能令對手失去手牌");
        }
    }
    if (base_ == "D2") {
        if (mode == "ritual") {
            Value selected = a.get("materials", List{});
            valid_list(selected, p.z(FRONT), 3, 3);
            bool fits = true;
            for (const auto& u : selected.list()) {
                int r = rank(u.str());
                if (!(prop(u.str()).suit == "D" && r >= 6 && r <= 9)) { fits = false; break; }
            }
            need(fits, "儀式須三隻方塊六至九");
            bool has_d10 = false;
            for (const auto& u : p.z(RESERVE)) if (base(u) == "D10") { has_d10 = true; break; }
            need(has_d10, "備用區無方塊十");
        } else if (mode == "deck") {
            Value result = a.get("result");
            bool ok = result.is_str() && one_of(result.str(), {"D6", "D7", "D8"});
            if (ok) {
                bool found = false;
                for (const auto& u : p.z(DECK)) if (Value(base(u)) == result) { found = true; break; }
                ok = found && p.z(FRONT).size() < 3;
            }
            need(ok, "典籍無指定戰靈或格位不足");
        } else {
            Value selected = a.get("materials", List{});
            std::vector<std::string> pool;
            for (const auto& u : p.z(HAND)) if (is_monster(u) && prop(u).suit == "D") pool.push_back(u);
            valid_list(selected, pool, 1, 3 - static_cast<int64_t>(p.z(FRONT).size()));
        }
    }
    if (base_ == "C6") need(i != turn && zone == HAND, "偃息旗鼓須在敵回合自手牌捨棄");
    if (base_ == "C8") throw RuleError("天降奇兵於回合開始符合條件時自動提供選擇");
    if (base_ == "HJ") need(!stack.empty() && stack.back()["kind"] == Value("attack") && stack.back()["actor"] == Value(enemy), "聖光反噬僅限敵攻擊宣告");
    if (base_ == "DJ") {
        const Value* f = nullptr;
        if (a.get("event").truthy()) f = frame(a["event"]);
        else for (auto it = stack.rbegin(); it != stack.rend(); ++it)
            if ((*it)["kind"] == Value("added") && (*it)["actor"] == Value(enemy)) { f = &*it; break; }
        if (f) need((*f)["kind"] == Value("added") && (*f)["actor"] == Value(enemy), "須指定對手新入手事件");
        need(f != nullptr, "目前無敵方新加入手牌事件");
        params["event"] = (*f)["id"];
    }
    if (base_ == "DQ") {
        const Value* f = nullptr;
        for (auto it = stack.rbegin(); it != stack.rend(); ++it)
            if ((*it)["kind"] == Value("entered") && (*it)["actor"] == Value(enemy)) { f = &*it; break; }
        need(f && !p.z(FRONT).empty(), "須己有戰靈且敵方新戰靈登場");
        const List& fcards = (*f)["cards"].list();
        std::vector<std::string> eligible;
        for (const auto& u : fcards) if (vin(own(enemy, FRONT), u) && !loyal(u.str())) eligible.push_back(u.str());
        Value victim = a.get("new_monster");
        if (!victim.truthy()) {
            if (!eligible.empty()) victim = Value(eligible[0]);
            else { if (fcards.empty()) throw IndexError("list index out of range"); victim = fcards[0]; }
        }
        need(in(fcards, victim) && vin(own(enemy, FRONT), victim), "請選該次新登場的敵方怪獸");
        need(!loyal(victim.str()), "敵黑桃合體免疫棺");
        Value result = a.get("result");
        bool found = false;
        for (const auto& u : p.z(DECK)) { int r = rank(u); if (Value(base(u)) == result && (r == 9 || r == 10)) { found = true; break; } }
        need(found, "典籍無指定九十");
        Value sacrifice = a.get("sacrifice");
        if (sacrifice.truthy()) target = sacrifice;
        if (!target.truthy()) {
            if (probe_readonly) throw NeedsProbe();
            ask(i, "復棺：選擇一隻己方怪獸作祭品", options(p.z(FRONT)), 1, 1, Dict{{"kind", "coffin_sacrifice"}, {"action", a}});
            return;
        }
        need(vin(p.z(FRONT), target), "請選己方場上的一隻怪獸作祭品");
        params["target"] = target;
        params["event"] = (*f)["id"];
        params["enemy_card"] = victim;
    }
    if (one_of(base_, {"H2", "HK", "DK"})) {
        const Value* f = nullptr;
        if (!target.truthy()) {
            if (a.get("frame").truthy()) f = frame(a["frame"]);
            else if (!stack.empty()) f = &stack.back();
        }
        if (target.truthy()) params.dict().pop("frame");
        if(base_=="H2"&&one_of(mode,{"damage_draw","opening_draw"})) {
            need(i==turn&&stack.empty(),"須在己方回合結束前宣言下次起手抽牌無效");
            need(mode!="damage_draw"||players[enemy].damage>0,"對方目前沒有累傷補抽，不能空開");
            for(const auto& e:effects)need(e.get("kind")!=Value(mode+"_ban")||e.get("actor")!=Value(enemy),"已宣言禁止該次抽牌");
            params["target"]=Value();params["target_player"]=enemy;params["frame"]=Value();
        } else if (f) {
            need(!one_of((*f)["kind"].str(), {"end", "added", "defined_cleanup"}), "請指定可無效的效果；新入手事件請改指定原抽牌效果");
            if (base_ != "H2") {
                Value fb = f->get("base"), fc = f->get("category"), fs = f->get("speed");
                bool category_ok = fc.is_str() && one_of(fc.str(), {"spell", "upper", "special", "trap", "counter"});
                if (fs.is_none() && category_ok && fb != Value("H2")) throw TypeError("'<' not supported between NoneType and int");
                bool ok = fb != Value("H2") && category_ok && (fs.as_float() < 8 || fb == Value("HK") || fb == Value("DK"));
                need(ok, "封不能無效宣、特級瞬發或非卷軸機關");
            }
            params["frame"] = (*f)["id"];
        } else {
            need(target.is_str() && has_card(target.str()), "請選要事後無效的持續牌或合體戰靈");
            const std::string& t = target.str();
            if (base_ == "H2") {
                Where tw = locate(t);
                bool ok = tw.zone == FRONT || tw.zone == BACK;
                if (!ok) for (const auto& e : effects) if (e.get("source") == target) { ok = true; break; }
                need(ok, "請指定任一方場上牌或仍存在的效果來源");
            } else need(source_live(t) && base(t) != "H2", "封只能指定已發動且仍在場的卷軸／機關");
        }
    }
    if (base_ == "CQ") {
        if(a.get("suit").truthy())need(!named_nonmonster(a.get("name")),"卷軸與機關只能改屬性，不能改種族（花色）");
        auto [t, who, where] = lookup_target(i, a);
        need(!t.empty() || !own(who, zone_index(where)).empty(), "目標區域無牌");
        params["target"] = t.empty() ? Value() : Value(t);
        params["target_player"] = who;
        params["target_zone"] = where;
        target = params["target"];
        bool concealed = who != i && ((where == "hand" && !revealed) || where == "grave" || (where == "back" && !t.empty() && !card(t).get("active").truthy()));
        if (concealed || t.empty()) {
            Value suit = a.get("suit"), category_ = a.get("category");
            need(suit.truthy() != category_.truthy(), "定義每次只能選擇改變花色或屬性其中一項");
            need(!suit.truthy() || str_contains("SHCD", a["suit"]), "定義花色不合法");
            if (category_.truthy() && !category_.is_str()) throw TypeError("unhashable type");
            need(!category_.truthy() || valid_category(category_.str()), "定義屬性不合法");
            if (where == "back") {
                need(!a.get("suit").truthy(),"卷軸與機關只能改屬性，不能改種族（花色）");
                need(a.get("category") != Value("monster"), "敵場後場不可改為戰靈");
            }
        } else validate_definition(i, t, a);
        if (a.get("payment", "hand") == Value("hand"))
            params["protected"] = (who == i && where == "hand") ? (t.empty() ? Value() : Value(t)) : Value();
    }
    if (base_ == "HQ" && a.get("blast").truthy()) {
        need(p.hp > 1, "域炸後須保留一血");
        Value blast = a["blast"];
        Where bw = blast.is_str() ? locate(blast.str()) : Where{};
        need(bw.zone == FRONT || bw.zone == BACK, "域只能破壞場上牌");
        bool busy = false;
        for (const auto& f : stack) if (f.get("card") == blast) { busy = true; break; }
        need(!busy, "域炸不可指定正在發動的牌");
    }
    if (base_ == "HA" || base_ == "DA") {
        Value heal = a.get("heal", i);
        need(heal == Value(0) || heal == Value(1), "回血對象不合法");
    }
    if (validate_only) return;
    // engine.py describes the source at the start; nothing has changed the game before this point.
    Value declared_source = describe(card(uid_));
    bool ritual_block = base_ == "D2" && mode == "ritual" && !domains(i).empty();
    List material_origins;
    if (base_ == "DA")
        for (const auto& u : a["materials"].list()) {
            Where mw = locate(u.str());
            bool pub = mw.zone == FRONT || card(u.str()).get("active").truthy();
            material_origins.push_back(Dict{{"id", u}, {"owner", mw.owner}, {"zone", mw.zone < 0 ? Value() : Value(ZONE_NAMES[mw.zone])}, {"public", pub}});
        }
    if (!ritual_block) {
        if (hp_cost) pay_hp(i, hp_cost);
        if (!winner.is_none()) { move(uid_, owner_of(*this, uid_), GRAVE); return; }
        if (one_of(base_, {"S2", "C2", "DJ"})) discard_cost(i, costs, 2, uid_);
        if (one_of(base_, {"HA", "C5"}) || mode == "builtin") discard_cost(i, costs, 1, uid_);
        if (base_ == "CQ" && a.get("payment", "hand") == Value("hand")) {
            std::vector<std::string> hand = p.z(HAND);
            Value protected_ = params.get("protected");
            for (const auto& u : hand) {
                if (u != uid_ && Value(u) != protected_) {
                    add_lineage(lineage, Value(u));
                    for (const auto& x : card(u).get_list("lineage")) add_lineage(lineage, x);
                    move(u, i, GRAVE);
                }
            }
        }
        if (base_ == "DA") for (const auto& u : a["materials"].list()) destroy(u.str());
    }
    if (is_effect && mode == "builtin") {
    } else if (base_ == "C6") move(uid_, i, GRAVE);
    else if (one_of(base_, {"HQ", "SJ", "CJ", "H5", "D5"}) && category != "monster") {
        move(uid_, i, BACK);
        card(uid_)["active"] = false;
        card(uid_)["ready"] = true;
        if (base_ == "HQ") { card(uid_).dict().pop("negated"); card(uid_).dict().pop("suppress_exit"); }
    } else move(uid_, owner_of(*this, uid_), GRAVE);
    Value* f = push("play", i, speed, Dict{{"card", uid_}, {"base", printed_base}, {"category", category}, {"params", params},
                                           {"ritual_block", ritual_block}, {"public_source", declared_source}, {"material_origins", material_origins}});
    if (!f) return;
    (*f)["lineage"] = lineage;
    for (auto& pending : stack) {
        if (pending["kind"] == Value("end")) {
            pending["cancelled"] = true;
            say("結束回合宣告受到插入，結算後可重新決定是否結束回合");
        }
    }
    Value fid = (*f)["id"];
    List references = effect_references(*f, -1);
    std::vector<std::string> labels;
    for (const auto& r : references) labels.push_back(r["label"].str());
    say(p.name + " 發動 " + label(uid_) + (references.empty() ? std::string() : " → " + join(labels, "、")));
    std::string nat = natural(base_);
    if (category != "monster" && !one_of(nat, {"monster", "trap", "counter"}))
        history[i].push_back(Dict{{"base", base_}, {"success", false}, {"result", "pending"}, {"frame", fid}});
    if (one_of(base_, {"S4", "C4"}) || base_ == "HQ") draw_event(enemy, 2, "發動代價", Dict{{"cost_for", fid}});
    if (base_ == "DA" && a["materials"].len() >= 4)
        draw_event(enemy, static_cast<int64_t>(a["materials"].len() / 2), "獻祭代價", Dict{{"cost_for", fid}});
    if (base_ == "D2" && mode == "ritual" && !ritual_block) {
        List opts;
        for (int n = 0; n < 6; n++) opts.push_back(Dict{{"value", std::to_string(n)}, {"label", "抽 " + std::to_string(n) + " 張"}});
        ask(enemy, "儀式代價：自行選擇抽牌張數（0–5）", opts, 1, 1, Dict{{"kind", "ritual_draw"}, {"frame", fid}});
    }
    if (competing_definition.truthy()) {
        ask(i, "雙定義協定：是否同意對手先發動？（雙方已宣告，必須發動）",
            List{Dict{{"value", "agree"}, {"label", "同意：對手先定義，我方後定義"}}, Dict{{"value", "oppose"}, {"label", "反對：我方先告知目標，對手可更換目標"}}},
            1, 1, Dict{{"kind", "double_definition"}, {"first", competing_definition}, {"second", fid}});
    }
}

void Game::validate_definition(int i, const std::string& id, const Value& a) {
    const Value& c = card(id);
    Where w = locate(id);
    Props pr = prop(id);
    Value suit = a.get("suit"), category = a.get("category");
    Value ns = suit.truthy() ? suit : Value(pr.suit);
    Value nc = category.truthy() ? category : Value(pr.category);
    if (nc.is_list() || nc.is_dict()) throw TypeError("unhashable type");
    need(str_contains("SHCD", ns) && nc.is_str() && valid_category(nc.str()), "定義花色或屬性不合法");
    need((ns != Value(pr.suit)) != (nc != Value(pr.category)), "定義每次只能改變花色或屬性其中一項，且不可空開");
    need(!c.get("definition").truthy(), "定義效力未消失前不可再定義，己方與對方皆不可疊加");
    if (w.owner != i && w.zone == FRONT) need(nc == Value(pr.category), "敵場戰靈僅可改種族");
    if (w.owner != i && w.zone == FRONT) need(!loyal(id), "敵方黑桃合體／儀式黑桃能力免疫定義");
    if (w.owner != i && w.zone == BACK) need(nc != Value("monster"), "敵場後場不可改為戰靈");
    if (natural(c["base"].str()) != "monster") need(ns == Value(pr.suit), "卷軸與機關只能改屬性，不能改種族（花色）");
    if (w.zone == FRONT || w.zone == BACK) {
        int dest = nc == Value("monster") ? FRONT : BACK;
        if (dest != w.zone) need(own(w.owner, dest).size() < static_cast<size_t>(dest == FRONT ? 3 : 5), "定義轉區格位不足");
    }
    if (w.zone == FRONT || w.zone == BACK) {
        bool busy = false;
        for (const auto& f : stack) if (f.get("card") == Value(id)) { busy = true; break; }
        need(!busy, "不能以正在發動的牌為定義對象");
    }
}

Value* Game::frame(const Value& id) {
    for (auto& f : stack) if (f["id"] == id) return &f;
    return nullptr;
}
const Value* Game::frame(const Value& id) const {
    for (const auto& f : stack) if (f["id"] == id) return &f;
    return nullptr;
}

void Game::resolve(Value& f) {
    resolving_lineage = f.get("lineage", List{}).list();
    resolving_immediate = f.get("immediate").truthy();
    resolving_speed=f.get("speed",2).as_float();
    try { resolve_frame(f); } catch (...) { resolving_lineage.clear(); resolving_immediate = false; throw; }
    resolving_lineage.clear();
    resolving_immediate = false;
    resolving_speed=2;
}

void Game::resolve_frame(Value& f) {
    if (!winner.is_none()) return;
    int actor = static_cast<int>(f["actor"].as_int());
    if (action_notices[actor].truthy() && action_notices[actor]["id"] == f["id"]) action_notices[actor] = f;
    if (f.get("cancelled").truthy()) {
        spell_result(f, false);
        Value c = f.get("card");
        if (f["kind"] == Value("summon") && locate(c.str()).zone == STAGING) move(c.str(), owner_of(*this, c.str()), GRAVE);
        if (c.truthy() && locate(c.str()).zone == BACK && !card(c.str()).get("active").truthy()) destroy(c.str());
        Value protected_ = f.get("params", Dict{}).get("protected");
        if (protected_.truthy()) {
            if (locate(protected_.str()).zone == HAND) move(protected_.str(), owner_of(*this, protected_.str()), GRAVE);
        }
        say("效果已被無效");
        if (f["kind"] == Value("draw") && f.get("turn_opening").truthy() && winner.is_none()) announce_turn_start(actor, true);
        return;
    }
    const std::string kind = f["kind"].str();
    int i = actor;
    Player& p = players[i];
    Value uidv = f.get("card");
    if (kind == "draw") {
        auto got = raw_draw(i, f["count"].as_int());
        say(p.name + " " + f["reason"].str() + "：抽 " + std::to_string(got.size()) + " 張");
        if (f.get("turn_opening").truthy() && winner.is_none()) announce_turn_start(i);
        if (f.get("spell_frame").truthy()) spell_result(f, static_cast<int64_t>(got.size()) == f["count"].as_int());
        const std::string& reason = f["reason"].str();
        bool opening = f.get("turn_opening", false).truthy() || reason.rfind("回合開始", 0) == 0;
        added(i, got, Dict{{"cost_for", f.get("cost_for")}, {"spell_frame", f.get("spell_frame")}, {"turn_opening", opening}});
    } else if (kind == "batch_draw") {
        List events = raw_batch(f["counts"].list());
        if (f.get("spell_frame").truthy()) spell_result(f, winner.is_none() || winner == Value(i));
        for (const auto& event : events)
            added(static_cast<int>(event["actor"].as_int()), to_ids(event["cards"]), Dict{{"spell_frame", f.get("spell_frame")}});
    } else if (kind == "added") {
        if (f.get("turn_opening").truthy()) offer_emergency(i);
    } else if (kind == "summon") {
        const std::string uid_ = uidv.str();
        Where w = locate(uid_);
        if (w.zone != HAND && w.zone != STAGING) return;
        if (locked(i, uid_)) {
            if (f.get("paid").truthy()) {
                move(uid_, i, HAND);
                for (const auto& s : f["materials"].list())
                    if (locate(s.str()).zone == GRAVE && p.z(FRONT).size() < 3) move(s.str(), i, FRONT);
                p.normal = f["normal_before"].truthy();
            }
            say("禁錮之域使召喚無效，祭品與手牌保留");
            return;
        }
        if (p.z(FRONT).size() >= 3) { move(uid_, owner_of(*this, uid_), GRAVE); return; }
        move(uid_, i, FRONT);
        if (!f["special"].truthy()) p.normal = true;
        entered(i, {uid_});
    } else if (kind == "entered") {
        if (f.get("spell_frame").truthy() && !f.get("await_arrival").truthy()) {
            bool ok = false;
            for (const auto& u : f["cards"].list()) if (in(p.z(FRONT), u.str()) && !locked(i, u.str())) { ok = true; break; }
            spell_result(f, ok);
        }
    } else if (kind == "attack") resolve_attack(f);
    else if (kind == "end" || kind == "continue_end") close_turn();
    else if (kind == "defined_cleanup") {
        if (locate(uidv.str()).zone == HAND) move(uidv.str(), owner_of(*this, uidv.str()), GRAVE);
    } else if (kind == "discard_after_draw") {
        int64_t n = std::min<int64_t>(f["count"].as_int(), static_cast<int64_t>(p.z(HAND).size()));
        if (n) ask(i, "餽贈取捨：從目前手牌捨棄", options(p.z(HAND)), n, n, Dict{{"kind", "discard"}});
    } else if (kind == "release_domain") {
        const std::string u = uidv.str();
        bool voluntary = source_live(u) && !card(u).get("suppress_exit").truthy() && !card(u).get("negated").truthy();
        if (voluntary) {
            if (f.get("release_chosen").truthy() || p.hp <= 1) release_domain(i, u, f.get("blast"));
            else {
                List opts;
                for (const auto& o : field_options(i)) if (o["value"] != uidv) opts.push_back(o);
                ask(i, "域主動離場：選擇炸牌目標，或不炸直接離場", opts, 0, 1, Dict{{"kind", "domain_exit"}, {"source", uidv}, {"voluntary", true}});
            }
        }
    } else if (kind == "domain_entry") {
        const std::string u = uidv.str();
        if (source_live(u) && p.hp > 1) {
            Value target = f.get("suggested_blast");
            Where tw = target.is_str() && has_card(target.str()) ? locate(target.str()) : Where{};
            if (target.truthy() && (tw.zone == FRONT || tw.zone == BACK)) domain_blast(i, u, target.str());
            else ask(i, "域已成立：是否支付敵抽二、己棄一血出場炸牌？", field_options(i), 0, 1, Dict{{"kind", "domain_enter"}, {"source", uidv}});
        }
    } else if (kind == "fusion") resolve_fusion(f);
    else if (kind == "arrival") resolve_arrival(f);
    else if (kind == "domain_blast") {
        const std::string target = f["target"].str();
        Where w = locate(target);
        if (w.zone == FRONT || w.zone == BACK) {
            if (base(target) == "HQ") card(target)["suppress_exit"] = true;
            destroy(target);
        }
    } else if (kind == "play") {
        Value result = resolve_play(f);
        if (!result.is_none()) spell_result(f, result.truthy());
        Value a=f.get("params",Dict{});
        if(a.get("name").truthy()&&a.get("target").truthy()&&a.get("target_player")==Value(1-i)&&result!=Value(false)){
            effects.push_back(Dict{{"id",uid()},{"kind","grave_reveal"},{"actor",i},{"target_player",1-i},{"expires",reveal_time()+15},{"until",Value()}});say("盲指名命中，可查看對方輪迴十五秒");
        }
    }
    check_hp();
}

void Game::entered(int i, const std::vector<std::string>& uids, Value arrival, Value spell_frame) {
    std::vector<std::string> live;
    for (const auto& u : uids) if (in(own(i, FRONT), u)) live.push_back(u);
    if (arrival.truthy() && !live.empty())
        push("arrival", i, 4, Dict{{"card", live[0]}, {"params", arrival}, {"spell_frame", spell_frame}});
    if (!live.empty()) {
        Value* event = push("entered", i, 1, Dict{{"cards", to_list(live)}, {"spell_frame", spell_frame}, {"await_arrival", arrival.truthy()}});
        if (event) { (*event)["immediate"] = false; arm(); }
    } else if (spell_frame.truthy()) spell_result(spell_frame, false);
}

void Game::resolve_attack(Value& f) {
    int i = static_cast<int>(f["actor"].as_int());
    const std::string uid_ = f["card"].str();
    int enemy = 1 - i;
    if (!in(own(i, FRONT), uid_) || blocked(i) || shielded(enemy) || locked(i, uid_)) return;
    bool changed = attack(uid_) != f["power"].as_int();
    if (!changed) {
        for (const auto& item : f["target_power"].dict().items) {
            if (!in(own(enemy, FRONT), item.first) || attack(item.first) != item.second.as_int()) { changed = true; break; }
        }
    }
    // 2026-11-15 ruling: a declared direct attack is interrupted too when a monster appears on the enemy front.
    if (!changed && !f["targets"].truthy() && !own(enemy, FRONT).empty()) changed = true;
    if (changed) { say("戰鬥中止：場面或攻擊力變動，不消耗攻擊權，可重新選擇目標"); return; }
    Value& c = card(uid_);
    c["used"] = c["used"].as_int() + 1;
    for (const auto& eq : c["equip"].list()) card(eq.str())["attacked"] = true;
    if (f["targets"].truthy()) {
        for (const auto& t : f["targets"].list()) {
            if (attack(uid_) >= attack(t.str())) destroy(t.str(), false);
            if (attack(uid_) == f["target_power"][t.str()].as_int()) destroy(uid_, false);
        }
    } else if (own(enemy, FRONT).empty()) {
        players[enemy].hp -= 1;
        players[enemy].damage += 1;
        say(players[enemy].name + " 受到 1 點戰鬥傷害");
    }
}

Value Game::resolve_play(Value& f) {
    int i = static_cast<int>(f["actor"].as_int());
    int enemy = 1 - i;
    Player& p = players[i];
    const std::string uid_ = f["card"].str();
    std::string base_ = f["base"].str();
    Value a = f["params"];
    Value target = a.get("target");
    Value mode = a.get("mode", "");
    Value fid = f["id"];
    if (mode == Value("builtin")) base_ = "C5";
    if (base_ == "HA") {
        push("arrival", i, 4, Dict{{"params", Dict{{"heal_player", a.get("heal", i)}, {"heal", 1}}}, {"spell_frame", fid}});
        draw_event(enemy, 1, "大地回春代價");
        return Value();
    } else if (base_ == "CA") {
        List counts;
        for (const auto& q : players) counts.push_back(std::max<int64_t>(0, 4 - static_cast<int64_t>(q.z(HAND).size())));
        push("batch_draw", i, f["speed"].as_float(), Dict{{"counts", counts}, {"spell_frame", fid}});
        return Value();
    } else if (base_ == "DA") {
        players[a.get("heal", i).as_int()].hp += static_cast<int64_t>(a["materials"].len() / 2);
    } else if (base_ == "H3") {
        draw_event(i, 2, "慾望之泉", Dict{{"spell_frame", fid}});
        return Value();
    } else if (base_ == "D3") {
        push("discard_after_draw", i, 2.5, Dict{{"count", 2}});
        draw_event(i, 3, "餽贈取捨", Dict{{"spell_frame", fid}});
        return Value();
    } else if (one_of(base_, {"S2", "C2", "H4", "D4"})) {
        return resolve_recover(i, base_, a, fid);
    } else if (one_of(base_, {"H5", "D5"})) {
        if (vin(p.z(FRONT), target) && in(p.z(BACK), uid_)) {
            Value equipment_mode = a.get("mode", "spear");
            Value& c = card(uid_);
            c["active"] = true;
            c["mode"] = equipment_mode;
            c["attacked"] = false;
            c["expires"] = round + (equipment_mode == Value("shield") ? 1 : 0);
            card(target.str())["equip"].list().push_back(Value(uid_));
        } else return Value(false);
    } else if (one_of(base_, {"SJ", "CJ"})) {
        if (in(p.z(BACK), uid_)) {
            std::vector<std::string> previous;
            std::vector<std::string> backs = p.z(BACK);
            for (const auto& u : backs)
                if (u != uid_ && source_live(u) && one_of(base(u), {"SJ", "CJ"}) && cat(u) != "monster") previous.push_back(u);
            for (const auto& old : previous) destroy(old);
            card(uid_)["active"] = true;
            card(uid_)["enemy_turns"] = 2;
            card(uid_)["activated_round"] = round;
            if (!previous.empty()) say("光輝屏障刷新：舊屏障進輪迴，重新計算敵方專屬兩回合");
        } else return Value(false);
    } else if (base_ == "S5") {
        effects.push_back(Dict{{"id", uid()}, {"kind", "extra"}, {"actor", i}, {"source", uid_}, {"until", round}});
    } else if (base_ == "C5") {
        if (vin(p.z(FRONT), target)) effects.push_back(Dict{{"id", uid()}, {"kind", "sweep"}, {"target", target}, {"source", uid_}, {"until", round}});
        else return Value(false);
    } else if (base_ == "C6") {
        effects.push_back(Dict{{"id", uid()}, {"kind", "blocked"}, {"actor", enemy}, {"source", uid_}, {"until", round}});
    } else if (base_ == "HJ") {
        std::vector<std::string> fronts = own(enemy, FRONT);
        for (const auto& u : fronts) destroy(u);
        effects.push_back(Dict{{"id", uid()}, {"kind", "blocked"}, {"actor", enemy}, {"source", uid_}, {"until", round}});
    } else if (base_ == "DJ") {
        const Value* event = frame(a["event"]);
        if (event) {
            // set(...) in Python: iteration order is arbitrary there; card insertion order here.
            std::vector<std::string> lineage = to_ids((*event)["cards"]);
            for (const auto& record : audit) {
                bool hit = false;
                for (const auto& u : record.get_list("consumed")) if (u.is_str() && in(lineage, u.str())) { hit = true; break; }
                if (hit) for (const auto& u : record.get_list("produced")) if (!in(lineage, u.str())) lineage.push_back(u.str());
            }
            // lineage.update(<generator over self.cards>): CPython adds each yielded card before the generator tests the
            // next one, so a later card (creation order) whose lineage names a card added in this same pass is taken too
            // (2026-11-25, validation-0315: S4 recovered with new-card costs carried c98 whose lineage was ['c4']).
            for (const auto& entry : cards) {
                for (const auto& l : entry.second.get_list("lineage"))
                    if (l.is_str() && in(lineage, l.str())) { if (!in(lineage, entry.first)) lineage.push_back(entry.first); break; }
            }
            std::vector<std::string> ordered;
            for (const auto& entry : cards) if (in(lineage, entry.first)) ordered.push_back(entry.first);
            for (const auto& u : ordered) {
                Where w = locate(u);
                if (w.owner == enemy && w.zone == HAND) move(u, owner_of(*this, u), GRAVE);
            }
        }
    } else if (base_ == "SK") {
        spell_result(f, true);
        List opening_spell;for(const auto& h:history[i])if(h.get("frame")==f["id"])opening_spell.push_back(h);
        if (i != turn) {
            stack.clear();
            finish_turn(Value(i));
        } else finish_skipped_turn(i);
        for(const auto& h:history[i])opening_spell.push_back(h);history[i]=opening_spell;
        say("時女跳過對手回合，直接進入 " + p.name + " 的第 " + std::to_string(p.turns) + " 個專屬回合");
    } else if (base_ == "CK") {
        List counts;
        for (const auto& q : players) counts.push_back(static_cast<int64_t>(q.z(HAND).size()));
        for (int j = 0; j < 2; j++) {
            std::vector<std::string> hand = players[j].z(HAND);
            for (const auto& u : hand) move(u, owner_of(*this, u), GRAVE);
        }
        push("batch_draw", i, f["speed"].as_float(), Dict{{"counts", counts}, {"spell_frame", fid}});
        return Value();
    } else if (base_ == "SA") {
        if (p.mirror) {
            for (auto& h : history[i]) if (h["frame"] == fid) h["success"] = false;
            say("本回合鏡像已成功一次，後續鏡像不再生效");
            return Value(false);
        }
        if (mirror_history(i).empty()) { say("鏡像結算時已無成功卷軸可複製"); return Value(false); }
        p.mirror = true;
        std::vector<std::string> copies;
        for (const auto& h : mirror_history(i)) {
            std::string copy_uid = add_card(i, h["base"].str(), true, Dict{{"copy", true}, {"copy_until", round}, {"lineage", resolving_lineage}});
            p.z(HAND).push_back(copy_uid);
            copies.push_back(copy_uid);
        }
        std::vector<std::string> labels;
        for (const auto& u : copies) labels.push_back(label(u));
        say("鏡像已複製：" + join(labels, "、") + "；未使用者於回合末消失");
        added(i, copies);
    } else if (one_of(base_, {"H2", "HK", "DK"})) {
        Value action=a;action["_source"]=uid_;return resolve_negate(i, base_, action);
    } else if (one_of(base_, {"S4", "C4"})) {
        if (!vin(own(enemy, FRONT), target)) {
            std::vector<std::string> targets;
            for (const auto& u : own(enemy, FRONT)) if (!loyal(u)) targets.push_back(u);
            if (!targets.empty()) {
                ask(i, "惑心原目標失效，請重新指定", options(targets), 1, 1, Dict{{"kind", "steal"}, {"actor", i}, {"source", uid_}, {"spell_frame", fid}});
                return Value();
            }
            say("惑心結算失敗：原目標已離場，沒有可改指定的怪獸");
            return Value(false);
        } else if (!loyal(target.str())) return steal(i, target.str(), Value(uid_), fid);
        else { say("惑心結算失敗：目標具有忠誠免疫"); return Value(false); }
    } else if (one_of(base_, {"S3", "C3"})) {
        if (mode == Value("split")) {
            if (a.get("frame").truthy()) {
                Value* pending = frame(a["frame"]);
                if (pending && !pending->get("cancelled").truthy()) {
                    (*pending)["cancelled"] = true;
                    spell_result(*pending, false);
                    say("黑三無效待結算合體：召喚尚未成立，素材留在原處");
                    return Value(true);
                }
                say("解合體未成立：指定的待結算合體已消失或被無效");
                return Value(false);
            } else if (target.truthy() && locate(target.str()).zone == FRONT && fusion_kind(target.str())) return split(target.str());
            else { say("解合體未成立：目標已離場或目前不是合體戰靈"); return Value(false); }
        } else {
            push("fusion", i, 1, Dict{{"card", uid_}, {"params", a}, {"spell_frame", fid}});
            return Value();
        }
    } else if (base_ == "D2") {
        return resolve_ritual(i, f);
    } else if (base_ == "DQ") {
        Value victim = a["enemy_card"];
        std::string result;
        for (const auto& u : p.z(DECK)) if (Value(base(u)) == a["result"]) { result = u; break; }
        if (!domains(i).empty() && !result.empty() && rank(result) >= 9) return Value(false);
        if (vin(p.z(FRONT), target) && vin(own(enemy, FRONT), victim) && !result.empty()) {
            move(victim.str(), owner_of(*this, victim.str()), GRAVE);
            move(target.str(), owner_of(*this, target.str()), GRAVE);
            for (auto& pending : stack)
                if (pending.get("kind") == Value("arrival") && pending.get("card") == victim) pending["cancelled"] = true;
            move(result, i, FRONT);
            entered(i, {result});
        }
    } else if (base_ == "HQ") {
        if (!in(p.z(BACK), uid_)) return Value(false);
        card(uid_)["active"] = true;
        Value* entry = push("domain_entry", i, 2.5, Dict{{"card", uid_}, {"base", "HQ"}, {"category", "trap"}, {"suggested_blast", a.get("blast")}});
        if (entry) {
            (*entry)["response_actor"] = enemy;
            (*entry)["immediate"] = !can_respond(enemy);
        }
        arm();
    } else if (base_ == "CQ") {
        return resolve_definition(i, uid_, a);
    } else if (base_ == "SQ") {
        revealed = true;
        if (!own(enemy, HAND).empty())
            ask(i, "巧取豪奪：先取對手一張手牌", options(own(enemy, HAND)), 1, 1, Dict{{"kind", "exchange_first"}, {"actor", i}});
        else if (!p.z(HAND).empty())
            ask(enemy, "巧取豪奪：選取對手一張手牌", options(p.z(HAND)), 1, 1, Dict{{"kind", "exchange_second"}, {"actor", i}});
        else revealed = false;
    }
    return Value(true);
}

Value Game::resolve_recover(int i, const std::string& base_, const Value& a, Value spell_frame) {
    Value target = a.get("target");
    int who = static_cast<int>(a.get("target_player", i).as_int());
    if (!target.truthy()) {
        Value name = a.get("name");
        Value spec = (name.truthy() && !a.get("blind").truthy()) ? parse_spec(name) : Value();
        if ((name.truthy() && !spec.truthy()) || a.get("blind").truthy()) { say("盲指名未命中，效果無效"); return Value(false); }
        bool monster = one_of(base_, {"H4", "D4"});
        std::vector<std::string> candidates;
        for (const auto& u : own(who, GRAVE))
            if (is_monster(u) == monster && (monster || !one_of(cat(u), {"trap", "counter"}))) candidates.push_back(u);
        std::string shown = name.is_str() ? name.str() : name.repr();
        if (spec.truthy()) {
            // 2026-11-15 ruling: a generic request (「八」「黑桃」「攻擊力最高」…) is answered by the holder from the matching cards.
            candidates = matching(candidates, spec);
            if (candidates.empty()) { say("籠統指定「" + shown + "」：該輪迴沒有符合的牌，效果無效"); return Value(false); }
        }
        if (!candidates.empty()) {
            ask(who, "籠統喚回：輪迴持有者選一張" + (spec.truthy() ? "符合「" + shown + "」的牌" : std::string()), options(candidates), 1, 1,
                Dict{{"kind", "recover"}, {"actor", i}, {"base", base_}, {"spell_frame", spell_frame}});
            return Value();
        }
        return Value(false);
    }
    return recover(i, base_, target.str(), spell_frame);
}

std::vector<std::string> Game::matching(const std::vector<std::string>& candidates, const Value& spec) const {
    std::vector<std::string> out;
    for (const auto& u : candidates) {
        Props pr = prop(u);
        if (spec.get("rank").truthy() && pr.rank != spec["rank"].as_int()) continue;
        if (spec.get("suit").truthy() && pr.suit != spec["suit"].str()) continue;
        if (spec.get("category").truthy() && !in(spec["category"].list(), Value(pr.category))) continue;
        out.push_back(u);
    }
    if (spec.get("highest").truthy() && !out.empty()) {
        int64_t top = attack(out[0]);
        for (const auto& u : out) top = std::max(top, attack(u));
        std::vector<std::string> best;
        for (const auto& u : out) if (attack(u) == top) best.push_back(u);
        out = best;
    }
    return out;
}

Value Game::recover(int i, const std::string& base_, const std::string& id, Value spell_frame) {
    if (locate(id).zone != GRAVE) return Value(false);
    if (base_ == "H4") {
        if (locked(i, id)) { say("禁錮之域使靈魂喚醒九／十無效，目標留在輪迴"); return Value(false); }
        if (own(i, FRONT).size() >= 3) return Value(false);
        move(id, i, FRONT);
        entered(i, {id}, Value(), spell_frame);
        return spell_frame.truthy() ? Value() : Value(true);
    }
    move(id, i, HAND);
    Value& c = card(id);
    List merged = c.get("lineage", List{}).list();
    for (const auto& x : resolving_lineage) if (!in(merged, x)) merged.push_back(x);
    c["lineage"] = merged;
    added(i, {id});
    return Value(true);
}

Value Game::resolve_negate(int i, const std::string& base_, const Value& a) {
    if(base_=="H2"&&(a.get("mode")==Value("damage_draw")||a.get("mode")==Value("opening_draw"))){
        effects.push_back(Dict{{"id",uid()},{"kind",a["mode"].str()+"_ban"},{"actor",1-i},{"source",a.get("_source")},{"until",Value()}});
        say(std::string("已宣言：對方下次回合起手的")+(a["mode"]==Value("damage_draw")?"累傷補抽":"一般抽牌")+"無效");return Value(true);
    }
    Value target = a.get("target");
    Value* f = target.truthy() ? nullptr : frame(a.get("frame"));
    if (f) {
        if (f->get("cancelled").truthy()) return Value(false);
        if (base_ == "H2" && (*f)["kind"] == Value("entered")) {
            List fcards = (*f)["cards"].list();
            for (const auto& uv : fcards) {
                const std::string& u = uv.str();
                if (locate(u).zone == FRONT) {
                    if (fusion_kind(u) || ritual_kind(u)) split(u);
                    else move(u, owner_of(*this, u), GRAVE);
                }
                for (auto& pending : stack)
                    if (pending["kind"] == Value("arrival") && pending.get("card") == uv) pending["cancelled"] = true;
            }
        }
        (*f)["cancelled"] = true;
        spell_result(*f, false);
        if (f->get("base") == Value("CQ")) {
            Value protected_ = f->get("params", Dict{}).get("protected");
            if (protected_.truthy() && locate(protected_.str()).zone == HAND) move(protected_.str(), owner_of(*this, protected_.str()), GRAVE);
        }
        if (f->get("kind") == Value("domain_blast")) {
            Value source = f->get("card");
            if (source.is_str() && source_live(source.str())) {
                ask(i, "已無效出場炸牌：請選擇域本身的結果",
                    List{Dict{{"value", "blast_only"}, {"label", "只無效這次炸牌，域繼續有效"}},
                         Dict{{"value", "whole_domain"}, {"label", "連域整張無效並入輪迴（不觸發離場炸牌）"}}},
                    1, 1, Dict{{"kind", "domain_negate_all"}, {"source", source}});
            }
        } else if (f->get("kind") == Value("domain_entry")) {
            Value source = f->get("card");
            if (source.is_str() && source_live(source.str())) negate_domain(source.str());
        }
        return Value(true);
    } else if (target.truthy()) {
        const std::string t = target.str();
        if (base_ == "H2" && locate(t).zone == FRONT && (fusion_kind(t) || ritual_kind(t))) return split(t);
        bool changed = false;
        for (const auto& effect : effects) if (effect.get("source") == target) { changed = true; break; }
        List snapshot_effects = effects;
        for (const auto& effect : snapshot_effects) {
            if (effect.get("source") == target && effect["kind"] == Value("borrow")) {
                const std::string u = effect["target"].str();
                Value& c = card(u);
                int home = static_cast<int>(effect["home"].as_int());
                if (locate(u).zone == FRONT && c.get("borrowed").truthy()) {
                    c.dict().pop("borrowed");
                    if (own(home, FRONT).size() < 3 && !locked(home, u)) move(u, home, FRONT);
                    else destroy(u);
                }
            }
        }
        List kept;
        for (auto& e : effects) if (e.get("source") != target) kept.push_back(e);
        effects = std::move(kept);
        Where tw = locate(t);
        if (source_live(t) || (base_ == "H2" && (tw.zone == FRONT || tw.zone == BACK))) {
            changed = true;
            if (base(t) == "HQ") negate_domain(t);
            else destroy(t);
        }
        if (base_ == "H2") {
            for (auto& pending : stack) {
                if (pending.get("card") == target) {
                    pending["cancelled"] = true;
                    spell_result(pending, false);
                }
            }
        }
        return Value(changed);
    }
    return Value(false);
}

void Game::negate_domain(const std::string& source) {
    card(source)["negated"] = true;
    card(source)["suppress_exit"] = true;
    for (auto& pending : stack)
        if (pending["kind"] == Value("domain_blast") && pending.get("card") == Value(source)) pending["cancelled"] = true;
    destroy(source);
}

void Game::resolve_fusion(Value& f) {
    int i = static_cast<int>(f["actor"].as_int());
    Value a = f["params"];
    List selected = a["materials"].list();
    std::string result = a["result"].str();
    if (!domains(i).empty()) { say("域使合體無效，素材保留"); spell_result(f, false); return; }
    for (const auto& u : selected) {
        Where w = locate(u.str());
        if (w.owner != i || (w.zone != HAND && w.zone != FRONT)) {
            say("合體失敗：原素材已移動，不能完成召喚");
            spell_result(f, false);
            return;
        }
    }
    ensure_fusion_catalog();
    for (const auto& u : selected) move(u.str(), owner_of(*this, u.str()), GRAVE);
    std::string id = add_card(i, result, true, Dict{{"fusion", true}, {"materials", selected}});
    own(i, FRONT).push_back(id);
    entered(i, {id}, Dict{{"fusion", true}, {"arrival", a.get("arrival", "front")}, {"targets", a.get("targets", List{})}}, f.get("spell_frame"));
}

void Game::resolve_arrival(Value& f) {
    int i = static_cast<int>(f["actor"].as_int());
    Value a = f.get("params", Dict{});
    Value uidv = f.get("card");
    int enemy = 1 - i;
    if (a.get("heal").truthy()) {
        players[a["heal_player"].as_int()].hp += a["heal"].as_int();
        spell_result(f, true);
        return;
    }
    if (!vin(own(i, FRONT), uidv) || locked(i, uidv.str())) { spell_result(f, false); return; }
    const std::string uid_ = uidv.str();
    spell_result(f, true);
    players[i].hp += 1;
    if (a.get("ritual").truthy()) {
        std::vector<std::string> field = own(enemy, FRONT);
        field.insert(field.end(), own(enemy, BACK).begin(), own(enemy, BACK).end());
        for (const auto& u : field) destroy(u);
    } else if (a.get("fusion").truthy() && rank(uid_) == 10) {
        Value choice = a["arrival"];
        if (choice == Value("front")) {
            std::vector<std::string> fronts = own(enemy, FRONT);
            for (const auto& u : fronts) destroy(u);
        } else if (choice == Value("hand")) {
            std::vector<std::string> hand = own(enemy, HAND);
            for (const auto& u : hand) move(u, owner_of(*this, u), GRAVE);
        } else if (choice == Value("back")) {
            std::vector<std::string> targets;
            for (const auto& u : a.get_list("targets"))
                if (vin(own(enemy, BACK), u) && targets.size() < 2) targets.push_back(u.str());
            if (!targets.empty()) for (const auto& u : targets) destroy(u);
            else if (!own(enemy, BACK).empty()) {
                List opts;
                for (const auto& o : field_options()) if (vin(own(enemy, BACK), o["value"])) opts.push_back(o);
                ask(i, "合體十：選擇破壞敵後場至多兩張", opts, 0, std::min<int64_t>(2, static_cast<int64_t>(own(enemy, BACK).size())), Dict{{"kind", "kill"}});
            }
        }
    }
}

Value Game::resolve_ritual(int i, Value& f) {
    Player& p = players[i];
    Value a = f["params"];
    Value mode = a.get("mode");
    if (f.get("ritual_block").truthy()) return Value(false);
    if (mode == Value("ritual")) {
        List selected = a["materials"].list();
        if (!domains(i).empty()) return Value(false);
        for (const auto& u : selected) if (!in(p.z(FRONT), u.str())) return Value(false);
        std::string id;
        for (const auto& u : p.z(RESERVE)) if (base(u) == "D10") { id = u; break; }
        if (id.empty()) return Value(false);
        for (const auto& u : selected) move(u.str(), owner_of(*this, u.str()), GRAVE);
        move(id, i, FRONT);
        Value& c = card(id);
        c["ritual"] = true;
        c["materials"] = selected;
        c["abilities"] = List{Value("S"), Value("H")};
        c["saved"] = false;
        entered(i, {id}, Dict{{"ritual", true}}, f["id"]);
        return Value();
    }
    std::vector<std::string> selected;
    if (mode == Value("deck")) {
        std::string found;
        for (const auto& u : p.z(DECK)) if (Value(base(u)) == a["result"]) { found = u; break; }
        selected.push_back(found);  // "" == None
    } else selected = to_ids(a["materials"]);
    std::vector<std::string> actual;
    for (const auto& u : selected) {
        if (u.empty()) continue;
        Where w = locate(u);
        if (p.z(FRONT).size() < 3 && !locked(i, u) && (w.zone == DECK || w.zone == HAND)) {
            move(u, i, FRONT);
            card(u)["no_attack"] = round;
            actual.push_back(u);
        }
    }
    entered(i, actual, Value(), f["id"]);
    return actual.empty() ? Value(false) : Value();
}

Value Game::split(const std::string& id) {
    Where w = locate(id);
    if (w.zone != FRONT || !(fusion_kind(id) || ritual_kind(id))) return Value(false);
    int i = w.owner;
    Value& c = card(id);
    Props pr = prop(id);
    bool defined = c.get("definition").truthy();
    const std::string& cb = c["base"].str();
    std::string material_suit = defined ? pr.suit : (one_of(cb, {"S9", "S10", "H9", "H10", "D10"}) ? cb.substr(0, 1) : pr.suit);
    std::vector<int> ranks = pr.rank == 9 ? std::vector<int>{6, 6} : std::vector<int>{6, 7, 8};
    std::vector<std::string> codes;
    if (!defined) for (const auto& u : c.get_list("materials")) if (u.is_str() && has_card(u.str())) codes.push_back(base(u.str()));
    if (codes.size() != ranks.size()) { codes.clear(); for (int n : ranks) codes.push_back(material_suit + std::to_string(n)); }
    std::vector<std::string> mats;
    for (const auto& code : codes) mats.push_back(add_card(i, code, true, Dict{{"split_from", id}}));
    for (const auto& m : mats) own(i, GRAVE).push_back(m);
    card(id).dict().pop("definition");
    move(id, owner_of(*this, id), GRAVE);
    std::vector<std::string> candidates;
    for (const auto& u : mats) if (locate(u).zone == GRAVE && !locked(i, u)) candidates.push_back(u);
    int64_t space = 3 - static_cast<int64_t>(own(i, FRONT).size());
    say("解除合體：本體離場，產生 " + std::to_string(candidates.size()) + " 張全新虛擬素材，場上有 " + std::to_string(space) + " 格；原投入素材保留原處");
    if (static_cast<int64_t>(candidates.size()) > space)
        ask(i, "解除合體：選擇保留於場上的素材，其餘留輪迴", options(candidates), space, space, Dict{{"kind", "restore"}, {"actor", i}});
    else restore(i, candidates);
    return Value(true);
}

void Game::restore(int i, const std::vector<std::string>& uids) {
    std::vector<std::string> live;
    for (const auto& u : uids)
        if (locate(u).zone == GRAVE && own(i, FRONT).size() < 3 && !locked(i, u)) { move(u, i, FRONT); live.push_back(u); }
    entered(i, live);
}

Value Game::steal(int i, const std::string& id, Value source, Value spell_frame) {
    Where w = locate(id);
    if (w.zone != FRONT || w.owner == i || own(i, FRONT).size() >= 3) return Value(false);
    if (!domains(i).empty() && rank(id) >= 9) {
        ask(w.owner, "域對惑心：選擇阻止移轉或移轉後被動",
            List{Dict{{"value", "block"}, {"label", "阻止移轉"}}, Dict{{"value", "allow"}, {"label", "移轉後被動"}}}, 1, 1,
            Dict{{"kind", "domain_steal"}, {"actor", i}, {"target", id}, {"source", source}, {"spell_frame", spell_frame}});
        return Value();
    }
    return complete_steal(i, id, source);
}

Value Game::complete_steal(int i, const std::string& id, Value source) {
    Where w = locate(id);
    if (w.zone != FRONT || w.owner == i || own(i, FRONT).size() >= 3) return Value(false);
    move(id, i, FRONT);
    card(id)["borrowed"] = Dict{{"until", round}, {"from", w.owner}};
    effects.push_back(Dict{{"id", uid()}, {"kind", "borrow"}, {"source", source}, {"target", id}, {"home", w.owner}, {"until", round}});
    return Value(true);
}

Value Game::resolve_definition(int i, const std::string& source, const Value& a) {
    Value target = a.get("target");
    if (!target.truthy()) { say("定義盲指名未命中"); return Value(false); }
    const std::string id = target.str();
    try { validate_definition(i, id, a); } catch (const RuleError&) { say("定義目標已不合法，效果無效"); return Value(false); }
    Value& c = card(id);
    Where w = locate(id);
    Props pr = prop(id);
    if (w.zone == BACK && c.get("active").truthy() && (one_of(base(id), {"SJ", "CJ"}) || c.get("mode") == Value("shield"))) c["expires"] = round;
    Value suit = a.get("suit"), category = a.get("category");
    c["definition"] = Dict{{"suit", suit.truthy() ? suit : Value(pr.suit)}, {"category", category.truthy() ? category : Value(pr.category)},
                           {"by", i}, {"until", round}, {"portable", w.zone == GRAVE}, {"hand_origin", w.zone == HAND}};
    say("定義結果：" + label(id) + (blank_ten(c) ? "（白板十：無任何種族能力，定義有效時不可攻擊）" : ""));
    if (w.zone == FRONT || w.zone == BACK) {
        int dest = is_monster(id) ? FRONT : BACK;
        if (dest != w.zone) {
            if (dest == FRONT && locked(w.owner, id)) { c.dict().pop("definition"); return Value(false); }
            if (w.zone == BACK && c.get("active").truthy()) c["suspended_active"] = true;
            move(id, w.owner, dest);
            if (dest == FRONT) card(id)["no_attack"] = round;
        }
    }
    if (a.get("protected").truthy() && locate(id).zone == HAND) {
        card(id)["restricted"] = true;
        push("defined_cleanup", i, 2, Dict{{"card", id}});
    }
    return Value(true);
}

void Game::domain_blast(int i, const std::string& source, const std::string& target) {
    need(players[i].hp > 1, "域炸後須保留一血");
    Where w = locate(target);
    if (w.zone != FRONT && w.zone != BACK) return;
    pay_hp(i, 1);
    Value* f = push("domain_blast", i, 6, Dict{{"card", source}, {"base", "HQ"}, {"category", "trap"}, {"target", target}});
    if (f) {
        std::vector<std::string> labels;
        for (const auto& r : effect_references(*f, -1)) labels.push_back(r["label"].str());
        say("域炸牌指定 → " + join(labels, "、"));
    }
    if (f) { (*f)["immediate"] = false; arm(); }
    draw_event(1 - i, 2, "域炸代價", Dict{{"cost_for", f ? (*f)["id"] : Value()}});
}

void Game::release_domain(int i, const std::string& source, const Value& target) {
    if (!source_live(source)) return;
    kill_now(source);
    if (target.is_str() && has_card(target.str()) && players[i].hp > 1) {
        Where w = locate(target.str());
        if (w.zone == FRONT || w.zone == BACK) domain_blast(i, source, target.str());
    }
}

}  // namespace xz
