"""タコル型の復元で生じる位相とパワー加算を検算する。"""

from itertools import product


def recover(guardian, has_babur):
    """ビヨンセの全タップ後、Rが一度ブロックした時の状態。"""
    up = tuple(guardian)
    babur_count = sum(g and b for g, b in zip(guardian, has_babur))
    return up, 5000 * babur_count


def test_exact_species_condition_for_phase():
    for entry in product((False, True), repeat=4):
        matching = [guardian for guardian in product((False, True), repeat=4)
                    if recover(guardian, (False,) * 4)[0] == entry]
        assert matching == [entry]


def test_w_exit_then_next_l_without_power_reset_changes_winner():
    # Lをガーディアンにすると、W出口後の復元でバブール型が発火する。
    entry = (True, True, False)  # 読込役L、走査役C、伏せる役T
    species = (True, True, False)
    up, bonus = recover(species, (True, False, False))
    assert up == entry
    assert bonus == 5000
    assert 8500 > 4000  # 加算のないL枝ではHがUに勝つ。
    assert 8500 < 4000 + bonus  # Wの次のL枝ではUが勝つ。


def test_nonguardian_l_cannot_recover_its_phase():
    up, bonus = recover((False,), (True,))
    assert up == (False,)
    assert bonus == 0


def test_h_l_auto_win_keeps_local_result_after_repeated_bonus():
    # 常勝は呪文解決時にH_Lだけへ与えたという条件で、入口の勝敗だけを確認する。
    j_power = 2400
    h_w_battle = 2400 + 6000
    def attacker_wins(attack_power, defender_power, auto_win=False):
        return auto_win or attack_power > defender_power

    for recoveries in range(41):
        u_power = 4000 + 5000 * recoveries
        r_power = 10000 + 5000 * recoveries
        assert j_power < u_power and j_power < r_power
        assert not attacker_wins(h_w_battle, r_power)
        assert attacker_wins(8500, u_power, auto_win=True)
        if recoveries:
            assert not attacker_wins(8500, u_power)
