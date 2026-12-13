"""共用R/Uによる二段の札消費とタップ位相を検算する。"""

from dataclasses import dataclass


@dataclass
class Guard:
    r: bool = True
    u: bool = False


def judge(guard: Guard, letter: str, b_cost: int) -> str:
    assert (guard.r, guard.u) == (True, False)
    assert letter in "WL" and b_cost in (4, 6)
    a_cost = 6 if letter == "W" else 3
    if a_cost >= b_cost:
        # ビヨンセがB全体を伏せ、勝ったU自身だけが起きる。
        guard.r = guard.u = False
        guard.u = True
        return "U"
    # Rがブロックし、勝ったR自身が起きる。Uは伏のまま。
    guard.r = False
    guard.r = True
    return "R"


def route(word: str, b_costs: tuple[int, int]) -> tuple[str, int, Guard]:
    guard = Guard()
    for k, letter in enumerate(word[:2]):
        signal = judge(guard, letter, b_costs[k])
        if signal == "U":
            return f"O{k}", k + 1, guard
        assert (guard.r, guard.u) == (True, False)
    return "F2", 2, guard


def test_two_stage_four_words_and_b_costs() -> None:
    expected = {"WW": ("O0", 1), "WL": ("O0", 1),
                "LW": ("O1", 2), "LL": ("F2", 2)}
    for word, result in expected.items():
        for b0 in (4, 6):
            for b1 in (4, 6):
                output, reads, guard = route(word, (b0, b1))
                assert (output, reads) == result
                assert (guard.r, guard.u) == ((False, True) if "W" in word[:reads] else (True, False))

