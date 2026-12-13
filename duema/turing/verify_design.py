"""JSON 盤面の有限範囲検証器。カードの完全なルールエンジンではない。"""

from __future__ import annotations

import argparse
import copy
import itertools
import json
import random
import sys
from collections import Counter, deque
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CHECKS = {"attack_pairs", "machine", "deck", "openers", "cycle", "halt", "register", "copies", "multi_cycle"}
ACTIONS = {"tap", "untap", "power", "tap_by_shields"}
PARTS = ACTIONS | {"window", "battle", "judge", "protect"}


def check_shield_tap(roles, shields):
    # 攻撃宣言は A 側だけ。B 側のコスト漏れで巻き込みを見逃さない。
    if type(shields) is not int or shields < 0:
        raise ValueError("tap_by_shields には設計直下に 0 以上の整数 shields が必要")
    for role in roles:
        if role.get("side") not in ("A", "B"):
            raise ValueError(f"{role['name']}.side は A または B にする")
        if role["side"] == "B" and "cost" not in role:
            raise ValueError(f"{role['name']}.cost がない")


def check_catalog(data):
    for name in set(data["deck"] + data["opponent_deck"]):
        entry = data["catalog"][name]
        src = entry["source"]
        path = (ROOT / src["file"]).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file() or src["line"] < 1:
            raise ValueError(f"{name} の出典がない")
        line = path.read_text(encoding="utf-8").splitlines()[src["line"] - 1]
        if (f"[{name}](https://dm.takaratomy.co.jp/card/detail/?id=" not in line
                or type(entry["cost"]) is not int or f"コスト {entry['cost']}、" not in line):
            raise ValueError(f"{name} とコストが公式の写しに一致しない")


