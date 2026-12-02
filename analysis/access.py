"""W11. Users, groups and module permissions.

Usage:
    python3 -I analysis/access.py data/asco.sqlite

Two separate user systems exist in KAcc:
  USERS + GROUPS   27 logins in 4 groups (Admin, Supervisor, User, Guest),
                   with 64-hex password hashes (unsalted) or none
  PSMAS + RIGHTS   25 employees; RIGHTS grants KAcc modules (KACC-xxx) per
                   employee with R / W / P (read, write, print)

PRIVACY: this script never prints names, logon names, employee IDs,
passwords or hashes. It prints only counts, levels, departments and module codes.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import Result, connect, print_results  # noqa: E402


def profiles(con):
    """One row per employee with rights: (modules granted, level, dept, missing module codes)."""
    all_modules = {m for (m,) in con.execute("SELECT DISTINCT MODULENO FROM RIGHTS")}
    out = []
    for pid, lvl, dept in con.execute(
        """SELECT r.PS_ID, p.PS_LEVEL, coalesce(p.PS_DEPT, '') FROM (SELECT DISTINCT PS_ID FROM RIGHTS) r
           LEFT JOIN PSMAS p USING (PS_ID)"""
    ):
        have = {m for (m,) in con.execute("SELECT MODULENO FROM RIGHTS WHERE PS_ID = ?", (pid,))}
        out.append((len(have), lvl if lvl is not None else -1, dept, sorted(m[5:] for m in all_modules - have)))
    return sorted(out)


def security_facts(con):
    pins = Counter()
    for (pw,) in con.execute("SELECT PS_PASSWORD FROM PSMAS WHERE coalesce(PS_PASSWORD, '') <> ''"):
        pins["plain 4-digit PIN" if re.fullmatch(r"\d{4}", pw) else "other"] += 1
    no_pw = con.execute("SELECT count(*) FROM PSMAS WHERE coalesce(PS_PASSWORD, '') = ''").fetchone()[0]
    hashed, no_hash = con.execute(
        "SELECT sum(length(PASSWORDHASHHEXA) = 64), sum(PASSWORDHASHHEXA IS NULL) FROM USERS").fetchone()
    shared = con.execute(
        """SELECT count(*), coalesce(sum(n), 0) FROM (SELECT count(*) n FROM USERS
           WHERE PASSWORDHASHHEXA IS NOT NULL GROUP BY PASSWORDHASHHEXA HAVING n > 1)""").fetchone()
    return dict(pins=dict(pins), employees_without_password=no_pw, users_hashed=hashed,
                users_without_password=no_hash, shared_hash_groups=shared[0], users_in_shared=shared[1])


def results(con) -> list[Result]:
    n, rwp = con.execute("SELECT count(*), sum(trim(RIGHTS) = 'RWP') FROM RIGHTS").fetchone()
    out = [Result("access", "module grants are full read/write/print (RWP)", rwp, n)]
    n, known = con.execute(
        "SELECT count(DISTINCT PS_ID), count(DISTINCT CASE WHEN PS_ID IN (SELECT PS_ID FROM PSMAS) THEN PS_ID END) FROM RIGHTS"
    ).fetchone()
    out.append(Result("access", "people with module rights are current employees (PSMAS)", known, n))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    args = ap.parse_args()
    con = connect(args.db)
    print("Groups:", con.execute("SELECT group_concat(IDENT || ' (timeout ' || SESSIONTIMEOUT || 's)', ', ') FROM GROUPS").fetchone()[0])
    print("USERS per group:", con.execute("SELECT coalesce(GROUPRIGHTS, 'none') g, count(*) FROM USERS GROUP BY 1").fetchall())
    print("Employees by level/dept:", con.execute("SELECT PS_LEVEL, coalesce(PS_DEPT,''), count(*) FROM PSMAS GROUP BY 1, 2").fetchall())
    print("\nRights profiles (modules granted, level, dept, missing modules):")
    for n, lvl, dept, missing in profiles(con):
        print(f"  {n:>3}  level {lvl}  {dept:6} missing: {' '.join(missing) or '-'}")
    print("\nSecurity facts (counts only):", security_facts(con))
    print()
    print_results(results(con))


if __name__ == "__main__":
    main()
