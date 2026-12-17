"""Billing notes to customers: which bills are due for one, making a whole round at once, and canceling.

A note holds all credit bills of one customer, in one book (VAT or not), from one billing round. That is how
99.6% of KAcc's notes since 2023 are filled (BUSINESS_RULES.md W6).
"""
import os
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field

from . import TRIAL, audit
from .auth import require
from .bill_math import baht_text
from .db import pool
from .lists import Book, Page, Size, Words
from .load_masters import CUTOFF_DAY
from .roles import EDIT, VIEW
from .sales import Form, Reason

router = APIRouter(prefix="/api/billing", dependencies=[Depends(require(VIEW["billing"]))])
Editor = Annotated[dict, Depends(require(EDIT["billing"]))]


def round_of(day: str, cutoff: str) -> str:
    """SQL for the first day of the month whose billing round a day belongs to."""
    return (f"(date_trunc('month', {day}::date) + CASE WHEN {cutoff} > 0 AND extract(day FROM {day}::date) >= {cutoff} "
            "THEN interval '1 month' ELSE interval '0' END)::date")


# Credit bills that are on no billing note, KAcc's included. A return has no due date of its own.
# KAcc kept money as floats, so its amounts are rounded to satang here.
UNBILLED = f"""(SELECT b.*, {round_of('bill_date', 'cutoff_day')} AS round,
         {round_of('%(today)s', 'cutoff_day')} > {round_of('bill_date', 'cutoff_day')} AS closed
    FROM (
      SELECT number, is_return, bill_date, due_date, vat, before_tax, tax, total, customer_code, cutoff_day
      FROM sales WHERE NOT cash AND canceled_at IS NULL
      UNION ALL
      SELECT billno, billtype = '2', billdate, CASE WHEN billtype = '1' THEN duedate END, jourmode <> '2',
             round(beforetax, 2), round(tax, 2), round(aftertax, 2), acctno, {CUTOFF_DAY}
      FROM (SELECT *, trim(re) AS round_text FROM kacc9.simas) s
      WHERE coalesce(cashed, 'N') <> 'Y' AND coalesce(canceled, 'N') <> 'Y' AND coalesce(trim(noteno), '') = '') b
    WHERE NOT EXISTS (SELECT FROM billing_note_lines l JOIN billing_notes n ON n.id = l.note_id
                      WHERE l.number = b.number AND n.customer_code = b.customer_code AND n.canceled_at IS NULL)) u"""

# One row per note to make. `regular`: had a note in the year before, which tells right for 96% of
# non-VAT customers and rounds whether they get one. Others are paid another way, e.g. most VAT customers.
PENDING = f"""(SELECT c.id AS customer_id, c.code, c.name, u.vat, u.round, count(*) AS bills, sum(u.total) AS total,
         bool_and(u.closed) AS closed, coalesce(max(last.day) > u.round - 365, false) AS regular
    FROM {UNBILLED} JOIN customers c ON c.code = u.customer_code
    LEFT JOIN (
      SELECT code, vat, max(day) AS day FROM (
        SELECT acctno AS code, jourmode <> '2' AS vat, notedate AS day FROM kacc9.rvmas
        WHERE jourtype = 'NR' AND coalesce(canceled, 'N') <> 'Y'
        UNION ALL SELECT customer_code, vat, note_date FROM billing_notes WHERE canceled_at IS NULL) n
      GROUP BY 1, 2) last ON last.code = c.code AND last.vat = u.vat
    GROUP BY c.id, u.vat, u.round) p"""

NOTES = """(SELECT n.id, number, note_date, vat, customer_code, customer_name, total, canceled_at IS NOT NULL AS canceled, run,
                   (SELECT count(*) FROM billing_note_lines l WHERE l.note_id = n.id) AS bills
            FROM billing_notes n
            UNION ALL
            SELECT NULL, noteno, notedate, jourmode <> '2', acctno, acctname, billamt, coalesce(canceled, 'N') = 'Y', NULL, billcnt
            FROM kacc9.rvmas WHERE jourtype = 'NR') n"""


