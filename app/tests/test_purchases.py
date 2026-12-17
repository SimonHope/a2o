from datetime import date, timedelta
from uuid import uuid4

import pytest

from kacc_web import load_masters

TODAY = date.today()


@pytest.fixture
def shop(signed_in):
    """S1 sends VAT bills. KAcc's last bill from it is number 7/1 with one coded line, P1 at 5 baht less 30+5%."""
    load_masters.load()
    ids = lambda kind: {r["code"]: r["id"] for r in signed_in.get(f"/api/{kind}").json()["rows"]}
    signed_in.s, signed_in.p = ids("suppliers"), ids("products")
    body = {"code": "S3", "name": "ร้านไม่มี VAT", "term_days": 30, "cutoff_day": 20}
    signed_in.s["S3"] = signed_in.post("/api/suppliers", json=body).json()["id"]
    one = signed_in.get(f"/api/suppliers/{signed_in.s['S1']}").json()["record"]
    body = {k: v for k, v in one.items() if k not in ("id", "version", "from_kacc")} | {"vat": True}
    assert signed_in.put(f"/api/suppliers/{one['id']}", params={"version": one["version"]}, json=body).status_code == 204
    return signed_in


def lump(amount):
    return [{"detail": "ของโป้ว", "qty": "1", "price": amount}]


def item(shop, code, qty, price="10", **more):
    return {"product_id": shop.p[code], "detail": code, "qty": qty, "price": price} | more


def buy(shop, supplier="S3", status=201, **fields):
    body = {"supplier_id": shop.s[supplier], "number": str(uuid4())[:8], "bill_date": str(TODAY), "request_key": str(uuid4()),
            "lines": lump("100")} | fields
    r = shop.post("/api/purchases", json=body)
    assert r.status_code == status, r.text
    return shop.get(f"/api/purchases/{r.json()['id']}").json() if status == 201 else r.json()["detail"]


def order(shop, *lines, day=TODAY, supplier="S3"):
    r = shop.post("/api/orders", json={"supplier_id": shop.s[supplier], "order_date": str(day), "request_key": str(uuid4()), "lines": lines})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def progress(shop, order_id):
    data = shop.get(f"/api/orders/{order_id}").json()
    return data["order"]["status"], [x["received"] for x in data["lines"]]


def stock(shop, code="P1"):
    data = shop.get(f"/api/products/{shop.p[code]}/stock").json()
    return data["vat"], data["nonvat"]


def test_a_lump_bill_moves_no_stock(shop):
    data = buy(shop, number="A/1", lines=lump("1234.56"))
    bill = data["bills"][0]
    assert (bill["billno"], bill["jourmode"], bill["tax"], bill["aftertax"]) == ("A/1", "2", "0.00", "1234.56")
    assert data["lines"][0]["bcode"] == "" and stock(shop) == ("5", "10")
    row = shop.get("/api/bills/purchases", params={"q": "A/1"}).json()["rows"][0]
    assert row["new_id"] == data["purchase"]["id"] and row["acctno"] == "S3"
    assert "ยอดเงิน" in buy(shop, status=400, lines=lump("0"))


def test_coded_lines_move_the_stock_of_their_book(shop):
    first = buy(shop, lines=[item(shop, "P1", "3"), {"detail": "ค่าขนส่ง", "qty": "1", "price": "50"}])
    buy(shop, "S1", lines=[item(shop, "P1", "2")])
    assert stock(shop) == ("7", "13")
    back = buy(shop, is_return=True, lines=[item(shop, "P1", "1")])
    assert (back["bills"][0]["aftertax"], back["lines"][0]["qty"], stock(shop)) == ("-10.00", "-1", ("7", "12"))
    url = f"/api/purchases/{first['purchase']['id']}/cancel"
    assert shop.post(url, json={"reason": "ลงผิด"}).status_code == 204
    assert shop.post(url, json={"reason": "ลงผิด"}).status_code == 409
    assert stock(shop) == ("7", "9")
    row = next(r for r in shop.get("/api/products", params={"q": "P1"}).json()["rows"] if r["code"] == "P1")
    assert (row["stock_vat"], row["stock_nonvat"]) == ("7", "9")


