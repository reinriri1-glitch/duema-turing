"""検査結果と、周期の途中・境界で照合する盤面の状態。"""


def result(name, ok, count=0, example=None):
    return {"check": name, "ok": ok, "cases": count, "counterexample": example}


def phase_snapshot(board, card, check_pairs):
    state = {"card": card, "t": board.tapped(),
             "roles": {k: {"power": board.power(v), "tapped": v["tapped"], "alive": v["alive"]}
                       for k, v in board.roles.items()}}
    if check_pairs:
        pairs = board.attack_pairs()
        state["attack_pairs"] = pairs
        state["openers"] = sorted({a for a, _ in pairs})
    else:
        state["openers"] = board.openers()
    return state


def boundary_diff(board, reference, registers, values, halt_power):
    expected = {r["role"]: r["zero_power"] + r["step"] * n for r, n in zip(registers, values)}
    diff = {}
    for name, role in board.roles.items():
        ref = reference.roles[name]
        power = expected.get(name, halt_power.get(name, reference.power(ref)))
        actual = {"power": board.power(role), "tapped": role["tapped"], "alive": role["alive"]}
        wanted = {"power": power, "tapped": ref["tapped"], "alive": name in expected or ref["alive"]}
        if actual != wanted:
            diff[name] = {"expected": wanted, "actual": actual}
    return diff
