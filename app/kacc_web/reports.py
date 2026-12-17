"""Reports over KAcc's bills and ours together. Each one is a title, columns, rows and totals, which the page, the
printout and the Excel file all show in the same way."""
import io
import os
from datetime import date, timedelta
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font

from . import TRIAL
from .auth import current_user
from .db import pool
from .roles import VIEW

router = APIRouter(prefix="/api/reports")
Name = Literal["vat-sales", "vat-purchases", "sales", "purchases", "stock"]
By = Literal["bill", "day", "month", "party", "person", "remark", "category", "line"]
AREA = {"vat-sales": "sales_reports", "sales": "sales_reports", "vat-purchases": "purchase_reports",
        "purchases": "purchase_reports", "stock": "products"}
MONTHS = "มกราคม กุมภาพันธ์ มีนาคม เมษายน พฤษภาคม มิถุนายน กรกฎาคม สิงหาคม กันยายน ตุลาคม พฤศจิกายน ธันวาคม".split()

# KAcc kept money as floats, so its amounts are rounded to satang here.
OLD = """SELECT h.billno, h.billdate, date_trunc('month', {vat_month})::date, jourmode <> '2', coalesce(h.vat, 0) <> 0,
                coalesce(cashed, 'N') = 'Y', h.acctno, h.acctname, coalesce(p.tax_id, ''), coalesce(p.branch, ''), coalesce(trim(sale), ''), coalesce(trim(h.remarks), ''),
                round(coalesce(beforetax, 0), 2), round(coalesce(tax, 0), 2), round(coalesce(aftertax, 0), 2),
                coalesce(canceled, 'N') = 'Y', false, h.id
         FROM kacc9.{table} h LEFT JOIN {parties} p ON p.code = h.acctno"""
BILLS = {
    "sales": f"""(SELECT s.number, bill_date AS day, date_trunc('month', bill_date)::date AS vat_month, s.vat, rate <> 0 AS taxed, cash,
                    customer_code AS code, customer_name AS name, coalesce(nullif(s.tax_id, ''), p.tax_id) AS tax_id,
                    coalesce(nullif(s.branch, ''), p.branch) AS branch, salesperson AS person, s.remarks AS remark, before_tax, tax, total,
                    canceled_at IS NOT NULL AS canceled, true AS new, s.id
             FROM sales s JOIN customers p ON p.id = customer_id
             UNION ALL {OLD.format(table="simas", parties="customers", vat_month="billdate")}) b""",
    "purchases": f"""(SELECT s.number, bill_date AS day, vat_month, s.vat, rate <> 0 AS taxed, cash,
                    supplier_code AS code, supplier_name AS name, coalesce(nullif(s.tax_id, ''), p.tax_id) AS tax_id,
                    coalesce(nullif(s.branch, ''), p.branch) AS branch, '' AS person, s.remarks AS remark, before_tax, tax, total,
                    canceled_at IS NOT NULL AS canceled, true AS new, s.id
             FROM purchases s JOIN suppliers p ON p.id = supplier_id
             UNION ALL {OLD.format(table="pimas", parties="suppliers", vat_month="coalesce(jourdate, billdate)")}) b""",
}
# One row per bill line. A few lines in KAcc aren't marked canceled although their bill is.
NEW_LINES = """SELECT l.product_id, l.qty, l.amount, h.bill_date AS day, h.vat, true AS new, h.number, {party} AS name, h.{code} AS code, l.detail, l.unit, l.price,
                      ARRAY(SELECT trim_scale(d) FROM unnest(l.discounts) d WHERE d <> 0) AS discounts, l.line, h.id
               FROM {lines} l JOIN {heads} h ON h.id = {key} WHERE canceled_at IS NULL"""
