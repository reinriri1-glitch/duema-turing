"""到着係数を変える抽象モデルの検査。"""

import unittest

from check_entries import Instruction, assemble, decode, run, solve_lengths
from ratio_study import trial


class RatioStudyTest(unittest.TestCase):
    def test_changed_coefficient_self_loop(self):
        program = {0: Instruction("DEC0", 0, 0)}
        deck, lengths = assemble(11, program, coefficient=10, offset=0)
        self.assertEqual(lengths[0], (1, 2))
        self.assertEqual(decode(deck, 0, 10, 0), program[0])
        with self.assertRaises(RuntimeError):
            run(deck, 0, 2, 0, 3, 10, 0)

    def test_noninvertible_coefficient(self):
        with self.assertRaises(ValueError):
            solve_lengths(12, 1, 0, 0, 6, 7)

    def test_fixed_seed_trial(self):
        counts = trial(count=10, coefficients=(6, 30))
        self.assertEqual(set(counts), {6, 30})
        self.assertTrue(all(0 <= value <= 10 for value in counts.values()))


if __name__ == "__main__":
    unittest.main()
