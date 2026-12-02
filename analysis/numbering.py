"""W2. How KAcc builds document numbers.

Usage:
    python3 -I analysis/numbering.py data/asco.sqlite

Two numbering models were found:

counter  prefix + running number. The prefix comes from CONFIG
         (Conf<JOURMODE><SJ|PJ><BILLTYPE>Book<n>RunBegin, e.g. "BN"). Each new
         document gets the previous number + 1, in the order documents are
         entered (row ID). The digits after the prefix *look* like a
         Buddhist-era year (BN63..., BN64...), but they are only the start
         value someone typed when resetting the counter; the reset doesn't
         happen on 1 January.
daily    prefix + BE year YY + working-day counter NNNN + "-" + number within the day
         (BV670096-01 = first VAT bill of the 96th trading day of BE 2567).

For counter series the script measures, in entry order:
  +1          next number = previous + 1
  jump        number goes up by more than 1 (a number was skipped or typed)
  drop        number goes down (back-dated entry or a manual reset)
  typed char  number ends in a non-digit (e.g. "BN6406562.", "BN6306428ก"):
              someone edited the number by hand, usually to avoid a duplicate
For daily series: one bill date per day-group, counter +1 per new date, numbers 1..n.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import Result, connect, print_results  # noqa: E402

# name, table, number column, date column, where, model, prefix
SERIES = [
    ("Sales BN (non-VAT book 1)", "SIMAS", "BILLNO", "BILLDATE", "BILLNO LIKE 'BN%' AND BILLNO NOT LIKE 'BNR%'", "counter", "BN"),
    ("Sales PBN (non-VAT book 3)", "SIMAS", "BILLNO", "BILLDATE", "BILLNO LIKE 'PBN%'", "counter", "PBN"),
    ("Sales CBN (non-VAT book 2)", "SIMAS", "BILLNO", "BILLDATE", "BILLNO LIKE 'CBN%'", "counter", "CBN"),
    ("Sales CV (VAT book 2)", "SIMAS", "BILLNO", "BILLDATE", "BILLNO LIKE 'CV%'", "counter", "CV"),
    ("Sales BV (VAT book 1)", "SIMAS", "BILLNO", "BILLDATE", "BILLNO LIKE 'BV%'", "daily", "BV"),
    ("Billing notes IV (non-VAT)", "RVMAS", "NOTENO", "NOTEDATE", "JOURTYPE = 'NR' AND NOTENO LIKE 'IV%'", "counter", "IV"),
    ("Billing notes 00 (VAT)", "RVMAS", "NOTENO", "NOTEDATE", "JOURTYPE = 'NR' AND NOTENO LIKE '00%'", "counter", ""),
    ("Purchase orders PO", "POMAS", "DOCNO", "DOCDATE", "1", "counter", "PO"),
    ("Purchase requests PO (PRMAS)", "PRMAS", "DOCNO", "DOCDATE", "1", "counter", "PO"),
    ("Quotations Q", "SQMAS", "DOCNO", "DOCDATE", "1", "counter", "Q"),
]
MIN_ROWS_FOR_RULE = 50


def be_ymd(date: str) -> str:
    return f"{(int(date[:4]) + 543) % 100:02d}{date[5:7]}{date[8:10]}"


def counter_stats(rows, prefix):
    """rows: (id, number, date) in entry order."""
    steps = Counter()
    typed = 0
    nums = []
    for _id, no, _d in rows:
        m = re.fullmatch(re.escape(prefix) + r"(\d+)(\D*)", no.strip())
        if not m:
            steps["unparsed"] += 1
            continue
        if m.group(2):
            typed += 1
            continue
        nums.append(int(m.group(1)))
    for a, b in zip(nums, nums[1:]):
        d = b - a
        steps["+1" if d == 1 else "same" if d == 0 else "jump" if d > 1 else "drop"] += 1
    dups = len(nums) - len(set(nums))
    return dict(steps=steps, typed=typed, dups=dups, clean=len(nums))


def daily_stats(rows, prefix):
    """BV model: prefix + BE year YY + day counter NNNN + '-' + number in the day.

    rows: (id, number, date, customer)."""
    parsed = year_ok = 0
    groups = defaultdict(list)          # (yy, day counter) -> [(seq, date, customer)]
    for _id, no, d, cust in rows:
        m = re.fullmatch(re.escape(prefix) + r"(\d{2})(\d{4})-(\d+)", no.strip())
        if not m or not d:
            continue
        parsed += 1
        yy, day, seq = m.group(1), int(m.group(2)), int(m.group(3))
        year_ok += yy == f"{(int(d[:4]) + 543) % 100:02d}"
        groups[(yy, day)].append((seq, d, cust))
    one_date = sum(1 for g in groups.values() if len({x[1] for x in g}) == 1)
    complete = sum(1 for g in groups.values() if sorted(x[0] for x in g) == list(range(1, len(g) + 1)))
    one_per_customer = sum(1 for g in groups.values() if len({x[2] for x in g}) == len(g))
    dups = sum(len(g) - len({x[0] for x in g}) for g in groups.values())
    # day counter: within a year, +1 for each new bill date in date order
    by_year = defaultdict(list)
    for (yy, day), g in groups.items():
        by_year[yy].append((g[0][1], day))
    steps = total_steps = 0
    for days in by_year.values():
        days.sort()
        for (d1, c1), (d2, c2) in zip(days, days[1:]):
            total_steps += 1
            steps += c2 == c1 + 1
    return dict(parsed=parsed, year_ok=year_ok, days=len(groups), one_date=one_date,
                complete=complete, one_per_customer=one_per_customer, dups=dups,
                counter_steps=steps, counter_total=total_steps)


def load(con, spec):
    name, table, col, date_col, where, model, prefix = spec
    extra = ", ACCTNO" if model == "daily" else ""
    return con.execute(
        f"SELECT ID, {col}, {date_col}{extra} FROM {table} WHERE {where} AND {col} IS NOT NULL ORDER BY ID"
    ).fetchall()


def results(con) -> list[Result]:
    out = []
    for spec in SERIES:
        name, *_, model, prefix = spec
        rows = load(con, spec)
        if len(rows) < MIN_ROWS_FOR_RULE:
            continue
        if model == "counter":
            s = counter_stats(rows, prefix)
            n = sum(v for k, v in s["steps"].items() if k != "unparsed")
            out.append(Result("numbering", f"{name}: next = previous + 1 (entry order)", s["steps"]["+1"], n,
                              note=f"{s['typed']} hand-edited, {s['dups']} duplicates"))
        else:
            s = daily_stats(rows, prefix)
            out.append(Result("numbering", f"{name}: BE year in number = bill year", s["year_ok"], s["parsed"]))
            out.append(Result("numbering", f"{name}: each day-group has one bill date", s["one_date"], s["days"]))
            out.append(Result("numbering", f"{name}: day counter +1 per new bill date", s["counter_steps"],
                              s["counter_total"]))
            out.append(Result("numbering", f"{name}: numbers in a day run 1..n", s["complete"], s["days"],
                              note=f"{s['dups']} duplicates"))
            out.append(Result("numbering", f"{name}: one bill per customer per day", s["one_per_customer"],
                              s["days"], note="common pattern, not a rule", accepted=False))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    args = ap.parse_args()
    con = connect(args.db)
    print(f"{'Series':30} {'rows':>8}  model    details")
    for spec in SERIES:
        name, *_, model, prefix = spec
        rows = load(con, spec)
        if model == "counter":
            s = counter_stats(rows, prefix)
            st = s["steps"]
            n = sum(v for k, v in st.items() if k != "unparsed")
            pct = f"{st['+1'] / n:.1%}" if n else "-"
            print(f"{name:30} {len(rows):>8,}  counter  +1 {st['+1']:,} ({pct}), jump {st['jump']}, "
                  f"drop {st['drop']}, same {st['same']}, hand-edited {s['typed']}, duplicates {s['dups']}")
        else:
            s = daily_stats(rows, prefix)
            print(f"{name:30} {len(rows):>8,}  daily    year ok {s['year_ok']:,}/{s['parsed']:,}, "
                  f"day-groups {s['days']:,} (one date: {s['one_date']:,}, numbered 1..n: {s['complete']:,}, "
                  f"one per customer: {s['one_per_customer']:,}), day counter +1: "
                  f"{s['counter_steps']:,}/{s['counter_total']:,}, duplicates {s['dups']}")
    n, lens = con.execute("SELECT count(*), count(DISTINCT length(BILLNO)) FROM PIMAS").fetchone()
    print(f"\nPurchase BILLNO: {n:,} supplier numbers (not a KAcc series), {lens} different lengths")
    print()
    print_results(results(con))


if __name__ == "__main__":
    main()
