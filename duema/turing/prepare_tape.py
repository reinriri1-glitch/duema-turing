"""山札だけを準備する40枚の例。略号と出典は 山札準備-全交換.md。"""
from collections import Counter
from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class Prepared:
    cards: str
    packs: int
    spells: int
    hand: Counter
    mana: Counter
    grave: Counter


def prepare(word, seed=0):
    n = len(word)
    if n < 22 or set(word) - set("WL") or word.count("W") < 3 or word.count("L") < 2:
        raise ValueError("22枚以上かつW3枚・L2枚以上が必要")
    # 先攻10ターン目、10枚目のマナを置いた時点。小文字も能力なし。
    hand = Counter("ARCE")
    mana = Counter("IIFSNNNNWL")
    grave = Counter()
    vanilla = Counter({c: 4 for c in "WLabcde"}) - Counter("WL")
    pool = list(vanilla.elements())
    shields, deck = pool[:5], pool[5:]
    start = hand + mana + vanilla
    assert sum(start.values()) == 40 and max(start.values()) <= 4
    assert len(deck) == 21
    hand["A"] -= 1  # I で水文明を満たし A を出す。
    packs = spells = 0

    def take(card):
        if hand[card] <= 0:
            raise AssertionError(card)
        hand[card] -= 1

    def repeat(card, chosen):
        nonlocal spells, packs
        take(card)
        if card == "C":
            packs += 1
            hand[chosen] += 1
        elif card == "E":
            take(chosen)
            grave[chosen] += 1
        else:
            raise ValueError(card)
        grave[card] += 1
        take("R")
        hand.update(mana)
        mana.clear()
        grave["R"] += 1
        for target in ("R", card):
            take("I")
            grave[target] -= 1
            hand[target] += 1
            mana["I"] += 1
        spells += 4

    # 独立な1周の合成。大量の同型の周回だけ差分をまとめる。
    for c, times in (("W", word.count("W")-3), ("L", word.count("L")-2),
                     ("W", n-21)):
        repeat_count = min(2, times)
        for _ in range(repeat_count):
            repeat("C", c)
        extra = times-repeat_count
        assert +mana == Counter("II") or times == 0
        hand[c] += extra
        packs += extra
        spells += 4*extra
    count = n-21
    repeat("E", "W")
    hand["W"] -= count-1
    grave["W"] += count-1
    spells += 4*(count-1)
    take("F")
    deck.extend(grave.elements())
    grave.clear()
    Random(seed).shuffle(deck)
    deck = deck[4:] + deck[:4]
    grave["F"] += 1
    assert len(deck) == n
    # S と N 3枚を唱え、N の任意効果は辞退。4枚目だけ全交換する。
    for card in "SNNN":
        take(card)
        mana[card] += 1
    take("N")
    assert sum(hand.values()) == n and min(hand.values()) >= 0
    wins = iter("RC" + "W" * (word.count("W")-2))
    losses = iter("E" + "L" * (word.count("L")-1))
    ordered = "".join(next(wins if c == "W" else losses) for c in word)
    assert Counter(ordered) == +hand
    hand = Counter(deck)
    mana["N"] += 1
    spells += 6
    final = hand + mana + grave + Counter(shields) + Counter(ordered) + Counter("A")
    assert final == start + Counter(W=word.count("W")-3+n-21, L=word.count("L")-2)
    return Prepared(ordered, packs, spells, hand, +mana, +grave)


if __name__ == "__main__":
    from row_tape import arithmetic, compile_rows
    from minsky_machine import EX1_PROG
    net = arithmetic(EX1_PROG)
    tape = compile_rows(net)
    pos = tape.index(tape.waiting[net.start])
    result = prepare(tape.deck[pos:]+tape.deck[:pos])
    print(f"山札{len(result.cards)}枚、開封{result.packs}袋、呪文{result.spells}回")
    print(result.mana, result.grave)
