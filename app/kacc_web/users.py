"""Accounts: the owner's page, and the command that makes the first owner.

Usage:
    python -m kacc_web.users add <username> <display name>     (an owner; add others on the web page)
    python -m kacc_web.users reset <username>
    python -m kacc_web.users disable <username>

A new or reset account gets a temporary password that has to be changed at the next sign-in.
"""
import secrets
import sys
from typing import Annotated, Any, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

from . import audit
from .auth import hash_password, require
from .db import migrate, pool
from .roles import EDIT

router = APIRouter(prefix="/api/users")
Owner = Annotated[dict, Depends(require(EDIT["users"]))]
Role = Literal["owner", "accounting", "office", "stock", "sales", "readonly"]


def create(con, username: str, display_name: str, role: str, by: int | None) -> str | None:
    """Returns the temporary password, or None when the username is taken."""
    password = secrets.token_urlsafe(9)
    row = con.execute(
        """INSERT INTO users (username, display_name, role, password_hash) VALUES (%s, %s, %s, %s)
           ON CONFLICT DO NOTHING RETURNING id""",
        (username, display_name, role, hash_password(password)),
    ).fetchone()
    if not row:
        return None
    audit.record(con, by, "users", row["id"], "create", {"username": [None, username], "role": [None, role]})
    return password


def reset(con, user_id: int, by: int | None) -> str:
    password = secrets.token_urlsafe(9)
    con.execute(
        """UPDATE users SET password_hash = %s, must_change_password = true, active = true,
             failed_logins = 0, locked_until = NULL WHERE id = %s""",
        (hash_password(password), user_id),
    )
    con.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
    audit.record(con, by, "users", user_id, "reset password", {})
    return password


def update(con, user: dict, new: dict[str, Any], by: int | None) -> None:
    changes = audit.diff(user, new)
    if changes:
        con.execute(
            f"UPDATE users SET {', '.join(f'{k} = %({k})s' for k in changes)} WHERE id = %(id)s", new | {"id": user["id"]}
        )
        audit.record(con, by, "users", user["id"], "update", changes)
    if new.get("active") is False:
        con.execute("DELETE FROM sessions WHERE user_id = %s", (user["id"],))


class UserEdit(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    display_name: str = Field(min_length=1, max_length=100)
    role: Role
    active: bool = True


class NewUser(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    username: str = Field(pattern=r"^[A-Za-z0-9._-]{2,50}$")
    display_name: str = Field(min_length=1, max_length=100)
    role: Role


@router.get("")
def list_users(_: Owner) -> list[dict[str, Any]]:
    with pool.connection() as con:
        return con.execute(
            "SELECT id, username, display_name, role, active, must_change_password FROM users ORDER BY active DESC, username"
        ).fetchall()


@router.post("", status_code=201)
def add_user(body: NewUser, owner: Owner) -> dict[str, str]:
    with pool.connection() as con:
        password = create(con, body.username.lower(), body.display_name, body.role, owner["id"])
    if not password:
        raise HTTPException(409, "มีชื่อผู้ใช้นี้อยู่แล้ว")
    return {"temporary_password": password}


def _other_user(con, user_id: int, owner: dict) -> dict[str, Any]:
    """Owners can't lock themselves out, so there is always one left."""
    if user_id == owner["id"]:
        raise HTTPException(400, "แก้บัญชีของตัวเองที่นี่ไม่ได้ ถ้าต้องการเปลี่ยนรหัสผ่าน กดที่ชื่อของคุณด้านบน")
    user = con.execute("SELECT * FROM users WHERE id = %s FOR UPDATE", (user_id,)).fetchone()
    if not user:
        raise HTTPException(404, "ไม่พบผู้ใช้นี้")
    return user


@router.put("/{user_id}", status_code=204)
def edit_user(user_id: int, body: UserEdit, owner: Owner) -> None:
    with pool.connection() as con:
        update(con, _other_user(con, user_id, owner), body.model_dump(), owner["id"])


@router.post("/{user_id}/reset")
def reset_user(user_id: int, owner: Owner) -> dict[str, str]:
    with pool.connection() as con:
        return {"temporary_password": reset(con, _other_user(con, user_id, owner)["id"], owner["id"])}


def main(argv: list[str]) -> None:
    if len(argv) != {"add": 3, "reset": 2, "disable": 2}.get(argv[0] if argv else "", -1):
        sys.exit(__doc__)
    action, username = argv[0], argv[1].strip().lower()
    with psycopg.connect(row_factory=dict_row) as con:
        migrate(con)
        user = con.execute("SELECT * FROM users WHERE username = %s", (username,)).fetchone()
        if action == "add":
            password = create(con, username, argv[2], "owner", None)
            if not password:
                sys.exit(f"{username} already exists. Use reset to give a new password.")
        elif not user:
            sys.exit(f"No user named {username}.")
        elif action == "reset":
            password = reset(con, user["id"], None)
        else:
            update(con, user, {"active": False}, None)
    print(f"{username} disabled" if action == "disable" else f"Temporary password for {username}: {password}")


if __name__ == "__main__":
    main(sys.argv[1:])
