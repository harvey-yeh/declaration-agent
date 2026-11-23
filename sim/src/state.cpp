#include "state.hpp"
#include <cmath>
#include <set>

namespace xz {
namespace {
void require(bool ok,const char* what) { if (!ok) throw std::invalid_argument(what); }
std::vector<std::string> ids(const Value& x) {
    std::vector<std::string> out; for (const auto& v:x.list()) out.push_back(v.str()); return out;
}
Floats floats(const Value& x,size_t size) {
    require(x.is_list() && x.len()==size,"Invalid public-memory vector size");
    Floats out;out.reserve(size);
    for (const auto& v:x.list()) { double n=v.as_float();require(std::isfinite(n),"Non-finite public memory");out.push_back(static_cast<float>(n)); }
    return out;
}
Value numbers(const Floats& x) { List out;for (float v:x) out.emplace_back(static_cast<double>(v));return out; }
}

Game game_from_state(const Value& s) {
    require(s.is_dict(),"Position must be a dictionary");
    require(s["players"].is_list() && s["players"].len()==2,"Midgame needs two players");
    require(s["cards"].is_dict(),"Position has no card dictionary");
    Game g(0);std::set<std::string> located;
    for (const auto& entry:s["cards"].dict().items) {
        const auto& c=entry.second;require(c["id"]==Value(entry.first),"Card id/key mismatch");
        require(c["owner"].as_int()>=0 && c["owner"].as_int()<2,"Invalid card owner");
        g.card_pos[entry.first]=g.cards.size();g.cards.emplace_back(entry.first,c);
    }
    for (const auto& person:s["players"].list()) {
        Player p;p.name=person["name"].str();p.token=person["token"].str();p.hp=person["hp"].as_int();
        p.normal=person["normal"].truthy();p.mirror=person["mirror"].truthy();
        p.damage=person["damage"].as_int();p.turns=person["turns"].as_int();
        for (int z=0;z<NZONES;++z) {
            p.zones[z]=ids(person[ZONE_NAMES[z]]);
            for (const auto& u:p.zones[z]) {
                require(g.has_card(u),"Unknown card in zone");require(located.insert(u).second,"Card appears in multiple zones");
            }
        }
        g.players.push_back(std::move(p));
    }
    require(located.size()==g.cards.size(),"Position has unlocated cards");
    g.turn=static_cast<int>(s["turn"].as_int());require(g.turn==0 || g.turn==1,"Invalid turn owner");
    g.round=s["round"].as_int();require(g.round>=0,"Invalid round");g.winner=s["winner"];
    for (const auto& f:s["stack"].list()) g.stack.push_back(f);
    g.effects=s["effects"].list();
    for (const auto& v:s["log"].list()) g.log.push_back(v.str());
    require(s["history"].len()==2 && s["last"].len()==2,"Invalid spell history");
    for (int i=0;i<2;++i) { g.history[i]=s["history"].list()[i].list();g.last[i]=s["last"].list()[i].list(); }
    g.prompt=s["prompt"];g.seq=s["seq"].as_int();g.serial=s["serial"].as_int();
    g.started=s["started"].truthy();g.window_seconds=s["window_seconds"].as_float();
    require(std::isfinite(g.window_seconds) && g.window_seconds>=0,"Invalid response window");
    g.revealed=s["revealed"].truthy();g.version=s["version"].as_int();g.audit=s["audit"].list();g.operation=s["operation"];
    g.resolving_immediate=s.get("resolving_immediate").truthy();g.resolving_lineage=s.get_list("resolving_lineage");
    require(s["action_notices"].len()==2,"Invalid action notices");
    for (int i=0;i<2;++i) g.action_notices[i]=s["action_notices"].list()[i];
    const auto& rng=s["random_state"];
    require(rng.is_list() && rng.len()==3 && rng.list()[0]==Value(3) && rng.list()[2].is_none(),"Unsupported Python RNG state");
    std::vector<uint64_t> words;
    for (const auto& v:rng.list()[1].list()) { auto n=v.as_int();require(n>=0,"Invalid MT word");words.push_back(static_cast<uint64_t>(n)); }
    g.rng.set_state_words(words);
    return g;
}

Value game_state(const Game& g) {
    Dict cards;for (const auto& entry:g.cards) cards.set(entry.first,entry.second);
    List players;
    for (const auto& p:g.players) {
        Dict v{{"name",p.name},{"token",p.token},{"hp",p.hp},{"normal",p.normal},{"mirror",p.mirror},{"damage",p.damage},{"turns",p.turns}};
        for (int z=0;z<NZONES;++z) { List zone;for (const auto& u:p.zones[z])zone.emplace_back(u);v.set(ZONE_NAMES[z],zone); }
        players.emplace_back(v);
    }
    List stack;for (const auto& f:g.stack)stack.push_back(f);
    List log;for (const auto& v:g.log)log.emplace_back(v);
    List words;for (auto v:g.rng.state_words())words.emplace_back(static_cast<long long>(v));
    return Dict{{"cards",cards},{"players",players},{"turn",g.turn},{"round",g.round},{"winner",g.winner},
        {"stack",stack},{"effects",g.effects},{"log",log},{"history",List{g.history[0],g.history[1]}},{"last",List{g.last[0],g.last[1]}},
        {"prompt",g.prompt},{"seq",g.seq},{"serial",g.serial},{"started",g.started},{"window_seconds",g.window_seconds},
        {"revealed",g.revealed},{"version",g.version},{"audit",g.audit},{"operation",g.operation},
        {"action_notices",List{g.action_notices[0],g.action_notices[1]}},{"random_state",List{3,words,Value()}},
        {"resolving_immediate",g.resolving_immediate},{"resolving_lineage",g.resolving_lineage}};
}

std::array<PublicMemory,2> memories_from_state(const Value& state) {
    require(state.is_list() && state.len()==2,"Need each player's public memory");
    std::array<PublicMemory,2> out;
    for (int i=0;i<2;++i) {
        const auto& s=state.list()[i];auto& m=out[i];m.seen=s["seen"].dict();m.version=s["version"];
        require(s["history"].len()<=HISTORY,"Too much public history");
        for (const auto& v:s["history"].list())m.history.push_back(floats(v,FRAME_DIM+6));
        if (!s["previous"].is_none())m.previous=floats(s["previous"],6);
        m.fusion_materials=s["fusion_materials"].dict();m.pending_fusion=s["pending_fusion"];
        for (const auto& v:s["previous_front"].list())m.previous_front.insert(v.str());
    }
    return out;
}

Value memories_state(const std::array<PublicMemory,2>& memories) {
    List out;
    for (const auto& m:memories) {
        List history;for (const auto& v:m.history)history.push_back(numbers(v));
        List front;for (const auto& u:m.previous_front)front.emplace_back(u);
        out.emplace_back(Dict{{"seen",m.seen},{"version",m.version},{"history",history},
            {"previous",m.previous.empty()?Value():numbers(m.previous)},{"fusion_materials",m.fusion_materials},
            {"pending_fusion",m.pending_fusion},{"previous_front",front}});
    }
    return out;
}

void load_position(DuelEnv& env,const Value& state,const Value& memories) {
    auto game=game_from_state(state);auto public_memory=memories_from_state(memories);
    game.realtime_reveal=env.game.realtime_reveal;
    env.game=std::move(game);env.memories=std::move(public_memory);
    env.start_hp=static_cast<int>(env.game.players[env.seat].hp);env.opponent_start_hp=static_cast<int>(env.game.players[1-env.seat].hp);
    env.pending=Value();env.declined.clear();env.cache.clear();env.decisions=0;env.engine_actions=0;
    env.truncated=false;env.error.clear();env.trace.clear();
}
}
