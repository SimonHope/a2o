"""Check an imported KAcc9 SQLite database.

Usage:
    python3 -I verify_import.py <asco.sqlite>

Checks:
  1. Every table imported exactly RECORDCOUNT rows.
  2. No values failed type conversion.
  3. Sales (SIMAS/SIDET) and purchase (PIMAS/PIDET) invoice totals equal
     the sum of their non-cancelled lines minus the header DEDUCT.
     When TAXIC='Y' the lines include VAT, so they are compared with
     AFTERTAX; otherwise with BEFORETAX. Returns (BILLTYPE 2) don't subtract
     DEDUCT. Purchase BILLNO is the supplier's own number and repeats across
     suppliers, so purchases are matched on (JOURTYPE, BILLNO, ACCTNO).
     Cancelled invoices are left out. See BUSINESS_RULES.md, W3.
Exits non-zero if check 1 or 2 fails. Check 3 is reported, since some
mismatches already exist in the old system's data.
"""
from __future__ import annotations

import sqlite3
import sys

TOTALS_SQL = """
WITH d AS (SELECT JOURTYPE, BILLNO, {acct} AS ak, sum(AMOUNT) amt FROM {det}
           WHERE coalesce(CANCELED, 'N') <> 'Y' GROUP BY 1, 2, 3),
j AS (
  SELECT m.BILLNO,
         d.amt - CASE WHEN m.BILLTYPE = '2' THEN 0 ELSE coalesce(m.DEDUCT, 0) END AS amt,
         CASE m.TAXIC WHEN 'Y' THEN m.AFTERTAX ELSE m.BEFORETAX END AS hdr
  FROM {mas} m LEFT JOIN d ON d.JOURTYPE = m.JOURTYPE AND d.BILLNO = m.BILLNO AND d.ak = {macct}
  WHERE coalesce(m.CANCELED, 'N') <> 'Y'
)
SELECT count(*),
       sum(amt IS NOT NULL AND abs(hdr - amt) < 0.01),
       sum(amt IS NULL),
       sum(amt IS NOT NULL AND abs(hdr - amt) >= 0.01)
FROM j
"""


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    con = sqlite3.connect(sys.argv[1])
    ok = True

    bad = con.execute(
        "SELECT tbl, record_count, imported FROM _import_log WHERE record_count != imported"
    ).fetchall()
    rows = con.execute("SELECT sum(imported), count(*) FROM _import_log").fetchone()
    print(f"[1] Row counts: {rows[0]:,} rows in {rows[1]} tables", "OK" if not bad else "FAIL")
    for t in bad:
        print("    mismatch:", t)
        ok = False

    issues = con.execute("SELECT count(*) FROM _import_issues").fetchone()[0]
    print(f"[2] Conversion issues: {issues}", "OK" if issues == 0 else "FAIL")
    ok &= issues == 0

    for label, mas, det, acct in (("Sales", "SIMAS", "SIDET", "''"), ("Purchases", "PIMAS", "PIDET", "ACCTNO")):
        con.execute(f"CREATE INDEX IF NOT EXISTS {det}_k ON {det}(JOURTYPE, BILLNO)")
        total, matched, no_lines, differ = con.execute(
            TOTALS_SQL.format(mas=mas, det=det, acct=acct, macct="m.ACCTNO" if acct == "ACCTNO" else "''")
        ).fetchone()
        print(
            f"[3] {label}: {matched:,}/{total:,} invoices match their lines"
            f" ({matched / total:.2%}); {no_lines} have no lines; {differ} differ"
        )
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
