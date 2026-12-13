"""任意の二カウンタ命令グラフを斜めの専用中継路へ配置する。"""

from dataclasses import dataclass

from check_entries import Instruction
from grid_study import assemble_grid, grid_destinations


@dataclass(frozen=True)
class LogicalInstruction:
    kind: str
    target: int | None = None
    zero: int | None = None
    positive: int | None = None


@dataclass(frozen=True)
class Placement:
    deck: str
    program: dict[int, Instruction]
    entries: tuple[int, ...]
    coefficient: int
    rows: int


def place(program: tuple[LogicalInstruction, ...]) -> Placement:
    """すべての枝に専用の斜め中継路を割り当てる。"""
    size = len(program)
    if size == 0:
        raise ValueError("命令がない")
    edges: list[tuple[int, str, int]] = []
    for source, instruction in enumerate(program):
        kind = instruction.kind
        if kind == "HALT":
            continue
        if kind not in {"INC0", "INC1", "DEC0", "DEC1"}:
            raise ValueError("命令の種類が違う")
        if kind.startswith("INC"):
            if instruction.target is None or not 0 <= instruction.target < size:
                raise ValueError("増加の行き先が違う")
            edges.append((source, "next", instruction.target))
        else:
            for branch, target in (("zero", instruction.zero),
                                   ("positive", instruction.positive)):
                if target is None or not 0 <= target < size:
                    raise ValueError("減算の行き先が違う")
                edges.append((source, branch, target))

    edge_count = len(edges)
    coefficient = 24 * size + 16
    bases = [8 * size + 8 * edge + 8 for edge in range(edge_count)]
    maximum_base = bases[-1] if bases else 8 * size
    rows = maximum_base + 2 * coefficient + 8
    entries = tuple(8 * source * coefficient for source in range(size))
    placed: dict[int, Instruction] = {}
    lengths: dict[int, int] = {}

    def relay(marker: int, register: int, b: int) -> int:
        if not 1 <= b < rows:
            raise AssertionError("中継の読込長が不正")
        if marker in placed:
            raise ValueError("中継の入口が重なる")
        placed[marker] = Instruction(f"INC{register}")
        dec = (marker + 1) % (coefficient * rows)
        zero, positive = grid_destinations(dec, coefficient, rows, b)
        if dec in placed:
            raise ValueError("中継の減算が重なる")
        placed[dec] = Instruction(f"DEC{register}", zero, positive)
        lengths[dec] = b
        return positive

    for source, instruction in enumerate(program):
        marker = entries[source]
        kind = instruction.kind
        if kind == "HALT":
            placed[marker] = Instruction("HALT")
        elif kind.startswith("INC"):
            placed[marker] = Instruction(kind)
        else:
            zero, positive = grid_destinations(marker, coefficient, rows, 1)
            placed[marker] = Instruction(kind, zero, positive)
            lengths[marker] = 1

    for edge, (source, branch, target) in enumerate(edges):
        base = bases[edge]
        logical = program[source]
        if branch == "next":
            marker = entries[source] + 1
            first_column = 1
            register = 1 - int(logical.kind[-1])
        else:
            marker = entries[source] + (1 if branch == "zero" else 2) * coefficient
            first_column = 0
            register = 1 - int(logical.kind[-1])
        for column in range(first_column, coefficient):
            if column == first_column:
                next_row = base + 2 * (column + 1)
                # 最初の中継を枝専用の行へ送る。
                source_row = marker // coefficient
                b = next_row - source_row - 1
            elif column == coefficient - 1:
                # 末尾だけ周回して論理命令の行へ戻す。
                b = rows + 8 * target - (base + 2 * coefficient)
            else:
                b = 1
            marker = relay(marker, register, b)
            expected = (base + 2 * (column + 1)) * coefficient + (column + 1)
            if column == coefficient - 1:
                expected = entries[target]
            if marker != expected % (coefficient * rows):
                raise AssertionError("中継の到着が違う")

    deck = assemble_grid(coefficient, rows, placed, lengths)
    return Placement(deck, placed, entries, coefficient, rows)
