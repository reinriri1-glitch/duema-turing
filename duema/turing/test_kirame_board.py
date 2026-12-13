"""判定2回分のずれだけで停止が選ばれるかを調べる。"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import verify_design as v


class TestReadingBoard(unittest.TestCase):
    def setUp(self):
        self.spec = v.load_design(Path(__file__).parent / "designs/kirame_board.json")
        self.board = v.ReadingBoard(self.spec["roles"], self.spec["effects"], must_attack_creature=True)

    def test_report_without_scanner(self):
        with patch.object(v, "until_l", side_effect=AssertionError), patch.object(
                v, "scan", side_effect=AssertionError), patch.object(v.Deck, "judge", side_effect=AssertionError):
            report = v.verify(self.spec)
        self.assertTrue(report["ok"], report)
        counts = {r["check"]: r["cases"] for r in report["checks"]}
        self.assertEqual(set(counts), v.CHECKS)
        self.assertEqual((counts["deck"], counts["multi_cycle"]), (78, 78))
        self.assertEqual(len(report["unconfirmed"]), 5)

    def test_zero_path(self):
        b = self.board
        b.connect(self.spec)
        for reads, actors in [(5, ["K_halt", "R0", "Z0", "R1", "P", "Z1"]),
                              (12, ["K_halt", "R0", "P", "Z0", "R1", "P", "Z1"]),
                              (15, ["K_halt", "P"])]:
            _, trace = b.play_cycle()
            self.assertEqual([t["openers"][0] for t in trace if t["openers"]], actors)
            self.assertEqual(b.reads, reads)
        self.assertFalse(b.attack_pairs())

    def test_missing_second_judge(self):
        self.spec["effects"].pop()
        self.assertFalse(v.check_deck(self.spec)["ok"])

    def test_wrong_stop_cost(self):
        self.spec["deck"][12] = "A・ザラシー"
        self.assertFalse(v.check_multi_cycle(self.spec)["ok"])

    def test_ignore_exemption(self):
        self.spec["copy_exempt"] = ["予言者クルト"]
        self.spec["deck"][-1] = "予言者クルト"
        self.assertFalse(v.check_copies(self.spec)["ok"])

    def test_bad_cost_source(self):
        self.spec["catalog"]["アセンブラ"]["cost"] = 4
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "bad.json"
            p.write_text(json.dumps(self.spec), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "公式の写し"):
                v.load_design(p)

    def test_nonempty_hand(self):
        self.spec["opponent_hand"] = ["アセンブラ"]
        self.assertFalse(v.check_deck(self.spec)["ok"])

    def test_no_block_required(self):
        next(e for e in self.spec["effects"] if e.get("rule") == "no_block").pop("rule")
        self.assertFalse(v.check_deck(self.spec)["ok"])

    def test_different_orders(self):
        b = self.board
        b.effects.extend(dict(trigger="probe", type=t, targets=["A_sa"]) for t in ("tap", "untap"))
        with self.assertRaisesRegex(ValueError, "誘発順"):
            b.fire("probe")
        self.assertTrue(b.roles["A_sa"]["tapped"])

    def test_zero_in_one_order(self):
        b = self.board
        b.effects.extend(dict(trigger="probe", type="power", targets=["A_sa"], value=n)
                         for n in (5000, -5000))
        with self.assertRaisesRegex(ValueError, "パワー0以下"):
            b.fire("probe")

    def test_cursor_is_part_of_state(self):
        b = self.board
        def move(n):
            b.reads = 2 * b.reads + n
        with self.assertRaisesRegex(ValueError, "山札"):
            b.resolve_orders([1, 2], move, "試験")
        self.assertEqual(b.reads, 0)
