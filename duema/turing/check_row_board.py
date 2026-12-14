"""循環山札の1周期を既存の ReadingBoard と照合する。"""
import copy
from itertools import product
from pathlib import Path

from board_spec import load_design
from board_state import boundary_diff
from reading_board import ReadingBoard


class RepeatedBoard(ReadingBoard):
    def power(self, r):
        value = super().power(r)
        if r["name"] in ("A_wappam", "B_test", "Moon0", "Moon1"):
            value += 2000*sum(e["type"] == "moon" and e["provider"] != r["name"]
                              and self.roles[e["provider"]]["alive"] for e in self.effects)
        return value

    def connect_repeat(self, spec, p):
        # 既存の設計と効果検査を通した後、この派生模型だけ変更する。
        super().connect(spec)
        if p < 1:
            raise ValueError("P 件数が正でない")
        self.repeat = p
        for r in ("R0", "R1"):
            low, high = self.roles[r]["window"]
            if [low, high] != [2000, 999999]:
                raise ValueError("ノーブルの模型が変わった")
            self.roles[r]["window"] = [low, float("inf")]

    def attack_triggers(self, name, target, card):
        if name == "P":
            # 同じ強制ジャッジのみで相手手札は空。全順とも同じ平行移動。
            self.reads += self.repeat
            return
        super().attack_triggers(name, target, card)


def make_board(p, *, evolved=False, board_type=RepeatedBoard):
    spec = load_design(Path(__file__).parent / "designs/kirame_board.json")
    if evolved:
        # 進化でダイナモ種族を消す派生盤面。能力付与そのものは別に検査。
        roles = {r["name"]: r for r in spec["roles"]}
        spec["shields"] = 0
        roles["A_sa"]["light"] = True
        roles["B_jari"].update(base=10000, cost=2, races=["グレートメカオー", "ダイナモ"])
        roles["B_jari"]["attached"][-1] = "パトファール-P4"
        roles["P"].update(base=-6500, races=["ジョーカーズ", "レクスターズ"])
        roles["Z0"]["base"] = -7500
        roles["Z1"]["base"] = -7000
        spec["roles"].remove(roles["A_petro"])
        # 旧案の未確認5件は実行効果を持たない注記。新案の根拠は証明.md §§1〜3。
        spec["effects"] = [e for e in spec["effects"] if e.get("provider") != "A_petro"
                           and e["source"] != "未確認"]
        for e in spec["effects"]:
            if e["type"] == "protect" and "B_jari" in e.get("targets", []):
                e["targets"].remove("B_jari")
            if "A_petro" in e.get("targets", []):
                e["targets"].remove("A_petro")
                e["targets"].extend(["Moon0", "Moon1"])
        spec["effects"].append(dict(name="パトファール-P4", type="protect", targets=["B_jari"],
            field="protected", value=True, source="https://dm.takaratomy.co.jp/card/detail/?id=dm23rp3-046"))
        for name in ("Moon0", "Moon1"):
            spec["roles"].append(dict(name=name, side="A", base=3000, tapped=True,
                                      races=["ゴースト"], attached=["呪いの影シャドウ・ムーン"]))
            spec["effects"].append(dict(type="moon", provider=name,
                source="https://dm.takaratomy.co.jp/card/detail/?id=dm04-046"))
        for r in ("R0", "Z0", "R1", "Z1"):
            roles[r]["races"] = ["メタリカ"]
            if r.endswith("1"):
                roles[r]["races"] += ["セイント・ヘッド", "ドリームメイト"]
    base = board_type(spec["roles"], spec["effects"], shields=spec["shields"],
                         must_attack_creature=spec["must_attack_creature"])
    base.connect_repeat(spec, p)
    return base, spec


def check_local(p, *, evolved=False):
    base, spec = make_board(p, evolved=evolved)
    # 負の作業値からの復帰、境界、正、大きな正。
    cases = [(-1, 1)] + list(product((0, 1, 10**9), (-1, 1)))
    count = 0
    for x, y in product(cases, repeat=2):
        for halt in (False, True):
            board = copy.deepcopy(base)
            ref = copy.deepcopy(base)
            pos = 1
            # p 枚を物理的に並べず、参照する添字だけに勝敗を設定。
            wanted = {0: "W" if halt else "L"}
            values = []
            for r, (n, delta) in enumerate((x, y)):
                board.roles[f"R{r}"]["mods"] = 4000*n
                wanted[pos] = "W" if delta > 0 else "L"
                pos += 1 + p * (n+delta >= 0)
                values.append(n if halt else n+delta)
            board.read = lambda: read_at(board, wanted)
            outcome, _ = board.play_cycle()
            if halt:
                ref.roles["K_halt"].update(tapped=True, mods=12000)
            diff = boundary_diff(board, ref, spec["program"]["registers"], values, {})
            if (diff or outcome != ("HALT" if halt else "ok")
                    or board.reads != (p+1 if halt else pos)
                    or board.attack_pairs() != ([] if halt else [["K_halt", "B_test"]])):
                raise AssertionError((x, y, halt, outcome, board.reads, diff))
            count += 1
    return count


def read_at(board, wanted):
    result = wanted[board.reads]
    board.reads += 1
    return result


if __name__ == "__main__":
    from minsky_machine import EX1_PROG
    from row_tape import arithmetic, compile_rows, Wheel
    net = arithmetic(EX1_PROG)
    tape = compile_rows(net)
    print(f"山札 {len(tape.deck)} 枚、P {tape.p} 件、局所 {check_local(tape.p)} 件一致")
    for y in range(2):
        w = Wheel(tape, 3**y+1, 1, tape.index(tape.waiting[net.start]))
        for n in range(2_000_000):
            w.cycle()
            if w.halted:
                break
        if not w.halted or w.regs != [2*(2*5**y+1), 2]:
            raise AssertionError(w.regs)
        print(f"(0,{y}) → (1,0) 停止、{n+1}周期、作業値 {w.regs}")
