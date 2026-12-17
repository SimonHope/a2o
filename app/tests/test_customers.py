from test_sales import give_back, line, number, sell, shop  # noqa: F401  (a fixture)


def bought(client, customer="C2", **params):
    r = client.get(f"/api/customers/{client.c[customer]}/products", params=params)
    assert r.status_code == 200, r.text
    return r.json()["rows"]


def test_products_a_customer_bought(shop):  # noqa: F811
    """Ours and KAcc's together, returns taken off, canceled bills left out, free text grouped by its words."""
    old = {r["code"]: r for r in bought(shop, "C1")}
    assert (old["P1"]["bills"], old["P1"]["qty"], old["P1"]["amount"], old["P1"]["last_number"]) == (3, "3", "30.10", "BN3")
    assert (old["P2"]["bills"], old["P2"]["amount"]) == (1, "0.20")

    lines = [line(product_id=shop.p["P1"]), line(detail="สายไฟ", qty="3", price="10", discounts=[])]
    first = sell(shop, lines=lines)
    sell(shop, lines=[line(detail="สายไฟ ", qty="1", price="12", discounts=[])])
    give_back(shop, number(first), lines=[line(product_id=shop.p["P1"], qty="1")])
    gone = sell(shop, lines=[line(detail="ยกเลิก")])
    assert shop.post(f"/api/sales/{gone['sale']['id']}/cancel", json={"reason": "x"}).status_code == 204
    rows = {r["name"]: r for r in bought(shop)}
    assert set(rows) == {"ผ้าเบรก", "สายไฟ"}
    assert [rows["สายไฟ"][k] for k in ("product_id", "bills", "qty", "amount", "price")] == [None, 2, "4", "42.00", "12"]
    assert [rows["ผ้าเบรก"][k] for k in ("bills", "qty", "amount", "price", "discounts", "last_id")] == [
        1, "1", "85.50", "100", "10+5", first["sale"]["id"]]


def test_search_dates_and_pages(shop):  # noqa: F811
    names = lambda **p: [r["code"] for r in bought(shop, "C1", **p)]
    assert names(q="044650d150 เบรก") == ["P1"] and names(q="ไม่มี") == []
    assert names(date_to="2025-01-09") == [] and names(date_from="2025-01-11") == ["P1"]
    assert names(size=1) == ["P1"] and names(size=1, page=2) == ["P2"]
    assert shop.get("/api/customers/999999/products").status_code == 404


def test_bills_of_one_customer(shop):  # noqa: F811
    find = lambda **p: [b["billno"] for b in shop.get("/api/bills/sales", params=p).json()["rows"]]
    mine = sell(shop, "C1")
    assert find(acct="C1") == [number(mine), "BN3", "BN3", "BN1"]  # X000 to X059 belong to C9
    assert find(acct="C") == [] and find(acct="C2", q="bn1") == []


def test_no_sales_totals_for_the_counter_and_the_stock_role(shop, as_role):  # noqa: F811
    for role, sees in (("office", True), ("readonly", True), ("sales", False), ("stock", False)):
        as_role(role)
        assert all(("amount" in r) == sees for r in bought(shop, "C1")), role
