import psycopg
import pytest

from kacc_web import users

LOGIN = {"username": "somchai", "password": "first-password"}


@pytest.mark.parametrize("url", ["/api/me", "/api/bills/sales", "/api/bills/purchases", "/api/bills/sales/detail?no=BN1", "/api/products", "/api/users"])
def test_signed_out_sees_nothing(client, url):
    assert client.get(url).status_code == 401


def test_temporary_password_must_be_changed_first(client):
    r = client.post("/api/login", json=LOGIN)
    assert r.json()["must_change_password"] and "password_hash" not in r.json()
    assert "HttpOnly" in r.headers["set-cookie"] and "SameSite=strict" in r.headers["set-cookie"]
    assert client.get("/api/bills/sales").status_code == 403

    change = lambda **body: client.post("/api/password", json=body).status_code
    assert change(current="wrong", new="second-password") == 400
    assert change(current="first-password", new="short") == 400
    assert change(current="first-password", new="first-password") == 400
    assert change(current="first-password", new="second-password") == 204
    assert client.get("/api/bills/sales").status_code == 200
    assert client.post("/api/login", json=LOGIN).status_code == 401


def test_changing_password_signs_out_other_devices(signed_in):
    other = dict(signed_in.cookies)
    signed_in.cookies.clear()
    signed_in.post("/api/login", json=LOGIN)
    signed_in.post("/api/password", json={"current": "first-password", "new": "second-password"})
    assert signed_in.get("/api/me").status_code == 200
    signed_in.cookies.clear()
    assert signed_in.get("/api/me", headers={"Cookie": f"kacc_session={other['kacc_session']}"}).status_code == 401


def test_logout_ends_the_session(signed_in):
    token = signed_in.cookies["kacc_session"]
    assert signed_in.post("/api/logout").status_code == 204
    assert signed_in.get("/api/me", headers={"Cookie": f"kacc_session={token}"}).status_code == 401


def test_five_wrong_passwords_lock_the_account(client):
    for _ in range(5):
        assert client.post("/api/login", json=LOGIN | {"password": "no"}).status_code == 401
    assert client.post("/api/login", json=LOGIN).status_code == 429
    with psycopg.connect() as con:
        con.execute("UPDATE users SET locked_until = now() - interval '1 second'")
    assert client.post("/api/login", json=LOGIN).status_code == 200


def test_expired_session(signed_in):
    with psycopg.connect() as con:
        con.execute("UPDATE sessions SET expires_at = now() - interval '1 second'")
    assert signed_in.get("/api/me").status_code == 401


def test_user_commands(client, capsys):
    users.main(["add", "Malee", "มาลี"])
    password = capsys.readouterr().out.split()[-1]
    assert client.post("/api/login", json={"username": "malee", "password": password}).json()["must_change_password"]
    with pytest.raises(SystemExit):
        users.main(["add", "malee", "ซ้ำ"])
    users.main(["disable", "malee"])
    assert client.get("/api/me").status_code == 401
    users.main(["reset", "malee"])
    password = capsys.readouterr().out.split()[-1]
    assert client.post("/api/login", json={"username": "malee", "password": password}).status_code == 200
    with pytest.raises(SystemExit):
        users.main(["reset", "nobody"])
