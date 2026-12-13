"""グッチー型の局所ジャッジで、ビヨンセの全体タップを置き換える入口の局所検算。

R: ブロッカー、ピエール型（強制ブロック）、グッチー型（ブロック時にBのジャッジ、Bが勝てば
   自身をアンタップ）、パワー0（永遠の無型）、デスマーチ型1件、勝利時自己アンタップ、闇から攻撃されない。
U: ブロッカー、火から攻撃されない、自己アンタップなし、9000+5000b。
K: 闇、戦男型、宣言2500・攻撃中+6000、エヴォル型（勝利時自己アンタップ）。
HW: 火、戦男型、宣言2500、補正なし。Rが伏せている時だけ攻撃先を持つ。
B側の他の役（Rd・T・Uqなど）はブロッカーなら闇・火から攻撃されないとし、位相に触れない。
ジャッジ: A札 L=コスト3以下、W=コスト7以上、B札4/6。Bが勝つのは A=L のときだけ。
実カードの全処理順の再現ではない。
"""

import unittest


def k_targets(st):
    # Kは闇: Rは闇から攻撃されない。タップ中のブロッカーUだけ。
    return ["U"] if st["U"] else []


def hw_targets(st):
    # HWは火: Uは火から攻撃されない。タップ中のRだけ。
    return ["R"] if st["R"] else []


def legal(st):
    out = {}
    if not st["K"] and k_targets(st):
        out["K"] = k_targets(st)
    if not st["HW"] and hw_targets(st):
        out["HW"] = hw_targets(st)
    return out


def after_w_state(q):
    """L^q W を読んだ直後（Kが最後のジャッジ攻撃を終えた時点）の位相。"""
    st = {"K": False, "HW": False, "R": False, "U": True, "Rd": False, "T": False}
    for card in "L" * q + "W":
        assert legal(st) == {"K": ["U"]}, legal(st)
        st["R"] = True            # Rの強制ブロック
        if card == "L":
            st["R"] = False       # グッチー型: Bが勝ってアンタップ
        assert 2500 + 6000 - 4000 > 0  # KがR(0)に勝つ
        st["K"] = False           # エヴォル型
    return st


def judged_cards(order, q):
    """W後にKとHWのどちらを先に攻撃させるかで、読まれるジャッジ札の数がどう変わるか。"""
    st = after_w_state(q)
    read = q + 1
    for role in order:
        if role == "HW":
            st["HW"] = True
            st["R"] = False       # Rが勝って自己アンタップ
        else:
            st["K"] = True
            if not st["R"]:
                read += 1         # Rが起きていればブロックしてジャッジ札をもう1枚読む
    return read


class GucchiEntryTest(unittest.TestCase):
    def test_l_stages_are_unique_and_local(self):
        for q in range(5):
            with self.subTest(q=q):
                st = after_w_state(q)
                self.assertEqual((st["Rd"], st["T"]), (False, False))  # 他の受け役に触れない

    def test_after_w_two_attackers_open(self):
        for q in range(5):
            with self.subTest(q=q):
                self.assertEqual(legal(after_w_state(q)), {"K": ["U"], "HW": ["R"]})

    def test_order_changes_cards_read(self):
        for q in range(5):
            with self.subTest(q=q):
                self.assertEqual(judged_cards(("K", "HW"), q), q + 1)
                self.assertEqual(judged_cards(("HW", "K"), q), q + 2)


def attack_window(power, lower_bounds, mariel=True):
    """全体型の「攻撃できない」制限だけで攻撃できるか。lower_bounds: Xを含む「X以下は不可」。"""
    if mariel and power >= 3000:
        return False
    return all(power > x for x in lower_bounds)


class ThresholdWindowTest(unittest.TestCase):
    def test_4000_and_5000_leave_no_window_under_marielle(self):
        for lb in (4000, 5000):
            self.assertFalse(any(attack_window(p, [lb]) for p in range(-20000, 20001, 100)))

    def test_without_marielle_gates_are_nested(self):
        # 上限がなければ「X以下は不可」の集合は入れ子。パワーが大きいほど開く役が増え、
        # 5つの出口のうち一つだけを開く窓は作れない。
        bounds = [2000, 4000, 5000]
        for p in range(-20000, 20001, 500):
            opened_by = [b for b in bounds if p > b]
            self.assertEqual(opened_by, bounds[:len(opened_by)])

    def test_noble_marielle_is_the_only_window(self):
        ok = [p for p in range(-20000, 20001, 100) if attack_window(p, [2000])]
        self.assertEqual((min(ok), max(ok)), (2100, 2900))


if __name__ == "__main__":
    unittest.main()
