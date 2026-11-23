"""PyRandom (C++) must reproduce random.Random bit for bit: engine shuffles and choices."""
import os
import random
import sys
from pathlib import Path
sys.path.insert(0,os.environ.get('XZ_ENGINE_BUILD') or str(Path(__file__).resolve().parents[1]/'build'))
import xz_random_test as cpp

SEEDS=[0,1,2,7,41,414,72000,85000,1000000000,1000000001,2000000001,3000000001,4000000001,7000001,2**32-1,2**32,2**32+5,2**40+3,2**53+1,-5]


def python_shuffled(seed,n,rounds):
    rng=random.Random(seed);deck=list(range(n))
    for _ in range(rounds):rng.shuffle(deck)
    return deck


def python_choices(seed,sizes):
    rng=random.Random(seed);return [rng.choice(range(n)) for n in sizes]


TEXTS=['','a','paired-seed-7300000001:0:0:0','paired-seed-123:45:6:4','x'*55,'y'*64,'z'*65,'宣戰:1:2:3','paired-seed-9999999999:1234:56:1']


def main():
    sizes=[1,2,3,5,7,8,13,26,27,52,53,64,100,1000]*20;checked=0
    for seed in SEEDS+list(range(3000,3200)):
        for n,rounds in ((52,1),(26,3),(53,2),(7,5)):
            assert cpp.shuffled(seed,n,rounds)==python_shuffled(seed,n,rounds),(seed,n,rounds)
        assert cpp.choices(seed,sizes)==python_choices(seed,sizes),seed
        checked+=1
    print(f'PyRandom matches random.Random on {checked} seeds (shuffles + choices)')
    # String seeds and randrange(2**63) (old Hell port, 2026-11-07); big int seeds through the 64-bit path.
    texts=TEXTS+[f'paired-seed-{s}:{v}:{d}:{n}' for s in (7300000001,7300000003) for v in (0,17,903) for d in (0,5) for n in range(5)]
    for text in texts:
        rng=random.Random(text);deck=list(range(52));rng.shuffle(deck)
        assert cpp.text_shuffled(text,52,1)==deck,text
        rng=random.Random(text);values=[rng.randrange(2**63) for _ in range(40)]
        assert cpp.text_randrange63(text,40)==values,text
        for value in values[:5]:
            assert cpp.shuffled(value,52,1)==python_shuffled(value,52,1),value
    print(f'PyRandom matches random.Random on {len(texts)} string seeds (shuffle, randrange(2**63), re-seeding)')


if __name__=='__main__':main()
