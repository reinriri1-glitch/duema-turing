# Gemini のメモ「2本テープと2段区切り限界の検討(Gemini).md」末尾のコード案を、雫が保存して実行したもの(2026-12-13)。
from collections import deque
import random


def run_minsky(program, r0, r1, limit=5000):
    regs = [r0, r1]
    pc = 0
    for _ in range(limit):
        ins = program[pc]
        op = ins[0]
        if op == "HALT":
            return True, tuple(regs)
        if op == "NOP":
            pc = ins[1]
        elif op == "INC":
            regs[ins[1]] += 1
            pc = ins[2]
        elif op == "DEC":
            if regs[ins[1]] > 0:
                regs[ins[1]] -= 1
                pc = ins[2]
            else:
                pc = ins[3]
        else:
            raise ValueError(f"未知の命令: {ins}")
    return False, tuple(regs)


def normalize_minsky(program):
    """すべての DEC が (正: p, ゼロ: p+1) となる正規形へ変換する。"""
    norm = [list(ins) for ins in program]
    for i in range(len(program)):
        ins = norm[i]
        if ins[0] == "DEC":
            reg, p, q = ins[1], ins[2], ins[3]
            if q != p + 1:
                idx = len(norm)
                norm.append(["NOP", p])
                norm.append(["NOP", q])
                norm[i] = ["DEC", reg, idx, idx + 1]
    return norm


# コスト帯 (自分: L_lo=1, Q=3, W_hi=5 / 相手: M=2, H=4)
L_LO, Q_COST, W_HI = 1, 3, 5
M_COST, H_COST = 2, 4

OP_CODES = {
    ("HALT",): (W_HI, W_HI, W_HI),
    ("NOP",): (W_HI, W_HI, L_LO),
    ("INC", 0): (W_HI, L_LO, L_LO),
    ("INC", 1): (L_LO, W_HI, L_LO),
    ("DEC", 0): (L_LO, L_LO, L_LO),
    ("DEC", 1): (L_LO, W_HI, W_HI),
}
CODE_TO_OP = {v: k for k, v in OP_CODES.items()}


def compile_two_tape(program):
    """任意のミンスキー機械を 2 本テープ (deck_a, deck_b) にコンパイルする。"""
    norm = normalize_minsky(program)
    m = len(norm)
    lb = 5 * m + 4
    deck_a = []
    for i, ins in enumerate(norm):
        op = ins[0]
        if op == "HALT":
            key = ("HALT",)
            k = 1
        elif op == "NOP":
            key = ("NOP",)
            delta = (ins[1] - (i + 1)) % m
            k = 5 * (m - delta) + 1
        elif op == "INC":
            key = ("INC", ins[1])
            delta = (ins[2] - (i + 1)) % m
            k = 5 * (m - delta) + 1
        elif op == "DEC":
            assert ins[3] == (ins[2] + 1) % m, f"正規形違反: {ins}"
            key = ("DEC", ins[1])
            delta = (ins[2] - (i + 1)) % m
            k = 5 * (m - delta) + 1
        else:
            raise ValueError(f"未知の命令: {ins}")
        c2, c3, c4 = OP_CODES[key]
        deck_a.extend([
            (L_LO, "S"),
            (Q_COST, "S"),
            (c2, "S"),
            (c3, "S"),
            (c4, "S"),
        ])
        deck_a.extend([(W_HI, "E")] * k)
        deck_a.append((W_HI, "N"))

    # テープ B: 初期距離 d=1 (先頭が M、2 枚目が H)
    deck_b = [(M_COST, "S"), (H_COST, "N")] + [(M_COST, "S")] * (lb - 2)
    return deck_a, deck_b, m


