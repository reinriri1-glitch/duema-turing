"""勝者の自己アンタップだけで入口の段送りを作れるかの局所検算。

案: 入口の攻撃役を一体のKにまとめる。KはUだけを攻撃し、攻撃時にビヨンセ型のジャッジを行う。
- L: Rがピエール型で強制ブロック。Rはパワー0（永遠の無型）なのでKが勝ち、
  Kはエヴォル・ドギラゴン型で自己アンタップ。Rはラ・バイル型で「ブロックした時、バトルの後で」起きる。
- W: ビヨンセ型でB全体が伏せ、Rはブロックできない。KはUに負けて止まり、Uが勝って自己アンタップ。
実カードの全処理順の再現ではない。
"""

import unittest


def run_k(cards, k_power=2500, u_power=4000, r_jari=0):
    """cards: 'L'/'W'列。最初のWで止まる。戻り値: (攻撃回数, Kの伏, Rの伏, Uの伏, Kのパワー)"""
    k_tapped, r_tapped, u_tapped = False, False, True
    attacks = 0
    for card in cards:
        # Kの攻撃先: タップ中のUだけ（Rは闇から攻撃されない等で除外する前提）
        assert not k_tapped and u_tapped and k_power < 3000
        attacks += 1
        k_tapped = True
        if card == "W":
            r_tapped = True  # ビヨンセ型（Uは既に伏）
            # Rは伏せていてブロックできない。KとUのバトル。
            if u_power > k_power:
                u_tapped = False
            return attacks, k_tapped, r_tapped, u_tapped, k_power
        # L: Rが強制ブロック
        assert not r_tapped
        r_tapped = True
        k_wins = k_power > 0  # Rはパワー0
        k_power -= 4000 * r_jari  # Rにジャリ型を付けた場合、Kだけが下がる
        if k_wins:
            k_tapped = False  # エヴォル型
        r_tapped = False  # ラ・バイル型: 勝敗に依らずバトル後に起きる
    raise AssertionError("Wがない")


def noble_marielle_window(power):
    """検証済みの攻撃制限だけで、ノーブルのクロス先を攻撃できるか。"""
    return 2000 < power < 3000


class SelfUntapEntryTest(unittest.TestCase):
    def test_l_loop_needs_no_third_party(self):
        for q in range(5):
            with self.subTest(q=q):
                attacks, k_t, r_t, u_t, _ = run_k("L" * q + "W")
                self.assertEqual(attacks, q + 1)
                self.assertTrue(k_t)      # Wで止まる
                self.assertTrue(r_t)      # ビヨンセで伏せたまま
                self.assertFalse(u_t)     # Uは勝って起きる

    def test_exit_phase_does_not_remember_q(self):
        finals = {run_k("L" * q + "W")[1:] for q in range(5)}
        self.assertEqual(len(finals), 1)  # Rにジャリがなければqはどこにも残らない

    def test_power_memory_cannot_be_decoded_by_one_window(self):
        # Rにジャリ型を付ければ K=2500-4000q と残るが、検証済みの窓(2000,3000)を
        # 通るのは一つのqだけ。5つの出口を選び分けられない。
        for p0 in range(-20000, 20001, 500):
            opened = [q for q in range(5) if noble_marielle_window(p0 - 4000 * q)]
            self.assertLessEqual(len(opened), 1)

    def test_jari_on_r_breaks_the_loop_after_power_drops(self):
        # K=2500, Rのジャリで1回ごとに-4000。2回目の宣言前に-1500になり、
        # Rに勝てず（0以下）ループが止まる。
        with self.assertRaises(AssertionError):
            run_k("LLW", r_jari=1)


if __name__ == "__main__":
    unittest.main()
