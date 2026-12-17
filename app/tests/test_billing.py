from datetime import date, timedelta
from uuid import uuid4

import psycopg
import pytest

from kacc_web.billing import next_numbers
from kacc_web.db import pool
from test_sales import TODAY, YEAR, give_back, line, sell, shop  # noqa: F401  (shop is a fixture)

THIS = TODAY.replace(day=1)
LAST = (THIS - timedelta(days=1)).replace(day=1)
LAST_DAY = THIS - timedelta(days=1)
IV = f"IV{(LAST.year + 543) % 100:02}{LAST.month:02}"


@pytest.fixture
def billed(shop):  # noqa: F811
    """C2 (no VAT) bills to the month-end, so last month's round is closed."""
    with psycopg.connect() as con:
        con.execute("UPDATE customers SET cutoff_day = 0, term_days = 30")
    return shop


def bill(client, customer="C2", day=LAST_DAY, price="100", **fields):
    data = sell(client, customer, bill_date=str(day), lines=[line(qty="1", price=price, discounts=[])], **fields)
    return data["bills"][0]["billno"], data["sale"]["id"]


def run(client, *notes, status=201, round=LAST, note_date=TODAY, key=None):
    notes = [{"customer_id": client.c[c], "vat": c == "C1"} | ({"bills": b} if b else {}) for c, b in notes]
    r = client.post("/api/billing", json={"run": key or str(uuid4()), "round": str(round), "note_date": str(note_date), "notes": notes})
    assert r.status_code == status, r.text
    return client.get(f"/api/billing/run/{r.json()['run']}").json() if status == 201 else r.json()["detail"]


def waiting(client, round=LAST):
    return {r["code"]: r for r in client.get(f"/api/billing/pending?round={round}").json() if r["bills"]}


def test_one_note_has_the_whole_round(billed):
    first, second = bill(billed)[0], bill(billed, price="50.25")[0]
    bill(billed, cash=True)
    this_month = bill(billed, day=TODAY)[0]
    row = waiting(billed)["C2"]
    assert (row["bills"], row["total"], row["closed"], row["regular"]) == (2, "150.25", True, False)
    assert waiting(billed, THIS)["C2"]["closed"] is False
    [note] = run(billed, ("C2", None))
    assert (note["number"], note["total"], note["words"]) == (IV + "001", "150.25", "หนึ่งร้อยห้าสิบบาทยี่สิบห้าสตางค์")
    assert [x["number"] for x in note["lines"]] == [first, second] and this_month not in str(note)
    assert "C2" not in waiting(billed)
    assert "ไม่มีบิลที่รอวางบิล" in run(billed, ("C2", None), status=409)
    late = bill(billed)[0]  # entered after the note was made: it gets a note of its own
    assert waiting(billed)["C2"]["regular"] is True
    assert [r["waiting"] for r in billed.get("/api/billing/rounds").json() if r["round"] == str(LAST)] == [1]
    [again] = run(billed, ("C2", None))
    assert (again["number"], [x["number"] for x in again["lines"]]) == (IV + "002", [late])


def test_both_books_in_one_run_and_a_double_click(billed):
    bill(billed), bill(billed, "C1")
    key = str(uuid4())
    notes = run(billed, ("C1", None), ("C2", None), key=key)
    assert [(n["number"], n["total"], n["in_run"]) for n in notes] == [(f"00{YEAR}0001", "107.00", 2), (IV + "001", "100.00", 2)]
    assert [n["id"] for n in run(billed, ("C1", None), ("C2", None), key=key)] == [n["id"] for n in notes]
    assert "ซ้ำ" in run(billed, ("C2", None), ("C2", None), status=400)


def test_picking_bills_and_returns(billed):
    keep, leave = bill(billed)[0], bill(billed)[0]
    give_back(billed, keep, bill_date=str(LAST_DAY), lines=[line(qty="1", price="30", discounts=[])])
    bills = billed.get(f"/api/billing/bills?customer_id={billed.c['C2']}&vat=false&round={LAST}").json()["bills"]
    assert [(b["is_return"], b["total"], b["due_date"] is None) for b in bills] == [(False, "100.00", False), (False, "100.00", False), (True, "-30.00", True)]
    returned = bills[2]["number"]
    assert "ไม่เกิน 0" in run(billed, ("C2", [returned]), status=400)
    [note] = run(billed, ("C2", [keep, returned]))
    assert note["total"] == "70.00" and waiting(billed)["C2"]["bills"] == 1
    assert "ถูกวางบิล" in run(billed, ("C2", [keep, leave]), status=409)
    # What was left out can go on the next round's note.
    now = bill(billed, day=TODAY)[0]
    [later] = run(billed, ("C2", [leave, now]), round=THIS)
    assert [x["number"] for x in later["lines"]] == [leave, now]


