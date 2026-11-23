// A small Python-like dynamic value: None, bool, int, float, str, list, dict (insertion ordered).
// The engine port mirrors engine.py line by line, so its frames, prompts, cards and actions keep
// Python's optional keys, .get defaults, deep-copy semantics and dict equality (order-insensitive).
#pragma once
#include <cstdint>
#include <initializer_list>
#include <memory>
#include <stdexcept>
#include <string>
#include <utility>
#include <variant>
#include <vector>

namespace xz {

struct Value;
using List = std::vector<Value>;

// Python's KeyError / TypeError / IndexError: card_controls filters on any of them, transact maps them to RuleError.
struct KeyError : std::runtime_error { using std::runtime_error::runtime_error; };
struct TypeError : std::runtime_error { using std::runtime_error::runtime_error; };
struct IndexError : std::runtime_error { using std::runtime_error::runtime_error; };

struct Dict {
    std::vector<std::pair<std::string, Value>> items;
    Dict() = default;
    Dict(std::initializer_list<std::pair<std::string, Value>> init);
    Value* find(const std::string& key);
    const Value* find(const std::string& key) const;
    bool contains(const std::string& key) const { return find(key) != nullptr; }
    Value& operator[](const std::string& key);            // insert None if missing (like setdefault-assign)
    const Value& at(const std::string& key) const;          // KeyError if missing
    Value& at(const std::string& key);
    Value get(const std::string& key) const;                // None if missing
    Value get(const std::string& key, const Value& fallback) const;
    void set(const std::string& key, Value value);          // keeps the position of an existing key
    bool pop(const std::string& key);                        // dict.pop(key, None)
    Value pop_value(const std::string& key, const Value& fallback);
    size_t size() const { return items.size(); }
    bool empty() const { return items.empty(); }
};

struct Value {
    using Storage = std::variant<std::monostate, bool, int64_t, double, std::string, List, Dict>;
    Storage v;

    Value() = default;
    Value(std::nullptr_t) {}
    Value(bool b) : v(b) {}
    Value(int x) : v(static_cast<int64_t>(x)) {}
    Value(long x) : v(static_cast<int64_t>(x)) {}
    Value(long long x) : v(static_cast<int64_t>(x)) {}
    Value(unsigned x) : v(static_cast<int64_t>(x)) {}
    Value(size_t x) : v(static_cast<int64_t>(x)) {}
    Value(double x) : v(x) {}
    Value(const char* s) : v(std::string(s)) {}
    Value(std::string s) : v(std::move(s)) {}
    Value(List l) : v(std::move(l)) {}
    Value(Dict d) : v(std::move(d)) {}

    bool is_none() const { return v.index() == 0; }
    bool is_bool() const { return v.index() == 1; }
    bool is_int() const { return v.index() == 2; }
    bool is_float() const { return v.index() == 3; }
    bool is_number() const { return v.index() >= 1 && v.index() <= 3; }
    bool is_str() const { return v.index() == 4; }
    bool is_list() const { return v.index() == 5; }
    bool is_dict() const { return v.index() == 6; }

    // Python truthiness.
    bool truthy() const;
    explicit operator bool() const { return truthy(); }

    int64_t as_int() const;            // bool/int/float(integral) -> int, else TypeError
    double as_float() const;
    const std::string& str() const;    // TypeError unless str
    const List& list() const;          // TypeError unless list
    List& list();
    const Dict& dict() const;          // TypeError unless dict
    Dict& dict();

    // d[key] / d.get(key[, default]) for dict values; None for .get on non-dicts mirrors f.get on {}.
    const Value& operator[](const std::string& key) const { return dict().at(key); }
    Value& operator[](const std::string& key) { return dict()[key]; }
    Value get(const std::string& key) const { return is_dict() ? dict().get(key) : Value(); }
    Value get(const std::string& key, const Value& fallback) const { return is_dict() ? dict().get(key, fallback) : fallback; }
    bool has(const std::string& key) const { return is_dict() && dict().contains(key); }
    // d.get(key, []) as an owned list: safe as a range-for expression (a .get(...).list() reference
    // would dangle once the temporary returned by get() dies).
    List get_list(const std::string& key, List fallback = {}) const {
        Value v = get(key);
        return v.is_none() ? fallback : v.list();
    }

    size_t len() const;
    bool contains(const Value& item) const;  // `item in list` / `key in dict` / `sub in str`
    std::string repr() const;                // json-like, sorted keys: canonical keys for dedupe
};

bool operator==(const Value& a, const Value& b);
inline bool operator!=(const Value& a, const Value& b) { return !(a == b); }

// List helpers mirroring Python idioms.
inline bool in(const List& list, const Value& item) {
    for (const auto& x : list) if (x == item) return true;
    return false;
}
inline bool in(const std::vector<std::string>& list, const std::string& item) {
    for (const auto& x : list) if (x == item) return true;
    return false;
}
inline void remove_first(std::vector<std::string>& list, const std::string& item) {  // list.remove (ValueError if absent)
    for (auto it = list.begin(); it != list.end(); ++it) if (*it == item) { list.erase(it); return; }
    throw std::invalid_argument("list.remove(x): x not in list");
}
inline List to_list(const std::vector<std::string>& ids) { List out; out.reserve(ids.size()); for (auto& s : ids) out.emplace_back(s); return out; }
std::vector<std::string> to_ids(const Value& list);  // list of str values (TypeError otherwise)

}  // namespace xz
