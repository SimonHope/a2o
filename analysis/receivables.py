"""W6. Customer side: billing notes, receipts, payment status, balances.

Usage:
    python3 -I analysis/receivables.py data/asco.sqlite

Documents
  billing note (ใบวางบิล)  RVMAS JOURTYPE 'NR', number NOTENO. Invoices on it
                           carry the same SIMAS.NOTENO / NOTEDATE.
  receipt (ใบเสร็จ/ใบสำคัญรับ) RVMAS JOURTYPE 'SJ' or 'CR', number VOUCNO. Paid
                           invoices carry it in SIMAS.VOUCNO2 / VOUCDATE2.
Invoice payment status
  cash sale     CASHED = 'Y', CASHAMT = AFTERTAX, PAID = 'Y'
  credit sale   DUEAMT = AFTERTAX, then PAYSTAT moves  '=' (not billed)
                -> '%' (on a billing note) -> '$' (paid, has a receipt)
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import defaultdict
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import Result, backup_date, close, connect, print_results  # noqa: E402

SIDE = dict(mas="SIMAS", vouch="RVMAS", note_type="NR", rcpt_types="('SJ', 'CR')", area="AR")


def invoices(con, s):
    return con.execute(
        f"""SELECT BILLNO, ACCTNO, JOURMODE, BILLDATE, NOTENO, NOTEDATE, VOUCNO2, VOUCDATE2,
                   PAID, CASHED, PAYSTAT, coalesce(CASHAMT,0), coalesce(CHKAMT,0), coalesce(DUEAMT,0),
                   coalesce(AFTERTAX,0), coalesce(CANCELED,'N'), BILLTYPE
            FROM {s['mas']}"""
    ).fetchall()


def results(con, s=SIDE) -> list[Result]:
    a = s["area"]
    inv = [r for r in invoices(con, s) if r[15] != "Y"]
    out = []

    # --- payment status state machine
    n = ok = 0
    cash_n = cash_ok = 0
    for (no, acct, mode, bdate, note, ndate, rc, rdate, paid, cashed, st,
         cash, chk, due, at, canc, btype) in inv:
        if cashed == "Y":
            cash_n += 1
            cash_ok += close(cash + chk, at) and paid == "Y" and due == 0
            continue
        n += 1
        expected = "$" if rc else ("%" if note else "=")
        ok += st == expected
    out.append(Result(a, "cash sale: CASHAMT (+CHKAMT) = AFTERTAX, PAID=Y, nothing due", cash_ok, cash_n))
    out.append(Result(a, "credit sale: PAYSTAT '=' not billed, '%' on note, '$' has receipt", ok, n))

    # --- billing notes
    by_note = defaultdict(list)
    for r in inv:
        if r[4]:
            by_note[r[4]].append(r)
    notes = con.execute(
        f"""SELECT NOTENO, NOTEDATE, ACCTNO, BILLCNT, BILLAMT FROM {s['vouch']}
            WHERE JOURTYPE = '{s['note_type']}' AND coalesce(CANCELED,'N') <> 'Y'"""
    ).fetchall()
    n = ok_cnt = ok_amt = ok_acct = ok_date = 0
    for note, ndate, acct, cnt, amt in notes:
        rs = by_note.get(note, [])
        n += 1
        ok_cnt += len(rs) == (cnt or 0)
        ok_amt += close(sum(r[13] for r in rs), amt or 0)
        ok_acct += bool(rs) and all(r[1] == acct for r in rs)
        ok_date += bool(rs) and all(r[5] == ndate for r in rs)
    out.append(Result(a, "billing note: BILLCNT = number of invoices with its NOTENO", ok_cnt, n))
    out.append(Result(a, "billing note: BILLAMT = sum of those invoices' DUEAMT", ok_amt, n))
    out.append(Result(a, "billing note: all its invoices belong to the note's customer", ok_acct, n))
    out.append(Result(a, "billing note: invoices' NOTEDATE = the note's date", ok_date, n))
    gap_ok = sum(1 for r in inv if r[4] and r[5] and r[5] >= r[3])
    gap_n = sum(1 for r in inv if r[4] and r[5])
    out.append(Result(a, "billing note dated on/after the invoice", gap_ok, gap_n))
    if s is SIDE:
        out += round_tests(con)

    # --- receipts
    by_rc = defaultdict(list)
    for r in inv:
        if r[6]:
            by_rc[r[6]].append(r)
    rcpts = con.execute(
        f"""SELECT VOUCNO, VOUCDATE, ACCTNO, BILLCNT, BILLAMT, coalesce(DISCOUNT,0), NETAMT,
                   coalesce(CASHAMT,0), coalesce(CHKAMT,0), PAYAMT
            FROM {s['vouch']} WHERE JOURTYPE IN {s['rcpt_types']} AND coalesce(CANCELED,'N') <> 'Y'"""
    ).fetchall()
    n = linked = ok_cnt = ok_amt = ok_net = ok_pay = ok_date = 0
    for vno, vdate, acct, cnt, amt, disc, net, cash, chk, pay in rcpts:
        rs = by_rc.get(vno, [])
        n += 1
        ok_net += close((amt or 0) - disc, net or 0)
        ok_pay += close(cash + chk, pay or 0) and close(pay or 0, net or 0)
        if not rs:  # a stand-alone receipt/payment, not settling any invoice
            continue
        linked += 1
        ok_cnt += len(rs) == (cnt or 0)
        ok_amt += close(sum(r[13] for r in rs), amt or 0)
        ok_date += all(r[7] == vdate for r in rs)
    out.append(Result(a, "receipt settles at least one invoice", linked, n,
                      note="the rest are stand-alone", accepted=False))
    out.append(Result(a, "receipt: BILLCNT = number of invoices with its VOUCNO", ok_cnt, linked))
    out.append(Result(a, "receipt: BILLAMT = sum of those invoices' DUEAMT", ok_amt, linked))
    out.append(Result(a, "receipt: NETAMT = BILLAMT - DISCOUNT", ok_net, n))
    out.append(Result(a, "receipt: PAYAMT = CASHAMT + CHKAMT = NETAMT", ok_pay, n))
    out.append(Result(a, "receipt: invoices' receipt date = the receipt's date", ok_date, linked))
    return out


def billing_round(bill: date, re_text: str) -> int:
    """Month number of the billing round: the bill's month, or the next one from the cut-off day in RE."""
    m = re.fullmatch(r"ตัด\s*(\d+)", re_text)
    cutoff = int(m[1]) if m else 0
    return bill.year * 12 + bill.month - 1 + (bool(cutoff) and bill.day >= cutoff)