OLD_LINES = """SELECT p.id, coalesce(d.qty, 0), round(coalesce(d.amount, 0), 2), d.billdate, d.jourmode <> '2', false, d.billno, a.name, d.acctno,
                      coalesce(nullif(trim(d.detail), ''), d.bcode), d.ui, round(d.price, 4),
                      ARRAY(SELECT trim_scale(round(x, 2)) FROM unnest(ARRAY[discnt1, discnt2, discnt3, discnt4, discnt5]) x WHERE x <> 0), d.line, d.id
               FROM kacc9.{lines} d LEFT JOIN products p ON p.code = d.bcode LEFT JOIN {parties} a ON a.code = d.acctno
               WHERE coalesce(d.canceled, 'N') <> 'Y' AND NOT EXISTS (
                 SELECT FROM kacc9.{heads} h WHERE h.billno = d.billno AND h.acctno = d.acctno AND h.billdate = d.billdate AND h.canceled = 'Y')"""
LINES = {
    "sales": f"""({NEW_LINES.format(party='h.customer_name', code='customer_code', lines='sale_lines', heads='sales', key='sale_id')}
                  UNION ALL {OLD_LINES.format(lines='sidet', heads='simas', parties='customers')}) l""",
    "purchases": f"""({NEW_LINES.format(party='h.supplier_name', code='supplier_code', lines='purchase_lines', heads='purchases', key='purchase_id')}
                  UNION ALL {OLD_LINES.format(lines='pidet', heads='pimas', parties='suppliers')}) l""",
}
MONEY = [("before_tax", "มูลค่าสินค้า", "money"), ("tax", "ภาษี", "money"), ("total", "ยอดรวม", "money")]


def thai_month(day: date) -> str:
    return f"{MONTHS[day.month - 1]} {day.year + 543}"


def thai_day(day: date) -> str:
    return f"{day.day}/{day.month}/{day.year + 543}"


def add_up(rows: list[dict], columns: list[tuple]) -> dict[str, Any]:
    """Totals of the money and count columns. Quantities in different units are not added up."""
    return {key: sum(r[key] for r in rows) for key, _, kind in columns if kind in ("money", "count")}


def notes_on(con, rows: list[dict], until: date) -> list[str]:
    """What isn't final about the numbers while KAcc is still the master."""
    if not TRIAL:
        return []
    last = con.execute("SELECT max(billdate) AS d FROM kacc9.simas").fetchone()["d"]
    return [text for text, show in (
        ("มีบิลทดลองที่ออกในระบบใหม่รวมอยู่ด้วย ห้ามใช้ยื่นภาษี", any(r["new"] for r in rows)),
        (f"ข้อมูลจาก KAcc มีถึงวันที่ {last and thai_day(last)} เท่านั้น", not last or until > last),
    ) if show]


def vat_report(con, kind: str, month: date) -> dict[str, Any]:
    """Every VAT bill of the month. Canceled sales bills stay in with 0 baht, so no number is missing."""
    rows = con.execute(
        f"""SELECT day, number, name || CASE WHEN canceled THEN ' (ยกเลิก)' ELSE '' END AS name, tax_id,
                   CASE WHEN branch = '00000' THEN 'สำนักงานใหญ่' ELSE branch END AS branch, taxed, new::int AS new,
                   {', '.join(f'CASE WHEN canceled THEN 0.00 ELSE {k} END AS {k}' for k, _, _ in MONEY)}
            FROM {BILLS[kind]} WHERE vat AND vat_month = %s {'' if kind == 'sales' else 'AND NOT canceled'} ORDER BY day, b.number, b.id""",
        (month,),
    ).fetchall()
    untaxed = [r for r in rows if not r["taxed"]]
    rows = [r | {"n": n} for n, r in enumerate((r for r in rows if r["taxed"]), 1)]
    party = "ผู้ซื้อ" if kind == "sales" else "ผู้ขาย"
    missing = sum(not r["tax_id"] for r in rows)
    return {
        "title": "รายงานภาษีขาย" if kind == "sales" else "รายงานภาษีซื้อ", "subtitle": f"ประจำเดือน {thai_month(month)}",
        "columns": [("n", "ลำดับ", "number"), ("day", "วันที่", "date"), ("number", "เลขที่ใบกำกับภาษี", "text"), ("name", f"ชื่อ{party}", "text"),
                    ("tax_id", f"เลขผู้เสียภาษี{party}", "text"), ("branch", "สาขา", "text"), *MONEY],
        "rows": rows,
        "notes": [text for text, show in (
            (f"ไม่มีเลขผู้เสียภาษีของ{party} {missing} ใบ ต้องเติมในข้อมูล{'ลูกค้า' if kind == 'sales' else 'ผู้ขาย'}ก่อน", missing),
            (f"ไม่รวมบิลที่ไม่มี VAT (สินค้ายกเว้นภาษี) {len(untaxed)} ใบ มูลค่า {sum(r['total'] for r in untaxed):,.2f} บาท", untaxed),
        ) if show] + notes_on(con, rows, month + timedelta(days=27)),
    }


