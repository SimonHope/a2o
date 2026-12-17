"""PostgreSQL pool and numbered SQL migrations.

The connection comes from the standard PGHOST / PGUSER / PGPASSWORD / PGDATABASE variables.
"""
from pathlib import Path

from psycopg.rows import dict_row, tuple_row
from psycopg_pool import ConnectionPool

pool = ConnectionPool("", open=False, kwargs={"row_factory": dict_row})


def migrate(con) -> None:
    """Apply migrations/*.sql that haven't run yet, in name order."""
    con.execute("SELECT pg_advisory_xact_lock(1)")
    con.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)")
    done = {name for (name,) in con.cursor(row_factory=tuple_row).execute("SELECT name FROM schema_migrations")}
    for path in sorted((Path(__file__).parent / "migrations").glob("*.sql")):
        if path.name not in done:
            con.execute(path.read_text())
            con.execute("INSERT INTO schema_migrations VALUES (%s)", (path.name,))
