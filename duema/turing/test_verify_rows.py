import unittest
from unittest.mock import patch
from row_tape import Network
from verify_design import verify
from verify_rows import physical, decode
from collections import Counter


class Integration(unittest.TestCase):
    def test_halt_and_unreachable(self):
        spec = dict(model="evolved_rows", program=[["HALT"], ["HALT"]],
                    runs=[dict(input=[1, 2], output=[1, 2], limit=100)])
        self.assertTrue(verify(spec)["ok"])
        spec["runs"][0]["output"][1] = 3
        self.assertFalse(verify(spec)["ok"])
        spec["runs"][0].update(output=[1, 2], limit=1)
        self.assertFalse(verify(spec)["ok"])

    def test_history_only_mutation_in_verify(self):
        spec = dict(model="evolved_rows", program=[["INC", 0, 1], ["HALT"]],
                    runs=[dict(input=[0, 0], output=[1, 0], limit=10000)])
        inc = Network.inc
        with patch.object(Network, "inc", lambda net, tail, p: inc(net, tail, 5*p)):
            report = verify(spec)
        self.assertFalse(report["ok"])
        reason = report["checks"][-1]["counterexample"]["理由"]
        self.assertIn("命令1の境界の符号値", reason)
        self.assertIn("実際 10、期待 2", reason)

    def test_stock_and_boundary(self):
        self.assertEqual(physical("WLWWL", Counter("CERWL")), bytes([3, 2, 9, 4, 1]))
        with self.assertRaises(ValueError):
            physical("WLWWL", Counter("CERLL"))
        with self.assertRaises(ValueError):
            decode([16, 2])