def summary(con, kind: str, by: str, start: date, end: date, book: str, product: int | None = None) -> dict[str, Any]:
    if start > end:
        raise HTTPException(400, "วันที่เริ่มต้องไม่เกินวันที่สิ้นสุด")
    if by == "bill" and (end - start).days > 92:
        raise HTTPException(400, "รายงานรายบิลเลือกได้ไม่เกิน 3 เดือน")
    if by == "line" and product is None and (end - start).days > 31:
        raise HTTPException(400, "รายงานแยกรายการเลือกได้ไม่เกิน 1 เดือน ถ้าจะดูนานกว่านั้นให้เลือกสินค้าก่อน")
    if by == "person" and kind == "purchases":
        raise HTTPException(400, "บิลซื้อไม่มีชื่อพนักงาน")
    where = "day BETWEEN %(start)s AND %(end)s AND (%(book)s = 'all' OR vat = (%(book)s = 'vat'))"
    params = {"start": start, "end": end, "book": book, "product": product}
    who = "ลูกค้า" if kind == "sales" else "ผู้ขาย"
    notes, subject = [], ""
    if by == "category":
        columns = [("label", "หมวดสินค้า", "text"), ("lines", "รายการ", "count"), ("amount", "จำนวนเงิน", "money")]
        rows = con.execute(
            f"""SELECT coalesce(c.name, 'ไม่ผูกกับสินค้า หรือไม่มีหมวด') AS label, count(*) AS lines, sum(amount) AS amount, sum(l.new::int) AS new
                FROM {LINES[kind]} LEFT JOIN products p ON p.id = l.product_id LEFT JOIN categories c ON c.id = p.category_id
                WHERE {where} GROUP BY c.id, c.name ORDER BY amount DESC""", params).fetchall()
        notes.append("ยอดตามรายการในบิล ก่อนส่วนลดท้ายบิลและก่อนบวกภาษี จึงไม่เท่ากับยอดรวมของบิล")
    elif by == "line":
        columns = [("day", "วันที่", "date"), ("number", "เลขที่บิล", "text"), ("name", who, "text"), ("detail", "รายการ", "text"), ("qty", "จำนวน", "quantity"),
                   ("unit", "หน่วย", "text"), ("price", "ราคา", "price"), ("discounts", "ส่วนลด", "text"), ("amount", "จำนวนเงิน", "money")]
        rows = con.execute(
            f"""SELECT day, number, name, detail, qty, unit, price, array_to_string(discounts, '+') || CASE WHEN discounts = '{{}}' THEN '' ELSE '%%' END AS discounts,
                       amount, new::int AS new
                FROM {LINES[kind]} WHERE {where} AND (%(product)s::bigint IS NULL OR product_id = %(product)s)
                ORDER BY day{'' if product is None else ' DESC'}, number, l.id, line""", params).fetchall()
        notes.append("จำนวนเงินตามรายการในบิล ก่อนส่วนลดท้ายบิลและก่อนบวกภาษี")
        if product is not None:
            found = con.execute("SELECT code, name FROM products WHERE id = %s", (product,)).fetchone()
            if not found:
                raise HTTPException(404, "ไม่พบสินค้านี้")
            subject = f"{found['code']} {found['name']} "
    elif by == "bill":
        columns = [("day", "วันที่", "date"), ("number", "เลขที่บิล", "text"), ("name", who, "text"), ("paid", "ชำระ", "text"), *MONEY]
        rows = con.execute(
            f"""SELECT day, number, name, CASE WHEN cash THEN 'เงินสด' ELSE 'เงินเชื่อ' END AS paid, before_tax, tax, total, new::int AS new
                FROM {BILLS[kind]} WHERE {where} AND NOT canceled ORDER BY day, b.number, b.id""", params).fetchall()
        for paid in ("เงินสด", "เงินเชื่อ"):
            some = [r["total"] for r in rows if r["paid"] == paid]
            notes.append(f"{paid} {len(some):,} ใบ {sum(some):,.2f} บาท")
    else:
        key, label, order, head, shown = {
            "day": ("day", "day", "1", "วันที่", "date"),
            "month": ("date_trunc('month', day)::date", "date_trunc('month', day)::date", "1", "เดือน", "month"),
            "party": ("code", "max(name) || ' ' || coalesce(code, '')", "total DESC", who, "text"),
            "person": ("person", "coalesce(nullif(person, ''), 'ไม่ระบุ')", "total DESC", "พนักงานขาย", "text"),
            "remark": ("remark", "coalesce(nullif(remark, ''), 'ไม่มีหมายเหตุ')", "total DESC", "หมายเหตุ", "text"),
        }[by]
        columns = [("label", head, shown), ("bills", "จำนวนบิล", "count"), *MONEY]
        rows = con.execute(
            f"""SELECT {label} AS label, count(*) AS bills, {', '.join(f'sum({k}) AS {k}' for k, _, _ in MONEY)}, sum(new::int) AS new
                FROM {BILLS[kind]} WHERE {where} AND NOT canceled GROUP BY {key} ORDER BY {order}""", params).fetchall()
    return {
        "title": "สรุปยอดขาย" if kind == "sales" else "สรุปยอดซื้อ",
        "subtitle": f"{subject}{thai_day(start)} ถึง {thai_day(end)}" + {"all": "", "vat": " เฉพาะบิล VAT", "nonvat": " เฉพาะบิลไม่มี VAT"}[book],
        "columns": columns, "rows": rows, "notes": notes + notes_on(con, rows, end),
    }


