"""出口一本化（方向B）の局所検算。

1. ガチンコ・ジャッジは山札を回すだけ（循環語が変わらない）→ 巡回タグは載らない。
2. 固定の4相パイプライン [INC0^e0][INC1^e1][DEC0][DEC1] で、2カウンタ機械の
   INC r / DEC・JZ r / HALT / goto を種類の選び分けなしに表せる（抽象意味論）。
3. 監査.md の到着式（ゼロ枝 6a+7、正の枝 a+6b+7、目印の数）で、
   DECブロックの前進距離は自分の長さの約6倍までに限られる。小さなループは配置が解ける。

カードの層・位相は扱わない（算術と意味論だけ）。
"""
import itertools
import random
import unittest


# ---------- 1. ジャッジは山札を回すだけ ----------

def judge(deck):
    """公式の注釈: 山札の上から1枚目を見せ、それを一番下に置く。"""
    top = deck[0]
    return top, deck[1:] + [top]


def canonical_cycle(deck):
    n = len(deck)
    return min(tuple(deck[i:] + deck[:i]) for i in range(n))


# ---------- 2. 4相パイプライン ----------

def run_minsky(prog, r0, r1, limit=10000):
    pc, regs = 0, [r0, r1]
    for _ in range(limit):
        ins = prog[pc]
        if ins[0] == 'HALT':
            return tuple(regs)
        if ins[0] == 'INC':
            regs[ins[1]] += 1
            pc = ins[2]
        else:  # ('DEC', r, pos, zero)
            r = ins[1]
            if regs[r] > 0:
                regs[r] -= 1
                pc = ins[2]
            else:
                pc = ins[3]
    return None


def compile_pipeline(prog):
    """各命令を (e0, e1, targets) に。targets[(x0, x1)] は x=1 が正の枝。"""
    out = []
    for ins in prog:
        if ins[0] == 'HALT':
            out.append('HALT')
        elif ins[0] == 'INC':
            r, nxt = ins[1], ins[2]
            e = [1, 1]
            e[r] = 2  # +2 してから DEC で -1、相手は +1 -1
            out.append((e[0], e[1], {k: nxt for k in itertools.product((0, 1), repeat=2)}))
        else:
            r, pos, zero = ins[1], ins[2], ins[3]
            e = [1, 1]
            e[r] = 0
            t = {}
            for x0, x1 in itertools.product((0, 1), repeat=2):
                x = x0 if r == 0 else x1
                t[(x0, x1)] = pos if x else zero
            out.append((e[0], e[1], t))
    return out


def run_pipeline(pipe, r0, r1, limit=10000):
    pc, regs = 0, [r0, r1]
    for _ in range(limit):
        ins = pipe[pc]
        if ins == 'HALT':
            return tuple(regs)
        e0, e1, t = ins
        regs[0] += e0
        regs[1] += e1
        res = []
        for r in (0, 1):  # 固定順の二つのDEC相
            if regs[r] > 0:
                regs[r] -= 1
                res.append(1)
            else:
                res.append(0)
        pc = t[tuple(res)]
    return None


def random_program(rng, n):
    prog = []
    for i in range(n - 1):
        if rng.random() < 0.5:
            prog.append(('INC', rng.randrange(2), rng.randrange(n)))
        else:
            prog.append(('DEC', rng.randrange(2), rng.randrange(n), rng.randrange(n)))
    prog.append(('HALT',))
    return prog


# ---------- 3. 到着式と配置 ----------

def arrivals(a, b):
    """入口目印から数えて通過する目印の数（監査.md 819行）。"""
    return 6 * a + 7, a + 6 * b + 7


def solve_self_loop(max_v=40):
    """node0: DEC R0 正→node0 自身, ゼロ→HALTブロック。
    ブロック0 = 入口1 + a + b + pad 個の目印、HALTブロック h 個。
    ゼロ枝は HALT の入口目印へ、正の枝は一周して自分の入口へ。"""
    sols = []
    for a, b, pad, h in itertools.product(range(max_v), range(max_v), range(max_v), range(1, 4)):
        s0 = 1 + a + b + pad
        m = s0 + h
        dz, dp = arrivals(a, b)
        if dz % m == s0 % m and dp % m == 0:
            sols.append((a, b, pad, h, m))
    return sols


class TestJudgeRotates(unittest.TestCase):
    def test_cycle_invariant(self):
        rng = random.Random(1)
        deck = [rng.choice('LW') for _ in range(13)]
        c0 = canonical_cycle(deck)
        for _ in range(200):
            _, deck = judge(deck)
            self.assertEqual(canonical_cycle(deck), c0)


class TestPipeline(unittest.TestCase):
    def test_random_programs_agree(self):
        rng = random.Random(7)
        checked = 0
        for _ in range(400):
            prog = random_program(rng, rng.randrange(2, 7))
            pipe = compile_pipeline(prog)
            for r0, r1 in itertools.product(range(4), repeat=2):
                a = run_minsky(prog, r0, r1, 500)
                b = run_pipeline(pipe, r0, r1, 500)
                self.assertEqual(a, b)
                checked += 1
        self.assertEqual(checked, 6400)

    def test_transfer_loop(self):
        prog = [('DEC', 0, 1, 2), ('INC', 1, 0), ('HALT',)]
        self.assertEqual(run_pipeline(compile_pipeline(prog), 5, 3), (0, 8))


class TestArrival(unittest.TestCase):
    def test_reach_bound(self):
        for a in range(30):
            for b in range(30):
                s = 1 + a + b
                dz, dp = arrivals(a, b)
                self.assertLessEqual(max(dz, dp), 6 * s + 1)

    def test_any_to_any_needs_few_blocks(self):
        # 各ブロックが直前のブロックへ戻れるには 6*s_k+1 >= M - s_(k-1) 程度が要る。
        # n 個の等長ブロック (長さ s, M = n s) では 6s+1 >= (n-1)s が必要 → n <= 7。
        for s in range(5, 40):
            for n in range(2, 12):
                ok = 6 * s + 1 >= (n - 1) * s
                self.assertEqual(ok, n <= 7)

    def test_self_loop_layout_exists(self):
        sols = solve_self_loop()
        self.assertTrue(sols)
        a, b, pad, h, m = sols[0]
        dz, dp = arrivals(a, b)
        self.assertEqual(dp % m, 0)
        self.assertEqual(dz % m, (1 + a + b + pad) % m)

    def test_goto_both_branches_same(self):
        # 両枝を同じ先へ: 6a+7 = a+6b+7 ⇔ 5a = 6b（最小 a=6, b=5）
        a, b = 6, 5
        dz, dp = arrivals(a, b)
        self.assertEqual(dz, dp)


if __name__ == '__main__':
    unittest.main()
