"""Products, customers, suppliers and product categories: one set of routes for all four.

Nothing is deleted, only made inactive, because old documents keep referring to it.
"""
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import errors
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import audit
from .auth import require
from .db import pool
from .lists import Book, Page, Size, Words
from .roles import EDIT, VIEW

router = APIRouter(prefix="/api")

Text = Annotated[str, Field(max_length=200)]
Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=4)]
Percent = Annotated[Decimal, Field(ge=-100, le=100, decimal_places=2)]  # KAcc has a few surcharges, e.g. -7


class Record(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=200)
    active: bool = True

    def complete(self, old: dict[str, Any] | None) -> None:
        """Fill in what follows from the other fields, before saving."""


class Category(Record):
    pass


class Product(Record):
    part_no: Text = ""
    item_group: Text = ""
    short_code: Text = ""
    model: Text = ""
    brand: Text = ""
    vendor: Text = ""
    unit: Text = ""
    category_id: int | None = None
    list_price: Money | None = None
    discount1: Percent = Decimal(0)
    discount2: Percent = Decimal(0)
    discount3: Percent = Decimal(0)
    discount4: Percent = Decimal(0)
    discount5: Percent = Decimal(0)
    cost: Money | None = None
    remarks: Text = ""

    def complete(self, old: dict[str, Any] | None) -> None:
        """The cost follows a new list price or discount, unless the cost was changed by hand too."""
        sources = ("list_price", "discount1", "discount2", "discount3", "discount4", "discount5")
        untouched = old and self.cost == old["cost"] and any(getattr(self, f) != old[f] for f in sources)
        if self.list_price is not None and (self.cost is None or untouched):
            self.cost = net_cost(self.list_price, *(getattr(self, f) for f in sources[1:]))


class Party(Record):
    """A customer or a supplier."""

    vat: bool = False
    tax_id: str = ""
    branch: str = Field("", pattern=r"^(\d{5})?$")
    address1: Text = ""
    address2: Text = ""
    phone: Text = ""
    mobile: Text = ""
    fax: Text = ""
    contact: Text = ""
    email: Text = ""
    term_days: int = Field(0, ge=0, le=3650)
    cutoff_day: int | None = Field(None, ge=0, le=31)
    remarks: Text = ""

    @field_validator("tax_id")
    @classmethod
    def check_tax_id(cls, value: str) -> str:
        digits = value.replace("-", "").replace(" ", "")
        if digits and not valid_tax_id(digits):
            raise ValueError("เลขผู้เสียภาษีไม่ถูกต้อง ต้องเป็นตัวเลข 13 หลัก กรุณาตรวจอีกครั้ง")
        return digits


def net_cost(list_price: Decimal, *discounts: Decimal) -> Decimal:
    """List price after the chained discounts, rounded to satang (BUSINESS_RULES.md C)."""
    for d in discounts:
        list_price *= 1 - d / 100
    return list_price.quantize(Decimal("0.01"), ROUND_HALF_UP)


def valid_tax_id(digits: str) -> bool:
    """13 digits, the last being the check digit of the Thai ID number scheme."""
    if len(digits) != 13 or not (digits.isascii() and digits.isdigit()):
        return False
    total = sum(int(d) * (13 - i) for i, d in enumerate(digits[:12]))
    return (11 - total % 11) % 10 == int(digits[12])


PARTY_SEARCH = "concat_ws(' ', code, name, phone, mobile, tax_id)"
KINDS: dict[str, tuple[type[Record], str]] = {
    "categories": (Category, "concat_ws(' ', code, name)"),
    "products": (
        Product,
        "concat_ws(' ', code, part_no, replace(part_no, '-', ''), item_group, short_code, name, model, brand)",
    ),
    "customers": (Party, PARTY_SEARCH),
    "suppliers": (Party, PARTY_SEARCH),
}


