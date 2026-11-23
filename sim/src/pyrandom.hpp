// Bit-exact port of CPython's random.Random for what engine.py uses:
// Random(int seed), shuffle(list), choice(list). CPython 3.10 semantics:
//   seed(n): init_by_array with the 32-bit little-endian words of |n| (n == 0 -> [0]);
//   _randbelow(n): k = bit_length(n); r = getrandbits(k) until r < n;
//   getrandbits(k <= 32) = genrand_uint32() >> (32 - k);
//   shuffle: for i = len-1 .. 1: j = _randbelow(i + 1); swap(x[i], x[j]);
//   choice: seq[_randbelow(len)].
// Added 2026-11-07 for the old-Hell port: Random(str) (version-2 seeding: the big-endian integer of
// s.encode() + sha512(s.encode()).digest()), getrandbits(k) up to 64 bits and _randbelow(n) for n < 2**64
// (randrange(2**63) in the Hell's sampled worlds).
#pragma once
#include <cstdint>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
#include "sha512.hpp"

namespace xz {

class PyRandom {
public:
    explicit PyRandom(long long seed = 0) { this->seed(seed); }
    explicit PyRandom(const std::string& text) { seed_text(text); }

    // CPython random.Random.getstate()[1]: 624 uint32 words followed by the MT index.
    std::vector<uint64_t> state_words() const {
        std::vector<uint64_t> out; out.reserve(N + 1);
        for (int i = 0; i < N; ++i) out.push_back(mt_[i]);
        out.push_back(static_cast<uint64_t>(index_)); return out;
    }
    void set_state_words(const std::vector<uint64_t>& words) {
        if (words.size() != N + 1 || words.back() > N) throw std::invalid_argument("Invalid CPython MT state");
        for (int i = 0; i < N; ++i) {
            if (words[i] > 0xffffffffULL) throw std::invalid_argument("MT word is not uint32");
        }
        for (int i = 0; i < N; ++i) mt_[i] = static_cast<uint32_t>(words[i]);
        index_ = static_cast<int>(words.back());
    }

    void seed_text(const std::string& text) {
        auto digest = sha512(text);
        std::vector<uint8_t> big(text.begin(), text.end());   // big-endian bytes of the seed integer
        big.insert(big.end(), digest.begin(), digest.end());
        size_t start = 0;
        while (start < big.size() && big[start] == 0) start++;  // leading zero bytes do not count
        std::vector<uint32_t> key;
        for (size_t end = big.size(); end > start;) {           // 32-bit words, least significant first
            size_t from = end >= start + 4 ? end - 4 : start;
            uint32_t word = 0;
            for (size_t b = from; b < end; b++) word = (word << 8) | big[b];
            key.push_back(word);
            end = from;
        }
        if (key.empty()) key.push_back(0);
        init_by_array(key);
    }

    // getrandbits(k) for 1 <= k <= 64: 32-bit words from the least significant, the last one shifted right.
    uint64_t getrandbits64(int k) {
        if (k <= 0 || k > 64) throw std::invalid_argument("getrandbits64 supports 1..64 bits");
        if (k <= 32) return genrand_uint32() >> (32 - k);
        uint64_t low = genrand_uint32();
        uint64_t high = genrand_uint32() >> (64 - k);
        return low | (high << 32);
    }

    // _randbelow(n) for 0 < n < 2**64 (k = n.bit_length(), rejection sampling).
    uint64_t randbelow64(uint64_t n) {
        if (n == 0) return 0;
        int k = 0;
        for (uint64_t v = n; v; v >>= 1) k++;
        uint64_t r = getrandbits64(k);
        while (r >= n) r = getrandbits64(k);
        return r;
    }

    void seed(long long value) {
        unsigned long long n = value < 0 ? static_cast<unsigned long long>(-(value + 1)) + 1ULL : static_cast<unsigned long long>(value);
        std::vector<uint32_t> key;
        if (n == 0) key.push_back(0);
        while (n) { key.push_back(static_cast<uint32_t>(n & 0xffffffffULL)); n >>= 32; }
        init_by_array(key);
    }

