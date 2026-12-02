"""Shortlist the print forms (ReportBuilder .rtm) that ASCO still uses.

Usage:
    python3 -I analysis/forms_inventory.py SERVER_FORMS_DIR [CLIENT_FORMS_DIR] [--since YYYY-MM-DD] [--cutoff YYYY-MM-DD]

    SERVER_FORMS_DIR  the server copy, e.g. ../KAcc9/ASCO/Forms (dates are the server's)
    CLIENT_FORMS_DIR  optional, the client copy, e.g. ../KAcc9_ตัวลูก/ASCO/Forms
    --since           list forms edited on or after this date (default 2023-01-01)
    --cutoff          date of the imported backup; forms edited after it are flagged
                      (default 2025-09-18, the current data/asco.sqlite backup)

A form's file date is when someone last *edited* it in KAcc's form designer,
not when it was last printed. A recently edited form is almost certainly in
use; an old date proves nothing. Confirm the final list with staff.

Prints form names, sizes and dates only. Forms hold layouts, not company records.
"""
from __future__ import annotations

import argparse
import filecmp
import unicodedata
from datetime import date, datetime
from pathlib import Path

# Keyword in the form name -> module (Local.ini [Module]). First match wins.
MODULES = [
    ("ใบกำกับภาษีขาย", "KACC-101"), ("ใบลดหนี้ขาย", "KACC-101"), ("ใบส่งสินค้า", "KACC-101"),
    ("ใบส่งคืนสินค้า", "KACC-201"), ("ใบเสนอราคา", "KACC-102"), ("ใบสั่งขาย", "KACC-103"),
    ("ยอดขายรายวัน", "KACC-104"), ("ยอดขายรายเดือน", "KACC-105"), ("ยอดขายแยกลูกค้า", "KACC-106"),
    ("ยอดขายแยกพนักงาน", "KACC-107"), ("ยอดขายแยกหมวด", "KACC-109"), ("ยอดขายแยกบริษัท", "KACC-106"),
    ("ภาษีขาย", "KACC-110"), ("ประวัติราคาขาย", "KACC-111"),
    ("ใบกำกับภาษีซื้อ", "KACC-201"), ("ใบขอซื้อ", "KACC-202"), ("ใบเสนอซื้อ", "KACC-202"),
    ("ใบสั่งซื้อ", "KACC-203"), ("ยอดซื้อรายวัน", "KACC-204"), ("ยอดซื้อรายเดือน", "KACC-205"),
    ("ภาษีซื้อ", "KACC-210"), ("ประวัติราคาซื้อ", "KACC-211"),
    ("รายการสินค้า", "KACC-303"), ("ป้ายราคา", "KACC-304"), ("สติ๊กเกอร์", "KACC-304"),
    ("ใบวางบิลลูกหนี้", "KACC-402"), ("ใบเสร็จ", "KACC-403"), ("ใบสำคัญรับ", "KACC-403"),
    ("ใบสำคัญจ่าย", "KACC-503"), ("เช็คจ่าย", "KACC-602"), ("เช็ครับ", "KACC-601"),
]


def nfc(name: str) -> str:
    return unicodedata.normalize("NFC", name)


def module_of(name: str) -> str:
    for key, code in MODULES:
        if key in name:
            return code
    return ""


def forms(folder: Path) -> dict[str, Path]:
    return {nfc(p.name): p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".rtm"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("server")
    ap.add_argument("client", nargs="?")
    ap.add_argument("--since", type=date.fromisoformat, default=date(2023, 1, 1))
    ap.add_argument("--cutoff", type=date.fromisoformat, default=date(2025, 9, 18))
    args = ap.parse_args()

    server = forms(Path(args.server))
    client = forms(Path(args.client)) if args.client else {}

    def mdate(p: Path) -> date:
        return datetime.fromtimestamp(p.stat().st_mtime).date()

    rows = []
    for name, path in server.items():
        if not client:
            vs_client = ""
        elif name not in client:
            vs_client = "server only"
        elif filecmp.cmp(path, client[name], shallow=False):
            vs_client = "same"
        else:
            vs_client = "differs"
        rows.append((mdate(path), name, path.stat().st_size, vs_client))
    rows.sort(reverse=True)

    recent = [r for r in rows if r[0] >= args.since]
    after_cutoff = [r for r in rows if r[0] > args.cutoff]
    print(f"Server forms: {len(server)}" + (f"  client forms: {len(client)}" if client else ""))
    print(f"Edited after the backup ({args.cutoff}): {len(after_cutoff)}")
    print(f"Edited since {args.since}: {len(recent)}")
    if client:
        print(f"Differ from the client copy: {sum(r[3] == 'differs' for r in rows)}  "
              f"server only: {sum(r[3] == 'server only' for r in rows)}  "
              f"client only: {len(set(client) - set(server))}")
        for name in sorted(set(client) - set(server)):
            print(f"  client only: {name}")
    years: dict[int, int] = {}
    for r in rows:
        years[r[0].year] = years.get(r[0].year, 0) + 1
    print("Forms by year last edited: " + ", ".join(f"{y}: {n}" for y, n in sorted(years.items())))

    print(f"\n| Last edited | Form | Module | Size | vs client | After backup |")
    print("|---|---|---|---|---|---|")
    for d, name, size, vs_client in recent:
        flag = "yes" if d > args.cutoff else ""
        print(f"| {d} | {name.removesuffix('.rtm')} | {module_of(name)} | {size:,} | {vs_client} | {flag} |")


if __name__ == "__main__":
    main()
