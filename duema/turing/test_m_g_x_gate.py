"""Mの攻撃時に残る選択と、Xのタップ数条件を局所検算する。"""

from itertools import combinations
import unittest


def pure1_results(eligible):
    """PURE1の条件成立後、相手が選べるアンタップ個体の組。"""
    return tuple(combinations(eligible, min(2, len(eligible))))


def x_can_attack(base_power, tapped_count):
    """ノーブルが付いた場で、マスク込みのパワーが2000を超えるか。"""
    return base_power + 1000 * tapped_count > 2000


class MGXGateTest(unittest.TestCase):
    def test_three_pure1_candidates_leave_a_choice(self):
        self.assertEqual(
            pure1_results(("R", "U", "Uo")),
            (("R", "U"), ("R", "Uo"), ("U", "Uo")),
        )

    def test_two_pure1_candidates_are_forced_locally(self):
        self.assertEqual(pure1_results(("R", "U")), (("R", "U"),))

    def test_three_candidates_cannot_all_stay_up_without_recovery(self):
        eligible = {"R", "U", "Uo"}
        for tapped in pure1_results(("R", "U", "Uo")):
            with self.subTest(tapped=tapped):
                self.assertEqual(len(eligible - set(tapped)), 1)

    def test_mask_needs_exact_tap_count(self):
        # t=2なら基礎-500に較正し、Gのタップだけで1500→2500。
        base_power = 1500 - 1000 * 2
        self.assertFalse(x_can_attack(base_power, 2))
        self.assertTrue(x_can_attack(base_power, 3))

    def test_one_calibration_cannot_cover_different_t(self):
        for first_t in range(6):
            base_power = 1500 - 1000 * first_t
            for second_t in range(6):
                if second_t == first_t:
                    continue
                with self.subTest(first_t=first_t, second_t=second_t):
                    self.assertNotEqual(base_power + 1000 * second_t, 1500)


if __name__ == "__main__":
    unittest.main()
