"""Gemini 案2（パワード・マスク＋ノーブル＋マリエルの相送り）の模型検算。

効果はメモの書き方と、穂の公式確認（公式テキスト-マスクとデスマーチ(穂).md）に合わせる。
- マスク: バトルゾーンのタップ中クリーチャー1体につき +1000。両軍・クロス先自身も数える。
  攻撃でタップした自身の分が比較に入るかは推論なので、入る／入らない両方で回す。
- ノーブル（クロス済み）とマリエル: 専用守備役へ宣言できるのは 2000 < パワー < 3000 だけ。
  負のパワーは参照時 0（108.1b）。
- ベアっち: W のとき、そのターン +4000。ジャリ: バトルする時、そのターン −4000。
  デスマーチ: そのバトルの終わりまで −4000。
- パワー0以下は状況起因処理で破壊（703.4c）。保護（ダウンフォース・サーキュラー）があれば残る。
  比較前に片方が破壊されたらバトルの結果はない（115.3a）。両方残れば負は0として比べ、同値は両者負け。
- エヴォル: 勝ったら自身をアンタップ。ハチ公／アガジム: 攻撃する時に自軍の他（セイント・ヘッド）をアンタップ。
- 各 K は自分の専用守備役しか攻撃しない（メモの前提。実カードは未特定）。
"""
import itertools
import unittest


class Cr:
    def __init__(self, name, side, base=0, mask=0, tapped=False, protected=True,
                 fixed0=False, evol=False, bear=False, defender=None, jari=False,
                 deathmarch=False, saint=False):
        self.name, self.side, self.base, self.mask = name, side, base, mask
        self.tapped, self.protected, self.fixed0 = tapped, protected, fixed0
        self.evol, self.bear, self.defender = evol, bear, defender
        self.jari, self.deathmarch, self.saint = jari, deathmarch, saint
        self.mods = 0  # このターンの修整
        self.alive = True


class Board:
    def __init__(self, cs, self_counts=True):
        self.cs = {c.name: c for c in cs}
        self.self_counts = self_counts

    def t(self):
        return sum(1 for c in self.cs.values() if c.alive and c.tapped)

    def power(self, c):
        if c.fixed0:
            return 0
        return c.base + c.mods + 1000 * c.mask * self.t()

    def sba(self):
        changed = True
        while changed:
            changed = False
            for c in self.cs.values():
                if c.alive and not c.protected and self.power(c) <= 0:
                    c.alive = False
                    changed = True

    def can_attack(self, c):
        if c.side != 'A' or not c.alive or c.tapped or c.defender is None:
            return False
        d = self.cs[c.defender]
        if not (d.alive and d.tapped):
            return False
        p = max(self.power(c), 0)
        return 2000 < p < 3000

    def openers(self):
        return sorted(c.name for c in self.cs.values() if self.can_attack(c))

    def battle(self, c, d, extra=0):
        """比較まで。勝ったら True。extra はバトル中だけの修整。"""
        pa = self.power(c) + extra
        if not self.self_counts and c.mask and c.tapped:
            pa -= 1000 * c.mask
        pd = self.power(d)
        if pa <= 0 and not c.protected:
            c.alive = False
        if pd <= 0 and not d.protected:
            d.alive = False
        if not (c.alive and d.alive):
            return False  # 115.3a: バトルの結果なし
        return max(pa, 0) > max(pd, 0)

    def attack(self, c, card):
        d = self.cs[c.defender]
        c.tapped = True
        if c.bear and card == 'W':
            c.mods += 4000
        if d.jari:
            c.mods -= 4000
        win = self.battle(c, d, -4000 if d.deathmarch else 0)
        if win and c.evol:
            c.tapped = False
        self.sba()
        return win


