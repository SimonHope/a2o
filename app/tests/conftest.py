"""Tests run on their own database, kacc_test, built from made-up bills. The real data is never touched."""
import os
import sqlite3

os.environ["PGDATABASE"] = "kacc_test"
os.environ["COOKIE_SECURE"] = "0"

import psycopg
import pytest
from fastapi.testclient import TestClient

HEAD = """ID INTEGER, JOURMODE TEXT, JOURTYPE TEXT, BILLTYPE TEXT, BILLDATE TEXT, BILLNO TEXT, TAXIC TEXT, DEDUCT REAL,
    BEFORETAX REAL, VAT INTEGER, TAX REAL, AFTERTAX REAL, ACCTNO TEXT, ACCTNAME TEXT, ADDR1 TEXT, ADDR2 TEXT, PO TEXT,
    SALE TEXT, TERM INTEGER, DUEDATE TEXT, REMARKS TEXT, CANCELED TEXT, CASHED TEXT, RE TEXT, NOTENO TEXT, JOURDATE TEXT"""
NOTE = """ID INTEGER, JOURMODE TEXT, JOURTYPE TEXT, NOTEDATE TEXT, NOTENO TEXT, ACCTNO TEXT, ACCTNAME TEXT, ADDR1 TEXT, ADDR2 TEXT,
    BILLCNT INTEGER, BILLAMT REAL, CANCELED TEXT"""
LINE = """ID INTEGER, JOURTYPE TEXT, BILLDATE TEXT, BILLNO TEXT, LINE INTEGER, BCODE TEXT, DETAIL TEXT, QTY REAL, UI TEXT,
    PRICE REAL, XPRICE REAL, DISCNT1 REAL, DISCNT2 REAL, DISCNT3 REAL, DISCNT4 REAL, DISCNT5 REAL, AMOUNT REAL,
    ACCTNO TEXT, CANCELED TEXT, MCODE TEXT, TAXIC TEXT, JOURMODE TEXT"""

PRODUCT = """ID INTEGER, BCODE TEXT, DESCR TEXT, MCODE TEXT, XCODE TEXT, ACODE TEXT, MODEL TEXT, BRAND TEXT, VENDOR TEXT,
    UI1 TEXT, MAIN INTEGER, COSTSET1 REAL, DISCNT1 REAL, DISCNT2 REAL, DISCNT3 REAL, DISCNT4 REAL, DISCNT5 REAL,
    COSTNET REAL, REMARKS TEXT, CANCELED TEXT, DATEUPDATE TEXT, QTYOH1 REAL, QTYOH2 REAL"""
PARTY = """ID INTEGER, JOURMODE TEXT, ACCTNO TEXT, ACCTNAME TEXT, ADDR1 TEXT, ADDR2 TEXT, PHONE TEXT, MOBILE TEXT,
    FAX TEXT, CONTACT TEXT, EMAIL TEXT, TERM INTEGER, REMARKS TEXT, CANCELED TEXT"""


def product(i, code, name, part_no=None, price=0.0, cost=0.0, day="2025-01-01", main=12):
    return (i, code, name, part_no, None, "ผบ", "VIOS ", "NOK", None, "ชุด", main, price, 30.0, 5.0, None, 0.0, 0.0, cost, None, "N", day, 5.0, 10.0)


def party(i, code, name, mode="2", term=None):
    return (i, mode, code, name, "99/9", None, "02-000", None, None, None, None, term, None, "N")


def head(i, no, day, total, acct="C1", name="ร้านทดสอบ", mode="2", canceled="N", re=None, note=None, jour=None):
    return (i, mode, "SJ", "1", day, no, "N", 0.0, total, 0, 0.0, total, acct, name, None, None, None, "นก", 30, None, None, canceled, "N", re, note, jour or day)


def line(i, no, day, n, amount, acct="C1"):
    return (i, "SJ", day, no, n, f"P{n}", "อะไหล่ทดสอบ", 1.0, "ชิ้น", amount, 1.23, 30.0, 5.0, 0.0, None, None, amount, acct, "N", "04465", "N", "2")


