// Python idioms for the old-Hell port (internal to hell_*.cpp).
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <functional>
#include <initializer_list>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>
#include "hell.hpp"

namespace xz::hell::py {

inline const Value& at(const Value& d, const std::string& k) { return d.dict().at(k); }        // d[k]
inline Value& mut(Value& d, const std::string& k) { return d.dict().at(k); }                 // d[k] for assignment
inline Value get(const Value& d, const std::string& k, const Value& fallback = Value()) { return d.get(k, fallback); }
inline bool T(const Value& v) { return v.truthy(); }
inline double F(const Value& v) { return v.as_float(); }
inline bool is(const Value& v, const char* s) { return v.is_str() && v.str() == s; }
inline bool one_of(const Value& v, std::initializer_list<const char*> options) {
    if (!v.is_str()) return false;
    for (const char* o : options) if (v.str() == o) return true;
    return false;
}
inline bool one_of(const std::string& v, std::initializer_list<const char*> options) {
    for (const char* o : options) if (v == o) return true;
    return false;
}
inline const Value& item(const Value& l, int64_t i) {                                         // l[i], negative allowed
    const List& x = l.list(); int64_t n = static_cast<int64_t>(x.size());
    if (i < 0) i += n;
    if (i < 0 || i >= n) throw IndexError("list index out of range");
    return x[static_cast<size_t>(i)];
}
inline List or_list(const Value& v) { return v.truthy() ? v.list() : List{}; }                 // v or []
inline Value dict(std::initializer_list<std::pair<std::string, Value>> init) { return Value(Dict(init)); }
inline Value with(const Value& a, std::initializer_list<std::pair<std::string, Value>> extra) {  // dict(a, **extra)
    Value out = a;
    for (auto& kv : extra) out.dict().set(kv.first, kv.second);
    return out;
}
inline Value with(const Value& a, const Dict& extra) {
    Value out = a;
    for (auto& kv : extra.items) out.dict().set(kv.first, kv.second);
    return out;
}

// int(x): ints and bools as is, floats truncated, decimal strings parsed (ValueError otherwise), anything else TypeError.
inline int64_t to_int(const Value& v) {
    if (v.is_int() || v.is_bool()) return v.as_int();
    if (v.is_float()) return static_cast<int64_t>(std::trunc(v.as_float()));
    if (v.is_str()) {
        const std::string& s = v.str(); size_t i = 0, n = s.size();
        while (i < n && std::isspace(static_cast<unsigned char>(s[i]))) i++;
        while (n > i && std::isspace(static_cast<unsigned char>(s[n - 1]))) n--;
        bool negative = false;
        if (i < n && (s[i] == '+' || s[i] == '-')) { negative = s[i] == '-'; i++; }
        if (i >= n) throw ValueError("invalid literal for int(): " + s);
        int64_t out = 0;
        for (; i < n; i++) {
            if (s[i] == '_' ) throw ValueError("invalid literal for int(): " + s);
            if (s[i] < '0' || s[i] > '9') throw ValueError("invalid literal for int(): " + s);
            out = out * 10 + (s[i] - '0');
        }
        return negative ? -out : out;
    }
    throw TypeError("int() argument must be a string or a number");
}

// Python's sorted(xs, key=k, reverse=r): stable for equal keys in both directions.
template <class T, class Key>
std::vector<T> sorted(std::vector<T> xs, Key key, bool reverse = false) {
    std::vector<std::pair<double, size_t>> keys(xs.size());
    for (size_t i = 0; i < xs.size(); i++) keys[i] = {key(xs[i]), i};
    std::stable_sort(keys.begin(), keys.end(), [reverse](const auto& a, const auto& b) { return reverse ? a.first > b.first : a.first < b.first; });
    std::vector<T> out; out.reserve(xs.size());
    for (auto& k : keys) out.push_back(std::move(xs[k.second]));
    return out;
}

// {c['id']: c for ...}: Python keeps references, so the port keeps pointers into the (unchanged) view; a later card
// with the same id replaces the earlier one, as in a dict comprehension. Only for lookups (no iteration order).
using CardIndex = std::unordered_map<std::string, const Value*>;
inline void index_cards(CardIndex& out, const Value& zone, bool with_base_only) {   // zone: list or None (`or []`)
    if (!zone.truthy()) return;
    for (const auto& c : zone.list()) {
        if (with_base_only && !c.get("base").truthy()) continue;
        out[at(c, "id").str()] = &c;
    }
}
inline const Value& lookup(const CardIndex& index, const Value& id, const Value& empty) {   // known.get(id, {})
    if (!id.is_str()) return empty;
    auto it = index.find(id.str());
    return it == index.end() ? empty : *it->second;
}
// a.get(k) == b.get(k) without copying either value.
inline bool same_field(const Value& a, const Value& b, const std::string& k) {
    const Value* x = a.is_dict() ? a.dict().find(k) : nullptr; const Value* y = b.is_dict() ? b.dict().find(k) : nullptr;
    static const Value none;
    return (x ? *x : none) == (y ? *y : none);
}

// itertools.combinations(range(n), k) in lexicographic order.
inline std::vector<std::vector<size_t>> combinations(size_t n, size_t k) {
    std::vector<std::vector<size_t>> out;
    if (k > n) return out;
    std::vector<size_t> idx(k);
    for (size_t i = 0; i < k; i++) idx[i] = i;
    while (true) {
        out.push_back(idx);
        size_t i = k;
        while (i > 0 && idx[i - 1] == i - 1 + n - k) i--;
        if (i == 0) break;
        idx[i - 1]++;
        for (size_t j = i; j < k; j++) idx[j] = idx[j - 1] + 1;
    }
    return out;
}

}  // namespace xz::hell::py
