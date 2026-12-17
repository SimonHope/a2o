"""Suppliers' bills and returns: as one lump sum or line by line. Only lines with a product move stock."""
import os
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field

from . import TRIAL, audit
from .auth import require
from .bill_math import baht_text, due_date, line_amount, totals
from .db import pool
from .load_masters import CATCH_ALL
from .roles import EDIT, VIEW
from .sales import VAT_RATE, Baht, Form, LineIn, Percent, Reason, Text, last_price, products_of

router = APIRouter(prefix="/api/purchases")
Viewer = Depends(require(VIEW["purchases"]))
Editor = Annotated[dict, Depends(require(EDIT["purchases"]))]

# The app's bills in KAcc's column names, as in sales.py.
AS_KACC = """SELECT id, id AS new_id, number AS billno, bill_date AS billdate, due_date AS duedate,
    CASE WHEN is_return THEN '2' ELSE '1' END AS billtype, CASE WHEN vat THEN '0' ELSE '2' END AS jourmode,
    CASE WHEN includes_vat THEN 'Y' ELSE 'N' END AS taxic, supplier_code AS acctno, supplier_name AS acctname,
    address1 AS addr1, address2 AS addr2, reference AS po, NULL AS sale, term_days AS term, remarks, deduct,
    before_tax AS beforetax, rate AS vat, tax, total AS aftertax, canceled_at IS NOT NULL AS canceled
    FROM purchases"""


class PurchaseLine(LineIn):
    discounts: list[Percent] = Field([], max_length=5)


class PurchaseIn(Form):
    supplier_id: int
    bill_date: date
    is_return: bool = False
    includes_vat: bool = False
    no_vat: bool = False  # a VAT supplier's bill for exempt goods
    cash: bool = False
    deduct: Baht = Decimal(0)
    due_date: date | None = None
    lines: list[PurchaseLine] = Field(min_length=1, max_length=200)


class SavePurchase(PurchaseIn):
    request_key: UUID
    number: str = Field(min_length=1, max_length=50)
    reference: Text = ""
    remarks: Text = ""
    confirm_duplicate: bool = False
    vat_months_later: int = Field(0, ge=0, le=6)  # for a bill that came after its month was filed; the law allows 6


def calculate(con, body: PurchaseIn) -> dict[str, Any]:
    """Everything that follows from what was typed. Used for the totals on screen and for saving."""
    supplier = con.execute("SELECT * FROM suppliers WHERE id = %s", (body.supplier_id,)).fetchone()
    if not supplier:
        raise HTTPException(400, "ไม่พบผู้ขายที่เลือก")
    rate = VAT_RATE if supplier["vat"] and not body.no_vat else Decimal(0)
    includes_vat = body.includes_vat and rate > 0
    sign = -1 if body.is_return else 1
    if body.is_return and body.deduct:
        raise HTTPException(400, "ใบลดหนี้ใส่ส่วนลดท้ายบิลไม่ได้ ให้ปรับราคาในรายการแทน")
    amounts = [line_amount(sign * x.qty, x.price, x.discounts) for x in body.lines]
    before_tax, tax, total = totals(amounts, body.deduct, rate, includes_vat)
    if sign * before_tax < 0:
        raise HTTPException(400, "ยอดรวมติดลบ กรุณาตรวจจำนวน ราคา และส่วนลด")
    if not before_tax and not any(x.product_id for x in body.lines):
        raise HTTPException(400, "กรุณาใส่ยอดเงินของบิล")
    due = body.bill_date if body.cash else body.due_date or due_date(body.bill_date, supplier["term_days"], supplier["cutoff_day"])
    if due < body.bill_date:
        raise HTTPException(400, "วันครบกำหนดต้องไม่ก่อนวันที่บิล")
    return {
        "supplier": supplier, "sign": sign, "vat": supplier["vat"], "includes_vat": includes_vat, "rate": rate,
        "amounts": amounts, "before_tax": before_tax, "tax": tax, "total": total, "due_date": due,
    }