def test_selling_lowers_the_stock(shop):
    customer = {r["code"]: r["id"] for r in shop.get("/api/customers").json()["rows"]}["C2"]
    sale = {"customer_id": customer, "series": "BN", "bill_date": str(TODAY), "request_key": str(uuid4()), "lines": [item(shop, "P1", "12")]}
    assert shop.post("/api/sales", json=sale).status_code == 201
    assert stock(shop) == ("5", "-2")  # KAcc lets stock go negative too


def test_vat(shop):
    def totals(**fields):
        bill = buy(shop, "S1", **fields)["bills"][0]
        return bill["beforetax"], bill["tax"], bill["aftertax"], bill["jourmode"]

    assert totals() == ("100.00", "7.00", "107.00", "0")
    assert totals(includes_vat=True) == ("93.46", "6.54", "100.00", "0")
    assert totals(includes_vat=True, no_vat=True) == ("100.00", "0.00", "100.00", "0")
    assert totals(deduct="10") == ("90.00", "6.30", "96.30", "0")


def test_due_date(shop):
    day = (TODAY.replace(day=1) - timedelta(days=1)).replace(day=20)  # the cut-off day of last month
    assert buy(shop, bill_date=str(day))["bills"][0]["duedate"] > str(TODAY.replace(day=28))
    assert buy(shop, cash=True)["bills"][0]["duedate"] == str(TODAY)
    assert "180" in buy(shop, status=400, bill_date=str(TODAY + timedelta(days=1)))
    assert "180" in buy(shop, status=400, bill_date=str(TODAY - timedelta(days=200)))


def test_a_number_used_before_has_to_be_confirmed(shop):
    assert "7/1" in buy(shop, "S1", 409, number="7/1")  # from KAcc
    buy(shop, "S1", number="7/1", confirm_duplicate=True)
    data = buy(shop, number="7/1")  # another supplier's number is no duplicate
    assert "100.00" in buy(shop, status=409, number="7/1")
    buy(shop, number="7/1", is_return=True)
    shop.post(f"/api/purchases/{data['purchase']['id']}/cancel", json={"reason": "ลงผิด"})
    again = shop.get("/api/purchases/draft", params={"id": data["purchase"]["id"]}).json()
    assert again["canceled"] is True and again["lump"] is True
    buy(shop, number="7/1")


def test_the_same_form_twice_is_one_bill(shop):
    key = str(uuid4())
    assert buy(shop, request_key=key)["purchase"]["id"] == buy(shop, request_key=key)["purchase"]["id"]


def test_defaults_and_price_come_from_the_last_bill(shop):
    defaults = lambda s: shop.get(f"/api/purchases/suppliers/{shop.s[s]}").json()
    assert defaults("S1")["lump"] is False  # KAcc's 7/1 has a coded line
    buy(shop, "S1", includes_vat=True, lines=lump("5"))
    assert (defaults("S1")["lump"], defaults("S1")["detail"], defaults("S1")["includes_vat"]) == (True, "ของโป้ว", True)
    price = lambda s, code, **p: shop.get("/api/purchases/price", params={"supplier_id": shop.s[s], "product_id": shop.p[code]} | p).json()
    old = price("S1", "P1")
    assert (old["source"], old["price"], old["discounts"], old["number"]) == ("party", "5", ["30", "5"], "7/1")
    assert price("S3", "P1")["source"] == "anyone"
    assert price("S1", "P1", includes_vat=True)["discounts"] == ["30", "5"] and price("S1", "P1", includes_vat=True)["price"] == "1000"


def test_copy_a_kacc_bill(shop):
    data = shop.get("/api/purchases/draft", params={"no": "7/1", "acct": "S1"}).json()
    assert data["supplier"]["code"] == "S1" and data["lump"] is False and data["lines"][0]["product_id"] == shop.p["P1"]
    assert shop.get("/api/purchases/draft", params={"no": "7/1", "acct": "?"}).status_code == 404


