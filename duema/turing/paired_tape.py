"""引き継ぎの A 専用 P×2 と周期末走査を仮定した抽象模型。実カード対応は未確認。"""
from collections import deque
from functools import lru_cache

from jump_sim3 import normalize_minsky


def plan(r, target, other, start):
    """各読取の (必要な札, Aだけ余分に進む枚数)。None は周期末走査。"""
    regs = [0, 0]
    regs[r] = start
    steps = []
    for pair in zip(target, other, strict=True):
        steps.append(("L", 0))
        for j, card in enumerate(pair if r == 0 else reversed(pair)):
            regs[j] += 1 if card == "W" else -1
            assert regs[j] >= (-1 if j == r and start == 0 else 0)
            steps.append((card, 2 if regs[j] >= 0 else 0))
        steps.append(None)
    assert regs == [0, 0]
    return steps


def advance(steps, i, pending, card):
    if pending:
        return i, pending - 1
    if steps[i] is None:
        if card == "W":
            return i, 2
        if i + 1 < len(steps):
            return i + 1, 0
    elif steps[i][0] == card:
        return i + 1, steps[i][1]


@lru_cache(None)
def dec_word(r):
    """両枝に共通の一枚を順次置く。最終走査の L は外で付ける。"""
    pos = plan(r, "LLWL", "WLWL", 2)
    zero = plan(r, "LWLWWL", ("WLWLWL", "WWLLWL")[r], 0)
    queue = deque([((0, 0, 0, 0, 0), "")])
    seen = set()
    while queue:
        state, word = queue.popleft()
        if state in seen:
            continue
        seen.add(state)
        i, u, j, v, diff = state
        if (i, u, j, v, diff) == (len(pos)-1, 0, len(zero)-1, 0, 4):
            return word
        for card in "LW":
            a = advance(pos, i, u, card)
            b = advance(zero, j, v, card)
            if a and b:
                queue.append(((*a, *b, diff + (v == 0) - (u == 0)), word + card))
    raise ValueError("共通配置なし")


def body(ins):
    if ins[0] == "DEC":
        word = dec_word(ins[1])
    else:
        word = ""
        for t in range(4):
            word += "L"
            for r in (0, 1):
                inc = ins[:2] == ["INC", r]
                word += ("W" if t % 2 == 0 or (inc and t == 3) else "L") + "LL"
            if t < 3:
                word += "L"
        word += "WLL" * 4
    # 最後の2枚は両枝とも P。スキップ時の L の個数を揃える。
    assert len(word) == 43 and word.endswith("LL")
    if word.count("L") == 35:
        word = word[:-1] + "W"
    assert word.count("L") == 34
    return word


def compile_tapes(program):
    norm = normalize_minsky(program)
    while len(norm) < 3 or len(norm) % 2 == 0:
        norm.append(["NOP", 0])
    m = len(norm)
    sections = []
    for i, ins in enumerate(norm):
        op = ins[0]
        dest = {"HALT": 0, "NOP": 1, "INC": 2, "DEC": 2}[op]
        delta = (ins[dest] - i - 1) % m if dest else 0
        k = (m - 1 - 21 + 4 * delta) % m
        a = (-4 - 48 - 3 * k) % m
        flag = "W" if op == "HALT" else "L"
        sections.append("Q" + flag + "W"*a + "L" + body(ins) + "WWW"*k + "LW")
    return sections, "H" + "M" * (m-1)


class Reader:
    """H は低コストの印。実行には命令表も区画境界も参照しない。"""
    def __init__(self, sections, markers, r0, r1):
        self.a = "".join(sections)
        self.b = markers
        self.i = self.j = 0
        self.regs = [2*r0, 2*r1]

    def gj(self):
        card = self.a[self.i]
        win = card == "W" or (card == "Q" and self.b[self.j] == "H")
        self.i = (self.i + 1) % len(self.a)
        self.j = (self.j + 1) % len(self.b)
        return win

    def p(self):
        self.i = (self.i + 2) % len(self.a)

    def section(self):
        execute = self.gj()
        halt = self.gj()
        if execute and halt:
            return "HALT"
        while self.gj():
            pass
        if not execute:
            for _ in range(35):
                while self.gj():
                    pass
            if not self.gj():
                raise ValueError("区画末尾の W がない")
            return "skip"
        while self.b[self.j] != "H":
            self.j = (self.j + 1) % len(self.b)
        self.j = (self.j + 1) % len(self.b)
        for _ in range(7):
            if self.gj():
                return "step"
            for r in (0, 1):
                self.regs[r] += 1 if self.gj() else -1
                if self.regs[r] >= 0:
                    self.p()
                elif self.regs[r] < -1:
                    raise ValueError("下限違反")
            while self.gj():
                self.p()
        raise ValueError("区画末尾に未到達")