def make_board(m, extra_b=0, x_evol=True, untap='hachiko', restore=True,
               protected=True, self_counts=True, extra_a=0):
    """K_halt と、ループ相の K_2..K_(m+1)、周期末の X。
    extra_b: いつもタップしている B 側の役の数。extra_a: 周期の途中でタップし X の時点でタップ中の A 側の役の数
    （G のように開始時はアンタップ、ハチ公なら起こされ、アガジムなら起こされない）。"""
    cs = [Cr('B_halt', 'B', tapped=True, fixed0=True, deathmarch=True)]
    for j in range(2, m + 2):
        cs.append(Cr(f'B_{j}', 'B', tapped=True, fixed0=True, jari=True))
    cs.append(Cr('B_x', 'B', tapped=True, fixed0=True))
    cs += [Cr(f'B_e{i}', 'B', tapped=True, fixed0=True) for i in range(extra_b)]
    t0 = len(cs)
    cs.append(Cr('K_halt', 'A', base=2500, bear=True, defender='B_halt', protected=protected, saint=True))
    for j in range(2, m + 2):
        cs.append(Cr(f'K_{j}', 'A', base=2500 - 1000 * (t0 + j - 1), mask=1, bear=True, evol=True,
                     defender=f'B_{j}', protected=protected, saint=True))
    x = Cr('X', 'A', base=2500 - 1000 * (t0 + m + 1 + extra_a), mask=1, evol=x_evol,
           defender='B_x', protected=True)
    cs.append(x)
    cs += [Cr(f'A_e{i}', 'A', base=0, protected=True) for i in range(extra_a)]
    b = Board(cs, self_counts)
    b.t0, b.m, b.untap, b.restore, b.extra_a = t0, m, untap, restore, extra_a
    b.sba()
    return b


def x_attack(b):
    x = b.cs['X']
    x.tapped = True
    if b.restore:
        for c in b.cs.values():
            if c.name.startswith('K_') and c.mods < 0:
                c.mods += 4000
    for c in b.cs.values():
        if c.side == 'A' and c is not x and c.alive:
            if b.untap == 'hachiko' or (b.untap == 'agajimu' and c.saint):
                c.tapped = False
    win = b.battle(x, b.cs['B_x'])
    if win and x.evol:
        x.tapped = False
    b.sba()


def run_cycle(b, reads, halt_card='L'):
    """reads[j] はループ相 K_(j+2) が L の前に読む W の数。
    返り値: ('ok' / 'HALT' / ('bad', 開いた役の一覧)), 境界ごとの開いた役の記録。"""
    deck = [halt_card] + [c for n in reads for c in ['W'] * n + ['L']]
    log = []
    pos = 0
    a_done = False
    while True:
        ops = b.openers()
        log.append(ops)
        if len(ops) != 1:
            return ('bad', ops), log
        name = ops[0]
        if name == 'X':
            x_attack(b)
            return 'ok', log
        win = b.attack(b.cs[name], deck[pos])
        pos += 1
        if name == 'K_halt' and win:
            return 'HALT', log
        if pos == len(deck) and not a_done:
            a_done = True
            for i in range(b.extra_a):  # P/M/G の途中でタップしたまま残る A 側の役
                b.cs[f'A_e{i}'].tapped = True


def expected_log(m, reads):
    exp = [['K_halt']]
    for j, n in enumerate(reads):
        exp += [[f'K_{j + 2}']] * (n + 1)
    return exp + [['X']]


class TestPhaseWindows(unittest.TestCase):
    def test_one_opener_per_boundary_with_ideal_X(self):
        """X が周期の最後に起き直れる場合だけ（m=1、または自身分が比較に入る読みで m=2）。
        K の窓は各境界で一体だけ開き、3周しても同じ。"""
        n = 0
        for m, sc in ((1, True), (1, False), (2, True)):
            for extra_b in range(3):
                for reads in itertools.product(range(3), repeat=m):
                    b = make_board(m, extra_b=extra_b, self_counts=sc)
                    for _ in range(3):
                        res, log = run_cycle(b, reads)
                        self.assertEqual(res, 'ok')
                        self.assertEqual(log, expected_log(m, reads))
                        self.assertEqual(b.t(), b.t0)
                        self.assertEqual(b.openers(), ['K_halt'])
                    res, _ = run_cycle(b, reads, halt_card='W')
                    self.assertEqual(res, 'HALT')
                    n += 1
        self.assertEqual(n, 3 * 3 + 3 * 3 + 3 * 9)

    def test_K_halt_and_K_j_after_L(self):
        b = make_board(2)
        self.assertFalse(b.attack(b.cs['K_halt'], 'L'))
        self.assertTrue(b.cs['K_halt'].tapped)
        self.assertEqual(b.power(b.cs['K_halt']), 2500)  # デスマーチはバトルの終わりまで
        self.assertEqual(b.openers(), ['K_2'])
        self.assertTrue(b.attack(b.cs['K_2'], 'W'))      # W は勝って起き直る
        self.assertEqual(b.openers(), ['K_2'])
        self.assertFalse(b.attack(b.cs['K_2'], 'L'))
        self.assertEqual(b.cs['K_2'].mods, -4000)        # ジャリはこのターン残る
        self.assertEqual(b.openers(), ['K_3'])


