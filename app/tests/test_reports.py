import io
from datetime import date, timedelta

import openpyxl
import psycopg
import pytest

from test_purchases import buy, shop as buyer  # noqa: F401  (a fixture)
from test_sales import TODAY, give_back, line, number, sell

MONTH = TODAY.replace(day=1)


@pytest.fixture
def shop(buyer):  # noqa: F811
    """The purchase tests' shop, which can also sell."""
    buyer.c = {r["code"]: r["id"] for r in buyer.get("/api/customers").json()["rows"]}
    return buyer


def report(client, name, status=200, **params):
    r = client.get(f"/api/reports/{name}", params=params)
    assert r.status_code == status, r.text
    return r.json()


def column(data, key):
    i = [c["key"] for c in data["columns"]].index(key)
    return [row[i] for row in data["rows"]]


def test_sales_vat_report(shop):
    """Returns count as negative, canceled bills stay in with 0 baht, and bills without VAT stay out."""
    first, second = sell(shop, "C1"), sell(shop, "C1", lines=[line(qty="1", price="50", discounts=[])])
    give_back(shop, number(second), "C1", lines=[line(qty="1", price="10", discounts=[])])
    sell(shop, "C2")
    assert shop.post(f"/api/sales/{first['sale']['id']}/cancel", json={"reason": "x"}).status_code == 204
    data = report(shop, "vat-sales", month=str(MONTH))
    rows = dict(zip(column(data, "number"), column(data, "before_tax")))
    assert rows[number(first)] == "0.00" and "(ยกเลิก)" in str(data["rows"]) and len(rows) == 3
    assert sorted(rows.values()) == ["-10.00", "0.00", "50.00"]
    assert (data["totals"]["before_tax"], data["totals"]["tax"], data["totals"]["total"]) == ("40.00", "2.80", "42.80")
    assert any("ไม่มีเลขผู้เสียภาษี" in n for n in data["notes"]) and any("บิลทดลอง" in n for n in data["notes"])
    assert report(shop, "vat-sales", month="2025-01-01")["rows"] == []  # KAcc's test bills have no VAT


def test_purchase_vat_goes_to_the_chosen_month(shop):
    late = buy(shop, "S1", vat_months_later=2)
    assert late["purchase"]["vat_month"] != str(MONTH)
    buy(shop, "S1", no_vat=True)
    gone = buy(shop, "S1")
    assert shop.post(f"/api/purchases/{gone['purchase']['id']}/cancel", json={"reason": "x"}).status_code == 204
    now = report(shop, "vat-purchases", month=str(MONTH))
    assert now["rows"] == [] and any("ยกเว้นภาษี) 1 ใบ" in n for n in now["notes"])
    then = report(shop, "vat-purchases", month=late["purchase"]["vat_month"])
    assert column(then, "number") == [late["bills"][0]["billno"]]
    buy(shop, "S1", status=422, vat_months_later=7)


@pytest.mark.parametrize("by", ["bill", "day", "month", "party", "person", "remark"])
def test_summaries_add_up_to_the_same(shop, by):
    sell(shop, "C1"), sell(shop, "C2", cash=True), sell(shop, "C2")
    data = report(shop, "sales", by=by, date_from="2025-01-01", date_to=str(TODAY)) if by != "bill" else report(shop, "sales", by=by)
    kacc = 0 if by == "bill" else 30.30  # BN1 and both BN3; BN2 is canceled
    assert float(data["totals"]["before_tax"]) == pytest.approx(513 + kacc)
    assert sum(float(x) for x in column(data, "total")) == pytest.approx(float(data["totals"]["total"]))
    if by == "bill":
        assert "เงินสด 1 ใบ 171.00 บาท" in data["notes"]
    vat = report(shop, "sales", by=by, book="vat")
    assert vat["totals"]["total"] == "182.97"


def test_summary_by_category_and_limits(shop):
    sell(shop, lines=[line(product_id=shop.p["P1"]), line(detail="พิมพ์เอง", qty="1", price="5", discounts=[])])
    data = report(shop, "sales", by="category")
    assert dict(zip(column(data, "label"), column(data, "amount"))) == {"อะไหล่": "171.00", "ไม่ผูกกับสินค้า หรือไม่มีหมวด": "5.00"}
    assert "3 เดือน" in report(shop, "sales", 400, by="bill", date_from=str(TODAY - timedelta(days=100)))["detail"]
    assert "วันที่เริ่ม" in report(shop, "sales", 400, date_from=str(TODAY), date_to=str(TODAY - timedelta(days=1)))["detail"]
    assert "พนักงาน" in report(shop, "purchases", 400, by="person")["detail"]