def save(con, kind: str, body: Record, user_id: int, row_id: int | None = None, version: int | None = None) -> int:
    """Insert, or update when row_id is given. Writes the change history and returns the id."""
    old = None
    if row_id is not None:
        old = con.execute(f"SELECT * FROM {kind} WHERE id = %s FOR UPDATE", (row_id,)).fetchone()
        if not old:
            raise HTTPException(404, "ไม่พบข้อมูลนี้")
        if old["version"] != version:
            raise HTTPException(409, "มีคนแก้ข้อมูลนี้ไปก่อนแล้ว กรุณาเปิดหน้านี้ใหม่ แล้วแก้อีกครั้ง")
        if old["code"] != body.code:
            raise HTTPException(400, "เปลี่ยนรหัสไม่ได้ เพราะเอกสารเก่าอ้างถึงรหัสนี้")
    body.complete(old)
    values = body.model_dump()
    try:
        if old:
            changes = audit.diff(old, values)
            if not changes:
                return row_id
            con.execute(
                f"UPDATE {kind} SET {', '.join(f'{k} = %({k})s' for k in changes)}, version = version + 1 WHERE id = %(id)s",
                values | {"id": row_id},
            )
        else:
            changes = {k: [None, v] for k, v in values.items() if v not in ("", None, 0)}
            row_id = con.execute(
                f"INSERT INTO {kind} ({', '.join(values)}) VALUES ({', '.join(f'%({k})s' for k in values)}) RETURNING id",
                values,
            ).fetchone()["id"]
    except errors.UniqueViolation:
        raise HTTPException(409, "มีรหัสนี้อยู่แล้ว")
    except errors.ForeignKeyViolation:
        raise HTTPException(400, "ไม่พบหมวดสินค้าที่เลือก")
    audit.record(con, user_id, kind, row_id, "update" if old else "create", changes)
    return row_id


def add_routes(kind: str, model: type[Record], search: str) -> None:
    stock = ", on_hand(id, true) AS stock_vat, on_hand(id, false) AS stock_nonvat" if kind == "products" else ""
    viewer = Depends(require(VIEW[kind]))
    editor = Annotated[dict, Depends(require(EDIT[kind]))]

    @router.get(f"/{kind}", dependencies=[viewer])
    def list_records(
        q: Words = "",
        inactive: bool = False,
        book: Book | None = None,
        category_id: int | None = None,
        page: Page = 1,
        size: Size = 50,
    ) -> dict[str, Any]:
        """Every word of `q` has to appear somewhere in the record. `book` is for customers and suppliers, `category_id` for products."""
        where = {"active = %s": None if inactive else True, "vat = %s": book and book == "vat", "category_id = %s": category_id}
        filters = {sql: value for sql, value in where.items() if value is not None and sql.split()[0] in model.model_fields}
        words = q.lower().split()
        condition = " AND ".join([f"strpos(lower({search}), %s) > 0"] * len(words) + list(filters)) or "true"
        values = [*words, *filters.values()]
        with pool.connection() as con:
            total = con.execute(f"SELECT count(*) AS n FROM {kind} WHERE {condition}", values).fetchone()["n"]
            rows = con.execute(
                f"""SELECT *{stock} FROM {kind} WHERE {condition} ORDER BY lower(code) = %s DESC, name, code
                    LIMIT {size} OFFSET {(page - 1) * size}""",
                [*values, q.strip().lower()],
            ).fetchall()
        return {"total": total, "rows": rows}

    @router.get(f"/{kind}/{{row_id}}", dependencies=[viewer])
    def get_record(row_id: int) -> dict[str, Any]:
        with pool.connection() as con:
            row = con.execute(f"SELECT * FROM {kind} WHERE id = %s", (row_id,)).fetchone()
            if not row:
                raise HTTPException(404, "ไม่พบข้อมูลนี้")
            history = con.execute(
                """SELECT a.at, u.display_name AS by, a.action, a.changes FROM audit_log a
                   LEFT JOIN users u ON u.id = a.user_id
                   WHERE a.entity = %s AND a.entity_id = %s ORDER BY a.id DESC LIMIT 100""",
                (kind, row_id),
            ).fetchall()
        return {"record": row, "history": history}

    @router.post(f"/{kind}", status_code=201)
    def create_record(body: model, user: editor) -> dict[str, int]:
        with pool.connection() as con:
            return {"id": save(con, kind, body, user["id"])}

    @router.put(f"/{kind}/{{row_id}}", status_code=204)
    def update_record(row_id: int, version: int, body: model, user: editor) -> None:
        with pool.connection() as con:
            save(con, kind, body, user["id"], row_id, version)


for _kind, (_model, _search) in KINDS.items():
    add_routes(_kind, _model, _search)
