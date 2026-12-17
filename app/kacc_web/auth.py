"""Passwords, sessions and the sign-in routes."""
import hashlib
import hmac
import os
import secrets
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from . import TRIAL
from .db import pool
from .roles import EDIT, VIEW, allowed

COOKIE = "kacc_session"
SESSION_SECONDS = 12 * 3600
MAX_FAILED_LOGINS = 5

router = APIRouter(prefix="/api")


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)), bytes.fromhex(digest))


# Checked when the username is unknown, so the reply takes as long as for a real user.
_DUMMY_HASH = hash_password(secrets.token_hex())


def _token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def signed_in(kacc_session: Annotated[str | None, Cookie()] = None) -> dict[str, Any]:
    """The signed-in user, even one who still has to change the temporary password."""
    with pool.connection() as con:
        user = kacc_session and con.execute(
            """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
               WHERE s.token_hash = %s AND s.expires_at > now() AND u.active""",
            (_token_hash(kacc_session),),
        ).fetchone()
    if not user:
        raise HTTPException(401, "กรุณาเข้าสู่ระบบ")
    return user


def current_user(user: Annotated[dict, Depends(signed_in)]) -> dict[str, Any]:
    if user["must_change_password"]:
        raise HTTPException(403, "กรุณาตั้งรหัสผ่านใหม่ก่อนใช้งาน")
    return user


def require(roles: set[str]):
    """A dependency that lets only these roles through, and gives the route the user."""

    def check(user: Annotated[dict, Depends(current_user)]) -> dict[str, Any]:
        if user["role"] not in roles:
            raise HTTPException(403, "บัญชีนี้ไม่มีสิทธิ์ใช้งานส่วนนี้")
        return user

    return check


def _public(user: dict) -> dict[str, Any]:
    return {
        **{k: user[k] for k in ("id", "username", "display_name", "role", "must_change_password")},
        "trial": TRIAL,
        "can_view": allowed(VIEW, user["role"]),
        "can_edit": allowed(EDIT, user["role"]),
    }


class Login(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=200)


@router.post("/login")
def login(body: Login, response: Response) -> dict[str, Any]:
    with pool.connection() as con:
        user = con.execute(
            "SELECT *, coalesce(locked_until > now(), false) AS locked FROM users WHERE username = %s AND active",
            (body.username.strip().lower(),),
        ).fetchone()
    if user and user["locked"]:
        raise HTTPException(429, "ใส่รหัสผ่านผิดหลายครั้ง กรุณารอ 5 นาทีแล้วลองใหม่")
    ok = check_password(body.password, user["password_hash"] if user else _DUMMY_HASH)
    if not (user and ok):
        if user:
            with pool.connection() as con:
                con.execute(
                    """UPDATE users SET failed_logins = failed_logins + 1, locked_until =
                         CASE WHEN failed_logins + 1 >= %s THEN now() + interval '5 minutes' END
                       WHERE id = %s""",
                    (MAX_FAILED_LOGINS, user["id"]),
                )
        raise HTTPException(401, "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง")
    token = secrets.token_urlsafe(32)
    with pool.connection() as con:
        con.execute("UPDATE users SET failed_logins = 0, locked_until = NULL WHERE id = %s", (user["id"],))
        con.execute("DELETE FROM sessions WHERE expires_at < now()")
        con.execute(
            "INSERT INTO sessions VALUES (%s, %s, now() + make_interval(secs => %s))",
            (_token_hash(token), user["id"], SESSION_SECONDS),
        )
    response.set_cookie(
        COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict",
        secure=os.environ.get("COOKIE_SECURE", "1") != "0",
    )
    return _public(user)


@router.post("/logout", status_code=204)
def logout(response: Response, kacc_session: Annotated[str | None, Cookie()] = None) -> None:
    if kacc_session:
        with pool.connection() as con:
            con.execute("DELETE FROM sessions WHERE token_hash = %s", (_token_hash(kacc_session),))
    response.delete_cookie(COOKIE)


@router.get("/me")
def me(user: Annotated[dict, Depends(signed_in)]) -> dict[str, Any]:
    return _public(user)


class NewPassword(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(max_length=200)


@router.post("/password", status_code=204)
def change_password(
    body: NewPassword,
    user: Annotated[dict, Depends(signed_in)],
    kacc_session: Annotated[str, Cookie()],
) -> None:
    if not check_password(body.current, user["password_hash"]):
        raise HTTPException(400, "รหัสผ่านปัจจุบันไม่ถูกต้อง")
    if len(body.new) < 8 or body.new == body.current:
        raise HTTPException(400, "รหัสผ่านใหม่ต้องยาวอย่างน้อย 8 ตัวอักษร และไม่ซ้ำกับรหัสเดิม")
    with pool.connection() as con:
        con.execute(
            "UPDATE users SET password_hash = %s, must_change_password = false WHERE id = %s",
            (hash_password(body.new), user["id"]),
        )
        # Sign out every other device.
        con.execute(
            "DELETE FROM sessions WHERE user_id = %s AND token_hash <> %s",
            (user["id"], _token_hash(kacc_session)),
        )
