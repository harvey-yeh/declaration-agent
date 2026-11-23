// Port of f191_hell_ai.py, f191_combo_plans.py, Opponent.select (hell) and rl_duel.rollout's Hell adapter.
// Every `time.perf_counter()` of the Python source is a bot.clock->perf_counter() read at the same place.
#include <map>
#include <set>
#include <unordered_map>
#include "cards.hpp"
#include "controls.hpp"
#include "hell_util.hpp"
#include "profile.hpp"

namespace xz::hell {
using namespace py;

namespace {
using World = std::shared_ptr<Game>;
World clone(const Game& g) { return std::make_shared<Game>(g); }

const std::vector<std::string>& CODES() {
    static const std::vector<std::string> codes = [] {
        std::vector<std::string> out;
        for (const char* s : {"S", "H", "C", "D"}) for (const char* r : {"A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"}) out.push_back(std::string(s) + r);
        return out;
    }();
    return codes;
}

bool stopped(Bot& bot, double deadline) { return bot.clock->perf_counter() >= deadline; }

bool transact_ok(Game& world, int actor, const Value& action) {
    try { world.transact(actor, action); return true; } catch (const RuleError&) { return false; }
}

// ---------------------------------------------------------------- belief worlds
Value remap(const Value& value, const std::unordered_map<std::string, std::string>& table) {
    if (value.is_str()) { auto it = table.find(value.str()); return it == table.end() ? value : Value(it->second); }
    if (value.is_list()) { List out; out.reserve(value.list().size()); for (auto& x : value.list()) out.push_back(remap(x, table)); return Value(std::move(out)); }
    if (value.is_dict()) { Dict out; for (auto& kv : value.dict().items) out.items.emplace_back(kv.first, remap(kv.second, table)); return Value(std::move(out)); }
    return value;
}

World belief_game(const Game& g, const Value& v, const Value& memory, const std::string& seed) {
    ScopeTimer timer_(P_HELL_BELIEF);
    World world = clone(g); PyRandom rng(seed);
    Dict public_; std::set<std::string> stable; Dict public_flags;
    for (auto& p : at(v, "players").list()) {
        for (const char* zone : {"hand", "front", "back", "grave"})
            for (auto& c : or_list(get(p, zone))) {
                if (T(c.get("id"))) stable.insert(at(c, "id").str());
                if (T(c.get("hidden"))) public_flags.set(at(c, "id").str(), dict({{"ready", c.get("ready", false)}, {"active", false}}));
                if (T(c.get("base"))) public_.set(at(c, "id").str(), at(c, "base"));
            }
        for (auto& o : at(p, "reserve").list()) {
            Value c = o.get("card");
            if (T(c)) public_.set(at(c, "id").str(), at(c, "base"));
        }
    }
    for (auto& e : at(v, "effects").list()) if (T(e.get("source")) && T(e.get("source_base"))) public_.set(at(e, "source").str(), at(e, "source_base"));
    for (auto& f : at(v, "stack").list()) {
        if (T(f.get("card")) && T(f.get("base"))) public_.set(at(f, "card").str(), at(f, "base"));
        for (auto& target : f.get_list("effect_targets")) if (T(target.get("id")) && T(target.get("base"))) public_.set(at(target, "id").str(), at(target, "base"));
    }
    for (auto& kv : public_.items) stable.insert(kv.first);
    std::unordered_map<std::string, std::string> table;
    static const int zones[] = {HAND, GRAVE, DECK, EXILE, STAGING};
    for (auto& player : world->players) {
        std::vector<std::string> hidden;
        for (int z : zones) for (auto& u : player.z(z)) if (!stable.count(u)) hidden.push_back(u);
        std::sort(hidden.begin(), hidden.end());
        rng.shuffle(hidden);
        size_t index = 0;
        for (int z : zones) {
            std::vector<std::string> fresh;
            for (auto& u : player.z(z)) {
                if (stable.count(u)) fresh.push_back(u);
                else { table[u] = hidden[index]; fresh.push_back(hidden[index]); index++; }
            }
            player.z(z) = fresh;
        }
    }
    for (auto& f : world->stack) f = remap(f, table);
    world->effects = remap(Value(world->effects), table).list();
    world->audit = remap(Value(world->audit), table).list();
    world->prompt = remap(world->prompt, table);
    for (auto& h : world->history) h = remap(Value(h), table).list();
    for (auto& l : world->last) l = remap(Value(l), table).list();
    Dict remembered;
    const Value memory_known = get(memory, "known", Value(Dict{}));   // named: a .get() temporary dies before a range-for runs
    for (auto& kv : memory_known.dict().items)
        if (world->has_card(kv.first) && !public_.contains(kv.first)) remembered.set(kv.first, kv.second);
    Dict known = remembered;
    for (auto& kv : public_.items) known.set(kv.first, kv.second);
    for (int owner : {0, 1}) {
        std::vector<std::string> ids;
        for (auto& entry : world->cards) if (at(entry.second, "owner") == Value(owner)) ids.push_back(entry.first);
        std::vector<std::pair<std::string, int64_t>> pool;
        for (auto& code : CODES()) pool.emplace_back(code, 1);
        auto slot = [&](const std::string& code) -> int64_t* {
            for (auto& kv : pool) if (kv.first == code) return &kv.second;
            pool.emplace_back(code, 0); return &pool.back().second;
        };
        for (auto& u : ids) {
            if (!known.contains(u)) continue;
            if (public_.contains(u) && T(world->card(u).get("virtual"))) continue;
            (*slot(known.at(u).str()))--;
        }
        std::vector<std::string> unknown;
        for (auto& u : ids) if (!known.contains(u) && public_flags.contains(u)) unknown.push_back(u);
        for (auto& u : ids) if (!known.contains(u) && !public_flags.contains(u)) unknown.push_back(u);
        std::vector<std::string> remaining;
        for (auto& kv : pool) for (int64_t k = 0; k < kv.second; k++) remaining.push_back(kv.first);
        rng.shuffle(remaining);
        for (auto& u : unknown) {
            long eligible = -1;
            for (size_t k = 0; k < remaining.size(); k++)
                if (!public_flags.contains(u) || natural(remaining[k]) != "monster") { eligible = static_cast<long>(k); break; }
            std::string code;
            if (eligible >= 0) { code = remaining[eligible]; remaining.erase(remaining.begin() + eligible); }
            else code = rng.choice(CODES());
            Value card = dict({{"id", u}, {"owner", owner}, {"base", code}, {"used", 0}, {"equip", Value(List{})}, {"virtual", false}});
            if (const Value* flags = public_flags.find(u)) for (auto& kv : flags->dict().items) card.dict().set(kv.first, kv.second);
            world->card(u) = card;
        }
        for (auto& kv : remembered.items)
            if (std::find(ids.begin(), ids.end(), kv.first) != ids.end())
                world->card(kv.first) = dict({{"id", kv.first}, {"owner", owner}, {"base", kv.second}, {"used", 0}, {"equip", Value(List{})}, {"virtual", false}});
    }
    for (auto& p : world->players) { auto& deck = p.z(DECK); std::sort(deck.begin(), deck.end()); rng.shuffle(deck); p.token = "simulation-only"; }
    world->rng = PyRandom(static_cast<long long>(rng.randbelow64(1ULL << 63)));
    world->log.clear();
    for (auto& line : at(v, "log").list()) world->log.push_back(line.str());
    world->operation = Value();
    if (T(world->prompt))
        if (Value* options = world->prompt.dict().find("options"); options && options->is_list())
            for (auto& option : options->list()) {
                const Value& value = at(option, "value");
                if (value.is_str() && world->has_card(value.str())) option.dict().set("label", world->label(value.str()));
            }
    return world;
}

Bot model(const Bot& bot, int player) {
    ScopeTimer timer_(P_HELL_MODEL);
    Bot other(bot);
    other.player = player; other.difficulty = "hard";
    other.profile.dict().set("noise", 0); other.profile.dict().set("lookahead", 1);
    if (player != bot.player)
        other.memory = dict({{"known", Value(Dict{})}, {"possible_grave", Value(List{})}, {"previous_front", Value(List{})}, {"log_seen", Value(List{})}, {"decisions", 0}});
    return other;
}

void threat_world(Game& world, const Value& v, const Value& memory, int64_t index) {
    int64_t owner = 1 - at(v, "you").as_int(); const Value& q = item(at(v, "players"), owner);
    std::set<std::string> known;
    const Value memory_known = get(memory, "known", Value(Dict{}));
    for (auto& kv : memory_known.dict().items) known.insert(kv.first);
    for (auto& person : at(v, "players").list())
        for (const char* z : {"hand", "front", "back", "grave"})
            for (auto& c : or_list(get(person, z))) if (T(c.get("base"))) known.insert(at(c, "id").str());
    std::vector<std::string> hidden_back;
    for (auto& c : at(q, "back").list()) if (T(c.get("hidden")) && T(c.get("ready")) && !known.count(at(c, "id").str())) hidden_back.push_back(at(c, "id").str());
    auto assign = [&](const std::string& uid, const std::string& code) {
        std::string donor;
        for (auto& entry : world.cards)
            if (at(entry.second, "owner") == Value(owner) && is(at(entry.second, "base"), code.c_str()) && !known.count(entry.first)) { donor = entry.first; break; }
        if (!donor.empty()) {
            Value mine = at(world.card(uid), "base"), theirs = at(world.card(donor), "base");
            world.card(uid).dict().set("base", theirs); world.card(donor).dict().set("base", mine);
        }
    };
    static const char* threats[] = {"HJ", "HK", "S3", "S2"};
    if (!hidden_back.empty()) assign(hidden_back[0], threats[index % 4]);
    std::vector<std::string> hand;
    for (auto& u : world.players[owner].z(HAND)) if (!known.count(u)) hand.push_back(u);
    if (!hand.empty()) assign(hand[0], "C6");
}

// ---------------------------------------------------------------- search pieces
struct Proposal { double prior; Value action; std::string reason; };

std::vector<Proposal> proposals(Bot& bot, Game& g, double deadline, bool wide = false) {
    ScopeTimer timer_(P_HELL_PROPOSALS);
    Value v = g.snapshot(bot.player); List moves = bot.candidates(v, 320); int i = bot.player;
    std::vector<std::string> mine;
    for (int z : {HAND, FRONT, BACK}) for (auto& u : g.players[i].z(z)) mine.push_back(u);
    static const char* engines[] = {"S3", "C3", "D2", "CQ", "DQ", "H2", "HK", "DK", "S2", "C2", "H4", "D4"};
    for (auto& u : mine) {
        if (stopped(bot, deadline)) break;
        bool engine = false;
        for (const char* e : engines) if (g.base(u) == e) engine = true;
        if (!engine && !g.loyal(u)) continue;
        Value data = controls(g, i, u);
        for (auto& kv : at(data, "actions").dict().items) {
            const std::string& kind = kv.first;
            if (kind == "set") continue;
            for (auto& plan : kv.second.list()) {
                if (T(plan.get("_blind"))) continue;
                Value a = dict({{"type", kind}, {"card", u}});
                for (auto& pk : plan.dict().items) a.dict().set(pk.first, pk.second);
                if (kind == "play" && T(at(data, "cost_count"))) {
                    const Value& own = item(at(v, "players"), i);
                    a.dict().set("cost", Value(bot.cost_cards(own, Value(u), at(data, "cost_count").as_int())));
                    List pool;
                    for (auto& c : at(own, "hand").list()) if (!is(at(c, "id"), u.c_str())) pool.push_back(at(c, "id"));
                    auto options = combinations(pool.size(), static_cast<size_t>(at(data, "cost_count").as_int()));
                    for (size_t k = 0; k < options.size() && k < 12; k++) {
                        List selected; for (size_t x : options[k]) selected.push_back(pool[x]);
                        moves.push_back(with(a, {{"cost", Value(selected)}}));
                    }
                }
                moves.push_back(a);
            }
        }
    }
    std::vector<Value> unique; std::unordered_map<std::string, size_t> where;
    for (auto& a : moves) {
        std::string key = json_key(a);
        auto it = where.find(key);
        if (it == where.end()) { where[key] = unique.size(); unique.push_back(a); } else unique[it->second] = a;
    }
    std::vector<Proposal> ranked;
    for (auto& a : unique) {
        if (stopped(bot, deadline)) break;
        double score;
        try { score = bot.assess(v, a); } catch (const KeyError&) { continue; } catch (const ValueError&) { continue; } catch (const TypeError&) { continue; }
        if (score > -1000) ranked.push_back({score, a, ""});
    }
    std::stable_sort(ranked.begin(), ranked.end(), [](const Proposal& x, const Proposal& y) { return x.prior > y.prior; });
    if (ranked.size() > (wide ? 32u : 12u)) ranked.resize(wide ? 32 : 12);
    return ranked;
}

bool settle(Game& world, Bot& own, Bot& enemy, double deadline) {
    ScopeTimer timer_(P_HELL_SETTLE);
    std::set<std::pair<std::string, int>> declined;
    for (int round = 0; round < 100; round++) {
        if (stopped(own, deadline)) return false;
        if (!world.winner.is_none()) return true;
        if (T(world.prompt)) {
            int actor = static_cast<int>(at(world.prompt, "actor").as_int()); Bot& policy = actor == own.player ? own : enemy;
            List values = policy.choose_prompt(world.snapshot(actor));
            try { world.transact(actor, dict({{"type", "choose"}, {"prompt", at(world.prompt, "id")}, {"values", Value(values)}})); }
            catch (const RuleError&) {
                Value q = world.prompt; List first;
                const List& options = at(q, "options").list(); int64_t minimum = at(q, "minimum").as_int();
                for (int64_t k = 0; k < minimum && k < static_cast<int64_t>(options.size()); k++) first.push_back(at(options[k], "value"));
                world.transact(actor, dict({{"type", "choose"}, {"prompt", at(q, "id")}, {"values", Value(first)}}));
            }
            continue;
        }
        if (world.stack.empty()) return true;
        Value top = world.stack.back(); int actor = 1 - static_cast<int>(at(top, "actor").as_int());
        Bot& policy = actor == own.player ? own : enemy;
        std::pair<std::string, int> stamp{json_key(at(top, "id")), actor};
        if (!T(top.get("cancelled")) && !declined.count(stamp)) {
            declined.insert(stamp); Value v = world.snapshot(actor);
            std::vector<std::pair<double, Value>> answers;
            for (auto& a : policy.candidates(v, 70)) {
                double score;
                try { score = policy.assess(v, a); } catch (const KeyError&) { continue; } catch (const ValueError&) { continue; } catch (const TypeError&) { continue; }
                if (score >= 2) answers.emplace_back(score, a);
            }
            std::stable_sort(answers.begin(), answers.end(), [](const auto& x, const auto& y) { return x.first > y.first; });
            bool answered = false;
            for (size_t k = 0; k < answers.size() && k < 12; k++) if (transact_ok(world, actor, answers[k].second)) { answered = true; break; }
            if (!answered) world.timer(F(at(world.stack.back(), "deadline")) + .001);
            continue;
        }
        world.timer(F(at(top, "deadline")) + .001);
    }
    return false;
}

}  // namespace

double evaluate(const Bot& bot, Game& g) {
    ScopeTimer timer_(P_HELL_EVALUATE);
    int i = bot.player;
    if (!g.winner.is_none()) return g.winner == Value(i) ? 100000 : is(g.winner, "draw") ? 0 : -100000;
    Value v = g.snapshot(i); const Value& p = item(at(v, "players"), i); const Value& q = item(at(v, "players"), 1 - i);
    double score = bot.position(v) * 4 + (F(at(p, "hp")) - F(at(q, "hp"))) * 5;
    double pressure = 0;
    for (auto& c : at(p, "front").list()) if (!T(at(c, "passive"))) pressure += std::max(0.0, F(at(c, "attacks")) - F(at(c, "used")));
    if (!T(at(q, "front")) && !g.blocked(i) && !g.shielded(1 - i)) score += std::min(F(at(q, "hp")), pressure) * 7;
    double threat = 0;
    for (auto& c : at(q, "front").list()) threat += F(at(c, "attack")) * .3;
    score -= threat;
    const Value& profile = bot.profile;
    if (T(profile.get("resource_planning"))) {
        score += (reserve_value(v, i) - reserve_value(v, 1 - i)) * F(profile.get("reserve_weight", 6));
        double board = F(at(at(profile, "weights"), "board"));
        for (int sign : {-1, 1}) {
            const Value& person = sign < 0 ? p : q; double total = 0;
            for (auto& c : at(person, "back").list())
                if (T(c.get("base")) && !one_of(at(c, "category"), {"trap", "counter"}) && !T(c.get("active"))) total += (1 + bot.value(c) * .12) * board * 4;
            score += sign * total;
        }
        std::vector<Value> borrowed;
        for (auto& e : at(v, "effects").list()) if (is(at(e, "kind"), "borrow")) borrowed.push_back(at(e, "target"));
        double lent = 0;
        for (auto& c : at(p, "front").list()) {
            bool is_borrowed = false;
            for (auto& b : borrowed) if (b == at(c, "id")) is_borrowed = true;
            if (is_borrowed) lent += (3 + F(at(c, "attack")) * .35 + bot.value(c) * .15) * board * 4 * (F(at(c, "used")) >= F(at(c, "attacks")) ? 1 : .5);
        }
        score -= lent;
        int64_t spears = 0;
        for (auto& c : at(p, "back").list()) if (is(c.get("mode"), "spear") && T(c.get("attacked"))) spears++;
        score -= static_cast<double>(spears * 12);
        std::vector<double> guards;
        for (auto& c : at(p, "front").list()) guards.push_back(F(at(c, "attack")));
        std::stable_sort(guards.begin(), guards.end());
        int64_t damage = 0;
        for (auto& unit : sorted(at(q, "front").list(), [](const Value& c) { return F(at(c, "attack")); }, true)) {
            if (T(unit.get("passive"))) continue;
            if (!guards.empty()) { if (F(at(unit, "attack")) >= guards.front()) guards.erase(guards.begin()); }
            else damage++;
        }
        bool defense = false;
        for (auto& c : or_list(get(p, "hand"))) if (is(at(c, "base"), "C6") && is(at(c, "category"), "monster")) { defense = true; break; }
        if (!defense) for (auto& c : at(p, "back").list()) if (is(c.get("base"), "HJ") && T(c.get("ready")) && !T(c.get("active"))) { defense = true; break; }
        if (!defense) score -= static_cast<double>(damage * 12) + (static_cast<double>(damage) >= F(at(p, "hp")) ? 1200 : 0);
    } else if (g.turn != i) score -= 8 + static_cast<double>(std::max<int64_t>(0, static_cast<int64_t>(at(q, "front").len()) - static_cast<int64_t>(at(p, "front").len())) * 8);
    return score;
}

namespace {
double enemy_turn_value(Bot& bot, World world, Bot& own, Bot& enemy, double deadline) {
    double immediate = evaluate(own, *world);
    int64_t rounds = get(bot.profile, "enemy_turn_actions", 5).as_int();
    for (int64_t round = 0; round < rounds; round++) {
        if (stopped(bot, deadline) || !world->winner.is_none() || world->turn == own.player) break;
        Value view = world->snapshot(enemy.player); std::vector<std::pair<double, Value>> options;
        for (auto& action : enemy.candidates(view, 90)) {
            double score;
            try { score = enemy.assess(view, action); } catch (const KeyError&) { continue; } catch (const TypeError&) { continue; } catch (const ValueError&) { continue; }
            if (score > -1000) options.emplace_back(score, action);
        }
        std::stable_sort(options.begin(), options.end(), [](const auto& x, const auto& y) { return x.first > y.first; });
        bool moved = false, exhausted = true;
        for (auto& option : options) {
            if (stopped(bot, deadline)) { exhausted = false; break; }
            World trial = clone(*world);
            if (!transact_ok(*trial, enemy.player, option.second)) continue;
            if (settle(*trial, own, enemy, deadline)) world = trial;
            moved = true; exhausted = false; break;
        }
        (void)moved;
        if (exhausted) break;
    }
    double future = evaluate(own, *world);
    if (!world->winner.is_none()) return future;
    return immediate * .5 + future * .5;
}

std::optional<Scored> budget_fallback(Bot& bot, Game& g, const Value& v) {
    if (T(at(v, "prompt")) || (!T(at(v, "stack")) && at(v, "turn") != Value(bot.player))) return std::nullopt;
    std::vector<std::pair<double, Value>> options; bool stack = T(at(v, "stack"));
    for (auto& action : bot.candidates(v, 100)) {
        double score;
        try { score = bot.assess(v, action); } catch (const KeyError&) { continue; } catch (const ValueError&) { continue; } catch (const TypeError&) { continue; }
        if (score > (stack ? 2 : -1000)) options.emplace_back(score, action);
    }
    std::stable_sort(options.begin(), options.end(), [](const auto& x, const auto& y) { return x.first > y.first; });
    for (auto& option : options) {
        World trial = clone(g);
        if (!transact_ok(*trial, bot.player, option.second)) continue;
        return Scored{option.first, option.second, "budget fallback"};
    }
    if (stack) return std::nullopt;
    return Scored{0, dict({{"type", "end"}}), "budget fallback: end"};
}

// ---------------------------------------------------------------- f191_combo_plans
const Value ATTACKS("attacks"), SWEEP("sweep");
using Steps = std::vector<Value>;

std::vector<std::pair<std::string, Steps>> recipes(Bot& bot, const Value& v) {
    std::vector<std::pair<std::string, Steps>> out;
    if (T(at(v, "stack")) || T(at(v, "prompt")) || at(v, "turn") != Value(bot.player)) return out;
    const Value& p = item(at(v, "players"), bot.player); const Value& q = item(at(v, "players"), 1 - bot.player);
    List cards = at(p, "hand").list(); for (auto& c : at(p, "back").list()) cards.push_back(c);
    auto play = [](const Value& c, std::initializer_list<std::pair<std::string, Value>> params = {}) {
        Value a = dict({{"type", "play"}, {"card", at(c, "id")}});
        for (auto& kv : params) a.dict().set(kv.first, kv.second);
        return a;
    };
    std::map<std::string, int64_t> pool;
    for (const char* z : {"hand", "front", "back", "grave"}) for (auto& c : or_list(get(p, z))) if (T(c.get("base"))) pool[at(c, "base").str()]++;
    int recorded = 0;
    for (auto& line : bot.learned_lines) {
        size_t steps = at(line, "steps").len();
        if (!(2 <= steps && steps <= 8) || !T(at(line, "requirements"))) continue;
        bool enough = true;
        for (auto& req : at(line, "requirements").dict().items) { auto it = pool.find(req.first); if ((it == pool.end() ? 0 : it->second) < req.second.as_int()) { enough = false; break; } }
        if (!enough) continue;
        Steps observed; for (auto& step : at(line, "steps").list()) observed.push_back(dict({{"observed", step}}));
        out.emplace_back("recorded", observed); recorded++;
        if (recorded >= 2) break;
    }
    double hp = F(at(p, "hp"));
    for (auto& c : cards) {
        const Value& b = at(c, "base");
        if (one_of(b, {"S5", "SK"}) && hp > 2 && T(at(p, "front"))) {
            out.emplace_back("burst", Steps{play(c), ATTACKS});
            out.emplace_back("attack then burst", Steps{ATTACKS, play(c), ATTACKS});
        }
        if (one_of(b, {"S3", "C3"}) || (is(b, "H2") && hp > 2))
            for (auto& unit : at(p, "front").list()) {
                if (!T(unit.get("fusion")) && !(is(b, "H2") && T(unit.get("ritual")))) continue;
                Value a = one_of(b, {"S3", "C3"}) ? play(c, {{"target", at(unit, "id")}, {"mode", "split"}}) : play(c, {{"target", at(unit, "id")}});
                out.emplace_back("split reset", Steps{ATTACKS, a, ATTACKS});
            }
        if (one_of(b, {"H5", "D5"}))
            for (auto& unit : at(p, "front").list()) {
                if (T(unit.get("no_attack")) || T(unit.get("passive"))) continue;
                for (auto& sweep : cards)
                    if (is(at(sweep, "base"), "C5") && at(q, "front").len() >= 2) {
                        List cost = bot.cost_cards(p, at(sweep, "id"), 1);
                        if (in(cost, at(c, "id"))) continue;
                        out.emplace_back("spear sweep", Steps{play(c, {{"target", at(unit, "id")}, {"mode", "spear"}}), play(sweep, {{"target", at(unit, "id")}, {"cost", Value(cost)}}), ATTACKS});
                    }
            }
        if (is(b, "CQ") && at(p, "front").len() < 3) {
            List assets;
            for (auto& x : cards) if (at(x, "id") != at(c, "id") && one_of(at(x, "suit"), {"S", "H"}) && !is(at(x, "category"), "monster") && !T(x.get("active"))) assets.push_back(x);
            assets = sorted(assets, [&](const Value& x) { return bot.value(x); });
            if (assets.size() > 3) assets.resize(3);
            for (auto& asset : assets) {
                Steps setup;
                if (!in(at(p, "back").list(), asset)) setup.push_back(dict({{"type", "set"}, {"card", at(asset, "id")}}));
                for (auto& split : cards) {
                    if (!one_of(at(split, "base"), {"S3", "C3"}) || at(split, "id") == at(asset, "id")) continue;
                    Steps finish{play(split, {{"target", at(asset, "id")}, {"mode", "split"}}), ATTACKS};
                    if (hp > 2) {
                        Steps steps = setup; steps.push_back(play(c, {{"target", at(asset, "id")}, {"category", "monster"}, {"payment", "hp"}}));
                        steps.insert(steps.end(), finish.begin(), finish.end());
                        out.emplace_back("define then split", steps);
                    }
                    Steps stash = setup;
                    if (!in(at(p, "back").list(), split)) stash.push_back(dict({{"type", "set"}, {"card", at(split, "id")}}));
                    for (auto& x : at(p, "hand").list())
                        if (at(x, "id") != at(c, "id") && at(x, "id") != at(asset, "id") && at(x, "id") != at(split, "id") && !is(at(x, "category"), "monster"))
                            stash.push_back(dict({{"type", "set"}, {"card", at(x, "id")}}));
                    stash.push_back(play(c, {{"target", at(asset, "id")}, {"category", "monster"}, {"payment", "hand"}}));
                    stash.insert(stash.end(), finish.begin(), finish.end());
                    out.emplace_back("stash then define", stash);
                }
            }
        }
    }
    for (auto& a : bot.candidates(v, 160))
        if (is(at(a, "type"), "play") && one_of(a.get("result"), {"S9", "S10", "H9", "H10"}) && !is(a.get("mode"), "split")) out.emplace_back("fusion then attack", Steps{a, ATTACKS});
    if (out.size() > 24) out.resize(24);
    return out;
}

List expand(Bot& bot, Game& world, const Value& marker) {
    Value v = world.snapshot(bot.player); std::vector<std::pair<double, Value>> choices;
    for (auto& a : bot.candidates(v, 200)) {
        if (marker.is_dict()) {
            Value token = action_token(v, a); bool same = true;
            for (auto& kv : at(marker, "observed").dict().items) if (!(token.get(kv.first) == kv.second)) { same = false; break; }
            if (!same) continue;
        }
        if (marker == ATTACKS && !is(at(a, "type"), "attack")) continue;
        if (marker == SWEEP && !(is(at(a, "type"), "play") && is(a.get("mode"), "builtin"))) continue;
        double score;
        try { score = bot.assess(v, a); } catch (const KeyError&) { continue; } catch (const ValueError&) { continue; } catch (const TypeError&) { continue; }
        if (score > -1000) choices.emplace_back(score, a);
    }
    std::stable_sort(choices.begin(), choices.end(), [](const auto& x, const auto& y) { return x.first > y.first; });
    List out; for (auto& c : choices) out.push_back(c.second);
    return out;
}

struct Row { double score; Value action; std::string reason; World world; List path; std::vector<std::string> views; };

std::vector<Row> recipe_rows(Bot& bot, Game& world, Bot& own, Bot& enemy, double deadline, Dict& stats) {
    ScopeTimer timer_(P_HELL_RECIPES);
    std::vector<Row> rows;
    for (auto& recipe : recipes(own, world.snapshot(own.player))) {
        if (stopped(bot, deadline)) break;
        World trial = clone(world); List path; std::vector<std::string> views; bool valid = true;
        for (auto& step : recipe.second) {
            int repeat = step == ATTACKS ? 8 : 1;
            for (int r = 0; r < repeat; r++) {
                if (stopped(bot, deadline)) { valid = false; break; }
                if (!trial->winner.is_none()) break;
                Value view = trial->snapshot(own.player);
                List options = step.is_str() || (step.is_dict() && step.has("observed")) ? expand(own, *trial, step) : List{step};
                Value done; bool acted = false;
                for (auto& action : options) if (transact_ok(*trial, own.player, action)) { done = action; acted = true; break; }
                if (!acted) { if (!(step == ATTACKS)) valid = false; break; }
                views.push_back(view_key(view)); path.push_back(done);
                if (!settle(*trial, own, enemy, deadline)) { valid = false; break; }
            }
            if (!valid || !trial->winner.is_none()) break;
        }
        if (!valid || path.empty()) continue;
        stats.set("recipes", at(Value(stats), "recipes").as_int() + 1);
        stats.set("nodes", at(Value(stats), "nodes").as_int() + static_cast<int64_t>(path.size()));
        stats.set("depth", std::max<int64_t>(at(Value(stats), "depth").as_int(), static_cast<int64_t>(path.size())));
        double score = evaluate(own, *trial) - static_cast<double>(path.size()) * .1;
        rows.push_back(Row{score, path[0], "recipe: " + recipe.first, trial, path, views});
    }
    return rows;
}

std::string position_key(Game& world) {
    List zones;
    for (auto& p : world.players) {
        List per;
        for (int z : {FRONT, BACK, HAND, GRAVE}) per.push_back(Value(to_list(p.z(z))));
        zones.push_back(Value(per));
    }
    List placed;
    for (auto& entry : world.cards) {
        Where where = world.locate(entry.first);
        if (where && (where.zone == FRONT || where.zone == BACK))
            placed.push_back(Value(List{Value(entry.first), entry.second.get("used"), entry.second.get("definition"), entry.second.get("mode")}));
    }
    return json_key(Value(List{Value(world.turn), Value(world.round), Value(zones), Value(placed)}));
}
}  // namespace

std::optional<Scored> search(Bot& bot, Game& g, const Value& v) {
    ScopeTimer timer_(P_HELL_SEARCH);
    double started = bot.clock->perf_counter();
    double budget = T(at(v, "stack")) ? std::min(F(at(bot.profile, "search_seconds")), F(get(bot.profile, "reaction_seconds", 1.3))) : F(at(bot.profile, "search_seconds"));
    double final_deadline = started + budget, deadline = started + budget * .82; int i = bot.player;
    Bot own = model(bot, i), enemy = model(bot, 1 - i);
    std::string seed = bot.match_id + ":" + std::to_string(at(v, "version").as_int()) + ":" + std::to_string(get(bot.memory, "decisions", 0).as_int());
    std::vector<World> worlds;
    for (int64_t n = 0; n < at(bot.profile, "worlds").as_int(); n++) worlds.push_back(belief_game(g, v, bot.memory, seed + ":" + std::to_string(n)));
    for (size_t index = 1; index < worlds.size(); index++) threat_world(*worlds[index], v, bot.memory, static_cast<int64_t>(index) - 1);
    Dict stats{{"nodes", 0}, {"depth", 0}, {"worlds", static_cast<int64_t>(worlds.size())}, {"seconds", 0}, {"forced_win", false}, {"sampled_win", false},
               {"verified_worlds", 0}, {"enemy_turns", 0}, {"recipes", 0}};
    bool planning = T(bot.profile.get("resource_planning"));
    std::vector<Row> planned;
    if (planning) planned = recipe_rows(bot, *worlds[0], own, enemy, std::min(deadline, started + budget * .28), stats);
    std::vector<Proposal> roots = proposals(own, *worlds[0], deadline, true);
    if (!T(at(v, "stack")) && at(v, "turn") == Value(i) && planning) {
        std::vector<Proposal> kept{{.1, dict({{"type", "end"}}), "end"}};
        for (auto& r : roots) if (!is(at(r.action, "type"), "end")) kept.push_back(r);
        roots = kept;
    }
    if (roots.empty() && planned.empty()) { bot.search_stats = Value(stats); return budget_fallback(bot, g, v); }
    std::optional<Row> best; std::vector<Row> beam, terminal;
    double base = evaluate(own, *worlds[0]); World settled_base = clone(*worlds[0]);
    for (auto& row : planned) {
        if (row.world->winner.is_none() && row.world->turn == i) beam.push_back(row); else terminal.push_back(row);
    }
    if (T(at(v, "stack")) && settle(*settled_base, own, enemy, deadline)) base = evaluate(own, *settled_base);
    for (auto& root : roots) {
        if (stopped(bot, deadline)) break;
        World world = clone(*worlds[0]);
        if (!transact_ok(*world, i, root.action)) continue;
        if (!settle(*world, own, enemy, deadline)) continue;
        double score = evaluate(own, *world) + root.prior * .12;
        stats.set("nodes", at(Value(stats), "nodes").as_int() + 1);
        if (is(at(root.action, "type"), "end") && planning) {
            double horizon = std::min(deadline, bot.clock->perf_counter() + budget * .12);
            score = enemy_turn_value(bot, clone(*world), own, enemy, horizon);
            stats.set("enemy_turns", at(Value(stats), "enemy_turns").as_int() + 1);
        }
        if (world->winner == Value(i)) {
            std::vector<double> outcomes;
            for (size_t k = 1; k < worlds.size(); k++) {
                World trial = clone(*worlds[k]);
                if (!transact_ok(*trial, i, root.action)) { outcomes.push_back(-100000); continue; }
                outcomes.push_back(settle(*trial, own, enemy, deadline) ? evaluate(own, *trial) : base);
            }
            double low = score; for (double x : outcomes) if (x < low) low = x;
            score = low;
        }
        Row row{score, root.action, root.reason, world, List{root.action}, {view_key(v)}};
        if (!best || score > best->score) best = row;
        if (world->winner.is_none() && world->turn == i && world->stack.empty() && !T(world->prompt)) beam.push_back(row); else terminal.push_back(row);
    }
    int64_t width = at(bot.profile, "beam").as_int();
    std::vector<Row> adjusted;
    {
        std::vector<Row> ordered = beam;
        std::stable_sort(ordered.begin(), ordered.end(), [](const Row& x, const Row& y) { return x.score > y.score; });
        if (static_cast<int64_t>(ordered.size()) > width) ordered.resize(static_cast<size_t>(width));
        for (auto& row : ordered) {
            std::vector<double> outcomes{row.score};
            if (row.path.size() == 1 && bot.clock->perf_counter() < started + budget * .55)
                for (size_t k = 1; k < worlds.size(); k++) {
                    World trial = clone(*worlds[k]);
                    if (!transact_ok(*trial, i, row.action)) { outcomes.push_back(-100000); continue; }
                    if (settle(*trial, own, enemy, deadline)) outcomes.push_back(evaluate(own, *trial));
                }
            double low = outcomes[0], sum = 0;
            for (double x : outcomes) { if (x < low) low = x; sum += x; }
            Row next = row; next.score = low * .6 + sum / static_cast<double>(outcomes.size()) * .4;
            adjusted.push_back(next);
        }
    }
    std::stable_sort(adjusted.begin(), adjusted.end(), [](const Row& x, const Row& y) { return x.score > y.score; });
    if (static_cast<int64_t>(adjusted.size()) > width) adjusted.resize(static_cast<size_t>(width));
    beam = adjusted;
    std::vector<Row> choices = beam; choices.insert(choices.end(), terminal.begin(), terminal.end());
    if (!choices.empty()) { size_t top = 0; for (size_t k = 1; k < choices.size(); k++) if (choices[k].score > choices[top].score) top = k; best = choices[top]; }
    std::optional<Row> fallback;
    for (auto& r : choices) if (r.score < 99000 && (!fallback || r.score > fallback->score)) fallback = r;
    if (!fallback) fallback = best;
    int64_t lookahead = at(bot.profile, "lookahead").as_int();
    for (int64_t depth = 2; depth <= lookahead; depth++) {
        if (stopped(bot, deadline) || beam.empty()) break;
        std::vector<Row> following;
        for (auto& row : beam) {
            for (auto& proposal : proposals(own, *row.world, deadline)) {
                if (stopped(bot, deadline)) break;
                if (is(at(proposal.action, "type"), "end")) continue;
                World trial = clone(*row.world);
                if (!transact_ok(*trial, i, proposal.action)) continue;
                if (!settle(*trial, own, enemy, deadline)) continue;
                double value = evaluate(own, *trial) + proposal.prior * .08 - static_cast<double>(depth) * .35;
                stats.set("nodes", at(Value(stats), "nodes").as_int() + 1);
                stats.set("depth", std::max<int64_t>(at(Value(stats), "depth").as_int(), depth));
                Row next{value, row.action, row.reason, trial, row.path, row.views};
                next.path.push_back(proposal.action); next.views.push_back(view_key(row.world->snapshot(i)));
                if (!best || value > best->score) best = next;
                if (trial->winner.is_none() && trial->turn == i && !T(trial->prompt) && trial->stack.empty()) following.push_back(next);
            }
            if (best && best->score > 99000) break;
        }
        std::set<std::string> seen; beam.clear();
        std::stable_sort(following.begin(), following.end(), [](const Row& x, const Row& y) { return x.score > y.score; });
        for (auto& row : following) {
            std::string key = position_key(*row.world);
            if (!seen.count(key)) { seen.insert(key); beam.push_back(row); }
            if (static_cast<int64_t>(beam.size()) >= width) break;
        }
        if (best && best->score > 99000) break;
    }
    // A winning line from one imagined deal must survive the other hypotheses.
    if (best && best->world->winner == Value(i)) {
        std::vector<double> outcomes; bool complete = true;
        for (auto& sample : worlds) {
            World trial = clone(*sample);
            for (auto& action : best->path) {
                if (!trial->winner.is_none()) break;
                if (stopped(bot, final_deadline)) { complete = false; break; }
                if (!transact_ok(*trial, i, action)) { complete = false; break; }
                if (!settle(*trial, own, enemy, final_deadline)) { complete = false; break; }
            }
            stats.set("verified_worlds", at(Value(stats), "verified_worlds").as_int() + 1);
            outcomes.push_back(evaluate(own, *trial));
            if (!complete) break;
        }
        bool sampled_win = complete && outcomes.size() == worlds.size();
        for (double x : outcomes) if (!(x >= 100000)) sampled_win = false;
        stats.set("sampled_win", sampled_win);
        if (!sampled_win && fallback && fallback->score < 99000) best = fallback;
    }
    stats.set("seconds", bot.clock->perf_counter() - started);
    bot.search_stats = Value(stats);
    if (!best) return budget_fallback(bot, g, v);
    List continuation;
    for (size_t k = 1; k < best->path.size(); k++)
        continuation.push_back(dict({{"action", best->path[k]}, {"view", best->views[k]}, {"score", best->score - base}}));
    bot.search_stats.dict().set("continuation", Value(continuation));
    if (T(at(v, "stack")) && best->score <= base + .5) return std::nullopt;
    return Scored{best->score - base, best->action, "hell search: " + best->reason};
}

std::optional<Scored> cached_combination(Bot& bot, Game& g, const Value& v) {
    if (T(at(v, "stack")) || T(at(v, "prompt")) || at(v, "turn") != Value(bot.player)) return std::nullopt;
    List pending = get(bot.memory, "continuation", Value(List{})).list();
    if (pending.empty()) return std::nullopt;
    const Value& first = pending[0];
    if (!(at(first, "view") == Value(view_key(v)))) { bot.memory.dict().set("continuation", Value(List{})); return std::nullopt; }
    World trial = clone(g);
    if (!transact_ok(*trial, bot.player, at(first, "action"))) { bot.memory.dict().set("continuation", Value(List{})); return std::nullopt; }
    List remaining(pending.begin() + 1, pending.end());
    bot.memory.dict().set("continuation", Value(remaining));
    bot.search_stats = dict({{"nodes", 0}, {"depth", static_cast<int64_t>(pending.size())}, {"seconds", 0}, {"worlds", 0}, {"cached", true},
                             {"forced_win", false}, {"sampled_win", false}, {"continuation", Value(remaining)}});
    return Scored{F(first.get("score", 0)), at(first, "action"), "hell continuation"};
}

std::optional<Scored> Bot::select(Game& g, const Value& v) {
    if (auto chosen = cached_combination(*this, g, v)) return chosen;
    auto chosen = search(*this, g, v);
    memory.dict().set("continuation", search_stats.get("continuation", Value(List{})));
    return chosen;
}

// ---------------------------------------------------------------- rl_duel.rollout adapter
namespace {
bool legal_external(const Game& game, int actor, const Value& action) {
    Game probe(game);
    try { probe.transact(actor, action); } catch (const RuleError&) { return false; }
    return true;
}

Value replace(DuelEnv& env, Bot& bot, const Value& view, const Value& action, const std::function<bool(const Value&)>& keep) {
    std::vector<std::pair<double, Value>> legal;
    for (auto& candidate : bot.candidates(view, 100)) {
        if (!is(candidate.get("type"), "play") || candidate.get("card") != at(action, "card") || !keep(candidate)) continue;
        double score;
        try { score = bot.assess(view, candidate); } catch (const ValueError&) { continue; } catch (const TypeError&) { continue; } catch (const KeyError&) { continue; }
        legal.emplace_back(score, candidate);
    }
    Value operation = view.get("operation");
    const char* fallback = (T(operation) ? operation.get("actor") : Value()) == Value(bot.player) ? "end_operation" : T(at(view, "stack")) ? "pass" : "end";
    if (legal.empty()) return dict({{"type", fallback}});
    size_t top = 0; for (size_t k = 1; k < legal.size(); k++) if (legal[k].first > legal[top].first) top = k;
    (void)env;
    return legal[top].second;
}

bool public_legal(DuelEnv& env,Bot& bot,const Value& view,const Value& action) {
    const Value& own=item(at(view,"players"),bot.player);std::string base;Value source;bool source_hand=false;
    for(const char* zone:{"hand","back","front"})for(const auto& c:or_list(get(own,zone)))if(c.get("id")==action.get("card")){base=c["base"].str();source=c;source_hand=std::string(zone)=="hand";break;}
    int hp_cost=one_of(base,{"H2","SK","S5"})||(base=="CQ"&&is(action.get("payment","hand"),"hp"))?2:one_of(base,{"S4","C4","DQ","HK","DK"})?1:0;
    if(!is(action.get("type"),"play"))hp_cost=0;
    if(hp_cost&&at(own,"hp").as_int()<=hp_cost)return false;
    if(is(action.get("type"),"play")){
        bool effect=(one_of(base,{"C6","C8"})&&is(source.get("category"),"monster"))||is(action.get("mode"),"builtin");
        if(source_hand&&!effect&&at(own,"back").len()>=5)return false;
        if(base=="CQ"&&T(action.get("suit"))&&(is(action.get("target_zone"),"back")||named_nonmonster(action.get("name"))))return false;
    }
    std::set<std::string> visible;
    for(const auto& p:at(view,"players").list())for(const char* zone:{"hand","front","back","grave"})for(const auto& c:or_list(get(p,zone)))if(c.get("id").is_str()&&!T(c.get("hidden")))visible.insert(c["id"].str());
    Value target=action.get("target");bool hidden=T(action.get("name"))||T(action.get("blind"))||T(action.get("_blind"))||(target.is_str()&&!visible.count(target.str()));
    return hidden||legal_external(env.game,bot.player,action);
}

Value legacy_legal_choice(DuelEnv& env, Bot& bot, const Value& view, const Value& action) {
    const Value& own = item(at(view, "players"), bot.player);
    Value source;
    for (const char* zone : {"hand", "back", "front"}) {
        for (auto& c : or_list(get(own, zone))) if (c.get("id") == action.get("card")) { source = c; break; }
        if (T(source)) break;
    }
    if (!T(source)) return action;
    const std::string base = at(source, "base").str();
    if((!is(action.get("type"),"play")||!one_of(base,{"H4","D4","S2","C2"}))&&!public_legal(env,bot,view,action)){
        std::optional<Scored> best;
        for(const auto& candidate:bot.candidates(view,100)){
            if(candidate==action||!public_legal(env,bot,view,candidate))continue;
            try{double score=bot.assess(view,candidate);if(!best||score>best->score)best=Scored{score,candidate,"public legality"};}
            catch(const ValueError&){}catch(const TypeError&){}catch(const KeyError&){}
        }
        Value operation=view.get("operation");const char* fallback=(T(operation)?operation.get("actor"):Value())==Value(bot.player)?"end_operation":T(at(view,"stack"))?"pass":"end";
        Value result=best?best->action:Value(dict({{"type",fallback}}));
        Value& records=bot.memory["legality_repairs"];if(records.is_none())records=List{};
        records.list().push_back(Dict{{"reason","public legality under v1.12.0"},{"rejected",action},{"replacement",result}});return result;
    }
    if(!is(action.get("type"),"play"))return action;
    if (one_of(base, {"H4", "D4", "S2", "C2"})) {
        if (legal_external(env.game, bot.player, action)) return action;
        return replace(env, bot, view, action, [&](const Value& candidate) {
            bool visible = !candidate.get("target").is_none() && !T(candidate.get("name")) && !T(candidate.get("blind"));
            return visible && legal_external(env.game, bot.player, candidate);
        });
    }
    if (base != "DQ" && !(base == "D2" && is(action.get("mode"), "deck"))) return action;
    std::set<std::string> codes;
    for (auto& u : env.game.players[bot.player].z(DECK)) {
        if (base == "DQ") { int r = env.game.rank(u); if (r == 9 || r == 10) codes.insert(env.game.base(u)); }
        else { const std::string& b = env.game.base(u); if (b == "D6" || b == "D7" || b == "D8") codes.insert(b); }
    }
    Value result = action.get("result");
    if (result.is_str() && codes.count(result.str()) && (base == "DQ" || at(own, "front").len() < 3)) return action;
    if (base == "DQ") return replace(env, bot, view, action, [&](const Value& candidate) { Value r = candidate.get("result"); return r.is_str() && codes.count(r.str()) > 0; });
    return replace(env, bot, view, action, [&](const Value& candidate) { return legal_external(env.game, bot.player, candidate); });
}
}  // namespace

Value legacy_action(DuelEnv& env, Bot& bot, const Observation& obs) {
    const Value& view = obs.view; bot.observe(view);
    if (T(env.game.prompt)) return dict({{"type", "choose"}, {"prompt", at(env.game.prompt, "id")}, {"values", Value(bot.choose_prompt(view))}});
    Value key(List{at(view, "round"), at(view, "turn")});
    if (!(bot.turn_key == key)) { bot.turn_key = key; bot.turn_actions = 0; }
    if (bot.turn_actions >= 80 && !T(at(view, "stack")) && at(view, "turn") == Value(bot.player)) return dict({{"type", "end"}});
    auto choice = bot.select(env.game, view);
    if (!choice) return dict({{"type", env.game.stack.empty() ? "end" : "pass"}});
    return legacy_legal_choice(env, bot, view, choice->action);
}

void after_action(Bot& bot, const Value& action, bool rejected) {
    if (rejected) return;
    bot.memory.dict().set("decisions", at(bot.memory, "decisions").as_int() + 1);
    bot.last_action = action;
    if (!one_of(at(action, "type"), {"choose", "pass"})) bot.turn_actions++;
}

}  // namespace xz::hell
