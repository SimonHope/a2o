"""What a customer has bought. The bills themselves come from /api/bills/sales?acct=<code>."""
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from .auth import require
from .db import pool
from .lists import Page, Size, Words
from .reports import LINES
from .roles import VIEW

router = APIRouter(prefix="/api/customers/{customer_id}")


@router.get("/products")
def bought(
    customer_id: int,
    user: Annotated[dict, Depends(require(VIEW["customers"]))],
    q: Words = "",
    date_from: date | None = None,
    date_to: date | None = None,
    page: Page = 1,
    size: Size = 50,
) -> dict[str, Any]:
    """One row per product, the last one bought first, with returns taken off. Almost half of KAcc's lines have no
    product, so those are grouped by the words on the bill. The baht are only for roles that may see sales totals."""
    with pool.connection() as con:
        customer = con.execute("SELECT code FROM customers WHERE id = %s", (customer_id,)).fetchone()
        if not customer:
            raise HTTPException(404, "ไม่พบลูกค้านี้")
        last = lambda column: f"(array_agg({column} ORDER BY qty > 0 DESC, day DESC, l.new DESC, l.id DESC))[1]"
        rows = con.execute(
            f"""SELECT *, count(*) OVER () AS total FROM (
                  SELECT l.product_id, p.code, p.part_no, coalesce(nullif(p.name, ''), {last('detail')}) AS name, {last('l.unit')} AS unit,
                         count(DISTINCT (number, day)) FILTER (WHERE qty > 0) AS bills, sum(qty) AS qty, sum(amount) AS amount,
                         {last('day')} AS last_day, {last('number')} AS last_number, {last('CASE WHEN l.new THEN l.id END')} AS last_id,
                         {last('price')} AS price, {last("array_to_string(discounts, '+')")} AS discounts
                  FROM {LINES['sales']} LEFT JOIN products p ON p.id = l.product_id
                  WHERE l.code = %(code)s AND (%(from)s::date IS NULL OR day >= %(from)s) AND (%(to)s::date IS NULL OR day <= %(to)s)
                  GROUP BY l.product_id, p.id, CASE WHEN l.product_id IS NULL THEN lower(trim(detail)) END) x
                WHERE (SELECT coalesce(bool_and(strpos(lower(concat_ws(' ', code, part_no, replace(part_no, '-', ''), name)), word) > 0), true)
                       FROM unnest(%(words)s::text[]) word)
                ORDER BY last_day DESC, name, code LIMIT {size} OFFSET {(page - 1) * size}""",
            {"code": customer["code"], "from": date_from, "to": date_to, "words": q.lower().split()},
        ).fetchall()
    if user["role"] not in VIEW["sales_reports"]:
        for row in rows:
            del row["amount"]
    return {"total": rows[0]["total"] if rows else 0, "rows": rows}
