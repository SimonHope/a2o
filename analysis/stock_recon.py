"""Stock reconciliation: can we reproduce KAcc's stock on hand from history?

Usage:
    python3 -I analysis/stock_recon.py data/asco.sqlite [--list N]

For each product in ICMAS, compute
    expected = opening qty + purchase line qty - sales line qty
and compare with KAcc's stored on-hand qty. Returns are already negative
quantities in the line tables.

Model found so far: KAcc keeps two stock ledgers per product, and which
documents move which ledger depends on JOURMODE:

    JOURMODE  documents                         ledger 1          ledger 2
                                                (QTYBEG1/QTYOH1)  (QTYBEG2/QTYOH2)
    0         VAT documents (BV.../CV...)       yes               no
    1         VAT documents                     yes               yes
    2         non-VAT documents (BN/PB/CB...)   no                yes

Each variant below is one hypothesis. The script prints how many products it
reproduces exactly, per ledger and for both ledgers together.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import Result, connect  # noqa: E402

LEDGER_MODES = {1: ("0", "1"), 2: ("1", "2")}


def movements(table: str, modes, cancel: str, qty_expr: str) -> str:
    in_modes = ", ".join(f"'{m}'" for m in modes)
    where = [f"d.JOURMODE IN ({in_modes})"]
    header = table.replace("DET", "MAS")
    join = ""
    if cancel in ("line", "both"):
        where.append("coalesce(d.CANCELED, 'N') <> 'Y'")
    if cancel in ("header", "both"):
        join = f" LEFT JOIN {header} h ON h.JOURTYPE = d.JOURTYPE AND h.BILLNO = d.BILLNO"
        where.append("coalesce(h.CANCELED, 'N') <> 'Y'")
    return (
        f"SELECT d.BCODE, sum({qty_expr}) q FROM {table} d{join} "
        f"WHERE {' AND '.join(where)} GROUP BY d.BCODE"
    )


def ledger_query(ledger: int, modes=None, cancel="line", use_mtp=True, with_beg=True) -> str:
    modes = modes or LEDGER_MODES[ledger]
    qty = "d.QTY * coalesce(d.MTP, 1)" if use_mtp else "d.QTY"
    beg = f"coalesce(i.QTYBEG{ledger}, 0)" if with_beg else "0"
    return f"""
    WITH s AS ({movements('SIDET', modes, cancel, qty)}),
         p AS ({movements('PIDET', modes, cancel, qty)})
    SELECT i.BCODE,
           {beg} + coalesce(p.q, 0) - coalesce(s.q, 0) AS expected,
           coalesce(i.QTYOH{ledger}, 0) AS actual
    FROM ICMAS i LEFT JOIN s USING (BCODE) LEFT JOIN p USING (BCODE)
    """


def matched(con, ledger: int, **kw) -> tuple[set[str], list]:
    rows = con.execute(ledger_query(ledger, **kw)).fetchall()
    return {b for b, e, a in rows if abs(e - a) < 1e-6}, rows


def results(con) -> list[Result]:
    """Rules for run_all: the accepted model plus the rejected variants."""
    total = con.execute("SELECT count(*) FROM ICMAS").fetchone()[0]
    ok1, _ = matched(con, 1)
    ok2, _ = matched(con, 2)
    first, _ = matched(con, 1, modes=("0", "1", "2"))
    hdr1, _ = matched(con, 1, cancel="header")
    hdr2, _ = matched(con, 2, cancel="header")
    return [
        Result("stock", "Stock figure 1 (QTYOH1) = opening + moves, modes 0/1", len(ok1), total),
        Result("stock", "Stock figure 2 (QTYOH2) = opening + moves, modes 1/2", len(ok2), total),
        Result("stock", "Both stock figures match", len(ok1 & ok2), total),
        Result("stock", "One stock figure, all modes", len(first), total, accepted=False),
        Result("stock", "Both figures, header cancel flag instead of line",
               len(hdr1 & hdr2), total, accepted=False),
    ]


def report(con, list_n: int) -> None:
    total = con.execute("SELECT count(*) FROM ICMAS").fetchone()[0]
    variants = {
        "first try: one ledger (QTYOH1), all modes": None,
        "two ledgers, mode 1 only in ledger 1": {1: {"modes": ("0", "1")}, 2: {"modes": ("2",)}},
        "model (mode 1 in both), line cancel flag": {},
        "model, header cancel flag": {1: {"cancel": "header"}, 2: {"cancel": "header"}},
        "model, line or header cancel flag": {1: {"cancel": "both"}, 2: {"cancel": "both"}},
        "model, no opening qty": {1: {"with_beg": False}, 2: {"with_beg": False}},
    }
    for name, kw in variants.items():
        if kw is None:  # the original 46% test, kept for comparison
            ok, _ = matched(con, 1, modes=("0", "1", "2"))
            print(f"{name:45} {'':34} {len(ok):>6,}/{total:,} = {len(ok)/total:6.2%}")
            continue
        ok1, _ = matched(con, 1, **kw.get(1, {}))
        ok2, _ = matched(con, 2, **kw.get(2, {}))
        both = ok1 & ok2
        print(
            f"{name:45} ledger1 {len(ok1)/total:6.2%}  ledger2 {len(ok2)/total:6.2%}"
            f"  both {len(both):>6,}/{total:,} = {len(both)/total:6.2%}"
        )
    if list_n:
        for led in (1, 2):
            _, rows = matched(con, led)
            bad = sorted((r for r in rows if abs(r[1] - r[2]) >= 1e-6), key=lambda r: -abs(r[1] - r[2]))
            print(f"\nLedger {led}: {len(bad)} mismatches, largest {list_n}:")
            for b, e, a in bad[:list_n]:
                print(f"  {b:12} expected {e:>10,.2f}  KAcc {a:>10,.2f}  diff {e - a:>+10,.2f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--list", type=int, default=0, help="show the N largest mismatches per ledger")
    args = ap.parse_args()
    report(connect(args.db), args.list)
