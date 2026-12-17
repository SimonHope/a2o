import sqlite3
from decimal import Decimal

import psycopg
import pytest

from kacc_web import load_history


def search(client, kind="sales", **params):
    r = client.get(f"/api/bills/{kind}", params=params)
    assert r.status_code == 200
    return r.json()


def numbers(result):
    return [r["billno"] for r in result["rows"]]


def test_search(signed_in):
    assert numbers(search(signed_in, date_from="2025-01-01")) == ["BN3", "BN3", "BN2", "BN1"]
    assert numbers(search(signed_in, q="bn1")) == ["BN1"]
    assert numbers(search(signed_in, q="c2")) == ["BN2"]
    assert numbers(search(signed_in, q="ทดสอบ", date_to="2025-01-11")) == ["BN1"]
    assert numbers(search(signed_in, q="%")) == ["BN2"]  # a plain character, not a wildcard
    assert search(signed_in, q="ไม่มี")["total"] == 0
    assert search(signed_in)["rows"][2]["canceled"] is True


def test_paging(signed_in):
    first, second = (search(signed_in, q="many", page=p) for p in (1, 2))
    assert first["total"] == 60 and len(first["rows"]) == 50 and len(second["rows"]) == 10
    assert not set(numbers(first)) & set(numbers(second))
    assert numbers(search(signed_in, q="many", page=2, size=25)) == numbers(first)[25:]
    assert signed_in.get("/api/bills/sales", params={"size": 501}).status_code == 422


def test_filters(signed_in):
    with psycopg.connect() as con:
        con.execute("UPDATE kacc9.simas SET jourmode = CASE billno WHEN 'BN1' THEN '0' END WHERE billno IN ('BN1', 'BN2')")
        con.execute("UPDATE kacc9.simas SET billtype = '2' WHERE id = 3")
    try:
        found = lambda **p: numbers(search(signed_in, date_from="2025-01-01", **p))
        assert (found(book="vat"), found(book="nonvat")) == (["BN2", "BN1"], ["BN3", "BN3"])  # shown as VAT unless it is 2
        assert (found(status="normal"), found(status="return"), found(status="canceled")) == (["BN3", "BN1"], ["BN3"], ["BN2"])
        assert found(book="vat", status="normal", q="bn") == ["BN1"]
    finally:
        with psycopg.connect() as con:
            con.execute("UPDATE kacc9.simas SET jourmode = '2', billtype = '1' WHERE billno LIKE 'BN%'")


def test_as_of_ignores_mistyped_purchase_dates(signed_in):
    assert search(signed_in, "purchases")["as_of"] == "2025-01-13"


def test_money_is_exact_text_and_cost_is_not_sent(signed_in):
    bill = signed_in.get("/api/bills/sales/detail", params={"no": "BN1"}).json()
    assert bill["bills"][0]["aftertax"] == "0.30000000000000004"
    assert [(i["line"], i["amount"], i["discnt1"]) for i in bill["lines"]] == [(1, "0.1", "30"), (2, "0.2", "30")]
    assert "xprice" not in bill["lines"][0]


def test_purchase_numbers_repeat_across_suppliers(signed_in):
    get = lambda **p: signed_in.get("/api/bills/purchases/detail", params=p)
    bill = get(no="7/1", acct="S2").json()
    assert len(bill["bills"]) == 1 and [i["amount"] for i in bill["lines"]] == ["9"]
    assert get(no="7/1").status_code == 404
    assert get(no="8").json()["bills"][0]["acctno"] is None


def test_number_used_twice_returns_both_bills(signed_in):
    bill = signed_in.get("/api/bills/sales/detail", params={"no": "BN3"}).json()
    assert len(bill["bills"]) == 2 and len(bill["lines"]) == 2


def test_api_is_not_cached_and_unknown_api_is_404(signed_in):
    assert signed_in.get("/api/bills/sales").headers["cache-control"] == "no-store"
    assert signed_in.get("/api/nothing").status_code == 404


def test_load_copies_exact_values_but_no_kacc_users(app_client):
    with psycopg.connect() as con:
        tables = {r[0] for r in con.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'kacc9'")}
        assert tables == {t.lower() for t in load_history.TABLES}
        assert con.execute("SELECT costnet FROM kacc9.icmas WHERE id = 1").fetchone() == (Decimal("12.3456"),)


def test_reloading_keeps_accounts(signed_in, sqlite_file):
    load_history.load(sqlite_file)
    assert signed_in.get("/api/me").status_code == 200


def test_failed_load_keeps_the_old_data(app_client, sqlite_file, tmp_path, monkeypatch):
    broken = tmp_path / "broken.sqlite"
    with sqlite3.connect(sqlite_file) as a, sqlite3.connect(broken) as b:
        a.backup(b)
        b.execute("DELETE FROM SIMAS")
    # A column that rounds what it is given is the kind of loss the check is there to catch.
    real = load_history.pg_type
    monkeypatch.setattr(load_history, "pg_type", lambda n, t: "numeric(20,2)" if n == "COSTNET" else real(n, t))
    with pytest.raises(SystemExit, match="COSTNET"):
        load_history.load(str(broken))
    with psycopg.connect() as con:
        assert con.execute("SELECT count(*) FROM kacc9.simas").fetchone() == (64,)
