"""到着係数を変えた抽象列で、同じ順序配置を試す。"""

from random import Random

from check_entries import Instruction, assemble, decode
from placement_study import deck_trace, trace


def trial(count: int = 200, seed: int = 20261207,
          coefficients: tuple[int, ...] = (6, 30, 120)) -> dict[int, int]:
    """固定した入口位置で各係数を試す。成功数は一般配置の成否ではない。"""
    rng = Random(seed)
    result = {coefficient: 0 for coefficient in coefficients}
    primes = [p for p in range(101, 601, 2)
              if all(p % d for d in range(3, int(p**0.5) + 1, 2))]
    for _ in range(count):
        size = rng.randint(5, 40)
        kinds = [rng.choice(("HALT", "DEC0", "DEC1", "INC0", "INC1"))
                 for _ in range(size - 1)] + ["HALT"]
        markers = [0]
        for kind in kinds[:-1]:
            markers.append(markers[-1] + (1 if kind.startswith("INC") else 8))
        marker_count = next(p for p in primes if p > markers[-1] + 20)
        program = {}
        for index, kind in enumerate(kinds):
            if kind.startswith("DEC"):
                program[markers[index]] = Instruction(
                    kind, rng.choice(markers), rng.choice(markers))
            else:
                program[markers[index]] = Instruction(kind)
        for coefficient in coefficients:
            try:
                deck, _ = assemble(marker_count, program, coefficient=coefficient)
            except ValueError:
                continue
            if all(decode(deck, marker, coefficient=coefficient) == instruction
                   for marker, instruction in program.items()):
                for r0 in range(3):
                    for r1 in range(3):
                        if trace(program, markers[0], r0, r1, 60) != deck_trace(
                                deck, markers[0], r0, r1, 60, coefficient):
                            raise AssertionError("足取りが異なる")
                result[coefficient] += 1
    return result


if __name__ == "__main__":
    print(trial())
