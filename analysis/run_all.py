"""Run every business-rule check and print one summary.

Usage:
    python3 -I analysis/run_all.py data/asco.sqlite [--all] [--md]

By default only the accepted rules are printed; --all also prints the
hypotheses that were tested and rejected. --md prints the accepted rules as
the Markdown summary table used at the top of BUSINESS_RULES.md.
Add each new workstream module that has a results(con) function to CHECKS,
with the BUSINESS_RULES.md section it belongs to.
"""
from __future__ import annotations

import argparse
import importlib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import connect, print_results  # noqa: E402

# module -> section in BUSINESS_RULES.md, in document order
CHECKS = {
    "numbering": "W2",
    "pricing_math": "W3",
    "selling_price": "W4",
    "stock_recon": "S",
    "cost_recon": "C",
    "generic_items": "W5",
    "receivables": "W6",
    "payables": "W7",
    "cheques_bank": "W8",
    "orders": "W9",
    "periods": "W10",
    "access": "W11",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--all", action="store_true", help="include rejected hypotheses")
    ap.add_argument("--md", action="store_true", help="print accepted rules as a Markdown table")
    args = ap.parse_args()
    con = connect(args.db)

    if args.md:
        print("| Section | Rule | Match | Records |")
        print("|---|---|---|---|")
        for name, section in CHECKS.items():
            for r in importlib.import_module(name).results(con):
                if r.accepted and r.n:
                    rule = r.rule.replace("|", "/")
                    print(f"| {section} | {rule} | {r.rate:.2%} | {r.ok:,} / {r.n:,} |")
        return

    import usage  # W1 has a summary, not rules

    rows = usage.analyse(con)
    print("Module usage (W1):", ", ".join(f"{k} {v}" for k, v in usage.summary(rows).items()))
    print()
    for name, section in CHECKS.items():
        t0 = time.time()
        res = importlib.import_module(name).results(con)
        print_results(res, accepted_only=not args.all)
        print(f"{'':10} ({name} -> {section}: {time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
