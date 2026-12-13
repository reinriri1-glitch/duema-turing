"""kirame_board 用。入力値を使わず、到達しうる全枝の札を重ねる。"""

from collections import deque
from pathlib import Path

import verify_design as v


def validate(program):
    if not program:
        raise ValueError("命令列が空")
    for pc, ins in enumerate(program):
        if (not ins or len(ins) != {"INC": 3, "DEC": 4, "HALT": 1}.get(ins[0])
                or any(type(n) is not int for n in ins[1:])
                or len(ins) > 1 and ins[1] not in (0, 1)
                or any(not 0 <= n < len(program) for n in ins[2:])):
            raise ValueError(f"命令{pc}が不正 {ins}")


def fused(program, ins):
    # DEC正のときだけ、もう一方のINCを同じ2周期に収められる。
    return ins[0] == "DEC" and program[ins[2]][:2] == ["INC", 1 - ins[1]]


def layout(program, size, merge):
    slots = [None] * size
    todo = deque([(0, 0)])
    seen = set()
    cases = []

    def put(i, card):
        i %= size
        if slots[i] not in (None, card):
            raise ValueError(f"{size}枚で命令{pc}の位置{i}が{slots[i]}と{card}で衝突")
        slots[i] = card

    def phase(start, before, after):
        # 5000を0と数えれば、ゼロ枝の途中も非負で検査できる。
        for j, role in enumerate(("R0", "R1")):
            cases.append(dict(offset=start % size, expected="HALT" if before == after else "ok",
                              base={f"R{k}": 9000 + 4000 * x for k, x in enumerate(before)},
                              register=dict(role=role, zero_power=5000, step=4000,
                                            initial=before[j]+1, values=[after[j]+1])))

    while todo:
        pc, start = todo.popleft()
        if (pc, start) in seen:
            continue
        seen.add((pc, start))
        ins = program[pc]
        if ins[0] == "HALT":
            put(start, "W")
            phase(start, [0, 0], [0, 0])
            continue
        r = ins[1]
        dec = ins[0] == "DEC"
        for zero in ([False, True] if dec else [False]):
            pos = start
            regs = [0, 0]
            if dec and not zero:
                regs[r] = 2
            pair = merge and not zero and fused(program, ins)
            dest = ins[3 if zero else 2]
            if pair:
                dest = program[dest][2]
            for turn in range(2):
                entry = pos
                before = regs.copy()
                put(pos, "L")
                pos += 1
                for j in range(2):
                    add = (not dec or zero and turn == 1) if j == r else (turn == 0 or pair)
                    put(pos, "W" if add else "L")
                    regs[j] += 1 if add else -1
                    # Rが勝った場合だけPが2枚を読む。Pの勝敗は自由。
                    pos += 3 if regs[j] >= 0 else 1
                phase(entry, before, regs)
            todo.append((dest, pos % size))
    return slots, cases


def compile_board(program):
    """現在の公式の写しで作れる最短の配置を探す。見つからなければ例外。"""
    program = [list(ins) for ins in program]
    validate(program)
    spec = v.load_design(Path(__file__).parent / "designs/kirame_board.json")
    source = "duema/turing/盤面用の山札変換.md"
    spec["catalog"].update({
        "アクア・ビークル": dict(cost=2, source=dict(file=source, line=5)),
        "シザー・アイ": dict(cost=4, source=dict(file=source, line=6)),
    })
    threshold = spec["catalog"][spec["opponent_deck"][0]]["cost"]
    pool = {"W": [], "L": []}
    for name, info in spec["catalog"].items():
        if name not in spec["opponent_deck"]:
            pool["W" if info["cost"] >= threshold else "L"].extend([name]*4)
    for size in range(1, sum(map(len, pool.values())) + 1):
        for merge in (False, True):
            try:
                slots, cases = layout(program, size, merge)
            except ValueError as exc:
                reason = str(exc)
                continue
            if any(slots.count(c) > len(pool[c]) for c in pool):
                reason = f"{size}枚で公式確認済みの札が不足"
                continue
            cards = {c: iter(names) for c, names in pool.items()}
            spare = len(pool["L"]) - slots.count("L")
            deck = []
            for c in slots:
                if c is None:
                    c = "L" if spare else "W"
                    spare -= int(c == "L")
                deck.append(next(cards[c]))
            spec.update(name=f"盤面で読む{size}枚の山札", deck=deck, notes=spec["notes"][1:-1])
            spec["program"].update(instructions=program, cases=cases, compiled=True, merge=merge)
            v.check_catalog(spec)
            if not v.check_copies(spec)["ok"]:
                raise ValueError("同名4枚を超えた")
            return spec
    raise ValueError(f"2周期方式で配置なし。最後の理由は{reason}")


EXAMPLES = {
    "R0を空にする": [["DEC", 0, 0, 1], ["HALT"]],
    "R1にR0の2倍を足す": [["DEC", 0, 1, 3], ["INC", 1, 2], ["INC", 1, 0], ["HALT"]],
    "R0とR1を交互に減らす": [["DEC", 0, 1, 2], ["DEC", 1, 0, 2], ["HALT"]],
}


if __name__ == "__main__":
    for title, program in EXAMPLES.items():
        design = compile_board(program)
        print(title, design["deck"], flush=True)
        report = v.verify(design)
        print(report, flush=True)
        if not report["ok"]:
            raise SystemExit(1)
