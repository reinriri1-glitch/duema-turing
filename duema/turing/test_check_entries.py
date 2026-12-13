"""五種類の入口と実際の W/L 列の往復検算。"""

import unittest

from check_entries import Instruction, assemble, decode, example, gaps_of, run, solve_lengths


class EntriesTest(unittest.TestCase):
    def test_congruences(self):
        self.assertEqual(solve_lengths(23, 1, 14, 9), (1, 0))
        self.assertEqual(solve_lengths(23, 12, 20, 0), (4, 0))
        with self.assertRaises(ValueError):
            solve_lengths(24, 1, 14, 9)

    def test_two_transfer_examples(self):
        for source in (0, 1):
            deck, lengths = example(source)
            self.assertEqual((deck.count("W"), deck.count("L")), (23, 21 if source == 0 else 19))
            self.assertEqual(lengths, {0: (1, 0), 11: (4, 0)})
            self.assertEqual(decode(deck, 0).kind, f"DEC{source}")
            self.assertEqual(decode(deck, 9).kind, f"INC{1-source}")
            self.assertEqual(decode(deck, 11).kind, f"DEC{1-source}")
            for r0 in range(5):
                for r1 in range(5):
                    expected = [r0, r1]
                    expected[1-source] += expected[source]
                    expected[source] = 0
                    result = run(deck, 0, r0, r1)
                    self.assertEqual(result[:2], tuple(expected))
                    self.assertEqual(result[2], 14)
                    self.assertEqual(result[3], 4 * (r0, r1)[source] + 1)

    def test_all_five_prefixes(self):
        first, _ = example(0)
        second, _ = example(1)
        kinds = {decode(deck, marker).kind for deck in (first, second) for marker in (0, 9, 11, 14)}
        self.assertEqual(kinds, {"HALT", "DEC0", "DEC1", "INC0", "INC1"})

    def test_unreachable_zero_branch_is_encoded(self):
        for source in (0, 1):
            deck, _ = example(source)
            values = (0, 0)
            self.assertEqual(run(deck, 11, *values), (0, 0, 20, 1))

    def test_collision_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "衝突"):
            assemble(23, {0: Instruction("DEC0", zero=14, positive=9), 1: Instruction("HALT")})

    def test_bad_deck_is_rejected(self):
        with self.assertRaises(ValueError):
            gaps_of("LWW")
        with self.assertRaises(ValueError):
            decode("WLLLLLW", 0)


if __name__ == "__main__":
    unittest.main()
