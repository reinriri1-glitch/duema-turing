import unittest
from collections import Counter
from random import Random

from prepare_tape import prepare


class PreparationTest(unittest.TestCase):
    def test_exchange(self):
        rng = Random(110)
        for n in (22, 23, 50, 1000):
            for w in (3, n-2, n//2):
                seq = list("W"*w+"L"*(n-w))
                rng.shuffle(seq)
                word = "".join(seq)
                for seed in range(4):
                    result = prepare(word, seed)
                    costs = {"W": 4, "L": 1, "C": 3, "E": 2, "R": 9}
                    self.assertEqual("".join("W" if costs[c] >= 3 else "L"
                                             for c in result.cards), word)
                    self.assertEqual(result.packs, 2*n-26)
                    self.assertEqual(result.spells, 4*(3*n-47)+6)
                    self.assertEqual(result.mana, Counter("IISNNNN"))
                    self.assertEqual(result.grave, Counter("F"))
                    self.assertEqual(sum(result.hand.values()), n)
                    self.assertFalse(set(result.hand) - set("WLabcde"))

    def test_insufficient(self):
        for word in ("W"*18+"LL", "W"*40, "L"*40, "WL"*20+"?"):
            with self.assertRaises(ValueError):
                prepare(word)