def later_month(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, 1)


def refuse_duplicate(con, code: str, number: str, is_return: bool) -> None:
    """Suppliers do reuse numbers now and then, so this asks instead of forbidding."""
    row = con.execute(
        """SELECT bill_date, total FROM purchases
           WHERE supplier_code = %(code)s AND number = %(no)s AND is_return = %(return)s AND canceled_at IS NULL
           UNION ALL
           SELECT billdate, aftertax FROM kacc9.pimas
           WHERE acctno = %(code)s AND billno = %(no)s AND (billtype = '2') = %(return)s AND coalesce(canceled, 'N') <> 'Y'
           ORDER BY 1 DESC LIMIT 1""",
        {"code": code, "no": number, "return": is_return},
    ).fetchone()
    if row:
        day = row["bill_date"]
        raise HTTPException(409, f"ผู้ขายรายนี้มีบิลเลขที่ {number} อยู่แล้ว วันที่ {day.day}/{day.month}/{day.year + 543} "
                                 f"ยอด {abs(row['total'] or 0):,.2f} บาท")


def receive(con, purchase_id: int, supplier_id: int, day: date, lines: list[PurchaseLine]) -> None:
    """Fill the supplier's open orders with this delivery, oldest order first."""
    for x in lines:
        left = x.qty
        if not x.product_id or left <= 0:
            continue
        for line in con.execute(
            """SELECT l.id, l.qty - l.received AS missing FROM order_progress l JOIN purchase_orders o ON o.id = l.order_id
               WHERE o.supplier_id = %s AND l.product_id = %s AND o.order_date <= %s AND o.closed_at IS NULL AND l.received < l.qty
               ORDER BY o.order_date, o.id, l.line""",
            (supplier_id, x.product_id, day),
        ).fetchall():
            taken = min(left, line["missing"])
            con.execute("INSERT INTO order_receipts VALUES (%s, %s, %s)", (line["id"], purchase_id, taken))
            left -= taken
            if not left:
                break


@router.post("", status_code=201)
def create_purchase(body: SavePurchase, user: Editor) -> dict[str, Any]:
    with pool.connection() as con:
        con.execute("SELECT pg_advisory_xact_lock(2)")
        # The same form sent twice (a lost answer, a double click) is one bill.
        done = con.execute("SELECT id, number, total FROM purchases WHERE request_key = %s", (body.request_key,)).fetchone()
        if done:
            return done
        result = calculate(con, body)
        supplier, sign = result["supplier"], result["sign"]
        if not supplier["active"]:
            raise HTTPException(400, "ผู้ขายนี้เลิกใช้แล้ว")
        # KAcc has bills dated years ahead by mistake. 3 of 131,638 since 2023 came in over 180 days late.
        if not date.today() - timedelta(days=180) <= body.bill_date <= date.today():
            raise HTTPException(400, "วันที่บิลต้องไม่เกินวันนี้ และย้อนหลังได้ไม่เกิน 180 วัน")
        if not body.confirm_duplicate:
            refuse_duplicate(con, supplier["code"], body.number, body.is_return)
        products = products_of(con, body.lines)
        values = {
            "supplier_id": supplier["id"], "supplier_code": supplier["code"], "supplier_name": supplier["name"],
            "created_by": user["id"], "vat_month": later_month(body.bill_date, body.vat_months_later if result["rate"] else 0),
            **{k: supplier[k] for k in ("address1", "address2", "tax_id", "branch", "term_days", "cutoff_day")},
            **{k: getattr(body, k) for k in ("request_key", "number", "is_return", "bill_date", "cash", "reference", "remarks", "deduct")},
            **{k: result[k] for k in ("vat", "includes_vat", "rate", "before_tax", "tax", "total", "due_date")},
        }
        saved = con.execute(
            f"""INSERT INTO purchases ({', '.join(values)}) VALUES ({', '.join(f'%({k})s' for k in values)})
                RETURNING id, number, total""", values
        ).fetchone()
        with con.cursor() as cur:
            cur.executemany(
                """INSERT INTO purchase_lines (purchase_id, line, product_id, code, part_no, detail, unit, qty, price, discounts, amount)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::numeric[], %s)""",
                [
                    (saved["id"], n, x.product_id, products[x.product_id]["code"] if x.product_id else "", x.part_no, x.detail,
                     x.unit, sign * x.qty, x.price, [d for d in x.discounts if d], amount)
                    for n, (x, amount) in enumerate(zip(body.lines, result["amounts"]), 1)
                ],
            )
        if not body.is_return:
            receive(con, saved["id"], supplier["id"], body.bill_date, body.lines)
        audit.record(con, user["id"], "purchases", saved["id"], "create", {k: [None, saved[k]] for k in ("number", "total")})
    return saved


