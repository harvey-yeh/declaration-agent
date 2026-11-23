// card_controls.py port: every candidate is validated by the engine itself (prepare_play(validate_only)
// on one shared probe copy, other kinds by submit on a fresh copy); only accepted ones are offered.
#include "controls.hpp"
#include "profile.hpp"
#include <algorithm>
#include <functional>
#include <memory>
#include <set>

namespace xz {

namespace {
bool one_of(const std::string& s, std::initializer_list<const char*> options) {
    for (auto* o : options) if (s == o) return true;
    return false;
}

// itertools.combinations(pool, n) in lexicographic index order.
void combinations(const std::vector<std::string>& pool, size_t n, const std::function<void(const std::vector<std::string>&)>& visit) {
    if (n > pool.size()) return;
    std::vector<size_t> idx(n);
    for (size_t k = 0; k < n; k++) idx[k] = k;
    while (true) {
        std::vector<std::string> pick;
        for (size_t k : idx) pick.push_back(pool[k]);
        visit(pick);
        if (n == 0) return;
        size_t k = n;
        while (k > 0 && idx[k - 1] == k - 1 + pool.size() - n) k--;
        if (k == 0) return;
        idx[k - 1]++;
        for (size_t j = k; j < n; j++) idx[j] = idx[j - 1] + 1;
    }
}
}  // namespace

Value controls(const Game& g, int i, const std::string& uid, bool play_only, bool with_labels) {
    ScopeTimer timer_(P_CONTROLS);
    Dict result{{"card", uid}, {"version", g.version}, {"actions", Dict{}}, {"labels", Dict{}}, {"cost_cards", List{}}, {"cost_count", 0}};
    Where w = g.locate(uid);
    if (w.owner != i || !(w.zone == HAND || w.zone == FRONT || w.zone == BACK)) return Value(std::move(result));
    const int zone = w.zone;
    const Player& p = g.players[i];
    const Player& q = g.players[1 - i];
    const std::string base = g.base(uid);
    if (!g.started || !g.winner.is_none() || g.prompt.truthy() || (g.operation.truthy() && g.operation["actor"] != Value(i)))
        return Value(std::move(result));
    // card_controls.py validates plays on one shared probe copy. The validation only changes that copy for a blind
    // draw or a coffin prompt, so it runs on the live game until such a step (NeedsProbe), then on a private copy.
    std::unique_ptr<Game> probe;
    Game& live = const_cast<Game&>(g);
    std::set<std::string> visible;
    for (auto* z : {&p.z(HAND), &p.z(FRONT), &p.z(BACK), &p.z(GRAVE)}) visible.insert(z->begin(), z->end());
    visible.insert(q.z(FRONT).begin(), q.z(FRONT).end());
    for (const auto& u : q.z(BACK)) if (g.card(u).get("active").truthy()) visible.insert(u);
    if (g.revealed) visible.insert(q.z(HAND).begin(), q.z(HAND).end());
    Dict& labels = result["labels"].is_dict() ? result.at("labels").dict() : result.at("labels").dict();
    if (with_labels) for (const auto& u : visible) labels.set(u, g.choice_label(u, i));
    if (with_labels) {
        for (size_t n = 0; n < q.z(BACK).size(); n++) {
            const std::string& u = q.z(BACK)[n];
            if (!visible.count(u)) labels.set(u, g.choice_label(u, i, false));
        }
        for (const auto& e : g.effects) {
            Value source = e.get("source");
            if (source.truthy() && !labels.contains(source.str())) labels.set(source.str(), g.choice_label(source.str(), i));
        }
        for (const auto& f : g.stack) {
            Value c = f.get("card");
            Value reason = f.get("reason", f["kind"]);
            std::string side = f["actor"] == Value(i) ? "我方 " : "敵方 ";
            labels.set(f["id"].str(), side + (c.truthy() ? g.label(c.str()) : (reason.is_str() ? reason.str() : reason.repr())));
        }
    }
    std::vector<std::string> costs;
    for (const auto& u : p.z(HAND)) if (u != uid) costs.push_back(u);
    const bool builtin = zone == FRONT && g.is_monster(uid) && g.loyal(uid);
    const int64_t count = builtin ? 1 : one_of(base, {"S2", "C2", "DJ"}) ? 2 : one_of(base, {"HA", "C5"}) ? 1 : 0;
    result.set("cost_count", count);
    if (count) result.set("cost_cards", to_list(costs));
    Dict& actions = result.at("actions").dict();

    auto add = [&](const std::string& kind, Dict params = {}, bool blind = false) {
        Dict a{{"type", kind}, {"card", uid}};
        for (auto& item : params.items) a.set(item.first, item.second);
        if (kind == "play" && count) {
            List pay;
            for (int64_t k = 0; k < count && k < static_cast<int64_t>(costs.size()); k++) pay.push_back(costs[k]);
            a.set("cost", pay);
        }
        Value action(a);
        try {
            if (kind == "play") {
                if (probe) probe->prepare_play(i, action, true);
                else {
                    live.probe_readonly = true;
                    try {
                        live.prepare_play(i, action, true);
                        live.probe_readonly = false;
                    } catch (const NeedsProbe&) {
                        live.probe_readonly = false;
                        probe.reset(new Game([&] { ScopeTimer copy_(P_GAME_COPY); return Game(g); }()));
                        probe->prepare_play(i, action, true);
                    } catch (...) {
                        live.probe_readonly = false;
                        throw;
                    }
                }
            } else {
                // Validation never changes the game and nothing after it can fail: a dry submit decides legality.
                live.submit(i, action, true);
            }
        } catch (const std::exception&) {
            return;
        }
        a.pop("type");
        a.pop("card");
        a.pop("cost");
        if (blind) a.set("_blind", true);
        Value& bucket = actions[kind];
        if (bucket.is_none()) bucket = List{};
        Value plan(a);
        if (!in(bucket.list(), plan)) bucket.list().push_back(plan);
    };

    if (!play_only) {
        add("set"); add("release_domain", Dict{{"blast", Value()}}); add("discard_equip"); add("revert");
        if (base == "HQ")
            for (auto* z : {&p.z(FRONT), &p.z(BACK), &q.z(FRONT), &q.z(BACK)})
                for (const auto& u : *z) if (u != uid) add("release_domain", Dict{{"blast", u}});
        if(g.card(uid).get("copy").truthy())add("discard_equip",Dict{{"mode","copy"}});
    }
    if (!play_only && zone == HAND && g.is_monster(uid)) {
        int r = g.rank(uid);
        size_t n = r <= 8 ? 0 : static_cast<size_t>(r - 8);
        combinations(p.z(FRONT), n, [&](const std::vector<std::string>& mats) {
            if (!g.locked(i, uid)) add("summon", Dict{{"mode","normal"},{"materials", to_list(mats)}});
        });
        if(p.z(HAND).size()==1&&r>=9&&!g.locked(i,uid))add("summon",Dict{{"mode","special"},{"materials",List{}}});
    }
    if (!play_only && zone == FRONT) {
        std::vector<std::string> targets = q.z(FRONT);
        std::stable_sort(targets.begin(), targets.end(), [&](const std::string& x, const std::string& y) { return g.attack(x) > g.attack(y); });
        if (targets.empty()) add("attack");
        else for (const auto& t : targets) add("attack", Dict{{"target", t}});
    }
    if (builtin) {
        add("play", Dict{{"target", uid}, {"mode", "builtin"}});
    } else if (one_of(base, {"S3", "C3"})) {
        for (auto* z : {&p.z(FRONT), &q.z(FRONT)})
            for (const auto& u : *z) if (g.fusion_kind(u)) add("play", Dict{{"mode", "split"}, {"target", u}});
        for (const auto& f : g.stack) if (f["kind"] == Value("fusion")) add("play", Dict{{"mode", "split"}, {"frame", f["id"]}});
        if (g.domains(i).empty()) {
            for (const char* code_c : {"S9", "H9", "S10", "H10"}) {
                std::string code = code_c;
                size_t n = code.substr(code.size() - 1) == "9" ? 2 : 3;
                std::vector<std::string> pool;
                std::vector<std::string> source = p.z(HAND);
                source.insert(source.end(), p.z(FRONT).begin(), p.z(FRONT).end());
                for (const auto& u : source) {
                    if (u == uid || !g.is_monster(u) || g.prop(u).suit != code.substr(0, 1)) continue;
                    int r = g.rank(u);
                    if (n == 2 ? (r == 6 || r == 7 || r == 8) : (r >= 6 && r <= 9)) pool.push_back(u);
                }
                std::vector<std::string> arrivals;
                if (n == 2) arrivals = {"front"};
                else {
                    for (const char* k : {"front", "back", "hand"}) {
                        int z = zone_index(k);
                        if (!q.z(z).empty() && (std::string(k) != "hand" || g.round > 0)) arrivals.push_back(k);
                    }
                    if (arrivals.empty()) arrivals = {"front"};
                }
                combinations(pool, n, [&](const std::vector<std::string>& mats) {
                    for (const auto& arrival : arrivals) {
                        Dict params{{"mode", "fusion"}, {"result", code}, {"materials", to_list(mats)}};
                        if (n == 3) params.set("arrival", arrival);
                        add("play", params);
                    }
                });
            }
        }
    } else if (base == "D2") {
        if (g.domains(i).empty()) {
            std::vector<std::string> pool;
            for (const auto& u : p.z(FRONT)) { int r = g.rank(u); if (g.prop(u).suit == "D" && r >= 6 && r <= 9) pool.push_back(u); }
            combinations(pool, 3, [&](const std::vector<std::string>& mats) {
                add("play", Dict{{"mode", "ritual"}, {"materials", to_list(mats)}, {"result", "D10"}});
            });
        }
        for (const char* code : {"D6", "D7", "D8"}) add("play", Dict{{"mode", "deck"}, {"result", code}});
        std::vector<std::string> pool;
        for (const auto& u : p.z(HAND)) if (u != uid && g.is_monster(u) && g.prop(u).suit == "D" && !g.locked(i, u)) pool.push_back(u);
        int64_t top = std::max<int64_t>(0, 3 - static_cast<int64_t>(p.z(FRONT).size()));
        for (int64_t n = 1; n <= top; n++)
            combinations(pool, static_cast<size_t>(n), [&](const std::vector<std::string>& mats) {
                add("play", Dict{{"mode", "hand"}, {"materials", to_list(mats)}});
            });
    } else if (base == "DA") {
        std::vector<std::string> pool;
        for (auto* z : {&p.z(FRONT), &p.z(BACK)}) for (const auto& u : *z) if (u != uid) pool.push_back(u);
        for (size_t n = 2; n <= pool.size(); n += 2)
            combinations(pool, n, [&](const std::vector<std::string>& mats) {
                for (int heal : {i, 1 - i}) add("play", Dict{{"materials", to_list(mats)}, {"heal", heal}});
            });
    } else if (one_of(base, {"H5", "D5"})) {
        for (const auto& target : p.z(FRONT))
            for (const char* mode : {"spear", "shield"}) add("play", Dict{{"target", target}, {"mode", mode}});
    } else if (one_of(base, {"S4", "C4"})) {
        for (const auto& u : q.z(FRONT)) add("play", Dict{{"target", u}});
    } else if (base == "C5" || (zone == FRONT && g.loyal(uid))) {
        std::vector<std::string> targets = zone == FRONT ? std::vector<std::string>{uid} : p.z(FRONT);
        for (const auto& u : targets) {
            Dict params{{"target", u}};
            if (zone == FRONT) params.set("mode", "builtin");
            add("play", params);
        }
    } else if (one_of(base, {"H4", "D4", "S2", "C2"})) {
        if (one_of(base, {"S2", "C2"})) add("play", Dict{{"target_player", i}, {"target_zone", "grave"}});
        for (const auto& u : p.z(GRAVE))
            if (base != "H4" || !g.locked(i, u)) add("play", Dict{{"target", u}, {"target_player", i}, {"target_zone", "grave"}});
        if (!q.z(GRAVE).empty()) add("play", Dict{{"target_player", 1 - i}, {"target_zone", "grave"}}, true);
    } else if (one_of(base, {"H2", "HK", "DK"})) {
        if(base=="H2"){add("play",Dict{{"mode","damage_draw"}});add("play",Dict{{"mode","opening_draw"}});}
        for (auto it = g.stack.rbegin(); it != g.stack.rend(); ++it) add("play", Dict{{"frame", (*it)["id"]}});
        std::set<std::string> targets = visible;
        for (const auto& e : g.effects) { Value s = e.get("source"); if (s.truthy()) targets.insert(s.str()); }
        if (base == "H2") targets.insert(q.z(BACK).begin(), q.z(BACK).end());
        for (const auto& u : targets) add("play", Dict{{"target", u}});
    } else if (base == "DQ") {
        const Value* event = nullptr;
        for (auto it = g.stack.rbegin(); it != g.stack.rend(); ++it)
            if ((*it)["kind"] == Value("entered") && (*it)["actor"] != Value(i)) { event = &*it; break; }
        if (event) {
            std::set<std::string> code_set;
            for (const auto& u : p.z(DECK)) { int r = g.rank(u); if (r == 9 || r == 10) code_set.insert(g.base(u)); }
            for (const auto& sacrifice : p.z(FRONT))
                for (const auto& victim : (*event)["cards"].list())
                    for (const auto& code : code_set) {
                        std::string match;
                        for (const auto& u : p.z(DECK)) if (g.base(u) == code) { match = u; break; }
                        if (!g.locked(i, match)) add("play", Dict{{"sacrifice", sacrifice}, {"new_monster", victim}, {"result", code}});
                    }
        }
    } else if (base == "DJ") {
        for (auto it = g.stack.rbegin(); it != g.stack.rend(); ++it)
            if ((*it)["kind"] == Value("added") && (*it)["actor"] != Value(i)) add("play", Dict{{"event", (*it)["id"]}});
    } else if (base == "CQ") {
        for (const auto& u : visible)
            for (const char* payment : {"hand", "hp"}) {
                for (char s : std::string("SHCD")) add("play", Dict{{"target", u}, {"payment", payment}, {"suit", std::string(1, s)}});
                for (const auto& category : speed_keys()) add("play", Dict{{"target", u}, {"payment", payment}, {"category", category}});
            }
        for (const char* zname : {"hand", "grave"}) {
            int z = zone_index(zname);
            if (!q.z(z).empty() && !(std::string(zname) == "hand" && g.revealed)) {
                for (const char* payment : {"hand", "hp"}) {
                    for (char s : std::string("SHCD"))
                        add("play", Dict{{"target_player", 1 - i}, {"target_zone", zname}, {"payment", payment}, {"suit", std::string(1, s)}}, true);
                    for (const auto& category : speed_keys())
                        add("play", Dict{{"target_player", 1 - i}, {"target_zone", zname}, {"payment", payment}, {"category", category}}, true);
                }
            }
        }
        bool hidden_back=false;for(const auto& u:q.z(BACK))if(!visible.count(u))hidden_back=true;
        if(hidden_back){
            std::vector<Dict> changes;
            for(const auto& c:speed_keys())if(c!="monster")changes.push_back(Dict{{"category",c}});
            for(const char* payment:{"hand","hp"})for(const auto& change:changes){
                Dict params{{"target_player",1-i},{"target_zone","back"},{"payment",payment}};
                for(const auto& item:change.items)params.set(item.first,item.second);add("play",params,true);
            }
        }
    } else if (base == "HQ") {
        add("play");
    } else if (base == "HA") {
        for (int heal : {i, 1 - i}) add("play", Dict{{"heal", heal}});
    } else {
        add("play");
    }
    if (zone == FRONT && g.loyal(uid)) add("play", Dict{{"mode", "builtin"}, {"target", uid}});
    Dict filtered;
    for (auto& item : actions.items) if (item.second.truthy()) filtered.set(item.first, item.second);
    result.set("actions", filtered);
    return Value(std::move(result));
}

}  // namespace xz
