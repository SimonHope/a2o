"""Compare two imported KAcc backups, e.g. the 2025-09-18 one and a fresh one.

Usage:
    python3 -I analysis/compare_backups.py OLD.sqlite NEW.sqlite [--rules] [--columns]
    python3 -I analysis/compare_backups.py BEFORE.sqlite AFTER.sqlite --details   # VM tests

Import the new backup first:
    python3 -I importer/import_to_sqlite.py "<new backup folder>" data/asco_<yyyymmdd>.sqlite

Sections
  1. Backup dates and how many documents are new.
  2. Tables: row counts old vs new, tables or columns that appeared or disappeared.
  3. History: rows of the old backup that were changed or deleted in the new one,
     matched on the table's ID column. For documents, changes to bills dated
     before the old backup are history edits. --columns lists which columns changed.
     If IDs turn out to be renumbered, this is reported, and documents are
     matched on their business key instead.
  4. With --rules: every business rule re-checked on both backups, side by side.
     Takes about 4 minutes (two full runs of run_all).
  5. Module usage verdicts (W1) that changed.
  6. With --details: the actual rows that were added, changed (old -> new value
     per column) or deleted, up to --limit rows per table. Meant for the VM tests
     (VM_TEST_PROTOCOL.md): back up, enter one test document, back up again, and
     see exactly what KAcc wrote. Sections 4-5 are skipped with --details unless asked.

PRIVACY: sections 1-5 print table and column names, counts and percentages only.
--details prints row values, but always masks name, address, contact and password
columns (MASKED below). Use --details on test backups, not to browse real data.
"""
from __future__ import annotations

import argparse
import importlib
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usage  # noqa: E402
from lib import backup_date, connect  # noqa: E402
from run_all import CHECKS  # noqa: E402

# documents: table -> date column (changes to rows dated before the old backup are history edits)
DOCS = {"SIMAS": "BILLDATE", "SIDET": "BILLDATE", "PIMAS": "BILLDATE", "PIDET": "BILLDATE",
        "RVMAS": "JOURDATE", "PVMAS": "JOURDATE"}
# Business keys, used when KAcc has renumbered a table's IDs (its "rebuild / re-sort data",
# KACC-902, does this; seen between the 2022 and 2025 backups). Unique or nearly unique
# in the backups checked; counts use distinct old rows, so a rare duplicate can't inflate them.
KEYS = {
    "SIMAS": ("JOURTYPE", "BILLNO"),
    "SIDET": ("JOURTYPE", "BILLNO", "LINE"),
    "PIMAS": ("JOURTYPE", "BILLNO", "ACCTNO"),   # purchase BILLNO is the supplier's own number
    "PIDET": ("JOURTYPE", "BILLNO", "ACCTNO", "LINE"),
    "RVMAS": ("JOURTYPE", "NOTENO"),
    "PVMAS": ("JOURTYPE", "NOTENO"),
    "ICMAS": ("BCODE",), "ARMAS": ("ACCTNO",), "APMAS": ("ACCTNO",), "CHMAS": ("ACCTNO",),
    "CONFIG": ("CONFIG_SECTION", "CONFIG_KEY"), "RIGHTS": ("PS_ID", "MODULENO"),
    "PSMAS": ("PS_ID",), "USERS": ("LOGONNAME",), "MLIST": ("JOURMODE", "PERIOD", "PERIODNO"),
    "ICMAIN": ("MAIN",), "ICLOW": ("BILLNO", "BCODE"), "ICLABEL": ("BILLNO", "BCODE"),
    "BPDET": ("JOURTYPE", "VOUCNO", "CHKNO"), "POMAS": ("DOCNO",), "PODET": ("DOCNO", "LINE"),
    "SQMAS": ("DOCNO",), "SQDET": ("DOCNO", "LINE"),
}
RENUMBERED = 0.9   # below this share of IDs keeping their key, match on the key instead
MASKED = {"ACCTNAME", "ADDR1", "ADDR2", "CONTACT", "PHONE", "MOBILE", "FAX", "EMAIL", "ATTN",
          "SANAME", "PS_FULLNAME", "PS_PASSWORD", "DISPLAYNAME", "LOGONNAME", "PASSWORDHASHHEXA",
          "DATA", "BANKNAME", "CHKNO", "CARDNAME"}
