"""進化案の有限検査。計算に使う情報は準備時の値と2本の循環山札だけ。"""
from collections import Counter
from copy import deepcopy

import setup_zones
from board_state import boundary_diff, result
from check_row_board import check_local, make_board
from evolve_setup import enemy
from minsky_machine import machine_step, validate
from row_tape import Wheel, arithmetic, compile_rows
from setup_zones import Zones


def validate_rows(spec):
    validate(spec["program"])
    if not isinstance(spec["runs"], list) or not spec["runs"]:
        raise ValueError("実行例が必要")
    for run in spec["runs"]:
        if type(run["limit"]) is not int or run["limit"] < 1:
            raise ValueError("正の周期上限が必要")
        for field in ("input", "output"):
            pair = run[field]
            if not isinstance(pair, list) or len(pair) != 2 or any(
                    type(n) is not int or n < 0 for n in pair):
                raise ValueError("入出力は非負整数の対に限る")


def physical(word, stock):
    order = word.replace("W", "C", 1).replace("W", "R", 1).replace("L", "E", 1)
    if Counter(order) != stock:
        raise ValueError("交換した札と指定順が不一致")
    return order.encode().translate(bytes.maketrans(b"CRWEL", bytes([3, 9, 4, 2, 1])))


def require(label, actual, expected):
    if actual != expected or type(actual) is not type(expected):
        raise ValueError(f"{label} が不一致（実際 {actual!r}、期待 {expected!r}）")


def check_zones(z, b, word):
    # 証明 §1。全交換後、手札の固定分は27枚。残りは補充で墓地に送ったW。
    hand = setup_zones.cards("V V H H food aga maria ham bra Solar Rev Lev Love T U G Angel "
                             "Lost IG pat BI Tap B Gift rugi Down Sonic")
    hand["W"] = len(word) - hand.total()
    deck = Counter(C=1, E=1, R=1, W=word.count("W")-2, L=word.count("L")-1)
    field = setup_zones.cards("A Noble Shark J J J J Ren Ren Ren Ren Rin Chiki Mask Mask Mask "
                              "Sa Moon Moon Wap Ksr bear")
    mana = setup_zones.cards("I I S N N N N")
    packs = Counter(W=hand["W"]+deck["W"], L=deck["L"])
    for zone, expected in dict(field=field, mana=mana, grave=Counter(F=1), shields=Counter(),
                               hand=hand, deck=deck, packs=packs).items():
        require("A."+zone, getattr(z, zone), expected)
    require("A.元の60枚", z.start, field+mana+Counter(F=1, C=1, E=1, R=1)+(hand-packs))
    require("A.保存", z.total(), z.start+packs)

    grave = setup_zones.cards("BI B B J J tag tag star")
    grave.update({name: 4 for name in "WLabcde"})
    field, deck = Counter(J=1, giran=1), Counter(Assembler=2)
    for zone, expected in dict(field=field, deck=deck, grave=grave, hand=Counter(),
                               mana=Counter(), shields=Counter(), start=field+deck+grave).items():
        require("B."+zone, b[zone], expected)


def check_decks(board, word):
    # 勝敗だけでは同じ側の札の入れ替えや、停止まで読まない位置の変異を見逃す。
    costs = bytearray(word, "ascii")
    first = word.index("W")
    second = word.index("W", first+1)
    loss = word.index("L")
    costs = costs.replace(b"W", b"\x04").replace(b"L", b"\x01")
    costs[first], costs[second], costs[loss] = 3, 9, 2
    if board.a != costs:
        raise ValueError("A.山札の長さ・順序・コストが不一致")
    require("B.山札", board.b, [3, 3])


# 証明 §2 の各役。attached は旧盤面由来の能力・装備の表示で、現物の枚数とは別。
# P のジャッジ2件の表示は connect_repeat で p 件に置き換えて実行する。
ROLES = {
    "K_halt": (5000, ["ドリームメイト"], ["夜ふかしベアっち"]),
    "R0": (9000, ["メタリカ"], ["夜ふかしベアっち", "冥幽のU ブライゼジェネレイド",
                            "登場！ハムカツマン", "光器 パーフェクト・マリア"]),
    "R1": (9000, ["メタリカ", "セイント・ヘッド", "ドリームメイト"],
           ["夜ふかしベアっち", "登場！ハムカツマン", "光器 パーフェクト・マリア"]),
    "Z0": (-7500, ["メタリカ"], ["パワード・マスク", "霊騎アガジム", "冥幽のU ブライゼジェネレイド"]),
    "Z1": (-7000, ["メタリカ", "セイント・ヘッド", "ドリームメイト"],
           ["パワード・マスク", "龍装医 ルギヌス / 地獄のゴッド・ハンド"]),
    "P": (-6500, ["ジョーカーズ", "レクスターズ"],
          ["粉砕の影ブチクダキ・フード"]*2 + ["絶斗龍 チキチキ・モモキング", "パワード・マスク"]),
    "Moon0": (3000, ["ゴースト"], ["呪いの影シャドウ・ムーン"]),
    "Moon1": (3000, ["ゴースト"], ["呪いの影シャドウ・ムーン"]),
    "A_sa": (5000, [], ["次世代龍覇 グラッサ＆タレット", "ノーブル・エンフォーサー",
                        "ユニバーサル・鮫・アンド・シー", "ダウンフォース・サーキュラー"]),
    "A_kaiser": (6000, ["レッド・コマンド・ドラゴン", "ハンター"], ["レッツ・ハンティング・カイザー"]),
    "A_wappam": (4000, [], ["凶鬼84号 ワッパム"]),
    "B_test": (2000, ["ダーク・ナイトメア", "革命軍"], ["暗黒鎧 ギラン"]),
    "B_jari": (10000, ["グレートメカオー", "ダイナモ"],
               ["ジャリ ＜デスマ.Star＞", "歓楽のタギャースツ", "パトファール-P4"]),
}


