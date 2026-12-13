"""既存の三つの検算から移した盤面と、入力検証の回帰。"""

import copy
import itertools
import unittest
from pathlib import Path

from verify_design import Board, Deck, scan, until_l, check_deck, check_phase, load_design, phase_cycle, verify


DESIGNS = Path(__file__).parent / "designs"


class TestAttackPairs(unittest.TestCase):
    def setUp(self):
        self.a = {"name": "A1", "side": "A", "base": 2500, "target": "B1", "can_attack_player": False}
        self.b = {"name": "B1", "side": "B", "base": 1000, "tapped": True}
        self.case = {"expected": "HALT"}
        self.spec = {"checks": ["attack_pairs"], "roles": [self.a, self.b], "effects": [], "deck": ["W"],
                     "program": {"cases": [self.case], "halt_role": "A1", "reset_role": "X"}}

    def check_pairs(self):
        return verify(self.spec)["checks"][0]

    def test_two_tapped_defenders(self):
        self.spec["roles"].append(dict(self.b, name="B2"))
        self.assertTrue(check_phase(self.spec, "openers")["ok"])
        ex = self.check_pairs()["counterexample"]
        self.assertEqual(ex["board"]["attack_pairs"], [["A1", "B1"], ["A1", "B2"]])

    def test_player_default_and_prohibition(self):
        del self.a["can_attack_player"]
        ex = self.check_pairs()["counterexample"]
        self.assertEqual(ex["board"]["attack_pairs"], [["A1", "B1"], ["A1", None]])
        self.a["can_attack_player"] = False
        del self.a["target"]
        self.assertTrue(self.check_pairs()["ok"])

    def test_must_attack_creature_excludes_player(self):
        self.spec["must_attack_creature"] = True
        self.a["can_attack_player"] = True
        self.assertTrue(self.check_pairs()["ok"])

    def test_must_attack_creature_without_tapped_defenders(self):
        self.spec["must_attack_creature"] = True
        self.b["tapped"] = False
        del self.a["can_attack_player"]
        board = Board(self.spec["roles"], [], must_attack_creature=True)
        self.assertEqual(board.attack_pairs(), [["A1", None]])
        board.roles["A1"]["can_attack_player"] = False
        self.assertEqual(board.attack_pairs(), [])

    def test_must_attack_creature_requires_boolean(self):
        self.spec["must_attack_creature"] = "false"
        with self.assertRaisesRegex(ValueError, "must_attack_creature"):
            self.check_pairs()

    def test_zero_requires_halt(self):
        self.b["tapped"] = False
        self.case["expected"] = "ok"
        self.assertFalse(self.check_pairs()["ok"])
        self.case["expected"] = "HALT"
        self.assertTrue(self.check_pairs()["ok"])

    def test_player_only_has_no_battle(self):
        self.b["tapped"] = False
        self.a.update(can_attack_player=True, target="存在しない役")
        self.spec["effects"] = [{"name": "勝利時起床", "trigger": "battle_win", "type": "untap",
                                 "targets": "self", "source": "未確認"}]
        self.assertTrue(self.check_pairs()["ok"])

    def test_reset_rechecks_pairs(self):
        self.case["expected"] = "ok"
        self.a.update(name="X", target="存在しない役")
        self.spec["roles"].append(dict(self.a, name="A2", tapped=True))
        self.assertTrue(self.check_pairs()["ok"])
        self.spec["roles"][2]["can_attack_player"] = True
        ex = self.check_pairs()["counterexample"]
        self.assertEqual(ex["board"]["attack_pairs"], [["A2", "B1"], ["A2", None]])

    def test_after_halt_still_open(self):
        self.spec["roles"].append(dict(self.a, name="A2", tapped=True, can_attack_player=True))
        self.spec["effects"] = [{"name": "起床", "trigger": "battle_win", "type": "untap",
                                 "targets": ["A2"], "source": "未確認"}]
        ex = self.check_pairs()["counterexample"]
        self.assertEqual(ex["board"]["attack_pairs"], [["A2", None]])

    def test_second_step_and_window(self):
        self.spec["roles"].extend([dict(self.a, name="A2", base=2000), dict(self.a, name="A3", base=3000)])
        self.spec["effects"] = [{"name": "窓を開く", "trigger": "attack", "type": "power",
                                 "targets": ["A2"], "value": 500, "source": "未確認"}]
        self.b["base"] = 4000
        self.spec["roles"][2]["can_attack_player"] = True
        ex = self.check_pairs()["counterexample"]
        self.assertEqual(len(ex["trace"]), 2)
        self.assertEqual(ex["board"]["attack_pairs"], [["A2", "B1"], ["A2", None]])


