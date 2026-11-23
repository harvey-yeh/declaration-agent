// Line-by-line port of engine.py (authoritative 1v1 engine) on the dynamic Value type.
// Wall-clock time is a virtual clock (clock_), fixed unless set: frames armed with a zero window
// resolve on the next timer() exactly like Python's time.time() >= deadline.
#pragma once
#include <array>
#include <chrono>
#include <deque>
#include <list>
#include <optional>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>
#include "cards.hpp"
#include "pyrandom.hpp"
#include "value.hpp"

namespace xz {

struct RuleError : std::runtime_error { using std::runtime_error::runtime_error; };
// Thrown by a read-only validation probe at the first step that would change the game (controls then copies).
struct NeedsProbe : std::runtime_error { NeedsProbe() : std::runtime_error("probe needs a private copy") {} };
inline void need(bool ok, const char* text) { if (!ok) throw RuleError(text); }
inline void need(bool ok, const std::string& text) { if (!ok) throw RuleError(text); }

enum Zone { DECK, HAND, GRAVE, FRONT, BACK, RESERVE, EXILE, STAGING, NZONES };
extern const char* ZONE_NAMES[NZONES];
int zone_index(const std::string& name);  // -1 if unknown

struct Player {
    std::string name, token;
    int64_t hp = 10;
    std::array<std::vector<std::string>, NZONES> zones;
    bool normal = false, mirror = false;
    int64_t damage = 0, turns = 0;
    std::vector<std::string>& z(int zone) { return zones[zone]; }
    const std::vector<std::string>& z(int zone) const { return zones[zone]; }
};

struct Where { int owner = -1; int zone = -1; explicit operator bool() const { return zone >= 0; } };

class Game {
public:
    explicit Game(long long seed = 0);

    // --- state (public: card_controls and the decision layer read it like Python attributes)
    std::deque<std::pair<std::string, Value>> cards;      // insertion ordered, stable references
    std::unordered_map<std::string, size_t> card_pos;
    std::vector<Player> players;
    int turn = 0;
    int64_t round = 0;
    Value winner;                                           // None, 0/1 or "draw"
    std::list<Value> stack;                                 // frames (dicts); stable references
    List effects;
    std::vector<std::string> log;
    std::array<List, 2> history, last;
    Value prompt;                                           // None or dict
    int64_t seq = 0, serial = 0;
    bool started = false;
    PyRandom rng;
    double window_seconds = 5;
    bool revealed = false;
    int64_t version = 0;
    List audit;
    Value operation;                                        // None or dict
    std::array<Value, 2> action_notices;
    List resolving_lineage;
    bool resolving_immediate = false;
    double resolving_speed = 2;
    double clock = 0;                                       // virtual time.time()
    bool realtime_reveal = false;                           // bounded public grave view in training environments
    double reveal_time() const { return realtime_reveal ? std::chrono::duration<double>(std::chrono::system_clock::now().time_since_epoch()).count() : clock; }
    bool probe_readonly = false;                            // validation on the live game: throw NeedsProbe before any change

    // --- engine.py API
    std::string uid(const std::string& prefix = "e");
    std::string add_card(int owner, const std::string& code, bool virtual_ = false, Dict extra = {});
    void add_player(const std::string& name, const std::string& token);
    Where locate(const std::string& uid) const;
    bool has_card(const std::string& uid) const { return card_pos.count(uid) > 0; }
    Value& card(const std::string& uid);
    const Value& card(const std::string& uid) const;
    Props prop(const std::string& uid) const;
    std::string cat(const std::string& uid) const { return prop(uid).category; }
    int rank(const std::string& uid) const { return prop(uid).rank; }
    const std::string& base(const std::string& uid) const;
    void ensure_fusion_catalog();
    bool is_monster(const std::string& uid) const { return cat(uid) == "monster"; }
    void say(const std::string& text) { log.push_back(text); }
    std::vector<std::string>& own(int i, int zone) { return players[i].zones[zone]; }
    const std::vector<std::string>& own(int i, int zone) const { return players[i].zones[zone]; }
    bool source_live(const std::string& uid) const;
    std::vector<std::string> domains(int against) const;
    bool locked(int i, const std::string& uid) const;
    bool fusion_kind(const std::string& uid) const;
    bool ritual_kind(const std::string& uid) const;
    std::string tribe_abilities(const std::string& uid) const;   // set of suit letters
    bool loyal(const std::string& uid) const;
    int64_t attack(const std::string& uid) const;
    int64_t bonus(int i) const;
    List mirror_history(int i) const;
    void spell_result(const Value& frame, bool success);
    bool blocked(int i) const;
    bool shielded(int i) const;

