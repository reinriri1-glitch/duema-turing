"""DEC四出口でM直前に伏せている役の数（DEC固有の役だけ）を模型で数える。

採る版（DEC固有の役。入口と共通区間はここで数えない）:
- DEC R0: 監査.md 537〜563行の「1だけ減らす」版。A: D,Z,E,H,Q0,Q1。B: Rd,S,T,Uq。
  D・Z・E・Q0・Q1は勝って自己アンタップ、Hは伏せたまま。Rd・T・Uqは勝って自己アンタップ。
- DEC R1: 引き継ぎv3 7章の候補(b)+(e)。A: Y,Mid。B: Zero,Dec。
  未確定の位相は None とし、数えずに「未確定」として返す。
- 入口のWでビヨンセが相手全体をタップする（公式本文）。したがってDECの入口では
  B側のDEC固有の役は全員伏から始まる（入口の単一中継と命令境界.md）。
"""

import unittest

A_R0 = ("D", "Z", "E", "H", "Q0", "Q1")
B_R0 = ("Rd", "S", "T", "Uq")
A_R1 = ("Y", "Mid")
B_R1 = ("Zero", "Dec")

# 命令境界でのA側DEC役の位相（True=伏）。R0は監査.md 537〜545行。
A_BOUNDARY = {"D": False, "Z": False, "E": False, "H": True, "Q0": False, "Q1": False,
              "Y": True, "Mid": True}


def exit_state(path, retap_rule=False):
    """path: 'R0zero','R0pos','R1zero','R1pos'。戻り値: 役→伏(True)/起(False)/None。"""
    a = dict(A_BOUNDARY)
    b = {name: True for name in B_R0 + B_R1}  # ビヨンセ後
    if path == "R0pos":
        # D→Rd（効果バトルT）、Z→S、H→S、Q1→Uq。勝者は起きる。
        b["Rd"] = False
        b["T"] = False
        b["Uq"] = False
    elif path == "R0zero":
        # E→T、H→Rd、Q0→Uq。
        b["T"] = False
        b["Rd"] = False
        b["Uq"] = False
    elif path == "R1zero":
        a["Y"] = None      # Yの勝利後の位相は資料にない
    elif path == "R1pos":
        b["Zero"] = False  # Zeroが勝って自己アンタップ（候補b）
        a["Y"] = None
        a["Mid"] = True    # Midは攻撃して伏
        b["Dec"] = None
    if retap_rule and path.startswith("R0"):
        # 最後の攻撃（Q0/Q1）にスクザミ型を付け、Uqの自己アンタップを外す案。
        for name in ("Rd", "T", "Uq"):
            b[name] = True
    return a, b


def count(path, retap_rule=False):
    a, b = exit_state(path, retap_rule)
    states = list(a.values()) + list(b.values())
    known = sum(1 for s in states if s is True)
    unknown = sum(1 for s in states if s is None)
    return known, unknown


def legal_right_after_entry(n):
    """入口直後（DEC固有の役はA境界・B全伏）に開くR0の役。

    D: 通常攻撃先はRdだけ、x=3-4n（1000単位）。マリエルで3000以上は不可。
    E: Tだけ（ノーブル付き）、e=2.5+16n。2000<e<3000のときだけ。
    Q0: Uqだけ（ノーブル付き）、入口で2500。
    """
    b_tapped = {name: True for name in B_R0}
    out = set()
    x = 3 - 4 * n
    e = 2.5 + 16 * n
    if b_tapped["Rd"] and x < 3:
        out.add("D")
    if b_tapped["T"] and 2 < e < 3:
        out.add("E")
    if b_tapped["Uq"] and 2 < 2.5 < 3:
        out.add("Q0")
    return out


class DecExitCountTest(unittest.TestCase):
    def test_r0_branches_agree(self):
        self.assertEqual(count("R0zero"), count("R0pos"))
        self.assertEqual(count("R0zero"), (6, 0))  # H, Y, Mid, S, Zero, Dec

    def test_r0_and_r1_differ_by_three_r0_receivers(self):
        r0, _ = count("R0zero")
        r1, unk = count("R1zero")
        self.assertEqual(r1 - r0, 3 - 1)  # Rd,T,Uq の3差。R1側はYが未確定で1減る
        self.assertEqual(unk, 1)

    def test_r1_branches_unresolved(self):
        self.assertNotEqual(count("R1zero"), count("R1pos"))

    def test_retap_rule_equalizes_r0_receivers(self):
        r0 = count("R0zero", retap_rule=True)
        self.assertEqual(r0, count("R0pos", retap_rule=True))
        a, b = exit_state("R0zero", retap_rule=True)
        a1, b1 = exit_state("R1zero")
        self.assertEqual({k: b[k] for k in B_R0}, {k: b1[k] for k in B_R0})

    def test_beyonce_opens_r0_in_every_instruction(self):
        for n in range(0, 33):
            with self.subTest(n=n):
                opened = legal_right_after_entry(n)
                self.assertIn("Q0", opened)
                self.assertIn("D" if n > 0 else "E", opened)
                self.assertGreaterEqual(len(opened), 2)


if __name__ == "__main__":
    unittest.main()
