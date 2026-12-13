"""バブールの累積加算と、既存の局所補正の到達範囲を検算する。"""

import unittest


def recover_l(power):
    """G=0、Lのブロック中+4000、実際のアンタップごとに+5000を仮定する。"""
    if power > 0:
        raise ValueError("Lが正ならGの初撃を宣言できない")
    attacks = 0
    while True:
        attacks += 1
        l_wins = power + 4000 > 0
        power += 5000
        if l_wins:
            return power, attacks


def attacker_wins(attack_power, defender_power, always_wins=False):
    """双方に常勝がない局所比較と、攻撃側だけが常勝の比較。"""
    return always_wins or attack_power > defender_power


class BaburOffsetTest(unittest.TestCase):
    def test_jari_alone_cannot_cancel_one_babur_bonus(self):
        # ジャリは戦っている相手だけ-4000。何件重ねても+5000をちょうど消せない。
        self.assertFalse(any(5000 - 4000 * count == 0 for count in range(20)))
        self.assertEqual(5000 % 4000, 1000)

    def test_l_recovery_can_normalize_5000_multiples(self):
        # 回復直前が-3500-5000qなら、負けをq回経て最後の勝ちで1500へ戻る。
        for q in range(41):
            with self.subTest(q=q):
                self.assertEqual(recover_l(-3500 - 5000 * q), (1500, q + 1))

    def test_l_recovery_does_not_normalize_arbitrary_remainder(self):
        self.assertEqual(recover_l(-2500), (2500, 1))

    def test_positive_l_cannot_start_recovery(self):
        with self.assertRaises(ValueError):
            recover_l(-3500 + 5000)

    def test_entry_battles_with_cumulative_bonus(self):
        # H_Lだけ常勝、J=2400、H_W攻撃中=8400、R=10000、U=4000。
        for bonus_count in range(41):
            with self.subTest(bonus_count=bonus_count):
                bonus = 5000 * bonus_count
                self.assertLess(2400, 4000 + bonus)
                self.assertLess(2400, 10000 + bonus)
                self.assertLess(8400, 10000 + bonus)
                self.assertTrue(attacker_wins(8500, 4000 + bonus, always_wins=True))
                if bonus_count:
                    self.assertLess(8500, 4000 + bonus)

    def test_unfixed_other_battle_changes_after_bonus(self):
        # Lだけ戻しても、他のB側の通常パワーは元に戻らない。
        self.assertGreater(8500, 4000)
        self.assertLess(8500, 4000 + 5000)


if __name__ == "__main__":
    unittest.main()