class TestMemoCounterexamples(unittest.TestCase):
    def test_X_battle_power(self):
        """X の比較時パワーは 2500-1000m（自身分なしの読みでは 1500-1000m）。"""
        for m, sc in itertools.product(range(1, 5), (True, False)):
            b = make_board(m, self_counts=sc)
            run_cycle(b, [0] * m)
            wins = (2500 if sc else 1500) - 1000 * m > 0
            self.assertEqual(b.cs['X'].tapped, not wins)
            self.assertEqual(b.openers(), ['K_halt'] if wins else ['K_2', 'K_halt'])

    def test_X_cannot_untap_itself_when_m_ge_3(self):
        """メモの並び（INC・DEC・S の3相にマスク）では、ハチ公の起こしで X 自身のマスク分が減り、
        X は B_x(0) に勝てない。X が伏せたまま残り t=t0+1 になって、K_halt と K_2 が同時に開く。"""
        for m in (3, 4):
            for sc in (True, False):
                b = make_board(m, self_counts=sc)
                res, log = run_cycle(b, [1] * m)
                self.assertEqual(res, 'ok')
                self.assertTrue(b.cs['X'].tapped)
                self.assertEqual(b.t(), b.t0 + 1)
                self.assertEqual(b.openers(), ['K_2', 'K_halt'])

    def test_X_stays_tapped(self):
        """X が自己アンタップしなければ m に依らず二体が開く（旧反例Bと同じ形）。"""
        for m in (1, 2, 3):
            b = make_board(m, x_evol=False)
            run_cycle(b, [0] * m)
            self.assertEqual(b.openers(), ['K_2', 'K_halt'])

    def test_no_restore_stalls_next_cycle(self):
        b = make_board(2, restore=False)
        self.assertEqual(run_cycle(b, [1, 1])[0], 'ok')
        self.assertEqual(b.openers(), ['K_halt'])
        res, log = run_cycle(b, [1, 1])
        self.assertEqual(res, ('bad', []))  # K_halt の後、誰も開かない

    def test_agajimu_leaves_other_A_tapped(self):
        """周期の途中でタップしたまま残る A 側の役（G など）を、アガジムは起こさない。"""
        b = make_board(1, untap='agajimu', extra_a=1)
        self.assertEqual(run_cycle(b, [0])[0], 'ok')
        self.assertEqual(b.openers(), ['K_2', 'K_halt'])
        b = make_board(1, untap='hachiko', extra_a=1)
        self.assertEqual(run_cycle(b, [0])[0], 'ok')
        self.assertEqual(b.openers(), ['K_halt'])

    def test_unprotected_dies(self):
        """保護がなければ、待機中の K_4 以降は t0 で 0 以下になり破壊される。
        K_halt も L で −1500 になり比較前に破壊されて t が増えない。"""
        b = make_board(3, protected=False)
        self.assertFalse(b.cs['K_4'].alive)
        b = make_board(1, protected=False)
        b.attack(b.cs['K_halt'], 'L')
        self.assertFalse(b.cs['K_halt'].alive)
        self.assertEqual(b.t(), b.t0)
        self.assertEqual(b.openers(), [])

    def test_any_tap_change_shifts_windows(self):
        """マスクは両軍を数えるので、相の途中で無関係な役が1体伏せる／起きるだけで窓がずれる。"""
        b = make_board(2, extra_b=1)
        b.attack(b.cs['K_halt'], 'L')
        self.assertEqual(b.openers(), ['K_2'])
        b.cs['B_e0'].tapped = False   # B 側の役が1体起きる → 誰も開かない
        self.assertEqual(b.openers(), [])
        b.cs['B_e0'].tapped = True
        b.cs['B_y'] = Cr('B_y', 'B', tapped=True, fixed0=True)  # 1体多く伏せる
        self.assertEqual(b.openers(), ['K_3'])  # K_2 を飛ばして K_3 が開く

    def test_wrong_target_stalls(self):
        """K_j が B_halt（デスマーチ）を攻撃できると、W で +4000 が残り 6500 でマリエルに止まる。"""
        b = make_board(2)
        b.attack(b.cs['K_halt'], 'L')
        k = b.cs['K_2']
        k.defender = 'B_halt'
        self.assertTrue(b.attack(k, 'W'))
        self.assertFalse(k.tapped)
        self.assertEqual(b.power(k), 6500)
        self.assertEqual(b.openers(), [])


