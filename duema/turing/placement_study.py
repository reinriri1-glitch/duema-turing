"""五種類入口の配置候補を検査する。配置の存在を保証するコードではない。"""

from dataclasses import dataclass
from random import Random

from check_entries import Instruction, assemble, decode, solve_lengths


@dataclass(frozen=True)
class Collision:
    marker: int
    old: int
    new: int
    source: int


def required_gaps(marker_count: int, marker: int, instruction: Instruction) -> dict[int, int]:
    """一つの入口が要求する各目印直後の L 枚数を返す。"""
    if instruction.kind == "HALT":
        return {marker: 0}
    prefix = {"DEC0": 1, "DEC1": 2, "INC0": 3, "INC1": 4}[instruction.kind]
    gaps = {marker: prefix}
    if instruction.kind.startswith("INC"):
        return gaps
    if instruction.zero is None or instruction.positive is None:
        raise ValueError("減算の行き先がない")
    body = (marker + 1) % marker_count
    a, b = solve_lengths(marker_count, body, instruction.zero, instruction.positive)
    gaps[body] = gaps.get(body, 0) + 3
    for end in (body + a, body + a + b):
        index = end % marker_count
        gaps[index] = gaps.get(index, 0) + 1
    for offset in range(1, a + b):
        gaps.setdefault((body + offset) % marker_count, 0)
    return gaps


def first_collision(marker_count: int, program: dict[int, Instruction]) -> Collision | None:
    """入口を順に重ね、異なる L 枚数を要求する最初の場所を返す。"""
    used: dict[int, int] = {}
    for source, instruction in program.items():
        for marker, count in required_gaps(marker_count, source, instruction).items():
            old = used.get(marker)
            if old is not None and old != count:
                return Collision(marker, old, count, source)
            used[marker] = count
    return None


def trace(program: dict[int, Instruction], start: int, r0: int, r1: int, steps: int) -> list[tuple[int, int, int]]:
    """指定した命令数まで、入口とレジスタ値の足取りを記録する。"""
    marker = start
    result = []
    for _ in range(steps):
        result.append((marker, r0, r1))
        instruction = program[marker]
        if instruction.kind == "HALT":
            break
        register = 0 if instruction.kind.endswith("0") else 1
        values = [r0, r1]
        if instruction.kind.startswith("INC"):
            values[register] += 1
            marker += 1
        elif values[register] == 0:
            marker = instruction.zero
        else:
            values[register] -= 1
            marker = instruction.positive
        r0, r1 = values
    return result


def deck_trace(deck: str, start: int, r0: int, r1: int, steps: int,
               coefficient: int = 6, offset: int = 7) -> list[tuple[int, int, int]]:
    """札から毎回復号して、同じ形の足取りを記録する。"""
    marker = start
    result = []
    marker_count = deck.count("W")
    for _ in range(steps):
        result.append((marker, r0, r1))
        instruction = decode(deck, marker, coefficient, offset)
        if instruction.kind == "HALT":
            break
        register = 0 if instruction.kind.endswith("0") else 1
        values = [r0, r1]
        if instruction.kind.startswith("INC"):
            values[register] += 1
            marker = (marker + 1) % marker_count
        elif values[register] == 0:
            marker = instruction.zero
        else:
            values[register] -= 1
            marker = instruction.positive
        r0, r1 = values
    return result


def trial_graphs(count: int = 200, seed: int = 20261207) -> dict[str, int]:
    """素朴な順序配置を試す。失敗は一般の配置不能を意味しない。"""
    rng = Random(seed)
    result = {"placed": 0, "placed_with_dec": 0, "collision": 0, "decode_failure": 0, "trace_matches": 0}
    primes = [p for p in range(101, 601, 2) if all(p % d for d in range(3, int(p**0.5) + 1, 2))]
    for _ in range(count):
        size = rng.randint(5, 40)
        kinds = [rng.choice(("HALT", "DEC0", "DEC1", "INC0", "INC1")) for _ in range(size - 1)]
        kinds.append("HALT")
        # INC の次の命令だけ隣接させ、DEC と他の入口は8目印ずつ離す。
        markers = [0]
        for kind in kinds[:-1]:
            markers.append(markers[-1] + (1 if kind.startswith("INC") else 8))
        marker_count = next(p for p in primes if p > markers[-1] + 20)
        program = {}
        for index, kind in enumerate(kinds):
            if kind.startswith("DEC"):
                program[markers[index]] = Instruction(kind, rng.choice(markers), rng.choice(markers))
            else:
                program[markers[index]] = Instruction(kind)
        if first_collision(marker_count, program):
            result["collision"] += 1
            continue
        try:
            deck, _ = assemble(marker_count, program)
            if any(decode(deck, marker) != instruction for marker, instruction in program.items()):
                raise ValueError("復号が異なる")
        except ValueError:
            result["decode_failure"] += 1
        else:
            result["placed"] += 1
            result["placed_with_dec"] += any(kind.startswith("DEC") for kind in kinds)
            for r0 in range(3):
                for r1 in range(3):
                    if trace(program, markers[0], r0, r1, 60) != deck_trace(deck, markers[0], r0, r1, 60):
                        raise AssertionError("足取りが異なる")
                    result["trace_matches"] += 1
    return result


if __name__ == "__main__":
    print(trial_graphs())
