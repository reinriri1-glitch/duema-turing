"""60枚の準備案のゾーン収支。記号は 進化案の準備.md。"""
from collections import Counter

from evolve_setup import assemble


def cards(names):
    return Counter(names.split())


def move(src, dest, name, n=1):
    if n < 0 or src[name] < n:
        raise ValueError((name, n, +src))
    src[name] -= n
    dest[name] += n


class Zones:
    def __init__(self):
        self.mana = cards("I I C E Shark Noble V Mask Mask Mask")
        self.field = cards("A rugi")
        self.shields = cards("Ksr Wap")
        self.hand = cards("R T H H U pat G Angel Lost IG B BI J J J J Rin Chiki bear food aga maria ham bra Ren Ren Ren Ren Solar Rev Lev Love Sa Moon Moon Down Tap Gift Sonic F S N N N N")
        self.grave = Counter()
        self.deck = cards("V")
        self.draws = "J J J J Rin Chiki bear food aga maria ham bra Ren Ren Ren Ren Solar Rev Lev Love Sa".split()
        for name in self.draws:
            move(self.hand, self.deck, name)
        assert self.deck.total() == 22 and self.hand.total() == 5+28+3-12
        self.start = self.total()
        assert self.start.total() == 60 and max(self.start.values()) == 4
        self.packs = Counter()
        self.steps = Counter()

    def total(self):
        return self.mana + self.field + self.shields + self.hand + self.grave + self.deck

    def cast(self, name, charger=False):
        move(self.hand, self.mana if charger else self.grave, name)
        self.steps[name] += 1

    def reset(self, target=None):
        self.cast("R")
        self.hand.update(self.mana)
        self.mana.clear()
        for spell in ("R", target):
            if spell:
                self.cast("I", True)
                move(self.grave, self.hand, spell)

    def loop(self, spell, count=1):
        # 同一の X,R,I,I が続く場合に限り後続回をまとめる。
        assert count >= 0 and spell not in ("R", "I", "Rev", "Solar", "S", "N")
        if count:
            self.cast(spell)
            self.reset(spell)
            assert +self.mana == cards("I I")
            for name in (spell, "R", "I", "I"):
                self.steps[name] += count-1

    def supply(self, name, count):
        assert name in ("W", "L")
        self.loop("C", count)
        self.packs[name] += count
        self.hand[name] += count

    def drop(self, name, count=1):
        assert name != "E"
        self.loop("E", count)
        move(self.hand, self.grave, name, count)

    def summon(self, name):
        self.drop(name)
        self.loop("IG")
        move(self.grave, self.field, name)

    def kill(self, name):
        self.loop("Love")
        move(self.field, self.grave, name)

    def pay(self, name, color, cost, deploy=True):
        # 支払い後は必ず逆流。チャージャーは単色でアンタップイン。
        assert +self.mana == cards("I I")
        if color == "light":
            self.cast("Solar", True)
        elif color == "dark":
            self.cast("Rev", True)
            move(self.grave, self.hand, "W")
        elif color == "fire":
            self.cast("N", True)
        elif color == "water":
            for _ in range(cost-2):
                self.cast("N", True)
        else:
            raise ValueError(color)
        assert self.mana.total() >= cost
        if deploy:
            move(self.hand, self.field, name)
        else:
            assert self.field[name]
        self.reset()
        self.supply("W", 1)  # I 2枚をマナに戻す

    def evolve(self, name):
        if name == "Chiki":
            self.loop("Gift")  # Ren はシンパシーで1マナ
        self.pay(name, "light" if name == "Ren" else "fire", 1)

    def build(self, p, x, y, *, cip=True):
        # 先攻29ターン目の初動。7水と闇のある10マナ。
        for name in ("T", "U", "H", "H", "G"):
            self.cast(name)
        self.reset("U")
        self.loop("Angel")
        self.loop("U")  # Angel でタップされたルギヌスを Sonic で起こす
        self.loop("Lost")
        # E で2枚ずつ、最後は1枚だけ。捨てる札はパックで補う。
        self.supply("W", 11)
        for i in range(0, len(self.draws), 2):
            for name in self.draws[i:i+2]:
                move(self.deck, self.hand, name)
            self.drop("W")
        assert self.deck == cards("V")
        self.pay("Shark", "water", 2)
        self.summon("W")
        for name in ("food", "pat", "aga", "ham", "maria", "bear", "bra"):
            self.summon(name)
        for name in ("Wap", "Ksr"):
            move(self.shields, self.hand, name)
        self.loop("BI")
        # 602.3a に関して起動者全員を攻撃可能にしておく。
        self.summon("Sa")
        units, tune, battles, boost = assemble(p, x, y)
        # 以下はゾーンの変化が同じ反復を合算。Tap と Lev は実際には交互に唱える。
        self.loop("Tap", boost)
        self.loop("Lev", boost)
        self.summon("J")
        self.loop("B", 8)  # 各提供元への付与。U は隣接する付与の間に使う
        self.loop("U", 7)
        self.kill("J")
        self.loop("IG")
        move(self.grave, self.field, "J")
        self.summon("J")
        self.loop("BI", 2)
        self.loop("B", 4)
        self.evolve("Ren")
        self.evolve("Ren")
        if cip:
            move(self.grave, self.field, "W")
            self.kill("W")
        for name in ("J", "J", "Rin"):
            self.summon(name)
        # ベア、ハム、マリア、ブラは2回ずつ渡す。
        self.loop("U", 4+p-1)
        self.loop("B", battles-12)
        self.evolve("Ren")
        assert not +self.shields
        self.evolve("Ren")
        self.evolve("Chiki")
        for name in ("maria", "bra", "ham", "bear", "aga", "rugi", "food", "pat", "W"):
            self.kill(name)
        # Sa に付いた2種族を消す。破壊時に出すウエポンはない。
        self.kill("Sa")
        self.loop("IG")
        move(self.grave, self.field, "Sa")
        self.pay("Noble", "water", 4)
        for name in ("Moon", "Moon", "Wap", "Ksr"):
            self.summon(name)
        for _ in range(3):
            self.pay("Mask", "dark", 2)
            self.pay("Mask", "dark", 2, False)
        self.loop("Down")
        for up, down in tune.values():
            self.loop("Tap", up)
            self.loop("Lev", up)
        self.loop("Tap", 10)
        for up, down in tune.values():
            self.loop("B", down)
        self.loop("IG")
        move(self.grave, self.field, "bear")
        assert self.field == cards("A Noble Shark J J J J Ren Ren Ren Ren Rin Chiki Mask Mask Mask Sa Moon Moon Wap Ksr bear")
        assert +self.mana == cards("I I")
        assert self.total() == self.start + self.packs
        return units

    def exchange(self, word):
        keep = cards("C E R S N N N N F")
        assert keep <= self.hand
        for name, n in (self.hand-keep).items():
            self.drop(name, n)
        n = len(word)
        extra = n - self.deck.total() - self.grave.total()
        if extra < 0 or word.count("W") < 2 or word.count("L") < 1 or set(word)-set("WL"):
            raise ValueError("列の枚数不足")
        self.supply("W", extra)
        self.drop("W", extra)
        self.supply("W", word.count("W")-2)
        self.supply("L", word.count("L")-1)
        self.deck.update(self.grave)
        self.grave.clear()
        self.cast("F")
        for name in ("S", "N", "N", "N", "N"):
            self.cast(name, True)
        assert self.hand.total() == self.deck.total() == n
        self.hand, self.deck = self.deck, self.hand
        assert self.deck == cards("C E R") + Counter(W=word.count("W")-2, L=word.count("L")-1)
        assert self.mana == cards("I I S N N N N") and self.grave == cards("F")
        assert self.total() == self.start+self.packs
        return extra


