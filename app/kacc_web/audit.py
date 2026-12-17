"""The change history. Call record() in the same transaction as the change itself."""
import json
from typing import Any


def record(con, user_id: int | None, entity: str, entity_id: int | None, action: str, changes: dict[str, Any]) -> None:
    con.execute(
        "INSERT INTO audit_log (user_id, entity, entity_id, action, changes) VALUES (%s, %s, %s, %s, %s)",
        (user_id, entity, entity_id, action, json.dumps(changes, default=str, ensure_ascii=False)),
    )


def diff(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """{field: [before, after]} for the fields of `new` that changed."""
    return {k: [old[k], v] for k, v in new.items() if old[k] != v}