@router.post("/calculate")
def preview(body: PurchaseIn, _: Editor) -> dict[str, Any]:
    with pool.connection() as con:
        result = calculate(con, body)
    sign = result["sign"]
    return {
        "amounts": [sign * a for a in result["amounts"]], "due_date": result["due_date"], "rate": result["rate"],
        **{k: sign * result[k] for k in ("before_tax", "tax", "total")},
    }


@router.get("/price")
def propose_price(_: Editor, supplier_id: int, product_id: int, includes_vat: bool = False) -> dict[str, Any]:
    """The price on this supplier's open order, else its last price and discounts, else anyone's, else the product's
    own list price and discounts. `on_order` is what this supplier still has to deliver."""
    with pool.connection() as con:
        waiting = con.execute(
            """SELECT l.qty - l.received AS qty, l.price, l.discounts, o.number
               FROM order_progress l JOIN purchase_orders o ON o.id = l.order_id
               WHERE o.supplier_id = %s AND l.product_id = %s AND o.closed_at IS NULL AND l.received < l.qty
               ORDER BY o.order_date, o.id, l.line""",
            (supplier_id, product_id),
        ).fetchall()
        # Prices on orders are before VAT.
        ordered = next((w for w in waiting if w["price"] and not includes_vat), None)
        if ordered:
            found = {"price": ordered["price"], "discounts": ordered["discounts"], "source": "order", "number": ordered["number"]}
        else:
            found = last_price(con, "purchases", supplier_id, product_id, includes_vat)
        if not found:
            p = con.execute("SELECT * FROM products WHERE id = %s", (product_id,)).fetchone()
            found = {"price": p and p["list_price"], "source": "list",
                     "discounts": [d for i in range(1, 6) if (d := p[f"discount{i}"])] if p else []}
    return found | {"on_order": sum(w["qty"] for w in waiting) or None, "orders": ", ".join(dict.fromkeys(w["number"] for w in waiting))}


def defaults_for(con, supplier: dict) -> dict[str, Any]:
    """How this supplier's last bill was entered; 99.5% of lump bills repeat the one before."""
    last = con.execute(
        """SELECT * FROM (
             SELECT trim(d.detail) AS detail, d.bcode <> ALL (%(catch_all)s) AS itemised, h.taxic = 'Y' AS includes_vat,
                    h.cashed = 'Y' AS cash, coalesce(h.vat, 0) = 0 AS no_vat, h.billdate AS day, 0 AS new, h.id
             FROM kacc9.pimas h JOIN kacc9.pidet d ON d.billno = h.billno AND d.acctno = h.acctno
             WHERE h.acctno = %(code)s AND h.billtype <> '2'
             UNION ALL
             SELECT l.detail, l.product_id IS NOT NULL OR l.line > 1, p.includes_vat, p.cash, p.rate = 0, p.bill_date, 1, p.id
             FROM purchases p JOIN purchase_lines l ON l.purchase_id = p.id
             WHERE p.supplier_id = %(id)s AND NOT p.is_return AND p.canceled_at IS NULL) b
           ORDER BY day DESC, new DESC, id DESC, itemised DESC LIMIT 1""",
        {"code": supplier["code"], "id": supplier["id"], "catch_all": list(CATCH_ALL)},
    ).fetchone() or {}
    lump = not last.get("itemised", False)
    return {
        "supplier": {k: supplier[k] for k in ("id", "code", "name", "vat", "tax_id", "contact", "term_days", "cutoff_day", "active")},
        "lump": lump, "detail": last.get("detail") if lump and last.get("detail") else "ยอดรวมทั้งบิล",
        "includes_vat": bool(last.get("includes_vat")) and supplier["vat"],
        "no_vat": bool(last.get("no_vat")) and supplier["vat"], "cash": bool(last.get("cash")),
    }


