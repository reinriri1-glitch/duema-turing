"""M→G→X の解決順と、入口の出口直後の攻撃可能役を局所模型で検算する。

前提（模型の範囲。実カードの全処理順の再現ではない）:
- 攻撃先は相手プレイヤーかタップ中の相手クリーチャー（総合ルール505.2）。
- 戦男型は「ブロッカーだけを攻撃でき、プレイヤーを攻撃できない」。
- グラン・リエス型は闇から、イロハス型は火から攻撃されない。
- マリエル型: パワー3000以上は攻撃できない。ノーブルはクロス先だけを守る
  （クロス先は2000以下に攻撃されない）。
- マスク: バトルゾーンのタップ中クリーチャー1体につき+1000（両軍）。
"""

from itertools import combinations, permutations
import unittest


# ---------------------------------------------------------------- Mの攻撃時能力

def m_trigger_outcomes(triggers, jx_up, others):
    """Mの攻撃時能力をAが選ぶ全順で解決し、B側でタップされる個体の集合を返す。

    triggers: "hachiko"（A側だけに作用）, "balmagan"（Jxだけが選べる1体タップ）,
              "pure1"（Bが自分のアンタップ個体を最大2体選ぶ）。
    others: Jx以外でPURE1に選べるB側のアンタップ個体。
    """
    results = set()
    for order in permutations(triggers):
        states = [frozenset() if jx_up else frozenset({"Jx"})]
        for trig in order:
            nxt = []
            for tapped in states:
                if trig == "hachiko":
                    nxt.append(tapped)
                elif trig == "balmagan":
                    nxt.append(tapped | {"Jx"})
                elif trig == "pure1":
                    pool = [c for c in ("Jx", *others) if c not in tapped]
                    for pick in combinations(pool, min(2, len(pool))):
                        nxt.append(tapped | set(pick))
            states = nxt
        results.update(states)
    return results


# ---------------------------------------------------------------- Gの回復とXの門

def x_can_attack(power):
    """ノーブルのクロス先Jxへ攻撃でき、マリエルにも止められないか。"""
    return 2000 < power < 3000


def run_g_loop(l_power, others_tapped, base, woken_on_first_block=0):
    """G=0固定、L: ブロック中+4000・ブロック後に起きて+5000。

    others_tapped: G・L以外でループ中ずっと伏せている個体の数。
    woken_on_first_block: M直後は伏せていて、最初のLのブロックで起きる個体の数
                          （Lにタコル型を持たせる案など）。
    戻り値: (各境界でXが開いているか, Gの攻撃回数, 最終L)
    """
    extra = woken_on_first_block
    g_up = True
    gates = []
    attacks = 0
    while True:
        tapped = others_tapped + extra + (0 if g_up else 1)
        gates.append(x_can_attack(base + 1000 * tapped))
        # ギガンディダノス型: Lより小さいパワーのGはBプレイヤーを攻撃できない。
        if not (g_up and 0 >= l_power):
            return gates, attacks, l_power
        attacks += 1
        extra = 0  # 最初のブロックでタコル型が他のガーディアンを起こす
        g_wins = 0 > l_power + 4000
        g_up = g_wins
        l_power += 5000
        if attacks > 100:
            raise RuntimeError("ループが終わらない")


# ---------------------------------------------------------------- 入口と攻撃可能役

def legal_attackers(a_roles, b_roles):
    """a_roles: 名前→(起きているか, 文明, パワー, 戦男型か)
    b_roles: 名前→(タップ中か, ブロッカーか, 守られる文明の集合)
    プレイヤー攻撃は全A役で禁止とする（模型の前提）。"""
    out = set()
    for name, (up, civ, power, only_blockers) in a_roles.items():
        if not up or power >= 3000:
            continue
        for _, (tapped, blocker, protected) in b_roles.items():
            if not tapped or civ in protected:
                continue
            if only_blockers and not blocker:
                continue
            out.add(name)
    return out


def entry_w_exit(stage):
    """段stageで W を読んだ直後、H_W の中継が終わった時点の攻撃可能役。

    J_k の攻撃時に H_kL・H_kW の二体だけを起こす案（入口判定の共用守備役.md）。
    出口役 O_k は理想的に起きるとする。
    """
    a = {
        f"H{stage}L": (True, "闇", 2500, True),   # 未使用のまま起きている
        f"H{stage}W": (False, "火", 2500, True),  # Rへ攻撃済み
        f"J{stage}": (False, "闇", 2400, True),
        f"O{stage}": (True, "光", 2500, False),  # 闇・火以外と仮定
    }
    b = {
        "R": (False, True, {"闇"}),   # 勝って自己アンタップ
        "U": (True, True, {"火"}),    # H_W のスクザミ型で伏せた
        "Uo": (True, True, {"闇", "火"}),  # O_k の専用先として伏せて待つ
    }
    return legal_attackers(a, b)


