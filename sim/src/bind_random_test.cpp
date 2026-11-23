// Test-only binding: lets Python compare PyRandom with random.Random.
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include "pyrandom.hpp"
namespace py = pybind11;

std::vector<int> shuffled(long long seed, int n, int rounds) {
    xz::PyRandom rng(seed);
    std::vector<int> deck(n);
    for (int i = 0; i < n; i++) deck[i] = i;
    for (int r = 0; r < rounds; r++) rng.shuffle(deck);
    return deck;
}

std::vector<int> choices(long long seed, std::vector<int> sizes) {
    xz::PyRandom rng(seed);
    std::vector<int> out;
    for (int n : sizes) out.push_back(static_cast<int>(rng.randbelow(static_cast<uint32_t>(n))));
    return out;
}

// Random(text): shuffles, then randrange(2**63) values (the old Hell's sampled worlds re-seed from them).
std::vector<int> text_shuffled(const std::string& text, int n, int rounds) {
    xz::PyRandom rng(text);
    std::vector<int> deck(n);
    for (int i = 0; i < n; i++) deck[i] = i;
    for (int r = 0; r < rounds; r++) rng.shuffle(deck);
    return deck;
}

std::vector<unsigned long long> text_randrange63(const std::string& text, int count) {
    xz::PyRandom rng(text);
    std::vector<unsigned long long> out;
    for (int k = 0; k < count; k++) out.push_back(rng.randbelow64(1ULL << 63));
    return out;
}

PYBIND11_MODULE(xz_random_test, m) {
    m.def("shuffled", &shuffled);
    m.def("choices", &choices);
    m.def("text_shuffled", &text_shuffled);
    m.def("text_randrange63", &text_randrange63);
}
