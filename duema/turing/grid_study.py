"""逆元を使わない格子配置の小例と、札からの復号検査。"""

from dataclasses import dataclass

from check_entries import Instruction, decode


def grid_destinations(source: int, coefficient: int, rows: int,
                      b: int) -> tuple[int, int]:
    """a=0, d=c-1 の DEC のゼロ枝・正枝を返す。"""
    if coefficient < 3 or rows < 3 or not 1 <= b < rows:
        raise ValueError("格子または読込長が範囲外")
    marker_count = coefficient * rows
    return ((source + coefficient) % marker_count,
            (source + coefficient * (b + 1)) % marker_count)


def assemble_grid(coefficient: int, rows: int,
                  program: dict[int, Instruction],
                  lengths: dict[int, int]) -> str:
    """a=0 の DEC を明示した b で組み、入口と枝先を復号で検証する。"""
    marker_count = coefficient * rows
    gaps: list[int | None] = [None] * marker_count
    prefixes = {"DEC0": 1, "DEC1": 2, "INC0": 3, "INC1": 4}

    def put(marker: int, count: int) -> None:
        marker %= marker_count
        if gaps[marker] is not None and gaps[marker] != count:
            raise ValueError(f"目印 {marker} で L の枚数が衝突")
        gaps[marker] = count

    for marker, instruction in program.items():
        if not 0 <= marker < marker_count:
            raise ValueError("入口が格子の外")
        if instruction.kind == "HALT":
            put(marker, 0)
            continue
        put(marker, prefixes[instruction.kind])
        if instruction.kind.startswith("DEC"):
            b = lengths[marker]
            if instruction.zero != grid_destinations(marker, coefficient, rows, b)[0] or \
                    instruction.positive != grid_destinations(marker, coefficient, rows, b)[1]:
                raise ValueError("指定した枝先と格子の到着位置が違う")
            body = marker + 1
            put(body, 4)
            for step in range(1, b):
                put(body + step, 0)
            put(body + b, 1)

    finished_gaps = [count or 0 for count in gaps]
    deck = "".join("W" + "L" * count for count in finished_gaps)
    for marker, instruction in program.items():
        if decode(deck, marker, coefficient, coefficient - 1, finished_gaps) != instruction:
            raise ValueError(f"目印 {marker} の復号が違う")
        if instruction.kind.startswith("INC") and (marker + 1) % marker_count not in program:
            raise ValueError("INC の次が入口でない")
    return deck


def relay_example() -> tuple[str, dict[int, Instruction]]:
    """ゼロ枝だけを INC→DEC の中継に通す、小さい閉じた例。"""
    coefficient, rows = 5, 7
    program = {
        0: Instruction("DEC0", 5, 10),
        5: Instruction("INC0"),
        6: Instruction("DEC0", 11, 16),
        10: Instruction("HALT"),
        16: Instruction("HALT"),
    }
    return assemble_grid(coefficient, rows, program, {0: 1, 6: 1}), program


def increment_loop() -> tuple[str, dict[int, Instruction]]:
    """INC を3回通り、DEC を2回通って元へ戻る純増1の閉路。"""
    coefficient, rows = 3, 5
    program = {
        0: Instruction("INC0"),
        1: Instruction("INC0"),
        2: Instruction("DEC0", 5, 8),
        5: Instruction("HALT"),
        8: Instruction("INC0"),
        9: Instruction("DEC0", 12, 0),
        12: Instruction("HALT"),
    }
    return assemble_grid(coefficient, rows, program, {2: 1, 9: 1}), program


def branching_loop(coefficient: int = 4, register: int = 0) -> tuple[str, dict[int, Instruction]]:
    """c>=4 で DEC r の両枝を、他方の値を保つ別経路から目印0へ戻す。"""
    if coefficient < 4 or register not in (0, 1):
        raise ValueError("この配置は c>=4 とレジスタ0/1を必要とする")
    rows = 3 * coefficient
    program = {0: Instruction(f"DEC{register}", coefficient, 2 * coefficient)}
    lengths = {0: 1}
    for start, special_index, special_b in (
        (coefficient, coefficient - 1, coefficient - 1),
        (2 * coefficient, coefficient - 2, coefficient - 2),
    ):
        source = start
        for index in range(coefficient):
            b = special_b if index == special_index else 1
            zero, positive = grid_destinations(source + 1, coefficient, rows, b)
            other = 1 - register
            program[source] = Instruction(f"INC{other}")
            program[source + 1] = Instruction(f"DEC{other}", zero, positive)
            lengths[source + 1] = b
            source = positive
        if source != 0:
            raise AssertionError("枝が入口0へ戻らない")
    return assemble_grid(coefficient, rows, program, lengths), program


@dataclass(frozen=True)
class LinearPlacement:
    deck: str
    program: dict[int, Instruction]
    entries: tuple[int, ...]
    coefficient: int
    rows: int


def place_linear(kinds: tuple[str, ...]) -> LinearPlacement:
    """DEC のゼロで停止し、正なら次へ進む有限列を配置する。"""
    if len(kinds) < 2 or kinds[-1] != "HALT" or \
            any(kind not in {"DEC0", "DEC1", "INC0", "INC1"} for kind in kinds[:-1]):
        raise ValueError("末尾だけ HALT の命令列が必要")
    size = len(kinds)
    coefficient = 2 * size + 6
    rows = 2 * size + 3
    program: dict[int, Instruction] = {}
    lengths: dict[int, int] = {}
    entries = []
    column = 0
    for index, kind in enumerate(kinds):
        marker = 2 * index * coefficient + column
        entries.append(marker)
        if kind == "HALT":
            program[marker] = Instruction("HALT")
        elif kind.startswith("DEC"):
            zero, positive = grid_destinations(marker, coefficient, rows, 1)
            program[marker] = Instruction(kind, zero, positive)
            program[zero] = Instruction("HALT")
            lengths[marker] = 1
        else:
            # INC を2回、同じレジスタの DEC を1回通して純増1にする。
            program[marker] = Instruction(kind)
            program[marker + 1] = Instruction(kind)
            zero, positive = grid_destinations(marker + 2, coefficient, rows, 1)
            program[marker + 2] = Instruction("DEC" + kind[-1], zero, positive)
            program[zero] = Instruction("HALT")
            lengths[marker + 2] = 1
            column += 2
    deck = assemble_grid(coefficient, rows, program, lengths)
    return LinearPlacement(deck, program, tuple(entries), coefficient, rows)
