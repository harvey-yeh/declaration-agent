// Python binding of the C++ engine (xz_engine): used by the differential tests and, later, the rollout backend.
#include <algorithm>
#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include "controls.hpp"
#include "decision.hpp"
#include "engine.hpp"
#include "hell.hpp"
#include "profile.hpp"
#include "runner.hpp"
#include "state.hpp"

namespace py = pybind11;
using namespace xz;
#include "rules_manifest.inc"

static py::object to_py(const Value& v) {
    switch (v.v.index()) {
        case 0: return py::none();
        case 1: return py::bool_(std::get<bool>(v.v));
        case 2: return py::int_(std::get<int64_t>(v.v));
        case 3: return py::float_(std::get<double>(v.v));
        case 4: return py::str(std::get<std::string>(v.v));
        case 5: {
            py::list out;
            for (const auto& x : std::get<List>(v.v)) out.append(to_py(x));
            return out;
        }
        default: {
            py::dict out;
            for (const auto& item : std::get<Dict>(v.v).items) out[py::str(item.first)] = to_py(item.second);
            return out;
        }
    }
}

static Value from_py(const py::handle& o) {
    if (o.is_none()) return Value();
    if (py::isinstance<py::bool_>(o)) return Value(o.cast<bool>());
    if (py::isinstance<py::int_>(o)) return Value(o.cast<long long>());
    if (py::isinstance<py::float_>(o)) return Value(o.cast<double>());
    if (py::isinstance<py::str>(o)) return Value(o.cast<std::string>());
    if (py::isinstance<py::dict>(o)) {
        Dict d;
        for (auto item : o.cast<py::dict>()) d.set(py::str(item.first).cast<std::string>(), from_py(item.second));
        return Value(std::move(d));
    }
    if (py::isinstance<py::list>(o) || py::isinstance<py::tuple>(o)) {
        List l;
        for (auto x : o) l.push_back(from_py(x));
        return Value(std::move(l));
    }
    throw py::type_error("unsupported value for the C++ engine");
}

// DuelEnv plus its latest observation (step() acts on the options it showed).
struct EnvHandle {
    DuelEnv env;
    Observation obs;
    bool live = false;
    EnvHandle(long long seed, int hp, int seat, int max_decisions, int max_engine_actions) : env(seed, hp, seat, max_decisions, max_engine_actions) {}
};

static py::object observation_to_py(const Observation& o) {
    py::array_t<float> state(o.state.size());
    std::copy(o.state.begin(), o.state.end(), state.mutable_data());
    py::array_t<float> actions({static_cast<py::ssize_t>(o.options.size()), static_cast<py::ssize_t>(ACTION_DIM)});
    std::copy(o.actions.begin(), o.actions.end(), actions.mutable_data());
    py::dict out;
    out["actor"] = o.actor;
    out["state"] = state;
    out["actions"] = actions;
    out["options"] = to_py(Value(o.options));
    out["context"] = to_py(o.context);
    return out;
}

