"""減算と本来の攻撃を取り違えたら反例になることを確かめる。"""

import itertools
import unittest
from pathlib import Path

from verify_design import SplitBoard, check_doubled_transfer, load_design, verify


class TestSplit(unittest.TestCase):
    def setUp(self):
        self.spec = load_design(Path(__file__).parent / "designs/kirame_split.json")
        self.effects = self.spec["effects"]
        self.board = SplitBoard(self.spec["roles"], self.effects, must_attack_creature=True)

    def test_report(self):
        report = verify(self.spec)
        self.assertTrue(report["ok"], report)
        self.assertEqual(len(report["checks"]), 9)
        self.assertEqual(len(report["unconfirmed"]), 6)
        for row in report["checks"]:
            if row["check"] in ("deck", "multi_cycle"):
                self.assertEqual(row["cases"], 78)

    def test_k_destruction_orders(self):
        wakes = [e for e in self.effects if e.get("trigger") == "destroyed" and e["actor"] == "K_halt"]
        self.assertEqual(len(wakes), 3)
        for order in itertools.permutations(wakes):
            b = SplitBoard(self.spec["roles"], [e for e in self.effects if e not in wakes] + list(order),
                           must_attack_creature=True)
            b.attack("K_halt", "L")
            self.assertEqual(b.attack_pairs(), [["R0", "B_test"]])
            self.assertFalse(b.roles["P"]["tapped"])
            self.assertEqual(b.power(b.roles["P"]), 1500)

    def test_extra_win_is_not_main_win(self):
        b = self.board
        b.attack("K_halt", "L")
        self.assertFalse(b.attack("R0", "L"))
        self.assertEqual(b.power(b.roles["R0"]), 5000)
        self.assertEqual(b.attack_pairs(), [["Z0", "B_test"]])
        self.assertFalse(b.roles["B_jari"]["tapped"])

    def test_giran_returns_and_wakes_p(self):
        b = self.board
        old = b.roles["B_test"]
        b.attack("K_halt", "L")
        self.assertTrue(b.attack("R0", "W"))
        self.assertEqual(b.power(b.roles["R0"]), 13000)
        self.assertIsNot(old, b.roles["B_test"])
        self.assertEqual(b.power(b.roles["B_test"]), 6000)
        self.assertEqual(b.attack_pairs(), [["P", "B_test"]])

    def test_priority_missing_or_ambiguous(self):
        priority = next(e for e in self.effects if e["type"] == "priority")
        self.effects.remove(priority)
        self.board.attack("K_halt", "L")
        with self.assertRaisesRegex(ValueError, "追加バトルの候補"):
            self.board.attack("R0", "L")
        self.effects.extend([priority, dict(priority, provider="B_test")])
        self.assertFalse(check_doubled_transfer(self.spec, "multi_cycle")["ok"])

    def test_maria_taps_dark_jari(self):
        self.board.roles["B_jari"]["light"] = False
        self.board.attack("K_halt", "L")
        self.board.attack("R0", "L")
        self.assertIn(["Z0", "B_jari"], self.board.attack_pairs())

    def test_order_matters(self):
        # W先なら勝つが、ジャリ先なら負けて寝たままになるようにして順序依存を作る。
        b = self.board
        b.roles["B_jari"]["base"] = 6000
        b.roles["R0"]["untap_on_win"] = True
        b.attack("K_halt", "L")
        with self.assertRaisesRegex(ValueError, "誘発順"):
            b.attack("R0", "W")

    def test_unprotected_jari(self):
        self.board.roles["B_jari"]["protected"] = False
        self.board.attack("K_halt", "L")
        with self.assertRaisesRegex(ValueError, "継続"):
            self.board.attack("R0", "W")

    def test_halt_consumes_last_l(self):
        b = self.board
        b.attack("K_halt", "W")
        self.assertEqual(b.attack_pairs(), [["P", "B_test"]])
        self.assertFalse(b.attack("P", "L"))
        self.assertEqual(b.attack_pairs(), [])
        self.spec["deck"][19] = "W"
        self.assertFalse(check_doubled_transfer(self.spec, "deck")["ok"])
