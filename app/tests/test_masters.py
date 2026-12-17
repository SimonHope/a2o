from decimal import Decimal

import psycopg
import pytest

from kacc_web import load_masters
from kacc_web.masters import net_cost, valid_tax_id

TAX_ID = "1234567890121"  # made up, with a correct check digit


def add(client, kind="products", **fields):
    r = client.post(f"/api/{kind}", json={"code": "N1", "name": "ของใหม่"} | fields)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def get(client, row_id, kind="products"):
    return client.get(f"/api/{kind}/{row_id}").json()


def put(client, row_id, version, kind="products", **fields):
    return client.put(f"/api/{kind}/{row_id}?version={version}", json={"code": "N1", "name": "ของใหม่"} | fields)


def codes(client, kind="products", **params):
    return [r["code"] for r in client.get(f"/api/{kind}", params=params).json()["rows"]]


def test_net_cost():
    assert net_cost(Decimal(1000), Decimal(30), Decimal(5)) == Decimal("665.00")  # chained, not 35%
    assert net_cost(Decimal("0.05"), Decimal(50)) == Decimal("0.03")  # half goes up


@pytest.mark.parametrize("digits,ok", [(TAX_ID, True), ("1234567890122", False), ("123456789012", False), ("๑234567890121", False)])
def test_tax_id(digits, ok):
    assert valid_tax_id(digits) is ok


def test_cost_follows_price_unless_typed(signed_in):
    row_id = add(signed_in, list_price="1000", discount1="30", discount2="5")
    assert get(signed_in, row_id)["record"]["cost"] == "665.00"
    price = {"discount1": "30", "discount2": "5"}
    assert put(signed_in, row_id, 1, list_price="2000", cost="665", **price).status_code == 204
    assert get(signed_in, row_id)["record"]["cost"] == "1330.00"
    put(signed_in, row_id, 2, list_price="3000", cost="900.5", **price)
    assert get(signed_in, row_id)["record"]["cost"] == "900.5"
    put(signed_in, row_id, 3, list_price="3000", cost="900.5", brand="NOK", **price)
    assert get(signed_in, row_id)["record"]["cost"] == "900.5"  # nothing about the price changed


def test_history_shows_who_changed_what(signed_in):
    row_id = add(signed_in, brand="เก่า")
    put(signed_in, row_id, 1, brand="ใหม่")
    put(signed_in, row_id, 2, brand="ใหม่")  # no change, no entry, no new version
    data = get(signed_in, row_id)
    assert data["record"]["version"] == 2
    assert [(h["by"], h["action"]) for h in data["history"]] == [("สมชาย", "update"), ("สมชาย", "create")]
    assert data["history"][0]["changes"] == {"brand": ["เก่า", "ใหม่"]}


def test_conflicts(signed_in):
    row_id = add(signed_in)
    assert signed_in.post("/api/products", json={"code": " N1 ", "name": "ซ้ำ"}).status_code == 409
    assert put(signed_in, row_id, 1, brand="A").status_code == 204
    assert put(signed_in, row_id, 1, brand="B").status_code == 409  # opened before the last save
    assert put(signed_in, row_id, 2, code="N2").status_code == 400
    assert put(signed_in, row_id, 2, category_id=999999).status_code == 400
    assert put(signed_in, 999999, 1).status_code == 404
    assert get(signed_in, row_id)["record"]["brand"] == "A"


def test_wrong_fields_are_named(signed_in):
    r = signed_in.post("/api/customers", json={"code": "", "name": "x", "tax_id": "123", "term_days": -1})
    assert r.status_code == 422 and set(r.json()["fields"]) == {"code", "tax_id", "term_days"}
    assert "13 หลัก" in r.json()["fields"]["tax_id"]
    assert signed_in.post("/api/products", json={"code": "a", "name": "x", "version": 5}).status_code == 422


def test_search(signed_in):
    add(signed_in, code="A1", name="ผ้าเบรกหน้า", part_no="04465-0D150", model="VIOS")
    add(signed_in, code="A2", name="ผ้าเบรกหลัง", model="CAMRY")
    old = add(signed_in, code="A3", name="ผ้าเบรกเก่า")
    put(signed_in, old, 1, code="A3", name="ผ้าเบรกเก่า", active=False)
    assert codes(signed_in, q="vios เบรก") == ["A1"]
    assert codes(signed_in, q="044650d150") == codes(signed_in, q="04465-0D") == ["A1"]
    assert sorted(codes(signed_in)) == ["A1", "A2"]
    assert sorted(codes(signed_in, inactive=True)) == ["A1", "A2", "A3"]


def test_filters(signed_in):
    parts = signed_in.post("/api/categories", json={"code": "1", "name": "อะไหล่"}).json()["id"]
    add(signed_in, code="A1", category_id=parts)
    add(signed_in, code="A2")
    assert codes(signed_in, category_id=parts) == ["A1"] and codes(signed_in, category_id=parts, q="a2") == []
    for code, vat in (("V", True), ("N", False)):
        assert signed_in.post("/api/customers", json={"code": code, "name": code, "vat": vat}).status_code == 201
    found = lambda book: [r["code"] for r in signed_in.get("/api/customers", params={"book": book}).json()["rows"]]
    assert (found("vat"), found("nonvat")) == (["V"], ["N"])


