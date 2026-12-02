"""W7. Supplier side: supplier billing notes, payment vouchers, balances.

Usage:
    python3 -I analysis/payables.py data/asco.sqlite

Same model as the customer side (receivables.py), on PIMAS / PVMAS:
  supplier billing note  PVMAS JOURTYPE 'NP' (NOTENO, e.g. SR63040001)
  payment voucher        PVMAS JOURTYPE 'PJ' or 'CP' (VOUCNO, e.g. จ66/7006);
                         paid invoices carry it in PIMAS.VOUCNO2
  status                 PAYSTAT '=' unpaid, '%' on a supplier note, '$' paid
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import receivables  # noqa: E402
from lib import Result, connect, print_results  # noqa: E402

SIDE = dict(mas="PIMAS", vouch="PVMAS", note_type="NP", rcpt_types="('PJ', 'CP')", area="AP")


def results(con) -> list[Result]:
    out = []
    for r in receivables.results(con, SIDE):
        r.rule = (r.rule.replace("cash sale", "cash purchase").replace("credit sale", "credit purchase")
                  .replace("billing note", "supplier note").replace("receipt", "payment voucher")
                  .replace("customer", "supplier"))
        if "cash purchase" in r.rule or "NETAMT = BILLAMT - DISCOUNT" in r.rule:
            r.accepted = False  # superseded by the withholding-tax rules below
            r.note = "without withholding tax"
        out.append(r)
    n, ok = con.execute(
        """SELECT count(*), sum(abs(coalesce(CASHAMT,0) + coalesce(CHKAMT,0)
                                    - (AFTERTAX - coalesce(WITHHOLD,0))) < 0.01)
           FROM PIMAS WHERE CASHED = 'Y' AND coalesce(CANCELED,'N') <> 'Y'"""
    ).fetchone()
    out.append(Result("AP", "cash purchase: CASHAMT + CHKAMT = AFTERTAX - WITHHOLD (withholding tax)", ok, n))
    n, ok = con.execute(
        """SELECT count(*), sum(abs(BILLAMT - coalesce(DISCOUNT,0) - coalesce(TAX,0) - NETAMT) < 0.01)
           FROM PVMAS WHERE JOURTYPE IN ('PJ', 'CP') AND coalesce(CANCELED,'N') <> 'Y'"""
    ).fetchone()
    out.append(Result("AP", "payment voucher: NETAMT = BILLAMT - DISCOUNT - TAX (TAX = withholding)", ok, n))
    n, ok = con.execute(
        """SELECT count(*), sum(abs(WITHHOLD - round(BEFORETAX * 0.03, 2)) < 0.01
                               OR abs(WITHHOLD - round(BEFORETAX * 0.05, 2)) < 0.01)
           FROM PIMAS WHERE WITHHOLD > 0 AND BEFORETAX > 0"""
    ).fetchone()
    out.append(Result("AP", "WITHHOLD = 3% or 5% of BEFORETAX", ok, n, note="other rates look typed by hand"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    args = ap.parse_args()
    con = connect(args.db)
    print(f"{'book':8} {'year':4} {'invoices':>9} {'cash':>6} {'credit':>7} {'= unpaid':>9} "
          f"{'% on note':>9} {'$ paid':>7} {'open per KAcc (baht)':>21}")
    for book, y, n, cash, credit, eq, pct, paid, open_amt in receivables.coverage(con, SIDE):
        print(f"{book:8} {y:4} {n:>9,} {cash:>6,} {credit:>7,} {eq:>9,} {pct:>9,} {paid:>7,} {open_amt or 0:>21,.0f}")
    print()
    print_results(results(con))


if __name__ == "__main__":
    main()
