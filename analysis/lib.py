"""Shared helpers for the KAcc business-rule analysis scripts.

Privacy rule for every script: print only codes, document numbers, dates,
amounts and counts. Never print customer/supplier names or addresses
(ACCTNAME, ADDR1, ADDR2, CONTACT, PHONE, EMAIL) or anything from password
columns (USERS.PASSWORDHASHHEXA, USERS.DATA, PSMAS.PS_PASSWORD).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

TOL = 0.01

INDEXES = {
    "sidet_b": "SIDET(BCODE)",
    "pidet_b": "PIDET(BCODE)",
    "SIDET_k": "SIDET(JOURTYPE, BILLNO)",
    "PIDET_k": "PIDET(JOURTYPE, BILLNO)",
    "simas_k": "SIMAS(JOURTYPE, BILLNO)",
    "pimas_k": "PIMAS(JOURTYPE, BILLNO)",
    "simas_note": "SIMAS(NOTENO)",
    "pimas_note": "PIMAS(NOTENO)",
}


def connect(db: str) -> sqlite3.Connection:
    con = sqlite3.connect(db)
    for name, target in INDEXES.items():
        con.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {target}")
    return con


def backup_date(con: sqlite3.Connection) -> date:
    """The day the backup was taken, read as the latest sales bill date.

    Date windows in the scripts are derived from this, so they work on any
    backup. (Purchases can't be used: they contain mistyped future dates.)"""
    return date.fromisoformat(con.execute("SELECT max(BILLDATE) FROM SIMAS").fetchone()[0])


def month_start(d: date, months_back: int = 0) -> date:
    """First day of the month `months_back` months before d's month (negative = later)."""
    y, m = divmod(d.year * 12 + d.month - 1 - months_back, 12)
    return date(y, m + 1, 1)


def close(a, b, tol: float = TOL) -> bool:
    return a is not None and b is not None and abs(a - b) < tol


@dataclass
class Result:
    area: str
    rule: str
    ok: int
    n: int
    note: str = ""
    accepted: bool = True  # False = a hypothesis we tested and rejected

    @property
    def rate(self) -> float:
        return self.ok / self.n if self.n else 0.0

    def line(self) -> str:
        pct = f"{self.rate:7.2%}" if self.n else "    n/a"
        note = f"  ({self.note})" if self.note else ""
        return f"{self.area:10} {self.rule:58} {self.ok:>8,}/{self.n:<8,} {pct}{note}"


def print_results(results: list[Result], accepted_only: bool = False) -> None:
    for r in results:
        if accepted_only and not r.accepted:
            continue
        mark = "" if r.accepted else "  [rejected]"
        print(r.line() + mark)
