"""任意グラフの全枝と実行の足取りを札列から検算する。"""

import random
import unittest

from arbitrary_grid import LogicalInstruction, place
from check_entries import decode, gaps_of


def logical_step(program, state, values):
    instruction = program[state]
    values = list(values)
    if instruction.kind == "HALT":
        return state, tuple(values)
    register = int(instruction.kind[-1])
    if instruction.kind.startswith("INC"):
        values[register] += 1
        return instruction.target, tuple(values)
    if values[register] == 0:
        return instruction.zero, tuple(values)
    values[register] -= 1
    return instruction.positive, tuple(values)


def physical_macro(placement, state, values, gaps):
    marker = placement.entries[state]
    values = list(values)
    entry_to_state = {entry: index for index, entry in enumerate(placement.entries)}
    count = len(gaps)
    for step in range(2 * placement.coefficient + 3):
        instruction = decode(placement.deck, marker, placement.coefficient,
                             placement.coefficient - 1, gaps)
        if instruction.kind == "HALT":
            return entry_to_state[marker], tuple(values)
        register = int(instruction.kind[-1])
        if instruction.kind.startswith("INC"):
            values[register] += 1
            marker = (marker + 1) % count
        elif values[register] == 0:
            marker = instruction.zero
        else:
            values[register] -= 1
            marker = instruction.positive
        if marker in entry_to_state:
            return entry_to_state[marker], tuple(values)
    raise AssertionError("論理入口に戻らない")


class ArbitraryGridTest(unittest.TestCase):
    def test_singleton_and_self_loops(self):
        for program in (
            (LogicalInstruction("HALT"),),
            (LogicalInstruction("INC0", target=0),),
            (LogicalInstruction("DEC1", zero=0, positive=0),),
        ):
            placement = place(program)
            gaps = gaps_of(placement.deck)
            for values in ((0, 0), (1, 2)):
                self.assertEqual(physical_macro(placement, 0, values, gaps),
                                 logical_step(program, 0, values))

    def test_all_random_graphs(self):
        rng = random.Random(20261207)
        for graph_number in range(200):
            size = rng.randint(5, 40)
            program = []
            for _ in range(size):
                kind = rng.choice(("HALT", "INC0", "INC1", "DEC0", "DEC1"))
                if kind.startswith("INC"):
                    program.append(LogicalInstruction(kind, target=rng.randrange(size)))
                elif kind.startswith("DEC"):
                    program.append(LogicalInstruction(kind, zero=rng.randrange(size),
                                                      positive=rng.randrange(size)))
                else:
                    program.append(LogicalInstruction(kind))
            program = tuple(program)
            with self.subTest(graph=graph_number, size=size):
                placement = place(program)
                gaps = gaps_of(placement.deck)
                # 各論理命令から両方の減算枝を直接試す。
                for state in range(size):
                    for values in ((0, 0), (2, 3)):
                        self.assertEqual(physical_macro(placement, state, values, gaps),
                                         logical_step(program, state, values))
                # 戻り辺と合流を含む実行を、論理入口ごとに照合する。
                for initial in ((0, 0), (1, 2), (3, 1)):
                    state, values = 0, initial
                    for _ in range(20):
                        actual = physical_macro(placement, state, values, gaps)
                        expected = logical_step(program, state, values)
                        self.assertEqual(actual, expected)
                        state, values = actual
                        if program[state].kind == "HALT":
                            break


if __name__ == "__main__":
    unittest.main()
