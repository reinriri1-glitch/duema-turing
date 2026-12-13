"""kirame_board の P の同一ジャッジ件数だけを可変にした循環山札。"""
from dataclasses import dataclass
from math import gcd

from board_compiler import validate


@dataclass(frozen=True)
class Node:
    inputs: int
    outputs: int
    src: int = 0


class Network:
    """入口 j から値 n を受け、出口 n%q に b*(n//q)+j を送る。
    b は入口数、q は出口数。q=0 は停止。"""
    def __init__(self):
        self.nodes = []
        self.edges = {}
        self.incoming = {}
        self.start = None
        self.labels = {}

    def node(self, b=1, q=1, src=0):
        self.nodes.append(Node(b, q, src))
        return len(self.nodes)-1

    def wire(self, tail, head):
        i, j = head
        assert 0 <= j < self.nodes[i].inputs and head not in self.incoming
        if tail is None:
            assert self.start is None
            # 命令0への戻り辺があると最初の合流は R1 入力になる。
            # 準備盤面は常に R0 に n を置くので、先頭で n を移す。
            if self.nodes[i].src:
                bridge = self.node()
                self.wire(None, (bridge, 0))
                self.wire((bridge, 0), head)
                return
            self.start = head
        else:
            a, k = tail
            assert 0 <= k < self.nodes[a].outputs and tail not in self.edges
            if self.nodes[a].src == self.nodes[i].src:
                mid = self.node(src=1-self.nodes[i].src)
                self.wire(tail, (mid, 0))
                self.wire((mid, 0), head)
                return
            self.edges[tail] = head
        self.incoming[head] = tail

    def split(self, tail, prime):
        # 素数で割れれば指数を1減らし、割れなければ元に戻す。
        a = self.node(q=prime)
        z = self.node(b=prime, src=1)
        self.wire(tail, (a, 0))
        for j in range(1, prime):
            self.wire((a, j), (z, j))
        return (a, 0), (z, 0)

    def join(self, positive, zero, prime):
        # 指数が正の経路とゼロの経路を、値を保ったまま合流。
        z = self.node(q=prime, src=1)
        a = self.node(q=prime, src=1)
        c = self.node(b=prime)
        self.wire(zero, (z, 0))
        self.wire(positive, (a, 0))
        for j in range(prime):
            self.wire((a if j == 0 else z, j), (c, j))
        return (c, 0)

    def inc(self, tail, prime):
        a = self.node(b=prime, src=1-self.nodes[tail[0]].src)
        self.wire(tail, (a, 0))
        return (a, 0)

    def record(self, arrivals, h, t):
        # h の指数を1ずつ減らし、t の指数に k 倍と入口番号を記録。
        k = len(arrivals)
        start = self.node()
        loop, done = self.split((start, 0), h)
        for j in reversed(range(k)):
            loop = self.inc(loop, t)
            loop = self.join(loop, arrivals[j], t)
        self.wire(loop, (start, 0))
        return done


def arithmetic(program):
    program = [list(ins) for ins in program]
    validate(program)
    net = Network()
    arrivals = {i: [] for i in range(len(program))}
    arrivals[0].append(None)
    for i, ins in enumerate(program):
        a = net.node(q=0 if ins[0] == "HALT" else 1)
        net.labels[i] = (a, 0)
        if ins[0] == "INC":
            arrivals[ins[2]].append(net.inc((a, 0), (2, 3)[ins[1]]))
        if ins[0] == "DEC":
            pos, zero = net.split((a, 0), (2, 3)[ins[1]])
            arrivals[ins[2]].append(pos)
            arrivals[ins[3]].append(zero)
    for i, tails in arrivals.items():
        if not tails:
            continue
        if len(tails) > 1:
            hist = net.record(tails, 5, 7)
            tail = net.record([hist], 7, 5)
        else:
            tail = tails[0]
        net.wire(tail, net.labels[i])
    return net


@dataclass(frozen=True)
class Tape:
    deck: str
    p: int
    rows: int
    period: int
    waiting: dict

    def index(self, row, time=0):
        return ((2*self.p+3)*time - self.p*row) % len(self.deck)


def compile_rows(net):
    # 入口ごとの待機行を演算行の直前に並べる。
    waiting, active = {}, []
    m = 0
    for i, op in enumerate(net.nodes):
        for j in reversed(range(op.inputs)):
            if (i, j) in net.incoming:
                waiting[i, j] = m
                m += 1
        active.append(m)
        m += 1
    m |= 1
    frames = []

    def pair(*patches):
        frames.append(patches)

    def hop(row, r, test=False):
        nxt = (row+1) % m
        # 負になった側の2撃目は必ず次行の W。
        pair((row, r, "LL" if test else "LW"), (nxt, r, "LW"))
        return nxt

    for i, op in enumerate(net.nodes):
        a, r = active[i], 1-op.src
        for j in reversed(range(op.inputs)):
            if (i, j) in waiting:
                row = waiting[i, j]
                pair((row, r, "LL"))
                while row != a:
                    row = hop(row, r)
            pair((a, r, "WW"))
    halt_at = len(frames)
    pair()
    for i, op in enumerate(net.nodes):
        a, r = active[i], op.src
        if not op.outputs:
            continue
        pair((a, r, "LL"))
        for j in range(op.outputs):
            row = hop(a, r, True)
            if (i, j) in net.edges:
                target = waiting[net.edges[i, j]]
                while row != target:
                    row = hop(row, r)
                pair((target, r, "WW"))
        pair((a, r, "WW"))
    while gcd(m, 2*len(frames)) != 1:
        pair()
    period = 2*len(frames)
    # p=3t、t は周期の倍数、2t+1 は行数の倍数。
    t = period * (-pow(2*period, -1, m) % m)
    tape = Tape("L" * (3*m*period), 3*t, m, period, waiting)
    deck = bytearray(tape.deck, "ascii")
    stops = {active[i] for i, op in enumerate(net.nodes) if not op.outputs}
    for k, frame in enumerate(frames):
        signs = [['WL','WL'] for _ in range(m)]
        for row, r, word in frame:
            signs[row][r] = word
        for row, (x, y) in enumerate(signs):
            for h in range(2):
                pos = tape.index(row, 2*k+h)
                if k == halt_at and h == 0 and row in stops:
                    deck[pos] = ord("W")
                deck[pos+1] = ord(x[h])
                deck[(pos+tape.p+2) % len(deck)] = ord(y[h])
    return Tape(deck.decode("ascii"), tape.p, m, period, waiting)


class Wheel:
    """実行に必要なのは W/L 列、P 件数、初期パワー、先頭位置だけ。"""
    def __init__(self, tape, x, y, offset=0):
        self.deck = tape.deck
        self.p = tape.p
        self.pos = offset
        self.regs = [2*x, 2*y]
        self.halted = False

    def read(self):
        w = self.deck[self.pos] == "W"
        self.pos = (self.pos+1) % len(self.deck)
        return w

    def cycle(self):
        if self.halted:
            raise ValueError("停止済み")
        if self.read():
            self.halted = True
            self.pos = (self.pos+self.p) % len(self.deck)
            return
        for r in (0, 1):
            self.regs[r] += 1 if self.read() else -1
            if self.regs[r] >= 0:
                self.pos = (self.pos+self.p) % len(self.deck)
            elif self.regs[r] < -1:
                raise ValueError("パワー下限違反")