PYBIND11_MODULE(xz_engine, m) {
    m.attr("RULES_VERSION")=PORTED_RULES_VERSION;
    py::dict rules_hashes;for(const auto& item:PORTED_RULES_HASHES)rules_hashes[item.first]=item.second;
    m.attr("RULES_HASHES")=rules_hashes;
    m.doc() = "C++ port of the Xuanzhan engine (engine.py + card_controls.py)";
    static py::exception<RuleError> rule_error(m, "RuleError", PyExc_ValueError);
    py::register_exception_translator([](std::exception_ptr p) {
        try { if (p) std::rethrow_exception(p); }
        catch (const RuleError& e) { rule_error(e.what()); }
        catch (const KeyError& e) { PyErr_SetString(PyExc_KeyError, e.what()); }
        catch (const TypeError& e) { PyErr_SetString(PyExc_TypeError, e.what()); }
        catch (const IndexError& e) { PyErr_SetString(PyExc_IndexError, e.what()); }
        catch (const ValueError& e) { PyErr_SetString(PyExc_ValueError, e.what()); }
    });
    py::class_<Game>(m, "Game")
        .def_readwrite("clock", &Game::clock)
        .def_readwrite("realtime_reveal", &Game::realtime_reveal)
        .def(py::init<long long>(), py::arg("seed") = 0)
        .def_static("from_state", [](py::object state) { return game_from_state(from_py(state)); })
        .def("state", [](const Game& g) { return to_py(game_state(g)); })
        .def("add_player", &Game::add_player)
        .def("set_hp", [](Game& g, int i, long long hp) { g.players.at(i).hp = hp; })
        .def("submit", [](Game& g, int i, py::object a) { g.submit(i, from_py(a)); })
        .def("transact", [](Game& g, int i, py::object a) { g.transact(i, from_py(a)); })
        .def("timer", [](Game& g, py::object now) { return now.is_none() ? g.timer() : g.timer(now.cast<double>()); }, py::arg("now") = py::none())
        .def("resolve_top", [](Game& g) {
            // DuelEnv's g.timer(top['deadline'] + .001) on this engine's own virtual deadline
            if (g.stack.empty()) return false;
            return g.timer(g.stack.back()["deadline"].as_float() + .001);
        })
        .def("snapshot", [](Game& g, int i) { return to_py(g.snapshot(i)); })
        .def("controls", [](const Game& g, int i, const std::string& uid, bool play_only) { return to_py(controls(g, i, uid, play_only)); },
             py::arg("i"), py::arg("uid"), py::arg("play_only") = false)
        .def("available", &Game::available)
        .def("card", [](const Game& g, const std::string& uid) { return to_py(g.card(uid)); })
        .def("clone", [](const Game& g) { return Game(g); })
        .def_property_readonly("winner", [](const Game& g) { return to_py(g.winner); })
        .def_property_readonly("turn", [](const Game& g) { return g.turn; })
        .def_property_readonly("round", [](const Game& g) { return g.round; })
        .def_property_readonly("version", [](const Game& g) { return g.version; })
        .def_property_readonly("prompt", [](const Game& g) { return to_py(g.prompt); })
        .def_property_readonly("operation", [](const Game& g) { return to_py(g.operation); })
        .def_property_readonly("stack", [](const Game& g) { py::list out; for (const auto& f : g.stack) out.append(to_py(f)); return out; })
        .def("zone", [](const Game& g, int i, const std::string& zone) { return g.players.at(i).z(zone_index(zone)); });
    m.def("profile", [] { py::dict out; auto& t = profile_totals(); for (int k = 0; k < P_COUNT; k++) out[PROFILE_NAMES[k]] = py::make_tuple(t.seconds[k], t.calls[k]); return out; });
    m.def("profile_reset", [] { profile_totals() = ProfileTotals{}; });
    m.attr("STATE_DIM") = STATE_DIM;
    m.attr("ACTION_DIM") = ACTION_DIM;
    py::class_<EnvHandle>(m, "DuelEnv")
        .def("use_virtual_reveal_time", [](EnvHandle& h) { h.env.game.realtime_reveal=false; })
        .def(py::init<long long, int, int, int, int>(), py::arg("seed"), py::arg("hp") = 10, py::arg("seat") = 0,
             py::arg("max_decisions") = 4000, py::arg("max_engine_actions") = 2000)
        .def_static("from_position", [](py::object state,py::object memories,long long seed,int seat,int max_decisions) {
            if (seat<0 || seat>1) throw py::value_error("Invalid learner seat");
            auto handle=std::make_unique<EnvHandle>(seed,10,seat,max_decisions,2000);
            load_position(handle->env,from_py(state),from_py(memories));return handle;
        },py::arg("state"),py::arg("memories"),py::arg("seed")=0,py::arg("seat")=0,py::arg("max_decisions")=4000)
        .def("position", [](const EnvHandle& h) { return to_py(Dict{{"world",game_state(h.env.game)},{"memories",memories_state(h.env.memories)}}); })
        .def("observation", [](EnvHandle& h) -> py::object {
            h.live = h.env.observation(h.obs);
            return h.live ? observation_to_py(h.obs) : py::none();
        })
        .def("step", [](EnvHandle& h, int index) -> py::object {
            if (!h.live) throw py::value_error("Episode is finished");
            Observation next;
            h.live = h.env.step(index, h.obs, next);
            h.obs = std::move(next);
            return h.live ? observation_to_py(h.obs) : py::none();
        })
        .def("external_step", [](EnvHandle& h, int actor, py::object action) -> py::object {
            Observation next;
            h.live = h.env.external_step(actor, from_py(action), next);
            h.obs = std::move(next);
            return h.live ? observation_to_py(h.obs) : py::none();
        })
        .def("potential", [](EnvHandle& h, int actor, double weight) { return h.env.potential(actor, weight); }, py::arg("actor"), py::arg("weight") = .05)
        .def("result", [](EnvHandle& h) { return to_py(h.env.result()); })
        .def("snapshot", [](EnvHandle& h, int i) { return to_py(h.env.game.snapshot(i)); })
        .def_property_readonly("trace", [](EnvHandle& h) { return to_py(Value(h.env.trace)); })
        .def_property_readonly("version", [](EnvHandle& h) { return h.env.game.version; })
        .def_property_readonly("done", [](EnvHandle& h) { return h.env.done(); })
        // ---- kill search (2026-11-17, sim/tools/kill_search.py): branch a game cheaply, step without building Python
        // observations, and fingerprint a position. Nothing here changes the rules or the training path.
        .def("clone", [](const EnvHandle& h) { return std::make_unique<EnvHandle>(h); })
        .def("advance", [](EnvHandle& h, int index) -> bool {
            // Runner::act's step: a blind guess the rules refuse because of hidden state forfeits the decision.
            if (!h.live) throw py::value_error("Episode is finished");
            if (index < 0 || index >= static_cast<int>(h.obs.options.size())) throw py::index_error("choice outside the legal candidates");
            DuelEnv& env = h.env;
            const int actor = h.obs.actor;
            Value choice = h.obs.options[index];
            Observation before = std::move(h.obs);
            Observation next;
            bool live = env.step(index, before, next);
            if (env.error.rfind("rejected_action", 0) == 0 && blind_named(before, choice)) {
                env.trace.back()["type"] = "guess_rejected";
                env.truncated = false;
                env.error.clear();
                Game& g = env.game;
                std::string fallback = !g.stack.empty() ? "pass"
                                     : (g.operation.truthy() && g.operation["actor"] == Value(actor)) ? "end_operation" : "end";
                live = env.external_step(actor, Dict{{"type", fallback}}, next);
            }
            h.obs = std::move(next);
            h.live = live;
            return live;
        })
        .def("current", [](const EnvHandle& h) -> py::object { return h.live ? observation_to_py(h.obs) : py::none(); })
        .def("features", [](const EnvHandle& h) -> py::object {
            // (state, actions) of the pending decision for a network, without converting the options to Python.
            if (!h.live) return py::none();
            py::array_t<float> state(h.obs.state.size());
            std::copy(h.obs.state.begin(), h.obs.state.end(), state.mutable_data());
            py::array_t<float> actions({static_cast<py::ssize_t>(h.obs.options.size()), static_cast<py::ssize_t>(ACTION_DIM)});
            std::copy(h.obs.actions.begin(), h.obs.actions.end(), actions.mutable_data());
            return py::make_tuple(state, actions);
        })
        .def("option", [](const EnvHandle& h, int i) { return to_py(h.obs.options.at(i)); })
        .def("option_types", [](const EnvHandle& h) {
            std::vector<std::string> out;
            if (h.live) for (const auto& o : h.obs.options) { Value t = o.get("type"); out.push_back(t.is_str() ? t.str() : std::string()); }
            return out;
        })
        .def("base", [](const EnvHandle& h, const std::string& uid) -> py::object {
            return h.env.game.has_card(uid) ? py::object(py::str(h.env.game.base(uid))) : py::object(py::none());
        })
        .def("prompt", [](const EnvHandle& h) { return to_py(h.env.game.prompt); })
        .def("clear_trace", [](EnvHandle& h) { h.env.trace.clear(); })
        .def("key", [](const EnvHandle& h) {
            // Everything that decides what can still happen: the game state without its text log and action counter,
            // the pending hierarchical choice, and the responses declined at this exact game version. Public memories
            // and the networks' memories are not part of it (the search merges such positions on purpose).
            Value s = game_state(h.env.game);
            s.dict().pop("log");
            s.dict().pop("version");
            List declined;
            for (const auto& d : h.env.declined)
                if (std::get<0>(d) == h.env.game.version) declined.push_back(List{Value(std::get<1>(d)), Value(static_cast<int64_t>(std::get<2>(d)))});
            Value k(Dict{{"g", s}, {"pending", h.env.pending}, {"declined", Value(std::move(declined))}});
            return static_cast<unsigned long long>(std::hash<std::string>{}(hell::json_key(k)));
        })
        .def_property_readonly("live", [](const EnvHandle& h) { return h.live; })
        .def_property_readonly("actor", [](const EnvHandle& h) { return h.live ? h.obs.actor : -1; })
        .def_property_readonly("n_options", [](const EnvHandle& h) { return h.live ? static_cast<int>(h.obs.options.size()) : 0; })
        .def_property_readonly("phase", [](const EnvHandle& h) { return h.live ? to_py(h.obs.context.get("phase")) : py::object(py::none()); })
        .def_property_readonly("turn", [](const EnvHandle& h) { return h.env.game.turn; })
        .def_property_readonly("round", [](const EnvHandle& h) { return h.env.game.round; })
        .def_property_readonly("winner", [](const EnvHandle& h) { return to_py(h.env.game.winner); })
        .def_property_readonly("hp", [](const EnvHandle& h) { return py::make_tuple(h.env.game.players[0].hp, h.env.game.players[1].hp); });

    py::class_<Runner>(m, "Runner")
        .def(py::init<int>(), py::arg("threads") = 8)
        .def_readwrite("threads", &Runner::threads)
        .def_readwrite("opponent_states", &Runner::opponent_states)
        .def_readwrite("record_trace", &Runner::record_trace)
        .def_readwrite("record_rows", &Runner::record_rows)
        .def_readwrite("virtual_reveal", &Runner::virtual_reveal)
        .def("cancel", &Runner::cancel)
        .def_readwrite("advice", &Runner::advice)
        .def_readwrite("offer_rules", &Runner::offer_rules)
        .def_readwrite("per_turn_rules", &Runner::per_turn_rules)
        .def_readwrite("hold_bases", &Runner::hold_bases)
        .def("start_positions", [](Runner& r,py::list positions,std::vector<long long> seeds,std::vector<int> seats,
                                   bool hell,bool versus,double shaping,int max_decisions) {
            if (positions.size()!=seeds.size() || seeds.size()!=seats.size()) throw py::value_error("Position count mismatch");
            std::vector<GameSpec> specs;
            for (size_t k=0;k<seeds.size();++k) {
                if (seats[k]<0 || seats[k]>1) throw py::value_error("Invalid learner seat");
                Value p=from_py(positions[k]);GameSpec spec;spec.seed=seeds[k];spec.seat=seats[k];spec.hell=hell;spec.versus=versus;
                if (p.has("actor") && p["actor"]!=Value(seats[k])) throw py::value_error("Midgame learner must keep its recorded seat");
                spec.shaping=shaping;spec.max_decisions=max_decisions;spec.initial_state=p["world"];spec.initial_memories=p["memories"];
                // Validate inputs before adding any slots; failed imports cannot partially launch a batch.
                game_from_state(spec.initial_state);memories_from_state(spec.initial_memories);specs.push_back(std::move(spec));
            }
            py::gil_scoped_release release;r.start(specs);
        },py::arg("positions"),py::arg("seeds"),py::arg("seats"),py::arg("hell")=false,py::arg("versus")=true,
           py::arg("shaping")=.05,py::arg("max_decisions")=4000)
        .def("start", [](Runner& r, std::vector<long long> seeds, std::vector<int> hps, std::vector<int> seats, std::vector<bool> versus,
                         double shaping, int max_decisions, std::vector<bool> hell, std::vector<int> opponent_hps, std::vector<int> hoard) {
            std::vector<GameSpec> specs(seeds.size());
            for (size_t k = 0; k < seeds.size(); k++) {
                specs[k] = GameSpec{seeds[k], hps.at(k), seats.at(k), versus.at(k), shaping, max_decisions, hell.empty() ? false : static_cast<bool>(hell.at(k)),
                                    opponent_hps.empty() ? 10 : opponent_hps.at(k)};
                // The opponent's hoarding habit (versus games only; rl_duel/hoarder.py): 0 off, 1..6 its thresholds.
                const int code = hoard.empty() ? 0 : hoard.at(k);
                if (code < 0 || code > 6) throw py::value_error("hoard: 0 (off) or a habit code 1..6");
                if (code && (!specs[k].versus || specs[k].hell)) throw py::value_error("hoard: versus games only");
                specs[k].hoard = code;
            }
            py::gil_scoped_release release;
            r.start(specs);
        }, py::arg("seeds"), py::arg("hps"), py::arg("seats"), py::arg("versus"), py::arg("shaping") = .05, py::arg("max_decisions") = 4000,
           py::arg("hell") = std::vector<bool>{}, py::arg("opponent_hps") = std::vector<int>{}, py::arg("hoard") = std::vector<int>{})
        .def("set_hell", [](Runner& r, py::object knowledge, double budget, double step, const std::string& clock) {
            if(clock!="virtual" && clock!="wall")throw py::value_error("clock must be virtual or wall");
            r.hell_knowledge = std::make_shared<const hell::Knowledge>(hell::knowledge_from(from_py(knowledge)));
            r.hell_budget = budget; r.hell_step = step;
            r.hell_wall=clock=="wall";
        }, py::arg("knowledge"), py::arg("budget") = .5, py::arg("step") = .00089, py::arg("clock")="virtual")
        .def("batch", [](Runner& r) {
            // Pending decisions as network inputs: states (B, STATE_DIM), candidates (M, ACTION_DIM) grouped by counts.
            size_t b = r.pending.size(), m = 0;
            for (int k : r.pending) m += r.slots[k].obs.options.size();
            py::array_t<float> states({static_cast<py::ssize_t>(b), static_cast<py::ssize_t>(STATE_DIM)});
            py::array_t<float> actions({static_cast<py::ssize_t>(m), static_cast<py::ssize_t>(ACTION_DIM)});
            py::array_t<int> counts(b), networks(b), slots(b), actors(b);
            py::array_t<long long> seeds(b);   // the game's seed: stable across collect() (slot ids are not); keys the recurrent memory (2026-11-13)
            float* sp = states.mutable_data(); float* ap = actions.mutable_data();
            int* cp = counts.mutable_data(); int* np_ = networks.mutable_data(); int* slp = slots.mutable_data(); int* acp = actors.mutable_data();
            long long* sdp = seeds.mutable_data();
            for (size_t n = 0; n < b; n++) {
                const Slot& s = r.slots[r.pending[n]];
                std::copy(s.obs.state.begin(), s.obs.state.end(), sp + n * STATE_DIM);
                std::copy(s.obs.actions.begin(), s.obs.actions.end(), ap);
                ap += s.obs.actions.size();
                cp[n] = static_cast<int>(s.obs.options.size());
                np_[n] = s.network(s.obs.actor);
                slp[n] = r.pending[n];
                acp[n] = s.obs.actor;
                sdp[n] = s.spec.seed;
            }
            py::dict out;
            out["states"] = states; out["actions"] = actions; out["counts"] = counts; out["networks"] = networks;
            out["slots"] = slots; out["actors"] = actors; out["seeds"] = seeds;
            {
                // Options a hoarding opponent's habit rules out at each decision (GameSpec::hoard), grouped by blocked_counts.
                size_t total = 0;
                for (int k : r.pending) total += r.slots[k].blocked.size();
                py::array_t<int> blocked_counts(b), blocked_index(total);
                size_t at = 0;
                for (size_t n = 0; n < b; n++) {
                    const Slot& s = r.slots[r.pending[n]];
                    blocked_counts.mutable_data()[n] = static_cast<int>(s.blocked.size());
                    for (int x : s.blocked) blocked_index.mutable_data()[at++] = x;
                }
                out["blocked_counts"] = blocked_counts; out["blocked_index"] = blocked_index;
            }
            if (r.advice) {
                // Guided tries (Runner.advice): the recommended options offered at each decision (option index and rule,
                // grouped by recommend_counts) and whether the decision continues a forced try (follow).
                size_t total = 0;
                for (int k : r.pending) total += r.slots[k].offer.size();
                py::array_t<int> offer_counts(b), follow(b), offer_index(total), offer_rule(total);
                py::array_t<long long> turn_keys(b);   // round * 2 + turn of each decision (tests of the per-turn draws)
                size_t at = 0;
                for (size_t n = 0; n < b; n++) {
                    const Slot& s = r.slots[r.pending[n]];
                    offer_counts.mutable_data()[n] = static_cast<int>(s.offer.size());
                    follow.mutable_data()[n] = s.follow ? 1 : 0;
                    turn_keys.mutable_data()[n] = s.env ? s.env->game.round * 2 + s.env->game.turn : -1;
                    for (const auto& o : s.offer) { offer_index.mutable_data()[at] = o.first; offer_rule.mutable_data()[at] = o.second; at++; }
                }
                out["recommend_counts"] = offer_counts; out["recommend_index"] = offer_index; out["recommend_rule"] = offer_rule;
                out["follow"] = follow; out["turn_keys"] = turn_keys;
            }
            return out;
        })
        .def("act", [](Runner& r, std::vector<int> choices, std::vector<float> logps, std::vector<float> values, std::vector<int> forced) {
            py::gil_scoped_release release;
            r.act(choices, logps, values, forced);
        }, py::arg("choices"), py::arg("logps"), py::arg("values"), py::arg("forced") = std::vector<int>{})
        .def("active", &Runner::active)
        .def("clear", &Runner::clear)
        .def("collect", [](Runner& r) {
            // Finished games with each learning seat's rows (rollout.episode fields before rewards/advantages).
            py::list out;
            for (size_t k = 0; k < r.slots.size(); k++) {
                Slot& s = r.slots[k];
                if (s.live || s.collected) continue;
                s.collected = true;
                DuelEnv& env = *s.env;
                py::dict game;
                game["slot"] = k;
                game["result"] = to_py(env.result());
                game["seconds"] = s.seconds;
                game["guess_rejected"] = s.guess_rejected;
                game["failure"] = s.failure;
                game["final_version"] = env.game.version;
                game["versus"] = s.spec.versus;
                game["hoard"] = s.spec.hoard;
                game["hell"] = s.spec.hell;
                game["hell_decisions"] = s.hell_decisions;
                game["hell_rejected"] = s.hell_rejected;
                game["hell_seconds"] = s.hell_seconds;
                if (r.record_trace || !s.failure.empty() || !env.error.empty()) {
                    game["trace"] = to_py(Value(env.trace));
                    game["decision_audit"] = to_py(Value(s.decision_audit));
                    game["final_state"] = to_py(game_state(env.game));
                    game["failure_observation"] = to_py(Dict{{"actor",s.obs.actor},{"context",s.obs.context},{"options",s.obs.options}});
                }
                py::dict seats;
                for (int actor : {0, 1}) {
                    if (!s.learning(actor)) continue;
                    auto& rows = s.rows[actor];
                    size_t n = rows.size(), m = 0;
                    for (const auto& row : rows) m += row.n_options;
                    py::array_t<float> states({static_cast<py::ssize_t>(n), static_cast<py::ssize_t>(STATE_DIM)});
                    py::array_t<float> actions({static_cast<py::ssize_t>(m), static_cast<py::ssize_t>(ACTION_DIM)});
                    py::array_t<int> counts(n), choices(n), versions(n), steps(n);
                    py::array_t<float> logps(n), values(n);
                    py::array_t<double> potentials(n);
                    float* ap = actions.mutable_data();
                    for (size_t j = 0; j < n; j++) {
                        const Row& row = rows[j];
                        std::copy(row.state.begin(), row.state.end(), states.mutable_data() + j * STATE_DIM);
                        std::copy(row.actions.begin(), row.actions.end(), ap);
                        ap += row.actions.size();
                        counts.mutable_data()[j] = row.n_options; choices.mutable_data()[j] = row.choice;
                        versions.mutable_data()[j] = static_cast<int>(row.version); steps.mutable_data()[j] = row.decision_steps;
                        logps.mutable_data()[j] = row.logp; values.mutable_data()[j] = row.value; potentials.mutable_data()[j] = row.potential;
                    }
                    py::dict seat;
                    seat["states"] = states; seat["actions"] = actions; seat["counts"] = counts; seat["choices"] = choices;
                    seat["versions"] = versions; seat["decision_steps"] = steps; seat["logps"] = logps; seat["values"] = values;
                    seat["potentials"] = potentials;
                    // Training-only critic input (Runner.opponent_states): present only if every row has it.
                    bool opponent = n > 0 && std::all_of(rows.begin(), rows.end(), [](const Row& row) { return row.opp_state.size() == STATE_DIM; });
                    if (opponent) {
                        py::array_t<float> opp_states({static_cast<py::ssize_t>(n), static_cast<py::ssize_t>(STATE_DIM)});
                        for (size_t j = 0; j < n; j++) std::copy(rows[j].opp_state.begin(), rows[j].opp_state.end(), opp_states.mutable_data() + j * STATE_DIM);
                        seat["opp_states"] = opp_states;
                    }
                    if (r.advice) {
                        // Player tips per row (Runner.advice): avoided options (flat, grouped by avoid_counts), every
                        // recommended option with its rule (grouped by recommend_counts), forced tries, chosen rule.
                        size_t n_avoid = 0, n_rec = 0;
                        for (const auto& row : rows) { n_avoid += row.avoid.size(); n_rec += row.recommend.size(); }
                        py::array_t<int> avoid_counts(n), avoid(n_avoid), rec_counts(n), rec_index(n_rec), rec_rule(n_rec), forced(n), rules(n), big(n);
                        size_t a = 0, c = 0;
                        for (size_t j = 0; j < n; j++) {
                            const Row& row = rows[j];
                            avoid_counts.mutable_data()[j] = static_cast<int>(row.avoid.size());
                            for (int x : row.avoid) avoid.mutable_data()[a++] = x;
                            rec_counts.mutable_data()[j] = static_cast<int>(row.recommend.size());
                            for (const auto& rr : row.recommend) { rec_index.mutable_data()[c] = rr.first; rec_rule.mutable_data()[c] = rr.second; c++; }
                            forced.mutable_data()[j] = row.forced; rules.mutable_data()[j] = row.rule; big.mutable_data()[j] = row.big;
                        }
                        seat["avoid_counts"] = avoid_counts; seat["avoid"] = avoid; seat["recommend_counts"] = rec_counts;
                        seat["recommend_index"] = rec_index; seat["recommend_rule"] = rec_rule; seat["forced"] = forced; seat["rules"] = rules;
                        seat["big"] = big;
                    }
                    if (env.game.winner.is_none()) {
                        // Cut-off game: rollout bootstraps from the network's value of the end position.
                        Value view = env.game.snapshot(actor);
                        view["known_materials"] = Value(env.memories[actor].fusion_materials);
                        Floats end = encode_state(view, env.memories[actor], Dict{});
                        py::array_t<float> end_state(end.size());
                        std::copy(end.begin(), end.end(), end_state.mutable_data());
                        seat["end_state"] = end_state;
                        seat["end_potential"] = env.potential(actor, s.spec.shaping);
                    }
                    rows.clear();
                    rows.shrink_to_fit();
                    seats[py::int_(actor)] = seat;
                }
                game["seats"] = seats;
                out.append(game);
            }
            // A long-lived runner (asynchronous trainer, 2026-11-07) keeps launching games: drop the slots just
            // collected so memory and the per-step slot scans stay bounded. Slot ids of earlier batches change;
            // pending is rebuilt, so call collect() only between act() and the next batch(), never in between.
            if (out.size()) {
                r.slots.erase(std::remove_if(r.slots.begin(), r.slots.end(), [](const Slot& s) { return !s.live && s.collected; }),
                              r.slots.end());
                r.collect_pending();
            }
            return out;
        })
        .def("size", [](const Runner& r) { return r.slots.size(); });

    // The old Hell port (hell.hpp), for the parity tests against hell/reference.py.
    struct HellHandle {
        std::shared_ptr<hell::Clock> clock;
        hell::Bot bot;
        HellHandle(py::object knowledge, const std::string& match_id, int player, long long seed, double budget, double step)
            : clock(std::make_shared<hell::Clock>()), bot(hell::knowledge_from(from_py(knowledge)), match_id, player, seed, budget, clock) { clock->step = step; }
    };
    py::class_<HellHandle>(m, "HellBot")
        .def(py::init<py::object, const std::string&, int, long long, double, double>(), py::arg("knowledge"), py::arg("match_id"), py::arg("player"),
             py::arg("seed"), py::arg("budget"), py::arg("step") = .00089)
        .def("value", [](HellHandle& h, py::object c) { return h.bot.value(from_py(c)); })
        .def("observe", [](HellHandle& h, py::object v) { h.bot.observe(from_py(v)); })
        .def("cost_cards", [](HellHandle& h, py::object p, py::object source, long long n) { return to_py(Value(h.bot.cost_cards(from_py(p), from_py(source), n))); })
        .def("candidates", [](HellHandle& h, py::object v, long long limit) { return to_py(Value(h.bot.candidates(from_py(v), limit))); }, py::arg("v"), py::arg("limit") = 120)
        .def("project", [](HellHandle& h, py::object v, py::object a) { return to_py(h.bot.project(from_py(v), from_py(a))); })
        .def("position", [](HellHandle& h, py::object v) { return h.bot.position(from_py(v)); })
        .def("assess", [](HellHandle& h, py::object v, py::object a) { return h.bot.assess(from_py(v), from_py(a)); })
        .def("choose_prompt", [](HellHandle& h, py::object v) { return to_py(Value(h.bot.choose_prompt(from_py(v)))); })
        .def("act", [](HellHandle& h, EnvHandle& env) { return to_py(hell::legacy_action(env.env, h.bot, env.obs)); })
        .def("after", [](HellHandle& h, py::object action, bool rejected) { hell::after_action(h.bot, from_py(action), rejected); })
        .def_property("memory", [](HellHandle& h) { return to_py(h.bot.memory); }, [](HellHandle& h, py::object m) { h.bot.memory = from_py(m); })
        .def_property_readonly("search_stats", [](HellHandle& h) { return to_py(h.bot.search_stats); })
        .def_property_readonly("turn_actions", [](HellHandle& h) { return h.bot.turn_actions; })
        .def_property_readonly("ticks", [](HellHandle& h) { return h.clock->ticks; });
    m.def("hell_reserve_value", [](py::object v, long long player) { return hell::reserve_value(from_py(v), player); });
    m.def("hell_view_key", [](py::object v) { return hell::view_key(from_py(v)); });
    m.def("hell_action_token", [](py::object v, py::object a) { return to_py(hell::action_token(from_py(v), from_py(a))); });
    m.def("hell_action_adjustment", [](py::object v, py::object a) { return hell::action_adjustment(from_py(v), from_py(a)); });
    m.def("hell_commitment", [](py::object p, py::object c) { return hell::commitment(from_py(p), from_py(c)); });
    m.def("hell_purposeful_stash", [](py::object p, py::object c) { return hell::purposeful_stash(from_py(p), from_py(c)); });
}
