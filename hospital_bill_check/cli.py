"""Command line: check a bill, or print a template to fill."""
from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from pathlib import Path

from .audit import Policy, audit
from .parse import load_bill, parse_money
from .report import render_json, render_markdown, render_text

TEMPLATE = """date,item,category,qty,rate,amount,mrp
12/12/2026,Room rent,room,4,8000,32000,
12/12/2026,Nursing charges,nursing,4,1500,6000,
13/12/2026,Doctor visit,doctor,4,2000,8000,
13/12/2026,Tab. Paracetamol 650,pharmacy,12,15,180,12
13/12/2026,CBC blood test,diagnostics,1,450,450,
14/12/2026,Gloves (pair),consumables,40,25,1000,
"""

RENDERERS = {"text": render_text, "md": render_markdown, "json": render_json}


def _money_arg(value: str) -> Decimal:
    try:
        return parse_money(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="hospital-bill-check",
        description="Check an itemised hospital bill for maths errors, "
                    "duplicates, above-MRP medicines and likely insurance cuts.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("template", help="print a sample bill CSV to fill in")

    check = sub.add_parser("check", help="check a bill CSV/JSON file")
    check.add_argument("bill")
    check.add_argument("--bill-total", type=_money_arg,
                       help="printed total on the bill, to compare with the lines")
    check.add_argument("--estimate", type=_money_arg,
                       help="written estimate given at admission")
    check.add_argument("--room-limit", type=_money_arg,
                       help="room rent per day your policy allows")
    check.add_argument("--room-actual", type=_money_arg,
                       help="room rent per day actually charged")
    check.add_argument("--copay", type=_money_arg, default=Decimal(0),
                       help="co-pay percent in your policy, e.g. 10")
    check.add_argument("--deductible", type=_money_arg, default=Decimal(0))
    check.add_argument("--sublimit", type=_money_arg,
                       help="disease/treatment sub-limit in your policy")
    check.add_argument("--consumables-covered", choices=["yes", "no"], default="yes")
    check.add_argument("--format", choices=list(RENDERERS), default="text")
    check.add_argument("--out", help="also write the report to this file")

    args = parser.parse_args(argv)
    if args.command == "template":
        sys.stdout.write(TEMPLATE)
        return 0

    try:
        lines = load_bill(args.bill)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if (args.room_limit is None) != (args.room_actual is None):
        print("error: give both --room-limit and --room-actual, or neither",
              file=sys.stderr)
        return 2
    policy = Policy(room_limit=args.room_limit, room_actual=args.room_actual,
                    copay_percent=args.copay, deductible=args.deductible,
                    sublimit=args.sublimit,
                    consumables_covered=args.consumables_covered == "yes")
    report = audit(lines, bill_total=args.bill_total,
                   estimate_given=args.estimate, policy=policy)
    text = RENDERERS[args.format](report)
    sys.stdout.write(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    return 1 if report.findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