def check_board(board, spec, p):
    for key, value in dict(shields=0, reads=0, repeat=p, halted=False, self_counts=True,
                           must_attack_creature=True).items():
        require(key, getattr(board, key), value)
    require("B手札", spec["opponent_hand"], [])
    require("ルギヌスの初期候補", [e["initial_graveyard"] for e in board.effects
                                  if e["type"] == "revive"], [[]])
    require("役の集合", set(board.roles), set(ROLES))
    for name, (base, races, attached) in ROLES.items():
        side = "B" if name.startswith("B_") else "A"
        expected = dict(name=name, side=side, base=base, races=races, attached=attached,
                        mods=0, alive=True, tapped=name not in ("K_halt", "B_jari"),
                        protected=name not in ("K_halt", "B_test"))
        if side == "A":
            expected["window"] = [2000, float("inf") if name in ("R0", "R1") else 999999]
        if name in ("R0", "R1", "Z0", "Z1", "A_sa", "B_jari"):
            expected["light"] = True
        if name in ("K_halt", "R0", "R1", "Z0", "Z1", "P"):
            expected["target"] = "B_test"
        if name in ("Z0", "Z1", "P"):
            expected["per_tap"] = 1000
        if name in ("K_halt", "R0", "R1"):
            expected["on_win_card"] = 12000 if name == "K_halt" else 8000
        if name in ("K_halt", "B_test", "B_jari"):
            expected["cost"] = dict(K_halt=6, B_test=3, B_jari=2)[name]
        role = board.roles[name]
        require(name+"の項目", set(role), set(expected))
        for key, value in expected.items():
            require(name+"."+key, role[key], value)
    require("初手", board.attack_pairs(), [["K_halt", "B_test"]])
    jari = enemy()
    require("J3の能力", jari.abilities, Counter(jari=1, priority=1, dynamo=3))
    require("J3の種族", jari.race, {"D"})
    require("J3のタップ", jari.tapped, False)
    require("J3のパワー", jari.power, 10000)
    for name, power in dict(A_wappam=8000, Moon0=5000, Moon1=5000, B_test=6000,
                            B_jari=10000, Z0=3500, Z1=4000, P=4500).items():
        require(name+"の初期パワー", board.power(board.roles[name]), power)


def decode(z):
    if z[1] != 2 or z[0] < 4 or z[0] % 2:
        raise ValueError(f"命令境界が不正 {z}")
    n = z[0]//2 - 1
    powers = []
    for d in (2, 3, 5):
        e = 0
        while n % d == 0:
            n //= d
            e += 1
        powers.append(e)
    if n != 1:
        raise ValueError("命令境界に作業用素因数が残った")
    return powers[:2]


def history_edges(program):
    """転送網に頼らず、命令グラフから各枝の流入本数と枝番号を求める。"""
    counts = [0] * len(program)
    counts[0] = 1  # 初期入口が命令0の第0枝
    numbers = {}
    # 到達不能な命令も含め、同じ行き先の正枝とゼロ枝も別々に数える。
    for pc, ins in enumerate(program):
        for branch, dest in enumerate(ins[2:]):
            numbers[pc, branch] = counts[dest]
            counts[dest] += 1
    return counts, numbers


