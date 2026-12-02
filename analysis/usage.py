"""W1. Which KAcc modules does ASCO actually use?

Usage:
    python3 -I analysis/usage.py data/asco.sqlite [--md]

Each of the 93 modules from Local.ini [Module] is mapped to the table that
records its work (if any). The script counts that table's rows per year,
finds the last activity, checks whether anyone has been granted the module
in RIGHTS, and gives a verdict:

    used           documents every year, still in 2025
    rarely used    fewer than 12 documents a year on average
    stopped        has data, but nothing in the 260 days before the backup
                   (for the 2025-09-18 backup: nothing since 2025-01-01)
    unused         its table is empty
    report         a report or print screen with no table of its own; it can
                   only be as used as the module it reports on
    no data        a setup/system screen that leaves no rows we can see

RIGHTS shows what people may open, not what they open. The ADMIN login
isn't in RIGHTS, so "no one has access" doesn't prove a module is unused.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import backup_date, connect  # noqa: E402
from datetime import timedelta

FIRST_YEAR = 2020
STOPPED_DAYS = 260  # no activity in this many days before the backup = "stopped"

# Evidence specs: (table, date expression, where clause). None = no own table.
SI = ("SIMAS", "BILLDATE", "1")
PI = ("PIMAS", "BILLDATE", "1")
MODULES = [
    # code, name, kind, evidence, source module for reports
    ("KACC-101", "Sales tax invoices", "doc", SI, None),
    ("KACC-102", "Quotations", "doc", ("SQMAS", "DOCDATE", "1"), None),
    ("KACC-103", "Sales orders", "doc", ("SOMAS", "NULL", "1"), None),
    ("KACC-104", "Daily sales report", "report", None, "KACC-101"),
    ("KACC-105", "Monthly sales report", "report", None, "KACC-101"),
    ("KACC-106", "Sales by customer", "report", None, "KACC-101"),
    ("KACC-107", "Sales by salesperson", "report", None, "KACC-101"),
    ("KACC-108", "Sales by remark", "report", None, "KACC-101"),
    ("KACC-109", "Sales by product category", "report", None, "KACC-101"),
    ("KACC-110", "Sales VAT report", "report", None, "KACC-101"),
    ("KACC-111", "Selling price history", "report", None, "KACC-101"),
    ("KACC-112", "POS: point-of-sale entry", "doc", ("SAMAS", "NULL", "1"), None),
    ("KACC-113", "POS: daily sales report", "report", None, "KACC-112"),
    ("KACC-114", "POS: monthly sales report", "report", None, "KACC-112"),
    ("KACC-115", "POS: online sales report", "report", None, "KACC-112"),
    ("KACC-116", "POS: issue tax invoice", "report", None, "KACC-112"),
    ("KACC-201", "Purchase tax invoices", "doc", PI, None),
    ("KACC-202", "Purchase requests (ใบเสนอซื้อ)", "doc", ("PRMAS", "DOCDATE", "1"), None),
    ("KACC-203", "Purchase orders", "doc", ("POMAS", "DOCDATE", "1"), None),
    ("KACC-204", "Daily purchases report", "report", None, "KACC-201"),
    ("KACC-205", "Monthly purchases report", "report", None, "KACC-201"),
    ("KACC-206", "Purchases by supplier", "report", None, "KACC-201"),
    ("KACC-207", "Purchases by staff", "report", None, "KACC-201"),
    ("KACC-208", "Purchases by remark", "report", None, "KACC-201"),
    ("KACC-209", "Purchases by product category", "report", None, "KACC-201"),
    ("KACC-210", "Purchase VAT report", "report", None, "KACC-201"),
    ("KACC-211", "Purchase price history", "report", None, "KACC-201"),
    ("KACC-301", "Product categories", "master", ("ICMAIN", "NULL", "1"), None),
    ("KACC-302", "Product master file", "master", ("ICMAS", "DATEUPDATE", "1"), None),
    ("KACC-303", "Print product list", "report", None, "KACC-302"),
    ("KACC-304", "Print price labels", "doc", ("ICLABEL", "BILLDATE", "BILLDATE <= '{backup}'"), None),
    ("KACC-305", "Stock issue slips", "doc", ("WHMAS", "NULL", "1"), None),
    ("KACC-306", "Goods received slips", "doc", ("ICDET", "NULL", "1"), None),
    ("KACC-307", "Stock on hand report", "report", None, "KACC-302"),
    ("KACC-308", "Products and raw materials report", "report", None, "KACC-302"),
    ("KACC-309", "Reorder point report", "doc", ("ICLOW", "BILLDATE", "1"), None),
    ("KACC-310", "Stock count", "doc", ("ICAUDIT", "NULL", "1"), None),
    ("KACC-311", "Stock quantity adjustment", "doc", ("ICCHG", "NULL", "1"), None),
    ("KACC-401", "Customer master file", "master", ("ARMAS", "NULL", "1"), None),
    ("KACC-402", "Customer billing notes", "doc", ("RVMAS", "NOTEDATE", "JOURTYPE = 'NR'"), None),
    ("KACC-403", "Receipt vouchers", "doc", ("RVMAS", "VOUCDATE", "JOURTYPE IN ('CR', 'SJ')"), None),
    ("KACC-404", "Daily receipts report", "report", None, "KACC-403"),
    ("KACC-405", "Monthly receipts report", "report", None, "KACC-403"),
    ("KACC-406", "Outstanding receivables report", "report", None, "KACC-402"),
    ("KACC-407", "Unpaid sales bills report", "report", None, "KACC-402"),
    ("KACC-408", "Monthly receivables balance", "report", None, "KACC-402"),
    ("KACC-501", "Supplier master file", "master", ("APMAS", "NULL", "1"), None),
    ("KACC-502", "Supplier billing notes", "doc", ("PVMAS", "NOTEDATE", "JOURTYPE = 'NP'"), None),
    ("KACC-503", "Payment vouchers", "doc", ("PVMAS", "VOUCDATE", "JOURTYPE IN ('CP', 'PJ')"), None),
    ("KACC-504", "Daily payments report", "report", None, "KACC-503"),
    ("KACC-505", "Payments summary", "report", None, "KACC-503"),
    ("KACC-506", "Outstanding payables report", "report", None, "KACC-502"),
    ("KACC-507", "Unpaid purchase bills report", "report", None, "KACC-502"),
    ("KACC-508", "Monthly payables balance", "report", None, "KACC-502"),
    ("KACC-601", "Cheques received register", "doc", ("BRDET", "VOUCDATE", "1"), None),
    ("KACC-602", "Cheques paid register", "doc", ("BPDET", "VOUCDATE", "1"), None),
    ("KACC-603", "Cheques on hand", "report", None, "KACC-601"),
    ("KACC-604", "Post-dated cheques paid", "report", None, "KACC-602"),
    ("KACC-605", "Bank deposits and withdrawals", "doc", ("BKTRNS", "DOCDATE", "1"), None),
    ("KACC-606", "Bank accounts", "setup", None, None),
    ("KACC-701", "Cash receipts journal", "doc", ("GJMAS", "NULL", "1"), None),
    ("KACC-702", "Cash payments journal", "doc", ("GJMAS", "NULL", "1"), None),
    ("KACC-703", "Credit sales journal", "doc", ("GJMAS", "NULL", "1"), None),
    ("KACC-704", "Credit purchases journal", "doc", ("GJMAS", "NULL", "1"), None),
    ("KACC-705", "Expenses journal", "doc", ("GJMAS", "NULL", "1"), None),
    ("KACC-706", "General journal", "doc", ("GJMAS", "NULL", "1"), None),
    ("KACC-707", "General ledger", "doc", ("GLDET", "NULL", "1"), None),
    ("KACC-708", "Fixed asset register", "doc", ("ASDET", "NULL", "1"), None),
    ("KACC-709", "Depreciation", "doc", ("ASDET", "NULL", "1"), None),
    ("KACC-710", "Chart of accounts", "master", ("CHMAS", "NULL", "1"), None),
    ("KACC-711", "Opening balances", "setup", None, None),
    ("KACC-712", "Financial statement layouts", "doc", ("FIMAS", "NULL", "1"), None),
    ("KACC-713", "Trial balance", "report", None, "KACC-707"),
    ("KACC-714", "Adjusting entries", "doc", ("GJMAS", "NULL", "1"), None),
    ("KACC-715", "Worksheet", "report", None, "KACC-707"),
    ("KACC-716", "Financial statements", "report", None, "KACC-707"),
    ("KACC-801", "Phone book", "master", ("PHONE", "NULL", "1"), None),
    ("KACC-802", "Clock in", "doc", ("PSDET", "PS_DATE", "1"), None),
    ("KACC-803", "Clock out", "doc", ("PSDET", "PS_DATE", "1"), None),
    ("KACC-804", "Time clock report", "report", None, "KACC-802"),
    ("KACC-805", "Employee list", "master", ("PSMAS", "NULL", "1"), None),
    ("KACC-806", "User permissions", "master", ("RIGHTS", "NULL", "1"), None),
    ("KACC-807", "Business information", "setup", None, None),
    ("KACC-808", "Month-end closing", "doc", ("MLIST", "ENDDATE", "CLOSED = 'Y'"), None),
    ("KACC-901", "Backup", "setup", None, None),
    ("KACC-902", "Rebuild / re-sort data", "setup", None, None),
    ("KACC-903", "Restore", "setup", None, None),
    ("KACC-904", "Browse data files", "setup", None, None),
    ("KACC-A01", "Repair intake tickets", "doc", ("SVMAS", "NULL", "1"), None),
    ("KACC-A02", "Open repairs report", "report", None, "KACC-A01"),
    ("KACC-A03", "Repairs awaiting pickup", "report", None, "KACC-A01"),
    ("KACC-A04", "Repair results summary", "report", None, "KACC-A01"),
    ("KACC-A05", "Completed repairs summary", "report", None, "KACC-A01"),
]


def windows(con):
    """Years shown and the 'stopped' cut-off, derived from the backup date."""
    b = backup_date(con)
    return list(range(FIRST_YEAR, b.year + 1)), (b - timedelta(days=STOPPED_DAYS)).isoformat(), b.isoformat()


def evidence(con, spec, years, backup):
    table, date_expr, where = spec
    where = where.format(backup=backup)
    total, last = con.execute(
        f"SELECT count(*), max({date_expr}) FROM {table} WHERE {where}"
    ).fetchone()
    per_year = {y: 0 for y in years}
    if date_expr != "NULL":
        for y, n in con.execute(
            f"SELECT substr({date_expr}, 1, 4), count(*) FROM {table} "
            f"WHERE {where} GROUP BY 1"
        ):
            if y and y.isdigit() and int(y) in per_year:
                per_year[int(y)] = n
    return total, last, per_year


def verdict(kind, total, last, per_year, cutoff) -> str:
    if total == 0:
        return "unused"
    if kind == "master":
        return "used"
    if last is None:
        return "used (no dates)"
    if last < cutoff:
        return f"stopped (last {last[:7]})"
    active = [n for n in per_year.values() if n]
    if active and sum(active) / len(active) < 12:
        return "rarely used"
    return "used"


def analyse(con):
    years, cutoff, backup = windows(con)
    granted = {
        m: n for m, n in con.execute(
            "SELECT MODULENO, count(DISTINCT PS_ID) FROM RIGHTS GROUP BY 1"
        )
    }
    rows, by_code = [], {}
    for code, name, kind, spec, source in MODULES:
        total = last = None
        per_year = {}
        if spec:
            total, last, per_year = evidence(con, spec, years, backup)
            v = verdict(kind, total, last, per_year, cutoff)
        elif kind == "report":
            v = None  # filled in from its source below
        else:
            v = "no data"
        row = dict(code=code, name=name, kind=kind, table=spec[0] if spec else "",
                   total=total, last=last, per_year=per_year, source=source,
                   users=granted.get(code, 0), verdict=v)
        rows.append(row)
        by_code[code] = row
    for row in rows:
        if row["verdict"] is None:
            src = by_code[row["source"]]["verdict"]
            row["verdict"] = f"report on {row['source']} ({src})"
    return rows


def summary(rows) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        key = r["verdict"].split(" (")[0]
        if key.startswith("report on"):
            key = "report, source used" if "(used" in r["verdict"] else "report, source unused/rare"
        out[key] = out.get(key, 0) + 1
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--md", action="store_true", help="print a Markdown table")
    args = ap.parse_args()
    con = connect(args.db)
    rows = analyse(con)
    YEARS = windows(con)[0]
    years = " | ".join(str(y) for y in YEARS)
    if args.md:
        print(f"| Code | Module | Table | Rows | {years} | Last | Users with access | Verdict |")
        print("|---|---|---|---|" + "---|" * len(YEARS) + "---|---|---|")
    for r in rows:
        py = r["per_year"]
        cells = [py.get(y, "") if r["table"] and r["kind"] != "master" else "" for y in YEARS]
        total = "" if r["total"] is None else f"{r['total']:,}"
        last = (r["last"] or "")[:10]
        if args.md:
            yc = " | ".join(f"{c:,}" if isinstance(c, int) else "" for c in cells)
            print(f"| {r['code']} | {r['name']} | {r['table'] or '–'} | {total} | {yc} | {last} | {r['users']} | {r['verdict']} |")
        else:
            yc = " ".join(f"{c:>7,}" if isinstance(c, int) else " " * 7 for c in cells)
            print(f"{r['code']}  {r['name'][:34]:34} {r['table'][:8]:8} {total:>9} {yc}  {last:10}  users {r['users']:>2}  {r['verdict']}")
    print()
    for k, v in sorted(summary(rows).items(), key=lambda x: -x[1]):
        print(f"{k:30} {v:>3}")


if __name__ == "__main__":
    main()