    uint32_t genrand_uint32() {
        static const uint32_t mag01[2] = {0x0U, 0x9908b0dfU};
        uint32_t y;
        if (index_ >= N) {
            int kk = 0;
            for (; kk < N - M; kk++) {
                y = (mt_[kk] & UPPER) | (mt_[kk + 1] & LOWER);
                mt_[kk] = mt_[kk + M] ^ (y >> 1) ^ mag01[y & 0x1U];
            }
            for (; kk < N - 1; kk++) {
                y = (mt_[kk] & UPPER) | (mt_[kk + 1] & LOWER);
                mt_[kk] = mt_[kk + (M - N)] ^ (y >> 1) ^ mag01[y & 0x1U];
            }
            y = (mt_[N - 1] & UPPER) | (mt_[0] & LOWER);
            mt_[N - 1] = mt_[M - 1] ^ (y >> 1) ^ mag01[y & 0x1U];
            index_ = 0;
        }
        y = mt_[index_++];
        y ^= (y >> 11);
        y ^= (y << 7) & 0x9d2c5680U;
        y ^= (y << 15) & 0xefc60000U;
        y ^= (y >> 18);
        return y;
    }

    uint32_t getrandbits(int k) {
        if (k <= 0 || k > 32) throw std::invalid_argument("getrandbits supports 1..32 bits here");
        return genrand_uint32() >> (32 - k);
    }

    uint32_t randbelow(uint32_t n) {
        if (n == 0) return 0;  // CPython returns 0 for n == 0
        int k = 0;
        for (uint32_t v = n; v; v >>= 1) k++;
        uint32_t r = getrandbits(k);
        while (r >= n) r = getrandbits(k);
        return r;
    }

    template <class T> void shuffle(std::vector<T>& x) {
        for (size_t i = x.size(); i-- > 1;) {
            size_t j = randbelow(static_cast<uint32_t>(i + 1));
            std::swap(x[i], x[j]);
        }
    }

    template <class T> const T& choice(const std::vector<T>& seq) {
        if (seq.empty()) throw std::out_of_range("Cannot choose from an empty sequence");
        return seq[randbelow(static_cast<uint32_t>(seq.size()))];
    }

private:
    static constexpr int N = 624, M = 397;
    static constexpr uint32_t UPPER = 0x80000000U, LOWER = 0x7fffffffU;
    uint32_t mt_[N];
    int index_ = N + 1;

    void init_genrand(uint32_t s) {
        mt_[0] = s;
        for (index_ = 1; index_ < N; index_++)
            mt_[index_] = 1812433253U * (mt_[index_ - 1] ^ (mt_[index_ - 1] >> 30)) + static_cast<uint32_t>(index_);
    }

    void init_by_array(const std::vector<uint32_t>& key) {
        init_genrand(19650218U);
        int i = 1, j = 0;
        size_t length = key.size();
        int k = static_cast<int>(N > length ? N : length);
        for (; k; k--) {
            mt_[i] = (mt_[i] ^ ((mt_[i - 1] ^ (mt_[i - 1] >> 30)) * 1664525U)) + key[j] + static_cast<uint32_t>(j);
            i++; j++;
            if (i >= N) { mt_[0] = mt_[N - 1]; i = 1; }
            if (static_cast<size_t>(j) >= length) j = 0;
        }
        for (k = N - 1; k; k--) {
            mt_[i] = (mt_[i] ^ ((mt_[i - 1] ^ (mt_[i - 1] >> 30)) * 1566083941U)) - static_cast<uint32_t>(i);
            i++;
            if (i >= N) { mt_[0] = mt_[N - 1]; i = 1; }
        }
        mt_[0] = 0x80000000U;
        index_ = N;
    }
};

}  // namespace xz
