"""A product's stock card, and counting the shelf."""
from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from . import audit
from .auth import require
from .db import pool
from .lists import Page, Size
from .roles import EDIT, VIEW
from .sales import Form, Reason

router = APIRouter(prefix="/api/products/{product_id}")


class CountIn(Reason, Form):
    vat: bool
    counted: Decimal = Field(ge=0, max_digits=9, decimal_places=2)


@router.get("/stock", dependencies=[Depends(require(VIEW["products"]))])
def stock_card(product_id: int, page: Page = 1, size: Size = 50) -> dict[str, Any]:
    """The moves, newest first and KAcc's included, each with the stock left after it. The balance is counted back from
    today's stock, because 331 products in KAcc don't add up from the beginning (BUSINESS_RULES.md S)."""
    with pool.connection() as con:
        now = con.execute("SELECT on_hand(%(id)s, true) AS vat, on_hand(%(id)s, false) AS nonvat", {"id": product_id}).fetchone()
        if now["vat"] is None:
            raise HTTPException(404, "ไม่พบสินค้านี้")
        moves = con.execute(
            f"""WITH m AS (
                  SELECT vat, day, kind, doc_id, number, NULL AS acct, party, qty, 1 AS new, extract(epoch FROM at) AS seq
                  FROM stock_moves WHERE product_id = %(id)s
                  UNION ALL
                  SELECT b.vat, d.billdate, d.kind, NULL, d.billno, d.acctno, d.party, d.qty, 0, d.id
                  FROM (SELECT 'sale' AS kind, billdate, billno, acctno, c.name AS party, -qty AS qty, jourmode, d.id, bcode, canceled
                        FROM kacc9.sidet d LEFT JOIN customers c ON c.code = acctno
                        UNION ALL
                        SELECT 'purchase', billdate, billno, acctno, s.name, qty, jourmode, d.id, bcode, canceled
                        FROM kacc9.pidet d LEFT JOIN suppliers s ON s.code = acctno) d
                  JOIN (VALUES (true, '2'), (false, '0')) b (vat, other) ON d.jourmode <> b.other
                  WHERE d.bcode = (SELECT code FROM products WHERE id = %(id)s) AND coalesce(d.canceled, 'N') <> 'Y' AND d.qty <> 0)
                SELECT vat, day, kind, doc_id, number, acct, party, qty, count(*) OVER () AS total,
                       CASE WHEN vat THEN %(vat)s ELSE %(nonvat)s END - coalesce(sum(qty) OVER (
                         PARTITION BY vat ORDER BY day DESC, new DESC, seq DESC
                         ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS balance
                FROM m ORDER BY day DESC, new DESC, seq DESC LIMIT {size} OFFSET {(page - 1) * size}""",
            {"id": product_id} | now,
        ).fetchall()
        cost = con.execute(
            """SELECT round(amount / qty, 4) AS cost, day, number, party, includes_vat FROM (
                 SELECT l.amount, l.qty, p.bill_date AS day, p.number, p.supplier_name AS party, p.includes_vat, 1 AS new, p.id
                 FROM purchase_lines l JOIN purchases p ON p.id = l.purchase_id
                 WHERE l.product_id = %(id)s AND p.canceled_at IS NULL AND l.qty > 0 AND l.amount > 0
                 UNION ALL
                 SELECT d.amount, d.qty, d.billdate, d.billno, s.name, d.taxic = 'Y', 0, d.id
                 FROM kacc9.pidet d LEFT JOIN suppliers s ON s.code = d.acctno
                 WHERE d.bcode = (SELECT code FROM products WHERE id = %(id)s)
                   AND coalesce(d.canceled, 'N') <> 'Y' AND d.qty > 0 AND d.amount > 0) x
               ORDER BY day DESC, new DESC, id DESC LIMIT 1""",
            {"id": product_id},
        ).fetchone()
    return now | {"moves": moves, "total": moves[0]["total"] if moves else 0, "last_purchase": cost}


@router.post("/count", status_code=201)
def count_stock(product_id: int, body: CountIn, user: Annotated[dict, Depends(require(EDIT["products"]))]) -> dict[str, Any]:
    with pool.connection() as con:
        con.execute("SELECT pg_advisory_xact_lock(2)")  # no bill may move the stock meanwhile
        before = con.execute("SELECT on_hand(%s, %s) AS n", (product_id, body.vat)).fetchone()["n"]
        if before is None:
            raise HTTPException(404, "ไม่พบสินค้านี้")
        con.execute(
            """INSERT INTO stock_counts (product_id, vat, count_date, counted, difference, reason, created_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (product_id, body.vat, date.today(), body.counted, body.counted - before, body.reason, user["id"]),
        )
        audit.record(con, user["id"], "stock", product_id, "count", {"vat" if body.vat else "nonvat": [before, body.counted]})
    return {"before": before, "counted": body.counted}
