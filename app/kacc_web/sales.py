"""Sales bills and returns: proposing, calculating, numbering, saving and canceling."""
import os
import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Any, NamedTuple
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from . import TRIAL, audit
from .auth import require
from .bill_math import baht_text, due_date, line_amount, next_round, totals
from .db import pool
from .roles import EDIT, VIEW

router = APIRouter(prefix="/api/sales")
Viewer = Depends(require(VIEW["sales"]))
Editor = Annotated[dict, Depends(require(EDIT["sales"]))]
VAT_RATE = Decimal(7)


class Series(NamedTuple):
    vat: bool
    digits: int
    returns: str


# KAcc's number series (BUSINESS_RULES.md W2). BV counts working days instead, see take_number().
SERIES = {
    "BN": Series(False, 6, "BNR"),
    "CBN": Series(False, 6, "CBNR"),
    "PBN": Series(False, 5, "PBNR"),
    "BV": Series(True, 0, "BVR"),
    "CV": Series(True, 5, "BVR"),
}
RETURN_DIGITS = {"BNR": 7, "CBNR": 7, "PBNR": 6, "BVR": 7}
SERIES_OF = r"^(CBN|PBN|BN|BV|CV)\d"

# The app's bills in KAcc's column names, so the pages show old and new bills the same way.
AS_KACC = """SELECT id, id AS new_id, number AS billno, bill_date AS billdate,
    CASE WHEN is_return THEN original_date ELSE due_date END AS duedate,
    CASE WHEN is_return THEN '2' ELSE '1' END AS billtype, CASE WHEN vat THEN '0' ELSE '2' END AS jourmode,
    CASE WHEN includes_vat THEN 'Y' ELSE 'N' END AS taxic, customer_code AS acctno, customer_name AS acctname,
    address1 AS addr1, address2 AS addr2, CASE WHEN is_return THEN original_no ELSE po END AS po,
    salesperson AS sale, term_days AS term, remarks, CASE WHEN is_return THEN original_value ELSE deduct END AS deduct,
    before_tax AS beforetax, rate AS vat, tax, total AS aftertax, canceled_at IS NOT NULL AS canceled
    FROM sales"""

Text = Annotated[str, Field(max_length=200)]
Percent = Annotated[Decimal, Field(ge=-100, le=100, decimal_places=2)]
Baht = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


