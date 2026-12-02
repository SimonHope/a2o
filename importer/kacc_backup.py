"""Reader for KAcc9 backup tables (the files in <company>/Backup*/).

File layout (CRLF line endings, TIS-620 text):
    COLNAME<TAB>sql type          one line per column
    <empty line>
    RECORDCOUNT=<n>
    <empty line>
    KEY<TAB>field1<TAB>field2 ...  one line per record

KEY is a 5-digit number. Each field is a run of 3-digit decimal byte
codes. Byte i of a field is stored as (plain_byte + shift[i % 5]), where
shift is KEY's digits read right to left; the shift restarts for each field.
Decoded bytes are TIS-620 (Thai) text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Iterator


@dataclass(frozen=True)
class Column:
    name: str
    sql_type: str  # as written in the file, e.g. "nvarchar(15)"

    @property
    def base_type(self) -> str:
        return re.sub(r"\(.*", "", self.sql_type.split()[0]).lower()


@dataclass
class BackupTable:
    name: str
    columns: list[Column]
    record_count: int
    raw_rows: list[list[bytes]]

    def rows(self) -> Iterator[list[str]]:
        for r in self.raw_rows:
            if len(r) != len(self.columns) + 1:
                raise ValueError(
                    f"{self.name}: row has {len(r) - 1} fields, expected {len(self.columns)}"
                )
            key = r[0].decode("ascii")
            yield [decode_field(f, key) for f in r[1:]]


def decode_field(field: bytes, key: str) -> str:
    if len(field) % 3:
        raise ValueError(f"field length {len(field)} is not a multiple of 3")
    shifts = [int(c) for c in reversed(key)]
    out = bytearray()
    for i in range(0, len(field), 3):
        out.append(int(field[i : i + 3]) - shifts[(i // 3) % len(shifts)])
    return out.decode("tis-620")


def read_table(path: Path) -> BackupTable:
    lines = path.read_bytes().split(b"\r\n")
    columns: list[Column] = []
    i = 0
    while lines[i]:
        name, sql_type = lines[i].decode("ascii").split("\t")
        columns.append(Column(name, sql_type))
        i += 1
    i += 1
    tag, _, count = lines[i].decode("ascii").partition("=")
    if tag != "RECORDCOUNT":
        raise ValueError(f"{path.name}: expected RECORDCOUNT line, got {lines[i][:40]!r}")
    i += 2
    raw_rows = [line.split(b"\t") for line in lines[i:] if line]
    return BackupTable(path.name, columns, int(count), raw_rows)


# ---- value conversion -------------------------------------------------------

SQLITE_TYPES = {
    "bigint": "INTEGER",
    "int": "INTEGER",
    "smallint": "INTEGER",
    "float": "REAL",
    "smalldatetime": "TEXT",  # ISO 8601 date
    "nvarchar": "TEXT",
    "ntext": "TEXT",
}

_DATE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")


def convert(value: str, column: Column):
    """Convert a decoded string to a Python value. Empty means NULL."""
    if value == "":
        return None
    t = column.base_type
    if t in ("bigint", "int", "smallint"):
        return int(value)
    if t == "float":
        return float(value)
    if t == "smalldatetime":
        m = _DATE.fullmatch(value.strip())
        if not m:
            raise ValueError(f"bad date {value!r}")
        d, mo, y = map(int, m.groups())
        return date(y, mo, d).isoformat()
    return value