class NoteIn(Form):
    customer_id: int
    vat: bool
    bills: list[str] | None = Field(None, min_length=1, max_length=500)  # all of the round when left out


class RunIn(Form):
    run: UUID
    round: date
    note_date: date
    notes: list[NoteIn] = Field(min_length=1, max_length=1000)


def next_numbers(con, vat: bool, month: date, note_date: date) -> tuple[str, int, int]:
    """(start of the number, last one used, digits), counting on from KAcc's notes: IV + year and month
    of the round + 3 digits, and for VAT 00 + year of the note's date + 4 digits (BUSINESS_RULES.md W6)."""
    stem, digits = (f"00{(note_date.year + 543) % 100:02}", 4) if vat else (f"IV{(month.year + 543) % 100:02}{month.month:02}", 3)
    last = con.execute(
        """SELECT coalesce(max(substr(number, %s)::int), 0) AS n
           FROM (SELECT number FROM billing_notes UNION ALL SELECT noteno FROM kacc9.rvmas) u WHERE number ~ %s""",
        (len(stem) + 1, rf"^{stem}\d{{{digits}}}$"),
    ).fetchone()["n"]
    return stem, last, digits


@router.get("/rounds")
def rounds() -> list[dict[str, Any]]:
    """The last 12 rounds that have bills without a note, and how many regular customers still wait for one."""
    with pool.connection() as con:
        return con.execute(
            f"""SELECT round, count(*) FILTER (WHERE regular AND closed AND total > 0) AS waiting FROM {PENDING}
                GROUP BY round ORDER BY round DESC LIMIT 12""",
            {"today": date.today()},
        ).fetchall()


@router.get("/pending")
def pending(round: date) -> list[dict[str, Any]]:
    with pool.connection() as con:
        return con.execute(f"SELECT * FROM {PENDING} WHERE round = %(round)s ORDER BY code, vat",
                           {"today": date.today(), "round": round}).fetchall()


@router.get("/bills")
def unbilled(customer_id: int, vat: bool, round: date) -> dict[str, Any]:
    """One customer's bills of the round, and older ones that were left out, to pick from."""
    with pool.connection() as con:
        customer = con.execute("SELECT id, code, name FROM customers WHERE id = %s", (customer_id,)).fetchone()
        if not customer:
            raise HTTPException(404, "ไม่พบลูกค้านี้")
        rows = con.execute(
            f"""SELECT number, is_return, bill_date, due_date, total, round FROM {UNBILLED}
                WHERE customer_code = %(code)s AND vat = %(vat)s AND round <= %(round)s AND round > %(round)s - 365
                ORDER BY bill_date, number""",
            {"today": date.today(), "code": customer["code"], "vat": vat, "round": round},
        ).fetchall()
    return {"customer": customer, "bills": rows}


