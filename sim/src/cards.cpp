#include "cards.hpp"
#include "profile.hpp"
#include <algorithm>
#include <cctype>
#include <unordered_map>
#include <utility>

namespace xz {

#include "cards_data.inc"

namespace {
struct Tables {
    std::unordered_map<std::string, std::string> names, texts;
    std::vector<std::string> reserve, speed_keys;
    std::unordered_map<std::string, int> speed;
    Tables() {
        for (auto& item : NAMES_DATA) names.emplace(item.first, item.second);
        for (auto& item : TEXT_DATA) texts.emplace(item.first, item.second);
        for (auto* code : RESERVE_DATA) reserve.emplace_back(code);
        for (auto& item : SPEED_DATA) { speed.emplace(item.first, item.second); speed_keys.emplace_back(item.first); }
    }
};
const Tables& tables() { static const Tables t; return t; }

bool is_digits(const std::string& s) {
    if (s.empty()) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    return true;
}
}  // namespace

bool has_name(const std::string& code) { return tables().names.count(code) > 0; }
const std::string& card_name(const std::string& code) { return tables().names.at(code); }
bool in_reserve(const std::string& code) { for (auto& r : tables().reserve) if (r == code) return true; return false; }
int speed_of(const std::string& category) {
    auto it = tables().speed.find(category);
    if (it == tables().speed.end()) throw KeyError(category);
    return it->second;
}
bool valid_category(const std::string& category) { return tables().speed.count(category) > 0; }
const std::vector<std::string>& speed_keys() { return tables().speed_keys; }

std::string natural(const std::string& code) {
    std::string rank = code.substr(1);
    if (is_digits(rank)) { int r = std::stoi(rank); if (6 <= r && r <= 10) return "monster"; }
    if (code == "S2" || code == "C2" || code == "H2") return "special";
    if (code == "S3" || code == "C3" || code == "CQ") return "upper";
    if (code == "HK" || code == "DK") return "counter";
    if (code == "HJ" || code == "DJ" || code == "HQ" || code == "DQ") return "trap";
    return "spell";
}

bool named_nonmonster(const Value& input) {
    if(!input.is_str())return false;
    std::string name=input.str();auto first=name.find_first_not_of(" \t\r\n");
    if(first==std::string::npos)return false;
    name=name.substr(first,name.find_last_not_of(" \t\r\n")-first+1);
    for(const auto* alias:{"紅五","黑二","黑三","黑四","黑J","紅K","秘術復蘇"})if(name==alias)return true;
    std::string upper=name;std::transform(upper.begin(),upper.end(),upper.begin(),[](unsigned char c){return static_cast<char>(std::toupper(c));});
    bool found=false;
    for(const auto& entry:tables().names)if(upper==entry.first||name==entry.second||name.rfind(entry.first+" ",0)==0){
        found=true;if(natural(entry.first)=="monster")return false;
    }
    return found;
}

Value parse_spec(const Value& input) {
    if (!input.is_str()) return Value();
    std::string text = input.str();
    auto first = text.find_first_not_of(" \t\r\n");
    if (first == std::string::npos) return Value();
    text = text.substr(first, text.find_last_not_of(" \t\r\n") - first + 1);
    for (const char* suffix : {"族戰靈", "戰靈", "族"}) {
        std::string s = suffix;
        if (text.size() > s.size() && text.compare(text.size() - s.size(), s.size(), s) == 0) text.erase(text.size() - s.size());
    }
    if (text.empty()) return Value();
    std::string upper = text;
    std::transform(upper.begin(), upper.end(), upper.begin(), [](unsigned char c) { return static_cast<char>(std::toupper(c)); });
    if (has_name(upper)) return Value();
    for (const auto& entry : tables().names) if (text == entry.second) return Value();
    for (const char* alias : {"紅五", "黑二", "黑三", "黑四", "黑J", "紅K", "秘術復蘇"}) if (text == alias) return Value();
    if (upper.size() >= 2 && std::string("SHCD").find(upper[0]) != std::string::npos) {
        std::string rest = upper.substr(1);
        if (rest == "A" || rest == "10" || rest == "J" || rest == "Q" || rest == "K" || (rest.size() == 1 && rest[0] >= '2' && rest[0] <= '9')) return Value();
    }
    for (const char* h : {"攻擊力最高", "最高攻擊力", "最強", "攻擊最高"}) if (text == h) return Value(Dict{{"highest", true}});
    static const std::vector<std::pair<std::string, List>> categories = {
        {"普通卷軸", List{Value("spell")}}, {"上級卷軸", List{Value("upper")}}, {"特級卷軸", List{Value("special")}},
        {"普通機關", List{Value("trap")}}, {"反制機關", List{Value("counter")}},
        {"卷軸", List{Value("spell"), Value("upper"), Value("special")}}, {"機關", List{Value("trap"), Value("counter")}}};
    static const std::vector<std::pair<std::string, std::string>> suits = {
        {"黑桃", "S"}, {"紅心", "H"}, {"梅花", "C"}, {"方塊", "D"}, {"S", "S"}, {"H", "H"}, {"C", "C"}, {"D", "D"}};
    static const std::vector<std::pair<std::string, int>> ranks = {
        {"六", 6}, {"七", 7}, {"八", 8}, {"九", 9}, {"十", 10}, {"6", 6}, {"7", 7}, {"8", 8}, {"9", 9}, {"10", 10}};
    auto rank_of = [&](const std::string& s) { for (const auto& r : ranks) if (r.first == s) return r.second; return 0; };
    Dict spec;
    for (const auto& c : categories) {
        const std::string& key = c.first;
        if (text.size() >= key.size() && text.compare(text.size() - key.size(), key.size(), key) == 0) { spec.set("category", c.second); text.erase(text.size() - key.size()); break; }
    }
    for (const auto& s : suits) {
        const std::string& key = s.first;
        if (text.compare(0, key.size(), key) == 0 && (text.size() == key.size() || rank_of(text.substr(key.size())))) { spec.set("suit", s.second); text.erase(0, key.size()); break; }
    }
    if (int r = rank_of(text)) { spec.set("rank", r); text.clear(); }
    if (!text.empty() || spec.empty()) return Value();
    if (spec.contains("rank") && spec.contains("category")) return Value();
    return Value(std::move(spec));
}

Props properties(const Value& c) {
    Value d = c.get("definition");
    const std::string& base = c["base"].str();
    Value ds = d.get("suit"), dc = d.get("category");
    std::string orig = natural(base);
    std::string suit = orig=="monster" && ds.truthy() ? ds.str() : base.substr(0, 1);
    std::string category = dc.truthy() ? dc.str() : orig;
    int rank = orig == "monster" ? std::stoi(base.substr(1)) : 0;
    if (category == "monster" && orig != "monster") rank = 10;
    return {suit, rank, category};
}

bool blank_ten(const Value& c) {
    return natural(c["base"].str()) != "monster" && properties(c).category == "monster";
}

Value describe(const Value& c) {
    ScopeTimer timer_(P_DESCRIBE);
    Props p = properties(c);
    const std::string& code = c["base"].str();
    Value d = c.get("definition");
    std::string name = has_name(code) ? card_name(code) : "戰靈";
    static const std::unordered_map<std::string, std::string> reserve_text = {
        {"S9", "合體九：同族兩隻六至八，至少一隻在己場。合體召喚登場回復一血。絕對忠誠，免疫洗腦、復棺與敵方定義；捨一手牌可發動內建震盪，須攻擊力高於敵方全場。可被解除合體。"},
        {"H9", "合體九：同族兩隻六至八，至少一隻在己場。合體召喚登場回復一血，攻擊力額外加五。可被解除合體。"},
        {"S10", "合體十：同族三隻六至九且點數各異，至少一隻在己場。合體召喚登場回復一血，並選破壞敵前場全部、敵後場至多兩張、或敵全部手牌入輪迴。具黑桃絕對忠誠與內建震盪，可被解除合體。"},
        {"H10", "合體十：同族三隻六至九且點數各異，至少一隻在己場。合體召喚登場回復一血，並選破壞敵前場全部、敵後場至多兩張、或敵全部手牌入輪迴。攻擊力額外加五，可被解除合體。"},
        {"D10", "儀式體：方塊二以己場三隻方塊六至九召喚。儀式召喚登場回復一血並破壞敵方場上全部牌，兼具黑桃忠誠／內建震盪與紅心加五攻擊。首次遭效果破壞時，可捨一手牌並放棄一種能力以免於破壞。"}};
    std::string effect;
    auto t = tables().texts.find(code);
    if (t != tables().texts.end()) effect = t->second;
    else if (reserve_text.count(code)) effect = reserve_text.at(code);
    else effect = "攻擊力為點數。通常召喚每回合一次；九需一祭品、十需二祭品。";
    if (code == "S9" || code == "S10" || code == "H9" || code == "H10")
        effect += " 備用區可重複合體召喚，每次產生獨立怪獸。一般合體解除保留原素材組合；若正在梅花Q定義中，則改用目前花色的六六／六七八，皆為全新虛擬素材。";
    if (blank_ten(c)) {
        effect = "定義視為白板十：攻擊力十，暫失原卷軸／機關效果，不取得合體、儀式或種族能力，不可解除合體；定義有效時不可攻擊。定義消失或進入輪迴時還原。";
    } else if (d.truthy() && p.category == "monster" && (p.rank == 9 || p.rank == 10)) {
        if (p.suit == "S") effect += " 目前定義為黑桃族：忠誠免疫洗腦、復棺與敵方定義；捨一手牌可用內建震盪。";
        else if (p.suit == "H") effect += " 目前定義為紅心族：攻擊力額外加五。";
        else if (p.suit == "D" && p.rank == 10) effect += " 目前定義為方塊十：兼具紅心加五、黑桃忠誠及內建震盪；不重發儀式召喚出場效果。";
    }
    Dict out;
    out.set("id", c["id"]);
    out.set("base", code);
    out.set("suit", p.suit);
    out.set("rank", p.category == "monster" ? Value(std::to_string(p.rank)) : Value(code.substr(1)));
    out.set("name", name);
    out.set("category", p.category);
    out.set("speed", speed_of(p.category));
    out.set("text", effect);
    out.set("defined", d.truthy());
    out.set("virtual", c.get("virtual", false));
    out.set("owner", c["owner"]);
    out.set("restricted", c.get("restricted").truthy());
    return Value(std::move(out));
}

}  // namespace xz
