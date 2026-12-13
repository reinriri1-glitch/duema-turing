"""Kの破壊と蘇生を、実際の攻撃列で確かめる。"""

import unittest
from pathlib import Path

from verify_design import RevivalBoard, check_phase, load_design, verify


class TestRevival(unittest.TestCase):
    def setUp(self):
        self.spec = load_design(Path(__file__).parent / "designs/kirame_revive.json")
        self.effects = self.spec["effects"]

    def test_transfer(self):
        report = verify(self.spec)
        self.assertTrue(report["ok"], report)
        self.assertEqual(len(report["checks"]), 9)

    def test_reset_and_halt(self):
        board = RevivalBoard(self.spec["roles"], self.effects, must_attack_creature=True)
        board.attack("K_halt", "L")
        self.assertFalse(board.roles["K_halt"]["alive"])
        self.assertEqual(board.mates(), 2)
        self.assertEqual(board.attack_pairs(), [["R0", "B_test"]])
        board.roles["K_halt"]["mods"] = 1000
        for name in ("R0", "Z0", "R1", "Z1"):
            board.attack(name, "L" if name.startswith("R") else None)
        self.assertEqual(board.mates(), 3)
        self.assertEqual(board.attack_pairs(), [["K_halt", "B_test"]])
        self.assertEqual(board.power(board.roles["K_halt"]), 5000)
        self.assertTrue(board.attack("K_halt", "W"))
        self.assertEqual(board.power(board.roles["K_halt"]), 17000)
        self.assertEqual(board.attack_pairs(), [])

    def test_other_candidates(self):
        grave = next(e for e in self.effects if e["type"] == "revive")["initial_graveyard"]
        grave.extend([dict(name="高コスト", cost=8), dict(name="進化", cost=3, evolution=True)])
        self.assertTrue(check_phase(self.spec, "attack_pairs")["ok"])
        for cost in (3, 7):
            grave.append(dict(name="別の候補", cost=cost))
            self.assertFalse(check_phase(self.spec, "attack_pairs")["ok"])
            grave.pop()

    def test_no_speed(self):
        self.effects[:] = [e for e in self.effects if e["type"] != "speed"]
        self.assertFalse(check_phase(self.spec, "attack_pairs")["ok"])

    def test_protected_halt(self):
        next(e for e in self.effects if e.get("field") == "protected")["targets"].append("K_halt")
        self.assertFalse(check_phase(self.spec, "attack_pairs")["ok"])

    def test_reverse_wake_order(self):
        self.effects.reverse()
        self.assertTrue(check_phase(self.spec, "attack_pairs")["ok"])