class TestDesignVerifier(unittest.TestCase):
    def test_single_exit_encoding(self):
        report = verify(load_design(DESIGNS / "single_exit_encoding.json"))
        self.assertTrue(report["ok"])
        self.assertEqual(report["checks"][0]["cases"], 6400)
        self.assertIn("4相のカード実装", report["unconfirmed"])

    def test_two_phase_transfer(self):
        report = verify(load_design(DESIGNS / "gemini_two_phase.json"))
        self.assertTrue(report["ok"])
        self.assertEqual(report["checks"][1]["cases"], 78)

    def test_fixed2_transfer(self):
        spec = load_design(DESIGNS / "gemini_bearcchi_regs.json")
        report = check_deck(spec)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["cases"], 78)

    def test_fixed_defender(self):
        spec = load_design(DESIGNS / "kirame_fixed.json")
        original = load_design(DESIGNS / "kirame_doubled.json")
        self.assertEqual(spec["deck"], original["deck"])
        self.assertEqual(spec["program"], dict(original["program"], fixed_defender=True))
        self.assertEqual(spec["checks"], original["checks"])
        report = verify(spec)
        self.assertTrue(report["ok"], report)
        self.assertEqual(len(report["unconfirmed"]), 3)
        self.assertEqual([c["cases"] for c in report["checks"][1:4]], [6400, 78, 78])

    def test_fixed_defender_needs_both_actions(self):
        for index in (0, 1):
            spec = load_design(DESIGNS / "kirame_fixed.json")
            effect = next(e for e in spec["effects"] if e.get("trigger") == "battle_win")
            effect["actions"].pop(index)
            spec["checks"] = ["multi_cycle"]
            self.assertFalse(verify(spec)["ok"])

    def test_fixed_defender_halt_must_not_wake_reader(self):
        spec = load_design(DESIGNS / "kirame_fixed.json")
        effect = next(e for e in spec["effects"] if e.get("trigger") == "battle_win")
        del effect["except_actor"]
        check = check_phase(spec, "attack_pairs")
        self.assertFalse(check["ok"])
        self.assertEqual(check["counterexample"]["board"]["attack_pairs"], [["P", "B_test"]])

    def test_doubled_transfer(self):
        spec = load_design(DESIGNS / "kirame_doubled.json")
        report = verify(spec)
        self.assertTrue(report["ok"], report)
        self.assertEqual(len(report["checks"]), 9)
        self.assertEqual(len(report["unconfirmed"]), 4)
        self.assertEqual([c["cases"] for c in report["checks"][1:4]], [6400, 78, 78])

    def test_doubled_deck_branch(self):
        spec = load_design(DESIGNS / "kirame_doubled.json")
        spec["deck"][2] = "W"
        self.assertFalse(check_deck(spec)["ok"])

    def test_doubled_intermediate_power(self):
        # Z0 は起床後1500。直後に戻しても途中で0以下なら失敗。
        spec = load_design(DESIGNS / "kirame_doubled.json")
        spec["checks"] = ["multi_cycle"]
        for delta in (-2000, 2000):
            spec["effects"].append(dict(name="途中の変動", type="power", actor="Z0",
                                        trigger="attack", targets=["Z0"], value=delta, source="未確認"))
        check = verify(spec)["checks"][0]
        self.assertFalse(check["ok"])
        self.assertIn("Z0 がパワー0以下（-500）", check["counterexample"]["reason"])

    def test_doubled_mate_count(self):
        spec = load_design(DESIGNS / "kirame_doubled.json")
        spec["checks"] = ["multi_cycle"]
        next(r for r in spec["roles"] if r["name"] == "R0")["races"] = []
        self.assertFalse(verify(spec)["ok"])

    def test_doubled_extra_saint(self):
        spec = load_design(DESIGNS / "kirame_doubled.json")
        spec["checks"] = ["multi_cycle"]
        next(r for r in spec["roles"] if r["name"] == "R0")["races"].append("セイント・ヘッド")
        self.assertFalse(verify(spec)["ok"])

    def test_merged_transfer(self):
        spec = load_design(DESIGNS / "kirame_merged.json")
        report = verify(spec)
        self.assertTrue(report["ok"], report)
        self.assertEqual(len(report["checks"]), 9)
        self.assertEqual(check_deck(spec)["cases"], 78)
        spec["program"]["deck_model"] = "pipeline_fixed2"
        self.assertFalse(check_deck(spec)["ok"])

    def test_merged_deck_attacks(self):
        # ケースの札列を使わず、読み飛ばしと走査だけを抽象処理して同じ山札を回す。
        spec = load_design(DESIGNS / "kirame_merged.json")
        cfg = spec["program"]
        for a, b in itertools.product(range(13), range(6)):
            deck = Deck(spec["deck"])
            deck.after_marker(0)
            board = Board(spec["roles"], spec["effects"], shields=spec["shields"],
                          must_attack_creature=spec["must_attack_creature"])
            for role, value in zip(("R0", "R1"), (a, b)):
                board.roles[role]["base"] += 4000 * value

            def hit(actor, target, judge):
                self.assertEqual(board.attack_pairs(), [[actor, target]])
                return board.attack(actor, deck.judge() if judge else None)

            for k in range(a + 1):
                self.assertFalse(hit("K_halt", "B_test", True))
                for j in ("0", "1"):
                    role = "R" + j
                    self.assertFalse(hit(role, "B_wall", True))
                    self.assertTrue(hit("U" + j, "B_test", False))
                    positive = hit(role, "B_test", True)
                    self.assertEqual(positive, j == "1" or k < a)
                    if positive:
                        self.assertEqual(deck.cards[0], "L")
                        self.assertFalse(hit(role, "B_sub", True))
                    until_l(deck)
                    self.assertEqual(scan(deck), (6500, 1))
                    if j == "0":
                        self.assertFalse(hit("Z0", "B_test", False))
                    else:
                        self.assertEqual(board.attack_pairs(), [["Z1", "B_test"]])
                        board.reset(cfg)
                self.assertEqual(board.power(board.roles["R0"]), 5000 + 4000 * max(0, a - k - 1))
                self.assertEqual(board.power(board.roles["R1"]), 5000 + 4000 * (b + min(a, k + 1)))
            self.assertTrue(hit("K_halt", "B_test", True))
            self.assertEqual(board.attack_pairs(), [])

    def test_merged_draw_required(self):
        spec = load_design(DESIGNS / "kirame_merged.json")
        # ゼロで守備役が勝つと起きてしまい、次の攻撃先が消える。
        next(r for r in spec["roles"] if r["name"] == "B_test")["base"] += 500
        self.assertFalse(check_phase(spec, "attack_pairs")["ok"])

    def test_merged_u_must_win(self):
        spec = load_design(DESIGNS / "kirame_merged.json")
        effect = next(e for e in spec["effects"] if e.get("field") == "always_win" and "U0" in e["targets"])
        effect["value"] = False
        self.assertFalse(check_phase(spec, "openers")["ok"])

    def test_fixed2_bad_card(self):
        spec = load_design(DESIGNS / "gemini_bearcchi_regs.json")
        # R0 の DEC 判定札だけを W にする。回転の点検だけでは通ってしまう。
        spec["deck"][4] = "W"
        report = check_deck(spec)
        self.assertFalse(report["ok"])
        self.assertIn("DEC 判定", report["counterexample"]["reason"])

    def test_fixed2_wrong_arrival(self):
        spec = load_design(DESIGNS / "gemini_bearcchi_regs.json")
        # W と L の総数を保ち、R0 正枝の b を 1 から 0 にする。
        cards = spec["deck"]
        cards[7], cards[8] = cards[8], cards[7]
        report = check_deck(spec)
        self.assertFalse(report["ok"])
        example = report["counterexample"]
        self.assertEqual(example["input"], [1, 0])
        self.assertEqual((example["marker"], example["expected_marker"]), (7, 13))

    def test_mask_counterexample_and_repair(self):
        spec = load_design(DESIGNS / "gemini_mask_phase.json")
        report = verify(spec)
        self.assertFalse(report["ok"])
        by_name = {r["check"]: r for r in report["checks"]}
        self.assertFalse(by_name["openers"]["ok"])
        self.assertFalse(by_name["cycle"]["ok"])
        self.assertEqual(by_name["cycle"]["counterexample"]["board"]["t"], 6)
        self.assertEqual(by_name["cycle"]["counterexample"]["board"]["openers"], ["K_2", "K_halt"])
        repaired = copy.deepcopy(spec)
        repaired["effects"].append({"name": "X の常勝を仮置き", "type": "battle", "targets": ["X"],
                                    "field": "always_win", "value": True, "source": "未確認"})
        repaired["program"]["cases"][0]["cycles"] = 3
        for check in ("openers", "cycle", "halt"):
            self.assertTrue(check_phase(repaired, check)["ok"])
        repaired["program"]["cases"] = [{"deck": ["W"], "expected": "HALT"}]
        self.assertTrue(check_phase(repaired, "halt")["ok"])

    def test_mask_one_phase_repeats(self):
        report = verify(load_design(DESIGNS / "gemini_mask_phase_m1.json"))
        self.assertTrue(report["ok"])
        self.assertEqual(report["checks"][1]["cases"], 3)

    def test_source_is_required(self):
        spec = load_design(DESIGNS / "single_exit_encoding.json")
        spec["effects"][0].pop("source")
        # ファイルから読むときに拒否されることを確認する。
        from tempfile import TemporaryDirectory
        import json
        with TemporaryDirectory() as temp:
            path = Path(temp) / "bad.json"
            path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "source"):
                load_design(path)

    def test_shield_tap_all_live_opponents_at_or_below_limit(self):
        roles = [
            {"name": "R", "side": "A", "base": 2500},
            {"name": "味方", "side": "A", "base": 1000, "cost": 1},
            {"name": "低", "side": "B", "base": 1000, "cost": 1},
            {"name": "境界", "side": "B", "base": 1000, "cost": 3},
            {"name": "高", "side": "B", "base": 1000, "cost": 4},
            {"name": "伏", "side": "B", "base": 1000, "cost": 2, "tapped": True},
            {"name": "離脱", "side": "B", "base": 0, "cost": 2},
        ]
        effect = {"name": "スクザミ", "type": "tap", "trigger": "attack", "actor": "R",
                  "actions": [{"type": "tap_by_shields"}], "source": "未確認"}
        board = Board(roles, [effect], shields=3)
        board.fire("attack", "R")
        self.assertEqual({n for n, r in board.roles.items() if r["tapped"]}, {"低", "境界", "伏"})

    def test_shield_tap_cost_separation(self):
        import json
        from tempfile import TemporaryDirectory

        spec = load_design(DESIGNS / "gemini_dec_r0_single.json")
        spec["shields"] = 3
        roles = {r["name"]: r for r in spec["roles"]}
        for role in roles.values():
            if role["side"] == "B":
                role["cost"] = 3 if role["name"] == "B_dec" else 4
        effect = next(e for e in spec["effects"] if e.get("actor") == "R" and e["type"] == "tap_by_shields")
        with TemporaryDirectory() as temp:
            path = Path(temp) / "shield.json"

            def read():
                path.write_text(json.dumps(spec), encoding="utf-8")
                return load_design(path)

            self.assertTrue(verify(read())["ok"])
            # B_sub まで寝ると次の攻撃役が変わる。
            roles["B_sub"]["cost"] = 3
            self.assertFalse(check_phase(read(), "openers")["ok"])
            for obj, key in [(roles["B_sub"], "cost"), (spec, "shields"), (effect, "source")]:
                value = obj.pop(key)
                with self.assertRaisesRegex(ValueError, key):
                    read()
                obj[key] = value

    def test_tap_power_and_battle_parts(self):
        roles = [
            {"name": "A", "side": "A", "base": 2500, "target": "B"},
            {"name": "B", "side": "B", "base": 2000, "tapped": True},
            {"name": "C", "side": "B", "base": 1000},
        ]
        effects = [
            {"name": "攻撃時タップ", "type": "tap", "trigger": "attack", "targets": ["C"], "source": "未確認"},
            {"name": "W加算", "type": "power", "trigger": "judge_W", "targets": "self", "value": 1000, "source": "未確認"},
        ]
        board = Board(roles, effects)
        self.assertTrue(board.attack("A", "W"))
        self.assertTrue(board.roles["C"]["tapped"])
        self.assertEqual(board.roles["A"]["mods"], 1000)
        self.assertFalse(board.roles["B"]["alive"])

    def test_attack_trigger_actor(self):
        roles = [
            {"name": "A", "side": "A", "base": 2500, "target": "B"},
            {"name": "C", "side": "A", "base": 2500, "target": "B"},
            {"name": "B", "side": "B", "base": 1000, "tapped": True, "protected": True},
            {"name": "D", "side": "B", "base": 1000},
        ]
        effects = [
            {"name": "AだけがDをタップ", "type": "tap", "trigger": "attack",
             "actor": "A", "targets": ["D"], "source": "未確認"},
            {"name": "Bの保護", "type": "protect", "targets": ["B"],
             "field": "protected", "source": "未確認"},
        ]
        board = Board(roles, effects)
        board.attack("C", None)
        self.assertFalse(board.roles["D"]["tapped"])
        board.attack("A", None)
        self.assertTrue(board.roles["D"]["tapped"])

    def test_attack_target_follows_only_tapped_candidate(self):
        roles = [
            {"name": "R", "side": "A", "base": 2500, "target": ["B_r0", "B_sub"], "protected": True},
            {"name": "B_r0", "side": "B", "base": 5000, "tapped": True, "protected": True},
            {"name": "B_sub", "side": "B", "base": 5000, "protected": True},
        ]
        effects = [
            {"name": "Rを守る", "type": "protect", "targets": ["R"], "field": "protected", "source": "未確認"},
            {"name": "守備役を守る", "type": "protect", "targets": ["B_r0", "B_sub"],
             "field": "protected", "source": "未確認"},
            {"name": "Rを起こす", "type": "untap", "trigger": "battle_lose", "actor": "R",
             "targets": ["R"], "source": "未確認"},
        ]
        board = Board(roles, effects)
        self.assertEqual(board.openers(), ["R"])
        board.attack("R")
        self.assertFalse(board.roles["R"]["tapped"])
        board.roles["B_r0"]["tapped"] = False
        board.roles["B_sub"]["tapped"] = True
        self.assertEqual(board.openers(), ["R"])
        board.attack("R")
        self.assertFalse(board.roles["R"]["tapped"])

    def test_multiple_tapped_attack_targets_are_counterexample(self):
        roles = [
            {"name": "R", "side": "A", "base": 2500, "target": ["B_r0", "B_sub"]},
            {"name": "B_r0", "side": "B", "base": 5000, "tapped": True},
            {"name": "B_sub", "side": "B", "base": 5000, "tapped": True},
        ]
        board = Board(roles, [])
        with self.assertRaisesRegex(ValueError, "曖昧"):
            board.attack("R")
        spec = {"roles": roles, "effects": [], "deck": ["L"],
                "program": {"model": "phase", "reset_role": "R", "halt_role": "H",
                            "cases": [{"deck": ["L"]}]}}
        bad = check_phase(spec, "openers")
        self.assertFalse(bad["ok"])
        self.assertIn("曖昧", bad["counterexample"]["reason"])
        self.assertFalse(check_phase(spec, "cycle")["ok"])

    def test_attack_trigger_defender(self):
        roles = [
            {"name": "R", "side": "A", "base": 6500, "target": ["B_r0", "B_sub"], "protected": True},
            {"name": "B_r0", "side": "B", "base": 5000, "tapped": True, "protected": True},
            {"name": "B_sub", "side": "B", "base": 5000, "protected": True},
        ]
        effects = [
            {"name": "B_subだけで減算", "type": "power", "trigger": "attack", "actor": "R",
             "defender": "B_sub", "targets": "self", "value": -4000, "source": "未確認"},
            {"name": "守備役の保護", "type": "protect", "targets": ["R", "B_r0", "B_sub"],
             "field": "protected", "source": "未確認"},
        ]
        board = Board(roles, effects)
        board.attack("R")
        self.assertEqual(board.roles["R"]["mods"], 0)
        board.roles["R"]["tapped"] = False
        board.roles["B_r0"]["tapped"] = False
        board.roles["B_sub"]["tapped"] = True
        board.attack("R")
        self.assertEqual(board.roles["R"]["mods"], -4000)

    def test_defender_always_win_and_untap(self):
        roles = [
            {"name": "A", "side": "A", "base": 9000, "target": "B", "protected": True},
            {"name": "B", "side": "B", "base": 1000, "tapped": True},
        ]
        effects = [
            {"name": "Bの常勝", "type": "battle", "targets": ["B"], "field": "always_win", "source": "未確認"},
            {"name": "Bの勝利時起動", "type": "untap", "targets": ["B"], "field": "untap_on_win", "source": "未確認"},
            {"name": "Aの保護", "type": "protect", "targets": ["A"], "field": "protected", "source": "未確認"},
        ]
        board = Board(roles, effects)
        self.assertFalse(board.attack("A", None))
        self.assertFalse(board.roles["B"]["tapped"])
        self.assertTrue(board.roles["B"]["alive"])

    def test_no_draw_attack_and_case_base(self):
        roles = [
            {"name": "A", "side": "A", "base": 1000, "target": "B"},
            {"name": "X", "side": "A", "base": -500, "target": "C", "protected": True},
            {"name": "B", "side": "B", "base": 1000, "tapped": True, "protected": True},
            {"name": "C", "side": "B", "base": 1000, "protected": True},
        ]
        effects = [
            {"name": "Aの攻撃でCをタップ", "type": "tap", "trigger": "attack", "actor": "A",
             "targets": ["C"], "source": "未確認"},
            {"name": "札の効果", "type": "power", "trigger": "judge_W", "targets": "self",
             "value": 1000, "source": "未確認"},
            {"name": "Xのマスク", "type": "power", "targets": ["X"], "field": "per_tap",
             "value": 1000, "source": "未確認"},
            {"name": "Xの起き直し", "type": "untap", "targets": ["X"], "field": "untap_on_win",
             "source": "未確認"},
            {"name": "守備役の保護", "type": "protect", "targets": ["X", "B", "C"],
             "field": "protected", "source": "未確認"},
        ]
        cfg = {"reset_role": "X", "halt_role": "H", "model": "phase",
               "cases": [{"deck": [], "attack_cards": [None], "base": {"A": 2500}}]}
        spec = {"roles": roles, "effects": effects, "deck": ["W"], "program": cfg}
        self.assertTrue(check_phase(spec, "openers")["ok"], check_phase(spec, "openers"))
        board = Board([{**r, "base": 2500} if r["name"] == "A" else r for r in roles], effects)
        outcome, trace = phase_cycle(board, cfg, [], [None])
        self.assertEqual(outcome, "ok")
        self.assertEqual(board.roles["A"]["mods"], 0)
        self.assertEqual(len(trace), 2)
        cfg["cases"][0].pop("base")
        self.assertFalse(check_phase(spec, "openers")["ok"])

    def test_two_actions_with_different_targets(self):
        roles = [
            {"name": "P", "side": "A", "base": 2500, "target": "B"},
            {"name": "R", "side": "A", "base": 2500, "tapped": True},
            {"name": "B", "side": "B", "base": 1000, "tapped": True, "protected": True},
            {"name": "B_sub", "side": "B", "base": 1000},
        ]
        effects = [{"name": "攻撃時の二操作", "type": "untap", "trigger": "attack", "actor": "P",
                    "actions": [{"type": "untap", "targets": ["R"]},
                                {"type": "tap", "targets": ["B_sub"]}], "source": "未確認"},
                   {"name": "B の保護", "type": "protect", "targets": ["B"],
                    "field": "protected", "source": "未確認"}]
        board = Board(roles, effects)
        board.attack("P")
        self.assertFalse(board.roles["R"]["tapped"])
        self.assertTrue(board.roles["B_sub"]["tapped"])
        with self.assertRaisesRegex(ValueError, "source"):
            from tempfile import TemporaryDirectory
            import json
            with TemporaryDirectory() as temp:
                path = Path(temp) / "bad.json"
                path.write_text(json.dumps({"deck": ["L"], "roles": roles,
                                            "effects": [{k: v for k, v in effects[0].items() if k != "source"}],
                                            "program": {"model": "phase"}}, ensure_ascii=False), encoding="utf-8")
                load_design(path)

    def test_side_scoped_tap_power_and_battle(self):
        roles = [
            {"name": "A", "side": "A", "base": 1000, "target": "B", "tapped": True},
            {"name": "B", "side": "B", "base": 2500, "tapped": True},
            {"name": "C", "side": "A", "base": 1000},
            {"name": "D", "side": "B", "base": 1000, "tapped": True},
        ]
        effects = [
            {"name": "A の相手タップ参照", "type": "power", "targets": ["A"],
             "field": "per_tap", "value": 1000, "source": "未確認"},
            {"name": "参照側", "type": "power", "targets": ["A"],
             "field": "tap_scope", "value": "opponents", "source": "未確認"},
        ]
        board = Board(roles, effects, self_counts=False)
        self.assertEqual(board.tapped("A", "allies"), 1)
        self.assertEqual(board.tapped("A", "opponents"), 2)
        self.assertEqual(board.power(board.roles["A"]), 3000)
        self.assertTrue(board.attack("A"))
        effects[1]["value"] = "allies"
        board = Board(roles, effects, self_counts=False)
        self.assertEqual(board.power(board.roles["A"]), 2000)
        self.assertFalse(board.attack("A"))

    def test_register_values_each_cycle(self):
        spec = load_design(DESIGNS / "gemini_dec_r0_single.json")
        spec["program"]["cases"] = [copy.deepcopy(spec["program"]["cases"][4])]
        case = spec["program"]["cases"][0]
        case["register"] = {"role": "R", "zero_power": 2500, "step": 4000,
                            "initial": 2, "values": [1, 0]}
        self.assertTrue(check_phase(spec, "register")["ok"])
        case["register"]["values"] = [1, 1]
        bad = check_phase(spec, "register")
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["counterexample"]["cycle"], 2)
        self.assertEqual(bad["counterexample"]["actual"], 2500)
        case["register"]["initial"] = 3
        self.assertEqual(check_phase(spec, "register")["counterexample"]["cycle"], 0)


