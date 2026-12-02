"""W8. Cheques and bank.

Usage:
    python3 -I analysis/cheques_bank.py data/asco.sqlite

Tables (all small; used 2021-12 .. 2024-03):
  BRDET   cheques received, one row per cheque, linked to a receipt (RVMAS.VOUCNO)
  BPDET   cheques/transfers paid, linked to a payment voucher (PVMAS.VOUCNO)
  BKTRNS  bank statement lines (6 rows: one deposit of received cheques)
  CHMAS   44 rows; TASK = 'BK' rows are the bank-account list (module 606)
Cheque STATUS: '=' (or blank) not yet cleared, 'I' deposited / in bank, with
DATEIN = deposit date.
Bank account numbers and names are never printed.
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import Result, close, connect, print_results  # noqa: E402


def cheque_vs_voucher(con, det, mas):
    sums = defaultdict(float)
    for vno, amt in con.execute(
        f"SELECT VOUCNO, CHKAMT FROM {det} WHERE coalesce(CANCELED,'N') <> 'Y'"
    ):
        sums[vno] += amt or 0
    n = ok = 0
    for vno, chk in con.execute(f"SELECT VOUCNO, CHKAMT FROM {mas} WHERE VOUCNO IS NOT NULL"):
        if vno in sums:
            n += 1
            ok += close(sums[vno], chk or 0)
    vouchers_with_chk = con.execute(
        f"SELECT count(*), sum(VOUCNO IN (SELECT VOUCNO FROM {det})) FROM {mas} WHERE CHKAMT > 0"
    ).fetchone()
    return n, ok, vouchers_with_chk


def results(con) -> list[Result]:
    out = []
    for label, det, mas in (("received", "BRDET", "RVMAS"), ("paid", "BPDET", "PVMAS")):
        n, ok, (with_chk, covered) = cheque_vs_voucher(con, det, mas)
        out.append(Result("bank", f"cheques {label}: sum of cheques = voucher CHKAMT", ok, n))
        out.append(Result("bank", f"cheques {label}: voucher with CHKAMT has cheque rows", covered or 0,
                          with_chk or 0))
    for label, det in (("received", "BRDET"), ("paid", "BPDET")):
        n, ok = con.execute(
            f"SELECT count(*), sum(ACCTNO IN (SELECT ACCTNO FROM CHMAS WHERE TASK = 'BK')) FROM {det}"
        ).fetchone()
        out.append(Result("bank", f"cheques {label}: ACCTNO = one of the company's bank accounts", ok, n))
    # deposited cheques -> bank statement lines
    n, ok = con.execute(
        """SELECT count(*), sum(EXISTS(SELECT 1 FROM BKTRNS k WHERE abs(k.AMOUNT - b.CHKAMT) < 0.01
                                                            AND k.CHKDATE = b.CHKDATE
                                                            AND k.DOCDATE = b.DATEIN))
           FROM BRDET b WHERE STATUS = 'I'"""
    ).fetchone()
    out.append(Result("bank", "deposited cheque (STATUS I) has a bank line on DATEIN", ok or 0, n or 0))
    n, ok = con.execute(
        "SELECT count(*), sum(DATEIN IS NOT NULL) FROM BRDET WHERE STATUS = 'I'"
    ).fetchone()
    out.append(Result("bank", "STATUS I has a deposit date (DATEIN)", ok or 0, n or 0))
    # running bank balance
    rows = con.execute("SELECT ACCTNO, AMOUNT, BANKBAL FROM BKTRNS ORDER BY ACCTNO, ID").fetchall()
    bal = defaultdict(float)
    ok = 0
    for acct, amt, bb in rows:
        bal[acct] += amt or 0
        ok += close(bal[acct], bb or 0)
    out.append(Result("bank", "BKTRNS: BANKBAL = running sum of AMOUNT", ok, len(rows)))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    args = ap.parse_args()
    con = connect(args.db)
    for t, d in (("BRDET", "VOUCDATE"), ("BPDET", "VOUCDATE"), ("BKTRNS", "DOCDATE")):
        print(t, con.execute(f"SELECT count(*), min({d}), max({d}) FROM {t}").fetchone(),
              "status/paytype:", con.execute(
                  f"SELECT group_concat(k || ':' || n) FROM (SELECT coalesce(STATUS,'') || '/' || "
                  f"{'coalesce(PAYTYPE,\"\")' if t != 'BKTRNS' else 'TRNSTYPE'} k, count(*) n FROM {t} GROUP BY 1)"
              ).fetchone()[0])
    print("CHMAS by TASK:", con.execute(
        "SELECT group_concat(t || ':' || n) FROM (SELECT coalesce(TASK,'') t, count(*) n FROM CHMAS GROUP BY 1)"
    ).fetchone()[0])
    print()
    print_results(results(con))


if __name__ == "__main__":
    main()