@router.get("/suppliers/{supplier_id}")
def supplier_defaults(supplier_id: int, _: Editor) -> dict[str, Any]:
    with pool.connection() as con:
        supplier = con.execute("SELECT * FROM suppliers WHERE id = %s", (supplier_id,)).fetchone()
        if not supplier:
            raise HTTPException(404, "ไม่พบผู้ขายนี้")
        return defaults_for(con, supplier)


@router.get("/draft")
def draft(
    _: Editor, id: int | None = None, no: Annotated[str, Query(max_length=100)] = "", acct: Annotated[str, Query(max_length=100)] = ""
) -> dict[str, Any]:
    """What to fill the form with when copying a bill or returning goods from it, KAcc's bills included."""
    with pool.connection() as con:
        if id is not None:
            heads = con.execute(
                """SELECT number, supplier_id, is_return, deduct, reference, includes_vat, cash, vat AND rate = 0 AS no_vat,
                          canceled_at IS NOT NULL AS canceled FROM purchases WHERE id = %s""", (id,)).fetchall()
            lines = con.execute("SELECT * FROM purchase_lines WHERE purchase_id = %s ORDER BY line", (id,)).fetchall()
        else:
            heads = con.execute(
                """SELECT billno AS number, s.id AS supplier_id, billtype = '2' AS is_return, coalesce(deduct, 0) AS deduct,
                          coalesce(po, '') AS reference, taxic = 'Y' AS includes_vat, cashed = 'Y' AS cash,
                          jourmode <> '2' AND coalesce(h.vat, 0) = 0 AS no_vat, coalesce(canceled, 'N') = 'Y' AS canceled
                   FROM kacc9.pimas h LEFT JOIN suppliers s ON s.code = h.acctno WHERE billno = %s AND acctno = %s""",
                (no, acct),
            ).fetchall()
            lines = con.execute(
                """SELECT p.id AS product_id, coalesce(d.mcode, '') AS part_no, coalesce(nullif(trim(detail), ''), bcode, '-') AS detail,
                          coalesce(ui, '') AS unit, coalesce(qty, 1) AS qty, coalesce(price, amount, 0) AS price,
                          ARRAY[d.discnt1, d.discnt2, d.discnt3, d.discnt4, d.discnt5] AS discounts
                   FROM kacc9.pidet d LEFT JOIN products p ON p.code = d.bcode
                   WHERE billno = %s AND acctno = %s AND coalesce(d.canceled, 'N') <> 'Y' ORDER BY line, d.id""",
                (no, acct),
            ).fetchall()
        if not heads:
            raise HTTPException(404, "ไม่พบบิลนี้")
        if len(heads) > 1:
            raise HTTPException(400, "KAcc มีเลขนี้ซ้ำกันหลายบิล จึงแยกรายการไม่ได้ กรุณาลงบิลใหม่เอง")
        head = heads[0]
        if head["supplier_id"] is None:
            raise HTTPException(400, "ผู้ขายของบิลนี้ไม่มีในข้อมูลผู้ขาย")
        supplier = con.execute("SELECT * FROM suppliers WHERE id = %s", (head["supplier_id"],)).fetchone()
        defaults = defaults_for(con, supplier)
    sign = -1 if head["is_return"] else 1
    lump = len(lines) == 1 and not lines[0]["product_id"]
    keys = ("product_id", "part_no", "detail", "unit", "price")
    return defaults | head | {
        "lump": lump, "detail": lines[0]["detail"] if lump else defaults["detail"],
        "lines": [{k: x[k] for k in keys} | {"qty": sign * x["qty"], "discounts": [d for d in x["discounts"] if d]} for x in lines],
    }


