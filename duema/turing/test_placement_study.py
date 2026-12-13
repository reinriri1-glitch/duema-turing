"""配置の衝突検査と探索例。"""

import unittest

from check_entries import Instruction, assemble, decode
from placement_study import deck_trace, first_collision, required_gaps, trace, trial_graphs


class PlacementStudyTest(unittest.TestCase):
    def test_body_and_delimiters_share_gap_when_lengths_are_zero(self):
        gaps = required_gaps(23, 0, Instruction("DEC0", 8, 8))
        self.assertEqual(gaps[0], 1)
        self.assertEqual(gaps[1], 5)

    def test_entry_inside_a_w_run_collides(self):
        program = {0: Instruction("DEC0", 0, 0), 2: Instruction("INC0")}
        self.assertEqual(first_collision(19, program).marker, 2)

    def test_delimiter_can_share_an_entry_prefix(self):
        gaps = required_gaps(23, 0, Instruction("DEC0", 14, 9))
        self.assertEqual(gaps[2], 2)
        # 区切りの L 2枚は DEC1 の前置きと局所的には一致する。
        self.assertEqual(required_gaps(23, 2, Instruction("DEC1", 20, 0))[2], 2)

    def test_two_self_loops_can_be_placed(self):
        program = {0: Instruction("DEC0", 0, 0), 8: Instruction("DEC1", 8, 8)}
        self.assertIsNone(first_collision(19, program))
        deck, _ = assemble(19, program)
        for marker, instruction in program.items():
            self.assertEqual(decode(deck, marker), instruction)
            for r0 in range(3):
                for r1 in range(3):
                    self.assertEqual(trace(program, marker, r0, r1, 12), deck_trace(deck, marker, r0, r1, 12))

    def test_random_trial_is_repeatable(self):
        first = trial_graphs()
        self.assertEqual(first, trial_graphs())
        self.assertEqual(first, {"placed": 4, "placed_with_dec": 3, "collision": 195, "decode_failure": 1, "trace_matches": 36})
        self.assertEqual(first["placed"] + first["collision"] + first["decode_failure"], 200)
        self.assertEqual(first["trace_matches"], 9 * first["placed"])


if __name__ == "__main__":
    unittest.main()