class Form(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class LineIn(Form):
    product_id: int | None = None
    detail: str = Field(min_length=1, max_length=100)
    part_no: str = Field("", max_length=40)
    unit: str = Field("", max_length=20)
    qty: Decimal = Field(max_digits=9, decimal_places=2)
    price: Baht
    discounts: list[Percent] = Field([], max_length=4)  # the printed forms have room for 4


class BillIn(Form):
    customer_id: int
    bill_date: date
    includes_vat: bool = False
    cash: bool = False
    rate: Percent = Decimal(0)
    deduct: Baht = Decimal(0)
    due_date: date | None = None
    lines: list[LineIn] = Field(min_length=1, max_length=100)
    original_no: str = Field("", max_length=50)  # filled in on a return


class SaleIn(BillIn):
    request_key: UUID
    series: str = ""  # not used on a return, which follows its original
    salesperson: Text = ""
    po: Text = ""
    remarks: Text = ""


class Reason(Form):
    reason: str = Field(min_length=1, max_length=200)


def find_original(con, customer_code: str, number: str) -> dict[str, Any]:
    row = con.execute(
        """SELECT bill_date, before_tax, total, includes_vat, rate, vat FROM sales
           WHERE number = %(no)s AND customer_code = %(customer)s AND NOT is_return AND canceled_at IS NULL
           UNION ALL
           SELECT billdate, beforetax, aftertax, taxic = 'Y', coalesce(vat, 0), jourmode <> '2' FROM kacc9.simas
           WHERE billno = %(no)s AND acctno = %(customer)s AND billtype = '1' AND coalesce(canceled, 'N') <> 'Y'
           LIMIT 1""",
        {"no": number, "customer": customer_code},
    ).fetchone()
    if not row:
        raise HTTPException(400, f"ไม่พบบิลเดิมเลขที่ {number} ของลูกค้านี้ หรือบิลนั้นถูกยกเลิกแล้ว")
    row["returned"] = con.execute(
        """SELECT coalesce(sum(v), 0) AS v FROM (
             SELECT before_tax AS v FROM sales
             WHERE original_no = %(no)s AND customer_code = %(customer)s AND canceled_at IS NULL
             UNION ALL
             SELECT beforetax FROM kacc9.simas
             WHERE po = %(no)s AND acctno = %(customer)s AND billtype = '2' AND coalesce(canceled, 'N') <> 'Y') r""",
        {"no": number, "customer": customer_code},
    ).fetchone()["v"]
    return row


def notes_with(con, customer_code: str, number: str) -> list[dict[str, Any]]:
    """The billing note a bill is on. KAcc's notes have no id."""
    return con.execute(
        """SELECT n.id, n.number FROM billing_notes n JOIN billing_note_lines l ON l.note_id = n.id
           WHERE l.number = %(no)s AND n.customer_code = %(customer)s AND n.canceled_at IS NULL
           UNION
           SELECT NULL, trim(noteno) FROM kacc9.simas WHERE billno = %(no)s AND acctno = %(customer)s AND trim(noteno) <> ''""",
        {"no": number, "customer": customer_code},
    ).fetchall()


def calculate(con, body: BillIn) -> dict[str, Any]:
    """Everything that follows from what was typed. Used for the totals on screen and for saving."""
    customer = con.execute("SELECT * FROM customers WHERE id = %s", (body.customer_id,)).fetchone()
    if not customer:
        raise HTTPException(400, "ไม่พบลูกค้าที่เลือก")
    vat, includes_vat, rate, original = customer["vat"], body.includes_vat, body.rate, None
    sign = 1
    if body.original_no:
        original = find_original(con, customer["code"], body.original_no)
        vat, includes_vat, rate, sign = original["vat"], original["includes_vat"], original["rate"], -1
        if body.deduct:
            raise HTTPException(400, "ใบลดหนี้ใส่ส่วนลดท้ายบิลไม่ได้ ให้ปรับราคาในรายการแทน")
        if body.bill_date < original["bill_date"]:
            raise HTTPException(400, "วันที่ใบลดหนี้ต้องไม่ก่อนวันที่ของบิลเดิม")
    elif vat:
        rate = VAT_RATE
    elif includes_vat:
        raise HTTPException(400, "บิลไม่มี VAT เลือกราคารวม VAT ไม่ได้")
    amounts = [line_amount(sign * x.qty, x.price, x.discounts) for x in body.lines]
    before_tax, tax, total = totals(amounts, body.deduct, rate, includes_vat)
    if sign * total < 0 or sign * before_tax < 0:
        raise HTTPException(400, "ยอดรวมติดลบ กรุณาตรวจจำนวน ราคา และส่วนลด")
    if original and before_tax == 0:
        raise HTTPException(400, "ใบลดหนี้ต้องมียอดมากกว่า 0")
    if original and -(original["returned"] + before_tax) > original["before_tax"]:
        raise HTTPException(400, "ยอดลดหนี้รวมเกินมูลค่าของบิลเดิม")
    due = None
    if not original:
        due = body.bill_date if body.cash else body.due_date or due_date(body.bill_date, customer["term_days"], customer["cutoff_day"])
        if due < body.bill_date:
            raise HTTPException(400, "วันครบกำหนดต้องไม่ก่อนวันที่บิล")
    return {
        "customer": customer, "original": original, "sign": sign, "vat": vat, "includes_vat": includes_vat, "rate": rate,
        "amounts": amounts, "before_tax": before_tax, "tax": tax, "total": total, "due_date": due,
    }


def take_number(con, series: str, day: date) -> str:
    """The next number, counting on from KAcc's own bills. The caller holds the lock until it commits,
    so there are no gaps and no duplicates."""
    year = f"{(day.year + 543) % 100:02}"
    used = "(SELECT number, bill_date FROM sales UNION ALL SELECT billno, billdate FROM kacc9.simas) u (number, day)"
    if series == "BV":
        # BV + year + working day + number within the day. A day that has no bills yet gets the next
        # working-day number, also when the bill is dated back.
        groups = con.execute(
            f"""SELECT substr(number, 5, 4)::int AS working_day, max(split_part(number, '-', 2)::int) AS last,
                       bool_or(day = %s) AS today
                FROM {used} WHERE number ~ %s GROUP BY 1 ORDER BY 1""",
            (day, rf"^BV{year}\d{{4}}-\d{{1,3}}$"),
        ).fetchall()
        today = [g for g in groups if g["today"]]
        working_day, last = (today[-1]["working_day"], today[-1]["last"]) if today else (
            groups[-1]["working_day"] + 1 if groups else 1, 0)
        return f"BV{year}{working_day:04}-{last + 1:02}"
    digits = RETURN_DIGITS.get(series) or SERIES[series].digits
    stem = series if series in RETURN_DIGITS else series + year
    last = con.execute(
        f"SELECT max(substr(number, %s)::int) AS n FROM {used} WHERE number ~ %s",
        (len(stem) + 1, rf"^{stem}\d{{{digits}}}$"),
    ).fetchone()["n"] or 0
    if last + 1 >= 10**digits:
        raise HTTPException(409, f"เลขที่ของเล่ม {series} เต็มแล้ว กรุณาติดต่อผู้ดูแลระบบ")
    return f"{stem}{last + 1:0{digits}}"


def products_of(con, lines: list[LineIn]) -> dict[int, dict[str, Any]]:
    ids = {x.product_id for x in lines if x.product_id}
    products = {p["id"]: p for p in con.execute("SELECT id, code, cost FROM products WHERE id = ANY (%s)", (list(ids),))}
    if len(products) != len(ids):
        raise HTTPException(400, "ไม่พบสินค้าบางรายการ กรุณาเลือกสินค้าใหม่")
    return products


@router.post("", status_code=201)
def create_sale(body: SaleIn, user: Editor) -> dict[str, int]:
    with pool.connection() as con:
        con.execute("SELECT pg_advisory_xact_lock(2)")
        # The same form sent twice (a lost answer, a double click) must not take a second number.
        done = con.execute("SELECT id FROM sales WHERE request_key = %s", (body.request_key,)).fetchone()
        if done:
            return done
        result = calculate(con, body)
        customer, original, sign = result["customer"], result["original"], result["sign"]
        if not customer["active"]:
            raise HTTPException(400, "ลูกค้านี้เลิกใช้แล้ว")
        if not date.today() - timedelta(days=62) <= body.bill_date <= date.today():
            raise HTTPException(400, "วันที่บิลต้องไม่เกินวันนี้ และย้อนหลังได้ไม่เกิน 62 วัน")
        if original:
            if not body.remarks:
                raise HTTPException(400, "กรุณาใส่เหตุผลที่ลดหนี้ในช่องหมายเหตุ")
            book = re.match(SERIES_OF, body.original_no)
            series = SERIES[book[1]].returns if book else "BVR" if result["vat"] else "BNR"
        else:
            series = body.series
            if series not in SERIES or SERIES[series].vat != customer["vat"]:
                raise HTTPException(400, "เล่มเอกสารนี้ใช้กับลูกค้ารายนี้ไม่ได้ (บิล VAT หรือไม่มี VAT ไม่ตรงกัน)")
        products = products_of(con, body.lines)
        values = {
            "request_key": body.request_key, "number": take_number(con, series, body.bill_date),
            "is_return": bool(original), "bill_date": body.bill_date, "cash": body.cash,
            "customer_id": customer["id"], "customer_code": customer["code"], "customer_name": customer["name"],
            **{k: customer[k] for k in ("address1", "address2", "phone", "tax_id", "branch", "term_days", "cutoff_day")},
            **{k: getattr(body, k) for k in ("salesperson", "po", "remarks", "deduct", "original_no")},
            **{k: result[k] for k in ("vat", "includes_vat", "rate", "before_tax", "tax", "total", "due_date")},
            "original_date": original and original["bill_date"], "original_value": original and original["before_tax"],
            "original_total": original and original["total"], "created_by": user["id"],
        }
        sale_id = con.execute(
            f"INSERT INTO sales ({', '.join(values)}) VALUES ({', '.join(f'%({k})s' for k in values)}) RETURNING id", values
        ).fetchone()["id"]
        with con.cursor() as cur:
            cur.executemany(
                """INSERT INTO sale_lines (sale_id, line, product_id, code, part_no, detail, unit, qty, price, discounts, amount, cost)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::numeric[], %s, %s)""",
                [
                    (sale_id, n, x.product_id, p["code"] if p else "", x.part_no, x.detail, x.unit, sign * x.qty, x.price,
                     [d for d in x.discounts if d], amount, p["cost"] if p else None)
                    for n, (x, amount) in enumerate(zip(body.lines, result["amounts"]), 1)
                    for p in [products.get(x.product_id)]
                ],
            )
        audit.record(con, user["id"], "sales", sale_id, "create", {"number": [None, values["number"]], "total": [None, values["total"]]})
    return {"id": sale_id}


@router.post("/calculate")
def preview(body: BillIn, _: Editor) -> dict[str, Any]:
    with pool.connection() as con:
        result = calculate(con, body)
    sign = result["sign"]
    return {
        "amounts": [sign * a for a in result["amounts"]], "due_date": result["due_date"], "rate": result["rate"],
        **{k: sign * result[k] for k in ("before_tax", "tax", "total")},
    }


@router.get("/products")
def find_products(_: Editor, q: Annotated[str, Query(max_length=100)] = "") -> list[dict[str, Any]]:
    """For the bill form. Without cost: the sales counter can't open the product pages."""
    words = q.lower().split()
    search = "concat_ws(' ', code, part_no, replace(part_no, '-', ''), item_group, short_code, name, model, brand)"
    match = " AND ".join([f"strpos(lower({search}), %s) > 0"] * len(words) + ["active"])
    with pool.connection() as con:
        # KAcc's line text is name + model + brand for most lines (77.6% of those since 2025-06).
        return con.execute(
            f"""SELECT id, code, part_no, unit, concat_ws(' ', nullif(name, ''), nullif(model, ''), nullif(brand, '')) AS detail
                FROM products WHERE {match}
                ORDER BY lower(code) = %s DESC, lower(part_no) = %s DESC, name, code LIMIT 20""",
            [*words, q.strip().lower(), q.strip().lower()],
        ).fetchall()


# kind: KAcc's lines, our lines, our bills, the party's table, the link to the bill and to the party, discounts per line
PRICES = {
    "sales": ("kacc9.sidet", "sale_lines", "sales", "customers", "sale_id", "customer_id", 4),
    "purchases": ("kacc9.pidet", "purchase_lines", "purchases", "suppliers", "purchase_id", "supplier_id", 5),
}


def last_price(con, kind: str, party_id: int, product_id: int, includes_vat: bool) -> dict[str, Any] | None:
    """The last price and discounts with this customer or supplier, else the last ones with anyone
    (BUSINESS_RULES.md W4). Only bills whose prices treat VAT the same way count."""
    old_lines, lines, bills, parties, bill_key, party_key, discounts = PRICES[kind]
    row = con.execute(
        f"""SELECT price, discounts, day, number, mine FROM (
             SELECT d.price, array_remove(ARRAY[{', '.join(f'd.discnt{i + 1}' for i in range(discounts))}], 0) AS discounts,
                    d.billdate AS day, d.billno AS number, coalesce(d.acctno = c.code, false) AS mine, d.id
             FROM {old_lines} d, products p, {parties} c
             WHERE p.id = %(product)s AND c.id = %(party)s AND d.bcode = p.code AND d.taxic = %(taxic)s
               AND d.price > 0 AND d.qty > 0 AND coalesce(d.canceled, 'N') <> 'Y'
             UNION ALL
             SELECT l.price, l.discounts, s.bill_date, s.number, s.{party_key} = %(party)s, s.id
             FROM {lines} l JOIN {bills} s ON s.id = l.{bill_key}
             WHERE l.product_id = %(product)s AND s.includes_vat = %(includes_vat)s AND NOT s.is_return
               AND s.canceled_at IS NULL AND l.price > 0 AND l.qty > 0) x
           ORDER BY mine DESC, day DESC, id DESC LIMIT 1""",
        {"product": product_id, "party": party_id, "includes_vat": includes_vat, "taxic": "Y" if includes_vat else "N"},
    ).fetchone()
    if row:
        row["discounts"] = [d for d in row["discounts"] if d is not None]
        row["source"] = "party" if row.pop("mine") else "anyone"
    return row


@router.get("/price")
def propose_price(_: Editor, customer_id: int, product_id: int, includes_vat: bool = False) -> dict[str, Any]:
    with pool.connection() as con:
        row = last_price(con, "sales", customer_id, product_id, includes_vat)
        if row:
            return row
        product = con.execute("SELECT list_price FROM products WHERE id = %s", (product_id,)).fetchone()
    return {"price": product and product["list_price"], "discounts": [], "source": "list"}


def _defaults(con, customer: dict) -> dict[str, Any]:
    """The choices that stay the same from one bill to the next for 98-99% of a customer's bills."""
    last = con.execute(
        f"""SELECT substring(billno FROM '{SERIES_OF}') AS series, includes_vat, salesperson, cash FROM (
              SELECT billno, billdate, id, taxic = 'Y' AS includes_vat, trim(sale) AS salesperson, cashed = 'Y' AS cash, 0 AS new
              FROM kacc9.simas WHERE acctno = %(code)s AND billtype = '1'
              UNION ALL
              SELECT number, bill_date, id, includes_vat, salesperson, cash, 1 FROM sales
              WHERE customer_code = %(code)s AND NOT is_return) b
            ORDER BY billdate DESC, new DESC, id DESC LIMIT 1""",
        {"code": customer["code"]},
    ).fetchone() or {}
    choices = [k for k, s in SERIES.items() if s.vat == customer["vat"]]
    return {
        "customer": {k: customer[k] for k in ("id", "code", "name", "vat", "tax_id", "term_days", "cutoff_day", "active")},
        "choices": choices,
        "series": last["series"] if last.get("series") in choices else choices[0],
        "includes_vat": bool(last.get("includes_vat")) and customer["vat"],
        "salesperson": last.get("salesperson") or "", "cash": bool(last.get("cash")),
    }


@router.get("/customers/{customer_id}")
def customer_defaults(customer_id: int, _: Editor) -> dict[str, Any]:
    with pool.connection() as con:
        customer = con.execute("SELECT * FROM customers WHERE id = %s", (customer_id,)).fetchone()
        if not customer:
            raise HTTPException(404, "ไม่พบลูกค้านี้")
        return _defaults(con, customer)


@router.get("/salespeople")
def salespeople(_: Editor) -> list[str]:
    """Names used on bills in the last year of data."""
    with pool.connection() as con:
        rows = con.execute(
            """WITH b AS (SELECT trim(sale) AS name, billdate AS day FROM kacc9.simas
                          UNION ALL SELECT salesperson, bill_date FROM sales)
               SELECT DISTINCT name FROM b WHERE name <> '' AND day > (SELECT max(day) FROM b) - 365 ORDER BY 1"""
        ).fetchall()
    return [r["name"] for r in rows]


@router.get("/draft")
def draft(_: Editor, id: int | None = None, no: str = "") -> dict[str, Any]:
    """What to fill the form with when copying a bill or making a return from it, KAcc's bills included."""
    with pool.connection() as con:
        if id is not None:
            head = con.execute("SELECT id, number, customer_id, rate, deduct, po, includes_vat, cash FROM sales WHERE id = %s", (id,)).fetchone()
            lines = con.execute("SELECT * FROM sale_lines WHERE sale_id = %s ORDER BY line", (id,)).fetchall()
        else:
            heads = con.execute(
                """SELECT s.id, billno AS number, c.id AS customer_id, coalesce(s.vat, 0) AS rate, coalesce(deduct, 0) AS deduct,
                          coalesce(po, '') AS po, taxic = 'Y' AS includes_vat, cashed = 'Y' AS cash
                   FROM kacc9.simas s LEFT JOIN customers c ON c.code = s.acctno WHERE billno = %s""",
                (no,),
            ).fetchall()
            if len(heads) > 1:
                raise HTTPException(400, "KAcc ใช้เลขนี้ซ้ำกันหลายบิล จึงแยกรายการไม่ได้ กรุณาสร้างบิลใหม่เอง")
            head = heads[0] if heads else None
            lines = con.execute(
                """SELECT p.id AS product_id, coalesce(d.mcode, '') AS part_no, coalesce(nullif(trim(detail), ''), bcode, '-') AS detail,
                          coalesce(ui, '') AS unit, coalesce(qty, 0) AS qty, coalesce(price, 0) AS price,
                          ARRAY[d.discnt1, d.discnt2, d.discnt3, d.discnt4, d.discnt5] AS discounts
                   FROM kacc9.sidet d LEFT JOIN products p ON p.code = d.bcode
                   WHERE billno = %s AND coalesce(d.canceled, 'N') <> 'Y' ORDER BY line, d.id""",
                (no,),
            ).fetchall()
        if not head:
            raise HTTPException(404, "ไม่พบบิลนี้")
        if head["customer_id"] is None:
            raise HTTPException(400, "ลูกค้าของบิลนี้ไม่มีในข้อมูลลูกค้า")
        customer = con.execute("SELECT * FROM customers WHERE id = %s", (head["customer_id"],)).fetchone()
        defaults = _defaults(con, customer)
    keys = ("product_id", "part_no", "detail", "unit", "qty", "price")
    return defaults | {
        **{k: head[k] for k in ("number", "rate", "deduct", "po", "includes_vat", "cash")},
        "lines": [{k: x[k] for k in keys} | {"discounts": [d for d in x["discounts"] if d]} for x in lines],
    }


@router.get("/{sale_id}", dependencies=[Viewer])
def get_sale(sale_id: int) -> dict[str, Any]:
    """In the same shape as KAcc's bills, with what only new bills have under `sale`."""
    with pool.connection() as con:
        bill = con.execute(f"{AS_KACC} WHERE id = %s", (sale_id,)).fetchone()
        if not bill:
            raise HTTPException(404, "ไม่พบบิลนี้")
        lines = con.execute(
            """SELECT line, code AS bcode, part_no, detail, qty, unit AS ui, price, discounts[1] AS discnt1, discounts[2] AS discnt2,
                      discounts[3] AS discnt3, discounts[4] AS discnt4, NULL AS discnt5, amount, false AS canceled
               FROM sale_lines WHERE sale_id = %s ORDER BY line""",
            (sale_id,),
        ).fetchall()
        sale = con.execute(
            """SELECT s.id, is_return, s.vat, cash, phone, tax_id, branch, original_total,
                      original_value + before_tax AS correct_value, cancel_reason, created_at, canceled_at,
                      bill_date, cutoff_day, c.display_name AS created_by, x.display_name AS canceled_by
               FROM sales s JOIN users c ON c.id = created_by LEFT JOIN users x ON x.id = canceled_by WHERE s.id = %s""",
            (sale_id,),
        ).fetchone()
        notes = notes_with(con, bill["acctno"], bill["billno"])
    month = sale["bill_date"].month
    return {
        "bills": [bill],
        "lines": lines,
        "notes": notes,
        "sale": sale | {
            "words": baht_text(bill["aftertax"]), "trial": TRIAL,
            "billing_month": month % 12 + 1 if next_round(sale["bill_date"], sale["cutoff_day"]) else month,
            "company": {k: os.environ.get(f"COMPANY_{k.upper()}", "") for k in ("name", "address", "tax_id")},
        },
    }


@router.post("/{sale_id}/cancel", status_code=204)
def cancel_sale(sale_id: int, body: Reason, user: Editor) -> None:
    with pool.connection() as con:
        con.execute("SELECT pg_advisory_xact_lock(2)")  # no return can be made from it meanwhile
        sale = con.execute("SELECT number, customer_code, canceled_at FROM sales WHERE id = %s", (sale_id,)).fetchone()
        if not sale:
            raise HTTPException(404, "ไม่พบบิลนี้")
        if sale["canceled_at"]:
            raise HTTPException(409, "บิลนี้ถูกยกเลิกไปแล้ว")
        used = con.execute(
            "SELECT number FROM sales WHERE original_no = %s AND customer_code = %s AND canceled_at IS NULL LIMIT 1",
            (sale["number"], sale["customer_code"]),
        ).fetchone()
        if used:
            raise HTTPException(409, f"ยกเลิกไม่ได้ เพราะมีใบลดหนี้ {used['number']} อ้างถึงบิลนี้ ให้ยกเลิกใบลดหนี้ก่อน")
        notes = notes_with(con, sale["customer_code"], sale["number"])
        if notes:
            raise HTTPException(409, f"ยกเลิกไม่ได้ เพราะบิลนี้อยู่ในใบวางบิล {notes[0]['number']} ให้ยกเลิกใบวางบิลก่อน")
        con.execute("UPDATE sales SET canceled_at = now(), canceled_by = %s, cancel_reason = %s WHERE id = %s", (user["id"], body.reason, sale_id))
        audit.record(con, user["id"], "sales", sale_id, "cancel", {"reason": [None, body.reason]})
