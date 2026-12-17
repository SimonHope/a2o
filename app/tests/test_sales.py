from datetime import date, timedelta
from decimal import Decimal as D
from uuid import uuid4

import psycopg
import pytest

from kacc_web import load_masters
from kacc_web.bill_math import baht_text, due_date, line_amount, totals
from kacc_web.db import pool
from kacc_web.sales import take_number

TODAY = date.today()
YEAR = f"{(TODAY.year + 543) % 100:02}"


@pytest.mark.parametrize("amount,words", [
    ("0", "ศูนย์บาทถ้วน"), ("1", "หนึ่งบาทถ้วน"), ("11", "สิบเอ็ดบาทถ้วน"), ("21.21", "ยี่สิบเอ็ดบาทยี่สิบเอ็ดสตางค์"),
    ("101", "หนึ่งร้อยเอ็ดบาทถ้วน"), ("0.5", "ห้าสิบสตางค์"), ("-1250.75", "หนึ่งพันสองร้อยห้าสิบบาทเจ็ดสิบห้าสตางค์"),
    ("1000001", "หนึ่งล้านเอ็ดบาทถ้วน"), ("21000000", "ยี่สิบเอ็ดล้านบาทถ้วน"), ("10", "สิบบาทถ้วน"),
])
def test_thai_words(amount, words):
    assert baht_text(D(amount)) == words


def test_amounts():
    assert line_amount(D(2), D(1000), [D(30), D(5)]) == D("1330.00")
    assert line_amount(D(-1), D("0.05"), [D(50)]) == D("-0.03")  # half goes away from zero, both ways
    assert totals([D(100)], D(10), D(7), False) == (D(90), D("6.30"), D("96.30"))
    assert totals([D(100)], D(0), D(7), True) == (D("93.46"), D("6.54"), D(100))


@pytest.mark.parametrize("day,term,cutoff,due", [
    ("2025-03-10", 120, 25, "2025-07-31"), ("2025-03-25", 120, 25, "2025-08-31"), ("2025-03-24", 120, 25, "2025-07-31"),
    ("2025-03-31", 30, 0, "2025-04-30"), ("2025-12-26", 0, 25, "2026-01-31"), ("2025-03-10", 0, None, "2025-03-10"),
    ("2025-10-31", 120, None, "2026-02-28"), ("2025-03-25", 30, None, "2025-04-25"),
])
def test_due_date(day, term, cutoff, due):
    assert due_date(date.fromisoformat(day), term, cutoff) == date.fromisoformat(due)


@pytest.fixture
def shop(signed_in):
    """C1 is a VAT customer, C2 isn't. C1's last bill in KAcc had a billing round from the 25th."""
    load_masters.load()
    ids = lambda kind: {r["code"]: r["id"] for r in signed_in.get(f"/api/{kind}").json()["rows"]}
    signed_in.c, signed_in.p = ids("customers"), ids("products")
    return signed_in


def line(**fields):
    return {"detail": "ของทดสอบ", "qty": "2", "price": "100", "discounts": ["10", "5"]} | fields


def sell(client, customer="C2", status=201, **fields):
    body = {"customer_id": client.c[customer], "series": "BN" if customer == "C2" else "BV", "bill_date": str(TODAY),
            "request_key": str(uuid4()), "lines": [line()]} | fields
    r = client.post("/api/sales", json=body)
    assert r.status_code == status, r.text
    return client.get(f"/api/sales/{r.json()['id']}").json() if status == 201 else r.json()["detail"]


def number(data):
    return data["bills"][0]["billno"]


def give_back(client, original, customer="C2", status=201, **fields):
    return sell(client, customer, status, original_no=original, remarks="ของชำรุด", **fields)


def test_sell_and_show_next_to_kacc_bills(shop):
    data = sell(shop, lines=[line(product_id=shop.p["P1"]), line(detail="พิมพ์เอง", qty="1", price="0.5", discounts=[])])
    bill = data["bills"][0]
    assert (number(data), bill["beforetax"], bill["tax"], bill["aftertax"]) == (f"BN{YEAR}000001", "171.50", "0.00", "171.50")
    assert [(x["bcode"], x["amount"], x["discnt2"]) for x in data["lines"]] == [("P1", "171.00", "5"), ("", "0.50", None)]
    assert data["sale"]["words"] == "หนึ่งร้อยเจ็ดสิบเอ็ดบาทห้าสิบสตางค์" and data["sale"]["created_by"] == "สมชาย"
    assert "cost" not in str(data)
    rows = shop.get("/api/bills/sales").json()["rows"]
    assert rows[0]["new_id"] == data["sale"]["id"] and rows[1]["new_id"] is None
    with psycopg.connect() as con:
        assert con.execute("SELECT cost FROM sale_lines ORDER BY line").fetchall() == [(D("12.3456"),), (None,)]


