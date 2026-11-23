#include "value.hpp"
#include <algorithm>
#include <cmath>
#include <sstream>

namespace xz {

Dict::Dict(std::initializer_list<std::pair<std::string, Value>> init) {
    for (auto& item : init) set(item.first, item.second);
}

Value* Dict::find(const std::string& key) {
    for (auto& item : items) if (item.first == key) return &item.second;
    return nullptr;
}
const Value* Dict::find(const std::string& key) const {
    for (auto& item : items) if (item.first == key) return &item.second;
    return nullptr;
}
Value& Dict::operator[](const std::string& key) {
    if (auto* found = find(key)) return *found;
    items.emplace_back(key, Value());
    return items.back().second;
}
const Value& Dict::at(const std::string& key) const {
    if (auto* found = find(key)) return *found;
    throw KeyError(key);
}
Value& Dict::at(const std::string& key) {
    if (auto* found = find(key)) return *found;
    throw KeyError(key);
}
Value Dict::get(const std::string& key) const {
    if (auto* found = find(key)) return *found;
    return Value();
}
Value Dict::get(const std::string& key, const Value& fallback) const {
    if (auto* found = find(key)) return *found;
    return fallback;
}
void Dict::set(const std::string& key, Value value) {
    if (auto* found = find(key)) { *found = std::move(value); return; }
    items.emplace_back(key, std::move(value));
}
bool Dict::pop(const std::string& key) {
    for (auto it = items.begin(); it != items.end(); ++it)
        if (it->first == key) { items.erase(it); return true; }
    return false;
}
Value Dict::pop_value(const std::string& key, const Value& fallback) {
    for (auto it = items.begin(); it != items.end(); ++it)
        if (it->first == key) { Value out = std::move(it->second); items.erase(it); return out; }
    return fallback;
}

bool Value::truthy() const {
    switch (v.index()) {
        case 0: return false;
        case 1: return std::get<bool>(v);
        case 2: return std::get<int64_t>(v) != 0;
        case 3: return std::get<double>(v) != 0.0;
        case 4: return !std::get<std::string>(v).empty();
        case 5: return !std::get<List>(v).empty();
        default: return !std::get<Dict>(v).empty();
    }
}

int64_t Value::as_int() const {
    if (is_bool()) return std::get<bool>(v) ? 1 : 0;
    if (is_int()) return std::get<int64_t>(v);
    if (is_float()) return static_cast<int64_t>(std::get<double>(v));
    throw TypeError("not a number: " + repr());
}
double Value::as_float() const {
    if (is_bool()) return std::get<bool>(v) ? 1.0 : 0.0;
    if (is_int()) return static_cast<double>(std::get<int64_t>(v));
    if (is_float()) return std::get<double>(v);
    throw TypeError("not a number: " + repr());
}
const std::string& Value::str() const {
    if (!is_str()) throw TypeError("not a str: " + repr());
    return std::get<std::string>(v);
}
const List& Value::list() const {
    if (!is_list()) throw TypeError("not a list: " + repr());
    return std::get<List>(v);
}
List& Value::list() {
    if (!is_list()) throw TypeError("not a list: " + repr());
    return std::get<List>(v);
}
const Dict& Value::dict() const {
    if (!is_dict()) throw TypeError("not a dict: " + repr());
    return std::get<Dict>(v);
}
Dict& Value::dict() {
    if (!is_dict()) throw TypeError("not a dict: " + repr());
    return std::get<Dict>(v);
}

size_t Value::len() const {
    if (is_str()) return std::get<std::string>(v).size();
    if (is_list()) return std::get<List>(v).size();
    if (is_dict()) return std::get<Dict>(v).size();
    throw TypeError("object has no len(): " + repr());
}

bool Value::contains(const Value& item) const {
    if (is_list()) return in(std::get<List>(v), item);
    if (is_dict()) return item.is_str() && std::get<Dict>(v).contains(item.str());
    if (is_str()) return item.is_str() && std::get<std::string>(v).find(item.str()) != std::string::npos;
    throw TypeError("argument is not iterable: " + repr());
}

bool operator==(const Value& a, const Value& b) {
    if (a.is_number() && b.is_number()) {
        if (a.is_float() || b.is_float()) return a.as_float() == b.as_float();
        return a.as_int() == b.as_int();
    }
    if (a.v.index() != b.v.index()) return false;
    switch (a.v.index()) {
        case 0: return true;
        case 4: return a.str() == b.str();
        case 5: {
            const auto& x = a.list(); const auto& y = b.list();
            if (x.size() != y.size()) return false;
            for (size_t i = 0; i < x.size(); i++) if (!(x[i] == y[i])) return false;
            return true;
        }
        case 6: {  // Python dict equality ignores insertion order
            const auto& x = a.dict(); const auto& y = b.dict();
            if (x.size() != y.size()) return false;
            for (const auto& item : x.items) {
                const Value* other = y.find(item.first);
                if (!other || !(item.second == *other)) return false;
            }
            return true;
        }
        default: return false;
    }
}

static void write_string(std::ostringstream& out, const std::string& s) {
    out << '"';
    for (char c : s) {
        if (c == '"' || c == '\\') out << '\\' << c;
        else out << c;
    }
    out << '"';
}

std::string Value::repr() const {
    std::ostringstream out;
    switch (v.index()) {
        case 0: out << "null"; break;
        case 1: out << (std::get<bool>(v) ? "true" : "false"); break;
        case 2: out << std::get<int64_t>(v); break;
        case 3: {
            double d = std::get<double>(v);
            if (std::floor(d) == d && std::fabs(d) < 1e15) out << static_cast<int64_t>(d) << ".0";
            else out << d;
            break;
        }
        case 4: write_string(out, std::get<std::string>(v)); break;
        case 5: {
            out << '[';
            bool first = true;
            for (const auto& x : std::get<List>(v)) { if (!first) out << ", "; first = false; out << x.repr(); }
            out << ']';
            break;
        }
        default: {
            std::vector<const std::pair<std::string, Value>*> sorted;
            for (const auto& item : std::get<Dict>(v).items) sorted.push_back(&item);
            std::sort(sorted.begin(), sorted.end(), [](auto* x, auto* y) { return x->first < y->first; });
            out << '{';
            bool first = true;
            for (auto* item : sorted) {
                if (!first) out << ", ";
                first = false;
                write_string(out, item->first);
                out << ": " << item->second.repr();
            }
            out << '}';
        }
    }
    return out.str();
}

std::vector<std::string> to_ids(const Value& list) {
    std::vector<std::string> out;
    for (const auto& x : list.list()) out.push_back(x.str());
    return out;
}

}  // namespace xz
