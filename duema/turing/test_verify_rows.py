import unittest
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

    def test_stock_and_boundary(self):
        self.assertEqual(physical("WLWWL", Counter("CERWL")), bytes([3, 2, 9, 4, 1]))
        with self.assertRaises(ValueError):
            physical("WLWWL", Counter("CERLL"))
        with self.assertRaises(ValueError):
            decode([16, 2])