def test_lines_and_price_history(shop):
    """Without a product it is every line of the month, with one it is that product's prices, KAcc's included."""
    sell(shop, lines=[line(product_id=shop.p["P1"], discounts=["10", "2.5"]), line(detail="พิมพ์เอง", qty="1", price="5", discounts=[])])
    data = report(shop, "sales", by="line")
    assert column(data, "detail") == ["ของทดสอบ", "พิมพ์เอง"] and column(data, "discounts") == ["10+2.5%", ""]
    history = report(shop, "sales", by="line", product_id=shop.p["P1"], date_from="2025-01-01")
    assert column(history, "number")[1:] == ["BN3", "BN3", "BN1"] and column(history, "discounts")[-1] == "30+5%"
    assert history["subtitle"].startswith("P1 ") and "1 เดือน" in report(shop, "sales", 400, by="line", date_from="2025-01-01")["detail"]
    report(shop, "sales", 404, by="line", product_id=0)


def test_lines_of_a_canceled_kacc_bill_are_left_out(shop):
    with psycopg.connect() as con:
        con.execute("""INSERT INTO kacc9.sidet (id, billdate, billno, line, detail, qty, price, amount, acctno, canceled, jourmode)
                       VALUES (99, '2025-01-11', 'BN2', 1, 'ลืมยกเลิก', 1, 7, 7, 'C2', 'N', '2')""")
    try:
        data = report(shop, "sales", by="line", date_from="2025-01-01", date_to="2025-01-31")
    finally:
        with psycopg.connect() as con:
            con.execute("DELETE FROM kacc9.sidet WHERE id = 99")
    assert column(data, "number") == ["BN1", "BN1", "BN3", "BN3"]


def test_a_return_shows_its_original(shop):
    first = buy(shop, "S1", number="OR-1")
    back = buy(shop, "S1", is_return=True, reference="OR-1", lines=[{"detail": "ของชำรุด", "qty": "1", "price": "30"}])["purchase"]
    assert back["original"] == {"day": str(TODAY), "before_tax": "100.00"} and back["words"] == "สามสิบสองบาทสิบสตางค์"
    assert first["purchase"]["original"] is None and buy(shop, "S1", is_return=True)["purchase"]["original"] is None


def test_stock_report(shop):
    """P1 starts with 5 in VAT stock and 10 in the other, and costs 12.3456."""
    sell(shop, lines=[line(product_id=shop.p["P1"], qty="4")])
    data = report(shop, "stock")
    i = column(data, "code").index("P1")
    assert [column(data, k)[i] for k in ("vat", "nonvat", "cost", "value")] == ["5", "6", "12.3456", "135.80"]
    sell(shop, lines=[line(product_id=shop.p["P2"], qty="10")])
    assert shop.post(f"/api/products/{shop.p['P2']}/count", json={"vat": True, "counted": "0", "reason": "นับ"}).status_code == 201
    assert "P2" not in column(report(shop, "stock"), "code") and "P2" in column(report(shop, "stock", everything="true"), "code")
    with psycopg.connect() as con:
        category = con.execute("SELECT id FROM categories WHERE name = 'อะไหล่'").fetchone()[0]
    assert "P2" in column(data, "code") and "P2" not in column(report(shop, "stock", everything="true", category_id=category), "code")


def test_excel(shop):
    with psycopg.connect() as con:
        con.execute("UPDATE customers SET name = '=1+1', tax_id = '0105500000001' WHERE code = 'C1'")
    bill = number(sell(shop, "C1"))
    r = shop.get("/api/reports/vat-sales/excel", params={"month": str(MONTH)})
    assert r.status_code == 200 and "xlsx" in r.headers["content-disposition"]
    sheet = openpyxl.load_workbook(io.BytesIO(r.content)).active
    rows = list(sheet.iter_rows())
    data, total = rows[-2], rows[-1]
    assert [c.value for c in data[2:]] == [bill, "=1+1", "0105500000001", None, 171, 11.97, 182.97]
    assert data[3].data_type == "s" and data[1].value.date() == TODAY
    assert [c.value for c in total][6:] == [171, 11.97, 182.97]


def test_roles(as_role):
    want = {"office": (200, 200, 200), "readonly": (200, 200, 200), "stock": (403, 200, 200), "sales": (403, 403, 403)}
    for role, codes in want.items():
        client = as_role(role)
        assert tuple(client.get(f"/api/reports/{n}").status_code for n in ("vat-sales", "purchases", "stock")) == codes, role
    assert as_role("sales").get("/api/reports/vat-sales/excel").status_code == 403
