"""入口判定二段の局所位相を検算する。カードへの能力付与は扱わない。"""

from dataclasses import dataclass


@dataclass
class Stage:
    r: bool = True
    t: bool = False
    u: bool = False


def judge(stages: list[Stage], index: int, letter: str) -> str:
    if letter == "W":
        # ビヨンセの勝ちでは、Bの全員が伏せてから対象Uだけが勝って起きる。
        for stage in stages:
            stage.r = stage.t = stage.u = False
        stages[index].u = True
        return "U"
    assert letter == "L"
    # タコルの能力は全段のガーディアンTへ及ぶ。
    for stage in stages:
        stage.t = True
    stages[index].r = True
    return "T"


def run(word: str) -> tuple[str, int, list[Stage]]:
    stages = [Stage(), Stage()]
    reads = 0
    for index, letter in enumerate(word[:2]):
        signal = judge(stages, index, letter)
        reads += 1
        if signal == "U":
            return f"O{index}", reads, stages
    return "F2", reads, stages


def test_two_stage_prefixes() -> None:
    for word, exit_name, reads in (
        ("WW", "O0", 1),
        ("WL", "O0", 1),
        ("LW", "O1", 2),
        ("LL", "F2", 2),
    ):
        actual_exit, actual_reads, _ = run(word)
        assert (actual_exit, actual_reads) == (exit_name, reads)


def test_guardian_cross_stage_interference() -> None:
    stages = [Stage(), Stage()]
    judge(stages, 0, "L")
    assert stages[1].t  # 次段のTも予定より早く起きる。
    judge(stages, 1, "W")
    assert not stages[0].t  # 次段のビヨンセは前段も伏せる。
    assert stages[1].u
