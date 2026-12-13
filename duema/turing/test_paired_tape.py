import unittest
from itertools import accumulate, product

import jump_sim3 as ref
from paired_tape import Reader, compile_tapes, dec_word


class PairedTapeTest(unittest.TestCase):
    def check_program(self, program, inputs, limit):
        sections, markers = compile_tapes(program)
        offsets = list(accumulate(map(len, sections), initial=0))
        m = len(markers)
        norm = ref.normalize_minsky(program)
        for section in sections:
            self.assertEqual(len(section) % m, -4 % m)
        for x, y in inputs:
            reader = Reader(sections, markers, x, y)
            pc, regs = 0, [x, y]
            for _ in range(limit):
                self.assertEqual((reader.i, reader.j), (offsets[pc], 0))
                ins = norm[pc]
                op = ins[0]
                if op == "HALT":
                    self.assertEqual(reader.section(), "HALT")
                    break
                if op == "NOP":
                    pc = ins[1]
                elif op == "INC":
                    regs[ins[1]] += 1
                    pc = ins[2]
                elif regs[ins[1]]:
                    regs[ins[1]] -= 1
                    pc = ins[2]
                else:
                    pc = ins[3]
                self.assertEqual(reader.section(), "step")
                for _ in range(m-1):
                    if reader.j == 0:
                        break
                    self.assertEqual(reader.section(), "skip")
                self.assertEqual((reader.i, reader.j), (offsets[pc], 0))
                self.assertEqual(reader.regs, [2*n for n in regs])

    def test_examples(self):
        for prog in (ref.EX1_PROG, ref.TOGGLE_PROG, ref.P2_PROG, ref.P3_PROG):
            self.check_program(prog, product(range(15), repeat=2), 100)

    def test_destinations(self):
        for r, p, q in product(range(2), range(5), range(5)):
            prog = [["DEC", r, p, q], ["INC", r, 0], ["NOP", 0],
                    ["INC", 1-r, 0], ["HALT"]]
            self.check_program(prog, product((0, 1, 1000), repeat=2), 10)

    def test_fixed_lengths(self):
        for r in (0, 1):
            self.assertEqual(len(dec_word(r)), 43)
        self.check_program([["HALT"]], [(0, 0)], 1)
        self.check_program([["INC", 0, 0], ["HALT"]], [(0, 1)], 100)
