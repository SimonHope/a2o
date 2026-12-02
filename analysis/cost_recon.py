"""Cost reconciliation: can we reproduce KAcc's product cost fields from history?

Usage:
    python3 -I analysis/cost_recon.py data/asco.sqlite [--show BCODE]

Fields in ICMAS: COSTAVG (average cost), COSTLAST (last cost), COSTNET,
DATELAST (date of last cost). Each hypothesis below is tested on every
product that has the field set (> 0) and at least one purchase line, and
the script prints how many products it reproduces to within 0.01 baht.

Findings (2026-12-02):
  * COSTLAST = last purchase line AMOUNT / (QTY x MTP), VAT as stored,
    returns skipped (97.0%). DATELAST = that purchase's date (99.0%).
  * COSTAVG is NOT a computed average. It equals COSTNET (95.5%) and is
    only filled on products edited after 2020; on the products where the
    formulas disagree, a moving average matches 4 of 271.
  * DISCNT = chained DISCNT1..5: 100 x (1 - prod(1 - d/100)) (99.96%).
  * COSTNET = list cost COSTSET1 x (1 - DISCNT/100), or the last purchase
    unit cost, whichever was written last (88% of products with purchases).
    Most of the rest equal an earlier purchase's cost: manual edits.
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import Result, close, connect, print_results  # noqa: E402


def load_purchases(con):
    """Purchase lines per product in posting order (date, then row id)."""
    rows = con.execute(
        """SELECT BCODE, ID, JOURMODE, BILLTYPE, BILLDATE, BILLNO, QTY, coalesce(MTP,1),
                  PRICE, AMOUNT, TAXIC, coalesce(CANCELED,'N')
           FROM PIDET ORDER BY BCODE, BILLDATE, ID"""
    ).fetchall()
    by = defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
    return by


def load_sales(con):
    rows = con.execute(
        """SELECT BCODE, ID, JOURMODE, BILLDATE, QTY * coalesce(MTP,1), coalesce(CANCELED,'N')
           FROM SIDET ORDER BY BCODE, BILLDATE, ID"""
    ).fetchall()
    by = defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
    return by


def unit_cost(line, vat_mode: str) -> float | None:
    _, _, mode, btype, _, _, qty, mtp, price, amount, taxic, _ = line
    if not qty or amount is None:
        return None
    u = amount / (qty * mtp)
    if vat_mode == "ex" and taxic == "Y":  # line amount includes 7% VAT
        u = u / 1.07
    return u



# ---- hypotheses -------------------------------------------------------------


def last_cost(lines, modes, vat_mode, skip_returns=True):
    for ln in reversed(lines):
        if ln[11] == "Y" or ln[2] not in modes:
            continue
        if skip_returns and (ln[6] or 0) <= 0:
            continue
        u = unit_cost(ln, vat_mode)
        if u is not None:
            return u, ln[4]
    return None, None


def simple_avg(lines, modes, vat_mode):
    q = a = 0.0
    for ln in lines:
        if ln[11] == "Y" or ln[2] not in modes or ln[9] is None:
            continue
        qq = (ln[6] or 0) * ln[7]
        amt = ln[9] / 1.07 if (vat_mode == "ex" and ln[10] == "Y") else ln[9]
        q += qq
        a += amt
    return a / q if q else None


def moving_avg(lines, sales, modes, vat_mode, beg_qty, beg_cost, floor_zero):
    """Perpetual weighted average: recompute on each purchase using qty on hand."""
    events = [(ln[4], 0, ln) for ln in lines if ln[11] != "Y" and ln[2] in modes]
    events += [(s[3], 1, s) for s in sales if s[5] != "Y" and s[2] in modes]
    events.sort(key=lambda e: (e[0] or "", e[1], e[2][1]))
    qty, avg = beg_qty, beg_cost
    for _, kind, ev in events:
        if kind == 1:
            qty -= ev[4] or 0
            continue
        qq = (ev[6] or 0) * ev[7]
        u = unit_cost(ev, vat_mode)
        if u is None or qq <= 0:
            qty += qq
            continue
        base = max(qty, 0) if floor_zero else qty
        if base + qq > 0:
            avg = (base * avg + qq * u) / (base + qq)
        else:
            avg = u
        qty += qq
    return avg


def chained_discount(ds) -> float:
    f = 1.0
    for d in ds:
        f *= 1 - (d or 0) / 100
    return round(100 * (1 - f), 2)


def results(con) -> list[Result]:
    prods = con.execute(
        """SELECT BCODE, COSTAVG, COSTLAST, COSTNET, DATELAST,
                  coalesce(QTYBEG1,0)+coalesce(QTYBEG2,0), coalesce(COSTBEG1,0)
           FROM ICMAS"""
    ).fetchall()
    purch = load_purchases(con)
    sales = load_sales(con)
    out: list[Result] = []

    all_modes = ("0", "1", "2")
    # name: (field, function, accepted)
    tests = {
        "COSTLAST = last purchase unit cost": (
            "COSTLAST", lambda p, L, S: last_cost(L, all_modes, "as")[0], True),
        "COSTLAST = last purchase unit ex-VAT": (
            "COSTLAST", lambda p, L, S: last_cost(L, all_modes, "ex")[0], False),
        "COSTLAST = last purchase, incl. returns": (
            "COSTLAST", lambda p, L, S: last_cost(L, all_modes, "as", skip_returns=False)[0], False),
        "COSTLAST = last non-VAT (mode 2) purchase": (
            "COSTLAST", lambda p, L, S: last_cost(L, ("2",), "as")[0], False),
        "COSTLAST = last VAT (mode 0/1) purchase": (
            "COSTLAST", lambda p, L, S: last_cost(L, ("0", "1"), "as")[0], False),
        "COSTNET = last purchase unit only": (
            "COSTNET", lambda p, L, S: last_cost(L, all_modes, "as")[0], False),
        "COSTAVG = COSTLAST": ("COSTAVG", lambda p, L, S: p[2], False),
        "COSTAVG = COSTNET (copy, no real average)": ("COSTAVG", lambda p, L, S: p[3], True),
        "COSTAVG = simple average of all purchases": (
            "COSTAVG", lambda p, L, S: simple_avg(L, all_modes, "as"), False),
        "COSTAVG = moving average": (
            "COSTAVG", lambda p, L, S: moving_avg(L, S, all_modes, "as", p[5], p[6], False), False),
        "COSTAVG = moving average, negative stock floored": (
            "COSTAVG", lambda p, L, S: moving_avg(L, S, all_modes, "as", p[5], p[6], True), False),
        "COSTAVG = moving average, ex-VAT, floored": (
            "COSTAVG", lambda p, L, S: moving_avg(L, S, all_modes, "ex", p[5], p[6], True), False),
    }
    col = {"COSTAVG": 1, "COSTLAST": 2, "COSTNET": 3}
    for name, (field, fn, accepted) in tests.items():
        n = ok = 0
        for p in prods:
            target = p[col[field]]
            L = purch.get(p[0], [])
            if not target or target <= 0 or not L:
                continue
            n += 1
            ok += close(fn(p, L, sales.get(p[0], [])), target)
        out.append(Result("cost", name, ok, n, accepted=accepted))

    extra = con.execute(
        "SELECT BCODE, COSTNET, COSTSET1, DISCNT, DISCNT1, DISCNT2, DISCNT3, DISCNT4, DISCNT5 FROM ICMAS"
    ).fetchall()
    n = ok = 0
    for b, net, cs, disc, *ds in extra:
        if any(ds):
            n += 1
            ok += abs(chained_discount(ds) - (disc or 0)) < 0.011
    out.append(Result("cost", "DISCNT = chained DISCNT1..5", ok, n))
    n = ok = 0
    for b, net, cs, disc, *_ in extra:
        L = purch.get(b)
        if not net or net <= 0 or not L:
            continue
        n += 1
        lst = cs * (1 - (disc or 0) / 100) if cs and cs > 0 else None
        ok += close(last_cost(L, all_modes, "as")[0], net) or (
            lst is not None and (close(lst, net) or close(round(lst, 2), net))
        )
    out.append(Result("cost", "COSTNET = list x (1-DISCNT%) or last purchase", ok, n))

    hits = sum(
        1 for p in prods
        if p[4] and purch.get(p[0]) and last_cost(purch[p[0]], all_modes, "as")[1] == p[4]
    )
    withdate = sum(1 for p in prods if p[4] and purch.get(p[0]))
    out.append(Result("cost", "DATELAST = date of last purchase", hits, withdate))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--show", help="print one product's purchases and the candidates")
    args = ap.parse_args()
    con = connect(args.db)
    print_results(results(con))

    if args.show:
        prods = con.execute(
            """SELECT BCODE, COSTAVG, COSTLAST, COSTNET, DATELAST,
                      coalesce(QTYBEG1,0)+coalesce(QTYBEG2,0), coalesce(COSTBEG1,0)
               FROM ICMAS"""
        ).fetchall()
        purch = load_purchases(con)
        p = next(x for x in prods if x[0] == args.show)
        print("\nICMAS:", dict(zip(["BCODE", "COSTAVG", "COSTLAST", "COSTNET", "DATELAST", "QTYBEG", "COSTBEG1"], p)))
        for ln in purch.get(args.show, []):
            print("  ", ln[2:], "unit", unit_cost(ln, "as"))


if __name__ == "__main__":
    main()
