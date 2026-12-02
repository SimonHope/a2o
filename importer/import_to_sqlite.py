"""Import every KAcc9 backup table in a folder into one SQLite database.

Usage:
    python3 -I import_to_sqlite.py <backup_dir> <output.sqlite>

Each backup file becomes a table with the same name and columns. Values
that fail type conversion are stored as text and listed in the
_import_issues table, so nothing is dropped silently.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kacc_backup import SQLITE_TYPES, convert, read_table  # noqa: E402


def import_dir(backup_dir: Path, db_path: Path) -> int:
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA journal_mode=OFF")
    con.execute("PRAGMA synchronous=OFF")
    con.execute(
        "CREATE TABLE _import_log (tbl TEXT PRIMARY KEY, columns INTEGER,"
        " record_count INTEGER, imported INTEGER, seconds REAL)"
    )
    con.execute(
        "CREATE TABLE _import_issues (tbl TEXT, row_no INTEGER, col TEXT,"
        " value TEXT, error TEXT)"
    )
    total = 0
    for path in sorted(p for p in backup_dir.iterdir() if p.is_file()):
        t0 = time.time()
        table = read_table(path)
        cols = table.columns
        ddl = ", ".join(f'"{c.name}" {SQLITE_TYPES[c.base_type]}' for c in cols)
        con.execute(f'CREATE TABLE "{table.name}" ({ddl})')
        insert = (
            f'INSERT INTO "{table.name}" VALUES ({", ".join("?" * len(cols))})'
        )
        batch, issues, n = [], [], 0
        for row_no, values in enumerate(table.rows(), 1):
            out = []
            for c, v in zip(cols, values):
                try:
                    out.append(convert(v, c))
                except ValueError as e:
                    out.append(v)
                    issues.append((table.name, row_no, c.name, v, str(e)))
            batch.append(out)
            n += 1
            if len(batch) >= 20000:
                con.executemany(insert, batch)
                batch.clear()
        con.executemany(insert, batch)
        con.executemany("INSERT INTO _import_issues VALUES (?,?,?,?,?)", issues)
        secs = time.time() - t0
        con.execute(
            "INSERT INTO _import_log VALUES (?,?,?,?,?)",
            (table.name, len(cols), table.record_count, n, round(secs, 2)),
        )
        con.commit()
        flag = "" if n == table.record_count else "  <-- COUNT MISMATCH"
        note = f"  ({len(issues)} conversion issues)" if issues else ""
        print(f"{table.name:10} {n:>9,} rows  {secs:6.1f}s{flag}{note}")
        total += n
    con.close()
    return total


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    total = import_dir(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"\nTotal: {total:,} rows -> {sys.argv[2]}")


if __name__ == "__main__":
    main()
