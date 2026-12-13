# Gemini のメモ「2段区切りジャンプの検討(Gemini).md」末尾のコード案を、雫が保存して実行したもの(2026-12-13)。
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


# --- 1. 2段区切り模型 (E=進化=細かい区切り, N=非進化=粗い区切り) ---

def run_deck_2tier(deck, r0, r1, limit=5000):
    """DEC R0 の正枝のみ SEEK_NON_EVO(オロチ型)、他は SEEK_ANY(ギュルム型)。"""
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
        seek_kinds = ("E", "N")  # 既定: ギュルム型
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
                seek_kinds = ("N",)  # オロチ型
        elif pair == ("W", "W"):    # DEC R1
            if regs[1] > 0:
                regs[1] -= 1
                draw(); draw()
        for _ in range(len(q)):
            if draw()[1] in seek_kinds:
                break
        else:
            raise RuntimeError(f"山札に区切り {seek_kinds} がない")
    return False, tuple(regs)


DEC0 = [("L", "S"), ("L", "S"), ("L", "S")]
DEC1 = [("L", "S"), ("W", "S"), ("W", "S")]
INC1_3 = [("L", "S"), ("L", "S"), ("W", "S")]  # 追加2枚消費で次の区切り+1枚をまたぐ
HALT = [("W", "S")]
E = [("L", "E")]
N = [("L", "N")]

P2_PROG = [
    ["DEC", 0, 0, 1],
    ["DEC", 1, 1, 2],
    ["HALT"],
]
P2_DECK_2TIER = (
    DEC0 + E + DEC1 + E + HALT + E + DEC1 + E + HALT + E + INC1_3 + N
)


# --- 2. 互いに素な m 種類ラベル模型 (任意の m 状態ミンスキー機械の一般構成) ---

def compile_disjoint(program):
    """状態 s ごとに互いに素なラベル ('MARK', s) を置く円環山札を生成する。"""
    m = len(program)
    deck = []
    for s in range(m):
        deck.append(("BODY", program[s]))
        deck.append(("MARK", (s + 1) % m))
    return deck


def run_deck_disjoint(deck, r0, r1, limit=5000):
    q = deque(deck)
    regs = [r0, r1]

    def draw():
        c = q.popleft()
        q.append(c)
        return c

    for _ in range(limit):
        kind, payload = draw()
        assert kind == "BODY", f"命令位置でマークを読んだ: {(kind, payload)}"
        op = payload[0]
        if op == "HALT":
            return True, tuple(regs)
        if op == "INC":
            regs[payload[1]] += 1
            target = payload[2]
        elif op == "DEC":
            if regs[payload[1]] > 0:
                regs[payload[1]] -= 1
                target = payload[2]
            else:
                target = payload[3]
        else:
            raise ValueError(f"未知の命令: {payload}")
        # 互いに素なラベル target が出るまで他をすべて素通りする
        for _ in range(len(q)):
            if draw() == ("MARK", target):
                break
        else:
            raise RuntimeError(f"山札にラベル {target} がない")
    return False, tuple(regs)


P3_PROG = [
    ["DEC", 1, 1, 4],   # 0: R1==0 -> モードA(4)
    ["DEC", 1, 2, 6],   # 1: R1==1 -> モードB(6)
    ["DEC", 1, 2, 9],   # 2: R1>=2 -> 残りR1を0にしてモードC(9)
    ["HALT"],           # 3: 停止
    ["DEC", 0, 4, 5],   # 4: ループA -> (0,1)
    ["INC", 1, 3],      # 5
    ["DEC", 0, 6, 7],   # 6: ループB -> (0,2)
    ["INC", 1, 8],      # 7
    ["INC", 1, 3],      # 8
    ["DEC", 0, 9, 10],  # 9: ループC -> (0,3)
    ["INC", 1, 11],     # 10
    ["INC", 1, 5],      # 11
]

TOGGLE_PROG = [
    ["DEC", 0, 1, 3],
    ["DEC", 1, 0, 2],
    ["INC", 1, 0],
    ["HALT"],
]


def main():
    # (1) 2段区切り模型で P2 を検証
    checked = 0
    for r0 in range(15):
        for r1 in range(15):
            m_res = run_minsky(P2_PROG, r0, r1)
            d_res = run_deck_2tier(P2_DECK_2TIER, r0, r1)
            assert m_res == d_res, f"P2_2tier ({r0},{r1}): {m_res} != {d_res}"
            checked += 1
    print(f"OK [2段区切り]: P2 (長さ{len(P2_DECK_2TIER)}枚, {checked}入力すべて一致)")

    # (2) 互いに素なラベル模型で P2, P3, トグルループを検証
    for name, prog in [
        ("P2 (独立ループ2個)", P2_PROG),
        ("P3 (独立ループ3個・3モード分岐)", P3_PROG),
        ("例3 (トグルループ)", TOGGLE_PROG),
    ]:
        deck = compile_disjoint(prog)
        checked = 0
        for r0 in range(15):
            for r1 in range(15):
                m_res = run_minsky(prog, r0, r1)
                d_res = run_deck_disjoint(deck, r0, r1)
                assert m_res == d_res, f"{name} ({r0},{r1}): {m_res} != {d_res}"
                checked += 1
        print(f"OK [互いに素な{len(prog)}ラベル]: {name} (長さ{len(deck)}枚, {checked}入力すべて一致)")


if __name__ == "__main__":
    main()
