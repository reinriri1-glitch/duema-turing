import re
import unittest
from collections import Counter
from itertools import product
from pathlib import Path

from check_row_board import check_local, make_board
from evolve_setup import SOURCES, adjust, assemble
from minsky_machine import EX1_PROG
from row_tape import arithmetic, compile_rows
from setup_zones import Zones, cards, opponent


class EvolutionTest(unittest.TestCase):
    def test_evolved_boundary(self):
        self.assertEqual(check_local(751764, evolved=True), 98)

    def test_tuning(self):
        for p, x, y in product((1, 2, 48, 751764), (0, 1, 120), (0, 3, 52)):
            actors, tune, battles, boost = assemble(p, x, y)
            self.assertEqual(battles, p+19)
            self.assertGreater(4000+3000*boost-4000*battles, 10000)
            raw = dict(R0=42000, R1=31000, Z0=23500, Z1=19000, P=8500+3000*p)
            for name, (a, b) in tune.items():
                self.assertEqual(actors[name].power, raw[name]+3000*a-4000*b)
                self.assertGreaterEqual(min(a, b), 0)
            self.assertEqual(actors["P"].abilities["food"], p)
            self.assertEqual(actors["R0"].power, 9000+8000*(2**x*3**y+1))
        with self.assertRaises(ValueError):
            adjust(1000, 1500)

    def test_opponent(self):
        self.assertEqual(opponent().total(), 40)

    def test_zones(self):
        for program in ([["HALT"]], EX1_PROG):
            net = arithmetic(program)
            t = compile_rows(net)
            pos = t.index(t.waiting[net.start])
            word = t.deck[pos:]+t.deck[:pos]
            for cip in (False, True):
                z = Zones()
                self.assertEqual(z.start.total(), 60)
                z.build(t.p, 0, 1, cip=cip)
                self.assertEqual(z.steps["U"], 1+1+7+4+t.p-1)
                self.assertGreaterEqual(z.exchange(word), 0)
                self.assertEqual(z.total(), z.start+z.packs)
                self.assertEqual(z.mana, cards("I I S N N N N"))
                self.assertEqual(z.deck.total(), len(word))
                self.assertEqual(z.hand.total(), len(word))
                self.assertEqual(z.grave, cards("F"))

    def test_document_catalog_and_counts(self):
        here = Path(__file__).parent
        docs = "\n".join((here / name).read_text(encoding="utf-8") for name in (
            "進化案の準備.md", "山札準備-全交換.md", "盤面用の山札変換.md",
            "公式テキスト-二重ジャッジと山札(煌).md", "証明.md"))
        found_ids = set(re.findall(
            r"https://dm\.takaratomy\.co\.jp/card/detail/\?id=([A-Za-z0-9_-]+)", docs))

        # A の45種60枚と B の14種40枚が、それぞれ異なる公式カードIDに対応し4枚以下であること
        a_ids = dict(
            I="dm23bd6-007", C="dmx12b-005", E="dm11-043", Shark="dmr21-036",
            Noble="dm16-011", V="dm01-083", Mask="dm15-029", A="dm23ex2-009",
            rugi="dmex17-034", S="dm23bd6-004", N="dmex13-083", Ksr="dmx06-005",
            Wap="dmrp13-039", Moon="dm04-046", R="dmrp04m-011", F="dm24ex3-077",
            T="dm21-004", H="dmex02-074", U="dm22bd3-004", pat="dm23rp3-046",
            G="dmex13-039", Angel="dm04-025", Lost="dm02-029", IG="dm19-027",
            B="dmr11-019", BI="dm20-035", Down="dm23rp1-009", Tap="dmd10-007",
            Gift="dm24bd3-013", Sonic="dmex12-053", J="dm19-076", Rin="dm19-061",
            Chiki="dmrp20-041", bear="dmr05-036", food="dmr05-092", aga="dm21-007",
            maria="dmr21-001", ham="dmr20-010", bra="dm26rp1-S005", Ren="dm25rp2-T04",
            Solar="dm08-039", Rev="dm08-047", Lev="dm22rp2-055", Love="dmr13-058",
            Sa="dmex18-009",
        )
        b_ids = dict(
            BI="dm20-035", B="dmr11-019", Assembler="dmr07-041", J="dm19-076",
            tag="dmrp20-067", star="dmrp18-072", giran="dmx20-012",
            W="dmr05-083", L="dmr05-076", a="dm10-076", b="dmr21-066",
            c="dmr13-087", d="dm01-083", e="dm02-041",
        )
        z = Zones()
        b_start = opponent()
        self.assertEqual(set(z.start), set(a_ids))
        self.assertEqual(len(set(a_ids.values())), len(a_ids))
        self.assertTrue(set(a_ids.values()) <= found_ids)
        self.assertEqual(set(b_start), set(b_ids))
        self.assertEqual(len(set(b_ids.values())), len(b_ids))
        self.assertTrue(set(b_ids.values()) <= found_ids)

        a_by_id = Counter({a_ids[k]: n for k, n in z.start.items()})
        b_by_id = Counter({b_ids[k]: n for k, n in b_start.items()})
        self.assertEqual(a_by_id.total(), 60)
        self.assertLessEqual(max(a_by_id.values()), 4)
        self.assertEqual(b_by_id.total(), 40)
        self.assertLessEqual(max(b_by_id.values()), 4)

        # 証明.md §1 の補充前収支 (60 + 11 + 13 - 22 - 2 - 9 = 51) と盤面役の整合
        z.build(5, 0, 0)
        self.assertEqual(z.packs, Counter(W=11 + 13))
        self.assertEqual(z.field.total(), 22)
        self.assertEqual(z.mana.total(), 2)
        keep = cards("C E R S N N N N F")
        self.assertEqual(keep.total(), 9)
        self.assertEqual(z.deck.total() + z.grave.total() + (z.hand - keep).total(), 51)

        board, _ = make_board(5, evolved=True)
        self.assertEqual(len(board.roles), 13)
        self.assertEqual(board.tapped(), 11)
        self.assertEqual(set(SOURCES), {"bear", "ham", "maria", "bra", "aga", "rugi", "food", "pat"})
        prep_doc = (here / "進化案の準備.md").read_text(encoding="utf-8")
        for row in ("|R0|6000+7000+9000+9000+11000|9000+8000(2^x 3^y+1)|",
                    "|R1|6000+7000+9000+9000|17000|",
                    "|Z0|6000+6500+11000|−7500|",
                    "|Z1|6000+13000|−7000|",
                    "|P|6000+2500+3000p|−6500|"):
            self.assertIn(row, prep_doc)
