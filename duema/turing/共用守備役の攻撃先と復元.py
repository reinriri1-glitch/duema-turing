"""共用R/Uの五段入口について、宣言先とタップ位相を調べる小模型。"""

from itertools import product


def legal_targets(r_up, u_up, other_guards, attacker):
    """闇/火の戦男型から見える、タップ中のブロッカーを列挙する。"""
    targets = set()
    if not r_up and attacker != "闇":
        targets.add("R")
    if not u_up and attacker != "火":
        targets.add("U")
    targets.update(name for name, up, dark_immune, fire_immune in other_guards
                   if not up and not (dark_immune if attacker == "闇" else fire_immune))
    return targets


def judge(letter, b_cost, other_guards):
    assert letter in "WL" and b_cost in (4, 6)
    assert legal_targets(True, False, other_guards, "闇") == {"U"}
    assert (6 if letter == "W" else 3) >= b_cost if letter == "W" else 3 < b_cost
    if letter == "W":
        # ビヨンセで全タップ後、UがJとのバトルに勝って起きる。
        return False, True, [(name, False, dark, fire) for name, _, dark, fire in other_guards]
    # RがブロックしてJに勝ち、R自身だけが起きる。
    return True, False, other_guards.copy()


def relay(letter, r_up, u_up, other_guards):
    expected = "R" if letter == "W" else "U"
    assert legal_targets(r_up, u_up, other_guards, "火") == ({"R"} if letter == "W" else set())
    assert legal_targets(r_up, u_up, other_guards, "闇") == ({"U"} if letter == "L" else set())
    if letter == "W":
        # H_Wのスクザミは、コスト5のUを伏せる。コスト6のRは伏せたまま。
        # バトルではR(10000)がH_W(8500)に勝って起きる。
        u_up = False
        r_up = True
    else:
        # H_L(8500)がU(4000)に勝つ。Uは破壊耐性で伏せたまま。
        assert 8500 > 4000
    assert (r_up, u_up) == (True, False)
    return r_up, u_up, other_guards


def recover_after_w(other_guards):
    """Rのブロックでタコル型を発火する場合のB側だけの復元。"""
    # RがGをブロックし、他のガーディアンを一括で起こす。
    return [(name, True if guardian else up, dark, fire)
            for name, up, dark, fire, guardian in other_guards]


def route(word, costs, guards):
    data = (17, 23, 31)  # D/E/Kの任意の初期値。入口部品では不変。
    deck_reads = 0
    for k, letter in enumerate(word):
        r_up, u_up, after_j = judge(letter, costs[k],
                                   [(n, up, dark, fire) for n, up, dark, fire, _ in guards])
        assert (2500 < 4000 and 2500 < 10000)
        r_up, u_up, after_h = relay(letter, r_up, u_up, after_j)
        deck_reads += 1
        assert data == (17, 23, 31)
        if letter == "W":
            recovered = recover_after_w([(n, up, dark, fire, guardian)
                                         for (n, up, dark, fire), (_, _, _, _, guardian)
                                         in zip(after_h, guards)])
            return k, deck_reads, (r_up, u_up), recovered, data
        assert [(n, up) for n, up, _, _ in after_h] == [(n, up) for n, up, _, _, _ in guards]
    return 5, deck_reads, (r_up, u_up), None, data


def test_five_stages_and_next_entry():
    guards = [("L", True, True, True, True), ("C", True, True, True, True),
              ("T", False, True, True, False)]
    for word in product("WL", repeat=5):
        for costs in product((4, 6), repeat=5):
            exit_index, reads, phase, recovered, data = route(word, costs, guards)
            assert exit_index == next((i for i, x in enumerate(word) if x == "W"), 5)
            assert reads == min(exit_index + 1, 5)
            assert phase == (True, False)
            assert data == (17, 23, 31)
            if recovered is not None:
                assert recovered == [(n, up, dark, fire)
                                     for n, up, dark, fire, _ in guards]


def test_old_untapped_target_plan_has_multiple_targets():
    # 起きた側も攻撃できる能力を足すだけなら、伏せた側も攻撃できる。
    for r_up, u_up in ((False, True), (True, False)):
        ordinary = {name for name, up in (("R", r_up), ("U", u_up)) if not up}
        extra_untapped = {name for name, up in (("R", r_up), ("U", u_up)) if up}
        assert ordinary | extra_untapped == {"R", "U"}


def test_unprotected_other_guard_breaks_unique_target():
    assert legal_targets(False, True, [("余分な守備役", False, False, False)], "火") == {
        "R", "余分な守備役"}


def test_nonguardian_cannot_be_restored_by_takor():
    restored = recover_after_w([("起きるべき非ガーディアン", False, True, True, False)])
    assert restored[0][1] is False