if __name__ == "__main__":
    from row_tape import arithmetic, compile_rows
    from minsky_machine import EX1_PROG
    net = arithmetic(EX1_PROG)
    t = compile_rows(net)
    i = t.index(t.waiting[net.start])
    z = Zones()
    z.build(t.p, 0, 1)
    print("全交換前の補充", z.exchange(t.deck[i:]+t.deck[:i]))
    print("開封", z.packs.total(), "山札", z.deck.total(), "手札", z.hand.total())
    print("マナ", z.mana, "墓地", z.grave, "場", +z.field)

def opponent():
    return opponent_zones()["start"]


def opponent_zones():
    # B 後攻28ターンまで。7種の能力なしを各4枚、略号は下記。
    spare = Counter({name: 4 for name in "WLabcde"})
    shields = cards("BI B B")
    for name in "de":
        move(spare, shields, name)
    deck = cards("Assembler Assembler")
    field = cards("J J J tag tag star")
    mana = cards("giran")
    for name in "WL":
        move(spare, mana, name)
    hand = spare
    grave = Counter()
    start = deck+shields+hand+field+mana
    assert start.total() == 40 and max(start.values()) <= 4
    assert hand.total()+mana.total()+field.total() == 5+28
    # ティラノ。1回目の戦闘で1体目のジャンボ、2回目で提供元のタギャースツが負ける。
    hand.update(shields)
    shields.clear()
    for name in ("BI", "B", "B"):
        move(hand, grave, name)
    for name in ("J", "tag"):
        move(field, grave, name)
    # 保護済みの受け手以外を2波で戻す。
    for name in ("J", "star", "tag"):
        move(field, hand, name)
    move(mana, field, "giran")
    hand.update(mana)
    mana.clear()
    grave.update(hand)
    hand.clear()
    assert start == grave+deck+field
    assert field == cards("J giran") and deck == cards("Assembler Assembler")
    return dict(start=start, field=field, deck=deck, hand=hand, grave=grave,
                mana=mana, shields=shields)
