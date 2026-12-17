"""Manage sign-in accounts. Prints a temporary password the user must change at first sign-in.

Usage:
    python -m kacc_web.users add <username> <display name>
    python -m kacc_web.users reset <username>
    python -m kacc_web.users disable <username>
"""
import secrets
import sys

import psycopg
from psycopg.rows import dict_row

from .auth import hash_password
from .db import migrate


def main(argv: list[str]) -> None:
    if len(argv) != {"add": 3, "reset": 2, "disable": 2}.get(argv[0] if argv else "", -1):
        sys.exit(__doc__)
    action, username = argv[0], argv[1].strip().lower()
    password = secrets.token_urlsafe(9)
    with psycopg.connect(row_factory=dict_row) as con:
        migrate(con)
        if action == "add":
            added = con.execute(
                "INSERT INTO users (username, display_name, password_hash) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                (username, argv[2], hash_password(password)),
            ).rowcount
            if not added:
                sys.exit(f"{username} already exists. Use reset to give a new password.")
        else:
            row = con.execute(
                """UPDATE users SET active = %s, password_hash = %s, must_change_password = true,
                     failed_logins = 0, locked_until = NULL WHERE username = %s RETURNING id""",
                (action == "reset", hash_password(password), username),
            ).fetchone()
            if not row:
                sys.exit(f"No user named {username}.")
            con.execute("DELETE FROM sessions WHERE user_id = %s", (row["id"],))
    print(f"{username} disabled" if action == "disable" else f"Temporary password for {username}: {password}")


if __name__ == "__main__":
    main(sys.argv[1:])
