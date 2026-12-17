"""Orders to suppliers, and what is still to come. Deliveries are matched in purchases.receive()."""
from datetime import date
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field

from . import audit
from .db import pool
from .lists import Page, Size, Words
from .purchases import Editor, PurchaseIn, PurchaseLine, Viewer, calculate, defaults_for
from .sales import Form, Reason, Text, products_of

router = APIRouter(prefix="/api/orders")

STATUS = """CASE WHEN o.closed_at IS NOT NULL THEN 'closed' WHEN l.done = l.lines THEN 'done'
                 WHEN l.received > 0 THEN 'partial' ELSE 'waiting' END"""


class OrderIn(Form):
    request_key: UUID
    supplier_id: int
    order_date: date
    attention: Text = ""
    remarks: Text = ""
    lines: list[PurchaseLine] = Field(min_length=1, max_length=200)


@router.post("", status_code=201)
def create_order(body: OrderIn, user: Editor) -> dict[str, int]:
    with pool.connection() as con:
        con.execute("SELECT pg_advisory_xact_lock(2)")
        done = con.execute("SELECT id FROM purchase_orders WHERE request_key = %s", (body.request_key,)).fetchone()
        if done:
            return done
        if any(x.qty <= 0 for x in body.lines):
            raise HTTPException(400, "จำนวนที่สั่งต้องมากกว่า 0")
        if body.order_date > date.today():
            raise HTTPException(400, "วันที่สั่งซื้อต้องไม่เกินวันนี้")
        result = calculate(con, PurchaseIn(supplier_id=body.supplier_id, bill_date=body.order_date, lines=body.lines))
        supplier, products = result["supplier"], products_of(con, body.lines)
        if not supplier["active"]:
            raise HTTPException(400, "ผู้ขายนี้เลิกใช้แล้ว")
        # KAcc's PO + Buddhist year + 4 digits. There the year had to be typed, and it stayed at 2565.
        stem = f"PO{body.order_date.year + 543}"
        last = con.execute("SELECT coalesce(max(substr(number, 7)::int), 0) AS n FROM purchase_orders WHERE number LIKE %s",
                           (stem + "%",)).fetchone()["n"]
        values = {
            "request_key": body.request_key, "number": f"{stem}{last + 1:04}", "order_date": body.order_date,
            "supplier_id": supplier["id"], "supplier_code": supplier["code"], "supplier_name": supplier["name"],
            "address1": supplier["address1"], "address2": supplier["address2"], "attention": body.attention,
            "remarks": body.remarks, "created_by": user["id"], **{k: result[k] for k in ("rate", "before_tax", "tax", "total")},
        }
        order_id = con.execute(
            f"INSERT INTO purchase_orders ({', '.join(values)}) VALUES ({', '.join(f'%({k})s' for k in values)}) RETURNING id", values
        ).fetchone()["id"]
        with con.cursor() as cur:
            cur.executemany(
                """INSERT INTO purchase_order_lines (order_id, line, product_id, code, part_no, detail, unit, qty, price, discounts, amount)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::numeric[], %s)""",
                [
                    (order_id, n, x.product_id, products[x.product_id]["code"] if x.product_id else "", x.part_no, x.detail, x.unit,
                     x.qty, x.price, [d for d in x.discounts if d], amount)
                    for n, (x, amount) in enumerate(zip(body.lines, result["amounts"]), 1)
                ],
            )
        audit.record(con, user["id"], "orders", order_id, "create", {k: [None, values[k]] for k in ("number", "total")})
    return {"id": order_id}


# A line without a product can't be matched with a delivery, so it doesn't keep an order open.
LIST = f"""SELECT o.id, o.number, o.order_date, o.supplier_code, o.supplier_name, o.total, l.lines, l.done, {STATUS} AS status
    FROM purchase_orders o JOIN LATERAL (
      SELECT count(*) AS lines, count(*) FILTER (WHERE received >= qty OR product_id IS NULL) AS done, sum(received) AS received
      FROM order_progress WHERE order_id = o.id) l ON true"""


