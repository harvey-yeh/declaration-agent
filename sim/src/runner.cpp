#include "runner.hpp"
#include "state.hpp"
#include <chrono>
#include <omp.h>
#include "advice.hpp"

namespace xz {

// rollout.blind_named: the executed action names or randomly picks a card in a zone hidden from its actor.
// (Outside the anonymous namespace since 2026-11-17: the kill search's DuelEnv.advance applies the same fallback.)
bool blind_named(const Observation& obs, const Value& choice) {
    Value action = obs.context["phase"] == Value("plan") ? choice : obs.context.get("action");
    if (!action.truthy()) action = Dict{};
    Value who = action.get("target_player"), zone = action.get("target_zone");
    if (!(action.get("name").truthy() || action.get("blind").truthy())) return false;
    if (!(who == Value(0) || who == Value(1))) return false;
    if (!(zone == Value("hand") || zone == Value("grave") || zone == Value("back"))) return false;
    Value cards=obs.view["players"].list()[who.as_int()].get(zone.str());
    if(cards.is_none())return true;
    if(zone==Value("back"))for(const auto& c:cards.list())if(c.get("hidden").truthy())return true;
    return false;
}

namespace {
void fail(Slot& s, const std::exception& exc) {
    s.failure = exc.what();
    s.live = false;
    if (s.env) { s.env->truncated = true; s.env->error = std::string("cpp_exception: ") + exc.what(); }
}
}  // namespace

void Runner::start(const std::vector<GameSpec>& specs) {
    for (const auto& spec : specs)
        if (spec.hell && !hell_knowledge) throw std::invalid_argument("hell games need Runner.set_hell() first");
    size_t first = slots.size();
    slots.resize(first + specs.size());
    for (size_t k = 0; k < specs.size(); k++) slots[first + k].spec = specs[k];
    int n = static_cast<int>(specs.size());
#pragma omp parallel for schedule(dynamic) num_threads(threads)
    for (int k = 0; k < n; k++) {
        Slot& s = slots[first + k];
        auto t0 = std::chrono::steady_clock::now();
        try {
            s.env.reset(new DuelEnv(s.spec.seed, s.spec.hp, s.spec.seat, s.spec.max_decisions, 2000, s.spec.opponent_hp));
            s.env->game.realtime_reveal=!virtual_reveal;
            if (s.spec.hoard) s.hoard = hoard_state(s.spec.hoard);
            if (!s.spec.initial_state.is_none()) load_position(*s.env, s.spec.initial_state, s.spec.initial_memories);
            if (s.spec.hell) {
                // rollout.episode: Opponent('hell', ..., f'paired-seed-{seed}', player=1-seat, seed=seed*2+1-seat)
                auto clock = std::make_shared<hell::Clock>(); clock->step = hell_step;clock->wall=hell_wall;clock->cancel=cancelled;
                int other = 1 - s.spec.seat;
                s.hell.reset(new hell::Bot(*hell_knowledge, "paired-seed-" + std::to_string(s.spec.seed), other, s.spec.seed * 2 + other, hell_budget, clock));
            }
            s.live = s.env->observation(s.obs);
            if (s.spec.hell) advance_hell(s);
            advise(s);
        } catch (const std::exception& exc) { fail(s, exc); }
        s.seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    }
    collect_pending();
}

void Runner::advance_hell(Slot& s) {
    const int other = 1 - s.spec.seat;
    while (s.live && s.obs.actor == other) {
        if(cancelled->load(std::memory_order_relaxed)){s.env->truncated=true;s.env->error="stop_requested";s.live=false;break;}
        auto t0 = std::chrono::steady_clock::now();
        Value action = hell::legacy_action(*s.env, *s.hell, s.obs);
        if(cancelled->load(std::memory_order_relaxed)){s.env->truncated=true;s.env->error="stop_requested";s.live=false;break;}
        Observation next;
        bool live = s.env->external_step(other, action, next);
        bool rejected = !s.env->error.empty();
        if(rejected)s.env->trace.push_back(Dict{{"actor",other},{"type","rejected"},{"action",action},{"reason",s.env->error},{"policy","frozen_baseline"}});
        hell::after_action(*s.hell, action, rejected);
        s.hell_decisions += 1; s.hell_rejected += rejected;
        s.hell_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        s.obs = std::move(next);
        s.live = live;
    }
}

void Runner::collect_pending() {
    pending.clear();
    for (size_t k = 0; k < slots.size(); k++) if (slots[k].live) pending.push_back(static_cast<int>(k));
}

void Runner::advise(Slot& s) {
    s.avoid.clear(); s.recommend.clear(); s.offer.clear(); s.big = false; s.blocked.clear();
    // The hoarding habit of a versus opponent (never a learning actor): called once per decision, in order.
    if (s.spec.hoard && s.spec.versus && !s.spec.hell && s.live && s.env && s.obs.actor == 1 - s.spec.seat)
        s.blocked = hoard_blocked(s.env->game, s.obs, s.obs.actor, s.hoard);
    if (!advice || !s.live || !s.env || s.obs.actor < 0 || !s.learning(s.obs.actor)) { s.follow = false; return; }
    const Game& game = s.env->game;
    AdvicePre pre = advice_before(game, s.obs.actor, s.obs.view);
    s.big = pre.big;
    s.avoid = advice_avoid(game, s.obs, pre);
    s.recommend = advice_recommend(game, s.obs, pre, hold_bases);
    const int actor = s.obs.actor;
    const int64_t key = game.round * 2 + game.turn;
    if (s.turn_key[actor] != key) { s.turn_key[actor] = key; s.turn_offered[actor] = 0; }
    for (const auto& r : s.recommend) {
        const unsigned bit = 1u << r.second;
        if (!(offer_rules & bit)) continue;                            // a rule no longer tried (still recorded in Row::rule)
        const unsigned used = (per_turn_rules & bit) ? s.turn_offered[actor] : s.offered[actor];
        if (s.follow || !(used & bit)) s.offer.push_back(r);
    }
}

void Runner::act(const std::vector<int>& choices, const std::vector<float>& logps, const std::vector<float>& values,
                 const std::vector<int>& forced) {
    if (choices.size() != pending.size() || logps.size() != pending.size() || values.size() != pending.size())
        throw std::invalid_argument("act() needs one choice, logp and value per pending decision");
    if (!forced.empty() && forced.size() != pending.size()) throw std::invalid_argument("act(): forced needs one flag per pending decision");
    // A forced decision must pick one of the plays offered to it (checked before any game moves).
    for (size_t k = 0; k < forced.size(); k++) {
        if (!forced[k]) continue;
        const Slot& s = slots[pending[k]];
        bool offered_choice = false;
        for (const auto& o : s.offer) if (o.first == choices[k]) { offered_choice = true; break; }
        if (!offered_choice) throw std::invalid_argument("act(): a forced decision must choose an offered play");
    }
    int n = static_cast<int>(pending.size());
#pragma omp parallel for schedule(dynamic) num_threads(threads)
    for (int k = 0; k < n; k++) {
        Slot& s = slots[pending[k]];
        auto t0 = std::chrono::steady_clock::now();
        try {
            DuelEnv& env = *s.env;
            if(cancelled->load(std::memory_order_relaxed)){env.truncated=true;env.error="stop_requested";s.live=false;continue;}
            int actor = s.obs.actor, index = choices[k];
            if (index < 0 || index >= static_cast<int>(s.obs.options.size())) throw std::out_of_range("choice outside the legal candidates");
            const int was_forced = forced.empty() ? 0 : (forced[k] != 0);
            if(record_trace && s.learning(actor)){
                bool avoided=std::find(s.avoid.begin(),s.avoid.end(),index)!=s.avoid.end();
                Dict audit{{"phase",s.obs.context["phase"]},{"advice",!s.avoid.empty()},{"avoided",avoided}};
                if(s.obs.context["phase"]==Value("cost")){
                    List bases;for(const auto& option:s.obs.options){Value u=option.get("value");bases.push_back(u.is_str()&&env.game.has_card(u.str())?Value(env.game.base(u.str())):Value());}
                    audit.set("cost_bases",bases);audit.set("cost_choice",index);
                }
                s.decision_audit.emplace_back(audit);
            }
            // One guided-try draw per rule and game: the rules offered now are used up (a forced plan choice continues one).
            if (!s.follow)
                for (const auto& r : s.offer) {
                    const unsigned bit = 1u << r.second;
                    if (per_turn_rules & bit) s.turn_offered[actor] |= bit; else s.offered[actor] |= bit;
                }
            Row* row = nullptr;
            if (record_rows && s.learning(actor)) {
                s.rows[actor].emplace_back();
                row = &s.rows[actor].back();
                row->state = s.obs.state;
                row->actions = s.obs.actions;
                row->n_options = static_cast<int>(s.obs.options.size());
                row->choice = index;
                row->logp = logps[k];
                row->value = values[k];
                row->potential = env.potential(actor, s.spec.shaping);
                row->version = env.game.version;
                if (opponent_states) {
                    // The other player's own view now (as the cut-off bootstrap encodes an end position): only the
                    // learner's training-only critic reads it; the policy never sees the opponent's hidden cards.
                    const int other = 1 - actor;
                    Value view = env.game.snapshot(other);
                    view["known_materials"] = Value(env.memories[other].fusion_materials);
                    row->opp_state = encode_state(view, env.memories[other], Dict{});
                }
                if (advice) {
                    row->avoid = s.avoid;
                    row->recommend = s.recommend;
                    row->forced = was_forced;
                    row->big = s.big ? 1 : 0;
                    for (const auto& r : s.recommend) if (r.first == index) { row->rule = r.second; break; }
                }
            }
            size_t trace_start = env.trace.size();
            Value choice = s.obs.options[index];
            Observation before = std::move(s.obs);
            Observation next;
            bool live = env.step(index, before, next);
            // rollout.advance: a blind guess the rules refuse (hidden state) forfeits the decision, no retry.
            if (env.error.rfind("rejected_action", 0) == 0 && blind_named(before, choice)) {
                env.trace.back()["type"] = "guess_rejected";
                env.truncated = false;
                env.error.clear();
                Game& g = env.game;
                std::string fallback = !g.stack.empty() ? "pass"
                                     : (g.operation.truthy() && g.operation["actor"] == Value(actor)) ? "end_operation" : "end";
                live = env.external_step(actor, Dict{{"type", fallback}}, next);
                s.guess_rejected += 1;
            }
            if (row) {
                for (size_t t = trace_start; t < env.trace.size(); t++) {
                    const Value& c = env.trace[t];
                    if (c.get("actor") == Value(actor) && (c["type"] == Value("action") || c["type"] == Value("pass"))) { row->decision_steps = 1; break; }
                }
            }
            s.obs = std::move(next);
            s.live = live;
            // A forced root choice whose group still needs its plan: keep the try going at that plan decision.
            s.follow = was_forced && live && s.obs.actor == actor && s.obs.context.get("phase") == Value("plan");
            if (s.spec.hell) advance_hell(s);
            advise(s);
        } catch (const std::exception& exc) { fail(s, exc); }
        s.seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    }
    collect_pending();
}

int Runner::active() const {
    int n = 0;
    for (const auto& s : slots) n += s.live;
    return n;
}

void Runner::clear() {
    slots.clear();
    pending.clear();
}

}  // namespace xz