def test_cancel_frees_the_bills(billed):
    number, sale_id = bill(billed)
    [note] = run(billed, ("C2", None))
    assert billed.get(f"/api/sales/{sale_id}").json()["notes"] == [{"id": note["id"], "number": note["number"]}]
    assert note["number"] in billed.post(f"/api/sales/{sale_id}/cancel", json={"reason": "x"}).json()["detail"]
    url = f"/api/billing/{note['id']}/cancel"
    assert billed.post(url, json={"reason": ""}).status_code == 422
    assert billed.post(url, json={"reason": "ผิดรอบ"}).status_code == 204
    assert billed.post(url, json={"reason": "x"}).status_code == 409
    assert billed.get(f"/api/billing/{note['id']}").json()["cancel_reason"] == "ผิดรอบ"
    assert waiting(billed)["C2"]["bills"] == 1
    assert run(billed, ("C2", None))[0]["number"] == IV + "002"  # a canceled note keeps its number
    with psycopg.connect() as con:
        assert con.execute("SELECT array_agg(action ORDER BY id) FROM audit_log WHERE entity = 'billing'").fetchone()[0] == ["create", "cancel", "create"]


def test_dates(billed):
    bill(billed)
    assert "วันที่วางบิลต้องไม่ก่อน" in run(billed, ("C2", None), note_date=LAST_DAY - timedelta(days=1), status=400)
    assert "62 วัน" in run(billed, ("C2", None), note_date=TODAY - timedelta(days=63), status=400)
    assert "31 วัน" in run(billed, ("C2", None), note_date=TODAY + timedelta(days=32), status=400)
    assert "รอบวางบิล" in run(billed, ("C2", None), round=LAST_DAY, status=400)


def test_kacc_bills_and_notes(billed):
    """BN3 of 12 January is on a KAcc note, the other two of C1 aren't. They go on from KAcc's numbers."""
    january = date(2025, 1, 1)
    rows = billed.get(f"/api/billing/pending?round={january}").json()
    assert [(r["code"], r["vat"], r["bills"], r["regular"]) for r in rows] == [("C1", False, 2, True)]
    r = billed.post("/api/billing", json={"run": str(uuid4()), "round": str(january), "note_date": str(TODAY),
                                          "notes": [{"customer_id": billed.c["C1"], "vat": False}]})
    [note] = billed.get(f"/api/billing/run/{r.json()['run']}").json()
    assert (note["number"], note["total"], [x["number"] for x in note["lines"]]) == ("IV6801002", "20.30", ["BN1", "BN3"])
    assert billed.get("/api/bills/sales/detail?no=BN1").json()["notes"] == [{"id": note["id"], "number": "IV6801002"}]
    listed = billed.get("/api/billing?q=iv6801").json()["rows"]
    assert [(x["number"], x["id"], x["bills"]) for x in listed] == [("IV6801002", note["id"], 2), ("IV6801001", None, 1)]
    found = lambda **p: [x["number"] for x in billed.get("/api/billing", params={"q": "iv6801"} | p).json()["rows"]]
    assert (found(date_to="2025-12-31"), found(date_from="2025-12-31")) == (["IV6801001"], ["IV6801002"])
    assert (found(book="vat"), len(found(book="nonvat")), found(status="canceled"), len(found(status="normal"))) == ([], 2, [], 2)
    assert found(page=2, size=1) == ["IV6801001"]
    old = billed.get("/api/billing/kacc?no=IV6801001").json()
    assert (old["total"], [x["number"] for x in old["lines"]]) == ("10", ["BN3"])
    assert billed.get("/api/billing/kacc?no=nope").status_code == 404


def test_number_takes_the_year_of_the_round_or_of_the_date(client):
    """A December round billed in January: IV keeps December, the VAT number has the new year."""
    with pool.connection() as con:
        assert next_numbers(con, False, date(2031, 12, 1), date(2032, 1, 3)) == ("IV7412", 0, 3)
        assert next_numbers(con, True, date(2031, 12, 1), date(2032, 1, 3)) == ("0075", 0, 4)


def test_roles(as_role):
    for role, view, edit in (("office", 200, 422), ("readonly", 200, 403), ("stock", 403, 403), ("sales", 403, 403)):
        client = as_role(role)
        assert (client.get("/api/billing").status_code, client.post("/api/billing", json={}).status_code) == (view, edit), role