def entry_tapped_after_exit(q):
    """L^q W で出口O_qを通った後、伏せたまま残る入口役の数（段ごとに別個体）。"""
    tapped = [f"J{k}" for k in range(q + 1)]
    tapped += [f"H{k}L" for k in range(q)]
    tapped += [f"H{q}W", f"O{q}"]
    return len(tapped)


def f0_after_x_with_hachiko(stages):
    """ハチ公型でM以外の全A役が起きた後、XのスクザミでUが伏せたF0。"""
    a = {}
    for k in range(stages):
        a[f"J{k}"] = (True, "闇", 2400, True)
        a[f"H{k}L"] = (True, "闇", 2500, True)
        a[f"H{k}W"] = (True, "火", 2500, True)
    b = {
        "R": (False, True, {"闇"}),
        "U": (True, True, {"火"}),
        "L": (True, True, {"闇", "火"}),
        "Jx": (False, True, {"闇", "火"}),
    }
    return legal_attackers(a, b)


class MTriggerOrderTest(unittest.TestCase):
    def test_hachiko_and_balmagan_commute(self):
        self.assertEqual(
            m_trigger_outcomes(("hachiko", "balmagan"), True, ()),
            {frozenset({"Jx"})},
        )

    def test_pure1_with_at_most_one_other_candidate_is_forced(self):
        for others in ((), ("R",)):
            with self.subTest(others=others):
                outs = m_trigger_outcomes(("hachiko", "balmagan", "pure1"), True, others)
                self.assertEqual(len(outs), 1)

    def test_pure1_with_two_other_candidates_depends_on_order(self):
        outs = m_trigger_outcomes(("hachiko", "balmagan", "pure1"), True, ("R", "U"))
        sizes = {len(s) for s in outs}
        # Bal→PURE1 なら {Jx,R,U}、PURE1→Bal ならJxを含む2体だけ。
        self.assertIn(frozenset({"Jx", "R", "U"}), outs)
        self.assertIn(frozenset({"Jx", "R"}), outs)
        self.assertEqual(sizes, {2, 3})

    def test_three_other_candidates_also_split(self):
        outs = m_trigger_outcomes(("balmagan", "pure1"), True, ("R", "U", "Uo"))
        self.assertGreater(len(outs), 1)


class GLoopMaskTest(unittest.TestCase):
    def test_constant_tapped_set_opens_x_only_at_the_end(self):
        for z0 in range(0, 6):
            base = 1500 - 1000 * z0
            for q in range(0, 21):
                with self.subTest(z0=z0, q=q):
                    gates, attacks, l_final = run_g_loop(-3500 - 5000 * q, z0, base)
                    self.assertEqual(attacks, q + 1)
                    self.assertEqual(l_final, 1500)
                    self.assertEqual(gates, [False] * (q + 1) + [True])

    def test_tacol_wake_on_first_block_opens_x_before_g(self):
        # M直後にCなどが伏せ、Lの最初のブロックで起きると、境界0でXが開く。
        z0 = 2
        base = 1500 - 1000 * z0
        gates, _, _ = run_g_loop(-8500, z0, base, woken_on_first_block=1)
        self.assertTrue(gates[0])

    def test_calibrating_with_the_extra_one_closes_x_forever(self):
        z0 = 2
        base = 1500 - 1000 * (z0 + 1)
        gates, _, _ = run_g_loop(-8500, z0, base, woken_on_first_block=1)
        self.assertFalse(any(gates))

    def test_too_many_tapped_hits_marielle(self):
        # 較正より2体多いと3500でマリエルに止まり、Gの最終後も閉じたまま。
        gates, _, _ = run_g_loop(-3500, 4, 1500 - 1000 * 2)
        self.assertFalse(any(gates))


class EntryAndF0Test(unittest.TestCase):
    def test_w_exit_leaves_unused_h_l_open(self):
        for stage in range(5):
            with self.subTest(stage=stage):
                # 意図は O_k→Uo だけ。未使用の H_kL が伏せた U を攻撃できる。
                self.assertEqual(entry_w_exit(stage), {f"O{stage}", f"H{stage}L"})

    def test_entry_residue_differs_between_dec_r0_and_r1(self):
        self.assertEqual(entry_tapped_after_exit(1), 5)  # LW  = DEC R0
        self.assertEqual(entry_tapped_after_exit(2), 7)  # LLW = DEC R1
        self.assertNotEqual(entry_tapped_after_exit(1), entry_tapped_after_exit(2))

    def test_hachiko_f0_opens_every_dark_entry_role(self):
        for stages in (1, 5):
            with self.subTest(stages=stages):
                got = f0_after_x_with_hachiko(stages)
                expect = {f"J{k}" for k in range(stages)} | {f"H{k}L" for k in range(stages)}
                self.assertEqual(got, expect)
                self.assertGreater(len(got), 1)


if __name__ == "__main__":
    unittest.main()
