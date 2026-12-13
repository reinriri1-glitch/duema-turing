# Gemini のメモ「ジャンプの抽象模型と一般構成の検討(Gemini).md」の末尾のコード案を、雫が保存して実行したもの(2026-12-13)。
from collections import deque


def run_minsky(program, r0, r1, limit=5000):
    regs = [r0, r1]
    pc = 0
    for _ in range(limit):
        ins = program[pc]
        op = ins[0]
        if op == "HALT":
            return True, tuple(regs)
        if op == "INC":
            regs[ins[1]] += 1
            pc = ins[2]
        elif op == "DEC":
            if regs[ins[1]] > 0:
                regs[ins[1]] -= 1
                pc = ins[2]
            else:
                pc = ins[3]
    return False, tuple(regs)


def run_deck(deck, r0, r1, limit=5000):
    """抽象模型: 各カードは (wl, kind), wl in {'W','L'}, kind in {'S','C'}"""
    q = deque(deck)
    regs = [r0, r1]

    def draw():
        c = q.popleft()
        q.append(c)
        return c

    for _ in range(limit):
        c0 = draw()
        if c0[0] == "W":
            return True, tuple(regs)
        c1 = draw()
        c2 = draw()
        pair = (c1[0], c2[0])
        if pair == ("W", "L"):      # INC R0
            regs[0] += 1
            draw(); draw()
        elif pair == ("L", "W"):    # INC R1
            regs[1] += 1
            draw(); draw()
        elif pair == ("L", "L"):    # DEC R0
            if regs[0] > 0:
                regs[0] -= 1
                draw(); draw()
        elif pair == ("W", "W"):    # DEC R1
            if regs[1] > 0:
                regs[1] -= 1
                draw(); draw()
        # SEEK: 次の 'C' が出るまで下に送る
        for _ in range(len(q)):
            if draw()[1] == "C":
                break
        else:
            raise RuntimeError("山札に区切りCがない")
    return False, tuple(regs)


INC0 = [("L", "S"), ("W", "S"), ("L", "S"), ("L", "S"), ("L", "S")]
INC1 = [("L", "S"), ("L", "S"), ("W", "S"), ("L", "S"), ("L", "S")]
DEC0 = [("L", "S"), ("L", "S"), ("L", "S")]
DEC1 = [("L", "S"), ("W", "S"), ("W", "S")]
HALT = [("W", "S")]
MARK = [("L", "C")]

CASES = [
    (
        "例1: 反例 (INC R0 -> DEC R1(1,2) -> HALT)",
        [["INC", 0, 1], ["DEC", 1, 1, 2], ["HALT"]],
        INC0 + MARK + DEC1 + MARK + HALT,
    ),
    (
        "例2: 前処理つき転送 (INC R1 -> DEC R0(2,3) -> INC R1(1) -> HALT)",
        [["INC", 1, 1], ["DEC", 0, 2, 3], ["INC", 1, 1], ["HALT"]],
        INC1 + MARK + DEC0 + MARK + HALT + MARK + INC1,
    ),
    (
        "例3: ループ内分岐＋合流 (トグルループ)",
        [["DEC", 0, 1, 3], ["DEC", 1, 0, 2], ["INC", 1, 0], ["HALT"]],
        DEC0 + MARK + HALT + MARK + DEC1 + MARK + INC1 + MARK,
    ),
]


def main():
    for name, prog, deck in CASES:
        checked = 0
        for r0 in range(15):
            for r1 in range(15):
                m_res = run_minsky(prog, r0, r1)
                d_res = run_deck(deck, r0, r1)
                assert m_res == d_res, f"{name} ({r0},{r1}): {m_res} != {d_res}"
                checked += 1
        print(f"OK: {name} (長さ{len(deck)}枚, {checked}入力すべて一致)")


if __name__ == "__main__":
    main()
