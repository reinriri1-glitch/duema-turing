"""役の状態、誘発の解決順、攻撃先とバトルの処理。"""
import copy
import itertools


class Board:
    def __init__(self, roles, effects, self_counts=True, shields=None, *, must_attack_creature=False):
        self.must_attack_creature = must_attack_creature
        self.shields = shields
        self.roles = {r["name"]: copy.deepcopy(r) for r in roles}
        self.effects = effects
        self.self_counts = self_counts
        self.halted = False
        for r in self.roles.values():
            r.setdefault("mods", 0)
            r.setdefault("alive", True)
            r.setdefault("tapped", False)
            r.setdefault("protected", False)
        for effect in effects:
            if effect.get("trigger"):
                continue
            for name in effect.get("targets", []):
                if name not in self.roles:
                    raise ValueError(f"効果 {effect['name']} の対象 {name} がいない")
                field = effect.get("field")
                if not field:
                    raise ValueError(f"効果 {effect['name']} に field がない")
                if field not in {"per_tap", "tap_scope", "battle_modifier", "on_win_card", "on_battle", "untap_on_win", "protected", "restore", "always_win", "fixed_zero", "window"}:
                    raise ValueError(f"効果 {effect['name']} の field が未対応")
                if field == "tap_scope" and effect.get("value") not in {"all", "allies", "opponents"}:
                    raise ValueError(f"効果 {effect['name']} の tap_scope が未対応")
                self.roles[name][field] = effect.get("value", True)
        effect_fields = {"per_tap", "tap_scope", "battle_modifier", "on_win_card", "on_battle", "untap_on_win", "protected", "restore", "always_win", "fixed_zero", "window"}
        declared = {(target, effect.get("field")) for effect in effects for target in effect.get("targets", [])}
        for r in roles:
            for field in effect_fields & r.keys():
                if (r["name"], field) not in declared:
                    raise ValueError(f"{r['name']}.{field} に source 付き効果がない")
        self.sba()

    # 通常の設計は記載順。全順を試す設計では、各誘発の中の actions は分けない。
    all_orders = False
    reads = 0

    def resolve_orders(self, events, apply, label):
        if len(events) < 2:
            for event in events:
                apply(event)
            return
        start, offset = self.roles, self.reads
        end = None
        try:
            for order in itertools.permutations(events):
                # 種族・能力の配列は不変。変化するのは各役の値と両山札の共通の読取回数。
                self.roles = {n: r.copy() for n, r in start.items()}
                self.reads = offset
                for event in order:
                    apply(event)
                    self.sba()
                if end is not None and (self.roles, self.reads) != end:
                    raise ValueError(f"{label}の誘発順で盤面または山札が変わる")
                end = self.roles, self.reads
        finally:
            self.roles, self.reads = start, offset
        # 攻撃とバトルが保持している参照を保つ。
        for n, role in end[0].items():
            start[n].update(role)
        self.reads = end[1]

    def matching(self, trigger, actor, defender):
        return [e for e in self.effects if e.get("trigger") == trigger
                and e.get("actor", actor) == actor and e.get("except_actor", ...) != actor
                and e.get("defender", defender) == defender]

    def fire(self, trigger, actor=None, defender=None):
        events = self.matching(trigger, actor, defender)

        def apply(effect):
            actions = effect.get("actions", [effect])
            if not isinstance(actions, list) or not actions:
                raise ValueError(f"効果 {effect['name']} の actions が不正")
            for action in actions:
                self.apply_action(effect, action, actor, defender)

        if self.all_orders:
            self.resolve_orders(events, apply, trigger)
        else:
            for effect in events:
                apply(effect)

    def apply_action(self, effect, action, actor, defender):
        if action["type"] == "tap_by_shields":
            # スクザミは対象を選ばない。全員をタップし終えてからパワーを再評価する。
            side = self.roles[actor]["side"]
            for role in self.roles.values():
                if (role["alive"] and not role["tapped"] and role["side"] != side
                        and role["cost"] <= self.shields):
                    role["tapped"] = True
            self.sba()
            return
        targets = action.get("targets", [])
        if targets == "self":
            names = [actor] if actor else []
        elif targets == "defender":
            names = [defender] if defender else []
        elif targets == "all_allies":
            side = self.roles[actor]["side"]
            names = [n for n, r in self.roles.items() if r.get("side") == side]
        elif isinstance(targets, list):
            names = targets
        else:
            raise ValueError(f"効果 {effect['name']} の targets が未対応")
        for name in names:
            if name not in self.roles:
                raise ValueError(f"効果 {effect['name']} の対象 {name} がいない")
            target = self.roles[name]
            if not target["alive"]:
                continue
            if action["type"] == "tap":
                target["tapped"] = True
            elif action["type"] == "untap":
                target["tapped"] = False
            elif action["type"] == "power":
                target["mods"] += action.get("value", 0)
            else:
                raise ValueError(f"誘発効果 {effect['name']} の部品が未対応")
        self.sba()

    def tapped(self, side=None, scope="all"):
        return sum(r["alive"] and r["tapped"] and
                   (scope == "all" or (r.get("side") == side) == (scope == "allies"))
                   for r in self.roles.values())

    def power(self, r):
        if r.get("fixed_zero"):
            return 0
        return r.get("base", 0) + r["mods"] + r.get("per_tap", 0) * self.tapped(r.get("side"), r.get("tap_scope", "all"))

    def sba(self):
        while True:
            dying = [r for r in self.roles.values() if r["alive"] and not r["protected"] and self.power(r) <= 0]
            if not dying:
                return
            for r in dying:
                r["alive"] = False

    def attackers(self):
        for r in self.roles.values():
            if r.get("side") != "A" or not r["alive"] or r["tapped"]:
                continue
            p = max(0, self.power(r))
            low, high = r.get("window", [2000, 3000])
            if low < p < high:
                yield r

    def openers(self):
        if self.halted:
            return []
        return sorted(r["name"] for r in self.attackers() if self.attack_targets(r))

    def attack_pairs(self):
        # 停止フラグや設計上の攻撃先で、盤面に残る選択肢を隠さない。
        defenders = sorted(r["name"] for r in self.roles.values()
                           if r.get("side") == "B" and r["alive"] and r["tapped"])
        pairs = []
        for r in sorted(self.attackers(), key=lambda r: r["name"]):
            pairs.extend([r["name"], d] for d in defenders)
            if r.get("can_attack_player", True) and not (self.must_attack_creature and defenders):
                pairs.append([r["name"], None])
        return pairs

    def attack_targets(self, role):
        targets = role.get("target", [])
        if isinstance(targets, str):
            targets = [targets]
        elif not isinstance(targets, list) or any(not isinstance(name, str) for name in targets):
            raise ValueError(f"{role['name']} の target は役名か役名の配列にする")
        if len(targets) != len(set(targets)):
            raise ValueError(f"{role['name']} の target に重複がある")
        for name in targets:
            if name not in self.roles:
                raise ValueError(f"{role['name']} の攻撃先 {name} がいない")
        return [self.roles[name] for name in targets if self.roles[name]["alive"] and self.roles[name]["tapped"]]

    def attack_target(self, role):
        targets = self.attack_targets(role)
        if len(targets) != 1:
            raise ValueError(f"{role['name']} の攻撃先が{'曖昧' if targets else 'いない'}")
        return targets[0]

    def attack(self, name, card=None, *, defender=...):
        r = self.roles[name]
        d = self.attack_target(r) if defender is ... else defender
        target = d["name"] if d else None
        r["tapped"] = True
        self.attack_triggers(name, target, card)
        return self.battle(r, d)

    def attack_triggers(self, name, target, card):
        self.fire("attack", name, target)
        self.judge_card(name, target, card)

    def judge_card(self, name, target, card):
        r = self.roles[name]
        if card is not None:
            self.fire("judge_" + card, name, target)
        if card == "W":
            r["mods"] += r.get("on_win_card", 0)

    def battle(self, r, d):
        name, target = r["name"], d["name"] if d else None
        if d is None:
            # プレイヤーへの攻撃ではバトルが発生しない。
            self.sba()
            return False
        self.fire("before_battle", name, target)
        r["mods"] += r.get("on_battle", 0)
        pa = self.power(r) + d.get("battle_modifier", 0)
        if not self.self_counts and r.get("per_tap") and r.get("tap_scope", "all") != "opponents":
            pa -= r["per_tap"]
        pd = self.power(d)
        self.sba()
        if not r["alive"] or not d["alive"]:
            return False
        attacker_wins = bool(r.get("always_win", False))
        defender_wins = bool(d.get("always_win", False))
        win = attacker_wins and not defender_wins or not defender_wins and max(pa, 0) > max(pd, 0)
        draw = attacker_wins and defender_wins or not attacker_wins and not defender_wins and max(pa, 0) == max(pd, 0)
        if win:
            if not d["protected"]:
                d["alive"] = False
        elif draw:
            if not r["protected"]:
                r["alive"] = False
            if not d["protected"]:
                d["alive"] = False
        elif not r["protected"]:
            r["alive"] = False
        if win and r.get("untap_on_win"):
            r["tapped"] = False
        if not win and not draw and d.get("untap_on_win"):
            d["tapped"] = False
        self.fire("battle_win" if win else "battle_lose", name, target)
        self.sba()
        return win

    def reset(self, cfg, *, defender=...):
        x = self.roles[cfg["reset_role"]]
        x["tapped"] = True
        if cfg.get("restore", True):
            for r in self.roles.values():
                if r.get("restore") and r["mods"] < 0:
                    r["mods"] += r["restore"]
        for r in self.roles.values():
            if r.get("side") == "A" and r is not x and r["alive"]:
                if cfg.get("untap", "all") == "all" or r.get("saint"):
                    r["tapped"] = False
        d = self.attack_target(x) if defender is ... else defender
        pa = self.power(x)
        if not self.self_counts and x.get("tap_scope", "all") != "opponents":
            pa -= x.get("per_tap", 0)
        win = d is not None and (x.get("always_win", False) or max(pa, 0) > max(self.power(d), 0))
        if win and x.get("untap_on_win"):
            x["tapped"] = False
        self.fire("cycle_end", x["name"], d["name"] if d else None)
        self.sba()
