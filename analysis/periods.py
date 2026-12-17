"""W10. Periods, posting flags, booking date and back-dated entries.

Usage:
    python3 -I analysis/periods.py data/asco.sqlite

MLIST       monthly periods (68 in the 2025-09-18 backup), created automatically, never closed.
POSTED1/2,  never set on any document (no posting to a ledger ever happened).
DONE
JOURDATE    not the entry date: the booking-period date. Non-VAT sales dated
            after the 24th are booked on the 1st of the next month (the same
            billing cut-off as W3/W6); everything else = BILLDATE.
            On VAT purchases its month is the month of the VAT report.
Back-dating There is no entry timestamp, so entry order (row ID) is used: a
            document whose month is earlier than the typical month of the 200
            documents entered around it was entered into a past month.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import Result, backup_date, connect, month_start, print_results  # noqa: E402

CUTOFF = 24
WINDOW = 100


def month_index(d: str) -> int:
    return int(d[:4]) * 12 + int(d[5:7]) - 1


def booking_date(bill: str, mode: str, cutoff: int = CUTOFF) -> str:
    b = date.fromisoformat(bill)
    if mode == "2" and b.day > cutoff:
        nxt = date(b.year + (b.month == 12), b.month % 12 + 1, 1)
        return nxt.isoformat()
    return bill


def back_dated(con, table):
    end = month_start(backup_date(con), -1).isoformat()[:7]   # month after the backup
    rows = [month_index(b) for (b,) in con.execute(
        f"""SELECT BILLDATE FROM {table} WHERE BILLDATE BETWEEN '2020-04' AND '{end}'
            AND coalesce(CANCELED,'N') <> 'Y' ORDER BY ID""")]
    same = back = 0
    for i, m in enumerate(rows):
        win = sorted(rows[max(0, i - WINDOW): i + WINDOW])
        lag = win[len(win) // 2] - m
        same += lag <= 0
        back += lag > 0
    return same, back, len(rows)


def vat_booked_later(con):
    """A VAT purchase that came too late for its own month's return is claimed in the month of JOURDATE."""
    rows = con.execute("""SELECT BILLDATE, JOURDATE, JOURMODE FROM PIMAS WHERE BILLDATE >= '2022' AND JOURDATE IS NOT NULL
                          AND coalesce(CANCELED,'N') <> 'Y' ORDER BY ID""").fetchall()
    months = [month_index(b) for b, _, _ in rows]
    booked = late = 0
    for i, (_, jour, mode) in enumerate(rows):
        if mode != "2" and month_index(jour) > months[i]:
            win = sorted(months[max(0, i - WINDOW): i + WINDOW])
            booked += 1
            late += win[len(win) // 2] > months[i]
    return booked, late


def results(con) -> list[Result]:
    out = []
    per = con.execute("SELECT BEGDATE, ENDDATE, CLOSED FROM MLIST ORDER BY BEGDATE").fetchall()
    contiguous = sum(1 for (b1, e1, _), (b2, _, _) in zip(per, per[1:])
                     if (date.fromisoformat(e1) + timedelta(days=1)).isoformat() == b2)
    out.append(Result("periods", "MLIST: monthly periods follow each other without gaps", contiguous, len(per) - 1))
    out.append(Result("periods", "MLIST: period closed", sum(c == "Y" for *_, c in per), len(per),
                      accepted=False, note="no period was ever closed"))
    for t in ("SIMAS", "PIMAS", "RVMAS", "PVMAS"):
        n, posted = con.execute(
            f"SELECT count(*), sum(POSTED1 = 'Y' OR POSTED2 = 'Y' OR DONE = 'Y') FROM {t}").fetchone()
        out.append(Result("periods", f"{t}: POSTED1 / POSTED2 / DONE set", posted or 0, n,
                          accepted=False, note="never posted"))
    for t in ("SIMAS", "PIMAS"):
        n = ok = plain = 0
        for bill, jd, mode in con.execute(
            f"SELECT BILLDATE, JOURDATE, JOURMODE FROM {t} WHERE BILLDATE >= '2020' AND JOURDATE IS NOT NULL "
            "AND coalesce(CANCELED,'N') <> 'Y'"
        ):
            n += 1
            ok += booking_date(bill, mode) == jd if t == "SIMAS" else bill == jd
            plain += bill == jd
        rule = ("JOURDATE = BILLDATE, or 1st of next month for non-VAT bills after the 24th"
                if t == "SIMAS" else "JOURDATE = BILLDATE")
        out.append(Result("periods", f"{t}: {rule}", ok, n))
        if t == "SIMAS":
            out.append(Result("periods", "SIMAS: JOURDATE = BILLDATE", plain, n, accepted=False))
    for t in ("SIMAS", "PIMAS"):
        same, back, n = back_dated(con, t)
        out.append(Result("periods", f"{t}: entered in the same month as neighbouring entries", same, n,
                          note=f"{back:,} entered into an earlier month"))
    booked, late = vat_booked_later(con)
    out.append(Result("periods", "PIMAS: VAT bills booked in a later month were entered after their own month", late, booked))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    args = ap.parse_args()
    print_results(results(connect(args.db)))


if __name__ == "__main__":
    main()
