"""五段のR位相の必要条件を検算する。選択を強制するカード能力は仮定しない。"""

from dataclasses import dataclass


@dataclass
class Stage:
    r: bool = False
    t: bool = False
    u: bool = False


def blockers(stages: list[Stage]) -> list[int]:
    return [i for i, stage in enumerate(stages) if stage.r]


def untap_candidates(own_creatures: set[str], chouchou: str) -> set[str]:
    """本文の「他のクリーチャー」だけを適用した候補。保護裁定は仮定しない。"""
    return own_creatures - {chouchou}


def step(stages: list[Stage], k: int, letter: str) -> str:
    assert blockers(stages) == [k]
    if letter == "W":
        for stage in stages:
            stage.r = stage.t = stage.u = False
        stages[k].u = True
        return f"O{k}"
    assert letter == "L" and k < 4
    stages[k].r = False
    for stage in stages:
        stage.t = True
    # ch0uch0の選択先を次段Rに固定できる、という未実装の条件。
    stages[k + 1].r = True
    return f"F{k + 1}"


def test_all_active_blockers_collide() -> None:
    stages = [Stage(r=True) for _ in range(5)]
    assert blockers(stages) == [0, 1, 2, 3, 4]


def test_five_prefixes_with_assumed_transfer() -> None:
    for count in range(5):
        stages = [Stage(r=(i == 0)) for i in range(5)]
        word = "L" * count + "W"
        for k, letter in enumerate(word):
            output = step(stages, k, letter)
        assert output == f"O{count}"
        assert sum(stage.u for stage in stages) == 1
        assert stages[count].u
        assert not blockers(stages)


def test_each_stage_both_letters() -> None:
    for k in range(5):
        stages = [Stage(r=(i == 0)) for i in range(5)]
        for i in range(k):
            assert step(stages, i, "L") == f"F{i + 1}"
        assert blockers(stages) == [k]
        assert step(stages, k, "W") == f"O{k}"
        if k < 4:
            stages = [Stage(r=(i == 0)) for i in range(5)]
            for i in range(k):
                step(stages, i, "L")
            assert step(stages, k, "L") == f"F{k + 1}"
            assert blockers(stages) == [k + 1]


def test_wrong_untap_choice_breaks_transfer() -> None:
    stages = [Stage(r=(i == 0)) for i in range(5)]
    stages[0].r = False
    stages[2].r = True
    assert blockers(stages) == [2]
    assert blockers(stages) != [1]


def test_old_self_untap_breaks_transfer() -> None:
    stages = [Stage(r=(i == 0)) for i in range(5)]
    stages[1].r = True
    assert blockers(stages) == [0, 1]


def test_untap_text_leaves_other_creatures_as_candidates() -> None:
    own = {"ch0uch0", "R1", "R2", "読取守備役", "走査役"}
    assert untap_candidates(own, "ch0uch0") == own - {"ch0uch0"}
    assert len(untap_candidates(own, "ch0uch0")) > 1


def test_untapped_creature_is_not_removed_from_candidates() -> None:
    own = {"ch0uch0", "R1", "起きているR2"}
    assert "起きているR2" in untap_candidates(own, "ch0uch0")


def test_no_other_creature_means_no_transfer() -> None:
    assert untap_candidates({"ch0uch0"}, "ch0uch0") == set()


def test_static_protection_pattern_cannot_select_next_r_each_stage() -> None:
    # 保護が候補を除くと仮定しても、候補を毎段切り替える必要がある。
    required = [{f"R{k + 1}"} for k in range(4)]
    assert len({frozenset(candidates) for candidates in required}) == 4
