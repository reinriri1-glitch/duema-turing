"""2カウンタ機械の命令検査と1ステップ。例題はR0 を1増やし、R1 が0になるまで減らす。"""

EX1_PROG = [
    ["INC", 0, 1],
    ["DEC", 1, 1, 2],
    ["HALT"],
]


def validate(program):
    if not program:
        raise ValueError("命令列が空")
    for pc, ins in enumerate(program):
        if (not ins or len(ins) != {"INC": 3, "DEC": 4, "HALT": 1}.get(ins[0])
                or any(type(n) is not int for n in ins[1:])
                or len(ins) > 1 and ins[1] not in (0, 1)
                or any(not 0 <= n < len(program) for n in ins[2:])):
            raise ValueError(f"命令{pc}が不正 {ins}")


def machine_step(ins, regs):
    op = ins[0]
    if op == "INC":
        regs[ins[1]] += 1
        return ins[2]
    if op == "DEC":
        if regs[ins[1]]:
            regs[ins[1]] -= 1
            return ins[2]
        return ins[3]
    if op == "HALT":
        return None
    raise ValueError(f"未知の命令: {op}")


def minsky(program, values, limit):
    regs = list(values)
    pc = 0
    for _ in range(limit):
        pc = machine_step(program[pc], regs)
        if pc is None:
            return tuple(regs), True
    return tuple(regs), False