class TestMultiCycle(unittest.TestCase):
    def setUp(self):
        self.spec = load_design(DESIGNS / "gemini_two_phase_single.json")
        self.spec["checks"] = ["multi_cycle"]
        self.cfg = self.spec["program"]
        self.cfg.update(
            instructions=[["DEC", 0, 0, 1], ["HALT"]],
            cycle_cases=[{"positive": 4, "zero": 6}, 11],
            inputs=[[3, 0]],
            registers=[{"role": r, "zero_power": 2500, "step": 4000} for r in ("R0", "R1")],
            halt_taps={"K_halt": True, "B_inc0": True}, halt_power={"K_halt": 6500})

    def check(self):
        return verify(self.spec)["checks"][0]

    def test_machine_ignores_multi_cycle_program_and_inputs(self):
        self.spec["checks"] = ["machine", "multi_cycle"]
        self.cfg.update(samples=3, max_register=2)
        machine, cycles = verify(self.spec)["checks"]
        self.assertTrue(machine["ok"], machine["counterexample"])
        self.assertEqual(machine["cases"], 3 * 2 * 2)
        self.assertTrue(cycles["ok"], cycles["counterexample"])
        self.assertEqual(cycles["cases"], 5)

    def test_countdown(self):
        self.cfg["inputs"].append([0, 0])
        report = self.check()
        self.assertTrue(report["ok"], report["counterexample"])
        self.assertEqual(report["cases"], 5 + 2)

    def test_carry_into_other_register(self):
        self.cfg.update(instructions=[["INC", 1, 1], ["DEC", 0, 1, 2], ["HALT"]],
                        cycle_cases=[2, {"positive": 4, "zero": 6}, 11])
        self.assertTrue(self.check()["ok"])
        self.spec["effects"].append({"name": "ゼロ枝で隣も増える", "type": "power",
                                     "trigger": "attack", "actor": "Z0", "targets": ["R1"],
                                     "value": 4000, "source": "未確認"})
        bad = self.check()["counterexample"]
        self.assertEqual((bad["cycle"], bad["pc"], bad["registers"]), (5, 1, [0, 1]))
        self.assertEqual(bad["diff"]["R1"]["actual"]["power"], 10500)

    def test_power_left_on_helper(self):
        self.spec["effects"].append({"name": "ゼロ枝で補助役に加算が残る", "type": "power",
                                     "trigger": "attack", "actor": "Z0", "targets": ["B_inc0"],
                                     "value": 100, "source": "未確認"})
        bad = self.check()["counterexample"]
        self.assertEqual(bad["cycle"], 4)
        diff = bad["diff"]["B_inc0"]
        self.assertEqual(diff["actual"]["power"] - diff["expected"]["power"], 100)

    def test_same_tap_count_wrong_roles(self):
        self.spec["effects"].append({"name": "伏せる役を交換", "type": "tap", "trigger": "cycle_end",
                                     "actions": [{"type": "untap", "targets": ["B_z1"]},
                                                 {"type": "tap", "targets": ["B_inc0"]}],
                                     "source": "未確認"})
        bad = self.check()["counterexample"]
        self.assertEqual(set(bad["diff"]), {"B_z1", "B_inc0"})

    def test_limit_and_halt(self):
        self.cfg["limit"] = 3
        self.assertEqual(self.check()["cases"], 3)
        self.cfg["limit"] = 5
        self.cfg["halt_power"] = {}
        bad = self.check()["counterexample"]
        self.assertEqual((bad["cycle"], bad["outcome"]), (5, "HALT"))
        self.assertIn("K_halt", bad["diff"])
        self.cfg["cycle_cases"][1] = 6
        self.assertEqual(self.check()["counterexample"]["outcome"], "ok")

    def test_invalid_mapping(self):
        for key, value in (("inputs", []), ("limit", 0), ("registers", []),
                           ("cycle_cases", [{"positive": 4}, 11]), ("cycle_cases", [4, -1])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify(dict(self.spec, program={**self.cfg, key: value}))


if __name__ == "__main__":
    unittest.main()