# What each role can do, from the rights people have in KAcc. (view, edit)
@pytest.mark.parametrize("role,products,customers,suppliers,users", [
    ("owner", (200, 201), (200, 201), (200, 201), 200),
    ("accounting", (200, 201), (200, 201), (200, 201), 403),
    ("office", (200, 201), (200, 201), (200, 201), 403),
    ("stock", (200, 201), (200, 403), (200, 201), 403),
    ("sales", (403, 403), (200, 201), (200, 201), 403),
    ("readonly", (200, 403), (200, 403), (200, 403), 403),
])
def test_roles(as_role, role, products, customers, suppliers, users):
    client = as_role(role)
    for kind, expected in {"products": products, "customers": customers, "suppliers": suppliers}.items():
        got = client.get(f"/api/{kind}").status_code, client.post(f"/api/{kind}", json={"code": "R", "name": "r"}).status_code
        assert got == expected, kind
    assert client.get("/api/users").status_code == users
    assert client.get("/api/bills/sales").status_code == 200


def test_owner_manages_users(signed_in):
    new = {"username": "Malee", "display_name": "มาลี", "role": "sales"}
    password = signed_in.post("/api/users", json=new).json()["temporary_password"]
    assert signed_in.post("/api/users", json=new).status_code == 409
    assert signed_in.post("/api/users", json=new | {"username": "x", "role": "boss"}).status_code == 422
    ids = {u["username"]: u["id"] for u in signed_in.get("/api/users").json()}
    malee, me = ids["malee"], ids["somchai"]
    assert not any("password_hash" in u for u in signed_in.get("/api/users").json())

    edit = {"display_name": "มาลี", "role": "stock", "active": True}
    assert signed_in.put(f"/api/users/{me}", json=edit).status_code == 400  # can't lock yourself out
    assert signed_in.post(f"/api/users/{me}/reset").status_code == 400
    assert signed_in.put(f"/api/users/{malee}", json=edit).status_code == 204
    second = signed_in.post(f"/api/users/{malee}/reset").json()["temporary_password"]
    assert signed_in.put(f"/api/users/{malee}", json=edit | {"active": False}).status_code == 204

    signed_in.cookies.clear()
    for p in (password, second):
        assert signed_in.post("/api/login", json={"username": "malee", "password": p}).status_code == 401
    with psycopg.connect() as con:
        log = con.execute("SELECT action, changes::text FROM audit_log WHERE entity = 'users' ORDER BY id").fetchall()
    assert [a for a, _ in log] == ["create", "update", "reset password", "update"]
    assert not any(p in text for _, text in log for p in (password, second))


def test_load_masters(signed_in):
    assert load_masters.load() == {"categories": (1, 0, 0), "products": (4, 0, 0), "customers": (2, 0, 0), "suppliers": (1, 0, 0)}
    rows = {r["code"]: r for r in signed_in.get("/api/products").json()["rows"]}
    assert set(rows) == {"P1", "P2", "DUP", "DUP-2"}  # the catch-all code is not a product
    assert rows["P1"]["name"] == "ผ้าเบรก" and rows["P1"]["cost"] == "12.3456" and rows["P1"]["category_id"]
    assert rows["P2"]["name"] == "P2" and rows["P2"]["cost"] is None and rows["P2"]["category_id"] is None
    assert rows["DUP"]["name"] == "ตัวใหม่" and rows["DUP-2"]["name"] == "ตัวเก่า"
    customer = signed_in.get("/api/customers", params={"q": "c1"}).json()["rows"][0]
    assert customer["vat"] is True and customer["term_days"] == 120
    assert all(n == (0, 0, 0) for n in load_masters.load().values())  # nothing new, nothing touched


def test_reload_protects_edits_and_keeps_tax_ids(signed_in):
    load_masters.load()
    add(signed_in, "customers", code="NEW", name="สร้างที่นี่")
    row = signed_in.get("/api/customers", params={"q": "c1"}).json()["rows"][0]
    body = {k: row[k] for k in ("code", "vat", "term_days")} | {"name": "แก้ชื่อ", "tax_id": "1-2345-67890-12-1"}
    assert signed_in.put(f"/api/customers/{row['id']}?version=1", json=body).status_code == 204
    with psycopg.connect() as con:
        con.execute("INSERT INTO suppliers (code, name, from_kacc) VALUES ('GONE', 'หายจาก KAcc', true)")
    with pytest.raises(SystemExit, match="2 records"):
        load_masters.load()
    result = load_masters.load(overwrite=True)
    assert result["customers"] == (0, 1, 0) and result["suppliers"] == (0, 0, 1)
    again = get(signed_in, row["id"], "customers")["record"]
    assert again["name"] == "ร้านทดสอบ" and again["tax_id"] == TAX_ID and again["version"] == 3
    assert "NEW" in codes(signed_in, "customers") and "GONE" not in codes(signed_in, "suppliers")
    load_masters.load()  # the edits before the last load no longer block the next one
