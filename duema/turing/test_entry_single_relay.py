"""入口の段ごとに中継役を一体にした案（入口の単一中継と命令境界.md）の局所検算。

模型の前提（実カードの全処理順の再現ではない）:
- 攻撃先は相手プレイヤーかタップ中の相手クリーチャー（総合ルール505.2）。A役は全員プレイヤー攻撃不可。
- 戦男型: ブロッカーだけを攻撃できる。マリエル型: 3000以上は攻撃不可。
- ノーブルをUにクロス: 2000以下はUを攻撃できない。
- 保護: R=闇から、Lb=闇・火から、Nb=火から攻撃されない。
- J_kの攻撃でH_kだけ、H_kの勝ちでJ_(k+1)だけ、負けでO_kだけが起きる（理想の起動。実カード未特定）。
"""

import unittest

STAGES = 5


def b_power(name, b):
    return {"R": 10000 + 5000 * b, "U": 0, "Uo": 4000 + 5000 * b,
            "Lb": 1500, "Nb": 1500}[name]


B_SPEC = {
    # name: (blocker, protected civs, noble crossed, cost, self untap on win)
    "R": (True, {"闇"}, False, 6, True),
    "U": (True, set(), True, 5, True),
    "Uo": (False, set(), False, 5, True),  # 非ブロッカー。戦男型のJ/Hは攻撃できない
    "Lb": (True, {"闇", "火"}, False, 5, False),
    "Nb": (False, {"火"}, False, 7, False),
}

A_SPEC = {
    # kind: (civ, declare power, only blockers, unblockable, attack bonus)
    "J": ("闇", 2400, True, False, 0),
    "H": ("火", 2500, True, True, 6000),
    "O": ("火", 1500, False, True, 0),
}


def initial_state():
    a = {f"{k}{i}": True for k in "JHO" for i in range(STAGES)}  # True=伏
    a["J0"] = False
    b = {"R": False, "U": True, "Uo": False, "Lb": True, "Nb": True}
    return a, b


def targets(attacker, b_tapped):
    civ, power, only_blockers, _, _ = A_SPEC[attacker[0]]
    out = []
    for name, tapped in b_tapped.items():
        blocker, protected, noble, _, _ = B_SPEC[name]
        if not tapped or civ in protected:
            continue
        if only_blockers and not blocker:
            continue
        if noble and power <= 2000:
            continue
        out.append(name)
    return out


def legal(a_tapped, b_tapped):
    res = {}
    for role, tapped in a_tapped.items():
        if tapped or A_SPEC[role[0]][1] >= 3000:
            continue
        t = targets(role, b_tapped)
        if t:
            res[role] = t
    return res


def attack(role, target, a, b, bonus_b, beyonce=False):
    """1回の攻撃。戻り値: 攻撃側が勝ったか。"""
    kind = role[0]
    civ, power, _, unblockable, plus = A_SPEC[kind]
    a[role] = True
    if beyonce:
        for name in b:
            b[name] = True
    if kind == "H":  # スクザミ型: 攻撃先を選んだ後、コスト5以下を全タップ
        for name, spec in B_SPEC.items():
            if spec[3] <= 5:
                b[name] = True
    defender = target
    # Rのピエール型: 起きていて、攻撃がブロック可能なら必ずブロック。
    if not unblockable and not b["R"]:
        defender = "R"
        b["R"] = True
    atk = power + plus
    if defender == "U":  # Uのデスマーチ型
        atk -= 4000
    dfn = b_power(defender, bonus_b)
    attacker_wins = atk > dfn
    if not attacker_wins and B_SPEC[defender][4]:
        b[defender] = False
    return attacker_wins, defender


def run_entry(cards, bonus_b):
    """cards: 'L'/'W' の列。最初のWで出口。各手番の攻撃可能役と終了状態を返す。"""
    a, b = initial_state()
    log = []
    for k, card in enumerate(cards):
        lg = legal(a, b)
        log.append(lg)
        assert lg == {f"J{k}": ["U"]}, (k, lg)
        a[f"H{k}"] = False  # J_kの攻撃時にH_kだけ起きる
        _, blocked_by = attack(f"J{k}", "U", a, b, bonus_b, beyonce=(card == "W"))
        assert blocked_by == ("R" if card == "L" else "U")
        lg = legal(a, b)
        log.append(lg)
        want = "U" if card == "L" else "R"
        assert lg == {f"H{k}": [want]}, (k, card, lg)
        h_wins, _ = attack(f"H{k}", want, a, b, bonus_b)
        assert h_wins == (card == "L")
        if card == "L":
            a[f"J{k + 1}"] = False
            continue
        a[f"O{k}"] = False
        lg = legal(a, b)
        log.append(lg)
        assert lg == {f"O{k}": ["Uo"]}, (k, lg)
        o_wins, _ = attack(f"O{k}", "Uo", a, b, bonus_b)
        assert not o_wins
        return a, b, log
    raise AssertionError("Wがない")


class SingleRelayEntryTest(unittest.TestCase):
    def test_every_exit_has_one_attacker_at_each_step(self):
        for q in range(STAGES):
            for bonus_b in range(21):
                with self.subTest(q=q, b=bonus_b):
                    _, _, log = run_entry("L" * q + "W", bonus_b)
                    self.assertTrue(all(len(step) == 1 for step in log))

    def test_boundary_phase_is_path_independent(self):
        finals = set()
        for q in range(STAGES):
            for bonus_b in range(21):
                a, b, _ = run_entry("L" * q + "W", bonus_b)
                finals.add((tuple(sorted(a.items())), tuple(sorted(b.items()))))
        self.assertEqual(len(finals), 1)
        a, b = dict(finals.pop()[0]), None
        self.assertTrue(all(a.values()))  # 入口役15体がすべて伏

    def test_b_side_returns_to_entry_phase(self):
        for q in range(STAGES):
            _, b, _ = run_entry("L" * q + "W", 3)
            self.assertEqual(
                b, {"R": False, "U": True, "Uo": False, "Lb": True, "Nb": True})

    def test_u_zero_with_deathmarch_separates_j_and_h(self):
        # J: 2400-4000 < 0 でUに負け、H: 8500-4000 > 0 でUに勝つ。Rには常に両方負ける。
        for bonus_b in range(41):
            self.assertLess(2400 - 4000, 0)
            self.assertGreater(8500 - 4000, 0)
            self.assertLess(8500, b_power("R", bonus_b))

    def test_hachiko_still_opens_many_at_f0(self):
        a, b, _ = run_entry("LW", 0)
        for role in a:
            a[role] = False  # ハチ公型でM以外全員起きる
        b["U"] = True  # XのスクザミでUを伏せたF0
        opened = legal(a, b)
        self.assertEqual(set(opened), {f"J{i}" for i in range(5)} | {f"H{i}" for i in range(5)})


if __name__ == "__main__":
    unittest.main()
