"""W9. Purchase orders, quotations, purchase requests and the reorder list.

Usage:
    python3 -I analysis/orders.py data/asco.sqlite

POMAS/PODET  purchase orders (70). Not linked to purchase invoices
             (BILLED/BILLNO empty on 69), so fulfilment is estimated: did
             the same supplier deliver the same product within 60 days?
SQMAS/SQDET  quotations (7), PRMAS/PRDET purchase requests (11): too few for rules.
ICLOW        the reorder list: a product is added when it runs out, then
             marked RECEIVED with the purchase bill number (RCVDNO).
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import Result, close, connect, print_results  # noqa: E402

DAYS = 60


def results(con) -> list[Result]:
    out = []
    # header arithmetic (same rules as W3) on POs and quotations
    for label, mas in (("purchase order", "POMAS"), ("quotation", "SQMAS")):
        n = ok = 0
        for bt, vat, tax, at, taxic in con.execute(
            f"SELECT BEFORETAX, coalesce(VAT,0), TAX, AFTERTAX, TAXIC FROM {mas} WHERE BEFORETAX > 0"
        ):
            n += 1
            if taxic == "Y":
                ok += close(round(at * 100 / (100 + vat) + 1e-9, 2), bt) and close(at - bt, tax)
            else:
                ok += close(round(bt * vat / 100 + 1e-9, 2), tax) and close(bt + tax, at)
        out.append(Result("orders", f"{label}: VAT and total follow the invoice rules (W3)", ok, n))
    n, ok = con.execute(
        """SELECT count(*), sum(abs(m.BEFORETAX - (SELECT sum(AMOUNT) FROM PODET d WHERE d.DOCNO = m.DOCNO)) < 0.01)
           FROM POMAS m WHERE BEFORETAX > 0"""
    ).fetchone()
    out.append(Result("orders", "purchase order: BEFORETAX = sum of its lines", ok, n))
    n, ok = con.execute("SELECT count(*), sum(BILLNO IS NOT NULL OR BILLED = 'Y') FROM POMAS").fetchone()
    out.append(Result("orders", "purchase order linked to a purchase invoice", ok, n, accepted=False,
                      note="orders aren't linked"))
    # fulfilment estimate
    n, some, full = con.execute(
        f"""WITH pl AS (SELECT m.ACCTNO, d.DOCDATE, d.BCODE, d.QTY * coalesce(d.MTP,1) q
                        FROM PODET d JOIN POMAS m USING (DOCNO) WHERE d.QTY > 0),
            f AS (SELECT pl.q, (SELECT coalesce(sum(QTY * coalesce(MTP,1)), 0) FROM PIDET p
                                WHERE p.ACCTNO = pl.ACCTNO AND p.BCODE = pl.BCODE
                                  AND p.BILLDATE BETWEEN pl.DOCDATE AND date(pl.DOCDATE, '+{DAYS} day')) got
                  FROM pl)
            SELECT count(*), sum(got > 0), sum(got >= q) FROM f"""
    ).fetchone()
    out.append(Result("orders", f"order line: same supplier delivered the product within {DAYS} days", some, n,
                      note="estimate, no link in the data"))
    out.append(Result("orders", f"order line: full quantity delivered within {DAYS} days", full, n,
                      accepted=False, note="estimate"))
    # reorder list
    n, ok = con.execute("SELECT count(*), sum(QTYOH <= 0) FROM ICLOW").fetchone()
    out.append(Result("orders", "reorder list: product had no stock when added (QTYOH <= 0)", ok, n))
    n, ok = con.execute(
        "SELECT count(*), sum(RCVDNO IN (SELECT BILLNO FROM PIMAS)) FROM ICLOW WHERE RECEIVED = 'Y'"
    ).fetchone()
    out.append(Result("orders", "reorder list: RECEIVED rows point to a real purchase bill", ok, n))
    n, ok = con.execute(
        """SELECT count(*), sum(EXISTS(SELECT 1 FROM PIDET d WHERE d.BILLNO = l.RCVDNO AND d.BCODE = l.BCODE))
           FROM ICLOW l WHERE RECEIVED = 'Y'"""
    ).fetchone()
    out.append(Result("orders", "reorder list: that bill contains the same product", ok, n))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    args = ap.parse_args()
    con = connect(args.db)
    print("purchase orders by supplier (code, orders, total):",
          con.execute("SELECT ACCTNO, count(*), round(sum(AFTERTAX)) FROM POMAS GROUP BY 1 ORDER BY 2 DESC").fetchall())
    print("reorder list ORDERED/RECEIVED:",
          con.execute("SELECT ORDERED, RECEIVED, count(*) FROM ICLOW GROUP BY 1, 2").fetchall())
    print("products with QTYMIN / QTYMAX set:",
          con.execute("SELECT sum(QTYMIN > 0), sum(QTYMAX > 0) FROM ICMAS").fetchone())
    print()
    print_results(results(con))


if __name__ == "__main__":
    main()
