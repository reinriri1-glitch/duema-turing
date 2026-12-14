"""復帰・追加バトル・山札読み取りを順に加え、攻撃宣言から1周期を進める。"""
from battle_board import Board
from board_state import phase_snapshot


class PositiveBoard(Board):
    # 保護で見逃さないよう、効果の解決直後も調べる。
    def sba(self):
        for role in self.roles.values():
            if self.power(role) <= 0:
                raise ValueError(f"{role['name']} がパワー0以下（{self.power(role)}）")
        super().sba()


class RevivalBoard(PositiveBoard):
    """固定守備で、素のベアっちだけが墓地と場を往復する場合。"""

    def mates(self):
        return sum(r["alive"] and r["side"] == "A" and "ドリームメイト" in r.get("races", [])
                   for r in self.roles.values())

    def attack(self, name, card=None, *, defender=...):
        self.sba()
        if card is not None and self.roles[name].get("on_win_card") != 4000 * self.mates():
            raise ValueError(f"{name} の加算と場のドリームメイト数が違う")
        return super().attack(name, card, defender=defender)

    def fire(self, trigger, actor=None, defender=None):
        if trigger == "battle_lose" and actor == "K_halt":
            # 引き分けを含む敗北そのものでは起きない。破壊後に各自が起きる。
            if not self.roles[actor]["alive"]:
                super().fire("destroyed", actor, defender)
        super().fire(trigger, actor, defender)

    def apply_action(self, effect, action, actor, defender):
        if action["type"] != "revive":
            return super().apply_action(effect, action, actor, defender)
        # 初期墓地のクリーチャーと計算中に破壊された味方を合わせる。
        dead = [r for r in self.roles.values() if r["side"] == "A" and not r["alive"]]
        candidates = [r["name"] for r in dead + action["initial_graveyard"]
                      if not r.get("evolution", False) and r["cost"] <= action["max_cost"]]
        if candidates != ["K_halt"] or self.roles["K_halt"]["alive"]:
            raise ValueError(f"蘇生候補がKだけでない {candidates}")
        if not any(e["type"] == "speed" and self.roles[e["provider"]]["alive"]
                   and self.roles[e["provider"]]["side"] == "A" for e in self.effects):
            raise ValueError("復帰後の全体スピードアタッカーがない")
        k = self.roles["K_halt"]
        if (k["cost"], k["base"], k.get("races"), k.get("attached")) != (
                6, 5000, ["ドリームメイト"], ["夜ふかしベアっち"]):
            raise ValueError("復帰するKが素のベアっちでない")
        # 個体への付与は引き継がない。攻撃制限は場のノーブルだけ。
        self.roles["K_halt"] = dict(name="K_halt", side="A", cost=6, base=5000,
                                    races=["ドリームメイト"], attached=["夜ふかしベアっち"],
                                    alive=True, tapped=False, protected=False, mods=0,
                                    target="B_test", window=[2000, 999999], on_win_card=12000)
        self.sba()


class SplitBoard(RevivalBoard):
    """攻撃先のギランと、追加バトルで選ぶジャリを分ける。"""

    def attack(self, name, card=None, *, defender=...):
        # 停止時だけKが生存し、Pが参照する頭数は3になる。
        if name == "P" and "on_win_card" in self.roles[name]:
            self.roles[name]["on_win_card"] = 4000 * self.mates()
        return super().attack(name, card, defender=defender)

    def check_defenders(self):
        enemies = {n for n, r in self.roles.items() if r["side"] == "B"}
        if enemies != {"B_test", "B_jari"}:
            raise ValueError("分離型はギランとジャリの2体が必要")
        g, j = self.roles["B_test"], self.roles["B_jari"]
        if not j.get("light"):
            raise ValueError("マリアがジャリもタップしてしまう")
        if g["protected"] or not g["tapped"] or not j["protected"] or j["tapped"]:
            raise ValueError("ギランだけタップ、ジャリだけ保護が必要")
        for actor, expected in (("K_halt", ["P", "R0", "Z0"]), ("B_test", ["P"])):
            wakes = sorted(n for e in self.effects if e.get("trigger") == "destroyed"
                           and e.get("actor") == actor and e["type"] == "untap" for n in e["targets"])
            if wakes != expected:
                raise ValueError(f"{actor}破壊時の起床対象が違う")
        if any(r.get("target") != "B_test" for r in self.roles.values()
               if r["name"] in ("K_halt", "R0", "R1", "Z0", "Z1", "P")):
            raise ValueError("通常攻撃の相手はギランに限る")

    def power(self, r):
        p = super().power(r)
        if ("ダーク・ナイトメア" in r.get("races", [])
                and any(e["type"] == "power" and e.get("provider") == "A_petro"
                        and self.roles["A_petro"]["alive"] for e in self.effects)):
            p += 4000
        return p

    def attack_triggers(self, name, target, card):
        if name not in ("R0", "R1"):
            return super().attack_triggers(name, target, card)
        events = self.matching("attack", name, target)
        if sorted(e["type"] for e in events) != ["extra_battle", "tap_non_light"]:
            raise ValueError("Rには追加バトルと非光タップが各1つ必要")
        # ジャッジも独立した誘発。全順で途中のパワーと攻撃継続を検査し、
        # 本来のバトル直前に全役の状態が合流したときだけ先へ進む。
        def apply(event):
            if event is None:
                self.judge_card(name, target, card)
            elif event["type"] == "tap_non_light":
                for role in self.roles.values():
                    if role["alive"] and not role.get("light"):
                        role["tapped"] = True
            else:
                enemies = {n for n, r in self.roles.items() if r["side"] == "B" and r["alive"]}
                forced = {e["provider"] for e in self.effects if e["type"] == "priority"}
                choices = enemies & forced or enemies
                if choices != {"B_jari"}:
                    raise ValueError(f"追加バトルの候補がジャリだけでない {sorted(choices)}")
                self.battle(self.roles[name], self.roles["B_jari"])
            self.sba()
            if not all(self.roles[n]["alive"] for n in (name, target, "B_jari")):
                raise ValueError("追加バトル後に攻撃を継続できない")

        self.resolve_orders([None, *events], apply, "攻撃時")

    def fire(self, trigger, actor=None, defender=None):
        super().fire(trigger, actor, defender)
        if trigger == "battle_win" and defender == "B_test" and not self.roles[defender]["alive"]:
            # Aの破壊誘発を先に解決。ギランは新しい個体として戻す。
            self.sba()
            self.fire("destroyed", defender)
            self.fire("return_after_loss", defender)

    def apply_action(self, effect, action, actor, defender):
        if action["type"] != "return_tapped":
            return super().apply_action(effect, action, actor, defender)
        self.roles[actor] = dict(name=actor, side="B", base=2000, cost=3, mods=0,
                                 races=["ダーク・ナイトメア", "革命軍"], protected=False,
                                 alive=True, tapped=True, attached=["暗黒鎧 ギラン"])
        self.sba()