@router.get("", dependencies=[Viewer])
def list_orders(
    q: Words = "",
    date_from: date | None = None,
    date_to: date | None = None,
    status: Literal["open", "waiting", "partial", "done", "closed"] | None = None,
    page: Page = 1,
    size: Size = 50,
) -> dict[str, Any]:
    found = f"""({LIST}) o WHERE strpos(lower(concat_ws(' ', number, supplier_code, supplier_name)), %(q)s) > 0
                AND (%(from)s::date IS NULL OR order_date >= %(from)s) AND (%(to)s::date IS NULL OR order_date <= %(to)s)
                AND (%(statuses)s::text[] IS NULL OR status = ANY(%(statuses)s))"""
    params = {"q": q.strip().lower(), "from": date_from, "to": date_to,
              "statuses": ["waiting", "partial"] if status == "open" else status and [status]}
    with pool.connection() as con:
        total = con.execute(f"SELECT count(*) AS n FROM {found}", params).fetchone()["n"]
        rows = con.execute(
            f"SELECT * FROM {found} ORDER BY order_date DESC, id DESC LIMIT {size} OFFSET {(page - 1) * size}", params
        ).fetchall()
    return {"total": total, "rows": rows}


@router.get("/draft")
def draft(_: Editor, id: int) -> dict[str, Any]:
    """What to fill the form with when making a new order from an old one."""
    with pool.connection() as con:
        order = con.execute("SELECT attention, supplier_id FROM purchase_orders WHERE id = %s", (id,)).fetchone()
        if not order:
            raise HTTPException(404, "ไม่พบใบสั่งซื้อนี้")
        lines = con.execute(
            """SELECT product_id, part_no, detail, unit, qty, price, discounts FROM purchase_order_lines
               WHERE order_id = %s ORDER BY line""", (id,)).fetchall()
        supplier = con.execute("SELECT * FROM suppliers WHERE id = %s", (order["supplier_id"],)).fetchone()
        return defaults_for(con, supplier) | {"lump": False, "attention": order["attention"], "lines": lines}


@router.get("/{order_id}", dependencies=[Viewer])
def get_order(order_id: int) -> dict[str, Any]:
    with pool.connection() as con:
        order = con.execute(
            f"""SELECT o.*, l.status, c.display_name AS created_by, x.display_name AS closed_by
                FROM purchase_orders o JOIN ({LIST}) l ON l.id = o.id
                JOIN users c ON c.id = o.created_by LEFT JOIN users x ON x.id = o.closed_by WHERE o.id = %s""",
            (order_id,),
        ).fetchone()
        if not order:
            raise HTTPException(404, "ไม่พบใบสั่งซื้อนี้")
        lines = con.execute("SELECT * FROM order_progress WHERE order_id = %s ORDER BY line", (order_id,)).fetchall()
        deliveries = con.execute(
            """SELECT DISTINCT p.id, p.number, p.bill_date, p.total FROM order_receipts r
               JOIN purchase_order_lines l ON l.id = r.order_line_id JOIN purchases p ON p.id = r.purchase_id
               WHERE l.order_id = %s AND p.canceled_at IS NULL ORDER BY p.bill_date, p.id""",
            (order_id,),
        ).fetchall()
    return {"order": order, "lines": lines, "deliveries": deliveries}


@router.post("/{order_id}/close", status_code=204)
def close_order(order_id: int, body: Reason, user: Editor) -> None:
    with pool.connection() as con:
        con.execute("SELECT pg_advisory_xact_lock(2)")
        order = con.execute("SELECT closed_at FROM purchase_orders WHERE id = %s", (order_id,)).fetchone()
        if not order:
            raise HTTPException(404, "ไม่พบใบสั่งซื้อนี้")
        if order["closed_at"]:
            raise HTTPException(409, "ใบสั่งซื้อนี้ปิดไปแล้ว")
        con.execute("UPDATE purchase_orders SET closed_at = now(), closed_by = %s, close_reason = %s WHERE id = %s",
                    (user["id"], body.reason, order_id))
        audit.record(con, user["id"], "orders", order_id, "close", {"reason": [None, body.reason]})