def stock(con, category: int | None, everything: bool = False) -> dict[str, Any]:
    rows = con.execute(
        """SELECT p.code, p.part_no, concat_ws(' ', nullif(p.name, ''), nullif(p.model, ''), nullif(p.brand, '')) AS name, p.unit,
                  opening_vat + coalesce(m.vat, 0) AS vat, opening_nonvat + coalesce(m.nonvat, 0) AS nonvat, p.cost,
                  round((opening_vat + opening_nonvat + coalesce(m.vat, 0) + coalesce(m.nonvat, 0)) * coalesce(p.cost, 0), 2) AS value,
                  coalesce(m.moves, 0) AS new
           FROM products p LEFT JOIN (
             SELECT product_id, sum(qty) FILTER (WHERE vat) AS vat, sum(qty) FILTER (WHERE NOT vat) AS nonvat, count(*) AS moves
             FROM stock_moves GROUP BY product_id) m ON m.product_id = p.id
           WHERE (%(category)s::bigint IS NULL OR category_id = %(category)s)
             AND (%(everything)s AND p.active OR opening_vat + coalesce(m.vat, 0) <> 0 OR opening_nonvat + coalesce(m.nonvat, 0) <> 0)
           ORDER BY p.code""", {"category": category, "everything": everything}).fetchall()
    name = category and con.execute("SELECT name FROM categories WHERE id = %s", (category,)).fetchone()
    negative, unpriced = sum(r["vat"] + r["nonvat"] < 0 for r in rows), sum(r["cost"] is None for r in rows)
    return {
        "title": "รายการสินค้าและสต็อก" if everything else "สต็อกคงเหลือ", "subtitle": f"ณ วันที่ {thai_day(date.today())}" + (f" หมวด {name['name']}" if name else ""),
        "columns": [("code", "รหัสสินค้า", "text"), ("part_no", "เบอร์โรงงาน", "text"), ("name", "ชื่อสินค้า", "text"), ("unit", "หน่วย", "text"),
                    ("vat", "สต็อก VAT", "quantity"), ("nonvat", "ไม่มี VAT", "quantity"), ("cost", "ต้นทุน", "price"), ("value", "มูลค่า", "money")],
        "rows": rows,
        "notes": ["มูลค่าคิดจากต้นทุนในหน้าสินค้า ไม่ใช่ต้นทุนเฉลี่ย และไม่รวมของที่ลงบิลซื้อเป็นยอดรวม"]
        + [text for text, show in ((f"สต็อกติดลบ {negative:,} รายการ", negative), (f"ไม่มีต้นทุน {unpriced:,} รายการ จึงคิดมูลค่าเป็น 0", unpriced)) if show]
        + notes_on(con, [], date.today()),
    }