def test_vat_and_due_date_follow_the_customer(shop):
    day = TODAY.replace(day=1)
    bill = sell(shop, "C1", includes_vat=True, rate="50", bill_date=str(day), lines=[line(qty="1", discounts=[])])["bills"][0]
    assert (bill["beforetax"], bill["tax"], bill["aftertax"]) == ("93.46", "6.54", "100.00")  # the typed rate is ignored
    assert bill["duedate"] == str(due_date(day, 120, 25))
    assert "VAT" in sell(shop, "C1", 400, series="BN")
    assert "VAT" in sell(shop, "C2", 400, includes_vat=True)
    assert sell(shop, "C2", rate="-5", lines=[line(qty="1", discounts=[])])["bills"][0]["aftertax"] == "95.00"
    assert sell(shop, "C1", cash=True)["bills"][0]["duedate"] == str(TODAY)


def test_bv_numbers_count_working_days(shop):
    yesterday = TODAY - timedelta(days=1)
    if yesterday.year != TODAY.year:
        pytest.skip("the two days are in different years")
    assert number(sell(shop, "C1", bill_date=str(yesterday))) == f"BV{YEAR}0001-01"
    assert number(sell(shop, "C1")) == f"BV{YEAR}0002-01"
    assert number(sell(shop, "C1")) == f"BV{YEAR}0002-02"
    assert number(sell(shop, "C1", bill_date=str(yesterday))) == f"BV{YEAR}0001-02"


def test_numbers_continue_from_kacc(shop):
    with pool.connection() as con:
        con.execute("""INSERT INTO kacc9.simas (billno, billdate) VALUES
            ('BN67000041', '2024-05-01'), ('BN67000042', '2024-05-02'), ('BN67000043.', '2024-05-02'), ('BNR0000026', '2024-05-02'),
            ('CV6700007', '2024-05-02'), ('PBN6700099', '2024-05-02'), ('BV670096-01', '2024-05-02'), ('BV670096-02', '2024-05-02')""")
        got = [take_number(con, s, date(2024, 5, d)) for s, d in
               [("BN", 3), ("CBN", 3), ("PBN", 3), ("CV", 3), ("BNR", 3), ("BV", 2), ("BV", 3)]]
        assert got == ["BN67000043", "CBN67000001", "PBN6700100", "CV6700008", "BNR0000027", "BV670096-03", "BV670097-01"]
        assert take_number(con, "BN", date(2025, 1, 1)) == "BN68000001"  # a new year starts again
        con.rollback()


def test_the_same_form_twice_is_one_bill(shop):
    key = str(uuid4())
    first, second = sell(shop, request_key=key), sell(shop, request_key=key)
    assert first["sale"]["id"] == second["sale"]["id"]
    assert number(sell(shop)) == f"BN{YEAR}000002"


def test_a_refused_bill_takes_no_number(shop):
    for wrong in ({"bill_date": str(TODAY + timedelta(days=1))}, {"bill_date": "2020-01-01"}, {"deduct": "999"},
                  {"due_date": "2020-01-01"}, {"lines": [line(product_id=999999)]}):
        sell(shop, status=400, **wrong)
    sell(shop, status=422, lines=[line(discounts=["1"] * 5)])
    sell(shop, status=422, lines=[])
    assert number(sell(shop)) == f"BN{YEAR}000001"


def test_cancel_keeps_the_number(shop):
    data = sell(shop)
    url = f"/api/sales/{data['sale']['id']}/cancel"
    assert shop.post(url, json={"reason": " "}).status_code == 422
    assert shop.post(url, json={"reason": "พิมพ์ผิด"}).status_code == 204
    assert shop.post(url, json={"reason": "อีกครั้ง"}).status_code == 409
    again = shop.get(f"/api/sales/{data['sale']['id']}").json()
    assert again["bills"][0]["canceled"] is True and again["sale"]["cancel_reason"] == "พิมพ์ผิด"
    assert number(sell(shop)) == f"BN{YEAR}000002"