def load_design(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("設計の根はオブジェクトにする")
    if data.get("model") == "evolved_rows":
        from verify_rows import validate_rows
        validate_rows(data)
        return data
    for key in ("deck", "roles", "effects", "program"):
        if key not in data:
            raise ValueError(f"{key} がない")
    if not isinstance(data["deck"], list) or not data["deck"]:
        raise ValueError("deck は空でない配列にする")
    if not isinstance(data["roles"], list) or not isinstance(data["effects"], list):
        raise ValueError("roles と effects は配列にする")
    ids = [r["name"] for r in data["roles"]]
    if len(ids) != len(set(ids)):
        raise ValueError("役の名前が重複している")
    for role in data["roles"]:
        if "cost" in role and (type(role["cost"]) is not int or role["cost"] < 0):
            raise ValueError(f"{role['name']}.cost は 0 以上の整数にする")
    revival = data["program"].get("revive_halt", False)
    if revival and (data["program"].get("deck_model") != "doubled_transfer"
                    or not data["program"].get("fixed_defender")):
        raise ValueError("revive_halt は固定守備の倍数転送専用")
    parts = PARTS | {"revive", "speed"} if revival else PARTS
    split = data["program"].get("encoding") == "split"
    if split:
        if not revival:
            raise ValueError("分離型は固定守備とKの蘇生が必要")
        parts |= {"extra_battle", "priority", "return_tapped", "tap_non_light"}
    for i, effect in enumerate(data["effects"]):
        if effect.get("type") in {"extra_battle", "tap_non_light"} and (
                effect.get("trigger") != "attack" or effect.get("actor") not in ("R0", "R1")
                or "actions" in effect or "targets" in effect):
            raise ValueError("追加バトルと非光タップはRの攻撃時に対象指定なしで使う")
        if not effect.get("source"):
            raise ValueError(f"effects[{i}] に source がない")
        if effect.get("type") == "revive":
            grave = effect.get("initial_graveyard")
            if (effect.get("actor") != "Z1" or effect.get("trigger") != "attack"
                    or effect.get("max_cost") != 7 or not isinstance(grave, list)
                    or any(not isinstance(r, dict) or not r.get("name") or type(r.get("cost")) is not int
                           or r["cost"] < 0 or type(r.get("evolution", False)) is not bool for r in grave)):
                raise ValueError("ルギヌスにはZ1の攻撃、上限7、初期墓地のクリーチャー一覧が必要")
        if effect.get("type") == "speed" and effect.get("provider") not in ids:
            raise ValueError("全体スピードアタッカーの付与元がいない")
        if effect.get("type") not in parts:
            raise ValueError(f"effects[{i}] の部品が未対応: {effect.get('type')}")
        if "actions" in effect:
            if not effect.get("trigger") or not isinstance(effect["actions"], list) or not effect["actions"]:
                raise ValueError(f"effects[{i}] の actions が不正")
            for action in effect["actions"]:
                if not isinstance(action, dict) or action.get("type") not in ACTIONS:
                    raise ValueError(f"effects[{i}] の action 部品が未対応")
        for action in effect.get("actions", [effect]):
            if action["type"] == "tap_by_shields":
                if effect.get("trigger") != "attack" or "targets" in action:
                    raise ValueError(f"effects[{i}] の tap_by_shields は attack 時に targets なしで使う")
                check_shield_tap(data["roles"], data.get("shields"))
        src = effect["source"]
        if src != "未確認":
            if not isinstance(src, dict) or not src.get("file") or not isinstance(src.get("line"), int) or src["line"] < 1:
                raise ValueError(f"effects[{i}] の source は file と line が必要")
            target = (ROOT / src["file"]).resolve()
            if not target.is_relative_to(ROOT) or not target.is_file():
                raise ValueError(f"effects[{i}] の source ファイルがない")
            if src["line"] > len(target.read_text(encoding="utf-8").splitlines()):
                raise ValueError(f"effects[{i}] の source 行がない")
    if data["program"].get("board_reads"):
        if not split or not data["opponent_deck"]:
            raise ValueError("盤面読み取りには分離型と相手の山札が必要")
        check_catalog(data)
    default = ["openers", "cycle", "halt", "copies"] if data["program"].get("model") == "phase" else ["machine", "deck", "copies"]
    selected = data.get("checks", default)
    if not isinstance(selected, list) or any(c not in CHECKS for c in selected):
        raise ValueError("checks に未対応の点検がある")
    data["checks"] = selected
    return data


def result(name, ok, count=0, example=None):
    return {"check": name, "ok": ok, "cases": count, "counterexample": example}


def machine_step(ins, regs):
    op = ins[0]
    if op == "INC":
        regs[ins[1]] += 1
        return ins[2]
    if op == "DEC":
        if regs[ins[1]]:
            regs[ins[1]] -= 1
            return ins[2]
        return ins[3]
    if op == "HALT":
        return None
    raise ValueError(f"未知の命令: {op}")


def minsky(program, values, limit):
    regs = list(values)
    pc = 0
    for _ in range(limit):
        pc = machine_step(program[pc], regs)
        if pc is None:
            return tuple(regs), True
    return tuple(regs), False


def pipeline(program, values, limit):
    regs = list(values)
    pc = 0
    for _ in range(limit):
        ins = program[pc]
        if ins[0] == "HALT":
            return tuple(regs), True
        op, r = ins[:2]
        e = [1, 1]
        e[r] = 2 if op == "INC" else 0
        regs[0] += e[0]
        regs[1] += e[1]
        signs = []
        for k in (0, 1):
            signs.append(int(regs[k] > 0))
            regs[k] -= signs[-1]
        pc = ins[2] if op == "INC" or signs[r] else ins[3]
    return tuple(regs), False


def two_phase(program, values, limit):
    regs = list(values)
    pc, phase = 0, 0
    for _ in range(limit):
        ins = program[pc]
        if ins[0] == "HALT":
            return tuple(regs), True
        r = ins[1]
        if phase != r:
            # 逆相の通過ノードは +1 と -1 が相殺する。
            phase ^= 1
        e = 2 if ins[0] == "INC" else 0
        regs[r] += e
        positive = regs[r] > 0
        regs[r] -= int(positive)
        pc = ins[2] if ins[0] == "INC" or positive else ins[3]
        phase ^= 1
    return tuple(regs), False


def doubled(program, values, limit, *, split=False):
    # 対象は WW または LL。非対象は WL なのでゼロからでも元に戻る。
    regs = [2 * v for v in values]
    pc = 0
    for _ in range(limit):
        ins = program[pc]
        if ins[0] == "HALT":
            return tuple(n // 2 for n in regs), True
        r = ins[1]
        for turn in (0, 1):
            for j in (0, 1):
                add = ins[0] == "INC" if j == r else turn == 0
                if split:
                    # ゼロ枝だけ2撃目をWにする。途中の−1は実パワー5000。
                    if turn and j == r and not branch:
                        add = True
                    regs[j] += 1 if add else -1
                    if not turn and j == r:
                        branch = regs[j] >= 0
                    continue
                regs[j] += 2 * add
                positive = regs[j] > 0
                if turn == 0 and j == r:
                    branch = positive
                regs[j] -= int(positive)
        if any(n % 2 for n in regs):
            raise ValueError("2周期後に奇数が残った")
        pc = ins[2] if branch else ins[3]
    return tuple(n // 2 for n in regs), False


def random_program(rng, n):
    out = []
    for _ in range(n - 1):
        if rng.random() < .5:
            out.append(["INC", rng.randrange(2), rng.randrange(n)])
        else:
            out.append(["DEC", rng.randrange(2), rng.randrange(n), rng.randrange(n)])
    return out + [["HALT"]]


def check_machine(spec):
    cfg = spec["program"]
    mode = cfg.get("encoding", "pipeline")
    if mode not in {"pipeline", "two_phase", "doubled", "split"}:
        raise ValueError("program.encoding は pipeline, two_phase, doubled または split")
    runner = {"pipeline": pipeline, "two_phase": two_phase, "doubled": doubled,
              "split": lambda p, v, n: doubled(p, v, n, split=True)}[mode]
    rng = random.Random(cfg.get("seed", 7))
    programs = [
        random_program(rng, rng.randrange(2, cfg.get("max_nodes", 7)))
        for _ in range(cfg.get("samples", 400))]
    inputs = [list(pair) for pair in itertools.product(range(cfg.get("max_register", 4)), repeat=2)]
    limit = cfg.get("limit", 500)
    count = 0
    for prog in programs:
        for values in inputs:
            expected = minsky(prog, values, limit)
            actual = runner(prog, values, limit)
            count += 1
            if expected != actual:
                return result("machine", False, count, {"instructions": prog, "input": values, "expected": expected, "actual": actual})
    return result("machine", True, count)


class Deck:
    def __init__(self, cards):
        self.cards = deque(cards)
        self.markers = [i for i, c in enumerate(cards) if c == "W"]
        self.last = None
        self.next_marker = 0

    def judge(self):
        card = self.cards.popleft()
        self.cards.append(card)
        if card == "W":
            self.last = self.next_marker
            self.next_marker = (self.next_marker + 1) % len(self.markers)
        return card

    def after_marker(self, marker):
        if marker < 0 or marker >= len(self.markers):
            raise ValueError(f"目印 {marker} が山札にない")
        while self.next_marker != marker or self.cards[0] != "W":
            self.cards.rotate(-1)
            if self.cards[-1] == "W":
                self.next_marker = (self.next_marker + 1) % len(self.markers)
        self.judge()


def until_l(deck):
    n = 0
    while deck.judge() == "W":
        n += 1
    return n


def scan(deck):
    power = 2500
    while True:
        card = deck.judge()
        power -= 20000 if card == "W" else 24000
        if card == "L":
            break
    wins = 0
    while power < 3000:
        if deck.judge() == "W":
            power += 4000
        wins += int(power + 3000 - 8000 > 0)
    return power, wins


def half_cycle(deck, regs, phase):
    if deck.judge() == "W":
        return "HALT"
    regs[phase] += until_l(deck)
    if regs[phase]:
        regs[phase] -= 1
        if deck.judge() != "L":
            raise ValueError("DEC 正枝の札が L でない")
        branch = 1
    else:
        branch = 0
    until_l(deck)
    power, wins = scan(deck)
    if (power, wins) != (6500, 1):
        raise ValueError(f"走査の出口が違う: {(power, wins)}")
    return branch


def fixed2_phase(deck, regs, phase, *, merged=False):
    if phase == 0 and deck.judge() == "W":
        return "HALT"
    e = [deck.judge(), deck.judge()].count("W")
    regs[phase] += e
    # 兼用型は転送の2撃目で加算後に比較し、判定専用の L を読まない。
    if not merged and deck.judge() != "L":
        raise ValueError("DEC 判定の札が L でない")
    positive = regs[phase] > 0
    if positive:
        if deck.judge() != "L":
            raise ValueError("DEC 正枝の札が L でない")
        regs[phase] -= 1
    # ゼロ枝では正枝用の L が残る。正枝では W^a L を読み飛ばす。
    skipped = until_l(deck)
    if not positive and skipped:
        raise ValueError("ゼロ枝で残るはずの L がない")
    if scan(deck) != (6500, 1):
        raise ValueError("走査の出口が違う")
    return int(positive)


def check_fixed2_transfer(cards, cfg):
    # 39枚配置と判定兼用の36枚配置の入口。山札側は目印へ飛ばず、走査で実際に到着した位置を比べる。
    program = [["DEC", 0, 1, 2], ["INC", 1, 0], ["HALT"]]
    halt = cfg.get("halt_marker", 21)
    if set(cards) != {"W", "L"}:
        raise ValueError("固定2枚転送の山札には W と L の両方が必要")
    ranges = range(cfg.get("r0_range", 13)), range(cfg.get("r1_range", 6))
    limit = cfg.get("deck_limit", 1000)
    if not all(ranges) or limit < 1:
        raise ValueError("入力範囲と deck_limit は正にする")
    for count, values in enumerate(itertools.product(*ranges), 1):
        deck = Deck(cards)
        deck.after_marker(0)
        regs = list(values)
        expected = list(values)
        pc = 0
        entries = []
        reason = None
        for step in range(limit):
            phase = step % 2
            entries.append([deck.last, phase])
            # R0 がゼロなら、R1 の値を保つ相を挟んで次の R0 相で停止する。
            if phase == 1 and pc == 2:
                marker, branch = halt, 1
            else:
                pc = machine_step(program[pc], expected)
                if pc is None:
                    marker, branch = (halt + 1) % len(deck.markers), "HALT"
                elif phase == 0:
                    marker, branch = (13, 1) if pc == 1 else (7, 0)
                else:
                    marker, branch = 0, 1
            try:
                actual = fixed2_phase(deck, regs, phase, merged=cfg.get("deck_model") == "pipeline_fixed2_merged")
            except ValueError as exc:
                reason = str(exc)
                break
            if (deck.last, actual, regs) != (marker, branch, expected):
                reason = f"到着目印・分岐・値の不一致（分岐 {actual}、期待 {branch}）"
                break
            if actual == "HALT":
                break
        else:
            reason = "deck_limit までに停止しない"
        if reason is None:
            continue
        return result("deck", False, count, {
            "input": list(values), "entries": entries, "reason": reason,
            "marker": deck.last, "expected_marker": marker,
            "regs": regs, "expected_regs": expected})
    return result("deck", True, count)


def check_deck(spec):
    cfg = spec["program"]
    cards = spec["deck"]
    count = 0
    if cfg.get("board_reads"):
        return check_reading_board(spec, "deck")
    if cfg.get("deck_model") == "doubled_transfer":
        return check_doubled_transfer(spec, "deck")
    if cfg.get("deck_model") in ("pipeline_fixed2", "pipeline_fixed2_merged"):
        return check_fixed2_transfer(cards, cfg)
    if cfg.get("deck_model") == "transfer":
        if any(c not in {"W", "L"} for c in cards) or not cards.count("W"):
            raise ValueError("転送模型の deck は W/L と W の目印が必要")
        for r0, r1 in itertools.product(range(cfg.get("r0_range", 13)), range(cfg.get("r1_range", 6))):
            deck = Deck(cards)
            regs = [r0, r1]
            phase = 0
            entries = []
            deck.after_marker(0)
            for _ in range(cfg.get("deck_limit", 1000)):
                entries.append([deck.last, phase])
                branch = half_cycle(deck, regs, phase)
                if branch == "HALT":
                    break
                phase ^= 1
            count += 1
            if branch != "HALT" or regs != [0, r0+r1] or entries[-1] != [cfg.get("halt_marker", 7), 1]:
                return result("deck", False, count, {"input": [r0, r1], "regs": regs, "entries": entries, "branch": branch})
        return result("deck", True, count)
    initial = tuple(cards)
    deck = deque(cards)
    for i in range(cfg.get("rotations", 200)):
        deck.append(deck.popleft())
        count += 1
        offset = (i + 1) % len(initial)
        if tuple(deck) != initial[offset:] + initial[:offset]:
            return result("deck", False, count, {"step": i+1, "deck": list(deck)})
    return result("deck", True, count)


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


def phase_snapshot(board, card, check_pairs):
    state = {"card": card, "t": board.tapped(),
             "roles": {k: {"power": board.power(v), "tapped": v["tapped"], "alive": v["alive"]}
                       for k, v in board.roles.items()}}
    if check_pairs:
        pairs = board.attack_pairs()
        state["attack_pairs"] = pairs
        state["openers"] = sorted({a for a, _ in pairs})
    else:
        state["openers"] = board.openers()
    return state


def phase_cycle(board, cfg, cards, attack_cards=None, *, check_pairs=False):
    steps = cards if attack_cards is None else attack_cards
    pos, trace = 0, []
    for _ in range(len(steps) + 2):
        state = phase_snapshot(board, steps[pos] if pos < len(steps) else None, check_pairs)
        trace.append(state)
        if check_pairs:
            pairs = state["attack_pairs"]
            if not pairs:
                return "HALT", trace
            if len(pairs) > 1:
                state["error"] = f"攻撃候補が{len(pairs)}組ある"
                return "bad", trace
            name, target = pairs[0]
            defender = board.roles.get(target)
        else:
            if len(state["openers"]) != 1:
                return "bad", trace
            name = state["openers"][0]
            try:
                defender = board.attack_target(board.roles[name])
            except ValueError as exc:
                state["error"] = str(exc)
                return "bad", trace
        if name == cfg["reset_role"]:
            if cfg.get("reset_attack"):
                board.attack(name, defender=defender)
            else:
                board.reset(cfg, defender=defender)
            return "ok", trace
        if pos >= len(steps):
            return "bad", trace
        win = board.attack(name, steps[pos], defender=defender)
        pos += 1
        if name == cfg["halt_role"] and win:
            if cfg.get("encoding") == "split":
                # Kの勝利でギランが壊れるのでPがもう一度動く。
                if steps[pos:] != ["L"] or board.attack_pairs() != [["P", "B_test"]]:
                    return "bad", trace
                trace.append(phase_snapshot(board, "L", check_pairs))
                if board.attack("P", "L"):
                    return "bad", trace
            board.halted = True
            return "HALT", trace
        if pos == len(steps):
            for extra in cfg.get("tap_before_reset", []):
                board.roles[extra]["tapped"] = True
    return "bad", trace


def case_cards(spec, case):
    cards = case.get("deck", spec["deck"])
    attacks = case.get("attack_cards")
    if attacks is not None:
        if not isinstance(attacks, list) or any(c is not None and c not in ("W", "L") for c in attacks):
            raise ValueError("attack_cards は W/L/null の配列にする")
        if [c for c in attacks if c is not None] != cards:
            raise ValueError("attack_cards の札消費順が deck と一致しない")
    return cards, attacks


def check_phase(spec, name):
    cfg = spec["program"]
    cases = cfg.get("cases", [])
    check_pairs = name == "attack_pairs"
    if check_pairs:
        if type(spec.get("must_attack_creature", False)) is not bool:
            raise ValueError("must_attack_creature は真偽値にする")
        if not cases or any(type(c.get("cycles", 1)) is not int or c.get("cycles", 1) < 1 for c in cases):
            raise ValueError("attack_pairs は cases と正の周期数が必要")
        for r in spec["roles"]:
            if type(r.get("can_attack_player", True)) is not bool:
                raise ValueError(f"{r['name']}.can_attack_player は真偽値にする")
    count = 0
    for case in cases:
        overrides = case.get("base", {})
        role_names = {r["name"] for r in spec["roles"]}
        if not isinstance(overrides, dict) or any(
            name not in role_names or type(value) is not int for name, value in overrides.items()
        ):
            raise ValueError("case.base は既存の役名と整数の組にする")
        roles = copy.deepcopy(spec["roles"])
        for role in roles:
            if role["name"] in overrides:
                role["base"] = overrides[role["name"]]
        board_type = transfer_board(cfg) if cfg.get("deck_model") == "doubled_transfer" else Board
        board = board_type(roles, spec["effects"], case.get("self_counts", True), shields=spec.get("shields"),
                      must_attack_creature=spec.get("must_attack_creature", False))
        register = case.get("register") if name == "register" else None
        if name == "register":
            if not isinstance(register, dict) or register.get("role") not in board.roles or \
                    type(register.get("zero_power")) is not int or type(register.get("step")) is not int or \
                    register["step"] == 0 or not isinstance(register.get("values"), list) or \
                    len(register["values"]) != case.get("cycles", 1) or \
                    any(type(value) is not int or value < 0 for value in register["values"]) or \
                    ("initial" in register and (type(register["initial"]) is not int or register["initial"] < 0)):
                raise ValueError("case.register は role, zero_power, step, cycles 個の values が必要")
            if "initial" in register and board.power(board.roles[register["role"]]) != \
                    register["zero_power"] + register["step"] * register["initial"]:
                return result(name, False, count + 1, {"case": case, "cycle": 0,
                                                       "actual": board.power(board.roles[register["role"]]),
                                                       "expected": register["zero_power"] + register["step"] * register["initial"]})
        start_t = board.tapped()
        for cycle in range(case.get("cycles", 1)):
            cards, attack_cards = case_cards(spec, case)
            try:
                if cfg.get("board_reads"):
                    if cycle == 0:
                        board.connect(spec, case["offset"])
                    outcome, trace = board.play_cycle(check_pairs)
                else:
                    outcome, trace = phase_cycle(board, cfg, cards, attack_cards, check_pairs=check_pairs)
            except ValueError as exc:
                if board_type is Board:
                    raise
                return result(name, False, count + 1, {"case": case, "reason": str(exc)})
            count += 1
            expected = case.get("expected", "ok")
            failure = None
            if outcome == "bad" and trace[-1].get("error"):
                failure = trace[-1]["error"]
            elif check_pairs:
                if outcome == "bad":
                    failure = "攻撃列が完了しない"
                elif outcome != expected:
                    failure = "停止の結果が違う"
                elif outcome == "ok" or board.halted:
                    # リセット後の次の入口と、停止役の勝利直後も点検する。
                    end = phase_snapshot(board, None, True)
                    total = len(end["attack_pairs"])
                    if total != (0 if board.halted else 1):
                        trace.append(end)
                        failure = f"{'停止' if board.halted else '周期'}後の攻撃候補が{total}組ある"
            elif name == "openers" and outcome == "bad":
                failure = trace[-1].get("error", "開門数が1でない")
            elif name == "openers" and outcome == "ok" and len(board.openers()) != 1:
                failure = "周期後の開門数が1でない"
            elif name == "cycle" and outcome == "ok" and board.tapped() != start_t:
                failure = "周期のタップ数が戻らない"
            elif name == "halt" and (outcome != expected or (outcome == "HALT" and board.openers())):
                failure = "停止の結果が違う"
            elif name == "register" and board.power(board.roles[register["role"]]) != \
                    register["zero_power"] + register["step"] * register["values"][cycle]:
                failure = "レジスタの値が違う"
            elif name == "register" and outcome == "bad":
                failure = "攻撃列が完了しない"
            if failure:
                if check_pairs:
                    return result(name, False, count, {"case": case, "cycle": cycle+1, "reason": failure,
                                                       "outcome": outcome, "board": trace[-1], "trace": trace})
                bad = next((x for x in trace if len(x["openers"]) != 1), trace[-1])
                after = {"t": board.tapped(), "openers": board.openers(), "roles": {k: {"power": board.power(v), "tapped": v["tapped"], "alive": v["alive"]} for k, v in board.roles.items()}}
                detail = {"case": case, "cycle": cycle+1, "reason": failure, "outcome": outcome, "board": after if outcome == "ok" else bad, "trace": trace}
                if name == "register":
                    detail.update({"actual": board.power(board.roles[register["role"]]),
                                   "expected": register["zero_power"] + register["step"] * register["values"][cycle]})
                return result(name, False, count, detail)
            if outcome != "ok":
                break
    return result(name, True, count)


def cycle_plan(cfg):
    instructions = cfg.get("instructions")
    plan = cfg.get("cycle_cases")
    cases = cfg.get("cases", [])
    if (not isinstance(instructions, list) or not instructions or
            not isinstance(plan, list) or len(plan) != len(instructions)):
        raise ValueError("multi_cycle には instructions と同じ長さの cycle_cases が必要")
    for pc, (ins, entry) in enumerate(zip(instructions, plan)):
        if not isinstance(ins, list) or not ins or len(ins) != {"INC": 3, "DEC": 4, "HALT": 1}.get(ins[0]):
            raise ValueError(f"命令 {pc} の形式が違う")
        if ins[0] != "HALT" and (type(ins[1]) is not int or ins[1] not in (0, 1) or
                any(type(i) is not int or not 0 <= i < len(plan) for i in ins[2:])):
            raise ValueError(f"命令 {pc} のレジスタか飛び先が不正")
        if isinstance(entry, dict):
            if ins[0] != "DEC" or set(entry) != {"positive", "zero"}:
                raise ValueError("DEC の分岐には positive と zero が必要")
            indices = entry.values()
        else:
            indices = [entry]
        if any(type(i) is not int or not 0 <= i < len(cases) for i in indices):
            raise ValueError(f"cycle_cases[{pc}] の case 番号が不正")
    return plan


def boundary_diff(board, reference, registers, values, halt_power):
    expected = {r["role"]: r["zero_power"] + r["step"] * n for r, n in zip(registers, values)}
    diff = {}
    for name, role in board.roles.items():
        ref = reference.roles[name]
        power = expected.get(name, halt_power.get(name, reference.power(ref)))
        actual = {"power": board.power(role), "tapped": role["tapped"], "alive": role["alive"]}
        wanted = {"power": power, "tapped": ref["tapped"], "alive": name in expected or ref["alive"]}
        if actual != wanted:
            diff[name] = {"expected": wanted, "actual": actual}
    return diff


def check_multi_cycle(spec):
    cfg = spec["program"]
    if cfg.get("board_reads"):
        return check_reading_board(spec, "multi_cycle")
    if cfg.get("deck_model") == "doubled_transfer":
        return check_doubled_transfer(spec, "multi_cycle")
    plan = cycle_plan(cfg)
    registers = cfg.get("registers")
    names = {r["name"] for r in spec["roles"]}
    if (not isinstance(registers, list) or len(registers) != 2 or
            any(not isinstance(r, dict) or r.get("role") not in names or
                type(r.get("zero_power")) is not int or type(r.get("step")) is not int or
                not r["step"] for r in registers) or registers[0]["role"] == registers[1]["role"]):
        raise ValueError("registers は別々の2役に role, zero_power, 0 以外の step を指定する")
    inputs = cfg.get("inputs", [[0, 0]])
    limit = cfg.get("limit", 500)
    if (type(limit) is not int or limit < 1 or not isinstance(inputs, list) or not inputs or
            any(not isinstance(v, list) or len(v) != 2 or
                any(type(n) is not int or n < 0 for n in v) for v in inputs)):
        raise ValueError("inputs は非負整数の対の配列、limit は正の整数にする")
    halt_taps = cfg.get("halt_taps", {cfg["halt_role"]: True})
    halt_power = cfg.get("halt_power", {})
    if (not isinstance(halt_taps, dict) or not isinstance(halt_power, dict) or
            any(k not in names or type(v) is not bool for k, v in halt_taps.items()) or
            any(k not in names or type(v) is not int for k, v in halt_power.items()) or
            any(r["role"] in halt_power for r in registers)):
        raise ValueError("halt_taps は役ごとの真偽値、halt_power はレジスタ以外の役ごとの整数にする")
    count = 0
    for values in inputs:
        regs = list(values)
        pc = 0
        # roles は両レジスタがゼロの盤面。入力を載せるのは最初の一度だけ。
        roles = copy.deepcopy(spec["roles"])
        by_name = {r["name"]: r for r in roles}
        for reg, n in zip(registers, regs):
            role = by_name[reg["role"]]
            role["base"] = role.get("base", 0) + reg["step"] * n
        board = Board(roles, spec["effects"], cfg.get("self_counts", True), shields=spec.get("shields"))
        reference = copy.deepcopy(board)
        diff = boundary_diff(board, reference, registers, regs, {})
        if diff:
            return result("multi_cycle", False, count, {"input": values, "cycle": 0, "diff": diff})
        for cycle in range(1, limit + 1):
            ins = cfg["instructions"][pc]
            index = plan[pc]
            if isinstance(index, dict):
                index = index["positive" if regs[ins[1]] else "zero"]
            # case の base や register.values で実盤面や正解を上書きしない。
            cards, attacks = case_cards(spec, cfg["cases"][index])
            outcome, trace = phase_cycle(board, cfg, cards, attacks)
            count += 1
            next_pc = machine_step(ins, regs)
            halt = next_pc is None
            if halt:
                for name, tapped in halt_taps.items():
                    reference.roles[name]["tapped"] = tapped
            diff = boundary_diff(board, reference, registers, regs, halt_power if halt else {})
            expected = "HALT" if halt else "ok"
            used = len(trace) - (outcome == "ok")
            failure = None
            if outcome != expected:
                failure = trace[-1].get("error", "周期の結果が違う")
            elif used != len(cards if attacks is None else attacks):
                failure = "攻撃列が余った"
            elif diff:
                failure = "周期末の盤面が違う"
            elif not halt and len(board.openers()) != 1:
                failure = "周期後の開門数が1でない"
            if failure:
                return result("multi_cycle", False, count, {
                    "input": values, "cycle": cycle, "pc": pc, "instruction": ins, "case": index,
                    "reason": failure, "expected": expected, "outcome": outcome,
                    "registers": regs, "diff": diff, "trace": trace})
            if halt:
                break
            pc = next_pc
    return result("multi_cycle", True, count)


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


def check_reading_board(spec, name):
    cfg = spec["program"]
    program = cfg["instructions"]
    compiled = cfg.get("compiled", False)
    if compiled:
        check_catalog(spec)
    if not compiled and program != [["DEC", 0, 1, 2], ["INC", 1, 0], ["HALT"]]:
        raise ValueError("二重ジャッジは転送専用")
    ranges = range(cfg["r0_range"]), range(cfg["r1_range"])
    if not all(ranges):
        raise ValueError("入力範囲が空")
    for count, values in enumerate(itertools.product(*ranges), 1):
        board = ReadingBoard(spec["roles"], spec["effects"], shields=spec["shields"],
                             must_attack_creature=spec["must_attack_creature"])
        try:
            board.connect(spec)
            reference = copy.deepcopy(board)
            for j, v in enumerate(values):
                board.roles[f"R{j}"]["base"] += 8000 * v
            expected = list(values)
            pc = 0
            total = 0
            for cycle in range(cfg.get("deck_limit", 1000)):
                # 先に盤面だけを進める。以下の位置と機械の値は照合専用。
                outcome, _ = board.play_cycle(None)
                if cycle % 2 == 0:
                    ins = program[pc]
                    halt = ins[0] == "HALT"
                    if not halt:
                        regs = [2 * x + 1 for x in expected]
                        zero = ins[0] == "DEC" and expected[ins[1]] == 0
                        if ins[0] == "DEC":
                            regs[ins[1]] -= 2
                        pc = machine_step(ins, expected)
                        # 正枝と隣のINCをまとめる場合も機械側は1命令ずつ実行する。
                        if (cfg.get("merge", not compiled) and ins[0] == "DEC" and not zero
                                and program[pc][:2] == ["INC", 1 - ins[1]]):
                            pc = machine_step(program[pc], expected)
                        total += 5 if zero else 7
                else:
                    regs = [2 * x for x in expected]
                    total += 7
                if halt:
                    regs = [2 * x for x in expected]
                    reference.roles["K_halt"].update(tapped=True, mods=12000)
                    total += 3
                    if outcome != "HALT" or board.attack_pairs():
                        raise ValueError("停止時の攻撃候補が残る")
                elif outcome != "ok" or board.attack_pairs() != [["K_halt", "B_test"]]:
                    raise ValueError("次の入口がKだけにならない")
                if name == "deck":
                    if not compiled and len(board.a) != 14:
                        raise ValueError("転送専用の山札は14枚")
                    if board.reads != total:
                        raise ValueError(f"累計{total}回を期待。実際は{board.reads}回")
                else:
                    diff = boundary_diff(board, reference, cfg["registers"], regs, {})
                    if diff:
                        raise ValueError(f"周期末の盤面が違う {diff}")
                if halt:
                    break
            else:
                raise ValueError("deck_limit までに停止しない")
        except ValueError as exc:
            return result(name, False, count, {"input": values, "reads": board.reads, "reason": str(exc)})
    return result(name, True, count)


def transfer_board(cfg):
    if cfg.get("board_reads"):
        return ReadingBoard
    if cfg.get("encoding") == "split":
        return SplitBoard
    return RevivalBoard if cfg.get("revive_halt") else PositiveBoard


def check_doubled_transfer(spec, name):
    cfg = spec["program"]
    split = cfg.get("encoding") == "split"
    program = cfg["instructions"]
    if program != [["DEC", 0, 1, 2], ["INC", 1, 0], ["HALT"]]:
        raise ValueError("2倍転送は DEC R0 → INC R1 → 先頭、ゼロで停止の専用配置")
    ranges = range(cfg["r0_range"]), range(cfg["r1_range"])
    if not all(ranges) or set(spec["deck"]) != {"W", "L"}:
        raise ValueError("正の入力範囲と W/L の山札が必要")
    for count, values in enumerate(itertools.product(*ranges), 1):
        deck = Deck(spec["deck"])
        deck.after_marker(0)
        expected = list(values)
        regs = [2 * v for v in values]
        board = None
        pc = 0
        try:
            if name == "multi_cycle":
                board = transfer_board(cfg)(spec["roles"], spec["effects"], shields=spec["shields"],
                                      must_attack_creature=spec["must_attack_creature"])
                allies = [r for r in board.roles.values() if r["side"] == "A"]
                mates = sum("ドリームメイト" in r.get("races", []) for r in allies)
                judges = ["K_halt", "R0", "R1"]
                if cfg.get("fixed_defender"):
                    judges.append("P")
                    if split:
                        board.check_defenders()
                    elif [r["name"] for r in board.roles.values() if r["side"] == "B"] != ["B_test"]:
                        raise ValueError("固定守備は B_test だけを置く")
                expected_mates = 3 if cfg.get("revive_halt") else 2
                if mates != expected_mates or any(
                        board.roles[n]["on_win_card"] != 4000 * (mates if n == "K_halt" else 2)
                        for n in judges):
                    raise ValueError("ドリームメイト2体の加算と違う")
                for race, actor in (("チーム切札", None), ("セイント・ヘッド", "Z0")):
                    targets = {r["name"] for r in allies if race in r.get("races", [])}
                    groups = [set(e["targets"]) for e in spec["effects"] if e["type"] == "untap"
                              and e.get("trigger") == "attack" and e.get("actor") == actor]
                    if cfg.get("revive_halt") and actor is None and not targets and not groups:
                        continue
                    if groups != [targets]:
                        raise ValueError(f"{race} の一括起床対象が違う")
                for j in (0, 1):
                    board.roles[f"R{j}"]["base"] += 4000 * regs[j]
                reference = copy.deepcopy(board)

            def hit(actor, target, card, win):
                if board is None:
                    return
                pairs = board.attack_pairs()
                if pairs != [[actor, target]]:
                    raise ValueError(f"{actor} → {target} を期待、候補 {pairs}")
                if board.attack(actor, card) != win:
                    raise ValueError(f"{actor} → {target} の勝敗が違う")

            # 正なら DEC と INC をまとめ、ゼロなら R1 の W,L で現状を保つ。
            for step in range(cfg.get("deck_limit", 1000)):
                pc = machine_step(program[pc], expected)
                if pc is None:
                    if deck.judge() != "W" or deck.last != (8 if split else 5):
                        raise ValueError("停止札の位置が違う")
                    hit("K_halt", "B_test", "W", True)
                    if split:
                        if deck.judge() != "L":
                            raise ValueError("停止後のPがLを読まない")
                        hit("P", "B_test", "L", False)
                    if board and cfg.get("revive_halt"):
                        # 停止時だけKが寝たままなので、マスクの分も参照盤面で再計算する。
                        reference.roles["K_halt"]["tapped"] = True
                        reference.roles["K_halt"]["mods"] = 12000
                    if board and (board.attack_pairs() or boundary_diff(
                            board, reference, cfg["registers"], regs, {} if cfg.get("revive_halt") else {"K_halt": 10500})):
                        raise ValueError("停止後の攻撃候補または盤面が違う")
                    break
                transfer = pc == 1
                if transfer:
                    pc = machine_step(program[pc], expected)
                for turn in (0, 1):
                    if deck.judge() != "L":
                        raise ValueError("周期入口が L でない")
                    hit("K_halt", "B_test", "L", False)
                    for j in (0, 1):
                        actor = f"R{j}"
                        card = deck.judge()
                        if card == "W":
                            regs[j] += 2
                        if split:
                            regs[j] -= 1
                        positive = regs[j] >= 0 if split else regs[j] > 0
                        hit(actor, "B_test", card, positive)
                        if positive:
                            if deck.judge() != "L":
                                raise ValueError("減算札が L でない")
                            if cfg.get("fixed_defender"):
                                # 正の枝の札は共通役が読む。減算は盤面の効果だけに任せる。
                                hit("P", "B_test", "L", False)
                            else:
                                hit(actor, "B_sub", "L", False)
                            if not split:
                                regs[j] -= 1
                        until_l(deck)
                        marker = (2, 0) if transfer else ((7, 10), (6, 4))[turn]
                        if split and not transfer:
                            marker = ((7, 5), (3, 7))[turn]
                        if scan(deck) != (6500, 1) or deck.last != marker[j]:
                            raise ValueError(f"走査の出口が違う（期待 {marker[j]}）")
                        hit(f"Z{j}", "B_test", None, False)
                    if board:
                        diff = boundary_diff(board, reference, cfg["registers"], regs, {})
                        if diff:
                            raise ValueError(f"周期末の盤面が違う {diff}")
                if regs != [2 * v for v in expected]:
                    raise ValueError("元の機械の値の2倍と一致しない")
            else:
                raise ValueError("deck_limit までに停止しない")
        except ValueError as exc:
            return result(name, False, count, {"input": values, "marker": deck.last,
                                               "regs": regs, "reason": str(exc)})
    return result(name, True, count)


def check_copies(spec):
    cards = [c if isinstance(c, str) else c["name"] for c in spec["deck"]]
    cards += [c for r in spec["roles"] for c in r.get("attached", [])]
    if spec["program"].get("board_reads"):
        cards += spec["opponent_deck"]
        bad = {k: v for k, v in Counter(cards).items() if v > 4}
        return result("copies", not bad, len(cards), {"counts": bad, "limit": 4} if bad else None)
    limit = spec.get("copy_limit", 4)
    counts = Counter(cards)
    exempt = set(spec.get("copy_exempt", []))
    bad = {k: v for k, v in counts.items() if k not in exempt and v > limit}
    return result("copies", not bad, len(cards), {"counts": bad, "limit": limit} if bad else None)


def verify(spec):
    if spec.get("model") == "evolved_rows":
        from verify_rows import verify_rows
        return verify_rows(spec)
    results = []
    for name in spec["checks"]:
        if name == "machine":
            results.append(check_machine(spec))
        elif name == "multi_cycle":
            results.append(check_multi_cycle(spec))
        elif name == "deck":
            results.append(check_deck(spec))
        elif name == "copies":
            results.append(check_copies(spec))
        else:
            results.append(check_phase(spec, name))
    unconfirmed = [e.get("name", f"effects[{i}]") for i, e in enumerate(spec["effects"]) if e["source"] == "未確認"]
    if any(isinstance(c, str) and c in {"W", "L"} for c in spec["deck"]):
        unconfirmed.append("W/L に割り当てる実カード名と枚数")
    return {"name": spec.get("name", "設計"), "checks": results, "unconfirmed": unconfirmed,
            "ok": all(r["ok"] for r in results)}


def main():
    # Windows の端末(cp932)でも日本語が化けないように(雫 12/12)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="JSON 盤面を有限範囲で検証する")
    ap.add_argument("design", type=Path)
    ap.add_argument("--json", action="store_true", help="JSON だけを出す")
    args = ap.parse_args()
    try:
        report = verify(load_design(args.design))
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        ap.error(str(exc))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(report["name"])
        for r in report["checks"]:
            print(f"{'成立' if r['ok'] else '反例'} {r['check']} ({r['cases']}件)")
            if not r["ok"]:
                ex = r["counterexample"]
                brief = {k: v for k, v in ex.items() if k != "trace"}
                print(json.dumps(brief, ensure_ascii=False))
                if "trace" in ex:
                    steps = [f"{i+1}:{x['card'] or '終点'}:{'/'.join(x['openers']) or 'なし'}:t={x['t']}" for i, x in enumerate(ex["trace"])]
                    print("手順 " + " → ".join(steps))
        print("未確認: " + (", ".join(report["unconfirmed"]) if report["unconfirmed"] else "なし"))
    raise SystemExit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