FLAG_POINTS = 1.0   # flag a rule whose match rate moved by at least this many points
SKIP = ("_import_", "sqlite_")


def tables(con, schema="main"):
    return {
        name: [r[1] for r in con.execute(f'PRAGMA {schema}.table_info("{name}")')]
        for (name,) in con.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type = 'table'")
        if not name.startswith(SKIP)
    }


def count(con, schema, table):
    return con.execute(f'SELECT count(*) FROM {schema}."{table}"').fetchone()[0]


def section_dates(con, old, new):
    bo, bn = backup_date(old), backup_date(new)
    print("1. Backup dates (latest sales bill date)")
    print(f"   old: {bo}   new: {bn}   ({(bn - bo).days} days later)")
    for t in ("SIMAS", "PIMAS"):
        _, missing, _ = matching(con, t, KEYS[t], new_side=True)
        added, after = con.execute(
            f'SELECT count(*), sum(x.BILLDATE > ?) FROM n."{t}" x WHERE {missing}',
            (bo.isoformat(),)).fetchone()
        print(f"   {t}: {added:,} documents not in the old backup ({after or 0:,} dated after it)")
    print()


def section_tables(con, to, tn):
    print("2. Tables (row counts)")
    print(f"   {'table':10} {'old':>10} {'new':>10} {'change':>10}")
    for t in sorted(set(to) | set(tn)):
        o = count(con, "main", t) if t in to else None
        n = count(con, "n", t) if t in tn else None
        if o == n:
            continue
        fmt = lambda v: "-" if v is None else f"{v:,}"
        diff = "" if o is None or n is None else f"{n - o:+,}"
        note = "  NEW TABLE" if o is None else "  GONE" if n is None else ""
        print(f"   {t:10} {fmt(o):>10} {fmt(n):>10} {diff:>10}{note}")
    same = sum(1 for t in set(to) & set(tn) if count(con, "main", t) == count(con, "n", t))
    print(f"   ({same} tables with the same row count not shown)")
    for t in sorted(set(to) & set(tn)):
        added = [c for c in tn[t] if c not in to[t]]
        gone = [c for c in to[t] if c not in tn[t]]
        if added or gone:
            print(f"   columns {t}: added {added or '-'}, removed {gone or '-'}")
    print()


def id_stable(con, t, key):
    """Share of common IDs whose business key is the same in both backups."""
    if not key:
        return None
    cond = " AND ".join(f"o.{k} IS x.{k}" for k in key)
    n, same = con.execute(
        f'SELECT count(*), sum({cond}) FROM main."{t}" o JOIN n."{t}" x ON x.ID = o.ID').fetchone()
    return (same or 0) / n if n else None


def matching(con, t, key, new_side=False):
    """(join clause, 'row has no partner' condition, stability) for table t.

    Matches on ID unless the IDs look renumbered, then on the business key.
    The partner condition is written for alias o (old rows) or, with new_side,
    for alias x (new rows)."""
    stable = id_stable(con, t, key)
    me, other, schema = ("x", "o", "main") if new_side else ("o", "x", "n")
    if stable is not None and stable < RENUMBERED:
        cond = " AND ".join(f"{other}.{k} IS {me}.{k}" for k in key)
        return f"ON {cond}", f'NOT EXISTS (SELECT 1 FROM {schema}."{t}" {other} WHERE {cond})', stable
    return "ON x.ID = o.ID", f'{me}.ID NOT IN (SELECT ID FROM {schema}."{t}")', stable


