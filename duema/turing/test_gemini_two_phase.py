"""Gemini 案1（2相交互サイクルと21枚の転送ループ）の検算。

到着式はメモの式を使わず、監査.md の各役の規則で札を1枚ずつ回して数える。
- ジャッジは山札の上の1枚を見せて一番下へ置くだけ（出口一本化の符号化.md 3節）。
- 入口の HALT 判定: 1枚読む。W なら停止。
- INC 相と読み飛ばし S: W なら勝って自己アンタップで続け、L で止まる（監査.md 827行）。
- DEC: 正なら1減らして札を1枚回す（メモ 1.2 の3）。ゼロなら回さない。
- 走査役 P: 監査.md 771〜773行の単発ジャッジ版の数値。読込は 2500 から始め、W で −20000、
  区切りの L で −24000 して止まる。走査は W で +4000、L で ±0。バトル時は
  ジョー・リザード +3000 とデスマーチ2件 −8000 で C(0) と比べ、勝てば次はマリエルで宣言できない。

カードの位相（誰が攻撃できるか）はここでは扱わない。それは test_gemini_mask_phase.py。
"""
import itertools
import random
import unittest
from collections import deque

from test_single_exit_encoding import random_program, run_minsky


class Deck:
    """W に目印番号を振った循環山札。最後に回った W の番号が到着位置。"""

    def __init__(self, cards):
        self.q = deque()
        idx = 0
        for c in cards:
            if c == 'W':
                self.q.append(('W', idx))
                idx += 1
            else:
                self.q.append(('L', None))
        self.M = idx
        self.last = None

    def start_after(self, marker):
        while not (self.q[0] == ('W', marker)):
            self.q.rotate(-1)
        self.judge()

    def judge(self):
        c = self.q.popleft()
        self.q.append(c)
        if c[0] == 'W':
            self.last = c[1]
        return c[0]


def read_until_L(deck):
    """勝って自己アンタップで続け、最初の L で止まる役（INC 相・S）。読んだ W の数を返す。"""
    n = 0
    while deck.judge() == 'W':
        n += 1
    return n


def run_P(deck):
    """走査役 P（監査.md 771〜773行の数値）。止まった時の P と、勝った回数を返す。"""
    p = 2500
    while True:  # 読込
        if deck.judge() == 'W':
            p -= 20000
        else:
            p -= 24000
            break
    wins = 0
    while p < 3000:  # マリエル: 3000以上は宣言できない
        if deck.judge() == 'W':
            p += 4000
        if p + 3000 - 8000 > 0:  # C は 0 固定
            wins += 1
    return p, wins


def half_cycle(deck, regs, r):
    """一つの半周期。'HALT' か、DEC の枝（1=正、0=ゼロ）を返す。"""
    if deck.judge() == 'W':
        return 'HALT'
    regs[r] += read_until_L(deck)  # INC 相
    if regs[r] > 0:
        regs[r] -= 1
        assert deck.judge() == 'L', 'DEC の正の枝で消費する札が L でない'
        branch = 1
    else:
        branch = 0
    read_until_L(deck)  # 読み飛ばし S
    p, wins = run_P(deck)
    assert p == 6500 and wins == 1
    return branch


def block(e, a, b, pad=0):
    return ['W', 'L'] + ['W'] * e + ['L', 'L'] + ['W'] * a + ['L'] + ['W'] * b + ['L'] + ['W'] * pad


class TestArrivalFormula(unittest.TestCase):
    def test_against_card_level_rules(self):
        """W|L|W^e L|L|W^a L W^b L の後ろに任意の札を置いても、到着は式どおり。"""
        rng = random.Random(12)
        checked = 0
        for e, a, b in itertools.product(range(3), range(6), range(6)):
            for _ in range(15):
                filler = [rng.choice('WL') for _ in range(rng.randrange(0, 12))]
                cards = block(e, a, b) + filler
                for reg in range(3):
                    deck = Deck(cards)
                    deck.start_after(0)
                    regs = [reg, 0]
                    branch = half_cycle(deck, regs, 0)
                    if reg + e == 0:
                        self.assertEqual(branch, 0)
                        want = e + 6 * a + 7
                        self.assertEqual(regs[0], 0)
                    else:
                        self.assertEqual(branch, 1)
                        want = e + a + 6 * b + 7
                        self.assertEqual(regs[0], reg + e - 1)
                    self.assertEqual(deck.last, want % deck.M)
                    checked += 1
        self.assertEqual(checked, 3 * 6 * 6 * 15 * 3)

    def test_e_positive_never_zero_branch(self):
        """e>=1 ならゼロ枝に来ないので、a は跳び先に効かない（メモの副産物）。"""
        for e, a, b, reg in itertools.product((1, 2), range(5), range(5), range(4)):
            deck = Deck(block(e, a, b, pad=3))
            deck.start_after(0)
            regs = [reg, 0]
            self.assertEqual(half_cycle(deck, regs, 0), 1)
            self.assertEqual(deck.last, (e + a + 6 * b + 7) % deck.M)


