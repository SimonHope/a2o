"""W3. Line and header arithmetic, VAT and rounding.

Usage:
    python3 -I analysis/pricing_math.py data/asco.sqlite [--examples RULE]

Tests on every sales (SIDET/SIMAS) and purchase (PIDET/PIMAS) document:

Line
  gross    = QTY x PRICE
  AMOUNT   = gross x (1 - DISCNT1%) x ... x (1 - DISCNT5%), rounded to 2 dp
  DED      = gross - AMOUNT  (the discount in baht)
Header
  lines    = sum of non-cancelled line AMOUNTs
  BEFORETAX, TAX, AFTERTAX:
    TAXIC = 'N' (price excludes VAT): BEFORETAX = lines - DEDUCT,
                                      TAX = round(BEFORETAX x VAT%, 2),
                                      AFTERTAX = BEFORETAX + TAX
    TAXIC = 'Y' (price includes VAT): AFTERTAX = lines - DEDUCT,
                                      BEFORETAX = round(AFTERTAX x 100 / (100 + VAT), 2),
                                      TAX = AFTERTAX - BEFORETAX
  payment split: CASHAMT + CHKAMT + DUEAMT = AFTERTAX
  DUEDATE  = last day of the month TERM/30 months after the bill month, plus
             one month when a sales bill is dated on or after the customer's
             cut-off day. KAcc writes that day on the bill in RE: "ตัด25",
             "ตัด20", or "สิ้นเดือน" (no cut-off). With neither RE nor TERM the
             bill is due on its own date. Purchases: no cut-off, and many are
             typed by hand.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import defaultdict
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import Result, close, connect, print_results  # noqa: E402


def r2(x: float) -> float:
    """Round half away from zero to 2 dp (how a cashier would round)."""
    return float(int(abs(x) * 100 + 0.5 + 1e-9)) / 100 * (1 if x >= 0 else -1)


def due_month_end(bill: date, term: int, cutoff: int) -> date:
    """Last day of the month that is TERM/30 months after the bill month,
    one month later when the bill is dated after the cut-off day."""
    months = term // 30 + (bill.day > cutoff)
    y, m = divmod(bill.month - 1 + months + 1, 12)   # month after the target
    return date(bill.year + y, m + 1, 1) - timedelta(days=1)


def due_by_round(bill: date, term: int, re_text: str) -> date:
    """The due date with the cut-off day KAcc wrote on the bill."""
    if not re_text and not term:
        return bill
    m = re.fullmatch(r"ตัด\s*(\d+)", re_text)
    return due_month_end(bill, term, int(m[1]) - 1 if m and int(m[1]) else 31)


def chain(gross, ds):
    f = 1.0
    for d in ds:
        f *= 1 - (d or 0) / 100
    return gross * f


def line_tests(con, side: str):
    table = "SIDET" if side == "sales" else "PIDET"
    rows = con.execute(
        f"""SELECT BILLNO, QTY, PRICE, DISCNT1, DISCNT2, DISCNT3, DISCNT4, DISCNT5, DED, AMOUNT
            FROM {table} WHERE coalesce(CANCELED,'N') <> 'Y' AND QTY IS NOT NULL
              AND PRICE IS NOT NULL AND AMOUNT IS NOT NULL"""
    ).fetchall()
    n = ok_amount = has_disc = ok_disc = ok_ded = 0
    bad = []
    for no, qty, price, d1, d2, d3, d4, d5, ded, amount in rows:
        n += 1
        gross = qty * price
        ds = (d1, d2, d3, d4, d5)
        exp = chain(gross, ds)
        good = close(r2(exp), amount) or close(exp, amount)
        ok_amount += good
        if any(ds):
            has_disc += 1
            ok_disc += good
            ok_ded += close(gross - amount, ded or 0)
        if not good and len(bad) < 10:
            bad.append((no, qty, price, ds, ded, amount, round(exp, 4)))
    return dict(n=n, ok_amount=ok_amount, has_disc=has_disc, ok_disc=ok_disc, ok_ded=ok_ded, bad=bad)


def header_tests(con, side: str):
    mas, det = ("SIMAS", "SIDET") if side == "sales" else ("PIMAS", "PIDET")
    # Purchase BILLNO is the supplier's own number and repeats across
    # suppliers, so purchases are matched on (JOURTYPE, BILLNO, ACCTNO).
    acct = "ACCTNO" if side == "purchases" else "''"
    lines = defaultdict(float)
    for jt, no, ac, amt in con.execute(
        f"SELECT JOURTYPE, BILLNO, {acct}, sum(AMOUNT) FROM {det} "
        f"WHERE coalesce(CANCELED,'N') <> 'Y' GROUP BY 1, 2, 3"
    ):
        lines[(jt, no, ac)] = amt or 0
    rows = con.execute(
        f"""SELECT JOURTYPE, BILLNO, {acct}, BILLTYPE, TAXIC, coalesce(VAT,0), coalesce(DISCOUNT,0), coalesce(DEDUCT,0),
                   BEFORETAX, TAX, AFTERTAX, CASHAMT, CHKAMT, DUEAMT, BILLDATE, TERM, DUEDATE,
                   coalesce(CANCELED,'N'), trim(coalesce(PO,'')), coalesce(EXEMPT,0),
                   {"trim(coalesce(RE,''))" if side == "sales" else "''"}, {"CASHED" if side == "sales" else "'N'"}
            FROM {mas}"""
    ).fetchall()
    # Original bills a return can point to (its PO field), by (BILLNO, ACCTNO for purchases)
    originals = {}
    for r in rows:
        if r[3] != "2" and r[17] != "Y":
            originals.setdefault((r[1], r[2]), (r[14], (r[8] or 0) + r[19]))
    c = defaultdict(int)
    examples = defaultdict(list)

    def hit(rule, good, ex):
        c[rule + ":n"] += 1
        c[rule] += bool(good)
        if not good and len(examples[rule]) < 8:
            examples[rule].append(ex)

    for (jt, no, ac, btype, taxic, vat, disc, deduct, bt, tax, at, cash, chk, due,
         bdate, term, duedate, canceled, po, exempt, re_text, cashed) in rows:
        if canceled == "Y":
            c["cancelled"] += 1
            continue
        key = (jt, no, ac)
        if btype == "2":
            # Returns: DEDUCT holds something else (likely the original bill's
            # amount), so the lines add up to the total without it.
            c["returns"] += 1
            # The return forms print PO as "original tax invoice no.", DUEDATE as its date and
            # DEDUCT as "value per original tax invoice" (FORMS.md, BUSINESS_RULES.md F).
            if po:
                orig = originals.get((po, ac))
                hit("returns: PO = an earlier bill's number (the original invoice)", orig, (no, po))
                if orig:
                    hit("returns: DUEDATE = original invoice's BILLDATE", orig[0] == duedate, (no, po, duedate, orig[0]))
                    if deduct:
                        hit("returns: DEDUCT = original invoice's BEFORETAX + EXEMPT",
                            close(orig[1], deduct), (no, po, deduct, orig[1]))
            if key in lines:
                total = at if taxic == "Y" else bt
                hit("returns: lines = total, DEDUCT not subtracted", close(lines[key], total or 0),
                    (no, lines[key], deduct, total))
            continue
        if key not in lines:
            c["no lines"] += 1
            continue
        ls = lines[key]
        bt, tax, at = bt or 0, tax or 0, at or 0
        if taxic == "Y":
            # 1. lines (- DEDUCT) = AFTERTAX
            hit("total: lines - DEDUCT = AFTERTAX (VAT incl.)", close(ls - deduct, at), (no, ls, deduct, at))
            hit("total: lines = AFTERTAX, ignoring DEDUCT (VAT incl.)", close(ls, at), (no, ls, deduct, at))
            # 2. VAT split
            if vat:
                hit("VAT incl.: BEFORETAX = round(AFTERTAX x 100/(100+VAT), 2)",
                    close(r2(at * 100 / (100 + vat)), bt), (no, at, bt, vat))
                hit("VAT incl.: TAX = AFTERTAX - BEFORETAX", close(at - bt, tax), (no, at, bt, tax))
                hit("VAT incl.: TAX = round(BEFORETAX x VAT%) [rejected]",
                    close(r2(bt * vat / 100), tax), (no, bt, tax))
        else:
            hit("total: lines - DEDUCT = BEFORETAX (VAT excl.)", close(ls - deduct, bt), (no, ls, deduct, bt))
            hit("total: lines = BEFORETAX, ignoring DEDUCT (VAT excl.)", close(ls, bt), (no, ls, deduct, bt))
            if vat:
                hit("VAT excl.: TAX = round(BEFORETAX x VAT%, 2)", close(r2(bt * vat / 100), tax), (no, bt, vat, tax))
            else:
                hit("no VAT: TAX = 0", close(tax, 0), (no, tax))
            hit("AFTERTAX = BEFORETAX + TAX", close(bt + tax, at), (no, bt, tax, at))
        if cash is not None or chk is not None or due is not None:
            hit("CASHAMT + CHKAMT + DUEAMT = AFTERTAX",
                close((cash or 0) + (chk or 0) + (due or 0), at), (no, cash, chk, due, at))
        if bdate and duedate and term is not None:
            B, t = date.fromisoformat(bdate), int(term)
            hit("DUEDATE = BILLDATE + TERM days [rejected]",
                (B + timedelta(days=t)).isoformat() == duedate, (no, bdate, term, duedate))
            if side == "sales" and btype == "1" and cashed != "Y":
                for since in ("", "2023-01-01"):
                    if bdate >= since:
                        hit("credit bills: DUEDATE = end of month(bill month + TERM/30, +1 from the cut-off day in RE)"
                            + (", since 2023" if since else ""),
                            due_by_round(B, t, re_text).isoformat() == duedate, (no, bdate, term, re_text, duedate))
            for cut in (24, 31):
                label = "+1 if after the 24th" if cut == 24 else "no billing cut-off"
                rej = "" if (side, cut) == ("purchases", 31) else " [rejected]"
                hit(f"DUEDATE = end of month(bill month + TERM/30, {label}){rej}",
                    due_month_end(B, t, cut).isoformat() == duedate, (no, bdate, term, duedate))
    return c, examples


def term_source(con, side: str):
    mas, acct = ("SIMAS", "ARMAS") if side == "sales" else ("PIMAS", "APMAS")
    n, ok = con.execute(
        f"""SELECT count(*), sum(m.TERM = a.TERM) FROM {mas} m
            JOIN (SELECT ACCTNO, max(TERM) TERM FROM {acct} GROUP BY ACCTNO) a USING (ACCTNO)
            WHERE m.TERM IS NOT NULL AND a.TERM IS NOT NULL"""
    ).fetchone()
    return ok or 0, n or 0


def results(con) -> list[Result]:
    out = []
    for side in ("sales", "purchases"):
        lt = line_tests(con, side)
        out.append(Result("math", f"{side}: line AMOUNT = QTY x PRICE x discount chain", lt["ok_amount"], lt["n"]))
        if lt["has_disc"]:
            out.append(Result("math", f"{side}: same, lines that have discounts", lt["ok_disc"], lt["has_disc"]))
            out.append(Result("math", f"{side}: DED = QTY x PRICE - AMOUNT", lt["ok_ded"], lt["has_disc"]))
        c, _ = header_tests(con, side)
        for rule in sorted(k for k in c if not k.endswith(":n") and k not in ("cancelled", "no lines", "returns")):
            rejected = "[rejected]" in rule or "ignoring DEDUCT" in rule
            out.append(Result("math", f"{side}: {rule.replace(' [rejected]', '')}", c[rule], c[rule + ':n'],
                              accepted=not rejected))
        ok, n = term_source(con, side)
        out.append(Result("math", f"{side}: TERM = customer/supplier default TERM", ok, n))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--examples", help="print failing examples for rules containing this text")
    args = ap.parse_args()
    con = connect(args.db)
    print_results(results(con))
    if args.examples:
        for side in ("sales", "purchases"):
            c, ex = header_tests(con, side)
            for rule, items in ex.items():
                if args.examples.lower() in rule.lower():
                    print(f"\n{side}: {rule}")
                    for e in items:
                        print("   ", e)
            if args.examples.lower() in "line":
                for e in line_tests(con, side)["bad"]:
                    print(f"   {side} line:", e)


if __name__ == "__main__":
    main()