def test_deliveries_fill_the_oldest_order_first(shop):
    first = order(shop, item(shop, "P1", "5"), item(shop, "P2", "1"), day=TODAY - timedelta(days=9))
    second = order(shop, item(shop, "P1", "4", "12", discounts=["5"]))
    number = shop.get(f"/api/orders/{second}").json()["order"]["number"]
    assert number == f"PO{TODAY.year + 543}0002" or TODAY.timetuple().tm_yday < 10
    assert progress(shop, first) == ("waiting", ["0", "0"])
    copy = shop.get("/api/orders/draft", params={"id": first}).json()
    assert copy["supplier"]["code"] == "S3" and [x["qty"] for x in copy["lines"]] == ["5", "1"]
    data = buy(shop, lines=[item(shop, "P1", "7")])
    assert (progress(shop, first), progress(shop, second)) == (("partial", ["5", "0"]), ("partial", ["2"]))
    assert len(data["purchase"]["orders"]) == 2
    asked = shop.get("/api/purchases/price", params={"supplier_id": shop.s["S3"], "product_id": shop.p["P1"]}).json()
    assert (asked["on_order"], asked["orders"], asked["source"]) == ("2", number, "order")
    assert (asked["price"], asked["discounts"]) == ("12", ["5"])
    buy(shop, "S1", lines=[item(shop, "P1", "9")])  # someone else's delivery doesn't count
    buy(shop, lines=[item(shop, "P1", "99"), item(shop, "P2", "1")])  # neither does more than was ordered
    assert (progress(shop, first), progress(shop, second)) == (("done", ["5", "1"]), ("done", ["4"]))
    shop.post(f"/api/purchases/{data['purchase']['id']}/cancel", json={"reason": "ลงผิด"})
    assert progress(shop, first) == ("partial", ["0", "1"])


def test_close_an_order(shop):
    one = order(shop, item(shop, "P1", "5"))
    found = lambda **p: shop.get("/api/orders", params=p).json()["total"]
    assert (found(status="open"), found(status="waiting"), found(status="closed"), found(date_to="2020-01-01")) == (1, 1, 0, 0)
    assert shop.post(f"/api/orders/{one}/close", json={"reason": "ของขาด"}).status_code == 204
    assert shop.post(f"/api/orders/{one}/close", json={"reason": "ของขาด"}).status_code == 409
    assert (found(status="open"), found(status="closed")) == (0, 1)
    buy(shop, lines=[item(shop, "P1", "5")])
    assert progress(shop, one) == ("closed", ["0"])


def test_count_the_shelf(shop):
    buy(shop, lines=[item(shop, "P1", "3")])
    url = f"/api/products/{shop.p['P1']}/count"
    assert shop.post(url, json={"vat": False, "counted": "4", "reason": " "}).status_code == 422
    assert shop.post(url, json={"vat": False, "counted": "4", "reason": "นับสิ้นปี"}).json()["before"] == "13"
    assert stock(shop) == ("5", "4")
    card = shop.get(f"/api/products/{shop.p['P1']}/stock").json()
    assert [(m["kind"], m["vat"], m["qty"], m["balance"]) for m in card["moves"][:3]] == [
        ("count", False, "-9", "4"), ("purchase", False, "3", "13"), ("purchase", False, "1", "10")]
    second = shop.get(f"/api/products/{shop.p['P1']}/stock", params={"page": 2, "size": 1}).json()
    assert second["moves"] == card["moves"][1:2] and second["total"] == len(card["moves"])
    assert card["last_purchase"]["cost"] == "10.0000"
    assert load_masters.load(overwrite=True) and stock(shop) == ("5", "4")


def test_roles(shop, as_role):
    data = buy(shop)
    as_role("sales")
    buy(shop)
    assert shop.get(f"/api/products/{shop.p['P1']}/stock").status_code == 403
    as_role("readonly")
    buy(shop, status=403)
    assert shop.get(f"/api/purchases/{data['purchase']['id']}").status_code == 200
    assert shop.get(f"/api/products/{shop.p['P1']}/stock").status_code == 200
    assert shop.post(f"/api/products/{shop.p['P1']}/count", json={"vat": True, "counted": "1", "reason": "x"}).status_code == 403
    assert shop.post("/api/orders", json={}).status_code == 403