def section_history(con, to, tn, old_backup, show_columns):
    print("3. History: old rows changed or deleted in the new backup "
          "(matched on ID, or on the business key where IDs were renumbered)")
    print(f"   {'table':10} {'old rows':>10} {'deleted':>9} {'changed':>9} {'of which dated <= old backup':>29}")
    for t in sorted(set(to) & set(tn)):
        if "ID" not in to[t] or "ID" not in tn[t] or count(con, "main", t) == 0:
            continue
        cols = [c for c in to[t] if c in tn[t] and c != "ID"]
        key = KEYS.get(t)
        if key and not all(k in cols for k in key):
            key = None
        join, missing, stable = matching(con, t, key)
        if join != "ON x.ID = o.ID":
            print(f"   {t:10} IDs look renumbered ({stable:.0%} keep their key); matching on "
                  f"{', '.join(key)} instead")
            cols = [c for c in cols if c not in key]
        differs = " OR ".join(f"NOT (o.\"{c}\" IS x.\"{c}\")" for c in cols) or "0"
        deleted = con.execute(f'SELECT count(*) FROM main."{t}" o WHERE {missing}').fetchone()[0]
        date_col = DOCS.get(t) if DOCS.get(t) in cols else None
        hist = f"count(DISTINCT CASE WHEN o.{date_col} <= '{old_backup}' THEN o.ID END)" if date_col else "NULL"
        changed, changed_hist = con.execute(
            f'SELECT count(DISTINCT o.ID), {hist} FROM main."{t}" o JOIN n."{t}" x {join} WHERE {differs}'
        ).fetchone()
        if deleted or changed:
            h = "-" if changed_hist is None else f"{changed_hist:,}"
            print(f"   {t:10} {count(con, 'main', t):>10,} {deleted:>9,} {changed:>9,} {h:>29}")
            if show_columns and changed:
                per_col = con.execute(
                    "SELECT " + ", ".join(f"count(DISTINCT CASE WHEN NOT (o.\"{c}\" IS x.\"{c}\") THEN o.ID END)"
                                          for c in cols)
                    + f' FROM main."{t}" o JOIN n."{t}" x {join} WHERE {differs}').fetchone()
                top = sorted(((v or 0, c) for v, c in zip(per_col, cols) if v), reverse=True)[:8]
                print("              columns changed most: " + ", ".join(f"{c} {v:,}" for v, c in top))
    print("   (tables with no changed or deleted rows are not shown)")
    print()


def section_rules(old, new):
    print("4. Business rules, old vs new backup (accepted rules; ! = moved by "
          f"{FLAG_POINTS:g}+ points)")
    print(f"   {'sec':4} {'rule':66} {'old':>8} {'new':>8} {'change':>8}")
    flagged = 0
    for name, sec in CHECKS.items():
        mod = importlib.import_module(name)
        ro, rn = mod.results(old), mod.results(new)
        for a, b in zip(ro, rn):   # same order in both runs; names may contain dates
            if not b.accepted or not b.n:
                continue
            delta = (b.rate - a.rate) * 100 if a.n else None
            flag = "!" if delta is not None and abs(delta) >= FLAG_POINTS and b.n >= 20 else " "
            flagged += flag == "!"
            old_s = f"{a.rate:.2%}" if a.n else "-"
            d_s = f"{delta:+.2f}" if delta is not None else "new"
            print(f" {flag} {sec:4} {b.rule[:66]:66} {old_s:>8} {b.rate:>8.2%} {d_s:>8}")
    print(f"   {flagged} rule(s) flagged")
    print()


def section_usage(old, new):
    print("5. Module usage verdicts (W1) that changed")
    vo = {r["code"]: r["verdict"] for r in usage.analyse(old)}
    changed = 0
    for r in usage.analyse(new):
        if vo.get(r["code"]) != r["verdict"]:
            changed += 1
            print(f"   {r['code']} {r['name'][:36]:36} {vo.get(r['code'])} -> {r['verdict']}")
    print(f"   {changed} module(s) changed verdict")


def show(col, value):
    if col in MASKED and value not in (None, ""):
        return "***"
    return value