@router.post("", status_code=201)
def create_notes(body: RunIn, user: Editor) -> dict[str, Any]:
    if body.round.day != 1:
        raise HTTPException(400, "รอบวางบิลไม่ถูกต้อง")
    if not date.today() - timedelta(days=62) <= body.note_date <= date.today() + timedelta(days=31):
        raise HTTPException(400, "วันที่วางบิลย้อนหลังได้ไม่เกิน 62 วัน และล่วงหน้าได้ไม่เกิน 31 วัน")
    if len({(n.customer_id, n.vat) for n in body.notes}) != len(body.notes):
        raise HTTPException(400, "มีลูกค้าซ้ำกันในชุดนี้")
    with pool.connection() as con:
        con.execute("SELECT pg_advisory_xact_lock(2)")  # the lock sales take: no bill is made or canceled meanwhile
        if con.execute("SELECT id FROM billing_notes WHERE run = %s LIMIT 1", (body.run,)).fetchone():
            return {"run": body.run}
        ids = [n.customer_id for n in body.notes]
        customers = {c["id"]: c for c in con.execute("SELECT * FROM customers WHERE id = ANY (%s)", (ids,))}
        if len(customers) != len(set(ids)):
            raise HTTPException(400, "ไม่พบลูกค้าบางราย กรุณาโหลดหน้านี้ใหม่")
        free: dict[tuple[str, bool], list[dict]] = {}
        for b in con.execute(
            f"""SELECT * FROM {UNBILLED} WHERE customer_code = ANY (%(codes)s) AND round <= %(round)s AND round > %(round)s - 365
                ORDER BY bill_date, number""",
            {"today": date.today(), "codes": [c["code"] for c in customers.values()], "round": body.round},
        ):
            free.setdefault((b["customer_code"], b["vat"]), []).append(b)
        numbers = {vat: next_numbers(con, vat, body.round, body.note_date) for vat in (False, True)}
        for note in sorted(body.notes, key=lambda n: (customers[n.customer_id]["code"], n.vat)):
            c = customers[note.customer_id]
            bills = free.get((c["code"], note.vat), [])
            if note.bills is None:
                bills = [b for b in bills if b["round"] == body.round]
            else:
                bills = [b for b in bills if b["number"] in note.bills]
                if len(bills) != len(set(note.bills)):
                    raise HTTPException(409, f"บางบิลของ {c['name']} ถูกวางบิลหรือยกเลิกไปแล้ว กรุณาโหลดหน้านี้ใหม่")
            if not bills:
                raise HTTPException(409, f"{c['name']} ไม่มีบิลที่รอวางบิลในรอบนี้แล้ว กรุณาโหลดหน้านี้ใหม่")
            if bills[-1]["bill_date"] > body.note_date:
                raise HTTPException(400, f"วันที่วางบิลต้องไม่ก่อนวันที่ของบิล {bills[-1]['number']} ของ {c['name']}")
            total = sum((b["total"] for b in bills), Decimal(0))
            if total <= 0:
                raise HTTPException(400, f"ยอดวางบิลของ {c['name']} ไม่เกิน 0 บาท ให้รวมกับบิลรอบถัดไปแทน")
            stem, last, digits = numbers[note.vat]
            if last + 1 >= 10**digits:
                raise HTTPException(409, f"เลขที่ใบวางบิล {stem} เต็มแล้ว กรุณาติดต่อผู้ดูแลระบบ")
            numbers[note.vat] = stem, last + 1, digits
            values = {
                "run": body.run, "number": f"{stem}{last + 1:0{digits}}", "vat": note.vat, "round": body.round,
                "note_date": body.note_date, "customer_id": c["id"], "customer_code": c["code"], "customer_name": c["name"],
                **{k: c[k] for k in ("address1", "address2", "tax_id", "branch")}, "total": total, "created_by": user["id"],
            }
            note_id = con.execute(
                f"INSERT INTO billing_notes ({', '.join(values)}) VALUES ({', '.join(f'%({k})s' for k in values)}) RETURNING id", values
            ).fetchone()["id"]
            keys = ("number", "is_return", "bill_date", "due_date", "before_tax", "tax", "total")
            with con.cursor() as cur:
                cur.executemany(
                    f"INSERT INTO billing_note_lines (note_id, line, {', '.join(keys)}) VALUES (%s, %s{', %s' * len(keys)})",
                    [(note_id, i, *(b[k] for k in keys)) for i, b in enumerate(bills, 1)],
                )
            audit.record(con, user["id"], "billing", note_id, "create", {"number": [None, values["number"]], "total": [None, total]})
    return {"run": body.run}


@router.get("")
def list_notes(
    q: Words = "",
    date_from: date | None = None,
    date_to: date | None = None,
    book: Book | None = None,
    status: Literal["normal", "canceled"] | None = None,
    page: Page = 1,
    size: Size = 50,
) -> dict[str, Any]:
    """Our notes and KAcc's, newest first."""
    found = f"""{NOTES} WHERE strpos(lower(concat_ws(' ', number, customer_code, customer_name)), %(q)s) > 0
                AND (%(from)s::date IS NULL OR note_date >= %(from)s) AND (%(to)s::date IS NULL OR note_date <= %(to)s)
                AND (%(vat)s::bool IS NULL OR vat = %(vat)s) AND (%(canceled)s::bool IS NULL OR canceled = %(canceled)s)"""
    params = {"q": q.strip().lower(), "from": date_from, "to": date_to, "vat": book and book == "vat",
              "canceled": status and status == "canceled"}
    with pool.connection() as con:
        total = con.execute(f"SELECT count(*) AS n FROM {found}", params).fetchone()["n"]
        rows = con.execute(
            f"""SELECT * FROM {found} ORDER BY note_date DESC, id DESC NULLS LAST, number DESC
                LIMIT {size} OFFSET {(page - 1) * size}""", params).fetchall()
    return {"total": total, "rows": rows}


