"""進化でダイナモ種族を外す案の件数・パワー・タップの計算。
B の事前準備と A のゾーン管理は別。数値はゲーム内のパワー。
"""
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class Unit:
    power: int
    race: set = field(default_factory=set)
    abilities: Counter = field(default_factory=Counter)
    tapped: bool = False

    def give(self, dest, copies=1):
        # 独立した効果バトルを copies 回。2回目以降は各回前に
        # ソニックマルでこの提供元だけを起こし、パワーは変えない。
        assert self is not dest and copies > 0 and not self.tapped
        assert self.abilities["dynamo"] and "D" in dest.race
        dest.power += copies*self.power
        for key, n in self.abilities.items():
            dest.abilities[key] += copies*n
        self.tapped = True


def jumbo():
    return Unit(2000, {"D"}, Counter(dynamo=1))


def enemy():
    # B の最初の呪印でジャンボ2体から各1回。2回目で合流。
    tag = Unit(3000, {"D"}, Counter(priority=1))
    star = Unit(1000, {"D"}, Counter(jari=1))
    jumbo().give(tag)
    jumbo().give(star)
    dest = jumbo()
    tag.give(dest)
    star.give(dest)
    assert not dest.tapped and dest.power == 10000
    assert dest.abilities == Counter(jari=1, priority=1, dynamo=3)
    return dest


SOURCES = dict(bear=5000, ham=7000, maria=7000, bra=9000, aga=4500,
               rugi=11000, food=1000, pat=500)
PLAN = dict(R1=("bear", "ham", "maria"), Z1=("rugi",),
            R0=("bear", "ham", "maria", "bra"), Z0=("aga", "bra"),
            P=("pat", "food"))


def adjust(start, goal):
    """タップ→レバレッジで+3000、ジャリとの呪印で−4000。増やす方が先。"""
    diff, rem = divmod(goal-start, 1000)
    if rem:
        raise ValueError("500の端数が一致しない")
    up = max(0, (diff+2)//3)
    up += (-diff-up) % 4
    down = (3*up-diff)//4
    assert down >= 0 and start + 3000*up - 4000*down == goal
    return up, down


def assemble(p, x, y):
    if min(x, y) < 0 or p < 1:
        raise ValueError("件数または入力が不正")
    sender = jumbo()
    donors = {}
    for name, base in SOURCES.items():
        donor = Unit(base, {"D"}, Counter({name: 1}))
        sender.tapped = False
        sender.give(donor)
        donors[name] = donor
    actors = {}
    battles = len(donors)
    for name, sources in PLAN.items():
        # R1 と Z1 の受け手だけを先に出し、両種族を追加。
        unit = jumbo() if name != "P" else Unit(1000, {"D", "mate"})
        added = {"mate", "saint"} if name in ("R1", "Z1") else set()
        unit.race.update(added)
        base = unit.power
        for source in sources:
            d = donors[source]
            d.tapped = False
            count = p if source == "food" else 1
            d.give(unit, count)
            battles += count
        # 進化元の印刷部分のみなくなる。付与した効果は持ち越す。
        unit.power += 6000-base
        unit.race = added | ({"rex"} if name == "P" else {"metallica"})
        unit.abilities["dynamo"] = len(sources) + (p-1 if name == "P" else 0)
        actors[name] = unit
    assert {k for k, u in actors.items() if "mate" in u.race} == {"R1", "Z1"}
    assert {k for k, u in actors.items() if "saint" in u.race} == {"R1", "Z1"}
    assert all("D" not in u.race and "hunter" not in u.race for u in actors.values())
    # 効果バトル担当はカムバック・マイ・パーロック。全戦後も相手より大きくする。
    boost = max(0, (enemy().power+4000*battles-4000)//3000+1)
    assert 4000+3000*boost-4000*battles > enemy().power
    targets = dict(R0=9000+8000*(2**x*3**y+1), R1=17000,
                   Z0=-7500, Z1=-7000, P=-6500)
    tune = {}
    for name, unit in actors.items():
        up, down = adjust(unit.power, targets[name])
        tune[name] = (up, down)
        unit.power += 3000*up
        unit.tapped = True
    # 全10体とギランがタップ。マスク加算後にのみ減算する。
    for name, unit in actors.items():
        unit.power -= 4000*tune[name][1]
        assert unit.power + (11000 if name in ("P", "Z0", "Z1") else 0) > 0
    return actors, tune, battles, boost


if __name__ == "__main__":
    from check_row_board import check_local
    units, tune, battles, boost = assemble(751764, 0, 1)
    print("付与時のバトル", battles, "担当への加算回数", boost)
    for name, unit in units.items():
        print(name, unit.power, tune[name], unit.abilities)
    print("進化案の局所一致", check_local(751764, evolved=True))