def section_details(con, to, tn, limit):
    print("6. Details: rows added, changed or deleted (masked columns shown as ***)")
    any_change = False
    for t in sorted(set(to) & set(tn)):
        if "ID" not in to[t] or "ID" not in tn[t]:
            continue
        cols = [c for c in to[t] if c in tn[t] and c != "ID"]
        differs = " OR ".join(f'NOT (o."{c}" IS x."{c}")' for c in cols) or "0"
        added = con.execute(
            f'SELECT * FROM n."{t}" WHERE ID NOT IN (SELECT ID FROM main."{t}") ORDER BY ID LIMIT ?',
            (limit,)).fetchall()
        n_added = con.execute(f'SELECT count(*) FROM n."{t}" WHERE ID NOT IN (SELECT ID FROM main."{t}")').fetchone()[0]
        deleted = con.execute(
            f'SELECT * FROM main."{t}" WHERE ID NOT IN (SELECT ID FROM n."{t}") ORDER BY ID LIMIT ?',
            (limit,)).fetchall()
        n_deleted = con.execute(f'SELECT count(*) FROM main."{t}" WHERE ID NOT IN (SELECT ID FROM n."{t}")').fetchone()[0]
        sel = ", ".join(f'o."{c}", x."{c}"' for c in cols)
        changed = con.execute(
            f'SELECT o.ID, {sel} FROM main."{t}" o JOIN n."{t}" x ON x.ID = o.ID WHERE {differs} ORDER BY o.ID LIMIT ?',
            (limit,)).fetchall()
        n_changed = con.execute(
            f'SELECT count(*) FROM main."{t}" o JOIN n."{t}" x ON x.ID = o.ID WHERE {differs}').fetchone()[0]
        if not (n_added or n_deleted or n_changed):
            continue
        any_change = True
        print(f"\n   == {t}: {n_added} added, {n_changed} changed, {n_deleted} deleted")
        for r in added:
            vals = {c: show(c, v) for c, v in zip(tn[t], r) if v not in (None, "")}
            print(f"   + ID {vals.pop('ID', '?')}: " + ", ".join(f"{c}={v}" for c, v in vals.items()))
        for r in changed:
            pairs = [(c, r[1 + 2 * i], r[2 + 2 * i]) for i, c in enumerate(cols)]
            diffs = [f"{c}: {show(c, a)} -> {show(c, b)}" for c, a, b in pairs if a != b]
            print(f"   ~ ID {r[0]}: " + "; ".join(diffs))
        for r in deleted:
            vals = {c: show(c, v) for c, v in zip(to[t], r) if v not in (None, "")}
            key = {k: vals[k] for k in ("BILLNO", "DOCNO", "VOUCNO", "NOTENO", "BCODE") if k in vals}
            print(f"   - ID {vals.get('ID', '?')}: {key or '(no document number)'}")
        if max(n_added, n_changed, n_deleted) > limit:
            print(f"   (showing at most {limit} rows of each kind; use --limit to see more)")
    for t in sorted(set(tn) - set(to)):
        any_change = True
        print(f"\n   == {t}: new table with {count(con, 'n', t):,} rows")
    if not any_change:
        print("   no rows added, changed or deleted")
    print()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--rules", action="store_true", help="re-run every business rule on both (slow)")
    ap.add_argument("--columns", action="store_true", help="list which columns changed in section 3")
    ap.add_argument("--details", action="store_true",
                    help="show the rows added/changed/deleted (masked); for VM test backups")
    ap.add_argument("--limit", type=int, default=20, help="rows of each kind per table in --details")
    ap.add_argument("--usage", action="store_true", help="with --details, still show section 5")
    args = ap.parse_args()
    if os.path.samefile(args.old, args.new):
        print("note: old and new are the same file; expect no differences\n")
    old, new = connect(args.old), connect(args.new)
    # one connection that sees both, for the cross-backup queries
    con = sqlite3.connect(args.old)
    con.execute("ATTACH DATABASE ? AS n", (args.new,))
    to, tn = tables(con, "main"), tables(con, "n")
    section_dates(con, old, new)
    section_tables(con, to, tn)
    section_history(con, to, tn, backup_date(old).isoformat(), args.columns)
    if args.details:
        section_details(con, to, tn, args.limit)
    if args.rules:
        section_rules(old, new)
    if not args.details or args.usage:
        section_usage(old, new)


if __name__ == "__main__":
    main()