# ---------- 21枚の転送ループ ----------

NODE0 = ['W', 'L', 'L', 'L', 'L', 'W', 'L']             # DEC R0, e=0 a=0 b=1
NODE1 = ['W', 'L', 'W', 'W', 'L', 'L', 'L', 'L', 'W', 'W']  # INC R1, e=2 a=0 b=0 pad=2
HALT = ['W', 'W', 'W', 'W']
DECK21 = NODE0 + NODE1 + HALT


def run_deck21(r0, r1, limit=1000):
    deck = Deck(DECK21)
    deck.start_after(0)
    regs, phase = [r0, r1], 0
    entries = [(0, 0)]  # (入口の目印, 相)
    for _ in range(limit):
        res = half_cycle(deck, regs, phase)
        if res == 'HALT':
            return tuple(regs), entries
        phase ^= 1
        entries.append((deck.last, phase))
    return None, entries


class TestTransferLoop21(unittest.TestCase):
    def test_shape(self):
        self.assertEqual(len(DECK21), 21)
        self.assertEqual(DECK21.count('W'), 11)

    def test_computes_and_halts(self):
        for r0, r1 in itertools.product(range(13), range(6)):
            out, entries = run_deck21(r0, r1)
            self.assertEqual(out, (0, r0 + r1))
            # R0 相は必ず目印0（Node 0）、R1 相は目印2（Node 1）か7（HALT）に入る
            for marker, phase in entries:
                self.assertIn((marker, phase), {(0, 0), (2, 1), (7, 1)})
            self.assertEqual(entries[-1], (7, 1))
            self.assertEqual(len(entries), 2 * r0 + 2)


# ---------- 2相交互への変換（抽象意味論） ----------

def compile_two_phase(prog):
    """命令 i を相 reg(i) のノードにし、同じ相へ続くときは逆相の通過ノード（e=1）を挟む。
    ノード = (相, e, 正の行き先, ゼロの行き先)。行き先は ('N', i) / ('P', k) / 'HALT'。"""
    def phase(i):
        return None if prog[i][0] == 'HALT' else prog[i][1]

    nodes, passes = {}, []

    def link(frm_phase, j):
        if prog[j][0] == 'HALT':
            return 'HALT'
        if phase(j) != frm_phase:
            return ('N', j)
        passes.append((1 - frm_phase, 1, ('N', j), ('N', j)))
        return ('P', len(passes) - 1)

    for i, ins in enumerate(prog):
        if ins[0] == 'INC':
            tgt = link(ins[1], ins[2])
            nodes[i] = (ins[1], 2, tgt, tgt)
        elif ins[0] == 'DEC':
            nodes[i] = (ins[1], 0, link(ins[1], ins[2]), link(ins[1], ins[3]))
    start = 'HALT' if prog[0][0] == 'HALT' else link(1, 0)  # 最初は R0 相
    return nodes, passes, start


def run_two_phase(compiled, r0, r1, limit=10000):
    nodes, passes, cur = compiled
    regs, ph, steps = [r0, r1], 0, 0
    while steps <= limit:  # 数えるのは元の命令だけ（通過ノードは数えない）
        if cur == 'HALT':
            return tuple(regs)
        if cur[0] == 'N':
            steps += 1
            if steps > limit:
                break
        node = nodes[cur[1]] if cur[0] == 'N' else passes[cur[1]]
        assert node[0] == ph, '相が交互になっていない'
        r = node[0]
        regs[r] += node[1]
        if regs[r] > 0:
            regs[r] -= 1
            cur = node[2]
        else:
            cur = node[3]
        ph ^= 1
    return None


class TestTwoPhaseSemantics(unittest.TestCase):
    def test_random_programs_agree(self):
        rng = random.Random(7)
        checked = 0
        for _ in range(400):
            prog = random_program(rng, rng.randrange(2, 7))
            comp = compile_two_phase(prog)
            for r0, r1 in itertools.product(range(4), repeat=2):
                self.assertEqual(run_minsky(prog, r0, r1, 500), run_two_phase(comp, r0, r1, 499))
                checked += 1
        self.assertEqual(checked, 6400)

    def test_transfer_loop_needs_no_pass_node(self):
        prog = [('DEC', 0, 1, 2), ('INC', 1, 0), ('HALT',)]
        comp = compile_two_phase(prog)
        self.assertEqual(comp[1], [])
        self.assertEqual(run_two_phase(comp, 5, 3), (0, 8))


if __name__ == '__main__':
    unittest.main()
