"""Copy KAcc's documents and master files from the imported SQLite file into PostgreSQL.

Usage:
    python -m kacc_web.load_history <asco.sqlite>

Fills the read-only schema `kacc9`, replacing what an earlier run loaded. (Not `kacc`: that is the database
user, and PostgreSQL would then put the app's own tables in it.) Everything happens in one
transaction: row counts and the exact sum of every number column are compared with SQLite first,
and any difference leaves the old data in place. KAcc's users, PINs and settings are never copied.
"""
import sqlite3
import sys
from collections import defaultdict
from decimal import Decimal, localcontext
from pathlib import Path

import psycopg

TABLES = ("SIMAS", "SIDET", "PIMAS", "PIDET", "ICMAS", "ICMAIN", "ARMAS", "APMAS", "RVMAS")
INDEXES = ("simas (billno)", "simas (billdate)", "simas (acctno)", "simas (noteno)", "rvmas (noteno)", "sidet (billno)", "sidet (bcode)", "sidet (acctno)", "pimas (billno)", "pimas (billdate)", "pimas (acctno)",
           "pidet (billno)", "pidet (bcode)")


def pg_type(name: str, sqlite_type: str) -> str:
    if "DATE" in name:
        return "date"
    # No fixed scale: KAcc stores floats, and a few values have more than 2 decimals.
    return {"INTEGER": "bigint", "REAL": "numeric", "TEXT": "text"}[sqlite_type]


def number(v: float | None) -> str | None:
    """The shortest decimal that is this float, i.e. what KAcc showed. 30.0 -> '30'."""
    if v is None:
        return None
    return str(int(v)) if v == int(v) else repr(v)


def load_table(src: sqlite3.Connection, con: psycopg.Connection, table: str) -> int:
    cols = [(r[1], pg_type(r[1], r[2])) for r in src.execute(f"PRAGMA table_info({table})")]
    if not cols:
        sys.exit(f"{table} is not in the SQLite file.")
    target = f"kacc9_new.{table.lower()}"
    con.execute(f"CREATE TABLE {target} ({', '.join(f'{n.lower()} {t}' for n, t in cols)})")
    numeric = [i for i, (_, t) in enumerate(cols) if t.startswith("numeric")]
    dates = [i for i, (_, t) in enumerate(cols) if t == "date"]
    rows, sums = 0, defaultdict(Decimal)
    with con.cursor().copy(f"COPY {target} FROM STDIN") as copy:
        for row in src.execute(f"SELECT * FROM {table}"):
            row = list(row)
            for i in numeric:
                row[i] = number(row[i])
                sums[i] += Decimal(row[i] or 0)
            for i in dates:
                row[i] = row[i] or None
            copy.write_row(row)
            rows += 1
    got = con.execute(
        f"SELECT {', '.join(['count(*)'] + [f'coalesce(sum({cols[i][0].lower()}), 0)' for i in numeric])} FROM {target}"
    ).fetchone()
    want = (rows, *(sums[i] for i in numeric))
    if got != want:
        bad = [n for n, g, w in zip(["row count"] + [cols[i][0] for i in numeric], got, want) if g != w]
        raise SystemExit(f"{table}: {', '.join(bad)} differ from SQLite. Nothing was changed.")
    return rows


def load(path: str) -> dict[str, int]:
    src = sqlite3.connect(f"{Path(path).resolve(strict=True).as_uri()}?mode=ro", uri=True)
    with localcontext(prec=100), psycopg.connect() as con:
        con.execute("DROP SCHEMA IF EXISTS kacc9_new CASCADE")
        con.execute("CREATE SCHEMA kacc9_new")
        counts = {t: load_table(src, con, t) for t in TABLES}
        for index in INDEXES:
            con.execute(f"CREATE INDEX ON kacc9_new.{index}")
        con.execute("DROP SCHEMA IF EXISTS kacc9 CASCADE")
        con.execute("ALTER SCHEMA kacc9_new RENAME TO kacc9")
    with psycopg.connect(autocommit=True) as con:
        con.execute("ANALYZE")
    return counts


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    result = load(sys.argv[1])
    for name, n in result.items():
        print(f"{name:6} {n:>9,} rows, every number column adds up to the same total as SQLite")
    print(f"Total  {sum(result.values()):>9,} rows")