def test_return(shop):
    original = sell(shop, "C1", includes_vat=True, series="CV", lines=[line(qty="4", discounts=[])])
    no = number(original)
    assert "เหตุผล" in sell(shop, "C1", 400, original_no=no)
    data = give_back(shop, no, "C1", lines=[line(qty="1", discounts=[])])
    bill = data["bills"][0]
    assert (number(data), bill["beforetax"], bill["tax"], bill["aftertax"]) == ("BVR0000001", "-93.46", "-6.54", "-100.00")
    assert (bill["po"], bill["duedate"], bill["deduct"], data["sale"]["original_total"]) == (no, str(TODAY), "373.83", "400.00")
    assert data["sale"]["correct_value"] == "280.37"
    assert data["lines"][0]["qty"] == "-1"
    assert "เกิน" in give_back(shop, no, "C1", 400, lines=[line(qty="4", discounts=[])])  # 1 of the 4 is already back
    give_back(shop, no, "C1", lines=[line(qty="3", discounts=[])])
    assert "ใบลดหนี้" in shop.post(f"/api/sales/{original['sale']['id']}/cancel", json={"reason": "x"}).json()["detail"]
    assert "ไม่พบ" in give_back(shop, no, "C2", 400)  # someone else's bill


def test_return_from_a_kacc_bill(shop):
    draft = shop.get("/api/sales/draft", params={"no": "BN1"}).json()
    assert draft["customer"]["code"] == "C1" and draft["lines"][0]["product_id"] == shop.p["P1"]
    assert draft["lines"][0]["discounts"] == ["30", "5"]
    assert shop.get("/api/sales/draft", params={"no": "BN3"}).status_code == 400  # a number KAcc used twice
    assert shop.get("/api/sales/draft", params={"no": "?"}).status_code == 404
    data = give_back(shop, "BN1", "C1", lines=[line(qty="1", price="0.1", discounts=[])])
    assert number(data) == "BNR0000001" and data["bills"][0]["jourmode"] == "2"  # as the original, though C1 is a VAT customer now


def test_proposed_price(shop):
    price = lambda customer, code, **p: shop.get("/api/sales/price", params={"customer_id": shop.c[customer], "product_id": shop.p[code]} | p).json()
    old = price("C1", "P1")
    assert (old["source"], old["price"], old["discounts"], old["number"]) == ("party", "20", ["30", "5"], "BN3")
    assert price("C2", "P1")["source"] == "anyone"
    assert price("C1", "P1", includes_vat=True) | {} == {"price": "1000", "discounts": [], "source": "list"}
    sell(shop, "C2", lines=[line(product_id=shop.p["P1"], price="55", discounts=["7"])])
    assert price("C2", "P1")["price"] == "55" and price("C2", "P1")["source"] == "party"
    assert price("C1", "P1")["price"] == "20"  # a customer's own price comes before a newer one for someone else


def test_defaults_come_from_the_last_bill(shop):
    data = shop.get(f"/api/sales/customers/{shop.c['C1']}").json()
    assert (data["choices"], data["series"], data["salesperson"], data["customer"]["cutoff_day"]) == (["BV", "CV"], "BV", "นก", 25)
    sell(shop, "C1", series="CV", includes_vat=True, salesperson="แดง")
    data = shop.get(f"/api/sales/customers/{shop.c['C1']}").json()
    assert (data["series"], data["includes_vat"], data["salesperson"]) == ("CV", True, "แดง")
    assert shop.get("/api/sales/salespeople").json() == ["แดง"]  # KAcc's bills are more than a year older


def test_preview_equals_the_saved_bill(shop):
    body = {"customer_id": shop.c["C1"], "bill_date": str(TODAY), "lines": [line(price="33.33"), line(price="0.07")], "deduct": "1"}
    seen = shop.post("/api/sales/calculate", json=body).json()
    saved = sell(shop, "C1", lines=body["lines"], deduct="1")
    bill = saved["bills"][0]
    assert [seen[k] for k in ("before_tax", "tax", "total", "due_date")] == [bill[k] for k in ("beforetax", "tax", "aftertax", "duedate")]
    assert seen["amounts"] == [x["amount"] for x in saved["lines"]]


def test_roles_and_sales_counter(shop, as_role):
    data = sell(shop)
    as_role("sales")
    sell(shop)
    found = shop.get("/api/sales/products", params={"q": "ผ้าเบรก vios"}).json()
    assert [p["code"] for p in found] == ["P1"] and found[0]["detail"] == "ผ้าเบรก VIOS NOK" and "cost" not in found[0]
    as_role("readonly")
    sell(shop, status=403)
    assert shop.get(f"/api/sales/{data['sale']['id']}").status_code == 200
    assert shop.get("/api/sales/products").status_code == 403
    assert shop.post(f"/api/sales/{data['sale']['id']}/cancel", json={"reason": "x"}).status_code == 403
    shop.cookies.clear()
    assert shop.get(f"/api/sales/{data['sale']['id']}").status_code == 401


def test_load_masters_stops_after_the_switch_over(shop, monkeypatch):
    monkeypatch.setattr(load_masters, "TRIAL", False)
    with pytest.raises(SystemExit, match="switch-over"):
        load_masters.load(overwrite=True)
