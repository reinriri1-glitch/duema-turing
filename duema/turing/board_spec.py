"""盤面の読み込み。各効果の出典と、山札のカード名・コストを照合する。"""
import json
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