class ReadingBoard(SplitBoard):
    """攻撃宣言だけで山札を動かす。札の指定も命令からの攻撃役の指示も受けない。"""

    all_orders = True

    def connect(self, spec, offset=0):
        self.check_defenders()
        rules = {e.get("rule") for e in self.effects if e["source"] != "未確認"}
        if not self.must_attack_creature or not {"force_attack", "force_creature", "no_block"} <= rules:
            raise ValueError("強制攻撃・攻撃先・ブロック禁止がそろっていない")
        if spec["opponent_hand"] != []:
            raise ValueError("ブチクダキで捨てる相手の手札がある")
        if any("ハンター" in r.get("races", []) for r in self.roles.values() if r.get("target")):
            raise ValueError("攻撃役にハンターがいる")
        if any(self.roles[n].get("attached", []).count("夜ふかしベアっち") !=
               int(n in ("K_halt", "R0", "R1")) for n in self.roles):
            raise ValueError("ベアっちはKとR各1つに限る")
        if self.matching("attack", "K_halt", "B_test"):
            raise ValueError("Kの攻撃時はベアっちだけに限る")
        if self.roles["P"]["attached"].count("粉砕の影ブチクダキ・フード") != 2 or [
                e["type"] for e in self.matching("attack", "P", "B_test")] != ["judge", "judge"]:
            raise ValueError("Pの二重ジャッジが必要")
        saints = {n for n, r in self.roles.items() if "セイント・ヘッド" in r.get("races", [])}
        if [set(e["targets"]) for e in self.matching("attack", "Z0", "B_test")
                if e["type"] == "untap"] != [saints]:
            raise ValueError("アガジムの対象が違う")
        self.reads = offset
        self.a = [spec["catalog"][n]["cost"] for n in spec["deck"]]
        self.b = [spec["catalog"][n]["cost"] for n in spec["opponent_deck"]]
        if not self.a or len(set(self.b)) != 1:
            raise ValueError("Aの山札と同コストのBの山札が必要")

    def read(self):
        # 双方の先頭を同時に末尾へ。長さが異なるので各々の枚数で割る。
        i = self.reads
        self.reads += 1
        return "W" if self.a[i % len(self.a)] >= self.b[i % len(self.b)] else "L"

    def apply_action(self, effect, action, actor, defender):
        if action["type"] == "judge" and actor == "P":
            # 勝っても相手の手札が空なので、捨てるカードはない。
            self.read()
            return
        super().apply_action(effect, action, actor, defender)

    def judge_card(self, name, target, card):
        if card is not None:
            raise ValueError("山札の外から勝敗を指定できない")
        role = self.roles[name]
        if "夜ふかしベアっち" in role.get("attached", []):
            if role.get("on_win_card") != 4000 * self.mates():
                raise ValueError("ベアっちの加算が頭数と違う")
            super().judge_card(name, target, self.read())

    def play_cycle(self, check_pairs=True):
        trace = []
        # 正常時の最長は K R0 P Z0 R1 P Z1。循環も反例にする。
        for _ in range(len(self.roles)):
            pairs = self.attack_pairs()
            if check_pairs is not None:
                trace.append(phase_snapshot(self, str(self.reads % len(self.a)), check_pairs))
            if not pairs:
                self.halted = True
                return "HALT", trace
            if len(pairs) != 1 or self.openers() != [pairs[0][0]]:
                raise ValueError(f"攻撃が一意でない {pairs}")
            actor, target = pairs[0]
            if target != "B_test":
                raise ValueError(f"攻撃先がギランでない {pairs}")
            self.attack(actor)
            if actor == "Z1":
                return "ok", trace
        raise ValueError("次の周期に進まない")
