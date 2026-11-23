// Minimal JSON reader into Value (2026-11-07, old-Hell knowledge): objects keep key order, integers stay int,
// numbers with a fraction or exponent become float (as Python's json.loads), \uXXXX (and surrogate pairs) -> UTF-8.
#pragma once
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <string>
#include "value.hpp"

namespace xz {

class JsonReader {
public:
    explicit JsonReader(const std::string& text) : s_(text) {}
    Value parse() { Value v = value(); space(); if (i_ != s_.size()) fail("trailing data"); return v; }

private:
    const std::string& s_;
    size_t i_ = 0;
    [[noreturn]] void fail(const char* what) { throw std::runtime_error(std::string("JSON: ") + what + " at " + std::to_string(i_)); }
    void space() { while (i_ < s_.size() && (s_[i_] == ' ' || s_[i_] == '\n' || s_[i_] == '\r' || s_[i_] == '\t')) i_++; }
    bool eat(char c) { space(); if (i_ < s_.size() && s_[i_] == c) { i_++; return true; } return false; }
    void expect(char c) { if (!eat(c)) fail("unexpected character"); }
    bool word(const char* w) {
        size_t n = std::char_traits<char>::length(w);
        if (s_.compare(i_, n, w) == 0) { i_ += n; return true; }
        return false;
    }
    Value value() {
        space();
        if (i_ >= s_.size()) fail("unexpected end");
        char c = s_[i_];
        if (c == '{') {
            i_++; Dict d;
            if (eat('}')) return Value(std::move(d));
            do { space(); std::string key = string(); expect(':'); d.set(key, value()); } while (eat(','));
            expect('}');
            return Value(std::move(d));
        }
        if (c == '[') {
            i_++; List l;
            if (eat(']')) return Value(std::move(l));
            do l.push_back(value()); while (eat(','));
            expect(']');
            return Value(std::move(l));
        }
        if (c == '"') return Value(string());
        if (word("true")) return Value(true);
        if (word("false")) return Value(false);
        if (word("null")) return Value();
        return number();
    }
    static void utf8(std::string& out, uint32_t cp) {
        if (cp < 0x80) out += static_cast<char>(cp);
        else if (cp < 0x800) { out += static_cast<char>(0xC0 | (cp >> 6)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
        else if (cp < 0x10000) { out += static_cast<char>(0xE0 | (cp >> 12)); out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
        else { out += static_cast<char>(0xF0 | (cp >> 18)); out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F)); out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
    }
    uint32_t hex4() {
        if (i_ + 4 > s_.size()) fail("bad \\u escape");
        uint32_t v = 0;
        for (int k = 0; k < 4; k++) {
            char h = s_[i_++]; v <<= 4;
            if (h >= '0' && h <= '9') v |= h - '0'; else if (h >= 'a' && h <= 'f') v |= h - 'a' + 10; else if (h >= 'A' && h <= 'F') v |= h - 'A' + 10; else fail("bad hex digit");
        }
        return v;
    }
    std::string string() {
        if (s_[i_] != '"') fail("expected string");
        i_++; std::string out;
        while (true) {
            if (i_ >= s_.size()) fail("unterminated string");
            char c = s_[i_++];
            if (c == '"') return out;
            if (c != '\\') { out += c; continue; }
            char e = s_[i_++];
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break; case '/': out += '/'; break;
                case 'b': out += '\b'; break; case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    uint32_t cp = hex4();
                    if (cp >= 0xD800 && cp <= 0xDBFF && i_ + 6 <= s_.size() && s_[i_] == '\\' && s_[i_ + 1] == 'u') {
                        size_t keep = i_; i_ += 2; uint32_t low = hex4();
                        if (low >= 0xDC00 && low <= 0xDFFF) cp = 0x10000 + ((cp - 0xD800) << 10) + (low - 0xDC00); else i_ = keep;
                    }
                    utf8(out, cp); break;
                }
                default: fail("bad escape");
            }
        }
    }
    Value number() {
        size_t start = i_; bool real = false;
        if (s_[i_] == '-') i_++;
        while (i_ < s_.size() && (isdigit(static_cast<unsigned char>(s_[i_])) || s_[i_] == '.' || s_[i_] == 'e' || s_[i_] == 'E' || s_[i_] == '+' || s_[i_] == '-')) {
            if (s_[i_] == '.' || s_[i_] == 'e' || s_[i_] == 'E') real = true;
            i_++;
        }
        std::string text = s_.substr(start, i_ - start);
        if (text.empty() || text == "-") fail("bad number");
        if (real) return Value(std::strtod(text.c_str(), nullptr));
        return Value(static_cast<long long>(std::strtoll(text.c_str(), nullptr, 10)));
    }
};

inline Value parse_json(const std::string& text) { return JsonReader(text).parse(); }

inline Value read_json_file(const std::string& path) {  // path in UTF-8 (the project folder name is Chinese)
    std::ifstream in(std::filesystem::u8path(path), std::ios::binary);
    if (!in) throw std::runtime_error("cannot open " + path);
    std::stringstream buffer; buffer << in.rdbuf();
    std::string text = buffer.str();
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF && static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF) text.erase(0, 3);
    return parse_json(text);
}

}  // namespace xz
