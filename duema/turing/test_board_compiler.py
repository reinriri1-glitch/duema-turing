"""入力に依存しない山札変換と、変換できない分岐の検査。"""

import unittest
from unittest.mock import patch

import verify_design as v
from board_compiler import EXAMPLES, compile_board, layout


class TestCompiler(unittest.TestCase):
    def test_programs(self):
        for program, size in zip(EXAMPLES.values(), [14, 28, 28]):
            with self.subTest(program=program), patch.object(v, "scan", side_effect=AssertionError), \
                    patch.object(v, "until_l", side_effect=AssertionError), \
                    patch.object(v.Deck, "judge", side_effect=AssertionError):
                spec = compile_board(program)
                self.assertEqual(len(spec["deck"]), size)
                spec["program"].update(r0_range=3, r1_range=3, samples=1)
                report = v.verify(spec)
                self.assertTrue(report["ok"], report)
                self.assertEqual({r["check"] for r in report["checks"] if r["cases"]}, v.CHECKS)

    def test_transfer(self):
        spec = compile_board([["DEC", 0, 1, 2], ["INC", 1, 0], ["HALT"]])
        original = v.load_design(v.ROOT / "duema/turing/designs/kirame_board.json")
        self.assertEqual(spec["deck"], original["deck"])
        for key in ("roles", "effects", "opponent_deck"):
            self.assertEqual(spec[key], original[key])

    def test_collision(self):
        program = [["INC", 0, 1], ["DEC", 1, 1, 2], ["HALT"]]
        with self.assertRaisesRegex(ValueError, "配置なし"):
            compile_board(program)
        for n in (29, 40, 101):
            with self.assertRaisesRegex(ValueError, "衝突"):
                layout(program, n, False)

    def test_wrong_branch(self):
        spec = compile_board(EXAMPLES["R0を空にする"])
        spec["deck"][12] = spec["deck"][0]
        self.assertFalse(v.check_deck(spec)["ok"])

    def test_wrong_register(self):
        spec = compile_board(EXAMPLES["R1にR0の2倍を足す"])
        spec["program"].update(r0_range=2, r1_range=1)
        spec["deck"][25] = spec["deck"][0]
        self.assertFalse(v.check_multi_cycle(spec)["ok"])

    def test_bad_instruction(self):
        for program in ([], [["INC", 2, 0]], [["DEC", 1, 0, -1]], [["INC", 0, 1]], [["HALT", 0]]):
            with self.assertRaises(ValueError):
                compile_board(program)

    def test_no_false_halt(self):
        spec = compile_board([["INC", 1, 0]])
        spec["program"]["deck_limit"] = 4
        self.assertIn("deck_limit", v.check_deck(spec)["counterexample"]["reason"])

    def test_immediate_halt(self):
        spec = compile_board([["HALT"]])
        spec["program"].update(r0_range=2, r1_range=2)
        self.assertTrue(v.check_multi_cycle(spec)["ok"])