@pytest.fixture(scope="session")
def sqlite_file(tmp_path_factory):
    path = tmp_path_factory.mktemp("kacc") / "test.sqlite"
    con = sqlite3.connect(path)
    for t, cols in {
        "SIMAS": HEAD, "PIMAS": HEAD, "SIDET": LINE, "PIDET": LINE,
        "ICMAS": PRODUCT, "ICMAIN": "ID INTEGER, MAIN INTEGER, NAME TEXT", "ARMAS": PARTY, "APMAS": PARTY, "RVMAS": NOTE,
        "USERS": "ID INTEGER, PASSWORDHASHHEXA TEXT",
    }.items():
        con.execute(f"CREATE TABLE {t} ({cols})")

    def add(table, rows):
        con.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(rows[0]))})", rows)

    add("SIMAS", [
        # 0.1 + 0.2 is the kind of float noise KAcc has
        head(1, "BN1", "2025-01-10", 0.1 + 0.2), head(2, "BN2", "2025-01-11", 1234.5, "C2", "ลูกค้า 100%", canceled="Y"),
        head(3, "BN3", "2025-01-12", 10.0, note="IV6801001"), head(4, "BN3", "2025-01-13", 20.0, re="ตัด25"),
        *[head(100 + i, f"X{i:03}", "2024-06-01", 1.0, "C9", "Many Co") for i in range(60)],
    ])
    add("SIDET", [line(1, "BN1", "2025-01-10", 1, 0.1), line(2, "BN1", "2025-01-10", 2, 0.2),
                  line(3, "BN3", "2025-01-12", 1, 10.0), line(4, "BN3", "2025-01-13", 1, 20.0)])
    add("PIMAS", [head(1, "7/1", "2025-02-01", 5.0, "S1"), head(2, "7/1", "2025-02-01", 9.0, "S2"), head(3, "8", "2026-09-01", 1.0, None)])
    add("PIDET", [line(1, "7/1", "2025-02-01", 1, 5.0, "S1"), line(2, "7/1", "2025-02-01", 1, 9.0, "S2"), line(3, "8", "2026-09-01", 1, 1.0, None)])
    add("RVMAS", [(1, "2", "NR", "2025-01-28", "IV6801001", "C1", "ร้านทดสอบ", None, None, 1, 10.0, "N")])
    add("ICMAIN", [(1, 12, "อะไหล่")])
    add("ICMAS", [
        product(1, "P1", " ผ้าเบรก ", "04465-0D150", 1000.0, 12.3456), product(2, "P2", None, main=0),
        product(3, "DUP", "ตัวเก่า", day="2020-01-01"), product(4, "DUP", "ตัวใหม่"),
        product(5, "12099999", "ของรวม"),
    ])
    add("ARMAS", [party(1, "C1", "ร้านทดสอบ", "1", 120), party(2, "C2", "ลูกค้า 100%")])
    add("APMAS", [party(1, "S1", "ผู้ขายทดสอบ")])
    con.commit()
    con.close()
    return str(path)


@pytest.fixture(scope="session")
def app_client(sqlite_file):
    with psycopg.connect(dbname="postgres", autocommit=True) as con:
        con.execute("DROP DATABASE IF EXISTS kacc_test WITH (FORCE)")
        con.execute("CREATE DATABASE kacc_test")
    from kacc_web.load_history import load
    from kacc_web.main import app

    load(sqlite_file)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def client(app_client):
    """Signed out, with one user `somchai` (an owner) whose password is `first-password`."""
    from kacc_web.auth import hash_password

    app_client.cookies.clear()
    with psycopg.connect() as con:
        con.execute("TRUNCATE users, audit_log, categories, products, customers, suppliers, sales CASCADE")
        con.execute("INSERT INTO users (username, display_name, role, password_hash) VALUES ('somchai', 'สมชาย', 'owner', %s)",
                    (hash_password("first-password"),))
    return app_client


@pytest.fixture
def signed_in(client):
    with psycopg.connect() as con:
        con.execute("UPDATE users SET must_change_password = false")
    assert client.post("/api/login", json={"username": "Somchai ", "password": "first-password"}).status_code == 200
    return client


@pytest.fixture
def as_role(signed_in):
    def switch(role):
        with psycopg.connect() as con:
            con.execute("UPDATE users SET role = %s WHERE username = 'somchai'", (role,))
        return signed_in

    return switch
