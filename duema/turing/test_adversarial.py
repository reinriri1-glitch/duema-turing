"""命令グラフから直接求めた履歴と、転送網の実行結果を照合する。"""
from itertools import product
from unittest import TestCase
from unittest.mock import patch

from row_tape import Network, arithmetic
from verify_design import verify


class Adversarial(TestCase):
    def check_trace(self, program, net, inputs):
        # 流入順は初期入口、命令番号順、DEC は正枝→ゼロ枝。
        # 同じ行き先でも枝を区別し、到達不能命令からの辺も数える。
        incoming = [[] for _ in program]
        incoming[0].append(None)
        for pc, ins in enumerate(program):
            for branch, dest in enumerate(ins[2:]):
                incoming[dest].append((pc, branch))

        regs = list(inputs)
        pc, history = 0, 0
        head = net.start
        n = 2**regs[0] * 3**regs[1]
        labels = set(net.labels.values())
        for _ in range(5):
            for _ in range(10000):
                if head in labels:
                    break
                i, j = head
                node = net.nodes[i]
                quotient, port = divmod(n, node.outputs)
                n = quotient * node.inputs + j
                head = net.edges[i, port]
            else:
                self.fail("転送上限までに命令境界へ到達しない")
            self.assertEqual(head, net.labels[pc])
            self.assertEqual(n, 2**regs[0] * 3**regs[1] * 5**history, "境界の符号値")
            ins = program[pc]
            if ins[0] == "HALT":
                self.assertEqual(net.nodes[head[0]].outputs, 0)
                return
            r = ins[1]
            branch = 0
            if ins[0] == "INC":
                regs[r] += 1
            elif regs[r]:
                regs[r] -= 1
            else:
                branch = 1
            dest = ins[2 + branch]
            edges = incoming[dest]
            history = len(edges) * history + edges.index((pc, branch))
            pc = dest
            head = net.edges[head[0], 0]

    def test_all_two_instruction_graphs(self):
        instructions = [("HALT",)]
        instructions.extend(("INC", *args) for args in product(range(2), repeat=2))
        instructions.extend(("DEC", *args) for args in product(range(2), repeat=3))
        for program in product(instructions, repeat=2):
            net = arithmetic(program)
            for inputs in product(range(2), repeat=2):
                with self.subTest(program=program, inputs=inputs):
                    self.check_trace(program, net, inputs)

    def test_history_only_mutation(self):
        program = [["INC", 0, 1], ["HALT"]]
        inc = Network.inc
        # 2倍を10倍に変えても2と3の指数は正しいまま。
        with patch.object(Network, "inc", lambda net, tail, p: inc(net, tail, 5*p)):
            damaged = arithmetic(program)
        with self.assertRaisesRegex(AssertionError, "境界の符号値"):
            self.check_trace(program, damaged, (0, 0))

    def test_last_cycle_and_nonhalting_run(self):
        run = dict(input=[0, 0], output=[1, 0], limit=1000)
        spec = dict(model="evolved_rows", program=[["INC", 0, 1], ["HALT"]], runs=[run])
        report = verify(spec)
        self.assertTrue(report["ok"], report)
        cycles = report["checks"][-1]["cases"]
        run["limit"] = cycles
        self.assertTrue(verify(spec)["ok"])
        run["limit"] -= 1
        self.assert_timeout(verify(spec))
        # 期待値と一致する瞬間があっても HALT は到達不能。
        spec["program"][0][2] = 0
        # 660816周期後に命令0へ戻り、符号値10（入力1, 0、履歴1）となる。
        run["limit"] = 660817
        self.assert_timeout(verify(spec))

    def assert_timeout(self, report):
        self.assertFalse(report["ok"])
        self.assertIn("上限までに停止", report["checks"][-1]["counterexample"]["理由"])
