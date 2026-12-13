"""進化案の有限検査。計算に使う情報は準備時の値と2本の循環山札だけ。"""
from collections import Counter
from copy import deepcopy

from board_compiler import validate
from check_row_board import check_local, make_board
from evolve_setup import enemy
from row_tape import Wheel, arithmetic, compile_rows
from setup_zones import Zones, opponent
from verify_design import machine_step, result, boundary_diff


def validate_rows(spec):
    validate(spec["program"])
    if not isinstance(spec["runs"], list) or not spec["runs"]:
        raise ValueError("実行例が必要")
    for run in spec["runs"]:
        if type(run["limit"]) is not int or run["limit"] < 1:
            raise ValueError("正の周期上限が必要")
        for field in ("input", "output"):
            pair = run[field]
            if not isinstance(pair, list) or len(pair) != 2 or any(
                    type(n) is not int or n < 0 for n in pair):
                raise ValueError("入出力は非負整数の対に限る")


def physical(word, stock):
    order = word.replace("W", "C", 1).replace("W", "R", 1).replace("L", "E", 1)
    if Counter(order) != stock:
        raise ValueError("交換した札と指定順が不一致")
    return order.encode().translate(bytes.maketrans(b"CRWEL", bytes([3, 9, 4, 2, 1])))


def decode(z):
    if z[1] != 2 or z[0] < 4 or z[0] % 2:
        raise ValueError(f"命令境界が不正 {z}")
    n = z[0]//2 - 1
    powers = []
    for d in (2, 3, 5):
        e = 0
        while n % d == 0:
            n //= d
            e += 1
        powers.append(e)
    if n != 1:
        raise ValueError("命令境界に作業用素因数が残った")
    return powers[:2]


def run_case(net, tape, program, run):
    x, y = run["input"]
    offset = tape.index(tape.waiting[net.start])
    word = tape.deck[offset:] + tape.deck[:offset]
    zones = Zones()
    units = zones.build(tape.p, x, y)
    zones.exchange(word)
    deck = physical(word, zones.deck)
    p = units["P"].abilities["food"]
    if p != tape.p:
        raise ValueError("P の付与件数が不一致")
    base, spec = make_board(p, evolved=True)
    if (base.tapped() != 11 or base.power(base.roles["B_test"]) != 6000 or
            base.power(base.roles["B_jari"]) != enemy().power):
        raise ValueError("タップ数または守備側のパワーが不一致")
    grants = dict(R0="bear ham maria bra", R1="bear ham maria", Z0="aga bra", Z1="rugi", P="pat")
    z = []
    for name, u in units.items():
        role = base.roles[name]
        expected = Counter(grants[name].split())
        if name == "P":
            expected["food"] = p
        expected["dynamo"] = expected.total()
        if u.abilities != expected or (("mate" in u.race) != ("ドリームメイト" in role["races"])
                                      or ("saint" in u.race) != ("セイント・ヘッド" in role["races"])):
            raise ValueError(f"{name}の付与が不一致")
        if not u.tapped or "D" in u.race:
            raise ValueError(f"{name}のタップまたは種族が不正")
        if name.startswith("R"):
            value, rem = divmod(u.power-role["base"], 4000)
            if rem:
                raise ValueError("レジスタの刻みが不正")
            z.append((name, value))
        elif u.power != role["base"]:
            raise ValueError(f"{name}のパワーが不一致")
    z = [v for _, v in sorted(z)]
    wheel = Wheel(tape, 2**x*3**y+1, 1, offset)
    labels = {tape.index(row): pc for pc, head in net.labels.items()
              if (row := tape.waiting.get(head)) is not None}
    pc, regs = 0, [x, y]
    cache = {}
    pos, size = 0, len(deck)
    for cycle in range(run["limit"]):
        if wheel.pos != (pos+offset) % size or wheel.regs != z:
            raise ValueError(f"{cycle}周期で山札かパワーが不一致")
        if wheel.pos in labels:
            if pc != labels[wheel.pos] or regs != decode(z):
                raise ValueError(f"{cycle}周期で命令または入力が不一致")
            pc = machine_step(program[pc], regs)
        # 各Rが読む候補を両方含める。z>=3なら減算先行でもJ3より大きい。
        key = (min(z[0], 3), min(z[1], 3), deck[pos], deck[(pos+1)%size],
               deck[(pos+2)%size], deck[(pos+p+2)%size])
        if key not in cache:
            board = deepcopy(base)
            board.a, board.b, board.reads = deck, [3, 3], pos
            for i, val in enumerate(z):
                board.roles[f"R{i}"]["mods"] = 4000*val
            status, _ = board.play_cycle()
            delta = [board.roles[f"R{i}"]["mods"]//4000-z[i] for i in range(2)]
            ref = deepcopy(base)
            if status == "HALT":
                ref.roles["K_halt"].update(tapped=True, mods=12000)
            diff = boundary_diff(board, ref, spec["program"]["registers"],
                                 [a+b for a,b in zip(z, delta)], {})
            if diff:
                raise ValueError(str(diff))
            cache[key] = status, board.reads-pos, delta
        status, reads, delta = cache[key]
        pos = (pos+reads) % size
        z[0] += delta[0]
        z[1] += delta[1]
        wheel.cycle()
        if wheel.halted or status == "HALT":
            if (not wheel.halted or status != "HALT" or pc is not None or
                    wheel.pos != (pos+offset)%size or wheel.regs != z or
                    regs != decode(z) or regs != run["output"]):
                raise ValueError(f"停止結果の不一致 {regs}, {z}")
            return cycle+1
    raise ValueError("上限までに停止を確認できない")


def verify_rows(spec):
    validate_rows(spec)
    if not __debug__:
        raise ValueError("準備の検算には最適化なしのPythonが必要")
    net = arithmetic(spec["program"])
    tape = compile_rows(net)
    checks = []
    label = "両軍の準備・局所遷移"
    try:
        opponent()
        checks.append(result(label, True, check_local(tape.p, evolved=True)))
        for run in spec["runs"]:
            label = f'{run["input"]} → {run["output"]} 準備から停止までの周期'
            checks.append(result(label, True, run_case(net, tape, spec["program"], run)))
    except (AssertionError, ValueError, KeyError) as exc:
        checks.append(result(label, False, example={"理由": repr(exc)}))
    return dict(name=spec.get("name", "進化案")+"（証明.md の前提下での有限検査）", checks=checks,
                ok=all(c["ok"] for c in checks),
                unconfirmed=["大会でのパック使用可否と現物の供給量は定理の範囲外"])