@router.get("/{purchase_id}", dependencies=[Viewer])
def get_purchase(purchase_id: int) -> dict[str, Any]:
    """In the same shape as KAcc's bills, with what only new bills have under `purchase`."""
    with pool.connection() as con:
        bill = con.execute(f"{AS_KACC} WHERE id = %s", (purchase_id,)).fetchone()
        if not bill:
            raise HTTPException(404, "ไม่พบบิลนี้")
        lines = con.execute(
            """SELECT line, code AS bcode, part_no, detail, qty, unit AS ui, price, discounts[1] AS discnt1, discounts[2] AS discnt2,
                      discounts[3] AS discnt3, discounts[4] AS discnt4, discounts[5] AS discnt5, amount, false AS canceled
               FROM purchase_lines WHERE purchase_id = %s ORDER BY line""",
            (purchase_id,),
        ).fetchall()
        purchase = con.execute(
            """SELECT p.id, cancel_reason, is_return, vat_month, p.vat AND rate <> 0 AS taxed, p.created_at, canceled_at, c.display_name AS created_by, x.display_name AS canceled_by
               FROM purchases p JOIN users c ON c.id = created_by LEFT JOIN users x ON x.id = canceled_by WHERE p.id = %s""",
            (purchase_id,),
        ).fetchone()
        orders = con.execute(
            """SELECT DISTINCT o.id, o.number FROM order_receipts r JOIN purchase_order_lines l ON l.id = r.order_line_id
               JOIN purchase_orders o ON o.id = l.order_id WHERE r.purchase_id = %s ORDER BY o.number""",
            (purchase_id,),
        ).fetchall()
        original = purchase["is_return"] and con.execute(
            """SELECT bill_date AS day, before_tax FROM purchases
               WHERE supplier_code = %(code)s AND number = %(no)s AND NOT is_return AND canceled_at IS NULL
               UNION ALL
               SELECT billdate, round(beforetax, 2) FROM kacc9.pimas
               WHERE acctno = %(code)s AND billno = %(no)s AND billtype <> '2' AND coalesce(canceled, 'N') <> 'Y'
               ORDER BY day DESC LIMIT 1""",
            {"code": bill["acctno"], "no": bill["po"]},
        ).fetchone()
    return {"bills": [bill], "lines": lines, "purchase": purchase | {
        "trial": TRIAL, "orders": orders, "original": original or None, "words": baht_text(bill["aftertax"]),
        "company": {k: os.environ.get(f"COMPANY_{k.upper()}", "") for k in ("name", "address", "tax_id")}}}


@router.post("/{purchase_id}/cancel", status_code=204)
def cancel_purchase(purchase_id: int, body: Reason, user: Editor) -> None:
    """The stock and the orders it filled follow by themselves: both are added up from bills that still count."""
    with pool.connection() as con:
        con.execute("SELECT pg_advisory_xact_lock(2)")
        bill = con.execute("SELECT canceled_at FROM purchases WHERE id = %s", (purchase_id,)).fetchone()
        if not bill:
            raise HTTPException(404, "ไม่พบบิลนี้")
        if bill["canceled_at"]:
            raise HTTPException(409, "บิลนี้ถูกยกเลิกไปแล้ว")
        con.execute("UPDATE purchases SET canceled_at = now(), canceled_by = %s, cancel_reason = %s WHERE id = %s",
                    (user["id"], body.reason, purchase_id))
        audit.record(con, user["id"], "purchases", purchase_id, "cancel", {"reason": [None, body.reason]})