class TestMaskCount(unittest.TestCase):
    """周期の開始（一括アンタップ）で、マスクのない役は窓に入っていれば全員同時に開く。
    マスク付きの役は一つの t でしか開かず、使うと次の一括アンタップまで伏せたまま。"""

    def board_from(self, spec):
        """spec: [(名前, マスク有無, 開く t の相対値)]。全員アンタップ、t=t0 の盤面で開く役を返す。"""
        t0 = len(spec)
        cs = [Cr(f'B_{n}', 'B', tapped=True, fixed0=True) for n, _, _ in spec]
        for n, mask, k in spec:
            base = 2500 - 1000 * (t0 + k) if mask else 2500
            cs.append(Cr(n, 'A', base=base, mask=int(mask), defender=f'B_{n}'))
        return Board(cs).openers()

    def test_option_B_as_written(self):
        """選択肢B: K_halt と INC0 がマスクなし → 周期の頭で二体が開く。"""
        spec = [('K_halt', False, 0), ('INC0', False, 1), ('INC1', True, 2),
                ('DEC0', True, 3), ('DEC1', True, 4), ('X', True, 5)]
        self.assertEqual(self.board_from(spec), ['INC0', 'K_halt'])

    def test_option_A_shared_reset(self):
        """選択肢A（半周期ごとに一括アンタップ、R0/R1 の役は別個体）: INC0 と INC1 が同じ窓。"""
        spec = [('K_halt', False, 0), ('INC0', True, 1), ('DEC0', True, 2), ('S', True, 3),
                ('INC1', True, 1), ('DEC1', True, 2), ('X', True, 4)]
        b_open = self.board_from(spec)
        self.assertEqual(b_open, ['K_halt'])
        # K_halt が L で伏せて t0+1 になると、INC0 と INC1 が同時に開く
        t0 = len(spec)
        cs = [Cr(f'B_{n}', 'B', tapped=True, fixed0=True) for n, _, _ in spec]
        for n, mask, k in spec:
            cs.append(Cr(n, 'A', base=(2500 - 1000 * (t0 + k)) if mask else 2500, mask=int(mask),
                         defender=f'B_{n}', tapped=(n == 'K_halt')))
        self.assertEqual(Board(cs).openers(), ['INC0', 'INC1'])

    def test_masks_needed(self):
        """一括アンタップ1回の間に t で開く相が n 個なら、マスクは n-1 枚要る（先頭だけマスクなし）。"""
        def needed(gated):
            return len(gated) - 1
        self.assertEqual(needed(['HALT', 'INC', 'DEC', 'S', 'X']), 4)               # メモの半周期1つ
        self.assertEqual(needed(['HALT', 'INC0', 'INC1', 'DEC0', 'DEC1', 'X']), 5)  # 選択肢B（S/P は既存中継）
        self.assertEqual(needed(['HALT0', 'INC0', 'DEC0', 'S0', 'X0',
                                 'HALT1', 'INC1', 'DEC1', 'S1', 'X']), 9)          # 選択肢A を1周期1回の起こしで


if __name__ == '__main__':
    unittest.main()