def run_case(net, tape, program, run):
    x, y = run["input"]
    offset = tape.index(tape.waiting[net.start])
    word = tape.deck[offset:] + tape.deck[:offset]
    zones = Zones()
    units = zones.build(tape.p, x, y)
    zones.exchange(word)
    b = setup_zones.opponent_zones()
    check_zones(zones, b, word)
    deck = physical(word, zones.deck)
    p = units["P"].abilities["food"]
    if p != tape.p:
        raise ValueError("P の付与件数が不一致")
    base, spec = make_board(p, evolved=True)
    check_board(base, spec, p)
    base.a = deck
    base.b = [spec["catalog"]["アセンブラ"]["cost"]] * b["deck"]["Assembler"]
    check_decks(base, word)
    grants = dict(R0="bear ham maria bra", R1="bear ham maria", Z0="aga bra", Z1="rugi", P="pat")
    require("進化後の役", set(units), set(grants))
    z = []
    for name, u in units.items():
        role = base.roles[name]
        expected = Counter(grants[name].split())
        if name == "P":
            expected["food"] = p
        expected["dynamo"] = expected.total()
        require(name+"の付与", u.abilities, expected)
        race = {"rex"} if name == "P" else {"metallica"}
        if name in ("R1", "Z1"):
            race.update(("mate", "saint"))
        require(name+"の種族", u.race, race)
        require(name+"のタップ", u.tapped, True)
        if name.startswith("R"):
            value, rem = divmod(u.power-role["base"], 4000)
            if rem:
                raise ValueError("レジスタの刻みが不正")
            z.append((name, value))
        elif u.power != role["base"]:
            raise ValueError(f"{name}のパワーが不一致")
    z = [v for _, v in sorted(z)]
    require("初期レジスタ", z, [2*(2**x*3**y+1), 2])
    wheel = Wheel(tape, 2**x*3**y+1, 1, offset)
    labels = {tape.index(row): pc for pc, head in net.labels.items()
              if (row := tape.waiting.get(head)) is not None}
    counts, numbers = history_edges(program)
    pc, regs, history = 0, [x, y], 0
    cache = {}
    pos, size = 0, len(deck)
    for cycle in range(run["limit"]):
        if wheel.pos != (pos+offset) % size or wheel.regs != z:
            raise ValueError(f"{cycle}周期で山札かパワーが不一致")
        if wheel.pos in labels:
            require(f"{cycle}周期の命令", labels[wheel.pos], pc)
            # 「循環山札の行と可逆転送」§4。2と3の指数だけでは履歴の破損を見逃す。
            expected_n = 2**regs[0] * 3**regs[1] * 5**history
            require(f"{cycle}周期、命令{pc}の境界の符号値", z[0]//2 - 1, expected_n)
            require("命令境界のレジスタ", decode(z), regs)
            ins = program[pc]
            branch = int(ins[0] == "DEC" and regs[ins[1]] == 0)
            dest = machine_step(ins, regs)
            if dest is not None:
                history = counts[dest] * history + numbers[pc, branch]
            pc = dest
        # 各Rが読む候補を両方含める。z>=3なら減算先行でもJ3より大きい。
        key = (min(z[0], 3), min(z[1], 3), deck[pos], deck[(pos+1)%size],
               deck[(pos+2)%size], deck[(pos+p+2)%size])
        if key not in cache:
            board = deepcopy(base)
            board.reads = pos
            for i, val in enumerate(z):
                board.roles[f"R{i}"]["mods"] = 4000*val
            status, _ = board.play_cycle()
            delta = [board.roles[f"R{i}"]["mods"]//4000-z[i] for i in range(2)]
            ref = deepcopy(base)
            if status == "HALT":
                ref.roles["K_halt"].update(tapped=True, mods=12000)
            diff = boundary_diff(board, ref, spec["program"]["registers"],
                                 [a+b for a,b in zip(z, delta)], {})
            if diff:
                raise ValueError(str(diff))
            cache[key] = status, board.reads-pos, delta
        status, reads, delta = cache[key]
        pos = (pos+reads) % size
        z[0] += delta[0]
        z[1] += delta[1]
        wheel.cycle()
        if wheel.halted or status == "HALT":
            if (not wheel.halted or status != "HALT" or pc is not None or
                    wheel.pos != (pos+offset)%size or wheel.regs != z or
                    z != [2*(expected_n+1), 2] or regs != run["output"]):
                raise ValueError(f"停止結果の不一致 {regs}, {z}")
            return cycle+1
    raise ValueError("上限までに停止を確認できない")


def verify_rows(spec):
    validate_rows(spec)
    if not __debug__:
        raise ValueError("準備の検算には最適化なしのPythonが必要")
    net = arithmetic(spec["program"])
    tape = compile_rows(net)
    checks = []
    label = "両軍の準備・局所遷移"
    try:
        # この形式は盤面を自動生成する。手書きの盤面を黙って無視しない。
        unknown = set(spec) - {"name", "model", "program", "runs"}
        for run in spec["runs"]:
            unknown.update(set(run) - {"input", "output", "limit"})
        if unknown:
            raise ValueError(f"進化案で指定できない項目 {sorted(unknown)}")
        checks.append(result(label, True, check_local(tape.p, evolved=True)))
        for run in spec["runs"]:
            label = f'{run["input"]} → {run["output"]} 準備から停止までの周期'
            checks.append(result(label, True, run_case(net, tape, spec["program"], run)))
    except (AssertionError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        checks.append(result(label, False, example={"理由": repr(exc)}))
    return dict(name=spec.get("name", "進化案")+"（証明.md の前提下での有限検査）", checks=checks,
                ok=all(c["ok"] for c in checks),
                unconfirmed=["大会でのパック使用可否と現物の供給量は定理の範囲外"])
