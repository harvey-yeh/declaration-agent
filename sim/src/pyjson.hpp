// json.dumps(value, sort_keys=True) byte for byte (default separators, ensure_ascii), so a consent signature
// stored by engine.py (hashlib.sha256 of that text) verifies identically here and vice versa.
#pragma once
#include <algorithm>
#include <charconv>
#include <cmath>
#include <string>
#include <vector>
#include "value.hpp"

namespace xz {

inline void python_json_string(std::string& out, const std::string& s) {
    static const char* digits = "0123456789abcdef";
    auto u = [&](uint32_t cp) { out += "\\u"; for (int k = 3; k >= 0; k--) out += digits[(cp >> (k * 4)) & 15]; };
    out += '"';
    for (size_t n = 0; n < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[n]);
        if (c < 0x80) {
            n++;
            switch (c) {
                case '"': out += "\\\""; break; case '\\': out += "\\\\"; break; case '\n': out += "\\n"; break;
                case '\r': out += "\\r"; break; case '\t': out += "\\t"; break; case '\b': out += "\\b"; break; case '\f': out += "\\f"; break;
                default: if (c < 0x20) u(c); else out += static_cast<char>(c);
            }
            continue;
        }
        uint32_t cp; size_t extra;
        if ((c & 0xE0) == 0xC0) { cp = c & 0x1F; extra = 1; } else if ((c & 0xF0) == 0xE0) { cp = c & 0x0F; extra = 2; } else { cp = c & 0x07; extra = 3; }
        n++;
        for (size_t k = 0; k < extra && n < s.size(); k++, n++) cp = (cp << 6) | (static_cast<unsigned char>(s[n]) & 0x3F);
        if (cp >= 0x10000) { cp -= 0x10000; u(0xD800 + (cp >> 10)); u(0xDC00 + (cp & 0x3FF)); } else u(cp);
    }
    out += '"';
}

inline void python_json_into(std::string& out, const Value& v) {
    switch (v.v.index()) {
        case 0: out += "null"; break;
        case 1: out += std::get<bool>(v.v) ? "true" : "false"; break;
        case 2: out += std::to_string(std::get<int64_t>(v.v)); break;
        case 3: {
            double d = std::get<double>(v.v);
            if (std::isnan(d)) out += "NaN";
            else if (std::isinf(d)) out += d > 0 ? "Infinity" : "-Infinity";
            else {
                char buffer[64];
                auto r = std::to_chars(buffer, buffer + sizeof buffer, d);
                std::string text(buffer, r.ptr);
                if (text.find_first_of(".eE") == std::string::npos) text += ".0";
                out += text;
            }
            break;
        }
        case 4: python_json_string(out, std::get<std::string>(v.v)); break;
        case 5: {
            out += '[';
            bool first = true;
            for (const auto& x : std::get<List>(v.v)) { if (!first) out += ", "; first = false; python_json_into(out, x); }
            out += ']';
            break;
        }
        default: {
            std::vector<const std::pair<std::string, Value>*> sorted;
            for (const auto& item : std::get<Dict>(v.v).items) sorted.push_back(&item);
            std::sort(sorted.begin(), sorted.end(), [](auto* x, auto* y) { return x->first < y->first; });
            out += '{';
            bool first = true;
            for (auto* item : sorted) {
                if (!first) out += ", ";
                first = false;
                python_json_string(out, item->first);
                out += ": ";
                python_json_into(out, item->second);
            }
            out += '}';
        }
    }
}

inline std::string python_json(const Value& v) { std::string out; python_json_into(out, v); return out; }

}  // namespace xz
