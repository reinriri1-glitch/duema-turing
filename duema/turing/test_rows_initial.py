"""準備が終わった直後の一か所だけを変え、公開の判定経路に渡す。"""
from collections import Counter
from unittest import TestCase
from unittest.mock import patch

import verify_rows as v
import setup_zones
from pathlib import Path
from verify_design import load_design, verify


def mutations():
    for zone, names in dict(field="J giran", deck="Assembler",
                            grave="BI B J tag star W L a b c d e",
                            hand="W", mana="W", shields="W").items():
        for name in names.split():
            yield "B", zone, name
    for zone, names in dict(field="A Noble Shark J Ren Rin Chiki Mask Sa Moon Wap Ksr bear",
                            mana="I S N", grave="F", deck="C E R W L",
                            hand="W V H food aga maria ham bra Solar Rev Lev Love T U G Angel Lost IG pat BI Tap B Gift rugi Down Sonic",
                            packs="W L").items():
        for name in names.split():
            for delta in (-1, 1):
                yield zone, name, delta
    yield "shields", "V", 1
    yield "grave", "bear", 1
    yield "swap", "mana/hand", None
    yield "swap", "field/grave", None
    for role in "K_halt R0 R1 Z0 Z1 P Moon0 Moon1 A_sa A_wappam A_kaiser B_test B_jari".split():
        for key in "alive tapped protected light side base mods races attached".split():
            yield "role", role, key
    for name in "R0 R1 Z0 Z1 P".split():
        for key in "race abilities power tapped missing".split():
            yield "unit", name, key
    for key in "shields repeat reads halted must_attack_creature".split():
        yield "board", key, None
    for key in "rotate reverse short cost".split():
        yield "physical", key, None
    for key in "field deck grave mana hand shields".split():
        yield "input", key, None


def damage(case):
    kind, name, key = case
    build, exchange, make, physical = v.Zones.build, v.Zones.exchange, v.make_board, v.physical
    opponent = setup_zones.opponent_zones

    def changed_opponent():
        zones = opponent()
        zones[name][key] += 1
        return zones

    def changed_build(z, *args):
        units = build(z, *args)
        if key == "missing":
            del units[name]
        elif key == "race":
            units[name].race.add("hunter")
        elif key == "abilities":
            units[name].abilities["bear"] += 1
        elif key == "power":
            units[name].power += 4000
        else:
            units[name].tapped = False
        return units

    def changed_exchange(z, word):
        extra = exchange(z, word)
        if kind == "swap":
            a, b, x, y = ((z.mana, z.hand, "N", "V") if name == "mana/hand"
                          else (z.field, z.grave, "bear", "F"))
            a[x] -= 1
            b[y] -= 1
            a[y] += 1
            b[x] += 1
        else:
            getattr(z, kind)[name] += key
        return extra

    def changed_board(*args, **kwargs):
        board, spec = make(*args, **kwargs)
        if kind == "board":
            old = getattr(board, name)
            setattr(board, name, not old if isinstance(old, bool) else old+1)
        else:
            r = board.roles[name]
            if key in ("base", "mods"):
                r[key] += 1
            elif key == "side":
                r[key] = "A" if r[key] == "B" else "B"
            elif key in ("races", "attached"):
                r[key].append("余分")
            else:
                r[key] = not r.get(key, False)
        return board, spec

    def changed_deck(*args):
        d = physical(*args)
        return dict(rotate=d[1:]+d[:1], reverse=d[::-1], short=d[:-1],
                    cost=d[:-1]+bytes([9 if d[-1] != 9 else 4]))[name]

    if kind == "B":
        return patch.object(setup_zones, "opponent_zones", changed_opponent)
    if kind == "unit":
        return patch.object(v.Zones, "build", changed_build)
    if kind in ("role", "board"):
        return patch.object(v, "make_board", changed_board)
    if kind == "physical":
        return patch.object(v, "physical", changed_deck)
    return patch.object(v.Zones, "exchange", changed_exchange)


def survey(spec=None):
    # 変異はコンパイル後。局所検査も別の盤面を作るため共通の正常結果を再利用する。
    if spec is None:
        spec = dict(model="evolved_rows", program=[["HALT"]],
                    runs=[dict(input=[0, 0], output=[0, 0], limit=100)])
    original = verify(spec)
    assert original["ok"]
    tape = v.compile_rows(v.arithmetic(spec["program"]))
    with patch.object(v, "compile_rows", return_value=tape), \
            patch.object(v, "check_local", return_value=original["checks"][0]["cases"]):
        for case in mutations():
            if case[0] == "input":
                with patch.dict(spec, {case[1]: ["bear"]}):
                    yield case, verify(spec)
            else:
                with damage(case):
                    yield case, verify(spec)


class InitialTest(TestCase):
    def test_mutations(self):
        for case, report in survey():
            with self.subTest(case=case):
                self.assertFalse(report["ok"])
                self.assertIn("理由", report["checks"][-1]["counterexample"])


if __name__ == "__main__":
    spec = load_design(Path(__file__).parent / "designs/evolved_rows.json")
    total, passed = Counter(), Counter()
    for case, report in survey(spec):
        group = case[2] if case[0] in ("role", "unit") else case[0]
        total[group] += 1
        if report["ok"]:
            passed[group] += 1
            print("通過", *case)
    for group, n in total.items():
        print(group, passed[group], "/", n)
    print("通過合計", passed.total(), "/", total.total())
    raise SystemExit(int(bool(passed)))
