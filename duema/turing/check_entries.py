"""五種類の入口を W/L の循環列で検算する抽象モデル。カード効果は扱わない。"""

from dataclasses import dataclass


PREFIX = {"DEC0": 1, "DEC1": 2, "INC0": 3, "INC1": 4}


@dataclass(frozen=True)
class Instruction:
    kind: str
    zero: int | None = None
    positive: int | None = None


def solve_lengths(marker_count: int, body_marker: int, zero: int, positive: int,
                  coefficient: int = 6, offset: int = 7) -> tuple[int, int]:
    """到着式を順に解く。係数と目印数は互いに素とする。"""
    inverse = pow(coefficient, -1, marker_count)
    a = ((zero - body_marker - offset) * inverse) % marker_count
    b = ((positive - body_marker - a - offset) * inverse) % marker_count
    return a, b


def assemble(marker_count: int, program: dict[int, Instruction], coefficient: int = 6,
             offset: int = 7) -> tuple[str, dict[int, tuple[int, int]]]:
    """目印ごとの L 数を置き、重なる指定を拒否して列にする。"""
    if marker_count < 2:
        raise ValueError("目印が少ない")
    gaps: list[int | None] = [None] * marker_count
    lengths = {}

    def put(index: int, count: int) -> None:
        index %= marker_count
        if gaps[index] is not None and gaps[index] != count:
            raise ValueError(f"目印 {index} の L が衝突")
        gaps[index] = count

    for marker, instruction in program.items():
        if not 0 <= marker < marker_count:
            raise ValueError("目印が範囲外")
        if instruction.kind == "HALT":
            put(marker, 0)
        elif instruction.kind in PREFIX:
            put(marker, PREFIX[instruction.kind])
            if instruction.kind.startswith("DEC"):
                if instruction.zero is None or instruction.positive is None:
                    raise ValueError("減算の行き先がない")
                body = (marker + 1) % marker_count
                a, b = solve_lengths(marker_count, body, instruction.zero, instruction.positive,
                                     coefficient, offset)
                lengths[marker] = (a, b)
                # 本体の LLL と、各 W 列を止める L を配置する。
                counts: dict[int, int] = {body: 3}
                for end in (body + a, body + a + b):
                    key = end % marker_count
                    counts[key] = counts.get(key, 0) + 1
                for index, count in counts.items():
                    put(index, count)
                for step in range(1, a + b):
                    index = (body + step) % marker_count
                    if index not in counts:
                        put(index, 0)
        else:
            raise ValueError(f"未知の命令: {instruction.kind}")

    deck = "".join("W" + "L" * (count or 0) for count in gaps)
    # 配置しただけで終えず、実際の列を読んで同じ命令と分岐になるか照合する。
    for marker, instruction in program.items():
        decoded = decode(deck, marker, coefficient, offset)
        if decoded.kind != instruction.kind:
            raise ValueError(f"目印 {marker} の入口が壊れた: {decoded.kind}")
        if instruction.kind.startswith("INC") and (marker + 1) % marker_count not in program:
            raise ValueError("増加の次が入口でない")
        if instruction.kind.startswith("DEC"):
            a, b = lengths[marker]
            body = (marker + 1) % marker_count
            if decoded.zero != (body + coefficient * a + offset) % marker_count:
                raise ValueError("ゼロ枝の到着が違う")
            if decoded.positive != (body + a + coefficient * b + offset) % marker_count:
                raise ValueError("正の枝の到着が違う")
            if decoded.zero != instruction.zero or decoded.positive != instruction.positive:
                raise ValueError("指定の行き先に着かない")
    return deck, lengths


def gaps_of(deck: str) -> list[int]:
    if not deck or deck[0] != "W" or set(deck) - {"W", "L"}:
        raise ValueError("W から始まる W/L 列が必要")
    return [len(part) for part in deck.split("W")[1:]]


def decode(deck: str, marker: int, coefficient: int = 6, offset: int = 7,
           gaps: list[int] | None = None) -> Instruction:
    """入口を実際の W/L 列から読む。到着先は W 目印番号。"""
    if gaps is None:
        gaps = gaps_of(deck)
    count = len(gaps)
    if not 0 <= marker < count:
        raise ValueError("目印が範囲外")
    prefix = gaps[marker]
    if prefix == 0:
        return Instruction("HALT")
    if prefix not in PREFIX.values():
        raise ValueError("前置きが不正")
    kind = next(kind for kind, length in PREFIX.items() if length == prefix)
    if kind.startswith("INC"):
        return Instruction(kind)
    body = (marker + 1) % count
    if gaps[body] < 3:
        raise ValueError("減算本体の LLL がない")
    remaining = gaps[body] - 3
    index = body
    lengths = []
    for _ in range(2):
        run = 0
        while remaining == 0:
            index = (index + 1) % count
            run += 1
            if run >= count:
                raise ValueError("止める L がない")
            remaining = gaps[index]
        remaining -= 1
        lengths.append(run)
    a, b = lengths
    return Instruction(kind, (body + coefficient * a + offset) % count,
                       (body + a + coefficient * b + offset) % count)


def run(deck: str, start: int, r0: int, r1: int, max_steps: int = 100,
        coefficient: int = 6, offset: int = 7) -> tuple[int, int, int, int]:
    """(R0, R1, 停止目印, 実行命令数)を返す。"""
    if min(r0, r1) < 0:
        raise ValueError("レジスタは非負")
    marker = start
    for step in range(max_steps):
        instruction = decode(deck, marker, coefficient, offset)
        if instruction.kind == "HALT":
            return r0, r1, marker, step
        register = 0 if instruction.kind.endswith("0") else 1
        values = [r0, r1]
        if instruction.kind.startswith("INC"):
            values[register] += 1
            marker = (marker + 1) % deck.count("W")
        elif values[register] == 0:
            marker = instruction.zero
        else:
            values[register] -= 1
            marker = instruction.positive
        r0, r1 = values
    raise RuntimeError("停止しない")


def example(transfer_register: int) -> tuple[str, dict[int, tuple[int, int]]]:
    """入力側の全量を出力側へ移す。INCを二度使う。"""
    if transfer_register not in (0, 1):
        raise ValueError("入力レジスタは 0 または 1")
    other = 1 - transfer_register
    program = {
        0: Instruction(f"DEC{transfer_register}", zero=14, positive=9),
        9: Instruction(f"INC{other}"),
        10: Instruction(f"INC{other}"),
        11: Instruction(f"DEC{other}", zero=20, positive=0),
        14: Instruction("HALT"),
        20: Instruction("HALT"),
    }
    return assemble(23, program)


if __name__ == "__main__":
    for source in (0, 1):
        deck, lengths = example(source)
        print(f"R{source}→R{1-source}: W={deck.count('W')} L={deck.count('L')} a,b={lengths}")
        print(deck)