def round_tests(con) -> list[Result]:
    """Which bills go on a note, for the rounds since 2023 that were over a month before the backup."""
    rounds, on_note = defaultdict(list), defaultdict(set)
    for acct, mode, day, re_text, note in con.execute(
        """SELECT ACCTNO, JOURMODE, BILLDATE, trim(coalesce(RE,'')), trim(coalesce(NOTENO,'')) FROM SIMAS
           WHERE BILLDATE >= '2022-12-01' AND coalesce(CANCELED,'N') <> 'Y' AND coalesce(CASHED,'N') <> 'Y'"""
    ):
        key = acct, mode == "2", billing_round(date.fromisoformat(day), re_text)
        rounds[key].append(note)
        on_note[note].add(key)
    noted = defaultdict(list)
    for acct, mode, day in con.execute("SELECT ACCTNO, JOURMODE, NOTEDATE FROM RVMAS WHERE JOURTYPE = 'NR' AND coalesce(CANCELED,'N') <> 'Y'"):
        noted[acct, mode == "2"].append(date.fromisoformat(day))
    end = backup_date(con)
    n = whole = customers = predicted = 0
    for (acct, non_vat, month), notes in rounds.items():
        if not 2023 * 12 <= month < end.year * 12 + end.month - 2:
            continue
        billed = any(notes)
        if billed:
            n += 1
            whole += len(set(notes)) == 1 and len(on_note[notes[0]]) == 1
        if non_vat:
            start = date(month // 12, month % 12 + 1, 1)
            customers += 1
            predicted += billed == any(0 < (start - d).days <= 365 for d in noted[acct, non_vat])
    return [
        Result("AR", "billing note = all credit bills of one customer, book and billing round (cut-off day in RE), rounds since 2023", whole, n),
        Result("AR", "a non-VAT customer gets a note for a round if they had one in the year before, rounds since 2023", predicted, customers),
    ]


def coverage(con, s=SIDE):
    """Who gets billed / paid, by VAT book and year."""
    end = str(backup_date(con).year + 1)
    return con.execute(
        f"""SELECT CASE WHEN JOURMODE = '2' THEN 'non-VAT' ELSE 'VAT' END book, substr(BILLDATE,1,4) y,
                   count(*), sum(CASHED = 'Y'), sum(coalesce(CASHED,'N') <> 'Y'),
                   sum(PAYSTAT = '='), sum(PAYSTAT = '%'), sum(PAYSTAT = '$'),
                   round(sum(CASE WHEN coalesce(CASHED,'N') <> 'Y' AND coalesce(PAYSTAT,'') <> '$' THEN DUEAMT END))
            FROM {s['mas']} WHERE coalesce(CANCELED,'N') <> 'Y' AND BILLDATE BETWEEN '2020' AND '{end}'
            GROUP BY 1, 2 ORDER BY 1, 2"""
    ).fetchall()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    args = ap.parse_args()
    con = connect(args.db)
    print(f"{'book':8} {'year':4} {'invoices':>9} {'cash':>6} {'credit':>7} {'= unbilled':>10} "
          f"{'% billed':>9} {'$ paid':>7} {'open per KAcc (baht)':>21}")
    for book, y, n, cash, credit, eq, pct, paid, open_amt in coverage(con):
        print(f"{book:8} {y:4} {n:>9,} {cash:>6,} {credit:>7,} {eq:>10,} {pct:>9,} {paid:>7,} {open_amt or 0:>21,.0f}")
    print()
    print_results(results(con))


if __name__ == "__main__":
    main()
