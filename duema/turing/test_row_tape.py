import unittest
from itertools import product
from random import Random

from check_row_board import check_local
from minsky_machine import EX1_PROG
from row_tape import Network, Wheel, arithmetic, compile_rows


class RowTest(unittest.TestCase):
    def test_return_to_first_instruction(self):
        for program, x, target in (([["INC", 0, 0]], 0, [1, 10]),
                                   ([["DEC", 0, 0, 1], ["HALT"]], 1, [2, 5])):
            net = arithmetic(program)
            self.assertEqual(net.nodes[net.start[0]].src, 0)
            tape = compile_rows(net)
            pos = lambda h: tape.index(tape.waiting[h])
            w = Wheel(tape, 2**x+1, 1, pos(net.start))
            visits = []
            for _ in range(400):
                if w.pos == pos(net.labels[0]):
                    self.assertEqual(w.regs[1], 2)
                    visits.append(w.regs[0]//2-1)
                    if len(visits) == 2 and x == 0:
                        break
                for _ in range(tape.period):
                    w.cycle()
                    if w.halted:
                        break
                if w.halted:
                    break
            self.assertEqual(visits, target)
            self.assertEqual(w.halted, bool(x))
            if w.halted:
                self.assertEqual(w.regs, [12, 2])

    def test_local(self):
        self.assertEqual(check_local(751764), 98)

    def test_physical_trace(self):
        net = arithmetic(EX1_PROG)
        tape = compile_rows(net)
        labels = {tape.index(tape.waiting[v]): i for i, v in net.labels.items()}
        for y in (0, 1):
            w = Wheel(tape, 3**y+1, 1, tape.index(tape.waiting[net.start]))
            visits = []
            for _ in range(400):
                if w.pos in labels:
                    visits.append((labels[w.pos], tuple(w.regs)))
                for _ in range(tape.period):
                    w.cycle()
                    if w.halted:
                        break
                if w.halted:
                    break
            self.assertTrue(w.halted)
            end = (2*(2*5**y+1), 2)
            self.assertEqual(visits, [(0, (2*(3**y+1), 2))]
                             + ([(1, (14, 2))] if y else []) + [(1, end), (2, end)])
            self.assertEqual(tuple(w.regs), end)

    def test_all_ports(self):
        # 全入口・全余り・正逆の行またぎを命令表なしで実行。
        net = Network()
        a, b = net.node(3, 2), net.node(2, 3, 1)
        for j in range(2):
            net.wire((a, j), (b, 1-j))
        for j in range(3):
            net.wire((b, j), (a, (j+1) % 3))
        tape = compile_rows(net)
        self.assertEqual(len({tape.index(r, t) for r in range(tape.rows)
                              for t in range(tape.period)}), len(tape.deck)//3)
        for (i, j), n in product(net.incoming, range(12)):
            op = net.nodes[i]
            u, k = divmod(n, op.outputs)
            head = net.edges[i, k]
            x = [1, 1]
            x[op.src] += n
            w = Wheel(tape, *x, tape.index(tape.waiting[i, j]))
            for _ in range(tape.period*(u+1)):
                w.cycle()
            self.assertEqual(w.pos, tape.index(tape.waiting[head]))
            result = [2, 2]
            result[1-op.src] += 2*(op.inputs*u+j)
            self.assertEqual(w.regs, result)

    def test_compiler(self):
        # 長い経路は転送1回の商・余り式で加速。物理札の検査とは区別する。
        rng = Random(23)
        for _ in range(100):
            size = rng.randrange(1, 10)
            prog = [[rng.choice(("INC", "DEC")), rng.randrange(2), rng.randrange(size)]
                    for _ in range(size-1)] + [["HALT"]]
            for ins in prog:
                if ins[0] == "DEC":
                    ins.append(rng.randrange(size))
            net = arithmetic(prog)
            self.assertEqual(net.nodes[net.start[0]].src, 0)
            labels = {v: i for i, v in net.labels.items()}
            regs = [rng.randrange(3), rng.randrange(3)]
            pc = 0
            n = 2**regs[0]*3**regs[1]
            head = net.start
            visits = 0
            for _ in range(100000):
                if head in labels:
                    self.assertEqual(labels[head], pc)
                    self.assertNotEqual(n % 7, 0)
                    for r, p in enumerate((2, 3)):
                        self.assertNotEqual(n % p**(regs[r]+1), 0)
                        self.assertEqual(n % p**regs[r], 0)
                    visits += 1
                    ins = prog[pc]
                    if ins[0] == "HALT" or visits == 4:
                        break
                    if ins[0] == "INC":
                        regs[ins[1]] += 1
                        pc = ins[2]
                    elif regs[ins[1]]:
                        regs[ins[1]] -= 1
                        pc = ins[2]
                    else:
                        pc = ins[3]
                i, j = head
                op = net.nodes[i]
                u, k = divmod(n, op.outputs)
                n = u*op.inputs+j
                head = net.edges[i, k]
            else:
                self.fail(prog)
