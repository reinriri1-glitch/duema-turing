"""JSON 盤面の有限範囲検証器。カードの完全なルールエンジンではない。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from board_spec import load_design
from verify_rows import verify_rows


def verify(spec):
    if spec.get("model") == "evolved_rows":
        return verify_rows(spec)
    # 開発用の過去の設計は、その検査を同梱している場合だけ扱う。
    if not Path(__file__).with_name("verify_legacy.py").is_file():
        raise ValueError("公開版の model は evolved_rows を指定してください")
    from verify_legacy import verify as verify_legacy
    return verify_legacy(spec)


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
