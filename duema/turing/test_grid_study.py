"""非互いに素な格子と、中継を含む列の検算。"""

import unittest
from random import Random

from check_entries import Instruction, decode, run, solve_lengths
from grid_study import assemble_grid, branching_loop, grid_destinations, increment_loop, place_linear, relay_example
from placement_study import deck_trace


class GridStudyTest(unittest.TestCase):
    def test_grid_formula(self):
        self.assertEqual(grid_destinations(0, 5, 7, 1), (5, 10))
        self.assertEqual(grid_destinations(31, 5, 7, 2), (1, 11))

    def test_inverse_method_does_not_cover_grid(self):
        with self.assertRaises(ValueError):
            solve_lengths(35, 1, 5, 10, 5, 4)

    def test_relay_deck_and_execution(self):
        deck, program = relay_example()
        self.assertEqual(deck.count("W"), 35)
        self.assertEqual(deck.count("L"), 15)
        for marker, instruction in program.items():
            self.assertEqual(decode(deck, marker, 5, 4), instruction)
        self.assertEqual(run(deck, 0, 0, 2, 10, 5, 4), (0, 2, 16, 3))
        self.assertEqual(run(deck, 0, 1, 2, 10, 5, 4), (0, 2, 10, 1))
        self.assertEqual(run(deck, 0, 2, 2, 10, 5, 4), (1, 2, 10, 1))

    def test_increment_loop(self):
        deck, program = increment_loop()
        self.assertEqual(deck.count("W"), 15)
        for marker, instruction in program.items():
            self.assertEqual(decode(deck, marker, 3, 2), instruction)
        for initial in range(3):
            states = deck_trace(deck, 0, initial, 2, 16, 3, 2)
            self.assertEqual([state for state in states if state[0] == 0],
                             [(0, initial + turn, 2) for turn in range(4)])

    def test_two_branches_merge_back(self):
        deck, program = branching_loop()
        self.assertEqual(deck.count("W"), 48)
        for marker, instruction in program.items():
            self.assertEqual(decode(deck, marker, 4, 3), instruction)
        for initial0 in range(4):
            for initial1 in range(3):
                states = deck_trace(deck, 0, initial0, initial1, 37, 4, 3)
                self.assertEqual([state for state in states if state[0] == 0],
                                 [(0, max(initial0 - turn, 0), initial1)
                                  for turn in range(5)])

    def test_branching_loop_scales(self):
        for coefficient in range(4, 13):
            for register in (0, 1):
                deck, program = branching_loop(coefficient, register)
                self.assertEqual(deck.count("W"), 3 * coefficient * coefficient)
                self.assertEqual(len(program), 1 + 2 * coefficient * 2)
                for other_value in (0, 2):
                    initial = [other_value, other_value]
                    initial[register] = 2
                    states = deck_trace(deck, 0, initial[0], initial[1],
                                        3 * (1 + 2 * coefficient) + 1,
                                        coefficient, coefficient - 1)
                    expected = []
                    for value in (2, 1, 0, 0):
                        values = initial.copy()
                        values[register] = value
                        expected.append((0, values[0], values[1]))
                    self.assertEqual([state for state in states if state[0] == 0], expected)

    def test_rejects_overlapping_reading_regions(self):
        program = {
            0: Instruction("DEC0", 5, 15),
            2: Instruction("INC1"),
            5: Instruction("HALT"),
            15: Instruction("HALT"),
            3: Instruction("HALT"),
        }
        with self.assertRaises(ValueError):
            assemble_grid(5, 7, program, {0: 2})

    def test_200_linear_programs(self):
        rng = Random(20261207)
        for _ in range(200):
            size = rng.randint(5, 40)
            kinds = tuple(rng.choice(("DEC0", "DEC1", "INC0", "INC1"))
                          for _ in range(size - 1)) + ("HALT",)
            placement = place_linear(kinds)
            self.assertEqual(placement.deck.count("W"), placement.coefficient * placement.rows)
            self.assertLessEqual(placement.deck.count("L"), 15 * (size - 1))
            initial_values = [(r0, r1) for r0 in range(3) for r1 in range(3)]
            initial_values.append((size, size))
            for initial0, initial1 in initial_values:
                values = [initial0, initial1]
                steps = 0
                expected_states = []
                for index, kind in enumerate(kinds):
                    marker = placement.entries[index]
                    expected_states.append((marker, values[0], values[1]))
                    if kind == "HALT":
                        break
                    register = int(kind[-1])
                    if kind.startswith("INC"):
                        values[register] += 1
                        steps += 3
                    elif values[register] == 0:
                        marker = placement.program[marker].zero
                        steps += 1
                        expected_states.append((marker, values[0], values[1]))
                        break
                    else:
                        values[register] -= 1
                        steps += 1
                self.assertEqual(
                    run(placement.deck, placement.entries[0], initial0, initial1,
                        3 * size, placement.coefficient, placement.coefficient - 1),
                    (values[0], values[1], marker, steps),
                )
                physical_states = deck_trace(
                    placement.deck, placement.entries[0], initial0, initial1,
                    3 * size, placement.coefficient, placement.coefficient - 1,
                )
                entry_set = set(placement.entries)
                logical_states = [state for state in physical_states
                                  if state[0] in entry_set or
                                  placement.program[state[0]].kind == "HALT"]
                self.assertEqual(logical_states, expected_states)


if __name__ == "__main__":
    unittest.main()