    void move(const std::string& uid, int i, int zone);
    void kill_now(const std::string& uid);
    void destroy(const std::string& uid, bool nonphysical = true);
    void pay_hp(int i, int64_t n);
    void check_hp();
    std::vector<std::string> raw_draw(int i, int64_t n);
    List raw_batch(const List& counts);
    Value* push(const std::string& kind, int actor, double speed, Dict data = {});
    void arm();
    List effect_references(const Value& f, int viewer) const;  // viewer -1 == None
    Value* draw_event(int i, int64_t n, const std::string& reason = "抽牌", Dict data = {});
    void added(int i, const std::vector<std::string>& cards, Dict data = {});
    List options(const std::vector<std::string>& uids) const;
    std::string label(const std::string& uid) const;
    std::string choice_label(const std::string& uid, int viewer, bool known = true) const;
    List field_options(int viewer = -1) const;  // viewer -1 == None
    void ask(int i, const std::string& text, List options, int64_t minimum, int64_t maximum, Dict context);
    bool emergency_eligible(int i) const;
    void begin_turn(int i);
    void open_turn(int i);
    void announce_turn_start(int i, bool cancelled = false);
    void offer_emergency(int i);
    std::vector<std::string> response_cards(int i, bool first_only = false);
    bool can_respond(int i) { return !response_cards(i, true).empty(); }
    // v1.13.0: an operation's consent is a hash of the legal choices and public situation; it expires when they change.
    std::string response_signature(int i, const Value* stop = nullptr);
    bool completed_response(const Value& frame, int i);
    std::vector<int> pending_responders(const Value& top);
    void close_turn(bool skip_hand = false, Value next_player = Value());
    void finish_turn(Value next_player = Value());
    bool timer(std::optional<double> now = std::nullopt);
    void drain_immediate();
    void resolve_paused_recovery();
    std::tuple<std::string, int, std::string> lookup_target(int actor, const Value& a);  // uid ("" == None), owner, zone
    void validate_speed(int i, double speed, const std::string& base, const std::string& action, const std::string& category);
    void submit(int i, const Value& a, bool dry = false);   // dry: stop after validation, before the first change
    void valid_list(const Value& values, const std::vector<std::string>& allowed, int64_t minimum, int64_t maximum) const;
    void discard_cost(int i, const Value& values, int64_t n, const std::string& source = "");
    void prepare_attack(int i, const Value& a, bool dry = false);
    void prepare_play(int i, const Value& a, bool validate_only = false);
    void validate_definition(int i, const std::string& uid, const Value& a);
    Value* frame(const Value& id);
    const Value* frame(const Value& id) const;
    void resolve(Value& f);
    void resolve_frame(Value& f);
    void entered(int i, const std::vector<std::string>& uids, Value arrival = Value(), Value spell_frame = Value());
    void resolve_attack(Value& f);
    Value resolve_play(Value& f);          // None / bool
    Value resolve_recover(int i, const std::string& base, const Value& a, Value spell_frame = Value());
    Value recover(int i, const std::string& base, const std::string& uid, Value spell_frame = Value());
    std::vector<std::string> matching(const std::vector<std::string>& candidates, const Value& spec) const;
    void release_domain(int i, const std::string& source, const Value& target = Value());
    Value resolve_negate(int i, const std::string& base, const Value& a);
    void negate_domain(const std::string& source);
    void resolve_fusion(Value& f);
    void resolve_arrival(Value& f);
    Value resolve_ritual(int i, Value& f);
    Value split(const std::string& uid);
    void restore(int i, const std::vector<std::string>& uids);
    Value steal(int i, const std::string& uid, Value source = Value(), Value spell_frame = Value());
    Value complete_steal(int i, const std::string& uid, Value source = Value());
    Value resolve_definition(int i, const std::string& source, const Value& a);
    void domain_blast(int i, const std::string& source, const std::string& target);
    void finish_skipped_turn(int i);
    void finish_turn_no_draw(int i);
    void choose(int i, const Value& a);
    std::vector<std::string> available(int i);
    Value snapshot(int i);
    Value opponent_action(int viewer) const;
    void transact(int i, const Value& a);

};

}  // namespace xz