def build(
    name: Name,
    user: Annotated[dict, Depends(current_user)],
    month: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    by: By = "day",
    book: Literal["all", "vat", "nonvat"] = "all",
    category_id: int | None = None,
    product_id: int | None = None,
    everything: bool = False,
) -> dict[str, Any]:
    if user["role"] not in VIEW[AREA[name]]:
        raise HTTPException(403, "บัญชีนี้ไม่มีสิทธิ์ดูรายงานนี้")
    this_month = date.today().replace(day=1)
    with pool.connection() as con:
        if name.startswith("vat-"):
            report = vat_report(con, name[4:], (month or this_month).replace(day=1))
        elif name == "stock":
            report = stock(con, category_id, everything)
        else:
            report = summary(con, name, by, date_from or this_month, date_to or date.today(), book, product_id)
    keys = [key for key, _, _ in report["columns"]]
    return report | {
        "company": {k: os.environ.get(f"COMPANY_{k.upper()}", "") for k in ("name", "address", "tax_id")},
        "totals": add_up(report["rows"], report["columns"]),
        "columns": [{"key": key, "label": label, "kind": kind} for key, label, kind in report["columns"]],
        "rows": [[r[k] for k in keys] for r in report["rows"]],
    }


Report = Annotated[dict, Depends(build)]
# Thai Excel shows a date in this format with the Buddhist year.
FORMATS = {"money": "#,##0.00", "price": "#,##0.00##", "quantity": "#,##0.##", "count": "#,##0",
           "date": "[$-1070000]d/mm/yyyy;@", "month": "[$-1070000]mmm yyyy;@"}


@router.get("/{name}")
def show(report: Report) -> dict[str, Any]:
    return report


@router.get("/{name}/excel")
def excel(report: Report) -> Response:
    book = Workbook()
    sheet = book.active
    sheet.title = report["title"]
    columns = report["columns"]
    company = report["company"]
    for text in filter(None, (company["name"], company["tax_id"] and f"เลขประจำตัวผู้เสียภาษี {company['tax_id']}", report["title"], report["subtitle"], *report["notes"])):
        sheet.append([text])
    sheet.append([])
    sheet.append([c["label"] for c in columns])
    head = sheet.max_row
    total = [report["totals"].get(c["key"]) for c in columns]
    total[0] = "รวม"
    for row in [*report["rows"], total]:
        sheet.append([ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v for v in row])
    for i, column in enumerate(columns):
        cells = [line[i] for line in sheet.iter_rows(min_row=head)]
        cells[0].font = cells[-1].font = Font(bold=True)
        for cell in cells[1:]:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # a name that starts with "=" must not become a formula
            elif column["kind"] in FORMATS:
                cell.number_format = FORMATS[column["kind"]]
        longest = max(len(str(c.value or "")) for c in cells)
        sheet.column_dimensions[cells[0].column_letter].width = min(max(longest, 10) + 2, 50)
    sheet.freeze_panes = sheet.cell(head + 1, 1)
    file = io.BytesIO()
    book.save(file)
    return Response(file.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(report['title'] + ' ' + report['subtitle'].replace('/', '-'))}.xlsx"})
