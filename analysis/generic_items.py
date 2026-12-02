"""W5. Catch-all product codes: how much business isn't recorded per product.

Usage:
    python3 -I analysis/generic_items.py data/asco.sqlite

Two product codes act as catch-alls:
    12099999  "ของโป้ว"  generic item; on sales lines the real part is typed
                         as free text in DETAIL, on purchases it's one line
                         with the whole bill total and no detail
    03050001  "ของ BGF"  BGF goods bought as one lump line per bill
For each of these purchase lines KAcc also writes a row to ICLABEL whose
COSTNET is the bill total. So ICLABEL is mostly a log of lump purchases;
only ~900 rows are real price-label prints.

The script prints the share of lines and value on catch-all codes per year,
and how many free-text sales descriptions could be matched to a product.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import Result, backup_date, close, connect, print_results  # noqa: E402

GENERIC = ("12099999", "03050001")
IN_GENERIC = "('12099999', '03050001')"


def shares(con):
    end = str(backup_date(con).year + 1)
    out = []
    for side, table in (("sales", "SIDET"), ("purchases", "PIDET")):
        for row in con.execute(
            f"""SELECT substr(BILLDATE,1,4), count(*), sum(BCODE IN {IN_GENERIC}),
                       sum(AMOUNT), sum(CASE WHEN BCODE IN {IN_GENERIC} THEN AMOUNT END)
                FROM {table} WHERE coalesce(CANCELED,'N') <> 'Y' AND BILLDATE BETWEEN '2020' AND '{end}'
                GROUP BY 1"""
        ):
            out.append((side, *row))
    return out


def text_matching(con, since=None):
    since = since or f"{backup_date(con).year}-01-01"
    norm = lambda s: re.sub(r"\s+", " ", (s or "")).strip().lower()
    names = {norm(d) for (d,) in con.execute(
        f"SELECT DESCR FROM ICMAS WHERE BCODE NOT IN {IN_GENERIC}")}
    parts = {norm(m) for (m,) in con.execute(
        "SELECT MCODE FROM ICMAS WHERE MCODE IS NOT NULL AND length(MCODE) >= 5")}
    n = exact = part = 0
    distinct = set()
    for (d,) in con.execute(f"SELECT DETAIL FROM SIDET WHERE BCODE = '12099999' AND BILLDATE >= '{since}'"):
        n += 1
        k = norm(d)
        distinct.add(k)
        if k in names:
            exact += 1
        elif any(tok in parts for tok in k.split()):
            part += 1
    return n, len(distinct), exact, part


def results(con) -> list[Result]:
    out = []
    # ICLABEL rows on catch-all codes record the purchase bill total
    n, ok = con.execute(
        f"""SELECT count(*), sum(abs(l.COSTNET - m.AFTERTAX) < 0.01)
            FROM ICLABEL l JOIN PIMAS m ON m.BILLNO = l.BILLNO
            WHERE l.BCODE IN {IN_GENERIC}"""
    ).fetchone()
    out.append(Result("generic", "ICLABEL catch-all row: COSTNET = purchase bill AFTERTAX", ok, n))
    n, ok = con.execute(
        f"""SELECT count(*), sum(EXISTS(SELECT 1 FROM PIDET d WHERE d.BILLNO = l.BILLNO AND d.BCODE = l.BCODE))
            FROM ICLABEL l WHERE l.BCODE IN {IN_GENERIC}"""
    ).fetchone()
    out.append(Result("generic", "ICLABEL catch-all row has a matching purchase line", ok, n))
    # real label prints: snapshot of list x discount
    n = ok = 0
    for cs, disc, net in con.execute(
        f"SELECT COSTSET, DISCNT, COSTNET FROM ICLABEL WHERE BCODE NOT IN {IN_GENERIC} AND COSTSET > 0 AND COSTNET IS NOT NULL"
    ):
        n += 1
        v = cs * (1 - (disc or 0) / 100)
        ok += close(v, net) or close(round(v, 2), net)
    out.append(Result("generic", "real label row: COSTNET = COSTSET x (1 - DISCNT%)", ok, n))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    args = ap.parse_args()
    con = connect(args.db)
    print(f"{'side':10} {'year':4} {'lines':>8} {'catch-all':>10} {'% lines':>8} {'% value':>8}")
    for side, y, lines, gl, val, gv in shares(con):
        print(f"{side:10} {y:4} {lines:>8,} {gl:>10,} {gl / lines:>8.1%} {(gv or 0) / val:>8.1%}")
    bills, lump = con.execute(
        f"""SELECT count(*), sum(g = n AND g > 0) FROM
            (SELECT BILLNO, ACCTNO, count(*) n, sum(BCODE IN {IN_GENERIC}) g FROM PIDET GROUP BY 1, 2)"""
    ).fetchone()
    print(f"\npurchase bills made of catch-all lines only: {lump:,} of {bills:,} ({lump / bills:.1%})")
    n, distinct, exact, part = text_matching(con)
    print(f"{backup_date(con).year} catch-all sales lines: {n:,}; distinct descriptions {distinct:,}; "
          f"= a product name {exact:,}; contain a part number {part:,} ({part / n:.1%})")
    print()
    print_results(results(con))


if __name__ == "__main__":
    main()