def run_two_tape(deck_a, deck_b, r0, r1, rng=None, limit=100000):
    """2 本テープ模型を実行し、全 SEEK で 401.4 完全不変を検査する。"""
    qa = deque(deck_a)
    qb = deque(deck_b)
    regs = [r0, r1]
    seek_count = 0

    def gj():
        """ガチンコ・ジャッジ: 両山札の上 1 枚を比較して一番下へ送る。"""
        ca = qa.popleft()
        cb = qb.popleft()
        qa.append(ca)
        qb.append(cb)
        return ca[0] >= cb[0]

    def seek(q, stop_kinds):
        nonlocal seek_count
        seek_count += 1
        skipped = []
        for _ in range(len(q)):
            c = q.popleft()
            if c[1] in stop_kinds:
                # 401.4 耐性チェック: 読み飛ばした残りがすべて同一カードであること
                assert len(set(skipped)) <= 1, f"401.4 違反: {set(skipped)}"
                if rng is not None and len(skipped) > 1:
                    rng.shuffle(skipped)
                q.extend(skipped)
                q.append(c)
                return
            skipped.append(c)
        raise RuntimeError(f"区切り {stop_kinds} が見つからない")

    for _ in range(limit):
        # 1 枚目の GJ: 勝ちならダミー列の 1 枚消費、負けならセクション入口
        if gj():
            continue

        # セクション入口: 2 枚目 Q でテープ B が M(勝ち=スキップ) か H(負け=実行) か判定
        is_skip = gj()
        b2 = W_HI if gj() else L_LO
        b3 = W_HI if gj() else L_LO
        b4 = W_HI if gj() else L_LO

        if is_skip:
            # スキップ: 自分オロチ (残りはすべて (W_HI, "E"))
            seek(qa, ("N",))
            continue

        op_key = CODE_TO_OP[(b2, b3, b4)]
        op = op_key[0]
        if op == "HALT":
            return True, tuple(regs), seek_count

        # 実行: まず相手テープ B をロトファイブ/オロチでリセット (残りはすべて (M_COST, "S"))
        seek(qb, ("N",))

        if op == "NOP":
            pass
        elif op == "INC":
            regs[op_key[1]] += 1
        elif op == "DEC":
            reg = op_key[1]
            if regs[reg] > 0:
                regs[reg] -= 1
            else:
                # ゼロ枝のみ自分ギュルムで先頭の (W_HI, "E") を 1 枚消費 (残り 0 枚)
                seek(qa, ("E", "N"))

    return False, tuple(regs), seek_count


EX1_PROG = [
    ["INC", 0, 1],
    ["DEC", 1, 1, 2],
    ["HALT"],
]

TOGGLE_PROG = [
    ["DEC", 0, 1, 3],
    ["DEC", 1, 0, 2],
    ["INC", 1, 0],
    ["HALT"],
]

P2_PROG = [
    ["DEC", 0, 0, 1],
    ["DEC", 1, 1, 2],
    ["HALT"],
]

P3_PROG = [
    ["DEC", 1, 1, 4],
    ["DEC", 1, 2, 6],
    ["DEC", 1, 2, 9],
    ["HALT"],
    ["DEC", 0, 4, 5],
    ["INC", 1, 3],
    ["DEC", 0, 6, 7],
    ["INC", 1, 8],
    ["INC", 1, 3],
    ["DEC", 0, 9, 10],
    ["INC", 1, 11],
    ["INC", 1, 5],
]


def main():
    rng = random.Random(42)
    for name, prog in [
        ("例1 (従来の反例)", EX1_PROG),
        ("例3 (トグルループ)", TOGGLE_PROG),
        ("P2 (独立ループ2個)", P2_PROG),
        ("P3 (独立ループ3個・3モード分岐)", P3_PROG),
    ]:
        deck_a, deck_b, m_norm = compile_two_tape(prog)
        checked = 0
        total_seeks = 0
        for r0 in range(15):
            for r1 in range(15):
                m_res = run_minsky(prog, r0, r1)
                t_halt, t_regs, sc = run_two_tape(deck_a, deck_b, r0, r1, rng=rng)
                assert m_res == (t_halt, t_regs), f"{name} ({r0},{r1}): {m_res} != {(t_halt, t_regs)}"
                checked += 1
                total_seeks += sc
        print(
            f"OK [2本テープ・401.4完全不変]: {name} "
            f"(正規化{m_norm}状態, A={len(deck_a)}枚, B={len(deck_b)}枚, "
            f"{checked}入力一致, 計{total_seeks}回SEEKすべて同一札のみ)"
        )


if __name__ == "__main__":
    main()