def read_notes(column: str, value: Any) -> list[dict[str, Any]]:
    with pool.connection() as con:
        notes = con.execute(
            f"""SELECT n.*, c.display_name AS created_by, x.display_name AS canceled_by,
                       (SELECT count(*) FROM billing_notes r WHERE r.run = n.run AND r.canceled_at IS NULL) AS in_run
                FROM billing_notes n JOIN users c ON c.id = created_by LEFT JOIN users x ON x.id = canceled_by
                WHERE n.{column} = %s ORDER BY n.number""", (value,)).fetchall()
        lines = con.execute(
            f"""SELECT l.* FROM billing_note_lines l JOIN billing_notes n ON n.id = l.note_id WHERE n.{column} = %s ORDER BY note_id, line""",
            (value,)).fetchall()
    if not notes:
        raise HTTPException(404, "ไม่พบใบวางบิลนี้")
    by_note: dict[int, list] = {}
    for x in lines:
        by_note.setdefault(x["note_id"], []).append(x)
    company = {k: os.environ.get(f"COMPANY_{k.upper()}", "") for k in ("name", "address", "tax_id")}
    return [n | {"lines": by_note[n["id"]], "words": baht_text(n["total"]), "trial": TRIAL, "company": company} for n in notes]


@router.get("/run/{run}")
def get_run(run: UUID) -> list[dict[str, Any]]:
    return read_notes("run", run)


@router.get("/kacc")
def get_old(no: Annotated[str, Query(max_length=100)]) -> dict[str, Any]:
    with pool.connection() as con:
        note = con.execute(
            """SELECT noteno AS number, notedate AS note_date, jourmode <> '2' AS vat, acctno AS customer_code, acctname AS customer_name,
                      coalesce(addr1, '') AS address1, coalesce(addr2, '') AS address2, billamt AS total, canceled = 'Y' AS canceled
               FROM kacc9.rvmas WHERE jourtype = 'NR' AND noteno = %s LIMIT 1""", (no,)).fetchone()
        if not note:
            raise HTTPException(404, "ไม่พบใบวางบิลนี้")
        lines = con.execute(
            """SELECT billno AS number, billtype = '2' AS is_return, billdate AS bill_date, CASE WHEN billtype = '1' THEN duedate END AS due_date,
                      beforetax AS before_tax, tax, aftertax AS total FROM kacc9.simas WHERE noteno = %s ORDER BY billdate, billno""", (no,)).fetchall()
    return note | {"lines": lines}


@router.get("/{note_id}")
def get_note(note_id: int) -> dict[str, Any]:
    return read_notes("id", note_id)[0]


@router.post("/{note_id}/cancel", status_code=204)
def cancel_note(note_id: int, body: Reason, user: Editor) -> None:
    with pool.connection() as con:
        con.execute("SELECT pg_advisory_xact_lock(2)")
        note = con.execute("SELECT canceled_at FROM billing_notes WHERE id = %s", (note_id,)).fetchone()
        if not note:
            raise HTTPException(404, "ไม่พบใบวางบิลนี้")
        if note["canceled_at"]:
            raise HTTPException(409, "ใบวางบิลนี้ถูกยกเลิกไปแล้ว")
        con.execute("UPDATE billing_notes SET canceled_at = now(), canceled_by = %s, cancel_reason = %s WHERE id = %s",
                    (user["id"], body.reason, note_id))
        audit.record(con, user["id"], "billing", note_id, "cancel", {"reason": [None, body.reason]})
